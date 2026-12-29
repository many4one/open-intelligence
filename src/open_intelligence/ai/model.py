"""Provider-independent chat-model adapter for OpenAI-compatible APIs, and its guard (ADR-079).

Works with hosted services and self-hosted servers (vLLM, Ollama, LM Studio, ...)
that implement ``POST {base_url}/chat/completions``. Model name, endpoint and key
come from configuration only. The API key is never logged, printed or included in
error messages; prompts and responses are not logged.

**Nothing is sent without the guard.** ``ModelGuard.post`` is the only code here that opens a connection
and writes a request. For every single request, also a repeated one, it resolves the host, connects to one of
the resolved addresses, makes the checks of a local endpoint, asks ``data/protection.decide_model_request``
for exactly the bytes of the body and the endpoint, compares the address the socket is connected to with the
permit, uses the permit once, and only then writes the body to that very socket. The connection is made
directly: no proxy of the environment is used and no redirect is followed. An adapter that was given no guard
sends nothing.
"""

from dataclasses import dataclass, field
import hashlib
import http.client
import ipaddress
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import uuid

from open_intelligence import tls
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


# The protocols an adapter exists for. The provider says how a request is written and an answer read, never
# where it may go: that stays with the class of the endpoint (protection.endpoint_class), so the hosted
# Anthropic API is an external endpoint like any other.
PROVIDERS = ("openai", "anthropic")
ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_MAX_OUTPUT_TOKENS = 128_000


class UnansweredRequest(ConnectionError):
    """The connection broke after the request was written, or while it was: it may have arrived."""


class ModelError(Exception):
    """kind: config | auth | not_found | rate_limited | unavailable | bad_request | invalid_response | refused | truncated

    ``prompt_tokens`` and ``completion_tokens`` (named as in ``ModelReply``): what the endpoint counted for an
    answer that came and was not usable (it declined, was cut off before any text, held no text), else None.
    Such a request was answered and is billed; the counts are the endpoint's, unchecked."""

    def __init__(self, kind: str, message: str, *, prompt_tokens=None, completion_tokens=None):
        self.kind = kind
        self.prompt_tokens, self.completion_tokens = prompt_tokens, completion_tokens
        super().__init__(message)


def _origin(url: str) -> tuple[str, str, int, str]:
    """(scheme, host, port, path) of an http(s) URL; raises ModelError for anything else."""
    parts = urllib.parse.urlsplit((url or "").strip())
    try:
        port = parts.port
    except ValueError:
        port = -1
    if (parts.scheme not in ("https", "http") or not parts.hostname or parts.username is not None
            or parts.password is not None or port == -1 or parts.query or parts.fragment):
        raise ModelError("config", "model endpoints must be http(s) URLs without credentials, query or fragment")
    port = port or (443 if parts.scheme == "https" else 80)
    path = "/" + "/".join(segment for segment in parts.path.split("/") if segment)
    return parts.scheme, parts.hostname.lower().rstrip("."), port, path


def parse_trusted_endpoints(value: str | None) -> tuple[str, ...]:
    """Comma-separated base URLs the operator declares as inside its own trust boundary."""
    entries = tuple(entry.strip() for entry in (value or "").split(",") if entry.strip())
    for entry in entries:
        _origin(entry)
    return entries


def parse_prices(value: str | None) -> dict[str, tuple[float, float]]:
    """``model=input/output,model2=input/output`` in USD per million tokens."""
    prices = {}
    for entry in (value or "").split(","):
        if not entry.strip():
            continue
        try:
            name, pair = entry.split("=", 1)
            low, high = pair.split("/", 1)
            prices[name.strip()] = (float(low), float(high))
        except ValueError:
            raise ModelError("config", "OI_MODEL_PRICES must look like model=0.25/2.0,other=2.5/15") from None
    return prices


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    model: str
    api_key: str | None = field(default=None, repr=False)
    timeout: float = 120.0
    max_output_tokens: int = 8000
    temperature: float | None = 0.0
    price_input_per_mtok: float | None = None   # USD per million input tokens, if known
    price_output_per_mtok: float | None = None
    trusted_endpoints: tuple[str, ...] = ()     # explicit operator list, see is_trusted
    provider: str = "openai"                    # the protocol spoken at base_url, one of PROVIDERS

    def __post_init__(self):
        if self.provider not in PROVIDERS:
            raise ModelError("config", "OI_MODEL_PROVIDER must be one of: " + ", ".join(PROVIDERS))
        scheme, host = _origin(self.base_url)[:2]
        try:
            on_this_machine = ipaddress.ip_address(host.strip("[]")).is_loopback   # a literal address, never a name
        except ValueError:
            on_this_machine = False
        if scheme == "http" and not self.is_trusted and not on_this_machine:
            raise ModelError("config", "plain HTTP is only allowed for an endpoint listed in "
                                       "OI_TRUSTED_MODEL_ENDPOINTS or at a literal loopback address")
        if self.api_key is not None and (not self.api_key.isprintable() or self.api_key != self.api_key.strip()):
            # A key with a line break or other control character would be refused by the HTTP layer with an
            # error that repeats the key. It is refused here, without being named.
            raise ModelError("config", "OI_MODEL_API_KEY contains white space at its ends or a control character")
        if self.provider == "anthropic" and self.max_output_tokens > ANTHROPIC_MAX_OUTPUT_TOKENS:
            raise ModelError("config", f"the Anthropic API takes at most {ANTHROPIC_MAX_OUTPUT_TOKENS} output tokens")
        if not (self.model or "").strip() or len(self.model) > 200:
            raise ModelError("config", "a model name is required (--model or OI_MODEL)")
        if self.timeout <= 0 or not 1 <= self.max_output_tokens <= 200_000:
            raise ModelError("config", "invalid timeout or output-token limit")

    @property
    def host(self) -> str:
        return _origin(self.base_url)[1]

    @property
    def is_trusted(self) -> bool:
        """True only if the operator listed this exact scheme, host and port, with a matching
        path prefix (whole segments), in OI_TRUSTED_MODEL_ENDPOINTS. Address ranges, host
        names or "localhost" are never trusted implicitly."""
        scheme, host, port, path = _origin(self.base_url)
        for entry in self.trusted_endpoints:
            t_scheme, t_host, t_port, t_path = _origin(entry)
            if (scheme, host, port) == (t_scheme, t_host, t_port) and (
                    t_path == "/" or path == t_path or path.startswith(t_path + "/")):
                return True
        return False

    def describe(self) -> dict:
        """Safe description for reports (no key)."""
        return {"provider": self.provider,
                "endpoint_host": self.host, "base_url": self.base_url.rstrip("/"), "model": self.model,
                "max_output_tokens": self.max_output_tokens,
                # what is sent: the Anthropic adapter sends no sampling parameter
                "temperature": None if self.provider == "anthropic" else self.temperature,
                "timeout_seconds": self.timeout, "authenticated": bool(self.api_key),
                "endpoint_trusted": self.is_trusted,
                "price_usd_per_mtok": None if self.price_input_per_mtok is None else
                [self.price_input_per_mtok, self.price_output_per_mtok]}

    @classmethod
    def from_env(cls, *, model: str | None = None, base_url: str | None = None, env=os.environ, **overrides):
        def number(name, kind=float):
            raw = env.get(name)
            try:
                return kind(raw) if raw not in (None, "") else None
            except ValueError:
                raise ModelError("config", f"{name} must be a number") from None
        values = dict(base_url=base_url or env.get("OI_MODEL_BASE_URL", ""),
                      model=model or env.get("OI_MODEL", ""),
                      api_key=(env.get("OI_MODEL_API_KEY") or "").strip() or None,
                      timeout=number("OI_MODEL_TIMEOUT") or 120.0,
                      max_output_tokens=number("OI_MODEL_MAX_OUTPUT_TOKENS", int) or 8000,
                      price_input_per_mtok=number("OI_MODEL_PRICE_INPUT_PER_MTOK"),
                      price_output_per_mtok=number("OI_MODEL_PRICE_OUTPUT_PER_MTOK"),
                      trusted_endpoints=parse_trusted_endpoints(env.get("OI_TRUSTED_MODEL_ENDPOINTS")),
                      provider=(env.get("OI_MODEL_PROVIDER") or "openai").strip().lower())
        if not values["base_url"]:
            raise ModelError("config", "no model endpoint configured (--base-url or OI_MODEL_BASE_URL)")
        values.update({k: v for k, v in overrides.items() if v is not None})
        prices = parse_prices(env.get("OI_MODEL_PRICES")).get((values["model"] or "").strip())
        if prices and values["price_input_per_mtok"] is None:
            values["price_input_per_mtok"], values["price_output_per_mtok"] = prices
        return cls(**values)


@dataclass(frozen=True)
class ModelReply:
    text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    reported_model: str | None
    finish_reason: str | None
    response_sha256: str | None = None      # of the answer as received: what the proof of the run names


def _resolve(host: str, port: int) -> tuple[str, ...]:
    """The addresses ``host`` resolves to now (a literal address resolves to itself)."""
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return tuple(dict.fromkeys(info[4][0] for info in found))


def _same_address(a: str, b: str) -> bool:
    try:
        return ipaddress.ip_address(a.split("%")[0]) == ipaddress.ip_address(b.split("%")[0])
    except ValueError:
        return False


class _Connection:
    """One opened connection to one of the resolved addresses (TLS done for https). ``peer`` is the address
    the socket is connected to. Opened directly: proxy settings of the environment are not used."""

    def __init__(self, scheme: str, host: str, port: int, addresses, timeout: float):
        last = OSError("the model endpoint resolves to no address")
        for address in addresses:
            try:
                sock = socket.create_connection((address, port), timeout=timeout)
                break
            except OSError as error:
                last = error
        else:
            raise last
        self.peer = sock.getpeername()[0]
        if scheme == "https":
            try:
                sock = tls.context().wrap_socket(sock, server_hostname=host)
            except BaseException:
                sock.close()
                raise
        self._sock, self._host, self._port, self._timeout = sock, host, port, timeout

    def request(self, method: str, path: str, body: bytes | None, headers: dict):
        """(status, headers, body bytes) of one request on this connection. A redirect is an answer like any
        other: it is not followed."""
        connection = http.client.HTTPConnection(self._host, self._port, timeout=self._timeout)
        connection.sock = self._sock
        connection.request(method, path, body=body, headers={**headers, "Connection": "close"})
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE_BYTES + 1)
        return response.status, {k.lower(): v for k, v in response.getheaders()}, data

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass


_ANY_ADDRESS = ("*", "0.0.0.0", "::", "[::]")


def _listeners(port: int) -> tuple[list[tuple[str, str, str]] | None, str]:
    """(process id, full process name, local address) of everything that listens on TCP ``port`` of this
    machine, as the system shows it (``lsof`` on macOS and Linux, ``ss`` on Linux without it), or (None, why
    it could not be established). A tool that is missing, fails, takes too long, shows nothing or shows a
    name it may have cut off counts as not established."""
    try:
        done = subprocess.run(["lsof", "+c", "0", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-Fpcn"],
                              capture_output=True, text=True, timeout=5, check=False)
    except FileNotFoundError:
        done = None
    except (subprocess.TimeoutExpired, OSError) as error:
        return None, f"lsof did not answer ({type(error).__name__})"
    if done is not None:
        found, pid, name = [], "", ""
        for line in done.stdout.splitlines():
            if line.startswith("p"):
                pid, name = line[1:], ""
            elif line.startswith("c"):
                name = line[1:]
            elif line.startswith("n") and pid and name:
                found.append((pid, name, line[1:].rsplit(":", 1)[0].strip("[]") or "*"))
        if not found:
            return None, (f"lsof shows no process listening on port {port} (it may belong to another user, or "
                          "lsof lacks the permission or does not take +c 0)")
        return found, "lsof"
    try:
        done = subprocess.run(["ss", "-H", "-ltnp", f"sport = :{port}"], capture_output=True, text=True, timeout=5,
                              check=False)
    except FileNotFoundError:
        return None, "neither lsof nor ss is installed"
    except (subprocess.TimeoutExpired, OSError) as error:
        return None, f"ss did not answer ({type(error).__name__})"
    found = []
    for line in done.stdout.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        address = fields[3].rsplit(":", 1)[0].strip("[]")
        for part in line.split('("')[1:]:
            name, _, rest = part.partition('"')
            pid = rest.partition("pid=")[2].partition(",")[0]
            if name and pid.isdigit():
                found.append((pid, name, address or "*"))
    if not found:
        return None, f"ss shows no process listening on port {port} (it may belong to another user)"
    return found, "ss"


def _process_check(peer: str, port: int, registered: str) -> tuple[str, str, str | None]:
    """(result, detail, process id) of the check "process at the port": **passed** only if exactly one process listens for
    the connected address at this port (at that address or at every address) and its full name is exactly the
    registered one. Several processes that could answer there, or one of another name: **failed**. Nothing
    established: **not checked**, with the reason. Never passed on a guess."""
    listeners, how = _listeners(port)
    if listeners is None:
        return "not checked", how, None
    here = {(pid, name) for pid, name, address in listeners
            if address in _ANY_ADDRESS or _same_address(address, peer)}
    if not here:
        return "failed", f"no process listens for {peer} at port {port} ({how})", None
    if len(here) > 1:
        return "failed", (f"{len(here)} processes listen for {peer} at port {port}; which of them answers is not "
                          f"determined ({how})"), None
    (pid, name), = here
    if not registered or name != registered:
        return "failed", f"port {port} is held by a process named {name[:40]!r}, registered is {registered[:40]!r}", pid
    return "passed", f"process {pid} ({name}) alone listens for {peer} at port {port} ({how})", pid


class ModelGuard:
    """The guard of one model run (ADR-079, sections 2, 5, 6, 9 and 10): everything that is sent goes through
    ``post``. One guard per run and subject; ``finish`` records the proof of the run.

    A refusal is a ``ModelError`` of kind ``config`` that begins "not sent:" and carries the reason of the
    decision. It never carries the body of a request or a key."""

    def __init__(self, ctx, authority, subject, *, since, purpose: str = "model processing", env=None, still=None):
        """``since`` (required): the identity of the deletion identifier, taken before the first read of what
        goes into this run (``output.begin``; E-1 point 4). The proof is recorded only if nothing was deleted
        since. ``still``: asked before every single request, also a repeated one; it raises ``StoreError`` if what
        the body holds may not be shown here any more (for content whose subject names its originals only)."""
        if not (isinstance(since, tuple) and len(since) == 3):
            raise ModelError("config", "not sent: a model run needs the deletion identity taken before its first "
                                       "read (output.begin)")
        self.ctx, self.authority, self.subject, self.purpose, self._env = ctx, authority, subject, purpose, env
        self.since, self._still = since, still
        self.run = uuid.uuid4().hex
        self._sent: list[dict] = []
        self._checked = None     # (address, port, registered name, process id) of the last passed process check

    # -- before a run ------------------------------------------------------------------------------

    def examine(self, base_url: str) -> str:
        """The class of the endpoint if a request could be sent there now, as far as that can be said before
        connecting (``protection.examine_model_request``); raises the refusal (``StoreError``). No permit."""
        return protection.examine_model_request(self.ctx, self.authority, self.subject,
                                                protection.ModelEndpoint(base_url), env=self._env)

    # -- every request -----------------------------------------------------------------------------

    def post(self, url: str, body: bytes, headers: dict, timeout: float):
        """Decide and send one request; (status, headers, body bytes) of the answer. Errors of the network
        are raised as they are (the adapter may try again: that is a new request, decided anew)."""
        if not isinstance(body, bytes):
            raise ModelError("config", "not sent: a request is decided for its exact bytes")
        scheme, host, port, path = _origin(url)
        endpoint = protection.ModelEndpoint(url, _resolve(host, port))
        connection = _Connection(scheme, host, port, endpoint.addresses, timeout)
        try:
            try:
                permit = self._decide(endpoint, connection, port, body, scheme, host, path, timeout)
            except StoreError as error:
                raise ModelError("config", f"not sent: {error.detail or error.code}") from None
            # Entered in the run before the first byte is written: if no answer comes (a time-out, a broken
            # connection), the request stays in the proof as one of unknown transmission. It may have arrived.
            entry = {"permit": permit, "transmission": protection.UNKNOWN_TRANSMISSION, "response_sha256": None,
                     "answer_sha256": None}
            self._sent.append(entry)
            try:
                answer = connection.request("POST", path, body, headers)      # the very bytes that were decided
            except TimeoutError:
                raise
            except (OSError, http.client.HTTPException) as error:
                raise UnansweredRequest(type(error).__name__) from error
            entry.update(transmission=protection.ANSWERED, response_sha256=hashlib.sha256(answer[2]).hexdigest(),
                         answer_sha256=_answer_digest(answer[2], path))
            changed = self._process_changed()
            if changed:
                # The request is out and cannot be called back. Its answer is not used, and the run says that
                # what was checked before the request did not hold until its end.
                entry.update(answer_sha256=None, after=changed)
                raise ModelError("config", "the answer is not used: the process at the port of the local model "
                                           "runtime changed while the request was answered")
        finally:
            connection.close()
        return answer

    def _process_changed(self) -> str | None:
        """For a local endpoint whose process check passed before the request: the same check once more after
        the answer. None if the same single process of the registered name still holds the port; else what was
        found. (A request to a runtime whose process could not be checked before is not checked after.)"""
        if self._checked is None or self._checked[3] is None:
            return None
        peer, port, registered, pid = self._checked
        result, detail, now = _process_check(peer, port, registered)
        if result == "passed" and now == pid:
            return None
        return ("process changed after the request" if result == "passed"
                else f"process changed after the request ({result}: {detail})")[:300]

    def _decide(self, endpoint, connection, port, body, scheme, host, path, timeout):
        kind, registration = protection.endpoint_class(self.ctx, endpoint, env=self._env)
        checks, self._checked = (), None
        if kind is protection.Endpoint.LOCAL:
            checks = self._local_checks(endpoint, connection.peer, port, registration, body, scheme, host, path,
                                        timeout)
        operation = uuid.uuid4().hex
        digest = hashlib.sha256(body).hexdigest()
        if self._still is not None:
            self._still()
        permit = protection.decide_model_request(self.ctx, self.authority, self.subject, endpoint, digest,
                                                 operation=operation, purpose=self.purpose, checks=checks,
                                                 env=self._env, checked_against=registration)
        try:
            # the address the socket is connected to is one the permit names (checked before the body is written)
            if not any(_same_address(connection.peer, address) for address in permit.endpoint.addresses):
                raise protection.refused("the connection does not end at an address the decision was made for")
            protection.redeem(permit, ctx=self.ctx, authority=self.authority, way=permit.way, operation=operation,
                              content_sha256=hashlib.sha256(body).hexdigest(), endpoint=endpoint)
        finally:
            protection.withdraw(permit)
        return permit

    def _local_checks(self, endpoint, peer, port, registration, body, scheme, host, path, timeout) -> tuple:
        """One result for each check of a local endpoint (``protection.LOCAL_CHECKS``): passed, failed, or not
        checked with the reason. A check that could not be made is never reported as passed."""
        registration = registration or {}
        connected = ("connected address",
                     "passed" if protection._loopback(peer) and any(_same_address(peer, a) for a in endpoint.addresses)
                     else "failed", f"connected to {peer}")
        result, detail, pid = _process_check(peer, port, str(registration.get("runtime") or ""))
        self._checked = (peer, port, str(registration.get("runtime") or ""), pid if result == "passed" else None)
        process = (protection.PROCESS_CHECK, result, detail)
        return connected, process, self._model_identity(registration, body, scheme, host, port, path, peer, timeout)

    def _model_identity(self, registration, body, scheme, host, port, path, peer, timeout) -> tuple:
        name = protection.MODEL_CHECK
        try:
            asked = json.loads(body).get("model")
        except (ValueError, AttributeError):
            asked = None
        registered = registration.get("model")
        if not isinstance(asked, str) or asked != registered:
            return name, "failed", "the request asks for another model than the registered one"
        # Both protocols list their models beside the route a request goes to (``…/models``, entries with ``id``).
        route = next((r for r in ("/chat/completions", "/messages") if path.endswith(r)), None)
        listing = path[:-len(route)] + "/models" if route else None
        try:
            if listing is None:
                raise ValueError("no listing")
            asking = _Connection(scheme, host, port, (peer,), timeout)
            try:
                status, _, data = asking.request("GET", listing, None, {"Accept": "application/json"})
            finally:
                asking.close()
            entries = json.loads(data).get("data") if status == 200 else None
            if not isinstance(entries, list):
                raise ValueError("no list")
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            return name, "not checked", "the runtime did not list its models"
        entry = next((e for e in entries if isinstance(e, dict) and e.get("id") == asked), None)
        if entry is None:
            return name, "failed", "the runtime does not list the registered model"
        reported = str(entry.get("digest") or entry.get("sha256") or "").lower().removeprefix("sha256:")
        expected = str(registration.get("model_digest") or "")
        if not expected:
            return name, "not checked", "no checksum of the model file is registered"
        if not reported:
            return name, "not checked", "the runtime reports no checksum of the model"
        return (name, "passed", "the runtime lists the registered model with the registered checksum") \
            if reported == expected else (name, "failed", "the checksum the runtime reports is not the registered one")

    # -- a model object without a transport of its own (tests) ---------------------------------------

    def decide_for_substitute(self, base_url: str, messages) -> None:
        """Decide one request of a model object that does not send through ``post`` (a substitute handed in
        by a test). The decision is the same, for the canonical bytes of ``messages``; there is no
        connection, so such an object is never asked as a local endpoint."""
        body = json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")
        endpoint = protection.ModelEndpoint(base_url)
        operation = uuid.uuid4().hex
        try:
            permit = protection.decide_model_request(self.ctx, self.authority, self.subject, endpoint,
                                                     hashlib.sha256(body).hexdigest(), operation=operation,
                                                     purpose=self.purpose, env=self._env)
            try:
                protection.redeem(permit, ctx=self.ctx, authority=self.authority, way=permit.way,
                                  operation=operation, content_sha256=hashlib.sha256(body).hexdigest(),
                                  endpoint=endpoint)
            finally:
                protection.withdraw(permit)
        except StoreError as error:
            raise ModelError("config", f"not sent: {error.detail or error.code}") from None
        # marked as what it is: decided for a stand-in, nothing sent by this system. A run with such an entry
        # is a synthetic one; its proof lets no result into the knowledge layer.
        self._sent.append({"permit": permit, "transmission": protection.SUBSTITUTE, "response_sha256": None,
                           "answer_sha256": None})

    def substitute_answered(self, text: str) -> str:
        """The digest of what a substitute answered, entered for its last request."""
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        self._sent[-1]["answer_sha256"] = digest
        return digest

    # -- after the run -----------------------------------------------------------------------------

    def finish(self) -> dict | None:
        """Record the proof of this run (``protection.record_run``) and return it; None if nothing was sent.
        A guard is finished once."""
        if not self._sent:
            return None
        proof = protection.record_run(self.ctx, self.authority, self.run, self._sent, since=self.since)
        self._sent = []          # only now: if the proof cannot be written, what was sent is still known here
        return proof

    def sent(self) -> dict:
        """How many requests of this run were written and answered, and how many were written without an
        answer (they may have reached the endpoint). For saying so when the proof cannot be recorded."""
        states = [entry["transmission"] for entry in self._sent]
        return {"answered": states.count(protection.ANSWERED) + states.count(protection.SUBSTITUTE),
                "unknown": states.count(protection.UNKNOWN_TRANSMISSION)}


def _anthropic_text(parsed) -> str | None:
    """The text of an Anthropic message: its ``text`` blocks in order, joined without a separator. None if the
    answer is no message or has no text block (thinking blocks and others carry no answer text)."""
    if not isinstance(parsed, dict) or parsed.get("type") != "message" or not isinstance(parsed.get("content"), list):
        return None
    parts = [block.get("text") for block in parsed["content"]
             if isinstance(block, dict) and block.get("type") == "text"]
    if not parts or not all(isinstance(part, str) for part in parts):
        return None
    return "".join(parts)


def _answer_digest(data: bytes, path: str = "/chat/completions") -> str | None:
    """SHA-256 of the text the model answered, if the answer has one: what a result that is taken over later
    is compared with. The text is the one the adapter of that route returns, read in that adapter's shape only:
    the joined text blocks of an Anthropic message for a request to ``…/messages``, and
    ``choices[0].message.content`` of a chat completion otherwise."""
    try:
        parsed = json.loads(data)
    except ValueError:
        return None
    if path.endswith("/messages"):
        text = _anthropic_text(parsed)
    else:
        try:
            text = parsed["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            text = None
    return hashlib.sha256(text.encode("utf-8")).hexdigest() if isinstance(text, str) else None


# How a record names the class of the endpoint its requests went to (ADR-079, section 5): one wording for every
# command, taken from the class the decision derives. "local" says where the endpoint was registered and
# addressed, never that the runtime sends nothing on.
ENDPOINT_TRUST = {
    "external": "external service; transmission authorized by the operator (--allow-external)",
    "administratively trusted": "trusted endpoint (OI_TRUSTED_MODEL_ENDPOINTS)",
    "local": "local model runtime registered for this workspace (checked before every request; no proof of "
             "network isolation)"}


def endpoint_kind(ctx, base_url: str, env=None) -> str:
    """The class of the endpoint at ``base_url`` for this workspace, as the decision derives it
    (``protection.endpoint_class``): the one answer for the checks before a run, for what is collected, for the
    records and for what the operator is told."""
    return protection.endpoint_class(ctx, protection.ModelEndpoint(base_url), env=env)[0].value


def _no_guard(url, body, headers, timeout):
    raise ModelError("config", "not sent: a model is asked through its guard only (ModelGuard.post)")


class SubstituteModel:
    """A stand-in for the adapter, for tests: a model object that answers without a network. Each of its
    requests is decided by the guard first (``decide_for_substitute``), but the guard controls neither its
    connection nor its bytes. So it is no second adapter: no option, environment variable or configuration
    selects it (a test replaces a module attribute), it is never asked as a local endpoint, and the proof of
    its run is marked synthetic and lets no result into the knowledge layer."""

    def __init__(self, model, guard: ModelGuard):
        self._model, self._guard = model, guard
        self.config = model.config

    def __getattr__(self, name):
        return getattr(self._model, name)

    def complete(self, messages: list[dict]):
        self._guard.decide_for_substitute(self.config.base_url, messages)
        reply = self._model.complete(messages)
        text = getattr(reply, "text", None)
        if isinstance(text, str):
            self._guard.substitute_answered(text)
        return reply


def guarded(config: "ModelConfig", guard: ModelGuard, factory=None):
    """The model of a run: the adapter sending through ``guard``, or (``factory``, tests) a substitute whose
    requests the guard decides."""
    if factory is None:
        adapter = AnthropicModel if config.provider == "anthropic" else OpenAICompatibleModel
        return adapter(config, post=guard.post)
    return SubstituteModel(factory(config), guard)


def _provider_hint(data: bytes) -> str:
    """What the endpoint's error text says, lower-cased, **for this adapter only**: it is searched for the
    name of a parameter the endpoint does not take, and never shown, stored or raised. An endpoint may repeat
    the request in its error text, so no part of it leaves this module."""
    try:
        parsed = json.loads(data)
        message = parsed.get("error", parsed)
        message = message.get("message", "") if isinstance(message, dict) else str(message)
    except (ValueError, AttributeError):
        message = ""
    return str(message).lower()


class OpenAICompatibleModel:
    """Chat completions over HTTP. ``post`` is the guard's (``ModelGuard.post``); without one nothing is
    sent. Tests inject a function that answers without a network."""

    def __init__(self, config: ModelConfig, *, post=_no_guard, sleep=time.sleep):
        self.config, self._post, self._sleep = config, post, sleep
        # Parameter variants are learned per instance: some APIs reject max_tokens,
        # temperature or response_format. Adjusted once, then reused.
        self._token_param = "max_tokens"
        self._send_temperature = config.temperature is not None
        self._json_mode = True

    def _body(self, messages):
        body = {"model": self.config.model, "messages": messages,
                self._token_param: self.config.max_output_tokens}
        if self._send_temperature:
            body["temperature"] = self.config.temperature
        if self._json_mode:
            body["response_format"] = {"type": "json_object"}
        return json.dumps(body).encode()

    def complete(self, messages: list[dict]) -> ModelReply:
        url = self.config.base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "OpenIntelligence/0.1"}
        if self.config.api_key:
            headers["Authorization"] = "Bearer " + self.config.api_key
        retries, adjustments = 0, 0
        while True:
            try:
                status, response_headers, data = self._post(url, self._body(messages), headers, self.config.timeout)
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError,
                    http.client.HTTPException) as error:
                if retries < 2:
                    retries += 1
                    self._sleep(2 * retries)
                    continue
                raise ModelError("unavailable", f"model endpoint {self.config.host} unreachable "
                                                f"({type(error).__name__})") from None
            if status == 200:
                break
            lowered = _provider_hint(data)      # read for parameter names only; never part of an error
            if status == 400 and adjustments < 4:
                if "max_tokens" in lowered and self._token_param == "max_tokens":
                    self._token_param, adjustments = "max_completion_tokens", adjustments + 1
                    continue
                if "temperature" in lowered and self._send_temperature:
                    self._send_temperature, adjustments = False, adjustments + 1
                    continue
                if ("response_format" in lowered or "json" in lowered) and self._json_mode:
                    self._json_mode, adjustments = False, adjustments + 1
                    continue
            if status in (401, 403):
                raise ModelError("auth", f"model endpoint refused the credentials (HTTP {status})")
            if status == 404:
                raise ModelError("not_found", "model or endpoint not found (HTTP 404)")
            if status in (429, 500, 502, 503, 504) and retries < 2:
                retries += 1
                wait = response_headers.get("retry-after", "")
                self._sleep(min(30.0, float(wait)) if wait.replace(".", "", 1).isdigit() else 5.0 * retries)
                continue
            if status == 429:
                raise ModelError("rate_limited", "model endpoint rate-limited the request (HTTP 429)")
            if status >= 500:
                raise ModelError("unavailable", f"model endpoint error (HTTP {status})")
            raise ModelError("bad_request", f"model endpoint rejected the request (HTTP {status})")
        if len(data) > MAX_RESPONSE_BYTES:
            raise ModelError("invalid_response", "model response too large")
        try:
            parsed = json.loads(data)
            choice = parsed["choices"][0]
            text = choice["message"]["content"]
            usage = parsed.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError):
            raise ModelError("invalid_response", "model endpoint returned no chat completion") from None
        if not isinstance(text, str):
            raise ModelError("invalid_response", "model returned no text content")
        return ModelReply(text, usage.get("prompt_tokens"), usage.get("completion_tokens"),
                          parsed.get("model"), choice.get("finish_reason"), hashlib.sha256(data).hexdigest())


class AnthropicModel:
    """The Anthropic Messages API over HTTP (``POST {base_url}/messages``; the base URL carries the version
    segment, ``https://api.anthropic.com/v1``, as it does for the other adapter), with the same shape as
    ``OpenAICompatibleModel``: ``post`` is the guard's, and without one nothing is sent. It writes the request
    itself and uses no client library, so that every request and every retry is decided and sent by the guard
    on the guard's own connection (ADR-079).

    Messages with the role ``system`` become the request's ``system`` text. No sampling parameter is sent (the
    API version in use refuses them) and none for thinking (the model's default applies). A request the model
    declines (``stop_reason`` ``refusal``) raises ``ModelError("refused")``; one cut off at the token limit
    returns its text with ``finish_reason`` ``max_tokens``, for the caller to judge, and raises
    ``ModelError("truncated")`` if the limit was used up before any text (thinking counts against it).

    A request that was written and not answered, in time or at all, is not sent again: the model may still be
    writing, and each repetition would be a further paid request. Only a connection that could not be opened and a busy endpoint are
    retried, and a busy endpoint not when it says ``x-should-retry: false``."""

    def __init__(self, config: ModelConfig, *, post=_no_guard, sleep=time.sleep):
        self.config, self._post, self._sleep = config, post, sleep

    def _body(self, messages):
        system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
        body = {"model": self.config.model, "max_tokens": self.config.max_output_tokens,
                "messages": [{"role": m["role"], "content": m["content"]}
                             for m in messages if m.get("role") != "system"]}
        if system:
            body["system"] = system
        return json.dumps(body).encode()

    def complete(self, messages: list[dict]) -> ModelReply:
        if not self.config.api_key:
            raise ModelError("config", "the Anthropic API needs a key (OI_MODEL_API_KEY)")
        url = self.config.base_url.rstrip("/") + "/messages"
        headers = {"Content-Type": "application/json", "Accept": "application/json",
                   "User-Agent": "OpenIntelligence/0.1", "anthropic-version": ANTHROPIC_VERSION,
                   "Authorization": "Bearer " + self.config.api_key}
        retries = 0
        while True:
            try:
                status, response_headers, data = self._post(url, self._body(messages), headers, self.config.timeout)
            except TimeoutError:        # socket.timeout is this class
                raise ModelError("unavailable", f"no answer from {self.config.host} within "
                                                f"{self.config.timeout:g} s; not sent again (OI_MODEL_TIMEOUT)") from None
            except UnansweredRequest as error:
                raise ModelError("unavailable", f"the connection to {self.config.host} broke after the request was sent "
                                                f"({error}); not sent again") from None
            except (urllib.error.URLError, ConnectionError, OSError, http.client.HTTPException) as error:
                if retries < 2:
                    retries += 1
                    self._sleep(2 * retries)
                    continue
                raise ModelError("unavailable", f"model endpoint {self.config.host} unreachable "
                                                f"({type(error).__name__})") from None
            if status == 200:
                break
            again = str(response_headers.get("x-should-retry", "")).strip().lower() != "false"
            if status in (401, 403):
                raise ModelError("auth", f"model endpoint refused the credentials (HTTP {status})")
            if status == 404:
                raise ModelError("not_found", "model or endpoint not found (HTTP 404)")
            if status in (429, 500, 502, 503, 504, 529) and retries < 2 and again:
                retries += 1
                wait = response_headers.get("retry-after", "")
                self._sleep(min(30.0, float(wait)) if wait.replace(".", "", 1).isdigit() else 5.0 * retries)
                continue
            if status == 429:
                raise ModelError("rate_limited", "model endpoint rate-limited the request (HTTP 429)")
            if status >= 500:
                raise ModelError("unavailable", f"model endpoint error (HTTP {status})")
            raise ModelError("bad_request", f"model endpoint rejected the request (HTTP {status})")
        if len(data) > MAX_RESPONSE_BYTES:
            raise ModelError("invalid_response", "model response too large")
        try:
            parsed = json.loads(data)
        except ValueError:
            raise ModelError("invalid_response", "model endpoint returned no message") from None
        usage = parsed.get("usage") if isinstance(parsed, dict) and isinstance(parsed.get("usage"), dict) else {}
        # an answer that came and is not usable was billed all the same: its counts go with the error
        counted = {"prompt_tokens": usage.get("input_tokens"), "completion_tokens": usage.get("output_tokens")}
        if isinstance(parsed, dict) and parsed.get("stop_reason") == "refusal":
            raise ModelError("refused", "the model declined the request", **counted)
        text = _anthropic_text(parsed)
        if text is None and isinstance(parsed, dict) and parsed.get("type") == "message" \
                and parsed.get("stop_reason") == "max_tokens":
            raise ModelError("truncated", "the output-token limit was used up before any text "
                                          "(OI_MODEL_MAX_OUTPUT_TOKENS)", **counted)
        if text is None:
            raise ModelError("invalid_response", "model endpoint returned no message with text", **counted)
        return ModelReply(text, usage.get("input_tokens"), usage.get("output_tokens"),
                          parsed.get("model"), parsed.get("stop_reason"), hashlib.sha256(data).hexdigest())

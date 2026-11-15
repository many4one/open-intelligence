"""One interface for local and remote models.

Every adapter offers what ``research.reading.Runner`` needs (``complete`` returning a
``research.model.Reply``, ``last_attempts``, ``check_input_kept``) plus ``describe`` (safe
configuration), ``identify`` (version information from the runtime, no model invocation),
``memory`` and ``location``:

- ``OllamaAdapter``: Ollama's native ``/api/chat`` on this machine. Sets the context window
  per request (``num_ctx``; the OpenAI-compatible endpoint of Ollama cannot), passes the JSON
  Schema as ``format``, and reads token counts and timings. Refuses hosts that are not this
  machine and refuses Ollama cloud models, so a local run cannot send text anywhere else.
- ``OpenAIAdapter``: ``research.model.ExperimentModel`` (fixed parameters, one attempt per
  request, reported model must match). Used for an API and for local OpenAI-compatible servers
  (llama.cpp ``llama-server``, ``mlx_lm.server``, LM Studio).
- ``MockAdapter``: deterministic replies for tests and for trying the tools without a model.

API keys come from the environment variable named in the model entry and are only ever put
into the Authorization header by ``ai.model``; they are not part of ``describe`` or of records.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from open_intelligence.research.model import (ExperimentModel, ModelSpec, Reply, ResearchError, UnknownOutcome,
                                              endpoint_check)

LOOPBACK = ("127.0.0.1", "localhost", "::1")
_NETWORK_ERRORS = (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError)


def is_loopback(url: str) -> bool:
    return (urllib.parse.urlsplit(url).hostname or "").lower() in LOOPBACK


@dataclass(frozen=True)
class ModelEntry:
    """One selectable model: where it runs, how it is called, what it costs."""
    key: str
    adapter: str                          # ollama | openai | mock
    model: str
    location: str                         # local | api
    base_url: str = ""
    api_key_env: str | None = None
    context_window: int | None = None     # tokens the request may use (num_ctx for Ollama)
    max_output_tokens: int = 8000
    temperature: float | None = 0.0
    seed: int | None = 7
    think: bool | str | None = None       # Ollama: False = no hidden reasoning; "low"/"medium"/"high" for gpt-oss
    format_mode: str = "schema"           # Ollama output constraint: schema | json | none (prompt only)
    reasoning_effort: str | None = None   # OpenAI-compatible: sent as reasoning_effort
    token_parameter: str = "max_completion_tokens"
    accept_reported: str = "exact_or_dated_snapshot"
    timeout_seconds: float = 1800.0
    prices: dict | None = None            # {"input", "output", "cached_input"} USD per million tokens
    prices_verified: bool = False
    info: dict = field(default_factory=dict)   # size, quantization, notes from the catalogue

    @classmethod
    def from_dict(cls, data: dict) -> "ModelEntry":
        known = {f for f in cls.__dataclass_fields__}
        if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k]
                                                 for k in ("key", "adapter", "model", "location")):
            raise ResearchError("config", "a model entry needs key, adapter, model and location")
        if data["adapter"] not in ("ollama", "openai", "mock") or data["location"] not in ("local", "api"):
            raise ResearchError("config", f"{data['key']}: adapter must be ollama, openai or mock; location local or api")
        return cls(**{k: v for k, v in data.items() if k in known and k != "info"},
                   info={k: v for k, v in data.items() if k not in known} | (data.get("info") or {}))

    def describe(self) -> dict:
        return {"key": self.key, "adapter": self.adapter, "model": self.model, "location": self.location,
                "endpoint_host": urllib.parse.urlsplit(self.base_url).hostname if self.base_url else None,
                "context_window": self.context_window, "max_output_tokens": self.max_output_tokens,
                "temperature": self.temperature, "seed": self.seed, "think": self.think,
                "format_mode": self.format_mode,
                "reasoning_effort": self.reasoning_effort, "prices_usd_per_mtok": self.prices,
                "prices_verified": self.prices_verified, "authenticated": bool(self.api_key_env
                                                                               and os.environ.get(self.api_key_env))}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _http(method: str, url: str, body: bytes | None, timeout: float) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method=method,
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class _Base:
    entry: ModelEntry
    response_schema: dict | None = None   # set by the pipeline before a request
    last_attempts: list
    min_tokens_per_char = 1 / 12

    @property
    def location(self) -> str:
        return self.entry.location

    def describe(self) -> dict:
        return self.entry.describe()

    def identify(self) -> dict:
        return {}

    def memory(self) -> dict | None:
        return None

    def check_input_kept(self, reply: Reply, input_chars: int):
        if reply.prompt_tokens is not None and input_chars > 2000 \
                and reply.prompt_tokens < input_chars * self.min_tokens_per_char:
            raise ResearchError("input_truncated_by_server",
                                f"{input_chars:,} characters were sent but only {reply.prompt_tokens:,} prompt tokens "
                                "were counted; the runtime probably cut the input (context window)")


class OllamaAdapter(_Base):
    def __init__(self, entry: ModelEntry, *, transport=_http):
        base = entry.base_url or "http://127.0.0.1:11434"
        if not is_loopback(base):
            raise ResearchError("config", f"{entry.key}: the Ollama adapter only talks to this machine (127.0.0.1); "
                                          "for another host use an openai entry with location api")
        if re.search(r"[-:]cloud$", entry.model):
            raise ResearchError("config", f"{entry.key}: {entry.model} is an Ollama cloud model; it would send the "
                                          "document to a remote service and is not a local model")
        self.entry, self.base, self._transport = entry, base.rstrip("/"), transport
        self.last_attempts, self._identity = [], None

    def _get(self, path: str, body: dict | None = None) -> dict:
        try:
            status, data = self._transport("POST" if body is not None else "GET", self.base + path,
                                           None if body is None else json.dumps(body).encode(), 30.0)
        except _NETWORK_ERRORS as error:
            raise ResearchError("unavailable", f"Ollama is not reachable at {self.base} ({type(error).__name__}); "
                                               "start it with 'ollama serve'") from None
        if status != 200:
            raise ResearchError("not_found" if status == 404 else "unavailable", f"Ollama {path}: HTTP {status}")
        return json.loads(data)

    def identify(self) -> dict:
        """Version, digest, parameter size, quantization and context length as Ollama reports them."""
        if self._identity is None:
            show = self._get("/api/show", {"model": self.entry.model})
            if show.get("remote_host") or show.get("remote_model"):
                raise ResearchError("config", f"{self.entry.model} is served remotely ({show.get('remote_host')}); "
                                              "it is not a local model")
            tags = self._get("/api/tags").get("models") or []
            tag = next((m for m in tags if m.get("name") == self.entry.model or m.get("model") == self.entry.model), {})
            details, info = show.get("details") or {}, show.get("model_info") or {}
            self._identity = {
                "runtime": "ollama", "runtime_version": self._get("/api/version").get("version"),
                "digest": tag.get("digest"), "size_bytes": tag.get("size"), "family": details.get("family"),
                "parameter_size": details.get("parameter_size"), "quantization": details.get("quantization_level"),
                "format": details.get("format"),
                "native_context_length": next((v for k, v in info.items() if k.endswith(".context_length")), None)}
        return self._identity

    def memory(self) -> dict | None:
        """What the loaded model occupies (``/api/ps``): total and the part in GPU memory."""
        try:
            running = self._get("/api/ps").get("models") or []
        except ResearchError:
            return None
        for model in running:
            if model.get("name") == self.entry.model or model.get("model") == self.entry.model:
                return {"loaded_bytes": model.get("size"), "gpu_bytes": model.get("size_vram"),
                        "context_length": model.get("context_length")}
        return None

    def complete(self, messages: list[dict], *, max_output_tokens: int) -> Reply:
        options = {"num_predict": max_output_tokens}
        for name, value in (("num_ctx", self.entry.context_window), ("temperature", self.entry.temperature),
                            ("seed", self.entry.seed)):
            if value is not None:
                options[name] = value
        mode = self.entry.format_mode
        if mode not in ("schema", "json", "none"):
            raise ResearchError("config", f"{self.entry.key}: format_mode must be schema, json or none")
        body = {"model": self.entry.model, "messages": messages, "stream": False, "options": options}
        if mode == "schema" and self.response_schema:
            body["format"] = self.response_schema
        elif mode != "none":
            body["format"] = "json"
        if self.entry.think is not None:
            body["think"] = self.entry.think
        attempt = {"started_at": _now(), "path": "/api/chat",
                   "parameters": {k: v for k, v in body.items() if k not in ("messages", "format")}
                   | {"format": "json_schema" if isinstance(body.get("format"), dict) else body.get("format")}}
        self.last_attempts = [attempt]
        started = time.monotonic()
        try:
            status, data = self._transport("POST", self.base + "/api/chat", json.dumps(body).encode(),
                                           self.entry.timeout_seconds)
        except _NETWORK_ERRORS as error:
            attempt.update(outcome="unknown", error=type(error).__name__, seconds=round(time.monotonic() - started, 2))
            raise UnknownOutcome(type(error).__name__) from None
        seconds = round(time.monotonic() - started, 2)
        try:
            parsed = json.loads(data)
        except ValueError:
            parsed = {}
        attempt.update(status=status, seconds=seconds)
        if status != 200 or not isinstance(parsed.get("message"), dict):
            attempt.update(outcome="failed_http", error_message=str(parsed.get("error") or "")[:300])
            raise ResearchError("not_found" if status == 404 else "bad_request" if status == 400 else "unavailable",
                                f"Ollama answered HTTP {status}: {attempt['error_message']}")
        prompt_tokens, completion_tokens = parsed.get("prompt_eval_count"), parsed.get("eval_count")
        timings = {k: round(parsed[k] / 1e9, 3) for k in ("total_duration", "load_duration", "prompt_eval_duration",
                                                          "eval_duration") if isinstance(parsed.get(k), int)}
        # The same shape as an OpenAI answer, so one ledger and one archive serve both.
        attempt.update(outcome="completed", response={
            "model": parsed.get("model"), "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
            "content": parsed["message"].get("content"), "thinking": parsed["message"].get("thinking"),
            "done_reason": parsed.get("done_reason"), "timings": timings})
        window = self.entry.context_window
        if window and isinstance(prompt_tokens, int) and prompt_tokens >= window - 8:
            raise ResearchError("input_truncated_by_server",
                                f"the prompt filled the whole context window of {window} tokens; Ollama cuts longer "
                                "input silently. Use a larger context window or the structured method")
        finish = {"stop": "stop", "length": "length"}.get(parsed.get("done_reason"), parsed.get("done_reason"))
        if not (parsed["message"].get("content") or "").strip() and finish != "length":
            raise ResearchError("invalid_response", "the model returned no answer text (only hidden reasoning or "
                                                    "nothing); try another --format-mode or a higher output limit")
        return Reply(parsed["message"].get("content") or "", prompt_tokens, completion_tokens, None, None,
                     parsed.get("model"), finish, None, seconds, list(self.last_attempts))


class OpenAIAdapter(_Base):
    """An OpenAI-compatible chat-completions endpoint: an API, or a local server."""

    def __init__(self, entry: ModelEntry, *, transport=None, env=os.environ):
        if not entry.base_url:
            raise ResearchError("config", f"{entry.key}: base_url is required")
        local = is_loopback(entry.base_url)
        if entry.location == "local" and not local:
            raise ResearchError("config", f"{entry.key}: location is local but {entry.base_url} is not this machine")
        if entry.location == "api" and local:
            raise ResearchError("config", f"{entry.key}: location is api but the endpoint is this machine")
        key = env.get(entry.api_key_env) if entry.api_key_env else None
        if entry.location == "api" and not key:
            raise ResearchError("config", f"{entry.key}: the API key is read from ${entry.api_key_env or '...'}; "
                                          "it is not set")
        self.entry, self._key = entry, key or None
        spec = ModelSpec(name=entry.model, accept_reported=entry.accept_reported,
                         token_parameter=entry.token_parameter, json_mode=True,
                         reasoning_effort=entry.reasoning_effort, temperature=entry.temperature,
                         timeout_seconds=entry.timeout_seconds)
        kwargs = {} if transport is None else {"transport": transport}
        self.model = ExperimentModel(spec, base_url=entry.base_url, api_key=self._key,
                                     trusted_endpoints=(entry.base_url,) if local else (), **kwargs)

    @property
    def last_attempts(self) -> list:
        return self.model.last_attempts

    def identify(self, opener=None) -> dict:
        """``GET /models/{model}``: free, shows that the endpoint knows the model."""
        check = endpoint_check(self.entry.base_url, self._key, self.entry.model, opener=opener)
        return {"runtime": "openai-compatible", "endpoint_host": check.get("endpoint_host"),
                "model_known": check.get("known"), "status": check.get("status"), "owned_by": check.get("owned_by"),
                "pinned_reported_model": self.model.pinned_model}

    def complete(self, messages: list[dict], *, max_output_tokens: int) -> Reply:
        return self.model.complete(messages, max_output_tokens=max_output_tokens)


class MockAdapter(_Base):
    """``reply`` is a function ``(messages) -> str``. Token counts are characters / 4."""

    def __init__(self, entry: ModelEntry, reply):
        self.entry, self._reply, self.last_attempts, self.requests = entry, reply, [], []

    def identify(self) -> dict:
        return {"runtime": "mock", "note": "no language model; deterministic replies"}

    def complete(self, messages: list[dict], *, max_output_tokens: int) -> Reply:
        self.requests.append(messages)
        text = self._reply(messages)
        usage = {"prompt_tokens": sum(len(m["content"]) for m in messages) // 4, "completion_tokens": len(text) // 4}
        self.last_attempts = [{"started_at": _now(), "outcome": "completed", "status": 200, "seconds": 0.0,
                               "response": {"model": self.entry.model, "usage": usage, "content": text}}]
        return Reply(text, usage["prompt_tokens"], usage["completion_tokens"], None, None, self.entry.model, "stop",
                     None, 0.0, list(self.last_attempts))


_SENTENCE_END = re.compile(r"(?<=[a-zäöüß)]\.)\s+(?=[A-ZÄÖÜ])")


def builtin_mock(faulty: bool = False):
    """A stand-in "model" for trying the tools: every sentence with a digit on the first page it
    is given becomes a statement with its real wording as quotation. ``faulty`` adds one invented
    quotation and one wrong page, to show how the checks report them."""
    def reply(messages):
        user = messages[-1]["content"]
        answer = "Dokumentkennung" in messages[0]["content"]
        staged = re.findall(r'=== Dokument (\S+) \| PDF-Seite (\d+) \| Aussage \S+ ===\n[^\n]*\nAussage: ([^\n]*)\nZitat: "(.*?)"(?=\n\n|\n<<<)',
                            user, re.S)
        if answer and staged:      # stage 2 of qa-structured: repeat the first statements it was given
            statements = [{"id": f"A{i}", "text": text, "category": "reported_figure", "speaker": "unknown",
                           "entities": [], "numbers": [], "dates": [], "doc_id": doc, "page": int(page), "quote": quote,
                           "uncertainty": "none", "uncertainty_note": ""}
                          for i, (doc, page, text, quote) in enumerate(staged[:4], 1)]
            return json.dumps({"answer": " ".join(s["text"] for s in statements[:2]), "answerable": "partly",
                               "statements": statements, "gaps": "Mock-Modell: keine inhaltliche Prüfung."},
                              ensure_ascii=False)
        header = re.search(r"=== Dokument (\S+) \| PDF-Seite (\d+)[^\n]*\n", user)
        doc_id, page = (header.group(1), int(header.group(2))) if header else ("", 1)
        body = user[header.end():] if header else user
        body = body.split("=== Dokument", 1)[0].split("<<<", 1)[0]
        statements = []
        for quote in _SENTENCE_END.split(" ".join(body.split())):
            if not 40 <= len(quote) <= 380 or not re.search(r"\d", quote) or len(statements) >= 6:
                continue
            item = {"id": f"A{len(statements) + 1}", "text": quote, "category": "reported_figure",
                    "speaker": "unknown", "entities": [], "dates": [], "page": page, "quote": quote,
                    "numbers": [{"value": n, "unit": "", "meaning": ""} for n in re.findall(r"\d[\d.,]*", quote)[:3]],
                    "uncertainty": "none", "uncertainty_note": ""}
            if answer:
                item["doc_id"] = doc_id
            statements.append(item)
        if faulty and statements:
            invented = dict(statements[0], id="A90", text="Erfundene Aussage mit 99 Fällen.",
                            quote="Dieser Satz mit 99 Fällen steht nirgends im Dokument.")
            wrong = dict(statements[-1], id="A91", page=page + 1)
            statements += [invented, wrong]
        if answer:
            return json.dumps({"answer": " ".join(s["text"] for s in statements[:2]), "answerable": "partly",
                               "statements": statements, "gaps": "Mock-Modell: keine inhaltliche Prüfung."},
                              ensure_ascii=False)
        return json.dumps({"summary": "Mock-Zusammenfassung: Sätze mit Zahlen der ersten Seite.",
                           "statements": statements, "entities": [], "relations": [], "contradictions": []},
                          ensure_ascii=False)
    return reply


def create(entry: ModelEntry, *, allow_external: bool = False, local_only: bool = False, transport=None,
           env=os.environ):
    """Build the adapter of ``entry``. An API model needs ``allow_external``; ``local_only``
    (``OI_BENCH_LOCAL_ONLY=1``) refuses every API model whatever else is set."""
    if entry.location == "api":
        if local_only:
            raise ResearchError("config", f"{entry.key} is an API model; local-only mode is on")
        if not allow_external:
            raise ResearchError("config", f"{entry.key} is an API model: document text would be sent to "
                                          f"{urllib.parse.urlsplit(entry.base_url).hostname}. Re-run with "
                                          "--allow-external if that is intended")
    if entry.adapter == "mock":
        return MockAdapter(entry, builtin_mock(faulty=entry.model.endswith("faulty")))
    if entry.adapter == "ollama":
        return OllamaAdapter(entry, **({} if transport is None else {"transport": transport}))
    return OpenAIAdapter(entry, transport=transport, env=env)

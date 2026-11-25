"""Provider-independent chat-model adapter for OpenAI-compatible APIs.

Works with hosted services and self-hosted servers (vLLM, Ollama, LM Studio, ...)
that implement ``POST {base_url}/chat/completions``. Model name, endpoint and key
come from configuration only. The API key is never logged, printed or included in
error messages; prompts and responses are not logged.
"""

from dataclasses import dataclass, field
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from open_intelligence import tls

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class ModelError(Exception):
    """kind: config | auth | not_found | rate_limited | unavailable | bad_request | invalid_response"""

    def __init__(self, kind: str, message: str):
        self.kind = kind
        super().__init__(message)


class GuardedModel:
    """A model whose every request is authorized right before it is sent (C1.0c, ADR-071): ``check()`` is
    the one central decision (``data.protection.authorize`` for external model processing). A protection
    level made stricter while a long run is going stops the next request; nothing more is sent."""

    def __init__(self, model, check):
        self._model, self._check = model, check
        self.config = model.config

    def __getattr__(self, name):
        return getattr(self._model, name)

    def complete(self, messages: list[dict]):
        try:
            self._check()
        except Exception as error:  # noqa: BLE001 - any refusal or unreadable state stops sending (fail closed)
            raise ModelError("config", f"not sent: {getattr(error, 'detail', '') or error}") from None
        return self._model.complete(messages)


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

    def __post_init__(self):
        scheme = _origin(self.base_url)[0]
        if scheme == "http" and not self.is_trusted:
            raise ModelError("config", "plain HTTP is only allowed for an endpoint listed in "
                                       "OI_TRUSTED_MODEL_ENDPOINTS")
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
        return {"endpoint_host": self.host, "base_url": self.base_url.rstrip("/"), "model": self.model,
                "max_output_tokens": self.max_output_tokens, "temperature": self.temperature,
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
                      api_key=env.get("OI_MODEL_API_KEY") or None,
                      timeout=number("OI_MODEL_TIMEOUT") or 120.0,
                      max_output_tokens=number("OI_MODEL_MAX_OUTPUT_TOKENS", int) or 8000,
                      price_input_per_mtok=number("OI_MODEL_PRICE_INPUT_PER_MTOK"),
                      price_output_per_mtok=number("OI_MODEL_PRICE_OUTPUT_PER_MTOK"),
                      trusted_endpoints=parse_trusted_endpoints(env.get("OI_TRUSTED_MODEL_ENDPOINTS")))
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


def _post(url: str, body: bytes, headers: dict, timeout: float):
    """Return (status, headers, body bytes). No redirects are followed."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect, tls.https_handler())
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        data = response.read(MAX_RESPONSE_BYTES + 1)
        return response.status if hasattr(response, "status") else response.code, \
            {k.lower(): v for k, v in response.headers.items()}, data


def _provider_message(data: bytes, secret: str | None) -> str:
    """Short provider error text, with any echoed secret removed."""
    try:
        parsed = json.loads(data)
        message = parsed.get("error", parsed)
        message = message.get("message", "") if isinstance(message, dict) else str(message)
    except (ValueError, AttributeError):
        message = ""
    message = " ".join(str(message).split())[:300]
    if secret:
        message = message.replace(secret, "[redacted]")
    return message


class OpenAICompatibleModel:
    """Chat completions over HTTP. ``post`` is injectable for tests."""

    def __init__(self, config: ModelConfig, *, post=_post, sleep=time.sleep):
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
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as error:
                if retries < 2:
                    retries += 1
                    self._sleep(2 * retries)
                    continue
                raise ModelError("unavailable", f"model endpoint {self.config.host} unreachable "
                                                f"({type(error).__name__})") from None
            if status == 200:
                break
            message = _provider_message(data, self.config.api_key)
            lowered = message.lower()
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
                raise ModelError("not_found", f"model or endpoint not found (HTTP 404): {message}")
            if status in (429, 500, 502, 503, 504) and retries < 2:
                retries += 1
                wait = response_headers.get("retry-after", "")
                self._sleep(min(30.0, float(wait)) if wait.replace(".", "", 1).isdigit() else 5.0 * retries)
                continue
            if status == 429:
                raise ModelError("rate_limited", f"model endpoint rate-limited the request (HTTP 429): {message}")
            if status >= 500:
                raise ModelError("unavailable", f"model endpoint error (HTTP {status})")
            raise ModelError("bad_request", f"model endpoint rejected the request (HTTP {status}): {message}")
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
                          parsed.get("model"), choice.get("finish_reason"))

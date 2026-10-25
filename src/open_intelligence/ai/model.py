"""Provider-independent chat-model adapter for OpenAI-compatible APIs.

Works with hosted services and self-hosted servers (vLLM, Ollama, LM Studio, ...)
that implement ``POST {base_url}/chat/completions``. Model name, endpoint and key
come from configuration only. The API key is never logged, printed or included in
error messages; prompts and responses are not logged.
"""

from dataclasses import dataclass, field
import ipaddress
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class ModelError(Exception):
    """kind: config | auth | not_found | rate_limited | unavailable | bad_request | invalid_response"""

    def __init__(self, kind: str, message: str):
        self.kind = kind
        super().__init__(message)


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
    allow_http: bool = False

    def __post_init__(self):
        parts = urllib.parse.urlsplit(self.base_url or "")
        if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password:
            raise ModelError("config", "model base URL must be an http(s) URL without credentials")
        if parts.scheme == "http" and not (self.allow_http or self.is_local):
            raise ModelError("config", "plain HTTP is only allowed for a local model server "
                                       "or with OI_MODEL_ALLOW_HTTP=1 (e.g. inside a VPN)")
        if not (self.model or "").strip() or len(self.model) > 200:
            raise ModelError("config", "a model name is required (--model or OI_MODEL)")
        if self.timeout <= 0 or not 1 <= self.max_output_tokens <= 200_000:
            raise ModelError("config", "invalid timeout or output-token limit")

    @property
    def host(self) -> str:
        return urllib.parse.urlsplit(self.base_url).hostname.lower()

    @property
    def is_local(self) -> bool:
        """Loopback or private-network endpoint (self-hosted on this host or LAN/VPN)."""
        host = self.host
        # *.ts.net are Tailscale MagicDNS names, reachable only inside the tailnet.
        if host == "localhost" or host.endswith((".localhost", ".ts.net")):
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return (address.is_loopback or address.is_private
                or address in ipaddress.ip_network("100.64.0.0/10"))  # CGNAT range used by Tailscale

    def describe(self) -> dict:
        """Safe description for reports (no key)."""
        return {"endpoint_host": self.host, "base_url": self.base_url.rstrip("/"), "model": self.model,
                "max_output_tokens": self.max_output_tokens, "temperature": self.temperature,
                "timeout_seconds": self.timeout, "authenticated": bool(self.api_key),
                "endpoint_is_local": self.is_local}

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
                      allow_http=env.get("OI_MODEL_ALLOW_HTTP") == "1")
        if not values["base_url"]:
            raise ModelError("config", "no model endpoint configured (--base-url or OI_MODEL_BASE_URL)")
        values.update({k: v for k, v in overrides.items() if v is not None})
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
    opener = urllib.request.build_opener(NoRedirect)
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

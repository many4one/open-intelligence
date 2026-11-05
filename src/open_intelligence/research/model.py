"""The model access of the research runner: the existing OpenAI-compatible adapter
(``ai.model``) with fixed, recorded request parameters and a strict identity check.

- The request parameters come from the run configuration and are sent from the first request
  on (token parameter, JSON mode, optional reasoning effort, optional temperature). If the
  adapter had to change any of them to get an answer (it adjusts on some HTTP 400 messages),
  the request counts as failed: ``parameters_changed``.
- The service must report the model it used. A missing name, or one that is neither the
  requested name nor that name with a date suffix (``gpt-5.1-2025-11-13``), stops the run:
  ``model_mismatch``. Prefix variants such as ``gpt-5.1-chat-latest`` are rejected. All
  requests of a run must report the same name.
- Every request is sent exactly once. A network failure or timeout ends it (``UnknownOutcome``:
  it may have been billed); any HTTP error ends it too (``HTTPFailure``), so the adapter never
  retries a 429 or 5xx and never adjusts a parameter after a 400. Every attempt is recorded:
  parameters (never the key, never message texts, only their SHA-256 and length), status,
  error code, timing, the response body, usage details.
- Server-side truncation of the input (a local server with a small context window) is detected
  from the reported prompt tokens: fewer than ``min_tokens_per_char`` tokens per character stops
  the run (``input_truncated_by_server``).

Nothing here is specific to one provider; a local server (Ollama, vLLM, llama.cpp) works with a
configuration that names its model exactly as the server reports it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from open_intelligence.ai import model as ai_model
from open_intelligence.ai.model import ModelConfig, ModelError, OpenAICompatibleModel

FATAL = ("model_mismatch", "parameters_changed", "auth", "not_found", "config", "budget", "unavailable",
         "rate_limited", "input_truncated_by_server")
_NETWORK_ERRORS = (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError)


class ResearchError(Exception):
    def __init__(self, kind: str, message: str):
        self.kind = kind
        super().__init__(message)

    @property
    def fatal(self) -> bool:
        return self.kind in FATAL


class UnknownOutcome(Exception):
    """A network failure or timeout: the request may have been processed and billed."""


class HTTPFailure(Exception):
    """A non-200 answer. Raised inside the transport so that the adapter neither retries (429, 5xx)
    nor adjusts parameters (400): every request of the experiment is sent exactly once."""

    def __init__(self, status: int, message: str, code: str | None):
        self.status, self.message, self.code = status, message, code
        super().__init__(f"HTTP {status}" + (f" ({code})" if code else "") + (f": {message}" if message else ""))

    @property
    def kind(self) -> str:
        if self.status in (401, 403):
            return "auth"
        if self.status == 404:
            return "not_found"
        if self.status == 429:
            return "rate_limited"       # includes project_spend_limit_exceeded / insufficient_quota
        if self.status >= 500:
            return "unavailable"
        return "bad_request"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    accept_reported: str = "exact_or_dated_snapshot"     # or "exact"
    token_parameter: str = "max_completion_tokens"       # or "max_tokens"
    json_mode: bool = True
    reasoning_effort: str | None = None
    temperature: float | None = None
    timeout_seconds: float = 600.0
    min_tokens_per_char: float = 1 / 12

    @classmethod
    def from_config(cls, data: dict) -> "ModelSpec":
        if not isinstance(data, dict) or not str(data.get("name") or "").strip():
            raise ResearchError("config", "the run configuration needs model.name")
        spec = cls(name=str(data["name"]).strip(),
                   accept_reported=data.get("accept_reported", "exact_or_dated_snapshot"),
                   token_parameter=data.get("token_parameter", "max_completion_tokens"),
                   json_mode=bool(data.get("json_mode", True)),
                   reasoning_effort=data.get("reasoning_effort"),
                   temperature=data.get("temperature"),
                   timeout_seconds=float(data.get("timeout_seconds", 600)),
                   min_tokens_per_char=float(data.get("min_tokens_per_char", 1 / 12)))
        if spec.accept_reported not in ("exact", "exact_or_dated_snapshot"):
            raise ResearchError("config", "model.accept_reported must be exact or exact_or_dated_snapshot")
        if spec.token_parameter not in ("max_tokens", "max_completion_tokens"):
            raise ResearchError("config", "model.token_parameter must be max_tokens or max_completion_tokens")
        if spec.reasoning_effort is not None and spec.reasoning_effort not in ("none", "minimal", "low", "medium", "high"):
            raise ResearchError("config", "model.reasoning_effort must be none, minimal, low, medium, high or null")
        return spec

    def accepts(self, reported: str | None) -> bool:
        if not reported:
            return False
        if reported == self.name:
            return True
        return self.accept_reported == "exact_or_dated_snapshot" and bool(
            re.fullmatch(re.escape(self.name) + r"-\d{4}-\d{2}-\d{2}", reported))

    def expected_parameters(self) -> dict:
        return {self.token_parameter: None, "response_format": {"type": "json_object"} if self.json_mode else None,
                "reasoning_effort": self.reasoning_effort, "temperature": self.temperature}


@dataclass
class Reply:
    text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    cached_tokens: int | None
    reasoning_tokens: int | None
    reported_model: str | None
    finish_reason: str | None
    system_fingerprint: str | None
    seconds: float
    attempts: list


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExperimentModel:
    def __init__(self, spec: ModelSpec, *, base_url: str, api_key: str | None, trusted_endpoints=(),
                 transport=ai_model._post, sleep=time.sleep):
        self.spec, self._transport = spec, transport
        self.config = ModelConfig(base_url, spec.name, api_key, timeout=spec.timeout_seconds, max_output_tokens=1000,
                                  temperature=spec.temperature, trusted_endpoints=tuple(trusted_endpoints))
        self.client = OpenAICompatibleModel(self.config, post=self._post, sleep=sleep)
        self.client._token_param = spec.token_parameter
        self.client._send_temperature = spec.temperature is not None
        self.client._json_mode = spec.json_mode
        original = self.client._body

        def body(messages):
            data = json.loads(original(messages))
            if spec.reasoning_effort is not None:
                data["reasoning_effort"] = spec.reasoning_effort
            return json.dumps(data).encode()
        self.client._body = body
        self._attempts: list[dict] = []
        self.last_attempts: list[dict] = []   # every HTTP attempt of the latest request, also after an error
        self.pinned_model: str | None = None

    def describe(self) -> dict:
        return {**self.config.describe(), "spec": self.spec.__dict__, "pinned_reported_model": self.pinned_model}

    def _post(self, url, body, headers, timeout):
        sent = json.loads(body)
        messages = sent.pop("messages", [])
        attempt = {"started_at": _now(), "path": urllib.parse.urlparse(url).path, "parameters": sent,
                   "messages": [{"role": m.get("role"), "chars": len(m.get("content") or ""),
                                 "sha256": sha256((m.get("content") or "").encode("utf-8")).hexdigest()}
                                for m in messages]}
        started = time.monotonic()
        try:
            status, response_headers, data = self._transport(url, body, headers, timeout)
        except _NETWORK_ERRORS as error:
            attempt.update(outcome="unknown", error=type(error).__name__, seconds=round(time.monotonic() - started, 2))
            self._attempts.append(attempt)
            raise UnknownOutcome(type(error).__name__) from None
        attempt.update(status=status, seconds=round(time.monotonic() - started, 2),
                       request_id=response_headers.get("x-request-id"))
        try:
            parsed = json.loads(data)
        except ValueError:
            parsed = None
        attempt["response"] = parsed if status == 200 else None
        if status == 200:
            attempt["outcome"] = "completed"
            self._attempts.append(attempt)
            return status, response_headers, data
        code = None
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            code = parsed["error"].get("code") or parsed["error"].get("type")
        attempt.update(error_message=ai_model._provider_message(data, self.config.api_key), error_code=code,
                       # a server error may come after the request was processed: counted as possibly billed
                       outcome="unknown" if status >= 500 else "failed_http")
        self._attempts.append(attempt)
        raise HTTPFailure(status, attempt["error_message"], code)

    def complete(self, messages: list[dict], *, max_output_tokens: int) -> Reply:
        self.client.config = replace(self.config, max_output_tokens=max_output_tokens)
        self._attempts = []
        started = time.monotonic()
        try:
            reply = self.client.complete(messages)
        except HTTPFailure as error:
            raise ResearchError(error.kind, str(error)) from None
        except ModelError as error:
            raise ResearchError(error.kind, str(error)) from None
        finally:
            attempts = self.last_attempts = list(self._attempts)
        seconds = round(time.monotonic() - started, 2)
        final = attempts[-1] if attempts else {}
        usage = ((final.get("response") or {}).get("usage") or {})
        details_in = usage.get("prompt_tokens_details") or {}
        details_out = usage.get("completion_tokens_details") or {}
        result = Reply(reply.text, reply.prompt_tokens, reply.completion_tokens, details_in.get("cached_tokens"),
                       details_out.get("reasoning_tokens"), reply.reported_model, reply.finish_reason,
                       (final.get("response") or {}).get("system_fingerprint"), seconds, attempts)
        sent = final.get("parameters") or {}
        for name, value in self.spec.expected_parameters().items():
            if name == self.spec.token_parameter:
                if sent.get(name) != max_output_tokens:
                    raise ResearchError("parameters_changed", f"the request was sent without {name}={max_output_tokens}")
            elif value is None:
                if name in sent:
                    raise ResearchError("parameters_changed", f"the request carried {name} although none is configured")
            elif sent.get(name) != value:
                raise ResearchError("parameters_changed", f"the request was sent with {name}={sent.get(name)!r}, "
                                                          f"configured {value!r}")
        if not self.spec.accepts(reply.reported_model):
            raise ResearchError("model_mismatch", f"the service reported model {reply.reported_model!r}; requested "
                                                  f"{self.spec.name!r}; no substitution is accepted")
        if self.pinned_model is None:
            self.pinned_model = reply.reported_model
        elif reply.reported_model != self.pinned_model:
            raise ResearchError("model_mismatch", f"the service switched from {self.pinned_model!r} to "
                                                  f"{reply.reported_model!r} within the run")
        return result

    def check_input_kept(self, reply: Reply, input_chars: int):
        if reply.prompt_tokens is not None and input_chars > 2000 \
                and reply.prompt_tokens < input_chars * self.spec.min_tokens_per_char:
            raise ResearchError("input_truncated_by_server", f"{input_chars:,} characters were sent but the server "
                                                             f"counted only {reply.prompt_tokens:,} prompt tokens; the "
                                                             "server probably cut the input (context window)")


def endpoint_check(base_url: str, api_key: str | None, model: str, *, timeout: float = 30.0, opener=None) -> dict:
    """``GET {base_url}/models/{model}``: a free metadata request, no model invocation. Shows
    whether the endpoint knows the model; it does not show that chat completions accept it."""
    url = base_url.rstrip("/") + "/models/" + urllib.parse.quote(model, safe="")
    headers = {"Accept": "application/json", "User-Agent": "OpenIntelligence/0.1"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(url, headers=headers, method="GET")
    result = {"request": "GET /models/{model}", "model": model, "billed": False,
              "endpoint_host": urllib.parse.urlparse(base_url).hostname,
              "endpoint_is_openai": urllib.parse.urlparse(base_url).hostname == "api.openai.com"}
    try:
        response = (opener or urllib.request.urlopen)(request, timeout=timeout)
        with response:
            status, data = response.status, response.read(65536)
    except urllib.error.HTTPError as error:
        status, data = error.code, error.read(65536)
    except _NETWORK_ERRORS as error:
        return {**result, "status": None, "error": type(error).__name__}
    try:
        parsed = json.loads(data)
    except ValueError:
        parsed = {}
    result.update(status=status, id=parsed.get("id") if isinstance(parsed, dict) else None,
                  owned_by=parsed.get("owned_by") if isinstance(parsed, dict) else None,
                  known=status == 200 and isinstance(parsed, dict) and parsed.get("id") == model)
    if status != 200:
        result["error_message"] = ai_model._provider_message(data, api_key)
    return result

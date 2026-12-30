"""The adapter for the Anthropic Messages API (ADR-082, point 9): what it sends, what it reads, and that it sends
through the guard only. No network: a function stands in for the guard's ``post``."""
import hashlib
import json

import pytest

from open_intelligence.ai import model as model_module
from open_intelligence.ai.model import (ANTHROPIC_VERSION, AnthropicModel, ModelConfig, ModelError,
                                        OpenAICompatibleModel, _answer_digest, guarded)

SECRET = "sk-ant-test-SECRET-0123456789"
ASKED = [{"role": "system", "content": "Du schreibst sachlich."}, {"role": "user", "content": "Schreibe den Entwurf."}]


def message(*texts, stop="end_turn", extra=()):
    blocks = [*extra, *({"type": "text", "text": text} for text in texts)]
    return json.dumps({"type": "message", "role": "assistant", "model": "claude-served", "content": blocks,
                       "stop_reason": stop, "usage": {"input_tokens": 1200, "output_tokens": 340}}).encode()


class Endpoint:
    def __init__(self, *answers):
        self.requests, self.answers = [], list(answers)

    def __call__(self, url, body, headers, timeout):
        self.requests.append((url, json.loads(body), headers, timeout))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        status, data, *rest = answer if isinstance(answer, tuple) else (200, answer)
        return status, (rest[0] if rest else {}), data


def config(**changes):
    values = dict(base_url="https://api.anthropic.com/v1", model="claude-opus-5-5", api_key=SECRET, provider="anthropic")
    values.update(changes)
    return ModelConfig(**values)


SLEPT = []


def asked(endpoint, **changes):
    SLEPT.clear()
    return AnthropicModel(config(**changes), post=endpoint, sleep=SLEPT.append).complete(ASKED)


def test_the_request_is_a_message_request_with_the_system_text_apart():
    endpoint = Endpoint(message("Der Entwurf."))
    asked(endpoint, max_output_tokens=4000, timeout=300.0)
    (url, body, headers, timeout), = endpoint.requests
    assert url == "https://api.anthropic.com/v1/messages" and timeout == 300.0
    assert body == {"model": "claude-opus-5-5", "max_tokens": 4000, "system": "Du schreibst sachlich.",
                    "messages": [{"role": "user", "content": "Schreibe den Entwurf."}]}
    assert headers["anthropic-version"] == ANTHROPIC_VERSION and headers["Authorization"] == "Bearer " + SECRET


def test_no_sampling_parameter_is_sent_whatever_the_configuration_says():
    endpoint = Endpoint(message("x"))
    asked(endpoint, temperature=0.7)
    assert not {"temperature", "top_p", "top_k", "response_format"} & set(endpoint.requests[0][1])


@pytest.mark.parametrize("base, url", [("https://api.anthropic.com/v1", "https://api.anthropic.com/v1/messages"),
                                       ("https://api.anthropic.com/v1/", "https://api.anthropic.com/v1/messages"),
                                       ("http://127.0.0.1:8080/v1", "http://127.0.0.1:8080/v1/messages")])
def test_the_request_goes_below_the_configured_address_and_nowhere_else(base, url):
    """The class of the endpoint is derived from the configured address before a run and from the request's
    address at each request: the adapter adds only its route, so the two cannot disagree."""
    endpoint = Endpoint(message("x"))
    asked(endpoint, base_url=base)
    assert endpoint.requests[0][0] == url


def test_the_answer_is_the_text_blocks_in_order_and_nothing_else():
    data = message("Erster Teil. ", "Zweiter Teil.", extra=[{"type": "thinking", "thinking": "", "signature": "s"}])
    reply = asked(Endpoint(data))
    assert reply.text == "Erster Teil. Zweiter Teil."
    assert (reply.prompt_tokens, reply.completion_tokens, reply.reported_model) == (1200, 340, "claude-served")
    assert reply.finish_reason == "end_turn" and reply.response_sha256 == hashlib.sha256(data).hexdigest()


def test_the_proof_names_the_digest_of_exactly_the_text_the_adapter_returns():
    """What is taken over later is compared with this digest (KnowledgeStore.propose): the two must be one text."""
    data = message("Erster Teil. ", "Zweiter Teil.", extra=[{"type": "thinking", "thinking": "", "signature": "s"}])
    reply = asked(Endpoint(data))
    assert _answer_digest(data, "/v1/messages") == hashlib.sha256(reply.text.encode()).hexdigest()


def test_the_digest_is_read_in_the_shape_of_the_route_the_request_went_to():
    chat = json.dumps({"choices": [{"message": {"content": "Antwort"}}]}).encode()
    both = json.dumps({"choices": [{"message": {"content": "A"}}], "type": "message",
                       "content": [{"type": "text", "text": "B"}]}).encode()
    digest = lambda text: hashlib.sha256(text.encode()).hexdigest()
    assert _answer_digest(chat) == _answer_digest(chat, "/v1/chat/completions") == digest("Antwort")
    assert _answer_digest(both, "/v1/chat/completions") == digest("A") and _answer_digest(both, "/v1/messages") == digest("B")
    assert _answer_digest(chat, "/v1/messages") is None and _answer_digest(message("B"), "/v1/chat/completions") is None
    for other in (b"no json", b"[]", b'{"type": "error"}', message(), json.dumps({"type": "message", "content": [
            {"type": "text", "text": 7}]}).encode()):
        assert _answer_digest(other, "/v1/messages") is None and _answer_digest(other) is None


def test_a_declined_request_is_an_error_of_its_own_and_gives_no_text():
    with pytest.raises(ModelError) as caught:
        asked(Endpoint(message("Das kann ich nicht.", stop="refusal")))
    assert caught.value.kind == "refused"


def test_an_answer_cut_off_at_the_limit_says_so():
    assert asked(Endpoint(message("Halber Sa", stop="max_tokens"))).finish_reason == "max_tokens"


def test_a_limit_used_up_before_any_text_is_named_as_that():
    """Thinking counts against the limit: the answer then has a thinking block, no text, and this stop reason."""
    with pytest.raises(ModelError) as caught:
        asked(Endpoint(message(stop="max_tokens", extra=[{"type": "thinking", "thinking": "", "signature": "s"}])))
    assert caught.value.kind == "truncated" and "OI_MODEL_MAX_OUTPUT_TOKENS" in str(caught.value)


@pytest.mark.parametrize("data", [b"<html>", b"{}", b'{"type": "message", "content": []}',
                                  b'{"type": "message", "content": [{"type": "thinking", "thinking": "x"}]}'])
def test_an_answer_without_text_is_no_answer(data):
    with pytest.raises(ModelError) as caught:
        asked(Endpoint(data))
    assert caught.value.kind == "invalid_response"


@pytest.mark.parametrize("status, kind", [(401, "auth"), (403, "auth"), (404, "not_found"), (400, "bad_request"),
                                          (413, "bad_request")])
def test_a_refused_request_is_not_repeated(status, kind):
    endpoint = Endpoint((status, b'{"type": "error", "error": {"message": "the request text"}}'))
    with pytest.raises(ModelError) as caught:
        asked(endpoint)
    assert caught.value.kind == kind and len(endpoint.requests) == 1 and "request text" not in str(caught.value)


@pytest.mark.parametrize("status, kind", [(429, "rate_limited"), (500, "unavailable"), (529, "unavailable")])
def test_a_busy_endpoint_is_asked_three_times_at_most(status, kind):
    endpoint = Endpoint(*[(status, b"{}")] * 3)
    with pytest.raises(ModelError) as caught:
        asked(endpoint)
    assert caught.value.kind == kind and len(endpoint.requests) == 3


def test_a_busy_endpoint_that_answers_then_is_read_and_the_wait_is_bounded():
    endpoint = Endpoint((529, b"{}", {"retry-after": "3600"}), ConnectionError("reset"), message("Jetzt."))
    assert asked(endpoint).text == "Jetzt." and len(endpoint.requests) == 3
    assert SLEPT == [30.0, 4]
    asked(Endpoint((429, b"{}", {"retry-after": "7"}), message("x")))
    assert SLEPT == [7.0]


def test_an_endpoint_that_says_not_to_repeat_is_not_asked_again():
    endpoint = Endpoint((500, b"{}", {"x-should-retry": "false"}))
    with pytest.raises(ModelError) as caught:
        asked(endpoint)
    assert caught.value.kind == "unavailable" and len(endpoint.requests) == 1 and SLEPT == []


def test_a_request_without_an_answer_in_time_is_not_sent_again():
    """It may still be answered: each repetition would be a further paid request for the same text."""
    endpoint = Endpoint(TimeoutError("timed out"), message("zu spät"))
    with pytest.raises(ModelError) as caught:
        asked(endpoint, timeout=45.0)
    assert caught.value.kind == "unavailable" and len(endpoint.requests) == 1 and "45 s" in str(caught.value)


def test_a_request_whose_connection_broke_after_it_was_sent_is_not_sent_again():
    """It arrived, and the endpoint may bill it. Through the real connection: a server that reads and closes."""
    import http.server
    import threading
    seen = []

    class Closing(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.close_connection = True

        def log_message(self, *args):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Closing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    guard = object.__new__(model_module.ModelGuard)
    guard._decide, guard._sent = (lambda *a: "permit"), []

    def to_the_server(url, body, headers, timeout):
        return guard.post(f"http://127.0.0.1:{server.server_address[1]}/v1/messages", body, headers, timeout)
    try:
        with pytest.raises(ModelError) as caught:
            asked(to_the_server, timeout=30.0)
    finally:
        server.shutdown()
        server.server_close()
    assert caught.value.kind == "unavailable" and "not sent again" in str(caught.value) and SLEPT == []
    assert len(seen) == 1 == len(guard._sent)                # it stays in the proof as of unknown transmission


def test_an_unreachable_endpoint_is_tried_three_times():
    endpoint = Endpoint(*[ConnectionRefusedError("refused")] * 3)
    with pytest.raises(ModelError) as caught:
        asked(endpoint)
    assert caught.value.kind == "unavailable" and len(endpoint.requests) == 3


@pytest.mark.parametrize("key", [SECRET + "\n", " " + SECRET, "sk-ant\r\nX-Other: 1", "sk\x00ant"])
def test_a_key_the_http_layer_would_repeat_in_its_error_is_refused_without_being_named(key):
    with pytest.raises(ModelError) as caught:
        config(api_key=key)
    assert caught.value.kind == "config" and key.strip() not in str(caught.value) and "sk-" not in str(caught.value)


def test_a_key_read_from_a_file_with_a_line_end_is_taken_without_it():
    env = {"OI_MODEL_BASE_URL": "https://api.anthropic.com/v1", "OI_MODEL": "m", "OI_MODEL_API_KEY": SECRET + "\n"}
    assert ModelConfig.from_env(env=env).api_key == SECRET


def test_more_output_than_the_api_takes_is_refused_before_a_request():
    assert config(max_output_tokens=128_000).max_output_tokens == 128_000
    with pytest.raises(ModelError) as caught:
        config(max_output_tokens=128_001)
    assert caught.value.kind == "config"
    assert config(provider="openai", max_output_tokens=150_000).max_output_tokens == 150_000


def test_without_a_key_nothing_is_sent():
    endpoint = Endpoint(message("x"))
    with pytest.raises(ModelError) as caught:
        asked(endpoint, api_key=None)
    assert caught.value.kind == "config" and endpoint.requests == []


def test_without_a_guard_nothing_is_sent():
    with pytest.raises(ModelError) as caught:
        AnthropicModel(config()).complete(ASKED)
    assert caught.value.kind == "config" and "guard" in str(caught.value)


def test_the_provider_selects_the_adapter_and_both_send_through_the_guard():
    class Guard:
        def post(self, url, body, headers, timeout):
            raise AssertionError("not asked here")
    guard = Guard()
    claude, chat = guarded(config(), guard), guarded(config(provider="openai", base_url="https://m.example.net/v1"), guard)
    assert type(claude) is AnthropicModel and type(chat) is OpenAICompatibleModel
    assert claude._post == guard.post and chat._post == guard.post


def test_the_provider_comes_from_the_environment_and_an_unknown_one_is_refused():
    env = {"OI_MODEL_BASE_URL": "https://api.anthropic.com/v1", "OI_MODEL": "claude-opus-5-5", "OI_MODEL_API_KEY": SECRET}
    assert ModelConfig.from_env(env=env).provider == "openai"
    chosen = ModelConfig.from_env(env={**env, "OI_MODEL_PROVIDER": " Anthropic "})
    assert chosen.provider == "anthropic" and chosen.describe()["provider"] == "anthropic"
    assert chosen.describe()["temperature"] is None and ModelConfig.from_env(env=env).describe()["temperature"] == 0.0
    assert SECRET not in repr(chosen) and SECRET not in json.dumps(chosen.describe())
    with pytest.raises(ModelError) as caught:
        ModelConfig.from_env(env={**env, "OI_MODEL_PROVIDER": "elsewhere"})
    assert caught.value.kind == "config"


def test_the_adapter_brings_no_network_code_of_its_own():
    """It has no connection: the only way out of the class is the function it was given."""
    import inspect
    source = inspect.getsource(model_module.AnthropicModel)
    assert "self._post(" in source and not any(word in source for word in (
        "Connection(", "urlopen", "create_connection", "socket.socket", "urllib.request", "ssl.", "subprocess"))

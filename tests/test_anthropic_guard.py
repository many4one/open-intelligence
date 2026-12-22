"""The Anthropic adapter behind the guard (ADR-079, ADR-082 point 9): its requests are decided like any other,
the proof of a run names the digest of the text the adapter returned, and a local runtime speaking this protocol
gets the same checks. The network is replaced below the guard, as in ``test_k1_model_ways.py``."""
import hashlib
import json

import pytest

from open_intelligence.ai import model as model_module
from open_intelligence.ai.model import ModelConfig, ModelError, ModelGuard, guarded
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output, protection
from open_intelligence.data.scope import WorkspaceRegistry
from protection_fixtures import AUTHORITY, WITH_CONSENT, make_store, original, without

SECRET = "Vertrauliche Angabe 4711 zum Verfahren"
KEY = "sk-ant-geheimer-schluessel-0815"
HOSTED = "https://api.anthropic.com/v1"
LOCAL = "http://127.0.0.1:11434/v1"
MESSAGES = [{"role": "system", "content": "Schreibe sachlich."}, {"role": "user", "content": SECRET}]
ANSWER = json.dumps({"type": "message", "model": "m", "stop_reason": "end_turn", "content": [
    {"type": "thinking", "thinking": "", "signature": "s"}, {"type": "text", "text": "Der "},
    {"type": "text", "text": "Entwurf."}], "usage": {"input_tokens": 9, "output_tokens": 4}}).encode()
ALONE = [("4711", "ollama", "127.0.0.1")]


class Net:
    def __init__(self, monkeypatch, *, addresses=("203.0.113.5",), models=None):
        self.posted, self.asked = [], []
        net = self

        class Connection:
            def __init__(self, scheme, host, port, addresses, timeout):
                self.peer = addresses[0]

            def request(self, method, path, body, headers):
                if method == "GET":
                    net.asked.append(path)
                    return 200, {}, json.dumps(models or {"data": [{"id": "m"}]}).encode()
                net.posted.append((path, body, dict(headers)))
                return 200, {}, ANSWER

            def close(self):
                pass
        monkeypatch.setattr(model_module, "_resolve", lambda host, port: addresses)
        monkeypatch.setattr(model_module, "_Connection", Connection)
        monkeypatch.setattr(model_module, "_listeners", lambda port: (ALONE, "lsof"))


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    return make_store(tmp_path)


def a_model(root, workspace, authority, shas, *, url=HOSTED):
    ctx = context(root, workspace)
    guard = ModelGuard(ctx, authority, protection.originals_subject(shas), since=output.begin(ctx), env={})
    config = ModelConfig(url, "m", api_key=KEY, provider="anthropic",
                         trusted_endpoints=(url,) if url.startswith("http://") else ())
    return guard, guarded(config, guard)


def refused(call) -> str:
    with pytest.raises(ModelError) as caught:
        call()
    assert caught.value.kind == "config" and str(caught.value).startswith("not sent:"), caught.value
    assert SECRET not in str(caught.value) and KEY not in str(caught.value)
    return str(caught.value)


def test_the_hosted_api_is_an_external_endpoint_and_its_run_is_proved(root, monkeypatch):
    net = Net(monkeypatch)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    guard, model = a_model(root, "offen", WITH_CONSENT, [sha])
    reply = model.complete(MESSAGES)
    (path, body, headers), = net.posted
    assert path == "/v1/messages" and SECRET.encode() in body and reply.text == "Der Entwurf."
    proof = guard.finish()
    assert proof["external"] is True and proof["endpoint_classes"] == ["external"]
    stored = json.dumps(proof)
    assert KEY not in stored and SECRET not in stored
    assert hashlib.sha256(reply.text.encode()).hexdigest() in stored      # the digest a takeover is compared with


def test_without_the_operators_consent_for_the_run_nothing_is_sent(root, monkeypatch):
    net = Net(monkeypatch)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    _, model = a_model(root, "offen", AUTHORITY, [sha])
    refused(lambda: model.complete(MESSAGES))
    assert net.posted == []


def test_a_workspace_without_external_ai_sends_nothing_to_the_hosted_api(root, monkeypatch):
    net = Net(monkeypatch)
    sha = original(root, "streng", b"Interner Text.").sha256
    _, model = a_model(root, "streng", WITH_CONSENT, [sha])
    assert "keine_externe_ki" in refused(lambda: model.complete(MESSAGES)) and net.posted == []


def test_one_source_that_forbids_external_processing_stops_the_request(root, monkeypatch):
    net = Net(monkeypatch)
    free = original(root, "offen", b"Text 1.", name="1.txt").sha256
    bound = original(root, "offen", b"Text 2.", name="2.txt", restrictions=without(Operation.EXTERNAL_PROCESS)).sha256
    _, model = a_model(root, "offen", WITH_CONSENT, [free, bound])
    assert bound[:12] in refused(lambda: model.complete(MESSAGES)) and net.posted == []


def test_a_local_runtime_speaking_this_protocol_gets_its_model_compared(root, monkeypatch):
    listed = {"data": [{"id": "m", "digest": "sha256:" + "ab" * 32}]}
    net = Net(monkeypatch, addresses=("127.0.0.1",), models=listed)
    WorkspaceRegistry(root).register_local_runtime("streng", base_url=LOCAL, runtime="ollama", model="m",
                                                   actor="tester", model_digest="ab" * 32)
    sha = original(root, "streng", b"Interner Text.").sha256
    guard, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    assert model.complete(MESSAGES).text == "Der Entwurf."
    assert net.asked == ["/v1/models"] and [p for p, _, _ in net.posted] == ["/v1/messages"]
    proof = guard.finish()
    assert proof["external"] is False and proof["local_verification"] == ["verified"]


def test_a_local_runtime_serving_another_model_file_is_refused(root, monkeypatch):
    net = Net(monkeypatch, addresses=("127.0.0.1",), models={"data": [{"id": "m", "digest": "sha256:" + "cd" * 32}]})
    WorkspaceRegistry(root).register_local_runtime("streng", base_url=LOCAL, runtime="ollama", model="m",
                                                   actor="tester", model_digest="ab" * 32)
    sha = original(root, "streng", b"Interner Text.").sha256
    _, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    refused(lambda: model.complete(MESSAGES))
    assert net.asked == ["/v1/models"] and net.posted == []

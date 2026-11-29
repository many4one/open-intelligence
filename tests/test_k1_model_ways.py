"""K1, checkpoint 3 (ADR-079, sections 2, 5, 6, 9 and 10): the guard of the model adapter and the proof of a
run.

The network is replaced at the three places where the guard touches the system (resolving a name, opening a
connection, asking which process listens on a port), so every test says exactly what the guard saw. Two tests
at the end talk to a real server on the loopback address."""

import hashlib
import http.server
import json
import logging
import shutil
import threading

import pytest

from open_intelligence.ai import model as model_module
from open_intelligence.ai.model import ModelConfig, ModelError, ModelGuard, OpenAICompatibleModel
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore
from protection_fixtures import AUTHORITY, WITH_CONSENT, make_store, original, without

SECRET = "Vertrauliche Angabe 4711 zum Verfahren"
KEY = "sk-geheimer-schluessel-0815"
EXTERNAL = "https://models.example.net/v1"
LOCAL = "http://127.0.0.1:11434/v1"
MESSAGES = [{"role": "user", "content": SECRET}]
ANSWER = json.dumps({"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}], "model": "m"}).encode()


class Net:
    """What the guard sees of the system: addresses, connections, the process at a port."""

    def __init__(self, monkeypatch, *, addresses=("203.0.113.5",), peer=None, process=(["ollama"], "lsof"),
                 answers=None, models=None):
        self.addresses, self.peer, self.process = addresses, peer, process
        self.answers = list(answers or [])
        self.models = {"data": [{"id": "m"}]} if models is None else models
        self.posted, self.asked, self.opened = [], [], []
        net = self

        class Connection:
            def __init__(self, scheme, host, port, addresses, timeout):
                net.opened.append((host, port, tuple(addresses)))
                self.peer = net.peer or addresses[0]

            def request(self, method, path, body, headers):
                if method == "GET":
                    net.asked.append(path)
                    if net.models is OSError:
                        raise OSError("refused")
                    return 200, {}, json.dumps(net.models).encode()
                net.posted.append((path, body, dict(headers)))
                return net.answers.pop(0) if net.answers else (200, {}, ANSWER)

            def close(self):
                pass
        monkeypatch.setattr(model_module, "_resolve", lambda host, port: net.addresses)
        monkeypatch.setattr(model_module, "_Connection", Connection)
        monkeypatch.setattr(model_module, "_listening_process", lambda port: net.process)


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    return make_store(tmp_path)


def a_model(root, workspace, authority, shas, *, url=EXTERNAL, env=None):
    ctx = context(root, workspace)
    guard = ModelGuard(ctx, authority, protection.originals_subject(shas), env={} if env is None else env)
    config = ModelConfig(url, "m", api_key=KEY, trusted_endpoints=(url,) if url.startswith("http://") else ())
    return ctx, guard, OpenAICompatibleModel(config, post=guard.post, sleep=lambda seconds: None)


def register(root, workspace, **changes):
    WorkspaceRegistry(root).register_local_runtime(workspace, **{"base_url": LOCAL, "runtime": "ollama", "model": "m",
                                                                 "actor": "tester", **changes})


def refused(call) -> str:
    with pytest.raises(ModelError) as caught:
        call()
    assert caught.value.kind == "config" and str(caught.value).startswith("not sent:"), caught.value
    assert SECRET not in str(caught.value) and KEY not in str(caught.value)
    return str(caught.value)


# == every request is decided, for its bytes and its endpoint ========================================

def test_a_request_is_sent_only_after_the_decision_and_the_proof_names_its_bytes(root, monkeypatch):
    net = Net(monkeypatch)
    sha = original(root, "offen", b"Amtlicher Text.", restrictions=None).sha256
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [sha])
    reply = model.complete(MESSAGES)
    (path, body, headers), = net.posted
    assert path == "/v1/chat/completions" and SECRET.encode() in body and headers["Authorization"] == "Bearer " + KEY
    assert net.opened == [("models.example.net", 443, ("203.0.113.5",))]      # connected to the resolved address
    assert protection.outstanding() == 0                                       # the permit was used, once
    proof = guard.finish()
    (request,) = proof["requests"]
    assert request["request_sha256"] == hashlib.sha256(body).hexdigest()       # the very bytes that were sent
    assert request["response_sha256"] == hashlib.sha256(ANSWER).hexdigest() == reply.response_sha256
    assert request["endpoint"]["class"] == "external" and proof["external"] is True and proof["originals"] == [sha]
    stored = (ctx.directory / protection.RUNS / f"{proof['run']}.json").read_text()
    assert SECRET not in stored and KEY not in stored and "4711" not in stored  # digests and decisions only
    assert guard.finish() is None                                               # a run is recorded once


def test_a_repeated_request_is_decided_again(root, monkeypatch):
    """The endpoint answers 503 and the adapter tries again. Meanwhile the level is made stricter: the second
    attempt is a new request, decided anew, and not sent."""
    net = Net(monkeypatch, answers=[(503, {}, b"{}")])
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [sha])
    decisions, real = [], protection.decide_model_request

    def decide(*args, **options):
        decisions.append(options["operation"])
        if len(decisions) == 2:
            WorkspaceRegistry(root).set_protection("offen", "keine_externe_ki", actor="tester")
        return real(*args, **options)
    monkeypatch.setattr(protection, "decide_model_request", decide)
    assert "keine_externe_ki" in refused(lambda: model.complete(MESSAGES))
    assert len(net.posted) == 1 and len(decisions) == 2 and len(set(decisions)) == 2
    assert protection.outstanding() == 0


def test_a_block_set_between_two_requests_stops_the_second(root, monkeypatch):
    net = Net(monkeypatch)
    made = original(root, "offen", b"Amtlicher Text mit einer Aussage dazu.")
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [made.sha256])
    model.complete(MESSAGES)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote="Amtlicher Text", actor="tester")
    knowledge.block("text_version", knowledge.text_versions_of(made.sha256)[0]["id"], reason="privacy", actor="tester")
    assert "blocked" in refused(lambda: model.complete(MESSAGES)) and len(net.posted) == 1


def test_the_connected_address_must_be_one_the_decision_was_made_for(root, monkeypatch):
    """The name resolved to one address; the socket ends at another (a proxy, a redirecting resolver). The body
    is not written."""
    net = Net(monkeypatch, peer="198.51.100.9")
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [sha])
    assert "does not end at an address" in refused(lambda: model.complete(MESSAGES))
    assert net.posted == [] and protection.outstanding() == 0 and guard.finish() is None


def test_an_adapter_without_a_guard_sends_nothing(root):
    model = OpenAICompatibleModel(ModelConfig(EXTERNAL, "m", api_key=KEY))
    assert "through its guard only" in refused(lambda: model.complete(MESSAGES))


def test_every_original_of_the_request_counts_not_only_the_cited_ones(root, monkeypatch):
    """The subject of a run names everything a request may hold. One of three originals has a stored copy that
    forbids external processing: nothing of the run is sent."""
    net = Net(monkeypatch)
    shas = [original(root, "offen", f"Text {n}.".encode(), name=f"{n}.txt").sha256 for n in range(3)]
    original(root, "offen", b"Text 2.", name="2.txt", restrictions=without(Operation.EXTERNAL_PROCESS),
             retrieved_at="2026-11-01T10:00:00+00:00")
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, shas)
    assert shas[2][:12] in refused(lambda: model.complete(MESSAGES)) and net.posted == []


# == classes of endpoints =============================================================================

def test_an_external_endpoint_needs_the_operators_consent_for_the_run(root, monkeypatch):
    net = Net(monkeypatch)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    _, _, model = a_model(root, "offen", AUTHORITY, [sha])
    refused(lambda: model.complete(MESSAGES))
    assert net.posted == []


@pytest.mark.parametrize("workspace, permitted, sent", [("offen", True, True), ("offen", False, False),
                                                        ("streng", True, False)])
def test_a_listed_endpoint_is_checked_like_any_other(root, monkeypatch, workspace, permitted, sent):
    """B-07: a listed endpoint needs no consent per run, but EXTERNAL_PROCESS of every original, and
    ``keine_externe_ki`` excludes it whatever is listed."""
    net = Net(monkeypatch)
    sha = original(root, workspace, b"Amtlicher Text.",
                   restrictions=None if permitted else without(Operation.EXTERNAL_PROCESS)).sha256
    ctx, guard, model = a_model(root, workspace, AUTHORITY, [sha], env={protection.TRUSTED_ENDPOINTS: EXTERNAL})
    if sent:
        model.complete(MESSAGES)
        assert guard.finish()["endpoint_classes"] == ["administratively trusted"]
    else:
        refused(lambda: model.complete(MESSAGES))
        assert net.posted == []


def test_a_name_that_resolves_to_the_loopback_address_is_not_local(root, monkeypatch):
    net = Net(monkeypatch, addresses=("127.0.0.1",))
    register(root, "streng")
    sha = original(root, "streng", b"Interner Text.").sha256
    _, _, model = a_model(root, "streng", AUTHORITY, [sha], url="http://localhost:11434/v1")
    assert "keine_externe_ki" in refused(lambda: model.complete(MESSAGES)) and net.posted == []


# == a local endpoint: registered, and checked before every request ==================================

def test_a_registered_local_runtime_is_asked_after_its_checks_passed(root, monkeypatch):
    net = Net(monkeypatch, addresses=("127.0.0.1",), models={"data": [{"id": "m", "digest": "sha256:" + "ab" * 32}]})
    register(root, "streng", model_digest="ab" * 32)
    sha = original(root, "streng", b"Interner Text.").sha256
    ctx, guard, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    model.complete(MESSAGES)
    assert net.asked == ["/v1/models"] and len(net.posted) == 1
    proof = guard.finish()
    assert proof["external"] is False and proof["local_verification"] == ["verified"]
    assert "no proof of network isolation" in proof["note"]
    checks = {name: result for name, result, _ in proof["requests"][0]["endpoint"]["checks"][:3]}
    assert checks == {"connected address": "passed", "process at the port": "passed", "model identity": "passed"}


@pytest.mark.parametrize("workspace, sent", [("streng", False), ("offen", True)])
def test_a_process_check_that_cannot_be_made_is_never_a_passed_one(root, monkeypatch, workspace, sent):
    """Section 10: ``keine_externe_ki`` demands the passed check; ``standard`` may go on, and says "not
    verified". In neither case is the check recorded as passed."""
    net = Net(monkeypatch, addresses=("127.0.0.1",), process=(None, "neither lsof nor ss is installed"))
    register(root, workspace)
    sha = original(root, workspace, b"Interner Text.").sha256
    ctx, guard, model = a_model(root, workspace, AUTHORITY, [sha], url=LOCAL)
    if not sent:
        assert "could not be made" in refused(lambda: model.complete(MESSAGES)) and net.posted == []
        return
    model.complete(MESSAGES)
    proof = guard.finish()
    assert proof["local_verification"] == ["not verified: process at the port, model identity"]
    recorded = {name: result for name, result, _ in proof["requests"][0]["endpoint"]["checks"][:3]}
    assert recorded["process at the port"] == "not checked" and "passed" not in recorded["process at the port"]


@pytest.mark.parametrize("what", ["another process holds the port", "another model is asked for",
                                  "the runtime does not list the model", "another checksum",
                                  "the connection ends elsewhere"])
@pytest.mark.parametrize("workspace", ["offen", "streng"])
def test_a_failed_check_of_a_local_endpoint_refuses_at_every_level(root, monkeypatch, workspace, what):
    net = Net(monkeypatch, addresses=("127.0.0.1",))
    register(root, workspace, model_digest="ab" * 32 if what == "another checksum" else "")
    if what == "another process holds the port":
        net.process = (["socat"], "lsof")
    elif what == "the runtime does not list the model":
        net.models = {"data": [{"id": "anderes"}]}
    elif what == "another checksum":
        net.models = {"data": [{"id": "m", "digest": "cd" * 32}]}
    elif what == "the connection ends elsewhere":
        net.peer = "10.0.0.7"
    sha = original(root, workspace, b"Interner Text.").sha256
    ctx, guard, _ = a_model(root, workspace, AUTHORITY, [sha], url=LOCAL)
    config = ModelConfig(LOCAL, "anderes" if what == "another model is asked for" else "m", trusted_endpoints=(LOCAL,))
    model = OpenAICompatibleModel(config, post=guard.post, sleep=lambda seconds: None)
    message = refused(lambda: model.complete(MESSAGES))
    assert net.posted == [] and protection.outstanding() == 0 and message


def test_a_runtime_that_does_not_list_its_models_is_not_verified_not_passed(root, monkeypatch):
    net = Net(monkeypatch, addresses=("127.0.0.1",), models=OSError)
    register(root, "streng")
    sha = original(root, "streng", b"Interner Text.").sha256
    ctx, guard, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    model.complete(MESSAGES)                       # the process check passed; the model check could not be made
    assert guard.finish()["local_verification"] == ["not verified: model identity"]


def test_a_local_runtime_is_registered_with_a_literal_loopback_address(root, capsys):
    from open_intelligence.acquisition import cli as acquisition_cli
    from open_intelligence.data.scope import ScopeError
    registry = WorkspaceRegistry(root)
    for bad in ("http://localhost:11434/v1", "http://192.168.1.5:11434/v1", "http://127.0.0.1/v1",
                "ftp://127.0.0.1:11434", "http://user:pw@127.0.0.1:11434/v1"):
        with pytest.raises(ScopeError):
            registry.register_local_runtime("offen", base_url=bad, runtime="ollama", model="m", actor="tester")
    assert acquisition_cli.main(["workspace", "register-model-runtime", "offen", "--base-url", LOCAL, "--runtime",
                                 "ollama", "--model", "m", "--actor", "tester", "--store", str(root)]) == 0
    said = capsys.readouterr().out
    assert "not proof that the runtime sends nothing on" in said
    (entry,) = protection.read_local_runtimes(context(root, "offen").directory)
    assert entry["runtime"] == "ollama" and entry["registered_by"] == "tester" and entry["registered_at"]
    register(root, "offen", model="m2")                                      # the same address: replaced
    assert [e["model"] for e in protection.read_local_runtimes(context(root, "offen").directory)] == ["m2"]


# == nothing confidential in errors and logs =========================================================

def test_no_request_body_and_no_key_in_errors_or_logs(root, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    said = []
    net = Net(monkeypatch, answers=[(400, {}, json.dumps({"error": {"message": f"bad request {KEY}"}}).encode())])
    _, _, model = a_model(root, "offen", WITH_CONSENT, [sha])
    for call in (lambda: model.complete(MESSAGES),):
        with pytest.raises(ModelError) as caught:
            call()
        said.append(str(caught.value))
    net.peer = "198.51.100.9"
    said.append(refused(lambda: model.complete(MESSAGES)))
    monkeypatch.setattr(model_module, "_resolve", lambda host, port: (_ for _ in ()).throw(OSError(SECRET)))
    with pytest.raises(ModelError) as caught:
        model.complete(MESSAGES)
    said.append(str(caught.value))
    everything = " ".join(said) + caplog.text
    assert SECRET not in everything and "4711" not in everything and KEY not in everything


# == the proof of a run ==============================================================================

def a_run(root, workspace, monkeypatch, authority=WITH_CONSENT, text=b"Amtlicher Text mit einer Aussage dazu."):
    Net(monkeypatch)
    made = original(root, workspace, text)
    ctx, guard, model = a_model(root, workspace, authority, [made.sha256])
    reply = model.complete(MESSAGES)
    return ctx, made, guard.finish(), reply


def test_a_proof_names_only_requests_that_were_decided_and_sent_here(root, monkeypatch):
    ctx, made, proof, _ = a_run(root, "offen", monkeypatch)
    subject = protection.originals_subject([made.sha256])
    endpoint = protection.ModelEndpoint(EXTERNAL, ("203.0.113.5",))
    answer = "0" * 64

    def permit(authority=WITH_CONSENT, use=True):
        made_ = protection.decide_model_request(ctx, authority, subject, endpoint, "1" * 64, operation="op", env={})
        if use:
            protection.redeem(made_, ctx=ctx, authority=authority, way=made_.way, operation="op",
                              content_sha256="1" * 64, endpoint=endpoint)
        return made_
    unused = permit(use=False)
    for requests, authority in (([(unused, answer)], WITH_CONSENT),                      # decided, never sent
                                ([(permit(), answer)], AUTHORITY),                       # another authority
                                ([({"uid": "x"}, answer)], WITH_CONSENT), ([], WITH_CONSENT),
                                ([(permit(), "kein Hash")], WITH_CONSENT)):
        with pytest.raises(StoreError):
            protection.record_run(ctx, authority, "a" * 32, requests)
    protection.withdraw(unused)
    used = permit()
    with pytest.raises(StoreError, match="for this workspace"):                           # another workspace
        protection.record_run(context(root, "streng"), WITH_CONSENT, "b" * 32, [(used, answer)])
    first = protection.record_run(ctx, WITH_CONSENT, "c" * 32, [(used, answer)])
    with pytest.raises(StoreError):                                                       # a request belongs to one run
        protection.record_run(ctx, WITH_CONSENT, "d" * 32, [(used, answer)])
    with pytest.raises(StoreError, match="recorded already"):
        protection.record_run(ctx, WITH_CONSENT, "c" * 32, [(permit(), answer)])
    assert protection.read_run(ctx, "c" * 32)["proof_sha256"] == first["proof_sha256"]


def test_a_proof_of_another_workspace_or_another_run_is_none_here(root, monkeypatch):
    ctx, made, proof, _ = a_run(root, "offen", monkeypatch)
    other = context(root, "streng")
    with pytest.raises(StoreError, match="no proof of this model run"):
        protection.read_run(other, proof["run"])
    target = other.directory / protection.RUNS
    target.mkdir(parents=True)
    shutil.copy(ctx.directory / protection.RUNS / f"{proof['run']}.json", target / f"{proof['run']}.json")
    with pytest.raises(StoreError, match="another workspace or another run"):       # copied over: still not theirs
        protection.read_run(other, proof["run"])
    shutil.copy(ctx.directory / protection.RUNS / f"{proof['run']}.json", ctx.directory / protection.RUNS / ("e" * 32 + ".json"))
    with pytest.raises(StoreError, match="another workspace or another run"):       # renamed to another run
        protection.read_run(ctx, "e" * 32)
    for name in ("../x", "kurz", 7, None):
        with pytest.raises(StoreError):
            protection.read_run(ctx, name)


def proposal(sha):
    return [{"text": "Das Dokument enthält eine Aussage.", "kind": "quellenaussage",
             "evidence": [{"sha256": sha, "quote": "Amtlicher Text"}]}]


def test_a_result_is_stored_with_the_proof_of_its_run_and_only_once(root, monkeypatch):
    """Way 15: the permit let one request go, once, and is gone. The proof of the run stays and is what lets
    the result into the knowledge layer: for this workspace, this run, this answer, these originals."""
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": False, "inputs": [made.sha256],     # "external: False" is
           "proof": proof["run"], "result_sha256": reply.response_sha256}                      # what the caller states
    # a proof lets a result in; it does not change what a model may write (never a verbatim claim), and an
    # attempt that stored nothing does not use the proof up
    verbatim = store.propose(run, [{**proposal(made.sha256)[0], "rendering": "woertlich"}], actor="tester")
    assert verbatim["outcome"] == "failed" and "verbatim" in store.model_run(verbatim["run"])["detail"]
    result = store.propose(run, proposal(made.sha256), actor="tester")
    assert result["outcome"] == "ok"
    stored = store.model_run(result["run"])
    assert stored["external"] == 1                                         # taken from the proof, not from the caller
    assert json.loads(stored["configuration"])["run_proof"]["proof_sha256"] == proof["proof_sha256"]
    again = store.propose(run, proposal(made.sha256), actor="tester")
    assert again["outcome"] == "failed" and "used for a stored run already" in store.model_run(again["run"])["detail"]
    assert len(store.claims()) == 1


@pytest.mark.parametrize("what", ["no proof", "a made-up id", "another answer", "an original the run never had",
                                  "the proof of another workspace", "a level that excludes it now"])
def test_a_result_without_the_proof_that_covers_it_is_not_stored(root, monkeypatch, what):
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": False, "inputs": [made.sha256], "proof": proof["run"],
           "result_sha256": reply.response_sha256}
    proposals = proposal(made.sha256)
    if what == "no proof":
        run.pop("proof")
    elif what == "a made-up id":
        run["proof"] = "f" * 32
    elif what == "another answer":
        run["result_sha256"] = hashlib.sha256(b"eine andere Antwort").hexdigest()
    elif what == "an original the run never had":
        other = original(root, "offen", b"Amtlicher Text eines anderen Dokuments.", name="anderes.txt")
        run["inputs"], proposals = [made.sha256, other.sha256], proposal(other.sha256)
    elif what == "the proof of another workspace":
        elsewhere = context(root, "streng")
        (elsewhere.directory / protection.RUNS).mkdir(parents=True, exist_ok=True)
        shutil.copy(ctx.directory / protection.RUNS / f"{proof['run']}.json",
                    elsewhere.directory / protection.RUNS / f"{proof['run']}.json")
        original(root, "streng", b"Amtlicher Text mit einer Aussage dazu.")
        store = KnowledgeStore(elsewhere, WITH_CONSENT)
    else:
        WorkspaceRegistry(root).set_protection("offen", "keine_externe_ki", actor="tester")
    result = store.propose(run, proposals, actor="tester")
    assert result["outcome"] == "failed" and store.claims() == [], what
    assert SECRET not in store.model_run(result["run"])["detail"]


# == through the commands ============================================================================

def test_the_analysis_goes_through_the_guard_and_records_the_proof_of_its_run(root, monkeypatch, capsys):
    """``analyze-original`` with the real adapter: the guard decides each request, the analysis record names the
    class of the endpoint and the proof of the run."""
    from open_intelligence.ai import cli as ai_cli
    net = Net(monkeypatch, answers=[(200, {}, json.dumps({"choices": [{"message": {"content": json.dumps(
        {"findings": []})}, "finish_reason": "stop"}], "model": "m"}).encode())] * 3)
    made = original(root, "offen", ("Gutachten. " + "Weiterer Text des Gutachtens. " * 30).encode(), name="g.txt")
    for name, value in (("OI_MODEL_BASE_URL", EXTERNAL), ("OI_MODEL", "m"), ("OI_MODEL_API_KEY", KEY)):
        monkeypatch.setenv(name, value)
    arguments = [made.retrieval_id, "--max-chunks", "1", "--json", "--actor", "tester", "--store", str(root),
                 "--workspace", "offen"]
    assert ai_cli.main(arguments) == 2 and "not listed in OI_TRUSTED_MODEL_ENDPOINTS" in capsys.readouterr().err
    assert net.posted == []
    code = ai_cli.main([*arguments, "--allow-external"])
    record = json.loads(capsys.readouterr().out)
    assert code in (0, 3) and len(net.posted) == 1
    assert record["disclosure"]["endpoint_class"] == "external" and record["disclosure"]["external_transmission"]
    proof = record["runs"][-1]["proof"]
    assert proof["requests"] == 1 and proof["external"] is True
    assert protection.read_run(context(root, "offen"), proof["run"])["proof_sha256"] == proof["proof_sha256"]


# == a real server on the loopback address ============================================================

class Runtime(http.server.BaseHTTPRequestHandler):
    seen: list = []
    redirect = None

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "m"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).seen.append((self.path, data))
        if type(self).redirect:
            self.send_response(307)
            self.send_header("Location", type(self).redirect)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(ANSWER)))
        self.end_headers()
        self.wfile.write(ANSWER)


@pytest.fixture
def runtime():
    Runtime.seen, Runtime.redirect = [], None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Runtime)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_a_real_local_runtime_is_reached_directly_whatever_proxy_is_set(root, runtime, monkeypatch):
    """No fake here: the guard resolves, connects, checks and sends to a server on the loopback address. Proxy
    settings of the environment point nowhere; the request arrives all the same, because none is used. The
    process check runs with the tools this machine has: passed, failed or not checked, and never recorded as
    passed when it was not made."""
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    url = f"http://127.0.0.1:{runtime.server_address[1]}/v1"
    names, how = model_module._listening_process(runtime.server_address[1])
    register(root, "offen", base_url=url, runtime=(names or ["unbekannt"])[0])
    sha = original(root, "offen", b"Interner Text.").sha256
    ctx, guard, model = a_model(root, "offen", AUTHORITY, [sha], url=url)
    model.complete(MESSAGES)
    (path, data), = Runtime.seen
    assert path == "/v1/chat/completions" and SECRET.encode() in data
    proof = guard.finish()
    checks = {name: result for name, result, _ in proof["requests"][0]["endpoint"]["checks"][:3]}
    assert checks["connected address"] == "passed"
    assert checks["process at the port"] == ("passed" if names else "not checked")
    assert proof["external"] is False and proof["requests"][0]["request_sha256"] == hashlib.sha256(data).hexdigest()


def test_a_redirect_is_not_followed(root, runtime, monkeypatch):
    other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Runtime)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        Runtime.redirect = f"http://127.0.0.1:{other.server_address[1]}/v1/chat/completions"
        url = f"http://127.0.0.1:{runtime.server_address[1]}/v1"
        names, _ = model_module._listening_process(runtime.server_address[1])
        register(root, "offen", base_url=url, runtime=(names or ["unbekannt"])[0])
        sha = original(root, "offen", b"Interner Text.").sha256
        _, _, model = a_model(root, "offen", AUTHORITY, [sha], url=url)
        with pytest.raises(ModelError) as caught:
            model.complete(MESSAGES)
        assert "307" in str(caught.value) and SECRET not in str(caught.value)
        assert len(Runtime.seen) == 1                      # one request, to the registered runtime; none followed
    finally:
        other.shutdown()
        other.server_close()

"""K1, checkpoint 3 (ADR-079, sections 2, 5, 6, 9 and 10): the guard of the model adapter and the proof of a
run.

The network is replaced at the three places where the guard touches the system (resolving a name, opening a
connection, asking which process listens on a port), so every test says exactly what the guard saw. Two tests
at the end talk to a real server on the loopback address."""

import hashlib
import http.server
import json
import logging
import os
import shutil
import threading

import pytest

from open_intelligence.ai import model as model_module
from open_intelligence.ai.model import ModelConfig, ModelError, ModelGuard, OpenAICompatibleModel
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore
from protection_fixtures import AUTHORITY, WITH_CONSENT, make_store, original, without


def _ledger(ctx):
    """The erasure ledger of the store of ``ctx``: ``read_run`` and ``use_run`` require it (review of 90a5263)."""
    return KnowledgeStore(ctx, AUTHORITY).ledger()


SECRET = "Vertrauliche Angabe 4711 zum Verfahren"
KEY = "sk-geheimer-schluessel-0815"
EXTERNAL = "https://models.example.net/v1"
LOCAL = "http://127.0.0.1:11434/v1"
MESSAGES = [{"role": "user", "content": SECRET}]
TEXT = b"Amtlicher Text mit einer Aussage dazu."
# What the model answers: the proposals come from it, each whole (wording, kind, rendering, evidence). The second
# one is the first as a verbatim claim: a model may say so, and it is still never stored as one.
_GIVEN = {"text": "Das Dokument enthält eine Aussage.", "kind": "quellenaussage",
          "evidence": [{"sha256": hashlib.sha256(TEXT).hexdigest(), "quote": "Amtlicher Text"}]}
SAID = json.dumps({"proposals": [_GIVEN, {**_GIVEN, "rendering": "woertlich"}]}, ensure_ascii=False)
ANSWER = json.dumps({"choices": [{"message": {"content": SAID}, "finish_reason": "stop"}], "model": "m"}).encode()
ALONE = [("4711", "ollama", "127.0.0.1")]                  # one process, of the registered name, at the address


class Net:
    """What the guard sees of the system: addresses, connections, the process at a port."""

    def __init__(self, monkeypatch, *, addresses=("203.0.113.5",), peer=None, process=(ALONE, "lsof"),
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
                answer = net.answers.pop(0) if net.answers else (200, {}, ANSWER)
                if isinstance(answer, BaseException):
                    raise answer                           # the body was written; no answer came back
                return answer

            def close(self):
                pass
        monkeypatch.setattr(model_module, "_resolve", lambda host, port: net.addresses)
        monkeypatch.setattr(model_module, "_Connection", Connection)
        monkeypatch.setattr(model_module, "_listeners", lambda port: net.process)


@pytest.fixture(autouse=True)
def k2_prerequisites():
    """K2 (ADR-079, amendment E-1 points 3 and 4) gives the proof of a run two prerequisites that its callers in
    the package meet: ``record_run`` takes the deletion identity read before the run (``since``), and ``read_run``
    and ``use_run`` run only while the calling thread holds the deletion lock. The tests here call them directly;
    this gives each call what its callers give it (the identity read now, the lock held shared for the call), and
    changes nothing they assert. Both prerequisites are tested on their own in ``test_k2_run_proofs.py``."""
    from open_intelligence.data.scope import deletion_lock, holds_deletion_lock
    record, read, use = protection.record_run, protection.read_run, protection.use_run

    def recorded(ctx, authority, run, requests, **options):
        options.setdefault("since", output.begin(ctx))
        return record(ctx, authority, run, requests, **options)

    def held(call):
        def under_lock(ctx, *args, **options):
            if holds_deletion_lock(ctx.root):
                return call(ctx, *args, **options)
            with deletion_lock(ctx.root, exclusive=False):
                return call(ctx, *args, **options)
        return under_lock
    with pytest.MonkeyPatch.context() as patched:      # its own: a test's ``monkeypatch.undo()`` keeps it
        patched.setattr(protection, "record_run", recorded)
        patched.setattr(protection, "read_run", held(read))
        patched.setattr(protection, "use_run", held(use))
        yield


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    return make_store(tmp_path)


def a_model(root, workspace, authority, shas, *, url=EXTERNAL, env=None):
    ctx = context(root, workspace)
    guard = ModelGuard(ctx, authority, protection.originals_subject(shas), since=output.begin(ctx),
                       env={} if env is None else env)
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
    assert request["transmission"] == "answered" and request["answer_sha256"] == hashlib.sha256(SAID.encode()).hexdigest()
    assert proof["synthetic"] is False and proof["unknown_transmissions"] == 0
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
    net = Net(monkeypatch, addresses=("127.0.0.1",), process=(None, "neither lsof nor ss is installed"),
              models=OSError)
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
        net.process = ([("99", "socat", "127.0.0.1")], "lsof")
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
        made_ = protection.decide_model_request(ctx, authority, subject, endpoint, "1" * 64, operation="0" * 32, env={})
        if use:
            protection.redeem(made_, ctx=ctx, authority=authority, way=made_.way, operation="0" * 32,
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
    assert protection.read_run(ctx, "c" * 32, ledger=_ledger(ctx))["proof_sha256"] == first["proof_sha256"]


def test_a_proof_of_another_workspace_or_another_run_is_none_here(root, monkeypatch):
    ctx, made, proof, _ = a_run(root, "offen", monkeypatch)
    other = context(root, "streng")
    with pytest.raises(StoreError, match="no proof of this model run"):
        protection.read_run(other, proof["run"], ledger=_ledger(other))
    target = other.directory / protection.RUNS
    target.mkdir(parents=True)
    shutil.copy(ctx.directory / protection.RUNS / f"{proof['run']}.json", target / f"{proof['run']}.json")
    with pytest.raises(StoreError, match="another workspace or another run"):       # copied over: still not theirs
        protection.read_run(other, proof["run"], ledger=_ledger(other))
    shutil.copy(ctx.directory / protection.RUNS / f"{proof['run']}.json", ctx.directory / protection.RUNS / ("e" * 32 + ".json"))
    with pytest.raises(StoreError, match="another workspace or another run"):       # renamed to another run
        protection.read_run(ctx, "e" * 32, ledger=_ledger(ctx))
    for name in ("../x", "kurz", 7, None):
        with pytest.raises(StoreError):
            protection.read_run(ctx, name, ledger=_ledger(ctx))


def proposal(sha):
    return [{"text": "Das Dokument enthält eine Aussage.", "kind": "quellenaussage",
             "evidence": [{"sha256": sha, "quote": "Amtlicher Text"}]}]


def test_a_result_is_stored_with_the_proof_of_its_run_and_only_once(root, monkeypatch):
    """Way 15: the permit let one request go, once, and is gone. The proof of the run stays and is what lets
    the result into the knowledge layer: for this workspace, this run, this answer, these originals."""
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": False, "inputs": [made.sha256],     # "external: False" is
           "proof": proof["run"], "result": reply.text}                                        # what the caller states
    # a proof lets a result in; it does not change what a model may write (never a verbatim claim), and an
    # attempt that stored nothing does not use the proof up
    verbatim = store.propose(run, [{**proposal(made.sha256)[0], "rendering": "woertlich"}], actor="tester", since=output.begin(store.ctx))
    assert verbatim["outcome"] == "failed" and "verbatim" in store.model_run(verbatim["run"])["detail"]
    result = store.propose(run, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "ok"
    stored = store.model_run(result["run"])
    assert stored["external"] == 1                                         # taken from the proof, not from the caller
    kept = json.loads(stored["configuration"])
    assert kept["run_proof"]["proof_sha256"] == proof["proof_sha256"] and "result" not in kept and SAID not in stored["configuration"]
    again = store.propose(run, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
    assert again["outcome"] == "failed" and "used for a stored run already" in store.model_run(again["run"])["detail"]
    assert len(store.claims()) == 1


@pytest.mark.parametrize("what", ["no proof", "a made-up id", "another answer", "an original the run never had",
                                  "the proof of another workspace", "a level that excludes it now",
                                  "proposals the answer does not hold", "a quote the answer does not hold",
                                  "no original named"])
def test_a_result_without_the_proof_that_covers_it_is_not_stored(root, monkeypatch, what):
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": False, "inputs": [made.sha256], "proof": proof["run"],
           "result": reply.text}
    proposals = proposal(made.sha256)
    if what == "no proof":
        run.pop("proof")
    elif what == "a made-up id":
        run["proof"] = "f" * 32
    elif what == "another answer":
        run["result"] = SAID.replace("Aussage", "Behauptung")
    elif what == "proposals the answer does not hold":
        proposals = [{**proposals[0], "text": "Der Verband hat das Gesetz geschrieben."}]
    elif what == "a quote the answer does not hold":
        proposals = [{**proposals[0], "evidence": [{"sha256": made.sha256, "quote": "einer Aussage dazu"}]}]
    elif what == "no original named":
        run.pop("proof")
        run["inputs"], proposals = [], [{"text": "Eine Vermutung ohne Quelle.", "kind": "hypothese"}]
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
    result = store.propose(run, proposals, actor="tester", since=output.begin(store.ctx))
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
    opened = context(root, "offen")
    assert protection.read_run(opened, proof["run"], ledger=_ledger(opened))["proof_sha256"] == proof["proof_sha256"]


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
    listeners, how = model_module._listeners(runtime.server_address[1])
    names = sorted({name for _, name, _ in listeners or []})
    register(root, "offen", base_url=url, runtime=(names or ["unbekannt"])[0])
    sha = original(root, "offen", b"Interner Text.").sha256
    ctx, guard, model = a_model(root, "offen", AUTHORITY, [sha], url=url)
    model.complete(MESSAGES)
    (path, data), = Runtime.seen
    assert path == "/v1/chat/completions" and SECRET.encode() in data
    proof = guard.finish()
    checks = {name: result for name, result, _ in proof["requests"][0]["endpoint"]["checks"][:3]}
    assert checks["connected address"] == "passed"
    assert checks["process at the port"] == ("passed" if len(names) == 1 else "not checked" if not names else "failed")
    assert proof["external"] is False and proof["requests"][0]["request_sha256"] == hashlib.sha256(data).hexdigest()


def test_a_redirect_is_not_followed(root, runtime, monkeypatch):
    other = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Runtime)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        Runtime.redirect = f"http://127.0.0.1:{other.server_address[1]}/v1/chat/completions"
        url = f"http://127.0.0.1:{runtime.server_address[1]}/v1"
        listeners, _ = model_module._listeners(runtime.server_address[1])
        register(root, "offen", base_url=url, runtime=([name for _, name, _ in listeners or []] or ["unbekannt"])[0])
        sha = original(root, "offen", b"Interner Text.").sha256
        _, _, model = a_model(root, "offen", AUTHORITY, [sha], url=url)
        with pytest.raises(ModelError) as caught:
            model.complete(MESSAGES)
        assert "307" in str(caught.value) and SECRET not in str(caught.value)
        assert len(Runtime.seen) == 1                      # one request, to the registered runtime; none followed
    finally:
        other.shutdown()
        other.server_close()


# == preliminary review of ``000303c`` ================================================================

@pytest.mark.parametrize("listeners, result", [
    (ALONE, "passed"),
    ([("4711", "ollama", "*")], "passed"),                                        # listens at every address
    ([("4711", "ollama", "127.0.0.1"), ("99", "socat", "*")], "failed"),          # two could answer: not determined
    ([("4711", "ollama", "127.0.0.1"), ("4712", "ollama", "127.0.0.1")], "failed"),   # two of the same name
    ([("4711", "ollama", "192.168.1.5")], "failed"),                              # the registered one, elsewhere
    ([("4711", "ollama-he", "127.0.0.1")], "failed"),                             # a name that only begins alike
    ([("4711", "ollam", "127.0.0.1")], "failed"),                                 # or is cut off
    (None, "not checked"),
])
def test_the_process_check_passes_only_for_one_process_of_exactly_the_registered_name(monkeypatch, listeners, result):
    """Review, point 3: on ``000303c`` it was enough that one of the processes at the port had the expected
    name, also a shortened one, whatever address it listened at."""
    monkeypatch.setattr(model_module, "_listeners", lambda port: (listeners, "lsof" if listeners else "no tool"))
    assert model_module._process_check("127.0.0.1", 11434, "ollama")[0] == result


@pytest.mark.parametrize("workspace", ["offen", "streng"])
def test_an_ambiguous_process_at_the_port_refuses_the_request(root, monkeypatch, workspace):
    net = Net(monkeypatch, addresses=("127.0.0.1",), process=([("4711", "ollama", "127.0.0.1"), ("99", "socat", "*")], "lsof"))
    register(root, workspace)
    sha = original(root, workspace, b"Interner Text.").sha256
    _, _, model = a_model(root, workspace, AUTHORITY, [sha], url=LOCAL)
    assert "not determined" in refused(lambda: model.complete(MESSAGES)) and net.posted == []


def test_what_lsof_and_ss_print_is_read_per_process_with_its_address(monkeypatch):
    import subprocess

    def run(text):
        return lambda command, **options: subprocess.CompletedProcess(command, 0, text, "")
    monkeypatch.setattr(model_module.subprocess, "run", run("p4711\ncollama\nn127.0.0.1:11434\np99\ncsocat\nn*:11434\n"))
    assert model_module._listeners(11434) == ([("4711", "ollama", "127.0.0.1"), ("99", "socat", "*")], "lsof")
    monkeypatch.setattr(model_module.subprocess, "run", run(""))
    assert model_module._listeners(11434)[0] is None

    def only_ss(command, **options):
        if command[0] == "lsof":
            raise FileNotFoundError
        return subprocess.CompletedProcess(command, 0, 'LISTEN 0 4096 127.0.0.1:11434 0.0.0.0:* users:(("ollama",pid=4711,fd=3))\n', "")
    monkeypatch.setattr(model_module.subprocess, "run", only_ss)
    assert model_module._listeners(11434) == ([("4711", "ollama", "127.0.0.1")], "ss")

    def hangs(command, **options):
        raise subprocess.TimeoutExpired(command, 5)
    monkeypatch.setattr(model_module.subprocess, "run", hangs)
    assert model_module._listeners(11434)[0] is None


@pytest.mark.parametrize("status", [400, 404, 429, 500])
def test_nothing_an_endpoint_says_in_an_error_leaves_the_adapter(root, monkeypatch, status):
    """Review, point 4: an endpoint may repeat the request in its error text. On ``000303c`` up to 300
    characters of it went into the error (and from there into analysis records and reports), and the key was
    removed only after the text was cut."""
    echo = json.dumps({"error": {"message": f"invalid prompt: {SECRET} " + "x" * 280 + KEY}}).encode()
    net = Net(monkeypatch, answers=[(status, {}, echo)] * 4)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    _, _, model = a_model(root, "offen", WITH_CONSENT, [sha])
    with pytest.raises(ModelError) as caught:
        model.complete(MESSAGES)
    said = str(caught.value)
    assert f"HTTP {status}" in said and SECRET not in said and "4711" not in said and KEY[:8] not in said and "x" * 20 not in said


def test_the_adapter_still_learns_which_parameter_an_endpoint_does_not_take(root, monkeypatch):
    refusing = json.dumps({"error": {"message": "Unsupported parameter: 'max_tokens'"}}).encode()
    net = Net(monkeypatch, answers=[(400, {}, refusing)])
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    _, _, model = a_model(root, "offen", WITH_CONSENT, [sha])
    model.complete(MESSAGES)
    assert b"max_completion_tokens" in net.posted[1][1] and b'"max_tokens"' not in net.posted[1][1]


def test_a_request_without_an_answer_stays_in_the_proof_as_of_unknown_transmission(root, monkeypatch):
    """Review, point 5: the body was written, then the connection timed out, three times (the adapter tries
    again). The endpoint may have every one of them. On ``000303c`` none was in the proof, and a run of which
    nothing came back left no proof at all."""
    net = Net(monkeypatch, answers=[TimeoutError("timed out")] * 3)
    sha = original(root, "offen", b"Amtlicher Text.").sha256
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [sha])
    with pytest.raises(ModelError) as caught:
        model.complete(MESSAGES)
    assert caught.value.kind == "unavailable" and len(net.posted) == 3
    proof = guard.finish()
    assert proof is not None and proof["unknown_transmissions"] == 3 and "may have reached" in proof["note"]
    for request, (_, body, _) in zip(proof["requests"], net.posted, strict=True):
        assert request["transmission"] == "unknown" and request["response_sha256"] is None
        assert request["request_sha256"] == hashlib.sha256(body).hexdigest()
    assert len({request["permit"] for request in proof["requests"]}) == 3     # each was decided on its own
    # an unanswered request is no answer: nothing can be stored on it
    made = original(root, "offen", b"Amtlicher Text mit einer Aussage dazu.", name="b.txt")
    store = KnowledgeStore(ctx, WITH_CONSENT)
    result = store.propose({"provider": "x", "model": "m", "external": True, "inputs": [sha], "proof": proof["run"],
                            "result": SAID}, [], actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and "no answer of the run" in store.model_run(result["run"])["detail"]
    assert made.sha256 != sha


def test_a_stand_in_for_the_adapter_is_decided_but_proves_nothing(root, monkeypatch):
    """Review, point 6: tests replace the adapter by an object that answers without a network. Its requests
    are decided, but the guard controls neither its connection nor its bytes. The proof of such a run says so
    (synthetic), and no result is stored on it. It is never asked as a local endpoint."""
    from open_intelligence.ai.model import ModelReply, guarded

    class StandIn:
        def __init__(self, config):
            self.config, self.calls = config, 0

        def complete(self, messages):
            self.calls += 1
            return ModelReply(SAID, 1, 1, "m", "stop")
    made = original(root, "offen", b"Amtlicher Text mit einer Aussage dazu.")
    ctx = context(root, "offen")
    guard = ModelGuard(ctx, WITH_CONSENT, protection.originals_subject([made.sha256]), since=output.begin(ctx),
                       env={})
    model = guarded(ModelConfig(EXTERNAL, "m"), guard, StandIn)
    assert model.complete(MESSAGES).text == SAID
    proof = guard.finish()
    assert proof["synthetic"] is True and proof["requests"][0]["transmission"] == "substitute"
    assert proof["requests"][0]["response_sha256"] is None
    store = KnowledgeStore(ctx, WITH_CONSENT)
    result = store.propose({"provider": "x", "model": "m", "external": True, "inputs": [made.sha256],
                            "proof": proof["run"], "result": SAID}, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and "stand-in" in store.model_run(result["run"])["detail"]
    assert store.claims() == []
    # as a local endpoint a stand-in is never asked: there is no connection whose address could be checked
    register(root, "streng")
    inner = original(root, "streng", b"Interner Text.")
    local_guard = ModelGuard(context(root, "streng"), AUTHORITY, protection.originals_subject([inner.sha256]),
                             since=output.begin(context(root, "streng")), env={})
    stand_in = guarded(ModelConfig(LOCAL, "m", trusted_endpoints=(LOCAL,)), local_guard, StandIn)
    assert "after these checks" in refused(lambda: stand_in.complete(MESSAGES)) and stand_in._model.calls == 0
    # and the commands use it only where a test replaced the module attribute; no option or variable selects it
    import inspect

    from open_intelligence.ai import cli as ai_cli
    from open_intelligence.reports import cli as report_cli
    assert ai_cli.MODEL_FACTORY is OpenAICompatibleModel and report_cli.MODEL_FACTORY is None
    for module in (ai_cli, report_cli):
        assert "environ" not in inspect.getsource(module).split("MODEL_FACTORY", 1)[1].split("\n", 1)[0]


def test_a_record_of_a_run_says_what_became_of_each_request(root, monkeypatch):
    ctx, made, proof, _ = a_run(root, "offen", monkeypatch)
    subject = protection.originals_subject([made.sha256])
    endpoint = protection.ModelEndpoint(EXTERNAL, ("203.0.113.5",))

    def used():
        permit = protection.decide_model_request(ctx, WITH_CONSENT, subject, endpoint, "1" * 64, operation="0" * 32, env={})
        protection.redeem(permit, ctx=ctx, authority=WITH_CONSENT, way=permit.way, operation="0" * 32,
                          content_sha256="1" * 64, endpoint=endpoint)
        return permit
    for entry in ({"transmission": "sent"}, {"transmission": "answered"}, {"transmission": "unknown", "response_sha256": "0" * 64},
                  {"transmission": "answered", "response_sha256": "0" * 64, "answer_sha256": "kein Hash"}, {}):
        with pytest.raises(StoreError):
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [{"permit": used(), **entry}])
    mixed = protection.record_run(ctx, WITH_CONSENT, "b" * 32, [
        {"permit": used(), "transmission": "unknown"},
        {"permit": used(), "transmission": "answered", "response_sha256": "0" * 64, "answer_sha256": "2" * 64}])
    assert [r["transmission"] for r in mixed["requests"]] == ["unknown", "answered"] and mixed["unknown_transmissions"] == 1
    assert protection.read_run(ctx, "b" * 32, ledger=_ledger(ctx))["proof_sha256"] == mixed["proof_sha256"]


# == review of ``de689c0`` ============================================================================
# 1: no result without the proof of its run

def analysis_run(root, monkeypatch, capsys, *extra):
    from open_intelligence.ai import cli as ai_cli
    net = Net(monkeypatch, answers=[(200, {}, json.dumps({"choices": [{"message": {"content": json.dumps(
        {"findings": []})}, "finish_reason": "stop"}], "model": "m"}).encode())] * 3)
    made = original(root, "offen", ("Gutachten. " + "Weiterer Text des Gutachtens. " * 30).encode(), name="g.txt")
    for name, value in (("OI_MODEL_BASE_URL", EXTERNAL), ("OI_MODEL", "m"), ("OI_MODEL_API_KEY", KEY)):
        monkeypatch.setenv(name, value)
    code = ai_cli.main([made.retrieval_id, "--max-chunks", "1", "--actor", "tester", "--store", str(root),
                        "--workspace", "offen", "--allow-external", *extra])
    said = capsys.readouterr()
    saved = [json.loads(p.read_text()) for p in (context(root, "offen").directory / "analyses").glob("*.json")]
    return code, said, net, saved


def proof_cannot_be_written(monkeypatch):
    def record_run(*args, **options):
        raise protection.refused("the proof of the run could not be written (disk full)")
    monkeypatch.setattr(protection, "record_run", record_run)


def test_an_analysis_whose_proof_cannot_be_recorded_is_no_successful_run(root, monkeypatch, capsys):
    """Review of ``de689c0``, point 1: the request was sent and answered, then the proof of the run cannot be
    written. On ``de689c0`` the command printed a line, saved the record as an analysed run and ended with
    success. Now it fails, the record says that this run has no proof and how many requests went out, and the
    excerpt of this run does not count as analysed."""
    from open_intelligence.cli_common import FAILED
    proof_cannot_be_written(monkeypatch)
    code, said, net, saved = analysis_run(root, monkeypatch, capsys)
    assert len(net.posted) == 1 and code == FAILED
    assert "1 request" in said.err and "may have reached" in said.err and SECRET not in said.err
    (record,) = saved
    run = record["runs"][-1]
    assert run["proof"] is None and run["state"] == "no proof" and run["requests_sent"] == {"answered": 1, "unknown": 0}
    assert [e["status"] for e in record["excerpts"].values()] == ["no proof"] and record["findings"] == []
    assert record["coverage"]["complete"] is False


def test_an_analysis_with_its_proof_says_so(root, monkeypatch, capsys):
    code, said, net, saved = analysis_run(root, monkeypatch, capsys)
    (record,) = saved
    assert code == 0 and record["runs"][-1]["state"] == "proven" and record["runs"][-1]["proof"]["requests"] == 1


def test_a_report_whose_proof_cannot_be_recorded_is_neither_stored_as_one_nor_exported(tmp_path, monkeypatch, capsys):
    """The same for ``report``: on ``de689c0`` the report was written and, with ``--out-dir``, exported, with
    ``run_proof: null``."""
    import test_reports
    from test_documents import process, store
    root = tmp_path / "store"
    monkeypatch.setenv("OI_MODEL_BASE_URL", test_reports.LOCAL)
    monkeypatch.setenv("OI_MODEL", "fake-27b")
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", test_reports.LOCAL)
    monkeypatch.delenv("OI_EMBEDDING_MODEL", raising=False)
    models = []
    monkeypatch.setattr(test_reports.report_cli, "MODEL_FACTORY",
                        lambda config: models.append(test_reports.FakeModel(config)) or models[-1])
    for content, name, kind in ((test_reports.HTML, "antwort.html", "text/html"),
                                (test_reports.LDA, "filing.json", "application/json")):
        assert process(root, store(root, None, content, name=name, content_type=kind).retrieval_id).status == "indexed"
    proof_cannot_be_written(monkeypatch)
    out = tmp_path / "export"
    code = test_reports.run(root, test_reports.QUESTION, "--out-dir", str(out))
    said = capsys.readouterr()
    assert models and models[0].calls, "the model was asked"
    assert code != 0 and not out.exists(), said.err
    assert "proof of this run could not be recorded" in said.err and "may have reached" in said.err
    reports = context(root, None).directory / "reports"
    stored = [p.name for folder in reports.iterdir() for p in folder.iterdir()] if reports.exists() else []
    assert "report.md" not in stored and "report.html" not in stored      # at most the record of what happened


# 2: the proposal that is taken over is one the answer holds, with its own evidence

def answered(root, monkeypatch, said: dict):
    """A run whose model answered ``said`` (JSON), with its proof."""
    body = json.dumps(said, ensure_ascii=False)
    reply = json.dumps({"choices": [{"message": {"content": body}, "finish_reason": "stop"}], "model": "m"}).encode()
    Net(monkeypatch, answers=[(200, {}, reply)])
    one = original(root, "offen", b"Amtlicher Text mit einer Aussage dazu.", name="eins.txt")
    two = original(root, "offen", b"Ein zweites Dokument mit einem anderen Satz.", name="zwei.txt")
    ctx, guard, model = a_model(root, "offen", WITH_CONSENT, [one.sha256, two.sha256])
    text = model.complete(MESSAGES).text
    proof = guard.finish()
    return KnowledgeStore(ctx, WITH_CONSENT), one, two, {
        "provider": "extern", "model": "m", "external": True, "inputs": [one.sha256, two.sha256],
        "proof": proof["run"], "result": text}


def two_proposals(one, two):
    return {"proposals": [
        {"text": "Das erste Dokument enthält eine Aussage.", "kind": "quellenaussage",
         "evidence": [{"sha256": one, "quote": "Amtlicher Text", "direction": "supports"}]},
        {"text": "Das zweite Dokument sagt etwas anderes.", "kind": "hypothese",
         "evidence": [{"sha256": two, "quote": "einem anderen Satz", "direction": "contradicts"}]}]}


@pytest.mark.parametrize("what", ["the text of one with the quote of the other", "another kind", "another direction",
                                  "the same proposal twice", "a quote of the right document it did not give",
                                  "evidence left out"])
def test_a_proposal_is_taken_over_only_as_the_answer_holds_it(root, monkeypatch, what):
    """Review of ``de689c0``, point 2: the wording of a claim and a quote both stand in the answer, but in two
    different proposals. On ``de689c0`` every such combination was stored, because each string was looked for
    on its own."""
    sha = {"one": hashlib.sha256(b"Amtlicher Text mit einer Aussage dazu.").hexdigest(),
           "two": hashlib.sha256(b"Ein zweites Dokument mit einem anderen Satz.").hexdigest()}
    said = two_proposals(sha["one"], sha["two"])
    store, one, two, run = answered(root, monkeypatch, said)
    first, second = (dict(p) for p in said["proposals"])
    if what == "the text of one with the quote of the other":
        proposals = [{**first, "evidence": second["evidence"]}]
    elif what == "another kind":
        proposals = [{**second, "kind": "quellenaussage"}]
    elif what == "another direction":
        proposals = [{**second, "evidence": [{**second["evidence"][0], "direction": "supports"}]}]
    elif what == "the same proposal twice":
        proposals = [first, dict(first)]
    elif what == "a quote of the right document it did not give":
        proposals = [{**first, "evidence": [{"sha256": one.sha256, "quote": "einer Aussage dazu", "direction": "supports"}]}]
    else:
        proposals = [{**first, "evidence": []}]
    result = store.propose(run, proposals, actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == [], what
    assert "as the answer of the run holds it" in store.model_run(result["run"])["detail"]


def test_proposals_exactly_as_the_answer_holds_them_are_taken_over(root, monkeypatch):
    sha = {"one": hashlib.sha256(b"Amtlicher Text mit einer Aussage dazu.").hexdigest(),
           "two": hashlib.sha256(b"Ein zweites Dokument mit einem anderen Satz.").hexdigest()}
    said = two_proposals(sha["one"], sha["two"])
    said["proposals"].append(dict(said["proposals"][0]))               # the model gave the first one twice
    store, one, two, run = answered(root, monkeypatch, said)
    # the caller's own additions are not the model's: the case a proposal is filed under
    result = store.propose(run, [dict(p) for p in said["proposals"]], actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "ok" and len(result["claims"]) == 3


# 3: the process at the port, before and after the request; the registration the checks were made against

def test_a_process_that_changes_while_the_request_is_answered_is_reported_and_the_answer_discarded(root, monkeypatch):
    """Review of ``de689c0``, point 3: the check ran once, before the request. Another process of the same name
    takes the port while the request is answered. On ``de689c0`` the run was recorded as verified. A request
    that is sent cannot be called back; the answer is not used, and the proof says that the verification did
    not hold."""
    net = Net(monkeypatch, addresses=("127.0.0.1",))
    register(root, "streng")
    seen = []

    def listeners(port):
        seen.append(port)
        return ([("4711" if len(seen) == 1 else "4712", "ollama", "127.0.0.1")], "lsof")
    monkeypatch.setattr(model_module, "_listeners", listeners)
    sha = original(root, "streng", b"Interner Text.").sha256
    ctx, guard, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    with pytest.raises(ModelError) as caught:
        model.complete(MESSAGES)
    assert "changed while the request was answered" in str(caught.value) and len(net.posted) == 1 and len(seen) == 2
    proof = guard.finish()
    (request,) = proof["requests"]
    assert request["transmission"] == "answered" and request["answer_sha256"] is None
    assert "process changed" in request["after"] and proof["local_verification"] == ["not verified: process changed after the request"]


def test_a_registration_changed_while_the_endpoint_was_checked_refuses(root, monkeypatch):
    """The checks compare the runtime with the registration the guard read. If the manifest names another
    runtime when the decision reads it, the checks were made against something else: refused."""
    net = Net(monkeypatch, addresses=("127.0.0.1",))
    register(root, "streng")

    def listeners(port):
        register(root, "streng", runtime="vllm")          # the operator registers another runtime meanwhile
        return (ALONE, "lsof")
    monkeypatch.setattr(model_module, "_listeners", listeners)
    sha = original(root, "streng", b"Interner Text.").sha256
    _, _, model = a_model(root, "streng", AUTHORITY, [sha], url=LOCAL)
    assert "registration" in refused(lambda: model.complete(MESSAGES)) and net.posted == []


# 4: one class of the endpoint, for the checks before, the collection, the records and the decision

@pytest.mark.parametrize("workspace", ["offen", "streng"])
def test_a_registered_local_runtime_is_local_for_the_report_command_too(root, monkeypatch, capsys, workspace):
    """Review of ``de689c0``, point 4: ``report`` took every endpoint that is not listed for an external
    service. A registered local runtime needed ``--allow-external``, an internal file was left out of the
    passages, and the record said "external". (Its plain-HTTP address was refused before that.)"""
    from test_documents import process
    from open_intelligence.reports import cli as report_cli
    net = Net(monkeypatch, addresses=("127.0.0.1",))
    register(root, workspace)
    inner = original(root, workspace, b"<p>Interne Notiz zur Kapitalertragsteuer und ihrer Zeugin.</p>",
                     name="notiz.html", provider="local-file")
    assert process(root, inner.retrieval_id, workspace).status == "indexed"
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_MODEL", "m")
    monkeypatch.delenv("OI_EMBEDDING_MODEL", raising=False)
    monkeypatch.setattr(report_cli, "MODEL_FACTORY", None)
    code = report_cli.main(["Kapitalertragsteuer Zeugin", "--actor", "tester", "--store", str(root),
                            "--workspace", workspace])
    said = capsys.readouterr()
    assert "external" not in said.err.lower() and "not sent" not in said.err.lower(), said.err
    assert net.posted, "the passage of the internal file was sent to the local runtime"
    assert b"Interne Notiz" in net.posted[0][1]
    (folder,) = (context(root, workspace).directory / "reports").iterdir()
    record = json.loads((folder / "report.json").read_text())
    assert record["disclosure"]["endpoint_class"] == "local" and record["disclosure"]["external_transmission"] is False
    assert "local model runtime" in record["disclosure"]["basis"]
    assert record["search"]["not_sent_not_permitted"] == 0 and code is not None


def test_the_analysis_names_a_local_runtime_as_local(root, monkeypatch, capsys):
    from open_intelligence.ai import cli as ai_cli
    net = Net(monkeypatch, addresses=("127.0.0.1",), answers=[(200, {}, json.dumps({"choices": [{"message": {
        "content": json.dumps({"findings": []})}, "finish_reason": "stop"}], "model": "m"}).encode())])
    register(root, "streng")
    made = original(root, "streng", ("Interner Vermerk. " * 40).encode(), name="v.txt", provider="local-file")
    monkeypatch.setenv("OI_MODEL_BASE_URL", LOCAL)
    monkeypatch.setenv("OI_MODEL", "m")
    code = ai_cli.main([made.retrieval_id, "--max-chunks", "1", "--json", "--actor", "tester", "--store", str(root),
                        "--workspace", "streng"])
    record = json.loads(capsys.readouterr().out)
    assert code == 0 and len(net.posted) == 1
    assert record["disclosure"]["endpoint_class"] == "local" and record["disclosure"]["external_transmission"] is False
    assert record["runs"][-1]["proof"]["external"] is False


# 5: the proof of a run is used once

def test_of_many_at_once_one_stores_a_result_on_a_proof(root, monkeypatch):
    """Review of ``de689c0``, point 5. Eight threads take the same proof at once; then once more afterwards."""
    import threading
    sha = hashlib.sha256(b"Amtlicher Text mit einer Aussage dazu.").hexdigest()
    said = {"proposals": [{"text": "Das Dokument enthält eine Aussage.", "kind": "quellenaussage",
                           "evidence": [{"sha256": sha, "quote": "Amtlicher Text", "direction": "supports"}]}]}
    store, one, two, run = answered(root, monkeypatch, said)
    start, outcomes = threading.Barrier(8), []

    def take():
        mine = KnowledgeStore(store.ctx, WITH_CONSENT)
        start.wait()
        outcomes.append(mine.propose(run, [dict(said["proposals"][0])], actor="tester", since=output.begin(mine.ctx))["outcome"])
    threads = [threading.Thread(target=take) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert sorted(outcomes) == ["failed"] * 7 + ["ok"] and len(store.claims()) == 1
    again = store.propose(run, [dict(said["proposals"][0])], actor="tester", since=output.begin(store.ctx))
    assert again["outcome"] == "failed" and "used for a stored run already" in store.model_run(again["run"])["detail"]
    assert (store.ctx.directory / protection.RUNS / f"{run['proof']}.verwendet").is_file()


def test_a_configuration_that_only_mentions_a_proof_does_not_use_it_up(root, monkeypatch):
    """The earlier check searched the stored configuration of every run for the id as text. A run that merely
    carries that text (a caller's own configuration) must not make the proof count as used."""
    sha = hashlib.sha256(b"Amtlicher Text mit einer Aussage dazu.").hexdigest()
    said = {"proposals": [{"text": "Das Dokument enthält eine Aussage.", "kind": "quellenaussage",
                           "evidence": [{"sha256": sha, "quote": "Amtlicher Text", "direction": "supports"}]}]}
    store, one, two, run = answered(root, monkeypatch, said)
    bare = store.propose({"provider": "x", "model": "m", "external": False,
                          "configuration": {"note": {"run": run["proof"]}}}, [], actor="tester", since=output.begin(store.ctx))
    assert bare["outcome"] == "ok"
    result = store.propose(run, [dict(said["proposals"][0])], actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "ok", store.model_run(result["run"])["detail"]


# == review of ``aed2ea9`` ============================================================================
# R1: real errors of the file system while the proof is written

GUTACHTEN = ("Gutachten. Die Musterbank AG zahlte im Jahr 2025 eine Strafe. " + "Weiterer Text des Gutachtens. " * 30).encode()
FOUND = {"entities": [], "relationships": [], "claims": [{
    "statement": "Die Musterbank AG zahlte eine Strafe", "subject": "Musterbank AG", "date": None,
    "quote": "Die Musterbank AG zahlte im Jahr 2025 eine Strafe"}]}


def chat(payload) -> tuple:
    return 200, {}, json.dumps({"choices": [{"message": {"content": json.dumps(payload)}, "finish_reason": "stop"}],
                                "model": "m"}).encode()


def analysis(root, monkeypatch, capsys, made, answers, *extra):
    """One run of ``analyze-original`` over ``made`` with the real adapter; (exit code or the exception that
    ended it, what was printed, the network, the analysis file as it stands)."""
    from open_intelligence.ai import cli as ai_cli
    net = Net(monkeypatch, answers=list(answers))
    for name, value in (("OI_MODEL_BASE_URL", EXTERNAL), ("OI_MODEL", "m"), ("OI_MODEL_API_KEY", KEY)):
        monkeypatch.setenv(name, value)
    try:
        code = ai_cli.main([made.retrieval_id, "--max-chunks", "1", "--actor", "tester", "--store", str(root),
                            "--workspace", "offen", "--allow-external", *extra])
    except BaseException as error:       # an abrupt end (the tests of R3) or an error nothing handled
        code = error
    said = capsys.readouterr()
    (saved,) = [json.loads(p.read_text()) for p in (context(root, "offen").directory / "analyses").glob("*.json")]
    return code, said, net, saved


def file_system_fails_at(monkeypatch, ctx, step):
    """A real error of the file system at one step of writing the proof of a run (``OSError``, as the system
    raises it), only for files of the proofs."""
    import errno
    runs = ctx.directory / protection.RUNS
    full = OSError(errno.ENOSPC, "No space left on device")
    if step == "mkdir":
        runs.parent.mkdir(parents=True, exist_ok=True)
        runs.write_text("no directory")                      # the place of the proofs is a file: mkdir fails
        return
    real_open, real_fdopen, real_fsync, mine = os.open, os.fdopen, os.fsync, set()

    def opening(path, flags, *more, **options):
        if protection.RUNS not in str(path):
            return real_open(path, flags, *more, **options)
        if step == "open":
            raise full
        fd = real_open(path, flags, *more, **options)
        mine.add((fd, os.fstat(fd).st_ino))        # by number and file: a number is used again after a close
        return fd

    def ours(fd):
        try:
            return (fd, os.fstat(fd).st_ino) in mine
        except OSError:
            return False

    def fdopening(fd, *more, **options):
        handle = real_fdopen(fd, *more, **options)
        if not ours(fd) or step not in ("write", "flush"):
            return handle

        class Failing:
            def __enter__(self):
                return self

            def __exit__(self, *error):
                handle.close()

            def __getattr__(self, name):
                return getattr(handle, name)

            def write(self, text):
                if step == "write":
                    handle.write(text[:len(text) // 2])      # half of it is in the file
                    handle.flush()
                    raise full
                return handle.write(text)

            def flush(self):
                raise full
        return Failing()

    def fsyncing(fd):
        if ours(fd) and step == "fsync":
            raise full                                       # the whole text is in the file, not known to be kept
        return real_fsync(fd)
    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(os, "fdopen", fdopening)
    monkeypatch.setattr(os, "fsync", fsyncing)


def proofs(root) -> list:
    """Every file of the place of the proofs that reads as a proof of a run."""
    ctx, found = context(root, "offen"), []
    runs = ctx.directory / protection.RUNS
    for path in runs.glob("*.json") if runs.is_dir() else ():
        try:
            found.append(protection.read_run(ctx, path.stem, ledger=_ledger(ctx)))
        except StoreError:
            pass
    return found


@pytest.mark.parametrize("step", ["mkdir", "open", "write", "flush", "fsync"])
def test_a_file_system_error_while_the_proof_is_written_is_no_successful_analysis(root, monkeypatch, capsys, step):
    """Review of ``aed2ea9``, R1: the commands handled only a refusal of the decision module. A real error of
    the file system ended ``analyze-original`` with an unhandled exception, the excerpt stayed stored as
    analysed, and after a failed ``fsync`` (or a write cut short) a file stood at the place of the proof."""
    from open_intelligence.cli_common import FAILED
    made = original(root, "offen", GUTACHTEN, name="g.txt")
    file_system_fails_at(monkeypatch, context(root, "offen"), step)
    code, said, net, saved = analysis(root, monkeypatch, capsys, made, [chat(FOUND)])
    assert len(net.posted) == 1 and code == FAILED, code
    assert "proof of this run could not be recorded" in said.err and "may have reached" in said.err
    assert proofs(root) == [], "nothing at the place of the proofs reads as a proof"
    runs = context(root, "offen").directory / protection.RUNS
    assert not runs.is_dir() or list(runs.iterdir()) == [], "nothing unfinished is left behind"
    assert saved["findings"] == [] and saved["coverage"]["excerpts_analyzed"] == [] and "provisional" not in saved
    assert saved["runs"][-1]["state"] == "no proof" and saved["runs"][-1]["requests_sent"] == {"answered": 1, "unknown": 0}


@pytest.mark.parametrize("step", ["mkdir", "fsync"])
def test_a_file_system_error_while_the_proof_is_written_is_no_report(tmp_path, monkeypatch, capsys, step):
    import test_reports
    from test_documents import process, store
    root = tmp_path / "store"
    monkeypatch.setenv("OI_MODEL_BASE_URL", test_reports.LOCAL)
    monkeypatch.setenv("OI_MODEL", "fake-27b")
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", test_reports.LOCAL)
    monkeypatch.delenv("OI_EMBEDDING_MODEL", raising=False)
    monkeypatch.setattr(test_reports.report_cli, "MODEL_FACTORY", lambda config: test_reports.FakeModel(config))
    for content, name, kind in ((test_reports.HTML, "antwort.html", "text/html"),
                                (test_reports.LDA, "filing.json", "application/json")):
        assert process(root, store(root, None, content, name=name, content_type=kind).retrieval_id).status == "indexed"
    ctx = context(root, None)
    runs = ctx.directory / protection.RUNS
    file_system_fails_at(monkeypatch, ctx, step)
    out = tmp_path / "export"
    try:
        code = test_reports.run(root, test_reports.QUESTION, "--out-dir", str(out))
    except OSError as error:
        code = error
    said = capsys.readouterr()
    assert code not in (0, None) and not isinstance(code, OSError), code
    assert "proof of this run could not be recorded" in said.err and not out.exists()
    reports = ctx.directory / "reports"
    assert not reports.exists() or not any(p.name.startswith("report.") for f in reports.iterdir() for p in f.iterdir())
    assert not runs.is_dir() or list(runs.glob("*.json")) == []


def test_half_a_proof_is_no_proof(root, monkeypatch):
    """A file at the place of a proof that holds only the beginning of one (a write that was cut short) is
    refused, and so is a result that names it."""
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    path = ctx.directory / protection.RUNS / f"{proof['run']}.json"
    whole = path.read_text()
    path.write_text(whole[:len(whole) // 2])
    with pytest.raises(StoreError):
        protection.read_run(ctx, proof["run"], ledger=_ledger(ctx))
    store = KnowledgeStore(ctx, WITH_CONSENT)
    result = store.propose({"provider": "extern", "model": "m", "external": True, "inputs": [made.sha256],
                            "proof": proof["run"], "result": reply.text}, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
    assert result["outcome"] == "failed" and store.claims() == []


# R2: a run without its proof changes nothing of what earlier runs proved

def judged(record, verdict="supported") -> tuple:
    return chat({"verdicts": [{"id": f"{f['id']}.{n}", "verdict": verdict, "reason": "judged"}
                              for f in record["findings"] for n in range(1, 6)]})


def test_assessments_of_earlier_findings_by_a_run_without_proof_are_discarded(root, monkeypatch, capsys):
    """Review of ``aed2ea9``, R2. Run 1 extracts a finding and has its proof. Run 2 continues the analysis and
    assesses that finding; its proof cannot be recorded. On ``aed2ea9`` the assessment of run 2 stayed in the
    finding of run 1."""
    from open_intelligence.cli_common import FAILED
    made = original(root, "offen", GUTACHTEN, name="g.txt")
    code, said, net, first = analysis(root, monkeypatch, capsys, made, [chat(FOUND)])
    assert code == 0 and len(first["findings"]) == 1 and first["findings"][0]["evidence"]["verified"]
    assert first["findings"][0]["semantic_support"]["status"] == "not_assessed"
    with monkeypatch.context() as patch:
        proof_cannot_be_written(patch)
        code, said, net, second = analysis(root, patch, capsys, made, [judged(first)], "--resume", "--assess-support")
    assert code == FAILED and len(net.posted) == 1, said.err        # the assessment was asked for and answered
    assert second["findings"] == first["findings"] and second["excerpts"] == first["excerpts"]
    assert second["usage"] == first["usage"] and second["disclosure"] == first["disclosure"]
    assert second["runs"][0] == first["runs"][0] and second["runs"][-1]["state"] == "no proof"
    assert second["runs"][-1]["requests_sent"] == {"answered": 1, "unknown": 0} and "provisional" not in second
    # with its proof, the same continuation is kept
    code, said, net, third = analysis(root, monkeypatch, capsys, made, [judged(first)], "--resume", "--assess-support")
    assert code == 0 and third["findings"][0]["semantic_support"]["status"] == "supported"
    assert third["runs"][-1]["state"] == "proven"


# R3: what a run has not proved yet is stored as provisional, and never taken up as a result

def test_what_a_run_saves_before_its_proof_is_marked_provisional(root, monkeypatch, capsys):
    """Review of ``aed2ea9``, R3: every save during a run showed the excerpt as analysed, like a finished one."""
    import copy
    from open_intelligence.ai import cli as ai_cli
    made = original(root, "offen", GUTACHTEN, name="g.txt")
    real, saves = ai_cli._save, []

    def saving(path, record, *more, **options):
        saves.append(copy.deepcopy(record))
        return real(path, record, *more, **options)
    monkeypatch.setattr(ai_cli, "_save", saving)
    code, said, net, saved = analysis(root, monkeypatch, capsys, made, [chat(FOUND)])
    assert code == 0 and len(saves) >= 2
    for before in saves[:-1]:
        assert "not proven" in before["provisional"]["state"]
        assert before["findings"] == [] and before["coverage"]["excerpts_analyzed"] == []   # nothing counts yet
        assert before["provisional"]["record"]["coverage"]["excerpts_analyzed"] == [1]
    assert "provisional" not in saves[-1] and saves[-1]["coverage"]["excerpts_analyzed"] == [1]
    assert saved["runs"][-1]["state"] == "proven" and len(saved["findings"]) == 1


def test_a_run_that_ends_abruptly_before_its_proof_leaves_no_result_and_is_not_taken_up(root, monkeypatch, capsys):
    """The process ends after the answer and before the proof: nothing more is written, so the file is what the
    last save of the run left. On ``aed2ea9`` that was an analysed excerpt with its findings; a continuation
    took it for done and asked nothing."""
    made = original(root, "offen", GUTACHTEN, name="g.txt")
    with monkeypatch.context() as patch:
        def ends(self):
            raise KeyboardInterrupt
        patch.setattr(ModelGuard, "finish", ends)
        ended, said, net, left = analysis(root, patch, capsys, made, [chat(FOUND)])
    assert isinstance(ended, KeyboardInterrupt) and len(net.posted) == 1
    assert left["findings"] == [] and left["coverage"]["excerpts_analyzed"] == [] and left["coverage"]["complete"] is False
    assert "not proven" in left["provisional"]["state"] and proofs(root) == []
    code, said, net, again = analysis(root, monkeypatch, capsys, made, [chat(FOUND)], "--resume")
    assert code == 0 and len(net.posted) == 1, "the excerpt is asked again"
    assert again["analysis_id"] == left["analysis_id"] and "provisional" not in again
    assert [run.get("state") for run in again["runs"]] == ["ended without proof", "proven"]
    assert again["runs"][0]["requests_sent"] == "unknown" and "not known" in said.err
    assert len(again["findings"]) == 1 and again["coverage"]["excerpts_analyzed"] == [1]


def test_assessments_of_a_run_that_ended_abruptly_are_not_taken_up(root, monkeypatch, capsys):
    made = original(root, "offen", GUTACHTEN, name="g.txt")
    code, said, net, first = analysis(root, monkeypatch, capsys, made, [chat(FOUND)])
    with monkeypatch.context() as patch:
        def ends(self):
            raise KeyboardInterrupt
        patch.setattr(ModelGuard, "finish", ends)
        ended, said, net, left = analysis(root, patch, capsys, made, [judged(first, "unsupported")], "--resume",
                                          "--assess-support")
    assert isinstance(ended, KeyboardInterrupt) and len(net.posted) == 1
    assert left["findings"] == first["findings"]                       # as run 1 proved them
    code, said, net, again = analysis(root, monkeypatch, capsys, made, [judged(first)], "--resume", "--assess-support")
    assert code == 0 and len(net.posted) == 1 and again["findings"][0]["semantic_support"]["status"] == "supported"


# R4: the mark of a used proof stays unless it is certain that nothing was stored

@pytest.mark.parametrize("fails", ["after the commit", "at the commit"])
def test_the_mark_of_a_used_proof_stays_when_the_outcome_of_storing_is_not_certain(root, monkeypatch, fails):
    """Review of ``aed2ea9``, R4: the mark was taken back after every error, also one that came after the
    transaction was committed. The proof was then free again, although a run was stored on it."""
    import contextlib
    import sqlite3
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": True, "inputs": [made.sha256], "proof": proof["run"],
           "result": reply.text}
    real, real_use, storing = KnowledgeStore._transaction, protection.use_run, []

    def use(*args, **options):                                  # the transaction that stores the run on the proof
        real_use(*args, **options)
        storing.append(True)

    @contextlib.contextmanager
    def failing(self):
        if fails == "after the commit":
            with real(self) as db:
                yield db
            if storing:
                raise OSError(5, "Input/output error")          # committed; then something fails
            return
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            yield db
            if not storing:
                db.execute("COMMIT")
                return
            db.execute("ROLLBACK")                              # the commit fails; the caller only sees its error
            raise sqlite3.OperationalError("disk I/O error")
    with monkeypatch.context() as patch:
        patch.setattr(KnowledgeStore, "_transaction", failing)
        patch.setattr(protection, "use_run", use)
        try:
            store.propose(run, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
        except (OSError, sqlite3.OperationalError):
            pass                              # the record of the failed attempt could not be stored either
    marker = ctx.directory / protection.RUNS / f"{proof['run']}.verwendet"
    assert marker.is_file(), "the outcome is not certain: the proof stays used"
    stored_before = len(store.claims())
    assert stored_before == (1 if fails == "after the commit" else 0)
    again = store.propose(run, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))
    assert again["outcome"] == "failed" and "used for a stored run already" in store.model_run(again["run"])["detail"]
    assert len(store.claims()) == stored_before


def test_the_mark_of_a_used_proof_is_not_set_when_nothing_is_stored_for_certain(root, monkeypatch):
    """An error before the commit is attempted (here: the model's proposal claims to be verbatim) rolls the
    transaction back for certain; the proof is not used up by it."""
    ctx, made, proof, reply = a_run(root, "offen", monkeypatch)
    store = KnowledgeStore(ctx, WITH_CONSENT)
    run = {"provider": "extern", "model": "m", "external": True, "inputs": [made.sha256], "proof": proof["run"],
           "result": reply.text}
    refused_one = store.propose(run, [{**proposal(made.sha256)[0], "rendering": "woertlich"}], actor="tester", since=output.begin(store.ctx))
    assert refused_one["outcome"] == "failed"
    assert not (ctx.directory / protection.RUNS / f"{proof['run']}.verwendet").exists()
    assert store.propose(run, proposal(made.sha256), actor="tester", since=output.begin(store.ctx))["outcome"] == "ok"


# == acceptance of checkpoint 3: the two remaining conditions =========================================
# 1: the proof is written under a name of its own, linked exclusively, and never by a step that could overwrite

def used_permit(ctx):
    subject = protection.originals_subject([hashlib.sha256(TEXT).hexdigest()])
    endpoint = protection.ModelEndpoint(EXTERNAL, ("203.0.113.5",))
    permit = protection.decide_model_request(ctx, WITH_CONSENT, subject, endpoint, "1" * 64, operation="0" * 32, env={})
    protection.redeem(permit, ctx=ctx, authority=WITH_CONSENT, way=permit.way, operation="0" * 32,
                      content_sha256="1" * 64, endpoint=endpoint)
    return {"permit": permit, "transmission": "unknown"}


def test_a_file_system_that_cannot_link_gets_no_proof(root, monkeypatch):
    """Condition 1: on ``ca733a9`` a file system without hard links got the proof by a rename after a look
    whether the name was free, which is not exclusive. Now it is refused, and nothing is left."""
    import errno
    original(root, "offen", TEXT)
    ctx = context(root, "offen")

    def no_links(source, target, **options):
        raise OSError(errno.EPERM, "Operation not permitted")
    monkeypatch.setattr(os, "link", no_links)
    with pytest.raises(StoreError) as caught:
        protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    assert "could not be written" in str(caught.value.detail)
    assert list((ctx.directory / protection.RUNS).iterdir()) == []


def test_a_proof_is_never_overwritten_and_other_unfinished_files_are_left_alone(root):
    """What stands at the name of a proof stays as it is, whatever it is; and a file another attempt left
    unfinished is not this attempt's to remove (on ``ca733a9`` one fixed name was shared and removed)."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    first = protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    kept = (runs / f"{'a' * 32}.json").read_bytes()
    (runs / f"{'a' * 32}.unfertig").write_text("of another attempt")
    (runs / f"{'b' * 32}.json").write_text("something else stands here")
    for run in ("a" * 32, "b" * 32):
        with pytest.raises(StoreError) as caught:
            protection.record_run(ctx, WITH_CONSENT, run, [used_permit(ctx)])
        assert "recorded already" in str(caught.value.detail)
    assert (runs / f"{'a' * 32}.json").read_bytes() == kept and hashlib.sha256(kept).hexdigest() == first["proof_sha256"]
    assert (runs / f"{'b' * 32}.json").read_text() == "something else stands here"
    # K2 (E-1): beside the core stands its texts file
    assert sorted(p.name for p in runs.iterdir()) == [f"{'a' * 32}.json", f"{'a' * 32}.texte.json",
                                                       f"{'a' * 32}.unfertig", f"{'b' * 32}.json"]


# 2: a separate analysis process is killed before its proof, and the analysis is continued

class Killing(http.server.BaseHTTPRequestHandler):
    """A model runtime that answers the first chat request and, when the second one has arrived, kills the
    process that sent it (SIGKILL: no handler, no cleanup runs there)."""
    victim, posts, kill = None, [], True

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "m"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        import signal
        data = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).posts.append(data)
        if type(self).kill and len(type(self).posts) == 2:
            os.kill(type(self).victim.pid, signal.SIGKILL)
            return
        body = chat(FOUND if b"Musterbank" in data else {"entities": [], "relationships": [], "claims": []})[2]
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_a_killed_analysis_process_leaves_no_result_and_its_transmissions_count_as_unknown(root):
    """Condition 2, with a real second process: ``analyze-original`` runs as its own process against a server
    on the loopback address, is killed while its second request is out (the first excerpt is answered and
    saved, the proof is not written), and the analysis is then continued by another process."""
    import subprocess
    import sys
    Killing.victim, Killing.posts, Killing.kill = None, [], True
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Killing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/v1"
        listeners, how = model_module._listeners(server.server_address[1])
        names = sorted({name for _, name, _ in listeners or []})
        register(root, "offen", base_url=url, runtime=(names or ["unbekannt"])[0])
        text = ("Gutachten. Die Musterbank AG zahlte im Jahr 2025 eine Strafe. " + "Weiterer Text des Gutachtens. " * 200)
        made = original(root, "offen", text.encode(), name="g.txt")
        environment = {**{k: v for k, v in os.environ.items() if not k.startswith("OI_")},
                       "OI_MODEL_BASE_URL": url, "OI_MODEL": "m"}
        command = [sys.executable, "-m", "open_intelligence", "analyze-original", made.retrieval_id, "--max-chunks", "2",
                   "--chunk-chars", "2000", "--actor", "tester", "--store", str(root), "--workspace", "offen"]
        Killing.victim = subprocess.Popen(command, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = Killing.victim.communicate(timeout=120)
        assert Killing.victim.returncode < 0 and len(Killing.posts) == 2, (Killing.victim.returncode, err[-600:])
        (path,) = (context(root, "offen").directory / "analyses").glob("*.json")
        left = json.loads(path.read_text())
        assert left["findings"] == [] and left["coverage"]["excerpts_analyzed"] == [] and "runs" in left
        assert "not proven" in left["provisional"]["state"] and "unknown" in left["provisional"]["requests_sent"]
        assert left["provisional"]["record"]["coverage"]["excerpts_analyzed"] == [1]      # answered, not proven
        assert proofs(root) == []
        Killing.kill, Killing.posts = False, []
        done = subprocess.run([*command, "--resume"], env=environment, capture_output=True, timeout=120)
        assert done.returncode == 0, done.stderr[-600:]
        assert b"not known" in done.stderr and len(Killing.posts) == 2, "both excerpts are asked again"
        again = json.loads(path.read_text())
        assert "provisional" not in again and again["coverage"]["excerpts_analyzed"] == [1, 2]
        assert [run.get("state") for run in again["runs"]] == ["ended without proof", "proven"]
        assert again["runs"][0]["requests_sent"] == "unknown"
        assert len(again["findings"]) == 1 and len(proofs(root)) == 1
    finally:
        server.shutdown()
        server.server_close()


# == final review of K1 (``3cbdc84``) ==================================================================
# 3: the proof is kept, with its entry in the directory, or there is none

def test_the_directory_of_the_proof_is_synchronized_and_a_failure_there_leaves_no_proof(root, monkeypatch):
    """Point 3: on ``3cbdc84`` the file was synchronized, its entry in the directory was not. A proof whose
    entry is not known to be kept is no proof: if the directory cannot be synchronized, the entry is taken back
    and the caller gets a refusal."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    real, synced, fail = os.fsync, [], []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            synced.append(os.fstat(fd).st_ino)
            if fail:
                fail.clear()         # this one fails; the synchronization of the withdrawal after it works
                raise OSError(5, "Input/output error")
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    proof = protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    assert os.stat(runs).st_ino in synced, "the directory that holds the proof was synchronized"
    assert os.stat(runs.parent).st_ino in synced, "and, as the directory was new, the one that holds it"
    assert protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))["proof_sha256"] == proof["proof_sha256"]
    fail.append(True)
    kept = used_permit(ctx)
    with pytest.raises(StoreError) as caught:
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [kept])
    assert "could not be written" in str(caught.value.detail)
    assert sorted(p.name for p in runs.iterdir()) == [f"{'a' * 32}.json", f"{'a' * 32}.texte.json"], \
        "the entry of the second one is taken back (K2: with its texts file)"
    with pytest.raises(StoreError):
        protection.read_run(ctx, "b" * 32, ledger=_ledger(ctx))
    fail.clear()                                          # the requests are still known: the run can be recorded
    assert protection.record_run(ctx, WITH_CONSENT, "b" * 32, [kept])["run"] == "b" * 32


# 4: a used permit stands in the proof of one run

def test_one_used_permit_does_not_get_into_the_proofs_of_two_runs_at_once(root, monkeypatch):
    """Point 4: ``record_run`` read the register of used permits, wrote the proof and only then took the
    permits out. Two calls at the same time, for two runs, both found the same permit. Here both are inside
    ``record_run`` at once: each waits, where it writes, until the other one is there too."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    shared = used_permit(ctx)
    real, both = os.fsync, threading.Barrier(2)

    def fsync(fd):
        if not stat.S_ISDIR(os.fstat(fd).st_mode):
            try:
                both.wait(timeout=3)                       # the other call is writing too (or was refused before)
            except threading.BrokenBarrierError:
                pass
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    outcomes = {}

    def record(run):
        try:
            outcomes[run] = protection.record_run(ctx, WITH_CONSENT, run, [shared])["run"]
        except StoreError as error:
            outcomes[run] = error
    threads = [threading.Thread(target=record, args=(letter * 32,)) for letter in "ab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    recorded = [run for run, outcome in outcomes.items() if outcome == run]
    assert len(recorded) == 1, outcomes
    assert len(proofs(root)) == 1 and proofs(root)[0]["run"] == recorded[0]
    with pytest.raises(StoreError):                        # and never again, for a third run
        protection.record_run(ctx, WITH_CONSENT, "c" * 32, [shared])


def test_one_used_permit_is_not_named_twice_in_one_proof(root):
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    once = used_permit(ctx)
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "a" * 32, [once, dict(once)])
    assert proofs(root) == []
    assert protection.record_run(ctx, WITH_CONSENT, "a" * 32, [once])["run"] == "a" * 32   # nothing was used up


# == remaining work after the final review (``4a7a506``) ================================================
# the proof of a run when it is not certain what became of it

def _directory_sync(monkeypatch, at_sync):
    """Call ``at_sync()`` whenever a directory is synchronized (``fsync`` of a directory)."""
    import stat
    real = os.fsync

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            at_sync()
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)


def _the_proof_cannot_be_removed(monkeypatch, runs):
    real = os.unlink

    def unlink(path, *more, **options):
        if str(path).startswith(str(runs)) and str(path).endswith(".json"):
            raise PermissionError(1, "Operation not permitted")
        return real(path, *more, **options)
    monkeypatch.setattr(os, "unlink", unlink)


def test_a_proof_whose_outcome_is_not_certain_is_no_proof_and_its_permits_stay_used(root, monkeypatch):
    """Linked, then the directory cannot be synchronized, then the entry cannot be taken back either. On
    ``4a7a506`` the file left there read as a proof, and the permits went back into the register, so the same
    requests could be recorded once more for another run."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    request = used_permit(ctx)

    def fails():
        raise OSError(5, "Input/output error")
    with monkeypatch.context() as patch:
        _directory_sync(patch, fails)
        _the_proof_cannot_be_removed(patch, runs)
        with pytest.raises(StoreError) as caught:
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    assert "not known to be kept" in str(caught.value.detail)
    assert (runs / f"{'a' * 32}.json").exists(), "the file could not be removed"
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))                 # ... and is no proof for anyone
    assert proofs(root) == []
    with pytest.raises(StoreError):                        # the requests are not free for another run
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [request])
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])


def test_a_proof_is_no_proof_for_a_reader_before_its_directory_is_synchronized(root, monkeypatch):
    """Another reader (a second process that stores a result) looks at the proof between the link and the
    synchronization of the directory. On ``4a7a506`` it read a proof there that was not yet known to be kept."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    seen, syncs = [], []

    def reads():
        syncs.append(True)
        if len(syncs) > 2:       # the directory and the one above are synchronized: from then on it is a proof
            return               # (a third synchronization keeps the removal of the unfinished file)
        try:
            protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
            seen.append("read as a proof")
        except StoreError:
            seen.append("refused")
        try:
            protection.use_run(ctx, "a" * 32, "someone else", ledger=_ledger(ctx))
            seen.append("used")
        except StoreError:
            seen.append("refused")
    _directory_sync(monkeypatch, reads)
    proof = protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    assert len(seen) == 4 and set(seen) == {"refused"}, seen
    assert protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))["proof_sha256"] == proof["proof_sha256"]     # afterwards it is one


def test_a_run_that_ended_while_its_proof_was_written_has_no_proof_and_its_permits_stay_used(root, monkeypatch):
    """The process ends after the link and before the directory is synchronized. Nothing is cleaned up then
    (here: an interruption nothing handles; ``record_run`` cleans up nothing on it, so the directory is as a
    killed process leaves it). What stands there is no proof, now or for a later process."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    request = used_permit(ctx)

    def ends():
        raise KeyboardInterrupt
    with monkeypatch.context() as patch:
        _directory_sync(patch, ends)
        with pytest.raises(KeyboardInterrupt):
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    left = sorted(p.name for p in runs.iterdir())
    # K2 (E-1): the texts file stands beside the core
    assert len(left) == 3 and f"{'a' * 32}.json" in left and f"{'a' * 32}.texte.json" in left \
        and any(name.endswith(".unfertig") for name in left), left
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [request])


def test_the_directory_above_is_synchronized_also_when_another_call_made_the_directory_of_the_proofs(root, monkeypatch):
    """Two first calls at once: one makes the directory of the proofs, the other finds it there. On
    ``4a7a506`` only the one that made it synchronized the directory above; the other one's proof then stood
    in a directory whose own entry was not known to be kept."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    runs.mkdir(mode=0o700)                                 # made by the other call, a moment ago
    real, synced = os.fsync, []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            synced.append(os.fstat(fd).st_ino)
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    assert os.stat(runs).st_ino in synced and os.stat(runs.parent).st_ino in synced


def test_two_first_proofs_at_once_are_both_recorded(root):
    """The directory of the proofs does not exist yet; two runs record their proof at the same time."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    requests = {letter * 32: used_permit(ctx) for letter in "ab"}
    start, outcomes = threading.Barrier(2), {}

    def record(run):
        start.wait()
        try:
            outcomes[run] = protection.record_run(ctx, WITH_CONSENT, run, [requests[run]])["run"]
        except StoreError as error:
            outcomes[run] = error
    threads = [threading.Thread(target=record, args=(run,)) for run in requests]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert outcomes == {run: run for run in requests}, outcomes
    assert sorted(p["run"] for p in proofs(root)) == sorted(requests)


# == remaining corrections after the independent review of ``96fcbc5`` ==================================

def _a_proof(root, run="a" * 32):
    """A recorded proof; (context, directory of the proofs, its path, its bytes)."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    protection.record_run(ctx, WITH_CONSENT, run, [used_permit(ctx)])
    path = ctx.directory / protection.RUNS / f"{run}.json"
    return ctx, path.parent, path, path.read_bytes()


def _not_listable(monkeypatch, runs):
    """The directory of the proofs cannot be listed; its files can still be opened by name (as with a
    directory that may be searched but not read). Done at the calls that list, so that it holds for root too."""
    real_scandir, real_listdir = os.scandir, os.listdir

    def refuse(real):
        def call(path=".", *more, **options):
            if os.path.realpath(os.fspath(path)) == os.path.realpath(runs):
                raise PermissionError(13, "Permission denied")
            return real(path, *more, **options)
        return call
    monkeypatch.setattr(os, "scandir", refuse(real_scandir))
    monkeypatch.setattr(os, "listdir", refuse(real_listdir))


def test_a_proof_in_a_directory_that_cannot_be_listed_is_not_taken(root, monkeypatch):
    """R1: the search for an unfinished companion swallowed the error of a directory that cannot be listed and
    found "none". Here the proof was never confirmed (its companion stands beside it); with the directory not
    listable, ``96fcbc5`` read it as a proof."""
    ctx, runs, path, _ = _a_proof(root)
    os.link(path, runs / f"{'a' * 32}.0123456789abcdef.unfertig")     # as a writer leaves it before the confirmation
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    _not_listable(monkeypatch, runs)
    assert path.read_bytes()                                            # the file itself is readable
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.use_run(ctx, "a" * 32, "someone", ledger=_ledger(ctx))


def test_a_confirmed_proof_is_not_taken_either_while_the_directory_cannot_be_listed(root, monkeypatch):
    """What cannot be established is not taken for the absence of an unfinished companion (fail closed)."""
    ctx, runs, path, _ = _a_proof(root)
    assert protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))["run"] == "a" * 32
    _not_listable(monkeypatch, runs)
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))


def test_a_reader_does_not_get_the_proof_of_a_second_attempt_that_is_not_confirmed(root, monkeypatch):
    """R2, the interleaving made deterministic. A first attempt to write the proof has linked it; the reader
    sees that the file is there. The attempt fails and is taken back (proof and companion gone). The reader
    looks for a companion: none. A second attempt for the same run links its proof, not yet confirmed. The
    reader reads the file. On ``96fcbc5`` it got the unconfirmed proof of the second attempt, because the
    three steps looked at the name three times instead of at one file once."""
    ctx, runs, path, proof = _a_proof(root)
    first, second = runs / f"{'a' * 32}.1111111111111111.unfertig", runs / f"{'a' * 32}.2222222222222222.unfertig"
    os.link(path, first)                                       # attempt 1: linked, not confirmed
    done = []

    def writer_moves_on():
        if done:
            return
        done.append(True)
        path.unlink()                                          # attempt 1 is taken back
        first.unlink()

    def second_attempt():
        if len(done) == 1:
            done.append(True)
            second.write_bytes(proof)                          # attempt 2: written, linked, not confirmed
            os.link(second, path)
    from pathlib import Path as _Path
    real_glob, real_listdir, real_scandir = _Path.glob, os.listdir, os.scandir

    def glob(self, pattern, **options):                        # how ``96fcbc5`` looked for the companion
        if self == runs:
            writer_moves_on()
            found = list(real_glob(self, pattern, **options))
            second_attempt()
            return iter(found)
        return real_glob(self, pattern, **options)

    def listing(real):                                         # and every other way to list the directory
        def call(target=".", *more, **options):
            if os.path.realpath(os.fspath(target)) != os.path.realpath(runs):
                return real(target, *more, **options)
            writer_moves_on()
            found = real(target, *more, **options)
            found = list(found) if real is real_listdir else found
            second_attempt()
            return found
        return call
    monkeypatch.setattr(_Path, "glob", glob)
    monkeypatch.setattr(os, "listdir", listing(real_listdir))
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    monkeypatch.undo()
    with pytest.raises(StoreError):                            # and afterwards: attempt 2 is still not confirmed
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))


def test_permits_go_back_only_when_the_withdrawal_of_the_proof_is_known_to_be_kept(root, monkeypatch):
    """R3: the directory cannot be synchronized after the link; the entry is taken back. On ``96fcbc5`` the
    permits went back as soon as the entry was removed, although that removal was not known to be kept either:
    after a power failure the proof could stand again, with its requests recorded once more elsewhere."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    real, calls = os.fsync, []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            calls.append(True)
            raise OSError(5, "Input/output error")              # every synchronization of a directory fails
        return real(fd)
    request = used_permit(ctx)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fsync)
        with pytest.raises(StoreError) as caught:
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    assert len(calls) >= 2, "the withdrawal was synchronized too (and failed)"
    assert "not recorded again" in str(caught.value.detail)
    assert not (runs / f"{'a' * 32}.json").exists()
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):                             # not certain: the requests stay used
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [request])


def test_permits_go_back_when_the_withdrawal_of_the_proof_is_kept(root, monkeypatch):
    """The counterpart: the first synchronization fails, the one of the withdrawal works. Then it is certain
    that no proof stands; nothing is left, and the run can be recorded."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    real, calls = os.fsync, []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            calls.append(True)
            if len(calls) == 1:
                raise OSError(5, "Input/output error")
        return real(fd)
    request = used_permit(ctx)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fsync)
        with pytest.raises(StoreError):
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    assert list(runs.iterdir()) == []
    assert protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])["run"] == "a" * 32


def test_an_unfinished_file_of_someone_else_at_the_drawn_name_is_not_removed(root, monkeypatch):
    """R4: the name drawn for the unfinished file is taken. Creating it fails (exclusive), and on ``96fcbc5``
    the clean-up then removed the file that stood there, which this call had not made."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    runs.mkdir(mode=0o700)
    foreign = runs / f"{'a' * 32}.{'ab' * 8}.unfertig"
    foreign.write_text("of another attempt")
    drawn = protection.secrets.token_hex                  # P3-R2: the permit keeps its real format (32 hex)
    monkeypatch.setattr(protection.secrets, "token_hex", lambda size=8: "ab" * 8 if size == 8 else drawn(size))
    request = used_permit(ctx)
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    assert foreign.read_text() == "of another attempt"
    monkeypatch.undo()
    foreign.unlink()                                            # with the name free, the run is recorded
    assert protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])["run"] == "a" * 32


def test_nothing_is_removed_when_the_unfinished_file_could_not_be_made(root, monkeypatch):
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    real_open, real_unlink, removed = os.open, os.unlink, []

    def opening(path, flags, *more, **options):
        if str(path).endswith(".unfertig"):
            raise OSError(28, "No space left on device")
        return real_open(path, flags, *more, **options)

    def unlink(path, *more, **options):
        removed.append(str(path))
        return real_unlink(path, *more, **options)
    monkeypatch.setattr(os, "open", opening)
    monkeypatch.setattr(os, "unlink", unlink)
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    # K2 (E-1): the texts file this call made before the core goes again; nothing else is removed
    assert removed == [str(protection.texts_path(ctx, "a" * 32))] and list(runs.iterdir()) == []


KILLED_WHILE_RECORDING = """
import hashlib, os, signal, stat, sys
sys.path.insert(0, sys.argv[2])
from pathlib import Path
from open_intelligence.cli_common import context
from open_intelligence.data import output, protection
from protection_fixtures import WITH_CONSENT, make_store, original
root = make_store(Path(sys.argv[1]))
text = b"Amtlicher Text mit einer Aussage dazu."
original(root, "offen", text)
ctx = context(root, "offen")
endpoint = protection.ModelEndpoint("https://models.example.net/v1", ("203.0.113.5",))
permit = protection.decide_model_request(ctx, WITH_CONSENT, protection.originals_subject([hashlib.sha256(text).hexdigest()]),
                                         endpoint, "1" * 64, operation="0" * 32, env={})
protection.redeem(permit, ctx=ctx, authority=WITH_CONSENT, way=permit.way, operation="0" * 32, content_sha256="1" * 64,
                  endpoint=endpoint)
since = output.begin(ctx)                       # K2: the deletion identity before the run
real = os.fsync
def fsync(fd):
    if stat.S_ISDIR(os.fstat(fd).st_mode):          # the proof is linked; its directory is about to be synchronized
        os.kill(os.getpid(), signal.SIGKILL)
    return real(fd)
os.fsync = fsync
protection.record_run(ctx, WITH_CONSENT, "a" * 32, [{"permit": permit, "transmission": "unknown"}], since=since)
print("recorded")
"""


def test_a_process_killed_while_it_records_the_proof_leaves_no_proof(tmp_path):
    """A real second process, killed (SIGKILL) at the critical point: the proof is linked to its name, its
    directory not yet synchronized. No handler and no clean-up runs. What it leaves is no proof for this
    process or any later one."""
    import subprocess
    import sys
    from pathlib import Path as _Path
    done = subprocess.run([sys.executable, "-c", KILLED_WHILE_RECORDING, str(tmp_path), str(_Path(__file__).parent)],
                          capture_output=True, timeout=120)
    assert done.returncode < 0 and b"recorded" not in done.stdout, (done.returncode, done.stderr[-400:])
    ctx = context(tmp_path / "store", "offen")
    left = sorted(p.name for p in (ctx.directory / protection.RUNS).iterdir())
    # K2 (E-1): the texts file stands beside the core
    assert f"{'a' * 32}.json" in left and len(left) == 3 and f"{'a' * 32}.texte.json" in left \
        and any(name.endswith(".unfertig") for name in left), left
    assert json.loads((ctx.directory / protection.RUNS / f"{'a' * 32}.json").read_text())["run"] == "a" * 32   # whole
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.use_run(ctx, "a" * 32, "someone", ledger=_ledger(ctx))


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="permissions of a directory do not bind root; run as an ordinary user")
@pytest.mark.parametrize("confirmed", [False, True])
def test_a_proof_in_a_directory_without_the_permission_to_list_it_is_not_taken(root, confirmed):
    """R1 with real permissions of the file system (the two tests above simulate the error at the call that
    lists): the directory of the proofs may be searched but not read (mode 0300), so the proof can be opened
    by its name and the directory cannot be listed."""
    ctx, runs, path, _ = _a_proof(root)
    if not confirmed:
        os.link(path, runs / f"{'a' * 32}.0123456789abcdef.unfertig")
    os.chmod(runs, 0o300)
    try:
        assert path.read_bytes(), "the file itself can be read"
        with pytest.raises(PermissionError):
            os.listdir(runs)
        with pytest.raises(StoreError):
            protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
        with pytest.raises(StoreError):
            protection.use_run(ctx, "a" * 32, "someone", ledger=_ledger(ctx))
    finally:
        os.chmod(runs, 0o700)
    if confirmed:
        assert protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))["run"] == "a" * 32


# == last condition before the merge (``125160c``): the synchronization after the companion is removed ==

def _failing_directory_sync(monkeypatch, which):
    """The ``which``-th synchronization of a directory fails (1: the proofs' directory, 2: the one above,
    3: the proofs' directory after the unfinished companion is removed); every other one works."""
    import stat
    real, count = os.fsync, []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            count.append(True)
            if len(count) == which:
                raise OSError(5, "Input/output error")
        return real(fd)
    monkeypatch.setattr(os, "fsync", fsync)
    return count


def test_a_run_is_not_recorded_when_the_last_synchronization_fails(root, monkeypatch):
    """The proof is linked and its entry synchronized, the unfinished companion is removed, and the
    synchronization that keeps this removal fails. On ``125160c`` the run was reported as recorded all the
    same, although after a power failure its proof could stand there as unconfirmed. Now the run is not
    recorded: no proof is left for any reader, and its requests are not recorded again."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    request = used_permit(ctx)
    with monkeypatch.context() as patch:
        count = _failing_directory_sync(patch, 3)
        with pytest.raises(StoreError) as caught:
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    assert len(count) >= 3 and "not recorded again" in str(caught.value.detail)
    # here the proof was taken back: the message says that what was written is no proof, and that is so
    assert "what was written is no proof" in str(caught.value.detail)
    assert "may still read as a proof" not in str(caught.value.detail)
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.use_run(ctx, "a" * 32, "someone", ledger=_ledger(ctx))
    assert proofs(root) == [] and not (runs / f"{'a' * 32}.json").exists()
    with pytest.raises(StoreError):                             # its outcome is not certain: the requests stay used
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [request])


@pytest.mark.parametrize("which", [1, 2, 3])
def test_no_failed_synchronization_leaves_a_proof_that_reads_as_one(root, monkeypatch, which):
    """Whichever synchronization fails, the call is refused and nothing reads as a proof afterwards."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    with monkeypatch.context() as patch:
        _failing_directory_sync(patch, which)
        with pytest.raises(StoreError):
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    assert proofs(root) == []


def test_a_recorded_run_has_left_a_confirmed_proof(root):
    """The other direction, checked on the file: when ``record_run`` returns, the proof stands at its name
    as one file with one name, no unfinished companion beside it, with the bytes whose SHA-256 it returned."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    proof = protection.record_run(ctx, WITH_CONSENT, "a" * 32, [used_permit(ctx)])
    path = runs / f"{'a' * 32}.json"
    assert sorted(p.name for p in runs.iterdir()) == [path.name, f"{'a' * 32}.texte.json"] and os.stat(path).st_nlink == 1
    assert hashlib.sha256(path.read_bytes()).hexdigest() == proof["proof_sha256"]
    assert protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))["proof_sha256"] == proof["proof_sha256"]


def test_a_run_is_not_recorded_when_its_proof_does_not_read_as_confirmed_afterwards(root, monkeypatch):
    """Every synchronization worked, but what stands at the name does not read as the confirmed proof (here:
    something gave the file a second name meanwhile). ``record_run`` looks before it reports success."""
    import stat
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    real, count = os.fsync, []

    def fsync(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            count.append(True)
            if len(count) == 3:                                 # after the last synchronization has begun
                os.link(runs / f"{'a' * 32}.json", runs / "zweiter-name")
        return real(fd)
    request = used_permit(ctx)
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fsync)
        with pytest.raises(StoreError):
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    with pytest.raises(StoreError):
        protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.record_run(ctx, WITH_CONSENT, "b" * 32, [request])


# == the triple failure (independent review of ``03957db``): what is left, and what still holds ==========

def test_when_the_last_synchronization_the_withdrawal_and_the_new_companion_all_fail(root, monkeypatch):
    """The last synchronization fails; the proof cannot be taken back; it cannot be given a second name
    either. Nothing more can be done to the file then. **What this test establishes, and what it does not:**
    ``record_run`` refuses, so no command stores a result of this run, and the requests of the run are not
    recorded again. But the file is left at the name of the proof with one name and no companion, and it
    **does read as a proof** for a reader that knows its id. That is the remaining risk, stated in Anhang D;
    it is not prevented. What it reads is true (the bytes this call wrote, with the entry synchronized
    before), and it can still be used for one stored run only."""
    original(root, "offen", TEXT)
    ctx = context(root, "offen")
    runs = ctx.directory / protection.RUNS
    path = runs / f"{'a' * 32}.json"
    request = used_permit(ctx)
    real_unlink, real_link = os.unlink, os.link
    confirmed = []

    def unlink(target, *more, **options):
        if str(target) == str(path):
            raise PermissionError(1, "Operation not permitted")       # the proof cannot be taken back
        if str(target).endswith(".unfertig"):
            confirmed.append(True)                                     # the companion is gone: from here on
        return real_unlink(target, *more, **options)

    def link(source, target, **options):
        if confirmed:
            raise OSError(31, "Too many links")                        # ... and gets no second name again
        return real_link(source, target, **options)
    with monkeypatch.context() as patch:
        count = _failing_directory_sync(patch, 3)
        patch.setattr(os, "unlink", unlink)
        patch.setattr(os, "link", link)
        with pytest.raises(StoreError) as caught:
            protection.record_run(ctx, WITH_CONSENT, "a" * 32, [request])
    said = str(caught.value.detail)
    assert len(count) >= 3 and "the run is not recorded" in said
    # the refusal says what is the case: the run is refused, and a file is left that may still read as a proof.
    # It does not claim that nothing readable is left (as the message did until the final review).
    assert "may still read as a proof" in said and "although this run was refused" in said
    assert "what was written is no proof" not in said and "not recorded again" in said
    # what holds: the run is refused, and its requests are not recorded for another run or once more
    for run in ("b" * 32, "a" * 32):
        with pytest.raises(StoreError):
            protection.record_run(ctx, WITH_CONSENT, run, [request])
    # what is left: one file, one name, no companion
    assert sorted(p.name for p in runs.iterdir()) == [path.name, f"{'a' * 32}.texte.json"] and os.stat(path).st_nlink == 1
    # the remaining risk: it reads as a proof (true content), although the run was refused
    left = protection.read_run(ctx, "a" * 32, ledger=_ledger(ctx))
    assert left["run"] == "a" * 32 and left["proof_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert left["requests"][0]["request_sha256"] == "1" * 64
    # and it is still used at most once
    protection.use_run(ctx, "a" * 32, "someone", ledger=_ledger(ctx))
    with pytest.raises(StoreError):
        protection.use_run(ctx, "a" * 32, "someone else", ledger=_ledger(ctx))

"""K2, work package 3 (#192 sections 6.1 to 6.10 with supplement A; ADR-079 amendment E-1, ADR-080 amendment E-2):
the proofs of model runs and deletions.

- 6.1, E-1 point 1: the core has a fixed schema; free text stands in it only as a commitment, the text and its
  random value in ``<run>.texte.json``. A core with free text or an unknown field is refused by ``record_run`` and
  by ``read_run``.
- L23 with A1, A3, A4: three deletions after one another form one chain of erasure orders; after each the proof is
  valid with the ledger, and refused without it; an interruption between order and file, a lost intermediate file,
  a damaged file; a v1 proof is erased in place (same inode, every name) and is no proof for good.
- L21 for files: a field without its text and without an order, a changed text, the texts of another run are
  never a proof.
- L30 with A5: ``read_run`` and ``use_run`` only while the calling thread holds the deletion lock of this store;
  every call in the package is in a caller that holds it.
- L31 and A2: the failed run during which an original was deleted is stored with values of the code only.
- L27: ``propose`` holds the shared lock from its first read to its commit and never takes it a second time."""

import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
import uuid

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original, pending, purge_pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output, protection
from open_intelligence.data import scope as scopes
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry, deletion_lock
from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.store import DISCARDED_RUN, KnowledgeStore


def _ledger(ctx):
    """The erasure ledger of the store of ``ctx``: ``read_run`` and ``use_run`` require it (review of 90a5263)."""
    return KnowledgeStore(ctx, AUTH).ledger()


OPS = {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}
ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, OPS)
WORDS = ["Der Verband fordert einen Kostendeckel von zwölf Promille",
         "Die Kammer verlangt eine Übergangsfrist von drei Jahren",
         "Der Ausschuss empfiehlt eine jährliche Überprüfung der Grenze"]
LOCAL_URL = "http://127.0.0.1:11434/v1"
PASSED = tuple((name, "passed", "as a guard reports it") for name in protection.LOCAL_CHECKS)


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    WorkspaceRegistry(root).register_local_runtime(
        cli_common.context(str(root), "alpha").scope.split(":", 1)[1], base_url=LOCAL_URL, runtime="ollama",
        model="m", actor=ACTOR)
    return cli_common.context(str(root), "alpha")


def stored(ctx, text, name):
    return import_original(ctx, AUTH, content=f"Stellungnahme. {text}. Ende.".encode(), name=name,
                           public_url=f"https://www.bundestag.de/{name}").retrieval


def quoted(ctx, words):
    """Originals whose sentences the knowledge layer quotes (so a deletion knows them as their wording)."""
    knowledge = KnowledgeStore(ctx, AUTH)
    made = []
    for number, text in enumerate(words):
        retrieval = stored(ctx, text, f"quelle-{number}.txt")
        knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=text, actor=ACTOR)
        made.append(retrieval)
    return made


def record(ctx, sha256, *, purpose, authority=AUTH, run=None):
    """A recorded run over ``sha256`` (a local request, as the guard decides and records it)."""
    since = output.begin(ctx)
    endpoint = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",))
    body, operation = hashlib.sha256(uuid.uuid4().bytes).hexdigest(), uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, authority, protection.originals_subject([sha256]), endpoint, body,
                                             operation=operation, purpose=purpose, checks=PASSED, env={})
    protection.redeem(permit, ctx=ctx, authority=authority, way=permit.way, operation=operation,
                      content_sha256=body, endpoint=endpoint)
    return protection.record_run(ctx, authority, run or uuid.uuid4().hex, [{
        "permit": permit, "transmission": protection.ANSWERED, "response_sha256": hashlib.sha256(b"r").hexdigest(),
        "answer_sha256": hashlib.sha256(b"a").hexdigest()}], since=since)


def read(ctx, run, ledger="store"):
    with deletion_lock(ctx.root, exclusive=False):
        return protection.read_run(ctx, run, ledger=KnowledgeStore(ctx, AUTH).ledger() if ledger == "store"
                                   else ledger)


def refused(call) -> str:
    with pytest.raises(StoreError) as caught:
        call()
    return str(caught.value.detail)


def runs_of(ctx) -> Path:
    return ctx.directory / protection.RUNS


def holding(folder: Path, needle: str) -> list[str]:
    return sorted(p.name for p in folder.rglob("*") if p.is_file() and needle.encode() in p.read_bytes())


# -- 6.1: the core and its texts -----------------------------------------------------------------------------

def test_the_core_holds_no_free_text_and_every_commitment_opens_from_its_texts(ctx):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    proof = record(ctx, kept.sha256, purpose=f"Zweck: {WORDS[0]}")
    core = (runs_of(ctx) / f"{proof['run']}.json").read_text()
    assert WORDS[0] not in core and "Zweck" not in core and ACTOR not in core
    assert protection.core_problem(json.loads(core)) is None
    texts = json.loads((runs_of(ctx) / f"{proof['run']}.texte.json").read_text())
    assert texts["fields"]["requests/0/purpose"]["text"] == f"Zweck: {WORDS[0]}"
    assert len(texts["fields"]["requests/0/purpose"]["zufall"]) == 64
    got = read(ctx, proof["run"])
    assert got["requests"][0]["purpose"] == f"Zweck: {WORDS[0]}" and got["actor"] == ACTOR and got["erased"] == []
    assert got["proof_sha256"] == hashlib.sha256(core.encode()).hexdigest()


@pytest.mark.parametrize("change", ["free text in a field", "an unknown field", "a commitment of another field",
                                    "a digest of the wrong length", "a value outside its set"])
def test_a_core_with_free_text_or_an_unknown_field_is_no_proof(ctx, change):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    proof = record(ctx, kept.sha256, purpose="Analyse")
    path = runs_of(ctx) / f"{proof['run']}.json"
    core = json.loads(path.read_text())
    if change == "free text in a field":
        core["requests"][0]["purpose"] = "ein freier Text"
    elif change == "an unknown field":
        core["notiz"] = "x"
    elif change == "a commitment of another field":
        core["requests"][0]["purpose"] = {**core["actor"]}
    elif change == "a digest of the wrong length":
        core["requests"][0]["request_sha256"] = "ab"
    else:
        core["requests"][0]["transmission"] = "irgendwie"
    assert protection.core_problem(core) is not None
    path.write_text(json.dumps(core, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    assert "another workspace or another run, or is no proof" in refused(lambda: read(ctx, proof["run"]))


@pytest.mark.parametrize("change", ["another text", "a text without its random value and without an order",
                                    "the texts of another run", "no texts"])
def test_l21_texts_that_do_not_match_or_were_removed_without_an_order_are_no_proof(ctx, change):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    proof, other = record(ctx, kept.sha256, purpose="Analyse"), record(ctx, kept.sha256, purpose="Zweite")
    path = runs_of(ctx) / f"{proof['run']}.texte.json"
    texts = json.loads(path.read_text())
    if change == "another text":
        texts["fields"]["requests/0/purpose"]["text"] = "Analyse, geändert"
    elif change == "a text without its random value and without an order":
        texts["fields"]["requests/0/purpose"] = {"text": "[gelöscht]", "zufall": None}
    elif change == "the texts of another run":
        texts = json.loads((runs_of(ctx) / f"{other['run']}.texte.json").read_text())
    if change == "no texts":
        path.unlink()
    else:
        path.write_text(json.dumps(texts, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    assert "no proof of this model run" in refused(lambda: read(ctx, proof["run"]))


# -- L23 with A1: three deletions, one chain ---------------------------------------------------------------

def test_l23_three_deletions_form_one_chain_and_the_proof_stays_valid_after_each(ctx):
    first, second, third = quoted(ctx, WORDS)
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    operator = cli_common.operator_authority(f"Jutta, die sagt: {WORDS[1]}", OPS)
    proof = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]} und {WORDS[2]}", authority=operator)
    run = proof["run"]
    assert read(ctx, run)["erased"] == []
    erased_fields = []
    for number, retrieval in enumerate((first, second, third)):
        assert delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR).complete
        assert holding(runs_of(ctx), WORDS[number]) == [], f"deletion {number + 1} left its wording in a proof"
        got = read(ctx, run)
        erased_fields = got["erased"]
        assert got["proof_sha256"] == proof["proof_sha256"], "the core never changes"
        assert KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []
        # without the ledger a field without its text is no proof
        assert "no proof" in refused(lambda: read(ctx, run, ledger=None))
    assert erased_fields == ["actor", "requests/0/purpose"]
    chain = KnowledgeStore(ctx, AUTH).ledger().chain(run)
    # the first deletion erased the purpose (which held the third's wording too); the second the operator's name;
    # the third found nothing left: its wording had gone with the whole field (no third order)
    assert [sorted(o["fields"]) for o in chain] == [["requests/0/purpose"], ["actor"]]
    assert chain[1]["predecessor"] == chain[0]["uid"] and chain[1]["old_sha256"] == chain[0]["new_sha256"]
    # the commitment of an erased field cannot be opened any more
    texts = json.loads((runs_of(ctx) / f"{run}.texte.json").read_text())
    assert texts["fields"]["requests/0/purpose"] == {"text": "[gelöscht]", "zufall": None}


def test_l23_a_missing_order_in_the_middle_of_the_chain_or_a_changed_file_is_no_proof(ctx):
    first, second, _ = quoted(ctx, WORDS)
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    operator = cli_common.operator_authority(f"Jutta, die sagt: {WORDS[1]}", OPS)
    run = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}", authority=operator)["run"]
    for retrieval in (first, second):
        assert delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR).complete
    ledger = KnowledgeStore(ctx, AUTH).ledger()
    chain = ledger.chain(run)

    class Gap(protection.ErasureLedger):
        def chain(self, run_):
            return chain[1:]

        def has_orders(self, run_):
            return True

        def planned(self, run_):
            return False

        def covers(self, ctx_):          # the store's own ledger, but with a gap: the chain check refuses it
            return True
    assert "no proof" in refused(lambda: read(ctx, run, ledger=Gap()))
    path = runs_of(ctx) / f"{run}.texte.json"
    path.write_text(path.read_text().replace("[gelöscht]", "[gelöscht] "))
    assert "no proof" in refused(lambda: read(ctx, run))
    assert any("changed after its erasure" in p for p in KnowledgeStore(ctx, AUTH).verify_store()["problems"])


# -- L23 with A3 and A4: interruptions, a lost intermediate file, a damaged file ---------------------------------

@pytest.mark.parametrize("state", ["after the order, before the file", "intermediate file lost after the commit",
                                   "the file changed after the order"])
def test_l23_an_interrupted_erasure_of_a_v2_proof_is_refused_meanwhile_and_finished_or_reported(ctx, monkeypatch,
                                                                                               state):
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    real = erasure.complete_run_proofs
    monkeypatch.setattr(erasure, "complete_run_proofs", lambda *a, **k: [])       # the process stops after step 2
    delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR)
    monkeypatch.setattr(erasure, "complete_run_proofs", real)
    path = runs_of(ctx) / f"{run}.texte.json"
    [intermediate] = [p for p in runs_of(ctx).iterdir() if p.name.endswith(".neu")]
    assert WORDS[0] in path.read_text()                                         # the file is not changed yet
    assert "no proof" in refused(lambda: read(ctx, run)), "a proof under erasure was read"
    if state == "intermediate file lost after the commit":
        intermediate.unlink()
    elif state == "the file changed after the order":
        path.write_text(path.read_text().replace("Prüfe", "Prüfte"))
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert [r.complete for r in results] == [True] and pending(ctx.root) == []
    assert holding(runs_of(ctx), WORDS[0]) == []
    if state == "the file changed after the order":
        assert not path.exists() and any("damaged" in p for s in results[0].scopes for p in s.run_proofs)
        assert "no proof" in refused(lambda: read(ctx, run))
    else:
        assert read(ctx, run)["erased"] == ["requests/0/purpose"]
    assert not any(p.name.endswith(".neu") for p in runs_of(ctx).iterdir())


def test_a3_the_erased_texts_are_derived_the_same_twice(ctx):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    texts = (runs_of(ctx) / f"{run}.texte.json").read_bytes()
    assert erasure.erased_texts(texts, ["requests/0/purpose"]) == erasure.erased_texts(texts, ["requests/0/purpose"])
    assert erasure.erased_v1(b'{"a": "b"}', "x") == erasure.erased_v1(b'{"a": "b"}', "x")


# -- v1 proofs (6.5, A4) -------------------------------------------------------------------------------------

def v1_proof(ctx, sha256, purpose, run=None) -> str:
    run = run or uuid.uuid4().hex
    digest = hashlib.sha256(b"x").hexdigest()
    proof = {"format": protection.RUN_FORMAT_V1, "run": run, "scope": ctx.scope, "actor": ACTOR,
             "originals": [sha256], "external": False, "synthetic": False, "endpoint_classes": ["local"],
             "unknown_transmissions": 0, "local_verification": ["verified"], "note": "v1",
             "requests": [{"scope": ctx.scope, "transmission": "answered", "response_sha256": digest,
                           "request_sha256": digest, "purpose": purpose, "operation": "op"}]}
    runs_of(ctx).mkdir(parents=True, exist_ok=True)
    (runs_of(ctx) / f"{run}.json").write_text(json.dumps(proof, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return run


@pytest.mark.parametrize("state", ["straight", "core emptied after the order", "intermediate file lost",
                                   "orphan intermediate without order", "with a second name"])
def test_l23_a_v1_proof_is_erased_in_place_and_is_no_proof_for_good(ctx, monkeypatch, state):
    first, second, _ = quoted(ctx, WORDS)
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = v1_proof(ctx, kept.sha256, f"Prüfe {WORDS[0]} und {WORDS[1]}")
    core = runs_of(ctx) / f"{run}.json"
    if state == "with a second name":
        os.link(core, core.with_name(f"{run}.0123456789abcdef.unfertig"))
    else:
        assert read(ctx, run)["requests"][0]["purpose"].startswith("Prüfe")     # a v1 proof reads as before
    if state == "orphan intermediate without order":
        (runs_of(ctx) / f"{run}{protection.V1_ERASED}{uuid.uuid4()}").write_text("erfunden")
    before = os.stat(core)
    if state in ("core emptied after the order", "intermediate file lost"):
        real = erasure.complete_run_proofs
        monkeypatch.setattr(erasure, "complete_run_proofs", lambda *a, **k: [])
        delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR)
        monkeypatch.setattr(erasure, "complete_run_proofs", real)
        assert "no proof" in refused(lambda: read(ctx, run))                    # refused in every state
        if state == "core emptied after the order":
            with open(core, "r+b") as handle:                                   # cut after ftruncate, before write
                handle.truncate(0)
        else:
            [intermediate] = [p for p in runs_of(ctx).iterdir() if protection.V1_ERASED in p.name]
            intermediate.unlink()
        assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    else:
        assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    after = os.stat(core)
    assert (after.st_dev, after.st_ino, after.st_nlink) == (before.st_dev, before.st_ino, before.st_nlink)
    assert WORDS[0] not in core.read_text() and json.loads(core.read_text())["format"] == \
        protection.RUN_FORMAT_V1_ERASED
    assert not any(protection.V1_ERASED in p.name for p in runs_of(ctx).iterdir())
    assert "no proof" in refused(lambda: read(ctx, run))
    # a second deletion erases the erased core again on top of the first order (A1), and it stays no proof
    assert delete_original(ctx, AUTH, second.retrieval_id, actor=ACTOR).complete
    assert "no proof" in refused(lambda: read(ctx, run)) and KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []


def test_a_proof_of_a_run_over_the_deleted_original_is_erased_whole_and_is_no_proof(ctx):
    first, = quoted(ctx, WORDS[:1])
    run = record(ctx, first.sha256, purpose="Analyse des Satzes, ohne ihn zu wiederholen")["run"]
    v1 = v1_proof(ctx, first.sha256, "Analyse v1")
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    texts = json.loads((runs_of(ctx) / f"{run}.texte.json").read_text())
    assert all(entry == {"text": "[gelöscht]", "zufall": None} for entry in texts["fields"].values())
    for name in (run, v1):
        assert "no proof" in refused(lambda: read(ctx, name))


# -- L30 with A5: read_run and use_run only under the lock this thread holds ------------------------------------

def test_l30_read_run_and_use_run_only_under_the_lock_of_this_store_held_by_this_thread(ctx, tmp_path):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose="Analyse")["run"]
    for call in (lambda: protection.read_run(ctx, run, ledger=_ledger(ctx)), lambda: protection.use_run(ctx, run, ACTOR, ledger=_ledger(ctx))):
        assert "program error" in refused(call)
    other = tmp_path / "anderer"
    WorkspaceRegistry(other).create("beta", actor=ACTOR, purpose="K2", protection="standard")
    with deletion_lock(other, exclusive=True):
        assert "program error" in refused(lambda: protection.read_run(ctx, run, ledger=_ledger(ctx)))
    answers = []
    with deletion_lock(ctx.root, exclusive=False):
        def elsewhere():
            try:
                protection.read_run(ctx, run, ledger=_ledger(ctx))
                answers.append("read")
            except StoreError as error:
                answers.append(error.detail)
        thread = threading.Thread(target=elsewhere)
        thread.start()
        thread.join()
        assert protection.read_run(ctx, run, ledger=_ledger(ctx))["run"] == run                    # this thread: read
    assert "program error" in answers[0]
    assert not (runs_of(ctx) / f"{run}.verwendet").exists()


def test_l30_every_call_of_read_run_and_use_run_in_the_package_is_in_a_caller_that_holds_the_lock():
    package = Path(__file__).resolve().parents[1] / "src" / "open_intelligence"
    found = set()
    for path in package.rglob("*.py"):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\b(read_run|use_run)\(", line) and not line.lstrip().startswith("def "):
                found.add((str(path.relative_to(package)), line.strip().split("(")[0].split()[-1]))
    # record_run checks what it wrote under its own shared lock; use_run reads under the lock its caller holds;
    # propose holds the lock from its first read to its commit (and passes it to use_run)
    assert found == {("data/protection.py", "read_run"), ("knowledge/store.py", "protection.read_run"),
                     ("knowledge/store.py", "protection.use_run")}, found
    store = (package / "knowledge" / "store.py").read_text(encoding="utf-8")
    body = store[store.index("    def propose("):store.index("    def ledger(")]
    assert body.index("with self._shared_lock():") < body.index("self._external_permitted(") \
        < body.index("protection.use_run(")


# -- L31 and A2: the failed run --------------------------------------------------------------------------------

def test_l31_a_failed_run_during_which_an_original_was_deleted_keeps_nothing_of_the_caller(ctx):
    first, = quoted(ctx, WORDS[:1])
    knowledge = KnowledgeStore(ctx, AUTH)
    since = output.begin(ctx)                      # the run began here
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    run = {"provider": f"Anbieter {WORDS[0]}", "model": f"Modell {WORDS[0]}", "model_version": WORDS[0],
           "configuration": {"hinweis": WORDS[0]}, "inputs": [WORDS[0]], "prompt_sha256": WORDS[0],
           "external": False, "outcome": "failed", "detail": f"Fehler: {WORDS[0]}"}
    result = knowledge.propose(run, [], actor=f"Jutta {WORDS[0]}", since=since)
    assert result["outcome"] == "failed"
    with sqlite3.connect(knowledge.path) as db:
        db.row_factory = sqlite3.Row
        row = dict(db.execute("SELECT * FROM model_runs WHERE id = ?", (result["run"],)).fetchone())
    expected = {**DISCARDED_RUN, "configuration": "{}", "inputs": "[]", "external": 0}
    for column in ("provider", "model", "model_version", "configuration", "inputs", "prompt_sha256", "outcome",
                   "detail", "actor", "external"):
        assert row[column] == expected[column], column
    assert WORDS[0].encode() not in knowledge.path.read_bytes()


def test_l31_a_failed_run_without_a_deletion_is_stored_as_before_and_erased_by_a_later_deletion(ctx):
    first, = quoted(ctx, WORDS[:1])
    knowledge = KnowledgeStore(ctx, AUTH)
    run = {"provider": "lokal", "model": "m", "external": False, "outcome": "failed",
           "configuration": {"hinweis": WORDS[0]}, "inputs": [WORDS[0]], "detail": f"Fehler: {WORDS[0]}"}
    result = knowledge.propose(run, [], actor=f"Jutta {WORDS[0]}", since=output.begin(ctx))
    assert knowledge.model_run(result["run"])["detail"] == f"Fehler: {WORDS[0]}"
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    assert WORDS[0].encode() not in knowledge.path.read_bytes()


# -- L27: propose holds the lock from its first read to its commit, once ------------------------------------

def test_l27_propose_reads_and_uses_the_proof_under_one_shared_lock(ctx, monkeypatch):
    from model_runs import proven
    kept = stored(ctx, "Der Bericht nennt eine Frist von zwei Jahren für alle", "bericht.txt")
    knowledge = KnowledgeStore(ctx, AUTH)
    proposals = [{"text": "Eine Frist wird genannt.", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": kept.sha256, "quote": "eine Frist von zwei Jahren"}]}]
    run = proven(ctx, AUTH, {"provider": "lokal", "model": "m", "external": False, "inputs": [kept.sha256]},
                 [kept.sha256], proposals=proposals)
    taken, seen = [], []
    real_lock = scopes.deletion_lock

    def counting(root, *, exclusive):
        taken.append((threading.get_ident(), exclusive))
        return real_lock(root, exclusive=exclusive)
    real_read, real_use = protection.read_run, protection.use_run

    def reading(ctx_, run_, **options):
        seen.append(("read", scopes.holds_deletion_lock(ctx_.root)))
        return real_read(ctx_, run_, **options)

    def using(ctx_, run_, by, **options):
        seen.append(("use", scopes.holds_deletion_lock(ctx_.root)))
        return real_use(ctx_, run_, by, **options)
    monkeypatch.setattr(scopes, "deletion_lock", counting)
    import open_intelligence.knowledge.store as store_module
    monkeypatch.setattr(store_module, "deletion_lock", counting)
    monkeypatch.setattr(protection, "read_run", reading)
    monkeypatch.setattr(protection, "use_run", using)
    result = knowledge.propose(run, proposals, actor=ACTOR, since=output.begin(ctx))
    assert result["outcome"] == "ok", knowledge.model_run(result["run"])
    assert [kind for kind, _ in seen].count("use") == 1 and all(held for _, held in seen), seen
    assert len([t for t in taken if t[0] == threading.get_ident()]) == 1, taken     # taken once, never again


def test_l27_a_deletion_waits_for_a_running_propose_and_finds_its_result(ctx, monkeypatch):
    from model_runs import proven
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Der Bericht nennt eine Frist von zwei Jahren für alle", "bericht.txt")
    knowledge = KnowledgeStore(ctx, AUTH)
    proposals = [{"text": f"Die Quelle sagt: {WORDS[0]}", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": kept.sha256, "quote": "eine Frist von zwei Jahren"}]}]
    run = proven(ctx, AUTH, {"provider": "lokal", "model": "m", "external": False, "inputs": [kept.sha256]},
                 [kept.sha256], proposals=proposals)
    inside, release, done = threading.Event(), threading.Event(), {}
    real_use = protection.use_run

    def using(*args, **options):
        inside.set()
        release.wait(10)
        return real_use(*args, **options)
    monkeypatch.setattr(protection, "use_run", using)
    worker = threading.Thread(target=lambda: done.setdefault("propose", knowledge.propose(
        run, proposals, actor=ACTOR, since=output.begin(ctx))))
    worker.start()
    assert inside.wait(10)
    deleting = threading.Thread(target=lambda: done.setdefault("delete", delete_original(
        ctx, AUTH, first.retrieval_id, actor=ACTOR)))
    deleting.start()
    deleting.join(0.5)
    assert deleting.is_alive(), "the deletion did not wait for the running propose"
    release.set()
    worker.join(10)
    deleting.join(10)
    assert done["propose"]["outcome"] == "ok" and done["delete"].complete
    assert WORDS[0].encode() not in knowledge.path.read_bytes(), "what propose stored was not erased"


def test_e1_a_run_during_which_another_original_was_deleted_gets_no_proof(ctx):
    """E-1 point 4: not only the run's own originals: any deletion since the run's first read refuses its proof
    (conservative, as for outputs, E-3); the permits go back, nothing is written."""
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    since = output.begin(ctx)
    endpoint = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",))
    body, operation = hashlib.sha256(b"k").hexdigest(), uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, AUTH, protection.originals_subject([kept.sha256]), endpoint, body,
                                             operation=operation, purpose="Analyse", checks=PASSED, env={})
    protection.redeem(permit, ctx=ctx, authority=AUTH, way=permit.way, operation=operation, content_sha256=body,
                      endpoint=endpoint)
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    request = {"permit": permit, "transmission": protection.ANSWERED,
               "response_sha256": hashlib.sha256(b"r").hexdigest(), "answer_sha256": None}
    assert "was deleted while this run was made" in refused(
        lambda: protection.record_run(ctx, AUTH, uuid.uuid4().hex, [request], since=since))
    assert not runs_of(ctx).exists() or list(runs_of(ctx).iterdir()) == []
    # the permit went back: with an identity read now, the run can be recorded
    assert protection.record_run(ctx, AUTH, uuid.uuid4().hex, [request], since=output.begin(ctx))["run"]


# -- P3-R2: operation and permit in the format the system makes ------------------------------------------------

@pytest.mark.parametrize("operation", ["op", "Prüfe den Satz des Verbands", "0" * 31, "0" * 33, "A" * 32, "g" * 32])
def test_p3_r2_a_model_request_is_decided_only_for_an_operation_id_the_guard_makes(ctx, operation):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    endpoint = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",))
    assert "random id of 32 hexadecimal" in refused(lambda: protection.decide_model_request(
        ctx, AUTH, protection.originals_subject([kept.sha256]), endpoint, "1" * 64, operation=operation,
        checks=PASSED, env={}))


@pytest.mark.parametrize("field, value", [("operation", "op"), ("operation", "0" * 31), ("permit", "ab" * 8),
                                          ("permit", "AB" * 16), ("permit", "0" * 64)])
def test_p3_r2_a_core_with_another_operation_or_permit_format_is_no_proof(ctx, field, value):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    proof = record(ctx, kept.sha256, purpose="Analyse")
    path = runs_of(ctx) / f"{proof['run']}.json"
    core = json.loads(path.read_text())
    assert protection.core_problem(core) is None
    core["requests"][0][field] = value
    assert f"{field} is not a value of its type" in protection.core_problem(core)
    path.write_text(json.dumps(core, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    assert "no proof" in refused(lambda: read(ctx, proof["run"]))


# -- P3-R3: no model result made before a deletion is stored after it ------------------------------------------

def test_p3_r3_propose_requires_the_identity_taken_before_the_run(ctx):
    import inspect
    parameter = inspect.signature(KnowledgeStore.propose).parameters["since"]
    assert parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.KEYWORD_ONLY
    with pytest.raises(TypeError):
        KnowledgeStore(ctx, AUTH).propose({"provider": "x", "model": "m", "external": False}, [], actor=ACTOR)


@pytest.mark.parametrize("outcome", ["ok", "failed"])
@pytest.mark.parametrize("since", ["read before the run", "read again after the deletion", "not an identity"])
def test_p3_r3_a_result_made_before_a_deletion_is_never_stored_after_it(ctx, outcome, since):
    """A model run recorded before a deletion (of another original), its result handed to ``propose`` after it:
    with the identity of the run, with a fresh one (the proof names the run's identifier), or with none that is an
    identity, the result is not stored and only the record of constants is kept, on the success path and on the
    failure path."""
    from model_runs import proven
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Der Bericht nennt eine Frist von zwei Jahren für alle", "bericht.txt")
    knowledge = KnowledgeStore(ctx, AUTH)
    proposals = [{"text": f"Die Quelle sagt: {WORDS[0]}", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": kept.sha256, "quote": "eine Frist von zwei Jahren"}]}]
    taken = output.begin(ctx)
    run = proven(ctx, AUTH, {"provider": f"Anbieter {WORDS[0]}", "model": "m", "external": False,
                             "inputs": [kept.sha256], "outcome": outcome, "detail": f"Fehler: {WORDS[0]}"},
                 [kept.sha256], proposals=proposals)
    claims_before = len(knowledge.claims())
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    given = {"read before the run": taken, "read again after the deletion": output.begin(ctx),
             "not an identity": ("x",)}[since]
    result = knowledge.propose(run, proposals, actor=f"Jutta {WORDS[0]}", since=given)
    assert result["outcome"] == "failed" and len(knowledge.claims()) == claims_before
    stored_run = knowledge.model_run(result["run"])
    for column in ("provider", "model", "detail", "actor"):
        assert stored_run[column] == DISCARDED_RUN[column], column
    assert WORDS[0].encode() not in knowledge.path.read_bytes()
    with deletion_lock(ctx.root, exclusive=False):         # the proof was not used up by the refused result
        protection.read_run(ctx, run["proof"], ledger=knowledge.ledger())
    assert not (runs_of(ctx) / f"{run['proof']}.verwendet").exists()


def test_p3_r3_a_result_without_a_deletion_since_its_run_is_stored(ctx):
    from model_runs import proven
    kept = stored(ctx, "Der Bericht nennt eine Frist von zwei Jahren für alle", "bericht.txt")
    knowledge = KnowledgeStore(ctx, AUTH)
    proposals = [{"text": "Eine Frist wird genannt.", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": kept.sha256, "quote": "eine Frist von zwei Jahren"}]}]
    taken = output.begin(ctx)
    run = proven(ctx, AUTH, {"provider": "lokal", "model": "m", "external": False, "inputs": [kept.sha256]},
                 [kept.sha256], proposals=proposals)
    assert knowledge.propose(run, proposals, actor=ACTOR, since=taken)["outcome"] == "ok"


# -- D3, review of d9dd896: the complete chain of proofs ------------------------------------------------------

def test_d3_texts_put_back_after_an_erasure_never_make_a_proof_again(ctx):
    """Earlier texts (with their random values) put back beside the core: for a run erased through orders, only the
    texts the last order names count; for a run over the deleted original, no texts count while it is deleted.
    Both refused before the fix of the review of d9dd896 read as valid proofs with the deleted wording."""
    first, second = quoted(ctx, WORDS[:2])
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    by_order = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    over_it = record(ctx, second.sha256, purpose="Analyse")["run"]
    saved = {r: (runs_of(ctx) / f"{r}.texte.json").read_bytes() for r in (by_order, over_it)}
    for retrieval in (first, second):
        assert delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR).complete
    assert read(ctx, by_order)["erased"] == ["requests/0/purpose"]
    for run in (by_order, over_it):
        (runs_of(ctx) / f"{run}.texte.json").write_bytes(saved[run])
        assert "no proof" in refused(lambda run=run: read(ctx, run))
    v1 = v1_proof(ctx, second.sha256, "Analyse v1")                 # a v1 core over the deleted original, put back
    assert "no proof" in refused(lambda: read(ctx, v1))


def test_d3_a_run_over_the_deleted_original_with_fields_erased_before_is_erased_whole_and_no_proof(ctx):
    first, second, target = quoted(ctx, WORDS)
    operator = cli_common.operator_authority(f"Jutta, die sagt: {WORDS[1]}", OPS)
    run = record(ctx, target.sha256, purpose=f"Prüfe {WORDS[0]}", authority=operator)["run"]
    for retrieval in (first, second):                                  # two fields erased through two orders
        assert delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR).complete
    assert read(ctx, run)["erased"] == ["actor", "requests/0/purpose"]
    assert delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR).complete    # the run's own original
    texts = json.loads((runs_of(ctx) / f"{run}.texte.json").read_text())
    assert all(entry == {"text": "[gelöscht]", "zufall": None} for entry in texts["fields"].values())
    assert "no proof" in refused(lambda: read(ctx, run))
    assert KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []
    assert holding(runs_of(ctx), WORDS[2]) == [] and all(holding(runs_of(ctx), w) == [] for w in WORDS)


@pytest.mark.parametrize("texts", ["missing", "not JSON", "another format"])
def test_d3_a_proof_whose_texts_are_missing_or_destroyed_is_no_proof(ctx, texts):
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose="Analyse")["run"]
    path = runs_of(ctx) / f"{run}.texte.json"
    if texts == "missing":
        path.unlink()
    elif texts == "not JSON":
        path.write_bytes(b"\x00zerst\xc3\xb6rt")
    else:
        path.write_text(json.dumps({"format": "x", "run": run, "fields": {}}))
    assert "no proof" in refused(lambda: read(ctx, run))


@pytest.mark.parametrize("stop", ["after the new texts were written", "after they replaced the texts",
                                  "after the directory was synchronised"])
def test_d3_every_stop_while_a_proof_over_the_deleted_original_is_erased_whole(ctx, monkeypatch, stop):
    """The whole erasure (``clean_run_proofs``) stopped at each of its steps: in every state the proof is refused
    (its original is deleted), and the next run finishes it."""
    from open_intelligence.knowledge import erasure
    target, = quoted(ctx, WORDS[:1])
    run = record(ctx, target.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    real_write, real_replace, real_sync = erasure._write_new, erasure.os.replace, erasure._sync
    calls = []

    def stopping(kind, real):
        def call(*args, **kwargs):
            result = real(*args, **kwargs)
            ours = kind != "after they replaced the texts" or str(args[1]).endswith(protection.TEXTS)
            if kind == stop and not calls and ours:
                calls.append(kind)
                raise KeyboardInterrupt
            return result
        return call
    monkeypatch.setattr(erasure, "_write_new", stopping("after the new texts were written", real_write))
    monkeypatch.setattr(erasure.os, "replace", stopping("after they replaced the texts", real_replace))
    monkeypatch.setattr(erasure, "_sync", stopping("after the directory was synchronised", real_sync))
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert calls == [stop]
    assert "no proof" in refused(lambda: read(ctx, run))
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    assert "no proof" in refused(lambda: read(ctx, run))
    assert all(holding(runs_of(ctx), w) == [] for w in WORDS[:1])
    assert not any(p.name.endswith(".neu") for p in runs_of(ctx).iterdir())


# -- review of 90a5263: the reader without a ledger, and a new import of a deleted original -----------------------

def test_r1_read_run_and_use_run_take_no_proof_without_the_ledger_of_their_own_store(ctx):
    """A proof erased through an order, its earlier texts put back: only the ledger of its own store says that these
    are not the texts its last erasure left. So ``read_run`` and ``use_run`` require that ledger: without it (left
    out, ``None``, or the ledger of another workspace) there is no proof, and nothing is marked as used."""
    first, = quoted(ctx, WORDS[:1])
    kept = stored(ctx, "Ein anderer Satz ohne Bedeutung für die Löschung", "anderes.txt")
    run = record(ctx, kept.sha256, purpose=f"Prüfe {WORDS[0]}")["run"]
    texts = runs_of(ctx) / f"{run}.texte.json"
    saved = texts.read_bytes()
    assert delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR).complete
    assert read(ctx, run)["erased"] == ["requests/0/purpose"]
    texts.write_bytes(saved)                                            # the earlier texts, with their random values
    WorkspaceRegistry(ctx.root).create("beta", actor=ACTOR, purpose="K2", protection="standard")
    foreign = KnowledgeStore(cli_common.context(str(ctx.root), "beta"), AUTH).ledger()
    with deletion_lock(ctx.root, exclusive=False):
        with pytest.raises(TypeError):
            protection.read_run(ctx, run)                               # noqa: the ledger is required
        with pytest.raises(TypeError):
            protection.use_run(ctx, run, ACTOR)
        for ledger in (None, foreign, _ledger(ctx)):
            assert "no proof" in refused(lambda ledger=ledger: protection.read_run(ctx, run, ledger=ledger))
            assert "no proof" in refused(lambda ledger=ledger: protection.use_run(ctx, run, ACTOR, ledger=ledger))
    assert not (runs_of(ctx) / f"{run}.verwendet").exists()


@pytest.mark.parametrize("version", ["v2", "v1"])
def test_r2_a_new_import_of_a_deleted_original_never_makes_its_old_proof_one_again(ctx, version):
    """Import, a run with a valid proof, its files saved, the original deleted, the same bytes imported again, the
    saved files put back: the old proof stays no proof (the mark ``<run>.geloescht`` of D3), for ``read_run``,
    ``use_run`` and ``propose``. A new run over the new import is a proof and is stored."""
    from model_runs import proven
    target = stored(ctx, WORDS[0], "quelle.txt")
    if version == "v2":
        old = record(ctx, target.sha256, purpose=f"Prüfe {WORDS[1]}")["run"]
    else:
        old = v1_proof(ctx, target.sha256, f"Prüfe {WORDS[1]}")
    assert read(ctx, old)["run"] == old
    saved = {p.name: p.read_bytes() for p in runs_of(ctx).iterdir() if p.name.startswith(old)}
    assert delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR).complete
    assert (runs_of(ctx) / f"{old}{protection.DELETED_ORIGINAL}").read_text() == json.dumps({"run": old}) + "\n"
    again = stored(ctx, WORDS[0], "quelle.txt")
    assert again.sha256 == target.sha256 and again.retrieval_id != target.retrieval_id
    for name, data in saved.items():
        (runs_of(ctx) / name).write_bytes(data)                         # the old proof files, as they were
    assert "no proof" in refused(lambda: read(ctx, old))
    with deletion_lock(ctx.root, exclusive=False):
        assert "no proof" in refused(lambda: protection.use_run(ctx, old, ACTOR, ledger=_ledger(ctx)))
    assert not (runs_of(ctx) / f"{old}.verwendet").exists()
    assert KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []
    # a new run, done properly, over the original imported again
    knowledge = KnowledgeStore(ctx, AUTH)
    proposals = [{"text": "Die Quelle nennt einen Kostendeckel.", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": again.sha256, "quote": "einen Kostendeckel von zwölf Promille"}]}]
    taken = output.begin(ctx)
    run = proven(ctx, AUTH, {"provider": "lokal", "model": "m", "external": False, "inputs": [again.sha256]},
                 [again.sha256], proposals=proposals)
    assert read(ctx, run["proof"])["originals"] == [again.sha256]
    assert knowledge.propose(run, proposals, actor=ACTOR, since=taken)["outcome"] == "ok"
    assert (runs_of(ctx) / f"{run['proof']}.verwendet").exists()


@pytest.mark.parametrize("version", ["v2", "v1"])
def test_r2_a_proof_over_an_original_deleted_without_its_mark_is_found_and_marked(ctx, version):
    """A proof over an original that was deleted before the mark existed (before K2: nothing erased; or a stop
    before the marks): ``knowledge verify`` reports it, ``purge-derived`` marks and erases it, and a new import of
    the original does not make it a proof again."""
    target = stored(ctx, WORDS[0], "quelle.txt")
    if version == "v2":
        old = record(ctx, target.sha256, purpose=f"Prüfe {WORDS[1]}")["run"]
    else:
        old = v1_proof(ctx, target.sha256, f"Prüfe {WORDS[1]}")
    saved = {p.name: p.read_bytes() for p in runs_of(ctx).iterdir() if p.name.startswith(old)}
    assert delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR).complete
    for path in runs_of(ctx).iterdir():                                 # as a deletion before K2 left it
        if path.name.startswith(old):
            path.unlink()
    for name, data in saved.items():
        (runs_of(ctx) / name).write_bytes(data)
    knowledge = KnowledgeStore(ctx, AUTH)
    assert any("not marked as no proof yet" in p for p in knowledge.verify_store()["problems"])
    assert "no proof" in refused(lambda: read(ctx, old))                # the bytes are gone: no proof meanwhile
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert any("marked and erased" in item for r in results for s in r.scopes for item in s.knowledge)
    assert (runs_of(ctx) / f"{old}{protection.DELETED_ORIGINAL}").exists()
    assert knowledge.verify_store()["problems"] == []
    assert holding(runs_of(ctx), WORDS[1]) == []
    assert stored(ctx, WORDS[0], "quelle.txt").sha256 == target.sha256
    for name, data in saved.items():
        (runs_of(ctx) / name).write_bytes(data)
    assert "no proof" in refused(lambda: read(ctx, old))


@pytest.mark.parametrize("version", ["v2", "v1"])
def test_r2_a_stop_after_the_marks_leaves_no_proof_and_the_next_run_finishes(ctx, monkeypatch, version):
    """A deletion stopped right after its marks, the same original imported again before the next run: that copy
    backs the original (``_backed``), so the derived data stays, but the marked proof is still erased whole (owner's
    decision on ``_backed``, review of 894aa96): after the next run it is no proof, and its files hold none of its
    texts any more."""
    target = stored(ctx, WORDS[0], "quelle.txt")
    if version == "v2":
        run = record(ctx, target.sha256, purpose=f"Prüfe {WORDS[1]}")["run"]
    else:
        run = v1_proof(ctx, target.sha256, f"Prüfe {WORDS[1]}")
    real = erasure.mark_deleted

    def stopping(*args):
        real(*args)
        raise KeyboardInterrupt
    monkeypatch.setattr(erasure, "mark_deleted", stopping)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert (runs_of(ctx) / f"{run}{protection.DELETED_ORIGINAL}").exists()
    assert holding(runs_of(ctx), WORDS[1]) != []                       # not erased yet ...
    assert "no proof" in refused(lambda: read(ctx, run))                # ... but no proof
    assert stored(ctx, WORDS[0], "quelle.txt").sha256 == target.sha256  # imported again before the next run
    assert "no proof" in refused(lambda: read(ctx, run))
    assert all(r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR))
    assert "no proof" in refused(lambda: read(ctx, run))
    assert holding(runs_of(ctx), WORDS[1]) == [] and holding(runs_of(ctx), "Prüfe") == []   # erased, not only refused
    if version == "v2":
        texts = json.loads((runs_of(ctx) / f"{run}{protection.TEXTS}").read_text())
        assert texts["fields"] and all(e == {"text": "[gelöscht]", "zufall": None} for e in texts["fields"].values())
    else:
        assert json.loads((runs_of(ctx) / f"{run}.json").read_text())["format"] == protection.RUN_FORMAT_V1_ERASED
    assert not any(p.name.endswith(".neu") for p in runs_of(ctx).iterdir())
    assert purge_pending(ctx, AUTH, actor=ACTOR) == []                 # nothing left


def test_r2_a_copy_stored_before_the_deletion_still_backs_the_original_and_its_proofs(ctx):
    """Rule 1 of the owner's decision on ``_backed`` (review of 894aa96): a permitted copy that was stored before the
    deletion backs the original; the run over it keeps its proof, no mark is set, nothing of it is erased."""
    first = stored(ctx, WORDS[0], "quelle.txt")
    second = stored(ctx, WORDS[0], "kopie.txt")
    assert first.sha256 == second.sha256 and first.retrieval_id != second.retrieval_id
    run = record(ctx, first.sha256, purpose=f"Prüfe {WORDS[1]}")["run"]
    done = delete_original(ctx, AUTH, first.retrieval_id, actor=ACTOR)
    assert done.complete and done.scopes[0].still_stored
    assert not (runs_of(ctx) / f"{run}{protection.DELETED_ORIGINAL}").exists()
    assert read(ctx, run)["requests"][0]["purpose"] == f"Prüfe {WORDS[1]}"

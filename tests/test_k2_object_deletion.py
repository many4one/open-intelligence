"""K2, finding P3-R1 of check point 3: the deletion of a knowledge object (a claim, a piece of evidence, a text
version, a history reference, an entry) by a person, which has no journal entry (D1, not yet approved).

- Every path writes a new deletion identifier before anything is deleted, also when the caller holds the exclusive
  deletion lock already; none runs while a deletion of an original is open.
- A stop after the database commit, before the text file is removed, before the claim index is emptied, or before
  the erasures of proofs of model runs are finished, leaves state that the database alone shows: ``knowledge
  verify`` reports it, ``originals purge-derived --confirm`` (and every later deletion) finishes it, and afterwards
  the wording stands nowhere in the store."""

import hashlib
import json
import uuid

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import deletion
from open_intelligence.acquisition.deletion import delete_original, purge_pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data import claim_index, output, protection
from open_intelligence.data import scope as scopes
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry, deletion_identity, deletion_lock
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

OPS = {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}
ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, OPS)
WORDING = "Der Verband fordert einen Kostendeckel von zwölf Promille"
LOCAL_URL = "http://127.0.0.1:11434/v1"
PASSED = tuple((name, "passed", "as a guard reports it") for name in protection.LOCAL_CHECKS)


@pytest.fixture
def made(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    ctx = cli_common.context(str(root), "alpha")
    WorkspaceRegistry(root).register_local_runtime(ctx.scope.split(":", 1)[1], base_url=LOCAL_URL,
                                                   runtime="ollama", model="m", actor=ACTOR)
    retrieval = import_original(ctx, AUTH, content=f"Stellungnahme. {WORDING}. Ende.".encode(), name="q.txt",
                                public_url="https://www.bundestag.de/q").retrieval
    other = import_original(ctx, AUTH, content=b"Ein anderes Dokument ohne den Satz, lang genug.", name="o.txt",
                            public_url="https://www.bundestag.de/o").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    claim = knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=WORDING, actor=ACTOR)["claim"]
    with knowledge._db() as db:
        version = db.execute("SELECT id, sha256 FROM text_versions WHERE original_sha256 = ?",
                             (retrieval.sha256,)).fetchone()
    return {"ctx": ctx, "knowledge": knowledge, "claim": claim, "retrieval": retrieval, "other": other,
            "version": version["id"], "text": knowledge._text_path(version["sha256"])}


def proof_mentioning(ctx, sha256) -> str:
    """A recorded run over another original whose purpose repeats the wording (erased through an order)."""
    since = output.begin(ctx)
    endpoint = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",))
    body, operation = hashlib.sha256(uuid.uuid4().bytes).hexdigest(), uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, AUTH, protection.originals_subject([sha256]), endpoint, body,
                                             operation=operation, purpose=f"Prüfe: {WORDING}", checks=PASSED, env={})
    protection.redeem(permit, ctx=ctx, authority=AUTH, way=permit.way, operation=operation, content_sha256=body,
                      endpoint=endpoint)
    return protection.record_run(ctx, AUTH, uuid.uuid4().hex, [{
        "permit": permit, "transmission": protection.ANSWERED, "response_sha256": hashlib.sha256(b"r").hexdigest(),
        "answer_sha256": None}], since=since)["run"]


def holding(root, needle: str) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and needle.encode() in p.read_bytes())


# -- the deletion identifier on every path -----------------------------------------------------------------

@pytest.mark.parametrize("lock", ["none held", "exclusive held by the caller"])
def test_every_deletion_of_a_knowledge_object_writes_a_new_identifier(made, lock):
    knowledge, ctx = made["knowledge"], made["ctx"]
    before = deletion_identity(ctx.root)
    if lock == "none held":
        knowledge.block("claim", made["claim"], reason="privacy", actor=ACTOR, delete=True)
    else:
        with deletion_lock(ctx.root, exclusive=True):
            knowledge.block("claim", made["claim"], reason="privacy", actor=ACTOR, delete=True)
    assert deletion_identity(ctx.root) != before


def test_the_prune_of_a_person_writes_a_new_identifier_for_each_deletion(made, monkeypatch):
    knowledge, ctx = made["knowledge"], made["ctx"]
    seen = []
    real = scopes.renew_deletion_identity
    monkeypatch.setattr(scopes, "renew_deletion_identity", lambda root, *a: seen.append(1) or real(root, *a))
    ctx.originals().delete(made["retrieval"].retrieval_id, authority=AUTH)     # gone, without its cleanup
    found = knowledge.prune(actor=ACTOR, apply=True)
    assert found and len(seen) == len(found)


def test_no_deletion_of_a_knowledge_object_while_a_deletion_of_an_original_is_open(made, monkeypatch):
    knowledge, ctx = made["knowledge"], made["ctx"]
    monkeypatch.setattr(deletion, "_purge", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, made["other"].retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    before = deletion_identity(ctx.root)
    with pytest.raises(KnowledgeError, match="not finished"):
        knowledge.block("claim", made["claim"], reason="privacy", actor=ACTOR, delete=True)
    assert deletion_identity(ctx.root) == before


def test_an_output_begun_before_a_deletion_of_a_knowledge_object_is_refused(made):
    knowledge, ctx = made["knowledge"], made["ctx"]
    since = output.begin(ctx)
    knowledge.block("claim", made["claim"], reason="privacy", actor=ACTOR, delete=True)
    with pytest.raises(StoreError, match="deleted"):
        output.respond(ctx, AUTH, protection.originals_subject([made["other"].sha256]), protection.Output.INTERNAL,
                       "Test", b"x", since=since)


# -- a stop after the commit: found and finished without a journal -----------------------------------------------

STOPS = ["before the text file is removed", "before the claim index is emptied",
         "before the erasures of proofs are finished"]


@pytest.mark.parametrize("stop", STOPS)
@pytest.mark.parametrize("finisher", ["purge-derived", "the next deletion"])
def test_a_deletion_of_a_knowledge_object_stopped_after_its_commit_is_finished_durably(made, monkeypatch, stop,
                                                                                       finisher):
    knowledge, ctx = made["knowledge"], made["ctx"]
    run = proof_mentioning(ctx, made["other"].sha256)
    knowledge.rebuild_claim_index()
    assert made["claim"] in ctx.claim_index().ids()
    calls = []
    if stop == "before the text file is removed":
        monkeypatch.setattr(KnowledgeStore, "_text_users", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))
    elif stop == "before the claim index is emptied":
        monkeypatch.setattr(claim_index.ClaimIndex, "clear", lambda self: (_ for _ in ()).throw(KeyboardInterrupt))
    else:
        real = KnowledgeStore.complete_run_proofs

        def second_stops(self):
            calls.append(1)
            if len(calls) >= 3:            # finish_deletions, before the rows, after the rows: the last one
                raise KeyboardInterrupt
            return real(self)
        monkeypatch.setattr(KnowledgeStore, "complete_run_proofs", second_stops)
    with pytest.raises(KeyboardInterrupt):
        knowledge.block("text_version", made["version"], reason="other", actor=ACTOR, delete=True)
    monkeypatch.undo()
    unfinished = knowledge.unfinished_deletions()
    assert unfinished, "the stop left nothing to find"
    if stop != "before the erasures of proofs are finished":
        assert any(stop.split()[-3] in p or "claim index" in p or "text file" in p
                   for p in knowledge.verify_store()["problems"])
    else:
        with deletion_lock(ctx.root, exclusive=False):
            with pytest.raises(StoreError):
                protection.read_run(ctx, run, ledger=knowledge.ledger())   # no proof while its erasure is open
    if finisher == "purge-derived":
        results = purge_pending(ctx, AUTH, actor=ACTOR)
        assert results and all(r.complete for r in results)
    else:
        with pytest.raises(KnowledgeError):          # the next deletion finishes first, whatever it then meets
            knowledge.block("claim", 10**6, reason="other", actor=ACTOR, delete=True)
    assert knowledge.unfinished_deletions() == []
    assert knowledge.verify_store()["problems"] == []
    assert holding(ctx.directory, WORDING) == [h for h in holding(ctx.directory, WORDING) if h.startswith("objects")]
    assert not made["text"].exists() and made["claim"] not in ctx.claim_index().ids()
    with deletion_lock(ctx.root, exclusive=False):
        assert protection.read_run(ctx, run, ledger=knowledge.ledger())["erased"] == ["requests/0/purpose"]
    assert purge_pending(ctx, AUTH, actor=ACTOR) == []                  # nothing left: a further run is empty
    texts = json.loads((ctx.directory / protection.RUNS / f"{run}{protection.TEXTS}").read_text())
    assert WORDING not in json.dumps(texts, ensure_ascii=False)


# -- P3-R1a: a surviving claim whose text the erasure changed ---------------------------------------------------

def test_p3_r1a_the_claim_index_holding_an_erased_text_of_a_surviving_claim_is_found_and_emptied(made, monkeypatch):
    """Deleting a piece of evidence erases its quote also from the text of a claim that stays (here the verbatim
    claim of another piece of evidence with the same wording). A stop before the claim index is emptied left that
    text in the index, and the check looked only for deleted claims: nothing was reported (found while proving D1
    for check point 3)."""
    knowledge, ctx = made["knowledge"], made["ctx"]
    added = knowledge.add_claim_with_quote(f"Der Verband sagt sinngemäß: {WORDING}", kind="quellenaussage",
                                           rendering="sinngemaess", actor=ACTOR, sha256=made["retrieval"].sha256,
                                           quote=WORDING)
    knowledge.rebuild_claim_index()
    assert made["claim"] in ctx.claim_index().ids()
    monkeypatch.setattr(claim_index.ClaimIndex, "clear", lambda self: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        knowledge.block("evidence", added["evidence"], reason="other", actor=ACTOR, delete=True)
    monkeypatch.undo()
    assert WORDING.encode() in ctx.claim_index().path.read_bytes()            # the state after the stop
    assert WORDING not in knowledge.claim(made["claim"])["text"]               # the stored claim is erased
    assert any("claim index still holds a text that is not indexed now" in p for p in knowledge.unfinished_deletions())
    assert any("claim index" in p for p in knowledge.verify_store()["problems"])
    assert purge_pending(ctx, AUTH, actor=ACTOR)[0].complete
    assert knowledge.unfinished_deletions() == [] and not ctx.claim_index().path.exists()


# -- D1: repeated stops while the leftovers are finished -------------------------------------------------------------

def test_d1_leftovers_stay_recognisable_through_repeated_stops_of_their_finishing(made, monkeypatch):
    """After a stop right after the commit (every later step left: claim index, text file, the erasure of a proof),
    the finishing is stopped again at each of its steps in turn: after the texts of the proof were replaced and
    before that was made durable, inside the transaction of its records, while the text files are removed, while
    the claim index is emptied. After every stop the leftovers are still found from what is stored; the next full
    run finishes them, and a further run finds nothing."""
    from open_intelligence.knowledge import erasure
    knowledge, ctx = made["knowledge"], made["ctx"]
    run = proof_mentioning(ctx, made["other"].sha256)
    knowledge.rebuild_claim_index()
    stop = lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt)          # noqa: E731
    monkeypatch.setattr(claim_index.ClaimIndex, "clear", stop)
    with pytest.raises(KeyboardInterrupt):
        knowledge.block("text_version", made["version"], reason="other", actor=ACTOR, delete=True)
    monkeypatch.undo()
    first = knowledge.unfinished_deletions()
    assert any("proof of run" in p for p in first) and any("text file" in p for p in first) \
        and any("claim index" in p for p in first)
    import uuid as uuid_module
    stops = [(erasure, "_sync"), (uuid_module, "uuid4"), (KnowledgeStore, "_remove_unneeded_texts"),
             (claim_index.ClaimIndex, "clear")]
    for target, name in stops:
        monkeypatch.setattr(target, name, stop)
        with pytest.raises(KeyboardInterrupt):
            purge_pending(ctx, AUTH, actor=ACTOR)
        monkeypatch.undo()
        left = knowledge.unfinished_deletions()
        assert left, f"nothing found after a stop at {name}"
        assert knowledge.verify_store()["problems"], f"verify found nothing after a stop at {name}"
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert results and all(r.complete for r in results)
    assert knowledge.unfinished_deletions() == [] and knowledge.verify_store()["problems"] == []
    assert purge_pending(ctx, AUTH, actor=ACTOR) == []
    assert not made["text"].exists() and not ctx.claim_index().path.exists()
    assert [h for h in holding(ctx.directory, WORDING) if not h.startswith("objects")] == []
    with deletion_lock(ctx.root, exclusive=False):
        assert protection.read_run(ctx, run, ledger=knowledge.ledger())["erased"] == ["requests/0/purpose"]


# -- review of d9dd896: a blocked claim left in the claim index, a claim index that cannot be read --------------------

def search(ctx, words):
    from open_intelligence.knowledge import research
    return [hit["number"] for hit in research.claims(ctx, AUTH, words, person=ACTOR)["results"]]


def test_a_claim_blocked_and_left_in_the_claim_index_is_never_found_and_is_finished(made, monkeypatch):
    """A block (not a deletion) stopped after its commit, before the claim index is emptied: the blocked claim's
    unchanged text stays in the index. The entry is reported (it is no claim the store would index now), a search
    never shows the claim, and ``purge-derived`` removes the index; the next search builds it again without it."""
    knowledge, ctx = made["knowledge"], made["ctx"]
    knowledge.rebuild_claim_index()
    assert search(ctx, "Kostendeckel") == [made["claim"]]
    monkeypatch.setattr(claim_index.ClaimIndex, "clear", lambda self: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        knowledge.block("claim", made["claim"], reason="privacy", actor=ACTOR)
    monkeypatch.undo()
    with knowledge._db() as db:                                     # the stored text is unchanged: only blocked
        stored = db.execute("SELECT text FROM claims WHERE id = ?", (made["claim"],)).fetchone()["text"]
    assert ctx.claim_index().texts()[made["claim"]] == stored
    assert any("claim index still holds a text that is not indexed now" in p for p in knowledge.unfinished_deletions())
    assert any("claim index" in p for p in knowledge.verify_store()["problems"])
    # the reader is fail-closed: a candidate of the index is checked for use, and the own index is built again
    found = ctx.claim_index().search('"Kostendeckel"', 10)
    assert made["claim"] in found and knowledge.usable_claims(found) == []
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert results and all(r.complete for r in results)
    assert knowledge.unfinished_deletions() == [] and knowledge.verify_store()["problems"] == []
    assert search(ctx, "Kostendeckel") == []


@pytest.mark.parametrize("damage", ["no SQLite file", "an empty SQLite file without the schema",
                                    "another schema version"])
def test_a_claim_index_that_cannot_be_read_is_reported_and_removed_never_taken_as_correct(made, damage):
    import sqlite3
    knowledge, ctx = made["knowledge"], made["ctx"]
    knowledge.rebuild_claim_index()
    path = ctx.claim_index().path
    if damage == "no SQLite file":
        path.write_bytes(b"kein SQLite " + WORDING.encode())
    elif damage == "an empty SQLite file without the schema":
        path.unlink()
        sqlite3.connect(path).close()
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE fremd (x)")
    else:
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA user_version = 99")
    with pytest.raises((sqlite3.DatabaseError, ValueError)):
        ctx.claim_index().texts()
    assert "the claim index cannot be read (damaged, or not a claim index of this version)" in \
        knowledge.unfinished_deletions()
    assert any("cannot be read" in p for p in knowledge.verify_store()["problems"])
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert results and all(r.complete for r in results)
    assert not path.exists() and knowledge.unfinished_deletions() == []
    assert search(ctx, "Kostendeckel") == [made["claim"]]          # built again from the store, correct

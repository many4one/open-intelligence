"""K2, owner's decision on 72c46bd: the decision on backing copies is taken when a deletion begins and binds it.

When a deletion begins (under the exclusive deletion lock, before anything is deleted) it decides per affected scope
which permitted copies back the original, and writes that decision into its journal entry (journal format 2,
retrieval ids only) before the bytes are removed. Every run of the deletion, also a resumed one, keeps content only
on a copy named there that still permits it: a copy imported later never backs the original, a copy that lost its
permission no longer does, and an entry without a valid decision (before format 2, or damaged) is cleaned as not
backed. Marks of D3 stay binding.
"""
import json

import pytest

from open_intelligence.acquisition import deletion
from open_intelligence.acquisition.deletion import NO_DECISION, delete_original, pending, purge_pending
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import OriginalStore, StoreError
from open_intelligence.knowledge import erasure
from open_intelligence.knowledge.store import KnowledgeStore
from test_k2_run_proofs import (ACTOR, AUTH, WORDS, ctx, quoted, read, record, refused, runs_of,  # noqa: F401
                                stored, v1_proof)


def stop_after_removal(monkeypatch, before=None):
    """The deletion stops right after the bytes were removed (the process ends); ``before`` runs just before the
    removal (a concurrent import between the journal entry and the removal)."""
    real = OriginalStore.delete

    def delete(self, *args, **kwargs):
        if before:
            before()
        real(self, *args, **kwargs)
        raise KeyboardInterrupt
    monkeypatch.setattr(OriginalStore, "delete", delete)


def entry_of(ctx, retrieval_id) -> dict:
    return json.loads((ctx.root / "deletions" / f"{retrieval_id}.json").read_text())


def wording_outside_originals(ctx, words) -> list[str]:
    """Files of the scope, outside the stored originals themselves, that still hold one of ``words``."""
    found = []
    for path in sorted(ctx.directory.rglob("*")):
        relative = str(path.relative_to(ctx.directory))
        if path.is_file() and not relative.startswith(("objects", "originals")):
            data = path.read_bytes()
            if any(w.encode() in data for w in words):
                found.append(relative)
    return found


def made(ctx, version="v2"):
    """An original with a verbatim claim of its sentence and a run over it whose purpose repeats a second wording."""
    target, = quoted(ctx, WORDS[:1])
    run = (record(ctx, target.sha256, purpose=f"Prüfe {WORDS[1]}")["run"] if version == "v2"
           else v1_proof(ctx, target.sha256, f"Prüfe {WORDS[1]}"))
    return target, run


def assert_cleaned(ctx, run):
    """The obligation is met: the proof is no proof and its files hold none of its texts, the knowledge layer holds
    none of the deleted wording, nothing is left pending."""
    assert "no proof" in refused(lambda: read(ctx, run))
    assert (runs_of(ctx) / f"{run}{protection.DELETED_ORIGINAL}").exists()
    assert wording_outside_originals(ctx, [WORDS[0], WORDS[1]]) == []
    assert pending(ctx.root) == [] and KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []


def assert_new_run_stored(ctx):
    """After the deletion, a new run done properly is a proof and its result is stored. (Over an original of this
    workspace other than the deleted one: the same bytes imported again stay blocked here by the tombstone of the
    deleted text version, ``ScopeContext.blocked_originals``, an existing rule this change does not touch.)"""
    from model_runs import proven
    knowledge = KnowledgeStore(ctx, AUTH)
    sha256 = stored(ctx, "Der Bericht nennt eine Frist von zwei Jahren für alle", "bericht.txt").sha256
    proposals = [{"text": "Eine Frist wird genannt.", "kind": "quellenaussage", "rendering": "sinngemaess",
                  "evidence": [{"sha256": sha256, "quote": "eine Frist von zwei Jahren"}]}]
    taken = output.begin(ctx)
    run = proven(ctx, AUTH, {"provider": "lokal", "model": "m", "external": False, "inputs": [sha256]}, [sha256],
                 proposals=proposals)
    assert knowledge.propose(run, proposals, actor=ACTOR, since=taken)["outcome"] == "ok"


# -- 1. a permitted copy stored before the deletion began ------------------------------------------------------------

def test_a_copy_stored_before_the_deletion_began_is_recorded_and_backs_the_original(ctx, monkeypatch):
    target, run = made(ctx)
    copy = stored(ctx, WORDS[0], "kopie.txt")
    stop_after_removal(monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    entry = entry_of(ctx, target.retrieval_id)
    assert entry["format"] == deletion.JOURNAL_FORMAT and entry["backing"] == {ctx.scope: [copy.retrieval_id]}
    assert set(json.dumps(entry["backing"])) <= set('{}[]":, ' + "0123456789abcdef" + ctx.scope)   # ids only
    [result] = purge_pending(ctx, AUTH, actor=ACTOR)
    assert result.complete and result.scopes[0].still_stored and result.scopes[0].decision == "recorded"
    assert read(ctx, run)["requests"][0]["purpose"] == f"Prüfe {WORDS[1]}"
    assert not (runs_of(ctx) / f"{run}{protection.DELETED_ORIGINAL}").exists()
    assert KnowledgeStore(ctx, AUTH).claims()                         # the derived data rests on the copy


# -- 2. to 4. a new import while the deletion is open never backs it --------------------------------------------------

@pytest.mark.parametrize("version", ["v2", "v1"])
@pytest.mark.parametrize("when", ["between the journal entry and the removal of the bytes",
                                  "after the removal of the bytes, before the marks", "after the marks"])
def test_a_new_import_while_the_deletion_is_open_never_backs_it(ctx, monkeypatch, when, version):
    target, run = made(ctx, version)
    again = []
    reimport = lambda: again.append(stored(ctx, WORDS[0], "quelle.txt"))     # noqa: E731
    if when == "between the journal entry and the removal of the bytes":
        stop_after_removal(monkeypatch, before=reimport)
    elif when == "after the removal of the bytes, before the marks":
        stop_after_removal(monkeypatch)
    else:
        real = erasure.mark_deleted

        def stopping(*args):
            real(*args)
            raise KeyboardInterrupt
        monkeypatch.setattr(erasure, "mark_deleted", stopping)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    if not again:
        reimport()
    assert again[0].sha256 == target.sha256
    assert entry_of(ctx, target.retrieval_id)["backing"] == {ctx.scope: []}
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    assert all(r.complete for r in results) and not any(s.still_stored for r in results for s in r.scopes)
    assert_cleaned(ctx, run)
    assert_new_run_stored(ctx)


# -- 5. repeated stops while the deletion is resumed -------------------------------------------------------------------

def test_repeated_stops_while_resuming_never_weaken_the_decision(ctx, monkeypatch):
    target, run = made(ctx)
    stop_after_removal(monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    copies = [stored(ctx, WORDS[0], "quelle.txt")]
    for stop in ("mark_deleted", "_knowledge", "clean_run_proofs"):
        owner = erasure if stop != "_knowledge" else deletion
        real = getattr(owner, stop)

        def stopping(*args, real=real, **kwargs):
            real(*args, **kwargs)
            raise KeyboardInterrupt
        monkeypatch.setattr(owner, stop, stopping)
        with pytest.raises(KeyboardInterrupt):
            purge_pending(ctx, AUTH, actor=ACTOR)
        monkeypatch.undo()
        assert entry_of(ctx, target.retrieval_id)["backing"] == {ctx.scope: []}
        assert "no proof" in refused(lambda: read(ctx, run))
        copies.append(stored(ctx, WORDS[0], f"kopie-{stop}.txt"))      # yet another import meanwhile
    assert all(r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR))
    assert_cleaned(ctx, run)
    assert_new_run_stored(ctx)


# -- 7. a recorded copy that lost its permission ---------------------------------------------------------------------

def test_a_recorded_copy_that_lost_its_permission_no_longer_backs_the_original(ctx, monkeypatch):
    target, run = made(ctx)
    copy = stored(ctx, WORDS[0], "kopie.txt")
    stop_after_removal(monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert entry_of(ctx, target.retrieval_id)["backing"] == {ctx.scope: [copy.retrieval_id]}
    real = OriginalStore.check

    def check(self, retrieval, operation, **kwargs):
        if retrieval.retrieval_id == copy.retrieval_id:
            raise StoreError("restricted", "not permitted any more")
        return real(self, retrieval, operation, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", check)
    [result] = purge_pending(ctx, AUTH, actor=ACTOR)
    monkeypatch.undo()
    assert result.complete and not result.scopes[0].still_stored
    assert_cleaned(ctx, run)


# -- 8. an entry written before format 2, or with a damaged decision --------------------------------------------------

@pytest.mark.parametrize("entry", ["before journal format 2", "decision not a mapping", "another format",
                                   "a copy that is no retrieval id", "this scope missing"])
def test_an_entry_without_a_valid_decision_is_cleaned_as_not_backed(ctx, monkeypatch, entry):
    """A copy stored before the deletion exists (so a decision taken anew would keep everything), but the entry
    holds no valid decision: that is never read as a permission to keep."""
    target, run = made(ctx)
    stored(ctx, WORDS[0], "kopie.txt")
    stop_after_removal(monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    path = ctx.root / "deletions" / f"{target.retrieval_id}.json"
    data = json.loads(path.read_text())
    if entry == "before journal format 2":
        del data["format"], data["backing"]
    elif entry == "decision not a mapping":
        data["backing"] = "kaputt"
    elif entry == "another format":
        data["format"] = 3
    elif entry == "a copy that is no retrieval id":
        data["backing"] = {ctx.scope: ["../kopie"]}
    else:
        data["backing"] = {"public": []}
    path.write_text(json.dumps(data))
    [result] = purge_pending(ctx, AUTH, actor=ACTOR)
    assert result.complete and not result.scopes[0].still_stored and result.scopes[0].decision == NO_DECISION
    assert_cleaned(ctx, run)


# -- 6. the public area with several affected workspaces --------------------------------------------------------------

def test_a_public_deletion_decides_for_every_workspace_and_a_new_public_import_backs_none(tmp_path, monkeypatch):
    """A public original used in the public area and in workspace alpha; workspace beta holds its own permitted copy
    from before and content on it. The same bytes are imported into the public area again between the journal entry
    and the removal of the bytes, and the deletion stops. The decision names beta's copy only: the public area and
    alpha are cleaned, beta keeps its content, and the new public copy backs nothing."""
    from open_intelligence.cli_common import context
    from test_deletion import EVERYTHING, QUOTE, clean, derived_in, put_sec, use_everywhere
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    for name in ("alpha", "beta"):
        WorkspaceRegistry(root).create(name, actor=ACTOR, purpose="open-source-research", protection="standard")
    public = put_sec(root)
    use_everywhere(root, public)
    own = put_sec(root, "beta")
    beta = KnowledgeStore(context(root, "beta"), EVERYTHING)
    claim = beta.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    beta.add_quote(claim, sha256=own.sha256, quote=QUOTE, actor=ACTOR)
    again = []
    stop_after_removal(monkeypatch, before=lambda: again.append(put_sec(root)))
    with pytest.raises(KeyboardInterrupt):
        delete_original(context(root, None), EVERYTHING, public.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert again[0].sha256 == public.sha256 and again[0].retrieval_id != public.retrieval_id
    decision = json.loads((root / "deletions" / f"{public.retrieval_id}.json").read_text())["backing"]
    assert decision == {"public": [], context(root, "alpha").scope: [], context(root, "beta").scope: [own.retrieval_id]}
    [result] = purge_pending(context(root, None), EVERYTHING, actor=ACTOR)
    kept = {s.scope: s.still_stored for s in result.scopes}
    assert result.complete and sum(kept.values()) == 1 and next(v for k, v in kept.items() if "beta" in k)
    assert clean(root, None, public.sha256) and clean(root, "alpha", public.sha256)
    assert derived_in(root, "beta", own.sha256)["knowledge"] and beta.status(claim)["quote"] == "verified"
    assert pending(root) == []


# -- owner's counter-check on 313504c: the proof readers between the removal and the marks ----------------------------

@pytest.mark.parametrize("version", ["v2", "v1"])
def test_between_the_removal_and_the_marks_a_new_import_never_makes_the_old_proof_one_again(ctx, monkeypatch,
                                                                                            version):
    """The deletion stops after the bytes were removed and before any mark is set; the same original is imported
    again; ``read_run`` and ``use_run`` are called at once, before ``purge_pending``: the old proof is refused
    already in this state (no proof is read while a deletion of the store is open), and is not marked as used."""
    target, run = made(ctx, version)
    stop_after_removal(monkeypatch)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, target.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert not (runs_of(ctx) / f"{run}{protection.DELETED_ORIGINAL}").exists()      # no mark yet
    assert stored(ctx, WORDS[0], "quelle.txt").sha256 == target.sha256              # the same bytes again
    assert pending(ctx.root) != []
    ledger = KnowledgeStore(ctx, AUTH).ledger()
    from open_intelligence.data.scope import deletion_lock
    with deletion_lock(ctx.root, exclusive=False):
        assert "no proof" in refused(lambda: protection.read_run(ctx, run, ledger=ledger))
        assert "no proof" in refused(lambda: protection.use_run(ctx, run, ACTOR, ledger=ledger))
    assert not (runs_of(ctx) / f"{run}.verwendet").exists()
    assert all(r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR))
    assert_cleaned(ctx, run)
    assert_new_run_stored(ctx)

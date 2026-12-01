"""K2, work package 2 (#192, sections 4.1, 4.7, 5.1; ADR-080 section 1, amendment E-3): the deletion chain.

- L2: running the same deletion again changes nothing and reports it complete.
- L3: a text file several text versions share stays while one of them is not deleted and goes with the last.
- L10: temporary files of analyses, reports and text versions go with a deletion; an object file without a
  retrieval is removed when its write fails and reported by ``originals verify``.
- L17: a failure while removing or synchronising leaves the deletion pending, never reported complete; once the
  failure is gone, ``purge-derived`` finishes it.
- The journal records the deletion identifier and every step proven so far; every deletion and every
  ``purge-derived`` that continues one writes a new identifier, never one seen before.
"""

import json
import os
from pathlib import Path
import sqlite3
import uuid

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import cli as acquisition_cli, deletion
from open_intelligence.acquisition.deletion import delete_original, pending, purge_pending
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data import scope as scopes
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.data.scope import WorkspaceRegistry, deletion_identity
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeStore

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
MARKER = "Der Verband fordert einen Kostendeckel von zwölf Promille"


@pytest.fixture
def ctx(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    return cli_common.context(str(root), "alpha")


def statement(ctx, text=MARKER, name="quelle.txt"):
    return import_original(ctx, AUTH, content=f"Stellungnahme. {text}. Ende.".encode(), name=name,
                           public_url=f"https://www.bundestag.de/{name}").retrieval


def files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def holding(root: Path, needle: str) -> list[str]:
    return [name for name, data in files(root).items() if needle.encode() in data]


# -- L2: again and again ---------------------------------------------------------------------------

def test_l2_running_a_finished_deletion_again_changes_no_byte(ctx):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    assert delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR).complete
    before = files(ctx.root)
    for _ in range(2):
        assert purge_pending(ctx, AUTH, actor=ACTOR) == []
        assert files(ctx.root) == before
    assert holding(ctx.root, MARKER) == []


def test_l2_a_pending_deletion_run_twice_more_is_complete_and_then_stable(ctx, monkeypatch):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    monkeypatch.setattr(deletion, "_temporaries", lambda scope_ctx: (_ for _ in ()).throw(OSError("simulated")))
    assert not delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR).complete
    monkeypatch.undo()
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    settled = files(ctx.root)
    assert purge_pending(ctx, AUTH, actor=ACTOR) == [] and files(ctx.root) == settled


# -- L3: a text file several text versions share -------------------------------------------------------

def test_l3_a_shared_text_file_stays_while_a_version_needs_it_and_goes_with_the_last(ctx):
    made = statement(ctx)
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    with knowledge._transaction() as db:
        first = db.execute("SELECT * FROM text_versions").fetchone()
        db.execute("INSERT INTO text_versions (sha256, original_sha256, retrieval_id, pointer, representation, tool, "
                   "tool_version, chars, pages, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (first["sha256"], "f" * 64, "e" * 32, "", first["representation"], first["tool"],
                    first["tool_version"], first["chars"], first["pages"], first["created_at"], ACTOR))
        second = db.execute("SELECT id FROM text_versions WHERE original_sha256 = ?", ("f" * 64,)).fetchone()["id"]
    path = knowledge._text_path(first["sha256"])
    assert path.is_file()
    knowledge.block("text_version", first["id"], reason="other", actor=ACTOR, delete=True)
    knowledge._remove_unneeded_texts()
    assert path.is_file(), "the file goes although another text version that is not deleted names it"
    knowledge.block("text_version", second, reason="other", actor=ACTOR, delete=True)
    knowledge._remove_unneeded_texts()
    assert not path.exists()


def test_l3_a_text_file_only_deleted_versions_name_goes_on_the_next_run(ctx):
    """B-02 at the level of the rule: a file is kept by a row only if that row is not deleted."""
    made = statement(ctx)
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    with knowledge._db() as db:
        version = db.execute("SELECT id, sha256 FROM text_versions").fetchone()
    path = knowledge._text_path(version["sha256"])
    with knowledge._transaction() as db:      # the block as committed, the file not yet removed (B-02)
        db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) VALUES "
                   "('text_version', ?, 'deleted', 'other', 'jetzt', ?)", (version["id"], ACTOR))
    assert path.is_file()
    assert knowledge._remove_unneeded_texts() == [path.name]
    assert not path.exists()


# -- L10: temporary files and object files without a retrieval ------------------------------------------

def test_l10_temporary_files_of_analyses_reports_and_text_versions_go_with_a_deletion(ctx):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    leftovers = [ctx.analyses_dir / f".analyse.json.{uuid.uuid4().hex}.tmp",
                 ctx.directory / "reports" / "20261130T120000Z-frage" / f".report.json.{os.getpid()}.tmp",
                 ctx.directory / "wissen" / "texte" / f".tmp-{uuid.uuid4().hex}"]
    for path in leftovers:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"halb geschrieben: {MARKER}")
    (leftovers[1].parent / "report.json").write_text(json.dumps({"passages": []}))   # a stored report of another original
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert result.complete, result.as_dict()
    assert [p for p in leftovers if p.exists()] == []
    assert holding(ctx.root, MARKER) == []


def test_l10_an_object_file_is_removed_when_its_retrieval_cannot_be_written(ctx, monkeypatch):
    from open_intelligence.acquisition.common import public_restrictions
    from open_intelligence.data import original_store
    store = ctx.originals()
    record = OriginalRecord(b"Neue Bytes ohne Zeile.", "sec", "document", "x.txt", "https://example.test/x",
                            "https://example.test/x", "2026-11-30T10:00:00+00:00", "text/plain", 200, {})

    def failing(restrictions):          # evaluated for the INSERT of the retrieval, after the bytes are durable
        raise sqlite3.OperationalError("simulated failure of the insert")
    monkeypatch.setattr(original_store, "_restrictions_json", failing)
    with pytest.raises(StoreError, match="store_unavailable"):   # the store reports a database error so
        store.put(record, restrictions=public_restrictions(), authority=AUTH)
    monkeypatch.undo()
    assert store.orphans() == []
    assert not any(p.is_file() for p in store.objects.rglob("*")) if store.objects.exists() else True


def test_l10_originals_verify_reports_object_files_without_a_retrieval(ctx, capsys):
    made = statement(ctx)
    stray = ctx.originals().objects / "ab" / "cd" / ("a" * 64)
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_bytes(b"niemand verweist darauf")
    code = acquisition_cli.main(["originals", "verify", "--actor", ACTOR, "--store", str(ctx.root),
                                 "--workspace", "alpha"])
    out = capsys.readouterr().out
    assert code == acquisition_cli.INTEGRITY
    assert "ORPHAN  objects/ab/cd/" in out and made.retrieval_id[:12] in out


# -- L17: failures while removing and synchronising ------------------------------------------------------

@pytest.mark.parametrize("fault", ["unlink", "fsync"])
def test_l17_a_failure_while_removing_a_file_is_no_complete_deletion(ctx, monkeypatch, fault):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    texts = ctx.directory / "wissen" / "texte"
    if fault == "unlink":
        real = Path.unlink
        monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: (_ for _ in ()).throw(OSError(5, "simulated"))
                            if self.parent == texts else real(self, *a, **k))
    else:
        monkeypatch.setattr(knowledge_store, "_fsync_directory",
                            lambda d: (_ for _ in ()).throw(OSError(5, "simulated fsync")))
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert not result.complete
    assert len(pending(ctx.root)) == 1
    monkeypatch.undo()
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    assert pending(ctx.root) == [] and holding(ctx.root, MARKER) == []


def test_l17_a_failure_while_writing_the_journal_step_keeps_the_deletion_pending(ctx, monkeypatch):
    made = statement(ctx)
    monkeypatch.setattr(deletion, "_mark", lambda *a: (_ for _ in ()).throw(OSError(28, "simulated: disk full")))
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert not result.complete and len(pending(ctx.root)) == 1
    monkeypatch.undo()
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]


# -- the journal and the deletion identifier -----------------------------------------------------------

def test_the_journal_names_the_new_identifier_and_the_proven_steps(ctx, monkeypatch):
    made = statement(ctx)
    before = deletion_identity(ctx.root)
    monkeypatch.setattr(deletion, "_temporaries", lambda scope_ctx: (_ for _ in ()).throw(OSError("simulated")))
    delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    [entry] = pending(ctx.root)
    now = deletion_identity(ctx.root)
    assert entry["identifier"] == now[0] != before[0]
    assert "original store file" in entry["steps"] and not any(s.startswith("scope ") for s in entry["steps"])
    purge_pending(ctx, AUTH, actor=ACTOR)
    after = deletion_identity(ctx.root)
    assert pending(ctx.root) == []
    assert after[0] not in (before[0], now[0], entry["identifier"]), "purge-derived writes a new identifier"


def test_identifiers_never_come_back(ctx):
    seen = {deletion_identity(ctx.root)[0]}
    for _ in range(5):
        made = statement(ctx, text=f"{MARKER} {uuid.uuid4().hex}", name=f"{uuid.uuid4().hex}.txt")
        delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
        identifier = deletion_identity(ctx.root)[0]
        assert identifier not in seen
        seen.add(identifier)


def test_r1_a_lost_or_invalid_identifier_stops_everything_until_it_is_repaired(ctx, capsys):
    """#192 5.1 (review of check point 2, R1): a missing identifier is never made under a shared lock; only the
    first creation of a store and ``--repair`` (or a deletion, purge-derived) write one, under the exclusive lock."""
    from open_intelligence.data import output
    first = deletion_identity(ctx.root)                       # written when the store was created
    path = ctx.root / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER
    path.unlink()
    for attempt in (lambda: deletion_identity(ctx.root), lambda: output.begin(ctx),
                    lambda: output.staging(ctx).__enter__()):
        with pytest.raises((scopes.ScopeError, StoreError), match="no deletion identifier"):
            attempt()
    assert not path.exists(), "a reader made an identifier"
    path.write_text("kein gültiger Wert\n")
    with pytest.raises(scopes.ScopeError, match="not valid"):
        deletion_identity(ctx.root)
    assert acquisition_cli.main(["originals", "verify", "--repair", "--actor", ACTOR, "--store", str(ctx.root),
                                 "--workspace", "alpha"]) in (acquisition_cli.OK, acquisition_cli.NOTHING)
    assert deletion_identity(ctx.root)[0] != first[0]


def test_r1_only_a_store_created_now_gets_its_first_identifier(tmp_path):
    """First creation and recovery are kept apart: creating a store writes the first identifier; a store that
    exists without one (made before K2, or after a loss) gets none by any other way than ``--repair``."""
    fresh = tmp_path / "neu"
    WorkspaceRegistry(fresh).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    assert deletion_identity(fresh)
    old = tmp_path / "alt"
    WorkspaceRegistry(old).create("alpha", actor=ACTOR, purpose="K2", protection="standard")
    (old / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER).unlink()          # as before K2
    WorkspaceRegistry(old).create("beta", actor=ACTOR, purpose="K2", protection="standard")
    statement(cli_common.context(str(old), "beta"))
    with pytest.raises(scopes.ScopeError, match="no deletion identifier"):
        deletion_identity(old)


def test_a_restored_copy_of_an_old_identifier_file_is_a_new_identity(ctx):
    """A file put back from a backup may hold an identifier seen before; the identity (with device and inode)
    of an operation that began before is still not met. The procedure after every restore is ``--repair`` (A6)."""
    old = deletion_identity(ctx.root)
    path = ctx.root / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER
    saved = path.read_bytes()
    made = statement(ctx)
    delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    path.unlink()
    path.write_bytes(saved)                                         # "restored"
    restored = deletion_identity(ctx.root)
    assert restored[0] == old[0]
    if restored[1:] == old[1:]:
        pytest.skip("this file system gave the restored file the old inode; the procedure (--repair) is what holds")
    assert restored != old


# -- writes that end with a rename are synchronised --------------------------------------------------------

def test_a_manifest_and_a_text_version_survive_a_power_failure(ctx, monkeypatch):
    synced = []
    monkeypatch.setattr(scopes, "fsync_directory", lambda d: synced.append(Path(d)))
    monkeypatch.setattr(knowledge_store, "_fsync_directory", lambda d: synced.append(Path(d)))
    WorkspaceRegistry(ctx.root).set_protection("alpha", "keine_externe_ki", actor=ACTOR)
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    assert ctx.directory in synced
    assert ctx.directory / "wissen" / "texte" in synced


# -- L22: files of a kind the content contract does not know ------------------------------------------

@pytest.mark.parametrize("place", ["fremd.bin", "workspaces/{ws}/wissen/notiz.txt", "ausgaben/x.tmp",
                                   "deletions/alt.json.bak", "workspaces/{ws}/modell-laeufe/zettel.txt"])
def test_l22_a_file_of_an_unknown_kind_keeps_the_deletion_open_and_is_reported(ctx, capsys, place):
    made = statement(ctx)
    stray = ctx.root / place.format(ws=ctx.directory.name)
    stray.parent.mkdir(parents=True, exist_ok=True)
    stray.write_text(f"irgendetwas, vielleicht {MARKER}")
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert not result.complete and "not checked" in json.dumps(result.as_dict())
    assert stray.read_text().startswith("irgendetwas")                 # named, never removed
    assert acquisition_cli.main(["originals", "verify", "--actor", ACTOR, "--store", str(ctx.root),
                                 "--workspace", "alpha"]) == acquisition_cli.INTEGRITY
    assert f"UNKNOWN {stray.relative_to(ctx.root)}" in capsys.readouterr().out
    stray.unlink()
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]


# -- L1, L18: a stop at every relevant point, then purge-derived, then no byte of the wording anywhere ----------

def _everywhere(ctx):
    """The original's wording in the original, its text version, a verbatim claim, the claim index and an
    ended staging (what a deletion has to reach in AP2; proofs of model runs are AP3)."""
    from open_intelligence.data import output
    made = statement(ctx)
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    knowledge.rebuild_claim_index()
    stage = output.Staging(ctx)
    (stage.path / "index.html").write_text(f"<p>{MARKER}</p>", encoding="utf-8")
    import fcntl
    fcntl.flock(stage._lock, fcntl.LOCK_UN)
    os.close(stage._lock)
    stage._lock = None
    assert len(holding(ctx.root, MARKER)) >= 4
    return made


def _stop_once(monkeypatch, owner, name):
    real, done = getattr(owner, name), []

    def stopping(*args, **kwargs):
        if not done:
            done.append(True)
            raise KeyboardInterrupt(f"the process ends at {name}")
        return real(*args, **kwargs)
    monkeypatch.setattr(owner, name, stopping)
    return done


STOPS = {
    "after the journal entry, before the new identifier": (deletion, "renew_deletion_identity"),
    "after the commit of the original's deletion, before its file is removed":
        ("open_intelligence.data.original_store.OriginalStore", "remove_unreferenced"),
    "after the block is committed, before the text file is removed": (KnowledgeStore, "_text_users"),
    "after the text file is removed, before the step is recorded": (deletion, "_mark"),
    "while the free texts are erased": (KnowledgeStore, "_erase_wording"),
    "while the claim index is emptied": ("open_intelligence.data.claim_index.ClaimIndex", "clear"),
    "after the knowledge layer, before the entity store (L18)": (deletion, "_graph"),
    "while the staging of outputs is removed": (deletion, "_staging"),
}


@pytest.mark.parametrize("stop", sorted(STOPS))
def test_l1_a_deletion_stopped_at_any_point_is_finished_by_purge_derived_and_leaves_no_wording(ctx, monkeypatch,
                                                                                                 stop):
    import importlib
    made = _everywhere(ctx)
    owner, name = STOPS[stop]
    if isinstance(owner, str):
        module, cls = owner.rsplit(".", 1)
        owner = getattr(importlib.import_module(module), cls)
    done = _stop_once(monkeypatch, owner, name)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert done, f"{stop}: the point was not reached"
    monkeypatch.undo()
    assert len(pending(ctx.root)) == 1
    results = purge_pending(ctx, AUTH, actor=ACTOR)
    if stop.startswith("after the journal entry"):
        # stopped before the original was deleted: nothing was deleted, and purge-derived says so and removes the
        # entry; the operator deletes it again, which then runs through
        assert "still stored" in json.dumps(results[0].as_dict()) and pending(ctx.root) == []
        assert delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR).complete
    else:
        assert [r.complete for r in results] == [True], [r.as_dict() for r in results]
    assert pending(ctx.root) == []
    assert holding(ctx.root, MARKER) == [], f"{stop}: the wording stays in these files"
    assert purge_pending(ctx, AUTH, actor=ACTOR) == []           # and a further run finds nothing to do


def test_l18_a_public_original_stopped_between_two_workspaces_is_finished_in_both(tmp_path, monkeypatch):
    from open_intelligence.acquisition import sources
    from open_intelligence.data.original_store import OriginalRecord
    from open_intelligence.acquisition.common import public_restrictions
    root = tmp_path / "store"
    for name in ("alpha", "beta"):
        WorkspaceRegistry(root).create(name, actor=ACTOR, purpose="K2", protection="standard")
    public = cli_common.context(str(root), None)
    provider = sorted(sources.PUBLIC_PROVIDERS)[0]
    made = public.originals().put(OriginalRecord(f"Bericht. {MARKER}. Ende.".encode(), provider, "document", "p.txt",
                                                 "https://example.test/p", "https://example.test/p",
                                                 "2026-11-30T10:00:00+00:00", "text/plain", 200, {}),
                                  restrictions=public_restrictions(), authority=AUTH).retrieval
    for name in ("alpha", "beta"):
        KnowledgeStore(cli_common.context(str(root), name), AUTH).add_verbatim_claim(
            sha256=made.sha256, quote=MARKER, actor=ACTOR)
    assert len(holding(root, MARKER)) >= 3
    real, calls = deletion._clean, []

    def stop_at_the_second(*args, **kwargs):
        calls.append(args[0].label)
        if len(calls) == 2:
            raise KeyboardInterrupt("the process ends between two scopes")
        return real(*args, **kwargs)
    monkeypatch.setattr(deletion, "_clean", stop_at_the_second)
    with pytest.raises(KeyboardInterrupt):
        delete_original(public, AUTH, made.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    [entry] = pending(root)
    assert any(step.startswith("scope ") for step in entry["steps"])            # the first scope was recorded
    assert [r.complete for r in purge_pending(public, AUTH, actor=ACTOR)] == [True]
    assert holding(root, MARKER) == []


# -- R4: the renewal of a continued deletion is bound to its journal entry --------------------------------------

def _stopped(ctx, text, monkeypatch):
    made = statement(ctx, text=text, name=f"{uuid.uuid4().hex}.txt")
    monkeypatch.setattr(deletion, "_temporaries", lambda c: (_ for _ in ()).throw(OSError("simulated")))
    assert not delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR).complete
    monkeypatch.undo()
    return made


def test_r4_continuing_deletions_writes_the_new_identifier_into_every_entry_first(ctx, monkeypatch):
    for n in range(2):                                         # two deletions open at once
        _stopped(ctx, f"{MARKER} {n}", monkeypatch)
    seen = {e["identifier"] for e in pending(ctx.root)}
    real = scopes.renew_deletion_identity
    order = []

    def renew(root, identifier=None):
        order.append(("file", identifier, sorted(e["identifier"] for e in pending(root))))
        return real(root, identifier)
    monkeypatch.setattr(deletion, "renew_deletion_identity", renew)
    monkeypatch.setattr(deletion, "_temporaries", lambda c: (_ for _ in ()).throw(OSError("still failing")))
    purge_pending(ctx, AUTH, actor=ACTOR)                      # both continued, both still open
    monkeypatch.undo()
    [(_, written, in_entries)] = order
    assert in_entries == [written, written], "the entries did not name the identifier before the file did"
    assert written not in seen and deletion_identity(ctx.root)[0] == written
    assert {e["identifier"] for e in pending(ctx.root)} == {written}


def test_r4_a_run_stopped_between_the_entries_and_the_file_never_brings_back_an_identifier(ctx, monkeypatch):
    _stopped(ctx, MARKER, monkeypatch)
    history = {deletion_identity(ctx.root)[0], *(e["identifier"] for e in pending(ctx.root))}
    real = scopes.renew_deletion_identity
    stops = []

    def stop(root, identifier=None):
        stops.append(identifier)
        raise KeyboardInterrupt("the process ends after the entries, before the file")
    for _ in range(3):                                         # repeated stops
        monkeypatch.setattr(deletion, "renew_deletion_identity", stop)
        with pytest.raises(KeyboardInterrupt):
            purge_pending(ctx, AUTH, actor=ACTOR)
        monkeypatch.undo()
        [entry] = pending(ctx.root)
        assert entry["identifier"] == stops[-1] and stops[-1] not in history
        history.add(stops[-1])
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    assert deletion_identity(ctx.root)[0] not in history


def test_r4_purge_derived_of_one_deletion_binds_only_its_own_entry(ctx, monkeypatch):
    first = _stopped(ctx, f"{MARKER} 1", monkeypatch)
    _stopped(ctx, f"{MARKER} 2", monkeypatch)
    before = {e["retrieval_id"]: e["identifier"] for e in pending(ctx.root)}
    deletion.purge_derived(ctx, AUTH, retrieval_id=first.retrieval_id, actor=ACTOR)
    after = {e["retrieval_id"]: e["identifier"] for e in pending(ctx.root)}
    assert first.retrieval_id not in after                     # finished
    [(other, identifier)] = after.items()
    assert identifier == before[other]                         # the other entry is untouched
    assert deletion_identity(ctx.root)[0] not in before.values()


# -- R3: a removal whose synchronisation failed is made durable by the next run ---------------------------------

def _r3_store(ctx):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    KnowledgeStore(ctx, AUTH).rebuild_claim_index()
    ctx.analyses_dir.mkdir(parents=True, exist_ok=True)
    (ctx.analyses_dir / f".x.json.{uuid.uuid4().hex}.tmp").write_text(MARKER)
    (ctx.analyses_dir / "analyse.json").write_text(json.dumps({"source": {"sha256": made.sha256}, "t": MARKER}))
    report = ctx.directory / "reports" / "20261130T120000Z-frage"
    report.mkdir(parents=True)
    (report / "report.json").write_text(json.dumps({"passages": [{"sha256": made.sha256}]}))
    return made


def _directories(ctx, made):
    return {"text versions": ("knowledge", ctx.directory / "wissen" / "texte"),
            "analyses": ("scope", ctx.analyses_dir),
            "reports": ("scope", ctx.directory / "reports"),
            "objects": ("objects", ctx.originals()._object_path(made.sha256).parent),
            "claim index": ("scope", ctx.claim_index().path.parent),
            "journal": ("journal", ctx.root / "deletions")}


@pytest.mark.parametrize("place", ["text versions", "analyses", "reports", "objects", "claim index", "journal"])
def test_r3_a_removal_whose_fsync_failed_is_synchronised_again_when_the_deletion_is_continued(ctx, monkeypatch,
                                                                                               place):
    from open_intelligence.data import claim_index, original_store
    made = _r3_store(ctx)
    kind, directory = _directories(ctx, made)[place]
    targets = {"knowledge": [(knowledge_store, "_fsync_directory")],
               "scope": [(deletion, "fsync_directory"), (claim_index.scopes, "fsync_directory")],
               "objects": [(original_store.OriginalStore, "_fsync_dir")],
               "journal": [(deletion, "_fsync_dir")]}[kind]
    synced, failed = [], []
    journal = ctx.root / "deletions"

    def removed_already(path):        # the journal is synchronised after writing too; fail the one after removal
        return place != "journal" or not any(journal.glob("*.json"))

    def spy(real, fail):
        def call(path):
            path = Path(path)
            synced.append(path)
            if fail and path == directory and not failed and removed_already(path):
                failed.append(path)
                raise OSError(5, "simulated: the removal is done, its synchronisation fails")
            return real(path)
        return staticmethod(call) if kind == "objects" else call
    for owner, name in targets:
        monkeypatch.setattr(owner, name, spy(getattr(owner, name), fail=True))
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    assert failed == [directory], f"{place}: no synchronisation of {directory} was attempted"
    after_failure = synced[synced.index(directory) + 1:]
    if result.complete:
        # the same run synchronised the directory again in a later step (the original's file: the deletion and
        # its cleanup both do it); it is complete only because that later synchronisation succeeded
        assert directory in after_failure, f"{place}: reported complete without a durable removal"
    else:
        assert len(pending(ctx.root)) == 1
        monkeypatch.undo()
        synced.clear()
        for owner, name in targets:
            monkeypatch.setattr(owner, name, spy(getattr(owner, name), fail=False))
        assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
        assert directory in synced, f"{place}: the continued deletion did not synchronise {directory} again"
    monkeypatch.undo()
    assert pending(ctx.root) == [] and holding(ctx.root, MARKER) == []


# -- the end of the journal entry: its removal not durable, and a second failure -----------------------------

def test_r3_a_journal_entry_whose_removal_is_not_durable_is_written_back_durably_and_settled_later(ctx, monkeypatch):
    made = statement(ctx)
    journal = ctx.root / "deletions"
    real, calls = deletion._fsync_dir, []

    def fsync(directory):
        calls.append((Path(directory), sorted(p.name for p in Path(directory).glob("*.json"))))
        if Path(directory) == journal and not list(journal.glob("*.json")) and \
                not any(c[0] == journal and not c[1] for c in calls[:-1]):
            raise OSError(5, "simulated: the entry is removed, its removal not synchronised")
        return real(directory)
    monkeypatch.setattr(deletion, "_fsync_dir", fsync)
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert not result.complete and "journal" in json.dumps(result.as_dict())
    [entry] = pending(ctx.root)                                  # written back
    assert entry["retrieval_id"] == made.retrieval_id
    restored = [c for c in calls if c[0] == journal and c[1] == [f"{made.retrieval_id}.json"]]
    assert restored, "the entry was written back without synchronising the journal folder"
    assert [r.complete for r in purge_pending(ctx, AUTH, actor=ACTOR)] == [True]
    assert pending(ctx.root) == [] and holding(ctx.root, MARKER) == []


def test_r3_when_writing_the_entry_back_fails_too_the_deletion_says_so_and_no_content_is_at_stake(ctx, monkeypatch):
    made = statement(ctx)
    KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=ACTOR)
    journal = ctx.root / "deletions"
    real_sync, real_write = deletion._fsync_dir, deletion._write_entry

    def fsync(directory):
        if Path(directory) == journal and not list(journal.glob("*.json")):
            raise OSError(5, "simulated: removal not synchronised")
        return real_sync(directory)
    settling = {"now": False}
    real_settle = deletion._settle

    def settle(root, retrieval_id):
        settling["now"] = True
        return real_settle(root, retrieval_id)

    def write_entry(directory, entry):
        if settling["now"]:
            raise OSError(28, "simulated: no space left")
        return real_write(directory, entry)
    monkeypatch.setattr(deletion, "_fsync_dir", fsync)
    monkeypatch.setattr(deletion, "_settle", settle)
    monkeypatch.setattr(deletion, "_write_entry", write_entry)
    result = delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert not result.complete
    said = json.dumps(result.as_dict())
    assert "putting it back failed too" in said and "Every step of this deletion was proven" in said
    assert holding(ctx.root, MARKER) == []                      # every step had been proven: nothing is left
    assert pending(ctx.root) == [] and purge_pending(ctx, AUTH, actor=ACTOR) == []

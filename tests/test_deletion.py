"""Deleting an original cleans every store derived from it in every affected workspace (#163, ADR-040/061).

Covered here, each against the stores' real contents (database dumps, files):
- every store: document index (chunks, full-text index, embeddings), knowledge layer (text versions, quotes,
  snapshots, review notes, repeated wording in claims, articles, comments and export records; verbatim claims
  with their source reference), entity store, stored reports, analysis results; the tombstone keeps no content;
- identical bytes elsewhere: only a permitted copy in the same partition backs derived content;
- no silent partial cleanup: a failure in any one step is reported, the deletion stays pending in its journal
  and ``originals purge-derived --confirm`` finishes it, also after the process stopped halfway;
- nothing of a deleted original is reachable while its cleanup is incomplete;
- a write that was running while the original was deleted does not store it again.
"""

import json
import sqlite3

import pytest

from open_intelligence.acquisition import cli as acquisition_cli, deletion
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.deletion import delete_original, pending, purge_derived
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, StoreError
from open_intelligence.documents import service
from open_intelligence.documents.index import DocumentIndex
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph.store import EntityStore
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.reports import store as reports
from test_documents import no_network, process, root  # noqa: F401 - fixtures
from test_graph import SEC

ACTOR = "tester"
EVERYTHING = OperatorAuthority(ACTOR, "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")
QUOTE = "Devasini (collectively"
LONG_QUOTE = "Devasini (collectively, the \"Reporting"   # long enough to be searched for as repeated wording


def put_sec(root, workspace=None, content=None, restrictions=None):
    record = OriginalRecord(content or SEC.read_bytes(), "sec", "filing-document", "primary_doc.xml",
                            "https://www.sec.gov/x/primary_doc.xml", "https://www.sec.gov/x/primary_doc.xml",
                            "2026-10-24T12:00:00+00:00", "application/xml", 200, {})
    return context(root, workspace).originals().put(record, restrictions=restrictions or public_restrictions(),
                                                    authority=EVERYTHING).retrieval


def cli(*argv, root, workspace=None):
    return acquisition_cli.main(["originals", *argv, "--actor", ACTOR, "--store", str(root)]
                                + (["--workspace", workspace] if workspace else []))


def dump(path) -> str:
    with sqlite3.connect(path) as db:
        return "\n".join(db.iterdump())


def derived_in(root, workspace, sha256) -> dict:
    """Every place a scope may still hold content of the original, read from the stores themselves."""
    ctx = context(root, workspace)
    found = {}
    knowledge = ctx.directory / "wissen.sqlite3"
    if knowledge.is_file():
        texts_dir = ctx.directory / "wissen" / "texte"
        files = [p.read_text() for p in texts_dir.glob("*.txt")] if texts_dir.is_dir() else []
        found["knowledge"] = "Devasini" in dump(knowledge) or any("Devasini" in f for f in files)
    if ctx.graph_path.is_file():
        found["graph"] = any(sha256 in json.dumps(row) for row in EntityStore(
            ctx.graph_path, scope=ctx.scope).dump()["assertions"])
    index = ctx.document_index()
    if index.exists():
        content = dump(index.path)
        found["index"] = sha256 in content and "Devasini" in content  # chunks, FTS, embeddings
    found["analyses"] = ctx.analyses_dir.is_dir() and any(sha256 in p.read_text()
                                                         for p in ctx.analyses_dir.glob("*.json"))
    return found


def clean(root, workspace, sha256) -> bool:
    return not any(derived_in(root, workspace, sha256).values())


def use_everywhere(root, original):
    """Derived data in the public area (index, graph, analysis) and in workspace alpha (index, knowledge with
    a person's claim, a verbatim claim and an article that repeats the quote without citing anything)."""
    process(root, original.retrieval_id)
    process(root, original.retrieval_id, "alpha")
    assert graph_cli.main(["import", original.retrieval_id, "--actor", ACTOR, "--store", str(root)]) == 0
    analyses = context(root, None).analyses_dir
    analyses.mkdir(parents=True, exist_ok=True)
    (analyses / "analyse.json").write_text(json.dumps({"source": {"sha256": original.sha256}, "findings": [
        {"quote": "Devasini"}]}))
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim(f"Er nennt {LONG_QUOTE}.", kind="quellenaussage", rendering="sinngemaess",
                                actor=ACTOR)
    assert knowledge.add_quote(claim, sha256=original.sha256, quote=LONG_QUOTE, actor=ACTOR)["status"] == "verified"
    knowledge.assess(claim, decision="confirmed", note=f"steht so: {LONG_QUOTE}", actor=ACTOR, state=2)
    verbatim = knowledge.add_verbatim_claim(sha256=original.sha256, quote=LONG_QUOTE, actor=ACTOR)["claim"]
    paraphrase = knowledge.add_claim("Der Bericht nennt die berichtenden Personen.", kind="quellenaussage",
                                     rendering="zusammenfassung", actor=ACTOR)
    knowledge.add_quote(paraphrase, sha256=original.sha256, quote=QUOTE, actor=ACTOR)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor=ACTOR)
    articles.save("bericht", f"# Bericht\n\nLaut Akte: {LONG_QUOTE} usw. {{: .einordnung}}\n", actor=ACTOR, basis=0)
    articles.comment("bericht", f"Zitat prüfen: {LONG_QUOTE}", actor=ACTOR, basis=1)
    return {"claim": claim, "verbatim": verbatim, "paraphrase": paraphrase, "articles": articles}


# -- 1. completeness ----------------------------------------------------------------------------------

def test_deleting_a_public_original_cleans_every_derived_store_in_every_workspace(root, capsys):
    original = put_sec(root)
    made = use_everywhere(root, original)
    assert derived_in(root, None, original.sha256) == {"graph": True, "index": True, "analyses": True}
    assert derived_in(root, "alpha", original.sha256) == {"knowledge": True, "index": True, "analyses": False}
    capsys.readouterr()
    assert cli("delete", original.retrieval_id, "--confirm", "--json", root=root) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["complete"] and report["bytes_removed"] and report["errors"] == []
    assert len(report["scopes"]) == 3  # the public area and both workspaces were checked
    assert "backups" in " ".join(report["not_covered"])
    for workspace in (None, "alpha", "beta"):
        assert clean(root, workspace, original.sha256), workspace
    assert pending(root) == []
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    assert knowledge.status(made["claim"])["quote"] == "none"  # the person's claim stays, without the wording
    assert knowledge.claim(made["claim"])["text"] is None  # hidden until a person releases its text
    # Not deleted (documented limit, docs/plan.md security strand): a paraphrase in a person's own words stays
    # stored, hidden; only its quoted wording was replaced.
    with knowledge._db() as db:
        kept = db.execute("SELECT text FROM claims WHERE id = ?", (made["paraphrase"],)).fetchone()[0]
    assert kept == "Der Bericht nennt die berichtenden Personen."
    assert knowledge.claim(made["paraphrase"])["text"] is None
    assert any("own words" in line for line in report["kept"])
    # a finished deletion is no longer pending: repeating it is refused, nothing changes
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.NOTHING
    with pytest.raises(StoreError, match="no pending deletion"):
        purge_derived(context(root, None), EVERYTHING, retrieval_id=original.retrieval_id, actor=ACTOR)


def test_repeated_wording_is_erased_and_verbatim_claims_go_with_their_source_reference(root):
    original = put_sec(root)
    made = use_everywhere(root, original)
    articles = made["articles"]
    knowledge = articles.k
    with knowledge._db() as db:
        attribution = db.execute("SELECT attribution FROM claims WHERE id = ?", (made["verbatim"],)).fetchone()[0]
    assert attribution and "primary_doc.xml" in attribution
    delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    content = dump(knowledge.path)
    assert "Devasini" not in content and "primary_doc.xml" not in content  # no wording, no document name
    version = articles.version("bericht")
    assert "Devasini" not in (version["body"] or "") and "[gelöscht]" in version["body"]
    assert knowledge.claim(made["verbatim"])["hidden"] == "deleted"
    # the changed article must be looked at again: its passage reviews and approvals no longer hold
    assert any(p["code"] == "not_reviewed" for p in articles.problems("bericht"))
    # the tombstone names what happened with a ground code, never content
    with knowledge._db() as db:
        blocks = db.execute("SELECT target_kind, mode, reason FROM blocks").fetchall()
    assert ("claim", "deleted", "source_withdrawn") in [tuple(b) for b in blocks]


def test_a_report_on_another_original_is_kept(root):
    original, other = put_sec(root), put_sec(root, content=SEC.read_bytes() + b"\n<!-- andere Fassung -->")
    base = reports.directory(context(root, None))
    for name, retrieval in (("geloescht", original), ("bleibt", other)):
        (base / name).mkdir(parents=True)
        (base / name / "report.json").write_text(json.dumps({"passages": [{"sha256": retrieval.sha256, "captures": [
            service._capture(retrieval)]}]}))
    narrowed = put_sec(root, content=SEC.read_bytes() + b"\n<!-- dritte Fassung -->", restrictions=SourceRestrictions(
        "open-source-research", frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE})))
    (base / "anderer-grund").mkdir()  # fails its own check (no REFERENCE), but has nothing to do with this deletion
    (base / "anderer-grund" / "report.json").write_text(json.dumps({"passages": [
        {"sha256": narrowed.sha256, "captures": [service._capture(narrowed)]}]}))
    done = delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    assert done.complete and [s.reports for s in done.scopes][0] == ["geloescht"]
    assert sorted(p.name for p in base.iterdir()) == ["anderer-grund", "bleibt"]


# -- 2. identical bytes and their permissions ----------------------------------------------------------

def test_a_workspace_deletion_is_not_backed_by_a_public_copy(root):
    public = put_sec(root)
    mine = put_sec(root, "alpha")
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    knowledge.add_quote(claim, sha256=mine.sha256, quote=QUOTE, actor=ACTOR)
    process(root, mine.retrieval_id, "alpha")
    done = delete_original(context(root, "alpha"), EVERYTHING, mine.retrieval_id, actor=ACTOR)
    assert done.complete and not done.scopes[0].still_stored  # the public copy does not count for alpha's deletion
    assert not derived_in(root, "alpha", mine.sha256)["knowledge"]
    assert context(root, None).originals().list(authority=EVERYTHING, sha256=public.sha256)  # untouched


def test_a_public_deletion_keeps_what_a_workspace_copy_backs(root):
    public = put_sec(root)
    own = put_sec(root, "beta")
    knowledge = KnowledgeStore(context(root, "beta"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    knowledge.add_quote(claim, sha256=own.sha256, quote=QUOTE, actor=ACTOR)
    done = delete_original(context(root, None), EVERYTHING, public.retrieval_id, actor=ACTOR)
    beta = next(s for s in done.scopes if "beta" in s.scope)
    assert done.complete and beta.still_stored and derived_in(root, "beta", own.sha256)["knowledge"]
    assert knowledge.status(claim)["quote"] == "verified"


def test_a_copy_that_does_not_permit_processing_backs_nothing(root):
    first = put_sec(root, "alpha")
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    knowledge.add_quote(claim, sha256=first.sha256, quote=QUOTE, actor=ACTOR)
    narrow = put_sec(root, "alpha", restrictions=SourceRestrictions(
        "open-source-research", frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE})))
    assert narrow.sha256 == first.sha256 and narrow.retrieval_id != first.retrieval_id
    done = delete_original(context(root, "alpha"), EVERYTHING, first.retrieval_id, actor=ACTOR)
    assert done.complete and not done.scopes[0].still_stored
    assert not derived_in(root, "alpha", first.sha256)["knowledge"]


def test_a_permitted_copy_in_the_same_partition_keeps_the_evidence(root):
    first = put_sec(root)
    made = use_everywhere(root, first)
    second = put_sec(root, content=SEC.read_bytes())  # the same bytes retrieved again
    done = delete_original(context(root, None), EVERYTHING, first.retrieval_id, actor=ACTOR)
    assert done.complete and not done.bytes_removed and all(s.still_stored for s in done.scopes)
    assert made["articles"].k.status(made["claim"])["quote"] == "verified"
    third = delete_original(context(root, None), EVERYTHING, second.retrieval_id, actor=ACTOR)
    assert third.complete and third.bytes_removed
    assert clean(root, None, first.sha256) and clean(root, "alpha", first.sha256)


# -- 3. failures, a stopped process, a restart ------------------------------------------------------

STEPS = [("document index", DocumentIndex, "remove_capture"), ("knowledge", KnowledgeStore, "prune"),
         ("entity store", EntityStore, "forget_capture"), ("reports", reports, "prune"),
         ("analyses", deletion, "_analyses"), ("case members", deletion, "_case_members"),
         ("original store", deletion, "_backed")]


@pytest.mark.parametrize("step, owner, name", STEPS, ids=[s[0] for s in STEPS])
def test_a_failure_in_any_step_is_reported_and_finished_later(root, capsys, monkeypatch, step, owner, name):
    original = put_sec(root)
    use_everywhere(root, original)

    def broken(*args, **kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(owner, name, broken)
    capsys.readouterr()
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    err = capsys.readouterr().err
    assert f"NOT CLEANED" in err and step in err and "disk full" in err and "purge-derived --confirm" in err
    assert [e["retrieval_id"] for e in pending(root)] == [original.retrieval_id]  # it stays pending
    assert cli("list", root=root) in (0, 1) and "not completely cleaned" in capsys.readouterr().err
    monkeypatch.undo()
    assert cli("purge-derived", "--confirm", root=root) == 0
    assert pending(root) == [] and all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.NOTHING  # nothing left to do


def test_a_process_that_stops_halfway_is_finished_after_a_restart(root, monkeypatch):
    original = put_sec(root)
    use_everywhere(root, original)

    def stop(*args, **kwargs):
        raise KeyboardInterrupt  # the process ends after the original was deleted, before any cleanup
    monkeypatch.setattr(deletion, "_clean", stop)
    with pytest.raises(KeyboardInterrupt):
        delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert not context(root, None).originals().list(authority=EVERYTHING, sha256=original.sha256)
    assert [e["sha256"] for e in pending(root)] == [original.sha256]
    # a new process: nothing is kept in memory, only the journal
    assert cli("purge-derived", "--confirm", root=root) == 0
    assert pending(root) == [] and all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))


def test_a_failed_deletion_of_the_original_leaves_nothing_pending(root, monkeypatch):
    original = put_sec(root)
    use_everywhere(root, original)

    def refuse(*args, **kwargs):
        raise StoreError("restricted", "deleting not permitted")
    monkeypatch.setattr(type(context(root, None).originals()), "delete", refuse)
    with pytest.raises(StoreError):
        delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    assert pending(root) == []
    assert derived_in(root, "alpha", original.sha256)["knowledge"]  # its derived data rests on it legitimately
    with pytest.raises(StoreError, match="no pending deletion"):  # nothing typed by hand reaches the cleanup
        purge_derived(context(root, None), EVERYTHING, retrieval_id=original.retrieval_id, actor=ACTOR)
    assert derived_in(root, "alpha", original.sha256)["knowledge"]


def test_nothing_is_reachable_while_the_cleanup_is_incomplete(root, monkeypatch, capsys):
    original = put_sec(root)
    made = use_everywhere(root, original)
    for owner, name in ((DocumentIndex, "remove_capture"), (KnowledgeStore, "prune"),
                        (EntityStore, "forget_capture")):
        monkeypatch.setattr(owner, name, lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    monkeypatch.undo()
    capsys.readouterr()
    for workspace in (None, "alpha"):  # search withholds what is still indexed
        assert service.search(context(root, workspace), "Devasini", authority=EVERYTHING)["results"] == []
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    assert knowledge.claim(made["claim"])["text"] is None and not knowledge.status(made["claim"])["usable"]
    assert knowledge.claim(made["verbatim"])["text"] is None
    assert made["articles"].version("bericht")["hidden_passages"]  # the article repeating it is hidden
    assert graph_cli.main(["show", "Devasini", "--actor", ACTOR, "--store", str(root)]) == 2  # not disclosed


def test_an_invalid_workspace_folder_is_reported_not_skipped(root, capsys):
    original = put_sec(root)
    (root / "workspaces" / "kein-bereich").mkdir(parents=True)
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    assert "kein-bereich" in capsys.readouterr().err
    assert pending(root)


def test_nothing_is_deleted_without_the_authority_the_cleanup_needs(root):
    original = put_sec(root)
    without_process = OperatorAuthority(ACTOR, "open-source-research",
                                        frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE}), "test")
    with pytest.raises(StoreError):
        delete_original(context(root, None), without_process, original.retrieval_id, actor=ACTOR)
    assert context(root, None).originals().list(authority=EVERYTHING, sha256=original.sha256)  # still stored
    assert pending(root) == []
    with pytest.raises(StoreError):
        purge_derived(context(root, None), without_process, retrieval_id=original.retrieval_id, actor=ACTOR)


# -- 4. writes that run while the original is deleted ----------------------------------------------

def test_an_indexing_run_does_not_store_a_document_deleted_meanwhile(root, monkeypatch):
    original = put_sec(root)
    real = service.extract

    def extract_and_delete(*args, **kwargs):
        result = real(*args, **kwargs)
        delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
        return result
    monkeypatch.setattr(service, "extract", extract_and_delete)
    outcome = process(root, original.retrieval_id)
    assert outcome.status == "refused" and "deleted while it was processed" in outcome.message
    assert clean(root, None, original.sha256)


def test_evidence_from_an_original_deleted_while_it_was_read_is_not_kept(root, monkeypatch):
    original = put_sec(root, "alpha")
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    real = texts.extract

    def extract_and_delete(*args, **kwargs):
        result = real(*args, **kwargs)
        delete_original(context(root, "alpha"), EVERYTHING, original.retrieval_id, actor=ACTOR)
        return result
    monkeypatch.setattr(texts, "extract", extract_and_delete)
    with pytest.raises(KnowledgeError, match="deleted while its text was read"):
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor=ACTOR)
    assert not derived_in(root, "alpha", original.sha256)["knowledge"]
    assert knowledge.status(claim)["quote"] == "none"


def test_a_graph_import_does_not_keep_an_original_deleted_meanwhile(root, monkeypatch, capsys):
    original = put_sec(root)
    real = graph_cli._read

    def read_then_delete(*args, **kwargs):  # the original is deleted after it was read, before the import writes
        result = real(*args, **kwargs)
        delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
        return result
    monkeypatch.setattr(graph_cli, "_read", read_then_delete)
    assert graph_cli.main(["import", original.retrieval_id, "--actor", ACTOR, "--store", str(root)]) == \
        acquisition_cli.FAILED
    assert "deleted while it was imported" in capsys.readouterr().err
    assert clean(root, None, original.sha256)


def test_an_analysis_result_of_an_original_deleted_meanwhile_is_not_kept(root):
    from open_intelligence.ai import cli as ai_cli
    original = put_sec(root)
    ctx = context(root, None)
    path = ctx.analyses_dir / "a.json"
    record = {"source": {"retrieval_id": original.retrieval_id, "sha256": original.sha256}, "findings": []}
    assert ai_cli._save(path, record, ctx, original, EVERYTHING) and path.exists()
    delete_original(ctx, EVERYTHING, original.retrieval_id, actor=ACTOR)
    assert not path.exists()  # the deletion removed it
    assert ai_cli._save(path, record, ctx, original, EVERYTHING) is False and not path.exists()  # not rewritten


# -- findings of the independent review (#166) ---------------------------------------------------

def object_file(root, workspace, sha256):
    store = context(root, workspace).originals()
    return store._object_path(sha256)


@pytest.mark.parametrize("stop", [OSError("Datei belegt"), KeyboardInterrupt()], ids=["unlink fails", "process stops"])
def test_an_object_file_left_behind_by_an_interrupted_delete_is_removed_later(root, monkeypatch, capsys, stop):
    """1: OriginalStore.delete commits before it removes the object file."""
    original = put_sec(root)
    use_everywhere(root, original)
    store_type = type(context(root, None).originals())
    real = store_type.remove_unreferenced
    calls = []

    def interrupted(self, sha256):
        calls.append(sha256)
        if len(calls) == 1:
            raise stop
        return real(self, sha256)
    monkeypatch.setattr(store_type, "remove_unreferenced", interrupted)
    if isinstance(stop, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    else:
        done = delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
        assert done.complete  # the file step is retried at once inside the cleanup
    monkeypatch.undo()
    if isinstance(stop, KeyboardInterrupt):
        assert object_file(root, None, original.sha256).exists()  # left behind, but recorded in the journal
        assert [e["retrieval_id"] for e in pending(root)] == [original.retrieval_id]
        assert cli("purge-derived", "--confirm", root=root) == 0
    assert not object_file(root, None, original.sha256).exists() and pending(root) == []
    assert all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))


def test_purge_derived_runs_only_for_a_deletion_the_journal_records(root, capsys):
    """2: retrieval id, SHA-256 and scope typed by hand never start a cleanup."""
    original = put_sec(root)
    made = use_everywhere(root, original)
    fake = "0" * 32
    assert cli("purge-derived", fake, "--confirm", root=root) == 2
    assert "no pending deletion" in capsys.readouterr().err
    # a journal entry for an original that is still stored (written by hand or left by a failed delete)
    journal = root / "deletions"
    journal.mkdir(exist_ok=True)
    (journal / f"{original.retrieval_id}.json").write_text(json.dumps({
        "retrieval_id": original.retrieval_id, "sha256": original.sha256, "scope": "public", "at": "x", "actor": "x"}))
    assert cli("purge-derived", original.retrieval_id, "--sha256", "f" * 64, "--confirm", root=root) == 2
    assert "does not match" in capsys.readouterr().err
    assert cli("purge-derived", original.retrieval_id, "--confirm", root=root, workspace="alpha") == 2
    assert "another scope" in capsys.readouterr().err
    assert cli("purge-derived", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    assert "still stored" in capsys.readouterr().err and pending(root) == []
    assert derived_in(root, "alpha", original.sha256)["knowledge"]  # nothing of the stored original was touched
    assert made["articles"].k.status(made["claim"])["quote"] == "verified"


def test_a_copy_the_current_source_rules_refuse_backs_nothing(root, monkeypatch):
    """3: the remaining copy is judged by the store's own check, including the source's current rules."""
    from open_intelligence.acquisition import sources
    first = put_sec(root, "alpha")
    put_sec(root, "alpha", content=SEC.read_bytes())  # a second retrieval of the same bytes, same restrictions
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    knowledge.add_quote(claim, sha256=first.sha256, quote=QUOTE, actor=ACTOR)
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PERSIST,
                                                                    Operation.DELETE}))  # no processing now
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    done = delete_original(context(root, "alpha"), EVERYTHING, first.retrieval_id, actor=ACTOR)
    assert done.complete and not done.scopes[0].still_stored
    assert not derived_in(root, "alpha", first.sha256)["knowledge"]


@pytest.mark.parametrize("broken", ["wissen.sqlite3", "graph.sqlite3", "documents.sqlite3", "index.sqlite3",
                                    "analyses"])
def test_a_defective_store_is_reported_and_the_others_are_cleaned(root, capsys, broken):
    """4, 8: real damaged stores in one workspace; nothing stops the cleanup of the rest, nothing is silent."""
    original = put_sec(root)
    use_everywhere(root, original)
    beta = context(root, "beta").directory
    target = beta / broken
    if broken == "analyses":
        (beta / "elsewhere").mkdir()
        target.symlink_to(beta / "elsewhere")
    else:
        target.write_bytes(b"this is not a database at all, but it is not empty either" * 20)
    capsys.readouterr()
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    assert "NOT CLEANED" in capsys.readouterr().err
    assert pending(root)
    assert clean(root, None, original.sha256) and clean(root, "alpha", original.sha256)
    target.unlink()
    assert cli("purge-derived", "--confirm", root=root) == 0 and pending(root) == []


def test_a_knowledge_store_that_refuses_the_authority_is_an_incomplete_cleanup(root, monkeypatch):
    """4: a refusal inside the knowledge layer is reported as an incomplete cleanup, never as done."""
    original = put_sec(root)
    use_everywhere(root, original)

    def refuse(self, *args, **kwargs):
        raise StoreError("denied", "operator authority does not permit PROCESS")
    monkeypatch.setattr(KnowledgeStore, "__init__", refuse)
    done = delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    alpha = next(s for s in done.scopes if "alpha" in s.scope)
    assert not done.complete and any("knowledge" in e and "denied" in e for e in alpha.errors)
    assert pending(root)


def test_copies_in_workspaces_with_different_protection_levels_are_kept_apart(root):
    """8: the same bytes in a strict and a standard workspace and in the public area."""
    from open_intelligence.data.scope import WorkspaceRegistry
    WorkspaceRegistry(root).create("streng", actor=ACTOR, purpose="open-source-research", protection="keine_externe_ki")
    public, strict_copy = put_sec(root), put_sec(root, "streng")
    strict = KnowledgeStore(context(root, "streng"), EVERYTHING)
    claim = strict.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    strict.add_quote(claim, sha256=strict_copy.sha256, quote=QUOTE, actor=ACTOR)
    done = delete_original(context(root, None), EVERYTHING, public.retrieval_id, actor=ACTOR)
    assert done.complete and next(s for s in done.scopes if "streng" in s.scope).still_stored
    assert strict.status(claim)["quote"] == "verified"  # backed by its own copy
    done = delete_original(context(root, "streng"), EVERYTHING, strict_copy.retrieval_id, actor=ACTOR)
    assert done.complete and not derived_in(root, "streng", strict_copy.sha256)["knowledge"]


def test_a_failed_verbatim_claim_leaves_no_text_version_of_an_original_deleted_meanwhile(root, monkeypatch):
    """5: the check sits where the text version is written, so every writing path has it."""
    original = put_sec(root, "alpha")
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    real = texts.extract

    def extract_and_delete(*args, **kwargs):
        result = real(*args, **kwargs)
        delete_original(context(root, "alpha"), EVERYTHING, original.retrieval_id, actor=ACTOR)
        return result
    monkeypatch.setattr(texts, "extract", extract_and_delete)
    with pytest.raises(KnowledgeError, match="deleted while"):
        knowledge.add_verbatim_claim(sha256=original.sha256, quote="steht nirgends im Text", actor=ACTOR)
    assert not derived_in(root, "alpha", original.sha256)["knowledge"]
    assert not list((context(root, "alpha").directory / "wissen" / "texte").glob("*.txt"))


def test_no_trace_of_the_text_is_left_inside_the_database_files(root):
    """6: logical deletion plus secure_delete and merged full-text segments: the raw bytes of every database
    file of the stores no longer contain the deleted text (copies outside the files are not covered)."""
    original = put_sec(root)
    use_everywhere(root, original)
    files = [root / "index.sqlite3", context(root, None).graph_path,
             context(root, "alpha").directory / "index.sqlite3", context(root, "alpha").directory / "wissen.sqlite3"]
    files += [context(root, None).document_index().path, context(root, "alpha").document_index().path]
    files = list(dict.fromkeys(f for f in files if f.is_file()))
    assert any(b"Devasini" in f.read_bytes() for f in files)
    delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    for path in files:
        assert b"Devasini" not in path.read_bytes(), path


# -- second review (#166): separate processes, crashes, the journal ---------------------------------

import multiprocessing  # noqa: E402
import time  # noqa: E402

SPAWN = multiprocessing.get_context("spawn")
import deletion_children  # noqa: E402  (spawned children import it by name)


def test_a_running_deletion_keeps_its_journal_while_another_process_resumes(root):
    original = put_sec(root)
    use_everywhere(root, original)
    deleted, go, done = SPAWN.Event(), SPAWN.Event(), SPAWN.Queue()
    deleting = SPAWN.Process(target=deletion_children._child_delete_paused,
                             args=(root, original.retrieval_id, deleted, go))
    deleting.start()
    assert deleted.wait(20)  # the original is gone, the cleanup has not run, the lock is held
    resuming = SPAWN.Process(target=deletion_children._child_purge, args=(root, done))
    resuming.start()
    time.sleep(1.0)
    assert resuming.is_alive()  # waits for the running deletion instead of taking its journal away
    assert [e["retrieval_id"] for e in pending(root)] == [original.retrieval_id]
    go.set()
    deleting.join(30)
    resuming.join(30)
    assert deleting.exitcode == 0 and resuming.exitcode == 0
    assert done.get(timeout=5) == []  # nothing was left for the second process
    assert pending(root) == [] and all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))


def test_storing_and_removing_the_same_bytes_in_two_processes_never_loses_a_referenced_file(root, monkeypatch):
    original = put_sec(root)
    store = context(root, None).originals()
    # 1) a removal holds the lock (file unlinked, not committed) while another process stores the same bytes
    monkeypatch.setattr(type(store), "remove_unreferenced", lambda self, sha: True)
    store.delete(original.retrieval_id, authority=EVERYTHING)  # rows gone, file left (as after a crash)
    monkeypatch.undo()
    inside, go = SPAWN.Event(), SPAWN.Event()
    remover = SPAWN.Process(target=deletion_children._child_slow_object,
                            args=(root, original.sha256, inside, go, "remove"))
    remover.start()
    assert inside.wait(20)
    go.set()  # release shortly after the parent's put started waiting on the store's write lock
    again = put_sec(root)
    remover.join(30)
    assert remover.exitcode == 0
    assert store.read(again.retrieval_id, authority=EVERYTHING)[1] == SEC.read_bytes()  # its file is there
    # 2) a put holds the lock (file found, reference not yet committed) while another removal runs
    monkeypatch.setattr(type(store), "remove_unreferenced", lambda self, sha: True)
    store.delete(again.retrieval_id, authority=EVERYTHING)
    monkeypatch.undo()
    inside, go = SPAWN.Event(), SPAWN.Event()
    storer = SPAWN.Process(target=deletion_children._child_slow_object,
                           args=(root, original.sha256, inside, go, "put", SEC.read_bytes()))
    storer.start()
    assert inside.wait(20)
    go.set()
    removed_now = store.remove_unreferenced(original.sha256)  # waits for the put's commit, then sees its row
    storer.join(30)
    assert storer.exitcode == 0 and removed_now is False
    (last,) = store.list(authority=EVERYTHING, sha256=original.sha256)
    assert store.read(last.retrieval_id, authority=EVERYTHING)[1] == SEC.read_bytes()


def test_a_process_that_dies_between_writing_and_committing_leaves_nothing_after_the_deletion(root):
    original = put_sec(root, "alpha")
    crashed = SPAWN.Process(target=deletion_children._child_quote_then_crash, args=(root, original.sha256))
    crashed.start()
    crashed.join(30)
    assert crashed.exitcode == 9
    texts_dir = context(root, "alpha").directory / "wissen" / "texte"
    assert list(texts_dir.glob("*.txt"))  # the text file was written, its row never committed
    reports.directory(context(root, None)).mkdir(parents=True)
    public = put_sec(root, content=SEC.read_bytes() + b"\n<!-- oeffentlich -->")
    record = {"passages": [{"sha256": public.sha256, "captures": [service._capture(public)]}]}
    report = SPAWN.Process(target=deletion_children._child_report_then_crash, args=(root, record))
    report.start()
    report.join(30)
    assert report.exitcode == 9 and (reports.directory(context(root, None)) / "abgebrochen" / "report.json").exists()
    assert delete_original(context(root, "alpha"), EVERYTHING, original.retrieval_id, actor=ACTOR).complete
    assert delete_original(context(root, None), EVERYTHING, public.retrieval_id, actor=ACTOR).complete
    assert not list(texts_dir.glob("*.txt")) and clean(root, "alpha", original.sha256)
    assert not (reports.directory(context(root, None)) / "abgebrochen").exists()


ENTRY = {"retrieval_id": "a" * 32, "sha256": "b" * 64, "scope": "public", "at": "2026-11-25", "actor": "x"}


@pytest.mark.parametrize("name, content", [
    ("broken", "{ not json"),
    ("wrong types", json.dumps({**ENTRY, "sha256": 5})),
    ("upper-case id", json.dumps({**ENTRY, "retrieval_id": "A" * 32})),
    ("short sha", json.dumps({**ENTRY, "sha256": "b" * 63})),
    ("bad scope", json.dumps({**ENTRY, "scope": "private:../../x"})),
    ("extra field", json.dumps({**ENTRY, "note": "x"})),
    ("other file name", json.dumps({**ENTRY, "retrieval_id": "c" * 32})),
])
def test_a_damaged_journal_entry_is_reported_and_starts_no_cleanup(root, capsys, name, content):
    original = put_sec(root)
    use_everywhere(root, original)
    journal = root / "deletions"
    journal.mkdir()
    (journal / f"{ENTRY['retrieval_id']}.json").write_text(content)
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED
    assert "cannot be read" in capsys.readouterr().err
    assert (journal / f"{ENTRY['retrieval_id']}.json").exists()  # kept for a person to look at
    assert derived_in(root, "alpha", original.sha256)["knowledge"]  # nothing was cleaned


def test_symbolic_links_in_the_journal_are_refused(root, capsys, tmp_path):
    journal = root / "deletions"
    journal.mkdir(parents=True)
    target = tmp_path / "elsewhere.json"
    target.write_text(json.dumps(ENTRY))
    (journal / f"{ENTRY['retrieval_id']}.json").symlink_to(target)
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED
    assert "not a regular file" in capsys.readouterr().err and target.exists()
    (journal / f"{ENTRY['retrieval_id']}.json").unlink()
    journal.rmdir()
    journal.symlink_to(tmp_path)
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED


def test_one_failing_pending_deletion_does_not_stop_the_others(root, monkeypatch, capsys):
    first, second = put_sec(root, "alpha"), put_sec(root, "beta")
    for workspace, original in (("alpha", first), ("beta", second)):
        process(root, original.retrieval_id, workspace)
    monkeypatch.setattr(deletion, "_clean", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
    for workspace, original in (("alpha", first), ("beta", second)):
        with pytest.raises(KeyboardInterrupt):
            delete_original(context(root, workspace), EVERYTHING, original.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    assert len(pending(root)) == 2
    beta = context(root, "beta").document_index().path
    beta.write_bytes(b"not a database, and not empty" * 30)  # the cleanup of the second cannot finish
    capsys.readouterr()
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED
    assert [e["retrieval_id"] for e in pending(root)] == [second.retrieval_id]
    assert clean(root, "alpha", first.sha256)
    beta.unlink()
    assert cli("purge-derived", "--confirm", root=root) == 0 and pending(root) == []


def test_index_and_graph_writes_are_rolled_back_when_the_process_dies_inside_them(root):
    """4: the document index and the entity store write in one transaction each; a process that dies inside
    it leaves nothing (SQLite rolls the transaction back), so there is nothing a deletion could miss."""
    original = put_sec(root)
    for child in (deletion_children._child_index_then_crash, deletion_children._child_graph_then_crash):
        crashed = SPAWN.Process(target=child, args=(root, original.retrieval_id))
        crashed.start()
        crashed.join(60)
        assert crashed.exitcode == 9, child.__name__
    index = context(root, None).document_index()
    assert not index.exists() or index.documents() == []
    graph = context(root, None).graph_path
    assert not graph.is_file() or EntityStore(graph, scope="public").dump()["sources"] == []


# -- final review (#166): reports on identical bytes, failures while the original is deleted ----------

def _report(base, name, retrievals):
    """A stored report whose passage rests on the given retrievals (as the index recorded their captures), with
    its quote at byte offsets and its rendered pages."""
    (base / name).mkdir(parents=True)
    (base / name / "report.json").write_text(json.dumps({"passages": [
        {"sha256": retrievals[0].sha256, "captures": [service._capture(r) for r in retrievals],
         "quote": QUOTE, "byte_start": 3584, "byte_end": 3606}], "findings": [{"id": "F1", "quote": QUOTE}]}))
    for page in ("report.md", "report.html"):
        (base / name / page).write_text(f"{name}: {QUOTE}")


def test_a_report_on_identical_bytes_keeps_its_provenance_and_stays_only_on_a_copy_it_recorded(root):
    first = put_sec(root)
    second = put_sec(root, content=SEC.read_bytes())          # the same bytes, retrieved again
    other = put_sec(root, content=SEC.read_bytes() + b"\n<!-- anderes Original -->")
    base = reports.directory(context(root, None))
    _report(base, "beide", [first, second])                   # indexed with both captures: it recorded both
    _report(base, "nur-erste", [first])                       # made before the second retrieval existed
    _report(base, "anderes", [other])
    before = {f: (base / "beide" / f).read_bytes() for f in ("report.md", "report.html")}
    recorded = json.loads((base / "beide" / "report.json").read_text())
    untouched = (base / "anderes" / "report.json").read_bytes()
    done = delete_original(context(root, None), EVERYTHING, first.retrieval_id, actor=ACTOR)
    assert done.complete and done.scopes[0].still_stored
    # the report that used only the deleted retrieval is removed: no other copy is named as its source
    assert sorted(p.name for p in base.iterdir()) == ["anderes", "beide"]
    kept = json.loads((base / "beide" / "report.json").read_text())
    assert kept["passages"] == recorded["passages"] and kept["findings"] == recorded["findings"]  # provenance as made
    assert kept["withdrawn_captures"] == [{"retrieval_id": first.retrieval_id, "sha256": first.sha256,
                                           "reason": "original deleted"}]
    assert {f: (base / "beide" / f).read_bytes() for f in ("report.md", "report.html")} == before
    assert reports.prune(context(root, None), ACTOR)["removed"] == []  # a later prune keeps it on its own record
    done = delete_original(context(root, None), EVERYTHING, second.retrieval_id, actor=ACTOR)
    assert done.complete and not done.scopes[0].still_stored
    assert sorted(p.name for p in base.iterdir()) == ["anderes"]   # the last capture it recorded is gone
    assert (base / "anderes" / "report.json").read_bytes() == untouched


def test_a_report_is_not_carried_by_a_copy_that_does_not_permit_it(root):
    first = put_sec(root)
    narrow = put_sec(root, content=SEC.read_bytes(), restrictions=SourceRestrictions(
        "open-source-research", frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE})))
    base = reports.directory(context(root, None))
    _report(base, "bericht", [first, narrow])
    assert delete_original(context(root, None), EVERYTHING, first.retrieval_id, actor=ACTOR).complete
    assert not (base / "bericht").exists()


@pytest.mark.parametrize("committed", [True, False], ids=["record deleted, then a failure", "nothing deleted"])
def test_a_failed_delete_with_a_failing_state_check_is_incomplete_kept_and_resumable(root, monkeypatch, capsys,
                                                                                     committed):
    original = put_sec(root)
    use_everywhere(root, original)
    store_type = type(context(root, None).originals())
    real_delete = store_type.delete

    def failing_delete(self, retrieval_id, *, authority):
        if committed:
            real_delete(self, retrieval_id, authority=authority)  # the record is gone ...
        raise StoreError("store_unavailable", "database disk image is malformed")  # ... and then it fails

    def failing_check(self, retrieval_id, *, authority):
        raise OSError("input/output error")
    monkeypatch.setattr(store_type, "delete", failing_delete)
    monkeypatch.setattr(type(context(root, None)), "holds", failing_check)
    capsys.readouterr()
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    err = capsys.readouterr().err
    assert "database disk image is malformed" in err and "input/output error" in err  # both are named
    assert [e["retrieval_id"] for e in pending(root)] == [original.retrieval_id]  # unclear: the journal stays
    monkeypatch.undo()
    if committed:  # resuming finishes the deletion
        assert cli("purge-derived", "--confirm", root=root) == 0
        assert pending(root) == [] and all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))
    else:  # resuming finds the original still stored: nothing derived is touched, the deletion can be repeated
        assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED
        assert "still stored" in capsys.readouterr().err and pending(root) == []
        assert derived_in(root, "alpha", original.sha256)["knowledge"]
        assert cli("delete", original.retrieval_id, "--confirm", root=root) == 0
        assert all(clean(root, w, original.sha256) for w in (None, "alpha", "beta"))


def test_a_failing_state_check_during_a_resume_keeps_the_deletion_pending(root, monkeypatch, capsys):
    original = put_sec(root)
    use_everywhere(root, original)
    monkeypatch.setattr(deletion, "_clean", lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        delete_original(context(root, None), EVERYTHING, original.retrieval_id, actor=ACTOR)
    monkeypatch.undo()
    monkeypatch.setattr(type(context(root, None)), "holds",
                        lambda self, *a, **k: (_ for _ in ()).throw(OSError("input/output error")))
    capsys.readouterr()
    assert cli("purge-derived", "--confirm", root=root) == acquisition_cli.FAILED
    assert "input/output error" in capsys.readouterr().err and pending(root)
    assert derived_in(root, "alpha", original.sha256)["knowledge"]  # nothing was decided on an unknown state
    monkeypatch.undo()
    assert cli("purge-derived", "--confirm", root=root) == 0 and pending(root) == []

"""Deleting an original cleans every store derived from it in every affected workspace (#163, ADR-040/061).

No partial cleanup is silent: each store of each affected scope is cleaned or named as not cleaned, the
command line ends with a failure code then, and ``originals purge-derived`` repeats the cleanup.
"""

import json
import sqlite3

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.deletion import delete_original, purge_derived
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, StoreError
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph.store import EntityStore
from open_intelligence.knowledge.store import KnowledgeStore
from test_documents import no_network, process, root  # noqa: F401 - fixtures
from test_graph import SEC

ACTOR = "tester"
EVERYTHING = OperatorAuthority(ACTOR, "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")
QUOTE = "Devasini (collectively"


def put_sec(root, workspace=None, content=None):
    record = OriginalRecord(content or SEC.read_bytes(), "sec", "filing-document", "primary_doc.xml",
                            "https://www.sec.gov/x/primary_doc.xml", "https://www.sec.gov/x/primary_doc.xml",
                            "2026-10-24T12:00:00+00:00", "application/xml", 200, {})
    return context(root, workspace).originals().put(record, restrictions=public_restrictions(),
                                                    authority=EVERYTHING).retrieval


def cli(*argv, root):
    return acquisition_cli.main(["originals", *argv, "--actor", ACTOR, "--store", str(root)])


def derived_in(root, workspace, sha256) -> dict:
    """Every place a workspace may still hold content of the original, as a whole-store dump."""
    ctx = context(root, workspace)
    found = {}
    knowledge = ctx.directory / "wissen.sqlite3"
    if knowledge.is_file():
        with sqlite3.connect(knowledge) as db:
            dump = "\n".join(db.iterdump())
        texts = ctx.directory / "wissen" / "texte"
        files = [p.read_text() for p in texts.glob("*.txt")] if texts.is_dir() else []
        found["knowledge"] = QUOTE in dump or any("Devasini" in f for f in files)
    if ctx.graph_path.is_file():
        found["graph"] = any(sha256 in json.dumps(row) for row in EntityStore(
            ctx.graph_path, scope=ctx.scope).dump()["assertions"])
    index = ctx.document_index()
    found["index"] = index.exists() and any(d["sha256"] == sha256 for d in index.documents())
    analyses = ctx.analyses_dir
    found["analyses"] = analyses.is_dir() and any(sha256 in p.read_text() for p in analyses.glob("*.json"))
    return found


def use_everywhere(root, original):
    """Derived data in the public area (index, graph, analysis) and in workspace alpha (index, knowledge)."""
    process(root, original.retrieval_id)
    process(root, original.retrieval_id, "alpha")
    assert graph_cli.main(["import", original.retrieval_id, "--actor", ACTOR, "--store", str(root)]) == 0
    analyses = context(root, None).analyses_dir
    analyses.mkdir(parents=True, exist_ok=True)
    (analyses / "analyse.json").write_text(json.dumps({"source": {"sha256": original.sha256}, "findings": [
        {"quote": "Devasini"}]}))
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Devasini ist berichtende Person.", kind="quellenaussage", rendering="sinngemaess",
                                actor=ACTOR)
    assert knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor=ACTOR)["status"] == "verified"
    return claim


def test_deleting_a_public_original_cleans_every_derived_store_in_every_workspace(root, capsys):
    original = put_sec(root)
    claim = use_everywhere(root, original)
    assert derived_in(root, None, original.sha256) == {"graph": True, "index": True, "analyses": True}
    assert derived_in(root, "alpha", original.sha256) == {"knowledge": True, "index": True, "analyses": False}
    capsys.readouterr()
    assert cli("delete", original.retrieval_id, "--confirm", "--json", root=root) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["complete"] and report["bytes_removed"] and report["errors"] == []
    assert {s["scope"].split(" ")[0] for s in report["scopes"]} == {"public", "workspace"}
    assert len(report["scopes"]) == 3  # the public area and both workspaces were checked
    assert "backups" in " ".join(report["not_covered"])
    for workspace in (None, "alpha", "beta"):
        assert not any(derived_in(root, workspace, original.sha256).values()), workspace
    knowledge = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    assert knowledge.status(claim)["quote"] == "none"  # the claim stays, without its evidence
    # a second run finds nothing left and changes nothing
    again = purge_derived(context(root, None), EVERYTHING, sha256=original.sha256,
                          retrieval_id=original.retrieval_id, scope="public", actor=ACTOR)
    assert again.complete and all(not s.knowledge and not s.analyses for s in again.scopes)


def test_a_workspace_original_is_cleaned_only_in_its_workspace(root):
    mine = put_sec(root, "alpha", content=SEC.read_bytes())
    theirs = put_sec(root, "beta", content=SEC.read_bytes())  # the same bytes, stored separately in beta
    for workspace, original in (("alpha", mine), ("beta", theirs)):
        process(root, original.retrieval_id, workspace)
        knowledge = KnowledgeStore(context(root, workspace), EVERYTHING)
        claim = knowledge.add_claim("Devasini.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor=ACTOR)
    done = delete_original(context(root, "alpha"), EVERYTHING, mine.retrieval_id, actor=ACTOR)
    assert done.complete and [s.scope.split(" ")[1] for s in done.scopes] == ["alpha"]
    assert not any(derived_in(root, "alpha", mine.sha256).values())
    assert derived_in(root, "beta", theirs.sha256)["knowledge"] and derived_in(root, "beta", theirs.sha256)["index"]


def test_content_still_stored_as_another_retrieval_keeps_what_rests_on_it(root):
    first = put_sec(root)
    claim = use_everywhere(root, first)
    second = put_sec(root, content=SEC.read_bytes())  # the same bytes retrieved again later
    assert second.sha256 == first.sha256 and second.retrieval_id != first.retrieval_id
    done = delete_original(context(root, None), EVERYTHING, first.retrieval_id, actor=ACTOR)
    assert done.complete and not done.bytes_removed and all(s.still_stored for s in done.scopes)
    alpha = KnowledgeStore(context(root, "alpha"), EVERYTHING)
    assert alpha.status(claim)["quote"] == "verified"  # still backed by the second retrieval
    graph = EntityStore(context(root, None).graph_path, scope="public")
    # the graph knew only the deleted capture: without a capture its assertions cannot be shown, so they go
    # (a new 'graph import' of the second retrieval brings them back)
    assert graph.captures(first.sha256) == [] and graph.dump()["assertions"] == []
    assert graph_cli.main(["import", second.retrieval_id, "--actor", ACTOR, "--store", str(root)]) == 0
    graph_again = EntityStore(context(root, None).graph_path, scope="public")
    assert graph_again.dump()["assertions"]
    third = delete_original(context(root, None), EVERYTHING, second.retrieval_id, actor=ACTOR)
    assert third.complete and third.bytes_removed and not any(s.still_stored for s in third.scopes)
    assert not derived_in(root, None, first.sha256)["graph"] and not derived_in(root, "alpha", first.sha256)["knowledge"]


def test_a_store_that_cannot_be_cleaned_is_named_and_the_deletion_fails_visibly(root, capsys):
    original = put_sec(root)
    use_everywhere(root, original)
    broken = context(root, "beta").directory / "wissen.sqlite3"
    broken.write_bytes(b"not a database")           # beta's knowledge store cannot be read
    (context(root, None).analyses_dir / "kaputt.json").write_text("{")
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    captured = capsys.readouterr()
    assert "NOT CLEANED" in captured.err and "knowledge" in captured.err and "kaputt.json" in captured.err
    assert f"originals purge-derived {original.retrieval_id}" in captured.err
    # everything else was still cleaned
    assert not any(derived_in(root, "alpha", original.sha256).values())
    assert not derived_in(root, None, original.sha256)["graph"]
    # after the cause is fixed, the cleanup is repeated and complete
    broken.unlink()
    (context(root, None).analyses_dir / "kaputt.json").unlink()
    assert cli("purge-derived", original.retrieval_id, "--sha256", original.sha256, "--confirm", root=root) == 0
    assert not any(derived_in(root, None, original.sha256).values())


def test_an_invalid_workspace_folder_is_reported_not_skipped(root, capsys):
    original = put_sec(root)
    (root / "workspaces" / "kein-bereich").mkdir(parents=True)
    assert cli("delete", original.retrieval_id, "--confirm", root=root) == acquisition_cli.FAILED
    assert "kein-bereich" in capsys.readouterr().err


def test_nothing_is_deleted_without_the_authority_the_cleanup_needs(root):
    original = put_sec(root)
    without_process = OperatorAuthority(ACTOR, "open-source-research",
                                        frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE}), "test")
    with pytest.raises(StoreError):
        delete_original(context(root, None), without_process, original.retrieval_id, actor=ACTOR)
    assert context(root, None).originals().list(authority=EVERYTHING, sha256=original.sha256)  # still stored
    with pytest.raises(StoreError):
        purge_derived(context(root, None), without_process, sha256=original.sha256,
                      retrieval_id=original.retrieval_id, scope="public", actor=ACTOR)

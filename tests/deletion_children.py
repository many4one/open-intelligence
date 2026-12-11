"""Functions the deletion tests run in separate processes (spawned: importable by name, like fixed_rules)."""

import os

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.reports import store as reports

ACTOR = "tester"
EVERYTHING = OperatorAuthority(ACTOR, "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")
QUOTE = "Devasini (collectively"


def put_sec(root, content, workspace=None):
    record = OriginalRecord(content, "sec", "filing-document", "primary_doc.xml",
                            "https://www.sec.gov/x/primary_doc.xml", "https://www.sec.gov/x/primary_doc.xml",
                            "2026-10-24T12:00:00+00:00", "application/xml", 200, {})
    return context(root, workspace).originals().put(record, restrictions=public_restrictions(),
                                                    authority=EVERYTHING).retrieval


def _child_delete_paused(root, retrieval_id, deleted, go):
    """A deletion that stops right after the original is deleted, holding the exclusive lock until ``go``."""
    from open_intelligence.data.original_store import OriginalStore
    real = OriginalStore.delete

    def paused(self, *args, **kwargs):
        result = real(self, *args, **kwargs)
        deleted.set()
        go.wait(20)
        return result
    OriginalStore.delete = paused
    delete_original(context(root, None), EVERYTHING, retrieval_id, actor=ACTOR)


def _child_purge(root, done):
    from open_intelligence.acquisition.deletion import purge_pending
    results = purge_pending(context(root, None), EVERYTHING, actor=ACTOR)
    done.put([r.complete for r in results])


def _child_slow_object(root, sha256, inside, go, mode, content=None):
    """Hold the original store's write lock: either while a delete removes the bytes, or while a put of the
    same bytes reads the object file it found."""
    from open_intelligence.data.original_store import OriginalStore
    store = context(root, None).originals()
    if mode == "remove":
        real = OriginalStore._fsync_dir

        def slow(path):
            inside.set()
            go.wait(20)
            return real(path)
        OriginalStore._fsync_dir = staticmethod(slow)
        store.remove_unreferenced(sha256)
    else:
        real = OriginalStore._read_object

        def slow(self, *args, **kwargs):
            inside.set()
            go.wait(20)
            return real(self, *args, **kwargs)
        OriginalStore._read_object = slow
        put_sec(root, content)


def _child_quote_then_crash(root, sha256):
    """Write a text version and stop dead after the text file, before the database commit."""
    from open_intelligence.knowledge.store import KnowledgeStore as Store
    real = Store._write_text

    def write_and_die(self, text, sha):
        real(self, text, sha)
        os._exit(9)
    Store._write_text = write_and_die
    knowledge = Store(context(root, "alpha"), EVERYTHING)
    claim = knowledge.add_claim("Berichtende Person.", kind="quellenaussage", rendering="sinngemaess", actor=ACTOR)
    knowledge.add_quote(claim, sha256=sha256, quote=QUOTE, actor=ACTOR)


def _child_report_then_crash(root, record):
    """A report folder as the removed ``report`` command left it when its process died after ``report.json``
    and before the rendered pages: the record alone, in a folder of its own (existing stores hold such folders;
    ``reports.prune`` and the deletion still clean them)."""
    import json
    directory = reports.directory(context(root, None)) / "abgebrochen"
    directory.mkdir(mode=0o700)
    (directory / "report.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os._exit(9)


def _child_index_then_crash(root, retrieval_id):
    """Stop dead inside the document index's write transaction."""
    from open_intelligence.documents import index, service
    from open_intelligence.documents.chunking import ChunkConfig
    from open_intelligence.documents.extract import ExtractionConfig
    index._now = lambda: os._exit(9)
    service.process(context(root, None), retrieval_id, authority=EVERYTHING, extraction=ExtractionConfig(),
                    chunking=ChunkConfig())


def _child_graph_then_crash(root, retrieval_id):
    """Stop dead inside the entity store's write transaction, after the source row was written."""
    from open_intelligence.graph import cli as graph_cli
    graph_cli.import_original = lambda *args, **kwargs: os._exit(9)
    graph_cli.main(["import", retrieval_id, "--actor", ACTOR, "--store", str(root)])

"""Paket 13 (#207), wert-listen-9 in its simple form: a search describes its hits from the rows of those originals
alone, read by key, and no longer loads the whole documents table for every page of the ranking. The report is
the same as with the earlier reading (kept here as the reference), with blocked, withheld and filtered originals,
in every mode; the coverage count and the last check are unchanged."""

import json

import pytest

from open_intelligence.cli_common import context
from open_intelligence.documents import service as documents_service
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex, Hit
from open_intelligence.knowledge import library
from open_intelligence.knowledge.store import KnowledgeStore
from test_embeddings import FakeEncoder
from test_library_protection import block, refuse
from test_redaktion import data, root  # noqa: F401 - fixtures
from test_redaktion_library import EVERYTHING, connector_original, indexed


def old_hits(self, rows):
    """``DocumentIndex._hits`` before Paket 13: every row of the table, for the hits of one page."""
    documents = {d["sha256"]: d for d in self.documents()}
    hits = []
    for r in rows:
        document = documents.get(r[1], {})
        hits.append(Hit(r[0], r[1], r[2], r[3], r[4], json.loads(r[5]), json.loads(r[6]), json.loads(r[7]),
                        r[8], r[9], [r[10], r[11]] if r[10] is not None else None,
                        {k: document.get(k) for k in ("format", "engine", "engine_version", "status",
                                                       "byte_basis", "content_type")},
                        document.get("captures", [])))
    return hits


@pytest.fixture
def holdings(root, data, monkeypatch):
    made = {name: indexed(root, connector_original(root, name=name, title=name.title(),
                                                   text=f"Die Kapitalertragsteuer im Papier {name}, Teil {i}."))
            for i, name in enumerate(("offen", "zweites", "gesperrt", "entzogen", "gefiltert"))}
    block(root, made["gesperrt"])
    refuse(monkeypatch, made["entzogen"].retrieval_id)
    return made


@pytest.mark.parametrize("portion", [500, 1])
@pytest.mark.parametrize("mode", ["words", "semantic", "hybrid"])
def test_the_report_is_the_same_as_with_the_earlier_reading(root, holdings, monkeypatch, mode, portion):
    monkeypatch.setattr(index_module, "_PORTION", portion)   # 1: every hit in a portion of its own
    ctx = context(root, "fall")
    options = {"authority": EVERYTHING, "diagnostics": True, "mode": mode, "limit": 2,
               "encoder": FakeEncoder() if mode != "words" else None,
               "excluded": frozenset({holdings["gefiltert"].sha256})}
    if mode != "words":
        documents_service.embed(ctx, authority=EVERYTHING, encoder=options["encoder"])
    now = documents_service.search(ctx, "Kapitalertragsteuer", **options)
    monkeypatch.setattr(DocumentIndex, "_hits", old_hits)
    before = documents_service.search(ctx, "Kapitalertragsteuer", **options)
    assert now == before
    shown = {r["source_sha256"] for r in now["results"]}
    assert shown and not shown & {holdings[n].sha256 for n in ("gesperrt", "entzogen", "gefiltert")}


def test_the_library_search_gives_the_same_hits(root, holdings, monkeypatch):
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    now = library.search(knowledge, "Kapitalertragsteuer", limit=3)
    monkeypatch.setattr(DocumentIndex, "_hits", old_hits)
    assert now == library.search(knowledge, "Kapitalertragsteuer", limit=3)


def test_the_hits_are_described_without_reading_the_whole_table(root, holdings, monkeypatch):
    """The ranking reads the rows of its hits by key; only the coverage count reads the table, once per index."""
    calls = []
    real = DocumentIndex.documents

    def counted(self):
        calls.append(1)
        return real(self)
    monkeypatch.setattr(DocumentIndex, "documents", counted)
    report = documents_service.search(context(root, "fall"), "Kapitalertragsteuer", authority=EVERYTHING,
                                      own_only=True, limit=1)
    assert report["results"] and len(calls) == 1


def described(report):
    """What a report says of its hits and of the holdings, without the scores (BM25 depends on every indexed text,
    shown or not, as before Paket 13)."""
    return [(r["rank"], r["source_sha256"], r["chunk_id"], r["snippet"], r["extraction"], r["sources"])
            for r in report["results"]], report["coverage"]


def test_a_blocked_original_changes_nothing_of_what_the_hits_say(root, data, monkeypatch):
    """The rows that describe a hit are its own: originals that are not shown, though their rows stand next to them
    in the table, change no hit and no count."""
    shown_ones = [indexed(root, connector_original(root, name=n, title=n.title(),
                                                   text=f"Die Kapitalertragsteuer im Papier {n}."))
                  for n in ("offen", "zweites")]
    ctx = context(root, "fall")
    options = {"authority": EVERYTHING, "limit": 5}
    before = described(documents_service.search(ctx, "Kapitalertragsteuer", **options))
    blocked = indexed(root, connector_original(root, name="gesperrt", title="Gesperrt",
                                               text="Die Kapitalertragsteuer im Papier gesperrt."))
    block(root, blocked)
    after = described(documents_service.search(ctx, "Kapitalertragsteuer", **options))
    assert after == before
    assert {r[1] for r in after[0]} == {r.sha256 for r in shown_ones}


def test_documents_of_reads_by_key_and_gives_the_rows_of_documents(root, holdings, monkeypatch):
    index = context(root, "fall").document_index()
    every = {d["sha256"]: d for d in index.documents()}
    for portion in (500, 2, 1):
        monkeypatch.setattr(index_module, "_PORTION", portion)
        assert index.documents_of(list(every) + ["0" * 64]) == every
    assert index.documents_of([]) == {}


def test_a_chunk_window_describes_its_document_by_key(root, holdings, monkeypatch):
    """``chunk_window`` (no caller today) gives the same document row as the earlier reading, without the table."""
    index = context(root, "fall").document_index()
    sha = holdings["offen"].sha256
    [chunk] = index.chunks(sha)[:1]
    earlier = next(d for d in index.documents() if d["sha256"] == sha)
    monkeypatch.setattr(DocumentIndex, "documents", lambda self: pytest.fail("the whole table was read"))
    window = index.chunk_window(chunk["chunk_id"])
    assert window["document"] == earlier and window["chunk"]["chunk_id"] == chunk["chunk_id"]

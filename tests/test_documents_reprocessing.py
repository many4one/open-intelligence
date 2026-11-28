"""K0: the same PDF processed first by an earlier processing version and then by the current one.

What a person cites rests on two different texts, and the test keeps them apart:

- the **text version** of the knowledge layer (``pdftotext``), in which every quote and source mark is verified
  and whose characters a piece of evidence names. Docling has no part in it;
- the **search index** (Docling blocks cut into chunks), a derived aid for finding. Its text is normalized
  (lines joined, soft hyphens removed, typographic characters replaced) and proves nothing about the original.

A new Docling version replaces the chunks of an original as a whole. Evidence made before stays where it was
and is found again; nothing of the old index is carried over to the new text. Docling is replaced by a fake
here that returns what the real one returns for ``fixtures/documents/hyphenated-pages.pdf``.
"""

from pathlib import Path
import re
import shutil

import pytest

from open_intelligence.cli_common import context
from open_intelligence.documents import extract as extract_module, service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeStore
from test_documents import AUTHORITY, Box, FakeDocument, FakeResult, Item, Page, fake_docling, root, store  # noqa: F401

PDF = (Path(__file__).resolve().parents[1] / "fixtures/documents/hyphenated-pages.pdf").read_bytes()
pytestmark = pytest.mark.skipif(not shutil.which("pdftotext"), reason="the text version of a PDF needs pdftotext")
SOFT = "­"
# What Docling returns for the fixture before this project's own rules: lines joined with a space, the soft
# hyphen kept; and, as for Bundestag print 20/15000, the page number of the running head labelled as text.
ITEMS = [
    Item("title", "Budget Oversight Report"),
    Item("section_header", "1 Legal Basis", level=1),
    Item("text", f"The committee may approve confidential business plans for compel{SOFT} ling reasons. Its members "
                 f"are bound to secrecy and report to the par{SOFT} liament once in every electoral term."),
    Item("section_header", "2 Meetings", level=1),
    Item("text", f"The committee met thirteen times in the reporting period. The ser{SOFT} vices were represented by "
                 f"their presidents; the ministries were repre{SOFT} sented by the responsible state secretaries. The "
                 "minister in charge of coordination attended the last meeting and answered the questions of"),
    Item("text", "- 2 -", page=2, box=Box(t=806, b=797)),
    Item("text", "the members on the budget of the coming year in detail.", page=2),
    Item("section_header", "3 Findings", page=2, level=1),
    Item("text", f"The audit office found no objections. The construction pro{SOFT} ject stays within the approved "
                 "budget of forty million euro.", page=2),
]
QUOTE = "for compelling reasons. Its members are bound to secrecy"
SECOND_QUOTE = "stays within the approved budget of forty million euro"
ACROSS_PAGES = "answered the questions of the members on the budget"   # the running head stands between its halves


def docling():
    return fake_docling(FakeResult(FakeDocument(list(ITEMS), pages={1: Page(842.0), 2: Page(842.0)})))


def process(root, retrieval):   # noqa: F811
    return service.process(context(root, "alpha"), retrieval.retrieval_id, authority=AUTHORITY,
                           extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=docling())


def index_of(root):
    return service.own_index(context(root, "alpha"))


def hits(root, query):
    return service.search(context(root, "alpha"), query, authority=AUTHORITY)["results"]


@pytest.fixture
def earlier_version(monkeypatch):
    """The processing as it was before K0: Docling 2.95.0, no rule for soft hyphens or page numbers."""
    with monkeypatch.context() as earlier:
        earlier.setattr(service, "docling_version", lambda: "2.95.0")
        earlier.setattr(extract_module, "docling_version", lambda: "2.95.0")
        earlier.setattr(extract_module, "_SOFT_HYPHEN", re.compile("(?!)"))
        earlier.setattr(extract_module, "_in_margin", lambda provenance, document: False)
        yield earlier


def current_version(monkeypatch):
    monkeypatch.setattr(service, "docling_version", lambda: "2.154.0")
    monkeypatch.setattr(extract_module, "docling_version", lambda: "2.154.0")


def test_evidence_stays_and_the_index_is_replaced_as_a_whole(root, monkeypatch, request):  # noqa: F811
    retrieval = store(root, "alpha", PDF, name="report.pdf", content_type="application/pdf")
    knowledge = KnowledgeStore(context(root, "alpha"), AUTHORITY)

    # -- earlier processing version: index, a claim with a quote, a verbatim claim ---------------------
    earlier = request.getfixturevalue("earlier_version")
    assert process(root, retrieval).status == "indexed"
    old_document = index_of(root).documents()[0]
    old_chunks = index_of(root).chunks(retrieval.sha256)
    old_text = " ".join(c["text"] for c in old_chunks)
    assert old_document["engine_version"] == "2.95.0"
    assert f"compel{SOFT} ling" in old_text and "- 2 -" in old_text     # the two faults, as they were indexed
    assert not hits(root, "compelling") and hits(root, "committee")

    claim = knowledge.add_claim("Der Ausschuss darf aus zwingenden Gründen billigen.", kind="quellenaussage",
                                rendering="sinngemaess", actor="tester")
    added = knowledge.add_quote(claim, sha256=retrieval.sha256, quote=QUOTE, actor="tester")
    second = knowledge.add_quote(claim, sha256=retrieval.sha256, quote=SECOND_QUOTE, actor="tester")
    verbatim = knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=QUOTE, actor="tester")["claim"]
    assert added["status"] == second["status"] == "verified"
    [version] = knowledge.text_versions_of(retrieval.sha256)
    assert version["tool"] == "pdftotext"                               # Docling made no part of it
    text_before = knowledge.read_text(version["id"])
    evidence_before = [(e["id"], e["text_version"], e["char_start"], e["char_end"], e["quote"], e["quote_status"])
                       for c in (claim, verbatim) for e in knowledge.evidence(c)]
    assert len(evidence_before) == 3
    earlier.undo()

    # -- current processing version -------------------------------------------------------------------
    current_version(monkeypatch)
    # the entry is recognizably of another processing version before anything is done ...
    assert index_of(root).current(retrieval.sha256)["processing_digest"] != \
        service.processing_digest(ExtractionConfig(), ChunkConfig())
    assert index_of(root).documents()[0]["engine_version"] == "2.95.0"
    # ... and processing again is not "unchanged": the chunks are made anew
    assert process(root, retrieval).status == "indexed"
    new_document = index_of(root).documents()[0]
    new_chunks = index_of(root).chunks(retrieval.sha256)
    new_text = " ".join(c["text"] for c in new_chunks)
    assert new_document["engine_version"] == "2.154.0" and len(index_of(root).documents()) == 1
    assert new_document["processing_digest"] != old_document["processing_digest"]

    # the index: replaced as a whole, no chunk and no chunk id of the earlier version left
    assert not {c["chunk_id"] for c in old_chunks} & {c["chunk_id"] for c in new_chunks}
    assert SOFT not in new_text and "- 2 -" not in new_text and "compelling reasons" in new_text
    assert not hits(root, f"compel{SOFT}")
    found = hits(root, "compelling")
    assert found and {h["chunk_id"] for h in found} <= {c["chunk_id"] for c in new_chunks}
    assert all(c["byte_start"] is None and c["byte_end"] is None    # no place in the original's bytes is claimed
               for c in index_of(root).chunk_locations(retrieval.sha256))
    assert new_document["byte_basis"] == "none"

    # the evidence: the same text version, the same characters, found again by the store's own check
    assert [v["id"] for v in knowledge.text_versions_of(retrieval.sha256)] == [version["id"]]
    assert knowledge.read_text(version["id"]) == text_before
    assert knowledge.reextract(version["id"])["same"] is True
    assert knowledge.prepare_text(retrieval.sha256, actor="tester")["id"] == version["id"]   # no second version
    assert [(e["id"], e["text_version"], e["char_start"], e["char_end"], e["quote"], e["quote_status"])
            for c in (claim, verbatim) for e in knowledge.evidence(c)] == evidence_before
    for c in (claim, verbatim):
        assert [outcome["result"] for outcome in knowledge.verify(c, actor="tester")] == ["ok"] * len(knowledge.evidence(c))
    # the original itself: the same bytes as stored
    holder, kept = context(root, "alpha").find_original(retrieval.retrieval_id, authority=AUTHORITY)
    assert holder.read(kept.retrieval_id, authority=AUTHORITY)[1] == PDF


def test_a_quote_is_proved_in_the_text_version_never_in_the_index_text(root, monkeypatch):  # noqa: F811
    """The index text is normalized; a quote copied from it is looked up in the text version like any other.
    Where the normalization only joined a word broken at a line end, it is found there. Where it changed a
    character, it is not found, and that is said: the claim stays a hypothesis."""
    current_version(monkeypatch)
    retrieval = store(root, "alpha", PDF, name="report.pdf", content_type="application/pdf")
    assert process(root, retrieval).status == "indexed"
    knowledge = KnowledgeStore(context(root, "alpha"), AUTHORITY)
    claim = knowledge.add_claim("Der Bau bleibt im Rahmen.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    [from_index] = [c["text"] for c in index_of(root).chunks(retrieval.sha256) if "construction project" in c["text"]]
    added = knowledge.add_quote(claim, sha256=retrieval.sha256, quote=from_index, actor="tester")
    assert added["status"] == "verified"
    text = knowledge.read_text(added["text_version"])
    [evidence] = knowledge.evidence(claim)
    assert " ".join(text[evidence["char_start"]:evidence["char_end"]].split()) == from_index
    # a passage that the index joins over the page break is not one passage of the text version (the running
    # head stands between its halves): not found, and said so
    joined = knowledge.add_quote(claim, sha256=retrieval.sha256, quote=ACROSS_PAGES, actor="tester")
    assert ACROSS_PAGES in " ".join(" ".join(c["text"] for c in index_of(root).chunks(retrieval.sha256)).split())
    assert joined["status"] == "not_found"
    # a wording that is not in the document is not found, and nothing stands in for it
    missing = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="The construction project exceeds the budget",
                                  actor="tester")
    assert missing["status"] == "not_found"
    with pytest.raises(Exception, match="not found verbatim"):
        knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote="The construction project exceeds the budget",
                                     actor="tester")


@pytest.mark.parametrize("in_the_pdf, in_the_index, found", [
    ("aus zwingenden Grün­\nden des Geheimschutzes", "aus zwingenden Gründen des Geheimschutzes", True),
    ("die Haushaltsberatun-\ngen wurden", "die Haushaltsberatungen wurden", True),
    ("bedingt durch die „Zeitenwende“ stieg", 'bedingt durch die "Zeitenwende" stieg', False),
    ("Absätze (1) und (2) gelten", "Absätze und gelten", False),
])
def test_what_the_normalization_of_the_index_text_means_for_a_quote(in_the_pdf, in_the_index, found):
    """A quote as the index shows it, looked up in the text as pdftotext reads the PDF: a word joined over a
    line end is found; a replaced quotation mark or a dropped number is not, and is reported as not found."""
    check = KnowledgeStore._check_quote(f"Vorher. {in_the_pdf}. Nachher.", in_the_index)
    assert check["status"] == ("verified" if found else "not_found")

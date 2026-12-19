"""Paket 8 (Verborgen heißt überall verborgen), findings einstieg-abruf-1 and r3-reste-4.

- ``documents status --json`` names no record id (for an imported file: its file name) of a document whose original
  may not be shown now; the document stays listed with its SHA-256, retrieval ids, status and counts. A report
  without anything withheld stays as it was, field for field.
- ``scripts/text_reuse.py`` refuses an original that is blocked here or of which a copy in the same partition does
  not permit reading and processing; it still reads the retrieval that is named, and still refuses a PDF with
  hardly any text.
- ``originals list``/``show`` name no file, title or address of an original blocked here; of its metadata
  only the rules it states stay (``blocks.GOVERNANCE_METADATA``: an allow-list), its names and descriptions go.

One marker word per field: it is visible while nothing is hidden and gone afterwards. Synthetic stores, no network.
"""

import io
import json
from pathlib import Path
import runpy
import shutil
import sys

import pytest

from open_intelligence.acquisition.common import RESEARCH_PURPOSE
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge.store import KnowledgeStore
from test_documents import AUTHORITY, fake_docling, root, run, store  # noqa: F401

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/text_reuse.py"
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/documents"

# markers, one per field
NAME_MARK = "Merkwortdateiname"          # record id (file name) of the blocked document
OTHER_MARK = "Offenwortdatei"            # record id of a document that may be shown
PASSAGE_MARK = "Merkwortpassage"         # wording shared by the two compared originals
SHARED = (f"Der Verband fordert in seiner Stellungnahme ausdrücklich die {PASSAGE_MARK} für alle kleinen "
          "Institute und eine Frist von drei Jahren bis zur vollständigen Umsetzung der neuen Meldepflichten.")


def html(sentence: str) -> bytes:
    return f"<html><body><h1>Titel</h1><p>{sentence}</p></body></html>".encode()


def block(root, retrieval, *, delete=False, workspace="alpha"):
    knowledge = KnowledgeStore(context(root, workspace), AUTHORITY)
    knowledge.prepare_text(retrieval.sha256, actor="tester")
    [version] = knowledge.text_versions_of(retrieval.sha256)
    knowledge.block("text_version", version["id"], reason="privacy", actor="tester", delete=delete)
    assert retrieval.sha256 in context(root, workspace).blocked_originals()


def process(root, retrieval, workspace="alpha"):
    outcome = service.process(context(root, workspace), retrieval.retrieval_id, authority=AUTHORITY,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=fake_docling())
    assert outcome.status == "indexed", outcome


# -- r3-reste-4: documents status --json -----------------------------------------------------------------------------

@pytest.fixture
def indexed(root):  # noqa: F811
    hidden = store(root, "alpha", html("Ein erster Text."), name=f"{NAME_MARK}.html")
    shown = store(root, "alpha", html("Ein zweiter Text."), name=f"{OTHER_MARK}.html")
    process(root, hidden), process(root, shown)
    return hidden, shown


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_status_json_names_no_file_name_of_a_blocked_document(root, indexed, capsys, delete):  # noqa: F811
    hidden, shown = indexed
    code, before = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0 and NAME_MARK in before and OTHER_MARK in before     # nothing hidden yet: both are named

    block(root, hidden, delete=delete)
    code, after = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0
    assert NAME_MARK not in after, "documents status --json names the file of a blocked document"
    assert OTHER_MARK in after, "the file name of a document that may be shown is gone"
    detail = {d["sha256"]: d for d in json.loads(after)["documents_detail"]}
    if delete:
        # Paket 11 (#207, owner approval of 19.12.2026): the deletion of its text version takes the document out
        # of the index, so it is no longer listed and no longer stored there
        assert hidden.sha256 not in detail and hidden.sha256 not in after
        assert hidden.sha256 not in {d["sha256"] for d in service.own_index(context(root, "alpha")).documents()}
        return
    row = detail[hidden.sha256]                                            # still listed, with what is no name
    assert [c["retrieval_id"] for c in row["captures"]] == [hidden.retrieval_id]
    assert [c["record_id"] for c in row["captures"]] == [None]
    assert row["status"] == "ok" and row["chunk_count"] >= 1
    stored = {d["sha256"]: d for d in service.own_index(context(root, "alpha")).documents()}
    assert stored[hidden.sha256]["captures"][0]["record_id"] == f"{NAME_MARK}.html"   # it stays stored


def test_status_text_names_no_file_name_either(root, indexed, capsys):  # noqa: F811
    hidden, _ = indexed
    block(root, hidden)
    code, out = run(root, "status", workspace="alpha", capsys=capsys)
    assert code == 0 and NAME_MARK not in out


def test_a_copy_that_no_longer_permits_hides_the_file_name_as_well(root, capsys):  # noqa: F811
    """The same decision as for the warnings: a document whose captures are not permitted (here: a later copy of
    the same bytes that forbids processing) is withheld, so its file name is not shown."""
    hidden = store(root, "alpha", html("Ein dritter Text."), name=f"{NAME_MARK}.html")
    process(root, hidden)
    code, before = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert NAME_MARK in before
    store(root, "alpha", html("Ein dritter Text."), name="zweite-kopie.html",
          restrictions=SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ, Operation.PERSIST})))
    code, after = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0 and NAME_MARK not in after
    assert hidden.sha256 in after


def test_an_undecidable_row_is_withheld():
    """A record the search cannot decide (``StoreError``) is a problem of that record (``_decision``), so the row
    is shown withheld: no record id, the one note in place of its warnings."""
    row = {"sha256": "a" * 64, "warnings": ["w"], "captures": [{"retrieval_id": "r" * 32, "provider": "p",
                                                                    "record_kind": "document", "record_id": NAME_MARK}]}

    class Undecidable:
        def problems(self, sha256, captures):
            raise StoreError("store_unavailable", "x")
    problems = service._decision(Undecidable(), row)
    assert problems == ["store_unavailable"]
    shown = service._shown_document(row, bool(problems))
    assert NAME_MARK not in json.dumps(shown) and shown["warnings"] == [service.WARNINGS_WITHHELD]
    assert service._shown_document(row, False) is row                      # a row that may be shown: as it is
    assert service._shown_document({**row, "warnings": []}, True)["warnings"] == []   # no warnings stay none


SECOND_MARK = "Zweitwortdateiname"       # record id (file name) of a second capture of the same bytes


def test_every_capture_of_a_blocked_document_loses_its_file_name(root, capsys):  # noqa: F811
    """The same bytes stored twice under two names: both captures are named while nothing is hidden, neither
    once the original is blocked; both retrieval ids stay listed."""
    first = store(root, "alpha", html("Ein doppelter Text."), name=f"{NAME_MARK}.html")
    second = store(root, "alpha", html("Ein doppelter Text."), name=f"{SECOND_MARK}.html")
    assert first.sha256 == second.sha256 and first.retrieval_id != second.retrieval_id
    process(root, first)
    outcome = service.process(context(root, "alpha"), second.retrieval_id, authority=AUTHORITY, force=True,
                              extraction=ExtractionConfig(), chunking=ChunkConfig(), docling=fake_docling())
    assert outcome.status == "indexed", outcome
    code, before = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0 and NAME_MARK in before and SECOND_MARK in before

    block(root, first)
    code, after = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0
    assert NAME_MARK not in after and SECOND_MARK not in after, "a capture of a blocked document is still named"
    [row] = json.loads(after)["documents_detail"]
    assert {c["retrieval_id"] for c in row["captures"]} == {first.retrieval_id, second.retrieval_id}
    assert [c["record_id"] for c in row["captures"]] == [None, None]


def test_status_goes_on_and_withholds_a_record_it_cannot_decide(root, indexed, capsys, monkeypatch):  # noqa: F811
    """Block data that cannot be read for one record: ``documents status`` itself does not stop; that record is
    withheld (no file name, listed as not permitted with the code), the others are shown as they are."""
    hidden, shown = indexed
    real = ScopeContext.blocked_among

    def unreadable_for_one(self, sha256s):
        if hidden.sha256 in set(sha256s):
            raise StoreError("store_unavailable", "block data cannot be read")
        return real(self, sha256s)
    monkeypatch.setattr(ScopeContext, "blocked_among", unreadable_for_one)
    code, out = run(root, "status", "--json", workspace="alpha", capsys=capsys)
    assert code == 0, "documents status stopped at a record it could not decide"
    assert NAME_MARK not in out, "documents status names the file of a record it could not decide"
    assert OTHER_MARK in out
    report = json.loads(out)
    assert {d["sha256"] for d in report["documents_detail"]} == {hidden.sha256, shown.sha256}
    assert report["stale_or_not_permitted"] == [{"sha256": hidden.sha256, "problems": ["store_unavailable"]}]
    code, text = run(root, "status", workspace="alpha", capsys=capsys)
    assert code == 0 and NAME_MARK not in text and "STALE" in text


def test_a_report_without_anything_withheld_is_the_index_as_it_is(root, indexed):  # noqa: F811
    """Byte for byte: every row of the report is the stored row (what the report gave before Paket 8)."""
    ctx = context(root, "alpha")
    report = service.status(ctx, authority=AUTHORITY)
    stored = service.own_index(ctx).documents()
    assert json.dumps(report["documents_detail"], sort_keys=False) == json.dumps(stored, sort_keys=False)
    assert report["stale_or_not_permitted"] == []


# -- einstieg-abruf-1: scripts/text_reuse.py -------------------------------------------------------------------------

def compare(root, source, target, *extra, workspace="alpha", monkeypatch):
    """Run the script as a user does; returns (exit, stdout, message of a refusal)."""
    argv = [str(SCRIPT), source, target, "--store", str(root), "--actor", "tester", *extra] + \
        (["--workspace", workspace] if workspace else [])
    monkeypatch.setattr(sys, "argv", argv)
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    try:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    except SystemExit as end:
        code = end.code
    else:
        code = 0
    message = code if isinstance(code, str) else ""
    return code, out.getvalue(), message


@pytest.fixture
def pair(root):  # noqa: F811
    source = store(root, "alpha", SHARED.encode(), name="stellungnahme.txt", content_type="text/plain")
    target = store(root, "alpha", f"Entwurf. {SHARED} Ende.".encode(), name="entwurf.txt",
                   content_type="text/plain")
    return source, target


@pytest.mark.parametrize("side", ["source", "target"])
@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_the_pair_comparison_refuses_a_blocked_original(root, pair, monkeypatch, side, delete):  # noqa: F811
    source, target = pair
    code, out, _ = compare(root, source.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert code == 0 and PASSAGE_MARK in out                              # nothing blocked: the passage is shown

    hidden = source if side == "source" else target
    block(root, hidden, delete=delete)
    code, out, message = compare(root, source.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert code not in (0, None), "the pair comparison compared a blocked original"
    assert PASSAGE_MARK not in out and PASSAGE_MARK not in message
    assert "blocked" in message and str(root) not in message
    assert hidden.sha256[:12] not in message and hidden.record_id not in message   # only the id that was given


def test_the_pair_comparison_refuses_where_a_copy_forbids_processing(root, pair, monkeypatch):  # noqa: F811
    source, target = pair
    store(root, "alpha", SHARED.encode(), name="kopie.txt", content_type="text/plain",
          restrictions=SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ, Operation.PERSIST})))
    code, out, message = compare(root, source.retrieval_id, target.retrieval_id, "--json", monkeypatch=monkeypatch)
    assert code not in (0, None), "the strictest copy of the partition does not decide"
    assert PASSAGE_MARK not in out and PASSAGE_MARK not in message and str(root) not in message


def test_unreadable_block_data_refuses(root, pair, monkeypatch):  # noqa: F811
    source, target = pair

    def unreadable(self, sha256s):
        raise StoreError("unreadable", "block data cannot be read")
    monkeypatch.setattr(ScopeContext, "blocked_among", unreadable)
    code, out, message = compare(root, source.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert code not in (0, None) and PASSAGE_MARK not in out


def test_the_pair_comparison_still_reads_the_named_retrieval(root, monkeypatch):  # noqa: F811
    older = store(root, "alpha", SHARED.encode(), name="genannte-fassung.txt", content_type="text/plain")
    store(root, "alpha", SHARED.encode(), name="spaetere-fassung.txt", content_type="text/plain")
    target = store(root, "alpha", f"Entwurf. {SHARED}".encode(), name="entwurf.txt", content_type="text/plain")
    code, out, _ = compare(root, older.retrieval_id, target.retrieval_id, "--json", monkeypatch=monkeypatch)
    assert code == 0
    result = json.loads(out)
    assert result["source"]["retrieval_id"] == older.retrieval_id
    assert result["source"]["record_id"] == "genannte-fassung.txt"
    assert result["matches"] and result["source"]["representation"] == "UTF-8 text of the original"


def tiny_pdf(text: str) -> bytes:
    """A one-page PDF whose only text is ``text`` (Helvetica), with a correct cross-reference table."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               b"/Resources << /Font << /F1 5 0 R >> >> >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(out)


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs pdftotext")
def test_the_pair_comparison_still_refuses_a_pdf_with_hardly_any_text(root, pair, monkeypatch):  # noqa: F811
    _, target = pair
    short = store(root, "alpha", tiny_pdf("Kurz"), name="kurz.pdf", content_type="application/pdf")
    code, out, message = compare(root, short.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert isinstance(code, str) and "no usable text layer" in message
    empty = store(root, "alpha", tiny_pdf(""), name="leer.pdf", content_type="application/pdf")
    code, out, message = compare(root, empty.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert isinstance(code, str) and "no usable text layer" in message


@pytest.mark.skipif(not shutil.which("pdftotext"), reason="needs pdftotext")
def test_the_pair_comparison_still_reads_a_pdf(root, monkeypatch):  # noqa: F811
    pdf = store(root, "alpha", (FIXTURES / "sample-report.pdf").read_bytes(), name="bericht.pdf",
                content_type="application/pdf")
    code, out, message = compare(root, pdf.retrieval_id, pdf.retrieval_id, "--json", monkeypatch=monkeypatch)
    assert code == 0, message
    result = json.loads(out)
    assert result["source"]["representation"] == "pdftotext (reading order)" and result["matches"]


def test_a_permitting_copy_in_the_public_area_does_not_let_out_the_named_one(root, pair, monkeypatch):  # noqa: F811
    """Partitions are decided separately: the named retrieval's own partition decides, even where the public area
    holds the same bytes under rules that permit."""
    source, target = pair
    store(root, None, SHARED.encode(), name="oeffentlich.txt", content_type="text/plain")
    code, out, _ = compare(root, source.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert code == 0 and PASSAGE_MARK in out
    store(root, "alpha", SHARED.encode(), name="kopie.txt", content_type="text/plain",
          restrictions=SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ, Operation.PERSIST})))
    code, out, message = compare(root, source.retrieval_id, target.retrieval_id, monkeypatch=monkeypatch)
    assert code not in (0, None), "a copy in another partition let out an original its own partition forbids"
    assert PASSAGE_MARK not in out and PASSAGE_MARK not in message


def test_the_pair_comparison_says_an_unknown_id_is_not_found(root, pair, monkeypatch):  # noqa: F811
    """An id that names no stored retrieval is told as such, not as a refusal of an original."""
    _, target = pair
    code, out, message = compare(root, "f" * 32, target.retrieval_id, monkeypatch=monkeypatch)
    assert isinstance(code, str) and "no stored original" in message
    assert "blocked" not in message and "may not" not in message and str(root) not in message


# -- originals list / show: the file name of a blocked original (Paket 8, scope 4) ---------------------------------

def originals(root, *argv, capsys, workspace="alpha"):
    from open_intelligence.acquisition import cli
    code = cli.main(["originals", *argv, "--actor", "tester", "--store", str(root)]
                    + (["--workspace", workspace] if workspace else []))
    return code, capsys.readouterr().out


@pytest.fixture
def two_files(root):  # noqa: F811
    hidden = store(root, "alpha", html("Ein vierter Text."), name=f"{NAME_MARK}.html")
    shown = store(root, "alpha", html("Ein fünfter Text."), name=f"{OTHER_MARK}.html")
    return hidden, shown


@pytest.mark.parametrize("view", [("list",), ("list", "--json"), ("show", "--json")], ids=["list", "json", "show"])
def test_originals_name_no_file_of_a_blocked_original(root, two_files, capsys, view):  # noqa: F811
    hidden, shown = two_files
    argv = (view[0], hidden.retrieval_id, *view[1:]) if view[0] == "show" else view
    code, before = originals(root, *argv, capsys=capsys)
    assert code == 0 and NAME_MARK in before                               # nothing hidden yet: named

    block(root, hidden)
    code, after = originals(root, *argv, capsys=capsys)
    assert code == 0
    assert NAME_MARK not in after, f"originals {' '.join(view)} names the file of a blocked original"
    assert hidden.retrieval_id[:12] in after                               # still listed, by its id
    if view[0] == "list":
        assert OTHER_MARK in after, "the file name of an original that may be shown is gone"
    if "--json" in view:
        rows = json.loads(after)
        row = next(r for r in (rows if isinstance(rows, list) else [rows]) if r["retrieval_id"] == hidden.retrieval_id)
        assert row["record_id"] is None and row["sha256"] == hidden.sha256
    stored = context(root, "alpha").originals().list(authority=AUTHORITY)
    assert f"{NAME_MARK}.html" in {r.record_id for r in stored}            # it stays stored


def test_originals_list_without_anything_blocked_is_as_it_was(root, two_files, capsys):  # noqa: F811
    """Byte for byte: the listing (JSON and text) of a store without blocks is what it was before Paket 8."""
    rows = context(root, "alpha").originals().list(authority=AUTHORITY)
    code, out = originals(root, "list", "--json", capsys=capsys)
    assert code == 0 and out == json.dumps([r.describe() for r in rows], indent=2, ensure_ascii=False) + "\n"
    code, out = originals(root, "list", capsys=capsys)
    lines = [f"{r.retrieval_id[:12]}  {r.provider:<8} {r.record_kind:<34} {r.record_id[:34]:<34} "
             f"{r.byte_length:>11,}  {r.retrieved_at[:19]}" for r in rows]
    assert code == 0 and out.splitlines()[1:] == lines
    code, out = originals(root, "show", rows[0].retrieval_id, capsys=capsys)
    assert code == 0 and out == json.dumps(rows[0].describe(), indent=2, ensure_ascii=False) + "\n"


def test_originals_list_withholds_every_name_where_blocks_cannot_be_read(root, two_files, capsys,  # noqa: F811
                                                                       monkeypatch):
    def unreadable(self, sha256s):
        raise StoreError("store_unavailable", "block data cannot be read")
    monkeypatch.setattr(ScopeContext, "blocked_among", unreadable)
    code, out = originals(root, "list", "--json", capsys=capsys)
    assert code == 0 and NAME_MARK not in out and OTHER_MARK not in out
    assert len(json.loads(out)) == 2


TITLE_MARK = "Merkworttitel"             # title of an imported file, as stated (metadata)


def test_originals_show_names_no_file_or_title_of_a_blocked_import(root, capsys):  # noqa: F811
    """An imported file: its name is also in the address (``local-file:``) and in the metadata, with its title."""
    from open_intelligence.acquisition.imports import import_original
    done = import_original(context(root, "alpha"), AUTHORITY, content=html("Ein sechster Text."),
                           name=f"{NAME_MARK}.html", title=TITLE_MARK)
    hidden = done.retrieval
    code, before = originals(root, "show", hidden.retrieval_id, capsys=capsys)
    shown = json.loads(before)
    assert code == 0 and NAME_MARK in shown["source_url"] and NAME_MARK in shown["metadata"]["original_filename"]
    assert shown["metadata"]["title"] == TITLE_MARK

    block(root, hidden)
    for argv in (("show", hidden.retrieval_id), ("list", "--json"), ("list",)):
        code, after = originals(root, *argv, capsys=capsys)
        assert code == 0 and NAME_MARK not in after and TITLE_MARK not in after, argv
    code, after = originals(root, "show", hidden.retrieval_id, capsys=capsys)
    row = json.loads(after)
    assert row["record_id"] is row["source_url"] is row["final_url"] is None and row["sha256"] == hidden.sha256
    assert row["restrictions"] == shown["restrictions"]                    # what is no name stays


# -- originals show: the metadata that states a rule stays, the metadata that names goes (Paket 8, round 3) ---------

AUTHOR_MARK = "Merkwortautorin"          # author of an imported file, as stated
IMPORTER_MARK = "Merkwortimporteur"      # who imported it
DATE_MARK = "1987-03-04"                 # date of the document, as stated
PATH_MARK = "Merkwortpfad"               # path of the stated public address
SITE_MARK = "merkwortseite.example"      # site of the stated public address (unchecked site)


def imported(root, url, *, allow_external=False):  # noqa: F811
    from open_intelligence.acquisition.imports import import_original
    return import_original(context(root, "alpha"), AUTHORITY, content=html(f"Ein Text von {url}."),
                           name=f"{NAME_MARK}.html", public_url=url, allow_external=allow_external,
                           imported_by=IMPORTER_MARK, title=TITLE_MARK, author=AUTHOR_MARK, date=DATE_MARK).retrieval


@pytest.mark.parametrize("site", [SITE_MARK, "bmj.de", "bundestag.de"], ids=["unchecked", "checked", "no-full-text"])
def test_originals_show_keeps_the_rules_of_a_blocked_original_and_withholds_its_names(root, capsys, site):  # noqa: F811
    hidden = imported(root, f"https://www.{site}/{PATH_MARK}/stellungnahme.html", allow_external=True)
    code, before = originals(root, "show", hidden.retrieval_id, capsys=capsys)
    stated = json.loads(before)["metadata"]
    for mark in (NAME_MARK, TITLE_MARK, AUTHOR_MARK, IMPORTER_MARK, DATE_MARK, PATH_MARK, site):
        assert mark in before, mark                                         # nothing hidden yet: all there
    assert stated["external_ai"]["site"] == site

    block(root, hidden)
    for argv in (("show", hidden.retrieval_id), ("list", "--json")):
        code, after = originals(root, *argv, capsys=capsys)
        assert code == 0
        for mark in (NAME_MARK, TITLE_MARK, AUTHOR_MARK, IMPORTER_MARK, DATE_MARK, PATH_MARK):
            assert mark not in after, (argv, mark)
        # the site, also in the check of it and in the source and reason of its ban on passing on in full
        assert site.split(".")[0] not in after, argv
    code, after = originals(root, "show", hidden.retrieval_id, capsys=capsys)
    shown = json.loads(after)["metadata"]
    assert shown["external_ai"] == {key: stated["external_ai"][key]
                                    for key in ("permitted", "opt_in", "rule", "website_permits")}
    assert shown["external_ai"]["permitted"] is True and shown["external_ai"]["rule"] == "ADR-072"
    assert shown["workspace_protection"] == stated["workspace_protection"]
    if site == "bundestag.de":   # its ban names the site in its source or reason
        assert "bundestag" in json.dumps(stated["full_text_ban"], ensure_ascii=False)
    if "full_text_ban" in stated:   # the ban stays as a rule: that it applies, not its source or reason
        assert shown["full_text_disclosure"] is False and shown["full_text_ban"] == {"applies": True}
    else:
        assert "full_text_ban" not in shown
    assert set(shown) == {"withheld", *(k for k in blocks.GOVERNANCE_METADATA if k in stated)}
    assert shown["withheld"] == blocks.METADATA_WITHHELD["withheld"]


def test_originals_show_keeps_the_rule_of_a_blocked_internal_file(root, capsys):  # noqa: F811
    from open_intelligence.acquisition.imports import import_original
    hidden = import_original(context(root, "alpha"), AUTHORITY, content=html("Ein interner Text."),
                             name=f"{NAME_MARK}.html", title=TITLE_MARK).retrieval
    stated = json.loads(originals(root, "show", hidden.retrieval_id, capsys=capsys)[1])["metadata"]
    block(root, hidden)
    shown = json.loads(originals(root, "show", hidden.retrieval_id, capsys=capsys)[1])["metadata"]
    assert NAME_MARK not in json.dumps(shown) and TITLE_MARK not in json.dumps(shown)
    assert shown["external_ai"] == {"permitted": False, "opt_in": False, "rule": "ADR-067"}
    assert stated["external_ai"]["reason"] and "reason" not in shown["external_ai"]


def test_only_named_rule_metadata_is_kept():
    """The allow-list: a key not named is left out, also one a connector adds later; a named key keeps only a
    value of the kind named (a plain value; of a dict, the named fields with plain values)."""
    stored = {"terms": "Nutzung nach Bedingungen", "full_text_disclosure": False, "workspace_protection": "standard",
              "external_ai": {"permitted": True, "rule": "ADR-067", "site": SITE_MARK, "sites": [{"site": SITE_MARK}],
                              "check": {"scope": SITE_MARK}, "reason": SITE_MARK, "not_checked": SITE_MARK,
                              "opt_in": {"nested": SITE_MARK}},
              "full_text_ban": {"source": SITE_MARK, "reason": SITE_MARK, "url": {"nested": SITE_MARK}},
              "public_url": SITE_MARK, "imported_by": IMPORTER_MARK, "later_field": SITE_MARK}
    kept = blocks.governance_metadata(stored)
    assert SITE_MARK not in json.dumps(kept) and IMPORTER_MARK not in json.dumps(kept)
    assert kept == {"terms": "Nutzung nach Bedingungen", "full_text_disclosure": False,
                    "workspace_protection": "standard", "external_ai": {"permitted": True, "rule": "ADR-067"},
                    "full_text_ban": {"applies": True}}
    assert blocks.governance_metadata({"terms": {"nested": SITE_MARK}, "external_ai": SITE_MARK,
                                       "full_text_ban": SITE_MARK}) == {}
    assert blocks.governance_metadata(None) == {} and blocks.governance_metadata([SITE_MARK]) == {}
    shown = blocks.without_names({"record_id": NAME_MARK, "metadata": stored})
    assert shown["metadata"] == {**blocks.METADATA_WITHHELD, **kept} and shown["record_id"] is None
    assert "metadata" not in blocks.without_names({"record_id": NAME_MARK})   # a capture has none


# -- originals legacy-list / classify-public: an unclassified row of blocked bytes (Paket 8, round 4) ---------------

LEGACY_MARK = "Merkwortaltbestand"       # record id, address and metadata of an unclassified row of the same bytes


def legacy_copy(root, retrieval) -> str:
    """An unclassified row of the bytes of ``retrieval`` (a public original), as an upgrade from schema 1 leaves it
    (built like the legacy row of ``test_p5_resolve_by_key``), with its own record id, addresses and metadata."""
    import sqlite3
    legacy = ("f" if retrieval.retrieval_id[0] != "f" else "e") + retrieval.retrieval_id[1:]
    with sqlite3.connect(context(root, None).originals().index) as db:
        db.execute("INSERT INTO retrievals SELECT ?, sha256, provider, record_kind, ?, ?, ?, retrieved_at, stored_at, "
                   "content_type, http_status, restrictions, ?, actor, purpose, 'unclassified' FROM retrievals "
                   "WHERE retrieval_id = ?",
                   (legacy, f"{LEGACY_MARK}.xml", f"https://{LEGACY_MARK}.example/a", f"https://{LEGACY_MARK}.example/b",
                    json.dumps({"title": LEGACY_MARK}), retrieval.retrieval_id))
    return legacy


@pytest.mark.parametrize("view", [("legacy-list",), ("legacy-list", "--json"), ("classify-public",),
                                  ("classify-public", "--json")], ids=["text", "json", "classify", "classify-json"])
def test_legacy_list_names_no_unclassified_row_of_blocked_bytes(root, capsys, view):  # noqa: F811
    public = store(root, None, html("Ein Text vor den Bereichen."), name="offen.html")
    legacy = legacy_copy(root, public)
    code, before = originals(root, *view, capsys=capsys, workspace=None)
    assert code == 0 and LEGACY_MARK in before and legacy[:12] in before       # nothing blocked yet: named

    block(root, public, workspace=None)
    code, after = originals(root, *view, capsys=capsys, workspace=None)
    assert code == 0 and LEGACY_MARK not in after, f"originals {' '.join(view)} names a row of blocked bytes"
    assert legacy[:12] in after                                                # still listed, by its id
    if "--json" in view:
        [row] = json.loads(after)
        assert row["record_id"] is row["source_url"] is row["final_url"] is None and row["sha256"] == public.sha256
        assert row["metadata"] == blocks.METADATA_WITHHELD and "classifiable" in row
    else:
        from open_intelligence.acquisition.originals_cli import NAME_WITHHELD
        assert NAME_WITHHELD in after
    stored = context(root, None).originals().legacy_list(authority=AUTHORITY)
    assert [r.record_id for r in stored] == [f"{LEGACY_MARK}.xml"]             # it stays stored


def test_legacy_list_without_anything_blocked_is_as_it_was(root, capsys):  # noqa: F811
    """Byte for byte: legacy-list (JSON and text) of a store without blocks is what it was before Paket 8."""
    public = store(root, None, html("Ein weiterer Text vor den Bereichen."), name="offen.html")
    legacy_copy(root, public)
    original = context(root, None).originals()
    rows = original.legacy_list(authority=AUTHORITY)
    from open_intelligence.acquisition.originals_cli import TRUSTED_RESTRICTIONS
    plan = [(r, original.classification_problem(r, TRUSTED_RESTRICTIONS.get(r.provider))) for r in rows]
    code, out = originals(root, "legacy-list", "--json", capsys=capsys, workspace=None)
    assert code == 0 and out == json.dumps([{**r.describe(), "classifiable": p is None, "problem": p,
                                             "classified_now": False} for r, p in plan],
                                           indent=2, ensure_ascii=False) + "\n"
    code, out = originals(root, "legacy-list", capsys=capsys, workspace=None)
    for r, p in plan:
        state = "can become public" if p is None else f"stays unclassified: {p}"
        assert f"{r.retrieval_id[:12]}  {r.provider:<8} {r.record_kind[:30]:<30} {r.record_id[:30]:<30} {state}" \
            in out.splitlines()


# -- runde 5: the STALE line and the label of a withheld name (Q1 default, R6) ---------------------------------------

def test_the_stale_line_names_no_sha_of_a_blocked_original(root, indexed, capsys):  # noqa: F811
    """``documents status`` (text): the STALE line of a blocked original names it by a fixed form and keeps the
    action hint; the JSON keeps the entry with its SHA-256 (an inventory, Q1); a stale entry of an original that is
    not blocked is named by its SHA-256 as before."""
    hidden, shown = indexed
    block(root, hidden)
    code, out = run(root, "status", workspace="alpha", capsys=capsys)
    [line] = [line for line in out.splitlines() if "STALE" in line]
    assert code == 0 and hidden.sha256[:16] not in line and hidden.sha256[:8] not in line
    assert line == f"  STALE {service.STALE_BLOCKED}: blocked - run 'documents rebuild-index'"
    report = json.loads(run(root, "status", "--json", workspace="alpha", capsys=capsys)[1])
    assert report["stale_or_not_permitted"] == [{"sha256": hidden.sha256, "problems": ["blocked"]}]
    assert service.stale_name({"sha256": shown.sha256, "problems": ["not_found"]}) == f"{shown.sha256[:16]}..."


@pytest.mark.parametrize("view", [("list",), ("legacy-list",)], ids=["list", "legacy-list"])
def test_a_name_withheld_because_blocks_cannot_be_read_is_not_called_blocked(root, capsys, monkeypatch, view):  # noqa: F811
    """While the block data cannot be read every name is withheld; the line says so neutrally and claims no block.
    With the block data readable, a blocked original's line says that it is blocked."""
    public = store(root, None, html("Ein Text für die Liste."), name=f"{NAME_MARK}.html")
    if view[0] == "legacy-list":
        legacy_copy(root, public)

    def unreadable(self, sha256s):
        raise StoreError("store_unavailable", "block data cannot be read")
    with monkeypatch.context() as patched:
        patched.setattr(ScopeContext, "blocked_among", unreadable)
        code, out = originals(root, *view, capsys=capsys, workspace=None)
    assert code == 0 and NAME_MARK not in out and LEGACY_MARK not in out
    assert blocks.NAME_WITHHELD_OPEN in out and "blocked" not in out
    block(root, public, workspace=None)
    code, out = originals(root, *view, capsys=capsys, workspace=None)
    assert code == 0 and blocks.NAME_WITHHELD in out


# -- runde 6: the inventory row of a blocked original is marked as blocked (owner decision Q1) ----------------------

BLOCKED_MARK = "  (blocked)"      # the fixed suffix of a text line (``blocks.BLOCKED_SUFFIX``)


def test_the_originals_rows_of_a_blocked_original_are_marked_blocked(root, two_files, capsys):  # noqa: F811
    """Marker: ``"blocked": true`` in ``originals list --json`` and ``show --json``, the suffix on the
    ``originals verify`` line. Only the blocked original's row carries it; before the block no row does."""
    hidden, shown = two_files
    for argv in (("list", "--json"), ("show", hidden.retrieval_id), ("verify",)):
        code, out = originals(root, *argv, capsys=capsys)
        assert '"blocked"' not in out and BLOCKED_MARK not in out, argv       # nothing blocked: no marker
    block(root, hidden)
    rows = {r["retrieval_id"]: r for r in json.loads(originals(root, "list", "--json", capsys=capsys)[1])}
    assert rows[hidden.retrieval_id]["blocked"] is True and "blocked" not in rows[shown.retrieval_id]
    assert json.loads(originals(root, "show", hidden.retrieval_id, capsys=capsys)[1])["blocked"] is True
    assert "blocked" not in json.loads(originals(root, "show", shown.retrieval_id, capsys=capsys)[1])
    code, out = originals(root, "verify", capsys=capsys)
    lines = {line.split()[1]: line for line in out.splitlines() if line.startswith("OK")}
    assert lines[hidden.retrieval_id[:12]] == f"OK    {hidden.retrieval_id[:12]}  sha256 {hidden.sha256}{BLOCKED_MARK}"
    assert lines[shown.retrieval_id[:12]] == f"OK    {shown.retrieval_id[:12]}  sha256 {shown.sha256}"


def test_unreadable_block_data_marks_no_originals_row_blocked(root, two_files, capsys, monkeypatch):  # noqa: F811
    """The marker says what the block data said: while it cannot be read, no row is called blocked."""
    hidden, _ = two_files
    block(root, hidden)

    def unreadable(self, sha256s):
        raise StoreError("store_unavailable", "block data cannot be read")
    monkeypatch.setattr(ScopeContext, "blocked_among", unreadable)
    for argv in (("list", "--json"), ("verify",)):
        code, out = originals(root, *argv, capsys=capsys)
        assert '"blocked"' not in out and BLOCKED_MARK not in out, argv


def test_the_documents_status_row_of_a_blocked_original_is_marked_blocked(root, indexed, capsys,  # noqa: F811
                                                                        monkeypatch):
    """Marker: ``"blocked": true`` in the ``documents_detail`` entry and the suffix on the text line of the
    document (a line is printed for a status other than ok, so both documents are given the status partial)."""
    from open_intelligence.documents.index import DocumentIndex
    real = DocumentIndex.documents
    monkeypatch.setattr(DocumentIndex, "documents", lambda self: [{**d, "status": "partial"} for d in real(self)])
    hidden, shown = indexed
    code, before = run(root, "status", workspace="alpha", capsys=capsys)
    assert code == 0 and BLOCKED_MARK not in before
    assert '"blocked"' not in run(root, "status", "--json", workspace="alpha", capsys=capsys)[1]
    block(root, hidden)
    detail = {d["sha256"]: d for d in
              json.loads(run(root, "status", "--json", workspace="alpha", capsys=capsys)[1])["documents_detail"]}
    assert detail[hidden.sha256]["blocked"] is True and "blocked" not in detail[shown.sha256]
    code, out = run(root, "status", workspace="alpha", capsys=capsys)
    [line] = [line for line in out.splitlines() if line.startswith(f"  PARTIAL {hidden.sha256[:16]}...")]
    assert line.endswith(BLOCKED_MARK)
    [other] = [line for line in out.splitlines() if line.startswith(f"  PARTIAL {shown.sha256[:16]}...")]
    assert not other.endswith(BLOCKED_MARK) and other == next(
        line for line in before.splitlines() if line.startswith(f"  PARTIAL {shown.sha256[:16]}..."))


def test_a_document_not_permitted_for_another_reason_is_not_called_blocked(root, indexed, capsys,  # noqa: F811
                                                                        monkeypatch):
    """Withheld, but not blocked (a decision that cannot be made): no marker."""
    hidden, _ = indexed
    real = service._Authorizer.problems
    monkeypatch.setattr(service._Authorizer, "problems", lambda self, sha, captures: (
        ["not_permitted"] if sha == hidden.sha256 else real(self, sha, captures)))
    report = json.loads(run(root, "status", "--json", workspace="alpha", capsys=capsys)[1])
    row = next(d for d in report["documents_detail"] if d["sha256"] == hidden.sha256)
    assert row["captures"][0]["record_id"] is None and "blocked" not in row
    from open_intelligence.documents.index import DocumentIndex   # the text line of the withheld document too
    real_documents = DocumentIndex.documents
    monkeypatch.setattr(DocumentIndex, "documents",
                        lambda self: [{**d, "status": "partial"} for d in real_documents(self)])
    code, out = run(root, "status", workspace="alpha", capsys=capsys)
    [line] = [line for line in out.splitlines() if line.startswith(f"  PARTIAL {hidden.sha256[:16]}...")]
    assert not line.endswith(BLOCKED_MARK)

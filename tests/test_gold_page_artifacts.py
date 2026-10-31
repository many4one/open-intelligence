"""Page headers and footers in the PDF check of the gold evaluation (owner decision 30.10):
the ladder of 28.10 stays, a separate mode may leave out only headers and footers that the
PDF shows to be page furniture, everything else at a page edge needs a person. The PDFs are
written here by hand and read with poppler, as in the evaluation; without poppler the tests
are skipped."""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_gold_eval import gold  # noqa: E402  (scripts/evaluate_gold.py)

pytestmark = pytest.mark.skipif(not (shutil.which("pdftotext") and shutil.which("pdfinfo")),
                                reason="poppler (pdftotext, pdfinfo) is not installed")


def make_pdf(pages, *, tagged=False):
    """A PDF with one Helvetica text line per (x, y, size, text, tag); y from the bottom of an
    A4 page. ``tag``: "artifact" (page furniture) or "content" - used only if ``tagged``."""
    objects, kids, numbers, page_ids = {}, [], [], [10 + 3 * i for i in range(len(pages))]

    def escaped(text):
        return "".join(chr(c) if 32 <= c < 127 and chr(c) not in "()\\" else f"\\{c:03o}"
                       for c in text.encode("cp1252"))
    for i, lines in enumerate(pages):
        ops, mcid, elements = [], 0, []
        for x, y, size, text, tag in lines:
            op = f"BT /F1 {size} Tf {x} {y} Td ({escaped(text)}) Tj ET"
            if tagged and tag == "artifact":
                op = f"/Artifact <</Type /Pagination>> BDC {op} EMC"
            elif tagged:
                op = f"/P <</MCID {mcid}>> BDC {op} EMC"
                objects[1000 + 100 * i + mcid] = f"<< /Type /StructElem /S /P /P 5 0 R /Pg {page_ids[i]} 0 R /K {mcid} >>"
                elements.append(1000 + 100 * i + mcid)
                mcid += 1
            ops.append(op)
        stream = "\n".join(ops)
        objects[page_ids[i] + 1] = f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream"
        objects[page_ids[i]] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {page_ids[i] + 1} 0 R "
                                f"/Resources << /Font << /F1 3 0 R >> >>{f' /StructParents {i}' if tagged else ''} >>")
        kids += elements
        numbers.append(f"{i} [{' '.join(f'{e} 0 R' for e in elements)}]")
    objects[2] = f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {len(pages)} >>"
    objects[3] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objects[1] = "<< /Type /Catalog /Pages 2 0 R" + (" /MarkInfo << /Marked true >> /StructTreeRoot 4 0 R" if tagged else "") + " >>"
    if tagged:
        objects[4] = "<< /Type /StructTreeRoot /K [5 0 R] /ParentTree 6 0 R >>"
        objects[5] = f"<< /Type /StructElem /S /Document /P 4 0 R /K [{' '.join(f'{k} 0 R' for k in kids)}] >>"
        objects[6] = f"<< /Nums [{' '.join(numbers)}] >>"
    out, offsets = bytearray(b"%PDF-1.7\n"), {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number].encode("latin-1") + b"\nendobj\n"
    xref, size = len(out), max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offsets[n]:010d} 00000 n \n".encode() if n in offsets else b"0000000000 65535 f \n"
                    for n in range(1, size))
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


WIDE = "Dieser Absatz reicht \u00fcber die ganze Zeile, so dass die Seite eine einzige Textspalte hat."


def body(y, *texts):
    """Lines of body text from ``y`` down (WIDE among them makes the page one text column, as
    in the Drucksachen, so that the reading order keeps a header together)."""
    return [(70, y - 14 * i, 11, t, "content") for i, t in enumerate(texts)]


def header(n):
    """A running header in three parts whose order flips between even and odd pages."""
    left, right = ("Drucksache 21/915", "Deutscher Bundestag \u2013 21. Wahlperiode")
    if n % 2:
        left, right = right, left
    return [(70, 800, 9, left, "artifact"), (285, 800, 9, f"\u2013 {n} \u2013", "artifact"),
            (380 if n % 2 == 0 else 420, 800, 9, right, "artifact")]


FIRST = [(70, 800, 11, "Deutscher Bundestag Drucksache 21/915", "content"),
         (70, 786, 11, "21. Wahlperiode 17.07.2025", "content")]
FOOTNOTE = [(70, 80, 8, "Die Antwort wurde namens der Bundesregierung mit Schreiben vom 2. Dezember 2024", "content"),
            (70, 70, 8, "\u00fcbermittelt. Die Drucksache enth\u00e4lt zus\u00e4tzlich den Fragetext.", "content")]
FOOTER = (70, 40, 8, "Vorabfassung \u2013 wird durch die lektorierte Fassung ersetzt.", "artifact")
QUOTE = "Die Summe der Erstattungen betrug insgesamt 205 Mio. Euro."


def read(pages, tagged=False):
    return gold.read_pdf(make_pdf(pages, tagged=tagged))


def check(quote, layers):
    return gold.locate_in_pdf(quote, layers)


def test_a_footnote_on_one_page_only_is_never_left_out_and_needs_a_person():
    """The case of 20/14011: the note on the first page interrupts "Kredit-/institute"."""
    layers = read([FIRST + body(700, WIDE, "Die Umfrage ergab, dass 54 Kreditinstitute beteiligt waren.",
                                "15 genossenschaftliche Kredit-") + FOOTNOTE,
                   header(2) + body(760, "institute sowie 20 private Finanzinstitute.", WIDE)])
    note = [e for e in layers["edges"] if e["page"] == 1 and e["edge"] == "bottom"]
    assert [e["text"][:20] for e in note] == ["Die Antwort wurde na", "\u00fcbermittelt. Die Dru"]
    assert not any(e["identified"] for e in note)                 # on one page only: not shown to be a footer
    entry = check("15 genossenschaftliche Kreditinstitute sowie 20 private Finanzinstitute", layers)
    assert entry["status"] == "unverified" and entry["match_class"] == "NEEDS_MANUAL_REVIEW"
    assert {e["text"][:12] for e in entry["page_artifacts_would_skip"]} >= {"Die Antwort ", "\u00fcbermittelt."}
    assert "page_artifacts_skipped" not in entry and "level" not in entry
    one = check("Die Umfrage ergab, dass 54 Kreditinstitute beteiligt waren.", layers)
    assert one["status"] == "verified" and one["level"] == "L0" and one["match_class"] == "EXACT_MATCH"


def recurring_footer_pages():
    return [FIRST + body(700, WIDE, "Erste Seite.") + [FOOTER],
            header(2) + body(760, WIDE, "Zweite Seite mit Text.", "Die Summe der Erstattungen betrug") + [FOOTER],
            header(3) + body(760, "insgesamt 205 Mio. Euro.", WIDE, "Weiter auf Seite drei.") + [FOOTER],
            header(4) + body(760, WIDE, "Letzte Seite.") + [FOOTER]]


@pytest.mark.parametrize("tagged", [False, True])
def test_a_footer_and_a_header_shown_to_be_page_furniture_may_be_left_out_as_their_own_class(tagged):
    layers = read(recurring_footer_pages(), tagged=tagged)
    footers = [e for e in layers["edges"] if e["edge"] == "bottom" and e["text"].startswith("Vorabfassung")]
    assert [e["page"] for e in footers] == [1, 2, 3, 4] and all(e["identified"] for e in footers)
    headers = [e for e in layers["edges"] if e["edge"] == "top" and e["page"] > 1]
    assert [e["page"] for e in headers] == [2, 3, 4] and all(e["identified"] for e in headers)
    assert headers[1]["evidence"]["parts"][1] == {"text": "\u2013 3 \u2013", "recurs_at_same_place_on_pages": [],
                                                  "page_number": True}
    assert all(e["evidence"]["in_structure_tree"] is (False if tagged else None) for e in footers + headers)
    entry = check(QUOTE, layers)
    assert entry["status"] == "unverified" and "level" not in entry           # the old status does not change
    assert entry["match_class"] == "MATCH_WITH_PAGE_ARTIFACTS" and entry["page_artifacts_pages"] == [2, 3]
    skipped = entry["page_artifacts_skipped"]
    assert [(e["page"], e["edge"]) for e in skipped] == [(2, "bottom"), (3, "top")]
    assert all(e["identified"] and e["ranges"] for e in skipped)              # each range recorded
    text = layers["reading_order"]
    a, b = entry["page_artifacts_span"]
    assert text[a:b] == entry["page_artifacts_pdf_wording"]                   # the text itself is unchanged
    assert text[a:b].startswith("Die Summe") and "Vorabfassung" in text[a:b] and text[a:b].endswith("Euro.")


def test_a_running_header_alone_stays_the_rule_of_28_10_and_is_named():
    pages = recurring_footer_pages()
    pages[1] = pages[1][:-1]                                                   # no footer on page 2
    entry = check(QUOTE, read(pages))
    assert entry["status"] == "verified" and entry["level"] == "L3"
    assert entry["match_class"] == "MATCH_WITH_RUNNING_HEADERS" and entry["removed_headers"]
    assert entry["removed_headers_identified"] is True


def test_content_at_a_page_edge_is_never_left_out():
    # a table whose header row repeats at the top of the next page, right under the running header
    table = [(70, 778, 11, "Jahr Anzahl der F\u00e4lle", "content")]
    pages = [FIRST + body(700, WIDE, "Erste Seite."),
             header(2) + table + body(764, WIDE, "2021 14", "Die Summe der Erstattungen betrug"),
             header(3) + table + body(764, "insgesamt 205 Mio. Euro.", WIDE),
             header(4) + body(760, WIDE)]
    layers = read(pages)
    assert not any("Anzahl" in e["text"] for e in layers["edges"])            # not at the page edge
    entry = check(QUOTE, layers)
    # the rule of 28.10 (L3) leaves out the repeated table row as a "running header"; its status
    # stays, but the separate check does not confirm it, so a person has to look
    assert entry["status"] == "verified" and entry["level"] == "L3" and "Jahr Anzahl der Fälle" in entry["removed_headers"]
    assert entry["removed_headers_identified"] is False and entry["match_class"] == "NEEDS_MANUAL_REVIEW"
    # the same sentence at the bottom of two pages, but in the body (no gap): not a footer
    pages = [FIRST + body(700, WIDE) + body(120, "Erste Seite.", "Mehr dazu in der Antwort zu Frage 3.") + [FOOTER],
             header(2) + body(760, WIDE) + body(120, "Text", "Mehr dazu in der Antwort zu Frage 3.") + [FOOTER],
             header(3) + body(760, "Ende", WIDE) + [FOOTER]]
    layers = read(pages)
    assert not any(e["text"].startswith("Mehr dazu") for e in layers["edges"])
    entry = check("Mehr dazu in der Antwort zu Frage 3. Ende", layers)
    assert entry["match_class"] == "MATCH_WITH_PAGE_ARTIFACTS"                 # footer and header left out only
    assert {e["text"][:12] for e in entry["page_artifacts_skipped"]} == {"Vorabfassung", "Deutscher Bu"}
    assert check("Text Ende", layers)["match_class"] == "NOT_FOUND"            # body text is never left out


def test_a_bare_number_counts_only_as_the_number_of_its_own_page():
    pages = [FIRST + body(700, WIDE, "Erste Seite.") + [(70, 40, 9, "253", "content")],
             header(2) + body(760, WIDE, "Text") + [(70, 40, 9, "253", "content")],
             header(3) + body(760, "Ende", WIDE) + [(285, 40, 9, "3", "artifact")]]
    layers = read(pages)
    numbers = [e for e in layers["edges"] if e["text"] == "253"]
    assert len(numbers) == 2 and not any(e["identified"] for e in numbers)
    assert [e["identified"] for e in layers["edges"] if e["text"] == "3"] == [True]


def test_a_footer_that_a_tagged_pdf_has_as_content_is_not_left_out():
    pages = recurring_footer_pages()
    for page in pages:
        page[-1] = FOOTER[:4] + ("content",)
    layers = read(pages, tagged=True)
    footers = [e for e in layers["edges"] if e["text"].startswith("Vorabfassung")]
    assert len(footers) == 4 and all(e["evidence"]["in_structure_tree"] and not e["identified"] for e in footers)
    entry = check(QUOTE, layers)
    assert entry["match_class"] == "NEEDS_MANUAL_REVIEW" and entry["page_artifacts_would_skip"]
    assert "page_artifacts_skipped" not in entry


def test_more_than_one_match_needs_a_person_in_both_modes():
    pages = recurring_footer_pages()
    pages[3] = header(4) + body(760, WIDE, "Die Summe der Erstattungen betrug") + [FOOTER]
    pages.append(header(5) + body(760, "insgesamt 205 Mio. Euro.", WIDE) + [FOOTER])
    entry = check(QUOTE, read(pages))
    assert entry["match_class"] == "NEEDS_MANUAL_REVIEW" and entry["page_artifacts_candidate_pages"] == [[2, 3], [4, 5]]
    assert "page_artifacts_skipped" not in entry
    pages = recurring_footer_pages() + [header(5) + body(760, WIDE, "Weiter auf Seite drei.")]
    entry = check("Weiter auf Seite drei.", read(pages))
    assert entry["status"] == "verified" and entry["occurrences"] == 2 and entry["match_class"] == "NEEDS_MANUAL_REVIEW"
    # the wording is in the PDF, but no location is chosen: no page, no wording, every match listed
    assert entry["localization"] == "ambiguous" and entry["pages"] is None and "pdf_wording" not in entry
    assert entry["ambiguous_pages"] == [[3], [5]]
    one = check(QUOTE.replace("insgesamt 205 Mio. Euro.", "").strip(), read(recurring_footer_pages()))
    assert one["localization"] == "unique" and one["pages"] == [2] and one["pdf_wording"]


def test_page_breaks_are_described_for_showing_them_in_another_text():
    layers = read([FIRST + body(700, WIDE, "15 genossenschaftliche Kredit-") + FOOTNOTE,
                   header(2) + body(760, "institute sowie 20 private Finanzinstitute.", WIDE)])
    (only,) = layers["page_layout"]["breaks"]
    assert only["after_page"] == 1 and only["end_text"].endswith("den Fragetext.")
    assert only["start_text"].startswith("institute sowie")                  # without the running header


def test_a_location_is_unique_only_if_both_readings_of_the_pdf_agree():
    """Review 30.10.: the reading order finds the quote once, the layout reading (lines as
    printed) also in a table row - that is not a unique location. The same occurrence seen
    in both readings counts once."""
    table = ([(70, 600 - 14 * i, 11, y, "content") for i, y in enumerate(["2020", "2021", "2022"])]
             + [(400, 600 - 14 * i, 11, v, "content") for i, v in enumerate(["7", "14", "12"])])
    layers = read([FIRST + body(700, WIDE, "Im Jahr 2021 14 Fälle, so die Zählung.", "Tabelle 1") + table])
    assert len(gold.find_all("2021 14", layers["reading_order"])[1]) == 1
    entry = check("2021 14", layers)
    assert entry["status"] == "verified" and entry["level"] == "L0"           # the wording is there, as before
    assert entry["localization"] == "ambiguous" and entry["pages"] is None and "pdf_wording" not in entry
    assert entry["occurrences"] == 2 and entry["match_class"] == "NEEDS_MANUAL_REVIEW"
    assert entry["views"] == {"reading_order": [[1]], "layout": [[1], [1]]}
    one = check("Im Jahr 2021 14 Fälle", layers)                              # in both readings, once
    assert one["localization"] == "unique" and one["occurrences"] == 1 and one["pages"] == [1]
    assert one["views"] == {"reading_order": [[1]], "layout": [[1]]}


def test_readings_that_put_a_quote_on_different_pages_are_not_a_location():
    entry = gold.localize({"reading_order": [[2]], "layout": [[3]]})
    assert entry == {"localization": "conflicting", "occurrences": 1, "pages": None, "candidate_pages": [[2], [3]],
                     "views": {"reading_order": [[2]], "layout": [[3]]}}
    # review 31.10.: every page of every reading is kept (page 3 must not disappear)
    entry = gold.localize({"reading_order": [[1], [2]], "layout": [[1], [3]]})
    assert entry["localization"] == "ambiguous" and entry["ambiguous_pages"] == [[1], [2], [3]]
    assert entry["occurrences"] == 2 and entry["pages"] is None                # a lower bound, documented
    assert gold.localize({"reading_order": [[2]], "layout": []}) == {
        "localization": "unique", "occurrences": 1, "pages": [2], "views": {"reading_order": [[2]], "layout": []}}

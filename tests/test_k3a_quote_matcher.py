"""K3a (audit II, finding B-10; implementation order #198 version 2.1, section 4.7): acceptance test T7 (b) to (f),
what the quote matching finds. T7 (a), the time it takes, is ``test_k3a_pattern_runtime.py``.

The matcher that replaced the regular expression of ``source_text.quote_pattern`` must find the same places, choose
the same one, follow the same case rule and give the same positions (contract 4.7, points 2 to 5). Every expected
place in this file is written out by hand; none is computed by the old expression or by the matcher.

Two kinds of test, said at each:

- **guard**: the behaviour before the change is the specification; the test held on ``e65bf29`` with the regular
  expression and must hold unchanged with the matcher.
- **new rule**: the input limit of decision E-3 (4.7, point 6), which did not exist before; these tests failed on
  ``e65bf29`` (a quote of 2,001 characters was stored).
"""

import html
import json
import re

import pytest

from fixed_rules import FixedRules
from model_runs import proven
from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases import report
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data import output
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import articles as articles_module, cli as knowledge_cli, erasure, marks, texts
from open_intelligence.knowledge import store as store_module
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_export import AUTHORITY as EXPORT_AUTHORITY, OPEN, review_and_approve, store_original
from test_knowledge import AUTHORITY, put
from test_redaktion import client, option, post

SHY, STX, FF = "­", "\x02", "\x0c"
HTML = source_text.HTML_TEXT
X = erasure.DELETED


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def knowledge(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def spans(quote: str, text: str, representation: str = "") -> list[tuple[int, int]]:
    return [found.span() for found in source_text.quote_pattern(quote, representation).finditer(text)]


def evidence_row(knowledge, evidence: int) -> dict:
    with knowledge._db() as db:
        return dict(db.execute("SELECT * FROM evidence WHERE id = ?", (evidence,)).fetchone())


# -- T7 (b): the same language, hand-written places (guards) ---------------------------------------------------------

# (what it shows, quote, text, representation, every place from the left)
PLACES = [
    ("white space of any kind between words", "Kostendeckel von 10 Promille",
     "ein Kostendeckel   von\n10 Promille gilt", "", [(4, 34)]),
    ("a hyphen of the quote is required: found with it", "Kosten-Nutzen", "die Kosten-Nutzen-Rechnung", "", [(4, 17)]),
    ("a hyphen of the quote is required: not found without it", "Kosten-Nutzen", "die KostenNutzen-Rechnung", "",
     []),
    ("a required hyphen beside one optional one on each side, never two", "Kosten-Nutzen",
     "Kosten---Nutzen und Kosten----Nutzen", "", [(0, 15)]),
    ("one hyphen of the text may be skipped inside a word, two may not", "KostenNutzen",
     "die Kosten-Nutzen und Kosten--Nutzen", "", [(4, 17)]),
    ("a hyphen at the end of a line", "Kostendeckel", "ein Kosten-\ndeckel gilt", "", [(4, 18)]),
    ("a hyphen at the end of a line, the next line indented", "Kostendeckel", "Kosten-\n   deckel", "", [(0, 17)]),
    ("U+00AD inside a word, and U+0002 with a space after it", "Kostendeckel",
     f"ein Kosten{SHY}deckel und Kosten{STX} deckel", "", [(4, 17), (22, 36)]),
    ("U+0002 at the end of a line", "untere Einkommensgruppen", f"untere Einkommens{STX}\n gruppen", "", [(0, 27)]),
    ("two hyphen characters in one gap are not skipped", "Kostendeckel", f"Kosten-{SHY}deckel", "", []),
    ("white space before the hyphen character is not skipped", "Kostendeckel", "Kosten -deckel", "", []),
    ("a hyphen character is no white space between words, and none is skipped beside a word gap", "Kosten deckel",
     "Kosten-deckel Kosten -deckel Kosten- deckel Kosten  deckel", "", [(44, 58)]),
    ("the quote ends with a hyphen: the longest reading", "Renten-", "Renten- und Renten-- und Renten", "",
     [(0, 7), (12, 20)]),
    ("the quote begins with a hyphen", "- Punkt eins", "x\n- Punkt eins\n-- Punkt eins", "", [(2, 14), (16, 28)]),
    ("a hyphen at the end of a word of the quote", "Ein- und Ausgaben",
     "die Ein- und Ausgaben, die Ein-\nund Ausgaben, die Ein--  und Ausgaben", "", [(4, 21), (27, 44), (50, 69)]),
    ("a hyphen as a word of its own", "a - b", "a - b, a  -  b, a- b, a -b", "", [(0, 5), (7, 14)]),
    ("a quote of hyphens only: each place takes five of them, places do not overlap", "---", "a ------- b", "",
     [(2, 7)]),
    ("a page break is white space between words", "größer als", f"Seite 1 größer{FF}als Seite 2 größer als", "",
     [(8, 18), (27, 37)]),
    ("upper and lower case differ when a quote is checked", "Straße", "STRASSE Straße straße", "", [(8, 14)]),
    ("HTML: exactly one space or line break between words", "Kostendeckel von",
     "ein Kostendeckel von und Kostendeckel\nvon und Kostendeckel  von", HTML, [(4, 20), (25, 41)]),
    ("HTML: any other white space is none", "a b", "a\tb a\nb a  b", HTML, [(4, 7)]),
    ("HTML: only U+00AD inside a word, one of it", "Kostendeckel",
     f"ein Kosten{SHY}deckel und Kosten-deckel und Kosten{SHY}{SHY}deckel", HTML, [(4, 17)]),
    ("HTML: no white space after U+00AD", "Kostendeckel", f"Kosten{SHY}\ndeckel", HTML, []),
    ("HTML: U+00AD of the quote is required, a second one beside it is skipped", f"Kosten{SHY}deckel",
     f"ein Kosten{SHY}deckel und Kostendeckel und Kosten{SHY}{SHY}deckel", HTML, [(4, 17), (39, 53)]),
    ("HTML: a hyphen is an ordinary character there", "Kosten-Nutzen", "Kosten-Nutzen Kosten--Nutzen", HTML,
     [(0, 13)]),
    ("an empty quote stands before every character and at the end, as the empty expression does", "", "ab", "",
     [(0, 0), (1, 1), (2, 2)]),
]


@pytest.mark.parametrize("quote, text, representation, expected",
                         [pytest.param(*case[1:], id=case[0]) for case in PLACES])
def test_a_quote_is_found_at_the_places_written_out_by_hand(quote, text, representation, expected):
    """Guard, T7 (b). ``finditer`` gives every place, ``search`` the first, ``fullmatch`` holds for each place
    as it stands and for nothing with one more character."""
    pattern = source_text.quote_pattern(quote, representation)
    assert [found.span() for found in pattern.finditer(text)] == expected
    first = pattern.search(text)
    assert (first.span() if first else None) == (expected[0] if expected else None)
    for start, end in expected:
        assert pattern.fullmatch(text[start:end])
        if end > start:
            assert first.group() == text[expected[0][0]:expected[0][1]]
            assert pattern.fullmatch(text[start:end] + "x") is None


def test_a_match_serves_the_callers_as_a_match_of_re_does():
    """Guard: what the callers read of the result (``span``, ``start``, ``end``, ``group``, truth, ``None``), and
    the expression of the same language that a K2 test compiles from ``pattern``."""
    pattern = source_text.quote_pattern("Kosten-Nutzen im Depot")
    found = pattern.search("x Kosten-\n-Nutzen  im De-\npot y")
    assert found and (found.span(), found.start(), found.end()) == ((2, 29), 2, 29)
    assert found.group() == "Kosten-\n-Nutzen  im De-\npot"
    assert pattern.search("Kosten Nutzen im Depot") is None and pattern.fullmatch("Kosten-Nutzen im Depot x") is None
    assert re.compile(pattern.pattern).search("x Kosten-\n-Nutzen  im De-\npot y").span() == (2, 29)
    assert re.compile(source_text.quote_pattern("a b", HTML).pattern).search("a  b a\nb").span() == (5, 8)


def test_a_stored_quote_is_checked_at_its_own_span_whichever_reading_that_was():
    """Guard, T7 (c): ``_verify_quote`` asks whether the stored span is a place of the quote. A quote that ends
    with a hyphen has two such spans from one start; either stays valid, a span one character off does not."""
    import types
    text = "Die Renten-- steigen."
    for span, state in (((4, 11), "ok"), ((4, 12), "ok"), ((4, 10), "changed"), ((4, 13), "changed"),
                        ((3, 11), "changed")):
        stored = types.SimpleNamespace(read_text=lambda version: text,
                                       text_version=lambda version: {"representation": ""})
        row = {"quote_status": "verified", "text_version": 1, "quote": "Renten-", "char_start": span[0],
               "char_end": span[1]}
        assert KnowledgeStore._verify_quote(stored, row)[0] == state, span


# -- T7 (c) and (e): stored evidence, positions and pages on a real store (guards) -----------------------------------

PAGES = ("Größe – erste Seite, naïve Čeština." + FF + "Zweite Seite: 中文 und der Kosten-\ndeckel größer" + FF
         + "als gedacht – Ende.")
# quote -> (char_start, char_end, byte_start, byte_end, page): counted by hand (ö, ß, ï, Č, š two bytes; – and
# each of 中文 three; the form feed one)
POSITIONS = {
    "naïve Čeština": (21, 34, 25, 41, 1),
    "中文 und": (50, 56, 57, 67, 2),
    "Kostendeckel größer als gedacht": (61, 94, 72, 107, 2),      # a line-end hyphen and a page break inside
}


def test_positions_bytes_and_pages_with_multi_byte_characters_and_page_breaks(root, knowledge):
    """Guard, T7 (e) and (c): a new quote gets the character and byte positions and the page written out above
    (``_prepare_quote``), the evidence stores exactly them, and the stored evidence is verified at that span."""
    original = import_original(context(root, "fall"), AUTHORITY, content=PAGES.encode(), name="seiten.txt").retrieval
    claim = knowledge.add_claim("Das Dokument sagt etwas.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    for quote, (start, end, byte_start, byte_end, page) in POSITIONS.items():
        version, check = knowledge._prepare_quote({"sha256": original.sha256, "quote": quote}, actor="tester")
        assert (check["status"], check["start"], check["end"], check["byte_start"], check["byte_end"],
                check["page"]) == ("verified", start, end, byte_start, byte_end, page), quote
        assert PAGES.encode()[byte_start:byte_end].decode() == PAGES[start:end] and texts.page_of(PAGES, start) == page
        added = knowledge.add_quote(claim, sha256=original.sha256, quote=quote, actor="tester")
        row = evidence_row(knowledge, added["evidence"])
        assert (row["quote_status"], row["char_start"], row["char_end"], row["byte_start"], row["byte_end"],
                row["page"]) == ("verified", start, end, byte_start, byte_end, page), quote
        assert knowledge._verify_quote(row) == ("ok", f"at characters {start}–{end} of text version {version['id']}")
    assert knowledge.status(claim)["quote"] == "verified"
    # the same span no longer verifies a quote that does not stand there
    row = {**row, "quote": "Kostendeckel kleiner als gedacht"}
    assert knowledge._verify_quote(row)[0] == "changed"


def test_stored_evidence_from_an_html_text_stays_verified_at_its_span(root, knowledge):
    """Guard, T7 (c), the HTML branch: the quote is found in the HTML text extraction with a soft hyphen in the
    text, stored with its span, and verified there with that version's rule."""
    page = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>T</title></head><body>'
            "<p>Der Verband fordert<br>einen Kosten&shy;deckel.</p><p>Zweiter Absatz.</p></body></html>").encode()
    original = import_original(context(root, "fall"), AUTHORITY, content=page, name="seite.html").retrieval
    claim = knowledge.add_claim("Die Seite sagt etwas.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    added = knowledge.add_quote(claim, sha256=original.sha256, quote="fordert einen Kostendeckel", actor="tester")
    row = evidence_row(knowledge, added["evidence"])
    assert knowledge.read_text(row["text_version"]) == f"Der Verband fordert\neinen Kosten{SHY}deckel.\n\nZweiter Absatz."
    assert (row["quote_status"], row["char_start"], row["char_end"]) == ("verified", 12, 39)
    assert knowledge._verify_quote(row)[0] == "ok" and knowledge.status(claim)["quote"] == "verified"
    across = knowledge.add_quote(claim, sha256=original.sha256, quote="Kostendeckel. Zweiter Absatz.", actor="tester")
    assert across["status"] == "not_found"                       # never across the empty line between two blocks


# -- T7 (d): the erasure, in any letter case (guards) --------------------------------------------------------------

# (what it shows, wording, text, the text after the erasure)
ERASED = [
    ("any letter case, with a line-end hyphen, a soft hyphen and wide white space",
     "Der Verband fordert einen Kostendeckel",
     f"A: DER VER-\nBAND   fordert EINEN Kosten{SHY}DECKEL. B: der verband fordert einen kostendeckel!",
     f"A: {X}. B: {X}!"),
    ("ß is ß and ẞ, never ss (no length changes)", "Straße und Maß sind groß",
     "1 STRASSE UND MASS SIND GROSS 2 STRAßE UND MAß SIND GROß 3 STRAẞE UND MAẞ SIND GROẞ 4 straße und maß sind groß 5",
     f"1 STRASSE UND MASS SIND GROSS 2 {X} 3 {X} 4 {X} 5"),
    ("İ, I, ı and i are one letter for the erasure, as for re.IGNORECASE", "İstanbul ist eine Stadt",
     "1 istanbul ist eine stadt 2 ISTANBUL IST EINE STADT 3 ıstanbul ıst eıne stadt 4 İSTANBUL İST EİNE STADT 5 "
     "Istanbul ist keine Stadt",
     f"1 {X} 2 {X} 3 {X} 4 {X} 5 Istanbul ist keine Stadt"),
    ("Greek: Σ, σ and ς are one letter; an accent is not dropped", "Σίσυφος σς και άλλα λόγια",
     "1 ΣΊΣΥΦΟΣ ΣΣ ΚΑΙ ΆΛΛΑ ΛΌΓΙΑ 2 ςίςυφοσ ςσ και άλλα λόγια 3 ΣΙΣΥΦΟΣ ΣΣ ΚΑΙ ΑΛΛΑ ΛΟΓΙΑ",
     f"1 {X} 2 {X} 3 ΣΙΣΥΦΟΣ ΣΣ ΚΑΙ ΑΛΛΑ ΛΟΓΙΑ"),
    ("the Kelvin sign is a k", "Kelvin und Kilogramm sind Einheiten",
     "Kelvin und Kilogramm sind einheiten, kelvin und kilogramm sind Einheiten",
     f"{X}, {X}"),
    ("a hyphen of the wording is required in any case", "Kosten-Nutzen-Rechnung des Verbands",
     "KOSTEN-\nNUTZEN-RECHNUNG DES VERBANDS, kosten--nutzen-rechnung des verbands, KostenNutzen-Rechnung des Verbands",
     f"KOSTEN-\nNUTZEN-RECHNUNG DES VERBANDS, {X}, KostenNutzen-Rechnung des Verbands"),
    ("every place from the left, none overlapping another", "abcabc abcabc abcabc abcabc",
     "abcabc abcabc abcabc abcabc abcabc abcabc abcabc abcabc abcabc", f"{X} {X} abcabc"),
    ("a wording of fewer than 20 characters is not searched", "Kostendeckel", "Der Kostendeckel bleibt.",
     "Der Kostendeckel bleibt."),
]


@pytest.mark.parametrize("wording, text, expected", [pytest.param(*case[1:], id=case[0]) for case in ERASED])
def test_the_erasure_replaces_the_places_written_out_by_hand(wording, text, expected):
    """Guard, T7 (d)."""
    assert erasure.erase_text(erasure.patterns([wording]), text) == expected
    assert erasure.erase_value(erasure.patterns([wording]), json.dumps({"a": [text]}, ensure_ascii=False)) \
        == json.dumps({"a": [expected]}, ensure_ascii=False, sort_keys=True)


def test_a_real_deletion_erases_the_wording_in_any_letter_case(root, knowledge):
    """Guard, T7 (d), through the store: a deleted claim's quote is erased where another claim repeats it in
    another letter case and across a line end, and stays where it differs in one letter."""
    wording = "İstanbul und Σίσυφος zahlen die Straßenmaut"
    original = put(root, f"Der Bericht sagt: {wording}. Mehr nicht.", "bericht.txt")
    claim = knowledge.add_claim("Der Bericht nennt eine Maut.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    assert knowledge.add_quote(claim, sha256=original.sha256, quote=wording, actor="tester")["status"] == "verified"
    repeated = knowledge.add_claim("Wiederholt: ıstanbul UND ςίςυφοσ zahlen die STRAẞEN-\nMAUT, heißt es.",
                                   kind="hypothese", rendering="interpretation", actor="tester")
    other = knowledge.add_claim("Anders: Istanbul und Sisyphos zahlen die Strassenmaut, heißt es.",
                                kind="hypothese", rendering="interpretation", actor="tester")
    knowledge.block("claim", claim, reason="privacy", actor="tester", delete=True)
    with knowledge._db() as db:
        texts_now = {r["id"]: r["text"] for r in db.execute("SELECT id, text FROM claims")}
    assert texts_now[repeated] == f"Wiederholt: {X}, heißt es."
    assert texts_now[other] == "Anders: Istanbul und Sisyphos zahlen die Strassenmaut, heißt es."
    assert knowledge.unfinished_deletions() == []


# -- T7 (f): the input limit of E-3, for newly entered quotes only -------------------------------------------------

LONG_TEXT = " ".join(f"Satz {i} der langen Stellungnahme zum Kostendeckel im Standarddepot." for i in range(1, 61))
AT_LIMIT = LONG_TEXT[1:2001]          # 2,000 characters, as they stand in the text
OVER_LIMIT = LONG_TEXT[:2001]         # 2,001 characters, as they stand in the text


def test_the_test_quotes_have_the_lengths_the_limit_is_about():
    assert (len(AT_LIMIT), len(" ".join(AT_LIMIT.split())), len(OVER_LIMIT), len(" ".join(OVER_LIMIT.split()))) \
        == (2000, 2000, 2001, 2001)
    assert len(LONG_TEXT) == 4070


def stored_over_limit(knowledge, root, monkeypatch) -> tuple[int, int, str]:
    """(claim, evidence, SHA-256 of the original) of a quote of 2,001 characters stored as before the limit
    existed: the limit is lifted while it is added and stands again afterwards."""
    original = put(root, LONG_TEXT, "lang.txt")
    claim = knowledge.add_claim("Die Stellungnahme ist lang.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    with monkeypatch.context() as lifted:
        lifted.setattr(store_module, "MAX_QUOTE_CHARS", 10 ** 9, raising=False)
        added = knowledge.add_quote(claim, sha256=original.sha256, quote=OVER_LIMIT, actor="tester")
    assert added["status"] == "verified"
    return claim, added["evidence"], original.sha256


def test_a_new_quote_as_evidence_has_at_most_2000_characters(root, knowledge):
    """New rule, T7 (f): ``add_quote``. Nothing is stored of the refused quote, not even its text version."""
    original = put(root, LONG_TEXT, "lang.txt")
    claim = knowledge.add_claim("Die Stellungnahme ist lang.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    with pytest.raises(KnowledgeError, match="at most 2000 characters; this one has 2001"):
        knowledge.add_quote(claim, sha256=original.sha256, quote=OVER_LIMIT, actor="tester")
    assert knowledge.status(claim)["evidenced"] is False and knowledge.text_versions_of(original.sha256) == []
    # white space is not counted twice: the limit is about the quote as it is stored
    spaced = OVER_LIMIT[1:].replace(" ", "  \n")
    assert knowledge.add_quote(claim, sha256=original.sha256, quote=spaced, actor="tester")["status"] == "verified"
    assert knowledge.add_quote(claim, sha256=original.sha256, quote=AT_LIMIT, actor="tester")["status"] == "verified"


def test_a_new_verbatim_claim_has_a_quote_of_at_most_2000_characters(root, knowledge):
    """New rule, T7 (f): ``add_verbatim_claim`` and ``add_claim_with_quote``."""
    original = put(root, LONG_TEXT, "lang.txt")
    with pytest.raises(KnowledgeError, match="at most 2000 characters"):
        knowledge.add_verbatim_claim(sha256=original.sha256, quote=OVER_LIMIT, actor="tester")
    with pytest.raises(KnowledgeError, match="at most 2000 characters"):
        knowledge.add_claim_with_quote("Die Stellungnahme ist lang.", kind="quellenaussage", actor="tester",
                                       rendering="sinngemaess", sha256=original.sha256, quote=OVER_LIMIT)
    assert knowledge.claims() == []
    made = knowledge.add_verbatim_claim(sha256=original.sha256, quote=AT_LIMIT, actor="tester")
    assert knowledge.status(made["claim"])["quote"] == "verified"


def test_a_model_proposal_has_quotes_of_at_most_2000_characters(root, knowledge):
    """New rule, T7 (f): evidence a model run proposes is newly entered evidence too; the run is recorded as
    failed and nothing of it is stored."""
    original = put(root, LONG_TEXT, "lang.txt")
    run = {"provider": "ollama", "model": "m", "configuration": {"temperature": 0}, "external": False,
           "inputs": [original.sha256]}
    proposals = [{"text": "Die Stellungnahme ist lang.", "kind": "quellenaussage",
                  "evidence": [{"sha256": original.sha256, "quote": OVER_LIMIT}]}]
    run = proven(knowledge.ctx, knowledge.authority, run, [original.sha256], proposals=proposals)
    result = knowledge.propose(run, proposals, actor="tester", since=output.begin(knowledge.ctx))
    assert result["outcome"] == "failed" and knowledge.claims() == []
    assert "at most 2000 characters" in knowledge.model_run(result["run"])["detail"]


def test_the_command_line_refuses_a_new_quote_of_more_than_2000_characters(root, knowledge, capsys):
    """New rule, T7 (f): ``knowledge evidence add``."""
    original = put(root, LONG_TEXT, "lang.txt")
    claim = knowledge.add_claim("Die Stellungnahme ist lang.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester")
    common = ["--sha256", original.sha256, "--actor", "tester", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(["evidence", "add", str(claim), "--quote", OVER_LIMIT, *common]) != 0
    assert "at most 2000 characters; this one has 2001" in capsys.readouterr().err
    assert knowledge.status(claim)["evidenced"] is False
    assert knowledge_cli.main(["evidence", "add", str(claim), "--quote", AT_LIMIT, *common]) == 0
    assert knowledge.status(claim)["quote"] == "verified"


def test_the_redaktion_refuses_a_new_quote_of_more_than_2000_characters_in_every_form(root, knowledge):
    """New rule, T7 (f): the five forms that take a quote (evidence and verbatim claim on the case and claim
    pages; evidence, verbatim claim and claim with quote on the document page)."""
    original = put(root, LONG_TEXT, "lang.txt")
    knowledge.prepare_text(original.sha256, actor="tester")  # the Redaktion gains no text in a request (4.9)
    cases = CaseStore(context(root, "fall"))
    cases.create("lang", title="Lange Stellungnahme", actor="tester")
    cases.add("lang", original.sha256, role="source", label="Verband", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    claim = knowledge.add_claim("Die Stellungnahme ist lang.", kind="quellenaussage", rendering="sinngemaess",
                                actor="tester", case="lang")
    free = knowledge.add_claim("Auch ohne Fall ist sie lang.", kind="quellenaussage", rendering="sinngemaess",
                               actor="tester")
    c = client(root)
    claim_page = c.get(f"/aussage/{claim}").text
    document = f"/quelle/{original.retrieval_id}"
    forms = [
        (f"/aussage/{claim}/beleg", claim_page, {"doc": option(claim_page, "S1"), "direction": "supports"}),
        ("/fall/lang/woertlich", c.get("/fall/lang").text, {"doc": option(claim_page, "S1")}),
        (f"{document}/beleg", c.get(document).text, {"aussage": str(free), "direction": "supports"}),
        (f"{document}/woertlich", c.get(document).text, {}),
        (f"{document}/aussage", c.get(document).text, {"text": "Sie ist lang.", "kind": "quellenaussage",
                                                       "rendering": "sinngemaess"}),
    ]
    before = len(knowledge.claims())
    for path, page, fields in forms:
        refused = post(c, path, page, quote=OVER_LIMIT, **fields)
        assert refused.status_code == 400, path
        assert "höchstens 2000 Zeichen" in html.unescape(refused.text), path
    assert len(knowledge.claims()) == before
    assert not knowledge.status(claim)["evidenced"] and not knowledge.status(free)["evidenced"]
    for path, page, fields in forms:
        assert post(c, path, page, quote=AT_LIMIT, **fields).status_code == 303, path


def test_a_stored_quote_of_more_than_2000_characters_stays_valid(root, knowledge, monkeypatch):
    """Guard, T7 (f): the limit is never applied to a stored quote (``_verify_quote``, ``verify``)."""
    claim, evidence, _ = stored_over_limit(knowledge, root, monkeypatch)
    row = evidence_row(knowledge, evidence)
    assert len(row["quote"]) == 2001 and (row["char_start"], row["char_end"]) == (0, 2001)
    assert knowledge._verify_quote(row)[0] == "ok"
    status = knowledge.status(claim)
    assert status["quote"] == "verified" and status["quote_today"] == {}
    assert [item["result"] for item in knowledge.verify(claim, actor="tester")] == ["ok"]
    knowledge.assess(claim, decision="confirmed", note="steht so da", actor="tester", state=status["state"])
    assert knowledge.status(claim)["usable"]


def test_an_article_with_a_quote_mark_of_more_than_2000_characters_stays_approvable(tmp_path):
    """Guard, T7 (f): a quote in an article (``marks.resolve``) has no limit; the article is approved and the mark
    is bound to the place of the quote."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    ctx = ScopeContext.workspace(root, "fall", rules=FixedRules({LOCAL_FILE: OPEN}))
    statement = store_original(ctx, LONG_TEXT, "lang.txt")
    cases = CaseStore(ctx)
    cases.create("f", title="F", actor="jutta")
    cases.add("f", statement.sha256, role="source", label="Verband: Stellungnahme", authority=EXPORT_AUTHORITY,
              actor="jutta", found_by=FoundBy.of("manual"))
    articles = Articles(KnowledgeStore(ctx, EXPORT_AUTHORITY))
    articles.create("bericht", title="Bericht", actor="jutta")
    body = f'# Lang\n\nIn der Stellungnahme heißt es: [[S1 > "{OVER_LIMIT}"]]. {{: .einordnung}}\n'
    articles.save("bericht", body, actor="jutta", tools="")
    review_and_approve({"articles": articles}, case="f")
    assert articles.approval("bericht")["status"] == "approved"
    resolved, obstacles = marks.resolve(articles.k, body, "f")
    assert obstacles == [] and resolved[f'S1 > "{OVER_LIMIT}"']["chars"] == [0, 2001]


def test_a_deletion_with_a_wording_of_more_than_2000_characters_erases(root, knowledge, monkeypatch):
    """Guard, T7 (f): the erasure has no limit. The stored long quote is deleted with its claim and erased where
    another claim repeats it in upper case."""
    assert erasure.erase_text(erasure.patterns([OVER_LIMIT]), f"a {OVER_LIMIT.upper()} b") == f"a {X} b"
    claim, _, _ = stored_over_limit(knowledge, root, monkeypatch)
    repeated = knowledge.add_claim(f"Sie schreibt: {OVER_LIMIT.upper()} (und so weiter).", kind="hypothese",
                                   rendering="interpretation", actor="tester")
    knowledge.block("claim", claim, reason="privacy", actor="tester", delete=True)
    with knowledge._db() as db:
        assert db.execute("SELECT text FROM claims WHERE id = ?", (repeated,)).fetchone()[0] \
            == f"Sie schreibt: {X} (und so weiter)."


# -- 4.7, last sentence: the Markdown patterns give the same results (guards) --------------------------------------

# the expressions used before, as the specification of what the linear readers give
OLD_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")
OLD_SEPARATOR = re.compile(r"\|?[\s:|-]+\|?")
OLD_STRONG = re.compile(r"\*\*(.+?)\*\*")
OLD_EMPHASIS = re.compile(r"(?<![*\w])\*(?![\s*])(.+?)(?<![\s*])\*(?![*\w])")
OLD_LABEL = re.compile(r"\s*\{:\s*\.([a-zäöü_]+)\s*\}\s*$")

HEADINGS = [("# Titel", (1, "Titel")), ("## Zwei  Wörter ##", (2, "Zwei  Wörter")), ("#### a #", (4, "a")),
            ("##### fünf", None), ("#ohne Abstand", None), ("#", None), ("# #", (1, "#")), ("#  ###", (1, "#")),
            ("# a # b", (1, "a # b")), ("# a #\tb ##  #", (1, "a #\tb ##")), ("# a #", (1, "a")),
            ("# C# und F#", (1, "C# und F")), ("#\ta", (1, "a")), ("# a\\#", (1, "a\\"))]


@pytest.mark.parametrize("line, expected", HEADINGS)
def test_a_heading_is_read_as_written_out_by_hand(line, expected):
    """Guard: level and text of a heading line, or no heading (then the line is a paragraph)."""
    block = report.markdown_blocks([line], 7)[0]
    assert block == (("h", *expected, 7) if expected else ("p", line, 7))


def test_emphasis_a_table_separator_and_a_label_are_read_as_written_out_by_hand():
    """Guard: the inline patterns of the report and of the article export, the separator line of a table, and the
    label at the end of a passage."""
    renderer = report.Renderer(None, None, "lesefassung")
    for text, expected in (
            ("ein *betontes* Wort", "ein <em>betontes</em> Wort"),
            ("**fett** und *kursiv* und ***beides***", "<strong>fett</strong> und <em>kursiv</em> und "
                                                       "<strong><em>beides</strong></em>"),
            ("2 * 3 * 4 und a*b*c und *offen", "2 * 3 * 4 und a*b*c und *offen"),
            ("*a *b* c*", "<em>a *b</em> c*"), ("(*a*) *b*, *c d*.", "(<em>a</em>) <em>b</em>, <em>c d</em>."),
            ("*a\nb* *c*", "*a\nb* <em>c</em>"), ("*a * b*", "<em>a * b</em>"), ("* a* *b *", "* a* *b *"),
            ("**a* *b**", "<strong>a* *b</strong>"), ("x < *y* & z", "x &lt; <em>y</em> &amp; z")):
        assert renderer.inline(text, 1) == expected, text
    table = ["| a | b |", "|---|:-:|", "| 1 | 2 |"]
    assert report.markdown_blocks(table, 1) == [("table", ["a", "b"], [(["1", "2"], 3)], 1)]
    for separator, is_table in (("| - |", True), ("--", True), (":-:", True), ("|", False), ("| a |", False),
                                ("|---|x", False), ("", False), (" \t ", False), ("| :: |", False)):
        blocks = report.markdown_blocks(["| a |", separator], 1)
        assert (blocks[0][0] == "table") == is_table, separator
    for text, expected in (("Satz. {: .tatsache}", (5, "tatsache")), ("Satz.   {:  .über_leitung }  ", (5, "über_leitung")),
                           ("Satz. {: .tatsache} mehr", None), ("{:.a}", (0, "a")), ("Satz. {: .Tatsache}", None),
                           ("a {: .x} {: .y}", (8, "y")), ("a \t\n {: .x}\n", (1, "x")), ("Satz. {: tatsache}", None)):
        found = articles_module.LABEL.search(text)
        assert (found and (found.start(), found.group(1))) == expected, text
        assert articles_module.LABEL.sub("", text) == (text[:expected[0]] if expected else text)


def test_the_markdown_readers_give_what_the_expressions_used_before_give():
    """Guard: random lines of the characters these patterns look at, read by the product and by the expressions
    used before (kept above as the specification). Deterministic."""
    import random
    rng = random.Random(198)
    renderer = report.Renderer(None, None, "lesefassung")
    alphabet = ["#", "#", " ", " ", "\t", "a", "b", "*", "*", "*", "_", "|", "-", ":", "{", "}", ".", "ä", "\n",
                " ", "1", "{:", " .x}", "**", "\x0c", "é"]
    for _ in range(20000):
        line = "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 14)))
        stripped = line.strip()
        old = OLD_HEADING.match(stripped)
        if stripped and "\n" not in line:           # the reader gets single lines; it strips them itself
            block = report.markdown_blocks([stripped], 1)[0]
            assert (block[0] == "h") == bool(old), repr(line)
            if old:
                assert block == ("h", len(old.group(1)), old.group(2), 1), repr(line)
            is_table = report.markdown_blocks(["| a |", stripped], 1)[0][0] == "table"
            assert is_table == bool(OLD_SEPARATOR.fullmatch(stripped) and "-" in line), repr(line)
        escaped = html.escape(line, quote=False)
        expected = OLD_EMPHASIS.sub(r"<em>\1</em>", OLD_STRONG.sub(r"<strong>\1</strong>", escaped))
        if "[" not in line and "`" not in line:
            assert renderer.inline(line, 1) == expected, repr(line)
        new, old = articles_module.LABEL.search(line), OLD_LABEL.search(line)
        assert (new and (new.span(), new.groups())) == (old and (old.span(), old.groups())), repr(line)
        assert articles_module.LABEL.sub("", line) == OLD_LABEL.sub("", line), repr(line)

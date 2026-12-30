"""No page and no file of a case package shows wording that is hidden at its place in a document (found on
25.12.2026; owner decision 2 of 17.12.2026, #207 Paket 2d: a block for privacy, another reason or an editorial
withdrawal hides the blocked place, the rest of the document goes). Hidden places are those of
``KnowledgeStore.hidden_ranges``, here and in the public area; the package is made from texts without them."""

import json
import re
import sqlite3
import unicodedata

import pytest

from open_intelligence.cases import package as package_mod, report as report_mod
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data import blocks
from open_intelligence.knowledge import labels, store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

from test_case_package import REPORT, cli, fake_pdf, no_network, package, put, root  # noqa: F401  (fixtures)

ALL = OperatorAuthority("jutta", "open-source-research", frozenset(Operation), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
NEAR = "Frau Öztürk-Übelhör äußerte dies vertraulich"      # beside the shared passage; umlauts: more bytes than characters
INSIDE = "Zusammenhang mit der Abwicklung"                 # within the shared passage
OPEN = "Wir schlagen vor"                                  # beside the shared passage, never hidden
STATEMENT = ("Anfangsmarke. " + "Einleitender Absatz über den Verband. " * 20 + NEAR + ". " + OPEN + ": " + SHARED
             + ". Danach folgt ein offener Satz. " + "Schlussbemerkung zu anderen Themen. " * 20)
LAW_NEAR = "Herr Çelik-Müßig schrieb\ndies im Vertrauen"            # in the law, over a line end
LAW = "Begründung. " + LAW_NEAR + ".\n" + SHARED + ".\fZweite Seite. Ende."
WORDS = ("Öztürk", "Übelhör", "vertraulich", "Çelik", "Müßig", "Vertrauen")


@pytest.fixture
def case(root, tmp_path):
    letter = put(root, STATEMENT.encode(), "stellungnahme.txt", "lobbyregister")
    law = put(root, LAW.encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall Paket", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256,
                                              "date": "2026-01-10", "link": "https://example.org/sg1.pdf"}],
                                 "targets": [{"label": "Gesetzentwurf", "sha256": law.sha256, "date": "2026-02-01",
                                              "link": "https://example.org/21-1.pdf"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    return {"letter": letter, "law": law}


def hide(root, sha256, quote, *, workspace="fall", target="evidence", reason="privacy", delete=False):
    k = KnowledgeStore(context(root, workspace), ALL)
    made = k.add_claim_with_quote("Eigene Aussage dazu.", kind="quellenaussage", rendering="sinngemaess",
                                  actor="jutta", sha256=sha256, quote=quote)
    evidence = k.evidence(made["claim"])[0]["id"]
    k.block(target, evidence if target == "evidence" else made["claim"], reason=reason, actor="jutta", delete=delete)
    return k


def everything(out) -> str:
    """Every file of the package as text."""
    return "\n".join(p.read_text(errors="ignore") for p in sorted(out.rglob("*")) if p.is_file())


def documents(out) -> dict:
    return {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}


@pytest.mark.parametrize("options", [{}, {"target": "claim"}, {"reason": "other"}, {"reason": "editorial_withdrawal"},
                                     {"delete": True}, {"workspace": None}],
                         ids=["evidence", "claim", "other", "editorial", "deleted", "public area"])
def test_the_surroundings_of_a_passage_do_not_show_a_hidden_place(root, case, tmp_path, options):
    before = tmp_path / "vorher"
    assert package(root, before, "--no-pdf") == 0
    assert NEAR in (before / "text-S1.html").read_text()          # it stands in the printed surroundings
    hide(root, case["letter"].sha256, NEAR, **options)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    for name in ("text-S1.html", "paar-S1-T1.html"):
        page = (out / name).read_text()
        assert "Öztürk" not in page and "[gesperrt]" in page and OPEN in page and "offener Satz" in page
    assert not any(word in everything(out) for word in WORDS[:3])
    note = documents(out)
    assert note["S1"]["passages_withheld"] is True and "passages_withheld" not in note["T1"]
    assert "ohne gesperrte Stellen" in (out / "quellen.html").read_text()
    assert "ohne gesperrte Stellen" in (out / "freigabe.html").read_text()
    # every page says once that its comparisons are made without these places
    assert all(p.read_text().count(package_mod.WITHHELD_NOTE) == 1 for p in out.glob("*.html"))
    assert package_mod.WITHHELD_NOTE not in everything(before)


def test_a_hidden_place_within_a_shared_passage_is_in_no_page_and_not_in_the_result_data(root, case, tmp_path):
    """The words that differ between two texts stand in ``ergebnis.json`` too."""
    hide(root, case["letter"].sha256, INSIDE)
    hide(root, case["law"].sha256, INSIDE)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    assert "Abwicklung" not in everything(out) and "[gesperrt]" in (out / "paar-S1-T1.html").read_text()


def test_the_same_words_in_another_original_keep_their_place(root, case, tmp_path):
    """A block keeps its scope (owner decision 2): the place in the statement, not the words in the law."""
    hide(root, case["letter"].sha256, INSIDE)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    assert "Abwicklung" not in (out / "text-S1.html").read_text()
    assert "Abwicklung" in (out / "text-T1.html").read_text()
    assert [p.name for p in (out / "originale").iterdir()] == [f"T1-{case['law'].sha256[:12]}.txt"]


def test_an_official_document_goes_as_its_text_without_the_place_and_not_as_its_original(root, case, tmp_path):
    hide(root, case["law"].sha256, LAW_NEAR)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    page = (out / "text-T1.html").read_text()
    assert "[gesperrt]" in page and "Begründung." in page and "Zweite Seite. Ende." in page and ">Seite 2<" in page
    assert not (out / "originale").exists() and not any(word in everything(out) for word in WORDS[3:])
    note = documents(out)["T1"]
    assert note["included"] == "vollständig" and note["passages_withheld"] is True and "file" not in note
    # the release is still checked as one that passes the document on in full
    [recorded] = CaseStore(context(root, "fall")).released("f", ALL)
    assert recorded["holds"]


def test_a_text_given_with_a_permission_goes_without_the_place(root, case, tmp_path):
    hide(root, case["letter"].sha256, NEAR)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf", "--full-text", "S1=Erlaubnis vom 1.12.2026") == 0
    [text] = (out / "originale").glob("S1-*.txt")
    assert "[gesperrt]" in text.read_text() and "Anfangsmarke" in text.read_text()
    sources = (out / "quellen.html").read_text()
    assert f'originale/{text.name}">Text ohne gesperrte Stellen</a>' in sources
    assert f'originale/T1-{case["law"].sha256[:12]}.txt">Original im Paket</a>' in sources
    assert not any(word in everything(out) for word in WORDS[:3])
    assert len(text.read_bytes()) == len(STATEMENT.encode())


def test_an_original_with_a_hidden_quote_in_another_of_its_texts_is_not_copied(root, tmp_path):
    """The file holds every text of the record; the compared one holds nothing hidden."""
    record = json.dumps({"text": "Vorspann. " + NEAR + ".", "b": "Begründung. " + SHARED + "."}, ensure_ascii=False)
    letter = put(root, STATEMENT.replace(NEAR, "Nichts").encode(), "s.txt", "lobbyregister")
    law = put(root, record.encode(), "vorgang.json", "dip", "application/json")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "S", "sha256": letter.sha256}],
                                 "targets": [{"label": "T", "sha256": law.sha256, "json_pointer": "/b"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    k = KnowledgeStore(context(root, "fall"), ALL)
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                  sha256=law.sha256, quote=NEAR)
    assert package(root, tmp_path / "vorher", "--no-pdf") == 0 and "Öztürk" in everything(tmp_path / "vorher")
    k.block("evidence", k.evidence(made["claim"])[0]["id"], reason="privacy", actor="jutta")
    assert package(root, tmp_path / "paket", "--no-pdf") == 0
    assert "Öztürk" not in everything(tmp_path / "paket") and "file" not in documents(tmp_path / "paket")["T1"]


def test_the_places_named_in_the_result_are_right_in_the_original(root, case, tmp_path):
    hide(root, case["letter"].sha256, NEAR)
    hide(root, case["law"].sha256, LAW_NEAR)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    [pair] = json.loads((out / "ergebnis.json").read_text())["pairs"]
    [row] = pair["matches"]
    for side, stored in (("source", STATEMENT), ("target", LAW)):
        (a, b), (x, y) = row[side]["chars"], row[side]["utf8_bytes"]
        assert stored[a:b] == stored.encode()[x:y].decode() == SHARED


def test_the_history_of_a_law_does_not_show_a_hidden_place(root, tmp_path):
    def law(words):
        return ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nProbegesetz\n§ 1\nZiel\n"
                f"Dieses Gesetz regelt die Förderung von Anlagen und {words} für die Dauer von zehn Jahren.\n"
                "§ 2\nInkrafttreten\nDieses Gesetz tritt am Tag nach der Verkündung in Kraft.\n")
    letter = put(root, ("Vorab: " + NEAR + ". Zu § 1 begrüßen wir das Ziel. Ende.").encode(), "s.txt",
                 "lobbyregister")
    first = put(root, law("die geheime Zusatzklausel Nordlicht").encode(), "v1.txt", "dip")
    second = put(root, law("die offene Zusatzklausel").encode(), "v2.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "S", "sha256": letter.sha256, "date": "2026-01-15"}],
                                 "targets": [{"label": "Entwurf", "sha256": first.sha256, "date": "2026-01-01",
                                              "kind": "gesetzentwurf"},
                                             {"label": "Beschluss", "sha256": second.sha256, "date": "2026-03-01",
                                              "kind": "gesetzesbeschluss"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    assert package(root, tmp_path / "vorher", "--no-pdf") == 0
    before = "".join(p.read_text() for p in (tmp_path / "vorher").glob("vorschrift-*.html"))
    assert "Nordlicht" in before and "Öztürk" in before         # the text of the version, and what surrounds a citation
    hide(root, first.sha256, "geheime Zusatzklausel Nordlicht")
    hide(root, letter.sha256, NEAR)
    assert package(root, tmp_path / "paket", "--no-pdf") == 0
    after = "".join(p.read_text() for p in (tmp_path / "paket").glob("vorschrift-*.html"))
    assert "[gesperrt]" in after and "offene" in after
    assert "Nordlicht" not in everything(tmp_path / "paket") and "Öztürk" not in everything(tmp_path / "paket")


# -- reports, print versions and PDFs ------------------------------------------------------------------------

def report(tmp_path, quote):
    path = tmp_path / "bericht.md"
    path.write_text(re.sub(r"\n## Worum es geht.*", f'\n## Worum es geht\n\nEs heißt: [[S1 > "{quote}"]].\n', REPORT,
                           flags=re.S), encoding="utf-8")
    return str(path)


def test_a_report_quotes_beside_a_hidden_place_and_its_print_version_does_not_show_it(root, case, tmp_path, fake_pdf):
    hide(root, case["letter"].sha256, NEAR)
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", report(tmp_path, OPEN)) == 0
    [printed] = fake_pdf
    assert OPEN in printed and "ausgelassen" in printed and not any(word in printed for word in WORDS)
    assert not any(word in everything(out) for word in WORDS[:3])
    [quote] = json.loads((out / "freigabe.json").read_text())["reports"][0]["quotes"]
    assert STATEMENT.encode()[quote["byte_start"]:quote["byte_end"]].decode() == OPEN


@pytest.mark.parametrize("quote", ["Öztürk", "vertraulich. Wir schlagen vor", "[gesperrt]", "Verband. [gesperrt]"],
                         ids=["within it", "over its end", "the mark itself", "the mark and words before it"])
def test_a_report_that_quotes_a_hidden_place_is_refused(root, case, tmp_path, fake_pdf, capsys, quote):
    hide(root, case["letter"].sha256, NEAR)
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", report(tmp_path, quote)) != 0
    said = capsys.readouterr().err
    assert report_mod.HIDDEN_THERE in said and "Öztürk" not in said and not out.exists()


# -- what changes meanwhile, and what cannot be read ---------------------------------------------------------

@pytest.mark.parametrize("document, quote", [("letter", NEAR), ("law", LAW_NEAR)])
def test_a_quote_hidden_while_the_package_is_made_refuses_it(root, case, tmp_path, monkeypatch, capsys, document,
                                                             quote):
    real = package_mod.coverage.build

    def build(*args):                       # after the pages were made, before the decision
        hide(root, case[document].sha256, quote)
        return real(*args)
    monkeypatch.setattr(package_mod.coverage, "build", build)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") != 0
    assert "what is hidden of a document of case f changed" in capsys.readouterr().err
    assert not out.exists() and CaseStore(context(root, "fall")).releases("f") == []


@pytest.mark.parametrize("workspace", ["fall", None], ids=["workspace", "public area"])
@pytest.mark.parametrize("error", [KnowledgeError("its wording cannot be read"), sqlite3.OperationalError("disk")],
                         ids=["wording", "database"])
def test_hidden_quotes_that_cannot_be_read_refuse_the_package(root, case, tmp_path, monkeypatch, capsys, workspace,
                                                              error):
    hide(root, case["letter"].sha256, NEAR, workspace=workspace)
    scope, real = context(root, workspace).scope, KnowledgeStore.hidden_ranges

    def ranges(self, *args):
        if self.ctx.scope == scope:
            raise error
        return real(self, *args)
    monkeypatch.setattr(KnowledgeStore, "hidden_ranges", ranges)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") != 0
    said = capsys.readouterr().err
    assert "cannot be told now, so no package is made" in said and not out.exists()
    if isinstance(error, sqlite3.Error):    # its kind, never what the database says
        assert "OperationalError" in said and "disk" not in said


def test_a_knowledge_database_that_is_a_link_is_not_taken_for_none(root, case):
    ctx = context(root, "fall")
    path = ctx.directory / "wissen.sqlite3"
    KnowledgeStore(ctx, ALL).claims()
    path.rename(path.with_suffix(".weg"))
    assert knowledge_store.hidden_places(ctx, ALL, case["letter"].sha256, STATEMENT) == ((), ())
    path.symlink_to(path.with_suffix(".fehlt"))
    with pytest.raises(KnowledgeError):
        knowledge_store.hidden_places(ctx, ALL, case["letter"].sha256, STATEMENT)


# -- the text without the places -----------------------------------------------------------------------------

@pytest.mark.parametrize("hidden", ["geheim", "ä", "äöüß", "Müller, geb. Özdemir", "ein langer Satz\nüber zwei Zeilen",
                                    "kurz\neine Zeile mit genug Platz\fnächste Seite", "eins\r\nund die zweite Zeile",
                                    "ö\nü", "\n", "€ 100 – 𝔄 und 😀 dabei"])
def test_every_other_place_keeps_its_characters_bytes_lines_and_pages(hidden):
    text = "Vorn ü " + hidden + " hinten ß"
    start, end = 7, 7 + len(hidden)
    shown = knowledge_store.without_places(text, [(start, end)])
    assert shown[:start] == text[:start] and shown[end:] == text[end:] and len(shown) == len(text)
    assert len(shown[:end].encode()) == len(text[:end].encode())
    assert [i for i, c in enumerate(shown) if c in "\r\n\f"] == [i for i, c in enumerate(text) if c in "\r\n\f"]
    left = shown[start:end].translate({ord(c): None for c in "\r\n\f \u00a0\u2003\U000e0020"})
    assert "[gesperrt]".startswith(left) and (left == "[gesperrt]" or len(hidden) < 20)


def test_a_mark_that_fits_no_line_stands_cut_in_the_one_with_most_room():
    assert knowledge_store.without_places("aa\nbbbbb\ncc", [(0, 11)]) == "  \n[gesp\n  "


def test_a_place_hidden_in_the_public_area_before_one_of_the_workspace_is_left_out(root, case, tmp_path):
    hide(root, case["letter"].sha256, "Danach folgt ein offener Satz")
    hide(root, case["letter"].sha256, NEAR, workspace=None)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    said = everything(out)
    assert "Öztürk" not in said and "offener Satz" not in said and OPEN in said


def test_hidden_places_that_meet_are_left_out_once(root, case):
    letter = case["letter"].sha256
    hide(root, letter, NEAR)
    hide(root, letter, "vertraulich. " + OPEN)
    hide(root, letter, NEAR, workspace=None)
    found = knowledge_store.hidden_places(context(root, "fall"), ALL, letter, STATEMENT)
    start = STATEMENT.index(NEAR)
    assert found.ranges == ((start, STATEMENT.index(OPEN) + len(OPEN)),) and len(found.quotes) == 3
    assert knowledge_store.without_places(STATEMENT, found.ranges).count("[gesperrt]") == 1


@pytest.mark.parametrize("ranges, joined", [([(3, 9), (9, 12)], ((3, 12),)), ([(3, 12), (4, 6)], ((3, 12),)),
                                            ([(3, 6), (8, 9)], ((3, 6), (8, 9)))], ids=["touching", "within", "apart"])
def test_places_are_joined_where_they_meet(monkeypatch, root, case, ranges, joined):
    hide(root, case["law"].sha256, INSIDE)
    monkeypatch.setattr(KnowledgeStore, "hidden_ranges", lambda self, *args: ranges)
    assert knowledge_store.hidden_places(context(root, "fall"), ALL, case["law"].sha256, LAW).ranges == joined


def test_a_hidden_place_that_is_not_found_in_the_text_read_today_refuses(root, case, tmp_path, monkeypatch, capsys):
    """The text version of the quote was made by an earlier tool, today's reads the words differently."""
    hide(root, case["letter"].sha256, NEAR)
    real = package_mod.source_text.text_of

    def today(retrieval, content, pointer=None):
        text, representation = real(retrieval, content, pointer)
        return text.replace("Öztürk-Übelhör", "Öztiirk-Übelhör"), representation
    monkeypatch.setattr(package_mod.source_text, "text_of", today)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") != 0
    said = capsys.readouterr().err
    assert "is not found for certain in the text as it is read today" in said and "Öztürk" not in said and not out.exists()


def test_a_field_of_a_record_is_told_from_its_text_however_the_text_is_named(root):
    """Without a pointer the text of a JSON record is its field ``/text``."""
    text = "Begründung. " + SHARED + "."
    sha = put(root, json.dumps({"titel": NEAR, "text": text}).encode(), "v.json", "dip", "application/json").sha256
    ctx, k = context(root, "fall"), KnowledgeStore(context(root, "fall"), ALL)
    made = [k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta", sha256=sha,
                                   quote=quote, pointer=field) for quote, field in ((NEAR, "/titel"), (INSIDE, ""))]
    k.block("evidence", k.evidence(made[0]["claim"])[0]["id"], reason="privacy", actor="jutta")
    assert knowledge_store.hidden_places(ctx, ALL, sha, text, "JSON field /text").ranges == ()
    k.block("evidence", k.evidence(made[1]["claim"])[0]["id"], reason="privacy", actor="jutta")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(ctx, ALL, sha, text.replace("Abwicklung", "Abwickluug"), "JSON field /text")


def test_every_place_of_the_words_is_left_out_of_another_reading(root):
    text = "Erst Öztürk-Übelhör privat. Dann Öztürk-Übelhör öffentlich."
    sha, ctx = put(root, text.encode(), "s.txt", "lobbyregister").sha256, context(root, "fall")
    hide(root, sha, "Öztürk-Übelhör")
    with pytest.raises(KnowledgeError, match="not found for certain"):       # which of them is lost, nobody can tell
        knowledge_store.hidden_places(ctx, ALL, sha, text.replace("Öztürk", "Öztiirk", 1))
    for today in (text + " –", text.replace("-", "\u2011", 1), text.replace("-", "-\n", 1)):
        assert len(knowledge_store.hidden_places(ctx, ALL, sha, today).ranges) == 2


# A quote typed as a person reads it, and how the stored text spells the same words.
SPELLED = {"hyphen at the line end": ("Öztürk-Übelhör", "Öztürk-\nÜbelhör"),
           "decomposed": (NEAR, unicodedata.normalize("NFD", NEAR)),
           "decomposed at its end": ("Herr Übelhör-René", unicodedata.normalize("NFD", "Herr Übelhör-René")),
           "zero width space": ("Öztürk-Übelhör", "Öztürk-\u200bÜbelhör"),
           "quotation marks": ('Übelhör "ganz vertraulich"', "Übelhör „ganz vertraulich“")}
WHOLE, SPLIT = "Öztürk-Übelhör", "Öztürk-\nÜbelhör"


@pytest.mark.parametrize("reading", [
    "Vorab: Frau {} ist seit dem Sommer krank. Am Fuß der Seite: {}.",
    "{} ist krank. Kontakt über das Büro: {}",                                       # at the start and the end
    "Ansprechpartnerin des Verbandes ist Frau {}, krank. Ansprechpartnerin des Verbandes ist Frau {}, Telefon 1.",
    "Name: " + "." * 400 + "{}" + "_" * 400 + " krank. Name: " + "." * 400 + "{}" + "_" * 400],
    ids=["apart", "ends", "same words before", "form"])
def test_a_place_that_is_split_today_is_left_out_like_the_one_found_anew(root, reading):
    """As many places as before, but another of them is in one piece."""
    sha, ctx = put(root, reading.format(WHOLE, SPLIT).encode(), "s.txt", "lobbyregister").sha256, context(root, "fall")
    hide(root, sha, WHOLE)
    today = reading.format(SPLIT, WHOLE)
    shown = knowledge_store.without_places(today, knowledge_store.hidden_places(ctx, ALL, sha, today).ranges)
    assert "belhör" not in shown and "Öztürk" not in shown and shown.count("krank") == 1


@pytest.mark.parametrize("today, found", [
    ("Hier steht etwas ganz anderes, denn Meier ist gesund.", False),                # other words on both sides
    ("Der Vorstand in Berlin teilt mit: Meier kommt nicht mehr ins Amt.", False),    # the same before it only
    ("Es heißt, Meier ist seit Mai krank und kommt nicht wieder.", False),           # the same after it only
    ("Meier", False),
    ("DER VORSTAND, in Berlin, teilt mit\nMeier: ist seit Mai krank, und kommt nicht wieder.", True)],
    ids=["neither", "before", "after", "alone", "both"])
def test_the_words_beside_a_place_tell_whether_it_is_the_one(root, today, found):
    text = "Der Vorstand in Berlin teilt mit: Meier ist seit Mai krank und kommt nicht wieder."
    sha, ctx = put(root, text.encode(), "s.txt", "lobbyregister").sha256, context(root, "fall")
    hide(root, sha, "Meier")
    if found:
        assert len(knowledge_store.hidden_places(ctx, ALL, sha, today).ranges) == 1
    else:
        with pytest.raises(KnowledgeError, match="not found for certain"):
            knowledge_store.hidden_places(ctx, ALL, sha, today)


@pytest.mark.parametrize("earlier, today", [
    ("Der Vorstand sagt am Ende: Meier", "Hier stehen ganz andere Worte davor: Meier"),
    ("Meier fehlt seit dem Sommer im Amt.", "Meier ist gesund und kommt am Montag."),
    ("Ansprechpartner des Verbandes ist Meier, Berlin. " * 2, "Ansprechpartner des Verbandes ist Meier, Berlin. "
                                                              "Ansprechpartner des Verbandes ist Meler, Berlin.")],
    ids=["both at the end", "both at the start", "one of two like places misread"])
def test_a_place_that_may_be_another_refuses(root, earlier, today):
    sha = put(root, earlier.encode(), "s.txt", "lobbyregister").sha256
    hide(root, sha, "Meier")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(context(root, "fall"), ALL, sha, today)


@pytest.mark.parametrize("today", [
    ("{}x{}☐{}", "a box read as a letter"), ("{}☑{}{}", None)], ids=["ticked box read as a letter", "other box lost"])
def test_a_like_place_does_not_stand_for_one_read_differently_today(root, today):
    """Two like blocks of a form: that of the other person is found again, that of the hidden place is not."""
    block = "Mitglied der folgenden Partei oder Vereinigung, Gewerkschaft: "
    after = " Weitere Angaben zur Person macht der Verband auf der nächsten Seite. "
    text, (form, refused) = "Meier, " + block + "☒" + after + "Schulz, " + block + "☐" + after, today
    sha, ctx = put(root, text.encode(), "s.txt", "lobbyregister").sha256, context(root, "fall")
    hide(root, sha, "Gewerkschaft: ☒")
    read = form.format("Meier, " + block, after + "Schulz, " + block, after)
    if refused:
        with pytest.raises(KnowledgeError, match="not found for certain"):
            knowledge_store.hidden_places(ctx, ALL, sha, read)
    else:
        assert "☑" not in knowledge_store.without_places(read, knowledge_store.hidden_places(ctx, ALL, sha, read).ranges)


def test_a_place_not_certain_in_one_field_names_only_this_field(root, tmp_path, monkeypatch, capsys):
    record = put(root, json.dumps({"a": "Erstes Feld. " + SHARED, "b": "Meier fehlt. " + SHARED}).encode(), "s.json",
                 "lobbyregister", "application/json").sha256
    law = put(root, LAW.encode(), "d.txt", "dip").sha256
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "A", "sha256": record, "json_pointer": "/a"},
                                             {"label": "B", "sha256": record, "json_pointer": "/b"}],
                                 "targets": [{"label": "T", "sha256": law}]}))
    assert cli(root, "import", "f", str(order)) == 0
    k = KnowledgeStore(context(root, "fall"), ALL)
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                  sha256=record, quote="Meier", pointer="/b")
    k.block("claim", made["claim"], reason="privacy", actor="jutta")
    real = package_mod.source_text.text_of
    monkeypatch.setattr(package_mod.source_text, "text_of", lambda *args: (
        real(*args)[0].replace("Meier", "Meler"), real(*args)[1]))
    capsys.readouterr()
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    said = capsys.readouterr().err
    assert "S2 (member 2): the place of hidden evidence 1 is not found for certain" in said and "S1" not in said


def test_places_alike_for_many_letters_are_still_told_apart(root):
    """The two differ from the 26th letter on, before and after them."""
    near = "abcdefghijklmnopqrstuvwxy"
    form = "{} " + near + " {} " + near + " {}. "
    sha = put(root, (form.format("Rot", "Meier", "Rot") + form.format("Blau", "Meler", "Blau")).encode(), "s.txt",
              "lobbyregister").sha256
    hide(root, sha, "Meier")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(context(root, "fall"), ALL, sha,
                                      form.format("Rot", "Meler", "Rot") + form.format("Blau", "Meier", "Blau"))


def test_a_text_that_is_only_the_place_and_a_place_without_letters(root):
    ctx = context(root, "fall")
    only, marks = (put(root, text.encode(), "s.txt", "lobbyregister").sha256 for text in ("Meier", "Vorn ––– hinten"))
    hide(root, only, "Meier")
    assert knowledge_store.hidden_places(ctx, ALL, only, "Meier.").ranges == ((0, 5),)
    hide(root, marks, "–––")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(ctx, ALL, marks, "Vorn --- hinten")


@pytest.mark.parametrize("typed, stored", SPELLED.values(), ids=SPELLED)
def test_a_place_written_otherwise_today_is_left_out_whole(root, typed, stored):
    sha = put(root, f"Vorab: {typed}, sagt man.".encode(), "s.txt", "lobbyregister").sha256
    hide(root, sha, typed)
    today = f"Vorab: {stored}, sagt man."
    shown = knowledge_store.without_places(today, knowledge_store.hidden_places(context(root, "fall"), ALL, sha,
                                                                               today).ranges)
    assert shown.startswith("Vorab: [gesp") and shown.endswith(" sagt man.") and "bel" not in shown
    assert not any(unicodedata.combining(c) for c in shown)


@pytest.mark.parametrize("field_first", [True, False], ids=["field then file", "file then field"])
def test_a_field_and_the_whole_file_of_a_record_refuse(root, field_first):
    """Without a JSON content type and a pointer the text is the whole file: it writes line ends and quotation marks of
    a field otherwise, so the same words in another field would be taken for the place."""
    said = "Die Geschäftsführung des Verbandes teilt mit: Frau Meyer{}ist krank und kommt bis auf Weiteres nicht ins Amt."
    content = json.dumps({"a": said.format(" "), "b": said.format("\n")}, ensure_ascii=False)
    sha, ctx = put(root, content.encode(), "s.txt", "lobbyregister").sha256, context(root, "fall")
    k = KnowledgeStore(ctx, ALL)
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta", sha256=sha,
                                  pointer="/b" if field_first else "", quote="Frau Meyer ist krank")
    [evidence] = k.evidence(made["claim"])
    assert evidence["char_start"] is not None
    k.block("evidence", evidence["id"], reason="privacy", actor="jutta")
    today = (content, "UTF-8 text of the original") if field_first else (said.format(" "), "JSON field /a")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(ctx, ALL, sha, *today)


@pytest.mark.parametrize("typed, today", [
    ("Meyer-Alt, Gewerkschaft: ☒", "Name: Meyer-\nAlt, Gewerkschaft: ☒ Ort: Berlin"),
    ("Meyer-Alt, Gewerkschaft: ☒", "Name: Meyer-\nAlt, Gewerkschaft: ■ Ort: Berlin"),
    ("☒ Meyer-Alt", "Name: ☒ Meyer-\nAlt Ort: Berlin"), ("☒ Meyer-Alt", "☒ Meyer-\nAlt"),
    ("Meyer-Alt ☒", "Meyer-\nAlt ☒")], ids=["after", "another mark", "before", "at the start", "at the end"])
def test_the_marks_at_the_ends_of_a_place_go_with_it(root, typed, today):
    earlier = today.replace("-\n", "-").replace("■", "☒")
    sha = put(root, earlier.encode(), "s.txt", "lobbyregister").sha256
    hide(root, sha, typed)
    shown = knowledge_store.without_places(today, knowledge_store.hidden_places(context(root, "fall"), ALL, sha,
                                                                               today).ranges)
    assert "☒" not in shown and "■" not in shown and "Alt" not in shown
    assert ("Name" in shown) == ("Name" in today) and (" Ort: Berlin" in shown) == ("Ort" in today)


@pytest.mark.parametrize("unread", ["\ufffd", "\ue001"])
def test_a_place_with_a_character_that_could_not_be_read_then_refuses(root, unread):
    sha = put(root, f"Vorab: {unread}nanzielle Not von Meyer. Ende.".encode(), "s.txt", "lobbyregister").sha256
    hide(root, sha, unread + "nanzielle Not")
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(context(root, "fall"), ALL, sha, "Vorab: finanzielle Not von Meyer. Ende.")


def test_a_quote_from_another_field_of_the_record_is_left_out_by_its_wording(root):
    ctx, k = context(root, "fall"), KnowledgeStore(context(root, "fall"), ALL)
    text = "Dazu schrieb Frau Meier."
    sha = put(root, json.dumps({"titel": "Brief von Frau Meier", "text": text}).encode(), "v.json", "dip",
              "application/json").sha256
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta", sha256=sha,
                                  quote="Frau Meier", pointer="/titel")
    k.block("claim", made["claim"], reason="privacy", actor="jutta")
    [(start, end)] = knowledge_store.hidden_places(ctx, ALL, sha, text, "JSON field /text").ranges
    assert text[start:end] == "Frau Meier"


@pytest.mark.parametrize("break_", ["-\n", "\u00ad"], ids=["line end", "soft hyphen"])
def test_a_word_split_only_in_the_earlier_reading_is_found_today(root, break_):
    earlier = "Vorab: Frau Öztürk schrieb zum Zusam" + break_ + "menhang der Dinge."
    sha, today = put(root, earlier.encode(), "s.txt", "lobbyregister").sha256, earlier.replace(break_, "")
    hide(root, sha, "Öztürk schrieb zum Zusammenhang")
    [(start, end)] = knowledge_store.hidden_places(context(root, "fall"), ALL, sha, today).ranges
    assert today[start:end] == "Öztürk schrieb zum Zusammenhang"


def test_a_place_in_this_very_text_needs_no_stored_file(root, case):
    ctx, sha = context(root, "fall"), case["letter"].sha256
    [path] = hide(root, sha, NEAR).texts.glob("*.txt")
    path.unlink()
    start = STATEMENT.index(NEAR)
    assert knowledge_store.hidden_places(ctx, ALL, sha, STATEMENT).ranges == ((start, start + len(NEAR)),)


def test_deleted_quotes_in_another_reading_of_the_text(root, case):
    """A deleted quote is found by the wording at its place."""
    ctx, sha, today = context(root, "fall"), case["letter"].sha256, "Heute: " + STATEMENT
    hide(root, sha, NEAR, delete=True)
    with pytest.raises(KnowledgeError, match="not found for certain"):
        knowledge_store.hidden_places(ctx, ALL, sha, today.replace("Öztürk", "Öztiirk"))
    start = today.index(NEAR)
    assert knowledge_store.hidden_places(ctx, ALL, sha, today).ranges == ((start, start + len(NEAR)),)


def test_an_older_knowledge_database_says_what_to_do(root, case, tmp_path, capsys):
    hide(root, case["letter"].sha256, NEAR, workspace=None)
    with sqlite3.connect(context(root, None).directory / "wissen.sqlite3") as db:
        db.execute(f"PRAGMA user_version = {knowledge_store.SCHEMA_VERSION - 1}")
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    assert "'knowledge migrate'" in capsys.readouterr().err


def test_a_hidden_quote_of_this_very_text_is_found_by_its_place(root, case):
    ctx, sha = context(root, "fall"), case["letter"].sha256
    k = hide(root, sha, NEAR)
    with k._db() as db:
        db.execute("UPDATE evidence SET quote = 'So steht es hier nicht' WHERE quote = ?", (NEAR,))
    start = STATEMENT.index(NEAR)
    assert knowledge_store.hidden_places(ctx, ALL, sha, STATEMENT).ranges == ((start, start + len(NEAR)),)


@pytest.mark.parametrize("workspace", ["fall", None], ids=["workspace", "public area"])
@pytest.mark.parametrize("typed, stored", SPELLED.values(), ids=SPELLED)
def test_a_hidden_quote_never_found_in_its_original_refuses_the_package(root, tmp_path, capsys, typed, stored,
                                                                        workspace):
    """Nobody can say where it stands, and the package would say that hidden places are left out."""
    letter = put(root, STATEMENT.replace(NEAR, "Frau " + stored + " dazu").encode(), "s.txt", "lobbyregister")
    law = put(root, LAW.encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "S", "sha256": letter.sha256}],
                                 "targets": [{"label": "T", "sha256": law.sha256}]}))
    assert cli(root, "import", "f", str(order)) == 0
    k = hide(root, letter.sha256, typed, workspace=workspace)
    [evidence] = k.evidence(1)
    capsys.readouterr()
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") != 0
    said = capsys.readouterr().err
    area = "" if workspace else " of the public area"
    assert f"hidden evidence {evidence['id']}{area} was not found in its original" in said and "belhör" not in said
    assert not out.exists() and CaseStore(context(root, "fall")).releases("f") == []


def test_a_deleted_quote_never_found_in_its_original_refuses(root, case):
    """Its wording is gone, so nobody can look for it either."""
    ctx, sha = context(root, "fall"), case["letter"].sha256
    hide(root, sha, "Diese Worte stehen nirgends in der Stellungnahme", delete=True)
    with pytest.raises(KnowledgeError, match="was not found in its original"):
        knowledge_store.hidden_places(ctx, ALL, sha, STATEMENT)
    assert knowledge_store.hidden_places(ctx, ALL, case["law"].sha256, LAW) == ((), ())     # only this original


@pytest.mark.parametrize("heading", ["", "DR. ÖZTÜRK-ÜBELHÖR, Vorstand. "], ids=["only in capitals", "the place split"])
def test_the_wording_elsewhere_is_no_proof_of_the_place_of_a_quote_never_found(root, heading):
    """The heading in capitals is not the place that was meant; leaving it out would leave the place readable."""
    text = heading + ("Frau Öztürk-\nÜbelhör ist erkrankt." if heading else "Frau ÖZTÜRK-ÜBELHÖR ist erkrankt.")
    sha = put(root, text.encode(), "s.txt", "lobbyregister").sha256
    hide(root, sha, "Öztürk-Übelhör")
    with pytest.raises(KnowledgeError, match="was not found in its original"):
        knowledge_store.hidden_places(context(root, "fall"), ALL, sha, text)


def test_a_corrected_quote_that_was_never_found_still_refuses(root, case):
    """What was mistyped may be another place than the one of the correction."""
    sha = case["letter"].sha256
    k = KnowledgeStore(context(root, "fall"), ALL)
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta", sha256=sha,
                                  quote="Frau Özturk-Übelhör")
    [old] = k.evidence(made["claim"])
    k.add_quote(made["claim"], sha256=sha, quote=NEAR, actor="jutta", replaces=old["id"])
    k.block("claim", made["claim"], reason="privacy", actor="jutta")
    with pytest.raises(KnowledgeError, match=f"hidden evidence {old['id']} was not found"):
        knowledge_store.hidden_places(k.ctx, ALL, sha, STATEMENT)


def test_a_refusal_names_the_document_and_the_area_of_the_evidence(root, case, tmp_path, capsys):
    """The same number stands for one quote in the workspace and for another in the public area."""
    hide(root, case["letter"].sha256, NEAR)
    hide(root, case["law"].sha256, "Diese Worte stehen nirgends", workspace=None)
    capsys.readouterr()
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    [member] = [m for m in CaseStore(context(root, "fall")).members("f") if m.sha256 == case["law"].sha256]
    said = capsys.readouterr().err
    assert f"T1 (member {member.id}): hidden evidence 1 of the public area was not found" in said and "S1" not in said


def test_a_refusal_names_the_key_the_document_has_in_the_package(root, tmp_path, capsys):
    """Targets stand by date in a package, not as they were added; a quote never found refuses every field
    of its record."""
    first, second = (put(root, (SHARED + f" Fassung {n}.").encode(), f"{n}.txt", "dip").sha256 for n in (1, 2))
    record = put(root, json.dumps({"text": "A: " + SHARED, "b": "B: " + SHARED}).encode(), "s.json", "lobbyregister",
                 "application/json").sha256
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "A", "sha256": record, "json_pointer": "/text"},
                                             {"label": "B", "sha256": record, "json_pointer": "/b"}],
                                 "targets": [{"label": "Spaeter", "sha256": second, "date": "2026-05-01"},
                                             {"label": "Frueher", "sha256": first, "date": "2026-01-01"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    ids = {m.label: m.id for m in CaseStore(context(root, "fall")).members("f")}
    hide(root, first, "Diese Worte stehen nirgends")
    capsys.readouterr()
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    assert f"made: T1 (member {ids['Frueher']}): " in capsys.readouterr().err
    k = KnowledgeStore(context(root, "fall"), ALL)
    made = k.add_claim_with_quote("Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                  sha256=record, quote="Diese auch nicht", pointer="/b")
    k.block("claim", made["claim"], reason="privacy", actor="jutta")
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    assert f"made: S1, S2 (member {ids['A']}, {ids['B']}): " in capsys.readouterr().err


def test_a_refusal_for_one_field_names_only_this_field(root):
    order = {"case": "f", "sources": [{"sha256": "a", "json_pointer": "/b"}, {"sha256": "a"}],
             "targets": [{"sha256": "a", "json_pointer": "/text"}, {"sha256": "c"}]}

    class Store:
        @staticmethod
        def compared(name):
            return [Member(1, "/b"), Member(2, None), Member(3, "/text")]
    Member = type("Member", (), {"sha256": "a", "__init__": lambda self, n, p: self.__dict__.update(id=n, pointer=p)})
    named = package_mod._Texts(Store, ALL, order)._named
    assert named("a", "", whole=False) == named("a", "/text", whole=False) == "S2, T1 (member 2, 3)"
    assert named("a", "/b", whole=False) == "S1 (member 1)"
    assert named("a", "/b", whole=True) == "S1, S2, T1 (member 1, 2, 3)"


def test_a_quote_never_found_that_is_hidden_while_the_package_is_made_refuses_it(root, case, tmp_path, monkeypatch,
                                                                                capsys):
    real = package_mod.coverage.build

    def build(*args):
        hide(root, case["letter"].sha256, "Diese Worte stehen nirgends")
        return real(*args)
    monkeypatch.setattr(package_mod.coverage, "build", build)
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    said = capsys.readouterr().err
    assert "what is hidden of a document of case f changed" in said and "KnowledgeError" not in said
    assert not (tmp_path / "paket").exists() and CaseStore(context(root, "fall")).releases("f") == []


@pytest.mark.parametrize("today", [STATEMENT.replace("Öztürk-Übelhör", "ÖZTÜRK-ÜBELHÖR"),
                                   STATEMENT + " Nochmals: " + NEAR + "."], ids=["capitals", "once more"])
def test_another_reading_that_still_holds_the_wording_does_not_refuse(root, case, today):
    hide(root, case["letter"].sha256, NEAR)
    ranges = knowledge_store.hidden_places(context(root, "fall"), ALL, case["letter"].sha256, today).ranges
    assert [today[a:b].lower() for a, b in ranges] == [NEAR.lower()] * today.lower().count(NEAR.lower())


@pytest.mark.parametrize("quote", ["Einleitender Absatz über den Verband.", ". Wir schlagen vor"],
                         ids=["before it", "right after it"])
def test_a_report_may_quote_up_to_a_hidden_place(root, case, tmp_path, fake_pdf, quote):
    hide(root, case["letter"].sha256, NEAR)
    assert package(root, tmp_path / "paket", "--confirm-report-origin", "--report", report(tmp_path, quote)) == 0


def test_nothing_is_said_of_hidden_places_where_there_are_none(root, case, tmp_path, fake_pdf, capsys):
    out = tmp_path / "paket"
    assert package(root, out, "--confirm-report-origin", "--report", report(tmp_path, OPEN)) == 0
    assert package_mod.WITHHELD_NOTE not in everything(out) + fake_pdf[0]
    assert package(root, tmp_path / "zwei", "--confirm-report-origin", "--report", report(tmp_path, "Steht nicht da")) != 0
    said = capsys.readouterr().err
    assert "quote not found" in said and report_mod.HIDDEN_THERE not in said


def test_the_answer_to_a_block_says_what_a_package_leaves_out():
    kept = labels.ways_text(blocks.ways("evidence", "privacy", on_documents=True))
    assert f"Weiter offen: Fallpakete mit dem ganzen Dokument ({labels.PACKAGE_LIMITS});" in kept
    for part in ("gesperrte Zitate sind darin ausgelassen", "nicht gefunden", "Verlaufsbefund"):
        assert part in labels.PACKAGE_LIMITS
    barred = labels.ways_text(blocks.ways("evidence", "source_withdrawn", on_documents=True))
    assert "Fallpakete mit dem ganzen Dokument;" in barred and labels.PACKAGE_LIMITS not in barred
    before = labels.passing_on_note({"privacy": "Datenschutz", "source_withdrawn": "Quelle zurückgezogen"},
                                    blocks.PASSING_ON_BARRED_BY)
    assert labels.PACKAGE_LIMITS in before


def test_a_quote_hidden_meanwhile_in_another_text_of_the_original_refuses(root, case):
    """The pages would stay the same; the original that was copied holds it."""
    ctx, sha = context(root, "fall"), case["law"].sha256
    cases = CaseStore(ctx)
    subject = cases.output_subject("f")
    subject.made_from(fields={}, texts=[(sha, "JSON field /b", "ein anderer Text", cases.hidden_places(ALL, sha, "ein anderer Text",
                                                                         "JSON field /b"))])
    assert not subject.facts(ctx, ALL).obstacles
    k = hide(root, sha, INSIDE)
    with k._db() as db:
        db.execute("UPDATE text_versions SET pointer = '/a', representation = 'JSON field /a'")
    [obstacle] = subject.facts(ctx, ALL).obstacles
    assert "what is hidden of a document of case f changed" in obstacle


def test_a_report_quotes_the_place_that_is_not_hidden():
    text = "wollen Öäü schlagen vor. Und sie wollen schlagen vor."
    doc = {"key": "S1", "sha256": "a" * 64, "text": knowledge_store.without_places(text, [(7, 10)]),
           "hidden_ranges": ((7, 10),)}
    marks = report_mod.Marks({}, [doc])
    marks.resolve('S1 > "wollen schlagen vor"', "Zeile 1")
    assert marks.quotes[0]["chars"][0] == text.rindex("wollen")

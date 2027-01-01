"""A book handed out for the press (ADR-082, addendum „Handing out a book“).

E1 the folder holds the released versions in their order, the notes and every source once; E2 without a release, a package that holds or
a chapter nothing goes out; E3 nothing goes out while anything it rests on or any word around it is blocked or hidden, also when that is
set while it is made; E4 a web address is printed only for what has no number; E5 what the program worked out is said to be that until a
person kept it; E6 the button makes it, what was handed out is noted, and a later change is said."""

import dataclasses
import html
import json
from pathlib import Path
import re
import time
from types import SimpleNamespace

import pytest

from open_intelligence.data import output
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import bookexport, citations, subjects
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.bookexport import Editions
from open_intelligence.knowledge.books import Books
from open_intelligence.knowledge.citations import Citations, named, online, paragraph, printed_page
from open_intelligence.knowledge.export import Exporter, ExportError, verify_files
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.store import KnowledgeError
from open_intelligence.redaktion.editor import PURPOSE
from open_intelligence.redaktion.messages import german

from test_asking import a  # noqa: F401
from test_books import BOOK, ONE, chapters, file_of, page, send, shelf
from test_flow_article import t  # noqa: F401
from test_flow_export import AUTH, LETTER, bar, change, linked, p, released  # noqa: F401
from test_flow_filing import articles, beside
from test_lesung import s  # noqa: F401
from test_lesung_redaktion import DEMAND, d, hide_quote  # noqa: F401

FEET = {"k": [{"nummer": 7, "ersetzt": [1], "text": "A."}, {"nummer": 8, "ersetzt": [2], "text": "B."}]}
LAW = "https://www.gesetze-im-internet.de/stromvkg/"
ONLY = f"""# Buch: Anhang

Das steht in einem Brief.[1]({LETTER}#page=2)

## Quellen

1. [Verband: Brief an den Minister, PDF-Seite 2]({LETTER}#page=2)

## Angaben für Suchmaschinen

- Suchtitel: Anhang
- Kurzbeschreibung: Ein Anhang.
- Adresse: anhang
"""


def add(t, slug="anhang", body=ONLY) -> None:  # noqa: F811
    """A released text for the book only."""
    texts = articles(t)
    texts.create(slug, title=body.split("\n")[0].removeprefix("# "), actor="jutta", kind="kapitel", flow="feuilleton", tools="Claude", body=body)
    texts.set_status(slug, "in_review", actor="jutta")
    texts.set_status(slug, "approved", actor="jutta", purpose=PURPOSE, licence="alle-rechte")


def book_of(t, *slugs) -> str:  # noqa: F811
    store = shelf(t)
    book = store.create(actor="jutta", **BOOK)
    for at, slug in enumerate(slugs):
        there = store.shown(book)
        new = store.add(book, there["stand"], after=there["kapitel"][-1]["id"] if there["kapitel"] else "", actor="jutta",
                        **{**ONE, "titel": slug, "nummer": "nein" if at else "ja"})
        store.connect(book, store.shown(book)["stand"], new, slug, actor="jutta")
    return book


@pytest.fixture
def e(p, tmp_path):  # noqa: F811
    """A book with the web article "kosten", released and with its package, and a released appendix for the book only."""
    released(p)
    p["out"] = tmp_path / "exporte"
    p["out"].mkdir()
    packages(p).export("kosten", p["out"] / "kosten-1", purpose=PURPOSE, actor="jutta")
    add(p)
    p["book"] = book_of(p, "kosten", "anhang")
    return p


def packages(t) -> Packages:  # noqa: F811
    return Packages(articles(t), beside(t))


def editions(e) -> Editions:
    return Editions(shelf(e))


def hand_out(e, **given) -> dict:
    return editions(e).export(e["book"], given.pop("stand", shelf(e).shown(e["book"])["stand"]), e["out"], actor="jutta", **given)


def books_in(e) -> list[Path]:
    return sorted(e["out"].glob("buch-*"))


def refused(e, **given) -> str:
    with pytest.raises((ExportError, StoreError, KnowledgeError)) as caught:
        hand_out(e, **given)
    assert books_in(e) == [] and shelf(e)._read(e["book"])["ausgaben"] == []
    return " ".join(german(o) for o in getattr(caught.value, "obstacles", [str(caught.value)]))


# -- E1 -----------------------------------------------------------------------------------------------------------------------

def test_e1_the_folder_holds_what_a_press_needs(e):
    out = Path(hand_out(e)["out_dir"])
    assert out.name.startswith("buch-neue-gaskraftwerke") and out.parent == e["out"].resolve()
    found, manifest = (json.loads((out / name).read_text()) for name in ("buch.json", "manifest.json"))
    assert verify_files(out, manifest) == []
    assert found["buch"] == {"uid": e["book"], "titel": BOOK["titel"], "untertitel": BOOK["untertitel"], "format": "sachbuch",
                             "hoechstens_seiten": None, "geschaetzte_seiten": 36}
    web, own = found["kapitel"]
    assert (web["nummer"], web["titel"], web["art"], web["artikel"]["kennung"]) == (1, "Kosten", "website", "kosten") and "paket" not in web
    assert (own["nummer"], own["titel"], own["art"]) == (None, "Anhang", "buchtext")
    for one, slug in ((web, "kosten"), (own, "anhang")):
        raw = articles(e).version(slug)
        assert one["fassung"] == {"nummer": raw["number"], "sha256": raw["sha256"], "uid": raw["uid"]}
        package = Exporter(articles(e)).exports(slug)[-1]
        assert package["holds"] and one["paket_manifest_sha256"] == package["manifest_sha256"]
    # the package of the text for the book only was made on the way, and lies here byte for byte
    copy, made = out / own["paket"], Path(Exporter(articles(e)).exports("anhang")[0]["out_dir"])
    assert own["paket"] == "kapitel/02-anhang" and {f.name for f in copy.iterdir()} >= {"paket.json", "manifest.json"}
    assert all(f.read_bytes() == (made / f.relative_to(copy)).read_bytes() for f in copy.rglob("*") if f.is_file())
    sources = {one["kennung"]: one["eintrag"] for one in found["quellen"]}
    assert len(set(sources.values())) == len(sources) and all(note["quelle"] in sources for one in editions(e).shown(e["book"])["anmerkungen"].values() for note in one)
    assert found["format"] == "open-intelligence/denkgut-buch/v2" and "anmerkungen" not in web
    assert own["fussnoten"] == [{"nummer": 1, "ersetzt": [1], "text": "Brief, PDF-S. 2."}]
    # a quote that stands in the text has its source too, and the footnotes stand for every mark of the package, in its order
    content = json.loads((e["out"] / "kosten-1" / "paket.json").read_text())["inhalt"]
    assert [mark for note in web["fussnoten"] for mark in note["ersetzt"]] == citations._marks(content)
    assert any(isinstance(mark, str) for note in web["fussnoten"] for mark in note["ersetzt"])
    assert [note["nummer"] for note in web["fussnoten"] if note["nummer"]] == list(range(1, 1 + sum(bool(note["nummer"]) for note in web["fussnoten"])))
    assert sum(text.count("example.org/brief.pdf") for text in sources.values()) == 1
    assert DEMAND not in json.dumps(found, ensure_ascii=False) and "jutta" not in json.dumps(found) + json.dumps(manifest)


def test_e1_a_new_order_gives_a_new_folder_and_the_package_is_not_made_twice(e):
    hand_out(e)
    last = chapters(e, e["book"])[1]["id"]
    shelf(e).move(e["book"], shelf(e).shown(e["book"])["stand"], last, -1, actor="jutta")
    time.sleep(1.1)         # the folder is named by the second
    found = json.loads((Path(hand_out(e)["out_dir"]) / "buch.json").read_text())
    assert [one["titel"] for one in found["kapitel"]] == ["Anhang", "Kosten"] and found["kapitel"][0]["paket"] == "kapitel/01-anhang"
    assert len(Exporter(articles(e)).exports("anhang")) == 1 and len(books_in(e)) == 2


# -- E2 -----------------------------------------------------------------------------------------------------------------------

def test_e2_a_draft_over_a_release_stops_it(e):
    change(e, lambda body: body.replace("Kosten", "Kosten und mehr", 1))
    assert "noch nicht freigegeben" in refused(e) and "noch nicht freigegeben" in page(e, e["book"], "/ausgabe")


def test_e2_an_article_for_the_site_needs_its_package_first(e):
    (e["out"] / "kosten-1" / "paket.json").write_text("{}")
    assert "Gib ihn zuerst auf seiner Seite aus" in refused(e)


def test_e2_a_package_of_another_version_does_not_count(e):
    change(e, lambda body: body.replace("dritter", "vierter", 1))
    released(e)
    assert "Gib ihn zuerst auf seiner Seite aus" in refused(e)


def test_e2_no_chapter_no_book(e):
    for one in chapters(e, e["book"]):
        shelf(e).take_out(e["book"], shelf(e).shown(e["book"])["stand"], one["id"], actor="jutta")
    assert "noch kein Kapitel" in refused(e)


def test_e2_a_chapter_made_for_the_book_without_the_mark_is_refused(e):
    add(e, "ohne", ONLY.replace("# Buch: Anhang", "# Ohne Zeichen"))
    store = shelf(e)
    new = store.add(e["book"], store.shown(e["book"])["stand"], after="", actor="jutta", **ONE)
    store.connect(e["book"], store.shown(e["book"])["stand"], new, "ohne", actor="jutta")
    assert "fehlt „Buch:“" in refused(e)


def test_e2_a_page_left_open_hands_nothing_out(e):
    old = shelf(e).shown(e["book"])["stand"]
    shelf(e).change(e["book"], old, actor="anna", **{**BOOK, "titel": "Anders"})
    assert "inzwischen geändert" in refused(e, stand=old)
    assert Exporter(articles(e)).exports("anhang") == []        # refused at once, before any package is made


def test_e2_a_change_of_the_book_while_it_is_made_stops_it(e, monkeypatch):
    late(e, monkeypatch, lambda: shelf(e).change(e["book"], shelf(e).shown(e["book"])["stand"], actor="anna", **{**BOOK, "titel": "Anders"}))
    with pytest.raises(KnowledgeError, match="inzwischen geändert"):
        hand_out(e)
    assert books_in(e) == []


def test_e2_a_hidden_title_is_no_chapter():
    given = {"stand": "freigegeben", "warnen": False, "nur_buch": True}
    assert Editions._problem(given) == "" and Editions._problem({**given, "nur_buch": None})


def test_e2_a_package_that_does_not_hold_does_not_count(e, monkeypatch):
    one = chapters(e, e["book"])[0]
    assert editions(e)._package(one)["ordner"].name == "kosten-1"
    real = Packages.exports
    monkeypatch.setattr(Packages, "exports", lambda self, slug: [{**row, "holds": False} for row in real(self, slug)])
    assert editions(e)._package(one) is None


def test_e2_a_file_of_a_package_changed_meanwhile_is_not_copied(e, tmp_path):
    found = editions(e)._package(chapters(e, e["book"])[0])
    (found["ordner"] / "paket.json").write_text("{}")
    with pytest.raises(ExportError, match="wurde geändert"):
        Editions._copy(found, tmp_path / "kopie")


# -- E3 -----------------------------------------------------------------------------------------------------------------------

def late(e, monkeypatch, act) -> None:
    """``act`` after everything was checked and written, just before the locks."""
    real, done = bookexport.subjects.book_edition, []

    def then(*args):
        made = real(*args)
        if not done:
            done.append(act())
        return made
    monkeypatch.setattr(bookexport.subjects, "book_edition", then)


@pytest.mark.parametrize("act", [bar, lambda e: hide_quote(e, "letter", DEMAND)], ids=["original", "quote"])
@pytest.mark.parametrize("when", ["before", "while"])
def test_e3_a_block_stops_it_also_one_set_while_it_is_made(e, monkeypatch, act, when):
    if when == "before":
        act(e)
    else:
        late(e, monkeypatch, lambda: act(e))
    said = refused(e)
    assert said and DEMAND not in said


def test_e3_a_release_taken_back_while_it_is_made_stops_it(e, monkeypatch):
    late(e, monkeypatch, lambda: articles(e).set_status("anhang", "withdrawn", actor="jutta", note="Fehler"))
    assert "nicht" in refused(e) and articles(e).version("anhang")["status"] == "withdrawn"


@pytest.mark.parametrize("where", ["titel", "quelle"])
def test_e3_a_word_around_the_chapters_that_was_hidden_since_stops_it(e, where):
    words = "Erlaubt sind inländische Fonds."
    store = shelf(e)
    if where == "titel":
        store.change(e["book"], store.shown(e["book"])["stand"], actor="jutta", **{**BOOK, "titel": words})
    else:
        typed(e, voll=words)
    e["k"].add_verbatim_claim(sha256=e["law"].sha256, quote=words, actor="jutta", case="f")
    hide_quote(e, "law", words)
    assert words not in page(e, e["book"], "/ausgabe")
    said = refused(e)
    assert words not in said and "esperrt" in said, said


def test_e3_words_typed_before_a_deletion_are_read_again_first(e):
    from open_intelligence.acquisition.deletion import delete_original
    from test_lesung import CONSENT
    typed(e, voll="Ein eigener Name")
    e["k"].add_verbatim_claim(sha256=e["law"].sha256, quote="Erlaubt sind inländische Fonds.", actor="jutta", case="f")
    hide_quote(e, "law", "Erlaubt sind inländische Fonds.")
    assert delete_original(e["ctx"], CONSENT, e["law"].retrieval_id, actor="jutta").complete
    time.sleep(1.1)         # the times are kept to the second
    store = shelf(e)
    assert "bitte noch einmal lesen und speichern" in page(e, e["book"], "/ausgabe")
    assert "zum Buch" in refused(e)
    store.change(e["book"], store.shown(e["book"])["stand"], fresh=True, actor="jutta", **BOOK)
    said = refused(e)
    assert "1 Quellenangabe wurde vor einer endgültigen Löschung" in said and "zum Buch" not in said
    typed(e, voll="Ein eigener Name")       # kept again on the page that shows it
    assert hand_out(e)["out_dir"]


@pytest.mark.parametrize("gate", ["content_affected", "public_marks_obstacles"])
def test_e3_what_the_packages_ask_is_asked_here_too(e, monkeypatch, gate):
    hand_out(e)         # the package of the appendix is there, so nothing but the book asks from here on
    time.sleep(1.1)
    before = books_in(e)
    place = bookexport if gate == "content_affected" else bookexport.texts_of_articles
    monkeypatch.setattr(place, gate, lambda *args, **given: ["gerade nicht prüfbar"])
    with pytest.raises(ExportError, match="gerade nicht prüfbar"):
        hand_out(e)
    assert books_in(e) == before


def test_e3_the_store_is_checked_whole_before_the_book_is_read(e, monkeypatch):
    hand_out(e)
    order, whole, ready = [], output.Staging.check_whole, Editions._write
    monkeypatch.setattr(output.Staging, "check_whole", lambda self, **given: order.append(sorted(given)) or whole(self, **given))
    monkeypatch.setattr(Editions, "_write", lambda self, *args: order.append("book") or ready(self, *args))
    time.sleep(1.1)
    hand_out(e)
    assert order == [["also"], "book"]


def test_e3_the_decision_takes_everything_from_every_chapter(e):
    parts = [(slug, articles(e).version(slug)["number"], [e["letter"].sha256]) for slug in ("kosten", "anhang")]
    fields = {"the title of the book": "Gut"}

    def facts(given=fields):
        subject = subjects.book_edition(articles(e), e["book"], parts, given)
        return subject.facts(e["ctx"], AUTH)
    alone = [subjects.article_package(articles(e), *part[:2], PURPOSE, part[2]) for part in parts]
    for one in alone:
        one.shown()
    alone, now = [one.facts(e["ctx"], AUTH) for one in alone], facts()
    assert now.obstacles == () and now.complete and set(now.originals) == set().union(*(one.originals for one in alone)) and now.originals
    assert now.levels == tuple(level for one in alone for level in one.levels) and len(now.levels) >= 2
    articles(e).set_status("kosten", "withdrawn", actor="jutta", note="Fehler")
    assert any("not approved" in one for one in facts().obstacles)


def test_e3_one_chapter_that_cannot_be_said_makes_the_whole_unsaid(e, monkeypatch):
    real = subjects.ArticleVersionSubject.facts
    monkeypatch.setattr(subjects.ArticleVersionSubject, "facts", lambda self, *args: dataclasses.replace(real(self, *args), complete=self._slug != "kosten"))
    subject = subjects.book_edition(articles(e), e["book"], [(slug, articles(e).version(slug)["number"], []) for slug in ("kosten", "anhang")], {})
    assert not subject.facts(e["ctx"], AUTH).complete


def test_e3_what_cannot_be_noted_is_taken_back(e, monkeypatch):
    def broken(self, *args, **given):
        raise KnowledgeError("voll")
    monkeypatch.setattr(Books, "_write", broken)
    with pytest.raises(KnowledgeError, match="voll"):
        hand_out(e)
    assert books_in(e) == []


def test_e3_the_decision_is_asked_with_every_original_and_every_word(e, monkeypatch):
    asked = []
    made = bookexport.subjects.book_edition
    monkeypatch.setattr(bookexport.subjects, "book_edition", lambda *args: asked.append(args) or made(*args))
    hand_out(e)
    _, book, parts, fields = asked[0]
    assert book == e["book"] and [slug for slug, _, _ in parts] == ["kosten", "anhang"] and all(e["letter"].sha256 in shas for _, _, shas in parts)
    assert {BOOK["titel"], BOOK["untertitel"], "Anhang"} <= set(fields.values()) and any("abgerufen am" in text for text in fields.values())


# -- E4, E5 -----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("label, expected", [
    ("Brief, PDF-Seite 2", ("Brief", "PDF-Seite", "2")), ("Studie, 2026, Seite 3–5", ("Studie, 2026", "Seite", "3–5")),
    ("Urteil, Randnummer 12", ("Urteil", "Randnummer", "12")), ("RWE: Baustart, 3.12.2026", ("RWE: Baustart, 3.12.2026", "", ""))])
def test_e4_a_line_is_taken_apart(label, expected):
    assert named(label) == expected


def test_e4_an_address_is_printed_short_or_only_as_its_site():
    assert online("https://www.example.org/brief.pdf") == "example.org/brief.pdf"
    assert online("https://www.bundesnetzagentur.de/" + "a" * 60) == "online auf bundesnetzagentur.de"
    assert online("https://example.org/suche?id=3") == "online auf example.org"


def numbered(first: int, count=8, *, foot=True) -> str:
    return "\f".join("\n".join([f"Zeile {'x' * at}", "mehr Text", *([str(first + at)] if foot else [])]) for at in range(count))


def test_e5_the_printed_page_is_named_only_if_the_pages_agree():
    assert printed_page(numbered(1), 3) == 3 and printed_page(numbered(13590), 7) == 13596
    assert printed_page(numbered(1, foot=False), 3) is None and printed_page("", 1) is None
    assert printed_page(numbered(1, 2), 1) is None                                  # two pages say nothing
    halves = numbered(1, 4) + "\f" + numbered(40, 4)
    assert printed_page(halves, 2) is None


def test_e5_a_paragraph_is_the_last_heading_before_the_place():
    text = ("§ 12 Gebote\n(1) Erster.\n(2) Zweiter mit\n§ 9 Absatz 2 gemeint.\n(3) Dritter.\n§ 13 Zuschlag\nOhne Absatz.\n"
            "Anlage 2\n(zu § 13)\nWerte.\n")
    at = {word: paragraph(text, text.index(word)) for word in ("Erster", "gemeint", "Dritter", "Ohne", "Werte")}
    assert at == {"Erster": "§ 12 Abs. 1", "gemeint": "§ 12 Abs. 2", "Dritter": "§ 12 Abs. 3", "Ohne": "§ 13", "Werte": "Anlage 2"}
    assert paragraph("Nur Text.", 4) == ""


@pytest.fixture
def cited(e, monkeypatch):
    """The sources of a text with these lines. The law is a stored text of its own."""
    law = "§ 12 Gebote\n(1) Erster.\n(2) Zweiter.\n"
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"sha": "0" * 64, "pointer": "", "version": "v", "start": law.index("Zweiter"), "page": None})
    monkeypatch.setattr(Citations, "_text", lambda self, quote: law)

    def of(*lines, typed=None):
        body = "# A\n\n" + " ".join(f"Satz.[{at}]({address})" for at, (_, address, _) in enumerate(lines, 1)) + "\n\n## Quellen\n\n" + "\n".join(
            f"{at}. [{label}]({address}){f' [[A{claim}]]' if claim else ''}" for at, (label, address, claim) in enumerate(lines, 1)) + "\n"
        notes, sources = Citations(articles(e), typed or {}).of([("k", body)])
        return notes["k"], sources
    return of


@pytest.mark.parametrize("label, address, printed", [
    ("Gesetzentwurf, Drucksache 21/6279", "https://dserver.bundestag.de/btd/21/062/2106279.pdf", False),
    ("Bundestag: Plenarprotokoll 21/107 vom 11.11.2026", "https://dserver.bundestag.de/btp/21/21107.pdf", False),
    ("RWE: Stellungnahme (Lobbyregister SG2602190015)", "https://www.lobbyregister.bundestag.de/media/a.pdf", False),
    ("UBA: Emissionen, Climate Change 16/2026", "https://www.umweltbundesamt.de/a.pdf", False),
    ("StromVKG, geltende Fassung", LAW, False),
    ("RWE: Baustart, 3.12.2026", "https://www.rwe.com/baustart", True)])
def test_e4_only_what_has_no_number_gets_its_address(cited, label, address, printed):
    [one] = cited((label, address, 0))[1]
    assert one["gedruckt"] is printed and ("rwe.com/baustart" in one["eintrag"]) is printed and "https" not in one["eintrag"]
    for wish in ("ja", "nein"):
        [one] = cited((label, address, 0), typed={address: {"link": wish}})[1]
        assert one["gedruckt"] is (wish == "ja")


def test_e4_a_note_is_short_and_the_same_source_stands_once(cited):
    notes, sources = cited(("RWE: Stellungnahme (Lobbyregister SG2602190015)", "https://e.org/a.pdf#page=2", 0),
                           ("RWE: Stellungnahme (Lobbyregister SG2602190015)", "https://e.org/a.pdf#page=4", 0))
    assert len(sources) == 1 and sources[0]["eintrag"] == "RWE: Stellungnahme (Lobbyregister SG2602190015)."
    assert [note["text"] for note in notes] == ["RWE, Stellungnahme, PDF-S. 2.", "RWE, Stellungnahme, PDF-S. 4."]
    kept, _ = cited(("A", "https://e.org/a.pdf#page=2", 0), typed={"https://e.org/a.pdf": {"stellen": {notes[0]["ort"]: "S. 1"}}})
    assert kept[0]["text"] == "A, S. 1." and kept[0]["ort"] == notes[0]["ort"]


def test_e4_umlauts_stand_with_their_letter(cited):
    _, sources = cited(("Zeitung", "https://e.org/z", 0), ("Übertragungsnetz", "https://e.org/u", 0), ("Amt", "https://e.org/a", 0))
    assert [one["voll"] for one in sources] == ["Amt", "Übertragungsnetz", "Zeitung"] and [one["kennung"] for one in sources] == ["q1", "q2", "q3"]


def test_e5_a_paragraph_is_a_proposal_until_a_person_keeps_it(cited):
    [note], _ = cited(("StromVKG, geltende Fassung", LAW, 7))
    assert note["stelle"] == "§ 12 Abs. 2" and note["ermittelt"] and not note["offen"]
    [kept], _ = cited(("StromVKG, geltende Fassung", LAW, 7), typed={LAW: {"stellen": {note["ort"]: "§ 12 Abs. 2 Satz 1"}}})
    assert kept["text"] == "StromVKG, § 12 Abs. 2 Satz 1." and not kept["ermittelt"]
    [bare], _ = cited(("StromVKG, geltende Fassung", LAW, 0))
    assert bare["offen"]
    assert any("von niemandem geprüft" in one for one in bookexport._open({"k": [note]}, FEET, [], [{"id": "k", "titel": "A"}]))


def test_e5_nothing_is_proposed_from_a_hidden_quote_or_from_another_text(e, monkeypatch):
    cited, claim = Citations(articles(e), {}), next(iter(re.findall(r"\[\[A(\d+)\]\]", articles(e).version("kosten")["body"])))
    quote = cited._quote(int(claim))
    assert DEMAND in cited._text(quote) and Citations(articles(e), {})._text({**quote, "version": "0" * 64}) == ""
    with monkeypatch.context() as m:
        m.setattr(Articles, "_quote_evidence", lambda self, claim, real=Articles._quote_evidence: {**real(self, claim), "hidden": True})
        assert Citations(articles(e), {})._quote(int(claim)) is None
    e["k"].block("evidence", e["k"].evidence(int(claim))[0]["id"], reason="privacy", actor="jutta")
    assert Citations(articles(e), {})._quote(int(claim)) is None


def test_e5_the_paragraphs_are_kept_from_the_page_as_it_was_shown(e):
    add(e, "gesetz", ONLY.replace("Buch: Anhang", "Buch: Gesetz").replace(f"{LETTER}#page=2", LAW).replace("Verband: Brief an den Minister, PDF-Seite 2", "StromVKG"))
    store = shelf(e)
    new = store.add(e["book"], store.shown(e["book"])["stand"], after="", actor="jutta", **ONE)
    store.connect(e["book"], store.shown(e["book"])["stand"], new, "gesetz", actor="jutta")
    shown = page(e, e["book"], "/ausgabe")
    assert "ohne Paragraf" in shown
    given = {"quelle": LAW, "kurz": "StromVKG", "voll": "StromVKG", "link": "auto"}
    assert send(e, e["book"], "quelle", **given).status_code == 400
    assert keep(e, LAW, **given, stelle="§ 3 Abs. 1").status_code == 303
    assert "StromVKG, § 3 Abs. 1." in page(e, e["book"], "/ausgabe") and "ohne Paragraf" not in page(e, e["book"], "/ausgabe")


# -- E6 -------------------------------------------------------------------------------------------------------------------------

def typed(e, **given) -> None:
    """What a person keeps for the letter on the page."""
    store = shelf(e)
    source = next(one for one in editions(e).shown(e["book"])["quellen"] if one["key"] == LETTER)
    store.name_source(e["book"], store.shown(e["book"])["stand"], source, {}, link=given.pop("link", "auto"), actor="jutta",
                      **{"kurz": source["kurz"], "voll": source["voll"], **given})


def keep(e, key=LETTER, **given):
    """The form of a source as the page shows it, sent with what a person typed."""
    form = page(e, e["book"], "/ausgabe").split(f'name="quelle" value="{key}"')[1].split("</form>")[0]
    return send(e, e["book"], "quelle", **{"quelle": key, "ort": re.findall(r'name="ort" value="([^"]*)"', form),
                                           "stelle": re.findall(r'name="stelle"[^>]* value="([^"]*)"', form), **given})


def test_e6_a_source_is_named_on_the_page(e):
    shown = page(e, e["book"], "/ausgabe")
    assert "Buch an Denkgut ausgeben" in shown and "example.org/brief.pdf, abgerufen am" in shown
    answer = keep(e, kurz="Verband, Brief", voll="Musterverband: Brief an den Minister, 10.1.2026", link="nein")
    assert answer.status_code == 303 and "ausgabe" in answer.headers["location"]
    shown = page(e, e["book"], "/ausgabe")
    assert "Musterverband: Brief an den Minister, 10.1.2026." in shown and "example.org/brief.pdf, abgerufen" not in shown
    found = json.loads((Path(hand_out(e)["out_dir"]) / "buch.json").read_text())
    assert found["kapitel"][1]["fussnoten"][0]["text"].startswith("Verband, Brief, ")
    assert {"Musterverband: Brief an den Minister, 10.1.2026."} <= {one["eintrag"] for one in found["quellen"]}


def test_e6_what_equals_the_proposal_is_not_kept(e):
    typed(e)
    assert shelf(e)._read(e["book"])["quellen"][LETTER] | {"seit": ""} == {"kurz": "", "voll": "", "link": "auto", "seit": "", "stellen": {}}


@pytest.mark.parametrize("given", [{"quelle": "https://example.org/fremd"}, {"link": "vielleicht"}, {"kurz": "a" * 201}, {"voll": "[gesperrt]"}])
def test_e6_what_is_no_source_or_no_name_is_refused(e, given):
    before = file_of(e, e["book"]).read_bytes()
    answer = keep(e, **{"kurz": "A", "voll": "B", "link": "auto", **given})
    assert answer.status_code == 400 and file_of(e, e["book"]).read_bytes() == before


def test_e6_the_button_makes_it_and_a_later_change_is_said(e):
    e["c"].app.state.config.export_dir = e["out"]
    answer = send(e, e["book"], "ausgeben")
    where = answer.headers["location"]
    assert answer.status_code == 303 and "/ausgabe?auftrag=" in where
    job = e["c"].app.state.jobs.get(re.search("auftrag=([^&#]+)", where)[1])
    for _ in range(600):
        if not job.running:
            break
        assert e["c"].get(where, follow_redirects=False).status_code in (200, 303)
        time.sleep(0.1)
    assert job.error is None, job.error
    done = e["c"].get(where, follow_redirects=False)
    assert done.status_code == 303 and len(books_in(e)) == 1
    assert "entspricht dem Buch" in page(e, e["book"], "/ausgabe")
    typed(e, kurz="Anders")
    assert "das Buch ist seitdem anders" in page(e, e["book"], "/ausgabe")


def test_e6_a_refusal_is_said_in_german(e):
    change(e, lambda body: body.replace("Kosten", "Kosten und mehr", 1))
    where = send(e, e["book"], "ausgeben").headers["location"]
    job = e["c"].app.state.jobs.get(re.search("auftrag=([^&#]+)", where)[1])
    for _ in range(600):
        if not job.running:
            break
        time.sleep(0.1)
    answer = e["c"].get(where)
    assert answer.status_code == 400 and "nicht ausgegeben: kosten: noch nicht freigegeben" in html.unescape(answer.text)
    assert e["c"].get(f"/buecher/{e['book']}/ausgabe?auftrag=fremd").status_code == 400


def test_e6_a_book_kept_before_is_still_one(e):
    file = file_of(e, e["book"])
    kept = {name: value for name, value in json.loads(file.read_text()).items() if name not in ("quellen", "ausgaben")}
    file.write_text(json.dumps(kept))
    assert shelf(e).shown(e["book"])["titel"] == BOOK["titel"] and "Buch an Denkgut ausgeben" in page(e, e["book"], "/ausgabe")


def test_e6_sources_that_cannot_be_read_now_stop_it(e, monkeypatch):
    def lost(*args):
        raise StoreError("integrity", "weg")
    monkeypatch.setattr(citations, "flownotes", SimpleNamespace(held=lost))
    assert "nicht lesbar" in refused(e)


# -- what the reading of 1.1.2027 found ---------------------------------------------------------------------------------------

def test_e2_two_papers_in_one_file_are_two_sources(cited):
    notes, sources = cited(("BDI: Stellungnahme", "https://e.org/p.pdf#page=2", 0), ("DGB: Stellungnahme", "https://e.org/p.pdf#page=9", 0))
    assert [note["text"].split(",")[0] for note in notes] == ["BDI", "DGB"] and len({one["key"] for one in sources}) == 2
    assert {one["adresse"] for one in sources} == {"https://e.org/p.pdf"}


def test_e2_a_law_keeps_the_paragraph_its_line_names(cited):
    notes, sources = cited(("EnWG, § 11", LAW, 0), ("EnWG, § 12 Abs. 2", LAW, 0), ("Energiewirtschaftsgesetz", LAW, 0))
    assert [note["text"] for note in notes] == ["EnWG, § 11.", "EnWG, § 12 Abs. 2.", "EnWG."]
    assert sources[0]["eintrag"].startswith("EnWG") and sources[0]["namen"] == ["EnWG", "Energiewirtschaftsgesetz"]


@pytest.mark.parametrize("line, name, place", [
    ("EnWG, § 11 Absatz 2", "EnWG", "§ 11 Absatz 2"), ("BGB (§ 5)", "BGB", "§ 5"), ("BGB (§§ 6, 7)", "BGB", "§§ 6, 7"),
    ("KWKG § 7b Abs. 1 Satz 2", "KWKG", "§ 7b Abs. 1 Satz 2"), ("§ 12 StromVKG", "StromVKG", "§ 12"), ("§ 12 Abs. 2 des StromVKG", "StromVKG", "§ 12 Abs. 2"),
    ("Grundgesetz, Artikel 20a", "Grundgesetz", "Artikel 20a"), ("EnWG, Anlage 2", "EnWG", "Anlage 2"),
    ("StromVKG, § 12 Abs. 2 Satz 1 Nr. 3", "StromVKG", "§ 12 Abs. 2 Satz 1 Nr. 3"),
    ("Verordnung zu § 28 des Gesetzes", "Verordnung zu § 28 des Gesetzes", ""), ("Verordnung zu § 28", "Verordnung zu § 28", ""),
    ("EnWG, § 11 Absatz 2 (Fassung 2026)", "EnWG, § 11 Absatz 2 (Fassung 2026)", ""), ("StromVKG", "StromVKG", "")])
def test_e2_the_name_of_a_law_and_its_paragraph(line, name, place):
    from open_intelligence.knowledge.citations import of_a_law
    assert of_a_law(line) == (name, place)


def test_e2_the_paragraph_the_author_named_is_printed_and_a_contradiction_is_told(cited, e, monkeypatch):
    from open_intelligence.knowledge.bookexport import _open
    notes, sources = cited(("StromVKG, § 12 Abs. 2 Satz 1", LAW, 3), ("StromVKG, § 9 Abs. 1", LAW, 3))      # the quote lies in § 12 Abs. 2
    assert [note["stelle"] for note in notes] == ["§ 12 Abs. 2 Satz 1", "§ 9 Abs. 1"] and not any(note["ermittelt"] or note["offen"] for note in notes)
    said = _open({"k": notes}, FEET, sources, [{"id": "k", "titel": "A"}])
    assert [one for one in said if "steht in § 12 Abs. 2" in one and "Fußnote 8:" in one] and not [one for one in said if "Fußnote 7:" in one]


@pytest.mark.parametrize("one, two, paper", [
    ("BDI: Brief, Seite 9](https://e.org/p.pdf#page=3)", "DGB: Brief, PDF-Seite 9](https://e.org/p.pdf#page=9)", "DGB"),      # a printed 9 is not the ninth page
    ("BDI: Brief](https://e.org/p.pdf#page=9)", "DGB: Brief](https://e.org/p.pdf#page=9) [[A3]]", "DGB"),                    # its own quote tells more than the page
    ("BDI: Brief](https://e.org/p.pdf#page=9)", "DGB: Brief](https://e.org/p.pdf#page=9)", "")])                             # nobody can say
def test_e2_to_which_paper_a_quote_belongs(cited, monkeypatch, e, one, two, paper):
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"claim": claim, "sha": "0" * 64, "pointer": "", "version": "v", "start": 0, "page": 9})
    monkeypatch.setattr(Citations, "_known", lambda self: {"0" * 64: ("Anhörung", "https://e.org/p.pdf")})
    first, second = (re.search(r"\((https[^)]+)\)", line)[1] for line in (one, two))
    body = f"# A\n\nEins.[1]({first}) Zwei.[2]({second})\n\n> [[A3]]\n\n## Quellen\n\n1. [{one}\n2. [{two}\n"
    quote = Citations(articles(e), {}).of([("k", body)])[0]["k"][-1]
    assert quote["zitat"] == "A3" and quote["text"].startswith(paper or "Anhörung") and quote["unklar"] is (not paper)


def test_e2_the_name_of_a_paper_stands_in_no_key(cited):
    _, sources = cited(("BDI: Stellungnahme", "https://e.org/p.pdf#page=2", 0), ("DGB: Stellungnahme", "https://e.org/p.pdf#page=9", 0))
    assert not any("BDI" in one["key"] or "DGB" in one["key"] for one in sources)
    from open_intelligence.knowledge.bookexport import _open
    assert sum("Abrufdatum nicht bekannt" in one for one in _open({}, {}, sources, [])) == 2


def test_e2_a_quote_in_the_text_belongs_to_the_paper_its_page_names(cited, monkeypatch, e):
    monkeypatch.setattr(Citations, "_quote", lambda self, claim: {"claim": claim, "sha": "0" * 64, "pointer": "", "version": "v", "start": 0, "page": 9})
    monkeypatch.setattr(Citations, "_known", lambda self: {"0" * 64: ("Anhörung", "https://e.org/p.pdf")})
    body = ("# A\n\nEins.[1](https://e.org/p.pdf#page=2) Zwei.[2](https://e.org/p.pdf#page=9)\n\n> [[A3]]\n\n## Quellen\n\n"
            "1. [BDI: Brief](https://e.org/p.pdf#page=2)\n2. [DGB: Brief](https://e.org/p.pdf#page=9)\n")
    notes, sources = Citations(articles(e), {}).of([("k", body)])
    assert len(sources) == 2 and [note["text"][:3] for note in notes["k"]] == ["BDI", "DGB", "DGB"]


def test_e2_one_paper_with_two_names_is_one_source_and_the_person_is_told(e):
    shown = editions(e).shown(e["book"])        # the two texts of this book name the letter differently
    [letter] = [one for one in shown["quellen"] if one["key"] == LETTER]
    assert len(letter["namen"]) == 2 and any("verschiedene Namen" in one and letter["namen"][1] in one for one in shown["offen"])


def test_e2_every_note_to_a_law_has_its_own_paragraph(cited):
    notes, _ = cited(("StromVKG", LAW, 0), ("StromVKG", LAW, 0))
    assert len({note["ort"] for note in notes}) == 2
    again, _ = cited(("StromVKG", LAW, 0), ("StromVKG", LAW, 0), typed={LAW: {"stellen": {notes[0]["ort"]: "§ 3"}}})
    assert [note["stelle"] for note in again] == ["§ 3", ""] and [note["offen"] for note in again] == [False, True]


def test_e3_a_name_from_the_case_is_covered_on_the_page(e, monkeypatch):
    from open_intelligence.knowledge import marks
    words, real = "Erlaubt sind inländische Fonds.", marks.documents
    claim = e["k"].add_verbatim_claim(sha256=e["letter"].sha256, quote="Inländische Fonds begrüßen wir", actor="jutta", case="f")["claim"]
    add(e, "zitat", f"# Buch: Zitat\n\nText.\n\n> [[A{claim}]]\n\n## Angaben für Suchmaschinen\n\n- Suchtitel: Z\n- Kurzbeschreibung: Z.\n- Adresse: zitat\n")
    store = shelf(e)
    book = store.create(actor="jutta", titel="Zwei", untertitel="", leitfrage="")
    store.take(book, 1, ["zitat"], actor="jutta")
    monkeypatch.setattr(marks, "documents", lambda ctx, case: {
        key: {**one, "label": words} if one["sha256"] == e["letter"].sha256 else one for key, one in real(ctx, case).items()})
    assert words[:-1] in page(e, book, "/ausgabe") and Editions(store).shown(book)["hindernisse"] == []
    hide_quote(e, "law", words)
    shown = Editions(store).shown(book)
    assert words[:-1] not in page(e, book, "/ausgabe") and words[:-1] not in str(shown["anmerkungen"]) + str(shown["quellen"])
    assert any("Name einer Quelle" in one for one in shown["hindernisse"])


def test_e4_the_subject_of_a_book_is_made_by_its_resolver_only(e):
    with pytest.raises(StoreError, match="made by its resolver"):
        subjects.BookSubject(object(), articles(e), e["book"], [], {})


# -- one footnote to a paragraph (1.1.2027) --------------------------------------------------------------------------------------

WEB = "https://e.org/"


def feet_of(e, text: str, lines: list[str], typed=None) -> list[dict]:
    listed = "\n".join(f"{at}. [{line}]({WEB}{line.split(',')[0]})" for at, line in enumerate(lines, 1))
    for at, line in enumerate(lines, 1):
        text = text.replace(f"[{at}]", f"[{at}]({WEB}{line.split(',')[0]})")
    body = f"# Titel\n\n{text}\n\n## Quellen\n\n{listed}\n"
    notes, sources = Citations(articles(e), typed or {}).of([("k", body)])
    return citations.footnotes(body, notes["k"], sources)


def test_f1_a_paragraph_has_one_footnote_that_names_every_source_once(e):
    lines = ["A, Seite 8", "B, Seite 3", "A, Seite 5", "A, Seite 5", "C"]
    found = feet_of(e, "Eins.[1] Zwei.[2] Drei.[3][4] Vier.[1]\n\nNichts.\n\nFünf.[5]", lines)
    assert found == [{"nummer": 1, "ersetzt": [1, 2, 3, 4, 1], "text": "A, S. 5 und 8; B, S. 3."}, {"nummer": 2, "ersetzt": [5], "text": "C."}]


def test_f1_points_of_a_list_headings_and_tables(e):
    found = feet_of(e, "## Frage[1]\n\n- Eins.[1]\n- Zwei.\n- Drei.[2]\n\n| Wer | Was |\n| --- | --- |\n| X[2] | Y[1] |\n\n1. Vier.[2]", ["A", "B"])
    assert [(one["nummer"], one["ersetzt"]) for one in found] == [(1, [1]), (2, [1]), (3, [2]), (None, [2, 1]), (4, [2])]
    assert found[3]["text"] == "Quellen: B; A."


def test_f1_the_title_is_no_part_of_the_package(cited, e):
    body = f"# Titel[1]({WEB}a)\n\nEins.[2]({WEB}b)\n\n## Quellen\n\n1. [A]({WEB}a)\n2. [B]({WEB}b)\n"
    notes, sources = Citations(articles(e), {}).of([("k", body)])
    assert [one["ersetzt"] for one in citations.footnotes(body, notes["k"], sources)] == [[2]]


def test_f1_a_locked_quote_and_what_is_not_printed(cited, monkeypatch, e):
    monkeypatch.setattr(Citations, "_known", lambda self: {"0" * 64: ("Anhörung", f"{WEB}p.pdf")})
    body = (f"# T\n\nEins [[A4]] hier.[1]({WEB}a)\n\n> [[A3]]\n\n## Was geprüft ist und was nicht\n\nGeprüft.[2]({WEB}b)\n\n"
            f"## Quellen\n\n1. [A]({WEB}a)\n2. [B]({WEB}b)\n")
    notes, sources = Citations(articles(e), {}).of([("k", body)])
    found = citations.footnotes(body, notes["k"], sources)
    assert [(one["nummer"], one["ersetzt"]) for one in found] == [(1, ["A4", 1]), (2, ["A3"])]
    assert "B." not in {one["eintrag"] for one in sources} and not any(one["eintrag"].startswith("B,") for one in sources)


@pytest.mark.parametrize("places, said", [
    (["S. 8", "S. 5", "S. 8"], "S. 5 und 8"), (["PDF-S. 16", "PDF-S. 1", "PDF-S. 9"], "PDF-S. 1, 9 und 16"), (["S. 4"], "S. 4"), ([""], ""),
    (["§ 73", "§ 17 Abs. 1", "§ 73"], "§ 73, § 17 Abs. 1"), (["S. 3–5", "S. 9", "", "S. 2"], "S. 3–5, S. 2 und 9"),
    (["S. 8", "S. 9", "S. 8–9", "S. 11"], "S. 8–9, S. 11"), (["PDF-S. 8", "S. 8–9"], "PDF-S. 8, S. 8–9"),
    (["Rn. 12", "PDF-S. 3", "Rn. 4"], "Rn. 4 und 12, PDF-S. 3")])
def test_f1_places_in_one_source_stand_together(places, said):
    assert citations.together(places) == said


@pytest.mark.parametrize("name, address, short, full", [
    ("Gesetzentwurf, Drucksache 21/6279", "https://dserver.bundestag.de/btd/21/062/2106279.pdf", "BT-Drs. 21/6279", "Gesetzentwurf, Bundestagsdrucksache (BT-Drs.) 21/6279."),
    ("Stellungnahme, Bundesratsdrucksache 3/26", "https://dserver.bundestag.de/brd/2026/0003-26.pdf", "BR-Drs. 3/26", "Stellungnahme, Bundesratsdrucksache (BR-Drs.) 3/26."),
    ("Antwort, BT-Drucksache 21/62", "https://dserver.bundestag.de/btd/21/000/2100062.pdf", "BT-Drs. 21/62", "Antwort, Bundestagsdrucksache (BT-Drs.) 21/62."),
    ("Empfehlung zu Drucksache 21/6279", "https://dserver.bundestag.de/btd/21/070/2107000.pdf", "Empfehlung zu Drucksache 21/6279", "Empfehlung zu Drucksache 21/6279."),
    ("Entwurf (Bundesratsdrucksache 21/6279)", "https://dserver.bundestag.de/btd/21/062/2106279.pdf", "Entwurf (Bundesratsdrucksache 21/6279)", "Entwurf (Bundesratsdrucksache 21/6279)."),
    ("Entwurf, Drucksache 21/6279 (neu)", "https://dserver.bundestag.de/btd/21/062/2106279.pdf", "Entwurf, Drucksache 21/6279 (neu)", "Entwurf, Drucksache 21/6279 (neu)."),
    ("Zu Drucksache 21/6279 und Drucksache 21/2", "https://dserver.bundestag.de/btd/21/062/2106279.pdf", "Zu Drucksache 21/6279 und Drucksache 21/2", "Zu Drucksache 21/6279 und Drucksache 21/2."),
    ("Studie zu Drucksache 21/1", "https://e.org/btd/21/000/2100001.pdf", "Studie zu Drucksache 21/1", "Studie zu Drucksache 21/1, e.org/btd/21/000/2100001.pdf.")])
def test_f2_a_paper_of_the_parliament_is_named_by_its_number(cited, name, address, short, full):
    [note], [source] = cited((name, address, 0))
    assert source["kurz"] == short and source["eintrag"] == full and note["text"] == f"{short}."


def test_f2_a_note_without_its_source_stops_the_book(e):
    add(e, "lose", ONLY.replace("# Buch: Anhang", "# Buch: Lose").replace("Brief.[1]", f"Brief.[7]({LETTER}) Mehr.[1]"))
    store = shelf(e)
    book = store.create(actor="jutta", titel="Zwei", untertitel="", leitfrage="")
    store.take(book, 1, ["lose"], actor="jutta")
    shown = Editions(store).shown(book)
    assert any("zur Fußnote 7 fehlt die Quelle" in one for one in shown["hindernisse"]) and not [one for one in shown["offen"] if "Lose" in one]
    assert "fehlt die Quelle" in page(e, book, "/ausgabe")


def test_f3_every_footnote_is_compared_before_it_goes_out(e, monkeypatch):
    real = bookexport.footnotes
    words = "Erlaubt sind inländische Fonds."
    monkeypatch.setattr(bookexport, "footnotes", lambda *args: [{**one, "text": words} for one in real(*args)])
    assert hand_out(e)["out_dir"]
    for one in books_in(e):
        import shutil
        shutil.rmtree(one)
    e["k"].add_verbatim_claim(sha256=e["law"].sha256, quote=words, actor="jutta", case="f")
    hide_quote(e, "law", words)
    assert words not in page(e, e["book"], "/ausgabe") and any("Name einer Quelle" in one for one in editions(e).shown(e["book"])["hindernisse"])
    with pytest.raises((ExportError, StoreError)) as caught:
        hand_out(e)
    assert words not in str(caught.value) and books_in(e) == []


def test_f3_the_page_shows_the_footnotes_and_names_them_in_what_is_open(e):
    shown = page(e, e["book"], "/ausgabe")
    assert "Fußnoten</h2>" in shown and "1: Brief, PDF-S. 2." in shown and "Anmerkung" not in shown
    assert any(re.search(r"„Anhang“, Fußnote 1: gedruckte Seitenzahl", one) for one in editions(e).shown(e["book"])["offen"])
    assert bookexport.places_of([{"nummer": 1}, {"nummer": 2}], FEET["k"]) == "Fußnote 7, 8"
    assert bookexport.places_of([{"nummer": 1}], [{"nummer": None, "ersetzt": [1]}, {"nummer": 2, "ersetzt": [1]}]) == "Fußnote 2 und Quelle unter einer Tabelle"

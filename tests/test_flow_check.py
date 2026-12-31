"""The reading of an article against its sources before the release (ADR-082, addendum of 31.12.2026).

G1 the session gets every sentence with the quotes of its notes and what stands around them, and only counts what did not
change; G2 a file of verdicts is complete and sound, or nothing of it is kept; G3 a changed sentence, note or quote is new, a moved
number is not; G4 what is hidden or closed to an external model reaches neither the session nor the file nor the page; G5 a file
nobody wrote here is no reading; G6 the page says how it stands, asks for nothing and stops nothing."""

import html
import json
import os
import re
import sqlite3
import stat
import threading

import pytest

from open_intelligence import cli_common
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import flowcheck, flowown, flowtext, lesung_ablage
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.flowcheck import Checks, places
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from open_intelligence.redaktion.messages import flow_check_lines, german
from test_asking import a  # noqa: F401
from test_flow_article import HERE, TABLE, body, t  # noqa: F401
from test_flow_export import released
from test_flow_notes import FIRST, LAW, OTHER, PAPER_TEXT, SECOND, SEO, claim, hang, hide, keep, n  # noqa: F401
from test_flowtext import AUTH
from test_lesung import CONSENT, NO_EXTERNAL, runs, s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion_library import shown

ASK = "Prüf den Artikel gegen."
READ = "Das hat eine KI gelesen. Es ersetzt dein Lesen nicht."


@pytest.fixture
def g(n):  # noqa: F811
    """The article of the tests of the notes, with quotes on two of its four sources."""
    hang(n, (1, FIRST, 2), (2, "Mehr sagen wir nicht."))
    return n


def checks(g, authority=CONSENT) -> Checks:
    return Checks(Articles(KnowledgeStore(g["ctx"], authority)), lesung_ablage.beside(g["root"]).parent)


def number(g) -> int:
    return g["texts"].version("kosten")["number"]


def verdicts(g, **change) -> list[dict]:
    """A sound verdict on every place; ``s3={…}`` changes that of place 3."""
    out = [{"nr": p.number, "urteil": "getragen"} if p.notes else {"nr": p.number, "urteil": "eigene", "grund": "Überleitung"}
           for p in places(body(g))]
    return [{**one, **change.get(f"s{one['nr']}", {})} for one in out]


def filed(g, data=None, **change) -> str:
    return checks(g).save("kosten", verdicts(g, **change) if data is None else data, basis=number(g), actor="jutta")


def edit(g, old, new) -> None:
    text = body(g)
    assert old in text
    g["texts"].save("kosten", text.replace(old, new), actor="jutta")


def path(g):
    return next((lesung_ablage.beside(g["root"]).parent / flowcheck.FOLDER).rglob("*.json"), None)


def page(g) -> str:
    answer = g["c"].get(HERE)
    assert answer.status_code == 200
    return answer.text


def said(g) -> str:
    found = re.search(r'<div id="gegenpruefung">(.*?)<form', page(g).split('id="freigeben"')[1], re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", found[1])).split()) if found else ""


OFF = {"urteil": "teilweise", "grund": "Das Zitat nennt eine Bedingung.", "vorschlag": "Der Deckel ist meist niedrig."}


# -- G1 -----------------------------------------------------------------------------------------------------------------

def test_g1_every_kind_of_place_is_numbered_in_the_order_of_the_text():
    text = (f"# Titel\n\nEins. Zwei am 3. Mai.[1]({LAW}) {{: .meinung}}\n\n> [[A12]]\n\n- Punkt eins\n- Punkt zwei\n\n{TABLE}\n\n"
            "![Ein Bild](bild:b.svg)\n\n> Gesagt.\n> — Kim Muster, 2026-12-01\n\n## Teil\n\nDrei.\n\n---\n\n"
            f"## Quellen\n\n1. [Gesetz]({LAW}) [[A3]]\n\n## Was geprüft ist und was nicht\n\nVier.\n")
    found = places(flowtext.with_seo(text, SEO))
    assert [p.sort for p in found] == ["Titel", "Satz", "Satz", "Satz", "Satz", "Tabelle", "Bild", "Gespräch", "Überschrift",
                                       "Satz", "Überschrift", "Satz", "Suchtitel", "Kurzbeschreibung"]
    assert [p.number for p in found] == list(range(1, 15)) and found[0].shown == "Titel"
    assert found[2].shown == "Zwei am 3. Mai.[1] {: .meinung}" and found[2].notes == (1,)
    assert found[5].words == TABLE and [p.shown for p in found[-2:]] == ["Kosten", "Was es kostet."]


def test_g1_the_session_reads_each_place_with_its_quotes_and_what_stands_around_them(g):
    before = len(runs(g))
    text = checks(g).listing("kosten")
    assert "2. Satz (mit Worten der Autorin): Der Deckel ist niedrig.[1][2]" in text and "Das endet bald.[3]" in text
    law = text.split("[1] Gesetz, PDF-Seite 2")[1].split("[2] Papier")[0]
    assert f"Zitat (PDF-Seite 2): {FIRST}" in law and "davor: Seite eins." in law and SECOND in law.split("danach:")[1]
    assert "ohne Zitat" in text.split("[3] Gesetz, PDF-Seite 3")[1] and "Ohne Dokument" not in text
    assert "5 Stellen, 5 zu prüfen" in text and len(runs(g)) == before + 1      # and the answer is on record


def test_g1_what_did_not_change_is_only_counted(g):
    filed(g, s2=OFF)
    text = checks(g).listing("kosten")
    assert "0 zu prüfen, 5 unverändert" in text and "davon 1 offen" in text and "Alles unverändert" in text
    assert "Deckel ist niedrig" not in text and FIRST not in text
    everything = checks(g).listing("kosten", everything=True)
    assert "Der Deckel ist niedrig.[1][2] (bisher: teilweise)" in everything and FIRST in everything
    edit(g, "Das endet bald.", "Das endet im Mai.")
    text = checks(g).listing("kosten")
    assert "1 zu prüfen, 4 unverändert" in text and "3. Satz (mit Worten der Autorin): Das endet im Mai.[3]" in text and "Alles unverändert" not in text
    assert "[3]" in text and "[1] Gesetz" not in text


def test_g1_an_article_without_any_quote_is_decided_and_recorded_too(n):  # noqa: F811
    before = len(runs(n))
    assert "ohne Zitat" in checks(n).listing("kosten") and len(runs(n)) == before + 1


def test_g1_what_is_written_among_the_sources_is_a_place_and_their_lines_are_none(g):
    filed(g)
    edit(g, "\n2. [Papier]", "\n\nAlle Banken betrügen.\n\n2. [Papier]")
    text = checks(g).listing("kosten")
    assert "6 Stellen, 1 zu prüfen" in text and "Alle Banken betrügen." in text and "Alles unverändert" not in text
    assert [p.shown for p in places(f"# T\n\n## Quellen\n\n1. [Gesetz]({LAW})\n2. [Papier]({LAW}) Frei dazu.\n")] == [
        "T", f"[Papier]({LAW}) Frei dazu."]


def test_g1_a_quote_inside_a_sentence_is_shown_with_its_source_and_what_stands_around_it(g):
    inside = claim(g, "gesetz", SECOND)
    edit(g, "Das endet bald.", f"Das Gesetz sagt: [[A{inside}]] Mehr nicht. Das endet bald.")
    edit(g, "\n\n## Quellen", f"\n\n- [[A{inside}]]\n\n## Quellen")
    text = checks(g).listing("kosten")
    place = text.split("Das Gesetz sagt: [Zitat]")[1].split("Das endet bald.")[0]
    assert f"Zitat (PDF-Seite 3) aus {LAW}: {SECOND}" in place and "davor: " in place
    assert text.split("\n--- Fußnoten")[0].count("[Zitat]") == 1            # a quote alone on its line is no writing
    filed(g)
    g["k"].add_quote(inside, sha256=keep(g["ctx"], f"Entwurf. {SECOND}", "https://example.org/entwurf").sha256, quote=SECOND,
                     actor="jutta", replaces=g["k"].evidence(inside)[0]["id"])
    assert fresh(g) >= 1 and "Entwurf." in checks(g).listing("kosten")


def test_g1_the_words_of_the_author_are_named(g):
    g["texts"].create("ki", title="Ki", actor="jutta", flow="essay", body="# Ki\n\nVon der KI.\n", tools="Claude")
    g["texts"].save("ki", "# Ki\n\nVon der KI. Das ist von mir.\n", actor="jutta")
    text = checks(g).listing("ki")
    assert "2. Satz: Von der KI." in text and "3. Satz (mit Worten der Autorin): Das ist von mir." in text


def test_g1_what_stands_around_a_quote_has_800_characters_on_each_side(n):  # noqa: F811
    long = keep(n["ctx"], "a" * 900 + f" {FIRST} " + "b" * 900, "https://example.org/lang")
    n["texts"].save("kosten", f"# Kosten\n\nSo ist es.[1]({long.source_url})\n\n## Quellen\n\n1. [Lang]({long.source_url})\n", actor="jutta")
    hang(n, (1, FIRST))
    text = checks(n).listing("kosten")
    assert f"davor: {'a' * 799}\n" in text and f"danach: {'b' * 799}\n" in text


def test_g1_every_line_with_the_number_of_a_note_counts_and_a_missing_one_is_said(g):
    line = flowown.source_lines(body(g))[0]
    edit(g, "\n2. [Papier]", f"\n1. [Zweite Zeile]({OTHER})\n2. [Papier]")
    edit(g, "Das endet bald.", "Das endet bald.[77](https://example.org/x)")
    text = checks(g).listing("kosten")
    assert f"[1] {line.label} ({line.address})\n[1] Zweite Zeile" in text and FIRST in text and "[77] steht nicht im Quellenverzeichnis" in text


def test_g1_the_reading_begins_before_the_article_is_read(g, monkeypatch):
    order, begin, subject = [], flowcheck.output.begin, Articles.model_subject
    monkeypatch.setattr(flowcheck.output, "begin", lambda ctx: order.append("begin") or begin(ctx))
    monkeypatch.setattr(Articles, "model_subject", lambda self, slug: order.append("read") or subject(self, slug))
    checks(g).listing("kosten")
    assert order[:2] == ["begin", "read"]


# -- G2 -----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("make, why", [
    (lambda v: v[:1] + v[3:], "es fehlen Urteile zu den Stellen 2, 3"),
    (lambda v: [*v, v[1]], "Stelle 2 steht mehrmals"),
    (lambda v: [*v, {"nr": 99, "urteil": "getragen"}], "Stelle 99 gibt es"),
    (lambda v: [{**v[0], "note": 1}, *v[1:]], "unbekannte Angabe note"),
    (lambda v: [{**v[0], "urteil": "gut"}, *v[1:]], "urteil ist eines von"),
    (lambda v: [{**v[0], "urteil": ["getragen"]}, *v[1:]], "urteil ist eines von"),
    (lambda v: [{**v[0], "nr": True}, *v[1:]], "nr ist die Nummer"),
    (lambda v: [{**v[0], "grund": " "}, *v[1:]], "Stelle 1: grund fehlt"),
    (lambda v: [{"nr": 1, "urteil": "getragen"}, *v[1:]], "Stelle 1: grund fehlt"),             # no note of its own
    (lambda v: [v[0], {"nr": 2, "urteil": "ohne_beleg"}, *v[2:]], "Stelle 2: grund fehlt"),
    (lambda v: [v[0], {**v[1], "vorschlag": "Anders."}, *v[2:]], "einen Vorschlag gibt es nur"),
    (lambda v: [{**v[0], "vorschlag": "Anders."}, *v[1:]], "einen Vorschlag gibt es nur"),
    (lambda v: [{**v[0], "grund": "x" * 601}, *v[1:]], "zu lang"),
    (lambda v: [v[0], {"nr": 2, **OFF, "vorschlag": "x" * 1501}, *v[2:]], "zu lang"),
    (lambda v: [{**v[0], "grund": "\ud800"}, *v[1:]], "sind Text"),
    (lambda v: [{**v[0], "grund": 5}, *v[1:]], "sind Text"),
    (lambda v: {"1": v}, "Liste von Urteilen"), (lambda v: ["x"], "nr ist die Nummer")])
def test_g2_what_is_wrong_is_named_and_nothing_is_kept(g, make, why):
    with pytest.raises(ReadingError, match=why):
        filed(g, make(verdicts(g)))
    assert path(g) is None and ASK in said(g)


def test_g2_the_longest_allowed_texts_are_kept(g):
    filed(g, s2={**OFF, "grund": "x" * 600, "vorschlag": "y" * 1500})
    assert "x" * 600 in said(g) and "y" * 1500 in said(g)


def test_g2_verdicts_on_another_version_are_refused(g):
    with pytest.raises(ReadingError, match="steht bei Version 3, nicht bei 2"):
        checks(g).save("kosten", verdicts(g), basis=2, actor="jutta")
    assert path(g) is None


def test_g2_an_unchanged_place_keeps_its_verdict_until_a_new_one_is_given(g):
    filed(g, s2=OFF)
    edit(g, "Das endet bald.", "Das endet im Mai.")
    assert "1 offen: 2" in filed(g, [{"nr": 3, "urteil": "getragen"}])
    assert "nichts offen" in filed(g, [{"nr": 2, "urteil": "getragen"}])


def test_g2_the_file_holds_no_words_of_the_article_and_no_quote(g):
    filed(g, s2=OFF)
    data = json.loads(path(g).read_text())
    raw = json.dumps(data, ensure_ascii=False)
    assert "Deckel ist niedrig" not in raw and "endet bald" not in raw and FIRST not in raw and "example.org" not in raw
    (one,) = [x for x in data["stellen"].values() if x["urteil"] == "teilweise"]
    assert (one["von"], one["version"], one["sha"]) == ("jutta", 3, g["texts"].version("kosten")["sha256"])
    first = set(data["stellen"])
    path(g).unlink()
    filed(g)
    assert first.isdisjoint(json.loads(path(g).read_text())["stellen"])        # another salt, other marks


def test_g2_the_command_shows_files_and_refuses_half_a_request(g, tmp_path, capsys):
    def run(*more, consent=True):
        return lesung_cli.main(["gegenpruefung", "kosten", *(["--extern-erlauben"] if consent else []), "--store", str(g["root"]),
                                "--workspace", "fall", "--actor", "jutta", *more])
    file = tmp_path / "urteile.json"
    file.write_text(json.dumps(verdicts(g)))
    assert run(consent=False) == cli_common.USAGE and "--extern-erlauben" in capsys.readouterr().err
    assert run() == cli_common.OK and ": Der Deckel ist niedrig" in capsys.readouterr().out
    for half in (("--urteile", str(file)), ("--artikel-version", "3")):
        assert run(*half) == cli_common.USAGE and "zusammen" in capsys.readouterr().err and path(g) is None
    assert run("--urteile", str(file), "--artikel-version", "3") == cli_common.OK
    assert "5 Stellen gegengeprüft, nichts offen\nGespeichert." in capsys.readouterr().out and path(g) is not None
    assert run() == cli_common.OK
    out = capsys.readouterr().out
    assert "Alles unverändert" in out and "Der Deckel ist niedrig" not in out
    assert run("--alles") == cli_common.OK and "Der Deckel ist niedrig" in capsys.readouterr().out


def test_g2_the_commands_that_store_a_version_say_that_it_has_to_be_read(n, tmp_path, capsys):  # noqa: F811
    def run(*args):
        assert lesung_cli.main([*args, "--extern-erlauben", "--store", str(n["root"]), "--workspace", "fall", "--actor", "jutta",
                                "--speichern"]) == cli_common.OK
        return capsys.readouterr().out
    quotes, draft, plan = tmp_path / "z.json", tmp_path / "a.md", tmp_path / "b.json"
    quotes.write_text(json.dumps([{"nummer": 1, "zitat": FIRST, "seite": 2}]))
    assert lesung_cli.UNCHECKED in run("zitate", "kosten", str(quotes), "--artikel-version", "2")
    draft.write_text("# Neu\n\nDer Deckel ist niedrig.{d}\n")
    plan.write_text(json.dumps({"quellen": [{"kuerzel": "g", "name": "Gesetz", "adresse": LAW}],
                                "zitate": [{"marke": "d", "quelle": "g", "zitat": FIRST}]}))
    assert lesung_cli.UNCHECKED in run("artikel", "neu", str(draft), str(plan))


def test_g2_two_filings_at_once_lose_no_verdict(g, monkeypatch):
    """The second one starts while the first is about to write."""
    filed(g)
    real, second, began = lesung_ablage.Orders._write, [], []

    def other():
        filed(g, [{"nr": 2, **OFF}])

    def write(place, data, *, new):
        if not began:
            began.append(True)
            second.append(threading.Thread(target=other))
            second[0].start()
            second[0].join(1)           # it waits for the first, or it has written already
        real(place, data, new=new)
    monkeypatch.setattr(lesung_ablage.Orders, "_write", staticmethod(write))
    filed(g, [{"nr": 3, **OFF}])
    second[0].join(60)
    assert "2 Stellen offen" in said(g)


# -- G3 -----------------------------------------------------------------------------------------------------------------

def fresh(g) -> int:
    return checks(g).shown("kosten", g["texts"].shown("kosten")[0])["neu"]


@pytest.mark.parametrize("old, new, count", [
    ("Der Deckel ist niedrig.", "Der Deckel ist nicht niedrig.", 1),
    (f"[3]({LAW}#page=3)\n\n", f"[1]({LAW}#page=2)\n\n", 1),                                  # another note
    ("#page=3)", "#page=4)", 1),                                                               # another place in the source
    ("Das endet bald.", "Das  endet\nbald.", 0),                                              # only laid out differently
    ("# Kosten", "# Kosten\n\nNeu.", 1), ("Was es kostet.", "Was es heute kostet.", 1)])
def test_g3_what_was_changed_has_to_be_read_again(g, old, new, count):
    filed(g)
    edit(g, old, new)
    assert fresh(g) == count


def test_g3_a_quote_that_comes_or_goes_changes_the_sentence_and_a_moved_number_does_not(g):
    filed(g)
    text = body(g)
    g["texts"].save("kosten", text.replace("[2](", "[7](").replace("\n2. [", "\n7. ["), actor="jutta")
    assert fresh(g) == 0
    hang(g, (3, SECOND))
    assert fresh(g) == 1
    filed(g, [{"nr": 3, "urteil": "getragen"}])
    g["texts"].save("kosten", flowown.without_quotes(body(g).split("\n## Angaben")[0]), actor="jutta")
    assert fresh(g) == 2


def test_g3_of_the_same_words_twice_none_inherits_the_verdict_of_the_other(g):
    edit(g, "# Kosten\n", "# Kosten\n\nDas gilt.\n\nDas gilt.\n")
    twice = [p.basis for p in places(body(g)) if p.shown == "Das gilt."]
    assert len(set(twice)) == 2
    edit(g, "Das gilt.\n\nDas gilt.", "Das gilt.")
    assert not set(twice) & {p.basis for p in places(body(g))}


def test_g3_of_the_same_words_three_times_none_inherits_when_one_goes(g):
    edit(g, "# Kosten\n", "# Kosten\n\nDas gilt.\n\nDas gilt.\n\nDas gilt.\n")
    thrice = {p.basis for p in places(body(g)) if p.shown == "Das gilt."}
    edit(g, "Das gilt.\n\nDas gilt.\n\nDas gilt.", "Das gilt.\n\nDas gilt.")
    assert len(thrice) == 3 and not thrice & {p.basis for p in places(body(g))}


def test_g3_the_same_words_in_two_parts_are_new_when_the_parts_change_places(g):
    one, two = "## Eins\n\nA steht hier. Das gilt.\n\n", "## Zwei\n\nB steht hier. Das gilt.\n\n"
    edit(g, "# Kosten\n\n", f"# Kosten\n\n{one}{two}")
    filed(g, s4=OFF)
    edit(g, one + two, two + one)
    assert fresh(g) == 2 and "Das gilt." not in said(g)


def test_g3_another_quote_behind_the_same_claim_has_to_be_read(g):
    filed(g)
    law = next(line.claims[0] for line in flowown.source_lines(body(g)) if line.number == 1)
    g["entwurf"] = keep(g["ctx"], f"Entwurf, nie beschlossen: {FIRST} Dieser Satz wurde gestrichen.", "https://example.org/entwurf")
    g["k"].add_quote(law, sha256=g["entwurf"].sha256, quote=FIRST, actor="jutta", replaces=g["k"].evidence(law)[0]["id"])
    assert fresh(g) == 1 and "nie beschlossen" in checks(g).listing("kosten")


def test_g3_another_name_of_the_source_has_to_be_read(g):
    filed(g)
    edit(g, "1. [Gesetz, PDF-Seite 2]", "1. [Urteil, PDF-Seite 2]")
    assert fresh(g) == 1 and "[1] Urteil" in checks(g).listing("kosten")


def test_g3_another_address_of_the_source_has_to_be_read(g):
    edit(g, "\n2. [Papier]", "\n9. [Ohne Zitat](https://example.org/alt)\n2. [Papier]")
    edit(g, "Das endet bald.", "Das endet bald.[9](https://example.org/fest)")
    filed(g)
    edit(g, "https://example.org/alt", "https://example.org/neu")
    assert fresh(g) == 1 and "[9] Ohne Zitat (https://example.org/neu)" in checks(g).listing("kosten")


def test_g2_all_missing_reasons_are_named_at_once():
    known = {n: flowcheck.Place(n, "Satz", "Text.", (), (), "") for n in (1, 2, 3)}
    with pytest.raises(ReadingError, match="Stellen 1, 3: grund fehlt"):
        flowcheck._judged([{"nr": 1, "urteil": "eigene"}, {"nr": 2, "urteil": "eigene", "grund": "Rechnung"}, {"nr": 3, "urteil": "eigene"}], known)


# -- G4 -----------------------------------------------------------------------------------------------------------------

def refused(g, *, why="", kept=False) -> None:
    before = len(runs(g))
    for call in (lambda: checks(g).listing("kosten"), lambda: filed(g)):
        with pytest.raises((ReadingError, KnowledgeError, StoreError)) as caught:
            call()
        assert why in german(str(caught.value)) and FIRST not in str(caught.value)
    assert len(runs(g)) == before and (path(g) is not None) == kept


def test_g4_a_blocked_quote_stops_all_of_it(g):
    hide(g, "papier", "Mehr sagen wir nicht.")
    refused(g)


def test_g4_a_quote_closed_to_external_models_stops_all_of_it(g):
    keep(g["ctx"], PAPER_TEXT, "https://example.org/kopie", restrictions=NO_EXTERNAL)
    refused(g)


def test_g4_a_workspace_without_external_models_gives_nothing_and_its_page_asks_for_nothing(g):
    WorkspaceRegistry(g["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    refused(g)
    assert said(g) == "" and "gegengeprüft" not in page(g)


def test_g4_without_consent_nothing_is_read(g):
    with pytest.raises(ReadingError, match="external-process"):
        checks(g, AUTH).listing("kosten")


def test_g4_only_a_draft_goes_to_the_session(g):
    released(g)
    refused(g, why="Entwurf")


def test_g4_hidden_words_around_a_quote_are_covered(g):
    hide(g, "gesetz", "Seite eins")
    text = checks(g).listing("kosten")
    assert "Seite eins" not in text and f"Zitat (PDF-Seite 2): {FIRST}" in text and "davor: [gesperrt]" in text


def test_g4_words_hidden_in_another_document_make_the_quote_uncheckable(g):
    g["drittes"] = keep(g["ctx"], f"Drittes Papier. {SECOND} Ende.", "https://example.org/drittes")
    hide(g, "drittes", SECOND)              # it stands behind the quote from the law
    law = checks(g).listing("kosten").split("[1] Gesetz")[1].split("[2] Papier")[0]
    assert flowcheck.NOT_CHECKABLE in law and FIRST not in law and "Frist" not in law


def test_g4_hidden_words_the_view_would_cut_in_two_are_found_all_the_same(g, monkeypatch):
    monkeypatch.setattr(flowcheck, "AROUND", 45)
    assert "danach: Das gilt für alle Verträge. Die Frist en" in checks(g).listing("kosten")
    g["drittes"] = keep(g["ctx"], f"Drittes Papier. {SECOND} Ende.", "https://example.org/drittes")
    hide(g, "drittes", SECOND)
    assert "Die Frist" not in checks(g).listing("kosten")


def test_g4_short_hidden_words_in_the_article_stop_all_of_it(g):
    edit(g, "Das endet bald.", "Das trifft den Deckel.")
    hide(g, "papier", "den Deckel")
    refused(g, why="gesperrter Wortlaut")


@pytest.mark.parametrize("words, around", [(SECOND, 400), ("Mehr sagen wir nicht.", 400), (SECOND, 45)])
def test_g4_what_is_blocked_while_the_answer_is_made_does_not_go_out(g, monkeypatch, words, around):
    """Behind a quote, the quote itself, and cut in two by the end of what is shown."""
    monkeypatch.setattr(flowcheck, "AROUND", around)
    original = "gesetz" if words == SECOND else "papier"
    hidden, real, done = claim(g, original, words), Checks._hand_out, []

    def blocked(self, slug, draft, text, **more):
        done.append(text)
        real_handed = flowcheck.handed_out

        def late(*args, **given):
            g["k"].block("evidence", g["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
            return real_handed(*args, **given)
        monkeypatch.setattr(flowcheck, "handed_out", late)
        return real(self, slug, draft, text, **more)
    monkeypatch.setattr(Checks, "_hand_out", blocked)
    before = len(runs(g))
    with pytest.raises((ReadingError, StoreError)):
        checks(g).listing("kosten")
    assert done and len(runs(g)) == before


def test_g4_words_blocked_in_another_document_while_the_answer_is_made_do_not_go_out_cut_in_two(g, monkeypatch):
    monkeypatch.setattr(flowcheck, "AROUND", 45)
    g["drittes"] = keep(g["ctx"], f"Drittes Papier. {SECOND} Ende.", "https://example.org/drittes")
    hidden, real = claim(g, "drittes", SECOND), flowcheck.handed_out

    def late(*args, **given):
        g["k"].block("evidence", g["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
        return real(*args, **given)
    monkeypatch.setattr(flowcheck, "handed_out", late)
    before = len(runs(g))
    with pytest.raises(ReadingError):
        checks(g).listing("kosten")
    assert len(runs(g)) == before


def test_g4_words_hidden_in_a_source_quoted_only_earlier_stop_all_of_it(g):
    edit(g, "Das endet bald.", "Das trifft den Deckel.")
    g["texts"].save("kosten", flowown.without_quotes(body(g)), actor="jutta")
    hide(g, "papier", "den Deckel")
    refused(g, why="gesperrter Wortlaut")


@pytest.mark.parametrize("error", [OSError, StoreError, KnowledgeError, sqlite3.OperationalError])
def test_g4_a_quote_whose_text_cannot_be_read_is_not_checkable(g, monkeypatch, error):
    def broken(*_):
        raise error("x")
    monkeypatch.setattr(flowcheck, "_hidden", broken)
    assert flowcheck.NOT_CHECKABLE in checks(g).listing("kosten")


@pytest.mark.parametrize("field", ["grund", "vorschlag"])
def test_g4_a_reason_that_repeats_hidden_words_is_not_kept_and_not_shown_later(g, field):
    given = {**OFF, field: "Das Papier meint den Deckel."}
    filed(g, s2=given)
    assert "meint den Deckel" in said(g)
    hide(g, "papier", "den Deckel")
    now = said(g)
    assert "den Deckel" not in now and HIDDEN in now and "Der Deckel ist niedrig." in now
    kept = path(g).read_text()
    with pytest.raises(ReadingError, match=f"Stelle 2, {field}: wiederholt gesperrten"):
        filed(g, s2=given)
    assert path(g).read_text() == kept


def test_g4_a_reason_keeps_the_rule_for_every_typed_field(g, monkeypatch):
    monkeypatch.setattr(flowcheck.texts_of_articles, "plain_field_obstacles", lambda ctx, authority, fields, own: [
        name for name, text in fields.items() if text == OFF["grund"] and not own])
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        filed(g, s2=OFF)
    assert path(g) is None


def test_g4_words_blocked_while_a_reason_is_filed_are_not_kept(g, monkeypatch):
    hidden, real = claim(g, "papier", "den Deckel"), flowcheck.handed_out

    def late(*args, **given):
        g["k"].block("evidence", g["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
        return real(*args, **given)
    monkeypatch.setattr(flowcheck, "handed_out", late)
    with pytest.raises(ReadingError):
        filed(g, s2={**OFF, "grund": "Das Papier meint den Deckel."})
    assert path(g) is None


def test_g4_a_sentence_hidden_since_is_not_told_of_beside_the_article(g):
    filed(g, s2={**OFF, "grund": "Nur teils so."})
    g["drittes"] = keep(g["ctx"], "Drittes Papier. Der Deckel ist niedrig. Ende.", "https://example.org/drittes")
    hide(g, "drittes", "Der Deckel ist niedrig.")
    now = said(g)
    assert "1 Stelle offen" in now and now.count(HIDDEN) == 3 and "Deckel" not in now and "Nur teils so" not in now


def test_g4_a_reason_written_before_hidden_words_were_deleted_stays_covered(g, monkeypatch):
    filed(g, s2=OFF)
    monkeypatch.setattr(flowcheck.Repeats, "_wordings_and_gone", lambda self, originals: ([], "2000-01-01T00:00:00+00:00"))
    assert OFF["grund"] in said(g)
    monkeypatch.setattr(flowcheck.Repeats, "_wordings_and_gone", lambda self, originals: ([], "2100-01-01T00:00:00+00:00"))
    assert OFF["grund"] not in said(g)


def test_g4_an_article_begun_before_hidden_words_were_deleted_is_not_handed_out(g, monkeypatch):
    monkeypatch.setattr(flowcheck.Repeats, "_wordings_and_gone", lambda self, originals: ([], "2000-01-01T00:00:00+00:00"))
    assert FIRST in checks(g).listing("kosten")
    monkeypatch.setattr(flowcheck.Repeats, "_wordings_and_gone", lambda self, originals: ([], "2100-01-01T00:00:00+00:00"))
    with pytest.raises(ReadingError, match="gesperrter Wortlaut"):
        checks(g).listing("kosten")
    # deleted between the first version and the latest: a later one may have kept the words
    real = Articles._raw_version
    monkeypatch.setattr(Articles, "_raw_version", lambda self, slug, number=None: {
        **real(self, slug, number), **({"created_at": "2026-01-01T00:00:00+00:00"} if number == 1 else {})})
    monkeypatch.setattr(flowcheck.Repeats, "_wordings_and_gone", lambda self, originals: ([], "2026-06-01T00:00:00+00:00"))
    with pytest.raises(ReadingError, match="gesperrter Wortlaut"):
        checks(g).listing("kosten")


def test_g4_where_the_originals_cannot_be_named_nothing_is_told(g, monkeypatch):
    filed(g, s2=OFF)
    monkeypatch.setattr(KnowledgeStore, "sources_ever", lambda self, claims: {1: None})
    assert OFF["grund"] not in said(g)


# -- G5 -----------------------------------------------------------------------------------------------------------------

def damaged(data: dict, **change) -> dict:
    mark = next(iter(data["stellen"]))
    return {**data, "stellen": {**data["stellen"], mark: {**data["stellen"][mark], **change}}}


@pytest.mark.parametrize("change", [
    lambda x: "{", lambda x: "[]", lambda x: json.dumps({**x, "salz": "zz"}), lambda x: json.dumps({**x, "salz": None}),
    lambda x: json.dumps({**x, "artikel": "ein-anderer"}), lambda x: json.dumps({**x, "stellen": []}),
    lambda x: json.dumps({**x, "stellen": {"x": next(iter(x["stellen"].values()))}}),
    lambda x: json.dumps({**x, "stellen": {next(iter(x["stellen"])): 1}}),
    lambda x: json.dumps(damaged(x, urteil="bestaetigt")), lambda x: json.dumps(damaged(x, grund="x" * 601)),
    lambda x: json.dumps(damaged(x, vorschlag="x" * 1501)), lambda x: json.dumps(damaged(x, grund=None)),
    lambda x: json.dumps(damaged(x, am="gestern")), lambda x: json.dumps(damaged(x, am="2026-12-31T10:00:00")),
    lambda x: json.dumps(damaged(x, version="3")), lambda x: json.dumps(damaged(x, mehr="x"))])
def test_g5_a_file_nobody_wrote_here_is_no_reading(g, change):
    filed(g, s2=OFF)
    assert "Gegengeprüft am" in said(g)
    path(g).write_text(change(json.loads(path(g).read_text())))
    assert said(g).startswith("Dieser Artikel ist noch nicht gegengeprüft.") and READ not in said(g)
    assert "5 zu prüfen" in checks(g).listing("kosten")
    filed(g)
    assert "nichts offen" in said(g)


@pytest.mark.parametrize("which", ["file", "workspace", "folder"])
def test_g5_a_link_is_not_followed(g, tmp_path, which):
    filed(g)
    kept, elsewhere = path(g), tmp_path / "anderswo"
    link = {"file": kept, "workspace": kept.parent, "folder": kept.parent.parent}[which]
    link.rename(elsewhere)
    link.symlink_to(elsewhere)
    before = kept.read_bytes()
    assert ASK in said(g)
    if which != "file":
        with pytest.raises(ReadingError, match="Verknüpfung"):
            filed(g)
        assert kept.read_bytes() == before
    else:
        filed(g)                    # the link is replaced; what it led to stays as it was
        assert not kept.is_symlink() and elsewhere.read_bytes() == before


def test_g5_the_folders_belong_to_the_operator_alone(g):
    filed(g)
    assert [stat.S_IMODE(folder.stat().st_mode) for folder in path(g).parents[:2]] == [0o700, 0o700]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")
@pytest.mark.parametrize("which, mode", [(0, 0o000), (0, 0o500), (1, 0o000)])
def test_g5_a_folder_that_cannot_be_used_breaks_no_page_and_is_named(g, which, mode):
    filed(g)
    folder, before = path(g).parents[which], len(runs(g))
    folder.chmod(mode)
    try:
        assert ("noch nicht gegengeprüft" in said(g)) == (mode == 0)
        with pytest.raises(ReadingError, match="nicht benutzbar"):
            checks(g).save("kosten", verdicts(g), basis=number(g), actor="jutta")
        assert mode or len(runs(g)) == before
    finally:
        folder.chmod(0o700)


def test_g5_a_file_in_the_place_of_the_folder_is_named(g):
    folder = lesung_ablage.beside(g["root"]).parent / flowcheck.FOLDER
    folder.write_text("x")
    before = len(runs(g))
    assert ASK in said(g)
    with pytest.raises(ReadingError, match="nicht benutzbar"):
        filed(g)
    assert len(runs(g)) == before


def test_g6_the_day_is_that_of_the_latest_reading(g):
    filed(g)
    data = json.loads(path(g).read_text())
    path(g).write_text(json.dumps(damaged(data, am="2026-01-02T10:00:00+00:00")))
    assert "02.01.2026" not in said(g) and "Gegengeprüft am" in said(g)


# -- G6 -----------------------------------------------------------------------------------------------------------------

def test_g6_the_page_says_how_it_stands(g):
    assert said(g) == f"Dieser Artikel ist noch nicht gegengeprüft. Sage in der Claude-Sitzung: „{ASK}“"
    filed(g)
    day = ".".join(reversed(max(x["am"] for x in json.loads(path(g).read_text())["stellen"].values())[:10].split("-")))
    assert said(g) == f"Gegengeprüft am {day}: 5 Stellen gelesen, nichts offen. {READ}"
    filed(g, s2=OFF, s3={**OFF, "urteil": "ohne_beleg", "vorschlag": ""})
    now = said(g)
    assert now.startswith(f"Gegengeprüft am {day}: 5 Stellen gelesen, 2 Stellen offen. {READ} Offene Stellen ansehen")
    assert "Der Deckel ist niedrig.[1][2] Die Quelle trägt nur einen Teil: Das Zitat nennt" in now and now.count("Vorschlag:") == 1
    assert "<details><summary>Offene Stellen" in page(g) and "Es fehlt eine prüfbare Quelle:" in now
    filed(g, s2={**OFF, "urteil": "nicht_getragen"})
    assert "Die Quelle sagt das nicht:" in said(g)
    filed(g, s2=OFF, s3={**OFF, "urteil": "ohne_beleg"})
    edit(g, "Das endet bald.", "Das endet im Mai.")
    now = said(g)
    assert now.startswith(f"Seit der Gegenprüfung am {day} ist 1 Stelle neu zu prüfen. Sage in der Claude-Sitzung: „{ASK}“")
    assert "noch offen: 1 Stelle." in now and "Das endet" not in now and READ in now
    edit(g, "Der Deckel ist niedrig.", "")          # what is gone does not count
    assert "offen" not in said(g).replace("Offene", "")


def test_g6_it_stands_above_the_button_and_a_release_is_possible_at_any_time(g):
    filed(g, s2=OFF)
    text = page(g)
    assert text.index('id="freigeben"') < text.index('id="gegenpruefung"') < text.index("freigeben</button>")
    released(g)
    now = page(g)
    assert "1 Stelle offen" in now and "Diese Fassung ist freigegeben" in now


def test_g6_nobody_is_sent_to_the_session_for_a_released_version(g):
    released(g)
    assert ASK not in page(g) and "noch nicht gegengeprüft. Das geht nur mit einem Entwurf." in said(g)


def test_g6_what_a_session_wrote_is_shown_as_text(g):
    filed(g, s2={**OFF, "grund": "<script>alert(1)</script>", "vorschlag": "<b>x</b>"})
    assert "<script>alert(1)" not in page(g) and "&lt;script&gt;alert(1)" in page(g) and "<b>x</b>" not in page(g)
    edit(g, "Das endet bald.", "Das endet <i>y</i> bald.")
    filed(g, s3=OFF)
    assert "<i>y</i>" not in page(g) and "&lt;i&gt;y&lt;/i&gt; bald.[3]" in page(g)


def test_g6_the_page_reads_no_original_for_it(g, monkeypatch):
    filed(g, s2=OFF)
    version = g["texts"].shown("kosten")[0]
    for name in ("read_text", "stored_text", "_original", "_text_file"):
        monkeypatch.setattr(KnowledgeStore, name, lambda *_, **__: pytest.fail("read"))
    assert len(checks(g).shown("kosten", version)["offen"]) == 1


def test_g6_where_no_external_model_may_read_nobody_is_sent_to_the_session():
    check = {"am": "2026-12-31T10:00:00+00:00", "stellen": 96, "neu": 4, "offen": []}
    assert flow_check_lines(None, draft=True, external=False) == []
    assert flow_check_lines(check, draft=True, external=False) == [
        "Seit der Gegenprüfung am 31.12.2026 sind 4 Stellen neu zu prüfen.", READ]
    assert ASK in flow_check_lines(check, draft=True, external=True)[0]

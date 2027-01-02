"""Quotes at the notes of a flowing text, stage 2 (ADR-082, addendum of 30.12.2026).

G1 of a hidden quote only the quote is hidden, the source stays to be read, unless the document itself is what is hidden;
G2 a hidden quote still stops saving, release and package, and a person takes it out with one press; G3 no model is given
the list of the sources or what hangs on it, and none changes it; G4 reading together opens less and decides the same;
G5 the printed view and the comparison of versions show sources and never a mark."""

import html
import json
import re
import sqlite3

import pytest

from open_intelligence.knowledge import cli, flowown, flowroles, store
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.flowroles import FlowRunError, check_draft, write_draft
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german

from flow_model_helpers import LIMIT, answer, hints, priced
from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, extended, ordered, saved, styled, t  # noqa: F401
from test_flow_notes import (FIRST, LAW, NOTED, OTHER, PAPER, TWICE, block, h,  # noqa: F401
                             hang, hanging, hide, keep, n, release)
from test_lesung import CONSENT, s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

ENV = {}
THIRD = "Mehr sagen wir nicht."
LISTED = f"[Papier]({PAPER})"


def bar(h, note=2, which=0, reason="privacy") -> int:  # noqa: F811
    """Block one quote of a note, and nothing else."""
    number = hanging(h)[note][which]
    h["k"].block("evidence", h["k"].evidence(number)[0]["id"], reason=reason, actor="jutta")
    return number


def seen(h):  # noqa: F811
    return Articles(KnowledgeStore(h["ctx"], CONSENT)).shown("kosten")[0]


def pressed(h, value, **fields):  # noqa: F811
    return saved(h, heraus=value, **fields)


# -- G1: only the quote is hidden ----------------------------------------------------------------------------------------

def test_g1_the_source_of_a_hidden_quote_stays_to_be_read(h):
    number = bar(h)
    version = seen(h)
    assert LISTED in version["body"] and "[gesperrt]" not in version["body"]
    assert list(version["hidden_quotes"].values()) == [[number]] and version["protected"] == "1 quotes of sources hidden"
    line = next(p for p in Articles(KnowledgeStore(h["ctx"], CONSENT)).shown("kosten")[1] if p["hidden_quotes"])
    assert line["text"].startswith(LISTED) and line["hidden"]
    assert german(version["protected"]) == "Ein Zitat einer Quelle ist gesperrt"
    for page in (HERE, f"{HERE}?ansicht=lesen", f"{HERE}?ansicht=druck", f"{HERE}/zitat/2?fussnote=fenster"):
        answered = h["c"].get(page)
        assert answered.status_code == 200 and THIRD not in shown(answered.text) and "[gesperrt]" not in answered.text
    assert "Papier" in shown(h["c"].get(f"{HERE}?ansicht=lesen").text)


@pytest.mark.parametrize("how", ["blocked", "text_version", "deleted", "name", "unknown", "unreadable"])
def test_g1_the_line_is_hidden_where_more_than_the_quote_is(h, monkeypatch, how):
    if how != "name":
        bar(h)
    if how == "blocked":
        monkeypatch.setattr(type(h["ctx"]), "blocked_among", lambda self, shas: {x for x in shas if x == h["papier"].sha256})
    elif how == "text_version":
        monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha, cache=None: ("withdrawn", "x"))
    elif how == "deleted":
        monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha, cache=None: ("unavailable", "x"))
    elif how == "name":
        secret = "Geheimes Papier über den Deckel der Verbände"
        h["texts"].save("kosten", body(h).replace("[Papier]", f"[{secret}]"), actor="jutta")
        h["zweites"] = keep(h["ctx"], f"Es gibt ein Schreiben: {secret}. Ende.", "https://example.org/zweites")
        bar(h)
        hide(h, "zweites", secret)
        assert secret not in seen(h)["body"] and f"({PAPER}) [[" not in seen(h)["body"]
    elif how == "unknown":
        monkeypatch.setattr(KnowledgeStore, "sources_ever", lambda self, claims: {c: None for c in claims})
    else:
        def fails(self, claims):
            raise sqlite3.OperationalError("x")
        monkeypatch.setattr(KnowledgeStore, "sources_ever", fails)
    version = seen(h)
    assert LISTED not in version["body"] and "[gesperrt]" in version["body"] and not version["hidden_quotes"]


def test_g1_the_document_under_the_address_counts_even_if_the_quote_is_of_another(h, monkeypatch):
    bar(h)
    from open_intelligence.knowledge import flownotes
    asked = []
    monkeypatch.setattr(flownotes, "held", lambda k, urls: asked.append(urls) or {u: [flownotes.Held("f" * 64, "", "")] for u in urls})
    assert LISTED not in seen(h)["body"] and asked == [[PAPER]]


def test_g1_words_of_the_text_that_repeat_the_hidden_quote_are_hidden_as_before(h):
    h["texts"].save("kosten", body(h).replace("Das endet bald.", f"Sie schreiben: {THIRD}"), actor="jutta")
    bar(h)
    version = seen(h)
    assert THIRD not in version["body"] and LISTED in version["body"] and "[gesperrt]" in version["body"]
    assert version["protected"] == "1 passages hidden" and len(version["hidden_passages"]) == 2


def test_g1_a_hidden_quote_in_the_text_itself_hides_its_place_as_before(h):
    number = hanging(h)[2][0]
    h["texts"].save("kosten", body(h).replace("## Quellen", f"> [[A{number}]]\n\n## Quellen"), actor="jutta")
    bar(h)
    version = seen(h)
    assert version["body"].count("[gesperrt]") == 1 and LISTED in version["body"]


def at_source(h, start="[Papier]") -> int:  # noqa: F811
    return next(p["position"] for p in h["texts"].shown("kosten")[1] if (p["text"] or "").startswith(start))


def test_g1_what_people_wrote_about_the_line_stays_hidden(h, tmp_path):
    """The line is shown, what was said about its quote may paraphrase it."""
    where, version = at_source(h), h["texts"].version("kosten")["number"]
    h["texts"].comment("kosten", "Sagt sinngemäß: kein Wort mehr", actor="jutta", position=where)
    h["texts"].propose("kosten", where, "- Ersatz sinngemäß", actor="jutta")
    assert "sinngemäß" in h["texts"].export_markdown("kosten", with_comments=True)
    bar(h)
    assert [c["text"] for c in h["texts"].comments("kosten", version)] == [None]
    assert [(p["hidden"], p["text"]) for p in h["texts"].proposals("kosten")] == [(True, None)]
    copy = h["texts"].export_markdown("kosten", with_comments=True)
    assert "sinngemäß" not in copy and LISTED not in copy and "[gesperrt]" in copy
    with pytest.raises(KnowledgeError):
        h["texts"].propose("kosten", where, "- Neu", actor="jutta")


@pytest.mark.parametrize("quote, name, address", [
    ("Frau Erika Muster.", "Brief von Frau Erika Muster", "brief"), ("Max Mustermann,", "Brief von Max Mustermann", "brief"),
    ("Max Mustermann", "Brief", "Max%20Mustermann.pdf"), ("Max Mustermann", "Brief", "brief-max-mustermann.pdf"),
    ("Die geheime Liste der Verbandsleute", "Brief", "Die%20geheime%20Liste%20der%20Verbandsleute.pdf"),
    ("Max Mustermann", "Brief", "brief")])
def test_g1_a_hidden_quote_is_known_in_every_form_a_source_can_give_it(h, quote, name, address):
    url = f"https://example.org/{address}"
    keep(h["ctx"], f"Es schrieb {quote} Und so weiter.", url)
    h["texts"].save("kosten", body(h).replace("4. [Ohne Dokument](https://example.org/fehlt)", f"4. [{name}]({url})"), actor="jutta")
    hang(h, (4, quote))
    bar(h, 4)
    assert (url in seen(h)["body"]) == ((name, address) == ("Brief", "brief"))


def test_g1_an_address_that_spells_out_what_is_hidden_elsewhere_hides_the_line(h):
    url, secret = "https://example.org/Die%20geheime%20Liste%20der%20Verbandsleute.pdf", "Die geheime Liste der Verbandsleute"
    keep(h["ctx"], "Ein harmloser Satz steht hier.", url)
    h["zweites"] = keep(h["ctx"], f"Es gibt sie: {secret}. Ende.", "https://example.org/zweites")
    h["texts"].save("kosten", body(h).replace("4. [Ohne Dokument](https://example.org/fehlt)", f"4. [Brief]({url})"), actor="jutta")
    hang(h, (4, "Ein harmloser Satz steht hier."))
    bar(h, 4)
    assert url in seen(h)["body"]
    hide(h, "zweites", secret)
    assert url not in seen(h)["body"]


@pytest.mark.parametrize("erased", [False, True])
def test_g1_a_short_hidden_quote_in_the_name_of_its_source_hides_the_line(h, erased):
    keep(h["ctx"], "Es schrieb Max Mustermann, wie immer.", "https://example.org/brief")
    h["texts"].save("kosten", body(h).replace("4. [Ohne Dokument](https://example.org/fehlt)",
                                              f"4. [{'Brief' if erased else 'Brief von max MUSTERMANN'}](https://example.org/brief)"),
                    actor="jutta")
    hang(h, (4, "Max Mustermann"))
    number = bar(h, 4)
    if erased:
        with sqlite3.connect(h["k"].path) as db:
            db.execute("PRAGMA foreign_keys=OFF")
            for name, in db.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name = 'evidence'").fetchall():
                db.execute(f'DROP TRIGGER "{name}"')
            db.execute("UPDATE evidence SET quote = NULL WHERE claim = ?", (number,))
        assert h["texts"]._holds_wording("Brief", [number])
        return
    version = seen(h)
    assert "mustermann" not in version["body"].lower() and version["hidden_quotes"] == {}


def test_g1_the_other_hidden_fields_are_named_before_the_quotes(h):
    h["zweites"] = keep(h["ctx"], "Geschrieben mit dem geheimen Werkzeug Siebzehn B.", "https://example.org/zweites")
    h["texts"].save("kosten", body(h) + "\n", actor="jutta", tools="dem geheimen Werkzeug Siebzehn B")
    bar(h)
    hide(h, "zweites", "dem geheimen Werkzeug Siebzehn B")
    assert seen(h)["protected"] == "the tools entry is hidden"
    page = shown(h["c"].get(HERE).text)
    assert "Hilfsmittel ist gesperrt" in page and "Zu Fußnote 2 ist ein Zitat gesperrt" in page
    assert "Ersetze oder lösche diese Zeilen" not in page


def test_g1_the_document_of_the_quote_counts_even_if_the_address_leads_to_none(h, monkeypatch):
    bar(h)
    from open_intelligence.knowledge import flownotes
    monkeypatch.setattr(flownotes, "held", lambda k, urls: {u: [] for u in urls})
    assert LISTED in seen(h)["body"]
    monkeypatch.setattr(type(h["ctx"]), "blocked_among", lambda self, shas: {x for x in shas if x == h["papier"].sha256})
    assert LISTED not in seen(h)["body"]


def test_g1_a_line_with_more_below_it_is_no_line_of_a_source(h):
    text = body(h).replace(f"{LISTED} [[A3]]", f"{LISTED} [[A3]]\n   Dazu noch dies.")
    h["texts"].save("kosten", text, actor="jutta")
    bar_number(h, 3)
    version = seen(h)
    assert LISTED not in version["body"] and not version["hidden_quotes"]


def bar_number(h, number):  # noqa: F811
    h["k"].block("evidence", h["k"].evidence(number)[0]["id"], reason="privacy", actor="jutta")


def test_g1_an_article_of_passages_is_shown_as_before(h):
    h["texts"].create("anders", title="Anders", actor="jutta")
    h["texts"].save("anders", f"# Anders\n\nEin Satz.\n\n## Quellen\n\n2. {LISTED} [[A3]]\n", actor="jutta")
    assert LISTED in h["texts"].shown("anders")[0]["body"]
    bar_number(h, 3)
    version = Articles(KnowledgeStore(h["ctx"], CONSENT)).shown("anders")[0]
    assert LISTED not in version["body"] and version["protected"] == "1 passages hidden"


def test_g1_what_is_hidden_for_another_reason_stays_hidden(h, monkeypatch):
    """No claim on the line is hidden, or hidden wording runs across the passages: neither is a hidden quote."""
    raw = h["texts"]._raw_version("kosten")
    passages, texts = h["texts"]._raw_passages(raw), h["texts"]._hidden_texts()
    at = next(p["position"] for p in passages if p["claims"])
    assert h["texts"]._only_quotes_hidden(raw, passages, {at: "x"}, texts) == {}
    bar(h)
    real = Articles._hidden
    monkeypatch.setattr(Articles, "_hidden", lambda self, *a, **k: (real(self, *a, **k)[0], "repeats something"))
    version = seen(h)
    assert version["body"] is None and version["hidden_quotes"] == {} and version["protected"] == "repeats something"


# -- G2: it still stops, and is taken out ----------------------------------------------------------------------------------

def test_g2_a_hidden_quote_stops_saving_release_and_package(h, tmp_path):
    bar(h)
    with pytest.raises(KnowledgeError):
        h["texts"].save("kosten", body_raw(h).replace("niedrig", "hoch"), actor="jutta")
    assert "hidden" in {p["code"] for p in h["texts"].problems("kosten")}
    with pytest.raises(KnowledgeError):
        release(h)
    before = h["texts"].version("kosten")["number"]
    refused = saved(h, text_0=typed(h).replace("niedrig", "hoch"))
    assert refused.status_code == 400 and "hoch" in refused.text and h["texts"].version("kosten")["number"] == before


def test_g2_a_quote_blocked_after_the_release_ends_it(h, tmp_path):
    release(h)
    bar(h)
    with pytest.raises(Exception):
        Packages(KnowledgeStore(h["ctx"], CONSENT)).build("kosten", tmp_path / "aus", actor="jutta")
    assert not (tmp_path / "aus").exists() or not any((tmp_path / "aus").iterdir())


def body_raw(h) -> str:  # noqa: F811
    return h["texts"]._raw_version("kosten")["body"]


def typed(h) -> str:  # noqa: F811
    return shown(re.search(r'<textarea id="text_0"[^>]*>(.*?)</textarea>', h["c"].get(HERE).text, re.S)[1]).strip("\n")


def test_g2_one_press_takes_the_hidden_quotes_out_and_the_source_stays(h):
    number, others = bar(h), hanging(h)[1]
    page = h["c"].get(HERE).text
    value = html.unescape(re.search(r'name="heraus" value="([^"]*)"', page)[1])
    assert value.split() == [f"2:{number}"] and "Zu Fußnote 2 ist ein Zitat gesperrt" in shown(page)
    answered = pressed(h, value)
    assert answered.status_code == 303 and "1%20Zitat%20ist%20herausgenommen" in answered.headers["location"]
    assert hanging(h) == {1: others} and LISTED in body(h)
    assert f"[[A{number}]]" in h["texts"]._raw_version("kosten", h["texts"].version("kosten")["number"] - 1)["body"]
    assert 'name="heraus"' not in h["c"].get(HERE).text
    release(h)


def test_g2_what_was_typed_is_saved_with_it(h):
    number = bar(h)
    text = typed(h).replace("Der Deckel ist niedrig.", "Der Deckel ist zu niedrig.")
    assert pressed(h, f"2:{number}", text_0=text).status_code == 303
    assert "zu niedrig" in body(h) and 2 not in hanging(h)


def test_g2_one_of_two_quotes_is_taken_out_from_the_window(h):
    first, second = hanging(h)[1]
    window = h["c"].get(f"{HERE}/zitat/1?fussnote=fenster").text
    assert re.findall(r'form="fliesstext" name="heraus" value="([^"]+)"', window) == [f"1:{first}", f"1:{second}"]
    assert 'name="heraus"' not in h["c"].get(f"{HERE}/zitat/1?fussnote=seite").text
    assert pressed(h, f"1:{first}").status_code == 303 and hanging(h)[1] == (second,)


@pytest.mark.parametrize("value", ["2:999999", "1:{two}", "9:{two}", "2", "x:y", "2:{two};1:1", "2:-1"])
def test_g2_a_quote_that_does_not_hang_there_changes_nothing(h, value):
    before, number = body(h), hanging(h)[2][0]
    answered = pressed(h, value.replace("{two}", str(number)))
    assert answered.status_code == 400 and body(h) == before
    if not re.fullmatch(r"\d+:\S*\d", value.replace("{two}", "3")) or ";" in value or "-" in value:
        assert "dieses Zitat gibt es hier nicht" in answered.text


def test_g2_the_refusal_names_the_way_out_in_german(h):
    bar(h)
    refused = shown(saved(h, text_0=typed(h).replace("niedrig", "hoch")).text)
    assert "Gesperrte Zitate herausnehmen und speichern“" in refused and "may not be used" not in refused


def test_g2_enter_in_a_field_only_saves(h):
    """The first button of a form in the page is the one Enter presses."""
    bar(h)
    page = h["c"].get(HERE).text
    buttons = [m[0] for m in re.finditer(r"<button[^>]*>", page) if 'form="fliesstext"' in m[0] or m.start() > page.index('<form id="fliesstext"')]
    assert "name=" not in buttons[0] and 'form="fliesstext"' in buttons[0] and any('name="heraus"' in b for b in buttons[1:])


def test_g2_a_source_that_went_with_its_quote_is_not_said_to_stay(h):
    first, _ = hanging(h)[1]
    text = typed(h).replace(f"\n1. [Gesetz, PDF-Seite 2]({LAW}#page=2)", "").replace(f"[1]({LAW}#page=2)", "")
    place = pressed(h, f"1:{first}", text_0=text).headers["location"]
    assert "herausgenommen" in place and "bleibt%20stehen" not in place


def test_g2_taking_out_leaves_every_other_character():
    text = flowown.hung(NOTED, {line.start: [100 + line.number, 200] for line in flowown.source_lines(NOTED)[:3]})
    assert flowown.unhung(text, {}) == text
    assert flowown.unhung(text, {2: {102}}) == text.replace(" [[A102]]", "")
    assert flowown.unhung(text, {i: {100 + i, 200} for i in (1, 2, 3)}) == NOTED
    with pytest.raises(flowown.SourceChanged):
        flowown.unhung(text, {1: {102}})


# -- G3: the models ----------------------------------------------------------------------------------------------------------

def material(h, role="checker") -> dict:  # noqa: F811
    return h["texts"].model_subject("kosten").material(instruction="")


def test_g3_a_model_is_given_neither_the_sources_nor_their_quotes(h):
    made = material(h)
    assert made["quotes"] == {} and set(made["cited"]) == {c for claims in hanging(h).values() for c in claims}
    sent = flowroles._messages("checker", made)[1]["content"]
    for words in (FIRST, TWICE, THIRD, "[[A", "Gesetz, PDF-Seite 2", "Papier]"):
        assert words not in sent
    assert "Der Deckel ist niedrig." in sent


def test_g3_a_quote_that_also_stands_in_the_text_is_given(h):
    number = hanging(h)[1][0]
    h["texts"].save("kosten", body(h).replace("## Quellen", f"> [[A{number}]]\n\n## Quellen"), actor="jutta")
    assert set(material(h)["quotes"]) == {number}


def test_g3_a_quote_at_a_note_that_is_hidden_stops_every_request(h):
    bar(h)
    before = len(h["net"].posted)
    with pytest.raises((FlowRunError, KnowledgeError)):
        check_draft(h["texts"], "kosten", priced(), actor="jutta", env={}, limit_usd=LIMIT)
    assert len(h["net"].posted) == before


def source_passage(h, start="[Papier]") -> int:  # noqa: F811
    return next(p["position"] for p in material(h)["passages"] if p["text"].startswith(start))


def test_g3_no_model_writes_among_the_sources(h):
    before = len(h["net"].posted)
    with pytest.raises(FlowRunError) as caught:
        write_draft(h["texts"], "kosten", priced(), actor="jutta", instruction="Neu.", position=source_passage(h), env={},
                    limit_usd=LIMIT)
    assert "Quellenverzeichnis" in german(str(caught.value)) and len(h["net"].posted) == before


def test_g3_a_hint_on_a_source_is_refused(h):
    class Reply:
        finish_reason = "end_turn"

        def __init__(self, position):
            self.text = hints({"position": position, "kind": "kritik", "explanation": "Kurz."})
    made = material(h)
    first = next(p["position"] for p in made["passages"] if p["text"].startswith("Der Deckel"))
    assert [x["position"] for x in flowroles._hints(Reply(first), made)] == [first]
    with pytest.raises(flowroles._Refused, match="C3"):
        flowroles._hints(Reply(source_passage(h)), made)


def test_g3_a_new_wording_that_would_become_the_list_of_the_sources_is_refused(h):
    """A second part of this name behind the first would be the list from then on, and its quotes would hang nowhere."""
    h["texts"].save("kosten", body(h).replace("## Angaben für", "## Schluss\n\nEin letzter Satz.\n\n## Angaben für"), actor="jutta")
    position = source_passage(h, "Ein letzter Satz.")
    h["net"].replies = [answer(f"Neu.\n\n## Quellen\n\n9. [Neu]({OTHER})")]
    with pytest.raises(FlowRunError, match="W5") as caught:
        write_draft(h["texts"], "kosten", priced(), actor="jutta", instruction="Neu.", position=position, env=ENV, limit_usd=LIMIT)
    assert "Quellenverzeichnis" in german(str(caught.value)) and h["texts"].proposals("kosten") == []
    h["net"].replies = [answer("Ein anderer letzter Satz.")]
    assert write_draft(h["texts"], "kosten", priced(), actor="jutta", instruction="Neu.", position=position, env=ENV,
                       limit_usd=LIMIT)["proposals"]


def test_g3_another_style_leaves_the_sources_and_their_quotes(h):
    before = hanging(h)
    page = styled(h, "# Neu\n\n[[E1]]\n\nAnders gesagt.\n\n[[E2]]\n")          # E1: her words, E2: the sources
    assert page.status_code == 303, page.text[-1500:]
    sent = json.dumps(h["net"].sent()["user"], ensure_ascii=False)
    assert "[[A" not in sent and FIRST not in sent and THIRD not in sent
    place = page.headers["location"].split("?")[0]
    offered = h["c"].get(place).text
    assert "[[A" not in offered
    assert post(h["c"], f"{place}/uebernehmen", offered, basis_version=str(h["texts"].version("kosten")["number"])).status_code == 303
    assert hanging(h) == before and "Anders gesagt." in body(h)


def test_g3_what_stands_beside_the_sources_is_what_is_examined():
    old = flowown.hung(NOTED, {line.start: [100 + line.number] for line in flowown.source_lines(NOTED)[:3]})
    assert "[[A" not in flowown.beside_sources(old, old) and flowown.beside_sources("# T\n\nX.\n", old) == old
    text = flowown.beside_sources(old, old.replace("Das endet bald.", "Das endet bald. [[A7]]"))
    assert "[[A7]]" in text and "[[A101]]" not in text
    for change in (lambda b: b.replace(" [[A102]]", ""), lambda b: b.replace("[[A102]]", "[[A103]]"),
                   lambda b: b.replace("[Papier]", "[Anderes]"), lambda b: b.split("## Quellen")[0],
                   lambda b: b + f"5. [Neu]({OTHER})\n", lambda b: b.replace("2. [Papier]", "7. [Papier]")):
        assert flowown.beside_sources(old, change(old)) is None


def test_g3_space_behind_the_list_is_no_change_of_it(h):
    text = typed(h)
    end = "4. [Ohne Dokument](https://example.org/fehlt)"
    assert saved(h, text_0=text.replace(end, end + " \n\n## Ende\n\nSatz.")).status_code == 303
    raw = h["texts"]._raw_version("kosten")["body"]
    assert end + " \n" in raw and flowown.beside_sources(raw, raw.replace("niedrig", "hoch"))
    assert flowown.beside_sources(raw, raw.replace(end + " ", end + " x")) is None


def test_g3_blank_lines_in_the_list_do_not_stop_another_style(h):
    assert saved(h, text_0=typed(h).replace("## Quellen\n\n", "## Quellen\n\n\n")).status_code == 303
    page = styled(h, "# Neu\n\n[[E1]]\n\nAnders gesagt.\n\n[[E2]]\n")
    assert page.status_code == 303, page.text[-1500:]


def test_g3_an_order_that_comes_back_keeps_the_sources(h):
    order = ordered(h)
    given = h["orders"].hand_out(order)
    assert "[[A" not in given and THIRD not in given
    before = hanging(h)
    extended(h, order, text=h["orders"].packed("kosten")[1].text.replace("[[E1]]", "[[E1]]\n\nUnd er ist zu niedrig."))
    place = f"{HERE}/nachtrag/{order}"
    page = h["c"].get(place).text
    assert "[[A" not in page
    assert post(h["c"], f"{place}/uebernehmen", page, ergebnis="1").status_code == 303
    assert hanging(h) == before and "zu niedrig" in body(h)


SECOND_LIST = "\n\n## Quellen\n\n- eine andere Liste\n"


def test_g3_neither_a_style_nor_an_order_brings_a_second_list_of_sources(h):
    page = styled(h, "# Neu\n\n[[E1]]\n\n[[E2]]" + SECOND_LIST)
    assert page.status_code == 400 and "Regel W5" in page.text and h["texts"].proposals("kosten") == []
    order = ordered(h)
    with pytest.raises(ReadingError, match="Quellenverzeichnis bleibt"):
        extended(h, order, text=h["orders"].packed("kosten")[1].text.rstrip() + SECOND_LIST)


@pytest.mark.parametrize("line", ["5. Bundesamt, Sonderauswertung (nicht im Netz)", f"5) [Verbände]({PAPER})", "Ein Absatz."])
def test_g3_no_answer_adds_anything_to_the_list(h, line):
    page = styled(h, f"# Neu\n\n[[E1]]\n\nAnders gesagt.\n\n[[E2]]\n\n{line}\n")
    assert page.status_code == 400 and "Regel W5" in page.text and h["texts"].proposals("kosten") == []


def test_g3_the_heading_behind_the_list_is_not_replaced_by_words(h):
    h["texts"].save("kosten", body(h).replace("## Angaben für", "## Schluss\n\nEin letzter Satz.\n\n## Angaben für"), actor="jutta")
    h["net"].replies = [answer("Zum Schluss noch dies.")]
    with pytest.raises(FlowRunError, match="W5"):
        write_draft(h["texts"], "kosten", priced(), actor="jutta", instruction="Neu.", position=source_passage(h, "Schluss"),
                    env=ENV, limit_usd=LIMIT)


def test_g3_words_among_the_sources_stay_too():
    old = f"# T\n\nX.\n\n## Quellen\n\nStand: Mai.\n\n1. {LISTED} [[A3]]\n\nEnde der Liste"
    assert flowown.beside_sources(old, old.replace("X.", "Y.")) == "# T\n\nY.\n\n"
    assert flowown.beside_sources(old, old + "\n\nNoch ein Absatz.") is None
    assert flowown.beside_sources(old, old.replace("Mai", "Jun")) is None and flowown.beside_sources(old, old + "n") is None


def test_g3_an_order_does_not_put_a_quote_of_a_note_into_the_text(h):
    order, number = ordered(h), hanging(h)[1][0]
    with pytest.raises(ReadingError, match="eigenen Marke"):
        extended(h, order, text=h["orders"].packed("kosten")[1].text.replace("[[E1]]", f"[[E1]]\n\n> [[A{number}]]\n\nWeiter."))


# -- G4: reading together --------------------------------------------------------------------------------------------------------

def opened(monkeypatch, k) -> list:
    """The connections to the knowledge database from now on."""
    made, real = [], store.sqlite3.connect

    def connect(database, *args, **more):
        db = real(database, *args, **more)
        if str(k.path) in str(database):
            made.append(db)
        return db
    monkeypatch.setattr(store.sqlite3, "connect", connect)
    return made


def test_g4_inside_the_block_one_connection_is_handed_on_and_closed_at_the_end(h, monkeypatch):
    k = KnowledgeStore(h["ctx"], CONSENT)
    made = opened(monkeypatch, k)
    with k.reading_together():
        for _ in range(5):
            k.claims()
        with k.reading_together():
            k.claims()
        inside = len(made)
        made[-1].execute("SELECT 1")
    assert inside < 5
    for db in made:
        with pytest.raises(sqlite3.ProgrammingError):
            db.execute("SELECT 1")
    before = len(made)
    k.claims()
    k.claims()
    assert len(made) >= before + 2


def test_g4_two_operations_at_once_do_not_share_one(h):
    k = KnowledgeStore(h["ctx"], CONSENT)
    with k.reading_together():
        with k._db() as one, k._db() as other:
            assert one is not other


def test_g4_a_connection_that_failed_wrote_or_is_open_is_not_handed_on(h):
    k = KnowledgeStore(h["ctx"], CONSENT)
    with k.reading_together():
        with k._db() as clean:
            pass
        with k._db() as again:
            assert again is clean
            again.execute("CREATE TEMP TABLE x (a)")
            again.execute("INSERT INTO x VALUES (1)")
        with k._db() as after_writing:
            assert after_writing is not clean
        with pytest.raises(ZeroDivisionError):
            with k._db():
                1 / 0
        with k._db() as after_error:
            assert after_error is not after_writing
            after_error.execute("BEGIN")
        with k._db() as after_open:
            assert after_open is not after_error and not after_open.in_transaction
        with k._transaction() as writing:
            assert writing is not after_open


def test_g4_a_block_set_by_another_process_inside_the_block_counts_at_once(h):
    k, number = KnowledgeStore(h["ctx"], CONSENT), hanging(h)[2][0]
    with k.reading_together():
        assert k.hidden_among([number]) == {number: None}
        bar(h)
        assert k.hidden_among([number])[number]


def test_g4_many_claims_are_answered_as_one(h):
    k = h["k"]
    bar(h)
    numbers = [c for claims in hanging_raw(h) for c in claims]
    found = k.hidden_among([*numbers, 999999])
    assert found == {c: k.claim(c)["text_hidden"] for c in numbers} and sum(map(bool, found.values())) == 1


def hanging_raw(h):  # noqa: F811
    return [line.claims for line in flowown.source_lines(body_raw(h))]


# -- G5: print and comparison ------------------------------------------------------------------------------------------------------

def test_g5_the_printed_list_keeps_its_numbers_and_makes_no_new_notes(h):
    page = h["c"].get(f"{HERE}?ansicht=druck").text
    article = page[page.index('<article class="druck">'):page.index("</article>")]
    assert re.findall(r"<sup[^>]*>(\d+)</sup>", article) == ["1", "2", "3"] and "Weitere Anmerkungen" not in article
    assert re.findall(r'<li value="(\d+)">', article) == ["1", "2", "3", "4"] and "[[A" not in article
    assert html.unescape(article).count("example.org/gesetz.pdf#page=2") == 1


def test_g5_a_note_without_a_source_line_is_numbered_behind_the_list(h):
    h["texts"].save("kosten", body(h).replace("Das endet bald.", f"Das endet [bald]({OTHER})."), actor="jutta")
    page = h["c"].get(f"{HERE}?ansicht=druck").text
    article = page[page.index('<article class="druck">'):page.index("</article>")]
    assert re.findall(r"<sup[^>]*>(\d+)</sup>", article) == ["1", "2", "5", "3"]
    assert "Weitere Anmerkungen" in article and 'start="5"' in article


def changes(h, old, new) -> list[dict]:  # noqa: F811
    return h["texts"].diff("kosten", old, new)


def test_g5_the_comparison_says_how_many_quotes_came_and_went(h):
    now = h["texts"].version("kosten")["number"]
    found = {c["source"]: c["quotes"] for c in changes(h, now - 1, now)}
    assert found == {1: {"new": 2, "gone": 0}, 2: {"new": 1, "gone": 0}}
    back = {c["source"]: c["quotes"] for c in changes(h, now, now - 1)}
    assert back == {1: {"new": 0, "gone": 2}, 2: {"new": 0, "gone": 1}}
    page = h["c"].get(f"/artikel/kosten/versionen?a={now - 1}&b={now}").text
    assert "Quelle 1 · 2 Zitate dazu" in shown(page) and "Quelle 2 · 1 Zitat dazu" in shown(page) and "[[A" not in page


def test_g5_a_source_and_its_quotes_changed_at_once(h):
    now = h["texts"].version("kosten")["number"]
    h["texts"].save("kosten", flowown.unhung(body(h), {2: set(hanging(h)[2])}).replace("[Papier]", "[Papier vom Mai]"), actor="jutta")
    found = [c for c in changes(h, now, now + 1) if c.get("source") == 2]
    assert found and sum(c["quotes"]["gone"] for c in found) == 1
    page = h["c"].get(f"/artikel/kosten/versionen?a={now}&b={now + 1}").text
    assert "1 Zitat weg" in shown(page) and "[[A" not in page


def test_g5_a_source_put_in_between_is_the_only_change(h):
    now, text = h["texts"].version("kosten")["number"], body(h)
    for old, new in ((4, 5), (3, 4), (2, 3)):
        text = text.replace(f"\n{old}. [", f"\n{new}. [").replace(f"[{old}](", f"[{new}](")
    h["texts"].save("kosten", text.replace(f"\n3. {LISTED}", f"\n2. [Neu]({OTHER})\n3. {LISTED}"), actor="jutta")
    found = changes(h, now, now + 1)
    assert [(c["op"], c["source"], c["quotes"]) for c in found if "source" in c] == [("added", 2, {"new": 0, "gone": 0})]


def test_g5_a_note_that_leads_elsewhere_is_said_whatever_else_changed(h):
    now = h["texts"].version("kosten")["number"]
    h["texts"].save("kosten", body(h).replace(f"bald.[3]({LAW}#page=3)", f"sehr bald.[3]({OTHER})"), actor="jutta")
    words = str(changes(h, now, now + 1))
    assert OTHER in words and f"{LAW}#page=3" in words and PAPER not in words


def test_g5_a_line_hidden_in_one_version_is_said_so(h):
    now = h["texts"].version("kosten")["number"]
    block(h, "papier")
    entry = next(c for c in changes(h, now - 1, now) if c["op"] == "changed" and "[gesperrt]" in str(c["words"]))
    assert entry["words"] and "source" not in entry
    page = h["c"].get(f"/artikel/kosten/versionen?a={now - 1}&b={now}").text
    assert "[gesperrt]" in page and not re.search(r'<div class="passage">\s*</div>', page)


def test_g5_no_number_in_print_stands_for_two_things(h):
    text = body(h).replace("4. [Ohne Dokument](https://example.org/fehlt)", "5. Amt, Auskunft vom Mai (nicht im Netz)")
    h["texts"].save("kosten", text.replace("Das endet bald.", f"Das endet [bald]({OTHER})."), actor="jutta")
    page = h["c"].get(f"{HERE}?ansicht=druck").text
    article = page[page.index('<article class="druck">'):page.index("</article>")]
    assert '<li value="5">' in article and re.findall(r"<sup[^>]*>(\d+)</sup>", article) == ["1", "2", "6", "3"]


def test_g5_words_below_a_source_line_are_compared(h):
    text = body(h).replace(f"{LISTED} [[A3]]", f"{LISTED} [[A3]]\n   Es gilt ab Mai.")
    h["texts"].save("kosten", text, actor="jutta")
    h["texts"].save("kosten", text.replace("ab Mai", "ab Juni"), actor="jutta")
    now = h["texts"].version("kosten")["number"]
    assert "Juni" in str(changes(h, now - 1, now))


def test_g5_another_heading_of_the_list_is_the_only_change(t):
    t["texts"].save("kosten", NOTED, actor="jutta")
    t["texts"].save("kosten", NOTED.replace("## Quellen", "## Quellen und Links"), actor="jutta")
    now = t["texts"].version("kosten")["number"]
    assert len(changes(t, now - 1, now)) == 1


def test_g5_print_knows_every_digit_and_keeps_the_emphasis(h):
    h["texts"].save("kosten", body(h).replace("[Papier]", "[*Spiegel*]").replace("bald.", f"bald.[²]({OTHER})"), actor="jutta")
    page = h["c"].get(f"{HERE}?ansicht=druck")
    assert page.status_code == 200 and "<em>Spiegel</em>" in page.text


def test_g5_the_command_line_says_it_too():
    gone = {"op": "removed", "source": 2, "quotes": {"new": 0, "gone": 1}}
    assert cli._quotes_of_source(gone) == ["Quelle 2, Zitate weg: 1"] and cli._quotes_of_source({"op": "added"}) == []


# -- a new version that waits for a decision ---------------------------------------------------------------------------------

def offered(h) -> str:  # noqa: F811
    """A model wrote the text anew; the address of the page that shows it."""
    page = styled(h, "# Neu\n\n[[E1]]\n\nAnders gesagt.\n\n[[E2]]\n")
    assert page.status_code == 303, page.text
    return f"{HERE}/fassung/{h['texts'].proposals('kosten')[-1]['id']}"


def test_the_notes_of_a_new_version_lead_to_their_quotes_before_it_is_adopted(h):
    place = offered(h)
    number, page = place.rpartition("/")[2], h["c"].get(place).text
    way = f"{HERE}/zitat/1?fussnote=seite&amp;fassung={number}"
    assert page.count(f'href="{way}"') == 2 and "2 Zitate" in shown(page) and "[[A" not in page      # the note and its source
    assert f'<sup><a href="{LAW}#page=3"' in page                          # no quote hangs on the third: its source, as before
    opened = h["c"].get(html.unescape(way)).text
    assert f"<mark>{FIRST}</mark>" in opened and opened.count("<mark>") == 2
    assert f'href="{place}"' in opened and 'name="heraus"' not in opened


def test_the_notes_of_a_new_version_show_its_own_quotes_when_the_article_changed_since(h):
    place = offered(h)
    gone = hanging(h)[2][0]
    assert pressed(h, f"2:{gone}").status_code == 303 and 2 not in hanging(h)
    asked = f"{HERE}/zitat/2?fussnote=seite"
    assert THIRD not in h["c"].get(asked).text
    number = place.rpartition("/")[2]
    assert THIRD in h["c"].get(f"{asked}&fassung={number}").text
    # the window of the editor takes quotes out of the article: never offered for a proposal
    assert 'name="heraus"' not in h["c"].get(f"{HERE}/zitat/1?fussnote=fenster&fassung={number}").text


def test_a_quote_hidden_since_is_not_shown_behind_a_note_of_a_new_version(h):
    place = offered(h)
    bar(h)
    for page in (place, f"{HERE}/zitat/2?fussnote=seite&fassung={place.rpartition('/')[2]}"):
        assert THIRD not in h["c"].get(page).text
    # the whole proposal is hidden with it: refused, and never answered with the note of the article instead
    for note in (1, 2):
        answered = h["c"].get(f"{HERE}/zitat/{note}?fussnote=seite&fassung={place.rpartition('/')[2]}")
        assert answered.status_code == 400 and FIRST not in answered.text and LAW not in answered.text


def test_a_note_of_a_new_version_is_asked_for_at_its_own_article_only(h):
    number = offered(h).rpartition("/")[2]
    h["texts"].create("zweiter", title="Zweiter", actor="jutta", flow="feuilleton", body=body(h), tools="Claude")
    asked = "/fliesstext/zweiter/zitat/1?fussnote=seite"
    assert h["c"].get(asked).status_code == 200
    answered = h["c"].get(f"{asked}&fassung={number}")
    assert answered.status_code == 400 and FIRST not in answered.text


def test_a_note_of_a_new_version_names_the_source_as_the_new_version_does(h):
    number = offered(h).rpartition("/")[2]
    h["texts"].save("kosten", body(h).replace("[Gesetz, PDF-Seite 2]", "[Anders genannt]"), actor="jutta")
    asked = f"{HERE}/zitat/1?fussnote=seite"
    assert "Anders genannt" in h["c"].get(asked).text
    opened = h["c"].get(f"{asked}&fassung={number}").text
    assert "Gesetz, PDF-Seite 2" in opened and "Anders genannt" not in opened


@pytest.mark.parametrize("number", ["999", "x", "", "-1"])
def test_a_note_of_a_new_version_there_is_not_is_refused(h, number):
    offered(h)
    answered = h["c"].get(f"{HERE}/zitat/1?fussnote=seite&fassung={number}")
    assert answered.status_code == 400 and FIRST not in answered.text

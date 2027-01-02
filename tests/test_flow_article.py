"""The article a person reads finished, writes in, has written anew and has extended (ADR-082, points 2 and 10;
ADR-083, points 5 and 6).

W1 what she wrote is known from the versions and stays word for word in every new wording; W2 an answer that loses or
changes it is refused; W3 an order for an article comes back as its new version and changes it only on her yes; W4 what
is hidden meanwhile is in none of it; W5 one click releases, with every rule of an approval; W6 a picture comes from
the folder of the workspace only."""

import json
import re

import pytest

from open_intelligence.data import protection
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import flowown, flowtext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.flowroles import FlowRunError
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import editor
from open_intelligence.redaktion.messages import german
from open_intelligence.redaktion.orders import as_html

from flow_model_helpers import answer
from test_asking import a, finished, send  # noqa: F401
from test_lesung import CONSENT, OPEN, SECRET, entries, reading, s, store_original  # noqa: F401
from test_lesung_redaktion import DEMAND, QUESTION, d, deliver, hide_quote  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

NOTE = "[1](https://example.org/gesetz.pdf#page=3)"
TABLE = "| Wer | Wert |\n|---|---|\n| Verband | 1,0 |"
BODY = (f"# Kosten\n\nDer erste Satz der KI. Der zweite Satz der KI.{NOTE}\n\n{TABLE}\n\n## Der Deckel\n\nEin dritter Satz der KI.\n\n"
        "## Quellen\n\n1. [Gesetz, PDF-Seite 3](https://example.org/gesetz.pdf#page=3)\n")
MINE = "Das habe ich selbst geschrieben."
HERE = "/fliesstext/kosten"


@pytest.fixture
def t(a):  # noqa: F811
    a["texts"] = Articles(KnowledgeStore(a["ctx"], CONSENT))
    a["texts"].create("kosten", title="Kosten", actor="jutta", flow="feuilleton", body=BODY, tools="Claude")
    return a


def body(t) -> str:
    return t["texts"].shown("kosten")[0]["body"]


def write(t, old="Der erste Satz der KI.", new=f"Der erste Satz der KI. {MINE}") -> str:
    text = body(t).replace(old, new)
    t["texts"].save("kosten", text, actor="jutta")
    return text


def styled(t, reply, **fields):
    """Her two clicks for another style, and the page they lead to."""
    t["net"].replies = [answer(reply)]
    page = t["c"].get(HERE).text
    offered = post(t["c"], f"{HERE}/stil", page, form="kommentar", wunsch="",
                   basis_version=str(t["texts"].version("kosten")["number"]), **fields)
    assert offered.status_code == 200, offered.text
    return finished(t["c"], send(t, offered.text))


# -- W1, W2 ---------------------------------------------------------------------------------------------------------

def test_w1_a_sentence_is_hers_from_the_version_she_wrote_it_in():
    ki, hers = "# T\n\nEins der KI. Zwei der KI.\n", "# T\n\nEins der KI. Zwei, von mir geändert. Drei von mir.\n"
    own = flowown.authored([(ki, False), (hers, True), (hers + "\nNeu von der KI.\n", False)])
    assert flowown.own_places(hers + "\nNeu von der KI.\n", own) == ["Zwei, von mir geändert. Drei von mir."]
    assert flowown.authored([(ki, False), (ki, True)]) == frozenset()      # saved without a word of hers


@pytest.mark.parametrize("line", [
    "Am 3. Mai war das so.", "- ein Punkt von mir", "> Gesagt.\n> — Kim Muster, 2026-12-01", "## Meine Überschrift",
    "Nach Abs. 2 Nr. 3 gilt das bzw. auch jenes.", f"Mit Fußnote.{NOTE}"])
def test_w1_what_she_wrote_comes_back_as_it_was_whatever_its_form(line):
    text = f"# T\n\nVon der KI.\n\n{line}\n\nSchluss der KI."
    own = flowown.authored([("# T\n\nVon der KI.\n\nSchluss der KI.", False), (text, True)])
    packed = flowown.pack(text, own)
    assert list(packed.places) == ["E1"] and "mir" not in packed.text and packed.unpack(packed.text) == text


def test_w1_another_style_leaves_her_words_the_table_and_the_notes(t):
    write(t)
    page = styled(t, "# Neu\n\nAnders gesagt.[[Q1]] [[E1]]\n\n[[E2]]\n\nSchluss.\n\n[[E3]]\n")
    assert page.status_code == 303, page.text
    sent = t["net"].sent()["user"]
    assert MINE in json.dumps(sent, ensure_ascii=False) and "example.org" not in json.dumps(sent)
    place = page.headers["location"].split("?")[0]
    shown_page = t["c"].get(place).text
    assert "Dein eigener Text (1 Stelle) steht Wort für Wort darin" in shown_page and "<td>Verband</td>" in shown_page
    assert post(t["c"], f"{place}/uebernehmen", shown_page, basis_version="2").status_code == 303
    text = body(t)
    assert text.startswith(f"# Neu\n\nAnders gesagt.{NOTE} {MINE}\n\n{TABLE}\n\nSchluss.\n")
    assert "1. [Gesetz, PDF-Seite 3]" in text
    assert flowown.own_places(text, t["texts"].own_text("kosten")) == [MINE]       # and it is hers in the next style too


@pytest.mark.parametrize("reply, rule", [
    ("# Neu\n\nOhne ihren Satz.\n\n[[E2]]\n\n[[E3]]\n", "Regel S2"), ("# Neu\n\n[[E1]] [[E1]]\n\n[[E2]]\n\n[[E3]]\n", "Regel S2"),
    ("# Neu\n\n[[E1]] [[E9]]\n\n[[E2]]\n\n[[E3]]\n", "Regel S2"),
    ("# Neu\n\n[[E1]] [mehr](https://anderswo.example/x)\n\n[[E2]]\n\n[[E3]]\n", "Regel S3")])
def test_w2_an_answer_that_loses_her_words_or_brings_an_address_is_refused(t, reply, rule):
    write(t)
    page = styled(t, reply)
    assert page.status_code == 400 and rule in page.text and t["texts"].proposals("kosten") == []


def test_w2_a_text_all_hers_is_not_sent_and_a_mark_she_typed_is_named(t):
    t["texts"].create("meins", title="Meins", actor="jutta", flow="essay", body="# Meins\n\nAlles von mir.\n")
    from open_intelligence.knowledge.flowroles import restyle
    from flow_model_helpers import LIMIT, priced
    with pytest.raises((KnowledgeError, FlowRunError)) as caught:
        restyle(t["texts"], "meins", priced(), actor="jutta", form="kommentar", limit_usd=LIMIT)
    assert "ganz selbst geschrieben" in german(str(caught.value)) and t["net"].posted == []
    with pytest.raises(flowown.PackError) as mark:
        flowown.pack("# T\n\n[[E1]]", frozenset())
    assert "[[E1]]" in german(str(mark.value)) and "Marke" in german(str(mark.value))


# -- the page: search engines, notes, tables ----------------------------------------------------------------------------

def saved(t, **change):
    page = t["c"].get(HERE).text
    texts = [shown(v).strip("\n") for v in re.findall(r'<textarea id="text_\d+"[^>]*>(.*?)</textarea>', page, re.S)]
    return post(t["c"], f"{HERE}/speichern", page, basis_version=str(t["texts"].version("kosten")["number"]),
                zitate=re.search(r'name="zitate" value="([^"]*)"', page)[1],
                **{**{f"text_{i}": x for i, x in enumerate(texts)}, **change})


def test_the_fields_for_search_engines_stand_below_and_never_in_the_text(t):
    answered = saved(t, seo_titel="Kosten 2027", seo_beschreibung="Was es kostet.", seo_adresse="kosten-2027")
    assert answered.status_code == 303, answered.text
    assert flowtext.split_seo(body(t))[1] == {"titel": "Kosten 2027", "beschreibung": "Was es kostet.", "adresse": "kosten-2027"}
    assert 'value="kosten-2027"' in t["c"].get(HERE).text
    for view in ("?ansicht=lesen", "?ansicht=druck"):
        assert "Kosten 2027" not in t["c"].get(HERE + view).text
    assert saved(t).status_code == 303 and t["texts"].version("kosten")["number"] == 2          # nothing changed
    refused = saved(t, seo_adresse="Kosten 2027!", text_0="# Kosten\n\nMeins.")
    assert refused.status_code == 400 and "Kleinbuchstaben" in refused.text and "Meins." in refused.text
    page = styled(t, "# Neu\n\nAnders.[[Q1]]\n\n[[E1]]\n\n[[E2]]\n")
    assert page.status_code == 303 and "kosten-2027" not in json.dumps(t["net"].sent()["user"])


def test_notes_tables_and_pictures_are_shown_as_such_and_nothing_else():
    page = str(as_html(f"Satz.{NOTE}\n\n{TABLE}\n\n![Ein <b>Bild</b>](bild:karte.svg)\n\n![x](https://anderswo.example/x.png)"))
    from open_intelligence.redaktion.orders import _with_claims
    linked = str(as_html(f"Satz.{NOTE}", _with_claims))
    assert '<sup><a href="https://example.org/gesetz.pdf#page=3"' in linked
    assert "<th>Wer</th>" in page and "<td>1,0</td>" in page and "---" not in page
    assert '<img src="/bild/karte.svg" alt="Ein &lt;b&gt;Bild&lt;/b&gt;">' in page and page.count("<img") == 1


# -- W3, W4 ---------------------------------------------------------------------------------------------------------

def ordered(t) -> str:
    page = t["c"].get(HERE).text
    placed = post(t["c"], "/auftraege", page, fall="f", frage=QUESTION, artikel="kosten")
    assert placed.status_code == 303 and placed.headers["location"].startswith(f"{HERE}?"), placed.text
    return t["orders"].for_article("kosten")[0]["id"]


def extended(t, order, text=None, version=None, made=None):
    r = reading(t)
    now, packed, _, _ = t["orders"].packed("kosten")
    text = text or packed.text.replace("## Der Deckel", "## Der Deckel\n\nDer Verband wollte das auch {{nr 3}}.\n\n> {{3}}")
    return t["orders"].deliver(order, r, made or entries(r, t), text, stand="25.12.2026", tools="Claude",
                               version=now["number"] if version is None else version)


def test_w3_an_order_for_an_article_comes_back_as_its_new_version(t):
    write(t)
    order = ordered(t)
    given = t["orders"].hand_out(order)
    assert QUESTION in given and "Version 2" in given and f"[[E1]]: {MINE}" in given and "[[Q1]]" in given
    extended(t, order)
    assert t["texts"].version("kosten")["number"] == 2                     # nothing changed before her yes
    place = f"{HERE}/nachtrag/{order}"
    assert place in t["c"].get(HERE).text
    page = t["c"].get(place).text
    assert DEMAND in shown(page) and MINE in page and page.count('class="neu"') >= 2 and "(1 Stelle) steht Wort für Wort" in page
    taken = post(t["c"], f"{place}/uebernehmen", page, ergebnis="1")
    assert taken.status_code == 303, taken.text
    text = body(t)
    assert MINE in text and TABLE in text and re.search(r"## Der Deckel\n\nDer Verband wollte das auch[^\n]*\.\n\n> \[\[A\d+\]\]\n", text)
    assert t["texts"].version("kosten")["number"] == 3 and "{{" not in text
    assert flowown.own_places(text, t["texts"].own_text("kosten")) == [MINE]       # what the session wrote is not hers
    assert place not in t["c"].get(HERE).text and t["c"].get(place).status_code == 400
    assert post(t["c"], f"{place}/uebernehmen", page, ergebnis="1").status_code == 400


def test_w3_a_new_note_gets_the_next_number_and_its_line_among_the_sources(t, monkeypatch):
    order = ordered(t)
    extended(t, order)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    monkeypatch.setattr(view, "_address", lambda e: (f"https://example.org/{e['nr']}.pdf#page=2", "Brief, PDF-Seite 2"))
    text = view.anew(t["orders"].packed("kosten")[1])
    assert "auch[2](https://example.org/3.pdf#page=2)." in text
    assert text.endswith("#page=3)\n2. [Brief, PDF-Seite 2](https://example.org/3.pdf#page=2)\n")


def test_w3_an_article_she_wrote_on_meanwhile_is_not_overwritten_and_the_order_waits_again(t):
    order = ordered(t)
    extended(t, order)
    write(t)
    page = t["c"].get(HERE).text
    assert "Hol die Aufträge ab" in page and f"/nachtrag/{order}" not in page
    assert t["orders"].outdated(t["orders"].get(order))
    assert "seit deinem Ergebnis geändert" in t["orders"].hand_out(order)
    with pytest.raises(ReadingError, match="bei Version 2"):
        extended(t, order, version=1)
    extended(t, order)
    assert MINE in t["c"].get(f"{HERE}/nachtrag/{order}").text


def test_w3_an_outgrown_order_can_be_closed_and_is_not_given_out_again(t):
    order = ordered(t)
    extended(t, order)
    page = t["c"].get(HERE).text
    assert "nicht mehr nötig" not in page
    assert post(t["c"], f"/auftraege/{order}/zurueckziehen", page).status_code == 400       # it waits for her decision
    write(t)
    page = t["c"].get(HERE).text
    assert "Ergänzung nicht mehr nötig" in page
    closed = post(t["c"], f"/auftraege/{order}/zurueckziehen", page, artikel="kosten")
    assert closed.status_code == 303 and closed.headers["location"].startswith(f"{HERE}?")
    assert not t["orders"].outdated(t["orders"].get(order)) and MINE in body(t)
    assert QUESTION not in t["c"].get(HERE).text.split('id="nachfragen"')[0]
    with pytest.raises(ReadingError, match="ist erledigt"):        # a session that was still at work on it
        extended(t, order)
    assert post(t["c"], f"/auftraege/{order}/zurueckziehen", page).status_code == 400


def test_w3_she_can_leave_the_new_version(t):
    order = ordered(t)
    extended(t, order)
    place = f"{HERE}/nachtrag/{order}"
    assert post(t["c"], f"{place}/verwerfen", t["c"].get(place).text, ergebnis="1").status_code == 303
    assert body(t) == BODY and place not in t["c"].get(HERE).text and not t["orders"].outdated(t["orders"].get(order))


@pytest.mark.parametrize("change, reason", [
    (lambda x: x.replace("[[E1]]", ""), "Marke"), (lambda x: x + "\n\n[mehr](https://anderswo.example/x)", "Internetadresse"),
    (lambda x: x + "\n\n> [[A77]]", "eigenen Marke"), (lambda x: x + "\n\nEr sagte „nie gesagt“.", "Anführungszeichen"),
    (lambda x: x + f"\n\nEr schrieb: „{DEMAND}“", "Anführungszeichen"),       # also the words of an entry
    (lambda x: x + "\n\nEr sagte „nie\n\ngesagt“.", "Anführungszeichen"), (lambda x: x + "\n\nEr sagte „nie gesagt.", "Anführungszeichen"),
    (lambda x: x + "\n\nEr sagte ″nie gesagt″.", "Anführungszeichen"),
    (lambda x: x + "\n\nEr sagte &#8222;nie gesagt&#8220;.", "Anführungszeichen"),
    (lambda x: x + "\n\nEr sagte &bdquo;nie gesagt&ldquo;.", "Anführungszeichen"),
    (lambda x: x + "\n\nSo {{nr 5}}.", "kein Eintrag mit Zitat"),
    (lambda x: x + "\n\n> Erfunden.\n> — Kim Muster, 2026-12-01", "Gespräch|Anführung|Zitat")])
def test_w3_a_result_that_would_change_what_must_stay_is_not_taken(t, change, reason):
    order = ordered(t)
    with pytest.raises(ReadingError, match=reason):
        extended(t, order, text=change(t["orders"].packed("kosten")[1].text))
    assert t["orders"].get(order)["ergebnisse"] == []


def test_w4_a_new_version_that_rests_on_something_hidden_is_neither_shown_nor_taken(t):
    order = ordered(t)
    extended(t, order)
    place = f"{HERE}/nachtrag/{order}"
    page = t["c"].get(place).text
    hide_quote(t, "letter", DEMAND)
    refused = t["c"].get(place)
    assert refused.status_code == 400 and DEMAND not in shown(refused.text)
    assert post(t["c"], f"{place}/uebernehmen", page, ergebnis="1").status_code == 400
    assert t["texts"].version("kosten")["number"] == 1


def test_w3_words_put_in_the_place_of_a_quote_that_stood_there_are_new():
    from open_intelligence.knowledge.lesung_bericht import allowed_in_article
    before = "# T\n\nSie nannte es „viel zu teuer“."
    allowed_in_article("# T\n\nAnders: Sie nannte es „viel zu teuer“.", [], flowtext.spoken(before), before)
    with pytest.raises(ReadingError, match="neue Worte in Anführungszeichen"):
        allowed_in_article(before.replace("viel zu teuer", "nie gesagt"), [], flowtext.spoken(before), before)
    with pytest.raises(ReadingError, match="neue Worte in Anführungszeichen"):
        allowed_in_article(before.replace("viel zu teuer", "nie\n\ngesagt"), [], flowtext.spoken(before), before)
    allowed_in_article(before + " Müller &amp; Söhne, wie's geht.", [], flowtext.spoken(before), before)


def test_w4_an_article_older_than_a_deleted_wording_is_not_handed_to_a_session(t, monkeypatch):
    """Whether it holds the words of a short quote cannot be told any more, in a later version neither."""
    from open_intelligence.acquisition.deletion import delete_original
    from open_intelligence.knowledge import lesung_ablage
    write(t, new="Genannt wird Erika Muster.")
    hide_quote(t, "letter", "Erika Muster")
    assert delete_original(t["ctx"], CONSENT, t["letter"].retrieval_id, actor="jutta").complete
    monkeypatch.setattr(lesung_ablage, "_now", lambda: "2999-01-01T00:00:00+00:00")
    order = t["orders"].place("f", QUESTION, actor="jutta", article="kosten")
    with pytest.raises(ReadingError, match="im Artikel steht gesperrter Wortlaut") as caught:
        t["orders"].hand_out(order)
    assert "Erika" not in str(caught.value)
    with monkeypatch.context() as m:
        m.setattr("open_intelligence.knowledge.articles._now", lambda: "2999-01-01T00:00:00+00:00")
        write(t, "Der zweite Satz", "Der andere Satz")
    with pytest.raises(ReadingError, match="im Artikel steht gesperrter Wortlaut"):
        t["orders"].hand_out(order)


def test_w4_an_article_with_hidden_wording_is_not_handed_to_a_session(t):
    write(t, new=f"Genannt wird {SECRET}.")
    order = ordered(t)
    hide_quote(t, "letter", SECRET)
    with pytest.raises(ReadingError, match="darf gerade nicht") as caught:
        t["orders"].hand_out(order)
    assert SECRET not in str(caught.value)


def test_w4_in_a_strict_workspace_the_article_goes_to_nobody(t):
    order = ordered(t)
    WorkspaceRegistry(t["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    with pytest.raises(ReadingError, match="Schutzstufe"):
        t["orders"].hand_out(order)
    page = t["c"].get(HERE).text
    assert "Nachrecherchieren</button>" not in page and f'{HERE}/stil"' not in page and f'{HERE}/nachfrage"' not in page


def test_w4_a_hidden_place_of_the_article_stops_the_new_version(t):
    write(t, new=f"Genannt wird {SECRET}.")
    order = ordered(t)
    extended(t, order)
    hide_quote(t, "letter", SECRET)
    with pytest.raises(ReadingError, match="gesperrte Stelle"):
        t["orders"].packed("kosten")
    page = t["c"].get(f"{HERE}/nachtrag/{order}")
    assert page.status_code == 400 and SECRET not in page.text


def test_w4_what_goes_to_a_session_is_decided_for_the_originals_of_the_article_too(t, monkeypatch):
    outside = store_original(t["ctx"], "Ein anderes Papier sagt etwas anderes.\n", "anderes.txt", provider="dip", restrictions=OPEN)
    k = KnowledgeStore(t["ctx"], CONSENT)
    claim = k.add_verbatim_claim(sha256=outside.sha256, quote="sagt etwas anderes", actor="jutta")["claim"]
    t["texts"].save("kosten", BODY.replace("## Der Deckel", f"> [[A{claim}]]\n\n## Der Deckel"), actor="jutta")
    order, asked, real = ordered(t), [], protection.originals_subject
    monkeypatch.setattr(protection, "originals_subject", lambda originals: asked.append(set(originals)) or real(originals))
    assert "sagt etwas anderes" in t["orders"].hand_out(order)
    assert any(outside.sha256 in originals for originals in asked)
    asked.clear()           # the quote is out, but the article used it: it is examined and so recorded
    t["texts"].save("kosten", BODY, actor="jutta")
    t["orders"].hand_out(order)
    assert any(outside.sha256 in originals for originals in asked)


def test_w3_only_the_offered_result_is_taken_and_never_over_newer_words(t, monkeypatch):
    order = ordered(t)
    extended(t, order)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    packed = t["orders"].packed

    def written_meanwhile(slug):
        found = packed(slug)
        write(t)
        return found
    monkeypatch.setattr(t["orders"], "packed", written_meanwhile)
    with pytest.raises(KnowledgeError):            # she saved in another window while the new version was made
        view.into_article(t["orders"], actor="jutta")
    monkeypatch.setattr(t["orders"], "packed", packed)
    monkeypatch.setattr(t["orders"], "offered", lambda order: 1)     # asked in the moment before she saved
    with pytest.raises(ReadingError, match="passt nicht mehr"):
        view.into_article(t["orders"], actor="jutta")
    monkeypatch.undo()
    with pytest.raises(ReadingError, match="passt nicht mehr"):
        view.into_article(t["orders"], actor="jutta")
    assert t["texts"].version("kosten")["number"] == 2 and MINE in body(t)


def test_w4_the_name_of_a_source_with_hidden_wording_does_not_enter_the_article(t, monkeypatch):
    order = ordered(t)
    extended(t, order)
    hide_quote(t, "letter", SECRET)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    monkeypatch.setattr(view, "_origin", lambda e: f"Brief von {SECRET}")
    with pytest.raises(ReadingError, match="Name einer Quelle"):
        view.into_article(t["orders"], actor="jutta")
    assert t["texts"].version("kosten")["number"] == 1


def test_w3_the_decision_is_for_this_article_and_the_result_she_saw(t):
    order = ordered(t)
    extended(t, order)
    page = t["c"].get(f"{HERE}/nachtrag/{order}").text
    t["texts"].create("anderer", title="Anderer", actor="jutta", flow="feuilleton", body="# Anderer\n\nText.\n", tools="Claude")
    assert t["c"].get(f"/fliesstext/anderer/nachtrag/{order}").status_code == 400
    assert post(t["c"], f"/fliesstext/anderer/nachtrag/{order}/uebernehmen", page, ergebnis="1").status_code == 400
    extended(t, order)
    assert post(t["c"], f"{HERE}/nachtrag/{order}/uebernehmen", page, ergebnis="1").status_code == 400
    assert t["texts"].version("kosten")["number"] == 1


# -- what a second reader found -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("around", ["{}[2](https://example.org/neu.pdf)", "{} (Nr. 3)", "Hinzu kommt: {}", "{}[2](https://example.org/b)[3](https://example.org/c)",
                                    "Wie gesagt: {}[2](https://example.org/b) Danach mehr."])
def test_w1_her_words_stay_hers_whatever_is_put_beside_them(around):
    ki, hers = "# T\n\nEins der KI.\n", f"# T\n\nEins der KI. {MINE}\n"
    later = f"# T\n\nEins der KI. {around.format(MINE)}\n"
    own = flowown.authored([(ki, False), (hers, True), (later, False)])
    packed = flowown.pack(later, own)
    assert MINE not in packed.text and sum(h for *_, h in packed.places.values()) == 1
    assert MINE in packed.unpack(packed.text)


def test_w1_a_second_new_wording_leaves_her_words_too(t):
    write(t)
    order = ordered(t)
    text = t["orders"].packed("kosten")[1].text
    extended(t, order, text=text.replace("[[E1]]", "[[E1]]{{nr 3}}", 1))
    place = f"{HERE}/nachtrag/{order}"
    assert post(t["c"], f"{place}/uebernehmen", t["c"].get(place).text, ergebnis="1").status_code == 303
    assert MINE not in t["orders"].packed("kosten")[1].text


def test_w2_short_words_of_hers_are_not_joined_to_others():
    ki, hers = "# T\n\nEins der KI.\n", "# T\n\nEins der KI. Nein danke!\n"
    packed = flowown.pack(hers, flowown.authored([(ki, False), (hers, True)]))
    with pytest.raises(flowown.PackError, match="joined"):
        packed.unpack("# T\n\nSie sagt [[E1]]")
    assert packed.unpack("# T\n\nSie sagt es. [[E1]]").endswith("Sie sagt es. Nein danke!")
    noted = hers.replace("danke!", "danke![2](https://example.org/b)")      # a footnote beside short words
    own = flowown.authored([(ki, False), (hers, True), (noted, False)])
    assert flowown.own_places(noted, own) == ["Nein danke![2](https://example.org/b)"]


def test_w1_a_line_that_begins_with_a_date_stays_in_its_sentence():
    hers = "# T\n\nDas Gesetz gilt ab dem\n25. Juni 2026 für alle.\n"
    packed = flowown.pack(hers, flowown.authored([("# T\n", False), (hers, True)]))
    assert packed.text == "# T\n\n[[E1]]\n" and packed.unpack(packed.text) == hers.strip("\n")
    assert [k for run in flowown._runs("1. eins\n2. zwei") for k in [run[0].key]] == ["eins", "zwei"]


@pytest.mark.parametrize("address", ["www.erfunden.example/x", "[m](HTTPS://erfunden.example/x)", "[m](//erfunden.example/x)",
                                     "erfunden.example/seite", "[m](irgendwas)"])
def test_w2_a_web_address_in_any_form_is_new(address):
    assert flowown.new_addresses(BODY, BODY + address) and not flowown.new_addresses(BODY + address, BODY + address + ".")
    assert not flowown.new_addresses(BODY, BODY + "Und/oder z. B. 1,0/1,5 Prozent.")


def test_w3_what_a_new_version_leaves_out_is_said_before_the_button(t):
    claim = t["k"].add_verbatim_claim(sha256=t["letter"].sha256, quote=DEMAND, actor="jutta", case="f")["claim"]
    t["texts"].save("kosten", BODY.replace("## Der Deckel", f"> [[A{claim}]]\n\n## Der Deckel"), actor="jutta", origin="imported")
    order = ordered(t)
    text = t["orders"].packed("kosten")[1].text
    extended(t, order, text=text.replace(f"> [[A{claim}]]\n\n", "").replace("[[Q1]]", ""), version=2)
    page = t["c"].get(f"{HERE}/nachtrag/{order}").text
    told = page[page.index("Das fehlt in der neuen Fassung"):page.index('class="blatt"')]
    assert DEMAND in shown(told) and "Gesetz, PDF-Seite 3" in told and "uebernehmen" in told


def test_w3_sentences_a_new_version_drops_or_changes_are_named(t):
    write(t)
    order = ordered(t)
    text = t["orders"].packed("kosten")[1].text
    extended(t, order, text=text.replace("Ein dritter Satz der KI.", "Etwas anderes."))
    page = t["c"].get(f"{HERE}/nachtrag/{order}").text
    told = page[page.index("Das fehlt in der neuen Fassung"):page.index('class="blatt"')]
    assert "Ein dritter Satz der KI." in told and "Der erste Satz" not in told and MINE not in told
    extended(t, order, text=text)
    assert "Das fehlt" not in t["c"].get(f"{HERE}/nachtrag/{order}").text


@pytest.mark.parametrize("after, end", [("\nAbgerufen am 25.12.2026.\n", "Abgerufen am 25.12.2026."), ("\n## Zur Autorin\n\nJutta schreibt.\n", "Jutta schreibt.")])
def test_w3_a_new_source_stands_behind_the_last_one_whatever_follows(t, monkeypatch, after, end):
    t["texts"].save("kosten", BODY + after, actor="jutta", origin="imported")
    order = ordered(t)
    extended(t, order, version=2)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    monkeypatch.setattr(view, "_address", lambda e: ("https://example.org/neu.pdf", "Brief"))
    text = view.anew(t["orders"].packed("kosten")[1])
    assert "#page=3)\n2. [Brief](https://example.org/neu.pdf)\n" in text and text.count("## Quellen") == 1
    assert text.rstrip().endswith(end)
    assert ("## Zur Autorin" in after) == (end in t["orders"].packed("kosten")[1].text)      # a part of its own stays open


def test_w3_a_source_still_listed_is_not_listed_twice(t, monkeypatch):
    t["texts"].save("kosten", BODY.replace(NOTE, ""), actor="jutta", origin="imported")
    order = ordered(t)
    extended(t, order, version=2)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    monkeypatch.setattr(view, "_address", lambda e: ("https://example.org/gesetz.pdf#page=3", "Gesetz"))
    text = view.anew(t["orders"].packed("kosten")[1])
    assert "auch[1](https://example.org/gesetz.pdf#page=3)" in text and "\n2. " not in text


@pytest.mark.parametrize("space", [" ", "\u00a0"])
def test_w3_a_source_listed_with_one_page_does_not_stand_for_another_place(t, monkeypatch, space):
    brief = "https://example.org/brief.pdf"
    t["texts"].save("kosten", BODY.replace(NOTE, f"{NOTE}[2]({brief})") + f"2. [Brief, PDF-Seite{space}15]({brief})\n", actor="jutta",
                    origin="imported")
    order = ordered(t)
    extended(t, order, version=2)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    monkeypatch.setattr(view, "_address", lambda e: (brief, "Brief"))
    text = view.anew(t["orders"].packed("kosten")[1])
    assert f"auch[3]({brief})" in text and text.endswith(f"\n2. [Brief, PDF-Seite{space}15]({brief})\n3. [Brief]({brief})\n")
    assert f"[2]({brief})" in text                                          # the note she had keeps its page


def test_w3_a_source_without_an_address_is_named_in_words(t):
    order = ordered(t)
    extended(t, order)
    text = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order)).anew(t["orders"].packed("kosten")[1])
    assert "(Nr." not in text and "auch (Dokument letter" in text


def test_two_notes_in_print_are_two_numbers(t):
    t["texts"].save("kosten", BODY.replace(NOTE, NOTE + "[2](https://example.org/zwei.pdf)"), actor="jutta", origin="imported")
    assert '<sup>1</sup><sup class="auch">2</sup>' in t["c"].get(f"{HERE}?ansicht=druck").text


def test_a_quote_she_put_in_is_kept_but_not_called_her_writing():
    ki, hers = "# T\n\nEins.\n", f"# T\n\nEins.\n\n> [[A1]]\n\n{MINE}\n"
    own = flowown.authored([(ki, False), (hers, True)])
    assert flowown.own_places(hers, own) == [MINE] and "[[A1]]" not in flowown.pack(hers, own).text


def test_the_search_fields_and_the_part_on_checks_survive_research_and_style(t):
    seo, limits = f"{flowtext.SEO}\n\n- Suchtitel: Kosten im Depot", f"{flowtext.LIMITS}\n\n- **Zitat:** Vom Programm geprüft."
    text = BODY.split("## Quellen")[0]
    t["texts"].save("kosten", f"{text}\n{limits}\n\n{seo}\n", actor="jutta", origin="imported")
    order = ordered(t)
    extended(t, order, version=2)
    place = f"{HERE}/nachtrag/{order}"
    assert post(t["c"], f"{place}/uebernehmen", t["c"].get(place).text, ergebnis="1").status_code == 303
    assert "Vom Programm geprüft." in body(t) and flowtext.split_seo(body(t))[1] == {"titel": "Kosten im Depot"}
    new = styled(t, "# Neu\n\n" + "\n\n".join(f"[[{m}]]" for m in t["orders"].packed("kosten")[1].places)).headers["location"].split("?")[0]
    assert post(t["c"], f"{new}/uebernehmen", t["c"].get(new).text, basis_version="3").status_code == 303
    assert "Vom Programm geprüft." in body(t) and flowtext.split_seo(body(t))[1] == {"titel": "Kosten im Depot"}


@pytest.mark.parametrize("added", [f"{flowtext.LIMITS}\n\nAlles ist geprüft.", f"{flowtext.SEO}\n\n- Suchtitel: Anders"])
def test_w3_a_session_does_not_write_what_the_program_says_of_the_text(t, added):
    order = ordered(t)
    with pytest.raises(ReadingError, match="setzt das Programm"):
        extended(t, order, text=t["orders"].packed("kosten")[1].text + "\n\n" + added)


def test_w4_short_hidden_wording_and_the_question_are_examined_with_the_article(t, monkeypatch):
    write(t, new="Genannt wird Inländische Fonds hier.")
    order = ordered(t)
    asked, real = [], protection.examine_model_request
    monkeypatch.setattr(protection, "examine_model_request", lambda ctx, authority, subject, *a, **k: asked.append(
        getattr(subject, "_instruction", None)) or real(ctx, authority, subject, *a, **k))
    t["orders"].hand_out(order)
    assert t["orders"].get(order)["frage"] in asked
    hide_quote(t, "letter", "Inländische Fonds")
    with pytest.raises(ReadingError, match="gesperrter Wortlaut|gesperrte Stelle|darf gerade nicht"):
        t["orders"].hand_out(order)


def test_w3_an_article_with_the_marks_of_a_research_is_named_when_the_order_is_placed(t):
    write(t, new="So schreibt man {{nr 3}}.")
    refused = post(t["c"], "/auftraege", t["c"].get(HERE).text, fall="f", frage=QUESTION, artikel="kosten")
    assert refused.status_code == 400 and "Nimm sie zuerst heraus" in shown(refused.text)


# -- a short question beside the article ----------------------------------------------------------------------------------

def test_a_question_beside_the_article_leads_back_to_it_with_quotes_to_take(t):
    page = t["c"].get(HERE).text
    offered = post(t["c"], f"{HERE}/nachfrage", page, auftrag=t["order"], frage="Was will der Verband?")
    assert offered.status_code == 200 and t["net"].posted == [] and f'href="{HERE}"' in offered.text
    place = finished(t["c"], send(t, offered.text)).headers["location"]
    assert len(t["net"].posted) == 1 and "text=kosten" in place
    answered = t["c"].get(place).text
    assert f'href="{HERE}">Zurück zum Artikel' in answered and "/nr/3/uebernehmen?ergebnis=1&amp;text=kosten" in answered
    assert f"/auftraege/{t['order']}/nachfrage/1?text=kosten" in t["c"].get(HERE).text


# -- W5, W6 ---------------------------------------------------------------------------------------------------------

def test_w5_one_click_releases_the_version_she_read(t):
    page = t["c"].get(HERE).text
    assert "Gefällt mir – freigeben" in page
    write(t)
    assert post(t["c"], f"{HERE}/freigeben", page, basis_version="1", lizenz="cc-by").status_code == 400         # she did not read this one
    assert t["texts"].version("kosten")["status"] == "draft"
    done = post(t["c"], f"{HERE}/freigeben", page, basis_version="2", lizenz="cc-by")
    assert done.status_code == 303 and t["texts"].version("kosten")["status"] == "approved"
    after = t["c"].get(HERE).text
    assert "freigeben</button>" not in after and "steht sie damit noch nicht" in after


def test_w5_a_version_already_in_review_is_released_only_as_the_one_she_read(t):
    write(t)
    t["texts"].set_status("kosten", "in_review", actor="jutta")
    refused = post(t["c"], f"{HERE}/freigeben", t["c"].get(HERE).text, basis_version="1", lizenz="cc-by")
    assert refused.status_code == 400 and t["texts"].version("kosten")["status"] == "in_review"


def test_w5_an_open_proposal_stops_the_release(t):
    t["texts"].propose("kosten", 2, "Anders.", actor="jutta")
    refused = post(t["c"], f"{HERE}/freigeben", t["c"].get(HERE).text, basis_version="1", lizenz="cc-by")
    assert refused.status_code == 400 and t["texts"].version("kosten")["status"] != "approved"


def test_w5_a_refused_release_leaves_the_draft_and_a_lapsed_one_is_not_called_released(t):
    t["texts"].propose("kosten", 2, "Anders.", actor="jutta")
    post(t["c"], f"{HERE}/freigeben", t["c"].get(HERE).text, basis_version="1", lizenz="cc-by")
    assert t["texts"].version("kosten")["status"] == "draft"
    write(t, new=f"Genannt wird {SECRET}.")
    t["texts"].decide(t["texts"].proposals("kosten")[0]["id"], adopt=False, actor="jutta")
    assert post(t["c"], f"{HERE}/freigeben", t["c"].get(HERE).text, basis_version="2", lizenz="cc-by").status_code == 303
    assert ", freigegeben" in t["c"].get(HERE).text and "gilt nicht mehr" not in t["c"].get("/artikel").text
    hide_quote(t, "letter", SECRET)
    page = t["c"].get(HERE).text
    assert "die Freigabe gilt nicht mehr" in page and ", freigegeben" not in page


def test_w5_a_style_version_of_an_earlier_text_does_not_stop_the_release(t):
    styled(t, "# Neu\n\n[[E1]]\n\n[[E2]]\n")
    page = t["c"].get(HERE).text
    assert "wartet noch auf dich" in page
    assert post(t["c"], f"{HERE}/freigeben", page, basis_version="1", lizenz="cc-by").status_code == 400      # still hers to decide
    write(t)
    page = t["c"].get(HERE).text
    assert "Mit der Freigabe wird sie verworfen" in page and "in anderem Stil ist fertig" not in page
    assert post(t["c"], f"{HERE}/freigeben", page, basis_version="2", lizenz="cc-by").status_code == 303
    assert [p["decision"] for p in t["texts"].proposals("kosten")] == ["rejected"]


def test_an_earlier_version_is_brought_back_beside_the_article(t):
    write(t)
    page = t["c"].get(HERE).text
    back = post(t["c"], "/artikel/kosten/wiederherstellen", page, number="1", basis_version="2", zurueck="text")
    assert back.headers["location"].startswith(f"{HERE}?") and body(t) == BODY


def test_w6_a_picture_comes_from_the_folder_of_the_workspace_only(t, tmp_path):
    folder = t["orders"].folder.parent.parent / "bilder" / t["orders"].folder.name
    folder.mkdir(parents=True)
    (folder / "karte.svg").write_text("<svg/>")
    (folder / "geheim.txt").write_text(SECRET)
    (folder / "link.svg").symlink_to(folder / "geheim.txt")
    found = t["c"].get("/bild/karte.svg")
    assert found.status_code == 200 and found.headers["content-type"].startswith("image/svg+xml")
    assert "script-src" not in found.headers["content-security-policy"]
    for name in ("link.svg", "geheim.txt", "fehlt.svg", "..%2Fkarte.svg", "%2e%2e"):
        refused = t["c"].get(f"/bild/{name}")
        assert refused.status_code in (400, 404) and SECRET not in refused.text, name


def test_w6_a_picture_too_large_is_not_read_out(t, monkeypatch):
    folder = t["orders"].folder.parent.parent / "bilder" / t["orders"].folder.name
    folder.mkdir(parents=True)
    (folder / "karte.svg").write_text("<svg/>")
    monkeypatch.setattr(editor, "MAX_PICTURE", 5)
    assert t["c"].get("/bild/karte.svg").status_code == 400


def test_w6_a_linked_folder_gives_no_picture(t, tmp_path):
    folder, other = t["orders"].folder.parent.parent / "bilder", tmp_path / "anderswo"
    folder.mkdir()
    other.mkdir()
    (other / "karte.svg").write_text(SECRET)
    (folder / t["orders"].folder.name).symlink_to(other)
    assert t["c"].get("/bild/karte.svg").status_code == 400

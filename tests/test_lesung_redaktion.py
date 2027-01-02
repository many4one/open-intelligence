"""Research orders in the Redaktion (ADR-083, point 6): the tray, what is shown of a result, the text made from it.

The conditions: O1 an order goes to a session only as decided and recorded; O2 the tray holds no quote; O3 whatever
is hidden now is not shown, neither the words nor what the session said about them; O4 a changed file is refused;
O5 the quotes of the text are locked: no form can change one."""

import json
import os
import re
import time

import pytest

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.data import protection
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import lesung_ablage
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.store import TEXT_PREPARE, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from open_intelligence.redaktion.app import Config, create_app
from open_intelligence.redaktion.asking import Offers
from open_intelligence.redaktion.jobs import Jobs
from open_intelligence.redaktion.orders import _parts, as_html
from flow_model_helpers import LOCAL, Net
from test_export import store_original
from test_lesung import CONSENT, OPEN, RULES, SECRET, add, changed, cite, entries, reading, runs, s  # noqa: F401
from test_redaktion import TOKEN, client, csrf, post
from test_redaktion_library import shown

TEXT = ("# Kosten im Gesetz\n\n## Der Deckel\n\nDie Kosten sind **begrenzt** {{nr 1}} {{nr 2}}.\n\n> {{1}}\n\n"
        "Der Musterverband wollte das {{nr 3}}.\n\n> {{3}}\n\nMehr steht hier nicht.\n")
QUESTION = "Wer hat was zu den Kosten gefordert?"
DEMAND = "Wir fordern, dass die Kosten höchstens 1,0 Prozent betragen dürfen."


@pytest.fixture
def d(s, monkeypatch):
    """The store of ``test_lesung`` with a Redaktion at work in it."""
    monkeypatch.setattr(cli_common, "context",
                        lambda store, workspace: ScopeContext.workspace(s["root"], "fall", rules=RULES))
    s["orders"] = Orders(s["k"], lesung_ablage.beside(s["root"]))
    s["c"] = client(s["root"], app=create_app(Config(str(s["root"]), "fall", "jutta", TOKEN)))
    return s


def deliver(d, made=None, text=TEXT, order=None) -> str:
    order = order or d["orders"].place("f", QUESTION, actor="jutta")
    r = reading(d)
    d["orders"].deliver(order, r, made or entries(r, d), text, stand="25.12.2026", tools="Claude")
    return order


def view(d, order) -> View:
    return View(KnowledgeStore(d["ctx"], CONSENT), d["orders"].result(order))


def hide_quote(d, original, quote):
    claim = d["k"].add_verbatim_claim(sha256=d[original].sha256, quote=quote, actor="jutta", case="f")["claim"]
    d["k"].block("evidence", d["k"].evidence(claim)[0]["id"], reason="privacy", actor="jutta")


def pages(d, order) -> str:
    base = f"/auftraege/{order}"
    out = []
    for which in ("text", "zeit", "beteiligte", "ergebnis", "regeln", "luecken"):
        answer = d["c"].get(f"{base}?ansicht={which}")
        assert answer.status_code == 200, answer.text
        out.append(shown(answer.text))
    return " ".join("\n".join(out).split())


def files(d) -> str:
    return "\n".join(p.read_text() for p in d["orders"].folder.rglob("*.json"))


# -- the tray ----------------------------------------------------------------------------------------------------

def test_a_person_places_an_order_and_sees_how_far_it_is(d):
    c = d["c"]
    page = c.get("/auftraege").text
    assert "Hol die Aufträge ab" in page and "Noch kein Auftrag" in page
    answer = post(c, "/auftraege", page, fall="f", frage=QUESTION)
    assert answer.status_code == 303, answer.text
    order = answer.headers["location"].split("?")[0].removeprefix("/auftraege/")
    assert QUESTION in c.get("/auftraege").text and "liegt im Briefkasten" in c.get("/auftraege").text
    assert 'http-equiv="refresh"' in c.get(f"/auftraege/{order}").text
    d["orders"].step(order, "lesegang_2")
    assert "zweiter Lesegang" in c.get(f"/auftraege/{order}").text
    deliver(d, order=order)
    done = c.get(f"/auftraege/{order}").text
    assert "Kosten im Gesetz" in done and "von keiner Person geprüft" in done
    assert 'http-equiv="refresh"' not in done and "drei Lesegänge und Prüfung" not in done   # not all reported


def test_an_order_needs_a_question_a_case_and_a_level_that_allows_a_session(d):
    c, page = d["c"], d["c"].get("/auftraege").text
    assert post(c, "/auftraege", page, fall="f", frage="  ").status_code == 400
    assert post(c, "/auftraege", page, fall="f", frage="x" * 4001).status_code == 400
    unknown = post(c, "/auftraege", page, fall="keiner", frage=QUESTION)
    assert unknown.status_code == 400 and "gesperrten Wortlaut" not in unknown.text
    WorkspaceRegistry(d["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    assert post(c, "/auftraege", page, fall="f", frage=QUESTION).status_code == 400
    assert "In den Briefkasten legen" not in c.get("/auftraege").text
    assert d["orders"].all() == ([], 0)


def test_a_question_that_repeats_hidden_wording_is_neither_placed_nor_handed_out(d):
    order = d["orders"].place("f", f"Was heißt: {SECRET}?", actor="jutta")
    hide_quote(d, "letter", SECRET)
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].place("f", f"Was heißt: {SECRET}?", actor="jutta")
    before = len(runs(d))
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].hand_out(order)
    assert len(runs(d)) == before


def test_o1_an_order_is_recorded_when_a_session_fetches_it_and_not_given_without_consent(d, capsys):
    d["orders"].place("f", QUESTION, actor="jutta")
    common = ["--store", str(d["root"]), "--workspace", "fall", "--actor", "jutta"]
    assert lesung_cli.main(["auftraege", *common]) == 2
    assert QUESTION not in capsys.readouterr().out and runs(d) == []
    assert lesung_cli.main(["auftraege", "--extern-erlauben", *common]) == 0
    assert QUESTION in capsys.readouterr().out and len(runs(d)) == 1


def test_o1_after_the_level_became_strict_an_order_is_not_handed_out(d):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    WorkspaceRegistry(d["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    with pytest.raises(ReadingError, match="Schutzstufe"):
        d["orders"].hand_out(order)


def test_a_withdrawn_order_is_not_given_out_and_takes_no_result(d):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    page = d["c"].get(f"/auftraege/{order}").text
    assert post(d["c"], f"/auftraege/{order}/zurueckziehen", page).status_code == 303
    for call in (lambda: d["orders"].hand_out(order), lambda: d["orders"].step(order, "pruefung"),
                 lambda: deliver(d, order=order)):
        with pytest.raises(ReadingError, match="zurückgezogen"):
            call()
    assert "zurückgezogen" in d["c"].get("/auftraege").text


def test_the_session_delivers_on_the_command_line(d, tmp_path, capsys):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    common = ["--extern-erlauben", "--store", str(d["root"]), "--workspace", "fall", "--actor", "jutta"]
    (tmp_path / "e.json").write_text(json.dumps(entries(reading(d), d)))
    (tmp_path / "t.md").write_text(TEXT)
    assert lesung_cli.main(["stand", order, "pruefung", *common]) == 0
    assert d["orders"].get(order)["stand"] == "pruefung"
    call = ["abgeben", str(tmp_path / "e.json"), str(tmp_path / "t.md"), "--auftrag", order, "--stand", "25.12.2026",
            "--case", "f", *common]
    assert lesung_cli.main(call) == 0 and lesung_cli.main(call) == 0
    assert d["orders"].get(order)["ergebnisse"] == [1, 2] and d["orders"].get(order)["stand"] == "fertig"


def test_only_entries_that_hold_and_a_text_without_own_quotes_are_delivered(d):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    r = reading(d)
    good = entries(r, d)
    for made, text in ((changed(good, 1, zitat="Das steht dort so nicht im Gesetz."), TEXT),
                       (good, TEXT + "\nEr sagte „nein“.\n"), (good, TEXT + "\n{{nr 99}}\n")):
        with pytest.raises(ReadingError):
            d["orders"].deliver(order, r, made, text, stand="25.12.2026", tools="Claude")
    CaseStore(d["ctx"]).create("anders", title="Anderer Fall", actor="jutta")
    other = d["orders"].place("anders", QUESTION, actor="jutta")
    with pytest.raises(ReadingError, match="anderen Fall"):
        d["orders"].deliver(other, r, good, TEXT, stand="25.12.2026", tools="Claude")
    assert d["orders"].get(order)["ergebnisse"] == []


def test_o2_the_tray_keeps_places_and_no_quotes(d):
    order = deliver(d)
    kept = files(d)
    assert DEMAND not in kept and "zitat\"" not in kept and "Die Kosten dürfen höchstens" not in kept
    assert oct(os.stat(d["orders"].folder / order / "ergebnis-1.json").st_mode)[-3:] == "600"
    made = view(d, order)
    assert made.quote(made.by[3]) == DEMAND


def test_a_place_named_loosely_is_kept_exactly(d):
    r = reading(d)
    made = entries(r, d)
    e = made[2]
    order = deliver(d, changed(made, 3, start=e["start"] + 5, ende=e["ende"] + 9))
    v = view(d, order)
    assert v.quote(v.by[3]) == DEMAND


# -- the result ----------------------------------------------------------------------------------------------------

def test_the_result_is_reached_by_time_party_and_outcome_and_leads_to_the_original(d):
    order = deliver(d)
    base = f"/auftraege/{order}"
    text = d["c"].get(base).text
    assert DEMAND in shown(text) and f'href="{base}/nr/3?ergebnis=1"' in text
    assert [e["nr"] for e in view(d, order).listed("zeit")] == [2, 3, 4, 1]
    outcome = shown(d["c"].get(f"{base}?ansicht=ergebnis").text)
    assert "Später hineingekommen" in outcome and "Der Wert ist gleich." in outcome
    assert "Musterverband (MV)" in d["c"].get(f"{base}?ansicht=beteiligte&wer=Musterverband+(MV)").text
    assert "0 Einträge" in d["c"].get(f"{base}?ansicht=beteiligte&wer=Niemand").text
    assert "Altvertrag, Bestand" in d["c"].get(f"{base}?ansicht=luecken").text
    link = re.search(r'href="(/textfassung/\d+\?von=\d+&amp;bis=\d+)#beleg"',
                     d["c"].get(f"{base}/nr/3").text)[1].replace("&amp;", "&")
    assert f'<mark id="beleg">{DEMAND}</mark>' in d["c"].get(link).text
    rule = d["c"].get(f"{base}/nr/1").text
    assert "Forderungen und Positionen dazu" in rule and DEMAND in shown(rule)
    assert d["c"].get(f"{base}?ansicht=unsinn").status_code == 400
    assert d["c"].get(f"{base}/nr/77").status_code == 400


def test_o3_a_blocked_quote_takes_its_entry_and_what_was_said_of_it_away(d):
    order = deliver(d)
    assert "Kostendeckel von 1,0 Prozent" in pages(d, order)
    hide_quote(d, "letter", "die Kosten höchstens 1,0 Prozent betragen")
    seen = pages(d, order)
    for gone in ("Wir fordern", "Kostendeckel von 1,0 Prozent", "Der Wert ist gleich.", "Der Musterverband wollte das"):
        assert gone not in seen, gone
    assert "[gesperrt]" in seen and "2 von 6 Einträgen sind gesperrt" in seen
    assert "Begrüßt inländische Fonds" in seen          # another place of the same document stays
    assert d["c"].get(f"/auftraege/{order}/nr/3").status_code == 400


def test_o3_a_withdrawn_document_takes_its_entries_away_and_an_earlier_version_does_not_become_the_law(d):
    order = deliver(d)
    d["k"].block("text_version", d["k"].text_versions_of(d["law"].sha256)[0]["id"], reason="source_withdrawn",
                 actor="jutta")
    v = view(d, order)
    assert sorted(v.by) == [3, 4, 6]
    draft = next(e["erstmals"]["kennung"] for e in v.all.values() if e["nr"] == 2)
    assert draft[:12] == d["draft"].sha256[:12] and v.former({"kennung": draft})
    seen = pages(d, order)
    assert "Mehr darf es nicht kosten." not in seen and "Ergebnis: [gesperrt]" in seen


def test_o3_wording_hidden_later_is_not_shown_where_the_session_repeated_it(d):
    r = reading(d)
    order = deliver(d, changed(entries(r, d), 6, aussage=f"Offen ist, warum {SECRET} steht"),
                    TEXT + f"\nEs heißt, {SECRET} sei genannt.\n")
    assert SECRET in pages(d, order)
    hide_quote(d, "letter", SECRET)
    assert SECRET not in pages(d, order) and 6 not in view(d, order).by


def test_o3_a_short_wording_counts_and_so_does_the_public_area(d):
    r = reading(d)
    order = deliver(d, changed(entries(r, d), 6, aussage="Offen ist, was Erika Muster meint"))
    hide_quote(d, "letter", "Erika Muster")
    assert "Erika Muster" not in pages(d, order)


def block_in_public(d, quote):
    public = ScopeContext.public(d["root"], rules=RULES, public_providers=frozenset({"lobbyregister"}))
    text = d["ctx"].originals().read(d["letter"].retrieval_id, authority=CONSENT)
    kept = store_original(public, text.decode() if isinstance(text, bytes) else text[1].decode(), "letter.txt",
                          provider="lobbyregister", restrictions=OPEN)
    assert kept.sha256 == d["letter"].sha256
    shared = KnowledgeStore(public, CONSENT)
    shared.stored_text(kept.sha256, "", TEXT_PREPARE)
    claim = shared.add_verbatim_claim(sha256=kept.sha256, quote=quote, actor="jutta")["claim"]
    shared.block("evidence", shared.evidence(claim)[0]["id"], reason="privacy", actor="jutta")


def test_o3_a_wording_hidden_in_the_public_area_counts(d):
    order = deliver(d)
    block_in_public(d, DEMAND)
    assert 3 not in view(d, order).by and DEMAND not in pages(d, order)


def test_o3_a_hidden_wording_that_cannot_be_read_hides_every_entry(d, monkeypatch):
    order = deliver(d)
    hide_quote(d, "letter", SECRET)
    monkeypatch.setattr(KnowledgeStore, "_hidden_wording", lambda self, row: False)
    v = view(d, order)
    assert v.by == {} and all(p is None for p in v.paragraphs())


@pytest.mark.parametrize("words", [SECRET, "Erika Muster"])
def test_o3_after_a_deletion_what_was_written_before_stays_hidden_and_new_orders_work(d, monkeypatch, words):
    """A wording deleted for good cannot be compared any more. The tray may still hold it: what is older than the
    deletion is not shown and not given out; what is written later is."""
    from open_intelligence.acquisition.deletion import delete_original
    old, asked = deliver(d), d["orders"].place("f", f"Was heißt {words}?", actor="jutta")
    hide_quote(d, "letter", words)
    assert delete_original(d["ctx"], CONSENT, d["letter"].retrieval_id, actor="jutta").complete
    assert view(d, old).by == {} and words not in d["c"].get("/auftraege").text
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].hand_out(asked)
    monkeypatch.setattr(lesung_ablage, "_now", lambda: "2999-01-01T00:00:00+00:00")
    new = d["orders"].place("f", QUESTION, actor="jutta")
    assert QUESTION in d["orders"].hand_out(new) and d["orders"].shown([d["orders"].get(new)])[0]["frage"] == QUESTION
    deliver(d, entries_without_the_letter(d), "# Kosten\n\nEin Satz {{nr 1}}.\n", order=new)
    assert sorted(view(d, new).by) == [1, 2, 6]


def entries_without_the_letter(d) -> list[dict]:
    from test_lesung import DRAFT, LAW, of
    r, rule, fund = reading(d), "Die Kosten dürfen höchstens 1,0 Prozent betragen.", "Erlaubt sind inländische Fonds."
    assert of(r, d["law"]) and rule in LAW and fund in DRAFT
    return [{"nr": 1, "typ": "regelung", "aussage": "Kosten höchstens 1,0 Prozent", **cite(r, d["law"], rule),
             "erstmals": cite(r, d["law"], rule)},
            {"nr": 2, "typ": "regelung", "aussage": "Nur inländische Fonds", **cite(r, d["law"], fund),
             "erstmals": cite(r, d["draft"], fund)},
            {"nr": 6, "typ": "fehlen", "aussage": "Keine Angabe zu Altverträgen", "gesucht": "Altvertrag"}]


def test_a_document_taken_out_of_the_case_is_not_shown(d):
    order = deliver(d)
    cases = CaseStore(d["ctx"])
    member = next(m for m in cases.compared("f") if m.sha256 == d["letter"].sha256)
    cases.remove("f", member.id, reason="gehört nicht dazu", actor="jutta", authority=CONSENT)
    assert sorted(view(d, order).by) == [1, 2, 6]


# -- files nobody should trust -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    lambda r: r["eintraege"][0].update(zitat="Erfunden"), lambda r: r["eintraege"][0].update(start="1"),
    lambda r: r["eintraege"][0].update(nr=2), lambda r: r["eintraege"][4].update(position_nr=1),
    lambda r: r["eintraege"][4].update(regelung_nrn=[3]), lambda r: r["eintraege"][2].update(art="befehl"),
    lambda r: r["eintraege"][2].update(sprecher=["x"]), lambda r: r["eintraege"][0].update(erstmals=None),
    lambda r: r["eintraege"][0].update(begruendung_nr=3), lambda r: r["eintraege"][0].update(typ="unbekannt"),
    lambda r: r.update(text=None), lambda r: r["umfang"].update(dokumente="viele"), lambda r: r.update(eintraege={})])
def test_o4_a_result_that_was_changed_is_refused(d, change):
    order = deliver(d)
    path = d["orders"].folder / order / "ergebnis-1.json"
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))
    answer = d["c"].get(f"/auftraege/{order}")
    assert answer.status_code == 400 and "verändert oder" in answer.text


def test_o4_a_link_or_a_broken_folder_is_not_followed_and_does_not_stop_the_list(d, tmp_path):
    order = deliver(d)
    good = d["orders"].place("f", "Zweite Frage", actor="jutta")
    path = d["orders"].folder / order / "auftrag.json"
    (tmp_path / "fremd.json").write_text(path.read_text())
    path.unlink()
    path.symlink_to(tmp_path / "fremd.json")
    found, lost = d["orders"].all()
    assert [o["id"] for o in found] == [good] and lost == 1
    assert "1 Ordner im Briefkasten ist nicht lesbar" in d["c"].get("/auftraege").text
    for name in ("%2e%2e", "0" * 31, "g" * 32, "0" * 32):
        assert d["c"].get(f"/auftraege/{name}").status_code in (400, 404)


def test_an_order_of_one_workspace_is_unknown_in_another(d):
    order = deliver(d)
    WorkspaceRegistry(d["root"]).create("zwei", actor="jutta", purpose="test", protection="standard")
    other = Orders(KnowledgeStore(ScopeContext.workspace(d["root"], "zwei", rules=RULES), CONSENT),
                   lesung_ablage.beside(d["root"]))
    assert other.all() == ([], 0)
    with pytest.raises(ReadingError, match="gibt es hier nicht"):
        other.get(order)
    with pytest.raises(ReadingError, match="nur in einem Arbeitsbereich"):
        Orders(KnowledgeStore(ScopeContext.public(d["root"], rules=RULES), CONSENT), d["root"].parent)


def test_a_result_is_never_replaced(d):
    order = deliver(d)
    place = d["orders"].folder / order
    before = (place / "ergebnis-1.json").read_bytes()
    with pytest.raises(ReadingError, match="gibt es schon"):
        Orders._write(place / "ergebnis-1.json", {"a": 1}, new=True)
    assert (place / "ergebnis-1.json").read_bytes() == before and not list(place.glob(".*.tmp"))


def test_what_a_session_wrote_is_never_a_tag_on_the_page():
    assert str(as_html("# A <b>\n\n**x** <script>1</script> *y*\n- eins\n- zwei\n\n> Zitat")) == (
        "<h2>A &lt;b&gt;</h2>\n<p><strong>x</strong> &lt;script&gt;1&lt;/script&gt; <em>y</em></p>\n"
        "<ul><li>eins</li><li>zwei</li></ul>\n<blockquote>Zitat</blockquote>")


# -- the text ------------------------------------------------------------------------------------------------------------

def take(d, order, slug="kosten"):
    return post(d["c"], f"/auftraege/{order}/text", d["c"].get(f"/auftraege/{order}").text, ergebnis="1", slug=slug)


def edit(d, slug="kosten", **change):
    page = d["c"].get(f"/fliesstext/{slug}/bearbeiten").text
    version, _, body = Articles(d["k"]).editable(slug)
    texts, quotes = _parts(body)
    fields = {"basis_version": str(version["number"]), "zitate": ",".join(map(str, quotes)),
              **{f"text_{i}": t for i, t in enumerate(texts)}, **change}
    return post(d["c"], f"/fliesstext/{slug}/speichern", page, **fields)


def body_of(d, slug="kosten") -> str:
    return Articles(d["k"]).version(slug)["body"]


def test_the_lesefassung_becomes_a_text_with_locked_quotes(d):
    order = deliver(d)
    answer = take(d, order)
    assert answer.status_code == 303 and answer.headers["location"].startswith("/fliesstext/kosten"), answer.text
    body = body_of(d)
    assert re.findall(r"(?m)^> \[\[A(\d+)\]\]$", body) == ["1", "2"] and "{{" not in body
    assert "begrenzt** (Nr. 1, Nr. 2)." in body and "## Was geprüft ist und was nicht" in body
    page = shown(d["c"].get("/fliesstext/kosten").text)
    assert DEMAND in page and "Kosten im Gesetz" in page
    assert take(d, order).status_code == 400 and len(d["k"].claims()) == 2      # nothing made for a name that exists
    assert take(d, order, "kosten-zwei").status_code == 303 and len(d["k"].claims()) == 2     # the same claims
    assert take(d, order, "Mit Leer").status_code == 400
    assert 'href="/fliesstext/kosten"' in d["c"].get("/artikel/kosten").text


def test_o5_a_person_changes_the_text_and_no_form_changes_a_quote(d):
    take(d, deliver(d))
    page = d["c"].get("/fliesstext/kosten/bearbeiten").text
    assert "Der Musterverband wollte das" in page and DEMAND in shown(page)
    assert not re.search(rf"<textarea[^>]*>[^<]*{re.escape(DEMAND)}", page)
    before = body_of(d)
    assert edit(d).status_code == 303 and Articles(d["k"]).version("kosten")["number"] == 1     # nothing changed
    assert edit(d, text_1="Mein eigener Satz.", zitat_0="Erfunden").status_code == 303
    after = body_of(d)
    assert "Mein eigener Satz." in after and "Erfunden" not in after
    assert re.findall(r"\[\[A\d+\]\]", after) == re.findall(r"\[\[A\d+\]\]", before)
    assert edit(d, weg_0="ja").status_code == 303
    assert re.findall(r"\[\[A(\d+)\]\]", body_of(d)) == ["2"]


def test_o5_a_stale_or_forged_form_is_refused(d):
    take(d, deliver(d))
    before = body_of(d)
    for change in ({"basis_version": "7"}, {"zitate": "2,1"}, {"zitate": ""},
                   {"text_1": "> „Das hat niemand gesagt.“"}, {"text_1": "> [[A99]]"}):
        assert edit(d, **change).status_code == 400, change
    assert body_of(d) == before


def test_a_text_leaves_out_what_is_hidden_and_shows_no_quote_hidden_later(d):
    order = deliver(d)
    hide_quote(d, "letter", "die Kosten höchstens 1,0 Prozent betragen")
    answer = take(d, order)
    assert answer.status_code == 303 and "2%20Abs" in answer.headers["location"]
    assert "Musterverband" not in body_of(d)
    law = next(c for c in d["k"].claims() if c["text"] and "§" not in c["text"] and "1,0" in c["text"])
    d["k"].block("evidence", d["k"].evidence(law["id"])[0]["id"], reason="privacy", actor="jutta")
    for page in ("/fliesstext/kosten", "/fliesstext/kosten/bearbeiten"):
        answer = d["c"].get(page)
        assert answer.status_code == 200 and "Die Kosten dürfen höchstens" not in answer.text


def test_the_page_of_a_flowing_text_is_none_for_an_ordinary_article(d):
    articles = Articles(d["k"])
    articles.create("gewoehnlich", title="Gewöhnlich", actor="jutta")
    articles.save("gewoehnlich", "# Gewöhnlich\n\nText.\n", actor="jutta")
    for path in ("/fliesstext/gewoehnlich", "/fliesstext/gewoehnlich/bearbeiten", "/fliesstext/keiner"):
        assert d["c"].get(path).status_code == 400
    assert "/fliesstext/" not in d["c"].get("/artikel/gewoehnlich").text


def test_the_pages_of_orders_ask_no_model_and_record_no_run(d):
    order = deliver(d)
    before = len(runs(d))
    pages(d, order)
    take(d, order)
    assert len(runs(d)) == before


def test_no_claim_is_made_for_a_name_that_is_taken_or_is_none(d):
    order = deliver(d)
    Articles(d["k"]).create("belegt", title="Belegt", actor="jutta")
    for slug in ("belegt", "Mit Leer", ""):
        assert take(d, order, slug).status_code == 400
    assert d["k"].claims() == []


def test_o3_the_text_of_a_hidden_claim_counts_too(d):
    wording = "Der Verband rechnet heimlich mit einem ganz anderen Deckel als dem genannten"
    r = reading(d)
    order = deliver(d, changed(entries(r, d), 6, aussage=wording))
    assert wording in pages(d, order)
    claim = d["k"].add_claim(wording, kind="einordnung", rendering="interpretation", actor="jutta", case="f")
    d["k"].block("claim", claim, reason="editorial_withdrawal", actor="jutta")
    assert wording not in pages(d, order)


def test_an_order_is_named_by_its_id_and_by_no_path(d):
    order = deliver(d)
    beside = d["orders"].folder / "fremd"
    (d["orders"].folder / order).rename(beside)
    for name in ("fremd", f"../{d['orders'].folder.name}/fremd", str(beside)):
        with pytest.raises(ReadingError, match="gibt es hier nicht"):
            d["orders"].get(name)


# -- what the independent reading found ------------------------------------------------------------------------------

STEPS = ("abgeholt", "lesegang_1", "lesegang_2", "lesegang_3", "pruefung")


def test_three_readings_and_a_check_are_said_only_as_reported_and_only_if_every_entry_was_checked(d):
    said = "drei Lesegänge und Prüfung (Angabe der Sitzung)"
    r, results = reading(d), []
    for steps, checked in ((STEPS, True), (STEPS[:-1], True), (STEPS, False)):
        order = d["orders"].place("f", QUESTION, actor="jutta")
        for step in steps:
            d["orders"].step(order, step)
        made = [{**e, "pruefung": "bestaetigt" if checked else "offen"} for e in entries(r, d)]
        deliver(d, made, order=order)
        results.append(said in pages(d, order))
    assert results == [True, False, False]


def test_o3_a_question_is_covered_once_its_wording_is_hidden(d):
    order = d["orders"].place("f", "Was sagt Erika Muster dazu?", actor="jutta")
    listed = lambda: d["c"].get("/auftraege").text + d["c"].get(f"/auftraege/{order}").text
    assert listed().count("Erika Muster") == 2
    hide_quote(d, "letter", "Erika Muster")
    assert "Erika Muster" not in listed() and listed().count("[gesperrt]") == 2
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].hand_out(order)                                 # short: shorter than what the rule for fields knows
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].place("f", "Und Erika Muster?", actor="jutta")


def test_o1_a_quote_hidden_while_the_order_is_fetched_stops_it(d, monkeypatch):
    order = d["orders"].place("f", f"Was heißt: {SECRET}", actor="jutta")
    begin = lesung_ablage.Reading.__init__

    def meanwhile(self, *args, **kwargs):
        hide_quote(d, "letter", SECRET)
        begin(self, *args, **kwargs)
    monkeypatch.setattr(lesung_ablage.Reading, "__init__", meanwhile)
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].hand_out(order)


def test_o3_hidden_wording_is_found_through_emphasis_and_across_paragraphs(d):
    order = deliver(d, text=TEXT.replace("Mehr steht hier nicht.", "Es heißt, **Erika** Muster sei genannt."))
    across = deliver(d, text=TEXT.replace("Mehr steht hier nicht.", "Es nennt Erika Muster ihre\n\n"
                                                                    "Kontonummer an dieser Stelle"))
    assert "<strong>Erika</strong> Muster" in d["c"].get(f"/auftraege/{order}").text
    hide_quote(d, "letter", SECRET)
    assert "Kontonummer" not in pages(d, across) and "Muster ihre" not in pages(d, across)
    d["zweiter"] = add(d, "zweiter", "Hier schreibt Erika Muster selbst.")
    hide_quote(d, "zweiter", "Erika Muster")
    assert "<strong>Erika</strong>" not in d["c"].get(f"/auftraege/{order}").text
    assert "sei genannt" not in pages(d, order) and "Die Kosten sind" in pages(d, order)


def test_o3_a_covered_label_is_not_written_into_the_text(d):
    letter = store_original(d["ctx"], "Wir fordern niedrige Kosten. Gezeichnet Frau Quendel.", "zweiter.txt",
                            provider="lobbyregister", restrictions=OPEN)
    d["k"].stored_text(letter.sha256, "", TEXT_PREPARE)
    CaseStore(d["ctx"]).add("f", letter.sha256, role="source", label="Brief von Frau Quendel", authority=CONSENT,
                            actor="jutta", found_by=FoundBy.of("lobbyregister", date="2026-01-10"))   # not typed
    assert "Quendel" in d["k"]._attribution_name(letter.sha256, "", "f")
    r = reading(d)
    made = [*entries(r, d), {"nr": 7, "typ": "position", "art": "forderung", "aussage": "Niedrige Kosten",
                             "sprecher": "Ein Verband", "sprecher_beleg": "unklar",
                             **cite(r, letter, "Wir fordern niedrige Kosten.")},
            {"nr": 8, "typ": "abgleich", "aussage": "Dazu steht nichts im Gesetz.", "position_nr": 7, "regelung_nrn": [],
             "ergebnis": "nicht_uebernommen"}]
    order = deliver(d, made, TEXT + "\n> {{7}}\n")
    d["zweiter"] = letter
    hide_quote(d, "zweiter", "Frau Quendel")
    assert take(d, order).status_code == 303
    everything = d["c"].get("/fliesstext/kosten").text + "".join(c["text"] or "" for c in d["k"].claims())
    assert "Quendel" not in everything and "niedrige Kosten" not in body_of(d) and DEMAND in shown(everything)


@pytest.mark.parametrize("nr, field", [(6, {"zitat": SECRET}), (5, {"zitat": SECRET}), (5, {"erstmals": SECRET}),
                                       (3, {"erstmals": {"zitat": SECRET}})])
def test_o2_words_in_a_field_of_another_type_are_refused_and_never_kept(d, nr, field):
    r = reading(d)
    made = changed(entries(r, d), nr, **field)
    order = d["orders"].place("f", QUESTION, actor="jutta")
    with pytest.raises(ReadingError):
        d["orders"].deliver(order, r, made, TEXT, stand="25.12.2026", tools="Claude")
    kept = Orders._without_words(r, next(e for e in made if e["nr"] == nr))
    assert SECRET not in json.dumps(kept) and "erstmals" not in kept
    assert SECRET not in files(d)


def test_o2_only_the_place_of_the_first_version_is_kept(d):
    r = reading(d)
    first = {**entries(r, d)[1]["erstmals"], "notiz": SECRET}
    kept = Orders._without_words(r, {**entries(r, d)[1], "erstmals": first})
    assert set(kept["erstmals"]) == {"kennung", "start", "ende"}
    order = deliver(d)
    path = d["orders"].folder / order / "ergebnis-1.json"
    data = json.loads(path.read_text())
    data["eintraege"][1]["erstmals"]["notiz"] = SECRET
    path.write_text(json.dumps(data))
    with pytest.raises(ReadingError, match="verändert oder ist beschädigt"):
        d["orders"].result(order)


def test_a_document_twice_in_the_case_has_the_date_the_reading_gave_it(d):
    CaseStore(d["ctx"]).add("f", d["draft"].sha256, role="source", label="Entwurf als Quelle", authority=CONSENT,
                            actor="jutta", found_by=FoundBy.of("manual", date="2026-02-02"))
    r = reading(d)
    made = changed(entries(r, d), 5, regelung_nrn=[2])
    v = view(d, deliver(d, made))
    by = {e["nr"]: e for e in made}
    assert v.group(v.by[5], v.by) == r.group(by[5], by)
    kennung = made[1]["erstmals"]["kennung"]
    assert (v.document(kennung).date, v.document(kennung).key) == (r.document(kennung).date, r.document(kennung).key)


@pytest.mark.parametrize("wrong", ["Dazu heißt es {{3}} dort.", "{{3}}", "- {{3}}", "> {{3}}\n> {{1}}",
                                   "> {{3}}\nUnd weiter.", "# Noch ein Titel"])
def test_a_text_the_person_could_not_use_is_refused_at_once(d, wrong):
    with pytest.raises(ReadingError, match="als eigener Absatz|genau eine Überschrift"):
        deliver(d, text=TEXT + f"\n{wrong}\n")
    assert take(d, deliver(d, text=TEXT.replace("> {{3}}\n", "> {{3}} \n"))).status_code == 303


@pytest.mark.parametrize("name, body", [("stand.json", '{"schritt": []}'), ("stand.json", '{"gemeldet": 3}'),
                                        ("auftrag.json", '{"fall":"f","frage":"\\ud800","von":"j","am":"2026-01-01"}')])
def test_o4_one_strange_file_does_not_take_the_list_away(d, name, body):
    d["orders"].place("f", QUESTION, actor="jutta")
    strange = d["orders"].place("f", "Eine andere Frage?", actor="jutta")
    (d["orders"].folder / strange / name).write_text(body)
    answer = d["c"].get("/auftraege")
    assert answer.status_code == 200 and QUESTION in answer.text


def test_o4_strange_last_versions_are_refused(d):
    order = deliver(d)
    path = d["orders"].folder / order / "ergebnis-1.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "letzte_fassungen": [[]]}))
    with pytest.raises(ReadingError, match="verändert oder ist beschädigt"):
        d["orders"].result(order)


def test_no_order_is_left_out_of_the_list(d):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    body = (d["orders"].folder / order / "auftrag.json").read_text()
    for number in range(1_001):
        folder = d["orders"].folder / f"{number:032x}"
        folder.mkdir()
        (folder / "auftrag.json").write_text(body)
    found, lost = d["orders"].all()
    assert len(found) == 1_002 and lost == 0


def test_an_order_withdrawn_while_its_result_is_checked_takes_none(d, monkeypatch):
    order = d["orders"].place("f", QUESTION, actor="jutta")
    sound = lesung_ablage.Reading.sound

    def meanwhile(self, made):
        d["orders"].withdraw(order, actor="jutta")
        return sound(self, made)
    monkeypatch.setattr(lesung_ablage.Reading, "sound", meanwhile)
    with pytest.raises(ReadingError, match="zurückgezogen"):
        deliver(d, order=order)
    assert d["orders"].get(order)["stand"] == "zurueckgezogen"


def test_a_word_divided_at_a_line_end_is_shown_and_locked_whole(d):
    letter = add(d, "getrennt", "Wir wollen die Linden-\nstraße für Alt- und Neubauten sperren.")
    r = reading(d)
    made = [*entries(r, d), {"nr": 7, "typ": "position", "art": "forderung", "aussage": "Sperrung",
                             "sprecher": "Ein Verband", "sprecher_beleg": "unklar", "kennung": next(
                                 x.kennung for x in r.documents.values() if x.sha256 == letter.sha256),
                             "start": 0, "ende": 61, "zitat": "Wir wollen die Lindenstraße für Alt- und Neubauten sperren."},
            {"nr": 8, "typ": "abgleich", "aussage": "Dazu steht nichts im Gesetz.", "position_nr": 7, "regelung_nrn": [],
             "ergebnis": "nicht_uebernommen"}]
    order = deliver(d, made, TEXT + "\n> {{7}}\n")
    assert "die Lindenstraße für Alt- und Neubauten" in pages(d, order)
    assert take(d, order).status_code == 303
    assert "die Lindenstraße für Alt- und Neubauten" in shown(d["c"].get("/fliesstext/kosten").text)


def save(d, slug="kosten", **change):
    page = d["c"].get(f"/fliesstext/{slug}/bearbeiten").text
    fields = {name: shown(value).strip("\n") for name, value in
              re.findall(r'<textarea id="(text_\d+)"[^>]*>(.*?)</textarea>', page, re.S)}
    order = re.search(r'name="zitate" value="([^"]*)"', page)[1]
    basis = re.search(r'name="basis_version" value="(\d+)"', page)[1]
    return post(d["c"], f"/fliesstext/{slug}/speichern", page, basis_version=basis, zitate=order, **{**fields, **change})


def test_nothing_typed_is_lost_when_saving_is_refused(d):
    take(d, deliver(d))
    answer = save(d, text_1="Mein langer eigener Text\n\n> [[A99]]")
    assert answer.status_code == 400 and "Mein langer eigener Text" in answer.text and "Text 2" in answer.text
    assert "diese Aussage gibt es nicht" in answer.text and "does not exist" not in answer.text
    page = d["c"].get("/auftraege").text
    answer = post(d["c"], "/auftraege", page, fall="f", frage="Meine lange Frage " * 400)
    assert answer.status_code == 400 and "Meine lange Frage" in answer.text


def test_o5_a_placeholder_for_blocked_wording_is_never_saved_as_text(d):
    take(d, deliver(d))
    claim = next(c["id"] for c in d["k"].claims() if DEMAND in c["text"])
    d["k"].block("evidence", d["k"].evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    page = d["c"].get("/fliesstext/kosten/bearbeiten").text
    assert "[gesperrt]" in page
    answer = save(d, text_0=TEXT.split("\n\n>")[0].replace("{{nr 1}} {{nr 2}}", "") + "\n\nNeu.")
    assert answer.status_code == 400 and "diese Zeile ersetzen oder löschen" in answer.text
    assert Articles(d["k"]).version("kosten")["number"] == 1


def test_a_claim_inside_a_sentence_and_a_numbered_list_are_shown_as_meant(d):
    take(d, deliver(d))
    claim = d["k"].claims()[0]["id"]
    assert save(d, text_1=f"Siehe [[A{claim}]] dort.\n\n3. eins\n4. zwei").status_code == 303
    page = d["c"].get("/fliesstext/kosten?ansicht=lesen").text
    assert f'Siehe <a href="/aussage/{claim}">A{claim}</a> dort.' in page
    assert '<ol><li value="3">eins</li><li value="4">zwei</li></ol>' in page


def test_the_article_page_offers_nothing_a_flowing_text_refuses(d):
    take(d, deliver(d))
    Articles(d["k"]).set_status("kosten", "in_review", actor="jutta")
    page = d["c"].get("/artikel/kosten").text
    for gone in ("/artikel/kosten/bearbeiten", "/artikel/kosten/vorschau", "/artikel/kosten/passage/",
                 "Bestätigte Aussage übernehmen", "ungeprüft", "darf nicht weitergegeben werden", 'value="approved"'):
        assert gone not in page, gone
    assert "/fliesstext/kosten/bearbeiten" in page and "in der Redaktion noch nicht" in page


def test_a_day_at_the_start_of_a_line_stays_the_day_it_is():
    assert str(as_html("25. Juni 2026: Kabinett\n3. Juli 2026: Bundesrat")) == \
        '<ol><li value="25">Juni 2026: Kabinett</li><li value="3">Juli 2026: Bundesrat</li></ol>'
    assert str(as_html("Beschlossen am\n25. Juni 2026 dort.")) == "<p>Beschlossen am 25. Juni 2026 dort.</p>"


@pytest.mark.parametrize("part, where", [("die Kosten höchstens 1,0 Prozent betragen", "here"),
                                         ("höchstens 1,0 Prozent", "here"), (DEMAND, "public")])
def test_o3_a_locked_quote_hidden_through_another_claim_is_not_shown(d, part, where):
    take(d, deliver(d))

    def both():
        return [shown(d["c"].get(f"/fliesstext/kosten{end}").text) for end in ("", "/bearbeiten")]
    assert all(DEMAND in page for page in both())
    if where == "here":
        hide_quote(d, "letter", part)
    else:
        block_in_public(d, part)
    assert not any(DEMAND in page for page in both())


def test_o3_taking_the_document_out_of_the_case_lifts_no_block(d):
    letter = add(d, "zweiter", "Hier schreibt Erika Quendel selbst.")
    d["zweiter"] = letter
    r = reading(d)
    order = deliver(d, changed(entries(r, d), 6, aussage="Offen ist, was Erika Quendel meint"),
                    TEXT.replace("Mehr steht hier nicht.", "Es schrieb Erika Quendel."),
                    d["orders"].place("f", "Was sagt Erika Quendel?", actor="jutta"))
    waiting = d["orders"].place("f", "Was sagt Erika Quendel?", actor="jutta")
    hide_quote(d, "zweiter", "Erika Quendel")
    member = next(m.id for m in CaseStore(d["ctx"]).members("f") if m.sha256 == letter.sha256)
    CaseStore(d["ctx"]).remove("f", member, reason="gehört nicht dazu", actor="jutta", authority=CONSENT)
    assert "Quendel" not in pages(d, order) and "Quendel" not in d["c"].get("/auftraege").text
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        d["orders"].hand_out(waiting)
    assert take(d, order).status_code == 303 and "Quendel" not in body_of(d)


@pytest.mark.parametrize("nr, field", [(6, {"anlage": SECRET}), (6, {"kennung": SECRET}), (5, {"start": SECRET}),
                                       (1, {"art": SECRET}), (1, {"datum": SECRET})])
def test_o2_a_field_of_another_type_is_not_kept(d, nr, field):
    r = reading(d)
    order = deliver(d, changed(entries(r, d), nr, **field))
    assert SECRET not in files(d) and "Kosten im Gesetz" in pages(d, order)
    path = d["orders"].folder / order / "ergebnis-1.json"
    data = json.loads(path.read_text())
    data["eintraege"] = changed(data["eintraege"], nr, **field)
    path.write_text(json.dumps(data))
    with pytest.raises(ReadingError, match="verändert oder ist beschädigt"):
        d["orders"].result(order)


def test_o1_that_a_result_holds_is_recorded_before_it_is_kept(d, monkeypatch):
    before = len(runs(d))
    deliver(d)
    assert len(runs(d)) == before + 1

    def refuses(self, text, documents):
        raise ReadingError("kein Nachweis")
    monkeypatch.setattr(lesung_ablage.Reading, "hand_out", refuses)
    order = d["orders"].place("f", QUESTION, actor="jutta")
    with pytest.raises(ReadingError, match="kein Nachweis"):
        deliver(d, order=order)
    assert d["orders"].get(order)["ergebnisse"] == []


def test_a_placeholder_in_the_lesefassung_is_refused_before_anything_is_made(d):
    with pytest.raises(ReadingError, match="gesperrte Stellen"):
        deliver(d, text=TEXT + "\n[gesperrt] ist eine Stelle im Entwurf.\n")
    order = deliver(d)
    path = d["orders"].folder / order / "ergebnis-1.json"
    data = json.loads(path.read_text())
    path.write_text(json.dumps({**data, "text": data["text"] + "\n[gesperrt] hier.\n"}))
    assert take(d, order).status_code == 400 and d["k"].claims() == []


# -- the requests of these pages for the table of ``test_k3a_text_reuse`` (no request gains the text of an original) ------

@pytest.fixture(autouse=True)
def a_model_answers(request, tmp_path, monkeypatch):
    """Only for a case of the table of requests whose route asks a model (``ASK_A_MODEL``, ADR-083, point 7): a model on this machine behind a replaced network, and offers
    and jobs that every Redaktion of the test shares, so that a request can be prepared in one and sent in another."""
    if getattr(getattr(request.node, "callspec", None), "params", {}).get("route") not in ASK_A_MODEL:
        return
    settings, held = tmp_path / "modell.conf", {}
    settings.write_text(f"OI_MODEL_PROVIDER=openai\nOI_MODEL_BASE_URL={LOCAL}\nOI_MODEL=m\n", encoding="utf-8")
    monkeypatch.setenv("OI_MODEL_SETTINGS", str(settings))
    for kind, name in ((Offers, "_offers"), (Jobs, "_jobs")):
        monkeypatch.setattr(kind, name, property(lambda self, name=name: held[name],
                                                 lambda self, value, name=name: held.update({name: value})), raising=False)

    def reply():
        asked = json.loads(json.loads(net.posted[-1])["messages"][-1]["content"])
        said = json.dumps({"antwort": [{"text": "Der Verband will das.", "nr": [1]}], "offen": ""}) if "frage" in asked \
            else "# Kosten\n\nDas steht dort, neu gesagt.\n"
        return 200, json.dumps({"model": "m", "usage": {"prompt_tokens": 9, "completion_tokens": 4}, "choices": [
            {"finish_reason": "stop", "message": {"content": said}}]}).encode()
    net = Net([reply]).install(monkeypatch.setattr)


ASK_A_MODEL = ("POST /auftraege/{id}/nachfrage", "GET /auftraege/{id}/nachfrage/{nr:nr}", "POST /fliesstext/{slug}/stil",
               "GET /fliesstext/{slug}/fassung/{nr:nr}", "POST /fliesstext/{slug}/fassung/{nr:nr}/{decision}",
               "POST /fliesstext/{slug}/nachfrage", "POST /modell/senden", "GET /modell/{id}")


def requests_of_the_tray(case: str, quote: str) -> list[tuple]:
    """(route, special, what makes (address, form) in that test's world, marks) for every route of this module."""
    def orders(w) -> Orders:
        return Orders(KnowledgeStore(cli_common.context(w.root, "fall"), CONSENT), lesung_ablage.beside(w.root))

    def waiting(w) -> str:
        return orders(w).place(case, QUESTION, actor="jutta")

    def finished(w) -> str:
        """An order with a kept result: one entry, quoted from a stored text version, and a text that cites it."""
        tray, order = orders(w), waiting(w)
        version = tray.k.text_versions_of(w.stored.sha256)[0]
        start = tray.k.read_text(version["id"]).index(quote)
        entry = {"nr": 1, "typ": "vorgang", "aussage": "Der Verband äußert sich.", "start": start,
                 "ende": start + len(quote), "kennung": f"{w.stored.sha256[:12]}-{version['sha256'][:12]}"}
        tray._write(tray.folder / order / "ergebnis-1.json", {
            "stand": "25.12.2026", "hilfsmittel": "Claude", "am": "2026-12-25T10:00:00+00:00", "zitierte_dokumente": 1,
            "umfang": {k: kind(0) for k, kind in lesung_ablage.EXTENT.items()}, "gemeldet": [], "letzte_fassungen": [],
            "eintraege": [entry], "text": "# Kosten\n\nDas steht dort.\n\n> {{1}}\n"}, new=True)
        return order

    def flowing(w) -> str:
        tray = orders(w)
        assert View(tray.k, tray.result(finished(w))).to_flow("lesefassung", actor="jutta") == 0
        return "/fliesstext/lesefassung"

    def releasable(w):
        """A flowing text whose fixed quote comes from a public source; one from an internal upload is refused."""
        k = orders(w).k
        public = k.add_verbatim_claim(sha256=w.official.sha256, quote="Kostendeckel im Standarddepot",
                                      actor="jutta")["claim"]
        Articles(k).create("oeffentlich", title="Kosten", actor="jutta", flow="feuilleton", tools="Claude",
                                     body=f"# Kosten\n\nDas steht dort.\n\n> [[A{public}]]\n")
        return "/fliesstext/oeffentlich/freigeben", {"basis_version": "1", "lizenz": "cc-by"}

    def saved(w):
        address = flowing(w)
        version, _, body = Articles(orders(w).k).editable("lesefassung")
        texts, quotes = _parts(body)
        return f"{address}/speichern", {"basis_version": str(version["number"]), "zitate": ",".join(map(str, quotes)),
                                        **{f"text_{i}": t for i, t in enumerate(texts)}, "text_1": texts[1] + " Neu."}

    def taken(w):
        """The order whose quote goes into a text, and the form that sends it there."""
        flowing(w)
        order = orders(w).all()[0][0]["id"]
        return f"/auftraege/{order}/nr/1/uebernehmen", {"ergebnis": "1", "text": "lesefassung", "basis_version": "1",
                                                        "stelle": "1"}

    def beside(w):
        """A second Redaktion at work in the same store, and how to send a form there."""
        c = client(w.root, app=create_app(Config(str(w.root), "fall", "jutta", TOKEN)))
        WorkspaceRegistry(w.root).register_local_runtime("fall", base_url=LOCAL, runtime="ollama", model="m",
                                                         actor="tester")

        def go(address, fields):
            made = c.post(address, data={"csrf": csrf(c.get("/").text), **fields}, headers={"Origin": str(c.base_url)})
            assert made.status_code in (200, 303), made.text
            return made
        return c, go

    def delivered(w) -> str:
        """An order for an article whose new version waits for the person."""
        address, tray = flowing(w), orders(w)
        order = tray.place(case, QUESTION, actor="jutta", article="lesefassung")
        source = next(o["id"] for o in tray.all()[0] if not o["artikel"])
        done = json.loads((tray.folder / source / "ergebnis-1.json").read_text())
        packed = tray.packed("lesefassung")[1].text
        tray._write(tray.folder / order / "ergebnis-1.json",
                    {**done, "text": f"{packed}\n\nDazu kommt das {{{{nr 1}}}}.\n", "artikel_version": 1}, new=True)
        return f"{address}/nachtrag/{order}"

    def pictured(w):
        tray = orders(w)
        folder = tray.folder.parent.parent / "bilder" / tray.folder.name
        folder.mkdir(parents=True)
        (folder / "bild.png").write_bytes(b"png")
        return "/bild/bild.png", None

    def asking(w):
        return f"/auftraege/{finished(w)}/nachfrage", {"frage": "Was will der Verband?", "ergebnis": "1"}

    def styling(w):
        Articles(orders(w).k).create("neuer-stil", title="Kosten", actor="jutta", flow="bericht", tools="Claude", body="# Kosten\n\nEin Satz.\n")
        return "/fliesstext/neuer-stil/stil", {"form": "essay", "wunsch": "", "basis_version": "1"}

    def beside_an_article(w):
        address = flowing(w)
        return f"{address}/nachfrage", {"frage": "Was will der Verband?", "auftrag": orders(w).all()[0][0]["id"]}

    def offered(w, made) -> dict:
        return {"angebot": re.search(r'name="angebot" value="([^"]+)"', beside(w)[1](*made(w)).text)[1]}

    def running(w, made) -> str:
        c, go = beside(w)
        page = go("/modell/senden", offered(w, made)).headers["location"]
        deadline = time.monotonic() + 60
        while 'http-equiv="refresh"' in c.get(page).text:
            assert time.monotonic() < deadline, "the job did not end"
            time.sleep(0.02)
        return page

    def kept(w, made) -> str:
        """The page a job led to: the answer, or the new version of the text."""
        return beside(w)[0].get(running(w, made)).headers["location"].split("?")[0]

    def asks(made):
        def request(w):
            beside(w)
            return made(w)
        return request
    return [(route, "", asks(made), []) for route, made in zip(ASK_A_MODEL, (
        asking, lambda w: (kept(w, asking), None), styling, lambda w: (kept(w, styling), None),
        lambda w: (f"{kept(w, styling)}/uebernehmen", {
            "basis_version": "1"}),
        beside_an_article,
        lambda w: ("/modell/senden", offered(w, asking)), lambda w: (running(w, asking), None)))] + [(route, "", made, []) for route, made in (
        ("GET /auftraege", lambda w: (waiting(w) and "/auftraege", None)),
        ("POST /auftraege", lambda w: ("/auftraege", {"fall": case, "frage": QUESTION})),
        ("GET /auftraege/{id}", lambda w: (f"/auftraege/{finished(w)}", None)),
        ("GET /auftraege/{id}/nr/{nr:nr}", lambda w: (f"/auftraege/{finished(w)}/nr/1", None)),
        ("GET /auftraege/{id}/nr/{nr:nr}/uebernehmen", lambda w: (f"{taken(w)[0]}?ergebnis=1", None)),
        ("POST /auftraege/{id}/nr/{nr:nr}/uebernehmen", taken),
        ("POST /auftraege/{id}/zurueckziehen", lambda w: (f"/auftraege/{waiting(w)}/zurueckziehen", {})),
        ("POST /auftraege/{id}/text", lambda w: (f"/auftraege/{finished(w)}/text", {"slug": "lesefassung", "ergebnis": "1"})),
        ("GET /fliesstext/{slug}", lambda w: (flowing(w), None)),
        ("GET /fliesstext/{slug}/bearbeiten", lambda w: (f"{flowing(w)}/bearbeiten", None)),
        ("GET /fliesstext/{slug}/zitat/{nr:nr}", lambda w: (f"{flowing(w)}/zitat/1", None)),
        ("GET /fliesstext/{slug}/zitate", lambda w: (f"{flowing(w)}/zitate?quelle=auftrag:{orders(w).all()[0][0]['id']}", None)),
        ("POST /fliesstext/{slug}/zitat-holen", lambda w: (f"{flowing(w)}/zitat-holen", {
            "auftrag": orders(w).all()[0][0]["id"], "ergebnis": "1", "nr": "1"})),
        ("GET /fliesstext/{slug}/nachtrag/{id}", lambda w: (delivered(w), None)),
        ("POST /fliesstext/{slug}/nachtrag/{id}/{decision}", lambda w: (f"{delivered(w)}/uebernehmen", {"ergebnis": "1"})),
        ("POST /fliesstext/{slug}/freigeben", releasable),
        ("POST /fliesstext/{slug}/einordnung", lambda w: (f"{flowing(w)}/einordnung", {
            "reihe": "analyse", "thema": "+", "neu": "Wohnen und Miete", "anlegen": "ja"})),
        ("GET /fliesstext/{slug}/dossier", lambda w: (f"{flowing(w)}/dossier", None)),
        ("POST /fliesstext/{slug}/dossier", lambda w: (f"{flowing(w)}/dossier", {
            "was": "anlegen", "titel": "Neue Gaskraftwerke", "einleitung": "Wie es dazu kam.", "teil": "1", "bestaetigt": "ja"})),
        ("GET /bild/{name}", pictured),
        ("POST /fliesstext/{slug}/speichern", saved))]

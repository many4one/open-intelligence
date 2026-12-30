"""The two buttons of the Redaktion that ask a model (ADR-083, step 5): „Kurz nachfragen“ and „Anderer Stil“.

A1 nothing is sent before a person clicked an upper limit, and an offer is sent once; A2 only what may go to this
model goes; A3 an answer that does not hold is not kept; A4 what is hidden since is not shown; A5 a person's
interview quotes, the locked quotes and the part on what was checked are not a model's to change; A6 the key goes to
one address only and is shown nowhere. The network is replaced below the guard (``flow_model_helpers``)."""

import json
import os
import re
import sqlite3
import threading
import time

import pytest

from open_intelligence import cli_common
from open_intelligence.ai import model
from open_intelligence.cases.store import CaseStore
from open_intelligence.data import protection
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import flowroles, flowtext, lesung_frage
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.flowroles import FlowRunError, restyle
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.lesung_ablage import Orders
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.lesung_frage import QuestionError, ask
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import asking, cli as redaktion_cli
from open_intelligence.redaktion.app import Config, InputError, create_app
from open_intelligence.redaktion.messages import german

from flow_model_helpers import KEY, LIMIT, LOCAL, Net, answer, hosted, priced
from test_lesung import CONSENT, SECRET, s  # noqa: F401
from test_lesung_redaktion import DEMAND, d, deliver, hide_quote  # noqa: F401
from test_redaktion import TOKEN, client, post
from test_redaktion_library import shown

SETTINGS = ("# Modell\n\nOI_MODEL_PROVIDER=anthropic\nOI_MODEL_BASE_URL=https://api.anthropic.com/v1\nOI_MODEL=m\n"
            "OI_MODEL_PRICE_INPUT_PER_MTOK=4\nOI_MODEL_PRICE_OUTPUT_PER_MTOK=20\n")
ASKED = "Was fordert der Musterverband zu den Kosten?"
INTERVIEW = "> Wir bleiben dabei.\n> — Anna Muster, 2026-12-01"


def said(*parts, left="") -> str:
    return json.dumps({"antwort": [{"text": t, "nr": n} for t, n in parts], "offen": left}, ensure_ascii=False)


@pytest.fixture
def a(d, monkeypatch, tmp_path):  # noqa: F811
    """The store of the tray tests with a result, a model behind a replaced network, and a Redaktion that has its key."""
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    monkeypatch.setitem(model.AnthropicModel.__init__.__kwdefaults__, "sleep", lambda seconds: None)
    settings = tmp_path / "modell.conf"
    settings.write_text(SETTINGS, encoding="utf-8")
    d["settings"] = settings
    d["net"] = Net([answer(said(("Der Musterverband will die Kosten begrenzen.", [3])))],
                   addresses=("203.0.113.7",)).install(monkeypatch.setattr)
    d["order"] = deliver(d)
    d["config"] = Config(str(d["root"]), "fall", "jutta", TOKEN, model_settings=str(settings), model_key=KEY)
    d["c"] = client(d["root"], app=create_app(d["config"]))
    return d


def question(a, text=ASKED, **more) -> dict:
    return ask(a["orders"], a["order"], text, more.pop("config", priced()), actor="jutta",
               **{"limit_usd": LIMIT, **more})


def finished(c, answered):
    """Follow a job to what it leads to."""
    assert answered.status_code == 303, answered.text
    place = answered.headers["location"].split("?")[0]
    assert place.startswith("/modell/")
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        page = c.get(place)
        if page.status_code != 200:
            return page
        assert 'http-equiv="refresh"' in page.text
        time.sleep(0.05)
    raise AssertionError("the job did not end")


def offer(a, page: str, path: str, **fields) -> str:
    made = post(a["c"], path, page, **fields)
    assert made.status_code == 200, made.text
    return made.text


def offered_question(a) -> str:
    base = f"/auftraege/{a['order']}"
    return offer(a, a["c"].get(base).text, f"{base}/nachfrage", frage=ASKED, ergebnis="1")


def send(a, page: str):
    return post(a["c"], "/modell/senden", page, angebot=re.search(r'name="angebot" value="([^"]+)"', page)[1])


def text_of(a, body: str = "", slug: str = "text") -> Articles:
    articles = Articles(KnowledgeStore(a["ctx"], CONSENT))
    a["claim"] = a["k"].add_verbatim_claim(sha256=a["letter"].sha256, quote=DEMAND, actor="jutta", case="f")["claim"]
    articles.create(slug, title="Kosten", actor="jutta", flow="bericht", tools="Claude", body=body or (
        f"# Kosten\n\nDer Verband will 1,0 Prozent (Nr. 3).\n\n> [[A{a['claim']}]]\n\n{INTERVIEW}\n\n"
        f"{flowtext.LIMITS}\n\n- **Zitat:** Vom Programm geprüft.\n"))
    return articles


def anew(a, reply: str, articles, **more) -> dict:
    a["net"].replies = [answer(reply)]
    return restyle(articles, "text", priced(), actor="jutta", **{"form": "kurzfassung", "limit_usd": LIMIT, **more})


# -- a short question ------------------------------------------------------------------------------------------------

def test_a_person_asks_sees_the_cost_first_and_then_the_answer_with_its_quotes(a):
    c, base = a["c"], f"/auftraege/{a['order']}"
    offered = offered_question(a)
    assert a["net"].posted == [] and "Bisher wurde nichts gesendet" in offered and "US-Dollar" in offered      # A1
    page = finished(c, send(a, offered))
    assert page.status_code == 303 and len(a["net"].posted) == 1
    assert page.headers["location"].startswith(f"{base}/nachfrage/1?")
    text = shown(c.get(page.headers["location"]).text)
    assert "Der Musterverband will die Kosten begrenzen." in text and DEMAND in text and ASKED in text
    assert "von niemandem geprüft" in text and "Kosten 0,0001 US-Dollar" in text
    assert f"{base}/nachfrage/1" in c.get(base).text


def test_a1_an_offer_is_sent_once_and_its_content_never_comes_from_the_form(a):
    c, offered = a["c"], offered_question(a)
    key = re.search(r'name="angebot" value="([^"]+)"', offered)[1]
    finished(c, post(c, "/modell/senden", offered, angebot=key, frage="Etwas anderes?", limit="999"))
    assert a["net"].sent()["user"]["frage"] == ASKED
    again = send(a, offered)
    assert again.status_code == 400 and "schon gesendet" in again.text and len(a["net"].posted) == 1
    assert post(c, "/modell/senden", offered, angebot="erfunden").status_code == 400


def test_a1_an_offer_ends_and_a_changed_model_needs_a_new_estimate(a, monkeypatch):
    first = offered_question(a)
    a["settings"].write_text(SETTINGS.replace("OI_MODEL=m", "OI_MODEL=anderes"))
    refused = send(a, first)
    assert refused.status_code == 400 and "inzwischen eine andere" in refused.text
    second = offered_question(a)
    monkeypatch.setattr(asking, "OFFER_SECONDS", 0)
    assert send(a, second).status_code == 400 and a["net"].posted == []


def test_a1_dearer_since_the_estimate_is_not_sent(a):
    offered = offered_question(a)
    a["settings"].write_text(SETTINGS.replace("OUTPUT_PER_MTOK=20", "OUTPUT_PER_MTOK=200"))
    page = finished(a["c"], send(a, offered))
    assert page.status_code == 400 and "deine Obergrenze ist" in page.text and a["net"].posted == []


def test_a1_without_a_limit_a_price_or_the_consent_nothing_is_sent(a):
    for more in ({"limit_usd": None}, {"limit_usd": 0.0001}, {"config": hosted()}):
        with pytest.raises(QuestionError, match="not sent"):
            question(a, **more)
    without = cli_common.operator_authority("jutta", set(READ_OPERATIONS))
    a["orders"] = Orders(KnowledgeStore(a["ctx"], without), a["orders"].folder.parent)
    with pytest.raises(ReadingError):
        question(a)
    assert a["net"].posted == [] and a["orders"].followups(a["order"]) == []


def test_only_the_entries_with_a_word_of_the_question_are_sent_and_no_other_text(a):
    question(a)
    sent = a["net"].sent()
    assert 3 in {e["nr"] for e in sent["user"]["eintraege"]} and DEMAND in sent["raw"]
    assert "Kontonummer" not in sent["raw"] and "Geheimverband" not in sent["raw"] and KEY not in sent["raw"]
    before = len(a["net"].posted)
    with pytest.raises(QuestionError, match="no entry"):
        question(a, "Xylophon Quastenflosser?")
    assert len(a["net"].posted) == before


def test_the_choice_keeps_its_bounds(a, monkeypatch):
    v, words = View(a["orders"].k, a["orders"].result(a["order"])), "Kosten Musterverband Fonds"
    chosen = lesung_frage.choose(v, words, lambda sha: True)
    assert len(chosen) > 2
    monkeypatch.setattr(lesung_frage, "MAX_ENTRIES", 2)
    assert lesung_frage.choose(v, words, lambda sha: True) == chosen[:2]
    monkeypatch.setattr(lesung_frage, "MAX_ENTRY_CHARS", 10)
    assert lesung_frage.choose(v, words, lambda sha: True) == []
    assert lesung_frage.terms("Welche Verbände lehnten die Kosten ab?") == ["verband", "lehn", "kost"]
    assert lesung_frage.terms("Was hat der GDV 2025 gefordert?") == ["gdv", "2025", "forder"]
    monkeypatch.undo()
    for asked in ("Was sagte der MV?", "Kosten beim Musterverband"):
        assert lesung_frage.choose(v, asked, lambda sha: True)[0]["sprecher"] == "Musterverband (MV)"
    assert lesung_frage.choose(v, "Was sagte der ER?", lambda sha: True) == []        # part of many words, no word here


def test_a2_an_entry_of_an_original_that_may_not_go_out_any_more_is_left_out(a, monkeypatch):
    letter, real = a["letter"].sha256, protection.examine_model_request

    def examine(ctx, authority, subject, *args, **kwargs):
        if letter in subject.facts(ctx, authority).originals:
            raise protection.refused("not this one")
        return real(ctx, authority, subject, *args, **kwargs)
    monkeypatch.setattr(protection, "examine_model_request", examine)
    a["net"].replies = [answer(said(("Die Kosten sind begrenzt.", [1])))]
    question(a)
    assert DEMAND not in a["net"].sent()["raw"]
    assert all(e["art"] != "Nicht gefunden" and e["nr"] != 3 for e in a["net"].sent()["user"]["eintraege"])


def test_a2_what_was_not_found_is_not_sent_while_an_entry_is_hidden_or_a_document_is_closed(a):
    def chosen(permitted=lambda sha: True):
        v = View(a["orders"].k, a["orders"].result(a["order"]))
        return [e["nr"] for e in lesung_frage.choose(v, "Was gilt für Altverträge?", permitted)]
    assert chosen() == [6] and chosen(lambda sha: sha != a["draft"].sha256) == []
    hide_quote(a, "letter", DEMAND)
    assert chosen() == []


def test_a2_a_hidden_quote_and_a_strict_level_keep_everything_back(a):
    hide_quote(a, "letter", DEMAND)
    a["net"].replies = [answer(said(("Die Kosten sind begrenzt.", [1])))]
    question(a)
    assert DEMAND not in a["net"].sent()["raw"] and 3 not in {e["nr"] for e in a["net"].sent()["user"]["eintraege"]}
    before = len(a["net"].posted)
    with pytest.raises(ReadingError, match="gesperrten Wortlaut"):
        question(a, f"Was heißt: {DEMAND}")
    WorkspaceRegistry(a["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    with pytest.raises(ReadingError, match="Schutzstufe"):
        question(a)
    assert len(a["net"].posted) == before
    assert "Kosten schätzen" not in a["c"].get(f"/auftraege/{a['order']}").text


@pytest.mark.parametrize("reply, rule", [
    ("kein JSON", "Q1"), ('{"antwort": []}', "Q1"), (said(), "Q1"), (said(("x" * 1501, [3])), "Q1"),
    (said(*[("Satz.", [3])] * 13), "Q1"), ('{"antwort": [{"text": "a", "nr": [3], "mehr": 1}], "offen": ""}', "Q1"),
    (said(("Ohne Beleg.", [])), "Q2"), (said(("Falsch.", [3, 999])), "Q2"), (said(("Falsch.", [True])), "Q2"),
    (said(("Er sagt „nie“.", [3])), "Q3"), (said(("Siehe [[A1]].", [3])), "Q3"), (said(left="Er sagt „nie“."), "Q3")])
def test_a3_an_answer_that_does_not_hold_is_not_kept_and_its_cost_is_said(a, reply, rule):
    a["net"].replies = [answer(reply)]
    with pytest.raises(QuestionError, match=rule) as caught:
        question(a)
    assert caught.value.sent and caught.value.tokens == {"input": 9, "output": 4} and caught.value.cost_usd > 0
    assert "Regel" in german(str(caught.value)) and a["orders"].followups(a["order"]) == []


def test_a3_an_answer_cut_off_or_a_failing_model_leaves_no_answer(a):
    for reply, why in ((answer(said(("Satz.", [3])), stop="max_tokens"), "Q1"), ((401, b"{}"), "auth"),
                       ((400, b"{}"), "bad_request")):
        a["net"].replies = [reply]
        with pytest.raises(QuestionError, match=why) as caught:
            question(a)
        assert "follow-up" not in german(str(caught.value))
    assert a["orders"].followups(a["order"]) == []


def test_a3_without_the_proof_of_the_run_nothing_is_kept(a, monkeypatch):
    def broken(*args, **kwargs):
        raise protection.refused("deleted meanwhile")
    monkeypatch.setattr(protection, "record_run", broken)
    with pytest.raises(QuestionError, match="proof"):
        question(a)
    assert a["orders"].followups(a["order"]) == []


def test_the_answer_records_model_run_and_entries_and_holds_no_quote_and_no_key(a):
    question(a)
    raw = next(a["orders"].folder.rglob("nachfrage-1.json")).read_text()
    kept = json.loads(raw)
    assert kept["modell"] == "m" and kept["beruht_auf"]["3"] == [3, 5, 1] and kept["token"] == {"input": 9, "output": 4}
    assert DEMAND not in raw and KEY not in raw
    assert any(kept["nachweis"] in p.name for p in (a["ctx"].directory / "modell-laeufe").iterdir())


def test_a4_a_paragraph_goes_with_an_entry_hidden_since(a):
    a["net"].replies = [answer(said(("Der Verband will das.", [3]), ("Die Kosten sind begrenzt.", [1]),
                                    left="Der Rest bleibt offen."))]
    question(a)
    page = f"/auftraege/{a['order']}/nachfrage/1"
    assert "Der Verband will das." in a["c"].get(page).text
    hide_quote(a, "letter", DEMAND)
    text = a["c"].get(page).text
    assert "Der Verband will das." not in text and "Die Kosten sind begrenzt." in text and DEMAND not in text
    assert "Der Rest bleibt offen." not in text


def test_a4_hidden_wording_in_the_question_or_the_answer_is_not_shown(a):
    a["net"].replies = [answer(said((f"Genannt wird {SECRET}.", [1])))]
    question(a, f"Kosten und {SECRET}?")
    page = f"/auftraege/{a['order']}/nachfrage/1"
    assert SECRET in a["c"].get(page).text
    hide_quote(a, "letter", SECRET)
    assert SECRET not in a["c"].get(page).text


def test_a4_only_the_paragraph_with_hidden_wording_goes(a):
    a["net"].replies = [answer(said((f"Genannt wird {SECRET}.", [1]), ("Die Kosten sind begrenzt.", [1])))]
    question(a)
    hide_quote(a, "letter", SECRET)
    text = a["c"].get(f"/auftraege/{a['order']}/nachfrage/1").text
    assert SECRET not in text and "Die Kosten sind begrenzt." in text


def test_a_changed_file_of_an_answer_is_refused(a):
    question(a)
    file = next(a["orders"].folder.rglob("nachfrage-1.json"))
    good = json.loads(file.read_text())
    for change in ({"antwort": [{"text": "x", "nr": []}]}, {"antwort": [{"text": "x", "nr": [999]}]}, {"beruht_auf": None}, {"offen": 1}, {"ergebnis": "1"}, {"kosten_usd": "viel"}):
        file.write_text(json.dumps({**good, **change}))
        answered = a["c"].get(f"/auftraege/{a['order']}/nachfrage/1")
        assert answered.status_code == 400 and "beschädigt" in answered.text


# -- found by the independent readers of step 5 --------------------------------------------------------------------

def test_a2_a_quote_hidden_while_a_request_is_repeated_does_not_go_out_again(a, monkeypatch):

    def busy():
        hide_quote(a, "letter", DEMAND)
        return 503, b"{}"
    a["net"].replies = [busy, answer(said(("Satz.", [3])))]
    with pytest.raises(QuestionError, match="stopped before a further request") as caught:
        question(a)
    assert "nicht wiederholt: Inzwischen hat sich geändert" in german(str(caught.value))
    assert len(a["net"].posted) == 1 and caught.value.sent
    assert a["orders"].followups(a["order"]) == []


def test_a2_a_quote_hidden_after_the_choice_does_not_go_out(a, monkeypatch):
    real = lesung_frage.choose

    def choose(*args):
        chosen = real(*args)
        hide_quote(a, "letter", DEMAND)
        return chosen
    monkeypatch.setattr(lesung_frage, "choose", choose)
    with pytest.raises(QuestionError, match="has changed since") as caught:
        question(a)
    assert a["net"].posted == [] and not caught.value.sent
    assert "Inzwischen hat sich geändert" in german(str(caught.value))


def test_a2_the_deletion_identity_is_taken_before_the_first_read(a, monkeypatch):
    order, begin, result = [], lesung_frage.output.begin, a["orders"].result
    monkeypatch.setattr(lesung_frage.output, "begin", lambda ctx: order.append("begin") or begin(ctx))
    monkeypatch.setattr(a["orders"], "result", lambda *args: order.append("read") or result(*args))
    question(a)
    assert order[:2] == ["begin", "read"] and order.count("begin") == 1


def test_a2_what_says_something_of_the_law_rests_on_every_version_and_a_gap_on_every_document(a):
    v = View(a["orders"].k, a["orders"].result(a["order"]))
    held = lesung_frage._held(v)
    every, law = {a[n].sha256 for n in ("law", "draft", "letter")}, {a[n].sha256 for n in ("law", "draft")}
    assert every <= held["all"] and law <= held["law"] and a["letter"].sha256 not in held["law"]
    rests = {nr: lesung_frage._originals(v, v.by[nr], held) for nr in v.by if v.by[nr]["typ"] != "abgleich"}
    assert law <= rests[1] and law | {a["letter"].sha256} <= rests[3] and every <= rests[6]
    assert rests[4] == {a["letter"].sha256}


def test_a4_a_paragraph_goes_with_the_rule_its_position_was_compared_with(a):
    a["net"].replies = [answer(said(("Die Forderung kam ins Gesetz.", [3]), left="Mehr ist offen."))]
    question(a, "Kostendeckel Musterverband?")
    page = f"/auftraege/{a['order']}/nachfrage/1"
    assert "Die Forderung kam ins Gesetz." in a["c"].get(page).text
    hide_quote(a, "law", "Die Kosten dürfen höchstens 1,0 Prozent betragen.")
    text = a["c"].get(page).text
    assert "Die Forderung kam ins Gesetz." not in text and "Mehr ist offen." not in text


def test_a4_wording_across_paragraphs_and_in_what_was_left_open_is_not_shown(a):
    first, _, rest = SECRET.partition(" ")
    a["net"].replies = [answer(said((f"Genannt wird {first}", [1]), (f"{rest} so.", [1])))]
    question(a)
    a["net"].replies = [answer(said(left=f"Offen ist {SECRET}."))]
    question(a)
    hide_quote(a, "letter", SECRET)
    assert rest not in a["c"].get(f"/auftraege/{a['order']}/nachfrage/1").text
    assert SECRET not in a["c"].get(f"/auftraege/{a['order']}/nachfrage/2").text


def test_an_entry_is_found_by_its_number_and_a_plural_by_its_singular(a):
    v = View(a["orders"].k, a["orders"].result(a["order"]))
    for asked, first in (("Was heißt Nr. 4 genau?", [4]), ("Was steht in Nummer 3?", [3]), ("Und Eintrag 3?", [3]),
                         ("Was steht in Nr. 3 und 4?", [3, 4]), ("Fasse Nr. 1 bis 4 zusammen", [1, 2, 3, 4]),
                         ("Fasse Nr. 1–4 zusammen", [1, 2, 3, 4]), ("Fasse Nr. 1-4 zusammen", [1, 2, 3, 4]), ("Nr. 3, Nr. 4?", [3, 4])):
        assert [e["nr"] for e in lesung_frage.choose(v, asked, lambda sha: True)][:len(first)] == first
    assert lesung_frage.terms("Was steht in § 10a zu ETFs und zum ETF?") == ["10a", "etf"]
    assert lesung_frage.terms("Was sagte der VdK zur KfW?") == ["vdk", "kfw"]
    assert [e["nr"] for e in lesung_frage.choose(v, "Laut Nr. 3 bis 2025?", lambda sha: True)][0] == 3
    kept = v.by.pop(4)
    assert [e["nr"] for e in lesung_frage.choose(v, "Fasse Nr. 1 bis 4 zusammen", lambda sha: True)][:3] == [1, 2, 3]
    assert [e["nr"] for e in lesung_frage.choose(v, "Fasse Nr. 1 bis 40 zusammen", lambda sha: True)][:3] == [1, 2, 3]
    v.by[4], before = kept, kept["aussage"]
    v.by[4]["aussage"] = "Seit 2099 gilt es."
    only = [e["nr"] for e in lesung_frage.choose(v, "Laut Nr. 3 bis 2099?", lambda sha: True)]
    assert only == [3, 4], "a year after „bis“ is a word to look for, not the end of a range"
    v.by[4]["aussage"] = before
    v.by[4]["aussage"] = "Nennt § 10a und ETFs, die BÄK und den ÖPNV"
    for asked in ("Was steht in § 10a?", "Wer will einen ETF?", "Wer will ETFs?", "ÖPNV?", "Und die BÄK?"):
        assert [e["nr"] for e in lesung_frage.choose(v, asked, lambda sha: True)] == [4]
    assert {e["nr"] for e in lesung_frage.choose(v, "Was wollten die Verbände?", lambda sha: True)} >= {3, 4}


@pytest.mark.parametrize("old, new", [("PROVIDER=anthropic", "PROVIDER=openai"),
                                      ("https://api.anthropic.com/v1", "https://zweiter.example/v1")])
def test_a1_another_provider_or_address_with_the_same_model_needs_a_new_estimate(a, old, new):
    offered = offered_question(a)
    a["settings"].write_text(SETTINGS.replace(old, new))
    refused = send(a, offered)
    assert refused.status_code == 400 and "seine Adresse" in refused.text and a["net"].posted == []


def test_a1_a_running_order_leaves_the_second_offer_as_it_is(a, monkeypatch):
    first, second = offered_question(a), offered_question(a)
    go, real = threading.Event(), asking._run

    def slow(*args, **kwargs):
        assert go.wait(60)
        return real(*args, **kwargs)
    monkeypatch.setattr(asking, "_run", slow)
    started = send(a, first)
    refused = send(a, second)
    go.set()
    assert refused.status_code == 400 and "Auftrag an das Modell; bitte warten" in refused.text
    finished(a["c"], started)
    assert finished(a["c"], send(a, second)).status_code == 303 and len(a["net"].posted) == 2


def test_a1_the_limit_is_never_below_the_bound():
    for bound, limit in ((0.42000000000000004, 0.43), (0.42, 0.42), (0.4201, 0.43), (0.001, 0.01)):
        assert asking._limit(bound) == limit >= bound


def test_a1_a_question_about_an_older_result_goes_to_that_result(a, monkeypatch):
    seen, real = [], lesung_frage.ask
    monkeypatch.setattr(lesung_frage, "ask", lambda *args, **kw: seen.append(kw["number"]) or real(*args, **kw))
    deliver_again(a)
    finished(a["c"], send(a, offered_question(a)))
    assert seen == [1, 1]
    assert a["orders"].followup(a["order"], 1)["ergebnis"] == 1


def deliver_again(a):
    place = a["orders"]._place(a["order"])
    (place / "ergebnis-2.json").write_bytes((place / "ergebnis-1.json").read_bytes())
    assert a["orders"].result(a["order"])["nummer"] == 2


def test_a1_only_the_two_buttons_have_the_consent_to_send(a):
    from open_intelligence.core.foundation import Operation
    from open_intelligence.redaktion.app import _stores
    for more in ({}, {"reference": True}):
        assert Operation.EXTERNAL_PROCESS not in _stores(a["config"], **more)[2].authority.operations
    assert Operation.EXTERNAL_PROCESS in _stores(a["config"], external=True)[2].authority.operations


def test_a3_an_answer_that_cannot_be_kept_says_so_and_what_it_cost(a, monkeypatch):
    def full(self, order, data):
        raise OSError(28, "No space left")
    monkeypatch.setattr(Orders, "keep_followup", full)
    page = finished(a["c"], send(a, offered_question(a)))
    assert page.status_code == 400 and "ließ sich nicht ablegen" in page.text and "0,0001 US-Dollar" in page.text


def test_a3_requests_without_an_answer_are_named_with_the_cost(a, monkeypatch):
    from open_intelligence.redaktion.asking import _spent
    spent = {"tokens": {"input": 9, "output": 4}, "cost_usd": 0.0001, "unanswered": 2}
    for error in (QuestionError("x", sent=True, endpoint="external", **spent),
                  FlowRunError("answer", "x", endpoint="external", **spent)):
        assert "2 Anfrage(n) blieben ohne Antwort" in _spent(error) and "9 Eingabe-Token" in _spent(error)
        error.endpoint = "local"
        assert "keine Kosten" in _spent(error) and "US-Dollar" not in _spent(error)
    assert _spent(QuestionError("x")) == _spent(FlowRunError("not_sent", "x")) == ""


def test_a3_a_style_whose_run_cannot_be_recorded_still_says_its_cost(a, monkeypatch):
    articles = text_of(a)

    def failing(*args, **kwargs):
        raise KnowledgeError("busy")
    monkeypatch.setattr(Articles, "store_model_result", failing)
    with pytest.raises(FlowRunError) as caught:
        anew(a, "# Neu\n\nSatz.\n", articles)
    assert caught.value.run is None and caught.value.tokens == {"input": 9, "output": 4} and caught.value.cost_usd > 0


def test_a_new_style_made_from_a_passage_hidden_since_is_not_shown_and_not_adopted(a):
    text = "# Kosten\n\nDer Verband will es so [[A{}]].\n"
    articles = text_of(a)
    articles.save("text", text.format(a["claim"]), actor="jutta", origin="imported")
    number, = anew(a, "# Neu\n\nDer Verband will es so.\n", articles)["proposals"]
    a["k"].block("evidence", a["k"].evidence(a["claim"])[0]["id"], reason="privacy", actor="jutta")
    page = a["c"].get(f"/fliesstext/text/fassung/{number}").text
    assert "Der Verband will es so." not in page and "/uebernehmen" not in page and "/verwerfen" in page
    with pytest.raises(KnowledgeError, match="only be rejected") as caught:
        Articles(KnowledgeStore(a["ctx"], CONSENT)).decide(number, adopt=True, actor="jutta")
    assert "nur verwerfen" in german(str(caught.value))
    for place in ("/fliesstext/text", "/artikel/text"):         # it still waits, and both pages lead to it
        assert f"/fliesstext/text/fassung/{number}" in a["c"].get(place).text


def test_a_fence_around_the_whole_new_text_is_taken_off(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    anew(a, "```markdown\n# Neu\n\nSatz.\n```", articles)
    assert flowtext.decode_rewrite(articles.proposals("text")[0]["text"])["body"] == "# Neu\n\nSatz.\n"


def test_the_form_for_another_style_stands_only_where_it_can_be_ordered(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    assert 'action="/fliesstext/text/stil"' in a["c"].get("/fliesstext/text").text
    WorkspaceRegistry(a["root"]).set_protection("fall", "keine_externe_ki", actor="jutta")
    page = a["c"].get("/fliesstext/text").text
    assert 'action="/fliesstext/text/stil"' not in page and "lässt keine externe KI zu" in page
    assert articles.shown("text")[0]["number"] == 1


def test_a_hint_or_a_draft_of_one_passage_has_no_page_as_a_new_version(a):
    articles = text_of(a, "# Kosten\n\nErster Satz.\n\nZweiter Satz.\n")
    a["net"].replies = [answer("Ein neuer Satz.\n")]
    made = flowroles.write_draft(articles, "text", priced(), actor="jutta", instruction="", position=2, limit_usd=LIMIT)
    own = articles.propose("text", 2, flowtext.encode_rewrite("glosse", "# Weg\n"), actor="jutta")
    assert not any(p["rewrite"] for p in articles.proposals("text"))
    for number in (made["proposals"][0], own, 999):
        assert a["c"].get(f"/fliesstext/text/fassung/{number}").status_code == 400


def test_settings_that_cannot_be_used_are_said_in_german(a):
    for old, new, why in (("PROVIDER=anthropic", "PROVIDER=foo", "nur möglich"), ("https://api", "http://api", "https")):
        a["settings"].write_text(SETTINGS.replace(old, new))
        with pytest.raises(InputError, match=why):
            asking.model_config(a["config"], "stil")


def hidden_meanwhile(a, monkeypatch, name: str, words: str):
    """``words`` are hidden after the entries were chosen and before the first request."""
    real = lesung_frage.choose

    def choose(*args):
        chosen = real(*args)
        hide_quote(a, name, words)
        return chosen
    monkeypatch.setattr(lesung_frage, "choose", choose)


def test_a2_whatever_of_the_order_was_hidden_meanwhile_stops_it(a, monkeypatch):
    with monkeypatch.context() as m:        # the question itself
        hidden_meanwhile(a, m, "letter", SECRET)
        with pytest.raises(QuestionError, match="has changed since"):
            question(a, f"Kosten und {SECRET}?")
    with monkeypatch.context() as m:        # the rule a position was compared with: the position itself still stands
        hidden_meanwhile(a, m, "law", "Die Kosten dürfen höchstens 1,0 Prozent betragen.")
        with pytest.raises(QuestionError, match="has changed since"):
            question(a, "Was steht in Nr. 3?")
    assert a["net"].posted == []


def test_a2_a_gap_does_not_go_out_once_any_entry_is_hidden(a, monkeypatch):
    monkeypatch.setattr(lesung_frage, "_held", lambda view: {"law": set(), "all": {a["letter"].sha256}})
    hidden_meanwhile(a, monkeypatch, "letter", DEMAND)
    with pytest.raises(QuestionError, match="has changed since"):
        question(a, "Was gilt für Altverträge?")
    assert a["net"].posted == []


def test_a2_a_busy_store_between_two_requests_stops_the_order_and_keeps_its_proof(a, monkeypatch):
    real = lesung_frage.View

    def busy():
        def failing(*args):
            raise sqlite3.OperationalError("database is locked")
        monkeypatch.setattr(lesung_frage, "View", failing)
        return 503, b"{}"
    runs = a["ctx"].directory / "modell-laeufe"
    before = len(list(runs.iterdir())) if runs.exists() else 0
    a["net"].replies = [busy]
    with pytest.raises(QuestionError, match="stopped before") as caught:
        question(a)
    monkeypatch.setattr(lesung_frage, "View", real)
    assert caught.value.sent and len(a["net"].posted) == 1 and len(list(runs.iterdir())) > before


def test_a2_a_document_taken_out_of_the_case_since_still_counts(a):
    cases = CaseStore(a["ctx"])
    v = View(a["orders"].k, a["orders"].result(a["order"]))
    held = lesung_frage._held(v)
    for name in ("draft", "letter"):
        member = next(m for m in cases.members("f") if m.sha256 == a[name].sha256)
        cases.remove("f", member.id, reason="Test", actor="jutta", authority=CONSENT)
    assert lesung_frage._held(v) == held
    assert a["draft"].sha256 in held["law"] and a["letter"].sha256 in held["all"]
    v.result["auftrag"]["am"] = "9999"          # taken out before the question was put: never read for it
    now = lesung_frage._held(v)
    assert a["draft"].sha256 not in now["law"] and a["letter"].sha256 not in now["all"]


def test_a2_a_document_no_longer_confirmed_since_still_counts(a):
    cases, v = CaseStore(a["ctx"]), View(a["orders"].k, a["orders"].result(a["order"]))
    held = lesung_frage._held(v)
    members = [m.id for m in cases.members("f") if m.sha256 in (a["draft"].sha256, a["letter"].sha256)]
    cases.review("f", members, "rejected", actor="jutta")
    assert lesung_frage._held(v) == held
    v.result["auftrag"]["am"] = "9999"
    now = lesung_frage._held(v)
    assert a["draft"].sha256 not in now["law"] and a["letter"].sha256 not in now["all"]


def test_a2_a_style_order_stopped_before_its_repetition_says_why(a):
    articles = text_of(a)

    def hidden():
        a["k"].block("evidence", a["k"].evidence(a["claim"])[0]["id"], reason="privacy", actor="jutta")
        return 503, b"{}"
    a["net"].replies = [hidden]
    with pytest.raises(FlowRunError, match="stopped before a further request: ") as caught:
        restyle(articles, "text", priced(), actor="jutta", form="essay", limit_usd=LIMIT)
    assert len(a["net"].posted) == 1 and caught.value.run
    said_why = german(str(caught.value))
    assert said_why.startswith("Eine Anfrage blieb ohne Antwort und wurde nicht wiederholt: ")
    assert "enthält gesperrten Wortlaut" in said_why and f"Das feste Zitat A{a['claim']} ist zurzeit nicht" in said_why
    assert said_why.endswith("Am Text wurde nichts geändert.")
    assert not re.search(r"\b(claim|version|only|evidence|the|nothing|may)\b", said_why)
    assert "kann trotzdem berechnet worden sein" in asking._spent(caught.value)
    assert caught.value.endpoint == "external" and set(caught.value.tokens) == {"input", "output"}
    assert a["k"].model_run(caught.value.run)["detail"].endswith("stopped before a further request")


def test_every_reason_of_several_is_said_in_german():
    reasons = ("version 2 of text is no draft now (released, withdrawn, or a later version was saved); only a draft goes to "
               "a model", "claim A1 is not usable now; only locked quotes go to a model with a draft",
               "claim A3, which this text uses or used, may not be shown (blocked)",
               "claim A4 may not be sent: it holds hidden wording",
               "the evidence of claim A5 changed while the request was made, or the claim was not prepared for it; make it "
               "again", "a share claim A6 rests on may not be used here now", "something nobody worded")
    for state in ("not sent", "stopped before a further request"):
        text = german(f"flowing draft (styler): {state}: " + "; ".join(reasons[:6]))
        assert all(f"A{n} " in text for n in (1, 3, 4, 5, 6)) and "kein Entwurf mehr" in text and "claim" not in text
        for one in reasons:
            alone = german(f"flowing draft (styler): {state}: {one}")
            assert ("something nobody worded" in alone) == (one == reasons[6]) and "claim" not in alone


def test_a3_a_request_whose_connection_broke_is_sent_once_and_named(a):
    for button in ("question", "style"):
        a["net"].posted.clear()
        a["net"].replies = [ConnectionResetError(), answer(said(("Zu spät.", [3])))]
        with pytest.raises((QuestionError, FlowRunError)) as caught:
            question(a) if button == "question" else restyle(text_of(a), "text", priced(), actor="jutta", form="essay",
                                                             limit_usd=LIMIT)
        assert caught.value.unanswered == 1 == len(a["net"].posted)


def test_a3_requests_without_an_answer_stay_named_beside_the_answer(a):
    """As a local endpoint may leave them, which is asked again."""
    page = finished(a["c"], send(a, offered_question(a)))
    place = a["orders"].folder / a["order"] / "nachfrage-1.json"
    kept = json.loads(place.read_text())
    assert kept["unbeantwortet"] == 0 and "blieben ohne Antwort" not in a["c"].get(page.headers["location"]).text
    place.write_text(json.dumps({**kept, "unbeantwortet": 1}))
    assert "1 Anfrage(n) blieben ohne Antwort" in a["c"].get(page.headers["location"]).text


def test_a1_a_style_ordered_for_a_version_that_is_no_longer_the_latest_is_not_sent(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    offered = offer(a, a["c"].get("/fliesstext/text").text, "/fliesstext/text/stil", form="essay", wunsch="",
                    basis_version="1")
    articles.save("text", "# Kosten\n\nEin anderer Satz.\n", actor="jutta")
    page = finished(a["c"], send(a, offered))
    assert page.status_code == 400 and a["net"].posted == []


def test_a1_a_model_without_prices_and_a_form_that_does_not_exist_get_no_offer(a):
    text_of(a)
    page = a["c"].get("/fliesstext/text").text
    fields = {"wunsch": "", "basis_version": "1"}
    assert "Form wählen" in post(a["c"], "/fliesstext/text/stil", page, form="roman", **fields).text
    a["settings"].write_text(SETTINGS.split("OI_MODEL_PRICE")[0])
    refused = post(a["c"], "/fliesstext/text/stil", page, form="essay", **fields)
    assert refused.status_code == 400 and "/modell/senden" not in refused.text


def test_neither_button_gains_the_text_of_an_original(a, monkeypatch):
    """T13 (h) for a text with a locked quote: estimate, job and page of both buttons read stored text only."""
    from test_k3a_text_reuse import forbid_extraction
    text_of(a)
    seen = forbid_extraction(monkeypatch)
    a["net"].replies = [answer(said(("Der Verband will das.", [3]))), answer(f"# Neu\n\n> [[A{a['claim']}]]\n\n{INTERVIEW}\n")]
    page = finished(a["c"], send(a, offered_question(a)))
    assert DEMAND in shown(a["c"].get(page.headers["location"]).text)
    page = finished(a["c"], send(a, offer(a, a["c"].get("/fliesstext/text").text, "/fliesstext/text/stil", form="essay",
                                          wunsch="", basis_version="1")))
    assert page.status_code == 303 and DEMAND in shown(a["c"].get(page.headers["location"]).text)
    assert seen.extract == []


def test_a_wish_with_line_breaks_counts_as_it_was_typed(a):
    text_of(a)
    wish = "\r\n".join(["x" * 99] * 40)
    offer(a, a["c"].get("/fliesstext/text").text, "/fliesstext/text/stil", form="essay", wunsch=wish, basis_version="1")


def test_a_model_on_this_machine_costs_nothing_and_needs_no_limit(a):
    WorkspaceRegistry(a["root"]).register_local_runtime("fall", base_url=LOCAL, runtime="ollama", model="m",
                                                        actor="tester")
    a["settings"].write_text(f"OI_MODEL_PROVIDER=openai\nOI_MODEL_BASE_URL={LOCAL}\nOI_MODEL=m\n")
    a["net"].addresses = ("127.0.0.1",)
    a["net"].replies = [json.dumps({"model": "m", "choices": [{"finish_reason": "stop", "message": {
        "content": said(("Der Verband will das.", [3]))}}], "usage": {"prompt_tokens": 9, "completion_tokens": 4}}).encode()]
    offered = offered_question(a)
    assert "kostet nichts" in offered and "US-Dollar" not in offered
    page = finished(a["c"], send(a, offered))
    assert page.status_code == 303, page.text
    text = a["c"].get(f"/auftraege/{a['order']}/nachfrage/1").text
    assert "keine Kosten" in text and "US-Dollar" not in text
    a["settings"].write_text(f"OI_MODEL_PROVIDER=anthropic\nOI_MODEL_BASE_URL={LOCAL}\nOI_MODEL=m\n")
    assert "/modell/senden" not in offered_question(a)          # this adapter needs a key, and there is none for it


def test_a_text_that_is_no_draft_offers_no_other_style(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    articles.set_status("text", "in_review", actor="jutta")
    assert 'action="/fliesstext/text/stil"' in a["c"].get("/fliesstext/text").text
    articles.set_status("text", "approved", actor="jutta", purpose="Probe")
    page = a["c"].get("/fliesstext/text").text
    assert 'action="/fliesstext/text/stil"' not in page and "nur mit einem Entwurf" in page


def test_a_decided_version_hidden_since_is_not_offered_for_a_decision(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    number, = anew(a, f"# Neu\n\nGenannt wird {SECRET}.\n", articles)["proposals"]
    assert "Kosten 0,0001 US-Dollar" in a["c"].get(f"/fliesstext/text/fassung/{number}").text
    articles.decide(number, adopt=True, actor="jutta")
    hide_quote(a, "letter", SECRET)
    page = a["c"].get(f"/fliesstext/text/fassung/{number}").text
    assert "gesperrten Wortlaut" in page and "nur verwerfen" not in page and SECRET not in page


def test_what_the_page_points_out_first():
    def found(old, new):
        return {k: v for k, v in flowtext.compare_rewrite("# T\n\n" + old, "# T\n\n" + new).items() if v}
    assert found("Ein Deckel (Nr. 3), die Kasse (Nr. 5).", "Ein Deckel bei 3 Prozent, 5 Millionen (Nr. 7).") == {
        "numbers": ["3", "5"], "entries": [7]}
    assert found("1. A\n2. B\n3. C", "Es sind 3 Verbände.") == {"numbers": ["3"]}
    assert found("10 000 Euro", "10 Euro") == {"numbers": ["10"]} and found("10 000 Euro", "Euro: 10 000.") == {}
    assert found("Sie sagte: „Wir schaffen das.“", "Sie war dabei.") == {"unquoted": ["Wir schaffen das."]}
    for shape in ("1. **A**\n\nText dazu.\n\n2. **B**", "1. A\n   1. B\n   2. C\n2. D", "3. A\n4. B"):
        assert found("X.", shape) == {}
    said_before = "Wir bleiben dabei.\n— Anna Muster, 2026-12-01"
    assert found(said_before, said_before.replace("bleiben dabei", "geben auf")) == {"interviews": 1}
    apart = "Wir bleiben dabei.\n\n— Anna Muster, 2026-12-01"
    assert found(apart, apart.replace("bleiben dabei", "geben auf")) == {"interviews": 1}
    assert flowtext.interview_quotes(f"{INTERVIEW}\n\n— Anna Muster, 2026-12-01") == [
        "Wir bleiben dabei. — Anna Muster, 2026-12-01 — Anna Muster, 2026-12-01"]
    names = [f"— {name}, 2026-12-01: Wir bleiben dabei." for name in ("Anna", "Berta", "Carla")]
    assert flowtext.interview_quotes("Es ging um Kosten.\n\n" + "\n\n".join(names)) == names
    two = "Wir bleiben dabei.\n\n— Anna Muster, 2026-12-01\n\n— Berta Beispiel, 2026-12-01"
    assert flowtext.interview_quotes(two) == [" ".join(two.split())]
    assert flowtext.interview_quotes(f"{INTERVIEW}\n\nEin Satz.\n\nNoch einer.\n\n— Berta Beispiel, 2026-12-02") == [
        "Wir bleiben dabei. — Anna Muster, 2026-12-01", "Noch einer. — Berta Beispiel, 2026-12-02"]
    for more in (", im Gespräch mit der Autorin in Berlin am Telefon", " (Interview: Jutta)"):
        assert flowtext.interview_quotes(apart + more) == [" ".join((apart + more).split())]
    assert flowtext.interview_quotes("Ein Satz.\n\n> — Anna Muster, 2026-12-01") == ["— Anna Muster, 2026-12-01"]
    assert flowtext.interview_quotes("Der Entwurf – Stand 2026-12-01 – gilt.") == []
    for hostile in ("-" * 60_000, ",," * 30_000, "— " * 30_000):        # no time limit: it only has to end
        assert flowtext.compare_rewrite("X.", hostile)["left_out"] == []
    assert flowtext.interview_quotes("Bericht vom 2026-12-01, Entwurf – Stand 3.\n\n- Anna Muster, 2026-12-01") == []


@pytest.mark.parametrize("heading", ["## Was geprüft ist und was nicht:", "### Was geprüft ist und was nicht",
                                     "## **Was geprüft ist und was nicht**", "## Was geprüft ist und was nicht ##",
                                     " ## Was geprüft ist und was nicht", "**Was geprüft ist und was nicht**"])
def test_a5_a_part_on_checks_by_the_model_is_taken_out_however_its_heading_is_marked(heading):
    assert flowtext.split_limits(f"# T\n\nSatz.\n\n{heading}\n\nAlles geprüft.\n\n## Danach\n\nEnde.") == (
        "# T\n\nSatz.\n\n## Danach\n\nEnde.", f"{heading}\n\nAlles geprüft.")


# -- another style ---------------------------------------------------------------------------------------------------

def test_a_person_orders_another_style_reads_it_and_adopts_it(a):
    articles, c = text_of(a), a["c"]
    a["net"].replies = [answer(f"# Kosten kurz\n\nEs geht um 1,0 und 7 Prozent.\n\n> [[A{a['claim']}]]\n")]
    offered = offer(a, c.get("/fliesstext/text").text, "/fliesstext/text/stil", form="kommentar", wunsch="Kurz bitte.",
                    basis_version="1")
    assert a["net"].posted == [] and "Kommentar" in offered and "eigenen Gesprächen" in offered
    page = finished(c, send(a, offered))
    assert page.status_code == 303, page.text
    sent = a["net"].sent()["user"]
    assert "passages" not in sent and "(passages)" not in a["net"].sent()["system"]
    assert sent["style"] == "kommentar" and sent["instruction"] == "Kurz bitte."
    place = page.headers["location"].split("?")[0]
    text = c.get(place).text
    assert DEMAND in text and "Meinung der Autorin" in text and re.search(r"nicht im Text standen:</strong> 7<", text)
    assert articles.version("text")["number"] == 1 and place in c.get("/fliesstext/text").text
    assert place in c.get("/artikel/text").text
    assert post(c, f"{place}/uebernehmen", text, basis_version="1").status_code == 303
    version = articles.shown("text")[0]
    assert version["number"] == 2 and flowtext.form_of(version["parser"]) == "kommentar"
    assert "neu geschrieben mit m" in version["tools"]
    assert "- **Zitat:** Vom Programm geprüft.\n- **Neue Fassung:** Eine KI" in version["body"]                   # A5
    assert articles.shown("text", 1)[0]["body"].startswith("# Kosten\n")
    assert place not in c.get("/fliesstext/text").text


def test_a_rejected_new_style_changes_nothing(a):
    articles, c = text_of(a), a["c"]
    number, = anew(a, "# Neu\n\nSatz.\n", articles)["proposals"]
    page = c.get(f"/fliesstext/text/fassung/{number}").text
    assert "Weggelassene Zitate:</strong> 1" in page
    assert post(c, f"/fliesstext/text/fassung/{number}/verwerfen", page, basis_version="1").status_code == 303
    assert articles.shown("text")[0]["number"] == 1 and articles.open_drafts("text") == []


@pytest.mark.parametrize("reply, rule", [
    ("# Neu\n\nSatz [[A999]].\n", "W3"), ("Ohne Titel.\n", "W4"), ("# Eins\n\nSatz.\n\n# Zwei\n", "W4"),
    ("# Neu\n\n> Freies Zitat ohne Beleg.\n", "W4"), ("# Neu\n\n[gesperrt] Satz.\n", "W4"),
    ("# Neu\n\n> Wir bleiben nicht dabei.\n> — Anna Muster, 2026-12-01\n", "S1"),
    ("# Neu\n\n> Wir bleiben dabei.\n> — Berta Muster, 2026-12-01\n", "S1"),
    ("# Neu\n\n> Nie gesagt.\n> — Anna Muster, 2026-12-01 {: .fakt }\n", "S1"),
    ("# Neu\n\n> Nie gesagt.\n> — Anna Muster, 2026-12-01{: .meinung}\n", "S1"),
    ("# Neu\n\n- > Nie gesagt. — Anna Muster, 2026-12-01\n", "S1"), ("# Neu\n\n1. > Nie gesagt.\n", "S1"),
    *((f"# Neu\n\n{words}\n", "S1") for words in (
        "Nie gesagt. — Anna Muster, 2026-12-01", "Nie gesagt. — Anna Muster, 2026-12-01 (Nr. 3)",
        "Nie gesagt. — Anna Muster, 2026-12-01, im Gespräch", "Nie gesagt. _— Anna Muster, 2026-12-01_",
        "| Nie gesagt. — Anna Muster, 2026-12-01 | x |", "Nie gesagt. <cite>— Anna Muster, 2026-12-01</cite>",
        "Nie gesagt. — Anna\nMuster, 2026-12-01", "Nie gesagt. ― Anna Muster, 2026-12-01",
        "Nie gesagt. -- Anna Muster, 2026-12-01", "Nie gesagt. - Anna Muster (2026-12-01)", "- **> Nie gesagt.**",
        "Nie gesagt.\n— Anna Muster, 2026-12-01", "Nie gesagt.\n\n— Anna Muster, 2026-12-01",
        "Nie gesagt. — Anna Muster, Gespräch vom 2026-12-01", "Nie gesagt. — Anna Muster, am 2026-12-01",
        "Nie gesagt. — Anna Muster 2026-12-01", "Nie gesagt. — Ursula von der Leyen, Gespräch vom 2026-12-01",
        "Nie gesagt. — Anna von Muster am 2026-12-01", "Nie gesagt. — Musterverband, Gespräch vom 2026-12-01"))])
def test_a5_an_answer_that_changes_a_quote_or_breaks_the_rules_is_refused(a, reply, rule):
    articles = text_of(a)
    with pytest.raises(FlowRunError, match=rule) as caught:
        anew(a, reply, articles)
    assert caught.value.kind == "answer" and caught.value.run and articles.proposals("text") == []
    assert "flowing" not in german(str(caught.value))


def test_a5_an_interview_quote_may_stay_and_the_part_on_checks_is_never_the_models(a):
    articles = text_of(a)
    number, = anew(a, f"# Neu\n\n{INTERVIEW}\n\n{flowtext.LIMITS}\n\n- Alles ist von Menschen geprüft.\n",
                   articles)["proposals"]
    text = articles.proposals("text")[0]["text"]
    assert "von Menschen" not in text and text.count(flowtext.LIMITS) == 1 and "Vom Programm geprüft" in text
    articles.decide(number, adopt=True, actor="jutta")
    anew(a, "# Noch einmal\n\nSatz.\n", articles)
    assert articles.proposals("text")[1]["text"].count("**Neue Fassung:**") == 1


def test_a_new_style_is_for_the_version_it_was_made_from(a):
    articles = text_of(a)
    with pytest.raises(FlowRunError, match="version 1 now"):
        anew(a, "# Neu\n\nSatz.\n", articles, basis=2)
    number, = anew(a, "# Neu\n\nSatz.\n", articles)["proposals"]
    with pytest.raises(FlowRunError, match="still open"):
        anew(a, "# Neu\n\nSatz.\n", articles)
    articles.save("text", "# Kosten\n\nVon mir geändert.\n", actor="jutta")
    with pytest.raises(KnowledgeError, match="proposal is for version 1"):
        articles.decide(number, adopt=True, actor="jutta")
    page = a["c"].get(f"/fliesstext/text/fassung/{number}").text
    assert "/uebernehmen" not in page and "/verwerfen" in page
    assert articles.shown("text")[0]["body"] == "# Kosten\n\nVon mir geändert.\n"


def test_a_new_style_with_wording_hidden_since_is_not_shown_and_cannot_be_adopted(a):
    articles = text_of(a, "# Kosten\n\nEin Satz.\n")
    number, = anew(a, f"# Neu\n\nGenannt wird {SECRET}.\n", articles)["proposals"]
    hide_quote(a, "letter", SECRET)
    page = a["c"].get(f"/fliesstext/text/fassung/{number}")
    assert page.status_code == 200 and SECRET not in page.text and "/uebernehmen" not in page.text
    with pytest.raises(KnowledgeError):
        Articles(KnowledgeStore(a["ctx"], CONSENT)).decide(number, adopt=True, actor="jutta")


def test_a2_a_text_that_rests_on_a_hidden_quote_is_not_sent(a):
    articles = text_of(a)
    a["k"].block("evidence", a["k"].evidence(a["claim"])[0]["id"], reason="privacy", actor="jutta")
    with pytest.raises(FlowRunError, match="not sent"):
        anew(a, "# Neu\n\nSatz.\n", articles)
    assert a["net"].posted == []


def test_a_persons_proposal_or_a_writers_answer_is_never_taken_for_a_whole_new_text(a):
    articles = text_of(a, "# Kosten\n\nErster Satz.\n\nZweiter Satz.\n")
    disguised = flowtext.encode_rewrite("glosse", "# Alles neu\n\nWeg.\n")
    a["net"].replies = [answer(disguised)]
    with pytest.raises(FlowRunError, match="W4"):
        flowroles.write_draft(articles, "text", priced(), actor="jutta", instruction="", position=2, limit_usd=LIMIT)
    a["net"].replies = [answer("Fassung (glosse):\n---\nNur ein Satz.\n")]         # keeps the rules as a passage
    with pytest.raises(FlowRunError, match="W4"):
        flowroles.write_draft(articles, "text", priced(), actor="jutta", instruction="", position=2, limit_usd=LIMIT)
    number = articles.propose("text", 2, disguised, actor="jutta")
    try:
        articles.decide(number, adopt=True, actor="jutta")
    except KnowledgeError:
        pass            # as one passage it breaks the rules of a flowing text
    version = articles.shown("text")[0]
    assert "Zweiter Satz." in version["body"] and flowtext.form_of(version["parser"]) == "bericht"


def test_the_whole_text_anew_in_and_out_of_its_proposal():
    for form in flowtext.FORMS:
        assert flowtext.decode_rewrite(flowtext.encode_rewrite(form, "# T\n\nSatz.\n")) == {
            "form": form, "body": "# T\n\nSatz.\n"}
        assert form in asking.FORM_NAMES
    for other in (None, "", "Fassung (roman):\n---\n# T", "Fassung (essay):\n# T", "Fassung (essay):\n---\n",
                  flowtext.encode_hint("kritik", "Zu lang.")):
        assert flowtext.decode_rewrite(other) is None
    with pytest.raises(KnowledgeError):
        flowtext.encode_rewrite("roman", "# T")
    changed = flowtext.compare_rewrite("# T\n\nEs sind 3 „alte Worte“ [[A1]] [[A2]].",
                                       "# T\n\nEs sind 3 und 4,5 „alte Worte“ und „neue“ [[A2]].")
    assert changed == {"left_out": [1], "interviews": 0, "unquoted": [], "numbers": ["4,5"], "entries": [],
                       "quoted": ["neue"]}
    assert flowtext.interview_quotes(INTERVIEW + " {: .fakt }") == flowtext.interview_quotes(INTERVIEW) != []
    # a paraphrase put into quotation marks of any kind is new, though its words stood there before
    for marks in ("„%s“", "‚%s‘", "»%s«", "«%s»", "›%s‹", '"%s"', "“%s”", "'%s'", "“%s“", "”%s”", "‚%s'", ",,%s''", "„%s”"):
        assert flowtext.compare_rewrite("# T\n\nSie will Kosten senken.", "# T\n\nSie will " + marks % "Kosten senken"
                                        + ".")["quoted"] == ["Kosten senken"]
    assert flowtext.compare_rewrite("# T\n\nX.", "# T\n\n12. Dezember war der Termin.\n\n1. Mai auch.")["numbers"] == [
        "12", "1"]
    assert flowtext.compare_rewrite("# T\n\nX.", "# T\n\n1. Eins\n2. Zwei\n\n3. Drei 7\n\nEnde.")["numbers"] == ["7"]
    assert flowtext.compare_rewrite(f"# T\n\n{INTERVIEW}\n", "# T\n\nX.\n")["interviews"] == 1


# -- the model and its key --------------------------------------------------------------------------------------------

def test_a6_the_key_goes_with_the_one_address_only(a):
    assert asking.model_config(a["config"], "stil").api_key == KEY
    for old, new in (("https://api.anthropic.com/v1", "https://api.anthropic.com.example/v1"),
                     ("PROVIDER=anthropic", "PROVIDER=openai"), ("anthropic.com/v1", "anthropic.com/v2")):
        a["settings"].write_text(SETTINGS.replace(old, new))
        assert asking.model_config(a["config"], "stil").api_key is None
    for broken, why in ((SETTINGS + "OI_MODEL_API_KEY=" + KEY, "Zeile 8"), ("nur Text " + KEY, "Zeile 1"),
                        (SETTINGS.replace("OI_MODEL=m", "OI_MODEL=" + KEY), "wie ein Schlüssel")):
        a["settings"].write_text(broken)
        with pytest.raises(InputError, match=why) as caught:
            asking.model_config(a["config"], "stil")
        assert KEY not in str(caught.value)
    a["settings"].unlink()
    with pytest.raises(InputError, match="noch nicht eingerichtet"):
        asking.model_config(a["config"], "stil")


def test_a6_without_a_key_the_page_says_so_and_offers_no_button(a):
    a["config"].model_key = None
    offered = offered_question(a)
    assert "kein Schlüssel" in offered and "/modell/senden" not in offered


def test_a6_the_key_is_on_no_page(a):
    offered = offered_question(a)
    a["net"].replies = [(401, b'{"error": "' + KEY.encode() + b'"}')]
    page = finished(a["c"], send(a, offered))
    assert page.status_code == 400 and "Schlüssel nicht angenommen" in page.text and "Verbrauch" in page.text
    assert KEY not in offered + page.text


def test_a6_the_key_comes_through_a_pipe_and_is_never_named(monkeypatch):
    def given(raw: bytes):
        reader, writer = os.pipe()
        os.write(writer, raw)
        os.close(writer)
        monkeypatch.setenv("OI_MODEL_KEY_FD", str(reader))
        return redaktion_cli._key()
    assert given(KEY.encode() + b"\n") == KEY and "OI_MODEL_KEY_FD" not in os.environ
    assert given(b"") is None and redaktion_cli._key() is None
    for wrong in (b"x" * 1001, "geheimß".encode(), b"zwei\nZeilen"):
        with pytest.raises(ValueError) as caught:
            given(wrong)
        assert "geheim" not in str(caught.value) and "Zeilen" not in str(caught.value)
    monkeypatch.setenv("OI_MODEL_KEY_FD", KEY)
    with pytest.raises(ValueError) as caught:
        redaktion_cli._key()
    assert KEY not in str(caught.value)

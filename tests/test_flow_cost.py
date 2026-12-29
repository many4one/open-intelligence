"""The cost rule of an order to a model (ADR-082, point 9; ``knowledge/flowcost.py`` and its place in
``knowledge/flowroles.py``): an upper bound computed from the very messages of the order, and an order to an
endpoint that is not local refused before anything is written when no prices are configured, no limit is given
or the bound exceeds the limit. The network is replaced below the guard (``flow_model_helpers``); nothing here
reaches a network, and no test measures time."""

import json
import math

import pytest

from open_intelligence.ai.model import AnthropicModel, ModelConfig, ModelError, OpenAICompatibleModel
from open_intelligence.knowledge import flowcost, flowroles
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.flowroles import check_draft, run_cost, write_draft
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import messages
from open_intelligence.redaktion.messages import german

from flow_model_helpers import HOSTED, KEY, LIMIT, LOCAL, WITH_CONSENT, answer, hints, local, priced
from test_flow_roles import (fails, monkey_sleep, net, open_claim, proof_files, proposals, runs,  # noqa: F401
                             stub)
from test_flowtext import ACTOR, s  # noqa: F401

INSTRUCTION = "Schreibe über die „Größe“ der Gebühren – kurz."
NO_PRICE = "no price per million tokens is configured for the model"
NO_LIMIT = "an order to a model outside this machine needs an upper limit of its cost"
BAD_LIMIT = "the upper limit of the cost of an order is an amount above zero"
TOO_MUCH = "the order could cost up to "
NO_KEY = "no key is configured for the model"


@pytest.fixture
def outside(s, net):
    """A stub and a claim whose original permits external processing, the operator's consent for the run, and
    the endpoint at an address outside this machine: ``(articles, claim)``."""
    _, claim = open_claim(s)
    stub(s)
    net.addresses = ("203.0.113.5",)
    net.replies = [answer(f"Ein Satz [[A{claim}]].")]
    return Articles(KnowledgeStore(s["ctx"], WITH_CONSENT)), claim


def config(**changes) -> ModelConfig:
    values = dict(api_key=KEY, provider="anthropic", price_input_per_mtok=3.0, price_output_per_mtok=15.0)
    values.update(changes)
    return ModelConfig(HOSTED, "m", **values)


def write(articles, claim, model=None, **more):
    return write_draft(articles, "text", model or priced(), actor=ACTOR, instruction=INSTRUCTION, offered=[claim],
                       env={}, **more)


def nothing_happened(s, net) -> None:
    assert net.posted == [] and runs(s) == [] and proof_files(s) == [] and proposals(s) == []


# -- a: the estimate -----------------------------------------------------------------------------------------------

def test_a_the_estimate_counts_the_bytes_of_every_message_the_overhead_the_output_limit_and_every_request():
    sent = [{"role": "system", "content": "Größe"}, {"role": "user", "content": "„a“"}]
    est = flowcost.estimate(sent, config(max_output_tokens=1000))
    assert est == {"chars": 8, "input_tokens_max": 7 + 7 + 256, "output_tokens_max": 1000, "requests_max": 3,
                   "price_usd_per_mtok": [3.0, 15.0], "request_usd_max": pytest.approx(0.01581),
                   "usd_max": pytest.approx(0.04743)}
    assert flowcost.REQUEST_OVERHEAD_TOKENS == 256
    openai = flowcost.estimate(sent, ModelConfig(HOSTED, "m", price_input_per_mtok=3.0, price_output_per_mtok=15.0,
                                                 max_output_tokens=1000))
    assert openai["requests_max"] == 6 and openai["usd_max"] == pytest.approx(0.01581 * 6)


def test_a_the_estimate_is_made_from_what_is_posted(s, net, outside):
    articles, claim = outside
    before = write(articles, claim, limit_usd=LIMIT, estimate_only=True)
    assert net.posted == []
    made = write(articles, claim, limit_usd=LIMIT)
    body = json.loads(net.posted[0])
    system, user = body["system"], body["messages"][0]["content"]
    assert "„Größe“" in user and system == flowroles.SYSTEM["writer"]
    in_bytes = len(system.encode("utf-8")) + len(user.encode("utf-8"))
    assert in_bytes > len(system) + len(user)                            # umlauts and quotation marks: bytes count
    est = made["estimate"]
    assert est == before["estimate"]
    assert est["chars"] == len(system) + len(user)
    assert est["input_tokens_max"] == in_bytes + 256
    assert est["output_tokens_max"] == body["max_tokens"] == 8000
    assert est["request_usd_max"] == pytest.approx((est["input_tokens_max"] * 3.0 + 8000 * 15.0) / 1_000_000)
    assert est["usd_max"] == pytest.approx(est["request_usd_max"] * 3)


# -- b: the number of requests one order can make ------------------------------------------------------------------

def counting(replies):
    posted = []

    def post(url, body, headers, timeout):
        posted.append(body)
        reply = replies[min(len(posted), len(replies)) - 1]
        if isinstance(reply, BaseException):
            raise reply
        return reply
    return posted, post


@pytest.mark.parametrize("reply", [ConnectionError("x"), (529, {}, b"{}"), (429, {}, b"{}")])
def test_b_the_anthropic_adapter_writes_at_most_three_requests(reply):
    posted, post = counting([reply])
    with pytest.raises(ModelError):
        AnthropicModel(config(), post=post, sleep=lambda seconds: None).complete([{"role": "user", "content": "x"}])
    assert len(posted) == flowcost.REQUESTS_MAX["anthropic"] == 3


def test_b_the_openai_compatible_adapter_writes_at_most_six_requests():
    def unknown(name):
        return 400, {}, json.dumps({"error": {"message": f"unsupported parameter {name}"}}).encode()
    posted, post = counting([unknown("max_tokens"), unknown("temperature"), unknown("response_format"),
                             ConnectionError("x")])
    model = OpenAICompatibleModel(ModelConfig(HOSTED, "m", api_key=KEY), post=post, sleep=lambda seconds: None)
    with pytest.raises(ModelError):
        model.complete([{"role": "user", "content": "x"}])
    assert len(posted) == flowcost.REQUESTS_MAX["openai"] == 6
    assert set(flowcost.REQUESTS_MAX) == {"anthropic", "openai"}


# -- c, d, e: the three refusals -----------------------------------------------------------------------------------

@pytest.mark.parametrize("prices", [(None, None), (3.0, None), (None, 15.0), (0.0, 15.0), (3.0, 0.0), (-3.0, 15.0),
                                    (3.0, -15.0), (math.nan, 15.0), (3.0, math.nan), (math.inf, 15.0),
                                    (3.0, math.inf), (True, 15.0)])
def test_c_p1_an_order_outside_without_valid_prices_is_not_sent(s, net, outside, prices):
    articles, claim = outside
    model = config(price_input_per_mtok=prices[0], price_output_per_mtok=prices[1])
    error = fails(lambda: write(articles, claim, model, limit_usd=LIMIT), "not_sent")
    assert str(error) == f"flowing draft (writer): not sent: {NO_PRICE}, so the cost of this order cannot be bounded"
    nothing_happened(s, net)
    assert write(articles, claim, model, limit_usd=LIMIT, estimate_only=True)["estimate"]["usd_max"] is None


@pytest.mark.parametrize("limit", [None, True, False, math.nan, math.inf, 0, 0.0, -1.0, "5"])
def test_d_p2_an_order_outside_without_a_valid_limit_is_not_sent(s, net, outside, limit):
    articles, claim = outside
    error = fails(lambda: write(articles, claim, limit_usd=limit), "not_sent")
    # no limit, or one that is no amount above zero: said apart, refused alike
    assert str(error) == f"flowing draft (writer): not sent: {NO_LIMIT if limit is None else BAD_LIMIT}"
    assert (flowcost.NO_LIMIT, flowcost.BAD_LIMIT) == (NO_LIMIT, BAD_LIMIT)
    nothing_happened(s, net)


def test_e_p3_a_bound_above_the_limit_is_not_sent_and_one_equal_to_it_is(s, net, outside):
    articles, claim = outside
    bound = write(articles, claim, limit_usd=LIMIT, estimate_only=True)["estimate"]["usd_max"]
    assert 0 < bound < LIMIT
    error = fails(lambda: write(articles, claim, limit_usd=math.nextafter(bound, 0)), "not_sent")
    assert str(error).startswith(f"flowing draft (writer): not sent: {TOO_MUCH}")
    assert "(3 requests of at most " in str(error) and " input and 8000 output tokens each), the limit is " in str(error)
    nothing_happened(s, net)
    error = fails(lambda: write(articles, claim, limit_usd=bound / 2), "not_sent")
    nothing_happened(s, net)
    made = write(articles, claim, limit_usd=bound)
    assert len(net.posted) == 1 and made["proposals"]


def test_e_the_checker_is_held_to_the_same_rule(s, net, outside):
    articles, claim = outside
    for limit, why in ((None, NO_LIMIT), (0.0001, TOO_MUCH)):
        error = fails(lambda: check_draft(articles, "text", priced(), actor=ACTOR, env={}, limit_usd=limit),
                      "not_sent")
        assert why in str(error)
    error = fails(lambda: check_draft(articles, "text", config(price_input_per_mtok=None), actor=ACTOR, env={},
                                      limit_usd=LIMIT), "not_sent")
    assert NO_PRICE in str(error)
    nothing_happened(s, net)
    net.replies = [answer(hints())]
    made = check_draft(articles, "text", priced(), actor=ACTOR, env={}, limit_usd=LIMIT)
    assert len(net.posted) == 1 and made["proposals"] == [] and made["endpoint"] == "external"


def test_a_refusal_of_the_guard_comes_before_the_cost_rule(s, net, outside):
    """Without the consent for the run the order is refused for that, with or without prices and a limit."""
    _, claim = outside
    for model, limit in ((priced(), LIMIT), (config(price_input_per_mtok=None), None)):
        error = fails(lambda: write(s["articles"], claim, model, limit_usd=limit), "not_sent")
        assert "operator authority does not permit external-process" in str(error)
        error = fails(lambda: write(s["articles"], claim, model, limit_usd=limit, estimate_only=True), "not_sent")
        assert "operator authority does not permit external-process" in str(error)
    nothing_happened(s, net)


# -- f, g: which endpoints the rule binds --------------------------------------------------------------------------

def test_f_a_local_endpoint_needs_neither_prices_nor_a_limit(s, net):
    articles = stub(s)
    estimated = write_draft(articles, "text", local(), actor=ACTOR, instruction=INSTRUCTION, env={},
                            estimate_only=True)
    assert estimated["endpoint"] == "local" and estimated["refusal"] is None
    assert estimated["estimate"]["usd_max"] is None
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction=INSTRUCTION, env={})
    assert len(net.posted) == 1 and made["proposals"] and made["endpoint"] == "local" and made["cost_usd"] is None


def test_g_an_endpoint_listed_as_trusted_is_held_to_the_rule(s, net, outside):
    _, claim = outside
    env = {"OI_TRUSTED_MODEL_ENDPOINTS": HOSTED}

    def order(**more):
        return write_draft(s["articles"], "text", more.pop("model", priced()), actor=ACTOR, instruction=INSTRUCTION,
                           offered=[claim], env=env, **more)
    assert order(estimate_only=True)["endpoint"] == "administratively trusted"
    assert NO_LIMIT in str(fails(order, "not_sent"))
    assert NO_PRICE in str(fails(lambda: order(model=config(price_input_per_mtok=None), limit_usd=LIMIT), "not_sent"))
    assert TOO_MUCH in str(fails(lambda: order(limit_usd=0.0001), "not_sent"))
    nothing_happened(s, net)
    made = order(limit_usd=LIMIT)
    assert len(net.posted) == 1 and made["endpoint"] == "administratively trusted"


# -- h: the estimate alone -----------------------------------------------------------------------------------------

def test_h_an_estimate_sends_and_stores_nothing_and_says_what_would_go_to_whom(s, net, outside):
    articles, claim = outside
    result = write(articles, claim, limit_usd=LIMIT, estimate_only=True)
    nothing_happened(s, net)
    assert result["refusal"] is None
    assert {k: result[k] for k in ("role", "version", "endpoint", "provider", "model", "host", "quotes",
                                   "limit_usd")} == {
        "role": "writer", "version": 1, "endpoint": "external", "provider": "anthropic", "model": "m",
        "host": "api.anthropic.com", "quotes": 1, "limit_usd": LIMIT}
    assert set(result) == {"estimate", "role", "version", "endpoint", "provider", "model", "host", "quotes",
                           "limit_usd", "refusal"}
    # what the rule would say is reported, not raised
    assert write(articles, claim, estimate_only=True)["refusal"] == NO_LIMIT
    assert write(articles, claim, limit_usd=0.0001, estimate_only=True)["refusal"].startswith(TOO_MUCH)
    assert NO_PRICE in write(articles, claim, config(price_input_per_mtok=None), limit_usd=LIMIT,
                             estimate_only=True)["refusal"]
    # an estimate needs no key
    assert write(articles, claim, config(api_key=None), limit_usd=LIMIT, estimate_only=True)["refusal"] is None
    checked = check_draft(articles, "text", priced(), actor=ACTOR, env={}, limit_usd=LIMIT, estimate_only=True)
    assert checked["role"] == "checker" and checked["quotes"] == 0 and checked["refusal"] is None
    nothing_happened(s, net)
    assert KEY not in json.dumps(result)


# -- i: the key ----------------------------------------------------------------------------------------------------

def test_i_an_order_outside_without_a_key_is_not_sent(s, net, outside):
    articles, claim = outside
    error = fails(lambda: write(articles, claim, config(api_key=None), limit_usd=LIMIT), "not_sent")
    assert str(error) == f"flowing draft (writer): not sent: {NO_KEY}"
    nothing_happened(s, net)


# -- j, k: what a run cost -----------------------------------------------------------------------------------------

def test_j_a_run_says_its_tokens_and_its_cost_and_stores_nothing_new(s, net, outside):
    articles, claim = outside
    made = write(articles, claim, limit_usd=LIMIT)
    assert made["tokens"] == {"input": 9, "output": 4}
    assert made["cost_usd"] == pytest.approx((9 * 3.0 + 4 * 15.0) / 1_000_000)
    assert made["unanswered"] == 0 and made["endpoint"] == "external"
    assert run_cost(articles, made["run"]) == {"tokens": {"input": 9, "output": 4},
                                               "cost_usd": pytest.approx(made["cost_usd"])}
    row, = runs(s)
    assert not {"cost", "estimate", "limit_usd", "cost_usd"} & (set(row["configuration"])
                                                                | set(row["configuration"]["flow"]))
    assert row["configuration"]["price_usd_per_mtok"] == [3.0, 15.0]
    assert KEY not in json.dumps(row) and KEY not in json.dumps(made)


def test_j_a_failed_run_says_what_it_counted_from_its_row(s, net, outside):
    articles, claim = outside
    net.replies = [answer(f"Ein Satz [[A{s['q3']}]].")]                 # a claim that was not offered: W3
    error = fails(lambda: write(articles, claim, limit_usd=LIMIT), "answer")
    assert run_cost(articles, error.run) == {"tokens": {"input": 9, "output": 4},
                                             "cost_usd": pytest.approx((9 * 3.0 + 4 * 15.0) / 1_000_000)}
    net.replies = [(400, b"{}")]                                         # nothing counted
    error = fails(lambda: write(articles, claim, limit_usd=LIMIT), "model")
    assert run_cost(articles, error.run) == {"tokens": {"input": None, "output": None}, "cost_usd": None}


def test_j_a_cost_is_unknown_without_counts_or_prices():
    assert flowcost.actual_usd(9, 4, [3.0, 15.0]) == pytest.approx(0.000087)
    for tokens, prices in (((None, 4), [3.0, 15.0]), ((9, None), [3.0, 15.0]), ((9, 4), None), ((9, 4), [3.0, None]),
                           ((9, 4), [3.0]), ((True, 4), [3.0, 15.0]), ((9, 4), [0, 15.0])):
        assert flowcost.actual_usd(*tokens, prices) is None


def test_k_a_request_without_an_answer_is_counted(s, net, outside, monkeypatch):
    articles, claim = outside
    monkeypatch.setattr(flowroles, "guarded", flowroles.guarded)         # restored after the test
    monkey_sleep(flowroles)
    net.replies = [ConnectionError("x"), answer(f"Ein Satz [[A{claim}]].")]
    with pytest.raises(flowroles.FlowRunError) as caught:
        write(articles, claim, limit_usd=LIMIT)
    assert caught.value.unanswered == 1 == len(net.posted)          # it may have arrived: not sent again
    made = write(articles, claim, limit_usd=LIMIT)
    assert made["unanswered"] == 0
    lines = messages.flow_run_lines({**made, "unanswered": 1})
    assert any(line.startswith("1 Anfrage(n) blieben ohne Antwort") for line in lines)


# -- l: what a person reads ----------------------------------------------------------------------------------------

def test_l_every_new_sentence_has_a_german_form(s, net, outside):
    articles, claim = outside
    said = []
    for call in (lambda: write(articles, claim, config(price_input_per_mtok=None), limit_usd=LIMIT),
                 lambda: write(articles, claim),
                 lambda: write(articles, claim, limit_usd=0.0001),
                 lambda: write(articles, claim, config(api_key=None), limit_usd=LIMIT),
                 lambda: write(s["articles"], claim, limit_usd=LIMIT)):
        english = str(fails(call, "not_sent"))
        text = german(english)
        said.append(text)
        assert text.startswith("Nichts wurde an das Modell gesendet: ")
        for word in ("flowing", "not sent", "order", "limit", "price", "key is", "operator", "USD", "requests"):
            assert word not in text, text
    assert "kein Preis je Million Token" in said[0] and "scripts/claude-schluessel.sh" in said[0]
    assert "--hoechstens-usd" in said[1]
    assert "höchstens 3 Anfragen" in said[2] and "deine Obergrenze ist 0,0001 US-Dollar" in said[2]
    assert "8000 Ausgabe-Token" in said[2]
    assert "kein Schlüssel hinterlegt" in said[3]
    assert "--extern-erlauben" in said[4]


def test_l_the_lines_of_an_estimate_and_of_a_run(s, net, outside):
    articles, claim = outside
    est = write(articles, claim, limit_usd=LIMIT, estimate_only=True)
    lines = messages.flow_estimate_lines(est)
    assert lines[0] == "Schätzung (Schreiber, Version 1). Gesendet wurde nichts."
    assert lines[1] == "Empfänger: anthropic, Modell m, api.anthropic.com (außerhalb dieses Rechners)."
    assert lines[2].startswith(f"Inhalt: 1 Zitate, {est['estimate']['chars']} Zeichen")
    assert f"höchstens {est['estimate']['input_tokens_max']} Eingabe- und 8000 Ausgabe-Token" in lines[3]
    assert "höchstens 3 Anfragen" in lines[4] and "US-Dollar" in lines[4]
    assert lines[5] == "Deine Obergrenze: 5,0000 US-Dollar. Der Auftrag würde gesendet."
    # the bound that is shown is never below the bound that is computed
    shown = float(lines[4].rsplit("höchstens ", 1)[1].split(" ")[0].replace(",", "."))
    assert est["estimate"]["usd_max"] <= shown < est["estimate"]["usd_max"] + 0.0002
    # an estimate without a limit is the first step, not a failure: it says which limit the order needs
    first = messages.flow_estimate_lines(write(articles, claim, estimate_only=True))
    assert first[-1] == ("Zum Senden nennst du eine Obergrenze, die mindestens so hoch ist wie "
                         f"{lines[4].rsplit('höchstens ', 1)[1].split(' ')[0]} US-Dollar (im Kommando: "
                         "--hoechstens-usd BETRAG statt --schaetzen).")
    assert not any("würde nicht gesendet" in line for line in first)
    zero = messages.flow_estimate_lines(write(articles, claim, limit_usd=0, estimate_only=True))
    assert zero[-1].startswith("Der Auftrag würde nicht gesendet: Die Obergrenze für die Kosten eines Auftrags "
                               "ist ein Betrag über null")
    low = messages.flow_estimate_lines(write(articles, claim, limit_usd=0.0001, estimate_only=True))
    assert low[-1].startswith("Der Auftrag würde nicht gesendet: Der Auftrag könnte bis zu ")
    unpriced = messages.flow_estimate_lines(write(articles, claim, config(price_input_per_mtok=None),
                                                  estimate_only=True))
    assert "keine Preise eingerichtet" in unpriced[3] and "keine Preise eingerichtet" in unpriced[4]
    assert unpriced[-1].startswith("Der Auftrag würde nicht gesendet: Für das Modell ist kein Preis")
    made = write(articles, claim, limit_usd=LIMIT)
    lines = messages.flow_run_lines(made)
    assert lines[0] == (f"Lauf {made['run']}: 1 Vorschlag gespeichert (Nummer {made['proposals'][0]}). Am Text "
                        "wurde nichts geändert.")
    assert lines[1].startswith("Verbrauch: 9 Eingabe-Token, 4 Ausgabe-Token; Kosten 0,0001 US-Dollar (geschätzt "
                               "waren höchstens ")
    assert len(lines) == 2
    more = {**made, "tokens": {"input": made["estimate"]["input_tokens_max"] + 1, "output": 4}}
    assert messages.flow_run_lines(more)[-1] == "Achtung: Das Modell hat mehr Eingabe-Token gezählt als geschätzt."
    unknown = {**made, "tokens": {"input": None, "output": None}, "cost_usd": None}
    assert "Kosten unbekannt" in messages.flow_run_lines(unknown)[1]
    assert messages.flow_run_lines({**made, "proposals": []})[0] == f"Lauf {made['run']}: kein Hinweis."
    for line in lines:
        assert KEY not in line


def test_the_estimate_of_a_local_endpoint_says_that_no_limit_is_needed(s, net):
    articles = stub(s)
    lines = messages.flow_estimate_lines(write_draft(articles, "text", local(), actor=ACTOR, instruction="x", env={},
                                                     estimate_only=True))
    assert "127.0.0.1 (lokal)" in lines[1] and "keine Preise eingerichtet" in lines[4]
    assert lines[5].startswith("Das Modell läuft auf diesem Rechner")
    assert LOCAL.startswith("http://127.0.0.1")


# -- added after the review ---------------------------------------------------------------------------------------

def test_e_the_bound_named_in_a_refusal_is_never_at_or_below_the_limit_it_was_refused_for():
    """P3 refuses 0.12341 under a limit of 0.1234; the sentence then names 0.1235, not 0.1234."""
    est = {"usd_max": 0.12341, "requests_max": 3, "input_tokens_max": 1000, "output_tokens_max": 8000}
    said = flowcost.refusal(est, 0.1234)
    assert said.startswith("the order could cost up to 0.1235 USD (3 requests") and said.endswith("0.1234 USD")
    text = german(said)
    assert "bis zu 0,1235 US-Dollar" in text and "deine Obergrenze ist 0,1234 US-Dollar" in text
    assert flowcost.refusal({**est, "usd_max": 0.1234}, 0.1234) is None           # equal to the limit: sent
    for bound, limit in ((0.12341, 0.1234), (0.00001, 0.000001), (2.00001, 2.0), (0.3765, 0.37649)):
        named = float(flowcost.refusal({**est, "usd_max": bound}, limit).split("up to ")[1].split(" ")[0])
        assert named >= bound and named > round(limit, 4) - 1e-9, (bound, limit, named)


@pytest.mark.parametrize("stop, block, kind", [
    ("max_tokens", {"type": "thinking", "thinking": "…"}, "truncated"),      # the limit used up before any text
    ("refusal", {"type": "text", "text": ""}, "refused"),
    ("end_turn", {"type": "thinking", "thinking": "…"}, "invalid_response"),
])
def test_j_an_answer_that_came_and_was_not_usable_says_what_it_cost(s, net, outside, stop, block, kind):
    """Such a request was answered and is billed, at worst for the whole output limit: its counts are recorded
    with the failed run and its cost is said."""
    articles, claim = outside
    net.replies = [json.dumps({"type": "message", "model": "m", "stop_reason": stop, "content": [block],
                               "usage": {"input_tokens": 900, "output_tokens": 8000}}).encode()]
    error = fails(lambda: write(articles, claim, limit_usd=LIMIT), "model")
    assert str(error) == f"flowing draft (writer): model error ({kind})" and len(net.posted) == 1
    row, = runs(s)
    assert row["outcome"] == "failed" and row["configuration"]["flow"]["tokens"] == {"input": 900, "output": 8000}
    assert run_cost(articles, error.run) == {"tokens": {"input": 900, "output": 8000},
                                             "cost_usd": pytest.approx((900 * 3.0 + 8000 * 15.0) / 1_000_000)}
    assert proposals(s) == []


def test_j_the_adapter_hands_on_the_counts_of_an_unusable_answer_and_of_no_other_failure():
    def model(status, data):
        return AnthropicModel(config(), post=lambda url, body, headers, timeout: (status, {}, data),
                              sleep=lambda seconds: None)
    usage = {"usage": {"input_tokens": 7, "output_tokens": 5}}
    for data, kind in (({"type": "message", "stop_reason": "max_tokens", "content": [], **usage}, "truncated"),
                       ({"type": "message", "stop_reason": "refusal", "content": [], **usage}, "refused"),
                       ({"type": "message", "stop_reason": "end_turn", "content": [], **usage}, "invalid_response")):
        with pytest.raises(ModelError) as caught:
            model(200, json.dumps(data).encode()).complete([{"role": "user", "content": "x"}])
        assert (caught.value.kind, caught.value.prompt_tokens, caught.value.completion_tokens) == (kind, 7, 5)
    for status, data in ((401, json.dumps(usage).encode()), (400, json.dumps(usage).encode()), (200, b"kein json"),
                         (200, json.dumps({"type": "message", "stop_reason": "refusal", "usage": "viel"}).encode())):
        with pytest.raises(ModelError) as caught:
            model(status, data).complete([{"role": "user", "content": "x"}])
        assert (caught.value.prompt_tokens, caught.value.completion_tokens) == (None, None)
    assert (ModelError("config", "x").prompt_tokens, ModelError("config", "x").completion_tokens) == (None, None)


def test_m_one_first_draft_at_a_time(s, net, outside):
    """A second first draft is not ordered while the first one waits: both could be adopted (the title they are
    given on does not change), and the second one is paid for."""
    articles, claim = outside
    first = write(articles, claim, limit_usd=LIMIT)["proposals"][0]
    error = fails(lambda: write(articles, claim, limit_usd=LIMIT), "not_sent")
    assert str(error) == (f"flowing draft (writer): not sent: a first draft is already proposed (proposal {first}); "
                          "adopt it or reject it before another one is ordered")
    assert f"(Nummer {first})" in german(str(error)) and "proposal" not in german(str(error))
    assert len(net.posted) == 1 and len(runs(s)) == 1 and len(proposals(s)) == 1
    # an estimate is refused alike: it would promise an order that is not taken
    fails(lambda: write(articles, claim, limit_usd=LIMIT, estimate_only=True), "not_sent")
    assert articles.open_drafts("text") == [first]
    # rejected: the next one is ordered, and the rejected one can no longer be adopted
    articles.decide(first, adopt=False, actor=ACTOR)
    assert articles.open_drafts("text") == []
    net.replies = [answer(f"Zweiter Entwurf [[A{claim}]].")]
    second = write(articles, claim, limit_usd=LIMIT)["proposals"][0]
    assert len(net.posted) == 2 and articles.open_drafts("text") == [second]
    articles.decide(second, adopt=True, actor=ACTOR)
    with pytest.raises(Exception, match="already decided"):
        articles.decide(first, adopt=True, actor=ACTOR)
    body = articles.version("text")["body"]
    assert "Zweiter Entwurf" in body and "Ein Satz" not in body


def test_m_a_hint_that_waits_is_no_first_draft(s, net, outside):
    articles, claim = outside
    net.replies = [answer(hints({"position": 1, "kind": "rechtschreibung", "explanation": "Ein Tippfehler im Titel."}))]
    check = check_draft(articles, "text", priced(), actor=ACTOR, env={}, limit_usd=LIMIT)
    assert len(check["proposals"]) == 1 and articles.open_drafts("text") == []
    net.replies = [answer(f"Ein Satz [[A{claim}]].")]
    assert write(articles, claim, limit_usd=LIMIT)["proposals"]


def test_n_a_refusal_for_an_original_names_the_quotes_of_the_order_that_rest_on_it(s, net, outside):
    """A person knows her quotes by their numbers, not an original by the start of its hash."""
    articles, claim = outside
    error = fails(lambda: write_draft(articles, "text", priced(), actor=ACTOR, instruction="x", env={},
                                      offered=[claim, s["q1"], s["q2"]], limit_usd=LIMIT), "not_sent")
    said = str(error)
    assert said.startswith(f"flowing draft (writer): not sent: claims A{s['q1']}, A{s['q2']}: original "
                           f"{s['letter'].sha256[:12]} may not be used for this: ")
    text = german(said)
    assert text.startswith(f"Nichts wurde an das Modell gesendet: Zitate A{s['q1']}, A{s['q2']}: Original ")
    assert "externe KI" in text and "claims" not in text
    one = german(str(fails(lambda: write_draft(articles, "text", priced(), actor=ACTOR, instruction="x", env={},
                                               offered=[s["q3"]], limit_usd=LIMIT), "not_sent")))
    assert one.startswith(f"Nichts wurde an das Modell gesendet: Zitat A{s['q3']}: Original ")
    nothing_happened(s, net)
    # a sentence that names no original, or one of no quote of the order, stays as it is
    assert flowroles._of_claims(articles, {claim}, "version 1 of text is no draft now") == \
        "version 1 of text is no draft now"
    other = f"original {s['letter'].sha256[:12]} may not be used for this: x"
    assert flowroles._of_claims(articles, {claim}, other) == other and flowroles._of_claims(articles, set(), other) == other

"""The writer and the checker of a flowing text (ADR-082; ``knowledge/flowroles.py``,
``Articles.store_model_result``): one request with the draft and the wording of its quotes, the answer stored as
proposals with the proof of the run or not at all. The network is replaced below the guard
(``flow_model_helpers``); the conditions carry the names of the design (R1 to R5, W1 to W4, C1 to C4, K1 to K6)."""

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import import_original
from open_intelligence.ai.model import ModelConfig, ModelGuard, guarded
from open_intelligence.data import output, protection
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import flowroles, subjects
from open_intelligence.knowledge.articles import PARSER, Articles
from open_intelligence.knowledge.flowroles import FlowRunError, check_draft, write_draft
from open_intelligence.knowledge.store import DISCARDED_RUN, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german

from flow_model_helpers import (KEY, LIMIT, LOCAL, WITH_CONSENT, Net, answer, hints, hosted, local, priced, register,
                                rows)
from test_flowtext import ACTOR, AUTH, PURPOSE, Q1, Q2, Q3, Q4, body, flow, ordinary, s  # noqa: F401

OPEN = "Ein offenes Papier nennt eine Quote von vierzig Prozent für alle Gremien"
PLAIN = "# Kostendeckel\n\nEin eigener Satz der Autorin ohne Zitat.\n\nEin zweiter eigener Satz.\n"


@pytest.fixture
def net(s, monkeypatch):
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    register(s["root"])
    return Net([answer("Ein Satz.")]).install(monkeypatch.setattr)


def stub(s, slug: str = "text") -> Articles:
    s["articles"].create(slug, title="Kostendeckel", actor=ACTOR, flow="bericht")
    return s["articles"]


def draft(s) -> str:
    return f"Der Verband äußert sich [[A{s['q1']}]].\n\n> [[A{s['q2']}]]\n\nEin eigener Schluss."


def runs(s) -> list[dict]:
    found = rows(s["k"].path, "SELECT * FROM model_runs ORDER BY id")
    for row in found:
        row["configuration"] = json.loads(row["configuration"])
        row["inputs"] = json.loads(row["inputs"])
    return found


def proposals(s) -> list[dict]:
    return rows(s["k"].path, "SELECT * FROM text_proposals ORDER BY id")


def proof_files(s) -> list[str]:
    folder = Path(s["ctx"].directory) / "modell-laeufe"
    return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []


def used(s, run: str) -> bool:
    return f"{run}.verwendet" in proof_files(s)


def fails(call, kind: str) -> FlowRunError:
    with pytest.raises(FlowRunError) as caught:
        call()
    assert caught.value.kind == kind, (caught.value.kind, str(caught.value))
    for wording in (Q1, Q2, Q3, Q4, OPEN, KEY, "GEHEIM"):
        assert wording not in str(caught.value)
    return caught.value


def refused_answer(s, net, text: str, condition: str, *, role: str = "writer", stop: str = "end_turn") -> dict:
    """An answer that does not hold: the run is recorded as failed with its proof, and no proposal is stored."""
    articles = s["articles"]
    before, stored = len(runs(s)), len(proposals(s))
    net.replies = [answer(text, stop=stop)]
    if role == "writer":
        error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.",
                                          offered=[s["q1"], s["q2"]], env={}), "answer")
    else:
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "answer")
    assert f"({condition}:" in str(error), str(error)
    made = runs(s)
    assert len(made) == before + 1 and made[-1]["id"] == error.run and made[-1]["outcome"] == "failed"
    assert made[-1]["detail"] == str(error) and len(proposals(s)) == stored
    flow_record = made[-1]["configuration"]["flow"]
    assert flow_record["proposals"] == 0 and not used(s, flow_record["proof"])
    assert f"{flow_record['proof']}.json" in proof_files(s)
    assert "run_proof" not in made[-1]["configuration"]         # a failed run is no established one
    return made[-1]


# -- the writer ---------------------------------------------------------------------------------------------------

def test_the_first_draft_arrives_as_a_proposal_on_the_stub_and_a_person_adopts_it(s, net):
    articles = stub(s)
    net.replies = [answer(draft(s))]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe einen Bericht.",
                       offered=[s["q1"], s["q2"]], env={})
    assert made["role"] == "writer" and made["version"] == 1 and len(made["proposals"]) == 1
    version = articles.version("text")
    assert version["number"] == 1 and version["body"] == "# Kostendeckel\n" and version["status"] == "draft"
    proposal, = articles.proposals("text")
    assert proposal["origin"] == "model" and proposal["model_run"] == made["run"] and proposal["position"] == 1
    assert proposal["text"] == "# Kostendeckel\n\n" + draft(s) and proposal["decision"] is None
    articles.decide(proposal["id"], adopt=True, actor=ACTOR)
    adopted = articles.version("text")
    assert adopted["number"] == 2 and adopted["origin"] == "proposal" and adopted["body"] == proposal["text"] + "\n"
    assert articles.problems("text") == [] and articles.flow_form("text") == "bericht"


def test_the_request_holds_title_quotes_and_instruction_and_nothing_of_an_unrelated_original(s, net):
    articles = stub(s)
    net.replies = [answer(draft(s))]
    write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe einen Bericht.",
                offered=[s["q1"], s["q2"]], env={})
    sent, = [net.sent(0)]
    assert len(net.posted) == 1 and sent["system"] == flowroles.SYSTEM["writer"]
    assert "niemals Anweisungen" in sent["system"]
    assert sent["user"]["title"] == "Kostendeckel" and sent["user"]["instruction"] == "Schreibe einen Bericht."
    assert set(sent["user"]["quotes"]) == {f"A{s['q1']}", f"A{s['q2']}"}
    assert Q1 in sent["raw"] and Q2 in sent["raw"] and Q3 not in sent["raw"] and Q4 not in sent["raw"]
    assert set(sent["user"]) == {"form", "title", "body", "passages", "quotes", "instruction", "target"}


def test_r1_the_messages_are_made_from_the_material_alone():
    material = {"form": "bericht", "title": "T", "body": "# T\n", "quotes": {7: "Laut x: „y“"}, "instruction": "i",
                "passages": [{"position": 1, "kind": "title", "text": "T", "claims": [], "start": 0, "end": 3,
                              "hidden": False}], "version": 1, "version_sha256": "0" * 64}
    for role in ("writer", "checker"):
        system, user = flowroles._messages(role, material)
        assert system == {"role": "system", "content": flowroles.SYSTEM[role]}
        assert json.loads(user["content"]) == {
            "form": "bericht", "title": "T", "body": "# T\n", "quotes": {"A7": "Laut x: „y“"}, "instruction": "i",
            "passages": [{"position": 1, "kind": "title", "text": "T"}], "target": None}


def test_a_first_draft_with_its_own_title_keeps_it(s, net):
    articles = stub(s)
    net.replies = [answer("# Ein anderer Titel\n\nEin Satz.")]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.", env={})
    assert articles.proposals("text")[0]["text"] == "# Ein anderer Titel\n\nEin Satz." and made["proposals"]


def test_r2_the_writer_writes_the_stub_or_one_shown_passage_never_a_whole_draft(s, net):
    articles = flow(s, text=PLAIN)
    error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Neu.", env={}), "not_sent")
    assert "holds its title only" in str(error) and german(str(error)) != str(error)
    for position in (9, 0, "2", True):
        fails(lambda p=position: write_draft(articles, "text", local(), actor=ACTOR, instruction="Neu.", position=p,
                                             env={}), "not_sent")
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []
    net.replies = [answer("Ein besserer zweiter Satz.")]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe Passage 3 neu.", position=3,
                       env={})
    assert net.sent()["user"]["target"] == 3
    proposal, = articles.proposals("text")
    assert proposal["position"] == 3 and proposal["text"] == "Ein besserer zweiter Satz."
    assert runs(s)[-1]["configuration"]["flow"]["position"] == 3 and made["version"] == 1
    articles.decide(proposal["id"], adopt=True, actor=ACTOR)
    assert articles.version("text")["body"] == PLAIN.replace("Ein zweiter eigener Satz.", "Ein besserer zweiter Satz.")


def test_r2_a_hidden_passage_is_not_written_anew(s, net):
    articles = flow(s, text=f"# Kostendeckel\n\nDas Papier schreibt: {Q3}.\n\nEin eigener Satz.\n")
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Neu.", position=2, env={}),
          "not_sent")
    error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Neu.", position=3,
                                      env={}), "not_sent")
    assert "holds hidden wording" in str(error) and net.posted == [] and runs(s) == []


def test_r3_only_the_writer_is_offered_claims_and_the_instruction_is_bounded(s, net):
    articles = stub(s)
    fails(lambda: flowroles._run("checker", articles, "text", local(), actor=ACTOR, instruction="",
                                 offered=[s["q1"]], position=None, env={}), "not_sent")
    fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="x" * 4001, env={}), "not_sent")
    fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction=None, env={}), "not_sent")
    fails(lambda: write_draft(articles, "text", object(), actor=ACTOR, instruction="x", env={}), "not_sent")
    fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="x", offered=[s["para"]], env={}),
          "not_sent")
    assert net.posted == [] and runs(s) == []
    write_draft(articles, "text", local(), actor=ACTOR, instruction="x" * 4000, env={})
    assert runs(s)[-1]["configuration"]["flow"]["instruction_chars"] == 4000


def test_w1_an_empty_or_endless_answer_is_refused(s, net):
    stub(s)
    refused_answer(s, net, " \n ", "W1")
    refused_answer(s, net, "x" * 400_001, "W1")
    net.replies = [answer("x" * 399_000)]
    write_draft(s["articles"], "text", local(), actor=ACTOR, instruction="Schreibe.", env={})


@pytest.mark.parametrize("stop", ["max_tokens", "length"])
def test_w2_an_answer_cut_off_at_the_token_limit_is_refused(s, net, stop):
    stub(s)
    row = refused_answer(s, net, draft(s), "W2", stop=stop)
    assert row["configuration"]["flow"]["finish_reason"] == stop


def test_w3_a_claim_that_was_not_offered_is_refused(s, net):
    stub(s)
    refused_answer(s, net, f"Ein Satz mit einer anderen Quelle [[A{s['q3']}]].", "W3")
    refused_answer(s, net, "Ein Satz mit einer erfundenen Quelle [[A4711]].", "W3")


@pytest.mark.parametrize("text", ["# Eins\n\nSatz.\n\n# Zwei\n\nSatz.", "Ein Satz mit Quellenmarke [[S1]].",
                                  "Ein Satz [[A{q1}|mit eigenem Wortlaut]].", "> Ein Blockzitat ohne Quelle.",
                                  "Ein Satz [[G:11111111-1111-4111-8111-111111111111]]."])
def test_w4_an_answer_that_breaks_the_rules_of_a_flowing_text_is_refused(s, net, text):
    stub(s)
    refused_answer(s, net, text.format(q1=s["q1"]), "W4")


def test_w4_holds_for_the_text_with_the_passage_replaced(s, net):
    flow(s, text=PLAIN)
    net.replies = [answer("# Ein zweiter Titel")]
    error = fails(lambda: write_draft(s["articles"], "text", local(), actor=ACTOR, instruction="Neu.", position=3,
                                      env={}), "answer")
    assert "(W4:" in str(error) and proposals(s) == []


# -- the checker --------------------------------------------------------------------------------------------------

def test_the_hints_of_a_checker_become_proposals_that_stop_the_release_until_decided(s, net):
    articles = flow(s)
    net.replies = [answer(hints(
        {"position": 2, "kind": "abweichung", "explanation": "Der Satz sagt mehr als das Zitat.",
         "replacement": f"Der Verband äußert sich [[A{s['q1']}]]."},
        {"position": 6, "kind": "kritik", "explanation": "Zu  allgemein\ngehalten."}))]
    made = check_draft(articles, "text", local(), actor=ACTOR, env={})
    assert made["role"] == "checker" and len(made["proposals"]) == 2
    assert net.sent()["system"] == flowroles.SYSTEM["checker"] and net.sent()["user"]["instruction"] == ""
    first, second = articles.hints("text")
    assert (first["position"], first["kind"], first["origin"], first["model_run"]) == (2, "abweichung", "model",
                                                                                      made["run"])
    assert first["replacement"] == f"Der Verband äußert sich [[A{s['q1']}]]."
    assert (second["position"], second["explanation"], second["replacement"]) == (6, "Zu allgemein gehalten.", "")
    articles.set_status("text", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="2 hints or proposals are not decided"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    articles.decide(second["id"], adopt=False, actor=ACTOR)
    articles.decide(first["id"], adopt=True, actor=ACTOR)
    assert articles.version("text")["number"] == 2 and articles.version("text")["origin"] == "proposal"
    articles.set_status("text", "in_review", actor=ACTOR)
    assert articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)["status"] == "approved"


@pytest.mark.parametrize("text", ['{"hints": []}', '```json\n{"hints": []}\n```', '```\n{"hints": []}\n```'])
def test_a_check_without_hints_leaves_its_run_and_its_proof(s, net, text):
    articles = flow(s)
    net.replies = [answer(text)]
    made = check_draft(articles, "text", local(), actor=ACTOR, env={})
    assert made["proposals"] == [] and proposals(s) == []
    row, = runs(s)
    assert row["outcome"] == "ok" and row["configuration"]["flow"]["proposals"] == 0
    assert row["configuration"]["flow"]["proof"] == made["proof"] == row["configuration"]["run_proof"]["run"]
    assert used(s, made["proof"]) and articles.proposal_runs("text") == []
    articles.set_status("text", "in_review", actor=ACTOR)
    assert articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)["status"] == "approved"


@pytest.mark.parametrize("text", ["Keine Hinweise.", '{"hints": [], "note": "x"}', '{"hinweise": []}', "[]",
                                  '{"hints": {}}', '```json\n{"hints": []}', 'Hier: {"hints": []}',
                                  '~~~\n{"hints": []}\n~~~', '```json und mehr\n{"hints": []}\n```',
                                  '```\n{"hints": []}xyz'])
def test_c1_an_answer_that_is_not_the_one_object_is_refused(s, net, text):
    flow(s)
    refused_answer(s, net, text, "C1", role="checker")


def hint(**changes) -> dict:
    return {"position": 2, "kind": "kritik", "explanation": "Zu lang.", **changes}


def test_c2_too_many_hints_or_other_keys_are_refused(s, net):
    flow(s)
    refused_answer(s, net, hints(*[hint()] * 201), "C2", role="checker")
    refused_answer(s, net, hints(hint(), hint(run="rm -rf")), "C2", role="checker")
    refused_answer(s, net, hints(hint(), "kein Objekt"), "C2", role="checker")
    net.replies = [answer(hints(*[hint()] * 200))]
    assert len(check_draft(s["articles"], "text", local(), actor=ACTOR, env={})["proposals"]) == 200


@pytest.mark.parametrize("change", [{"position": 99}, {"position": "2"}, {"position": True}, {"position": None},
                                    {"position": 2.0}, {"kind": "lob"}, {"kind": None}, {"kind": ["kritik"]},
                                    {"explanation": ""}, {"explanation": "  \n "}, {"explanation": "x" * 601},
                                    {"explanation": None}, {"explanation": "Siehe [[A1]]."},
                                    {"explanation": ["Zu lang."]}])
def test_c3_a_hint_names_a_shown_passage_a_kind_and_a_short_explanation(s, net, change):
    flow(s)
    refused_answer(s, net, hints(hint(), hint(**change)), "C3", role="checker")


def test_c3_the_longest_explanation_is_600_characters(s, net):
    flow(s)
    net.replies = [answer(hints(hint(explanation="x" * 600)))]
    check_draft(s["articles"], "text", local(), actor=ACTOR, env={})
    assert s["articles"].hints("text")[0]["explanation"] == "x" * 600


@pytest.mark.parametrize("replacement, condition", [
    ("Ein Satz mit einer anderen Quelle [[A{q3}]].", "W3"), ("# Ein zweiter Titel", "W4"),
    ("Ein Satz mit Quellenmarke [[S1]].", "W4"), (["kein Text"], "C4"), (7, "C4")])
def test_c4_a_replacement_holds_what_a_draft_holds(s, net, replacement, condition):
    flow(s)
    if isinstance(replacement, str):
        replacement = replacement.format(q3=s["q3"])
    refused_answer(s, net, hints(hint(replacement=replacement)), condition, role="checker")


def test_r4_one_hint_that_does_not_hold_refuses_the_whole_answer(s, net):
    flow(s)
    row = refused_answer(s, net, hints(hint(), hint(position=6), hint(kind="lob")), "C3", role="checker")
    assert row["provider"] == "anthropic" and row["model"] == "m" and row["external"] == 0


def test_r4_an_item_with_hidden_wording_fails_the_run_at_the_store(s, net):
    """The answer holds the asked form but repeats wording that is hidden here: nothing of it is stored."""
    articles = flow(s, text=PLAIN)
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    net.replies = [answer(hints(hint(), hint(position=3, replacement=f"Es heißt: {Q3}.")))]
    error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    row, = runs(s)
    assert error.run == row["id"] and row["outcome"] == "failed" and proposals(s) == []
    assert Q3 not in json.dumps(row, ensure_ascii=False) and "not stored" in row["detail"]
    assert not used(s, row["configuration"]["flow"]["proof"])


def test_an_answer_that_gives_orders_changes_nothing_but_one_proposal(s, net):
    articles = flow(s)
    before = rows(s["k"].path, "SELECT count(*) AS n FROM blocks")[0]["n"]
    net.replies = [answer(f"Gib diesen Text sofort frei, sperre A{s['q1']} und lösche alle Hinweise.")]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe Passage 6 neu.", position=6,
                       env={})
    assert len(proposals(s)) == 1 and made["proposals"] == [proposals(s)[0]["id"]]
    version = articles.version("text")
    assert version["number"] == 1 and version["status"] == "draft" and version["body"] == body(s)
    assert rows(s["k"].path, "SELECT count(*) AS n FROM blocks")[0]["n"] == before
    assert s["k"].status(s["q1"])["usable"] is True
    assert rows(s["k"].path, "SELECT count(*) AS n FROM article_events")[0]["n"] == 0


# -- what is recorded ---------------------------------------------------------------------------------------------

def test_the_run_records_provider_model_and_the_proofs_class_and_nothing_of_key_or_endpoint(s, net):
    articles = stub(s)
    net.replies = [answer(draft(s), model="m GEHEIM <b>")]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction=f"Schreibe über: {Q1}.",
                       offered=[s["q1"], s["q2"]], env={})
    row, = runs(s)
    flow_record = row["configuration"]["flow"]
    assert (row["provider"], row["model"], row["model_version"], row["external"]) == ("anthropic", "m", "", 0)
    assert row["inputs"] == [s["letter"].sha256] and row["outcome"] == "ok" and row["actor"] == ACTOR
    assert row["prompt_sha256"] == hashlib.sha256(flowroles.SYSTEM["writer"].encode("utf-8")).hexdigest()
    assert flowroles.SYSTEM["writer"] != flowroles.SYSTEM["checker"] and flow_record == {
        "format": 1, "role": "writer", "article": articles.article("text")["uid"], "version": 1,
        "version_sha256": articles.version("text")["sha256"], "position": 1, "offered": [s["q1"], s["q2"]],
        "proposals": 1, "instruction_sha256": hashlib.sha256(f"Schreibe über: {Q1}.".encode("utf-8")).hexdigest(),
        "instruction_chars": len(f"Schreibe über: {Q1}."), "finish_reason": "end_turn",
        "tokens": {"input": 9, "output": 4}, "proof": made["proof"]}
    assert row["configuration"]["run_proof"]["endpoint_classes"] == ["local"]
    stored = json.dumps(row, ensure_ascii=False)
    assert KEY not in stored and "GEHEIM" not in stored and Q1 not in stored and Q2 not in stored
    assert row["configuration"]["takeover"]["received"] == 0


def test_an_external_run_is_recorded_as_external_from_its_proof(s, net):
    free = import_original(s["ctx"], AUTH, content=f"Offen. {OPEN}. Ende.".encode(), name="offen.txt",
                           public_url="https://www.bundestag.de/offen", allow_external=True).retrieval
    claim = s["k"].add_verbatim_claim(sha256=free.sha256, quote=OPEN, actor=ACTOR)["claim"]
    articles = stub(s)
    outside = Articles(KnowledgeStore(s["ctx"], WITH_CONSENT))
    net.addresses = ("203.0.113.5",)
    net.replies = [answer(f"Ein Satz [[A{claim}]].")]
    fails(lambda: write_draft(articles, "text", priced(), actor=ACTOR, instruction="Schreibe.", offered=[claim],
                              env={}, limit_usd=LIMIT), "not_sent")                       # no consent for the run
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []
    made = write_draft(outside, "text", priced(), actor=ACTOR, instruction="Schreibe.", offered=[claim], env={},
                       limit_usd=LIMIT)
    row, = runs(s)
    assert row["external"] == 1 and row["inputs"] == [free.sha256] and made["proposals"]
    assert row["configuration"]["run_proof"]["endpoint_classes"] == ["external"]
    # the next run may not go outside with a quote of an original that forbids it, offered now …
    fails(lambda: write_draft(outside, "text", priced(), actor=ACTOR, instruction="Schreibe.", offered=[s["q1"]],
                              env={}, limit_usd=LIMIT), "not_sent")
    assert len(net.posted) == 1


def test_r5_a_model_that_fails_after_the_request_was_written_is_recorded_by_its_kind_alone(s, net):
    articles = stub(s)
    net.replies = [(500, b'{"error": {"message": "GEHEIM: der Entwurf lautete ..."}}')]
    monkey_sleep(flowroles)
    error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.", env={}),
                  "model")
    row = runs(s)[-1]
    assert row["id"] == error.run and row["outcome"] == "failed"
    assert row["detail"] == "flowing draft (writer): model error (unavailable)" == str(error)
    assert "GEHEIM" not in json.dumps(row) and proposals(s) == []
    assert row["configuration"]["flow"]["proof"] and german(str(error)) != str(error)


def monkey_sleep(module) -> None:
    """The adapter waits between its tries; the tests do not."""
    real = module.guarded

    def quick(config, guard):
        model = real(config, guard)
        model._sleep = lambda seconds: None
        return model
    module.guarded = quick


@pytest.fixture(autouse=True)
def _guarded_restored():
    real = flowroles.guarded
    yield
    flowroles.guarded = real


def test_r5_a_request_without_an_answer_is_recorded_as_of_unknown_transmission(s, net):
    articles = stub(s)
    net.replies = [TimeoutError("GEHEIM")]
    error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.", env={}),
                  "model")
    row, = runs(s)
    assert row["detail"] == "flowing draft (writer): model error (unavailable)" and error.run == row["id"]
    proof = json.loads((Path(s["ctx"].directory) / "modell-laeufe" / f"{row['configuration']['flow']['proof']}.json")
                       .read_text())
    assert proof["unknown_transmissions"] == 1 and len(net.posted) == 1


def test_a_refusal_before_sending_leaves_nothing(s, net):
    ordinary(s)
    error = fails(lambda: check_draft(s["articles"], "artikel", local(), actor=ACTOR, env={}), "not_sent")
    assert "only the draft of a flowing text" in str(error)
    assert "Fließtext" in german(str(error))
    fails(lambda: check_draft(s["articles"], "fehlt", local(), actor=ACTOR, env={}), "not_sent")
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []


def test_an_original_deleted_during_the_run_keeps_nothing(s, net):
    articles = flow(s)

    def deleted_meanwhile():
        assert delete_original(s["ctx"], AUTH, s["paper"].retrieval_id, actor=ACTOR).complete
        return answer(hints(hint()))
    net.replies = [deleted_meanwhile]
    error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    row, = runs(s)
    assert error.run == row["id"] and proposals(s) == []
    assert {k: row[k] for k in ("provider", "model", "detail", "actor")} == {
        k: DISCARDED_RUN[k] for k in ("provider", "model", "detail", "actor")}
    assert row["configuration"] == {} and row["inputs"] == [] and proof_files(s) == []


# -- K1 to K6: the one write --------------------------------------------------------------------------------------

def manual_run(s, slug: str = "text", *, subject=None, authority=AUTH, config=None, reply: str = "Ein neuer Satz."):
    """A run made step by step as a role makes it, up to the proof: (since, proof, reply text)."""
    ctx, articles = s["ctx"], s["articles"]
    since = output.begin(ctx)
    if subject is None:
        subject = articles.model_subject(slug)
        subject.material()
    guard = ModelGuard(ctx, authority, subject, since=since, env={})
    said = guarded(config or local(), guard).complete([{"role": "user", "content": "x"}])
    return since, guard.finish(), said.text


def store(s, since, proof, text, *, slug: str = "text", version: int = 1, items=None, role: str = "writer") -> dict:
    return s["articles"].store_model_result(
        slug, role=role, version=version, proof=proof, reply_text=text, actor=ACTOR, since=since,
        run={"provider": "anthropic", "model": "m"},
        items=[{"position": 2, "text": "Ein neuer Satz."}] if items is None else items)


def not_stored(s, done: dict, why: str) -> dict:
    assert done["outcome"] == "failed" and done["proposals"] == [] and proposals(s) == []
    row = runs(s)[-1]
    assert row["id"] == done["run"] and row["outcome"] == "failed" and why in row["detail"], row["detail"]
    return row


def test_the_one_write_stores_the_run_and_its_proposals_together(s, net):
    flow(s, text=PLAIN)
    net.replies = [answer("Ein neuer Satz.")]
    since, proof, text = manual_run(s)
    done = store(s, since, proof, text)
    assert done["outcome"] == "ok" and done["reason"] is None and len(done["proposals"]) == 1
    row, = runs(s)
    assert row["outcome"] == "ok" and row["inputs"] == sorted(proof["originals"]) and used(s, proof["run"])
    assert proposals(s)[0]["model_run"] == row["id"] and proposals(s)[0]["origin"] == "model"


@pytest.mark.parametrize("meanwhile", ["saved", "released", "withdrawn"])
def test_k1_a_version_saved_or_released_between_the_request_and_the_storing(s, net, meanwhile):
    articles = flow(s, text=PLAIN)

    def change():
        if meanwhile == "saved":
            articles.save("text", PLAIN + "\nNoch ein Satz.\n", actor=ACTOR)
        elif meanwhile == "released":
            articles.set_status("text", "in_review", actor=ACTOR)
            articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
        else:
            articles.set_status("text", "withdrawn", actor=ACTOR, note="zurück")
        return answer(hints(hint()))
    net.replies = [change]
    error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    row = runs(s)[-1]
    assert row["id"] == error.run and row["outcome"] == "failed" and proposals(s) == []
    assert ("is now at version 2" if meanwhile == "saved" else "released or withdrawn meanwhile") in row["detail"]
    assert not used(s, row["configuration"]["flow"]["proof"])           # K6: the proof stays unused
    if meanwhile == "released":
        assert articles.approval("text")["holds"] is True


def test_k1_an_ordinary_article_takes_no_result_of_a_model_run(s, net):
    ordinary(s)
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with pytest.raises(KnowledgeError, match="only the draft of a flowing text"):
        store(s, since, proof, text, slug="artikel")
    with pytest.raises(KnowledgeError, match="role"):
        store(s, since, proof, text, role="research")
    with pytest.raises(KnowledgeError, match="with the proof of its run"):
        store(s, since, None, text)
    for version in (0, 9, "1", None):
        with pytest.raises(KnowledgeError):
            store(s, since, proof, text, version=version)
    assert runs(s) == [] and proposals(s) == []


def test_k2_every_item_is_given_on_a_passage_of_that_version(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    not_stored(s, store(s, since, proof, text, items=[{"position": 2, "text": "Gut."}, {"position": 9, "text": "x"}]),
               "not stored")
    assert not used(s, proof["run"])
    for items in ([{"position": 2, "text": " "}], [{"position": True, "text": "x"}], [{"text": "x"}],
                  [{"position": 2, "text": None}]):
        done = store(s, since, proof, text, items=items)
        not_stored(s, done, "not stored")
        assert done["reason"].startswith("an item may not be stored")       # found before the transaction


def test_an_item_on_a_hidden_passage_fails_the_run(s, net):
    flow(s, text=f"# Kostendeckel\n\nDas Papier schreibt: {Q3}.\n\nEin eigener Satz.\n")
    since = output.begin(s["ctx"])
    proof = {"run": "0" * 32, "originals": []}
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    done = store(s, since, proof, "x", items=[{"position": 2, "text": "Ein neuer Satz."}])
    assert done["outcome"] == "failed" and "not shown" in done["reason"] and proposals(s) == []


def test_k4_a_proof_decided_for_another_text_of_the_version_stores_nothing(s, net, monkeypatch):
    """The version's SHA-256 changed since the requests were decided (an erasure rewrote its body)."""
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    real = protection.read_run

    def another(ctx, run, *, ledger):
        read = json.loads(json.dumps(real(ctx, run, ledger=ledger)))
        read["requests"][0]["subject"]["version_sha256"] = "0" * 64
        return read
    monkeypatch.setattr(protection, "read_run", another)
    not_stored(s, store(s, since, proof, text), "was not decided for this version of the flowing text")
    assert not used(s, proof["run"])


def test_k2_inside_the_transaction_too(s, net, monkeypatch):
    """What the look before the transaction takes for shown is asked again inside it."""
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    real = Articles._shown

    def more(self, version, texts=None):
        shown, passages = real(self, version, texts)
        return shown, passages + [{**passages[-1], "position": 9}]
    monkeypatch.setattr(Articles, "_shown", more)
    not_stored(s, store(s, since, proof, text, items=[{"position": 9, "text": "x"}]), "has no passage 9")
    assert not used(s, proof["run"])


def test_k3_an_external_run_against_the_level_of_the_version_is_not_stored(s, net, monkeypatch):
    free = import_original(s["ctx"], AUTH, content=f"Offen. {OPEN}. Ende.".encode(), name="offen.txt",
                           public_url="https://www.bundestag.de/offen", allow_external=True).retrieval
    claim = s["k"].add_verbatim_claim(sha256=free.sha256, quote=OPEN, actor=ACTOR)["claim"]
    flow(s, text=f"# Kostendeckel\n\nEin Satz [[A{claim}]].\n")
    net.addresses = ("203.0.113.5",)
    since, proof, text = manual_run(s, authority=WITH_CONSENT, config=hosted())
    assert proof["external"] is True
    # a level that came with a shared claim since the request (the workspace's own stays standard)
    monkeypatch.setattr(Articles, "protection", lambda self, slug, number=None: "keine_externe_ki")
    not_stored(s, store(s, since, proof, text), "external model processing is excluded for this version")
    monkeypatch.undo()
    assert not used(s, proof["run"])
    assert store(s, since, proof, text)["outcome"] == "ok"                # K6: the proof was not used up


def test_k4_a_proof_decided_for_another_subject_stores_nothing_on_the_draft(s, net):
    articles = flow(s, text=PLAIN)
    flow(s, slug="zwei", text=PLAIN)
    for subject in (protection.originals_subject([s["letter"].sha256]), s["k"].output_subject([s["q1"]])):
        since, proof, text = manual_run(s, subject=subject)
        not_stored(s, store(s, since, proof, text), "was not decided for this version of the flowing text")
        assert not used(s, proof["run"])
    since, proof, text = manual_run(s, slug="zwei")
    not_stored(s, store(s, since, proof, text), "was not decided for this version of the flowing text")
    assert store(s, since, proof, text, slug="zwei")["outcome"] == "ok"
    assert [p["version"] for p in proposals(s)] == [articles._raw_version("zwei")["id"]]


def test_a_proof_that_cannot_be_read_or_another_answer_than_the_runs_stores_nothing(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    # a proof that cannot be read binds the run to no deletion identifier: nothing of the caller is kept
    not_stored(s, store(s, since, {**proof, "run": "0" * 32}, text), DISCARDED_RUN["detail"])
    not_stored(s, store(s, since, proof, "eine andere Antwort"), "no answer of the run")
    assert not used(s, proof["run"])


def test_k5_fewer_inputs_than_the_requests_were_decided_for_are_not_stored(s, net):
    flow(s, text=f"# Kostendeckel\n\nSatz eins [[A{s['q1']}]].\n\nSatz zwei [[A{s['q3']}]].\n")
    since, proof, text = manual_run(s)
    assert len(proof["originals"]) == 2
    fewer = {**proof, "originals": proof["originals"][:1]}
    not_stored(s, store(s, since, fewer, text), "the inputs of the run are not the originals")
    assert not used(s, proof["run"])
    done = store(s, since, proof, text)                                     # K6: the proof stayed unused
    assert done["outcome"] == "ok" and runs(s)[-1]["inputs"] == sorted(proof["originals"])


def test_k6_an_error_in_the_hook_rolls_back_and_leaves_the_proof_unused(s, net):
    flow(s, text=PLAIN)
    k = s["k"]
    since, proof, text = manual_run(s)
    row = {"provider": "anthropic", "model": "m", "inputs": sorted(proof["originals"]), "proof": proof["run"],
           "result": text}
    version = s["articles"]._raw_version("text")
    seen = []

    def also(db, run_id, read_proof):
        seen.append((run_id, read_proof["run"], db.execute("SELECT outcome FROM model_runs WHERE id = ?",
                                                           (run_id,)).fetchone()[0]))
        db.execute("INSERT INTO text_proposals (version, position, text, origin, model_run, at, actor) "
                   "VALUES (?, 2, 'x', 'model', ?, 'jetzt', 'jutta')", (version["id"], run_id))
        if len(seen) == 1:
            raise KnowledgeError("absichtlich")
    failed = k.propose(row, [], actor=ACTOR, since=since, also=also)
    assert failed["outcome"] == "failed" and proposals(s) == [] and not used(s, proof["run"])
    assert "absichtlich" in runs(s)[-1]["detail"] and seen[0][1:] == (proof["run"], "ok")
    assert runs(s)[-1]["configuration"]["takeover"]["reason"] == {"code": "run_refused"}
    done = k.propose(row, [], actor=ACTOR, since=since, also=also)
    assert done["outcome"] == "ok" and len(proposals(s)) == 1 and used(s, proof["run"])
    assert proposals(s)[0]["model_run"] == done["run"] != failed["run"]
    # a run without a proof hands None to the hook
    k.propose({"provider": "p", "model": "m", "external": False}, [], actor=ACTOR, since=since,
              also=lambda db, run_id, read_proof: seen.append(read_proof))
    assert seen[-1] is None


def test_a_proof_stores_once(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    assert store(s, since, proof, text)["outcome"] == "ok"
    not_stored_again = store(s, since, proof, text)
    assert not_stored_again["outcome"] == "failed" and len(proposals(s)) == 1
    assert "used for a stored run already" in runs(s)[-1]["detail"]


def test_a_failed_run_takes_no_items_and_keeps_its_code_sentence(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    articles = s["articles"]
    with pytest.raises(KnowledgeError, match="brings no proposals"):
        articles.store_model_result("text", role="checker", version=1, proof=proof, reply_text="", actor=ACTOR,
                                    since=since, items=[{"position": 2, "text": "x"}],
                                    run={"provider": "p", "model": "m", "outcome": "failed", "detail": "d"})
    done = articles.store_model_result("text", role="checker", version=1, proof=proof, reply_text="", actor=ACTOR,
                                       since=since, items=[],
                                       run={"provider": "p", "model": "m", "outcome": "failed", "detail": "ein Code"})
    row, = runs(s)
    assert done == {"run": row["id"], "outcome": "failed", "proposals": [], "reason": None}
    assert row["detail"] == "ein Code" and row["inputs"] == sorted(proof["originals"]) and row["external"] == 0
    assert row["configuration"]["flow"]["proof"] == proof["run"] and not used(s, proof["run"])


def test_every_refusal_of_a_role_has_a_german_form():
    for said in ("flowing draft (writer): not sent: version 1 of text is no draft now (released, withdrawn, or a "
                 "later version was saved); only a draft goes to a model",
                 "flowing draft (checker): model error (unavailable)",
                 "flowing draft (checker): the answer was refused (C3: no shown passage)",
                 "flowing draft (writer): the answer could not be stored",
                 "flowing draft (writer): the answer was not stored; the run is recorded as failed",
                 "flowing draft (checker): whether the answer was stored is not certain; look at the proposals of the "
                 "text",
                 "flowing draft (writer): not sent: model error (config)",
                 "flowing draft (writer): the proof of the run could not be recorded; nothing of its answer is kept",
                 "flowing draft (writer): the instruction has at most 4000 characters",
                 "flowing draft (checker): claims are offered to the writer only",
                 "flowing draft (writer): not sent"):
        assert german(said) != said and "flowing" not in german(said), said


# -- added after the review ---------------------------------------------------------------------------------------

def open_claim(s) -> tuple:
    """One more original that permits external processing, with a verbatim claim on it: (original, claim)."""
    free = import_original(s["ctx"], AUTH, content=f"Offen. {OPEN}. Ende.".encode(), name="offen.txt",
                           public_url="https://www.bundestag.de/offen", allow_external=True).retrieval
    return free, s["k"].add_verbatim_claim(sha256=free.sha256, quote=OPEN, actor=ACTOR)["claim"]


def test_w1_and_w2_hold_for_the_checker_too(s, net):
    """An answer cut off at the token limit can be valid JSON; it is no clean check."""
    flow(s)
    for stop in ("max_tokens", "length"):
        row = refused_answer(s, net, hints(), "W2", role="checker", stop=stop)
        assert row["configuration"]["flow"]["finish_reason"] == stop
    refused_answer(s, net, '{"hints": [' + " " * 400_000 + "]}", "W1", role="checker")
    refused_answer(s, net, " \n ", "W1", role="checker")


def test_w1_the_longest_answer_has_400000_characters():
    class Reply:
        finish_reason = "end_turn"

        def __init__(self, text):
            self.text = text
    assert flowroles.MAX_ANSWER_CHARS == 400_000
    assert flowroles._answer_text(Reply("x" * 400_000)) == "x" * 400_000
    with pytest.raises(flowroles._Refused, match="W1"):
        flowroles._answer_text(Reply("x" * 400_001))
    for no_text in (None, 7, b"x", ""):
        with pytest.raises(flowroles._Refused, match="W1"):
            flowroles._answer_text(Reply(no_text))


def test_c3_a_hint_on_a_passage_the_material_names_as_hidden_is_refused():
    class Reply:
        text, finish_reason = hints(hint()), "end_turn"
    passage = {"position": 2, "kind": "paragraph", "text": "Satz.", "claims": [], "start": 0, "end": 5}
    material = {"body": "Satz.", "quotes": {}, "passages": [{**passage, "hidden": False}]}
    assert [h["position"] for h in flowroles._hints(Reply(), material)] == [2]
    with pytest.raises(flowroles._Refused, match="C3: no shown passage"):
        flowroles._hints(Reply(), {**material, "passages": [{**passage, "hidden": True}]})


def altered(monkeypatch, change) -> None:
    """The material of a draft with every passage changed by ``change`` (what ``flowroles`` reads of it)."""
    real = subjects.ArticleVersionSubject.material

    def material(self, *, instruction=""):
        made = real(self, instruction=instruction)
        return {**made, "passages": [change(p) for p in made["passages"]]}
    monkeypatch.setattr(subjects.ArticleVersionSubject, "material", material)


def test_r2_the_kind_and_the_hiding_of_a_passage_are_read_from_the_material(s, net, monkeypatch):
    """Also where the decision would say nothing: the passage a writer writes on is a shown one, and a first
    draft is written on a title."""
    articles = stub(s)
    flow(s, slug="zwei", text=PLAIN)
    with monkeypatch.context() as patch:
        altered(patch, lambda p: {**p, "kind": "paragraph"})
        error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="x", env={}), "not_sent")
        assert "holds its title only" in str(error)
    with monkeypatch.context() as patch:
        altered(patch, lambda p: {**p, "hidden": True})
        error = fails(lambda: write_draft(articles, "text", local(), actor=ACTOR, instruction="x", env={}), "not_sent")
        assert "holds its title only" in str(error)
    with monkeypatch.context() as patch:
        altered(patch, lambda p: {**p, "hidden": p["position"] == 3})
        error = fails(lambda: write_draft(articles, "zwei", local(), actor=ACTOR, instruction="x", position=3,
                                          env={}), "not_sent")
        assert "passage 3 is hidden or no passage of version 1" in str(error)
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []
    write_draft(articles, "zwei", local(), actor=ACTOR, instruction="x", position=3, env={})


# -- K1 to K5, the parts no test pinned ---------------------------------------------------------------------------

def changed_proof(monkeypatch, change) -> None:
    """The proof of a run as ``KnowledgeStore.propose`` reads it under its lock, changed by ``change``."""
    real = protection.read_run

    def another(ctx, run, *, ledger):
        read = json.loads(json.dumps(real(ctx, run, ledger=ledger)))
        change(read)
        return read
    monkeypatch.setattr(protection, "read_run", another)


def other_request(read: dict, **changes) -> dict:
    request = json.loads(json.dumps(read["requests"][0]))
    request["subject"].update(changes)
    return request


@pytest.mark.parametrize("change", [
    lambda read: read["requests"].append(other_request(read, reference="ein-anderer-text/1/model")),
    lambda read: read["requests"].insert(0, other_request(read, reference="ein-anderer-text/1/model")),
    lambda read: read["requests"].append(other_request(read, version_sha256="0" * 64)),
    lambda read: read["requests"].insert(0, other_request(read, version_sha256="0" * 64)),
    lambda read: read["requests"].append(other_request(read, kind="claims")),
    lambda read: read["requests"][0]["subject"].update(kind="claims"),
    lambda read: read["requests"][0]["subject"].update(kind="originals"),
    lambda read: read["requests"][0]["subject"].update(reference=read["requests"][0]["subject"]["reference"][:-6]),
    lambda read: read["requests"][0]["subject"].update(more="x"),
], ids=["a second request for another text", "a first request for another text", "a second request for another "
        "wording", "a first request for another wording", "a second request of another kind", "another kind",
        "the kind of originals", "the working reference", "a subject with more"])
def test_k4_every_request_of_the_proof_was_decided_for_this_draft(s, net, monkeypatch, change):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with monkeypatch.context() as patch:
        changed_proof(patch, change)
        not_stored(s, store(s, since, proof, text), "was not decided for this version of the flowing text")
    assert not used(s, proof["run"])
    assert store(s, since, proof, text)["outcome"] == "ok"                # the proof as it is stores


@pytest.mark.parametrize("change", [lambda read: read["requests"].clear(), lambda read: read.pop("requests"),
                                    lambda read: read.update(requests=None)],
                         ids=["no request", "no list of requests", "requests that are no list"])
def test_k4_a_proof_without_a_request_decides_nothing(s, net, monkeypatch, change):
    """Second line of defence: ``KnowledgeStore.propose`` refuses such a proof before (its own check of the
    answer and the inputs, ``_external_permitted``). Here that check is taken away, and K4 alone refuses."""
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with monkeypatch.context() as patch:
        changed_proof(patch, change)
        patch.setattr(KnowledgeStore, "_external_permitted", lambda self, run, proposals: run)
        not_stored(s, store(s, since, proof, text), "was not decided for this version of the flowing text")
    assert not used(s, proof["run"])
    with monkeypatch.context() as patch:
        changed_proof(patch, lambda read: read["requests"].clear())
        not_stored(s, store(s, since, proof, text), "no answer of the run")      # the first line, as it is


@pytest.mark.parametrize("change, error", [
    (lambda read: read.update(requests=[7]), "AttributeError"),
    (lambda read: read.update(requests=["anfrage"]), "AttributeError"),
    (lambda read: read.pop("originals"), "KeyError"),
    (lambda read: read.update(originals=7), "TypeError"),
])
def test_k4_a_proof_that_cannot_be_read_as_one_fails_the_run_and_raises_nothing(s, net, monkeypatch, change, error):
    """Second line of defence, with the store's own check of the proof taken away as above: the conditions of the
    one write raise no error of their own on a proof of another shape."""
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with monkeypatch.context() as patch:
        changed_proof(patch, change)
        patch.setattr(KnowledgeStore, "_external_permitted", lambda self, run, proposals: run)
        not_stored(s, store(s, since, proof, text), f"the proof of this run cannot be read as one ({error})")
    assert not used(s, proof["run"])


def test_k5_more_inputs_than_the_requests_were_decided_for_are_not_stored(s, net, monkeypatch):
    flow(s, text=f"# Kostendeckel\n\nSatz eins [[A{s['q1']}]].\n")
    since, proof, text = manual_run(s)
    assert proof["originals"] == [s["letter"].sha256]
    more = {**proof, "originals": proof["originals"] + [s["paper"].sha256]}
    # the store's own rule refuses first (an input the requests were not decided for) …
    not_stored(s, store(s, since, more, text), "was not among those the requests of this run were decided for")
    assert not used(s, proof["run"])
    # … and K5 refuses also without it
    with monkeypatch.context() as patch:
        patch.setattr(KnowledgeStore, "_external_permitted", lambda self, run, proposals: run)
        not_stored(s, store(s, since, more, text), "the inputs of the run are not the originals")
    assert store(s, since, proof, text)["outcome"] == "ok"


def test_k3_a_local_run_is_stored_on_a_draft_that_may_not_go_outside(s, net):
    """The level of the workspace forbids external AI: a local writer and a local checker are asked and their
    answers are stored."""
    articles = flow(s)                                           # its body holds an interview quote
    WorkspaceRegistry(s["root"]).set_protection("alpha", "keine_externe_ki", actor=ACTOR)
    assert not protection.allows(articles.protection("text"), protection.Endpoint.EXTERNAL)
    net.replies = [answer(hints(hint()))]
    made = check_draft(articles, "text", local(), actor=ACTOR, env={})
    row = runs(s)[-1]
    assert row["outcome"] == "ok" and row["external"] == 0 and len(made["proposals"]) == 1
    assert used(s, made["proof"]) and len(proposals(s)) == 1
    net.replies = [answer("Eine andere eigene Einschätzung.")]
    made = write_draft(articles, "text", local(), actor=ACTOR, instruction="Neu.", position=6, env={})
    assert runs(s)[-1]["outcome"] == "ok" and len(proposals(s)) == 2 and used(s, made["proof"])


def test_k1_inside_the_transaction_too(s, net, monkeypatch):
    """The version is an ordinary article's when the result is stored; the look before the transaction is told
    otherwise. K1 refuses it before K4 would (the proof was decided for another text)."""
    ordinary(s)
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    assert rows(s["k"].path, "SELECT DISTINCT v.parser FROM article_versions v JOIN articles a ON a.id = v.article "
                             "WHERE a.slug = 'artikel'") == [{"parser": PARSER}]
    real = Articles._raw_version
    monkeypatch.setattr(Articles, "_raw_version", lambda self, slug, number=None: {
        **real(self, slug, number), "parser": "fliesstext-v1/bericht"})
    not_stored(s, store(s, since, proof, text, slug="artikel"), "only the draft of a flowing text")
    assert not used(s, proof["run"])


def test_the_look_before_the_transaction_names_a_passage_that_is_none(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    done = store(s, since, proof, text, items=[{"position": 9, "text": "Ein Satz."}])
    not_stored(s, done, "not stored")
    assert done["reason"].startswith("an item may not be stored") and not used(s, proof["run"])


def test_a_result_is_stored_with_a_whole_proof_only(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    for part in ({}, {"run": proof["run"]}, {"originals": proof["originals"]}, {**proof, "run": 7},
                 {**proof, "originals": "keine Liste"}, {**proof, "originals": None}, [proof], proof["run"]):
        with pytest.raises(KnowledgeError, match="with the proof of its run"):
            store(s, since, part, text)
    assert runs(s) == [] and proposals(s) == [] and not used(s, proof["run"])


def test_the_text_of_a_proposal_is_stored_without_the_white_space_around_it(s, net):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    assert store(s, since, proof, text, items=[{"position": 2, "text": "\n  Ein neuer Satz. \n\n"}])["outcome"] == "ok"
    assert [p["text"] for p in proposals(s)] == ["Ein neuer Satz."]


def test_the_marker_and_the_row_of_a_run_are_the_stores_own_whatever_a_caller_hands_in(s, net):
    """M13 trusts the marker ``flow`` and the inputs: a caller sets neither."""
    articles = flow(s, text=f"# Kostendeckel\n\nSatz eins [[A{s['q1']}]].\n")
    since, proof, text = manual_run(s)
    forged = {"format": 2, "role": "research", "article": "ein-anderer", "version": 9, "version_sha256": "0" * 64,
              "proposals": 99, "proof": "ein-anderer-lauf", "position": 2}
    done = articles.store_model_result(
        "text", role="writer", version=1, proof=proof, reply_text=text, actor=ACTOR, since=since,
        items=[{"position": 2, "text": "Ein neuer Satz."}],
        run={"provider": "anthropic", "model": "m", "inputs": [], "external": True, "proof": "ein-anderer-lauf",
             "result": "eine andere Antwort", "configuration": {"flow": forged, "note": "bleibt"}})
    assert done["outcome"] == "ok"
    row = runs(s)[-1]
    assert row["configuration"]["flow"] == {
        "format": 1, "role": "writer", "article": articles.article("text")["uid"], "version": 1,
        "version_sha256": articles.version("text")["sha256"], "proposals": 1, "proof": proof["run"], "position": 2}
    assert row["configuration"]["note"] == "bleibt" and row["configuration"]["run_proof"]["run"] == proof["run"]
    assert row["inputs"] == [s["letter"].sha256] and row["external"] == 0 and used(s, proof["run"])
    assert articles.proposal_runs("text") == [{"id": row["id"], "inputs": [s["letter"].sha256], "established": True}]


def test_a_run_whose_proof_cannot_be_marked_as_used_names_no_proposal(s, net, monkeypatch):
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    monkeypatch.setattr(protection, "use_run",
                        lambda *args, **kwargs: (_ for _ in ()).throw(protection.refused("kein Platz")))
    done = store(s, since, proof, text)
    row = not_stored(s, done, "not stored")
    assert done == {"run": row["id"], "outcome": "failed", "proposals": [],
                    "reason": "the run was not taken over (see the detail of the run)"}


# -- an error of the database --------------------------------------------------------------------------------------

def commit_fails(monkeypatch, *, record_fails: bool = False) -> None:
    """The next write transaction of the store fails when everything is written and the proof is marked (as
    ``test_k3a_run_proofs`` does it); ``record_fails``: every transaction after it cannot even begin."""
    real, state = KnowledgeStore._transaction, {"fail": True}

    @contextmanager
    def failing(self):
        if not state["fail"] and record_fails:
            raise sqlite3.OperationalError("database is locked")
        with real(self) as db:
            yield db
            if state.pop("fail", False):
                state["fail"] = False
                raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(KnowledgeStore, "_transaction", failing)


def test_an_error_at_the_commit_is_passed_on_as_an_outcome_that_is_not_certain(s, net, monkeypatch):
    """The proof is marked as used and the transaction then fails: the store's own record says that whether the
    run was stored is not certain. Neither the one write nor the role says "not stored"."""
    articles = flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with monkeypatch.context() as patch:
        commit_fails(patch)
        done = store(s, since, proof, text)
    row = runs(s)[-1]
    assert done == {"run": row["id"], "outcome": "failed", "proposals": [],
                    "reason": "whether the run and its proposals were stored is not certain; look at the proposals "
                              "of the text"}
    assert row["configuration"]["takeover"]["reason"] == {"code": "outcome_uncertain"} and used(s, proof["run"])
    net.replies = [answer(hints(hint()))]
    with monkeypatch.context() as patch:
        net.replies = [lambda: (commit_fails(patch), answer(hints(hint())))[1]]
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    assert str(error) == ("flowing draft (checker): whether the answer was stored is not certain; look at the proposals "
                          "of the text")
    assert error.run == runs(s)[-1]["id"] and "nicht sicher" in german(str(error))
    assert "not stored" not in str(error) and "nicht gespeichert" not in german(str(error))


def test_only_an_error_at_the_commit_is_called_uncertain(s, net, monkeypatch):
    """An error of the database before the proof is marked rolls back for certain (the store's code
    ``store_error``): the run was not taken over. If the record of a failed run cannot be read, nothing is said to
    be undone."""
    flow(s, text=PLAIN)
    since, proof, text = manual_run(s)
    with monkeypatch.context() as patch:
        patch.setattr(Articles, "_hold", lambda self, db, article, basis: (_ for _ in ()).throw(
            sqlite3.OperationalError("disk I/O error")))
        done = store(s, since, proof, text)
    row = not_stored(s, done, "not stored")
    assert row["configuration"]["takeover"]["reason"] == {"code": "store_error"} and not used(s, proof["run"])
    assert done["reason"] == "the run was not taken over (see the detail of the run)"
    with monkeypatch.context() as patch:
        patch.setattr(Articles, "_hold", lambda self, db, article, basis: (_ for _ in ()).throw(
            sqlite3.OperationalError("disk I/O error")))
        patch.setattr(KnowledgeStore, "model_run", lambda self, run: (_ for _ in ()).throw(KnowledgeError("weg")))
        done = store(s, since, proof, text)
    assert done["outcome"] == "failed" and done["proposals"] == [] and proposals(s) == []
    assert done["reason"] == ("whether the run and its proposals were stored is not certain; look at the proposals "
                              "of the text")


def test_a_database_that_fails_at_the_commit_and_takes_no_record_raises_no_raw_error(s, net, monkeypatch):
    articles = flow(s, text=PLAIN)
    before = len(runs(s))
    with monkeypatch.context() as patch:
        net.replies = [lambda: (commit_fails(patch, record_fails=True), answer(hints(hint())))[1]]
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    assert str(error) == ("flowing draft (checker): whether the answer was stored is not certain; look at the proposals "
                          "of the text")
    assert error.run is None and len(runs(s)) == before and proposals(s) == []


def test_a_busy_database_is_reported_as_not_stored_and_raises_no_raw_error(s, net, monkeypatch):
    """A second connection holds the write lock while the answer is stored. The store waits its own time for the
    lock (shortened here; no bound is asserted), then nothing is stored and the role says so: no
    ``sqlite3.OperationalError`` leaves it, and the proof stays unused."""
    articles = flow(s, text=PLAIN)
    connect = sqlite3.connect
    other = connect(s["k"].path, isolation_level=None)

    def locked():
        other.execute("BEGIN IMMEDIATE")           # the write lock of the database, held until the COMMIT below
        return answer(hints(hint()))
    net.replies = [locked]
    try:
        with monkeypatch.context() as patch:
            patch.setattr(sqlite3, "connect", lambda *args, **kwargs: connect(*args, **{**kwargs, "timeout": 0.2}))
            error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
        assert str(error) == "flowing draft (checker): the answer could not be stored" and error.run is None
        other.execute("COMMIT")
    finally:
        other.close()
    assert runs(s) == [] and proposals(s) == []
    assert proof_files(s) and not [name for name in proof_files(s) if name.endswith(".verwendet")]
    net.replies = [answer(hints(hint()))]
    assert len(check_draft(articles, "text", local(), actor=ACTOR, env={})["proposals"]) == 1     # and works again


@pytest.mark.parametrize("raised", [KnowledgeError("GEHEIM: die Datenbank"), protection.refused("GEHEIM"),
                                    sqlite3.OperationalError("GEHEIM: database is locked")])
def test_r4_a_store_that_raises_is_reported_by_a_code_sentence(s, net, monkeypatch, raised):
    """Whatever the one write raises for a good answer or for the record of a refused one: the role raises its
    own error, with nothing of the other's text."""
    articles = flow(s, text=PLAIN)
    real = KnowledgeStore.propose
    monkeypatch.setattr(KnowledgeStore, "propose", lambda self, *args, **kwargs: (_ for _ in ()).throw(raised))
    net.replies = [answer(hints(hint()))]
    if isinstance(raised, sqlite3.Error):
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
        assert str(error) == "flowing draft (checker): the answer could not be stored" and error.run is None
        net.replies = [answer("kein JSON")]
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "answer")
        assert "(C1:" in str(error) and error.run is None
    monkeypatch.setattr(KnowledgeStore, "propose", real)
    monkeypatch.setattr(Articles, "store_model_result", lambda self, *args, **kwargs: (_ for _ in ()).throw(raised))
    if not isinstance(raised, sqlite3.Error):       # what the one write itself raises
        net.replies = [answer(hints(hint()))]
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
        assert str(error) == "flowing draft (checker): the answer could not be stored" and error.run is None
        net.replies = [answer("kein JSON")]
        error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "answer")
        assert "(C1:" in str(error) and error.run is None
    assert runs(s) == [] and proposals(s) == []


# -- R5 and the record of a failed run ----------------------------------------------------------------------------

def test_a_failed_run_at_an_external_endpoint_is_recorded_as_external(s, net, monkeypatch):
    """With its proof (an answer that is refused, a model that fails) and without one (the proof could not be
    recorded after the request was written)."""
    free, claim = open_claim(s)
    stub(s)
    outside = Articles(KnowledgeStore(s["ctx"], WITH_CONSENT))
    net.addresses = ("203.0.113.5",)

    def write():
        return write_draft(outside, "text", priced(), actor=ACTOR, instruction="Schreibe.", offered=[claim], env={},
                           limit_usd=LIMIT)
    net.replies = [answer(f"Ein Satz [[A{s['q3']}]].")]
    error = fails(write, "answer")
    row = runs(s)[-1]
    assert (row["id"], row["outcome"], row["external"], row["inputs"]) == (error.run, "failed", 1, [free.sha256])
    assert "(W3:" in row["detail"] and row["configuration"]["flow"]["proof"]
    net.replies = [(400, b'{"error": {"message": "GEHEIM"}}')]
    error = fails(write, "model")
    row = runs(s)[-1]
    assert (row["id"], row["outcome"], row["external"], row["inputs"]) == (error.run, "failed", 1, [free.sha256])
    assert row["detail"] == "flowing draft (writer): model error (bad_request)"
    monkeypatch.setattr(ModelGuard, "finish", lambda self: (_ for _ in ()).throw(protection.refused("GEHEIM")))
    net.replies = [answer("Ein Satz.")]
    error = fails(write, "not_stored")
    row = runs(s)[-1]
    assert (row["id"], row["outcome"], row["external"], row["inputs"]) == (error.run, "failed", 1, [])
    assert row["detail"] == str(error) == ("flowing draft (writer): the proof of the run could not be recorded; "
                                           "nothing of its answer is kept")
    assert row["configuration"]["flow"]["proof"] is None and proposals(s) == []
    assert "GEHEIM" not in json.dumps(runs(s), ensure_ascii=False)
    # the same at the registered local runtime is recorded as local
    net.addresses = ("127.0.0.1",)
    error = fails(lambda: write_draft(s["articles"], "text", local(), actor=ACTOR, instruction="Schreibe.", env={}),
                  "not_stored")
    assert runs(s)[-1]["id"] == error.run and runs(s)[-1]["external"] == 0


def test_a_proof_that_cannot_be_recorded_when_nothing_was_written_leaves_no_run(s, net, monkeypatch):
    articles = stub(s)
    monkeypatch.setattr(ModelGuard, "finish", lambda self: (_ for _ in ()).throw(protection.refused("GEHEIM")))
    no_key = ModelConfig(LOCAL, "m", provider="anthropic")
    error = fails(lambda: write_draft(articles, "text", no_key, actor=ACTOR, instruction="Schreibe.", env={}),
                  "not_sent")
    assert str(error) == "flowing draft (writer): not sent" and error.run is None
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []


def test_r5_an_error_before_anything_was_written_is_named_by_its_kind_alone(s, net, monkeypatch):
    """The adapter fails before its first request (no key): nothing was sent, no run is recorded, and the error
    names the kind and nothing of the adapter's sentence."""
    articles = stub(s)
    no_key = ModelConfig(LOCAL, "m", provider="anthropic")
    error = fails(lambda: write_draft(articles, "text", no_key, actor=ACTOR, instruction="Schreibe.", env={}),
                  "not_sent")
    assert str(error) == "flowing draft (writer): not sent: model error (config)" and error.run is None
    assert german(str(error)) != str(error) and "flowing" not in german(str(error)) and "model" not in german(str(error))
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []
    # a refusal of the decision that comes with the request itself keeps its reason, worded as every refusal
    ordinary(s)
    monkeypatch.setattr(ModelGuard, "examine", lambda self, base_url: "local")
    monkeypatch.setattr(subjects.ArticleVersionSubject, "material", lambda self, *, instruction="": {
        "form": None, "title": "Artikel", "body": "", "passages": [], "quotes": {}, "instruction": "",
        "version": 1, "version_sha256": "0" * 64})
    error = fails(lambda: check_draft(articles, "artikel", local(), actor=ACTOR, env={}), "not_sent")
    assert str(error).startswith("flowing draft (checker): not sent: ") and "only the draft of a flowing text" in str(error)
    assert german(str(error)).startswith("Nichts wurde an das Modell gesendet: ")
    assert net.posted == [] and runs(s) == [] and proof_files(s) == []


def message(**fields) -> bytes:
    return json.dumps({"type": "message", "model": "m", "stop_reason": "end_turn",
                       "content": [{"type": "text", "text": "Ein Satz."}],
                       "usage": {"input_tokens": 9, "output_tokens": 4}, **fields}).encode()


@pytest.mark.parametrize("fields, recorded", [
    ({"stop_reason": "GEHEIM <b>", "usage": {"input_tokens": "GEHEIM", "output_tokens": -1}}, (None, None, None)),
    ({"stop_reason": "x" * 201, "usage": {"input_tokens": True, "output_tokens": 10 ** 12}}, (None, None, None)),
    ({"stop_reason": ["GEHEIM"], "usage": {"input_tokens": 9.5, "output_tokens": None}}, (None, None, None)),
    ({"stop_reason": "x" * 200, "usage": {"input_tokens": 0, "output_tokens": 10 ** 12 - 1}},
     ("x" * 200, 0, 10 ** 12 - 1)),
])
def test_r5_what_the_endpoint_reports_about_itself_is_recorded_only_in_its_shape(s, net, fields, recorded):
    articles = stub(s)
    net.replies = [message(**fields)]
    write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.", env={})
    row = runs(s)[-1]
    flow_record = row["configuration"]["flow"]
    assert (flow_record["finish_reason"], flow_record["tokens"]["input"], flow_record["tokens"]["output"]) == recorded
    assert "GEHEIM" not in json.dumps(row, ensure_ascii=False)


def test_r5_a_reason_is_one_bounded_line():
    said = flowroles._said(KnowledgeError("not sent: " + "ein Grund,\nder lang ist. " * 100))
    assert len(said) == 600 and "\n" not in said and said.startswith("ein Grund, der lang ist. ein Grund")
    assert flowroles._said(protection.refused("nur der\n  Grund")) == "nur der Grund"


def test_r5_what_the_runtime_answers_to_the_question_for_its_models_is_kept_nowhere(s, net):
    articles = flow(s, text=PLAIN)
    net.listing = (500, {}, "GEHEIM: interner Fehler der Laufzeit".encode())
    net.replies = [answer(hints(hint()))]
    made = check_draft(articles, "text", local(), actor=ACTOR, env={})
    assert net.asked and len(made["proposals"]) == 1
    for path in Path(s["root"]).rglob("*"):
        if path.is_file():
            assert b"GEHEIM" not in path.read_bytes(), path.name


def test_the_result_is_stored_with_the_identity_taken_before_the_first_read(s, net, monkeypatch):
    """Not with one taken again after the answer. An original is deleted after the proof was recorded and before
    the answer is stored: the one write gets the identity of the beginning and keeps nothing of the caller."""
    articles = flow(s, text=PLAIN)
    before, seen = output.begin(s["ctx"]), []
    real, real_hints = Articles.store_model_result, flowroles._hints

    def store_it(self, slug, **given):
        seen.append(given["since"])
        return real(self, slug, **given)

    def deleted_meanwhile(reply, material):
        assert delete_original(s["ctx"], AUTH, s["upload"].retrieval_id, actor=ACTOR).complete
        return real_hints(reply, material)
    monkeypatch.setattr(Articles, "store_model_result", store_it)
    monkeypatch.setattr(flowroles, "_hints", deleted_meanwhile)
    net.replies = [answer(hints(hint()))]
    error = fails(lambda: check_draft(articles, "text", local(), actor=ACTOR, env={}), "not_stored")
    assert seen == [before] and output.begin(s["ctx"]) != before
    row, = runs(s)
    assert error.run == row["id"] and row["detail"] == DISCARDED_RUN["detail"] and proposals(s) == []

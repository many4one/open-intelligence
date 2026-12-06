"""K3a (#198, sub-package „Modelllaufnachweise“): what the record of a model run says about the proposals it brought.

Since K3a a new quote has at most 2,000 characters (decision E-3), also when a model proposes it. The owner's
contract for model runs:

- **atomic**: one proposal that is not taken over makes the whole run fail; nothing of it is stored, no proposal is
  shortened and none is dropped on its own;
- the record of the run (its row in ``model_runs``) says how many proposals were handed in (``received``), how many
  were taken over (``accepted``; 0 for a failed run) and, for a failed run, **why** as a fixed code with numbers
  (which proposal, which evidence, its length, the limit), never a wording;
- a later run over the same originals does not change the record of the failed one and names it
  (``previous_run``).

The record stands in the JSON of ``model_runs.configuration`` under ``takeover`` (schema 16 unchanged). A run recorded
before this (no ``takeover``) and the record of constants of a run during which an original was deleted
(``DISCARDED_RUN``) read and verify as before.

Two kinds of test, said at each:

- **new rule**: failed on ``8aadd98`` at its assertion (the record did not exist; a text version was gained for a
  run that failed for an overlong quote);
- **guard**: held on ``8aadd98`` and must hold unchanged.

This file imports nothing the change added, so on ``8aadd98`` every test fails at an assertion, never at an import.
"""

from contextlib import contextmanager
import json
import sqlite3

import pytest

import k3a_faults as faults
from model_runs import proven
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.data import output, protection, sqlite_busy
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import DISCARDED_RUN, KnowledgeStore
from test_knowledge import AUTHORITY, put

LIMIT = 2000
WORDS = [f"w{i:04d}" for i in range(600)]
LONG_TEXT = " ".join(WORDS)                         # 3,599 characters, every word once
OVER_LIMIT = " ".join(WORDS[:334])                  # 2,003 characters
FIRST_TEXT = "Der Verband fordert, den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen."
SECOND_TEXT = "Die Aufsicht schlägt vor, die Positivliste um Aktienfonds und Anleihefonds zu erweitern."
# The fixed codes of a run that was not taken over; written out here, not read from the code under test.
CODES = {"run_failed", "run_refused", "quote_too_long", "proposal_refused", "store_error", "outcome_uncertain"}
NUMBERS = {"proposal", "evidence", "length", "limit"}
TABLES = ("claims", "evidence", "evidence_states", "text_versions", "assessments", "verifications")


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


@pytest.fixture
def knowledge(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


@pytest.fixture
def originals(root):
    return {"first": put(root, FIRST_TEXT, "erste.txt"), "second": put(root, SECOND_TEXT, "zweite.txt"),
            "long": put(root, LONG_TEXT, "lang.txt")}


def sound(originals, name: str) -> dict:
    """A proposal that is taken over: a claim with one quote its original holds."""
    text, quote = {"first": ("Der Verband will einen Kostendeckel.", "den Kostendeckel im Standarddepot"),
                   "second": ("Die Aufsicht will die Positivliste erweitern.", "die Positivliste um Aktienfonds"),
                   "long": ("Das lange Dokument beginnt mit einer Wortfolge.", " ".join(WORDS[400:410]))}[name]
    return {"text": text, "kind": "quellenaussage", "rendering": "sinngemaess",
            "evidence": [{"sha256": originals[name].sha256, "quote": quote}]}


def overlong(originals) -> dict:
    return {"text": "Das lange Dokument zählt Wörter auf.", "kind": "quellenaussage", "rendering": "sinngemaess",
            "evidence": [{"sha256": originals["long"].sha256, "quote": OVER_LIMIT}]}


def a_run(knowledge, proposals, **fields) -> dict:
    """A run with the proof of one answered request over the originals its proposals cite."""
    cited = sorted({e["sha256"] for p in proposals for e in p.get("evidence") or []})
    run = {"provider": "ollama", "model": "m", "configuration": {"temperature": 0}, "external": False,
           "inputs": cited, **fields}
    return proven(knowledge.ctx, knowledge.authority, run, cited, proposals=proposals)


def propose(knowledge, run, proposals) -> dict:
    return knowledge.propose(run, proposals, actor="tester", since=output.begin(knowledge.ctx))


def rows(knowledge, table: str) -> list[tuple]:
    """The rows of a table as they are stored, read without anything the knowledge store does before a read."""
    db = sqlite3.connect(f"file:{knowledge.path}?mode=ro", uri=True)
    try:
        return [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")]
    finally:
        db.close()


def run_row(knowledge, run_id: int) -> tuple:
    return next(row for row in rows(knowledge, "model_runs") if row[0] == run_id)


def takeover(knowledge, run_id: int):
    """The record of the takeover as stored with the run, or None if the run has none."""
    return json.loads(knowledge.model_run(run_id)["configuration"]).get("takeover")


def run_files(knowledge) -> dict[str, bytes]:
    """Every file beside the proofs of the model runs of the workspace, by name."""
    directory = knowledge.ctx.directory / protection.RUNS
    return {path.name: path.read_bytes() for path in sorted(directory.iterdir())}


def plant(knowledge, run_id: int, record) -> None:
    """Write a record of a takeover into the stored run as it stands (a damaged or forged store)."""
    with sqlite3.connect(knowledge.path) as db:
        configuration = json.loads(db.execute("SELECT configuration FROM model_runs WHERE id = ?",
                                              (run_id,)).fetchone()[0])
        configuration["takeover"] = record
        db.execute("UPDATE model_runs SET configuration = ? WHERE id = ?",
                   (json.dumps(configuration, sort_keys=True), run_id))


def run_problems(knowledge) -> list[str]:
    return [line for line in knowledge.verify_store()["problems"] if line.startswith("model run ")]


# -- the run that is taken over ---------------------------------------------------------------------------------

def test_a_run_that_is_taken_over_records_how_many_proposals_it_brought(knowledge, originals):
    """New rule: received = accepted = n, no reason, and the claims name the run."""
    proposals = [sound(originals, "first"), sound(originals, "second"), sound(originals, "long")]
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    assert result["outcome"] == "ok" and len(result["claims"]) == 3
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 3, "accepted": 3, "reason": None,
                                                  "previous_run": None}
    assert [claim[4] for claim in rows(knowledge, "claims")] == [result["run"]] * 3      # claims.model_run
    assert run_problems(knowledge) == []


@pytest.mark.parametrize("with_proof", [True, False], ids=["a run over originals", "a bare record"])
def test_a_run_without_proposals_records_zero_and_zero(knowledge, originals, with_proof):
    """New rule: a run that brought no proposal is taken over with received = accepted = 0."""
    run = {"provider": "ollama", "model": "m", "external": False}
    if with_proof:
        run = proven(knowledge.ctx, knowledge.authority, {**run, "inputs": [originals["first"].sha256]},
                     [originals["first"].sha256], proposals=[])
    result = propose(knowledge, run, [])
    assert result == {"run": result["run"], "claims": [], "outcome": "ok"}
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 0, "accepted": 0, "reason": None,
                                                  "previous_run": None}
    assert rows(knowledge, "claims") == [] and run_problems(knowledge) == []


# -- the atomic contract ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("position", [1, 2, 3], ids=["first", "middle", "last"])
def test_one_overlong_quote_fails_the_whole_run_and_the_record_says_which(knowledge, originals, position):
    """New rule. An earlier run is taken over; then a run of three proposals, one of them with a quote of 2,003
    characters. Nothing of the second run is stored: no claim, no evidence, no evidence state, and no text version
    is gained for the originals its other proposals cite. The record names the code, the proposal, the evidence,
    the length and the limit; the earlier run and what it stored stand as they were, byte for byte."""
    earlier = [sound(originals, "long")]
    kept = propose(knowledge, a_run(knowledge, earlier), earlier)
    assert kept["outcome"] == "ok"
    before = {table: rows(knowledge, table) for table in TABLES}
    kept_row = run_row(knowledge, kept["run"])

    proposals = [sound(originals, "first"), sound(originals, "second")]
    proposals.insert(position - 1, overlong(originals))
    result = propose(knowledge, a_run(knowledge, proposals), proposals)

    assert result["outcome"] == "failed" and result["claims"] == []
    assert {table: rows(knowledge, table) for table in TABLES} == before
    assert knowledge.text_versions_of(originals["first"].sha256) == []
    assert knowledge.text_versions_of(originals["second"].sha256) == []
    assert run_row(knowledge, kept["run"]) == kept_row
    record = takeover(knowledge, result["run"])
    assert record == {"format": 1, "received": 3, "accepted": 0, "previous_run": None,
                      "reason": {"code": "quote_too_long", "proposal": position, "evidence": 1,
                                 "length": len(OVER_LIMIT), "limit": LIMIT}}
    assert knowledge.model_run(result["run"])["outcome"] == "failed"
    assert run_problems(knowledge) == []


def test_the_second_overlong_quote_of_a_proposal_is_named_by_its_number(knowledge, originals):
    """New rule: ``evidence`` counts the evidence of the proposal from 1."""
    proposal = {**overlong(originals), "evidence": [sound(originals, "long")["evidence"][0],
                                                    overlong(originals)["evidence"][0]]}
    proposals = [sound(originals, "first"), proposal]
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    assert takeover(knowledge, result["run"])["reason"] == {
        "code": "quote_too_long", "proposal": 2, "evidence": 2, "length": len(OVER_LIMIT), "limit": LIMIT}
    assert knowledge.text_versions_of(originals["long"].sha256) == []        # refused before anything is read


def test_a_quote_of_exactly_the_limit_is_taken_over(knowledge, originals):
    """Guard: the limit is 2,000 characters of the quote as it is stored (white space counted once)."""
    at_limit = OVER_LIMIT[3:]
    assert len(at_limit) == LIMIT
    proposals = [{**overlong(originals), "evidence": [{"sha256": originals["long"].sha256,
                                                       "quote": at_limit.replace(" ", " \n ")}]}]
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    assert result["outcome"] == "ok" and len(rows(knowledge, "evidence")) == 1


@pytest.mark.parametrize("position", [1, 2, 3], ids=["first", "middle", "last"])
def test_any_other_proposal_that_is_refused_fails_the_whole_run(knowledge, originals, position):
    """New rule for the record, guard for the claims: a proposal a model may not make (an Einordnung) fails the
    run; the record names the proposal and the code, nothing of the run is stored."""
    proposals = [sound(originals, "first"), sound(originals, "second")]
    proposals.insert(position - 1, {"text": "Damit setzt sich die Branche durch.", "kind": "einordnung"})
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    assert result["outcome"] == "failed"
    assert rows(knowledge, "claims") == [] and rows(knowledge, "evidence") == []
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 3, "accepted": 0, "previous_run": None,
                                                  "reason": {"code": "proposal_refused", "proposal": position}}


def test_a_proposal_the_answer_does_not_hold_is_named_by_its_position(knowledge, originals):
    """New rule: a proposal that is not one of the answer of the run fails the run as a refused proposal."""
    answered = [sound(originals, "first"), sound(originals, "second")]
    run = a_run(knowledge, answered)
    handed = [answered[0], {**answered[1], "text": "Die Aufsicht will etwas anderes."}]
    result = propose(knowledge, run, handed)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    assert takeover(knowledge, result["run"])["reason"] == {"code": "proposal_refused", "proposal": 2}
    assert takeover(knowledge, result["run"])["received"] == 2


def test_a_run_the_caller_reports_as_failed_records_that_nothing_was_taken_over(knowledge, originals):
    """New rule: the model failed (a timeout); whatever was handed in with it is counted and not taken over."""
    proposals = [sound(originals, "first")]
    run = {**a_run(knowledge, proposals), "outcome": "failed", "detail": "timeout"}
    result = propose(knowledge, run, proposals)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 1, "accepted": 0, "previous_run": None,
                                                  "reason": {"code": "run_failed"}}
    assert knowledge.model_run(result["run"])["detail"] == "timeout"         # the caller's own note, as before


def test_a_run_without_its_proof_records_that_the_run_was_refused(knowledge, originals):
    """New rule: the run as a whole is not accepted (here: no proof); no proposal is named."""
    proposals = [sound(originals, "first")]
    run = {"provider": "ollama", "model": "m", "external": False, "inputs": [originals["first"].sha256]}
    result = propose(knowledge, run, proposals)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 1, "accepted": 0, "previous_run": None,
                                                  "reason": {"code": "run_refused"}}
    assert "proof of the run" in knowledge.model_run(result["run"])["detail"]       # the wording as before


# -- nothing of a wording in the reason -------------------------------------------------------------------------

def _strings(value) -> list[str]:
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in [k, *_strings(v)]]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [value] if isinstance(value, str) else []


def test_the_reason_holds_a_code_and_numbers_and_no_wording(knowledge, originals):
    """New rule: the reason of every failed run of this file's kinds is ``code`` (one of the fixed codes) and whole
    numbers under fixed names. Neither the quote, the wording of a claim, the answer of the model nor a path of the
    store stands in the record or anywhere in the stored run."""
    secret = "Geheimwortlaut"
    refused = {"text": f"Damit setzt sich die Branche durch, {secret}.", "kind": "einordnung"}
    cases = [[sound(originals, "first"), overlong(originals)], [refused, sound(originals, "first")]]
    for proposals in cases:
        run = a_run(knowledge, proposals)
        result = propose(knowledge, run, proposals)
        record = takeover(knowledge, result["run"])
        assert set(record) == {"format", "received", "accepted", "reason", "previous_run"}
        reason = record["reason"]
        assert reason["code"] in CODES and set(reason) - {"code"} <= NUMBERS
        assert all(type(reason[name]) is int for name in set(reason) - {"code"})
        # every string of the record is one of its fixed field names or the code
        assert sorted(_strings(record)) == sorted(["format", "received", "accepted", "reason", "previous_run",
                                                   *reason, reason["code"]])
        stored = "\x00".join(str(value) for value in run_row(knowledge, result["run"]))
        for wording in (OVER_LIMIT, OVER_LIMIT[:40], WORDS[5], secret, run["result"][:60], "Kostendeckel",
                        str(knowledge.ctx.root), str(knowledge.ctx.directory)):
            assert wording not in stored, wording


# -- a later run over the same originals --------------------------------------------------------------------------

def test_a_later_run_leaves_the_failed_one_as_it_is_and_names_it(knowledge, originals):
    """New rule. A run fails for an overlong quote. The same answer is handed in again without that proposal (the
    proof of a run that stored nothing is not used up), and then a fresh run over the same originals is made. The
    record of the failed run, its proof and the texts of its proof stand byte for byte; each later run names the
    run before it over the same originals, and the two runs of one answer name the same proof."""
    proposals = [sound(originals, "first"), overlong(originals)]
    run = a_run(knowledge, proposals)
    failed = propose(knowledge, run, proposals)
    assert failed["outcome"] == "failed"
    failed_row, files = run_row(knowledge, failed["run"]), run_files(knowledge)
    assert takeover(knowledge, failed["run"])["previous_run"] is None

    again = propose(knowledge, run, proposals[:1])                      # the same answer, the same proof
    assert again["outcome"] == "ok" and len(rows(knowledge, "claims")) == 1
    assert run_row(knowledge, failed["run"]) == failed_row
    after = run_files(knowledge)
    assert {name: after[name] for name in files} == files               # the proof and its texts, unchanged
    assert takeover(knowledge, again["run"]) == {"format": 1, "received": 1, "accepted": 1, "reason": None,
                                                 "previous_run": failed["run"]}
    proof_of = lambda run_id: json.loads(knowledge.model_run(run_id)["configuration"])["run_proof"]["run"]
    assert proof_of(failed["run"]) == proof_of(again["run"]) == run["proof"]

    fresh_run = proven(knowledge.ctx, knowledge.authority,                      # a new answer, a new proof
                       {"provider": "ollama", "model": "m", "external": False, "inputs": run["inputs"]},
                       run["inputs"], proposals=proposals[:1])
    fresh = propose(knowledge, fresh_run, proposals[:1])
    assert fresh["outcome"] == "ok" and proof_of(fresh["run"]) != run["proof"]
    assert takeover(knowledge, fresh["run"])["previous_run"] == again["run"]
    assert run_row(knowledge, failed["run"]) == failed_row
    assert [row[0] for row in rows(knowledge, "model_runs")] == [failed["run"], again["run"], fresh["run"]]
    assert run_problems(knowledge) == []


def test_a_run_over_other_originals_names_no_earlier_run(knowledge, originals):
    """New rule: ``previous_run`` is about the same originals only."""
    first = [sound(originals, "first")]
    one = propose(knowledge, a_run(knowledge, first), first)
    second = [sound(originals, "second")]
    two = propose(knowledge, a_run(knowledge, second), second)
    assert one["outcome"] == two["outcome"] == "ok"
    assert takeover(knowledge, two["run"])["previous_run"] is None


# -- runs recorded before this -----------------------------------------------------------------------------------

def test_a_run_recorded_before_has_no_record_and_reads_and_verifies_as_before(knowledge, originals):
    """New rule for ``previous_run``, guard for the rest. Two rows as the code before wrote them (a run that was
    taken over, with the binding to its proof, and a failed one with its free text) are read, are no problem for
    ``knowledge verify`` and are not changed by a later run, which names the earlier run over the same originals."""
    proposals = [sound(originals, "first")]
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    inputs = json.dumps([originals["first"].sha256])
    with sqlite3.connect(knowledge.path) as db:
        configuration = json.loads(db.execute("SELECT configuration FROM model_runs WHERE id = ?",
                                              (result["run"],)).fetchone()[0])
        configuration.pop("takeover", None)
        db.execute("UPDATE model_runs SET configuration = ? WHERE id = ?",
                   (json.dumps(configuration, sort_keys=True), result["run"]))
        old_failed = db.execute(
            "INSERT INTO model_runs (provider, model, configuration, external, inputs, outcome, detail, at, actor) "
            "VALUES ('ollama', 'm', '{\"temperature\": 0}', 0, ?, 'failed', 'not stored: a new quote may have at "
            "most 2000 characters; this one has 2003', '2026-12-01T10:00:00+00:00', 'tester')",
            (inputs,)).lastrowid
    old = [run_row(knowledge, result["run"]), run_row(knowledge, old_failed)]
    assert takeover(knowledge, result["run"]) is None and takeover(knowledge, old_failed) is None
    assert knowledge.model_run(old_failed)["outcome"] == "failed"
    assert run_problems(knowledge) == []
    assert len(knowledge.claims()) == 1

    later = propose(knowledge, a_run(knowledge, proposals), proposals)
    assert later["outcome"] == "ok"
    assert takeover(knowledge, later["run"])["previous_run"] == old_failed
    assert [run_row(knowledge, result["run"]), run_row(knowledge, old_failed)] == old
    assert run_problems(knowledge) == []


# -- knowledge verify ----------------------------------------------------------------------------------------------

INCONSISTENT = [
    ("more accepted than received", "ok", {"format": 1, "received": 1, "accepted": 2, "reason": None,
                                           "previous_run": None}),
    ("failed with something accepted", "failed", {"format": 1, "received": 2, "accepted": 1, "previous_run": None,
                                                  "reason": {"code": "quote_too_long", "proposal": 2, "evidence": 1,
                                                             "length": 2003, "limit": 2000}}),
    ("failed without a reason", "failed", {"format": 1, "received": 2, "accepted": 0, "reason": None,
                                           "previous_run": None}),
    ("taken over with a reason", "ok", {"format": 1, "received": 1, "accepted": 1, "previous_run": None,
                                        "reason": {"code": "run_failed"}}),
    ("taken over in part", "ok", {"format": 1, "received": 3, "accepted": 1, "reason": None, "previous_run": None}),
    ("a code that is not one of the fixed codes", "failed",
     {"format": 1, "received": 2, "accepted": 0, "previous_run": None, "reason": {"code": "Geheimwortlaut"}}),
    ("a wording where a number belongs", "failed",
     {"format": 1, "received": 2, "accepted": 0, "previous_run": None,
      "reason": {"code": "quote_too_long", "proposal": 2, "evidence": 1, "length": "Geheimwortlaut", "limit": 2000}}),
    ("a field the record does not know", "failed",
     {"format": 1, "received": 2, "accepted": 0, "previous_run": None,
      "reason": {"code": "proposal_refused", "proposal": 2, "wording": "Geheimwortlaut"}}),
    ("an earlier run that is not earlier", "ok", {"format": 1, "received": 1, "accepted": 1, "reason": None,
                                                  "previous_run": 99}),
    ("not a record", "ok", "Geheimwortlaut"),
]


@pytest.mark.parametrize("what, outcome, record", INCONSISTENT, ids=[item[0] for item in INCONSISTENT])
def test_knowledge_verify_reports_a_record_that_contradicts_itself(knowledge, originals, what, outcome, record):
    """New rule: ``knowledge verify`` names the run whose record is inconsistent, with nothing of what stands in
    it; the consistent runs beside it are no problem."""
    proposals = [sound(originals, "first")]
    sound_run = propose(knowledge, a_run(knowledge, proposals), proposals)
    bad = [sound(originals, "second"), overlong(originals)]
    failed_run = propose(knowledge, a_run(knowledge, bad), bad)
    assert run_problems(knowledge) == []
    target = sound_run["run"] if outcome == "ok" else failed_run["run"]
    plant(knowledge, target, record)
    problems = run_problems(knowledge)
    assert len(problems) == 1 and problems[0].startswith(f"model run {target}: ")
    assert "Geheimwortlaut" not in problems[0]


def test_knowledge_verify_reports_a_claim_of_a_run_that_took_nothing_over(knowledge, originals):
    """New rule: a failed run has accepted 0; a claim that names it contradicts its record."""
    proposals = [sound(originals, "first")]
    kept = propose(knowledge, a_run(knowledge, proposals), proposals)
    bad = [overlong(originals)]
    failed = propose(knowledge, a_run(knowledge, bad), bad)
    with sqlite3.connect(knowledge.path) as db:
        db.execute("UPDATE claims SET model_run = ? WHERE model_run = ?", (failed["run"], kept["run"]))
    problems = run_problems(knowledge)
    assert len(problems) == 1 and problems[0].startswith(f"model run {failed['run']}: ")


def test_the_command_knowledge_verify_accepts_new_and_old_records_and_names_an_inconsistent_one(
        root, knowledge, originals, capsys):
    """New rule, through the command line: no problem with runs with and without a record; PROBLEME with the run
    named once its record contradicts itself."""
    proposals = [sound(originals, "first")]
    result = propose(knowledge, a_run(knowledge, proposals), proposals)
    bad = [overlong(originals)]
    propose(knowledge, a_run(knowledge, bad), bad)
    with sqlite3.connect(knowledge.path) as db:
        db.execute("INSERT INTO model_runs (provider, model, configuration, external, inputs, outcome, detail, at, "
                   "actor) VALUES ('ollama', 'm', '{}', 0, '[]', 'failed', 'timeout', '2026-12-01T10:00:00+00:00', "
                   "'tester')")
    arguments = ["verify", "--actor", "tester", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(arguments) == 0
    assert "keine Probleme" in capsys.readouterr().out
    plant(knowledge, result["run"], {"format": 1, "received": 1, "accepted": 2, "reason": None,
                                     "previous_run": None})
    assert knowledge_cli.main(arguments) != 0
    out = capsys.readouterr().out
    assert "PROBLEME" in out and f"model run {result['run']}: " in out


# -- a busy database ------------------------------------------------------------------------------------------------

@contextmanager
def writing_elsewhere(knowledge):
    """Another connection holds the write lock of the knowledge database (a second writer)."""
    holder = sqlite3.connect(knowledge.path, isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        yield
    finally:
        holder.execute("ROLLBACK")
        holder.close()


@pytest.mark.parametrize("kind", ["a run that would be taken over", "a run that fails"])
def test_a_busy_database_while_the_run_is_recorded_stores_nothing_and_says_so(knowledge, originals, monkeypatch,
                                                                             kind):
    """Guard for the convention of ``data/sqlite_busy`` (K3a, #198 4.11), new rule for the record: while another
    connection holds the write lock, the run cannot be recorded; the busy error ends the call, the call says
    „nichts gespeichert“, no run and no claim is stored, and the proof is not used up. The same call afterwards
    records the run with its record."""
    proposals = [sound(originals, "first")] + ([] if kind == "a run that would be taken over"
                                               else [overlong(originals)])
    assert knowledge.claims() == []                             # the database exists before the lock is taken
    run = a_run(knowledge, proposals)
    before = rows(knowledge, "model_runs")
    faults.watch(monkeypatch, faults.Plan(knowledge.path, wait=0.05))
    with writing_elsewhere(knowledge):
        with pytest.raises(sqlite3.OperationalError) as caught:
            with sqlite_busy.call():
                propose(knowledge, run, proposals)
    assert sqlite_busy.is_busy(caught.value)
    assert sqlite_busy.message(caught.value) == sqlite_busy.NOTHING_STORED
    assert rows(knowledge, "model_runs") == before and rows(knowledge, "claims") == []
    assert not (knowledge.ctx.directory / protection.RUNS / f"{run['proof']}.verwendet").exists()

    result = propose(knowledge, run, proposals)
    expected = "ok" if kind == "a run that would be taken over" else "failed"
    assert result["outcome"] == expected
    record = takeover(knowledge, result["run"])
    assert (record["received"], record["accepted"]) == ((1, 1) if expected == "ok" else (2, 0))
    assert run_problems(knowledge) == []


def test_a_database_error_while_the_proposals_are_stored_is_recorded_as_such(knowledge, originals, monkeypatch):
    """New rule: the transaction of the proposals fails with a database error (here: at its begin) and is rolled
    back; the failed run is recorded with the code of a store error and accepted 0."""
    proposals = [sound(originals, "first")]
    run = a_run(knowledge, proposals)
    knowledge.prepare_text(originals["first"].sha256, actor="tester")   # so the next transaction is the run's
    real, state = KnowledgeStore._transaction, {"fail": True}

    @contextmanager
    def failing(self):
        if state.pop("fail", False):
            raise sqlite3.OperationalError("disk I/O error")
        with real(self) as db:
            yield db
    monkeypatch.setattr(KnowledgeStore, "_transaction", failing)
    result = propose(knowledge, run, proposals)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 1, "accepted": 0, "previous_run": None,
                                                  "reason": {"code": "store_error"}}


def test_an_error_at_the_commit_is_recorded_as_an_outcome_that_is_not_certain(knowledge, originals, monkeypatch):
    """New rule: the proof was marked as used and the transaction then failed. Whether the proposals were stored is
    not certain for the caller, so the record of the failed attempt says so: ``accepted`` is not stated (null),
    never 0 and never the number received."""
    proposals = [sound(originals, "first")]
    run = a_run(knowledge, proposals)
    knowledge.prepare_text(originals["first"].sha256, actor="tester")   # so the next transaction is the run's
    real, state = KnowledgeStore._transaction, {"fail": True}

    @contextmanager
    def failing(self):
        with real(self) as db:
            yield db
            if state.pop("fail", False):
                raise sqlite3.OperationalError("disk I/O error")       # everything written, the commit fails
    monkeypatch.setattr(KnowledgeStore, "_transaction", failing)
    result = propose(knowledge, run, proposals)
    assert result["outcome"] == "failed"
    assert takeover(knowledge, result["run"]) == {"format": 1, "received": 1, "accepted": None,
                                                  "previous_run": None, "reason": {"code": "outcome_uncertain"}}
    assert "not certain" in knowledge.model_run(result["run"])["detail"]            # the wording as before
    assert run_problems(knowledge) == []


# -- an original deleted during the run (#192 6.10) stays as it is -------------------------------------------------

def test_a_run_during_which_an_original_was_deleted_keeps_the_record_of_constants_only(knowledge, originals):
    """Guard: nothing the caller handed in is kept, not even how many proposals there were; the row is the record
    of constants (``DISCARDED_RUN``) with an empty configuration, and ``knowledge verify`` has no problem with
    it."""
    proposals = [sound(originals, "first"), overlong(originals)]
    run = a_run(knowledge, proposals)
    since = output.begin(knowledge.ctx)
    assert delete_original(knowledge.ctx, AUTHORITY, originals["second"].retrieval_id, actor="tester").complete
    result = knowledge.propose(run, proposals, actor="tester", since=since)
    assert result["outcome"] == "failed" and rows(knowledge, "claims") == []
    stored = knowledge.model_run(result["run"])
    assert stored["configuration"] == "{}" and stored["inputs"] == "[]"
    assert stored["detail"] == DISCARDED_RUN["detail"] and stored["provider"] == DISCARDED_RUN["provider"]
    assert run_problems(knowledge) == []

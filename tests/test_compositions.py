"""Bounded compositions through the existing installed Runtime and authority gates."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import pytest

from open_intelligence.analysis import composition_summary, first_analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import Operation
from open_intelligence.runtime.compositions import COMPOSITIONS, Dependency, order
from open_intelligence.runtime.definition import (
    Limits, define_run, local_policy, reselect_composition, reselect_dataset,
)
from open_intelligence.runtime.local_components import select
from open_intelligence.runtime.local_datasets import LOCAL_DATASETS
from open_intelligence.runtime.presentation import WITHHELD, render_json, render_text
from open_intelligence.runtime.records import Outcome, encode
from open_intelligence.runtime.runner import PreflightRefusal, RetryableError, run

ROOT = Path(__file__).resolve().parents[1]


def definition(**kwargs):
    return define_run(ROOT, actor="composition-tests", authorization_basis="explicit test harness/v1",
                      composition=kwargs.pop("composition", "sequential-review"), **kwargs)


def execute(d, provider=None, **kwargs):
    p = local_policy(d)
    return run(d, policy_provider=provider or (lambda _: p), **kwargs)


def step(r, name):
    return next(s for s in r.steps if s.work == name)


def deny(p, component, operation):
    return replace(p, authorization=replace(p.authorization, grants=frozenset(
        g for g in p.authorization.grants if (g.component, g.operation) != (component, operation))))


@pytest.mark.parametrize("composition", tuple(COMPOSITIONS))
@pytest.mark.parametrize("dataset", tuple(LOCAL_DATASETS))
def test_sequential_and_fanin_real_consumption_and_provenance(composition, dataset, monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **kw: pytest.fail("offline execution required"))
    d = definition(composition=composition, dataset=dataset)
    captured = []
    original = composition_summary.summarize
    def capture(inputs, decision, **kwargs):
        captured.append((inputs, decision))
        return original(inputs, decision, **kwargs)
    monkeypatch.setattr(composition_summary, "summarize", capture)
    before = tuple(s.path.read_bytes() for s in d.sources)
    r = execute(d)
    assert r.outcome == Outcome.SUCCESS and r.fulfilled
    assert tuple(s.work for s in r.steps) == order(d.composition)
    assert tuple(s.path.read_bytes() for s in d.sources) == before
    works = ("compare",)
    if composition == "sequential-review":
        inputs, decision = captured[0]
        assert inputs == (r.artifact("compare")["interpretation"],)
        assert inputs[0] is r.artifact("compare")["interpretation"]
        assert decision.eligible and decision.contract.consumer.component == composition_summary.COMPONENT
        summary = r.artifact("summarize")["interpretation"]
        assert summary.claim_ids == inputs[0].claim_ids
        assert summary.adapter == composition_summary.COMPONENT
        assert summary.context.operation_id == step(r, "summarize").attempts[0].identity
        assert d.identity + "/compare" in step(r, "summarize").attempts[0].input_refs
        assert step(r, "summarize").required_steps == (d.identity + "/compare",)
        works += ("summarize",)
    else:
        assert not captured
        decision = r.artifact("compare")["exploratory"]
        claims = tuple(r.artifact("admit-" + c).claim for c in "ab")
        assert decision.eligible and decision.inputs == claims
        assert claims[0].proposal.identity != claims[1].proposal.identity
        assert claims[0].proposal.evidence.location.version != claims[1].proposal.evidence.location.version
        assert step(r, "compare").required_steps == tuple(d.identity + "/admit-" + c for c in "ab")
        assert tuple(s.work for s in r.steps).index("acquire-b") < tuple(s.work for s in r.steps).index("extract-a")
    assert all(not r.artifact(w)["strict"].eligible for w in works)
    assert r.semantic_support.startswith("unassessed") and r.human_acceptance.startswith("not performed")
    assert r.usage.extraction_requests == 2 and r.usage.comparison_requests == 1
    assert r.usage.adapter_invocations == (3 if composition == "branched-review" else 4)
    assert r.usage.retained_bytes == len(r.journal_bytes()) <= 1024 * 1024
    journal = json.loads(render_json(r, policy=local_policy(d)))
    assert journal["definition"]["composition"]["steps"]
    assert journal["policy_history"] and journal["definition"]["components"]
    assert "use --json" in render_text(r, policy=local_policy(d))
    assert "Attempt 1:" not in render_text(r, policy=local_policy(d))


def test_definitions_frozen_reconstructible_and_have_no_executable_locations():
    c = COMPOSITIONS["branched-review"]
    with pytest.raises(FrozenInstanceError):
        c.version = "2"
    with pytest.raises(FrozenInstanceError):
        c.steps[0].identity = "changed"
    with pytest.raises(TypeError):
        COMPOSITIONS["arbitrary"] = c
    data = json.loads(encode(c))
    assert data["profile"] and data["constraints"] and data["datasets"]
    assert all(s["component"] for s in data["steps"] if s["identity"] not in ("preflight", "present"))
    assert not any(x in encode(c).decode() for x in ("https:", ".py", "__import__", "authorization", "grants"))


@pytest.mark.parametrize("case,expected", [
    ("duplicate", "duplicate composition"), ("invalid", "invalid composition step"),
    ("missing", "missing required"), ("cycle", "cycle"),
    ("contract", "incompatible dependency"), ("duplicate-edge", "duplicate required"),
])
def test_invalid_graph_refused_before_any_work(case, expected, monkeypatch):
    d = definition()
    items = list(d.composition.steps)
    if case == "duplicate":
        items[1] = replace(items[1], identity=items[0].identity)
    elif case == "invalid":
        items[1] = replace(items[1], identity="../../execute.py")
    elif case == "missing":
        items[1] = replace(items[1], required=(Dependency("missing", "validated-run/v1"),))
    elif case == "cycle":
        items[0] = replace(items[0], required=(Dependency(items[1].identity, items[1].output_contract),))
    elif case == "contract":
        items[1] = replace(items[1], required=(Dependency("preflight", "invented-support/v1"),))
    else:
        items[1] = replace(items[1], required=items[1].required * 2)
    d = replace(d, composition=replace(d.composition, steps=tuple(items)))
    monkeypatch.setattr(first_analysis, "extract", lambda *a, **kw: pytest.fail("work started"))
    with pytest.raises(PreflightRefusal) as e:
        execute(d)
    assert not e.value.analytical_execution_started
    assert expected in "; ".join(e.value.reasons)


def test_order_is_stable_and_uses_dependencies_not_input_sequence():
    c = COMPOSITIONS["branched-review"]
    reversed_steps = replace(c, steps=tuple(reversed(c.steps)))
    scheduled = order(reversed_steps)
    assert scheduled == order(reversed_steps)
    for s in c.steps:
        assert all(scheduled.index(d.step) < scheduled.index(s.identity) for d in s.required)
    assert scheduled.index("acquire-b") < scheduled.index("acquire-a")  # declaration tie-break


@pytest.mark.parametrize("field,value", [
    ("version", "2"), ("identity", "arbitrary-import"), ("profile", "new mandate"),
    ("interface", "python/eval"), ("datasets", ()), ("constraints", ()),
])
def test_untrusted_definition_cannot_replace_accepted_profile(field, value):
    d = definition()
    with pytest.raises(PreflightRefusal):
        execute(replace(d, composition=replace(d.composition, **{field: value})))


def fail_first_source(path, limit):
    from open_intelligence.data.local_sources import read_local
    if path.name == "source-a.txt":
        raise OSError("controlled fixture branch read failure")
    return read_local(path, limit)


def test_branch_failure_continues_independent_work_blocks_fanin():
    d = definition(reader=fail_first_source)
    r = execute(d, reader=fail_first_source)
    assert r.outcome == Outcome.PARTIAL_SUCCESS and not r.fulfilled
    assert step(r, "acquire-a").status == "FAILED"
    assert "source IO unavailable" == step(r, "acquire-a").reason
    assert step(r, "acquire-a").attempts[0].reason == step(r, "acquire-a").reason
    assert step(r, "admit-b").status == "SUCCESS"
    assert r.artifact("admit-b").claim.proposal.value == "2001"
    assert step(r, "compare").status == step(r, "summarize").status == "BLOCKED"
    assert not step(r, "summarize").attempts and r.artifact("summarize") is None
    assert "compare" in step(r, "summarize").reason
    assert r.artifact("acquire-b").complete
    text = render_text(r, policy=local_policy(d))
    assert "PARTIAL_SUCCESS" in text and "UNFULFILLED" in text
    assert "no conclusion from missing inputs" in text and "2001" in text
    assert "FAILED: acquire-a" in text and "summarize" in text
    assert json.loads(render_json(r, policy=local_policy(d)))["fulfilled"] is False


@pytest.mark.parametrize("boundary", ["compare", "summarize"])
@pytest.mark.parametrize("operation", [Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE])
def test_current_downstream_component_authority_revalidated(boundary, operation):
    d = definition()
    p = local_policy(d)
    component = first_analysis.COMPARISON_ADAPTER if boundary == "compare" else composition_summary.COMPONENT
    denied = deny(p, component, operation)
    r = execute(d, lambda b: denied if b == boundary else p)
    assert step(r, boundary).status == "BLOCKED"
    assert r.artifact(boundary)["interpretation"] is None
    assert not r.fulfilled
    assert r.artifact("admit-b").claim is not None
    assert r.policy_history[step(r, boundary).attempts[-1].policy_index].boundary == boundary


@pytest.mark.parametrize("boundary", ["compare", "summarize"])
@pytest.mark.parametrize("kind", ["pack", "restriction", "purpose", "no-authority", "retention"])
def test_downstream_restrictions_purpose_pack_and_retention(boundary, kind):
    d = definition()
    p = local_policy(d)
    if kind == "pack":
        pack = first_analysis.PACK if boundary == "compare" else first_analysis.PACK
        denied = deny(p, pack, Operation.REFERENCE)
    elif kind == "restriction":
        denied = replace(p, restrictions=(replace(p.restrictions[0], allowed_operations=frozenset()), p.restrictions[1]))
    elif kind == "purpose":
        denied = replace(p, authorization=replace(p.authorization, purpose="another purpose"))
    elif kind == "retention":
        denied = replace(p, retain_provenance=False)
    else:
        denied = replace(p, authorization=None)
    r = execute(d, lambda b: denied if b == boundary else p)
    assert step(r, boundary).status == "BLOCKED" and not r.fulfilled
    assert r.artifact("admit-b").claim


@pytest.mark.parametrize("component", [first_analysis.COMPARISON_ADAPTER, composition_summary.COMPONENT])
def test_composition_is_not_an_authority_grant(component):
    d = definition()
    denied = deny(local_policy(d), component, Operation.CONSUME)
    with pytest.raises(PreflightRefusal):
        execute(d, lambda _: denied)


@pytest.mark.parametrize("kind", ["summary", "compare", "source", "purpose"])
def test_text_and_json_withhold_restricted_derived_context(kind):
    d = definition()
    p = local_policy(d)
    r = execute(d)
    if kind in ("summary", "compare"):
        component = composition_summary.COMPONENT if kind == "summary" else first_analysis.COMPARISON_ADAPTER
        denied = deny(p, component, Operation.CONSUME)
    elif kind == "source":
        denied = replace(p, restrictions=(replace(p.restrictions[0], allowed_operations=frozenset()), p.restrictions[1]))
    else:
        denied = replace(p, authorization=replace(p.authorization, purpose="denied"))
    assert render_text(r, policy=denied) == WITHHELD
    data = render_json(r, policy=denied)
    assert "withheld" in data
    assert not any(s in data for s in ("1998", "2001", "source-a", d.actor, d.identity))


@pytest.mark.parametrize("limits,field", [
    (Limits(adapter_invocations=3), "adapter"),
    (Limits(comparison_requests=0), "comparison"),
    (Limits(extraction_requests=1), "extraction"),
    (Limits(retained_bytes=384 * 1024), "retained"),
])
def test_shared_budget_exhaustion_overrides_continuation(limits, field):
    d = definition(limits=limits)
    r = execute(d)
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert field in "; ".join(r.violations)
    assert r.usage.adapter_invocations <= limits.adapter_invocations
    assert r.usage.retained_bytes <= limits.retained_bytes
    assert r.artifact("summarize") is None


@pytest.mark.parametrize("field,value", [("seconds", 61), ("adapter_invocations", 7),
    ("extraction_requests", 3), ("comparison_requests", 2), ("retries_per_request", 2),
    ("retained_bytes", 2 * 1024 * 1024), ("external_calls", 1)])
def test_composing_cannot_raise_existing_ceilings(field, value):
    d = definition(limits=replace(Limits(), **{field: value}))
    with pytest.raises(PreflightRefusal):
        execute(d)


def test_retries_share_global_invocation_budget_and_keep_history(monkeypatch):
    real_comparison, real_summary = first_analysis.compare, composition_summary.summarize
    calls = {"compare": 0, "summarize": 0}
    def retry_once(name, real):
        def wrapped(*args, **kwargs):
            calls[name] += 1
            if calls[name] == 1:
                raise RetryableError("payload must not leak")
            return real(*args, **kwargs)
        return wrapped
    monkeypatch.setattr(first_analysis, "compare", retry_once("compare", real_comparison))
    monkeypatch.setattr(composition_summary, "summarize", retry_once("summarize", real_summary))
    r = execute(definition(limits=Limits(adapter_invocations=5)))
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert r.usage.adapter_invocations == 5
    assert len(step(r, "compare").attempts) == len(step(r, "summarize").attempts) == 2
    attempts = step(r, "compare").attempts
    assert attempts[0].task_fingerprint == attempts[1].task_fingerprint
    assert attempts[0].input_refs == attempts[1].input_refs
    assert attempts[0].outcome == "FAILED" and attempts[1].outcome == "SUCCESS"
    assert calls == {"compare": 2, "summarize": 1}
    assert "payload must not leak" not in r.journal_bytes().decode()


def test_cancellation_at_downstream_boundary_overrides_independent_continuation():
    d = definition()
    p = local_policy(d)
    stop = False
    def provider(boundary):
        nonlocal stop
        stop = boundary == "compare"
        return p
    r = execute(d, provider, cancelled=lambda: stop)
    assert r.outcome == Outcome.CANCELLED and not r.fulfilled
    assert r.artifact("admit-b").claim
    assert step(r, "compare").attempts[0].outcome == "CANCELLED"
    assert step(r, "summarize").status == "NEVER_EXECUTED"


def test_one_deadline_covers_downstream_work(monkeypatch):
    real = composition_summary.summarize
    def slow(*args, **kwargs):
        time.sleep(2)
        return real(*args, **kwargs)
    monkeypatch.setattr(composition_summary, "summarize", slow)
    d = definition(limits=Limits(seconds=1.5))
    start = time.monotonic()
    r = execute(d)
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not r.fulfilled
    assert time.monotonic() - start < 2.5
    assert r.artifact("admit-b").claim
    assert step(r, "summarize").attempts[-1].outcome == "BUDGET_EXHAUSTED"
    assert not any(signal.getitimer(signal.ITIMER_REAL))


def test_core_admission_failure_blocks_only_its_dependency_branch(monkeypatch):
    real = admission.evaluate_admission
    def refuse(proposal, **kwargs):
        output = real(proposal, **kwargs)
        if proposal.value == "1998":
            return replace(output, claim=None, validation=replace(output.validation, reasons=("controlled Core refusal",)))
        return output
    monkeypatch.setattr(admission, "evaluate_admission", refuse)
    r = execute(definition())
    assert step(r, "admit-a").status == "FAILED" and r.artifact("admit-a").claim is None
    assert step(r, "admit-b").status == "SUCCESS"
    assert step(r, "compare").status == "BLOCKED"
    assert not step(r, "summarize").attempts and not r.fulfilled
    assert r.outcome == Outcome.PARTIAL_SUCCESS


def test_new_linked_composition_and_dataset_runs_copy_no_results():
    prior = definition(composition="branched-review")
    history = execute(prior)
    original = history.journal_bytes()
    changed = reselect_composition(prior, composition="sequential-review", change_reason="summarize the comparison")
    assert changed.identity != prior.identity and changed.prior_run == prior.identity
    assert changed.fingerprint != prior.fingerprint and changed.evaluation_basis == prior.evaluation_basis
    with pytest.raises(PreflightRefusal):
        execute(changed, lambda _: local_policy(prior))  # lacks summary rights
    result = execute(changed)
    assert result.fulfilled and result.artifact("summarize")
    new_inputs = reselect_dataset(changed, dataset="matching-years", change_reason="new accepted inputs")
    assert new_inputs.composition == changed.composition and new_inputs.prior_run == changed.identity
    result = execute(new_inputs)
    assert result.fulfilled
    assert {result.artifact("admit-" + c).claim.proposal.value for c in "ab"} == {"2010"}
    assert history.journal_bytes() == original
    with pytest.raises(PreflightRefusal):
        execute(prior)
    with pytest.raises(ValueError):
        reselect_composition(prior, composition="branched-review", change_reason=" ")


@pytest.mark.parametrize("composition", tuple(COMPOSITIONS))
@pytest.mark.parametrize("dataset", tuple(LOCAL_DATASETS))
def test_installed_cli_composition(composition, dataset, tmp_path):
    args = [sys.executable, "-m", "open_intelligence", "analyze-fixture", "--actor", "cli-test",
            "--fixture-root", str(ROOT), "--composition", composition, "--dataset", dataset]
    text = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True)
    assert text.returncode == 0, text.stderr + text.stdout
    assert "Selected analysis: " + composition in text.stdout
    data = subprocess.run(args + ["--json"], cwd=tmp_path, capture_output=True, text=True)
    assert data.returncode == 0 and json.loads(data.stdout)["outcome"] == "SUCCESS"


def test_cli_unsupported_combination_is_actionable(tmp_path):
    r = subprocess.run([sys.executable, "-m", "open_intelligence", "analyze-fixture", "--actor", "cli-test",
        "--composition", "branched-review", "--pack", "assertion-inventory"], cwd=tmp_path,
        capture_output=True, text=True)
    assert r.returncode == 2 and "require --pack founding-year" in r.stderr


@pytest.mark.parametrize("boundary", ["compare", "summarize"])
@pytest.mark.parametrize("fault", ["references", "context", "kind", "limits", "output-size"])
def test_downstream_malformed_outputs_fail_closed(boundary, fault, monkeypatch):
    module = first_analysis if boundary == "compare" else composition_summary
    method = "compare" if boundary == "compare" else "summarize"
    real = getattr(module, method)
    def malformed(*a, **kw):
        output = real(*a, **kw)
        if fault == "references":
            return replace(output, claim_ids=())
        if fault == "context":
            return replace(output, context=replace(output.context, operation_id="invented"))
        if fault == "kind":
            return replace(output, kind="established-truth")
        if fault == "limits":
            return replace(output, limitations=composition_summary.LIMITATIONS if boundary == "summarize" else ())
        return replace(output, text="x" * (16 * 1024 + 1))
    monkeypatch.setattr(module, method, malformed)
    r = execute(definition())
    assert step(r, boundary).status == "FAILED"
    assert r.artifact(boundary)["interpretation"] is None
    assert r.artifact("admit-b").claim
    assert not r.fulfilled
    if boundary == "compare":
        assert step(r, "summarize").status == "BLOCKED" and not step(r, "summarize").attempts


@pytest.mark.parametrize("scenario", ["A", "B", "C"])
def test_integration_demonstration_commands(scenario, tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "scripts/demonstrate_compositions.py"),
        "--scenario", scenario, "--actor", "demo-test", "--fixture-root", str(ROOT), "--json"],
        cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    result = json.loads(r.stdout)
    assert result["outcome"] == ("PARTIAL_SUCCESS" if scenario == "C" else "SUCCESS")
    assert result["fulfilled"] == (scenario != "C")
    if scenario == "C":
        assert result["definition"]["io_reader"]["identity"].endswith("branch_failure_reader")
        assert "controlled fixture branch read failure" not in r.stdout  # unsafe exception payload suppressed


def test_unknown_composition_fails_before_definition_or_work():
    with pytest.raises(ValueError, match="choose sequential-review or branched-review"):
        definition(composition="https://execute.invalid")

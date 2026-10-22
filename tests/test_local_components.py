"""Both trusted selections exercise the same Runtime, not independent workflows."""

from dataclasses import FrozenInstanceError, replace
import json
import socket
import subprocess
import sys

import pytest

from open_intelligence.analysis import assertion_inventory, deterministic, first_analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import AssessmentStatus, Component, Operation
from open_intelligence.runtime.definition import (
    Limits, ORIGINALS, REQUIRED, define_run, local_policy, reselect_run,
)
from open_intelligence.runtime.local_components import LOCAL_COMPONENTS, select
from open_intelligence.runtime.presentation import render_json, render_text, WITHHELD
from open_intelligence.runtime.records import Outcome
from open_intelligence.runtime.runner import PreflightRefusal, RetryableError, run


@pytest.fixture(params=tuple(LOCAL_COMPONENTS))
def d(request, tmp_path):
    folder = tmp_path / "fixtures/mvp1/first-analysis"
    folder.mkdir(parents=True)
    for letter, original in zip("ab", ORIGINALS):
        (folder / f"source-{letter}.txt").write_bytes(original)
    return define_run(tmp_path, actor="local-component-tests",
                      authorization_basis="explicit trusted harness grant/v1",
                      selection=request.param)


def execute(d, policy=None, **kwargs):
    provider = policy
    if provider is None:
        p = local_policy(d)
        provider = lambda _: p
    return run(d, policy_provider=provider, **kwargs)


def work(result, name):
    return next(s for s in result.steps if s.work == name)


def deny(p, component, operation):
    return replace(p, authorization=replace(p.authorization, grants=frozenset(
        g for g in p.authorization.grants
        if (g.component, g.operation) != (component, operation))))


def test_both_packs_same_runtime_provenance_and_evaluation_boundary(d, monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("must run offline"))
    result = execute(d)
    b = select(d.selection)
    assert result.fulfilled and result.outcome == Outcome.SUCCESS
    assert tuple(s.work for s in result.steps) == REQUIRED
    claims = tuple(result.artifact("admit-" + letter).claim for letter in "ab")
    for i, c in enumerate(claims):
        assert c.proposal.production.pack == d.selected_pack == b.pack
        assert c.proposal.production.adapter == b.contract.producer == deterministic.COMPONENT
        assert c.admission.context.component == admission.COMPONENT
        assert c.proposal.evidence.quotation == ORIGINALS[i][:-1]
        assert c.semantic_assessment == c.human_review == AssessmentStatus.NOT_PERFORMED
    interpretation = result.artifact("compare")["interpretation"]
    assert interpretation.kind == b.contract.interpretation_kind
    assert interpretation.pack == b.pack and interpretation.adapter == b.contract.consumer
    assert interpretation.claim_ids == tuple(c.proposal.identity for c in claims)
    assert not result.artifact("compare")["strict"].eligible
    assert result.semantic_support.startswith("unassessed")
    assert "no inherited" in d.evaluation_basis
    if d.selection == "assertion-inventory":
        assert "No conflict, consistency or factual correctness conclusion" in interpretation.text
    else:
        assert "potential contradiction" in interpretation.text
    journal = json.loads(render_json(result, policy=local_policy(d)))
    contract = journal["definition"]["component_contract"]
    assert contract["interface"] == "local-analysis/v1"
    assert contract["consumer"]["implementation_digest"] == b.contract.consumer.implementation_digest
    assert contract["consumer_configuration"]
    assert b.contract.consumer.identity in render_text(result, policy=local_policy(d))
    assert result.usage.retained_bytes == len(result.journal_bytes()) <= d.limits.retained_bytes


@pytest.mark.parametrize("change", [
    lambda d: replace(d, selection="os.system"),
    lambda d: replace(d, selection="../../download.py"),
    lambda d: replace(d, selection=None),
    lambda d: replace(d, selected_pack=replace(d.selected_pack, version="99")),
    lambda d: replace(d, selected_pack=replace(d.selected_pack, implementation_digest="0" * 64)),
    lambda d: replace(d, component_contract=None),
    lambda d: replace(d, component_contract=replace(d.component_contract, interface="local-analysis/v2")),
    lambda d: replace(d, component_contract=replace(d.component_contract,
                            producer=Component("arbitrary", "1", "0" * 64))),
    lambda d: replace(d, component_contract=replace(d.component_contract,
                            consumer_configuration=(("support", "self-verified"),))),
    lambda d: replace(d, exploratory_contract=replace(d.exploratory_contract, allow_partial_processing=True)),
    lambda d: replace(d, strict_contract=replace(d.strict_contract, require_established_support=False)),
    lambda d: replace(d, evaluation_basis="component declares Evaluation passed"),
])
def test_incompatible_selection_refused_before_execution(d, change, monkeypatch):
    p = local_policy(d)
    for module in (first_analysis, assertion_inventory):
        monkeypatch.setattr(module, "extract", lambda *a, **k: pytest.fail("no execution"))
    with pytest.raises(PreflightRefusal):
        execute(change(d), policy=lambda _: p)


@pytest.mark.parametrize("target,operation,boundary", [
    ("producer", Operation.PROPOSE, "extract-a"),
    ("consumer", Operation.CONSUME, "compare"),
    ("consumer", Operation.COMBINE, "compare"),
    ("pack", Operation.REFERENCE, "extract-a"),
])
@pytest.mark.parametrize("revoke", [False, True])
def test_denied_selection_never_invokes_component(d, target, operation, boundary, revoke, monkeypatch):
    b, p = select(d.selection), local_policy(d)
    component = b.pack if target == "pack" else getattr(b.contract, target)
    denied = deny(p, component, operation)
    calls = []
    entry = "compare" if boundary == "compare" else "extract"
    actual = getattr(b.executable, entry)
    def spy(*args, **kwargs):
        calls.append(kwargs["context"].operation_id)
        return actual(*args, **kwargs)
    monkeypatch.setattr(b.executable, entry, spy)
    if not revoke:
        with pytest.raises(PreflightRefusal):
            execute(d, policy=lambda _: denied)
        assert calls == []
    else:
        result = execute(d, policy=lambda name: denied if name == boundary else p)
        assert work(result, boundary).status == "BLOCKED"
        assert not any("/" + boundary + "/" in call for call in calls)
        assert not result.fulfilled


def test_source_restrictions_cannot_be_widened_by_current_policy(d, monkeypatch):
    p = local_policy(d)
    restricted = replace(d.sources[0], restrictions=replace(d.sources[0].restrictions,
                         allowed_operations=frozenset({Operation.READ})))
    changed = replace(d, sources=(restricted, d.sources[1]))
    monkeypatch.setattr(select(d.selection).executable, "extract",
                        lambda *a, **k: pytest.fail("no denied extraction"))
    with pytest.raises(PreflightRefusal):
        execute(changed, policy=lambda _: p)


@pytest.mark.parametrize("when", ["preflight", "compare"])
def test_actual_installed_executable_rechecked_before_invocation(d, monkeypatch, tmp_path, when):
    b, p = select(d.selection), local_policy(d)
    wrong = tmp_path / "different-executable.py"
    wrong.write_text("raise RuntimeError('must never be imported')\n")
    def forbidden(*args, **kwargs):
        pytest.fail("changed executable must never be invoked")
    monkeypatch.setattr(b.executable, "compare", forbidden)
    def policy(boundary):
        if boundary == when:
            monkeypatch.setattr(b.executable, "__file__", str(wrong))
        return p
    if when == "preflight":
        with pytest.raises(PreflightRefusal):
            execute(d, policy=policy)
    else:
        result = execute(d, policy=policy)
        assert work(result, "compare").status == "BLOCKED"
        assert result.artifact("compare")["interpretation"] is None


@pytest.mark.parametrize("fault", ["type", "quotation", "producer", "revision", "context", "input"])
def test_invalid_proposal_cannot_use_reported_success_to_bypass_core(d, fault, monkeypatch):
    b = select(d.selection)
    actual = b.executable.extract
    def invalid(*args, **kwargs):
        r = actual(*args, **kwargs)
        if fault == "type":
            return {"admitted": True, "evaluation": "passed"}
        proposal = r.proposal
        if fault == "quotation":
            proposal = replace(proposal, evidence=replace(proposal.evidence, quotation=b"invented"))
        elif fault == "producer":
            proposal = replace(proposal, production=replace(proposal.production, adapter=b.pack))
        elif fault == "revision":
            proposal = replace(proposal, production=replace(proposal.production, fixture_revision="unavailable/v9"))
        elif fault == "context":
            proposal = replace(proposal, context=replace(proposal.context, operation_id="invented-attempt"))
        elif fault == "input":
            return replace(r, input_processing=replace(r.input_processing, processed_bytes=0))
        # Keep the producer's original successful validation: Runtime/Core must disregard it.
        assert r.validation.passed
        return replace(r, proposal=proposal)
    monkeypatch.setattr(b.executable, "extract", invalid)
    result = execute(d)
    assert result.outcome == Outcome.FAILED and not result.fulfilled
    assert result.artifact("admit-a") is None and result.artifact("admit-b") is None
    assert result.artifact("compare")["interpretation"] is None


@pytest.mark.parametrize("fault", ["type", "claims", "pack", "revision", "limits", "oversized"])
def test_invalid_interpretation_never_becomes_success(d, fault, monkeypatch):
    b = select(d.selection)
    actual = b.executable.compare
    def invalid(*args, **kwargs):
        r = actual(*args, **kwargs)
        return {
            "type": lambda: {"evaluation": "passed"},
            "claims": lambda: replace(r, claim_ids=("invented",)),
            "pack": lambda: replace(r, pack=deterministic.COMPONENT),
            "revision": lambda: replace(r, fixture_revision="other/v1"),
            "limits": lambda: replace(r, limitations=()),
            "oversized": lambda: replace(r, text="x" * (32 * 1024)),
        }[fault]()
    monkeypatch.setattr(b.executable, "compare", invalid)
    result = execute(d)
    assert not result.fulfilled and result.outcome == Outcome.PARTIAL_SUCCESS
    assert result.artifact("compare")["interpretation"] is None
    assert work(result, "compare").status == "FAILED"
    assert not result.artifact("compare")["strict"].eligible


@pytest.mark.parametrize("limits", [
    replace(Limits(), adapter_invocations=1),
    replace(Limits(), extraction_requests=1),
    replace(Limits(), comparison_requests=0),
    replace(Limits(), retained_bytes=300 * 1024),
])
def test_both_components_obey_runtime_resources(d, limits):
    result = execute(replace(d, limits=limits))
    assert result.outcome == Outcome.BUDGET_EXHAUSTED and not result.fulfilled
    assert result.usage.adapter_invocations <= limits.adapter_invocations
    assert result.usage.retained_bytes <= limits.retained_bytes
    assert result.violations


def test_retry_and_revocation_are_runtime_controls(d, monkeypatch):
    b, p = select(d.selection), local_policy(d)
    calls = 0
    actual = b.executable.extract
    def transient(processing, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RetryableError()
        return actual(processing, **kwargs)
    monkeypatch.setattr(b.executable, "extract", transient)
    policies = 0
    def policy(boundary):
        nonlocal policies
        if boundary == "extract-a":
            policies += 1
            if policies == 2:
                return deny(p, b.contract.producer, Operation.PROPOSE)
        return p
    result = execute(d, policy=policy)
    attempts = work(result, "extract-a").attempts
    assert len(attempts) == 2 and attempts[0].task_fingerprint == attempts[1].task_fingerprint
    assert attempts[1].adapter_invocations == 0
    assert calls == 2  # first A fails; denied Retry never executes; B executes independently
    assert not result.fulfilled


def test_cancellation_and_current_disclosure_apply_to_both(d):
    result = execute(d, cancelled=lambda: True)
    assert result.outcome == Outcome.CANCELLED and result.usage.adapter_invocations == 0
    p = local_policy(d)
    denied = deny(p, select(d.selection).contract.consumer, Operation.COMBINE)
    assert render_text(result, policy=denied) == WITHHELD
    assert "withheld" in render_json(result, policy=denied)


def test_material_selection_change_new_linked_run_without_inheritance(d):
    old = execute(d)
    historical = old.journal_bytes()
    target = next(k for k in LOCAL_COMPONENTS if k != d.selection)
    changed = reselect_run(d, selection=target, change_reason="compare explicit local analytical behaviors")
    assert changed.identity != d.identity and changed.fingerprint != d.fingerprint
    assert changed.prior_run == d.identity and changed.change_reason
    assert changed.selected_pack != d.selected_pack
    with pytest.raises(FrozenInstanceError):
        changed.selection = d.selection
    with pytest.raises(ValueError):
        reselect_run(d, selection=target, change_reason="")
    # Sharing the proposal adapter does not transfer Pack/consumer authority.
    with pytest.raises(PreflightRefusal):
        execute(changed, policy=lambda _: local_policy(d))
    # Even a fully rebound selection cannot reuse an already executed identity.
    with pytest.raises(PreflightRefusal):
        execute(replace(changed, identity=d.identity))
    current = execute(changed)
    assert current.fulfilled
    assert current.definition.evaluation_basis == d.evaluation_basis
    assert old.journal_bytes() == historical
    assert not current.artifact("compare")["strict"].eligible
    assert current.artifact("compare")["interpretation"].pack == changed.selected_pack


def test_inventory_cli_and_unknown_selection(d):
    if d.selection != "assertion-inventory":
        return
    root = d.sources[0].path.parents[3]
    command = [sys.executable, "-m", "open_intelligence", "analyze-fixture", "--actor", d.actor,
               "--fixture-root", str(root), "--pack", d.selection, "--json"]
    result = subprocess.run(command, capture_output=True, text=True, cwd=root)
    assert result.returncode == 0, result.stderr + result.stdout
    assert json.loads(result.stdout)["definition"]["selection"] == d.selection
    invalid = subprocess.run(command[:-3] + ["--pack", "untrusted.module"], capture_output=True, text=True)
    assert invalid.returncode == 2

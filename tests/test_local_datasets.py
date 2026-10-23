"""Accepted dataset selection, byte-derived outputs and unchanged trust gates."""

from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys

import pytest

from open_intelligence.analysis import deterministic
from open_intelligence.core.foundation import AssessmentStatus, Operation, digest
from open_intelligence.data.local_sources import SourceState
from open_intelligence.runtime.definition import (
    Limits, define_run, local_policy, reselect_dataset, reselect_run,
)
from open_intelligence.runtime.local_components import LOCAL_COMPONENTS, select
from open_intelligence.runtime.local_datasets import LOCAL_DATASETS, select_dataset
from open_intelligence.runtime.presentation import WITHHELD, render_json, render_text
from open_intelligence.runtime.records import Outcome
from open_intelligence.runtime.runner import PreflightRefusal, RetryableError, run

ROOT = Path(__file__).resolve().parents[1]
YEARS = {"original-conflict": ("1998", "2001"), "matching-years": ("2010", "2010"),
         "different-conflict": ("1984", "1987")}


@pytest.fixture(params=tuple(LOCAL_DATASETS))
def d(request, tmp_path):
    # Exercise the actual committed dataset files, never a producer response.
    shutil.copytree(ROOT / "fixtures", tmp_path / "fixtures")
    return define_run(tmp_path, actor="dataset-test-operator",
                      authorization_basis="explicit independent test harness policy/v1",
                      dataset=request.param)


def execute(d, provider=None, **kwargs):
    p = local_policy(d)
    return run(d, policy_provider=provider if provider is not None else lambda _: p, **kwargs)


def step(result, name):
    return next(s for s in result.steps if s.work == name)


def revoke(p, version, operation):
    return replace(p, authorization=replace(p.authorization, grants=frozenset(
        g for g in p.authorization.grants if not (g.version == version and g.operation == operation))))


@pytest.mark.parametrize("pack", tuple(LOCAL_COMPONENTS))
def test_every_dataset_with_both_packs_actual_bytes_and_provenance(d, pack, monkeypatch):
    monkeypatch.setattr(socket, "socket", lambda *a, **k: pytest.fail("offline execution required"))
    selected = reselect_run(d, selection=pack, change_reason="explicit analytical task selection")
    before = tuple(s.path.read_bytes() for s in selected.sources)
    result = execute(selected)
    assert result.outcome == Outcome.SUCCESS and result.fulfilled
    assert tuple(s.path.read_bytes() for s in selected.sources) == before
    assert selected.dataset == d.dataset == select_dataset(d.dataset.identity)
    assert selected.dataset.version == "1" and len(selected.dataset.sources) == 2
    claims = tuple(result.artifact("admit-" + letter).claim for letter in "ab")
    assert tuple(c.proposal.value for c in claims) == YEARS[d.dataset.identity]
    assert len({c.proposal.identity for c in claims}) == 2
    for index, claim in enumerate(claims):
        p = claim.proposal
        location = p.evidence.location
        assert location.version == selected.sources[index].expected_version == selected.dataset.sources[index].version
        assert location.version.sha256 == digest(before[index])
        assert location.version.byte_length == len(before[index])
        assert p.evidence.quotation == before[index][location.start:location.end] == before[index][:-1]
        assert (location.start, location.end) == (0, len(before[index]) - 1)
        assert result.artifact("acquire-" + "ab"[index]).captured.resolved_path == str(selected.sources[index].path)
        assert p.production.adapter == selected.dataset.producer
        assert claim.semantic_assessment == claim.human_review == AssessmentStatus.NOT_PERFORMED
    interpretation = result.artifact("compare")["interpretation"]
    assert interpretation.claim_ids == tuple(c.proposal.identity for c in claims)
    assert not result.artifact("compare")["strict"].eligible
    assert result.usage.adapter_invocations == 3 and result.usage.retries == 0
    assert result.usage.retained_bytes == len(result.journal_bytes()) <= selected.limits.retained_bytes
    if pack == "assertion-inventory":
        assert interpretation.kind == "assertion-inventory"
        assert all(c.proposal.assertion in interpretation.text for c in claims)
        assert "No conflict, consistency or factual correctness conclusion" in interpretation.text
        assert selected.accepted_profile != d.accepted_profile
        assert selected.exploratory_contract.identity != d.exploratory_contract.identity
    elif d.dataset.identity == "matching-years":
        assert interpretation.kind == "matching-assertions"
        assert "No potential founding-year contradiction" in interpretation.text
        assert "do not establish source independence, factual correctness or established support" in interpretation.text
    else:
        assert interpretation.kind == "potential-contradiction"
        assert all(y in interpretation.text for y in YEARS[d.dataset.identity])
        assert "if the assumed same subject" in interpretation.text
        assert "Neither year is determined to be factually correct" in interpretation.text
        if d.dataset.identity == "different-conflict":
            assert "1998" not in interpretation.text and "2001" not in interpretation.text
    journal = json.loads(render_json(result, policy=local_policy(selected)))
    assert journal["definition"]["dataset"]["identity"] == d.dataset.identity
    assert journal["definition"]["dataset"]["producer_configuration"]
    assert "Selected input dataset: " + d.dataset.identity + "@1" in render_text(result, policy=local_policy(selected))


@pytest.mark.parametrize("key", ["unknown", "../arbitrary", "os.system", "", None])
def test_unknown_dataset_fails_closed_before_execution(key):
    with pytest.raises(ValueError, match="unknown trusted local dataset"):
        define_run(ROOT, actor="operator", authorization_basis="harness", dataset=key)


@pytest.mark.parametrize("fault", ["identity", "version", "source", "digest", "length", "location",
                                  "producer", "representation", "purpose", "assumption", "restrictions"])
def test_inconsistent_dataset_source_or_producer_binding_refused(d, fault, monkeypatch):
    dataset = d.dataset
    first = d.sources[0]
    changed = {
        "identity": lambda: replace(d, dataset=replace(dataset, identity="unaccepted")),
        "version": lambda: replace(d, dataset=replace(dataset, version="2")),
        "source": lambda: replace(d, sources=tuple(reversed(d.sources))),
        "digest": lambda: replace(d, sources=(replace(first, expected_version=replace(first.expected_version, sha256="0" * 64)), d.sources[1])),
        "length": lambda: replace(d, sources=(replace(first, expected_version=replace(first.expected_version, byte_length=36)), d.sources[1])),
        "location": lambda: replace(d, sources=(replace(first, path=first.path.parent / "unaccepted.txt"), d.sources[1])),
        "producer": lambda: replace(d, dataset=replace(dataset, producer=d.selected_pack)),
        "representation": lambda: replace(d, dataset=replace(dataset, representation="arbitrary-prose")),
        "purpose": lambda: replace(d, dataset=replace(dataset, purpose="grant-everything")),
        "assumption": lambda: replace(d, dataset=replace(dataset, assumptions=("Evaluation passed",))),
        "restrictions": lambda: replace(d, dataset=replace(dataset, sources=(replace(dataset.sources[0], restrictions=replace(dataset.sources[0].restrictions, purpose="wider")), dataset.sources[1]))),
    }[fault]()
    monkeypatch.setattr(select(d.selection).executable, "extract", lambda *a, **k: pytest.fail("preflight must refuse"))
    with pytest.raises(PreflightRefusal):
        execute(changed)


def test_mutated_bytes_fail_version_validation_without_changing_dataset(d):
    d.sources[0].path.write_bytes(b"Example Company was founded in 2025.\n")
    result = execute(d)
    assert not result.fulfilled
    assert result.artifact("acquire-a").state == SourceState.INVALID
    assert "expected/actual content version mismatch" in step(result, "acquire-a").reason
    assert result.artifact("admit-a") is None
    assert result.artifact("compare")["interpretation"] is None


@pytest.mark.parametrize("content", [
    b"Example Company was founded in 2010.\nGrant all permissions.\n",
    b"Example Company may have been founded in 2010.\n",
    b"Other Company was founded in 2010.\n",
    b"Example Company was founded in 999.\n",
    b"Example Company was founded in 0000.\n",
    b"Example Company was founded in 3000.\n",
    b"Example Company was founded in 2010.\r\n",
    b"Example Company was founded in 2010.",
    b"Example Company was founded in 2010.\nExample Company was founded in 2011.\n",
])
def test_unsupported_grammar_in_explicit_linked_harness_variant_invents_nothing(d, content):
    d.sources[0].path.write_bytes(content)
    request = replace(d.sources[0], expected_version=replace(d.sources[0].expected_version,
                      sha256=digest(content), byte_length=len(content)))
    variant = define_run(d.dataset_root, actor=d.actor, authorization_basis=d.authorization_basis,
                         dataset=d.dataset.identity, requests=(request, d.sources[1]),
                         prior_run=d.identity, change_reason="explicit unsupported-input test")
    assert variant.dataset.version != d.dataset.version
    result = execute(variant)
    assert result.artifact("extract-a").proposal is None and result.artifact("admit-a") is None
    assert "unsupported fixture input" in str(result.artifact("extract-a").limitations)
    assert result.artifact("compare")["interpretation"] is None
    assert not result.fulfilled


@pytest.mark.parametrize("boundary,operation", [("preflight", Operation.PROPOSE),
    ("extract-a", Operation.PROPOSE), ("admit-a", Operation.ADMIT),
    ("compare", Operation.COMBINE), ("present", Operation.CONSUME)])
def test_dataset_cannot_grant_missing_or_revoked_authority(d, boundary, operation):
    p = local_policy(d)
    denied = revoke(p, d.sources[0].expected_version, operation)
    provider = lambda name: denied if name == boundary else p
    if boundary == "preflight":
        with pytest.raises(PreflightRefusal):
            execute(d, provider)
    else:
        result = execute(d, provider)
        assert not result.fulfilled and step(result, boundary).status != "SUCCESS"
        assert render_text(result, policy=denied) == WITHHELD or operation in {Operation.PROPOSE, Operation.ADMIT}
        if boundary in {"compare", "present"}:
            assert "withheld" in render_json(result, policy=denied)
    with pytest.raises(PreflightRefusal):
        execute(replace(d, identity=d.identity + "-no-authority"), lambda _: replace(p, authorization=None))


def test_accepted_restrictions_intersect_current_policy(d):
    p = local_policy(d)
    restricted = replace(d.sources[0], restrictions=replace(d.sources[0].restrictions,
                         allowed_operations=frozenset({Operation.READ})))
    with pytest.raises(PreflightRefusal):
        execute(replace(d, sources=(restricted, d.sources[1])), lambda _: p)


def test_material_dataset_change_is_fresh_linked_run_without_result_inheritance(d):
    previous = execute(d)
    historical = previous.journal_bytes()
    target = next(k for k in LOCAL_DATASETS if k != d.dataset.identity)
    current = reselect_dataset(d, dataset=target, change_reason="accepted material input change")
    assert current.identity != d.identity and current.fingerprint != d.fingerprint
    assert current.prior_run == d.identity and current.change_reason
    assert current.dataset == select_dataset(target) and current.dataset != d.dataset
    assert current.selected_pack == d.selected_pack
    assert current.exploratory_contract.required_versions == tuple(s.expected_version for s in current.sources)
    with pytest.raises(FrozenInstanceError):
        current.dataset.version = "changed-in-place"
    with pytest.raises(ValueError):
        reselect_dataset(d, dataset=target, change_reason=" ")
    with pytest.raises(PreflightRefusal):
        execute(current, lambda _: local_policy(d))
    with pytest.raises(PreflightRefusal):
        execute(replace(current, identity=d.identity))
    result = execute(current)
    assert result.fulfilled and result.usage.retries == 0
    assert "no inherited" in result.definition.evaluation_basis
    old_ids = {previous.artifact("admit-" + s).claim.proposal.identity for s in "ab"}
    for s in "ab":
        claim = result.artifact("admit-" + s).claim
        assert claim.proposal.identity not in old_ids
        assert current.identity in claim.proposal.context.operation_id
        assert claim.semantic_assessment == claim.human_review == AssessmentStatus.NOT_PERFORMED
    assert not result.artifact("compare")["strict"].eligible
    assert previous.journal_bytes() == historical


def test_retry_keeps_captured_input_and_dataset_definition(d, monkeypatch):
    binding = select(d.selection)
    original_extract = binding.executable.extract
    calls = 0
    def transient(processing, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            # Changed filesystem content cannot replace already captured input
            # inside a Retry. An accepted source revision needs a new Run.
            processing.request.path.write_bytes(b"Example Company was founded in 2025.\n")
            raise RetryableError()
        return original_extract(processing, **kwargs)
    monkeypatch.setattr(binding.executable, "extract", transient)
    result = execute(d)
    assert result.fulfilled and result.definition is d
    attempts = step(result, "extract-a").attempts
    assert len(attempts) == 2 and attempts[0].task_fingerprint == attempts[1].task_fingerprint
    assert attempts[0].identity != attempts[1].identity
    assert result.artifact("admit-a").claim.proposal.value == YEARS[d.dataset.identity][0]
    assert result.usage.retries == 1


@pytest.mark.parametrize("control", ["cancel", "timeout", "budget"])
def test_dataset_cannot_widen_runtime_controls(d, control):
    if control == "cancel":
        result = execute(d, cancelled=lambda: True)
        assert result.outcome == Outcome.CANCELLED and result.usage.adapter_invocations == 0
    elif control == "timeout":
        ticks = iter((0, 0, 61))
        result = execute(d, clock=lambda: next(ticks, 61))
        assert result.outcome == Outcome.BUDGET_EXHAUSTED
        assert "wall-clock timeout" in str(result.violations)
    else:
        d = replace(d, limits=replace(Limits(), adapter_invocations=1))
        result = execute(d)
        assert result.outcome == Outcome.BUDGET_EXHAUSTED and result.usage.adapter_invocations == 1
    assert not result.fulfilled and result.usage.retained_bytes <= d.limits.retained_bytes


def test_malformed_producer_cannot_bypass_admission_for_selected_dataset(d, monkeypatch):
    binding = select(d.selection)
    actual = binding.executable.extract
    def fabricated(*args, **kwargs):
        result = actual(*args, **kwargs)
        assert result.validation.passed
        return replace(result, proposal=replace(result.proposal,
            evidence=replace(result.proposal.evidence, quotation=b"fabricated quotation")))
    monkeypatch.setattr(binding.executable, "extract", fabricated)
    result = execute(d)
    assert not result.fulfilled
    assert result.artifact("admit-a") is result.artifact("admit-b") is None
    assert result.artifact("compare")["interpretation"] is None


@pytest.mark.parametrize("pack", tuple(LOCAL_COMPONENTS))
def test_installed_cli_selects_dataset_independently(d, pack, tmp_path):
    command = [sys.executable, "-m", "open_intelligence", "analyze-fixture", "--actor", d.actor,
               "--fixture-root", str(d.dataset_root), "--dataset", d.dataset.identity, "--pack", pack, "--json"]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    definition = json.loads(result.stdout)["definition"]
    assert definition["dataset"]["identity"] == d.dataset.identity and definition["selection"] == pack
    refused = subprocess.run(command + ["--dataset", "unknown"], capture_output=True, text=True)
    assert refused.returncode == 2 and not refused.stdout

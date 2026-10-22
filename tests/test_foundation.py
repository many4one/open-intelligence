"""MVP1-02 component tests. These are not Analysis Runs or model evaluations."""

from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from open_intelligence.analysis import deterministic as producer
from open_intelligence.core import admission
from open_intelligence.core.foundation import (
    AssessmentStatus, Component, ExecutionContext, Grant, Operation,
    SourceIdentity, SourceLocation, SourceRestrictions, SourceVersion,
    TestAuthorization, TestProduction, digest, local_component,
)
from open_intelligence.data import local_sources as sources

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/mvp1/first-analysis"
ORIGINALS = (b"Example Company was founded in 1998.\n", b"Example Company was founded in 2001.\n")
PURPOSE = "mvp1-02-component-test"
CONSUMER = local_component("test-input-consumer", __file__)
TEST_PRODUCER = local_component("controlled-proposal-test-double", __file__)
ALL_OPERATIONS = frozenset(Operation)


def context(component, operation_id, configuration):
    return ExecutionContext(component, operation_id, PURPOSE, configuration)


def acquisition_context(limit=sources.MAX_SOURCE_BYTES):
    return context(sources.COMPONENT, "capture-test", (
        ("max_source_bytes", str(sources.MAX_SOURCE_BYTES)),
        ("max_processed_bytes", str(limit)),
        ("representation", "utf-8-original-bytes"),
    ))


def producer_context():
    return context(producer.COMPONENT, "proposal-test", producer.CONFIGURATION)


def admission_context():
    return context(admission.COMPONENT, "admission-test", (("contract", "mvp1-02-admission/v1"),))


def version(index=0, content=None):
    original = ORIGINALS[index] if content is None else content
    return SourceVersion(SourceIdentity(f"synthetic-source-{index}"), digest(original), len(original))


def request(index=0, *, path=None, content=None):
    return sources.SourceRequest(
        FIXTURES / f"source-{'ab'[index]}.txt" if path is None else path,
        version(index, content), SourceRestrictions(PURPOSE, ALL_OPERATIONS),
    )


def authority(*versions):
    return TestAuthorization("pytest-actor", "explicit synthetic test harness grant/v1", PURPOSE,
        frozenset(Grant(component, op, item) for component in (
            sources.COMPONENT, producer.COMPONENT, admission.COMPONENT, CONSUMER, TEST_PRODUCER,
        ) for op in Operation for item in versions))


def acquire(req, auth, *, limit=sources.MAX_SOURCE_BYTES, reader=sources.read_local):
    return sources.acquire_local(req, context=acquisition_context(limit), authorization=auth,
                                 max_processed_bytes=limit, reader=reader)


def produce(processing, auth, references):
    return producer.propose_founding_year(processing, context=producer_context(),
                                          authorization=auth, references=references)


def admit(proposal, auth, references):
    return admission.evaluate_admission(proposal, context=admission_context(),
                                         authorization=auth, references=references)


def controlled_proposal(base, auth, revision, **changes):
    """Attribute altered test responses to their actual test double, not the adapter."""
    return replace(base, identity=f"controlled-response:{revision}",
                   context=context(TEST_PRODUCER, f"test-double:{revision}",
                                   (("controlled_response", revision),)),
                   production=TestProduction(TEST_PRODUCER, revision),
                   authorization=auth, **changes)


def contract(*, strict=False, count=2, partial=True):
    return admission.EffectiveConsumerContract(
        "test-eligibility-contract", "1", "test harness accepted exact component contract/v1",
        PURPOSE, context(CONSUMER, "consume-test", (("gate", "eligibility/v1"),)),
        tuple(version(index) for index in range(count)),
        allow_unassessed=not strict, require_established_support=strict,
        allow_partial_processing=partial,
    )


@pytest.fixture
def baseline():
    auth = authority(version(0), version(1))
    processed = tuple(acquire(request(index), auth) for index in range(2))
    references = sources.LocalSourceReferences(processed)
    proposals = tuple(produce(item, auth, references).proposal for item in processed)
    decisions = tuple(admit(item, auth, references) for item in proposals)
    assert all(item.validation.passed for item in decisions)
    return auth, processed, references, proposals, tuple(item.claim for item in decisions)


def test_ac01_ac02_ac04_concrete_bindings_and_distinct_assertions(baseline):
    auth, processed, references, proposals, claims = baseline
    assert [claim.proposal.value for claim in claims] == ["1998", "2001"]
    assert len({proposal.identity for proposal in proposals}) == 2
    for index, (item, proposal, claim) in enumerate(zip(processed, proposals, claims)):
        original = ORIGINALS[index]
        assert request(index).path.read_bytes() == original == item.captured.original
        assert item.captured.version == version(index)
        assert item.captured.version.sha256 == digest(original)
        assert item.captured.resolved_path == str(request(index).path.resolve())
        assert item.complete and item.processed_bytes == len(original)
        assert proposal.evidence.location == SourceLocation(version(index), 0, len(original) - 1)
        assert proposal.evidence.quotation == original[:-1]
        assert proposal.evidence.role == "supports"
        assert proposal.processing_operation_id == item.context.operation_id
        assert proposal.context == producer_context()
        assert proposal.authorization == auth
        assert proposal.production.adapter == producer.COMPONENT
        assert proposal.production.fixture_revision == "founding-years/v1"
        assert proposal.production.mode == "deterministic-fixture-test"
        assert proposal.production.pack is proposal.production.model is proposal.production.prompt is None
        assert proposal.context.configuration == producer.CONFIGURATION
        assert len(proposal.context.configuration_digest) == 64
        assert producer.COMPONENT.implementation_digest == digest(Path(producer.__file__).read_bytes())
        assert item.context.component == sources.COMPONENT
        assert item.authorization == claim.admission.authorization == auth
        assert claim.admission.context == admission_context()
        assert claim.admission.context.component != proposal.context.component
        assert claim.proposal is proposal
        assert claim.semantic_assessment == claim.human_review == AssessmentStatus.NOT_PERFORMED
        assert "semantic assessment not performed" in claim.admission.limitations
        assert "source reliability and independence unknown" in claim.admission.limitations
        resolved = references.resolve(proposal.evidence.location, context=admission_context(), authorization=auth)
        assert not resolved.reasons and resolved.content == original[:-1]
        with pytest.raises(FrozenInstanceError):
            item.captured.original = b"changed"


@pytest.mark.parametrize("change", [
    {"operation_id": ""}, {"configuration": ()}, {"purpose": "other-purpose"},
    {"component": Component("", "0.1.0", "a" * 64)},
    {"component": Component("fixture-profile", "latest", "a" * 64)},
    {"component": Component("fixture-profile", "v1", "not-an-implementation-digest")},
])
def test_ac01_missing_or_incompatible_producer_bindings_block(change, baseline):
    auth, processed, references, _, _ = baseline
    result = producer.propose_founding_year(processed[0], context=replace(producer_context(), **change),
                                            authorization=auth, references=references)
    assert result.proposal is None
    assert result.limitations[-1] in {"missing or incompatible deterministic producer bindings",
                                      "proposal use denied or unavailable"}


def test_ac01_source_version_binding_required_before_read():
    req = replace(request(), expected_version=replace(version(), sha256="A/v1"))
    def must_not_read(*args):
        pytest.fail("invalid binding must block IO")
    result = acquire(req, authority(version()), reader=must_not_read)
    assert result.state == sources.SourceState.INVALID and result.captured is None


def test_ac06_mutable_path_does_not_reidentify_captured_version(tmp_path):
    path = tmp_path / "input.txt"
    path.write_bytes(ORIGINALS[0])
    req = request(path=path)
    auth = authority(req.expected_version)
    first = acquire(req, auth)
    path.write_bytes(ORIGINALS[1])
    second = acquire(req, auth)
    assert first.captured.original == ORIGINALS[0]
    assert second.state == sources.SourceState.INVALID
    assert second.captured.original == ORIGINALS[1]
    assert second.captured.version.sha256 != req.expected_version.sha256
    refs = sources.LocalSourceReferences((first,))
    result = refs.resolve(SourceLocation(version(), 0, 7), context=admission_context(), authorization=auth)
    assert result.content == b"Example" and not result.reasons
    assert "expected/actual content version mismatch" in second.limitations


@pytest.mark.parametrize("error, state, reason", [
    (FileNotFoundError(), sources.SourceState.MISSING, "original not found"),
    (PermissionError(), sources.SourceState.INACCESSIBLE, "filesystem permission denied"),
    (OSError(), sources.SourceState.INACCESSIBLE, "source IO unavailable"),
])
def test_ac05_ac06_acquisition_failures_are_not_empty_or_assertions(error, state, reason):
    auth = authority(version(0), version(1))
    def failed_reader(*args):
        raise error
    failed = acquire(request(), auth, reader=failed_reader)
    other = acquire(request(1), auth)
    refs = sources.LocalSourceReferences((failed, other))
    assert failed.state == state
    assert failed.captured is None and failed.processed_bytes == 0 and not failed.complete
    assert failed.limitations == (reason,)
    assert failed.authorization == auth and failed.context == acquisition_context()
    assert produce(failed, auth, refs).proposal is None
    assert produce(other, auth, refs).proposal.value == "2001"
    result = refs.resolve(SourceLocation(version(), 0, 7), context=admission_context(), authorization=auth)
    assert result.content is None and result.reasons


def test_ac05_actual_missing_local_file(tmp_path):
    req = request(path=tmp_path / "does-not-exist")
    result = acquire(req, authority(version()))
    assert result.state == sources.SourceState.MISSING
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("deny", ["no-context", "no-grant", "wrong-purpose", "source-restriction", "missing-actor", "missing-basis"])
def test_ac01_ac05_explicit_authority_required_before_read(deny):
    req = request()
    auth = authority(version())
    if deny == "no-context":
        auth = None
    elif deny == "no-grant":
        auth = replace(auth, grants=frozenset())
    elif deny == "wrong-purpose":
        auth = replace(auth, purpose="other-purpose")
    elif deny == "source-restriction":
        req = replace(req, restrictions=SourceRestrictions(PURPOSE, frozenset({Operation.READ})))
    elif deny == "missing-actor":
        auth = replace(auth, actor="")
    else:
        auth = replace(auth, basis="")
    def must_not_read(*args):
        pytest.fail("unauthorized IO")
    result = acquire(req, auth, reader=must_not_read)
    assert result.state == sources.SourceState.INACCESSIBLE and result.captured is None


@pytest.mark.parametrize("content, limit, state, processed", [
    (b"", sources.MAX_SOURCE_BYTES, sources.SourceState.EMPTY, 0),
    (bytes([255]), sources.MAX_SOURCE_BYTES, sources.SourceState.INVALID, 0),
    (b"Available but not a controlled response.\n", sources.MAX_SOURCE_BYTES, sources.SourceState.AVAILABLE, 41),
    (ORIGINALS[0], 0, sources.SourceState.PARTIAL, 0),
    (ORIGINALS[0], 10, sources.SourceState.PARTIAL, 10),
    (b"x" * (sources.MAX_SOURCE_BYTES + 1), sources.MAX_SOURCE_BYTES, sources.SourceState.INVALID, 0),
])
def test_ac04_ac06_source_and_proposal_limit_distinctions(tmp_path, content, limit, state, processed):
    # The third variant is available content, not a claim that it has no assertion.
    path = tmp_path / "controlled-variant.txt"
    path.write_bytes(content)
    req = request(path=path, content=content)
    auth = authority(req.expected_version)
    item = acquire(req, auth, limit=limit)
    assert item.state == state and item.processed_bytes == processed
    assert item.context.configuration[1] == ("max_processed_bytes", str(limit))
    if len(content) <= sources.MAX_SOURCE_BYTES:
        assert item.captured.original == content
    else:
        assert item.captured is None
    refs = sources.LocalSourceReferences((item,))
    produced = produce(item, auth, refs)
    assert produced.proposal is None
    assert produced.input_processing == item and produced.limitations
    if state == sources.SourceState.AVAILABLE:
        assert "unsupported fixture input; no assertion proposed" in produced.limitations
        assert item.complete
    elif state == sources.SourceState.PARTIAL:
        assert not item.complete
        unavailable = refs.resolve(SourceLocation(req.expected_version, 0, len(content)),
                                    context=admission_context(), authorization=auth)
        assert unavailable.content is None and "location outside processed coverage" in unavailable.reasons


@pytest.mark.parametrize("mutate, expected_reason", [
    (lambda p: replace(p, assertion=""), "missing assertion, meaning, identity or processing attribution"),
    (lambda p: replace(p, context=replace(p.context, configuration=())), "missing producer attribution/configuration"),
    (lambda p: replace(p, production=replace(p.production, fixture_revision="")), "invalid deterministic test production attribution"),
    (lambda p: replace(p, production=replace(p.production, model="fictional-model")), "invalid deterministic test production attribution"),
    (lambda p: replace(p, processing_operation_id="not-the-input-operation"), "input processing attribution mismatch"),
    (lambda p: replace(p, authorization=None), "missing producing test authority"),
    (lambda p: replace(p, evidence=replace(p.evidence, role="verified-true")), "malformed proposed Evidence reference"),
    (lambda p: replace(p, evidence=replace(p.evidence, quotation=b"invented quotation")), "quotation differs from actual original location"),
    (lambda p: replace(p, evidence=replace(p.evidence, location=replace(p.evidence.location, start=-1))), "malformed proposed Evidence reference"),
    (lambda p: replace(p, evidence=replace(p.evidence, location=replace(p.evidence.location, end=999))), "malformed proposed Evidence reference"),
    (lambda p: replace(p, evidence=replace(p.evidence, location=replace(p.evidence.location, version=None))), "malformed proposed Evidence reference"),
    (lambda p: replace(p, evidence=replace(p.evidence, location=replace(p.evidence.location, version=replace(p.evidence.location.version, sha256="A/v1")))), "malformed proposed Evidence reference"),
])
def test_ac07_core_independently_rejects_malformed_proposals(mutate, expected_reason, baseline):
    auth, _, refs, proposals, _ = baseline
    bad = mutate(proposals[0])
    decision = admit(bad, auth, refs)
    assert decision.claim is None and not decision.validation.passed
    assert expected_reason in decision.validation.reasons
    assert decision.proposal == bad and decision.validation.context == admission_context()


def test_ac07_unknown_version_and_invented_source_rejected(baseline):
    auth, _, refs, proposals, _ = baseline
    for wrong_version in (replace(version(), sha256="a" * 64),
                          replace(version(), source=SourceIdentity("invented-source"))):
        bad = replace(proposals[0], evidence=replace(proposals[0].evidence,
            location=replace(proposals[0].evidence.location, version=wrong_version)))
        decision = admit(bad, authority(wrong_version), refs)
        assert decision.claim is None
        assert "source version unavailable or ambiguous" in decision.validation.reasons


def test_ac07_arbitrary_object_cannot_enter_admission(baseline):
    auth, _, refs, _, _ = baseline
    for malformed in (None, {}, "plausible assertion"):
        decision = admit(malformed, auth, refs)
        assert decision.claim is None and "expected ClaimProposal" in decision.validation.reasons


@pytest.mark.parametrize("operation, component", [
    (Operation.PROPOSE, producer.COMPONENT), (Operation.ADMIT, admission.COMPONENT),
    (Operation.REFERENCE, admission.COMPONENT),
])
def test_ac07_current_operation_grant_cannot_be_implied_by_read(operation, component, baseline):
    auth, _, refs, proposals, _ = baseline
    denied = replace(auth, grants=auth.grants - {Grant(component, operation, version())})
    decision = admit(proposals[0], denied, refs)
    assert decision.claim is None and "current test authorization denied" in decision.validation.reasons


def test_ac07_producer_success_does_not_replace_current_core_authority(baseline):
    auth, processed, refs, _, _ = baseline
    result = produce(processed[0], auth, refs)
    assert result.validation.passed
    assert admit(result.proposal, None, refs).claim is None
    wrong_core = replace(admission_context(), component=producer.COMPONENT)
    decision = admission.evaluate_admission(result.proposal, references=refs,
                                             context=wrong_core, authorization=auth)
    assert decision.claim is None
    assert "incompatible Core admission component/configuration" in decision.validation.reasons


def test_ac08_ac09_ac10_reference_integrity_does_not_assess_support(baseline):
    auth, _, refs, proposals, _ = baseline
    # Deliberately false-to-passage controlled proposal: quotation stays real.
    simulated_bad_extraction = controlled_proposal(proposals[0], auth, "unsupported-year/v1", assertion="Example Company was founded in 1776.",
                                       value="1776", limitations=proposals[0].limitations + (
                                           "controlled unsupported assertion test response",))
    decision = admit(simulated_bad_extraction, auth, refs)
    assert decision.validation.passed
    assert decision.claim.proposal.production.adapter == TEST_PRODUCER
    assert decision.claim.proposal.context.configuration == (("controlled_response", "unsupported-year/v1"),)
    assert decision.claim.semantic_assessment == AssessmentStatus.NOT_PERFORMED
    assert decision.claim.human_review == AssessmentStatus.NOT_PERFORMED
    exploratory = admission.check_consumer_inputs((decision.claim,), contract=contract(count=1),
                                                  references=refs, authorization=auth)
    assert exploratory.eligible
    assert "controlled unsupported assertion test response" in exploratory.validation.limitations
    strict = admission.check_consumer_inputs((decision.claim,), contract=contract(strict=True, count=1),
                                             references=refs, authorization=auth)
    assert not strict.eligible
    assert "established support unavailable" in " ".join(strict.validation.reasons)


def test_ac09_ac10_effective_contract_is_specific_to_consumer(baseline):
    auth, _, refs, _, claims = baseline
    exploratory = admission.check_consumer_inputs(claims, contract=contract(), references=refs, authorization=auth)
    strict = admission.check_consumer_inputs(claims, contract=contract(strict=True), references=refs, authorization=auth)
    assert exploratory.eligible and not strict.eligible
    assert exploratory.contract == contract() and exploratory.inputs == claims
    assert strict.contract == contract(strict=True)
    assert exploratory.validation.context.operation_id == "consume-test"
    assert exploratory.validation.authorization == auth
    assert "semantic assessment not performed" in exploratory.validation.limitations
    assert "human review not performed" in exploratory.validation.limitations
    assert strict.validation.target == contract().identity and strict.validation.reasons
    simulated_assessment = replace(claims[0], semantic_assessment="simulated-supported")
    result = admission.check_consumer_inputs((simulated_assessment, claims[1]), contract=contract(strict=True),
                                            references=refs, authorization=auth)
    assert not result.eligible


def test_ac05_ac07_required_inputs_and_contract_bindings_not_waived(baseline):
    auth, _, refs, _, claims = baseline
    cases = [
        (claims[:1], contract()), ((), contract()), ((claims[0], claims[0]), contract()),
        (claims, replace(contract(), validation_basis="")),
        (claims, replace(contract(), purpose="different-purpose")),
    ]
    for inputs, effective in cases:
        result = admission.check_consumer_inputs(inputs, contract=effective, references=refs, authorization=auth)
        assert not result.eligible


def test_ac07_consumer_rechecks_current_references_restrictions_and_admission(baseline):
    auth, processed, refs, proposals, claims = baseline
    for denied_op in (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE):
        denied = replace(auth, grants=auth.grants - {Grant(CONSUMER, denied_op, version())})
        result = admission.check_consumer_inputs(claims, contract=contract(), references=refs, authorization=denied)
        assert not result.eligible
    restricted = replace(processed[0], request=replace(processed[0].request,
        restrictions=SourceRestrictions(PURPOSE, frozenset({Operation.READ, Operation.REFERENCE}))))
    current_refs = sources.LocalSourceReferences((restricted, processed[1]))
    result = admission.check_consumer_inputs(claims, contract=contract(), references=current_refs, authorization=auth)
    assert not result.eligible and "source restriction denied" in result.validation.reasons
    no_original = sources.LocalSourceReferences(())
    result = admission.check_consumer_inputs(claims, contract=contract(), references=no_original, authorization=auth)
    assert not result.eligible
    changed = replace(claims[0], proposal=replace(proposals[0], value="1776"))
    result = admission.check_consumer_inputs((changed, claims[1]), contract=contract(), references=refs, authorization=auth)
    assert not result.eligible and "input has no successful Core admission" in result.validation.reasons


def test_ac06_ac07_partial_passage_requires_actual_location_and_retains_gap(baseline):
    auth, _, _, proposals, _ = baseline
    partial = acquire(request(), auth, limit=10)
    refs = sources.LocalSourceReferences((partial,))
    # Controlled proposal only cites known bytes. Fixture adapter itself refuses partials.
    proposal = controlled_proposal(proposals[0], auth, "partial-context/v1", evidence=replace(proposals[0].evidence,
        location=SourceLocation(version(), 0, 7), quotation=b"Example", role="context"))
    decision = admit(proposal, auth, refs)
    assert decision.validation.passed and decision.claim is not None
    assert "processing byte limit; remainder unprocessed" in decision.validation.limitations
    permissive = admission.check_consumer_inputs((decision.claim,), contract=contract(count=1),
                                                 references=refs, authorization=auth)
    complete = admission.check_consumer_inputs((decision.claim,), contract=contract(count=1, partial=False),
                                               references=refs, authorization=auth)
    assert permissive.eligible and not complete.eligible
    assert "consumer requires complete processing" in complete.validation.reasons
    assert produce(partial, auth, refs).proposal is None


def test_ac04_repeated_fixture_requests_are_identical(baseline):
    auth, processed, refs, proposals, _ = baseline
    assert produce(processed[0], auth, refs).proposal == proposals[0]
    assert produce(processed[1], auth, refs).proposal == proposals[1]


def test_ac07_consumer_rejects_malformed_or_duplicate_source_inputs(baseline):
    auth, _, refs, proposals, claims = baseline
    same_source = admit(controlled_proposal(proposals[0], auth, "duplicate-source/v1"), auth, refs).claim
    for inputs in ((None, claims[1]), (replace(claims[0], proposal=None), claims[1]),
                   (claims[0], same_source)):
        result = admission.check_consumer_inputs(inputs, contract=contract(),
                                                references=refs, authorization=auth)
        assert not result.eligible


@pytest.mark.parametrize("corrupt_record", [
    lambda r: replace(r, context=None),
    lambda r: replace(r, context=replace(r.context, operation_id="")),
    lambda r: replace(r, context=replace(r.context, configuration=())),
    lambda r: replace(r, context=replace(r.context, configuration=(("contract", "wrong/v1"),))),
    lambda r: replace(r, context=replace(r.context, purpose="another-purpose")),
    lambda r: replace(r, authorization=None),
    lambda r: replace(r, authorization=replace(r.authorization, actor="")),
    lambda r: replace(r, authorization=replace(r.authorization, basis="")),
    lambda r: replace(r, authorization=replace(r.authorization, purpose="another-purpose")),
    lambda r: replace(r, authorization=replace(r.authorization, grants=frozenset())),
    lambda r: replace(r, authorization=replace(r.authorization, grants=r.authorization.grants - {
        Grant(admission.COMPONENT, Operation.ADMIT, version())})),
    lambda r: replace(r, authorization=replace(r.authorization, grants=r.authorization.grants - {
        Grant(admission.COMPONENT, Operation.REFERENCE, version())})),
    lambda r: replace(r, authorization=replace(r.authorization, grants=r.authorization.grants - {
        Grant(producer.COMPONENT, Operation.PROPOSE, version())})),
    lambda r: replace(r, checks=("proposal structure/attribution", "reference integrity/current use")),
    lambda r: replace(r, limitations=()),
], ids=["missing-context", "missing-operation", "missing-config", "wrong-config", "wrong-purpose",
        "missing-authority", "missing-actor", "missing-basis", "authority-purpose", "missing-grants",
        "no-admit-grant", "no-reference-grant", "no-propose-grant", "not-an-admission-check", "hidden-limits"])
def test_ac07_consumer_rejects_fabricated_admission_context(corrupt_record, baseline):
    auth, _, refs, _, claims = baseline
    record = corrupt_record(claims[0].admission)
    fabricated = replace(claims[0], admission=record)
    # Preserve the old superficial acceptance conditions wherever applicable.
    assert record.passed and fabricated.proposal_fingerprint == claims[0].proposal_fingerprint
    if record.context is not None:
        assert record.context.component == admission.COMPONENT
    result = admission.check_consumer_inputs((fabricated, claims[1]), contract=contract(),
                                            references=refs, authorization=auth)
    assert not result.eligible
    assert "inconsistent original Core admission record" in result.validation.reasons


def test_ac07_consumer_preserves_historical_admission_and_current_use_distinction(baseline):
    auth, processed, _, _, claims = baseline
    # New admission is now forbidden, but unchanged originals and existing Claims
    # can still be referenced/consumed under explicit current test permissions.
    current_auth = replace(auth, actor="another-authorized-consumer", basis="current consume-only test grant",
                           grants=frozenset(grant for grant in auth.grants if grant.component == CONSUMER))
    current_refs = sources.LocalSourceReferences(tuple(replace(item, request=replace(item.request,
        restrictions=SourceRestrictions(PURPOSE, frozenset({Operation.REFERENCE, Operation.CONSUME,
                                                          Operation.COMBINE})))) for item in processed))
    result = admission.check_consumer_inputs(claims, contract=contract(), references=current_refs,
                                            authorization=current_auth)
    assert result.eligible
    assert result.validation.authorization == current_auth
    assert all(claim.admission.authorization == auth for claim in result.inputs)


@pytest.mark.parametrize("corrupt", [
    lambda p: replace(p, processed_bytes=10),
    lambda p: replace(p, processed_bytes=True),
    lambda p: replace(p, processed_bytes=-1),
    lambda p: replace(p, processed_bytes=len(p.captured.original) + 1),
    lambda p: replace(p, state=sources.SourceState.PARTIAL),
    lambda p: replace(p, state=sources.SourceState.EMPTY),
    lambda p: replace(p, context=replace(p.context, operation_id="")),
    lambda p: replace(p, context=replace(p.context, component=producer.COMPONENT)),
    lambda p: replace(p, context=acquisition_context(10)),
    lambda p: replace(p, context=replace(p.context, configuration=(
        ("max_source_bytes", "32768"), ("max_processed_bytes", "16384"),
        ("representation", "utf-8-original-bytes")))),
    lambda p: replace(p, authorization=None),
    lambda p: replace(p, authorization=replace(p.authorization, grants=frozenset())),
    lambda p: replace(p, captured=replace(p.captured, original=b"x" * len(p.captured.original))),
    lambda p: replace(p, captured=replace(p.captured, version=replace(
        version(1), source=SourceIdentity("unrelated-inconsistent-source")))),
    lambda p: replace(p, request=replace(p.request, expected_version=replace(
        version(1), source=SourceIdentity("unrelated-inconsistent-source")))),
], ids=["incomplete-available", "boolean-extent", "negative-extent", "excess-extent", "complete-partial",
        "nonempty-empty", "missing-operation", "wrong-processor", "config-extent-mismatch",
        "wrong-size-limit", "missing-authority", "missing-grants", "changed-bytes", "wrong-version",
        "wrong-expected-version"])
def test_ac06_ac07_inconsistent_processing_snapshot_cannot_be_reused(corrupt, baseline):
    auth, processed, _, proposals, claims = baseline
    inconsistent = corrupt(processed[0])
    refs = sources.LocalSourceReferences((inconsistent, processed[1]))
    result = refs.resolve(proposals[0].evidence.location, context=admission_context(), authorization=auth)
    assert result.content is None and result.reasons
    assert not inconsistent.complete
    # No boundary may reuse the invalid record as a successfully processed input.
    assert produce(inconsistent, auth, refs).proposal is None
    assert admit(proposals[0], auth, refs).claim is None
    consumed = admission.check_consumer_inputs(claims, contract=contract(), references=refs, authorization=auth)
    assert not consumed.eligible
    assert produce(processed[1], auth, refs).proposal is not None


@pytest.mark.parametrize("variant", ["missing-gap", "wrong-extent", "relabeled-complete"])
def test_ac06_ac07_incomplete_processing_cannot_hide_gap_or_expand_coverage(variant, baseline):
    auth, _, _, proposals, _ = baseline
    partial = acquire(request(), auth, limit=10)
    if variant == "missing-gap":
        partial = replace(partial, limitations=())
    elif variant == "wrong-extent":
        partial = replace(partial, processed_bytes=9)
    else:
        partial = replace(partial, state=sources.SourceState.AVAILABLE)
    refs = sources.LocalSourceReferences((partial,))
    # Even a location entirely inside the nominal prefix must not validate an
    # internally inconsistent snapshot, or let it advertise complete coverage.
    prefix = SourceLocation(version(), 0, 7)
    result = refs.resolve(prefix, context=admission_context(), authorization=auth)
    assert result.content is None and result.reasons
    assert not partial.complete
    assert produce(partial, auth, refs).proposal is None


@pytest.mark.parametrize("variant", ["duplicate", "different-coverage", "conflicting-bytes", "conflicting-binding"])
def test_ac06_ac07_duplicate_or_conflicting_snapshots_are_not_selected(variant, baseline):
    auth, processed, _, proposals, _ = baseline
    first = processed[0]
    if variant == "duplicate":
        other = first
    elif variant == "different-coverage":
        other = acquire(request(), auth, limit=10)
    elif variant == "conflicting-bytes":
        other = replace(first, captured=replace(first.captured, original=ORIGINALS[1]))
    else:
        # A second record claims the captured version under a different expected
        # binding. Do not silently ignore that conflict and pick the first one.
        other = replace(first, request=replace(first.request, expected_version=version(1)))
    refs = sources.LocalSourceReferences((first, other))
    result = refs.resolve(proposals[0].evidence.location, context=admission_context(), authorization=auth)
    assert result.content is None
    assert "source version unavailable or ambiguous" in result.reasons
    assert admit(proposals[0], auth, refs).claim is None


def test_ac06_ac07_invalid_snapshot_is_not_reused_as_evidence(tmp_path):
    path = tmp_path / "changed.txt"
    path.write_bytes(ORIGINALS[1])
    req = request(path=path)  # Expected A; actual bytes are B.
    auth = authority(version())
    invalid = acquire(req, auth)
    assert invalid.state == sources.SourceState.INVALID and invalid.captured is not None
    refs = sources.LocalSourceReferences((invalid,))
    result = refs.resolve(SourceLocation(version(), 0, 7), context=admission_context(), authorization=auth)
    assert result.content is None and result.reasons
    assert not invalid.complete and produce(invalid, auth, refs).proposal is None


def test_ac02_ac06_captured_original_reuse_needs_no_current_path(tmp_path):
    path = tmp_path / "capture-once.txt"
    path.write_bytes(ORIGINALS[0])
    auth = authority(version())
    captured = acquire(request(path=path), auth)
    path.unlink()
    for _ in range(2):
        refs = sources.LocalSourceReferences((captured,))
        response = produce(captured, auth, refs)
        assert response.proposal is not None
        assert admit(response.proposal, auth, refs).claim is not None
        assert captured.captured.original == ORIGINALS[0]
        assert captured.captured.version == version()
    assert not path.exists()


def test_ac01_ac02_ac04_ac09_ac10_component_pipeline_integration():
    """Capture through consumer gates; no Analysis Run or AC-03 comparison."""
    auth = authority(version(0), version(1))
    captured = tuple(acquire(request(index), auth) for index in range(2))
    for index, item in enumerate(captured):
        assert item.state == sources.SourceState.AVAILABLE and item.complete
        assert item.captured.original == ORIGINALS[index]
        assert item.captured.version == version(index)
    refs = sources.LocalSourceReferences(captured)
    responses = tuple(produce(item, auth, refs) for item in captured)
    assert all(response.proposal is not None and response.validation.passed for response in responses)
    decisions = tuple(admit(response.proposal, auth, refs) for response in responses)
    assert all(decision.validation.passed and decision.claim is not None for decision in decisions)
    claims = tuple(decision.claim for decision in decisions)
    exploratory = admission.check_consumer_inputs(claims, contract=contract(), references=refs, authorization=auth)
    strict = admission.check_consumer_inputs(claims, contract=contract(strict=True), references=refs, authorization=auth)
    assert exploratory.eligible and not strict.eligible
    assert "established support unavailable" in " ".join(strict.validation.reasons)
    for decision in (exploratory, strict):
        assert decision.inputs == claims
        assert [claim.proposal.value for claim in decision.inputs] == ["1998", "2001"]
        for index, claim in enumerate(decision.inputs):
            assert claim.proposal.evidence.location.version == version(index)
            assert claim.proposal.evidence.quotation == ORIGINALS[index][:-1]
            assert claim.proposal.production.adapter == producer.COMPONENT
            assert claim.admission.context == admission_context()
            assert claim.semantic_assessment == claim.human_review == AssessmentStatus.NOT_PERFORMED
            assert set(admission.SUPPORT_LIMITS) <= set(claim.admission.limitations)
        assert set(admission.SUPPORT_LIMITS) <= set(decision.validation.limitations)


def test_ac06_ac07_invalid_representation_cannot_be_relabeled_available(tmp_path):
    path = tmp_path / "invalid-utf8.txt"
    path.write_bytes(bytes([255]))
    req = request(path=path, content=bytes([255]))
    auth = authority(req.expected_version)
    invalid = acquire(req, auth)
    relabeled = replace(invalid, state=sources.SourceState.AVAILABLE, processed_bytes=1, limitations=())
    refs = sources.LocalSourceReferences((relabeled,))
    result = refs.resolve(SourceLocation(req.expected_version, 0, 1),
                          context=admission_context(), authorization=auth)
    assert result.content is None
    assert result.reasons == ("inconsistent processing representation",)
    assert not relabeled.complete


def test_ac06_distinct_captured_versions_of_one_source_remain_resolvable(tmp_path):
    path = tmp_path / "versioned-input.txt"
    first_version = version()
    second_version = replace(version(1), source=first_version.source)
    auth = authority(first_version, second_version)
    path.write_bytes(ORIGINALS[0])
    first = acquire(request(path=path), auth)
    path.write_bytes(ORIGINALS[1])
    second = acquire(replace(request(path=path), expected_version=second_version), auth)
    refs = sources.LocalSourceReferences((first, second))
    for item, original in ((first, ORIGINALS[0]), (second, ORIGINALS[1])):
        assert item.complete
        result = refs.resolve(SourceLocation(item.captured.version, 0, len(original) - 1),
                              context=admission_context(), authorization=auth)
        assert not result.reasons and result.content == original[:-1]

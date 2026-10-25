"""Fixed local SEC roles/purchase in the shared Runtime; original-only persistence."""
from dataclasses import dataclass, replace
from pathlib import Path
import time
from uuid import uuid4

from open_intelligence.analysis import sec_role as analysis
from open_intelligence.core import admission, foundation
from open_intelligence.core.foundation import (
    ExecutionContext, Grant, Operation, SourceRestrictions, SourceVersion,
    TestAuthorization, digest, local_component, nonempty,
)
from open_intelligence.data import local_sources as local, persistence as storage, lei_cdf as xml
from open_intelligence.runtime.compositions import Dependency
from open_intelligence.runtime.definition import Limits, PolicySnapshot, processor_configuration, reader_binding
from open_intelligence.runtime.lei_profile import Work, Binding
from open_intelligence.runtime.records import encode

COMPONENT = local_component("sec13d-role-runtime-profile", __file__)
PROFILE = "SEC Schedule13D first reported role/v1"
PURCHASE_PROFILE = "SEC Schedule13D first two roles and reported purchase/v1"
PURCHASE_PURPOSE = "inspect two dated reported roles and one reported securities purchase in a local SEC Schedule 13D"
SECOND_PROFILE = "SEC Schedule13D first two reported roles/v1"
PURPOSE = "inspect one dated reported role in a local SEC Schedule 13D"
SECOND_PURPOSE = "inspect first two dated reported roles in a local SEC Schedule 13D"

BASIS = "bounded first corporate signature and matching occupation; original references and independent Core admission/v1"
REQUIRED = ("preflight", "acquire", "extract", "admit", "present")
DEFAULT_LIMITS = Limits(extraction_requests=1, comparison_requests=0, adapter_invocations=1,
                        retries_per_request=0, seconds=5)


def purpose(d):
    return scope_purpose(d.role_scope)


def scope_purpose(scope):
    return {'first': PURPOSE, 'first-two': SECOND_PURPOSE,
            'first-two-and-purchase': PURCHASE_PURPOSE}.get(scope)


def scope_profile(scope):
    return {'first': PROFILE, 'first-two': SECOND_PROFILE,
            'first-two-and-purchase': PURCHASE_PROFILE}.get(scope)


def executable_components():
    from open_intelligence.runtime import runner, presentation, records
    return (COMPONENT, analysis.COMPONENT, analysis.PACK, admission.COMPONENT, local.COMPONENT,
            xml.COMPONENT, analysis.purchase.COMPONENT, runner.COMPONENT, local_component("core-foundation", foundation.__file__),
            local_component("runtime-presentation", presentation.__file__),
            local_component("runtime-records", records.__file__))


@dataclass(frozen=True)
class SECRunDefinition:
    identity: str
    actor: str
    authorization_basis: str
    sources: tuple[local.SourceRequest, ...]
    io_reader: object
    components: tuple
    extraction_configuration: tuple = analysis.CONFIGURATION
    limits: Limits = DEFAULT_LIMITS
    xml_limits: xml.XMLLimits = analysis.LIMITS
    accepted_profile: str = PROFILE
    model: str = "not applicable — deterministic SEC parsing; no AI"
    prior_run: str | None = None
    change_reason: str | None = None
    role_scope: str = 'first'

    @property
    def processing_bytes(self):
        return local.MAX_SOURCE_BYTES

    @property
    def fingerprint(self):
        return digest(encode(self))


def define_sec_run(path, version, *, actor, authorization_basis, limits=DEFAULT_LIMITS,
                   reader=local.read_local, prior_run=None, change_reason=None, restrictions=None, role_scope='first'):
    if role_scope not in ('first', 'first-two', 'first-two-and-purchase'):
        raise ValueError('unsupported SEC role scope')
    restrictions = _intersect_restrictions(SourceRestrictions(scope_purpose(role_scope), frozenset(Operation))
                                           if restrictions is None else restrictions)
    return SECRunDefinition('run-' + str(uuid4()), actor, authorization_basis,
        (local.SourceRequest(Path(path).resolve(), version, restrictions),),
        reader_binding(reader), executable_components(), extraction_configuration=analysis.configuration(role_scope), limits=limits,
        prior_run=prior_run, change_reason=change_reason, role_scope=role_scope,
        accepted_profile=scope_profile(role_scope))


def local_sec_policy(d):
    grants = frozenset(Grant(component, op, d.sources[0].expected_version)
        for component, ops in (
            (local.COMPONENT, (Operation.READ, Operation.PROCESS, Operation.REFERENCE)),
            (analysis.COMPONENT, (Operation.PROPOSE, Operation.REFERENCE)),
            (analysis.PACK, (Operation.REFERENCE,)),
            (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE)),
            (COMPONENT, (Operation.CONSUME, Operation.REFERENCE))) for op in ops)
    return PolicySnapshot(TestAuthorization(d.actor, d.authorization_basis, purpose(d), grants),
                          (d.sources[0].restrictions,), True, True)


def _intersect_restrictions(*items):
    operations = frozenset(Operation)
    if not items:
        raise ValueError('source restrictions unavailable')
    selected_purpose = items[0].purpose if isinstance(items[0], SourceRestrictions) else None
    for item in items:
        if (not isinstance(item, SourceRestrictions) or selected_purpose not in (PURPOSE, SECOND_PURPOSE, PURCHASE_PURPOSE)
                or item.purpose != selected_purpose
                or not isinstance(item.allowed_operations, frozenset)
                or not all(isinstance(op, Operation) for op in item.allowed_operations)):
            raise ValueError('source restrictions unavailable')
        operations &= item.allowed_operations
    return SourceRestrictions(selected_purpose, operations)


def _one_restriction(items):
    if not isinstance(items, tuple) or len(items) != 1:
        raise ValueError('source restrictions unavailable')
    return _intersect_restrictions(items[0])


def restriction(d, p):
    try:
        return _intersect_restrictions(d.sources[0].restrictions, _one_restriction(p.restrictions))
    except (ValueError, TypeError, AttributeError):
        return SourceRestrictions(purpose(d), frozenset())


def permitted(d, p, ctx, operations):
    return (isinstance(p.authorization, TestAuthorization) and p.authorization.actor == d.actor
        and p.authorization.basis == d.authorization_basis and p.authorization.purpose == purpose(d)
        and p.retain_provenance and all(p.authorization.permits(ctx, op, d.sources[0].expected_version)
            and restriction(d, p).permits(purpose(d), op) for op in operations))


def permits_inspection(d, p):
    if not isinstance(p, PolicySnapshot) or not p.present_locally or not p.retain_provenance:
        return False
    ctx = ExecutionContext(COMPONENT, d.identity + '/inspect', purpose(d), (("profile", d.accepted_profile),))
    return (permitted(d, p, ctx, (Operation.CONSUME, Operation.REFERENCE))
            and permitted(d, p, replace(ctx, component=analysis.PACK), (Operation.REFERENCE,)))


class SECExecution:
    def __init__(self, definition):
        self.d = definition
        self.count = {'first': 1, 'first-two': 2, 'first-two-and-purchase': 3}.get(definition.role_scope, 0)
        self.limitations = analysis.limitations(definition.role_scope)
        self.basis = (BASIS if self.count == 1 else
            'bounded first occupation role and second joint-reporting signature role; independent Core admission/v1')
        if self.count == 3:
            self.basis = 'bounded first two roles and Item 3 reported purchase with closed surrounding context; independent Core admission/v1'
        self.binding = Binding(contract_basis=self.basis, limitations=self.limitations)
        self.required, self.seconds = REQUIRED, min(definition.limits.seconds, analysis.LIMITS.seconds)
        self.specifications = {s.identity: s for s in (
            Work('preflight', COMPONENT, (("profile", definition.accepted_profile),)),
            Work('acquire', local.COMPONENT, processor_configuration(local.MAX_SOURCE_BYTES),
                 (Dependency('preflight', 'validated-sec-run/v1'),)),
            Work('extract', analysis.COMPONENT, definition.extraction_configuration,
                 (Dependency('acquire', 'complete-original/v1'),)),
            Work('admit', admission.COMPONENT, admission.ADMISSION_CONFIGURATION,
                 (Dependency('extract', 'sec-role-proposal/v1'),)),
            Work('present', COMPONENT, (("profile", definition.accepted_profile),),
                 (Dependency('admit', 'Core-admitted-role/v1'),)))}

    def preflight(self, p):
        d = self.d
        if (type(d) is not SECRunDefinition or not nonempty(d.identity) or not nonempty(d.actor)
                or not nonempty(d.authorization_basis) or d.role_scope not in ('first', 'first-two', 'first-two-and-purchase')
                or d.accepted_profile != scope_profile(d.role_scope)
                or d.model != "not applicable — deterministic SEC parsing; no AI"
                or d.components != executable_components() or d.xml_limits != analysis.LIMITS
                or d.extraction_configuration != analysis.configuration(d.role_scope)
                or not d.limits.valid() or d.limits.seconds > 5
                or not isinstance(d.sources, tuple) or len(d.sources) != 1
                or not isinstance(d.sources[0], local.SourceRequest)
                or not isinstance(d.sources[0].expected_version, SourceVersion)
                or not d.sources[0].expected_version.valid()
                or d.sources[0].expected_version.byte_length > local.MAX_SOURCE_BYTES
                or not isinstance(d.sources[0].restrictions, SourceRestrictions)
                or not isinstance(d.sources[0].path, Path) or not d.sources[0].path.is_absolute()
                or bool(d.prior_run) != bool(d.change_reason) or d.prior_run == d.identity):
            return ('invalid_immutable_sec_definition',)
        if not isinstance(p, PolicySnapshot) or not permits_inspection(d, p):
            return ('current_sec_authority_or_presentation_unavailable',)
        for component, operations in ((local.COMPONENT, (Operation.READ, Operation.PROCESS)),
                (analysis.COMPONENT, (Operation.PROPOSE, Operation.REFERENCE)),
                (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE))):
            ctx = ExecutionContext(component, d.identity + '/preflight', purpose(d), analysis.CONFIGURATION)
            if not permitted(d, p, ctx, operations):
                return ('required_sec_operation_denied',)
        return ()

    def context(self, work, ordinal):
        spec = self.specifications[work]
        return ExecutionContext(spec.component, self.d.identity + f'/{work}/attempt-{ordinal}',
                                purpose(self.d), spec.configuration)

    def references(self, get, p):
        processing = get('acquire')
        return local.LocalSourceReferences((replace(processing,
            request=replace(processing.request, restrictions=restriction(self.d, p))),))

    def input_refs(self, work, get):
        if work == 'preflight':
            return ('accepted-definition:' + self.d.fingerprint,)
        if work == 'acquire':
            return ('original:sha256:' + self.d.sources[0].expected_version.sha256,)
        return tuple(self.d.identity + '/' + n for n in REQUIRED[:REQUIRED.index(work)] if get(n) is not None)

    @staticmethod
    def claims(get):
        decision = get('admit')
        decisions = decision if isinstance(decision, tuple) else (decision,)
        return tuple(item.claim for item in decisions if isinstance(item, admission.AdmissionDecision) and item.claim)

    def fulfilled(self, get):
        return len(self.claims(get)) == self.count

    def coverage(self, get):
        capture = get('acquire')
        return (f'original bytes processed: {capture.processed_bytes if isinstance(capture, local.ProcessingResult) else 0}',
                f'selected source assertions admitted: {len(self.claims(get))}/{self.count}',
                'one reported purchase; no ownership/control conclusion' if self.count == 3 else
                'transactions and cross-source identities not interpreted')

    def perform(self, work, ctx, p, *, get, invoke, checkpoint, counters, reader, retain):
        from open_intelligence.runtime.runner import WorkOutput, Stop
        from open_intelligence.runtime.records import Outcome
        d = self.d
        if d.components != executable_components():
            return WorkOutput(None, 'BLOCKED', 'actual_sec_executable_binding_changed')
        if not permitted(d, p, ctx, ()):
            return WorkOutput(None, 'BLOCKED', 'current_sec_authority_unavailable')
        try:
            if work == 'preflight':
                return WorkOutput({'contract_basis': self.basis, 'required_claims': self.count,
                                   'scope': d.role_scope})
            if work == 'acquire':
                def counted(path, maximum):
                    checkpoint()
                    if reader is local.read_local and path.stat().st_size > d.limits.source_bytes:
                        raise Stop(Outcome.BUDGET_EXHAUSTED, 'source-size budget exhausted before read')
                    data = reader(path, min(maximum, d.limits.source_bytes + 1))
                    counters['input_sources'] += 1
                    counters['input_bytes'] += len(data)
                    if len(data) > d.limits.source_bytes:
                        raise Stop(Outcome.BUDGET_EXHAUSTED, 'source-size budget exhausted')
                    checkpoint()
                    return data
                captured = local.acquire_local(replace(d.sources[0], restrictions=restriction(d, p)),
                    context=ctx, authorization=p.authorization, reader=counted)
                return WorkOutput(captured, 'SUCCESS' if captured.complete else 'FAILED', '; '.join(captured.limitations))
            refs = self.references(get, p)
            if work == 'extract':
                if (not permitted(d, p, ctx, (Operation.PROPOSE, Operation.REFERENCE))
                        or not permitted(d, p, replace(ctx, component=analysis.PACK), (Operation.REFERENCE,))):
                    return WorkOutput(None, 'BLOCKED', 'current_sec_proposal_use_denied')
                processing = get('acquire')
                proposal = invoke(work, lambda: analysis.propose(processing, context=ctx,
                    authorization=p.authorization, references=refs, checkpoint=checkpoint, role_scope=d.role_scope))
                # Recompute the source contract independently of producer-reported success.
                roles = analysis.interpret_roles(processing, checkpoint=checkpoint, role_scope=d.role_scope)
                proposals = (proposal,) if self.count == 1 else proposal
                if type(proposals) is not tuple or len(proposals) != self.count:
                    return WorkOutput(None, 'FAILED', 'invalid_sec_proposal_contract')
                for proposal, role in zip(proposals, roles, strict=True):
                    if not self.valid_proposal(proposal, role, ctx, p, processing):
                        return WorkOutput(None, 'FAILED', 'invalid_sec_proposal_contract')
                    checked = admission.validate_proposal(proposal, references=refs, context=ctx, authorization=p.authorization)
                    if not checked.passed:
                        return WorkOutput(None, 'FAILED', '; '.join(checked.reasons))
                if len(encode(proposals)) > analysis.LIMITS.proposal_bytes:
                    return WorkOutput(None, 'FAILED', 'invalid_sec_proposal_contract')
                return WorkOutput(proposals[0] if self.count == 1 else proposals)
            if work == 'admit':
                proposals = (get('extract'),) if self.count == 1 else get('extract')
                results = tuple(admission.evaluate_admission(proposal, references=refs,
                    context=ctx, authorization=p.authorization) for proposal in proposals)
                return WorkOutput(results[0] if self.count == 1 else results,
                    'SUCCESS' if all(r.claim for r in results) else 'FAILED',
                    '; '.join(reason for r in results for reason in r.validation.reasons))
            if work == 'present':
                if not permits_inspection(d, p):
                    return WorkOutput(None, 'BLOCKED', 'local_sec_presentation_restricted')
                # Existing consumer contracts require unique source versions.
                # Inspect each Claim separately; no relationship-chain inference.
                decisions = []
                for index, claim in enumerate(self.claims(get), 1):
                    label = 'reported-purchase' if index == 3 else 'reported-role'
                    contract = admission.EffectiveConsumerContract(d.identity + f'/{label}/{index}', '1', self.basis,
                        purpose(d), ctx, (d.sources[0].expected_version,), True, False, False)
                    decisions.append(admission.check_consumer_inputs((claim,), contract=contract,
                        references=refs, authorization=p.authorization))
                eligible = len(decisions) == self.count and all(item.eligible for item in decisions)
                return WorkOutput((decisions[0] if self.count == 1 and decisions else tuple(decisions)),
                    'SUCCESS' if eligible else 'BLOCKED',
                    '; '.join(reason for item in decisions for reason in item.validation.reasons))
        except xml.XMLFailure as error:
            if error.code in {'input_byte_limit', 'processing_time_limit', 'nesting_limit', 'element_limit',
                              'expanded_content_limit', 'location_mapping_limit'}:
                raise Stop(Outcome.BUDGET_EXHAUSTED, error.code) from None
            return WorkOutput({'failure': error.code}, 'FAILED', error.code)
        except storage.StorageFailure as error:
            return WorkOutput({'failure': error.code}, 'FAILED', error.code)
        raise ValueError('unbound SEC work')

    def valid_proposal(self, proposal, role, ctx, p, processing):
        d = self.d
        identity, subject, predicate, production = analysis.proposal_fields(role, d.sources[0].expected_version, ctx, d.role_scope)
        return not (type(proposal) is not foundation.ClaimProposal or proposal.context != ctx
                        or proposal.authorization != p.authorization or proposal.value != role.payload()
                        or proposal.evidence != foundation.ProposedEvidence(role.location,
                            processing.captured.original[role.location.start:role.location.end], 'supports')
                        or proposal.assertion != role.assertion()
                        or proposal.subject != subject or proposal.identity != identity
                        or proposal.predicate != predicate or proposal.production != production
                        or proposal.processing_operation_id != processing.context.operation_id
                        or proposal.limitations != self.limitations
                        or len(encode(proposal)) > analysis.LIMITS.proposal_bytes)


def render_text(result):
    lines = [f'Run: {result.definition.identity}', f'Technical execution: {result.outcome}',
             f'Mandate fulfillment: {result.fulfilled}', 'Scope: ' + result.definition.role_scope]
    claims = SECExecution.claims(result.artifact)
    for claim in claims:
        p = claim.proposal
        loc = p.evidence.location
        lines += [p.assertion, f'Original: {loc.version.source.identity}; SHA-256 {loc.version.sha256}; '
                  f'bytes [{loc.start},{loc.end})', 'Original passage:', p.evidence.quotation.decode('utf-8'),
                  'Core structure/reference admission passed; factual truth, ownership/control or current role not established.']
    lines += [f'{step.work}: {step.status}' + (f' — {step.reason}' if step.reason else '') for step in result.steps]
    lines += ['Semantic support: ' + result.semantic_support, 'Limitations: ' + '; '.join(analysis.limitations(result.definition.role_scope)),
              'Usage: ' + encode(result.usage).decode()]
    return '\n'.join(lines)


def storage_access(d, operation, *, deny_read=False):
    ctx = ExecutionContext(storage.COMPONENT, operation, purpose(d), storage.CONFIGURATION)
    grants = frozenset(Grant(storage.COMPONENT, op, d.sources[0].expected_version)
        for op in (Operation.READ, Operation.PERSIST) if not (deny_read and op == Operation.READ))
    return ctx, replace(local_sec_policy(d), authorization=TestAuthorization(d.actor,
        d.authorization_basis, purpose(d), grants))


def persist_original(result, directory, operation, *, context, policy):
    if not result.fulfilled or not SECExecution.claims(result.artifact):
        raise storage.StorageFailure('source_run_unfulfilled')
    d, processing = result.definition, result.artifact('acquire')
    try:
        if not result.policy_history:
            raise ValueError('source restrictions unavailable')
        # Conservative carry-forward within this fixed profile: fresh grants do
        # not lift source restrictions recorded at capture/use or retention.
        effective = _intersect_restrictions(d.sources[0].restrictions, processing.request.restrictions,
            *(_one_restriction(record.restrictions) for record in result.policy_history),
            _one_restriction(policy.restrictions))
    except (ValueError, TypeError, AttributeError):
        raise storage.StorageFailure('source_restrictions_unavailable') from None
    if not effective.permits(context.purpose, Operation.PERSIST):
        raise storage.StorageFailure('denied')
    return storage.LocalOriginalStore(directory).put(operation, processing.captured,
        capture_context=processing.context, captured_at=int(time.time()), restrictions=effective,
        provenance={'producing_run': d.identity, 'run_definition_fingerprint': d.fingerprint,
                    'profile': d.accepted_profile, 'source': d.sources[0].expected_version.source.identity},
        limitations=analysis.limitations(d.role_scope) + ('only the original and descriptive capture are persisted; not Claims or Runs',),
        context=context, policy=policy)


def _stored_restriction(metadata):
    try:
        fields = metadata['restrictions']
        operations = fields['allowed_operations']
        if (set(fields) != {'purpose', 'allowed_operations'} or not isinstance(operations, list)
                or len(operations) != len(set(operations))):
            raise ValueError('unsupported source restrictions')
        return _intersect_restrictions(SourceRestrictions(fields['purpose'],
                                      frozenset(Operation(op) for op in operations)))
    except (ValueError, TypeError, KeyError):
        raise storage.StorageFailure('source_restrictions_unavailable') from None


def read_original(directory, operation, version, *, actor, authorization_basis, deny_read=False, role_scope='first'):
    from open_intelligence.runtime.runner import run
    initial = define_sec_run(Path('unused-original'), version, actor=actor, authorization_basis=authorization_basis, role_scope=role_scope)
    ctx, storage_policy = storage_access(initial, operation, deny_read=deny_read)
    store = storage.LocalOriginalStore(directory)
    stored = store.get(operation, version, context=ctx, policy=storage_policy)
    if stored.metadata['provenance'].get('profile') not in (PROFILE, SECOND_PROFILE, PURCHASE_PROFILE) or not stored.metadata['provenance'].get('producing_run'):
        raise storage.StorageFailure('unsupported_capture_profile')
    source_restriction = _stored_restriction(stored.metadata)
    path = Path(stored.captured.resolved_path)
    def reader(requested, maximum):
        if requested != path or maximum != local.MAX_SOURCE_BYTES + 1:
            raise storage.StorageFailure('unsupported_source_request')
        current = store.get(operation, version, context=ctx, policy=storage_policy)
        if _stored_restriction(current.metadata) != source_restriction:
            raise storage.StorageFailure('source_restrictions_changed')
        return current.captured.original
    d = define_sec_run(path, version, actor=actor, authorization_basis=authorization_basis, reader=reader,
        prior_run=stored.metadata['provenance']['producing_run'],
        change_reason='authorized reprocessing of a stored original; historical Run/Claims not restored',
        restrictions=source_restriction, role_scope=role_scope)
    policy = local_sec_policy(d)
    return run(d, policy_provider=lambda _: policy, reader=reader), policy

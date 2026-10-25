"""Independently specified F2 expectations through the production Runtime."""
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from open_intelligence.analysis import sec_role as analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import Operation, SourceIdentity, SourceVersion, SourceRestrictions, digest
from open_intelligence.data import local_sources as local, persistence as storage
from open_intelligence.runtime import sec_profile as sec
from open_intelligence.runtime.presentation import render_json, render_text
from open_intelligence.runtime.records import Outcome
from open_intelligence.runtime.runner import PreflightRefusal, run

REAL = Path(__file__).resolve().parents[1] / 'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
SHA = '8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f'


def define(tmp_path, body=None, **kwargs):
    body = REAL.read_bytes() if body is None else body
    path = tmp_path / 'source.xml'
    path.write_bytes(body)
    version = SourceVersion(SourceIdentity('test-second-sec'), digest(body), len(body))
    return sec.define_sec_run(path, version, actor='test operator', authorization_basis='explicit F2 test grant',
                              role_scope='first-two', **kwargs)


def execute(d, policy=None, **kwargs):
    return run(d, policy_provider=policy or (lambda _: sec.local_sec_policy(d)), **kwargs)


def claims(result):
    return sec.SECExecution.claims(result.artifact)


def second(body, before, after):
    start = body.index(b'<signaturePerson>', body.index(b'</signaturePerson>'))
    end = body.index(b'</signaturePerson>', start) + len(b'</signaturePerson>')
    assert before in body[start:end]
    return body[:start] + body[start:end].replace(before, after) + body[end:]


def refuse(result, code, work='extract'):
    assert not result.fulfilled and claims(result) == ()
    step = next(s for s in result.steps if s.work == work)
    assert step.status in ('FAILED', 'BLOCKED') and code in step.reason


def test_original_two_roles_exact_source_evidence_and_core_calls(tmp_path, monkeypatch):
    body = REAL.read_bytes()
    assert len(body) == 14450 and digest(body) == SHA
    seen = []
    core = admission.evaluate_admission
    def observed(*args, **kw):
        decision = core(*args, **kw)
        seen.append(decision)
        return decision
    monkeypatch.setattr(admission, 'evaluate_admission', observed)
    result = execute(define(tmp_path))
    assert result.fulfilled and result.outcome is Outcome.SUCCESS
    assert len(claims(result)) == len(seen) == 2
    expected = [('Tether Holdings, S.A. de C.V.', 'President', (13351, 13697)),
                ('Tether Investments, S.A. de C.V.', 'Sole Administrator', (13704, 14062))]
    for ordinal, (claim, (entity, designation, span)) in enumerate(zip(claims(result), expected, strict=True), 1):
        p = claim.proposal
        assert p.assertion == ('In a signature dated February 7, 2025, Giancarlo Devasini '
                               f'was reported as {designation} of {entity}')
        value = json.loads(p.value)
        assert (value['signer'], value['reporting_entity'], value['reported_role'], value['as_of']) == (
            'Giancarlo Devasini', entity, designation, '2025-02-07')
        assert value['date_basis'] == 'signature date; not SEC filing/publication date'
        evidence = p.evidence
        assert (evidence.location.start, evidence.location.end) == span
        assert evidence.location.version == result.definition.sources[0].expected_version
        assert evidence.quotation == body[slice(*span)] and evidence.role == 'supports'
        assert p.subject.endswith(f'/signature/{ordinal}/signer')
        assert claim.admission.passed and claim.admission.context.component == admission.COMPONENT
        assert claim.admission.context != p.context
        assert p.processing_operation_id == result.artifact('acquire').context.operation_id
        assert claim.semantic_assessment == claim.human_review == 'not-performed'
    assert json.loads(claims(result)[1].proposal.value)['reporting_persons_bytes'] == [5331, 5720]
    assert 'occupation_bytes' not in json.loads(claims(result)[1].proposal.value)
    assert body[13916:13967] == b'Name: Giancarlo Devasini, Title: Sole Administrator'
    assert result.usage.input_bytes == 14450 and result.usage.input_sources == 1
    assert result.usage.extraction_requests == result.usage.adapter_invocations == 1
    assert result.usage.network_calls == result.usage.model_calls == result.usage.api_calls == 0
    assert all(item.eligible for item in result.artifact('present'))
    assert 'Sole Administrator of Tether Investments' in render_text(result, policy=sec.local_sec_policy(result.definition))


def test_relocated_unicode_names_and_changed_dates_are_source_derived(tmp_path):
    body = REAL.read_bytes().replace(b'Giancarlo Devasini', 'Zoë Another'.encode())
    body = body.replace(b'Tether Holdings, S.A. de C.V.', b'First Example Ltd.')
    body = body.replace(b'Tether Investments, S.A. de C.V.', b'Second Example Ltd.')
    body = body.replace(b'02/07/2025', b'11/12/2023').replace(b'Title: President', b'Title: Secretary')
    body = body.replace(b'serve as President', b'serve as Secretary')
    result = execute(define(tmp_path, body))
    assert result.fulfilled and len(claims(result)) == 2
    for claim in claims(result):
        p = claim.proposal
        assert 'Zoë Another' in p.assertion and 'November 12, 2023' in p.assertion
        loc = p.evidence.location
        assert body[loc.start:loc.end] == p.evidence.quotation
        assert loc.version.sha256 == digest(body) != SHA
    assert json.loads(claims(result)[1].proposal.value)['reporting_entity'] == 'Second Example Ltd.'


@pytest.mark.parametrize('before,after,code', [
    (b'/s/ Giancarlo Devasini', b'/s/ Wrong Signer', 'inconsistent_signer'),
    (b'Name: Giancarlo Devasini', b'Name: Wrong Signer', 'inconsistent_signer'),
    (b'Tether Investments, S.A. de C.V.', b'Other Corporation', 'inconsistent_joint_reporting_identity'),
    (b'Tether Investments, S.A. de C.V.', b'Tether Holdings, S.A. de C.V.', 'ambiguous_reporting_entity'),
    (b'Sole Administrator', b'President', 'unsupported_second_role_designation'),
    (b'Sole Administrator', b'not Sole Administrator', 'unsupported_second_role_designation'),
    (b'Sole Administrator', b'Former Sole Administrator', 'unsupported_second_role_designation'),
    (b'Sole Administrator', b'Sole Administrator unless disputed', 'unsupported_second_role_designation'),
    (b'<signaturePerson>', b'<signaturePerson>Signature withdrawn.', 'unsupported_signature_context'),
    (b'<signaturePerson>', b'<signaturePerson status="void">', 'unsupported_signature_context'),
    (b'<signatureDetails>', b'<signatureDetails><!-- signature void -->', 'unsupported_signature_context'),
    (b'<signatureDetails>', b'<signatureDetails><commentText>Signature withdrawn</commentText>', 'unsupported_signature_context'),
    (b'<title>', b'<title status="qualified">', 'missing_or_ambiguous_sec_field'),
    (b'</signatureDetails>', b'</signatureDetails><signatureDetails/>', 'unsupported_signature_context'),
    (b'</title>', b'</title><title>Conflicting role</title>', 'unsupported_signature_context'),
    (b'<date>02/07/2025', b'<date>02/08/2025', 'inconsistent_joint_signature_date'),
    (b'<date>02/07/2025', b'<date>99/99/2025', 'inconsistent_joint_signature_date'),
])
def test_rebound_second_signature_corruption_refuses_before_core(tmp_path, monkeypatch, before, after, code):
    body = second(REAL.read_bytes(), before, after)
    d = define(tmp_path, body)
    assert d.sources[0].expected_version.sha256 == digest(body) != SHA
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **kw: pytest.fail('invalid source reached Core'))
    refuse(execute(d), code)


@pytest.mark.parametrize('change,code', [
    (lambda b: b.replace(b'This statement is being filed by', b'This statement is not being filed by'), 'inconsistent_or_unsupported_joint_context'),
    (lambda b: b.replace(b'</filingPersonName>', b' The second signature is void.</filingPersonName>'), 'inconsistent_or_unsupported_joint_context'),
    (lambda b: b.replace(b'<filingPersonName>', b'<filingPersonName>It is false that '), 'inconsistent_or_unsupported_joint_context'),
    (lambda b: b.replace(b'</filingPersonName>', b'</filingPersonName><filingPersonName>Other</filingPersonName>'), 'missing_or_ambiguous_sec_field'),
    (lambda b: b.replace(b'<signatureInfo>', b'<signatureInfo>Signatures withdrawn.'), 'unsupported_signature_context'),
    (lambda b: b.replace(b'<signatureInfo>', b'<signatureInfo notice="void">'), 'unsupported_signature_context'),
    (lambda b: b.replace(b'<title>Giancarlo Devasini, individually', b'<title>Wrong Signer, individually'), 'inconsistent_signer'),
    (lambda b: b.replace(b'<title>Giancarlo Devasini, individually', b'<title>Giancarlo Devasini, not individually'), 'inconsistent_signer'),
    (lambda b: b.replace(b'<reportingPersonCIK>0002049832', b'<reportingPersonCIK>0002025889'), 'inconsistent_joint_reporting_identity'),
    (lambda b: b.replace(b'<reportingPersonCIK>0002049832', b'<reportingPersonCIK>bad'), 'inconsistent_joint_reporting_identity'),
    (lambda b: b.replace(b'<typeOfReportingPerson>CO', b'<typeOfReportingPerson>IN'), 'first_reporter_not_corporate'),
    (lambda b: b.replace(b'<typeOfReportingPerson>IN', b'<typeOfReportingPerson>CO'), 'inconsistent_joint_reporting_identity'),
    (lambda b: b.replace(b'The principal occupation of', b'It is false that The principal occupation of'), 'inconsistent_or_unsupported_occupation'),
    (lambda b: b.replace(b'<liveTestFlag>LIVE', b'<liveTestFlag>TEST'), 'unsupported_sec_submission_status'),
])
def test_joint_and_f1_context_fail_closed(tmp_path, change, code):
    refuse(execute(define(tmp_path, change(REAL.read_bytes()))), code)


@pytest.mark.parametrize('ordinal', [1, 2, 3])
def test_duplicate_signature_refused(tmp_path, ordinal):
    body = REAL.read_bytes()
    blocks = body.split(b'<signaturePerson>')
    block = b'<signaturePerson>' + blocks[ordinal].split(b'</signaturePerson>')[0] + b'</signaturePerson>'
    body = body.replace(b'</signatureInfo>', block + b'</signatureInfo>')
    refuse(execute(define(tmp_path, body)), 'ambiguous_reporting_entity')


@pytest.mark.parametrize('field', ['role', 'quote', 'source', 'range', 'signer', 'entity', 'designation', 'date',
                                  'assertion', 'context', 'identity', 'extra', 'duplicate', 'missing', 'reverse'])
def test_forged_second_proposal_or_unexpected_claim_never_reaches_core(tmp_path, monkeypatch, field):
    producer = analysis.propose
    def forged(*args, **kwargs):
        first, second_p = producer(*args, **kwargs)
        p = second_p
        if field in ('role', 'quote', 'source', 'range'):
            e = p.evidence
            if field == 'role': e = replace(e, role='qualifies')
            if field == 'quote': e = replace(e, quotation=b'forged')
            if field == 'source': e = replace(e, location=replace(e.location, version=replace(e.location.version, source=SourceIdentity('forged'))))
            if field == 'range': e = replace(e, location=first.evidence.location)
            p = replace(p, evidence=e)
        if field in ('signer', 'entity', 'designation', 'date', 'context'):
            values = json.loads(p.value)
            key = {'signer':'signer', 'entity':'reporting_entity', 'designation':'reported_role',
                   'date':'as_of', 'context':'reporting_persons_bytes'}[field]
            values[key] = 'unsupported'
            p = replace(p, value=json.dumps(values))
        if field == 'assertion': p = replace(p, assertion='Giancarlo owns Tether Investments')
        if field == 'identity': p = replace(p, identity=first.identity)
        if field == 'extra': return (first, p, replace(p, identity=p.identity+'/unexpected'))
        if field == 'duplicate': return (first, first)
        if field == 'missing': return (first,)
        if field == 'reverse': return (p, first)
        return (first, p)
    monkeypatch.setattr(analysis, 'propose', forged)
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **k: pytest.fail('forged proposal reached Core'))
    refuse(execute(define(tmp_path)), 'invalid_sec_proposal_contract')


@pytest.mark.parametrize('role', ['contradicts', 'context'])
def test_other_wrong_evidence_roles(tmp_path, monkeypatch, role):
    producer = analysis.propose
    def forged(*args, **kwargs):
        first, p = producer(*args, **kwargs)
        return first, replace(p, evidence=replace(p.evidence, role=role))
    monkeypatch.setattr(analysis, 'propose', forged)
    refuse(execute(define(tmp_path)), 'invalid_sec_proposal_contract')


@pytest.mark.parametrize('kind,reason', [('missing', 'original not found'), ('changed', 'expected/actual content version mismatch')])
def test_original_unavailable_or_wrong_pin(tmp_path, kind, reason):
    d = define(tmp_path)
    if kind == 'missing': d.sources[0].path.unlink()
    else: d.sources[0].path.write_bytes(REAL.read_bytes()+b' ')
    refuse(execute(d), reason, 'acquire')


@pytest.mark.parametrize('insertion,code', [
    (b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/evil.dtd">', 'dtd_or_entity_forbidden'),
    (b'<!DOCTYPE edgarSubmission [<!ENTITY x SYSTEM "file:///forbidden">]>', 'dtd_or_entity_forbidden'),
    (b'<?xml-stylesheet href="https://unit.invalid/evil"?>', 'unsupported_sec_representation'),
])
def test_malicious_xml_in_two_role_mode(tmp_path, insertion, code):
    body = REAL.read_bytes().replace(b'<edgarSubmission', insertion+b'<edgarSubmission', 1)
    refuse(execute(define(tmp_path, body)), code)


def test_malformed_xml_in_two_role_mode(tmp_path):
    refuse(execute(define(tmp_path, REAL.read_bytes().replace(b'</edgarSubmission>', b''))), 'malformed_xml')


@pytest.mark.parametrize('boundary,component,op,reason', [
    ('acquire', local.COMPONENT, Operation.READ, 'test authorization or source restriction denied'),
    ('extract', analysis.COMPONENT, Operation.PROPOSE, 'current_sec_proposal_use_denied'),
    ('extract', analysis.PACK, Operation.REFERENCE, 'current_sec_proposal_use_denied'),
    ('admit', admission.COMPONENT, Operation.ADMIT, 'current test authorization denied'),
    ('admit', admission.COMPONENT, Operation.REFERENCE, 'current test authorization denied'),
])
def test_revoked_authority_zero_claims_with_actual_reason(tmp_path, boundary, component, op, reason):
    d = define(tmp_path); policy = sec.local_sec_policy(d)
    def current(work):
        return replace(policy, authorization=replace(policy.authorization, grants=frozenset(
            g for g in policy.authorization.grants if not (g.component == component and g.operation == op)))) if work == boundary else policy
    refuse(execute(d, current), reason, boundary)


def test_no_initial_authority(tmp_path):
    d = define(tmp_path); p = sec.local_sec_policy(d)
    with pytest.raises(PreflightRefusal) as refused:
        execute(d, lambda _: replace(p, authorization=None))
    assert refused.value.reasons == ('current_sec_authority_or_presentation_unavailable',)


@pytest.mark.parametrize('denied', [Operation.PROCESS, Operation.PROPOSE, Operation.ADMIT, Operation.REFERENCE, Operation.CONSUME])
def test_restricted_retention_cannot_create_fresh_claims(tmp_path, monkeypatch, denied):
    d = define(tmp_path); result = execute(d)
    assert len(claims(result)) == 2
    ctx, p = sec.storage_access(d, 'retain')
    narrowed = SourceRestrictions(sec.SECOND_PURPOSE, frozenset(op for op in Operation if op != denied))
    directory = tmp_path/'store'
    sec.persist_original(result, directory, 'retain', context=ctx, policy=replace(p, restrictions=(narrowed,)))
    d.sources[0].path.unlink()
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **k: pytest.fail('restricted recovery reached Core'))
    with pytest.raises(PreflightRefusal) as refused:
        sec.read_original(directory, 'retain', d.sources[0].expected_version, actor=d.actor,
                          authorization_basis=d.authorization_basis, role_scope='first-two')
    assert refused.value.reasons == (('current_sec_authority_or_presentation_unavailable',) if denied in (
        Operation.REFERENCE, Operation.CONSUME) else ('required_sec_operation_denied',))


def test_corrupted_stored_original_and_denied_storage(tmp_path):
    d = define(tmp_path); result = execute(d)
    ctx, p = sec.storage_access(d, 'retain'); directory = tmp_path/'store'
    sec.persist_original(result, directory, 'retain', context=ctx, policy=p)
    with pytest.raises(storage.StorageFailure, match='^denied$'):
        sec.read_original(directory, 'retain', d.sources[0].expected_version, actor=d.actor,
                          authorization_basis=d.authorization_basis, role_scope='first-two', deny_read=True)
    with sqlite3.connect(directory/'originals.sqlite3') as db:
        db.execute('UPDATE originals SET content=?', (b'corrupt',))
    with pytest.raises(storage.StorageFailure, match='^corrupt_original$'):
        sec.read_original(directory, 'retain', d.sources[0].expected_version, actor=d.actor,
                          authorization_basis=d.authorization_basis, role_scope='first-two')


def test_fresh_process_recovery_two_claims_without_original(tmp_path):
    path = tmp_path/'source.xml'; path.write_bytes(REAL.read_bytes())
    common = ['--actor','test operator','--source-id','test-second-sec','--sha256',SHA,'--byte-length','14450',
              '--role-scope','first-two','--store',str(tmp_path/'store'),'--storage-operation','two-roles','--json']
    def cli(*args):
        result = subprocess.run([sys.executable, '-m', 'open_intelligence', *args], capture_output=True, text=True, timeout=15)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)
    first = cli('analyze-sec','--source',str(path),*common)
    path.unlink()
    later = cli('read-stored-sec',*common)
    assert later['fulfilled'] and later['definition']['prior_run'] == first['definition']['identity']
    assert later['definition']['identity'] != first['definition']['identity']
    def values(output):
        decisions = next(a['content'] for a in output['artifacts'] if a['identity'] == output['definition']['identity'] + '/admit')
        assert len(decisions) == 2 and all(d['claim'] and not d['validation']['reasons'] for d in decisions)
        return [d['claim']['proposal']['value'] for d in decisions]
    assert values(first) == values(later)


def test_budget_cancellation_and_scope_binding(tmp_path):
    d = define(tmp_path, limits=replace(sec.DEFAULT_LIMITS, extraction_requests=0))
    result = execute(d)
    assert result.outcome is Outcome.BUDGET_EXHAUSTED and claims(result) == ()
    assert 'extraction' in result.violations[0]
    result = execute(define(tmp_path), cancelled=lambda: True)
    assert result.outcome is Outcome.CANCELLED and claims(result) == ()
    d = define(tmp_path)
    with pytest.raises(PreflightRefusal) as refused:
        execute(replace(d, role_scope='first'))
    assert 'invalid_immutable_sec_definition' in refused.value.reasons


def test_restricted_original_in_fresh_process_has_zero_admissions(tmp_path):
    d = define(tmp_path); result = execute(d)
    ctx, p = sec.storage_access(d, 'retain'); directory = tmp_path/'store'
    narrow = SourceRestrictions(sec.SECOND_PURPOSE, frozenset((Operation.READ, Operation.PERSIST)))
    sec.persist_original(result, directory, 'retain', context=ctx, policy=replace(p, restrictions=(narrow,)))
    d.sources[0].path.unlink()
    program = '''import json,sys
from open_intelligence.core import admission
from open_intelligence.core.foundation import SourceIdentity,SourceVersion
from open_intelligence.runtime import sec_profile as sec
from open_intelligence.runtime.runner import PreflightRefusal
calls=[]
def forbidden(*a,**kw):
    calls.append(1)
    raise RuntimeError('restricted original reached admission')
admission.evaluate_admission=forbidden
try:
    sec.read_original(sys.argv[1],'retain',SourceVersion(SourceIdentity('test-second-sec'),sys.argv[2],14450),
        actor='fresh operator',authorization_basis='fresh broad test grant',role_scope='first-two')
except PreflightRefusal as error:
    print(json.dumps({'reasons':error.reasons,'admission_calls':len(calls)}))
else:
    raise RuntimeError('restricted recovery unexpectedly succeeded')
'''
    process = subprocess.run([sys.executable, '-c', program, str(directory), SHA], capture_output=True, text=True, timeout=15)
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout) == {'reasons':['current_sec_authority_or_presentation_unavailable'], 'admission_calls':0}


def test_independent_core_second_claim_refuses_forged_quote_and_source(tmp_path):
    d = define(tmp_path); result = execute(d); p = sec.local_sec_policy(d)
    claim = claims(result)[1]
    refs = local.LocalSourceReferences((result.artifact('acquire'),))
    for evidence, reason in (
        (replace(claim.proposal.evidence, quotation=b'invented'), 'quotation differs from actual original location'),
        (replace(claim.proposal.evidence, location=replace(claim.proposal.evidence.location,
            version=SourceVersion(SourceIdentity('unbound-source'), SHA, 14450))), 'current test authorization denied'),
    ):
        decision = admission.evaluate_admission(replace(claim.proposal, evidence=evidence), references=refs,
            context=claim.admission.context, authorization=p.authorization)
        assert decision.claim is None and reason in decision.validation.reasons


def test_second_reporter_must_be_corporate_and_personal_signature_required(tmp_path):
    body = REAL.read_bytes()
    start = body.index(b'<reportingPersonInfo>', body.index(b'</reportingPersonInfo>'))
    changed = body[:start] + body[start:].replace(b'<typeOfReportingPerson>CO', b'<typeOfReportingPerson>IN', 1)
    refuse(execute(define(tmp_path, changed)), 'inconsistent_joint_reporting_identity')
    start = body.index(b'<signaturePerson>', body.index(b'</signaturePerson>', body.index(b'</signaturePerson>')+1))
    end = body.index(b'</signaturePerson>', start)+len(b'</signaturePerson>')
    refuse(execute(define(tmp_path, body[:start]+body[end:])), 'unsupported_second_role_structure')


def test_two_role_disclosure_revocation_withholds_both_claims(tmp_path):
    d = define(tmp_path); p = sec.local_sec_policy(d); denied = replace(p, present_locally=False)
    result = execute(d, lambda work: denied if work == 'present' else p)
    assert len(claims(result)) == 2 and not result.fulfilled
    output = render_json(result, policy=denied)
    assert 'withheld' in output and 'Sole Administrator' not in output and 'President' not in output
    assert next(s for s in result.steps if s.work == 'present').reason == 'local_sec_presentation_restricted'


@pytest.mark.parametrize('insertion,code', [
    (b'<x>'*20+b'</x>'*20, 'nesting_limit'),
    (b'<xi:include xmlns:xi="http://www.w3.org/2001/XInclude" href="file:///forbidden"/>', 'xinclude_forbidden'),
])
def test_bounded_second_profile_xml(tmp_path, insertion, code):
    result = execute(define(tmp_path, REAL.read_bytes().replace(b'<formData>', b'<formData>'+insertion)))
    assert claims(result) == () and not result.fulfilled
    if code == 'nesting_limit':
        assert result.outcome is Outcome.BUDGET_EXHAUSTED and code in result.violations
    else:
        refuse(result, code)


def test_first_role_purpose_never_authorizes_second_scope(tmp_path, monkeypatch):
    d = define(tmp_path); p = sec.local_sec_policy(d)
    assert p.authorization.purpose == sec.SECOND_PURPOSE
    assert d.sources[0].restrictions.purpose == sec.SECOND_PURPOSE
    assert {s.attempts[0].context.purpose for s in execute(d).steps} == {sec.SECOND_PURPOSE}
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **kw: pytest.fail('wrong purpose reached Core'))
    for wrong in (
        replace(p, authorization=replace(p.authorization, purpose=sec.PURPOSE)),
        replace(p, restrictions=(SourceRestrictions(sec.PURPOSE, frozenset(Operation)),)),
    ):
        with pytest.raises(PreflightRefusal) as refused:
            execute(define(tmp_path), lambda _: wrong)
        assert refused.value.reasons == ('current_sec_authority_or_presentation_unavailable',)


def test_first_role_store_cannot_silently_expand_analytical_purpose(tmp_path, monkeypatch):
    path = tmp_path/'source.xml'; body = REAL.read_bytes(); path.write_bytes(body)
    version = SourceVersion(SourceIdentity('test-second-sec'), SHA, len(body))
    d = sec.define_sec_run(path, version, actor='test operator', authorization_basis='first-role-only test grant')
    result = execute(d); assert len(claims(result)) == 1
    ctx, policy = sec.storage_access(d, 'retain'); directory = tmp_path/'first-store'
    sec.persist_original(result, directory, 'retain', context=ctx, policy=policy)
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **kw: pytest.fail('purpose expansion reached Core'))
    with pytest.raises(storage.StorageFailure, match='^denied$'):
        sec.read_original(directory, 'retain', version, actor=d.actor, authorization_basis=d.authorization_basis,
                          role_scope='first-two')

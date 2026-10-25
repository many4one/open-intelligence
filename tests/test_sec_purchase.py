"""F3 production-path and independently rebound context/authority regressions."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sqlite3
import sys

import pytest

from open_intelligence.analysis import sec_role as analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import (
    Operation, ReportedPurchaseProduction, SourceIdentity, SourceRestrictions, SourceVersion, digest,
)
from open_intelligence.data import local_sources as local, persistence as storage
from open_intelligence.runtime import sec_profile as sec
from open_intelligence.runtime.presentation import render_json, render_text
from open_intelligence.runtime.records import Outcome, encode
from open_intelligence.runtime.runner import PreflightRefusal, run

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / 'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
SHA = '8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f'
SCOPE = 'first-two-and-purchase'


def define(tmp_path, body=None, **kwargs):
    body = REAL.read_bytes() if body is None else body
    path = tmp_path / 'source.xml'
    path.write_bytes(body)
    version = SourceVersion(SourceIdentity('test-f3-sec'), digest(body), len(body))
    return sec.define_sec_run(path, version, actor='test operator', authorization_basis='explicit F3 test grant',
                              role_scope=SCOPE, **kwargs)


def execute(d, policy=None, **kwargs):
    return run(d, policy_provider=policy or (lambda _: sec.local_sec_policy(d)), **kwargs)


def claims(r):
    return sec.SECExecution.claims(r.artifact)


def refuse(r, code, work='extract'):
    assert not r.fulfilled and claims(r) == ()
    step = next(s for s in r.steps if s.work == work)
    assert step.status in ('FAILED', 'BLOCKED') and code in step.reason


def test_original_f3_exact_values_evidence_provenance_and_three_core_calls(tmp_path, monkeypatch):
    raw = REAL.read_bytes()
    assert digest(raw) == SHA and len(raw) == 14450
    seen = []
    core = admission.evaluate_admission
    def observed(*args, **kw):
        decision = core(*args, **kw)
        seen.append(decision)
        return decision
    monkeypatch.setattr(admission, 'evaluate_admission', observed)
    r = execute(define(tmp_path))
    assert r.fulfilled and r.outcome == Outcome.SUCCESS and len(claims(r)) == len(seen) == 3
    assert [c.proposal.predicate for c in claims(r)] == ['reported-role-as-of'] * 2 + ['reported-securities-purchase']
    p = claims(r)[2].proposal
    v = json.loads(p.value)
    assert (v['buyer'], v['buyer_cik'], v['issuer'], v['issuer_cik']) == (
        'Tether Investments, S.A. de C.V.', '0002049832', 'Rumble Inc.', '0001830081')
    assert (v['share_count'], v['share_count_text'], v['unit'], v['share_class']) == (
        103333333, '103,333,333', 'shares', 'Class A Common Stock')
    assert v['par_value_usd_per_share'] == '0.0001'
    assert (v['agreement_date'], v['purchase_date'], v['agreement_party']) == (
        '2024-12-20', '2025-02-07', 'Tether Investments Limited')
    assert v['successor_qualification'] == 'Tether Investments, S.A. de C.V. as successor in interest to Tether Investments Limited'
    assert not any(key in v for key in ('ownership_percentage', 'purchase_price', 'control', 'beneficial_owner'))
    assert v['context_bytes']['issuer'] == [772, 1173]
    assert v['context_bytes']['security'] == [4860, 5293]
    assert (p.evidence.location.start, p.evidence.location.end) == (6938, 7391)
    assert p.evidence.quotation == raw[6938:7391] and raw[6951:7377] in p.evidence.quotation
    assert p.evidence.location.version == r.definition.sources[0].expected_version
    assert p.subject.endswith('/reporting-person/2') and p.identity.endswith('/purchase')
    assert type(p.production) is ReportedPurchaseProduction and p.production.valid()
    assert p.production.mapping_sha256 == digest(p.value.encode()) and p.production.adapter == p.context.component
    assert p.processing_operation_id == r.artifact('acquire').context.operation_id
    assert len(encode(r.artifact('extract'))) <= analysis.LIMITS.proposal_bytes
    for c in claims(r):
        assert c.admission.passed and c.admission.context.component == admission.COMPONENT
        assert c.admission.context.operation_id == r.definition.identity + '/admit/attempt-1'
        assert c.semantic_assessment == c.human_review == 'not-performed'
        assert c.proposal.evidence.quotation == raw[c.proposal.evidence.location.start:c.proposal.evidence.location.end]
    assert r.usage.input_bytes == 14450 and r.usage.input_sources == 1
    assert r.usage.extraction_requests == r.usage.adapter_invocations == 1
    assert r.usage.network_calls == r.usage.api_calls == r.usage.model_calls == r.usage.paid_calls == 0
    assert all(d.eligible for d in r.artifact('present'))
    assert 'The filing reports' in render_text(r, policy=sec.local_sec_policy(r.definition))


def test_changed_source_values_unicode_and_relocated_original_ranges(tmp_path):
    raw = REAL.read_bytes().replace(b'Giancarlo Devasini', 'Zoë Example'.encode())
    for before, after in [(b'Tether Holdings, S.A. de C.V.', b'Alpha Ltd.'),
        (b'Tether Investments, S.A. de C.V.', b'Beta Ltd.'),
        (b'Tether Investments Limited', b'Prior Beta Ltd.'),
        (b'Tether Investments  Limited', b'Prior Beta Ltd.'), (b'Rumble Inc.', b'Gamma Inc.'),
        (b'103,333,333', b'50,000,001'), (b'103333333.00', b'50000001.00'),
        (b'February 7, 2025', b'March 8, 2025'), (b'02/07/2025', b'03/08/2025'),
        (b'December 20, 2024', b'January 9, 2025'), (b'0.0001', b'0.012300')]:
        raw = raw.replace(before, after)
    r = execute(define(tmp_path, raw))
    assert r.fulfilled and len(claims(r)) == 3
    p = claims(r)[2].proposal; v = json.loads(p.value)
    assert (v['buyer'], v['issuer'], v['share_count'], v['par_value_usd_per_share']) == (
        'Beta Ltd.', 'Gamma Inc.', 50000001, '0.012300')
    assert (v['purchase_date'], v['agreement_date']) == ('2025-03-08', '2025-01-09')
    for c in claims(r):
        loc = c.proposal.evidence.location
        assert loc.version.sha256 == digest(raw) != SHA
        assert c.proposal.evidence.quotation == raw[loc.start:loc.end]


@pytest.mark.parametrize('before,after,code', [
    (b') purchased 103,333,333', b') did not purchase 103,333,333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') may purchase 103,333,333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') sold 103,333,333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') purchased approximately 103,333,333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') purchased 103,333.333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') purchased 0', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') purchased 0103333333', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333 shares', b') purchased 103,333,333 dollars', 'unsupported_reported_purchase'),
    (b') purchased 103,333,333', b') purchased 103,333,334', 'inconsistent_or_unsupported_purchase_context'),
    (b'as successor in interest', b'not as successor in interest', 'unsupported_reported_purchase'),
    (b'interest to Tether Investments Limited)', b'interest to Different Entity)', 'unsupported_reported_purchase'),
    (b'which, on February 7, 2025', b'which, on February 8, 2025', 'inconsistent_purchase_dates'),
    (b'which, on February 7, 2025', b'which, on February 30, 2025', 'invalid_purchase_date'),
    (b'On December 20, 2024', b'On December 20, 2025', 'inconsistent_purchase_dates'),
    (b'<fundsSource>', b'<fundsSource>It is false that ', 'unsupported_reported_purchase'),
    (b'</fundsSource>', b' This purchase is disputed.</fundsSource>', 'unsupported_reported_purchase'),
    (b'<fundsSource>', b'<fundsSource status="void">', 'unsupported_purchase_context'),
    (b'</fundsSource>', b'</fundsSource><fundsSource>Other purchase</fundsSource>', 'unsupported_purchase_context'),
    (b'<item3>', b'<item3><!-- Purchase withdrawn -->', 'unsupported_purchase_context'),
    (b'<item3>', b'<item3>Purchase withdrawn.', 'unsupported_purchase_context'),
    (b'<item4>', b'<item4><qualification>Purchase denied</qualification>', 'unsupported_purchase_context'),
    (b'do not have the right', b'have the right', 'inconsistent_or_unsupported_purchase_context'),
    (b'qualified in their entirety', b'not qualified in their entirety', 'inconsistent_or_unsupported_purchase_context'),
    (b'Except as described in Item 3,', b'Including the purchase described in Item 3,', 'inconsistent_or_unsupported_purchase_context'),
    (b'<issuerCIK>0001830081', b'<issuerCIK>0002049832', 'inconsistent_purchase_issuer'),
    (b'<issuerName>Rumble Inc.</issuerName>', b'<issuerName>Other Inc.</issuerName>', 'unsupported_purchase_issuer_context'),
    (b'<securityTitle>Class A', b'<securityTitle>Class B', 'unsupported_purchase_security'),
    (b'$0.0001', b'$0.0000', 'unsupported_purchase_security'),
    (b'<item7>', b'<item7 status="complete">', 'unsupported_purchase_context'),
    (b'<listOfShareholders>None.', b'<listOfShareholders>No purchase occurred.', 'inconsistent_or_unsupported_purchase_context'),
    (b'<ccc>XXXXXXXX', b'<ccc>purchase false', 'unsupported_purchase_field_context'),
    (b'<com:street1>444 Gulf of Mexico Dr', b'<com:street1>No purchase occurred', 'unsupported_purchase_issuer_context'),
    (b'El Salvador.</principalBusinessAddress>', b'El Salvador. The purchase did not occur.</principalBusinessAddress>', 'unsupported_purchase_address_context'),
    (b'<hasBeenConvicted>None', b'<hasBeenConvicted>The purchase is false', 'unsupported_purchase_field_context'),
    (b'<personName>Tether Holdings, S.A. de C.V.', b'<personName>Other Person', 'inconsistent_purchase_party_context'),
    (b'working capital as consideration', b'borrowed funds as consideration', 'unsupported_reported_purchase'),
])
def test_independently_rebound_unsupported_contexts(tmp_path, before, after, code):
    raw = REAL.read_bytes()
    assert before in raw
    changed = raw.replace(before, after)
    d = define(tmp_path, changed)
    assert d.sources[0].expected_version.sha256 == digest(changed) != SHA
    refuse(execute(d), code)


@pytest.mark.parametrize('before,after,code', [
    (b'<?xml version="1.0" encoding="UTF-8"?>', b'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE x SYSTEM "file:///etc/passwd">', 'dtd_or_entity_forbidden'),
    (b'</edgarSubmission>', b'', 'malformed_xml'),
    (b'<item6>', b'<item6><sneaky xmlns="urn:other">Purchase denied</sneaky>', 'unsupported_purchase_context'),
    (b'nor have any shareholder veto rights', b'and have shareholder veto rights', 'inconsistent_or_unsupported_purchase_context'),
])
def test_xml_and_conflicting_context_rebound(tmp_path, before, after, code):
    raw = REAL.read_bytes().replace(before, after)
    refuse(execute(define(tmp_path, raw)), code)


@pytest.mark.parametrize('scope', ['first', 'first-two'])
def test_f1_f2_outputs_preserved_and_old_purpose_cannot_expand(tmp_path, scope):
    d = define(tmp_path)
    old = sec.define_sec_run(d.sources[0].path, d.sources[0].expected_version, actor=d.actor,
        authorization_basis=d.authorization_basis, role_scope=scope)
    old_result = execute(old)
    result = execute(d)
    assert [c.proposal.value for c in claims(old_result)] == [c.proposal.value for c in claims(result)][:len(claims(old_result))]
    p = sec.local_sec_policy(old)
    with pytest.raises(PreflightRefusal):
        execute(d, policy=lambda _: p)
    with pytest.raises(PreflightRefusal):
        execute(d, policy=lambda _: replace(sec.local_sec_policy(d), restrictions=p.restrictions))


@pytest.mark.parametrize('component,operation', [
    (analysis.COMPONENT, Operation.PROPOSE), (analysis.PACK, Operation.REFERENCE),
    (admission.COMPONENT, Operation.ADMIT), (local.COMPONENT, Operation.READ),
    (sec.COMPONENT, Operation.CONSUME),
])
def test_missing_f3_grants_fail_before_execution(tmp_path, component, operation):
    d = define(tmp_path); p = sec.local_sec_policy(d)
    auth = replace(p.authorization, grants=frozenset(g for g in p.authorization.grants
        if (g.component, g.operation) != (component, operation)))
    with pytest.raises(PreflightRefusal):
        execute(d, policy=lambda _: replace(p, authorization=auth))


@pytest.mark.parametrize('attack', ['value', 'subject', 'predicate', 'range', 'quotation', 'role', 'processing',
                                   'attribution', 'limit', 'missing', 'extra', 'reverse'])
def test_forged_purchase_proposal_batch_refused_before_core(tmp_path, monkeypatch, attack):
    original = analysis.propose
    calls = []
    def forged(*args, **kw):
        batch = original(*args, **kw); p = batch[2]
        mutations = dict(value=lambda: replace(p, value=p.value.replace('103333333', '103333334')),
            subject=lambda: replace(p, subject='personal-owner'), predicate=lambda: replace(p, predicate='controls'),
            range=lambda: replace(p, evidence=replace(p.evidence, location=replace(p.evidence.location, start=6951))),
            quotation=lambda: replace(p, evidence=replace(p.evidence, quotation=b'Purchase verified')),
            role=lambda: replace(p, evidence=replace(p.evidence, role='contradicts')),
            processing=lambda: replace(p, processing_operation_id='forged'),
            attribution=lambda: replace(p, production=replace(p.production, mode='deterministic-fixture-test')),
            limit=lambda: replace(p, limitations=()))
        if attack == 'missing': return batch[:2]
        if attack == 'extra': return batch + (p,)
        if attack == 'reverse': return batch[::-1]
        return batch[:2] + (mutations[attack](),)
    monkeypatch.setattr(analysis, 'propose', forged)
    monkeypatch.setattr(admission, 'evaluate_admission', lambda *a, **kw: calls.append(a))
    refuse(execute(define(tmp_path)), 'invalid_sec_proposal_contract')
    assert not calls


def test_independent_core_rechecks_purchase_attribution_and_original(tmp_path):
    d = define(tmp_path); r = execute(d); p = claims(r)[2].proposal
    policy = sec.local_sec_policy(d); executor = sec.SECExecution(d)
    refs = executor.references(r.artifact, policy); ctx = executor.context('admit', 2)
    for forged, reason in [(replace(p, evidence=replace(p.evidence, quotation=b'false')), 'quotation differs'),
        (replace(p, production=replace(p.production, mapping_sha256='bad')), 'invalid structured'),
        (replace(p, production=replace(p.production, revision='unrecognized')), 'invalid structured'),
        (replace(p, processing_operation_id='forged'), 'input processing attribution mismatch')]:
        decision = admission.evaluate_admission(forged, references=refs, context=ctx, authorization=policy.authorization)
        assert decision.claim is None and any(reason in s for s in decision.validation.reasons)


def test_fresh_process_original_recovery_and_denied_storage(tmp_path):
    d = define(tmp_path); r = execute(d); store = tmp_path / 'store'
    ctx, p = sec.storage_access(d, 'f3-capture')
    sec.persist_original(r, store, 'f3-capture', context=ctx, policy=p)
    d.sources[0].path.unlink()
    args = [sys.executable, '-m', 'open_intelligence', 'read-stored-sec', '--actor', d.actor,
        '--store', str(store), '--storage-operation', 'f3-capture', '--source-id', 'test-f3-sec',
        '--sha256', SHA, '--byte-length', '14450', '--role-scope', SCOPE, '--json']
    fresh = subprocess.run(args, capture_output=True, text=True, check=True)
    result = json.loads(fresh.stdout)
    assert result['fulfilled'] and result['definition']['prior_run'] == d.identity
    assert result['definition']['identity'] != d.identity
    admitted, = [a['content'] for a in result['artifacts'] if a['identity'].endswith('/admit')]
    assert [a['claim']['proposal']['value'] for a in admitted] == [c.proposal.value for c in claims(r)]
    denied = subprocess.run(args + ['--deny-storage-read'], capture_output=True, text=True)
    assert denied.returncode == 2 and not denied.stdout and 'Storage refused: denied' in denied.stderr


@pytest.mark.parametrize('old_scope', ['first', 'first-two'])
def test_stored_old_purpose_cannot_authorize_purchase(tmp_path, old_scope):
    d = define(tmp_path)
    old = sec.define_sec_run(d.sources[0].path, d.sources[0].expected_version, actor=d.actor,
        authorization_basis=d.authorization_basis, role_scope=old_scope)
    r = execute(old); ctx, p = sec.storage_access(old, 'old')
    sec.persist_original(r, tmp_path / 'store', 'old', context=ctx, policy=p)
    with pytest.raises(storage.StorageFailure, match='denied'):
        sec.read_original(tmp_path / 'store', 'old', d.sources[0].expected_version,
                          actor=d.actor, authorization_basis=d.authorization_basis, role_scope=SCOPE)


def test_restrictions_revoked_between_extract_and_admit(tmp_path):
    d = define(tmp_path); p = sec.local_sec_policy(d)
    def current(boundary):
        if boundary == 'admit':
            return replace(p, restrictions=(SourceRestrictions(sec.PURCHASE_PURPOSE,
                frozenset(Operation) - {Operation.ADMIT}),))
        return p
    r = execute(d, policy=current)
    assert not r.fulfilled and not claims(r)


def test_old_pin_mutation_refused_during_acquisition(tmp_path):
    d = define(tmp_path); d.sources[0].path.write_bytes(REAL.read_bytes().replace(b'purchased', b'not bought'))
    refuse(execute(d), 'expected/actual content version mismatch', work='acquire')


@pytest.mark.parametrize('denied', [Operation.PROCESS, Operation.PROPOSE, Operation.ADMIT, Operation.REFERENCE, Operation.CONSUME])
def test_retained_f3_restrictions_cannot_be_lifted_by_fresh_grants(tmp_path, denied):
    d = define(tmp_path); r = execute(d)
    ctx, policy = sec.storage_access(d, 'retain')
    narrow = SourceRestrictions(sec.PURCHASE_PURPOSE, frozenset(Operation) - {denied})
    sec.persist_original(r, tmp_path / 'store', 'retain', context=ctx, policy=replace(policy, restrictions=(narrow,)))
    with pytest.raises(PreflightRefusal):
        sec.read_original(tmp_path / 'store', 'retain', d.sources[0].expected_version,
            actor='fresh operator', authorization_basis='fresh broad grant', role_scope=SCOPE)


def test_restricted_original_fresh_process_has_no_core_admissions(tmp_path):
    d = define(tmp_path); r = execute(d); ctx, p = sec.storage_access(d, 'retain')
    narrow = SourceRestrictions(sec.PURCHASE_PURPOSE, frozenset((Operation.READ, Operation.PERSIST)))
    sec.persist_original(r, tmp_path / 'store', 'retain', context=ctx, policy=replace(p, restrictions=(narrow,)))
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
    sec.read_original(sys.argv[1],'retain',SourceVersion(SourceIdentity('test-f3-sec'),sys.argv[2],14450),
        actor='fresh operator',authorization_basis='fresh broad grant',role_scope='first-two-and-purchase')
except PreflightRefusal as error:
    print(json.dumps({'reasons':error.reasons,'admission_calls':len(calls)}))
else:
    raise RuntimeError('restricted recovery unexpectedly succeeded')
'''
    process = subprocess.run([sys.executable, '-c', program, str(tmp_path / 'store'), SHA],
                             capture_output=True, text=True, timeout=15, check=True)
    assert json.loads(process.stdout) == {'reasons': ['current_sec_authority_or_presentation_unavailable'], 'admission_calls': 0}


def test_corrupt_f3_original_refuses_recovery(tmp_path):
    d = define(tmp_path); r = execute(d); ctx, p = sec.storage_access(d, 'retain')
    directory = tmp_path / 'store'
    sec.persist_original(r, directory, 'retain', context=ctx, policy=p)
    with sqlite3.connect(directory / 'originals.sqlite3') as connection:
        connection.execute('UPDATE originals SET content=?', (b'changed',))
    with pytest.raises(storage.StorageFailure, match='corrupt_original'):
        sec.read_original(directory, 'retain', d.sources[0].expected_version,
            actor=d.actor, authorization_basis=d.authorization_basis, role_scope=SCOPE)


def test_f3_immutable_scope_resources_and_presentation_revocation(tmp_path):
    d = define(tmp_path)
    with pytest.raises(PreflightRefusal):
        execute(replace(d, role_scope='first-two'))
    limited = define(tmp_path, limits=replace(sec.DEFAULT_LIMITS, extraction_requests=0))
    r = execute(limited)
    assert r.outcome == Outcome.BUDGET_EXHAUSTED and not claims(r)
    r = execute(d, cancelled=lambda: True)
    assert r.outcome == Outcome.CANCELLED and not claims(r)
    d = define(tmp_path)
    r = execute(d)
    p = sec.local_sec_policy(d)
    assert json.loads(render_json(r, policy=replace(p, present_locally=False))) == {
        'presentation': 'withheld under current authorization'}


@pytest.mark.parametrize('before,after', [
    (b'primarily to make strategic investments', b'to deny the purchase and make strategic investments'),
    (b'representing 32.6%', b'not representing 32.6%'),
    (b'103333333.00</sharedVotingPower>', b'0.00</sharedVotingPower>'),
    (b'Class A Common Stock.</fundsSource>', b'Class A Common Stock, subject to cancellation.</fundsSource>'),
    (b'<formData>', b'<formData><!-- Transaction is cancelled -->'),
])
def test_qualifications_outside_primary_sentence_refused_with_rebound_source(tmp_path, before, after):
    raw = REAL.read_bytes(); assert before in raw
    r = execute(define(tmp_path, raw.replace(before, after)))
    assert not r.fulfilled and not claims(r)
    assert next(s for s in r.steps if s.work == 'extract').status == 'FAILED'

"""Real first-role execution plus bounded security/authority/producer contracts."""
from dataclasses import replace
from html import escape
import json
from pathlib import Path
import subprocess
import sys

import pytest

from open_intelligence.analysis import sec_role as analysis
from open_intelligence.core import admission
from open_intelligence.core.foundation import Operation, SourceIdentity, SourceVersion, digest
from open_intelligence.data import local_sources as local, persistence as storage
from open_intelligence.runtime import sec_profile as sec
from open_intelligence.runtime.presentation import render_json
from open_intelligence.runtime.records import Outcome
from open_intelligence.runtime.runner import PreflightRefusal, run

REAL = Path(__file__).resolve().parents[1] / 'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'


def document(entity='Example & Partners Ltd.', signer='Éva Example', role='Chair', date='03/04/2024'):
    entity, signer, role = map(escape, (entity, signer, role))
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<edgarSubmission xmlns="{analysis.NS}"><headerData><submissionType>SCHEDULE 13D</submissionType>
<filerInfo><filer><filerCredentials><cik>0001234567</cik></filerCredentials></filer><liveTestFlag>LIVE</liveTestFlag></filerInfo></headerData>
<formData><coverPageHeader><dateOfEvent>{date}</dateOfEvent></coverPageHeader><reportingPersons>
<reportingPersonInfo><reportingPersonCIK>0001234567</reportingPersonCIK><reportingPersonName>{entity}</reportingPersonName>
<typeOfReportingPerson>CO</typeOfReportingPerson></reportingPersonInfo></reportingPersons>
<items1To7><item2><principalJob>The principal occupation of {signer} is to serve as {role} of {entity}</principalJob></item2></items1To7>
<signatureInfo><signaturePerson><signatureReportingPerson>{entity}</signatureReportingPerson><signatureDetails>
<signature>/s/ {signer}</signature><title>Name: {signer}, Title: {role}</title><date>{date}</date>
</signatureDetails></signaturePerson></signatureInfo></formData></edgarSubmission>'''.encode()


def define(tmp_path, body=None, **changes):
    body = document() if body is None else body
    path = tmp_path / 'source.xml'
    path.write_bytes(body)
    version = SourceVersion(SourceIdentity('test-sec-original'), digest(body), len(body))
    return sec.define_sec_run(path, version, actor='test operator', authorization_basis='explicit synthetic test grant', **changes)


def execute(d, policy=None, **kwargs):
    return run(d, policy_provider=policy or (lambda _: sec.local_sec_policy(d)), **kwargs)


def claims(result):
    return sec.SECExecution.claims(result.artifact)


def test_real_original_produces_one_independently_admitted_claim(tmp_path, monkeypatch):
    d = define(tmp_path, REAL.read_bytes())
    seen = []
    original = admission.evaluate_admission
    def core(*args, **kwargs):
        seen.append(kwargs['context'])
        return original(*args, **kwargs)
    monkeypatch.setattr(admission, 'evaluate_admission', core)
    result = execute(d)
    assert result.fulfilled and result.outcome is Outcome.SUCCESS
    claim, = claims(result)
    p = claim.proposal
    assert p.assertion == ('In a signature dated February 7, 2025, Giancarlo Devasini '
                           'was reported as President of Tether Holdings, S.A. de C.V.')
    assert json.loads(p.value)['reported_role'] == 'President'
    loc = p.evidence.location
    assert REAL.read_bytes()[loc.start:loc.end] == p.evidence.quotation
    assert b'Tether Holdings' in p.evidence.quotation and b'02/07/2025' in p.evidence.quotation
    assert loc.version.sha256 == digest(REAL.read_bytes())
    assert seen == [claim.admission.context] and seen[0].component == admission.COMPONENT
    assert seen[0].component != p.context.component and claim.admission.passed
    assert p.processing_operation_id == result.artifact('acquire').context.operation_id
    assert result.usage.input_bytes == 14450 and result.usage.extraction_requests == 1
    assert result.usage.adapter_invocations == 1 and result.usage.network_calls == result.usage.model_calls == 0
    assert claim.semantic_assessment == 'not-performed' and claim.human_review == 'not-performed'
    assert 'not independently established' in ';'.join(p.limitations)
    assert len(claims(result)) == 1  # Other roles/transactions are not emitted.


def test_source_derived_names_role_date_unicode_and_relocated_bytes(tmp_path):
    body = document(entity='Other Company Ltd.', signer='Zoë Another', role='Secretary', date='11/12/2023')
    body = body.replace(b'<signatureInfo>', b'<!-- different leading bytes -->\n<signatureInfo>')
    r = execute(define(tmp_path, body))
    p, = (c.proposal for c in claims(r))
    assert p.assertion == 'In a signature dated November 12, 2023, Zoë Another was reported as Secretary of Other Company Ltd.'
    assert 'Giancarlo' not in p.assertion and 'President' not in p.assertion
    loc = p.evidence.location
    assert body[loc.start:loc.end] == p.evidence.quotation
    assert b'<signaturePerson>' == p.evidence.quotation[:17]


def test_predefined_xml_escapes_and_original_byte_reference(tmp_path):
    r = execute(define(tmp_path))
    p, = (c.proposal for c in claims(r))
    assert 'Example & Partners Ltd.' in p.assertion
    assert b'&amp;' in p.evidence.quotation


@pytest.mark.parametrize('change,code', [
    (lambda b: b.replace(b'Title: Chair', b'Title: President'), 'inconsistent_or_unsupported_occupation'),
    (lambda b: b.replace(b'/s/ ', b'/s/ Wrong '), 'inconsistent_signer'),
    (lambda b: b.replace(b'<date>03/04/2024', b'<date>03/05/2024'), 'unsupported_event_signature_date_difference'),
    (lambda b: b.replace(b'<date>03/04/2024', b'<date>99/99/2024'), 'invalid_signature_date'),
    (lambda b: b.replace(b'<cik>0001234567', b'<cik>0000000001'), 'inconsistent_filer_identity'),
    (lambda b: b.replace(b'<typeOfReportingPerson>CO', b'<typeOfReportingPerson>IN'), 'first_reporter_not_corporate'),
    (lambda b: b.replace(b'</title>', b'</title><title>Conflicting second role</title>'), 'unsupported_signature_context'),
    (lambda b: b.replace(b'<principalJob>', b'<principalJob>Contradiction. The principal occupation of Other is to serve as Other. '), 'inconsistent_or_unsupported_occupation'),
    (lambda b: b.replace(b'<principalJob>', b'<principalJob>\xc3\x89va Example is not Chair. '), 'inconsistent_or_unsupported_occupation'),
    (lambda b: b.replace(b'</edgarSubmission>', b''), 'malformed_xml'),
    (lambda b: b.replace(b'SCHEDULE 13D', b'SCHEDULE 13D/A'), 'unsupported_sec_submission_type'),
    (lambda b: b.replace(analysis.NS.encode(), b'https://unsupported.invalid'), 'unsupported_sec_representation'),
    (lambda b: b.replace(b'encoding="UTF-8"', b'encoding="ISO-8859-1"'), 'unsupported_encoding'),
    (lambda b: b.replace(b'version="1.0"', b'version="1.1"'), 'unsupported_xml_version'),
])
def test_unsupported_or_contradictory_input_no_claim(tmp_path, change, code):
    # Rebind to modified bytes deliberately: semantic checks must also fail,
    # rather than relying solely on the original digest pin.
    r = execute(define(tmp_path, change(document())))
    assert not r.fulfilled and not claims(r)
    assert r.artifact('extract')['failure'] == code


@pytest.mark.parametrize('prefix', [
    b'<!DOCTYPE edgarSubmission [<!ENTITY x "malicious">]>',
    b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/external.dtd">',
    b'<!DOCTYPE edgarSubmission [<!ENTITY x SYSTEM "file:///forbidden/canary">]>',
])
def test_dtd_and_entity_refused_before_lxml(tmp_path, monkeypatch, prefix):
    body = document().replace(b'<edgarSubmission ', prefix + b'<edgarSubmission ', 1)
    def forbidden(*a, **k):
        pytest.fail('libxml invoked on a forbidden declaration')
    monkeypatch.setattr(analysis.etree, 'fromstring', forbidden)
    r = execute(define(tmp_path, body))
    assert not claims(r) and r.artifact('extract')['failure'] == 'dtd_or_entity_forbidden'


@pytest.mark.parametrize('insert,code', [
    (b'<?xml-stylesheet href="https://unit.invalid/style.xsl"?>', 'unsupported_sec_representation'),
    (b'<xi:include xmlns:xi="http://www.w3.org/2001/XInclude" href="file:///canary"/>', 'xinclude_forbidden'),
    (b'<x>' * 20 + b'</x>' * 20, 'nesting_limit'),
    (b'<x/>' * 600, 'element_limit'),
])
def test_active_or_resource_heavy_xml_refused(tmp_path, insert, code):
    body = document().replace(b'<formData>', b'<formData>' + insert)
    r = execute(define(tmp_path, body))
    assert not claims(r)
    if code in {'nesting_limit','element_limit'}:
        assert r.outcome is Outcome.BUDGET_EXHAUSTED
    else:
        assert r.artifact('extract')['failure'] == code


def test_missing_modified_and_oversized_original(tmp_path):
    d = define(tmp_path)
    d.sources[0].path.unlink()
    r = execute(d)
    assert r.artifact('acquire').state == 'missing' and not claims(r)
    d = define(tmp_path)
    d.sources[0].path.write_bytes(document() + b'<!--changed-->')
    r = execute(d)
    assert r.artifact('acquire').state == 'invalid' and not claims(r)
    d = define(tmp_path)
    d.sources[0].path.write_bytes(b'x' * 16385)
    r = execute(d)
    assert r.outcome is Outcome.BUDGET_EXHAUSTED and r.usage.input_sources == 0 and not claims(r)


def test_current_authority_required_before_execution(tmp_path):
    d = define(tmp_path)
    p = sec.local_sec_policy(d)
    with pytest.raises(PreflightRefusal):
        execute(d, policy=lambda _: replace(p, authorization=None))


@pytest.mark.parametrize('boundary,component,operation', [
    ('extract', analysis.COMPONENT, Operation.PROPOSE),
    ('extract', analysis.PACK, Operation.REFERENCE),
    ('admit', admission.COMPONENT, Operation.ADMIT),
    ('admit', admission.COMPONENT, Operation.REFERENCE),
    ('acquire', local.COMPONENT, Operation.READ),
])
def test_authority_revocation_between_steps(tmp_path, boundary, component, operation):
    d = define(tmp_path)
    p = sec.local_sec_policy(d)
    def current(work):
        if work == boundary:
            return replace(p, authorization=replace(p.authorization, grants=frozenset(
                g for g in p.authorization.grants if not (g.component == component and g.operation == operation))))
        return p
    r = execute(d, policy=current)
    assert not r.fulfilled and not claims(r)


def test_disclosure_revocation_withholds_admitted_claim(tmp_path):
    d = define(tmp_path);p = sec.local_sec_policy(d)
    denied = replace(p, present_locally=False)
    r = execute(d, policy=lambda work: denied if work == 'present' else p)
    assert claims(r) and not r.fulfilled and r.outcome is Outcome.PARTIAL_SUCCESS
    assert 'withheld' in render_json(r, policy=denied) and 'Chair' not in render_json(r, policy=denied)


def test_producer_forgery_independently_refused(tmp_path, monkeypatch):
    original = analysis.propose
    def forge(*a, **kw):
        return replace(original(*a, **kw), assertion='invented ownership conclusion')
    monkeypatch.setattr(analysis, 'propose', forge)
    r = execute(define(tmp_path))
    assert not claims(r) and next(s.reason for s in r.steps if s.work == 'extract') == 'invalid_sec_proposal_contract'


def test_core_rejects_modified_quotation_and_attribution(tmp_path):
    d = define(tmp_path);p = sec.local_sec_policy(d);r = execute(d)
    c, = claims(r)
    refs = local.LocalSourceReferences((r.artifact('acquire'),))
    for proposal in (replace(c.proposal, evidence=replace(c.proposal.evidence, quotation=b'fabrication')),
                     replace(c.proposal, production=replace(c.proposal.production, revision='unsupported'))):
        decision = admission.evaluate_admission(proposal, references=refs, context=c.admission.context, authorization=p.authorization)
        assert decision.claim is None and not decision.validation.passed


def test_fresh_process_original_recovery_no_source_fallback(tmp_path):
    body = document(); path = tmp_path/'original.xml';path.write_bytes(body)
    common = ['--actor','test operator','--source-id','unit-sec-original','--sha256',digest(body),'--byte-length',str(len(body)),
              '--store',str(tmp_path/'store'),'--storage-operation','first-capture','--json']
    def cli(*args):
        return subprocess.run([sys.executable,'-m','open_intelligence',*args],capture_output=True,text=True,timeout=20)
    written = cli('analyze-sec','--source',str(path),*common)
    assert written.returncode == 0, written.stderr
    first = json.loads(written.stdout)
    path.unlink()
    recovered = cli('read-stored-sec',*common)
    assert recovered.returncode == 0, recovered.stderr
    later = json.loads(recovered.stdout)
    assert later['fulfilled'] and later['definition']['prior_run'] == first['definition']['identity']
    assert later['definition']['identity'] != first['definition']['identity']
    denied = cli('read-stored-sec',*common,'--deny-storage-read')
    assert denied.returncode == 2 and denied.stdout == '' and 'Storage refused: denied' in denied.stderr


def test_cancellation_and_resource_budget(tmp_path):
    d = define(tmp_path)
    r = execute(d, cancelled=lambda: True)
    assert r.outcome is Outcome.CANCELLED and not claims(r)
    d = define(tmp_path, limits=replace(sec.DEFAULT_LIMITS, extraction_requests=0))
    r = execute(d)
    assert r.outcome is Outcome.BUDGET_EXHAUSTED and not claims(r)


def test_external_schema_and_duplicate_entity_are_unsupported(tmp_path):
    schema = document().replace(b'<edgarSubmission ',
        b'<edgarSubmission xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="https://unit.invalid/schema" ',1)
    r = execute(define(tmp_path, schema))
    assert not claims(r) and r.artifact('extract')['failure'] == 'unsupported_sec_representation'
    body = document()
    start, end = body.index(b'<reportingPersonInfo>'), body.index(b'</reportingPersonInfo>')+len(b'</reportingPersonInfo>')
    body = body.replace(b'</reportingPersons>',body[start:end]+b'</reportingPersons>')
    r = execute(define(tmp_path, body))
    assert not claims(r) and r.artifact('extract')['failure'] == 'ambiguous_reporting_entity'


def test_source_restriction_and_original_retention_are_separate_grants(tmp_path):
    d = define(tmp_path);p = sec.local_sec_policy(d)
    def restricted(work):
        if work == 'extract':
            return replace(p, restrictions=(replace(p.restrictions[0],allowed_operations=frozenset(
                op for op in p.restrictions[0].allowed_operations if op != Operation.PROPOSE)),))
        return p
    r = execute(d, policy=restricted)
    assert not claims(r)
    d = define(tmp_path);r = execute(d)
    ctx, policy = sec.storage_access(d, 'retain')
    directory = tmp_path/'denied-store'
    with pytest.raises(storage.StorageFailure, match='denied'):
        sec.persist_original(r,directory,'retain',context=ctx,policy=replace(policy,authorization=None))
    assert not directory.exists()


def test_corrupt_store_does_not_fall_back_to_source(tmp_path):
    import sqlite3
    d = define(tmp_path);r = execute(d)
    ctx, policy = sec.storage_access(d, 'retain')
    directory = tmp_path/'store'
    sec.persist_original(r,directory,'retain',context=ctx,policy=policy)
    # Controlled storage corruption; the production reader must reject it even
    # though a valid original is still available on disk.
    with sqlite3.connect(directory/'originals.sqlite3') as connection:
        connection.execute("UPDATE originals SET content=?",(b'changed',))
    with pytest.raises(storage.StorageFailure,match='corrupt_original'):
        sec.read_original(directory,'retain',d.sources[0].expected_version,
                          actor=d.actor,authorization_basis=d.authorization_basis)


def test_review_retention_policy_is_preserved(tmp_path):
    from open_intelligence.core.foundation import SourceRestrictions
    d = define(tmp_path); r = execute(d)
    ctx, policy = sec.storage_access(d, 'restricted')
    allowed = SourceRestrictions(sec.PURPOSE, frozenset((Operation.READ, Operation.PERSIST)))
    policy = replace(policy, restrictions=(allowed,))
    directory = tmp_path/'store'
    sec.persist_original(r, directory, 'restricted', context=ctx, policy=policy)
    stored = storage.LocalOriginalStore(directory).get('restricted', d.sources[0].expected_version,
                                                       context=ctx, policy=policy)
    assert set(stored.metadata['restrictions']['allowed_operations']) == {'read', 'persist'}
    assert stored.captured.original == d.sources[0].path.read_bytes()


@pytest.mark.parametrize('denied', [None, Operation.PROCESS, Operation.PROPOSE, Operation.ADMIT,
                                  Operation.CONSUME, Operation.REFERENCE])
def test_review_stored_restrictions_cannot_be_widened_by_new_grants(tmp_path, monkeypatch, denied):
    import time
    from open_intelligence.core.foundation import SourceRestrictions
    d = define(tmp_path); r = execute(d)
    operations = (frozenset((Operation.READ, Operation.PERSIST)) if denied is None
                  else frozenset(op for op in Operation if op != denied))
    allowed = SourceRestrictions(sec.PURPOSE, operations)
    ctx, policy = sec.storage_access(d, 'restricted')
    store = storage.LocalOriginalStore(tmp_path/'store')
    capture = r.artifact('acquire')
    store.put('restricted', capture.captured, capture_context=capture.context, captured_at=int(time.time()),
        restrictions=allowed, provenance={'profile':sec.PROFILE, 'producing_run':d.identity},
        limitations=('restricted original retained for review',), context=ctx,
        policy=replace(policy, restrictions=(allowed,)))
    # Broad fresh local grants cannot restore any operation prohibited by the source.
    def no_admission(*a, **k):
        pytest.fail('restricted recovered original reached Core admission')
    monkeypatch.setattr(admission, 'evaluate_admission', no_admission)
    with pytest.raises(PreflightRefusal):
        sec.read_original(store.directory, 'restricted', d.sources[0].expected_version,
                          actor=d.actor, authorization_basis=d.authorization_basis)


def test_review_retention_preserves_narrowing_recorded_during_run(tmp_path):
    d = define(tmp_path); policy = sec.local_sec_policy(d)
    narrow = replace(policy, restrictions=(replace(policy.restrictions[0], allowed_operations=frozenset(
        op for op in Operation if op != Operation.PERSIST)),))
    result = execute(d, policy=lambda work: narrow if work == 'present' else policy)
    assert result.fulfilled
    ctx, broad = sec.storage_access(d, 'retain')
    directory = tmp_path/'store'
    with pytest.raises(storage.StorageFailure, match='denied'):
        sec.persist_original(result, directory, 'retain', context=ctx, policy=broad)
    assert not directory.exists()


@pytest.mark.parametrize('bad', [None, {}, {'purpose':'wrong purpose','allowed_operations':['read','persist']},
    {'purpose':sec.PURPOSE,'allowed_operations':['read','persist','unknown-operation']},
    {'purpose':sec.PURPOSE,'allowed_operations':['read','read','persist']}])
def test_review_incompatible_stored_restriction_metadata_fails_closed(tmp_path, bad):
    import sqlite3
    d = define(tmp_path); r = execute(d); ctx, policy = sec.storage_access(d, 'retain')
    directory = tmp_path/'store'
    sec.persist_original(r, directory, 'retain', context=ctx, policy=policy)
    # Controlled format mutation, with a consistent metadata digest/accounting:
    # original bytes remain intact. This is not a production metadata-edit API.
    with sqlite3.connect(directory/'originals.sqlite3') as db:
        metadata = json.loads(db.execute('SELECT metadata FROM operations').fetchone()[0])
        if bad is None:
            del metadata['restrictions']
        else:
            metadata['restrictions'] = bad
        raw = json.dumps(metadata,sort_keys=True,separators=(',',':')).encode()
        db.execute('UPDATE operations SET metadata=?,fingerprint=?,reserved=?',
                   (raw,digest(raw),d.sources[0].expected_version.byte_length+len(raw)))
    with pytest.raises(storage.StorageFailure):
        sec.read_original(directory,'retain',d.sources[0].expected_version,
                          actor=d.actor,authorization_basis=d.authorization_basis)


@pytest.mark.parametrize('change', [
    lambda b: b.replace(b'The principal occupation of Giancarlo',
                       b'It is false that The principal occupation of Giancarlo',1),
    lambda b: b.replace(b'The principal occupation of Giancarlo',
                       b'This is an obsolete example. The principal occupation of Giancarlo',1),
    lambda b: b.replace(b'<signatureDetails>',
        b'<signatureDetails><commentText>This signature is void. The role below is an obsolete example.</commentText>',1),
    lambda b: b.replace(b'<signaturePerson>',b'<signaturePerson>Signature withdrawn. ',1),
    lambda b: b.replace(b'<signatureDetails>',b'<signatureDetails><!-- signature is void -->',1),
    lambda b: b.replace(b'</signatureDetails>',b'</signatureDetails><signatureDetails/>',1),
    lambda b: b.replace(b'<liveTestFlag>LIVE</liveTestFlag>',b'<liveTestFlag>TEST</liveTestFlag>',1),
    lambda b: b.replace(b'<title>',b'<title status="void">',1),
])
def test_review_real_rebound_qualifications_admit_no_claim(tmp_path, change):
    original = REAL.read_bytes(); changed = change(original)
    assert changed != original
    d = define(tmp_path, changed)
    assert d.sources[0].expected_version.sha256 == digest(changed)
    assert d.sources[0].expected_version.byte_length == len(changed)
    r = execute(d)
    assert not r.fulfilled and not claims(r)
    assert next(s for s in r.steps if s.work == 'extract').status == 'FAILED'


@pytest.mark.parametrize('role', ['contradicts','context','qualifies'])
def test_review_wrong_evidence_role_refused_before_admission(tmp_path, monkeypatch, role):
    original = analysis.propose
    def forge(*args, **kwargs):
        p = original(*args, **kwargs)
        return replace(p, evidence=replace(p.evidence, role=role))
    monkeypatch.setattr(analysis,'propose',forge)
    def no_admission(*a, **k):
        pytest.fail('wrong Evidence role reached Core admission')
    monkeypatch.setattr(admission,'evaluate_admission',no_admission)
    r = execute(define(tmp_path))
    assert not claims(r) and not r.fulfilled
    assert next(s.reason for s in r.steps if s.work == 'extract') == 'invalid_sec_proposal_contract'


def test_review_actual_parser_versions_are_frozen_in_run_and_extraction(tmp_path):
    import platform
    from lxml import etree
    from xml.parsers import expat
    d = define(tmp_path); r = execute(d)
    config = dict(d.extraction_configuration)
    assert config['python'] == platform.python_version()
    assert config['lxml'] == str(etree.LXML_VERSION)
    assert config['libxml'] == str(etree.LIBXML_VERSION)
    assert config['expat'] == expat.EXPAT_VERSION
    claim, = claims(r)
    assert claim.proposal.context.configuration == d.extraction_configuration


def test_review_parser_environment_change_requires_new_frozen_definition(tmp_path, monkeypatch):
    from lxml import etree
    d = define(tmp_path)
    monkeypatch.setattr(etree,'LIBXML_VERSION',(0,0,0))
    with pytest.raises(PreflightRefusal):
        execute(d)


def test_review_signature_date_basis_is_explicit(tmp_path):
    r = execute(define(tmp_path,REAL.read_bytes()))
    claim, = claims(r)
    assert claim.proposal.assertion == ('In a signature dated February 7, 2025, Giancarlo Devasini '
        'was reported as President of Tether Holdings, S.A. de C.V.')
    assert json.loads(claim.proposal.value)['date_basis'] == 'signature date; not SEC filing/publication date'


@pytest.mark.parametrize('restrictions', [(), (None,), ('not a restriction',)])
def test_review_retention_fails_closed_when_restrictions_unavailable(tmp_path, restrictions):
    d = define(tmp_path); r = execute(d); ctx, policy = sec.storage_access(d,'retain')
    directory = tmp_path/'store'
    with pytest.raises(storage.StorageFailure):
        sec.persist_original(r,directory,'retain',context=ctx,policy=replace(policy,restrictions=restrictions))
    assert not directory.exists()


def test_review_business_context_is_parameterized_not_an_original_text_rule(tmp_path):
    body = document()
    body = body.replace(b'<principalJob>', b'<principalJob>The principal business of Example &amp; Partners Ltd. '
                        b'is to publish local maps. Example &amp; Partners Ltd. is also involved in surveying. ')
    r = execute(define(tmp_path,body))
    claim, = claims(r)
    assert 'was reported as Chair of Example &amp;' not in claim.proposal.assertion
    assert 'was reported as Chair of Example & Partners Ltd.' in claim.proposal.assertion


@pytest.mark.parametrize('field', ['quotation','version','location'])
def test_review_other_evidence_bindings_are_refused_before_admission(tmp_path, monkeypatch, field):
    original = analysis.propose
    def forge(*a, **kw):
        p = original(*a, **kw); evidence = p.evidence; loc = evidence.location
        if field == 'quotation':
            evidence = replace(evidence, quotation=b'fabricated quotation')
        elif field == 'version':
            evidence = replace(evidence, location=replace(loc, version=replace(loc.version, sha256='0'*64)))
        else:
            evidence = replace(evidence, location=replace(loc, start=loc.start+1))
        return replace(p, evidence=evidence)
    monkeypatch.setattr(analysis,'propose',forge)
    def no_admission(*a, **kw):
        pytest.fail('forged Evidence binding reached Core admission')
    monkeypatch.setattr(admission,'evaluate_admission',no_admission)
    r = execute(define(tmp_path))
    assert not claims(r) and not r.fulfilled

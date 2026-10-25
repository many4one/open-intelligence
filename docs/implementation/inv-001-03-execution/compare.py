"""Post-execution comparison against independent frozen v0.3; never imported by production."""
from hashlib import sha256
import json
from pathlib import Path
import sys

root = Path.cwd()
base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
freeze = json.loads((base/'freeze.json').read_bytes())
for group in ('production_sha256', 'reference_sha256'):
    for name, expected in freeze[group].items():
        assert sha256((root/name).read_bytes()).hexdigest() == expected, name
assert sha256((root/freeze['guard_path']).read_bytes()).hexdigest() == freeze['guard_sha256']
reference = json.loads((root/'docs/investigations/INV-001-evidence-manifest-v0.3.json').read_bytes())
body = (root/'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body').read_bytes()
assert sha256(body).hexdigest() == freeze['source']['sha256']
assert len(body) == freeze['source']['byte_length'] == 14450
assert sha256((root/'docs/investigations/INV-001-inputs/verified-acquisition/manifest.json').read_bytes()).hexdigest() == freeze['acquisition_manifest_sha256']
measurements = json.loads((base/'measurements.json').read_bytes())
expected_negatives = {
    'modified-old-pin': ('acquire', 'expected/actual content version mismatch'),
    'negated-rebound': ('extract', 'unsupported_reported_purchase'),
    'quantity-rebound': ('extract', 'inconsistent_or_unsupported_purchase_context'),
    'contradiction-rebound': ('extract', 'inconsistent_or_unsupported_purchase_context'),
    'ambiguous-rebound': ('extract', 'unsupported_purchase_context'),
    'external-dtd': ('extract', 'dtd_or_entity_forbidden'),
    'malformed-xml': ('extract', 'malformed_xml'),
    'missing-original': ('acquire', 'original not found'),
}

def artifact(result, work):
    return next((a['content'] for a in result['artifacts'] if a['identity'] == result['definition']['identity']+'/'+work), None)


def decisions(result):
    item = artifact(result, 'admit')
    return item if isinstance(item, list) else [item] if item else []

results = {}; comparisons = []
for measure in measurements:
    sid = measure['id']; raw = (base/(sid+'.stdout')).read_bytes()
    assert sha256(raw).hexdigest() == measure['stdout_sha256'] and len(raw) == measure['stdout_bytes']
    assert not measure['observer_timeout'] and measure['audit']['network_events'] == []
    assert measure['audit']['pid'] == measure['pid']
    if sid in ('recovery', 'denied-storage', 'denied-expansion'):
        assert measure['audit']['doc_opens'] == []
    if sid in ('denied-storage', 'denied-expansion'):
        assert measure['exit_code'] == 2 and raw == b'' and measure['stderr'] == 'Storage refused: denied\n'
        comparisons.append({'case':sid, 'passed':True, 'claims':0, 'reason':'Storage refused: denied'})
        continue
    assert measure['stderr'] == ''
    result = json.loads(raw); results[sid] = result
    admitted = [d['claim'] for d in decisions(result) if d['claim']]
    if sid in expected_negatives:
        work, reason = expected_negatives[sid]
        step = next(s for s in result['steps'] if s['work'] == work)
        assert measure['exit_code'] == 1 and not result['fulfilled'] and admitted == []
        assert step['status'] == 'FAILED' and reason in step['reason']
        comparisons.append({'case':sid, 'passed':True, 'claims':0, 'reason':step['reason'], 'run':result['definition']['identity']})
        continue
    count = 1 if sid == 'first-only' else 2 if sid == 'first-two' else 3
    assert measure['exit_code'] == 0 and result['fulfilled'] and result['outcome'] == 'SUCCESS'
    assert len(admitted) == len(decisions(result)) == count
    source_version = {'source':{'identity':freeze['source']['identity']}, 'sha256':freeze['source']['sha256'], 'byte_length':14450}
    items = []
    for claim, ref in zip(admitted, reference['sec']['findings'][:count], strict=True):
        proposal = claim['proposal']; payload = json.loads(proposal['value']); evidence = proposal['evidence']; primary = ref['primary']
        ids = reference['sec']['document_scoped_identities']
        if ref['reference_id'] == 'F3':
            assert payload['buyer'] == ids[ref['subject']]['name'] and payload['issuer'] == ids[ref['object']]['name']
            assert payload['buyer_cik'] == ids[ref['subject']]['cik'] and payload['issuer_cik'] == ids[ref['object']]['cik']
            assert payload['share_count'] == ref['share_count'] and payload['unit'] == 'shares'
            for key in ('share_class', 'par_value_usd_per_share', 'agreement_date', 'agreement_party', 'successor_qualification'):
                assert payload[key] == ref[key], key
            assert payload['purchase_date'] == ref['event_or_as_of_date']
            assert proposal['predicate'] == 'reported-securities-purchase'
            assert proposal['production']['mode'] == 'deterministic-sec13d-reported-purchase'
            assert not any(k in payload for k in ('ownership_percentage','purchase_price','control','beneficial_owner'))
            assert [evidence['location'][k] for k in ('start','end')] == [6938,7391]
            quotation = bytes.fromhex(evidence['quotation']['original_bytes_hex'])
            assert quotation == body[6938:7391]
            assert body[primary['start']:primary['end']] == primary['quote'].encode()
            assert primary['quote'].encode() in quotation
            assert sha256(primary['quote'].encode()).hexdigest() == primary['quote_sha256']
            for context, key in zip(ref['context'], ('security','issuer'), strict=True):
                start, end = payload['context_bytes'][key]
                assert start <= context['start'] < context['end'] <= end
                assert body[context['start']:context['end']] == context['quote'].encode()
                assert sha256(context['quote'].encode()).hexdigest() == context['quote_sha256']
            assert 'agreements' in payload['context_bytes'] and 'exhibits' in payload['context_bytes']
            start, end = payload['context_bytes']['agreements']
        else:
            assert payload['signer'] == ids[ref['subject']]['name'] and payload['reporting_entity'] == ids[ref['object']]['name']
            assert ref['relationship_type'] == 'reported '+payload['reported_role']+' of'
            assert payload['as_of'] == ref['event_or_as_of_date']
            assert payload['date_basis'] == 'signature date; not SEC filing/publication date'
            assert evidence['role'] == 'supports' and evidence['location']['version'] == source_version
            assert [evidence['location'][k] for k in ('start','end')] == [primary['start'],primary['end']]
            quotation = bytes.fromhex(evidence['quotation']['original_bytes_hex'])
            assert quotation == primary['quote'].encode() == body[primary['start']:primary['end']]
            assert sha256(quotation).hexdigest() == primary['quote_sha256']
            focal = ref['focal_role']
            assert body[focal['start']:focal['end']] == focal['quote'].encode()
            assert focal['quote'] == 'Name: '+payload['signer']+', Title: '+payload['reported_role']
            context = ref['context'][0]; key = 'occupation_bytes' if ref['reference_id'] == 'F1' else 'reporting_persons_bytes'
            start, end = payload[key]
            assert start <= context['start'] < context['end'] <= end
            assert body[context['start']:context['end']] == context['quote'].encode()
        assert evidence['role'] == 'supports' and evidence['location']['version'] == source_version
        assert not claim['admission']['reasons'] and claim['admission']['context']['component']['identity'] == 'core-admission'
        assert claim['semantic_assessment'] == claim['human_review'] == 'not-performed'
        assert proposal['context']['configuration'] == result['definition']['extraction_configuration']
        assert proposal['processing_operation_id'] == artifact(result,'acquire')['context']['operation_id']
        assert claim['proposal_fingerprint']
        items.append({'reference_id':ref['reference_id'], 'assertion':proposal['assertion'], 'primary_bytes':[evidence['location']['start'],evidence['location']['end']],
            'quote':quotation.decode(), 'quote_sha256':sha256(quotation).hexdigest(), 'context_bytes':[start,end],
            'extraction_attempt':proposal['context']['operation_id'], 'admission_attempt':claim['admission']['context']['operation_id']})
    usage = result['usage']
    assert usage['input_bytes'] == 14450 and usage['input_sources'] == 1
    assert usage['adapter_invocations'] == usage['extraction_requests'] == 1
    assert usage['network_calls'] == usage['api_calls'] == usage['model_calls'] == usage['paid_calls'] == 0
    comparisons.append({'case':sid, 'passed':True, 'claims':count, 'run':result['definition']['identity'], 'items':items})
assert results['recovery']['definition']['prior_run'] == results['original']['definition']['identity']
assert results['recovery']['definition']['identity'] != results['original']['definition']['identity']
assert [d['claim']['proposal']['value'] for d in decisions(results['recovery'])] == [d['claim']['proposal']['value'] for d in decisions(results['original'])]
print(json.dumps({'record_kind':'external comparison after execution', 'reference':'frozen v0.3, F1/F2/F3',
    'checks_passed':len(comparisons), 'in_scope_reference_findings':3, 'matched':3, 'missed':0, 'unsupported_original_claims':0,
    'business_facts_independently_corroborated':0, 'independent_human_review':'not performed', 'cases':comparisons}, indent=2))

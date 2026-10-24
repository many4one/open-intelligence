"""External post-execution F1 assessment; never imported by the application.

Run from repository root, after run.py has finished. Optional argument selects a
fresh execution directory; the default assesses these committed CLI outputs.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
load = lambda name: json.loads((base / name).read_bytes())
freeze = load('freeze.json')
for item in [freeze['source'], *freeze['references_for_external_comparison_only'], *freeze['modules']]:
    body = Path(item['path']).read_bytes()
    assert sha256(body).hexdigest() == item['sha256'], item['path']
    if 'byte_length' in item:
        assert len(body) == item['byte_length']
assert sha256((base / 'cli_guard.py').read_bytes()).hexdigest() == freeze['guard_sha256']
measurements = load('measurements.json')
assert all(x['finished_at_utc'] > freeze['commands_frozen_at_utc'] for x in measurements)
assert all(not x['audit']['network_events'] and not x['stderr'] for x in measurements)
reference = json.loads(Path(freeze['references_for_external_comparison_only'][1]['path']).read_bytes())
f1, = [f for f in reference['sec']['findings'] if f['reference_id'] == 'F1']
identities = reference['sec']['document_scoped_identities']
original = Path(freeze['source']['path']).read_bytes()

def claims(run):
    return [a['content']['claim'] for a in run['artifacts']
            if a['identity'].endswith('/admit') and a['content'].get('claim')]

rows = []
for measurement in measurements:
    name = measurement['id']
    raw = (base / (name + '.json')).read_bytes()
    assert len(raw) == measurement['stdout_bytes']
    run = json.loads(raw)
    admitted = claims(run)
    row = {'id': name, 'run': run['definition']['identity'], 'exit_code': measurement['exit_code'],
           'core_claims': len(admitted), 'output_sha256': sha256(raw).hexdigest(),
           'failed_steps': [{'work': s['work'], 'reason': s['reason']} for s in run['steps'] if s['status'] == 'FAILED']}
    assert not run['violations']
    assert all(run['usage'][k] == 0 for k in ('network_calls', 'model_calls', 'api_calls', 'paid_calls'))
    if name in ('real-original', 'fresh-process-recovery'):
        claim, = admitted
        proposal = claim['proposal']; value = json.loads(proposal['value'])
        evidence = proposal['evidence']; location = evidence['location']
        assert measurement['exit_code'] == 0 and run['fulfilled'] and run['outcome'] == 'SUCCESS'
        assert all(s['status'] == 'SUCCESS' for s in run['steps'])
        assert value['signer'] == identities[f1['subject']]['name']
        assert value['reporting_entity'] == identities[f1['object']]['name']
        assert 'reported ' + value['reported_role'] + ' of' == f1['relationship_type']
        assert value['as_of'] == f1['event_or_as_of_date']
        assert proposal['assertion'] == (f"{value['signer']} was reported as {value['reported_role']} of "
                                         f"{value['reporting_entity']} on {value['as_of']}.")
        assert proposal['predicate'] == 'reported-role-as-of'
        assert location['version']['sha256'] == freeze['source']['sha256']
        assert location['version']['byte_length'] == len(original)
        assert location['version']['source']['identity'] == freeze['source']['identity']
        assert [location['start'], location['end']] == [f1['primary']['start'], f1['primary']['end']]
        quote = bytes.fromhex(evidence['quotation']['original_bytes_hex'])
        assert quote == original[location['start']:location['end']] == f1['primary']['quote'].encode()
        assert sha256(quote).hexdigest() == f1['primary']['quote_sha256']
        assert proposal['context']['component']['identity'] == 'sec13d-signature-role-producer'
        assert claim['admission']['context']['component']['identity'] == 'core-admission'
        assert claim['admission']['checks'] == ['proposal structure/attribution', 'reference integrity/current use', 'proposal/admission authority']
        assert not claim['admission']['reasons']
        assert claim['semantic_assessment'] == claim['human_review'] == 'not-performed'
        assert run['usage']['input_bytes'] == len(original) and run['usage']['extraction_requests'] == 1
        captured, = [a['content']['captured'] for a in run['artifacts'] if a['identity'].endswith('/acquire')]
        assert bytes.fromhex(captured['original']['original_bytes_hex']) == original
        row.update({'reference': 'v0.3/F1', 'comparison': 'MATCH', 'assertion': proposal['assertion'],
                    'evidence_bytes': [location['start'], location['end']], 'quote_sha256': sha256(quote).hexdigest()})
    else:
        assert measurement['exit_code'] == 1 and not run['fulfilled'] and not admitted
        expected = {'modified-old-version': 'expected/actual content version mismatch',
                    'contradiction-rebound': 'inconsistent_or_unsupported_occupation',
                    'forbidden-xml': 'dtd_or_entity_forbidden', 'missing-original': 'original not found'}
        assert [s['reason'] for s in row['failed_steps']] == [expected[name]]
    rows.append(row)
first = load('real-original.json'); recovered = load('fresh-process-recovery.json')
assert first['definition']['identity'] != recovered['definition']['identity']
assert recovered['definition']['prior_run'] == first['definition']['identity']
assert claims(first)[0]['proposal']['value'] == claims(recovered)[0]['proposal']['value']
assert measurements[0]['audit']['doc_opens'] == [freeze['source']['path']]
assert all(not m['audit']['doc_opens'] for m in measurements[1:])
print(json.dumps({'assessed_at_utc': datetime.now(timezone.utc).isoformat(),
    'assessment': 'external after all executions; author Codex; no independent human review',
    'application_commit': freeze['application_commit'], 'results': rows,
    'scope': 'one F1 target; F2/F3 unimplemented and not scored; no population precision/recall',
    'qualification': 'original integrity and Core admission do not establish factual truth/current role'}, indent=2))

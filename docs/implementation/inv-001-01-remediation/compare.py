"""Post-execution reference/counterexample assessment, never application input.

Run at repository root after run.py finishes. The argument is its output folder,
or this folder to assess committed records. No independent human review implied.
"""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys

base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
load=lambda name:json.loads((base/name).read_bytes())
freeze=load('freeze.json'); measurements=load('measurements.json')
for item in [freeze['source'],*freeze['modules'],*freeze['reference_for_external_comparison_only'],*freeze['observer_files']]:
    data=Path(item['path']).read_bytes()
    assert sha256(data).hexdigest()==item['sha256'],item['path']
    assert len(data)==item['byte_length']
reference=json.loads(Path(freeze['reference_for_external_comparison_only'][1]['path']).read_bytes())
f1,=[f for f in reference['sec']['findings'] if f['reference_id']=='F1']
identities=reference['sec']['document_scoped_identities']; original=Path(freeze['source']['path']).read_bytes()
assert [r['id'] for r in measurements]==[s['id'] for s in freeze['cases']]

def claims(run):
    return [a['content']['claim'] for a in run['artifacts']
            if a['identity'].endswith('/admit') and a['content'].get('claim')]

rows=[]; positive={}
for spec,m in zip(freeze['cases'],measurements,strict=True):
    name=spec['id']; raw=(base/(name+'.stdout')).read_bytes()
    assert len(raw)==m['stdout_bytes'] and sha256(raw).hexdigest()==m['stdout_sha256']
    assert m['exit_code']==spec['expected_exit']
    assert freeze['frozen_at_utc'] < m['started_at_utc'] <= m['finished_at_utc']
    assert not m['audit']['network_events']
    assert (not m['stderr'] if name!='denied-storage-read' else 'Storage refused: denied' in m['stderr'])
    row={'id':name,'mutation_or_injection':spec['mutation_or_injection'],
         'expected_exit':spec['expected_exit'],'actual_exit':m['exit_code'],
         'expected_claims':spec['expected_claims'],'actual_claims':0,'result':'PASS'}
    if name=='denied-storage-read':
        assert not raw and not m['audit']['doc_opens']
        row['actual_failure']='Storage refused: denied'
    elif name in ('retention-policy','stored-restriction'):
        record=json.loads(raw)
        assert record['setup_claims_before_restriction']==1
        assert record['stored_metadata']['restrictions']['allowed_operations']==['persist','read']
        assert record['recovery_admitted_claims']==0 and record['recovery_result'] is None
        assert record['recovery_refusal']['reasons']
        assert record['recovery_definition']['sources'][0]['restrictions']['allowed_operations']==['persist','read']
        policies=record['recovery_policy_history'];assert policies
        grant_ops={g['operation'] for g in policies[0]['policy']['authorization']['grants']}
        assert {'process','propose','admit','consume'} <= grant_ops
        assert policies[0]['policy']['restrictions'][0]['allowed_operations']==['persist','read']
        row.update({'setup_claims_before_restriction':1,'actual_failure':record['recovery_refusal']['reasons'],
                    'stored_and_recovered_restrictions':['persist','read']})
    else:
        run=json.loads(raw); admitted=claims(run); row['actual_claims']=len(admitted)
        assert len(admitted)==spec['expected_claims']
        assert all(run['usage'][k]==0 for k in ('api_calls','model_calls','network_calls','paid_calls'))
        if spec['expected_claims']==1:
            positive[name]=run;claim,=admitted;p=claim['proposal'];v=json.loads(p['value']);e=p['evidence'];loc=e['location']
            assert run['fulfilled'] and run['outcome']=='SUCCESS' and all(s['status']=='SUCCESS' for s in run['steps'])
            assert v['signer']==identities[f1['subject']]['name'] and v['reporting_entity']==identities[f1['object']]['name']
            assert 'reported '+v['reported_role']+' of'==f1['relationship_type'] and v['as_of']==f1['event_or_as_of_date']
            assert v['date_basis']=='signature date; not SEC filing/publication date'
            assert p['assertion']==('In a signature dated February 7, 2025, Giancarlo Devasini '
                                    'was reported as President of Tether Holdings, S.A. de C.V.')
            assert e['role']=='supports' and [loc['start'],loc['end']]==[f1['primary']['start'],f1['primary']['end']]
            quote=bytes.fromhex(e['quotation']['original_bytes_hex'])
            assert quote==original[loc['start']:loc['end']]==f1['primary']['quote'].encode()
            assert loc['version']['sha256']==freeze['source']['sha256'] and loc['version']['byte_length']==len(original)
            assert loc['version']['source']['identity']==freeze['source']['identity']
            assert claim['admission']['context']['component']['identity']=='core-admission' and not claim['admission']['reasons']
            assert claim['semantic_assessment']==claim['human_review']=='not-performed'
            assert p['context']['configuration']==freeze['actual_extraction_configuration']==run['definition']['extraction_configuration']
            captured,=[a['content']['captured'] for a in run['artifacts'] if a['identity'].endswith('/acquire')]
            assert bytes.fromhex(captured['original']['original_bytes_hex'])==original
            row.update({'reference':'v0.3/F1 semantic and original-byte MATCH; new signature-date wording',
                        'assertion':p['assertion'],'evidence_bytes':[loc['start'],loc['end']]})
        else:
            assert not run['fulfilled']
            row['actual_failure']=[{'work':s['work'],'reason':s['reason']} for s in run['steps'] if s['status'] in ('FAILED','BLOCKED')]
            assert row['actual_failure']
            if name.startswith('evidence-'):
                assert next(s for s in run['steps'] if s['work']=='extract')['reason']=='invalid_sec_proposal_contract'
                assert not next(s for s in run['steps'] if s['work']=='admit')['attempts']
    assert row['actual_claims']==row['expected_claims']
    rows.append(row)
assert positive['recovery']['definition']['prior_run']==positive['original']['definition']['identity']
assert positive['recovery']['definition']['identity']!=positive['original']['definition']['identity']
assert claims(positive['original'])[0]['proposal']['value']==claims(positive['recovery'])[0]['proposal']['value']
assert not next(m for m in measurements if m['id']=='recovery')['audit']['doc_opens']
print(json.dumps({'record_kind':'external post-execution comparison by Codex; no independent human validation',
    'assessed_at_utc':datetime.now(timezone.utc).isoformat(),'application_commit':freeze['application_commit'],
    'results':rows,'limitations':'one F1; bounded grammar; no full SEC semantic verification, business truth, current role or IDD-effectiveness conclusion'},indent=2))

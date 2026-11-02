"""Offline integrity/shape audit of committed evidence; never search or PDF processing."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
def load(p):return json.loads(p.read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    results=HERE/'results'
    for manifest in (HERE/'SHA256SUMS',results/'SHA256SUMS'):
        for line in manifest.read_text().splitlines():
            expected,name=line.split('  ',1);p=(manifest.parent/name).resolve()
            assert p.is_relative_to(ROOT) and digest(p)==expected,name
    assert digest(ROOT/'eval/gold/v1/MANIFEST.sha256')=='57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
    for name in ('loss-matrix.json','poppler-gold-matrix.json'):
        m=load(results/name);assert len(m['spans'])==len({r['span_id'] for r in m['spans']})==96
        assert sum(len(r['questions']) for r in m['spans'])==101
    a=load(results/'baseline.json');replay=load(results/'baseline-replay.json');b=load(results/'experiment.json')
    assert a['rankings']==replay['rankings'] and replay['baseline_top50_exact']
    assert len(a['configuration']['record_ids'])==4451 and len(b['configuration']['record_ids'])==4573
    assert b['logical_document_set_exact'] and b['unchanged_documents']==193 and not b['old_new_duplicates']
    c=load(results/'comparison.json');assert c['status']=='COMPLETE' and c['baseline_exact']
    assert c['representation']['A_single_complete']==91 and c['representation']['B_single_complete']==96
    assert not c['decision']['convincing_registered_improvement']
    assert c['metrics']['B']['de-4']['complete_set']['20']['required_facts_met']==[2,3]
    release=load(results/'release.json')
    for asset in release['asset_metadata']:
        if asset['name'] in release['files_sha256']:assert asset['digest']=='sha256:'+release['files_sha256'][asset['name']]
    print('PASS: all committed code/workflow/result hashes, unchanged Gold, 96/101 matrices, exact Top50 baseline, 201-doc proof, durable asset digest')

if __name__=='__main__':main()

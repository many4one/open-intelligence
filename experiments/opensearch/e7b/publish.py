"""Persist only bounded public experimental evidence to the dedicated branch."""
import base64
import json
import os
from pathlib import Path
import subprocess
from urllib.request import Request,urlopen
from common import load,write,sha,integrity_manifest

ROOT=Path('work/e7b');OUT=ROOT/'output'

def api(method,path,body=None):
    req=Request('https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+path,method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'})
    with urlopen(req,timeout=60) as r:return json.load(r)

def main():
    phase=os.environ['E7B_PHASE'];branch='experiment/e7b-retrieval-provenance';assert os.environ['E7B_BRANCH']==branch
    names=['baseline.json','loss-matrix.json','phase-a-metrics.json','phase-a-gate.json','identity-checks.json',
           'reference-sha256.json','client-resources.json','resources.json','run-context.json','RESULTS.md']
    assert load(OUT/'loss-matrix.json')['unique_span_ids']==96
    assert load(OUT/'identity-checks.json')['status']=='PASS'
    for name in names:assert (OUT/name).is_file() and (OUT/name).stat().st_size<5_000_000,name
    (OUT/'SHA256SUMS').write_text(''.join(sha((OUT/name).read_bytes())+'  '+name+'\n' for name in names));names+=['SHA256SUMS']
    saved=Path('experiments/opensearch/e7b/results')
    combined={p.name:p for p in saved.iterdir() if p.is_file()} if saved.exists() else {}
    combined.update({name:OUT/name for name in names})
    implementation=integrity_manifest(combined).encode()
    subprocess.run(['python3','scripts/gold_eval_ci.py','scan',*[str(OUT/name) for name in names],'--secret-env','GH_TOKEN'],check=True)
    head=api('GET','/git/ref/heads/'+branch)['object']['sha'];assert head==os.environ['E7B_HEAD_SHA'],'Branch changed; preserve evidence without overwrite'
    tree=api('GET','/git/commits/'+head)['tree']['sha'];entries=[]
    for name in names:
        raw=(OUT/name).read_bytes();blob=api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(raw).decode()})['sha']
        entries.append({'path':'experiments/opensearch/e7b/results/'+name,'mode':'100644','type':'blob','sha':blob})
    blob=api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(implementation).decode()})['sha']
    entries.append({'path':'experiments/opensearch/e7b/SHA256SUMS','mode':'100644','type':'blob','sha':blob})
    tree=api('POST','/git/trees',{'base_tree':tree,'tree':entries})['sha']
    commit=api('POST','/git/commits',{'message':'E7b phase '+phase+': preserve full loss diagnosis, exact rankings and identity gate','parents':[head],'tree':tree})['sha']
    api('PATCH','/git/refs/heads/'+branch,{'sha':commit,'force':False})
    print('Durable E7b result commit:',commit)

if __name__=='__main__':main()

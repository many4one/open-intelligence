"""Actions-only durable public evidence publication authorized by Issue #80."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from urllib.request import Request,urlopen
from common import write,sha

ROOT=Path('work/e7a');OUT=ROOT/'output';COMPACT=OUT/'compact'
NAMES=['metrics.json','documents.json','gold-spans.json','docling-audit.json','input-manifest.json',
       'setup.json','model-manifest.json','smoke-gates.json','execution.json','release.json','RESULTS.md','SHA256SUMS']

def api(method,path,body=None):
    req=Request('https://api.github.com/repos/'+os.environ['GITHUB_REPOSITORY']+path,
                data=None if body is None else json.dumps(body).encode(),method=method,
                headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'})
    with urlopen(req,timeout=60) as r:return json.load(r)

def main():
    assert os.environ['E7A_BRANCH']=='experiment/e7a-pdf-extraction'
    manifest=json.load(open(ROOT/'input/input-manifest.json'))
    metrics=json.load(open(COMPACT/'metrics.json'))
    if (ROOT/'recovery.json').is_file():
        shutil.copy2(ROOT/'recovery.json',COMPACT/'recovery.json')
        NAMES.extend(['recovery.json','B-compatibility.json'])
    assert len(manifest['documents'])==8 and metrics['gold_unique_spans']==96
    assert all(r.get('scope')=='public' and r.get('md5_matches_dip') is True for r in manifest['documents'] if r['status']=='ready')
    shutil.copy2(ROOT/'input/input-manifest.json',COMPACT/'input-manifest.json')
    shutil.copy2(ROOT/'setup.json',COMPACT/'setup.json')
    shutil.copy2(OUT/'setup/model-manifest.json',COMPACT/'model-manifest.json')
    for name in ('smoke-gates.json','execution.json'):shutil.copy2(OUT/name,COMPACT/name)
    archive=ROOT/'full-outputs.tar.gz';pdfarchive=ROOT/'pdf-originals.tar.gz'
    with tarfile.open(archive,'w:gz') as tar:
        for name in ('full','smoke','logs','setup','execution.json','smoke-gates.json'):
            if (OUT/name).exists():tar.add(OUT/name,arcname=name)
    with tarfile.open(pdfarchive,'w:gz') as tar:
        for doc in manifest['documents']:
            if doc['status']=='ready':tar.add(ROOT/'input'/doc['file'],arcname=doc['file'])
    for path in (archive,pdfarchive):assert path.stat().st_size<256*1024*1024
    tag='e7a-pdf-extraction-'+os.environ['GITHUB_RUN_ID']
    release={'tag':tag,'url':'https://github.com/'+os.environ['GITHUB_REPOSITORY']+'/releases/tag/'+tag,
             'source_commit':os.environ['E7A_HEAD_SHA'],'method_commit':'556217de0a580df765438af7391e5f1652425dd6',
             'run_url':metrics['run_url'],'files_sha256':{p.name:sha(p.read_bytes()) for p in (archive,pdfarchive)},
             'originals':manifest,'scope':'public official DIP sources, within repository audience',
             'attribution':'Deutscher Bundestag/Bundesrat – DIP, BT-Drucksache '+', '.join(d['doc_id'] for d in manifest['documents']),
             'notice':'Extracts are machine-produced derivatives, not official PDF wording. Official PDFs are byte-identical. No model files or credentials.'}
    write(COMPACT/'release.json',release);write(ROOT/'release-manifest.json',release)
    checks=ROOT/'RELEASE-SHA256SUMS'
    checks.write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in (archive,pdfarchive,ROOT/'release-manifest.json')))
    notes=ROOT/'release-notes.md';notes.write_text('# E7a extraction evidence\n\n'+release['attribution']+'\n\n'+release['notice']+'\n\nRun: '+metrics['run_url']+'\n\nNo retrieval, no E7b, no production integration.\n')
    subprocess.run(['python3','scripts/gold_eval_ci.py','scan',str(OUT),str(ROOT/'release-manifest.json'),str(notes),
                    '--secret-env','GH_TOKEN','--secret-env','DIP_API_KEY'],check=True)
    # Never replace an existing asset or release.
    exists=subprocess.run(['gh','release','view',tag,'--repo',os.environ['GITHUB_REPOSITORY']],capture_output=True)
    if exists.returncode==0:raise ValueError('Release already exists; no overwrite')
    subprocess.run(['gh','release','create',tag,'--repo',os.environ['GITHUB_REPOSITORY'],'--prerelease',
        '--target',os.environ['E7A_HEAD_SHA'],'--title','E7a PDF extraction evidence '+os.environ['GITHUB_RUN_ID'],
        '--notes-file',str(notes),'--',str(archive),str(pdfarchive),str(ROOT/'release-manifest.json'),str(checks)],check=True)
    actual=api('GET','/releases/tags/'+tag)
    expected={archive.name:archive.stat().st_size,pdfarchive.name:pdfarchive.stat().st_size,
              'release-manifest.json':(ROOT/'release-manifest.json').stat().st_size,checks.name:checks.stat().st_size}
    assert {a['name']:a['size'] for a in actual['assets']}==expected
    release['github_release_id']=actual['id'];release['asset_metadata']=[{k:a.get(k) for k in ('id','name','size','digest','browser_download_url')} for a in actual['assets']]
    write(COMPACT/'release.json',release)
    (COMPACT/'SHA256SUMS').write_text(''.join(sha((COMPACT/n).read_bytes())+'  '+n+'\n' for n in NAMES if n!='SHA256SUMS'))
    # Atomic bounded Git commit, exact branch lease, experimental result paths only.
    ref=api('GET','/git/ref/heads/'+os.environ['E7A_BRANCH'])['object']['sha']
    assert ref==os.environ['E7A_HEAD_SHA'],'Branch changed while run was active; do not overwrite'
    tree=api('GET','/git/commits/'+ref)['tree']['sha'];entries=[]
    for name in NAMES:
        raw=(COMPACT/name).read_bytes();assert len(raw)<4_000_000
        blob=api('POST','/git/blobs',{'content':base64.b64encode(raw).decode(),'encoding':'base64'})['sha']
        entries.append({'path':'experiments/opensearch/e7a/results/'+name,'mode':'100644','type':'blob','sha':blob})
    tree=api('POST','/git/trees',{'base_tree':tree,'tree':entries})['sha']
    commit=api('POST','/git/commits',{'message':'E7a: preserve measured PDF extraction coverage, per-span results and durable release digests','tree':tree,'parents':[ref]})['sha']
    api('PATCH','/git/refs/heads/'+os.environ['E7A_BRANCH'],{'sha':commit,'force':False})
    print('Durable E7a result commit:',commit)
    print('Durable public-source evidence:',release['url'])

if __name__=='__main__':main()

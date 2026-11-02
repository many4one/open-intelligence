"""Actions-only atomic public evidence publication; no corpus changes or merges."""
import base64
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
from common import load,write,sha,integrity_manifest
from publish import api

ROOT=Path('work/e7b');OUT=ROOT/'output';INPUT=ROOT/'input';SAVED=Path('experiments/opensearch/e7b/results')

def main():
    branch='experiment/e7b-retrieval-provenance';assert os.environ['E7B_BRANCH']==branch and os.environ['E7B_PHASE']=='B'
    assert load(OUT/'comparison.json')['baseline_exact'] and load(OUT/'comparison.json')['status']=='COMPLETE'
    assert api('GET','/git/ref/heads/'+branch)['object']['sha']==os.environ['E7B_HEAD_SHA'],'Branch changed; no overwrite'
    archive=ROOT/'poppler-representation.tar.gz'
    with tarfile.open(archive,'w:gz') as t:
        for name in ('new-records.jsonl','views.json','originals.json'):t.add(INPUT/name,arcname=name)
        t.add(OUT/'representation.json',arcname='representation.json')
    assert archive.stat().st_size<32*1024*1024
    tag='e7b-retrieval-provenance-'+os.environ['GITHUB_RUN_ID']
    release={'tag':tag,'url':'https://github.com/'+os.environ['GITHUB_REPOSITORY']+'/releases/tag/'+tag,
        'source_commit':load(OUT/'run-context.json')['commit'],'analysis_commit':os.environ['E7B_HEAD_SHA'],'method_commit':os.environ['METHOD_COMMIT'],
        'run_url':load(OUT/'run-context.json')['run_url'],'files_sha256':{archive.name:sha(archive.read_bytes())},
        'original_PDFs':'e7a-pdf-extraction-41468708703; SHA anchors in identity-checks-b.json',
        'notice':'Experimental machine-produced Poppler text derivatives, not official PDF originals. No models or vectors.',
        'attribution':'Deutscher Bundestag/Bundesrat – DIP; BT-Drucksachen '+', '.join(d['doc_id'] for d in load(INPUT/'originals.json')['documents'])}
    write(ROOT/'release-manifest.json',release)
    sums=ROOT/'RELEASE-SHA256SUMS';sums.write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in (archive,ROOT/'release-manifest.json')))
    notes=ROOT/'release-notes.md';notes.write_text('# E7b experimental representation\n\n'+release['attribution']+'\n\n'+release['notice']+'\n\n'+release['run_url']+'\n')
    subprocess.run(['python3','scripts/gold_eval_ci.py','scan',str(OUT),str(INPUT/'new-records.jsonl'),str(INPUT/'views.json'),
                    str(ROOT/'release-manifest.json'),'--secret-env','GH_TOKEN'],check=True)
    exists=subprocess.run(['gh','release','view',tag,'--repo',os.environ['GITHUB_REPOSITORY']],capture_output=True)
    assert exists.returncode!=0,'Never replace an existing release'
    subprocess.run(['gh','release','create',tag,'--repo',os.environ['GITHUB_REPOSITORY'],'--prerelease','--target',os.environ['E7B_HEAD_SHA'],
        '--title','E7b controlled retrieval evidence '+os.environ['GITHUB_RUN_ID'],'--notes-file',str(notes),'--',str(archive),str(ROOT/'release-manifest.json'),str(sums)],check=True)
    actual=api('GET','/releases/tags/'+tag)
    release['asset_metadata']=[{k:a.get(k) for k in ('id','name','size','digest','browser_download_url')} for a in actual['assets']]
    asset=next(a for a in actual['assets'] if a['name']==archive.name)
    assert asset['size']==archive.stat().st_size and asset['digest']=='sha256:'+release['files_sha256'][archive.name]
    write(OUT/'release.json',release)
    for old,new in [('baseline.json','baseline-replay.json'),('identity-checks.json','identity-checks-b.json'),
        ('reference-sha256.json','reference-sha256-b.json'),('client-resources.json','client-resources-b.json'),('run-context.json','run-context-b.json')]:
        shutil.copy2(OUT/old,OUT/new)
    shutil.copy2(SAVED/('phase-a-RESULTS.md' if (SAVED/'phase-a-RESULTS.md').is_file() else 'RESULTS.md'),OUT/'phase-a-RESULTS.md')
    names=['comparison.json','experiment.json','baseline-replay.json','poppler-gold-matrix.json','representation.json',
           'identity-checks-b.json','reference-sha256-b.json','client-resources-b.json','node-resources.json',
           'resources-b.json','run-context-b.json','release.json','phase-a-RESULTS.md','RESULTS.md']
    for optional in ('recovery.json','rebuild-resources.json'):
        if (OUT/optional).is_file():names.append(optional)
    combined={p.name:p for p in SAVED.iterdir() if p.is_file() and p.name!='SHA256SUMS'}
    combined.update({name:OUT/name for name in names})
    (OUT/'SHA256SUMS').write_text(''.join(sha(p.read_bytes())+'  '+name+'\n' for name,p in sorted(combined.items())))
    names.append('SHA256SUMS')
    combined['SHA256SUMS']=OUT/'SHA256SUMS'
    implementation=integrity_manifest(combined).encode()
    head=api('GET','/git/ref/heads/'+branch)['object']['sha'];assert head==os.environ['E7B_HEAD_SHA']
    tree=api('GET','/git/commits/'+head)['tree']['sha'];entries=[]
    for name in names:
        raw=(OUT/name).read_bytes();assert len(raw)<5_000_000,name
        blob=api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(raw).decode()})['sha']
        entries.append({'path':'experiments/opensearch/e7b/results/'+name,'mode':'100644','type':'blob','sha':blob})
    blob=api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(implementation).decode()})['sha']
    entries.append({'path':'experiments/opensearch/e7b/SHA256SUMS','mode':'100644','type':'blob','sha':blob})
    tree=api('POST','/git/trees',{'base_tree':tree,'tree':entries})['sha']
    commit=api('POST','/git/commits',{'message':'E7b: preserve single controlled Poppler comparison, full rankings and durable source mappings','parents':[head],'tree':tree})['sha']
    api('PATCH','/git/refs/heads/'+branch,{'sha':commit,'force':False})
    print('Durable E7b comparison:',commit,release['url'])

if __name__=='__main__':main()

"""Persist evidence in a digest-bound release and an atomic result commit."""
import base64
import json
import os
from pathlib import Path
import subprocess
import tarfile
from common import ROOT, INPUT, OUT, sha, load, write

def api(method,path,data=None):
    args = ['gh','api','--method',method,'repos/'+os.environ['GITHUB_REPOSITORY']+path]
    if data is not None:
        args += ['--input','-']
    result = subprocess.run(args,input=json.dumps(data) if data is not None else None,text=True,capture_output=True,check=True)
    return json.loads(result.stdout)

def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert load(OUT/'comparison.json')['status'] == 'COMPLETE'
    branch = os.environ['E8A_BRANCH']; head = os.environ['E8A_HEAD_SHA']
    assert branch == 'experiment/e8a-document-search'
    assert api('GET','/git/ref/heads/'+branch)['object']['sha'] == head, 'Branch advanced; preserve release without overwriting branch'
    # All artifacts needed to re-evaluate without another retrieval run.
    archive = ROOT/'e8a-evidence.tar.gz'
    with tarfile.open(archive,'w:gz') as t:
        t.add(OUT,arcname='output')
        for name in ('new-records.jsonl','views.json','originals.json','questions.json','index_mapping.json'):
            t.add(INPUT/name,arcname='input/'+name)
        t.add('experiments/opensearch/e8a',arcname='implementation',filter=lambda info:None if '__pycache__' in info.name else info)
    release = {'tag':os.environ['E8A_LOCK_TAG'],'source_commit':head,'method_commit':os.environ['METHOD_COMMIT'],
        'run_url':load(OUT/'run-context.json')['run_url'],'files_sha256':{archive.name:sha(archive.read_bytes())},
        'upstream_assets_sha256':load(OUT/'inputs.json')['archives_sha256'],
        'notice':'Machine-produced Poppler derivatives; official PDF originals unchanged in the anchored E7a release.',
        'attribution':'Deutscher Bundestag/Bundesrat – DIP; BT-Drucksachen '+', '.join(d['doc_id'] for d in load(OUT/'inputs.json')['documents'])}
    write(ROOT/'release-manifest.json',release)
    sums = ROOT/'RELEASE-SHA256SUMS'
    sums.write_text(''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in (archive,ROOT/'release-manifest.json')))
    subprocess.run(['python3','scripts/gold_eval_ci.py','scan',str(OUT),str(ROOT/'release-manifest.json'),'--secret-env','GH_TOKEN'],check=True)
    subprocess.run(['gh','release','upload',release['tag'],'--repo',os.environ['GITHUB_REPOSITORY'],
        str(archive),str(ROOT/'release-manifest.json'),str(sums)],check=True)
    actual = api('GET','/releases/tags/'+release['tag'])
    asset = next(a for a in actual['assets'] if a['name']==archive.name)
    assert asset['digest'] == 'sha256:'+release['files_sha256'][archive.name]
    release['url'] = actual['html_url']
    release['asset_metadata'] = [{k:a.get(k) for k in ('id','name','size','digest','browser_download_url')} for a in actual['assets']]
    write(OUT/'release.json',release)
    with (OUT/'RESULTS.md').open('a') as f:
        f.write('\nDauerhaftes Release: '+release['url']+'\n\nArchiv SHA-256: `'+release['files_sha256'][archive.name]+'`.\n')
    # The large candidate inventory is durable in the release; all actual outputs
    # and requested reports are also reviewable in the draft PR.
    names = ['METHOD.md','comparison.json','loss-matrix.json','RESULTS.md','inputs.json','run-context.json',
        'resources-search.json','resources-summary.json','resources-server.json','release.json','historical-e7b.json','search-complete.json']
    paths = {name:OUT/name for name in names if name!='METHOD.md'}
    paths.update({p.name:p for p in OUT.glob('*-top*.json')})
    sums_text = ''.join(sha(p.read_bytes())+'  '+name+'\n' for name,p in sorted(paths.items()))
    implementation = Path('experiments/opensearch/e8a')
    sums_text += ''.join(sha(p.read_bytes())+'  '+p.name+'\n' for p in sorted(implementation.iterdir()) if p.is_file())
    sums_text += sha(Path('.github/workflows/e8a-run.yml').read_bytes())+'  ../../../.github/workflows/e8a-run.yml\n'
    (OUT/'SHA256SUMS').write_text(sums_text); paths['SHA256SUMS'] = OUT/'SHA256SUMS'
    entries = []
    for name,p in paths.items():
        blob = api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(p.read_bytes()).decode()})['sha']
        entries.append({'path':'experiments/opensearch/e8a/'+name,'mode':'100644','type':'blob','sha':blob})
    assert api('GET','/git/ref/heads/'+branch)['object']['sha'] == head
    tree = api('POST','/git/trees',{'base_tree':api('GET','/git/commits/'+head)['tree']['sha'],'tree':entries})['sha']
    commit = api('POST','/git/commits',{'message':'E8a: preserve single registered A0/A1 comparison and durable evidence','parents':[head],'tree':tree})['sha']
    api('PATCH','/git/refs/heads/'+branch,{'sha':commit,'force':False})
    print('E8a result commit:',commit,'release:',release['url'])

if __name__ == '__main__':
    main()

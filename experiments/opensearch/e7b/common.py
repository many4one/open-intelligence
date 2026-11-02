import hashlib
import json
import os
from pathlib import Path

REF73='fb9e9515631d644e94927ed23387451562f6d75c'
REF6='930111967d0fe8f1e01ca37b0fa7068bb08b2b87'
REF7A='5a3ebc39d9b105bc6282dc5077ac3233b78b0215'
METHOD_COMMIT='9248cb2f17b518cc00a959feef8f4342207b1f6e'
DB_SHA='980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5'
GOLD_SHA='57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
ASSETS={'full-outputs.tar.gz':'09719490bc31a0994b3197163da2d3ffb2013e6ebbb89e4c041917aec0f2dac0',
        'pdf-originals.tar.gz':'53e9ae2a25be097553194b7ca74f0248d3fee3d94129577a168dae13cd4c5c24'}
def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
def load(path):return json.loads(Path(path).read_text())
def reference():return Path(os.environ.get('E7B_REFERENCE','work/e7b/reference'))
def logical_ids(documents):
    ids={}
    for d in documents:
        key='dip:drucksache:'+d['dip_id']
        ids[d['sha256']]=key;ids[d['text_original']['sha256']]=key
    return ids
def document_id(source_sha,ids):return ids.get(source_sha,'sha256:'+source_sha)

def integrity_manifest(results):
    """Hash experiment implementation/workflows and the selected result files."""
    here=Path(__file__).resolve().parent
    files={p.name:p for p in here.iterdir() if p.is_file() and p.suffix in ('.py','.md','.yaml')}
    files.update({'results/'+name:p for name,p in results.items()})
    workflows=here.parents[2]/'.github/workflows'
    files.update({'../../../.github/workflows/'+p.name:p for p in workflows.glob('e7b-*.yml')})
    return ''.join(sha(p.read_bytes())+'  '+name+'\n' for name,p in sorted(files.items()))

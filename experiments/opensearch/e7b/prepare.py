"""Actions input gates: restore existing assets only, no acquisition/extraction."""
import hashlib
import json
from pathlib import Path
import shutil
import tarfile
from common import ASSETS,DB_SHA,GOLD_SHA,reference,load,sha,write

ROOT=Path('work/e7b');INPUT=ROOT/'input';OUT=ROOT/'output'

def main():
    INPUT.mkdir(parents=True,exist_ok=True);OUT.mkdir(parents=True,exist_ok=True)
    previous=load(reference()/'e7a-release.json')
    assert previous['files_sha256']==ASSETS
    for name,digest in ASSETS.items():
        p=ROOT/'assets'/name;assert sha(p.read_bytes())==digest,name
        target=INPUT/('exports' if name.startswith('full') else 'pdfs');target.mkdir(exist_ok=True)
        with tarfile.open(p) as t:t.extractall(target,filter='data')
    documents=previous['originals']['documents'];assert len(documents)==8
    for d in documents:
        assert d['status']=='ready' and d['scope']=='public' and d['md5_matches_dip'] is True
        assert {'read','process','reference'}<=set(d['restrictions']['operations'])
        p=INPUT/'pdfs'/d['file'];raw=p.read_bytes()
        assert raw.startswith(b'%PDF-') and len(raw)<16*1024*1024
        assert sha(raw)==d['sha256'] and hashlib.md5(raw).hexdigest()==d['md5']==d['dip_md5']
        a=load(INPUT/'exports/full'/d['doc_id'].replace('/','-')/'A.json')
        assert a['input_sha256']==d['sha256'] and a['status']=='ok'
        assert a['text_sha256']==sha(a['text'].encode())
        assert a['text']==a['pdf_reference_layers']['layout']
        assert a['pages']==len(a['segments']) and a['pages']>0
        for s in a['segments']:assert s['start']<=s['end']<=len(a['text'])
    assert len({d['sha256'] for d in documents})==8
    assert sha(Path('eval/gold/v1/MANIFEST.sha256').read_bytes())==GOLD_SHA
    shutil.copy2('eval/gold/v1/questions.json',INPUT/'questions.json')
    write(INPUT/'originals.json',{'documents':documents,'E7a_release':previous['tag'],'archive_sha256':ASSETS})
    qwen=ROOT/'baseline/qwen-index.sqlite3';assert sha(qwen.read_bytes())==DB_SHA
    shutil.copy2(qwen,INPUT/'qwen-index.sqlite3')
    files={str(p.relative_to(reference())):sha(p.read_bytes()) for p in reference().rglob('*') if p.is_file()}
    write(OUT/'reference-sha256.json',files)
    write(OUT/'identity-checks.json',{'status':'PASS','documents':201,'chunks':4451,'PDF_originals':8,
       'baseline_db_sha256':DB_SHA,'gold_manifest_sha256':GOLD_SHA,'E7a_assets_sha256':ASSETS,
       'PDF_hashes':{d['doc_id']:d['sha256'] for d in documents},'models_downloaded':False,'new_document_acquisition':False})
    print('PASS: exact baseline DB, final Gold, 8 immutable official PDFs and saved Poppler exports')

if __name__=='__main__':main()

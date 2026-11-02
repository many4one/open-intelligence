"""Actions-only archive and source integrity gate, without gold labels."""
import os
import shutil
import tarfile
from common import ROOT, INPUT, OUT, ASSETS, load, write, sha, read_jsonl

def unpack(path, target):
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path) as archive:
        assert all(m.isfile() or m.isdir() for m in archive.getmembers())
        archive.extractall(target, filter='data')

def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Real input preparation only in Actions'
    for name, digest in ASSETS.items():
        assert sha((ROOT / 'assets' / name).read_bytes()) == digest, name
    unpack(ROOT/'assets/e7a/pdf-originals.tar.gz', INPUT/'pdfs')
    unpack(ROOT/'assets/e7a/full-outputs.tar.gz', INPUT/'exports')
    unpack(ROOT/'assets/e7b/poppler-representation.tar.gz', ROOT/'saved')
    originals = load(ROOT/'reference/e7a-release.json')['originals']['documents']
    saved = ROOT/'saved'
    assert load(saved/'originals.json')['documents'] == originals
    representation = load(saved/'representation.json')
    assert sha((saved/'new-records.jsonl').read_bytes()) == representation['full_records_sha256']
    assert sha((saved/'views.json').read_bytes()) == representation['views_sha256']
    records = read_jsonl(saved/'new-records.jsonl')
    views = load(saved/'views.json')
    pages = 0
    for d in originals:
        raw = (INPUT/'pdfs'/d['file']).read_bytes()
        assert raw.startswith(b'%PDF-') and sha(raw) == d['sha256']
        assert d['scope'] == 'public' and {'read','process','reference','persist'} <= set(d['restrictions']['operations'])
        export = load(INPUT/'exports/full'/d['doc_id'].replace('/','-')/'A.json')
        assert export['input_sha256'] == d['sha256'] and export['status'] == 'ok'
        assert sha(export['text'].encode()) == export['text_sha256']
        assert export['text'] == views[d['doc_id']]['layout']['text']
        assert export['reading_order'] == views[d['doc_id']]['reading_bridge']['raw_text']
        pages += export['pages']
    assert len(originals) == len(views) == 8 and pages == 61
    assert {r['sha256'] for r in records} == {d['sha256'] for d in originals}
    for r in records:
        loc = r['document']['locator']; v = views[r['document']['doc_id']][loc['view']]
        assert r['text'] == v['text'][r['text_start']:r['text_end']]
        assert sha(r['text'].encode()) == loc['text_sha256']
        assert r['byte_start'] is None and r['byte_end'] is None and r['pages']
    for name in ('new-records.jsonl','views.json','originals.json'):
        shutil.copy2(saved/name, INPUT/name)
    questions = load('eval/gold/v1/questions.json')['questions']
    assert {q['id'] for q in questions} == {'de-1','de-3','de-4'}
    # Strip required facts and every other evaluation field before the search mount.
    write(INPUT/'questions.json', [{'id':q['id'],'question':q['question']} for q in questions])
    shutil.copy2(ROOT/'reference/index_mapping.json', INPUT/'index_mapping.json')
    write(OUT/'inputs.json', {'archives_sha256':ASSETS,'documents':originals,'pdf_pages':pages,
          'A0_records':len(records),'A0_records_sha256':sha((INPUT/'new-records.jsonl').read_bytes()),
          'views_sha256':sha((INPUT/'views.json').read_bytes()),'questions_sha256':sha((INPUT/'questions.json').read_bytes()),
          'originals_unchanged':True,'new_acquisition':False})

if __name__ == '__main__':
    main()

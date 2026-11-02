"""Verify saved compact evidence only; no downloads or PDF/model processing."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
RESULTS=Path(__file__).with_name('results')
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    for line in (RESULTS/'SHA256SUMS').read_text().splitlines():
        expected,name=line.split('  ',1)
        assert '/' not in name and '..' not in name
        assert digest(RESULTS/name)==expected,name
    gold=ROOT/'eval/gold/v1'
    assert digest(gold/'MANIFEST.sha256')=='57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
    for line in (gold/'MANIFEST.sha256').read_text().splitlines():
        expected,name=line.split('  ',1);assert digest(gold/name)==expected,name
    spans=json.loads((RESULTS/'gold-spans.json').read_text())
    assert len(spans)==len({r['span_id'] for r in spans})==96
    assert sum(len(r['question_ids']) for r in spans)==101
    docs=json.loads((RESULTS/'input-manifest.json').read_text())['documents']
    expected=json.loads((gold/'documents.json').read_text())['documents']
    assert [r['doc_id'] for r in docs]==[r['doc_id'] for r in expected]
    for r in docs:
        if r['status']=='ready':assert r['md5_matches_dip'] and r['md5']==r['dip_md5'] and r['scope']=='public'
    release=json.loads((RESULTS/'release.json').read_text())
    assert set(release['files_sha256'])=={'full-outputs.tar.gz','pdf-originals.tar.gz'}
    assert all(len(s)==64 for s in release['files_sha256'].values())
    for asset in release['asset_metadata']:
        if asset['name'] in release['files_sha256']:
            assert asset['digest']=='sha256:'+release['files_sha256'][asset['name']],asset['name']
    print('PASS: compact file hashes, unchanged final Gold, 96 unique spans/101 pairs, eight document identities and durable asset digests')

if __name__=='__main__':main()

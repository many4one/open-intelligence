"""Read-only hash/identity verification; no retrieval, extraction or quality run."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RESULTS = Path(__file__).with_name('results')

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    listed = {}
    for line in (RESULTS/'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert '/' not in name and '..' not in name
        listed[name] = expected
        assert digest(RESULTS/name) == expected, name
    assert set(listed) == {p.name for p in RESULTS.iterdir() if p.is_file() and p.name!='SHA256SUMS'}
    count = 0
    for line in (RESULTS/'producer-SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        name = 'producer-RESULTS.md' if name=='RESULTS.md' else name
        path = RESULTS/name
        if path.is_file():
            assert digest(path) == expected, name
            count += 1
    assert count >= 20
    assert digest(ROOT/'eval/gold/v1/MANIFEST.sha256') == '57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
    original = dict(line.split('  ',1)[::-1] for line in (ROOT/'eval/gold/v1/MANIFEST.sha256').read_text().splitlines())
    for name, expected in original.items():
        assert digest(ROOT/'eval/gold/v1'/name) == expected, name
    assert json.loads((RESULTS/'comparison.json').read_text())['baseline_reproduced'] is True
    print(f'PASS: {len(listed)} durable files, {count} byte-identical producer files, final Gold identity; no search run')

if __name__ == '__main__': main()

"""Actions-only integrity gate for the two preserved E8a archives."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile

ROOT = Path('work/e9a')
REF = 'fa27ab05be47c1b2669d1a8c73bee1935fc209a4'
BASE = '7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0'
METHOD = '4285dd8d160fcd0224d1d3690a63557a685e5b39'
GOLD = '57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
ASSETS = {
    'e8a-evidence.tar.gz': '61f951909c44f3e9c26725c7b7cf4efbabf59e7f3319127680d8a4b5793c4d12',
    'pre-evaluation-search.tar.gz': '3ae0caaef66668f95f09481840d539f8e8a00926562250f68cb897ed58da84e7',
    'release-manifest.json': '9bff8d7c7ab7b3b1c3f9f35c5efb2c146325c70380acffc2080be7abcc7035f8',
}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def write(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def unpack(path, target):
    target.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path) as t:
        assert all(m.isfile() or m.isdir() for m in t.getmembers())
        assert sum(m.size for m in t.getmembers()) < 100_000_000
        t.extractall(target, filter='data')


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true', 'Real inputs are Actions-only'
    out = ROOT / 'output'
    out.mkdir(parents=True, exist_ok=True)
    for name, digest in ASSETS.items():
        assert sha(ROOT / 'assets' / name) == digest, name
    manifest = load(ROOT / 'assets/release-manifest.json')
    assert manifest['files_sha256']['e8a-evidence.tar.gz'] == ASSETS['e8a-evidence.tar.gz']
    for name, target in [('e8a-evidence.tar.gz', ROOT / 'saved'), ('pre-evaluation-search.tar.gz', ROOT / 'pre')]:
        unpack(ROOT / 'assets' / name, target)
    saved = ROOT / 'saved'
    checked = {}
    complete = load(saved / 'output/search-complete.json')
    assert complete['status'] == 'COMPLETE' and complete['A1_real_runs'] == 1
    for name, digest in complete['outputs_sha256'].items():
        p = saved / 'output' / name
        assert sha(p) == digest, name
        assert (ROOT / 'pre/output' / name).read_bytes() == p.read_bytes(), name
        checked['output/' + name] = digest
    for p in (saved / 'input').iterdir():
        assert p.read_bytes() == (ROOT / 'pre/input' / p.name).read_bytes(), p.name
        checked['input/' + p.name] = sha(p)
    inputs = load(saved / 'output/inputs.json')
    assert sha(saved / 'input/views.json') == inputs['views_sha256']
    assert sha(saved / 'input/new-records.jsonl') == inputs['A0_records_sha256']
    assert sha(saved / 'input/questions.json') == inputs['questions_sha256']
    assert load(saved / 'input/originals.json')['documents'] == inputs['documents']
    gold = Path('eval/gold/v1')
    assert sha(gold / 'MANIFEST.sha256') == GOLD
    for line in (gold / 'MANIFEST.sha256').read_text().splitlines():
        digest, name = line.split(None, 1)
        assert sha(gold / name.strip().lstrip('*')) == digest
    # The checkout's unchanged evaluator/gold must exactly equal the pinned E8a code.
    reference = ROOT / 'reference'
    for prefix in ('scripts', 'src', 'eval/gold/v1'):
        for p in (reference / prefix).rglob('*'):
            if p.is_file():
                rel = p.relative_to(reference)
                assert p.read_bytes() == Path(rel).read_bytes(), str(rel)
    for name in ('common.py', 'hierarchy.py', 'evaluate.py'):
        p = saved / 'implementation' / name
        assert p.read_bytes() == (reference / 'experiments/opensearch/e8a' / name).read_bytes()
        checked['implementation/' + name] = sha(p)
    # Replay paths expected by the original E8a evaluator; archived inputs stay untouched.
    replay = Path('work/e8a')
    shutil.copytree(saved / 'input', replay / 'input', dirs_exist_ok=True)
    shutil.copytree(saved / 'output', replay / 'output', dirs_exist_ok=True)
    write(out / 'input-integrity.json', {'status': 'VERIFIED', 'e8a_commit': REF, 'method_commit': METHOD,
        'assets_sha256': ASSETS, 'gold_manifest_sha256': GOLD, 'checked_files_sha256': checked,
        'candidate_texts_unchanged': True, 'archives_agree': True, 'production_and_gold_unchanged': True,
        'new_downloads_from_DIP': False, 'pdf_extraction': False, 'opensearch_queries': False, 'new_embeddings': False})


if __name__ == '__main__':
    main()

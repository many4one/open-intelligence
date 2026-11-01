"""Read existing E4 inputs only. No acquisition, retrieval, model calls or evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def check(index=None):
    params = json.loads(Path(__file__).with_name('parameters.json').read_text())
    result = {'experiment': 'E4', 'status': 'BLOCKED', 'regular_full_evaluations': 0,
              'e4_rankings_generated': False, 'e4_gold_metrics': None,
              'quality_recommendation': 'NOT_ASSESSED', 'checks': []}
    inputs = params['inputs']
    files = {
        'queries_sha256': ROOT / 'experiments/opensearch/quality_queries_frozen.json',
        'baseline_rankings_sha256': ROOT / 'experiments/opensearch/results/rankings.json',
        'baseline_comparison_sha256': ROOT / 'experiments/opensearch/results/comparison.json',
        'gold_manifest_sha256': ROOT / 'eval/gold/v1/MANIFEST.sha256'}
    for key, path in files.items():
        ok = path.is_file() and digest(path) == inputs[key]
        result['checks'].append({'input': key, 'passed': ok})
        if not ok:
            result.update(status='FAIL', reason='Existing input absent or changed: ' + key)
            return result
    gold = ROOT / 'eval/gold/v1'
    for line in files['gold_manifest_sha256'].read_text().splitlines():
        expected, name = line.split('  ', 1)
        if not (gold / name).is_file() or digest(gold / name) != expected:
            result.update(status='FAIL', reason='Gold file differs from frozen manifest: ' + name)
            return result
    queries = json.loads(files['queries_sha256'].read_text())
    if list(queries['queries']) != params['questions']:
        result.update(status='FAIL', reason='Query question matrix differs from frozen E4 inputs')
        return result
    for q in queries['queries'].values():
        blob = bytes.fromhex(q['float32_le_hex'])
        if hashlib.sha256(blob).hexdigest() != q['sha256'] or len(blob) != 4 * queries['model']['dimensions']:
            result.update(status='FAIL', reason='Frozen query vector bytes are inconsistent')
            return result
    candidates = ([Path(index)] if index else [ROOT / p for p in (
        'work/opensearch/input/qwen-index.sqlite3',
        'work/opensearch/baseline/qwen-index.sqlite3',
        'work/opensearch/corpus/store/documents.sqlite3')])
    result['existing_index_paths_checked'] = [str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)
                                              for p in candidates]
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        result['reason'] = ('Required complete frozen SQLite index is not present at the provided/known paths. '
                            'Stored rankings and queries cannot score additional passages. Downloads are forbidden.')
        result['required_input'] = 'Existing local qwen-index.sqlite3/documents.sqlite3 matching index_sha256 in parameters.json'
        return result
    if path.is_symlink() or digest(path) != inputs['index_sha256']:
        result.update(status='FAIL', reason='Provided SQLite index differs from the authorized public baseline')
        return result
    sys.path.insert(0, str(ROOT / 'src'))
    from open_intelligence.evaluation.comparable import coverage, scope_problems
    from open_intelligence.documents.embeddings import checked_profile
    covered = coverage(path)
    if (scope_problems(path) or not covered['complete'] or
            checked_profile(covered['model_description']) != queries['profile_digest']):
        result.update(status='FAIL', reason='Public scope, complete vector coverage or embedding profile check failed')
        return result
    result.update(status='READY', reason='Existing inputs admitted; no retrieval or gold evaluation has been performed',
                  index_sha256=inputs['index_sha256'], chunks=covered['chunks'])
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index', type=Path)
    p.add_argument('--report', type=Path)
    args = p.parse_args()
    result = check(args.index)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered)
    print(rendered, end='')
    raise SystemExit(0 if result['status'] == 'READY' else 2)

"""E5a input/config admission only. No HTTP, model inference, search, embeddings or gold."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import urllib.parse
import zipfile

from contract import positive_price

ROOT = Path(__file__).resolve().parents[2]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def frozen_functions(source):
    tree = ast.parse(source)
    names = {'digest', 'key', 'candidates'}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    namespace = {'hashlib': hashlib, 'json': json}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), '<pinned E1 list functions>', 'exec'), namespace)
    if not names <= namespace.keys():
        raise ValueError('pinned E1 function set incomplete')
    return namespace


def load_capture(path, upstream_source, spec):
    if not path.is_file():
        raise FileNotFoundError('E1 artifact absent')
    if sha(path.read_bytes()) != spec['e1_zip_sha256']:
        raise ValueError('E1 archive SHA-256 differs')
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        if len(set(names)) != len(names):
            raise ValueError('duplicate archive entries')
        listed = dict((name.removeprefix('./'), digest) for digest, name in
                      (line.split('  ', 1) for line in z.read('SHA256SUMS').decode().splitlines() if line))
        if listed != {name: sha(z.read(name)) for name in names if name != 'SHA256SUMS'}:
            raise ValueError('E1 artifact file manifest differs')
        if z.read('implementation-commit.txt').decode().strip() != spec['e1_code_commit']:
            raise ValueError('wrong E1 code commit')
        if z.read('capture/capture.json') != z.read('replay/capture.json'):
            raise ValueError('E1 capture/replay differs')
        capture = json.loads(z.read('capture/capture.json'))
        if (capture['format'] != 'e1-capture/v1' or
                capture['bindings']['implementation_sha256'] != sha(upstream_source) or
                capture['bindings']['spec_sha256'] != sha(z.read('spec.json')) or
                capture['bindings']['index_file_sha256'] != spec['index_sha256']):
            raise ValueError('E1 capture identity differs')
    # Gold-containing results.json/report.md are hash-checked bytes only, never parsed.
    return capture


def build_inputs(capture, source, index, expected_counts):
    funcs = frozen_functions(source)
    if set(capture['plans']) != set(expected_counts):
        raise ValueError('question matrix differs')
    out, summaries = {}, {}
    with sqlite3.connect(index.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.execute('PRAGMA query_only=ON')
        for qid, expected in expected_counts.items():
            plans = capture['plans'][qid]
            originals = plans['A_original']
            if len(originals) != 1 or plans['B_decomposition'][0] != originals[0]:
                raise ValueError('original question differs')
            for text in plans['B_decomposition']:
                record = capture['queries'][funcs['digest'](text)]
                if record['query'] != text or any(len(record['trace']['candidates'][c]) > 50 for c in ('bm25', 'cosine')):
                    raise ValueError('wrong recorded query/list depth')
            selected = funcs['candidates'](plans['B_decomposition'], capture['queries'], None, 60)
            ranking = selected['ranking']
            if len(ranking) != expected or len({r['chunk_id'] for r in ranking}) != expected:
                raise ValueError('incomplete full B union: ' + qid)
            chunks = []
            for row in ranking:
                matches = db.execute('SELECT sha256,text FROM chunks WHERE chunk_id=?', (row['chunk_id'],)).fetchall()
                if len(matches) != 1 or matches[0][0] != row['sha256'] or not matches[0][1].strip():
                    raise ValueError('missing, empty or foreign candidate text')
                text = matches[0][1]
                chunks.append({**row, 'rrf_rank': row['rank'], 'text': text, 'text_sha256': sha(text.encode())})
            out[qid] = {'question': originals[0], 'candidates': chunks}
            summaries[qid] = {'candidates': len(chunks), 'text_characters': sum(len(c['text']) for c in chunks),
                'text_utf8_bytes': sum(len(c['text'].encode()) for c in chunks),
                'regular_batches_at_20': (len(chunks) + 19) // 20,
                'rrf_ranking_sha256': sha(json.dumps(ranking, sort_keys=True, separators=(',', ':')).encode()),
                'candidate_texts_sha256': sha(json.dumps(chunks, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode())}
    return out, summaries


def model_configuration(env):
    """Inspect names and explicit operator prices only; never expose keys or call an API."""
    endpoint = env.get('OI_MODEL_BASE_URL', '').strip()
    key_present = bool(env.get('OI_MODEL_API_KEY', '').strip())
    problems, prices = [], {}
    if not endpoint:
        problems.append('No configured OI_MODEL_BASE_URL')
    if not key_present:
        problems.append('No configured OI_MODEL_API_KEY')
    if endpoint:
        parsed = urllib.parse.urlsplit(endpoint)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            problems.append('Configured API endpoint is not a credential-free HTTPS base URL')
    raw_prices = env.get('OI_MODEL_PRICES', '').strip()
    if not raw_prices:
        problems.append('No explicit OI_MODEL_PRICES repository variable; workflow default prices are not accepted')
    else:
        try:
            for entry in raw_prices.split(','):
                model, pair = entry.split('=', 1)
                low, high = pair.split('/', 1)
                if model.strip() in prices:
                    raise ValueError('duplicate price model')
                prices[model.strip()] = [str(positive_price(low)), str(positive_price(high))]
        except (ValueError, TypeError):
            problems.append('Invalid explicit model prices')
            prices = {}
    models = []
    for slot in ('A', 'B'):
        name = env.get('OI_MODEL_' + slot, '').strip()
        if not name:
            continue
        if len(name) > 200 or not re.fullmatch(r'[A-Za-z0-9._:/-]+', name):
            problems.append('Configured model identifier is malformed')
            continue
        models.append({'slot': slot, 'model': name, 'explicit_prices_usd_per_million_tokens': prices.get(name),
                       'snapshot_looks_dated': bool(re.search(r'20\d{2}-\d{2}-\d{2}', name))})
    if not models:
        problems.append('No configured OI_MODEL_A or OI_MODEL_B')
    if models and not any(m['explicit_prices_usd_per_million_tokens'] for m in models):
        problems.append('No explicit prices for any configured model')
    return {'endpoint_configured': bool(endpoint), 'api_key_configured': key_present,
        'configured_models': models, 'explicit_price_variable_configured': bool(raw_prices),
        'inference_requests': 0, 'endpoint_probed': False, 'problems': problems}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--e1-zip', type=Path, required=True)
    p.add_argument('--e1-source', type=Path, required=True)
    p.add_argument('--index', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    spec = json.loads(Path(__file__).with_name('registration.json').read_text())
    report = {'experiment': 'E5a', 'status': 'BLOCKED', 'regular_full_evaluations': 0,
        'inference_requests': 0, 'model_cost_usd': '0.00', 'quality_decision': 'NOT_ASSESSED',
        'run_url': f"https://github.com/{os.environ.get('GITHUB_REPOSITORY')}/actions/runs/{os.environ.get('GITHUB_RUN_ID')}",
        'model_configuration': model_configuration(os.environ)}
    try:
        if not args.index.is_file():
            raise FileNotFoundError('frozen SQLite index absent')
        before = sha(args.index.read_bytes())
        anchor = json.loads((ROOT / 'eval/baselines/eval-baseline-qwen-2026-10-29.json').read_text())
        if args.index.is_symlink() or before != spec['index_sha256'] or before != anchor['assets_sha256']['qwen-index.sqlite3']:
            raise ValueError('index differs from independent Git anchor')
        source = args.e1_source.read_bytes()
        capture = load_capture(args.e1_zip, source, spec)
        sys.path.insert(0, str(ROOT / 'src'))
        from open_intelligence.evaluation.comparable import coverage, scope_problems
        from open_intelligence.documents.embeddings import checked_profile
        covered = coverage(args.index)
        problems = scope_problems(args.index)
        profile = checked_profile(capture['model'])
        if problems or not covered['complete'] or not profile or checked_profile(covered['model_description']) != profile:
            raise ValueError('public scope, complete vector coverage or E1 profile check failed')
        inputs, counts = build_inputs(capture, source, args.index, spec['expected_candidates'])
        raw = (json.dumps(inputs, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
        # Private runner input file; not an exported artifact and not a prompt/model call.
        (args.out.parent / 'input' / 'candidates-with-text.json').write_bytes(raw)
        baseline = {q: {'question': data['question'], 'ranking': [{k: v for k, v in row.items() if k != 'text'} for row in data['candidates']]}
                    for q, data in inputs.items()}
        (args.out / 'frozen-e1-rrf.json').write_text(json.dumps(baseline, ensure_ascii=False, separators=(',', ':')) + '\n')
        if sha(args.index.read_bytes()) != before:
            raise ValueError('read-only input changed')
        report['inputs'] = {'status': 'PASS', 'e1_zip_sha256': spec['e1_zip_sha256'],
            'index_sha256': before, 'source_unchanged': True, 'public_scope': 'PASS', 'vector_coverage': 'PASS',
            'profile': 'PASS', 'index_chunks': covered['chunks'], 'questions': counts,
            'candidates_with_text_sha256': sha(raw), 'total_candidate_occurrences': sum(r['candidates'] for r in counts.values()),
            'regular_batches_at_20': sum(r['regular_batches_at_20'] for r in counts.values()),
            'search_calls': 0, 'embedding_calls': 0, 'gold_labels_read': False}
        reasons = list(report['model_configuration']['problems'])
        if not reasons:
            reasons.append('Configuration present: exact suitable model snapshot, actual price provenance and hard token/attempt accounting must still be registered and verified before inference')
        report['reasons'] = reasons
    except FileNotFoundError as error:
        report['reasons'] = [str(error)]
    except (ValueError, KeyError, sqlite3.Error) as error:
        report.update(status='FAIL', reasons=[str(error)])
    (args.out / 'preflight.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'inputs': report.get('inputs', {}).get('status'),
                      'model_cost_usd': '0.00', 'regular_full_evaluations': 0}))
    return 0 if report['status'] == 'BLOCKED' and report.get('inputs', {}).get('status') == 'PASS' else 2


if __name__ == '__main__':
    raise SystemExit(main())

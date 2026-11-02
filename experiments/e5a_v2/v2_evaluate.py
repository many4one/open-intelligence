"""One full gold comparison, only after all E5a-V2 assessments/rankings are frozen."""
import argparse
import ast
import copy
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

from v2_budget import ROOT, digest, now, save

DIAGNOSIS_ZIP_SHA = '500426a2fb3d1e3325fc082bfb1d10a3bfbe71477b8dcde15bcf2cfdc2b45daf'
REFERENCE_ZIP_SHA = '1ab46dffec5c7046dfb7790e0be1e36828b6a2b788f39c363093579214fb85fa'
GOLD_MANIFEST_SHA = '57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'


def existing_metrics():
    path = ROOT/'scripts/evaluate_gold.py'
    tree = ast.parse(path.read_text())
    names = {'span_ranks', 'question_metrics', 'required_facts', 'supersession'}
    nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in names) or
             (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PRECEDENCE' for t in n.targets))]
    ns = {}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), ns)
    return SimpleNamespace(**{n: ns[n] for n in names})


def verify_freeze(out):
    f = json.loads((out/'ranking-freeze.json').read_text())
    if f['status'] != 'PASS' or f['gold_loaded'] is not False:
        raise ValueError('ranking not frozen independently before gold')
    for name, expected in f['files_sha256'].items():
        if digest((out/name).read_bytes()) != expected:
            raise ValueError('frozen model evidence/ranking changed: '+name)
    return f


def go_gate(metrics):
    de3 = all(metrics['de-3']['e5a_v2'][k][0] > metrics['de-3']['baseline'][k][0]
              for k in ('recall_rel2', 'required_facts_met'))
    protected = all(metrics[q]['e5a_v2'][k][0] >= metrics[q]['baseline'][k][0]
                    for q in ('de-1', 'de-4') for k in ('recall_rel2', 'required_facts_met'))
    return {'decision': 'GO' if de3 and protected else 'NO-GO', 'de3_both_primary_improved': de3,
            'de1_de4_no_primary_regression': protected}


def member_json(path, expected, name):
    if digest(path.read_bytes()) != expected:
        raise ValueError('frozen reference archive identity differs')
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read(name))


def main(out, reference_zip, diagnosis_zip, e1_zip):
    if (out/'comparison.json').exists() or (out/'evaluation-started.json').exists():
        raise ValueError('one gold comparison already started/completed; no automatic repeat')
    freeze = verify_freeze(out)
    save(out/'evaluation-started.json', {'started_at_utc': now(), 'freeze_sha256': digest((out/'ranking-freeze.json').read_bytes())})
    # This is the first stage that loads gold-containing data or gold labels.
    reference = member_json(reference_zip, REFERENCE_ZIP_SHA, 'run-1/results.json')
    diagnosis = member_json(diagnosis_zip, DIAGNOSIS_ZIP_SHA, 'results.json')
    spec = json.loads(Path(__file__).with_name('registration.json').read_text())
    capture = member_json(e1_zip, spec['e1_zip_sha256'], 'capture/capture.json')
    with zipfile.ZipFile(reference_zip) as z:
        if digest(z.read('run-1/results.json')) != capture['bindings']['reference_sha256']:
            raise ValueError('gold quote-to-chunk mapping differs from E1 binding')
    gold = ROOT/'eval/gold/v1'
    if digest((gold/'MANIFEST.sha256').read_bytes()) != GOLD_MANIFEST_SHA:
        raise ValueError('gold manifest changed')
    for line in (gold/'MANIFEST.sha256').read_text().splitlines():
        expected, name = line.split('  ', 1)
        if digest((gold/name).read_bytes()) != expected:
            raise ValueError('gold file changed: '+name)
    questions = json.loads((gold/'questions.json').read_text())['questions']
    spans = [json.loads(line) for line in (gold/'gold.jsonl').read_text().splitlines() if line]
    if len(reference['spans']) != len(spans) or len({r['span_id'] for r in reference['spans']}) != len(spans):
        raise ValueError('reference gold mapping incomplete')
    ranking = json.loads((out/'rankings.json').read_text())
    ratings = json.loads((out/'ratings.json').read_text())
    baseline = json.loads((out/'frozen-e1-rrf.json').read_text())
    functions = existing_metrics()
    pairs = functions.supersession(spans)
    metrics, fundstellen, changes = {}, {}, {}
    for q in questions:
        qid = q['id']
        if q['question'] != baseline[qid]['question']:
            raise ValueError('original question differs')
        hits = {'baseline': baseline[qid]['ranking'], 'e5a_v2': ranking[qid]['all']}
        frozen_rrf = diagnosis['questions'][qid]['variants']['B_full_union']['ranking']
        if [(h['sha256'], h['chunk_id'], h['rrf']) for h in hits['baseline']] != [(h['sha256'], h['chunk_id'], h['rrf']) for h in frozen_rrf]:
            raise ValueError('full-union E1-B RRF baseline differs from PR #69')
        if {h['chunk_id'] for h in hits['baseline']} != {h['chunk_id'] for h in hits['e5a_v2']} or len(hits['e5a_v2']) != spec['expected_candidates'][qid]:
            raise ValueError('candidate identities changed')
        rows = [copy.deepcopy(r) for r in reference['spans'] if qid in r['question_ids']]
        for row in rows:
            row['ranks'] = {method: functions.span_ranks(row['chunk_runs'], {h['chunk_id']: i for i, h in enumerate(hs, 1)})
                            for method, hs in hits.items()}
        metrics[qid] = {m: functions.question_metrics(q, rows, [h['chunk_id'] for h in hs], pairs, m, 20) for m, hs in hits.items()}
        if metrics[qid]['baseline'] != diagnosis['questions'][qid]['variants']['B_full_union']['final']['20']:
            raise ValueError('existing evaluator does not reproduce PR #69 full baseline metrics')
        found = {m: {r['span_id'] for r in rows if r['relevance'] is not None and r['relevance'] >= 1 and
                     r['ranks'][m]['lenient'] is not None and r['ranks'][m]['lenient'] <= 20} for m in hits}
        changes[qid] = {'gained': sorted(found['e5a_v2']-found['baseline']), 'lost': sorted(found['baseline']-found['e5a_v2'])}
        fundstellen[qid] = rows
    invalid = {q: [r for r in rs if r['relevance'] >= 2 and not r['evidence_valid']] for q, rs in ratings.items()}
    result = {'status': 'PASS', 'regular_full_evaluations': 1, **go_gate(metrics), 'metrics': metrics,
        'changes_at20': changes, 'fundstellen': fundstellen, 'invalid_high_ratings': invalid,
        'rating_distribution': {q: {str(level): sum(r['effective_relevance'] == level for r in rs) for level in range(4)} for q, rs in ratings.items()},
        'budget': json.loads((out/'budget.json').read_text())['totals'], 'ranking_context': json.loads((out/'ranking-context.json').read_text()),
        'evaluator_source_sha256': digest((ROOT/'scripts/evaluate_gold.py').read_bytes()), 'gold_manifest_sha256': GOLD_MANIFEST_SHA,
        'frozen_ranking_sha256': freeze['files_sha256']['rankings.json'], 'gold_finished_at_utc': now(),
        'limitations': ['Three known development questions, not independent validation.', 'Exact model quotation proves textual occurrence, not semantic correctness or truth.',
                        'Tariff-based API costs from actual reported tokens, including cached input; not a provider invoice.']}
    verify_freeze(out)
    save(out/'comparison.json', result)
    print(json.dumps({'decision': result['decision'], 'metrics': metrics, 'changes': changes, 'invalid_high_ratings': {q: len(rs) for q, rs in invalid.items()}, 'budget': result['budget']}, ensure_ascii=False))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--reference-zip', type=Path, required=True)
    p.add_argument('--diagnosis-zip', type=Path, required=True)
    p.add_argument('--e1-zip', type=Path, required=True)
    args = p.parse_args()
    main(args.out, args.reference_zip, args.diagnosis_zip, args.e1_zip)

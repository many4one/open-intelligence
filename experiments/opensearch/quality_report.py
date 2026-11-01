"""Use the existing gold evaluator, then compare fixed metrics and bounded candidates."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from quality_common import parameters, write_json, sha256, PARAMETERS

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import evaluate_gold as gold_eval

PAIRS = {'bm25': 'words-any', 'knn': 'semantic', 'hybrid': 'hybrid'}


def unit_key(row):
    return row['doc_id'] + ':' + row['table_id'] if row.get('table_id') else row['span_id']


def stage(runs, pool, rank):
    if not runs:
        return 'representation_gap'
    if rank is not None:
        return 'found_at_20' if rank <= 20 else 'ranking_21_to_50'
    if any(c in pool for run in runs for c in run):
        return 'fusion_cutoff_at_50'
    return 'outside_top50_channel_candidates'


def metrics_at_50(result, rankings, questions, spans):
    metrics = {}
    for q in questions:
        qid = q['id']
        rows = [{**r, 'ranks': r['ranks_by_question'][qid]} for r in result['spans'] if qid in r['question_ids']]
        metrics[qid] = {}
        for mode, hits in rankings['rankings'][qid].items():
            ids = [h['chunk_id'] for h in hits]
            at20 = gold_eval.question_metrics(q, rows, ids, gold_eval.supersession(spans), mode, 20)
            if at20 != result['metrics'][qid][mode]['20']:
                raise ValueError('experiment aggregation differs from existing gold evaluator at 20')
            at50 = gold_eval.question_metrics(q, rows, ids, gold_eval.supersession(spans), mode, 50)
            for m in (at20, at50):
                m['recall_exact_rel1'] = [a - b for a, b in zip(m['recall_rel1'], m['recall_rel2'])]
            metrics[qid][mode] = {'20': at20, '50': at50}
    return metrics


def decide(metrics):
    dominates, strict, any_gain = True, False, False
    for qid, engines in metrics.items():
        ref, candidate = engines['sqlite']['hybrid']['20'], engines['opensearch']['hybrid']['20']
        for key in ('recall_rel2', 'required_facts_met'):
            dominates &= candidate[key][0] >= ref[key][0]
            strict |= candidate[key][0] > ref[key][0]
        for mode, reference in PAIRS.items():
            for k in ('20', '50'):
                for key in ('recall_rel2', 'recall_rel1', 'required_facts_met'):
                    any_gain |= engines['opensearch'][mode][k][key][0] > engines['sqlite'][reference][k][key][0]
    de3 = metrics['de-3']['opensearch']['hybrid']['20']['recall_rel2']
    if dominates and strict and de3[0] == de3[1]:
        return 'OpenSearch weiterverfolgen'
    if any_gain:
        return 'Weitere gezielte Untersuchung erforderlich'
    return 'Experiment beenden'


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--store', required=True)
    p.add_argument('--gold', required=True, type=Path)
    p.add_argument('--results', required=True, type=Path)
    args = p.parse_args()
    out = args.results
    params = parameters()
    if sha256(args.gold / 'MANIFEST.sha256') != params['gold_manifest_sha256']:
        raise ValueError('gold differs from precommitted parameters')
    if gold_eval.validate(args.gold) or gold_eval.manifest_problems(args.gold):
        raise ValueError('gold invalid')
    spans, basis, confirmed = gold_eval.evaluation_set(args.gold)
    if basis != 'gold (owner-adjudicated)' or len(confirmed) != len(spans):
        raise ValueError('gold is not completely owner-finalized')
    questions = json.loads((args.gold / 'questions.json').read_text())['questions']
    sqlite = json.loads((out / 'sqlite-quality.json').read_text())
    opensearch = json.loads((out / 'opensearch-quality.json').read_text())
    queries = json.loads((out / 'queries.json').read_text())
    if sqlite['status'] != 'PASS' or opensearch['status'] != 'PASS':
        raise ValueError('incomplete engine results')
    expected_queries = {qid: q['sha256'] for qid, q in queries['queries'].items()}
    if sqlite['query_vectors'] != expected_queries or opensearch['query_vectors'] != expected_queries:
        raise ValueError('query vectors are not identical for both engines')
    # Known evaluator mode names are mapped per engine; its scoring logic is unchanged.
    os_mapped = {'model': queries['model'], 'rankings': {
        qid: {PAIRS[m]: hits for m, hits in per.items()} for qid, per in opensearch['rankings'].items()}}
    write_json(out / 'opensearch-evaluator-input.json', os_mapped)
    evaluations = {}
    for engine, ranking_path, modes in [('sqlite', out / 'sqlite-quality.json', 'words-all,words-any,semantic,hybrid'),
                                       ('opensearch', out / 'opensearch-evaluator-input.json', 'words-any,semantic,hybrid')]:
        directory = out / ('gold-' + engine)
        code = gold_eval.measure(SimpleNamespace(gold=args.gold, store=args.store, out=directory,
                    rankings=[ranking_path], modes=modes, verification=None,
                    corpus_sha256=json.loads((ROOT / 'eval/baselines' / (params['baseline_tag'] + '.json')).read_text())['corpus']['corpus_tar_sha256']))
        if code:
            raise ValueError('existing gold evaluation failed: ' + engine)
        evaluations[engine] = json.loads((directory / 'results.json').read_text())
    sql_metrics = metrics_at_50(evaluations['sqlite'], sqlite, questions, spans)
    os_metrics = metrics_at_50(evaluations['opensearch'], os_mapped, questions, spans)
    metrics = {q['id']: {'sqlite': sql_metrics[q['id']], 'opensearch': {
        m: os_metrics[q['id']][alias] for m, alias in PAIRS.items()}} for q in questions}
    per_span, changes = [], {}
    for row in evaluations['sqlite']['spans']:
        if row['relevance'] is None or row['relevance'] < 1:
            continue
        r = {k: row[k] for k in ('span_id', 'fact_id', 'doc_id', 'table_id', 'relevance', 'question_ids',
                                  'chunk_runs', 'ambiguous', 'confirmed')}
        r['unit_id'], r['questions'] = unit_key(row), {}
        for qid in row['question_ids']:
            r['questions'][qid] = {}
            for engine, modes in [('sqlite', sqlite['rankings'][qid]), ('opensearch', opensearch['rankings'][qid])]:
                r['questions'][qid][engine] = {}
                for mode, hits in modes.items():
                    pos = {h['chunk_id']: h['rank'] for h in hits}
                    rank = gold_eval.span_ranks(row['chunk_runs'], pos)
                    if engine == 'sqlite':
                        pools = sqlite['diagnostics'][qid][mode]['candidates']
                    else:
                        pools = opensearch['candidates'][qid] if mode == 'hybrid' else {mode: hits}
                    pool_positions = {channel: {h['chunk_id']: h['rank'] for h in candidates}
                                      for channel, candidates in pools.items()}
                    pool_ids = {cid for positions in pool_positions.values() for cid in positions}
                    r['questions'][qid][engine][mode] = {**rank,
                        'stage_at_20': stage(row['chunk_runs'], pool_ids, rank['lenient']),
                        'channel_ranks': {channel: gold_eval.span_ranks(row['chunk_runs'], positions)
                                          for channel, positions in pool_positions.items()}}
            for mode, reference in PAIRS.items():
                a = r['questions'][qid]['sqlite'][reference]['lenient']
                b = r['questions'][qid]['opensearch'][mode]['lenient']
                state = 'new_at_50' if a is None and b is not None else 'lost_at_50' if a is not None and b is None else \
                        'still_missing_at_50' if a is None else 'moved' if a != b else 'same'
                changes.setdefault(qid, {}).setdefault(mode, []).append({
                    'span_id': r['span_id'], 'unit_id': r['unit_id'], 'sqlite_rank': a, 'opensearch_rank': b, 'state': state})
        per_span.append(r)
    resources = json.loads((out / 'resources.json').read_text())
    result = {'status': 'PASS', 'methodology_commit': json.loads((out / 'run-context.json').read_text())['methodology_commit'],
              'parameters_sha256': sha256(PARAMETERS), 'parameters': params, 'gold_basis': basis,
              'gold_manifest_sha256': params['gold_manifest_sha256'], 'gold_spans': len(spans),
              'query_vectors_identical': True, 'query_vector_sha256': expected_queries,
              'query_profile_digest': queries['profile_digest'], 'import': opensearch['import'],
              'metrics': metrics, 'relevant_spans': per_span, 'changes': changes,
              'de3': [r for r in per_span if 'de-3' in r['question_ids']],
              'resources': resources, 'latency': {'sqlite': sqlite['latency'], 'opensearch': opensearch['latency']},
              'run': json.loads((out / 'run-context.json').read_text()),
              'decision': decide(metrics), 'limits': [
                  'Only three questions and the owner-labelled subset of the corpus; no statistical generalization.',
                  'One measured request per method/question, no latency distribution; import verification warms caches.',
                  'SQLite includes current authorization; OpenSearch does not implement production authorization.',
                  'Recall is lenient; strict ranks and ambiguous/conservative results are retained.',
                  'Top-50 candidate absence does not establish absence from the full corpus.',
                  'PDF verification is not repeated; finalized owner gold is used without editing ratings.']}
    write_json(out / 'comparison.json', result)
    write_json(out / 'status.json', {'status': 'PASS', 'reason': 'Full corpus, shared query bytes and finalized gold evaluated successfully'})
    write_json(out / 'rankings.json', {'sqlite': sqlite['rankings'], 'opensearch': opensearch['rankings']})
    lines = ['# OpenSearch quality comparison', '', result['decision'], '',
        '| Question | Engine / method | Rel2 @20 | Rel>=1 @20 | Exact rel1 @20 | Rel2 @50 | Rel>=1 @50 | Required facts @20 |',
        '| --- | --- | --- | --- | --- | --- | --- | --- |']
    fmt = lambda value: str(value[0]) + '/' + str(value[1])
    for qid, engines in metrics.items():
        for engine, modes in engines.items():
            for mode, k in modes.items():
                lines.append('| ' + ' | '.join([qid, engine + '/' + mode, fmt(k['20']['recall_rel2']),
                    fmt(k['20']['recall_rel1']), fmt(k['20']['recall_exact_rel1']), fmt(k['50']['recall_rel2']),
                    fmt(k['50']['recall_rel1']), fmt(k['20']['required_facts_met'])]) + ' |')
    lines += ['', '## de-3: all relevant spans (table units remain grouped in metrics)', '',
              '| Span | Unit | SQLite hybrid rank | OpenSearch hybrid rank | OpenSearch stage at 20 |',
              '| --- | --- | --- | --- | --- |']
    for r in result['de3']:
        q = r['questions']['de-3']
        lines.append('| ' + ' | '.join([r['span_id'], r['unit_id'], str(q['sqlite']['hybrid']['lenient']),
            str(q['opensearch']['hybrid']['lenient']), q['opensearch']['hybrid']['stage_at_20']]) + ' |')
    lines += ['', '## Resources', '', '```json', json.dumps(resources, indent=2), '```', '',
              '## Search latency (single requests, milliseconds)', '',
              '| Question | Engine | Method | Wall ms | OpenSearch took ms |', '| --- | --- | --- | --- | --- |']
    for engine, qs in result['latency'].items():
        for qid, modes in qs.items():
            for mode, latency in modes.items():
                lines.append(f"| {qid} | {engine} | {mode} | {latency['wall_ms']:.3f} | {latency.get('server_took_ms', '')} |")
    lines += ['', '## Limits', ''] + ['- ' + s for s in result['limits']]
    (out / 'quality-summary.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()

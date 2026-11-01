"""One E4 gold evaluation after retrieval is complete. No retrieval/model code."""
import argparse
import ast
import copy
import json
from pathlib import Path
import resource
from types import SimpleNamespace
import time

from preflight import ROOT, digest


def existing_metrics():
    """Load unchanged pure functions without importing optional extraction packages."""
    source = ROOT / 'scripts/evaluate_gold.py'
    tree = ast.parse(source.read_text())
    names = {'span_ranks', 'question_metrics', 'required_facts', 'supersession'}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names or
             isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PRECEDENCE' for t in n.targets)]
    namespace = {}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), namespace)
    if not names <= namespace.keys():
        raise ValueError('existing evaluator function set incomplete')
    return SimpleNamespace(**{n: namespace[n] for n in names})


def go_gate(metrics):
    protected = all(metrics[q]['e4'][key][0] >= metrics[q]['baseline'][key][0]
                    for q in ('de-1', 'de-4') for key in ('recall_rel2', 'required_facts_met'))
    improves = all(metrics['de-3']['e4'][key][0] > metrics['de-3']['baseline'][key][0]
                   for key in ('recall_rel2', 'required_facts_met'))
    return {'decision': 'GO' if protected and improves else 'NO-GO',
            'de3_both_primary_metrics_strictly_improve': improves, 'de1_de4_no_primary_regression': protected}


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results', required=True, type=Path)
    args = p.parse_args()
    out = args.results
    if (out / 'comparison.json').exists():
        raise ValueError('a completed E4 evaluation already exists; no second regular evaluation')
    technical = json.loads((out / 'technical-checks.json').read_text())
    if technical['status'] != 'PASS' or digest(out / 'retrieval.json') != technical['retrieval_sha256_before_gold_evaluation']:
        raise ValueError('retrieval not complete or altered before gold evaluation')
    start = time.perf_counter()
    retrieval = json.loads((out / 'retrieval.json').read_text())
    reference = json.loads((ROOT / 'experiments/opensearch/results/comparison.json').read_text())
    seeds = json.loads((ROOT / 'experiments/opensearch/results/rankings.json').read_text())['sqlite']
    gold = ROOT / 'eval/gold/v1'
    questions = json.loads((gold / 'questions.json').read_text())['questions']
    spans = [json.loads(line) for line in (gold / 'gold.jsonl').read_text().splitlines()]
    if len(spans) != reference['gold_spans'] or len(reference['relevant_spans']) != len(spans):
        raise ValueError('stored gold mapping does not cover all owner-confirmed spans')
    functions = existing_metrics()
    pairs = functions.supersession(spans)
    gold_docs = {d['doc_id']: d['text_original']['sha256'] for d in json.loads((gold / 'documents.json').read_text())['documents']}
    metrics, diagnosis = {}, {}
    for question in questions:
        qid = question['id']
        query = retrieval['queries'][qid]
        candidate_docs = {d['sha256']: d for d in query['documents']}
        all_positions = {r['chunk_id']: r['rank'] for r in query['passages']}
        methods = {'baseline': seeds[qid]['hybrid'][:20], 'e4': query['top20']}
        qrows = [copy.deepcopy(r) for r in reference['relevant_spans'] if qid in r['question_ids']]
        for row in qrows:
            row['ranks'] = {m: functions.span_ranks(row['chunk_runs'], {h['chunk_id']: h['rank'] for h in hits}) for m, hits in methods.items()}
            sha = gold_docs[row['doc_id']]
            doc = candidate_docs.get(sha)
            passage_rank = functions.span_ranks(row['chunk_runs'], all_positions)
            row['document_rank'] = doc['document_rank'] if doc else None
            row['best_seed_rank_of_document'] = doc['best_seed_rank'] if doc else None
            row['all_passages_rank'] = passage_rank
            row['e4_stage'] = ('source_document_not_selected' if doc is None else 'representation_gap' if not row['chunk_runs'] else
                               'passage_missing_from_selected_document' if passage_rank['lenient'] is None else
                               'retrieved_at_20' if passage_rank['lenient'] <= 20 else 'ranked_below_20')
            if row['e4_stage'] == 'passage_missing_from_selected_document':
                raise ValueError('gold mapping inconsistent with full selected-document passage pool')
        metrics[qid] = {m: functions.question_metrics(question, qrows, [h['chunk_id'] for h in hits], pairs, m, 20)
                        for m, hits in methods.items()}
        expected = copy.deepcopy(reference['metrics'][qid]['sqlite']['hybrid']['20'])
        expected.pop('recall_exact_rel1', None)
        if metrics[qid]['baseline'] != expected:
            raise ValueError('unchanged gold evaluator does not reproduce PR #73 baseline')
        diagnosis[qid] = qrows
    result = {'status': 'PASS', 'method_commit': retrieval['method_commit'], 'parameters_sha256': retrieval['parameters_sha256'],
        'regular_full_evaluations': 1, 'metrics': metrics, **go_gate(metrics), 'fundstellen': diagnosis,
        'de3_targets': [r for r in diagnosis['de-3'] if r['span_id'] in ('G13', 'G25', 'G26', 'G30', 'G55', 'G28')],
        'budgets': {q: r['budget'] for q, r in retrieval['queries'].items()},
        'baseline_historical_latency_ms': {q: reference['latency']['sqlite'][q]['hybrid']['wall_ms'] for q in retrieval['queries']},
        'baseline_semantic_vector_reads_per_hybrid_query': reference['import']['chunks'],
        'evaluator_source_sha256': digest(ROOT / 'scripts/evaluate_gold.py'),
        'retrieval_sha256_before_and_after_evaluation': digest(out / 'retrieval.json'),
        'query_file_sha256': retrieval['queries_sha256'], 'query_profile_digest': retrieval['query_profile_digest'],
        'query_vector_sha256': {q: r['query_vector_sha256'] for q, r in retrieval['queries'].items()},
        'index_sha256': retrieval['index_sha256'], 'source_unchanged_during_retrieval': retrieval['source_unchanged'],
        'evaluation_seconds': time.perf_counter() - start,
        'evaluation_peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        'run': json.loads((out / 'run-context.json').read_text()), 'runtime': retrieval['runtime'],
        'limitations': ['Three questions on the existing labelled subset; no statistical generalization.',
            'Historical baseline latency is from another runner; E4 uses recorded seeds, not fresh stage-one retrieval.',
            'Logical application-level chunk text/vector reads are counted; SQLite internal page/index scans are not physical read counts.',
            'Full-file hashes and preflight vector-coverage validation are separate input-validation cost.',
            'No end-to-end production authorization or adapter is introduced; only the exact approved public index is admitted.']}
    if digest(out / 'retrieval.json') != technical['retrieval_sha256_before_gold_evaluation']:
        raise ValueError('gold evaluation changed the retrieval result')
    write(out / 'comparison.json', result)
    write(out / 'status.json', {'status': 'PASS', 'regular_full_evaluations': 1, 'decision': result['decision']})
    lines = ['# E4: ' + result['decision'], '', '| Frage | R2@20 Baseline → E4 | R≥1@20 Baseline → E4 | Pflichtfakten@20 Baseline → E4 |', '| --- | --- | --- | --- |']
    fmt = lambda a: str(a[0]) + '/' + str(a[1])
    for qid, m in metrics.items():
        lines.append('| ' + qid + ' | ' + ' | '.join(fmt(m['baseline'][key]) + ' → ' + fmt(m['e4'][key]) for key in ('recall_rel2', 'recall_rel1', 'required_facts_met')) + ' |')
    lines += ['', '| de-3-Fundstelle | Dokumentrang | Passagenrang | Diagnose |', '| --- | --- | --- | --- |']
    for row in result['de3_targets']:
        lines.append(f"| {row['span_id']} | {row['document_rank']} | {row['all_passages_rank']['lenient']} | {row['e4_stage']} |")
    lines += ['', '| Frage | Dokumente | Gelesene Chunks/Vektoren | Zeichen | Retrievalzeit ms |', '| --- | --- | --- | --- | --- |']
    for qid, b in result['budgets'].items():
        lines.append(f"| {qid} | {b['candidate_documents']} | {b['chunk_text_reads']}/{b['vector_reads']} | {b['text_characters']} | {b['wall_seconds']*1000:.3f} |")
    lines += ['', 'Genau ein regulärer E4-Goldvergleich. Kein Tuning, kein Merge. Vollständige Ranglisten und Diagnose separat gespeichert.']
    (out / 'summary.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()

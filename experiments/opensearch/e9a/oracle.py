"""Actions-only replay and oracle; the frozen evaluator owns the scoring rules."""
from collections import Counter
import importlib.util
import itertools
import os
from pathlib import Path
import platform
import sys

from prepare import ROOT, load, write, sha
from model import Problem, OBJECTIVES, definitions

OUT = ROOT / 'output'
SAVED = ROOT / 'saved'
KEYS = {'r2': 'recall_rel2', 'groups': 'required_facts_met', 'r1': 'recall_rel1', 'tables': 'complete_tables'}


def import_e8a():
    path = ROOT / 'reference/experiments/opensearch/e8a'
    sys.path.insert(0, str(path.resolve()))
    spec = importlib.util.spec_from_file_location('frozen_e8a_evaluator', path / 'evaluate.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay(e8):
    expected = load(SAVED / 'output/comparison.json')
    loss = load(SAVED / 'output/loss-matrix.json')
    e8.main()
    actual = load('work/e8a/output/comparison.json')
    actual_loss = load('work/e8a/output/loss-matrix.json')
    assert actual == expected, 'Frozen E8a comparison did not reproduce exactly'
    assert actual_loss == loss, 'Frozen span/candidate/location mapping changed'
    known = {'A0': {'de-1': (10, 14, 2), 'de-3': (3, 5, 3), 'de-4': (2, 3, 2)},
             'A1': {'de-1': (4, 8, 0), 'de-3': (0, 1, 1), 'de-4': (4, 5, 3)}}
    for m, qs in known.items():
        for qid, values in qs.items():
            assert tuple(actual['metrics'][m][qid]['20'][KEYS[k]][0] for k in ('r2', 'r1', 'groups')) == values
    write(OUT / 'reproduction.json', {'status': 'EXACT_MATCH', 'all_registered_cutoffs': [10, 20, 50],
        'comparison_equal': True, 'loss_matrix_equal': True, 'metrics': actual['metrics'],
        'comparison_archive_sha256': sha(SAVED / 'output/comparison.json'),
        'loss_matrix_archive_sha256': sha(SAVED / 'output/loss-matrix.json')})
    return actual, loss


def measure(e8, question, spans, matches, selected):
    selected = set(selected)
    rows = []
    for s in spans:
        rank = 1 if selected.intersection(matches[s['span_id']]) else None
        rows.append({**s, 'chunk_runs': [[c] for c in matches[s['span_id']]], 'ambiguous': False,
                     'ranks': {'oracle': {'lenient': rank, 'strict': rank}}})
    result = e8.gold.question_metrics(question, rows, sorted(selected), e8.gold.supersession(spans), 'oracle', len(selected))
    hit = {r['span_id'] for r in rows if r['ranks']['oracle']['strict'] is not None}
    tables = definitions(spans, [])['tables']
    result['complete_tables'] = [sum(set(t['spans']) <= hit for t in tables), len(tables)]
    result['full_positive_span_ids'] = sorted(s['span_id'] for s in spans if (s['relevance'] or 0) >= 1 and s['span_id'] in hit)
    result['missing_positive_span_ids'] = sorted(s['span_id'] for s in spans if (s['relevance'] or 0) >= 1 and s['span_id'] not in hit)
    result['missing_units'] = {
        kind: [item for item in definitions(spans, [])[kind] if not hit.intersection(item['spans'])]
        for kind in ('r2', 'r1')}
    return result


def locators(p):
    result = {k: p.get(k) for k in ('chunk_id', 'doc_id', 'sha256', 'source_url', 'pages', 'pieces', 'kind',
                                'byte_start', 'byte_end', 'locator_basis')}
    result['pieces'] = [{k: v for k, v in piece.items() if k != 'text'} for piece in p['pieces']]
    return result


def conflicts_for(e8, candidates):
    from hierarchy import shingles, NEAR_DUPLICATE
    signatures = {p['chunk_id']: shingles(p['text']) for p in candidates}
    result = []
    for left, right in itertools.combinations(candidates, 2):
        if left['doc_id'] == right['doc_id']:
            a, b = signatures[left['chunk_id']], signatures[right['chunk_id']]
            if len(a & b) / max(1, min(len(a), len(b))) >= NEAR_DUPLICATE:
                result.append((left['chunk_id'], right['chunk_id']))
    return result


def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert load(OUT / 'input-integrity.json')['status'] == 'VERIFIED'
    e8 = import_e8a()
    baseline, loss = replay(e8)  # Must complete before constructing any optimization problem.
    questions = load('eval/gold/v1/questions.json')['questions']
    spans = loss['spans']  # These are recomputed and exactly equal to the digest-bound archived labels/mapping.
    views = load(SAVED / 'input/views.json')
    originals = {d['doc_id']: d for d in load(SAVED / 'input/originals.json')['documents']}
    inventories = {m: e8.read_jsonl(SAVED / ('output/' + m + '-passages.jsonl')) for m in ('A0', 'A1')}
    assert [len(inventories[m]) for m in ('A0', 'A1')] == [243, 334]
    by_id = {}
    membership = {}
    for m, rows in inventories.items():
        for p in rows:
            cid = p['chunk_id']
            assert 0 < len(p['text']) <= 3000 and e8.locate(p, views, originals)
            if cid in by_id:
                assert by_id[cid] == p
            by_id[cid] = p
            membership.setdefault(cid, []).append(m)
    inventories['Union'] = [by_id[c] for c in sorted(by_id)]
    matches = {m: {s['span_id']: sorted(set(s['methods'][m]['complete_generated_ids'])) for s in spans}
               for m in ('A0', 'A1')}
    matches['Union'] = {s['span_id']: sorted(set(matches['A0'][s['span_id']]) | set(matches['A1'][s['span_id']])) for s in spans}
    candidate_file = OUT / 'candidates.jsonl'
    candidate_file.write_text(''.join(__import__('json').dumps({'methods': membership[c], **by_id[c]}, ensure_ascii=False) + '\n' for c in sorted(by_id)))
    all_conflicts = {m: conflicts_for(e8, rows) for m, rows in inventories.items()}
    write(OUT / 'deduplication-conflicts.json', all_conflicts)
    results = {'status': 'RUNNING', 'baseline': baseline['metrics'], 'questions': {}, 'solutions': {},
        'budgets': [20, 30, 50], 'separate_objective_maxima': True,
        'pool_sizes': {m: len(ps) for m, ps in inventories.items()},
        'conflict_counts': {m: len(pairs) for m, pairs in all_conflicts.items()}}
    for q in questions:
        qid = q['id']
        ss = [s for s in spans if qid in s['question_ids']]
        who, proposals = e8.gold.required_facts(q)
        groups = proposals.get(who, [])
        qr = results['questions'][qid] = {'question': q['question'], 'definitions': definitions(ss, groups), 'pools': {}}
        for m, candidates in inventories.items():
            ids = [p['chunk_id'] for p in candidates]
            mm = matches[m]
            conflicts = all_conflicts[m]
            pr = qr['pools'][m] = {'budgets': {}, 'minimum_budgets': {}, 'required_group_minima': []}
            pr['unavailable_positive_span_ids'] = [s['span_id'] for s in ss if (s['relevance'] or 0) >= 1 and not mm[s['span_id']]]
            pr['unavailable_units'] = {kind: [i for i in qr['definitions'][kind] if not any(mm[s] for s in i['spans'])] for kind in ('r2', 'r1')}
            def make(budget=None, relaxed=False):
                return Problem(ids, ss, mm, groups, () if relaxed else conflicts, budget)
            def retain(problem, result, key, budget=None, relaxed=False):
                result['selected_count'] = len(result['selected_ids'])
                if result['status'] in ('OPTIMAL', 'FEASIBLE'):
                    selected = set(result['selected_ids'])
                    assert budget is None or len(selected) <= budget
                    assert relaxed or all(not ({a, b} <= selected) for a, b in conflicts)
                    result['metrics'] = measure(e8, q, ss, mm, selected)
                    kind = result['objective']
                    expected = len(selected) if kind == 'passages' else (
                        len(result['metrics']['full_positive_span_ids']) if kind == 'relevant_spans' else result['metrics'][KEYS[kind]][0])
                    assert expected == result['value'], (qid, m, key, expected, result['value'])
                    result['selected_passages'] = [locators(by_id[c]) for c in result['selected_ids']]
                    from hierarchy import deduplicate
                    if not relaxed:
                        assert len(deduplicate([by_id[c] for c in result['selected_ids']])[0]) == len(selected)
                results['solutions'][key] = result
                return key
            for budget in (20, 30, 50):
                br = pr['budgets'][str(budget)] = {'independent': {}, 'lexicographic': []}
                for kind in OBJECTIVES:
                    p = make(budget)
                    key = f'{qid}/{m}/{budget}/max-{kind}'
                    retain(p, p.solve(kind, OUT / 'models' / key), key, budget)
                    br['independent'][kind] = key
                # One jointly attainable vector, with all stages and proofs retained.
                p = make(budget)
                for kind in (*OBJECTIVES, 'passages'):
                    key = f'{qid}/{m}/{budget}/lex-{kind}'
                    r = p.solve(kind, OUT / 'models' / key, minimize=kind == 'passages')
                    retain(p, r, key, budget)
                    br['lexicographic'].append(key)
                    if not r['proven_optimal']:
                        break
                    p.model.Add(p.expression(kind) == r['value'])
                # Supplement: maximum complete relevant spans, without changing the main metric.
                p = make(budget)
                p.vars['relevant_spans'] = [p.h[s['span_id']] for s in ss if (s['relevance'] or 0) >= 1]
                key = f'{qid}/{m}/{budget}/max-relevant-spans'
                retain(p, p.solve('relevant_spans', OUT / 'models' / key), key, budget)
                br['max_relevant_spans'] = key
            targets = {
                'all_reachable_r1_units': [('r1', i) for i, item in enumerate(qr['definitions']['r1']) if any(mm[s] for s in item['spans'])],
                'all_reachable_positive_spans': [('span', s['span_id']) for s in ss if (s['relevance'] or 0) >= 1 and mm[s['span_id']]],
                'all_required_groups': [('groups', i) for i in range(len(groups))],
                'all_complete_tables': [('tables', i) for i in range(len(qr['definitions']['tables']))],
            }
            for label, target in targets.items():
                for relaxed in (False, True):
                    p = make(relaxed=relaxed)
                    for kind, index in target:
                        p.model.Add((p.h[index] if kind == 'span' else p.vars[kind][index]) == 1)
                    key = f'{qid}/{m}/min-{label}' + ('-without-dedup' if relaxed else '')
                    r = p.solve('passages', OUT / 'models' / key, minimize=True)
                    retain(p, r, key, relaxed=relaxed)
                    pr['minimum_budgets'][label + ('_without_dedup' if relaxed else '')] = key
            for i, alternatives in enumerate(groups):
                p = make()
                p.model.Add(p.vars['groups'][i] == 1)
                key = f'{qid}/{m}/min-group-{i}'
                r = p.solve('passages', OUT / 'models' / key, minimize=True)
                retain(p, r, key)
                pr['required_group_minima'].append({'group': i, 'alternatives': alternatives, 'solution': key})
            dense = []
            for cid in ids:
                metrics = measure(e8, q, ss, mm, [cid])
                if metrics['recall_rel1'][0]:
                    dense.append({'candidate_id': cid, 'r2_units': metrics['recall_rel2'][0], 'r1_units': metrics['recall_rel1'][0],
                        'groups': metrics['required_facts_met'][0], 'positive_spans': len(metrics['full_positive_span_ids']),
                        'complete_span_ids': metrics['full_positive_span_ids'], 'locator': locators(by_id[cid])})
            pr['dense_candidates'] = sorted(dense, key=lambda x: (-x['r1_units'], -x['positive_spans'], -x['groups'], x['candidate_id']))[:10]
            if m != 'Union':
                pr['archived_loss_counts_positive'] = dict(Counter(s['methods'][m]['questions'][qid]['first_proven_loss_at20'] for s in ss if (s['relevance'] or 0) >= 1))
        write(OUT / 'oracle.json', results)  # Keep completed work if a later solve fails.
        print('Completed exact oracle problems for', qid, flush=True)
    results['status'] = 'COMPLETE'
    statuses = Counter(s['status'] for s in results['solutions'].values())
    results['solver_status_counts'] = dict(statuses)
    results['all_feasible_solutions_optimal'] = all(s['proven_optimal'] for s in results['solutions'].values() if s['status'] != 'INFEASIBLE')
    write(OUT / 'oracle.json', results)
    import importlib.metadata
    write(OUT / 'run-context.json', {'head_sha': os.environ['E9A_HEAD_SHA'], 'method_commit': __import__('prepare').METHOD,
        'run_url': os.environ['GITHUB_SERVER_URL'] + '/' + os.environ['GITHUB_REPOSITORY'] + '/actions/runs/' + os.environ['GITHUB_RUN_ID'],
        'python': sys.version, 'platform': platform.platform(), 'solver': importlib.metadata.version('ortools'),
        'solver_parameters': {'num_search_workers': 1, 'random_seed': 0, 'max_time_in_seconds': 180},
        'installed_packages': {d.metadata['Name']: d.version for d in importlib.metadata.distributions()}})
    from report import main as report
    report()


if __name__ == '__main__':
    main()

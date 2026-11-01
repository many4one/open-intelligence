"""Preregistered, offline E1 experiment. Does not embed documents or change production search.

Capture on one runner, then replay on that runner without loading an encoder. Gold labels
are read only by evaluation, never by the query planner. See eval/experiments/e1-v1.json.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import time
import unicodedata

from open_intelligence.cli_common import context
from open_intelligence.documents import service
from open_intelligence.documents.embeddings import Encoder, pack
from open_intelligence.documents.index import DocumentIndex, STOPWORDS, fts_query

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate_gold as ev
from compare_search import AUTHORITY, runtime_diagnostics
from gold_eval_ci import file_sha256, search_index_diagnostics

VARIANTS = ('A_original', 'A50_control', 'B_decomposition', 'C_surface', 'D_union')


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def key(hit):
    return hit['sha256'], hit['chunk_id']


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split()).casefold()


def terms(text):
    words = re.findall(r'[^\W_]+', unicodedata.normalize('NFC', text), flags=re.UNICODE)
    return [w for w in words if w.casefold() not in STOPWORDS] or words


def distinct_queries(original, extras):
    seen, out = {normalized(original)}, [original]
    for text in extras:
        text = ' '.join(text.split())
        if text and normalized(text) not in seen:
            fts_query(text, any_term=True)  # fail explicitly on unusable generated queries
            seen.add(normalized(text))
            out.append(text)
    return out


def query_plan(question: str, spec: dict) -> dict:
    """Only the question and preregistered rules enter this function; no corpus or labels."""
    fts_query(question, any_term=True)
    cfg = spec['decomposition']
    clauses = re.split(r'[.!?;:,]+|\b(?:und|oder|sowie|and|or)\b', question, flags=re.IGNORECASE)
    clauses = [terms(c) for c in clauses if re.search(r'\w', c)]
    decomposed = []
    for words in clauses:
        if len(clauses) == 1 and len(words) <= cfg['window_terms']:
            continue
        for start in range(0, len(words), cfg['window_stride']):
            window = words[start:start + cfg['window_terms']]
            if len(window) >= cfg['min_terms']:
                decomposed.append(' '.join(window))
            if start + cfg['window_terms'] >= len(words):
                break
    decomposed = distinct_queries(question, decomposed)[1:1 + cfg['max_extra_queries']]
    cfg = spec['surface_variants']
    words = terms(question)
    inflected = []
    for word in words:
        replacement = word
        for suffix, ending in cfg['inflection_suffixes'].items():
            if word.casefold().endswith(suffix) and len(word) - len(suffix) >= cfg['minimum_stem_chars']:
                replacement = word[:-len(suffix)] + ending
                break
        inflected.append(replacement)
    surface = distinct_queries(question, [' '.join(words), ' '.join(inflected)])[1:1 + cfg['max_extra_queries']]
    return {'A_original': [question], 'A50_control': [question],
            'B_decomposition': distinct_queries(question, decomposed),
            'C_surface': distinct_queries(question, surface),
            'D_union': distinct_queries(question, decomposed + surface)}


def candidates(queries: list[str], records: dict, budget: int | None, rrf_k: int) -> dict:
    """Fixed round-robin budget before RRF; exact source identity, never text deduplication."""
    streams = [records[digest(q)]['trace']['candidates'][channel]
               for q in dict.fromkeys(queries) for channel in ('bm25', 'cosine')]
    scores, hits, union = {}, {}, []
    for stream in streams:
        seen = set()
        for i, hit in enumerate(stream, 1):
            k = key(hit)
            if k in seen or hit['rank'] != i:
                raise ValueError('duplicate candidate or invalid source rank')
            seen.add(k)
            if k not in hits:
                union.append(k)
                hits[k] = hit
            scores[k] = scores.get(k, 0.0) + 1 / (rrf_k + hit['rank'])
    pool, seen = [], set()
    for rank in range(max(map(len, streams), default=0)):
        for stream in streams:
            if rank < len(stream):
                k = key(stream[rank])
                if k not in seen and (budget is None or len(pool) < budget):
                    pool.append(k)
                    seen.add(k)
    order = sorted(pool, key=lambda k: (-scores[k], *k))
    def records_for(keys):
        return [{'sha256': k[0], 'chunk_id': k[1]} for k in keys]
    return {'raw_union': records_for(union), 'pool': records_for(pool),
            'ranking': [{**h, 'rank': i, 'rrf': scores[key(h)]}
                        for i, h in enumerate(records_for(order), 1)]}


class QueryEncoder:
    def __init__(self, info, real=None, recorded=None):
        self.info, self.real, self.recorded = info, real, recorded
        self.vector = None
        self.seconds = 0.0
        self.calls = 0

    def encode_query(self, query):
        self.calls += 1
        started = time.perf_counter()
        self.vector = [float(x) for x in (self.real.encode_query(query) if self.real else self.recorded)]
        self.seconds = time.perf_counter() - started if self.real else 0.0
        if len(self.vector) != self.info['dimensions'] or not all(math.isfinite(x) for x in self.vector):
            raise ValueError('query vector has invalid dimensions or values')
        return self.vector


def capture_query(ctx, query, info, real=None, previous=None):
    encoder = QueryEncoder(info, real, previous['vector'] if previous else None)
    started = time.perf_counter()
    report = service.search(ctx, query, authority=AUTHORITY, mode='hybrid', limit=50,
                            encoder=encoder, diagnostics=True)
    seconds = time.perf_counter() - started
    if encoder.calls != 1:
        raise ValueError('expected one encoding per distinct query')
    trace = {**report['diagnostics'], 'coverage': report['coverage'], 'fts_expression': report['fts_expression']}
    entry = {'query': query, 'vector': encoder.vector,
             'vector_sha256': hashlib.sha256(pack(encoder.vector)).hexdigest(), 'trace': trace,
             'original_hybrid': [{'sha256': h['source_sha256'], 'chunk_id': h['chunk_id'], 'scores': h['scores']}
                                 for h in report['results']]}
    if entry['vector_sha256'] != trace['query_vector_sha256']:
        raise ValueError('recorded vector differs from the vector used by search')
    if previous:
        if entry != {k: v for k, v in previous.items() if k != 'cost'}:
            raise ValueError('replay differs: query vector, candidates, scores or coverage')
        entry['cost'] = previous['cost']
    else:
        entry['cost'] = {'encode_seconds': encoder.seconds, 'search_seconds': max(0.0, seconds - encoder.seconds)}
    return entry


def metrics(question, rows, ranked, pairs, cutoff):
    copied = copy.deepcopy(rows)
    position = {h['chunk_id']: i + 1 for i, h in enumerate(ranked)}
    for row in copied:
        row['ranks'] = {'e1': ev.span_ranks(row['chunk_runs'], position)}
    return ev.question_metrics(question, copied, list(position), pairs, 'e1', cutoff)


def found_pairs(rows, hits):
    ids = {h['chunk_id'] for h in hits}
    return sorted(r['span_id'] for r in rows if r['relevance'] is not None and r['relevance'] >= 1
                  and ids & {cid for run in r['chunk_runs'] for cid in run})


def check_capture(old, bindings, plans):
    expected = {digest(q) for variants in plans.values() for queries in variants.values() for q in queries}
    if (old.get('format') != 'e1-capture/v1' or old['bindings'] != bindings or old['plans'] != plans
            or set(old['queries']) != expected):
        raise ValueError('replay bindings, query plans or query set differ')


def evaluate(questions, spans, gold_spans, plans, queries, spec):
    output = {}
    pairs = ev.supersession(gold_spans)
    for q in questions:
        rows = [r for r in spans if q['id'] in r['question_ids']]
        output[q['id']] = {}
        for variant in VARIANTS:
            texts = plans[q['id']][variant]
            selected = candidates(texts, queries, spec['variants'][variant]['budget'], spec['rrf_k'])
            costs = {name: sum(queries[digest(t)]['cost'][name] for t in texts)
                     for name in ('encode_seconds', 'search_seconds')}
            result = {**selected, 'queries': texts, 'query_count': len(texts), 'cost': costs,
                      'pool_metrics': metrics(q, rows, selected['pool'], pairs, len(selected['pool'])),
                      'raw_union_metrics': metrics(q, rows, selected['raw_union'], pairs, len(selected['raw_union'])),
                      'final': {str(k): metrics(q, rows, selected['ranking'], pairs, k) for k in (10, 20)}}
            for stage, hits in [('pool', selected['pool']), ('raw_union', selected['raw_union']),
                                ('top10', selected['ranking'][:10]), ('top20', selected['ranking'][:20])]:
                result[stage + '_pairs'] = found_pairs(rows, hits)
            if variant == 'A_original':
                expected = queries[digest(q['question'])]['original_hybrid']
                if [key(h) for h in selected['ranking'][:50]] != [key(h) for h in expected]:
                    raise ValueError('A_original does not reproduce production hybrid ranking')
                if [round(h['rrf'], 6) for h in selected['ranking'][:50]] != [h['scores']['rrf'] for h in expected]:
                    raise ValueError('A_original RRF differs from production')
            else:
                for stage in ('pool', 'raw_union', 'top10', 'top20'):
                    baseline = set(output[q['id']]['A_original'][stage + '_pairs'])
                    own = set(result[stage + '_pairs'])
                    result[stage + '_changes_vs_original'] = {'gained': sorted(own - baseline), 'lost': sorted(baseline - own)}
            output[q['id']][variant] = result
    return output


def totals(data, variant, stage, metric):
    values = [per[variant][stage][metric] if stage not in ('10', '20') else per[variant]['final'][stage][metric]
              for per in data.values()]
    return [sum(x[i] for x in values) for i in (0, 1)]


def assess(data, spec):
    criteria, verdicts = spec['success'], {}
    def rate(pair):
        return pair[0] / pair[1] if pair[1] else 0.0
    original_cost = sum(sum(q['A_original']['cost'].values()) for q in data.values())
    for v in VARIANTS[2:]:
        gain = 100 * (rate(totals(data, v, 'pool_metrics', 'recall_rel2')) -
                      rate(totals(data, 'A50_control', 'pool_metrics', 'recall_rel2')))
        de3 = data.get('de-3')
        ratio = sum(sum(q[v]['cost'].values()) for q in data.values()) / original_cost if original_cost else None
        checks = {'pool_rel2_gain': gain >= criteria['minimum_pool_rel2_gain_percentage_points'],
                  'de3_pool_units': bool(de3 and de3[v]['pool_metrics']['recall_rel2'][0] -
                                        de3['A50_control']['pool_metrics']['recall_rel2'][0] >= criteria['minimum_de3_new_pool_rel2_units']),
                  'de3_required20': bool(de3 and de3[v]['final']['20']['required_facts_met'][0] -
                                        de3['A_original']['final']['20']['required_facts_met'][0] >= criteria['minimum_de3_required_fact_gain_at20_vs_A_original']),
                  'no_question_rel2_loss': all(q[v]['final']['20']['recall_rel2'][0] >= q['A_original']['final']['20']['recall_rel2'][0] for q in data.values()),
                  'no_aggregate_loss': all(totals(data, v, '20', m)[0] >= totals(data, 'A_original', '20', m)[0]
                                           for m in ('recall_rel1', 'required_facts_met')),
                  'query_budget': all(q[v]['query_count'] <= criteria['maximum_queries_including_original'] for q in data.values()),
                  'cost_budget': ratio is not None and ratio <= criteria['maximum_query_cost_ratio_vs_A_original']}
        verdicts[v] = {'meets_all': all(checks.values()), 'checks': checks, 'pool_gain_pp': gain, 'cost_ratio': ratio}
    return verdicts


def render(result):
    data = result['evaluation']
    lines = ['# E1 candidate experiment', '', 'Development sample: three questions; not independent validation.', '',
             'Pool@50 is the selected global budget BEFORE RRF. A_original is uncapped (up to 100); A50_control isolates that budget change. Raw union is an oracle ceiling, not a fixed-budget improvement.', '',
             '| variant | pool rel2 | pool rel>=1 | raw union rel2 | rel>=1 @10 | rel>=1 @20 | rel2 @10 | rel2 @20 | required @10 | required @20 |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    pairs = [('pool_metrics','recall_rel2'),('pool_metrics','recall_rel1'),('raw_union_metrics','recall_rel2'),
             ('10','recall_rel1'),('20','recall_rel1'),('10','recall_rel2'),('20','recall_rel2'),
             ('10','required_facts_met'),('20','required_facts_met')]
    f = lambda pair: f'{pair[0]}/{pair[1]}'
    for v in VARIANTS:
        lines.append('| '+v+' | '+' | '.join(f(totals(data,v,s,m)) for s,m in pairs)+' |')
    lines += ['', '## Per question', '', '| question | variant | queries | raw/selected size | pool rel2 | pool rel>=1 | rel>=1 @10/@20 | rel2 @10/@20 | required @10/@20 | encode/search seconds |',
              '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for q, per in data.items():
        for v, d in per.items():
            finals = [' / '.join(f(d['final'][k][m]) for k in ('10','20')) for m in ('recall_rel1','recall_rel2','required_facts_met')]
            lines.append(f"| {q} | {v} | {d['query_count']} | {len(d['raw_union'])}/{len(d['pool'])} | "
                         f"{f(d['pool_metrics']['recall_rel2'])} | {f(d['pool_metrics']['recall_rel1'])} | " + ' | '.join(finals) +
                         f" | {d['cost']['encode_seconds']:.3f}/{d['cost']['search_seconds']:.3f} |")
    lines += ['', '## Preregistered success checks', '', '```json', json.dumps(result['verdicts'],indent=2), '```', '',
              '## Query plans and gained/lost relevant span-question pairs', '']
    for q, per in data.items():
        for v,d in per.items():
            lines += [f'### {q} — {v}', '', *[f'- {t}' for t in d['queries']], '']
            for stage in ('raw_union','pool','top10','top20'):
                if stage+'_changes_vs_original' in d:
                    delta=d[stage+'_changes_vs_original']
                    lines.append(f"{stage}: gained {', '.join(delta['gained']) or 'none'}; lost {', '.join(delta['lost']) or 'none'}.")
            lines.append('')
    return '\n'.join(lines)+'\n'


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--store',type=Path,required=True)
    p.add_argument('--spec',type=Path,default=Path('eval/experiments/e1-v1.json'))
    p.add_argument('--gold',type=Path,default=Path('eval/gold/v1'))
    p.add_argument('--reference',type=Path,required=True,help='verified gold-evaluation artifact directory')
    p.add_argument('--model-dir')
    p.add_argument('--replay',type=Path)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args(argv)
    if not args.replay and not args.model_dir:
        p.error('capture requires --model-dir')
    spec=json.loads(args.spec.read_text()); questions_path=args.gold/'questions.json'
    questions=json.loads(questions_path.read_text())['questions']
    # Planning precedes reading any gold spans or previously measured target passages.
    plans={q['id']:query_plan(q['question'],spec) for q in questions}
    if (spec['source_depth'],spec['rrf_k'],spec['candidate_budget']) != (service.CANDIDATES,service.RRF_K,50):
        raise ValueError('preregistered parameters differ from search')
    ctx=context(args.store,None); index=DocumentIndex(ctx.directory,scope=ctx.scope)
    bindings={'spec_sha256':file_sha256(args.spec),'questions_sha256':file_sha256(questions_path),
              'reference_sha256':file_sha256(args.reference/'run-1/results.json'),
              'implementation_sha256':file_sha256(Path(__file__)), 'index_file_sha256':file_sha256(index.path),
              'index':search_index_diagnostics(index.path)}
    ref=json.loads((args.reference/'run-1/results.json').read_text())
    problems=ev.validate(args.gold)+ev.manifest_problems(args.gold)+ev.report_problems(
        args.gold,ev.load_jsonl(args.reference/'verification.jsonl'),json.loads((args.reference/'pdfs.json').read_text()),ref)
    if problems:
        raise ValueError('; '.join(problems))
    gold_spans=ev.evaluation_set(args.gold)[0]
    # Reject any reference mapping to chunks not present in this exact index.
    docs={d['doc_id']:d['text_original']['sha256'] for d in json.loads((args.gold/'documents.json').read_text())['documents']}
    indexed={doc:{c['chunk_id'] for c in index.chunks(sha)} for doc,sha in docs.items()}
    if any(cid not in indexed[r['doc_id']] for r in ref['spans'] for run in r['chunk_runs'] for cid in run):
        raise ValueError('reference chunks differ from the current index')
    old=json.loads(args.replay.read_text()) if args.replay else None
    if old:
        check_capture(old,bindings,plans)
    real=None if old else Encoder(args.model_dir,device='cpu')
    if old:
        import torch  # runtime identity only; replay never constructs or calls a model
    runtime=runtime_diagnostics()
    if old and old['runtime'] != runtime:
        raise ValueError('replay runtime differs from capture')
    info=old['model'] if old else real.info
    queries={}
    for variants in plans.values():
        for texts in variants.values():
            for query in texts:
                qkey=digest(query)
                if qkey not in queries:
                    queries[qkey]=capture_query(ctx,query,info,real,old['queries'][qkey] if old else None)
    if bindings['index_file_sha256']!=file_sha256(index.path) or bindings['index']!=search_index_diagnostics(index.path):
        raise ValueError('index changed during the experiment')
    capture={'format':'e1-capture/v1','bindings':bindings,'plans':plans,'model':info,
             'runtime':runtime,'queries':queries}
    evaluation=evaluate(questions,ref['spans'],gold_spans,plans,queries,spec)
    result={'bindings':bindings,'evaluation':evaluation,'verdicts':assess(evaluation,spec)}
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/'capture.json').write_text(json.dumps(capture,ensure_ascii=False,indent=1))
    (args.out/'results.json').write_text(json.dumps(result,ensure_ascii=False,indent=1))
    (args.out/'report.md').write_text(render(result))
    print(json.dumps({'unique_queries':len(queries),'verdicts':result['verdicts']}))
    return 0


if __name__=='__main__':
    raise SystemExit(main())

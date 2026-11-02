"""Evaluate saved Gold associations; never extract or rechunk."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from common import write
ROOT = Path(__file__).resolve().parents[3]
OLD = ROOT / 'experiments/opensearch/results'
sys.path.insert(0, str(ROOT/'scripts'))
import evaluate_gold as gold

KEYS = ('recall_rel2', 'recall_rel1', 'required_facts_met')

def evaluate(question, rows, hits, spans):
    positions = {h['chunk_id']: h['rank'] for h in hits}
    qrows = [{**r, 'ranks': {'words-any': gold.span_ranks(r['chunk_runs'], positions)}}
             for r in rows if question['id'] in r['question_ids']]
    metrics = {}
    for k in (20, 50):
        m = gold.question_metrics(question, qrows, list(positions), gold.supersession(spans), 'words-any', k)
        metrics[str(k)] = {key: m[key] for key in KEYS}
        metrics[str(k)]['conservative'] = {key: m['conservative'][key] for key in KEYS}
    return metrics

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--results', type=Path, required=True)
    p.add_argument('--gold', type=Path, required=True)
    args = p.parse_args(); out = args.results
    assert hashlib.sha256((OLD/'comparison.json').read_bytes()).hexdigest() == '33fdcca468d7d166f366afdfca56c129353e129c8eea9f15cfd35a9a4c3b2ea1'
    assert hashlib.sha256((OLD/'rankings.json').read_bytes()).hexdigest() == '8cc8d874e05666ef3268184a13a08b6b623e53a6b379e369e0646f56b7a97377'
    assert hashlib.sha256((args.gold/'MANIFEST.sha256').read_bytes()).hexdigest() == '57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
    assert not gold.validate(args.gold) and not gold.manifest_problems(args.gold)
    spans, basis, confirmed = gold.evaluation_set(args.gold)
    assert len(spans) == len(confirmed) == 96 and basis == 'gold (owner-adjudicated)'
    old, old_ranks = json.load(open(OLD/'comparison.json')), json.load(open(OLD/'rankings.json'))
    rows = old['relevant_spans']
    assert {r['span_id'] for r in rows} <= confirmed
    sql, osdata = json.load(open(out/'e6-sqlite.json')), json.load(open(out/'e6-opensearch.json'))
    assert sql['status'] == osdata['status'] == 'PASS'
    rankings = {'A': sql['rankings'], **osdata['rankings']}
    full = {'A': sql['full_rankings'], **osdata['full_rankings']}
    documents = {'A': sql['documents'], **osdata['documents']}
    questions = json.load(open(args.gold/'questions.json'))['questions']
    doc_shas = {d['doc_id']: d['text_original']['sha256'] for d in json.load(open(args.gold/'documents.json'))['documents']}
    metrics, docmetrics, per_span, changes = {}, {}, [], {}
    for q in questions:
        qid = q['id']; metrics[qid], docmetrics[qid] = {}, {}
        relevant_docs = {doc_shas[r['doc_id']] for r in rows if qid in r['question_ids']}
        for method in 'ABCD':
            hits = rankings[method][qid]
            assert len(hits) <= 50 and len({h['chunk_id'] for h in hits}) == len(hits)
            metrics[qid][method] = evaluate(q, rows, hits, spans)
            docs = documents[method][qid]
            docmetrics[qid][method] = {'relevant_document_sha256': sorted(relevant_docs),
                'returned_distinct_documents': len(docs), 'distinct_documents_in_passages': {
                    str(k): len({h['sha256'] for h in hits[:k]}) for k in (20, 50)},
                'top': {str(k): {'relevant_sha256': [h['sha256'] for h in docs[:k] if h['sha256'] in relevant_docs],
                                'recall': [sum(h['sha256'] in relevant_docs for h in docs[:k]), len(relevant_docs)],
                                'distinct_documents': len(docs[:k])} for k in (10,20,50)}}
        for method, engine, mode in [('A','sqlite','words-any'), ('B','opensearch','bm25')]:
            assert [h['chunk_id'] for h in rankings[method][qid]] == [h['chunk_id'] for h in old_ranks[engine][qid][mode]], (qid,method,'rankings differ')
            for k in ('20','50'):
                for key in KEYS:
                    assert metrics[qid][method][k][key] == old['metrics'][qid][engine][mode][k][key], (qid,method,k,key)
        for r in rows:
            if qid not in r['question_ids']: continue
            entry = {k: r[k] for k in ('span_id','fact_id','unit_id','relevance','doc_id','chunk_runs','ambiguous')}
            entry.update(question=qid, methods={})
            for method in 'ABCD':
                ranks = gold.span_ranks(r['chunk_runs'], {h['chunk_id']: h['rank'] for h in rankings[method][qid]})
                fullrank = gold.span_ranks(r['chunk_runs'], {h['chunk_id']: h['rank'] for h in full[method][qid]})
                docrank = next((h['rank'] for h in documents[method][qid] if h['sha256'] == doc_shas[r['doc_id']]), None)
                entry['methods'][method] = {'passage_top50': ranks, 'passage_full_measured': fullrank,
                    'document_rank': docrank, 'theoretically_in_document_top20': docrank is not None and docrank <= 20,
                    'actually_output_at20': ranks['lenient'] is not None and ranks['lenient'] <= 20}
            per_span.append(entry)
        changes[qid] = {}
        for method in 'ACD':
            def found(m):
                return {r['unit_id'] for r in per_span if r['question']==qid and r['methods'][m]['actually_output_at20']}
            changes[qid][method] = {'new_units_at20': sorted(found(method)-found('B')),
                                    'lost_units_at20': sorted(found('B')-found(method))}
    success = {method: any(metrics['de-3'][method]['20'][key][0] > metrics['de-3']['B']['20'][key][0]
                          for key in ('recall_rel2','required_facts_met')) and
               all(metrics[q][method]['20'][key][0] >= metrics[q]['B']['20'][key][0]
                   for q in ('de-1','de-4') for key in ('recall_rel2','required_facts_met')) for method in 'CD'}
    result = {'status': 'PASS', 'gold_spans': 96, 'gold_basis': basis, 'baseline_reproduced': True,
              'metrics': metrics, 'document_metrics': docmetrics, 'relevant_spans': per_span,
              'changes_at20_vs_B': changes, 'candidate_for_further_study': success,
              'limits': ['Three known development questions; no general quality or production claim.',
                         'Full-document availability is theoretical, never passage recall.',
                         'D reads up to 1000 local candidates but outputs at most 50 passages.',
                         'No exact page text reconstructed; document arrays retain chunk overlap and omissions.',
                         'One request per query; caches and cumulative JVM/container peaks limit resource attribution.']}
    write(out/'comparison.json', result)
    write(out/'rankings.json', {'output_top50': rankings, 'full_measured': full, 'documents': documents,
                              'D_local': osdata['local_rankings']})
    lines = ['# E6 Volltextvergleich', '', 'A/B reproduzieren #73: Top-50 und Zielmetriken identisch.', '',
        '| Frage | Methode | R2@20 | R≥1@20 | R2@50 | R≥1@50 | Pflichtfakten@20 |',
        '| --- | --- | --- | --- | --- | --- | --- |']
    fmt = lambda a: str(a[0])+'/'+str(a[1])
    for qid, per in metrics.items():
        for m, cut in per.items():
            lines.append('| '+' | '.join([qid,m,fmt(cut['20']['recall_rel2']),fmt(cut['20']['recall_rel1']),
                         fmt(cut['50']['recall_rel2']),fmt(cut['50']['recall_rel1']),fmt(cut['20']['required_facts_met'])])+' |')
    lines += ['', 'Kandidat für weitere Untersuchung nach registriertem Kriterium: '+json.dumps(success), '',
              'Dokumentmetriken und jede Goldstelle: comparison.json. Vollständige Ranglisten: rankings.json.', '',
              'Nur drei bekannte Entwicklungsfragen; keine Produktionsfreigabe.']
    (out/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    write(out/'status.json', {'status':'PASS','reason':'All four registered methods completed; A/B baseline reproduced'})
    print('\n'.join(lines))

if __name__ == '__main__':
    main()

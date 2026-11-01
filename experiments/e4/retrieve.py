"""Registered E4 retrieval. Reads admitted SQLite and frozen queries, never gold labels."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import resource
import sqlite3
import sys
import time

from preflight import ROOT, check, digest

sys.path.insert(0, str(ROOT / 'src'))
from open_intelligence.documents.embeddings import pack, similarities
from open_intelligence.documents.index import fts_query


def write(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')


def documents(seed):
    if len(seed) != 50 or [r['rank'] for r in seed] != list(range(1, 51)):
        raise ValueError('E4 requires the complete recorded hybrid top-50')
    if len({r['chunk_id'] for r in seed}) != 50:
        raise ValueError('duplicate seed chunks')
    grouped = {}
    for hit in seed:
        entry = grouped.setdefault(hit['sha256'], {'sha256': hit['sha256'], 'best_seed_rank': hit['rank'], 'seed_hits': 0})
        entry['best_seed_rank'] = min(entry['best_seed_rank'], hit['rank'])
        entry['seed_hits'] += 1
    for entry in grouped.values():
        entry['document_score'] = 61 / (60 + entry['best_seed_rank'])
    ranked = sorted(grouped.values(), key=lambda d: (-d['document_score'], d['sha256']))
    for n, d in enumerate(ranked, 1):
        d['document_rank'] = n
    return ranked


def passage_scores(rows, lexical, cosine, doc_rankings):
    """The one registered formula; all rows from all candidate documents participate."""
    by_id = {r['id']: r for r in rows}
    docs = {d['sha256']: d for d in doc_rankings}
    if len(by_id) != len(rows) or len(cosine) != len(rows) or len(lexical) != len({r[0] for r in lexical}):
        raise ValueError('incomplete or duplicated channel data')
    if set(by_id) != set(cosine) or any(rid not in by_id for rid, _ in lexical):
        raise ValueError('channel contains a missing or foreign row')
    lexical = sorted(lexical, key=lambda v: (v[1], by_id[v[0]]['sha256'], by_id[v[0]]['sequence'], by_id[v[0]]['chunk_id']))
    lex = {rid: (n, score) for n, (rid, score) in enumerate(lexical, 1)}
    sem = {rid: n for n, (rid, score) in enumerate(sorted(cosine.items(), key=lambda v: (-v[1], v[0])), 1)}
    ranked = []
    for row in rows:
        rid = row['id']
        document = docs[row['sha256']]
        lr = lex[rid][0] if rid in lex else None
        sr = sem[rid]
        passage = (61 / 2) * ((1 / (60 + lr) if lr else 0) + 1 / (60 + sr))
        score = 0.20 * document['document_score'] + 0.80 * passage
        ranked.append({'chunk_id': row['chunk_id'], 'sha256': row['sha256'], 'sequence': row['sequence'],
            'document_rank': document['document_rank'], 'document_score': document['document_score'],
            'lexical_rank': lr, 'semantic_rank': sr, 'bm25': lex[rid][1] if lr else None,
            'cosine': cosine[rid], 'passage_score': passage, 'score': score})
    ranked.sort(key=lambda r: (-r['score'], r['sha256'], r['sequence'], r['chunk_id']))
    for n, row in enumerate(ranked, 1):
        row['rank'] = n
    return ranked


def retrieve(db, seed, question, query):
    started = time.perf_counter()
    doc_rankings = documents(seed)
    shas = [d['sha256'] for d in doc_rankings]
    placeholders = ','.join('?' for _ in shas)
    # Exactly one application-level read of each selected chunk's text and vector.
    rows = [dict(r) for r in db.execute('SELECT c.id,c.chunk_id,c.sha256,c.sequence,c.text,c.heading_path,e.vector '
        'FROM chunks c JOIN embeddings e ON e.chunk=c.id WHERE c.sha256 IN (' + placeholders + ') ORDER BY c.id', shas)]
    if any(h['chunk_id'] not in {r['chunk_id'] for r in rows} for h in seed):
        raise ValueError('a seed chunk is missing from its full-document pool')
    if {r['sha256'] for r in rows} != set(shas):
        raise ValueError('candidate document omitted')
    count_by_doc = Counter(r['sha256'] for r in rows)
    text_chars = sum(len(r['text']) + len(r['heading_path']) for r in rows)
    text_bytes = sum(len(r['text'].encode()) + len(r['heading_path'].encode()) for r in rows)
    vector_bytes = sum(len(r['vector']) for r in rows)
    for d in doc_rankings:
        d['chunks_read'] = count_by_doc[d['sha256']]
    expression = fts_query(question, any_term=True)
    lexical = [(r[0], r[1]) for r in db.execute(
        'SELECT c.id,bm25(chunks_fts,1.0,0.5) FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.rowid '
        'WHERE chunks_fts MATCH ? AND c.sha256 IN (' + placeholders + ')', [expression, *shas])]
    values = similarities(query, [r['vector'] for r in rows])
    cosine = {r['id']: float(value) for r, value in zip(rows, values)}
    ranked = passage_scores(rows, lexical, cosine, doc_rankings)
    if len(ranked) < 20 or len({r['chunk_id'] for r in ranked}) != len(rows):
        raise ValueError('incomplete passage ranking')
    elapsed = time.perf_counter() - started
    output_counts = Counter(r['sha256'] for r in ranked[:20])
    for d in doc_rankings:
        d['output_chunks'] = output_counts[d['sha256']]
    return {'documents': doc_rankings, 'passages': ranked, 'top20': ranked[:20], 'fts_expression': expression,
        'budget': {'seed_ranking_records': 50, 'seed_text_reads': 0, 'candidate_documents': len(shas),
                   'chunk_text_reads': len(rows), 'vector_reads': len(rows), 'text_characters': text_chars,
                   'text_utf8_bytes': text_bytes, 'vector_bytes': vector_bytes,
                   'additional_chunk_text_reads_beyond_seed': len(rows) - 50, 'fts_matching_rows': len(lexical),
                   'output_chunks': 20, 'wall_seconds': elapsed,
                   'peak_process_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--index', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    admitted = check(args.index)
    if admitted['status'] != 'READY':
        write(args.out / 'status.json', admitted)
        raise SystemExit(2)
    params = json.loads(Path(__file__).with_name('parameters.json').read_text())
    query_path = ROOT / 'experiments/opensearch/quality_queries_frozen.json'
    queries = json.loads(query_path.read_text())
    import struct
    for q in queries['queries'].values():
        blob = bytes.fromhex(q['float32_le_hex'])
        q['vector'] = list(struct.unpack('<' + 'f' * queries['model']['dimensions'], blob))
        if pack(q['vector']) != blob or hashlib.sha256(blob).hexdigest() != q['sha256']:
            raise ValueError('query bytes would change in the existing cosine implementation')
    seeds = json.loads((ROOT / 'experiments/opensearch/results/rankings.json').read_text())['sqlite']
    report = {'status': 'FAIL', 'method_commit': '2f64f06c48d475f8c563a9d10d116d359f316742',
        'parameters_sha256': digest(Path(__file__).with_name('parameters.json')), 'queries_sha256': digest(query_path),
        'index_sha256': admitted['index_sha256'], 'query_profile_digest': queries['profile_digest'], 'queries': {},
        'runtime': {'python': sys.version, 'sqlite': sqlite3.sqlite_version,
                    'numpy_available': importlib.util.find_spec('numpy') is not None},
        'validation': admitted, 'model_calls': 0, 'document_embeddings_computed': 0}
    args.out.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(args.index.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        for qid in params['questions']:
            q = queries['queries'][qid]
            report['queries'][qid] = {'query_vector_sha256': q['sha256'], **retrieve(db, seeds[qid]['hybrid'], q['question'], q['vector'])}
            print(json.dumps({'question': qid, 'budget': report['queries'][qid]['budget']}))
    if digest(args.index) != admitted['index_sha256']:
        raise ValueError('source index changed during retrieval')
    report.update(status='PASS', source_unchanged=True)
    write(args.out / 'retrieval.json', report)
    write(args.out / 'rankings.json', {qid: q['top20'] for qid, q in report['queries'].items()})
    write(args.out / 'technical-checks.json', {'status': 'PASS', 'all_documents_considered': True,
        'no_document_count_cutoff': True, 'exactly_twenty_distinct_final_chunks_per_question': True,
        'gold_labels_loaded_by_retrieval': False, 'retrieval_sha256_before_gold_evaluation': digest(args.out / 'retrieval.json')})


if __name__ == '__main__':
    main()

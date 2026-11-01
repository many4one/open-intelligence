"""Unchanged authorized SQLite search with the exact frozen query vectors."""
import argparse
import hashlib
from pathlib import Path
import time

from quality_common import FrozenEncoder, load_queries, parameters, write_json, sha256
from open_intelligence.cli_common import context
from open_intelligence.documents import service
from open_intelligence.documents.embeddings import pack
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority

AUTHORITY = OperatorAuthority('opensearch-quality', 'open-source-research',
                              frozenset({Operation.READ, Operation.REFERENCE}), 'evaluation')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--store', required=True, type=Path)
    p.add_argument('--queries', required=True)
    p.add_argument('--out', required=True)
    args = p.parse_args()
    path = args.store / 'documents.sqlite3'
    data = load_queries(args.queries, path)
    encoder = FrozenEncoder(data)
    if (service.CANDIDATES, service.RRF_K, service.SCAN_LIMIT) != (50, 60, 2000):
        raise ValueError('production parameters differ from the precommitted comparison')
    before = sha256(path)
    ctx = context(args.store, None)
    out = {'status': 'FAIL', 'model': data['model'], 'rankings': {}, 'diagnostics': {}, 'latency': {},
           'query_vectors': {}, 'document_embeddings_computed': 0}
    try:
        for qid, q in data['queries'].items():
            out['rankings'][qid], out['diagnostics'][qid], out['latency'][qid] = {}, {}, {}
            digest = hashlib.sha256(pack(encoder.encode_query(q['question']))).hexdigest()
            if digest != q['sha256']:
                raise ValueError('SQLite would receive different query bytes')
            out['query_vectors'][qid] = digest
            for name, options in [('words-all', {'mode': 'words', 'match': 'all'}),
                                  ('words-any', {'mode': 'words', 'match': 'any'}),
                                  ('semantic', {'mode': 'semantic'}), ('hybrid', {'mode': 'hybrid'})]:
                start = time.monotonic()
                report = service.search(ctx, q['question'], authority=AUTHORITY, limit=50,
                                        encoder=encoder, diagnostics=True, **options)
                out['latency'][qid][name] = {'wall_ms': (time.monotonic() - start) * 1000}
                c = report['coverage']
                if (c['withheld_results'] or c['scan_limit_reached'] or c.get('chunks_without_vectors') or
                        c.get('indexes_without_vectors_of_this_model')):
                    raise ValueError('SQLite coverage/authorization incomplete: ' + str(c))
                if name in ('semantic', 'hybrid') and report['diagnostics']['query_vector_sha256'] != q['sha256']:
                    raise ValueError('production search consumed different query bytes')
                out['rankings'][qid][name] = [{'rank': r['rank'], 'chunk_id': r['chunk_id'],
                    'sha256': r['source_sha256'], 'score': r['score'], 'scores': r['scores']} for r in report['results']]
                if name in ('semantic', 'hybrid') and len(report['results']) != 50:
                    raise ValueError('incomplete SQLite semantic/hybrid results')
                out['diagnostics'][qid][name] = report['diagnostics']
        if sha256(path) != before:
            raise ValueError('SQLite search changed the frozen index')
        out['source_sha256_before_after'] = before
        out['status'] = 'PASS'
    finally:
        write_json(args.out, out)
        print({'sqlite_quality': out['status'], 'latency': out['latency']})


if __name__ == '__main__':
    main()

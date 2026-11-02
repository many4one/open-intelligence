"""No encoder, extraction, or document modification."""
import argparse
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import write, documents
from import_chunks import sha256
from quality_sqlite import AUTHORITY
from open_intelligence.cli_common import context
from open_intelligence.documents import service
from open_intelligence.documents.index import DocumentIndex

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--store', required=True, type=Path)
    p.add_argument('--questions', required=True)
    p.add_argument('--out', required=True)
    args = p.parse_args()
    ctx = context(args.store, None)
    assert ctx.scope == 'public'
    path = args.store / 'documents.sqlite3'
    before = sha256(path)
    result = {'rankings': {}, 'full_rankings': {}, 'documents': {}, 'latency': {}}
    for q in json.load(open(args.questions))['questions']:
        qid = q['id']
        start = time.monotonic()
        report = service.search(ctx, q['question'], authority=AUTHORITY, limit=50,
                                mode='words', match='any', diagnostics=True)
        elapsed = (time.monotonic()-start)*1000
        assert not report['coverage']['withheld_results'] and not report['coverage']['scan_limit_reached']
        hits = [{'rank': h['rank'], 'chunk_id': h['chunk_id'], 'sha256': h['source_sha256'],
                 'score': h['score']} for h in report['results']]
        start = time.monotonic()
        all_hits = DocumentIndex(ctx.directory, scope=ctx.scope).search(report['fts_expression'], limit=4451)
        all_hits.sort(key=lambda h: (h.score, h.sha256, h.chunk_id))
        full = [{'rank': i, 'chunk_id': h.chunk_id, 'sha256': h.sha256, 'score': -h.score}
                for i, h in enumerate(all_hits, 1)]
        assert [h['chunk_id'] for h in full[:50]] == [h['chunk_id'] for h in hits]
        result['rankings'][qid], result['full_rankings'][qid] = hits, full
        result['documents'][qid] = documents(full)
        result['latency'][qid] = {'search_wall_ms': elapsed, 'diagnostic_wall_ms': (time.monotonic()-start)*1000,
            'diagnostics': report['diagnostics'], 'coverage': report['coverage'], 'fts_expression': report['fts_expression'],
            'full_matching_rows': len(full)}
    assert sha256(path) == before
    result.update(status='PASS', source_sha256_before_after=before)
    write(args.out, result)

if __name__ == '__main__':
    main()

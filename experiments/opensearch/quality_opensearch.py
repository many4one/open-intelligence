"""Actions internal-network client: complete anchored import and three fixed searches."""
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from import_chunks import Client, read_chunks, record_from_row, sha256, verify_roundtrip
from quality_common import load_queries, parameters, write_json, vector_bytes
from smoke_test import PIPELINE
from open_intelligence.evaluation.comparable import coverage

OUT = Path('/results')
INDEX = 'poc-quality'


def import_all(client, path):
    start = time.monotonic()
    report, first = read_chunks(path, data_kind='public-baseline', limit=1)
    identity = first[0]['embedding_profile']
    expected = coverage(path)
    if not expected['complete']:
        raise ValueError('full vector coverage failed')
    mapping = json.loads(Path(__file__).with_name('index_mapping.json').read_text())
    mapping['mappings']['properties']['vector']['dimension'] = identity['dimensions']
    mapping['mappings']['_meta'] = {'profile_digest': identity['profile_digest'], 'source_sha256': report['source_sha256']}
    client.request('PUT', '/' + INDEX, mapping)  # existing index is refused, as in step 1
    count, originals, source_vectors, restored_vectors = 0, set(), hashlib.sha256(), hashlib.sha256()
    with sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        cursor = db.execute('SELECT c.*,e.vector FROM chunks c JOIN embeddings e ON c.id=e.chunk ORDER BY c.chunk_id')
        while batch := cursor.fetchmany(parameters()['batch_size']):
            docs = [record_from_row(db, r, identity, 'public-baseline', ('dip', 'lda', 'neuris')) for r in batch]
            payload = ''.join(json.dumps({'index': {'_index': INDEX, '_id': d['chunk_id']}}) + '\n' +
                              json.dumps(d, allow_nan=False) + '\n' for d in docs)
            bulk = client.request('POST', '/_bulk', payload, ndjson=True)
            if bulk.get('errors') or len(bulk['items']) != len(docs):
                raise ValueError('full-corpus bulk import failed')
            restored = client.request('POST', '/' + INDEX + '/_mget', {'ids': [d['chunk_id'] for d in docs]})['docs']
            if len(restored) != len(docs):
                raise ValueError('incomplete verification batch')
            for d, r in zip(docs, restored):
                if not r.get('found') or r['_id'] != d['chunk_id']:
                    raise ValueError('missing or changed chunk ID')
                verify_roundtrip(d, r['_source'], identity['dimensions'])
                source_vectors.update(d['chunk_id'].encode() + b'\0' + vector_bytes(d['vector']))
                restored_vectors.update(d['chunk_id'].encode() + b'\0' + vector_bytes(r['_source']['vector']))
                originals.add(d['sha256'])
                count += 1
    client.request('POST', '/' + INDEX + '/_refresh')
    health = client.request('GET', '/_cluster/health/' + INDEX + '?wait_for_status=green&timeout=60s')
    if health['status'] != 'green' or health['number_of_nodes'] != 1:
        raise ValueError('full index not healthy')
    actual_count = client.request('GET', '/' + INDEX + '/_count')['count']
    digest = source_vectors.hexdigest()
    if (count != actual_count or count != expected['chunks'] or digest != expected['vectors_digest'] or
            digest != restored_vectors.hexdigest() or sha256(path) != report['source_sha256']):
        raise ValueError('full coverage, vector identity or source-file identity failed')
    report.update(chunks=count, documents=len(originals), selection='ALL anchored chunks',
                  vectors_sha256=digest, restored_vectors_sha256=restored_vectors.hexdigest(),
                  count_api=actual_count, all_fields_roundtrip=True, source_unchanged=True,
                  seconds_including_validation_indexing_and_roundtrip=time.monotonic() - start)
    return report


def compact_hits(response):
    if response.get('timed_out') or response['_shards']['failed']:
        raise ValueError('OpenSearch query incomplete')
    hits = response['hits']['hits']
    if len({h['_id'] for h in hits}) != len(hits):
        raise ValueError('duplicate results')
    return [{'rank': n, 'chunk_id': h['_id'], 'sha256': h['_source']['sha256'], 'score': h['_score'],
             'scores': {'opensearch': h['_score']}} for n, h in enumerate(hits, 1)]


def main():
    out = {'status': 'FAIL', 'rankings': {}, 'candidates': {}, 'latency': {}, 'query_vectors': {}}
    try:
        client = Client()
        if client.request('GET', '/')['version']['number'] != parameters()['opensearch']['version']:
            raise ValueError('wrong OpenSearch version')
        path = '/input/qwen-index.sqlite3'
        queries = load_queries('/input/queries.json', path)
        out['import'] = import_all(client, path)
        client.request('PUT', '/_search/pipeline/poc-rrf', PIPELINE)
        out['pipeline'] = client.request('GET', '/_search/pipeline/poc-rrf')
        out['mapping'] = client.request('GET', '/' + INDEX + '/_mapping')
        out['settings'] = client.request('GET', '/' + INDEX + '/_settings?include_defaults=true')
        for qid, q in queries['queries'].items():
            out['rankings'][qid], out['latency'][qid] = {}, {}
            out['query_vectors'][qid] = hashlib.sha256(vector_bytes(q['vector'])).hexdigest()
            if out['query_vectors'][qid] != q['sha256']:
                raise ValueError('OpenSearch query bytes differ')
            lexical = {'multi_match': {'query': q['question'], 'fields': ['text', 'heading_path']}}
            semantic = {'knn': {'vector': {'vector': q['vector'], 'k': 50}}}
            for mode, clause in [('bm25', lexical), ('knn', semantic), ('hybrid', {'hybrid': {
                    'pagination_depth': 50, 'queries': [lexical, semantic]}})]:
                body = {'size': 50, 'track_total_hits': True, 'query': clause,
                        '_source': ['chunk_id', 'sha256', 'scope', 'data_kind']}
                start = time.monotonic()
                response = client.request('POST', '/' + INDEX + '/_search' +
                                          ('?search_pipeline=poc-rrf' if mode == 'hybrid' else ''), body)
                wall = time.monotonic() - start
                hits = compact_hits(response)
                if mode != 'bm25' and len(hits) != min(50, out['import']['chunks']):
                    raise ValueError('incomplete OpenSearch vector/hybrid result list')
                if any(h['_source']['scope'] != 'public' or h['_source']['data_kind'] != 'public-baseline'
                       for h in response['hits']['hits']):
                    raise ValueError('unadmitted search result')
                out['rankings'][qid][mode] = hits
                out['latency'][qid][mode] = {'wall_ms': wall * 1000, 'server_took_ms': response['took'],
                                            'total_hits': response['hits']['total']}
                write_json(OUT / ('request-' + qid + '-' + mode + '.json'), body)
            out['candidates'][qid] = {k: out['rankings'][qid][k] for k in ('bm25', 'knn')}
        out['stats'] = client.request('GET', '/' + INDEX + '/_stats/store,docs')
        out['nodes'] = client.request('GET', '/_nodes/stats/jvm,process')
        out['client_peak_cgroup_bytes'] = int(Path('/sys/fs/cgroup/memory.peak').read_text())
        out['status'] = 'PASS'
    finally:
        write_json(OUT / 'opensearch-quality.json', out)
        print(json.dumps({'status': out['status'], 'import': out.get('import'), 'latency': out['latency']}))


if __name__ == '__main__':
    main()

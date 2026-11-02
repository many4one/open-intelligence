"""Actions-only internal client; native full-text APIs only."""
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from import_chunks import Client, read_chunks, record_from_row, verify_roundtrip, sha256
from common import write, lexical, round_robin, documents

OUT = Path('/results')

def cpu(client):
    return sum(n['process']['cpu']['total_in_millis'] for n in
               client.request('GET', '/_nodes/stats/process')['nodes'].values())

def bulk(client, index, records):
    for offset in range(0, len(records), 32):
        batch = records[offset:offset+32]
        payload = ''.join(json.dumps({'index': {'_index': index, '_id': d.get('chunk_id', d['sha256'])}})+'\n'+
                          json.dumps(d, allow_nan=False)+'\n' for d in batch)
        response = client.request('POST', '/_bulk', payload, ndjson=True)
        assert not response['errors'] and len(response['items']) == len(batch)
        restored = client.request('POST', '/'+index+'/_mget', {'ids': [d.get('chunk_id', d['sha256']) for d in batch]})['docs']
        for d, r in zip(batch, restored):
            assert r['found']
            if 'vector' in d:
                verify_roundtrip(d, r['_source'], len(d['vector']))
            else:
                assert r['_source'] == d
    client.request('POST', '/'+index+'/_refresh')
    assert client.request('GET', '/'+index+'/_count')['count'] == len(records)

def search(client, index, question, size=50, sha=None, suffix=''):
    query = lexical(question)
    if sha:
        query = {'bool': {'must': [query], 'filter': [{'term': {'sha256': sha}}]}}
    body = {'size': size, 'track_total_hits': True, 'query': query,
            '_source': ['chunk_id', 'sha256', 'scope', 'data_kind']}
    before_cpu, start = cpu(client), time.monotonic()
    response = client.request('POST', '/'+index+'/_search', body)
    wall = (time.monotonic()-start)*1000
    assert not response['timed_out'] and not response['_shards']['failed']
    hits = []
    for i, h in enumerate(response['hits']['hits'], 1):
        s = h['_source']
        assert s['scope'] == 'public' and s['data_kind'] == 'public-baseline'
        hits.append({'rank': i, 'chunk_id': s.get('chunk_id'), 'sha256': s['sha256'], 'score': h['_score']})
    return hits, {'wall_ms': wall, 'server_took_ms': response['took'],
                  'node_cpu_ms': cpu(client)-before_cpu, 'matching_hits': response['hits']['total'],
                  'returned_candidates': len(hits), 'dsl': body}

def main():
    client, path = Client(), '/input/qwen-index.sqlite3'
    assert client.request('GET', '/')['version']['number'] == '3.9.0'
    out = {'status': 'FAIL', 'imports': {}, 'rankings': {}, 'full_rankings': {}, 'documents': {},
           'latency': {}, 'configuration': {}, 'local_rankings': {}}
    try:
        validation_start = time.monotonic()
        report, first = read_chunks(path, data_kind='public-baseline', limit=1)
        identity = first[0]['embedding_profile']
        with sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute('SELECT c.*,e.vector FROM chunks c JOIN embeddings e ON c.id=e.chunk ORDER BY c.chunk_id').fetchall()
            records = [record_from_row(db, r, identity, 'public-baseline', ('dip', 'lda', 'neuris')) for r in rows]
        assert len(records) == 4451 and len({d['sha256'] for d in records}) == 201
        out['input'] = {**report, 'validation_seconds': time.monotonic()-validation_start,
                        'chunks': len(records), 'documents': 201}
        structural = [{k: d[k] for k in ('chunk_id','sha256','sequence','pages','headings','heading_path',
                                        'kinds','text_start','text_end','byte_start','byte_end','captures','document')}
                      | {'text_sha256': hashlib.sha256(d['text'].encode()).hexdigest(), 'text_chars': len(d['text'])} for d in records]
        write(OUT/'structure.json', structural)
        grouped = {}
        for d in sorted(records, key=lambda d: (d['sha256'], d['sequence'])):
            g = grouped.setdefault(d['sha256'], {'sha256': d['sha256'], 'text': [], 'heading_path': [],
                                                   'scope': 'public', 'data_kind': 'public-baseline'})
            g['text'].append(d['text']); g['heading_path'].append(d['heading_path'])
        mapping = json.loads(Path(__file__).resolve().parents[1].joinpath('index_mapping.json').read_text())
        mapping['mappings']['properties']['vector']['dimension'] = identity['dimensions']
        for method in ('B', 'C', 'D'):
            index = 'poc-e6-'+method.lower()
            config = copy.deepcopy(mapping)
            if method == 'D':
                config = {'settings': {'index': {'number_of_shards': 1, 'number_of_replicas': 0}},
                          'mappings': {'dynamic': 'strict', 'properties': {k: copy.deepcopy(mapping['mappings']['properties'][k])
                          for k in ('sha256', 'text', 'heading_path', 'scope', 'data_kind')}}}
            if method != 'B':
                for field in ('text', 'heading_path'):
                    config['mappings']['properties'][field].update(analyzer='german', search_analyzer='german')
            start, before_cpu = time.monotonic(), cpu(client)
            client.request('PUT', '/'+index, config)
            data = list(grouped.values()) if method == 'D' else records
            bulk(client, index, data)
            out['imports'][method] = {'seconds_including_refresh_and_roundtrip': time.monotonic()-start,
                                     'node_cpu_ms': cpu(client)-before_cpu, 'entries': len(data)}
            analysis = {f: client.request('POST', '/'+index+'/_analyze',
                {'field': f, 'text': 'Die Häuser und Haus größere Größen Straße Straßen'}) for f in ('text', 'heading_path')}
            out['configuration'][method] = {'mapping': client.request('GET', '/'+index+'/_mapping'),
                'settings': client.request('GET', '/'+index+'/_settings?include_defaults=true'), 'analysis': analysis}
            tokens = [t['token'] for t in analysis['text']['tokens']]
            assert ('die' in tokens) == (method == 'B')
            assert analysis['text']['tokens'] == analysis['heading_path']['tokens']
            out['rankings'][method], out['full_rankings'][method], out['documents'][method], out['latency'][method] = {}, {}, {}, {}
            for q in json.load(open('/input/questions.json'))['questions']:
                qid, question = q['id'], q['question']
                if method != 'D':
                    hits, latency = search(client, index, question)
                    full, diagnostic = search(client, index, question, 4451)
                    assert [h['chunk_id'] for h in full[:50]] == [h['chunk_id'] for h in hits]
                    out['rankings'][method][qid], out['full_rankings'][method][qid] = hits, full
                    out['documents'][method][qid] = documents(full)
                    out['latency'][method][qid] = {'passages': latency, 'diagnostic': diagnostic}
                else:
                    docs, latency = search(client, index, question, 201)
                    out['documents'][method][qid] = docs
                    local, local_times = [], []
                    for d in docs[:20]:
                        hits, timing = search(client, 'poc-e6-c', question, sha=d['sha256'])
                        local.append(hits); local_times.append(timing)
                    output = round_robin(local)
                    out['rankings'][method][qid] = output
                    out['full_rankings'][method][qid] = output
                    out['local_rankings'][qid] = local
                    out['latency'][method][qid] = {'documents': latency, 'local_searches': local_times,
                        'wall_ms_total': latency['wall_ms']+sum(t['wall_ms'] for t in local_times),
                        'read_candidates': sum(len(h) for h in local), 'output_passages': len(output)}
            out['imports'][method]['index_stats'] = client.request('GET', '/'+index+'/_stats/store,docs')
            out['imports'][method]['nodes_after'] = client.request('GET', '/_nodes/stats/jvm,process')
            out['imports'][method]['cumulative_server_memory_peak_bytes'] = None
            write(OUT/'e6-opensearch.json', out)
        assert sha256(path) == report['source_sha256']
        out.update(status='PASS', source_unchanged=True,
                   client_peak_cgroup_bytes=int(Path('/sys/fs/cgroup/memory.peak').read_text()))
    finally:
        write(OUT/'e6-opensearch.json', out)

if __name__ == '__main__':
    main()

"""Real API tests, run only in the isolated GitHub Actions Compose network."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import time
from urllib.error import HTTPError

from import_chunks import Client, SYNTHETIC_MODEL, import_chunks
from open_intelligence.documents.embeddings import DOCUMENT_TEXT, profile_digest
from open_intelligence.documents.index import SCHEMA, EMBEDDING_SCHEMA

PIPELINE = {
    'description': 'Isolated PoC: native RRF, equal channel weights, rank constant 60',
    'phase_results_processors': [{'score-ranker-processor': {
        'combination': {'technique': 'rrf', 'rank_constant': 60, 'parameters': {'weights': [0.5, 0.5]}}
    }}]
}


def synthetic_database(path):
    """Explicitly artificial texts/vectors; same SQLite schema as the application."""
    profile = {'model': SYNTHETIC_MODEL, 'digest': 'a' * 64, 'files_digest': 'a' * 64,
               'revision': 'synthetic-v1', 'dimensions': 4, 'query_prefix': '', 'document_prefix': '',
               'max_tokens': 32, 'document_text': DOCUMENT_TEXT}
    profile['profile_digest'] = profile_digest(profile)
    samples = [('synthetic-alpha', 'Solar batteries store energy.', 'Heliotrope', [1., 0., 0., 0.]),
               ('synthetic-beta', 'Community electricity storage.', 'Energy', [0.8, 0.6, 0., 0.]),
               ('synthetic-gamma', 'Ocean currents move water.', 'Ocean', [0., 0., 1., 0.])]
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        db.executescript(EMBEDDING_SCHEMA)
        db.execute("INSERT INTO partition VALUES (1,'public')")
        db.execute('INSERT INTO embedding_model VALUES (1,?,?,?,?,?)',
                   (profile['model'], profile['digest'], 4, json.dumps(profile), '2026-11-01T00:00:00Z'))
        for n, (chunk_id, text, heading, vector) in enumerate(samples, 1):
            original = ('SYNTHETIC original: ' + text).encode()
            digest = hashlib.sha256(original).hexdigest()
            db.execute('INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (digest, 'text/plain', 'text', 'synthetic', '1', 'ok', '[]', 'synthetic', 1,
                        '{}', 'b' * 64, 1, '2026-11-01T00:00:00Z', 0.0))
            db.execute('INSERT INTO captures VALUES (?,?,?,?,?)',
                       (digest, 'capture-' + chunk_id, 'synthetic', 'test-document', chunk_id))
            db.execute('INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (n, chunk_id, digest, 0, text, json.dumps([heading]), heading, '[1]', '["paragraph"]',
                        0, len(text), 0, len(original)))
            db.execute('INSERT INTO embeddings VALUES (?,?)', (n, struct.pack('<4f', *vector)))


def search(client, index, text, vector, expected, allowed):
    lexical = {'multi_match': {'query': text, 'fields': ['text', 'heading_path']}}
    semantic = {'knn': {'vector': {'vector': vector, 'k': len(allowed)}}}
    queries = {'bm25': {'query': lexical}, 'knn': {'query': semantic},
               'hybrid': {'query': {'hybrid': {'queries': [lexical, semantic]}}}}
    results = {}
    for mode, query in queries.items():
        query['size'] = len(allowed)
        path = '/' + index + '/_search' + ('?search_pipeline=poc-rrf' if mode == 'hybrid' else '')
        response = client.request('POST', path, query)
        assert not response.get('timed_out') and response['_shards']['failed'] == 0, response
        hits = response['hits']['hits']
        assert hits and (expected is None or hits[0]['_id'] == expected), (mode, [h['_id'] for h in hits])
        assert all(h['_id'] in allowed and h['_source']['scope'] == 'public' and
                   h['_source']['data_kind'] in ('synthetic', 'public-baseline') for h in hits)
        results[mode] = {'request': query, 'pipeline': 'poc-rrf' if mode == 'hybrid' else None,
                         'took_ms': response['took'],
                         'hits': [{'chunk_id': h['_id'], 'sha256': h['_source']['sha256'],
                                   'heading_path': h['_source']['heading_path'], 'score': h['_score']}
                                  for h in hits]}
    return results


def main():
    start = time.monotonic()
    out = Path('/results')
    out.mkdir(exist_ok=True)
    report = {'status': 'FAIL', 'synthetic': None, 'baseline': {'status': 'BLOCKED'},
              'quality_conclusion': 'Technical smoke test only; no retrieval quality comparison.'}
    client = Client()
    try:
        report['version'] = client.request('GET', '/')['version']
        assert report['version']['number'] == '3.9.0'
        health = client.request('GET', '/_cluster/health?wait_for_status=green&timeout=30s')
        assert health['status'] == 'green' and health['number_of_nodes'] == 1, health
        report['health'] = health
        client.request('PUT', '/_search/pipeline/poc-rrf', PIPELINE)
        report['native_pipeline'] = client.request('GET', '/_search/pipeline/poc-rrf')
        assert report['native_pipeline']['poc-rrf']['phase_results_processors'] == PIPELINE['phase_results_processors']
        path = Path('/tmp/synthetic.sqlite3')
        synthetic_database(path)
        imported, documents = import_chunks(client, 'poc-synthetic', path, data_kind='synthetic')
        results = search(client, 'poc-synthetic', 'Heliotrope', documents[0]['vector'],
                         'synthetic-alpha', {d['chunk_id'] for d in documents})
        assert len(results['bm25']['hits']) == 1  # heading-only lexical match
        assert len(results['hybrid']['hits']) == 3  # semantic-only matches survive native fusion
        try:
            client.request('POST', '/poc-synthetic/_search',
                           {'query': {'knn': {'vector': {'vector': [1., 0.], 'k': 1}}}})
        except HTTPError as error:
            assert error.code == 400
        else:
            raise AssertionError('OpenSearch accepted an incompatible query dimension')
        report['synthetic'] = {'status': 'PASS', 'import': imported, 'search': results,
                               'wrong_query_dimension_rejected_by_api': True}
        baseline = Path('/input/qwen-index.sqlite3')
        if baseline.is_file():
            imported, documents = import_chunks(client, 'poc-qwen', baseline,
                                                data_kind='public-baseline', limit=20)
            # Stored document vector as query: no Qwen query generation or quality claim.
            # Use an exact phrase from the chosen chunk. Lexical top may tie, so select
            # the top lexical hit, then use its own vector for the three-way API check.
            text = documents[0]['text'][:120]
            probe = client.request('POST', '/poc-qwen/_search',
                                   {'size': 1, 'query': {'multi_match': {'query': text,
                                                                       'fields': ['text', 'heading_path']}}})
            chosen = probe['hits']['hits'][0]['_source']
            results = search(client, 'poc-qwen', text, chosen['vector'], None,
                             {d['chunk_id'] for d in documents})
            self_hit = next(h for h in results['knn']['hits'] if h['chunk_id'] == chosen['chunk_id'])
            assert abs(self_hit['score'] - results['knn']['hits'][0]['score']) < 1e-5
            report['baseline'] = {'status': 'PASS', 'import': imported, 'search': results,
                                  'query_kind': 'lexical excerpt + existing document vector; no model loaded'}
        else:
            report['baseline']['reason'] = 'Release restore/identity gate failed; see baseline-status.json and baseline-restore.log'
        report['status'] = 'PASS'
    except Exception as error:
        report['error'] = type(error).__name__ + ': ' + str(error)
        raise
    finally:
        report['api_tests_seconds'] = round(time.monotonic() - start, 3)
        (out / 'results.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()

"""Read-only SQLite -> isolated OpenSearch experiment. Standard library only.

Real data must match the independently committed public Qwen release anchor.
No originals, model loads, embedding computation or production imports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import struct
import sys
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

REPOSITORY = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPOSITORY / 'src'))
from open_intelligence.documents.embeddings import checked_profile
from open_intelligence.evaluation.comparable import coverage, scope_problems

TAG = 'eval-baseline-qwen-2026-10-29'
LOCAL_ANCHOR = REPOSITORY / 'eval/baselines' / (TAG + '.json')
ANCHOR = LOCAL_ANCHOR if LOCAL_ANCHOR.is_file() else Path('/anchors') / (TAG + '.json')
SYNTHETIC_MODEL = 'synthetic/opensearch-poc-v1'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_chunks(path, *, data_kind, limit=100):
    """Validate before making HTTP requests; never open SQLite for writing."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or not 1 <= limit <= 100:
        raise ValueError('regular SQLite file and limit 1..100 required')
    before = sha256(path)
    anchor = json.loads(ANCHOR.read_text()) if data_kind == 'public-baseline' else None
    if anchor and before != anchor['assets_sha256']['qwen-index.sqlite3']:
        raise ValueError('index does not match independently committed public release anchor')
    providers = ('synthetic',) if data_kind == 'synthetic' else ('dip', 'lda', 'neuris')
    if data_kind not in ('synthetic', 'public-baseline') or scope_problems(path, providers):
        raise ValueError('data is not an admitted public/synthetic scope')
    if not coverage(path)['complete']:
        raise ValueError('incomplete, malformed or incompatible stored vectors')
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA user_version').fetchone()[0] != 2:
            raise ValueError('expected documents.sqlite3 schema version 2')
        models = db.execute('SELECT * FROM embedding_model').fetchall()
        if len(models) != 1:
            raise ValueError('exactly one embedding profile required')
        model = dict(models[0])
        description = json.loads(model['description'])
        profile = checked_profile(description)
        dimensions = description.get('dimensions')
        if (not profile or type(dimensions) is not int or not 1 <= dimensions <= 16000
                or any(model[k] != description.get(k) for k in ('model', 'digest', 'dimensions'))):
            raise ValueError('incomplete or inconsistent embedding profile identity')
        if data_kind == 'synthetic' and description['model'] != SYNTHETIC_MODEL:
            raise ValueError('synthetic import requires explicitly synthetic model identity')
        if anchor and any(description.get(k) != anchor['model'][a] for k, a in
                          (('model', 'name'), ('revision', 'revision'), ('digest', 'files_digest'),
                           ('dimensions', 'dimensions'))):
            raise ValueError('Qwen profile differs from public release anchor')
        identity = {**model, 'description': description, 'profile_digest': profile}
        rows = db.execute('SELECT c.*, e.vector FROM chunks c JOIN embeddings e ON e.chunk=c.id '
                          'ORDER BY c.chunk_id LIMIT ?', (limit,)).fetchall()
        documents = []
        for row in rows:
            documents.append(record_from_row(db, row, identity, data_kind, providers))
    if not documents or sha256(path) != before:
        raise ValueError('empty selection or SQLite changed while reading')
    return {'dimensions': dimensions, 'profile_digest': profile, 'source_sha256': before,
            'selection': 'first chunk_id in lexical order, limit=' + str(limit),
            'documents': len({d['sha256'] for d in documents}), 'chunks': len(documents),
            'data_kind': data_kind}, documents


def record_from_row(db, row, identity, data_kind, providers):
    """Shared exact row conversion for bounded smoke and anchored full-corpus batches."""
    record = dict(row)
    blob = record.pop('vector')
    dimensions = identity['dimensions']
    if len(blob) != dimensions * 4:
        raise ValueError('stored vector has wrong dimensions')
    vector = list(struct.unpack('<' + 'f' * dimensions, blob))
    if not all(math.isfinite(x) for x in vector):
        raise ValueError('non-finite vector')
    record.pop('id')
    if not re.fullmatch('[0-9a-f]{64}', record['sha256']):
        raise ValueError('invalid original SHA-256')
    for key in ('headings', 'pages', 'kinds'):
        record[key] = json.loads(record[key])
    captures = [dict(r) for r in db.execute(
        'SELECT * FROM captures WHERE sha256=? ORDER BY retrieval_id', (record['sha256'],))]
    if not captures or any(c['provider'] not in providers for c in captures):
        raise ValueError('chunk lacks admitted source references')
    document = db.execute('SELECT * FROM documents WHERE sha256=?', (record['sha256'],)).fetchone()
    if document is None:
        raise ValueError('chunk without document provenance')
    record.update(vector=vector, scope='public', data_kind=data_kind, captures=captures,
                  document=dict(document), embedding_profile=identity,
                  embedding_profile_digest=identity['profile_digest'],
                  embedding_bytes_sha256=hashlib.sha256(blob).hexdigest())
    return record


class Client:
    """Only the internal Compose service. No proxy, credentials or external endpoint."""
    def __init__(self):
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method, path, body=None, *, ndjson=False):
        if not path.startswith('/') or '\\' in path:
            raise ValueError('absolute API path required')
        data = (body.encode() if ndjson else json.dumps(body, allow_nan=False).encode()) if body is not None else None
        request = Request('http://opensearch:9200' + path, data=data, method=method,
                          headers={'Content-Type': 'application/x-ndjson' if ndjson else 'application/json'})
        try:
            with self.opener.open(request, timeout=60) as response:
                return json.load(response)
        except HTTPError as error:
            # Responses contain only admitted public/synthetic data, never credentials.
            error.add_note(error.read(8192).decode('utf-8', errors='replace'))
            raise


def verify_roundtrip(original, restored, dimensions):
    """JSON decimal formatting may differ; original float32 bytes may not."""
    metadata = lambda d: {k: v for k, v in d.items() if k != 'vector'}
    if metadata(restored) != metadata(original):
        changed = sorted(k for k in original.keys() | restored.keys()
                         if k != 'vector' and original.get(k) != restored.get(k))
        raise ValueError('imported provenance changed: ' + ', '.join(changed))
    if ('vector' not in restored or len(restored['vector']) != dimensions or
            struct.pack('<' + 'f' * dimensions, *restored['vector']) !=
            struct.pack('<' + 'f' * dimensions, *original['vector'])):
        raise ValueError('imported float32 vector bytes changed')


def import_chunks(client, index, path, *, data_kind, limit=100):
    if not re.fullmatch('poc-[a-z0-9-]+', index):
        raise ValueError('experiment index must start with poc-')
    report, documents = read_chunks(path, data_kind=data_kind, limit=limit)
    mapping = json.loads(Path(__file__).with_name('index_mapping.json').read_text())
    mapping['mappings']['properties']['vector']['dimension'] = report['dimensions']
    mapping['mappings']['_meta'] = {k: report[k] for k in ('profile_digest', 'source_sha256', 'data_kind')}
    # Creation deliberately fails if an index exists: no cross-profile appends/overwrites.
    client.request('PUT', '/' + index, mapping)
    payload = ''.join(json.dumps({'index': {'_index': index, '_id': d['chunk_id']}}) + '\n' +
                      json.dumps(d, allow_nan=False) + '\n' for d in documents)
    result = client.request('POST', '/_bulk?refresh=true', payload, ndjson=True)
    if result.get('errors') or len(result['items']) != len(documents):
        raise ValueError('bulk import failed')
    # Verify every field, including exact float32 bytes after JSON transport and _source round-trip.
    for original in documents:
        restored = client.request('GET', '/' + index + '/_doc/' + original['chunk_id'])['_source']
        verify_roundtrip(original, restored, report['dimensions'])
    report['roundtrip_all_fields_and_float32_bytes'] = True
    if sha256(path) != report['source_sha256']:
        raise ValueError('source file changed during import')
    report['source_unchanged'] = True
    return report, documents


def verify_release(directory):
    """Same independent asset anchor as eval-baseline.yml, before any DB exposure."""
    anchor = json.loads(ANCHOR.read_text())
    expected = {**anchor['assets_sha256'], 'SHA256SUMS': anchor['sha256sums_sha256']}
    actual = {p.name: sha256(p) for p in Path(directory).iterdir() if p.is_file()}
    if actual != expected:
        raise ValueError('release assets differ from committed anchor')
    print(json.dumps({'release_assets': 'PASS', 'tag': TAG}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-release', type=Path)
    parser.add_argument('--sqlite', type=Path)
    parser.add_argument('--data-kind', choices=['synthetic', 'public-baseline'])
    parser.add_argument('--index', default='poc-manual')
    parser.add_argument('--limit', type=int, default=100)
    args = parser.parse_args()
    if args.verify_release:
        verify_release(args.verify_release)
    elif args.sqlite and args.data_kind:
        print(json.dumps(import_chunks(Client(), args.index, args.sqlite,
                                       data_kind=args.data_kind, limit=args.limit)[0], indent=2))
    else:
        parser.error('supply --verify-release or --sqlite and --data-kind')


if __name__ == '__main__':
    main()

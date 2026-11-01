"""Actions-only: generate every gold query exactly once with the matching local Qwen."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
import sqlite3
import sys
import time

from quality_common import parameters, write_json, sha256
from open_intelligence.documents.embeddings import Encoder, model_matches, pack, checked_profile


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--index', required=True)
    p.add_argument('--model-dir', required=True)
    p.add_argument('--gold', required=True, type=Path)
    p.add_argument('--out', required=True)
    args = p.parse_args()
    start = time.monotonic()
    params = parameters()
    if sha256(args.gold / 'MANIFEST.sha256') != params['gold_manifest_sha256']:
        raise ValueError('gold manifest differs from the precommitted comparison')
    questions = json.loads((args.gold / 'questions.json').read_text())['questions']
    if [q['id'] for q in questions] != params['questions']:
        raise ValueError('all frozen gold questions must be used')
    import torch
    torch.set_num_threads(params['query_threads'])
    torch.set_num_interop_threads(params['query_threads'])
    encoder = Encoder(args.model_dir, device='cpu')  # verifies all model files locally
    with sqlite3.connect(Path(args.index).resolve().as_uri() + '?mode=ro', uri=True) as db:
        row = db.execute('SELECT model,digest,dimensions,description FROM embedding_model').fetchone()
    stored = dict(zip(('model', 'digest', 'dimensions'), row[:3]), description=json.loads(row[3]))
    if not model_matches(stored, encoder.info):
        raise ValueError('loaded Qwen profile differs from stored vector profile')
    result = {'format': 'open-intelligence/frozen-query-vectors/v1', 'model': encoder.info,
              'profile_digest': checked_profile(encoder.info), 'questions_sha256': sha256(args.gold / 'questions.json'),
              'gold_manifest_sha256': params['gold_manifest_sha256'], 'queries': {}, 'document_embeddings_computed': 0}
    for q in questions:
        t = time.monotonic()
        blob = pack(encoder.encode_query(q['question']))  # the sole model call for this question
        result['queries'][q['id']] = {'question': q['question'], 'float32_le_hex': blob.hex(),
                                      'sha256': hashlib.sha256(blob).hexdigest(),
                                      'encoding_seconds': time.monotonic() - t}
    result['runtime'] = {'python': sys.version, 'torch': torch.__version__, 'threads': torch.get_num_threads(),
                         'seconds_including_load': time.monotonic() - start,
                         'peak_rss_bytes': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
    write_json(args.out, result)
    print(json.dumps({'query_vectors': {q: v['sha256'] for q, v in result['queries'].items()},
                      'profile_digest': result['profile_digest'], 'runtime': result['runtime']}))


if __name__ == '__main__':
    main()

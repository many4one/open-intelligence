import json
from pathlib import Path

METHOD_COMMIT = '25d7d9f'
BASE = 'fb9e9515631d644e94927ed23387451562f6d75c'
ROOT = Path(__file__).resolve().parents[3]
OLD = ROOT / 'experiments/opensearch/results'

def write(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')

def lexical(question):
    return {'multi_match': {'query': question, 'fields': ['text', 'heading_path']}}

def round_robin(lists, limit=50):
    hits = []
    for depth in range(50):
        for doc_rank, local in enumerate(lists, 1):
            if depth < len(local):
                hits.append({**local[depth], 'rank': len(hits)+1,
                             'document_rank': doc_rank, 'local_rank': depth+1})
                if len(hits) == limit:
                    return hits
    return hits

def documents(hits):
    seen, out = set(), []
    for h in hits:
        if h['sha256'] not in seen:
            seen.add(h['sha256'])
            out.append({'rank': len(out)+1, 'sha256': h['sha256'],
                        'first_passage_rank': h['rank'], 'score': h['score']})
    return out

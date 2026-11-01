"""Fixed experiment identity and frozen query vectors. No network or model loading."""
import hashlib
import json
from pathlib import Path
import struct

from import_chunks import read_chunks, sha256
from open_intelligence.documents.embeddings import pack, checked_profile

PARAMETERS = Path(__file__).with_name('quality_parameters.json')


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')


def parameters():
    return json.loads(PARAMETERS.read_text())


def vector_bytes(vector):
    return struct.pack('<' + 'f' * len(vector), *vector)


def load_queries(path, index):
    data = json.loads(Path(path).read_text())
    _, rows = read_chunks(index, data_kind='public-baseline', limit=1)
    identity = rows[0]['embedding_profile']
    if data['profile_digest'] != identity['profile_digest'] or checked_profile(data['model']) != data['profile_digest']:
        raise ValueError('query profile differs from stored document profile')
    if list(data['queries']) != parameters()['questions']:
        raise ValueError('query question matrix differs from frozen parameters')
    for q in data['queries'].values():
        blob = bytes.fromhex(q['float32_le_hex'])
        values = list(struct.unpack('<' + 'f' * identity['dimensions'], blob))
        if hashlib.sha256(blob).hexdigest() != q['sha256'] or vector_bytes(values) != blob or pack(values) != blob:
            raise ValueError('query bytes differ, wrong dimension, or production normalization would change them')
        q['vector'] = values
    return data


class FrozenEncoder:
    def __init__(self, data):
        self.info = data['model']
        self.by_text = {q['question']: q for q in data['queries'].values()}

    def encode_query(self, text):
        return list(self.by_text[text]['vector'])

    def encode_documents(self, texts):
        raise AssertionError('document embedding computation is forbidden in this experiment')

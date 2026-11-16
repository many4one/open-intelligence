"""Offline checks of the experimental review boundary; no model/network calls."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import runpy

import pytest
from open_intelligence.bench.corpus import load
from open_intelligence.bench.pipeline import RUN_FORMAT
from open_intelligence.research.model import ResearchError

ROOT = Path(__file__).resolve().parents[1]
module = runpy.run_path(str(ROOT / 'scripts/review_bench_analysis.py'))


def input_run(tmp_path):
    corpus = load(ROOT / 'eval/bench/corpus/bt-cum-8-v1')
    doc = corpus.documents[0]
    run = {'format': RUN_FORMAT, 'status': 'completed', 'documents': [
        {k: doc.entry[k] for k in ('doc_id', 'text_sha256', 'pdf_sha256')}],
        'output': {'summary': 'proposal', 'statements': [{'id': 'A1', 'text': 'proposal',
        'speaker': 'unknown', 'page': 1, 'quote': 'text', 'uncertainty': 'unclear',
        'uncertainty_note': '', 'evidence': {'valid': True}}]}}
    raw = json.dumps(run).encode()
    path = tmp_path / 'input.json'; path.write_bytes(raw)
    return corpus, doc, run, path, sha256(raw).hexdigest()


def test_preparation_checks_hash_and_source_permission(tmp_path):
    corpus, doc, run, path, digest = input_run(tmp_path)
    _, _, payload = module['prepare'](path, digest, corpus)
    assert 'evidence' not in json.loads(payload)['proposed_analysis']['statements'][0]
    assert json.loads(payload)['source']['pages'][0]['text'] == doc.pages.pages[0].text
    with pytest.raises(ResearchError, match='hash mismatch'):
        module['prepare'](path, '0'*64, corpus)
    doc.entry['permitted_operations'].remove('external-process')
    with pytest.raises(ResearchError, match='does not permit'):
        module['prepare'](path, digest, corpus)


def test_review_requires_every_id_and_preserves_original(tmp_path):
    corpus, doc, run, _, _ = input_run(tmp_path)
    before = deepcopy(run)
    quote = doc.pages.pages[0].text[500:650].strip()
    review = {'statement_reviews': [{'id': 'A1', 'evidence': [{'page': 1, 'quote': quote}]}],
              'summary_issues': [], 'omissions': [], 'revised_summary': []}
    counts = module['check_review'](review, run, corpus, doc)
    assert counts['strict_verbatim'] == 1
    assert run == before
    review['statement_reviews'].append(deepcopy(review['statement_reviews'][0]))
    with pytest.raises(ResearchError, match='IDs'):
        module['check_review'](review, run, corpus, doc)


def test_normalized_or_wrong_page_is_not_strict_evidence(tmp_path):
    corpus, doc, run, _, _ = input_run(tmp_path)
    quote = doc.pages.pages[0].text[500:650].strip()
    for page, candidate in [(1, ' '.join(quote.split())), (2, quote), (1, 'invented non-source quotation')]:
        review = {'statement_reviews': [{'id': 'A1', 'evidence': [{'page': page, 'quote': candidate}]}],
                  'summary_issues': [], 'omissions': [], 'revised_summary': []}
        assert module['check_review'](review, run, corpus, doc)['strict_verbatim'] == 0

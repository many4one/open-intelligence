"""Offline diagnosis invariants, using fictional spans rather than tuning E1 questions."""
import copy
import importlib.util
from pathlib import Path
import socket

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/e1_selection_diagnosis.py'
spec = importlib.util.spec_from_file_location('e1_selection_diagnosis', SCRIPT)
diag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)


def hit(cid, rank=1):
    return {'sha256': 'source', 'chunk_id': cid, 'rank': rank, 'score': 0.5}


def row(sid, cid, fact='fact', relevance=2, table=None):
    return {'span_id': sid, 'fact_id': fact, 'doc_id': 'fictional', 'table_id': table,
            'question_ids': ['unseen'], 'relevance': relevance, 'ambiguous': False,
            'chunk_runs': [[cid]]}


def test_losses_are_disjoint_and_keep_table_unit_semantics():
    rows = [row('absent', 'absent'), row('limited', 'limited'), row('low', 'low'), row('top', 'top'),
            row('cell-a', 'cell-a', table='t'), row('cell-b', 'top', table='t')]
    selected = {'raw_union': [hit(c) for c in ('limited', 'low', 'top', 'cell-a')],
                'pool': [hit(c) for c in ('low', 'top')], 'ranking': [hit('top'), hit('low')]}
    losses = diag.loss_units(rows, selected, 1)
    assert {tuple(u['unit']): u['stage'] for u in losses} == {
        ('span', 'absent'): 'missing_candidates', ('span', 'limited'): 'pool_limit',
        ('span', 'low'): 'ranking', ('span', 'top'): 'retrieved',
        ('table', 'fictional', 't'): 'retrieved'}


def test_oracle_is_an_attainable_bound_with_shared_chunks_and_alternative_facts():
    question = {'id': 'unseen', 'required_facts': [['a', 'b'], ['missing']]}
    rows = [row('one', 'shared', 'a'), row('two', 'shared', 'b'),
            row('cell-a', 'cell-a', table='t'), row('cell-b', 'cell-b', table='t'),
            row('missing', 'outside', 'missing')]
    union = [hit(c) for c in ('noise', 'shared', 'cell-a')]
    original = copy.deepcopy((rows, union))
    ceiling = diag.ceiling(question, rows, union, set())
    assert ceiling['diagnostic_only'] is True
    assert ceiling['certificate_size'] == 2
    assert ceiling['exact_maximum_at10']['recall_rel2'] == [3, 4]
    assert ceiling['exact_maximum_at20']['required_facts_met'] == [1, 2]
    assert ceiling['required_facts'][0]['reachable'] is True
    assert (rows, union) == original
    many = [row(str(i), str(i)) for i in range(11)]
    with pytest.raises(ValueError, match='exceeds ten'):
        diag.ceiling(question, many, [hit(str(i)) for i in range(11)], set())


def test_selection_and_diagnosis_never_call_search_or_an_encoder(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('network/model/index search invoked')
    monkeypatch.setattr(diag.e1, 'capture_query', forbidden)
    monkeypatch.setattr(diag.e1, 'Encoder', forbidden)
    monkeypatch.setattr(diag.e1.service, 'search', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    original = 'Which satellite measures the ocean?'
    extra = 'ocean measurements'
    records = {diag.e1.digest(text): {'trace': {'candidates': {
        'bm25': [hit(cid, i) for i, cid in enumerate(cids, 1)], 'cosine': []}}}
        for text, cids in ((original, ['base']), (extra, ['extra']))}
    plans = {'A_original': [original], 'A50_control': [original], 'B_decomposition': [original, extra]}
    capture = {'plans': {'unseen': plans}, 'queries': records, 'bindings': {}}
    q = {'id': 'unseen', 'required_facts': [['fact']]}
    reference = {'spans': [row('unrelated-label', 'extra')]}
    snapshot = copy.deepcopy(capture)
    before = diag.select(capture, 'unseen')
    result = diag.diagnose(capture, reference, [q], [])
    assert result['questions']['unseen']['variants']['B_full_union']['pool_metrics']['recall_rel2'] == [1, 1]
    reference['spans'][0]['relevance'] = 0
    assert before == diag.select(capture, 'unseen') and capture == snapshot


def test_partial_span_rank_does_not_claim_strict_coverage():
    span = row('multi', 'one')
    span['chunk_runs'] = [['one', 'two']]
    assert diag.rank(span, [hit('one')]) == 1
    assert diag.rank(span, [hit('one')], strict=True) is None


def test_archive_rejects_unpinned_bytes_and_source_identity_collisions(tmp_path):
    path = tmp_path / 'artifact.zip'
    path.write_bytes(b'not-the-frozen-artifact')
    with pytest.raises(ValueError, match='ZIP digest'):
        diag.archive(path, diag.E1_ZIP)
    with pytest.raises(ValueError, match='multiple source identities'):
        diag.positions([hit('same'), {**hit('same'), 'sha256': 'different'}])

"""Synthetic E3 tests: fixed formula, stateful novelty, isolation and success checks."""
import copy
from fractions import Fraction as F
import importlib.util
from pathlib import Path
import socket

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('e3_subquestion_ranking', ROOT / 'scripts/e3_subquestion_ranking.py')
e3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e3)


def hits(*ids):
    return [{'sha256': 'fictional-source', 'chunk_id': cid, 'rank': i} for i, cid in enumerate(ids, 1)]


def query(words=(), semantic=()):
    return {'bm25': hits(*words), 'cosine': hits(*semantic)}


def baseline(streams):
    texts = [f'fictional query {i}' for i in range(len(streams))]
    records = {e3.diag.e1.digest(t): {'trace': {'candidates': s}} for t, s in zip(texts, streams)}
    return e3.diag.e1.candidates(texts, records, None, 60)['ranking']


def test_registered_formula_exact_components_and_novelty_update():
    streams = [query(('anchor', 'sub-answer'), ('anchor',)),
               query(('sub-answer', 'tail'), ('sub-answer',))]
    signals = e3.signals(streams)
    assert signals[0][('fictional-source', 'anchor')] == 1
    assert signals[0][('fictional-source', 'sub-answer')] == F(61, 124)
    ranked, trace = e3.rank(streams, baseline(streams))
    assert [h['chunk_id'] for h in ranked] == ['sub-answer', 'anchor', 'tail']
    assert F(trace[0]['objective']) == F(61, 248) + F(1, 2)
    assert trace[0]['residual_before'] == ['1']
    assert trace[1]['residual_before'] == ['0']
    assert trace[1]['novelty_component'] == '0'
    assert trace[1]['original_component'] == '1/2'


def test_two_intents_keep_separate_residuals_and_use_uniform_weights():
    streams = [query(('anchor',)), query(('anchor',), ('anchor',)),
               query(('different-aspect',), ('different-aspect',))]
    ranked, trace = e3.rank(streams, baseline(streams))
    assert [h['chunk_id'] for h in ranked] == ['anchor', 'different-aspect']
    assert F(trace[0]['original_component']) == F(1, 4)
    assert F(trace[0]['novelty_component']) == F(1, 4)
    assert trace[1]['residual_before'] == ['0', '1']
    assert F(trace[1]['objective']) == F(1, 4)


def test_no_subquestions_reproduces_existing_rrf_and_ties_have_fixed_identity_order():
    streams = [query(('b', 'a'), ('b',))]
    expected = baseline(streams)
    ranked, trace = e3.rank(streams, expected)
    assert ranked == expected and ranked is not expected and trace == []
    streams = [query(), query(('b',)), query(('a',))]
    ranked, trace = e3.rank(streams, baseline(streams))
    assert [h['chunk_id'] for h in ranked] == ['a', 'b']
    assert F(trace[0]['objective']) == F(1, 8)


def test_ranking_uses_no_gold_vectors_text_scores_search_or_model(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('ranking attempted forbidden access')
    monkeypatch.setattr(e3.diag.e1, 'Encoder', forbidden)
    monkeypatch.setattr(e3.diag.e1.service, 'search', forbidden)
    monkeypatch.setattr(e3.diag.e1, 'capture_query', forbidden)
    monkeypatch.setattr(socket, 'socket', forbidden)
    texts = ['original unfamiliar question', 'saved subquestion']
    streams = [query(('a',)), query(('b',))]
    capture = {'plans': {'unseen': {'B_decomposition': texts}}, 'queries': {
        e3.diag.e1.digest(t): {'trace': {'candidates': s}, 'vector': 'must not be read',
                              'cost': 'must not be read', 'relevance': 'must not be read'}
        for t, s in zip(texts, streams)}}
    snapshot = copy.deepcopy(capture)
    projected = e3.projected_streams(capture, 'unseen')
    expected = e3.rank(projected, baseline(projected))
    capture['queries'][e3.diag.e1.digest(texts[0])]['relevance'] = 'changed labels'
    assert e3.rank(e3.projected_streams(capture, 'unseen'), baseline(projected)) == expected
    capture['queries'][e3.diag.e1.digest(texts[0])]['relevance'] = snapshot['queries'][e3.diag.e1.digest(texts[0])]['relevance']
    assert capture == snapshot
    assert e3.rank(projected, baseline(projected)) == expected


def test_incomplete_or_changed_identities_and_bad_source_ranks_fail_closed():
    streams = [query(('a',)), query(('b',))]
    with pytest.raises(ValueError, match='full union differ'):
        e3.rank(streams, baseline(streams)[:1])
    changed = copy.deepcopy(streams)
    changed[1]['bm25'][0]['rank'] = 2
    with pytest.raises(ValueError, match='invalid saved'):
        e3.rank(changed, baseline(streams))
    changed = copy.deepcopy(streams)
    changed[1]['bm25'] += hits('b')
    with pytest.raises(ValueError, match='invalid saved'):
        e3.signals(changed)
    with pytest.raises(ValueError, match='original query missing'):
        e3.signals([])
    with pytest.raises(ValueError, match='both fixed channels'):
        e3.signals([{'bm25': []}])


def test_success_requires_all_registered_conditions_and_reports_regressions():
    def measured(rel2, rel1, facts):
        return {'20': {'recall_rel2': [rel2, 12], 'recall_rel1': [rel1, 17], 'required_facts_met': [facts, 5]}}
    data = {'de-3': {e3.BASELINE: measured(0, 1, 1), e3.METHOD: measured(2, 3, 2)},
            'other': {e3.BASELINE: measured(3, 4, 2), e3.METHOD: measured(3, 4, 2)}}
    assert e3.assess(data)['development_success'] is True
    data['other'][e3.METHOD] = measured(2, 4, 2)
    failed = e3.assess(data)
    assert failed['development_success'] is False
    assert failed['other_question_at20_losses'][0]['metric'] == 'recall_rel2'
    data['other'][e3.METHOD] = measured(3, 4, 2)
    data['de-3'][e3.METHOD] = measured(2, 3, 1)
    assert e3.assess(data)['checks']['de3_one_additional_required_fact'] is False
    data['de-3'][e3.METHOD] = measured(1, 3, 2)
    assert e3.assess(data)['checks']['de3_two_additional_rel2_units'] is False


def test_registration_rejects_a_different_digest(monkeypatch):
    monkeypatch.setattr(e3, 'SPEC_SHA', '0' * 64)
    with pytest.raises(ValueError, match='registration changed'):
        e3.registration()

"""Synthetic technical checks. No gold metrics or model/network requests."""
import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from contract import positive_price, rank, validate_ratings
from preflight import build_inputs, frozen_functions, load_capture, model_configuration
from model_metadata import inspect

SOURCE = Path(__file__).with_name('upstream').joinpath('e1_candidates.py.txt').read_bytes()


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.candidates = [
            {'chunk_id': 'x', 'sha256': 'source-a', 'rrf_rank': 1, 'text': 'The quantity cannot yet be estimated.'},
            {'chunk_id': 'y', 'sha256': 'source-b', 'rrf_rank': 2, 'text': 'No payments were received.'}]

    def test_exact_negative_and_uncertain_evidence_can_rank_high(self):
        rows = validate_ratings({'ratings': [
            {'chunk_id': 'x', 'relevance': 2, 'quote': 'cannot yet be estimated'},
            {'chunk_id': 'y', 'relevance': 3, 'quote': 'No payments were received.'}]}, self.candidates)
        self.assertEqual([c['chunk_id'] for c in rank(self.candidates, rows)], ['y', 'x'])
        self.assertTrue(all(r['evidence_valid'] for r in rows))

    def test_invented_or_normalized_quotes_are_not_confirmed(self):
        for quote in ('No payments WERE received.', ' ', 'No  payments were received.', 'payments were made'):
            rows = validate_ratings({'ratings': [{'chunk_id': 'y', 'relevance': 3, 'quote': quote}]}, self.candidates[1:])
            self.assertFalse(rows[0]['evidence_valid'])
            self.assertEqual(rows[0]['effective_relevance'], 1)
            self.assertEqual(rows[0]['relevance'], 3)

    def test_missing_duplicate_foreign_and_wrongly_typed_ratings_fail(self):
        good = {'chunk_id': 'x', 'relevance': 1, 'quote': ''}
        for rows in ([], [good, good], [{**good, 'chunk_id': 'foreign'}], [{**good, 'relevance': True}],
                     [{**good, 'relevance': '2'}], [{**good, 'relevance': 4}], [{**good, 'quote': 'extra'}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_ratings({'ratings': rows}, self.candidates[:1])

    def test_tied_model_scores_keep_frozen_rrf_order(self):
        ratings = [{'chunk_id': c['chunk_id'], 'effective_relevance': 2} for c in self.candidates]
        self.assertEqual(rank(list(reversed(self.candidates)), ratings), self.candidates)
        with self.assertRaises(ValueError):
            rank(self.candidates, ratings[:1])

    def test_explicit_finite_prices_required(self):
        for value in (None, '', 'NaN', 'Infinity', '-1', '0', 'guess'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                positive_price(value)
        self.assertEqual(str(positive_price('0.75')), '0.75')

    def test_default_workflow_prices_do_not_create_configuration(self):
        report = model_configuration({})
        self.assertGreaterEqual(len(report['problems']), 3)
        self.assertFalse(report['api_key_configured'])
        self.assertEqual(report['inference_requests'], 0)
        env = {'OI_MODEL_BASE_URL': 'https://example.invalid/v1', 'OI_MODEL_API_KEY': 'DO-NOT-EXPORT',
               'OI_MODEL_A': 'small-instruct-2026-10-01'}
        report = model_configuration(env)
        self.assertTrue(any('prices' in p.lower() for p in report['problems']))
        self.assertNotIn('DO-NOT-EXPORT', json.dumps(report))
        env['OI_MODEL_PRICES'] = 'small-instruct-2026-10-01=0.25/2'
        report = model_configuration(env)
        self.assertEqual(report['problems'], [])
        self.assertFalse(report['endpoint_probed'])

    def test_model_metadata_missing_configuration_never_contacts_network(self):
        with patch('urllib.request.build_opener') as opener:
            report = inspect({})
        opener.assert_not_called()
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(report['inference_requests'], 0)

    def test_model_metadata_can_admit_unlisted_official_snapshot_by_free_get(self):
        env = {'OI_MODEL_BASE_URL': 'https://example.invalid/v1', 'OI_MODEL_API_KEY': 'never-export',
               'OI_MODEL_A': 'gpt-5.4-mini', 'OI_MODEL_PRICES': 'gpt-5.4-mini=0.75/4.5'}
        calls = []
        class Response:
            def __init__(self, data): self.data = data
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self, limit): return json.dumps(self.data).encode()
        class Opener:
            def open(self, request, timeout):
                calls.append(request)
                return Response({'data': [{'id': 'gpt-5.4-mini'}]} if request.full_url.endswith('/models') else
                                {'id': 'gpt-5.4-mini-2026-03-17', 'created': 1})
        with patch('urllib.request.build_opener', return_value=Opener()):
            report = inspect(env)
        self.assertEqual(report['status'], 'METADATA_READY')
        self.assertTrue(all(r.get_method() == 'GET' for r in calls))
        self.assertNotIn('never-export', json.dumps(report))
        self.assertEqual(report['inference_requests'], 0)

    def test_unavailable_snapshot_blocks_without_model_substitution(self):
        env = {'OI_MODEL_BASE_URL': 'https://example.invalid/v1', 'OI_MODEL_API_KEY': 'never-export',
               'OI_MODEL_A': 'gpt-5.4-mini', 'OI_MODEL_PRICES': 'gpt-5.4-mini=0.75/4.5'}
        with patch('urllib.request.build_opener') as factory:
            factory.return_value.open.side_effect = urllib.error.HTTPError('https://example.invalid', 404, 'not found', {}, None)
            report = inspect(env)
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(report['inference_requests'], 0)
        self.assertEqual(factory.return_value.open.call_count, 1)

    def test_frozen_e1_functions_preserve_late_single_channel_candidate(self):
        f = frozen_functions(SOURCE)
        first = [{'sha256': 'a', 'chunk_id': 'a' + str(i), 'rank': i} for i in range(1, 51)]
        second = [{'sha256': 'b', 'chunk_id': 'b' + str(i), 'rank': i} for i in range(1, 51)]
        records = {f['digest']('original'): {'trace': {'candidates': {'bm25': first, 'cosine': first}}},
                   f['digest']('extra'): {'trace': {'candidates': {'bm25': second, 'cosine': []}}}}
        result = f['candidates'](['original', 'extra'], records, None, 60)
        self.assertEqual(len(result['pool']), 100)
        self.assertIn('b50', {r['chunk_id'] for r in result['ranking']})
        self.assertEqual(result['ranking'][0]['chunk_id'], 'a1')
        with self.assertRaises(ValueError):
            bad = copy.deepcopy(records)
            bad[f['digest']('extra')]['trace']['candidates']['bm25'][0]['rank'] = 9
            f['candidates'](['original', 'extra'], bad, None, 60)

    def test_missing_or_tampered_e1_archive_blocks_or_fails(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'missing.zip'
            with self.assertRaises(FileNotFoundError):
                load_capture(path, SOURCE, {})
            path.write_bytes(b'not the frozen ZIP')
            with self.assertRaises(ValueError):
                load_capture(path, SOURCE, {'e1_zip_sha256': '0' * 64})

    def test_chunk_texts_must_match_full_frozen_candidate_identity(self):
        f = frozen_functions(SOURCE)
        records = {f['digest']('unseen question'): {'query': 'unseen question', 'trace': {'candidates': {
            'bm25': [{'sha256': 'source-a', 'chunk_id': 'a', 'rank': 1}],
            'cosine': [{'sha256': 'source-b', 'chunk_id': 'b', 'rank': 1}]}}}}
        cap = {'queries': records, 'plans': {'test': {'A_original': ['unseen question'], 'B_decomposition': ['unseen question']}}}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'index.sqlite3'
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE chunks(chunk_id TEXT,sha256 TEXT,text TEXT)')
                db.executemany('INSERT INTO chunks VALUES(?,?,?)', [('a', 'source-a', 'An uncertain result.'), ('b', 'source-b', 'A negative result.')])
            inputs, summaries = build_inputs(cap, SOURCE, path, {'test': 2})
            self.assertEqual(summaries['test']['candidates'], 2)
            self.assertEqual(inputs['test']['question'], 'unseen question')
            with self.assertRaises(ValueError):
                build_inputs(cap, SOURCE, path, {'test': 1})
            with sqlite3.connect(path) as db:
                db.execute("UPDATE chunks SET sha256='foreign' WHERE chunk_id='b'")
            with self.assertRaises(ValueError):
                build_inputs(cap, SOURCE, path, {'test': 2})


if __name__ == '__main__':
    unittest.main()

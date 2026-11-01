"""Exercise the real adapter/_post HTTP path with a mocked urllib opener."""
import copy
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from budget import BudgetStop, Guard, digest, model_for
from probe import select

AUTH = json.loads(Path(__file__).with_name('MODEL_AUTHORIZATION.json').read_text())
ENV = {'OI_MODEL_BASE_URL': 'https://api.openai.com/v1', 'OI_MODEL_API_KEY': 'sensitive-test-key',
       'OI_MODEL_A': 'gpt-5.4-mini', 'OI_MODEL_PRICES': 'gpt-5.4-mini=0.75/4.5'}
MESSAGES = [{'role': 'user', 'content': 'A purely synthetic unrelated question.'}]


def response(*, usage=True, content='{"ok":true}', cached=0):
    data = {'model': 'gpt-5.4-mini', 'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
    if usage:
        data['usage'] = {'prompt_tokens': 30, 'completion_tokens': 10, 'prompt_tokens_details': {'cached_tokens': cached}}
    return data


class Reply:
    status = 200
    headers = {'x-request-id': 'synthetic-id', 'authorization': 'sensitive-test-key'}
    def __init__(self, data): self.data = json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, n): return self.data[:n]


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.guard = Guard(self.root, AUTH, secret=ENV['OI_MODEL_API_KEY'])
        self.guard.purpose = 'regular/test'
        self.calls = []

    def run_path(self, sequence, *, guard=None, probe=False, callback=None):
        guard = guard or self.guard
        sequence = list(sequence)
        class Opener:
            def open(inner, request, timeout):
                self.calls.append(request)
                # Assert durable reservation and request exist before the actual HTTP path.
                saved = json.loads(guard.path.read_text())
                self.assertEqual(saved['attempts'][-1]['state'], 'RESERVED')
                self.assertTrue((self.root / saved['attempts'][-1]['evidence']).exists())
                if callback: callback(request)
                item = sequence.pop(0)
                if isinstance(item, Exception): raise item
                return Reply(item)
        with patch('urllib.request.build_opener', return_value=Opener()):
            return model_for('gpt-5.4-mini', AUTH, guard, ENV, probe=probe, sleep=lambda _: None).complete(MESSAGES)

    def test_real_adapter_post_records_bounded_usage_and_safe_evidence(self):
        self.run_path([response(cached=10)])
        self.assertEqual(self.calls[0].full_url, AUTH['endpoint'])
        self.assertEqual(self.calls[0].get_method(), 'POST')
        self.assertEqual(self.calls[0].get_header('Authorization'), 'Bearer sensitive-test-key')
        body = json.loads(self.calls[0].data)
        self.assertEqual(body['max_completion_tokens'], 4096)
        self.assertEqual(body['reasoning_effort'], 'none')
        totals = self.guard.totals()
        self.assertEqual(totals['http_attempts'], 1)
        self.assertEqual(Decimal(totals['reported_cost_usd']), (Decimal(20)*Decimal('.75')+Decimal(10)*Decimal('.075')+Decimal(10)*Decimal('4.5'))/1000000)
        self.assertEqual(totals['unresolved_reservations_usd'], '0')
        for p in self.root.rglob('*.json'):
            self.assertNotIn('sensitive-test-key', p.read_text())

    def test_insufficient_budget_stops_before_network(self):
        auth = copy.deepcopy(AUTH); auth['maximum_total_usd'] = '0.001'
        guard = Guard(self.root/'small', auth); guard.purpose = 'regular/test'
        with patch('urllib.request.build_opener') as opener, self.assertRaises(BudgetStop):
            model_for('gpt-5.4-mini', AUTH, guard, ENV).complete(MESSAGES)
        opener.assert_not_called()
        self.assertEqual(guard.totals()['http_attempts'], 0)

    def test_timeout_retry_preserves_first_reservation_and_reserves_second(self):
        self.run_path([urllib.error.URLError('synthetic timeout'), response()])
        self.assertEqual(len(self.calls), 2)
        self.assertGreater(Decimal(self.guard.totals()['unresolved_reservations_usd']), 0)
        self.assertEqual([a['state'] for a in self.guard.state['attempts']], ['TRANSPORT_ERROR', 'RESPONSE'])

    def test_http_429_and_500_retries_are_individually_reserved(self):
        def error(code):
            return urllib.error.HTTPError(AUTH['endpoint'], code, 'synthetic', {'Retry-After': '0'}, io.BytesIO(b'{"error":{"message":"temporary"}}'))
        self.run_path([error(429), error(500), response()])
        self.assertEqual(self.guard.totals()['http_attempts'], 3)
        self.assertGreater(Decimal(self.guard.totals()['unresolved_reservations_usd']), 0)

    def test_parameter_fallback_passes_the_guard_again(self):
        err = urllib.error.HTTPError(AUTH['endpoint'], 400, 'synthetic', {}, io.BytesIO(b'{"error":{"message":"temperature is unsupported"}}'))
        self.run_path([err, response()])
        first, second = [json.loads(r.data) for r in self.calls]
        self.assertEqual(first['temperature'], 0)
        self.assertNotIn('temperature', second)
        self.assertEqual(self.guard.totals()['http_attempts'], 2)

    def test_missing_or_oversized_usage_retains_reservation_and_stops(self):
        for data in (response(usage=False), {**response(), 'usage': {'prompt_tokens': 1, 'completion_tokens': 4097}}):
            with self.subTest(data=data), self.assertRaises(BudgetStop):
                self.run_path([data])
        self.assertEqual(self.guard.totals()['http_attempts'], 2)
        self.assertEqual(self.guard.totals()['reported_cost_usd'], '0')

    def test_24_attempt_limit_and_model_switch_are_blocked_before_post(self):
        self.guard.state['attempts'] = [{'purpose': 'regular/test', 'state': 'RESPONSE', 'reservation_usd': '0'}]*24
        with patch('urllib.request.build_opener') as opener, self.assertRaises(BudgetStop):
            model_for('gpt-5.4-mini', AUTH, self.guard, ENV).complete(MESSAGES)
        opener.assert_not_called()
        self.guard.state['attempts'] = []
        self.guard.selected_model = 'gpt-5.4-mini-2026-03-17'
        with self.assertRaises(BudgetStop): self.run_path([response()])

    def test_probe_404_selects_only_authorized_alias_without_inference_retry(self):
        err = urllib.error.HTTPError(AUTH['endpoint'], 404, 'not found', {}, io.BytesIO(b'{"error":{"code":"model_not_found","message":"The model does not exist"}}'))
        with patch('urllib.request.build_opener') as factory:
            factory.return_value.open.side_effect = err
            result = select(AUTH, self.guard, ENV)
        self.assertEqual(factory.return_value.open.call_count, 1)
        self.assertEqual(result['chosen_model'], 'gpt-5.4-mini')
        self.assertFalse(result['immutable_snapshot'])
        with self.assertRaises(BudgetStop): select(AUTH, self.guard, ENV)

    def test_probe_server_error_cannot_retry_or_fall_back(self):
        err = urllib.error.HTTPError(AUTH['endpoint'], 500, 'server error', {}, io.BytesIO(b'{"error":{"message":"temporary"}}'))
        with patch('urllib.request.build_opener') as factory, self.assertRaises(BudgetStop):
            factory.return_value.open.side_effect = err
            select(AUTH, self.guard, ENV)
        self.assertEqual(factory.return_value.open.call_count, 1)
        self.assertFalse((self.root/'model-selection.json').exists())

    def test_interrupted_attempt_is_not_repeated_on_reload(self):
        self.guard.state['attempts'] = [{'purpose': 'regular/test', 'state': 'RESERVED', 'reservation_usd': '.01'}]
        self.guard.persist()
        restored = Guard(self.root, AUTH); restored.purpose = 'regular/test'
        with patch('urllib.request.build_opener') as opener, self.assertRaises(BudgetStop):
            model_for('gpt-5.4-mini', AUTH, restored, ENV).complete(MESSAGES)
        opener.assert_not_called()


if __name__ == '__main__':
    unittest.main()

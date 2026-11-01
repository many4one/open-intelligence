"""No retrieval or gold evaluation: check absent and untrusted input rejection."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('e4_preflight', Path(__file__).with_name('preflight.py'))
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class PreflightTests(unittest.TestCase):
    def test_missing_explicit_index_blocks_without_evaluation(self):
        with tempfile.TemporaryDirectory() as d:
            r = preflight.check(Path(d) / 'absent.sqlite3')
        self.assertEqual(r['status'], 'BLOCKED')
        self.assertEqual(r['regular_full_evaluations'], 0)
        self.assertIsNone(r['e4_gold_metrics'])

    def test_untrusted_index_is_rejected_before_sqlite_processing(self):
        with tempfile.TemporaryDirectory() as d:
            index = Path(d) / 'index.sqlite3'
            index.write_bytes(b'not the authorized baseline')
            r = preflight.check(index)
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('authorized public baseline', r['reason'])
        self.assertFalse(r['e4_rankings_generated'])

    def test_changed_frozen_input_stops_before_index_admission(self):
        with patch.object(preflight, 'digest', return_value='0' * 64):
            r = preflight.check()
        self.assertEqual(r['status'], 'FAIL')
        self.assertIn('queries_sha256', r['reason'])


if __name__ == '__main__':
    unittest.main()

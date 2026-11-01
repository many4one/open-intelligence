import copy
import json
from pathlib import Path
import tempfile
import unittest

from budget import BudgetStop, digest, save
from evaluate import existing_metrics, go_gate, verify_freeze
from rank_passages import complete_batch


class RankingTests(unittest.TestCase):
    def test_saved_successful_batch_is_reused_without_a_model_request(self):
        chunks = [{'chunk_id': 'a', 'text': 'No amount is known.', 'sha256': 'source', 'rrf_rank': 1}]
        question, prompt = 'What is known?', 'Synthetic instruction'
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            key = digest(json.dumps({'question': question, 'candidates': chunks}, sort_keys=True, ensure_ascii=False).encode())
            saved = {'input_sha256': key, 'successful_evidence_sha256': 'existing', 'ratings': [
                {'chunk_id': 'a', 'relevance': 3, 'quote': 'No amount is known.', 'evidence_valid': True, 'effective_relevance': 3}]}
            save(root/'batch.json', saved)
            class Guard:
                state = {'attempts': [{'evidence_sha256': 'existing'}]}
            class Model:
                def complete(self, messages): raise AssertionError('must not pay twice')
            self.assertEqual(complete_batch(Guard(), Model(), 'regular/test', question, chunks, prompt, root/'batch.json'), saved)
            chunks[0]['text'] = 'Changed text'
            with self.assertRaises(BudgetStop):
                complete_batch(Guard(), Model(), 'regular/test', question, chunks, prompt, root/'batch.json')

    def test_gold_freeze_rejects_changed_rating_before_evaluation(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d); (out/'ratings.json').write_text('fixed')
            save(out/'ranking-freeze.json', {'status': 'PASS', 'gold_loaded': False, 'files_sha256': {'ratings.json': digest(b'fixed')}})
            verify_freeze(out)
            (out/'ratings.json').write_text('altered')
            with self.assertRaises(ValueError): verify_freeze(out)

    def test_registered_gate_needs_both_de3_gains_and_protected_questions(self):
        base = {'recall_rel2': [1, 3], 'required_facts_met': [1, 2]}
        metrics = {q: {'baseline': copy.deepcopy(base), 'e5a': copy.deepcopy(base)} for q in ('de-1', 'de-3', 'de-4')}
        self.assertEqual(go_gate(metrics)['decision'], 'NO-GO')
        metrics['de-3']['e5a'] = {'recall_rel2': [2, 3], 'required_facts_met': [2, 2]}
        self.assertEqual(go_gate(metrics)['decision'], 'GO')
        metrics['de-4']['e5a']['required_facts_met'][0] = 0
        self.assertEqual(go_gate(metrics)['decision'], 'NO-GO')

    def test_existing_evaluator_preserves_table_and_split_span_semantics(self):
        f = existing_metrics()
        self.assertEqual(f.span_ranks([['a', 'b']], {'a': 1}), {'lenient': 1, 'strict': None})
        rows = [{'span_id': 'one', 'fact_id': 'fact', 'doc_id': 'doc', 'table_id': 'table', 'relevance': 2,
                 'chunk_runs': [['a']], 'ranks': {'test': {'lenient': 1}}},
                {'span_id': 'two', 'fact_id': 'fact', 'doc_id': 'doc', 'table_id': 'table', 'relevance': 2,
                 'chunk_runs': [['b']], 'ranks': {'test': {'lenient': None}}}]
        q = {'required_facts_proposals': {'owner': [['fact']]}}
        m = f.question_metrics(q, rows, ['a'], set(), 'test', 20)
        self.assertEqual(m['recall_rel2'], [1, 1])
        self.assertEqual(m['required_facts_met'], [1, 1])

"""Offline checks for shared vectors and the comparison's most error-prone boundaries."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_common import FrozenEncoder, load_queries
from quality_report import stage, decide, metrics_at_50, gold_eval
from open_intelligence.documents.embeddings import profile_digest


class QualityTests(unittest.TestCase):
    def test_query_bytes_and_profile_fail_closed(self):
        model = {'model': 'test', 'digest': 'a' * 64, 'revision': 'r', 'dimensions': 4,
                 'query_prefix': 'query: ', 'document_prefix': '', 'max_tokens': 32}
        digest = profile_digest(model)
        blob = struct.pack('<4f', 1, 0, 0, 0)
        data = {'model': model, 'profile_digest': digest, 'queries': {'test': {'question': 'q',
                'float32_le_hex': blob.hex(), 'sha256': hashlib.sha256(blob).hexdigest()}}}
        with tempfile.TemporaryDirectory() as d, patch('quality_common.parameters', return_value={'questions': ['test']}), \
                patch('quality_common.read_chunks', return_value=({}, [{'embedding_profile': {'profile_digest': digest, 'dimensions': 4}}])):
            path = Path(d) / 'queries.json'
            path.write_text(json.dumps(data))
            loaded = load_queries(path, 'unused')
            encoder = FrozenEncoder(loaded)
            self.assertEqual(struct.pack('<4f', *encoder.encode_query('q')), blob)
            with self.assertRaises(AssertionError):
                encoder.encode_documents(['forbidden'])
            for key, value in [('sha256', '0' * 64), ('float32_le_hex', struct.pack('<4f', 0, 1, 0, 0).hex())]:
                changed = copy.deepcopy(data)
                changed['queries']['test'][key] = value
                path.write_text(json.dumps(changed))
                with self.assertRaises(ValueError):
                    load_queries(path, 'unused')
            data['profile_digest'] = 'b' * 64
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_queries(path, 'unused')

    def test_candidate_cutoff_fusion_cutoff_and_rank_cutoff_are_distinct(self):
        runs = [['one', 'two']]
        self.assertEqual(stage([], set(), None), 'representation_gap')
        self.assertEqual(stage(runs, {'other'}, None), 'outside_top50_channel_candidates')
        self.assertEqual(stage(runs, {'one'}, None), 'fusion_cutoff_at_50')
        self.assertEqual(stage(runs, {'one'}, 21), 'ranking_21_to_50')
        self.assertEqual(stage(runs, {'one'}, 20), 'found_at_20')

    def test_extension_to_50_keeps_question_specific_ranks_and_table_grouping(self):
        questions = [{'id': q, 'required_facts_proposals': {'owner': [['f']]}} for q in ('a', 'b')]
        row = {'span_id': 'G1', 'doc_id': 'D1', 'table_id': 'table', 'fact_id': 'f', 'relevance': 2,
               'question_ids': ['a', 'b'], 'chunk_runs': [['chunk']], 'ambiguous': False,
               'ranks': {'semantic': {'lenient': 25, 'strict': 25}},
               'ranks_by_question': {'a': {'semantic': {'lenient': 1, 'strict': 1}},
                                     'b': {'semantic': {'lenient': 25, 'strict': 25}}}}
        rows = [row, {**copy.deepcopy(row), 'span_id': 'G2'}]  # two cells, one table unit
        result = {'spans': rows, 'metrics': {}}
        rankings = {'rankings': {q: {'semantic': [{'chunk_id': 'chunk'}]} for q in ('a', 'b')}}
        for q in questions:
            qrows = [{**r, 'ranks': r['ranks_by_question'][q['id']]} for r in rows]
            m = gold_eval.question_metrics(q, qrows, ['chunk'], set(), 'semantic', 20)
            result['metrics'][q['id']] = {'semantic': {'20': m}}
        metrics = metrics_at_50(result, rankings, questions, [])
        self.assertEqual(metrics['a']['semantic']['20']['recall_rel2'], [1, 1])
        self.assertEqual(metrics['b']['semantic']['20']['recall_rel2'], [0, 1])
        self.assertEqual(metrics['b']['semantic']['50']['recall_rel2'], [1, 1])

    def test_technical_success_or_ties_do_not_recommend_adoption(self):
        m = {'recall_rel2': [1, 2], 'recall_rel1': [1, 2], 'required_facts_met': [1, 2]}
        methods = {name: {'20': copy.deepcopy(m), '50': copy.deepcopy(m)} for name in ('words-any', 'semantic', 'hybrid')}
        candidate = {name: copy.deepcopy(methods[ref]) for name, ref in [('bm25', 'words-any'), ('knn', 'semantic'), ('hybrid', 'hybrid')]}
        data = {'de-3': {'sqlite': methods, 'opensearch': candidate}}
        self.assertEqual(decide(data), 'Experiment beenden')
        candidate['bm25']['20']['recall_rel1'] = [2, 2]
        self.assertEqual(decide(data), 'Weitere gezielte Untersuchung erforderlich')


if __name__ == '__main__':
    unittest.main()

"""Synthetic technical checks only: no regular E4 gold evaluation."""
import importlib.util
from pathlib import Path
import sqlite3
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieve import documents, retrieve, passage_scores
from evaluate import existing_metrics, go_gate
from open_intelligence.documents.index import SCHEMA, EMBEDDING_SCHEMA


def seed():
    return [{'rank': n, 'sha256': f'{n:064x}', 'chunk_id': 'seed-' + str(n)} for n in range(1, 51)]


class RetrievalTests(unittest.TestCase):
    def test_all_fifty_documents_remain_candidates(self):
        docs = documents(seed())
        self.assertEqual(len(docs), 50)
        self.assertEqual(docs[-1]['best_seed_rank'], 50)
        self.assertAlmostEqual(docs[0]['document_score'], 1)
        self.assertAlmostEqual(docs[-1]['document_score'], 61 / 110)

    def test_extra_hits_do_not_inflate_document_score(self):
        hits = seed()
        hits[1]['sha256'] = hits[0]['sha256']
        docs = documents(hits)
        self.assertEqual(len(docs), 49)
        self.assertEqual(docs[0]['document_score'], 1)
        self.assertEqual(docs[0]['seed_hits'], 2)

    def test_real_fts_and_existing_cosine_find_additional_passage_only_in_candidates(self):
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            db.executescript(EMBEDDING_SCHEMA)
            for n, h in enumerate(seed(), 1):
                db.execute('INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (n, h['chunk_id'], h['sha256'], 0, 'routine words', '[]', '', '[]', '[]', None, None, None, None))
                db.execute('INSERT INTO embeddings VALUES (?,?)', (n, struct.pack('<2f', -1, 0)))
            for rid, cid, sha in [(51, 'additional', seed()[-1]['sha256']), (52, 'outside', 'f' * 64)]:
                db.execute('INSERT INTO chunks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (rid, cid, sha, 1, 'needle passage', '[]', '', '[]', '[]', None, None, None, None))
                db.execute('INSERT INTO embeddings VALUES (?,?)', (rid, struct.pack('<2f', 1, 0)))
            result = retrieve(db, seed(), 'needle', [1., 0.])
        self.assertEqual(result['top20'][0]['chunk_id'], 'additional')
        self.assertNotIn('outside', [r['chunk_id'] for r in result['passages']])
        self.assertEqual(len(result['top20']), 20)
        self.assertEqual(result['budget']['candidate_documents'], 50)
        self.assertEqual(result['budget']['chunk_text_reads'], 51)
        self.assertEqual(result['budget']['vector_reads'], 51)
        self.assertEqual(result['budget']['additional_chunk_text_reads_beyond_seed'], 1)
        self.assertEqual(result['top20'][0]['lexical_rank'], 1)
        self.assertEqual(result['top20'][0]['semantic_rank'], 1)

    def test_rank_ties_are_deterministic_and_missing_lexical_is_zero(self):
        rows = [{'id': 2, 'chunk_id': 'b', 'sha256': 'a', 'sequence': 1},
                {'id': 1, 'chunk_id': 'a', 'sha256': 'a', 'sequence': 0}]
        docs = [{'sha256': 'a', 'document_rank': 1, 'document_score': 1}]
        a = passage_scores(rows, [], {1: 0.5, 2: 0.5}, docs)
        b = passage_scores(list(reversed(rows)), [], {2: 0.5, 1: 0.5}, docs)
        self.assertEqual(a, b)
        self.assertEqual(a[0]['chunk_id'], 'a')
        self.assertEqual(a[0]['passage_score'], 0.5)
        self.assertAlmostEqual(a[0]['score'], 0.6)

    def test_existing_metric_functions_preserve_split_span_and_table_rules(self):
        f = existing_metrics()
        self.assertEqual(f.span_ranks([['a', 'b']], {'a': 1, 'b': 25}), {'lenient': 1, 'strict': 25})
        q = {'required_facts': [['f']]}
        row = {'span_id': 'synthetic-1', 'doc_id': 'd', 'table_id': 't', 'fact_id': 'f', 'relevance': 2,
               'chunk_runs': [['a']], 'ambiguous': False, 'ranks': {'test': {'lenient': 1, 'strict': 1}}}
        m = f.question_metrics(q, [row, {**row, 'span_id': 'synthetic-2'}], ['a'], set(), 'test', 20)
        self.assertEqual(m['recall_rel2'], [1, 1])
        self.assertEqual(m['required_facts_met'], [1, 1])

    def test_go_needs_both_de3_improvements_and_no_protected_regression(self):
        def m(r, f):
            return {'recall_rel2': [r, 9], 'required_facts_met': [f, 4]}
        data = {q: {'baseline': m(1, 1), 'e4': m(1, 1)} for q in ('de-1', 'de-3', 'de-4')}
        data['de-3']['e4'] = m(2, 2)
        self.assertEqual(go_gate(data)['decision'], 'GO')
        data['de-1']['e4'] = m(0, 1)
        self.assertEqual(go_gate(data)['decision'], 'NO-GO')
        data['de-1']['e4'] = m(1, 1)
        data['de-3']['e4'] = m(2, 1)
        self.assertEqual(go_gate(data)['decision'], 'NO-GO')


if __name__ == '__main__':
    unittest.main()

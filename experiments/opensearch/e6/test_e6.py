import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import round_robin, documents
from report import evaluate

class E6Tests(unittest.TestCase):
    def test_document_availability_does_not_count_as_output_passage(self):
        q = {'id':'q','required_facts_proposals':{'owner':[['f']]}}
        rows = [{'span_id':'G1','doc_id':'doc','fact_id':'f','table_id':None,'question_ids':['q'],
                 'relevance':2,'chunk_runs':[['a','b']],'ambiguous':False}]
        m = evaluate(q, rows, [{'chunk_id':'unrelated','rank':1,'sha256':'doc'}], [])
        self.assertEqual(m['20']['recall_rel2'], [0,1])
        self.assertEqual(m['20']['required_facts_met'], [0,1])
        m = evaluate(q, rows, [{'chunk_id':'a','rank':1},{'chunk_id':'b','rank':21}], [])
        # Existing evaluator is lenient: one chunk is enough; strict ranks stay separate.
        self.assertEqual(m['20']['recall_rel2'], [1,1])
        self.assertEqual(m['50']['recall_rel2'], [1,1])

    def test_round_robin_retains_local_and_document_ranks_with_fixed_output_budget(self):
        pools = [[{'chunk_id':str(d)+'-'+str(i), 'rank':i+1,'sha256':str(d),'score':100-i}
                  for i in range(50)] for d in range(20)]
        output = round_robin(pools)
        self.assertEqual(len(output), 50)
        self.assertEqual(output[20]['chunk_id'], '0-1')
        self.assertEqual(output[20]['local_rank'], 2)
        self.assertEqual(output[20]['document_rank'], 1)
        self.assertEqual(len(documents(output)), 20)

if __name__ == '__main__': unittest.main()

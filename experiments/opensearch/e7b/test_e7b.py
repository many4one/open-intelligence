import unittest
from analysis import loss_stage,match_existing

class E7bTests(unittest.TestCase):
    def test_full_wording_split_is_not_single_chunk(self):
        span={'quote':'alpha beta gamma delta'}
        result=match_existing(span,[{'chunk_id':'a','text':'alpha beta'},{'chunk_id':'b','text':'gamma delta'}])
        self.assertEqual(result['single_chunk_ids'],[])
        self.assertEqual(result['representation'],'split_across_chunks')
        self.assertEqual(result['chunk_runs'],[['a','b']])

    def test_candidate_cutoff_and_top20_selection_are_distinct(self):
        self.assertEqual(loss_stage(True,[['a']],True,51),'top50_candidate_cutoff')
        self.assertEqual(loss_stage(True,[['a']],True,21),'ranking_21_50_outside_top20')
        self.assertEqual(loss_stage(True,[['a']],True,None),'no_complete_lexical_match_before_top50')
        self.assertEqual(loss_stage(True,[['a']],False,1),'index_membership_missing')

    def test_missing_middle_words_never_become_a_full_match(self):
        result=match_existing({'quote':'alpha beta gamma'},[{'chunk_id':'a','text':'alpha'},{'chunk_id':'b','text':'gamma'}])
        self.assertEqual(result['chunk_runs'],[])
        self.assertFalse(result['single_chunk_ids'])

if __name__=='__main__':unittest.main()

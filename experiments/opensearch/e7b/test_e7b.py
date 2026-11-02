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


class RepresentationTests(unittest.TestCase):
    def test_windows_preserve_all_characters_and_registered_overlap(self):
        from build_chunks import windows,MAXIMUM,OVERLAP
        text=('alpha beta gamma\n'*210)+'last'
        intervals=list(windows(text,0,len(text)))
        self.assertEqual(intervals[0][0],0)
        self.assertEqual(intervals[-1][1],len(text))
        self.assertTrue(all(0<b-a<=MAXIMUM for a,b in intervals))
        self.assertTrue(all(intervals[i-1][1]-a==OVERLAP for i,(a,b) in enumerate(intervals) if i))
        self.assertEqual(set(range(len(text))),{i for a,b in intervals for i in range(a,b)})

    def test_only_proven_artifacts_removed_and_raw_mapping_roundtrips(self):
        from build_chunks import clean_reading,raw_spans
        text='body HEADER\ffootnote body'
        edges=[{'identified':True,'ranges':[[5,11]],'evidence':{'pdf':'proof'}},
               {'identified':False,'ranges':[[12,20]],'evidence':{}}]
        cleaned,mapping,proof=clean_reading(text,edges)
        self.assertEqual(cleaned,'body \ffootnote body')
        self.assertEqual(len(proof),1)
        self.assertEqual(''.join(text[a:b] for a,b in raw_spans(mapping,0,len(cleaned))),cleaned)

    def test_overlapping_export_cover_never_joins_missing_words(self):
        from compare import cover_interval
        text='alpha beta gamma delta'
        records=[{'chunk_id':'a','text_start':0,'text_end':10},{'chunk_id':'b','text_start':6,'text_end':len(text)}]
        self.assertEqual(cover_interval(text,0,len(text),records),['a','b'])
        records[1]['text_start']=17
        self.assertEqual(cover_interval(text,0,len(text),records),[])

    def test_best_complete_overlap_cover_is_separate_from_single_passage(self):
        from compare import match_new
        from analysis import gold
        text='alpha beta gamma delta'
        records=[{'chunk_id':cid,'text_start':a,'text_end':b,'text':text[a:b],
                  'document':{'locator':{'view':'layout'}}}
                 for cid,a,b in [('a',0,10),('b',6,len(text)),('c',0,len(text))]]
        ranking={'full_rankings':{'q':[{'chunk_id':'a','rank':1},{'chunk_id':'b','rank':2},{'chunk_id':'c','rank':60}]}}
        match=match_new({'quote':text,'question_ids':['q']},records,{'layout':{'text':text}},ranking)
        self.assertEqual(match['single_chunk_ids'],['c'])
        self.assertFalse(match['ambiguous'])
        self.assertEqual(gold.span_ranks(match['chunk_runs'],{'a':1,'b':2,'c':60})['strict'],2)
        gap=match_new({'quote':text,'question_ids':['q']},[records[0],{**records[1],'text_start':17,'text':text[17:]}],{'layout':{'text':text}},ranking)
        self.assertEqual(gap['chunk_runs'],[])
        self.assertFalse(gap['single_chunk_ids'])

if __name__=='__main__':unittest.main()

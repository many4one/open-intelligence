"""Synthetic-only contracts. Never read the real documents or gold."""
import unittest
from common import BUDGET, sha
from hierarchy import build, passage, source_piece, deduplicate, eligible, split_intervals
from search import query_body, wrap_a0

def fixture():
    text = '1. Results\n\nTable 1: Budget\nYear  Value\n2024  17\n\n' + ('A long paragraph with useful information. '*90) + '\fContinuation of the paragraph.\n\n2. Outlook\n\nMore text.'
    ff = text.index('\f')
    segments = [{'start':0,'end':ff,'pages':[1]},{'start':ff+1,'end':len(text),'pages':[2]}]
    layout = {'text':text,'sha256':sha(text.encode()),'segments':segments}
    reading = {'text':text,'sha256':sha(text.encode()),'raw_text':text,'raw_sha256':sha(text.encode()),
        'raw_segments':segments,'to_raw':list(range(len(text))),'removed_artifacts':[]}
    views = {'example':{'layout':layout,'reading_bridge':reading}}
    doc = {'doc_id':'example','sha256':'a'*64,'source_url':'https://example.invalid/original.pdf'}
    return views,doc

class Contracts(unittest.TestCase):
    def test_source_slices_budget_and_real_page_boundary(self):
        views,d = fixture(); coarse,fine = build(views,[d])
        self.assertEqual({1,2},{n for p in coarse for n in p['pages']})
        self.assertTrue(any(p['pages']==[1,2] for p in fine))
        self.assertTrue(all(len(p['text'])<=BUDGET for p in fine))
        for p in fine:
            self.assertEqual(p['text'],'\n'.join(x['text'] for x in p['pieces']))
            for x in p['pieces']:
                raw = views['example'][x['view']].get('raw_text',views['example'][x['view']]['text'])
                self.assertEqual(x['text'],''.join(raw[a:b] for a,b in x['raw_export_spans']))

    def test_document_numbers_do_not_drive_algorithm(self):
        views,d = fixture(); _,a = build(views,[d]); d2 = {**d,'doc_id':'different'}
        _,b = build({'different':views['example']},[d2])
        self.assertEqual([(p['text'],p['pages'],p['kind']) for p in a],[(p['text'],p['pages'],p['kind']) for p in b])

    def test_table_context_is_an_exact_source_piece(self):
        views,d = fixture(); _,fine = build(views,[d])
        self.assertTrue(any('Table 1: Budget' in p['text'] and '2024  17' in p['text'] for p in fine))
        p = passage(views,d,'layout',[(0,10),(15,30)],'synthetic')
        self.assertEqual(2,len(p['pieces']))

    def test_clean_reading_locator_preserves_raw_gaps(self):
        views,d = fixture(); v = views['example']['reading_bridge']; raw = v['text']
        v['to_raw'] = [i for i in range(len(raw)) if i not in range(10,15)]
        v['text'] = ''.join(raw[i] for i in v['to_raw']); v['sha256'] = sha(v['text'].encode())
        p = source_piece(views,'example','reading_bridge',0,20)
        self.assertEqual([[0,10],[15,25]],p['raw_export_spans'])

    def test_duplicate_suppression_preserves_other_documents(self):
        rows = [{'chunk_id':str(n),'doc_id':d,'text':'one two three four five six seven'} for n,d in enumerate(('a','a','b'))]
        kept,suppressed = deduplicate(rows)
        self.assertEqual(['0','2'],[r['chunk_id'] for r in kept]); self.assertEqual('0',suppressed[0]['retained'])

    def test_a0_query_and_budget_wrapper(self):
        self.assertEqual({'multi_match':{'query':'original question','fields':['text','heading_path']}},query_body('original question',50)['query'])
        views,d = fixture(); t = views['example']['layout']['text']
        r = {'chunk_id':'unchanged','text':t[:3001],'text_start':0,'text_end':3001,'sha256':d['sha256'],
            'document':{'doc_id':'example','source_url':d['source_url'],'locator':{'view':'layout'}}}
        wrapped = wrap_a0(r,views)
        self.assertEqual(3000,len(wrapped['text'])); self.assertTrue(wrapped['budget_clipped'])
        self.assertEqual('unchanged',wrapped['chunk_id'])

    def test_gate_is_document_and_page_scoped(self):
        self.assertTrue(eligible({'doc_id':'a','pages':[2,3]},[{'doc_id':'a','pages':[3]}]))
        self.assertFalse(eligible({'doc_id':'b','pages':[3]},[{'doc_id':'a','pages':[3]}]))
        text = 'x '*6000
        intervals = list(split_intervals(text,0,len(text)))
        self.assertEqual(len(text),intervals[-1][1]); self.assertTrue(all(b-a<=2400 for a,b in intervals))

    def test_evaluator_rejects_invented_discontinuous_quote(self):
        from evaluate import complete_ids, locate
        views,d = fixture()
        s = {'doc_id':'example','quote':'Results Table','table':None}
        # A manufactured join does not cover the true source interval.
        p = passage(views,d,'layout',[(3,10),(12,17)],'synthetic')
        source = [{'view':'layout','start':3,'end':17}]
        self.assertEqual([],complete_ids(s,source,[p]))
        self.assertTrue(locate(p,views,{'example':d}))
        p['pages'] = [99]
        self.assertFalse(locate(p,views,{'example':d}))

    def test_evaluator_requires_caption_and_classifies_gate_loss(self):
        from evaluate import complete_ids, primary_loss
        views,d = fixture(); text = views['example']['layout']['text']
        start = text.index('2024'); end = start+8
        s = {'doc_id':'example','quote':'2024  17','table':{'caption':'Table 1: Budget'}}
        source = [{'view':'layout','start':start,'end':end}]
        p = passage(views,d,'layout',[(start,end)],'synthetic')
        self.assertEqual([],complete_ids(s,source,[p]))
        p = passage(views,d,'layout',[(text.index('Table'),end)],'synthetic')
        self.assertEqual([p['chunk_id']],complete_ids(s,source,[p]))
        self.assertEqual('coarse_gate_no_complete_candidate',primary_loss(source,['x'],[],[],[],None,False,True))

if __name__ == '__main__':
    unittest.main()

import unittest
from common import check_pdf,check_attachment,sha
from evaluate import locate,table_diagnostics

class E7aTests(unittest.TestCase):
    def test_md5_sha_and_missing_original_fail_closed(self):
        import hashlib
        raw=b'%PDF-1.4\nfixture';md5=hashlib.md5(raw).hexdigest()
        self.assertEqual(check_pdf(raw,md5,sha(raw))['bytes'],len(raw))
        for data,digest,expected in [(b'',md5,None),(raw,None,None),(raw,'0'*32,None),(raw,md5,'0'*64)]:
            with self.assertRaises(ValueError):check_pdf(data,digest,expected)

    def test_silent_attachment_cutoff_and_binary_retention_rejected(self):
        with self.assertRaises(ValueError):check_attachment({'attachment':{'content':'x'*100000}},'END')
        with self.assertRaises(ValueError):check_attachment({'attachment':{'content':'x'*100001}},'END')
        self.assertTrue(check_attachment({'attachment':{'content':'x'*100001+'END'}},'END').endswith('END'))
        with self.assertRaises(ValueError):check_attachment({'attachment':{'content':'text'},'data':'binary'})

    def test_ambiguous_occurrences_never_choose_unique_page(self):
        result=locate('same','same\fsame',segments=[{'start':0,'end':4,'pages':[1]},{'start':5,'end':9,'pages':[2]}])
        self.assertEqual(result['page_status'],'ambiguous')
        self.assertEqual(result['occurrences'],2)
        self.assertEqual(result['class'],'NEEDS_MANUAL_REVIEW')

    def test_normalized_match_is_not_reported_as_exact(self):
        found=locate('two words','two\nwords')
        self.assertTrue(found['found']);self.assertFalse(found['exact'])
        self.assertEqual(found['wording_status'],'normalized_only')

    def test_whole_number_and_table_content_separate_from_serialized_order(self):
        self.assertFalse(locate('19','190')['found'])
        row={'quote':'Institute 19','table':{'id':'table'}}
        result={'extraction':{'blocks':[{'kind':'table','rows':[['Institute','19']],'page':3}]}}
        self.assertEqual(len(table_diagnostics(row,result)['native_row_content_matches']),1)
        self.assertFalse(locate(row['quote'],'Institute | 19')['found'])

if __name__=='__main__':unittest.main()

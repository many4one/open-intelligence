"""No network/model calls: real adapter plus mocked HTTP transport."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from v2_budget import BudgetStop, Guard, digest, model_for, save
from v2_contract import validate_ratings, rank
from v2_rank import complete_batch, strict_json, run
from v2_evaluate import verify_freeze
from finish import finish

HERE=Path(__file__).parent
AUTH=json.loads((HERE/'MODEL_AUTHORIZATION.json').read_text())
ENV={'OI_MODEL_BASE_URL':'https://api.openai.com/v1','OI_MODEL_API_KEY':'sensitive-test-key',
     'OI_MODEL_A':'gpt-5.4-mini','OI_MODEL_PRICES':'gpt-5.4-mini=0.75/4.5'}
MODEL='gpt-5.4-mini-2026-03-17'
CHUNKS=[{'chunk_id':str(i),'text':'No amount is known.\nExact evidence.', 'sha256':'sha', 'rrf_rank':i+1} for i in range(5)]
def ratings(ids): return {'ratings':[{'chunk_id':str(i),'relevance':3,'quote':'No amount is known.'} for i in ids]}
def reply(content,model=MODEL):
 return {'model':model,'choices':[{'finish_reason':'stop','message':{'content':json.dumps(content)}}],
         'usage':{'prompt_tokens':30,'completion_tokens':10,'prompt_tokens_details':{'cached_tokens':10}}}

class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name); self.sequence=[]; self.calls=[]
  def transport(url,raw,headers,timeout):
   state=json.loads((self.root/'budget.json').read_text())
   self.assertEqual(state['attempts'][-1]['state'],'RESERVED')
   self.assertTrue((self.root/state['attempts'][-1]['evidence']).exists())
   self.calls.append(json.loads(raw)); r=self.sequence.pop(0)
   if isinstance(r,Exception): raise r
   return 200, {'x-request-id':'synthetic','authorization':'sensitive-test-key'}, json.dumps(r).encode()
  self.guard=Guard(self.root,AUTH,secret=ENV['OI_MODEL_API_KEY'],transport=transport)
  self.guard.selected_model=MODEL
  self.model=model_for(MODEL,AUTH,self.guard,ENV,sleep=lambda _:None)
 def batch(self):
  return complete_batch(self.guard,self.model,'regular/test','Question?',CHUNKS,'prompt',self.root/'batch.json')
 def test_five_complete_and_safe_cached_reuse(self):
  self.sequence=[reply(ratings(range(5)))]; result=self.batch()
  self.assertEqual(len(result['ratings']),5); self.assertEqual(self.batch(),result)
  self.assertEqual(len(self.calls),1)
  for p in self.root.rglob('*.json'): self.assertNotIn('sensitive-test-key',p.read_text())
 def test_missing_only_once_and_recovery_no_new_call(self):
  self.sequence=[reply(ratings([0,1,3])),reply(ratings([2,4]))]
  result=self.batch(); self.assertEqual(len(result['ratings']),5)
  sent=json.loads(self.calls[1]['messages'][1]['content'])['CANDIDATES']
  self.assertEqual([r['chunk_id'] for r in sent],['2','4'])
  (self.root/'batch.json').unlink(); self.assertEqual(self.batch()['ratings'],result['ratings'])
  self.assertEqual(len(self.calls),2)
 def test_still_missing_stops_after_one_repair(self):
  self.sequence=[reply(ratings([0,1,2,3])),reply(ratings([]))]
  with self.assertRaisesRegex(ValueError,'missing'): self.batch()
  with self.assertRaisesRegex(ValueError,'missing'): self.batch()
  self.assertEqual(len(self.calls),2); self.assertFalse((self.root/'batch.json').exists())
 def test_duplicate_unknown_malformed_no_repair(self):
  for content in (ratings([0,0]),ratings([99]),{'ratings':[],'extra':1},{'ratings':'wrong'},ratings([0])['ratings']):
   with self.subTest(content=content):
    with self.assertRaises(ValueError): validate_ratings(content,CHUNKS,allow_missing=True)
  self.sequence=[reply(ratings([0,0]))]
  with self.assertRaises(ValueError): self.batch()
  self.assertEqual(len(self.calls),1)
 def test_json_duplicate_keys_bad_json_and_invalid_scores(self):
  for text in ('{"ratings":[],"ratings":[]}','not JSON','{"ratings":'):
   with self.assertRaises(ValueError): strict_json(text)
  for score in (True,4,-1,1.0,'3'):
   r=ratings(range(5));r['ratings'][0]['relevance']=score
   with self.assertRaises(ValueError): validate_ratings(r,CHUNKS)
 def test_exact_quotes_and_negative_evidence(self):
  r=ratings(range(5));r['ratings'][0]['quote']='No amount is known. Exact evidence.'
  rows=validate_ratings(r,CHUNKS)
  self.assertEqual(rows[0]['effective_relevance'],1)
  self.assertEqual(rows[1]['effective_relevance'],3)
  self.assertEqual(rank(CHUNKS,rows)[-1]['chunk_id'],'0')
 def test_changed_evidence_and_cached_scores_rejected(self):
  self.sequence=[reply(ratings(range(5)))];self.batch()
  p=self.root/'batch.json';d=json.loads(p.read_text());d['ratings'][0]['relevance']=0;save(p,d)
  with self.assertRaises(BudgetStop): self.batch()
  p=self.root/'http/01.json';p.write_text('altered')
  with self.assertRaises(BudgetStop): self.batch()
  self.assertEqual(len(self.calls),1)
 def test_changed_prompt_and_inputs_rejected(self):
  self.sequence=[reply(ratings(range(5)))];self.batch()
  with self.assertRaises(BudgetStop):
   complete_batch(self.guard,self.model,'regular/test','Question?',CHUNKS,'changed',self.root/'batch.json')
 def test_batch_limit(self):
  for chunks in ([],CHUNKS+CHUNKS[:1]):
   with self.assertRaises(BudgetStop): complete_batch(self.guard,self.model,'regular/test','q',chunks,'p',self.root/'b.json')
 def test_snapshot_alias_and_reply_identity(self):
  with self.assertRaises(BudgetStop): model_for('gpt-5.4-mini',AUTH,self.guard,ENV)
  self.sequence=[reply(ratings(range(5)),model='gpt-5.4-mini')]
  with self.assertRaises(BudgetStop): self.batch()
  self.assertEqual(self.guard.totals()['reported_cost_usd'],'0')
  self.assertGreater(Decimal(self.guard.totals()['unresolved_reservations_usd']),0)
 def test_prices_changed_before_call(self):
  with self.assertRaises(BudgetStop): model_for(MODEL,AUTH,self.guard,{**ENV,'OI_MODEL_PRICES':'gpt-5.4-mini=1/5'})
  self.assertEqual(len(self.calls),0)
 def test_global_attempt_limit_and_historical_budget(self):
  self.assertEqual(Decimal(self.guard.totals()['remaining_budget_usd']),Decimal('1.985186'))
  self.guard.state['attempts']=[{'state':'RESPONSE','purpose':'test','reservation_usd':'0'}]*90
  self.guard.purpose='regular/test'
  with self.assertRaises(BudgetStop): self.model.complete([{'role':'user','content':'q'}])
  self.assertEqual(len(self.calls),0)
  self.guard.state['attempts']=[{'state':'RESPONSE','reservation_usd':'1.98','purpose':'test'}]
  with self.assertRaises(BudgetStop): self.model.complete([{'role':'user','content':'q'}])
  self.assertEqual(len(self.calls),0)
 def test_interrupted_reservation_blocks_reload(self):
  self.guard.state['attempts']=[{'state':'RESERVED','reservation_usd':'.01','purpose':'regular/test'}]
  self.guard.persist(); restored=Guard(self.root,AUTH);restored.purpose='regular/another'
  with patch('urllib.request.build_opener') as opener, self.assertRaises(BudgetStop):
   model_for(MODEL,AUTH,restored,ENV).complete([{'role':'user','content':'q'}])
  opener.assert_not_called()
 def test_repair_one_http_attempt_even_on_transport_retry(self):
  self.sequence=[reply(ratings([0,1,2,3])),urllib.error.URLError('synthetic')]
  with self.assertRaises(BudgetStop): self.batch()
  self.assertEqual(len(self.calls),2)
  self.assertGreater(Decimal(self.guard.totals()['unresolved_reservations_usd']),0)
 def test_invalid_usage_retains_full_reservation(self):
  r=reply(ratings(range(5)));r['usage']['completion_tokens']=4097;self.sequence=[r]
  with self.assertRaises(BudgetStop): self.batch()
  self.assertEqual(self.guard.totals()['reported_cost_usd'],'0')
 def test_hash_freeze_and_method_integrity(self):
  save(self.root/'ratings.json',{'fixed':True})
  save(self.root/'ranking-freeze.json',{'status':'PASS','gold_loaded':False,'files_sha256':{'ratings.json':digest((self.root/'ratings.json').read_bytes())}})
  verify_freeze(self.root);save(self.root/'ratings.json',{'fixed':False})
  with self.assertRaises(ValueError): verify_freeze(self.root)
  spec=json.loads((HERE/'registration.json').read_text())
  self.assertEqual(digest((HERE/'prompt.txt').read_bytes()),spec['prompt_sha256'])
  self.assertEqual(sum((n+4)//5 for n in spec['expected_candidates'].values()),73)
 def test_json_temperature_and_caps_fail_before_post(self):
  body=json.loads(self.model._body([{'role':'user','content':'q'}]))
  for change in ({'temperature':None},{'response_format':None},{'max_completion_tokens':4097},{'reasoning_effort':'high'}):
   with self.assertRaises(BudgetStop): self.guard.bound({**body,**change})
 def test_full_360_occurrences_73_batches_and_freeze(self):
  spec=json.loads((HERE/'registration.json').read_text()); inputs={}
  for q,count in spec['expected_candidates'].items():
   chunks=[{**CHUNKS[0],'chunk_id':f'{q}-{i}','rrf_rank':i+1} for i in range(count)]
   inputs[q]={'question':'Synthetic question','candidates':chunks}
   for offset in range(0,count,5):
    self.sequence.append(reply({'ratings':[{'chunk_id':c['chunk_id'],'relevance':3,'quote':'No amount is known.'} for c in chunks[offset:offset+5]]}))
  for name in ('model-admission.json','frozen-e1-rrf.json','input-admission.json','registration.json',
               'MODEL_AUTHORIZATION.json','run-context.json','configuration-check.json'):
   save(self.root/name,{'synthetic':True})
  (self.root/'prompt.txt').write_text('synthetic')
  with patch('builtins.print'): run(inputs,self.guard,self.model,'synthetic',spec)
  verify_freeze(self.root)
  self.assertEqual(len(self.calls),73)
  rs=json.loads((self.root/'ratings.json').read_text())
  self.assertEqual(sum(map(len,rs.values())),360)
  for q,r in json.loads((self.root/'rankings.json').read_text()).items():
   self.assertEqual(len(r['top20']),20)
   self.assertEqual([x['chunk_id'] for x in r['all']],[x['chunk_id'] for x in inputs[q]['candidates']])
  self.assertFalse((self.root/'evaluation-started.json').exists())
  metric={'recall_rel2':[1,2],'required_facts_met':[1,2],'recall_rel1':[1,2]}
  save(self.root/'comparison.json',{'decision':'NO-GO',
   'metrics':{q:{'baseline':metric,'e5a_v2':metric} for q in inputs},
   'changes_at20':{q:{'gained':[],'lost':[]} for q in inputs},
   'invalid_high_ratings':{q:[] for q in inputs}})
  with patch('builtins.print'): finish(self.root)
  self.assertIn('1/2 → 1/2',(self.root/'RESULTS.md').read_text())
  self.assertEqual(json.loads((self.root/'terminal-status.json').read_text())['gold_comparisons'],1)
  verify_freeze(self.root)
 def test_preinference_stop_report_has_zero_new_spend(self):
  with patch('builtins.print'): finish(self.root)
  status=json.loads((self.root/'terminal-status.json').read_text())
  self.assertEqual(status['status'],'STOP')
  self.assertEqual(status['gold_comparisons'],0)
  self.assertIn('V2: 0 USD',(self.root/'RESULTS.md').read_text())

if __name__=='__main__': unittest.main()

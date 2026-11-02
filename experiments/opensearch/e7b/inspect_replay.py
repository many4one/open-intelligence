"""Diagnose saved replay differences, without running OpenSearch or Gold retrieval."""
import base64
import os
from pathlib import Path
from common import load,write,sha
from publish import api

OUT=Path('work/e7b/output');SAVED=Path('experiments/opensearch/e7b/results')
a=load(SAVED/'baseline.json');b=load(OUT/'baseline.json');summary={}
for qid,old in a['full_rankings'].items():
    new=b['full_rankings'][qid];op={h['chunk_id']:h for h in old};np={h['chunk_id']:h for h in new}
    changed=[{'rank':i+1,'old':x,'new':y} for i,(x,y) in enumerate(zip(old,new)) if x!=y]
    same_sets=set(op)==set(np)
    same_scores=same_sets and all(op[c]['score']==np[c]['score'] for c in op)
    same_score_order=len(old)==len(new) and [h['score'] for h in old]==[h['score'] for h in new]
    gold_changes=[]
    for row in load(SAVED/'loss-matrix.json')['spans']:
        if qid not in row['questions']:continue
        for cid,rank in row['questions'][qid]['all_chunk_lexical_ranks'].items():
            if rank!=np.get(cid,{}).get('rank'):gold_changes.append({'span_id':row['span_id'],'chunk_id':cid,'old_rank':rank,'replay_rank':np.get(cid,{}).get('rank')})
    summary[qid]={'top50_exact':a['rankings'][qid]==b['rankings'][qid],'full_exact':old==new,
        'same_chunk_sets':same_sets,'same_per_chunk_scores':same_scores,'same_score_sequence':same_score_order,
        'differences':len(changed),'first_differences':changed[:10],'gold_chunk_rank_changes':gold_changes,
        'tail_ties_only':same_sets and same_scores and same_score_order and all(x['rank']>50 for x in changed)}
status='EXACT' if all(x['full_exact'] for x in summary.values()) else 'TAIL_TIES_ONLY_TOP50_EXACT' if all(x['top50_exact'] and x['tail_ties_only'] for x in summary.values()) else 'BLOCKED'
write(OUT/'baseline-replay-inspection.json',{'status':status,'questions':summary,
  'producer_run':41486774682,'producer_commit':'d51aa271ef0d406719fc59ddedc82ea510b55dd8',
  'artifact_id':13162398172,'artifact_zip_sha256':'49ef39f8a6760c641bdcce445c1aaf2ebe763d3f9dd6f3dc3e4366760137fa03',
  'no_new_search':True})
print((OUT/'baseline-replay-inspection.json').read_text())
branch='experiment/e7b-retrieval-provenance';head=api('GET','/git/ref/heads/'+branch)['object']['sha'];assert head==os.environ['E7B_HEAD_SHA']
names=['baseline-replay-inspection.json'];files={name:OUT/name for name in names}
for name in ('baseline.json','experiment.json','representation.json','node-resources.json','client-resources.json','run-context.json'):
    files['producer-'+name]=OUT/name
allfiles={p.name:p for p in SAVED.iterdir() if p.is_file() and p.name!='SHA256SUMS'};allfiles.update(files)
(OUT/'SHA256SUMS').write_text(''.join(sha(p.read_bytes())+'  '+name+'\n' for name,p in sorted(allfiles.items())))
files['SHA256SUMS']=OUT/'SHA256SUMS';entries=[]
for name,p in files.items():
    raw=p.read_bytes();assert len(raw)<5_000_000
    blob=api('POST','/git/blobs',{'encoding':'base64','content':base64.b64encode(raw).decode()})['sha']
    entries.append({'path':'experiments/opensearch/e7b/results/'+name,'mode':'100644','type':'blob','sha':blob})
tree=api('GET','/git/commits/'+head)['tree']['sha'];tree=api('POST','/git/trees',{'base_tree':tree,'tree':entries})['sha']
commit=api('POST','/git/commits',{'message':'E7b: preserve measured A/B outputs and diagnose full-rank replay difference without another search','parents':[head],'tree':tree})['sha']
api('PATCH','/git/refs/heads/'+branch,{'sha':commit,'force':False})
print('Durable measured-output and replay diagnosis:',commit)

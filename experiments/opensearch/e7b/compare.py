"""Complete source matches on overlapping export intervals, same gold metrics.

Never concatenate overlapping windows: that would duplicate words and invent
transitions. Covers are proven against full exports using the frozen matcher.
"""
from collections import Counter
import json
from pathlib import Path
from common import load,write,sha,logical_ids,document_id
from analysis import gold,gold_data,chunks_from_db,match_existing,metric_views,doc_metrics,loss_stage,KEYS
from build_chunks import length_stats

ROOT=Path('work/e7b');OUT=ROOT/'output';INPUT=ROOT/'input';SAVED=Path('experiments/opensearch/e7b/results')

def cover_interval(text,start,end,records):
    """Greedy minimum interval cover; whitespace gaps may be ignored, words never."""
    cursor=start;run=[]
    while cursor<end:
        while cursor<end and text[cursor].isspace():cursor+=1
        if cursor==end:break
        candidates=[r for r in records if r['text_start']<=cursor<r['text_end']]
        if not candidates:return []
        chosen=max(candidates,key=lambda r:(r['text_end'],r['chunk_id']))
        run.append(chosen['chunk_id']);cursor=min(end,chosen['text_end'])
    return run

def match_new(span,records,views,rankings):
    runs=[];single=[];occurrences=[];levels=[]
    for view,export in views.items():
        text=export['text'];found=gold.find_all(span['quote'],text,gold.caption_of(span))
        if found is None:continue
        level,hits=found;levels.append(level)
        in_view=[r for r in records if r['document']['locator']['view']==view]
        for start,end in hits:
            intersect=[r for r in in_view if r['text_start']<end and r['text_end']>start]
            whole=[r['chunk_id'] for r in intersect if r['text_start']<=start and end<=r['text_end'] and gold.find_all(span['quote'],r['text'])]
            single.extend(c for c in whole if c not in single)
            possible=cover_interval(text,start,end,intersect)
            if possible and possible not in runs:runs.append(possible)
            # The best complete cover can differ with rank. Enumerate every rank
            # threshold of intersecting windows, never change retrieved candidates.
            for qid in span['question_ids']:
                pos={h['chunk_id']:h['rank'] for h in rankings['full_rankings'][qid]}
                for threshold in sorted({pos[r['chunk_id']] for r in intersect if r['chunk_id'] in pos}):
                    run=cover_interval(text,start,end,[r for r in intersect if pos.get(r['chunk_id'],10**9)<=threshold])
                    if run and run not in runs:runs.append(run)
            for cid in whole:
                if [cid] not in runs:runs.append([cid])
            occurrences.append({'view':view,'start':start,'end':end,'level':level,'complete_represented':bool(possible),
                'single_chunk_ids':whole,'intersecting_chunk_ids':[r['chunk_id'] for r in intersect]})
    # Multiple covers of the SAME source occurrence are not ambiguous quotations.
    per_view=Counter(o['view'] for o in occurrences)
    return {'chunk_runs':runs,'single_chunk_ids':single,'chunk_level':min(levels) if levels else None,
            'ambiguous':any(n>1 for n in per_view.values()),'source_occurrences':occurrences,
            'representation':'single' if single else 'split_across_chunks' if runs else 'missing_or_interrupted'}

def ranks_for(match,ranking,qid):
    positions={h['chunk_id']:h['rank'] for h in ranking['full_rankings'][qid]}
    return {**gold.span_ranks(match['chunk_runs'],positions),
            'single_complete':min((positions[c] for c in match['single_chunk_ids'] if c in positions),default=None)}

def facts_and_spans(spans,question,matches,ranking,k,view):
    qid=question['id'];covered=[];facts=set()
    for s in spans:
        if qid not in s['question_ids'] or (s['relevance'] or 0)<1:continue
        r=ranks_for(matches[s['span_id']],ranking,qid)[{'complete_set':'strict','single_complete':'single_complete'}[view]]
        if r is not None and r<=k:covered.append(s['span_id']);facts.add(s['fact_id'])
    who,required=gold.required_facts(question)
    groups=[{'group':i,'alternatives':alts,'met':bool(facts&set(alts)),'supporting_fact_ids':sorted(facts&set(alts))}
            for i,alts in enumerate(required.get(who,[]))]
    return {'span_ids':covered,'fact_ids':sorted(facts),'required_groups':groups,'assessor':who}

def main():
    spans,questions=gold_data();a=load(OUT/'baseline.json');b=load(OUT/'experiment.json')
    gate=load(SAVED/'phase-a-gate.json');assert gate['status']=='READY' and a['baseline_top50_exact']
    assert sha((SAVED/'loss-matrix.json').read_bytes())==gate['loss_matrix_sha256']
    previous=load(SAVED/'baseline.json')
    assert a['rankings']==previous['rankings'],'A Top50 replay differs from committed Phase A'
    replay={}
    for qid,oldhits in previous['full_rankings'].items():
        newhits=a['full_rankings'][qid]
        oldby={h['chunk_id']:h for h in oldhits};newby={h['chunk_id']:h for h in newhits}
        changed=[i+1 for i,(x,y) in enumerate(zip(oldhits,newhits)) if x!=y]
        assert set(oldby)==set(newby) and all(oldby[c]['score']==newby[c]['score'] for c in oldby)
        assert [h['score'] for h in oldhits]==[h['score'] for h in newhits]
        assert all(rank>50 for rank in changed),'A full-list difference affects evaluated cutoffs'
        replay[qid]={'full_exact':oldhits==newhits,'same_per_chunk_scores':True,
                     'tail_tie_permutations_only':True,'changed_positions':changed}
    originals=load(INPUT/'originals.json')['documents'];views=load(INPUT/'views.json')
    old,fts=chunks_from_db();new=[json.loads(l) for l in (INPUT/'new-records.jsonl').read_text().splitlines()]
    old_groups={};new_groups={}
    for c in old:old_groups.setdefault(c['sha256'],[]).append(c)
    for c in new:new_groups.setdefault(c['document']['doc_id'],[]).append(c)
    old_doc={d['doc_id']:d['text_original']['sha256'] for d in originals}
    ma={s['span_id']:match_existing(s,old_groups[old_doc[s['doc_id']]]) for s in spans}
    mb={s['span_id']:match_new(s,new_groups[s['doc_id']],views[s['doc_id']],b) for s in spans}
    metrics_a=metric_views(spans,questions,ma,a);metrics_b=metric_views(spans,questions,mb,b)
    assert metrics_a==load(SAVED/'phase-a-metrics.json')['passages'],'A gold metrics differ from Phase A'
    logical=logical_ids(originals);doca=doc_metrics(spans,questions,a,originals);docb=doc_metrics(spans,questions,b,originals)
    matrix=[]
    for s in spans:
        sid=s['span_id'];m=mb[sid];row={**s,**m,'questions':{}}
        involved={c for run in m['chunk_runs'] for c in run}
        row['chunks']=[{'chunk_id':r['chunk_id'],'pages':r['pages'],'locator':r['document']['locator']} for r in new_groups[s['doc_id']] if r['chunk_id'] in involved]
        for qid in s['question_ids']:
            ra=ranks_for(ma[sid],a,qid);rb=ranks_for(m,b,qid)
            key='dip:drucksache:'+s['dip_id']
            dr=next((h['rank'] for h in docb[qid]['ranking'] if h['document_id']==key),None)
            da=next((h['rank'] for h in doca[qid]['ranking'] if h['document_id']==key),None)
            row['questions'][qid]={'A':ra,'B':rb,'document_rank_A':da,'document_rank_B':dr,
                'theoretical_in_document_A':{str(k):da is not None and da<=k for k in (10,20,50)},
                'actual_complete_passage_set_A':{str(k):ra['strict'] is not None and ra['strict']<=k for k in (10,20,50)},
                'actual_single_passage_A':{str(k):ra['single_complete'] is not None and ra['single_complete']<=k for k in (10,20,50)},
                'theoretical_in_document_B':{str(k):dr is not None and dr<=k and bool(m['source_occurrences']) for k in (10,20,50)},
                'actual_complete_passage_set_B':{str(k):rb['strict'] is not None and rb['strict']<=k for k in (10,20,50)},
                'actual_single_passage_B':{str(k):rb['single_complete'] is not None and rb['single_complete']<=k for k in (10,20,50)},
                'first_proven_loss_complete_set_B':loss_stage(bool(m['source_occurrences']),m['chunk_runs'],involved<=set(b['configuration']['record_ids']),rb['strict']),
                'first_proven_loss_single_passage_B':loss_stage(bool(m['source_occurrences']),[[c] for c in m['single_chunk_ids']],True,rb['single_complete'],single=True)}
        matrix.append(row)
    deltas={};regressions=[];gains=[];single_gains=[]
    for q in questions:
        qid=q['id'];deltas[qid]={}
        for view in ('complete_set','single_complete'):
            deltas[qid][view]={}
            for k in (10,20,50):
                before=facts_and_spans(spans,q,ma,a,k,view);after=facts_and_spans(spans,q,mb,b,k,view)
                gained=sorted(set(after['span_ids'])-set(before['span_ids']));lost=sorted(set(before['span_ids'])-set(after['span_ids']))
                fg=[g for g in after['required_groups'] if g['met'] and not before['required_groups'][g['group']]['met']]
                fl=[g for g in before['required_groups'] if g['met'] and not after['required_groups'][g['group']]['met']]
                delta={key:metrics_b[qid][view][str(k)][key][0]-metrics_a[qid][view][str(k)][key][0] for key in KEYS}
                deltas[qid][view][str(k)]={'A':before,'B':after,'gained_spans':gained,'lost_spans':lost,
                    'gained_required_groups':fg,'lost_required_groups':fl,'metric_delta':delta}
                if view=='complete_set':
                    if delta['recall_rel2']<0 or delta['required_facts_met']<0:regressions.append({'question':qid,'k':k,'delta':delta})
                    if k<=20 and (delta['recall_rel2']>0 or delta['required_facts_met']>0):gains.append({'question':qid,'k':k,'delta':delta})
                elif k<=20 and (delta['recall_rel2']>0 or delta['required_facts_met']>0):single_gains.append({'question':qid,'k':k,'delta':delta})
    old8=[c for c in old if c['sha256'] in set(old_doc.values())]
    keep=[c for c in old if c['sha256'] not in set(old_doc.values())]
    result={'status':'COMPLETE','baseline_exact':True,'baseline_replay':replay,'unchanged_documents':193,'logical_documents':201,
       'metrics':{'A':metrics_a,'B':metrics_b},'documents':{'A':doca,'B':docb},'changes':deltas,
       'representation':{'A_single_complete':sum(bool(m['single_chunk_ids']) for m in ma.values()),
                         'B_single_complete':sum(bool(m['single_chunk_ids']) for m in mb.values()),
                         'A_classification':dict(Counter(m['representation'] for m in ma.values())),
                         'B_classification':dict(Counter(m['representation'] for m in mb.values())),
                         'A_total_lengths':length_stats([len(c['text']) for c in old]),
                         'A_eight_lengths':length_stats([len(c['text']) for c in old8]),
                         'B_total_lengths':length_stats([len(c['text']) for c in keep+new]),
                         'B_eight_lengths':length_stats([len(c['text']) for c in new]),
                         'A_pages_nonempty':sum(bool(c['pages']) for c in old),
                         'B_new_pages_nonempty':sum(bool(c['pages']) for c in new)},
       'loss_counts_complete_set_B_pairs':dict(Counter(q['first_proven_loss_complete_set_B'] for r in matrix for q in r['questions'].values())),
       'decision':{'convincing_registered_improvement':bool(gains and not regressions and single_gains),
                   'complete_set_gains_at10_or20':gains,'single_chunk_gains_at10_or20':single_gains,'regressions':regressions,
                   'scope':'Three known development questions; no general quality claim or production approval'},
       'limits':['Page metadata is not queried; source text, chunk length/count and corpus statistics change together.',
                 'New eight-document chunks carry no vectors. Store-byte reduction is confounded by removed unused embeddings.',
                 'Document availability and complete returned passages are separate. No fragment-only full evidence.',
                 'Same frozen matcher and metrics; overlap mapped with exact export intervals, never text concatenation.']}
    write(OUT/'comparison.json',result);write(OUT/'poppler-gold-matrix.json',{'spans':matrix,'unique_span_ids':96,'span_question_pairs':101})
    print(json.dumps(result['decision']))

if __name__=='__main__':main()

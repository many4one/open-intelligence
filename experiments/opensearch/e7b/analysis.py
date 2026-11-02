"""Frozen gold matching and metrics on actual saved chunks; no extraction or models."""
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
import sys
from common import load,write,sha,reference,GOLD_SHA,DB_SHA,logical_ids,document_id
sys.path.insert(0,'scripts')
import evaluate_gold as gold
from open_intelligence.cli_common import context,current_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority

ROOT=Path('work/e7b');OUT=ROOT/'output';INPUT=ROOT/'input'
AUTH=OperatorAuthority('e7b','open-source-research',frozenset({Operation.READ,Operation.REFERENCE}),'E7b frozen-corpus diagnosis')
KEYS=('recall_rel2','recall_rel1','required_facts_met')

def gold_data():
    p=Path('eval/gold/v1');assert sha((p/'MANIFEST.sha256').read_bytes())==GOLD_SHA
    assert not gold.validate(p) and not gold.manifest_problems(p)
    spans,basis,confirmed=gold.evaluation_set(p);assert len(spans)==len(confirmed)==96
    by={}
    for a in gold.load_jsonl(p/'adjudications.jsonl'):
        if a['field']=='relevance':by.setdefault(a['span_id'],{})[a['assessor']]=a['value']
    for s in spans:
        a=next((a for a in gold.PRECEDENCE if a in by.get(s['span_id'],{})),None)
        s['relevance']=by[s['span_id']][a] if a else None
        s['table_id']=(s.get('table') or {}).get('id')
    return spans,load(p/'questions.json')['questions']

def chunks_from_db():
    with sqlite3.connect('file:'+str(INPUT/'qwen-index.sqlite3')+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row;rows=[dict(r) for r in db.execute('SELECT * FROM chunks ORDER BY sha256,sequence')]
        for r in rows:
            for key in ('pages','headings','kinds'):r[key]=json.loads(r[key])
        try:
            db.execute('CREATE VIRTUAL TABLE temp.e7b_fts_vocab USING fts5vocab(main,chunks_fts,instance)')
            present={r[0] for r in db.execute('SELECT DISTINCT doc FROM temp.e7b_fts_vocab')}
            fts={'status':'postings_verified','rowids':present}
        except sqlite3.Error as e:fts={'status':'unknown','reason':str(e),'rowids':set()}
    return rows,fts

def match_existing(span,chunks):
    runs,level=gold.covering(span['quote'],chunks,gold.caption_of(span))
    candidates={run[0] for run in runs if len(run)==1}
    single=[c['chunk_id'] for c in chunks if c['chunk_id'] in candidates and gold.find_all(span['quote'],c['text'])]
    return {'chunk_runs':runs,'chunk_level':level,'single_chunk_ids':single,
            'ambiguous':len(runs)>1,'representation':'single' if single else 'split_across_chunks' if runs else 'missing_or_interrupted',
            'diagnostic':gold.diagnose(span['quote'],'\n'.join(c['text'] for c in chunks)) if not runs else None}

def metric_views(spans,questions,matches,ranking):
    result={}
    for q in questions:
        qid=q['id'];result[qid]={}
        positions={h['chunk_id']:h['rank'] for h in ranking['full_rankings'][qid]}
        top=[h['chunk_id'] for h in ranking['rankings'][qid]]
        for view in ('legacy_lenient','complete_set','single_complete'):
            rows=[]
            for s in spans:
                if qid not in s['question_ids']:continue
                m=matches[s['span_id']];ranks=gold.span_ranks(m['chunk_runs'],positions)
                rank=min((positions[c] for c in m['single_chunk_ids'] if c in positions),default=None) if view=='single_complete' else ranks['strict' if view=='complete_set' else 'lenient']
                rows.append({**s,'chunk_runs':m['chunk_runs'],'ambiguous':m['ambiguous'],
                             'ranks':{'words-any':{'lenient':rank,'strict':rank}}})
            result[qid][view]={}
            for k in (10,20,50):
                metrics=gold.question_metrics(q,rows,top,gold.supersession(spans),'words-any',k)
                result[qid][view][str(k)]={key:metrics[key] for key in KEYS}
                result[qid][view][str(k)]['conservative']={key:metrics['conservative'][key] for key in KEYS}
    return result

def loss_stage(source_found,runs,index_present,rank,*,single=False):
    if not source_found:return 'source_wording_not_found'
    if not runs:return 'no_full_single_chunk_before_candidates' if single else 'representation_missing_or_interrupted_before_candidates'
    if not index_present:return 'index_membership_missing'
    if rank is None:return 'no_complete_lexical_match_before_top50'
    if rank>50:return 'top50_candidate_cutoff'
    if rank>20:return 'ranking_21_50_outside_top20'
    return 'complete_at20'

def doc_metrics(spans,questions,ranking,originals):
    ids=logical_ids(originals);result={}
    for q in questions:
        relevant={'dip:drucksache:'+s['dip_id'] for s in spans if q['id'] in s['question_ids'] and (s['relevance'] or 0)>=1}
        seen=set();ordered=[]
        for h in ranking['full_rankings'][q['id']]:
            key=document_id(h['sha256'],ids)
            if key not in seen:seen.add(key);ordered.append({'rank':len(ordered)+1,'document_id':key,'first_passage_rank':h['rank']})
        result[q['id']]={'ranking':ordered,'relevant_documents':sorted(relevant),
            'recall':{str(k):[sum(h['document_id'] in relevant for h in ordered[:k]),len(relevant)] for k in (10,20,50)},
            'distinct_in_output':{str(k):len({document_id(h['sha256'],ids) for h in ranking['rankings'][q['id']][:k]}) for k in (10,20,50)}}
    return result

def phase_a():
    spans,questions=gold_data();baseline=load(OUT/'baseline.json');originals=load(INPUT/'originals.json')['documents']
    chunks,fts=chunks_from_db();lookup={c['chunk_id']:c for c in chunks}
    indexed=set(baseline['configuration']['record_ids']);assert indexed==set(lookup) and len(indexed)==4451
    grouped={}
    for c in chunks:grouped.setdefault(c['sha256'],[]).append(c)
    ctx=context(ROOT/'corpus/store',None);sources={}
    docs=load('eval/gold/v1/documents.json')['documents']
    for d in docs:
        holder,r=ctx.find_original(d['text_original']['retrieval_id'],authority=AUTH)
        _,raw=holder.read(r.retrieval_id,authority=AUTH,current=current_restrictions(r))
        assert sha(raw)==d['text_original']['sha256']
        sources[d['doc_id']]={'text':json.loads(raw).get('text') or '',**d['text_original']}
    matches={};matrix=[]
    for span in spans:
        src=sources[span['doc_id']];docchunks=grouped[src['sha256']]
        m=match_existing(span,docchunks);matches[span['span_id']]=m
        source=gold.find_all(span['quote'],src['text'],gold.caption_of(span));involved={cid for run in m['chunk_runs'] for cid in run}
        refs=[]
        for cid in sorted(involved):
            c=lookup[cid]
            refs.append({'chunk_id':cid,'sequence':c['sequence'],'opensearch_present':cid in indexed,
                'sqlite_fts_postings_present':c['id'] in fts['rowids'] if fts['status']=='postings_verified' else 'unknown',
                'source_sha256':c['sha256'],'original_retrieval_id':src['retrieval_id'],'pages':c['pages'],'heading_path':c['heading_path'],
                'text_offsets':[c['text_start'],c['text_end']],'offset_width_matches_text':c['text_start'] is not None and c['text_end']-c['text_start']==len(c['text']),
                'text_offset_export_slice_verified':'unknown: complete historic extraction export is not persisted',
                'original_byte_offsets':[c['byte_start'],c['byte_end']],'byte_basis':'not a verified quote locator'})
        row={'span_id':span['span_id'],'doc_id':span['doc_id'],'fact_id':span['fact_id'],'relevance':span['relevance'],
             'question_ids':span['question_ids'],'table_id':span['table_id'],'quote':span['quote'],
             'source':{'sha256':src['sha256'],'retrieval_id':src['retrieval_id'],'full_wording_found':source is not None,'level':source[0] if source else None},
             **m,'chunks':refs,'questions':{}}
        for q in questions:
            if q['id'] not in span['question_ids']:continue
            positions={h['chunk_id']:h['rank'] for h in baseline['full_rankings'][q['id']]}
            ranks=gold.span_ranks(m['chunk_runs'],positions)
            single=min((positions[c] for c in m['single_chunk_ids'] if c in positions),default=None)
            who,req=gold.required_facts(q)
            row['questions'][q['id']]={'all_chunk_lexical_ranks':{c:positions.get(c) for c in sorted(involved)},
                'ranks':{**ranks,'single_complete':single},'required_fact_groups':[i for i,alts in enumerate(req.get(who,[])) if span['fact_id'] in alts],
                'first_proven_loss_complete_set':loss_stage(source is not None,m['chunk_runs'],involved<=indexed,ranks['strict']),
                'first_proven_loss_single_passage':loss_stage(source is not None,[[c] for c in m['single_chunk_ids']],involved<=indexed,single,single=True),
                'metadata_limitations':{'pages_missing':not any(c['pages'] for c in refs),
                    'heading_missing':not any(c['heading_path'] for c in refs),'causal_effect_on_BM25':'unknown; metadata absence alone does not prove ranking causation'}}
        matrix.append(row)
    assert len(matrix)==96 and sum(len(r['questions']) for r in matrix)==101
    metrics=metric_views(spans,questions,matches,baseline)
    old=load(reference()/'experiments/opensearch/results/comparison.json')['metrics']
    metric_differences=[]
    for q in questions:
        for k in ('20','50'):
            for key in KEYS:
                if metrics[q['id']]['legacy_lenient'][k][key]!=old[q['id']]['opensearch']['bm25'][k][key]:metric_differences.append([q['id'],k,key])
    write(OUT/'loss-matrix.json',{'spans':matrix,'unique_span_ids':96,'span_question_pairs':101,
       'fts_membership_status':{k:v for k,v in fts.items() if k!='rowids'},
       'baseline_exact':baseline['baseline_top50_exact'] and not metric_differences})
    write(OUT/'phase-a-metrics.json',{'passages':metrics,'documents':doc_metrics(spans,questions,baseline,originals),
      'representation':dict(Counter(r['representation'] for r in matrix)),
      'loss_counts_complete_set_pairs':dict(Counter(q['first_proven_loss_complete_set'] for r in matrix for q in r['questions'].values())),
      'full_single_chunk_spans':sum(bool(r['single_chunk_ids']) for r in matrix),'source_wording_spans':sum(r['source']['full_wording_found'] for r in matrix)})
    split=[r['span_id'] for r in matrix if r['source']['full_wording_found'] and r['chunk_runs'] and not r['single_chunk_ids']]
    exact=baseline['baseline_top50_exact'] and not metric_differences
    gate={'status':'READY' if split and len(originals)==8 and exact else 'BLOCKED','baseline_reproduced':exact,
          'metric_differences':metric_differences,'rank_differences':baseline['baseline_differences'],'split_full_wording_spans':split,
          'verified_originals':len(originals),'approach':'Fixed overlaps address observed boundary splits; metadata gain alone is not assumed to improve BM25.',
          'loss_matrix_sha256':sha((OUT/'loss-matrix.json').read_bytes()),'producer_commit':os.environ['E7B_HEAD_SHA']}
    write(OUT/'phase-a-gate.json',gate)
    print(json.dumps(gate))

if __name__=='__main__':phase_a()

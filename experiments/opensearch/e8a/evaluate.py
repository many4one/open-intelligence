"""Separate post-freeze evaluator. This is the only E8a gold reader."""
from collections import Counter
from pathlib import Path
import os
import sys
from common import INPUT, OUT, GOLD_SHA, BUDGET, load, write, read_jsonl, sha
from hierarchy import source_piece, pages_for
sys.path.insert(0,'scripts')
import evaluate_gold as gold

KEYS = ('recall_rel2','recall_rel1','required_facts_met')

def covers(piece, start, end):
    return piece['start'] <= start and end <= piece['end']

def locate(p, views, originals):
    if p['doc_id'] not in originals or p['sha256'] != originals[p['doc_id']]['sha256']:
        return False
    try:
        pieces = [source_piece(views,p['doc_id'],x['view'],x['start'],x['end']) for x in p['pieces']]
        return (pieces == p['pieces'] and '\n'.join(x['text'] for x in pieces) == p['text'] and
                p['pages'] == sorted({n for x in pieces for n in x['pages']}))
    except (KeyError,AssertionError):
        return False

def occurrences(s, views):
    result = []
    for name,v in views[s['doc_id']].items():
        found = gold.find_all(s['quote'],v['text'],gold.caption_of(s))
        if found:
            for a,b in found[1]:
                proof = source_piece(views,s['doc_id'],name,a,b)
                result.append({'view':name,'start':a,'end':b,'level':found[0],'pages':proof['pages']})
    return result

def complete_ids(s, source, passages):
    result = []
    for p in passages:
        if p['doc_id'] != s['doc_id']:
            continue
        # Source occurrence disambiguates short cells; returned text must also
        # include its caption. A discontinuous context join cannot invent a quote.
        if not gold.find_all(s['quote'],p['text'],gold.caption_of(s)):
            continue
        if any(x['view']==o['view'] and covers(x,o['start'],o['end']) for x in p['pieces'] for o in source):
            result.append(p['chunk_id'])
    return result

def primary_loss(source, generated, eligible, raw_ids, full_ids, full_rank, output, valid):
    if not source:
        return 'source_wording_not_found'
    if not generated:
        return 'candidate_generation_no_complete_passage'
    if not set(generated) & set(eligible):
        return 'coarse_gate_no_complete_candidate'
    if not set(generated) & set(raw_ids):
        return 'lexical_search_no_complete_candidate'
    if not set(generated) & set(full_ids):
        return 'deduplication_removed_complete_candidates'
    if full_rank is None or full_rank > 50:
        return 'rank_below_50'
    if full_rank > 20:
        return 'rank_21_to_50'
    if not output:
        return 'output_incomplete'
    if not valid:
        return 'wrong_document_or_pdf_page'
    return 'complete_at20'

def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    complete = load(OUT/'search-complete.json')
    assert complete['status'] == 'COMPLETE' and complete['A1_real_runs'] == 1
    for name,digest in complete['outputs_sha256'].items():
        assert sha((OUT/name).read_bytes()) == digest
    gp = Path('eval/gold/v1')
    assert sha((gp/'MANIFEST.sha256').read_bytes()) == GOLD_SHA
    assert not gold.validate(gp) and not gold.manifest_problems(gp)
    spans,_,confirmed = gold.evaluation_set(gp)
    assert len(spans) == len(confirmed) == 96 and sum(len(s['question_ids']) for s in spans) == 101
    assessments = gold.load_jsonl(gp/'adjudications.jsonl')
    for s in spans:
        rel = {a['assessor']:a['value'] for a in assessments if a['field']=='relevance' and a['span_id']==s['span_id']}
        who = next((a for a in gold.PRECEDENCE if a in rel),None)
        s['relevance'] = rel[who] if who else None
        s['table_id'] = (s.get('table') or {}).get('id')
    questions = load(gp/'questions.json')['questions']; views = load(INPUT/'views.json')
    originals = {d['doc_id']:d for d in load(INPUT/'originals.json')['documents']}
    diag = load(OUT/'search-diagnostics.json')
    inventory = {m:read_jsonl(OUT/(m+'-passages.jsonl')) for m in ('A0','A1')}
    location = {m:{p['chunk_id']:locate(p,views,originals) for p in inventory[m]} for m in inventory}
    source = {s['span_id']:occurrences(s,views) for s in spans}
    matches = {m:{s['span_id']:complete_ids(s,source[s['span_id']],inventory[m]) for s in spans} for m in inventory}
    matrix = []; metrics = {'A0':{},'A1':{}}; missing = {'A0':{},'A1':{}}
    for s in spans:
        sid = s['span_id']; row = {**s,'source_occurrences':source[sid],'methods':{}}
        for m in inventory:
            row['methods'][m] = {'complete_generated_ids':matches[m][sid],'questions':{}}
            for qid in s['question_ids']:
                d = diag[qid][m]; positions = {h['chunk_id']:h['rank'] for h in d['full_ranking']}
                rank = min((positions[c] for c in matches[m][sid] if c in positions),default=None)
                output = load(OUT/(m+'-'+qid+'-top50.json'))
                actual = [p for p in output if p['chunk_id'] in matches[m][sid]]
                bad = [p['chunk_id'] for p in actual if not location[m][p['chunk_id']]]
                # PDF pages of the actual quote are also retained for manual
                # comparison with the assessor-proposed pages, without substituting
                # gold positions for the independently reconstructed source page.
                raw_ids = {h['chunk_id'] for h in d['raw_ranking']}
                full_ids = set(positions)
                row['methods'][m]['questions'][qid] = {
                    'first_complete_rank':rank,'output_complete_ids':[p['chunk_id'] for p in actual],
                    'incorrect_localization_ids':bad,
                    'complete_at':{str(k):any(p['rank']<=k for p in actual) for k in (10,20,50)},
                    'first_proven_loss_at20':primary_loss(source[sid],matches[m][sid],d['eligible_ids'],raw_ids,full_ids,rank,
                        any(p['rank']<=20 for p in actual),not bad),
                    'eligible_complete_ids':sorted(set(matches[m][sid]) & set(d['eligible_ids'])),
                    'raw_lexical_complete_ids':sorted(set(matches[m][sid]) & raw_ids)}
        matrix.append(row)
    for q in questions:
        qid = q['id']
        for m in inventory:
            output = load(OUT/(m+'-'+qid+'-top50.json'))
            assert len(output)<=50 and all(len(p['text'])<=BUDGET for p in output)
            rows = []
            for s in spans:
                if qid not in s['question_ids']:
                    continue
                sid = s['span_id']
                rank = min((p['rank'] for p in output if p['chunk_id'] in matches[m][sid]),default=None)
                rows.append({**s,'chunk_runs':[[cid] for cid in matches[m][sid]],'ambiguous':False,
                    'ranks':{'e8a':{'lenient':rank,'strict':rank}}})
            metrics[m][qid] = {}
            relevant = [s for s in rows if (s['relevance'] or 0)>=1]
            def hit(s,k):
                r = s['ranks']['e8a']['strict']
                return r is not None and r<=k
            for k in (10,20,50):
                measure = gold.question_metrics(q,rows,[p['chunk_id'] for p in output],gold.supersession(spans),'e8a',k)
                result = {key:measure[key] for key in KEYS}
                result['full_span_ids'] = [s['span_id'] for s in relevant if hit(s,k)]
                who,proposals = gold.required_facts(q)
                facts = {s['fact_id'] for s in relevant if hit(s,k)}
                result['required_groups'] = [{'group':i,'alternatives':alts,'met':bool(facts & set(alts)),
                    'supporting_fact_ids':sorted(facts & set(alts))} for i,alts in enumerate(proposals.get(who,[]))]
                if k>=20:
                    tables = {}
                    for s in relevant:
                        if s['table_id']:
                            tables.setdefault((s['doc_id'],s['table_id']),[]).append(s)
                    result['complete_tables'] = [sum(all(hit(s,k) for s in table) for table in tables.values()),len(tables)]
                    result['table_details'] = [{'doc_id':key[0],'table_id':key[1],
                        'complete':all(hit(s,k) for s in table),'missing_span_ids':[s['span_id'] for s in table if not hit(s,k)]}
                        for key,table in tables.items()]
                    full = [p for p in output[:k] if any(p['chunk_id'] in matches[m][s['span_id']] for s in relevant)]
                    result['correct_localization_passages'] = [sum(location[m][p['chunk_id']] for p in full),len(full)]
                    result['incorrect_localization_ids'] = [p['chunk_id'] for p in full if not location[m][p['chunk_id']]]
                    result['evidenced_source_documents'] = sorted({s['doc_id'] for s in relevant if hit(s,k)})
                    result['evidenced_document_count'] = len(result['evidenced_source_documents'])
                    result['documents_present_in_output'] = len({p['doc_id'] for p in output[:k]})
                metrics[m][qid][str(k)] = result
            missing[m][qid] = [{'span_id':s['span_id'],'doc_id':s['doc_id'],'quote':s['quote'],
                'fact_id':s['fact_id'],'relevance':s['relevance'],
                **next(r for r in matrix if r['span_id']==s['span_id'])['methods'][m]['questions'][qid]}
                for s in relevant if not hit(s,20)]
    gain = sum(metrics['A1'][q['id']]['20']['recall_rel2'][0]-metrics['A0'][q['id']]['20']['recall_rel2'][0] for q in questions)
    regressions = [q['id'] for q in questions if metrics['A1'][q['id']]['20']['required_facts_met'][0]<metrics['A0'][q['id']]['20']['required_facts_met'][0]]
    localization_errors = sum(len(metrics[m][q['id']][str(k)]['incorrect_localization_ids']) for m in metrics for q in questions for k in (20,50))
    checks = {'R2_at20_gain_at_least_two':gain>=2,'no_required_group_regression_at20':not regressions,
        'de4_all_three_required_groups_at20':metrics['A1']['de-4']['20']['required_facts_met']==[3,3],
        'no_incorrect_localization_for_complete_evidence':localization_errors==0,'equal_budgets':True}
    write(OUT/'comparison.json',{'status':'COMPLETE','methods':['A0','A1'],'metrics':metrics,
        'decision':{'result':'GO' if all(checks.values()) else 'NO-GO','checks':checks,
            'R2_at20_gain':gain,'required_group_regressions':regressions,'localization_errors':localization_errors},
        'gold':{'unique_spans':96,'question_span_pairs':101,'manifest_sha256':GOLD_SHA,
            'source_matched_spans':sum(bool(x) for x in source.values()),'unchanged_aggregation':'evaluate_gold.question_metrics'},
        'budget':{'characters_per_passage':BUDGET,'primary_passages':20,'diagnostic_passages':50},
        'missing_at20':missing,'documents_available':8,'pdf_pages_available':61,
        'limits':['Known, gold-adjacent development documents; no automatic source selection.',
            'One deterministic A1 run; no parameter tuning; no production approval.',
            'Main recall uses frozen table-unit aggregation; complete_tables requires every relevant gold cell in that table.',
            'Only a complete returned passage counts; overlapping partial passages are not concatenated.',
            'Localization verified against named PDF-derived exports; no invented PDF byte offsets.']})
    write(OUT/'loss-matrix.json',{'unique_spans':96,'question_span_pairs':101,'spans':matrix,
        'first_loss_counts':{m:dict(Counter(x['first_proven_loss_at20'] for r in matrix for x in r['methods'][m]['questions'].values())) for m in inventory},
        'localization_audit':{m:{'checked_passages':len(location[m]),'incorrect_ids':[cid for cid,ok in location[m].items() if not ok]} for m in inventory}})
    print('E8a completed:', 'GO' if all(checks.values()) else 'NO-GO', checks)

if __name__ == '__main__':
    main()

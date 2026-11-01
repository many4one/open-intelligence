"""E1 experiment rules and replay, with unrelated fictional questions and fake vectors."""
import copy
import importlib.util
import json
from pathlib import Path
import sys

import pytest
from open_intelligence.cli_common import context

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path(__file__).parent))
from test_documents import root, no_network
from test_embeddings import corpus, embedded, FakeEncoder

spec=importlib.util.spec_from_file_location('e1_candidates',ROOT/'scripts/e1_candidates.py')
e1=importlib.util.module_from_spec(spec)
spec.loader.exec_module(e1)
RULES=json.loads((ROOT/'eval/experiments/e1-v1.json').read_text())


def test_generic_plans_are_deterministic_bounded_and_preserve_original():
    question='Welche Fluggesellschaften betreiben regionale Verbindungen, und welche Flughäfen berichten Verspätungen?'
    plan=e1.query_plan(question,RULES)
    assert plan==e1.query_plan(question,RULES)
    assert plan['A_original']==plan['A50_control']==[question]
    assert 1<len(plan['B_decomposition'])<=5
    assert 1<len(plan['C_surface'])<=3
    assert all(qs[0]==question and len(qs)<=7 for qs in plan.values())
    assert set(plan['D_union'])==set(plan['B_decomposition'])|set(plan['C_surface'])
    assert any('Verbindung' in q and 'Verbindungen' not in q for q in plan['C_surface'])
    assert e1.distinct_queries('Topic', [' topic ', 'TOPIC', 'different', 'different'])==['Topic','different']
    assert e1.query_plan('rain',RULES)['D_union']==['rain']


def hit(cid,rank,sha='a'):
    return {'chunk_id':cid,'sha256':sha,'rank':rank,'score':0.5}


def record(words,semantic):
    return {'trace':{'candidates':{'bm25':words,'cosine':semantic}}}


def test_union_deduplication_and_round_robin_have_a_real_global_budget():
    records={e1.digest('one'):record([hit(f'w{i}',i) for i in range(1,51)],
                                    [hit(f's{i}',i) for i in range(1,51)]),
             e1.digest('two'):record([hit('w1',1),hit('new',2)],[])}
    one=e1.candidates(['one'],records,50,60)
    assert len(one['raw_union'])==100 and len(one['pool'])==50
    assert [h['chunk_id'] for h in one['pool'][:4]]==['w1','s1','w2','s2']
    merged=e1.candidates(['one','two'],records,50,60)
    assert len(merged['raw_union'])==101 and len(merged['pool'])==50
    assert len({e1.key(h) for h in merged['pool']})==50
    assert merged==e1.candidates(['one','two','one'],records,50,60)
    assert e1.candidates(['one'],records,None,60)['ranking'][:2]==one['ranking'][:2]
    records[e1.digest('same-id')]=record([hit('same',1,'a')],[hit('same',1,'b')])
    assert len(e1.candidates(['same-id'],records,50,60)['pool'])==2
    records[e1.digest('broken')]=record([hit('same',1),hit('same',2)],[])
    with pytest.raises(ValueError,match='duplicate'):
        e1.candidates(['broken'],records,50,60)


def test_capture_and_model_free_replay_preserve_index_and_production_baseline(root):
    corpus(root); encoder=FakeEncoder(); embedded(root,encoder=encoder)
    ctx=context(root,None); index=root/'documents.sqlite3'; before=index.read_bytes()
    query='Krypto Gesetzgebung'
    entry=e1.capture_query(ctx,query,encoder.info,real=encoder)
    replay=e1.capture_query(ctx,query,encoder.info,previous=json.loads(json.dumps(entry)))
    assert replay==entry and index.read_bytes()==before
    selection=e1.candidates([query],{e1.digest(query):entry},None,60)
    assert [e1.key(h) for h in selection['ranking'][:50]]==[e1.key(h) for h in entry['original_hybrid']]
    assert [round(h['rrf'],6) for h in selection['ranking'][:50]]==[h['scores']['rrf'] for h in entry['original_hybrid']]
    bad=copy.deepcopy(entry);bad['vector'][0]+=1
    with pytest.raises(ValueError,match='replay differs'):
        e1.capture_query(ctx,query,encoder.info,previous=bad)
    bad=copy.deepcopy(entry);bad['vector']=[float('nan')]*8
    with pytest.raises(ValueError,match='invalid'):
        e1.capture_query(ctx,query,encoder.info,previous=bad)
    assert index.read_bytes()==before


def test_pool_and_final_metrics_keep_table_units_and_question_denominators():
    q={'id':'unseen','required_facts':[['F1'],['F2']]}
    base={'doc_id':'fictional','relevance':2,'ambiguous':False,'table_id':None,'ranks':{'legacy':{}}}
    rows=[{**base,'span_id':'X1','fact_id':'F1','chunk_runs':[['c1']],'table_id':'t'},
          {**base,'span_id':'X2','fact_id':'F1','chunk_runs':[['c2']],'table_id':'t'},
          {**base,'span_id':'X3','fact_id':'F2','chunk_runs':[['c3']]}]
    saved=copy.deepcopy(rows)
    ranked=[hit('irrelevant',1),hit('c2',2),hit('c3',3)]
    pool=e1.metrics(q,rows,ranked,set(),3)
    final=e1.metrics(q,rows,ranked,set(),1)
    assert pool['recall_rel2']==[2,2] and pool['required_facts_met']==[2,2]
    assert final['recall_rel2']==[0,2] and final['required_facts_met']==[0,2]
    assert rows==saved
    assert e1.found_pairs(rows,ranked)==['X2','X3']


def test_replay_rejects_changed_inputs_and_missing_or_extra_queries():
    bindings={'index':'frozen','spec':'preregistered','reference':'verified'}
    plans={'unseen':e1.query_plan('rain',RULES)}
    capture={'format':'e1-capture/v1','bindings':bindings,'plans':plans,'queries':{e1.digest('rain'):{}}}
    e1.check_capture(capture,bindings,plans)
    for field in bindings:
        changed={**bindings,field:'different'}
        with pytest.raises(ValueError,match='replay bindings'):
            e1.check_capture(capture,changed,plans)
    for queries in ({},{**capture['queries'],'unexpected':{}}):
        with pytest.raises(ValueError,match='query set'):
            e1.check_capture({**capture,'queries':queries},bindings,plans)
    with pytest.raises(ValueError,match='query plans'):
        e1.check_capture(capture,bindings,{'unseen':e1.query_plan('snow',RULES)})

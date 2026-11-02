"""Internal Actions client. Source-only mount, no repository or evaluation data."""
import copy
import json
import os
from pathlib import Path
import resource
import time
from urllib.request import ProxyHandler, Request, build_opener
from common import BUDGET, load, write, jsonl, read_jsonl, sha
from hierarchy import build, eligible, deduplicate, COARSE, PAGE_WEIGHT, source_piece

INPUT = Path('/input')
OUT = Path('/output')

class Client:
    def __init__(self):
        # Dedicated internal Compose service only; no external endpoint.
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method, path, body=None, ndjson=False):
        data = (body.encode() if ndjson else json.dumps(body,allow_nan=False).encode()) if body is not None else None
        request = Request('http://opensearch:9200'+path,data=data,method=method,
            headers={'Content-Type':'application/x-ndjson' if ndjson else 'application/json'})
        with self.opener.open(request,timeout=120) as response:
            return json.load(response)

def query_body(question, count, ids=None):
    query = {'multi_match':{'query':question,'fields':['text','heading_path']}}
    if ids is not None:
        query = {'bool':{'must':[query],'filter':[{'terms':{'chunk_id':ids}}]}}
    return {'size':count,'track_total_hits':True,'query':query,'_source':False}

def query(client, index, question, count, ids=None):
    body = query_body(question,count,ids)
    start = time.monotonic()
    result = client.request('POST','/'+index+'/_search',body)
    assert not result['timed_out'] and not result['_shards']['failed']
    return [{'chunk_id':h['_id'],'score':h['_score']} for h in result['hits']['hits']], {
        'wall_ms':1000*(time.monotonic()-start),'took_ms':result['took'],'dsl':body,'total_hits':result['hits']['total']}

def node(client):
    n = next(iter(client.request('GET','/_nodes/stats/process,jvm')['nodes'].values()))
    return {'cpu_total_ms':n['process']['cpu']['total_in_millis'],
        'jvm_heap_used_bytes':n['jvm']['mem']['heap_used_in_bytes'],'timestamp':n['jvm']['timestamp']}

def import_index(client, index, records, original=False):
    mapping = copy.deepcopy(load(INPUT/'index_mapping.json'))
    mapping['mappings']['properties']['vector']['dimension'] = 1024
    client.request('PUT','/'+index,mapping)
    started = time.monotonic(); before = node(client)
    for offset in range(0,len(records),32):
        batch = records[offset:offset+32]
        documents = batch if original else [
            {k:p[k] for k in ('chunk_id','text','heading_path','pages')} for p in batch]
        payload = ''.join(json.dumps({'index':{'_index':index,'_id':p['chunk_id']}})+'\n'+
                           json.dumps(p,allow_nan=False)+'\n' for p in documents)
        assert not client.request('POST','/_bulk',payload,ndjson=True)['errors']
        restored = client.request('POST','/'+index+'/_mget',{'ids':[p['chunk_id'] for p in documents]})['docs']
        assert all(r['found'] and r['_source']==p for r,p in zip(restored,documents))
    client.request('POST','/'+index+'/_refresh')
    assert client.request('GET','/'+index+'/_count')['count'] == len(records)
    return {'seconds':time.monotonic()-started,'records':len(records),'before':before,'after':node(client),
        'mapping':client.request('GET','/'+index+'/_mapping'),
        'settings':client.request('GET','/'+index+'/_settings?include_defaults=true'),
        'stats':client.request('GET','/'+index+'/_stats/store,docs,segments'),
        'analyzer':client.request('POST','/'+index+'/_analyze',{'field':'text','text':'Die Häuser und Haus'}),
        'all_source_roundtrips_exact':True}

def wrap_a0(record, views):
    loc = record['document']['locator']; d = record['document']
    end = min(record['text_end'],record['text_start']+BUDGET)
    piece = source_piece(views,d['doc_id'],loc['view'],record['text_start'],end)
    assert piece['text'] == record['text'][:BUDGET]
    return {'chunk_id':record['chunk_id'],'doc_id':d['doc_id'],'sha256':record['sha256'],
        'source_url':d['source_url'],'text':piece['text'],'pages':piece['pages'],'pieces':[piece],
        'kind':'unchanged-e7b-chunk','original_character_count':len(record['text']),
        'budget_clipped':len(record['text'])>BUDGET,'byte_start':None,'byte_end':None}

def annotate(rows):
    for n,p in enumerate(rows,1):
        p['rank'] = n
        p['overlaps_in_output'] = [q['chunk_id'] for q in rows if p['chunk_id'] != q['chunk_id']
            and p['doc_id']==q['doc_id'] and any(x['view']==y['view'] and x['start']<y['end'] and y['start']<x['end']
                for x in p['pieces'] for y in q['pieces'])]
    return rows

def main():
    assert os.environ.get('GITHUB_ACTIONS') == 'true'
    assert not Path('/input/gold').exists() and not Path('/source').exists()
    client = Client(); assert client.request('GET','/')['version']['number'] == '3.9.0'
    start = time.monotonic(); cpu = time.process_time()
    views = load(INPUT/'views.json'); documents = load(INPUT/'originals.json')['documents']
    questions = load(INPUT/'questions.json'); assert all(set(q)=={'id','question'} for q in questions)
    original = read_jsonl(INPUT/'new-records.jsonl')
    a0 = [wrap_a0(p,views) for p in original]
    coarse,fine = build(views,documents)
    inventory = {'A0':a0,'A1':fine}
    jsonl(OUT/'A0-passages.jsonl',a0); jsonl(OUT/'A1-passages.jsonl',fine); jsonl(OUT/'coarse-regions.jsonl',coarse)
    resources = {'A0_import':import_index(client,'poc-e8a-a0',original,True),
        'A1_coarse_import':import_index(client,'poc-e8a-regions',coarse),
        'A1_fine_import':import_index(client,'poc-e8a-passages',fine)}
    outputs,diagnostics = {},{}
    for q in questions:
        qid = q['id']; outputs[qid] = {}; diagnostics[qid] = {}
        hits,t = query(client,'poc-e8a-a0',q['question'],len(original))
        by = {p['chunk_id']:p for p in a0}
        ranked = [{**by[h['chunk_id']],**h,'raw_rank':n} for n,h in enumerate(hits,1)]
        all_a0,suppressed = deduplicate(ranked)
        outputs[qid]['A0'] = annotate(all_a0[:50])
        diagnostics[qid]['A0'] = {'latency':t,'full_ranking':[{'chunk_id':p['chunk_id'],'rank':i,'score':p['score']} for i,p in enumerate(all_a0,1)],
            'raw_ranking':hits,'suppressed':suppressed,'eligible_ids':list(by)}
        coarse_hits,ct = query(client,'poc-e8a-regions',q['question'],len(coarse))
        cb = {p['chunk_id']:p for p in coarse}
        selected = [cb[h['chunk_id']] for h in sorted(coarse_hits,key=lambda h:(-h['score'],h['chunk_id']))[:COARSE]]
        allowed = [p['chunk_id'] for p in fine if eligible(p,selected)]
        fine_hits,ft = query(client,'poc-e8a-passages',q['question'],len(fine),allowed) if allowed else ([],{'wall_ms':0,'took_ms':0})
        max_coarse = max((h['score'] for h in coarse_hits),default=1) or 1
        max_fine = max((h['score'] for h in fine_hits),default=1) or 1
        by = {p['chunk_id']:p for p in fine}; ranked = []
        for h in fine_hits:
            p = by[h['chunk_id']]
            region_score = max((x['score']/max_coarse for x in coarse_hits
                if x['chunk_id'] in {s['chunk_id'] for s in selected} and eligible(p,[cb[x['chunk_id']]])),default=0)
            ranked.append({**p,'score':h['score']/max_fine+PAGE_WEIGHT*region_score,
                'fine_bm25':h['score'],'coarse_normalized':region_score})
        ranked.sort(key=lambda p:(-p['score'],p['chunk_id']))
        all_a1,suppressed = deduplicate(ranked)
        outputs[qid]['A1'] = annotate(all_a1[:50])
        diagnostics[qid]['A1'] = {'coarse_latency':ct,'fine_latency':ft,
            'selected_regions':[s['chunk_id'] for s in selected],'coarse_ranking':coarse_hits,
            'eligible_ids':allowed,'raw_ranking':[{'chunk_id':p['chunk_id'],'score':p['score']} for p in ranked],
            'full_ranking':[{'chunk_id':p['chunk_id'],'rank':i,'score':p['score']} for i,p in enumerate(all_a1,1)],'suppressed':suppressed}
        for method in ('A0','A1'):
            rows = outputs[qid][method]
            assert len(rows)<=50 and all(len(p['text'])<=BUDGET for p in rows)
            write(OUT/(method+'-'+qid+'-top20.json'),rows[:20])
            write(OUT/(method+'-'+qid+'-top50.json'),rows)
    write(OUT/'search-diagnostics.json',diagnostics)
    write(OUT/'resources-search.json',{'imports':resources,'wall_seconds':time.monotonic()-start,
        'cpu_seconds':time.process_time()-cpu,'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
        'client_cgroup_memory_peak_bytes':int(Path('/sys/fs/cgroup/memory.peak').read_text()),
        'node_after_search':node(client),'documents':8,'pdf_pages':61,'A0_passages':len(a0),'A1_passages':len(fine),
        'A1_coarse_regions':len(coarse),'note':'Client and server peaks are cumulative; single unpaired measurements establish no performance advantage.'})
    write(OUT/'search-complete.json',{'status':'COMPLETE','A1_real_runs':1,
        'outputs_sha256':{p.name:sha(p.read_bytes()) for p in sorted(OUT.glob('*')) if p.is_file()}})

if __name__ == '__main__':
    main()

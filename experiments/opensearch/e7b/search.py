"""Actions internal client: unchanged #73 import/query, one gated representation."""
import copy
import json
from pathlib import Path
import resource
import sqlite3
import sys
import time
from common import reference,load,write,sha,DB_SHA,logical_ids,document_id
sys.path.insert(0,str(reference()/'experiments/opensearch'))
import quality_opensearch as previous
from import_chunks import Client,read_chunks,record_from_row,verify_roundtrip

OUT=Path('/output');INPUT=Path('/input')

def records(path):
    report,first=read_chunks(path,data_kind='public-baseline',limit=1);identity=first[0]['embedding_profile']
    with sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute('SELECT c.*,e.vector FROM chunks c JOIN embeddings e ON c.id=e.chunk ORDER BY c.chunk_id')
        return [record_from_row(db,r,identity,'public-baseline',('dip','lda','neuris')) for r in rows],identity

def query(client,index,question,size):
    body={'size':size,'track_total_hits':True,'query':{'multi_match':{'query':question,'fields':['text','heading_path']}},
          '_source':['chunk_id','sha256','scope','data_kind']}
    start=time.monotonic();result=client.request('POST','/'+index+'/_search',body);wall=time.monotonic()-start
    assert not result['timed_out'] and not result['_shards']['failed']
    hits=[]
    for rank,h in enumerate(result['hits']['hits'],1):
        s=h['_source'];assert s['scope']=='public' and s['data_kind'] in ('public-baseline','public-e7b')
        hits.append({'rank':rank,'chunk_id':h['_id'],'sha256':s['sha256'],'score':h['_score']})
    return hits,{'wall_ms':wall*1000,'took_ms':result['took'],'total_hits':result['hits']['total'],'dsl':body}

def fingerprint(client,index,data):
    return {'mapping':client.request('GET','/'+index+'/_mapping'),
            'settings':client.request('GET','/'+index+'/_settings?include_defaults=true'),
            'stats':client.request('GET','/'+index+'/_stats/store,docs,segments'),
            'text_analysis':client.request('POST','/'+index+'/_analyze',{'field':'text','text':'Die Häuser und Haus'}),
            'heading_analysis':client.request('POST','/'+index+'/_analyze',{'field':'heading_path','text':'Die Häuser und Haus'}),
            'record_ids':[d['chunk_id'] for d in data]}

def searches(client,index,count):
    ranked,full,latency={},{},{}
    for q in load(INPUT/'questions.json')['questions']:
        hits,t=query(client,index,q['question'],50)
        allhits,diag=query(client,index,q['question'],count)
        assert allhits[:50]==hits and len(allhits)==diag['total_hits']['value']
        ranked[q['id']],full[q['id']],latency[q['id']]=hits,allhits,{'top50':t,'full_diagnostic':diag}
    return {'rankings':ranked,'full_rankings':full,'latency':latency}

def node_resources(client):
    nodes=client.request('GET','/_nodes/stats/process,jvm')['nodes']
    assert len(nodes)==1
    n=next(iter(nodes.values()))
    return {'cpu_total_ms':n['process']['cpu']['total_in_millis'],
            'jvm_heap_used_bytes':n['jvm']['mem']['heap_used_in_bytes'],
            'timestamp':n['jvm']['timestamp']}

def main():
    phase=sys.argv[1];client=Client();path=INPUT/'qwen-index.sqlite3'
    assert sha(path.read_bytes())==DB_SHA and client.request('GET','/')['version']['number']=='3.9.0'
    data,identity=records(path)
    assert len(data)==4451 and len({d['sha256'] for d in data})==201
    snapshots={'before_A_import':node_resources(client)}
    start=time.monotonic();report=previous.import_all(client,str(path))
    snapshots['after_A_import']=node_resources(client)
    baseline={**searches(client,previous.INDEX,len(data)),'import':report,'configuration':fingerprint(client,previous.INDEX,data)}
    expected6=load(reference()/'e6-results/rankings.json')['output_top50']['B']
    expected73=load(reference()/'experiments/opensearch/results/rankings.json')['opensearch']
    differences=[]
    for qid,hits in baseline['rankings'].items():
        if hits!=expected6[qid]:differences.append({'question':qid,'reference':'E6 IDs/scores'})
        if [h['chunk_id'] for h in hits]!=[h['chunk_id'] for h in expected73[qid]['bm25']]:differences.append({'question':qid,'reference':'PR73 IDs'})
    baseline['baseline_top50_exact']=not differences;baseline['baseline_differences']=differences
    baseline['seconds_including_import_and_diagnostics']=time.monotonic()-start
    write(OUT/'baseline.json',baseline)
    snapshots['after_A_searches']=node_resources(client)
    if phase=='B':
        assert baseline['baseline_top50_exact'],'BLOCKED: baseline cannot be reproduced exactly'
        replacements=[json.loads(l) for l in (INPUT/'new-records.jsonl').read_text().splitlines()]
        originals=load(INPUT/'originals.json')['documents'];old_shas={d['text_original']['sha256'] for d in originals}
        keep=[d for d in data if d['sha256'] not in old_shas]
        ids=logical_ids(originals);candidate=sorted(keep+replacements,key=lambda d:d['chunk_id'])
        assert len({document_id(d['sha256'],ids) for d in candidate})==201
        assert {document_id(d['sha256'],ids) for d in candidate}=={document_id(d['sha256'],ids) for d in data}
        assert not old_shas&{d['sha256'] for d in candidate}
        assert len({d['chunk_id'] for d in candidate})==len(candidate)
        index='poc-e7b-poppler';mapping=load(reference()/'experiments/opensearch/index_mapping.json')
        mapping['mappings']['properties']['vector']['dimension']=identity['dimensions']
        mapping['mappings']['_meta']={'baseline_source_sha256':DB_SHA,'new_representation':'E7b fixed Poppler windows and bridges'}
        client.request('PUT','/'+index,mapping);start=time.monotonic()
        snapshots['before_B_import']=node_resources(client)
        for offset in range(0,len(candidate),32):
            batch=candidate[offset:offset+32]
            payload=''.join(json.dumps({'index':{'_index':index,'_id':d['chunk_id']}})+'\n'+json.dumps(d,allow_nan=False)+'\n' for d in batch)
            bulk=client.request('POST','/_bulk',payload,ndjson=True);assert not bulk['errors']
            restored=client.request('POST','/'+index+'/_mget',{'ids':[d['chunk_id'] for d in batch]})['docs']
            for d,r in zip(batch,restored):
                assert r['found']
                if 'vector' in d:verify_roundtrip(d,r['_source'],identity['dimensions'])
                else:assert r['_source']==d
        client.request('POST','/'+index+'/_refresh')
        assert client.request('GET','/'+index+'/_count')['count']==len(candidate)
        import_seconds=time.monotonic()-start
        snapshots['after_B_import']=node_resources(client)
        experiment={**searches(client,index,len(candidate)),'configuration':fingerprint(client,index,candidate),
           'import_seconds':import_seconds,'chunks':len(candidate),'unchanged_records':len(keep),
           'unchanged_documents':len({d['sha256'] for d in keep}),'replaced_documents':len(old_shas),
           'logical_document_set_exact':True,'old_new_duplicates':False,'all_fields_roundtrip':True,
           'unchanged_records_sha256':sha(json.dumps(keep,sort_keys=True,separators=(',',':')).encode())}
        assert experiment['unchanged_documents']==193
        write(OUT/'experiment.json',experiment)
        snapshots['after_B_searches']=node_resources(client)
    write(OUT/'node-resources.json',snapshots)
    assert sha(path.read_bytes())==DB_SHA
    write(OUT/'client-resources.json',{'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
         'cgroup_peak_bytes':int(Path('/sys/fs/cgroup/memory.peak').read_text()),
         'cpu_seconds':resource.getrusage(resource.RUSAGE_SELF).ru_utime+resource.getrusage(resource.RUSAGE_SELF).ru_stime})
    print('PASS: phase '+phase+', original baseline Top50 IDs/scores exactly reproduced; no vector search')

if __name__=='__main__':main()

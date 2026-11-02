"""One registered, gold-independent representation of the eight verified PDFs.

Run only in Actions, after committed Phase-A gate. All offsets are Unicode
character positions in named exports. No PDF byte or section claims.
"""
from collections import Counter
import json
from pathlib import Path
import re
import resource
import time
from common import load,write,sha

ROOT=Path('work/e7b');INPUT=ROOT/'input';OUT=ROOT/'output'
METHOD=Path('experiments/opensearch/e7b/METHOD.md')
MAXIMUM=1500
OVERLAP=300

def windows(text,start,end):
    """Exact source slices, no stripping, deterministic progress and overlap."""
    while start<end:
        stop=min(start+MAXIMUM,end)
        if stop<end:
            lower=start+MAXIMUM//2
            for pattern in (r'\n[ \t]*\n',r'\n',r'\s'):
                boundaries=[m.end() for m in re.finditer(pattern,text[lower:stop])]
                if boundaries:
                    stop=lower+boundaries[-1];break
        yield start,stop
        if stop==end:break
        start=stop-OVERLAP

def clean_reading(text,edges):
    removed=set();proof=[]
    for edge in edges:
        if edge.get('identified') is not True or not edge.get('ranges'):continue
        assert edge.get('evidence'),'No deletion without existing strict PDF artifact proof'
        for a,b in edge['ranges']:
            assert 0<=a<b<=len(text) and '\f' not in text[a:b]
            removed.update(range(a,b))
        proof.append(edge)
    keep=[i for i in range(len(text)) if i not in removed]
    return ''.join(text[i] for i in keep),keep,proof

def raw_spans(mapping,start,end):
    groups=[]
    for pos in mapping[start:end]:
        if groups and groups[-1][1]==pos:groups[-1][1]=pos+1
        else:groups.append([pos,pos+1])
    return groups

def page_segments(text,count):
    starts=[0]+[m.end() for m in re.finditer('\f',text)]
    ends=[m.start() for m in re.finditer('\f',text)]+[len(text)]
    segments=[{'start':a,'end':b,'pages':[n]} for n,(a,b) in enumerate(zip(starts,ends),1) if n<=count]
    assert len(segments)==count and all(not text[a:b].strip() for a,b in zip(starts[count:],ends[count:]))
    return segments

def pages_for(spans,segments):
    return sorted({p for a,b in spans for s in segments if s['start']<b and s['end']>a for p in s['pages']})

def length_stats(lengths):
    values=sorted(lengths)
    return {'count':len(values),'min':values[0],'p25':values[int((len(values)-1)*.25)],'median':values[len(values)//2],
            'p75':values[int((len(values)-1)*.75)],'p95':values[int((len(values)-1)*.95)],'max':values[-1],
            'mean':sum(values)/len(values),'total_characters_including_overlap':sum(values)}

def main():
    start=time.monotonic();cpu=time.process_time();method=sha(METHOD.read_bytes())
    gate=load('experiments/opensearch/e7b/results/phase-a-gate.json')
    assert gate['status']=='READY' and gate['baseline_reproduced']
    assert sha(Path('experiments/opensearch/e7b/results/loss-matrix.json').read_bytes())==gate['loss_matrix_sha256']
    docs=load(INPUT/'originals.json')['documents'];records=[];views={};inventory=[]
    for d in docs:
        assert sha((INPUT/'pdfs'/d['file']).read_bytes())==d['sha256']
        export=INPUT/'exports/full'/d['doc_id'].replace('/','-')/'A.json';a=load(export)
        layout=a['text'];raw=a['reading_order'];assert raw==a['pdf_reference_layers']['reading_order']
        reading,mapping,removed=clean_reading(raw,a['pdf_reference_layers']['edges'])
        rsegments=page_segments(raw,a['pages']);lsegments=a['segments']
        views[d['doc_id']]={'layout':{'text':layout,'sha256':sha(layout.encode()),'segments':lsegments},
            'reading_bridge':{'text':reading,'sha256':sha(reading.encode()),'raw_text':raw,'raw_sha256':sha(raw.encode()),
                              'raw_segments':rsegments,'removed_artifacts':removed,'to_raw':mapping}}
        specifications=[('layout',lo,hi) for seg in lsegments for lo,hi in windows(layout,seg['start'],seg['end'])]
        ffs=[m.start() for m in re.finditer('\f',reading)]
        # Every real adjacent-page boundary, excluding the trailing terminal form feed.
        assert len(ffs) in (a['pages']-1,a['pages'])
        for n,pos in enumerate(ffs[:a['pages']-1]):
            lo=max(ffs[n-1]+1 if n else 0,pos-MAXIMUM)
            hi=min(ffs[n+1] if n+1<len(ffs) else len(reading),pos+1+MAXIMUM)
            specifications.append(('reading_bridge',lo,hi))
        for sequence,(view,lo,hi) in enumerate(specifications):
            text=views[d['doc_id']][view]['text'][lo:hi]
            spans=[[lo,hi]] if view=='layout' else raw_spans(mapping,lo,hi)
            pages=pages_for(spans,lsegments if view=='layout' else rsegments)
            assert pages and text and (len(text)<=MAXIMUM if view=='layout' else len(text)<=2*MAXIMUM+1)
            raw_text=layout if view=='layout' else raw
            assert ''.join(raw_text[x:y] for x,y in spans)==text
            identity={'pdf_sha256':d['sha256'],'method_sha256':method,'view':view,'start':lo,'end':hi,'text_sha256':sha(text.encode())}
            cid='e7b-'+sha(json.dumps(identity,sort_keys=True,separators=(',',':')).encode())[:40]
            locator={**identity,'basis':'Unicode character offsets in named extraction export; never PDF bytes',
                     'raw_export_spans':spans,'raw_export_sha256':sha(raw_text.encode()),'pages':pages}
            record={'chunk_id':cid,'sha256':d['sha256'],'sequence':sequence,'text':text,'heading_path':'','headings':[],
                    'pages':pages,'kinds':['text'],'text_start':lo,'text_end':hi,'byte_start':None,'byte_end':None,
                    'scope':'public','data_kind':'public-e7b','captures':[d],
                    'document':{'logical_id':'dip:drucksache:'+d['dip_id'],'doc_id':d['doc_id'],
                      'pdf_sha256':d['sha256'],'original_retrieval_id':d['retrieval_id'],'old_DIP_original':d['text_original'],
                      'source_url':d['source_url'],'restrictions':d['restrictions'],'e7a_export_sha256':sha(export.read_bytes()),
                      'locator':locator,'sections':'not inferred','embedding':'none; not reused for new text'}}
            records.append(record)
        inventory.append({'doc_id':d['doc_id'],'pdf_sha256':d['sha256'],'pages':a['pages'],
           'layout_chunks':sum(view=='layout' for view,_,_ in specifications),
           'reading_bridges':sum(view=='reading_bridge' for view,_,_ in specifications),
           'identified_artifact_rows_removed_in_bridge_view_only':len(removed),
           'layout_unchanged':True,'export_sha256':sha(export.read_bytes())})
    assert len({r['chunk_id'] for r in records})==len(records)
    (INPUT/'new-records.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in records))
    write(INPUT/'views.json',views)
    write(OUT/'representation.json',{'method_sha256':method,'documents':inventory,'chunks':len(records),
        'lengths':length_stats([len(r['text']) for r in records]),'full_records_sha256':sha((INPUT/'new-records.jsonl').read_bytes()),
        'views_sha256':sha((INPUT/'views.json').read_bytes()),'all_source_slices_verified':True,
        'all_chunks_have_real_pages':all(r['pages'] for r in records),'pdf_byte_offsets':None,
        'wall_seconds':time.monotonic()-start,'cpu_seconds':time.process_time()-cpu,
        'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024})
    print('PASS: fixed representation, source-slice and page proofs, no gold or question inputs in chunk builder')

if __name__=='__main__':main()

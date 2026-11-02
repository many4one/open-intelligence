"""Isolated extraction worker. No downloader, search, chunking, or gold labels."""
import argparse
import base64
from dataclasses import asdict
import hashlib
import importlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from common import write,sha,check_attachment

def request(method,path,body=None):
    data=None if body is None else json.dumps(body,ensure_ascii=False).encode()
    req=Request('http://tika:9200'+path,data=data,method=method,headers={'Content-Type':'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(req,timeout=240) as r:return json.load(r)
    except HTTPError as error:
        raise ValueError('OpenSearch HTTP '+str(error.code)+': '+error.read(8192).decode(errors='replace')) from None

def attachment(raw):
    pipeline={'description':'E7a extraction only, entire bounded PDF',
              'processors':[{'attachment':{'field':'data','indexed_chars':-1}}, {'remove':{'field':'data'}}]}
    request('PUT','/_ingest/pipeline/e7a-pdf',pipeline)
    config=request('GET','/_ingest/pipeline/e7a-pdf')
    assert config['e7a-pdf']['processors'][0]['attachment']['indexed_chars']==-1
    response=request('POST','/_ingest/pipeline/e7a-pdf/_simulate',{'docs':[{'_source':{'data':base64.b64encode(raw).decode()}}]})
    doc=response['docs'][0]
    if 'error' in doc:raise ValueError('Attachment error: '+json.dumps(doc['error'])[:1000])
    source=doc['doc']['_source'];text=check_attachment(source)
    plugins=request('GET','/_nodes/plugins')
    pluginlist=[p for n in plugins['nodes'].values() for p in n['plugins'] if p['name']=='ingest-attachment']
    if len(pluginlist)!=1:raise ValueError('Exactly one ingest-attachment plugin required')
    assert request('GET','/')['version']['number']=='3.9.0'
    return {'text':text,'metadata':source['attachment'],'pipeline':config,'plugin':pluginlist,
            'engine_version':{'opensearch':'3.9.0','ingest_attachment':pluginlist[0]['version']},
            'pages':'not_provided','segments':[],'sections':'not_provided','tables':'not_provided',
            'lists':'not_provided','footnotes':'not_provided','byte_offsets':'not_provided',
            'indexed_chars':-1,'truncation_guard':'long-fixture smoke plus read-back indexed_chars=-1; fixed input/output bounds'}

def poppler(raw):
    import evaluate_gold as gold
    start=time.monotonic();layers=gold.read_pdf(raw)
    seconds=time.monotonic()-start
    text=layers['layout'];segments=[];offset=0
    pages=text.split('\f')
    if not pages[-1].strip():pages.pop()
    for number,page in enumerate(pages,1):
        segments.append({'start':offset,'end':offset+len(page),'pages':[number],'basis':'Poppler form feed'})
        offset+=len(page)+1
    return {'text':text,'reading_order':layers['reading_order'],'pdf_reference_layers':layers,
            'engine_version':layers['tool'],'pages':len(pages),'segments':segments,
            'sections':'not_provided','tables':'not_provided','lists':'not_provided',
            'footnotes':'not_provided','byte_offsets':'not_provided','diagnostics_included_seconds':seconds}

def docling(raw,name):
    module=importlib.import_module('open_intelligence.documents.extract')
    captured={}
    def factory(fmt,config):
        converter=module.default_converter(fmt,config)
        class Capture:
            def convert(self,*a,**kw):
                result=converter.convert(*a,**kw);captured['result']=result;return result
        return Capture()
    extraction=module.extract(raw,'application/pdf',name,config=module.ExtractionConfig(ocr=False,device='cpu'),docling=factory)
    result={'text':'\n'.join(b.text for b in extraction.blocks),'extraction':asdict(extraction),
            'engine_version':version('docling'),'byte_offsets':'not_provided','pages':extraction.pages,
            'segments':[],'native_document':None,'audit':{},'status':extraction.status}
    result['library_versions']={}
    for package in ('docling','docling-core','docling-ibm-models','torch','torchvision','transformers'):
        try:result['library_versions'][package]=version(package)
        except Exception:result['library_versions'][package]='not_installed'
    converted=captured.get('result');document=getattr(converted,'document',None)
    if document is None:return result
    native=document.export_to_dict();result['native_document']=native
    default_items=list(document.iterate_items())
    default_refs={getattr(item,'self_ref',None) for item,_ in default_items}
    emitted=[]
    for item,_ in default_items:
        label=str(getattr(getattr(item,'label',None),'value',getattr(item,'label',''))).lower()
        if label in module._SKIP_LABELS:continue
        if label=='table':
            if not module._table_rows(item,document):continue
        elif not str(getattr(item,'text','') or '').strip():continue
        prov=getattr(item,'prov',[]) or []
        emitted.append({'ref':getattr(item,'self_ref',None),'label':label,
                        'native_pages':sorted({p.page_no for p in prov}),
                        'provenance':[p.model_dump(mode='json') for p in prov]})
    assert len(emitted)==len(extraction.blocks),'Default projection alignment differs'
    offset=0
    for block,provenance in zip(extraction.blocks,emitted):
        result['segments'].append({'start':offset,'end':offset+len(block.text),
           'pages':[block.page] if block.page else [],'basis':'unchanged default Block.page (prov[0])',
           'native_pages':provenance['native_pages'],'ref':provenance['ref'],'kind':block.kind})
        offset+=len(block.text)+1
    audit=[]
    for collection in ('texts','tables','pictures'):
        for item in native.get(collection,[]):
            label=item.get('label','');prov=item.get('prov',[])
            text=item.get('text') or ''
            if label=='table':
                cells=item.get('data',{}).get('table_cells',[])
                text='\n'.join(str(c.get('text','')) for c in cells)
            audit.append({'ref':item.get('self_ref'),'label':label,'text':text,'provenance':prov,
                          'all_pages':sorted({p['page_no'] for p in prov}),
                          'in_default_iterator':item.get('self_ref') in default_refs,
                          'skipped_by_label':label in module._SKIP_LABELS,
                          'occurs_in_default_text':bool(text) and text in result['text']})
    result['audit']={'items':audit,'default_iterator_count':len(default_items),'default_blocks':len(extraction.blocks),
                    'skip_labels':sorted(module._SKIP_LABELS),'emitted':emitted,
                    'multi_page_emitted_items':[e for e in emitted if len(e['native_pages'])>1],
                    'raw_collection_order':'native document collections, not claimed as reading order'}
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('method',choices=['A','B','C']);p.add_argument('input');p.add_argument('out')
    args=p.parse_args();path=Path(args.input);raw=path.read_bytes();out=Path(args.out)
    assert raw.startswith(b'%PDF-') and len(raw)<=16*1024*1024
    start=time.monotonic();cpu=time.process_time();before=resource.getrusage(resource.RUSAGE_CHILDREN)
    result={'status':'failed','method':args.method,'input_sha256':sha(raw),'input_bytes':len(raw),'warnings':[]}
    try:
        data={'A':poppler,'B':attachment,'C':lambda raw:docling(raw,path.name)}[args.method](raw)
        result.update(data)
        result['status']=data.get('status','ok')
        if not result['text']:result['status']='failed'
        if args.method=='B' and path.name=='long-smoke.pdf':check_attachment({'attachment':{'content':result['text']}},'E7A_COMPLETE_AFTER_100000')
    except Exception as error:
        result.update(status='failed',error=type(error).__name__+': '+str(error)[:1200])
    after=resource.getrusage(resource.RUSAGE_CHILDREN);selfusage=resource.getrusage(resource.RUSAGE_SELF)
    result['resources']={'wall_seconds':time.monotonic()-start,
        'cpu_seconds_self_and_children':time.process_time()-cpu+(after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime),
        'peak_rss_self_bytes':selfusage.ru_maxrss*1024,'peak_rss_children_bytes':after.ru_maxrss*1024,
        'rss_limit':'Self/children RSS are separate peaks, not concurrent sum; JVM excluded from B worker'}
    peak=Path('/sys/fs/cgroup/memory.peak')
    result['resources']['worker_cgroup_peak_bytes']=int(peak.read_text()) if peak.is_file() else None
    text=result.get('text','');result.update(text_characters=len(text),text_utf8_bytes=len(text.encode()),text_sha256=sha(text.encode()))
    write(out.with_suffix('.json'),result)
    out.with_suffix('.txt').write_text(text)
    print(json.dumps({k:result[k] for k in ('method','status','text_characters','resources')}))
    if result['status'] not in ('ok','partial'):raise SystemExit(1)

if __name__=='__main__':main()

"""Gold reference measurement on completed extraction outputs; no search."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys
from common import write,slug,sha
sys.path.insert(0,'scripts')
import evaluate_gold as gold

ROOT=Path('work/e7a');OUT=ROOT/'output'

def locate(quote,text,caption=None,segments=()):
    match=gold.find_all(quote,text,caption)
    if match is None:return {'found':False,'level':None,'matches':[],'page_status':'not_available'}
    level,hits=match;positions=[]
    for start,end in hits:
        pages=sorted({p for s in segments if s['start']<end and s['end']>start for p in s.get('pages',[])})
        positions.append({'text_start':start,'text_end':end,'text_locator_basis':'extraction Unicode character offsets, not PDF bytes',
                          'pages':pages or None,'extracted_wording':text[start:end]})
    return {'found':True,'level':level,'exact':level=='L0','occurrences':len(hits),'matches':positions,
            'page_status':'ambiguous' if len(hits)>1 else 'unique_page_reference' if positions[0]['pages'] else 'not_provided',
            'wording_status':'exact' if level=='L0' else 'normalized_only',
            'class':'NEEDS_MANUAL_REVIEW' if level=='L3' or len(hits)>1 else 'EXACT_MATCH',
            'normalization_running_header_ranges':gold.running_headers(text) if level=='L3' else []}

def fragments(quote,text):
    pieces=[x.strip() for x in re.split(r'(?<=[.;])\s+',quote) if len(x.strip())>=20]
    found=[gold.find_all(piece,text) for piece in pieces]
    starts=[r[1][0][0] for r in found if r]
    return {'fragments':len(pieces),'found':sum(r is not None for r in found),
            'all_in_original_order':bool(pieces) and all(found) and starts==sorted(starts),
            'basis':'diagnostic only, never a full quotation or semantic support claim'}

def table_diagnostics(row,result):
    if not row.get('table'):return None
    hits=[]
    for bi,block in enumerate(result.get('extraction',{}).get('blocks',[])):
        if block['kind']!='table':continue
        for ri,cells in enumerate(block.get('rows') or []):
            joined=' '.join(cells)
            if gold.find_all(row['quote'],joined):hits.append({'block':bi,'row':ri,'cells':cells,'page':block.get('page')})
    return {'native_row_content_matches':hits,'native_tables_available':bool(result.get('extraction',{}).get('blocks')),
            'gold_table_id':row['table'].get('id'),'caption':gold.caption_of(row),
            'warning':'Joined native cells diagnostic is separate from the default serialized text and its reading order'}

def audit_docling(result,reference):
    items=[];text=reference.get('reading_order','');edges=reference.get('edges',[])
    for item in result.get('audit',{}).get('items',[]):
        if not item['text'] or (item['label'] not in ('page_header','page_footer','footnote') and len(item['all_pages'])<=1):continue
        match=gold.find_all(item['text'],text)
        strict=False
        if match:
            intervals=[(a,b) for e in edges if e['identified'] for a,b in e.get('ranges') or []]
            strict=all(any(lo<=a and b<=hi for lo,hi in intervals) for a,b in match[1])
        excluded=item['skipped_by_label'] or not item['in_default_iterator']
        items.append({**item,'excluded_by_default_projection':excluded,
                      'pdf_textlayer_found':match is not None,'pdf_ladder_level':match[0] if match else None,
                      'strict_page_artifact_proof':strict,
                      'content_loss_warning':bool(item['text']) and excluded and not strict,
                      'note':'No footer is declared irrelevant by its label; unique content requires review'})
    return {'items':items,'multi_page_emitted_items':result.get('audit',{}).get('multi_page_emitted_items',[]),
            'default_blocks':result.get('audit',{}).get('default_blocks'),
            'all_native_pages':sorted({p for i in result.get('audit',{}).get('items',[]) for p in i['all_pages']}),
            'default_first_pages':sorted({p for s in result.get('segments',[]) for p in s['pages']})}

def main():
    goldpath=Path('eval/gold/v1')
    assert sha((goldpath/'MANIFEST.sha256').read_bytes())=='57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
    assert not gold.validate(goldpath) and not gold.manifest_problems(goldpath)
    spans,basis,confirmed=gold.evaluation_set(goldpath);assert len(spans)==len(confirmed)==96
    manifest=json.load(open(ROOT/'input/input-manifest.json'));rows=[];documents=[];audits={}
    for doc in manifest['documents']:
        did=doc['doc_id'];data={m:json.load(open(OUT/'full'/slug(did)/(m+'.json'))) for m in 'ABC'}
        reference=data['A'].get('pdf_reference_layers',{})
        diptext=json.load(open(ROOT/'input'/(slug(did)+'-dip-text.json'))).get('text') or ''
        audits[did]=audit_docling(data['C'],reference)
        record={'doc_id':did,'input_status':doc['status'],'pdf_sha256':doc.get('sha256'),'methods':{}}
        for m,result in data.items():
            pages=result.get('pages');text=result.get('text','')
            if isinstance(pages,int) and doc['status']=='ready':record['observed_pdf_pages']=data['A'].get('pages')
            blocks=result.get('extraction',{}).get('blocks',[])
            record['methods'][m]={'status':result['status'],'text_characters':len(text),
               'output_json_bytes':(OUT/'full'/slug(did)/(m+'.json')).stat().st_size,
               'output_utf8_bytes':len(text.encode()),'text_sha256':sha(text.encode()),
               'pages':pages,'pages_with_emitted_text':sorted({p for s in result.get('segments',[]) for p in s.get('pages',[])}),
               'headings':sum(b['kind']=='heading' for b in blocks) if m=='C' else 'not_provided',
               'tables':sum(b['kind']=='table' for b in blocks) if m=='C' else 'not_provided',
               'lists':sum(b['kind']=='list_item' for b in blocks) if m=='C' else 'not_provided',
               'warnings':result.get('warnings',[])+result.get('extraction',{}).get('warnings',[]),
               'resources':result.get('resources'), 'error':result.get('error'),
               'engine_version':result.get('engine_version'),'library_versions':result.get('library_versions')}
            dispatcher=OUT/'full'/slug(did)/(m+'-dispatcher.json')
            if dispatcher.is_file():record['methods'][m]['dispatcher_resources']=json.loads(dispatcher.read_text())
            if m=='C':
                record['methods'][m]['recognized_heading_reference_checks']=[
                    {'text':b['text'],'default_page':b.get('page'),
                     'poppler_reference':locate(b['text'],reference.get('layout',''),segments=data['A'].get('segments',[]))}
                    for b in blocks if b['kind']=='heading']
        for span in [s for s in spans if s['doc_id']==did]:
            quote=span['quote'];caption=gold.caption_of(span)
            baseline=gold.locate_in_pdf(quote,reference,caption) if reference else {'status':'not_measured','reason':'Poppler reference unavailable'}
            row={'span_id':span['span_id'],'doc_id':did,'question_ids':span['question_ids'],'fact_id':span['fact_id'],
                 'pdf_sha256':doc.get('sha256'),'quote':quote,'table':span.get('table'),
                 'dip_text':locate(quote,diptext,caption),'pdf_reference':baseline,'methods':{}}
            for m,result in data.items():
                if result['status'] not in ('ok','partial'):
                    row['methods'][m]={'measurement':'not_measured','found':False,'reason':result.get('error') or result.get('reason')};continue
                text=result['text'];strict=locate(quote,text,caption,result.get('segments',[]))
                loose=locate(quote,text,None,result.get('segments',[]))
                table=table_diagnostics(span,result)
                diagnostic={'measurement':'measured',**strict,'without_caption':loose,'fragmentation':fragments(quote,text),
                            'table_content':table,'context_anchors':{anchor:locate(anchor,text,segments=result.get('segments',[]))
                            for anchor in span.get('context_anchors',[])},'interpretation':
                    'wording_present' if strict['found'] else 'native_table_content_present_serialization_differs' if table and table['native_row_content_matches'] else
                    'caption_or_window_structure_difference' if loose['found'] else
                    'extractor_or_reading_order_difference' if baseline.get('status')=='verified' else
                    'DIP_vs_PDF_or_reference_unresolved'}
                if m=='C':
                    diagnostic['found_in_omitted_native_items']=[{'ref':i['ref'],'label':i['label'],'pages':i['all_pages']}
                        for i in result.get('audit',{}).get('items',[]) if not i['occurs_in_default_text'] and i['text'] and gold.find_all(quote,i['text'])]
                row['methods'][m]=diagnostic
            rows.append(row)
        documents.append(record)
    assert len(rows)==96 and len({r['span_id'] for r in rows})==96
    aggregated={m:{'expected_spans':96,'measured_spans':sum(r['methods'][m]['measurement']=='measured' for r in rows),
                  'wording_found':sum(r['methods'][m].get('found',False) for r in rows),
                  'exact_L0':sum(r['methods'][m].get('level')=='L0' for r in rows),
                  'normalized_only':sum(r['methods'][m].get('found',False) and r['methods'][m].get('level')!='L0' for r in rows),
                  'unique_page_reference':sum(r['methods'][m].get('page_status')=='unique_page_reference' for r in rows),
                  'ambiguous':sum(r['methods'][m].get('page_status')=='ambiguous' for r in rows),
                  'native_table_row_only':sum(r['methods'][m].get('interpretation')=='native_table_content_present_serialization_differs' for r in rows),
                  'interpretations':dict(Counter(r['methods'][m].get('interpretation','not_measured') for r in rows)),
                  'successful_documents':sum(d['methods'][m]['status'] in ('ok','partial') for d in documents)} for m in 'ABC'}
    summary={'gold_unique_spans':96,'span_question_pairs':sum(len(s['question_ids']) for s in spans),'gold_basis':basis,
             'gold_manifest_sha256':sha((goldpath/'MANIFEST.sha256').read_bytes()),'expected_documents':8,
             'available_originals':manifest['ready'],'methods':aggregated,
             'go_for_E7b_measurement':manifest['ready']==8 and any(a['successful_documents']==8 for a in aggregated.values()),
             'semantic_support':'not automatically assessed; quotation presence is not truth or full semantic equivalence',
             'run_url':os.environ['GITHUB_SERVER_URL']+'/'+os.environ['GITHUB_REPOSITORY']+'/actions/runs/'+os.environ['GITHUB_RUN_ID']}
    write(OUT/'compact/metrics.json',summary);write(OUT/'compact/documents.json',documents)
    write(OUT/'compact/gold-spans.json',rows);write(OUT/'compact/docling-audit.json',audits)
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':main()

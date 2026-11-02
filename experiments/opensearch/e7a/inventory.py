"""Actions-only inventory of actual original bytes, before extractor implementation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from open_intelligence.cli_common import context, current_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.acquisition import dip

AUTH = OperatorAuthority('e7a', 'open-source-research', frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE}), 'Issue #80 E7a')

def inspect(store, documents):
    ctx=context(store,None); originals=ctx.originals()
    pdfs=[r for r in originals.list(authority=AUTH,provider='dip') if r.record_kind=='drucksache-pdf']
    result=[]
    for d in documents:
        row={'doc_id':d['doc_id'],'dip_id':d['dip_id'],'pdf_url':d['pdf_url'],
             'text_original':d['text_original'],'pdf_candidates':[]}
        holder,r=ctx.find_original(d['text_original']['retrieval_id'],authority=AUTH)
        r,raw=holder.read(r.retrieval_id,authority=AUTH,current=current_restrictions(r))
        assert r.sha256==d['text_original']['sha256'] and r.scope=='public'
        row['text_bytes_verified']=True
        for pdf in [r for r in pdfs if r.record_id==d['dip_id']]:
            item={'retrieval_id':pdf.retrieval_id,'source_url':pdf.source_url,'final_url':pdf.final_url,
                  'scope':pdf.scope,'content_type':pdf.content_type,'stored_sha256':pdf.sha256,
                  'dip_md5':pdf.metadata.get('pdf_md5_reported_by_dip'),
                  'allowed_operations':sorted(o.value for o in pdf.restrictions.allowed_operations),
                  'purpose':pdf.restrictions.purpose,'source_terms':dip.TERMS}
            try:
                _,content=originals.read(pdf.retrieval_id,authority=AUTH,current=current_restrictions(pdf))
                originals.check(pdf,Operation.PROCESS,authority=AUTH,current=current_restrictions(pdf))
                item.update(bytes_available=True,size_bytes=len(content),sha256=hashlib.sha256(content).hexdigest(),
                            md5=hashlib.md5(content).hexdigest(),pdf_magic=content.startswith(b'%PDF-'))
                item['md5_matches_dip']=bool(item['dip_md5']) and item['md5']==item['dip_md5']
                info=subprocess.run(['pdfinfo','-'],input=content,capture_output=True,timeout=60)
                m=re.search(r'^Pages:\s+(\d+)',info.stdout.decode(errors='replace'),re.M)
                item['pages']=int(m.group(1)) if m else None
                item['pdfinfo_exit']=info.returncode
            except Exception as error:
                item.update(bytes_available=False,error=type(error).__name__+': '+str(error)[:200])
            row['pdf_candidates'].append(item)
        row['pdf_bytes_available']=any(p.get('bytes_available') for p in row['pdf_candidates'])
        row['needs_official_acquisition']=not row['pdf_bytes_available']
        result.append(row)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--out',required=True)
    args=p.parse_args()
    manifest=Path('eval/gold/v1/documents.json')
    result={'phase':'inventory before extractor implementation','store':args.store,
            'gold_manifest_sha256':hashlib.sha256(Path('eval/gold/v1/MANIFEST.sha256').read_bytes()).hexdigest(),
            'run_url':os.environ['GITHUB_SERVER_URL']+'/'+os.environ['GITHUB_REPOSITORY']+'/actions/runs/'+os.environ['GITHUB_RUN_ID'],
            'head_commit':os.environ['E7A_HEAD_SHA'],'scope':'public',
            'documents':inspect(args.store,json.loads(manifest.read_text())['documents'])}
    result['summary']={'documents':len(result['documents']),
                       'pdf_bytes_available':sum(d['pdf_bytes_available'] for d in result['documents']),
                       'missing_originals':sum(d['needs_official_acquisition'] for d in result['documents'])}
    Path(args.out).parent.mkdir(parents=True,exist_ok=True)
    Path(args.out).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()

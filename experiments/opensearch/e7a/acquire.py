"""Actions network phase; use existing DIP and immutable baseline originals."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
from common import write,sha,slug,check_pdf
from inventory import inspect
from open_intelligence.cli_common import context,current_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.acquisition.dip import DIPConnector,api_key,policy,TERMS
from open_intelligence.acquisition.http import Fetcher
from open_intelligence.acquisition.collect import collect
from open_intelligence.acquisition.sources import TRUSTED_RESTRICTIONS

AUTH=OperatorAuthority('e7a','open-source-research',frozenset({Operation.READ,Operation.PROCESS,Operation.PERSIST,Operation.REFERENCE}),'Issue #80 E7a acquisition')

def main():
    p=argparse.ArgumentParser();p.add_argument('--store',required=True);p.add_argument('--out',required=True)
    args=p.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    docs=json.load(open('eval/gold/v1/documents.json'))['documents']
    before=inspect(args.store,docs)
    ctx=context(args.store,None); store=ctx.originals()
    connector=None; rows=[]
    for d,inventory in zip(docs,before):
        row={'doc_id':d['doc_id'],'dip_id':d['dip_id'],'pdf_url':d['pdf_url'],'status':'missing',
             'text_original':d['text_original'],'source_terms':TERMS,'acquired_now':False}
        _,text=store.read(d['text_original']['retrieval_id'],authority=AUTH,current=TRUSTED_RESTRICTIONS['dip'])
        assert sha(text)==d['text_original']['sha256']
        (out/(slug(d['doc_id'])+'-dip-text.json')).write_bytes(text)
        try:
            candidates=inventory['pdf_candidates']
            if candidates and any(not x.get('bytes_available') or not x.get('md5_matches_dip') for x in candidates):
                raise ValueError('Existing PDF original inconsistent: do not replace')
            if not candidates:
                connector=connector or DIPConnector(Fetcher(policy(16*1024*1024)),api_key())
                items=[x for x in connector.by_number(d['doc_id']) if x.record_id==d['dip_id']]
                if len(items)!=1:raise ValueError('Missing/ambiguous DIP document identity')
                item=items[0]
                pdf_parts=[part for part in item.parts if part.record_kind=='drucksache-pdf']
                if len(pdf_parts)!=1 or pdf_parts[0].url!=d['pdf_url']:raise ValueError('DIP PDF URL differs from frozen Gold')
                if not pdf_parts[0].metadata.get('pdf_md5_reported_by_dip'):raise ValueError('DIP does not report PDF MD5')
                item=replace(item,parts=tuple(part for part in item.parts if part.record_kind in ('drucksache','drucksache-pdf')))
                outcomes=collect(store,connector,[item],authority=AUTH,restrictions=TRUSTED_RESTRICTIONS['dip'])
                row['acquisition']=[{'status':o.status,'parts':o.parts,'limitations':o.limitations} for o in outcomes]
                row['acquired_now']=True
            matches=[r for r in store.list(authority=AUTH,provider='dip') if r.record_kind=='drucksache-pdf' and r.record_id==d['dip_id']]
            if len({r.sha256 for r in matches})!=1:raise ValueError('Missing or conflicting stored PDF originals')
            retrieval=matches[-1]
            store.check(retrieval,Operation.PROCESS,authority=AUTH,current=TRUSTED_RESTRICTIONS['dip'])
            _,raw=store.read(retrieval.retrieval_id,authority=AUTH,current=TRUSTED_RESTRICTIONS['dip'])
            row.update(check_pdf(raw,retrieval.metadata.get('pdf_md5_reported_by_dip'),retrieval.sha256))
            name=slug(d['doc_id'])+'.pdf'; (out/name).write_bytes(raw)
            row.update(status='ready',file=name,retrieval_id=retrieval.retrieval_id,
                       dip_md5=retrieval.metadata['pdf_md5_reported_by_dip'],md5_matches_dip=True,
                       content_type=retrieval.content_type,scope=retrieval.scope,
                       source_url=retrieval.source_url,final_url=retrieval.final_url,
                       restrictions={'purpose':retrieval.restrictions.purpose,'operations':sorted(o.value for o in retrieval.restrictions.allowed_operations)})
        except Exception as error:
            row['error']=type(error).__name__+': '+str(error)[:300]
        rows.append(row)
    write(out/'input-manifest.json',{'documents':rows,'ready':sum(r['status']=='ready' for r in rows),
          'expected':8,'gold_manifest_sha256':sha(Path('eval/gold/v1/MANIFEST.sha256').read_bytes())})
    print(json.dumps({'ready':sum(r['status']=='ready' for r in rows),'expected':8,'failures':[{k:r[k] for k in ('doc_id','error') if k in r} for r in rows if r['status']!='ready']}))

if __name__=='__main__':main()

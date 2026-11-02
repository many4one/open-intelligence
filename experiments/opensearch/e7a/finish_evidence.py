"""Read saved exports in Actions; no PDF extraction, model load or new method."""
from collections import Counter
import json
from pathlib import Path
import sys
from common import write
sys.path.insert(0,'scripts')
import evaluate_gold as gold

OUT=Path('work/e7a/output');COMPACT=OUT/'compact'
def main():
    rows=json.load(open('experiments/opensearch/e7a/results/gold-spans.json'))
    docs=json.load(open('experiments/opensearch/e7a/results/documents.json'))
    forensic=[];locations=[]
    for row in rows:
        did=row['doc_id'].replace('/','-')
        native=json.load(open(OUT/'full'/did/'C.json'))
        c=row['methods']['C'];matches=c.get('matches',[])
        first=sorted({p for h in matches for p in h.get('pages') or []})
        candidates=sorted({p for h in matches for s in native.get('segments',[]) if s['start']<h['text_end'] and s['end']>h['text_start'] for p in s.get('native_pages',[])})
        locations.append({'span_id':row['span_id'],'doc_id':row['doc_id'],'C_wording_found':c.get('found',False),
                          'C_default_page_references':first,'C_native_item_page_candidates':candidates,
                          'independent_pdf_reference_pages':row['pdf_reference'].get('pages'),
                          'C_default_pages_match_pdf_reference':bool(first) and first==row['pdf_reference'].get('pages'),
                          'native_item_spans_multiple_pages':len(candidates)>1,
                          'limit':'Native item candidates are not a character-level PDF locator; first-provenance page is insufficient for multi-page matches.'})
        for method in 'ABC':
            if row['methods'][method].get('found'):continue
            data=json.load(open(OUT/'full'/did/(method+'.json')))
            forensic.append({'span_id':row['span_id'],'doc_id':row['doc_id'],'method':method,
                             'existing_gold_diagnose':gold.diagnose(row['quote'],data.get('text','')),
                             'interpretation':row['methods'][method].get('interpretation'),
                             'table_row_content_already_demonstrated':bool(row['methods'][method].get('table_content',{}).get('native_row_content_matches')) if row['methods'][method].get('table_content') else False,
                             'note':'Diagnostic snippet from the frozen export; no extra normalization variant, semantic judgment or rerun.'})
    long=json.load(open(OUT/'smoke/B-long.json'));short=json.load(open(OUT/'smoke/B.json'))
    plugin=(OUT/'setup/plugin-files.txt').read_text()
    versions={'B_plugin_metadata':short['plugin'],'B_pipeline_readback':short['pipeline'],
              'Tika_version_from_installed_jars':'3.2.2','plugin_descriptor_and_jar_sha256':plugin,
              'long_smoke':{'status':long['status'],'input_sha256':long['input_sha256'],'characters':long['text_characters'],
                            'end_sentinel_found':'E7A_COMPLETE_AFTER_100000' in long['text'],'indexed_chars':long['indexed_chars']},
              'A_version':docs[0]['methods']['A']['engine_version'],
              'C_versions':docs[0]['methods']['C']['library_versions']}
    assert versions['long_smoke']['characters']>100000 and versions['long_smoke']['end_sentinel_found']
    write(COMPACT/'missing-wording-diagnostics.json',forensic)
    write(COMPACT/'location-audit.json',locations)
    write(COMPACT/'versions-and-cutoff-proof.json',versions)
    print(json.dumps({'forensic_rows':len(forensic),'C_found_with_page_agreement':sum(x['C_default_pages_match_pdf_reference'] for x in locations),
                      'C_page_disagreements':[x['span_id'] for x in locations if x['C_wording_found'] and not x['C_default_pages_match_pdf_reference']],
                      'long_smoke':versions['long_smoke']}))

if __name__=='__main__':main()

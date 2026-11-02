"""One deterministic hierarchy and context-preserving passage representation.

Only source views enter this module. Character offsets always name extraction
exports, never PDF bytes. Sections are conservative text-layout hypotheses.
"""
import re
import unicodedata
from common import BUDGET, sha

BODY = 2400
CONTEXT = 599  # one joining newline keeps total at 3000
COARSE = 24
PAGE_WEIGHT = 0.2
NEAR_DUPLICATE = 0.9
HEADING = re.compile(r'^\s*(?:\d+(?:\.\d+)*[.)]?|[IVX]+\.)\s+\S.{2,110}$')
CAPTION = re.compile(r'^\s*(?:table|tabelle|tableau)\s+\d+\b', re.I)

def split_intervals(text, start, end, maximum=BODY, overlap=600):
    while start < end:
        stop = min(start + maximum, end)
        if stop < end:
            lower = start + maximum // 2
            for pattern in (r'\n\s*\n', r'\n', r'\s'):
                breaks = list(re.finditer(pattern, text[lower:stop]))
                if breaks:
                    stop = lower + breaks[-1].end()
                    break
        yield start, stop
        if stop == end:
            break
        start = max(start + 1, stop - overlap)

def raw_spans(mapping, start, end):
    groups = []
    for pos in mapping[start:end]:
        if groups and groups[-1][1] == pos:
            groups[-1][1] = pos + 1
        else:
            groups.append([pos,pos+1])
    return groups

def pages_for(spans, segments):
    return sorted({p for a,b in spans for s in segments if a < s['end'] and s['start'] < b for p in s['pages']})

def source_piece(views, doc_id, view, start, end):
    v = views[doc_id][view]
    text = v['text'][start:end]
    spans = raw_spans(v['to_raw'], start, end) if view == 'reading_bridge' else [[start,end]]
    raw = v.get('raw_text',v['text'])
    segments = v.get('raw_segments',v.get('segments'))
    assert ''.join(raw[a:b] for a,b in spans) == text
    return {'view':view,'start':start,'end':end,'text':text,'text_sha256':sha(text.encode()),
            'export_sha256':v['sha256'],'raw_export_sha256':sha(raw.encode()),
            'raw_export_spans':spans,'pages':pages_for(spans,segments)}

def passage(views, d, view, intervals, kind):
    pieces = [source_piece(views,d['doc_id'],view,a,b) for a,b in intervals if a < b]
    text = '\n'.join(p['text'] for p in pieces)
    assert text and len(text) <= BUDGET
    identity = {'doc':d['doc_id'],'view':view,'intervals':intervals,'kind':kind,'text_sha256':sha(text.encode())}
    return {'chunk_id':'e8a-'+sha(str(identity).encode())[:40], 'doc_id':d['doc_id'],
            'sha256':d['sha256'],'source_url':d['source_url'],'text':text,'heading_path':'',
            'pages':sorted({n for p in pieces for n in p['pages']}),'pieces':pieces,
            'kind':kind,'byte_start':None,'byte_end':None,'scope':'public','data_kind':'public-e8a',
            'locator_basis':'Unicode character offsets in SHA-256 named Poppler exports; PDF page numbers are 1-based'}

def blocks(text, a, b):
    cursor = a
    result = []
    for m in re.finditer(r'\n[ \t]*\n',text[a:b]):
        end = a + m.end()
        if text[cursor:end].strip():
            result.append((cursor,end))
        cursor = end
    if text[cursor:b].strip():
        result.append((cursor,b))
    return result

def heading_blocks(text, segments):
    result = []
    for s in segments:
        for a,b in blocks(text,s['start'],s['end']):
            lines = text[a:b].strip().splitlines()
            if len(lines) <= 3 and lines and (HEADING.match(lines[0]) or CAPTION.match(lines[0])):
                # Long sentences and question paragraphs are not reliable headings.
                if len(' '.join(lines)) <= 160 and not ' '.join(lines).endswith(('?',';')):
                    result.append((a,b))
    return result

def context_interval(text, start, page_start, headings):
    before = [(a,b) for a,b in headings if b <= start and a >= page_start]
    if before:
        a,b = before[-1]
        return a,min(b,a+CONTEXT)
    # Preserve table introductions/column headers and paragraph relationships.
    preceding = [(a,b) for a,b in blocks(text,page_start,start) if b <= start]
    if preceding:
        a,b = preceding[-1]
        return a,min(b,a+CONTEXT)
    return None

def build(views, documents):
    coarse, fine = [], []
    for d in documents:
        layout = views[d['doc_id']]['layout']; text = layout['text']; segments = layout['segments']
        headings = heading_blocks(text,segments)
        for s in segments:
            # Coarse pages may be long; they are never returned as evidence.
            coarse.append({'chunk_id':'page-'+d['doc_id'].replace('/','-')+'-'+str(s['pages'][0]),
                'doc_id':d['doc_id'],'text':text[s['start']:s['end']], 'heading_path':'','pages':s['pages']})
        for i,(a,b) in enumerate(headings):
            end = headings[i+1][0] if i+1 < len(headings) else len(text)
            ps = pages_for([[a,end]],segments)
            if len(ps) <= 2:
                coarse.append({'chunk_id':'section-'+d['doc_id'].replace('/','-')+'-'+str(a),
                    'doc_id':d['doc_id'],'text':text[a:end],'heading_path':'','pages':ps})
        for view in ('layout','reading_bridge'):
            v = views[d['doc_id']][view]; t = v['text']
            # Derive page bounds in the cleaned reading view through its saved raw map.
            if view == 'layout':
                segs = segments
            else:
                segs = []
                for raw in v['raw_segments']:
                    positions = [i for i,n in enumerate(v['to_raw']) if raw['start'] <= n < raw['end']]
                    if positions:
                        segs.append({'start':positions[0],'end':positions[-1]+1,'pages':raw['pages']})
            hs = heading_blocks(t,segs)
            for s in segs:
                for a,b in split_intervals(t,s['start'],s['end']):
                    context = context_interval(t,a,s['start'],hs)
                    intervals = ([context] if context and context[1] <= a else []) + [(a,b)]
                    fine.append(passage(views,d,view,intervals,'page-window-with-context'))
            # Every adjacent page boundary, both registered reading orders.
            for left,right in zip(segs,segs[1:]):
                a = max(left['start'],left['end']-BODY//2)
                b = min(right['end'],right['start']+BODY//2)
                # Formfeed length is included; keep the same 3000-character budget.
                b = min(b,a+BODY)
                context = context_interval(t,a,left['start'],hs)
                intervals = ([context] if context and context[1] <= a else []) + [(a,b)]
                fine.append(passage(views,d,view,intervals,'adjacent-page-bridge-with-context'))
    assert len({p['chunk_id'] for p in coarse}) == len(coarse)
    # Some windows are identical under the two reading orders: output dedup handles them.
    return coarse, fine

def eligible(p, selected):
    return any(p['doc_id']==s['doc_id'] and set(p['pages']) & set(s['pages']) for s in selected)

def shingles(text):
    words = re.findall(r'\w+',unicodedata.normalize('NFKC',text).casefold())
    return {tuple(words[i:i+5]) for i in range(max(1,len(words)-4))}

def deduplicate(ranked, maximum=None):
    kept, suppressed = [], []
    for p in ranked:
        signature = shingles(p['text'])
        duplicate = None
        for old in kept:
            if old['doc_id'] != p['doc_id']:
                continue
            other = shingles(old['text'])
            similarity = len(signature & other)/max(1,min(len(signature),len(other)))
            if similarity >= NEAR_DUPLICATE:
                duplicate = old['chunk_id']
                break
        if duplicate:
            suppressed.append({'chunk_id':p['chunk_id'],'retained':duplicate,'reason':'5-word-shingle containment >= 0.90'})
        else:
            kept.append(p)
            if maximum and len(kept) == maximum:
                break
    return kept, suppressed

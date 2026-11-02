import hashlib
import json
from pathlib import Path

def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n')
def slug(doc_id):return doc_id.replace('/','-')
def check_pdf(raw,reported_md5,expected_sha=None):
    if not raw.startswith(b'%PDF-'):raise ValueError('PDF magic missing')
    if not 1<=len(raw)<=16*1024*1024:raise ValueError('PDF input size outside fixed bound')
    actual=hashlib.md5(raw).hexdigest()
    if not reported_md5 or actual!=reported_md5:raise ValueError('DIP MD5 missing or mismatched')
    digest=sha(raw)
    if expected_sha and expected_sha!=digest:raise ValueError('Original SHA-256 mismatch')
    return {'sha256':digest,'md5':actual,'bytes':len(raw)}
def check_attachment(source,expected_end=None):
    text=source.get('attachment',{}).get('content')
    if not isinstance(text,str) or not text or len(text)>16_000_000:raise ValueError('Missing or oversized attachment text')
    if expected_end and (len(text)<=100000 or expected_end not in text):
        raise ValueError('Attachment silently truncated at/below 100000 or missing final sentinel')
    if 'data' in source:raise ValueError('Attachment binary not removed')
    return text

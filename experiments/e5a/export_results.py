"""Export only durable E5a journal/results; never the restored index or secrets."""
import argparse
import base64
import gzip
import hashlib
from pathlib import Path

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    for path in sorted(args.directory.rglob('*')):
        if not path.is_file() or path.suffix not in ('.json', '.md'):
            continue
        name = str(path.relative_to(args.directory))
        raw = path.read_bytes()
        encoded = base64.b64encode(gzip.compress(raw, mtime=0)).decode()
        chunks = [encoded[i:i+4096] for i in range(0, len(encoded), 4096)]
        print(f'E5A_PAID_FILE:{name}:{hashlib.sha256(raw).hexdigest()}:{len(chunks)}')
        for i, chunk in enumerate(chunks):
            print(f'E5A_PAID_CHUNK:{name}:{i}:{chunk}')

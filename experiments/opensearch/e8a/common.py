"""Experiment-local I/O. No evaluation imports."""
import hashlib
import json
from pathlib import Path

ROOT = Path('work/e8a')
INPUT = ROOT / 'input'
OUT = ROOT / 'output'
BASE = '7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0'
E7B = '0afb5e46cfd5020c3babb839a3a5958fde65483e'
E7A = '5a3ebc39d9b105bc6282dc5077ac3233b78b0215'
REF73 = 'fb9e9515631d644e94927ed23387451562f6d75c'
GOLD_SHA = '57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446'
BUDGET = 3000
ASSETS = {
    'e7a/pdf-originals.tar.gz': '53e9ae2a25be097553194b7ca74f0248d3fee3d94129577a168dae13cd4c5c24',
    'e7a/full-outputs.tar.gz': '09719490bc31a0994b3197163da2d3ffb2013e6ebbb89e4c041917aec0f2dac0',
    'e7a/release-manifest.json': '1b487b8cfd5db6642511617f380b7b5dd15929fe667bd4b0133907fbb32f1ddd',
    'e7b/poppler-representation.tar.gz': 'cabeeba26788c309acc31c5b68673f96e80ceeb58907bc1c8546a86a09d00bbb',
    'e7b/release-manifest.json': '8c8a018bf6ca4d2ab14ee1b86f1d6db60ae66503e13c9c5906c7cf12439f68b6',
}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def load(path):
    return json.loads(Path(path).read_text())

def write(path, value):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n')

def jsonl(path, rows):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(''.join(json.dumps(r, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n' for r in rows))

def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]

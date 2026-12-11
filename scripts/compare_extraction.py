"""Export what the document extraction yields for files, and compare two such exports.

Used to check a new Docling version against the old one on the same files: every block with
kind, order, page, heading level and table cells, every chunk with its text, and for PDFs a
check of each block against the page text that ``pdftotext`` reads independently.

    python scripts/compare_extraction.py export OUT.json FILE...
    python scripts/compare_extraction.py compare OLD.json NEW.json

The export runs offline with the models from OI_DOCLING_ARTIFACTS. Docling runs only in a store (its
staging, K1, K3a F6): the export makes a throwaway store next to OUT.json and removes it at the end; nothing
else is written besides OUT.json. The comparison prints Markdown; it judges nothing, it lists differences.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path


def squeeze(text: str) -> str:
    """Text without whitespace, hyphens, dashes and quotation marks, ligatures resolved: what must be equal
    between two readings of the same words. Docling joins lines, closes up hyphenated words and replaces
    typographic characters by plain ones; pdftotext keeps lines, hyphens and characters."""
    for a, b in (("\ufb01", "fi"), ("\ufb02", "fl")):
        text = text.replace(a, b)
    return re.sub(r"[\s\u00ad\-\u2010-\u2015\u2212\"'\u2018-\u201f]", "", text)


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


def page_texts(path: Path) -> list[str] | None:
    """Text of each page as pdftotext reads it (independent of Docling); None without pdftotext or for a non-PDF."""
    if path.suffix.lower() != ".pdf" or not shutil.which("pdftotext"):
        return None
    done = subprocess.run(["pdftotext", "-raw", str(path), "-"], capture_output=True, timeout=120, check=False)
    return done.stdout.decode("utf-8", "replace").split("\f")[:-1] if done.returncode == 0 else None


def export(out: Path, files: list[Path]) -> int:
    from importlib.metadata import version

    from open_intelligence.data.scope import WorkspaceRegistry
    from open_intelligence.documents.extract import ExtractionConfig, extract

    with tempfile.TemporaryDirectory(prefix=".oi-compare-", dir=out.resolve().parent) as work:
        store = Path(work) / "store"
        WorkspaceRegistry(store).create("vergleich", actor="compare", purpose="open-source-research",
                                        protection="standard")
        config = ExtractionConfig(store=str(store))
        result = {"docling": version("docling"), "files": {}}
        for path in files:
            result["files"][path.name] = one(path, extract(path.read_bytes(), None, path.name, config=config))
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


def one(path: Path, extraction) -> dict:
    from open_intelligence.documents.chunking import ChunkConfig, chunk

    chunks = chunk(extraction.blocks, source_sha256="0" * 64, config=ChunkConfig(), processing_digest="compare")
    print(f"{path.name}: {extraction.status}, {len(extraction.blocks)} blocks, {len(chunks)} chunks", file=sys.stderr)
    return {
        "status": extraction.status, "pages": extraction.pages, "warnings": extraction.warnings,
        "blocks": [{"kind": b.kind, "level": b.level, "page": b.page, "text": b.text,
                    "rows": [list(r) for r in b.rows] if b.rows else None} for b in extraction.blocks],
        "chunks": [{"text": c.text, "headings": list(c.headings), "pages": list(c.pages), "kinds": list(c.kinds),
                    "text_start": c.text_start, "text_end": c.text_end} for c in chunks],
        "page_texts": page_texts(path)}


def block_words(block: dict) -> list[str]:
    return words(" ".join(pieces(block)))


def pieces(block: dict) -> list[str]:
    return [c for r in block["rows"] for c in r if c] if block["rows"] else [block["text"]]


def findings(data: dict) -> dict:
    """What one extraction shows on its own, measured against the page text of pdftotext: text that is not on
    the page the block names, blocks that continue on the next page, repeated blocks, and the page text that
    no block of that page carries (running heads, and whatever else was left out)."""
    blocks, pages = data["blocks"], data["page_texts"]
    wrong_page, continued, left_out = [], [], []
    if pages:
        squeezed = [squeeze(p) for p in pages]
        for i, b in enumerate(blocks):
            page = squeezed[b["page"] - 1] if b["page"] and b["page"] <= len(pages) else ""
            following = squeezed[b["page"]] if b["page"] and b["page"] < len(pages) else ""
            for piece in pieces(b):
                text = squeeze(piece)
                if text in page:
                    continue
                # a paragraph that continues over the page: its start is on the page, the rest on the next one
                cut = next((n for n in range(len(text) - 1, 20, -1) if text[:n] in page and text[n:] in following), 0)
                if cut:
                    continued.append({"block": i, "page": b["page"], "text": piece[:90]})
                else:
                    found = [n + 1 for n, p in enumerate(squeezed) if text in p]
                    wrong_page.append({"block": i, "page": b["page"], "found_on": found, "text": piece[:90]})
        for number, rest in enumerate(squeezed, 1):
            on_page = sorted({squeeze(c) for b in blocks if b["page"] == number for c in pieces(b)}, key=len, reverse=True)
            for text in on_page:
                if text:
                    rest = rest.replace(text, "\0")
            left_out += [(number, part) for part in rest.split("\0") if len(part) > 2]
    long_texts = Counter(b["text"] for b in blocks if len(b["text"]) >= 40)
    return {"wrong_page": wrong_page, "continued": continued, "left_out": left_out,
            "repeated": {t[:90]: n for t, n in long_texts.items() if n > 1},
            "soft_hyphens": sum(c.count("\u00ad") for b in blocks for c in pieces(b))}


def compare(old_path: Path, new_path: Path) -> int:
    old, new = (json.loads(p.read_text(encoding="utf-8")) for p in (old_path, new_path))
    print(f"# Extraction: Docling {old['docling']} against {new['docling']}\n")
    for name in old["files"]:
        a, b = old["files"][name], new["files"].get(name)
        if b is None:
            print(f"## {name}\n\nmissing in the new export\n")
            continue
        print(f"## {name}\n")
        print(f"- status {a['status']} / {b['status']}, pages {a['pages']} / {b['pages']}, "
              f"blocks {len(a['blocks'])} / {len(b['blocks'])}, chunks {len(a['chunks'])} / {len(b['chunks'])}")
        wa, wb = (Counter(w for x in d["blocks"] for w in block_words(x)) for d in (a, b))
        print(f"- words {sum(wa.values())} / {sum(wb.values())}; only old: {dict(wa - wb) or 'none'}; "
              f"only new: {dict(wb - wa) or 'none'}")
        ta, tb = ("".join(squeeze(x["text"]) for x in d["blocks"]) for d in (a, b))
        print(f"- all block text in order, without whitespace: {'equal' if ta == tb else 'different'}")
        ca, cb = ("".join(squeeze(c["text"]) for c in d["chunks"]) for d in (a, b))
        same_chunks = [c["text"] for c in a["chunks"]] == [c["text"] for c in b["chunks"]]
        print(f"- chunk texts: {'identical' if same_chunks else 'equal without whitespace' if ca == cb else 'different'}")
        for label, d in (("old", a), ("new", b)):
            f = findings(d)
            print(f"- {label}: text not on the page its block names {len(f['wrong_page'])}, blocks continued on the "
                  f"next page {len(f['continued'])}, repeated blocks {len(f['repeated'])}, soft hyphens left in the "
                  f"text {f['soft_hyphens']}, page text in no block of its page: {sum(len(t) for _, t in f['left_out'])} "
                  f"characters in {len(f['left_out'])} places")
            for w in f["wrong_page"]:
                print(f"  - not on its page: block {w['block']} page {w['page']} "
                      f"(found on {w['found_on'] or 'no page'}): {w['text']!r}")
            for w in f["continued"]:
                print(f"  - continued: block {w['block']} page {w['page']}: {w['text']!r}")
            for text, n in f["repeated"].items():
                print(f"  - {n} times: {text!r}")
            for number, text in f["left_out"]:
                print(f"  - left out, page {number}: {text[:110]!r}")
        ha, hb = ([(x["level"], x["page"], x["text"]) for x in d["blocks"] if x["kind"] == "heading"] for d in (a, b))
        print(f"- headings {len(ha)} / {len(hb)}" + ("" if ha == hb else "; differences:"))
        for h in ha:
            if h not in hb:
                print(f"  - only old: level {h[0]}, page {h[1]}: {h[2][:100]!r}")
        for h in hb:
            if h not in ha:
                print(f"  - only new: level {h[0]}, page {h[1]}: {h[2][:100]!r}")
        key = lambda x: (x["kind"], x["level"], x["page"], x["text"], json.dumps(x["rows"]))
        ka, kb = Counter(map(key, a["blocks"])), Counter(map(key, b["blocks"]))
        only_a, only_b = list((ka - kb).elements()), list((kb - ka).elements())
        print(f"- blocks only old {len(only_a)}, only new {len(only_b)}")
        for label, items in (("old", only_a), ("new", only_b)):
            for kind, level, page, text, _ in items:
                print(f"  - {label}: {kind}{f' {level}' if level else ''}, page {page}: {text[:110]!r}")
        for i, (x, y) in enumerate(zip(a["chunks"], b["chunks"], strict=False)):
            if x["text"] != y["text"] or x["pages"] != y["pages"] or x["headings"] != y["headings"]:
                what = [k for k in ("text", "pages", "headings", "kinds") if x[k] != y[k]]
                print(f"  - chunk {i} differs in {', '.join(what)}; pages {x['pages']} / {y['pages']}")
        print()
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 3 and argv[0] == "export":
        return export(Path(argv[1]), [Path(a) for a in argv[2:]])
    if len(argv) == 3 and argv[0] == "compare":
        return compare(Path(argv[1]), Path(argv[2]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

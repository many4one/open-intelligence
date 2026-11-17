"""Compare two stored originals for shared wording (documents.reuse); no model, nothing is stored.

    uv run python scripts/text_reuse.py SOURCE TARGET --actor NAME [--store STORE] [--source-range START:END] [--json]

The store defaults to $OI_STORE, as for the other commands.

SOURCE and TARGET are retrieval ids (prefixes) of stored originals. Text is taken from:
- a JSON original with a top-level ``text`` field (e.g. DIP ``drucksache-text``): that field,
  positions are characters of the field (JSON pointer ``/text``);
- a PDF: ``pdftotext`` in reading order (Poppler; ``-layout`` interleaves two-column pages),
  positions are characters of that extracted text, pages counted by its form feeds;
- anything else: the original decoded as UTF-8.
``--source-range`` limits the source to a character range of its text (e.g. one quotation in a
report). Every match is printed with retrieval id, SHA-256, representation and character and
UTF-8 byte ranges on both sides, plus the differences inside the match.

A match shows shared wording. It does not show who wrote it first, why, or that it had any effect.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from open_intelligence import cli_common
from open_intelligence.core.foundation import Operation
from open_intelligence.documents import reuse


def load(ctx, authority, prefix: str) -> dict:
    holder, retrieval = ctx.find_original(prefix, authority=authority)
    retrieval, content = holder.read(retrieval.retrieval_id, authority=authority,
                                     current=cli_common.current_restrictions(retrieval))
    kind = (retrieval.content_type or "").lower()
    if "json" in kind:
        data = json.loads(content)
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            raise SystemExit(f"{prefix}: JSON original without a text field")
        text, representation = data["text"], "JSON field /text"
    elif "pdf" in kind or content[:5] == b"%PDF-":
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "original.pdf"
            path.write_bytes(content)
            done = subprocess.run(["pdftotext", "-enc", "UTF-8", str(path), "-"],
                                  capture_output=True, timeout=300, check=False)
        if done.returncode != 0:
            raise SystemExit(f"{prefix}: pdftotext failed")
        text, representation = done.stdout.decode("utf-8"), "pdftotext (reading order)"
        if len(text.strip()) < 100:
            raise SystemExit(f"{prefix}: the PDF has no usable text layer (scanned?); OCR is needed")
    else:
        text, representation = content.decode("utf-8"), "UTF-8 text of the original"
    return {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "provider": retrieval.provider,
            "record_kind": retrieval.record_kind, "record_id": retrieval.record_id, "source_url": retrieval.source_url,
            "representation": representation, "text": text}


def location(doc: dict, start: int, end: int) -> dict:
    text = doc["text"]
    found = {"retrieval_id": doc["retrieval_id"], "sha256": doc["sha256"], "representation": doc["representation"],
             "chars": [start, end], "utf8_bytes": [reuse.byte_offset(text, start), reuse.byte_offset(text, end)]}
    if "\f" in text:
        found["pdf_pages"] = sorted({text[:start].count("\f") + 1, text[:end].count("\f") + 1})
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source")
    parser.add_argument("target")
    parser.add_argument("--store", default=os.environ.get("OI_STORE"),
                        help="store directory (default: $OI_STORE)")
    parser.add_argument("--workspace")
    parser.add_argument("--actor", required=True)
    parser.add_argument("--source-range", help="START:END character range of the source text")
    parser.add_argument("--min-tokens", type=int, default=reuse.MIN_TOKENS)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not args.store:
        parser.error("set --store or OI_STORE")
    authority = cli_common.operator_authority(args.actor, {Operation.READ, Operation.PROCESS})
    ctx = cli_common.context(args.store, args.workspace)
    source, target = load(ctx, authority, args.source), load(ctx, authority, args.target)
    offset, source_text = 0, source["text"]
    if args.source_range:
        start, end = (int(x) for x in args.source_range.split(":"))
        offset, source_text = start, source_text[start:end]
    matches = reuse.find(source_text, target["text"], min_tokens=args.min_tokens)
    rows = [{**m.as_dict(), "source": location(source, offset + m.source_start, offset + m.source_end),
             "target": location(target, m.target_start, m.target_end)} for m in matches]
    result = {"method": reuse.VERSION, "parameters": {"seed": reuse.SEED, "min_tokens": args.min_tokens,
                                                      "max_gap": reuse.MAX_GAP},
              "source": {k: v for k, v in source.items() if k != "text"} | {"range": args.source_range},
              "target": {k: v for k, v in target.items() if k != "text"}, "matches": rows,
              "note": "shared wording only; says nothing about authorship, intent or effect"}
    if args.json:
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    print(f"{len(rows)} match(es); source {source['record_kind']} {source['record_id']} "
          f"({source['retrieval_id'][:12]}), target {target['record_kind']} {target['record_id']} "
          f"({target['retrieval_id'][:12]}); {reuse.VERSION}")
    for row, m in zip(rows, matches):
        s, t = row["source"]["chars"], row["target"]["chars"]
        pages = "".join(f", {side} PDF page(s) {row[side]['pdf_pages']}" for side in ("source", "target")
                        if "pdf_pages" in row[side])
        print(f"\n— {m.equal_tokens}/{max(m.source_tokens, m.target_tokens)} identical tokens "
              f"(share {m.share_equal}); source chars {s[0]}–{s[1]}, target chars {t[0]}–{t[1]}{pages}")
        print("  SOURCE: " + " ".join(source['text'][s[0]:s[1]].split()))
        print("  TARGET: " + " ".join(target['text'][t[0]:t[1]].split()))
        for op, a, b in m.differences:
            print(f"  diff {op}: «{' '.join(a.split())}» → «{' '.join(b.split())}»")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Check every quotation of the statement catalogue (and its alternative evidence) against the
official PDFs, with the same quotation check the research runner uses (research.verify).

    uv run python eval/gold/v2-draft/verify_catalogue.py --pdf-dir DIR --manifest MANIFEST [--negative]

``--negative`` adds a control: three falsified variants of every quotation (a digit changed, a
word dropped, a negation inserted or removed) must not verify. Exit 1 if a quotation does not
verify or a falsified one does. The catalogue is evaluation data; this script never sends
anything to a model.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from open_intelligence.research import verify
from open_intelligence.research.pages import load_documents, read_manifest

HERE = Path(__file__).resolve().parent


def variants(text: str) -> list[tuple[str, str]]:
    out = []
    digit = re.search(r"\d", text)
    if digit:
        out.append(("digit", text[:digit.start()] + str((int(digit.group()) + 3) % 10) + text[digit.end():]))
    words = text.split()
    if len(words) > 4:
        out.append(("drop_word", " ".join(words[:len(words) // 2] + words[len(words) // 2 + 1:])))
    out.append(("negation", text.replace(" nicht ", " ", 1) if " nicht " in text else text.replace(" ", " nicht ", 1)))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pdf-dir", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--catalogue", default=str(HERE / "aussagenkatalog.jsonl"))
    parser.add_argument("--negative", action="store_true")
    args = parser.parse_args(argv)
    documents = {d.doc_id: d for d in load_documents(Path(args.pdf_dir), read_manifest(Path(args.manifest)))}
    counts, failures, negatives, false_positives = Counter(), [], Counter(), []
    statements = [json.loads(l) for l in Path(args.catalogue).read_text(encoding="utf-8").splitlines() if l.strip()]
    for s in statements:
        groups = [(s["doc_id"], s.get("pdf_sha256"), s["quotes"])] + [
            (a["doc_id"], a.get("pdf_sha256"), a["quotes"]) for a in s.get("alternative_evidence", [])]
        for doc_id, digest, quotes in groups:
            document = documents[doc_id]
            if digest and digest != document.sha256:
                failures.append((s["id"], doc_id, "pdf digest differs"))
            for q in quotes:
                location = verify.locate(q["text"], document, verify.page_number(q["page"]))
                counts[location.status] += 1
                if not location.verified:
                    failures.append((s["id"], doc_id, q["page"], location.status, q["text"][:80]))
                if args.negative:
                    for kind, text in variants(q["text"]):
                        falsified = verify.locate(text, document, verify.page_number(q["page"]))
                        negatives[(kind, falsified.verified)] += 1
                        if falsified.verified:
                            false_positives.append((s["id"], kind, text[:80]))
    print(f"{len(statements)} statements; quotations: {dict(counts)}")
    for f in failures:
        print("NOT VERIFIED", f)
    if args.negative:
        print(f"falsified variants: {dict((f'{k}:{v}', n) for (k, v), n in negatives.items())}")
        for f in false_positives:
            print("FALSE POSITIVE", f)
    return 1 if failures or false_positives else 0


if __name__ == "__main__":
    sys.exit(main())

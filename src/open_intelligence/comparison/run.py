"""Comparison orders and their execution against the original store."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.documents import reuse

ORDER_FORMAT = "open-intelligence/comparison-order/v1"
RESULT_FORMAT = "open-intelligence/comparison/v1"
NOTE = ("Gemeinsamer Wortlaut zeigt, dass Text übereinstimmt. Er zeigt nicht, wer ihn zuerst geschrieben hat, "
        "warum er übernommen wurde oder welche Wirkung er hatte.")
_SHA = re.compile(r"[0-9a-f]{12,64}")

# Words that make up references between legal provisions (German): a passage made only of
# these, numbers and short tokens ("§ 43 Abs. 1 Satz 1 Nr. 1") is marked, not dropped. A
# general heuristic for statute language, not a rule about particular documents.
REFERENCE_WORDS = frozenset(["im", "in", "sinne", "des", "der", "die", "das", "dem", "den", "abs", "absatz", "absatzes", "nr", "nummer", "nummern", "satz", "satzes", "sätze", "buchstabe", "buchstaben", "und", "oder", "sowie", "bis", "vom", "von", "auf", "nach", "gemäß", "gilt", "gelten", "entsprechend", "fällen", "fall", "falle", "art", "artikel", "gesetzes", "gesetz", "einkommensteuergesetzes", "estg", "kstg", "ao", "abgabenordnung", "hgb", "kwg", "ustg", "zu", "zur"])
MIN_CONTENT_TOKENS = 5


class OrderError(ValueError):
    pass


def load_order(path: Path) -> dict:
    raw = Path(path).read_bytes()
    try:
        order = json.loads(raw)
    except ValueError as error:
        raise OrderError(f"{path}: not JSON ({error})") from None
    if not isinstance(order, dict) or order.get("format") != ORDER_FORMAT:
        raise OrderError(f"{path}: format must be {ORDER_FORMAT}")
    for role in ("sources", "targets"):
        items = order.get(role)
        if not isinstance(items, list) or not items:
            raise OrderError(f"{path}: '{role}' must be a non-empty list")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not item["label"].strip():
                raise OrderError(f"{path}: every entry in '{role}' needs a label")
            if not isinstance(item.get("sha256"), str) or not _SHA.fullmatch(item["sha256"]):
                raise OrderError(f"{path}: {item.get('label')}: sha256 must be 12 to 64 lowercase hex characters")
    if not isinstance(order.get("title"), str) or not order["title"].strip():
        raise OrderError(f"{path}: title is required")
    order["_sha256"] = sha256(raw).hexdigest()
    return order


def text_of(retrieval, content: bytes) -> tuple[str, str]:
    """(text, representation) of a stored original. DIP full text: the JSON field ``text``;
    PDF: ``pdftotext`` in reading order (``-layout`` interleaves two-column pages), pages
    separated by form feeds; anything else: UTF-8."""
    kind = (retrieval.content_type or "").lower()
    if "json" in kind:
        data = json.loads(content)
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            raise OrderError(f"{retrieval.retrieval_id[:12]}: JSON original without a text field")
        return data["text"], "JSON field /text"
    if "pdf" in kind or content[:5] == b"%PDF-":
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "original.pdf"
            pdf.write_bytes(content)
            try:
                done = subprocess.run(["pdftotext", "-enc", "UTF-8", str(pdf), "-"], capture_output=True,
                                      timeout=300, check=False)
            except FileNotFoundError:
                raise OrderError("pdftotext (Poppler) is not installed") from None
        text = done.stdout.decode("utf-8", errors="replace") if done.returncode == 0 else ""
        if len(text.strip()) < 100:
            raise OrderError(f"{retrieval.retrieval_id[:12]}: the PDF has no usable text layer (scanned?); "
                             "store an OCR text of it and name that instead")
        return text, "pdftotext (reading order)"
    return content.decode("utf-8"), "UTF-8 text of the original"


def find_by_sha(ctx, authority, digest: str):
    """(store, retrieval) of the newest stored retrieval whose SHA-256 starts with ``digest``
    in a partition this context may read; several different originals are an error."""
    hits = [(store, r) for store in ctx.readable() if store.index.exists()
            for r in store.list(authority=authority) if r.sha256.startswith(digest)]
    if not hits:
        raise OrderError(f"no stored original with SHA-256 {digest}… in {ctx.label}")
    if len({r.sha256 for _, r in hits}) > 1:
        raise OrderError(f"SHA-256 prefix {digest} matches several originals; give more characters")
    return max(hits, key=lambda hit: hit[1].retrieved_at)


def _location(doc: dict, start: int, end: int) -> dict:
    text = doc["text"]
    found = {"chars": [start, end], "utf8_bytes": [reuse.byte_offset(text, start), reuse.byte_offset(text, end)]}
    if "\f" in text:
        found["pages"] = sorted({text[:start].count("\f") + 1, text[:end].count("\f") + 1})
    return found


def reference_only(text: str) -> bool:
    content = [t.norm for t in reuse.tokens(text)
               if t.norm not in REFERENCE_WORDS and not t.norm.isdigit() and len(t.norm) > 2]
    return len(content) < MIN_CONTENT_TOKENS


def compare(documents: list[dict], *, min_tokens: int = reuse.MIN_TOKENS) -> list[dict]:
    """Every source against every target. ``documents`` carry ``key``, ``role`` and ``text``."""
    sources = [d for d in documents if d["role"] == "source"]
    targets = [d for d in documents if d["role"] == "target"]
    pairs = []
    for source in sources:
        for target in targets:
            rows = []
            for m in reuse.find(source["text"], target["text"], min_tokens=min_tokens):
                rows.append({**m.as_dict(), "source": _location(source, m.source_start, m.source_end),
                             "target": _location(target, m.target_start, m.target_end),
                             "reference_only": reference_only(source["text"][m.source_start:m.source_end])})
            substantive = [r for r in rows if not r["reference_only"]]
            pairs.append({"source": source["key"], "target": target["key"], "matches": rows,
                          "summary": {"passages": len(substantive), "reference_only": len(rows) - len(substantive),
                                      "equal_tokens": sum(r["equal_tokens"] for r in substantive),
                                      "longest": max((r["equal_tokens"] for r in substantive), default=0)}})
    return pairs


def run(order: dict, *, store: str, actor: str, workspace: str | None = None) -> tuple[dict, list[dict]]:
    """Resolve the order's documents and compare them. Returns (result record, documents with text)."""
    from open_intelligence.core.foundation import Operation
    authority = cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS})
    ctx = cli_common.context(store, workspace if workspace is not None else order.get("workspace"))
    documents = []
    for role, prefix in (("source", "S"), ("target", "T")):
        for number, item in enumerate(order[role + "s"], 1):
            holder, retrieval = find_by_sha(ctx, authority, item["sha256"])
            retrieval, content = holder.read(retrieval.retrieval_id, authority=authority,
                                             current=cli_common.current_restrictions(retrieval))
            text, representation = text_of(retrieval, content)
            documents.append({"key": f"{prefix}{number}", "role": role, "label": item["label"].strip(),
                              "note": (item.get("note") or "").strip(), "link": item.get("link") or retrieval.source_url,
                              "sha256": retrieval.sha256, "retrieval_id": retrieval.retrieval_id,
                              "provider": retrieval.provider, "record_kind": retrieval.record_kind,
                              "record_id": retrieval.record_id, "scope": retrieval.scope,
                              "representation": representation, "chars": len(text),
                              "pages": text.count("\f") + 1 if "\f" in text else None, "text": text})
    min_tokens = int((order.get("settings") or {}).get("min_tokens", reuse.MIN_TOKENS))
    record = {"format": RESULT_FORMAT, "title": order["title"].strip(), "description": (order.get("description") or "").strip(),
              "order_sha256": order["_sha256"], "case": order.get("case"), "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
              "context": ctx.label, "actor": actor, "method": reuse.VERSION,
              "parameters": {"seed": reuse.SEED, "min_tokens": min_tokens, "max_gap": reuse.MAX_GAP,
                             "reference_only_below_content_tokens": MIN_CONTENT_TOKENS},
              "documents": [{k: v for k, v in d.items() if k != "text"} for d in documents],
              "pairs": compare(documents, min_tokens=min_tokens), "note": NOTE}
    return record, documents

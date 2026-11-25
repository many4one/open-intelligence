"""The text of a stored original, and where a quote stands in such a text.

One module for every caller that reads an original as text: cases, comparison orders, the knowledge layer
(text versions, quote evidence, source marks) and later the Redaktion's own import (C1.1). It holds three
things and nothing else:

- ``find_by_sha``: the stored retrieval of an original in a partition the scope context may read;
- ``text_of``: its text as cases compare it (a JSON field, the UTF-8 text, or ``pdftotext`` for a PDF);
- ``quote_pattern``: a quote as it may appear in such a text (white space and line-end hyphens tolerated).

``quote_pattern`` finds characters in an extracted **text**. It is not the byte-level check of
``ai/evidence.py``, which looks a quote up in the stored **original's bytes** at given byte offsets; the two
verify different things and are kept apart (C1.0e). Neither shows that a claim follows from the quote.
"""

from __future__ import annotations

import json
import re
import subprocess


class OriginalError(ValueError):
    """A stored original that is not found here, or has no text in the form asked for."""


def resolve_pointer(data, pointer: str):
    """RFC 6901 JSON pointer; ``None`` when the path does not exist."""
    for raw in pointer.split("/")[1:]:
        part = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(data, dict) and part in data:
            data = data[part]
        elif isinstance(data, list) and part.isdigit() and int(part) < len(data):
            data = data[int(part)]
        else:
            return None
    return data


def text_of(retrieval, content: bytes, pointer: str | None = None) -> tuple[str, str]:
    """(text, representation) of a stored original. JSON: the string at ``pointer``
    (default ``/text``, the DIP full-text field); PDF: ``pdftotext`` in reading order
    (``-layout`` interleaves two-column pages), pages separated by form feeds; anything
    else: UTF-8."""
    kind = (retrieval.content_type or "").lower()
    if "json" in kind or pointer:
        pointer = pointer or "/text"
        try:
            value = resolve_pointer(json.loads(content), pointer)
        except ValueError:
            value = None
        if not isinstance(value, str) or not value.strip():
            raise OriginalError(f"{retrieval.retrieval_id[:12]}: no text at JSON pointer {pointer}")
        return value, f"JSON field {pointer}"
    if "pdf" in kind or content[:5] == b"%PDF-":
        # The PDF goes to pdftotext on standard input: no copy of a possibly confidential original is
        # written to a temporary file outside its workspace (C1.0c). The output is the same as from a file.
        try:
            done = subprocess.run(["pdftotext", "-enc", "UTF-8", "-", "-"], input=content, capture_output=True,
                                  timeout=300, check=False)
        except FileNotFoundError:
            raise OriginalError("pdftotext (Poppler) is not installed") from None
        text = done.stdout.decode("utf-8", errors="replace") if done.returncode == 0 else ""
        if len(text.strip()) < 100:
            raise OriginalError(f"{retrieval.retrieval_id[:12]}: the PDF has no usable text layer (scanned?); "
                                "store an OCR text of it and name that instead")
        return text, "pdftotext (reading order)"
    return content.decode("utf-8"), "UTF-8 text of the original"


def find_by_sha(ctx, authority, digest: str):
    """(store, retrieval) of the newest stored retrieval whose SHA-256 starts with ``digest``
    in a partition this context may read; several different originals are an error."""
    hits = [(store, r) for store in ctx.readable() if store.exists()
            for r in store.list(authority=authority) if r.sha256.startswith(digest)]
    if not hits:
        raise OriginalError(f"no stored original with SHA-256 {digest}… in {ctx.label}")
    if len({r.sha256 for _, r in hits}) > 1:
        raise OriginalError(f"SHA-256 prefix {digest} matches several originals; give more characters")
    return max(hits, key=lambda hit: hit[1].retrieved_at)


def quote_pattern(quote: str) -> re.Pattern:
    """The quote as it may appear in text extracted from a PDF: any run of white space between
    words, and a word may be split at a line end by a hyphen, a soft hyphen (U+00AD) or the control
    character U+0002 that some register texts carry in its place."""
    words = quote.split()
    parts = ["(?:[-\\u00ad\\x02]\\s*)?".join(re.escape(ch) for ch in word) for word in words]
    return re.compile(r"\s+".join(parts))

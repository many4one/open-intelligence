"""The text of a stored original, and where a quote stands in such a text.

One module for every caller that reads an original as text: cases, comparison orders, the knowledge layer
(text versions, quote evidence, source marks) and later the Redaktion's own import (C1.1). It holds three
things and nothing else:

- ``find_by_sha``: the stored retrieval of an original in a partition the scope context may read;
- ``text_of``: its text as cases compare it (a JSON field, ``pdftotext`` for a PDF, the deterministic HTML
  text extraction for HTML, else the UTF-8 text);
- ``quote_pattern``: a quote as it may appear in such a text (white space and line-end hyphens tolerated;
  in the HTML text extraction only the spacing between words, and never across a block boundary).

The HTML text extraction is the existing deterministic preparation (``ai.document.prepare`` with
``html_text=True``): markup removed, entities decoded, what the markup marks as not displayed left out,
blocks separated by an empty line. It reads the markup only; it is not the page as a browser shows it (no
style sheets, no scripts, nothing loaded). Until C1.1 the text of an HTML original was its page source
(``PAGE_SOURCE``); text versions made then stay as they are, and ``superseded`` says which they are.

``quote_pattern`` finds characters in an extracted **text**. It is not the byte-level check of
``ai/evidence.py``, which looks a quote up in the stored **original's bytes** at given byte offsets; the two
verify different things and are kept apart (C1.0e). Neither shows that a claim follows from the quote.
"""

from __future__ import annotations

import json
import re
import subprocess

from open_intelligence.ai.document import prepare
from open_intelligence.core.foundation import Operation

HTML_TEXT = "deterministic HTML text extraction (markup removed, entities decoded, content the markup hides " \
            "left out, blocks separated by an empty line; style sheets and scripts not evaluated)"
PAGE_SOURCE = "UTF-8 text of the original"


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
    else: UTF-8; HTML: the deterministic HTML text extraction (``HTML_TEXT``)."""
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
    if "html" in kind:
        return prepare(content, retrieval.content_type, mode="html", html_text=True, byte_map=False).text, HTML_TEXT
    return content.decode("utf-8"), PAGE_SOURCE


def superseded(representation: str, content_type: str | None) -> bool:
    """Whether a text version was made the way that is no longer used for its original: the page source of
    an HTML original, before the HTML text extraction was its text version. Such a version and every quote in
    it stay reproducible as they are; a new quote is checked in the extracted text (a text version of its own),
    and an old quote that is not found there is to be quoted again before a new publication (``recheck``)."""
    return representation == PAGE_SOURCE and "html" in (content_type or "").lower()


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


def read_permitted(ctx, authority, digest: str, operations=(Operation.READ,)):
    """(retrieval, bytes) of the original whose SHA-256 starts with ``digest``, read through a copy this
    scope may use now: the newest copy among the partitions in which every copy of the bytes permits
    ``operations`` (``ScopeContext.permitted_copies``: the strictest copy of a partition decides, partitions
    are decided separately). An original blocked for this scope in the knowledge layer is not read: case
    texts and comparisons use nothing of it. Raises ``OriginalError`` if it is not stored or blocked,
    ``StoreError`` if it is stored but may not be read so."""
    _, found = find_by_sha(ctx, authority, digest)
    if found.sha256 in ctx.blocked_originals():  # the knowledge layer's blocks: here or in the public area
        raise OriginalError(f"the text of original {found.sha256[:12]} is blocked here")
    copies = ctx.permitted_copies(found.sha256, operations, authority=authority)
    holder, retrieval = max(copies, key=lambda copy: copy[1].retrieved_at)
    return holder.read(retrieval.retrieval_id, authority=authority)


def quote_pattern(quote: str, representation: str = "") -> re.Pattern:
    """The quote as it may appear in text extracted from a PDF: any run of white space between
    words, and a word may be split at a line end by a hyphen, a soft hyphen (U+00AD) or the control
    character U+0002 that some register texts carry in its place.

    In the HTML text extraction (``representation`` ``HTML_TEXT``) a page has no line-end hyphens and
    its white space is already collapsed: between two words stands exactly one space or one line break
    (``<br>``), never the empty line between two blocks, and a word may only carry soft hyphens. So a quote
    is found there only as one contiguous passage of one block."""
    words = quote.split()
    if representation == HTML_TEXT:
        return re.compile("[ \n]".join("\u00ad?".join(re.escape(ch) for ch in word) for word in words))
    parts = ["(?:[-\\u00ad\\x02]\\s*)?".join(re.escape(ch) for ch in word) for word in words]
    return re.compile(r"\s+".join(parts))

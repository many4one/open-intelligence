"""Turn a stored original into model-readable text without losing the way back.

Every character of the prepared text records the byte range of the original it
came from. HTML/XML markup is removed, entities are decoded and whitespace is
collapsed, but no offset is ever computed from the transformed text alone:
quotations are resolved through this map and then re-checked against the
original bytes (see ``evidence``).
"""

from array import array
from dataclasses import dataclass
import html
import re

SKIPPED_ELEMENTS = ("script", "style", "noscript", "head", "ix:header", "xbrli:context", "xbrli:unit")
BLOCK_ELEMENTS = frozenset("""p div br tr td th li ul ol table h1 h2 h3 h4 h5 h6 title section article
    header footer blockquote pre hr dt dd center""".split())
_CHARSET = re.compile(rb"""charset\s*=\s*["']?([A-Za-z0-9_.:-]{1,40})""", re.I)
_TAG_NAME = re.compile(r"[/!?]?\s*([A-Za-z][A-Za-z0-9:_.-]*)")
_ENTITY = re.compile(r"&(#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});?")
# One-to-one character equivalences used only for matching (index-preserving).
EQUIVALENT = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
                            "“": '"', "”": '"', "„": '"', "″": '"',
                            "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
                            "−": "-", " ": " ", " ": " ", " ": " ", "\t": " "})


@dataclass
class PreparedText:
    text: str
    method: str          # "markup-to-text" or "plain-text"
    encoding: str
    mode: str            # html | xml | plain
    starts: array        # original byte offset where each text character's source begins
    ends: array          # original byte offset where it ends (exclusive)
    transformations: tuple[str, ...]

    def byte_range(self, start: int, end: int) -> tuple[int, int]:
        """Original byte range covering text[start:end] (end exclusive, end > start)."""
        return self.starts[start], self.ends[end - 1]


def detect_encoding(content: bytes, content_type: str | None) -> str:
    candidates = []
    if content_type:
        found = _CHARSET.search(content_type.encode("ascii", "ignore"))
        if found:
            candidates.append(found.group(1).decode())
    found = _CHARSET.search(content[:4096])
    if found:
        candidates.append(found.group(1).decode())
    candidates += ["utf-8", "cp1252"]
    for name in candidates:
        try:
            content.decode(name)
            return name.lower()
        except (LookupError, UnicodeDecodeError):
            continue
    return "latin-1"


def _byte_positions(decoded: str, encoding: str, content: bytes) -> array:
    """Byte offset of every decoded character (plus the end)."""
    positions = array("q", [0]) * (len(decoded) + 1)
    if encoding.replace("_", "-") in ("utf-8", "utf8"):
        offset = 0
        for index, char in enumerate(decoded):
            positions[index] = offset
            code = ord(char)
            offset += 1 if code < 0x80 else 2 if code < 0x800 else 3 if code < 0x10000 else 4
        positions[len(decoded)] = offset
    else:
        # Single-byte encodings decode one byte per character.
        for index in range(len(decoded) + 1):
            positions[index] = index
    if positions[len(decoded)] != len(content):
        raise ValueError("could not map decoded text back to original bytes")
    return positions


def looks_like_markup(content: bytes, content_type: str | None) -> bool:
    kind = (content_type or "").lower()
    if any(k in kind for k in ("html", "xml")):
        return True
    head = content[:2048].lstrip().lower()
    return head.startswith((b"<!doctype", b"<html", b"<?xml", b"<xbrl", b"<edgarsubmission"))


def detect_mode(content: bytes, content_type: str | None) -> str:
    if not looks_like_markup(content, content_type):
        return "plain"
    head = content[:2048].lstrip().lower()
    if "html" in (content_type or "").lower() or head.startswith((b"<!doctype html", b"<html")):
        return "html"
    return "xml"


def prepare(content: bytes, content_type: str | None = None, *, mode: str | None = None,
            encoding: str | None = None) -> PreparedText:
    """``mode`` is html, xml or plain; detected when not given (re-checks pass it explicitly)."""
    encoding = encoding or detect_encoding(content, content_type)
    decoded = content.decode(encoding, errors="strict" if encoding != "latin-1" else "replace")
    positions = _byte_positions(decoded, encoding, content)
    mode = mode or detect_mode(content, content_type)
    markup, xml_like = mode in ("html", "xml"), mode == "xml"
    out, starts, ends = [], array("q"), array("q")
    lowered = decoded.lower() if markup else ""
    n, i = len(decoded), 0

    def emit(char, source_start, source_end):
        out.append(char)
        starts.append(positions[source_start])
        ends.append(positions[source_end])

    def separator(source_start, source_end, char):
        if not out:
            return
        if out[-1] == "\n" or (out[-1] == " " and char == " "):
            return
        if out[-1] == " " and char == "\n":
            out[-1] = "\n"
            return
        emit(char, source_start, source_end)

    while i < n:
        char = decoded[i]
        if markup and char == "<":
            if decoded.startswith("<!--", i):
                close = decoded.find("-->", i + 4)
                i = n if close < 0 else close + 3
                continue
            if decoded.startswith("<![CDATA[", i):
                close = decoded.find("]]>", i + 9)
                close = n if close < 0 else close
                for k in range(i + 9, close):
                    if decoded[k].isspace():
                        separator(k, k + 1, " ")
                    else:
                        emit(decoded[k], k, k + 1)
                i = close + 3
                continue
            close = decoded.find(">", i + 1)
            match = _TAG_NAME.match(decoded, i + 1)
            if close < 0 or not match:
                emit(char, i, i + 1)
                i += 1
                continue
            name = match.group(1).lower()
            closing = decoded[i + 1] == "/"
            self_closing = decoded[close - 1] == "/"
            if not closing and not self_closing and name in SKIPPED_ELEMENTS:
                end_tag = lowered.find("</" + name, close + 1)
                end = -1 if end_tag < 0 else lowered.find(">", end_tag)
                skipped_from, i = i, (n if end < 0 else end + 1)
                separator(skipped_from, i, "\n")
                continue
            if xml_like or name in BLOCK_ELEMENTS:
                separator(i, close + 1, "\n")
            i = close + 1
            continue
        if markup and char == "&":
            match = _ENTITY.match(decoded, i)
            if match:
                value = html.unescape(match.group(0) if match.group(0).endswith(";") else match.group(0) + ";")
                if value != match.group(0):
                    for piece in value:
                        if piece.isspace() or piece == " ":
                            separator(i, match.end(), " ")
                        else:
                            emit(piece, i, match.end())
                    i = match.end()
                    continue
        if char.isspace() or char == " ":
            separator(i, i + 1, "\n" if char == "\n" and not markup else " ")
            i += 1
            continue
        emit(char, i, i + 1)
        i += 1
    while out and out[-1] in " \n":
        out.pop()
        starts.pop()
        ends.pop()
    transformations = (("markup removed", "entities decoded") if markup else ()) + ("whitespace collapsed",)
    return PreparedText("".join(out), "markup-to-text" if markup else "plain-text", encoding, mode,
                        starts, ends, transformations)


def chunks(text: str, size: int) -> list[tuple[int, int]]:
    """Split into consecutive (start, end) ranges of at most ``size`` characters,
    preferring line or sentence boundaries. Together they cover the whole text."""
    if size < 1000:
        raise ValueError("chunk size must be at least 1000 characters")
    ranges, start, n = [], 0, len(text)
    while start < n:
        end = min(n, start + size)
        if end < n:
            cut = text.rfind("\n", start + size // 2, end)
            if cut < 0:
                cut = text.rfind(". ", start + size // 2, end)
                cut = cut + 1 if cut >= 0 else -1
            if cut > start:
                end = cut + 1
        ranges.append((start, end))
        start = end
    return ranges

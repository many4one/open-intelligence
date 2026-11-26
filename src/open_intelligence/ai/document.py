"""Turn a stored original into model-readable text without losing the way back.

Every character of the prepared text records the byte range of the original it
came from. HTML/XML markup is removed, entities are decoded and whitespace is
collapsed, but no offset is ever computed from the transformed text alone:
quotations are resolved through this map and then re-checked against the
original bytes (see ``evidence``).

``html_text=True`` (HTML only) is the deterministic HTML text extraction for the text version a quote is
checked in (``documents.source_text``). It is no rendering of the page in a browser: it reads the markup
alone and leaves out what the markup itself marks as not displayed (``hidden``, an inline style with
``display: none`` or ``visibility: hidden``, the content of a closed ``details`` after its summary,
``template``, ``svg``, embedded objects, CDATA); a tag ends at its own ``>`` (not one inside an attribute
value), end tags count by their whole name, a slash before ``>`` closes only a void element, and blocks are
separated by an empty line while ``<br>`` is a single line break. Not evaluated: style sheets (content
hidden only through a CSS class stays; elements set apart only by CSS stand together), scripts and
anything loaded or changed at display time. Nothing is executed or loaded; one pass over the text.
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
# HTML text extraction (``html_text=True``): what is never displayed, more block elements, what hides
HTML_TEXT_REVISION = "1"
NOT_RENDERED = frozenset(SKIPPED_ELEMENTS) | frozenset("template svg iframe object embed canvas audio video "
                                                       "datalist".split())
VISIBLE_BLOCKS = (BLOCK_ELEMENTS | frozenset("""nav main aside figure figcaption address dl details summary
    caption form fieldset legend menu thead tbody tfoot dialog option""".split())) - {"br"}
RAW_TEXT = frozenset("script style noscript textarea title iframe noembed noframes xmp".split())
VOID_ELEMENTS = frozenset("area base br col embed hr img input link meta source track wbr param".split())
_ATTRIBUTE = re.compile(r"""([^\s"'<>/=]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s"'=<>`]+))?""")
_HIDING_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*"
                           r"(?:!\s*important\s*)?(?:;|$)", re.I)
_TOKEN = re.compile(r"<!--|<(/?)([A-Za-z][^\s/>]*)")
# Tag names are compared in ASCII lower case, as in a browser; ``str.lower`` would also lengthen the text
# (U+0130 becomes two characters) and shift every position found in the lowered copy.
ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_CSS_COMMENT = re.compile(r"/\*.*?(?:\*/|$)", re.S)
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


def _tag_end(decoded: str, start: int) -> int:
    """Index of the ``>`` that ends the tag opened at ``start`` (quoted attribute values may contain ``>``),
    or -1 if the text ends inside the tag."""
    n, j, quote, after_equals = len(decoded), start + 1, None, False
    while j < n:
        char = decoded[j]
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'" and after_equals:
            quote = char
        elif char == ">":
            return j
        if not char.isspace():
            after_equals = char == "=" and quote is None
        j += 1
    return -1


def _hides(tag: str, name: str) -> bool:
    """Whether the start tag ``tag`` (its text) hides its element: the ``hidden`` attribute, an inline style
    with ``display: none`` or ``visibility: hidden``, or a ``dialog`` that is not open."""
    attributes = _attributes(tag, name)
    if "hidden" in attributes:
        return True
    # an attribute value is read with its entities decoded, and CSS comments are no part of a declaration;
    # a CSS escape (backslash) is not resolved here: such a style counts as hiding (in doubt, never shown)
    style = _CSS_COMMENT.sub("", html.unescape(attributes.get("style", "")))
    if "\\" in style or _HIDING_STYLE.search(style):
        return True
    return name == "dialog" and "open" not in attributes


def _attributes(tag: str, name: str) -> dict:
    """The attributes of the start tag ``tag`` (its text) by ASCII-lower-case name; the first one counts."""
    attributes = {}
    for match in _ATTRIBUTE.finditer(tag, 1 + len(name), len(tag) - 1):
        value = match.group(2) or ""
        attributes.setdefault(match.group(1).translate(ASCII_LOWER), value[1:-1] if value[:1] in "\"'" else value)
    return attributes


def _end_tag(decoded: str, lowered: str, name: str, start: int) -> int:
    """Index of the first end tag of ``name`` at or after ``start`` (its whole name: ``</scriptx>`` is none),
    or -1."""
    position = start
    while True:
        found = lowered.find("</" + name, position)
        if found < 0:
            return -1
        after = found + 2 + len(name)
        if after < len(decoded) and (decoded[after].isspace() or decoded[after] in "/>"):
            return found
        position = after


def _element_end(decoded: str, lowered: str, name: str, start: int, stop: str | None = None) -> int:
    """Index after the end tag that closes the element ``name`` whose start tag ends at ``start``, counting
    nested elements of the same name and passing over comments and raw text (script, style, textarea …);
    the end of the text if it is never closed (what it holds then is never shown). A slash before ``>``
    closes nothing in HTML (``<div/>`` opens a div). ``stop``: return the start of the first start tag of
    that name instead, if it comes first (where the head ends without ``</head>``, a details' summary)."""
    depth, position, n = 1, start, len(decoded)
    while True:
        match = _TOKEN.search(decoded, position)
        if match is None:
            return n
        if match.group(0) == "<!--":
            close = decoded.find("-->", match.end())
            if close < 0:
                return n
            position = close + 3
            continue
        end = _tag_end(decoded, match.start())
        if end < 0:
            return n
        tag = match.group(2).translate(ASCII_LOWER)
        position = end + 1
        if not match.group(1) and tag == stop:
            return match.start()
        if not match.group(1) and tag in RAW_TEXT:
            close = _end_tag(decoded, lowered, tag, position)
            if close < 0:
                return n
            position = close
            continue
        if tag != name:
            continue
        if match.group(1):
            depth -= 1
            if depth == 0:
                return position
        else:
            depth += 1


def prepare(content: bytes, content_type: str | None = None, *, mode: str | None = None,
            encoding: str | None = None, html_text: bool = False, byte_map: bool = True) -> PreparedText:
    """``mode`` is html, xml or plain; detected when not given (re-checks pass it explicitly). ``html_text``:
    the deterministic HTML text extraction of the text version (see the module). ``byte_map=False``: only
    the text is wanted (a text version), so no byte position is kept (``starts`` and ``ends`` stay empty and
    ``byte_range`` cannot be used); the text is the same."""
    encoding = encoding or detect_encoding(content, content_type)
    decoded = content.decode(encoding, errors="strict" if encoding != "latin-1" else "replace")
    positions = _byte_positions(decoded, encoding, content) if byte_map else None
    mode = mode or detect_mode(content, content_type)
    if html_text and mode != "html":
        raise ValueError("the HTML text extraction is defined for HTML only")
    markup, xml_like = mode in ("html", "xml"), mode == "xml"
    out, starts, ends = [], array("q"), array("q")
    lowered = decoded.translate(ASCII_LOWER) if markup else ""
    n, i = len(decoded), 0
    next_gt = 0  # the next ">" at or after i + 1, found once (the same result as searching at every "<")

    def emit(char, source_start, source_end):
        out.append(char)
        if byte_map:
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

    def paragraph(source_start, source_end):
        """``html_text``: one empty line between two blocks."""
        while out and out[-1] in " \n":
            out.pop()
            if byte_map:
                starts.pop()
                ends.pop()
        if out:
            emit("\n", source_start, source_end)
            emit("\n", source_start, source_end)

    def skip_to_end_tag(name, after):
        """Index after the element ``name`` whose start tag ends before ``after``: its raw text up to its end
        tag (by its whole name), or its content with nested elements; the head ends at ``</head>`` or, when
        that is left out, where the body starts."""
        if name not in RAW_TEXT:
            return _element_end(decoded, lowered, name, after, stop="body" if name == "head" else None)
        end_tag = _end_tag(decoded, lowered, name, after)
        close = -1 if end_tag < 0 else _tag_end(decoded, end_tag)
        return n if close < 0 else close + 1

    jumps = []  # (from, to): the rest of a closed details element after its summary is not shown

    while i < n:
        if jumps and i >= jumps[-1][0]:
            i = max(i, jumps.pop()[1])
            continue
        char = decoded[i]
        if markup and html_text and char == "<":
            if decoded.startswith("<!--", i):
                close = decoded.find("-->", i + 4)
                i = n if close < 0 else close + 3
                continue
            if decoded.startswith("<![CDATA[", i):  # not HTML: a bogus comment, never text
                close = decoded.find("]]>", i + 9)
                i = n if close < 0 else close + 3
                continue
            following = decoded[i + 1:i + 3]

            def letter(c):  # a tag name starts with an ASCII letter, as in a browser ("<Ä" is text)
                return c.isascii() and c.isalpha()
            if not (letter(following[:1]) or following[:1] in ("!", "?")
                    or (following[:1] == "/" and letter(following[1:]))):
                emit(char, i, i + 1)  # "<" that opens no tag is text, as a browser shows it
                i += 1
                continue
            close = _tag_end(decoded, i)
            if close < 0:  # the text ends inside a tag: nothing more is shown
                break
            if following[:1] in ("!", "?"):  # doctype, processing instruction, bogus comment
                i = close + 1
                continue
            name = _TAG_NAME.match(decoded, i + 1).group(1).lower()
            if following[:1] != "/" and (name in NOT_RENDERED or _hides(decoded[i:close + 1], name)):
                # not rendered: leaves no text and no separator (a hidden word joins nothing); a slash before
                # ">" closes only a void element, never <div/> or <script/>
                i = close + 1 if name in VOID_ELEMENTS else skip_to_end_tag(name, close + 1)
                continue
            if following[:1] != "/" and name == "details" and "open" not in _attributes(decoded[i:close + 1], name):
                # closed: only its summary is shown; what follows it in the element waits for a click
                end = _element_end(decoded, lowered, "details", close + 1)
                summary = _element_end(decoded, lowered, "details", close + 1, stop="summary")
                paragraph(i, close + 1)
                summary_close = _tag_end(decoded, summary) if summary < end else -1
                if summary_close >= 0 and lowered.startswith("<summary", summary):
                    jumps.append((_element_end(decoded, lowered, "summary", summary_close + 1), end))
                    i = summary
                else:
                    i = end
                continue
            if name in VISIBLE_BLOCKS:
                paragraph(i, close + 1)
            elif name == "br":
                separator(i, close + 1, "\n")
            i = close + 1
            continue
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
            if next_gt != -1 and next_gt < i + 1:
                next_gt = decoded.find(">", i + 1)
            close = next_gt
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
        if byte_map:
            starts.pop()
            ends.pop()
    transformations = (("markup removed", "entities decoded") if markup else ()) \
        + (("hidden content left out", "blocks separated by an empty line") if html_text else ()) \
        + ("whitespace collapsed",)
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

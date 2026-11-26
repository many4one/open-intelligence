"""Turn a stored original into model-readable text without losing the way back.

Every character of the prepared text records the byte range of the original it
came from. HTML/XML markup is removed, entities are decoded and whitespace is
collapsed, but no offset is ever computed from the transformed text alone:
quotations are resolved through this map and then re-checked against the
original bytes (see ``evidence``).

``html_text=True`` (HTML only) is the deterministic HTML text extraction for the text version a quote is
checked in (``documents.source_text``). It is no rendering of the page in a browser: it reads the markup
alone, tokenized as the HTML standard says (``_token``, ``_tag_end``, ``_comment_end``, ``_end_tag``), and
leaves out what the markup itself marks as not displayed:

- ``hidden``, an inline style with ``display: none`` or ``visibility: hidden``, a ``dialog`` that is not open,
  everything in a closed ``details`` but a summary that is its first element;
- what a browser's own style sheet never displays or shows only as fallback or form content (head, title,
  script, style, template, noscript, textarea, object, canvas …), and SVG and MathML altogether.

Where a hidden element ends follows the tree a browser builds, simplified to the safe side (``_scan``): an
end tag a browser would ignore does not end it, omitted end tags are not worked out, and where two readings
are possible (SVG, MathML) or the element never ends, nothing after its start is shown. So the extraction
may leave out text a browser shows, but is built never to show text a browser hides by these rules. Blocks
are separated by an empty line, ``<br>`` is a single line break, entities are decoded as a browser does.

Not evaluated: style sheets (content hidden only through a CSS class stays; elements set apart only by CSS
stand together), other ways of hiding in an inline style (size, position, colour), scripts and anything
loaded or changed at display time, and attributes a second ``<html>`` or ``<body>`` tag would add to the
page. Nothing is executed or loaded; one pass over the text, linear in its length.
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
# Never displayed: by the browser's own style sheet (title, noembed, noframes, rp …), as fallback or form
# content (object, canvas, textarea, xmp …), or as foreign content (SVG, MathML), which is never text here.
FOREIGN = frozenset(("svg", "math"))
NOT_RENDERED = frozenset(SKIPPED_ELEMENTS) | FOREIGN | frozenset("""template iframe object embed canvas audio video
    datalist title textarea xmp noembed noframes rp""".split())
VISIBLE_BLOCKS = (BLOCK_ELEMENTS | frozenset("""nav main aside figure figcaption address dl details summary
    caption form fieldset legend menu thead tbody tfoot dialog option""".split())) - {"br"}
RAW_TEXT = frozenset("script style noscript textarea title iframe noembed noframes xmp".split())
VOID_ELEMENTS = frozenset("area base br col embed hr img input link meta source track wbr param".split())
# Which end tag closes what, as the tree a browser builds decides it (only what the scan of a hidden element
# needs). An end tag closes nothing across a barrier opened after its element; a paragraph has the button, a
# list item the lists as further barriers. An end tag of a block or formatting element closes it across
# other elements; that of any other element (span, an unknown name …) only if no block opened in it is open.
SCOPE_BARRIERS = frozenset("applet caption html table td th marquee object template".split())
MORE_BARRIERS = {"p": frozenset(("button",)), "li": frozenset(("ol", "ul"))}
TABLE_PARTS = frozenset("td th caption".split())
BLOCKS = frozenset("""address article aside blockquote button center dd details dialog dir div dl dt fieldset
    figcaption figure footer form h1 h2 h3 h4 h5 h6 header hgroup li listing main menu nav ol p pre search section
    select summary ul tbody tfoot thead tr colgroup""".split())
SCOPED = BLOCKS | FOREIGN | frozenset("a b big code em font i nobr s small strike strong tt u head".split())
BARRIER_SEARCH = 8  # how many barriers up the end tag of a table, a cell or a template is looked for
MAX_CLOSED_DETAILS = 32  # nested closed details whose summaries are read; deeper ones are not shown at all
_HIDING_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*"
                           r"(?:!\s*important\s*)?(?:;|$)", re.I)
# The tokenizer's own white space (tab, line feed, form feed, carriage return, space): a no-break space or any
# other Unicode space is part of a name, not its end.
_TAG_NAME_HTML = re.compile(r"[^ \t\n\f\r/>]+")
_BEFORE_ATTRIBUTE = re.compile(r"[ \t\n\f\r/]*")
_ATTRIBUTE_NAME = re.compile(r".[^ \t\n\f\r/>=]*", re.S)
_HTML_SPACE = re.compile(r"[ \t\n\f\r]*")
_UNQUOTED = re.compile(r"[^ \t\n\f\r>]*")
_COMMENT_END = re.compile(r"--!?>")
_SCRIPT_STEP = re.compile(r"<!--|-->|<(/?)script(?=[ \t\n\f\r/>])")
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


def _tag_end(decoded: str, position: int, attributes: dict | None = None) -> tuple[int, bool]:
    """(index of the ``>`` that ends the tag whose name ends at ``position``, whether a slash stands right
    before it), reading attributes as an HTML tokenizer does: a quoted value may hold ``>``, a quote opens a
    value only after ``=`` that follows a name, an unquoted value ends at white space or ``>``. -1 if the text
    ends inside the tag. ``attributes``: filled with the attributes by ASCII-lower-case name (the first of a
    name counts)."""
    n = len(decoded)
    while True:
        before = position
        position = _BEFORE_ATTRIBUTE.match(decoded, position).end()
        if position >= n:
            return -1, False
        if decoded[position] == ">":
            return position, position > before and decoded[position - 1] == "/"
        match = _ATTRIBUTE_NAME.match(decoded, position)  # its first character whatever it is (also "=")
        name, value = match.group(), ""
        position = _HTML_SPACE.match(decoded, match.end()).end()
        if decoded.startswith("=", position):
            position = _HTML_SPACE.match(decoded, position + 1).end()
            quote = decoded[position:position + 1]
            if quote and quote in "\"'":
                close = decoded.find(quote, position + 1)
                if close < 0:
                    return -1, False
                value, position = decoded[position + 1:close], close + 1
            elif quote != ">":
                match = _UNQUOTED.match(decoded, position)
                value, position = match.group(), match.end()
        if attributes is not None:
            attributes.setdefault(name.translate(ASCII_LOWER), value)


def _comment_end(decoded: str, start: int) -> int:
    """Index after the comment that starts with ``<!--`` at ``start``: it ends at ``-->`` or ``--!>``, and
    ``<!-->`` and ``<!--->`` are empty comments; the end of the text if it never ends."""
    if decoded.startswith(">", start + 4):
        return start + 5
    if decoded.startswith("->", start + 4):
        return start + 6
    match = _COMMENT_END.search(decoded, start + 4)
    return len(decoded) if match is None else match.end()


def _token(decoded: str, start: int, attributes: bool = True) -> tuple[str, str, int, dict, bool]:
    """The markup at the ``<`` at ``start``, as an HTML tokenizer reads it in content:
    (kind, name, index after it, attributes, self-closing slash). ``kind``: ``start`` or ``end`` (a tag; its
    name in ASCII lower case, up to white space, ``/`` or ``>``), ``comment`` (a comment, a doctype, a
    processing instruction or another ``<!…>``, ``<?…>``, ``</…>`` a browser turns into a comment: up to its
    first ``>``), or ``text`` (a ``<`` that opens nothing). A tag the text ends in reaches to the end."""
    n = len(decoded)
    if decoded.startswith("<!--", start):
        return "comment", "", _comment_end(decoded, start), {}, False
    closing = decoded.startswith("/", start + 1)
    first = decoded[start + 1 + closing:start + 2 + closing]
    if not (first.isascii() and first.isalpha()):
        if first and (closing or first in "!?"):
            close = decoded.find(">", start + 1 + closing)
            return "comment", "", n if close < 0 else close + 1, {}, False
        return "text", "", start + 1, {}, False
    name = _TAG_NAME_HTML.match(decoded, start + 1 + closing)
    found = {} if attributes else None
    end, slash = _tag_end(decoded, name.end(), found)
    return ("end" if closing else "start"), name.group().translate(ASCII_LOWER), n if end < 0 else end + 1, \
        found or {}, slash


def _hides(attributes: dict, name: str) -> bool:
    """Whether a start tag with these attributes hides its element: the ``hidden`` attribute, an inline style
    with ``display: none`` or ``visibility: hidden``, or a ``dialog`` that is not open."""
    if "hidden" in attributes:
        return True
    # an attribute value is read with its entities decoded, and CSS comments are no part of a declaration;
    # a CSS escape (backslash) is not resolved here: such a style counts as hiding (in doubt, never shown)
    style = _CSS_COMMENT.sub("", html.unescape(attributes.get("style", "")))
    if "\\" in style or _HIDING_STYLE.search(style):
        return True
    return name == "dialog" and "open" not in attributes


def _end_tag(decoded: str, lowered: str, name: str, start: int) -> int:
    """Index of the end tag that ends the raw text of ``name`` starting at ``start`` (by its whole name:
    ``</scriptx>`` is none), or -1. In a script, between ``<!--`` and ``-->``, a ``<script`` … ``</script``
    pair is script text (the tokenizer's escaped states)."""
    position, escaped, nested = start, False, False
    while name == "script":
        match = _SCRIPT_STEP.search(lowered, position)
        if match is None:
            return -1
        position = match.end()
        if match.group() == "<!--":
            if not escaped:
                escaped, position = True, match.end() - 2  # its own dashes may end it at once ("<!-->")
        elif match.group() == "-->":
            escaped = nested = False
        elif match.group(1):
            if not nested:
                return match.start()
            nested = False
        elif escaped:
            nested = True
    while True:
        found = lowered.find("</" + name, position)
        if found < 0:
            return -1
        after = found + 2 + len(name)
        if after < len(decoded) and decoded[after] in " \t\n\f\r/>":
            return found
        position = after


def _scan(decoded: str, lowered: str, name: str, start: int, stop: str | None, foreign_aware: bool) -> tuple[int, bool]:
    """(index after the end tag that closes the element ``name`` whose start tag ends at ``start``, whether
    SVG or MathML is involved). Comments and raw text (script, style, textarea …) are passed over; the end of
    the text if the element is never closed, a ``plaintext`` starts, or the element is the body or the
    document (their end tags close nothing: what follows still belongs to them). A slash before ``>``
    closes nothing in HTML.

    Which end tag closes the element follows the tree a browser builds, simplified to the safe side (an end
    tag is rather ignored than counted, so the element rather ends later): see ``SCOPE_BARRIERS``. Omitted
    end tags inside the element are not worked out, except that a table closes its cells and a template
    what is open in it. ``foreign_aware``: inside SVG or MathML nothing is raw text and ``<![CDATA[`` …
    ``]]>`` is text, as a browser reads foreign content."""
    position, n = start, len(decoded)
    foreign = involved = int(name in FOREIGN)
    if name in ("html", "body"):
        return n, False
    barrier_names = SCOPE_BARRIERS | MORE_BARRIERS.get(name, frozenset())
    scoped = name in SCOPED or name in barrier_names
    open_elements = [name]  # ``name``, the barriers and (for an element that is not scoped) the blocks
    barriers = [0] if name in barrier_names else []  # where the barriers stand in it
    while True:
        lt = decoded.find("<", position)
        if lt < 0:
            return n, bool(involved)
        if foreign_aware and foreign and decoded.startswith("<![CDATA[", lt):
            close = decoded.find("]]>", lt)
            if close < 0:
                return n, True
            position = close + 3
            continue
        kind, tag, position, _, slash = _token(decoded, lt, attributes=False)
        if kind == "start":
            if tag == stop:
                return lt, bool(involved)
            if tag == "plaintext":
                return n, bool(involved)
            if tag in FOREIGN:
                involved = 1
                foreign += not slash
            if tag in RAW_TEXT and not (foreign_aware and foreign):
                close = _end_tag(decoded, lowered, tag, position)
                if close < 0:
                    return n, bool(involved)
                position = close
            elif tag in barrier_names:
                barriers.append(len(open_elements))
                open_elements.append(tag)
            elif tag == name or (not scoped and tag in BLOCKS):
                open_elements.append(tag)
        elif kind == "end":
            if tag in FOREIGN and foreign:
                foreign -= 1
            if tag in barrier_names:
                # a table closes across its cells and caption, a cell or caption up to its table, a template
                # across everything in it; any other barrier only as the innermost one
                passable = TABLE_PARTS | {"applet", "marquee", "object"} if tag == "table" else \
                    barrier_names if tag == "template" else \
                    {"applet", "marquee", "object"} if tag in TABLE_PARTS else frozenset()
                for back in range(1, min(len(barriers), BARRIER_SEARCH) + 1):
                    found = open_elements[barriers[-back]]
                    if found == tag:
                        del open_elements[barriers[-back]:]
                        del barriers[-back:]
                        break
                    if found not in passable:
                        break
            elif tag == open_elements[-1]:
                # the innermost open one: for a scoped element that is "no barrier opened after it" (only it
                # and barriers are kept then), for any other "no block opened in it is still open"
                open_elements.pop()
            if not open_elements:
                return position, bool(involved)


def _element_end(decoded: str, lowered: str, name: str, start: int, stop: str | None = None) -> int:
    """Index after the element ``name`` whose start tag ends at ``start`` (see ``_scan``; ``stop``: the start of
    the first start tag of that name instead, if it comes first: where the head ends without ``</head>``).

    Where SVG or MathML is involved, a browser reads raw text and CDATA differently inside it than outside,
    and where it ends depends on the tree it builds. The element is therefore read both ways; if the two
    readings end at different places, nothing after its start is shown (the end of the text is returned)."""
    end, foreign = _scan(decoded, lowered, name, start, stop, False)
    if foreign and _scan(decoded, lowered, name, start, stop, True)[0] != end:
        return len(decoded)
    return end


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
        return n if end_tag < 0 else _token(decoded, end_tag, attributes=False)[2]

    def summary_of(after, end):
        """(start, index after its start tag) of the summary of the closed details whose start tag ends at
        ``after`` and which ends at ``end``, or None: it counts only as the first element in it (text and
        comments may stand before it, as they are not shown either)."""
        position = after
        while True:
            lt = decoded.find("<", position)
            if lt < 0 or lt >= end:
                return None
            kind, name, position, _, _ = _token(decoded, lt, attributes=False)
            if kind not in ("text", "comment"):
                return (lt, position) if kind == "start" and name == "summary" else None

    jumps = []  # (from, to): the rest of a closed details element after its summary is not shown

    while i < n:
        if jumps and i >= jumps[-1][0]:
            i = max(i, jumps.pop()[1])
            continue
        char = decoded[i]
        if markup and html_text and char == "<":
            kind, name, end, attributes, _ = _token(decoded, i)
            if kind == "text":  # a "<" that opens no tag is text, as a browser shows it
                emit(char, i, i + 1)
                i += 1
                continue
            if kind == "start" and name == "plaintext":
                break  # a browser shows all that follows as it is written; none of it is extracted
            if kind == "start" and (name in NOT_RENDERED or _hides(attributes, name)):
                # not displayed: leaves no text and no separator (a hidden word joins nothing); a slash before
                # ">" closes only a void element, never <div/> or <script/>
                i = end if name in VOID_ELEMENTS else skip_to_end_tag(name, end)
                continue
            if kind == "start" and name == "details" and "open" not in attributes:
                # closed: only its summary is shown; everything else in it waits for a click
                close = _element_end(decoded, lowered, "details", end)
                summary = summary_of(end, close) if len(jumps) < MAX_CLOSED_DETAILS else None
                paragraph(i, end)
                if summary is None:
                    i = close
                else:
                    after = min(_element_end(decoded, lowered, "summary", summary[1]), close,
                                *(jump[0] for jump in jumps[-1:]))
                    jumps.append((after, close))
                    i = summary[0]
                continue
            if kind != "comment":
                if name in VISIBLE_BLOCKS:
                    paragraph(i, end)
                elif name == "br":
                    separator(i, end, "\n")
            i = end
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
                # default: a missing ";" is added (unchanged, for the byte-level check); HTML text extraction:
                # as a browser decodes it ("&amp" yes, "&alpha" without ";" no)
                value = html.unescape(match.group(0) if html_text or match.group(0).endswith(";")
                                      else match.group(0) + ";")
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

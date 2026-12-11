"""Reports of an Auswertungspaket (#120, slices 2 and 3): a small Markdown reader, marks that
point into the case, and the PDF printed by an installed Chrome.

A report is a Markdown file written by a person (with or without help). It starts with a
block of required facts::

    ---
    Autorin: …            (also "Autor" or "Erstellt von")
    Stand: 20.11.2026
    Hilfsmittel: Claude (Anthropic) bei Recherche und Formulierung
    Geprüft durch: …
    Kurzname: langfassung (optional; name of the page and the PDF)
    ---

Marks connect the text to the case and are checked strictly; an unknown mark or a quote that
is not in the stored text stops the build and names the line:

- ``[[S16]]`` a document of the case (``[[S16|Stellungnahme vom 24.10.2025]]`` with own text);
- ``[[S16 > "wörtliches Zitat"]]`` a passage, found verbatim (line breaks and hyphenation at
  line ends of the PDF text are tolerated) in the text as compared; it is highlighted and
  anchored on the document's page, also on an excerpt page;
- ``[[MinStG § 87]]`` an amended or compared Vorschrift (as named on the case pages).

In the web version marks link to the case pages; in the print version (PDF) to the official
source (V3). Supported Markdown: headings, paragraphs, lists (one nesting level), tables,
block quotes, ``**bold**``, ``*italic*``, ``code`` and links (http(s) only, or a page of the
package). Everything else is shown as text; all text is escaped.
"""

from dataclasses import dataclass, field
import html
import os
from pathlib import Path
import re
import secrets
import socket
import shutil
import subprocess

from open_intelligence.comparison import history_pages, pages
from open_intelligence.documents import reuse
from open_intelligence.documents.source_text import quote_pattern

AUTHOR_KEYS = ("autorin", "autor", "erstellt von")
REQUIRED = (("Autorin", AUTHOR_KEYS), ("Stand", ("stand",)), ("Hilfsmittel", ("hilfsmittel",)),
            ("Geprüft durch", ("geprüft durch",)))
RESERVED = {"index", "uebersicht", "quellen", "freigabe", "verlauf", "auftrag", "ergebnis"}
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")
# Where a token may begin, and the characters that end the label of a link, its target and a code span
# (``token_spans``).
_TOKEN_START = re.compile(r"[\[`]")
_LABEL_END = re.compile(r"[\]\n]")
_URL_END = re.compile(r"[)\s]")
_CODE_END = re.compile(r"[`\n]")
_QUOTE = re.compile(r'^(\w+)\s*>\s*["„“](.+?)["“”]$', re.S)
_ITEM = re.compile(r"^(\s*)(?:[-*]|(\d+)\.)\s+(.*)$")
_LOCAL_PAGE = re.compile(r"^[\w.-]+\.html(#[\w-]+)?$")
# The line under the header of a table: only white space, ``:``, ``|`` and ``-`` (possessive: read once).
_TABLE_RULE = re.compile(r"[\s:|-]++")
# A star that may open and one that may close an emphasis (``emphasis``).
_OPENING = re.compile(r"(?<![*\w])\*(?![\s*])")
_CLOSING = re.compile(r"(?<![\s*])\*(?![*\w])")
REPORT_STYLE = """
.report{max-width:48rem}.report p,.report li{hyphens:auto}.report blockquote{margin:16px 0;padding:4px 16px;
border-left:4px solid var(--line);color:var(--muted)}.report table{margin:16px 0}.toc ol{padding-left:1.4em}
.toc a{text-decoration:none}.toc a:hover{text-decoration:underline}.report h2{scroll-margin-top:16px}
@media print{@page{size:A4;margin:18mm 18mm 20mm}body{font-size:11pt;background:#fff;color:#000}
main{padding:0;max-width:none}.report{max-width:none}h2{break-after:avoid}h3{break-after:avoid}
.note{break-inside:avoid}a{color:#1d3d8f}
.scroll{overflow:visible}.report table{width:100%;table-layout:auto;font-size:9pt;line-height:1.3}
.report th,.report td{padding:3px 5px;white-space:normal;overflow-wrap:break-word;hyphens:auto}.report tr{break-inside:avoid}}
"""


class ReportError(ValueError):
    pass


@dataclass
class Report:
    source: str
    meta: dict
    title: str
    blocks: list
    name: str = ""
    raw: bytes = b""
    quotes: list = field(default_factory=list)


def _key(name: str) -> str:
    return " ".join(name.lower().split())


def parse(raw: bytes, source: str) -> Report:
    """Read the facts block and the Markdown blocks (each with its line number)."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ReportError(f"{source}: not UTF-8 text") from None
    lines = text.replace("\r\n", "\n").split("\n")
    meta, start = {}, 0
    if lines and lines[0].strip() == "---":
        for number, line in enumerate(lines[1:], 2):
            if line.strip() == "---":
                start = number
                break
            name, sep, value = line.partition(":")
            if sep and value.strip():
                meta[_key(name)] = value.strip()
        else:
            raise ReportError(f"{source}: the facts block at the top is not closed with ---")
    facts = {}
    for label, keys in REQUIRED:
        value = next((meta[k] for k in keys if meta.get(k)), "")
        if not value:
            raise ReportError(f"{source}: required fact missing at the top: {label}")
        facts[label] = value
    blocks = markdown_blocks(lines[start:], start + 1)
    heading = next((b for b in blocks if b[0] == "h" and b[1] == 1), None)
    if heading is None:
        raise ReportError(f"{source}: the report needs a title (a line starting with '# ')")
    blocks.remove(heading)
    # The title is shown as plain text (``<h1>``, ``<title>``, the facts of the package) and never passes the
    # renderer, which resolves and verifies every mark it shows. A mark there would be shown as written and a
    # quote in it never verified, so the build stops; the wording of the mark is not repeated. Read as the plain
    # text it is: every ``[[…]]`` counts, also inside a code span or behind a link.
    if any(True for _ in mark_spans(heading[2])) or any(token_kind(heading[2][a:b]) == "mark"
                                                         for a, b in token_spans(heading[2])):
        raise ReportError(f"{source}, line {heading[3]}: a mark in the title (a title is shown as plain text and "
                          "is not linked to a source: cite the source in the text)")
    report = Report(source, facts, heading[2], blocks, raw=raw)
    report.name = meta.get("kurzname", "")
    if report.name and (not _NAME.fullmatch(report.name) or report.name in RESERVED
                        or report.name.startswith(("text-", "paar-", "vorschrift-", "geaendert-"))):
        raise ReportError(f"{source}: Kurzname {report.name!r} is not allowed (lowercase letters, digits, hyphens; "
                          "not the name of a case page)")
    return report


def _cells(line: str) -> list[str]:
    """Table cells; a | inside a [[mark]] does not split."""
    cells, depth, current, i = [], 0, "", 0
    line = line.strip()
    line = line[1:] if line.startswith("|") else line
    line = line[:-1] if line.endswith("|") else line
    while i < len(line):
        if line.startswith("[[", i):
            depth += 1
            current += "[["
            i += 2
            continue
        if line.startswith("]]", i) and depth:
            depth -= 1
            current += "]]"
            i += 2
            continue
        if line[i] == "|" and not depth:
            cells.append(current.strip())
            current = ""
        else:
            current += line[i]
        i += 1
    cells.append(current.strip())
    return cells


def _interrupts(line: str) -> bool:
    """Whether a list item ends a running paragraph: a bullet does, a numbered item only when it
    starts at 1 (as in CommonMark), so a wrapped line like "2026. Die …" stays in the paragraph."""
    m = _ITEM.match(line)
    return bool(m) and not line.startswith(" ") and (m.group(2) is None or m.group(2) == "1")


def _heading(stripped: str) -> tuple[int, str] | None:
    """(level, text) of a heading line without white space around it, else None: one to four ``#``, white space,
    the text, and after it white space and ``#`` that close the line but do not belong to the text. What the
    expression ``^(#{1,4})\\s+(.+?)\\s*#*\\s*$`` gives, read in one pass from each end (the expression took
    time with the cube of a run of white space in the line)."""
    level = len(stripped) - len(stripped.lstrip("#"))
    if not 1 <= level <= 4 or level == len(stripped) or not stripped[level].isspace():
        return None
    start = len(stripped) - len(stripped[level:].lstrip())      # the first character of the text
    without_marks = stripped.rstrip("#")
    end = max(len(without_marks.rstrip()), start + 1)           # the text has at least one character
    text = stripped[start:end]
    return None if "\n" in text else (level, text)


def mark_spans(text: str):
    """The (start, end) of every mark ``[[…]]`` in ``text``, from the left and without overlap: ``[[``, at least
    one character, and the nearest ``]]`` after it on the same line. What ``re.finditer`` gives for
    ``\\[\\[(.+?)\\]\\]``; the inside of a mark is ``text[start + 2:end - 2]``. (The expression read the rest
    of the line again for every ``[[`` without a ``]]``: time with the square of the line.)

    Run time, linear in ``len(text)``: three kinds of search run, and each reads every character at most once.

    - The search for the next ``[[`` starts where the last one ended or behind it (``at`` only grows).
    - The end of the line is looked up once per line (``line_end`` is kept until a ``[[`` lies behind it).
    - The search for ``]]`` starts three characters behind a ``[[`` and stops at the end of the line. If it
      finds one, the next ``[[`` is looked for behind that mark, so no later search reads these characters. If
      it finds none, no later ``[[`` of this line has one either (it would lie in the part just read), so the
      scanner goes on at the end of the line and never reads the part again."""
    at, line_end, size = 0, -1, len(text)
    while True:
        start = text.find("[[", at)
        if start < 0:
            return
        if line_end < start:
            line_end = text.find("\n", start)
            line_end = size if line_end < 0 else line_end
        close = text.find("]]", start + 3, line_end)
        if close < 0:
            at = line_end
        else:
            yield start, close + 2
            at = close + 2


def token_spans(text: str):
    """The (start, end) of every token of running text that is taken out before the text is escaped: a mark
    ``[[…]]`` (as ``mark_spans``), a link ``[label](target)`` (a label of at least one character without ``]``
    and line break, a target of at least one character without ``)`` and white space) and a code span
    `` `…` `` (at least one character, no backtick and no line break inside). From the left, without overlap;
    where a mark and a link could begin at the same ``[``, the mark counts, and if there is none the link (its
    label then begins with ``[``). What ``re.finditer`` gives for
    ``\\[\\[.+?\\]\\]|\\[[^\\]\\n]+\\]\\([^)\\s]+\\)|`[^`\\n]+```, the expression of the report and of the
    article export. (For every ``[`` it read on to the end of the line or of the text again: time with the
    square of the input.)

    The parts of a token end at the first character of a kind (``]]``; ``]`` or line break; ``)`` or white
    space; backtick or line break), so there is exactly one way to read a token at a position and nothing to
    try again.

    Run time, linear in ``len(text)``: six kinds of search run, and each reads every character at most once
    (the single character at which a search stops may be read once more by the next search of the same kind).

    - The search for the next ``[`` or backtick starts behind the last start or behind the last token (``at``
      only grows).
    - The end of the line: once per line, as in ``mark_spans``.
    - ``]]`` of a mark: as in ``mark_spans``; after a search without a find no mark is tried before the end of
      that line (``no_mark_before``).
    - The end of a label (the first ``]`` or line break behind a ``[``) is the same character for every ``[``
      between the ``[`` it was looked up for and that character. It is kept (``label_from``, ``label_end``),
      and looked up again only for a ``[`` behind it, in characters not yet read by this search.
    - The end of a target is looked up behind ``](`` . If it gives a link, the scanner goes on behind the link.
      If the target runs into white space or the end of the text, every later target that begins before that
      place runs into it too and is not looked up (``no_target_before``). If the target is empty, one character
      was read, and the same ``](`` is not read again (``no_link_at``). So a later search begins behind the
      characters an earlier one read.
    - The end of a code span is looked up behind a backtick. If it gives a code span, the scanner goes on
      behind it. If it runs into a line break or the end of the text, there is no backtick in the part read,
      so no later search of this kind begins in it. If the next character already ends it, one character was
      read."""
    size = len(text)
    at, line_end = 0, -1
    no_mark_before = -1
    label_from, label_end = 0, -1
    no_link_at, no_target_before = -1, -1
    while True:
        opening = _TOKEN_START.search(text, at)
        if opening is None:
            return
        start = opening.start()
        at = start + 1                                   # where the scanner goes on if no token begins here
        if text[start] == "`":
            found = _CODE_END.search(text, start + 1)
            end = found.start() if found else size
            if start + 1 < end < size and text[end] == "`":
                yield start, end + 1
                at = end + 1
            continue
        if line_end < start:
            line_end = text.find("\n", start)
            line_end = size if line_end < 0 else line_end
        if start >= no_mark_before and text.startswith("[[", start):
            close = text.find("]]", start + 3, line_end)
            if close >= 0:
                yield start, close + 2
                at = close + 2
                continue
            no_mark_before = line_end
        if not label_from <= start < label_end:
            found = _LABEL_END.search(text, start + 1)
            label_from, label_end = start, found.start() if found else size
        if start + 1 < label_end and label_end != no_link_at and no_target_before < label_end + 2 \
                and text.startswith("](", label_end):
            found = _URL_END.search(text, label_end + 2)
            end = found.start() if found else size
            closed = end < size and text[end] == ")"
            if closed and label_end + 2 < end:
                yield start, end + 1
                at = end + 1
                continue
            no_link_at = label_end
            if not closed:
                no_target_before = end


def token_kind(token: str) -> str:
    """What a token of ``token_spans`` is: ``"mark"`` (``[[…]]``), ``"code"`` (`` `…` ``) or ``"link"``. Decided by
    how the token ends, as ``token_spans`` made it: a mark ends with ``]]``, a link with ``)``. A link whose label
    begins with ``[`` (``[[A1 Text [Quelle](…)``, an unclosed mark before a link) is a link, never a mark (#201)."""
    if token.startswith("`"):
        return "code"
    return "mark" if token.startswith("[[") and token.endswith("]]") else "link"


def replace_tokens(text: str, replacement) -> str:
    """``text`` with every token of ``token_spans`` replaced by ``replacement(token)``; what ``re.sub`` gave
    for the expression named there with a function of the match's text. Linear in the text and the
    replacements: every part of the text is copied once."""
    out, last = [], 0
    for start, end in token_spans(text):
        out += [text[last:start], replacement(text[start:end])]
        last = end
    out.append(text[last:])
    return "".join(out)


def emphasis(text: str) -> str:
    """``text`` with every ``*…*`` as ``<em>…</em>``: from the left, each opening star with the nearest closing
    star at least one character after it on the same line. An opening star has no ``*`` or word character
    before it and no white space or ``*`` after it; a closing star no white space or ``*`` before it and no
    ``*`` or word character after it. What ``re.sub`` gives for
    ``(?<![*\\w])\\*(?![\\s*])(.+?)(?<![\\s*])\\*(?![*\\w])``, in one pass (that expression read the rest of the
    line again for every opening star without a closing one)."""
    closings = [found.start() for found in _CLOSING.finditer(text)]
    out, last, at, line_end = [], 0, 0, -1
    for opening in _OPENING.finditer(text):
        start = opening.start()
        if start < last:                             # inside the emphasis before it, or its closing star
            continue
        while at < len(closings) and closings[at] < start + 2:
            at += 1
        if at == len(closings):
            break
        if line_end < start:
            line_end = text.find("\n", start)
            line_end = len(text) if line_end < 0 else line_end
        end = closings[at]
        if end > line_end:                           # an emphasis does not cross a line break
            continue
        out += [text[last:start], "<em>", text[start + 1:end], "</em>"]
        last = end + 1
    out.append(text[last:])
    return "".join(out)


def markdown_blocks(lines: list[str], first: int) -> list:
    """The Markdown blocks of ``lines`` (``first`` is the line number of the first line): headings
    ("h", level, text, line), paragraphs ("p", text, line), lists ("ul"|"ol", items, line), tables
    ("table", header, rows, line), block quotes ("quote", text, line) and rules ("hr", line).

    The reader ends for every input: every pass of this loop moves past at least one line. The rules
    (``_block_at``) each take the line they are asked about; should one ever return without having moved on,
    the pass does not repeat it: the line is taken as a paragraph of its own (an empty line as nothing) and the
    reader goes on behind it. So a rule added later cannot make the reader run without end. Each line is read by
    one pass, and by the inner loop of at most one rule, so the time and the size of the blocks grow with the
    input and no faster."""
    blocks, i = [], 0
    while i < len(lines):
        block, after = _block_at(lines, i, first)
        if after <= i:                                   # the invariant: no pass without progress
            stripped = lines[i].strip()
            block, after = (("p", stripped, first + i) if stripped else None), i + 1
        if block is not None:
            blocks.append(block)
        i = after
    return blocks


def _block_at(lines: list[str], i: int, first: int) -> tuple[tuple | None, int]:
    """(the block that begins at line ``i``, or None for an empty line; the index of the first line behind it).
    Every rule takes line ``i`` itself, and each of its loops takes one more line per pass or stops."""
    line, number = lines[i], first + i
    stripped = line.strip()
    if not stripped:
        return None, i + 1
    if heading := _heading(stripped):
        return ("h", *heading, number), i + 1
    if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
        return ("hr", number), i + 1
    if stripped.startswith("|") and i + 1 < len(lines) and _TABLE_RULE.fullmatch(lines[i + 1].strip()) \
            and "-" in lines[i + 1]:
        header = _cells(stripped)
        rows, i = [], i + 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            rows.append((_cells(lines[i]), first + i))
            i += 1
        return ("table", header, rows, number), i
    if stripped.startswith(">"):
        quoted = [stripped[1:].strip()]
        i += 1
        while i < len(lines) and lines[i].strip().startswith(">"):
            quoted.append(lines[i].strip()[1:].strip())
            i += 1
        return ("quote", " ".join(quoted), number), i
    if _ITEM.match(line) and not line.startswith("    "):
        return _list_at(lines, i, first)
    paragraph = [stripped]
    i += 1
    while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|>|\|)", lines[i].strip()) \
            and not _interrupts(lines[i]):
        paragraph.append(lines[i].strip())
        i += 1
    return ("p", " ".join(paragraph), number), i


def _list_at(lines: list[str], i: int, first: int) -> tuple[tuple, int]:
    """(the list that begins with the item in line ``i``, the index of the first line behind it). An item is
    [text, line, sub-items], a sub-item [text, line]; there is one level of sub-items.

    **The line that begins the list is its first item, whatever its indent.** Before, an item counted as an item
    of the list only with an indent of less than two characters, and as a sub-item of the item before it
    otherwise. A first item indented by two or three characters (``"  - a"``, ``"   1. a"``; more exactly: by
    two or more characters that are not four spaces) was neither: the list took no line, and the reader
    repeated it without end. What such a line is follows from the reader's own neighbouring cases and from
    CommonMark:

    - an item indented by one character begins a list here, and one indented by four spaces is running text;
      CommonMark draws the same line (an indent of up to three spaces still begins a list item, four do not),
      so two and three belong with one;
    - an indented item is a sub-item here only **behind an item** it can belong to. A first item has none, so
      it can only be an item of the list itself.

    **What belongs to an item of the list** is measured from that item: a later item is its sub-item if it is
    indented by at least two characters more, else the next item of the list. For an item indented by less
    than two characters the bound stays what it was, an indent of two (so an item indented by one keeps a
    sub-item indented by two). Lists that begin with such an item are all the lists the reader ended for
    before, and in them every item of the list is indented by less than two: for them nothing changes. For a
    list indented as a whole (``"  - a"``, ``"  - b"``) the rule gives what the same list gives without the
    indent: two items, not an item and its sub-item.

    The loop takes line ``i`` in its first pass (it is an item, the caller looked) and one line per pass after
    that, or stops. The lines of an item are collected and joined once at the end (adding each continuation
    line to the text so far copied that text every time: time with the square of the lines of one item)."""
    ordered = bool(_ITEM.match(lines[i]).group(2))
    items, number, sub_item_from = [], first + i, 2
    while i < len(lines):
        m = _ITEM.match(lines[i])
        if m and (not items or len(m.group(1)) < sub_item_from):
            items.append([[m.group(3)], first + i, []])
            sub_item_from = 2 if len(m.group(1)) < 2 else len(m.group(1)) + 2
        elif m:
            items[-1][2].append([[m.group(3)], first + i])
        elif lines[i].strip() and items and (lines[i].startswith(" ") or lines[i].startswith("\t")):
            target = items[-1][2][-1] if items[-1][2] and len(lines[i]) - len(lines[i].lstrip()) >= 4 \
                else items[-1]
            target[0].append(lines[i].strip())
        else:
            break
        i += 1
    for item in items:
        item[0] = " ".join(item[0])
        for sub_item in item[2]:
            sub_item[0] = " ".join(sub_item[0])
    return ("ol" if ordered else "ul", items, number), i


@dataclass
class Target:
    kind: str  # "document", "quote", "provision"
    label: str
    web: str
    print: str | None
    key: str = ""
    start: int = 0
    end: int = 0


def _provision_label(chain: dict) -> str:
    """"§ 5" or "Anlage 2" of a chain of the result format, as in its latest version."""
    number = next(s for s in reversed(chain["steps"]) if s and "number" in s)["number"]
    return number if number.startswith("Anlage") else f"§ {number}"


class Marks:
    """Resolves marks against the compared documents and the Vorschrift histories of a case."""

    def __init__(self, record: dict, documents: list[dict]):
        self.docs = {d["key"]: d for d in documents}
        self.provisions = {}
        history = record.get("history") or {}
        for chain in history.get("chains", []):
            self._provision(chain, history_pages.page_name(chain["id"]), history.get("versions", []))
        for chain in (history.get("amended") or {}).get("chains", []):
            self._provision(chain, history_pages.page_name(chain["id"]), history["amended"].get("versions", []))
        self.cited: dict[str, list[tuple[int, int]]] = {}
        self.quotes: list[dict] = []
        self.count = 0

    def _provision(self, chain: dict, page: str, versions: list) -> None:
        label = chain.get("label") or _provision_label(chain)
        last = next((versions[i] for i in range(len(chain["steps"]) - 1, -1, -1)
                     if chain["steps"][i] and i < len(versions)), None)
        doc = self.docs.get(last if isinstance(last, str) else (last or {}).get("key", ""))
        self.provisions.setdefault(_key(label.replace("§", " § ")), (label, page, doc))

    def resolve(self, spec: str, where: str) -> Target:
        spec = spec.strip()
        if m := _QUOTE.match(spec):
            key, quote = m.group(1), " ".join(m.group(2).split())
            doc = self.docs.get(key)
            if doc is None:
                raise ReportError(f"{where}: unknown document {key} in [[{spec}]]")
            found = quote_pattern(quote, doc.get("representation", "")).search(doc["text"])
            if found is None:
                raise ReportError(f"{where}: quote not found verbatim in {key}: „{quote[:80]}“")
            start, end = found.span()
            page = doc["text"].count("\f", 0, start) + 1 if "\f" in doc["text"] else None
            if (key, start, end) not in {(q["key"], q["chars"][0], q["chars"][1]) for q in self.quotes}:
                self.cited.setdefault(key, []).append((start, end))
                self.quotes.append({"key": key, "sha256": doc["sha256"], "chars": [start, end],
                                    "byte_start": reuse.byte_offset(doc["text"], start),
                                    "byte_end": reuse.byte_offset(doc["text"], end),
                                    "representation": doc.get("representation"), "page": page, "text": quote})
            return Target("quote", f"„{quote}“", f"{pages._text_name(key)}#c{start}", _official(doc, page), key, start, end)
        if spec in self.docs:
            doc = self.docs[spec]
            return Target("document", spec, pages._text_name(spec), _official(doc), spec)
        found = self.provisions.get(_key(spec.replace("§", " § ")))
        if found:
            label, page, doc = found
            return Target("provision", label, page, _official(doc) if doc else None)
        known = ", ".join(sorted(self.docs)[:6]) + " …"
        raise ReportError(f"{where}: unknown mark [[{spec}]] (documents like {known}, Vorschriften like "
                          f"{next(iter(self.provisions.values()), ('MinStG § 87',))[0]})")


def _official(doc: dict | None, page: int | None = None) -> str | None:
    url = (doc or {}).get("link")
    if not url or not url.startswith(("https://", "http://")):
        return None
    if page and url.lower().split("?")[0].endswith(".pdf"):
        url = f"{url}#page={page}"
    return url


class Renderer:
    def __init__(self, report: Report, marks: Marks, mode: str, count: bool = False):
        self.report, self.marks, self.mode, self.count = report, marks, mode, count

    def inline(self, text: str, line: int) -> str:
        stash = []

        def keep(token):
            stash.append(self._token(token, line))
            return f"\x00{len(stash) - 1}\x00"

        escaped = html.escape(replace_tokens(text, keep), quote=False)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        escaped = emphasis(escaped)
        return re.sub(r"\x00(\d+)\x00", lambda m: stash[int(m.group(1))], escaped)

    def _token(self, token: str, line: int) -> str:
        where = f"{self.report.source}, line {line}"
        if token_kind(token) == "mark":
            spec, _, shown = token[2:-2].partition("|")
            target = self.marks.resolve(spec, where)
            self.marks.count += self.count
            label = shown.strip() or target.label
            href = target.web if self.mode == "web" else target.print
            return f'<a href="{html.escape(href)}">{html.escape(label)}</a>' if href else html.escape(label)
        if token.startswith("`"):
            return f"<code>{html.escape(token[1:-1])}</code>"
        label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", token).groups()
        if url.startswith(("https://", "http://")) or (self.mode == "web" and _LOCAL_PAGE.match(url)):
            return f'<a href="{html.escape(url)}">{self.inline(label, line)}</a>'
        if _LOCAL_PAGE.match(url):
            return self.inline(label, line)
        raise ReportError(f"{where}: link target not allowed: {url} (http(s) or a page of the package)")

    def body(self) -> tuple[str, list]:
        out, toc, ids = [], [], set()
        for block in self.report.blocks:
            kind = block[0]
            if kind == "h":
                level, text, line = block[1], block[2], block[3]
                content = self.inline(text, line)
                plain = re.sub(r"<[^>]+>", "", content)
                anchor = re.sub(r"[^\w]+", "-", html.unescape(plain).lower()).strip("-") or "abschnitt"
                while anchor in ids:
                    anchor += "-1"
                ids.add(anchor)
                if level in (2, 3):
                    toc.append((level, anchor, plain))
                out.append(f'<h{max(level, 2)} id="{anchor}">{content}</h{max(level, 2)}>')
            elif kind == "p":
                out.append(f"<p>{self.inline(block[1], block[2])}</p>")
            elif kind == "hr":
                out.append("<hr>")
            elif kind == "quote":
                out.append(f"<blockquote><p>{self.inline(block[1], block[2])}</p></blockquote>")
            elif kind in ("ul", "ol"):
                items = []
                for text, line, children in block[1]:
                    sub = "".join(f"<li>{self.inline(t, n)}</li>" for t, n in children)
                    items.append(f"<li>{self.inline(text, line)}{f'<ul>{sub}</ul>' if sub else ''}</li>")
                out.append(f"<{kind}>{''.join(items)}</{kind}>")
            elif kind == "table":
                header, rows, line = block[1], block[2], block[3]
                head = "".join(f"<th>{self.inline(c, line)}</th>" for c in header)
                body = "".join("<tr>" + "".join(f"<td>{self.inline(c, n)}</td>" for c in cells) + "</tr>"
                               for cells, n in rows)
                out.append(f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>')
        return "".join(out), toc


def check(report: Report, marks: Marks) -> None:
    """Resolve every mark once (strict); collects the quoted ranges in ``marks``."""
    marks.count = 0
    Renderer(report, marks, "web", count=True).body()


def reviewed(facts: dict) -> bool:
    """Whether the facts name a person who checked the report (not "noch nicht geprüft …")."""
    value = " ".join(str(facts.get("Geprüft durch", "")).split()).lower()
    return bool(value) and not value.startswith(("noch nicht", "nicht ", "ungeprüft", "-", "–"))


def quote_check_note(facts: dict) -> str:
    """What the machine check of quotes covers, and who judged the content (or that nobody has)."""
    content = (f"Ob ein Zitat die Aussage trägt und ob die Einordnungen stimmen, hat {facts['Geprüft durch']} "
               "beurteilt; das ist kein Beleg für eine Ursache." if reviewed(facts) else
               "Ob ein Zitat die Aussage inhaltlich trägt und ob die Einordnungen stimmen, ist davon getrennt zu "
               "beurteilen und noch nicht geprüft; auch dann zeigt der Bericht keine Ursache.")
    return ("Jedes markierte Zitat ist beim Bau maschinell gegen den gespeicherten Text des Originals geprüft: "
            "Es steht dort wörtlich. Zitate ohne Markierung und Aussagen ohne Zitat sind nicht maschinell geprüft. "
            + content)


def page(report: Report, marks: Marks, *, mode: str, nav: str, closing: str, appendix: str = "") -> str:
    """The report as one HTML page: title, the box on how it was made, contents, the text, the
    generated section on how it was made, and (print) sources and release."""
    e = pages._e
    body, toc = Renderer(report, marks, mode).body()
    facts = report.meta
    box = (f'<div class="note"><p><strong>Erstellt von</strong> {e(facts["Autorin"])} · <strong>Stand</strong> '
           f'{e(facts["Stand"])}<br><strong>Hilfsmittel:</strong> {e(facts["Hilfsmittel"])}<br>'
           f'<strong>Geprüft durch:</strong> {e(facts["Geprüft durch"])}</p><p>{e(quote_check_note(facts))}</p></div>')
    items, open_sub = [], False
    for level, anchor, text in toc + [(2, "wie-dieser-bericht-entstanden-ist", "Wie dieser Bericht entstanden ist")] \
            + ([(2, "quellen", "Quellen"), (2, "freigabe", "Freigabe")] if appendix else []):
        if level == 3 and not open_sub:
            items.append("<ol>")
            open_sub = True
        elif level == 2 and open_sub:
            items.append("</ol>")
            open_sub = False
        items.append(f'<li><a href="#{anchor}">{e(text)}</a></li>')
    if open_sub:
        items.append("</ol>")
    contents = f'<nav class="toc"><h2>Inhalt</h2><ol>{"".join(items)}</ol></nav>'
    html_body = (nav + f'<div class="report"><h1>{e(report.title)}</h1>{box}{contents}{body}'
                 f'<h2 id="wie-dieser-bericht-entstanden-ist">Wie dieser Bericht entstanden ist</h2>{closing}'
                 f"{appendix}</div>")
    return pages._page(report.title, html_body).replace("</style>", REPORT_STYLE + "</style>", 1)


def find_chrome() -> str | None:
    for candidate in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                      "/Applications/Chromium.app/Contents/MacOS/Chromium"):
        if Path(candidate).exists():
            return candidate
    return next((found for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
                 if (found := shutil.which(name))), None)


CHROME_FLAGS = (
    "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
    "--disable-extensions", "--disable-component-update", "--disable-sync", "--disable-breakpad",
    # A report page is a local file. What it names on the network (an image, a font, a style sheet) is not
    # fetched: every request of the page is pointed at a port of this machine that ``print_pdf`` holds and
    # does not listen on (``--proxy-server``, added there). This is a setting of the browser, examined on one
    # version (Anhang D); it is no enforced network isolation.
    "--proxy-bypass-list=<-loopback>",
    "--no-pdf-header-footer", "--generate-pdf-document-outline")


def print_pdf(page_path: Path, pdf_path: Path, chrome: str | None = None, timeout: int = 180, *,
              scratch: Path) -> bool:
    """Print ``page_path`` to ``pdf_path`` with Chrome in headless mode (V1). False if no
    Chrome is installed or it did not produce a PDF.

    ``scratch``: a directory of the staging the page is made in (never the system's temporary directory, and
    not part of what goes out). Chrome keeps the page in its profile (history, session), so the profile, the
    disk cache, the place for crash data and Chrome's temporary files all lie there and are removed with the
    staging, also when Chrome fails or is stopped. Chrome puts a socket into its temporary directory, whose
    path must be short; so that directory is reached through a link with a short name (``/tmp/oi-…``), which
    holds nothing itself and is removed here.

    **Where the page's requests go:** to a port on the loopback address that this call binds and never
    listens on, for as long as Chrome runs. A connection to it is refused, and no other process can listen
    there meanwhile. (A fixed port, as until the final review, is closed only if nothing happens to listen
    on it; whoever did received the addresses the page names.) This directs what Chrome sends as requests of
    the page, if Chrome honours the setting; it does not prevent Chrome or the system from using the network.

    **Whose link it is:** only a link this call made itself is removed, and only while it still points where
    this call pointed it. A name that is taken is left as it is and another one is drawn (three attempts;
    without a link of its own Chrome is not started). An error while the link is removed changes nothing of
    the result. If this process is killed, nobody removes the link: it stays in ``/tmp``, points into the
    staging (which ``sweep`` removes later) and holds nothing."""
    chrome = chrome or find_chrome()
    if not chrome:
        return False
    scratch = Path(scratch)
    profile, temporary = scratch / "profil", scratch / "tmp"
    link = holder = None
    try:
        holder = socket.socket(socket.AF_INET, socket.SOCK_STREAM)    # bound, never listening: refuses, and is ours
        holder.bind(("127.0.0.1", 0))
        nowhere = f"--proxy-server=http://127.0.0.1:{holder.getsockname()[1]}"
        for directory in (profile, temporary):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        environment = {**os.environ, "XDG_CONFIG_HOME": str(scratch / "xdg-config"),
                       "XDG_CACHE_HOME": str(scratch / "xdg-cache")}
        target = str(temporary.resolve())
        if Path("/tmp").is_dir():
            for _ in range(3):
                candidate = Path("/tmp") / f"oi-{secrets.token_hex(8)}"
                try:
                    os.symlink(target, candidate)                 # fails if the name exists: that one is not ours
                except FileExistsError:
                    continue
                link = candidate                                  # made here, and only now known as ours
                break
            if link is None:
                return False
            environment["TMPDIR"] = str(link)
        subprocess.run([chrome, *CHROME_FLAGS, nowhere, f"--user-data-dir={profile}", f"--disk-cache-dir={scratch / 'cache'}",
                        f"--crash-dumps-dir={scratch / 'crash'}", f"--print-to-pdf={pdf_path}",
                        Path(page_path).resolve().as_uri()],
                       capture_output=True, timeout=timeout, check=False, env=environment)
    except (OSError, subprocess.TimeoutExpired):
        return False
    finally:
        if holder is not None:
            holder.close()
        if link is not None:
            try:
                if os.readlink(link) == target:                   # still the link made here
                    os.unlink(link)
            except OSError:
                pass                                              # left behind: it holds nothing
    return pdf_path.exists() and pdf_path.read_bytes()[:4] == b"%PDF"

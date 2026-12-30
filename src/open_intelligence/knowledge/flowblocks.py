"""The simple Markdown of a flowing text in its parts: one reading for the pages of the Redaktion
(``redaktion.orders.as_html``) and for the package that goes to the public site (``knowledge.flowexport``), so what a
person read when she released the text is what goes out.

Headings, lists, numbered lists, block quotes, tables, pictures of the folder beside the store, bold and italics;
everything else is the characters it is. Pure functions on text."""

from __future__ import annotations

from dataclasses import dataclass
import re

from open_intelligence.knowledge.flowown import PICTURE

LINK = re.compile(r"\[([^\[\]\n]+)\]\((https?://[^\s()<>\"]+)\)")      # the script of the editor reads it the same way
BOLD, BOLD_END, ITALIC, ITALIC_END = "\ue000", "\ue001", "\ue002", "\ue003"     # private characters, in no text


@dataclass(frozen=True)
class Block:
    """``kind``: heading, text, list, numbers, quote, table or picture. ``lines``: its words (a table: none).
    ``level`` of a heading, ``values`` of the numbers of a list, ``rows`` of a table (``head``: the first one names the
    columns), ``name`` of the file of a picture."""
    kind: str
    lines: tuple[str, ...] = ()
    level: int = 0
    values: tuple[int, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    head: bool = False
    name: str = ""


def _table(lines: list[str]) -> Block:
    rows = [tuple(cell.strip() for cell in line.strip().strip("|").split("|")) for line in lines]
    head = len(rows) > 1 and all(re.fullmatch(r":?-+:?", cell) for cell in rows[1])
    return Block("table", rows=tuple(row for at, row in enumerate(rows) if not (head and at == 1)), head=head)


def blocks(text: str) -> list[Block]:
    out, lines, kind, values, table = [], [], None, [], []

    def close():
        nonlocal lines, kind, values
        if lines:
            out.append(Block(kind, tuple(lines), values=tuple(values)))
        lines, kind, values = [], None, []
    for line in [*text.split("\n"), ""]:
        if line.strip().startswith("|"):
            close()
            table.append(line)
            continue
        if table:
            out.append(_table(table))
            table = []
        if picture := PICTURE.fullmatch(line.strip()):
            close()
            out.append(Block("picture", (picture[1],), name=picture[2]))
            continue
        heading = re.match(r"(#{1,6})\s+(.*)", line)
        if heading:
            close()
            out.append(Block("heading", (heading[2],), level=len(heading[1])))
            continue
        stripped = line.strip()
        now = None if not stripped else "list" if re.match(r"[-*] ", stripped) else \
            "numbers" if (number := re.match(r"(\d{1,9})[.)] ", stripped)) else \
            "quote" if stripped.startswith(">") else "text"
        if now == "numbers" and kind in ("text", "list") and int(number[1]) != 1:
            now = "text"        # "… am" / "25. Juni 2026 …" is one sentence, as the reader of the text takes it
        if now != kind and not (kind in ("list", "numbers") and now == "text"):
            close()
        if now:
            if now == "numbers":
                values.append(int(number[1]))
            kind = kind or now
            if now == "text" and kind in ("list", "numbers"):
                lines[-1] += " " + stripped
            else:
                lines.append(stripped[1:].strip() if now in ("list", "quote") else
                             stripped[number.end():].strip() if now == "numbers" else stripped)
    close()
    return out


def emphasis(text: str) -> str:
    """``text`` with the four private characters where bold and italics begin and end."""
    text = re.sub(f"[{BOLD}{BOLD_END}{ITALIC}{ITALIC_END}]", "", text)
    text = re.sub(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*", rf"{BOLD}{ITALIC}\1{ITALIC_END}{BOLD_END}", text)
    text = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", rf"{BOLD}\1{BOLD_END}", text)
    return re.sub(r"(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])", rf"{ITALIC}\1{ITALIC_END}", text)


def linked(text: str) -> list[tuple[str, str | None]]:
    """``text`` in pieces: (words, the address they lead to or None)."""
    found, at = [], 0
    for link in LINK.finditer(text):
        found += [(text[at:link.start()], None), (link[1], link[2])]
        at = link.end()
    return [piece for piece in [*found, (text[at:], None)] if piece[0]]


def runs(text: str) -> list[tuple[str, bool, bool]]:
    """``text`` in pieces: (words, bold, italic)."""
    found, bold, italic = [], False, False
    for piece in re.split(f"([{BOLD}{BOLD_END}{ITALIC}{ITALIC_END}])", emphasis(text)):
        if piece in (BOLD, BOLD_END):
            bold = piece == BOLD
        elif piece in (ITALIC, ITALIC_END):
            italic = piece == ITALIC
        elif piece:
            found.append((piece, bold, italic))
    return found

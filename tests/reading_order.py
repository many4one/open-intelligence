"""Whether the blocks of an extraction carry the text of the pages completely, once, in reading order and on
the page they name. Used by the real Docling tests; its own tests (``test_reading_order.py``) run everywhere.

The page text comes from a second reader (``pdftotext -raw``). Both texts are compared without white space,
hyphens, dashes and quotation marks (``squeeze``), because the readers join lines and replace typographic
characters differently. The comparison walks through the page text with one cursor: every block must begin
exactly where the block before it ended. So it sees what a comparison of the sorted characters cannot:
passages in a different order, a passage twice, a passage missing, and a block on another page than it names.
"""

import re


def squeeze(text: str) -> str:
    return re.sub(r"[\s­\-‐-―−\"'‘-‟]", "", text)


def pieces(block) -> list[str]:
    """The texts of a block in the order they are read: the cells of a table row by row, else its text."""
    return [cell for row in block.rows for cell in row if cell] if block.rows else [block.text]


def reading_faults(blocks, pages: list[str], running_heads: dict[int, str] | None = None) -> list[str]:
    """Every deviation of ``blocks`` from the text of ``pages`` (one string per page, in order), as sentences;
    empty when the blocks carry that text completely, once, in order and on their pages.

    ``running_heads``: page number -> text of the running head on that page, which the extraction leaves out
    on purpose. A block names the page it begins on; a paragraph may end on the next page."""
    expected, starts = "", []
    for number, page in enumerate(pages, 1):
        text = squeeze(page)
        head = squeeze((running_heads or {}).get(number, ""))
        if head:
            if head not in text:
                return [f"page {number}: the running head {head!r} is not on the page"]
            text = text.replace(head, "", 1)
        starts.append(len(expected))
        expected += text
    faults, cursor = [], 0

    def page_at(offset: int) -> int:
        return max((n for n, start in enumerate(starts, 1) if start <= offset), default=1)

    for index, block in enumerate(blocks):
        for position, piece in enumerate(pieces(block)):
            text = squeeze(piece)
            if not text:
                continue
            where = f"block {index} ({piece[:50]!r})"
            if not expected.startswith(text, cursor):
                later = expected.find(text, cursor)
                if later > cursor:
                    faults.append(f"{where}: text of the page is missing before it: "
                                  f"{expected[cursor:later][:80]!r}")
                    cursor = later
                elif expected.find(text) >= 0:
                    faults.append(f"{where}: stands a second time or out of order (its text lies before the "
                                  "place reached)")
                    continue
                else:
                    faults.append(f"{where}: is not in the text of the pages")
                    continue
            if position == 0 and page_at(cursor) != block.page:
                faults.append(f"{where}: names page {block.page}, begins on page {page_at(cursor)}")
            cursor += len(text)
    if cursor < len(expected):
        faults.append(f"text of the pages is missing at the end: {expected[cursor:][:80]!r}")
    return faults


def carried_in_order(parts: list[str], whole: str) -> list[str]:
    """Faults when ``parts`` do not stand in ``whole`` one after the other, each once (both squeezed); text of
    ``whole`` between two parts is allowed (a chunk may repeat a table head)."""
    faults, cursor = [], 0
    for part in parts:
        text = squeeze(part)
        found = whole.find(text, cursor)
        if found < 0:
            faults.append(f"{part[:50]!r}: " + ("out of order or twice" if text in whole else "missing"))
            continue
        cursor = found + len(text)
    return faults

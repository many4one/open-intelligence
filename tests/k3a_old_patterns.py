"""The code that the sub-package „B-20 and markdown_blocks“ of K3a (#198) replaced, kept **only** as the reference
of the comparisons in ``test_k3a_mark_comparison.py`` and ``test_k3a_markdown_blocks.py``.

Never call anything of this in the pytest process: the expressions take time with the square of their input, and
``markdown_blocks_before`` never ends for a list whose first item is indented by two or more characters (it then
takes memory without bound). The tests run it in child processes under hard limits (``k3a_limits``); the block
reader additionally only on a ``Counted`` list of lines, which ends it after a fixed number of line reads.

Verbatim from commit 37cc439: the five expressions (``knowledge/marks.py:25``, ``cases/report.py:50`` and its
twin ``knowledge/export.py:62``, ``knowledge/articles.py:76-81``) and the body of ``cases.report.markdown_blocks``
(only its name is changed). The helpers the block reader calls (``_heading``, ``_cells``, ``_interrupts``,
``_ITEM``, ``_TABLE_RULE``) are the product's, which the sub-package did not change.
"""

import re

from open_intelligence.cases.report import _ITEM, _TABLE_RULE, _cells, _heading, _interrupts

MARK = re.compile(r"\[\[(.+?)\]\]")
TOKEN = re.compile(r"\[\[.+?\]\]|\[[^\]\n]+\]\([^)\s]+\)|`[^`\n]+`")
CLAIM_MARK = re.compile(r"\[\[A(\d+)(?:\|[^\]]*)?\]\]")
SHARE_MARK = re.compile(r"\[\[G:([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})(?:\|[^\]]*)?\]\]")
ANY_SHARE_MARK = re.compile(r"\[\[G:[^\]]*\]\]")


class Endless(Exception):
    """``markdown_blocks_before`` read lines more often than any run that ends does."""


class Counted(list):
    """Lines that end the old block reader: every pass of each of its loops reads a line (``lines[i]``), and a
    run that ends reads each line a bounded number of times (fewer than twenty: the conditions of one pass of
    the outer and of one inner loop). After fifty reads per line (and fifty more) the run is one that never ends."""

    def __init__(self, lines):
        super().__init__(lines)
        self.left = 50 * len(self) + 50

    def __getitem__(self, index):
        self.left -= 1
        if self.left < 0:
            raise Endless
        return super().__getitem__(index)


def markdown_blocks_before(lines: list[str], first: int) -> list:
    """The Markdown blocks of ``lines`` (``first`` is the line number of the first line): headings
    ("h", level, text, line), paragraphs ("p", text, line), lists ("ul"|"ol", items, line), tables
    ("table", header, rows, line), block quotes ("quote", text, line) and rules ("hr", line)."""
    blocks, i = [], 0
    while i < len(lines):
        line, number = lines[i], first + i
        stripped = line.strip()
        if not stripped:
            i += 1
        elif heading := _heading(stripped):
            blocks.append(("h", *heading, number))
            i += 1
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            blocks.append(("hr", number))
            i += 1
        elif stripped.startswith("|") and i + 1 < len(lines) and _TABLE_RULE.fullmatch(lines[i + 1].strip()) \
                and "-" in lines[i + 1]:
            header = _cells(stripped)
            rows, i = [], i + 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append((_cells(lines[i]), first + i))
                i += 1
            blocks.append(("table", header, rows, number))
        elif stripped.startswith(">"):
            quoted = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(lines[i].strip()[1:].strip())
                i += 1
            blocks.append(("quote", " ".join(quoted), number))
        elif _ITEM.match(line) and not line.startswith("    "):
            ordered = bool(_ITEM.match(line).group(2))
            items = []
            while i < len(lines):
                m = _ITEM.match(lines[i])
                if m and len(m.group(1)) < 2:
                    items.append([m.group(3), first + i, []])
                elif m and items:
                    items[-1][2].append([m.group(3), first + i])
                elif lines[i].strip() and items and (lines[i].startswith(" ") or lines[i].startswith("\t")):
                    target = items[-1][2][-1] if items[-1][2] and len(lines[i]) - len(lines[i].lstrip()) >= 4 \
                        else items[-1]
                    target[0] += " " + lines[i].strip()
                else:
                    break
                i += 1
            blocks.append(("ol" if ordered else "ul", items, number))
        else:
            paragraph = [stripped]
            i += 1
            while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,4}\s|>|\|)", lines[i].strip()) \
                    and not _interrupts(lines[i]):
                paragraph.append(lines[i].strip())
                i += 1
            blocks.append(("p", " ".join(paragraph), number))
    return blocks

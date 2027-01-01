"""How many printed pages a book will have, before anybody has typeset it (ADR-082, addendum „Handing out a book“).

An estimate and no more: denkgut.eu sets the book and counts the pages. It follows the measures of its typesetting (sizes, margins, line
spacing of 1.1.2027) and counts characters to a line; the widths of a character were fitted to chapters typeset there. Every chapter
and the list of sources begin on a right-hand page, so a chapter takes an even number of pages. Footnotes stand at the foot of its pages; they
were not typeset there yet, so their room is worked out from the size of their letters alone.

Pure functions: text in, numbers out."""

from __future__ import annotations

from dataclasses import dataclass
import math

from open_intelligence.knowledge import flowown
from open_intelligence.knowledge.citations import printed as printed_text
from open_intelligence.knowledge.flowblocks import blocks

MIN_PAGES, MAX_PAGES = 36, 900      # a paperback begins at 36
SHEETS = (4, 6)                     # a printed book has a number of pages that one of these divides; else empty ones are added
FRONT, LAST = 6, 1                  # half title, title, imprint and contents; the page that closes the book
_MM = 72 / 25.4


@dataclass(frozen=True)
class Format:
    name: str
    size: str
    width: float                    # of the printed area, in points
    height: float


FORMATS = {"sachbuch": Format("Sachbuch", "13,5 × 20,5 cm", 100 * _MM, 165 * _MM),
           "taschenbuch": Format("Taschenbuch", "12,5 × 19 cm", 93 * _MM, 152 * _MM)}
_TEXT, _SMALL, _FOOT = 5.35, 4.35, 4.1      # the width of a character: of the text, of tables and the list of sources, of footnotes
RULE = 14                           # the line above the footnotes of a page and the room around it


def _lines(length: int, width: float, character: float) -> int:
    return max(1, math.ceil(length * character / width))


def _plain(text: str) -> str:
    return flowown.NOTE.sub("", text).replace("**", "").replace("*", "")


def _table(rows: list[list[str]], width: float) -> float:
    cells = [[len(_plain(cell)) for cell in row] for row in rows]
    columns = max(map(len, cells))
    wide = [max(6.0, math.sqrt(sum(row[at] for row in cells if at < len(row)) / len(cells) * max(row[at] for row in cells if at < len(row))))
            for at in range(columns)]
    share = [width * one / sum(wide) for one in wide]
    return 30 + sum(6 + 11.6 * max(_lines(n, max(share[at] - 5, 20), _SMALL) for at, n in enumerate(row)) for row in cells)


def height(body: str, form: Format, quotes: dict[int, str] | None = None) -> tuple[float, float]:
    """(the height of a chapter in points, the part of it that is running text)."""
    text = printed_text(body)
    whole, prose, first = 51 + 31, 0.0, True              # the space above and the ring with the number
    for block in blocks(text):
        words = " ".join(block.lines or ())
        if block.kind == "heading":
            size = {1: (11.0, 27, 26), 2: (6.2, 17, 28)}.get(block.level, (5.3, 15, 18))
            whole += size[2] + size[1] * _lines(len(_plain(words)), form.width, size[0])
        elif block.kind == "picture":
            whole += 30 + 0.45 * form.height
        elif block.kind == "table":
            whole += _table([list(row) for row in block.rows], form.width)
        elif block.kind in ("list", "numbers"):
            part = 15 + sum(2 + 15 * _lines(len(_plain(line)), form.width - 20, _TEXT) for line in block.lines)
            whole, prose = whole + part, prose + part
        elif block.kind == "quote":
            shown = [(quotes or {}).get(int(found[1]), "x" * 250) if (found := flowown.CLAIM.search(line)) else line for line in block.lines]
            whole += 15 + sum(15 * _lines(len(_plain(line)), form.width - 28, _TEXT) for line in shown)
        else:
            part = 15 * _lines(len(_plain(words)), form.width, _TEXT) + (20 if first else 0)
            whole, prose, first = whole + part, prose + part, False
    return whole, prose


def pages(points: float, form: Format) -> int:
    return max(1, math.ceil(points / (form.height * FILLED)))


FILLED = 0.93                       # lines kept together leave a little room at the foot of a page


def even(number: int) -> int:
    return number + number % 2


def small_print(lines: list[str], form: Format) -> int:
    """The pages of the list of sources."""
    return pages(40 + sum(2.6 + 11.8 * _lines(len(line), form.width - 20, _SMALL) for line in lines), form) if lines else 0


def printed(number: int) -> int:
    """With the empty pages a press adds."""
    while number % SHEETS[0] and number % SHEETS[1]:
        number += 1
    return max(number, MIN_PAGES)


def measured(body: str, form: Format, quotes: dict[int, str] | None = None, feet: list[str] = ()) -> dict:
    """{punkte (with its footnotes ``feet``), laufend (the part that is running text), zeichen (its characters, without the numbers of notes)} of a chapter."""
    whole, prose = height(body, form, quotes)
    whole += sum(1 + 11 * _lines(len(one), form.width - 14, _FOOT) for one in feet)
    whole += RULE * min(len(feet), pages(whole, form))
    text = printed_text(body)
    signs = sum(len(_plain(" ".join(one.lines))) for one in blocks(text) if one.kind in ("text", "list", "numbers") and one.lines)
    return {"punkte": whole, "laufend": prose, "zeichen": signs}


KEPT = 0.4                          # so much of the running text has to stay, or the chapter is another one
ROUNDED = 100
SPARE = 0.97                        # a little less than the pages hold, for the estimate is one


def plan(chapters: list[dict], small: list[int], wanted: int | None, form: Format) -> dict:
    """What the book has now and how each chapter gets to ``wanted`` pages. ``chapters``: {id, seiten ("" or the pages a person gave it),
    and for one with a text ``measured``}; ``small``: the pages of the list of sources.

    The longest compared with what it has now is shortened first, two pages at a time, and none below what its tables, pictures and
    ``KEPT`` of its text need. A chapter without a text keeps its planned pages."""
    found = []
    for one in chapters:
        given = int(one["seiten"]) if one["seiten"] else None
        if "punkte" not in one:
            found.append({"id": one["id"], "heute": even(given or 0), "ziel": even(given or 0), "offen": given is None, "least": None})
            continue
        now = even(pages(one["punkte"], form))
        least = even(pages((one["punkte"] - (1 - KEPT) * one["laufend"]) / SPARE, form))
        wish = now if given is None else min(now, max(least, 2 * (given // 2)))
        found.append({"id": one["id"], "heute": now, "ziel": wish, "offen": False, "least": least})
    around = FRONT + LAST + sum(even(number) for number in small)
    out = {"heute": printed(around + sum(one["heute"] for one in found)) if found else 0, "rundherum": around, "geht": True,
           "gewuenscht": wanted, "ungeplant": sum(one["offen"] for one in found)}
    if wanted is not None:
        room = next(number for number in range(wanted, 0, -1) if number % SHEETS[0] == 0 or number % SHEETS[1] == 0) - around
        while sum(one["ziel"] for one in found) > room:
            can = [one for one in found if one["least"] is not None and one["ziel"] > one["least"]]
            if not can:
                out["geht"] = False
                break
            max(can, key=lambda one: (one["ziel"] / one["heute"], one["ziel"]))["ziel"] -= 2
    out["ziel"] = printed(around + sum(one["ziel"] for one in found)) if found else 0
    by = {one["id"]: one for one in chapters}
    for one in found:
        text = by[one["id"]]
        if one["ziel"] < one["heute"]:
            rest = form.height * FILLED * one["ziel"] * SPARE - (text["punkte"] - text["laufend"])
            one["zeichen"] = ROUNDED * round(text["zeichen"] / ROUNDED)
            one["hoechstens"] = ROUNDED * math.ceil(text["zeichen"] * rest / text["laufend"] / ROUNDED)
        del one["least"]
    return {**out, "kapitel": found}

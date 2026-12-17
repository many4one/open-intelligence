"""K3a, sub-package „B-20 and markdown_blocks“ (#198): the block reader of articles and reports
(``cases.report.markdown_blocks``) ends for every input.

Before the change a list whose first item was indented by two or more characters (``"  - a"``, ``"   1. a"``,
not four spaces) never ended: the list rule took the line as the start of a list, its loop took no line, and the
outer loop appended an empty list for the same line for ever, taking memory without bound.
``articles.read("Text.\n\n  - a\n")`` was enough.

Everything here that could meet the old behaviour runs in a child process under hard limits (``k3a_limits``):
a CPU limit, a memory cap watched from inside and from outside, and a wall-clock limit. The red proof of the
endless loop was given that way (ended by the memory cap after a fraction of a second), never as an unbounded run.

- hand-written cases with their expected blocks (``CASES``): list items indented by two and by three characters,
  nested lists, malformed structures, and the neighbouring cases whose result must stay as it was;
- every input that ended before gives the same blocks as before (``k3a_old_patterns.markdown_blocks_before``, run
  on counted lines so that it ends), over all short strings of structure characters and over random documents;
- every such input ends, with blocks no larger than the input;
- run time and memory grow with the input and no faster;
- the invariant itself: a rule that does not advance cannot stall the reader.
"""

import functools
import json

import pytest

import k3a_limits

# (name, text, expected blocks). Line numbers start at 1; an item is [text, line, [[text of a sub-item, line], …]].
CASES = [
    # -- the lists that never ended -----------------------------------------------------------------------------
    ("two spaces", "  - a", [["ul", [["a", 1, []]], 1]]),
    ("three spaces", "   - a", [["ul", [["a", 1, []]], 1]]),
    ("two spaces, numbered", "  1. a", [["ol", [["a", 1, []]], 1]]),
    ("three spaces, numbered", "   1. a", [["ol", [["a", 1, []]], 1]]),
    ("after a paragraph and an empty line", "Text.\n\n  - a\n", [["p", "Text.", 1], ["ul", [["a", 3, []]], 3]]),
    ("two tabs", "\t\t- a", [["ul", [["a", 1, []]], 1]]),
    ("a tab and a space", "\t - a", [["ul", [["a", 1, []]], 1]]),
    ("a list of three items, each indented by two", "  - a\n  - b\n  - c",
     [["ul", [["a", 1, []], ["b", 2, []], ["c", 3, []]], 1]]),
    ("a list of two items, each indented by three", "   * a\n   * b", [["ul", [["a", 1, []], ["b", 2, []]], 1]]),
    ("a numbered list indented by two", "  1. a\n  2. b", [["ol", [["a", 1, []], ["b", 2, []]], 1]]),
    ("the first item decides the kind", "  - a\n  1. b", [["ul", [["a", 1, []], ["b", 2, []]], 1]]),
    # -- nested lists -----------------------------------------------------------------------------------------------
    ("indented by two, sub-item by four", "  - a\n    - b\n  - c", [["ul", [["a", 1, [["b", 2]]], ["c", 3, []]], 1]]),
    ("indented by two, next by three: no sub-item", "  - a\n   - b", [["ul", [["a", 1, []], ["b", 2, []]], 1]]),
    ("indented by three, next by four: no sub-item", "   - a\n    - b", [["ul", [["a", 1, []], ["b", 2, []]], 1]]),
    ("indented by three, sub-item by five", "   - a\n     - b", [["ul", [["a", 1, [["b", 2]]]], 1]]),
    ("sub-items of any depth stay one level", "  - a\n      - b\n        - c\n  - d",
     [["ul", [["a", 1, [["b", 2], ["c", 3]]], ["d", 4, []]], 1]]),
    ("an unindented item after an indented one, then its sub-item", "  - a\n- b\n  - c",
     [["ul", [["a", 1, []], ["b", 2, [["c", 3]]]], 1]]),
    ("less and less indent: all items of one list", "   - a\n  - b\n - c\n- d",
     [["ul", [["a", 1, []], ["b", 2, []], ["c", 3, []], ["d", 4, []]], 1]]),
    # -- continuation lines -----------------------------------------------------------------------------------------
    ("continuation of an indented item", "  - a\n  weiter", [["ul", [["a weiter", 1, []]], 1]]),
    ("continuation of a sub-item", "  - a\n    - b\n      weiter", [["ul", [["a", 1, [["b weiter", 2]]]], 1]]),
    ("a quote line inside an indented list continues the item", "  - a\n  > q", [["ul", [["a > q", 1, []]], 1]]),
    # -- what ends an indented list ---------------------------------------------------------------------------------
    ("an empty line ends the list", "  - a\n\n  - b", [["ul", [["a", 1, []]], 1], ["ul", [["b", 3, []]], 3]]),
    ("a heading ends the list", "  - a\n# H", [["ul", [["a", 1, []]], 1], ["h", 1, "H", 2]]),
    ("an unindented text line ends the list", "  - a\nText", [["ul", [["a", 1, []]], 1], ["p", "Text", 2]]),
    # -- malformed structures ---------------------------------------------------------------------------------------
    ("a mark without text", "  - ", [["ul", [["", 1, []]], 1]]),
    ("a mark without white space", "  -", [["p", "-", 1]]),
    ("a mark directly before the text", "  -a", [["p", "-a", 1]]),
    ("a number without white space", "  1.a", [["p", "1.a", 1]]),
    ("a number without a dot", "  1 a", [["p", "1 a", 1]]),
    ("marks only", "  - - -", [["ul", [["- -", 1, []]], 1]]),
    ("stars only", "  * * *", [["ul", [["* *", 1, []]], 1]]),
    ("a rule stays a rule", "  ---", [["hr", 1]]),
    ("a heading stays a heading", "  # H", [["h", 1, "H", 1]]),
    ("a quote stays a quote", "  > q", [["quote", "q", 1]]),
    ("an indented item and a table", "  - a\n| x |\n|---|\n| 1 |",
     [["ul", [["a", 1, []]], 1], ["table", ["x"], [[["1"], 4]], 2]]),
    ("only indented marks, line after line", "  - \n  - \n   1. ",
     [["ul", [["", 1, []], ["", 2, []], ["", 3, []]], 1]]),
    # -- the neighbouring cases, as before --------------------------------------------------------------------------
    ("not indented", "- a\n- b", [["ul", [["a", 1, []], ["b", 2, []]], 1]]),
    ("indented by one", " - a", [["ul", [["a", 1, []]], 1]]),
    ("indented by one, next by two: a sub-item, as before", " - a\n  - b", [["ul", [["a", 1, [["b", 2]]]], 1]]),
    ("indented by four: text, as before", "    - a", [["p", "- a", 1]]),
    ("one tab: an item, as before", "\t- a", [["ul", [["a", 1, []]], 1]]),
    ("an indented item after an unindented one: a sub-item, as before", "- a\n  - b\n   - c\n- d",
     [["ul", [["a", 1, [["b", 2], ["c", 3]]], ["d", 4, []]], 1]]),
    ("indent growing by one, as before", "- a\n - b\n  - c\n   - d",
     [["ul", [["a", 1, []], ["b", 2, [["c", 3], ["d", 4]]]], 1]]),
    ("an indented item directly after a paragraph line stays in the paragraph, as before", "Text\n  - a",
     [["p", "Text - a", 1]]),
    ("a bullet directly after a paragraph line starts a list, as before", "Text\n- a",
     [["p", "Text", 1], ["ul", [["a", 2, []]], 2]]),
]

BLOCKS = r'''
import json, sys

from open_intelligence.cases import report
from open_intelligence.knowledge import articles

texts = json.loads(sys.argv[1])
print(json.dumps({"blocks": [report.markdown_blocks(text.split("\n"), 1) for text in texts],
                  "passages": [[[p["kind"], p["text"], p["start"], p["end"]] for p in articles.read(text)[1]]
                               for text in texts]}))
'''


@functools.lru_cache(maxsize=None)
def read_cases() -> k3a_limits.Done:
    return k3a_limits.run(BLOCKS, json.dumps([text for _, text, _ in CASES]), cpu=3, wall=20, rss_mib=300)


def test_the_block_reader_ends_for_every_case_within_its_limits():
    """Red before the change: the first case never ended; its child was ended by the memory cap."""
    done = read_cases()
    assert done.stopped is None and done.returncode == 0, \
        f"reading the cases did not end within the limits: {done.describe()}"


@pytest.mark.parametrize("name, text, expected", CASES, ids=[name for name, _, _ in CASES])
def test_the_blocks_of_a_case_are_the_expected_ones(name, text, expected):
    done = read_cases()
    assert done.stopped is None and done.returncode == 0, \
        f"reading the cases did not end within the limits: {done.describe()}"
    found = json.loads(done.stdout)["blocks"][[t for _, t, _ in CASES].index(text)]
    assert found == expected


def test_an_article_with_an_indented_list_is_read_into_passages():
    """``articles.read("Text.\\n\\n  - a\\n")``, the input of the finding, and a nested list: every item is a
    passage of its own with its place in the body; a sub-item belongs to the passage of its item."""
    done = read_cases()
    assert done.stopped is None and done.returncode == 0, \
        f"reading the cases did not end within the limits: {done.describe()}"
    passages = dict(zip([text for _, text, _ in CASES], json.loads(done.stdout)["passages"]))
    assert passages["Text.\n\n  - a\n"] == [["paragraph", "Text.", 0, 5], ["list_item", "a", 7, 12]]
    assert passages["  - a\n    - b\n  - c"] == [["list_item", "a b", 0, 13], ["list_item", "c", 14, 19]]
    assert passages["  - a\n  - b\n  - c"] == [["list_item", "a", 0, 5], ["list_item", "b", 6, 11],
                                                ["list_item", "c", 12, 17]]


# -- the same blocks as before, wherever the old reader ended; and an end for every input -----------------------------

COMPARE = r'''
import itertools, json, random, sys

from open_intelligence.cases import report
import k3a_old_patterns as old

wanted = json.loads(sys.argv[1])
counts = {"inputs": 0, "ended_before": 0, "endless_before": 0, "deviations": [], "too_large": [],
          "endless_without_an_indented_first_item": []}


def strings(blocks):
    """The number of characters of text in the blocks (the name of a block's kind is not text)."""
    if isinstance(blocks, str):
        return len(blocks)
    if isinstance(blocks, tuple) and blocks and isinstance(blocks[0], str):
        return sum(strings(b) for b in blocks[1:])
    if isinstance(blocks, (list, tuple)):
        return sum(strings(b) for b in blocks)
    return 0


def check(text):
    lines = text.split("\n")
    new = report.markdown_blocks(lines, 1)              # ends, or the limits of this child end the proof
    counts["inputs"] += 1
    try:
        before = old.markdown_blocks_before(old.Counted(lines), 1)
    except old.Endless:
        before = None
        counts["endless_before"] += 1
        # what never ended: only a list whose first item is indented by two or more characters
        if not any(isinstance(b, tuple) and b[0] in ("ul", "ol")
                   and len(lines[b[2] - 1]) - len(lines[b[2] - 1].lstrip()) >= 2 for b in new):
            counts["endless_without_an_indented_first_item"].append(text)
    else:
        counts["ended_before"] += 1
        if new != before and len(counts["deviations"]) < 20:
            counts["deviations"].append([text, repr(before), repr(new)])
    # no more blocks than lines, and no more text in them than in the input (one joining space per line)
    if (len(new) > len(lines) or strings(new) > len(text) + len(lines)) and len(counts["too_large"]) < 20:
        counts["too_large"].append(text)


if wanted["kind"] == "exhaustive":
    for length in range(wanted["length"] + 1):
        for chars in itertools.product(wanted["alphabet"], repeat=length):
            check("".join(chars))
else:
    INDENT = ["", "", "", " ", "  ", "  ", "   ", "   ", "    ", "     ", "      ", "\t", "\t\t", " \t", "\t "]
    MARK = ["- ", "- ", "* ", "1. ", "2. ", "10. ", "-", "*", "1.", "> ", ">", "# ", "## ", "#", "| ", "|", "",
            "", "---", "***", "|-|", "| - |", "- - ", "1. - "]
    TEXT = ["a", "a", "a b", "", " ", "a |", "| a |", "- a", "1. a", "> a", "# a", "a #", "[[S1|x]]", "2026. Die"]
    for seed in wanted["seeds"]:
        rng = random.Random(seed)
        for _ in range(wanted["cases"]):
            lines = []
            for _ in range(rng.randint(1, 9)):
                lines.append("" if rng.random() < 0.15
                             else rng.choice(INDENT) + rng.choice(MARK) + rng.choice(TEXT))
            check("\n".join(lines))
print(json.dumps(counts))
'''
# the structure characters: list marks, digits and the dot of a numbered item, white space, heading, table, quote
ALPHABET = "-*1.# |>\n"
EXHAUSTIVE_LENGTH = 6
SEEDS = (198, 20, 2026)
RANDOM_CASES = 60_000        # per seed
COMPARISONS = {"exhaustive": {"kind": "exhaustive", "alphabet": ALPHABET, "length": EXHAUSTIVE_LENGTH},
               "exhaustive with a tab": {"kind": "exhaustive", "alphabet": "-1. \t\na", "length": 6},
               "random": {"kind": "random", "seeds": SEEDS, "cases": RANDOM_CASES}}


@functools.lru_cache(maxsize=None)
def _compared() -> tuple:
    return tuple(k3a_limits.run_all([{"code": COMPARE, "argv": [json.dumps(COMPARISONS[name])], "cpu": 60,
                                      "wall": 120, "rss_mib": 300} for name in COMPARISONS]))


def compared() -> dict:
    """The comparisons, each in a child of its own under a CPU limit of 60 s (short inputs only: nothing here
    can grow; the old reader runs on counted lines and ends by itself). Run once, whatever their end."""
    for name, result in zip(COMPARISONS, _compared()):
        assert result.stopped is None and result.returncode == 0, f"{name}: {result.describe()}"
    return {name: json.loads(result.stdout) for name, result in zip(COMPARISONS, _compared())}


EXPECTED_INPUTS = {"exhaustive": sum(len(ALPHABET) ** n for n in range(EXHAUSTIVE_LENGTH + 1)),
                   "exhaustive with a tab": sum(7 ** n for n in range(7)),
                   "random": len(SEEDS) * RANDOM_CASES}


@pytest.mark.parametrize("name", COMPARISONS)
def test_every_input_that_ended_before_gives_the_same_blocks(name):
    counts = compared()[name]
    assert counts["inputs"] == EXPECTED_INPUTS[name]
    assert counts["ended_before"] + counts["endless_before"] == counts["inputs"]
    assert counts["ended_before"] > counts["inputs"] // 2 and counts["endless_before"] > 0   # both kinds are met
    assert counts["deviations"] == []


@pytest.mark.parametrize("name", COMPARISONS)
def test_only_a_list_with_an_indented_first_item_never_ended_before(name):
    assert compared()[name]["endless_without_an_indented_first_item"] == []


@pytest.mark.parametrize("name", COMPARISONS)
def test_every_input_ends_with_blocks_no_larger_than_the_input(name):
    """All of them ended (the child came back within its limits), with at most one block per line and no more
    text in the blocks than in the input."""
    assert compared()[name]["too_large"] == []


# -- run time and memory -----------------------------------------------------------------------------------------------

MEASURE = r'''
import json, signal, sys, time, tracemalloc

from open_intelligence.cases import report
from open_intelligence.knowledge import articles

SHAPES = {
    "indented items": lambda n: ["  - a"] * n,
    "items indented by three, numbered": lambda n: ["   1. a"] * n,
    "indented items, each after an empty line": lambda n: ["", "  - a"] * (n // 2),
    "indented item and sub-item": lambda n: ["  - a", "    - b"] * (n // 2),
    "indented item and continuation": lambda n: ["  - a", "  weiter"] * (n // 2),
    "indented marks without text": lambda n: ["  - "] * n,
    "more and more indent": lambda n: [" " * (i % 40) + "- a" for i in range(n)],
    "one indented item with many sub-items": lambda n: ["  - a"] + ["      - b"] * (n - 1),
    "one long indented item": lambda n: ["  - " + "a " * (3 * n)],
    "one item with many continuation lines": lambda n: ["- a"] + ["  weiter und weiter"] * (n - 1),
    "one sub-item with many continuation lines": lambda n: ["  - a", "    - b"] + ["      weiter und weiter"] * (n - 2),
}


class Stop(BaseException):
    pass


def stop(*_):
    raise Stop


def seconds(work, limit):
    signal.signal(signal.SIGALRM, stop)
    best = None
    for _ in range(3):
        signal.setitimer(signal.ITIMER_REAL, limit)
        started = time.process_time()   # CPU time: a busy machine does not count (#207, Paket 4)
        try:
            work()
            took = time.process_time() - started
        except Stop:
            return None
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        best = took if best is None else min(best, took)
    return best


def peak(lines):
    tracemalloc.start()
    blocks = report.markdown_blocks(lines, 1)
    used = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return used


wanted = json.loads(sys.argv[1])
result = {}
for name, shape in SHAPES.items():
    row = {"blocks": [], "read": [], "peak": [], "characters": []}
    for n in wanted["more_lines"].get(name, wanted["lines"]):
        lines = shape(n)
        body = "\n".join(lines)
        row["characters"].append(len(body))
        row["blocks"].append(seconds(lambda: report.markdown_blocks(lines, 1), wanted["limit"]))
        row["read"].append(seconds(lambda: articles.read(body), wanted["limit"]))
        row["peak"].append(peak(lines))
    result[name] = row
print(json.dumps(result))
'''
LINES = (2_000, 8_000)     # 10,000 and 40,000 characters for the lines of five characters
SHAPES = ("indented items", "items indented by three, numbered", "indented items, each after an empty line",
          "indented item and sub-item", "indented item and continuation", "indented marks without text",
          "more and more indent", "one indented item with many sub-items", "one long indented item",
          "one item with many continuation lines", "one sub-item with many continuation lines")
# Shapes measured with more lines, because their old cost showed only there: every continuation line was added
# to the text of its item by copying that text (time with the square of the lines of one item; 20,000 lines took
# 42 ms and 80,000 took 681 ms). The item's lines are now joined once.
MORE_LINES = {"one item with many continuation lines": (20_000, 80_000),
              "one sub-item with many continuation lines": (20_000, 80_000)}
TIME_LIMIT = 2.0
BLOCKS_SECONDS = 0.1       # the block reader, 2,000 lines (10,000 characters and more)
READ_SECONDS = 0.5         # reading the article with its passages and their hashes, 2,000 lines
GROWTH = 8.0               # four times the lines: at most this many times the time (linear 4, the square 16)
FLOOR = 0.005
BYTES_PER_CHARACTER = 100  # measured: at most 51 (a line of five characters gives a list, a text, a number, a list)


@functools.lru_cache(maxsize=None)
def _measured() -> k3a_limits.Done:
    wanted = json.dumps({"lines": LINES, "more_lines": MORE_LINES, "limit": TIME_LIMIT})
    return k3a_limits.run(MEASURE, wanted, cpu=30, wall=60, rss_mib=300)


def measured() -> dict:
    """Measured once in a child under its limits, whatever its end."""
    done = _measured()
    assert done.stopped is None and done.returncode == 0, done.describe()
    return json.loads(done.stdout)


@pytest.mark.parametrize("shape", SHAPES)
def test_indented_lists_are_read_in_bounded_time(shape):
    row = measured()[shape]
    assert None not in row["blocks"] and None not in row["read"], f"not ended after {TIME_LIMIT} s: {row}"
    assert row["blocks"][0] < BLOCKS_SECONDS, f"markdown_blocks took {row['blocks'][0] * 1000:.0f} ms"
    assert row["read"][0] < READ_SECONDS, f"articles.read took {row['read'][0] * 1000:.0f} ms"
    lines = MORE_LINES.get(shape, LINES)
    for use in ("blocks", "read"):
        small, large = row[use]
        assert large <= GROWTH * max(small, FLOOR), \
            f"{use}: four times the lines took {large / max(small, 1e-9):.1f} times as long " \
            f"({small * 1000:.1f} ms, then {large * 1000:.1f} ms; {lines[0]} and {lines[1]} lines)"


@pytest.mark.parametrize("shape", SHAPES)
def test_indented_lists_are_read_in_bounded_memory(shape):
    """The peak of the memory the block reader takes (``tracemalloc``) is bounded by the input: at most
    ``BYTES_PER_CHARACTER`` per character, and four times the lines take at most five times the memory."""
    row = measured()[shape]
    for characters, peak in zip(row["characters"], row["peak"]):
        assert peak <= BYTES_PER_CHARACTER * characters + 100_000, f"{peak} bytes for {characters} characters"
    assert row["peak"][1] <= 5 * row["peak"][0] + 100_000, row["peak"]


# -- the invariant -----------------------------------------------------------------------------------------------------

STALLED_RULE = r'''
import json

from open_intelligence.cases import report

report._block_at = lambda lines, i, first: (("ul", [], first + i), i)       # a rule that takes no line
print(json.dumps(report.markdown_blocks(["  - a", "", "Text", "- b"], 5)))
'''


def test_a_rule_that_does_not_advance_cannot_stall_the_reader():
    """The invariant as code: a pass of the reader that did not move past its line takes that line as a
    paragraph and goes on. Shown with the rules replaced by one that never takes a line."""
    done = k3a_limits.run(STALLED_RULE, cpu=3, wall=20, rss_mib=300)
    assert done.stopped is None and done.returncode == 0, done.describe()
    assert json.loads(done.stdout) == [["p", "- a", 5], ["p", "Text", 7], ["p", "- b", 8]]


# -- the limits themselves ---------------------------------------------------------------------------------------------

def test_the_limits_end_a_child_that_takes_too_much_time_or_memory():
    """What the red proofs relied on: a child that computes without end is ended by its CPU limit, one that
    takes memory without end by its memory cap, one that waits by the wall clock."""
    busy, greedy, idle = k3a_limits.run_all([
        {"code": "while True: pass", "cpu": 1, "wall": 30, "rss_mib": 300},
        {"code": "kept = []\nwhile True: kept.append(('ul', [], len(kept)))", "cpu": 20, "wall": 30, "rss_mib": 150},
        {"code": "import time\ntime.sleep(60)", "cpu": 5, "wall": 1, "rss_mib": 300}])
    assert busy.stopped == "cpu" and busy.seconds < 10
    assert greedy.stopped == "memory" and greedy.peak_rss_mib < 600 and greedy.seconds < 20
    assert idle.stopped == "wall" and idle.seconds < 10

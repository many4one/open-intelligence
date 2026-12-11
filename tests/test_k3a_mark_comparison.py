"""K3a, sub-package „B-20 and markdown_blocks“ (#198), finding B-20: the scanners that replaced five regular
expressions give what the expressions gave.

The expressions are the specification (``k3a_old_patterns``: ``MARK``, ``TOKEN``, ``CLAIM_MARK``, ``SHARE_MARK``,
``ANY_SHARE_MARK``, verbatim from before the change). Compared is everything the product took from them:

- ``MARK``: ``finditer`` with ``group(1)``: spans and insides (``mark_spans``). The result of ``marks.specs`` is
  no longer compared with it: since the correction of N1 (#201) ``specs`` reads the parts the pages show, not the
  lines, and is compared with the page itself in ``test_k3a_source_marks.py``;
- ``TOKEN``: ``sub`` with a function of ``group(0)`` (``Renderer.inline`` of the report, ``inline`` of the
  article export): spans, and the text after a replacement;
- ``CLAIM_MARK``: ``findall`` (its group, the number) and ``search`` as a yes or no: spans and numbers;
- ``SHARE_MARK``: ``findall`` (its group, the uid): spans and uids;
- ``ANY_SHARE_MARK``: the number of ``findall`` and ``search`` as a yes or no: spans and matched texts.

The expressions run only in child processes under hard limits (``k3a_limits``), on short strings:

- **exhaustive, characters**: every string up to a length over the characters that carry the syntax of a pattern;
- **exhaustive, pieces**: every sequence up to a number of pieces (openings, ends, names), which reaches whole
  marks, nested and overlapping ones, that single characters reach only at a greater length;
- **random**: sequences of up to forty pieces, fixed seeds;
- **listed**: the hand-written cases below (malformed, incomplete, nested, overlapping), whose expected results
  are also asserted here against the scanners alone.
"""

import functools
import json

import pytest

import k3a_limits
from open_intelligence.cases import report
from open_intelligence.knowledge import articles, marks

UID = "00000000-0000-4000-8000-000000000000"
OTHER = "0123abcd-4567-4abc-9def-0123456789ab"

# -- hand-written cases: (text, expected) ------------------------------------------------------------------------------

MARK_CASES = [                                  # the spans of ``mark_spans``
    ("[[a]]", [[0, 5]]),
    ("[[]]", []),                               # a mark needs a character
    ("[[]]]", [[0, 5]]),                        # … which may be a bracket
    ("[[a]", []), ("[[a", []), ("[a]]", []), ("[[a] ]", []),
    ("[[a\n]]", []),                            # not across a line break
    ("[[a\n[[b]]", [[4, 9]]),
    ("[[a]] [[b", [[0, 5]]),
    ("[[a [[b]]", [[0, 9]]),                    # the leftmost opening counts, the second lies inside
    ("[[[a]]", [[0, 6]]),
    ("[[a]]]", [[0, 5]]),
    ("[[a]][[b]]", [[0, 5], [5, 10]]),
    ("[[a]] ]] [[b]]", [[0, 5], [9, 14]]),
    ("[[a|b]] [[c > \"d\"]]", [[0, 7], [8, 19]]),
    ("x[[\x0b]]", [[1, 6]]),                    # any character but a line break
    ("[[a\r]]", [[0, 6]]),
]
SPEC_CASES = [                                  # ``marks.specs``
    ('[[S1|x]] und [[S1 > "q"]] [[A7]] [[G:u]] [[ § 5 ]] [[S1]]', ["S1", 'S1 > "q"', "§ 5"]),
    ("[[A7|x]] [[A7x]] [[ A7 ]] [[G:]] [[T2|]]", ["A7x", "T2"]),
    ("[[S1\n]] [[S2", ["S1"]),                 # read as the page reads it: the lines of a paragraph joined (#201, N1)
]
TOKEN_CASES = [                                 # the spans of ``token_spans``
    ("[a](u)", [[0, 6]]), ("[a]()", []), ("[](u)", []), ("[a](u v)", []), ("[a] (u)", []), ("[a\n](u)", []),
    ("[a](u\n)", []), ("[a](u )", []),     # white space of any kind ends a target
    ("[a](u", []), ("[a](u)(v)", [[0, 6]]), ("[a][b](u)", [[3, 9]]),
    ("[[a](u)", [[0, 7]]),                      # no mark at the first bracket: a link whose label begins with [
    ("[[S1]](u)", [[0, 6]]),                    # a mark where a mark and a link could begin
    ("[x [[S1]]](u)", [[3, 9]]),
    ("[[a]](u) [b](v)", [[0, 5], [9, 15]]),
    ("`a`", [[0, 3]]), ("``", []), ("`a\n`", []), ("`a``b`", [[0, 3], [3, 6]]), ("`a` `", [[0, 3]]),
    ("`[[S1]]`", [[0, 8]]),                     # the leftmost token counts
    ("[[`a`]]", [[0, 7]]),
    ("[a](`u`)", [[0, 8]]),
    ("`[a](u)", [[1, 7]]),
    ("[`a](u)`", [[0, 7]]),
    ("[[a [b](u) ]]", [[0, 13]]),
    ("[[a\n[b](u) ]]", [[4, 10]]),
    ("[[[[a](u)", [[0, 9]]),
    ("[a](u)[[S1]]`c`", [[0, 6], [6, 12], [12, 15]]),
]
CLAIM_CASES = [                                 # ``articles.claim_marks``
    ("[[A1]]", ["1"]), ("[[A12|x]]", ["12"]), ("[[A01]]", ["01"]), ("[[A1|]]", ["1"]), ("[[A1||]]", ["1"]),
    ("[[A1|x\ny]]", ["1"]),                     # the shown text may cross a line break
    ("[[A1|x]y]]", []), ("[[A|x]]", []), ("[[A1x]]", []), ("[[A1]", []), ("[[A1|x]", []), ("[[a1]]", []),
    ("[[A1 ]]", []), ("[[ A1]]", []), ("[A1]]", []),
    ("[[A1|[[A2]]", ["1"]),                     # the second opening lies in the shown text of the first
    ("[[A1[[A2]]", ["2"]),
    ("[[A1]][[A2]]", ["1", "2"]), ("[[[A1]]", ["1"]), ("[[A1]]]", ["1"]),
    ("[[A1|x]] y]] [[A3", ["1"]),
    ("[[A٣]]", ["٣"]),                # a digit of another script is a digit (and a number for int)
    ("[[A²]]", []),                        # a superscript two is not
]
SHARE_CASES = [                                 # ``articles.share_marks``
    (f"[[G:{UID}]]", [UID]), (f"[[G:{UID}|x]]", [UID]), (f"[[G:{UID}|x\ny]]", [UID]),
    (f"[[G:{UID}]] [[G:{OTHER}|x]]", [UID, OTHER]),
    (f"[[G:{UID}x]]", []), (f"[[G:{UID[:-1]}]]", []), (f"[[G:{UID.replace('-4', '-5')}]]", []),
    (f"[[G:{OTHER.upper()}]]", []), (f"[[G: {UID}]]", []), (f"[[G:{UID}]", []), (f"[[G:{UID}|x]y]]", []),
    (f"[[G:{UID}|[[G:{OTHER}]]", [UID]), (f"[[G:{UID}[[G:{OTHER}]]", [OTHER]), ("[[G:]]", []),
]
ANY_SHARE_CASES = [                             # ``articles.any_share_marks``
    ("[[G:]]", ["[[G:]]"]), ("[[G:x]]", ["[[G:x]]"]), ("[[G:x\ny]]", ["[[G:x\ny]]"]), ("[[G:x]y]]", []),
    ("[[G:x]", []), ("[[G:x", []), ("[[g:x]]", []), ("[G:x]]", []),
    ("[[G:[[G:a]]", ["[[G:[[G:a]]"]), ("[[G:a]][[G:b]]", ["[[G:a]]", "[[G:b]]"]),
    ("[[G:a]] ]] [[G:b", ["[[G:a]]"]), (f"[[G:{UID}|x]]", [f"[[G:{UID}|x]]"]),
]


def wrapped(token: str) -> str:
    return "<" + token.upper() + ">"


@pytest.mark.parametrize("text, expected", MARK_CASES)
def test_marks_are_found_where_expected(text, expected):
    assert [list(span) for span in report.mark_spans(text)] == expected


@pytest.mark.parametrize("text, expected", SPEC_CASES)
def test_the_source_marks_of_a_text_are_the_expected_ones(text, expected):
    assert marks.specs(text) == expected


@pytest.mark.parametrize("text, expected", TOKEN_CASES)
def test_tokens_are_found_where_expected(text, expected):
    assert [list(span) for span in report.token_spans(text)] == expected


def test_tokens_are_replaced_and_the_rest_is_kept():
    assert report.replace_tokens("x [[s1]] y `c` [l](u) [z", wrapped) == "x <[[S1]]> y <`C`> <[L](U)> [z"
    assert report.replace_tokens("", wrapped) == "" and report.replace_tokens("[[a", wrapped) == "[[a"


@pytest.mark.parametrize("text, expected", CLAIM_CASES)
def test_claim_marks_are_the_expected_ones(text, expected):
    assert articles.claim_marks(text) == expected


@pytest.mark.parametrize("text, expected", SHARE_CASES)
def test_share_marks_are_the_expected_ones(text, expected):
    assert articles.share_marks(text) == expected


@pytest.mark.parametrize("text, expected", ANY_SHARE_CASES)
def test_everything_that_looks_like_a_share_mark_is_found(text, expected):
    assert articles.any_share_marks(text) == expected


# -- comparison with the expressions, in child processes --------------------------------------------------------------

COMPARE = r'''
import itertools, json, random, sys

from open_intelligence.cases import report
from open_intelligence.knowledge import articles, marks
import k3a_old_patterns as old

wanted = json.loads(sys.argv[1])
counts = {"strings": 0, "with_a_match": 0, "matches": 0, "deviations": []}


def wrapped(token):
    return "<" + token.upper() + ">"


def mark(s):
    # ``marks.specs`` is no longer held to the expression: it read line by line, the pages per paragraph, and a
    # mark only the page read was never verified (#201, N1). What ``specs`` must give is what the page shows:
    # ``test_k3a_source_marks.py``.
    before = [(m.start(), m.end(), m.group(1)) for m in old.MARK.finditer(s)]
    now = [(a, b, s[a + 2:b - 2]) for a, b in report.mark_spans(s)]
    return (before,), (now,), len(before)


def token(s):
    before = [m.span() for m in old.TOKEN.finditer(s)]
    now = list(report.token_spans(s))
    return ((before, old.TOKEN.sub(lambda m: wrapped(m.group(0)), s)),
            (now, report.replace_tokens(s, wrapped)), len(before))


def claim(s):
    before = [(m.start(), m.end(), m.group(1)) for m in old.CLAIM_MARK.finditer(s)]
    now = list(articles._cited(s, "[[A", articles._CLAIM_NUMBER))
    return ((before, old.CLAIM_MARK.findall(s), bool(old.CLAIM_MARK.search(s))),
            (now, articles.claim_marks(s), bool(articles.claim_marks(s))), len(before))


def share(s):
    before = [(m.start(), m.end(), m.group(1)) for m in old.SHARE_MARK.finditer(s)]
    any_before = [(m.start(), m.end(), None) for m in old.ANY_SHARE_MARK.finditer(s)]
    now = list(articles._cited(s, "[[G:", articles._SHARE_UID))
    any_now = list(articles._cited(s, "[[G:", None))
    return ((before, old.SHARE_MARK.findall(s), any_before, old.ANY_SHARE_MARK.findall(s),
             bool(old.ANY_SHARE_MARK.search(s))),
            (now, articles.share_marks(s), any_now, articles.any_share_marks(s),
             bool(articles.any_share_marks(s))), len(before) + len(any_before))


compare = {"mark": mark, "token": token, "claim": claim, "share": share}[wanted["pattern"]]


def check(s):
    before, now, matches = compare(s)
    counts["strings"] += 1
    counts["matches"] += matches
    counts["with_a_match"] += bool(matches)
    if before != now and len(counts["deviations"]) < 20:
        counts["deviations"].append([s, repr(before), repr(now)])


if wanted["kind"] in ("characters", "pieces"):
    for length in range(wanted["length"] + 1):
        for parts in itertools.product(wanted["of"], repeat=length):
            check("".join(parts))
elif wanted["kind"] == "random":
    for seed in wanted["seeds"]:
        rng = random.Random(seed)
        for _ in range(wanted["cases"]):
            check("".join(rng.choice(wanted["of"]) for _ in range(rng.randint(0, wanted["length"]))))
else:
    for s in wanted["of"]:
        check(s)
print(json.dumps(counts))
'''
SEEDS = (198, 20, 2026)
RANDOM_CASES = 100_000      # per seed
RANDOM_PIECES = 40          # at most, per string
SETS = {
    # MARK: the brackets, the line break that a mark does not cross, another character, the bar of ``specs``
    "mark, characters": ("mark", "characters", "[]\na", 10),
    "mark, characters with the bar": ("mark", "characters", "[]\na|", 8),
    "mark, pieces": ("mark", "pieces", ["[[", "]]", "[", "]", "\n", "a", "|", "A1", "G:", " "], 6),
    "mark, random": ("mark", "random", ["[[", "[[", "]]", "]]", "[", "]", "\n", "a", " ", "|", "S1", "A1", "A",
                                        "G:", "§ 5", ' > "q"', "[[S1]]", "[[S1|x]]", "[[A7]]", "\r", "\t"],
                     RANDOM_PIECES),
    # TOKEN: brackets, parentheses, backtick, line break, white space (ends a target), another character
    "token, characters": ("token", "characters", "[]()`\na ", 7),
    "token, pieces": ("token", "pieces", ["[[", "]]", "](", "[", "]", "(", ")", "`", "\n", " ", "a"], 6),
    "token, random": ("token", "random", ["[", "[", "]", "]", "[[", "]]", "(", ")", "`", "\n", " ", "a", "|", "x",
                                          "\t", "](", "[a](u)", "[[S1]]", "`c`", " ", "\r", "\x0b", "ä"],
                      RANDOM_PIECES),
    # CLAIM_MARK: brackets, the letter, a digit, the bar, the line break the shown text may cross, another character
    "claim, characters": ("claim", "characters", "[]A1|\nx", 8),
    "claim, pieces": ("claim", "pieces", ["[[A", "[[", "]]", "]", "[", "1", "|", "\n", "x", "A"], 6),
    "claim, random": ("claim", "random", ["[[A", "[[A", "[[", "]]", "]]", "]", "[", "1", "23", "|", "|", "\n", "x",
                                          "A", " ", "٣", "²", "[[A1]]", "[[A2|x]]", "a"], RANDOM_PIECES),
    # SHARE_MARK and ANY_SHARE_MARK: brackets, the letter and the colon, the bar, a line break, another character;
    # as pieces a uid, one of a wrong version, one too short
    "share, characters": ("share", "characters", "[]G:|\nx", 8),
    "share, pieces": ("share", "pieces", ["[[G:", UID, UID.replace("-4", "-5"), UID[:-1], "|", "]]", "]", "[", "x",
                                          "\n"], 6),
    "share, random": ("share", "random", ["[[G:", "[[G:", "[[G:", UID, UID, OTHER, UID.replace("-4", "-5"),
                                          UID[:-1], OTHER.upper(), "|", "|", "]]", "]]", "]", "[", "[[", "x", "\n",
                                          " ", "G:", "a", "0"], RANDOM_PIECES),
    "mark, listed": ("mark", "listed", [t for t, _ in MARK_CASES + SPEC_CASES], 0),
    "token, listed": ("token", "listed", [t for t, _ in TOKEN_CASES], 0),
    "claim, listed": ("claim", "listed", [t for t, _ in CLAIM_CASES], 0),
    "share, listed": ("share", "listed", [t for t, _ in SHARE_CASES + ANY_SHARE_CASES], 0),
}


def expected_strings(name: str) -> int:
    _, kind, of, length = SETS[name]
    if kind == "random":
        return len(SEEDS) * RANDOM_CASES
    if kind == "listed":
        return len(of)
    return sum(len(of) ** n for n in range(length + 1))


@functools.lru_cache(maxsize=None)
def _compared() -> tuple:
    jobs = []
    for pattern, kind, of, length in SETS.values():
        wanted = {"pattern": pattern, "kind": kind, "of": of, "length": length, "seeds": SEEDS,
                  "cases": RANDOM_CASES}
        jobs.append({"code": COMPARE, "argv": [json.dumps(wanted)], "cpu": 90, "wall": 240, "rss_mib": 300})
    return tuple(k3a_limits.run_all(jobs))


def compared(name: str) -> dict:
    """The counts of one set. All sets run once, at the same time, each in a child of its own under a CPU limit
    of 90 s and a memory cap (short strings only: no expression can take long on one)."""
    done = _compared()[list(SETS).index(name)]
    assert done.stopped is None and done.returncode == 0, f"{name}: {done.describe()}"
    return json.loads(done.stdout)


@pytest.mark.parametrize("name", SETS)
def test_the_scanner_gives_what_the_expression_gave(name):
    counts = compared(name)
    assert counts["strings"] == expected_strings(name)
    assert counts["with_a_match"] > 0, "the set reaches no mark at all"
    assert counts["deviations"] == []

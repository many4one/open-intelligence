"""K3a (#198, 4.7): the assumptions of the quote matcher (``documents/quote_match.py``), checked on the running
Python. This test must pass before a new Python version (or a new Unicode version of the same Python) is accepted.

The matcher finds the places the regular expression used before found (contract 4.7, points 2 to 5) and does so in
the run time its module text states only while what the module text lists under **Assumptions** holds: the case
tables of ``re`` it reads (CPython internals), the Unicode version its exhaustive and differential checks were made
for, and an empty set of "traps" (characters for which the case rule of ``re.IGNORECASE`` would compare white
space, a hyphen character or an uncased symbol with another character). Each of them is checked here and fails
with a message that says what to do. The last test compares the matcher with the regular expression on a fixed
seeded sample, both rule sets, with and without ``ignorecase``, also in the matcher's slower ways.
"""

import hashlib
import random
import re
import sys
import unicodedata

import pytest

from open_intelligence.documents import quote_match
from open_intelligence.documents.quote_match import Matcher, case_key, cased, same_letter

RERUN = ("Rerun the exhaustive and differential checks of the matcher against ``re`` (lemma and differential "
         "scripts of #198, ``scripts/audit/quote_candidates.py case`` and ``check``) on this Python, and only then "
         "update the pinned value here and the assumptions in ``documents/quote_match.py``.")

# what the checks were made for
UNICODE_VERSION = "15.0.0"
EXTRA_CASES_SIZE = 50
EXTRA_CASES_SHA256 = "e8c106a563d19c0a98a3766224cc5ce9b4ccd95ab55cea3ace5d2be2ac9c0f97"   # sha256(repr(sorted(items)))

# code point: (``_sre.unicode_tolower``, ``_sre.unicode_iscased``), as on CPython 3.12 with Unicode 15.0
PINNED_CASE = {
    0x41: (0x61, True), 0x61: (0x61, True), 0x49: (0x69, True), 0x69: (0x69, True), 0x130: (0x69, True),
    0x131: (0x131, True), 0x53: (0x73, True), 0x73: (0x73, True), 0x17F: (0x17F, True), 0x4B: (0x6B, True),
    0x6B: (0x6B, True), 0x212A: (0x6B, True), 0xDF: (0xDF, True), 0x1E9E: (0xDF, True), 0x3A3: (0x3C3, True),
    0x3C3: (0x3C3, True), 0x3C2: (0x3C2, True), 0xB5: (0xB5, True), 0x3BC: (0x3BC, True), 0x39C: (0x3BC, True),
    0x212B: (0xE5, True), 0xE5: (0xE5, True), 0x345: (0x345, True), 0x3B9: (0x3B9, True),
    0x1FBE: (0x1FBE, True), 0x3D0: (0x3D0, True), 0x3B2: (0x3B2, True), 0x1C4: (0x1C6, True),
    0x1C5: (0x1C6, True), 0x1C6: (0x1C6, True), 0x10400: (0x10428, True), 0x10428: (0x10428, True),
    0x2D: (0x2D, False), 0xAD: (0xAD, False), 0x02: (0x02, False), 0x20: (0x20, False), 0x0A: (0x0A, False),
    0x3000: (0x3000, False), 0x31: (0x31, False), 0xA7: (0xA7, False), 0x2010: (0x2010, False),
    0x2013: (0x2013, False),
}
# a few groups of ``re._casefix._EXTRA_CASES`` (lower case: the others ``re`` treats as the same letter)
PINNED_EXTRA = {0x69: (0x131,), 0x73: (0x17F,), 0xB5: (0x3BC,), 0x3C3: (0x3C2,), 0x3B9: (0x345, 0x1FBE),
                0x1E61: (0x1E9B,), 0xFB05: (0xFB06,), 0x442: (0x1C84, 0x1C85)}
# case key: the character the matcher compares a cased letter by
PINNED_KEY = {"A": "a", "İ": "i", "ı": "i", "I": "i", "ſ": "s", "S": "s", "K": "k", "ẞ": "ß", "Σ": "ς",
              "σ": "ς", "ς": "ς", "µ": "µ", "Μ": "µ", "ι": "ͅ", "ͅ": "ͅ", "Å": "å", "ǅ": "ǆ", "-": "-",
              "­": "­", "\x02": "\x02", " ": " "}

HYPHENS = "-­\x02"
EVERY = [chr(code) for code in range(sys.maxunicode + 1) if not 0xD800 <= code <= 0xDFFF]


def test_the_unicode_version_is_the_one_the_checks_were_made_for():
    assert unicodedata.unidata_version == UNICODE_VERSION, (
        f"Unicode {unicodedata.unidata_version} (Python {sys.version.split()[0]}); the matcher's case rule, "
        f"white space and trap set were checked for Unicode {UNICODE_VERSION}. {RERUN}")


def test_the_case_tables_of_re_exist_and_are_the_ones_re_uses():
    import _sre
    from re import _casefix, _compiler
    for name in ("unicode_tolower", "unicode_iscased"):
        assert callable(getattr(_sre, name, None)), f"_sre.{name} is gone; quote_match cannot follow re. {RERUN}"
    assert isinstance(getattr(_casefix, "_EXTRA_CASES", None), dict), f"re._casefix._EXTRA_CASES is gone. {RERUN}"
    # ``re`` compiles IGNORECASE with these very objects (re/_compiler.py)
    assert _compiler._EXTRA_CASES is _casefix._EXTRA_CASES, f"re no longer compiles with _casefix. {RERUN}"
    assert _compiler._sre is _sre, f"re no longer compiles with _sre. {RERUN}"
    assert quote_match._sre is _sre and quote_match._casefix is _casefix


def test_the_case_tables_behave_as_pinned():
    import _sre
    from re import _casefix
    got = {code: (_sre.unicode_tolower(code), bool(_sre.unicode_iscased(code))) for code in PINNED_CASE}
    assert got == PINNED_CASE, f"the case rule of re changed on the pinned sample. {RERUN}"
    for low, others in PINNED_EXTRA.items():
        assert _casefix._EXTRA_CASES.get(low) == others, f"re._casefix._EXTRA_CASES[{low:#x}] changed. {RERUN}"
    table = sorted(_casefix._EXTRA_CASES.items())
    assert len(table) == EXTRA_CASES_SIZE and hashlib.sha256(repr(table).encode()).hexdigest() == \
        EXTRA_CASES_SHA256, f"re._casefix._EXTRA_CASES is not the table the matcher was checked with. {RERUN}"
    assert {char: case_key(char) for char in PINNED_KEY} == PINNED_KEY


def test_the_case_rule_is_the_one_of_re_on_a_pinned_sample():
    """For a sample of symbols (members of every kind of group, and uncased ones): the characters of all of
    Unicode that ``re.IGNORECASE`` takes for the symbol are exactly the ones the matcher takes."""
    everything = "".join(EVERY)
    by_key = {}
    for char in EVERY:
        by_key.setdefault(case_key(char), []).append(char)
    symbols = "aAiIİısSſkKKßẞσςΣµμΜͅιιÅåǄǅǆ\U00010400ﬅ-­\x02 1§–"
    for symbol in symbols:
        found = set(re.findall(re.escape(symbol), everything, re.IGNORECASE))
        mine = {char for char in by_key[case_key(symbol)] if char == symbol or same_letter(symbol, char)} | {symbol}
        assert found == mine, f"U+{ord(symbol):04X}: re takes {sorted(found)}, the matcher {sorted(mine)}. {RERUN}"


def test_no_traps_over_all_code_points():
    """The trap set, as the review scripts define it, over every code point: (1) an uncased character whose case
    key is not itself, (2) a case key, other than its character, that is not cased. Both empty means: white
    space and hyphen characters (uncased) are compared only with themselves and nothing else is taken for them,
    the normalised search never steps aside (``_foldable``, ``_normalised``), so a quote without hyphen
    characters stays linear. And the three ways the matcher and ``re`` read white space agree."""
    uncased_moved, uncased_keys = [], set()
    for char in EVERY:
        key = case_key(char)
        assert len(key) == 1
        if key != char:
            if not cased(char):
                uncased_moved.append(f"U+{ord(char):04X}")
            if not cased(key):
                uncased_keys.add(f"U+{ord(key):04X}")
    assert not uncased_moved and not uncased_keys, (
        f"traps: uncased characters with another case key {uncased_moved[:20]}, uncased case keys "
        f"{sorted(uncased_keys)[:20]}. The matcher stays right but may need text x quote time; {RERUN}")
    spaces = set(re.findall(r"\s", "".join(EVERY)))
    assert spaces == {char for char in EVERY if char.isspace()} == \
        {char for char in EVERY if len(("a" + char + "b").split()) == 2}, f"white space differs. {RERUN}"
    for char in sorted(spaces) + list(HYPHENS):
        assert not cased(char) and case_key(char) == char, f"U+{ord(char):04X} is cased. {RERUN}"


# -- the differential check -----------------------------------------------------------------------------------

def spec(quote: str, html: bool, ignorecase: bool) -> re.Pattern:
    """The regular expression ``source_text.quote_pattern`` returned before K3a (06cbc81), word for word."""
    words = quote.split()
    if html:
        source = "[ \n]".join("­?".join(re.escape(ch) for ch in word) for word in words)
    else:
        source = r"\s+".join("(?:[-\\u00ad\\x02]\\s*)?".join(re.escape(ch) for ch in word) for word in words)
    return re.compile(source, re.IGNORECASE if ignorecase else 0)


SPACES = [" ", "\n", "\t", "\x0c", "\r", " ", " ", "　", "\x1f", "\x85", "  ", " \n "]
GROUPS = [["s", "S", "ſ"], ["k", "K", "K"], ["i", "I", "İ", "ı"], ["ß", "ẞ"], ["σ", "ς", "Σ"],
          ["µ", "μ", "Μ"], ["ͅ", "ι", "Ι", "ι"], ["å", "Å", "Å"], ["Ǆ", "ǅ", "ǆ"], ["θ", "ϑ", "Θ"], ["ﬅ", "ﬆ"],
          ["a", "A"], ["b", "B"], ["\U00010428", "\U00010400"], ["1"], ["§"], ["–"], ["‐"]]
VARIANT = {char: group for group in GROUPS for char in group}
LETTERS = [char for group in GROUPS for char in group]


def a_quote(rng, html):
    hyphens = ["­"] if html else list(HYPHENS)
    kind = rng.random()
    if kind < 0.35:
        alphabet, size = hyphens * 3 + ["a", "a", "b", " "] + (["-"] if html else []), rng.randrange(1, 9)
    elif kind < 0.7:
        alphabet, size = LETTERS + [" "] * 6 + hyphens * 2, rng.randrange(1, 9)
    else:
        alphabet, size = ["a", "b", "A", "ß", " ", "\n", "-", "\x02", "­"], rng.randrange(1, 10)
    quote = "".join(rng.choice(alphabet) for _ in range(size))
    if rng.random() < 0.15:
        quote = rng.choice(hyphens) + quote if rng.random() < 0.5 else quote + rng.choice(hyphens)
    return quote


def a_reading(rng, quote, html, ignorecase):
    """A text the rules take for the quote, chosen at random (breaks, white space, other case)."""
    hyphens = ["­"] if html else list(HYPHENS)
    out = []
    for number, word in enumerate(quote.split()):
        if number:
            out.append(rng.choice([" ", "\n"]) if html else rng.choice(SPACES))
        for index, char in enumerate(word):
            if index and rng.random() < 0.35:
                out.append(rng.choice(hyphens))
                if not html and rng.random() < 0.5:
                    out.append(rng.choice(SPACES))
            if char in VARIANT and rng.random() < (0.5 if ignorecase else 0.05):
                char = rng.choice(VARIANT[char])
            out.append(char)
    return "".join(out)


def a_text(rng, quote, html, ignorecase):
    symbols = [char for char in quote if not char.isspace()] or ["a"]
    noise = symbols * 3 + list(HYPHENS) + [" ", "\n", "\t", "a", "b", "-", rng.choice(LETTERS)]
    parts = ["".join(rng.choice(noise) for _ in range(rng.randrange(5)))]
    for _ in range(rng.randrange(1, 4)):
        reading = a_reading(rng, quote, html, ignorecase)
        change = rng.random()
        if change < 0.25 and reading:            # one character changed, dropped or added
            at = rng.randrange(len(reading))
            reading = reading[:at] + rng.choice(noise + [""]) + reading[at + rng.randrange(2):]
        elif change < 0.4 and reading:           # a prefix of a reading right before the next one
            reading = reading[:rng.randrange(len(reading) + 1)]
        elif change < 0.5:                        # a separator doubled
            reading += rng.choice(HYPHENS) + rng.choice(["", " "])
        parts += [reading, rng.choice(["", "", rng.choice(HYPHENS), rng.choice(SPACES), rng.choice(noise)])]
    return "".join(parts)[:60]


CASES = 20000
WAYS = {"as the product": {}, "normalised or bits after the first stage": {"budget": -1e9},
        "bits only": {"mode": "bits"}}


def test_the_matcher_finds_what_re_finds_on_a_seeded_sample():
    rng = random.Random(19801)
    cases = found = stepped_aside = 0
    for _ in range(CASES):
        html, ignorecase = rng.random() < 0.35, rng.random() < 0.5
        quote = a_quote(rng, html)
        text = a_text(rng, quote, html, ignorecase)
        pattern = spec(quote, html, ignorecase)
        want = [m.span() for m in pattern.finditer(text)]
        first = pattern.search(text)
        pieces = {text, ""} | {text[a:b] for a, b in want[:3]} | {text[a:b + 1] for a, b in want[:3]}
        pieces |= {text[a:rng.randrange(a, len(text) + 1)] for a in (rng.randrange(len(text) + 1),)}
        whole = {piece: pattern.fullmatch(piece) is not None for piece in pieces}
        for way, forced in WAYS.items():
            matcher = Matcher(quote, html=html, ignorecase=ignorecase, **forced)
            where = f"{way}: quote={quote!r} text={text!r} html={html} ignorecase={ignorecase}"
            assert [m.span() for m in matcher.finditer(text)] == want, where
            got = matcher.search(text)
            assert (got.span() if got else None) == (first.span() if first else None), where
            assert matcher.sub("[X]", text) == pattern.sub("[X]", text), where
            for piece, expected in whole.items():
                assert (matcher.fullmatch(piece) is not None) == expected, f"fullmatch({piece!r}) {where}"
            if not forced:
                assert matcher.pattern == spec(quote, html, False).pattern
            stepped_aside += matcher.fallbacks
        cases += 1
        found += bool(want)
    # the sample finds something, not only misses, and the forced ways did leave the first stage
    assert cases == CASES and found > CASES // 4 and stepped_aside > CASES // 2


@pytest.mark.parametrize("html", [False, True])
def test_hand_picked_cases_of_the_assumptions(html):
    """The characters the assumptions are about, each once in the differential check."""
    rows = [("a-b", "a--b"), ("a-b", "a-\n-b"), ("--", "-\x02-- -"), ("­­", "­­­"),
            ("\x02a", "\x02\x02a"), ("ab", "a­ b"), ("İsa", "isa İSA ısa"), ("ſKσ", "SkΣ sKς sKς"),
            ("µm", "μm Μm"), ("Straße", "STRAẞE strasse"), ("a b", "a　b a\x85b a\x1fb")]
    for quote, text in rows:
        for ignorecase in (False, True):
            pattern = spec(quote, html, ignorecase)
            for forced in WAYS.values():
                matcher = Matcher(quote, html=html, ignorecase=ignorecase, **forced)
                assert [m.span() for m in matcher.finditer(text)] == [m.span() for m in pattern.finditer(text)], \
                    (quote, text, ignorecase, forced)

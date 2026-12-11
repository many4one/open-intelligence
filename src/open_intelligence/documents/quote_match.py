"""Where a quote stands in an extracted text: the matcher ``source_text.quote_pattern`` returns.

**What is a place of the quote.** The quote is split at white space into words and the words into characters
(„symbols“). Two rule sets, chosen by ``html``:

- text extracted from a PDF or any plain text: between two words stands any run of white space; between two
  symbols of one word may stand one hyphen character (``-``, U+00AD, U+0002) followed by any white space (a word
  broken at a line end);
- the HTML text extraction: between two words stands exactly one space or line break; between two symbols of one
  word may stand one U+00AD and nothing else.

A symbol of the quote that is itself a hyphen character is required; it is never left out. This is the language
of the regular expression the product used before (``Matcher.pattern`` gives its source; the product does not
compile it): that expression needed exponential time when a quote held hyphen characters, because the required
hyphen and the optional one compete for the same characters of the text.

**Which place is chosen (the lemma).** A *reading* of the quote from a start puts every symbol on a character of
the text and fills every *gap* (what stands between two symbols) by the rules above. ``re`` takes the leftmost
start at which a complete reading exists and, from it, the first complete reading in its order of trying (step
3). The matcher gives the same span by taking the leftmost start and, from it, the **largest end** of all
complete readings:

1. Between two symbols that are no hyphen characters the text holds only hyphen characters and white space, and
   such a symbol never stands on one of those (it is not white space itself, and under ``ignorecase`` no white
   space or hyphen character is taken for it: assumption 4). So from a given start every reading puts every
   symbol that is no hyphen character at the same place: the first character after the previous one that is
   neither. Readings differ only inside stretches of hyphen characters of the quote, and they end at different
   places only when the quote ends with such a stretch.
2. *No overtaking.* A gap holds at most one character that is not white space: the optional hyphen character,
   as its first character (``-``, U+00AD or U+0002; in the HTML rules only U+00AD; a gap between words holds
   white space only). Every symbol stands on a character that is not white space. So if a reading R puts symbol j
   further left than a reading F does, R does not put symbol j + 1 further right than F: R's gap after symbol j
   would hold F's places of both symbols, two characters that are not white space.
3. *The order of ``re``.* Only the gaps of the expression offer choices, and ``re`` tries the choices of a gap
   in order of falling length: the greedy optional group ``(?:[-\\u00ad\\x02]\\s*)?`` first takes the hyphen
   character with the longest run of white space after it, then shorter runs, then nothing; greedy ``\\s+`` the
   longest run first; ``\\u00ad?`` the character before nothing; ``[ \\n]`` has one choice. Two choices of one
   gap never have the same length. ``re`` backtracks depth first, so from a start it returns the first complete
   reading in the lexicographic order of these choices: of two complete readings that agree up to some gap, the
   one with the longer gap there comes first. This is the documented behaviour of greedy quantifiers and of
   backtracking in ``re``; it is assumed here, not derived from the engine's code (assumption 1).
4. *The first reading has the largest end.* Let F be the reading ``re`` returns from a start and R any complete
   reading from the same start, and suppose R ends after F, that is, R puts the last symbol further right. Let
   j be the last symbol R does not put further right than F (symbol 1 is one: both put it on the start). By 2,
   R does not put symbol j further left either, so both put it on the same place, and R puts symbol j + 1
   further right: R's gap j is longer than F's. The reading that follows F up to symbol j and R from there on is
   complete (a gap depends only on the text between its two symbols), agrees with F in every gap before j and
   has the longer gap j: by 3, ``re`` would have returned it before F. So no complete reading ends after F.

``fullmatch`` asks whether some complete reading from the first character ends at the last. No reading ends
past the text, so that is so exactly when the largest end is the end of the text; this needs no order of trying.

What the checks of #198 cover: an exhaustive check compared ``re`` (``finditer`` and ``fullmatch`` of the
expression used before) with an all-readings oracle written from the rules (leftmost start, largest end), for
every quote of up to four or five symbols and every text of up to six characters over alphabets of the three
hyphen characters, white space and letters, both rule sets: 28.2 million cases, about 46,000 of them with
several ends from one start, no deviation. An engine that tried a shorter choice first, or did not backtrack
depth first, gives another span in such cases, so the check tests step 3 on the engine itself. A differential
check (1.2 million seeded random cases, also under ``ignorecase`` and with the case groups) compared this
matcher with ``re``, no deviation. Both ran on CPython 3.12.14 with Unicode 15.0.0.

**Assumptions.** The proof, the case rule and the run time below hold on a Python where:

1. ``re`` takes the leftmost start and backtracks depth first, trying the choices of a greedy quantifier from
   the longest (step 3).
2. ``re``'s ``\\s`` (for ``str`` patterns), ``str.isspace`` and ``str.split()`` know the same white space
   characters (29 in Unicode 15.0): the matcher splits the quote with ``split`` and reads the text with ``\\s``
   and ``isspace``, the expression used before read both with ``\\s``.
3. The case tables are the ones ``re`` compiles ``IGNORECASE`` with, read through CPython internals that are no
   public interface: ``_sre.unicode_tolower``, ``_sre.unicode_iscased`` and ``re._casefix._EXTRA_CASES``.
   ``case_key`` takes the smallest member of a group of ``_EXTRA_CASES``; that is right only while every member
   of a group lists the others (true for today's table of 50 entries).
4. There are no *traps*, over all code points: (a) every character that is not cased has itself as its case
   key, and (b) every case key that differs from its character is cased. Then white space and the hyphen
   characters (none of them cased) are compared only with themselves and no other character is taken for them
   (step 1), and the normalised search never steps aside (``_foldable`` always holds, ``_normalised`` never
   returns None), on which the linear run time of a quote without hyphen characters under ``ignorecase``
   rests. If there were traps, neither the proof nor that run time would be assured.
5. The Unicode version is 15.0.0 (CPython 3.12): 2 to 4 were checked over every code point for it.

``tests/test_k3a_quote_compat.py`` checks 2 to 5 on the running Python (the internals on a pinned sample and
``_EXTRA_CASES`` against a pinned digest, the traps and the white space over all code points, the Unicode
version against a pin) and 1, together with everything else, by comparing the matcher with ``re`` on a fixed
seeded sample. It must pass before a new Python version is accepted; when it fails, the exhaustive and
differential checks are run again on that version before a pin is changed.

**Upper and lower case** (``ignorecase``, used by the erasure) is the rule of ``re.IGNORECASE``, character by
character, and it never changes a length (``str.casefold`` would: ß → ss). ``re`` compares a symbol that is a
cased letter by its simple lower case, with a few groups of letters it treats as one (``i``/``ı``, ``s``/``ſ``,
``σ``/``ς`` …), and any other symbol only with itself. ``case_key`` and ``same_letter`` read exactly the tables
``re`` uses (``_sre.unicode_tolower``, ``_sre.unicode_iscased``, ``re._casefix``), so a new Python or Unicode
version changes both together; without those tables this module does not load. Whether a new version still
meets the assumptions above is checked by ``tests/test_k3a_quote_compat.py``.

**Run time**, for a text of n characters and a quote of m symbols:

- A quote **without** hyphen characters can be read from a start in one way only. First, places where its first
  symbols stand are tried one after the other; the characters read are counted, and after ``BUDGET`` × (n + m)
  of them the rest is done differently: text and quote are brought to one form (the optional hyphen characters
  removed, white space as one space, under ``ignorecase`` every letter as its case key) and the quote is searched
  as it stands. Both stages are linear in n + m (under ``ignorecase`` only with assumption 4).
- A quote **with** hyphen characters gets the same first stage; past the budget, all starts are computed at
  once by walking the text from the right with the set of open readings as bits of one integer. That is n steps
  on integers of m bits: about n × m / 30 simple operations, more than linear (accepted for these quotes by the
  project owner's decision E-A to #198; an input of 10,000 characters stays far below 100 ms).
- ``fullmatch`` reads its text once from the first character: linear, times m / 30 inside a stretch of hyphen
  characters of the quote.

``mode`` and ``budget`` exist so that the audit script and the tests can force each of these ways and compare
it with the regular expression; the product's callers never pass them.
"""

from __future__ import annotations

import functools
import re

import _sre                       # the case rules ``re`` itself uses (see the module text)
from re import _casefix

PDF_HYPHENS = "-­\x02"
HTML_HYPHENS = "­"
ANCHOR = 12                       # symbols of the piece of the quote that finds candidate starts (first stage)
BUDGET = 4.0                      # characters read in the first stage, as a multiple of n + m

_EMPTY = re.compile("")
_SPACES = re.compile(r"\s+")
# what the normalised search removes (``skip``: one hyphen character with its white space between two other
# characters) or writes as one space (``space``)
_SEPARATOR_PDF = re.compile("(?P<skip>(?<=[^\\s\\-­\\x02])[-­\\x02]\\s*+(?=[^\\s\\-­\\x02]))|(?P<space>\\s+)")
_SEPARATOR_HTML = re.compile("(?P<skip>(?<=[^\\s­])­(?=[^\\s­]))")


@functools.lru_cache(maxsize=8192)
def case_key(char: str) -> str:
    """The character ``re.IGNORECASE`` compares a cased letter by: its simple lower case, and one member for
    each group of letters ``re`` treats as the same (``i``/``ı``, ``s``/``ſ``, ``σ``/``ς`` …)."""
    low = _sre.unicode_tolower(ord(char))
    extra = _casefix._EXTRA_CASES.get(low)
    return chr(min(low, *extra)) if extra else chr(low)


def cased(symbol: str) -> bool:
    """Whether ``re.IGNORECASE`` compares this symbol of a quote by its case key (else only with itself)."""
    return bool(_sre.unicode_iscased(ord(symbol)))


def same_letter(symbol: str, char: str) -> bool:
    """Whether ``re.IGNORECASE`` takes ``char`` of the text for ``symbol`` of the quote when the two differ."""
    return cased(symbol) and case_key(symbol) == case_key(char)


def bits(places, size: int) -> int:
    """The integer with these bits set, built in one step (setting them one by one costs the square)."""
    out = bytearray(size // 8 + 1)
    for place in places:
        out[place >> 3] |= 1 << (place & 7)
    return int.from_bytes(out, "little")


class Found:
    """A place of the quote in a text, with what the callers read of a match of ``re``: ``span``, ``start``,
    ``end`` and ``group`` (the text of the place)."""

    __slots__ = ("string", "_span")

    def __init__(self, string: str, span: tuple[int, int]):
        self.string, self._span = string, span

    def span(self) -> tuple[int, int]:
        return self._span

    def start(self) -> int:
        return self._span[0]

    def end(self) -> int:
        return self._span[1]

    def group(self) -> str:
        return self.string[self._span[0]:self._span[1]]

    def __repr__(self) -> str:
        return f"<quote_match.Found span={self._span!r}>"


class Parsed:
    """A quote as the matcher reads it: its words, their symbols, and after which symbol a word ends."""

    def __init__(self, quote: str, html: bool = False, ignorecase: bool = False):
        self.html, self.ignorecase = html, ignorecase
        self.hyphens = HTML_HYPHENS if html else PDF_HYPHENS
        self.words = quote.split()
        self.symbols = [ch for word in self.words for ch in word]
        self.word_gap = [last for word in self.words for last in [False] * (len(word) - 1) + [True]]
        self.m = len(self.symbols)
        self.flags = re.IGNORECASE if ignorecase else 0
        # gaps before a symbol that is no hyphen character: nothing competes there, so they may be possessive
        self.inner = "­?+" if html else "(?:[-­\\x02]\\s*+)?+"
        self.between = "[ \n]" if html else "\\s++"

    def source(self, start: int, stop: int) -> str:
        """The regular expression of the symbols start..stop-1, none of them (after the first) a hyphen
        character: read in one way only, without backtracking."""
        parts = []
        for index in range(start, stop):
            parts.append(re.escape(self.symbols[index]))
            if index < stop - 1:
                parts.append(self.between if self.word_gap[index] else self.inner)
        return "".join(parts)


class _Ord:
    """A stretch of the quote without hyphen characters. From a place it can be read in one way only: a
    character of the text that is a hyphen character is never one of its symbols, so it is skipped where the
    rules allow it and ends the reading elsewhere. A word (or the part of a word that belongs to the stretch) is
    compared as a whole where it stands unbroken, character by character where it does not; the characters
    read are counted."""

    def __init__(self, parsed: Parsed, start: int, stop: int):
        self.parsed, self.size = parsed, stop - start
        self.parts, low = [], start
        for index in range(start, stop):
            if index == stop - 1 or parsed.word_gap[index]:
                self.parts.append("".join(parsed.symbols[low:index + 1]))
                low = index + 1

    def walk(self, text: str, place: int, n: int) -> tuple[int, int]:
        """(the end of the stretch or -1, characters read)."""
        began, html, hyphens, ignorecase = place, self.parsed.html, self.parsed.hyphens, self.parsed.ignorecase
        for number, part in enumerate(self.parts):
            if number:                                   # between two words
                if html:
                    if place >= n or (text[place] != " " and text[place] != "\n"):
                        return -1, place - began + 1
                    place += 1
                else:
                    found = _SPACES.match(text, place, n)
                    if found is None:
                        return -1, place - began + 1
                    place = found.end()
            if text.startswith(part, place, n):
                place += len(part)
                continue
            for index, symbol in enumerate(part):
                if index and place < n and text[place] in hyphens:      # one hyphen character, then white space
                    place += 1
                    if not html:
                        found = _SPACES.match(text, place, n)
                        if found is not None:
                            place = found.end()
                if place >= n:
                    return -1, place - began + 1
                char = text[place]
                if char != symbol and not (ignorecase and same_letter(symbol, char)):
                    return -1, place - began + 1
                place += 1
        return place, place - began


class _Run:
    """A stretch of the quote made of hyphen characters, with the gap before its first and after its last
    symbol. Only here a text can be read in more than one way; the open readings are bits of an integer:
    bit i of ``a`` = the first i symbols of the stretch are read, bit i of ``b`` = and a gap after them is
    open (its hyphen character is read, white space may follow)."""

    def __init__(self, parsed: Parsed, start: int, stop: int):
        self.html, self.hyphens = parsed.html, parsed.hyphens
        self.size = stop - start
        self.has_before, self.has_after = start > 0, stop < parsed.m
        direct, optional, word, literal = [], [], [], {}
        for gap in range(self.size + 1):
            if gap == 0 and not self.has_before:
                direct.append(0)                       # the stretch begins the quote: its first symbol stands at the start
            elif gap == self.size and not self.has_after:
                pass                                   # the stretch ends the quote: nothing follows
            elif parsed.word_gap[start - 1 + gap]:
                word.append(gap)
            else:
                direct.append(gap)
                optional.append(gap)
        for number in range(1, self.size + 1):
            literal.setdefault(parsed.symbols[start + number - 1], []).append(number)
        self.direct, self.optional, self.word = bits(direct, self.size + 1), bits(optional, self.size + 1), \
            bits(word, self.size + 1)
        self.literal = {char: bits(numbers, self.size + 1) for char, numbers in literal.items()}
        self.accept = 1 << self.size
        self.cost = self.size // 30 + 1

    def walk(self, text: str, place: int, n: int) -> tuple[int, int, int]:
        """(where the walk stopped, largest end of the stretch so far or -1, steps). With something after the
        stretch, the second value is the place of the next symbol, or -1."""
        a, b, best, started = 1, 0, -1, place
        direct, optional, word, literal, accept = self.direct, self.optional, self.word, self.literal, self.accept
        hyphens, html = self.hyphens, self.html
        while place < n:
            char = text[place]
            if char in hyphens:
                a, b = (((a & direct) | b) << 1) & literal.get(char, 0), a & optional
            elif html:
                if char != " " and char != "\n":
                    break
                a, b = 0, a & word
            elif char.isspace():
                a, b = 0, b | (a & word)
            else:
                break
            if not (a | b):
                return place, best if not self.has_after else -1, place - started + 1
            place += 1
            if a & accept:
                best = place
        if not self.has_after:
            return place, best, place - started + 1
        if place < n and ((a & accept & direct) | (b & accept)):
            return place, place, place - started + 1
        return place, -1, place - started + 1


class Matcher:
    """A quote, ready to be looked for in texts: ``search`` (the first place), ``finditer`` (every place from
    the left, none overlapping another), ``fullmatch`` (whether the whole text is one place) and ``sub`` (every
    place replaced), with the spans ``re`` gives for the regular expression ``pattern``. See the module text
    for the rules, the choice of the place and the run time."""

    def __init__(self, quote: str, *, html: bool = False, ignorecase: bool = False, mode: str = "hybrid",
                 budget: float = BUDGET):
        if mode not in ("hybrid", "bits"):
            raise ValueError(f"unknown mode {mode!r}")
        parsed = self.parsed = Parsed(quote, html, ignorecase)
        self.mode, self.budget, self.m = mode, budget, parsed.m
        self.work = 0                 # characters read by the last ``finditer`` (first stage and what follows)
        self.fallbacks = 0            # how often the first stage ran out of its budget
        if not parsed.m:
            return
        symbols, hyphens = parsed.symbols, parsed.hyphens
        self.segments, index = [], 0
        while index < parsed.m:
            stop, run = index, symbols[index] in hyphens
            while stop < parsed.m and (symbols[stop] in hyphens) == run:
                stop += 1
            self.segments.append(_Run(parsed, index, stop) if run else _Ord(parsed, index, stop))
            index = stop
        first = self.segments[0]
        self.anchor = re.compile(re.escape(symbols[0]) if isinstance(first, _Run)
                                 else parsed.source(0, min(first.size, ANCHOR)), parsed.flags)
        self.plain = len(self.segments) == 1 and not isinstance(first, _Run)   # no hyphen character in the quote
        # the symbols ``re.IGNORECASE`` compares only with themselves, and the space of the normalised search:
        # a character of a text whose case key is one of them would be taken for it there (``_normalised``)
        self._alone = {symbol for symbol in symbols if not cased(symbol)} | {" "}

    # -- what a caller written for ``re.Pattern`` reads ---------------------------------------------------------

    @property
    def pattern(self) -> str:
        """The source of the regular expression with the same places (the one used before this matcher). The
        product does not compile it: with hyphen characters in the quote it can take exponential time."""
        words = self.parsed.words
        if self.parsed.html:
            return "[ \n]".join("­?".join(re.escape(ch) for ch in word) for word in words)
        return r"\s+".join("(?:[-\\u00ad\\x02]\\s*)?".join(re.escape(ch) for ch in word) for word in words)

    @property
    def flags(self) -> int:
        return re.UNICODE | self.parsed.flags

    def finditer(self, text: str):
        for span in self.spans(text):
            yield Found(text, span)

    def search(self, text: str) -> Found | None:
        return next(self.finditer(text), None)

    def fullmatch(self, text: str) -> Found | None:
        if not self.m:
            return None if text else Found(text, (0, 0))
        return Found(text, (0, len(text))) if self.end_at(text, 0, len(text), whole=True) == len(text) else None

    def sub(self, replacement: str, text: str) -> str:
        """``text`` with every place replaced by ``replacement``, which is taken as it stands (``re`` reads a
        backslash in it as an instruction; such a replacement is refused here instead of being read otherwise)."""
        if "\\" in replacement:
            raise ValueError("the replacement is taken literally and may not hold a backslash")
        out, last = [], 0
        for start, end in self.spans(text):
            out += [text[last:start], replacement]
            last = end
        out.append(text[last:])
        return "".join(out)

    # -- from one start ---------------------------------------------------------------------------------------

    def end_at(self, text: str, start: int, n: int, whole: bool = False) -> int:
        """The largest end of a place that starts at ``start``, or -1. ``whole``: n if some reading ends at n."""
        place = start
        for segment in self.segments:
            if isinstance(segment, _Run):
                stopped, best, steps = segment.walk(text, place, n)
                self.work += steps * segment.cost
                if not segment.has_after:
                    return best if not whole or best == n else -1
                if best < 0:
                    return -1
                place = best
            else:
                place, read = segment.walk(text, place, n)
                self.work += read
                if place < 0:
                    return -1
        return place if not whole or place == n else -1

    # -- all places from the left -----------------------------------------------------------------------------

    def spans(self, text: str):
        """(start, end) of every place, from the left, none overlapping another."""
        if not self.m:
            yield from (found.span() for found in _EMPTY.finditer(text))
            return
        n, place = len(text), 0
        limit = self.budget * (n + self.m) + 64
        self.work = 0
        if self.mode == "hybrid":
            while self.work <= limit:
                found = self.anchor.search(text, place)
                if found is None:
                    return
                start = found.start()
                self.work += 1
                end = self.end_at(text, start, n)
                if end < 0:
                    place = start + 1
                else:
                    yield start, end
                    place = end
            self.fallbacks += 1
        if self.plain and self.mode != "bits" and self._foldable():
            found = self._normalised(text, place, n)
            if found is not None:
                yield from found
                return
        for start in self._starts(text, place, n):
            if start >= place:
                end = self.end_at(text, start, n)
                if end < 0:
                    raise AssertionError(f"exact start {start} has no place")
                yield start, end
                place = end

    # -- the exact starts for a quote without hyphen characters: normalise and search (linear) -----------------

    def _foldable(self) -> bool:
        """Under ``ignorecase`` the normalised search compares case keys. That is the rule of ``re`` for a
        symbol that is a cased letter, and for any other symbol whose case key is itself, as long as no other
        character of the text has that key (``_normalised`` looks at the text). A quote with a symbol that is
        neither goes the general way."""
        if not self.parsed.ignorecase:
            return True
        return all(cased(symbol) or case_key(symbol) == symbol for symbol in set(self.parsed.symbols))

    def _normalised(self, text: str, place: int, n: int):
        """The places from ``place`` on, found in the text with everything removed that the rules skip between
        two symbols of a quote without hyphen characters (one hyphen character with its white space between
        two other characters), and white space as one space: the quote is found there as it stands, and the
        places are mapped back. None when this text cannot be compared so (see ``_foldable``)."""
        parsed = self.parsed
        separator = _SEPARATOR_HTML if parsed.html else _SEPARATOR_PDF
        parts, normal_at, original_at, last, length = [], [], [], place, 0
        for found in separator.finditer(text, place):
            at = found.start()
            if at > last:
                parts.append(text[last:at])
                normal_at.append(length)
                original_at.append(last)
                length += at - last
            if found.lastgroup == "space":
                parts.append(" ")
                normal_at.append(length)
                original_at.append(at)
                length += 1
            last = found.end()
        if n > last:
            parts.append(text[last:n])
            normal_at.append(length)
            original_at.append(last)
        normal, wanted = "".join(parts), " ".join(parsed.words)
        if parsed.html:
            normal = normal.replace("\n", " ")
        if parsed.ignorecase:
            table = {}
            for char in set(normal):                # every different character of the text once
                key = case_key(char)
                if key != char:
                    if key in self._alone:          # ``re`` would not take this character for that symbol
                        return None
                    table[ord(char)] = key
            normal, wanted = normal.translate(table), "".join(map(case_key, wanted))
        self.work += n - place
        return self._found_in(normal, wanted, normal_at, original_at)

    @staticmethod
    def _found_in(normal: str, wanted: str, normal_at: list[int], original_at: list[int]):
        piece = 0

        def original(position: int) -> int:     # asked for rising positions only: one walk over the pieces
            nonlocal piece
            while piece + 1 < len(normal_at) and normal_at[piece + 1] <= position:
                piece += 1
            return original_at[piece] + position - normal_at[piece]
        at = normal.find(wanted)
        while at >= 0:
            yield original(at), original(at + len(wanted) - 1) + 1
            at = normal.find(wanted, at + len(wanted))

    # -- the exact starts in general: the open readings as bits, all ends at once ---------------------------------

    def _mask(self, char: str) -> int:
        try:
            return self._masks[char]
        except KeyError:
            mask = self._exact.get(char, 0)
            if self.parsed.ignorecase:
                mask |= self._folded.get(case_key(char), 0)
            self._masks[char] = mask
            return mask

    def _prepare_bits(self) -> None:
        parsed = self.parsed
        self._masks, exact, folded = {}, {}, {}
        for index, symbol in enumerate(parsed.symbols):
            if parsed.ignorecase and cased(symbol):
                folded.setdefault(case_key(symbol), []).append(index)
            else:
                exact.setdefault(symbol, []).append(index)
        self._exact = {symbol: bits(places, parsed.m) for symbol, places in exact.items()}
        self._folded = {key: bits(places, parsed.m) for key, places in folded.items()}
        self._inner = bits((index for index in range(parsed.m - 1) if not parsed.word_gap[index]), parsed.m)
        self._between = bits((index for index in range(parsed.m - 1) if parsed.word_gap[index]), parsed.m)
        last = self.segments[-1]
        if isinstance(last, _Run):      # the quote ends with a hyphen character: every such character may end it
            self._inject = (re.compile(re.escape(parsed.symbols[-1])), parsed.m - 1)
        else:                           # the quote ends with other symbols: their last few must stand there
            size = min(last.size, ANCHOR)
            self._inject = (re.compile("(?=" + parsed.source(parsed.m - size, parsed.m) + ")", parsed.flags),
                            parsed.m - size)

    def _starts(self, text: str, low: int, n: int) -> list[int]:
        """Every place >= low where a place of the quote starts. The text is walked from the right: bit i of
        ``a`` = the symbols i.. are read and symbol i stands at the current character; ``w`` = white space was
        read to the left of symbol i+1; ``c`` = a hyphen character (and white space) was read to the left of
        it."""
        if not hasattr(self, "_masks"):
            self._prepare_bits()
        inner, between, html, hyphens = self._inner, self._between, self.parsed.html, self.parsed.hyphens
        injector, bit = self._inject
        places = [found.start() for found in injector.finditer(text, low)]
        cost = self.m // 30 + 1
        a = w = c = 0
        place, at, starts = n, len(places) - 1, []
        while True:
            if not (a | w | c):
                if at < 0:
                    break
                place, a = places[at], 1 << bit
                at -= 1
                if a & 1:
                    starts.append(place)
                continue
            place -= 1
            if place < low:
                break
            char = text[place]
            previous = a >> 1
            new_a = self._mask(char) & ((previous & inner) | c | (w & between))
            if char in hyphens:
                new_c, new_w = (previous if html else (previous | w)) & inner, 0
            elif html:
                new_c, new_w = 0, (previous & between) if char == " " or char == "\n" else 0
            elif char.isspace():
                new_c, new_w = 0, w | previous
            else:
                new_c = new_w = 0
            if at >= 0 and places[at] == place:
                new_a |= 1 << bit
                at -= 1
            a, w, c = new_a, new_w, new_c
            self.work += cost
            if a & 1:
                starts.append(place)
        starts.reverse()
        return starts

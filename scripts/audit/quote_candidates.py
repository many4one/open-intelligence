#!/usr/bin/env python3
"""The quote matching of K3a (#198, 4.7): does the product's matcher find what the regular expression it replaced
found, and how long does it take?

The regular expression ``documents/source_text.quote_pattern`` returned before K3a is the specification (``TODAY``
below, kept here word for word; the product no longer compiles it): the matcher is right when it gives the same
spans for ``search``, ``finditer``, ``fullmatch`` and ``sub``, also with ``re.IGNORECASE`` (the deletion) and in
the HTML text extraction. The matcher itself is the product's (``documents/quote_match.py``, reached as the
product reaches it, through ``source_text.quote_pattern``); this file holds no second copy of it, only the
specification, two other candidates of the investigation, the comparison and the timings.

    uv run python scripts/audit/quote_candidates.py case                 # the case rules of ``re``, every code point
    uv run python scripts/audit/quote_candidates.py check [--rounds N] [--seed S]
    uv run python scripts/audit/quote_candidates.py time  [--json FILE] [--limit SECONDS] [--only FAMILY,…]
    PYTHONPATH=scripts/audit uv run pytest -p quote_candidates -q …      # the existing suite, every call of the
                                                                         # matcher compared with the specification

What is compared:

- ``spec``       the regular expression used before (exponential with runs of hyphens; what is to be found).
- ``regex``      candidate (a), not taken: the same expression with possessive quantifiers wherever the next
                 character of the quote is not a hyphen character. Still ``re``, still backtracking.
- ``reference``  candidate (b), not taken: the expression's automaton walked state by state in the expression's
                 own order of preference, every state at most once per start. Independent of the others; the
                 second reference.
- ``bits``       the product's matcher forced to its general way (all starts at once, the open readings as bits
                 of an integer), without the first stage.
- ``hybrid``     the product's matcher as the product uses it (candidate (c), taken by decision E-A).

How the quote is read: see ``documents/quote_match.py``.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import signal
import sys
import time

import _sre                      # the case rules ``re`` itself uses; checked against ``re`` by ``case``

from open_intelligence.documents import quote_match, source_text
from open_intelligence.documents.quote_match import case_key as _case_key

HTML_TEXT = source_text.HTML_TEXT
PRODUCT = source_text.quote_pattern    # kept here: as a pytest plugin this file puts ``Shadow`` in its place
PDF_HYPHENS = "-­\x02"
EMPTY = re.compile("")


def TODAY(quote: str, representation: str = "") -> re.Pattern:
    """``source_text.quote_pattern`` as it was before K3a (``e65bf29``), word for word: the specification."""
    words = quote.split()
    if representation == HTML_TEXT:
        return re.compile("[ \n]".join("\u00ad?".join(re.escape(ch) for ch in word) for word in words))
    parts = ["(?:[-\\u00ad\\x02]\\s*)?".join(re.escape(ch) for ch in word) for word in words]
    return re.compile(r"\s+".join(parts))


def spec(quote: str, representation: str = "", ignorecase: bool = False) -> re.Pattern:
    """The specification, as the callers built it (the deletion compiled it again with ``re.IGNORECASE``)."""
    pattern = TODAY(quote, representation)
    return re.compile(pattern.pattern, re.IGNORECASE) if ignorecase else pattern


def Parsed(quote: str, representation: str = "", ignorecase: bool = False) -> quote_match.Parsed:
    """The product's reading of a quote, for the two candidates of this file."""
    return quote_match.Parsed(quote, representation == HTML_TEXT, ignorecase)


def Matcher(quote: str, representation: str = "", ignorecase: bool = False, **forced) -> quote_match.Matcher:
    """The product's matcher: as the product makes it (``source_text.quote_pattern``), or with ``mode`` or
    ``budget`` forced to one of its ways."""
    if not forced:
        return PRODUCT(quote, representation, ignorecase=ignorecase)
    return quote_match.Matcher(quote, html=representation == HTML_TEXT, ignorecase=ignorecase, **forced)


# -- (a) the same pattern, possessive where nothing competes ------------------------------------------------------

def regex_candidate(quote: str, representation: str = "", ignorecase: bool = False) -> re.Pattern:
    parsed = Parsed(quote, representation, ignorecase)
    competing = "­?" if parsed.html else "(?:[-­\\x02]\\s*+)?"
    parts = []
    for index, symbol in enumerate(parsed.symbols):
        parts.append(re.escape(symbol))
        if index < parsed.m - 1:
            if parsed.word_gap[index]:
                parts.append(parsed.between)
            else:
                parts.append(competing if parsed.symbols[index + 1] in parsed.hyphens else parsed.inner)
    return re.compile("".join(parts), parsed.flags)


# -- (b) the automaton, state by state, in the pattern's order of preference --------------------------------------

class Reference:
    """What ``re`` does with today's pattern, without doing a state twice: from a start the alternatives are
    tried in the pattern's order (the optional hyphen first), and a state (symbols matched, place in the
    text) that was left without success is not entered again. Characters are compared by ``re`` itself."""

    def __init__(self, quote: str, representation: str = "", ignorecase: bool = False):
        self.parsed = Parsed(quote, representation, ignorecase)
        self.same = [re.compile(re.escape(symbol), self.parsed.flags) for symbol in self.parsed.symbols]
        self.known: dict = {}

    def eq(self, index: int, char: str) -> bool:
        key = (self.parsed.symbols[index], char)
        if key not in self.known:
            self.known[key] = self.same[index].fullmatch(char) is not None
        return self.known[key]

    def after(self, text: str, index: int, place: int) -> list[int]:
        """Where symbol ``index`` may end when ``index`` symbols end at ``place``; preferred way first."""
        parsed, n, out = self.parsed, len(text), []
        if parsed.word_gap[index - 1]:
            at = place
            if parsed.html:
                at += 1 if at < n and text[at] in " \n" else 0
            else:
                while at < n and text[at].isspace():
                    at += 1
            if at > place and at < n and self.eq(index, text[at]):
                out.append(at + 1)
            return out
        if place < n and text[place] in parsed.hyphens:
            at = place + 1
            if not parsed.html:
                while at < n and text[at].isspace():
                    at += 1
            if at < n and self.eq(index, text[at]):
                out.append(at + 1)
        if place < n and self.eq(index, text[place]):
            out.append(place + 1)
        return out

    def end_at(self, text: str, start: int, whole: bool = False) -> int:
        m, n = self.parsed.m, len(text)
        if start >= n or not self.eq(0, text[start]):
            return -1
        seen, stack = set(), [(1, start + 1)]
        while stack:
            index, place = stack.pop()
            if index == m:
                if not whole or place == n:
                    return place
                continue
            if (index, place) in seen:
                continue
            seen.add((index, place))
            stack.extend((index + 1, to) for to in reversed(self.after(text, index, place)))
        return -1

    def finditer(self, text: str):
        if not self.parsed.m:
            yield from (found.span() for found in EMPTY.finditer(text))
            return
        place = 0
        while place < len(text):
            end = self.end_at(text, place)
            if end < 0:
                place += 1
            else:
                yield place, end
                place = end

    def fullmatch(self, text: str) -> bool:
        return (not text) if not self.parsed.m else self.end_at(text, 0, whole=True) == len(text)


# -- the case rules, for every code point (``case`` only; the product looks at the characters of a text) -----------

_FOLD: dict = {}


def fold_table() -> dict:
    """str.translate table to the case key, for every character whose key is not itself."""
    if not _FOLD:
        for code in range(sys.maxunicode + 1):
            key = _case_key(chr(code))
            if key != chr(code):
                _FOLD[code] = key
        _FOLD[-1] = ""   # marks the table as built (never a code point)
    return _FOLD


_TRAP: set = set()


def _TRAPS() -> set:
    """Characters ``re`` does not treat as cased although another character has them as its case key: a
    quote with one of them is compared exactly, while its key would also find the other character. The
    product's normalised search steps aside when a text holds such a character (``Matcher._normalised``)."""
    if not _TRAP:
        for code in range(sys.maxunicode + 1):
            key = _case_key(chr(code))
            if key != chr(code) and not _sre.unicode_iscased(ord(key)):
                _TRAP.add(key)
        _TRAP.add("")
    return _TRAP


# -- checks: the case rules ---------------------------------------------------------------------------------------

def case(args) -> None:
    """For every character that can stand in a quote: the characters ``re.IGNORECASE`` finds for it are the
    ones the case key says. Run over every code point as text."""
    everything = "".join(chr(code) for code in range(sys.maxunicode + 1) if not 0xD800 <= code <= 0xDFFF)
    keys: dict = {}
    for char in everything:
        keys.setdefault(_case_key(char), []).append(char)
    wrong = checked = 0
    candidates = sorted({member for members in keys.values() if len(members) > 1 for member in members} | _TRAPS()
                        - {""})
    for symbol in candidates:
        found = set(re.compile(re.escape(symbol), re.IGNORECASE).findall(everything))
        expected = set(keys[_case_key(symbol)]) if _sre.unicode_iscased(ord(symbol)) else {symbol}
        checked += 1
        if found != expected:
            wrong += 1
            if wrong <= 10:
                print(f"U+{ord(symbol):04X} {symbol!r}: re finds {sorted(found)}, the key says {sorted(expected)}")
    uncased = random.Random(1).sample([c for c in everything if len(keys[_case_key(c)]) == 1], 2000)
    for symbol in uncased:
        found = set(re.compile(re.escape(symbol), re.IGNORECASE).findall(everything))
        checked += 1
        wrong += found != {symbol}
    spaces = [code for code in range(sys.maxunicode + 1) if chr(code).isspace() != (re.fullmatch(r"\s", chr(code)) is not None)]
    split = [code for code in range(sys.maxunicode + 1)
             if (("a" + chr(code) + "b").split() != ["a" + chr(code) + "b"]) != chr(code).isspace()]
    print(json.dumps({"python": sys.version.split()[0], "unicode": __import__("unicodedata").unidata_version,
                      "zeichen_mit_gross_klein_geprueft": len(candidates), "stichprobe_ohne": len(uncased),
                      "abweichungen": wrong, "gruppen_mit_mehr_als_zwei": sum(len(v) > 2 for v in keys.values()),
                      "fallen": sorted(f"U+{ord(c):04X}" for c in _TRAPS() - {""}),
                      "leerraum_isspace_ungleich_regex": spaces, "leerraum_split_ungleich_isspace": split},
                     ensure_ascii=False))
    if wrong or spaces or split:
        raise SystemExit(1)


# -- checks: the same spans as the pattern ------------------------------------------------------------------------

HAND = [
    # (quote, text, representation, what it shows)
    ("Kostendeckel von 10 Promille", "ein Kostendeckel   von\n10 Promille gilt", "", "white space between words"),
    ("Kostendeckel", "ein Kosten-\ndeckel gilt", "", "line-end hyphen"),
    ("Kostendeckel", "ein Kosten­deckel und Kosten\x02 deckel", "", "soft hyphen and U+0002"),
    ("Kosten-Nutzen", "die Kosten-Nutzen-Rechnung", "", "hyphen of the quote is required"),
    ("Kosten-Nutzen", "die KostenNutzen-Rechnung", "", "hyphen of the quote is required: not found without"),
    ("Kosten-Nutzen", "die Kosten--Nutzen und Kosten-\n-Nutzen und Kosten-­Nutzen", "", "hyphen and line-end hyphen"),
    ("Kosten-Nutzen", "die Kosten---Nutzen und Kosten----Nutzen", "", "three hyphens yes, four no"),
    ("KostenNutzen", "die Kosten-Nutzen und Kosten--Nutzen", "", "one hyphen may be skipped, two may not"),
    ("Ein- und Ausgaben", "die Ein- und Ausgaben, die Ein-\nund Ausgaben, die Ein--  und Ausgaben", "", "hyphen at a word end"),
    ("a - b", "a - b, a  -  b, a- b, a -b", "", "a hyphen as a word of its own"),
    ("- Punkt eins", "x\n- Punkt eins\n-- Punkt eins", "", "quote begins with a hyphen"),
    ("Renten-", "Renten- und Renten-- und Renten", "", "quote ends with a hyphen: the longest reading"),
    ("---", "a ------- b --­- c", "", "only hyphens"),
    ("-­-", "-­- und --­-- und -­­-", "", "mixed hyphen characters"),
    ("Straße", "STRASSE Straße STRAẞE straße", "", "ß, case-sensitive"),
    ("Kosten deckel", "Kosten-deckel Kosten -deckel Kosten- deckel Kosten  deckel", "", "hyphen is no white space"),
    ("größer als", "Seite 1 größer\x0cals Seite 2 größer als", "", "page break between words"),
    ("naïve Čeština 中文", "eine naïve\nČeština 中文 Probe", "", "characters of several bytes"),
    ("Kostendeckel von", "ein Kostendeckel von und Kostendeckel\nvon und Kostendeckel  von", HTML_TEXT, "HTML: one space or line break"),
    ("Kostendeckel", "ein Kosten­deckel und Kosten-deckel und Kosten­­deckel", HTML_TEXT, "HTML: soft hyphen only"),
    ("Kosten­deckel", "ein Kosten­deckel und Kostendeckel und Kosten­­deckel", HTML_TEXT, "HTML: soft hyphen in the quote"),
    ("a b", "a\tb a b a b a\nb a \nb", HTML_TEXT, "HTML: other white space does not count"),
    ("Altersvorsorgevertrag und Kosten", "Altersvorsorgevertrag undKosten, Altersvorsorgevertragund Kosten, "
     "Altersvorsorgevertrag und-Kosten, Altersvorsorge-\nvertrag  und Kos\x02ten", "", "word gap missing far in"),
    ("Altersvorsorgevertrag und Kosten", "Altersvorsorgevertrag undKosten, Altersvorsorgevertrag  und Kosten, "
     "Altersvorsorge­vertrag\nund Kosten", HTML_TEXT, "HTML: word gap missing or doubled far in"),
    ("", "abc", "", "empty quote"),
]
CASED = [("Straße und Maß", "STRASSE UND MASS, STRAßE UND MAß, STRAẞE UND MAẞ, straße und maß"),
         ("İstanbul ist", "istanbul IST, İSTANBUL İST, ıstanbul ıst, ISTANBUL IST"),
         ("Σίσυφος σς", "ΣΊΣΥΦΟΣ ΣΣ, σίσυφος σς, σίσυφοσ σσ, ςίςυφος ςς"),
         ("Kelvin K und k", "KELVIN K UND K, kelvin k und K"),
         ("Kosten-Nutzen", "KOSTEN-\nNUTZEN, kosten--nutzen, Kosten­-Nutzen")]


def spans_of(candidate, text: str) -> list:
    return [tuple(found) if isinstance(found, tuple) else found.span() for found in candidate.finditer(text)]


def positions(text: str, spans: list) -> list:
    """What the store derives from a span: byte offsets in UTF-8 and the page (form feeds before the start)."""
    return [(len(text[:start].encode("utf-8")), len(text[:end].encode("utf-8")),
             text.count("\f", 0, start) + 1 if "\f" in text else None) for start, end in spans]


def compare(quote: str, text: str, representation: str, ignorecase: bool, rng=None, with_spec=True) -> list[str]:
    """The differences between the pattern (or, without it, the reference) and every candidate."""
    reference = Reference(quote, representation, ignorecase)
    wanted = spans_of(spec(quote, representation, ignorecase), text) if with_spec else spans_of(reference, text)
    pattern = spec(quote, representation, ignorecase) if with_spec else None
    out = []
    made = {"reference": reference, "regex": regex_candidate(quote, representation, ignorecase),
            "hybrid": Matcher(quote, representation, ignorecase),
            "hybrid, exact starts at once": Matcher(quote, representation, ignorecase, budget=-1e9),
            "bits": Matcher(quote, representation, ignorecase, mode="bits")}
    pieces = [text] + [text[start:end] for start, end in wanted[:3]]
    if rng is not None and text:
        for _ in range(3):
            start = rng.randrange(len(text) + 1)
            pieces.append(text[start:rng.randrange(start, len(text) + 1)])
        pieces += [text[start:end + 1] for start, end in wanted[:2]] + [text[start:max(start, end - 1)]
                                                                       for start, end in wanted[:2]]
    for name, candidate in made.items():
        got = spans_of(candidate, text)
        if got != wanted:
            out.append(f"{name}: finditer {got} instead of {wanted}")
        elif positions(text, got) != positions(text, wanted):
            out.append(f"{name}: byte offsets or pages differ")
        if name != "reference" and name != "regex":
            first = candidate.search(text)
            first = first.span() if first else None
            if first != (wanted[0] if wanted else None):
                out.append(f"{name}: search {first} instead of {wanted[:1]}")
            if with_spec and candidate.sub("[X]", text) != pattern.sub("[X]", text):
                out.append(f"{name}: sub differs")
        for piece in pieces:
            want = (pattern.fullmatch(piece) is not None) if with_spec else reference.fullmatch(piece)
            have = candidate.fullmatch(piece)
            have = have if isinstance(have, bool) else have is not None
            if have != want:
                out.append(f"{name}: fullmatch({piece!r}) {have} instead of {want}")
    return out


PDF_ALPHABET = ["a", "a", "b", "b", "A", "-", "-", "-", "­", "\x02", " ", " ", "\n", "  ", "\x0c", "ß", "ẞ", "é",
                "É", "i", "İ", "ı", "σ", "ς", "Σ", "k", "K", "ſ", "s"]
HTML_ALPHABET = ["a", "a", "b", "b", "A", "­", "­", " ", " ", "\n", "\t", "-", "é", "É", "ß"]


def planted(rng, quote: str, html: bool, alphabet: list) -> str:
    """A text that holds the quote in one of the ways the pattern allows, with noise around and sometimes a
    change that should break it."""
    hyphens = "­" if html else PDF_HYPHENS
    out = []
    for word_number, word in enumerate(quote.split()):
        if word_number:
            out.append(rng.choice([" ", "\n"]) if html else rng.choice([" ", "\n", "  ", " \n ", "\x0c"]))
        for number, char in enumerate(word):
            if number and rng.random() < 0.3:
                out.append(rng.choice(hyphens) + ("" if html else rng.choice(["", "", "\n", " ", "\n  "])))
            out.append(char.swapcase() if rng.random() < 0.15 else char)
    text = "".join(out)
    if rng.random() < 0.3 and text:
        at = rng.randrange(len(text))
        text = text[:at] + rng.choice(alphabet) + text[at + rng.randrange(2):]
    noise = lambda: "".join(rng.choice(alphabet) for _ in range(rng.randrange(6)))  # noqa: E731
    return noise() + text + noise() + (text if rng.random() < 0.3 else "") + noise()


WORDS = ("Altersvorsorge Kosten-Nutzen-Rechnung Standarddepot Ein- und Ausgaben EU-Kommission Verwaltungskosten "
         "Geringverdiener Kostendeckel Riester-Rente Stellungnahme § 12 Abs. 3 – Anbieter Größe Maßnahme "
         "Verbraucherschutz Lobby-Register 2026 „Zitat“ Förderung - und Über-/Unterdeckung").split()


def realistic(rng) -> tuple[str, str]:
    """A longer text as ``pdftotext`` gives it (line breaks, words broken at line ends, pages), and a quote
    taken from its words, sometimes changed."""
    words = [rng.choice(WORDS) for _ in range(rng.randrange(40, 400))]
    start = rng.randrange(len(words) - 5)
    quote_words = words[start:start + rng.randrange(2, 40)]
    lines, line = [], ""
    for word in words:
        if len(line) + len(word) > 60:
            if len(word) > 6 and rng.random() < 0.4:
                cut = rng.randrange(2, len(word) - 2)
                line, word = line + " " + word[:cut] + rng.choice(["-", "-", "­", "\x02"]), word[cut:]
            lines.append(line.strip() + rng.choice(["\n", "\n", " \n", "\n\x0c", "\n\n"]))
            line = ""
        line += (rng.choice([" ", " ", "  "]) if line else "") + word
    text = "".join(lines) + line
    if rng.random() < 0.3:
        at = rng.randrange(len(quote_words))
        quote_words[at] = rng.choice(WORDS)
    quote = " ".join(quote_words)
    if rng.random() < 0.2:
        quote = quote.replace("-", "", 1)
    return quote, text


def check(args) -> None:
    rng = random.Random(args.seed)
    failures, counts = [], {"von Hand": 0, "klein, Zufall": 0, "klein, eingesetzt": 0, "lang": 0, "Fundstellen": 0}

    def one(kind, quote, text, representation, ignorecase, with_spec=True):
        found = compare(quote, text, representation, ignorecase, rng, with_spec)
        counts[kind] += 1
        counts["Fundstellen"] += len(spans_of(Reference(quote, representation, ignorecase), text))
        if found:
            failures.append((quote, text, representation, ignorecase, found))
    for quote, text, representation, _ in HAND:
        for ignorecase in (False, True):
            one("von Hand", quote, text, representation, ignorecase)
    for quote, text in CASED:
        one("von Hand", quote, text, "", True)
        one("von Hand", quote, text, "", False)
    for _ in range(args.rounds):
        html = rng.random() < 0.3
        alphabet = HTML_ALPHABET if html else PDF_ALPHABET
        representation, ignorecase = HTML_TEXT if html else "", rng.random() < 0.4
        quote = "".join(rng.choice(alphabet) for _ in range(rng.randrange(1, 9)))
        if rng.random() < 0.5:
            one("klein, Zufall", quote, "".join(rng.choice(alphabet) for _ in range(rng.randrange(0, 28))),
                representation, ignorecase)
        else:
            one("klein, eingesetzt", quote, planted(rng, quote, html, alphabet), representation, ignorecase)
    for _ in range(args.rounds // 200):
        quote, text = realistic(rng)
        one("lang", quote, text, "", rng.random() < 0.3)
    # quotes longer than the piece that finds the starts, mostly letters: breaks behind that piece
    counts["mittel, eingesetzt"] = 0
    for _ in range(args.rounds // 10):
        html = rng.random() < 0.3
        alphabet = ["a", "b", "c", "A", "a", "b", " ", " ", "\n", "é", "ß", "­"] + ([] if html else ["-", "\x02", "  "])
        quote = "".join(rng.choice(alphabet) for _ in range(rng.randrange(13, 70)))
        text = planted(rng, quote, html, alphabet + ["", "", ""])
        if text and rng.random() < 0.6:        # one character less or one more, anywhere
            at = rng.randrange(len(text))
            text = text[:at] + (rng.choice(alphabet) if rng.random() < 0.3 else "") + text[at + rng.randrange(2):]
        one("mittel, eingesetzt", quote, text, HTML_TEXT if html else "", rng.random() < 0.4)
    # runs of hyphen characters too long for the pattern: the candidates against the second reference
    for _ in range(args.rounds // 100):
        html = rng.random() < 0.3
        hyphens = "­" if html else PDF_HYPHENS
        size = rng.randrange(10, 60)
        quote = "".join(rng.choice(hyphens + hyphens + ("" if html else " ") + "a") for _ in range(size))
        text = "".join(rng.choice(hyphens + hyphens + " a") for _ in range(rng.randrange(size, 4 * size)))
        counts.setdefault("lange Folgen (gegen zweite Referenz)", 0)
        one("lange Folgen (gegen zweite Referenz)", quote, text, HTML_TEXT if html else "", False, with_spec=False)
    print(json.dumps({"startwert": args.seed, **counts, "abweichungen": len(failures)}, ensure_ascii=False))
    for quote, text, representation, ignorecase, found in failures[:12]:
        print(f"quote={quote!r} text={text!r} html={representation == HTML_TEXT} ignorecase={ignorecase}")
        for line in found[:4]:
            print("   ", line)
    if failures:
        raise SystemExit(1)


# -- the existing suite with the candidate, compared with the pattern on every call -------------------------------

def _span(found):
    return found.span() if found else None


class Shadow:
    """Stands where the product's matcher stands. Every call is answered by the matcher (as the product makes
    it, and forced past its first stage) and compared with the specification; a difference fails the call."""
    calls = {"search": 0, "finditer": 0, "fullmatch": 0, "sub": 0, "fundstellen": 0}

    def __init__(self, quote, representation="", ignorecase=False):
        self.spec = spec(quote, representation, ignorecase)
        self.candidate = Matcher(quote, representation, ignorecase)
        self.pattern = self.candidate.pattern
        if self.pattern != self.spec.pattern or self.candidate.flags != self.spec.flags:
            raise AssertionError("the matcher names another expression or other flags than the specification")
        self.forced = Matcher(quote, representation, ignorecase, budget=-1e9)

    def _same(self, what, got, wanted):
        Shadow.calls[what] += 1
        if got != wanted:
            raise AssertionError(f"quote candidate differs from the pattern in {what}: {got} instead of {wanted} "
                                 f"for {self.pattern[:200]!r}")

    def finditer(self, text):
        wanted = [found.span() for found in self.spec.finditer(text)]
        self._same("finditer", spans_of(self.candidate, text), wanted)
        if spans_of(self.forced, text) != wanted:
            raise AssertionError("quote candidate (exact starts) differs from the pattern in finditer")
        Shadow.calls["fundstellen"] += len(wanted)
        return iter([quote_match.Found(text, span) for span in wanted])

    def search(self, text):
        found = self.spec.search(text)
        wanted = found.span() if found else None
        self._same("search", _span(self.candidate.search(text)), wanted)
        if _span(self.forced.search(text)) != wanted:
            raise AssertionError("quote candidate (exact starts) differs from the pattern in search")
        Shadow.calls["fundstellen"] += found is not None
        return quote_match.Found(text, wanted) if found else None

    def fullmatch(self, text):
        wanted = self.spec.fullmatch(text) is not None
        self._same("fullmatch", self.candidate.fullmatch(text) is not None, wanted)
        Shadow.calls["fundstellen"] += wanted
        return quote_match.Found(text, (0, len(text))) if wanted else None

    def sub(self, replacement, text):
        wanted = self.spec.sub(replacement, text)
        self._same("sub", self.candidate.sub(replacement, text), wanted)
        if self.forced.sub(replacement, text) != wanted:
            raise AssertionError("quote candidate (exact starts) differs from the pattern in sub")
        Shadow.calls["fundstellen"] += wanted != text
        return wanted


def pytest_configure(config):
    """As a pytest plugin: the callers of ``quote_pattern`` and the deletion's patterns get ``Shadow``."""
    from open_intelligence.knowledge import erasure

    def patterns(wordings):
        return [Shadow(wording, "", True) for wording in sorted({" ".join((w or "").split()) for w in wordings})
                if len(wording) >= erasure.MIN_REUSE_CHARS]
    source_text.quote_pattern = lambda quote, representation="", *, ignorecase=False: \
        Shadow(quote, representation, ignorecase)
    from open_intelligence.cases import report
    report.quote_pattern = source_text.quote_pattern
    erasure.patterns = patterns


def pytest_unconfigure(config):
    import os
    out = os.environ.get("OI_QUOTE_SHADOW_JSON")
    if out:
        # one file per process (xdist or not): the calls of this process
        with open(f"{out}.{os.getpid()}", "w") as handle:
            json.dump(Shadow.calls, handle)


# -- times ----------------------------------------------------------------------------------------------------------

class TooLong(Exception):
    pass


def timed(work, limit: float, repeat: int = 3):
    """Median seconds of ``work()``, or None when one run takes longer than ``limit`` (the run is stopped).
    Every run builds its matcher anew and starts without compiled patterns and without remembered case keys."""
    def stop(*_):
        raise TooLong
    previous = signal.signal(signal.SIGALRM, stop)
    times = []
    try:
        for _ in range(repeat):
            re.purge()                 # a first use: no compiled pattern is kept between the runs,
            _case_key.cache_clear()    # and no case key the matcher looked up
            signal.setitimer(signal.ITIMER_REAL, limit)
            started = time.perf_counter()
            work()
            times.append(time.perf_counter() - started)
            signal.setitimer(signal.ITIMER_REAL, 0)
            if times[-1] > limit / 3:
                break
    except TooLong:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    return sorted(times)[len(times) // 2]


def _prose(rng, size: int) -> str:
    out, length = [], 0
    while length < size:
        word = rng.choice(WORDS)
        out.append(word)
        length += len(word) + 1
    return " ".join(out)[:size]


def families():
    """name -> (text of n characters, quote of about m characters, what it stresses). All deterministic."""
    def hyphens(n, m):            # the family of the audit (B-10): lines of hyphens, each one too short for the quote
        return (("-" * (m - 1) + "x") * (n // m + 1))[:n], "-" * m

    def hyphens_found(n, m):
        return "-" * n, "-" * m

    def separators(n, m):         # the three hyphen characters and white space, mixed
        unit_t, unit_q = "-­ \x02\n-", "-­\x02"
        return (unit_t * (n // len(unit_t) + 1))[:n], (unit_q * (m // 3 + 1))[:m]

    def spaces(n, m):             # long white space (growing with the text), quote of single-letter words
        gap = max(1, int(n ** 0.5) // 2)
        return (("a" + " " * gap) * (n // (gap + 1) + 1))[:n - 1] + "b", ("a " * (m // 2))[:m].strip() + " c"

    def one_required(n, m):       # one letter in the text; the quote needs one hyphen, near its end
        return "a" * n, "a" * (m - 2) + "-a"

    def own_hyphens(n, m):        # the quote has hyphens, the text two where the quote has one; fails at the end
        return ("ab--" * (n // 4 + 1))[:n], ("ab-" * (m // 3))[:m] + "c"

    def periodic(n, m):           # no hyphen characters at all: one letter, the quote ends differently
        return "a" * n, "a" * (m - 1) + "b"

    def both_ways(n, m):          # every hyphen of the text can be read both ways; quote with and without hyphens
        rng = random.Random(m)
        quote = "".join("a-" if rng.random() < 0.5 else "a" for _ in range(m))[:m - 1] + "b"
        return ("a-" * (n // 2 + 1))[:n], quote

    def prose_found(n, m):        # ordinary text, the quote stands near its end
        text = _prose(random.Random(7), n)
        start = max(0, n - m - 200)
        start = text.find(" ", start) + 1
        return text, text[start:start + m].strip()

    def prose_missing(n, m):      # ordinary text, the quote differs in its last word
        text, quote = prose_found(n, m)
        return text, quote[:-1] + ("x" if quote[-1] != "x" else "y")

    def prose_wrapped(n, m):      # ordinary text broken into lines with line-end hyphens, quote unbroken
        text, quote = prose_found(n, m)
        rng, out, at = random.Random(11), [], 0
        while at < len(text):
            step = rng.randrange(50, 70)
            piece = text[at:at + step]
            at += step
            out.append(piece + ("-\n" if piece[-1:].isalpha() and text[at:at + 1].isalpha() else "\n"))
        return "".join(out), quote
    return {"Bindestrichfolge, nicht gefunden": hyphens, "Bindestrichfolge, gefunden": hyphens_found,
            "Trennzeichenfolge gemischt": separators, "Leerraumfolgen": spaces,
            "Zitat mit eigenen Bindestrichen": own_hyphens, "ein Buchstabe (ohne Trennzeichen)": periodic,
            "ein Buchstabe, Zitat mit einem Pflichtbindestrich": one_required,
            "jeder Bindestrich doppeldeutig": both_ways, "Fließtext, gefunden": prose_found,
            "Fließtext, nicht gefunden": prose_missing, "Fließtext mit Zeilentrennung": prose_wrapped}


def operations(kind: str, quote: str, text: str):
    """name -> callable for the four uses: new quote (finditer), stored quote (fullmatch of its span), source
    mark (search), deletion (sub with IGNORECASE)."""
    def make(ignorecase):
        if kind == "spec":
            return spec(quote, "", ignorecase)
        if kind == "regex":
            return regex_candidate(quote, "", ignorecase)
        if kind == "reference":
            return Reference(quote, "", ignorecase)
        return Matcher(quote, "", ignorecase) if kind == "hybrid" else Matcher(quote, "", ignorecase, mode=kind)

    def new_quote():
        return spans_of(make(False), text)

    def mark():
        made = make(False)
        if hasattr(made, "search"):
            found = made.search(text)
            return found.span() if found is not None else None
        return next(iter(spans_of(made, text)), None)

    def deletion():
        return make(True).sub("[gelöscht]", text)
    out = {"Prüfung (finditer)": new_quote, "Quellenmarke (search)": mark}
    if kind != "reference":       # the second reference gives spans only
        out["Löschung (sub, IGNORECASE)"] = deletion
    return out


def times(args) -> None:
    found = families()
    only = [part.strip() for part in args.only.split(",")] if args.only else None
    kinds = args.kinds.split(",")
    series = {"n wächst, m = 1.000": [(n, 1000) for n in (2_000, 10_000, 100_000, 1_000_000)],
              "m wächst, n = 100.000": [(100_000, m) for m in (100, 1_000, 10_000, 50_000)],
              "n und m wachsen gemeinsam (m = n/2)": [(n, n // 2) for n in (3_125, 6_250, 12_500, 25_000, 50_000,
                                                                           100_000, 200_000)],
              "P7: 10.000 Zeichen": [(10_000, 10_000), (10_000, 5_000), (10_000, 100)]}
    rows = []
    for family, build in found.items():
        if only and not any(part in family for part in only):
            continue
        for label, sizes in series.items():
            dead = set()
            for n, m in sizes:
                text, quote = build(n, m)
                row = {"familie": family, "reihe": label, "n": len(text), "m": len(quote)}
                results = {}
                for kind in kinds:
                    for name, work in operations(kind, quote, text).items():
                        key = f"{kind}: {name}"
                        if (kind, name) in dead:
                            row[key] = None
                            continue
                        seconds = timed(work, args.limit)
                        row[key] = seconds
                        if seconds is None:
                            dead.add((kind, name))   # larger sizes of the series are not tried again
                        else:
                            results.setdefault(name, {})[kind] = work()
                for name, by_kind in results.items():
                    first = next(iter(by_kind.values()))
                    if any(value != first for value in by_kind.values()):
                        row.setdefault("ungleich", []).append(name)
                # the stored quote: fullmatch of the first span found (by the hybrid candidate)
                span = Matcher(quote).search(text)
                if span:
                    piece = span.group()
                    def stored(kind):
                        made = (spec(quote) if kind == "spec" else regex_candidate(quote) if kind == "regex"
                                else Reference(quote) if kind == "reference" else Matcher(quote) if kind == "hybrid"
                                else Matcher(quote, mode=kind))
                        return made.fullmatch(piece)
                    for kind in kinds:
                        row[f"{kind}: Bestand (fullmatch)"] = timed(lambda kind=kind: stored(kind), args.limit)
                rows.append(row)
                shown = " ".join(f"{key.split(':')[0][:4]}/{key.split(': ')[1][:4]}="
                                 + ("—" if value is None else f"{value * 1000:.1f}") for key, value in row.items()
                                 if ": " in key)
                print(f"{family} | {label} | n={row['n']} m={row['m']} | {shown}"
                      + (f" | UNGLEICH {row['ungleich']}" if row.get("ungleich") else ""), flush=True)
                if args.json:
                    with open(args.json, "w") as handle:
                        json.dump({"python": sys.version.split()[0], "limit_s": args.limit, "rows": rows}, handle,
                                  indent=1, ensure_ascii=False)


def report(args) -> None:
    """Markdown tables from the rows of ``time --json``: the 10,000-character inputs of P7, and how the time
    grows when text and quote grow together (the factor per doubling tells linear from n·m)."""
    with open(args.json) as handle:
        rows = json.load(handle)["rows"]
    kinds = [kind for kind in ("spec", "regex", "reference", "bits", "hybrid")
             if any(key.startswith(kind + ": ") for row in rows for key in row)]

    def worst(row, kind):
        """The slowest of the uses of one kind in a row (ms); None when one did not end in time."""
        values = [value for key, value in row.items() if key.startswith(kind + ": ")]
        return None if not values or any(value is None for value in values) else max(values) * 1000

    def shown(value):
        return "über Grenze" if value is None else f"{value:.1f}"
    unequal = [row for row in rows if row.get("ungleich")]
    print(f"Zeilen: {len(rows)}; Zeilen mit ungleichen Ergebnissen der Kandidaten: {len(unequal)}\n")
    print("**Eingaben von 10.000 Zeichen (langsamste der vier Verwendungen, ms)**\n")
    print("| Familie | n | m | " + " | ".join(kinds) + " |\n|---|---:|---:|" + "---:|" * len(kinds))
    for row in rows:
        if row["reihe"].startswith("P7"):
            print(f"| {row['familie']} | {row['n']} | {row['m']} | "
                  + " | ".join(shown(worst(row, kind)) for kind in kinds) + " |")
    for label in sorted({row["reihe"] for row in rows if not row["reihe"].startswith("P7")}):
        print(f"\n**{label} (langsamste Verwendung, ms; in Klammern der Faktor zur vorigen Größe)**\n")
        families_ = list(dict.fromkeys(row["familie"] for row in rows if row["reihe"] == label))
        by_family = {family: [row for row in rows if row["reihe"] == label and row["familie"] == family]
                     for family in families_}
        # the sizes as asked for (a family may give a quote one character longer or shorter)
        sizes = [(round(row["n"], -2), round(row["m"], -1)) for row in max(by_family.values(), key=len)]
        for kind in kinds:
            print(f"\n{kind}\n\n| Familie | " + " | ".join(f"n≈{n:,} m≈{m:,}".replace(",", ".") for n, m in sizes)
                  + " |\n|---|" + "---:|" * len(sizes))
            for family in families_:
                cells, before = [], None
                for row in by_family[family]:
                    value = worst(row, kind)
                    factor = f" ({value / before:.1f}×)" if value and before and before > 0.5 else ""
                    cells.append(shown(value) + factor)
                    before = value
                print(f"| {family} | " + " | ".join(cells) + " |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    report_ = commands.add_parser("report")
    report_.add_argument("json")
    commands.add_parser("case")
    check_ = commands.add_parser("check")
    check_.add_argument("--rounds", type=int, default=20000)
    check_.add_argument("--seed", type=int, default=198)
    time_ = commands.add_parser("time")
    time_.add_argument("--json")
    time_.add_argument("--limit", type=float, default=5.0)
    time_.add_argument("--only")
    time_.add_argument("--kinds", default="spec,regex,reference,bits,hybrid")
    args = parser.parse_args()
    {"case": case, "check": check, "time": times, "report": report}[args.command](args)


if __name__ == "__main__":
    main()

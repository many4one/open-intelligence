"""K3a (audit II, finding B-10; implementation order #198 version 2.1, section 4.7): acceptance test T7 (a) and
criterion P7, the time the quote matching and the Markdown patterns take. Regression tests, red on the starting
point ``e65bf29``.

P7: linear in the length of the text plus the length of the quote, and an input of 10,000 characters takes less
than 100 ms. One deviation is accepted (decision E-A of the project owner to #198): a quote that itself holds
hyphen characters (``-``, U+00AD, U+0002) may take time with text × quote; the 100 ms hold for it as well. It holds for the four uses of the quote matching, each reached here through the function the product
calls:

- **Prüfung** of a new quote: ``KnowledgeStore._check_quote`` (all places, the first one counts);
- **Bestandsprüfung** of a stored quote: ``KnowledgeStore._verify_quote`` (the stored span, nothing else);
- **Quellenmarke** of an article: ``knowledge.marks.resolve`` (the first place);
- **Löschung**: ``erasure.patterns`` and ``erasure.erase_text`` (every place, in any case).

Every measurement runs in a child process of its own, each use under a time limit of its own, so that today's
exponential cases end the measurement and not the suite. Nothing is read from a store: the text is handed to
the functions where they would read it (``read_text``, ``stored_text``), because only the matching is measured.

Three kinds of test:

- ``test_an_input_of_10000_characters_…`` and ``test_a_markdown_line_of_10000_characters_…``: the 100 ms of
  P7, measured as a first use (no compiled pattern is kept between the runs; a later matching that keeps
  something of its own between calls is to be emptied in ``bounded`` as well).
- ``test_the_time_grows_no_faster_than_…``: text **and** quote four times as long (both together, since a
  matching that needs text × quote passes every series in which only one of them grows) may take at most eight
  times as long. Linear is four times, text × quote is sixteen times. Measured without the first run, so that
  compiling a pattern does not hide how the matching grows. A passed measurement is not a proof of a linear run
  time; that is argued from the algorithm (``documents/quote_match.py``). For the quote matching this holds for
  quotes without hyphen characters, and for the Markdown patterns.
- ``test_a_quote_with_hyphen_characters_grows_no_faster_than_text_times_quote``: the accepted deviation, with
  its own bound.

On ``e65bf29`` the tests named in ``RED_ON_E65BF29`` below failed at their assertions (too slow, or not ended within
the limit). Work package 2 replaced the matching and the Markdown patterns; since then every test here holds, and
none carries an expected-failure mark any more.
"""

import functools
import json
import subprocess
import sys

import pytest

P7_SECONDS = 0.1       # P7: an input of 10,000 characters
P7_LIMIT = 1.0         # a use that has not ended after this long is stopped (ten times P7)
GROWTH_LIMIT = 2.0     # the same for the larger inputs of the growth tests
GROWTH = 8.0           # four times the input: at most this many times the time (linear 4, text × quote 16)
PRODUCT_GROWTH = 32.0  # the same for a quote with hyphen characters (text × quote 16, and the same tolerance of 2)
PRODUCT_LIMIT = 10.0   # and the time after which such a use is stopped on the larger inputs
FLOOR = 0.005          # seconds below which a time is not compared (too short to tell a factor)

CHILD = r'''
import json, re, signal, sys, time, types

from open_intelligence.cases import report
from open_intelligence.documents import quote_match
from open_intelligence.knowledge import articles, erasure, marks
from open_intelligence.knowledge.store import KnowledgeStore

SHY, STX = "­", "\x02"


class Stop(BaseException):          # not an Exception: nothing in the product may swallow the limit
    pass


def quote_cases(n, m):
    """name -> (text of about n characters, quote of about m characters, stored span). Deterministic."""
    def hyphen_lines():             # lines of hyphens, each one character too short for the quote (B-10)
        return (("-" * (m - 1) + "x") * (n // m + 1))[:n], "-" * m, (0, m - 1)

    def hyphen_run():               # one long run of hyphens, the quote stands in it
        return "-" * n, "-" * m, (0, m)

    def separators():               # runs of U+00AD and U+0002, each one character too short for the quote
        half = m // 2
        return (((SHY * (half - 1) + STX * (half - 1) + " ") * (n // m + 1))[:n], SHY * half + STX * half,
                (0, 2 * half - 2))

    def white_space():              # long white space; a quote of one-letter words that ends differently
        return ("a" + " " * 99) * (n // 100), ("a " * (m // 2))[:m - 2] + " b", (0, n // 2)

    def own_hyphens():              # the quote has hyphens of its own, the text two where the quote has one
        return ("ab--" * (n // 4 + 1))[:n], ("ab-" * (m // 3))[:m - 1] + "c", (0, m)

    def one_letter():               # no hyphen character at all; the quote ends differently
        return "a" * n, "a" * (m - 1) + "b", (0, m)

    def required_hyphen():          # as before, but the quote needs one hyphen near its end
        return "a" * n, "a" * (m - 2) + "-a", (0, m)

    def wrapped_prose():            # ordinary text with words broken at line ends; the quote stands near its end
        words = ("Altersvorsorge Kosten-Nutzen-Rechnung Standarddepot Ein- und Ausgaben Verwaltungskosten "
                 "Geringverdiener Kostendeckel Riester-Rente Stellungnahme Anbieter Verbraucherschutz").split()
        plain = " ".join(words[(i * 7) % len(words)] for i in range(n // 8))[:n]
        start = plain.find(" ", max(0, len(plain) - m - 200)) + 1
        quote = " ".join(plain[start:start + m].split())
        lines, at = [], 0
        while at < len(plain):
            piece = plain[at:at + 61]
            at += 61
            lines.append(piece + ("-\n" if piece[-1:].isalpha() and plain[at:at + 1].isalpha() else "\n"))
        text = "".join(lines)
        return text, quote, (0, min(len(text), m))
    return {"Bindestrichlinien": hyphen_lines, "Bindestrichfolge": hyphen_run, "Trennzeichenfolge": separators,
            "Leerraum": white_space, "Zitat mit eigenen Bindestrichen": own_hyphens, "ein Buchstabe": one_letter,
            "ein Buchstabe, Pflichtbindestrich": required_hyphen, "Fließtext mit Zeilentrennung": wrapped_prose}


def quote_uses(text, quote, span):
    stored = types.SimpleNamespace(read_text=lambda version: text,
                                   text_version=lambda version: {"representation": ""})
    row = {"quote_status": "verified", "text_version": 1, "quote": " ".join(quote.split()),
           "char_start": span[0], "char_end": span[1]}
    marks.documents = lambda ctx, case: {"S1": {"label": "S1", "sha256": "0" * 64, "link": ""}}
    version = {"id": 1, "sha256": "0" * 64, "representation": "", "tool": "test", "tool_version": "0"}
    knowledge = types.SimpleNamespace(ctx=None, authority=None,
                                      stored_text=lambda sha, pointer, purpose: (version, text))
    body = '[[S1 > "' + quote + '"]]'
    return {"Prüfung": lambda: KnowledgeStore._check_quote(text, quote),
            "Bestandsprüfung": lambda: KnowledgeStore._verify_quote(stored, row),
            "Quellenmarke": lambda: marks.resolve(knowledge, body, "fall"),
            "Löschung": lambda: erasure.erase_text(erasure.patterns([quote]), text)}


def markdown_uses(n):
    renderer = report.Renderer(None, None, "lesefassung")
    heading = "# x" + " " * (n - 4) + "y"
    separator = ["| a |", "|" + " -" * (n // 2 - 1) + "x"]
    return {"Überschrift": lambda: report.markdown_blocks([heading], 1),
            "Tabellentrenner": lambda: report.markdown_blocks(separator, 1),
            "fett": lambda: renderer.inline("**a" * (n // 3), 1),
            "kursiv": lambda: renderer.inline("*a " * (n // 3), 1),
            "Kennung": lambda: articles.LABEL.search("x" + " " * (n - 2) + "y"),
            "Artikel lesen": lambda: articles.read("# Titel" + " " * (n - 8) + "y\n\nText.\n")}


def bounded(work, limit, cold):
    """The shortest of up to three runs in seconds, or None when a run did not end within the limit. ``cold``:
    every run starts without compiled patterns, as a request does that sees the quote for the first time."""
    def stop(*_):
        raise Stop
    signal.signal(signal.SIGALRM, stop)
    best = None
    for _ in range(3):
        if cold:
            re.purge()
            quote_match.case_key.cache_clear()      # what the matcher keeps between calls: looked-up case keys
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


wanted = json.loads(sys.argv[1])
if wanted["kind"] == "markdown":
    uses = markdown_uses(wanted["n"])
else:
    uses = quote_uses(*quote_cases(wanted["n"], wanted["m"])[wanted["case"]]())
print(json.dumps({name: bounded(work, wanted["limit"], wanted["cold"]) for name, work in uses.items()}))
'''

QUOTE_USES = ("Prüfung", "Bestandsprüfung", "Quellenmarke", "Löschung")
MARKDOWN_USES = ("Überschrift", "Tabellentrenner", "fett", "kursiv", "Kennung", "Artikel lesen")


@functools.lru_cache(maxsize=None)
def measured(kind: str, case: str, n: int, m: int, limit: float, cold: bool) -> dict:
    """Seconds per use (None: not ended within the limit), measured once per input in a child process."""
    wanted = json.dumps({"kind": kind, "case": case, "n": n, "m": m, "limit": limit, "cold": cold})
    done = subprocess.run([sys.executable, "-c", CHILD, wanted], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


# -- P7: an input of 10,000 characters takes less than 100 ms ------------------------------------------------------

# (case, length of the quote): the text has 10,000 characters. Measured as a first use (no compiled pattern).
P7_INPUTS = (("Bindestrichlinien", 60), ("Bindestrichfolge", 60), ("Trennzeichenfolge", 60), ("Leerraum", 100),
             ("Zitat mit eigenen Bindestrichen", 60), ("ein Buchstabe", 2_000),
             ("ein Buchstabe, Pflichtbindestrich", 2_000), ("Fließtext mit Zeilentrennung", 300),
             ("Fließtext mit Zeilentrennung", 10_000))
SEARCHING = ("Prüfung", "Quellenmarke", "Löschung")       # the uses that look for the quote in the whole text
# What did not hold on e65bf29 (measured there with the regular expression; kept as the record of the red proofs,
# no test reads it): the 100 ms for these (case, use) and (case, length of the quote, use) …
RED_ON_E65BF29 = {
    *((case, use) for case in ("Bindestrichlinien", "Trennzeichenfolge", "Zitat mit eigenen Bindestrichen",
                               "ein Buchstabe", "ein Buchstabe, Pflichtbindestrich") for use in SEARCHING),
    ("Bindestrichfolge", "Bestandsprüfung"),      # a stored quote of hyphens, standing where it was found
    ("Fließtext mit Zeilentrennung", 10_000, "Löschung"),     # compiling the pattern twice took that long
}
# … and, near the limit there, a quote of 10,000 characters that stands in the text (compiling the expression
# alone took about 100 ms): ("Fließtext mit Zeilentrennung", 10_000, Prüfung | Bestandsprüfung | Quellenmarke).


@pytest.mark.parametrize("case, m, use", [pytest.param(case, m, use, id=f"{case}, Zitat {m}, {use}")
                                          for case, m in P7_INPUTS for use in QUOTE_USES])
def test_an_input_of_10000_characters_is_matched_in_less_than_100_ms(case, m, use):
    seconds = measured("quote", case, 10_000, m, P7_LIMIT, True)[use]
    assert seconds is not None, f"{use} had not ended after {P7_LIMIT} s"
    assert seconds < P7_SECONDS, f"{use} took {seconds * 1000:.0f} ms"


# on e65bf29 the 100 ms did not hold for Überschrift, kursiv and Artikel lesen, and Kennung was near the limit
@pytest.mark.parametrize("use", MARKDOWN_USES)
def test_a_markdown_line_of_10000_characters_is_read_in_less_than_100_ms(use):
    seconds = measured("markdown", "", 10_000, 0, P7_LIMIT, True)[use]
    assert seconds is not None, f"{use} had not ended after {P7_LIMIT} s"
    assert seconds < P7_SECONDS, f"{use} took {seconds * 1000:.0f} ms"


# -- P7: linear, text and quote growing together ---------------------------------------------------------------------

def grows_linearly(use: str, small, large, sizes: str) -> None:
    assert small is not None, f"{use} had not ended after {GROWTH_LIMIT} s on the smaller input ({sizes})"
    assert large is not None, f"{use} had not ended after {GROWTH_LIMIT} s on the larger input ({sizes})"
    assert large <= GROWTH * max(small, FLOOR), \
        f"{use}: four times the input took {large / max(small, 1e-9):.1f} times as long " \
        f"({small * 1000:.1f} ms, then {large * 1000:.1f} ms; {sizes})"


GROWTH_SIZES = ((25_000, 12_500), (100_000, 50_000))      # (text, quote): both four times as long
# the cases whose quote holds no hyphen character: linear in text + quote
PLAIN_QUOTES = ("Leerraum", "ein Buchstabe")
# the cases whose quote holds hyphen characters (in the prose the quote has „Kosten-Nutzen-Rechnung“, „Ein-“ and
# „Riester-Rente“): the accepted deviation
HYPHEN_QUOTES = ("Bindestrichlinien", "Bindestrichfolge", "Trennzeichenfolge", "Zitat mit eigenen Bindestrichen",
                 "ein Buchstabe, Pflichtbindestrich", "Fließtext mit Zeilentrennung")
# on e65bf29 the growth of at most eight times did not hold for: every searching use of Bindestrichlinien,
# Trennzeichenfolge, Leerraum, ein Buchstabe and ein Buchstabe, Pflichtbindestrich; every use of Zitat mit eigenen
# Bindestrichen; the Bestandsprüfung of Bindestrichfolge


@pytest.mark.parametrize("case, use", [pytest.param(case, use, id=f"{case}, {use}")
                                       for case in PLAIN_QUOTES for use in QUOTE_USES])
def test_the_time_grows_no_faster_than_text_and_quote_together(case, use):
    (small_n, small_m), (large_n, large_m) = GROWTH_SIZES
    small = measured("quote", case, small_n, small_m, GROWTH_LIMIT, False)[use]
    large = None if small is None else measured("quote", case, large_n, large_m, GROWTH_LIMIT, False)[use]
    grows_linearly(use, small, large, f"text {small_n} and {large_n}, quote {small_m} and {large_m} characters")


@pytest.mark.parametrize("case, use", [pytest.param(case, use, id=f"{case}, {use}")
                                       for case in HYPHEN_QUOTES for use in QUOTE_USES])
def test_a_quote_with_hyphen_characters_grows_no_faster_than_text_times_quote(case, use):
    """The accepted deviation from P7 (decision E-A of the project owner to #198, work package 2): for a quote
    that itself holds hyphen characters the matcher may compute all starts at once, n steps on integers of m
    bits, about n × m / 30 operations (``documents/quote_match.py``). So with text and quote both four times as
    long (two doublings of both) the time may grow as text × quote does, sixteen times (four times per doubling
    of both), and not faster. The bound is ``PRODUCT_GROWTH``: those sixteen times with the tolerance of a
    factor of two that the linear test has (eight for four). A matching that needs more than text × quote, as
    the regular expression did with its exponential cases, does not end within ``PRODUCT_LIMIT`` or exceeds the
    bound. The 100 ms for an input of 10,000 characters hold for these quotes without any deviation (above)."""
    (small_n, small_m), (large_n, large_m) = GROWTH_SIZES
    sizes = f"text {small_n} and {large_n}, quote {small_m} and {large_m} characters"
    small = measured("quote", case, small_n, small_m, PRODUCT_LIMIT, False)[use]
    large = None if small is None else measured("quote", case, large_n, large_m, PRODUCT_LIMIT, False)[use]
    assert small is not None, f"{use} had not ended after {PRODUCT_LIMIT} s on the smaller input ({sizes})"
    assert large is not None, f"{use} had not ended after {PRODUCT_LIMIT} s on the larger input ({sizes})"
    assert large <= PRODUCT_GROWTH * max(small, FLOOR), \
        f"{use}: four times the input took {large / max(small, 1e-9):.1f} times as long " \
        f"({small * 1000:.1f} ms, then {large * 1000:.1f} ms; {sizes})"


MARKDOWN_SIZES = (10_000, 40_000)


# on e65bf29 this did not hold for Überschrift, kursiv, Kennung and Artikel lesen
@pytest.mark.parametrize("use", MARKDOWN_USES)
def test_the_time_of_a_markdown_line_grows_no_faster_than_the_line(use):
    small = measured("markdown", "", MARKDOWN_SIZES[0], 0, GROWTH_LIMIT, False)[use]
    large = None if small is None else measured("markdown", "", MARKDOWN_SIZES[1], 0, GROWTH_LIMIT, False)[use]
    grows_linearly(use, small, large, f"{MARKDOWN_SIZES[0]} and {MARKDOWN_SIZES[1]} characters")

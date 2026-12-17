"""Paket 5 (simplification audit after K3a, finding abdeckung-3): a line with many spaces does not stall the
Verlauf any more.

The patterns that recognise page headers and page numbers in front of a heading let two or three ``[ \\t]*`` stand
next to each other (``[-–][ \\t]*\\d+[ \\t]*[-–]?[ \\t]*``). A line such as ``- 1`` followed by thousands of spaces
and then a word is no header, and the regular expression tried every way of sharing the spaces among them before
it gave up: cubic in the number of spaces for the page header of the Verlauf (``history.clean``), quadratic for
the headings of the structure and the Änderungen. Measured on the starting point: 800 spaces took 1.6 s in
``history.clean``, 1,600 about 13 s.

Two kinds of test:

- the time: every use runs in a child process of its own under a time limit, so that today's slow cases end the
  measurement and not the suite (as in ``test_k3a_pattern_runtime``). A line of 50,000 characters takes less than
  a quarter of a second in each use, and four times the line at most eight times the time (linear is four times).
- the same results: each changed pattern finds the same matches, spans and groups as the pattern before the
  change, on many short generated lines (the old patterns are kept below as the reference).
"""

import json
import random
import re
import subprocess
import sys

import pytest

from open_intelligence.comparison import amendments, history, references, structure

LIMIT = 2.0          # a use that has not ended after this long is stopped
SECONDS = 0.25       # a line of 50,000 characters
GROWTH = 8.0         # four times the line: at most this many times the time (linear 4, quadratic 16)
FLOOR = 0.005        # seconds below which a time is not compared

CHILD = r'''
import json, re, signal, sys, time

from open_intelligence.comparison import amendments, history, references, structure


class Stop(BaseException):
    pass


def uses(n):
    spaces = " " * n
    mixed = "\t " * (n // 2)
    law = "§ 1\nZweck\n(1) Dieses Gesetz regelt etwas.\n{L}\n§ 2\nAnwendung\n(1) Es gilt.\n"
    amending = ("Artikel 1\nÄnderung des Testgesetzes\nDas Testgesetz wird wie folgt geändert:\n"
                "1. § 2 wird wie folgt geändert:\n{L}\na) In Absatz 1 wird das Wort „x“ durch das Wort „y“ ersetzt.\n"
                "Artikel 2\nInkrafttreten\n")
    return {
        "Seitenkopf (clean)": lambda: history.clean("- 1" + spaces + "x"),
        "Seitenkopf nach Seitenwechsel (clean)": lambda: history.clean("a\n\f- 1" + mixed + "\r\nb"),
        "Gesetz lesen": lambda: history.read(law.replace("{L}", "- 1" + mixed + "\r")),
        "Änderungsgesetz lesen": lambda: history.read(amending.replace("{L}", "- 1" + spaces + "x")),
        "Verlauf": lambda: history.build([
            history.Version("a", "x", None, law.replace("{L}", "- 1" + spaces + "x"), "a"),
            history.Version("b", "x", None, law.replace("{L}", "- 1" + mixed + "\r"), "b")]),
        "history._PAGE_PREFIX": lambda: history._PAGE_PREFIX.sub("", "- 1" + mixed + "\r"),
        "amendments._HEADER": lambda: amendments._HEADER.fullmatch("- 1" + spaces + "x"),
        "amendments._NUMBER": lambda: amendments._NUMBER.search("- 1" + mixed + "x"),
        "amendments._DANGLING": lambda: amendments._DANGLING.search("- 1" + mixed + "x"),
        "structure._PROVISION": lambda: structure._PROVISION.search("- 1" + mixed + "\r"),
        "structure._ANNEX": lambda: structure._ANNEX.search("- 1" + mixed + "\r"),
        "structure._DIVISION": lambda: structure._DIVISION.search("- 1" + mixed + "\r"),
        "Bezüge (references.citations)": lambda: references.citations("§ 1" + spaces + "x", ()),
        "Bezüge, Tabulatoren": lambda: references.citations("§ 1" + mixed + "\rx", ()),
        "Bezüge, in Verbindung mit": lambda: references.citations("§ 1" + spaces + "i. V. m. x", ()),
        "Bezüge, geändertes Gesetz": lambda: references.citations(
            "§ 1" + spaces + "x", (), references.amended_laws([("Kreditwesengesetz", "KWG")])),
    }


def bounded(work, limit):
    """The shortest of three runs in CPU seconds, or None when a run did not end within the limit."""
    def stop(*_):
        raise Stop
    signal.signal(signal.SIGALRM, stop)
    best = None
    for _ in range(3):
        signal.setitimer(signal.ITIMER_REAL, limit)
        started = time.process_time()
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
print(json.dumps({name: bounded(work, wanted["limit"]) for name, work in uses(wanted["n"]).items()}))
'''

USES = ("Seitenkopf (clean)", "Seitenkopf nach Seitenwechsel (clean)", "Gesetz lesen", "Änderungsgesetz lesen",
        "Verlauf", "history._PAGE_PREFIX", "amendments._HEADER", "amendments._NUMBER", "amendments._DANGLING",
        "structure._PROVISION", "structure._ANNEX", "structure._DIVISION", "Bezüge (references.citations)",
        "Bezüge, Tabulatoren", "Bezüge, in Verbindung mit", "Bezüge, geändertes Gesetz")

_MEASURED: dict = {}


def measured(n: int) -> dict:
    """Seconds per use (None: not ended within the limit), measured once per length in a child process."""
    if n not in _MEASURED:
        done = subprocess.run([sys.executable, "-c", CHILD, json.dumps({"n": n, "limit": LIMIT})],
                              capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stderr[-2000:]
        _MEASURED[n] = json.loads(done.stdout)
    return _MEASURED[n]


@pytest.mark.parametrize("use", USES)
def test_a_line_of_50000_characters_with_spaces_takes_less_than_a_quarter_second(use):
    took = measured(50_000)[use]
    assert took is not None, f"{use}: not ended within {LIMIT} s"
    assert took < SECONDS, f"{use}: {took:.3f} s"


@pytest.mark.parametrize("use", USES)
def test_the_time_grows_no_faster_than_the_line(use):
    small, large = measured(50_000)[use], measured(200_000)[use]
    assert small is not None and large is not None, f"{use}: not ended within {LIMIT} s"
    if large >= FLOOR:
        assert large <= GROWTH * max(small, FLOOR), f"{use}: {small:.4f} s -> {large:.4f} s"


# -- the same results as before the change --------------------------------------------------------------------------

_PAGE_NUMBER = r"[-–][ \t]*\d+[ \t]*[-–]?[ \t]*"
_OLD_HISTORY_PART = (r"(?:Drucksache \d+/\d+|Deutscher Bundestag|[-–][ \t]*\d+\.?[ \t]*(?:Wahlperiode)?[ \t]*[-–]?"
                     r"|Seite \d+(?: von \d+)?|Bearbeitungsstand:[^\n]*|Vorabfassung – wird durch die lektorierte "
                     rf"Fassung ersetzt\.|{history.GAZETTE_HEAD})")
OLD = {
    "history._HEADER": (history._HEADER, rf"[ \t]*(?:{_OLD_HISTORY_PART}[ \t]*)+"),
    "history._PAGE_PREFIX": (history._PAGE_PREFIX, r"^[ \t]*[-–][ \t]*\d+[ \t]*[-–]?[ \t]*(?=\S)"),
    "amendments._HEADER": (amendments._HEADER,
                           r"[ \t]*(?:Drucksache \d+/\d+|Deutscher Bundestag[^\n]*|[-–][ \t]*\d+[ \t]*[-–]?"
                           r"|Seite \d+(?: von \d+)?|Bearbeitungsstand:[^\n]*|Vorabfassung[^\n]*"
                           r"|Bundesgesetzblatt Jahrgang \d{4} Teil I{1,2} Nr\. \d+, ausgegeben zu Bonn am [^\n]*)"
                           r"[ \t]*"),
    "amendments._NUMBER": (amendments._NUMBER,
                           r"(?m)^[ \t\f]*(?:[-–][ \t]*\d+[ \t]*[-–]?[ \t]+)?(\d+)([a-z]?)\.(?:[ \t]*$|[ \t]+(?=\S))"),
    "amendments._DANGLING": (amendments._DANGLING, rf"(?m)^[ \t\f]*(?:{_PAGE_NUMBER})?[a-z]{{1,2}}\)[ \t]*\n\s*\Z"),
    "structure._PROVISION": (structure._PROVISION,
                             rf"(?m)^[ \t]*(?:{_PAGE_NUMBER})?(?P<head>§[ \t]*(\d+[a-z]?))[ \t]*$"),
    "structure._ANNEX": (structure._ANNEX, rf"(?m)^[ \t]*(?:{_PAGE_NUMBER})?Anlage(?:[ \t]+(\d+[a-z]?))?"
                                           r"(?:[ \t]+(\(zu [^)\n]*\)))?[ \t]*$"),
    "structure._DIVISION": (structure._DIVISION, rf"(?m)^[ \t]*(?:{_PAGE_NUMBER})?"
                                                 r"(?:Teil|Kapitel|Abschnitt|Unterabschnitt|Titel)[ \t]+\d+[a-z]?[ \t]*$"),
    # the patterns of the Bezüge, as they were before (the reading found the same stall there)
    "references._QUALIFIER": (references._QUALIFIER, '[ \\t]*\\n?[ \\t]*,?[ \\t]*(?:(?:und|oder|sowie)[ \\t]+)?(?:\\d+\\.[ \\t]*Alt(?:ernative|\\.)?\\b|(?:letzter|erster)[ \\t]+Satz\\b|(?:Abs(?:atz|\\.|\\b)|Ab-?[ \\t]*\\n?[ \\t]*satz|Absätze|Satz|Sätze|S\\.|Nrn?\\.|Nummern?|Buchst(?:abe|aben|\\.)|Doppelbuchstabe|lit\\.|Halbsatz|Unterabs(?:atz|\\.)|Ziffer|Zeile|Randnummer|Rn\\.|Alternative|Alt\\.)[ \\t]*\\n?[ \\t]*\\d*[a-z]?\\)?(?:[ \\t]*(?:,|und|oder|sowie|bis|-|–)[ \\t]*\\d+[a-z]?\\)?)*|ff\\.?|\\(neu\\))'),
    "references._OTHER_LAW": (references._OTHER_LAW, '[ \\t]*\\n?[ \\t]*(?:(?:des|der|im|nach dem)[ \\t]+(?:[A-ZÄÖÜ]\\w+[ \\t]+)?)?(?:\\d+\\.[ \\t]*)?(?:(?:[A-ZÄÖÜ][\\wäöüß-]*?)?(?:[Gg]esetz(?:es|buch(?:e?s)?)?|[Vv]erordnung|[Oo]rdnung|[Rr]ichtlinie)\\b|(?:[a-zäöü](?=[A-ZÄÖÜ]))?[A-ZÄÖÜ][A-Za-zÄÖÜäöü]*[A-ZÄÖÜ][\\w-]*)'),
    "references._IN_CONNECTION": (references._IN_CONNECTION, '[ \\t]*,?[ \\t]*(?:i\\.[ \\t]?V\\.[ \\t]?m\\.|in Verbindung mit|und|sowie|oder|,)[ \\t]*(?=§)'),
}
# The pattern for a law the bill amends (``references.amended_laws``), and its old shape.
_AMENDED = references.amended_laws([("Kreditwesengesetz", "KWG")])[0][1]
OLD["references.amended_laws"] = (_AMENDED, _AMENDED.pattern.replace(r"[ \t]*(?:\n[ \t]*)?", r"[ \t]*\n?[ \t]*", 1))
TOKENS = ("-", "–", " ", "  ", "\t", "\f", "\n", "\r", "1", "20", "3.", ".", "x", "a)", "bb)", "Wahlperiode",
          "Deutscher Bundestag", "Drucksache 20/1", "Seite 2", "Seite 2 von 4", "§", "§ 5", "Anlage", "Anlage 3",
          "(zu § 2)", "Teil", "Kapitel 4", "Bearbeitungsstand: 1.1.", "Vorabfassung", "- 4 -", "– 2 –", "-1-",
          ",", "und", "oder", "Absatz 2", "Abs.", "Ab-", "satz", "Satz 3", "1. Alt.", "Alt.", "Nr.", "ff.", "EnWG",
          "des Gesetzes", "der Verordnung", "i. V. m.", "in Verbindung mit", "§ 3", "KWG", "KWG-E", "im",
          "Kreditwesengesetzes", "kreditwesengesetz")
# Lines that need several tokens in a row, so random lines almost never hold them: each checked old against new.
KNOWN = ("- 4 - § 5", "– 2 – Anlage 3 (zu § 2)", "-1-Teil 1", "- 3 - a)\n", "- 33 - 1. x", "- 2 Wahlperiode -",
         "- 4 -\t§ 5", "– 2 –Anlage 3", "- 4 - Kapitel 2", " - 1 - 3. Satz", ", und Absatz 5a", "\n  Ab-\n satz 2",
         " 1. Alt.", "\n des Energiewirtschaftsgesetzes", " , i. V. m. § 3", " \nEnWG", "\t,\tSatz 2 und 3",
         " \n des KWG", "\t\n\tKWG-E", " im Kreditwesengesetzes", "\n\nKWG")


def outcome(pattern: re.Pattern, text: str):
    full = pattern.fullmatch(text)
    found = [(m.span(), m.groups()) for m in pattern.finditer(text)]
    return (full.span(), full.groups()) if full else None, found, pattern.sub("", text)


@pytest.mark.parametrize("name", sorted(OLD))
def test_the_changed_pattern_finds_what_it_found_before(name):
    new, old_source = OLD[name]
    old = re.compile(old_source)
    generator = random.Random(5)
    for _ in range(20_000):
        text = "".join(generator.choice(TOKENS) for _ in range(generator.randint(1, 8)))
        assert outcome(new, text) == outcome(old, text), (name, text)
    for text in KNOWN:
        assert outcome(new, text) == outcome(old, text), (name, text)


def test_the_old_shape_of_the_amended_law_pattern_is_the_one_compared():
    assert OLD["references.amended_laws"][1].startswith("[ \\t]*\\n?[ \\t]*(?:(?:des|der|im)")

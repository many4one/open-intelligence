"""Flowing text with locked quotes (ADR-082): the marker of such a version, its forms, and the encoding of a hint.

A **flowing text** is an article whose versions carry ``fliesstext-v1/<form>`` in ``article_versions.parser``;
every other value is an ordinary article with its passage review (ADR-068), whose behaviour nothing here changes.
The form is part of the marker, so it is fixed per version and no wording; the opinion line of the three opinion
forms is derived from it when a page is made, never stored.

A **hint** (of a checker, a person or a model) is a text proposal whose text is encoded: the first line
``Hinweis (<kind>): <explanation>``, a separator line, then the optional replacement of the passage. No schema
step: ``text_proposals.text`` is a wording cell and is checked and erased as one.

The rules of a flowing body and everything that reads the store are in ``knowledge.articles``."""

from __future__ import annotations

from datetime import date
import re

from open_intelligence.knowledge.store import KnowledgeError

FLOW = "fliesstext-v1"
FORMS = ("bericht", "analyse", "kurzfassung", "feature", "reportage", "portraet", "feuilleton", "essay", "kommentar",
         "kolumne", "glosse")
OPINION_FORMS = frozenset({"kommentar", "kolumne", "glosse"})
OPINION_LINE = "Meinung der Autorin"
HINT_KINDS = ("abweichung", "ohne_beleg", "rechtschreibung", "kritik")
SEPARATOR = "---"
_HINT = re.compile(r"Hinweis \(([a-z_]+)\): (.+)")
# The last line of an interview quote: an em dash, the name, the day of the conversation.
_INTERVIEW = re.compile(r"— (?P<name>.+), (?P<day>\d{4}-\d{2}-\d{2})")


def marker(form: str) -> str:
    """The ``parser`` value of a flowing version of ``form``; an unknown form is refused."""
    if form not in FORMS:
        raise KnowledgeError(f"the form of a flowing text must be one of {', '.join(FORMS)}")
    return f"{FLOW}/{form}"


def form_of(parser: str | None) -> str | None:
    """The form if ``parser`` marks a flowing version, else None. Only the exact marker of a known form counts:
    any other value is an ordinary article, which keeps the stricter rule (every passage reviewed)."""
    prefix, _, form = (parser or "").partition("/")
    return form if prefix == FLOW and form in FORMS else None


def opinion_line(form: str | None) -> str | None:
    """The line a page shows above a text of an opinion form (Kommentar, Kolumne, Glosse), else None."""
    return OPINION_LINE if form in OPINION_FORMS else None


def interview_line(line: str) -> bool:
    """Whether ``line`` closes an interview quote: ``— Name, JJJJ-MM-TT`` with a name and a day that exists."""
    found = _INTERVIEW.fullmatch(line.strip())
    if not found or not re.search(r"\w", found["name"]):
        return False
    try:
        date.fromisoformat(found["day"])
    except ValueError:
        return False
    return True


def encode_hint(kind: str, explanation: str, replacement: str = "") -> str:
    """The text of a proposal that is a hint: its kind and its explanation in the first line, the separator, then
    the replacement of the passage (none: the hint can only be left as it is)."""
    if kind not in HINT_KINDS:
        raise KnowledgeError(f"the kind of a hint must be one of {', '.join(HINT_KINDS)}")
    explanation = " ".join((explanation or "").split())
    if not explanation:
        raise KnowledgeError("a hint says what it found (explanation)")
    replacement = (replacement or "").replace("\r\n", "\n").strip("\n")
    return f"Hinweis ({kind}): {explanation}\n{SEPARATOR}" + (f"\n{replacement}" if replacement.strip() else "")


def decode_hint(text: str | None) -> dict | None:
    """``{kind, explanation, replacement}`` of a proposal text that is a hint (``encode_hint``), else None."""
    first, _, rest = (text or "").partition("\n")
    found = _HINT.fullmatch(first.strip())
    separator, _, replacement = rest.partition("\n")
    if not found or found[1] not in HINT_KINDS or separator.strip() != SEPARATOR:
        return None
    return {"kind": found[1], "explanation": found[2].strip(), "replacement": replacement.strip("\n")}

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
PUBLIC_PURPOSE = "Veröffentlichung auf denkgut.eu"
# What others may do with a published text: the values as the package names them, the words a person chooses by. The page
# shows the strictest one as chosen until a person chooses (the owner, 31.12.2026); a free one is never assumed.
LICENCES = {"alle-rechte": "Alle Rechte vorbehalten. Andere dürfen nur zitieren.",
            "cc-by-nc": "CC BY-NC 4.0. Übernehmen erlaubt, aber nicht gewerblich.",
            "cc-by": "CC BY 4.0. Übernehmen erlaubt, auch gewerblich."}
DEFAULT_LICENCE = "alle-rechte"
FREE_LICENCES = frozenset({"cc-by-nc", "cc-by"})
FREE_LICENCE_NOTE = "Eine einmal veröffentlichte freie Lizenz lässt sich nicht zurücknehmen."
HINT_KINDS = ("abweichung", "ohne_beleg", "rechtschreibung", "kritik")
SEPARATOR = "---"
_HINT = re.compile(r"Hinweis \(([a-z_]+)\): (.+)")
# The last line of an interview quote: an em dash, the name, the day of the conversation.
# Words given to a person anywhere in a line of words: any dash, a name, a day. Where other words stand between name and day
# (Gespräch vom …), the name ends with a comma or has two words with a capital: „– Stand 2026-12-01“ names nobody.
_ATTRIBUTED = re.compile(r"(?:[—–―]|(?<!-)--+(?!-)|(?<=\s)-(?=\s))\s*(?:[^—–―|]{0,80}?\w[^—–―|]{0,80}?\s*[,(]\s*|"
                         r"[^\W\d_a-zäöüß][\w.'’-]*(?:,|\s+(?:(?:von|van|zu)\s+(?:de[rnm]?\s+)?|de\s+)?[^\W\d_a-zäöüß])"
                         r"[^—–―|]{0,120}?\b)\d{4}-\d{2}-\d{2}")
_SPEAKS_NEXT = re.compile(_ATTRIBUTED.pattern + r"[)\s]*:\s*$")     # who says what the next block holds
# A passage label at the end of a line (``articles.LABEL``).
LABEL = re.compile(r"(?<!\s)\s*\{:\s*\.([a-zäöü_]+)\s*\}\s*$")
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


def licence_name(licence: str) -> str:
    """The name of a licence without what it allows, e.g. „CC BY 4.0“."""
    return LICENCES[licence].partition(". ")[0]


def licence_to_bind(given: str | None, purpose: str) -> str | None:
    """The licence a release for ``purpose`` binds: the one named with it. An earlier choice never stands in for it, so
    nobody releases under a licence they were not shown."""
    if given and given not in LICENCES:
        raise KnowledgeError("cannot approve: diese Lizenz gibt es nicht")
    if not given and purpose == PUBLIC_PURPOSE:
        raise KnowledgeError("cannot approve: Es ist noch keine Lizenz gewählt. Wähle auf der Seite des Artikels unter "
                             "„Fertig?“, was andere mit dem Text tun dürfen")
    return given or None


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


# -- a whole text in another style (ADR-083, step 5) ------------------------------------------------------------

LIMITS = "## Was geprüft ist und was nicht"        # the part of a text made from a reading that says so of itself
_REWRITE = re.compile(r"Fassung \(([a-z]+)\):")
_RESTYLED = "- **Neue Fassung:**"


def encode_rewrite(form: str, body: str) -> str:
    """The text of a proposal that is the whole text anew in ``form``: its form in the first line, the separator,
    then the text. Adopting it makes a version of that form."""
    marker(form)
    return f"Fassung ({form}):\n{SEPARATOR}\n" + body.replace("\r\n", "\n").strip("\n")


def decode_rewrite(text: str | None) -> dict | None:
    """``{form, body}`` of a proposal text that is a whole text anew (``encode_rewrite``), else None."""
    first, _, rest = (text or "").partition("\n")
    found = _REWRITE.fullmatch(first.strip())
    separator, _, body = rest.partition("\n")
    if not found or found[1] not in FORMS or separator.strip() != SEPARATOR or not body.strip():
        return None
    return {"form": found[1], "body": body.strip("\n") + "\n"}


def _words_of(line: str) -> str:
    """A line without the marks of a heading and of emphasis, for comparing what it says."""
    return " ".join(re.sub(r"[#*_`]", " ", line).split()).rstrip(" .:").casefold()


def is_limits(line: str) -> bool:
    """Whether a line says no more than the heading ``LIMITS``, however it is marked."""
    return _words_of(line) == _words_of(LIMITS)


def begins_with_speaker(text: str) -> bool:
    """Whether a paragraph begins by naming who said what stands before it; with a colon after the day it names who
    says what follows (``interview_quotes``)."""
    plain = _plain(text)
    named = _ATTRIBUTED.match(plain)
    return named is not None and not re.match(r"[)\s]*:", plain[named.end():])


def limits_lines(body: str) -> list[bool]:
    """Per line of ``body`` whether it stands in the part ``LIMITS``. The part begins with a line that says no more
    than its heading, however it is marked, and ends at the next heading of the same level or above (a line without
    ``#``: level 2)."""
    found, level = [], 0
    for line in body.split("\n"):
        heading = re.match(r"\s{0,3}(#{1,6})\s", line)
        if is_limits(line):
            level = len(heading[1]) if heading else 2
        elif heading and len(heading[1]) <= level:
            level = 0
        found.append(bool(level))
    return found


def split_limits(body: str) -> tuple[str, str]:
    """(the text without its part ``LIMITS``, that part; ``limits_lines``): what a text says of its own checks is not
    a model's to write."""
    kept, cut = [], []
    for line, inside in zip(body.split("\n"), limits_lines(body)):
        (cut if inside else kept).append(line)
    return "\n".join(kept).strip("\n"), "\n".join(cut).strip("\n")


def with_limits(body: str, limits: str, version: int) -> str:
    """``body`` with the part ``limits`` of the text it was made from, and that nobody compared it with its quotes."""
    if not limits:
        return body.strip("\n") + "\n"
    kept = "\n".join(line for line in limits.split("\n") if not line.startswith(_RESTYLED)).rstrip("\n")
    return (body.strip("\n") + f"\n\n{kept}\n{_RESTYLED} Eine KI hat den Text aus Version {version} neu geschrieben. Ob "
            "die neuen Sätze zu den Zitaten passen, hat noch niemand geprüft.\n")


# -- the fields for search engines -------------------------------------------------------------------------------

SEO = "## Angaben für Suchmaschinen"        # the last part of a body; no page shows it as text
SEO_FIELDS = {"titel": "Suchtitel", "beschreibung": "Kurzbeschreibung", "adresse": "Adresse"}
SEO_LIMITS = {"titel": 200, "beschreibung": 500, "adresse": 120}
_ADDRESS = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*(?:/[a-z0-9]+(?:-[a-z0-9]+)*)*")


def split_seo(body: str) -> tuple[str, dict[str, str]]:
    """(the text without its fields for search engines, these fields). They are the last part of a body and hold
    nothing but lines ``- Suchtitel: …``; anything else under that heading is text like any other."""
    text, heading, rest = body.rpartition(f"\n{SEO}\n")
    names, found = {label: name for name, label in SEO_FIELDS.items()}, {}
    if not heading:
        return body, {}
    for line in rest.split("\n"):
        if not line.strip():
            continue
        label, colon, value = line.removeprefix("- ").partition(": ")
        if not line.startswith("- ") or not colon or label not in names or names[label] in found:
            return body, {}
        found[names[label]] = value.strip()
    return text.rstrip("\n") + "\n", found


def with_seo(body: str, fields: dict[str, str]) -> str:
    """``body`` with these fields for search engines in place of its own; without any if all are empty."""
    text, kept = split_seo(body)[0].strip("\n"), {}
    for name in SEO_FIELDS:
        value = " ".join((fields.get(name) or "").split())
        if len(value) > SEO_LIMITS[name]:
            raise KnowledgeError(f"the field {SEO_FIELDS[name]} has at most {SEO_LIMITS[name]} characters")
        if name == "adresse" and value and not _ADDRESS.fullmatch(value):
            raise KnowledgeError("the address of a page holds small letters, digits and hyphens only")
        if value:
            kept[name] = value
    if not kept:
        return text + "\n"
    return f"{text}\n\n{SEO}\n\n" + "\n".join(f"- {SEO_FIELDS[name]}: {value}" for name, value in kept.items()) + "\n"


_STARTS = re.compile(r"^\s*(?:(?:[-*+]|#{1,6}|\d+[.)])\s+)+")     # what opens a list item or a heading
_MARKUP = re.compile(r"<[^<>]*>|[*_`]+")


def _blocks(body: str) -> list[tuple[bool, str]]:
    """(whether it is a block quote, its words in one line) per paragraph, quote, heading, list item and table row."""
    found, lines, quote = [], [], False
    for line in [*body.split("\n"), ""]:
        now = line.lstrip().startswith(">")
        if lines and (not line.strip() or now != quote or not now and (_STARTS.match(line) or line.lstrip()[:1] == "|")):
            found.append((quote, " ".join(" ".join(lines).split())))
            lines = []
        if line.strip():
            quote = now
            lines.append(LABEL.sub("", line.strip()[1:] if now else line).strip())
    return found


def _plain(words: str) -> str:
    return " ".join(_MARKUP.sub("", _STARTS.sub("", words)).split())


def interview_quotes(body: str) -> list[str]:
    """What ``body`` gives to a person, each as one line: a block quote that is not one claim mark, and a whole
    paragraph, heading, list item or table row that holds an attribution (a dash, a name, a day JJJJ-MM-TT) or is marked as
    a quote inside; a paragraph that begins with an attribution goes with the
    block before it, unless a colon follows the day; the block after one that ends so goes with it. Not a model's to change. Words given
    to a person in any other form are not recognised."""
    found, before, taken, next_too = [], "", False, False
    for quote, words in _blocks(body):
        plain = _plain(words)
        named, next_too = next_too, _SPEAKS_NEXT.search(plain) is not None
        if (not re.fullmatch(r"\[\[A\d+\]\]", words)) if quote else (
                plain.startswith((">", "＞")) or _ATTRIBUTED.search(plain)):
            if quote or not begins_with_speaker(words):
                found.append(words)
            elif taken:                                 # it begins with an attribution: what stands before it is said
                found[-1] += f" {words}"
            else:
                found.append(f"{before} {words}".strip())
            taken = True
        elif named:                                     # the block before says who says this
            found[-1] += f" {words}"
            taken = True
        else:
            taken = False
        before = words
    return found


_NUMBER = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?(?!\d)|\d+(?:[.,]\d+)*")
_NOTED = re.compile(r"\[(?:\d{1,4}|([^\[\]\n]+))\]\(https?://[^\s()<>\"]+\)")
_NOTE = re.compile(r"\[(\d{1,4})\]\((https?://[^\s()<>\"]+)\)")
_SOURCE = re.compile(r"(?m)^\d{1,4}\. \[([^\[\]\n]+)\]\((https?://[^\s()<>\"]+)\)")
_ENTRY = re.compile(r"\bNr\.\s*(\d+)")
_ITEM = re.compile(r"\s*(\d+)[.)]\s+(?!(?:Jan|Feb|März|Apr|Mai|Jun|Jul|Aug|Sep|Okt|Nov|Dez))")
# Words in quotation marks of any kind, also where the closing mark is not the one that belongs to the opening one.
_SPOKEN = re.compile("(?:[„“”\"]|,,)((?:(?!\n\n|''|,,)[^„“”\"])+)(?:[„“”\"]|'')|»([^«»]+)«|«([^«»]+)»|›([^‹›]+)‹|‹([^‹›]+)›|"
                     "‚([^‚‘’'\n]+)[‘’']|‘([^‘’\n]+)’|(?<!\\w)'([^'\n]+)'(?!\\w)")


def _without_list_numbers(body: str) -> str:
    """``body`` without the numbers of its numbered lists: a line that begins with a number is an item if another one
    under the same heading begins with the next or the previous number. A date (12. Dezember) is none."""
    lines, items, part = body.split("\n"), {}, 0
    for at, line in enumerate(lines):
        part += bool(re.match(r"\s{0,3}#", line))
        if item := _ITEM.match(line):
            items[at] = (part, int(item[1]))
    held = set(items.values())
    return "\n".join(_ITEM.sub(" ", line, count=1) if at in items and any(
        (items[at][0], items[at][1] + step) in held for step in (1, -1)) else line for at, line in enumerate(lines))


def spoken(body: str) -> list[str]:
    """The words of ``body`` in quotation marks of any kind, each once."""
    return list(dict.fromkeys(" ".join(next(g for g in m.groups() if g).split()) for m in _SPOKEN.finditer(body)))


def compare_rewrite(old: str, new: str) -> dict:
    """What a person should look at first in a text written anew. Gone: ``left_out`` (claims whose quotes are gone),
    ``interviews`` (how many of ``interview_quotes``), ``unquoted`` (words that stood in quotation marks and stand
    in none now). New: ``numbers`` (in digits), ``entries`` (Nr. 12), ``quoted`` (words in quotation marks). Counted by code;
    it says nothing about whether the sentences are true."""
    def claims(body):
        return {int(n) for n in re.findall(r"\[\[A(\d{1,12})\]\]", body)}

    def plain(body):
        body = _NOTED.sub(r"\1 ", split_limits(split_seo(body)[0])[0])      # an address says nothing, nor its number
        return re.sub(r"\[\[A\d+\]\]", " ", body)

    def quoted(body):
        return spoken(plain(body))

    def numbers(body):
        return list(dict.fromkeys(_NUMBER.findall(_without_list_numbers(_ENTRY.sub(" ", plain(body))))))

    def entries(body):
        return list(dict.fromkeys(int(n) for n in _ENTRY.findall(plain(body))))

    def fresh(found):
        before = set(found(old))
        return [one for one in found(new) if one not in before]
    kept, said = interview_quotes(split_limits(new)[0]), set(quoted(new))
    return {"left_out": sorted(claims(old) - claims(new)),
            "interviews": sum(q not in kept for q in interview_quotes(split_limits(old)[0])),
            "unquoted": [q for q in quoted(old) if q not in said],
            "numbers": fresh(numbers), "entries": fresh(entries), "quoted": fresh(quoted)}


def notes_left_out(old: str, new: str) -> list[str]:
    """What the numbered notes of ``old`` name that stand nowhere in ``new``: the names in the list of the sources."""
    def notes(body):
        return {m[2]: m[1] for m in _NOTE.finditer(split_seo(body)[0])}
    named, now = {m[2]: m[1] for m in _SOURCE.finditer(old)}, notes(new)
    return [named.get(address, f"Fußnote {number}") for address, number in notes(old).items() if address not in now]

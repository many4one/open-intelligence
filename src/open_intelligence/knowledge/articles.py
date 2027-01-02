"""Articles: the editorial writing model of the knowledge layer (B3, ADR-068).

An **article** (also a dossier or a book chapter) is a sequence of immutable **versions** in Markdown.
Each version is read into **passages** when it is saved and the passages are stored, so a later change
of this reader does not move them. Every part with content is a passage and must be reviewed: the
title, every heading, every table header, every paragraph, list item, table row and block quote.

A passage carries a **label** at its end, ``{: .einordnung}``: ``tatsache``, ``quellenaussage``,
``hypothese``, ``meinung``, ``einordnung`` or ``ueberleitung`` (required for body passages, optional for
the title, headings and table headers). Claims are cited with ``[[A7]]`` (or ``[[A7|eigener Text]]``);
other marks of reports (``[[S16 > "…"]]``, ``[[MinStG § 87]]``) are kept and checked on export (B4).

Review does not rest on marks or labels. A **passage review** is a person's decision whether the
passage asserts a checkable fact and on what basis; a factual assertion needs ``belegt`` (it cites
usable claims) or ``allgemein_bekannt``, whatever its label (labelled as opinion, hypothesis or
assessment it is the finding ``relabelled_fact``, never ``ok``). A review holds for

- the passage's text and label,
- its **context**: the article title, the full heading hierarchy above it, for a table row the table
  header, and the text of its direct neighbours in the same section,
- the evidence states of the claims cited by the passage **and by those neighbours**.

If any of these changes, the passage must be reviewed again, also when its own text is unchanged. No
meaning is inferred automatically; the context is what a reader sees next to the passage.

**Protection.** A passage that cites a claim which is now blocked, deleted or withdrawn (or whose
source permission cannot be checked), or that repeats such a claim's wording or a hidden quote word
for word, is **hidden** wherever a version is read: its text, the body (``[gesperrt]`` in its place),
comparison, the internal Markdown export, comments, review notes and proposals on it. A version with a
hidden passage cannot be restored; its status notes and whole-article comments are not shown. A new
version may not cite or repeat hidden content at all.

**Approval** is for one version (by SHA-256) and an explicitly stated **purpose** (for example
"Veröffentlichung auf der Website" or "Weitergabe an Finanzwende"); it needs a version without
problems and is checked again whenever it is read. The editable Markdown export is an internal
working copy, never a release; releases and publication are B4.
"""

from __future__ import annotations

import contextlib
from difflib import SequenceMatcher
from datetime import datetime, timezone
import functools
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import unquote

from open_intelligence.cases.report import (SHOWN_QUOTE, SHOWN_QUOTE_BLOCK, mark_place, markdown_blocks,
                                            shown_quote_problems, token_kind, token_spans)
from open_intelligence.cases.store import CaseError, read_forms
from open_intelligence.core.foundation import Operation, digest
from open_intelligence.knowledge import erasure, flowown, flowtext, hash_rules, marks, shared
from open_intelligence.data import addresses, blocks, output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeContext
from open_intelligence.knowledge.history_refs import canonical
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.store import (repeats, ARTICLE_LABELS, ARTICLE_STATUSES, BASIS_HOLDS, MIN_REUSE_CHARS,
                                              UID_PATTERN, KnowledgeError, superseded_note,
                                              KnowledgeStore, marks_open, marks_wanting, marks_within,
                                              row_number)

PARSER = "article-passages-v2"
KINDS = ("artikel", "dossier", "kapitel", "notiz")
STRUCTURE = frozenset({"title", "heading", "table_head"})  # a label is optional for these
# The label a claim taken over unchanged carries (C1.0d): a register value or source statement is a
# source statement, a match is a fact; assessments and hypotheses keep their kind.
KIND_LABEL = {"quellenaussage": "quellenaussage", "registerangabe": "quellenaussage", "tatsache": "tatsache",
              "uebereinstimmung": "tatsache", "einordnung": "einordnung", "hypothese": "hypothese"}
FACTUAL_CLAIM_KINDS = frozenset({"quellenaussage", "registerangabe", "tatsache", "uebereinstimmung"})
NON_FACTUAL = frozenset({"hypothese", "meinung", "einordnung", "ueberleitung"})
FACTUAL = frozenset({"tatsache", "quellenaussage"})
BASES = ("belegt", "allgemein_bekannt", "keine_tatsache")
HIDDEN = "[gesperrt]"
INTERNAL_EXPORT = "interne Arbeitsfassung (keine Freigabe, nicht zur Weitergabe)"
# The label at the end of a passage, with the white space before it. ``(?<!\s)``: a match begins at the first
# white space before the label, as the leftmost match always did; without it every later white space of a long
# run was tried as a start too (time with the square of the run).
LABEL = flowtext.LABEL
# The marks of an article that stand for content of the knowledge layer (``_cited``):
# - a claim, ``[[A7]]`` or ``[[A7|shown text]]``;
# - a claim another workspace shared with this one, cited as the **share** by its permanent uid (C2.2, ADR-077):
#   ``[[G:<uid of the share>]]``. The passage itself is written by the person; nothing of the shared claim is
#   copied. Whether the share may be used is asked at every use (``knowledge.shared.standing``).
_CLAIM_NUMBER = re.compile(r"\d+")
_SHARE_UID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_FRONT_KEYS = {"titel": "title", "title": "title", "hilfsmittel": "tools", "autorin": "author", "autor": "author",
               "erstellt von": "author", "stand": "date", "geprüft durch": "reviewed_by", "kurzname": "slug",
               "version": "version"}
# Moves a person may make; ``withdrawn`` is possible from every status but itself. An approved version
# may be approved again for a further purpose.
TRANSITIONS = {"draft": {"in_review"}, "in_review": {"draft", "approved"}, "approved": {"draft", "approved"}}
# What the internal working copy writes for a version without tools (``_working_copy``); read back as empty.
NO_TOOLS_GIVEN = "keine angegeben"


def moves(status: str) -> list[str]:
    """The statuses a version in ``status`` may move to, in the order of ``ARTICLE_STATUSES`` (``TRANSITIONS``, and
    ``withdrawn`` from every status but itself). A withdrawn version moves nowhere: a new version starts as draft."""
    return [s for s in ARTICLE_STATUSES
            if s in TRANSITIONS.get(status, set()) or (s == "withdrawn" and status != "withdrawn")]


def _way(current: str, status: str) -> list[str]:
    """The shortest series of moves from ``current`` to ``status`` (``status`` last), or [] if there is none."""
    paths, seen = [[current]], {current}
    while paths:
        path = paths.pop(0)
        for step in moves(path[-1]):
            if step == status:
                return path[1:] + [step]
            if step not in seen:
                seen.add(step)
                paths.append(path + [step])
    return []


def tools_given(field: str | None, meta: dict) -> str | None:
    """The tools a save names (#207, Paket 6): the entry as typed (``field``; empty clears it), else the
    ``Hilfsmittel`` line of the text's facts block, else ``None`` – not given, so the latest version's entry stays
    (``Articles.save``). An empty ``field`` with a facts block that names tools takes the facts block. The working
    copy's „keine angegeben“ reads as empty."""
    named = meta.get("tools")
    if named is not None and named.strip().lower() == NO_TOOLS_GIVEN:
        named = ""
    if field is None:
        return named
    return field.strip() or named or ""


def _together(method):
    """A method of ``Articles`` whose reading operations share a connection (``KnowledgeStore.reading_together``)."""
    @functools.wraps(method)
    def together(self, *args, **kwargs):
        with self.k.reading_together():
            return method(self, *args, **kwargs)
    return together


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    """A text as wordings are compared: as the page shows it (``knowledge_store.wording_norm``; #207, Paket 2c)."""
    return knowledge_store.wording_norm(text)


def _text(text: str) -> str:
    """A text asked whether it repeats a wording, in both its forms (``knowledge_store.text_norm``)."""
    return knowledge_store.text_norm(text)


def front_matter(text: str) -> tuple[dict, str]:
    """({title, tools, author, date, reviewed_by, slug, version}, body) of a Markdown text with an optional
    facts block between two ``---`` lines at the top (as reports have)."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, "\n".join(lines)
    meta = {}
    for number, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return meta, "\n".join(lines[number + 1:]).lstrip("\n")
        name, sep, value = line.partition(":")
        key = _FRONT_KEYS.get(" ".join(name.lower().split()))
        if sep and key and value.strip():
            meta[key] = value.strip()
    raise KnowledgeError("the facts block at the top is not closed with ---")


def _section_context(passage: dict) -> str:
    """The context a claim taken over unchanged is bound to: its section (headings) and table header."""
    return digest(json.dumps(["uebernommen", passage["section"], passage["table_head"]],
                             ensure_ascii=False).encode("utf-8"))


def _cited(text: str, opening: str, name: re.Pattern | None):
    """The marks of one kind in ``text``, from the left and without overlap, as (start, end, name).

    With ``name`` (the number of a claim, the uid of a share): ``opening``, the name, then ``]]`` or ``|``, any
    text without ``]`` (line breaks included), ``]]``. Without ``name`` (anything that looks like a share mark):
    ``opening``, any text without ``]``, ``]]``. These are the matches of the expressions
    ``\\[\\[A(\\d+)(?:\\|[^\\]]*)?\\]\\]``, ``\\[\\[G:(<uid>)(?:\\|[^\\]]*)?\\]\\]`` and
    ``\\[\\[G:[^\\]]*\\]\\]``, with their group. (For every opening without an end they read on to the next
    ``]`` or to the end of the text again: time with the square of the text.)

    There is one way to read a mark at an opening: the name is as long as it can be (a shorter number is
    followed by a digit, which is neither ``|`` nor ``]``; a uid has one length), and the text behind ``|`` ends
    at the first ``]``, which must be the first of two.

    Run time, linear in ``len(text)``: three kinds of search run, and each reads every character at most once.

    - The search for the next opening starts behind the last opening or behind the last mark (``at`` only
      grows).
    - The name is read behind an opening: a number to its last digit, a uid over 36 characters at most. Neither
      holds a ``[``, so the next opening lies behind what was read.
    - The first ``]`` behind a place is the same for every place between the one it was looked up for and
      that ``]``. It is kept (``close_from``, ``close``) and looked up again only for a place behind it, in
      characters not yet read by this search. If there is none, no later opening can become a mark, and the
      scanner ends."""
    at, close_from, close = 0, 0, -1
    while True:
        start = text.find(opening, at)
        if start < 0:
            return
        at = start + 1                                   # where the scanner goes on if this is no mark
        inside, found = start + len(opening), None
        if name is not None:
            found = name.match(text, inside)
            if found is None:
                continue
            inside = found.end()
            if text.startswith("]]", inside):
                yield start, inside + 2, found.group()
                at = inside + 2
                continue
            if not text.startswith("|", inside):
                continue
            inside += 1
        if not close_from <= inside <= close:
            close_from, close = inside, text.find("]", inside)
            if close < 0:
                return
        if text.startswith("]]", close):
            yield start, close + 2, found.group() if found else None
            at = close + 2


def claim_marks(text: str) -> list[str]:
    """The numbers of the claims ``text`` cites (``[[A7]]``, ``[[A7|shown text]]``), in order and as written."""
    return [number for _, _, number in _cited(text, "[[A", _CLAIM_NUMBER)]


def share_marks(text: str) -> list[str]:
    """The uids of the shares ``text`` cites in the right form (``[[G:<uid>]]``, ``[[G:<uid>|shown text]]``)."""
    return [uid for _, _, uid in _cited(text, "[[G:", _SHARE_UID)]


def any_share_marks(text: str) -> list[str]:
    """Everything in ``text`` that looks like a share mark (``[[G:…]]``), in the right form or not."""
    return [text[start:end] for start, end, _ in _cited(text, "[[G:", None)]


def _exactly(token: str, opening: str, name: re.Pattern) -> str | None:
    found = list(_cited(token, opening, name))
    return found[0][2] if len(found) == 1 and found[0][:2] == (0, len(token)) else None


def claim_mark(token: str) -> str | None:
    """The number of the claim if ``token`` is, as a whole, one claim mark as ``claim_marks`` reads it, else
    ``None``. The pages ask this of a mark before they show a claim (#201)."""
    return _exactly(token, "[[A", _CLAIM_NUMBER)


def share_mark(token: str) -> str | None:
    """The uid of the share if ``token`` is, as a whole, one share mark as ``share_marks`` reads it, else ``None``."""
    return _exactly(token, "[[G:", _SHARE_UID)


_CLAIM_LIKE = re.compile(r"\s*(A\d{1,12})")
_SHARE_LIKE = re.compile(r"\s*G:")
MARK_FORMS = ("a claim is cited as [[A<number>]] or [[A<number>|shown text]], a share as [[G:<uid>]] or "
              "[[G:<uid>|shown text]]: no space inside the brackets, no ] and no [[ in the shown text (a single [ is "
              "kept), closed with ]] on the same line, not inside another mark or a code span; two [ in a row always "
              "begin a mark, also in a code span: write [ [ with a space instead (the page then shows [ [, not [[)")


INVISIBLE_MARK = "[[ with invisible characters between the brackets (a page shows [[ without a mark)"
LINK_LABEL_MARK = "[[ in the label of a link (a page shows [[ without a mark)"


def link_label_marks(token: str) -> list[str]:
    """Of a link token (``token_kind``: ``"link"``): ``[[`` in its label as a reader sees it (``marks.opens_mark``,
    also with invisible characters between), which the page shows unchanged as the label of the link, beside the
    mark the checks read after it (Paket 9). A label that begins with ``[`` is ``malformed_marks``' own case (a mark
    not closed before a link). Never the wording of the label."""
    label = token[1:token.index("]")]
    return [LINK_LABEL_MARK] if not label.startswith("[") and marks.opens_mark(label) else []


def malformed_marks(text: str, block_quote: bool = False) -> list[str]:
    """What in ``text`` the checks and the pages would not read alike (#201), as short descriptions without the
    text around it. One answer for every way: saving, importing and proposing refuse such a text, a stored
    version holding one has a problem (no approval, an earlier approval no longer holds, no export).

    The text is read as the pages read it (``cases.report.token_spans``). Malformed is

    - a ``[[`` outside every mark, link and code span: a mark not closed with ``]]`` on its line;
    - a link whose label begins with ``[`` (an unclosed mark before a link);
    - a mark that begins with a third ``[`` (white space before it included) or holds ``[[`` anywhere (a mark
      inside a mark, three brackets). A single ``[`` after that is text: in the quote of a source mark
      (``[[S1 > "Liste [um] Fonds"]]``) and in a shown text;
    - a mark that begins like a claim mark (``A`` and a digit, white space before it included) or a share mark
      (``G:``) but is not, as a whole, one in its exact form (``claim_mark``, ``share_mark``): white space inside
      the brackets or before ``|``, ``]`` or a link in the shown text;
    - a code span that holds ``[[`` (the checks would read a mark there, the page shows code);
    - ``[[`` that only invisible characters (Unicode category Cf: zero width space, soft hyphen …) keep apart
      (``marks.opens_mark``): no check reads a mark there, the page shows ``[[`` (Paket 9);
    - ``[[`` in the label of a link (``link_label_marks``, Paket 9);
    - a source mark with a shown text that is not part of its quote, in a text that holds a double quotation mark
      anywhere (``cases.report.shown_quote_problems``; Paket 9, owner decision 7, strict rule of 19.12.2026): a
      reader may take it for a verified quote; in a block quote (``block_quote``: the text of a ``>`` passage, which
      a page shows as a quotation) also without one (owner decision of 19.12.2026).

    Linear in ``len(text)``, as ``token_spans``; each token is read once more."""
    found, last = [], 0
    quoted = shown_quote_problems(text, block_quote)

    def between(gap: str) -> None:
        if "[[" in gap:
            found.append("a mark is not closed with ]] on its line")
        elif marks.opens_mark(gap):
            found.append(INVISIBLE_MARK)
    for start, end in token_spans(text):
        between(text[last:start])
        token, last = text[start:end], end
        kind = token_kind(token)
        if kind == "code":
            if marks.opens_mark(token):
                found.append("[[ inside a code span")
        elif kind == "link":
            if token.startswith("[["):
                found.append("a mark is not closed before a link")
            found += link_label_marks(token)
        else:
            inside = token[2:-2]
            spec = inside.partition("|")[0]
            # A third bracket (``[[[A1]]``, ``[[ [A1]]``) or ``[[`` inside: the checks could read a mark that the
            # page, which begins the token at the first ``[[``, does not. A single ``[`` later in a source mark is
            # its text (a quote is verbatim); claim and share marks are held to their exact form below.
            if marks.seen(spec).lstrip().startswith("[") or marks.opens_mark(inside):
                found.append("a mark inside a mark or with three brackets")
            elif _CLAIM_LIKE.match(spec) and claim_mark(token) is None:
                found.append(f"the claim mark of {_CLAIM_LIKE.match(spec).group(1)} is not in its exact form")
            elif _SHARE_LIKE.match(spec) and share_mark(token) is None:
                found.append("a share mark is not in its exact form")
            elif not _CLAIM_LIKE.match(spec) and not _SHARE_LIKE.match(spec) and start in quoted:
                found.append(f"{mark_place(spec)}: {SHOWN_QUOTE_BLOCK if block_quote else SHOWN_QUOTE}")
    between(text[last:])
    return found


TITLE_HIDDEN = ("the article's title is hidden or repeats hidden wording with the text; begin the text with a new "
                "title line '# …'")
TITLE_REPEATS_HIDDEN = "the title repeats hidden wording; choose another title"
TITLE_MARK = "a source mark in the title (a title is shown as plain text and carries no note: cite the source in the text)"


def title_marks(text: str) -> list[str]:
    """Why the title of an article may not stand as written: it holds a source mark (``marks.specs_in_plain_text``:
    read as the plain text it is shown as, with the one ``marks.source_mark``). Asked of the title as stored and
    shown, wherever it comes from: the body's first heading (``read``), a title given beside the body or the
    article's own (``create``, ``save``, ``problems``), and once more by the last guard of a released page. The pages show a title as plain text, in ``<h1>`` and ``<title>``, without a note, so a document, a
    Vorschrift or a quote cited there would be shown as its raw form and outside the last guard of a released
    page. Refused like a malformed mark (saving; a stored version has a problem, so no approval, an earlier
    approval no longer holds, no export); nothing is taken out of the text. Never the wording of the mark."""
    # white space joined first: a page shows a line break of a title as a space, and a mark ends at a line end
    return [TITLE_MARK] if marks.specs_in_plain_text(" ".join((text or "").split())) else []


def _title_marks_first(title: str | None) -> bool:
    """Whether ``[[`` in a title given beside the text is the field rule's (``field_obstacles``): not when the title
    holds a source mark, which ``title_marks`` names first (with its own message, before the field rule asks)."""
    return not marks.specs_in_plain_text(" ".join((title or "").split()))


def _anchors(lines: list[str]) -> tuple[str | None, list[tuple]]:
    """(title, anchors) of the lines of a body: one anchor ``(line number, kind, text, heading level, cells of a
    table line or None)`` per part of the text that the pages show on its own, in the order of the text. The one
    walk over the blocks for ``read`` (the passages) and ``parts`` (what is read for marks)."""
    anchors, title = [], None
    for block in markdown_blocks(lines, 1):
        kind = block[0]
        if kind == "h":
            is_title = block[1] == 1 and title is None
            if is_title:
                title = LABEL.sub("", block[2]).strip()
            anchors.append((block[3], "title" if is_title else "heading", block[2], block[1], None))
        elif kind in ("p", "quote"):
            anchors.append((block[2], "paragraph" if kind == "p" else "quote", block[1], None, None))
        elif kind in ("ul", "ol"):
            for text, number, subitems in block[1]:
                anchors.append((number, "list_item", " ".join([text] + [s[0] for s in subitems]), None, None))
        elif kind == "table":
            anchors.append((block[3], "table_head", " | ".join(block[1]), None, block[1]))
            for cells, number in block[2]:
                anchors.append((number, "table_row", " | ".join(cells), None, cells))
        elif kind == "hr":
            anchors.append((block[1], "hr", "", None, None))
    anchors.sort(key=lambda a: a[0])
    return title, anchors


def parts(body: str) -> list[str]:
    """The parts of a body that a page shows one by one, as texts: a paragraph or block quote with its lines
    joined, a heading, a list item with its sub-items, and every cell of a table line on its own. Marks are read
    in these (``malformed_marks`` in ``read``, ``marks.specs``), never across two of them."""
    return [part for found in passage_parts(body) for part in found]


def passage_parts(body: str) -> list[list[str]]:
    """``parts`` of a body by passage: one list per passage of ``read``, in the order of their positions (a
    table line gives its cells, every other passage its one text)."""
    return [cells if cells is not None else [text]
            for _, kind, text, _, cells in _anchors(body.split("\n"))[1] if kind != "hr"]


def read(body: str) -> tuple[str | None, list[dict]]:
    """(title, passages) of an article body. A passage is {position, kind, text, label, section,
    table_head, claims, neighbours, start, end, text_sha256, context_sha256}; ``start``/``end`` are the
    character offsets of its source in ``body``; ``neighbours`` the positions of its direct neighbours
    in the same section."""
    lines = body.split("\n")
    offsets, total = [], 0
    for line in lines:
        offsets.append(total)
        total += len(line) + 1
    title, anchors = _anchors(lines)
    passages, headings, table_head = [], {}, ""
    for index, (number, kind, text, level, cells) in enumerate(anchors):
        if kind == "hr":
            continue
        if kind in ("title", "heading"):  # a heading stands under the headings of higher levels only
            headings = {k: v for k, v in headings.items() if k < level}
        section = " / ".join(headings[k] for k in sorted(headings))
        if kind != "table_row":
            table_head = ""
        end_line = anchors[index + 1][0] - 1 if index + 1 < len(anchors) else len(lines)
        if kind == "table_head":
            end_line = number + 1  # header and separator line
        while end_line > number and not lines[end_line - 1].strip():
            end_line -= 1
        start, end = offsets[number - 1], offsets[end_line - 1] + len(lines[end_line - 1])
        # What the pages would read otherwise than the checks, in the parts the pages show one by one: each cell
        # of a table line (the joined line could close in one cell a mark opened in another).
        # A block quote is read as quoted (``malformed_marks``' ``block_quote``); every other part as before.
        malformed = [m for part in (cells if cells is not None else [text])
                     for m in (malformed_marks(part, True) if kind == "quote" else malformed_marks(part))]
        if kind == "title":
            malformed += title_marks(text)
        text = " ".join(text.split())
        label = None
        if m := LABEL.search(text):
            label, text = m.group(1), text[:m.start()].rstrip()
        if kind in ("title", "heading"):
            headings[level] = text
        if kind == "table_head":
            table_head = text
        passages.append({"position": len(passages) + 1, "kind": kind, "text": text, "label": label,
                         "section": section, "table_head": table_head if kind == "table_row" else "",
                         "claims": sorted({row_number(c) for c in claim_marks(text)}),
                         "shares": sorted(set(share_marks(text))),
                         "malformed_share_marks": len(any_share_marks(text)) != len(share_marks(text)),
                         "malformed_marks": malformed,
                         "start": start, "end": end,
                         "text_sha256": hash_rules.passage_text(kind, label, text)})
    for i, passage in enumerate(passages):
        neighbours = [j for j in (i - 1, i + 1) if 0 <= j < len(passages)
                      and passages[j]["section"] == passage["section"]]
        passage["neighbours"] = [passages[j]["position"] for j in neighbours]
        passage["context_sha256"] = hash_rules.passage_context(title, passage["kind"], passage["section"],
                                                               passage["table_head"],
                                                               [passages[j]["text_sha256"] for j in neighbours])
    return title, passages


FLOW_TITLE = "a flowing text has exactly one title: one heading of level 1 ('# …'), with text"
FLOW_SOURCE_MARK = ("a flowing text cites a document only through a locked quote ([[A<number>]] of a verbatim "
                    "claim); a source mark is not possible in it")
FLOW_SHOWN_TEXT = ("a locked quote is cited as [[A<number>]] alone: its wording comes from the stored original, "
                   "a shown text is not possible")
FLOW_SHARE = "a flowing text cites no share ([[G:…]])"
FLOW_PLACEHOLDER = "a line stands as [gesperrt]: replace or delete it"
FLOW_BLOCK_QUOTE = ("a block quote of a flowing text is one locked quote ([[A<number>]] alone) or an interview "
                    "quote that cites nothing and whose last line is '— Name, JJJJ-MM-TT'")
ORDINARY_ONLY = "a flowing text (ADR-082) has no review of single passages"
# The draft of a flowing text for a model (ADR-082): the roles, the statuses in which a version is a draft, and the
# format of the marker a run stored by ``Articles.store_model_result`` carries in its configuration (``flow``).
FLOW_ROLES = ("writer", "checker", "styler")
FLOW_DRAFT_STATUSES = ("draft", "in_review")
FLOW_RUN_FORMAT = 1
FLOW_ONLY = "only the draft of a flowing text (ADR-082) goes to a model for writing and checking"
_SHA256 = re.compile(r"[0-9a-f]{64}")
# Why ``Articles.store_model_result`` stored nothing it can vouch for, when the error came at or after the commit:
# the proposals may be stored (``KnowledgeStore.propose``, ``outcome_uncertain``). It says no more than is known.
FLOW_STORE_UNCERTAIN = "whether the run and its proposals were stored is not certain; look at the proposals of the text"
# What is not built for a flowing text yet (ADR-082, points 6 and 8) is refused, never made by the rules of an
# ordinary article: the pages and the manifest of an export state that every passage was reviewed one by one.
FLOW_NO_EXPORT = ("a flowing text (ADR-082) cannot be exported or previewed yet: the released page of an article "
                  "states that every passage was reviewed one by one, which does not hold for it")
FLOW_NO_PART = ("a flowing text (ADR-082) cannot be part of a collection yet: a collection states that every passage "
                "of its parts was reviewed one by one")


def flow_problems(body: str) -> list[dict]:
    """What in ``body`` breaks the rules of a flowing text (ADR-082), as ``{position, code, problem}`` per passage
    of ``read(body)`` (``position`` None: the whole text). One answer for saving (the first refuses) and for a
    stored version (``Articles.problems``). Never the wording of a passage.

    - ``title_rule``: not exactly one heading of level 1, or one without text;
    - ``flow_source_mark``: a source mark (a document, a quote from it, a Vorschrift): nothing in the body pins
      its place, so it is no locked quote;
    - ``flow_shown_text``: a claim mark with a shown text;
    - ``flow_share``: a share mark;
    - ``flow_block_quote``: a block quote that is neither one claim mark alone nor an interview quote (it cites
      no claim, has text, and its last line is ``flowtext.interview_line``)."""
    lines = body.split("\n")
    found = []
    titles = [text for _, kind, text, level, _ in _anchors(lines)[1] if kind in ("title", "heading") and level == 1]
    if len(titles) != 1 or not LABEL.sub("", titles[0]).strip():
        found.append({"position": None, "code": "title_rule", "problem": FLOW_TITLE})
    for p, shown in zip(read(body)[1], passage_parts(body)):
        def note(code: str, problem: str, where=p["position"]) -> None:
            found.append({"position": where, "code": code, "problem": problem})
        if any(marks.specs_in(part) for part in shown):
            note("flow_source_mark", FLOW_SOURCE_MARK)
        if any(end - start != len(number) + 5 for part in shown
               for start, end, number in _cited(part, "[[A", _CLAIM_NUMBER)):
            note("flow_shown_text", FLOW_SHOWN_TEXT)
        if p["shares"] or p["malformed_share_marks"]:
            note("flow_share", FLOW_SHARE)
        if p["kind"] == "quote" and claim_mark(p["text"]) is None:
            quoted = [line.strip()[1:].strip() for line in body[p["start"]:p["end"]].split("\n") if line.strip()]
            said = " ".join(quoted[:-1]).strip()
            if p["claims"] or not said or not flowtext.interview_line(LABEL.sub("", quoted[-1])):
                note("flow_block_quote", FLOW_BLOCK_QUOTE)
    return found


def holds_placeholder(body: str) -> bool:
    """Whether a line of a flowing text is what ``editable`` shows for blocked wording."""
    return any(line.lstrip(" \t>#*-").startswith(HIDDEN) for line in body.split("\n"))


def quote_places(body: str) -> list[dict]:
    """The passages of a flowing text (``read``) after which a locked quote can stand on its own: not between two
    items of a list (or an item and the line that goes on with it) or two rows of a table, not between words or a quote
    and the line that says who said them, and not in the part on what was checked (``flowtext.limits_lines``) or in the
    fields for search engines."""
    passages, found, limits = read(body)[1], [], flowtext.limits_lines(body)
    end = len(flowtext.split_seo(body)[0])          # the fields for search engines are no text
    for passage, after in zip(passages, [*passages[1:], None]):
        first, last = (body.count("\n", 0, at) for at in (passage["start"], max(passage["start"], passage["end"] - 1)))
        if any(limits[first:last + 1]) or passage["start"] >= end:
            continue
        kind, follows = passage["kind"], after["kind"] if after else ""
        if kind == follows == "list_item" or kind == "list_item" and follows == "paragraph" \
                and "\n\n" not in body[passage["end"]:after["start"]] \
                or kind in ("table_head", "table_row") and follows == "table_row" \
                or after and follows != "quote" and flowtext.begins_with_speaker(after["text"]):
            continue
        found.append(passage)
    return found


def with_quote(body: str, position: int, claim: int) -> str:
    """``body`` with the locked quote of ``claim`` as a paragraph of its own after passage ``position``, which must be
    one of ``quote_places``; nothing else changes."""
    place = next((p for p in quote_places(body) if p["position"] == position), None)
    if place is None:
        raise ValueError(f"no quote can stand after passage {position}")
    rest = body[place["end"]:].lstrip("\n")
    return f"{body[:place['end']]}\n\n> [[A{claim}]]\n" + (f"\n{rest}" if rest else "")


def word_diff(old: str, new: str) -> list[dict]:
    """Word-level differences of two texts: [{op: replace|delete|insert, old, new}]."""
    a, b = old.split(), new.split()
    return [{"op": op, "old": " ".join(a[i1:i2]), "new": " ".join(b[j1:j2])}
            for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]


# The one rule for the fields shown beside or around the text of an article (Paket 9, owner decision 7): a title
# given beside the body, the tools entry, the purpose of an approval or an export, the title of a collection, the
# label of a case document a page names. Each field is named in a message, never its wording.
FIELD_MARK = ("holds [[ (also with invisible characters between), which a page would show as the opening of a mark; "
              "write [ [ with a space")
FIELD_UNCHECKED = "cannot be checked against hidden wording now (the marks of the wordings are not complete); try " \
                  "again later"
PUBLIC_UNCHECKED = "cannot be checked against wording hidden in the public area now ({}); try again later"
PUBLIC_OTHER_VERSION = ("cannot be checked against wording hidden in the public area: its knowledge database is not at "
                        "the current version ('knowledge migrate' without --workspace brings an older one up to date)")
PUBLIC_MARKS_WANTING = ("cannot be checked against wording hidden in the public area: the marks of its wordings are "
                        "not complete ('knowledge migrate' without --workspace makes them anew)")
SHARES_UNREADABLE = ("the shares addressed to this workspace cannot be read now, so the text cannot be checked "
                     "against them")


def field_obstacles(fields: dict, texts: "HiddenWordings | None", shares=None, *, own=True) -> list[str]:
    """Why fields shown as plain text beside or around the text of an article may not stand as they are (Paket 9):
    the one rule for every field, asked where a field is typed (``Articles.create``, ``save``, ``set_status``,
    ``Collections``, ``CaseStore.correct``), where a version is judged (``Articles.problems``, ``approval``) and
    at every way out (the preflight and the last check of an export, the protection decision of a subject).

    ``fields``: ``{name: text}``, the name saying which field it is (``the tools entry``); empty fields are
    skipped. Each field is judged on its own:

    - typed by a person (``own``: True, False or the names of such fields): ``[[`` as a reader sees it
      (``marks.opens_mark``, also with invisible characters between) – the page would show the opening of a mark
      that no check read;
    - it repeats hidden wording (``texts``, ``HiddenWordings``; None when the workspace has no knowledge database):
      the hidden claims and quotes it repeats, by their number;
    - it repeats the wording of a shared claim (``shares``: a function giving ``(uid, wording)`` of the shares to
      compare with, the shares the text cites or rests on; nothing of another workspace is copied, ADR-077).

    For a workspace the wordings hidden in the public area count as its own do (``HiddenWordings.there``).

    One search for the candidates of all fields. When the wording marks are not complete (``StoreError``), the public
    area cannot be asked (``PublicUnchecked``) or the shares cannot be read, the obstacle says that the fields cannot
    be checked now: never a pass, never a crash.
    Reads only; the messages name the field and the claim, never the wording."""
    given = {name: text for name, text in fields.items() if isinstance(text, str) and text.strip()}
    found: list[str] = []
    if not given:
        return found
    for name, text in given.items():
        if (own if isinstance(own, bool) else name in own) and marks.opens_mark(text):
            found.append(f"{name} {FIELD_MARK}")
    normalized = {name: _text(text) for name, text in given.items()}
    if texts is not None:
        try:
            texts.look_up(list(normalized.values()))          # one search for all of them (#204)
            for name, text in normalized.items():
                found += [f"{name} repeats {what}" for what, _ in texts.here(text)]
        except StoreError:
            found.append(f"{' and '.join(given)} {FIELD_UNCHECKED}")
    if shares is not None:
        try:
            for uid, wording in shares():
                found += [f"{name} repeats the wording of the shared claim of share {uid}"
                          for name, text in normalized.items() if repeats(_norm(wording), text)]
        except shared.UNREADABLE:
            found.append(SHARES_UNREADABLE)
    if texts is not None:
        found += _public_obstacles(texts, normalized)
    return list(dict.fromkeys(found))


def plain_field_obstacles(ctx, authority, fields: dict, *, own=True) -> list[str]:
    """``field_obstacles`` for fields that leave outside an article (a package, a share, what is typed into a case):
    against the hidden wordings of the workspace and of the public area, whose blocks count in every workspace, read
    only, and the wording of every claim shared with it. Each field is asked as written and as a reader sees it
    (``_as_seen``)."""
    found = field_obstacles(fields, None, own=own)      # ``[[`` as it was typed, not as decoding makes it
    fields = {name: _as_seen(text) for name, text in fields.items()}
    knowledge = KnowledgeStore(ctx, authority, read_only=True)
    texts = Articles(knowledge)._hidden_texts(record=False) \
        if knowledge.path.is_file() and not knowledge.path.is_symlink() else None

    def received():
        uids = [item["share"] for item in shared.received(ctx, authority, purposes=False)] if ctx.is_private else []
        return shared.wording(ctx, authority, uids) if uids else ()
    found += field_obstacles(fields, texts, received, own=False)
    if texts is None:       # no knowledge of its own yet: the public area is asked all the same
        found += _public_obstacles(HiddenWordings(knowledge, False),
                                   {name: _text(text) for name, text in fields.items()
                                    if isinstance(text, str) and text.strip()})
    return found


_QUOTE_SIGNS = re.compile(r"(?m)^[^\S\n]*(?:>[^\S\n]*)+")
APART = "\n\u241e\n"      # between two forms of a text: a sign no wording holds, so none is found across them


def _as_seen(text):
    """``text`` and, behind it, what a reader sees otherwise than it is written: the lines of a block quote without
    their ``>`` (a page joins them) and each web address decoded (``read_forms``), with or without ``https://``: a
    word that holds ``%``, ``+``, ``://``, ``-`` or ``_``. For the search of wordings only."""
    if not isinstance(text, str) or not text.strip():
        return text
    more = [plain] if (plain := _QUOTE_SIGNS.sub("", text)) != text else []
    for word in dict.fromkeys(text.split()):
        if any(sign in word for sign in ("%", "+", "://", "-", "_")):
            more += read_forms(word)[1:]
    return APART.join([text, *more])


def _public_knowledge(ctx, authority) -> KnowledgeStore | None:
    """The knowledge of the public area, read only, or None where there never was any."""
    knowledge = KnowledgeStore(ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=ctx.public_providers),
                               authority, read_only=True)
    return knowledge if knowledge.path.exists() or knowledge.path.is_symlink() else None

COPY_OF = "Buchfassung von "       # + the uid of the version, in ``source_name`` of version 1 (``Articles.copy``)
_COPY = re.compile(re.escape(COPY_OF) + r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


class PublicUnchecked(StoreError):
    """What is hidden in the public area cannot be asked now, so no text of the workspace is said to repeat none of
    it. ``reason``: why, as a person may read it (the kind of error only, no path). A ``StoreError``, so it ends
    whatever a store that cannot be read ends."""

    def __init__(self, error: Exception):
        said = str(error)                   # which of the two that waiting does not mend; never handed on
        self.reason = (PUBLIC_OTHER_VERSION if "schema version" in said
                       else PUBLIC_MARKS_WANTING if "marks of the wordings" in said
                       else PUBLIC_UNCHECKED.format(type(error).__name__))
        super().__init__("store_unavailable", f"the text {self.reason}")


def names_purpose(obstacles: list[str]) -> bool:
    """Whether one of the obstacles of ``field_obstacles`` is about „the purpose“, also beside another field („the
    title of the collection and the purpose cannot be checked …“): then no message names the purpose."""
    return any(re.match(r"(?:the .+ and )?the purpose ", o) or o == SHARES_UNREADABLE for o in obstacles)


def not_asked(reason: str | None) -> bool:
    """Whether something is hidden only because the public area cannot be asked now (``PublicUnchecked.reason``)."""
    return bool(reason) and reason.startswith("cannot be checked against wording hidden in the public area")


@contextlib.contextmanager
def _asking_public():
    """Whatever goes wrong while the public area is read is one ``PublicUnchecked``."""
    try:
        yield
    except PublicUnchecked:
        raise
    except (StoreError, KnowledgeError, sqlite3.Error, OSError) as error:
        raise PublicUnchecked(error) from None


def _public_unchecked(names, error: PublicUnchecked) -> str:
    named = list(names)
    if len(named) > 4:                      # a case can have hundreds of fields; the reason stands behind them
        named = named[:3] + [f"{len(named) - 3} more fields"]
    return f"{' and '.join(named)} {error.reason}"


def public_marks_obstacles(ctx, authority, name: str = "the case") -> list[str]:
    """Before an approval or an output to third parties (``name``: of what): an obstacle if a wording of the public
    area could be overlooked by ``HiddenWordings.there`` because of its mark: marks not computed or made another way
    (``marks_open``), or a hidden wording without any. Wordings there that are not hidden hold nothing, whatever their
    marks. Reads the key of every wording there once, so it is asked once for an approval or an output, never for a
    page."""
    if not ctx.is_private:
        return []
    try:
        with _asking_public():
            if (knowledge := _public_knowledge(ctx, authority)) is None:
                return []
            wanting = _hidden_without_mark(knowledge)
    except PublicUnchecked as error:
        return [_public_unchecked([name], error)]
    return [f"{name} {PUBLIC_MARKS_WANTING}"] if wanting else []


def _hidden_without_mark(knowledge) -> bool:
    """Whether the marks of ``knowledge`` (read only) are open, or a wording hidden there now that is long enough to be
    searched has no mark. The wordings without a mark, none in a sound database, are asked for blocks as ``within``
    asks its candidates."""
    if knowledge_store.SCHEMA_VERSION < 17:
        return False
    with knowledge._db() as db:
        if not knowledge_store.marks_wanting(db):
            return False
        if marks_open(db):
            return True
        bare = [(kind, dict(row)) for kind, column, table, where in knowledge_store.MARK_KINDS for row in db.execute(
            f"SELECT t.*, t.{column} AS wording FROM {table} t WHERE COALESCE(t.{column}, '') != '' {where} AND NOT "
            f"EXISTS (SELECT 1 FROM wording_marks m WHERE m.kind = '{kind}' AND m.id = t.id)")
            if len(_norm(row["wording"])) >= MIN_REUSE_CHARS]
    knowledge._sweep(sorted({row["id"] if kind == "claim" else row["claim"] for kind, row in bare}))
    with knowledge._db() as db:
        return any((knowledge._block(db, "claim", row["id"]) or knowledge._derived_hidden(db, row["id"]))
                   if kind == "claim" else knowledge._hidden_evidence(db, row) for kind, row in bare)


def _public_obstacles(texts: "HiddenWordings", normalized: dict[str, str]) -> list[str]:
    """The wordings hidden in the public area that the fields repeat (``{name: normalized text}``), for a workspace:
    each by its number there. What cannot be read there now is an obstacle that names the kind of error only, never a
    pass."""
    try:
        texts.look_up_there(list(normalized.values()))
        return [f"{name} repeats {what}" for name, text in normalized.items() for what, _ in texts.there(text)]
    except PublicUnchecked as error:
        return [_public_unchecked(normalized, error)]


def foreign_text_obstacles(ctx, authority, text: str) -> list[str]:
    """Why a text that was written outside the knowledge layer (a Markdown report handed to a package) must
    not leave with the content of this workspace. Reasons only, never the wording that was found:

    - it says of itself that it is an internal working copy (``Zweck: interne Arbeitsfassung …``, as
      ``article export`` writes it): a working copy is released as an article, with its checks, not as a report;
    - it cites claims or shares (``[[A7]]``, ``[[G:…]]``), which stand for protected content only the knowledge
      layer resolves;
    - it repeats the wording of a claim or a quote that is hidden here or in the public area (blocked, withdrawn,
      resting on a blocked original);
    - it repeats the wording of a claim another workspace shared with this one (ADR-077: nothing of it is
      copied).

    The last two are ``plain_field_obstacles`` for the one field ``it`` (a report holds source marks, so ``[[`` is
    no obstacle here). Reads only. What a person writes in their own words about protected content cannot be
    recognized here."""
    found = []
    normalized = _text(text)
    if _norm(INTERNAL_EXPORT) in normalized:
        found.append("it is an internal working copy of an article (not released, not for passing on); release "
                     "the article instead")
    if claim_marks(text) or any_share_marks(text):
        found.append("it cites claims or shares of the knowledge layer ([[A…]], [[G:…]]), which a package does "
                     "not resolve")
    found += plain_field_obstacles(ctx, authority, {"it": text}, own=False)
    return list(dict.fromkeys(found))


def _text_missing(status: dict) -> str | None:
    """Of the status of a claim: the message of a quote whose check of today is not possible because today's
    text version of its original is not stored (``KnowledgeStore._recheck``), or None. It names the original and
    the way to make the text version, nothing of the quote."""
    return next((today["text_missing"] for _, today in sorted(status["quote_today"].items())
                 if today.get("text_missing")), None)


class VersionConflict(KnowledgeError):
    """Another version of the article was saved after the one a person acted on (C1.0e)."""


def _conflict(basis: int, now: int) -> VersionConflict:
    return VersionConflict(f"the change was made on version {basis or '–'}, the article is now at version "
                           f"{now or '–'}; look at the current version first")


class HiddenWordings:
    """What ``Articles._hidden_texts`` returns: the hidden wordings of one workspace as one call sees them, and with
    them those of the public area, whose blocks count in every workspace (``there``; read only, nothing is recorded in
    it). What cannot be read there now raises ``PublicUnchecked``: it is never "nothing hidden".

    ``within(normalized)`` answers from the text that is checked (#204, ADR-081): the claims and quotes whose
    stored mark is the fingerprint of a place in that text are the candidates; those whose whole wording the text
    repeats are brought up to date and asked for blocks, by the same rules as ever. Nothing about whether a wording is hidden is
    taken from a mark. What was decided about a candidate holds for this object, so one call decides once; the
    object is never kept beyond the call that made it.

    Iterating reads every claim and quote of the workspace (not of the public area), as before #204: (what, normalized text) of each
    hidden one. It is the reference the tests compare ``within`` with; no page uses it."""

    def __init__(self, knowledge: KnowledgeStore, record: bool):
        self.k, self.record = knowledge, record
        self._decided: dict[tuple[str, int], tuple[str, str] | None] = {}
        self._all: list[tuple[str, str]] | None = None
        # what this object found: the marks of a text, the marks looked up, the candidates per mark, the answers
        self._marks_of: dict[str, frozenset] = {}
        self._looked: set[int] = set()
        self._by_mark: dict[int, list] = {}
        self._answers: dict[str, list] = {}
        self._public: HiddenWordings | None | bool = False      # those of the public area; False: not asked for yet
        self._refused: PublicUnchecked | None = None            # why the public area could not be asked: asked once
        self._claims: dict[int, str | None] = {}                # ``hidden_claims``: asked once per claim

    def hidden_claims(self, claims) -> dict[int, str | None]:
        """``KnowledgeStore.hidden_among``, each claim asked once by this object: the versions of a text cite the same."""
        new = set(claims) - self._claims.keys()
        if new:
            self._claims |= self.k.hidden_among(new)
        return self._claims

    def _of_public(self) -> "HiddenWordings | None":
        """The hidden wordings of the public area, or None: this is the public area, or nothing was ever hidden there.
        Opened once for this object, when it is first needed."""
        if self._public is False:
            ctx = self.k.ctx
            with self._asking():
                knowledge = _public_knowledge(ctx, self.k.authority) if ctx.is_private else None
            self._public = HiddenWordings(knowledge, False) if knowledge is not None else None
        return self._public

    @contextlib.contextmanager
    def _asking(self):
        """``_asking_public`` for this object: what could not be asked once is not asked again by it, so one call gives
        one answer."""
        if self._refused is not None:
            raise self._refused
        try:
            with _asking_public():
                yield
        except PublicUnchecked as error:
            self._refused = error
            raise

    def look_up_there(self, texts: list[str]) -> None:
        """``look_up`` for the public area: one search for many texts that ``there`` is asked about."""
        if (public := self._of_public()) is not None:
            with self._asking():
                public.look_up(texts)

    def there(self, normalized: str) -> list[tuple[str, str]]:
        """As ``here``, of the wordings hidden in the public area; each is named as one of that area, so its number
        is never taken for one of this workspace."""
        if (public := self._of_public()) is None:
            return []
        with self._asking():
            return [(f"{what} of the public area", text) for what, text in public.here(normalized)]

    def places_there(self, places) -> list[str | None]:
        """For each place in an original (SHA-256 of the original, SHA-256 of its text, character range or None, quote):
        the quote hidden in the public area whose place it is, that it lies within or holds
        (``KnowledgeStore.hidden_place``), or None."""
        places = list(places)
        if not places or (public := self._of_public()) is None:
            return [None] * len(places)
        with self._asking(), public.k._db() as db:
            found = [public.k.hidden_place(db, *place) for place in places]
        return [what and re.sub(r"(?<=hidden evidence )\d+", r"\g<0> of the public area", what, count=1)
                for what in found]

    def __iter__(self):
        k = self.k
        with k._db() as db:
            ids = [r["id"] for r in db.execute("SELECT id FROM claims")]
        if self.record or k.read_only:      # a store that is only read records nothing, it hides (``_sweep``)
            k._sweep(ids)
        else:
            k._ask_changed(ids)     # reads only: what is never recorded is asked here (#207, Paket 3 point 4)
        found = []
        with k._db() as db:
            for row in db.execute("SELECT id, text FROM claims"):
                if (k._block(db, "claim", row["id"]) or k._derived_hidden(db, row["id"])) \
                        and len(_norm(row["text"])) >= MIN_REUSE_CHARS:
                    found.append((f"the wording of hidden claim A{row['id']}", _norm(row["text"])))
            for row in db.execute("SELECT * FROM evidence WHERE kind = 'quote'"):
                if k._hidden_evidence(db, dict(row)) and len(_norm(row["quote"] or "")) >= MIN_REUSE_CHARS:
                    found.append((f"the quote of hidden evidence {row['id']}", _norm(row["quote"])))
        return iter(found)

    def _marks(self, normalized: str) -> frozenset:
        if normalized not in self._marks_of:
            self._marks_of[normalized] = frozenset(marks_within(normalized))
        return self._marks_of[normalized]

    def look_up(self, texts: list[str]) -> None:
        """Find the candidates of several normalized texts in one search (the passages of an article and its
        whole body): the claims and quotes whose mark is the fingerprint of a place in one of them, each with its
        wording as stored now. ``within`` does this for a text that was not looked up."""
        marks = sorted(set().union(*(self._marks(text) for text in texts)) - self._looked)
        if not marks or knowledge_store.SCHEMA_VERSION < 17:
            return
        with self.k._db() as db:
            if marks_open(db):
                # A mark is missing or made another way: a hidden wording could be overlooked, so nobody is
                # told that the text repeats none.
                raise StoreError("store_unavailable", "the marks of the wordings are not complete")
            found = []
            for start in range(0, len(marks), 500):
                part = marks[start:start + 500]
                found += db.execute(
                    f"SELECT kind, id, mark FROM wording_marks WHERE mark IN ({', '.join('?' * len(part))})", part)
            for kind, number, mark in found:
                if kind == "claim":
                    row = db.execute("SELECT id AS claim, text FROM claims WHERE id = ?", (number,)).fetchone()
                else:
                    row = db.execute("SELECT claim, quote AS text FROM evidence WHERE id = ? AND kind = 'quote'",
                                     (number,)).fetchone()
                if row:
                    self._by_mark.setdefault(mark, []).append((kind, number, row["claim"], _norm(row["text"] or "")))
        self._looked.update(marks)

    def _candidates(self, normalized: str) -> list[tuple[str, int, int, str]]:
        """(kind, number, claim, wording) of what begins like a place in the text; claims first, each kind by
        number, as when all are read."""
        self.look_up([normalized])
        found = {item for mark in self._marks(normalized) for item in self._by_mark.get(mark, ())}
        return sorted(found, key=lambda item: (item[0] != "claim", item[1]))

    def repeated_claims(self, normalized: str) -> set[int]:
        """The claims whose text, or one of whose quotes, ``normalized`` (a normalized text) repeats word for word,
        **hidden or not** (ADR-082: what the draft of a flowing text uses besides what it cites). Found as
        ``within`` finds its candidates, by the marks (index ``wording_marks_mark``), each compared in full;
        nothing is brought up to date or asked for blocks. Raises ``StoreError`` while the marks are not complete."""
        return {claim for _, _, claim, wording in self._candidates(normalized) if repeats(wording, normalized)}

    def within(self, normalized: str) -> list[tuple[str, str]]:
        """(what, normalized text) of every hidden wording that ``normalized`` (a normalized text) repeats: those of
        the workspace (``here``), then those of the public area (``there``)."""
        return self.here(normalized) + self.there(normalized)

    def unasked(self) -> str | None:
        """Why the public area cannot be asked now (``PublicUnchecked.reason``), or None: tells an approval that
        cannot be checked now from one that no longer holds."""
        try:
            self.look_up_there(["a text long enough to be searched"])
        except PublicUnchecked as error:
            return error.reason
        return None

    def reason(self, normalized: str) -> str | None:
        """Why a normalized text may not be shown or stored, as a passage names it: ``repeats …`` (the first of
        ``within``), or that the public area cannot be asked now (``PublicUnchecked.reason``): then the text is hidden
        and the page around it stays. None: it repeats nothing hidden."""
        own = next((f"repeats {what}" for what, _ in self.here(normalized)), None)
        if own:             # known, whether or not the public area can be asked
            return own
        try:
            return next((f"repeats {what}" for what, _ in self.there(normalized)), None)
        except PublicUnchecked as error:
            return error.reason

    def here(self, normalized: str) -> list[tuple[str, str]]:
        """Of the wordings hidden in this workspace: claims first, each kind by number."""
        k = self.k
        if knowledge_store.SCHEMA_VERSION < 17:     # a store held at an earlier version (tests of earlier steps)
            if self._all is None:
                self._all = list(self)
            return [item for item in self._all if repeats(item[1], normalized)]
        if normalized in self._answers:
            return self._answers[normalized]
        # A candidate only begins like a place in the text. Many wordings can begin alike, so each is compared in
        # full first (its text is at hand), and only one the text really repeats is brought up to date and asked
        # whether it is hidden.
        repeated = [(kind, number, claim) for kind, number, claim, wording in self._candidates(normalized)
                    if repeats(wording, normalized)]
        new = [item for item in repeated if item[:2] not in self._decided]
        if new:
            if self.record or k.read_only:
                k._sweep(sorted({claim for _, _, claim in new}))
            else:
                k._ask_changed(sorted({claim for _, _, claim in new}))
            with k._db() as connection, blocks.reading(connection) as db:       # one state; the public area opened once
                for kind, number, _ in new:
                    self._decided[(kind, number)] = None
                    if kind == "claim":
                        row = db.execute("SELECT id, text FROM claims WHERE id = ?", (number,)).fetchone()
                        if row and (k._block(db, "claim", number) or k._derived_hidden(db, number)) \
                                and len(_norm(row["text"])) >= MIN_REUSE_CHARS:
                            self._decided[(kind, number)] = (f"the wording of hidden claim A{number}",
                                                             _norm(row["text"]))
                    else:
                        row = db.execute("SELECT * FROM evidence WHERE id = ? AND kind = 'quote'",
                                         (number,)).fetchone()
                        if row and k._hidden_evidence(db, dict(row)) \
                                and len(_norm(row["quote"] or "")) >= MIN_REUSE_CHARS:
                            self._decided[(kind, number)] = (f"the quote of hidden evidence {number}",
                                                             _norm(row["quote"]))
        self._answers[normalized] = [self._decided[item[:2]] for item in repeated
                                     if self._decided[item[:2]] is not None
                                     and repeats(self._decided[item[:2]][1], normalized)]
        return self._answers[normalized]



def case_of_claims(knowledge, claims) -> str | None:
    """The one case of these claims in ``knowledge``, or None (none, several, or none readable). A function, not a
    method, so ``Articles.case_of`` asks nothing else of its object than ``k`` (as before Paket 6)."""
    cases = set()
    for claim in claims:
        try:
            cases.add(knowledge.claim(claim)["case_name"])
        except KnowledgeError:
            pass
    cases.discard("")
    return cases.pop() if len(cases) == 1 else None

class Articles:
    """The articles of one scope, kept in its knowledge database and read with the same authority.

    Every method that changes an article takes ``basis``: the number of the version the person saw (0: none
    yet). It is compared with the latest version **inside** the transaction that stores the change, so a
    change made on an older version is refused, never stored over a newer one unnoticed. ``None`` checks
    nothing (a command run on the latest version as it reads it); the command line and the Redaktion pass
    what the person saw."""

    remembered = None       # only an object a page was given one for has it

    def __init__(self, knowledge: KnowledgeStore, remembered=None):
        """``remembered`` (``remembered.Remembered``): for a page that only shows, so ``approval_shown`` need not check a
        release again while nothing changed. Nothing else asks it."""
        self.k = knowledge
        if remembered is not None:
            self.remembered = remembered

    # -- what is hidden ---------------------------------------------------------------------------

    def _hidden_texts(self, *, record: bool = True) -> "HiddenWordings":
        """The hidden claim wordings and hidden quotes of the workspace and of the public area that are long enough to
        search, for one call: ``within(text)`` finds those a text repeats. ``record`` false: nothing is recorded. A store opened
        for reading only then still asks whether each original may be used and hides what rests on one that may not;
        one opened for writing asks this only of evidence recorded as changed."""
        return HiddenWordings(self.k, record)

    def claim_repeats_hidden(self, claim: int, text: str, texts: "HiddenWordings") -> str | None:
        """What hidden wording a cited claim hands on with its text or its quotes (``its text repeats the wording of
        hidden claim A5``), or None: ``KnowledgeStore.hands_on_hidden``, the one answer (#207, Pakete 2a and 2d).
        An article that cites a claim by its identifier hands the claim's text and quotes on with it."""
        return self.k.hands_on_hidden(claim, texts, text=text)

    def _hidden(self, body: str, passages: list[dict], *, record: bool = True,
                texts: "HiddenWordings | None" = None) -> tuple[dict[int, str], str | None]:
        """({position: why it is hidden}, why the whole body is hidden). A passage is hidden when it
        cites a hidden claim (the stored reference counts, whatever the wording) or repeats hidden
        wording; the whole body when hidden wording runs across passages. ``record`` false: the same from
        what is stored now, reading only (asked by the protection decision inside a write transaction).
        ``texts``: the hidden wordings (``_hidden_texts``) a public method read at its beginning and hands on,
        so that one call reads them once (#198 4.5). They are never kept beyond that call, and the checks
        before a write and the protection decision read them anew (they pass none)."""
        if texts is None:
            texts = self._hidden_texts(record=record)
        hidden = {}
        cited = {c for p in passages for c in p["claims"]}
        now = texts.hidden_claims(cited) if record else self.k.rests_on(cited)

        def hidden_claim(claim: int) -> str | None:
            if record:
                if claim not in now:
                    return f"cites claim A{claim}, which does not exist"
                return f"cites claim A{claim} ({now[claim]})" if now[claim] else None
            return f"cites claim A{claim} ({now[claim]['hidden']})" if now[claim]["hidden"] else None
        whole = _text(body)
        normed = [_text(p["text"]) for p in passages]       # each passage's text in both forms, made once per call
        texts.look_up([whole, *normed])                     # one search for all of them (#204)
        with contextlib.suppress(PublicUnchecked):          # ``reason`` says so for each text it matters for
            texts.look_up_there([whole, *normed])
        for p, text in zip(passages, normed):
            reason = next((r for r in (hidden_claim(c) for c in p["claims"]) if r), None)
            if reason is None:
                reason = texts.reason(text)
            if reason:
                hidden[p["position"]] = reason
        try:
            across = next((f"repeats {what}" for what, text in texts.within(whole)
                           if not any(repeats(text, shown) for shown in normed)), None)
        except PublicUnchecked as error:
            across = error.reason       # nothing of it is shown, nothing is stored; the page around it stays
        return hidden, across

    def _protect(self, body: str, passages: list[dict]) -> None:
        """Refuse new text that cites, or repeats verbatim, a blocked or withdrawn claim or quote."""
        hidden, across = self._hidden(body, passages)
        if not_asked(across):
            raise KnowledgeError(f"the text {across}")
        if hidden:
            position, reason = next(iter(hidden.items()))
            raise KnowledgeError(f"passage {position} {reason} and may not be used in an article")
        if across:
            raise KnowledgeError(f"the text {across}")
        self._protect_shares(body, passages)
        for p in passages:   # #201: a mark the pages would read otherwise than these checks
            if p.get("malformed_marks"):
                raise KnowledgeError(f"passage {p['position']}: {p['malformed_marks'][0]}; {MARK_FORMS}")

    def title_hidden(self, title: str | None, texts: "HiddenWordings | None" = None) -> bool:
        """Whether a title (of a version, of an article without one, of a collection part) repeats hidden
        wording now: asked as a passage is (``_shown``), whether or not a passage carries it. ``texts``: see
        ``_hidden``; without, read only (no sweep, no record), so it may be asked anywhere, also inside the
        transaction of a release."""
        if not (title or "").strip():
            return False
        if texts is None:
            texts = self._hidden_texts(record=False)
        return texts.reason(_text(title)) is not None

    def shown_title(self, title: str | None, texts: "HiddenWordings | None" = None) -> str | None:
        """A stored title as it may be shown and written out: ``[gesperrt]`` while it repeats hidden wording."""
        return HIDDEN if self.title_hidden(title, texts) else title

    def shown_field(self, text: str | None, texts: "HiddenWordings | None" = None) -> str | None:
        """A stored field beside the text (a purpose in a list of exports) as it may be shown: ``[gesperrt]`` while it
        repeats hidden wording or this cannot be checked now (``field_obstacles``), else as stored."""
        if not (text or "").strip():
            return text
        found = field_obstacles({"it": text}, texts if texts is not None else self._hidden_texts(record=False),
                                own=False)
        return HIDDEN if found else text

    def shown_fields(self, values: list, texts: "HiddenWordings | None" = None) -> list:
        """``shown_field`` of each of many stored fields (a listing over the whole store), their candidates found in
        one search (``HiddenWordings.look_up``) instead of one per field. Where that search fails, each field is
        asked on its own and so says it cannot be checked now (``[gesperrt]``), as ``shown_field`` does."""
        texts = texts if texts is not None else self._hidden_texts(record=False)
        given = [_text(value) for value in values if isinstance(value, str) and value.strip()]
        if given:
            with contextlib.suppress(StoreError):
                texts.look_up(given)
                texts.look_up_there(given)
        return [self.shown_field(value, texts) for value in values]

    def _shares_of(self, passages: list[dict]) -> list[str]:
        """The shares a version cites (``[[G:…]]``) or rests on through the claims it cites (their bases, now or
        earlier): the shares a text and the fields beside it are compared with (``_protect_shares``)."""
        through = set()
        for claim in sorted({c for p in passages for c in p["claims"]}):
            try:
                through |= {b["share"] for b in self.k._basis_now(claim)["bases"]}
            except KnowledgeError:
                continue
        return sorted({uid for p in passages for uid in p.get("shares", [])} | through)

    def share_wordings(self, uids):
        """For ``field_obstacles``: a function giving ``(uid, wording)`` of the shares ``uids`` (``_shares_of``),
        read with their checks at its first call and kept for that one call; None when there are none."""
        uids = sorted(uids or ())
        if not uids:
            return None
        read: list = []

        def wordings():
            if not read:
                read.append(list(shared.wording(self.k.ctx, self.k.authority, uids)))
            return read[0]
        return wordings

    def field_obstacles(self, fields: dict, passages: list[dict] | None = None, *, own=True,
                        texts: "HiddenWordings | None" = None) -> list[str]:
        """``field_obstacles`` (the one rule) for fields beside an article version: against the hidden wordings
        (``texts``, else read only now) and the wording of the shares the version's ``passages`` cite or rest on."""
        return field_obstacles(fields, texts if texts is not None else self._hidden_texts(record=False),
                               self.share_wordings(self._shares_of(passages or [])), own=own)

    def _protect_title(self, title: str, body: str) -> None:
        """A title that is not the body's own heading (given beside it, or the article's; r3-alltag-3): stored
        apart from the body, it is never one of the passages ``_shown`` hides, so it is checked here as the body is.
        It is read as the first heading of the body it will stand above; hidden wording in it, or running from it
        into the body, refuses the save. The message names no wording."""
        composed = f"# {title}\n\n{body}"
        hidden, across = self._hidden(composed, read(composed)[1])
        unasked = next((r for r in (across, *hidden.values()) if not_asked(r)), None)
        if unasked:
            raise KnowledgeError(f"the text {unasked}")
        if hidden or across:
            raise KnowledgeError(TITLE_HIDDEN)

    def _standing(self, uids) -> dict[str, dict]:
        """Whether each of these shares may be used here now: ``knowledge.shared.standing``, the one answer."""
        uids = sorted(set(uids))
        return shared.standing(self.k.ctx, self.k.authority, uids) if uids else {}

    def _protect_shares(self, body: str, passages: list[dict]) -> None:
        """New text that cites a share (``[[G:<uid>]]``): the mark must be well-formed and the share usable
        here now, and the text must be the person's own. A passage that repeats the wording of a shared claim
        or of one of its quotes is refused, anywhere in the text: nothing of another workspace's wording is
        stored in this one (ADR-077). The comparison reads the shared content and gives nothing of it out."""
        for p in passages:
            if p.get("malformed_share_marks"):
                raise KnowledgeError(f"passage {p['position']}: a share is cited as [[G:<uid of the share>]]")
        cited = sorted({uid for p in passages for uid in p.get("shares", [])})
        standing = self._standing(cited)
        for p in passages:
            for uid in p.get("shares", []):
                if standing[uid]["status"] != shared.ACTIVE:
                    raise KnowledgeError(f"passage {p['position']} cites share {uid}, which may not be used here "
                                         "now; only a valid share is cited")
        # The same holds on the way share -> claim of this workspace -> passage: a text that cites a claim
        # resting (now or earlier) on a share must not repeat that share's wording either.
        compared = self._shares_of(passages)
        if not compared:
            return
        whole = _text(body)
        for uid, text in shared.wording(self.k.ctx, self.k.authority, compared):
            if repeats(_norm(text), whole):
                raise KnowledgeError(f"the text repeats the wording of the shared claim of share {uid}; a passage "
                                     "on a shared claim is written in your own words, nothing of it is copied")

    @staticmethod
    def _latest_number(db, article_id: int) -> int:
        row = db.execute("SELECT MAX(number) FROM article_versions WHERE article = ?", (article_id,)).fetchone()
        return row[0] or 0

    def _hold(self, db, article_id: int, basis: int | None) -> int:
        """The latest version number now, inside the caller's transaction; a ``VersionConflict`` if it is
        not ``basis``."""
        now = self._latest_number(db, article_id)
        if basis is not None and now != basis:
            raise _conflict(basis, now)
        return now

    # -- articles and versions ------------------------------------------------------------------

    def create(self, slug: str, *, title: str, actor: str, kind: str = "artikel", flow: str | None = None,
               body: str | None = None, tools: str | None = None) -> int:
        """A new article with its own ``title``, given beside any text (Paket 9: the field rule applies to it).

        ``flow`` (a form of ``flowtext.FORMS``): a **flowing text** (ADR-082). The article and its version 1 are
        stored together or not at all, because only a version carries the marker: ``body`` (and ``tools``), else
        the title as its one heading, for a draft that arrives as a proposal. Without ``flow``, ``body`` and
        ``tools`` are refused: an ordinary article gets its text by ``save``."""
        if flow is None:
            if body is not None or tools is not None:
                raise KnowledgeError("an article is created without text; save its first version")
            return self._create(slug, title=title, actor=actor, kind=kind, beside=True)
        flowtext.marker(flow)
        self._new_article(slug, title=title, kind=kind, beside=True)
        saved = self._save(slug, body if body is not None else f"# {title.strip()}\n", actor=actor, tools=tools,
                           flow=flow, new={"title": title.strip(), "kind": kind})
        return saved["article"]

    def _create(self, slug: str, *, title: str, actor: str, kind: str, beside: bool) -> int:
        """``create``; ``beside`` false when the title is the first heading of a body that is saved next (an
        imported file): that heading is a passage and keeps the rules of a passage (a claim mark in it stays)."""
        self._new_article(slug, title=title, kind=kind, beside=beside)
        with self.k._transaction() as db:
            return self._insert_article(db, slug, title, kind, actor)

    @staticmethod
    def _insert_article(db, slug: str, title: str, kind: str, actor: str) -> int:
        if db.execute("SELECT 1 FROM articles WHERE slug = ?", (slug,)).fetchone():
            raise KnowledgeError(f"an article {slug} already exists")
        return db.execute("INSERT INTO articles (slug, title, kind, created_at, created_by) VALUES (?, ?, ?, ?, ?)",
                          (slug, title.strip(), kind, _now(), actor)).lastrowid

    def _new_article(self, slug: str, *, title: str, kind: str, beside: bool) -> None:
        """What a new article must meet, checked before anything is stored (``_create``)."""
        if not _SLUG.fullmatch(slug or ""):
            raise KnowledgeError("article name: lowercase letters, digits and hyphens, at most 64 characters")
        if kind not in KINDS:
            raise KnowledgeError(f"kind of an article must be one of {', '.join(KINDS)}")
        if not (title or "").strip():
            raise KnowledgeError("an article needs a title")
        if title_marks(title):
            raise KnowledgeError(title_marks(title)[0])
        texts = self._hidden_texts()
        reason = texts.reason(_text(title))
        if not_asked(reason):
            raise KnowledgeError(f"the title {reason}")
        if reason:                            # the message names no wording
            raise KnowledgeError(TITLE_REPEATS_HIDDEN)
        if beside:      # the one rule for a field beside the text (Paket 9); hidden wording was asked just above
            obstacles = self.field_obstacles({"the title": title}, texts=texts, own=_title_marks_first(title))
            if obstacles:
                raise KnowledgeError(obstacles[0])

    def article(self, slug: str) -> dict:
        with self.k._db() as db:
            row = db.execute("SELECT * FROM articles WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no article {slug} in {self.k.ctx.label}")
        return dict(row)

    def articles(self) -> list[dict]:
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM articles ORDER BY id")]
        return self._listed(rows)

    def articles_page(self, *, page: int, size: int, kind: str | None = None) -> dict:
        """One page of ``articles()`` (of one kind, if given), in the same order: ``rows`` as there, ``total``
        the number of articles listed over all pages, ``page`` (within 1 and ``pages``) and ``pages``. Only the
        articles of the page are read and decided (#204)."""
        where, values = ("WHERE kind = ?", (kind,)) if kind else ("", ())
        with self.k._db() as db:
            total = db.execute(f"SELECT COUNT(*) FROM articles {where}", values).fetchone()[0]
            pages = max(1, -(-total // size))
            page = min(max(1, page), pages)
            rows = [dict(r) for r in db.execute(f"SELECT * FROM articles {where} ORDER BY id LIMIT ? OFFSET ?",
                                                (*values, size, (page - 1) * size))]
        return {"rows": self._listed(rows), "total": total, "page": page, "pages": pages}

    def flowing(self) -> list[dict]:
        """The flowing texts, the one saved last first, as ``{slug, title}``; the title as it may be shown now."""
        with self.k._db() as db:
            rows = db.execute(
                "SELECT a.slug, v.title FROM articles a JOIN article_versions v ON v.article = a.id AND v.number = "
                "(SELECT MAX(number) FROM article_versions WHERE article = a.id) WHERE v.parser LIKE ? "
                "ORDER BY v.id DESC", (f"{flowtext.FLOW}/%",)).fetchall()
        texts = self._hidden_texts() if rows else None
        return [{"slug": row["slug"], "title": self.shown_title(row["title"], texts)} for row in rows]

    def listed(self, uids: set[str]) -> list[dict]:
        """The articles with these uids as ``articles()`` shows them, in the same order; only these are read and decided."""
        if not uids:
            return []
        with self.k._db() as db:
            return self._listed([dict(r) for r in db.execute("SELECT * FROM articles ORDER BY id") if r["uid"] in uids])

    def _listed(self, rows: list[dict]) -> list[dict]:
        """These rows of ``articles`` as a list shows them: the latest version as it may be shown now."""
        texts = self._hidden_texts() if rows else HiddenWordings(self.k, True)
        for row in rows:
            latest = self._raw_version(row["slug"])
            latest = self._shown(latest, texts)[0] if latest else None
            row["latest"] = {"number": latest["number"], "status": latest["status"]} if latest else None
            # The title as the article page shows it (r3-alltag-10, owner decision of 18.12.2026): the latest
            # version's title as ``_shown`` gives it, hidden only when the title itself repeats hidden wording, its
            # title passage is hidden or hidden wording runs across passages; a hidden body passage alone leaves it.
            # Without a version (or a title), the article's own title, asked the same way.
            row["title"] = latest["title"] if latest and latest["title"] else self.shown_title(row["title"], texts)
            # Whether something of the latest version is hidden now (no reason and no text: only that it is)
            row["protected"] = bool(latest and latest["protected"])
            if latest and latest["status"] == "approved":
                # The recorded status is not the answer to „is it approved now“ (B-17, #198 4.12): whether the
                # approvals of an approved version hold is asked from ``approval``, as for a collection.
                approval = self.approval_shown(row["slug"], latest["number"], texts=texts)
                row["latest"]["holds"] = approval["holds"]
                if approval["unasked"]:     # only then: whether it holds cannot be told now
                    row["latest"]["unasked"] = approval["unasked"]
        return rows

    def waiting(self) -> list[dict]:
        """The work list of articles (r3-alltag-10): each article as ``articles`` lists it whose latest version
        waits for a person, with ``problems`` (the number of obstacles, ``problems``) and ``lapsed``: a draft or
        a version in review with obstacles, and an approved version whose approval no longer holds (its
        exports are affected as well; whether an approval holds is asked from ``approval``)."""
        found = []
        for article in self.articles():
            latest = article["latest"]
            if not latest:
                continue
            lapsed = latest["status"] == "approved" and not latest.get("holds", True)
            if latest["status"] in ("draft", "in_review") or lapsed:
                problems = self.problems(article["slug"])
                if problems or lapsed:
                    found.append({**article, "problems": len(problems), "lapsed": lapsed})
        return found

    def shared_claims(self, uids) -> list[dict]:
        """The shared claims these share uids stand for, one item per uid in the order given, as a page shows
        them beside a passage or a text that cites them (r3-alltag-5). Read now through ``knowledge.shared``
        with all its checks, nothing kept: an ``active`` share with its ``claim``, ``evidence``, ``purpose``,
        ``source`` and ``protection``; any other (revoked, changed, unavailable, not addressed to this
        workspace, unreadable) with its state and **no content**. Showing another workspace's claim and
        quotes needs ``Operation.REFERENCE`` (``shared.received``). For showing only; what may be used is
        still asked from ``_standing`` at every use."""
        uids = list(dict.fromkeys(uids))
        if not uids:
            return []
        self.k.authority.require(Operation.REFERENCE)
        wanted = {uid for uid in uids if isinstance(uid, str) and UID_PATTERN.fullmatch(uid)}
        try:
            items = {item["share"]: item for item in shared.received(self.k.ctx, self.k.authority, only=wanted)} \
                if wanted else {}
        except shared.UNREADABLE:   # the share records cannot be read: nothing is shown (fail closed)
            items = {}
        nothing = {"status": shared.UNAVAILABLE, "claim": None, "evidence": [], "source": None, "purpose": None,
                   "protection": None}
        return [items.get(uid) or {"share": uid, **nothing} for uid in uids]

    def _raw_version(self, slug: str, number: int | None = None) -> dict | None:
        """A version as stored (body unredacted) with its status; for internal use only."""
        article = self.article(slug)
        with self.k._db() as db:
            sql = "SELECT * FROM article_versions WHERE article = ?" + (" AND number = ?" if number else "")
            args = (article["id"], number) if number else (article["id"],)
            row = db.execute(sql + " ORDER BY number DESC LIMIT 1", args).fetchone()
            if row is None:
                if number:
                    raise KnowledgeError(f"article {slug} has no version {number}")
                return None
            version = dict(row)
            events = [dict(r) for r in db.execute("SELECT status, note, purpose, version_sha256, binding, at, actor, uid "
                                                  "FROM article_events WHERE version = ? ORDER BY id", (version["id"],))]
            for event in events:   # an erasure of the version or of the approval after it lapses the approval
                event["erased_by"] = erasure.erased_since(
                    db, [("article_versions", version["uid"]), ("article_events", event["uid"])], event["at"]) \
                    if event["status"] == "approved" else []
        for event in events:
            event["binding"] = json.loads(event["binding"] or "{}")
        version["status"] = events[-1]["status"] if events else "draft"
        version["status_event"] = events[-1] if events else None
        version["events"] = events  # every status change: who, when, why, for which purpose
        approvals = []  # the approvals since the version last left the approved status
        for event in events:
            # a later approval for the same purpose (the pictures of a flowing text changed) replaces the earlier one
            approvals = [a for a in approvals if a["purpose"] != event["purpose"]] + [event] \
                if event["status"] == "approved" else []
        # An approval that a deletion erased the text or the record of (K2, ADR-080 section 3) no longer counts:
        # it is listed as lapsed, with the deletion as its cause, and a person approves the erased text anew.
        version["approvals"] = [a for a in approvals if not a["erased_by"]]
        version["lapsed_approvals"] = [a for a in approvals if a["erased_by"]]
        return version

    def _raw_passages(self, version: dict) -> list[dict]:
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM passages WHERE version = ? ORDER BY position",
                                                (version["id"],))]
        for row in rows:
            row["claims"] = json.loads(row["claims"])
            row["neighbours"] = json.loads(row["neighbours"])
            row["shares"] = json.loads(row.get("shares") or "[]")
        return rows

    def _only_quotes_hidden(self, version: dict, passages: list[dict], hidden: dict[int, str],
                            texts: "HiddenWordings") -> dict[int, list[int]]:
        """{position: the hidden claims} of the hidden passages of a flowing text that are the line of a source and hold
        nothing hidden but quotes hanging on it (ADR-082, addendum of 30.12.2026, stage 2): the name and the web address
        of the source stay to be read. Not where the name or the address repeats hidden wording, and not where the
        document itself is what is hidden: one stored under the address or behind the quote is blocked, may not be read
        here now, or cannot be checked. For showing only: every check before saving, releasing and handing on asks
        ``_hidden``, for which such a passage is hidden like any other. Of these quotes every length counts: one too short to
        be searched for in a text (``HiddenWordings``) may still be the name of its source."""
        if not hidden or not flowtext.form_of(version["parser"]):
            return {}
        from open_intelligence.knowledge import flownotes      # it imports this module
        lines = {line.start: line for line in flowown.source_lines(version["body"])}
        found = {}
        for p in passages:
            line = lines.get(p["start"])
            if p["position"] not in hidden or line is None or line.end != p["end"]:
                continue
            # the address also as it reads: „Max%20Mustermann.pdf“, „Max-Mustermann“
            plain = unquote(line.address)
            said = _text(f"{p['text']} {line.label} {line.address} {plain} {re.sub(r'[-_+]+', ' ', plain)}")
            if texts.reason(said) is not None:
                continue
            claims = [c for c in p["claims"] if texts.hidden_claims([c]).get(c, "does not exist")]
            try:
                behind = self.k.sources_ever(claims)
                if not claims or None in behind.values():
                    continue
                if self._holds_wording(said, claims):
                    continue
                documents = {d.sha256 for d in flownotes.held(self.k, [line.address])[line.address]}.union(*behind.values())
                if self.k.ctx.blocked_among(documents) or any(self.k._permission(sha)[0] != "ok" for sha in documents):
                    continue
            except (KnowledgeError, StoreError, CaseError, OSError, sqlite3.Error):
                continue
            found[p["position"]] = claims
        return found

    def _holds_wording(self, normalized: str, claims: list[int]) -> bool:
        """Whether a normalized text holds the wording or a quote of one of these claims, with or without the punctuation at
        its ends, or one of these is gone and can no longer be compared. Reads only; nothing of it is handed on."""
        marks = ",".join("?" * len(claims))
        with self.k._db() as db:
            wordings = [row[0] for row in db.execute(
                f"SELECT text FROM claims WHERE id IN ({marks}) UNION ALL "
                f"SELECT quote FROM evidence WHERE kind = 'quote' AND claim IN ({marks})", (*claims, *claims))]
        # one that is gone is empty, and an empty one stands in every text
        return any(erasure.wording_core(knowledge_store.wording_norm(wording or "")) in normalized for wording in wordings)

    def _shown(self, version: dict, texts: "HiddenWordings | None" = None, *, out: bool = False) -> tuple[dict, list[dict]]:
        """A version and its passages as they may be shown (``hidden_passages``: every passage that holds something
        hidden; ``hidden_quotes``: those of them of which only quotes are, ``_only_quotes_hidden``: a line of a source
        whose text is given as it stands, with the mark, never the wording; it stays ``hidden`` for everything that is
        decided or written about it. ``out``: for an output, without this exception): hidden passages without text, the body with
        ``[gesperrt]`` in their place (no body at all if hidden wording runs across passages), the title
        only if the title passage is shown and the title repeats no hidden wording (a title without heading is
        no passage), status and approval notes only while nothing is hidden. ``texts``: see ``_hidden``."""
        if texts is None:
            texts = self._hidden_texts()
        passages = self._raw_passages(version)
        hidden, across = self._hidden(version["body"], passages, texts=texts)
        apart = {} if across or out else self._only_quotes_hidden(version, passages, hidden, texts)
        gone = {position for position in hidden if position not in apart}
        # The title is asked as a passage is, also when no passage carries it (r3-alltag-10).
        title_hidden = texts.reason(_text(version["title"] or "")) is not None
        # The tools entry is a field beside the text (Paket 9): hidden while it repeats hidden wording.
        tools_hidden = self.title_hidden(version.get("tools"), texts)
        shown = dict(version)
        shown["hidden_passages"] = hidden
        shown["hidden_quotes"] = apart
        shown["protected"] = across or (f"{len(gone)} passages hidden" if gone else None) \
            or ("the title is hidden" if title_hidden else None) \
            or ("the tools entry is hidden" if tools_hidden else None) \
            or (f"{sum(map(len, apart.values()))} quotes of sources hidden" if apart else None)
        if tools_hidden:
            shown["tools"] = HIDDEN
        if across:
            shown["body"] = None
        elif gone:
            body = version["body"]
            for p in sorted((p for p in passages if p["position"] in gone), key=lambda p: -p["start"]):
                body = body[:p["start"]] + f"{HIDDEN} (Passage {p['position']})" + body[p["end"]:]
            shown["body"] = body
        hidden_heads = [p["text"] for p in passages if p["position"] in hidden and p["kind"] in STRUCTURE]
        if across or title_hidden or any(p["kind"] == "title" and p["position"] in hidden for p in passages):
            shown["title"] = HIDDEN
        # The purpose of an approval is a field beside the text (Paket 9): ``[gesperrt]`` in every list of the
        # version while it repeats hidden wording or cannot be checked now (``approval`` lets such an approval lapse).
        if any(e.get("purpose") for e in shown["events"]):
            purposes = {e["purpose"]: self.shown_field(e["purpose"], texts) for e in shown["events"] if e.get("purpose")}

            def masked(event):
                return {**event, "purpose": purposes[event["purpose"]]} if event.get("purpose") else event
            shown["events"] = [masked(e) for e in shown["events"]]
            shown["approvals"] = [masked(a) for a in shown["approvals"]]
            shown["lapsed_approvals"] = [masked(a) for a in shown["lapsed_approvals"]]
            if shown["status_event"]:
                shown["status_event"] = masked(shown["status_event"])
        if shown["protected"]:
            if shown["status_event"]:
                shown["status_event"] = {**shown["status_event"], "note": None}
            shown["approvals"] = [{**a, "note": None} for a in shown["approvals"]]
            shown["lapsed_approvals"] = [{**a, "note": None} for a in shown["lapsed_approvals"]]
            shown["events"] = [{**e, "note": None} for e in shown["events"]]
        for p in passages:
            p["hidden_quotes"] = apart.get(p["position"], [])
            p["hidden"] = hidden.get(p["position"]) or (across and "the whole version is hidden")
            # A hidden heading or table header must not show through the context of other passages.
            if across or any(head and head in p["section"] for head in hidden_heads):
                p["section"] = HIDDEN
            if across or any(head and head == p["table_head"] for head in hidden_heads):
                p["table_head"] = HIDDEN
            if p["hidden"] and not p["hidden_quotes"]:
                p["text"] = None
        return shown, passages

    def version(self, slug: str, number: int | None = None) -> dict | None:
        """A version (the latest without ``number``) with its status, as it may be shown."""
        return self.shown(slug, number)[0]

    @_together
    def shown(self, slug: str, number: int | None = None) -> tuple[dict | None, list[dict]]:
        """A version (the latest without ``number``) and its passages, as they may be shown, from one
        computation of what is hidden: what ``version`` and ``passages`` give, for a caller that needs both
        (#198 4.5). ``(None, [])`` for an article without a version."""
        version = self._raw_version(slug, number)
        return self._shown(version) if version else (None, [])

    @_together
    def editable(self, slug: str) -> tuple[dict | None, list[dict], str]:
        """The latest version and its passages (as ``shown`` gives them) and the text a person goes on writing
        from (r3-alltag-3): its body as shown, hidden passages as ``[gesperrt] (Passage n)``, so a block never
        takes the rest of the text away. Nothing at all when hidden wording runs across passages (the shown body
        is None): then the text starts empty. Without a version: the article's title as a first heading. This is
        exactly what the article page and the working copy already show; saving checks the new text as always."""
        version, passages = self.shown(slug)
        if version is None:
            title = self.article(slug)["title"]
            reason = self._hidden_texts(record=False).reason(_text(title or ""))
            if not_asked(reason):               # else ``[gesperrt]`` would be saved in place of the title
                raise KnowledgeError(f"the title {reason}")
            return None, [], f"# {HIDDEN if reason else title}\n\n"
        if not_asked(version["protected"]):     # nothing can be saved now, and an empty form would look like a loss
            raise KnowledgeError(f"the text {version['protected']}")
        return version, passages, version["body"] if version["body"] is not None else ""

    @_together
    def versions(self, slug: str) -> list[dict]:
        article = self.article(slug)
        with self.k._db() as db:
            numbers = [r["number"] for r in db.execute("SELECT number FROM article_versions WHERE article = ? "
                                                       "ORDER BY number", (article["id"],))]
        texts = self._hidden_texts() if numbers else HiddenWordings(self.k, True)
        return [{k: v for k, v in self._shown(self._raw_version(slug, n), texts)[0].items() if k != "body"}
                for n in numbers]

    def passages(self, slug: str, number: int | None = None) -> list[dict]:
        return self.shown(slug, number)[1]

    def save(self, slug: str, body: str, *, actor: str, title: str | None = None, origin: str = "written",
             tools: str | None = None, source_name: str = "", source_sha256: str = "",
             basis: int | None = None, flow: str | None = None) -> dict:
        """Save ``body`` as the next version (nothing new if it equals the latest). The title is the
        body's first ``# `` heading, else ``title``, else the article's. ``tools`` (the „Hilfsmittel“ the released
        page names) as given, ``""`` included; ``None`` keeps the latest version's. A version differs from the latest
        by its text, its title or its tools; a new one starts as draft (#207, Paket 6). A version saved by someone
        else in the meantime is never built upon unnoticed: ``basis`` (see the class) is checked, and so is the
        latest version this method read.

        ``flow`` (ADR-082): ``None`` keeps the kind of the latest version, and for a flowing text its form; a form
        of ``flowtext.FORMS`` makes a flowing version of that form (another form than the latest is a change,
        whatever the text). An article never holds both kinds (``_parser``). A flowing version is held to
        ``_protect_flow`` on top of every rule of a version."""
        return self._save(slug, body, actor=actor, title=title, origin=origin, tools=tools, source_name=source_name,
                          source_sha256=source_sha256, basis=basis, flow=flow)

    def flow_form(self, slug: str, number: int | None = None) -> str | None:
        """The form of a version (the latest without ``number``) if it is a flowing text (ADR-082), else None:
        an ordinary article, or one without a version."""
        version = self._raw_version(slug, number)
        return flowtext.form_of(version["parser"]) if version else None

    @staticmethod
    def _parser(flow, latest: dict | None) -> str:
        """The marker of the next version (``article_versions.parser``). ``flow`` None: the latest version's kind
        and form; a form: a flowing version of it; False: an ordinary version (an imported file, a claim taken
        over). **An article never holds both kinds**: the marker lifts the review of single passages, so an
        ordinary article does not become a flowing text by a later version, nor the other way round."""
        flowing = flowtext.form_of(latest["parser"]) if latest else None
        if flow is None:
            return latest["parser"] if flowing else PARSER
        if flow is False:
            if flowing:
                raise KnowledgeError("this article is a flowing text; a version of an ordinary article (an imported "
                                     "file, a claim taken over) cannot follow")
            return PARSER
        marker = flowtext.marker(flow)
        if latest and not flowing:
            raise KnowledgeError("this article has versions of an ordinary article; a flowing text is a new article")
        return marker

    def _quote_evidence(self, claim: int) -> dict | None:
        """The one active supporting piece of evidence of a claim if it is a quote, as recorded now (reads only),
        else None: no evidence, several, or a Verlauf finding."""
        with self.k._db() as connection, blocks.reading(connection) as db:     # one state; the public area opened once
            rows = [dict(db.execute("SELECT * FROM evidence WHERE id = ?", (e,)).fetchone())
                    for e in self.k._active(db, claim)]
            supporting = [row for row in rows if row["direction"] == "supports"]
            if len(supporting) != 1 or supporting[0]["kind"] != "quote":
                return None
            return {**supporting[0], "hidden": self.k._hidden_evidence(db, supporting[0])}

    def _locked_quote(self, claim: int, *, status: dict | None = None, recorded: bool = False) -> dict | None:
        """Why claim ``claim`` is no locked quote of a flowing text now (ADR-082, point 3), as ``{code, claim,
        problem}``, or None. A locked quote is a verbatim claim of the system that is usable now and rests on
        exactly one quote, and that quote stands at its recorded place in its stored text version, read again
        now (``KnowledgeStore._verify_quote``, the check of ``verify``; nothing is recorded):

        - ``claim_unusable``: the claim does not exist or is not usable now;
        - ``quote_not_verbatim``: its wording is not the system's (a paraphrase, a person's text), it rests on a
          Verlauf finding or on several pieces of evidence, or the quote no longer stands at its place;
        - ``quote_unverifiable``: the place cannot be read now (text version or original blocked, deleted,
          withdrawn, not readable). Never a pass and never an error.

        ``status``: the claim's status if the caller read it; ``recorded``: read what is recorded now without
        bringing evidence up to date (inside a write transaction). Names the claim, never a wording."""
        def found(code: str, why: str) -> dict:
            return {"code": code, "claim": claim, "problem": f"claim A{claim} {why}"}
        try:
            if status is None:
                try:
                    status = self.k._status_now(claim) if recorded else self.k.status(claim)
                except KnowledgeError:      # no such claim here (as ``_changed_since`` says it)
                    return found("claim_unusable", "is not usable now")
            if not status["usable"]:
                return found("claim_unusable", "is not usable now")
            if status["wording"] != "technisch_geprueft":
                return found("quote_not_verbatim", "is no verbatim claim: only a quote taken word for word from a "
                                                   "stored original is a locked quote")
            row = self._quote_evidence(claim)
            if row is None:
                return found("quote_not_verbatim", "does not rest on exactly one quote")
            if row["hidden"]:
                return found("quote_unverifiable", "cannot be verified now: its quote is hidden")
            result, _ = self.k._verify_quote(row)
        except (KnowledgeError, StoreError, OSError):
            return found("quote_unverifiable", "cannot be verified now")
        if result == "changed":
            return found("quote_not_verbatim", "is not verbatim: the quote no longer stands at its recorded place")
        if result != "ok":
            return found("quote_unverifiable", "cannot be verified now: its text version or its original cannot be "
                                               "read")
        return None

    def offerable(self, case: str) -> list[dict]:
        """The verbatim claims of ``case`` a writer of a flowing text can be offered (ADR-082, point 3), in the
        order of their ids: ``{claim, text, problem}``. ``problem``: why the claim is no locked quote now
        (``_locked_quote``), or None; ``text``: as ``KnowledgeStore.claims`` shows it (None while hidden). Reads
        only, and only the claims of the one case."""
        if not isinstance(case, str) or not case.strip():
            raise KnowledgeError("name the case whose verbatim claims are listed")
        from open_intelligence.cases.store import CaseStore
        CaseStore(self.k.ctx).get(case)        # a case that does not exist is said so, not shown as empty
        found = []
        for row in self.k.claims(case=case):
            if row.get("rendering") != "woertlich":
                continue
            problem = self._locked_quote(row["id"])
            found.append({"claim": row["id"], "text": row["text"], "problem": problem["problem"] if problem else None,
                          "external": None if problem else self._not_external(row["id"])})
        return found

    def _not_external(self, claim: int) -> str | None:
        """Why the rules of a source of claim ``claim`` do not let its wording go to a model outside this
        machine, or None: the stored and the current rules of every stored copy of every original the claim
        rests on, asked as the store asks them (``OriginalStore._permitted``). Information for the list of
        ``offerable`` only: it reads, decides nothing and looks at neither blocks nor the protection level; the
        guard of the order decides (``data.protection.decide_model_request``)."""
        authority = self.k.authority
        try:
            for sha in self.k.rests_on([claim])[claim]["originals"]:
                for holder in self.k.ctx.readable():
                    if not holder.exists():
                        continue
                    for retrieval in holder.list(authority=authority, sha256=sha):
                        holder._permitted(retrieval, authority, Operation.EXTERNAL_PROCESS)
                        if addresses.reserved(self.k.ctx, retrieval, authority=authority, claude=True):
                            return "its internet address carries a reservation against AI or text and data mining"
        except StoreError as error:
            return error.detail or error.code
        except (KnowledgeError, OSError, sqlite3.Error):
            return "its source cannot be checked now"
        return None

    def open_drafts(self, slug: str) -> list[int]:
        """The proposals on the latest version of an article that are no hints and that no person decided
        yet, by id. Reads only, and no wording."""
        article = self.article(slug)
        with self.k._db() as db:
            rows = db.execute(
                "SELECT p.id, p.text FROM text_proposals p JOIN article_versions v ON v.id = p.version LEFT JOIN "
                "proposal_decisions d ON d.proposal = p.id WHERE v.article = ? AND d.proposal IS NULL AND "
                "v.number = (SELECT MAX(number) FROM article_versions WHERE article = ?) ORDER BY p.id",
                (article["id"], article["id"])).fetchall()
        return [row["id"] for row in rows if flowtext.decode_hint(row["text"]) is None]

    def _not_passable(self, claim: int) -> dict | None:
        """Why the source of a locked quote may not be passed on now (ADR-082, point 3: the share rules of each
        source), as ``{code, claim, problem}``, or None: the rule of the export for excerpts of an original
        (``Exporter._passable``), asked of the original of the claim's one quote."""
        from open_intelligence.knowledge.export import Exporter   # export imports this module
        try:
            row = self._quote_evidence(claim)
            if row is None:
                return None       # no locked quote: ``_locked_quote`` says so
            obstacle = Exporter(self)._passable(self.k.text_version(row["text_version"])["original_sha256"])[0]
        except (KnowledgeError, StoreError, OSError):
            obstacle = "its source cannot be checked now"
        if obstacle is None:
            return None
        return {"code": "source_not_passable", "claim": claim,
                "problem": f"the source of claim A{claim} may not be passed on: {obstacle}"}

    def _protect_flow(self, body: str, passages: list[dict]) -> None:
        """Refuse a new flowing version (ADR-082) whose body breaks a rule of ``flow_problems`` or cites a claim
        that is no locked quote now (``_locked_quote``). Nothing is stored."""
        for problem in flow_problems(body):
            where = f"passage {problem['position']}: " if problem["position"] else ""
            raise KnowledgeError(f"{where}{problem['problem']}")
        if holds_placeholder(body):
            raise KnowledgeError(FLOW_PLACEHOLDER)      # what ``editable`` puts there for blocked wording is no text
        for claim in sorted({c for p in passages for c in p["claims"]}):
            problem = self._locked_quote(claim)
            if problem:
                raise KnowledgeError(f"{problem['problem']}; a flowing text cites only locked quotes")
        from open_intelligence.knowledge import flownotes      # it imports this module
        for problem in flownotes.origin_problems(self, body):
            raise KnowledgeError(problem["problem"])

    @_together
    def _save(self, slug: str, body: str, *, actor: str, title: str | None = None, origin: str = "written",
              tools: str | None = None, source_name: str = "", source_sha256: str = "",
              basis: int | None = None, flow=None, new: dict | None = None) -> dict:
        """``save``. ``flow``: see ``_parser`` (False: an ordinary version is asked for). ``new`` (``{title,
        kind}``): the article does not exist yet and is stored with this version in one transaction (``create``
        with ``flow``); the answer then names it as ``article``."""
        article = {"id": None, "title": new["title"]} if new else self.article(slug)
        if not isinstance(body, str) or not body.strip():
            raise KnowledgeError("an article version needs text")
        body = body.replace("\r\n", "\n")
        heading, passages = read(body)
        self._protect(body, passages)
        title = (heading or title or article["title"]).strip()
        if heading is None:
            self._protect_title(title, body)
        if title_marks(title):   # the title as it will be stored and shown, also when it is not the body's
            raise KnowledgeError(title_marks(title)[0])
        sha = hash_rules.article_version(body)
        latest = None if new else self._raw_version(slug)
        latest_number = latest["number"] if latest else 0
        if basis is not None and latest_number != basis:
            raise _conflict(basis, latest_number)
        parser = self._parser(flow, latest)
        if flowtext.form_of(parser):
            self._protect_flow(body, passages)
        tools = (latest["tools"] if latest else "") if tools is None else tools.strip()
        # the form of a flowing text is part of the version and outside the hash of its body (ADR-082)
        if latest and latest["sha256"] == sha and latest["title"] == title and latest["tools"] == tools \
                and (latest["parser"] == parser or not flowtext.form_of(parser)):
            return {**self.version(slug), "unchanged": True}
        # The one rule for the fields beside the text (Paket 9, owner decision 7): the tools entry, and the title
        # when it is not the body's own heading (that one is a passage). After ``title_marks``, so a source mark in
        # the title is named as before; against hidden wording and the shares the text cites or rests on.
        obstacles = self.field_obstacles({"the title": title if heading is None else None, "the tools entry": tools},
                                         passages, texts=self._hidden_texts(),
                                         own={"the tools entry"} | ({"the title"} if _title_marks_first(title) else set()))
        if obstacles:
            raise KnowledgeError(obstacles[0])
        with self.k._transaction() as db:
            if new:
                article["id"] = self._insert_article(db, slug, new["title"], new["kind"], actor)
            now = self._hold(db, article["id"], basis)
            if now != latest_number:  # saved meanwhile: this body was not written on it
                raise _conflict(latest_number, now)
            number = now + 1
            version = db.execute(
                "INSERT INTO article_versions (article, number, parent, title, body, sha256, origin, tools, source_name, "
                "source_sha256, parser, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (article["id"], number, latest["id"] if latest else None, title, body, sha, origin, tools,
                 source_name, source_sha256, parser, _now(), actor)).lastrowid
            for p in passages:
                db.execute("INSERT INTO passages (version, position, kind, text, label, section, table_head, claims, "
                           "neighbours, start, end, text_sha256, context_sha256, shares) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (version, p["position"], p["kind"], p["text"], p["label"] if p["label"] in ARTICLE_LABELS
                            else None, p["section"], p["table_head"], json.dumps(p["claims"]),
                            json.dumps(p["neighbours"]), p["start"], p["end"], p["text_sha256"], p["context_sha256"],
                            json.dumps(p["shares"])))
        unknown = sorted({p["label"] for p in passages if p["label"] and p["label"] not in ARTICLE_LABELS})
        return {**self.version(slug), "unchanged": False, "unknown_labels": unknown}

    def import_markdown(self, raw: bytes, *, name: str, slug: str, actor: str, tools: str = "",
                        kind: str = "artikel") -> dict:
        """A Markdown file (e.g. written with ChatGPT or Claude) as a new version, created as an article
        if needed. The file itself is not changed; its name and SHA-256 are recorded, and the tools
        from ``tools`` or its ``Hilfsmittel`` line; with neither, the latest version's stay (``tools_given``). Its
        passages start unreviewed unless an identical
        passage in the same context was reviewed in this article before.

        A working copy of this article (its facts block names this ``Kurzname`` and a ``Version`` the article
        has) is a change made on that version: it is refused like a change in the editor if a newer version was
        saved since (``basis``, ``VersionConflict``), never stored over it unnoticed (#207, Paket 6). A file
        without these lines, or naming another article or a version this article does not have, is checked
        against nothing."""
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise KnowledgeError(f"{name}: not UTF-8 text") from None
        meta, body = front_matter(text)
        heading, passages = read(body)
        self._protect(body, passages)
        try:
            self.article(slug)
        except KnowledgeError:
            title = heading or meta.get("title") or slug
            if heading is None:     # checked before anything is written: a refused file leaves no article behind
                self._protect_title(title, body)
            given = tools_given(tools if tools and tools.strip() else None, meta)
            obstacles = self.field_obstacles({"the title": title if heading is None else None,
                                              "the tools entry": (given or "").strip()}, passages,
                                             texts=self._hidden_texts(),
                                             own={"the tools entry"} | ({"the title"} if _title_marks_first(title)
                                                                        else set()))
            if obstacles:
                raise KnowledgeError(obstacles[0])
            self._create(slug, title=title, actor=actor, kind=kind, beside=heading is None)
            basis = None
        else:
            basis = self._basis_of_working_copy(slug, meta)
        try:
            # an imported file is a version of an ordinary article, never of a flowing text (``_parser``)
            return self._save(slug, body, actor=actor, title=meta.get("title"), origin="imported",
                              tools=tools_given(tools if tools and tools.strip() else None, meta), source_name=name,
                              source_sha256=digest(raw),
                              basis=basis, flow=False)
        except VersionConflict:
            if basis is None:
                raise
            latest = self._raw_version(slug)
            raise VersionConflict(f"the file is a working copy of version {basis}, the article is now at version "
                                  f"{latest['number'] if latest else '–'}; nothing was imported. Look at the newer "
                                  "version first; to import the file anyway, remove its line 'Version:'") from None

    def _basis_of_working_copy(self, slug: str, meta: dict) -> int | None:
        """The version a working copy of article ``slug`` was made from (``import_markdown``), or None."""
        named = meta.get("version", "")
        if meta.get("slug") != slug or not re.fullmatch(r"[0-9]{1,9}", named):
            return None
        latest = self._raw_version(slug)
        return int(named) if latest and 1 <= int(named) <= latest["number"] else None

    def export_markdown(self, slug: str, number: int | None = None, *, with_comments: bool = False) -> str:
        """The **internal** editable Markdown copy of a version: a facts block that says so, and the body
        with its marks and labels; hidden passages are left out (``[gesperrt]``). Comments only with
        ``with_comments``, as an HTML comment at the end. This is never a release (B4). An internal working
        output (ADR-079): decided for exactly the bytes returned (``markdown_response``)."""
        return self.markdown_response(slug, number, with_comments=with_comments).decode("utf-8")

    def markdown_response(self, slug: str, number: int | None = None, *, with_comments: bool = False) -> bytes:
        """The working copy as the bytes of a response to the operator's browser, decided for these bytes
        after they were made."""
        try:
            since = output.begin(self.k.ctx)       # before the first read of what goes out (E-3)
            subject = self.output_subject(slug, number)
            body = self._working_copy(subject, slug, number, with_comments).encode("utf-8")
            return output.respond(self.k.ctx, self.k.authority, subject, Output.INTERNAL, INTERNAL_EXPORT, body,
                                  since=since)[0]
        except StoreError as error:
            if error.code != "protection":
                raise
            raise KnowledgeError(f"no working copy: {error.detail or error}") from None

    def write_markdown(self, slug: str, out, number: int | None = None, *, with_comments: bool = False):
        """The working copy as the new file ``out``: decided, then put out by the writer (nothing is
        overwritten)."""
        out = Path(out)
        try:
            with output.staging(self.k.ctx) as stage:   # before the first read of what goes out (E-3)
                subject = self.output_subject(slug, number)
                text = self._working_copy(subject, slug, number, with_comments)
                (stage.path / out.name).write_text(text, encoding="utf-8")
                stage.release(self.k.authority, subject, Output.INTERNAL, INTERNAL_EXPORT, out, single=out.name)
        except StoreError as error:
            if error.code != "protection":
                raise
            raise KnowledgeError(f"no working copy: {error.detail or error}") from None
        return out

    def _working_copy(self, subject, slug: str, number: int | None, with_comments: bool) -> str:
        raw = self._raw_version(slug, number)
        if raw is None:
            raise KnowledgeError(f"article {slug} has no version")
        version, _ = subject.shown()   # what is shown is what the decision checks
        if version["body"] is None:
            raise KnowledgeError(f"version {version['number']} {version['protected']}; it cannot be exported")
        reviewers = sorted({r["actor"] for r in self._valid_reviews(raw).values() if r and r["result"] == "ok"})
        facts = ["---", f"Titel: {version['title']}", f"Kurzname: {slug}", f"Version: {version['number']}",
                 f"Status: {version['status']}", f"Zweck: {INTERNAL_EXPORT}", f"Stand: {version['created_at'][:10]}",
                 f"Autorin: {version['created_by']}", f"Hilfsmittel: {version['tools'] or NO_TOOLS_GIVEN}",
                 f"Geprüft durch: {', '.join(reviewers) or 'noch nicht geprüft'}"]
        if version["hidden_passages"]:
            facts.append(f"Gesperrt: Passagen {', '.join(map(str, version['hidden_passages']))} ausgelassen")
        text = "\n".join(facts + ["---", ""]) + version["body"].rstrip("\n") + "\n"
        if with_comments:
            comments = [c for c in self.comments(slug, version["number"]) if c["text"] is not None]
            if comments:
                text += "\n<!-- Kommentare (intern):\n" + "\n".join(
                    f"- Passage {c['position'] or '–'}, {c['actor']}: {c['text'].replace('--', '- -')}"
                    + (" (erledigt)" if c["resolved"] else "") for c in comments) + "\n-->\n"
        return text

    def restore(self, slug: str, number: int, *, actor: str, basis: int | None = None) -> dict:
        """A new version with the text of an earlier one; refused if any part of it is hidden now."""
        old = self._raw_version(slug, number)
        shown, _ = self._shown(old)
        if not_asked(shown["protected"]):
            raise KnowledgeError(f"the text {shown['protected']}")
        if shown["protected"]:
            raise KnowledgeError(f"version {number} cannot be restored: {shown['protected']}")
        # a flowing version comes back with its form, which is part of it (ADR-082)
        return self.save(slug, old["body"], actor=actor, title=old["title"], origin="restored",
                         tools=old["tools"], source_name=f"version {number}", basis=basis,
                         flow=flowtext.form_of(old["parser"]))

    @_together
    def diff(self, slug: str, a: int, b: int) -> list[dict]:
        """Passages of version ``a`` against ``b``: equal ones skipped, changed ones with a word diff;
        hidden passages only as ``[gesperrt]``. The line of a source in a flowing text is compared without the marks of the
        quotes that hang on it: ``source`` is its number, ``quotes`` how many came to it and how many are gone."""
        versions = [self._raw_version(slug, number) for number in (a, b)]
        texts = self._hidden_texts()
        old, new = (self._shown(version, texts)[1] for version in versions)
        result = []
        for version, passages in zip(versions, (old, new)):
            lines = {line.start: line for line in flowown.source_lines(version["body"])} \
                if flowtext.form_of(version["parser"]) else {}
            for p in passages:
                line = lines.get(p["start"])
                p["source"] = line = line if line is not None and line.end == p["end"] else None
                p["key"] = p["text_sha256"] if line is None else \
                    hash_rules.passage_text(p["kind"], p["label"], f"[{line.label}]({line.address})")

        def text(p):
            if p["text"] is None:
                return HIDDEN
            return p["text"] if p["source"] is None else flowown.without_marks(p["text"])

        def words(left, right):
            """The words of two passages. The web address behind a numbered note is left out where note and address stand
            in both: what is left out is the same."""
            one, other = (f"{text(p)} {{.{p['label']}}}" for p in (left, right))
            if all(flowtext.form_of(version["parser"]) for version in versions):
                both = set(flowown.NOTE.findall(one)) & set(flowown.NOTE.findall(other))
                one, other = (flowown.NOTE.sub(lambda m: f"[{m[1]}]" if m.groups() in both else m[0], whole)
                              for whole in (one, other))
            return word_diff(one, other)

        def quotes(left, right):
            """What is said of the quotes on the line of a source, from ``left`` to ``right`` (None: it is not there)."""
            shown = [p for p in (left, right) if p is not None]
            if not any(p["source"] for p in shown) or any(p["text"] is None for p in shown):
                return {}
            before, after = (set(p["claims"]) if p and p["source"] else set() for p in (left, right))
            return {"source": next(p["source"].number for p in reversed(shown) if p["source"]),
                    "quotes": {"new": len(after - before), "gone": len(before - after)}}
        matcher = SequenceMatcher(None, [p["key"] for p in old], [p["key"] for p in new], autojunk=False)
        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                result += [{"op": "changed", "old": left["position"], "new": right["position"],
                            "words": [{"op": "replace", "old": text(left), "new": text(right)}]
                            if left["text"] is None or right["text"] is None else [], **quotes(left, right)}
                           for left, right in zip(old[i1:i2], new[j1:j2]) if left["claims"] != right["claims"]]
                continue
            pairs = list(zip(old[i1:i2], new[j1:j2])) if op == "replace" else []
            for left, right in pairs:
                hidden = left["text"] is None or right["text"] is None
                result.append({"op": "changed", "old": left["position"], "new": right["position"],
                               "words": [{"op": "replace", "old": text(left), "new": text(right)}] if hidden
                               else words(left, right), **quotes(left, right)})
            for left in old[i1 + len(pairs):i2]:
                result.append({"op": "removed", "old": left["position"], "text": text(left), **quotes(left, None)})
            for right in new[j1 + len(pairs):j2]:
                result.append({"op": "added", "new": right["position"], "text": text(right), **quotes(None, right)})
        return result

    # -- passages and their review --------------------------------------------------------------

    def _states(self, passage: dict, passages: list[dict], *, own: bool = False, standing=None,
                recorded: bool = False) -> str:
        """What a review of a passage is bound to besides its text and context: the evidence states of the
        claims it and its neighbours cite (``own``: only its own), and, for every **share** they cite, the
        share and the evidence state that was shared (``G:<uid of the share>`` → uid of that state, or null
        while the share may not be used). So a review of a passage on a shared claim holds for exactly that
        share in exactly that evidence state: it lapses when the share is revoked, changed or unavailable, and
        a later share of the same claim (another uid) is another share. ``standing``: the answer of
        ``_standing`` for these shares, if the caller already asked for the whole version. A passage that
        cites no share is bound exactly as before. ``recorded``: read what is recorded now without bringing
        evidence up to date first (nothing is written: for the last check inside a write transaction)."""
        by_position = {p["position"]: p for p in passages}
        claims, shares = set(passage["claims"]), set(passage.get("shares", []))
        for position in ([] if own else passage["neighbours"]):
            claims |= set(by_position[position]["claims"])
            shares |= set(by_position[position].get("shares", []))
        states = {}
        for claim in sorted(claims):
            try:
                status = self.k._status_now(claim) if recorded else self.k.status(claim)
                states[str(claim)] = status["state"]
                # A claim that has or had bases: the review is bound to every one of them, as it stands
                # (``B:<claim>``: basis, share, evidence state, whether it holds, was ended, was released).
                # A basis that ends or is ended, a decision after its end, a basis added, another in its
                # place: each makes the passage reviewable again. Nothing is carried over.
                if status["bases"]:
                    states[f"B:{claim}"] = [[b["uid"], b["share"], b["state_uid"], b["holds"], b["ended"],
                                             b["released"]] for b in status["bases"]]
            except KnowledgeError:
                states[str(claim)] = None
        if shares:
            standing = standing if standing is not None else self._standing(shares)
            for uid in sorted(shares):
                states[f"G:{uid}"] = standing.get(uid, {}).get("state_uid")
        return canonical(states)

    def _ended_shares(self, passages: list[dict]) -> list[str]:
        """The shares a version rests on that may not be used here now: those its passages cite, and those
        that are the basis of a claim its passages cite (one reading each, nothing written: for the last check
        inside a write transaction)."""
        standing = self._version_standing(passages)
        ended = {uid for uid, state in standing.items() if state["status"] != shared.ACTIVE}
        for claim in sorted({c for p in passages for c in p["claims"]}):
            try:
                ended |= {b["share"] for b in self.k._basis_now(claim)["bases"] if not b["ended"] and not b["holds"]}
            except KnowledgeError:
                continue
        return sorted(ended)

    @_together
    def _changed_since(self, version: dict, reviews: dict[int, dict | None]) -> str | None:
        """The last check before an approval is stored, inside its write transaction (nothing is written):
        what the passage reviews of ``version`` rest on, read once more, against ``reviews`` (the valid
        reviews the problems were computed from a moment ago). Returns why the approval must not be stored,
        or None. It sees what changed in between: a share that ended, a claim that is not usable any more, an
        evidence state, and a basis of a cited claim that was ended, added, replaced or decided on."""
        passages = self._raw_passages(version)
        ended = self._ended_shares(passages)
        if ended:
            return f"share {ended[0]} may not be used here now"
        for claim in sorted({c for p in passages for c in p["claims"]}):
            try:
                status = self.k._status_now(claim)
            except KnowledgeError:
                return f"claim A{claim} is not usable now"
            if not status["usable"]:
                # No text is gained inside the write transaction (K3a, #198 4.8): if today's text version of an
                # older HTML quote is not stored, the refusal names the way to make it.
                missing = _text_missing(status)
                return f"claim A{claim} is not usable now" + (
                    " (the share it rests on may not be used here now, or a basis was ended)"
                    if status["basis"] not in BASIS_HOLDS else "") + (f": {missing}" if missing else "")
        # A block set in between on a wording a cited claim's text repeats (#207, Paket 2a): read only, from what
        # is stored now, like the protection decision inside a write transaction.
        cited = sorted({c for p in passages for c in p["claims"]})
        if cited:
            texts = self._hidden_texts(record=False)
            with self.k._db() as db:
                rows = {r["id"]: r["text"] for r in db.execute(
                    f"SELECT id, text FROM claims WHERE id IN ({', '.join('?' * len(cited))})", cited)}
            for claim in cited:
                repeated = self.claim_repeats_hidden(claim, rows.get(claim) or "", texts)
                if repeated:
                    return f"the cited claim A{claim} hands on hidden wording: {repeated}"
        if flowtext.form_of(version["parser"]):
            # A flowing text (ADR-082) rests on no passage review: its release rests on its locked quotes, each
            # read again at its place, and on the share rules of their sources, as they stand now.
            for claim in cited:
                problem = self._locked_quote(claim, recorded=True) or self._not_passable(claim)
                if problem:
                    return problem["problem"]
            from open_intelligence.knowledge import flownotes      # it imports this module
            for check in (flownotes.origin_problems, flownotes.source_problems):
                for problem in check(self, version["body"]):
                    return problem["problem"]
            return None
        now = self._valid_reviews(version, recorded=True)
        for position, review in now.items():  # every passage needs a review that holds now, the one seen before
            if review is None or review["id"] != (reviews.get(position) or {}).get("id"):
                return (f"what the review of passage {position} rests on changed meanwhile (evidence, a share or "
                        "the basis of a cited claim); look at it again")
        return None

    @_together
    def protection(self, slug: str, number: int | None = None) -> str | None:
        """The protection level that holds for a version and everything derived from it: the strictest of
        this workspace's level and the levels that go with the shares it cites (ADR-076: the sharing
        workspace's level now, its level when it shared, this workspace's). None if a level is not known, or a
        cited share may not be used now (then nothing of the version may leave at all). Asked at every way
        out; an article does not get less strict by being written in other words."""
        level = self.k.ctx.protection
        version = self._raw_version(slug, number)
        if version is None or level not in PROTECTION_LEVELS:
            return None
        levels = [level]
        passages = self._raw_passages(version)
        for state in self._version_standing(passages).values():
            if state["status"] != shared.ACTIVE or state["protection"] not in PROTECTION_LEVELS:
                return None
            levels.append(state["protection"])
        for claim in sorted({c for p in passages for c in p["claims"]}):  # and through the claims it cites
            try:
                basis = self.k._basis_now(claim)
            except KnowledgeError:
                return None
            if basis["state"] == "affected" or (basis["state"] != "none" and basis["protection"] is None):
                return None
            if basis["state"] != "none":  # also of a basis that ended: its level stays with what was written
                levels.append(basis["protection"])
        return max(levels, key=PROTECTION_LEVELS.index)

    def output_subject(self, slug: str, number: int | None = None, *, purpose: str | None = None):
        """The subject for one version that is to leave this scope (ADR-079). With ``purpose``: a released
        export for that purpose. Without: an internal working output (preview, working copy)."""
        from open_intelligence.knowledge import subjects
        return subjects.article_version(self, slug, number, purpose)

    def package_subject(self, slug: str, number: int | None, *, purpose: str, originals):
        """The subject for a version of a flowing text that leaves as the package for the public site
        (``subjects.article_package``)."""
        from open_intelligence.knowledge import subjects
        return subjects.article_package(self, slug, number, purpose, originals)

    # -- the draft of a flowing text for a model (ADR-082) ---------------------------------------

    def model_subject(self, slug: str, *, offered=()):
        """The subject for the latest version of a flowing text as the content of requests to a model (writing,
        checking): the draft with the wording of its locked quotes and of the claims ``offered`` to the writer.
        It goes to a model only, into no output (``subjects.article_model``)."""
        from open_intelligence.knowledge import subjects
        return subjects.article_model(self, slug, offered)

    def copy(self, slug: str, new_slug: str, *, title: str, body: str, actor: str) -> int:
        """A flowing article of its own, made of the latest version of ``slug`` with ``body`` in its words. It keeps the past of that
        article (``_past``): what was written by the person stays hers, and what was ever used in it counts for the copy too."""
        made_of = self._raw_version(slug)
        form = flowtext.form_of(made_of["parser"]) if made_of else None
        if form is None:
            raise KnowledgeError("only a flowing text is copied")
        self._new_article(new_slug, title=title, kind="kapitel", beside=True)
        return self._save(new_slug, body, actor=actor, origin="imported", tools=made_of["tools"], source_name=COPY_OF + made_of["uid"],
                          flow=form, new={"title": title.strip(), "kind": "kapitel"})["article"]

    def _past(self, db, slug: str) -> list[tuple[int, int]]:
        """[(article, up to which version)]: the article itself with all its versions and, if it was made as a copy, what it was made
        of, and so on. One that is not there any more is refused: what it used cannot be said."""
        found, (article, number) = [], (self.article(slug)["id"], 2 ** 31)
        while (article, number) not in found:
            found.append((article, number))
            first = db.execute("SELECT source_name FROM article_versions WHERE article = ? AND number = 1 AND origin = 'imported'", (article,)).fetchone()
            if first is None or not _COPY.fullmatch(first["source_name"]):        # the name of an imported file is none
                return found
            row = db.execute("SELECT article, number FROM article_versions WHERE uid = ?", (first["source_name"][len(COPY_OF):],)).fetchone()
            if row is None:
                raise KnowledgeError("the article this text was made of is not there any more; what it used cannot be said")
            article, number = row["article"], row["number"]
        return found

    def begun(self, slug: str) -> str:
        """When the first version was saved, of the article or of the one it was made of: a later one may have kept the words."""
        with self.k._db() as db:
            names = [db.execute("SELECT slug FROM articles WHERE id = ?", (article,)).fetchone()["slug"] for article, _ in self._past(db, slug)]
        return min(self._raw_version(name, 1)["created_at"] for name in names)

    def cited_ever(self, slug: str) -> set[int]:
        """Every claim any version of the article cites or cited, and of the one it was made of (``copy``). Reads only."""
        with self.k._db() as db:
            rows = [row for past in self._past(db, slug) for row in db.execute(
                "SELECT p.claims FROM article_versions v JOIN passages p ON p.version = v.id "
                "WHERE v.article = ? AND v.number <= ? AND p.claims != '[]'", past).fetchall()]
        return {int(claim) for row in rows for claim in json.loads(row["claims"])}

    def own_text(self, slug: str, number: int | None = None) -> frozenset[str]:
        """The words of the sentences of a flowing text a person wrote herself (``flowown.authored``), read from its
        versions up to ``number``. Hers is what a version saved in the Redaktion brought; not hers is the first version
        if it names tools, and one made of a proposal or of a session's text (another origin). Internal: the stored
        words, also hidden ones; only what stands in a body that may be shown is ever taken from it."""
        return flowown.authored(self.written(slug, number))

    def written(self, slug: str, number: int | None = None) -> list[tuple[str, bool]]:
        """(body, whether a person wrote it) of every version up to ``number``, from the first on; internal like
        ``own_text``. Of a copy (``copy``) first those of the article it was made of."""
        with self.k._db() as db:
            (own, last), *before = self._past(db, slug)
            rows = [row for past in (*reversed(before), (own, last if number is None else number)) for row in db.execute(
                "SELECT number, body, origin, tools FROM article_versions WHERE article = ? AND number <= ? ORDER BY number", past).fetchall()]
        return [(row["body"] or "", row["origin"] == "written" and not (row["number"] == 1 and row["tools"])) for row in rows]

    def proposal_runs(self, slug: str) -> list[dict]:
        """``{id, inputs, established}`` of every model run a proposal or hint of any version of the article is
        linked to. ``established``: the run was stored with its proof by ``store_model_result`` (its
        configuration holds ``run_proof`` and the marker ``flow`` of format ``FLOW_RUN_FORMAT``), and its inputs
        are a list of SHA-256: only then are its inputs the originals its requests were decided for. Reads only."""
        with self.k._db() as db:
            rows = [row for past in self._past(db, slug) for row in db.execute(
                "SELECT DISTINCT r.id, r.inputs, r.configuration FROM article_versions v JOIN text_proposals p "
                "ON p.version = v.id JOIN model_runs r ON r.id = p.model_run WHERE v.article = ? AND v.number <= ? ORDER BY r.id", past).fetchall()]
        found = []
        for row in rows:
            try:
                inputs, configuration = json.loads(row["inputs"]), json.loads(row["configuration"])
            except ValueError:
                inputs, configuration = None, None
            configuration = configuration if isinstance(configuration, dict) else {}
            flow = configuration.get("flow")
            established = (isinstance(configuration.get("run_proof"), dict) and isinstance(flow, dict)
                           and type(flow.get("format")) is int and flow["format"] == FLOW_RUN_FORMAT
                           and isinstance(inputs, list)
                           and all(isinstance(sha, str) and _SHA256.fullmatch(sha) is not None for sha in inputs))
            found.append({"id": row["id"], "inputs": inputs if established else [], "established": established})
        return found

    def store_model_result(self, slug: str, *, role: str, version: int, proof: dict | None, reply_text: str,
                           run: dict, items: list[dict], actor: str, since: tuple) -> dict:
        """The one write of a model run on the draft of a flowing text (ADR-082): the run and, with it or not at
        all, its ``items`` (``{position, text}``: a new wording of a passage, or an encoded hint) as proposals of
        origin ``model`` on version ``version``. Returns ``{run, outcome, proposals, reason}``.

        The row of the run is built here: its inputs are the originals the requests were decided for
        (``proof["originals"]``), its proof is ``proof["run"]``, its result ``reply_text``, and its configuration
        gets the marker ``flow`` (format, role, article, version, SHA-256 of the version, number of proposals,
        the proof). ``KnowledgeStore.propose`` checks the proof and the answer, takes ``external`` from the proof
        and marks the proof as used; the conditions K1 to K5 hold inside its transaction (``insert`` below). One
        item that may not be stored fails the run: the run is recorded as failed and no proposal is stored.
        An error at or after the commit is passed on as what it is: ``reason`` is ``FLOW_STORE_UNCERTAIN`` and no
        proposal is named, because whether they are stored is not known. A database in which not even the failed
        run can be recorded (busy, or failing) raises ``KnowledgeError``, never the raw error: with
        ``FLOW_STORE_UNCERTAIN`` as its message if everything was written before, else naming that nothing was
        stored.

        ``run`` with ``outcome`` ``failed`` (the model failed after a request was written, or its answer was not
        the asked form): the failed run is recorded with its ``detail``, a code sentence; it takes no items."""
        article = self.article(slug)
        if role not in FLOW_ROLES:
            raise KnowledgeError(f"the role of a model on a flowing text is one of {', '.join(FLOW_ROLES)}")
        raw = self._raw_version(slug, version) if isinstance(version, int) and version > 0 else None
        if raw is None or not flowtext.form_of(raw["parser"]):
            raise KnowledgeError(FLOW_ONLY)
        failed = run.get("outcome", "ok") != "ok"
        items = list(items or [])
        if failed and items:
            raise KnowledgeError("a failed model run brings no proposals")
        if not failed and (not isinstance(proof, dict) or not isinstance(proof.get("run"), str)
                           or not isinstance(proof.get("originals"), list)):
            raise KnowledgeError("the result of a model on a flowing text is stored with the proof of its run")
        named = isinstance(proof, dict) and isinstance(proof.get("run"), str) \
            and isinstance(proof.get("originals"), list)
        flow = {**((run.get("configuration") or {}).get("flow") or {}), "format": FLOW_RUN_FORMAT, "role": role,
                "article": article["uid"], "version": raw["number"], "version_sha256": raw["sha256"],
                "proposals": len(items), "proof": proof["run"] if named else None}
        row = {**run, "configuration": {**(run.get("configuration") or {}), "flow": flow},
               "inputs": sorted(proof["originals"]) if named else []}
        if named:
            row["proof"], row["result"] = proof["run"], reply_text
            row["external"] = proof.get("external") is True      # a stored run takes it from the proof itself
        reason = None
        if not failed:
            # Before the transaction, as ``propose`` does it for one proposal: the passage is shown, and the text
            # cites and repeats nothing hidden. What fails here fails the run (whole or nothing).
            shown = {p["position"]: p for p in self._shown(raw)[1]}
            try:
                for item in items:
                    position, text = item.get("position"), item.get("text")
                    if type(position) is not int or position not in shown or shown[position]["hidden"]:
                        raise KnowledgeError(f"passage {position} is hidden or no passage of version {version}")
                    if not isinstance(text, str) or not text.strip():
                        raise KnowledgeError("a proposal needs text")
                    self._protect(text, read(text)[1])
            except (KnowledgeError, StoreError):
                reason = "an item may not be stored (a passage that is not shown, or hidden wording)"
                row = {**row, "outcome": "failed", "detail": f"flowing draft ({role}): not stored: {reason}"}
                failed = True
        made: list[int] = []
        written: list[int] = []     # the run whose row and proposals were all written, only the mark and commit left

        def insert(db, run_id: int, read_proof) -> None:
            try:
                # K1: still a flowing text, still at this version, and that version neither released nor withdrawn
                now = db.execute("SELECT id, parser, sha256 FROM article_versions WHERE article = ? AND number = ?",
                                 (article["id"], version)).fetchone()
                if now is None or not flowtext.form_of(now["parser"]):
                    raise KnowledgeError(FLOW_ONLY)
                self._hold(db, article["id"], version)
                event = db.execute("SELECT status FROM article_events WHERE version = ? ORDER BY id DESC LIMIT 1",
                                   (now["id"],)).fetchone()
                if event is not None and event["status"] not in FLOW_DRAFT_STATUSES:
                    raise KnowledgeError(f"version {version} was released or withdrawn meanwhile; nothing of the "
                                         "model run is stored on it")
                # K2: every item is given on a passage of that version
                for item in items:
                    if not db.execute("SELECT 1 FROM passages WHERE version = ? AND position = ?",
                                      (now["id"], item["position"])).fetchone():
                        raise KnowledgeError(f"article {slug} has no passage {item['position']}")
                # K3: the rule of ``propose`` for a run outside this machine, by what the stored row says
                stored = db.execute("SELECT external, inputs FROM model_runs WHERE id = ?", (run_id,)).fetchone()
                if stored["external"] and not protection.allows(self.protection(slug, version),
                                                                protection.Endpoint.EXTERNAL):
                    raise KnowledgeError("external model processing is excluded for this version: its protection "
                                         "level, or that of a shared claim it cites, does not allow it")
                # K4: every request of the run was decided for this very version as a draft for a model
                wanted = {"kind": "article_version", "reference": f"{article['uid']}/{version}/model",
                          "version_sha256": now["sha256"]}
                if not isinstance(read_proof, dict) or not read_proof.get("requests") or any(
                        request.get("subject") != wanted for request in read_proof["requests"]):
                    raise KnowledgeError("the proof of this run was not decided for this version of the flowing "
                                         "text as a draft for a model")
                # K5: the inputs that are stored are the originals the requests were decided for, all of them
                if json.loads(stored["inputs"]) != sorted(read_proof["originals"]):
                    raise KnowledgeError("the inputs of the run are not the originals its requests were decided for")
            except KnowledgeError:
                raise
            except (TypeError, AttributeError, KeyError, ValueError) as error:
                raise KnowledgeError(f"the proof of this run cannot be read as one ({type(error).__name__})") from None
            for item in items:
                made.append(db.execute(
                    "INSERT INTO text_proposals (version, position, text, origin, model_run, at, actor) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)", (now["id"], item["position"], item["text"].strip(), "model",
                                                     run_id, _now(), actor)).lastrowid)
            written.append(run_id)
        try:
            done = self.k.propose(row, [], actor=actor, since=since, also=None if failed else insert)
        except sqlite3.DatabaseError as error:
            # the record of the failed run could not be written either: no raw error of the database leaves here
            if written:         # everything was written and the mark or the commit failed: not known to be undone
                raise KnowledgeError(FLOW_STORE_UNCERTAIN) from None
            raise KnowledgeError("the run of the model could not be recorded now and nothing of it was stored: the "
                                 f"database is busy or failed ({type(error).__name__})") from None
        if done["outcome"] != "ok":
            made.clear()
            if reason is None and not failed:
                reason = "the run was not taken over (see the detail of the run)"
                try:
                    takeover = json.loads(self.k.model_run(done["run"])["configuration"]).get(knowledge_store.TAKEOVER)
                    code = ((takeover or {}).get("reason") or {}).get("code")
                except (KnowledgeError, ValueError, AttributeError, sqlite3.DatabaseError):
                    code = "outcome_uncertain"      # what cannot be read is not said to be undone
                if code == "outcome_uncertain":
                    reason = FLOW_STORE_UNCERTAIN
        return {"run": done["run"], "outcome": done["outcome"], "proposals": list(made), "reason": reason}

    def share_uses(self) -> dict[str, list[dict]]:
        """Per share uid, where the latest version of each article cites it: ``{"slug", "title", "version",
        "position", "status"}``. For showing what depends on a share; whether the share may be used is asked
        from ``_standing``, never read from here."""
        found: dict[str, list[dict]] = {}
        texts = self._hidden_texts(record=False)
        for article in self.articles():
            version = self._raw_version(article["slug"])
            if version is None:
                continue
            for p in self._raw_passages(version):
                for uid in p["shares"]:
                    found.setdefault(uid, []).append({"slug": article["slug"],
                                                      "title": self.shown_title(version["title"], texts),
                                                      "version": version["number"], "position": p["position"],
                                                      "status": version["status"], "via": None})
        return found

    def dependents(self) -> dict[str, dict]:
        """Per share uid everything of this workspace that rests on it (ADR-077): ``claims`` (the claims
        that name it as a basis) and ``passages`` (those that cite it, ``via`` None, and those that cite one
        of these claims, ``via`` the claim), in the latest version of each article. For showing what a share
        that ends affects; whether a share may be used is never read from here."""
        found = {uid: {"claims": [], "passages": uses} for uid, uses in self.share_uses().items()}
        based = self.k.basis_uses()
        through = {}
        for uid, claims in based.items():
            found.setdefault(uid, {"claims": [], "passages": []})["claims"] = claims
            for claim in claims:
                through.setdefault(claim, []).append(uid)
        if through:
            texts = self._hidden_texts(record=False)
            for article in self.articles():
                version = self._raw_version(article["slug"])
                for p in self._raw_passages(version) if version is not None else []:
                    for claim in p["claims"]:
                        for uid in through.get(claim, []):
                            found[uid]["passages"].append({
                                "slug": article["slug"], "title": self.shown_title(version["title"], texts),
                                "version": version["number"], "position": p["position"], "status": version["status"],
                                "via": claim})
        return found

    def _version_standing(self, passages: list[dict]) -> dict[str, dict]:
        """One reading of the shares a whole version cites."""
        return self._standing({uid for p in passages for uid in p.get("shares", [])})

    def _valid_reviews(self, version: dict, *, recorded: bool = False) -> dict[int, dict | None]:
        """The valid review of each passage of a version (by position), or None. A person's review holds for
        the same text, context (section and neighbours) and evidence states; a claim taken over unchanged
        (C1.0d) holds for the same text, section and evidence state: it stands on its own evidence, so a
        neighbouring passage does not change what it says, but its section does."""
        passages = self._raw_passages(version)
        found = {}
        standing = self._version_standing(passages)
        with self.k._db() as db:
            for p in passages:
                states = self._states(p, passages, standing=standing, recorded=recorded)
                row = db.execute("SELECT * FROM passage_reviews WHERE article = ? AND text_sha256 = ? AND "
                                 "context_sha256 = ? AND states = ? ORDER BY id DESC LIMIT 1",
                                 (version["article"], p["text_sha256"], p["context_sha256"], states)).fetchone()
                if row is None:
                    row = db.execute("SELECT * FROM passage_reviews WHERE article = ? AND text_sha256 = ? AND "
                                     "context_sha256 = ? AND states = ? AND finding = 'uebernommen' "
                                     "ORDER BY id DESC LIMIT 1",
                                     (version["article"], p["text_sha256"], _section_context(p),
                                      self._states(p, passages, own=True, standing=standing,
                                                   recorded=recorded))).fetchone()
                found[p["position"]] = dict(row) if row else None
        return found

    def reviews(self, slug: str, number: int | None = None, *, texts=None) -> dict[int, dict | None]:
        """The valid review of each passage of a version, as it may be shown (no note for a hidden passage).
        ``texts``: see ``_hidden``; handed on by ``page`` alone."""
        version = self._raw_version(slug, number)
        if version is None:
            return {}
        _, passages = self._shown(version, texts)
        hidden = {p["position"] for p in passages if p["hidden"]}
        return {position: (None if review is None else {**review, "note": None} if position in hidden else review)
                for position, review in self._valid_reviews(version).items()}

    def review(self, slug: str, position: int, *, asserts_fact: bool, basis: str, result: str, actor: str,
               note: str = "", number: int | None = None, seen: int | None = None) -> dict:
        """A person's review of one passage. ``asserts_fact``: whether it states something checkable,
        whatever its label; ``basis``: ``belegt`` (cites usable claims), ``allgemein_bekannt`` or
        ``keine_tatsache``; ``result``: ``ok`` or ``change`` (with a note). ``seen``: the version the person
        saw (the class's ``basis``; here the word names the review's ground)."""
        prepared = self._prepare_review(slug, position, asserts_fact=asserts_fact, basis=basis, result=result,
                                        actor=actor, note=note, number=number)
        review = self._insert_reviews([prepared], seen)[0]
        return {"review": review, "result": prepared["result"], "finding": prepared["finding"]}

    def _prepare_review(self, slug: str, position: int, *, asserts_fact: bool, basis: str, result: str, actor: str,
                        note: str = "", number: int | None = None) -> dict:
        """Check a review by the rules below and return what ``_insert_reviews`` stores; nothing is stored."""
        if basis not in BASES:
            raise KnowledgeError(f"basis must be one of {', '.join(BASES)}")
        if result not in ("ok", "change"):
            raise KnowledgeError("result must be ok or change")
        version = self._raw_version(slug, number)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if flowtext.form_of(version["parser"]):
            raise KnowledgeError(f"no review of a passage: {ORDINARY_ONLY}")
        _, passages = self._shown(version)
        passage = next((p for p in passages if p["position"] == position), None)
        if passage is None:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        if passage["hidden"]:
            if not_asked(passage["hidden"]):
                raise KnowledgeError(f"the text {passage['hidden']}")
            raise KnowledgeError(f"passage {position} is hidden ({passage['hidden']}); write a new version without it")
        finding = ""
        if asserts_fact and passage["label"] in NON_FACTUAL:
            # The label does not lift the duty to give evidence: a finding, never a pass.
            finding, result = "relabelled_fact", "change"
        # Asking for a change judges nothing as sound, so it needs no fitting basis: the basis is only
        # recorded. Every rule below guards a passing review.
        if result == "change":
            if not note.strip() and not finding:
                raise KnowledgeError("say what must change (note)")
        elif asserts_fact and basis == "keine_tatsache":
            raise KnowledgeError("a passage that asserts a fact needs the basis belegt or allgemein_bekannt")
        elif not asserts_fact and basis != "keine_tatsache":
            raise KnowledgeError("a passage that asserts no fact has the basis keine_tatsache")
        elif not asserts_fact and passage["label"] in FACTUAL:
            raise KnowledgeError(f"the passage is labelled {passage['label']} but said to assert no fact; "
                                 "change the label or the decision")
        if result == "ok" and basis == "belegt":
            if not passage["claims"] and not passage["shares"]:
                raise KnowledgeError("belegt needs at least one cited claim ([[A…]]) or shared claim "
                                     "([[G:…]]) in the passage")
            unusable = [c for c in passage["claims"] if not self.k.status(c)["usable"]]
            if unusable:
                raise KnowledgeError(f"cited claims not usable: {', '.join(f'A{c}' for c in unusable)}")
        if result == "ok" and passage["shares"]:  # whatever the basis: nothing sound rests on an ended share
            standing = self._standing(passage["shares"])
            ended = [uid for uid in passage["shares"] if standing[uid]["status"] != shared.ACTIVE]
            if ended:
                raise KnowledgeError(f"cited shares may not be used here now: {', '.join(ended)}")
        if result == "ok" and not passage["label"] and passage["kind"] not in STRUCTURE:
            raise KnowledgeError("label the passage first ({: .tatsache} … at its end)")
        return {"version": version, "passage": passage, "passages": passages, "asserts_fact": asserts_fact,
                "basis": basis, "result": result, "finding": finding, "note": note, "actor": actor}

    def _insert_reviews(self, reviews: list[dict], seen: int | None, *, own_states: bool = False) -> list[int]:
        """Passage reviews, each bound to the passage's text, its context and the evidence states of its
        claims: if any of them changes, the review lapses (ADR-068). All are stored in one transaction, and
        only if the article is still at version ``seen`` (``None``: not checked)."""
        rows = [(r, self._states(r["passage"], r["passages"], own=own_states)) for r in reviews]
        with self.k._transaction() as db:
            if rows:
                self._hold(db, rows[0][0]["version"]["article"], seen)
            return [db.execute(
                "INSERT INTO passage_reviews (article, passage, text_sha256, context_sha256, states, asserts_fact, basis, "
                "result, finding, note, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r["version"]["article"], r["passage"]["id"], r["passage"]["text_sha256"],
                 r["passage"]["context_sha256"], states, 1 if r["asserts_fact"] else 0, r["basis"], r["result"],
                 r["finding"], r["note"].strip(),
                 _now(), r["actor"])).lastrowid for r, states in rows]

    # -- reuse and joint review (C1.0d, ADR-068 „Editorial review principle“) -------------------

    def take_over(self, slug: str, claim_id: int, *, actor: str, after: int | None = None,
                  basis: int | None = None) -> dict:
        """Take a usable claim over into the article unchanged: a new version with the passage „‹claim text›
        [[A‹n›]]“, labelled by the claim's kind, after passage ``after`` (or at the end). The passage inherits
        the claim's review: a passage review „uebernommen“ is recorded, bound like every review to the
        passage's text, its context and the claim's evidence state, so any later change of these makes the
        passage reviewable again. The person who takes the claim over is recorded."""
        status = self.k.status(claim_id)
        if not status["usable"]:
            raise KnowledgeError(f"claim A{claim_id} is not usable (support {status['support']}, quote "
                                 f"{status['quote']}, finding {status['finding']}); only a usable claim is taken over")
        claim = self.k.claim(claim_id)
        label = KIND_LABEL[claim["kind"]]
        # Unchanged means: the claim's own words, with only runs of white space (line breaks of a quote taken
        # from a PDF, double spaces) written as one space, as every passage is read. A claim of several
        # paragraphs, or one whose text Markdown would read as a heading, list, quote or table, or that
        # carries marks or labels of its own, is not taken over: its words would not stay as they are.
        if re.search(r"\n\s*\n", claim["text"]):
            raise KnowledgeError(f"the text of A{claim_id} has several paragraphs; write the passage yourself and "
                                 "review it")
        words = " ".join(claim["text"].split())
        text = f"{words} [[A{claim_id}]]"
        paragraph = f"{text} {{: .{label}}}"
        _, alone = read("# x\n\n" + paragraph + "\n")
        if (len(alone) != 2 or alone[1]["kind"] != "paragraph" or alone[1]["text"] != text
                or alone[1]["claims"] != [claim_id] or alone[1]["label"] != label):
            raise KnowledgeError(f"the text of A{claim_id} would not stay unchanged in a passage (Markdown reads it "
                                 "as a heading, list, quote or table, or it carries marks or labels of its own); "
                                 "write the passage yourself and review it")
        latest = self._raw_version(slug)
        if latest is None:
            body = f"# {self.article(slug)['title']}\n\n{paragraph}\n"
            insert_at = None
        else:
            body = latest["body"]
            passages = self._raw_passages(latest)
            if after is None:
                body = body.rstrip("\n") + "\n\n" + paragraph + "\n"
                insert_at = None
            else:
                anchor = next((p for p in passages if p["position"] == after), None)
                if anchor is None or anchor["kind"] not in ("title", "heading", "paragraph", "quote"):
                    raise KnowledgeError(f"a claim is taken over after a title, heading or paragraph, not after "
                                         f"passage {after}")
                end = body.index("\n", anchor["end"]) if "\n" in body[anchor["end"]:] else len(body)
                body = body[:end] + "\n\n" + paragraph + body[end:]
                insert_at = after + 1
        # the passage rests on a review „uebernommen“: a version of an ordinary article, never of a flowing text
        saved = self._save(slug, body, actor=actor, tools=latest["tools"] if latest else "",
                           basis=basis if basis is not None else (latest["number"] if latest else 0), flow=False)
        version = self._raw_version(slug, saved["number"])
        passages = self._raw_passages(version)
        matches = [p for p in passages if p["claims"] == [claim_id] and p["text"] == text and p["label"] == label]
        passage = next((p for p in matches if insert_at is None or p["position"] == insert_at), None) \
            if insert_at is not None else (matches[-1] if matches else None)
        if passage is None:
            raise KnowledgeError("the taken-over passage was not found in the new version")
        factual = claim["kind"] in FACTUAL_CLAIM_KINDS
        how = "Wortlaut technisch geprüft" if status["wording"] == "technisch_geprueft" else "inhaltlich bestätigt"
        self._insert_reviews([{"version": version, "passage": {**passage, "context_sha256": _section_context(passage)},
                               "passages": passages, "asserts_fact": factual,
                               "basis": "belegt" if factual else "keine_tatsache", "result": "ok",
                               "finding": "uebernommen",
                               "note": f"übernommen: A{claim_id} unverändert ({how}, Belegstand {status['state']})",
                               "actor": actor}], saved["number"], own_states=True)
        return {"version": saved["number"], "position": passage["position"], "claim": claim_id}

    def batch_candidates(self, slug: str, *, texts=None) -> list[dict]:
        """Passages that may be reviewed together: titles, headings, table headers and passages labelled
        opinion, assessment, hypothesis or transition that cite no claim, and that have no valid review yet.
        Nothing about them is decided in advance. ``texts``: see ``_hidden``; handed on by ``page`` alone."""
        version = self._raw_version(slug)
        if version is None or flowtext.form_of(version["parser"]):
            return []       # a flowing text (ADR-082) has no passage review, so nothing waits for a joint one
        valid = self._valid_reviews(version)
        _, passages = self._shown(version, texts)
        return [p for p in passages if not p["hidden"] and valid.get(p["position"]) is None
                and (p["kind"] in STRUCTURE or (p["label"] in NON_FACTUAL and not p["claims"]))]

    def review_batch(self, slug: str, decisions: dict[int, bool], *, actor: str, basis_version: int) -> dict:
        """The joint review: for each passage the person decided explicitly whether it asserts a fact
        (``decisions``: position -> True/False). Only those are recorded; a passage without a decision
        stays unreviewed. Asserting a fact sends the passage back (it needs evidence or new wording); a
        relabelled factual claim is found as before. No default decides anything."""
        version = self._raw_version(slug)
        if version is not None and flowtext.form_of(version["parser"]):
            raise KnowledgeError(f"no joint review: {ORDINARY_ONLY}")
        if version is None or version["number"] != basis_version:
            raise _conflict(basis_version, version["number"] if version else 0)
        eligible = {p["position"] for p in self.batch_candidates(slug)}
        unknown = sorted(set(decisions) - eligible)
        if unknown:
            raise KnowledgeError(f"passages {', '.join(map(str, unknown))} are not open for the joint review")
        prepared = []  # every decision is checked first; then all are stored together, or none
        for position in sorted(decisions):
            if decisions[position]:
                prepared.append(self._prepare_review(
                    slug, position, asserts_fact=True, basis="allgemein_bekannt", result="change", actor=actor,
                    note="Sammelprüfung: behauptet eine Tatsache – belegen oder umformulieren",
                    number=basis_version))
            else:
                prepared.append(self._prepare_review(
                    slug, position, asserts_fact=False, basis="keine_tatsache", result="ok", actor=actor,
                    note="Sammelprüfung: keine Tatsachenbehauptung", number=basis_version))
        self._insert_reviews(prepared, basis_version)
        return {"reviewed": sorted(decisions), "open": sorted(eligible - set(decisions))}

    @_together
    def problems(self, slug: str, number: int | None = None, *, texts=None) -> list[dict]:
        """What stands in the way of approving a version: hidden content, unlabelled body passages,
        unreviewed passages (title, headings and table headers included), reviews that lapsed (text,
        context or evidence states changed) or ask for a change, and cited claims that are not usable.
        ``texts``: see ``_hidden``; handed on by ``page`` alone.

        A **flowing text** (ADR-082) has no labels and no passage reviews: ``no_label``, ``not_reviewed``,
        ``review_lapsed`` and ``change_requested`` are not asked of it. Every other obstacle stays, and it has its
        own: the rules of its body (``flow_problems``: ``title_rule``, ``flow_source_mark``, ``flow_shown_text``,
        ``flow_share``, ``flow_block_quote``), and for every cited claim ``quote_not_verbatim`` or
        ``quote_unverifiable`` (``_locked_quote``: its place read again now) and ``source_not_passable``
        (``_not_passable``); for its list of sources ``quote_other_source``, ``note_source_blocked``,
        ``note_source_not_passable`` and ``note_source_unchecked`` (``flownotes``). Open hints are no problem of a version: they stop the release (``set_status``)."""
        version = self._raw_version(slug, number)
        if version is None:
            return [{"position": None, "code": "no_version", "problem": "no version"}]
        if texts is None:
            texts = self._hidden_texts()      # one reading for the passages and the cited claims' texts
        shown, passages = self._shown(version, texts)
        if shown["body"] is None:
            return [{"position": None, "code": "protected", "detail": shown["protected"], "problem": shown["protected"]}]
        flowing = flowtext.form_of(version["parser"]) is not None
        valid = {} if flowing else self._valid_reviews(version)
        with self.k._db() as db:
            reviewed = {r["text_sha256"] for r in db.execute("SELECT text_sha256 FROM passage_reviews WHERE article = ?",
                                                             (version["article"],))}
        found = []
        of_flow: dict[int, list[dict]] = {}     # the rules of a flowing body, by passage (None: the whole text)
        for problem in flow_problems(version["body"]) if flowing else []:
            of_flow.setdefault(problem["position"], []).append(problem)
        found += of_flow.pop(None, [])
        standing = self._version_standing(passages)
        # #201: a mark the pages would read otherwise than these checks. Read again from the stored body, as a
        # version saved before the correction may hold one; such a version cannot be approved, an earlier approval
        # no longer holds (``approval``) and no export is made of it (``Exporter.preflight``).
        heading, read_passages = read(version["body"])
        malformed = {p["position"]: p["malformed_marks"] for p in read_passages}
        # The title as stored and shown, when the body's own heading did not already say so (a title from the
        # article or given beside the body; a version stored before the rule).
        # A title that repeats hidden wording and is no hidden passage (no heading: the article's, or given beside
        # the body): ``_shown`` hides it, and it may not be approved, an earlier approval no longer holds and no
        # export is made of it.
        if self.title_hidden(version["title"], texts) \
                and not any(p["kind"] == "title" and p["hidden"] for p in passages):
            found.append({"position": None, "code": "protected", "detail": "the title is hidden",
                          "problem": "the title is hidden"})
        if title_marks(version["title"]) and not any(TITLE_MARK in found_in for found_in in malformed.values()):
            found.append({"position": None, "code": "malformed_mark",
                          "problem": f"malformed mark: {TITLE_MARK} ({MARK_FORMS})"})
        # The fields beside the text (Paket 9, owner decision 7), as stored, also by a version saved before the rule:
        # tools that repeat hidden wording (``_shown`` hides them), and ``[[`` in the tools or in a title that is not
        # the body's own heading (a heading is a passage: its marks are read above).
        if self.title_hidden(version["tools"], texts):
            found.append({"position": None, "code": "protected", "detail": "the tools entry is hidden",
                          "problem": "the tools entry is hidden"})
        for name, text in (("the title", version["title"] if heading is None else None),
                           ("the tools entry", version["tools"])):
            if marks.opens_mark(text) and (name != "the title" or _title_marks_first(text)):
                found.append({"position": None, "code": "malformed_mark",
                              "problem": f"malformed mark: {name} {FIELD_MARK} ({MARK_FORMS})"})
        for p in passages:
            where = p["position"]
            if p["hidden"]:
                found.append({"position": where, "code": "hidden", "detail": p["hidden"], "problem": f"hidden: {p['hidden']}"})
                continue
            if malformed.get(where):
                found.append({"position": where, "code": "malformed_mark",
                              "problem": f"malformed mark: {malformed[where][0]} ({MARK_FORMS})"})
            found += of_flow.get(where, [])
            if not flowing and not p["label"] and p["kind"] not in STRUCTURE:
                found.append({"position": where, "code": "no_label", "problem": "no label"})
            for uid in p.get("shares", []):
                state = standing[uid]["status"]
                if state != shared.ACTIVE:
                    found.append({"position": where, "code": "share_unusable", "share": uid, "state": state,
                                  "problem": f"share {uid} may not be used here now ({state})"})
            for claim in p["claims"]:
                status = self.k.status(claim)
                if not status["usable"]:
                    found.append({"position": where, "code": "claim_unusable", "claim": claim,
                                  "support": status["support"], "quote": status["quote"],
                                  "finding": status["finding"], "basis": status["basis"],
                                  "shares": [b["share"] for b in status["bases"] if not b["holds"]
                                             and not b["released"]],
                                  # the reason a person can act on, also when every other value is good (r3-alltag-2)
                                  "superseded_by": list(status["superseded_by"]),
                                  "problem": f"claim A{claim} not usable (support "
                                  f"{status['support']}, quote {status['quote']}, finding {status['finding']}"
                                  + superseded_note(status["superseded_by"])
                                  + (", the share it rests on may not be used" if status["basis"] == "affected"
                                     else ", a basis was ended and no person decided that the claim stands "
                                     "without it" if status["basis"] == "ended" else "") + ")"})
                    # Today's text version of an older HTML quote is not stored (K3a, #198 4.9): the obstacle
                    # names the way to make it, here and in every message built from it.
                    missing = _text_missing(status)
                    if missing:
                        found[-1]["text_missing"] = missing
                        found[-1]["problem"] += f": {missing}"
                    continue
                repeated = self.claim_repeats_hidden(claim, self.k.claim(claim)["text"], texts)
                if repeated:
                    found.append({"position": where, "code": "claim_repeats_hidden", "claim": claim,
                                  "problem": f"the cited claim A{claim} hands on hidden wording: {repeated}; reword the "
                                  "claim or lift the cause of the block"})
                if flowing:
                    problem = self._locked_quote(claim, status=status) or self._not_passable(claim)
                    if problem:
                        found.append({"position": where, **problem})
            if flowing:
                continue        # no passage review is asked of a flowing text
            review = valid[where]
            if review is None:
                lapsed = p["text_sha256"] in reviewed
                found.append({"position": where, "code": "review_lapsed" if lapsed else "not_reviewed",
                              "problem": "review lapsed (context or evidence changed)" if lapsed else "not reviewed"})
            elif review["result"] != "ok":
                found.append({"position": where, "code": "change_requested", "finding": review["finding"],
                              "problem": "change requested"
                              + (f": {review['finding']}" if review["finding"] else "")})
        if flowing:
            from open_intelligence.knowledge import flownotes      # it imports this module
            for check in (flownotes.origin_problems, flownotes.source_problems):
                for problem in check(self, version["body"]):
                    at = problem.pop("at")
                    found.append({"position": next((p["position"] for p in passages if p["start"] <= at < p["end"]
                                                    or at <= p["start"] < at + 6), None), **problem})
        return found

    def notices(self, slug: str, number: int | None = None, *, texts=None) -> list[dict]:
        """What a person should know before approving a version and what is **no** obstacle (``problems`` lists
        those): today, every cited claim whose quote rests on a text version that may be incomplete
        (``KnowledgeStore.text_notices``, finding B-21), with the passage that cites it. The approval stays
        possible; it is then given knowing this. Nothing is listed for a version that is not shown.
        ``texts``: see ``_hidden``; handed on by ``page`` alone."""
        version = self._raw_version(slug, number)
        if version is None:
            return []
        shown, passages = self._shown(version, texts)
        if shown["body"] is None:
            return []
        found = []
        for p in passages:
            if p["hidden"]:
                continue
            for claim in p["claims"]:
                try:
                    found += [{**notice, "position": p["position"]} for notice in self.k.text_notices(claim)]
                except KnowledgeError:
                    continue      # a claim that cannot be read is an obstacle already (``problems``)
        return found

    def passing_on_notices(self, slug: str, number: int | None = None, *, texts=None, passages=None) -> list[dict]:
        """What a version rests on that may not be passed on, because a stored copy of the original is an internal
        upload (``protection.internal_upload``, ``protection.internal_copy``: the rule the export applies, over every
        copy), with the original's stated title and its retrieval, so a person learns it **before** the approval.
        The originals are collected as the export collects them (``Exporter.preflight``):

        - the active supporting quotes of every cited claim (``via`` ``quote``);
        - the inputs of its active supporting Verlauf findings (``history``: the Fassungen the finding was computed
          from, ``history_ref.inputs``);
        - the document and quote marks (``[[S1]]``, ``[[T2 > …]]``, ``via`` ``mark``) of every shown passage,
          resolved by key as the approval and the export resolve them (``marks.documents``) in the case of the
          cited claims (``case_of``); ``mark`` is the key alone, never the quoted wording.

        One notice per passage, claim or mark and original. A notice, not an obstacle: the approval stays possible
        and the export decides again and refuses. A hidden passage, a claim that is not usable and hidden evidence
        give none (no title behind a hidden place); they are obstacles already (``problems``). Nothing is listed for
        a version that is not shown.

        Limits: a Vorschrift mark (``[[§ 1]]``) is not looked at here, because its Fassungen are known only from the
        Verlauf computed again (the export computes it and refuses); a version whose marks name another case than
        that of its cited claims (an approval given ``--case``) is looked at in the case of its claims, and one
        without cited claims has no case here. ``texts``: see ``_hidden``. ``passages``: the passages of the latest
        version as ``page`` has shown them already, so the page reads the hidden wordings once (#198 4.5)."""
        if passages is None:
            version = self._raw_version(slug, number)
            if version is None:
                return []
            shown, passages = self._shown(version, texts)
            if shown["body"] is None:
                return []
        found, internal, seen = [], {}, set()

        def note(p: dict, sha: str, via: str, claim: int | None = None, mark: str | None = None) -> None:
            if sha not in internal:
                try:
                    # a blocked original is shown nowhere (``KnowledgeStore.blocked_originals``): no notice names it
                    internal[sha] = None if self.k.ctx.original_blocked(sha) else \
                        protection.internal_copy(self.k.ctx, sha, authority=self.k.authority)
                except (StoreError, OSError):
                    internal[sha] = None    # unreadable now (block data or copies): the export refuses on its own
            copy, key = internal[sha], (p["position"], claim, mark, sha)
            if copy is None or key in seen:
                return
            seen.add(key)
            meta = copy.metadata or {}
            what = f"claim A{claim}" if claim is not None else f"source mark {mark}"
            found.append({"code": "passing_on_not_settled", "position": p["position"], "claim": claim, "mark": mark,
                          "via": via, "original_sha256": sha, "retrieval_id": copy.retrieval_id,
                          "title": meta.get("title") or meta.get("original_filename") or copy.record_id,
                          "problem": f"{what} rests on original {sha[:12]}, an internal upload without a public "
                                     "origin; passing it on is not settled"})

        shown_passages = [p for p in passages if not p["hidden"]]
        for p in shown_passages:
            for claim in p["claims"]:
                try:
                    if not self.k.status(claim)["usable"]:
                        continue
                    evidence = self.k.evidence(claim)
                except KnowledgeError:
                    continue      # a claim that cannot be read is an obstacle already (``problems``)
                for item in evidence:
                    if not item["active"] or item["hidden"] or item["direction"] != "supports":
                        continue
                    if item["kind"] == "quote":
                        note(p, self.k.text_version(item["text_version"])["original_sha256"], "quote", claim=claim)
                    elif item["kind"] == "history":
                        try:
                            ref = self.k.history_ref(item["history_ref"])
                        except KnowledgeError:
                            continue
                        if ref["hidden"]:
                            continue
                        for entry in ref["inputs"]:
                            note(p, entry["sha256"], "history", claim=claim)
        wanted = {p["position"]: marks.specs(p["text"] or "") for p in shown_passages}
        if any(wanted.values()):
            case = case_of_claims(self.k, {c for p in passages for c in p["claims"]})
            try:
                docs = marks.documents(self.k.ctx, case) if case else {}
            except (CaseError, StoreError, OSError):
                docs = {}         # the approval and the export name this case as an obstacle
            for p in shown_passages:
                for spec in wanted[p["position"]]:
                    quote = marks.QUOTE.match(spec)
                    key = quote.group(1) if quote else spec if marks.DOC.match(spec) else None
                    if key is not None and key in docs:
                        note(p, docs[key]["sha256"], "mark", mark=key)
        return found

    def case_of(self, body: str, case: str | None = None) -> str | None:
        """The case source marks refer to: ``case`` if given, else the one case of the cited claims."""
        if case:
            return case
        return case_of_claims(self.k, {row_number(c) for c in claim_marks(body)})

    @_together
    def set_status(self, slug: str, status: str, *, actor: str, note: str = "", purpose: str = "",
                   case: str | None = None, basis: int | None = None, beside: Path | None = None,
                   licence: str | None = None) -> dict:
        """Move the latest version to ``status``. Approval needs a version without problems and states
        its purpose; a further approval of an approved version adds a purpose. An approval binds the
        source marks to the case (``case``, else the case of the cited claims) as they resolve now. A
        withdrawal needs a note. A new version always starts as draft. The approval of a flowing text also
        binds the pictures it shows by their SHA-256; ``beside``: the folder their folder lies in, if not the one
        of the store. It binds the ``licence`` named with it (``flowtext.licence_to_bind``); a release for denkgut.eu is
        refused without one."""
        if status not in ARTICLE_STATUSES:
            raise KnowledgeError(f"status must be one of {', '.join(ARTICLE_STATUSES)}")
        version = self._raw_version(slug)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if basis is not None and version["number"] != basis:
            raise _conflict(basis, version["number"])
        current = version["status"]
        if status == "withdrawn":
            if current == "withdrawn":
                raise KnowledgeError("this version is already withdrawn")
            if not note.strip():
                raise KnowledgeError("a withdrawal needs a note")
        elif status not in moves(current):
            way = _way(current, status)
            raise KnowledgeError(f"a version that is {current} cannot become {status}; "
                                 + (f"first {way[0]}" if way else "only a new version starts again as draft"))
        if status == "approved":
            if not purpose.strip():
                raise KnowledgeError("an approval states its purpose, e.g. 'Weitergabe an …' or 'Veröffentlichung'")
            flowing = flowtext.form_of(version["parser"]) is not None
            pictures = self._pictures_now(version["body"], beside) if flowing else {}
            licence = flowtext.licence_to_bind(licence, purpose.strip()) if flowing else None
            # the same purpose again only for a text whose pictures or licence are not the ones it was approved with
            if any(a["purpose"] == purpose.strip() and (a["binding"].get("pictures") or {}) == pictures
                   and a["binding"].get("licence") == licence for a in version["approvals"]):
                raise KnowledgeError(f"this version is already approved for {purpose.strip()!r}")
            # Every wording has its mark (#207 Paket 12, owner decision 8 of 19.12.2026): a text without one would
            # be overlooked by every look for hidden wording below, so nothing is approved while one is missing.
            with self.k._db() as db:
                wanting = marks_wanting(db)
            if wanting:
                raise StoreError("store_unavailable", wanting)
            if wanting := public_marks_obstacles(self.k.ctx, self.k.authority, "the text"):
                raise KnowledgeError(f"cannot approve: {wanting[0]}")
            # the purpose is a field beside the text (Paket 9): it goes out with every export for it
            obstacles = self.field_obstacles({"the purpose": purpose.strip()}, self._raw_passages(version),
                                             texts=self._hidden_texts())
            if obstacles:
                raise KnowledgeError(f"cannot approve: {obstacles[0]}")
            problems = self.problems(slug)
            if problems:
                raise KnowledgeError(f"cannot approve: {len(problems)} problems, e.g. passage "
                                     f"{problems[0]['position'] or '–'}: {problems[0]['problem']}")
            if flowing:
                # ADR-082, point 4: a flowing text is released only when a person decided every hint and proposal
                # of the article, of whatever version (a later version does not make a hint go away).
                with self.k._db() as db:
                    undecided = self._undecided(db, version["article"])
                if undecided:
                    raise KnowledgeError(f"cannot approve: {self._undecided_said(undecided)}")
            # what the approval rests on; compared again below (a flowing text rests on no passage review)
            reviews = {} if flowing else self._valid_reviews(version)
            binding = {}
            if marks.specs(version["body"]):
                bound_case = self.case_of(version["body"], case)
                resolved, obstacles = marks.resolve(self.k, version["body"], bound_case)
                obstacles += marks.hidden_places(self.k, resolved)
                if obstacles:
                    raise KnowledgeError(f"cannot approve: {obstacles[0]}")
                # The case is bound by name **and** incarnation (N21, #192): a case deleted and made again under
                # the same name is another case, and an approval of the earlier one never holds for it.
                from open_intelligence.cases.store import CaseStore
                binding = {"case": bound_case, "incarnation": CaseStore(self.k.ctx).incarnation(bound_case),
                           "marks": resolved}
            if pictures:
                binding["pictures"] = pictures
            if licence:
                binding["licence"] = licence
        elif purpose.strip() or case:
            raise KnowledgeError("only an approval states a purpose or a case")
        with self.k._transaction() as db:
            # The status belongs to the version checked above: refused if a newer one was saved meanwhile, or
            # if this version's status changed meanwhile (its checks would then rest on an old status).
            self._hold(db, version["article"], version["number"] if basis is None else basis)
            events = db.execute("SELECT COUNT(*) FROM article_events WHERE version = ?", (version["id"],)).fetchone()[0]
            if events != len(version["events"]):
                raise VersionConflict(f"the status of version {version['number']} changed meanwhile; look at it again")
            if status == "approved":
                # Asked once more immediately before the approval is stored, under the write lock of this
                # database: the shares the version rests on, as they stand now. The problems above were read
                # a moment ago, and a share lives in another workspace (ADR-077, ADR-076 „time limit“).
                # The same for the claims it cites and for what every passage review is bound to: a basis
                # ended, added or replaced since the review, or since the problems were read, stops it.
                changed = self._changed_since(version, reviews)
                if changed:
                    raise KnowledgeError(f"cannot approve: {changed}")
                if flowing:     # a hint added since the look above
                    undecided = self._undecided(db, version["article"])
                    if undecided:
                        raise KnowledgeError(f"cannot approve: {self._undecided_said(undecided)}")
            db.execute("INSERT INTO article_events (version, status, note, purpose, version_sha256, binding, at, actor) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (version["id"], status, note.strip(), purpose.strip(),
                                                           version["sha256"], json.dumps(binding if status == "approved"
                                                                                         else {}, sort_keys=True),
                                                           _now(), actor))
        return self.version(slug)

    def licence(self, slug: str) -> str | None:
        """The licence a person chose last for this article (``flowtext.LICENCES``), at a release or before one
        (``choose_licence``), of whatever version: a new version takes it over. None if none was ever chosen."""
        article = self.article(slug)
        with self.k._db() as db:
            for (binding,) in db.execute("SELECT e.binding FROM article_events e JOIN article_versions v ON v.id = e.version "
                                         "WHERE v.article = ? ORDER BY e.id DESC", (article["id"],)):
                if (chosen := json.loads(binding or "{}").get("licence")) in flowtext.LICENCES:
                    return chosen
        return None

    def choose_licence(self, slug: str, licence: str, *, actor: str, basis: int) -> None:
        """Keep the licence a person chose for a draft, as an event of its latest version that leaves the status as
        it is. A released version keeps the licence it was released with: another one is a new release."""
        if licence not in flowtext.LICENCES:
            raise KnowledgeError("diese Lizenz gibt es nicht")
        version = self._raw_version(slug)
        if version is None or not flowtext.form_of(version["parser"]):
            raise KnowledgeError("nur ein Fließtext hat eine Lizenz")
        if version["status"] not in FLOW_DRAFT_STATUSES:
            raise KnowledgeError("eine andere Lizenz gilt erst mit einer neuen Freigabe")
        with self.k._transaction() as db:
            self._hold(db, version["article"], basis)
            events = db.execute("SELECT COUNT(*) FROM article_events WHERE version = ?", (version["id"],)).fetchone()[0]
            if version["number"] != basis or events != len(version["events"]):
                raise VersionConflict(f"the status of version {version['number']} changed meanwhile; look at it again")
            db.execute("INSERT INTO article_events (version, status, note, purpose, version_sha256, binding, at, actor) "
                       "VALUES (?, ?, ?, '', ?, ?, ?, ?)",
                       (version["id"], version["status"], f"Lizenz gewählt: {flowtext.licence_name(licence)}", version["sha256"],
                        json.dumps({"licence": licence}), _now(), actor))

    def _pictures_now(self, body: str, beside: Path | None) -> dict[str, str]:
        from open_intelligence.knowledge import flowexport, lesung_ablage      # they import this module
        place = beside or lesung_ablage.beside(self.k.ctx.root).parent
        try:
            return flowexport.picture_sums(body, flowexport.picture_folder(place, self.k.ctx))
        except ValueError as error:
            raise KnowledgeError(f"cannot approve: {error}") from None

    @staticmethod
    def _undecided(db, article_id: int) -> list[int]:
        """The proposals and hints of every version of an article that no person decided yet, by id."""
        return [r[0] for r in db.execute(
            "SELECT p.id FROM text_proposals p JOIN article_versions v ON v.id = p.version LEFT JOIN "
            "proposal_decisions d ON d.proposal = p.id WHERE v.article = ? AND d.proposal IS NULL ORDER BY p.id",
            (article_id,))]

    @staticmethod
    def _undecided_said(undecided: list[int]) -> str:
        return (f"{len(undecided)} hints or proposals are not decided, e.g. {undecided[0]}; adopt each or leave it "
                "as it is first")

    @_together
    def approval(self, slug: str, number: int | None = None, *, texts=None) -> dict:
        """The approvals of a version (one per purpose: version SHA-256, who, when) and whether they
        hold today; B4 builds releases on this. ``texts``: see ``_hidden``; handed on by ``page`` alone.
        The release of a flowing text (ADR-082) holds only while an approval is left that no deletion lapsed."""
        version = self._raw_version(slug, number)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if texts is None:
            texts = self._hidden_texts()      # one reading for the problems and the purposes
        problems = self.problems(slug, version["number"], texts=texts)
        holds = version["status"] == "approved" and not problems
        # An approval whose purpose repeats hidden wording now (or cannot be checked) no longer holds (Paket 9,
        # owner decision 7): the purpose goes out with every export for it. Its purpose is given as ``[gesperrt]``,
        # so nothing that asks for an approval by its purpose (an export, a collection) finds it.
        lapsed = {a["purpose"]: bool(field_obstacles({"the purpose": a["purpose"]}, texts, own=False))
                  for a in version["approvals"]}
        if lapsed and all(lapsed.values()):
            holds = False         # every approval of the version lapsed so
        if flowtext.form_of(version["parser"]) and not version["approvals"]:
            # A flowing text (ADR-082) has no passage reviews that lapse with an erased text: when a deletion
            # erased the text every approval was given on (``_raw_version``), no release is left that holds.
            holds = False
        # Why it cannot be told now whether they hold, if the public area cannot be asked; None where the workspace
        # itself hides a passage: that ended them, whatever is hidden there. Said to a person, never a pass.
        unasked = texts.unasked() if version["status"] == "approved" and not holds else None
        if unasked and not all(map(not_asked, self._shown(version, texts)[0]["hidden_passages"].values())):
            unasked = None
        return self._approval(version, holds, problems, unasked, lapsed)

    def approval_shown(self, slug: str, number: int | None = None, *, texts=None) -> dict:
        """``approval`` for a page that only shows it: not checked again while nothing it came from has changed
        (``remembered``). Whoever decides, passes on or records asks ``approval``."""
        if self.remembered is None:
            return self.approval(slug, number, texts=texts)
        version = self._raw_version(slug, number)
        if version is not None and self.remembered.holds(self, version):
            return self._approval(version, True, [], None, {})
        return self.approval(slug, number, texts=texts) if version is None else self.remembered.check(self, slug, version)

    @staticmethod
    def _approval(version: dict, holds: bool, problems: list[dict], unasked: str | None, lapsed: dict) -> dict:
        return {"version": version["number"], "version_id": version["id"], "sha256": version["sha256"],
                "status": version["status"], "holds": holds, "problems": problems, "unasked": unasked,
                "approvals": [{"purpose": HIDDEN if lapsed.get(a["purpose"]) else a["purpose"],
                               "version_sha256": a["version_sha256"], "at": a["at"],
                               "actor": a["actor"], "binding": a["binding"], "uid": a["uid"],
                               "holds": holds and a["version_sha256"] == version["sha256"]
                               and not lapsed.get(a["purpose"])}
                              for a in version["approvals"]]}

    # -- comments and proposals -----------------------------------------------------------------

    def comment(self, slug: str, text: str, *, actor: str, position: int | None = None,
                number: int | None = None, basis: int | None = None) -> int:
        version = self._raw_version(slug, number)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if position is not None and position not in {p["position"] for p in self._raw_passages(version)}:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        self._no_hidden_in_note(text, "the comment")
        with self.k._transaction() as db:
            self._hold(db, version["article"], basis)
            return db.execute("INSERT INTO comments (version, position, text, at, actor) VALUES (?, ?, ?, ?, ?)",
                              (version["id"], position, text.strip(), _now(), actor)).lastrowid

    def _no_hidden_in_note(self, text: str, what: str) -> None:
        """Refuse a comment or a resolution note that repeats a hidden wording (#207, Paket 2d; r3-wege-6), as a
        proposal is refused. The message says why and names the identifier, never the wording."""
        found = self._hidden_texts().reason(_text(text or ""))
        if not_asked(found):
            raise KnowledgeError(f"the text {found}")
        if found:
            raise KnowledgeError(f"{what} {found}; write it without that wording (name the claim or "
                                 "the evidence by its number instead)")

    def resolve(self, comment: int, *, actor: str, note: str = "") -> None:
        self._no_hidden_in_note(note, "the resolution note")
        with self.k._transaction() as db:
            if db.execute("SELECT id FROM comments WHERE id = ?", (comment,)).fetchone() is None:
                raise KnowledgeError(f"no comment {comment}")
            if db.execute("SELECT 1 FROM comment_resolutions WHERE comment = ?", (comment,)).fetchone():
                raise KnowledgeError(f"comment {comment} is already resolved")
            db.execute("INSERT INTO comment_resolutions (comment, note, at, actor) VALUES (?, ?, ?, ?)", (comment, note.strip(), _now(), actor))

    def comments(self, slug: str, number: int | None = None) -> list[dict]:
        """Comments of a version (all versions without ``number``), with whether they are resolved. A
        comment on a hidden passage, or on the whole of a version with hidden content, or whose text or resolution
        note repeats a hidden wording, has no text."""
        return self._comments(slug, number)[0]

    def _comments(self, slug: str, number: int | None = None, texts=None) -> tuple[list[dict], dict[int, list[dict]]]:
        """(``comments``, the passages of every version that has a comment, as they may be shown)."""
        article = self.article(slug)
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT c.*, v.number, r.at AS resolved, r.note AS resolution FROM comments c JOIN article_versions v "
                "ON v.id = c.version LEFT JOIN comment_resolutions r ON r.comment = c.id WHERE v.article = ?"
                + (" AND v.number = ?" if number else "") + " ORDER BY c.id",
                (article["id"], number) if number else (article["id"],))]
        shown = {}
        if texts is None:
            texts = self._hidden_texts() if rows else HiddenWordings(self.k, True)
        for row in rows:
            if row["number"] not in shown:
                shown[row["number"]] = self._shown(self._raw_version(slug, row["number"]), texts)
            version, passages = shown[row["number"]]
            hidden = {p["position"] for p in passages if p["hidden"]}
            row["hidden"] = (row["position"] in hidden) or (row["position"] is None and bool(version["protected"]))
            # a comment that itself repeats a hidden wording, on a passage that is shown, is hidden as a proposal is
            # (#207, Paket 2d; r3-wege-6): its text and its resolution note
            row["hidden"] = row["hidden"] or any(texts.reason(_text(row[key] or "")) for key in ("text", "resolution"))
            if row["hidden"]:
                row["text"] = row["resolution"] = None
        return rows, {number: passages for number, (_, passages) in shown.items()}

    def page(self, slug: str) -> dict:
        """What the page of an article shows of its latest version, from one reading of the hidden wordings
        (#198 4.5, 4.6): ``version`` and ``passages`` (``shown``), ``reviews``, ``problems``, ``notices``,
        ``batch`` (``batch_candidates``), ``approval``, ``proposals``, ``comments`` (of every version) and
        ``commented`` (the passages of every version that has a comment). Each is what the method of its name
        gives when it is asked on its own. Nothing of it is kept, and nothing here decides a way out: an
        export, a change of status and every write read anew. Without a version: ``version`` and ``approval``
        are ``None`` and the lists are empty."""
        self.article(slug)
        raw = self._raw_version(slug)
        if raw is None:
            return {"version": None, "passages": [], "reviews": {}, "problems": [], "notices": [], "batch": [],
                    "approval": None, "proposals": self.proposals(slug), "comments": [], "commented": {}}
        texts = self._hidden_texts()
        version, passages = self._shown(raw, texts)
        comments, commented = self._comments(slug, None, texts)
        return {"version": version, "passages": passages, "reviews": self.reviews(slug, texts=texts),
                "problems": self.problems(slug, texts=texts), "notices": self.notices(slug, texts=texts),
                "batch": self.batch_candidates(slug, texts=texts), "approval": self.approval(slug, texts=texts),
                "proposals": self.proposals(slug, texts=texts), "comments": comments, "commented": commented}

    def propose(self, slug: str, position: int, text: str, *, actor: str, model_run: int | None = None,
                basis: int | None = None) -> int:
        """A proposed new wording (Markdown) of one passage of the latest version; nothing changes
        until a person adopts it."""
        version = self._raw_version(slug)
        passages = self._shown(version)[1] if version else []
        passage = next((p for p in passages if p["position"] == position), None)
        if passage is None:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        if passage["hidden"]:
            if not_asked(passage["hidden"]):
                raise KnowledgeError(f"the text {passage['hidden']}")
            raise KnowledgeError(f"passage {position} is hidden ({passage['hidden']})")
        if model_run is not None:
            run = self.k.model_run(model_run)
            # A proposal a model made from this article is derived from it. If the model ran outside this
            # machine, the level that holds for the version decides, including the level that came with a
            # shared claim: writing the passage oneself, or going through a proposal, does not lift it.
            if run.get("external") and not protection.allows(self.protection(slug), protection.Endpoint.EXTERNAL):
                raise KnowledgeError("external model processing is excluded for this version: its protection "
                                     "level, or that of a shared claim it cites, does not allow it")
        _, proposed = read(text)
        self._protect(text, proposed)
        with self.k._transaction() as db:
            self._hold(db, version["article"], version["number"] if basis is None else basis)
            return db.execute("INSERT INTO text_proposals (version, position, text, origin, model_run, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?)", (version["id"], position, text.strip(),
                                                               "model" if model_run else "person", model_run, _now(),
                                                               actor)).lastrowid

    def add_hint(self, slug: str, position: int, kind: str, explanation: str, *, actor: str, replacement: str = "",
                 model_run: int | None = None, basis: int | None = None) -> int:
        """A hint on one passage of the latest version of a flowing text (ADR-082, point 4): its ``kind``
        (``flowtext.HINT_KINDS``), what it found, and optionally the new wording of the passage. Stored as a
        proposal with the encoded text (``flowtext.encode_hint``), so every rule of ``propose`` holds for it: the
        passage is shown, the text repeats nothing hidden, a ``model_run`` exists and an external one is
        permitted by the level of the version. Nothing changes until a person decides it (``decide``)."""
        if not self.flow_form(slug):
            raise KnowledgeError("a hint is given on a flowing text; an ordinary article takes proposals")
        return self.propose(slug, position, flowtext.encode_hint(kind, explanation, replacement), actor=actor,
                            model_run=model_run, basis=basis)

    def hints(self, slug: str, *, texts=None) -> list[dict]:
        """The hints of a flowing text, of every version, decoded: ``{id, version, position, kind, explanation,
        replacement, origin, model_run, at, actor, decided, new_version, hidden}``. ``decided``: ``adopted``,
        ``rejected`` (left as it is) or None (open: it stops the release). While a hint is hidden (``proposals``)
        its explanation and replacement are None. A proposal that is no hint is not listed here."""
        if not self.flow_form(slug):
            return []
        article = self.article(slug)
        with self.k._db() as db:
            raw = {r["id"]: r["text"] for r in db.execute(
                "SELECT p.id, p.text FROM text_proposals p JOIN article_versions v ON v.id = p.version "
                "WHERE v.article = ?", (article["id"],))}
        found = []
        for row in self.proposals(slug, texts=texts):
            hint = flowtext.decode_hint(raw.get(row["id"]))
            if hint is None:
                continue
            found.append({"id": row["id"], "version": row["number"], "position": row["position"], "kind": hint["kind"],
                          "explanation": None if row["hidden"] else hint["explanation"],
                          "replacement": None if row["hidden"] else hint["replacement"],
                          "origin": row["origin"], "model_run": row["model_run"], "at": row["at"],
                          "actor": row["actor"], "decided": row["decision"], "new_version": row["new_version"],
                          "hidden": row["hidden"]})
        return found

    @_together
    def proposals(self, slug: str, *, texts=None) -> list[dict]:
        """The proposals of an article with their decision; the text only while its passage is shown and
        it cites or repeats nothing hidden. ``texts``: see ``_hidden``; handed on by ``page`` alone."""
        article = self.article(slug)
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT p.*, v.number, d.decision, d.new_version FROM text_proposals p JOIN article_versions v "
                "ON v.id = p.version LEFT JOIN proposal_decisions d ON d.proposal = p.id WHERE v.article = ? "
                "ORDER BY p.id", (article["id"],))]
        shown = {}
        if texts is None:
            texts = self._hidden_texts() if rows else HiddenWordings(self.k, True)
        for row in rows:
            if row["number"] not in shown:
                shown[row["number"]] = self._shown(self._raw_version(slug, row["number"]), texts)[1]
            passages = shown[row["number"]]
            _, proposed = read(row["text"])
            hidden_text, across = self._hidden(row["text"], proposed, texts=texts)
            row["hidden"] = bool(any(p["hidden"] for p in passages if p["position"] == row["position"])
                                 or hidden_text or across)
            # the whole text anew (ADR-083) rests on every passage of its version, not on the one it is stored at
            row["rewrite"] = row["origin"] == "model" and flowtext.decode_rewrite(row["text"]) is not None
            if row["rewrite"] and any(p["hidden"] for p in passages):
                row["hidden"] = True
            if row["hidden"]:
                row["text"] = None
        return rows

    def decide(self, proposal: int, *, adopt: bool, actor: str, basis: int | None = None) -> dict:
        """Adopt a proposal (a new version with the passage replaced; checked like any version) or
        reject it."""
        with self.k._db() as db:
            row = db.execute("SELECT p.*, v.number, a.slug, v.body, v.parser FROM text_proposals p JOIN "
                             "article_versions v ON v.id = p.version JOIN articles a ON a.id = v.article "
                             "WHERE p.id = ?", (proposal,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no proposal {proposal}")
            if db.execute("SELECT 1 FROM proposal_decisions WHERE proposal = ?", (proposal,)).fetchone():
                raise KnowledgeError(f"proposal {proposal} is already decided")
        new_version = None
        if adopt:
            latest = self._raw_version(row["slug"])
            flowing = flowtext.form_of(row["parser"]) is not None
            text = row["text"]
            rewrite = flowtext.decode_rewrite(text) if flowing and row["origin"] == "model" else None
            if rewrite is not None:     # ADR-083: the whole text anew, only for the very version it was made from
                if latest["number"] != row["number"]:
                    raise KnowledgeError(f"the proposal is for version {row['number']}, the article is at version "
                                         f"{latest['number']}; propose again")
                if next(p for p in self.proposals(row["slug"]) if p["id"] == proposal)["hidden"]:
                    raise KnowledgeError(f"proposal {proposal} was made from wording that is hidden now; it can only "
                                         "be rejected")
                passage, text = {"start": 0, "end": len(latest["body"])}, rewrite["body"]
            elif flowing:     # ADR-082: of a hint only the replacement is taken, and the later version is the ground
                hint = flowtext.decode_hint(text)
                if hint is not None:
                    if not hint["replacement"].strip():
                        raise KnowledgeError(f"hint {proposal} proposes no new wording; it can only be left as it is")
                    text = hint["replacement"]
                passage = self._passage_again(row, latest)
            elif latest["number"] != row["number"]:
                raise KnowledgeError(f"the proposal is for version {row['number']}, the article is at version "
                                     f"{latest['number']}; propose again")
            else:
                passage = next(p for p in self._raw_passages(latest) if p["position"] == row["position"])
            body = latest["body"][:passage["start"]] + text + latest["body"][passage["end"]:]
            tools = latest["tools"]
            if rewrite is not None and row["model_run"] is not None:        # which model wrote it is said beside it
                run = self.k.model_run(row["model_run"])
                tools = "; ".join(dict.fromkeys(part for part in (tools, f"neu geschrieben mit {run['model']}") if part))
            new_version = self.save(row["slug"], body, actor=actor, origin="proposal", tools=tools,
                                    flow=rewrite["form"] if rewrite is not None else None,
                                    source_name=f"proposal {proposal}",
                                    basis=latest["number"] if basis is None else basis)["id"]
        with self.k._transaction() as db:
            if not adopt:
                article = db.execute("SELECT id FROM articles WHERE slug = ?", (row["slug"],)).fetchone()
                self._hold(db, article["id"], basis)
            db.execute("INSERT INTO proposal_decisions (proposal, decision, new_version, at, actor) VALUES (?, ?, ?, ?, ?)",
                       (proposal, "adopted" if adopt else "rejected", new_version, _now(), actor))
        return {"proposal": proposal, "decision": "adopted" if adopt else "rejected", "version": new_version}

    def _passage_again(self, row, latest: dict) -> dict:
        """The passage of the latest version a proposal of a flowing text is adopted into (ADR-082): the one
        passage of the latest version with the same text as the passage it was given on (``text_sha256``), so its own
        passage while the article is at its version. If that text stands or stood more than once, in the latest
        version or in the proposal's, only the one at the same position is meant: an equal passage elsewhere is
        not the one the proposal was given on. Without one the proposal can only be left as it is: its ground
        changed."""
        passages = self._raw_passages(latest)
        then = self._raw_passages(self._raw_version(row["slug"], row["number"]))
        sha = next(p["text_sha256"] for p in then if p["position"] == row["position"])
        same = [p for p in passages if p["text_sha256"] == sha]
        if len(same) > 1 or len([p for p in then if p["text_sha256"] == sha]) > 1:
            same = [p for p in same if p["position"] == row["position"]]
        if len(same) != 1:
            raise KnowledgeError(f"the passage of proposal {row['id']} (version {row['number']}) is not found "
                                 f"unchanged in version {latest['number']}; it can only be left as it is")
        return same[0]

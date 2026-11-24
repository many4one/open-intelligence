"""Articles: the editorial writing model of the knowledge layer (B3, ADR-068).

An **article** (also a dossier or a book chapter) is a sequence of immutable **versions** in Markdown.
Each version is read into **passages** when it is saved (a paragraph, a list item, a table row or a
block quote; headings give the context) and the passages are stored, so a later change of this
reader does not move them. Every passage carries a **label** at its end, ``{: .einordnung}``, one of
``tatsache``, ``quellenaussage``, ``hypothese``, ``meinung``, ``einordnung``, ``ueberleitung``. Claims
are cited with ``[[A7]]`` (or ``[[A7|eigener Text]]``); other marks of reports (``[[S16 > "…"]]``,
``[[MinStG § 87]]``) are kept as they are and checked when the article is exported (B4).

Review does not rest on marks. A **passage review** is a person's decision whether the passage
asserts a checkable fact and on what basis:

- a factual assertion needs ``belegt`` (it cites claims, all usable) or ``allgemein_bekannt``,
  **whatever its label**: a factual assertion labelled as opinion, hypothesis or assessment is the
  finding ``relabelled_fact`` and the review result is ``change``;
- a review is valid for the passage's text and label (``text_sha256``), its context (section
  heading and the neighbouring passages of the same section, ``context_sha256``) and the evidence
  states of the claims it cites. If any of them changes, the passage must be reviewed again, also
  when its own text is unchanged; an unchanged passage keeps its review in the next version.

A version can be approved only when every passage is labelled and validly reviewed ``ok`` and every
cited claim is usable. A version may not cite, and may not repeat verbatim, a claim or a quote that
is blocked or withdrawn (``Schutz vor Wiederverwendung``); restoring an old version is checked the
same way. Approval is not export or publication (B4).
"""

from __future__ import annotations

from difflib import SequenceMatcher
from datetime import datetime, timezone
import json
import re

from open_intelligence.cases.report import markdown_blocks
from open_intelligence.core.foundation import digest
from open_intelligence.knowledge.history_refs import canonical
from open_intelligence.knowledge.store import ARTICLE_LABELS, ARTICLE_STATUSES, KnowledgeError, KnowledgeStore

PARSER = "article-passages-v1"
KINDS = ("artikel", "dossier", "kapitel", "notiz")
NON_FACTUAL = frozenset({"hypothese", "meinung", "einordnung", "ueberleitung"})
FACTUAL = frozenset({"tatsache", "quellenaussage"})
BASES = ("belegt", "allgemein_bekannt", "keine_tatsache")
LABEL = re.compile(r"\s*\{:\s*\.([a-zäöü_]+)\s*\}\s*$")
CLAIM_MARK = re.compile(r"\[\[A(\d+)(?:\|[^\]]*)?\]\]")
_SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_FRONT_KEYS = {"titel": "title", "title": "title", "hilfsmittel": "tools", "autorin": "author", "autor": "author",
               "erstellt von": "author", "stand": "date", "geprüft durch": "reviewed_by", "kurzname": "slug"}
MIN_REUSE_CHARS = 20  # shorter hidden texts are not searched for verbatim (too many false hits)
# Moves between statuses a person may make; ``withdrawn`` is possible from every status but itself.
TRANSITIONS = {"draft": {"in_review"}, "in_review": {"draft", "approved"}, "approved": {"draft"}}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def front_matter(text: str) -> tuple[dict, str]:
    """({title, tools, author, date, reviewed_by, slug}, body) of a Markdown text with an optional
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


def read(body: str) -> tuple[str | None, list[dict]]:
    """(title from the first ``# `` heading, passages) of an article body. A passage is
    {position, kind, text, label, section, claims, start, end, text_sha256, context_sha256}; ``start``
    and ``end`` are the character offsets of its source in ``body``."""
    lines = body.split("\n")
    offsets, total = [], 0
    for line in lines:
        offsets.append(total)
        total += len(line) + 1
    blocks = markdown_blocks(lines, 1)
    anchors = []  # (line number, kind, text, heading level or None)
    title = None
    for block in blocks:
        kind = block[0]
        if kind == "h":
            if block[1] == 1 and title is None:
                title = block[2]
                anchors.append((block[3], "title", block[2], 1))
            else:
                anchors.append((block[3], "h", block[2], block[1]))
        elif kind in ("p", "quote"):
            anchors.append((block[2], "paragraph" if kind == "p" else "quote", block[1], None))
        elif kind in ("ul", "ol"):
            for text, number, subitems in block[1]:
                anchors.append((number, "list_item", " ".join([text] + [s[0] for s in subitems]), None))
        elif kind == "table":
            anchors.append((block[3], "table_head", " | ".join(block[1]), None))
            for cells, number in block[2]:
                anchors.append((number, "table_row", " | ".join(cells), None))
        elif kind == "hr":
            anchors.append((block[1], "hr", "", None))
    anchors.sort(key=lambda a: a[0])
    passages, headings = [], {}
    for index, (number, kind, text, level) in enumerate(anchors):
        if kind in ("h", "title"):
            headings = {k: v for k, v in headings.items() if k < level}
            if kind == "h":
                headings[level] = text
            continue
        if kind in ("hr", "table_head"):
            continue
        end_line = anchors[index + 1][0] - 1 if index + 1 < len(anchors) else len(lines)
        while end_line > number and not lines[end_line - 1].strip():
            end_line -= 1
        start, end = offsets[number - 1], offsets[end_line - 1] + len(lines[end_line - 1])
        text = " ".join(text.split())
        label = None
        if m := LABEL.search(text):
            label, text = m.group(1), text[:m.start()].rstrip()
        passages.append({"position": len(passages) + 1, "kind": kind, "text": text, "label": label,
                         "section": " / ".join(headings[k] for k in sorted(headings)),
                         "claims": sorted({int(c) for c in CLAIM_MARK.findall(text)}), "start": start, "end": end,
                         "text_sha256": digest(canonical([kind, label, text]).encode())})
    for i, passage in enumerate(passages):
        def neighbour(j):
            other = passages[j] if 0 <= j < len(passages) else None
            return other["text_sha256"] if other and other["section"] == passage["section"] else None
        passage["context_sha256"] = digest(canonical([passage["section"], neighbour(i - 1), neighbour(i + 1)]).encode())
    return title, passages


def word_diff(old: str, new: str) -> list[dict]:
    """Word-level differences of two texts: [{op: replace|delete|insert, old, new}]."""
    a, b = old.split(), new.split()
    return [{"op": op, "old": " ".join(a[i1:i2]), "new": " ".join(b[j1:j2])}
            for op, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]


class Articles:
    """The articles of one scope, kept in its knowledge database and read with the same authority."""

    def __init__(self, knowledge: KnowledgeStore):
        self.k = knowledge

    # -- articles and versions ------------------------------------------------------------------

    def create(self, slug: str, *, title: str, actor: str, kind: str = "artikel") -> int:
        if not _SLUG.fullmatch(slug or ""):
            raise KnowledgeError("article name: lowercase letters, digits and hyphens, at most 64 characters")
        if kind not in KINDS:
            raise KnowledgeError(f"kind of an article must be one of {', '.join(KINDS)}")
        if not (title or "").strip():
            raise KnowledgeError("an article needs a title")
        with self.k._transaction() as db:
            try:
                return db.execute("INSERT INTO articles (slug, title, kind, created_at, created_by) VALUES (?, ?, ?, ?, ?)",
                                  (slug, title.strip(), kind, _now(), actor)).lastrowid
            except Exception as error:
                if "UNIQUE" in str(error):
                    raise KnowledgeError(f"an article {slug} already exists") from None
                raise

    def article(self, slug: str) -> dict:
        with self.k._db() as db:
            row = db.execute("SELECT * FROM articles WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no article {slug} in {self.k.ctx.label}")
        return dict(row)

    def articles(self) -> list[dict]:
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM articles ORDER BY id")]
        for row in rows:
            latest = self.version(row["slug"])
            row["latest"] = {"number": latest["number"], "status": latest["status"]} if latest else None
        return rows

    def version(self, slug: str, number: int | None = None) -> dict | None:
        """A version (the latest without ``number``) with its status; None if the article has none."""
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
            event = db.execute("SELECT status, note, at, actor FROM article_events WHERE version = ? ORDER BY id DESC "
                               "LIMIT 1", (version["id"],)).fetchone()
        version["status"] = event["status"] if event else "draft"
        version["status_event"] = dict(event) if event else None
        # A version saved before a blocking may repeat what is now hidden: then its text is not shown.
        version["protected"] = self._verbatim(version["body"])
        if version["protected"]:
            version["body"] = None
        return version

    def versions(self, slug: str) -> list[dict]:
        article = self.article(slug)
        with self.k._db() as db:
            numbers = [r["number"] for r in db.execute("SELECT number FROM article_versions WHERE article = ? "
                                                       "ORDER BY number", (article["id"],))]
        return [{k: v for k, v in self.version(slug, n).items() if k != "body"} for n in numbers]

    def _verbatim(self, body: str) -> str | None:
        """Which blocked or withdrawn claim or quote ``body`` repeats word for word, if any."""
        k, wanted = self.k, _norm(body)
        with k._db() as db:
            ids = [r["id"] for r in db.execute("SELECT id FROM claims")]
        k._sweep(ids)
        with k._db() as db:
            for row in db.execute("SELECT id, text FROM claims"):
                if (k._block(db, "claim", row["id"]) or k._derived_hidden(db, row["id"])) \
                        and len(_norm(row["text"])) >= MIN_REUSE_CHARS and _norm(row["text"]) in wanted:
                    return f"the wording of hidden claim A{row['id']}"
            for row in db.execute("SELECT * FROM evidence WHERE kind = 'quote'"):
                if k._hidden_evidence(db, dict(row)) and len(_norm(row["quote"] or "")) >= MIN_REUSE_CHARS \
                        and _norm(row["quote"]) in wanted:
                    return f"the quote of hidden evidence {row['id']}"
        return None

    def _protect(self, body: str, passages: list[dict]) -> None:
        """Refuse a body that cites, or repeats verbatim, a blocked or withdrawn claim or quote."""
        for claim in sorted({c for p in passages for c in p["claims"]}):
            claim_row = self.k.claim(claim)  # raises for an unknown claim
            if claim_row["text_hidden"]:
                raise KnowledgeError(f"claim A{claim} is {claim_row['text_hidden']} and may not be used in an article")
        repeated = self._verbatim(body)
        if repeated:
            raise KnowledgeError(f"the text repeats {repeated}")

    def save(self, slug: str, body: str, *, actor: str, title: str | None = None, origin: str = "written",
             tools: str = "", source_name: str = "", source_sha256: str = "") -> dict:
        """Save ``body`` as the next version (nothing new if it equals the latest). The title is the
        body's first ``# `` heading, else ``title``, else the article's."""
        article = self.article(slug)
        if not isinstance(body, str) or not body.strip():
            raise KnowledgeError("an article version needs text")
        body = body.replace("\r\n", "\n")
        heading, passages = read(body)
        self._protect(body, passages)
        title = (heading or title or article["title"]).strip()
        sha = digest(body.encode("utf-8"))
        latest = self.version(slug)
        if latest and latest["sha256"] == sha and latest["title"] == title:
            return {**latest, "unchanged": True}
        with self.k._transaction() as db:
            number = (latest["number"] if latest else 0) + 1
            version = db.execute(
                "INSERT INTO article_versions (article, number, parent, title, body, sha256, origin, tools, source_name, "
                "source_sha256, parser, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (article["id"], number, latest["id"] if latest else None, title, body, sha, origin, tools.strip(),
                 source_name, source_sha256, PARSER, _now(), actor)).lastrowid
            for p in passages:
                db.execute("INSERT INTO passages (version, position, kind, text, label, section, claims, start, end, "
                           "text_sha256, context_sha256) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (version, p["position"], p["kind"], p["text"], p["label"] if p["label"] in ARTICLE_LABELS
                            else None, p["section"], json.dumps(p["claims"]), p["start"], p["end"],
                            p["text_sha256"], p["context_sha256"]))
        unknown = sorted({p["label"] for p in passages if p["label"] and p["label"] not in ARTICLE_LABELS})
        return {**self.version(slug), "unchanged": False, "unknown_labels": unknown}

    def import_markdown(self, raw: bytes, *, name: str, slug: str, actor: str, tools: str = "",
                        kind: str = "artikel") -> dict:
        """A Markdown file (e.g. written with ChatGPT or Claude) as a new version, created as an article
        if needed. The file itself is not changed; its name and SHA-256 are recorded, and the tools
        from ``--tools`` or its ``Hilfsmittel`` line. All its passages start unreviewed unless an
        identical passage in the same context was reviewed in this article before."""
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise KnowledgeError(f"{name}: not UTF-8 text") from None
        meta, body = front_matter(text)
        heading, _ = read(body)
        try:
            self.article(slug)
        except KnowledgeError:
            self.create(slug, title=heading or meta.get("title") or slug, actor=actor, kind=kind)
        return self.save(slug, body, actor=actor, title=meta.get("title"), origin="imported",
                         tools=tools or meta.get("tools", ""), source_name=name, source_sha256=digest(raw))

    def export_markdown(self, slug: str, number: int | None = None, *, with_comments: bool = False) -> str:
        """An editable Markdown file of a version: a facts block and the body with its marks and labels.
        Comments only with ``with_comments``, as an HTML comment at the end."""
        version = self.version(slug, number)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if version["protected"]:
            raise KnowledgeError(f"version {version['number']} repeats {version['protected']}; it cannot be exported")
        reviewers = sorted({r["actor"] for r in self._valid_reviews(version).values() if r and r["result"] == "ok"})
        facts = ["---", f"Titel: {version['title']}", f"Kurzname: {slug}", f"Version: {version['number']}",
                 f"Status: {version['status']}", f"Stand: {version['created_at'][:10]}",
                 f"Autorin: {version['created_by']}", f"Hilfsmittel: {version['tools'] or 'keine angegeben'}",
                 f"Geprüft durch: {', '.join(reviewers) or 'noch nicht geprüft'}", "---", ""]
        text = "\n".join(facts) + version["body"].rstrip("\n") + "\n"
        if with_comments:
            comments = self.comments(slug, version["number"])
            if comments:
                text += "\n<!-- Kommentare (intern):\n" + "\n".join(
                    f"- Passage {c['position'] or '–'}, {c['actor']}: {c['text'].replace('--', '- -')}"
                    + (" (erledigt)" if c["resolved"] else "") for c in comments) + "\n-->\n"
        return text

    def restore(self, slug: str, number: int, *, actor: str) -> dict:
        """A new version with the text of an earlier one; checked like any new version."""
        old = self.version(slug, number)
        if old["protected"]:
            raise KnowledgeError(f"version {number} repeats {old['protected']}; it cannot be restored")
        return self.save(slug, old["body"], actor=actor, title=old["title"], origin="restored",
                         tools=old["tools"], source_name=f"version {number}")

    def diff(self, slug: str, a: int, b: int) -> list[dict]:
        """Passages of version ``a`` against ``b``: equal ones skipped, changed ones with a word diff."""
        for number in (a, b):
            if self.version(slug, number)["protected"]:
                raise KnowledgeError(f"version {number} repeats hidden content and is not shown")
        old, new = self.passages(slug, a), self.passages(slug, b)
        result = []
        matcher = SequenceMatcher(None, [p["text_sha256"] for p in old], [p["text_sha256"] for p in new], autojunk=False)
        for op, i1, i2, j1, j2 in matcher.get_opcodes():
            if op == "equal":
                continue
            pairs = list(zip(old[i1:i2], new[j1:j2])) if op == "replace" else []
            for left, right in pairs:
                result.append({"op": "changed", "old": left["position"], "new": right["position"],
                               "words": word_diff(f"{left['text']} {{.{left['label']}}}",
                                                  f"{right['text']} {{.{right['label']}}}")})
            for left in old[i1 + len(pairs):i2]:
                result.append({"op": "removed", "old": left["position"], "text": left["text"]})
            for right in new[j1 + len(pairs):j2]:
                result.append({"op": "added", "new": right["position"], "text": right["text"]})
        return result

    # -- passages and their review --------------------------------------------------------------

    def passages(self, slug: str, number: int | None = None) -> list[dict]:
        version = self.version(slug, number)
        if version is None:
            return []
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM passages WHERE version = ? ORDER BY position",
                                                (version["id"],))]
        for row in rows:
            row["claims"] = json.loads(row["claims"])
            if version["protected"]:
                row["text"] = None
        return rows

    def _states(self, claims: list[int]) -> dict[str, int]:
        return {str(c): self.k.status(c)["state"] for c in claims}

    def _valid_reviews(self, version: dict) -> dict[int, dict | None]:
        """The valid review of each passage of a version (by position), or None."""
        found = {}
        with self.k._db() as db:
            passages = [dict(r) for r in db.execute("SELECT * FROM passages WHERE version = ? ORDER BY position",
                                                    (version["id"],))]
            for p in passages:
                states = canonical(self._states(json.loads(p["claims"])))
                row = db.execute("SELECT * FROM passage_reviews WHERE article = ? AND text_sha256 = ? AND "
                                 "context_sha256 = ? AND states = ? ORDER BY id DESC LIMIT 1",
                                 (version["article"], p["text_sha256"], p["context_sha256"], states)).fetchone()
                found[p["position"]] = dict(row) if row else None
        return found

    def review(self, slug: str, position: int, *, asserts_fact: bool, basis: str, result: str, actor: str,
               note: str = "", number: int | None = None) -> dict:
        """A person's review of one passage. ``asserts_fact``: whether it states something checkable,
        whatever its label; ``basis``: ``belegt`` (cites usable claims), ``allgemein_bekannt`` or
        ``keine_tatsache``; ``result``: ``ok`` or ``change`` (with a note)."""
        if basis not in BASES:
            raise KnowledgeError(f"basis must be one of {', '.join(BASES)}")
        if result not in ("ok", "change"):
            raise KnowledgeError("result must be ok or change")
        version = self.version(slug, number)
        passage = next((p for p in self.passages(slug, version["number"] if version else None)
                        if p["position"] == position), None)
        if passage is None:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        finding = ""
        if asserts_fact and basis == "keine_tatsache":
            raise KnowledgeError("a passage that asserts a fact needs the basis belegt or allgemein_bekannt")
        if not asserts_fact and basis != "keine_tatsache":
            raise KnowledgeError("a passage that asserts no fact has the basis keine_tatsache")
        if not asserts_fact and passage["label"] in FACTUAL:
            raise KnowledgeError(f"the passage is labelled {passage['label']} but said to assert no fact; "
                                 "change the label or the decision")
        if asserts_fact and passage["label"] in NON_FACTUAL:
            # The label does not lift the duty to give evidence: a finding, never a pass.
            finding, result = "relabelled_fact", "change"
        if basis == "belegt":
            if not passage["claims"]:
                raise KnowledgeError("belegt needs at least one cited claim ([[A…]]) in the passage")
            unusable = [c for c in passage["claims"] if not self.k.status(c)["usable"]]
            if unusable:
                raise KnowledgeError(f"cited claims not usable: {', '.join(f'A{c}' for c in unusable)}")
        if result == "ok" and not passage["label"]:
            raise KnowledgeError("label the passage first ({: .tatsache} … at its end)")
        if result == "change" and not note.strip() and not finding:
            raise KnowledgeError("say what must change (note)")
        states = canonical(self._states(passage["claims"]))
        with self.k._transaction() as db:
            review = db.execute(
                "INSERT INTO passage_reviews (article, passage, text_sha256, context_sha256, states, asserts_fact, basis, "
                "result, finding, note, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (version["article"], passage["id"], passage["text_sha256"], passage["context_sha256"], states,
                 1 if asserts_fact else 0, basis, result, finding, note.strip(), _now(), actor)).lastrowid
        return {"review": review, "result": result, "finding": finding}

    def problems(self, slug: str, number: int | None = None) -> list[dict]:
        """What stands in the way of approving a version: unlabelled or unreviewed passages, reviews
        that lapsed (text, context or evidence states changed) or ask for a change, and cited claims
        that are not usable (also blocked or withdrawn ones)."""
        version = self.version(slug, number)
        if version is None:
            return [{"position": None, "problem": "no version"}]
        valid = self._valid_reviews(version)
        found = [{"position": None, "problem": f"repeats {version['protected']}"}] if version["protected"] else []
        with self.k._db() as db:
            reviewed = {r["text_sha256"] for r in db.execute("SELECT text_sha256 FROM passage_reviews WHERE article = ?",
                                                             (version["article"],))}
        for p in self.passages(slug, version["number"]):
            where = p["position"]
            if not p["label"]:
                found.append({"position": where, "problem": "no label"})
            for claim in p["claims"]:
                status = self.k.status(claim)
                if not status["usable"]:
                    found.append({"position": where, "problem": f"claim A{claim} not usable "
                                  f"(support {status['support']}, quote {status['quote']}, finding {status['finding']}"
                                  + (f", {status['text_hidden']}" if status["text_hidden"] else "") + ")"})
            review = valid[where]
            if review is None:
                found.append({"position": where, "problem": "review lapsed (context or evidence changed)"
                              if p["text_sha256"] in reviewed else "not reviewed"})
            elif review["result"] != "ok":
                found.append({"position": where, "problem": f"change requested: {review['finding'] or review['note']}"})
        return found

    def set_status(self, slug: str, status: str, *, actor: str, note: str = "") -> dict:
        """Move the latest version to ``status``. Approval needs a version without problems; a
        withdrawal needs a note. A new version always starts as draft."""
        if status not in ARTICLE_STATUSES:
            raise KnowledgeError(f"status must be one of {', '.join(ARTICLE_STATUSES)}")
        version = self.version(slug)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        current = version["status"]
        if status == "withdrawn":
            if current == "withdrawn":
                raise KnowledgeError("this version is already withdrawn")
            if not note.strip():
                raise KnowledgeError("a withdrawal needs a note")
        elif status not in TRANSITIONS.get(current, set()):
            raise KnowledgeError(f"a version that is {current} cannot become {status}")
        if status == "approved":
            problems = self.problems(slug)
            if problems:
                raise KnowledgeError(f"cannot approve: {len(problems)} problems, e.g. passage "
                                     f"{problems[0]['position']}: {problems[0]['problem']}")
        with self.k._transaction() as db:
            db.execute("INSERT INTO article_events (version, status, note, at, actor) VALUES (?, ?, ?, ?, ?)",
                       (version["id"], status, note.strip(), _now(), actor))
        return self.version(slug)

    def approval(self, slug: str, number: int | None = None) -> dict:
        """Whether a version is approved and whether the approval still holds today."""
        version = self.version(slug, number)
        problems = self.problems(slug, version["number"]) if version else []
        return {"status": version["status"] if version else None, "holds": bool(version) and version["status"] ==
                "approved" and not problems, "problems": problems}

    # -- comments and proposals -----------------------------------------------------------------

    def comment(self, slug: str, text: str, *, actor: str, position: int | None = None,
                number: int | None = None) -> int:
        version = self.version(slug, number)
        if version is None:
            raise KnowledgeError(f"article {slug} has no version")
        if position is not None and position not in {p["position"] for p in self.passages(slug, version["number"])}:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        with self.k._transaction() as db:
            return db.execute("INSERT INTO comments (version, position, text, at, actor) VALUES (?, ?, ?, ?, ?)",
                              (version["id"], position, text.strip(), _now(), actor)).lastrowid

    def resolve(self, comment: int, *, actor: str, note: str = "") -> None:
        with self.k._transaction() as db:
            if db.execute("SELECT id FROM comments WHERE id = ?", (comment,)).fetchone() is None:
                raise KnowledgeError(f"no comment {comment}")
            try:
                db.execute("INSERT INTO comment_resolutions VALUES (?, ?, ?, ?)", (comment, note.strip(), _now(), actor))
            except Exception:
                raise KnowledgeError(f"comment {comment} is already resolved") from None

    def comments(self, slug: str, number: int | None = None) -> list[dict]:
        """Comments of a version (all versions without ``number``), with whether they are resolved."""
        article = self.article(slug)
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT c.*, v.number, r.at AS resolved FROM comments c JOIN article_versions v ON v.id = c.version "
                "LEFT JOIN comment_resolutions r ON r.comment = c.id WHERE v.article = ?"
                + (" AND v.number = ?" if number else "") + " ORDER BY c.id",
                (article["id"], number) if number else (article["id"],))]
        return rows

    def propose(self, slug: str, position: int, text: str, *, actor: str, model_run: int | None = None) -> int:
        """A proposed new wording (Markdown) of one passage of the latest version; nothing changes
        until a person adopts it."""
        version = self.version(slug)
        if version is None or position not in {p["position"] for p in self.passages(slug)}:
            raise KnowledgeError(f"article {slug} has no passage {position}")
        if model_run is not None:
            self.k.model_run(model_run)
        with self.k._transaction() as db:
            return db.execute("INSERT INTO text_proposals (version, position, text, origin, model_run, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?)", (version["id"], position, text.strip(),
                                                               "model" if model_run else "person", model_run, _now(),
                                                               actor)).lastrowid

    def decide(self, proposal: int, *, adopt: bool, actor: str) -> dict:
        """Adopt a proposal (a new version with the passage replaced; checked like any version) or
        reject it."""
        with self.k._db() as db:
            row = db.execute("SELECT p.*, v.number, a.slug, v.body FROM text_proposals p JOIN article_versions v "
                             "ON v.id = p.version JOIN articles a ON a.id = v.article WHERE p.id = ?",
                             (proposal,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no proposal {proposal}")
            if db.execute("SELECT 1 FROM proposal_decisions WHERE proposal = ?", (proposal,)).fetchone():
                raise KnowledgeError(f"proposal {proposal} is already decided")
        new_version = None
        if adopt:
            latest = self.version(row["slug"])
            if latest["number"] != row["number"]:
                raise KnowledgeError(f"the proposal is for version {row['number']}, the article is at version "
                                     f"{latest['number']}; propose again")
            if latest["protected"]:
                raise KnowledgeError(f"version {row['number']} repeats {latest['protected']}")
            passage = next(p for p in self.passages(row["slug"], row["number"]) if p["position"] == row["position"])
            body = row["body"][:passage["start"]] + row["text"] + row["body"][passage["end"]:]
            new_version = self.save(row["slug"], body, actor=actor, origin="proposal", tools=latest["tools"],
                                    source_name=f"proposal {proposal}")["id"]
        with self.k._transaction() as db:
            db.execute("INSERT INTO proposal_decisions VALUES (?, ?, ?, ?, ?)",
                       (proposal, "adopted" if adopt else "rejected", new_version, _now(), actor))
        return {"proposal": proposal, "decision": "adopted" if adopt else "rejected", "version": new_version}

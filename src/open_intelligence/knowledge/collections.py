"""Collections: a dossier or a book as an ordered list of immutable article versions (C2.3, ADR-078).

A collection holds no text. Each of its versions is an ordered list of references to article versions of the
same workspace, each with the SHA-256 of that article version. It never has more rights than its parts:

- **No second set of rules.** Whether a part may be approved, passed on or processed is asked from ``Articles``
  (``approval``, ``problems``, ``protection``) and ``Exporter`` (``preflight``, the final check, what an export
  is affected by), for exactly the article version the collection names. Shares, bases, blocks, deletions,
  source permissions and protection levels act on a collection through its parts, with no code of their own
  here.
- **A new article version changes nothing by itself.** A collection keeps naming the versions it was built
  from; their approvals keep holding or not on their own. Taking a newer version in is a new version of the
  collection and a new approval.
- **An approval is bound** to the collection version (kind, title, the parts in their order with their SHA-256)
  and to one purpose, and it needs every part to be approved for that same purpose, holding now.
- **Affected is computed at every read:** of the approval, of the preflight, and of every recorded export.
- **An export is written whole or not at all,** after the preflight of every part, with the checks repeated
  inside the transaction that records it.

The command line and the Redaktion are adapters over this class.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from open_intelligence.comparison import pages
from open_intelligence.core.foundation import digest
from open_intelligence.data import output
from open_intelligence.data.scope import PROTECTION_LEVELS
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge import erasure, flowtext, hash_rules, texts
from open_intelligence.knowledge.articles import (FLOW_NO_PART, HIDDEN, _SLUG, Articles, VersionConflict,
                                                  names_purpose,
                                                  field_obstacles, public_marks_obstacles)
from open_intelligence.knowledge.export import (ExportError, Exporter, _e, affected_by_deletion, folder_found,
                                               not_recorded, release, verify_files)
from open_intelligence.knowledge.store import COLLECTION_KINDS, KnowledgeError

FORMAT = "open-intelligence/collection-export/v1"
KIND_NAMES = {"dossier": "Dossier", "buch": "Buch"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _line(value: str, what: str, limit: int = 500) -> str:
    value = (value or "").strip()
    if not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise KnowledgeError(f"{what} is one line of at most {limit} characters")
    return value


TITLE = "the title of the collection"
TITLE_PLACEHOLDER = ("the title of a collection stands as [gesperrt] while it is hidden or cannot be checked now; "
                     "that is not stored as a title")


def _sha(kind: str, title: str, parts: list[dict]) -> str:
    """The SHA-256 a version of a collection is known by: kind, title and the parts in their order, each by
    the uid of its article, the number of the article version and that version's SHA-256."""
    return hash_rules.collection_version(kind, title, parts)


class Collections:
    """The collections of one scope, over its ``Articles`` (and the ``Exporter`` built on them)."""

    def __init__(self, articles: Articles):
        self.articles, self.k, self.exporter = articles, articles.k, Exporter(articles)

    # -- the fields beside the parts (Paket 9) ---------------------------------------------------

    def _field_obstacles(self, fields: dict, parts=(), *, texts=None) -> list[str]:
        """The one rule for fields beside the text (``articles.field_obstacles``) for the title and the purpose of a
        collection: typed by a person, so ``[[`` is refused too; against the hidden wordings (``texts``, else read
        only now) and the wording of the shares the article versions of ``parts`` cite or rest on."""
        return self.articles.field_obstacles(fields, self._part_passages(parts), texts=texts)

    def _part_passages(self, parts) -> list[dict]:
        """The stored passages of the article versions of ``parts`` (those still there): what their shares are read
        from (``Articles._shares_of``)."""
        passages = []
        for part in parts:
            try:
                raw = self.articles._raw_version(part["slug"], part["version"])
            except KnowledgeError:
                continue
            if raw is not None:
                passages += self.articles._raw_passages(raw)
        return passages

    def _stored_title(self, version: dict) -> str:
        """The title of a collection version as stored (``version`` gives it as it may be shown)."""
        with self.k._db() as db:
            return db.execute("SELECT title FROM collection_versions WHERE id = ?", (version["id"],)).fetchone()[0]

    def _refuse_fields(self, fields: dict, parts=(), prefix: str = "") -> None:
        found = self._field_obstacles(fields, parts, texts=self.articles._hidden_texts())
        if found:
            raise KnowledgeError(prefix + found[0])

    # -- collections and versions ---------------------------------------------------------------

    def create(self, slug: str, *, title: str, kind: str, actor: str) -> int:
        if not _SLUG.fullmatch(slug or ""):
            raise KnowledgeError("collection name: lowercase letters, digits and hyphens, at most 64 characters")
        if kind not in COLLECTION_KINDS:
            raise KnowledgeError(f"kind of a collection must be one of {', '.join(COLLECTION_KINDS)}")
        title = _line(title, "the title of a collection", 200)
        if title == HIDDEN:
            raise KnowledgeError(TITLE_PLACEHOLDER)
        self._refuse_fields({TITLE: title})
        with self.k._transaction() as db:
            if db.execute("SELECT 1 FROM collections WHERE slug = ?", (slug,)).fetchone():
                raise KnowledgeError(f"a collection {slug} already exists")
            return db.execute("INSERT INTO collections (slug, kind, title, created_at, created_by) VALUES (?, ?, ?, ?, ?)",
                              (slug, kind, title, _now(), _line(actor, "who creates the collection", 200))).lastrowid

    def collection(self, slug: str) -> dict:
        with self.k._db() as db:
            row = db.execute("SELECT * FROM collections WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no collection {slug} in {self.k.ctx.label}")
        return dict(row)

    def collections(self) -> list[dict]:
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM collections ORDER BY id")]
        for row in rows:
            latest = self.version(row["slug"])
            row["latest"] = {"number": latest["number"], "status": latest["status"], "parts": len(latest["parts"])} \
                if latest else None
            row["title"] = latest["title"] if latest else self.articles.shown_title(row["title"])
            if latest:
                # The recorded status is not the answer to „is it approved now“: whether the approvals of an
                # approved version hold is asked from ``approval`` (None for a version that is not approved).
                approval = self.approval(row["slug"], latest["number"]) if latest["status"] == "approved" else {}
                row["latest"]["holds"] = approval.get("holds")
                if approval.get("unasked"):     # only then: whether it holds cannot be told now
                    row["latest"]["unasked"] = approval["unasked"]
        return rows

    def version(self, slug: str, number: int | None = None) -> dict | None:
        """A version of a collection (the latest, or ``number``) as it may be shown: ``_version``, with the purpose
        of every status change ``[gesperrt]`` while it repeats hidden wording or cannot be checked now (Paket 9;
        ``approval`` lets such an approval lapse). The checks read ``_version``."""
        version = self._version(slug, number)
        if version is None or not any(e.get("purpose") for e in version["events"]):
            return version
        texts = self.articles._hidden_texts(record=False)
        purposes = {e["purpose"]: self.articles.shown_field(e["purpose"], texts)
                    for e in version["events"] if e.get("purpose")}

        def masked(event):
            return {**event, "purpose": purposes[event["purpose"]]} if event.get("purpose") else event
        return {**version, "events": [masked(e) for e in version["events"]],
                "approvals": [masked(a) for a in version["approvals"]],
                "lapsed_approvals": [masked(a) for a in version["lapsed_approvals"]]}

    def _version(self, slug: str, number: int | None = None) -> dict | None:
        """A version of a collection (the latest, or ``number``) with its parts as stored, its status
        (``draft``, ``approved``, ``withdrawn``) and its approvals since it last left the approved status (their
        purposes as stored: for the checks; ``version`` gives what may be shown)."""
        collection = self.collection(slug)
        with self.k._db() as db:
            sql = "SELECT * FROM collection_versions WHERE collection = ?" + (" AND number = ?" if number else "")
            row = db.execute(sql + " ORDER BY number DESC LIMIT 1",
                             (collection["id"], number) if number else (collection["id"],)).fetchone()
            if row is None:
                if number:
                    raise KnowledgeError(f"collection {slug} has no version {number}")
                return None
            version = dict(row)
            events = [dict(r) for r in db.execute("SELECT * FROM collection_events WHERE version = ? ORDER BY id",
                                                  (version["id"],))]
            for event in events:   # an erasure of the version or of the approval after it lapses the approval
                event["erased_by"] = erasure.erased_since(
                    db, [("collection_versions", version["uid"]), ("collection_events", event["uid"])], event["at"]) \
                    if event["status"] == "approved" else []
        for event in events:
            event["binding"] = json.loads(event["binding"] or "{}")
        version["parts"] = json.loads(version["parts"])
        texts = self.articles._hidden_texts(record=False)
        for part in version["parts"]:   # the title stored with a part as it may be shown now (read only, no record)
            part["title"] = self.articles.shown_title(part.get("title"), texts)
        # The collection's own title likewise (Paket 9): ``[gesperrt]`` while it repeats hidden wording; the checks
        # read the stored one (``_stored_title``).
        version["title"] = self.articles.shown_title(version["title"], texts)
        version["kind"], version["slug"] = collection["kind"], slug
        version["status"] = events[-1]["status"] if events else "draft"
        version["events"] = events
        approvals: list[dict] = []
        for event in events:
            approvals = approvals + [event] if event["status"] == "approved" else []
        # An approval lapsed by an erasure (K2, ADR-080 section 3) no longer counts; it is listed with its cause.
        version["approvals"] = [a for a in approvals if not a["erased_by"]]
        version["lapsed_approvals"] = [a for a in approvals if a["erased_by"]]
        return version

    def versions(self, slug: str) -> list[dict]:
        collection = self.collection(slug)
        with self.k._db() as db:
            numbers = [r[0] for r in db.execute("SELECT number FROM collection_versions WHERE collection = ? "
                                                "ORDER BY number", (collection["id"],))]
        return [self.version(slug, number) for number in numbers]

    def save(self, slug: str, parts, *, actor: str, title: str | None = None, basis: int | None = None) -> dict:
        """A new version of a collection: ``parts`` in their order, each ``(article slug, version number)``
        (``None``: the article's latest version now). Every part is an article version of this workspace that
        exists; an article appears at most once in a collection. Nothing is approved by saving. ``basis``: the
        version number the person saw (0: none yet); refused if the collection is at another."""
        collection = self.collection(slug)
        wanted = list(parts or [])
        if not wanted:
            raise KnowledgeError("a collection names at least one article version")
        listed, seen = [], set()
        for position, (article_slug, number) in enumerate(wanted, 1):
            article = self.articles.article(article_slug)
            if article["id"] in seen:
                raise KnowledgeError(f"part {position}: article {article_slug} is already in this collection; an "
                                     "article appears once in a collection")
            seen.add(article["id"])
            raw = self.articles._raw_version(article_slug, number)
            if raw is None:
                raise KnowledgeError(f"part {position}: article {article_slug} has no version")
            if flowtext.form_of(raw["parser"]):
                raise KnowledgeError(f"part {position}: {FLOW_NO_PART}")
            listed.append({"article_uid": article["uid"], "slug": article_slug, "version": raw["number"],
                           "version_uid": raw["uid"], "sha256": raw["sha256"], "title": raw["title"]})
        latest = self._version(slug)
        title = _line(title if title is not None else self._stored_title(latest) if latest else collection["title"],
                      "the title of a collection", 200)
        if title == HIDDEN:     # what the form shows in place of a title that is hidden or cannot be checked now
            raise KnowledgeError(TITLE_PLACEHOLDER)
        self._refuse_fields({TITLE: title}, listed)
        sha = _sha(collection["kind"], title, listed)
        with self.k._transaction() as db:
            now = db.execute("SELECT COALESCE(MAX(number), 0) FROM collection_versions WHERE collection = ?",
                             (collection["id"],)).fetchone()[0]
            if basis is not None and now != basis:
                raise VersionConflict(f"the change was made on version {basis or '–'}, the collection is now at "
                                      f"version {now}; look at it again")
            if latest is not None and now == latest["number"] and latest["sha256"] == sha:
                raise KnowledgeError("nothing changed: the collection already has these parts in this order")
            db.execute("INSERT INTO collection_versions (collection, number, title, parts, sha256, created_at, "
                       "created_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (collection["id"], now + 1, title, json.dumps(listed, sort_keys=True, ensure_ascii=False), sha,
                        _now(), _line(actor, "who saves the collection", 200)))
        return self.version(slug)

    # -- what stands in the way -----------------------------------------------------------------

    def _part_identity(self, part: dict) -> list[dict]:
        """Whether a part is still the article version that was taken in: there, the same version (uid) and
        the same text (SHA-256). Reads this database only."""
        try:
            raw = self.articles._raw_version(part["slug"], part["version"])
        except KnowledgeError as error:
            return [{"code": "part_missing", "problem": f"the article version is not there any more ({error})"}]
        if raw is None or raw["uid"] != part["version_uid"]:
            return [{"code": "part_missing", "problem": "the article version is not there any more"}]
        if raw["sha256"] != part["sha256"]:
            # e.g. a wording was deleted from it for legal reasons: it is no longer the text that was taken in
            return [{"code": "part_changed", "problem": "the article version is no longer the text that was "
                                                        "taken into the collection"}]
        return []

    def _part_read(self, part: dict) -> tuple[list[dict], dict | None]:
        """One reading of a part now: (what is wrong with its identity, its approval as ``Articles.approval``
        gives it for exactly this article version, with its problems). Asked once per part and call, whatever
        the number of purposes looked at."""
        identity = self._part_identity(part)
        return identity, None if identity else self.articles.approval(part["slug"], part["version"])

    @staticmethod
    def _part_state(part: dict, read: tuple, purpose: str | None, named: str | None = None) -> list[dict]:
        """The problems of one part for ``purpose`` (None: for no particular one), from one reading of it; a message
        names the purpose as ``named`` (default: as given; ``[gesperrt]`` for one that repeats hidden wording)."""
        identity, approval = read
        if identity:
            return identity
        found = []
        if approval["status"] != "approved":
            found.append({"code": "part_not_approved", "problem": f"the article version is {approval['status']}, "
                                                                  "not approved"})
        elif purpose is not None:
            granted = next((a for a in approval["approvals"] if a["purpose"] == purpose), None)
            if granted is None and approval["unasked"]:     # its purposes cannot be told now: an obstacle all the same
                found.append({"code": "part_unasked", "problem": f"the text {approval['unasked']}"})
            elif granted is None:
                found.append({"code": "part_other_purpose", "problem": "the article version is not approved for "
                              f"{named if named is not None else purpose!r} (approved for: "
                              f"{', '.join(repr(a['purpose']) for a in approval['approvals']) or 'nothing'})"})
            elif granted["version_sha256"] != part["sha256"]:
                found.append({"code": "part_changed", "problem": "the approval of the article version is for "
                                                                 "another text"})
        for problem in approval["problems"]:
            found.append({"code": "part_problem", "detail": problem,
                          "problem": f"passage {problem['position'] or '–'}: {problem['problem']}"})
        return found

    def _problems(self, version: dict, readings: list, purpose: str | None, named: str | None = None) -> list[dict]:
        found = []
        for position, (part, read) in enumerate(zip(version["parts"], readings), 1):
            found += [{"position": position, "article": part["slug"], "version": part["version"], **problem}
                      for problem in self._part_state(part, read, purpose, named)]
        return found

    def problems(self, slug: str, *, purpose: str | None = None, number: int | None = None) -> list[dict]:
        """What stands in the way of approving a version (for ``purpose``, if given), read now: per part
        ``{"position", "article", "version", "code", "problem"}``. Codes: ``part_missing``, ``part_changed``,
        ``part_not_approved``, ``part_other_purpose``, ``part_unasked`` (its approvals cannot be told now, the
        public area cannot be asked), ``part_problem`` (a problem of the article version
        itself, as ``Articles.problems`` reports it, in ``detail``), and ``no_version``."""
        version = self._version(slug, number)
        if version is None:
            return [{"position": 0, "article": None, "version": None, "code": "no_version",
                     "problem": "the collection has no version yet"}]
        # a purpose that repeats hidden wording (or cannot be checked now) is named ``[gesperrt]`` (Paket 9)
        named = HIDDEN if purpose and field_obstacles({"the purpose": purpose}, self.articles._hidden_texts(
            record=False), own=False) else None
        return self._problems(version, [self._part_read(part) for part in version["parts"]], purpose, named)

    def newer(self, slug: str, number: int | None = None) -> list[dict]:
        """The parts for which the article has a later version now. Information only: it changes nothing and
        invalidates nothing; taking a later version in is a new version of the collection."""
        version = self.version(slug, number)
        found = []
        for position, part in enumerate(version["parts"] if version else [], 1):
            try:
                latest = self.articles._raw_version(part["slug"])
            except KnowledgeError:
                continue
            if latest is not None and latest["number"] > part["version"]:
                found.append({"position": position, "article": part["slug"], "version": part["version"],
                              "latest": latest["number"], "latest_status": latest["status"]})
        return found

    def protection(self, slug: str, number: int | None = None) -> str | None:
        """The strictest protection level of the parts (each as ``Articles.protection`` gives it now); None
        if the collection has no version or any part has none, so nothing of it leaves."""
        version = self.version(slug, number)
        if version is None:
            return None
        levels = []
        for part in version["parts"]:
            try:
                level = self.articles.protection(part["slug"], part["version"])
            except KnowledgeError:
                return None
            if level not in PROTECTION_LEVELS:
                return None
            levels.append(level)
        return max(levels, key=PROTECTION_LEVELS.index)

    # -- approval -------------------------------------------------------------------------------

    def approval(self, slug: str, number: int | None = None) -> dict:
        """The approvals of a version (one per purpose) and whether each holds now: it is for this version's
        SHA-256, and every part is approved for the same purpose without a problem, read at this call."""
        version = self._version(slug, number)
        if version is None:
            raise KnowledgeError(f"collection {slug} has no version")
        approvals = []
        readings = [self._part_read(part) for part in version["parts"]] if version["approvals"] else []
        texts = self.articles._hidden_texts(record=False) if version["approvals"] else None
        for event in version["approvals"]:  # every part is read once, whatever the number of purposes
            # a purpose that repeats hidden wording now (or cannot be checked) lapses its approval, as for an
            # article (Paket 9, owner decision 7), and is given as ``[gesperrt]``, in its problems too
            lapsed = bool(field_obstacles({"the purpose": event["purpose"]}, texts, own=False))
            problems = self._problems(version, readings, event["purpose"], HIDDEN if lapsed else None)
            approvals.append({"purpose": HIDDEN if lapsed else event["purpose"],
                              "version_sha256": event["version_sha256"],
                              "at": event["at"], "actor": event["actor"], "uid": event["uid"],
                              "binding": event["binding"], "problems": problems,
                              "holds": version["status"] == "approved" and not problems and not lapsed
                              and event["version_sha256"] == version["sha256"]})
        holds = bool(approvals) and all(a["holds"] for a in approvals)
        # why it cannot be told now whether they hold, if the public area cannot be asked; None where a part ended them
        # whatever is hidden there (it is gone, changed, withdrawn or its own approval no longer holds)
        unasked = texts.unasked() if texts and version["status"] == "approved" and not holds and all(
            read and read["status"] == "approved" and (read["holds"] or read["unasked"]) for _, read in readings) else None
        return {"version": version["number"], "sha256": version["sha256"], "status": version["status"],
                "approvals": approvals, "holds": holds,
                "unasked": unasked}

    def _parts_now(self, version: dict, purpose: str) -> str | None:
        """The last check before an approval or an export of a collection is recorded, inside the write
        transaction (it reads only): every part is still the article version named, approved for ``purpose``
        with that text, and what its passage reviews rest on is unchanged (``Articles._changed_since``).
        Returns why not, or None."""
        for position, part in enumerate(version["parts"], 1):
            where = f"part {position} ({part['slug']}, version {part['version']})"
            try:
                raw = self.articles._raw_version(part["slug"], part["version"])
            except KnowledgeError:
                return f"{where}: the article version is not there any more"
            if raw is None or raw["uid"] != part["version_uid"] or raw["sha256"] != part["sha256"]:
                return f"{where}: the article version is no longer the text that was taken into the collection"
            if raw["status"] != "approved" or not any(
                    a["purpose"] == purpose and a["version_sha256"] == part["sha256"] for a in raw["approvals"]):
                return f"{where}: the article version is not approved for {purpose!r} now"
            changed = self.articles._changed_since(raw, self.articles._valid_reviews(raw, recorded=True))
            if changed:
                return f"{where}: {changed}"
        return None

    def approve(self, slug: str, *, purpose: str, actor: str, note: str = "", basis: int | None = None) -> dict:
        """Approve the latest version for ``purpose``. Needs every part to be approved for the same purpose,
        holding now. The approval is bound to the version's SHA-256 (kind, title, parts in their order with
        their SHA-256) and the purpose; a further approval of an approved version adds a purpose."""
        purpose = _line(purpose, "the purpose of an approval")
        version = self._version(slug)
        if version is None:
            raise KnowledgeError(f"collection {slug} has no version")
        if basis is not None and version["number"] != basis:
            raise VersionConflict(f"the change was made on version {basis}, the collection is now at version "
                                  f"{version['number']}; look at it again")
        if version["status"] == "withdrawn":
            raise KnowledgeError("a withdrawn version is not approved again; save a new version")
        if any(a["purpose"] == purpose for a in version["approvals"]):
            raise KnowledgeError(f"this version is already approved for {purpose!r}")
        if wanting := public_marks_obstacles(self.k.ctx, self.k.authority, TITLE):
            raise KnowledgeError(f"cannot approve: {wanting[0]}")
        self._refuse_fields({TITLE: self._stored_title(version), "the purpose": purpose}, version["parts"],
                            "cannot approve: ")
        problems = self.problems(slug, purpose=purpose)
        if problems:
            first = problems[0]
            raise KnowledgeError(f"cannot approve: {len(problems)} problems, e.g. part {first['position']} "
                                 f"({first['article']}): {first['problem']}")
        binding = {"parts": [{"article_uid": p["article_uid"], "slug": p["slug"], "version": p["version"],
                              "sha256": p["sha256"]} for p in version["parts"]]}
        with self.k._transaction() as db:
            self._unchanged(db, version)
            # Asked once more immediately before the approval is stored, under the write lock of this database.
            changed = self._parts_now(version, purpose)
            if changed:
                raise KnowledgeError(f"cannot approve: {changed}")
            db.execute("INSERT INTO collection_events (version, status, note, purpose, version_sha256, binding, at, "
                       "actor) VALUES (?, 'approved', ?, ?, ?, ?, ?, ?)",
                       (version["id"], (note or "").strip(), purpose, version["sha256"],
                        json.dumps(binding, sort_keys=True), _now(), _line(actor, "who approves", 200)))
        return self.version(slug)

    def withdraw(self, slug: str, *, note: str, actor: str, basis: int | None = None) -> dict:
        """Withdraw the latest version: its approvals end. Recorded with a note, never taken back. ``basis``:
        the version number the person saw; refused if the collection is at another, as for ``approve``, so a
        page left open never withdraws a version saved since."""
        note = _line(note, "the note of a withdrawal")
        version = self._version(slug)
        if version is None:
            raise KnowledgeError(f"collection {slug} has no version")
        if basis is not None and version["number"] != basis:
            raise VersionConflict(f"the change was made on version {basis}, the collection is now at version "
                                  f"{version['number']}; look at it again")
        if version["status"] == "withdrawn":
            raise KnowledgeError("this version is already withdrawn")
        with self.k._transaction() as db:
            self._unchanged(db, version)
            db.execute("INSERT INTO collection_events (version, status, note, version_sha256, at, actor) "
                       "VALUES (?, 'withdrawn', ?, ?, ?, ?)",
                       (version["id"], note, version["sha256"], _now(), _line(actor, "who withdraws", 200)))
        return self.version(slug)

    def _unchanged(self, db, version: dict) -> None:
        """Inside a write transaction: the version is still the latest and its status is the one that was read."""
        latest = db.execute("SELECT MAX(number) FROM collection_versions WHERE collection = ?",
                            (version["collection"],)).fetchone()[0]
        events = db.execute("SELECT COUNT(*) FROM collection_events WHERE version = ?", (version["id"],)).fetchone()[0]
        if latest != version["number"] or events != len(version["events"]):
            raise VersionConflict("the collection changed meanwhile; look at it again")

    # -- export ---------------------------------------------------------------------------------

    def preflight(self, slug: str, *, purpose: str, number: int | None = None, progress=None) -> dict:
        """Everything an export of a version needs, checked now: the collection's approval for ``purpose``, and
        for every part the full preflight of ``Exporter`` (approval, passage reviews, evidence verified again,
        claims, shares, bases, sources, protection level). ``obstacles`` lists what stands in the way."""
        version = self._version(slug, number)
        if version is None:
            raise KnowledgeError(f"collection {slug} has no version")
        # the title and the purpose go out on the index page and in the manifest (Paket 9): first, so no message
        # below repeats a purpose that repeats hidden wording
        obstacles = self._field_obstacles({TITLE: self._stored_title(version), "the purpose": purpose},
                                          version["parts"])
        named = HIDDEN if names_purpose(obstacles) else purpose
        granted = next((a for a in version["approvals"] if a["purpose"] == purpose), None)
        if version["status"] != "approved" or granted is None:
            obstacles.append(f"the collection version is not approved for {named!r}")
        elif granted["version_sha256"] != version["sha256"]:
            obstacles.append("the approval of the collection is for another version")
        parts = []
        for position, part in enumerate(version["parts"], 1):
            where = f"part {position} ({part['slug']}, version {part['version']})"
            if progress:
                progress("Teile prüfen", position, len(version["parts"]))
            identity = self._part_identity(part)
            if identity:  # not the article version that was taken in: nothing of it is checked or written
                obstacles += [f"{where}: {p['problem']}" for p in identity]
                continue
            # approval for this purpose, passage reviews, claims, shares, bases, sources, level: the article's own
            check = self.exporter.preflight(part["slug"], purpose=purpose, number=part["version"])
            obstacles += [f"{where}: {o}" for o in check["obstacles"]]
            parts.append({"position": position, "part": part, "check": check})
        return {"version": version, "approval": granted, "parts": parts, "obstacles": list(dict.fromkeys(obstacles))}

    def export(self, slug: str, out_dir: Path, *, purpose: str, actor: str, number: int | None = None,
               progress=None) -> dict:
        """The released export of an approved version for ``purpose``: every part as its own page, in the
        order of the collection, an index and one manifest. After the preflight of every part; any obstacle
        and nothing is written. Written into a hidden folder and moved into place only when complete and
        recorded, with the checks repeated inside the recording transaction: whole or not at all."""
        out_dir = Path(out_dir).resolve()
        if output.in_store(out_dir, self.k.ctx.root):     # also another spelling of the store (#207 Paket 13)
            raise KnowledgeError("the export folder must lie outside the store")
        if out_dir.exists() and (not out_dir.is_dir() or any(out_dir.iterdir())):
            raise KnowledgeError(f"{out_dir} exists and is not an empty folder")
        purpose = _line(purpose, "the purpose of an export")
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        # The staging comes first, before the preflight reads anything (E-3); a failure leaves neither a folder
        # nor a record.
        with output.staging(self.k.ctx) as stage:
            # every database it reads is whole, before anything is read (#207 Paket 12)
            stage.check_whole(also=knowledge_store.passing_on_marks)
            if wanting := public_marks_obstacles(self.k.ctx, self.k.authority, TITLE):
                raise ExportError(wanting)
            check = self.preflight(slug, purpose=purpose, number=number, progress=progress)
            if check["obstacles"]:
                raise ExportError(check["obstacles"])
            version, collection = check["version"], self.collection(slug)
            subject = self.output_subject(slug, version["number"], purpose=purpose)
            return self._write(stage, subject, out_dir, collection, version, check, purpose, actor)

    def output_subject(self, slug: str, number: int | None = None, *, purpose: str):
        """The subject for one version of a collection that is to leave this scope (ADR-079): every part as
        the article version the collection names, also where the article has newer ones."""
        from open_intelligence.knowledge import subjects
        return subjects.collection_version(self, slug, number, purpose)

    def _write(self, stage, subject, out_dir: Path, collection: dict, version: dict, check: dict, purpose: str,
               actor: str) -> dict:
        staging = stage.path
        pages.write_assets(staging)
        listed, described = [], []
        for item in check["parts"]:
            part, part_check = item["part"], item["check"]
            raw = part_check["version"]
            shown, _ = subject.part(item["position"]).shown()   # what is shown is what the decision checks
            name = f"{item['position']:02d}-{part['slug']}.html"
            (staging / name).write_text(self.exporter._page(raw, shown, part_check, preview=False), encoding="utf-8")
            listed.append(f'<li><a href="{_e(name)}">{_e(shown["title"] or part["title"])}</a> '
                          f'<span class="muted">(Fassung {part["version"]})</span></li>')
            described.append({"position": item["position"], "file": name,
                              **self.exporter._described(part["slug"], raw, part_check, purpose)})
        body = (f"<h1>{_e(version['title'])}</h1><p class=\"muted\">{_e(KIND_NAMES[collection['kind']])} · Fassung "
                f"{version['number']} · freigegeben für: {_e(purpose)}</p><ol>{''.join(listed)}</ol>"
                "<p class=\"muted\">Freigegebener Export einer Sammlung, keine Veröffentlichung. Jeder Teil ist "
                "eine unveränderliche, einzeln geprüfte und für diesen Zweck freigegebene Artikelfassung; das "
                "Manifest (manifest.json) nennt die Prüfsummen aller Teile, Dateien und Quellen.</p>")
        (staging / "index.html").write_text(pages._page(version["title"], body), encoding="utf-8")
        files = sorted(p for p in staging.rglob("*") if p.is_file())
        approval = check["approval"]
        manifest = {
            "format": FORMAT, "kind": "released export of a collection (not a publication)",
            "collection": {"slug": collection["slug"], "uid": collection["uid"], "kind": collection["kind"],
                           "title": version["title"]},
            "version": {"number": version["number"], "uid": version["uid"], "sha256": version["sha256"],
                        "created_at": version["created_at"]},
            "approval": {"purpose": purpose, "uid": approval["uid"], "at": approval["at"],
                         "version_sha256": approval["version_sha256"]},
            "preflight": {"result": "no obstacles", "checks": [
                "approval of the collection for this version and purpose",
                "every part is the article version named (SHA-256), approved for the same purpose, holding now",
                "the full export preflight of every part (see each part)"]},
            "parts": described,
            "files": [{"path": str(p.relative_to(staging)), "sha256": digest(p.read_bytes()), "bytes": p.stat().st_size}
                      for p in files],
            "exported_at": _now(), "exported_by": "recorded internally", "software": texts.software_version(),
            "limits": "A source reporting something is not proof that it is true; quotes are excerpts, no full texts."}
        text = json.dumps(manifest, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
        (staging / "manifest.json").write_text(text, encoding="utf-8")
        manifest_sha = digest(text.encode("utf-8"))
        stored_title = self._stored_title(version)
        try:
            # The locks of the release first, then the recording transaction (#192, 5.3; N5).
            with stage.locked(out_dir), self.k.pages_kept_until_commit(), self.k._transaction() as db:
                export_id = db.execute(
                    "INSERT INTO collection_exports (collection, version, purpose, out_dir, manifest_sha256, manifest, "
                    "at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (collection["id"], version["id"], purpose, str(out_dir), manifest_sha, text,
                     manifest["exported_at"], _line(actor, "who exports", 200))).lastrowid
                # The final release, under the write lock of this database: the collection's approval, every
                # part, and for every part what its own export checks last (protection level, shares, bases).
                events = db.execute("SELECT COUNT(*) FROM collection_events WHERE version = ?",
                                    (version["id"],)).fetchone()[0]
                if events != len(version["events"]):
                    raise ExportError(["the status of the collection changed meanwhile; look at it again"])
                # the title and the purpose, against the hidden wordings and the shares the parts cite or rest on,
                # read now (Paket 9); first, so no message below names a purpose that may not be shown
                fields = self._field_obstacles({TITLE: stored_title, "the purpose": purpose}, version["parts"])
                if fields:
                    raise ExportError(fields)
                changed = self._parts_now(version, purpose)
                if changed:
                    raise ExportError([changed])
                for item in check["parts"]:
                    try:
                        self.exporter._final_check(item["check"], item["part"]["slug"],
                                                   described[item["position"] - 1]["protection"])
                    except ExportError as error:
                        raise ExportError([f"part {item['position']} ({item['part']['slug']}): {o}"
                                           for o in error.obstacles]) from None
                release(stage, self.k.authority, subject, purpose, out_dir)  # decided now, then moved
        except BaseException as error:
            not_recorded(stage, error)   # not recorded: the writer takes back what it placed, or says where it lies
            raise
        return {"export": export_id, "out_dir": str(out_dir), "manifest_sha256": manifest_sha,
                "files": len(files) + 1, "version": version["number"], "purpose": purpose,
                "parts": len(described)}

    def exports(self, slug: str | None = None) -> list[dict]:
        """Recorded exports of collections with whether each still holds, read now. ``affected`` lists what
        changed (for the collection, and per part with its position); ``parts`` gives for every part whether
        it is affected and which of its passages. The files are checked against the manifest. Exported files
        that were handed on cannot be called back."""
        with self.k._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT e.*, c.slug, v.number FROM collection_exports e JOIN collections c ON c.id = e.collection "
                "JOIN collection_versions v ON v.id = e.version" + (" WHERE c.slug = ?" if slug else "")
                + " ORDER BY e.id", (slug,) if slug else ())]
            for row in rows:   # an export whose record a deletion erased (K2, ADR-080 section 3)
                row["erased_by"] = erasure.erased_since(db, [("collection_exports", row["uid"])], "")
        for row in rows:
            manifest = json.loads(row.pop("manifest"))
            affected, parts = ([affected_by_deletion(row["erased_by"])] if row["erased_by"] else []), []
            # The collection's own approval as recorded; what its parts are affected by is asked per part below.
            version = self._version(row["slug"], row["number"])
            granted = next((a for a in version["approvals"] if a["purpose"] == row["purpose"]), None)
            if granted is None or granted["version_sha256"] != manifest["version"]["sha256"] \
                    or version["status"] != "approved":
                affected.append("the approval of the collection for this purpose no longer holds")
            for part in manifest["parts"]:
                slug_, number = part["article"]["slug"], part["version"]["number"]
                try:
                    raw = self.articles._raw_version(slug_, number)
                    if raw is None or raw["sha256"] != part["version"]["sha256"]:
                        reasons, passages = ["the article version is no longer the text that was exported"], []
                    else:
                        reasons, passages = self.exporter._affected(part, slug_, number, row["purpose"])
                except KnowledgeError as error:
                    reasons, passages = [f"the article version is not there any more ({error})"], []
                parts.append({"position": part["position"], "article": slug_, "version": number,
                              "affected": reasons, "passages": passages})
                affected += [f"part {part['position']} ({slug_}, version {number}): {r}" for r in reasons]
            # a folder not found is not checked: neither "gilt" nor, for its files alone, "betroffen" (B-12)
            found = folder_found(row["out_dir"])
            if found:
                affected += verify_files(Path(row["out_dir"]), manifest, row["manifest_sha256"])
            else:
                row["folder_not_found"] = True
            row["affected"], row["parts"], row["holds"] = affected, parts, not affected and found
            # the purpose as it may be shown now (Paket 9): a purpose that repeats hidden wording ends the approval
            # of every part for it, so only an affected export is asked
            if affected:
                row["purpose"] = self.articles.shown_field(row["purpose"])
        return rows

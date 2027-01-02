"""Case database of one partition."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
import json
import re
import sqlite3
import subprocess
import unicodedata

from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data import addresses, sqlite_busy, sqlite_schema
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import deletion_lock, new_folders
from open_intelligence.documents import source_text

ROLES = ("source", "target", "hint")
# DIP procedure positions (Vorgangspositionen) whose document is a version of the bill, and
# what kind of version each is (structured DIP field, see comparison.VERSION_KINDS).
POSITION_KINDS = {"Gesetzentwurf": "gesetzentwurf", "Beschlussempfehlung und Bericht": "beschlussempfehlung",
                  "Unterrichtung über Gesetzesbeschluss des BT": "gesetzesbeschluss"}


class Method(StrEnum):
    """How a member came into a case (Fundweg)."""
    MANUAL = "manual"                            # case add
    IMPORTED = "imported"                        # case import of a comparison order
    DIP = "dip-procedure"                        # case collect: a document of the DIP procedure
    LOBBYREGISTER = "lobbyregister"              # case collect: a register entry or one of its statements
    DRAFT_BILL = "lobbyregister-draft-bill"      # case collect --draft-bill: named in a register entry
    HEARING = "bundestag-hearing"                # case hearing
    CONSULTATION = "ministry-consultation"       # case consultation


@dataclass(frozen=True)
class FoundBy:
    """The Fundweg of a member: its method and what the method recorded. ``fields`` holds everything
    else as stored (key, date, detail, kind and the fields of each source, e.g. register_number);
    it is stored as one JSON object together with the method, unchanged on reading. A member has one
    Fundweg for now; keeping several is a later requirement (docs/plan.md, "Spätere Anforderungen")."""
    method: Method
    fields: dict = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "method", Method(self.method))
        if "method" in self.fields:
            raise CaseError("the method of a Fundweg is not one of its fields")

    @classmethod
    def of(cls, method: Method | str, **fields) -> "FoundBy":
        return cls(Method(method), fields)

    @classmethod
    def from_json(cls, data: dict) -> "FoundBy":
        if not isinstance(data, dict) or not data.get("method"):
            raise CaseError("found_by needs a method")
        try:
            method = Method(data["method"])
        except ValueError:
            raise CaseError(f"unknown method of a Fundweg: {data['method']}") from None
        return cls(method, {k: v for k, v in data.items() if k != "method"})

    def as_json(self) -> dict:
        """The stored JSON object (keys sorted, as the case database stores it)."""
        return dict(sorted({"method": self.method.value, **self.fields}.items()))

    def with_(self, **fields) -> "FoundBy":
        return FoundBy(self.method, {**self.fields, **fields})

    def get(self, name: str, default=None):
        """A field the method recorded (not the method itself; use ``method``)."""
        if name == "method":
            raise KeyError("the method is FoundBy.method, not a field")
        return self.fields.get(name, default)

    @property
    def key(self) -> str:
        return self.fields.get("key") or ""

    @property
    def date(self) -> str | None:
        return self.fields.get("date")

    @property
    def detail(self) -> str:
        return self.fields.get("detail") or ""

    @property
    def kind(self) -> str | None:
        return self.fields.get("kind")


def version_kind(found_by: FoundBy) -> str | None:
    """The kind of a target, from how it was found: stated by a person (``kind``), a DIP
    procedure position, or a draft bill named in the Lobbyregister. None when unknown."""
    if found_by.kind:
        return found_by.kind
    if found_by.method is Method.DIP:
        return POSITION_KINDS.get(found_by.get("position"))
    if found_by.method is Method.DRAFT_BILL:
        return "referentenentwurf"
    return None
STATUSES = ("proposed", "confirmed")
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")

CASES_TABLE = """CREATE TABLE IF NOT EXISTS cases (
    name TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    question TEXT NOT NULL DEFAULT '',
    anchor TEXT NOT NULL DEFAULT '',
    min_tokens INTEGER,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL
)"""
MEMBERS_TABLE = """CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    sha256 TEXT NOT NULL,
    retrieval_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('source', 'target', 'hint')),
    label TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    found_by TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('proposed', 'confirmed')),
    added_at TEXT NOT NULL,
    added_by TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '',
    UNIQUE (case_name, sha256, pointer, role)
)"""
# A person's decisions on matches between versions (Zuordnung): two units of two versions,
# named by the version's SHA-256 and history.unit_key, are the same Vorschrift or not.
ASSIGNMENTS_TABLE = """CREATE TABLE IF NOT EXISTS assignments (
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    earlier_sha256 TEXT NOT NULL,
    earlier_unit TEXT NOT NULL,
    later_sha256 TEXT NOT NULL,
    later_unit TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('same', 'different')),
    decided_at TEXT NOT NULL,
    decided_by TEXT NOT NULL,
    PRIMARY KEY (case_name, earlier_sha256, earlier_unit, later_sha256, later_unit)
)"""
# Packages given to a recipient (ADR-046): who released what to whom for which purpose; the
# release note itself (with the SHA-256 of every document and file) is kept as JSON.
RELEASES_TABLE = """CREATE TABLE IF NOT EXISTS releases (
    id INTEGER PRIMARY KEY,
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    recipient TEXT NOT NULL,
    purpose TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    note TEXT NOT NULL
)"""
# Searches run while collecting a case: what was asked of which source, how many hits the
# source reported and how many were looked at, so a coverage overview can name its basis.
SEARCHES_TABLE = """CREATE TABLE IF NOT EXISTS searches (
    id INTEGER PRIMARY KEY,
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    at TEXT NOT NULL,
    source TEXT NOT NULL,
    query TEXT NOT NULL,
    found INTEGER,
    taken INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL
)"""
# A person's review of proposed members, usually a whole Regelungsvorhaben at once: confirmed
# (compared) or rejected (about something else). The latest row per member counts; a member
# without a row is open.
REVIEWS_TABLE = """CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY,
    case_name TEXT NOT NULL REFERENCES cases(name) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
    decision TEXT NOT NULL CHECK (decision IN ('confirmed', 'rejected')),
    project TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    decided_at TEXT NOT NULL,
    decided_by TEXT NOT NULL
)"""
REVIEW_DECISIONS = ("confirmed", "rejected")


def member_state(member, review: dict | None) -> str:
    """A member as a person sees it: ``confirmed`` (compared), ``rejected`` (its latest review is a
    rejection; not compared) or ``proposed`` (no decision yet). The one rule for ``case show``, the
    Redaktion and the bulk confirmation (``CaseStore.confirm``)."""
    if review and review.get("decision") == "rejected":
        return "rejected"
    return "confirmed" if member.status == "confirmed" else "proposed"


# Collections before reviews by project marked topic candidates in their label; a compared
# document is named without it.
CANDIDATE_SUFFIX = " – Kandidat (Themenbegriff), zu bestätigen"
# The note left when a member is removed from a case (C1.3): which original in which role, why, who and when.
# The member row itself goes, so the same original may become a member again; nothing of its label is kept.
REASON_DELETED = "[gelöscht]"
REMOVALS_TABLE = """CREATE TABLE IF NOT EXISTS member_removals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_name TEXT NOT NULL,
    member_id INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    retrieval_id TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL,
    method TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    removed_at TEXT NOT NULL,
    removed_by TEXT NOT NULL
)"""
# What is left of a deleted case (C1.3): its name, when, and the highest claim and relationship id the knowledge
# layer had then. Whatever names the case up to these ids belonged to the deleted case, not to a later one of the
# same name (``KnowledgeStore._case_presence``). No content. ``finished`` (version 9) is 0 from the moment the case
# is gone until its relationships in the knowledge layer are ended too (``CaseStore.delete``).
DELETIONS_TABLE = """CREATE TABLE IF NOT EXISTS case_deletions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    deleted_at TEXT NOT NULL,
    deleted_by TEXT NOT NULL,
    last_claim INTEGER NOT NULL,
    last_link INTEGER NOT NULL,
    finished INTEGER NOT NULL DEFAULT 1 CHECK (finished IN (0, 1))
)"""
DELETIONS_TABLE_V8 = DELETIONS_TABLE.replace(
    ",\n    finished INTEGER NOT NULL DEFAULT 1 CHECK (finished IN (0, 1))", "")
SCHEMA = (f"{CASES_TABLE};\n{MEMBERS_TABLE};\n{ASSIGNMENTS_TABLE};\n{RELEASES_TABLE};\n{SEARCHES_TABLE};\n"
          f"{REVIEWS_TABLE};\n{REMOVALS_TABLE};\n{DELETIONS_TABLE};\nPRAGMA user_version = 9;\n")
DECISIONS = ("same", "different")
_V1_COLUMNS = ("id, case_name, sha256, retrieval_id, role, label, note, link, found_by, status, "
               "added_at, added_by")


def _deletions_gain_their_state(db) -> None:
    """Version 8 to 9: ``case_deletions`` gains ``finished``; every deletion recorded so far was complete. The
    column is added only where it is missing, as the tables are created only where they are missing."""
    if "finished" not in {row[1] for row in db.execute("PRAGMA table_info(case_deletions)")}:
        db.execute("ALTER TABLE case_deletions ADD COLUMN finished INTEGER NOT NULL DEFAULT 1 "
                   "CHECK (finished IN (0, 1))")
    db.execute("PRAGMA user_version = 9")


# One script per schema version, run by ``data.sqlite_schema.upgrade`` in one write transaction that reads the version
# again once it holds the write lock (#169): no step runs twice when several openers come at once, and a
# database several versions behind is brought up to date completely or not at all.
MIGRATIONS = {
    0: SCHEMA,
    # Version 1 had no ``pointer`` and allowed one member per original and role. The members table is
    # rebuilt; ids and every value are kept.
    1: f"""ALTER TABLE members RENAME TO members_v1;
{MEMBERS_TABLE};
INSERT INTO members ({_V1_COLUMNS}) SELECT {_V1_COLUMNS} FROM members_v1;
DROP TABLE members_v1;
PRAGMA user_version = 2;
""",
    2: f"{ASSIGNMENTS_TABLE};\nPRAGMA user_version = 3;\n",  # decisions on matches
    3: f"{RELEASES_TABLE};\nPRAGMA user_version = 4;\n",     # releases (packages given to a recipient)
    4: f"{SEARCHES_TABLE};\nPRAGMA user_version = 5;\n",     # searches run while collecting
    5: f"{REVIEWS_TABLE};\nPRAGMA user_version = 6;\n",      # reviews
    6: f"{REMOVALS_TABLE};\nPRAGMA user_version = 7;\n",    # notes of removed members (C1.3)
    # what is left of deleted cases (C1.3); version 8 had the table without ``finished``
    7: f"{DELETIONS_TABLE_V8};\nPRAGMA user_version = 8;\n",
    8: _deletions_gain_their_state,
}
SCHEMA_VERSION = 9


class CaseError(ValueError):
    pass


# What ``CaseStore.correct`` corrects, per thing corrected; every field is one line, at most ``CORRECTED_LENGTH``
# characters (the question at most ``QUESTION_LENGTH``), and only the note may be emptied.
def _typed_obstacles(ctx, authority, fields: dict, *, own=True) -> list[str]:
    """``articles.plain_field_obstacles`` for fields of a case, read with a reading made for this check only, as for
    the report of a package (``package._report_obstacles``)."""
    from open_intelligence.knowledge.articles import plain_field_obstacles   # it imports this module
    return plain_field_obstacles(ctx, _reader(authority), fields, own=own)


def _reader(authority):
    """The authority of a check only: the same person, reading and naming, nothing else."""
    from open_intelligence import cli_common
    from open_intelligence.knowledge.store import READ_OPERATIONS
    return cli_common.operator_authority(authority.actor, set(READ_OPERATIONS) | {Operation.REFERENCE})


def link_forms(link: str) -> str:
    """A member's link as the one rule of typed fields reads it (Paket 10, finding B1 of stage A): as written, then
    percent- and plus-decoded (``%20``, ``+``), then with ``-`` and ``_`` read as spaces (the words of an address such
    as ``/die-aufsicht-hat-…``), one form per line. A form only adds what wording may be found; nothing is stored."""
    from urllib.parse import unquote_plus
    if not (link or "").strip():
        return link
    decoded = unquote_plus(link)
    forms = [link, decoded, decoded.replace("-", " ").replace("_", " ")]
    return "\n".join(dict.fromkeys(forms))


def read_forms(name: str) -> tuple[str, ...]:
    """The forms in which a file name or an address inside a text is read, the written one first: as ``link_forms``,
    one by one (a decoded address may hold a line break itself), and with ``_`` alone read as a space. The limit: a
    wording that holds a hyphen itself is not found where every space became a hyphen too."""
    from urllib.parse import unquote_plus
    decoded = unquote_plus(name)
    return tuple(dict.fromkeys([name, decoded, decoded.replace("_", " "),
                                decoded.replace("-", " ").replace("_", " ")]))


CORRECTABLE = {"case": ("title", "question"), "member": ("label", "note"), "search": ("query", "note")}
CORRECTED_LENGTH, QUESTION_LENGTH = 500, 2000


def _corrected(key: str, value: str) -> str:
    """``value`` of field ``key`` as ``CaseStore.correct`` stores it, or ``CaseError`` naming the field."""
    if not isinstance(value, str):
        raise CaseError(f"--{key} must be text")
    value = value.strip()
    if not value and key not in ("note", "question"):
        raise CaseError(f"--{key} cannot be empty")
    # one line: no control character (Unicode Cc: C0, DEL, C1 with NEL) and no line or paragraph separator, so no
    # character at which ``str.splitlines`` breaks a line
    if any(unicodedata.category(c) == "Cc" or c in "\u2028\u2029" for c in value) \
            or len(value) > (QUESTION_LENGTH if key == "question" else CORRECTED_LENGTH):
        raise CaseError(f"--{key} is one line of at most "
                        f"{QUESTION_LENGTH if key == 'question' else CORRECTED_LENGTH} characters")
    return value


# SQLite's message when an insert hits UNIQUE (case_name, sha256, pointer, role) of the members table.
_UNIQUE_MEMBER = "UNIQUE constraint failed: members.case_name, members.sha256, members.pointer, members.role"


class AlreadyMember(CaseError):
    """The original (or text field) is already a member of the case in this role, as ``member``."""

    def __init__(self, message: str, member: "Member"):
        super().__init__(message)
        self.member = member


class NotReadableHere(CaseError):
    """The original may not be read in this scope now (``state``: blocked in the knowledge layer, withdrawn, or a
    copy's rules refuse), so it is not added to a case. A refusal of this one original, not of the run: a collection
    reports it as a problem of this document and goes on with the rest. The message names nothing of the original:
    no title or label, no SHA-256 or part of it (Paket 8); ``sha256`` stays on the error for the caller's count."""

    def __init__(self, sha256: str, state: str):
        super().__init__(f"an original may not be read here now ({state}); it is not added to a case")
        self.sha256, self.state = sha256, state


@dataclass(frozen=True)
class Member:
    id: int
    sha256: str
    retrieval_id: str
    role: str
    label: str
    note: str
    link: str
    found_by: FoundBy
    status: str
    added_at: str
    added_by: str
    pointer: str = ""

    def as_dict(self) -> dict:
        return dict(self.__dict__) | {"found_by": self.found_by.as_json()}

    @property
    def recht(self) -> dict | None:
        """What is recorded of a member that holds earlier law (``cases.prior_law``), else None."""
        return self.found_by.get("recht") if self.role == "hint" else None

    @property
    def shown_role(self) -> str:
        return "recht" if self.recht else self.role


# What a member says about its original: free text a person or a source gave it (label, note, link, the details of
# its Fundweg) and the identifiers of the original (SHA-256, retrieval id, text field). None of it is shown while the
# original may not be shown here now; it stays stored (Paket 8).
NAMING_FIELDS = ("label", "note", "link", "sha256", "retrieval_id", "pointer")
# The marker shown in place of the label: blocked, withdrawn or deleted; or not checkable now (only for now).
HIDDEN_MARK, UNCHECKABLE_MARK = "[gesperrt]", "[derzeit nicht prüfbar]"


def mark_for(state: str) -> str:
    """What stands in place of what names an original whose ``ScopeContext.show_state`` is ``state`` (not ``ok``):
    the one rule for members (``ShownMember``, ``Unreadable``) and removal notes (``CaseStore.removals``)."""
    return UNCHECKABLE_MARK if state == "unavailable" else HIDDEN_MARK


# How a released package (``CaseStore.released``) names a document that may not be shown here now: by its key and
# this state word, nothing else (Paket 8). A newer stored version of a shown document is only a notice.
RELEASE_STATES = {"blocked": "gesperrt", "withdrawn": "entzogen", "unavailable": "derzeit nicht prüfbar"}
NEWER_NOTICE = "die Quelle hat eine neuere gespeicherte Fassung; das Paket enthält die bisherige"
# Said with every list of released packages: their folder is not recorded, so its files are not checked.
FILES_NOT_CHECKED = "Dateien im Paketordner werden nicht geprüft"
# A package names every member of its case on its coverage page (a hint from a register by its name and link), not
# only the compared documents S…/T…: how ``released`` names those of them that may not be shown here now, or that the
# decision would refuse now – by their number, never by a label or SHA-256 – and what it says of a release recorded
# before these members were recorded with it (Paket 10, review of Teil C).
OTHER_MEMBERS = "weitere Dokumente des Falls im Paket (Abdeckungsseite)"
OTHER_MEMBERS_UNRECORDED = ("die weiteren Dokumente des Falls im Paket (Abdeckungsseite) sind mit diesem Nachweis "
                            "nicht aufgezeichnet und werden nicht geprüft")


# What a listing made of a case's members says about the rows it leaves out (coverage, hearing and consultation
# matches, Regelungsvorhaben): their number and why, nothing of them. Per kind of row: its noun and how it names the
# document.
LEFT_OUT = {"rows": ("Zeile(n)", "sie nennen ein Dokument"),
            "projects": ("Regelungsvorhaben", "es beruht auf einem Dokument")}


def left_out_note(count: int, what: str) -> str:
    """The note on ``count`` rows of kind ``what`` (``LEFT_OUT``) that a listing leaves out; empty when none."""
    noun, names = LEFT_OUT[what]
    return (f"{count} {noun} nicht gezeigt: {names}, das hier zurzeit nicht gezeigt werden darf (gesperrt, entzogen "
            "oder derzeit nicht prüfbar)") if count else ""


@dataclass(frozen=True)
class ShownMember:
    """A member as it may be shown here now (``CaseStore.members_shown``). ``member`` is the stored row, for
    numbering and lookups by the caller (S1, T1 … stay where they are); what is printed comes from ``as_dict``
    and the properties here. ``state`` is ``ScopeContext.show_state`` of its original."""
    member: Member
    state: str

    @property
    def hidden(self) -> bool:
        return self.state != "ok"

    @property
    def uncheckable(self) -> bool:
        return self.state == "unavailable"

    @property
    def mark(self) -> str:
        """What stands in place of the label of a hidden member."""
        return mark_for(self.state)

    def as_dict(self) -> dict:
        """The member's fields; for a hidden member its ``NAMING_FIELDS`` are None, its Fundweg is its method
        only, and ``hidden`` and ``uncheckable`` are set (a shown member has neither key, so its output is as
        it was)."""
        shown = self.member.as_dict()
        if self.hidden:
            shown |= {name: None for name in NAMING_FIELDS}
            shown |= {"found_by": {"method": self.member.found_by.method.value}, "hidden": True,
                      "uncheckable": self.uncheckable}
        return shown


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Unreadable(CaseError):
    """The original (or text field) of a member cannot be read: not found in a readable partition,
    refused by the operator or the source conditions, damaged, or without text."""

    def __init__(self, member: "Member", reason: str, *, state: str = "ok"):
        # ``state``: ``ScopeContext.show_state`` of the original. While it may not be shown here now, the message
        # names the member by its number and the reason by that state alone: no label, no SHA-256, nothing a
        # store said about it (Paket 8)
        if state != "ok":
            reason, label = f"may not be read here now ({state})", mark_for(state)
        else:
            label = member.label[:60]
        super().__init__(f"member {member.id} ({label}): {reason}")
        self.member, self.reason = member, reason


class CaseStore:
    """Cases of one scope context; members must be originals that context may read.

    Most methods are one statement on the case database and return its rows; that thin layer is
    deliberate (a wrapper with nothing to hide would only move the SQL). What is more than a row is
    here: the comparison order of a case (``order``) and reading a member's original (``content``,
    ``text``), always through the original store, so its authority and source conditions are checked
    on every read and nothing read is kept."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.path = ctx.directory / "cases.sqlite3"

    @staticmethod
    def typed_label(member: Member) -> bool:
        """Whether a person typed the label of ``member`` (Paket 9, owner decision of 19.12.2026): the one
        definition, for the rules of typed fields (``field_obstacles``: no ``[[``; ``marks.labels_by_a_person``)
        and for naming who gave a label. A person typed it when the member came in by hand (``case add``, the
        Redaktion's upload and its „Dem Fall zuordnen“: ``Method.MANUAL``) or from a comparison order a person
        wrote (``case import``: ``Method.IMPORTED``), or when a person corrected it (``case correct`` marks it,
        ``found_by["label_origin"] == "person"``). A label a connector gave (DIP, Lobbyregister, hearing,
        consultation) and nobody corrected is a source's."""
        return member.found_by.method in (Method.MANUAL, Method.IMPORTED) \
            or member.found_by.get("label_origin") == "person"

    @contextmanager
    def _db(self, *, create: bool = False):
        if not self.path.exists() and not create:
            raise CaseError(f"no cases in {self.ctx.label}")
        for folder in new_folders(self.path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            # Deleted text is overwritten in the database file itself; whether SQLite does that by default
            # depends on how it was built (B-11, ADR-080 section 5), so it is always set.
            db.execute("PRAGMA secure_delete=ON")
            sqlite_schema.upgrade(db, SCHEMA_VERSION, MIGRATIONS, unknown=lambda version: CaseError(
                f"{self.path} has an unknown schema version {version}"))
            yield db
        finally:
            db.close()

    def create(self, name: str, *, title: str, actor: str, question: str = "", anchor: str = "",
               min_tokens: int | None = None) -> dict:
        if not _NAME.fullmatch(name or ""):
            raise CaseError("case name: lowercase letters, digits and hyphens, at most 64 characters")
        if not title.strip():
            raise CaseError("a case needs a title")
        with self._db(create=True) as db:
            if db.execute("SELECT 1 FROM case_deletions WHERE name = ? AND finished = 0", (name,)).fetchone():
                # the name is not taken again over a deletion that stopped half way: its repetition must stay
                # the deletion of that case, never of a new one
                raise CaseError(f"the deletion of an earlier case {name} is not finished; repeat it first "
                                f"(case delete {name})")
            try:
                db.execute("INSERT INTO cases VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (name, title.strip(), question.strip(), anchor.strip(), min_tokens, _now(), actor))
            except sqlite3.IntegrityError:
                raise CaseError(f"case {name} already exists in {self.ctx.label}") from None
        return self.get(name)

    def incarnation(self, name: str) -> int:
        """Which case of this name exists now: the number of deletions of a case of the name recorded so far
        (``case_deletions``). A case that is deleted and created again has another number, also within one
        second. Raises ``CaseError`` if no case of the name exists."""
        self.get(name)
        with self._db() as db:
            return db.execute("SELECT count(*) FROM case_deletions WHERE name = ?", (name,)).fetchone()[0]

    def same_incarnation(self, name: str, seen: int) -> None:
        """Under the deletion lock: refuse unless the case of this name is still the one an operation looked
        at when it began (``seen``, from ``incarnation``). What was prepared for a case is never stored for a
        later case of the same name."""
        if self.incarnation(name) != seen:
            raise CaseError(f"case {name} was deleted and created again meanwhile; nothing is stored")

    def get(self, name: str) -> dict:
        with self._db() as db:
            row = db.execute("SELECT * FROM cases WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise CaseError(f"no case {name} in {self.ctx.label}")
        return dict(row)

    def list(self) -> list[dict]:
        if not self.path.exists():
            return []
        with self._db() as db:
            cases = [dict(row) for row in db.execute("SELECT * FROM cases ORDER BY created_at, name")]
            for case in cases:
                case["members"] = {role: count for role, count in db.execute(
                    "SELECT role, COUNT(*) FROM members WHERE case_name = ? GROUP BY role", (case["name"],))}
        return cases

    def members(self, name: str) -> list[Member]:
        self.get(name)
        with self._db() as db:
            rows = db.execute("SELECT * FROM members WHERE case_name = ? ORDER BY id", (name,)).fetchall()
        return [Member(r["id"], r["sha256"], r["retrieval_id"], r["role"], r["label"], r["note"], r["link"],
                       FoundBy.from_json(json.loads(r["found_by"])), r["status"], r["added_at"], r["added_by"], r["pointer"])
                for r in rows]

    def member_originals(self) -> set[str]:
        """The SHA-256 of every original that is a member of a case here."""
        if not self.path.exists():
            return set()
        with self._db() as db:
            return {row[0] for row in db.execute("SELECT DISTINCT sha256 FROM members")}

    def linked(self) -> list[tuple[str, str, str]]:
        """(web address, SHA-256, field) of every member of a case here that has an address, whatever was decided on
        it."""
        if not self.path.exists():
            return []
        with self._db() as db:
            return [tuple(row) for row in db.execute("SELECT DISTINCT link, sha256, pointer FROM members WHERE link != ''")]

    def prior_law(self) -> dict[str, dict]:
        """Per SHA-256 what is recorded of the originals a case here holds as earlier law (``Member.recht``)."""
        if not self.path.exists():
            return {}
        with self._db() as db:
            rows = [(row[0], json.loads(row[1]).get("recht")) for row in db.execute(
                "SELECT sha256, found_by FROM members WHERE role = 'hint' AND found_by LIKE '%\"recht\"%' ORDER BY id DESC")]
        return {sha256: recht for sha256, recht in rows if recht}

    def prior_law_counts(self) -> dict[str, int]:
        """Per case how many of its hints hold earlier law (``Member.recht``); a case without any is not named."""
        if not self.path.exists():
            return {}
        with self._db() as db:
            return dict(db.execute("SELECT case_name, COUNT(*) FROM members WHERE role = 'hint' "
                                   "AND json_extract(found_by, '$.recht') IS NOT NULL GROUP BY case_name").fetchall())

    def sent_days(self) -> list[tuple[str, str, str]]:
        """(SHA-256, field, day) of every paper of the register of lobbyists that a case here got from a
        register entry: the day the entry says it was sent."""
        if not self.path.exists():
            return []
        with self._db() as db:
            rows = [(tuple(row)[:2], FoundBy.from_json(json.loads(row[2]))) for row in db.execute(
                "SELECT sha256, pointer, found_by FROM members WHERE found_by LIKE '%lobbyregister-statement:%'")]
        return [(*place, found.date) for place, found in rows
                if found.date and (found.fields.get("key") or "").startswith("lobbyregister-statement:")]

    def public_originals(self, *, authority) -> dict[str, list]:
        """Per SHA-256 the public area's copies of the originals of this workspace's cases that the workspace does not
        store itself: what its connectors fetched (``cases.destination``). None for the public area's own cases."""
        if not self.ctx.is_private or not (members := self.member_originals()):
            return {}
        own, public = self.ctx.readable()
        held = own.copies_of(members, authority=authority) if own.exists() else {}
        return public.copies_of(members - held.keys(), authority=authority) if public.exists() else {}

    def not_shown(self, sha256s, *, authority) -> set[str]:
        """Which of these originals may not be shown here now (``ScopeContext.show_states``: blocked in the
        knowledge layer, withdrawn, or not checkable at the moment), asked once for all of them. The one rule for
        the outputs made of a case's members (coverage, Regelungsvorhaben, hearing matches, the order): they
        compute as before and leave out the finished rows that name such an original, or refuse; what is stored
        stays (owner decision 6, #207 Paket 8)."""
        states = self.show_states(sha256s, authority)
        return {sha256 for sha256, state in states.items() if state != "ok"}

    def content(self, member: Member, *, authority) -> bytes:
        """The stored original of ``member`` (the whole file, also for a member that is a text field)."""
        return self._read(member, authority)[1]

    def text(self, member: Member, *, authority) -> str:
        """The text of ``member``: the field its JSON pointer names, else the text of the original."""
        retrieval, content = self._read(member, authority)
        try:
            return source_text.text_of(retrieval, content, member.pointer or None)[0]
        except (source_text.OriginalError, ValueError, OSError, subprocess.TimeoutExpired) as error:
            # no text at the pointer, no text layer, or pdftotext refused by the system or out of time
            raise Unreadable(member, f"no text: {error}") from None

    def _read(self, member: Member, authority):
        try:
            # through a partition in which every copy of the bytes permits reading (the knowledge layer's rule)
            return source_text.read_permitted(self.ctx, authority, member.sha256)
        except (source_text.OriginalError, StoreError) as error:
            raise Unreadable(member, str(error), state=self._show_state(member.sha256, authority)) from None
        except OSError as error:
            raise Unreadable(member, f"cannot be read ({error.__class__.__name__})",
                             state=self._show_state(member.sha256, authority)) from None

    def _show_state(self, sha256: str, authority) -> str:
        return self.ctx.show_state(sha256, (Operation.READ,), authority=authority)

    def show_states(self, digests, authority) -> dict[str, str]:
        """``ScopeContext.show_states`` of these originals for reading: the one rule by which the members and the
        removal notes of a case are shown, asked once per SHA-256. Its cost grows with the members of the case, not
        the holdings."""
        return self.ctx.show_states(digests, (Operation.READ,), authority=authority)

    def members_shown(self, name: str, *, authority, members: list[Member] | None = None) -> list[ShownMember]:
        """The members of case ``name`` (or ``members``) as they may be shown here now, in their order: a member
        whose original may not be shown here now (blocked in the knowledge layer, withdrawn or deleted, or not
        checkable now) keeps its row, number, role and status, but names nothing of its original
        (``ShownMember``). The one rule for the case page, the document pickers and ``case show``; ``members``
        stays the stored rows, for the order of a case, collecting and deleting, which must see every member."""
        listed = self.members(name) if members is None else members
        states = self.show_states((m.sha256 for m in listed), authority)
        return [ShownMember(m, states[m.sha256]) for m in listed]

    def has(self, name: str, key: str) -> bool:
        """Whether a member was already added under this ``found_by["key"]`` (e.g. a
        register statement number), so a repeated collection does not add it again."""
        return any(m.found_by.key == key for m in self.members(name))

    def check_readable(self, sha256: str, authority) -> list:
        """The one rule whether an original may become (or be found again as) a member here now: it may be shown
        in this scope (``ScopeContext.show_state``: not blocked in the knowledge layer, not withdrawn, still
        stored) and a partition holds it in which every copy permits reading. Returns those copies
        (``permitted_copies``). Raises ``NotReadableHere`` (blocked, withdrawn, a copy's rules refuse) and
        ``CaseError`` when the answer is open (``unavailable``): nothing is decided on it, the run stops.
        ``add`` calls it under the deletion lock; a collection calls it for every stored part it proposes,
        also for one that is a member already (``Intake.propose``)."""
        state = self.ctx.show_state(sha256, (Operation.READ,), authority=authority)
        if state == "unavailable":  # the answer is open: nothing is decided on it, the run stops
            # names nothing of the original (Paket 8): the caller knows which one it asked for
            raise CaseError("an original cannot be checked now; try again later")
        if state != "ok":
            raise NotReadableHere(sha256, state)
        try:
            return self.ctx.permitted_copies(sha256, (Operation.READ,), authority=authority)
        except StoreError as error:
            raise NotReadableHere(sha256, error.code) from None

    def add(self, name: str, digest: str, *, role: str, label: str, authority, actor: str,
            found_by: FoundBy, status: str = "confirmed", note: str = "", link: str = "", pointer: str = "",
            incarnation: int | None = None) -> Member:
        """Add a stored original; ``digest`` may be a prefix of its SHA-256 (at least 12 characters).
        ``pointer`` names a text field inside a JSON original (e.g. one statement of a register entry).
        ``incarnation``: the case as the caller first saw it; a later case of the name gets nothing."""
        if role not in ROLES:
            raise CaseError(f"role must be one of {', '.join(ROLES)}")
        if status not in STATUSES:
            raise CaseError(f"status must be one of {', '.join(STATUSES)}")
        if not label.strip():
            raise CaseError("a member needs a label")
        if link and not link.startswith(("https://", "http://")):
            raise CaseError("link must be an http(s) URL")
        if not isinstance(found_by, FoundBy):
            raise CaseError("found_by must be a FoundBy")
        if found_by.kind is not None:
            if role != "target":
                raise CaseError("a kind (Fassungsart) is only for a target")
            if found_by.kind not in comparison.VERSION_KINDS:
                raise CaseError(f"kind must be one of {', '.join(comparison.VERSION_KINDS)}")
        if pointer and (not pointer.startswith("/") or len(pointer) > 300):
            raise CaseError("pointer must be a JSON pointer such as /statements/statements/0/text/text")
        seen = self.incarnation(name) if incarnation is None else incarnation
        # The rule of every reader, here for every entry point (command line, collection, Redaktion): an
        # original becomes a member only while it may be shown in this scope now (not blocked in the knowledge
        # layer, still stored, every copy permits reading). The deletion lock is held from this check to the
        # commit, so a member is added before a deletion of the original (which then finds and reports the
        # case) or not at all.
        with deletion_lock(self.ctx.root, exclusive=False):
            self.same_incarnation(name, seen)
            # ``find_by_sha`` only says which bytes are meant (``digest`` may be a prefix). Which stored copy
            # becomes the member is decided by the permission: one of the copies of a partition in which every
            # copy permits reading (``permitted_copies``), the newest of them; never a copy of a partition that
            # does not permit, because another partition does.
            sha256 = source_text.find_by_sha(self.ctx, authority, digest.lower())[1].sha256
            copies = self.check_readable(sha256, authority)
            retrieval = max((copy for _, copy in copies), key=lambda copy: copy.retrieved_at)
            return self._insert_member(name, retrieval, role=role, label=label, actor=actor, found_by=found_by,
                                       status=status, note=note, link=link, pointer=pointer)

    def _insert_member(self, name: str, retrieval, *, role, label, actor, found_by, status, note, link,
                       pointer) -> Member:
        with self._db() as db:
            try:
                cursor = db.execute(
                    "INSERT INTO members (case_name, sha256, retrieval_id, role, label, note, link, found_by, "
                    "status, added_at, added_by, pointer) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (name, retrieval.sha256, retrieval.retrieval_id, role, label.strip(), note.strip(),
                     link.strip(), json.dumps(found_by.as_json(), ensure_ascii=False, sort_keys=True), status,
                     _now(), actor, pointer))
            except sqlite3.IntegrityError as error:
                # Only the unique membership (case, original, text field, role) makes it a duplicate;
                # any other integrity failure is raised as it is.
                existing = next((m for m in self.members(name) if m.sha256 == retrieval.sha256
                                 and m.pointer == pointer and m.role == role), None)
                if existing is None or not str(error).startswith(_UNIQUE_MEMBER):
                    raise
                raise AlreadyMember(f"{retrieval.sha256[:12]}{pointer} is already a {role} of case {name}",
                                    existing) from None
        sqlite_busy.changed()       # only records (never raises): the member row is committed (#198 4.11)
        return next(m for m in self.members(name) if m.id == cursor.lastrowid)

    def remove(self, name: str, member_id: int, *, reason: str, actor: str, authority) -> None:
        """Remove a member from a case, leaving a note with the reason (C1.3): the membership ends, the stored
        original is not touched, and what was removed, why, by whom and when stays recorded (``removals``).
        The reason is free text about the original. It is stored only while the original may be shown here now
        (``ScopeContext.show_state``, the rule ``removals`` shows it by); for an original that is deleted, blocked
        or not permitted the note is kept with ``REASON_DELETED`` in its place, so nothing about deleted content
        comes back after its cleanup ran. While that cannot be checked (a store is unreadable now) the removal
        is refused. The deletion lock is held from that check to the commit: a removal
        runs wholly before a deletion (whose cleanup erases its reason) or wholly after it."""
        if not isinstance(reason, str) or not reason.strip():
            raise CaseError("removing a member needs a reason")
        with deletion_lock(self.ctx.root, exclusive=False), self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT * FROM members WHERE case_name = ? AND id = ?", (name, member_id)).fetchone()
                if row is None:
                    raise CaseError(f"case {name} has no member {member_id}")
                state = self.ctx.show_state(row["sha256"], (Operation.READ,), authority=authority)
                if state == "unavailable":
                    # whether the reason may be kept is open: nothing is decided on it, nothing is discarded
                    raise CaseError(f"member {member_id}: its original cannot be checked now; try again later")
                if state != "ok":
                    reason = REASON_DELETED
                db.execute("INSERT INTO member_removals (case_name, member_id, sha256, retrieval_id, pointer, role, "
                           "method, reason, removed_at, removed_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (name, member_id, row["sha256"], row["retrieval_id"], row["pointer"], row["role"],
                            json.loads(row["found_by"]).get("method", ""), reason.strip(), _now(), actor))
                db.execute("DELETE FROM members WHERE id = ?", (member_id,))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def correct(self, name: str, *, actor: str, authority, member: int | None = None, search: int | None = None,
                title: str | None = None, question: str | None = None, label: str | None = None,
                query: str | None = None, note: str | None = None) -> dict:
        """Correct what a person or a source typed into a case, in place (Paket 9): the case's ``title`` and
        ``question``; with ``member`` (its id) its ``label`` and ``note``; with ``search`` (its number in
        ``searches``, from 1) its ``query`` and ``note``. Ids, order, roles and status stay, so S1, T1 … keep their
        numbers and decisions on members stay. Earlier releases and the manifests already written keep what they
        said. Returns the fields changed.

        - A corrected label is marked as a person's (``found_by["label_origin"] = "person"``); the printed-matter
          number of a DIP document's label is kept in ``found_by["printed_matter"]`` first, so collecting still
          finds the bill's versions by it (``collect.printed_matters_of``).
        - A member whose original may not be shown here now (``show_states``: blocked, withdrawn or deleted) is not
          corrected: what names it stays as it is, hidden (Paket 8); ``case remove`` ends its membership. While that
          cannot be checked (``unavailable``) nothing is decided.
        - The deletion lock is held shared from that check to the commit, as for ``add`` and ``remove``; the case
          is the one seen when the call began (``same_incarnation``, again in the transaction), and the member's
          original is read again in the transaction: if it was removed meanwhile, nothing is stored.
        - A corrected member records who corrected it last and when (``found_by["corrected_by"]``,
          ``found_by["corrected_at"]``); what it said before is not kept. A correction of the case or of a search is
          recorded nowhere (no schema step in Paket 9): earlier release notes keep what they said.
        - Every field is one line (no control character, no line or paragraph separator) and is held to the one
          rule of typed fields (``articles.plain_field_obstacles``): it may not repeat
          hidden or shared wording nor hold ``[[``; what cannot be checked now is not stored."""
        given = {key: value for key, value in (("title", title), ("question", question), ("label", label),
                                               ("query", query), ("note", note)) if value is not None}
        target = "member" if member is not None else "search" if search is not None else "case"
        if member is not None and search is not None:
            raise CaseError("correct either a member or a search, not both at once")
        allowed = CORRECTABLE[target]
        wrong = sorted(set(given) - set(allowed))
        if wrong or not given:
            what = {"case": "the case", "member": "a member (--member)", "search": "a search (--search)"}[target]
            raise CaseError(f"for {what} correct {' or '.join('--' + key for key in allowed)}"
                            + (f"; --{', --'.join(wrong)} not here" if wrong else ""))
        given = {key: _corrected(key, value) for key, value in given.items()}
        # The one rule for typed fields (Paket 9, owner decision 7): no hidden or shared wording, no ``[[``; what
        # cannot be checked now is not stored. The message names the field, never the wording.
        where = {"case": "the case", "member": f"member {member}", "search": f"search {search}"}[target]
        found = _typed_obstacles(self.ctx, authority, {f"the {key} of {where}": value
                                                       for key, value in given.items()})
        if found:
            raise CaseError(f"nothing corrected: {found[0]}")
        seen = self.incarnation(name)
        with deletion_lock(self.ctx.root, exclusive=False):
            self.same_incarnation(name, seen)
            row = search_id = None
            with self._db() as db:
                if target == "member":
                    row = db.execute("SELECT sha256, found_by FROM members WHERE case_name = ? AND id = ?",
                                     (name, member)).fetchone()
                    if row is None:
                        raise CaseError(f"case {name} has no member {member}")
                elif target == "search":
                    ids = [r[0] for r in db.execute("SELECT id FROM searches WHERE case_name = ? ORDER BY id",
                                                     (name,))]
                    if not 1 <= search <= len(ids):
                        raise CaseError(f"case {name} has {len(ids)} recorded search(es), no search {search}")
                    search_id = ids[search - 1]
            if row is not None:
                state = self.show_states([row["sha256"]], authority)[row["sha256"]]
                if state == "unavailable":
                    raise CaseError(f"member {member}: its original cannot be checked now; try again later")
                if state != "ok":
                    # names nothing of the original (Paket 8): the member's number and the way out only
                    raise CaseError(f"member {member}: its original may not be shown here now ({state}); what "
                                    f"names it stays hidden and is not corrected. Remove it from the case: "
                                    f"case remove {name} {member} --reason …")
            with self._db() as db:
                db.execute("BEGIN IMMEDIATE")
                try:
                    if self._incarnation(db, name) != seen:
                        raise CaseError(f"case {name} was deleted and created again meanwhile; nothing is stored")
                    if target == "case":
                        for key, value in given.items():
                            db.execute(f"UPDATE cases SET {key} = ? WHERE name = ?", (value, name))
                    elif target == "member":
                        now = db.execute("SELECT sha256, label, note, found_by FROM members WHERE case_name = ? AND id = ?",
                                         (name, member)).fetchone()
                        if now is None or now["sha256"] != row["sha256"]:
                            raise CaseError(f"member {member} of case {name} changed meanwhile; nothing is stored")
                        found_by = json.loads(now["found_by"])
                        # who corrected the member last, and when (no schema step: kept with its Fundweg, which
                        # Paket 8 hides with the member); what it said before is not kept
                        found_by.update(corrected_by=actor, corrected_at=_now())
                        if "label" in given:
                            found_by["label_origin"] = "person"
                            number = re.search(r"Drs\. (\S+)", now["label"])
                            if found_by.get("method") == Method.DIP.value and number \
                                    and not found_by.get("printed_matter"):
                                found_by["printed_matter"] = number.group(1)
                        db.execute("UPDATE members SET label = ?, note = ?, found_by = ? WHERE id = ?",
                                   (given.get("label", now["label"]), given.get("note", now["note"]),
                                    json.dumps(found_by, ensure_ascii=False, sort_keys=True), member))
                    else:
                        for key, value in given.items():
                            db.execute(f"UPDATE searches SET {key} = ? WHERE id = ?", (value, search_id))
                    db.execute("COMMIT")
                except BaseException:
                    db.execute("ROLLBACK")
                    raise
        sqlite_busy.changed()       # only records (never raises): the correction is committed (#198 4.11)
        return given

    def field_obstacles(self, name: str, authority, fields: dict | None = None,
                        carried: dict | None = None) -> list[str]:
        """Why what a package of the case carries beside its documents may not leave as it is (Paket 9, owner
        decision 7): the one rule of typed fields (``articles.plain_field_obstacles``), read now, for the case's
        title and question, the label, note and link of every member, the query and note of every recorded search, and
        ``fields`` (``{name: text}``: what the package itself was given, its recipient, purpose, hosting and the
        reason of each full text). None of them may repeat hidden wording or the wording of a claim shared with
        this workspace; the fields a person typed (``fields``, the title, the question, the queries and the labels
        a person typed, ``typed_label``) may not hold ``[[`` either. ``carried`` (``{name: text}``) is what the
        package holds besides and nobody typed as a field, asked for wording only: the addresses its documents were
        fetched from, its reports (they cite with ``[[``) and their file names. What cannot be checked now is
        an obstacle, never a pass. Reads only, so it may be asked inside the transaction that records a release;
        the messages name the field (``the label of member 3``), never the wording."""
        case = self.get(name)
        typed = {**(fields or {}), "the title of the case": case.get("title"),
                 "the question of the case": case.get("question")}
        given = {**(carried or {}), **typed}
        for member in self.members(name):
            label = f"the label of member {member.id}"
            given[label], given[f"the note of member {member.id}"] = member.label, member.note
            # the link is free text after http(s):// (Paket 10, owner decision 4 of 19.12.2026): checked for hidden
            # wording only, never for ``[[`` (a URL may hold brackets); as written and as a reader decodes it
            # (``link_forms``), so wording in a link copied from the address bar is found too
            given[f"the link of member {member.id}"] = link_forms(member.link)
            if self.typed_label(member):
                typed[label] = member.label
        for number, search in enumerate(self.searches(name), 1):
            given[f"the query of search {number}"] = search["query"]
            if search["source"] != addresses.PROVIDER:      # a web address may hold ``[[``, as a member's link may
                typed[f"the query of search {number}"] = search["query"]
            given[f"the note of search {number}"] = search["note"]
        return _typed_obstacles(self.ctx, authority, given, own=set(typed))

    def hidden_places(self, authority, sha256: str, text: str, representation: str = ""):
        """What is hidden now of an original of a case and where it stands in ``text`` (``knowledge.store.hidden_places``,
        the one rule of hidden places), read with a reading made for this check only, as ``_typed_obstacles``."""
        from open_intelligence import cli_common
        from open_intelligence.knowledge.store import READ_OPERATIONS, hidden_places   # it imports this module
        reader = cli_common.operator_authority(authority.actor, set(READ_OPERATIONS))
        return hidden_places(self.ctx, reader, sha256, text, representation)

    def fields_refusal(self, name: str, authority, fields: dict, what: str) -> str | None:
        """Why the output ``what`` of the case (``package``, ``order file``, ``coverage page``) may not be made now
        under the one rule of typed fields (``field_obstacles``), or None: the first obstacle and how many more. The
        one wording of the refusal for every output of a case to third parties (Paket 10, owner decision 3 of
        19.12.2026); it names the field, never the wording."""
        from open_intelligence.knowledge.articles import public_marks_obstacles   # it imports this module
        found = self.field_obstacles(name, authority, fields) + public_marks_obstacles(self.ctx, _reader(authority))
        if not found:
            return None
        return f"no {what}: {found[0]}" + (f" (and {len(found) - 1} more)" if len(found) > 1 else "")

    @staticmethod
    def _incarnation(db, name: str) -> int:
        """``incarnation`` read on ``db`` (inside its transaction); -1 when no case of the name exists."""
        if db.execute("SELECT 1 FROM cases WHERE name = ?", (name,)).fetchone() is None:
            return -1
        return db.execute("SELECT count(*) FROM case_deletions WHERE name = ?", (name,)).fetchone()[0]

    def removed_originals(self, name: str, *, since: str = "", role: str | None = None) -> set[str]:
        """The SHA-256 of the originals taken out of a case (from the time ``since`` on, of ``role``), for comparing with
        what is hidden or may not be sent, never to be shown."""
        self.get(name)
        with self._db() as db:
            return {row[0] for row in db.execute("SELECT DISTINCT sha256 FROM member_removals WHERE case_name = ? AND "
                                                 "removed_at >= ? AND (? IS NULL OR role = ?)", (name, since, role, role))}

    def removals(self, name: str, *, authority) -> list[dict]:
        """The notes of the members removed from a case, oldest first. The reason is free text about the
        original: it is shown only while the original may be shown here now (``ScopeContext.may_show``: not
        blocked, still stored, every copy's source rules permit reading); otherwise ``reason`` and ``sha256`` are
        None (they stay stored; Paket 8), ``hidden`` is set and ``mark`` (``mark_for``) stands in place of the
        reason. What was removed, by whom and when stays."""
        self.get(name)
        with self._db() as db:
            notes = [dict(r) for r in db.execute("SELECT * FROM member_removals WHERE case_name = ? ORDER BY id",
                                                 (name,))]
        states = self.show_states((note["sha256"] for note in notes), authority)
        for note in notes:
            sha256 = note["sha256"]
            note["hidden"] = states[sha256] != "ok"
            note["uncheckable"] = states[sha256] == "unavailable"  # only for now; else until a person changes it
            note["mark"] = mark_for(states[sha256]) if note["hidden"] else None   # shown in place of the reason
            if note["hidden"]:
                note["reason"] = note["sha256"] = None
        return notes

    def forget_removal_reasons(self, sha256: str) -> int:
        """Erase the reasons of the removal notes of an original that is deleted; the notes stay as tombstones
        (case, role, Fundweg, who, when, SHA-256). Returns how many were erased."""
        if not self.path.exists():
            return 0
        with self._db() as db:
            return db.execute("UPDATE member_removals SET reason = ? WHERE sha256 = ? AND reason != ?",
                              (REASON_DELETED, sha256, REASON_DELETED)).rowcount

    def delete(self, name: str, *, authority, actor: str) -> int:
        """Delete a case and its member list; the stored originals are not touched. Returns the number of
        members removed.

        Two steps, exclusively under the deletion lock (``KnowledgeStore`` holds it shared from its check that a
        case exists to its commit, so nothing is written for the case meanwhile):

        1. In the case database, one transaction: the case, its members and their removal notes go, and the
           deletion is recorded as not finished, with the highest claim and relationship id of the knowledge
           layer (what names the case up to these belonged to this case, never to a later one of the name).
        2. In the knowledge layer: the relationships of the case are ended with a note
           (``KnowledgeStore.retire_case``); then the deletion is recorded as finished.

        If it stops between the steps, the state is one state: the case is gone, ``unfinished_deletions`` names
        it, nothing shows its relationships any more (``_case_presence``), and no case of the name can be
        created. Calling ``delete`` again finishes step 2 (returns 0); nothing is done twice."""
        from open_intelligence.knowledge.store import KnowledgeStore
        with deletion_lock(self.ctx.root, exclusive=True):
            knowledge = KnowledgeStore(self.ctx, authority) if (self.ctx.directory / "wissen.sqlite3").is_file() \
                else None
            with self._db() as db:
                exists = db.execute("SELECT 1 FROM cases WHERE name = ?", (name,)).fetchone()
                pending = db.execute("SELECT 1 FROM case_deletions WHERE name = ? AND finished = 0",
                                     (name,)).fetchone()
            if not exists and not pending:
                self.get(name)  # raises: no such case
            count = 0
            if exists:
                marks = knowledge.case_marks() if knowledge else {"last_claim": 0, "last_link": 0}
                with self._db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        count = db.execute("DELETE FROM members WHERE case_name = ?", (name,)).rowcount
                        db.execute("DELETE FROM member_removals WHERE case_name = ?", (name,))
                        db.execute("DELETE FROM cases WHERE name = ?", (name,))
                        db.execute("INSERT INTO case_deletions (name, deleted_at, deleted_by, last_claim, last_link, "
                                   "finished) VALUES (?, ?, ?, ?, ?, 0)",
                                   (name, _now(), actor, marks["last_claim"], marks["last_link"]))
                        db.execute("COMMIT")
                    except BaseException:
                        db.execute("ROLLBACK")
                        raise
            if knowledge:
                knowledge.retire_case(name, actor=actor)
            with self._db() as db:
                db.execute("UPDATE case_deletions SET finished = 1 WHERE name = ? AND finished = 0", (name,))
        return count

    def unfinished_deletions(self) -> list[str]:
        """Names of the cases whose deletion stopped before their relationships in the knowledge layer were
        ended; ``delete`` finishes each."""
        if not self.path.exists():
            return []
        with self._db() as db:
            return [row["name"] for row in db.execute(
                "SELECT DISTINCT name FROM case_deletions WHERE finished = 0 ORDER BY name")]

    def deletions(self) -> dict[str, dict]:
        """Per name of a deleted case the highest claim and relationship id the knowledge layer had at its last
        deletion (``last_claim``, ``last_link``); empty where no case was deleted."""
        if not self.path.exists():
            return {}
        with self._db() as db:
            return {row["name"]: {"last_claim": row["c"], "last_link": row["l"]} for row in db.execute(
                "SELECT name, max(last_claim) AS c, max(last_link) AS l FROM case_deletions GROUP BY name")}

    def review(self, name: str, member_ids: list[int], decision: str, *, actor: str, project: str = "",
               note: str = "") -> None:
        """Record a person's decision on these members in one transaction: ``confirmed`` also
        marks them confirmed (compared), ``rejected`` marks them proposed again (not compared).
        Naming a member here decides it whatever its earlier decision was (also a rejected one)."""
        if decision not in REVIEW_DECISIONS:
            raise CaseError(f"decision must be one of {', '.join(REVIEW_DECISIONS)}")
        known = {m.id for m in self.members(name)}
        unknown = sorted(set(member_ids) - known)
        if unknown:
            raise CaseError(f"case {name} has no member {', '.join(map(str, unknown))}")
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                self._record_reviews(db, name, member_ids, decision, actor=actor, project=project, note=note)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    @staticmethod
    def _record_reviews(db, name: str, member_ids: list[int], decision: str, *, actor: str, project: str,
                        note: str) -> None:
        status = "confirmed" if decision == "confirmed" else "proposed"
        at = _now()
        for member in member_ids:
            db.execute("INSERT INTO reviews (case_name, member_id, decision, project, note, decided_at, "
                       "decided_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (name, member, decision, project, note.strip(), at, actor))
            db.execute("UPDATE members SET status = ? WHERE case_name = ? AND id = ?", (status, name, member))

    def confirm(self, name: str, member_ids: list[int] = (), *, role: str = "", match: str = "", actor: str,
                note: str = "") -> dict:
        """Confirm the named members and, with ``role``, every member of that role (and Fundweg ``match``)
        that still waits for a first decision, in one transaction with a Prüfvermerk each.

        The bulk form never takes a member whose latest decision is a rejection: a person decided it is about
        something else, and only naming it again (its member id here, or ``case project --confirm``) undoes
        that. Returns ``{"confirmed": [ids], "rejected_left_out": n}``; raises when nothing is named."""
        if match and not role:
            raise CaseError("--match needs --role")
        ids = list(member_ids)
        self.get(name)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                known = {r["id"] for r in db.execute("SELECT id FROM members WHERE case_name = ?", (name,))}
                unknown = sorted(set(ids) - known)
                if unknown:
                    raise CaseError(f"case {name} has no member {', '.join(map(str, unknown))}")
                left_out = 0
                if role:
                    latest = self._latest_decisions(db, name)
                    for row in db.execute("SELECT id, found_by FROM members WHERE case_name = ? AND role = ? "
                                          "AND status = 'proposed' ORDER BY id", (name, role)).fetchall():
                        if match and FoundBy.from_json(json.loads(row["found_by"])).get("match") != match:
                            continue
                        if latest.get(row["id"]) == "rejected":
                            left_out += 1 if row["id"] not in ids else 0
                            continue
                        ids.append(row["id"])
                ids = list(dict.fromkeys(ids))
                if not ids:
                    raise CaseError(f"no member of role {role} waits for a decision; {left_out} rejected left out "
                                    "(confirm one by its member id or with case project --confirm)"
                                    if left_out else "name member ids or --role")
                self._record_reviews(db, name, ids, "confirmed", actor=actor, project="", note=note)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return {"confirmed": ids, "rejected_left_out": left_out}

    @staticmethod
    def _latest_decisions(db, name: str) -> dict[int, str]:
        return {r["member_id"]: r["decision"] for r in db.execute(
            "SELECT member_id, decision FROM reviews WHERE case_name = ? ORDER BY id", (name,))}

    def reviews(self, name: str) -> dict[int, dict]:
        """The latest review per member id (decision, project, note, decided_at, decided_by)."""
        self.get(name)
        with self._db() as db:
            rows = db.execute("SELECT member_id, decision, project, note, decided_at, decided_by FROM reviews "
                              "WHERE case_name = ? ORDER BY id", (name,)).fetchall()
        return {r["member_id"]: dict(r) for r in rows}

    def record_search(self, name: str, *, source: str, query: str, found: int | None, taken: int,
                      actor: str, note: str = "") -> None:
        """Record a search run for the case: ``found`` as the source reports it (None when it
        reports no total), ``taken`` how many hits were looked at."""
        self.get(name)
        with self._db() as db:
            db.execute("INSERT INTO searches (case_name, at, source, query, found, taken, note, actor) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (name, _now(), source, query, found, taken, note, actor))

    def searches(self, name: str) -> list[dict]:
        """The searches recorded for the case, oldest first."""
        self.get(name)
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT at, source, query, found, taken, note, actor FROM searches "
                                                 "WHERE case_name = ? ORDER BY id", (name,))]

    @contextmanager
    def recording_release(self, name: str, note: dict, *, actor: str):
        """The transaction that records a release: the row is written, then the block runs (the protection
        decision and the move of the package into its target), then the commit. If the block raises, nothing
        is recorded. A package's ``note`` carries ``checked_originals`` here, beyond ``freigabe.json``: the SHA-256 of
        every member the decision checks (``CaseSubject.originals``), so that ``released`` asks them again."""
        self.get(name)
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                cursor = db.execute(
                    "INSERT INTO releases (case_name, created_at, actor, recipient, purpose, manifest_sha256, note) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (name, note["created_at"], actor, note["recipient"], note["purpose"], note["manifest_sha256"],
                     json.dumps(note, ensure_ascii=False, sort_keys=True)))
                yield cursor.lastrowid
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def output_subject(self, name: str):
        """The subject for output made of this case (ADR-079): its package, its pages, its coverage page, its
        order file. Made **before** the content; the code that makes the content tells it what the content
        holds (``made_from``), and the decision refuses if the case changed in between."""
        from open_intelligence.cases import subjects
        return subjects.case(self, name)

    def releases(self, name: str) -> list[dict]:
        self.get(name)
        with self._db() as db:
            rows = db.execute("SELECT id, created_at, actor, recipient, purpose, manifest_sha256 FROM releases "
                              "WHERE case_name = ? ORDER BY id", (name,)).fetchall()
        return [dict(row) for row in rows]

    def released(self, name: str, authority) -> list[dict]:
        """The packages of case ``name`` given to a recipient, oldest first, each read from its stored release note
        and asked now whether it still holds (Paket 10, owner decisions 5 to 7 of 19.12.2026). Reads only.

        A package is affected (``affected``: the reasons) when the workspace's level no longer lets anything out
        to third parties (``protection.require_level``); when one of its documents may not be shown here now
        (``show_states``: named by its key and state only, ``S1: gesperrt``, never by its label or SHA-256; Paket 8);
        when the decision would refuse a shown document now (``protection.standing``, the one rule of sources); the
        same for every other member of the case the decision checked when the package was made (its coverage page
        names them; recorded with the release as ``checked_originals``), counted by state and never named; or
        when its recipient, purpose, hosting or the reason for a full text now repeats hidden wording or the wording
        of a shared claim (``articles.plain_field_obstacles``, the one rule of typed fields): such a field is shown
        as ``[gesperrt]``, as both are when they cannot be checked now. ``[[`` in them is no reason (``own=False``):
        it was refused when the package was made, it shows nothing hidden, and a record from before that rule stays
        as it was. A newer stored version of a shown document is a notice (``notices``), not a reason. The
        files in the package folder are not checked: the folder is not recorded. ``holds`` is True when nothing
        is affected. A release recorded without ``checked_originals`` gets the notice that its other members are not
        checked. Its cost grows with the packages of the case and their documents, not with the holdings."""
        from open_intelligence import cli_common
        from open_intelligence.cases import versions
        from open_intelligence.cases.package import package_fields
        from open_intelligence.data import protection
        from open_intelligence.knowledge.articles import SHARES_UNREADABLE, plain_field_obstacles   # imports this
        from open_intelligence.knowledge.store import READ_OPERATIONS
        self.get(name)
        with self._db() as db:
            rows = [dict(r) for r in db.execute("SELECT id, created_at, recipient, purpose, note FROM releases "
                                                "WHERE case_name = ? ORDER BY id", (name,))]
        # what the decision asks of a package, read with a reading made for this check only (as ``_typed_obstacles``)
        reader = cli_common.operator_authority(authority.actor, set(READ_OPERATIONS) | {Operation.REFERENCE})
        compared = self.compared(name)
        found = []
        for row in rows:
            note = json.loads(row.pop("note"))
            documents = [d for d in note.get("documents") or [] if isinstance(d, dict)]
            affected, notices = [], []
            try:
                protection.require_level(self.ctx, protection.Output.THIRD_PARTY)
            except StoreError as error:
                affected.append(error.detail or error.code)
            shown = {d.get("sha256") for d in documents}
            others = [sha for sha in note.get("checked_originals") or () if sha not in shown]
            states = self.show_states([*(d.get("sha256") for d in documents), *others], authority)
            for d in documents:
                key, sha256 = d.get("key") or "?", d.get("sha256")
                if states[sha256] != "ok":
                    affected.append(f"{key}: {RELEASE_STATES.get(states[sha256], RELEASE_STATES['unavailable'])}")
                    continue
                said = protection.standing(self.ctx, reader, sha256, full_text=d.get("included") == "vollständig",
                                           permission=d.get("permission") or "")
                if said:
                    affected.append(f"{key}: {said}")
                    continue
                for member in (m for m in compared if m.sha256 == sha256):
                    newer = versions.newer(self, member, authority=authority)
                    if newer is not None:
                        notices.append(f"{key}: {NEWER_NOTICE} ({newer.retrieved_at[:10]})")
                        break
            if "checked_originals" not in note:
                notices.append(OTHER_MEMBERS_UNRECORDED)
            counted: dict[str, int] = {}
            for sha256 in others:
                if states[sha256] != "ok":
                    said = RELEASE_STATES.get(states[sha256], RELEASE_STATES["unavailable"])
                else:
                    said = protection.standing(self.ctx, reader, sha256)
                if said:
                    counted[said] = counted.get(said, 0) + 1
            affected += [f"{OTHER_MEMBERS}: {count} {said}" for said, count in counted.items()]
            fields = package_fields(row["recipient"], row["purpose"], note.get("hosting") or "",
                                    {d.get("key") or "?": d["permission"] for d in documents if d.get("permission")})
            obstacles = plain_field_obstacles(self.ctx, reader, fields, own=False)
            affected += obstacles
            for key, field in (("recipient", "the recipient"), ("purpose", "the purpose")):
                if any(field in obstacle or obstacle == SHARES_UNREADABLE for obstacle in obstacles):
                    row[key] = HIDDEN_MARK
            found.append(row | {"affected": affected, "notices": notices, "holds": not affected,
                                "files_checked": False, "files": FILES_NOT_CHECKED})
        return found

    def decide(self, name: str, *, earlier: tuple[str, str], later: tuple[str, str], decision: str,
               actor: str) -> None:
        """Record that unit ``earlier`` (sha256, unit key) and unit ``later`` are the same
        Vorschrift or not; a new decision on the same pair replaces the old one."""
        if decision not in DECISIONS:
            raise CaseError(f"decision must be one of {', '.join(DECISIONS)}")
        self.get(name)
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO assignments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (name, *earlier, *later, decision, _now(), actor))

    def assignments(self, name: str) -> list[dict]:
        self.get(name)
        with self._db() as db:
            rows = db.execute("SELECT * FROM assignments WHERE case_name = ? ORDER BY decided_at, earlier_unit",
                              (name,)).fetchall()
        return [{"earlier": {"sha256": r["earlier_sha256"], "unit": r["earlier_unit"]},
                 "later": {"sha256": r["later_sha256"], "unit": r["later_unit"]}, "decision": r["decision"],
                 "by": r["decided_by"], "at": r["decided_at"]} for r in rows]

    def compared(self, name: str) -> list[Member]:
        """The one definition of what a comparison (and so a package) of the case compares: its confirmed
        sources and targets, in the order they were added. ``order`` is built from it; whatever a package says
        about the compared documents (e.g. newer versions in its release note) is said about these only."""
        return [m for m in self.members(name) if m.status == "confirmed" and m.role in ("source", "target")]

    def shown_order(self, name: str, *, workspace: str | None, authority) -> dict:
        """The comparison order of the case (``order``) for an output that shows it (``case order``, with or without
        a file): refused when it would name an original that may not be shown here now (``not_shown``). The
        message names the members by number only. An order without such members is ``order`` unchanged."""
        order = self.order(name, workspace=workspace)
        named = [item["sha256"] for role in ("sources", "targets") for item in order[role]]
        hidden = self.not_shown(named, authority=authority)
        if hidden:
            concerned = [str(m.id) for m in self.compared(name) if m.sha256 in hidden]
            raise CaseError(f"the order of case {name} would name {len(hidden)} document(s) that may not be "
                            f"shown here now (member {', '.join(concerned) or '?'}: blocked, withdrawn or not "
                            "checkable at the moment); nothing is put out. Remove them from the case or confirm "
                            "other documents")
        return order

    def order(self, name: str, *, workspace: str | None, need: tuple[str, ...] = ("source", "target")) -> dict:
        """The comparison order of a case: confirmed sources against confirmed targets, in the
        order they were added (so S1, T1 … stay stable when members are added later).
        ``need`` names the roles that must have a confirmed member."""
        case = self.get(name)
        confirmed = self.compared(name)
        entries = {role: [{k: v for k, v in (("label", m.label.removesuffix(CANDIDATE_SUFFIX)), ("sha256", m.sha256),
                                              ("json_pointer", m.pointer),
                                              ("date", m.found_by.date), ("note", m.note), ("link", m.link),
                                              ("kind", version_kind(m.found_by) if role == "target" else None))
                           if v}
                          for m in confirmed if m.role == role]
                   for role in ("source", "target")}
        # Targets in procedural order: dated ones by date (stable), undated ones after them.
        entries["target"].sort(key=lambda item: (item.get("date") is None, item.get("date") or ""))
        for role, items in entries.items():
            if not items and role in need:
                raise CaseError(f"case {name} has no confirmed {role}")
        order = {"format": comparison.ORDER_FORMAT, "title": case["title"],
                 "description": case["question"], "case": name, "sources": entries["source"],
                 "targets": entries["target"]}
        if workspace is not None:
            order["workspace"] = workspace
        if case["min_tokens"]:
            order["settings"] = {"min_tokens": case["min_tokens"]}
        assignments = self.assignments(name)
        if assignments:
            order["assignments"] = assignments
        return order

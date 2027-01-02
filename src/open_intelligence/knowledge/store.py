"""The knowledge database of one scope (``wissen.sqlite3``, ADR-068).

What is stored, in the words of CONTEXT.md:

- **Wissenseintrag** (``entries``): a lasting subject, named by an identifier from an existing source.
- **Aussage** (``claims``): immutable; a correction is a new claim that ``supersedes`` the old one. It replaces
  the old one at once; only a person's recorded decision ends that (``supersession_ends``, ``end_supersession``).
  A claim from a model names its **Modelllauf** (``model_runs``); an Einordnung is always a person's.
- **Beleg** (``evidence``): a quote in a stored **Textfassung** (``text_versions``, the text itself
  kept as a file) or a **Verlaufsreferenz** (``history_refs``). Evidence is replaced by new
  evidence, never edited.
- **Belegstand** (``evidence_states``): every change of a claim's active evidence makes a new,
  numbered state; a **Prüfvermerk** (``assessments``) names the state it judged, so a confirmation
  of an earlier state no longer counts (``erneut zu prüfen``).
- **Beziehung** (``links``), removed only by an appended removal.
- **Sperrung/Löschung** (``blocks``): blocked content is shown nowhere; a deletion also removes it
  (text, quotes, snapshots, review notes, text file) and leaves the block row as a tombstone. This
  is the one case in which rows are changed: append-only must not prevent a legally required deletion.

Trust (review of #147):

- A store is bound to the operator's authority. Every read checks each original a piece of
  evidence rests on against its stored **and current** source restrictions, as case members are
  (#144); a stored text version never outlives a restriction. An original that is gone or no
  longer permitted **withdraws** the evidence: it is recorded once (``invalidations``), the claim
  gets a new evidence state, and the quote and snapshot are no longer shown.
- A history reference read from a result file is **unchecked**. Only this store's own recomputation
  of the case (``verify``) can make it verified; a different finding **invalidates** it for good.
  A later successful check never revives evidence that was invalidated, so a confirmation of the
  old state stays stale. A check that cannot run (tool missing, stored text damaged) is only
  ``unavailable``: the claim is not usable until a check succeeds, but nothing is invalidated.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
import contextlib
import contextvars
import hashlib
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import threading
from typing import NamedTuple
import unicodedata
import uuid

from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation, digest
from open_intelligence.data import sqlite_busy, sqlite_schema
from open_intelligence.data import blocks
from open_intelligence.data.original_store import LOCAL_FILE, StoreError
from open_intelligence.data import protection
from open_intelligence.data import scope as scopes
from open_intelligence.data.scope import deletion_lock
from open_intelligence.documents import source_text
from open_intelligence.knowledge import erasure, history_refs, texts

ENTRY_KINDS = ("organisation", "vorschrift", "regelungsvorhaben", "thema", "sonstiges")
IDENTITY_SCHEMES = ("lobbyregister", "vorschrift", "dip-vorgang", "thema", "gleif", "sonstiges")
CLAIM_KINDS = ("registerangabe", "quellenaussage", "tatsache", "uebereinstimmung", "einordnung", "hypothese")
# Kinds that state something a source must carry; without checked evidence they count as hypotheses.
FACTUAL_KINDS = frozenset({"registerangabe", "quellenaussage", "tatsache", "uebereinstimmung"})
DIRECTIONS = ("supports", "contradicts", "context")
# ``research``: a person asks for more research before deciding (the claim stays unusable and is listed).
STAGES = {"support": ("confirmed", "corrected", "rejected", "uncertain", "research"),
          "corroboration": ("corroborated", "none")}
LINK_KINDS = ("claim", "entry", "case", "original", "history_ref")
RELATIONS = ("concerns", "contradicts", "supports", "mentions", "part_of")
# What may be assigned to a topic (an entry of kind ``thema``), and by which relation (C1.3, docs/c1-plan.md §7).
# "Original part_of case" is never a link: case membership has one source, the members of ``cases/``.
TOPIC_RELATIONS = {"original": "part_of", "claim": "concerns", "case": "concerns"}
TOPIC_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")
BLOCK_TARGETS = ("claim", "evidence", "text_version", "history_ref", "entry")
READ_OPERATIONS = (Operation.READ, Operation.PROCESS, Operation.PERSIST)
# Grounds of a blocking or deletion. A tombstone keeps only the code: never free text that could repeat
# the protected content.
REASONS = {"source_withdrawn": "Quelle zurückgezogen", "permission_revoked": "Berechtigung entzogen",
           "terms_changed": "Quellbedingungen geändert", "privacy": "Datenschutz",
           "legal_requirement": "Rechtliche Anforderung", "editorial_withdrawal": "Redaktioneller Rückzug",
           "other": "Sonstiger Grund"}
DELETED = "[gelöscht]"


def superseded_note(successors) -> str:
    """The part of an obstacle that names the claims superseding a claim (``status()["superseded_by"]``): the
    reason a person can act on, also when every other value of the claim is good (#207, Paket 6, r3-alltag-2)."""
    return f", superseded by {', '.join(f'A{c}' for c in successors)}" if successors else ""
if not blocks.PASSING_ON_BARRED_BY <= set(REASONS):     # one list of reasons (#207, Paket 2d)
    raise RuntimeError("a reason that forbids passing on is no reason of a block")
# who is named as the finder of a withdrawal that a read found (#207 Paket 3, Audit II B-25): not the person who
# happened to read, since reading decided nothing
SYSTEM_FINDER = "system (Abgleich beim Lesen)"
# Set while an export records itself (``KnowledgeStore.pages_kept_until_commit``), per thread and task.
_PAGES_KEPT = contextvars.ContextVar("open_intelligence_knowledge_pages_kept", default=False)
# the note of a relationship that ended because its case was deleted
CASE_DELETED = "case deleted"
# The refusal to relate something to an original that may not be read here now (blocked here or in the public area,
# withdrawn): it names no identifier of the original (owner decision 6 of 18.12.2026, #207 Paket 8).
ORIGINAL_NOT_RELATED = "this original may not be read here now; nothing is related to it"
# A newly entered quote (evidence of a claim, a verbatim claim; command line, Redaktion and model proposals) has
# at most this many characters, counted as it is stored, with white space collapsed (K3a, #198 decision E-3). The
# limit is for new input only: a stored quote is verified, a quote in an article is resolved and a deleted wording
# is erased whatever its length.
MAX_QUOTE_CHARS = 2000
# Hidden or deleted wording is searched for verbatim only from this length on (shorter texts give too many false
# hits); the same bound decides what is hidden as repeated wording and what is erased on a deletion.
MIN_REUSE_CHARS = 20
# Every free text in the knowledge database that may repeat a source's wording (C1.0e, #163; K2): exactly the
# columns the content contract classifies as wording (``data/content_contract.py``, ADR-080 section 4). On a
# deletion, the deleted wording is replaced by DELETED in each of them, inside JSON strings and keys, so no claim,
# article, comment, note, record or export keeps it (``knowledge/erasure.py``).
WORDING = tuple(sorted(erasure.ERASED))
_IDENTITY = re.compile(r"^([a-z-]+):(\S.*)$")
_IN = lambda values: "(" + ", ".join(f"'{v}'" for v in values) + ")"  # noqa: E731

SCHEMA = f"""
CREATE TABLE entries (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN {_IN(ENTRY_KINDS)}),
    identity TEXT NOT NULL UNIQUE, title TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE model_runs (
    id INTEGER PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL, model_version TEXT NOT NULL DEFAULT '',
    configuration TEXT NOT NULL, external INTEGER NOT NULL CHECK (external IN (0, 1)), inputs TEXT NOT NULL,
    prompt_sha256 TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'failed')),
    detail TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE claims (
    id INTEGER PRIMARY KEY, text TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN {_IN(CLAIM_KINDS)}),
    origin TEXT NOT NULL CHECK (origin IN ('person', 'model')), model_run INTEGER REFERENCES model_runs(id),
    case_name TEXT NOT NULL DEFAULT '', supersedes INTEGER REFERENCES claims(id),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL,
    CHECK ((origin = 'model') = (model_run IS NOT NULL)),
    CHECK (NOT (kind = 'einordnung' AND origin = 'model')));
CREATE TABLE text_versions (
    id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, original_sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '', representation TEXT NOT NULL, tool TEXT NOT NULL, tool_version TEXT NOT NULL,
    chars INTEGER NOT NULL, pages INTEGER, created_at TEXT NOT NULL, created_by TEXT NOT NULL,
    UNIQUE (sha256, original_sha256, pointer));
CREATE TABLE history_refs (
    id INTEGER PRIMARY KEY, key TEXT NOT NULL, family TEXT NOT NULL, unit TEXT NOT NULL, label TEXT NOT NULL,
    version_sha256 TEXT NOT NULL, version_kind TEXT, inputs TEXT NOT NULL, inputs_sha256 TEXT NOT NULL,
    processing TEXT NOT NULL, snapshot TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL,
    result_sha256 TEXT NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('file', 'recomputed')),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE evidence (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id),
    kind TEXT NOT NULL CHECK (kind IN ('quote', 'history')),
    direction TEXT NOT NULL CHECK (direction IN {_IN(DIRECTIONS)}),
    text_version INTEGER REFERENCES text_versions(id), char_start INTEGER, char_end INTEGER,
    byte_start INTEGER, byte_end INTEGER, page INTEGER, quote TEXT,
    quote_status TEXT CHECK (quote_status IN ('verified', 'not_found')), quote_method TEXT,
    history_ref INTEGER REFERENCES history_refs(id), replaces INTEGER REFERENCES evidence(id),
    added_at TEXT NOT NULL, added_by TEXT NOT NULL,
    CHECK ((kind = 'quote') = (text_version IS NOT NULL AND quote_status IS NOT NULL)),
    CHECK ((kind = 'history') = (history_ref IS NOT NULL)));
CREATE TABLE evidence_states (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id), number INTEGER NOT NULL,
    digest TEXT NOT NULL, evidence TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (claim, number));
-- One row per check of a piece of evidence. ``recomputed``: this store computed the Verlauf of the
-- case itself; ``stored-text``: a quote was looked up in its stored text version.
CREATE TABLE verifications (
    id INTEGER PRIMARY KEY, evidence INTEGER NOT NULL REFERENCES evidence(id),
    method TEXT NOT NULL CHECK (method IN ('recomputed', 'stored-text')),
    result TEXT NOT NULL CHECK (result IN ('ok', 'changed', 'unavailable')),
    detail TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
-- Evidence whose basis really changed (``changed``) or whose original is gone or no longer permitted
-- (``withdrawn``): inactive for good, whatever later checks say.
CREATE TABLE invalidations (
    evidence INTEGER PRIMARY KEY REFERENCES evidence(id),
    cause TEXT NOT NULL CHECK (cause IN ('changed', 'withdrawn')), detail TEXT NOT NULL,
    at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE assessments (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id),
    state INTEGER NOT NULL REFERENCES evidence_states(id),
    stage TEXT NOT NULL CHECK (stage IN ('support', 'corroboration')), decision TEXT NOT NULL,
    note TEXT NOT NULL CHECK (length(trim(note)) > 0), replacement INTEGER REFERENCES claims(id),
    at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE links (
    id INTEGER PRIMARY KEY, from_kind TEXT NOT NULL CHECK (from_kind IN {_IN(LINK_KINDS)}), from_id TEXT NOT NULL,
    relation TEXT NOT NULL CHECK (relation IN {_IN(RELATIONS)}),
    to_kind TEXT NOT NULL CHECK (to_kind IN {_IN(LINK_KINDS)}), to_id TEXT NOT NULL,
    basis INTEGER REFERENCES claims(id), note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE link_removals (
    link INTEGER PRIMARY KEY REFERENCES links(id), reason TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE blocks (
    id INTEGER PRIMARY KEY, target_kind TEXT NOT NULL CHECK (target_kind IN {_IN(BLOCK_TARGETS)}),
    target_id INTEGER NOT NULL, mode TEXT NOT NULL CHECK (mode IN ('blocked', 'deleted')),
    reason TEXT NOT NULL CHECK (reason IN {_IN(REASONS)}), at TEXT NOT NULL, actor TEXT NOT NULL);
-- A person's decision that a claim's own text repeats nothing of the listed withdrawn or blocked
-- evidence, so it may be shown again (its evidence stays withdrawn).
CREATE TABLE text_releases (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id), evidence TEXT NOT NULL,
    at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE INDEX evidence_claim ON evidence(claim);
CREATE INDEX assessments_claim ON assessments(claim);
CREATE INDEX links_from ON links(from_kind, from_id);
CREATE INDEX links_to ON links(to_kind, to_id);
PRAGMA user_version = 1;
"""
ARTICLE_LABELS = ("tatsache", "quellenaussage", "hypothese", "meinung", "einordnung", "ueberleitung")
ARTICLE_STATUSES = ("draft", "in_review", "approved", "withdrawn")
# Version 2: articles (B3, ADR-068). Added to a version-1 database by the migration in _db().
ARTICLE_SCHEMA = f"""
CREATE TABLE articles (
    id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('artikel', 'dossier', 'kapitel', 'notiz')),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE article_versions (
    id INTEGER PRIMARY KEY, article INTEGER NOT NULL REFERENCES articles(id), number INTEGER NOT NULL,
    parent INTEGER REFERENCES article_versions(id), title TEXT NOT NULL, body TEXT NOT NULL, sha256 TEXT NOT NULL,
    origin TEXT NOT NULL CHECK (origin IN ('written', 'imported', 'restored', 'proposal')),
    tools TEXT NOT NULL DEFAULT '', source_name TEXT NOT NULL DEFAULT '', source_sha256 TEXT NOT NULL DEFAULT '',
    parser TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL, UNIQUE (article, number));
-- The passages of a version as read when it was saved (a later parser change does not move them).
CREATE TABLE passages (
    id INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES article_versions(id), position INTEGER NOT NULL,
    kind TEXT NOT NULL, text TEXT NOT NULL, label TEXT CHECK (label IS NULL OR label IN {_IN(ARTICLE_LABELS)}),
    section TEXT NOT NULL, table_head TEXT NOT NULL DEFAULT '', claims TEXT NOT NULL, neighbours TEXT NOT NULL,
    start INTEGER NOT NULL, end INTEGER NOT NULL, text_sha256 TEXT NOT NULL, context_sha256 TEXT NOT NULL,
    UNIQUE (version, position));
-- A person's review of a passage: valid for every version of the article with the same text, the same
-- context and the same evidence states of the claims it uses.
CREATE TABLE passage_reviews (
    id INTEGER PRIMARY KEY, article INTEGER NOT NULL REFERENCES articles(id), passage INTEGER NOT NULL
    REFERENCES passages(id), text_sha256 TEXT NOT NULL, context_sha256 TEXT NOT NULL, states TEXT NOT NULL,
    asserts_fact INTEGER NOT NULL CHECK (asserts_fact IN (0, 1)),
    basis TEXT NOT NULL CHECK (basis IN ('belegt', 'allgemein_bekannt', 'keine_tatsache')),
    result TEXT NOT NULL CHECK (result IN ('ok', 'change')), finding TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE comments (
    id INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES article_versions(id), position INTEGER,
    text TEXT NOT NULL CHECK (length(trim(text)) > 0), at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE comment_resolutions (
    comment INTEGER PRIMARY KEY REFERENCES comments(id), note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL,
    actor TEXT NOT NULL);
CREATE TABLE article_events (
    id INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES article_versions(id),
    status TEXT NOT NULL CHECK (status IN {_IN(ARTICLE_STATUSES)}), note TEXT NOT NULL DEFAULT '',
    purpose TEXT NOT NULL DEFAULT '', version_sha256 TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL,
    CHECK (status != 'approved' OR length(trim(purpose)) > 0));
-- A proposed new wording of one passage, by a person or a model run; adopting it makes a new version.
CREATE TABLE text_proposals (
    id INTEGER PRIMARY KEY, version INTEGER NOT NULL REFERENCES article_versions(id), position INTEGER NOT NULL,
    text TEXT NOT NULL CHECK (length(trim(text)) > 0), origin TEXT NOT NULL CHECK (origin IN ('person', 'model')),
    model_run INTEGER REFERENCES model_runs(id), at TEXT NOT NULL, actor TEXT NOT NULL,
    CHECK ((origin = 'model') = (model_run IS NOT NULL)));
CREATE TABLE proposal_decisions (
    proposal INTEGER PRIMARY KEY REFERENCES text_proposals(id),
    decision TEXT NOT NULL CHECK (decision IN ('adopted', 'rejected')), new_version INTEGER
    REFERENCES article_versions(id), at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE INDEX passages_version ON passages(version);
CREATE INDEX reviews_article ON passage_reviews(article, text_sha256);
PRAGMA user_version = 2;
"""
# Version 3: exports (B4). An export is a released, locally written copy of one approved version for one
# purpose; it is never a publication. ``publications`` is for the later upload step and has no writer yet.
EXPORT_SCHEMA = """
CREATE TABLE exports (
    id INTEGER PRIMARY KEY, article INTEGER NOT NULL REFERENCES articles(id),
    version INTEGER NOT NULL REFERENCES article_versions(id), purpose TEXT NOT NULL, out_dir TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL, manifest TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE publications (
    id INTEGER PRIMARY KEY, export INTEGER NOT NULL REFERENCES exports(id), target TEXT NOT NULL,
    legal_review TEXT NOT NULL, compliance TEXT NOT NULL,
    event TEXT NOT NULL CHECK (event IN ('published', 'updated', 'withdrawn')), at TEXT NOT NULL, actor TEXT NOT NULL);
PRAGMA user_version = 3;
"""
# Version 4: what the source marks of an approved version meant when it was approved (case, documents,
# places, findings), so a later change of the case's order cannot move the approval to other sources.
BINDING_SCHEMA = """
ALTER TABLE article_events ADD COLUMN binding TEXT NOT NULL DEFAULT '{}';
PRAGMA user_version = 4;
"""
# Version 5: a durable identifier ``uid`` for every stored object (C1.0b, ADR-070). Random (UUID version 4),
# given when a row is written, never reused and never changed; the integer ``id`` stays the local short
# name (A7). A uid is no permission: every read still checks authority, scope and source rules.
UID_TABLES = ("entries", "model_runs", "claims", "text_versions", "history_refs", "evidence", "evidence_states",
              "verifications", "invalidations", "assessments", "links", "link_removals", "blocks",
              "text_releases", "articles", "article_versions", "passages", "passage_reviews", "comments",
              "comment_resolutions", "article_events", "text_proposals", "proposal_decisions", "exports",
              "publications")
# A random UUID (version 4, RFC 9562) from SQLite's randomness, evaluated anew for every row.
NEW_UID = ("lower(hex(randomblob(4))) || '-' || lower(hex(randomblob(2))) || '-4' || "
           "substr(lower(hex(randomblob(2))), 2) || '-' || substr('89ab', 1 + (abs(random()) % 4), 1) || "
           "substr(lower(hex(randomblob(2))), 2) || '-' || lower(hex(randomblob(6)))")
UID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")  # use fullmatch
_HEX = "[0-9a-f]"
# The same canonical form as a GLOB (whole value, case-sensitive) for the database's own check.
UID_GLOB = f"{_HEX * 8}-{_HEX * 4}-4{_HEX * 3}-[89ab]{_HEX * 3}-{_HEX * 12}"
VALID_UID = f"(typeof({{v}}) = 'text' AND {{v}} GLOB '{UID_GLOB}')"
# Every key a row is unique by. An insert that meets an existing row on any of them is refused, so
# INSERT OR REPLACE / REPLACE INTO can never delete a stored row and put another (with another uid) in its
# place; INSERT OR IGNORE is refused the same way (the writers check first). Plain DELETE, by the
# deletion rules, is not affected.
UNIQUE_KEYS = {t: [("id",)] for t in UID_TABLES} | {
    "invalidations": [("evidence",)], "link_removals": [("link",)], "comment_resolutions": [("comment",)],
    "proposal_decisions": [("proposal",)]}
# ``text_versions``: the key of schema 16 (ADR-068, addendum of 6 December 2026). The table of schema 1 above
# still has the key without the representation; the step to 16 rebuilds it (``_text_versions_16``).
for _table, _keys in (("entries", [("identity",)]),
                      ("text_versions", [("sha256", "original_sha256", "pointer", "representation")]),
                      ("evidence_states", [("claim", "number")]), ("articles", [("slug",)]),
                      ("article_versions", [("article", "number")]), ("passages", [("version", "position")])):
    UNIQUE_KEYS[_table] = UNIQUE_KEYS[_table] + _keys
for _table in UID_TABLES:
    UNIQUE_KEYS[_table] = UNIQUE_KEYS[_table] + [("uid",)]


def _uid_triggers(t: str) -> str:
    clash = " OR ".join("EXISTS (SELECT 1 FROM {t} WHERE {cond})".format(
        t=t, cond=" AND ".join(f"{c} = NEW.{c}" for c in key)) for key in UNIQUE_KEYS[t])
    valid_new = VALID_UID.format(v="NEW.uid")
    return f"""
CREATE TRIGGER {t}_uid_checked BEFORE INSERT ON {t} WHEN NEW.uid IS NOT NULL AND NOT {valid_new}
BEGIN SELECT RAISE(ABORT, 'a uid must be a lowercase UUID version 4'); END;
CREATE TRIGGER {t}_never_replaced BEFORE INSERT ON {t} WHEN {clash}
BEGIN SELECT RAISE(ABORT, 'a stored row is never replaced'); END;
CREATE TRIGGER {t}_uid_given AFTER INSERT ON {t} WHEN NEW.uid IS NULL
BEGIN UPDATE {t} SET uid = {NEW_UID} WHERE rowid = NEW.rowid; END;
CREATE TRIGGER {t}_uid_kept BEFORE UPDATE OF uid ON {t}
WHEN (OLD.uid IS NOT NULL AND NEW.uid IS NOT OLD.uid) OR NOT {valid_new}
BEGIN SELECT RAISE(ABORT, 'a uid never changes'); END;
"""


UID_SCHEMA = "".join(f"""
ALTER TABLE {t} ADD COLUMN uid TEXT;
UPDATE {t} SET uid = {NEW_UID} WHERE uid IS NULL;
CREATE UNIQUE INDEX {t}_uid ON {t}(uid);""" + _uid_triggers(t) for t in UID_TABLES) + "PRAGMA user_version = 5;\n"
# Version 6: how a claim renders its source (C1.0d, ADR-068 „Editorial review principle“). ``rendering`` NULL
# means unknown (every claim before v6): a person must judge it. ``attribution`` is the source reference the
# system generated for a verbatim claim; a verbatim claim's text is exactly that reference and the quote.
RENDERINGS = ("woertlich", "sinngemaess", "zusammenfassung", "interpretation", "quellenuebergreifend")
# How a person's own words render their source: every one needs a person's decision to become usable. A person
# always says which one it is (C1.0e): a missing rendering is refused, never taken as a default.
PERSON_RENDERINGS = RENDERINGS[1:]
# Sources whose fields are self-declared register values (a verbatim claim from them may be a Registerangabe).
REGISTER_PROVIDERS = frozenset({"lobbyregister", "lda", "fara", "gleif"})
# What of a claim is its own wording (the columns of ``claims`` the content contract classes as wording, except the
# person's name in ``created_by``): hidden together whenever its text is hidden (#207, Paket 8, aenderung-a-1;
# owner decision 6). ``attribution`` names the title or file name of the quoted original. Stored as before.
CLAIM_OWN_WORDING = ("text", "attribution")
RENDERING_SCHEMA = f"""
ALTER TABLE claims ADD COLUMN rendering TEXT CHECK (rendering IS NULL OR rendering IN {_IN(RENDERINGS)});
ALTER TABLE claims ADD COLUMN attribution TEXT;
PRAGMA user_version = 6;
"""
# C1.1: a person's reason for releasing a claim's text is kept with the release.
RELEASE_NOTE_SCHEMA = """
ALTER TABLE text_releases ADD COLUMN note TEXT NOT NULL DEFAULT '';
PRAGMA user_version = 7;
"""
# Version 8 (C2.1, ADR-076): shares. A share is the decision, made in the scope a claim belongs to, that one
# other workspace may use exactly this claim in exactly this evidence state, for a stated purpose. It holds no
# content: the target reads the claim live from here, and only while the share is not revoked and ``state`` is
# still the claim's current state. What it names never changes (claim, state, target, who, when; triggers); a
# revocation is recorded once and never taken back. ``source_protection``: the protection level of this
# workspace when it shared; ``carried`` 1: the target was less strict then and the operator decided explicitly
# that the stricter level goes with the claim. The purpose and the reason of a revocation are free text and are
# erased with the claim.
UNIQUE_KEYS["shares"] = [("id",), ("uid",)]
SHARE_SCHEMA = f"""
CREATE TABLE shares (
    id INTEGER PRIMARY KEY, uid TEXT,
    claim INTEGER NOT NULL REFERENCES claims(id), state INTEGER NOT NULL REFERENCES evidence_states(id),
    target TEXT NOT NULL CHECK (length(target) = 32 AND target NOT GLOB '*[^0-9a-f]*'),
    purpose TEXT NOT NULL CHECK (length(trim(purpose)) > 0),
    source_protection TEXT NOT NULL CHECK (source_protection IN {_IN(scopes.PROTECTION_LEVELS)}),
    carried INTEGER NOT NULL CHECK (carried IN (0, 1)),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL CHECK (length(trim(created_by)) > 0),
    revoked_at TEXT, revoked_by TEXT, revoked_reason TEXT,
    CHECK ((revoked_at IS NULL) = (revoked_by IS NULL) AND (revoked_at IS NULL) = (revoked_reason IS NULL)));
CREATE UNIQUE INDEX shares_uid ON shares(uid);
CREATE INDEX shares_target ON shares(target);
{_uid_triggers("shares")}
CREATE TRIGGER shares_fixed BEFORE UPDATE ON shares
WHEN NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.state IS NOT OLD.state OR NEW.target IS NOT OLD.target
  OR NEW.source_protection IS NOT OLD.source_protection OR NEW.carried IS NOT OLD.carried
  OR NEW.created_at IS NOT OLD.created_at OR NEW.created_by IS NOT OLD.created_by
  OR (OLD.revoked_at IS NOT NULL AND (NEW.revoked_at IS NOT OLD.revoked_at OR NEW.revoked_by IS NOT OLD.revoked_by))
BEGIN SELECT RAISE(ABORT, 'what a share names never changes, and a revocation is never taken back'); END;
CREATE TRIGGER shares_kept BEFORE DELETE ON shares
BEGIN SELECT RAISE(ABORT, 'a share is revoked, never deleted'); END;
PRAGMA user_version = 8;
""".replace("CREATE TABLE shares", "CREATE TABLE IF NOT EXISTS shares").replace(
    "CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ").replace(
    "CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ").replace("CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ")
# Repeatable: the step creates only what is missing, so a database that already has the table (and is brought
# up from an older version number once more) is left as it is.


def _passages_gain_shares(db) -> None:
    """Version 8 to 9 (C2.2, ADR-077): a passage records the shares it cites (``[[G:<uid>]]``), as it records
    the claims it cites: a JSON list of share uids. Every passage stored so far cites none. The column is
    added only where it is missing, so the step can run again."""
    if "shares" not in {row[1] for row in db.execute("PRAGMA table_info(passages)")}:
        db.execute("ALTER TABLE passages ADD COLUMN shares TEXT NOT NULL DEFAULT '[]'")
    db.execute("PRAGMA user_version = 9")


# Version 10 (C2.2, ADR-077): the bases of a claim. A claim of this workspace may name a share another
# workspace gave it as its basis: exactly that share (its uid) in exactly the evidence state that was shared
# (``state_uid``), from the workspace ``source``. A basis is a condition, not evidence: while a basis of a claim
# may not be used (the share revoked, changed or unavailable), the claim is not usable; with it, the claim is
# exactly as evidenced as its own evidence makes it. What a basis names never changes; it is ended with a
# reason, once, and never deleted. It holds no content of the shared claim.
UNIQUE_KEYS["claim_bases"] = [("id",), ("uid",)]
BASIS_SCHEMA = f"""
CREATE TABLE claim_bases (
    id INTEGER PRIMARY KEY, uid TEXT, claim INTEGER NOT NULL REFERENCES claims(id),
    share TEXT NOT NULL CHECK ({VALID_UID.format(v="share")}),
    state_uid TEXT NOT NULL CHECK ({VALID_UID.format(v="state_uid")}),
    source TEXT NOT NULL CHECK (length(source) = 32 AND source NOT GLOB '*[^0-9a-f]*'),
    at TEXT NOT NULL, actor TEXT NOT NULL CHECK (length(trim(actor)) > 0),
    ended_at TEXT, ended_by TEXT, ended_reason TEXT,
    CHECK ((ended_at IS NULL) = (ended_by IS NULL) AND (ended_at IS NULL) = (ended_reason IS NULL)));
CREATE UNIQUE INDEX claim_bases_uid ON claim_bases(uid);
CREATE INDEX claim_bases_claim ON claim_bases(claim);
CREATE INDEX claim_bases_share ON claim_bases(share);
{_uid_triggers("claim_bases")}
CREATE TRIGGER claim_bases_fixed BEFORE UPDATE ON claim_bases
WHEN NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.share IS NOT OLD.share
  OR NEW.state_uid IS NOT OLD.state_uid OR NEW.source IS NOT OLD.source OR NEW.at IS NOT OLD.at
  OR NEW.actor IS NOT OLD.actor
  OR (OLD.ended_at IS NOT NULL AND (NEW.ended_at IS NOT OLD.ended_at OR NEW.ended_by IS NOT OLD.ended_by))
BEGIN SELECT RAISE(ABORT, 'what a basis names never changes, and its end is never taken back'); END;
CREATE TRIGGER claim_bases_kept BEFORE DELETE ON claim_bases
BEGIN SELECT RAISE(ABORT, 'a basis is ended, never deleted'); END;
""".replace("CREATE TABLE claim_bases", "CREATE TABLE IF NOT EXISTS claim_bases").replace(
    "CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ").replace(
    "CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ").replace("CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ")


def _claims_gain_bases(db) -> None:
    """Version 9 to 10: the table of bases, created only where it is missing (the step can run again)."""
    for statement in sqlite_schema.statements(BASIS_SCHEMA):
        db.execute(statement)
    db.execute("PRAGMA user_version = 10")


# Version 11 (C2.2, ADR-077): ``level``, the strictest protection level that went with the share while it was
# the basis. It stays with the claim after the basis ended; where it cannot be told reliably (a row made before
# this version, a share that could not be read when the basis was ended) the strictest level counts.
BASIS_FIXED = """
CREATE TRIGGER claim_bases_fixed BEFORE UPDATE ON claim_bases
WHEN NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.share IS NOT OLD.share
  OR NEW.state_uid IS NOT OLD.state_uid OR NEW.source IS NOT OLD.source OR NEW.at IS NOT OLD.at
  OR NEW.actor IS NOT OLD.actor
  OR (OLD.ended_at IS NOT NULL AND (NEW.ended_at IS NOT OLD.ended_at OR NEW.ended_by IS NOT OLD.ended_by
                                    OR NEW.level IS NOT OLD.level))
BEGIN SELECT RAISE(ABORT, 'what a basis names never changes, and its end is never taken back'); END;
"""


def _bases_gain_level(db) -> None:
    """Version 10 to 11: the level that stays, added only where missing; the trigger that fixes a basis is
    replaced by the one that fixes the level of an ended basis too (the step can run again)."""
    if "level" not in {row[1] for row in db.execute("PRAGMA table_info(claim_bases)")}:
        db.execute("ALTER TABLE claim_bases ADD COLUMN level TEXT")
    db.execute("DROP TRIGGER IF EXISTS claim_bases_fixed")
    db.execute(BASIS_FIXED)
    db.execute("PRAGMA user_version = 11")


# Version 12 (C2.2, ADR-077): ending a basis frees nothing by itself. A claim with an ended basis is usable again
# only after a person decided, with a reason, that it stands without that basis, and the decision holds for
# exactly the evidence state of the claim it was made for (``state_uid``): when the claim's evidence state
# changes, a person decides anew. Every decision is a row of its own and stays: never changed, never deleted.
UNIQUE_KEYS["basis_releases"] = [("id",), ("uid",)]
RELEASE_SCHEMA = f"""
CREATE TABLE basis_releases (
    id INTEGER PRIMARY KEY, uid TEXT, basis INTEGER NOT NULL REFERENCES claim_bases(id),
    claim INTEGER NOT NULL REFERENCES claims(id),
    state_uid TEXT NOT NULL CHECK ({VALID_UID.format(v="state_uid")}),
    at TEXT NOT NULL, actor TEXT NOT NULL CHECK (length(trim(actor)) > 0), reason TEXT NOT NULL);
CREATE UNIQUE INDEX basis_releases_uid ON basis_releases(uid);
CREATE INDEX basis_releases_claim ON basis_releases(claim);
{_uid_triggers("basis_releases")}
CREATE TRIGGER basis_releases_fixed BEFORE UPDATE ON basis_releases
WHEN NEW.id IS NOT OLD.id OR NEW.basis IS NOT OLD.basis OR NEW.claim IS NOT OLD.claim
  OR NEW.state_uid IS NOT OLD.state_uid OR NEW.at IS NOT OLD.at OR NEW.actor IS NOT OLD.actor
BEGIN SELECT RAISE(ABORT, 'a decision after the end of a basis is never changed'); END;
CREATE TRIGGER basis_releases_kept BEFORE DELETE ON basis_releases
BEGIN SELECT RAISE(ABORT, 'a decision after the end of a basis is never deleted'); END;
""".replace("CREATE TABLE basis_releases", "CREATE TABLE IF NOT EXISTS basis_releases").replace(
    "CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ").replace(
    "CREATE INDEX ", "CREATE INDEX IF NOT EXISTS ").replace("CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ")


def _bases_gain_releases(db) -> None:
    """Version 11 to 12: the table of decisions, created only where missing. A database of an interim state of
    this step kept one decision in columns of ``claim_bases``; such a decision is taken over once, as it was
    recorded, and the trigger of ``claim_bases`` is the current one (the step can run again)."""
    for statement in sqlite_schema.statements(RELEASE_SCHEMA):
        db.execute(statement)
    if "released_at" in {row[1] for row in db.execute("PRAGMA table_info(claim_bases)")}:
        db.execute("INSERT INTO basis_releases (basis, claim, state_uid, at, actor, reason) "
                   "SELECT b.id, b.claim, b.released_state, b.released_at, b.released_by, b.released_reason "
                   "FROM claim_bases b WHERE b.released_at IS NOT NULL AND NOT EXISTS "
                   "(SELECT 1 FROM basis_releases r WHERE r.basis = b.id AND r.at = b.released_at)")
    db.execute("DROP TRIGGER IF EXISTS claim_bases_fixed")
    db.execute(BASIS_FIXED)
    db.execute("PRAGMA user_version = 12")


# Version 13 (C2.3, ADR-078): collections. A collection (``dossier`` or ``buch``) is an ordered list of references
# to immutable article versions of this workspace; it holds no text of its own. Every change is a new version
# (``parts``: the ordered references with the SHA-256 of each article version; ``sha256``: of kind, title and
# parts in their order). An approval is an event bound to that SHA-256 and a purpose. Nothing here is ever
# changed or deleted.
COLLECTION_KINDS = ("dossier", "buch")
COLLECTION_TABLES = ("collections", "collection_versions", "collection_events", "collection_exports")
UNIQUE_KEYS["collections"] = [("id",), ("uid",), ("slug",)]
UNIQUE_KEYS["collection_versions"] = [("id",), ("uid",), ("collection", "number")]
UNIQUE_KEYS["collection_events"] = [("id",), ("uid",)]
UNIQUE_KEYS["collection_exports"] = [("id",), ("uid",)]
COLLECTION_SCHEMA = f"""
CREATE TABLE collections (
    id INTEGER PRIMARY KEY, uid TEXT, slug TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('dossier', 'buch')), title TEXT NOT NULL,
    created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE collection_versions (
    id INTEGER PRIMARY KEY, uid TEXT, collection INTEGER NOT NULL REFERENCES collections(id),
    number INTEGER NOT NULL, title TEXT NOT NULL, parts TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL, UNIQUE (collection, number));
CREATE TABLE collection_events (
    id INTEGER PRIMARY KEY, uid TEXT, version INTEGER NOT NULL REFERENCES collection_versions(id),
    status TEXT NOT NULL CHECK (status IN ('approved', 'withdrawn')), note TEXT NOT NULL DEFAULT '',
    purpose TEXT NOT NULL DEFAULT '', version_sha256 TEXT NOT NULL, binding TEXT NOT NULL DEFAULT '{{}}',
    at TEXT NOT NULL, actor TEXT NOT NULL,
    CHECK ((status = 'approved') = (length(trim(purpose)) > 0)));
CREATE TABLE collection_exports (
    id INTEGER PRIMARY KEY, uid TEXT, collection INTEGER NOT NULL REFERENCES collections(id),
    version INTEGER NOT NULL REFERENCES collection_versions(id), purpose TEXT NOT NULL, out_dir TEXT NOT NULL,
    manifest_sha256 TEXT NOT NULL, manifest TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE UNIQUE INDEX collections_uid ON collections(uid);
CREATE UNIQUE INDEX collection_versions_uid ON collection_versions(uid);
CREATE UNIQUE INDEX collection_events_uid ON collection_events(uid);
CREATE UNIQUE INDEX collection_exports_uid ON collection_exports(uid);
{"".join(_uid_triggers(t) for t in COLLECTION_TABLES)}
CREATE TRIGGER collections_fixed BEFORE UPDATE OF id, slug, kind, created_at, created_by ON collections
BEGIN SELECT RAISE(ABORT, 'a collection keeps its name and kind'); END;
CREATE TRIGGER collection_versions_fixed BEFORE UPDATE OF id, collection, number, title, parts, sha256, created_at,
    created_by ON collection_versions
BEGIN SELECT RAISE(ABORT, 'a version of a collection never changes'); END;
CREATE TRIGGER collection_events_fixed BEFORE UPDATE OF id, version, status, purpose, version_sha256, binding, at,
    actor ON collection_events
BEGIN SELECT RAISE(ABORT, 'an approval or withdrawal of a collection never changes'); END;
CREATE TRIGGER collection_exports_fixed BEFORE UPDATE OF id, collection, version, purpose, out_dir, manifest_sha256,
    at, actor ON collection_exports
BEGIN SELECT RAISE(ABORT, 'a recorded export of a collection never changes'); END;
CREATE TRIGGER collections_kept BEFORE DELETE ON collections
BEGIN SELECT RAISE(ABORT, 'a collection is never deleted'); END;
CREATE TRIGGER collection_versions_kept BEFORE DELETE ON collection_versions
BEGIN SELECT RAISE(ABORT, 'a version of a collection is never deleted'); END;
CREATE TRIGGER collection_events_kept BEFORE DELETE ON collection_events
BEGIN SELECT RAISE(ABORT, 'an approval or withdrawal of a collection is never deleted'); END;
CREATE TRIGGER collection_exports_kept BEFORE DELETE ON collection_exports
BEGIN SELECT RAISE(ABORT, 'a recorded export of a collection is never deleted'); END;
""".replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ").replace(
    "CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ").replace(
    "CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ")


def _collections(db) -> None:
    """Version 12 to 13: the tables of collections, created only where missing (the step can run again)."""
    for statement in sqlite_schema.statements(COLLECTION_SCHEMA):
        db.execute(statement)
    db.execute("PRAGMA user_version = 13")


# Version 15 (K3a, #198 section 4.2): indexes for the lookups by a key that had none, so a single check does not go
# through a whole table that grows with the holdings. Indexes only: no table, column, trigger or row changes.
LOOKUP_INDEXES = """
CREATE INDEX IF NOT EXISTS blocks_target ON blocks(target_kind, target_id);
CREATE INDEX IF NOT EXISTS text_releases_claim ON text_releases(claim);
CREATE INDEX IF NOT EXISTS verifications_evidence ON verifications(evidence);
CREATE INDEX IF NOT EXISTS claims_supersedes ON claims(supersedes);
CREATE INDEX IF NOT EXISTS text_versions_original ON text_versions(original_sha256);
CREATE INDEX IF NOT EXISTS article_events_version ON article_events(version);
CREATE INDEX IF NOT EXISTS collection_events_version ON collection_events(version);
CREATE INDEX IF NOT EXISTS shares_claim ON shares(claim);
CREATE INDEX IF NOT EXISTS claims_case ON claims(case_name);
"""


def _lookup_indexes(db) -> None:
    """Version 14 to 15: the indexes of ``LOOKUP_INDEXES``, created only where missing. The step must be able to
    run again on a database that has them: ``erasure.install`` (13 to 14) is repeatable and always leaves the
    version at 14, so wherever it is run again on a current database this step follows at the next opening."""
    for statement in sqlite_schema.statements(LOOKUP_INDEXES):
        db.execute(statement)
    db.execute("PRAGMA user_version = 15")


# Version 16 (K3a, #198; ADR-068, addendum of 6 December 2026). The step is a list of parts (``SCHEMA_16``), each of
# which looks at the database first and does nothing where its work is done: so the step can run again on a
# database that has it (``erasure.install`` sets the version back to 14), and a part added later runs on a
# database that already has the earlier parts.
#
# Part 1, ``text_versions``: the representation becomes part of a text version's identity, and each text version
# says what the program that read the PDF reported (finding B-21).
#
# - Identity: (text SHA-256, original SHA-256, field, representation). An HTML original without markup has the
#   same text as its page source; with the key of schema 1 its older page-source version stood in the way of
#   today's HTML text version for ever. Text versions of different representations may name one text file
#   (``wissen/texte/<sha>.txt``), as text versions of different originals with the same text always could.
# - Diagnostics of the parser, counted by class and never kept as text (``documents.source_text``): three
#   states that are never merged. All six columns NULL: nothing is known (every text version made before this
#   step, every one not read by pdftotext). Otherwise every one is a number, and ``possibly_incomplete`` is 1
#   exactly when a diagnostic line was counted or the stream was not read whole (``diag_complete`` 0: the counts
#   are lower bounds). The CHECK holds that; no column takes free text. None of the states shows that the text is
#   complete. What failed attempts to gain a text leave is not kept here (a table of its own, a later part).
#
# SQLite cannot change a table's UNIQUE rule, so the table is made anew inside the migration's transaction. The
# columns of schema 15 keep their order, the new ones follow ``uid``.
TEXT_VERSION_COLUMNS = ("id", "sha256", "original_sha256", "retrieval_id", "pointer", "representation", "tool",
                        "tool_version", "chars", "pages", "created_at", "created_by", "uid")
DIAGNOSTIC_COUNTS = tuple(texts.DIAGNOSTIC_COUNTS.values())
DIAGNOSTIC_COLUMNS = texts.DIAGNOSTIC_COLUMNS
_COUNTED = " AND ".join(f"typeof({c}) = 'integer' AND {c} >= 0" for c in DIAGNOSTIC_COUNTS)
TEXT_VERSIONS_16 = f"""
CREATE TABLE text_versions (
    id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, original_sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '', representation TEXT NOT NULL, tool TEXT NOT NULL, tool_version TEXT NOT NULL,
    chars INTEGER NOT NULL, pages INTEGER, created_at TEXT NOT NULL, created_by TEXT NOT NULL, uid TEXT,
    diag_syntax_errors INTEGER, diag_internal_errors INTEGER, diag_syntax_warnings INTEGER, diag_other INTEGER,
    diag_complete INTEGER, possibly_incomplete INTEGER,
    UNIQUE (sha256, original_sha256, pointer, representation),
    CHECK (({" AND ".join(f"{c} IS NULL" for c in DIAGNOSTIC_COLUMNS)})
        OR ({_COUNTED}
            AND typeof(diag_complete) = 'integer' AND diag_complete IN (0, 1)
            AND typeof(possibly_incomplete) = 'integer'
            AND possibly_incomplete = ({" + ".join(DIAGNOSTIC_COUNTS)} > 0 OR diag_complete = 0))));
"""
# Everything that hangs on the table and goes with it when it is dropped: the unique index of the uid (schema 5),
# the lookup index of schema 15, and the four triggers of ``_uid_triggers`` with the key of ``UNIQUE_KEYS``.
TEXT_VERSIONS_16_AROUND = ("CREATE UNIQUE INDEX text_versions_uid ON text_versions(uid);\n"
                           "CREATE INDEX text_versions_original ON text_versions(original_sha256);"
                           + _uid_triggers("text_versions"))
_TEXT_VERSIONS_COPY = "text_versions_before_16"


def _flat(sql: str | None) -> str:
    return " ".join((sql or "").split()).rstrip(";").rstrip()


def _text_versions_16(db) -> None:
    """Part 1 of the step to 16: ``text_versions`` in the shape of ``TEXT_VERSIONS_16`` with every row it held,
    no value changed (id, uid, checksums, representation, tool and times as they were; the new columns NULL:
    nothing is known about a text version made before), and its indexes and triggers as a database made from
    nothing has them.

    Nothing is done to a table that has the shape already; what is missing around it is made, what differs is
    made again. Otherwise, in the transaction of the migration: the rows are copied aside, the table is dropped
    and made anew, the rows are put back and compared with the copy, the copy is dropped. ``evidence`` refers to
    the table by a foreign key, and foreign keys cannot be switched off inside a transaction; they are deferred
    for this transaction instead (``defer_foreign_keys``, which SQLite sets back at its end): dropping the table
    counts every reference to it as open, putting each row back closes them again, and the ``COMMIT`` fails if
    one stayed open. ``foreign_key_check`` is asked here as well. Any error rolls the whole migration back."""
    def stored(kind: str, name: str):
        row = db.execute("SELECT sql FROM sqlite_master WHERE type = ? AND name = ?", (kind, name)).fetchone()
        return row[0] if row else None

    if _flat(stored("table", "text_versions")) != _flat(TEXT_VERSIONS_16):
        present = [r[1] for r in db.execute("PRAGMA table_info(text_versions)")]
        if tuple(present) != TEXT_VERSION_COLUMNS:
            raise RuntimeError(f"text_versions has unexpected columns ({', '.join(present)}); it is not rebuilt")
        if stored("table", _TEXT_VERSIONS_COPY) is not None:
            raise RuntimeError(f"a table {_TEXT_VERSIONS_COPY} exists; text_versions is not rebuilt")
        columns = ", ".join(TEXT_VERSION_COLUMNS)
        db.execute("PRAGMA defer_foreign_keys = ON")
        db.execute(f"CREATE TABLE {_TEXT_VERSIONS_COPY} AS SELECT {columns} FROM text_versions ORDER BY id")
        db.execute("DROP TABLE text_versions")          # its indexes and triggers go with it
        db.execute(TEXT_VERSIONS_16)
        db.execute(f"INSERT INTO text_versions ({columns}) SELECT {columns} FROM {_TEXT_VERSIONS_COPY} ORDER BY id")
        lost = db.execute(f"SELECT (SELECT count(*) FROM {_TEXT_VERSIONS_COPY}) - (SELECT count(*) FROM text_versions), "
                          f"(SELECT count(*) FROM (SELECT {columns} FROM {_TEXT_VERSIONS_COPY} EXCEPT "
                          f"SELECT {columns} FROM text_versions))").fetchone()
        if tuple(lost) != (0, 0):
            raise RuntimeError("text_versions: the rebuilt table does not hold every row as it was")
        db.execute(f"DROP TABLE {_TEXT_VERSIONS_COPY}")
    for statement in sqlite_schema.statements(TEXT_VERSIONS_16_AROUND):
        kind, name = re.match(r"\s*CREATE (?:UNIQUE )?(INDEX|TRIGGER) (\w+)", statement).groups()
        found = stored(kind.lower(), name)
        if found is not None and _flat(found) != _flat(statement):
            db.execute(f"DROP {kind} {name}")
            found = None
        if found is None:
            db.execute(statement)
    broken = db.execute("PRAGMA foreign_key_check").fetchall()
    if broken:
        raise RuntimeError(f"text_versions: {len(broken)} reference(s) to a row that is missing after the rebuild")


# Part 2 of the step to 16: text extractions that failed. One row for an original, a field of it and the
# representation that was tried (known before anything is gained: ``source_text.form_of``), holding the reason as a
# code of a closed set (``texts.FAILURES``) and structured values only: the one figure of the code (a limit, a
# return code, a signal), the tool and its version, the time and who asked. Nothing an original or a child process
# wrote, no message, no path. It is a state, not a stored object: the last attempt replaces the one before, a
# text version of the same key ends it, and it goes with its original. So it has no uid and no triggers that keep
# it; two triggers hold the one rule that a failure never stands beside a text version of its key:
# ``text_failures_not_beside_a_text_version`` refuses such a row (an attempt that failed while another one
# succeeded is not recorded), ``text_versions_end_failure`` removes the row with the INSERT of the text version,
# in its transaction.
_QUOTED = lambda values: ", ".join("'" + value.replace("'", "''") + "'" for value in values)  # noqa: E731
_FAILURE_KEY = ("original_sha256 = NEW.original_sha256 AND pointer = NEW.pointer AND "
                "representation = NEW.representation")
TEXT_FAILURE_COLUMNS = ("id", "original_sha256", "pointer", "representation", "code", "number", "tool",
                        "tool_version", "at", "actor")
TEXT_FAILURES_16 = f"""
CREATE TABLE text_failures (
    id INTEGER PRIMARY KEY,
    original_sha256 TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '',
    representation TEXT NOT NULL,
    code TEXT NOT NULL,
    number,
    tool TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    UNIQUE (original_sha256, pointer, representation),
    CHECK (code IN ({_QUOTED(texts.FAILURE_CODES)})),
    CHECK (number IS NULL OR typeof(number) IN ('integer', 'real')),
    CHECK (tool IN ({_QUOTED(texts.TOOLS)})),
    CHECK (typeof(original_sha256) = 'text' AND length(original_sha256) = 64
           AND original_sha256 NOT GLOB '*[^0-9a-f]*'),
    CHECK (typeof(pointer) = 'text' AND typeof(representation) = 'text' AND typeof(tool_version) = 'text'
           AND typeof(at) = 'text' AND typeof(actor) = 'text'),
    CHECK (representation IN ({_QUOTED((source_text.PDF_TEXT, source_text.HTML_TEXT, source_text.PAGE_SOURCE))})
           OR representation = 'JSON field ' || CASE pointer WHEN '' THEN '/text' ELSE pointer END),
    CHECK (at GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]*'
           AND length(at) <= 40),
    CHECK (length(tool_version) <= 200 AND length(pointer) <= 1000)
)"""
TEXT_FAILURES_16_AROUND = f"""
CREATE TRIGGER text_failures_not_beside_a_text_version BEFORE INSERT ON text_failures
WHEN EXISTS (SELECT 1 FROM text_versions WHERE {_FAILURE_KEY})
BEGIN SELECT RAISE(ABORT, 'a text version of this original, field and representation is stored'); END;
CREATE TRIGGER text_failures_key_kept BEFORE UPDATE OF original_sha256, pointer, representation ON text_failures
WHEN NEW.original_sha256 IS NOT OLD.original_sha256 OR NEW.pointer IS NOT OLD.pointer
     OR NEW.representation IS NOT OLD.representation
BEGIN SELECT RAISE(ABORT, 'the key of a failed text extraction is not changed'); END;
CREATE TRIGGER text_versions_end_failure AFTER INSERT ON text_versions
BEGIN DELETE FROM text_failures WHERE {_FAILURE_KEY}; END;
"""
_TEXT_FAILURES_COPY = "text_failures_before_16"
# Asked at every opening (``sqlite_schema.complete``): per table of the step the wording it must have. One look
# into the schema table for each (``sqlite_master``, a handful of rows), so the cost does not depend on what is
# stored. A table lacks when it is missing **or stored in another wording**: the set of codes is part of the
# wording (a CHECK), so a database that reached 16 with an earlier set gets today's when it is next opened for
# writing (``_text_failures_16`` makes the table anew with its rows), and is refused until then by whoever only
# reads. SQLite keeps the wording of a ``CREATE TABLE`` as it was given, so the comparison (``_flat``) is exact.
# The comparison knows no direction: a database written by a **later** version of the program with more codes
# is made anew in this version's wording as well, and that fails (and is rolled back, at every opening) while a
# row with a code unknown here is stored. Going back to an older program is not supported by this.
_SCHEMA_16_PROBES = (("text_failures", TEXT_FAILURES_16),)


def _text_failures_16(db) -> None:
    """Part 2 of the step to 16: the table ``text_failures`` in the wording of ``TEXT_FAILURES_16`` and its
    triggers. Nothing is done to what is there in that wording. A table of another wording (an earlier set of
    codes) is made anew with every row it held, inside the transaction of the caller; a row the new wording
    refuses fails the step, which is then rolled back whole. No other table refers to this one."""
    def stored(kind: str, name: str):
        row = db.execute("SELECT sql FROM sqlite_master WHERE type = ? AND name = ?", (kind, name)).fetchone()
        return row[0] if row else None

    found = stored("table", "text_failures")
    if found is None:
        db.execute(TEXT_FAILURES_16)
    elif _flat(found) != _flat(TEXT_FAILURES_16):
        present = [r[1] for r in db.execute("PRAGMA table_info(text_failures)")]
        if tuple(present) != TEXT_FAILURE_COLUMNS:
            raise RuntimeError(f"text_failures has unexpected columns ({', '.join(present)}); it is not rebuilt")
        if stored("table", _TEXT_FAILURES_COPY) is not None:
            raise RuntimeError(f"a table {_TEXT_FAILURES_COPY} exists; text_failures is not rebuilt")
        columns = ", ".join(TEXT_FAILURE_COLUMNS)
        db.execute(f"CREATE TABLE {_TEXT_FAILURES_COPY} AS SELECT {columns} FROM text_failures ORDER BY id")
        db.execute("DROP TABLE text_failures")          # its own triggers go with it
        db.execute(TEXT_FAILURES_16)
        db.execute(f"INSERT INTO text_failures ({columns}) SELECT {columns} FROM {_TEXT_FAILURES_COPY} ORDER BY id")
        db.execute(f"DROP TABLE {_TEXT_FAILURES_COPY}")
    for statement in sqlite_schema.statements(TEXT_FAILURES_16_AROUND):
        name = re.match(r"\s*CREATE TRIGGER (\w+)", statement).group(1)
        found = stored("trigger", name)
        if found is not None and _flat(found) != _flat(statement):
            db.execute(f"DROP TRIGGER {name}")
            found = None
        if found is None:
            db.execute(statement)


# The parts of the step to 16, in their order. Each can run on a database that has it. A database that reached
# version 16 with fewer parts gets the others when it is next opened for writing (``_lacks_of_16``).
SCHEMA_16 = (_text_versions_16, _text_failures_16)


def _lacks_of_16(db) -> bool:
    """Whether a database at version 16 lacks a part of the step: a table of ``_SCHEMA_16_PROBES`` is missing
    or has another wording than today's (an earlier set of failure codes)."""
    if SCHEMA_VERSION < 16:         # a store held at an earlier version (tests of the earlier steps)
        return False
    for table, wording in _SCHEMA_16_PROBES:
        found = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
        if found is None or _flat(found[0]) != _flat(wording):
            return True
    return False


def _schema_16(db) -> None:
    """Version 15 to 16: every part of ``SCHEMA_16``, then the version."""
    for part in SCHEMA_16:
        part(db)
    db.execute("PRAGMA user_version = 16")


# Version 17 (#204, ADR-081): a fingerprint of the beginning of every claim text and quote, so that hidden wording
# is looked for from the text that is checked (``Articles._hidden_texts``) and not by reading every claim and quote.
# ``mark``: the fingerprint (``wording_mark``), ``MARK_SHORT`` for a text too short to count as repeated wording, or
# NULL while it is not computed. The triggers keep the table true to the texts by themselves: whatever writes or
# changes a text leaves its mark NULL, whatever empties or deletes it removes the row (the mark is derived from the
# wording and goes with it, ADR-080). The marks are computed before the writing transaction commits and at the next
# opening for writing (``_fill_marks``); a mark that is NULL when hidden wording is asked for refuses the question.
WORDING_MARKS = """
CREATE TABLE IF NOT EXISTS wording_marks (
    kind TEXT NOT NULL CHECK (kind IN ('claim', 'quote')),
    id INTEGER NOT NULL,
    mark INTEGER,
    PRIMARY KEY (kind, id)
);
CREATE INDEX IF NOT EXISTS wording_marks_mark ON wording_marks(mark);
CREATE INDEX IF NOT EXISTS wording_marks_pending ON wording_marks(kind, id) WHERE mark IS NULL;
CREATE TABLE IF NOT EXISTS wording_marks_procedure (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    procedure TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS claims_mark_new AFTER INSERT ON claims
BEGIN
    INSERT OR REPLACE INTO wording_marks (kind, id, mark) SELECT 'claim', NEW.id, NULL WHERE COALESCE(NEW.text, '') != '';
END;
CREATE TRIGGER IF NOT EXISTS claims_mark_changed AFTER UPDATE OF text ON claims
BEGIN
    DELETE FROM wording_marks WHERE kind = 'claim' AND id = OLD.id;
    INSERT OR REPLACE INTO wording_marks (kind, id, mark) SELECT 'claim', NEW.id, NULL WHERE COALESCE(NEW.text, '') != '';
END;
CREATE TRIGGER IF NOT EXISTS claims_mark_gone AFTER DELETE ON claims
BEGIN
    DELETE FROM wording_marks WHERE kind = 'claim' AND id = OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS evidence_mark_new AFTER INSERT ON evidence
BEGIN
    INSERT OR REPLACE INTO wording_marks (kind, id, mark)
    SELECT 'quote', NEW.id, NULL WHERE NEW.kind = 'quote' AND COALESCE(NEW.quote, '') != '';
END;
CREATE TRIGGER IF NOT EXISTS evidence_mark_changed AFTER UPDATE OF quote, kind ON evidence
BEGIN
    DELETE FROM wording_marks WHERE kind = 'quote' AND id = OLD.id;
    INSERT OR REPLACE INTO wording_marks (kind, id, mark)
    SELECT 'quote', NEW.id, NULL WHERE NEW.kind = 'quote' AND COALESCE(NEW.quote, '') != '';
END;
CREATE TRIGGER IF NOT EXISTS evidence_mark_gone AFTER DELETE ON evidence
BEGIN
    DELETE FROM wording_marks WHERE kind = 'quote' AND id = OLD.id;
END;
"""
MARK_SHORT = -1
MARK_TABLES = ("wording_marks", "wording_marks_procedure")
# How a mark is made. A database whose marks were made another way (another length, another Unicode table of the
# Python that wrote them: ``str.casefold`` follows it) gets them anew at its next opening for writing, and answers
# no question about hidden wording until then.
# 2: the mark is made of the beginning of the wording's core, ``MARK_CHARS`` long (#207, Paket 2b).
# 3: wordings are compared as the page shows them: Markdown markup left out, Unicode NFC (#207, Paket 2c).
MARK_PROCEDURE = (f"3:sha256/8:visible-nfc-markdown-nfc-whitespace-casefold:core:{erasure.MARK_CHARS}:"
                  f"{MIN_REUSE_CHARS}:unicode-{unicodedata.unidata_version}")
repeats = erasure.repeats


# Wordings are compared as the page shows them (#207, Paket 2c): the rule lives in ``erasure``, which the deletion
# reads it from as well.
visible_text, wording_norm, text_norm = erasure.visible_text, erasure.wording_norm, erasure.text_norm


def _mark_of(beginning: str) -> int:
    return int.from_bytes(hashlib.sha256(beginning.encode("utf-8")).digest()[:8], "big") >> 1


def wording_mark(text: str) -> int:
    """The fingerprint of a claim text or quote: of the first ``MARK_CHARS`` characters of the core of its
    normalized form (``erasure.wording_core``), or of the wording itself where the core is shorter;
    ``MARK_SHORT`` for a text shorter than ``MIN_REUSE_CHARS`` (it never counts as repeated wording). Every text
    that repeats the wording (``repeats``) has a place that begins with these characters."""
    normalized = wording_norm(text)
    if len(normalized) < MIN_REUSE_CHARS:
        return MARK_SHORT
    core = erasure.wording_core(normalized)
    return _mark_of((core if len(core) >= erasure.MARK_CHARS else normalized)[:erasure.MARK_CHARS])


def marks_within(normalized: str) -> set[int]:
    """The fingerprints of every place of a normalized text at which a wording could begin. A wording occurs in
    the text only if the fingerprint of its beginning is among these."""
    size = erasure.MARK_CHARS
    spans = {normalized[i:i + size] for i in range(len(normalized) - size + 1)}
    return {_mark_of(span) for span in spans}


def _fill_marks(db) -> None:
    """Compute every mark that is not computed (inside the transaction of the caller)."""
    for kind, column, table in (("claim", "text", "claims"), ("quote", "quote", "evidence")):
        rows = db.execute(f"SELECT m.id, t.{column} FROM wording_marks m JOIN {table} t ON t.id = m.id "
                          "WHERE m.kind = ? AND m.mark IS NULL", (kind,)).fetchall()
        db.executemany("UPDATE wording_marks SET mark = ? WHERE kind = ? AND id = ?",
                       [(wording_mark(text), kind, number) for number, text in rows])
    # a mark without its text (never made by the triggers) is no mark of anything
    db.execute("DELETE FROM wording_marks WHERE mark IS NULL")


def _marks_17(db) -> None:
    """Version 16 to 17, and the same work at any later opening for writing (``_lacks_marks``): the table, its
    indexes and triggers where missing; a row for every claim text and quote that has none; every mark anew if
    the procedure is not today's; every mark that is not computed."""
    for statement in sqlite_schema.statements(WORDING_MARKS):
        db.execute(statement)
    found = db.execute("SELECT procedure FROM wording_marks_procedure WHERE id = 1").fetchone()
    if found is None or found[0] != MARK_PROCEDURE:
        db.execute("DELETE FROM wording_marks")
        db.execute("INSERT OR IGNORE INTO wording_marks (kind, id, mark) SELECT 'claim', id, NULL FROM claims "
                   "WHERE COALESCE(text, '') != ''")
        db.execute("INSERT OR IGNORE INTO wording_marks (kind, id, mark) SELECT 'quote', id, NULL FROM evidence "
                   "WHERE kind = 'quote' AND COALESCE(quote, '') != ''")
        db.execute("INSERT OR REPLACE INTO wording_marks_procedure (id, procedure) VALUES (1, ?)", (MARK_PROCEDURE,))
    _fill_marks(db)


def _mark_problems(db) -> list[str]:
    """Every claim text and quote whose stored mark is not the mark of its text, and every mark without a text
    (``knowledge verify``; #204). Reads every text: for the check on request, never for a page. No wording in
    the lines."""
    if SCHEMA_VERSION < 17:
        return []
    problems = []
    for kind, column, table, where in (("claim", "text", "claims", ""), ("quote", "quote", "evidence", "WHERE t.kind = 'quote'")):
        for number, text, mark, has in db.execute(
                f"SELECT t.id, t.{column}, m.mark, m.id IS NOT NULL FROM {table} t LEFT JOIN wording_marks m "
                f"ON m.kind = '{kind}' AND m.id = t.id {where}"):
            expected = wording_mark(text) if text else None
            if (mark if has else None) != expected:
                problems.append(f"{kind} {number}: the mark of its wording is {'missing' if not has else 'wrong'} "
                                "('knowledge migrate' makes the marks anew)")
        for (number,) in db.execute(f"SELECT m.id FROM wording_marks m LEFT JOIN {table} t ON t.id = m.id "
                                    "WHERE m.kind = ? AND t.id IS NULL", (kind,)):
            problems.append(f"{kind} {number}: a mark without its text ('knowledge migrate' makes the marks anew)")
    return problems


def _schema_17(db) -> None:
    _marks_17(db)
    db.execute("PRAGMA user_version = 17")


MARK_KINDS = (("claim", "text", "claims", ""), ("quote", "quote", "evidence", "AND t.kind = 'quote'"))


def _marks_unreadable(error: sqlite3.Error) -> StoreError:
    """The refusal for marks whose tables cannot be read (one dropped, say): ``store_unavailable``, never the raw
    error of the database (#207 Paket 12, owner decision 8 of 19.12.2026). The name of the error, not its text."""
    return StoreError("store_unavailable", f"the marks of the wordings cannot be read "
                                           f"({getattr(error, 'sqlite_errorname', None) or type(error).__name__})")


def marks_open(db) -> tuple[str, ...]:
    """The kinds of wording (``claim``, ``quote``) whose marks cannot be relied on now: one is not computed, or they
    were made by another procedure (then both); empty if none. Three looks by an index and a primary key, so the
    cost does not depend on what is stored. Marks whose tables cannot be read are ``StoreError("store_unavailable")``
    (#207 Paket 12)."""
    try:
        found = db.execute("SELECT procedure FROM wording_marks_procedure WHERE id = 1").fetchone()
        if found is None or found[0] != MARK_PROCEDURE:
            return tuple(kind for kind, *_ in MARK_KINDS)
        return tuple(kind for kind, *_ in MARK_KINDS if db.execute(
            "SELECT 1 FROM wording_marks WHERE kind = ? AND mark IS NULL LIMIT 1", (kind,)).fetchone() is not None)
    except sqlite3.OperationalError as error:
        raise _marks_unreadable(error) from None


def marks_missing(db) -> tuple[str, ...]:
    """The kinds of wording (``claim``, ``quote``) of which a text has no row among the marks at all; empty if none
    (#207 Paket 12, owner decision 8 of 19.12.2026). ``marks_open`` does not see such a row, and a hidden wording
    without its mark would be overlooked by every check that looks wordings up by their marks. Reads every text's
    key once (up to the first one missing): asked before an approval and before every output to third parties,
    never for a page. ``StoreError("store_unavailable")`` if the marks cannot be read."""
    try:
        return tuple(kind for kind, column, table, where in MARK_KINDS if db.execute(
            f"SELECT 1 FROM {table} t WHERE COALESCE(t.{column}, '') != '' {where} AND NOT EXISTS "
            f"(SELECT 1 FROM wording_marks m WHERE m.kind = '{kind}' AND m.id = t.id) LIMIT 1").fetchone())
    except sqlite3.OperationalError as error:
        raise _marks_unreadable(error) from None


def marks_wanting(db) -> str | None:
    """One line if the marks of the wordings of the knowledge database ``db`` cannot be relied on for an approval or
    an output to third parties (``marks_missing``, then ``marks_open``), naming the kinds; else None. No wording."""
    if SCHEMA_VERSION < 17 or sqlite_schema.version(db) < 17:
        return None
    wanting = dict.fromkeys(marks_missing(db) + marks_open(db))
    if not wanting:
        return None
    named = " and ".join({"claim": "claims", "quote": "quotes"}[kind] for kind in wanting)
    return f"the marks of the wordings of {named} are not complete ('knowledge migrate' makes them anew)"


def passing_on_marks(name: str, db) -> str | None:
    """For ``store_check.before_passing_on``: the marks of the own knowledge database (``marks_wanting``)."""
    return marks_wanting(db) if name == "wissen.sqlite3" else None


def _lacks_marks(db) -> bool:
    if SCHEMA_VERSION < 17:         # a store held at an earlier version (tests of the earlier steps)
        return False
    return marks_open(db)


# Version 18 (#207, owner decision 5, accepted 17.12.2026, details of 18.12.2026): the way back from a corrected
# version. A corrected version (``claims.supersedes``) still replaces the claim it corrects at once, and nothing
# ends that by itself: rejecting, blocking or deleting the successor leaves it as it is. A person may end one such
# replacement explicitly; the decision is a row of its own (who, when, a reason of the fixed set
# ``SUPERSESSION_END_REASONS``, never free text, so nothing of it is wording but the person's name), and it stays:
# never changed, never deleted, given once per pair. The successor keeps everything it has; the claim it corrected
# is not superseded by it any more and gets a new evidence state, so no earlier decision and no approval of an
# article comes back by itself (``KnowledgeStore.end_supersession``). The database itself refuses a row for a
# pair in which the successor does not correct the claim.
SUPERSESSION_END_REASONS = ("korrektur_irrtuemlich", "falsche_aussage_ersetzt", "korrektur_verworfen",
                            "eigenstaendige_aussage")
UNIQUE_KEYS["supersession_ends"] = [("id",), ("uid",), ("claim", "successor")]
SUPERSESSION_ENDS = f"""
CREATE TABLE supersession_ends (
    id INTEGER PRIMARY KEY, uid TEXT,
    claim INTEGER NOT NULL REFERENCES claims(id), successor INTEGER NOT NULL REFERENCES claims(id),
    reason TEXT NOT NULL CHECK (reason IN {_IN(SUPERSESSION_END_REASONS)}),
    at TEXT NOT NULL, actor TEXT NOT NULL CHECK (length(trim(actor)) > 0),
    UNIQUE (claim, successor), CHECK (claim != successor));
CREATE UNIQUE INDEX supersession_ends_uid ON supersession_ends(uid);
{_uid_triggers("supersession_ends")}
CREATE TRIGGER supersession_ends_of_a_correction BEFORE INSERT ON supersession_ends
WHEN NOT EXISTS (SELECT 1 FROM claims WHERE id = NEW.successor AND supersedes = NEW.claim)
BEGIN SELECT RAISE(ABORT, 'only the replacement of a claim by its corrected version is ended'); END;
CREATE TRIGGER supersession_ends_fixed BEFORE UPDATE OF id, claim, successor, reason, at ON supersession_ends
WHEN NEW.id IS NOT OLD.id OR NEW.claim IS NOT OLD.claim OR NEW.successor IS NOT OLD.successor
  OR NEW.reason IS NOT OLD.reason OR NEW.at IS NOT OLD.at
BEGIN SELECT RAISE(ABORT, 'the end of a replacement is never changed'); END;
CREATE TRIGGER supersession_ends_kept BEFORE DELETE ON supersession_ends
BEGIN SELECT RAISE(ABORT, 'the end of a replacement is never deleted'); END;
""".replace("CREATE TABLE supersession_ends", "CREATE TABLE IF NOT EXISTS supersession_ends").replace(
    "CREATE UNIQUE INDEX ", "CREATE UNIQUE INDEX IF NOT EXISTS ").replace(
    "CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ")
# Every lookup goes by the key of the pair (claim, successor), which SQLite keeps as a unique index of its own: the
# replacements of a claim by its claim, the one a claim was the successor in by its ``supersedes`` and its id.
# ``actor`` is the person's name, wording by the content contract (E-4): the erasure may replace it, so the trigger
# that keeps the row leaves that one column to the erasure (as for the actor of ``text_releases``).


def _schema_18(db) -> None:
    """Version 17 to 18: the table of ended replacements, its index and triggers, created only where missing (the
    step can run again: ``erasure.install`` sets the version back to 14). No row of another table changes."""
    for statement in sqlite_schema.statements(SUPERSESSION_ENDS):
        db.execute(statement)
    db.execute("PRAGMA user_version = 18")


def _ends_kept() -> bool:
    """Whether this store keeps ended replacements: not while it is held at an earlier version (tests of the
    earlier steps), where the table does not exist and no replacement can be ended."""
    return SCHEMA_VERSION >= 18


# What ``status()["basis"]`` may be for a usable claim: no basis ever, every basis holds, or every basis ended
# and a person released the claim from it. ``affected`` (a basis may not be used) and ``ended`` (a basis was
# ended and no person decided yet) are not.
BASIS_HOLDS = ("none", "ok", "released")
SCHEMA_VERSION = 18


# The record of a failed model run during which an original was deleted (#192 6.10, A2): values of the code only,
# nothing the caller handed in (it may hold the deleted wording), not even the operator's name (E-4).
DISCARDED_RUN = {"provider": "verworfen", "model": "verworfen", "model_version": "", "configuration": {},
                 "inputs": [], "prompt_sha256": "", "outcome": "failed", "actor": "verworfen",
                 "detail": "verworfen: während des Laufs wurde ein Original gelöscht"}


# What became of the proposals of a model run, kept with the run (K3a): ``model_runs.configuration[TAKEOVER]`` as
# ``{"format": 1, "received", "accepted", "reason", "previous_run"}``.
#
# - ``received``: how many proposals were handed in with the run; ``accepted``: how many of them were stored. A run
#   is taken over whole or not at all, so ``accepted`` is ``received`` for a stored run and 0 for a failed one. It
#   is ``null`` only where an error came at or after the commit (``outcome_uncertain``): then it is not known.
# - ``reason``: ``null`` for a stored run; for a failed one a code of ``TAKEOVER_CODES`` and, by the code, whole
#   numbers under the names of ``TAKEOVER_NUMBERS`` (proposal and evidence counted from 1; length and limit in
#   characters). Never a wording, a name or a path: the free text of a failure stays in ``model_runs.detail``.
# - ``previous_run``: the latest earlier row of ``model_runs`` with the same list of inputs (a non-empty one), or
#   ``null``. A later run over the same originals names the one before it and never changes it.
#
# The record says what was stored, and nothing about a proposal's content: whether a quote was found is the
# evidence's ``quote_status``, semantic support stays unassessed, and nothing is corroborated by it.
# A run recorded before K3a has no such record, and the record of constants of a run during which an original was
# deleted (``DISCARDED_RUN``) never gets one; every reader takes its absence as "not recorded".
TAKEOVER = "takeover"
TAKEOVER_FORMAT = 1
TAKEOVER_CODES = {
    "run_failed": (),               # the caller reported the run as failed (the model gave no usable answer)
    "run_refused": (),              # the run as a whole is not accepted (its proof, its answer, its originals, a case)
    "quote_too_long": ("proposal", "evidence", "length", "limit"),      # a quote over ``MAX_QUOTE_CHARS``
    "proposal_refused": ("proposal",),      # any other rule one proposal breaks
    "store_error": (),              # a database error; the transaction of the proposals was rolled back
    "outcome_uncertain": ()}        # an error at or after the commit: not known whether the proposals were stored
TAKEOVER_NUMBERS = ("proposal", "evidence", "length", "limit")


class KnowledgeError(ValueError):
    pass


class _ProposalRefused(KnowledgeError):
    """A proposal of a model run that is not taken over. ``reason`` is what the record of the run keeps of it
    (``TAKEOVER``): a code and numbers. The message is worded as before."""

    def __init__(self, message: str, code: str, **numbers: int):
        super().__init__(message)
        self.reason = {"code": code, **numbers}


def _quote_chars(quote) -> int:
    """The length a new quote is measured by: its characters as it is stored, white space counted once."""
    return len(" ".join(str(quote or "").split()))


def takeover_of(run: dict) -> dict | None:
    """The record of the takeover of a stored model run (a row of ``model_runs``), or None where the run has none
    (recorded before K3a, or the record of constants of a discarded run) or its configuration cannot be read."""
    try:
        configuration = json.loads(run.get("configuration") or "{}")
    except (TypeError, ValueError):
        return None
    return configuration.get(TAKEOVER) if isinstance(configuration, dict) else None


def _takeover_problem(record, outcome: str, run_id: int, claims: int, earlier) -> str | None:
    """Why the record of a takeover contradicts itself or its run, or None. Worded with fixed words and numbers of
    the row only; nothing that stands in the record is repeated."""
    def number(value) -> bool:
        return type(value) is int and value >= 0
    if not isinstance(record, dict) or set(record) != {"format", "received", "accepted", "reason", "previous_run"} \
            or record["format"] != TAKEOVER_FORMAT:
        return "it is not a record of this format"
    reason, accepted, previous = record["reason"], record["accepted"], record["previous_run"]
    if not number(record["received"]) or not (accepted is None or number(accepted)):
        return "received or accepted is not a number"
    if reason is not None:
        if not isinstance(reason, dict) or not isinstance(reason.get("code"), str) \
                or reason["code"] not in TAKEOVER_CODES:
            return "its reason has no code of the fixed codes"
        if set(reason) - {"code"} != set(TAKEOVER_CODES[reason["code"]]) \
                or not all(number(reason[name]) for name in TAKEOVER_CODES[reason["code"]]):
            return "its reason holds something else than the numbers of its code"
    if previous is not None and not (type(previous) is int and 0 < previous < run_id and earlier(previous)):
        return "the earlier run it names is no earlier run"
    uncertain = reason is not None and reason["code"] == "outcome_uncertain"
    if (accepted is None) != uncertain:
        return "accepted is missing, or stated for an outcome that is not certain"
    if accepted is not None and accepted > record["received"]:
        return "more proposals accepted than received"
    if outcome == "ok" and (reason is not None or accepted != record["received"]):
        return "the run is stored, but its record names a reason or not every proposal as accepted"
    if outcome != "ok" and (reason is None or accepted not in (0, None)):
        return "the run failed, but its record names no reason or accepted proposals"
    if accepted is not None and claims > accepted:
        return "more claims name the run than it accepted proposals"
    return None


_statements = sqlite_schema.statements  # the statements of a schema script one by one (now shared, #169)

# What can be wrong with the file of a text version (``KnowledgeStore._file_state``), as ``knowledge verify`` words it.
TEXT_FILE_STATES = {"missing": "its text file is missing", "link": "its text file is a link, not a regular file",
                    "mismatch": "its text file does not match its SHA-256"}


def table_digests(path: Path, columns: dict[str, list[str]] | None = None) -> dict:
    """Schema version, and per table the number of rows, a SHA-256 over every value except ``uid`` (in row
    order) and a SHA-256 over the uids, read without writing. It shows that a migration kept every row and
    value and that uids, once given, stay the same. ``columns``: per table, the columns to compare (those
    that existed before a migration that added columns); by default all."""
    db = sqlite_schema.open_read_only(path)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        tables = {}
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name").fetchall():
            if name in MARK_TABLES:     # derived from the texts of other tables and made anew from them (#204)
                continue
            present = [r[1] for r in db.execute(f'PRAGMA table_info("{name}")')]
            values = [c for c in (columns or {}).get(name, present) if c != "uid" and c in present]
            columns_here = present
            rows = db.execute(f'SELECT {", ".join(f"{chr(34)}{c}{chr(34)}" for c in values)} FROM "{name}" '
                              "ORDER BY rowid").fetchall()
            uids = ([r[0] for r in db.execute(f'SELECT uid FROM "{name}" ORDER BY rowid')]
                    if "uid" in columns_here else None)
            tables[name] = {"rows": len(rows), "columns": present,
                            "content": digest(json.dumps(rows, default=repr).encode()),
                            "uids": digest(json.dumps(uids, default=repr).encode()) if uids is not None else None,
                            "missing_uid": sum(1 for u in uids if u is None) if uids is not None else None,
                            "bad_uid": sum(1 for u in uids if u is not None and not (isinstance(u, str) and UID_PATTERN.fullmatch(u)))
                            if uids is not None else None}
        return {"version": version, "tables": tables}
    finally:
        db.close()


class TextMissing(KnowledgeError):
    """No text version of an original is stored, and the call that asked for its text makes none (K3a, #198 4.8
    and 4.9): the store is only read, the call is a check inside a write transaction, or the store gains text
    only when it is told to (``gain_text`` false: the Redaktion). Nothing was gained and nothing stored.

    The message names the way to make the text version: the job „Text gewinnen“ of the Redaktion (started with
    „Textfassung und Suchindex nachholen“ on the page of the document) and ``knowledge text prepare`` with the
    SHA-256 of the original."""


class TextNotRestorable(KnowledgeError):
    """``repair_text`` wrote nothing: today's tool gives another text of the original than the one the text
    version names, or no text. ``wording`` is the fixed sentence for the person (``texts.NOT_RESTORABLE``),
    ``reason`` a code: ``differs`` or the code of the failed extraction (``texts.FAILURES``). The message names
    the text version, the code and versions of the tool, never text, a path or what a child process wrote."""

    wording = texts.NOT_RESTORABLE

    def __init__(self, message: str, reason: str):
        super().__init__(message)
        self.reason = reason


# What the text of an original is asked for (``KnowledgeStore.stored_text``). A stored text version is used for
# every purpose alike. The purpose says what happens when **none** is stored (K3a, #198 4.8 and 4.9):
# whether the text may be gained ("always", "allowed": where the store may gain, "never"), and whether what was
# gained is stored as the text version of the original.
TEXT_PREPARE = "prepare"    # ``prepare_text``: the job „Text gewinnen“, ``knowledge text prepare``
TEXT_QUOTE = "quote"        # a newly entered quote: evidence, a verbatim claim, a proposal of a model run
TEXT_MARK = "mark"          # a quote mark of an article (``marks.resolve``)
TEXT_RECHECK = "recheck"    # today's check of a quote on an older HTML text version (``status``)
TEXT_CHECK = "check"        # the same inside a write transaction (the last check of an approval): reads only
TEXT_PURPOSES = {TEXT_PREPARE: ("always", True), TEXT_QUOTE: ("allowed", True), TEXT_MARK: ("allowed", False),
                 TEXT_RECHECK: ("allowed", False), TEXT_CHECK: ("never", False)}


# What may keep today's tool from gaining a text (the errors ``_make_text_version`` keeps as a failure).
GAIN_ERRORS = (source_text.OriginalError, ValueError, OSError, subprocess.TimeoutExpired)


class FassungChanged(KnowledgeError):
    """The document key chosen for a history reference names another original than the one expected."""


# Claims read in one state of the database (``statuses``, ``claims``): a read transaction is held for one
# portion and no longer, so a writer waits for a portion at most, never for a whole list.
STATUS_PORTION = 200


def _portions(ids: list) -> list[list]:
    return [ids[at:at + STATUS_PORTION] for at in range(0, len(ids), STATUS_PORTION)]


def _masked(text: str, ranges) -> str:
    """``text`` with every range in ``ranges`` replaced by ``[gesperrt]`` padded to the same length, so the
    character positions of everything else stay as they are (#207, Paket 2d)."""
    for start, end in ranges:
        if 0 <= start < end <= len(text):
            mark = "[gesperrt]"[: end - start]
            text = text[:start] + mark + " " * (end - start - len(mark)) + text[end:]
    return text


class HiddenPlaces(NamedTuple):
    """The hidden quotes that rest on one original, for an output made of its text (``hidden_places``)."""
    quotes: tuple[tuple[str, int], ...]     # (scope, evidence id) of every hidden quote, also one of another text of it
    ranges: tuple[tuple[int, int], ...]     # where they stand in the text asked about; in order, joined where they meet


# How many letters on one side of a place tell it from the same words elsewhere (``_places_read_again``).
_BESIDE = 30


def _letters(text: str) -> tuple[str, list[int]]:
    """The letters and digits of ``text`` without accents and letter case, and where each stands: what two readings
    of one text share, whatever they make of lines, hyphens, invisible characters, marks and composed letters."""
    plain = {c: "".join(d for d in unicodedata.normalize("NFKD", c) if d.isalnum()).casefold() for c in set(text)}
    return "".join(plain[c] for c in text), [i for i, c in enumerate(text) for _ in plain[c]]


def _places_read_again(before: str, there: tuple[str, list[int]], start: int, end: int, text: str,
                       here: tuple[str, list[int]]) -> list[tuple[int, int]] | None:
    """Every place in ``text`` with the letters of the place ``start`` to ``end`` of ``before``, another reading of it,
    however it is written here (``there``, ``here``: the ``_letters`` of the two). None where the place meant may not
    be among them: not each place with these letters in the other reading is found again here, with the same letters
    before and after it."""
    def places(letters: str) -> list[int]:
        return [m.start() for m in re.finditer(f"(?={re.escape(wanted)})", letters)]

    def beside(letters: str, found: list[int]) -> Counter:
        return Counter((letters[max(0, at - _BESIDE):at], letters[at + len(wanted):at + len(wanted) + _BESIDE])
                       for at in found)
    first, last = bisect_left(there[1], start), bisect_left(there[1], end)
    wanted = there[0][first:last]
    if not wanted:
        return None
    found = places(here[0])
    if beside(there[0], places(there[0])) - beside(here[0], found):
        return None
    marks = before[start:there[1][first]].strip(), before[there[1][last - 1] + 1:end].strip()
    ranges = []
    for at in found:
        left, right = here[1][at], here[1][at + len(wanted) - 1] + 1
        while right < len(text) and unicodedata.combining(text[right]):     # the accent of a decomposed letter
            right += 1
        # marks at the ends of the place (a ticked box) may be others here: up to the next letter
        if marks[0]:
            gap = text[here[1][at - 1] + 1 if at else 0:left]
            left -= len(gap.lstrip())
        if marks[1]:
            after = at + len(wanted)
            right += len(text[right:here[1][after] if after < len(here[1]) else len(text)].rstrip())
        ranges.append((left, right))
    return ranges


def hidden_places(ctx, authority, original_sha256: str, text: str, representation: str = "") -> HiddenPlaces:
    """The hidden quotes of an original as ``KnowledgeStore.hidden_ranges`` finds them in ``text``, for a page of the
    text that leaves (a case package): those of the workspace and, for a workspace, those of the public area, whose
    blocks count there too. ``representation``: which text of the original it is, as ``source_text.text_of`` says.
    A quote taken from another reading of this text is left out wherever its letters stand here
    (``_places_read_again``). Reads only. What cannot be read now raises: it is never "nothing hidden". So does a
    hidden quote whose place cannot be told: one that was never found in its original (the text may spell it
    otherwise; the wording found somewhere, in capitals in a heading, is no proof of the place that was meant), and
    one whose place in another reading is not found for certain here."""
    scopes_read = [ctx] + ([scopes.ScopeContext.public(ctx.root, rules=ctx.rules, public_providers=ctx.public_providers)]
                           if ctx.is_private else [])
    text_sha256, quotes, ranges = hashlib.sha256(text.encode("utf-8")).hexdigest(), [], []
    here = None                             # the letters of ``text``, once they are needed
    for scope in scopes_read:
        knowledge = KnowledgeStore(scope, authority, read_only=True)
        if not knowledge.path.exists() and not knowledge.path.is_symlink():
            continue                        # nothing was ever hidden there
        with knowledge._db() as db:
            rows = knowledge._hidden_quotes(db, original_sha256)
            quotes += [(scope.scope, row["id"]) for row in rows]
            ranges += knowledge.hidden_ranges(db, original_sha256, text_sha256, text)
            read: dict[int, tuple] = {}     # text version -> its text and the letters of it
            for row in rows:
                named = f"hidden evidence {row['id']}" + ("" if scope.scope == ctx.scope else " of the public area")
                if row["char_start"] is None:
                    raise KnowledgeError(f"{named} was not found in its original, so its place cannot be left out; "
                                         "a package can only be made without this document")
                if row["text_sha256"] == text_sha256:
                    continue                # found by its place
                of = db.execute("SELECT representation FROM text_versions WHERE id = ?",
                                (row["text_version"],)).fetchone()["representation"]
                fields = [name.startswith("JSON field ") for name in (of, representation)]
                if all(fields) and of != representation:
                    continue                # two fields of a record are two texts
                places = None               # the whole file writes a field otherwise (line ends, quotation marks)
                if all(fields) or not any(fields):
                    if row["text_version"] not in read:
                        before = knowledge.read_text(row["text_version"])
                        read[row["text_version"]] = before, _letters(before)
                    here = here or _letters(text)
                    places = _places_read_again(*read[row["text_version"]], row["char_start"], row["char_end"], text, here)
                if places is None:
                    raise KnowledgeError(f"the place of {named} is not found for certain in the text as it is read "
                                         "today, so it cannot be left out; a package can only be made without this "
                                         "document")
                ranges += places
    joined: list[list[int]] = []
    for start, end in sorted(ranges):
        if joined and start <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([start, end])
    return HiddenPlaces(tuple(quotes), tuple((start, end) for start, end in joined))


# What stands in place of a hidden character, by the bytes it takes in UTF-8: white space, or a character no one sees.
_BLANK = {1: " ", 2: "\u00a0", 3: "\u2003", 4: "\U000e0020"}


def without_places(text: str, ranges) -> str:
    """``text`` without the wording of ``ranges`` (in order, not overlapping): ``[gesperrt]`` once per place, the rest
    blank. As ``_masked``, and besides the line and page breaks stay, and every place outside keeps its byte offset
    as well as its character offset, so a location computed from the result is right in the original text."""
    out, at = [], 0
    for start, end in ranges:
        out.append(text[at:start])
        lines = re.split(r"([\n\r\f])", text[start:end])
        one_byte = [sum(c.isascii() for c in line if c not in "\n\r\f") for line in lines]
        marked = next((i for i, count in enumerate(one_byte) if count >= len("[gesperrt]")), one_byte.index(max(one_byte)))
        for i, line in enumerate(lines):
            if line in ("\n", "\r", "\f"):
                out.append(line)
                continue
            mark = "[gesperrt]"[:one_byte[i]] if i == marked else ""
            widths = sorted(len(c.encode("utf-8")) for c in line)
            out.append(mark + "".join(_BLANK[width] for width in widths[len(mark):]))
        at = end
    return "".join(out) + text[at:]


def _shown_ref(row: dict, hidden) -> dict:
    """A stored history reference as every reader gets it (``history_ref``, the rows of a status). While
    ``hidden`` (why, or None), nothing names its Vorschrift or its Fassungen (#207, Paket 8, neue-fehler-6; owner
    decision 6): ``key``, ``unit``, ``label``, the label of every Fassung in ``inputs`` and the snapshot are None.
    What only identifies or classifies stays: the SHA-256 values, the kinds, ``family`` and ``processing``.
    The stored row is not changed."""
    ref = dict(row)
    for key in ("inputs", "processing"):
        ref[key] = json.loads(ref[key])
    ref["snapshot"] = None if hidden else json.loads(ref["snapshot"])
    ref["hidden"] = hidden or None
    if hidden:
        ref.update(key=None, unit=None, label=None)
        ref["inputs"] = [{**item, "label": None} if isinstance(item, dict) and "label" in item else item
                         for item in ref["inputs"]]
    return ref


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# The number no stored row has: SQLite numbers the rows of a table from 1 on. Not 0, which a mark ``[[A0]]``
# may name itself; a negative number no mark can name.
NO_ROW = -1
_LARGEST_ROW = 2 ** 63 - 1      # the largest INTEGER of SQLite; it has 19 digits
_SHOWN_DIGITS = 12              # what a message repeats of a number no row can have


class NoRow(int):
    """A number from outside (``row_number``) that no stored row can have. It is ``NO_ROW`` in every lookup and
    comparison, so every caller treats it as a number nothing is stored under; in a message (``str``, ``format``,
    ``repr``) it is its first 12 digits and the number of its digits, never all of them and never another
    number."""

    shown: str

    def __new__(cls, digits: str):
        number = super().__new__(cls, NO_ROW)
        number.shown = f"{digits[:_SHOWN_DIGITS]}… ({len(digits)} digits)"
        return number

    def __str__(self) -> str:
        return self.shown

    __repr__ = __str__

    def __format__(self, spec: str) -> str:
        return format(self.shown, spec)


def row_number(digits: str) -> int:
    """The number a run of digits from an article names (the claim of a mark ``[[A7]]``, a version of a part of
    a collection), or a ``NoRow`` when no stored row can have it: above the largest INTEGER of SQLite.

    Leading zeros do not count ("007" is 7, as ``int`` reads it). A number no row can have is never shortened
    and never reaches ``int`` (which refuses more than 4,300 digits with a ValueError) or SQLite (which refuses
    it with an OverflowError): at most 19 digits are converted, whatever the length of the run (leading ASCII
    zeros are skipped; any other digit counts). So a mark of such a number is refused or reported exactly as a
    mark of a claim that does not exist, and a message names it shortened (``NoRow``)."""
    significant = digits.lstrip("0")
    if len(significant) > 19:
        return NoRow(digits)
    number = int(significant or "0")
    return number if number <= _LARGEST_ROW else NoRow(digits)


def _text(value: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise KnowledgeError(f"{what} must not be empty")
    return value.strip()


def _moment(value: str) -> datetime:
    """A stored time as a comparable moment (times without a zone are UTC)."""
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _workspace_of(ctx) -> str | None:
    return ctx.scope.split(":", 1)[1] if ctx.is_private else None


def recompute_case(ctx, case: str, actor: str, *, text=None) -> dict:
    """The comparison result of ``case`` computed now from the stored originals, as ``case compare``
    computes it (same order, validated and hashed the same way). ``text``: where the text of a document comes
    from (``comparison.load``); without it every text is gained from the bytes."""
    from open_intelligence.cases.store import CaseStore
    workspace = _workspace_of(ctx)
    order = CaseStore(ctx).order(case, workspace=workspace)
    # Checked from bytes as ``case compare`` checks its file; no temporary file outside the workspace.
    raw = (json.dumps(order, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    order = comparison.load_order_bytes(raw, "auftrag.json")
    return comparison.run(order, store=str(ctx.root), actor=actor, workspace=workspace, text=text).record


def _answer_proposals(result: str) -> list[dict]:
    """The proposal objects an answer of a model holds: every JSON object with a ``text``, wherever it stands
    in the answer (the answer itself, a fenced block, JSON inside a string of it). The form a model is asked
    for when its proposals are to be stored (ADR-079, way 15)::

        {"proposals": [{"text": …, "kind": …, "rendering": …,
                        "evidence": [{"sha256": …, "quote": …, "direction": …, "pointer": …}]}]}
    """
    found, texts, seen = [], [result], 0
    while texts and seen < 2000:
        seen += 1
        candidate = texts.pop().strip()
        if candidate.startswith("```"):
            candidate = candidate.strip("`").split("\n", 1)[-1] if "\n" in candidate else ""
        if candidate[:1] not in ("{", "["):
            continue
        try:
            pending = [json.loads(candidate)]
        except ValueError:
            continue
        while pending:
            value = pending.pop()
            if isinstance(value, str):
                texts.append(value)
            elif isinstance(value, list):
                pending.extend(value)
            elif isinstance(value, dict):
                if isinstance(value.get("text"), str):
                    found.append(value)
                pending.extend(value.values())
    return found


def _proposal_key(proposal) -> tuple | None:
    """What binds a proposal to the answer it came from: wording, kind, rendering and the evidence as a whole.
    None if it is no proposal object. What the caller adds on its own (the case it files a proposal under) is
    no part of it."""
    if not isinstance(proposal, dict) or not isinstance(proposal.get("text"), str):
        return None
    evidence = proposal.get("evidence") or []
    if not isinstance(evidence, list) or any(not isinstance(item, dict) for item in evidence):
        return None
    return (" ".join(proposal["text"].split()), str(proposal.get("kind") or ""), str(proposal.get("rendering") or ""),
            tuple(sorted((str(item.get("sha256") or ""), " ".join(str(item.get("quote") or "").split()),
                          str(item.get("direction") or "supports"), str(item.get("pointer") or ""))
                         for item in evidence)))


def _fsync_directory(directory) -> None:
    """Synchronise a directory, so that a file created, renamed or removed in it stays so after a power failure."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# an absolute path in the text of an error (POSIX and Windows spellings): ``_said`` keeps its last part only
_ABSOLUTE_PATH = re.compile(r"(?<![\w.~-])(?:/|[A-Za-z]:\\)(?:[^\s/\\'\"]+[/\\])*[^\s/\\'\"]*")


def database_opener(ctx, authority):
    """For ``store_check.examine_scope``: (where, directory, scope, file name) -> the connection function of the store
    of that database (a context manager). Opening a database as a store that may write rolls an interrupted write
    back (SQLite does that under the exclusive lock, and only while no other program writes): the last saved state.
    ``where`` is ``""`` for the partition of ``ctx`` and ``"public area"`` for the public area a workspace reads."""
    def opener(where: str, directory: Path, scope: str, name: str):
        if name == "wissen.sqlite3":
            own = ctx if not where else scopes.ScopeContext.public(ctx.root, rules=ctx.rules,
                                                                   public_providers=ctx.public_providers)
            return KnowledgeStore(own, authority)._db()
        if name == "index.sqlite3":
            from open_intelligence.data.original_store import OriginalStore
            return OriginalStore(directory, scope=scope, rules=ctx.rules)._db()
        if name == "documents.sqlite3":
            from open_intelligence.documents.index import DocumentIndex
            return DocumentIndex(directory, scope=scope)._db()
        if name == "cases.sqlite3":
            from open_intelligence.cases.store import CaseStore
            return CaseStore(ctx)._db()
        if name == "graph.sqlite3":
            from open_intelligence.graph.store import EntityStore
            return EntityStore(directory / name, scope=scope)._db()
        from open_intelligence.data.claim_index import ClaimIndex
        return ClaimIndex(directory, scope=scope)._db(write=True)
    return opener


def wholeness(ctx, actor_authority, *, documents_index: bool = False):
    """``store_check.examine_scope`` for ``ctx``, restoring interrupted writes through the stores' own connections
    (#207 Paket 12): what ``knowledge verify`` and ``originals verify`` check first. The content of the document
    index only with ``documents_index`` (#207 Paket 13, stage D)."""
    from open_intelligence.data import store_check
    return store_check.examine_scope(ctx, database_opener(ctx, actor_authority), documents_index=documents_index)


def compact(ctx, actor_authority):
    """``knowledge compact`` (#207 Paket 13, E1 way B, owner decision of 20.12.2026): every database of ``ctx``'s own
    partition, and for the public area of every workspace too, written anew (``data.compaction.compact``), each
    through its store's own connection. Refused while the deletion lock is held (it is taken exclusively, without
    waiting) or a deletion is open."""
    from open_intelligence.acquisition import deletion
    from open_intelligence.data import compaction, store_check

    def own(partition):
        opener = database_opener(partition, actor_authority)
        return lambda name: opener("", partition.directory, partition.scope, name)
    partitions = [("", ctx.directory, own(ctx))]
    if not ctx.is_private:
        for where, directory, _scope, _names, _restore in store_check.areas(ctx)[1:]:
            workspace = scopes.ScopeContext.workspace(ctx.root, directory.name, rules=ctx.rules,
                                                      public_providers=ctx.public_providers)
            partitions.append((where, directory, own(workspace)))
    return compaction.compact(partitions, open_deletions=len(deletion.pending(ctx.root)),
                              lock=lambda: scopes.deletion_lock(ctx.root, exclusive=True, wait=False))


_reads = threading.local()      # ``.noted``: (text files, other sources) read in this thread, inside ``reads_noted``


@contextmanager
def reads_noted():
    """(the text files, the knowledge databases and other sources) read inside this block, in this thread: what an answer
    came from, for ``remembered``."""
    before, _reads.noted = getattr(_reads, "noted", None), (set(), set())
    noted = _reads.noted
    try:
        yield noted
    finally:
        _reads.noted = before
        if before is not None:
            for outer, inner in zip(before, noted, strict=True):
                outer |= inner


def note_read(path, *, text: bool = False) -> None:
    if (noted := getattr(_reads, "noted", None)) is not None:
        noted[0 if text else 1].add(str(path))


class KnowledgeStore:
    """Knowledge of one scope context, read and written with one operator's authority. Every method
    opens the database for one operation; changes that belong together are one transaction.

    ``compute(case, actor)`` returns the comparison result of a case computed now; by default
    ``recompute_case`` with the stored text versions of this store (``_verlauf_text``). It is code, never
    data: no file can stand in for it."""

    def __init__(self, ctx, authority, *, compute=None, read_only: bool = False, gain_text: bool = True):
        for operation in READ_OPERATIONS:
            authority.require(operation)
        self.ctx, self.authority = ctx, authority
        # ``read_only``: for reading a scope in which the reader must store nothing (the research view over
        # several workspaces, C1.4). The database is opened read-only and never created or migrated; every
        # writing method fails; and what a reading would otherwise record (evidence whose original is gone or
        # no longer permitted, ``_sweep``) is only held in memory for this object, with the same effect on
        # what is shown: such evidence counts as not checkable, its claim is not usable and has no text.
        self.read_only = read_only
        # ``gain_text``: whether a call that needs the text of an original of which **no** text version is stored
        # may gain it on the spot (a new quote, a quote mark, today's check of an older quote, a Verlauf). The
        # command line does, as before. The Redaktion does not (K3a, #198 4.9): there such a call ends with
        # ``TextMissing``, and the text version is made by the job „Text gewinnen“ (``prepare_text``, which
        # gains whatever this says). A store that is only read never gains.
        self.gain_text = gain_text
        self.compute = compute or (lambda case, actor: recompute_case(ctx, case, actor, text=self._verlauf_text))
        self.path = ctx.directory / "wissen.sqlite3"
        self.texts = ctx.directory / "wissen" / "texte"
        # Evidence whose originals' permission could not be checked at the last read: shown nowhere and
        # never usable until a check succeeds again; nothing is withdrawn or deleted for it.
        self._unverifiable: set[int] = set()
        # Evidence recorded as changed whose original was found no longer permitted at the last read (#207,
        # Paket 3 point 4, owner decision of 17.12.2026): hidden as withdrawn while that holds, nothing recorded
        # (``invalidations`` keeps one reason per piece, and the „changed“ stays).
        self._withdrawn_now: set[int] = set()
        self._idle = threading.local()      # ``.kept``: the open connection nobody uses, inside ``reading_together``

    # -- database -------------------------------------------------------------------------------

    @contextmanager
    def reading_together(self):
        """Inside this block the operations of this object that only read hand one open connection on, instead of each
        opening the database anew (a new connection reads the whole schema first; a text with 150 quotes asks thousands
        of times). Only the opening is saved: every question is asked of the database when it is asked, nothing read is
        kept, no lock is held between two operations, and what a connection is checked for when it is opened (``_db``) is
        checked each time it is handed on. A connection is used by one operation at a time, and never handed on after an
        error, after writing or with a transaction open."""
        if getattr(self._idle, "kept", None) is not None:
            yield
            return
        self._idle.kept = kept = []
        try:
            with blocks.opened_together():      # the public area's blocks the same way
                yield
        finally:
            self._idle.kept = None
            for db in kept:
                db.close()

    @contextmanager
    def _db(self):
        """The database for one operation. A write transaction (``_transaction``) has a connection of its own."""
        note_read(self.path)
        alone, self._idle.alone = getattr(self._idle, "alone", False), False
        kept = None if alone else getattr(self._idle, "kept", None)
        if kept:
            db = kept.pop()
        elif self.read_only:
            if self.path.is_symlink() or not self.path.is_file():
                raise KnowledgeError(f"no knowledge database in {self.ctx.label}")
            db = sqlite3.connect(sqlite_schema.read_only_uri(self.path), uri=True, timeout=5, isolation_level=None)
        else:
            for folder in scopes.new_folders(self.path.parent):
                folder.mkdir(mode=0o700, exist_ok=True)
            db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        done = False
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")       # every connection, reading ones too (ADR-080 section 5)
            if self.read_only:
                if sqlite_schema.version(db) != SCHEMA_VERSION or _lacks_of_16(db):
                    raise KnowledgeError(f"the knowledge database of {self.ctx.label} is not at the current "
                                         "schema version; it is not changed while only reading")
            else:
                # The function that admits erasure records (K2); it answers nothing unless an erasure runs here.
                erasure.register(db, self.ctx.directory)
                # Deleted content is overwritten in the database file itself (not in copies, see block()).
                self._upgrade(db)
            yield db
            done = True
        finally:
            erasure.unregister(db)
            if done and kept is not None and not db.in_transaction and not db.total_changes:
                kept.append(db)
            else:
                db.close()

    def _upgrade(self, db) -> None:
        """Bring the database to SCHEMA_VERSION in one transaction (``data.sqlite_schema.upgrade``). Each step adds
        tables, columns or indexes; existing rows keep every value (v5 only adds and fills ``uid``; v16 makes
        ``text_versions`` anew with every row as it was). The version read
        before is only a hint: another process may be upgrading at the same moment, so it is read again once
        the write lock is held, and only the steps still missing run. An interruption leaves the database
        as it was."""
        later = UID_SCHEMA + RENDERING_SCHEMA + RELEASE_NOTE_SCHEMA + SHARE_SCHEMA
        # Every script ends at version 8; the steps from 8 on are functions (``sqlite_schema.upgrade`` runs
        # them one after the other in the same transaction).
        steps = {0: SCHEMA + ARTICLE_SCHEMA + EXPORT_SCHEMA + BINDING_SCHEMA + later,
                 1: ARTICLE_SCHEMA + EXPORT_SCHEMA + BINDING_SCHEMA + later,  # B2: articles, exports
                 2: EXPORT_SCHEMA + BINDING_SCHEMA + later, 3: BINDING_SCHEMA + later,
                 4: later, 5: RENDERING_SCHEMA + RELEASE_NOTE_SCHEMA + SHARE_SCHEMA,
                 6: RELEASE_NOTE_SCHEMA + SHARE_SCHEMA, 7: SHARE_SCHEMA,  # 7 -> 8: shares (C2.1)
                 8: _passages_gain_shares,                                # 8 -> 9: passages cite shares (C2.2)
                 9: _claims_gain_bases,                                   # 9 -> 10: bases of claims (C2.2)
                 10: _bases_gain_level,                                   # 10 -> 11: the level that stays
                 11: _bases_gain_releases,                                # 11 -> 12: decisions after a basis ended
                 12: _collections,                                        # 12 -> 13: collections (C2.3)
                 13: erasure.install,                                     # 13 -> 14: erasure records (K2)
                 14: _lookup_indexes,                                     # 14 -> 15: indexes of lookups (K3a)
                 15: _schema_16,                                          # 15 -> 16: identity of text versions
                 16: _schema_17,                                          # 16 -> 17: marks of wordings (#204)
                 17: _schema_18}                                          # 17 -> 18: ended replacements (#207)
        sqlite_schema.upgrade(db, SCHEMA_VERSION, steps, unknown=lambda version: KnowledgeError(
            f"{self.path} has an unknown schema version {version}"))
        # The step to 16 got a second part (``text_failures``) after databases had reached 16 with the first,
        # and the set of failure codes in that table's CHECK grew after that: what such a database lacks is made
        # now, in one transaction, by the parts of the step.
        sqlite_schema.complete(db, _lacks_of_16, SCHEMA_16)
        # A mark that is not computed (a text changed outside ``_transaction``) or marks of another procedure
        # (#204): made now. Asked at every opening, by an index.
        sqlite_schema.complete(db, _lacks_marks, (_marks_17,))

    def migrate(self) -> dict:
        """Bring this scope's knowledge database to the current schema and show that nothing was lost: row
        counts and values (all but ``uid``) before and after must match, every row must have a valid uid,
        and uids given before must be unchanged. A scope without a knowledge database is left without one."""
        if not self.path.exists():
            return {"path": str(self.path), "exists": False, "problems": []}
        try:
            before = table_digests(self.path)
            with self._db() as db:
                if _mark_problems(db):      # a mark that is not its text's (#204): every mark is made anew
                    db.execute("BEGIN IMMEDIATE")
                    try:
                        db.execute("DELETE FROM wording_marks_procedure")
                        _marks_17(db)
                        db.execute("COMMIT")
                    except BaseException:
                        db.execute("ROLLBACK")
                        raise
            # Columns a migration adds are new; every value of the columns that existed must be unchanged.
            after = table_digests(self.path, {t: v["columns"] for t, v in before["tables"].items()})
        except (sqlite3.DatabaseError, ValueError, TypeError) as error:
            # A damaged file or a value of an unexpected type ends the check with a message, never a trace.
            raise KnowledgeError(f"{self.path} cannot be checked as a knowledge database: {error}") from None
        problems = []
        for name, old in before["tables"].items():
            new = after["tables"].get(name)
            if new is None:
                problems.append(f"table {name} is missing after the migration")
                continue
            if (old["rows"], old["content"]) != (new["rows"], new["content"]):
                problems.append(f"table {name}: rows or values changed ({old['rows']} → {new['rows']} rows)")
            if old["uids"] is not None and old["missing_uid"] == 0 and old["uids"] != new["uids"]:
                problems.append(f"table {name}: uids given before have changed")
        for name in (*UID_TABLES, "shares", "claim_bases", "basis_releases", *COLLECTION_TABLES,
                     *(("supersession_ends",) if _ends_kept() else ())):
            new = after["tables"].get(name)
            if new is None or new["uids"] is None:
                problems.append(f"table {name} has no uid")
            elif new["missing_uid"] or new["bad_uid"]:
                problems.append(f"table {name}: {new['missing_uid']} rows without uid, {new['bad_uid']} invalid")
        return {"path": str(self.path), "exists": True, "from": before["version"], "to": after["version"],
                "rows": sum(t["rows"] for t in after["tables"].values()), "problems": problems}

    def verify_store(self, *, documents_index: bool = False) -> dict:
        """What ``knowledge verify`` reports (K2, ADR-080 section 2, amendment E-2): the triggers of the erasure
        records present and unchanged, no open record, every erased hash by its table's rule
        (``erasure.check``). Read under the shared deletion lock, so no erasure is seen half done.

        Also every text version whose file is missing, a link, or has another SHA-256 than the text version
        names (K3a, #198 4.8: a damaged file is reported; ``_text_file_problems``). Reported only: nothing is
        repaired, written or gained here. The line names the order that writes such a file again
        (``knowledge text repair``, ``repair_text``).

        Also every model run whose record of the takeover of its proposals contradicts itself or the run (K3a,
        ``_takeover_problems``): more accepted than received, a failed run with accepted proposals or without a
        reason, a reason that is not a fixed code with its numbers. A run without the record is no problem.

        First of all, before any store opens a database (#207 Paket 12, owner decisions of 19.12.2026): whether every
        database this scope reads is whole (``store_check.examine_scope``: the six of its own partition, for a
        workspace also the public area's knowledge database and index, for the public area every workspace's). A
        damaged one is named (``damaged``); if it is this knowledge database, it is not opened and the further checks
        do not run (one line says so). They do not run either while a database they read was not checked (another
        program writes it, or its interrupted write could not be restored): they would wait for it. An interrupted
        write is restored through the store's own connection and said in ``notes``; one that could not be restored,
        or a database another program writes now, is named (``unsettled``). An error of a further check is one line
        „not every check ran“, never a traceback.

        Last, the whole structure of every database of this partition against the recorded catalog
        (``store_check.compare``, owner decisions 1 and 2 of 19.12.2026): this knowledge database after it is opened
        (its erasure triggers stay with ``erasure.check``), the others read only, none that was named above. A
        missing, changed or unknown table, index or trigger is a problem line; a database of an older schema
        version is not compared (a note), one of a newer version is a problem.

        The content of the document index (``documents.sqlite3``) is checked only with ``documents_index``: at
        100,000 documents that check takes minutes (#207 Paket 13, stage D, owner decision of 20.12.2026). Without,
        ``not_checked`` says so and how to check it."""
        from open_intelligence.data import store_check
        whole = wholeness(self.ctx, self.authority, documents_index=documents_index)
        report = {"path": str(self.path), "erasures": 0, "problems": []}
        # The further checks read these databases (the blocks and originals of the public area too). They do not
        # run while one of them was not checked (another program writes it, or its interrupted write is not
        # restored): they would wait for it. A damaged one they read as before, each with its own answer for what
        # cannot be read (fail closed); only this knowledge database, if damaged, is not opened at all.
        reads = [(name, "") for name in ("index.sqlite3", "documents.sqlite3", "cases.sqlite3")]
        reads += [(name, "public area") for name in store_check.PUBLIC_READ] if self.ctx.is_private else []
        named = [f"database {f.name}" + (f" of the {f.where}" if f.where else "") for f in whole.findings
                 if (f.name, f.where) == (self.path.name, "")
                 or ((f.name, f.where) in reads and f.state != store_check.DAMAGED)]
        if named:
            report["problems"] = [f"the further checks did not run: they read {', '.join(named)} (see its line)"]
        else:
            try:
                report = self._verify_store(claim_index=not whole.names(self.ctx.claim_index().path.name))
            except (sqlite3.Error, StoreError, KnowledgeError, scopes.ScopeError, OSError) as error:
                report["problems"] = [f"not every check ran: {self._said(error)}"]
            except Exception as error:      # noqa: BLE001 - any other error (an index of an unknown format, a
                # schema it may not change …): its type only, its text could carry anything; never a traceback
                report["problems"] = [f"not every check ran: {type(error).__name__}"]
        # the structure of every other database of this partition, read only, unless named above (#207 Paket 12)
        structure, notes = [], []
        for name in store_check.FILES:
            if name != self.path.name and not whole.names(name):
                found = store_check.structure(Path(self.ctx.directory) / name)
                structure += found[0]
                notes += found[1]
        report["problems"] = sorted(report["problems"] + whole.problem_lines() + structure)
        report.update(notes=whole.note_lines() + report.pop("notes", []) + notes, damaged=whole.damaged,
                      unsettled=whole.unsettled, not_checked=list(whole.not_checked))
        return report

    def _said(self, error: BaseException) -> str:
        """The type and message of an error for a line of ``verify_store``, with the store's place taken out of it
        (a message may name the path of a database; a line names files only by their name in the store). The
        place is taken out as given and as resolved (a store reached through a link, ``/var`` and ``/private/var``);
        any other absolute path left keeps only its last part."""
        text = str(error)
        for root in dict.fromkeys((str(self.ctx.root), os.path.realpath(self.ctx.root),
                                   os.path.abspath(self.ctx.root))):
            text = text.replace(root + os.sep, "").replace(root, "")
        text = _ABSOLUTE_PATH.sub(lambda m: re.split(r"[/\\]", m.group(0).rstrip("/\\"))[-1], text)
        text = " ".join(text.split())
        return f"{type(error).__name__}: {text}" if text else type(error).__name__

    def _verify_store(self, *, claim_index: bool = True) -> dict:
        from open_intelligence.data import store_check
        if not self.path.exists():
            with self._shared_lock():
                return {"path": str(self.path), "erasures": 0, "problems": sorted(
                    erasure.unmarked_problems(self.ctx) + erasure.leftover_problems(self.ctx, self.authority))}
        with self._shared_lock(), self._db() as db:
            count = db.execute("SELECT count(*) FROM erasures").fetchone()[0]
            problems = erasure.check(db) + erasure.check_run_proofs(db, self.ctx) + erasure.unmarked_problems(self.ctx)
            problems += self._text_file_problems(db)
            problems += self._text_failure_problems(db)
            problems += self._takeover_problems(db)
            problems += _mark_problems(db)
            # the whole structure of this database against the recorded catalog (#207 Paket 12); the erasure
            # triggers are compared by ``erasure.check`` above, with the same words
            structure, notes = store_check.compare(self.path.name, sqlite_schema.version(db),
                                                   store_check.objects_of(db), skip=frozenset(erasure.triggers(db)))
            problems += structure
            # what the document index (and a workspace's text files) still hold of deleted text versions (Paket 11)
            problems += erasure.leftover_problems(self.ctx, self.authority)
        problems += [f"unfinished deletion: {item} ('originals purge-derived --confirm' finishes it)"
                     for item in self.unfinished_deletions(index=claim_index) if "proof of run" not in item]
        return {"path": str(self.path), "erasures": count, "problems": sorted(problems), "notes": notes}

    def _text_file_problems(self, db) -> list[str]:
        """One line for every text version whose file is not what the text version names: missing, a link, not
        readable, or with another SHA-256 (the rule of ``_text_file``, for all of them at once). A text version
        that is blocked or deleted, here or by the public area (``_block``), is left out: the file of a deleted
        one was removed on purpose, and the text of a blocked one is not read. The files are read and nothing
        else: no repair, no write, no text gained. A line names the text version, its original, the reason and
        the order that writes the file again (``repair_text``), never anything of the text. The original of a text
        version whose original is blocked (by another of its text versions) is not named (``_unnamed``)."""
        problems = []
        rows = db.execute("SELECT id, sha256, original_sha256 FROM text_versions ORDER BY id").fetchall()
        unnamed = self._unnamed([row["original_sha256"] for row in rows])
        for row in rows:
            if self._block(db, "text_version", row["id"]):
                continue
            found = self._file_state(row["sha256"])
            if found is not None:
                of = "" if row["original_sha256"] in unnamed else f" of original {row['original_sha256'][:12]}"
                problems.append(f"text version {row['id']}{of}: "
                                f"{TEXT_FILE_STATES.get(found, 'its text file cannot be read (' + found + ')')} "
                                f"('knowledge text repair {row['id']}' writes it again if today's extraction gives "
                                "exactly this text)")
        return problems

    def _unnamed(self, sha256s) -> frozenset[str]:
        """Which of these originals a line of ``verify_store`` does not name (owner decision 6 of 18.12.2026, #207
        Paket 8): those blocked for this scope, here or in the public area; all of them while the block data cannot
        be read (nothing is named on an open answer). One question for all of them."""
        wanted = list(dict.fromkeys(sha256s))
        try:
            return self.ctx.blocked_among(wanted) if wanted else frozenset()
        except (StoreError, OSError, sqlite3.Error):
            return frozenset(wanted)

    def _file_state(self, sha: str) -> str | None:
        """What is wrong with the content-addressed file of a text (the rule of ``_text_file``): None if it is
        a regular file with this SHA-256, else ``missing``, ``link``, ``mismatch``, or the type of the error
        that kept it from being read. Reads the file and nothing else."""
        path = self._text_path(sha)
        if path.is_symlink():
            return "link"
        if not path.is_file():
            return "missing"
        try:
            return None if digest(path.read_bytes()) == sha else "mismatch"
        except OSError as error:
            return type(error).__name__

    @contextmanager
    def pages_kept_until_commit(self):
        """While this is open, every write transaction of this call keeps its pages in memory until ``COMMIT``
        (``PRAGMA cache_spill = OFF``, set before ``BEGIN``: inside a transaction it has no effect) instead of
        writing them out early once they outgrow the page cache. For a transaction that, while it holds the
        database, has further connections of the same call read it (an export records its manifest, then runs its
        last checks and the release): writing out early takes the exclusive lock (or the pending lock, if a reader
        already reads), and from then on a new reading connection of the same call cannot begin to read; it waited
        five seconds and failed with "database is locked" (#207, Paket 3 point 1; from a manifest of about
        0.82 MB). Only for such transactions: a large migration
        keeps spilling, so its memory stays bounded."""
        token = _PAGES_KEPT.set(True)
        try:
            yield
        finally:
            _PAGES_KEPT.reset(token)

    @contextmanager
    def _transaction(self):
        """One write transaction. Its boundaries are what they were; it also tells the running call
        (``data.sqlite_busy``) how it ended, so that a busy database later in the same call is never reported as
        „nichts gespeichert“ after a ``COMMIT`` (K3a, #198 4.11). A ``COMMIT`` that fails counts as not known until
        the ``ROLLBACK`` has succeeded: only then has the database confirmed that the transaction is undone. A
        ``COMMIT`` counts only if the transaction changed a row (``total_changes`` of the connection grew inside it):
        an empty transaction changed nothing (4.11, Änderungserfassung)."""
        if self.read_only:
            raise KnowledgeError(f"{self.ctx.label} is only read here; nothing is stored in it")
        self._idle.alone = True         # ``_db`` reads it at once: no connection is taken from ``reading_together``
        with self._db() as db:
            if _PAGES_KEPT.get():
                db.execute("PRAGMA cache_spill = OFF")      # before BEGIN, or it has no effect
            db.execute("BEGIN IMMEDIATE")
            before = db.total_changes
            committing = False
            try:
                yield db
                if SCHEMA_VERSION >= 17 and db.total_changes != before:
                    _fill_marks(db)     # the marks of the texts this transaction wrote (#204), before it commits
                changes = db.total_changes != before
                committing = True
                db.execute("COMMIT")
            except BaseException:
                if committing:
                    sqlite_busy.commit_failed()
                db.execute("ROLLBACK")
                if committing:
                    sqlite_busy.commit_undone()
                raise
            sqlite_busy.committed(changes=changes)

    @staticmethod
    def _own_block(db, kind: str, target) -> str | None:
        return blocks.mode_of(db, kind, target)     # by the index and by the table (``data.blocks``)

    def _block(self, db, kind: str, target) -> str | None:
        """The mode of the block on a target (``blocked`` or ``deleted``), or None. A text version also counts
        as blocked when the public area has blocked the text of its original: for a workspace that is exactly
        as if it had blocked its own text version, in every view and check that asks here (text, evidence,
        claims that rest on it). The workspace's own rows stay as they are. The same holds when another text
        version of the same original with the same text (another representation, one text file) is blocked or
        deleted here (``blocks.twin_blocked``)."""
        own = self._own_block(db, kind, target)
        if own or kind != "text_version":
            return own
        # Text versions of one original that name the same text file are the same content in another
        # representation (schema 16). A block or a deletion of one of them holds for the others as a block: the
        # content is not read through the other row. (As a block, also where the twin is deleted: this row is
        # not deleted, and its file stays while a row that is not deleted names it.)
        if blocks.twin_blocked(db, target):
            return "blocked"
        if not self.ctx.is_private:
            return None
        # the public area's blocks of this one original, asked by its key (#198 section 4.3)
        row = db.execute("SELECT original_sha256 FROM text_versions WHERE id = ?", (target,)).fetchone()
        return "blocked" if blocks.blocked_among_beside(db, self.ctx.root, [] if row is None else [row[0]]) else None

    # -- originals and their current permission -------------------------------------------------

    def _permission(self, sha256: str, cache: dict | None = None) -> tuple[str, str]:
        """("ok" | "withdrawn" | "unavailable", detail) for reading an original now: it must still be
        stored in a partition this scope reads, and its stored and current restrictions must permit
        reading, processing and keeping derived text."""
        if cache is not None and sha256 in cache:
            return cache[sha256]
        if not any(s.exists() for s in self.ctx.readable()):
            outcome = ("unavailable", "no original store readable here")
        else:
            # Every copy of the bytes in a partition must permit (the strictest copy decides, ADR-036);
            # partitions are decided separately (``ScopeContext.permitted_copies``).
            try:
                self.ctx.permitted_copies(sha256, READ_OPERATIONS, authority=self.authority)
                outcome = ("ok", "")
            except StoreError as error:
                outcome = self.ctx.refusal(sha256, error)
            except (OSError, sqlite3.Error) as error:
                outcome = ("unavailable", f"original store not readable ({type(error).__name__})")
        if cache is not None:
            cache[sha256] = outcome
        return outcome

    def _original(self, sha256: str):
        """(retrieval, bytes) of an original for the knowledge layer: not blocked for this scope, and read
        from a partition in which every copy of the bytes permits reading, processing and keeping derived
        text (the newest such copy). ``sha256`` may be an unambiguous prefix."""
        _, found = source_text.find_by_sha(self.ctx, self.authority, sha256)
        if self.ctx.original_blocked(found.sha256):
            raise KnowledgeError(source_text.TEXT_BLOCKED)
        return source_text.read_permitted(self.ctx, self.authority, found.sha256, READ_OPERATIONS)

    def _sources(self, db, row) -> list[str]:
        """The SHA-256 of every original a piece of evidence rests on."""
        if row["kind"] == "quote":
            return [db.execute("SELECT original_sha256 FROM text_versions WHERE id = ?",
                               (row["text_version"],)).fetchone()[0]]
        inputs = db.execute("SELECT inputs FROM history_refs WHERE id = ?", (row["history_ref"],)).fetchone()[0]
        return [item["sha256"] for item in json.loads(inputs)]

    def _blocked_among(self, db, sha256s) -> set[str]:
        """Which of these originals are blocked for this scope, as ``ScopeContext.blocked_among`` gives them,
        asked by their key (#198 section 4.3: the effort follows what is asked for, not the holdings). The
        scope's own blocks are read in ``db``, so one set in the open transaction counts already."""
        wanted = set(sha256s)
        # also for nothing asked (``blocks.among``): block data that cannot be read fails closed, here and below
        found = blocks.among(db, wanted)
        if self.ctx.is_private:
            found |= blocks.blocked_among_beside(db, self.ctx.root, wanted)
        return found

    def _rests_on_blocked(self, db, rows) -> set[int]:
        """The ids of those pieces of evidence that rest on an original blocked for this scope: the original of
        a quote's text version, or any Fassung a Verlauf finding was computed from (``_sources``). One question
        for all ``rows`` together."""
        sources = {row["id"]: self._sources(db, row) for row in rows}
        blocked = self._blocked_among(db, {sha for found in sources.values() for sha in found})
        return {evidence for evidence, found in sources.items() if blocked.intersection(found)}

    def rests_on(self, claims) -> dict[int, dict]:
        """Per claim what it rests on **now**, for the protection decision (ADR-079): ``uid``, ``state_uid``,
        ``originals`` (the SHA-256 of every original behind its active evidence of every direction, also what
        only contradicts or gives context, and every Fassung a Verlauf finding was computed from) and
        ``hidden`` (why its wording or evidence must not be shown, or None).

        Reads only: nothing is swept, recorded or changed, so it may be asked inside a write transaction of
        this database. A permission that changed without having been recorded yet is not seen here; the
        decision reads every stored copy of every original itself."""
        found = {}
        with self._db() as db:
            for claim in sorted({int(c) for c in claims}):
                row = db.execute("SELECT * FROM claims WHERE id = ?", (claim,)).fetchone()
                if row is None:
                    found[claim] = {"uid": None, "state_uid": None, "originals": [], "hidden": "does not exist"}
                    continue
                active = set(self._active(db, claim))
                rows = [dict(r) for r in db.execute("SELECT * FROM evidence WHERE claim = ? ORDER BY id", (claim,))
                        if r["id"] in active]
                hidden = self._block(db, "claim", claim) or self._derived_hidden(db, claim)   # as ``claim()``
                found[claim] = {"uid": row["uid"], "state_uid": self._current_state(db, claim)["uid"],
                                "originals": sorted({sha for r in rows for sha in self._sources(db, r)}),
                                "hidden": hidden}
        return found

    def sources_ever(self, claims) -> dict[int, list[str] | None]:
        """Per claim the SHA-256 of every original any of its evidence rests or rested on: active, replaced,
        changed or withdrawn, of every direction (``_sources`` of every row of the claim, by the index
        ``evidence_claim``). ``None`` for a claim one of whose rows names no original that can be read from this
        database (a text version or a Verlauf reference that is gone, an entry that is no SHA-256): what cannot be
        established is never counted as nothing. Reads only (ADR-082: the draft of a flowing text for a model)."""
        found: dict[int, list[str] | None] = {}
        with self._db() as db:
            for claim in sorted({int(c) for c in claims}):
                named: set[str] = set()
                try:
                    for row in db.execute("SELECT id, kind, text_version, history_ref FROM evidence WHERE claim = ? "
                                          "ORDER BY id", (claim,)).fetchall():
                        sources = self._sources(db, row)
                        if not sources or any(not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)
                                              for sha in sources):
                            raise ValueError("no original")
                        named |= set(sources)
                except (TypeError, ValueError, KeyError, IndexError):
                    found[claim] = None
                    continue
                found[claim] = sorted(named)
        return found

    def output_subject(self, claims):
        """The subject for claims that are to leave this scope (ADR-079): made here, asked by the decision."""
        from open_intelligence.knowledge import subjects
        return subjects.claims(self, claims)

    def _sweep(self, claims: list[int], cache: dict | None = None) -> None:
        """Withdraw the evidence of these claims whose originals are gone or no longer permitted:
        recorded once, and the claim gets a new evidence state. Evidence already recorded as changed is asked as
        well (``_ask_changed``). Runs before every read."""
        cache = {} if cache is None else cache
        self._ask_changed(claims, cache)
        with self._db() as db:
            rows = [dict(r) for c in claims for r in db.execute(
                "SELECT * FROM evidence WHERE claim = ? AND id NOT IN (SELECT evidence FROM invalidations)", (c,))]
            found = []
            for row in rows:
                outcomes = [(sha, *self._permission(sha, cache)) for sha in self._sources(db, row)]
                withdrawn = next(((sha, d) for sha, o, d in outcomes if o == "withdrawn"), None)
                if withdrawn:
                    found.append((row, f"original {withdrawn[0][:12]}: {withdrawn[1]}"))
                elif any(o == "unavailable" for _, o, _ in outcomes):
                    self._unverifiable.add(row["id"])  # fail closed, but keep everything
                    continue
                self._unverifiable.discard(row["id"])
        if self.read_only:
            # Nothing is recorded in a scope that is only read: what would be withdrawn or would get a new
            # evidence state counts, for this object, as not checkable (hidden, never usable).
            self._unverifiable.update(row["id"] for row, _ in found)
            with self._db() as db:
                self._unverifiable.update(self._rests_on_blocked(db, [
                    row for claim in claims for row in db.execute(
                        "SELECT * FROM evidence WHERE claim = ?", (claim,)).fetchall()]))
            return
        if found:
            with self._transaction() as db:
                for row, detail in found:
                    db.execute("INSERT INTO invalidations (evidence, cause, detail, at, actor) SELECT ?, 'withdrawn', ?, ?, ? "
                               "WHERE NOT EXISTS (SELECT 1 FROM invalidations WHERE evidence = ?)",
                               (row["id"], detail, _now(), SYSTEM_FINDER, row["id"]))
                for claim in {row["claim"] for row, _ in found}:
                    self._new_state(db, claim, "evidence withdrawn (original gone or no longer permitted)")
        self._sweep_blocks(claims)

    def _ask_changed(self, claims: list[int], cache: dict | None = None) -> None:
        """Ask the originals of these claims' evidence recorded as changed (#207, Paket 3 point 4, owner decision of
        17.12.2026). Reads only and records nothing, so it also runs where nothing may be written (``HiddenWordings``
        without recording): a withdrawn original hides the piece as withdrawn (``_withdrawn_now``), one that cannot
        be checked hides it as not checkable (``_unverifiable``), both only while that holds; the „changed“ stays."""
        cache = {} if cache is None else cache
        with self._db() as db:
            rows = [dict(r) for c in claims for r in db.execute(
                "SELECT e.* FROM evidence e JOIN invalidations i ON i.evidence = e.id "
                "WHERE e.claim = ? AND i.cause = 'changed'", (c,))]
            sources = {row["id"]: self._sources(db, row) for row in rows}
        for evidence, shas in sources.items():
            outcomes = {self._permission(sha, cache)[0] for sha in shas}
            withdrawn, unchecked = "withdrawn" in outcomes, bool(outcomes - {"ok", "withdrawn"})
            (self._withdrawn_now.add if withdrawn else self._withdrawn_now.discard)(evidence)
            (self._unverifiable.add if unchecked and not withdrawn else self._unverifiable.discard)(evidence)

    def withdrawn_but_permitted(self) -> list[dict]:
        """Evidence recorded as withdrawn although every original it rests on may be read here now (#207, Paket 3
        point 7): a withdrawal recorded during a fault before Paket 3, or one whose cause was lifted later. Reads
        only and restores nothing; whether such evidence is to count again is a person's decision. Each entry
        names identifiers, the date and who recorded it, never a wording or a quote."""
        found, cache = [], {}
        with self._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT e.*, i.at AS withdrawn_at, i.actor AS withdrawn_by FROM evidence e "
                "JOIN invalidations i ON i.evidence = e.id WHERE i.cause = 'withdrawn' ORDER BY e.id")]
            for row in rows:
                sources = self._sources(db, row)
                if sources and all(self._permission(sha, cache)[0] == "ok" for sha in sources):
                    found.append({"evidence": row["id"], "claim": row["claim"], "kind": row["kind"],
                                  "withdrawn_at": row["withdrawn_at"], "withdrawn_by": row["withdrawn_by"],
                                  "originals": [sha[:12] for sha in sources]})
        return found

    def _sweep_blocks(self, claims: list[int]) -> None:
        """Evidence that rests on a blocked original leaves the current evidence state of its claim: the
        claim gets a new state (the person's earlier decision was for the old one). This covers what the
        block itself could not reach when it was set: a block of the public area, seen from a workspace, and
        the findings of a Verlauf that was computed from the blocked original (every original of the
        evidence counts, ``_sources``). Nothing is deleted: evidence, findings and decisions stay."""
        stale = []
        # read in portions, each in one state of the database, so the blocks are gone through once for a
        # portion and not for every block question of every claim that rests on a blocked original (#198 4.4)
        for portion in _portions(sorted(set(claims))) or [[]]:   # for no claim too: the block data is read
            with self._db() as connection, blocks.reading(connection) as db:
                evidence = {claim: db.execute("SELECT * FROM evidence WHERE claim = ?", (claim,)).fetchall()
                            for claim in portion}
                resting = self._rests_on_blocked(db, [row for rows in evidence.values() for row in rows])
                stale += [claim for claim, rows in evidence.items()
                          if any(row["id"] in resting for row in rows)
                          and json.loads(self._current_state(db, claim)["evidence"]) != self._active(db, claim)]
        if stale:
            with self._transaction() as db:
                for claim in stale:
                    self._new_state(db, claim, "evidence rests on a blocked original")

    # -- entries --------------------------------------------------------------------------------

    def add_entry(self, *, kind: str, identity: str, title: str, actor: str) -> int:
        if kind not in ENTRY_KINDS:
            raise KnowledgeError(f"kind of an entry must be one of {', '.join(ENTRY_KINDS)}")
        match = _IDENTITY.match(identity or "")
        if not match or match.group(1) not in IDENTITY_SCHEMES:
            raise KnowledgeError(f"identity must be scheme:value with a scheme of {', '.join(IDENTITY_SCHEMES)}")
        if (kind == "thema") != (match.group(1) == "thema") or (
                kind == "thema" and not TOPIC_NAME.fullmatch(match.group(2).strip())):
            # One rule for every entry point (C1.3): a topic is ``thema:<short name>``, and nothing else is.
            raise KnowledgeError("the short name of a topic has lower-case letters, digits and hyphens only "
                                 "(at most 63 characters, not starting with a hyphen); its identity is thema:<name>")
        with self._transaction() as db:
            try:
                return db.execute("INSERT INTO entries (kind, identity, title, created_at, created_by) "
                                  "VALUES (?, ?, ?, ?, ?)",
                                  (kind, identity.strip(), _text(title, "title"), _now(), actor)).lastrowid
            except sqlite3.IntegrityError:
                raise KnowledgeError(f"an entry {identity} already exists in {self.ctx.label}") from None

    def add_topic(self, name: str, *, title: str, actor: str) -> int:
        """A topic: an entry ``thema:<name>``, once per scope. The short name is its durable identity (lower-case
        letters, digits and hyphens), the title is what people read."""
        return self.add_entry(kind="thema", identity=f"thema:{(name or '').strip()}", title=title, actor=actor)

    def _entry_row(self, db, ref) -> dict:
        row = db.execute("SELECT * FROM entries WHERE id = ? OR identity = ?", (str(ref), str(ref))).fetchone()
        if row is None:
            raise KnowledgeError(f"no entry {ref} in {self.ctx.label}")
        entry = dict(row)
        entry["hidden"] = self._block(db, "entry", entry["id"])
        if entry["hidden"]:
            entry["title"] = entry["identity"] = None
        return entry

    def entries(self) -> list[dict]:
        with self._db() as db:
            return [self._entry_row(db, r["id"]) for r in db.execute("SELECT id FROM entries ORDER BY id")]

    def entry(self, ref: str | int) -> dict:
        with self._db() as db:
            return self._entry_row(db, ref)

    # -- model runs and claims ------------------------------------------------------------------

    @staticmethod
    def _insert_run(db, run: dict, actor: str) -> int:
        return db.execute(
            "INSERT INTO model_runs (provider, model, model_version, configuration, external, inputs, prompt_sha256, "
            "outcome, detail, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_text(run.get("provider", ""), "provider"), _text(run.get("model", ""), "model"),
             run.get("model_version", ""), json.dumps(run.get("configuration") or {}, sort_keys=True),
             1 if run.get("external") else 0, json.dumps(run.get("inputs") or [], sort_keys=True),
             run.get("prompt_sha256", ""), run.get("outcome", "ok"), run.get("detail", ""), _now(), actor)).lastrowid

    def _seen(self, *cases: str) -> dict[str, int]:
        """Which case of each name exists now (``CaseStore.incarnation``), taken when an operation that names
        cases begins, before it checks or prepares anything; ``_transaction_for`` compares it under the lock."""
        from open_intelligence.cases.store import CaseError, CaseStore
        try:
            return {case: CaseStore(self.ctx).incarnation(case) for case in cases if case}
        except CaseError as error:
            raise KnowledgeError(str(error)) from None

    @contextmanager
    def _shared_lock(self):
        """The deletion lock of the store, shared, unless this thread holds it already (shared, or exclusively in a
        deletion): it is never taken a second time by one thread (#192 5.3, U1)."""
        if scopes.holds_deletion_lock(self.ctx.root):
            yield
        else:
            with deletion_lock(self.ctx.root, exclusive=False):
                yield

    @contextmanager
    def _transaction_for(self, seen: dict[str, int], *, lock: bool = False):
        """The write transaction of something that names cases (a claim of a case, a relationship to one):
        the deletion lock is held shared until the commit, and under it each case must still be the case the
        operation saw when it began (``_seen``). ``CaseStore.delete`` holds the lock exclusively, so what is
        written for a case is written before its deletion (and belongs to the deleted case) or is refused; and
        what was checked and prepared for a case that was deleted and created again meanwhile is refused too,
        never stored for the new case. ``lock``: hold the lock also without a case (an original is involved)."""
        from open_intelligence.cases.store import CaseError, CaseStore
        with (self._shared_lock() if seen or lock else contextlib.nullcontext()), \
                self._transaction() as db:
            try:
                for case, number in seen.items():
                    CaseStore(self.ctx).same_incarnation(case, number)
            except CaseError as error:
                raise KnowledgeError(str(error)) from None
            yield db

    def _check_case(self, case: str) -> str:
        if case:
            from open_intelligence.cases.store import CaseError, CaseStore
            try:
                CaseStore(self.ctx).get(case)
            except CaseError as error:
                raise KnowledgeError(str(error)) from None
        return case

    def check_case_document(self, case: str, sha256: str, pointer: str = "") -> None:
        """Refuse an original as evidence of a case's claim unless it is a confirmed document of that case
        (one rule for every entry point, C1.0e). A claim without a case may cite any original this scope
        may read."""
        if not case:
            return
        from open_intelligence.cases.store import CaseError
        from open_intelligence.knowledge import marks
        try:
            documents = marks.documents(self.ctx, case)
        except CaseError as error:
            raise KnowledgeError(str(error)) from None
        if not any(d["sha256"] == sha256 and (d.get("json_pointer") or "") == (pointer or "")
                   for d in documents.values()):
            raise KnowledgeError(f"original {sha256[:12]} is no confirmed document of case {case}")

    def _insert_claim(self, db, *, text: str, kind: str, actor: str, case: str, supersedes: int | None,
                      origin: str, model_run: int | None, rendering: str | None = None,
                      attribution: str | None = None) -> int:
        if kind not in CLAIM_KINDS:
            raise KnowledgeError(f"kind of a claim must be one of {', '.join(CLAIM_KINDS)}")
        if rendering is not None and rendering not in RENDERINGS:
            raise KnowledgeError(f"rendering must be one of {', '.join(RENDERINGS)}")
        if rendering == "woertlich" and (origin != "person" or attribution is None):
            # Only the system makes a verbatim claim, from a verified quote or a computed finding
            # (add_verbatim_claim); a model never does, and no text typed by anyone is verbatim.
            raise KnowledgeError("a verbatim claim is made only from verified evidence (add_verbatim_claim)")
        if kind == "einordnung" and origin != "person":
            raise KnowledgeError("an Einordnung is always a person's; a model may propose a hypothesis instead")
        if supersedes is not None and db.execute("SELECT id FROM claims WHERE id = ?", (supersedes,)).fetchone() is None:
            raise KnowledgeError(f"no claim {supersedes} to supersede")
        claim = db.execute("INSERT INTO claims (text, kind, origin, model_run, case_name, supersedes, created_at, "
                           "created_by, rendering, attribution) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (_text(text, "the text of a claim"), kind, origin, model_run, case, supersedes, _now(),
                            actor, rendering, attribution)).lastrowid
        self._new_state(db, claim, "claim created")
        if supersedes is not None:
            # A corrected version keeps what its predecessors rested on (ADR-077): their bases become its own
            # (never a decision made for a predecessor), and its text must be the person's own as well.
            shares = {row["share"] for row in self._predecessor_bases(db, claim)}
            repeated = self._repeats_shared_wording(text, shares) if shares else None
            if repeated:
                raise KnowledgeError(f"the corrected claim repeats the wording of the shared claim of share "
                                     f"{repeated}, which the claim it corrects rests or rested on; a claim on the "
                                     "basis of a share is written in your own words, nothing of it is copied")
            self._inherit_bases(db, claim, actor)
        return claim

    def _predecessor_bases(self, db, claim: int) -> list[dict]:
        """Every basis row of the claims ``claim`` corrects, along the whole chain of ``supersedes``, nearest
        predecessor first."""
        rows, seen, current = [], {claim}, claim
        while True:
            row = db.execute("SELECT supersedes FROM claims WHERE id = ?", (current,)).fetchone()
            current = row["supersedes"] if row else None
            if current is None or current in seen:
                return rows
            seen.add(current)
            rows += [dict(r) for r in db.execute("SELECT * FROM claim_bases WHERE claim = ? ORDER BY id", (current,))]

    @staticmethod
    def _level(recorded) -> str:
        """The level a basis row records, fail closed: a missing or unknown one is the strictest (ADR-077)."""
        return recorded if recorded in scopes.PROTECTION_LEVELS else scopes.PROTECTION_LEVELS[-1]

    def _uncovered(self, db, claim: int) -> list[dict]:
        """The dependencies of the predecessors of ``claim`` it has no basis row of its own for (one per share
        and shared evidence state; a predecessor's basis that is not ended before an ended one). ``level`` of
        each is the strictest any row for that share and state recorded along the whole chain, whichever row
        is taken: choosing a basis that is not ended over an ended one never loses a level."""
        own = {(r["share"], r["state_uid"]) for r in db.execute(
            "SELECT share, state_uid FROM claim_bases WHERE claim = ?", (claim,))}
        found: dict[tuple, dict] = {}
        levels: dict[tuple, list] = {}
        for row in self._predecessor_bases(db, claim):
            key = (row["share"], row["state_uid"])
            if key in own:
                continue
            levels.setdefault(key, []).append(self._level(row["level"]))
            if key not in found or (found[key]["ended_at"] is not None and row["ended_at"] is None):
                found[key] = row
        return [{**row, "level": max(levels[key], key=scopes.PROTECTION_LEVELS.index)} for key, row in found.items()]

    def _inherit_bases(self, db, claim: int, actor: str) -> None:
        """Make the dependencies of the predecessors of ``claim`` its own: one basis row per share and shared
        evidence state it has none for yet. A basis that is not ended stays one (it has to hold for this claim
        too); an ended one stays ended, with its record, and **without** any decision: a decision made for a
        predecessor frees no corrected version. The level that went with the share goes along; where the
        predecessor's record does not tell it, the strictest level counts, whether the basis is ended or not,
        and it is the strictest any predecessor recorded for that share (``_uncovered``)."""
        for row in self._uncovered(db, claim):
            level = self._level(row["level"])
            db.execute("INSERT INTO claim_bases (claim, share, state_uid, source, at, actor, level, ended_at, "
                       "ended_by, ended_reason) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (claim, row["share"], row["state_uid"], row["source"], _now(),
                        _text(actor, "who corrects the claim"), level, row["ended_at"], row["ended_by"],
                        row["ended_reason"]))

    def add_claim(self, text: str, *, kind: str, actor: str, rendering: str, case: str = "",
                  supersedes: int | None = None) -> int:
        """A person's claim in their own words. ``rendering`` says how it renders its source (one of
        ``PERSON_RENDERINGS``) and must be given: the same rule for the command line, the Redaktion and any
        later entry point. Every such claim needs a person's decision to become usable; a verbatim claim is
        made only by ``add_verbatim_claim``. ``supersedes`` names the claim this one corrects; a claim that
        cannot be changed (blocked, or its text hidden) cannot be superseded either."""
        self._person_rendering(rendering)
        seen = self._seen(case)
        if supersedes is not None:
            self._sweep([supersedes])
        with self._transaction_for(seen) as db:
            if supersedes is not None and db.execute("SELECT 1 FROM claims WHERE id = ?", (supersedes,)).fetchone():
                self._changeable(db, supersedes)
            return self._insert_claim(db, text=text, kind=kind, actor=actor, case=case, supersedes=supersedes,
                                      origin="person", model_run=None, rendering=rendering)

    @staticmethod
    def _person_rendering(rendering: str) -> None:
        if rendering == "woertlich":
            raise KnowledgeError("a verbatim claim is made only from verified evidence (add_verbatim_claim); "
                                 "a text written by a person is a paraphrase or more")
        if rendering not in PERSON_RENDERINGS:
            raise KnowledgeError("say how the claim renders its source (rendering: "
                                 f"{', '.join(PERSON_RENDERINGS)}); a verbatim claim is made from a quote")

    def add_claim_with_quote(self, text: str, *, kind: str, actor: str, rendering: str, sha256: str, quote: str,
                             pointer: str = "", case: str = "") -> dict:
        """A person's claim together with the quote it rests on („Aussage aus diesem Dokument“, C1.2), stored
        in one transaction: both or nothing, so a failure never leaves a claim without the evidence it was
        made with. The rules are those of ``add_claim`` and ``add_quote``. A quote that is not found in the
        text is stored as such, on purpose (``status`` ``not_found``): the claim then counts as a hypothesis
        until a found quote evidences it."""
        self._person_rendering(rendering)
        seen = self._seen(case)
        version, check = self._prepare_quote({"sha256": sha256, "pointer": pointer, "quote": quote}, actor=actor)
        self.check_case_document(case, version["original_sha256"], pointer)
        with self._transaction_for(seen) as db:
            claim = self._insert_claim(db, text=text, kind=kind, actor=actor, case=case, supersedes=None,
                                       origin="person", model_run=None, rendering=rendering)
            evidence = self._insert_quote(db, claim, version, check, "supports", actor, None)
        return {"claim": claim, "evidence": evidence, "status": check["status"], "text_version": version["id"],
                "page": check.get("page")}

    # -- verbatim claims (C1.0d, ADR-068 „Editorial review principle“) ---------------------------

    def _source_label(self, sha256: str, pointer: str, case: str) -> str:
        """The document's name as the pages show it beside a quote: the case's label for it, else the original's
        title, else its file name, else provider, kind and record. The label and the title may be text a person
        typed (``case add --label``, the Redaktion's upload, ``originals import --title``); so this is the name
        of the document, never the source attribution of a verbatim claim (``_attribution_name``)."""
        if case:
            try:
                from open_intelligence.knowledge import marks
                for item in marks.documents(self.ctx, case).values():
                    if item["sha256"] == sha256 and (item.get("json_pointer") or "") == (pointer or ""):
                        return item["label"]
            except Exception:  # noqa: BLE001 - a case that cannot be read gives no label; fall back below
                pass
        _, retrieval = source_text.find_by_sha(self.ctx, self.authority, sha256)
        meta = retrieval.metadata or {}
        return (meta.get("title") or meta.get("original_filename")
                or f"{retrieval.provider} {retrieval.record_kind} {retrieval.record_id}")

    def _attribution_name(self, sha256: str, pointer: str, case: str, *, members: dict | None = None) -> str:
        """The document's name in the attribution („Laut …“) of a NEW verbatim claim: only what a source delivered,
        never what a person typed (#207, Paket 10, owner decision 15 of 19.12.2026; ADR-068). In this order:

        - the case's label for the document (the member ``_source_label`` names), only if a person did not type it
          (``CaseStore.typed_label``: not added by hand or from an order, not corrected), without the candidate
          suffix;
        - for a file a person imported (``LOCAL_FILE``): its file name, never the title, author or date typed at
          the import;
        - else the title the connector stored, then the file name, then provider, kind and record.

        The file name, too, was chosen by a person (README: a limit). Existing claims keep their attribution
        (``typed_sources`` lists those it differs from); ``add_verbatim_finding`` names the case's Verlauf.
        Earlier law a case holds (``cases.prior_law``) names the day of its text behind that, for the site gives every
        text of a law the same title; not for a file saved by hand, whose address a person stated.
        ``members``: the compared members read so far, by case (``typed_sources`` reads each case once)."""
        if case:
            from open_intelligence.cases.store import CANDIDATE_SUFFIX, CaseError, CaseStore
            members = {} if members is None else members
            if case not in members:
                try:
                    members[case] = CaseStore(self.ctx).compared(case)
                except CaseError:   # a case that cannot be read gives no label, as in ``_source_label``
                    members[case] = []
            compared = members[case]
            # sources before targets, as ``marks.documents`` numbers them: the same member ``_source_label`` takes
            member = next((m for m in sorted(compared, key=lambda m: m.role != "source")
                           if m.sha256 == sha256 and (m.pointer or "") == (pointer or "")), None)
            if member is not None and not CaseStore.typed_label(member):
                return member.label.removesuffix(CANDIDATE_SUFFIX)
        _, retrieval = source_text.find_by_sha(self.ctx, self.authority, sha256)
        meta = retrieval.metadata or {}
        if retrieval.provider == LOCAL_FILE:
            return meta.get("original_filename") or retrieval.record_id
        from open_intelligence.cases import prior_law
        from open_intelligence.cases.store import CaseStore
        recht = CaseStore(self.ctx).prior_law().get(sha256)
        return (meta.get("title") or meta.get("original_filename")
                or f"{retrieval.provider} {retrieval.record_kind} {retrieval.record_id}") \
            + (f" ({prior_law.version(recht)})" if recht and not recht.get("von_hand") else "")

    @staticmethod
    def verbatim_text(attribution: str, quote: str) -> str:
        """The only text a verbatim claim may have: the system's source reference and the quote."""
        return f"{attribution}: „{quote}“"

    def verbatim_at(self, version: int, start: int, end: int, *, case: str = "") -> list[int]:
        """The verbatim claims of ``case`` ('': of none) made from the quote at exactly this place of a text version, by
        id. What is recorded, hidden or not: whoever cites one asks ``status`` first."""
        with self._db() as db:
            return [row[0] for row in db.execute(
                "SELECT DISTINCT c.id FROM evidence e JOIN claims c ON c.id = e.claim WHERE e.kind = 'quote' AND "
                "e.text_version = ? AND e.char_start = ? AND e.char_end = ? AND c.rendering = 'woertlich' AND "
                "COALESCE(c.case_name, '') = ? ORDER BY c.id", (version, start, end, case))]

    def add_verbatim_claim(self, *, sha256: str, quote: str, actor: str, pointer: str = "", case: str = "",
                           kind: str = "quellenaussage", page: int | None = None) -> dict:
        """A verbatim claim: the source says these words. Made only from a quote verified now in the stored
        text version; its text is generated (source reference + quote) and adds nothing, so it needs no
        human review of its wording. It is a source statement (or a register value), never a fact. ``page``: the page
        the quote stands on, for one that stands on several (None: the first place counts)."""
        if kind not in ("quellenaussage", "registerangabe"):
            raise KnowledgeError("a verbatim claim is a source statement or a register value, never a fact")
        seen = self._seen(case)
        if kind == "registerangabe":
            _, retrieval = source_text.find_by_sha(self.ctx, self.authority, sha256)
            if retrieval.provider not in REGISTER_PROVIDERS:
                raise KnowledgeError(f"a register value comes from a register ({', '.join(sorted(REGISTER_PROVIDERS))}), "
                                     f"not from {retrieval.provider}; take it as a source statement")
        version, check = self._prepare_quote({"sha256": sha256, "pointer": pointer, "quote": quote}, actor=actor,
                                             page=page)
        self.check_case_document(case, version["original_sha256"], pointer)
        if check["status"] != "verified":
            raise KnowledgeError("the quote was not found verbatim in the stored text; a verbatim claim needs a "
                                 "verified quote")
        attribution = f"Laut {self._attribution_name(version['original_sha256'], pointer, case)}"
        with self._transaction_for(seen) as db:
            claim = self._insert_claim(db, text=self.verbatim_text(attribution, check["quote"]), kind=kind,
                                       actor=actor, case=case, supersedes=None, origin="person", model_run=None,
                                       rendering="woertlich", attribution=attribution)
            evidence = self._insert_quote(db, claim, version, check, "supports", actor, None)
        return {"claim": claim, "evidence": evidence, "page": check.get("page")}

    def typed_sources(self) -> list[dict]:
        """The existing verbatim claims made from a quote whose stored attribution differs from the one a new claim
        on the same quote would get now (``_attribution_name``; #207, Paket 10, owner decision 1b of 19.12.2026).
        Reads only and changes nothing: the claims keep their attribution, and a person decides about each one.

        In the order of their numbers, each ``{"claim", "hidden": False, "case", "old", "new"}``, the attributions
        as they may be shown (``Articles.shown_field``: ``[gesperrt]`` while one repeats hidden wording). A claim
        whose text is hidden, or whose original may not be shown here now, is ``{"claim", "hidden": True}``: its
        number only, nothing of its case, attribution or document. Its first piece of evidence is the quote it was
        made from (a claim from a Verlauf finding names the case's Verlauf and is not listed). Run it on a read-only
        store (``read_only=True``) and nothing is recorded; it reads every verbatim claim once."""
        if self.path.is_symlink() or not self.path.is_file():
            return []
        with self._db() as db:
            made = {r["claim"]: dict(r) for r in db.execute(
                "SELECT c.id AS claim, c.attribution AS stored, t.original_sha256 AS sha256, t.pointer AS pointer "
                "FROM claims c JOIN evidence e ON e.id = (SELECT MIN(id) FROM evidence WHERE claim = c.id) "
                "JOIN text_versions t ON t.id = e.text_version "
                "WHERE c.rendering = 'woertlich' AND c.attribution IS NOT NULL AND e.kind = 'quote' ORDER BY c.id")}
        ids = list(made)
        self._sweep(ids)
        present = self._case_presence()
        claims = {}
        for portion in _portions(ids):
            with self._db() as connection, blocks.reading(connection) as db:
                claims.update((claim_id, self._claim_row(db, claim_id, present)) for claim_id in portion)
        states = self.ctx.show_states((row["sha256"] for row in made.values()), (Operation.READ,),
                                      authority=self.authority)
        names: dict[tuple, str | None] = {}
        members: dict[str, list] = {}

        def name(row: dict, case: str) -> str | None:
            key = (row["sha256"], row["pointer"], case)
            if key not in names:
                try:
                    names[key] = f"Laut {self._attribution_name(row['sha256'], row['pointer'], case, members=members)}"
                except (StoreError, KnowledgeError):  # not readable now: not compared, listed as hidden
                    names[key] = None
            return names[key]
        found = []
        for claim_id, row in made.items():
            claim = claims[claim_id]
            new = name(row, claim["case_name"])
            if new == row["stored"]:
                continue
            if claim["text_hidden"] or states[row["sha256"]] != "ok" or new is None:
                found.append({"claim": claim_id, "hidden": True})
                continue
            found.append({"claim": claim_id, "hidden": False, "case": claim["case_name"], "old": row["stored"],
                          "new": new})
        # both attributions as they may be shown (the one rule of a field beside a text), asked in one search
        from open_intelligence.knowledge.articles import Articles
        listed = [r for r in found if not r["hidden"]]
        shown = iter(Articles(self).shown_fields([r[key] for r in listed for key in ("old", "new")]))
        for r in listed:
            r["old"], r["new"] = next(shown), next(shown)
        return found

    def add_verbatim_finding(self, *, case: str, designation: str, version: str, actor: str,
                             version_sha256: str | None = None) -> dict:
        """A verbatim claim from a history finding this store computes now: its text is the system's
        description of the finding, so it adds nothing and needs no human review of its wording."""
        if not case:
            raise KnowledgeError("a finding belongs to a case")
        seen = self._seen(case)
        record = self.compute(case, actor)  # this store's own computation: checked at once
        ref = self._located(record, designation, version, version_sha256)
        attribution = f"Laut Verlauf im Fall {case}"
        with self._transaction_for(seen) as db:
            claim = self._insert_claim(db, text=f"{attribution}: {history_refs.describe(ref)}.", kind="quellenaussage",
                                       actor=actor, case=case, supersedes=None, origin="person", model_run=None,
                                       rendering="woertlich", attribution=attribution)
            added = self._insert_history(db, claim, ref, record, True, "supports", None, actor)
        return {"claim": claim, **added}

    def _verbatim(self, claim: dict, evidence: list[dict], quote: str, finding: str, refs: dict) -> bool:
        """Whether a claim's wording is technically checked: it is verbatim, made by the system, rests on
        exactly one active supporting piece of evidence that is verified now, no active evidence contradicts
        it, and its text is exactly the source reference and that evidence (a quote) or that finding.
        Anything else needs a person: a contradiction is for people to weigh, never for the machine. ``refs``: the
        history references of ``evidence`` as read with it (``_status_rows``), so that nothing is read or brought up
        to date here (#207, Paket 3 point 5)."""
        if claim.get("rendering") != "woertlich" or claim["origin"] != "person" or not claim.get("attribution"):
            return False
        if any(e["direction"] == "contradicts" for e in evidence):
            return False
        supporting = [e for e in evidence if e["direction"] == "supports"]
        if len(supporting) != 1 or claim["text"] is None:
            return False
        item = supporting[0]
        if item["kind"] == "quote":
            return quote == "verified" and item["quote"] is not None and \
                claim["text"] == self.verbatim_text(claim["attribution"], item["quote"])
        if item["kind"] == "history" and finding == "verified":
            ref = refs.get(item["history_ref"])
            if ref is None or ref["snapshot"] is None:
                return False
            return claim["text"] == f"{claim['attribution']}: {history_refs.describe(ref)}."
        return False

    def propose(self, run: dict, proposals: list[dict], *, actor: str, since: tuple, also=None) -> dict:
        """Store the outcome of one model run: the run itself and, if it succeeded, its proposals as
        claims of origin ``model`` with their quote evidence. Proposals are never confirmed. If the
        run failed, or storing any proposal fails, no proposal is stored and the run is recorded as
        failed; existing knowledge is never touched. Returns {run, claims, outcome}.

        **A run is taken over whole or not at all** (K3a): one proposal that is refused (a quote over
        ``MAX_QUOTE_CHARS``, a kind or rendering a model may not give, an original that is no document of its
        case, a proposal the answer does not hold) fails the run; no proposal is shortened and none is left out
        on its own. The stored run says how many proposals were handed in, how many were stored and, if it
        failed, why, as a code with numbers (``TAKEOVER``), and names the run before it over the same inputs. A
        failed run is never changed by a later one. That a run was taken over says that its proposals are stored
        as proposals; it says nothing about whether a quote was found or supports its claim.

        **Under the shared deletion lock from its first read to its commit** (E-1 point 5, #192 6.8 and 6.10): the
        proof of the run is read, checked and marked as used inside that span, and no deletion can come between.
        ``since`` (required, P3-R3): the identity of the deletion identifier the run took before its first read
        (``output.begin``). A run with a proof is also compared with the identifier its proof recorded. If an
        original was deleted since either, or a deletion is open, nothing of the caller is stored: the run is
        recorded as failed with values of the code only (``DISCARDED_RUN``).

        ``also`` (ADR-082; ``Articles.store_model_result``): a function ``also(db, run_id, proof)`` called inside
        the write transaction, after the run and its claims are written and before the proof is marked as used.
        ``proof`` is the proof of the run as it was read under the lock (None for a run without one). What it
        writes is stored with the run or not at all: an error in it rolls everything back like any other, the run
        is recorded as failed and the proof stays unused."""
        marked: list = []
        proof = None            # the proof of the run as read under the lock below; handed to ``also``
        seen, early = {}, None
        received = len(proposals)
        # Why a run is not taken over, as its record keeps it (``TAKEOVER``): codes and numbers only.
        reason = {"code": "run_failed"}
        if run.get("outcome", "ok") == "ok":
            # Which case of each name exists, taken before the span (it reads no content); compared under the lock
            # when storing (``_transaction_for``), so a case deleted and made again before it is refused.
            try:
                seen = self._seen(*{p.get("case", "") for p in proposals})
            except KnowledgeError as error:
                early = error
        with self._shared_lock():
            try:
                now = scopes.deletion_identity(self.ctx.root)
            except scopes.ScopeError:
                now = None
            intact = now is not None and not scopes.deletions_open(self.ctx.root) \
                and isinstance(since, tuple) and len(since) == 3 and tuple(since) == tuple(now)
            if intact and run.get("proof") is not None:
                # A run with a proof is bound to the deletion identifier its proof recorded, on both paths: a
                # result made before a deletion is never stored after it, whatever ``since`` a caller hands in.
                # A proof that cannot be read is no binding either (fail closed: nothing of the caller is kept).
                try:
                    proof = protection.read_run(self.ctx, run.get("proof"), ledger=self.ledger())
                    intact = proof.get("deletion_identifier") == now[0]
                except (StoreError, ValueError):
                    intact = False
            if early is not None:
                run = {**run, "outcome": "failed", "detail": f"not stored: {early}"}
                reason = {"code": "run_refused"}
            if run.get("outcome", "ok") == "ok" and intact:
                position = None     # the proposal that is being checked or stored (from 1); None: the run as a whole
                try:
                    run = self._external_permitted(run, proposals)
                    # The limit of every quote of the run first: a run with a quote over it fails before anything
                    # is read, and before a text version is gained for an original another proposal cites.
                    for position, proposal in enumerate(proposals, 1):
                        for number, item in enumerate(proposal.get("evidence") or [], 1):
                            length = _quote_chars(item.get("quote"))
                            if length > MAX_QUOTE_CHARS:
                                raise _ProposalRefused(
                                    f"a new quote may have at most {MAX_QUOTE_CHARS} characters; this one has "
                                    f"{length}", "quote_too_long", proposal=position, evidence=number,
                                    length=length, limit=MAX_QUOTE_CHARS)
                    prepared = []
                    for position, proposal in enumerate(proposals, 1):
                        prepared.append((proposal, [self._prepare_quote(e, actor=actor)
                                                    for e in proposal.get("evidence") or []]))
                    for position, (proposal, evidence) in enumerate(prepared, 1):
                        for item, (version, _) in zip(proposal.get("evidence") or [], evidence):
                            self.check_case_document(proposal.get("case", ""), version["original_sha256"],
                                                     item.get("pointer", ""))
                    position = None
                    with self._transaction_for(seen, lock=True) as db:
                        run_id = self._insert_run(db, self._with_takeover(db, run, received, received, None), actor)
                        claims = []
                        for position, (proposal, evidence) in enumerate(prepared, 1):
                            case = self._check_case(proposal.get("case", ""))
                            rendering = proposal.get("rendering")
                            if rendering == "woertlich":  # a model's text is never verbatim by itself
                                raise KnowledgeError("a model proposal is never a verbatim claim")
                            claim = self._insert_claim(db, text=proposal.get("text", ""),
                                                       kind=proposal.get("kind", ""), actor=actor, case=case,
                                                       supersedes=None, origin="model", model_run=run_id,
                                                       rendering=rendering if rendering in RENDERINGS else None)
                            for item, (version, check) in zip(proposal.get("evidence") or [], evidence):
                                self._insert_quote(db, claim, version, check, item.get("direction", "supports"),
                                                   actor, None)
                            claims.append(claim)
                        position = None
                        if also is not None:
                            also(db, run_id, proof)
                        # Last step, with everything written and only the commit left: the proof of the run is
                        # marked as used, once and for good (``protection.use_run``). An error before this point
                        # rolls back and sets no mark; from here on the proof stays used whatever happens.
                        used = ((run.get("configuration") or {}).get("run_proof") or {}).get("run")
                        if used:
                            protection.use_run(self.ctx, used, self.authority.actor, ledger=self.ledger())
                            marked.append(used)
                    return {"run": run_id, "claims": claims, "outcome": "ok"}
                except (KnowledgeError, StoreError, source_text.OriginalError, sqlite3.DatabaseError) as error:
                    detail = f"not stored: {error}"
                    if isinstance(error, _ProposalRefused):
                        reason = dict(error.reason)
                    elif isinstance(error, sqlite3.DatabaseError):
                        reason = {"code": "store_error"}
                    elif position is not None:
                        reason = {"code": "proposal_refused", "proposal": position}
                    else:
                        reason = {"code": "run_refused"}
                    if marked:   # the error came at or after the commit
                        detail = (f"error while the run was stored: {error}. Whether it was stored is not certain; "
                                  "the proof of the run stays used and stores no further result")
                        reason = {"code": "outcome_uncertain"}
                    run = {**run, "outcome": "failed", "detail": detail}
            # The record of a failed run, under the same lock. If an original was deleted since the run began (or
            # a deletion is open), nothing the caller handed in is kept: it may hold the deleted wording. That
            # record of constants says nothing about the proposals either, not even how many there were.
            with self._transaction() as db:
                if intact:
                    accepted = None if reason["code"] == "outcome_uncertain" else 0
                    run_id = self._insert_run(db, self._with_takeover(db, {**run, "outcome": "failed"}, received,
                                                                      accepted, reason), actor)
                else:
                    run_id = self._insert_run(db, {**DISCARDED_RUN, "external": run.get("external") is True},
                                              DISCARDED_RUN["actor"])
        return {"run": run_id, "claims": [], "outcome": "failed"}

    @staticmethod
    def _with_takeover(db, run: dict, received: int, accepted: int | None, reason: dict | None) -> dict:
        """``run`` with the record of what became of its proposals in its configuration (``TAKEOVER``), made inside
        the transaction that stores the run: ``previous_run`` is the latest run stored so far with the same list of
        inputs. Whatever a caller put under that name is replaced; no stored run is changed."""
        inputs = json.dumps(run.get("inputs") or [], sort_keys=True)
        previous = None if inputs == "[]" else db.execute("SELECT max(id) FROM model_runs WHERE inputs = ?",
                                                          (inputs,)).fetchone()[0]
        return {**run, "configuration": {**(run.get("configuration") or {}), TAKEOVER: {
            "format": TAKEOVER_FORMAT, "received": received, "accepted": accepted, "reason": reason,
            "previous_run": previous}}}

    def _takeover_problems(self, db) -> list[str]:
        """One line for every model run whose record of the takeover contradicts itself or the run
        (``knowledge verify``; ``_takeover_problem``). A run without such a record (recorded before K3a, or
        discarded) is no problem. A line names the run and the kind of contradiction, nothing of the record's
        content. Reported only."""
        problems = []
        for row in db.execute("SELECT r.id, r.outcome, r.configuration, (SELECT count(*) FROM claims c WHERE "
                              "c.model_run = r.id) AS claims FROM model_runs r ORDER BY r.id").fetchall():
            if f'"{TAKEOVER}"' not in row["configuration"]:
                continue
            try:
                configuration = json.loads(row["configuration"])
            except ValueError:
                continue                    # not JSON: nothing of this record can be said to stand there
            if not isinstance(configuration, dict) or TAKEOVER not in configuration:
                continue
            problem = _takeover_problem(
                configuration[TAKEOVER], row["outcome"], row["id"], row["claims"],
                lambda run: db.execute("SELECT 1 FROM model_runs WHERE id = ?", (run,)).fetchone() is not None)
            if problem:
                problems.append(f"model run {row['id']}: its record of the takeover of proposals is inconsistent "
                                f"({problem})")
        return problems

    def ledger(self) -> protection.ErasureLedger:
        """The erasure ledger of this store for reading proofs of model runs (``knowledge/erasure.py``)."""
        return erasure.Ledger(self)

    def _external_permitted(self, run: dict, proposals: list[dict]) -> dict:
        """What a model run must bring before anything of it is stored (ADR-079, way 15), and the run as it is
        stored.

        **A run that brings proposals, or names originals, needs the proof of the run** (``run["proof"]``: the
        id under which the guard of the model adapter recorded it, ``data/protection.record_run``) **and the
        answer the proposals were read from** (``run["result"]``, the text the model answered). That a run
        names no original does not show that it processed none, so there is no exception for it.

        - The proof is read from this workspace. A caller's statement, a proof of another workspace or of
          another run, and the proof of a run with a stand-in for the adapter (synthetic) are refused. A proof
          is used once: ``propose`` marks it as used as the last step before the commit (``protection.use_run``).
        - The answer is one the run received: its SHA-256 is that of an answered request of the proof.
        - **Each proposal is one the answer holds, whole:** a proposal object of the answer with the same
          wording, kind, rendering and evidence (original, quote, direction). Strings that stand somewhere in
          the answer on their own cover nothing, and one object of the answer covers one proposal.
        - Every original the run names or a proposal cites is among the originals its requests were decided
          for.
        - Whether the run was external is taken from the proof (the classes of the endpoints), never from the
          caller. The level is asked of the one table again now.

        Only a run without proposals and without inputs stores no content of a model; it is a bare record,
        states ``external`` as before and is recorded as stated."""
        named = set(run.get("inputs") or []) | {e.get("sha256", "") for p in proposals
                                                 for e in p.get("evidence") or []}
        if not named and not proposals and "proof" not in run:
            if not isinstance(run.get("external"), bool):
                raise KnowledgeError("a model run must state whether it was external (external: true or false)")
            return run
        try:
            proof = protection.read_run(self.ctx, run.get("proof"), ledger=self.ledger())
            for kind in proof["endpoint_classes"]:
                protection.require_level(self.ctx, protection.Endpoint(kind))
        except (StoreError, ValueError) as error:
            raise KnowledgeError("a model run is stored only with the proof of the run: "
                                 f"{getattr(error, 'detail', '') or error}") from None
        if proof["synthetic"]:
            raise KnowledgeError("the proof of this run is that of a stand-in for the model adapter; it proves no "
                                 "request that was sent")
        result = run.get("result")
        if not isinstance(result, str) or not result.strip():
            raise KnowledgeError("a model run is stored with the answer its proposals were read from (result)")
        answer = hashlib.sha256(result.encode("utf-8")).hexdigest()
        if answer not in {r.get("answer_sha256") for r in proof["requests"]
                          if r["transmission"] == protection.ANSWERED}:
            raise KnowledgeError("the result is no answer of the run this proof was recorded for")
        # Every proposal that is taken over is one proposal object of the answer, whole: its wording, its kind,
        # its rendering and its evidence (which original, which quote, which direction) together. Each object
        # of the answer covers one proposal, so the same proposal twice needs the answer to hold it twice.
        offered = [_proposal_key(candidate) for candidate in _answer_proposals(result)]
        for position, proposal in enumerate(proposals, 1):
            key = _proposal_key(proposal)
            if key is None or key not in offered:
                raise _ProposalRefused(f"proposal {position} is not taken over as the answer of the run holds it "
                                       "(its wording, kind and evidence together)", "proposal_refused",
                                       proposal=position)
            offered.remove(key)
        beyond = sorted(named - set(proof["originals"]))
        if beyond:
            raise KnowledgeError(f"original {beyond[0][:12]} was not among those the requests of this run were "
                                 "decided for")
        stored = {key: value for key, value in run.items() if key != "result"}     # the answer itself is not kept
        return {**stored, "external": proof["external"],
                "configuration": {**(run.get("configuration") or {}), "run_proof": {
                    "run": proof["run"], "proof_sha256": proof["proof_sha256"],
                    "endpoint_classes": proof["endpoint_classes"], "answer_sha256": answer,
                    "unknown_transmissions": proof["unknown_transmissions"],
                    "deletion_identifier": proof.get("deletion_identifier", ""),
                    "local_verification": proof["local_verification"]}}}

    def _claim_row(self, db, claim_id: int, present=None) -> dict:
        """A claim as every reader and every rule sees it. ``case_name`` is its case only while that is the
        case it was made for (``_case_presence``); a claim of a case that was deleted keeps its text, evidence
        and decisions, but has no case any more: ``case_name`` is empty and ``former_case`` names the deleted
        one. So nothing treats it as a claim of a later case of the same name: not the case's page or list, not
        the rule for its evidence (``check_case_document``), not a Verlauf computed for it."""
        row = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no claim {claim_id} in {self.ctx.label}")
        claim = dict(row)
        claim["former_case"] = ""
        if claim["case_name"] and not (present or self._case_presence())(claim=claim):
            claim["former_case"], claim["case_name"] = claim["case_name"], ""
        claim["hidden"] = self._block(db, "claim", claim_id)
        claim["text_hidden"] = claim["hidden"] and f"claim {claim['hidden']}" or self._derived_hidden(db, claim_id)
        if claim["text_hidden"]:
            claim.update(dict.fromkeys(CLAIM_OWN_WORDING))
        return claim

    def _changeable(self, db, claim_id: int) -> dict:
        """The claim, if it may be changed or judged: not blocked, and its own text not hidden (it rests on
        withdrawn or blocked evidence until a person releases its text, or a source's permission cannot be
        checked now). One rule for every entry point (C1.0e): no evidence, assessment, link or successor is
        added to protected content. What protects or audits it stays possible: ``block`` (also with
        deletion), ``release_text``, ``verify``, ``unlink``, ``prune``. Call ``_sweep`` first."""
        claim = self._claim_row(db, claim_id)
        if claim["hidden"]:
            raise KnowledgeError(f"claim {claim_id} is blocked ({claim['hidden']}); it cannot be changed or judged")
        if claim["text_hidden"]:
            raise KnowledgeError(f"claim {claim_id} is protected ({claim['text_hidden']}); it cannot be changed or "
                                 "judged until its text is released")
        return claim

    def changeable(self, claim_id: int) -> dict:
        """The claim, if it may be changed or judged now; else ``KnowledgeError``. Every changing method
        checks this itself in its transaction; an entry point calls it only to refuse early."""
        self._sweep([claim_id])
        with self._db() as db:
            return self._changeable(db, claim_id)

    def _derived_hidden(self, db, claim_id: int) -> str | None:
        """Why a claim's own text must not be shown although the claim is not blocked: it may repeat
        what withdrawn or blocked evidence said (until a person releases the text), or the permission
        of one of its originals cannot be checked now."""
        hidden = {r["id"]: self._hidden_evidence(db, dict(r))
                  for r in db.execute("SELECT * FROM evidence WHERE claim = ?", (claim_id,))}
        if any(reason == "permission not checkable" for reason in hidden.values()):
            return "permission of a source not checkable"
        release = db.execute("SELECT evidence FROM text_releases WHERE claim = ? ORDER BY id DESC LIMIT 1",
                             (claim_id,)).fetchone()
        released = set(json.loads(release["evidence"])) if release else set()
        if {e for e, reason in hidden.items() if reason} - released:
            return "rests on withdrawn or blocked evidence (text not released)"
        return None

    def release_text(self, claim_id: int, *, actor: str, note: str) -> dict:
        """A person's decision, with its reason (``note``), that the claim's own text repeats nothing protected
        of its withdrawn or blocked evidence, so the text may be shown again. The evidence stays withdrawn or
        blocked and the claim is not usable on it; a later withdrawal hides the text again."""
        note = _text(note, "the reason (note) of a text release")
        self._sweep([claim_id])
        with self._transaction() as db:
            claim = self._claim_row(db, claim_id)
            if claim["hidden"]:
                raise KnowledgeError(f"claim {claim_id} is {claim['hidden']}")
            hidden = sorted(r["id"] for r in db.execute("SELECT * FROM evidence WHERE claim = ?", (claim_id,))
                            if self._hidden_evidence(db, dict(r)))
            if any(e in self._unverifiable for e in hidden):
                raise KnowledgeError("the permission of a source cannot be checked now; try again later")
            db.execute("INSERT INTO text_releases (claim, evidence, at, actor, note) VALUES (?, ?, ?, ?, ?)",
                       (claim_id, json.dumps(hidden), _now(), actor, note))
        return {"claim": claim_id, "evidence": hidden}

    def end_supersession(self, claim: int, successor: int, *, reason: str, actor: str) -> dict:
        """A person's decision that the corrected version ``successor`` no longer replaces ``claim`` (owner
        decision 5 of 17.12.2026): the one way back from a replacement, never taken by itself. ``reason``: a code of
        ``SUPERSESSION_END_REASONS`` (no free text). Refused unless ``successor`` names ``claim`` in ``supersedes``,
        the pair was not ended before, and ``claim`` may be changed (not blocked, its text not hidden). One
        transaction records the decision and gives ``claim`` a new evidence state: its earlier review decisions,
        the reviews of passages citing it and the shares of it were made for an earlier state and do not come
        back by themselves; a person reviews the claim anew. The successor keeps everything it has. Other
        corrected versions of ``claim`` still replace it. The claim index is built again."""
        if reason not in SUPERSESSION_END_REASONS:
            raise KnowledgeError(f"the reason of ending a replacement must be one of "
                                 f"{', '.join(SUPERSESSION_END_REASONS)}")
        actor = _text(actor, "who ends the replacement")
        if not _ends_kept():
            raise KnowledgeError(f"the knowledge database of {self.ctx.label} keeps no ended replacements")
        self._sweep([claim])
        with self._transaction() as db:
            for number in (claim, successor):
                if db.execute("SELECT 1 FROM claims WHERE id = ?", (number,)).fetchone() is None:
                    raise KnowledgeError(f"no claim {number} in {self.ctx.label}")
            row = db.execute("SELECT supersedes FROM claims WHERE id = ?", (successor,)).fetchone()
            if row["supersedes"] != claim:
                raise KnowledgeError(f"claim {successor} is no corrected version of claim {claim}; only the "
                                     "replacement of a claim by its corrected version can be ended")
            if db.execute("SELECT 1 FROM supersession_ends WHERE claim = ? AND successor = ?",
                          (claim, successor)).fetchone():
                raise KnowledgeError(f"the replacement of claim {claim} by claim {successor} was ended already")
            self._changeable(db, claim)
            at = _now()
            number = db.execute("INSERT INTO supersession_ends (claim, successor, reason, at, actor) "
                                "VALUES (?, ?, ?, ?, ?)", (claim, successor, reason, at, actor)).lastrowid
            uid = db.execute("SELECT uid FROM supersession_ends WHERE id = ?", (number,)).fetchone()["uid"]
            self._new_state(db, claim, f"replacement by claim {successor} ended")
            state = self._current_state(db, claim)["number"]
        # the claim index holds the usable claims: built again from what is usable now
        self.ctx.claim_index().clear()
        return {"claim": claim, "successor": successor, "reason": reason, "at": at, "actor": actor, "uid": uid,
                "state": state}

    def supersession_ends(self, claim: int) -> list[dict]:
        """Every ended replacement of ``claim`` by a corrected version, and every one in which ``claim`` was the
        corrected version: who ended it, when, and the reason code, in their order."""
        if not _ends_kept():
            return []
        with self._db() as db:
            # a claim is the successor of at most one claim, the one it names in ``supersedes``: by the key of the pair
            return [dict(r) for r in db.execute(
                "SELECT id, uid, claim, successor, reason, at, actor FROM supersession_ends WHERE claim = ? "
                "UNION SELECT id, uid, claim, successor, reason, at, actor FROM supersession_ends "
                "WHERE claim = (SELECT supersedes FROM claims WHERE id = ?) AND successor = ? ORDER BY id",
                (claim, claim, claim))]

    def hidden_among(self, claims) -> dict[int, str | None]:
        """Per claim why its wording must not be shown, or None (``claim()["text_hidden"]``), for many at once: their
        evidence is brought up to date first, as before every read. A claim that does not exist is not in the answer."""
        claims, found = sorted(set(claims)), {}
        self._sweep(claims)
        for portion in _portions(claims):       # each in one state; the public area opened once for a portion
            with self._db() as connection, blocks.reading(connection) as db:
                for claim in portion:
                    if db.execute("SELECT 1 FROM claims WHERE id = ?", (claim,)).fetchone():
                        blocked = self._block(db, "claim", claim)
                        found[claim] = blocked and f"claim {blocked}" or self._derived_hidden(db, claim)
        return found

    def claim(self, claim_id: int) -> dict:
        self._sweep([claim_id])
        with self._db() as connection, blocks.reading(connection) as db:     # one state; the public area opened once
            return self._claim_row(db, claim_id)

    def claims(self, *, case: str | None = None, supersedes: int | None = None) -> list[dict]:
        """The claims, in the order of their ids. ``case``: only those of this case as it exists now;
        ``supersedes``: only those that correct this claim (K3a: the page of a claim asks for these alone and
        no longer reads every claim of the case to pick them out)."""
        with self._db() as db:
            wanted = [(name, value) for name, value in (("case_name", case), ("supersedes", supersedes))
                      if value is not None]
            sql = "SELECT id FROM claims" + (" WHERE " + " AND ".join(f"{name} = ?" for name, _ in wanted)
                                             if wanted else "")
            ids = [r["id"] for r in db.execute(sql + " ORDER BY id", [value for _, value in wanted])]
        self._sweep(ids)
        present = self._case_presence()
        rows = []
        for portion in _portions(ids):
            with self._db() as connection, blocks.reading(connection) as db:
                rows += [self._claim_row(db, claim_id, present) for claim_id in portion]
        # the claims of a case are those of the case that exists now, not of a deleted one of the same name
        return rows if case is None else [row for row in rows if row["case_name"] == case]

    def claims_page(self, *, case: str | None, page: int, size: int) -> dict:
        """One page of ``claims(case=…)`` (``case`` ``None``: of all claims): ``rows`` are the rows
        ``claims(case=case)`` gives at the places
        ``(page - 1) * size`` to ``page * size``, ``total`` is how many it gives in all, ``page`` the page
        shown (the last one if there are fewer) and ``pages`` their number. Which claims belong to the case is
        read from the claims alone, as in ``claim_counts``; evidence, blocks and permissions are read for the
        rows of the page only (#198 4.6). A blocked claim keeps its place and comes without text, as in
        ``claims``."""
        present = self._case_presence()
        with self._db() as db:
            found = db.execute("SELECT id, case_name, created_at FROM claims"
                               + ("" if case is None else " WHERE case_name = ?") + " ORDER BY id",
                               () if case is None else (case,))
            ids = [row["id"] for row in found if not case or present(claim=row)]
        pages = max(1, -(-len(ids) // size))
        page = min(max(page, 1), pages)
        shown = ids[(page - 1) * size:page * size]
        self._sweep(shown)
        rows = []
        for portion in _portions(shown):
            with self._db() as connection, blocks.reading(connection) as db:
                rows += [self._claim_row(db, claim_id, present) for claim_id in portion]
        return {"rows": rows, "total": len(ids), "page": page, "pages": pages}

    def claim_counts(self) -> dict[str, int]:
        """How many claims each case has now, by its name, and under ``""`` how many belong to no case: the
        numbers ``claims()`` gives when its rows are counted by ``case_name`` (a claim of a deleted case counts
        as belonging to none), read from the claims alone. For a page that shows only these numbers (K3a): it
        reads no evidence, no block and no permission, and shows nothing of a claim."""
        present, counts = self._case_presence(), {}
        with self._db() as db:
            for row in db.execute("SELECT id, case_name, created_at FROM claims"):
                name = row["case_name"] if row["case_name"] and present(claim=row) else ""
                counts[name] = counts.get(name, 0) + 1
        return counts

    # -- claim index (derived, C1.4) ------------------------------------------------------------

    def usable_claims(self, ids: list[int] | None = None) -> list[dict]:
        """The claims that may be used now (``status``: evidenced, decided, not superseded, text not hidden),
        each with its ``status``; ``ids``: only among these (unknown ids are skipped). The one answer to
        „what may a search in claims show“: asked at every search for every candidate."""
        if ids is None:
            rows = self.claims()
        else:
            wanted = list(dict.fromkeys(ids))
            self._sweep(wanted)
            present, rows = self._case_presence(), []
            for portion in _portions(wanted):
                with self._db() as connection, blocks.reading(connection) as db:
                    rows += [self._claim_row(db, claim_id, present) for claim_id in portion
                             if db.execute("SELECT 1 FROM claims WHERE id = ?", (claim_id,)).fetchone()]
        rows = [claim for claim in rows
                if not (claim["hidden"] or claim["text_hidden"] or claim["text"] is None)]
        statuses = self.statuses([claim["id"] for claim in rows])
        return [{**claim, "status": statuses[claim["id"]]} for claim in rows
                if claim["id"] in statuses and statuses[claim["id"]]["usable"]]

    # -- shares (C2.1, ADR-076) -----------------------------------------------------------------

    def _share_purpose(self, purpose: str) -> None:
        """The purpose of a share is read by the other workspace: it follows the one rule of typed fields (Paket 9,
        owner decision 7, ``articles.plain_field_obstacles``). It may not repeat wording hidden here or the wording
        of a claim shared with this workspace, nor hold ``[[``; what cannot be checked now is refused. The message
        names the field, never the wording. Reads only."""
        from open_intelligence.knowledge.articles import plain_field_obstacles   # it imports this module
        found = plain_field_obstacles(self.ctx, self.authority, {"the purpose of the share": purpose})
        if found:
            raise KnowledgeError(f"nothing shared: {found[0]}")

    def share(self, claims: list[int], target: str, *, purpose: str, actor: str, carry: bool = False) -> list[dict]:
        """Share claims of this workspace with one other workspace (``target``: its label or id), each as its
        own share bound to the claim's **current evidence state**, for the stated purpose. All of them or none.

        Never a whole workspace: ``claims`` are the ids the operator chose, each checked and recorded on its
        own. A claim is shared only while it is usable now (evidenced, decided, not superseded, text not
        hidden); a claim that is not is refused, and nothing is shared.

        Protection: both workspaces must have a protection level. If the target is less strict than this
        workspace, sharing needs the explicit decision ``carry=True`` that the stricter level goes with the
        claim (recorded; whoever reads the share applies the strictest of the levels). Passing excerpts on
        needs ``Operation.REFERENCE``. Nothing is copied: the share is the only thing stored, here."""
        self.authority.require(Operation.REFERENCE)
        purpose = _text(purpose, "the purpose of a share")
        if len(purpose) > 500 or any(ord(c) < 32 for c in purpose):
            raise KnowledgeError("the purpose of a share is one line of at most 500 characters")
        self._share_purpose(purpose)
        ids = list(dict.fromkeys(int(c) for c in claims))
        if not ids:
            raise KnowledgeError("name the claims to share; a workspace is never shared as a whole")
        if not self.ctx.is_private:
            raise KnowledgeError("the public area is read by every workspace; nothing of it is shared")
        own = self.ctx.scope.split(":", 1)[1]
        try:
            workspace = scopes.WorkspaceRegistry(self.ctx.root).resolve(target)
        except scopes.ScopeError as error:
            raise KnowledgeError(f"target workspace: {error}") from None
        if workspace.workspace_id == own:
            raise KnowledgeError("a claim is shared with another workspace, not with its own")
        registry = scopes.WorkspaceRegistry(self.ctx.root)
        directories = {own: registry.path(own), workspace.workspace_id: registry.path(workspace.workspace_id)}

        def levels(inherited=()) -> tuple[str, bool]:
            """(this workspace's level, whether it is stricter than the target's), read now; refuses unless
            both have a level and, where this one is stricter, the operator decided that it goes with the
            claim."""
            level = scopes.read_protection(directories[own])
            other = scopes.read_protection(directories[workspace.workspace_id])
            if level is not None and all(extra in scopes.PROTECTION_LEVELS for extra in inherited):
                # a claim on the basis of a share carries the level that came with that share (ADR-077)
                level = max([level, *inherited], key=scopes.PROTECTION_LEVELS.index)
            elif inherited:
                level = None
            if level is None or other is None:
                raise KnowledgeError("both workspaces need a protection level; nothing leaves a workspace "
                                     "without one")
            stricter = scopes.PROTECTION_LEVELS.index(level) > scopes.PROTECTION_LEVELS.index(other)
            if stricter and not carry:
                raise KnowledgeError(
                    f"workspace {workspace.label} is less strict ({other}) than this one ({level}); sharing "
                    "needs the explicit decision that the stricter level goes with the claim")
            return level, stricter
        levels()  # refused early, before anything else is read
        # A hidden wording without its mark would be overlooked below: here, as before an approval, and in the public
        # area. Not asked at the readings of a share (``knowledge verify`` finds it).
        from open_intelligence.knowledge.articles import public_marks_obstacles   # it imports this module
        with self._db() as db:
            wanting = marks_wanting(db)
        if wanting:
            raise StoreError("store_unavailable", wanting)
        if found := public_marks_obstacles(self.ctx, self.authority, "the text"):
            raise KnowledgeError(f"nothing shared: {found[0]}")
        usable = {c["id"]: c for c in self.usable_claims(ids)}  # brings their evidence up to date first
        for claim in ids:
            if claim not in usable:
                self.claim(claim)  # an unknown claim says so
                raise KnowledgeError(f"claim {claim} is not usable now; only a usable claim is shared")
        made = []
        # The protection levels are read again immediately before the shares are stored, and cannot change
        # until they are: both manifests are locked (shared) against ``set_protection``, which changes a level
        # under the exclusive lock of its workspace. So the explicit decision to carry a stricter level is
        # asked for the levels the share is stored under, never for levels read a moment earlier; a change
        # waits and then applies to every read. Always in the same order (by id), so two shares in opposite
        # directions cannot wait for each other.
        with contextlib.ExitStack() as locks:
            for workspace_id in sorted(directories):
                locks.enter_context(scopes._locked(directories[workspace_id] / scopes.LOCK, shared=True))
            level, stricter_here = levels([usable[c]["status"]["basis_protection"] for c in ids
                                           if usable[c]["status"]["basis"] != "none"])
            self._share_purpose(purpose)   # asked once more right before the shares are stored
            made = self._store_shares(ids, usable, workspace, level, stricter_here, purpose, actor)
        return [self.share_record(share) for share in made]

    def _store_shares(self, ids, usable, workspace, level, stricter_here, purpose, actor) -> list[int]:
        from open_intelligence.knowledge.articles import HiddenWordings
        made = []
        hidden = HiddenWordings(self, False)     # read only, as everything else checked under the lock
        with self._transaction() as db:
            # Checked again in full under the write lock of this database, immediately before anything is
            # stored: no decision, successor, block or new evidence can be committed here until the shares are.
            # A rejecting decision or a successor does not change the evidence state, so comparing the state
            # alone would miss it. What lies outside this database (a source's rules, the public area's
            # blocks) is read here once more as well.
            for claim in ids:
                self._changeable(db, claim)
                state = self._current_state(db, claim)
                now = self._status_now(claim)
                sources = self.claim_sources(claim)
                # the level that goes with the claim through its bases, as it is now: one made stricter since
                # the levels were decided on above is not shared under the weaker one
                inherited = now["basis_protection"]
                if now["basis"] != "none" and (
                        inherited not in scopes.PROTECTION_LEVELS or level not in scopes.PROTECTION_LEVELS
                        or scopes.PROTECTION_LEVELS.index(inherited) > scopes.PROTECTION_LEVELS.index(level)):
                    raise KnowledgeError(f"the protection level that goes with claim {claim} through its basis "
                                         "became stricter meanwhile; share it again")
                if (not now["usable"] or state["number"] != usable[claim]["status"]["state"]
                        or self._blocked_among(db, sources)
                        or any(self._permission(sha256)[0] != "ok" for sha256 in sources)):
                    raise KnowledgeError(f"claim {claim} is not usable now; only a usable claim is shared")
                # nothing hidden goes with the claim into the other workspace (#207, Paket 2d; r3-wege-3)
                handed = self.hands_on_hidden(claim, hidden)
                if handed:
                    raise KnowledgeError(f"claim {claim} hands on hidden wording ({handed}); it is not shared")
                if db.execute("SELECT 1 FROM shares WHERE claim = ? AND state = ? AND target = ? AND revoked_at "
                              "IS NULL", (claim, state["id"], workspace.workspace_id)).fetchone():
                    raise KnowledgeError(f"claim {claim} is already shared with {workspace.label} in this "
                                         "evidence state")
                share = db.execute(
                    "INSERT INTO shares (claim, state, target, purpose, source_protection, carried, created_at, "
                    "created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (claim, state["id"], workspace.workspace_id, purpose, level, 1 if stricter_here else 0,
                     _now(), _text(actor, "who shares"))).lastrowid
                made.append(share)
        return made

    def _share_row(self, db, ref) -> dict:
        row = db.execute("SELECT * FROM shares WHERE uid = ?" if isinstance(ref, str) and UID_PATTERN.fullmatch(ref)
                         else "SELECT * FROM shares WHERE id = ?", (ref,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no share {ref} in {self.ctx.label}")
        return dict(row)

    def _share_state(self, db, row: dict) -> str:
        """``revoked``; ``changed`` (the claim has another evidence state than the one shared: to be shared
        again); or ``active``."""
        if row["revoked_at"] is not None:
            return "revoked"
        return "active" if self._current_state(db, row["claim"])["id"] == row["state"] else "changed"

    def share_record(self, ref) -> dict:
        """One share of this workspace (by id or uid) with its ``status`` now and the uids of its claim and
        evidence state. For the workspace that shared; the target reads through ``shared_content``."""
        with self._db() as db:
            row = self._share_row(db, ref)
            row["status"] = self._share_state(db, row)
            row["claim_uid"] = db.execute("SELECT uid FROM claims WHERE id = ?", (row["claim"],)).fetchone()[0]
            state = db.execute("SELECT uid, number FROM evidence_states WHERE id = ?", (row["state"],)).fetchone()
            row["state_uid"], row["state_number"] = state["uid"], state["number"]
        return row

    def shares(self, claim: int | None = None) -> list[dict]:
        """The shares this workspace gave (of one claim, or all), oldest first, each with its status now. A purpose
        that repeats wording hidden here now, or that cannot be checked now, is given as ``[gesperrt]`` (Paket 9:
        the purpose is a field typed beside the content; hidden wording is hidden everywhere, Paket 8)."""
        with self._db() as db:
            ids = [r["id"] for r in db.execute(
                "SELECT id FROM shares" + (" WHERE claim = ?" if claim is not None else "") + " ORDER BY id",
                (claim,) if claim is not None else ())]
        return self._shown_share_purposes([self.share_record(share) for share in ids])

    def _shown_share_purposes(self, records: list[dict]) -> list[dict]:
        """``records`` (of ``share_record``) with each purpose and each reason of a revocation as it may be shown:
        ``[gesperrt]`` while it repeats wording hidden here now, or this cannot be checked now
        (``Articles.shown_field``); read only, nothing stored changes. The one mask for every way a share of this
        workspace is given out (``shares``, ``revoke_share``; the Redaktion's claim page reads ``shares``). Both are
        typed beside the content (Paket 9; hidden is hidden everywhere, Paket 8)."""
        if records:                                      # a share always has a purpose (``share``)
            from open_intelligence.knowledge.articles import Articles   # it imports this module
            # asked by a store that is only read, as the workspace it is shared with asks: both show the same
            articles = Articles(KnowledgeStore(self.ctx, self.authority, read_only=True))
            texts = articles._hidden_texts(record=False)
            records = [{**r, "purpose": articles.shown_field(r["purpose"], texts),
                        "revoked_reason": articles.shown_field(r.get("revoked_reason"), texts)} for r in records]
        return records

    def revoke_share(self, ref, *, reason: str, actor: str) -> dict:
        """Revoke a share (by id or uid), with who, when and why. It holds for the very next read of the target;
        a revoked share stays revoked and stays recorded."""
        reason = _text(reason, "the reason of a revocation")
        if len(reason) > 500 or any(ord(c) < 32 for c in reason):
            raise KnowledgeError("the reason of a revocation is one line of at most 500 characters")
        with self._transaction() as db:
            row = self._share_row(db, ref)
            if row["revoked_at"] is not None:
                raise KnowledgeError(f"share {row['id']} is already revoked")
            db.execute("UPDATE shares SET revoked_at = ?, revoked_by = ?, revoked_reason = ? WHERE id = ?",
                       (_now(), _text(actor, "who revokes"), reason, row["id"]))
        # revoking is what a person does after something was hidden: the record given back names the purpose as
        # ``shares`` does (Paket 9, hidden is hidden everywhere)
        return self._shown_share_purposes([self.share_record(row["id"])])[0]

    def shared_content(self, share_uid: str, *, target: str) -> dict:
        """What the workspace ``target`` (its id) may see of one share of this workspace, **now**. The one way
        from a share to content; it gives the claim and its evidence of that share and nothing else of this
        workspace.

        ``{"status": ...}``: ``active`` with ``claim`` (text, kind, rendering, the checks) and ``evidence``
        (quote, page, the document's name; or a Verlauf finding's label); or without any content ``revoked``,
        ``changed`` (the claim has another evidence state than the one shared), ``unavailable`` (the claim is
        not usable now: blocked, deleted, a source no longer permitted or not checkable, superseded) or
        ``unknown`` (no such share for this target: the same answer whatever the reason).

        The order matters: the content is read first, the share and the claim's evidence state are read
        **again afterwards**, and the content is given only if the share is still active then. A revocation or
        a new evidence state that comes while the content is read leaves nothing of it in the answer."""
        def standing() -> tuple[dict | None, str, str | None]:
            # one connection: the share, the uid of its evidence state, and last of all whether it stands
            with self._db() as db:
                row = db.execute("SELECT * FROM shares WHERE uid = ? AND target = ?", (share_uid, target)).fetchone()
                if row is None:
                    return None, "unknown", None
                uid = db.execute("SELECT uid FROM evidence_states WHERE id = ?", (row["state"],)).fetchone()
                return dict(row), self._share_state(db, dict(row)), uid["uid"] if uid else None
        row, status, _ = standing()
        if status != "active":
            return {"status": status}
        usable = self.usable_claims([row["claim"]])
        if not usable:
            return {"status": "unavailable"}
        claim = usable[0]
        # Nothing hidden of this workspace goes out with the claim (#207, Paket 2d; r3-wege-3): read only, nothing
        # is written into this workspace for the reader. Marks not computed, or made another way, give nothing
        # (``HiddenWordings.look_up`` refuses); a mark row missing as a whole is found by ``knowledge verify``.
        from open_intelligence.knowledge.articles import Articles, HiddenWordings
        texts = HiddenWordings(self, False)
        try:
            if self.hands_on_hidden(claim["id"], texts):
                return {"status": "unavailable"}
        except StoreError:
            return {"status": "unavailable"}
        evidence = []
        for item in self.evidence_view(claim["id"], context_chars=0):
            if not item["active"] or item["hidden"]:
                continue
            if item["kind"] == "quote" and item["quote"] is not None:
                evidence.append({"kind": "quote", "direction": item["direction"], "quote": item["quote"],
                                 "page": item["page"], "title": item.get("title") or "",
                                 "status": item["quote_status"]})
            elif item["kind"] == "history" and item.get("ref") and item["ref"]["snapshot"] is not None:
                evidence.append({"kind": "history", "direction": item["direction"], "quote": None, "page": None,
                                 "title": item.get("title") or "", "status": "history"})
        # The name of a document or a Fassung is a field beside the evidence: ``[gesperrt]`` while it repeats hidden
        # wording or cannot be checked now, as the purpose of the share is.
        for item, title in zip(evidence, Articles(self).shown_fields([i["title"] for i in evidence], texts), strict=True):
            item["title"] = title
        sources = self.claim_sources(claim["id"])
        state = claim["status"]
        # Read last, and nothing is read after it: only what is still shared now is given out.
        again, status, state_uid = standing()
        if status != "active" or again != row or state_uid is None:
            return {"status": "unknown" if again is None else status if status != "active" else "unavailable"}
        return {"status": "active",
                "claim": {"uid": claim["uid"], "state_uid": state_uid, "text": claim["text"],
                          "kind": state["effective_kind"], "rendering": state["rendering"],
                          "checks": {k: state[k] for k in ("support", "corroboration", "quote", "finding",
                                                           "wording", "decided_by_wording")}},
                "evidence": evidence, "sources": sorted(sources),
                # the level that came with the shares this claim itself rests on, if any (ADR-077)
                "inherited_protection": state["basis_protection"]}

    # -- bases: a claim of this workspace on a share another workspace gave it (C2.2, ADR-077) --

    def _standing(self, uids) -> dict[str, dict]:
        """Whether shares addressed to this workspace may be used now: ``knowledge.shared.standing``, the one
        answer (imported here because that module reads through this one)."""
        from open_intelligence.knowledge import shared
        uids = sorted(set(uids))
        return shared.standing(self.ctx, self.authority, uids) if uids else {}

    def _basis_now(self, claim_id: int, read: dict | None = None) -> dict:
        """Every basis a claim has or had, oldest first, and what follows for the claim now. Reads only.

        Per basis: ``ended`` and ``released`` (a person decided after its end that the claim stands without
        it, **for the evidence state the claim has now**), ``holds`` (not ended, and it is the share it
        names, usable here, in the evidence state it was bound to), ``status`` (``active``, ``revoked``,
        ``changed``, ``unavailable``, ``ended``, ``released``, ``inherited``). ``inherited``: a dependency of
        a claim this one corrects that it has no row of its own for (a claim corrected before the rule that
        copies them); it counts as ended and undecided, so nothing gets lost along a chain of corrections.

        ``state``: ``none`` (never a basis, here or in a predecessor); ``affected`` (a basis that is not ended
        may not be used); ``ended`` (a basis was ended and no person decided for the current evidence state:
        ending frees nothing by itself); ``ok`` (every basis that is not ended holds, every ended one is
        released, and at least one is not ended); ``released`` (every basis is ended and released). Only
        ``none``, ``ok`` and ``released`` leave the claim usable (``BASIS_HOLDS``).

        ``protection``: the strictest level that goes or ever went with its shares, None without bases or
        while a basis that is not ended may not be used. A level, once it held, stays: the level recorded for
        a basis is never undercut by a later reading, and where it cannot be told (no record, an inherited
        dependency) the strictest level counts. What was written on a protected claim does not lose the
        protection because the share was revoked, became unreadable, or the reference to it was ended."""
        if read is None:       # ``read``: what ``_basis_rows`` took from the database with the claim's status rows
            with self._db() as db:
                read = self._basis_rows(db, claim_id)
        if not read["rows"] and not read["inherited"]:
            return {"state": "none", "protection": None, "bases": []}
        rows, inherited, history, decided = read["rows"], read["inherited"], read["history"], read["decided"]
        standing = self._standing(row["share"] for row in rows if row["ended_at"] is None)
        strictest = scopes.PROTECTION_LEVELS[-1]
        bases, levels = [], list(history)
        for row in rows:
            ended, released = row["ended_at"] is not None, row["id"] in decided
            recorded = self._level(row["level"])  # no record: the strictest, for an ended basis and any other
            if ended:
                holds, status = False, "released" if released else "ended"
                levels.append(recorded)
            else:
                now = standing[row["share"]]
                holds = now["status"] == "active" and now["state_uid"] == row["state_uid"] \
                    and now["protection"] in scopes.PROTECTION_LEVELS
                status = now["status"] if now["status"] != "active" or holds else "changed"
                levels.append(max([now["protection"], recorded], key=scopes.PROTECTION_LEVELS.index)
                              if holds else None)
            bases.append({"basis": row["id"], "uid": row["uid"], "share": row["share"],
                          "state_uid": row["state_uid"], "holds": holds, "status": status, "ended": ended,
                          "released": ended and released})
        for row in inherited:
            levels.append(strictest)
            bases.append({"basis": row["id"], "uid": row["uid"], "share": row["share"],
                          "state_uid": row["state_uid"], "holds": False, "status": "inherited", "ended": True,
                          "released": False, "of": row["claim"]})
        live = [base for base in bases if not base["ended"]]
        if not all(base["holds"] for base in live):
            return {"state": "affected", "protection": None, "bases": bases}
        protection = max(levels, key=scopes.PROTECTION_LEVELS.index)
        if any(base["ended"] and not base["released"] for base in bases):
            return {"state": "ended", "protection": protection, "bases": bases}
        return {"state": "ok" if live else "released", "protection": protection, "bases": bases}

    def _basis_rows(self, db, claim_id: int) -> dict:
        """What ``_basis_now`` takes from this database, read in ``db``."""
        rows = [dict(r) for r in db.execute("SELECT * FROM claim_bases WHERE claim = ? ORDER BY id", (claim_id,))]
        inherited = self._uncovered(db, claim_id)
        if not rows and not inherited:
            return {"rows": [], "inherited": [], "history": [], "decided": set()}
        # every level recorded along the chain of corrections, whether or not this claim has a row of its
        # own for that share: a level that held for a predecessor holds for every claim that corrects it
        history = [self._level(r["level"]) for r in self._predecessor_bases(db, claim_id)]
        state_uid = self._current_state(db, claim_id)["uid"]
        decided = {r["basis"] for r in db.execute(
            "SELECT basis FROM basis_releases WHERE claim = ? AND state_uid = ?", (claim_id, state_uid))}
        return {"rows": rows, "inherited": inherited, "history": history, "decided": decided}

    def _repeats_shared_wording(self, text: str, share_uids) -> str | None:
        """The uid of a share among these whose claim text or quote ``text`` repeats (without regard to case
        and white space, from ``MIN_REUSE_CHARS`` on), or None. Only shares usable here now can be compared."""
        from open_intelligence.knowledge import shared
        own = text_norm(text)
        for uid, wording in shared.wording(self.ctx, self.authority, sorted(set(share_uids))):
            if repeats(wording_norm(wording), own):
                return uid
        return None

    def add_basis(self, claim: int, share_uid: str, *, actor: str) -> dict:
        """Name a share another workspace gave this one as the basis of a claim of this workspace. The share
        must be usable here now; the basis is bound to it and to the evidence state that was shared. It makes
        the claim dependent on the share, not evidenced by it: the claim's own evidence and decisions count
        as before, and while the basis may not be used the claim is not usable."""
        self._sweep([claim])
        if not isinstance(share_uid, str) or not UID_PATTERN.fullmatch(share_uid):
            raise KnowledgeError("a basis names a share by its uid")
        with self._transaction() as db:
            self._changeable(db, claim)
            # asked under the write lock, immediately before the basis is stored (it reads, nothing is written)
            now = self._standing([share_uid])[share_uid]
            if now["status"] != "active" or not now["known"]:
                raise KnowledgeError(f"share {share_uid} may not be used here now; only a valid share is a basis")
            # the claim is this workspace's own statement: nothing of the shared wording is taken over with it
            if self._repeats_shared_wording(self._claim_row(db, claim)["text"], [share_uid]):
                raise KnowledgeError(f"claim {claim} repeats the wording of the shared claim of share "
                                     f"{share_uid}; a claim on the basis of a share is written in your own "
                                     "words, nothing of it is copied")
            if db.execute("SELECT 1 FROM claim_bases WHERE claim = ? AND share = ? AND ended_at IS NULL",
                          (claim, share_uid)).fetchone():
                raise KnowledgeError(f"claim {claim} already has share {share_uid} as a basis")
            basis = db.execute("INSERT INTO claim_bases (claim, share, state_uid, source, at, actor, level) "
                               "VALUES (?, ?, ?, ?, ?, ?, ?)",
                               (claim, share_uid, now["state_uid"], now["source_id"], _now(),
                                _text(actor, "who names the basis"), now["protection"])).lastrowid
        return next(b for b in self.bases(claim) if b["id"] == basis)

    def end_basis(self, basis: int, *, reason: str, actor: str) -> dict:
        """End a basis, with who, when and why. It is recorded once and never taken back, and the row stays as
        the record of what the claim rested on. **Ending frees nothing:** the claim is not usable until a
        person decides that it stands without this basis (``release_from_bases``). The same share may be
        named again as a new basis. The strictest level that went with the share stays recorded."""
        reason = _text(reason, "the reason for ending a basis")
        if len(reason) > 500 or any(ord(c) < 32 for c in reason):
            raise KnowledgeError("the reason for ending a basis is one line of at most 500 characters")
        with self._transaction() as db:
            row = db.execute("SELECT * FROM claim_bases WHERE id = ?", (basis,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no basis {basis} in {self.ctx.label}")
            if row["ended_at"] is not None:
                raise KnowledgeError(f"basis {basis} is already ended")
            self._changeable(db, row["claim"])
            # The level that stays with the claim: the strictest of what was recorded when the basis was named
            # and what the share carries now, if the share can be read now, in the evidence state the basis
            # is bound to. If it cannot (revoked, changed, unreadable), the level it had since the basis was
            # named cannot be told reliably any more: the strictest level counts.
            strictest = scopes.PROTECTION_LEVELS[-1]
            now = self._standing([row["share"]])[row["share"]]
            if now["status"] == "active" and now["state_uid"] == row["state_uid"] \
                    and now["protection"] in scopes.PROTECTION_LEVELS:
                level = max([self._level(row["level"]), now["protection"]], key=scopes.PROTECTION_LEVELS.index)
            else:
                level = strictest
            db.execute("UPDATE claim_bases SET ended_at = ?, ended_by = ?, ended_reason = ?, level = ? WHERE id = ?",
                       (_now(), _text(actor, "who ends the basis"), reason, level, basis))
        return next(b for b in self.bases(row["claim"]) if b["id"] == basis)

    def release_from_bases(self, claim: int, *, reason: str, actor: str) -> list[dict]:
        """A person's decision that a claim stands without the bases that were ended (ADR-077). It is the only
        way a claim becomes usable again after a basis ended, and it is allowed only if all of this holds now,
        checked under the write lock:

        1. the claim has at least one ended basis no decision was made for in its current evidence state, and
           may be changed (not blocked);
        2. the claim is usable on its own: evidence of its own that is verified, a person's decision for its
           current evidence state (or a wording the system checked), not superseded, its text not hidden;
        3. its text does not repeat the wording of a share it rested on, where that share can still be read
           (it was compared when the basis was named; a share that ended cannot be read again);
        4. a reason is given (one line).

        **The decision holds for the evidence state the claim has now, and for no other.** It is recorded as
        a row of its own per such basis (who, when, why, the uid of that evidence state) and never changed or
        deleted. When the claim's evidence state changes, the decision no longer counts and a person decides
        anew; the earlier decision stays on record. It frees the claim from ended bases only: a basis that is
        not ended still has to hold, the protection level that went with the shares stays, and passage reviews
        and exports made with the basis do not come back. A decision made for a claim never counts for a claim
        that corrects it: the corrected version has the dependencies as its own and needs its own decision."""
        reason = _text(reason, "the reason for the decision")
        if len(reason) > 500 or any(ord(c) < 32 for c in reason):
            raise KnowledgeError("the reason for the decision is one line of at most 500 characters")
        self._sweep([claim])
        with self._transaction() as db:
            self._changeable(db, claim)
            self._inherit_bases(db, claim, actor)  # a claim corrected before the rule: its dependencies, now its own
            status = self._status_now(claim)
            open_ = [dict(r) for r in db.execute(
                "SELECT * FROM claim_bases b WHERE b.claim = ? AND b.ended_at IS NOT NULL AND NOT EXISTS "
                "(SELECT 1 FROM basis_releases r WHERE r.basis = b.id AND r.state_uid = ?) ORDER BY b.id",
                (claim, status["state_uid"]))]
            if not open_:
                raise KnowledgeError(f"claim {claim} has no ended basis a decision is open for")
            if not status["usable_on_its_own"]:
                raise KnowledgeError(f"claim {claim} does not stand on its own: it needs verified evidence of its "
                                     "own and a person's decision for its current evidence state")
            repeated = self._repeats_shared_wording(self._claim_row(db, claim)["text"], [b["share"] for b in open_])
            if repeated:
                raise KnowledgeError(f"claim {claim} repeats the wording of the shared claim of share {repeated}; "
                                     "it does not stand without it")
            for basis in open_:
                db.execute("INSERT INTO basis_releases (basis, claim, state_uid, at, actor, reason) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (basis["id"], claim, status["state_uid"], _now(),
                                                         _text(actor, "who decides"), reason))
        return [b for b in self.bases(claim) if b["id"] in {o["id"] for o in open_}]

    def bases(self, claim: int) -> list[dict]:
        """The bases of a claim, oldest first, ended ones included, each with whether it holds now (``holds``)
        and where it stands (``status``: ``active``, ``revoked``, ``changed``, ``unavailable``, ``ended`` (no
        decision for the current evidence state), ``released``, ``inherited``), and the latest decision after
        its end (``released_at``, ``released_by``, ``released_reason``, ``released_state``; ``released_lapsed``:
        it was made for another evidence state than the claim has now and counts no longer)."""
        with self._db() as db:
            self._claim_row(db, claim)
            rows = [dict(r) for r in db.execute("SELECT * FROM claim_bases WHERE claim = ? ORDER BY id", (claim,))]
            last = {r["basis"]: dict(r) for r in db.execute(
                "SELECT * FROM basis_releases WHERE claim = ? ORDER BY id", (claim,))}
        now = self._basis_now(claim)["bases"]
        by_id = {base["basis"]: base for base in now if base["status"] != "inherited"}
        for row in rows:
            live, decision = by_id.get(row["id"]), last.get(row["id"])
            row["holds"] = bool(live and live["holds"])
            row["status"] = live["status"] if live else "unavailable"
            row["released_at"] = decision["at"] if decision else None
            row["released_by"] = decision["actor"] if decision else None
            row["released_reason"] = decision["reason"] if decision else None
            row["released_state"] = decision["state_uid"] if decision else None
            row["released_lapsed"] = bool(decision) and row["status"] != "released"
        for base in now:  # dependencies of a corrected claim that are not yet rows of this one
            if base["status"] == "inherited":
                rows.append({"id": None, "uid": None, "claim": claim, "share": base["share"],
                             "state_uid": base["state_uid"], "holds": False, "status": "inherited",
                             "of": base["of"], "at": None, "actor": None, "ended_at": None, "ended_by": None,
                             "ended_reason": None, "released_at": None, "released_by": None,
                             "released_reason": None, "released_state": None, "released_lapsed": False,
                             "level": None})
        return rows

    def basis_uses(self) -> dict[str, list[int]]:
        """Per share uid the claims of this workspace that name it as a basis now (not ended). For showing
        what depends on a share; whether it holds is asked from ``status``."""
        found: dict[str, list[int]] = {}
        with self._db() as db:
            for row in db.execute("SELECT share, claim FROM claim_bases WHERE ended_at IS NULL ORDER BY claim"):
                found.setdefault(row["share"], []).append(row["claim"])
        return found

    def claim_sources(self, claim_id: int) -> set[str]:
        """SHA-256 of every original the evidence of a claim rests on (quotes and Verlauf findings)."""
        with self._db() as db:
            return {sha256 for row in db.execute("SELECT * FROM evidence WHERE claim = ?", (claim_id,)).fetchall()
                    for sha256 in self._sources(db, row)}

    def claim_fingerprint(self) -> str:
        """A digest of everything in this database the usability of claims is computed from: **every value of
        every row** of claims, evidence, evidence states, checks, decisions, blocks, withdrawals and text
        releases. The claim index records it when it is built; a different value now means it is behind, also
        after a change of an existing row that adds none. Changes outside the database (a source's rules, a
        block of the public area, the case store) do not show here; the search checks every hit against them
        anyway."""
        tables = ("claims", "evidence", "evidence_states", "verifications", "assessments", "blocks",
                  "invalidations", "text_releases", "claim_bases", "basis_releases")
        state = hashlib.sha256()
        with self._db() as db:
            db.execute("BEGIN")  # one snapshot of all tables
            try:
                # The ended replacements count only once one is recorded (read in the same snapshot), as in
                # ``_state_digest``: a claim index built before schema 18 stays current while nothing was ended.
                if _ends_kept() and db.execute("SELECT 1 FROM supersession_ends LIMIT 1").fetchone():
                    tables += ("supersession_ends",)
                for table in tables:
                    state.update(f"\x00{table}\x00".encode())
                    for row in db.execute(f"SELECT rowid, * FROM {table} ORDER BY rowid"):
                        state.update(repr(tuple(row)).encode())
            finally:
                db.execute("ROLLBACK")
        return state.hexdigest()[:32]

    def rebuild_claim_index(self) -> dict:
        """Build this scope's claim index anew from the claims usable now; returns what it says about itself
        (``ClaimIndex.meta``). Derived data of this scope: never called for a scope that is only read."""
        if self.read_only:
            raise KnowledgeError(f"{self.ctx.label} is only read here; nothing is stored in it")
        # Finding the usable claims may itself record something (evidence whose permission was withdrawn):
        # the fingerprint stored is the one of the state the claims were read from, taken again afterwards
        # until it stands still, so a fresh index is never behind because of its own build, and a change by
        # someone else during the build is not missed.
        # The build holds the shared deletion lock from reading the claims to storing the index (B-25, ADR-080
        # 6.3): a deletion runs before it (then its wording is gone from the claims read) or after it (then it
        # clears the index again, ``block``), never in between, so no erased wording is written back.
        with self._shared_lock():
            fingerprint = self.claim_fingerprint()
            for _ in range(3):
                usable = self.usable_claims()
                after = self.claim_fingerprint()
                if after == fingerprint:
                    break
                fingerprint = after
            else:
                fingerprint = ""  # still changing: stored as behind, the next search builds again
            rows = [(c["id"], c["text"]) for c in usable]
            index = self.ctx.claim_index()
            meta = index.rebuild(rows, fingerprint=fingerprint, protection=self.ctx.protection)
            # The database and the index are two files: a write between the last reading above and the stored
            # index cannot be excluded. It is looked for right after storing; if there was one, the index says
            # of itself that it is behind (no fingerprint), instead of naming a state it may not hold. Every
            # search compares the fingerprint with the database again in any case (``claim_index_state``).
            if fingerprint and self.claim_fingerprint() != fingerprint:
                meta = index.rebuild(rows, fingerprint="", protection=self.ctx.protection)
        return meta

    def claim_index_state(self) -> dict:
        """``built`` (is there an index of this scope), ``current`` (built from the database as it is now),
        and what the index says about itself (``meta``)."""
        meta = self.ctx.claim_index().meta()
        if meta is None:
            return {"built": False, "current": False, "meta": None}
        try:
            current = meta.get("fingerprint") == self.claim_fingerprint()
        except KnowledgeError:
            current = False
        return {"built": True, "current": current, "meta": meta}

    # -- text versions --------------------------------------------------------------------------

    def _text_path(self, sha: str) -> Path:
        return self.texts / f"{sha}.txt"

    def _write_text(self, text: str, sha: str) -> None:
        """Write the content-addressed file of the text of a **new** text version, unless it is there and intact.

        A file that a stored text version names and that is missing or damaged is **not** written here (it was,
        in silence, whenever the same text was gained again for another text version): that is an error which
        names the one order that writes it again, ``repair_text``. A text version that is deleted does not
        count: its file was removed on purpose, as ``_remove_unneeded_texts`` judges it, and its text stays
        unreadable through it whatever file exists. The rows are read through a connection of their own (the
        caller's transaction has written nothing yet, and a reader takes no lock a writer waits for)."""
        path = self._text_path(sha)
        if path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == sha:
            return
        named = self._named_by(sha)
        if named:
            raise KnowledgeError(f"the text file of text version {named[0]} is missing or damaged; it is "
                                 f"written again only by the order 'knowledge text repair {named[0]}'")
        self._put_text(text, sha)

    def _put_text(self, text: str, sha: str) -> None:
        """The write itself: a temporary file in the folder, synchronised, then renamed over the name (a link
        standing there is replaced, not followed). Called by ``_write_text`` and by ``repair_text``, which each
        decided before that the file may be written."""
        path = self._text_path(sha)
        for folder in scopes.new_folders(path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
        temp = path.parent / f".tmp-{uuid.uuid4().hex}"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(text.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
            sqlite_busy.changed()                # a file of the store is written: never reported as „nichts“ (4.11)
            _fsync_directory(path.parent)        # the new name survives a power failure too (B-25)
        finally:
            if temp.exists():
                temp.unlink()

    def _named_by(self, sha: str) -> list[int]:
        """Ids of the stored text versions that name the file of this text and are not deleted (blocked ones
        count: a block removes no file)."""
        if not self.path.is_file():
            return []
        with self._db() as db:
            rows = db.execute("SELECT id FROM text_versions WHERE sha256 = ? ORDER BY id", (sha,)).fetchall()
            return [r["id"] for r in rows if self._block(db, "text_version", r["id"]) != "deleted"]

    def text_version(self, version_id: int) -> dict:
        """The metadata of a text version (no text), with whether it is blocked."""
        with self._db() as connection, blocks.reading(connection) as db:     # the public area opened once
            return self._text_version_row(db, version_id)

    def _text_version_row(self, db, version_id: int) -> dict:
        row = db.execute("SELECT * FROM text_versions WHERE id = ?", (version_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no text version {version_id}")
        return {**dict(row), "blocked": self._block(db, "text_version", version_id)}

    def _text_file(self, version: dict) -> str:
        """The text of a text version from its file: a regular file, no link, with the SHA-256 the text version
        names. Anything else is an error that says so; the file is never written again here."""
        path = self._text_path(version["sha256"])
        note_read(path, text=True)
        if path.is_symlink() or not path.is_file():
            raise KnowledgeError(f"the text of text version {version['id']} is missing")
        data = path.read_bytes()
        if digest(data) != version["sha256"]:
            raise KnowledgeError(f"the text of text version {version['id']} does not match its SHA-256")
        return data.decode("utf-8")

    def read_text(self, version_id: int) -> str:
        """The stored text of a text version, only while it is not blocked and its original is still
        stored and permitted now; checked against its SHA-256."""
        version = self.text_version(version_id)
        if version["blocked"]:
            raise KnowledgeError(f"text version {version_id} is {version['blocked']}")
        outcome, detail = self._permission(version["original_sha256"])
        if outcome != "ok":
            raise KnowledgeError(f"text version {version_id}: {detail}")
        return self._text_file(version)

    def page_statistics(self, version_id: int) -> dict | None:
        """{pages, with_text, without_text} of a stored text version read by pdftotext, counted from its stored
        text (``texts.page_statistics``: a hint, not a proof of completeness), for the Redaktion and the command
        line alike. Counted from the text and not read from the column ``pages``, which an older row holds one
        too high (``texts.pages_of``).

        None, which is shown as „unbekannt“, where the text may not be read now or says nothing reliable: the
        text version is blocked or deleted, its original is no longer stored or permitted, its file is missing
        or has another SHA-256, it is no pdftotext text, or it has no form feed. Numbers only; never an error."""
        try:
            version = self.text_version(version_id)
            if version["representation"] != source_text.PDF_TEXT:
                return None
            return texts.page_statistics(self.read_text(version_id), version["representation"])
        except (KnowledgeError, source_text.OriginalError, StoreError, OSError, UnicodeDecodeError):
            return None

    def _chosen(self, retrieval, content: bytes, pointer: str) -> dict | None:
        """The stored text version that counts for an original and a field of it, or None if none is stored.

        The key is the original (SHA-256), the field (``pointer``, empty: the default) and the representation
        its text would have if it were gained today, decided without gaining it by the function that decides
        it for ``text_of`` (``source_text.form_of``; a PDF is known by its bytes too). Of several text versions
        with this key (other versions of the tool) the one made last counts. An older text version of an HTML
        original (its page source) has another representation and is never chosen; it stays valid for its own
        quotes. If the one that counts is blocked or deleted, that is an error: no earlier one stands in."""
        if not self.path.is_file():
            return None  # no knowledge database yet: nothing is stored, and asking creates none
        representation = source_text.form_of(retrieval, content, pointer or None)[1]
        with self._db() as db:
            row = db.execute("SELECT * FROM text_versions WHERE original_sha256 = ? AND pointer = ? AND "
                             "representation = ? ORDER BY id DESC LIMIT 1",
                             (retrieval.sha256, pointer, representation)).fetchone()
            if row is not None and self._block(db, "text_version", row["id"]):
                raise KnowledgeError(f"text version {row['id']} of this original is blocked")
        return dict(row) if row is not None else None

    def _missing(self, retrieval, pointer: str, purpose: str) -> TextMissing:
        if self.read_only:
            why = "this scope is only read here"
        elif purpose == TEXT_CHECK:
            why = "a check inside a write transaction gains no text"
        else:
            why = "here text is gained only by the job „Text gewinnen“"
        return TextMissing(f"no text version of original {retrieval.sha256[:12]}"
                           + (f", field {pointer}," if pointer else "") + f" is stored in {self.ctx.label} ({why}); "
                           "make it first: in the Redaktion „Textfassung und Suchindex nachholen“ on the page of the "
                           "document (the job „Text gewinnen“), or on the command line "
                           f"'knowledge text prepare {retrieval.sha256}" + (f" --pointer {pointer}" if pointer else "")
                           + "'")

    def stored_text(self, sha256: str, pointer: str = "", purpose: str = TEXT_CHECK, *,
                    actor: str | None = None) -> tuple[dict, str]:
        """(text version, text) of an original for a new quote, a verbatim claim, a quote mark of an article and
        today's check of an older quote (K3a, #198 4.8): the **stored** text version if there is one, so the
        text is not gained again at every use.

        Checked at every use, stored or not:

        - the original is read as before (``_original``): still held, not blocked for this scope, and every
          copy of its bytes in the partition permits reading, processing and keeping derived text;
        - the text version that counts (``_chosen``) is not blocked or deleted, here or by the public area;
        - its file is a regular file, no link, and has the SHA-256 the text version names (``_text_file``).

        Never made anew in silence: a text version that counts and is blocked, deleted, without its file or
        with another SHA-256 is an error that names the reason. No new one is made beside it.

        Only if **no** text version with the key is stored, ``purpose`` decides (``TEXT_PURPOSES``):

        - ``TEXT_PREPARE``: the text is gained and stored as the text version;
        - ``TEXT_QUOTE``: the same where this store may gain (``gain_text``);
        - ``TEXT_MARK``, ``TEXT_RECHECK``: gained where this store may gain, and **not** stored (a mark and a
          check are no place to make a text version); the text version returned then has no ``id``;
        - ``TEXT_CHECK``: never gained.

        Where nothing may be gained (this purpose, a store without ``gain_text``, a store that is only read),
        the answer is ``TextMissing``: nothing was gained, no text version made, no write transaction begun.
        ``actor``: who is recorded as having made a text version (default: the operator of this store)."""
        if purpose not in TEXT_PURPOSES:
            raise KnowledgeError(f"the purpose of a text must be one of {', '.join(TEXT_PURPOSES)}")
        retrieval, content = self._original(sha256)
        pointer = pointer or ""
        version = self._chosen(retrieval, content, pointer)
        if version is not None:
            return version, self._text_file(version)
        gains, stores = TEXT_PURPOSES[purpose]
        if self.read_only or gains == "never" or (gains == "allowed" and not self.gain_text):
            raise self._missing(retrieval, pointer, purpose)
        if stores:
            return self._make_text_version(retrieval, content, pointer, actor or self.authority.actor)
        # Gained for this one use, as before K3a; what keeps it from being gained is the caller's to judge.
        extracted = texts.extract(retrieval, content, pointer or None)
        text = extracted["text"]
        return {"id": None, "sha256": digest(text.encode("utf-8")), "original_sha256": retrieval.sha256,
                "retrieval_id": retrieval.retrieval_id, "pointer": pointer,
                "representation": extracted["representation"], "tool": extracted["tool"],
                "tool_version": extracted["tool_version"], "chars": len(text),
                "pages": texts.pages_of(text),
                **texts.diagnostic_values(extracted.get("diagnostics"))}, text

    def _verlauf_text(self, retrieval, content: bytes, pointer: str | None):
        """The text source of this store's own Verlauf computation (``comparison.load``): (text, representation)
        of the stored text version of a document the comparison has read, by the rules of ``stored_text``
        (the one that counts, not blocked, its file intact, and the original permitted for the knowledge layer
        now). None if none is stored and this store may gain: the comparison gains it then, as before.
        ``TextMissing`` where it may not (the Redaktion, a store that is only read)."""
        version = self._chosen(retrieval, content, pointer or "")
        if version is None:
            if self.read_only or not self.gain_text:
                raise self._missing(retrieval, pointer or "", TEXT_MARK)
            return None
        outcome, detail = self._permission(retrieval.sha256)
        if outcome != "ok":
            raise KnowledgeError(f"text version {version['id']}: {detail}")
        return self._text_file(version), version["representation"]

    def _make_text_version(self, retrieval, content: bytes, pointer: str, actor: str) -> tuple[dict, str]:
        """(text version row, text) of an original of which no text version of today's representation is stored:
        gained now and stored, with what the parser reported (``texts.extract``: counted by class, never as
        text; NULL where nothing is known). Outside every check and write transaction, in the scope that may
        write. A text version is identified by text, original, field **and representation** (schema 16): one of
        another representation with the same text is another row and shares the content-addressed file."""
        try:
            extracted = texts.extract(retrieval, content, pointer or None)
        except GAIN_ERRORS as error:
            # The reason is kept for the document (``text_failures``), by every caller alike: this is the one
            # place where a text version is made. Whatever happens while it is kept, the error of the extraction
            # is what the caller gets, with what was kept as ``failure``.
            # (``UnicodeDecodeError`` words itself with a byte of the original and its place: not repeated.)
            reason = "its bytes are not text in its character encoding" if isinstance(error, UnicodeDecodeError) \
                else str(error)
            failed = KnowledgeError(f"no text for {retrieval.sha256[:12]}: {reason}")
            failed.failure = self._note_failure(retrieval, content, pointer, actor, error)
            raise failed from None
        return self._keep_text_version(retrieval, pointer, extracted, actor)

    def _keep_text_version(self, retrieval, pointer: str, extracted: dict, actor: str, *,
                           seen: list[int] | None = None) -> tuple[dict, str]:
        """Store what ``texts.extract`` gained as a text version: (row, text). The one place where a row of
        ``text_versions`` is made, for ``_make_text_version`` and ``renew_text`` alike. ``seen``: the ids of the
        text versions of this original and field the caller based its decision on; if they are others under
        the lock, nothing is stored."""
        text = extracted["text"]
        sha = digest(text.encode("utf-8"))
        with self._shared_lock(), self._transaction() as db:
            # Between this check and the commit no deletion can run (#163). A process that stops after the
            # file and before the commit leaves a file no row names; ``prune`` removes such files.
            if not self.ctx.holds(retrieval.retrieval_id, authority=self.authority):
                raise KnowledgeError("the original was deleted while its text was read; nothing of it was kept")
            # A text version is one of a representation (schema 16), and several may name one text file. So a
            # block or a deletion of **any** text version of this original stops here, before the file is
            # written and before a row is made: a text version of another representation would make the same
            # content readable again. Read in this transaction, so a block set since ``_original`` looked counts.
            if self._blocked_among(db, [retrieval.sha256]):
                raise KnowledgeError(f"{source_text.TEXT_BLOCKED}; no text version of it is made")
            if seen is not None and seen != self._versions_of_field(db, retrieval.sha256, pointer):
                raise KnowledgeError(f"the text versions of original {retrieval.sha256[:12]} changed since the "
                                     "preview; nothing was written, look at the preview again")
            self._write_text(text, sha)
            key = (sha, retrieval.sha256, pointer, extracted["representation"])
            same = ("SELECT * FROM text_versions WHERE sha256 = ? AND original_sha256 = ? AND pointer = ? "
                    "AND representation = ?")
            row = db.execute(same, key).fetchone()
            if row is None:
                pages = texts.pages_of(text)        # stored once; an older row keeps what was counted then
                found = texts.diagnostic_values(extracted.get("diagnostics"))
                columns = ("sha256", "original_sha256", "retrieval_id", "pointer", "representation", "tool",
                           "tool_version", "chars", "pages", "created_at", "created_by", *DIAGNOSTIC_COLUMNS)
                db.execute(f"INSERT INTO text_versions ({', '.join(columns)}) "
                           f"VALUES ({', '.join('?' * len(columns))})",
                           (*key[:2], retrieval.retrieval_id, key[2], key[3], extracted["tool"],
                            extracted["tool_version"], len(text), pages, _now(), actor,
                            *(found[c] for c in DIAGNOSTIC_COLUMNS)))
                row = db.execute(same, key).fetchone()
            if self._block(db, "text_version", row["id"]):
                raise KnowledgeError(f"text version {row['id']} of this original is blocked")
        return dict(row), text

    def _note_failure(self, retrieval, content: bytes, pointer: str, actor: str, error: BaseException) -> dict:
        """Keep why no text version of an original was made: {code, number, recorded}. One row for the original,
        the field and the representation that was tried (decided without gaining anything, as ``_chosen`` decides
        it); a row of an earlier attempt is replaced. Code and number come from the error's type and fields
        (``texts.failure_of``), never from its message.

        Not recorded (``recorded`` false), and nothing else changed: the original was deleted meanwhile; its text
        is blocked here (a block or a deletion of a text version of it, or a block of the public area); a text
        version of the same key is stored (another attempt succeeded meanwhile: a failure never stands beside a
        text version, and an attempt that failed does not devalue it); or the row could not be written (a busy or
        damaged database, an error nobody foresaw). This never raises: the caller reports the extraction's own
        error."""
        code, number = texts.failure_of(error)
        failure = {"code": code, "number": number, "recorded": False}

        class NotRecorded(Exception):
            """Ends the transaction without a row (rolled back, so nothing counts as stored)."""
        try:
            representation = source_text.form_of(retrieval, content, pointer or None)[1]
            tool, tool_version = texts.tool_of(representation)
            with self._shared_lock(), self._transaction() as db:
                if not self.ctx.holds(retrieval.retrieval_id, authority=self.authority):
                    raise NotRecorded
                if self._blocked_among(db, [retrieval.sha256]):
                    raise NotRecorded
                key = (retrieval.sha256, pointer, representation)
                if db.execute("SELECT 1 FROM text_versions WHERE original_sha256 = ? AND pointer = ? AND "
                              "representation = ? LIMIT 1", key).fetchone() is not None:
                    raise NotRecorded
                db.execute("INSERT INTO text_failures (original_sha256, pointer, representation, code, number, tool, "
                           "tool_version, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                           "ON CONFLICT (original_sha256, pointer, representation) DO UPDATE SET code = excluded.code, "
                           "number = excluded.number, tool = excluded.tool, tool_version = excluded.tool_version, "
                           "at = excluded.at, actor = excluded.actor",
                           (*key, code, number, tool, tool_version[:200], _now(), actor))
            failure["recorded"] = True
        except Exception:  # noqa: BLE001 - see above: the extraction's error is the one that is reported
            pass
        return failure

    def text_failures_of(self, sha256: str) -> list[dict]:
        """The text extractions of an original that failed and were not followed by a text version: per field and
        representation the last attempt (code, number, tool, tool version, time, actor; the German sentence is
        ``texts.failure_note``). Shown under the limits of its text versions: nothing while the text of the
        original is blocked here (also by the public area), and nothing unless the original may be read now."""
        with self._db() as db:
            if self._blocked_among(db, [sha256]):
                return []
            rows = [dict(r) for r in db.execute("SELECT * FROM text_failures WHERE original_sha256 = ? "
                                                "ORDER BY pointer, representation", (sha256,))]
        if rows and self._permission(sha256)[0] != "ok":
            return []
        return rows

    def _text_failure_problems(self, db) -> list[str]:
        """One line for every row of ``text_failures`` that should not be there (``knowledge verify``): beside a
        text version of its key, with a code this version does not know, or of an original that is no longer
        stored or permitted here (an orphan; ``knowledge prune --apply`` removes it). A line names the row and its
        original, nothing else. Reported only."""
        problems, cache = [], {}
        rows = db.execute(
            "SELECT f.id, f.original_sha256, f.code, EXISTS (SELECT 1 FROM text_versions v WHERE "
            "v.original_sha256 = f.original_sha256 AND v.pointer = f.pointer AND v.representation = "
            "f.representation) AS beside FROM text_failures f ORDER BY f.id").fetchall()
        unnamed = self._unnamed([row["original_sha256"] for row in rows])
        for row in rows:
            name = f"failed text extraction {row['id']}" + (
                "" if row["original_sha256"] in unnamed else f" of original {row['original_sha256'][:12]}")
            if row["beside"]:
                problems.append(f"{name}: a text version of the same original, field and representation is stored")
            if row["code"] not in texts.FAILURES:
                problems.append(f"{name}: its reason code is not known here")
            if self._permission(row["original_sha256"], cache)[0] == "withdrawn":
                problems.append(f"{name}: the original is no longer stored or permitted here "
                                "('knowledge prune --apply' removes the row)")
        return problems

    def _forget_text_failures(self, original: str | None, gone: bool) -> int:
        """Remove the rows of ``text_failures`` whose original is gone from this scope or may no longer be read
        or kept (the rule of ``prune``); with ``original`` only those of that original, and with ``gone`` they go
        whatever a copy permits (the deletion of an original decided that). Repeatable: a run that was
        interrupted is finished by the next one. Returns the number of originals whose rows went."""
        if not self.path.is_file():
            return 0
        with self._db() as db:
            held = [r[0] for r in db.execute("SELECT DISTINCT original_sha256 FROM text_failures ORDER BY 1")]
        cache: dict = {}
        going = [sha for sha in held if original in (None, sha)
                 and ((gone and sha == original) or self._permission(sha, cache)[0] == "withdrawn")]
        if going:
            with self._transaction() as db:
                for sha in going:
                    db.execute("DELETE FROM text_failures WHERE original_sha256 = ?", (sha,))
        return len(going)

    def prepare_text(self, sha256: str, *, actor: str, pointer: str = "") -> dict:
        """The stored text version of an original (C1.1: after an import, so a quote can be verified at once):
        the one that counts if one is stored (``stored_text``; a blocked or damaged one is an error and is not
        replaced), else gained now and stored. The one call that makes a text version wherever the store may
        write: the job „Text gewinnen“ of the Redaktion and ``knowledge text prepare``. Returns the text
        version without its text."""
        version, _ = self.stored_text(sha256, pointer, TEXT_PREPARE, actor=actor)
        return version

    def text_versions_of(self, sha256: str) -> list[dict]:
        """The text versions of an original that are not blocked (without their text). ``superseded``: made
        the way no longer used for this original (an HTML page source); it and its quotes stay valid."""
        try:
            _, retrieval = source_text.find_by_sha(self.ctx, self.authority, sha256)
            content_type = retrieval.content_type
        except source_text.OriginalError:
            content_type = None
        with self._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM text_versions WHERE original_sha256 = ? ORDER BY id",
                                                (sha256,))]
            return [{**r, "superseded": source_text.superseded(r["representation"], content_type)}
                    for r in rows if not self._block(db, "text_version", r["id"])]

    @staticmethod
    def _today(retrieval, content: bytes, pointer: str) -> dict:
        """What today's tool gains from an original (``texts.extract``), with the SHA-256 and the length of the
        text. Gained and nothing else: whoever calls this decides what is stored. The one step ``reextract``,
        ``check_texts``, ``repair_text`` and ``renew_text`` share."""
        extracted = texts.extract(retrieval, content, pointer or None)
        return {**extracted, "sha256": digest(extracted["text"].encode("utf-8")), "chars": len(extracted["text"])}

    def reextract(self, version_id: int) -> dict:
        """Extract the original again with today's tool: {same, tool_version, sha256}."""
        version = self.text_version(version_id)
        retrieval, content = self._original(version["original_sha256"])
        today = self._today(retrieval, content, version["pointer"])
        return {"same": today["sha256"] == version["sha256"], "sha256": today["sha256"],
                "tool_version": today["tool_version"]}

    @staticmethod
    def _versions_of_field(db, sha256: str, pointer: str) -> list[int]:
        """Ids of every text version of an original and a field of it, oldest first (blocked ones too)."""
        return [r[0] for r in db.execute("SELECT id FROM text_versions WHERE original_sha256 = ? AND pointer = ? "
                                         "ORDER BY id", (sha256, pointer))]

    def check_texts(self, sha256: str | None = None) -> list[dict]:
        """Compare the stored text versions with what today's tool gains (``knowledge text check``), for one
        original (``sha256``, or an unambiguous prefix among the originals that have a text version here) or
        for all. It only reads: the text is gained (``reextract``'s step, through the limited child process for
        a PDF) and compared by its SHA-256; no text version, no row of ``text_failures`` and no file is made,
        no write transaction begun, and nothing of a text is returned.

        One entry for every original and field that has a text version, about the one that **counts** now
        (the rule of ``_chosen``: the one made last of today's form). ``state``:

        - ``identical``: today's text has the SHA-256 the text version names;
        - ``differs``: it has another; ``chars`` and ``tool_version`` then, ``chars_now`` and
          ``tool_version_now`` today (``renew_text`` makes today's text version);
        - ``not_gained``: today no text is gained; ``reason`` is the code of ``texts.FAILURES``;
        - ``not_checked``: nothing was gained, because the text of the original is blocked here (``reason``
          ``blocked``: a block or a deletion of a text version of it, also by the public area) or the original
          may not be read here now (``not_permitted``: gone, restricted, its store not readable). The entry
          names the text version made last of the field; a ``blocked`` one names nothing else (``original`` and
          ``pointer`` are None; Paket 8). A text version known to be blocked is ``blocked`` also where its original
          cannot be read now; while the block data cannot be read no entry names an original or a field;
        - ``no_current``: only text versions of an earlier form are stored (the page source of an HTML page).

        ``file``: ``ok``, or what is wrong with the file of the text version (``_file_state``; ``repair_text``
        writes it again); None where the file is not read (a text version that is not checked)."""
        if not self.path.is_file():
            if sha256 is None:
                return []
            raise KnowledgeError(f"no text version of an original {sha256[:12]} is stored in {self.ctx.label}")
        if sha256 is not None and not re.fullmatch(r"[0-9a-f]{1,64}", sha256):
            raise KnowledgeError("an original is named by its SHA-256 (or a prefix of it)")
        with self._db() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM text_versions WHERE original_sha256 LIKE ? "
                                                "ORDER BY original_sha256, pointer, id", ((sha256 or "") + "%",))]
            blocked = {r["id"]: self._block(db, "text_version", r["id"]) for r in rows}
        originals = sorted({r["original_sha256"] for r in rows})
        if sha256 is not None and len(originals) != 1:
            raise KnowledgeError(f"no text version of an original {sha256[:12]} is stored in {self.ctx.label}"
                                 if not originals else f"{sha256[:12]} names several originals with text versions")
        found = []
        # an original blocked here, or every one while the block data cannot be read, is named by nothing: its
        # entries name the text version alone (owner decision 6 of 18.12.2026, #207 Paket 8; fail closed)
        unnamed = self._unnamed(originals)
        for original in originals:
            try:
                retrieval, content = self._original(original)
                refused = None
            except KnowledgeError:
                refused = "blocked"
            except (source_text.OriginalError, StoreError, OSError, sqlite3.Error):
                refused = "not_permitted"
            of_original = [r for r in rows if r["original_sha256"] == original]
            for pointer in sorted({r["pointer"] for r in of_original}):
                of_field = [r for r in of_original if r["pointer"] == pointer]
                entry = {"original": original, "pointer": pointer, "text_version": None, "state": "no_current",
                         "reason": None, "file": None}
                if refused is None:
                    representation = source_text.form_of(retrieval, content, pointer or None)[1]
                    of_field = [r for r in of_field if r["representation"] == representation]
                    if not of_field:
                        found.append(entry)
                        continue
                version = of_field[-1]
                entry.update(text_version=version["id"], chars=version["chars"],
                             tool_version=version["tool_version"])
                if refused or blocked[version["id"]]:
                    # a text version known to be blocked is "blocked", also where the original cannot be read now
                    reason = "blocked" if blocked[version["id"]] else refused
                    found.append({**entry, "state": "not_checked", "reason": reason})
                    continue
                entry["file"] = self._file_state(version["sha256"]) or "ok"
                try:
                    today = self._today(retrieval, content, pointer)
                except GAIN_ERRORS as error:
                    found.append({**entry, "state": "not_gained", "reason": texts.failure_of(error)[0]})
                    continue
                found.append({**entry, "state": "identical" if today["sha256"] == version["sha256"] else "differs",
                              "chars_now": today["chars"], "tool_version_now": today["tool_version"]})
        # a blocked one is named by its text version alone: no identifier of the original, no field
        return [{**entry, "original": None, "pointer": None}
                if entry["original"] in unnamed or entry["reason"] == "blocked" else entry for entry in found]

    def repair_text(self, version_id: int, *, actor: str) -> dict:
        """Write the file of a stored text version again (``knowledge text repair``): the one way a missing or
        damaged text file comes back, and only by this explicit order.

        The text is gained from the stored original with today's tool and written **only if its SHA-256 is the
        one the text version names**, through the write path of every text file (``_put_text``). The row of
        the text version is not touched (id, uid, tool, tool version, time, diagnostics), and no other row is
        written. If today's tool gives another text or none, nothing is written: ``TextNotRestorable``; no row
        of ``text_failures`` either (a text version of the key is stored, and this is no attempt to make one).

        That no deleted or blocked wording comes back follows from the rules below, not from what the tool
        happens to give. They are decided before anything is gained and **again under the deletion lock
        (shared) and the write lock, immediately before the file is written**, so no block and no deletion can
        fall between the decision and the write (a deletion holds the deletion lock exclusively):

        - the text version is not blocked and not deleted, here or by the public area, and neither is another
          text version of the same original with the same text (``_block``);
        - no text version of its original at all is blocked or deleted for this scope (``_blocked_among``);
        - no deletion of an original of this store is open in its journal (``scopes.deletions_open``): what was
          derived from a deleted original may still wait for its removal;
        - the original is still stored and every copy of it permits reading, processing and keeping derived
          text now (``_original``, and under the lock ``holds`` and ``_permission``).

        A deletion always commits its block row before it removes the file, so a file that a deletion removed
        belongs to a text version the first rule refuses.

        Returns {text_version, original, state: ``intact`` (nothing gained, nothing written) | ``repaired``,
        found: what was wrong with the file, by, at}. The store has no table for administrative acts, so the
        outcome is returned to the caller and not kept here."""
        if self.read_only:
            raise KnowledgeError(f"{self.ctx.label} is only read here; nothing is repaired in it")
        if not self.path.is_file():
            raise KnowledgeError(f"no text version {version_id}")

        def decided(db) -> dict:
            row = db.execute("SELECT * FROM text_versions WHERE id = ?", (version_id,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no text version {version_id}")
            if self.texts.is_symlink():
                raise KnowledgeError("the folder of text versions is a symbolic link; nothing is written into it")
            if scopes.deletions_open(self.ctx.root):
                raise KnowledgeError("a deletion of an original is not finished; no text file is written again "
                                     "until it is ('originals purge-derived --confirm' finishes it)")
            mode = self._block(db, "text_version", version_id)
            if mode:
                raise KnowledgeError(f"text version {version_id} is {mode}; its text is not written again")
            if self._blocked_among(db, [row["original_sha256"]]):
                raise KnowledgeError(f"text version {version_id}: the text of its original is blocked here; no text file "
                                     "of it is written again")
            return dict(row)

        with self._shared_lock(), self._db() as db:
            version = decided(db)
        result = {"text_version": version_id, "original": version["original_sha256"], "state": "intact",
                  "found": None, "by": actor, "at": _now()}
        found = self._file_state(version["sha256"])
        if found is None:
            return result
        retrieval, content = self._original(version["original_sha256"])
        try:
            today = self._today(retrieval, content, version["pointer"])
        except GAIN_ERRORS as error:
            code = texts.failure_of(error)[0]
            raise TextNotRestorable(f"text version {version_id} cannot be restored exactly: today's extraction "
                                    f"gained no text ({code}); nothing was written", code) from None
        if today["sha256"] != version["sha256"]:
            raise TextNotRestorable(
                f"text version {version_id} cannot be restored exactly: today's extraction gives another text "
                f"(tool version then: {version['tool_version']}; now: {today['tool_version']}); nothing was written",
                "differs")
        with self._shared_lock(), self._transaction() as db:
            decided(db)
            if not self.ctx.holds(retrieval.retrieval_id, authority=self.authority):
                raise KnowledgeError("the original was deleted while its text was read; nothing of it was written")
            outcome, detail = self._permission(version["original_sha256"])
            if outcome != "ok":
                raise KnowledgeError(f"text version {version_id}: {detail}")
            if self._file_state(version["sha256"]) is None:      # written again meanwhile by another repair
                return result
            self._put_text(today["text"], today["sha256"])
        return {**result, "state": "repaired", "found": found, "at": _now()}

    def _quotes_on(self, db, version_id: int, text: str, representation: str) -> dict:
        """How many active quotes rest on a text version, and how many of them stand verbatim in ``text`` too
        (found by the rule of a new quote, ``_check_quote``). Numbers only."""
        rows = db.execute("SELECT id, claim, quote FROM evidence WHERE kind = 'quote' AND text_version = ? "
                          "ORDER BY id", (version_id,)).fetchall()
        active: set[int] = set()
        for claim in sorted({r["claim"] for r in rows}):
            active.update(self._active(db, claim))

        def stands(quote) -> bool:
            try:
                return self._check_quote(text, quote, representation)["status"] == "verified"
            except KnowledgeError:
                return False
        rows = [r for r in rows if r["id"] in active]
        return {"active": len(rows), "verbatim_in_new": sum(1 for r in rows if stands(r["quote"]))}

    def renew_text(self, sha256: str, *, actor: str, pointer: str = "", confirmed: bool = False) -> dict:
        """Make today's text version of an original beside the stored one (``knowledge text renew``), by explicit
        order: a text version is tied to the tool that made it, and a later tool may give another text.

        First what is stored and what would be made, and nothing written (``state`` ``preview``): ``then`` (the
        text version that counts now: id, representation, tool, tool version, characters), ``now`` (the same of
        today's text, with its SHA-256) and ``quotes`` (how many active quotes rest on the text version that
        counts now, and how many of them stand verbatim in today's text too; numbers, never wording). Only with
        ``confirmed`` the text version is made (``renewed``, ``text_version``: its id), by the step that makes
        every text version (``_keep_text_version``): under the deletion lock and the write lock the original
        must still be held, its text not blocked here, and the text versions of the original and the field must
        be exactly those the preview saw; otherwise nothing is written.

        Which text version counts afterwards is the rule of ``_chosen``, unchanged: the one made **last** of
        the original, the field and today's form, so the new one. The older rows are not touched (the database
        refuses to replace one), their tool and tool version stay, their files stay, and every piece of
        evidence keeps resting on its own text version: nothing is pointed anywhere else. A text that another
        text version names already shares its content-addressed file; no file is made for it.

        Nothing is written, whatever ``confirmed`` says, when

        - today's text is the stored one (``nothing_to_do``; ``file`` says whether its file is intact);
        - today's text is that of an **earlier** text version of the same original, field and form
          (``earlier``, with its id): that row exists and is never made twice, and the one made last keeps
          counting;
        - no text version of today's form is stored (an error: the first one is made by ``prepare_text``, which
          also keeps why none could be made), the one that counts is blocked or deleted, the original may not
          be read, or today no text is gained (an error that names the code; no row of ``text_failures``)."""
        if self.read_only:
            raise KnowledgeError(f"{self.ctx.label} is only read here; nothing is stored in it")
        retrieval, content = self._original(sha256)
        pointer = pointer or ""
        seen = []
        if self.path.is_file():
            with self._db() as db:
                seen = self._versions_of_field(db, retrieval.sha256, pointer)
        version = self._chosen(retrieval, content, pointer)
        if version is None:
            raise KnowledgeError(f"no text version of today's form of original {retrieval.sha256[:12]} is stored, so "
                                 "there is nothing to renew; make the first one with 'knowledge text prepare "
                                 f"{retrieval.sha256}" + (f" --pointer {pointer}" if pointer else "") + "'")
        try:
            today = self._today(retrieval, content, pointer)
        except GAIN_ERRORS as error:
            raise KnowledgeError(f"today's extraction of original {retrieval.sha256[:12]} gained no text "
                                 f"({texts.failure_of(error)[0]}); nothing was written") from None
        result = {"original": retrieval.sha256, "pointer": pointer, "current": version["id"],
                  "then": {"text_version": version["id"], **{k: version[k] for k in (
                      "representation", "tool", "tool_version", "chars")}},
                  "now": {k: today[k] for k in ("representation", "tool", "tool_version", "chars", "sha256")},
                  "file": self._file_state(version["sha256"]) or "ok"}
        if today["sha256"] == version["sha256"] and today["representation"] == version["representation"]:
            return {**result, "state": "nothing_to_do"}
        with self._db() as db:
            earlier = db.execute("SELECT id FROM text_versions WHERE sha256 = ? AND original_sha256 = ? AND "
                                 "pointer = ? AND representation = ?",
                                 (today["sha256"], retrieval.sha256, pointer, today["representation"])).fetchone()
            quotes = self._quotes_on(db, version["id"], today["text"], today["representation"])
        if earlier is not None:
            return {**result, "state": "earlier", "earlier": earlier["id"]}
        result["quotes"] = quotes
        if not confirmed:
            return {**result, "state": "preview"}
        row, _ = self._keep_text_version(retrieval, pointer, today, actor, seen=seen)
        return {**result, "state": "renewed", "text_version": row["id"]}

    # -- evidence -------------------------------------------------------------------------------

    @staticmethod
    def _check_quote(text: str, quote: str, representation: str = "", page: int | None = None) -> dict:
        """``page``: only a place that begins on this page counts (None: the first place of the text)."""
        quote = " ".join((quote or "").split())
        if len(quote) < 3:
            raise KnowledgeError("a quote needs at least three characters")
        found = [m for m in source_text.quote_pattern(quote, representation).finditer(text)
                 if page is None or texts.page_of(text, m.start()) == page]
        if not found:
            return {"quote": quote, "status": "not_found", "method": "not found in the text version"}
        start, end = found[0].span()
        tolerated = "one space or line break between words, soft hyphens; within one block" \
            if representation == source_text.HTML_TEXT else "white space and line-end hyphens tolerated"
        return {"quote": quote, "status": "verified", "start": start, "end": end,
                "method": f"found in the text version ({tolerated})"
                          + (f"; first of {len(found)} occurrences" if len(found) > 1 else "")}

    def _prepare_quote(self, item: dict, *, actor: str, page: int | None = None) -> tuple[dict, dict]:
        """(text version, check) of a newly entered quote: evidence of a claim, the quote of a verbatim claim,
        evidence a model run proposes. Only here a quote has an upper length (``MAX_QUOTE_CHARS``), refused
        before anything is read or stored. The quote is looked up in the stored text version of the original
        (``stored_text``); where none is stored and this store does not gain text, ``TextMissing`` is raised
        before anything of the quote is stored."""
        length = _quote_chars(item.get("quote"))
        if length > MAX_QUOTE_CHARS:
            raise KnowledgeError(f"a new quote may have at most {MAX_QUOTE_CHARS} characters; this one has {length}")
        version, text = self.stored_text(_text(item.get("sha256", ""), "sha256"), item.get("pointer", ""),
                                         TEXT_QUOTE, actor=actor)
        check = self._check_quote(text, item.get("quote", ""), version["representation"], page)
        if check["status"] == "verified":
            check["byte_start"] = len(text[:check["start"]].encode("utf-8"))
            check["byte_end"] = len(text[:check["end"]].encode("utf-8"))
            check["page"] = texts.page_of(text, check["start"])
        return version, check

    def _insert_quote(self, db, claim: int, version: dict, check: dict, direction: str, actor: str,
                      replaces: int | None) -> int:
        if direction not in DIRECTIONS:
            raise KnowledgeError(f"direction must be one of {', '.join(DIRECTIONS)}")
        if self._block(db, "text_version", version["id"]):  # blocked or deleted since it was read (#163)
            raise KnowledgeError(f"text version {version['id']} of this original is blocked")
        # A new quote is not taken at the place of a hidden one (#207, Paket 2d): it would show what the block hides.
        hidden = self._at_hidden_place(db, version, check.get("start"), check.get("end"), check["quote"])
        if hidden:
            raise KnowledgeError(f"the quoted place is, lies within or holds {hidden}; it is not recorded")
        evidence = db.execute(
            "INSERT INTO evidence (claim, kind, direction, text_version, char_start, char_end, byte_start, byte_end, "
            "page, quote, quote_status, quote_method, replaces, added_at, added_by) "
            "VALUES (?, 'quote', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (claim, direction, version["id"], check.get("start"), check.get("end"), check.get("byte_start"),
             check.get("byte_end"), check.get("page"), check["quote"], check["status"], check["method"], replaces,
             _now(), actor)).lastrowid
        self._new_state(db, claim, f"evidence {evidence} added" + (f", replacing {replaces}" if replaces else ""))
        return evidence

    def _replaceable(self, db, claim: int, replaces: int | None) -> None:
        self._changeable(db, claim)
        if replaces is not None and replaces not in self._active(db, claim):
            raise KnowledgeError(f"evidence {replaces} is no active evidence of claim {claim}")

    def add_quote(self, claim: int, *, sha256: str, quote: str, actor: str, pointer: str = "",
                  direction: str = "supports", replaces: int | None = None) -> dict:
        """Evidence from a stored original: the quote is looked up in its stored text version. A quote
        that is not found is kept as such (the claim then counts as a hypothesis)."""
        row = self.claim(claim)
        seen = self._seen(row["case_name"])
        version, check = self._prepare_quote({"sha256": sha256, "pointer": pointer, "quote": quote}, actor=actor)
        self.check_case_document(row["case_name"], version["original_sha256"], pointer)
        with self._transaction_for(seen) as db:
            self._same_case(db, claim, row)
            self._replaceable(db, claim, replaces)
            evidence = self._insert_quote(db, claim, version, check, direction, actor, replaces)
        return {"evidence": evidence, "status": check["status"], "text_version": version["id"],
                "page": check.get("page"), "method": check["method"]}

    def add_history(self, claim: int, *, designation: str, version: str, actor: str, record: dict | None = None,
                    direction: str = "supports", replaces: int | None = None,
                    version_sha256: str | None = None) -> dict:
        """Evidence from a Verlauf: the finding for ``designation`` in Fassung ``version`` (a document key).
        Without ``record`` the claim's case is computed now, by this store, and the reference is verified at
        once; a ``record`` passed in (read from a file, or computed elsewhere) gives an **unchecked**
        reference that only ``verify`` can confirm. ``version_sha256`` binds the key to the original the
        caller chose: if ``version`` names another original in the result, nothing is stored
        (``FassungChanged``)."""
        if direction not in DIRECTIONS:
            raise KnowledgeError(f"direction must be one of {', '.join(DIRECTIONS)}")
        claim_row = self.claim(claim)
        seen = self._seen(claim_row["case_name"])
        computed = record is None
        if computed:
            if not claim_row["case_name"]:
                raise KnowledgeError("a computed history reference needs a claim that belongs to a case")
            record = self.compute(claim_row["case_name"], actor)
        ref = self._located(record, designation, version, version_sha256)
        with self._transaction_for(seen) as db:
            self._same_case(db, claim, claim_row)
            return self._insert_history(db, claim, ref, record, computed, direction, replaces, actor)

    def _same_case(self, db, claim: int, read: dict) -> None:
        """Under the deletion lock: the claim still has the case it had when evidence was checked for it (the
        documents and the Verlauf of that case). Its case may have been deleted since it was read."""
        if self._claim_row(db, claim)["case_name"] != read["case_name"]:
            raise KnowledgeError(f"the case of claim {claim} was deleted meanwhile; nothing is stored")

    def _located(self, record: dict, designation: str, version: str, version_sha256: str | None) -> dict:
        try:
            ref = history_refs.locate(record, designation, version)
        except history_refs.HistoryRefError as error:
            raise KnowledgeError(str(error)) from None
        if version_sha256 is not None and ref["version_sha256"] != version_sha256:
            # by the key the caller gave, never by an identifier of an original (owner decision 6, #207 Paket 8)
            raise FassungChanged(f"{version} now names another original than the one chosen; nothing is stored")
        for item in ref["inputs"]:
            outcome, detail = self._permission(item["sha256"])
            if outcome != "ok":
                # by the version the caller named, never by an identifier of the original (Paket 8)
                raise KnowledgeError(f"Fassung {version} of the Verlauf is not readable here: {detail}")
        return ref

    def _insert_history(self, db, claim: int, ref: dict, record: dict, computed: bool, direction: str,
                        replaces: int | None, actor: str) -> dict:
        """``computed`` is True only for a record this store computed itself (never one passed in)."""
        self._replaceable(db, claim, replaces)
        ref_id = db.execute(
            "INSERT INTO history_refs (key, family, unit, label, version_sha256, version_kind, inputs, inputs_sha256, "
            "processing, snapshot, snapshot_sha256, result_sha256, origin, created_at, created_by) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ref["key"], ref["family"], ref["unit"], ref["label"], ref["version_sha256"], ref["version_kind"],
             json.dumps(ref["inputs"]), ref["inputs_sha256"], json.dumps(ref["processing"], sort_keys=True),
             history_refs.canonical(ref["snapshot"]), ref["snapshot_sha256"],
             digest(history_refs.canonical(record).encode()), "recomputed" if computed else "file",
             _now(), actor)).lastrowid
        evidence = db.execute(
            "INSERT INTO evidence (claim, kind, direction, history_ref, replaces, added_at, added_by) "
            "VALUES (?, 'history', ?, ?, ?, ?, ?)", (claim, direction, ref_id, replaces, _now(), actor)).lastrowid
        if computed:
            db.execute("INSERT INTO verifications (evidence, method, result, detail, at, actor) "
                       "VALUES (?, 'recomputed', 'ok', 'computed when the reference was made', ?, ?)",
                       (evidence, _now(), actor))
        self._new_state(db, claim, f"evidence {evidence} added" + (f", replacing {replaces}" if replaces else ""))
        return {"evidence": evidence, "history_ref": ref_id, "finding": history_refs.describe(ref),
                "checked": computed}

    def history_ref(self, ref_id: int) -> dict:
        """A history reference; its snapshot, and what names its Vorschrift and Fassungen, are None while it,
        its evidence or its claim is blocked or its originals are withdrawn (``_shown_ref``)."""
        with self._db() as db:
            row = db.execute("SELECT * FROM history_refs WHERE id = ?", (ref_id,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no history reference {ref_id}")
            ref = dict(row)
            evidence = db.execute("SELECT * FROM evidence WHERE history_ref = ?", (ref_id,)).fetchone()
        if evidence is not None:
            self._sweep([evidence["claim"]])
        with self._db() as db:
            hidden = (self._block(db, "history_ref", ref_id)
                      or (evidence is not None and self._hidden_evidence(db, dict(evidence))))
        return _shown_ref(ref, hidden)

    # -- evidence states ------------------------------------------------------------------------

    def _active(self, db, claim: int) -> list[int]:
        """Ids of a claim's active evidence: not replaced, blocked, invalidated, neither its text version
        nor its history reference blocked, and none of the originals it rests on blocked for this scope."""
        rows = db.execute("SELECT * FROM evidence WHERE claim = ? ORDER BY id", (claim,)).fetchall()
        replaced = {r["replaces"] for r in rows if r["replaces"] is not None}
        # asked by key (#198 section 4.3): the invalidations of this claim's evidence, the blocks of its originals
        invalid = {r["id"] for r in rows if db.execute("SELECT 1 FROM invalidations WHERE evidence = ?",
                                                        (r["id"],)).fetchone()}
        resting = self._rests_on_blocked(db, rows)
        return [r["id"] for r in rows if r["id"] not in replaced and r["id"] not in invalid
                and not self._block(db, "evidence", r["id"])
                and not (r["text_version"] and self._block(db, "text_version", r["text_version"]))
                and not (r["history_ref"] and self._block(db, "history_ref", r["history_ref"]))
                and r["id"] not in resting]

    def _state_digest(self, db, evidence_ids: list[int], ended: list[str] = ()) -> str:
        """The digest of an evidence state: its active evidence and, only where a person ended a replacement of
        the claim by a corrected version (``end_supersession``), the uids of those decisions. A claim without
        such a decision has the digest it always had; each decision gives a new state, so a decision of a
        person or an approval made before it does not hold for the claim after it."""
        items = []
        for evidence_id in evidence_ids:
            r = db.execute("SELECT e.*, t.sha256 AS text_sha256, h.snapshot_sha256 FROM evidence e "
                           "LEFT JOIN text_versions t ON t.id = e.text_version "
                           "LEFT JOIN history_refs h ON h.id = e.history_ref WHERE e.id = ?", (evidence_id,)).fetchone()
            items.append([r["id"], r["kind"], r["direction"], r["text_sha256"], r["char_start"], r["char_end"],
                          r["quote_status"], r["snapshot_sha256"]])
        value = {"evidence": items, "ended_replacements": list(ended)} if ended else items
        return digest(history_refs.canonical(value).encode())

    def _ended_of(self, db, claim: int) -> list[str]:
        """The uids of the decisions that ended a replacement of ``claim`` by a corrected version, in their
        order (by the key of the pair: claim, successor)."""
        if not _ends_kept():
            return []
        return [r["uid"] for r in db.execute("SELECT uid FROM supersession_ends WHERE claim = ? ORDER BY id",
                                             (claim,))]

    def _new_state(self, db, claim: int, reason: str) -> None:
        """Append a new evidence state if the claim's active evidence differs from its latest state.
        ``reason`` names what happened, never content (it stays after a deletion)."""
        active = self._active(db, claim)
        state_digest = self._state_digest(db, active, self._ended_of(db, claim))
        latest = db.execute("SELECT number, digest FROM evidence_states WHERE claim = ? ORDER BY number DESC LIMIT 1",
                            (claim,)).fetchone()
        if latest and latest["digest"] == state_digest:
            return
        db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (claim, (latest["number"] if latest else 0) + 1, state_digest,
                                                 json.dumps(active), reason, _now()))

    def _current_state(self, db, claim: int) -> dict:
        row = db.execute("SELECT * FROM evidence_states WHERE claim = ? ORDER BY number DESC LIMIT 1", (claim,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no claim {claim} in {self.ctx.label}")
        return dict(row)

    def states(self, claim: int) -> list[dict]:
        """The evidence states of a claim (ids of the evidence in each, and what changed)."""
        self._sweep([claim])
        with self._db() as db:
            return [{**dict(r), "evidence": json.loads(r["evidence"])}
                    for r in db.execute("SELECT * FROM evidence_states WHERE claim = ? ORDER BY number", (claim,))]

    # -- hiding ---------------------------------------------------------------------------------

    def hidden_place(self, db, original_sha256: str, text_sha256: str | None, chars, quote: str | None, *,
                     skip: int | None = None) -> str | None:
        """``the quote of hidden evidence N`` if a place in an original is the place of a hidden quote of the same
        original, lies within it or holds it whole (#207, Paket 2d; owner decision 2: a block keeps its scope, the
        blocked passage goes out on no way): in the same text (the same SHA-256 of the text version) by the
        character ranges; in another text of the same original by the wording (white space and case aside, one
        contained in the other), and a hidden quote whose wording was deleted cannot be compared there, which is
        named, never passed over. A place that only overlaps a hidden one is not this, and neither are the same
        words in another original. ``skip``: the evidence of the place itself.

        The hidden quotes asked about are those blocked themselves or through their claim: found from the blocks
        by their index, so the effort follows the number of blocks, never the holdings. A block of a text version
        or an original hides every quote of that original already (the place asked about rests on it as well); a
        quote hidden only for a moment (its permission cannot be checked now) is no hidden place, and neither is
        a quote only recorded as withdrawn (its original gone or not permitted: the place asked about rests on the
        same original; ``scripts/withdrawn_but_permitted.py`` lists those whose original may be read again).
        Reads only; names identifiers, never the wording."""
        wording = wording_norm(quote or "")
        for row in self._hidden_quotes(db, original_sha256):
            if row["id"] == skip:
                continue
            if (text_sha256 is not None and row["text_sha256"] == text_sha256 and chars is not None
                    and row["char_start"] is not None and row["char_end"] is not None):
                if (row["char_start"] <= chars[0] and chars[1] <= row["char_end"]) or \
                        (chars[0] <= row["char_start"] and row["char_end"] <= chars[1]):
                    return f"the quote of hidden evidence {row['id']}"
            else:
                hidden = self._hidden_wording(row)
                if hidden is False:
                    return (f"the quote of hidden evidence {row['id']} (its wording cannot be read from its text "
                            "now: the place cannot be compared)")
                hidden = wording_norm(hidden or "")
                if hidden and wording and ((len(wording) >= MIN_REUSE_CHARS and wording in hidden)
                                           or hidden in wording):
                    return f"the quote of hidden evidence {row['id']}"
        return None

    def _hidden_wording(self, row: dict) -> str | None | bool:
        """The wording of a hidden quote, for comparing only (never shown): as stored, or, where it was deleted,
        read from the place in its own text version; None for a deleted quote that has no place (it was not
        found in its text, so no place of the original holds it); False where its text cannot be read now."""
        if row["quote"]:
            return row["quote"]
        if row["char_start"] is None or row["char_end"] is None:
            return None
        try:
            return self.read_text(row["text_version"])[row["char_start"]:row["char_end"]]
        except (KnowledgeError, StoreError, OSError):
            return False

    def _hidden_quotes(self, db, original_sha256: str) -> list[dict]:
        """The hidden quotes of an original (``hidden_place``): blocked themselves or through their claim, found
        from the blocks by their index; with ``text_sha256``, the SHA-256 of their text version."""
        rows = db.execute(
            "SELECT e.*, t.sha256 AS text_sha256 FROM blocks b CROSS JOIN evidence e CROSS JOIN text_versions t "
            "WHERE b.target_kind = 'evidence' AND e.id = b.target_id AND e.kind = 'quote' AND t.id = e.text_version "
            "AND t.original_sha256 = ? UNION SELECT e.*, t.sha256 FROM blocks b CROSS JOIN evidence e CROSS JOIN "
            "text_versions t WHERE b.target_kind = 'claim' AND e.claim = b.target_id AND e.kind = 'quote' AND "
            "t.id = e.text_version AND t.original_sha256 = ? ORDER BY 1", (original_sha256, original_sha256))
        return [row for row in map(dict, rows.fetchall())
                if self._hidden_evidence(db, row) not in (None, "permission not checkable")]

    def hidden_ranges(self, db, original_sha256: str, text_sha256: str, text: str) -> list[tuple[int, int]]:
        """The character ranges of the hidden quotes of an original in ``text`` (a text of this SHA-256), for
        whoever shows a passage of it beside a quote (#207, Paket 2d): the context of a shown quote does not show
        a hidden one either. In the same text by their place; from another text of the original by their wording,
        wherever it stands in this text. A hidden wording that cannot be read now refuses."""
        found = []
        for row in self._hidden_quotes(db, original_sha256):
            if row["text_sha256"] == text_sha256 and row["char_start"] is not None and row["char_end"] is not None:
                found.append((row["char_start"], row["char_end"]))
                continue
            hidden = self._hidden_wording(row)
            if hidden is False:
                raise KnowledgeError(f"the wording of hidden evidence {row['id']} cannot be read now, so the "
                                     "passage around it is not shown")
            if hidden:
                found += [match.span() for match in source_text.quote_pattern(hidden, ignorecase=True).finditer(text)]
        return sorted(found)

    def places_hidden(self, claim: int) -> dict[int, str]:
        """{evidence: reason} for the quotes of a claim, not hidden themselves, that are at the place of a hidden
        quote of the same original (``hidden_place``), for every view that shows them (#207, Paket 2d)."""
        found = {}
        with self._db() as db:
            for row in db.execute("SELECT e.*, t.original_sha256, t.sha256 AS text_sha256 FROM evidence e CROSS JOIN "
                                  "text_versions t WHERE e.claim = ? AND e.kind = 'quote' AND t.id = e.text_version "
                                  "ORDER BY e.id", (claim,)).fetchall():
                row = dict(row)
                if not row["quote"] or self._hidden_evidence(db, row):
                    continue
                place = self.hidden_place(db, row["original_sha256"], row["text_sha256"],
                                          (row["char_start"], row["char_end"])
                                          if row["char_start"] is not None and row["char_end"] is not None else None,
                                          row["quote"], skip=row["id"])
                if place:
                    found[row["id"]] = f"its place is, lies within or holds {place}"
        return found

    def _at_hidden_place(self, db, version: dict, start, end, quote, *, skip: int | None = None) -> str | None:
        """``hidden_place`` for a quote in a text version (a row of ``text_versions``)."""
        return self.hidden_place(db, version["original_sha256"], version["sha256"],
                                 (start, end) if start is not None and end is not None else None, quote, skip=skip)

    def hands_on_hidden(self, claim_id: int, texts, *, text: str | None = None) -> str | None:
        """What hidden wording a claim hands on wherever it goes with its text and its quotes (an article that
        cites it, a share, its export), or None: its text repeats a hidden wording other than its own (#207,
        Paket 2a; owner decision 1: also when the same sentence comes from another, permitted source), or a quote
        of its evidence that is shown is the place of a hidden quote of the same original, lies within it or holds
        it whole (``hidden_place``; Paket 2d: for quotes the place counts, not the same words elsewhere). ``texts``: the ``articles.HiddenWordings`` of the call; ``text``: the
        claim's text as the caller read it (else read here). What is hidden in the public area counts for the claims
        of a workspace too, the text and the places; where it cannot be asked now, that is the answer (never None).
        Raises ``StoreError`` where the marks of this workspace cannot be relied on. Names identifiers, never the
        wording."""
        from open_intelligence.knowledge.articles import PublicUnchecked   # it imports this module
        own = f"the wording of hidden claim A{claim_id}"
        with self._db() as connection, blocks.reading(connection) as db:     # one state; the public area opened once
            if text is None:
                row = db.execute("SELECT text FROM claims WHERE id = ?", (claim_id,)).fetchone()
                text = row["text"] if row else ""
            quotes = []
            for row in db.execute("SELECT e.*, t.original_sha256, t.sha256 AS text_sha256 FROM evidence e "
                                  "CROSS JOIN text_versions t WHERE e.claim = ? AND e.kind = 'quote' AND "
                                  "t.id = e.text_version ORDER BY e.id", (claim_id,)).fetchall():
                row = dict(row)
                if row["quote"] and not self._hidden_evidence(db, row) and not db.execute(
                        "SELECT 1 FROM invalidations WHERE evidence = ?", (row["id"],)).fetchone():
                    quotes.append(row)
        with self._db() as db:      # no state is held here: comparing may open the database again (``_hidden_wording``)
            places = {row["id"]: self.hidden_place(db, row["original_sha256"], row["text_sha256"],
                                                   (row["char_start"], row["char_end"])
                                                   if row["char_start"] is not None else None,
                                                   row["quote"], skip=row["id"]) for row in quotes}
        try:
            found = next((what for what, _ in texts.within(text_norm(text or "")) if what != own), None)
        except PublicUnchecked as error:
            return f"its text {error.reason}"
        if found:
            return f"its text repeats {found}"
        for row in quotes:
            if places[row["id"]]:
                return f"its quote (evidence {row['id']}) is, lies within or holds {places[row['id']]}"
        try:
            there = texts.places_there(
                (row["original_sha256"], row["text_sha256"],
                 (row["char_start"], row["char_end"]) if row["char_start"] is not None else None, row["quote"])
                for row in quotes)
        except PublicUnchecked as error:
            return f"its text {error.reason}"
        for row, place in zip(quotes, there, strict=True):
            if place:
                return f"its quote (evidence {row['id']}) is, lies within or holds {place}"
        return None

    def _hidden_evidence(self, db, row: dict) -> str | None:
        """Why a piece of evidence must not be shown (its content), or None."""
        return (self._block(db, "claim", row["claim"]) and "claim " + self._block(db, "claim", row["claim"])
                or self._block(db, "evidence", row["id"])
                or (row["text_version"] and self._block(db, "text_version", row["text_version"])
                    and "text version " + self._block(db, "text_version", row["text_version"]))
                or (row["history_ref"] and self._block(db, "history_ref", row["history_ref"])
                    and "history reference " + self._block(db, "history_ref", row["history_ref"]))
                or (self._rests_on_blocked(db, [row]) and "original blocked")
                or (db.execute("SELECT 1 FROM invalidations WHERE evidence = ? AND cause = 'withdrawn'",
                               (row["id"],)).fetchone() and "withdrawn")
                or (row["id"] in self._withdrawn_now and "withdrawn")
                or (row["id"] in self._unverifiable and "permission not checkable")
                or None)

    def _hidden_ids(self, db, claim: int) -> set[int]:
        return {r["id"] for r in db.execute("SELECT * FROM evidence WHERE claim = ?", (claim,))
                if self._hidden_evidence(db, dict(r))}

    # -- assessments ----------------------------------------------------------------------------

    def assess(self, claim: int, *, decision: str, note: str, actor: str, state: int, stage: str = "support",
               replacement: int | None = None) -> int:
        """A person's assessment of ``claim`` in evidence state number ``state``, which must be its
        current state (so nobody confirms evidence they have not seen). ``corrected`` names the
        ``replacement`` claim, which must supersede this one."""
        if stage not in STAGES or decision not in STAGES[stage]:
            raise KnowledgeError(f"decision for {stage} must be one of {', '.join(STAGES.get(stage, ()))}")
        note = _text(note, "the reason (note) of an assessment")
        # A blocked claim, or one whose own text is protected (it rests on withdrawn or blocked evidence, text
        # not released), is not judged at all, from any entry point; checked again in the transaction below.
        self.changeable(claim)
        if decision in ("confirmed", "corroborated"):
            # A positive decision only on evidence that is technically verified now; doubts, rejections
            # and corrections may be recorded before.
            status = self.status(claim)
            if not status["evidenced"]:
                raise KnowledgeError(f"claim {claim}: confirm only after its evidence is technically verified "
                                     f"(Zitat {status['quote']}, Verlaufsbefund {status['finding']})")
        self._sweep([claim])
        with self._transaction() as db:
            current = self._current_state(db, claim)
            if current["number"] != state:
                raise KnowledgeError(f"claim {claim} is now in evidence state {current['number']}, not {state}; "
                                     "look at the current evidence first")
            self._changeable(db, claim)  # every decision, also a doubt or a rejection (C1.0e)
            if decision == "corrected":
                row = db.execute("SELECT supersedes FROM claims WHERE id = ?", (replacement,)).fetchone()
                if row is None or row["supersedes"] != claim:
                    raise KnowledgeError("a correction names the new claim that supersedes this one (replacement)")
                if replacement not in self._successors(db, claim):
                    raise KnowledgeError(f"the replacement of claim {claim} by claim {replacement} was ended; a "
                                         "correction names a claim that replaces this one now (replacement)")
            elif replacement is not None:
                raise KnowledgeError("only a correction names a replacement claim")
            return db.execute("INSERT INTO assessments (claim, state, stage, decision, note, replacement, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                              (claim, current["id"], stage, decision, note, replacement, _now(), actor)).lastrowid

    def _assessment_rows(self, db, claim: int) -> list[dict]:
        hidden = self._hidden_ids(db, claim)
        claim_hidden = self._block(db, "claim", claim) or self._derived_hidden(db, claim)
        rows = []
        for r in db.execute("SELECT a.*, s.number AS state_number, s.evidence AS state_evidence FROM assessments a "
                            "JOIN evidence_states s ON s.id = a.state WHERE a.claim = ? ORDER BY a.id", (claim,)):
            row = dict(r)
            # A note may quote the evidence it judged: hidden with that evidence.
            if claim_hidden or hidden & set(json.loads(row.pop("state_evidence"))):
                row["note"], row["hidden"] = None, True
            rows.append(row)
        return rows

    def assessments(self, claim: int) -> list[dict]:
        self._sweep([claim])
        with self._db() as db:
            return self._assessment_rows(db, claim)

    # -- verification ---------------------------------------------------------------------------

    def verify(self, claim: int, *, actor: str) -> list[dict]:
        """Check every active piece of evidence again and record the outcome. A quote must stand at the
        same place in its stored text version (whose original must still be permitted); a history
        reference is looked up in the claim's case **computed now by this store**. A different
        finding invalidates the reference for good; a check that cannot run is ``unavailable``.
        Returns one {evidence, result, detail} per piece checked."""
        self._sweep([claim])
        with self._db() as db:
            rows = [dict(db.execute("SELECT * FROM evidence WHERE id = ?", (e,)).fetchone())
                    for e in self._active(db, claim)]
            case = self._claim_row(db, claim)["case_name"]
        outcomes, record = [], None
        for row in rows:
            if row["kind"] == "quote":
                result, detail = self._verify_quote(row)
                method = "stored-text"
            else:
                method = "recomputed"
                if not case:
                    result, detail = "unavailable", "the claim belongs to no case that could be computed"
                else:
                    try:
                        record = record or self.compute(case, actor)
                        found, detail = history_refs.find_again(record, self._raw_ref(row["history_ref"]))
                        result = "ok" if found == "ok" else "changed"
                    except (source_text.OriginalError, StoreError, OSError, ValueError,
                            subprocess.TimeoutExpired) as error:
                        result, detail = "unavailable", f"could not compute the case: {error}"
            outcomes.append({"evidence": row["id"], "method": method, "result": result, "detail": detail})
        # Recorded under the shared deletion lock (ADR-080 6.3, N5): a deletion that ran since the checks above
        # has blocked the text versions and history references of its original; nothing about their evidence
        # is written after it (a check of deleted evidence could repeat its wording in ``detail``).
        with self._shared_lock(), self._transaction() as db:
            gone = {item["evidence"] for item in outcomes if self._evidence_deleted(db, item["evidence"])}
            outcomes = [item if item["evidence"] not in gone else
                        {**item, "result": "unavailable", "detail": "its original was deleted meanwhile"}
                        for item in outcomes]
            for item in outcomes:
                if item["evidence"] in gone:
                    continue
                db.execute("INSERT INTO verifications (evidence, method, result, detail, at, actor) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (item["evidence"], item["method"], item["result"], item["detail"], _now(), actor))
                if item["result"] == "changed":
                    db.execute("INSERT INTO invalidations (evidence, cause, detail, at, actor) SELECT ?, 'changed', ?, ?, ? "
                               "WHERE NOT EXISTS (SELECT 1 FROM invalidations WHERE evidence = ?)",
                               (item["evidence"], item["detail"], _now(), actor, item["evidence"]))
            if any(item["result"] == "changed" for item in outcomes):
                self._new_state(db, claim, "evidence invalidated: the computed finding changed")
        # What a check found may name the place, the Vorschrift or the original: while the evidence is hidden (as
        # ``evidence`` decides, also for a blocked claim) it is given out without it; result and method stay, the
        # detail is stored as above (#207, Paket 8; owner decision 6). Decided after the commit, so a decision that
        # cannot be made rolls nothing back: it gives out no detail at all (fail closed).
        return self._shown_outcomes(outcomes, gone)

    def _shown_outcomes(self, outcomes: list[dict], gone: set) -> list[dict]:
        """``verify``'s outcomes as they are given out: without ``detail`` where the evidence is hidden now
        (``_hidden_evidence``), or is no longer stored; every ``detail`` None while that cannot be decided."""
        try:
            with self._db() as db:
                hidden = set()
                for item in outcomes:
                    if item["evidence"] in gone:
                        continue
                    row = db.execute("SELECT * FROM evidence WHERE id = ?", (item["evidence"],)).fetchone()
                    if row is None or self._hidden_evidence(db, dict(row)):
                        hidden.add(item["evidence"])
        except (StoreError, OSError, sqlite3.Error):
            return [{**item, "detail": None} for item in outcomes]
        return [{**item, "detail": None} if item["evidence"] in hidden else item for item in outcomes]

    def _evidence_deleted(self, db, evidence_id: int) -> bool:
        """Whether the text version or history reference a piece of evidence rests on is deleted."""
        row = db.execute("SELECT text_version, history_ref FROM evidence WHERE id = ?", (evidence_id,)).fetchone()
        if row is None:
            return True
        return (row["text_version"] is not None and self._block(db, "text_version", row["text_version"]) == "deleted") \
            or (row["history_ref"] is not None and self._block(db, "history_ref", row["history_ref"]) == "deleted")

    def _raw_ref(self, ref_id: int) -> dict:
        with self._db() as db:
            ref = dict(db.execute("SELECT * FROM history_refs WHERE id = ?", (ref_id,)).fetchone())
        for key in ("inputs", "processing", "snapshot"):
            ref[key] = json.loads(ref[key])
        return ref

    def _recheck(self, quotes: list[dict], purpose: str = TEXT_CHECK, versions: dict | None = None) -> dict[int, dict]:
        """Whether quotes that rest on a superseded text version (the page source of an HTML original) still
        stand in the text the original gives today: its stored text version of today's form (``stored_text``).
        Per evidence id that does not:

        - ``recheck``: the quote is not in today's text (only in the page source, the head or hidden content);
        - ``unavailable``: today's text could not be read (original not readable, its text version blocked or
          damaged, or none stored where none may be gained: ``purpose`` ``TEXT_CHECK`` inside a write
          transaction, the Redaktion, a store that is only read), so whether the quote still stands is not
          known. With ``TEXT_RECHECK`` a store that may gain text gains it for this check when none is stored,
          as before, and stores nothing. If the reason is that today's text version is not stored
          (``TextMissing``), the entry says so under ``text_missing``: the message that names the way to make
          it, for the entry points that tell this state from every other failure.

        Both keep the claim from being used for a new publication until a person quotes again from the current
        text (``replaces``) or, for ``unavailable``, the check works again. Fail closed: any failure of the
        current check closes, it never passes. The quote stays reproducible in its own text version
        (``verify``); nothing is stored or changed here."""
        states, current = {}, {}

        def today(version: dict) -> tuple[dict, str] | None:
            """(text version, text) of today's form of the version's original if it is an HTML original, else
            None; raises whatever keeps it from being read (once per original, also for its other quotes)."""
            sha = version["original_sha256"]
            if sha not in current:
                try:
                    _, retrieval = source_text.find_by_sha(self.ctx, self.authority, sha)
                    current[sha] = None
                    if source_text.superseded(version["representation"], retrieval.content_type):
                        current[sha] = self.stored_text(sha, version["pointer"], purpose)
                except Exception as error:  # noqa: BLE001 - kept, and raised for every quote of this original
                    current[sha] = error
            if isinstance(current[sha], Exception):
                raise current[sha]
            return current[sha]

        for item in quotes:
            try:
                version = (self.text_version(item["text_version"]) if versions is None
                           else versions[item["text_version"]])   # read with the claim (``_status_rows``)
                if isinstance(version, Exception):
                    raise version
                if version["representation"] != source_text.PAGE_SOURCE:
                    continue  # only an older HTML text version can be superseded; nothing is read for the others
                found = today(version)
                if found is not None and not source_text.quote_pattern(
                        item["quote"], found[0]["representation"]).search(found[1]):
                    states[item["id"]] = {"state": "recheck", "detail": "the quote is not in today's text of the "
                                                                        "original, only in its earlier text version"}
            except Exception as error:  # noqa: BLE001 - whatever fails, the quote is never passed as usable
                states[item["id"]] = {"state": "unavailable",
                                      "detail": f"today's check is not possible ({type(error).__name__}: {error})"}
                if isinstance(error, TextMissing):
                    states[item["id"]]["text_missing"] = str(error)
        return states

    def _verify_quote(self, row: dict) -> tuple[str, str]:
        if row["quote_status"] != "verified":
            return "unavailable", "the quote was not found when the evidence was added"
        try:
            text = self.read_text(row["text_version"])
            representation = self.text_version(row["text_version"])["representation"]
        except KnowledgeError as error:
            return "unavailable", str(error)
        # checked as it was found: in the text of its own version, with that version's rule
        if source_text.quote_pattern(row["quote"], representation).fullmatch(text[row["char_start"]:row["char_end"]]):
            return "ok", f"at characters {row['char_start']}–{row['char_end']} of text version {row['text_version']}"
        return "changed", "the quote no longer stands at the recorded place"

    # -- status ---------------------------------------------------------------------------------

    def status(self, claim_id: int) -> dict:
        """The separate checks of a claim for its current evidence state, and whether it may be used in
        an article. Nothing is combined into one seal (ADR-064): ``quote`` covers quotes in stored
        texts, ``finding`` computed findings of a Verlauf; ``support`` and ``corroboration`` are
        people's assessments."""
        found = self.statuses([claim_id])
        if claim_id not in found:
            raise KnowledgeError(f"no claim {claim_id} in {self.ctx.label}")
        return found[claim_id]

    def statuses(self, ids) -> dict:
        """``status`` of each of these claims, by its id (K3a, #198 section 4.4): one rule, ``status(id)`` is
        ``statuses([id])[id]``. An id named twice is answered once; an id no claim has is not in the answer;
        no id, no answer. The evidence of all of them is brought up to date first (``_sweep``), as before
        every read.

        The claims are read in portions (``STATUS_PORTION``), each in one state of the database (and, for a
        workspace, one of the public area's): its block questions are read both ways as everywhere, and the
        counter-reading goes through the blocks once per portion instead of once per question
        (``data.blocks.Reading``). Nothing of a portion is used for the next one, and nothing is kept after
        the call. If the block data cannot be read reliably, the whole call is refused."""
        wanted = list(dict.fromkeys(ids))
        self._sweep(wanted)
        return self._statuses_for(wanted, TEXT_RECHECK)

    def _status_now(self, claim_id: int) -> dict:
        """``status`` from what is recorded now, without bringing the evidence up to date first (``_sweep``,
        which may write). For a check inside a write transaction of this store: it only reads, and it gains no
        text (``TEXT_CHECK``, see ``_recheck``): a quote on an older HTML text version whose text of today is
        not stored is ``unavailable`` there, so the claim is not usable (K3a, #198 4.8)."""
        found = self._statuses_for([claim_id], TEXT_CHECK)
        if claim_id not in found:
            raise KnowledgeError(f"no claim {claim_id} in {self.ctx.label}")
        status = found[claim_id]
        # What the reading sweep would find now, asked without writing (#207, Paket 3 point 5): if it would record
        # or hide something, the claim is not usable for this check, and ``fresh_check`` says why. With nothing
        # found the answer is exactly ``status``'s.
        found_now = self._fresh_check(claim_id)
        if found_now:
            status.update(fresh_check=found_now, usable=False, usable_on_its_own=False)
        return status

    def _fresh_check(self, claim_id: int) -> str | None:
        """Why the reading sweep (``_sweep``, ``_sweep_blocks``) would change this claim now, or None; reads only,
        asks every original afresh (no cache) and records nothing. It asks for the same evidence as the sweep: every
        piece not yet recorded as withdrawn, also replaced, contradicting and changed ones. A withdrawal of any of
        them hides the claim's text (or gives it a new evidence state), as a block that rests on the current state
        gives it a new one; a changed piece withdrawn now is not recorded but hidden, so it counts only while the
        claim's text is not released for it (``_ask_changed``); an original that cannot be checked now hides the claim's text on every reading, whatever
        piece of evidence rests on it (owner decision 3: no release on an uncheckable source). Names identifiers
        only."""
        with self._db() as connection, blocks.reading(connection) as db:
            rows = [dict(r) for r in db.execute(     # by key: the invalidation of each piece, if any
                "SELECT e.*, i.cause AS invalidated FROM evidence e LEFT JOIN invalidations i ON i.evidence = e.id "
                "WHERE e.claim = ? AND (i.cause IS NULL OR i.cause = 'changed')", (claim_id,))]
            changed = {row["id"] for row in rows if row.pop("invalidated") == "changed"}
            release = db.execute("SELECT evidence FROM text_releases WHERE claim = ? ORDER BY id DESC LIMIT 1",
                                 (claim_id,)).fetchone()
            released = set(json.loads(release["evidence"])) if release else set()
            sources = {row["id"]: self._sources(db, row) for row in rows}
            active = set(self._active(db, claim_id))
            current = set(json.loads(self._current_state(db, claim_id)["evidence"]))
            # as ``_sweep_blocks``: every piece of evidence of the claim, against its current evidence state
            resting = self._rests_on_blocked(db, db.execute("SELECT * FROM evidence WHERE claim = ?",
                                                            (claim_id,)).fetchall())
        if resting and current != active:
            return f"evidence {min(resting)} rests on a blocked original"
        for evidence, shas in sorted(sources.items()):
            for sha in shas:
                outcome, _ = self._permission(sha)
                if outcome == "withdrawn":
                    if evidence in changed and evidence in released:
                        continue    # hidden while withdrawn, its claim's text released (as for a recorded one)
                    # by the evidence, never by an identifier of the original (Paket 8)
                    return f"the original of evidence {evidence} is no longer permitted here"
                if outcome != "ok":
                    return f"the original of evidence {evidence} cannot be checked now"
        return None

    def _statuses_for(self, ids: list, purpose: str) -> dict:
        """The checks of these claims from what is recorded now, by id (none for an id no claim has);
        ``purpose`` says whether today's text of an older HTML quote may be gained when it is not stored
        (``_recheck``). What the database says is read per portion in one state of it; the rest (today's text
        of older HTML quotes, the bases) is asked per claim afterwards, as for a single claim."""
        found, presence = {}, []

        def present(**row) -> bool:   # the case store is asked once, and only if a claim names a case
            if not presence:
                presence.append(self._case_presence())
            return presence[0](**row)

        for portion in _portions(ids):
            read = {}
            with self._db() as connection, blocks.reading(connection) as db:
                for claim_id in portion:
                    if db.execute("SELECT 1 FROM claims WHERE id = ?", (claim_id,)).fetchone():
                        read[claim_id] = self._status_rows(db, claim_id, present)
            for claim_id, rows in read.items():
                found[claim_id] = self._status_of(claim_id, purpose, **rows)
        return found

    def _status_rows(self, db, claim_id: int, present) -> dict:
        """What the status of a claim takes from the database, read in ``db``."""
        claim = self._claim_row(db, claim_id, present)
        state = self._current_state(db, claim_id)
        evidence = [dict(db.execute("SELECT * FROM evidence WHERE id = ?", (e,)).fetchone())
                    for e in json.loads(state["evidence"])]
        versions = {}
        for item in evidence:
            last = db.execute("SELECT method, result, detail FROM verifications WHERE evidence = ? "
                              "ORDER BY id DESC LIMIT 1", (item["id"],)).fetchone()
            item["last_check"] = dict(last) if last else None
            if (item["direction"] == "supports" and item["kind"] == "quote" and item["quote_status"] == "verified"
                    and item["text_version"] not in versions):
                # for ``_recheck``: the text version of the quote, or what keeps it from being read (kept for
                # this claim alone, as ``_recheck`` keeps every failure)
                try:
                    versions[item["text_version"]] = self._text_version_row(db, item["text_version"])
                except Exception as error:  # noqa: BLE001 - raised again where the quote is checked
                    versions[item["text_version"]] = error
        # for ``_status_of``: which of the quotes ``_recheck`` may check today (an older HTML text version, or one that
        # cannot be read) are hidden now (``_hidden_evidence``), read in this state of the database (#207, Paket 8)
        hidden = {item["id"] for item in evidence
                  if item["direction"] == "supports" and item["kind"] == "quote" and item["quote_status"] == "verified"
                  and (isinstance(versions[item["text_version"]], Exception)
                       or versions[item["text_version"]]["representation"] == source_text.PAGE_SOURCE)
                  and self._hidden_evidence(db, item)}
        # the history references of the evidence, as ``history_ref`` gives them but read here, in this state of the
        # database and without bringing anything up to date (that is done before, or not at all for ``_status_now``)
        refs = {}
        for item in evidence:
            if item["kind"] == "history" and item["history_ref"] not in refs:
                row = db.execute("SELECT * FROM history_refs WHERE id = ?", (item["history_ref"],)).fetchone()
                if row is None:
                    continue
                ref = dict(row)
                ref_hidden = self._block(db, "history_ref", ref["id"]) or self._hidden_evidence(db, item)
                refs[ref["id"]] = _shown_ref(ref, ref_hidden)
        return {"claim": claim, "state": state, "evidence": evidence, "versions": versions, "refs": refs,
                "basis": self._basis_rows(db, claim_id), "assessments": self._assessment_rows(db, claim_id),
                "superseded_by": self._successors(db, claim_id), "hidden": hidden}

    @staticmethod
    def _successors(db, claim_id: int) -> list[int]:
        """The corrected versions that replace ``claim`` now: every claim that names it in ``supersedes``, except
        those whose replacement a person ended (``end_supersession``). Nothing else ends a replacement: not a
        decision about the successor, not its block, not its deletion. By the index of ``supersedes`` and the
        key of the ended pairs."""
        if not _ends_kept():
            return [r["id"] for r in db.execute("SELECT id FROM claims WHERE supersedes = ?", (claim_id,))]
        return [r["id"] for r in db.execute(
            "SELECT c.id FROM claims c WHERE c.supersedes = ? AND NOT EXISTS (SELECT 1 FROM supersession_ends e "
            "WHERE e.claim = c.supersedes AND e.successor = c.id) ORDER BY c.id", (claim_id,))]

    def _status_of(self, claim_id: int, purpose: str, *, claim: dict, state: dict, evidence: list, versions: dict,
                   basis: dict, assessments: list, superseded_by: list, refs: dict, hidden: set) -> dict:
        """The status of a claim from its rows (``_status_rows``)."""
        supporting = [e for e in evidence if e["direction"] == "supports"]
        today = self._recheck([e for e in supporting if e["kind"] == "quote" and e["quote_status"] == "verified"
                               and e["id"] not in self._unverifiable], purpose, versions)
        # What today's check found may name the original and the way to make its text version: while the quote is
        # hidden (``hidden``: blocked itself, through its claim, text version or original, withdrawn or not
        # checkable) only its state is given out (#207, Paket 8; owner decision 6). Nothing is stored here.
        today = {e: {**found, "detail": None, **({"text_missing": None} if "text_missing" in found else {})}
                 if e in hidden else found
                 for e, found in today.items()}

        def quote_state(e):
            if e["quote_status"] != "verified":
                return "not_found"
            if e["id"] in self._unverifiable:
                return "unavailable"
            if e["id"] in today:
                return today[e["id"]]["state"]
            check = e["last_check"]
            return "unavailable" if check and check["result"] == "unavailable" else "verified"

        def finding_state(e):
            if e["id"] in self._unverifiable:
                return "unavailable"
            # A Verlauf finding is computed from the claim's case. Once that case is gone (deleted, also while the
            # deletion is not finished, or made again after a deletion: ``_claim_row``), nothing can compute it
            # again; ``verify`` records it as unavailable, and the status says so at once, not only after it.
            if not claim["case_name"]:
                return "unavailable"
            check = e["last_check"]
            if check is None or check["method"] != "recomputed":
                return "unchecked"
            return "verified" if check["result"] == "ok" else "unavailable"

        def column(items, state_of):
            if not items:
                return "none"
            states = {state_of(e) for e in items}
            for worst in ("not_found", "recheck", "unchecked", "unavailable"):
                if worst in states:
                    return worst
            return "verified"

        quote = column([e for e in supporting if e["kind"] == "quote"], quote_state)
        finding = column([e for e in supporting if e["kind"] == "history"], finding_state)
        evidenced = bool(supporting) and quote in ("verified", "none") and finding in ("verified", "none")
        support = self._decision(assessments, "support", state["number"])
        corroboration = self._decision(assessments, "corroboration", state["number"])
        effective = claim["kind"] if (evidenced or claim["kind"] not in FACTUAL_KINDS) else "hypothese"
        # Wording technically checked (C1.0d): a verbatim claim of the system whose text is exactly its source
        # reference and its one verified quote or computed finding. It needs no person's review of its wording;
        # every other claim (paraphrase, summary, interpretation, analysis, or unknown rendering) needs a
        # person's decision. A person's doubt always wins: rejected, uncertain, research, disputed, corrected.
        wording = "technisch_geprueft" if (evidenced and not claim["text_hidden"]
                                           and self._verbatim(claim, evidence, quote, finding, refs)) else "zu_pruefen"
        by_wording = wording == "technisch_geprueft" and support in ("open", "review_again")
        decided = support == "confirmed" or by_wording
        # What waits for a person (one rule for every list and count, C1.0e): not blocked or superseded, no
        # decision yet or a doubt (open, review again, disputed, uncertain, more research), and not a verbatim
        # claim whose wording the system checked. A rejected or corrected claim waits for no one.
        needs_decision = (not claim["hidden"] and not superseded_by and not by_wording
                          and support in ("open", "review_again", "disputed", "uncertain", "research"))
        # A claim whose own text is hidden (blocked, or resting on withdrawn evidence and not released)
        # is never usable: an article must not repeat it.
        usable = evidenced and decided and not superseded_by and not claim["text_hidden"]
        # A claim on the basis of a share (C2.2, ADR-077): a condition on top, never evidence. While a basis
        # may not be used, the claim is not usable, whatever its own evidence and decisions say. Asked from the
        # live view now; ``basis_protection`` is the strictest level that goes with its bases.
        basis = self._basis_now(claim_id, basis)
        own = usable  # usable on its own evidence and decisions, whatever its bases say
        usable = usable and basis["state"] in BASIS_HOLDS
        return {"usable_on_its_own": own, "basis": basis["state"], "basis_protection": basis["protection"], "bases": basis["bases"],
                "claim": claim_id, "kind": claim["kind"], "effective_kind": effective, "origin": claim["origin"],
                "rendering": claim.get("rendering") if claim.get("rendering") in RENDERINGS else None,
                "wording": wording, "needs_person": wording != "technisch_geprueft",
                "decided_by_wording": by_wording, "needs_decision": needs_decision,
                "state": state["number"], "state_uid": state["uid"], "quote": quote, "quote_today": today,
                "finding": finding, "support": support,
                "corroboration": corroboration,
                "contradicting_evidence": [e["id"] for e in evidence if e["direction"] == "contradicts"],
                "superseded_by": superseded_by, "blocked": claim["hidden"], "text_hidden": claim["text_hidden"],
                "evidenced": evidenced, "usable": usable}

    @staticmethod
    def _decision(assessments: list[dict], stage: str, number: int) -> str:
        """The latest decision of every person for the current state; unanimous, or ``disputed``.
        Assessments of earlier states only make the claim ``review_again``."""
        latest = {}
        for item in assessments:
            if item["stage"] == stage:
                latest[item["actor"]] = item
        current = [a["decision"] for a in latest.values() if a["state_number"] == number]
        if not current:
            return "review_again" if latest else "open"
        return current[0] if len(set(current)) == 1 else "disputed"

    # -- links ----------------------------------------------------------------------------------

    def link(self, from_ref: tuple[str, str], relation: str, to_ref: tuple[str, str], *, actor: str,
             basis: int | None = None, note: str = "") -> int:
        """A relationship between two things this scope knows (``("claim", "3")``, ``("entry", "2")``,
        ``("case", "altersvorsorge")``, ``("original", sha256)``, ``("history_ref", "1")``)."""
        if relation not in RELATIONS:
            raise KnowledgeError(f"relation must be one of {', '.join(RELATIONS)}")
        # which case of each name is meant, before anything is checked (``_transaction_for``)
        seen = self._seen(*[str(ident) for kind, ident in (from_ref, to_ref) if kind == "case"])
        ends = [self._end(kind, str(ident)) for kind, ident in (from_ref, to_ref)]
        if relation == "contradicts" and not (from_ref[0] == to_ref[0] == "claim"):
            raise KnowledgeError("only claims contradict each other")
        if relation == "contradicts" and ends[0] == ends[1]:
            raise KnowledgeError("a claim does not contradict itself")
        self._assignment_rule(ends, relation)
        claims = [int(ident) for kind, ident in ends if kind == "claim"] + ([basis] if basis is not None else [])
        self._sweep(claims)
        originals = [ident for kind, ident in ends if kind == "original"]
        cases = [ident for kind, ident in ends if kind == "case"]
        # With an original or a case: no deletion (of the original, of the case) runs between the check that it
        # is still there and the commit (#163); both deletions hold this lock exclusively.
        with self._transaction_for(seen, lock=bool(originals)) as db:
            if basis is not None and db.execute("SELECT id FROM claims WHERE id = ?", (basis,)).fetchone() is None:
                raise KnowledgeError(f"no claim {basis} as basis")
            for claim in claims:  # nothing is related to protected content (C1.0e)
                self._changeable(db, claim)
            # Checked again under the write lock: a block of this scope committed since ``_end`` looked (blocks and
            # relationships are written in the same database, so one waits for the other), a block of the public
            # area, a withdrawn permission or a deletion.
            here = blocks.among(db, originals) if originals else set()
            for sha256 in originals:
                if sha256 in here or not self.ctx.may_show(sha256, READ_OPERATIONS, authority=self.authority):
                    raise KnowledgeError(ORIGINAL_NOT_RELATED)
            for kind, ident in ends:
                if kind == "entry" and self._block(db, "entry", int(ident)):
                    raise KnowledgeError(f"entry {ident} is blocked; nothing is related to it")
                if kind == "history_ref" and self._ref_hidden(db, int(ident)):
                    raise KnowledgeError(f"history reference {ident} is blocked or protected; nothing is "
                                         "related to it")
            # The same relationship exists once; removed ones do not count, so it may be made again (C1.3).
            pairs = [ends] + ([ends[::-1]] if relation == "contradicts" else [])
            present = self._case_presence() if cases else None
            for (from_kind, from_id), (to_kind, to_id) in pairs:
                for row in db.execute("SELECT * FROM links WHERE from_kind = ? AND from_id = ? AND relation = ? AND "
                                      "to_kind = ? AND to_id = ? AND id NOT IN (SELECT link FROM link_removals)",
                                      (from_kind, from_id, relation, to_kind, to_id)).fetchall():
                    if present and not present(link=row):
                        # A relationship of an earlier case of this name that the case store dropped without
                        # ``retire_case``: it is ended with the note a deletion leaves, and does not stand in
                        # the way of the same relationship to the case that exists now.
                        db.execute("INSERT INTO link_removals (link, reason, at, actor) VALUES (?, ?, ?, ?)",
                                   (row["id"], CASE_DELETED, _now(), actor))
                        db.execute("UPDATE links SET note = '' WHERE id = ?", (row["id"],))
                        continue
                    raise KnowledgeError(f"{from_kind} {from_id[:12]} {relation} {to_kind} {to_id[:12]}: this "
                                         "relationship already exists")
            return db.execute("INSERT INTO links (from_kind, from_id, relation, to_kind, to_id, basis, note, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (*ends[0], relation, *ends[1], basis, note, _now(), actor)).lastrowid

    def _end(self, kind: str, ident: str) -> tuple[str, str]:
        if kind not in LINK_KINDS:
            raise KnowledgeError(f"kind must be one of {', '.join(LINK_KINDS)}")
        if kind in ("claim", "history_ref"):
            if not (ident.isascii() and ident.isdigit()):
                raise KnowledgeError(f"{kind}:{ident}: the id of a {kind} is a number")
            # One spelling per id: "01" is claim 1. Relationships are compared and looked up by this text
            # (the same relationship once, a claim not contradicting itself, ``links``).
            ident = str(int(ident))
        if kind == "claim":
            self.claim(int(ident))
        elif kind == "entry":
            with self._db() as db:
                entry = self._entry_row(db, ident)
            if entry["hidden"]:  # nothing is related to a blocked entry, whoever asks (C1.3)
                raise KnowledgeError(f"entry {ident} is blocked; nothing is related to it")
            ident = str(entry["id"])
        elif kind == "history_ref":
            if not self._ref_exists(int(ident)):
                raise KnowledgeError(f"no history reference {ident}")
            self._sweep_ends([{"from_kind": kind, "from_id": ident, "to_kind": "", "to_id": ""}])
            with self._db() as db:  # nothing is related to a hidden finding, as to a blocked claim or entry
                if self._ref_hidden(db, int(ident)):
                    raise KnowledgeError(f"history reference {ident} is blocked or protected; nothing is "
                                         "related to it")
        elif kind == "case":
            self._check_case(ident)
        else:
            try:
                ident = source_text.find_by_sha(self.ctx, self.authority, ident)[1].sha256
            except source_text.OriginalError as error:
                raise KnowledgeError(str(error)) from None
            # Nothing is related to an original that may not be read now (blocked here or in the public area,
            # or no partition whose every copy permits): the rule of every reader, ``_permission``.
            if not self.ctx.may_show(ident, READ_OPERATIONS, authority=self.authority):
                raise KnowledgeError(ORIGINAL_NOT_RELATED)
        return kind, ident

    def _ref_exists(self, ref_id: int) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM history_refs WHERE id = ?", (ref_id,)).fetchone() is not None

    def _assignment_rule(self, ends, relation: str) -> None:
        """The rules of relationships that hold for every caller of ``link`` (``assign``, the command line, a
        later API): a topic is the target of an assignment, each kind of thing by its one relation
        (``TOPIC_RELATIONS``); and that an original belongs to a case is never a relationship here, because case
        membership has one source, the members of the case store."""
        (from_kind, _), (to_kind, to_id) = ends
        if {from_kind, to_kind} == {"original", "case"}:
            raise KnowledgeError("that an original belongs to a case is recorded in the case (case add), "
                                 "not as a relationship")
        kinds = {}
        for kind, ident in ends:
            if kind == "entry":
                kinds[ident] = self.entry(int(ident))["kind"]
        if from_kind == "entry" and kinds.get(ends[0][1]) == "thema":
            raise KnowledgeError("a topic is what things are assigned to, not what is assigned")
        if to_kind == "entry" and kinds.get(to_id) == "thema" and TOPIC_RELATIONS.get(from_kind) != relation:
            allowed = ", ".join(f"{kind} {name}" for kind, name in TOPIC_RELATIONS.items())
            raise KnowledgeError(f"a topic takes {allowed}; not {from_kind} {relation}")

    def assign(self, topic: str | int, kind: str, ident: str, *, actor: str, note: str = "") -> int:
        """Assign an original (SHA-256), a claim or a case to a topic; the relation follows from the kind
        (``TOPIC_RELATIONS``). Nothing is copied: the same original, claim or case may belong to several topics
        and cases. Only an entry of kind ``thema`` takes assignments; the same assignment exists once."""
        entry = self.entry(topic)
        if entry["hidden"] or entry["kind"] != "thema":
            raise KnowledgeError(f"entry {topic} is not a topic; only a topic takes assignments")
        if kind not in TOPIC_RELATIONS:
            raise KnowledgeError(f"a topic takes {', '.join(TOPIC_RELATIONS)}, not {kind}")
        return self.link((kind, str(ident)), TOPIC_RELATIONS[kind], ("entry", str(entry["id"])), actor=actor,
                         note=note)

    def contradict(self, claim: int, other: int, *, actor: str, note: str = "") -> int:
        """Record that two claims contradict each other (once, whichever is named first). It changes no status:
        a contradiction is for people to weigh, never for the machine (ADR-005)."""
        return self.link(("claim", str(claim)), "contradicts", ("claim", str(other)), actor=actor, note=note)

    def contradictions(self, claim: int) -> list[dict]:
        """The claims recorded as contradicting ``claim``: link, the other claim, the note (hidden with either
        claim), who and when."""
        return [{"link": link["id"], "note": link["note"], "at": link["at"], "actor": link["actor"],
                 "other": int(link["to_id"] if int(link["from_id"]) == claim else link["from_id"])}
                for link in self.links("claim", str(claim)) if link["relation"] == "contradicts"]

    def topics_of(self, kind: str, ident: str) -> list[dict]:
        """The topics a thing is assigned to now: the link and the (not blocked) entry."""
        found = []
        for link in self.links(kind, str(ident)):
            if link["to_kind"] == "entry" and link["relation"] == TOPIC_RELATIONS.get(kind):
                entry = self.entry(int(link["to_id"]))
                if entry["kind"] == "thema" and not entry["hidden"]:
                    found.append({"link": link["id"], "entry": entry, "note": link["note"]})
        return found

    def topics_by_original(self) -> dict[str, list[dict]]:
        """Per original (SHA-256) the topics it is assigned to now, in one reading (for a list of documents)."""
        with self._db() as db:
            rows = db.execute(
                "SELECT l.from_id AS sha256, e.id AS id FROM links l JOIN entries e ON e.id = CAST(l.to_id AS INTEGER) "
                "WHERE l.from_kind = 'original' AND l.to_kind = 'entry' AND l.relation = 'part_of' AND e.kind = 'thema' "
                "AND l.id NOT IN (SELECT link FROM link_removals) ORDER BY e.title, e.id").fetchall()
            found: dict[str, list[dict]] = {}
            for row in rows:
                entry = self._entry_row(db, row["id"])
                if not entry["hidden"]:
                    found.setdefault(row["sha256"], []).append(entry)
        return found

    def unlink(self, link_id: int, *, reason: str, actor: str) -> None:
        """End a relationship with a note: why, who, when. The reason is free text about what the relationship
        connected. It is stored only while it could be shown (``_hide_notes``): if an end is an original that is
        deleted, blocked or not permitted now, or a blocked entry or hidden claim, the removal is recorded with
        ``DELETED`` in place of the reason, so nothing about deleted content comes back after its cleanup ran.
        The deletion lock is held from that check to the commit: a removal runs wholly before a deletion (whose
        cleanup erases its reason) or wholly after it."""
        reason = _text(reason, "reason")
        with self._db() as db:
            row = db.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no link {link_id}")
        self._sweep_ends([dict(row)])  # the current permission of every claim involved, before anything is decided
        with self._shared_lock(), self._transaction() as db:
            row = db.execute("SELECT * FROM links WHERE id = ?", (link_id,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no link {link_id}")
            # Removing a relationship changes what it connects: protected claims and blocked entries are not
            # changed this way either (C1.0e), whoever asks.
            for kind, ident in ((row["from_kind"], row["from_id"]), (row["to_kind"], row["to_id"])):
                if kind == "claim":
                    self._changeable(db, int(ident))
                elif kind == "entry" and self._block(db, "entry", int(ident)):
                    raise KnowledgeError(f"entry {ident} is blocked; its relationships cannot be changed")
            shown = [dict(row)]
            self._hide_notes(db, shown)
            if shown[0]["uncheckable"]:
                # Whether the reason may be kept is open: nothing is decided on it and nothing is discarded.
                raise KnowledgeError("the permission of a source of this relationship cannot be checked now; "
                                     "try again later")
            try:
                db.execute("INSERT INTO link_removals (link, reason, at, actor) VALUES (?, ?, ?, ?)",
                           (link_id, DELETED if shown[0].get("hidden") else reason, _now(), actor))
            except sqlite3.IntegrityError:
                raise KnowledgeError(f"link {link_id} is already removed") from None

    def links(self, kind: str, ident: str) -> list[dict]:
        """Current links from or to a thing; the note is hidden when an end is a blocked claim or entry."""
        with self._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT * FROM links WHERE ((from_kind = ? AND from_id = ?) OR (to_kind = ? AND to_id = ?)) "
                "AND id NOT IN (SELECT link FROM link_removals) ORDER BY id", (kind, ident, kind, ident))]
        self._sweep_ends(rows)
        with self._db() as db:
            self._hide_notes(db, rows)
        return self._with_present_cases(rows)

    def _sweep_ends(self, rows: list[dict]) -> None:
        """Bring the evidence of every claim at an end of these relationships up to date (``_sweep``: withdrawn
        or uncheckable permissions of its originals), and of the claims a history reference at an end is
        evidence of. ``_hide_notes`` decides on what this recorded, so it is called first, for **every** end:
        also the claim of a contradiction that is not on the page, or of an assignment that was removed."""
        claims, refs = set(), set()
        for row in rows:
            for kind, ident in ((row["from_kind"], row["from_id"]), (row["to_kind"], row["to_id"])):
                if kind == "claim" and ident.isdigit():
                    claims.add(int(ident))
                elif kind == "history_ref" and ident.isdigit():
                    refs.add(int(ident))
        if refs:
            with self._db() as db:
                claims |= {r["claim"] for ref in refs for r in db.execute(
                    "SELECT claim FROM evidence WHERE history_ref = ?", (ref,))}
        if claims:
            self._sweep(sorted(claims))

    def _ref_hidden(self, db, ref_id: int) -> str | None:
        """Why nothing about a history reference may be shown, or None: it is blocked; the evidence it is, or
        that evidence's claim, is hidden (``_hidden_evidence``: blocks, a blocked or withdrawn original of the
        Fassungen it was computed from); or one of those originals is blocked or not permitted now, also where
        the reference is no evidence of any claim. ``permission not checkable`` when the only cause is that a
        permission cannot be checked now. Call ``_sweep_ends`` first."""
        if self._block(db, "history_ref", ref_id):
            return "history reference blocked"
        row = db.execute("SELECT inputs FROM history_refs WHERE id = ?", (ref_id,)).fetchone()
        if row is None:
            return None
        causes = [self._hidden_evidence(db, dict(r))
                  for r in db.execute("SELECT * FROM evidence WHERE history_ref = ?", (ref_id,)).fetchall()]
        originals = [item["sha256"] for item in json.loads(row["inputs"])]
        if self._blocked_among(db, originals):
            causes.append("original blocked")
        outcomes = [self._permission(sha256)[0] for sha256 in originals]
        causes += ["withdrawn" for outcome in outcomes if outcome == "withdrawn"]
        causes += ["permission not checkable" for outcome in outcomes if outcome == "unavailable"]
        causes = [cause for cause in causes if cause]
        return next((cause for cause in causes if cause != "permission not checkable"), causes[0] if causes else None)

    def _case_presence(self):
        """The one rule for whether a relationship or a claim that names a case belongs to the case of that
        name that exists *now*: ``present(link=row)`` / ``present(claim=row)``. It does when the case exists,
        was not created after it, and it was made after the last deletion of a case of that name (the case
        store keeps, per deletion, the highest claim and relationship id of that moment: stored times have a
        resolution of one second, ids do not repeat). So a case that was deleted is neither shown nor counted,
        and a new case that takes its name inherits nothing."""
        from open_intelligence.cases.store import CaseStore
        store = CaseStore(self.ctx)
        created = {case["name"]: case["created_at"] for case in store.list()} if store.path.exists() else {}
        marks = store.deletions()

        def of(name: str, row, made: str, mark: str) -> bool:
            if name not in created or _moment(created[name]) > _moment(row[made]):
                return False
            return row["id"] > marks.get(name, {}).get(mark, 0)

        def present(*, link=None, claim=None) -> bool:
            if claim is not None:
                return of(claim["case_name"], claim, "created_at", "last_claim")
            return all(of(ident, link, "at", "last_link")
                       for kind, ident in ((link["from_kind"], link["from_id"]), (link["to_kind"], link["to_id"]))
                       if kind == "case")
        return present

    def _with_present_cases(self, rows: list[dict]) -> list[dict]:
        """Without relationships to a case that is not the case they were made for (``_case_presence``).
        ``retire_case`` ends them with a note when a case is deleted; this holds even if the case store changed
        without it."""
        if not any("case" in (row["from_kind"], row["to_kind"]) for row in rows):
            return rows
        present = self._case_presence()
        return [row for row in rows if present(link=row)]

    def case_marks(self) -> dict:
        """The highest claim and relationship id that exist now (``last_claim``, ``last_link``), which
        ``CaseStore.delete`` records with a deletion: whatever names the case up to these ids belonged to the
        deleted case, never to a later one of the same name."""
        with self._db() as db:
            last_claim, last_link = (db.execute(f"SELECT coalesce(max(id), 0) FROM {table}").fetchone()[0]
                                     for table in ("claims", "links"))
        return {"last_claim": last_claim, "last_link": last_link}

    def retire_case(self, name: str, *, actor: str) -> dict:
        """End every relationship of a case that is being deleted (its assignments to topics), each with the
        note ``case deleted``, and erase their notes. Returns ``ended`` (how many). The last step of
        ``CaseStore.delete``, under its exclusive deletion lock (nothing is written for the case meanwhile); it
        takes no lock itself and may be repeated: what is ended stays ended."""
        with self._transaction() as db:
            ids = [row["id"] for row in db.execute(
                "SELECT id FROM links WHERE ((from_kind = 'case' AND from_id = ?) OR (to_kind = 'case' AND to_id = ?)) "
                "AND id NOT IN (SELECT link FROM link_removals)", (name, name))]
            for link_id in ids:
                db.execute("INSERT INTO link_removals (link, reason, at, actor) VALUES (?, ?, ?, ?)",
                           (link_id, CASE_DELETED, _now(), actor))
            # the notes of these relationships were about the case that is gone
            db.execute("UPDATE links SET note = '' WHERE (from_kind = 'case' AND from_id = ?) OR "
                       "(to_kind = 'case' AND to_id = ?)", (name, name))
        return {"ended": len(ids)}

    def _forget_link_texts(self, db, kind: str, ident: str) -> None:
        """Erase the free texts of the relationships of a thing that is deleted: their notes and the reasons of
        their removals. The rows stay as tombstones (which relationship, who, when)."""
        where = "(from_kind = ? AND from_id = ?) OR (to_kind = ? AND to_id = ?)"
        ends = (kind, ident, kind, ident)
        db.execute(f"UPDATE links SET note = '' WHERE {where}", ends)
        db.execute(f"UPDATE link_removals SET reason = ? WHERE link IN (SELECT id FROM links WHERE {where})",
                   (DELETED, *ends))

    def _hide_notes(self, db, rows: list[dict]) -> None:
        """A note, and the reason of a removal, may repeat what the ends of a relationship say: they are hidden
        when an end is a blocked claim or entry, a claim whose text is hidden (also because its evidence rests
        on a withdrawn or blocked original), a history reference that is hidden (``_ref_hidden``), or an
        original that may not be shown here now (``ScopeContext.show_state``: blocks here and in the public
        area, and every copy's source rules); such an original is then not named (its ``from_id`` or ``to_id`` is
        None). The rule of ``quotes_from`` (C1.2): the current permissions are established first (``_sweep_ends``,
        by the caller, outside ``db``), then nothing hidden is given out."""
        states: dict[str, str] = {}
        open_ = "permission not checkable"
        for row in rows:
            causes, unnamed = [], []
            for side, k, i in (("from_id", row["from_kind"], row["from_id"]), ("to_id", row["to_kind"], row["to_id"])):
                if k in ("claim", "entry") and i.isdigit():
                    causes.append(self._block(db, k, int(i)))
                    if k == "claim":
                        derived = self._derived_hidden(db, int(i))
                        causes.append(open_ if derived and "not checkable" in derived else derived)
                elif k == "history_ref" and i.isdigit():
                    causes.append(self._ref_hidden(db, int(i)))
                elif k == "original":  # the full check of every reader, not only the blocks
                    if i not in states:
                        states[i] = self.ctx.show_state(i, READ_OPERATIONS, authority=self.authority)
                    causes.append({"ok": None, "unavailable": open_}.get(states[i], states[i]))
                    if states[i] != "ok":
                        unnamed.append(side)
            causes = [cause for cause in causes if cause]
            # ``uncheckable``: hidden only because a permission cannot be checked now (it may be shown again);
            # anything else (a block, a withdrawn or deleted original) stays until a person changes it.
            row["hidden"] = bool(causes)
            row["uncheckable"] = bool(causes) and all(cause == open_ for cause in causes)
            if causes:
                for name in ("note", "reason"):
                    if name in row:
                        row[name] = None
            # an original that may not be shown is not named either, not even by its SHA-256 (owner decision 6 of
            # 18.12.2026, #207 Paket 8): the relationship keeps its number, kinds and relation
            for side in unnamed:
                row[side] = None

    def entry_view(self, ref: str | int) -> dict:
        """An entry with its claims (and their status), the cases they come from and the contradictions
        between them; competing claims stand side by side. Blocked claims are listed without text."""
        entry = self.entry(ref)
        claim_ids, cases, originals, assignments = [], set(), [], []
        for link in self.links("entry", str(entry["id"])):
            other = (link["from_kind"], link["from_id"]) if link["to_kind"] == "entry" else (link["to_kind"], link["to_id"])
            assignments.append({"link": link["id"], "kind": other[0], "ident": other[1], "relation": link["relation"],
                                "note": link["note"], "at": link["at"], "actor": link["actor"]})
            if other[0] == "claim":
                claim_ids.append(int(other[1]))
            elif other[0] == "case":
                cases.add(other[1])
            elif other[0] == "original" and other[1] is not None and other[1] not in originals:
                originals.append(other[1])     # one that may not be shown now is unnamed (``_hide_notes``): left out
        claims = []
        for claim_id in dict.fromkeys(claim_ids):
            claim = self.claim(claim_id)
            # The case a claim names counts (and is linked) only while it is the case the claim was made for
            # (``_claim_row``: a claim of a deleted case has no case any more).
            claim["case_present"] = bool(claim["case_name"])
            if claim["case_present"]:
                cases.add(claim["case_name"])
            claims.append({**claim, "status": self.status(claim_id)})
        contradictions, noted = [], []
        for claim_id in claim_ids:
            for link in self.links("claim", str(claim_id)):
                if link["relation"] != "contradicts":
                    continue
                pair = sorted((int(link["from_id"]), int(link["to_id"])))
                if pair not in contradictions:
                    contradictions.append(pair)
                    noted.append({"link": link["id"], "claims": pair, "note": link["note"], "at": link["at"],
                                  "actor": link["actor"], "hidden": link["hidden"]})   # an end is hidden
        # ``originals`` are SHA-256 as assigned: whoever shows them asks the library's gate for each.
        # ``case_names`` of the claims count as cases of the entry while that case is present; ``removed``: the notes of
        # removed assignments (reason, who, when), without their own notes.
        with self._db() as db:
            removed = [dict(r) for r in db.execute(
                "SELECT l.id AS link, CASE WHEN l.to_kind = 'entry' AND l.to_id = ? THEN l.from_kind ELSE l.to_kind END "
                "AS kind, r.reason AS reason, r.at AS at, r.actor AS actor, l.from_kind AS from_kind, "
                "l.from_id AS from_id, l.to_kind AS to_kind, l.to_id AS to_id FROM links l JOIN link_removals r "
                "ON r.link = l.id WHERE (l.to_kind = 'entry' AND l.to_id = ?) OR (l.from_kind = 'entry' AND l.from_id = ?) "
                "ORDER BY r.at, l.id", (str(entry["id"]),) * 3)]
        # a reason is free text about what was removed: hidden by the same rule as a note, on the current
        # permissions of what was removed (it is no longer among the claims read above)
        self._sweep_ends(removed)
        with self._db() as db:
            self._hide_notes(db, removed)
        removed = [{k: v for k, v in r.items() if k not in ("from_kind", "from_id", "to_kind", "to_id")}
                   for r in removed]
        return {"entry": entry, "claims": claims, "cases": sorted(cases), "contradictions": contradictions,
                "contradiction_links": noted, "originals": originals, "assignments": assignments,
                "removed": removed}

    @staticmethod
    def entry_counts(view: dict) -> dict:
        """What a list of entries counts of one ``entry_view``: only what may be shown now (Paket 13, wert-listen-2).
        A claim counts if it is neither blocked nor deleted and its text is not hidden; ``disputed`` among those; a
        contradiction if neither of its claims is hidden (in the entry or not); a case if it is assigned to the entry
        or is the case of a claim that counts. Originals are counted by whoever shows them, through the library's
        gate. Nothing here names or counts what is hidden."""
        shown = [c for c in view["claims"] if not (c["hidden"] or c["text_hidden"] or c["text"] is None)]
        cases = {a["ident"] for a in view["assignments"] if a["kind"] == "case"}
        cases |= {c["case_name"] for c in shown if c["case_present"]}
        return {"claims": len(shown), "cases": len(cases),
                "contradictions": sum(1 for link in view["contradiction_links"] if not link["hidden"]),
                "disputed": sum(1 for c in shown if c["status"]["support"] == "disputed")}

    # -- blocking and deletion ------------------------------------------------------------------

    def _erase_wording(self, db, context) -> int:
        """Erase the deleted wordings of a running erasure (``knowledge/erasure.py``) from every wording column of
        the database (``data/content_contract.py``), inside JSON strings and keys. A historical row changes only
        through an erasure record with its table's hash rule: an article version whose body changes gets a new
        SHA-256, a passage whose text changes a new text hash and its neighbours new context hashes, so approvals
        and passage reviews no longer hold and nothing is exported as approved before a person looks at it
        again. The wordings come from the context, never from a caller. Returns the number of changed rows."""
        return context.apply(db, _now())

    def _forget(self, db, evidence_ids: list[int]) -> None:
        """Remove the content of these pieces of evidence and of every review note that may quote them. Their
        quotes elsewhere in the database are erased by the running erasure (``_erase_wording``)."""
        for evidence_id in evidence_ids:
            row = db.execute("SELECT * FROM evidence WHERE id = ?", (evidence_id,)).fetchone()
            db.execute("UPDATE evidence SET quote = '' WHERE id = ?", (evidence_id,))
            if row["history_ref"]:
                db.execute("UPDATE history_refs SET snapshot = 'null' WHERE id = ?", (row["history_ref"],))
            for state in db.execute("SELECT id, evidence FROM evidence_states WHERE claim = ?", (row["claim"],)).fetchall():
                if evidence_id in json.loads(state["evidence"]):
                    db.execute("UPDATE assessments SET note = ? WHERE state = ?", (DELETED, state["id"]))

    def _delete_claim(self, db, claim: int, reason: str, actor: str) -> None:
        """Delete a claim's content (text, source reference, review notes, link notes); its wording elsewhere is
        erased by the running erasure. A tombstone with the ground code stays."""
        if self._block(db, "claim", claim) != "deleted":
            db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) VALUES (?, ?, ?, ?, ?, ?)",
                       ("claim", claim, "deleted", reason, _now(), actor))
        self._forget(db, [r["id"] for r in db.execute("SELECT id FROM evidence WHERE claim = ?", (claim,))])
        db.execute("UPDATE claims SET text = '', attribution = NULL WHERE id = ?", (claim,))
        db.execute("UPDATE assessments SET note = ? WHERE claim = ?", (DELETED, claim))
        db.execute("UPDATE text_releases SET note = ? WHERE claim = ?", (DELETED, claim))
        # what was written about the claim when it was shared goes with it; the share itself stays as a record
        db.execute("UPDATE shares SET purpose = ? WHERE claim = ?", (DELETED, claim))
        db.execute("UPDATE shares SET revoked_reason = ? WHERE claim = ? AND revoked_reason IS NOT NULL",
                   (DELETED, claim))
        db.execute("UPDATE claim_bases SET ended_reason = ? WHERE claim = ? AND ended_reason IS NOT NULL",
                   (DELETED, claim))
        db.execute("UPDATE basis_releases SET reason = ? WHERE claim = ?", (DELETED, claim))
        self._forget_link_texts(db, "claim", str(claim))

    def block(self, kind: str, target: int, *, reason: str, actor: str, delete: bool = False,
              original: str | None = None) -> dict:
        """Block (or delete) a claim, a piece of evidence, a text version, a history reference or an
        entry for a stated reason. Blocked content is shown nowhere and evidence resting on it is no
        longer active, so affected claims get a new evidence state and must be reviewed again. A
        deletion also removes the content (texts, quotes, snapshots, review notes that may quote it)
        and erases its wording everywhere in the database through erasure records (K2); the block row stays
        as a tombstone with a ground code (``REASONS``), never free text.

        A deletion runs under the exclusive deletion lock of the store. Within the deletion of an original
        (``original``: its SHA-256) that lock is held already and the erasure is bound to the deletion's journal
        entry. A deletion by a person (CLI, Redaktion) takes the lock here and writes a new deletion identifier
        first, so every output and model run that began before it is refused (as after a deletion of an
        original); a caller that holds the lock only shared is refused (the lock cannot be raised).

        Limit: the deletion is logical plus ``secure_delete`` in this database file. Copies outside it
        (backups, Time Machine, a crashed transaction's journal, file-system or SSD remnants) are not
        reached; complete physical deletion belongs to the later security work (docs/plan.md)."""
        if kind not in BLOCK_TARGETS:
            raise KnowledgeError(f"kind must be one of {', '.join(BLOCK_TARGETS)}")
        if reason not in REASONS:
            raise KnowledgeError(f"reason must be one of {', '.join(REASONS)} (a code, never content)")
        if delete and original is None:            # a deletion of a knowledge object (by a person, or a prune)
            if scopes.holds_deletion_lock(self.ctx.root, exclusive=True):
                return self._delete_object(kind, target, reason, actor)
            if scopes.holds_deletion_lock(self.ctx.root):
                raise KnowledgeError("a deletion cannot run while this thread holds the deletion lock shared")
            with deletion_lock(self.ctx.root, exclusive=True):
                return self._delete_object(kind, target, reason, actor)
        if delete and not scopes.holds_deletion_lock(self.ctx.root, exclusive=True):
            raise KnowledgeError("the deletion of an original erases only under its exclusive deletion lock")
        return self._block_now(kind, target, reason, actor, delete, original)

    def _delete_object(self, kind: str, target: int, reason: str, actor: str) -> dict:
        """A deletion of a knowledge object, under the exclusive deletion lock (P3-R1 of check point 3): on every
        path, also when the caller holds the lock already, a new deletion identifier is written before anything
        is deleted, so every output and model run that began before it is refused. It never runs while a
        deletion of an original is open (that one's journal entry names the identifier it wrote). What an
        earlier one left unfinished is finished first (``finish_deletions``)."""
        if scopes.deletions_open(self.ctx.root):
            raise KnowledgeError("a deletion of an original is not finished; finish it first "
                                 "('originals purge-derived --confirm')")
        # The claim index is not checked entry by entry here (that reads every entry, review of 90a5263): this
        # deletion removes it after its commit (``_block_rows``), and if it fails, it removes it here. So a leftover of
        # an earlier deletion goes with every later deletion, whatever it meets; the index is built again when needed.
        self.finish_deletions(index=False)
        scopes.renew_deletion_identity(self.ctx.root)
        sqlite_busy.deletion_started()    # from here on this deletion has changed something (4.11): never „nichts“
        try:
            result = self._block_now(kind, target, reason, actor, True, None)
            sqlite_busy.deletion_finished()   # every step done, also what earlier deletions left (only records)
            return result
        except Exception:
            self.ctx.claim_index().clear()
            raise

    def unfinished_deletions(self, *, index: bool = True) -> list[str]:
        """What a block or a deletion committed in this database left unfinished outside it (a deletion of a
        knowledge object has no journal entry, D1): an erasure of a proof of a model run not finished, a text file
        that only deleted text versions name, a claim index that holds an entry the store would not index now.

        The claim index holds, by its invariant, only claims that are usable now, each with its current text (the
        set ``rebuild_claim_index`` writes). An entry of a deleted, blocked or otherwise unusable claim, or with
        another text (an erasure), is a leftover; so is an index that cannot be read as one (P3 review, both
        cases). Readers are fail-closed anyway: the own scope rebuilds an index that is not current, and every
        hit is checked by ``usable_claims``. ``index=False``: without the claim index (for a caller that removes it
        anyway)."""
        if not self.path.is_file():
            return []
        found, indexed = [], None
        if index:
            try:
                indexed = self.ctx.claim_index().texts()
            except (sqlite3.DatabaseError, ValueError, OSError):
                found.append("the claim index cannot be read (damaged, or not a claim index of this version)")
        with self._db() as db, blocks.reading(db) as read:     # one state; the public area opened once (wert-listen-10)
            planned = [r[0] for r in db.execute("SELECT run FROM erasure_orders WHERE state = 'planned'")]
            needed = {r["sha256"] for r in db.execute("SELECT id, sha256 FROM text_versions").fetchall()
                      if self._block(read, "text_version", r["id"]) != "deleted"}
        found += [f"the erasure of the proof of run {run} is not finished" for run in planned]
        if self.texts.is_dir():
            found += [f"text file {p.name} belongs only to deleted text versions" for p in sorted(self.texts.iterdir())
                      if p.suffix == ".txt" and p.stem not in needed]
        if indexed:
            # Every entry, always: an equal fingerprint does not show that the index is current, because the
            # usability of a claim also depends on what this database does not hold (a source's rules, a block of
            # the public area, the state of a share a claim rests on; ``claim_fingerprint``). The check is the one
            # ``usable_claims`` makes for a search hit, for the claims of the index only (review of 90a5263). Its
            # cost grows with the index like a rebuild; only ``knowledge verify`` and ``purge-derived`` pay it.
            indexable = {c["id"]: c["text"] for c in self.usable_claims(sorted(indexed))}
            behind = sorted(c for c, text in indexed.items() if indexable.get(c) != text)
            if behind:
                found.append(f"the claim index still holds a text that is not indexed now ({len(behind)} "
                             "claim(s): deleted, blocked, not usable or erased)")
        return found

    def finish_deletions(self, *, index: bool = True) -> list[str]:
        """Finish what ``unfinished_deletions`` reports, from the database alone (every step is repeatable): the
        planned erasures of proofs, the text files without a non-deleted text version, a claim index holding a
        deleted claim (removed; built again when needed). Only under the exclusive deletion lock. Returns what was
        found unfinished."""
        if not scopes.holds_deletion_lock(self.ctx.root, exclusive=True):
            raise KnowledgeError("unfinished deletions are finished only under the exclusive deletion lock")
        found = self.unfinished_deletions(index=index)
        if not self.path.is_file():
            return found
        self.complete_run_proofs()
        self._remove_unneeded_texts()
        if any("claim index" in item for item in found):
            self.ctx.claim_index().clear()
        return found

    def _block_now(self, kind: str, target: int, reason: str, actor: str, delete: bool,
                   original: str | None) -> dict:
        if delete:          # an erasure of a proof left unfinished by an earlier run is finished first
            self.complete_run_proofs()
        result = self._block_rows(kind, target, reason, actor, delete, original)
        if delete:          # steps 3 to 5 of the orders this deletion stored (#192 6.4, 6.5)
            self.complete_run_proofs()
        return result

    def complete_run_proofs(self) -> list[str]:
        """Finish every planned erasure of a proof of a model run of this scope (``erasure.complete_run_proofs``):
        only under the exclusive deletion lock. Returns what was found damaged (reported, no proof any more)."""
        if not scopes.holds_deletion_lock(self.ctx.root, exclusive=True):
            raise KnowledgeError("the erasure of proofs of model runs runs only under the exclusive deletion lock")
        if not self.path.is_file():
            return []
        with self._db() as db:
            # Its file steps (an erased proof renamed into place, an intermediate file removed) come before and
            # after its transactions and are not recorded one by one: a busy database in it leaves the result
            # uncertain (``data.sqlite_busy.unclear``, 4.11; it only records and raises the error as it is).
            with sqlite_busy.unclear():
                found = erasure.complete_run_proofs(db, self.ctx.directory, _now())
            left = [r[0] for r in db.execute("SELECT run FROM erasure_orders WHERE state = 'planned'")]
        if left:      # the step is proven only when no erasure of a proof is under way any more
            raise KnowledgeError(f"the erasure of the proof of run {left[0]} is not finished")
        return found

    def _block_rows(self, kind: str, target: int, reason: str, actor: str, delete: bool,
                    original: str | None) -> dict:
        table = {"claim": "claims", "evidence": "evidence", "text_version": "text_versions",
                 "history_ref": "history_refs", "entry": "entries"}[kind]
        with self._transaction() as db:
            row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (target,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no {kind} {target}")
            if self._block(db, kind, target) == "deleted":
                raise KnowledgeError(f"{kind} {target} is already deleted")
            # the originals the block reaches as whole documents, read before anything is deleted (#207, Paket 6,
            # r3-wege-5); what the block says of them is read after the commit (``_ways``)
            originals = blocks.rests_on(db, kind, target) if kind in blocks.RESTING else set()
            column = {"evidence": "id", "text_version": "text_version", "history_ref": "history_ref",
                      "claim": "claim"}.get(kind)
            evidence = [r["id"] for r in db.execute(f"SELECT id FROM evidence WHERE {column} = ?", (target,))] \
                if column else []
            affected = sorted({r["claim"] for r in db.execute(
                f"SELECT claim FROM evidence WHERE id IN ({','.join('?' * len(evidence))})", evidence)}) \
                if evidence and kind != "claim" else []
            if delete:
                with erasure.erasing(db, root=self.ctx.root, scope=self.ctx.scope, kind=kind, target=target,
                                     reason=reason, actor=actor, at=_now(), original=original) as running:
                    self._forget(db, evidence)
                    if kind == "claim":
                        self._delete_claim(db, target, reason, actor)
                    # A verbatim claim is the system's source reference and quote and nothing else: when the
                    # evidence it rests on is deleted, it is deleted too (with the document title in its reference).
                    for claim in affected:
                        verbatim = db.execute("SELECT 1 FROM claims WHERE id = ? AND rendering = 'woertlich' AND "
                                              "attribution IS NOT NULL", (claim,)).fetchone()
                        if verbatim:
                            self._delete_claim(db, claim, reason, actor)
                    if kind == "entry":
                        db.execute("UPDATE entries SET title = '' WHERE id = ?", (target,))
                    if kind in ("entry", "history_ref"):  # what was noted at its relationships was about it
                        self._forget_link_texts(db, kind, str(target))
                    self._erase_wording(db, running)
                    # the same wordings in the other databases of this scope, committed before this one (K2)
                    running.erase_elsewhere(self.ctx)
                    # and in the proofs of model runs: intermediate files written, orders stored with this commit
                    erasure._plan_run_proofs(running, db, self.ctx.directory, _now())
            else:
                db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (kind, target, "blocked", reason, _now(), actor))
            for claim in affected:
                self._new_state(db, claim, f"{kind} {target} {'deleted' if delete else 'blocked'}")
        # The claim index is derived from the texts of usable claims: after a block or a deletion it is removed
        # and built again from what is usable then, so nothing blocked or deleted stays findable in it.
        self.ctx.claim_index().clear()
        if kind == "text_version" and delete:
            path = self._text_path(row["sha256"])
            if not self._text_users(row["sha256"], target) and path.is_file() and not path.is_symlink():
                path.unlink()
                sqlite_busy.changed(erasure=True)    # the text file is gone: a step of the deletion (4.11)
                _fsync_directory(path.parent)
        result = {"kind": kind, "id": target, "mode": "deleted" if delete else "blocked", "claims": affected,
                  "ways": self._ways(kind, reason, originals)}
        if kind == "text_version" and delete:
            unfinished, converted, cleaned = self._remove_derived_of(row["original_sha256"], swept=original is None)
            if unfinished:
                result["unfinished"] = unfinished
            if converted:
                result["document_index_converted"] = converted
            if cleaned:
                result["document_index_cleaned"] = cleaned
        return result

    def _remove_derived_of(self, original: str, *, swept: bool) -> tuple[list[str], list[str], list[str]]:
        """After the commit of the deletion of a text version of ``original`` (Paket 11 of #207): what was derived
        from its text goes at once. Its rows in this scope's document index; for a deletion in the public area also
        in the document index of every workspace (with or without a knowledge database there) and the workspace's
        own text files of it (owner decision 3 of 19.12.2026). With ``swept`` (a deletion by a person, not a step of
        the deletion of an original, which does it itself) also every ended staging of outputs (decision 6). Nothing
        raises here: the deletion is committed. What failed is returned (numbers and scope labels only), stays
        visible in ``knowledge verify`` and is finished by ``originals purge-derived --confirm``. Returns what is
        unfinished and the scopes whose document index was converted, and cleaned of the keys of earlier removals,
        once on the way."""
        unfinished, converted, cleaned, contexts = [], [], [], [self.ctx]
        if not self.ctx.is_private:
            try:
                workspaces, invalid = scopes.WorkspaceRegistry(self.ctx.root).list()
            except Exception as error:  # noqa: BLE001 - reported: the workspaces were not reached
                workspaces, invalid = [], []
                unfinished.append(f"the workspaces cannot be listed ({type(error).__name__}); their document "
                                  "indexes still hold the deleted text")
            unfinished += [f"workspaces/{name[:40]}: not a valid workspace; its document index was not checked"
                           for name in invalid]
            for workspace in workspaces:
                try:
                    contexts.append(scopes.ScopeContext.workspace(self.ctx.root, workspace.workspace_id,
                                                                  rules=self.ctx.rules,
                                                                  public_providers=self.ctx.public_providers))
                except Exception as error:  # noqa: BLE001 - reported, never skipped quietly
                    unfinished.append(f"workspace {workspace.label}: cannot be opened ({type(error).__name__}); "
                                      "its document index still holds the deleted text")
        for ctx in contexts:
            try:
                done = erasure.remove_deleted(ctx, self.authority, index_originals=[original],
                                              text_originals=[original] if ctx is not self.ctx else [])
            except Exception as error:  # noqa: BLE001 - after the commit: reported, finished later
                unfinished.append(f"{ctx.label}: the deleted text is not yet removed from its document index or "
                                  f"text files ({type(error).__name__})")
                continue
            if done["converted"]:
                converted.append(ctx.label)
            if done["cleaned"]:
                cleaned.append(ctx.label)
        if swept:
            from open_intelligence.data import output
            try:
                left = output.remove_for_deletion(self.ctx.root)
                if left.running:
                    unfinished.append(f"{len(left.running)} output(s) running since before this deletion; their "
                                      "release is refused, and their staging goes when they end")
                if left.left:
                    unfinished.append(f"{len(left.left)} part(s) of ended outputs' staging could not be removed")
            except Exception as error:  # noqa: BLE001 - reported
                unfinished.append(f"the staging of outputs could not be swept ({type(error).__name__})")
        return unfinished, converted, cleaned

    def texts_deleted_in_public(self, originals) -> list[str]:
        """For a workspace: the names of its own text files of these originals (whose text version the public area
        deleted) that are still there. A file that a text version of another original also names stays while that
        one is not deleted here (the same text, gained from another document)."""
        return [path.name for path in self._texts_of(originals) if path.is_file() or path.is_symlink()]

    def _texts_of(self, originals) -> list[Path]:
        wanted = sorted(set(originals))
        if not wanted or not self.path.is_file() or not self.ctx.is_private:
            return []
        if self.texts.is_symlink():
            raise KnowledgeError("the folder of text versions is a symbolic link")
        with self._db() as db, blocks.reading(db) as read:
            shas = set()
            for at in range(0, len(wanted), blocks.PORTION):
                part = wanted[at:at + blocks.PORTION]
                shas |= {r[0] for r in db.execute(f"SELECT sha256 FROM text_versions WHERE original_sha256 IN "
                                                  f"({','.join('?' * len(part))})", part)}
            # A text version of another original keeps the file only while its text is not deleted for this
            # workspace: not deleted here, and its original's text version not deleted in the public area either (a
            # twin of an original the public area deleted earlier holds nothing; finding of the review of part B).
            gone = set(wanted) | (blocks.deleted_in(self.ctx.root) if shas else set())
            kept = set()
            for sha in shas:
                others = db.execute("SELECT id, original_sha256 FROM text_versions WHERE sha256 = ?", (sha,)).fetchall()
                if any(o["original_sha256"] not in gone and self._own_block(read, "text_version", o["id"]) != "deleted"
                       for o in others):
                    kept.add(sha)
        return [self._text_path(sha) for sha in sorted(shas - kept)]

    def remove_texts_deleted_in_public(self, originals) -> list[str]:
        """Remove what ``texts_deleted_in_public`` lists, under the write lock of this database (no text version is
        written meanwhile) and the exclusive deletion lock; the folder is synchronised. Returns the names removed."""
        if not scopes.holds_deletion_lock(self.ctx.root, exclusive=True):
            raise KnowledgeError("text files are removed for a deletion only under the exclusive deletion lock")
        if not self.path.is_file() or not self.ctx.is_private:
            return []
        removed = []
        with self._transaction():
            for path in self._texts_of(originals):
                if path.is_file() or path.is_symlink():
                    path.unlink()
                    sqlite_busy.changed(erasure=True)
                    removed.append(path.name)
        if removed:
            _fsync_directory(self.texts)
        return removed

    def _ways(self, kind: str, reason: str, originals: set[str]) -> dict:
        """What a block of ``kind`` for ``reason`` resting on ``originals`` reaches, said from the gates the outputs
        ask, read after the block is committed (#207, Paket 6, r3-wege-5): the whole document is barred
        (``blocks.passing_on_barred``: this block, an earlier one, or one of the public area a workspace reads) or a
        text version of it is blocked (``ScopeContext.blocked_among``), here or in the public area. Block data
        that cannot be read now refuses the outputs (fail closed); the block stands, and its answer says that
        these ways cannot be told (``unread``) instead of failing after the commit."""
        if kind not in blocks.RESTING or not originals:
            return blocks.ways(kind, reason, on_documents=False)
        try:
            barred = set(blocks.passing_on_barred(self.ctx, originals))
            text_blocked = set(self.ctx.blocked_among(originals))
        except StoreError:
            return blocks.ways(kind, reason, on_documents=True, unread=True)
        return blocks.ways(kind, reason, on_documents=True, barred=originals <= barred | text_blocked,
                           text_blocked=originals <= text_blocked)

    def _remove_unneeded_texts(self, *, temporaries: bool = False) -> list[str]:
        """Remove every text file that no **non-deleted** text version names (B-02, ADR-080 section 1): left by a
        process that stopped before its commit, or by a deletion that stopped between the commit of its block
        and the removal of the file. A file several text versions share stays while one of them is not deleted.
        With ``temporaries`` (only under the exclusive deletion lock, when no text version can be written),
        also the temporary files of writes that ended (``.tmp-*``). The directory is synchronised after a
        removal; a file that cannot be removed raises, so the deletion stays pending. Returns the names removed."""
        if not self.texts.is_dir():
            return []
        if self.texts.is_symlink():
            raise KnowledgeError("the folder of text versions is a symbolic link")
        removed = []
        with self._transaction() as db:  # under the write lock, so no text version is being written meanwhile
            with blocks.reading(db) as read:            # the public area opened once (wert-listen-10)
                needed = {r["sha256"] for r in db.execute("SELECT id, sha256 FROM text_versions").fetchall()
                          if self._block(read, "text_version", r["id"]) != "deleted"}
            for path in sorted(self.texts.iterdir()):
                stale_text = path.suffix == ".txt" and path.stem not in needed
                stale_temp = temporaries and path.name.startswith(".tmp-")
                if (stale_text or stale_temp) and (path.is_file() or path.is_symlink()):
                    path.unlink()
                    if stale_text:                       # a text file is gone: a step of a deletion (4.11)
                        sqlite_busy.changed(erasure=True)
                    removed.append(path.name)
        # Always, also when nothing was left to remove: a removal of an earlier run whose synchronisation failed
        # is made durable now, before this step counts (R3 of check point 2).
        _fsync_directory(self.texts)
        return removed

    def _text_users(self, sha: str, except_id: int) -> list[int]:
        """The other text versions that keep the text file ``sha``: those not deleted here and, in a workspace,
        whose original's text version the public area has not deleted (its text is deleted for the workspace,
        owner decision 3 of 19.12.2026; finding of the review of part B). Block data that cannot be read raises."""
        with self._db() as db:
            rows = db.execute("SELECT id FROM text_versions WHERE sha256 = ? AND id != ?", (sha, except_id)).fetchall()
            users = [r["id"] for r in rows if self._block(db, "text_version", r["id"]) != "deleted"]
            public = blocks.deleted_in(self.ctx.root) if users and self.ctx.is_private else set()
            if not public:
                return users
            return [user for user in users if db.execute("SELECT original_sha256 FROM text_versions WHERE id = ?",
                                                         (user,)).fetchone()[0] not in public]

    def prune(self, *, actor: str, apply: bool = False, original: str | None = None,
              withdrawn: bool = False, temporaries: bool = False) -> list[dict]:
        """Text versions and history references resting on an original that is gone from this scope or
        may no longer be read or kept (ADR-040). Reading already withdraws the evidence; with
        ``apply`` the derived content (text files, snapshots, quotes) is deleted as well. ``original``
        (a SHA-256) limits this to what rests on that one original, as after its deletion; ``withdrawn`` says
        that it is withdrawn here whatever another copy permits (the caller decided that no permitted copy
        backs it in this scope, ``acquisition/deletion.py``)."""
        cache: dict = {}
        found = []
        # wert-listen-10: the cleanup of one original asks only about its own text versions (by the index on
        # ``original_sha256``) and the history references that name it; every question in one reading, so the
        # public area is opened once, not once per row.
        with self._db() as db, blocks.reading(db) as read:
            if original is None:
                version_rows = db.execute("SELECT * FROM text_versions ORDER BY id").fetchall()
                ref_rows = db.execute("SELECT * FROM history_refs ORDER BY id").fetchall()
            else:
                version_rows = db.execute("SELECT * FROM text_versions WHERE original_sha256 = ? ORDER BY id",
                                          (original,)).fetchall()
                ref_rows = [r for r in db.execute("SELECT * FROM history_refs ORDER BY id").fetchall()
                            if any(i["sha256"] == original for i in json.loads(r["inputs"]))]
            versions = [dict(r) for r in version_rows if self._block(read, "text_version", r["id"]) != "deleted"]
            refs = [dict(r) for r in ref_rows if self._block(read, "history_ref", r["id"]) != "deleted"]
        def permission(sha):
            if withdrawn and sha == original:
                return "withdrawn", "the original was deleted here and no permitted copy backs it"
            return self._permission(sha, cache)
        for version in versions:
            outcome, detail = permission(version["original_sha256"])
            if outcome == "withdrawn":
                found.append({"kind": "text_version", "id": version["id"], "original": version["original_sha256"],
                              "reason": detail})
        for ref in refs:
            for item in json.loads(ref["inputs"]):
                if original is not None and item["sha256"] != original:
                    continue
                outcome, detail = permission(item["sha256"])
                if outcome == "withdrawn":
                    found.append({"kind": "history_ref", "id": ref["id"], "original": item["sha256"], "reason": detail})
                    break
        if apply:
            # a text extraction that failed is about its original and goes with it (also on a repeated run)
            self._forget_text_failures(original, original is not None and withdrawn)
            self._remove_unneeded_texts(temporaries=temporaries)
            if original is not None and withdrawn:
                # A note of a relationship of this original (its assignment to a topic, C1.3) is about it and
                # may repeat it: it goes with the original. The relationship row stays, naming only the SHA-256.
                with self._transaction() as db:
                    self._forget_link_texts(db, "original", original)
                    # Indirectly: a claim whose evidence rests on this original may be described by the notes
                    # and removal reasons of its own relationships; they go as well.
                    versions = [i["id"] for i in found if i["kind"] == "text_version"]
                    refs = [i["id"] for i in found if i["kind"] == "history_ref"]
                    marks = lambda ids: ",".join("?" * len(ids)) or "NULL"  # noqa: E731
                    for row in db.execute(
                            f"SELECT DISTINCT claim FROM evidence WHERE text_version IN ({marks(versions)}) "
                            f"OR history_ref IN ({marks(refs)})", (*versions, *refs)).fetchall():
                        self._forget_link_texts(db, "claim", str(row["claim"]))
                    for ref in refs:  # and the relationships of a Verlauf finding computed from it
                        self._forget_link_texts(db, "history_ref", str(ref))
            for item in found:
                self.block(item["kind"], item["id"], actor=actor, delete=True,
                           reason="source_withdrawn" if ("no longer stored" in item["reason"]
                                                         or "deleted" in item["reason"]) else "terms_changed",
                           original=original if (original is not None and withdrawn) else None)
        return found

    # -- reading a claim in full ----------------------------------------------------------------

    def evidence(self, claim: int) -> list[dict]:
        """All evidence of a claim, oldest first: whether it is active, its last check, and its quote
        only while nothing hides it."""
        self._sweep([claim])
        with self._db() as db:
            self._claim_row(db, claim)
            active = set(self._active(db, claim))
            rows = [dict(r) for r in db.execute("SELECT * FROM evidence WHERE claim = ? ORDER BY id", (claim,))]
            for row in rows:
                row["active"] = row["id"] in active
                row["hidden"] = self._hidden_evidence(db, row)
                invalid = db.execute("SELECT cause, detail FROM invalidations WHERE evidence = ?", (row["id"],)).fetchone()
                row["invalidated"] = dict(invalid) if invalid else None
                last = db.execute("SELECT method, result, detail, at FROM verifications WHERE evidence = ? "
                                  "ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()
                row["last_check"] = dict(last) if last else None
                if row["hidden"]:
                    row["quote"] = None
                    # what a check or a withdrawal found may name the place, the Vorschrift or the original
                    # (owner decision 6); the result and the cause stay, as codes
                    for check in (row["invalidated"], row["last_check"]):
                        if check is not None:
                            check["detail"] = None
        return rows

    def text_notices(self, claim: int) -> list[dict]:
        """One notice for every active quote of a claim that rests on a text version marked as possibly
        incomplete (finding B-21: the parser reported something while the text was gained, or its messages were
        not read whole). A notice is no obstacle: such a text may be used, and the claim stays as usable as it
        is. It is there so that whoever judges, approves or passes on an analysis that rests on the text knows
        it; nothing here confirms a source as completely checked. A text version without a message and one
        without a record give no notice, and neither is a statement that the text is complete.

        ``problem`` is the English wording (command line, manifest), ``note`` the German one; ``diagnostics``
        the counts by class and whether they are whole, never anything the parser wrote."""
        found = []
        row = None
        for item in self.evidence(claim):
            if item["kind"] != "quote" or not item["active"] or item["hidden"]:
                continue
            version = self.text_version(item["text_version"])
            state = texts.diagnostics_of(version)
            if not state["possibly_incomplete"]:
                continue
            row = row or self.claim(claim)
            lines = (f"{'at least ' if state['at_least'] else ''}{state['total']} diagnostic line(s)"
                     if state["total"] else "its messages were not read whole")
            found.append({
                "code": "text_possibly_incomplete", "claim": claim, "claim_uid": row["uid"],
                "evidence": item["id"], "evidence_uid": item["uid"], "text_version": version["id"],
                "text_version_uid": version["uid"], "original_sha256": version["original_sha256"],
                "diagnostics": {**{name: state[name] for name in texts.DIAGNOSTIC_COUNTS},
                                "complete": not state["at_least"]},
                "problem": f"claim A{claim}: the text of text version T{version['id']} may be incomplete (pdftotext "
                           f"reported {lines} while reading the PDF; how much is missing cannot be told)",
                "note": f"A{claim} stützt sich auf Textfassung T{version['id']}: {texts.diagnostics_note(version)}"})
        return found

    def evidence_view(self, claim: int, *, context_chars: int = 600) -> list[dict]:
        """What a reviewer needs beside a claim, for every piece of its evidence (C1.0d): the document's
        name, the page, the passage with its context from the stored text version, and the stored original
        to open (retrieval id, content type, page); for a history finding the words that changed. Nothing
        is shown that the evidence's own rules hide."""
        row = self.claim(claim)
        found = []
        places = self.places_hidden(claim)
        for item in self.evidence(claim):
            entry = dict(item)
            if item["id"] in places:
                # The quote of another claim at the place of a hidden one is not shown either (#207, Paket 2d).
                entry.update(hidden=places[item["id"]], quote=None)
            elif item["kind"] == "quote" and item["quote"] is not None and not item["hidden"]:
                version = self.text_version(item["text_version"])
                entry["version"] = version
                try:
                    entry["title"] = self._source_label(version["original_sha256"], version["pointer"],
                                                        row["case_name"])
                    _, retrieval = source_text.find_by_sha(self.ctx, self.authority, version["original_sha256"])
                    entry["original"] = {"retrieval_id": retrieval.retrieval_id,
                                         "content_type": retrieval.content_type or "", "page": item["page"]}
                except (source_text.OriginalError, StoreError, KnowledgeError) as error:
                    entry["original_error"] = str(error)
                if item["quote_status"] == "verified":
                    try:
                        text = self.read_text(item["text_version"])
                        with self._db() as db:
                            text = _masked(text, self.hidden_ranges(db, version["original_sha256"], version["sha256"],
                                                                    text))
                        start, end = item["char_start"], item["char_end"]
                        lo, hi = max(0, start - context_chars), min(len(text), end + context_chars)
                        entry["excerpt"] = {"before": ("…" if lo else "") + text[lo:start], "quote": text[start:end],
                                            "after": text[end:hi] + ("…" if hi < len(text) else "")}
                    except KnowledgeError as error:
                        entry["excerpt_error"] = str(error)
            elif item["kind"] == "history":
                ref = self.history_ref(item["history_ref"])
                entry["ref"] = ref
                if ref["snapshot"] is not None:
                    snapshot = ref["snapshot"]
                    entry["title"] = (snapshot.get("version") or {}).get("label")
                    entry["changes"] = [d for d in (snapshot.get("step") or {}).get("diff") or []
                                        if d.get("op") != "equal"][:40]
                    try:
                        _, retrieval = source_text.find_by_sha(self.ctx, self.authority, ref["version_sha256"])
                        entry["original"] = {"retrieval_id": retrieval.retrieval_id,
                                             "content_type": retrieval.content_type or "", "page": None}
                    except (source_text.OriginalError, StoreError) as error:
                        entry["original_error"] = str(error)
            found.append(entry)
        return found

    def blocked_originals(self) -> set[str]:
        """SHA-256 of the originals whose text is blocked or deleted here (any of their text versions: source
        withdrawn, privacy, legal requirement …). They are shown nowhere, as ``read_original`` refuses them:
        not in the library, its counts and filters, not in a search."""
        return set(self.ctx.blocked_originals())

    def quotes_from(self, sha256: str) -> list[dict]:
        """The active quotes that claims take from an original, for its page in the library: claim, quote and
        place in the stored text version.

        The same current checks as every evidence view: the claims are swept first (evidence whose original
        is gone or no longer permitted is withdrawn; a permission that cannot be checked now hides, without
        withdrawing), then nothing hidden is returned (a blocked claim, evidence or text version, withdrawn
        or uncheckable evidence), and a claim whose own text is hidden comes without its text: it may repeat
        what **another** of its sources said, which this original's page must not disclose either."""
        with self._db() as db:
            claims = [r["claim"] for r in db.execute(
                "SELECT DISTINCT e.claim FROM evidence e JOIN text_versions t ON t.id = e.text_version "
                "WHERE e.kind = 'quote' AND t.original_sha256 = ?", (sha256,))]
        self._sweep(claims)
        found = []
        with self._db() as db:
            rows = [dict(r) for r in db.execute(
                "SELECT e.* FROM evidence e JOIN text_versions t ON t.id = e.text_version "
                "WHERE e.kind = 'quote' AND t.original_sha256 = ? ORDER BY e.id", (sha256,))]
            version_sha = {}
            for row in rows:
                if self._hidden_evidence(db, row) or row["id"] not in self._active(db, row["claim"]):
                    continue
                if row["text_version"] not in version_sha:
                    version_sha[row["text_version"]] = db.execute("SELECT sha256 FROM text_versions WHERE id = ?",
                                                                  (row["text_version"],)).fetchone()[0]
                if self.hidden_place(db, sha256, version_sha[row["text_version"]],
                                     (row["char_start"], row["char_end"]) if row["char_start"] is not None else None,
                                     row["quote"], skip=row["id"]):
                    continue        # at the place of a hidden quote (#207, Paket 2d)
                claim = self._claim_row(db, row["claim"])
                if claim["hidden"]:
                    continue
                found.append({"evidence": row["id"], "claim": row["claim"], "claim_text": claim["text"],
                              "case": claim["case_name"] or "", "quote": row["quote"],
                              "status": row["quote_status"], "direction": row["direction"], "page": row["page"],
                              "text_version": row["text_version"], "char_start": row["char_start"],
                              "char_end": row["char_end"]})
        return found

    def read_original(self, retrieval_id: str) -> tuple[object, bytes]:
        """The stored original (retrieval, bytes) for reading beside a claim. The original store's checks
        apply (authority, scope: own workspace and public only, stored and current rules, integrity), and the
        knowledge layer's own: an original this scope may no longer read, or one whose text version is
        blocked or deleted here (source withdrawn, privacy, legal requirement …), is not shown, so a block
        cannot be gone round by opening the original. Nothing leaves the workspace."""
        store, retrieval = self.ctx.find_original(retrieval_id, authority=self.authority)
        # The partition that was asked for decides: every copy of these bytes stored in it must permit
        # (ADR-036). A permitted copy in another partition releases nothing here (ADR-059).
        try:
            for copy in store.list(authority=self.authority, sha256=retrieval.sha256):
                for operation in READ_OPERATIONS:
                    store.check(copy, operation, authority=self.authority)
        except StoreError as error:
            if error.code in ("store_unavailable", "integrity_failed"):
                raise
            raise StoreError("restricted", f"the original may not be read here now ({error.code})") from None
        if self.ctx.original_blocked(retrieval.sha256):  # here or in the public area this scope reads
            raise StoreError("blocked", "the text of this original is blocked here; the original is not shown")
        return store.read(retrieval.retrieval_id, authority=self.authority)

    def model_run(self, run_id: int) -> dict:
        with self._db() as db:
            row = db.execute("SELECT * FROM model_runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no model run {run_id}")
        return dict(row)

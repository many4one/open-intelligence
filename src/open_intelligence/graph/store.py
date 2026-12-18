"""SQLite storage for canonical entities, canonical relationships and source assertions.

Identity rules (conservative):
- An entity with a hard identifier gets a deterministic id from it (``oi-lei-…``,
  ``oi-sec-cik-…``). The same identifier from any source is the same entity.
- An entity without one is scoped to the source document (``oi-name-<hash of normalized
  name and source SHA-256>``). Equal names in different sources stay
  different entities; ``name_candidates`` only reports them as hints.
- A canonical relationship is (schema, source entity, target entity, normalized role).
  Dates, amounts and other details are values of individual assertions, so differing
  or conflicting statements by different sources are kept side by side.
- Assertion ids hash the source, locator, target and asserted values (not the import
  time), so importing the same evidence again changes nothing.
- A source (document content, by SHA-256) can have several captures (retrievals),
  each with its own restrictions. Every capture is kept in ``source_captures``;
  disclosure must satisfy all of them, so identical bytes never inherit the weaker
  restrictions of another capture.
- One store file belongs to one scope partition (see ``open_intelligence.data.scope``),
  recorded when it is created; opening it with another scope fails, and queries never
  span partitions.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import unicodedata

from open_intelligence.data import scope as scopes, sqlite_schema

FORMAT_VERSION = 2
_ID_PART = re.compile(r"[^0-9a-zA-Z.\-]+")


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value) -> str:
    return sha256(canonical(value).encode()).hexdigest()


def normalize_name(name: str) -> str:
    """Case-, accent- and punctuation-insensitive form, used for hints only, never for merging."""
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", text).split())


@dataclass(frozen=True)
class Source:
    sha256: str
    retrieval_id: str
    provider: str
    record_kind: str
    record_id: str
    source_url: str
    retrieved_at: str
    content_type: str | None = None
    restrictions: dict | None = None  # usage restrictions carried from the original store


@dataclass(frozen=True)
class Evidence:
    """Where and how a source states something. ``locator`` is ``{"bytes": [start, end]}``
    for a position in the original or ``{"json_pointer": "/..."}`` for a structured field."""
    source_sha256: str
    locator: dict
    quote: str | None
    quote_status: str            # exact_in_original | found_in_extracted_text | registry_field | not_found
    extractor: dict              # {"kind": "registry-field" | "deterministic" | "llm", ...}
    support: dict | None = None  # semantic-support verdict, if any
    note: str | None = None


@dataclass(frozen=True)
class Identity:
    scheme: str  # "lei" or "sec-cik"
    value: str


@dataclass
class Result:
    entity_ids: set = field(default_factory=set)
    relationship_ids: set = field(default_factory=set)
    assertions_new: int = 0
    assertions_existing: int = 0


# Schema scripts run inside the one write transaction of ``data.sqlite_schema.upgrade`` (#169): no BEGIN or COMMIT here.
SCHEMA_SQL = """
CREATE TABLE sources (
    sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64), retrieval_id TEXT NOT NULL,
    provider TEXT NOT NULL, record_kind TEXT NOT NULL, record_id TEXT NOT NULL,
    source_url TEXT NOT NULL, retrieved_at TEXT NOT NULL, content_type TEXT, restrictions TEXT);
CREATE TABLE entities (
    entity_id TEXT PRIMARY KEY, schema TEXT NOT NULL, identity_scheme TEXT, identity_value TEXT,
    scope_sha256 TEXT REFERENCES sources(sha256));
CREATE TABLE relationships (
    rel_id TEXT PRIMARY KEY, schema TEXT NOT NULL,
    source_entity TEXT NOT NULL REFERENCES entities(entity_id),
    target_entity TEXT NOT NULL REFERENCES entities(entity_id), role_key TEXT NOT NULL,
    UNIQUE (schema, source_entity, target_entity, role_key));
CREATE TABLE assertions (
    assertion_id TEXT PRIMARY KEY, target_kind TEXT NOT NULL CHECK (target_kind IN ('entity', 'relationship')),
    target_id TEXT NOT NULL, source_sha256 TEXT NOT NULL REFERENCES sources(sha256),
    locator TEXT NOT NULL, quote TEXT, quote_status TEXT NOT NULL, extractor TEXT NOT NULL,
    support TEXT, note TEXT, asserted TEXT NOT NULL);
CREATE TABLE statements (
    entity_id TEXT NOT NULL, prop TEXT NOT NULL, value TEXT NOT NULL,
    assertion_id TEXT NOT NULL REFERENCES assertions(assertion_id),
    PRIMARY KEY (entity_id, prop, value, assertion_id));
CREATE INDEX assertions_target ON assertions(target_kind, target_id);
CREATE INDEX statements_value ON statements(prop, value);
CREATE TABLE source_captures (
    sha256 TEXT NOT NULL REFERENCES sources(sha256), retrieval_id TEXT NOT NULL, restrictions TEXT,
    PRIMARY KEY (sha256, retrieval_id));
CREATE TABLE partition (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), scope TEXT NOT NULL);
PRAGMA user_version = 2;
"""

# Format 1 recorded only the first capture per SHA-256; keep it as a capture (nothing is lost or loosened).
UPGRADE_V1_SQL = """
CREATE TABLE source_captures (
    sha256 TEXT NOT NULL REFERENCES sources(sha256), retrieval_id TEXT NOT NULL, restrictions TEXT,
    PRIMARY KEY (sha256, retrieval_id));
INSERT INTO source_captures SELECT sha256, retrieval_id, restrictions FROM sources;
CREATE TABLE partition (singleton INTEGER PRIMARY KEY CHECK (singleton = 1), scope TEXT NOT NULL);
INSERT INTO partition VALUES (1, 'public');
PRAGMA user_version = 2;
"""


class EntityStore:
    def __init__(self, path, *, scope: str):
        self.path = Path(path)
        self.scope = scopes.validate(scope)  # raises ScopeError for a missing or invalid scope

    @contextmanager
    def _db(self):
        for folder in scopes.new_folders(self.path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.execute("PRAGMA foreign_keys=ON")
            # Deleted rows are overwritten in the database file itself, not left in free pages (#163;
            # copies outside the file are not reached).
            db.execute("PRAGMA secure_delete=ON")
            db.execute("PRAGMA synchronous=FULL")
            def from_format_1(connection):
                if self.scope != scopes.PUBLIC:  # graphs from before scopes existed only in the public root
                    raise scopes.ScopeError("this graph belongs to another scope")
                for statement in sqlite_schema.statements(UPGRADE_V1_SQL):
                    connection.execute(statement)
            # Created or migrated in one write transaction, the version read again inside it, so several
            # openers at once do it exactly once (#169). The scope is validated (public or
            # private:<32 hex>), so it is safe inside the script; the partition row comes with the schema.
            sqlite_schema.upgrade(db, FORMAT_VERSION, {
                0: SCHEMA_SQL.replace("PRAGMA user_version = 2;", f"INSERT INTO partition VALUES (1, '{self.scope}');\n"
                                                                  "PRAGMA user_version = 2;"),
                1: from_format_1}, unknown=lambda version: ValueError("unsupported entity store format"))
            row = db.execute("SELECT scope FROM partition WHERE singleton = 1").fetchone()
            if row is None or row[0] != self.scope:
                raise scopes.ScopeError("this graph belongs to another scope")
            yield db
        finally:
            db.close()

    @contextmanager
    def transaction(self):
        """One atomic import: everything or nothing is committed."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield Writer(db)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    # -- queries ---------------------------------------------------------------
    def counts(self) -> dict:
        with self._db() as db:
            return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                    for t in ("sources", "entities", "relationships", "assertions", "statements")}

    def captures(self, sha256_hex: str) -> list[tuple[str, dict | None]]:
        """Every recorded capture (retrieval id, restrictions) of one source."""
        with self._db() as db:
            return [(r[0], json.loads(r[1]) if r[1] else None) for r in db.execute(
                "SELECT retrieval_id, restrictions FROM source_captures WHERE sha256 = ? ORDER BY retrieval_id",
                (sha256_hex,))]

    def find(self, text: str) -> list[dict]:
        """Entities whose id or identifier equals ``text`` or whose name contains it."""
        return [self.entity(i) for i in sorted(self.find_matched(text))]

    def find_matched(self, text: str) -> dict[str, frozenset[str] | None]:
        """What ``find`` matches, with what each match rests on: per entity id, the SHA-256 of the originals whose
        assertions give the matched ``name``, ``alias`` or ``previousName`` statements; None for a match by entity
        id or identifier (it rests on the entity's own assertions)."""
        wanted = normalize_name(text)
        with self._db() as db:
            found: dict[str, set | None] = {r[0]: None for r in db.execute(
                "SELECT entity_id FROM entities WHERE entity_id = ? OR identity_value = ?", (text, text))}
            assertions: dict[str, set] = {}
            for entity_id, assertion_id in db.execute(
                    "SELECT s.entity_id, s.assertion_id FROM statements s JOIN entities e ON e.entity_id = s.entity_id "
                    "WHERE s.prop IN ('name', 'alias', 'previousName') AND s.value LIKE ?", (f"%{text}%",)):
                assertions.setdefault(entity_id, set()).add(assertion_id)
            if wanted:
                for entity_id, value, assertion_id in db.execute(
                        "SELECT entity_id, value, assertion_id FROM statements WHERE prop IN "
                        "('name', 'alias', 'previousName')"):
                    if wanted in normalize_name(value):
                        assertions.setdefault(entity_id, set()).add(assertion_id)
            wanted_ids = sorted({a for ids in assertions.values() for a in ids})
            sources = {}
            for at in range(0, len(wanted_ids), 500):
                part = wanted_ids[at:at + 500]
                sources.update(db.execute("SELECT assertion_id, source_sha256 FROM assertions WHERE assertion_id IN "
                                          f"({','.join('?' * len(part))})", part).fetchall())
        for entity_id, ids in assertions.items():
            if entity_id not in found:
                found[entity_id] = frozenset(sources[a] for a in ids if a in sources)
        return found

    def entity(self, entity_id: str) -> dict:
        with self._db() as db:
            row = db.execute("SELECT schema, identity_scheme, identity_value, scope_sha256 FROM entities "
                             "WHERE entity_id = ?", (entity_id,)).fetchone()
            if row is None:
                raise KeyError(entity_id)
            properties = {}
            for prop, value in db.execute("SELECT DISTINCT prop, value FROM statements WHERE entity_id = ? "
                                          "ORDER BY prop, value", (entity_id,)):
                properties.setdefault(prop, []).append(value)
            assertions = self._assertions(db, "entity", entity_id)
        return {"entity_id": entity_id, "schema": row[0],
                "identity": {"scheme": row[1], "value": row[2]} if row[1] else None,
                "scoped_to_source": row[3], "properties": properties, "assertions": assertions}

    def relationships(self, entity_id: str | None = None) -> list[dict]:
        with self._db() as db:
            query = "SELECT rel_id, schema, source_entity, target_entity, role_key FROM relationships"
            rows = db.execute(query + (" WHERE source_entity = ? OR target_entity = ?" if entity_id else "")
                              + " ORDER BY schema, source_entity, target_entity, role_key",
                              (entity_id, entity_id) if entity_id else ()).fetchall()
            names = dict(db.execute("SELECT entity_id, min(value) FROM statements WHERE prop = 'name' "
                                    "GROUP BY entity_id").fetchall())
            return [{"rel_id": r[0], "schema": r[1], "source": r[2], "source_name": names.get(r[2]),
                     "target": r[3], "target_name": names.get(r[3]), "role_key": r[4],
                     "assertions": self._assertions(db, "relationship", r[0])} for r in rows]

    def name_sources(self, entity_ids) -> set[str]:
        """SHA-256 of every original that asserts a name of one of these entities (``relationships`` prints one
        of these names beside each endpoint)."""
        wanted = sorted(set(entity_ids))
        found = set()
        with self._db() as db:
            for at in range(0, len(wanted), 500):
                part = wanted[at:at + 500]
                found.update(r[0] for r in db.execute(
                    "SELECT DISTINCT a.source_sha256 FROM statements s JOIN assertions a "
                    "ON a.assertion_id = s.assertion_id WHERE s.prop = 'name' AND s.entity_id IN "
                    f"({','.join('?' * len(part))})", part))
        return found

    @staticmethod
    def _assertions(db, kind, target_id) -> list[dict]:
        rows = db.execute("SELECT a.assertion_id, a.locator, a.quote, a.quote_status, a.extractor, a.support, "
                          "a.note, a.asserted, s.sha256, s.retrieval_id, s.provider, s.record_kind, s.record_id, "
                          "s.source_url, s.retrieved_at FROM assertions a JOIN sources s ON s.sha256 = a.source_sha256 "
                          "WHERE a.target_kind = ? AND a.target_id = ? ORDER BY s.provider, a.assertion_id",
                          (kind, target_id)).fetchall()
        return [{"assertion_id": r[0], "locator": json.loads(r[1]), "quote": r[2], "quote_status": r[3],
                 "extractor": json.loads(r[4]), "support": json.loads(r[5]) if r[5] else None, "note": r[6],
                 "asserted": json.loads(r[7]),
                 "source": {"sha256": r[8], "retrieval_id": r[9], "provider": r[10], "record_kind": r[11],
                            "record_id": r[12], "source_url": r[13], "retrieved_at": r[14]}} for r in rows]

    def name_candidates(self, entity_id: str) -> list[dict]:
        """Other entities sharing a normalized name or alias. A hint for review, never a merge."""
        with self._db() as db:
            names = {}
            for other, value in db.execute("SELECT entity_id, value FROM statements WHERE prop IN "
                                           "('name', 'alias', 'previousName')"):
                names.setdefault(other, set()).add(normalize_name(value))
        mine = names.get(entity_id, set())
        return [{"entity_id": other, "shared_names": sorted(mine & theirs),
                 "status": "hypothesis: same normalized name, not merged"}
                for other, theirs in sorted(names.items()) if other != entity_id and mine & theirs]

    def forget_capture(self, sha256_hex: str, retrieval_id: str, *, revoke: bool) -> dict:
        """After one retrieval of an original was deleted: forget that capture. With ``revoke`` (the bytes
        are no longer stored anywhere this scope may read), or when no capture is left, everything derived
        from the original goes too (``revoke_source``). Returns the removed counts."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                captures = db.execute("DELETE FROM source_captures WHERE sha256 = ? AND retrieval_id = ?",
                                      (sha256_hex, retrieval_id)).rowcount
                left = db.execute("SELECT retrieval_id FROM source_captures WHERE sha256 = ? ORDER BY retrieval_id",
                                  (sha256_hex,)).fetchone()
                if left is not None:  # the source row names a capture that is still stored
                    db.execute("UPDATE sources SET retrieval_id = ? WHERE sha256 = ? AND retrieval_id = ?",
                               (left[0], sha256_hex, retrieval_id))
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        if revoke or left is None:
            known = self._known(sha256_hex)
            removed = self.revoke_source(sha256_hex) if known else {"sources": 0}
            return {**removed, "captures": captures + removed.get("captures", 0)}
        return {"captures": captures}

    def _known(self, sha256_hex: str) -> bool:
        with self._db() as db:
            return db.execute("SELECT 1 FROM sources WHERE sha256 = ?", (sha256_hex,)).fetchone() is not None

    def revoke_source(self, sha256_hex: str) -> dict:
        """Remove everything derived from one original (e.g. after it was deleted or its
        restrictions changed): its assertions, their statements, and entities and
        relationships no remaining assertion supports. Returns the removed counts."""
        with self._db() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                removed = {"statements": db.execute(
                    "DELETE FROM statements WHERE assertion_id IN "
                    "(SELECT assertion_id FROM assertions WHERE source_sha256 = ?)", (sha256_hex,)).rowcount}
                removed["assertions"] = db.execute("DELETE FROM assertions WHERE source_sha256 = ?",
                                                   (sha256_hex,)).rowcount
                removed["relationships"] = db.execute(
                    "DELETE FROM relationships WHERE rel_id NOT IN (SELECT target_id FROM assertions "
                    "WHERE target_kind = 'relationship')").rowcount
                removed["entities"] = db.execute(
                    "DELETE FROM entities WHERE entity_id NOT IN (SELECT target_id FROM assertions "
                    "WHERE target_kind = 'entity') AND entity_id NOT IN (SELECT source_entity FROM relationships) "
                    "AND entity_id NOT IN (SELECT target_entity FROM relationships)").rowcount
                removed["captures"] = db.execute("DELETE FROM source_captures WHERE sha256 = ?",
                                                 (sha256_hex,)).rowcount
                removed["sources"] = db.execute("DELETE FROM sources WHERE sha256 = ?", (sha256_hex,)).rowcount
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return removed

    def dump(self) -> dict:
        """Complete canonical content, for comparisons (round trips, idempotency)."""
        with self._db() as db:
            return {table: [list(r) for r in db.execute(f"SELECT * FROM {table} ORDER BY 1, 2")]
                    for table in ("sources", "source_captures", "entities", "relationships", "assertions",
                                  "statements")}


class Writer:
    def __init__(self, db):
        self.db = db
        self.result = Result()

    def source(self, source: Source):
        self.db.execute("INSERT OR IGNORE INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
                        (source.sha256, source.retrieval_id, source.provider, source.record_kind,
                         source.record_id, source.source_url, source.retrieved_at, source.content_type,
                         None if source.restrictions is None else canonical(source.restrictions)))
        self.db.execute("INSERT OR IGNORE INTO source_captures VALUES (?,?,?)",
                        (source.sha256, source.retrieval_id,
                         None if source.restrictions is None else canonical(source.restrictions)))

    def entity(self, schema: str, *, identity: Identity | None = None, name: str | None = None,
               scope_sha256: str | None = None, entity_id: str | None = None) -> str:
        if entity_id is None:
            if identity is not None:
                entity_id = f"oi-{identity.scheme}-{_ID_PART.sub('-', identity.value)}".lower()
            else:
                if not (name and scope_sha256):
                    raise ValueError("an entity without identifier needs a name and a source scope")
                # Same normalized name within one source document = one entity; never across sources.
                entity_id = "oi-name-" + digest([normalize_name(name), scope_sha256])[:32]
        row = self.db.execute("SELECT schema FROM entities WHERE entity_id = ?", (entity_id,)).fetchone()
        if row is None:
            self.db.execute("INSERT INTO entities VALUES (?,?,?,?,?)",
                            (entity_id, schema, identity.scheme if identity else None,
                             identity.value if identity else None, None if identity else scope_sha256))
        self.result.entity_ids.add(entity_id)
        return entity_id

    def _assert(self, kind, target_id, evidence: Evidence, asserted: dict) -> str:
        assertion_id = "oi-as-" + digest([kind, target_id, evidence.source_sha256, evidence.locator,
                                           evidence.quote, asserted])[:40]
        exists = self.db.execute("SELECT 1 FROM assertions WHERE assertion_id = ?", (assertion_id,)).fetchone()
        if exists:
            self.result.assertions_existing += 1
            if evidence.support is not None:  # a later support check may add a verdict
                self.db.execute("UPDATE assertions SET support = ? WHERE assertion_id = ?",
                                (canonical(evidence.support), assertion_id))
            return assertion_id
        self.db.execute("INSERT INTO assertions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (assertion_id, kind, target_id, evidence.source_sha256, canonical(evidence.locator),
                         evidence.quote, evidence.quote_status, canonical(evidence.extractor),
                         canonical(evidence.support) if evidence.support is not None else None,
                         evidence.note, canonical(asserted)))
        self.result.assertions_new += 1
        return assertion_id

    def assert_entity(self, entity_id: str, evidence: Evidence, properties: dict[str, list[str]],
                      extensions: dict | None = None) -> str:
        """FtM properties go to statements; ``extensions`` holds facts FtM has no property for."""
        values = {k: sorted({str(v) for v in vs if str(v).strip()}) for k, vs in properties.items()}
        values = {k: v for k, v in values.items() if v}
        asserted = {"properties": values, "extensions": extensions or {}}
        assertion_id = self._assert("entity", entity_id, evidence, asserted)
        for prop, vs in values.items():
            for value in vs:
                self.db.execute("INSERT OR IGNORE INTO statements VALUES (?,?,?,?)",
                                (entity_id, prop, value, assertion_id))
        return assertion_id

    def assert_relationship(self, schema: str, source_entity: str, target_entity: str, evidence: Evidence,
                            properties: dict[str, list[str]], *, role: str = "",
                            extensions: dict | None = None) -> tuple[str, str]:
        role_key = normalize_name(role)
        rel_id = "oi-rel-" + digest([schema, source_entity, target_entity, role_key])[:40]
        self.db.execute("INSERT OR IGNORE INTO relationships VALUES (?,?,?,?,?)",
                        (rel_id, schema, source_entity, target_entity, role_key))
        values = {k: sorted({str(v) for v in vs if str(v).strip()}) for k, vs in properties.items()}
        asserted = {"properties": {k: v for k, v in values.items() if v}, "extensions": extensions or {}}
        assertion_id = self._assert("relationship", rel_id, evidence, asserted)
        self.result.relationship_ids.add(rel_id)
        return rel_id, assertion_id

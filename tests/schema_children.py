"""What the schema race tests (#169) open and check, importable by name so that spawned processes can run it.

A *case* is one database in one state: a store kind (index, graph, originals, cases, knowledge) that is new, or
that was written by an older schema version and holds rows. ``prepare`` builds it, ``open_store`` opens it the
way the application does (which creates or migrates it), ``check`` says what must be true afterwards."""

from hashlib import sha256
import sqlite3

from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import WorkspaceRegistry

AUTHORITY = OperatorAuthority("tester", "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")
KINDS = ("index", "graph", "originals", "cases", "knowledge")
LEGACY = ("index", "graph", "originals", "cases", "knowledge")
SHA = "ab" * 32

CASES_V1 = """
CREATE TABLE cases (name TEXT PRIMARY KEY, title TEXT NOT NULL, question TEXT NOT NULL DEFAULT '',
    anchor TEXT NOT NULL DEFAULT '', min_tokens INTEGER, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE members (id INTEGER PRIMARY KEY AUTOINCREMENT, case_name TEXT NOT NULL REFERENCES cases(name)
    ON DELETE CASCADE, sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN
    ('source', 'target', 'hint')), label TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', link TEXT NOT NULL
    DEFAULT '', found_by TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('proposed', 'confirmed')),
    added_at TEXT NOT NULL, added_by TEXT NOT NULL, UNIQUE (case_name, sha256, role));
INSERT INTO cases VALUES ('alt', 'Alter Fall', '', '', 12, '2026-11-17T00:00:00+00:00', 'tester');
INSERT INTO members VALUES (7, 'alt', 'ab', 'r1', 'source', 'Brief', '', '', '{"method": "manual"}',
    'confirmed', '2026-11-17T00:00:00+00:00', 'tester');
PRAGMA user_version = 1;
"""


def _ctx(root, legacy: bool, kind: str):
    """The databases live in the workspace ``fall``, except: the original store there is made when the
    workspace is (so the one of the public area is opened, which is made on first use), and a graph from
    before scopes (format 1) exists only in the public root."""
    return context(root, None if kind == "originals" or (legacy and kind == "graph") else "fall")


def path_of(root, kind: str, legacy: bool):
    ctx = _ctx(root, legacy, kind)
    return {"index": lambda: ctx.document_index().path, "graph": lambda: ctx.graph_path,
            "originals": lambda: ctx.originals().index, "cases": lambda: ctx.directory / "cases.sqlite3",
            "knowledge": lambda: ctx.directory / "wissen.sqlite3"}[kind]()


def prepare(root, kind: str, legacy: bool) -> None:
    """A store root with the workspace ``fall`` and, for ``legacy``, the database as an older version left it."""
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    if not legacy:
        return
    path = path_of(root, kind, legacy)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, isolation_level=None)
    if kind == "index":
        from open_intelligence.documents.index import SCHEMA
        scope = _ctx(root, legacy, kind).scope
        for statement in _plain(SCHEMA):
            db.execute(statement)
        db.execute("INSERT INTO partition VALUES (1, ?)", (scope,))
        db.execute("INSERT INTO documents VALUES (?, 'text/plain', 'plain', 'e', '1', 'ok', '[]', 'none', NULL, '{}', "
                   "'d', 1, '2026-11-01', 0.1)", (SHA,))
        db.execute("INSERT INTO chunks (chunk_id, sha256, sequence, text, headings, heading_path, pages, kinds) "
                   "VALUES ('c1', ?, 0, 'alter Abschnitt', '[]', '', '[]', '[]')", (SHA,))
        db.execute("PRAGMA user_version = 1")
    elif kind == "graph":
        from test_scope import V1_GRAPH
        db.executescript(V1_GRAPH)
        db.execute("INSERT INTO sources VALUES (?, 'r1', 'sec', 'filing', 'x', 'https://example.org', '2026-10-01', "
                   "'text/xml', NULL)", (SHA,))
    elif kind == "originals":
        from test_scope import V1_SCHEMA
        db.executescript(V1_SCHEMA)
        content = b"alt"
        digest = sha256(content).hexdigest()
        target = path.parent / "objects" / digest[:2] / digest[2:4] / digest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        db.execute("INSERT INTO objects VALUES (?, 3, '2026-10-01T00:00:00+00:00')", (digest,))
        db.execute("INSERT INTO retrievals VALUES ('r' || ?, ?, 'sec', 'filing', 'x', 'u', 'u', '2026-10-01', "
                   "'2026-10-01', 'text/plain', 200, '{}', '{}', 'tester', 'p')", ("1" * 31, digest))
    elif kind == "cases":
        db.executescript(CASES_V1)
    elif kind == "knowledge":
        from open_intelligence.knowledge.store import ARTICLE_SCHEMA, BINDING_SCHEMA, EXPORT_SCHEMA, SCHEMA
        db.executescript("BEGIN;" + SCHEMA + ARTICLE_SCHEMA + EXPORT_SCHEMA + BINDING_SCHEMA + "COMMIT;")
        db.execute("INSERT INTO claims (text, kind, origin, created_at, created_by) VALUES "
                   "('Alt.', 'hypothese', 'person', '2026-11-24', 'tester')")
        db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) VALUES "
                   "(1, 1, 'x', '[]', 'claim created', '2026-11-24')")
    db.close()


def _plain(script: str) -> list[str]:
    """The statements of a schema script without its own BEGIN/COMMIT (as the constant was before #169 or is now)."""
    statements, buffer = [], ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip().rstrip(";").strip().upper() not in ("BEGIN IMMEDIATE", "BEGIN", "COMMIT"):
                statements.append(buffer)
            buffer = ""
    return statements


def open_store(root, kind: str, legacy: bool) -> None:
    """Open the database as the application does: this creates or migrates it."""
    ctx = _ctx(root, legacy, kind)
    if kind == "index":
        with ctx.document_index()._db(create=True):
            pass
    elif kind == "graph":
        from open_intelligence.graph.store import EntityStore
        with EntityStore(ctx.graph_path, scope=ctx.scope)._db():
            pass
    elif kind == "originals":
        with ctx.originals()._db(create=True):
            pass
    elif kind == "cases":
        from open_intelligence.cases.store import CaseStore
        with CaseStore(ctx)._db(create=True):
            pass
    elif kind == "knowledge":
        from open_intelligence.knowledge.store import KnowledgeStore
        with KnowledgeStore(ctx, AUTHORITY)._db():
            pass


def check(root, kind: str, legacy: bool) -> None:
    """The database is at its current version, complete, and (``legacy``) every old row is there exactly once."""
    from open_intelligence.cases.store import CaseStore
    from open_intelligence.documents.index import FORMAT_VERSION as INDEX_VERSION
    from open_intelligence.knowledge.store import SCHEMA_VERSION
    target = {"index": INDEX_VERSION, "graph": 2, "originals": 2, "cases": 8, "knowledge": SCHEMA_VERSION}[kind]
    db = sqlite3.connect(path_of(root, kind, legacy))
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == target
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if kind in ("index", "graph", "originals"):
            assert db.execute("SELECT count(*) FROM partition").fetchone()[0] == 1
        if kind == "index":
            assert {"embeddings", "embedding_model", "chunks"} <= tables
        if not legacy:
            return
        if kind == "index":
            assert db.execute("SELECT text FROM chunks").fetchall() == [("alter Abschnitt",)]
        elif kind == "graph":
            assert db.execute("SELECT sha256, retrieval_id FROM source_captures").fetchall() == [(SHA, "r1")]
            assert db.execute("SELECT scope FROM partition").fetchone()[0] == "public"
        elif kind == "originals":
            assert db.execute("SELECT scope FROM retrievals").fetchall() == [("unclassified",)]
            assert db.execute("SELECT scope, upgraded_from FROM partition").fetchall() == [("public", 1)]
        elif kind == "cases":
            assert "members_v1" not in tables and {"assignments", "releases", "searches", "reviews"} <= tables
            assert db.execute("SELECT id, label, pointer FROM members").fetchall() == [(7, "Brief", "")]
        elif kind == "knowledge":
            assert db.execute("SELECT text, rendering FROM claims").fetchall() == [("Alt.", None)]
            assert len(db.execute("SELECT uid FROM claims").fetchone()[0]) == 36
    finally:
        db.close()
    if legacy and kind == "cases":
        [member] = CaseStore(_ctx(root, legacy, kind)).members("alt")
        assert member.id == 7


def child(tasks, barrier, results) -> None:
    """One of several processes: for every task wait until all are ready, then open the same database."""
    errors = []
    for root, kind, legacy in tasks:
        try:
            barrier.wait(60)
            open_store(root, kind, legacy)
        except BaseException as error:  # noqa: BLE001 - every failure is reported to the test
            errors.append(f"{kind}{' (alt)' if legacy else ''}: {type(error).__name__}: {error}")
    results.put(errors)

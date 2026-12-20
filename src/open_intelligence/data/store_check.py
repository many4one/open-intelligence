"""Whether the databases of a store are whole (#207 Paket 12, owner decisions of 19.12.2026).

Each of the six database files of a partition is read through ``sqlite_schema.open_read_only`` and nothing else: no
connection of its own, never ``immutable=1``, and a journal is never deleted or passed by (passing a journal by
reads a half-written state and reports damage that is not there).

Three states besides "whole":

- **damaged** (``DAMAGED``): ``PRAGMA integrity_check`` found something, or the file is not a database, not a
  regular file or a link. Nothing is repaired; the way back is the last full backup.
- **interrupted** (``INTERRUPTED``): a program that wrote was ended in the middle of a write and left its rollback
  journal (a "hot" journal). A read-only connection cannot roll it back and says so (``SQLITE_READONLY_ROLLBACK``).
  SQLite calls a journal hot only while no connection holds the file's RESERVED lock, so this state also says that
  nobody writes the file at this moment. The next connection that may write rolls it back under the exclusive lock
  (``restore``): that is the last saved state, not damage.
- **busy** (``BUSY``): another program holds the file for writing now; it was not checked.
- **not readable** (``UNREADABLE``): the file cannot be opened for lack of permission (a wrong owner or mode, for
  example after a restore made as another user), or a workspace's folder is a link. Not damage: the file is not
  read at all, and sending a person to the backup would lose what an intact file holds.

On SQLite before 3.44 ``integrity_check`` does not check the full-text indexes on a read-only connection; a note
says so (``notes``). The content of a full-text index is never compared with the texts it was made from (owner
decision 9 of 19.12.2026): a note says that too.

``examine_scope`` checks the databases a context reads (its own partition; a workspace also the public area's
knowledge database and index of originals, which it reads for blocks and originals; the public area also every
workspace's databases, for wholeness only) and restores an interrupted write where it may (``restore``): only
through the store's own connection function (``knowledge.store.database_opener``; this module imports no store above
``data``), so no connection differs from the store's own, and only while reading (``sqlite_schema.reading_only``):
restoring never brings a database to a newer schema.

``compare`` and ``structure`` hold the structure of each database against the recorded catalog shipped in the
package (``schema_catalog.json``; see the section at the end)."""

from __future__ import annotations

from dataclasses import dataclass, field
import functools
import os
from pathlib import Path
import re
import sqlite3
import stat

from open_intelligence.data import sqlite_schema

FILES = ("index.sqlite3", "documents.sqlite3", "wissen.sqlite3", "cases.sqlite3", "graph.sqlite3",
         "aussagenindex.sqlite3")
PUBLIC_READ = ("index.sqlite3", "wissen.sqlite3")   # what a workspace reads of the public area besides searching
FTS_FILES = ("documents.sqlite3", "aussagenindex.sqlite3")
FTS_CHECKED = sqlite3.sqlite_version_info >= (3, 44, 0)

DAMAGED, INTERRUPTED, BUSY, UNREADABLE = "damaged", "interrupted", "busy", "unreadable"
LIMIT = 100         # lines of ``integrity_check`` counted
SHOWN = 3           # lines of it shown
READONLY_ROLLBACK = 776
_BUSY_CODES = {5, 6, 261, 262, 517}   # SQLITE_BUSY, SQLITE_LOCKED and their extended codes
_NOT_PERMITTED = {3, 14, 23}          # SQLITE_PERM, SQLITE_CANTOPEN, SQLITE_AUTH (primary codes)
_WORKSPACE_ID = re.compile(r"[0-9a-f]{32}")

FTS_CONTENT_NOTE = ("the content of the search indexes was not compared with their texts "
                    "(Inhaltsabgleich des Suchindex nicht geprüft)")
FTS_VERSION_NOTE = (f"SQLite {sqlite3.sqlite_version} is older than 3.44: the search indexes of "
                    f"{' and '.join(FTS_FILES)} were not checked")

# The document index is the one database whose full check grows with the holdings: at 100,000 documents
# ``integrity_check`` of it takes minutes, and writers of the index wait meanwhile (#207 Paket 13, stage D, owner
# decision of 20.12.2026). By default ``examine_scope`` therefore only opens it and reads its catalog (an interrupted
# write, another program writing it, no permission, a file that is no database are found as before); its content is
# checked only on request (``documents_index``), and the report says what was left out (``Report.not_checked``).
DOCUMENTS = "documents.sqlite3"
DOCUMENTS_NOT_CHECKED = ("Der Dokumentindex (documents.sqlite3{also}) wurde nicht auf Schäden geprüft, nur ob er "
                         "sich lesen lässt; bei vielen Dokumenten dauert diese Prüfung Minuten. "
                         "„knowledge verify --documents-index“{same} prüft ihn mit.")


def documents_not_checked(ctx, wheres=("",)) -> str:
    """The line that says the document index was not checked, and how to check it, for ``ctx``. ``wheres``: the
    places (as in ``areas``) whose document index was left out; the workspaces' are named only when one of them has
    one (p13-befunde-D.md)."""
    workspaces = any(where.startswith("workspace ") for where in wheres)
    also = (", auch der der Arbeitsbereiche" if "" in wheres else " der Arbeitsbereiche") if workspaces else ""
    return DOCUMENTS_NOT_CHECKED.format(also=also, same=" (mit demselben --workspace)" if ctx.is_private else "")


@dataclass(frozen=True)
class Finding:
    """One database that is not whole, or was not checked: its file name, where it lies (``""`` the own
    partition, ``"public area"``, ``"workspace <id8>"``), the state and at most ``SHOWN`` lines of what was found
    with their number. Never a path, never content: ``integrity_check`` names tables, indexes, pages and rows."""
    name: str
    state: str
    details: tuple[str, ...] = ()
    count: int = 0
    where: str = ""

    def line(self) -> str:
        place = (f"database {self.name}" + (f" of the {self.where}" if self.where else "")) if self.name \
            else f"the {self.where}"
        if self.state == DAMAGED:
            shown = "; ".join(self.details)
            more = (f" ({self.count}{'+' if self.count >= LIMIT else ''} finding(s))"
                    if self.count > len(self.details) else "")
            return f"{place} is damaged: {shown}{more}; nothing in it is repaired, the way back is the last full backup"
        if self.state == INTERRUPTED:
            way = (f"; 'knowledge verify --workspace {self.where.split()[1]}' restores the last saved state"
                   if self.where.startswith("workspace ") else "")
            return f"{place}: a write was interrupted (a program that wrote was ended); not restored here{way}"
        if self.state == UNREADABLE:
            return f"{place} was not checked: {'; '.join(self.details)}; nothing in it was read or changed"
        return f"{place} was not checked: another program writes it now; nothing restored"


def _code(error) -> int:
    return getattr(error, "sqlite_errorcode", None) or 0


def _classified(name: str, error: sqlite3.Error, where: str) -> Finding:
    code = _code(error)
    if code == READONLY_ROLLBACK:
        return Finding(name, INTERRUPTED, where=where)
    if code in _BUSY_CODES:
        return Finding(name, BUSY, where=where)
    if code & 0xFF in _NOT_PERMITTED:
        return Finding(name, UNREADABLE, (f"it cannot be opened ({getattr(error, 'sqlite_errorname', None) or 'error'}"
                                          "; no permission?)",), 1, where)
    # NOTADB, CORRUPT, IOERR …: the file cannot be read as a database. The name of the error, never its text (it
    # could carry a path).
    return Finding(name, DAMAGED, (f"it cannot be read as a database "
                                   f"({getattr(error, 'sqlite_errorname', None) or type(error).__name__})",), 1, where)


def examine(path, *, timeout: float = 0, where: str = "", content: bool = True) -> Finding | None:
    """None if the database at ``path`` is whole or not there; else what it is. Reads only. ``timeout``: how long
    to wait for a writer that holds the file (0: not at all). ``content`` False: its catalog is read in place of
    ``integrity_check`` (its state is found as always, damage inside its pages is not)."""
    path = Path(path)
    name = path.name
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None
    except PermissionError:
        return Finding(name, UNREADABLE, ("it cannot be examined (PermissionError; no permission?)",), 1, where)
    except OSError as error:
        return Finding(name, DAMAGED, (f"cannot be examined ({type(error).__name__})",), 1, where)
    if not stat.S_ISREG(mode):
        return Finding(name, DAMAGED, ("not a regular file",), 1, where)
    try:
        db = sqlite_schema.open_read_only(path, timeout=timeout)
    except sqlite3.Error as error:
        return _classified(name, error, where)
    try:
        # its first read takes the shared lock: a hot journal or a writer is found before anything is checked
        if content:
            rows = [str(row[0]) for row in db.execute(f"PRAGMA integrity_check({LIMIT})").fetchall()]
        else:       # its catalog only: a file that is no database, a hot journal, a writer are found all the same
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
            rows = ["ok"]
    except sqlite3.Error as error:
        return _classified(name, error, where)
    finally:
        db.close()
    if rows == ["ok"]:
        return None
    return Finding(name, DAMAGED, tuple(" ".join(r.split())[:160] for r in rows[:SHOWN]), len(rows), where)


def notes() -> list[str]:
    """What no check here covers, said with every report."""
    return ([] if FTS_CHECKED else [FTS_VERSION_NOTE]) + [FTS_CONTENT_NOTE]


@dataclass
class Report:
    """What ``examine_scope`` found: ``findings`` (damaged, interrupted and not restored, busy), ``restored``
    (interrupted writes rolled back to the last saved state; a note, not damage), ``notes`` and ``not_checked``
    (what was left out on purpose: the content of the document index, ``DOCUMENTS_NOT_CHECKED``)."""
    findings: list[Finding] = field(default_factory=list)
    restored: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=notes)
    not_checked: list[str] = field(default_factory=list)

    @property
    def damaged(self) -> bool:
        return any(f.state == DAMAGED for f in self.findings)

    @property
    def unsettled(self) -> bool:
        """An interrupted write that was not restored, a database another program writes, or one that cannot be
        opened: not checked."""
        return any(f.state in (INTERRUPTED, BUSY, UNREADABLE) for f in self.findings)

    def names(self, name: str, where: str = "") -> bool:
        """Whether this database of this place is among the findings (it must not be opened for more checks)."""
        return any(f.name == name and f.where == where for f in self.findings)

    def problem_lines(self) -> list[str]:
        return [f.line() for f in self.findings]

    def note_lines(self) -> list[str]:
        restored = [f"database {f.name}" + (f" of the {f.where}" if f.where else "") + ": a write was interrupted "
                    "(a program that wrote was ended); the last saved state is restored" for f in self.restored]
        return restored + list(self.notes)


def linked_workspaces(ctx) -> list[str]:
    """The folders under ``workspaces`` of the public area that look like a workspace but are links: ``areas``
    does not follow them (a link may lead anywhere), so the public area's check names them as not checked."""
    if ctx.is_private:
        return []
    folder = Path(ctx.root) / "workspaces"
    if not folder.is_dir() or folder.is_symlink():
        return []
    return [entry.name for entry in sorted(folder.iterdir())
            if _WORKSPACE_ID.fullmatch(entry.name) and entry.is_symlink()]


def workspaces_folder_linked(ctx) -> bool:
    """Whether the public area's folder ``workspaces`` is itself a link: ``areas`` follows none, so none of the
    workspaces in it is checked, and the public area's check says so instead of finding nothing (#207 Paket 12,
    p12-befunde-B.md K1)."""
    return not ctx.is_private and (Path(ctx.root) / "workspaces").is_symlink()


def areas(ctx) -> list[tuple[str, Path, str, tuple[str, ...], bool]]:
    """(where, directory, scope, file names, restore allowed) of every partition ``ctx`` reads databases of: its
    own (all six, restored); for a workspace also the public area's knowledge database and index of originals
    (restored: otherwise every workspace stays held until somebody verifies the public area; owner decision 6);
    for the public area every workspace (all six, wholeness only: each workspace's own verify restores). A
    workspace folder that is a link is left out here and named by ``examine_scope``."""
    from open_intelligence.data import scope as scopes
    found = [("", Path(ctx.directory), ctx.scope, FILES, True)]
    if ctx.is_private:
        found.append(("public area", Path(ctx.root), scopes.PUBLIC, PUBLIC_READ, True))
    else:
        folder = Path(ctx.root) / "workspaces"
        if folder.is_dir() and not folder.is_symlink():
            for entry in sorted(folder.iterdir()):
                if _WORKSPACE_ID.fullmatch(entry.name) and entry.is_dir() and not entry.is_symlink():
                    found.append((f"workspace {entry.name[:8]}", entry, f"private:{entry.name}", FILES, False))
    return found


def restore(opener, where: str, directory: Path, scope: str, name: str, *, content: bool = True) -> Finding | None:
    """Roll an interrupted write of this database back through its store's own connection function (``opener``,
    given by the layer that knows the stores), then examine it again: None if it is whole now. Whatever opening the
    store raises (a schema it does not know, a scope that is not its own …) is not this check's to report; the
    second examination decides.

    Only while reading (``sqlite_schema.reading_only``): the connection may write, so its first read rolls the
    interrupted write back under the exclusive lock, but no store brings the database to a newer schema here (it
    raises ``Behind``, which the second examination does not mind). Restoring is not updating: a check command
    never migrates a database, least of all the public area's from a workspace."""
    try:
        with sqlite_schema.reading_only(), opener(where, directory, scope, name) as db:
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except Exception:       # noqa: BLE001 - judged by the examination that follows
        pass
    return examine(directory / name, where=where, content=content)


def examine_scope(ctx, opener=None, *, documents_index: bool = False) -> Report:
    """Every database ``ctx`` reads (``areas``), each examined before any store opens it. With ``opener`` (``where,
    directory, scope, name`` -> the store's own connection, a context manager) an interrupted write is restored
    where that is allowed; without, none is. Nothing waits for a writer. The content of the document index is
    checked only with ``documents_index`` (``DOCUMENTS``); without, ``not_checked`` says so whenever one is there."""
    report = Report()
    if workspaces_folder_linked(ctx):
        report.findings.append(Finding("", UNREADABLE, ("it is a link, which is not followed; no workspace in it "
                                                        "was checked",), 1, "folder of the workspaces"))
    for linked in linked_workspaces(ctx):
        report.findings.append(Finding("", UNREADABLE, ("its folder is a link, which is not followed",), 1,
                                       f"workspace {linked[:8]}"))
    left_out = []           # the places whose document index was opened only (stage D)
    for where, directory, scope, names, may_restore in areas(ctx):
        for name in names:
            content = documents_index or name != DOCUMENTS
            if not content and os.path.lexists(directory / name):
                left_out.append(where)
            found = examine(directory / name, where=where, content=content)
            if found is not None and found.state == INTERRUPTED and may_restore and opener is not None:
                again = restore(opener, where, directory, scope, name, content=content)
                if again is None:
                    report.restored.append(found)
                    continue
                found = again
            if found is not None:
                report.findings.append(found)
    if left_out:
        report.not_checked.append(documents_not_checked(ctx, left_out))
    return report


# -- the check before every output to third parties (#207 Paket 12, step 5; owner decisions 1, 7 and 8 of 19.12.2026)
#
# Every way that puts something out to third parties checks, right after its staging and outside any transaction,
# the databases it reads: of its own partition, and of the public area those a workspace reads (``PUBLIC_READ``).
# Never the document index (``documents.sqlite3``): with it the check would take minutes at 100,000 documents, and
# no output to third parties reads it for what it decides. Each database on its own: its state, then the full
# ``integrity_check``. A writer that holds a database is waited for as long as the stores wait (``PASSING_ON_WAIT``),
# not 0: an output is no check on request and may wait a moment. Anything found refuses the output, with the file
# named and nothing put out: damage, an interrupted write (the check restores nothing; ``knowledge verify`` does),
# a database it cannot open, one another program still writes after the wait. A further check of the caller
# (``also``: the marks of the wordings, which belong to the knowledge layer) is asked on a read-only connection to
# each database of its own partition that is whole.

PASSING_ON = ("wissen.sqlite3", "cases.sqlite3", "index.sqlite3")
PASSING_ON_WAIT = 5.0
NEVER_ON_PASSING_ON = "documents.sqlite3"


def passing_on_places(ctx, names=PASSING_ON) -> list[tuple[str, Path, tuple[str, ...]]]:
    """(where, directory, file names) the check before an output to third parties examines for ``names``: the own
    partition, and for a workspace those of ``names`` it reads of the public area. Never the document index."""
    names = tuple(dict.fromkeys(n for n in names if n != NEVER_ON_PASSING_ON))
    places = [("", Path(ctx.directory), names)]
    if ctx.is_private:
        places.append(("public area", Path(ctx.root), tuple(n for n in names if n in PUBLIC_READ)))
    return places


def refusal(found: Finding) -> str:
    """The detail of the refusal of an output for ``found``: the file and where it lies, what is wrong, that nothing
    is put out, and the way on. Never a path, never content."""
    place = f"database {found.name}" + (f" of the {found.where}" if found.where else "")
    if found.state == DAMAGED:
        return (f"{place} is damaged; nothing is put out ('knowledge verify' names what was found; nothing in it is "
                "repaired, the way back is the last full backup)")
    if found.state == INTERRUPTED:
        return (f"{place}: a write was interrupted (a program that wrote was ended); nothing is put out; "
                "'knowledge verify' (with the same --workspace) restores the last saved state")
    if found.state == UNREADABLE:
        return f"{place} cannot be opened (no permission?); nothing is put out"
    return (f"{place}: another program still writes it after {PASSING_ON_WAIT:g} s; nothing is put out; "
            "try again when it is done")


def before_passing_on(ctx, names=PASSING_ON, *, also=None) -> None:
    """The check before an output to third parties (see above). Raises ``StoreError("store_unavailable", …)`` for
    the first database that is not whole, not checked, or found wanting by ``also`` (``(file name, read-only
    connection) -> a line or None``, asked for the whole databases of the own partition). Reads only; restores
    nothing; waits ``PASSING_ON_WAIT`` for a writer."""
    from open_intelligence.data.original_store import StoreError
    for where, directory, files in passing_on_places(ctx, names):
        for name in files:
            found = examine(directory / name, timeout=PASSING_ON_WAIT, where=where)
            if found is not None:
                raise StoreError("store_unavailable", refusal(found))
            if also is None or where or not (directory / name).exists():
                continue
            try:
                db = sqlite_schema.open_read_only(directory / name, timeout=PASSING_ON_WAIT)
                try:
                    wanting = also(name, db)
                finally:
                    db.close()
            except sqlite3.Error as error:
                raise StoreError("store_unavailable", f"database {name} cannot be checked "
                                 f"({getattr(error, 'sqlite_errorname', None) or type(error).__name__}); "
                                 "nothing is put out") from None
            if wanting:
                raise StoreError("store_unavailable", f"{wanting}; nothing is put out")


# -- the structure of each database (#207 Paket 12, step 4; owner decisions 1 and 2 of 19.12.2026) -----------------
#
# The expected structure is the recorded catalog shipped in the package (``schema_catalog.json``, variant B): what a
# fresh store holds after every step of every schema. ``tests/test_p12_structure.py`` holds it equal to what the
# steps make now; ``scripts/make_schema_catalog.py`` writes it. Compared, per database at the catalog's schema
# version: every trigger and index exactly (name and text); every table after normalising the white space of
# its text (a column added by ALTER TABLE leaves another spelling, not another table); the tables SQLite keeps for a
# full-text index (``<name>_data`` …) by their presence only, their text depends on the SQLite version. Nothing else
# is allowed to differ, except the variants named in ``ALLOWED``.

CATALOG = "schema_catalog.json"
SHADOW_SUFFIXES = ("_data", "_idx", "_content", "_docsize", "_config")
# Differences that are known and harmless, each named with its reason. SQLite's statistics tables are made by
# ``ANALYZE`` (nothing in the program runs it; a person or a tool may).
ALLOWED = {("table", "sqlite_stat1"), ("table", "sqlite_stat4")}
# Tables whose text may differ from the catalog in one named way, each replacement applied to the found text before
# the comparison: an index of originals from before the workspaces (before 26.10.2026) has the default value
# 'unclassified' for the column ``scope``; the program always gives the scope when it stores a retrieval.
VARIANTS = {("index.sqlite3", "retrievals"): (("scope TEXT NOT NULL DEFAULT 'unclassified'", "scope TEXT NOT NULL"),)}


@functools.lru_cache(maxsize=1)
def catalog() -> dict:
    """The recorded structure: per file name its schema version and its objects ``(type, name) -> (table, text)``."""
    from importlib.resources import files
    import json
    recorded = json.loads(files("open_intelligence.data").joinpath(CATALOG).read_text())["databases"]
    return {name: {"version": entry["version"],
                   "objects": {(kind, obj): (table, sql) for kind, obj, table, sql in entry["objects"]}}
            for name, entry in recorded.items()}


def _spelling(sql: str | None) -> str | None:
    """The text of a table with its white space normalised: runs of white space are one space, none beside a
    bracket or a comma, none at the end, no closing semicolon."""
    if sql is None:
        return None
    return re.sub(r"\s*([(),])\s*", r"\1", " ".join(sql.split())).rstrip(" ;")


def _shadows(objects) -> set[str]:
    """The names of the tables SQLite keeps for the full-text indexes among ``objects``."""
    virtual = [name for (kind, name), (_, sql) in objects.items()
               if kind == "table" and sql and sql.upper().startswith("CREATE VIRTUAL TABLE")]
    return {name + suffix for name in virtual for suffix in SHADOW_SUFFIXES}


def compare(name: str, version: int, found: dict, *, skip=frozenset()):
    """(problems, notes) of a database named ``name`` at schema ``version`` whose objects are ``found`` (``(type,
    name) -> (table, text)``), against the recorded catalog. ``skip``: triggers another check reports already (the
    erasure triggers, ``erasure.check``). The lines name only kinds and names of objects, never a text."""
    want = catalog()[name]
    if version > want["version"]:
        return [f"schema version {version} is newer than this program knows ({want['version']}); its structure "
                "was not compared"], []
    if version < want["version"]:
        return [], [f"schema version {version} is older than today's ({want['version']}); its structure was not "
                    "compared (the next program that writes it brings it up to date)"]
    shadows = _shadows(want["objects"])
    problems = []
    for key in sorted(set(want["objects"]) | set(found)):
        kind, obj = key
        if kind == "trigger" and obj in skip:
            continue
        if key not in found:
            problems.append(f"{kind} {obj} is missing")
        elif key not in want["objects"]:
            if key not in ALLOWED:
                problems.append(f"{kind} {obj} is not of this schema")
        elif kind == "table" and obj in shadows:
            continue
        else:
            # the text names the table (an index SQLite makes for a key has none, and its name names the table)
            sql, want_sql = found[key][1], want["objects"][key][1]
            for variant, today in VARIANTS.get((name, obj), ()) if kind == "table" else ():
                sql = _spelling(sql).replace(variant, today)
            if (_spelling(sql) != _spelling(want_sql)) if kind == "table" else (sql != want_sql):
                problems.append(f"{kind} {obj} is changed")
    return problems, []


def objects_of(db) -> dict:
    """``(type, name) -> (table, text)`` of every object in the schema of the connection ``db``."""
    return {(kind, obj): (table, sql) for kind, obj, table, sql in
            db.execute("SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall()}


def structure(path) -> tuple[list[str], list[str]]:
    """(problems, notes) of the structure of the database at ``path`` against the recorded catalog, each line
    beginning with the file name. Reads only (``open_read_only``), never waits; a database that is not there has
    none. One that cannot be read now is one problem line with the name of the error."""
    path = Path(path)
    if not path.exists():
        return [], []
    try:
        db = sqlite_schema.open_read_only(path, timeout=0)
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            found = objects_of(db)
        finally:
            db.close()
    except sqlite3.Error as error:
        return [f"database {path.name}: its structure was not compared "
                f"({getattr(error, 'sqlite_errorname', None) or type(error).__name__})"], []
    problems, notes = compare(path.name, version, found)
    return ([f"database {path.name}: {p}" for p in problems], [f"database {path.name}: {n}" for n in notes])

"""Recording the query plans of the statements the product code really runs (K3a, T3; criterion P4a).

``recording`` wraps ``sqlite3.connect`` for the length of a block: every connection opened inside it is a
``sqlite3.Connection`` whose ``execute`` asks SQLite, on the same connection and with the same parameters, for
the plan of the statement (``EXPLAIN QUERY PLAN``) immediately before it runs it. So a test looks at the statement
the domain modules sent to the database a moment ago, in the database they filled, never at a line of SQL it wrote
itself. Nothing else changes: the statement runs as it would, with the pragmas, functions and transactions of the
store that opened the connection.

What counts as going through a whole table (``Statement.full_passes``):

- ``SCAN <table>``: every row is visited;
- ``SCAN <table> USING [COVERING] INDEX …``: every entry of the index is visited (an index scan without a bound);
- ``… USING AUTOMATIC … INDEX``: SQLite builds an index for this one statement, which reads the whole table.

``SEARCH <table> USING …`` (a key, or a bounded range of an index or of the rowid) is none. A plan names a table by
the alias the statement gives it; the alias is resolved from the statement's own ``FROM`` and ``JOIN`` clauses.

The plan of a plain ``INSERT … VALUES`` is not read: it has no rows of its own to look for, and what SQLite lists
for it are the checks of the foreign keys that point at the new row (``SCAN`` of each child table without an index
on its key). They are compiled into every such insert on a table with triggers, but run only while a foreign-key
violation is waiting for that row (``OP_FkIfZero`` jumps over them otherwise), so they say nothing about what the
statement reads.

``Statement.bound`` is the number of values the statement was given (shown with the statement).

``counting`` measures the **effort** of a block instead of its plans: the number of steps SQLite's virtual
machine takes on the connections opened inside it (``set_progress_handler`` with an interval of 1: one call per
instruction). A step is a row visited, a column compared, a key looked up; a search by a key takes the same
number of steps whatever the size of the table, a pass over a table or over all entries of an index for one
value takes several steps for every row. The count is exact and the same on every run, so the same check on two
stores of different size can be compared without a clock.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import sqlite3

_PLANNED = re.compile(r"\s*(SELECT|INSERT|UPDATE|DELETE|REPLACE|WITH)\b", re.I)
_STEP = re.compile(r"(SCAN|SEARCH)\s+(?:TABLE\s+)?(\S+)(.*)", re.S)
_PLAIN_INSERT = re.compile(r"\s*(?:INSERT|REPLACE)\b(?:\s+OR\s+\w+)?\s+INTO\s+\"?\w+\"?\s*(?:\([^)]*\))?\s*VALUES\b",
                           re.I)
_SOURCE = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE)\s+\"?([A-Za-z_]\w*)\"?(?:\s+(?:AS\s+)?([A-Za-z_]\w*))?", re.I)
_NO_ALIAS = {"where", "on", "join", "left", "inner", "cross", "outer", "natural", "order", "group", "limit", "using",
             "set", "union", "except", "intersect", "having", "indexed", "not", "values", "select", "default"}


@dataclass(frozen=True)
class Statement:
    """One statement the product code ran: the database file, the SQL as sent, and its plan."""
    database: str
    sql: str
    plan: tuple[str, ...]
    bound: int = 0

    def tables(self) -> dict[str, str]:
        """{name the plan may use: table} for every table the statement reads or writes."""
        found = {}
        for table, alias in _SOURCE.findall(self.sql):
            found[table.lower()] = table.lower()
            if alias and alias.lower() not in _NO_ALIAS:
                found[alias.lower()] = table.lower()
        return found

    def names(self, table: str) -> set[str]:
        """The names by which this statement refers to ``table`` (the table itself and its aliases)."""
        return {name for name, real in self.tables().items() if real == table}

    def reads(self, table: str) -> bool:
        return bool(self.names(table))

    def looks_up(self, table: str, column: str) -> bool:
        """Whether the statement restricts ``table`` by a value given for ``column`` (``column = ?``,
        ``column = :name`` or ``column IN (…)``), by whatever name it refers to the table."""
        names = self.names(table)
        if not names:
            return False
        several = len({real for real in self.tables().values()}) > 1
        for prefix, _ in re.findall(rf"(?<![\w.])(?:(\w+)\.)?{column}\s*(=\s*[?:@$]|IN\s*\()", self.sql, re.I):
            if prefix.lower() in names or (not prefix and not several):
                return True
        return False

    def full_passes(self) -> list[tuple[str, str]]:
        """(table, plan line) for every table this statement goes through as a whole."""
        tables, found = self.tables(), []
        if _PLAIN_INSERT.match(self.sql):
            return found  # only the foreign-key checks of the new row, which do not run (module docstring)
        for line in self.plan:
            step = _STEP.match(line.strip())
            if step is None:
                continue
            kind, name, rest = step.groups()
            if name.startswith("(") or name.upper() in ("SUBQUERY", "CONSTANT", "CO-ROUTINE"):
                continue  # the rows of a subquery or of a list of values, not a stored table
            if kind.upper() == "SCAN" or "AUTOMATIC" in rest.upper():
                found.append((tables.get(name.lower(), name.lower()), line.strip()))
        return found

    def passes_of(self, tables) -> list[tuple[str, str]]:
        return [(table, line) for table, line in self.full_passes() if table in tables]

    def shown(self) -> str:
        return (f"[{self.database}] {' '.join(self.sql.split())}  ({self.bound} values given)\n      "
                + "\n      ".join(self.plan or ("(no plan)",)))


class _Recording(sqlite3.Connection):
    """A connection that notes the plan of every data statement before running it."""
    k3a_log: list | None = None
    k3a_database: str = ""

    def execute(self, sql, parameters=(), /):
        if self.k3a_log is not None and isinstance(sql, str) and _PLANNED.match(sql):
            cursor = super().cursor()
            cursor.row_factory = None
            try:
                plan = tuple(row[3] for row in cursor.execute("EXPLAIN QUERY PLAN " + sql, parameters))
            except sqlite3.Error as error:  # the statement itself fails the same way a moment later
                plan = (f"(no plan: {type(error).__name__})",)
            finally:
                cursor.close()
            self.k3a_log.append(Statement(self.k3a_database, sql, plan, len(parameters)))
        return super().execute(sql, parameters)


def _file(database, root) -> str:
    """The database file as a path relative to the store (``wissen.sqlite3`` of the public area,
    ``workspaces/<id>/wissen.sqlite3`` of a workspace), whatever form the connection was asked for in."""
    text = str(database)
    if text.startswith("file:"):
        text = text[5:].split("?", 1)[0]
    path = Path(text)
    try:
        return str(path.resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(path)


@contextmanager
def recording(monkeypatch, root):
    """Within the block: the list of every data statement run on any SQLite connection opened inside it, in
    order, each with its plan. ``root``: the store, for naming the database files."""
    log: list[Statement] = []
    connect = sqlite3.connect

    def recorded(database, *args, **options):
        options.setdefault("factory", _Recording)
        connection = connect(database, *args, **options)
        if isinstance(connection, _Recording):
            connection.k3a_log, connection.k3a_database = log, _file(database, root)
        return connection
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", recorded)
        yield log


@contextmanager
def counting(monkeypatch, root, only: str = ""):
    """Within the block: ``{database file: steps of SQLite's virtual machine}`` for every connection opened
    inside it (``only``: just the databases whose file name ends so). Nothing else changes."""
    steps: dict[str, int] = {}
    connect = sqlite3.connect

    def counted(database, *args, **options):
        connection = connect(database, *args, **options)
        name = _file(database, root)
        if name.endswith(only):
            steps.setdefault(name, 0)

            def step() -> int:
                steps[name] += 1
                return 0
            connection.set_progress_handler(step, 1)
        return connection
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", counted)
        yield steps

"""Faults of a knowledge database that SQLite does not report by itself (K3a, #198 section 4.3, „Prüfauftrag 4“).

Each leaves a database that opens and answers: an index that is formally sound and declared complete but lacks
an entry, or a table or an index whose first page is a sound, empty page. A reading that trusts the damaged
structure gets a wrong answer and no error. For tests only; the database must be closed while it is changed.
"""

from __future__ import annotations

import sqlite3

TABLE_LEAF, INDEX_LEAF = 0x0D, 0x0A


def lacking(path, index: str, table: str, columns: str, without: str) -> None:
    """``index`` rebuilt without the rows ``without`` names (a condition on ``table``), and declared in the
    schema as the complete index it was: SQLite uses it for every lookup and misses those rows."""
    db = sqlite3.connect(path)
    try:
        declared = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (index,)).fetchone()[0]
        db.execute(f"DROP INDEX {index}")
        db.execute(f"CREATE INDEX {index} ON {table}({columns}) WHERE NOT ({without})")
        db.execute("PRAGMA writable_schema=ON")
        db.execute("UPDATE sqlite_master SET sql = ? WHERE name = ?", (declared, index))
        db.execute("PRAGMA writable_schema=OFF")
        db.commit()
    finally:
        db.close()


def misnaming(path, index: str, table: str, built_on: str) -> None:
    """``index`` rebuilt on other columns (``built_on``) and declared in the schema as the index it was: it has
    an entry for every row, as many as before, and each names other values than its row holds."""
    db = sqlite3.connect(path)
    try:
        declared = db.execute("SELECT sql FROM sqlite_master WHERE name = ?", (index,)).fetchone()[0]
        db.execute(f"DROP INDEX {index}")
        db.execute(f"CREATE INDEX {index} ON {table}({built_on})")
        db.execute("PRAGMA writable_schema=ON")
        db.execute("UPDATE sqlite_master SET sql = ? WHERE name = ?", (declared, index))
        db.execute("PRAGMA writable_schema=OFF")
        db.commit()
    finally:
        db.close()


def _first_page(path, name: str) -> tuple[int, int]:
    db = sqlite3.connect(path)
    try:
        page = db.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (name,)).fetchone()[0]
        return page, db.execute("PRAGMA page_size").fetchone()[0]
    finally:
        db.close()


def emptied(path, name: str, kind: int) -> None:
    """The first page of the table or index ``name`` overwritten by a sound page of its kind without a single
    entry: the structure reads as empty."""
    page, size = _first_page(path, name)
    with open(path, "r+b") as file:
        file.seek((page - 1) * size)
        file.write(bytes([kind, 0, 0, 0, 0]) + (size % 65536).to_bytes(2, "big") + b"\x00" + bytes(size - 8))


def unreadable(path, name: str) -> None:
    """The first page of the table or index ``name`` overwritten by zeros: reading it fails."""
    page, size = _first_page(path, name)
    with open(path, "r+b") as file:
        file.seek((page - 1) * size)
        file.write(bytes(size))


def key_of(path, table: str) -> str:
    """The name of the index SQLite keeps for the first unique key of ``table`` (``sqlite_autoindex_…``)."""
    db = sqlite3.connect(path)
    try:
        return db.execute("SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql IS NULL "
                          "ORDER BY name LIMIT 1", (table,)).fetchone()[0]
    finally:
        db.close()

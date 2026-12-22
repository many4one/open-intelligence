"""Compacting the databases of a store: every database file written anew, so that no piece of deleted text stays in
its unused page space (#207 Paket 13, finding E1, way B; owner decision of 20.12.2026).

Why: ``secure_delete`` overwrites a row when it is deleted. When SQLite rebalances the pages of a table it moves cells
of rows that are still there and may leave copies of them in the unused space of a page (the gap between the cell
pointers and the cell content, or a freeblock). When such a row is deleted later, its overwritten cell is gone, but
the earlier copy stays in the file. ``VACUUM`` writes every page anew from the rows that are there: afterwards no
such copy is left. Until then a deletion's output says that pieces may remain in the free space of the files
(``FREE_SPACE``), naming the command (``knowledge compact``).

How (``compact``), for every database of the partitions given (the public area: its own and every workspace's; a
workspace: its own), one after the other:

- Only under the exclusive deletion lock, taken without waiting, and only while no deletion is open (the caller says
  how many are): otherwise nothing is done.
- Every database is examined first (``store_check.examine``, its catalog only): another program writing it, a file
  that is no database or cannot be opened, or an interrupted write in another partition than the caller's own (none
  is restored there, as by the public area's ``knowledge verify``) refuses the whole compaction before anything is
  written. Then an interrupted write of the own partition (also of an earlier compaction that was ended) is rolled
  back to the last saved state through the store's own connection (``store_check.restore``) and said.
- The free space is checked first: the rollback journal of ``VACUUM`` takes about the size of the file in its folder,
  and SQLite's temporary copy (only the rows that are there, removed when it closes) about the same in the folder for
  temporary files; on one device both.
- ``VACUUM`` runs in place, through the store's own connection (``opener``), never bringing a schema up to date
  (``sqlite_schema.reading_only``). It holds the write lock for its whole time and shuts readers out while it writes
  the file back (minutes for a large document index). Ended at any point (killed, power gone), the database is either
  the old one (its rollback journal brings it back at the next opening) or the new one, whole.
- Nothing of the content changes. ``VACUUM`` keeps every row id of a table with an INTEGER PRIMARY KEY or with any
  index (SQLite copies them so); only a table with neither gets new row ids, numbered in the old order. Such a table
  whose row ids are not 1..n is not compacted (``renumbered``): none of the package's tables is one (the full-text
  index of the documents refers to ``chunks.id``, an INTEGER PRIMARY KEY); SQLite's ``sqlite_sequence`` is passed over
  (it is read by name). The number of rows of every table is compared before and after, and the full
  ``integrity_check`` runs after. Counting before and ``VACUUM`` cannot be one transaction (``VACUUM`` refuses one):
  a program that writes the database between them (one that does not take the deletion lock, the Redaktion writing
  an article) changes the count without any damage. SQLite says whether another connection committed meanwhile
  (``PRAGMA data_version``, which the own ``VACUUM`` does not change): then a differing count is said as such, exit 3,
  not as damage; a differing count without such a write, or a finding of the check, is exit 5. A step after the
  ``VACUUM`` that fails (another program holding the file longer than ``BUSY_MS``) is said as compacted and not
  checked (``UNCHECKED``), never as "nichts geändert"; exit 3, provisionally.
- Each database reports its size before and after and the time it took. Never a path, never content."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import sqlite3
import time

from open_intelligence.data import sqlite_schema, store_check

COMMAND = "knowledge compact"
# The one German sentence every deletion's output adds (owner decision of 20.12.2026, E1 way B).
FREE_SPACE = ("Teile des gelöschten Texts können noch im freien Platz der Datenbankdateien stehen, bis der Speicher "
              "verdichtet ist („knowledge compact“, für einen Arbeitsbereich mit --workspace).")
BUSY_MS = 5000          # how long VACUUM waits for the lock it needs (SQLite's busy timeout)
MARGIN = 64 * 1024 * 1024   # free space kept beyond what VACUUM needs

COMPACTED, REFUSED, NOT_RUN = "compacted", "refused", "not run"
# The closing line, only when every database was compacted (``Report.complete``). The rollback journal of this very
# run held the old pages and is only deleted, as the file system may keep what it held before.
DONE = ("Im freien Platz dieser Dateien steht nichts Gelöschtes mehr. Was das Dateisystem, der Datenträger oder eine "
        "Sicherung schon früher behalten hat, auch das beim Verdichten gelöschte Rücksetzjournal, erreicht das "
        "Verdichten nicht.")
# A database compacted while another program wrote it (exit 3, no damage; see the module's text).
WRITTEN_MEANWHILE = "verdichtet, während ein anderes Programm sie schrieb"
# A database written anew whose check after it could not run (a step after the VACUUM failed, mostly because another
# program held the file longer than ``BUSY_MS``): it is compacted, but neither the counts nor ``integrity_check`` are
# known, so the closing line is not said (exit 3, provisionally; question 6 to the owner, final review K1 N1).
# What ``knowledge verify --documents-index`` can still do afterwards: SQLite's full check of the file's structure; the
# row counts before the ``VACUUM`` are gone, so it cannot compare them (final review K2-5).
VERIFY_LATER = "„knowledge verify --documents-index“ prüft ihren Aufbau, die Zahl der Zeilen vorher kennt es nicht"
UNCHECKED = "verdichtet, doch die Prüfung danach ließ sich nicht ausführen{why}; nicht geprüft. " + VERIFY_LATER


@dataclass
class Database:
    """What happened to one database: its file name and place (``""`` the own partition, ``"workspace <id8>"``),
    the state, its size before and after in bytes, the seconds, why it was refused (German, without a path), and
    whether its file was written anew (``rewritten``: also when it is not ``COMPACTED`` because the check after the
    ``VACUUM`` could not run, found something, or the counts differ; final review K2-4)."""
    name: str
    where: str
    state: str
    before: int = 0
    after: int = 0
    seconds: float = 0.0
    detail: str = ""
    rewritten: bool = False

    def as_dict(self) -> dict:
        return dict(self.__dict__)


@dataclass
class Report:
    databases: list[Database] = field(default_factory=list)
    restored: list[str] = field(default_factory=list)       # "database X (of …)": an interrupted write rolled back
    refused: str = ""                                       # why nothing was done (German, without a path)

    @property
    def complete(self) -> bool:
        return not self.refused and all(d.state == COMPACTED for d in self.databases)

    def as_dict(self) -> dict:
        return {"databases": [d.as_dict() for d in self.databases], "restored": list(self.restored),
                "refused": self.refused, "complete": self.complete}


def _place(name: str, where: str) -> str:
    return f"{name}" + (f" ({'Arbeitsbereich ' + where.split()[1] if where.startswith('workspace ') else where})"
                        if where else "")


def renumbered(db) -> list[str]:
    """The tables whose row ids ``VACUUM`` would number anew: a table with row ids, without an INTEGER PRIMARY KEY and
    without any index, whose row ids are not exactly 1..n (also a row id of 0 or below: SQLite's ``sqlite_sequence``
    is passed over: it is read by name)."""
    found = []
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name <> 'sqlite_sequence' "
                              "AND sql NOT LIKE 'CREATE VIRTUAL TABLE%' ORDER BY name").fetchall():
        quoted = '"' + name.replace('"', '""') + '"'
        if db.execute(f"PRAGMA index_list({quoted})").fetchall():
            continue                                       # an index: SQLite copies the row ids
        if any(c[5] for c in db.execute(f"PRAGMA table_xinfo({quoted})").fetchall()):
            continue            # a primary key without an index of its own is the row id (INTEGER PRIMARY KEY)
        try:
            count, lowest, highest = db.execute(f"SELECT count(*), min(rowid), max(rowid) FROM {quoted}").fetchone()
        except sqlite3.OperationalError:                   # WITHOUT ROWID (with its primary key as index, above)
            continue
        if count and (lowest != 1 or highest != count):    # 1..n exactly: no gap, nothing at 0 or below
            found.append(name)
    return found


def counts(db) -> dict[str, int]:
    """The number of rows of every table that is stored (the full-text index's own tables included)."""
    return {name: db.execute('SELECT count(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0]
            for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND "
                                      "sql NOT LIKE 'CREATE VIRTUAL TABLE%' ORDER BY name").fetchall()}


def _temporary_folder() -> Path:
    """Where SQLite puts its temporary copy on this system: its order of places on Unix, last the current folder.
    (Only measured here; nothing of this package is put there, K1 R12.)"""
    for candidate in (os.environ.get("SQLITE_TMPDIR"), os.environ.get("TMPDIR"), "/var/tmp", "/usr/tmp", "/tmp"):
        if candidate and os.path.isdir(candidate):
            return Path(candidate)
    return Path(".")


def space_wanting(path: Path) -> str:
    """'' if there is room for compacting the database at ``path``; else why not (German, sizes only)."""
    size = path.stat().st_size
    folder, temporary = path.parent, _temporary_folder()
    need = {os.stat(folder).st_dev: size + MARGIN}
    device = os.stat(temporary).st_dev
    need[device] = need.get(device, 0) + size + MARGIN
    for dev, want in need.items():
        place = folder if dev == os.stat(folder).st_dev else temporary
        free = shutil.disk_usage(place).free
        if free < want:
            return (f"nicht genug freier Platz: gebraucht etwa {_size(want)}, frei {_size(free)} "
                    f"({'im Ordner des Speichers' if place == folder else 'im Ordner für temporäre Dateien'})")
    return ""


def _size(n: int) -> str:
    return f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{n / 1024 ** 2:.1f} MB"


def compact(partitions, *, open_deletions: int, lock) -> Report:
    """Compact every database of ``partitions`` (``(where, directory, opener)``: ``where`` ``""`` for the caller's own
    partition, else ``"workspace <id8>"``; ``opener``: ``(name) -> the store's own connection``, a context manager).
    An interrupted write is restored only in the own partition.
    ``lock``: a context manager that takes the exclusive deletion lock without waiting (raises ``BlockingIOError``
    when it is held). See the module's text."""
    report = Report()
    try:
        held = lock()
        held.__enter__()
    except BlockingIOError:
        report.refused = ("Nicht verdichtet: eine Löschung oder ein Schreiben abgeleiteter Daten läuft gerade; "
                          "später noch einmal")
        return report
    try:
        if open_deletions:
            report.refused = (f"Nicht verdichtet: {open_deletions} Löschung(en) sind offen; erst „originals "
                              "purge-derived --confirm“, dann noch einmal")
            return report
        found, interrupted = [], []
        for where, directory, opener in partitions:       # everything examined before anything is written
            for name in store_check.FILES:
                path = Path(directory) / name
                if not os.path.lexists(path):
                    continue
                state = store_check.examine(path, where=where, content=False)
                if state is not None and state.state == store_check.INTERRUPTED and not where:
                    interrupted.append((where, directory, opener, name))
                elif state is not None:
                    report.refused = "Nicht verdichtet, nichts geändert: " + _why(state, name, where)
                    return report
                found.append((where, path, opener))
        for where, directory, opener, name in interrupted:
            state = store_check.restore(lambda _w, _d, _s, n, o=opener: o(n), where, Path(directory), "", name,
                                        content=False)
            if state is not None:
                report.refused = ("Nicht verdichtet: " + _why(state, name, where)
                                  + (" (zurückgesetzt: " + ", ".join(report.restored) + ")" if report.restored else ""))
                return report
            report.restored.append(_place(name, where))
        for index, (where, path, opener) in enumerate(found):
            done = _one(where, path, opener)
            report.databases.append(done)
            if done.state != COMPACTED:
                report.databases += [Database(p.name, w, NOT_RUN) for w, p, _ in found[index + 1:]]
                break
        return report
    finally:
        held.__exit__(None, None, None)


def _why(state, name: str, where: str) -> str:
    """Why a database found by ``store_check.examine`` refuses the compaction (German, fixed sentences, no path)."""
    place = "Datenbank " + _place(name, where)
    if state.state == store_check.BUSY:
        return f"{place}: ein anderes Programm schreibt sie gerade; später noch einmal"
    if state.state == store_check.INTERRUPTED:
        return (f"{place}: ein Schreiben wurde unterbrochen; „knowledge verify --workspace {where.split()[1]}“ "
                "stellt den letzten gespeicherten Stand wieder her") if where.startswith("workspace ") else \
            f"{place}: ein Schreiben wurde unterbrochen und ließ sich nicht zurücksetzen; „knowledge verify“ nennt es"
    if state.state == store_check.DAMAGED:
        return f"{place} ist beschädigt; „knowledge verify --documents-index“ nennt es"
    return f"{place} ließ sich nicht öffnen oder ist keine Datenbank; „knowledge verify“ nennt es"


def _version(db) -> int:
    """SQLite's counter of commits by other connections (``PRAGMA data_version``): it changes when another connection
    commits to the database, never by this connection's own writes (its ``VACUUM`` included)."""
    return int(db.execute("PRAGMA data_version").fetchone()[0])


def _checked(db) -> list[str]:
    """SQLite's full check of the database written anew: ``["ok"]`` if it is whole."""
    return [str(r[0]) for r in db.execute(f"PRAGMA integrity_check({store_check.LIMIT})").fetchall()]


def _one(where: str, path: Path, opener) -> Database:
    done = Database(path.name, where, REFUSED, before=path.stat().st_size)
    wanting = space_wanting(path)
    if wanting:
        done.detail = wanting
        return done
    began = time.monotonic()
    vacuumed = False
    try:
        with sqlite_schema.reading_only(), opener(path.name) as db:
            if db.in_transaction:
                db.execute("COMMIT")
            moved = renumbered(db)
            if moved:
                done.detail = ("nicht verdichtet: die Tabelle(n) " + ", ".join(moved) + " bekämen neue Zeilennummern "
                               "(ohne INTEGER PRIMARY KEY und ohne Index)")
                return done
            seen = _version(db)
            before = counts(db)
            db.execute(f"PRAGMA busy_timeout = {BUSY_MS}")
            db.execute("VACUUM")
            vacuumed = True                 # from here on the file is written anew: never "nichts geändert"
            after = counts(db)
            rows = _checked(db)
            written = _version(db) != seen
    except sqlite_schema.Behind:
        done.detail = ("nicht verdichtet: die Datenbank hat ein älteres Format, und Verdichten bringt keine Datenbank "
                       "auf ein neueres; nichts geändert")
        return done
    except sqlite3.Error as error:
        name = getattr(error, "sqlite_errorname", None) or type(error).__name__
        busy = _busy(error)
        if vacuumed:
            return _unchecked(done, path, began, " (ein anderes Programm benutzt die Datei)" if busy else f" ({name})")
        done.detail = ("nicht verdichtet: ein anderes Programm benutzt die Datei" if busy else
                       f"nicht verdichtet ({name})") + "; nichts geändert"
        return done
    except Exception as error:  # noqa: BLE001 - a store that refuses to open (a schema it does not know …)
        if vacuumed:            # a store's own error (``StoreError``) may wrap SQLite's "busy"
            return _unchecked(done, path, began, " (ein anderes Programm benutzt die Datei)" if _busy(error) else
                              f" ({type(error).__name__})")
        done.detail = ("nicht verdichtet: ein anderes Programm benutzt die Datei" if _busy(error) else
                       f"nicht verdichtet ({type(error).__name__})") + "; nichts geändert"
        return done
    done.seconds = round(time.monotonic() - began, 1)
    done.after = path.stat().st_size
    done.rewritten = True
    if rows != ["ok"]:                               # a finding of the check is damage, whoever wrote meanwhile
        done.detail = "verdichtet, aber die Prüfung danach (integrity_check) fand etwas; „knowledge verify " \
                      "--documents-index“ nennt es"
        return done
    if after != before and written:
        done.detail = (WRITTEN_MEANWHILE + "; die Zahl der Zeilen vorher und nachher ist darum nicht vergleichbar. "
                       "Die anderen Programme schließen und noch einmal verdichten")
        return done
    if after != before:
        changed = sorted(t for t in set(before) | set(after) if before.get(t) != after.get(t))
        done.detail = ("verdichtet, aber die Zahl der Zeilen von " + ", ".join(changed) + " ist danach eine andere, "
                       "ohne dass ein anderes Programm geschrieben hat; " + VERIFY_LATER)
        return done
    done.state = COMPACTED
    return done


def _busy(error: BaseException) -> bool:
    """Whether ``error``, or an error it was raised from or while handling, is SQLite's "busy" or "locked"."""
    seen = 0
    while error is not None and seen < 8:
        if isinstance(error, sqlite3.Error) and (getattr(error, "sqlite_errorcode", 0) or 0) & 0xFF in (5, 6):
            return True
        error, seen = error.__cause__ or error.__context__, seen + 1
    return False


def _unchecked(done: Database, path: Path, began: float, why: str) -> Database:
    """The database was written anew, but a step after the ``VACUUM`` failed: said as compacted and not checked,
    with its size after (finding N1 of the final review's correction 1)."""
    done.seconds = round(time.monotonic() - began, 1)
    done.after = path.stat().st_size
    done.rewritten = True
    done.detail = (UNCHECKED.format(why=why)
                   + f" ({_size(done.before)} → {_size(done.after)}, {done.seconds:g} s)")
    return done


def lines(report: Report) -> list[str]:
    """The output of ``knowledge compact``: one line per database (German, sizes and seconds, no path)."""
    if report.refused:
        return [report.refused]
    out = [f"Wiederhergestellt (ein Schreiben war unterbrochen): {place}" for place in report.restored]
    for d in report.databases:
        place = _place(d.name, d.where)
        if d.state == COMPACTED:
            out.append(f"{place}: verdichtet, {_size(d.before)} → {_size(d.after)}, {d.seconds:g} s")
        elif d.state == NOT_RUN:
            out.append(f"{place}: nicht verdichtet (abgebrochen nach dem Fehler davor)")
        else:
            out.append(f"{place}: {d.detail}")
    if not report.databases:
        out.append("Keine Datenbank zu verdichten.")
    elif report.complete:
        out.append(DONE)
    return out

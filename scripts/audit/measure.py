#!/usr/bin/env python3
"""Measurements for the architecture and code audit after C2.3 (docs/audits/architecture-audit-after-c2-3.md)
and the measuring base of K3a (issue #198, section 4.14; docs/audits/korrekturplan-vor-c2-4.md, section 4.3).

Builds synthetic stores **through the domain modules** (import core, original store, ``KnowledgeStore``,
``Articles``, ``Exporter``, ``Collections``, ``CaseStore``, ``WorkspaceRegistry``, the research releases and the
deletion of originals) and measures selected operations. Nothing here changes product code: every
instrumentation wraps functions in this process only. The script's own SQL is limited to counting rows (so that
an interrupted build can go on where it stopped, and for the inventory of a data set), to reading query plans,
and, in the old ``blocks`` series only, to adding rows to the table of blocks in a throw-away copy of the store.

Three kinds of run, never mixed in one process (the kind follows from the command):

- **count** (``count``, and the older ``run``, ``profile``, ``plans``, ``blocks``, ``scaling``, ``deletion``):
  ``sqlite3.connect`` counts statements, connections and exact repetitions; ``KnowledgeStore._transaction`` is
  wrapped (the older, coarse write-lock time: opening and waiting included); the protection checks are wrapped
  to count their calls and repetitions (P5). Times of such a run are not measurements.
- **time** (``time``; also ``build`` unless ``--count``): nothing is wrapped at all, no counting connection, no
  trace, no transaction wrapper. ``OI_AUDIT_PLAIN=1`` forces this kind for the older commands too.
- **locks** (``locks``): only the three time stamps of a write transaction, taken on the connection: when the
  connection was asked for, when ``BEGIN IMMEDIATE`` returned, when ``COMMIT``/``ROLLBACK`` ended. Nothing is
  counted.

Data sets (``build``): ``klein``, ``mittel`` and ``p6`` (the complete data set of criterion P6) with a seed
and with protected content made through the domain modules; ``gross`` is the older row of the audit (10
articles, no protected content) and stays as it was. A data set is built once, at the place it is kept
(``<dir>/ausgang/store``; exports record their absolute folder), frozen with a manifest (``freeze``) and never
measured itself: every measurement works on a copy (reading writes today, ``_sweep``).

    uv run python scripts/audit/measure.py build   --root DIR/ausgang/store --size klein|mittel|p6 --seed N
                                                   [--phases a,b,…] [--time-limit SECONDS] [--count]
    uv run python scripts/audit/measure.py freeze  --root DIR/ausgang/store      # manifest beside the data set
    uv run python scripts/audit/measure.py verify  --root DIR/ausgang/store      # still the frozen data set?
    uv run python scripts/audit/measure.py inventory --root DIR/ausgang/store    # protected content (on a copy)
    uv run python scripts/audit/measure.py count   --root … [--root …] [--only NAME,…] [--skip NAME,…] --json F
    uv run python scripts/audit/measure.py time    --root … [--root …] [--only …] [--repeat 3] --json F
    uv run python scripts/audit/measure.py locks   --root … [--only …] [--repeat 3] --json F
    uv run python scripts/audit/measure.py sperren --root DIR/ausgang/store --out DIR2 [--counts 0,1000,10000]
    uv run python scripts/audit/measure.py p4b     --base DIR [--series aussagen,dokumente]
    uv run python scripts/audit/measure.py extrapolate --state FILE [--state FILE …]   # P6 from build curves

The older commands work as before on one store, in place:

    uv run python scripts/audit/measure.py run     --root DIR [--only NAME,…] [--skip NAME,…] [--repeat 3]
    uv run python scripts/audit/measure.py profile --root DIR --only NAME
    uv run python scripts/audit/measure.py deletion --root DIR      # works on a copy of the store
    uv run python scripts/audit/measure.py scaling  --root DIR [--series bereiche,dokument,aussagen,teile]
    uv run python scripts/audit/measure.py plans   --root DIR --only NAME,…   # statements that read a whole table
    uv run python scripts/audit/measure.py blocks  --root DIR --only NAME,… [--counts 0,1000,10000]

``--variant sha-index`` (run, profile) is a counter-experiment: one change tried in this process only, to
measure what it would bring (see ``VARIANTS``). It changes no file of the package.

A „statement“ is one call of ``execute``/``executemany``/``executescript`` on a connection or a cursor (what a
profile shows as ``sqlite3.Connection.execute``), including the PRAGMAs every new connection runs. An „exact
repetition“ is a statement whose text and parameters were already executed earlier in the same measured
operation; in an operation that writes nothing, its answer cannot have changed inside this database. The
**repetition rate of P5** is another number: of all calls of the protection checks in one operation
(``CHECKED``), the share whose function and arguments occurred earlier in the same operation. Times depend on
the machine; counts do not.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import resource
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time
import tracemalloc


def _kind_of_run() -> str:
    """count | plain | locks, decided before anything is wrapped (see the module text)."""
    if os.environ.get("OI_AUDIT_PLAIN") == "1":
        return "plain"
    argv = sys.argv[1:]
    command = argv[0] if argv else ""
    if command == "locks":
        return "locks"
    if command in ("time", "freeze", "verify", "inventory", "sperren", "p4b", "extrapolate"):
        return "plain"
    if command == "build":
        return "count" if "--count" in argv else "plain"
    return "count"


MODE = _kind_of_run()
PLAIN = MODE != "count"

# -- instrumentation: installed before the package opens any database ------------------------------------------------


class Meter:
    def __init__(self):
        self.reset()

    def reset(self):
        self.statements = 0
        self.pragmas = 0
        self.repeats = 0
        self.keys: set[int] = set()
        self.keys_full = False
        self.connections = 0
        self.by_text: Counter = Counter()
        self.by_database: Counter = Counter()
        self.full: dict[str, tuple[str, str, int]] = {}   # statement -> (database file, full text, parameters)
        self.lock_held = 0.0
        self.lock_longest = 0.0
        self.transactions = 0


METER = Meter()
_connect = sqlite3.connect


def _seen(connection, sql, args) -> None:
    text = " ".join(str(sql).split())
    METER.statements += 1
    if text.startswith("PRAGMA"):
        METER.pragmas += 1
    METER.by_text[text[:140]] += 1
    if text not in METER.full:
        METER.full[text] = (getattr(connection, "oi_path", ""), text, len(args[0]) if args else 0)
    METER.by_database[getattr(connection, "oi_name", "?")] += 1
    if not METER.keys_full:
        key = hash((getattr(connection, "oi_path", ""), text, repr(args)))
        if key in METER.keys:
            METER.repeats += 1
        else:
            METER.keys.add(key)
            METER.keys_full = len(METER.keys) > 3_000_000  # beyond this only a lower bound is reported


class _Cursor(sqlite3.Cursor):
    def execute(self, sql, *args):
        _seen(self.connection, sql, args)
        return super().execute(sql, *args)

    def executemany(self, sql, *args):
        _seen(self.connection, sql, ())
        return super().executemany(sql, *args)

    def executescript(self, sql):
        _seen(self.connection, sql, ())
        return super().executescript(sql)


class _Connection(sqlite3.Connection):
    def execute(self, sql, *args):
        _seen(self, sql, args)
        return super().execute(sql, *args)

    def executemany(self, sql, *args):
        _seen(self, sql, ())
        return super().executemany(sql, *args)

    def executescript(self, sql):
        _seen(self, sql, ())
        return super().executescript(sql)

    def cursor(self, factory=_Cursor):
        return super().cursor(factory)


def _name_connection(connection, database) -> None:
    try:
        connection.oi_path = str(database).split("?")[0].removeprefix("file:")
        connection.oi_name = Path(connection.oi_path).name
    except AttributeError:
        pass


def _counting_connect(database, *args, **options):
    METER.connections += 1
    options.setdefault("factory", _Connection)
    connection = _connect(database, *args, **options)
    _name_connection(connection, database)
    return connection


# The write transactions of a ``locks`` run, one entry each: the database, the time from asking for the
# connection to asking for the write lock (``oeffnen_s``: connect, PRAGMAs, schema check; only for the first
# transaction of a connection), the time ``BEGIN IMMEDIATE`` took (``warten_s``: waiting for the lock) and the
# time from its return to the end of ``COMMIT``/``ROLLBACK`` (``halten_s``: the lock is held).
LOCKS: list[dict] = []


class _LockConnection(sqlite3.Connection):
    def execute(self, sql, *args):
        if sql.__class__ is str and sql[:5] in ("BEGIN", "COMMI", "ROLLB"):
            return _lock_step(self, sql, args)
        return super().execute(sql, *args)


def _lock_step(connection, sql: str, args):
    word = sql.upper().split()
    started = time.perf_counter()
    try:
        result = sqlite3.Connection.execute(connection, sql, *args)
    except BaseException:
        if word[:2] in (["BEGIN", "IMMEDIATE"], ["BEGIN", "EXCLUSIVE"]):
            LOCKS.append({"datenbank": getattr(connection, "oi_name", "?"), "pfad": getattr(connection, "oi_path", ""),
                          "oeffnen_s": None, "warten_s": time.perf_counter() - started, "halten_s": 0.0,
                          "ende": "BEGIN fehlgeschlagen"})
        raise
    ended = time.perf_counter()
    if word[:2] in (["BEGIN", "IMMEDIATE"], ["BEGIN", "EXCLUSIVE"]):
        opening = getattr(connection, "oi_opening", None)
        connection.oi_begin = (started, ended, None if opening is None else started - opening)
        connection.oi_opening = None
    elif word[0] in ("COMMIT", "ROLLBACK") and getattr(connection, "oi_begin", None):
        asked, got, opened = connection.oi_begin
        connection.oi_begin = None
        LOCKS.append({"datenbank": getattr(connection, "oi_name", "?"), "pfad": getattr(connection, "oi_path", ""),
                      "oeffnen_s": opened, "warten_s": got - asked, "halten_s": ended - got, "ende": word[0]})
    return result


def _lock_connect(database, *args, **options):
    started = time.perf_counter()
    options.setdefault("factory", _LockConnection)
    connection = _connect(database, *args, **options)
    _name_connection(connection, database)
    try:
        connection.oi_opening, connection.oi_begin = started, None
    except AttributeError:
        pass
    return connection


if MODE == "count":
    sqlite3.connect = _counting_connect
elif MODE == "locks":
    sqlite3.connect = _lock_connect

from open_intelligence import cli_common  # noqa: E402 - after the instrumentation
from open_intelligence.acquisition.common import public_restrictions  # noqa: E402
from open_intelligence.acquisition.deletion import delete_original  # noqa: E402
from open_intelligence.acquisition.imports import import_original  # noqa: E402
from open_intelligence.core.foundation import Operation  # noqa: E402
from open_intelligence.data import blocks as block_sets  # noqa: E402
from open_intelligence.data.original_store import OriginalRecord  # noqa: E402
from open_intelligence.data.releases import ResearchReleases  # noqa: E402
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry  # noqa: E402
from open_intelligence.documents import service as documents_service  # noqa: E402
from open_intelligence.documents import source_text  # noqa: E402
from open_intelligence.documents.chunking import ChunkConfig  # noqa: E402
from open_intelligence.documents.extract import ExtractionConfig  # noqa: E402
from open_intelligence.knowledge import library, release_admin, shared  # noqa: E402
from open_intelligence.knowledge.articles import Articles  # noqa: E402
from open_intelligence.knowledge.collections import Collections  # noqa: E402
from open_intelligence.knowledge.export import Exporter  # noqa: E402
from open_intelligence.knowledge.store import KnowledgeStore  # noqa: E402

_transaction = KnowledgeStore._transaction


@contextmanager
def _timed_transaction(self):
    started = time.perf_counter()
    try:
        with _transaction(self) as db:
            yield db
    finally:
        held = time.perf_counter() - started
        METER.transactions += 1
        METER.lock_held += held
        METER.lock_longest = max(METER.lock_longest, held)


# -- the protection checks of P5: calls and repetitions, counted in a count run only -------------------------------

# What is counted (issue #198, 4.14): every call of these functions in one measured operation is the
# denominator; the numerator is the calls whose function and arguments (the scope they ask in included, the
# database connection and a cache handed along excluded) occurred earlier in the same operation.
# Since step 3.1 of work package 3 the single checks ask the blocks by key (``_blocked_among``, ``blocked_among``,
# ``blocked_among_in``); ``_blocked_here`` is gone. ``original_blocked`` is ``blocked_among`` for one and is
# counted there.
CHECKED = ("_permission", "_block", "_own_block", "_blocked_among", "blocked_originals", "blocked_among",
           "blocked_in", "blocked_among_in", "_active", "_status_now", "_hidden_texts", "rests_on", "_basis_now",
           "permitted_copies")


class Checks:
    def __init__(self):
        self.reset()

    def reset(self):
        self.calls: Counter = Counter()
        self.repeats: Counter = Counter()
        self.seen: set = set()
        self.from_cache = 0   # calls of ``_permission`` answered from the cache handed along (counted as calls)

    def note(self, name: str, key) -> None:
        self.calls[name] += 1
        key = (name, key)
        if key in self.seen:
            self.repeats[name] += 1
        else:
            self.seen.add(key)

    def row(self) -> dict:
        calls, repeats = sum(self.calls.values()), sum(self.repeats.values())
        return {"aufrufe": calls, "wiederholt": repeats, "quote": round(repeats / calls, 4) if calls else None,
                "permission_aus_cache": self.from_cache,
                "je_funktion": {name: [self.calls[name], self.repeats[name]] for name in CHECKED if self.calls[name]}}


CHECKS = Checks()


def _install_checks() -> None:
    """Wrap the protection checks in this process. Each wrapper notes the call and calls the original with the
    arguments it got; nothing about the answer changes."""
    def scope_of(store) -> tuple:
        return (store.ctx.scope, store.read_only)

    def wrap(owner, name, key, static=False):
        original = owner.__dict__[name]
        inner = original.__func__ if static else original

        def wrapper(*args, **kwargs):
            CHECKS.note(name, key(*args, **kwargs))
            return inner(*args, **kwargs)
        wrapper.__name__, wrapper.__doc__ = name, inner.__doc__
        setattr(owner, name, staticmethod(wrapper) if static else wrapper)

    permission = KnowledgeStore._permission

    def _permission(self, sha256, cache=None):
        CHECKS.note("_permission", (scope_of(self), sha256))
        if cache is not None and sha256 in cache:
            CHECKS.from_cache += 1
        return permission(self, sha256, cache)
    KnowledgeStore._permission = _permission

    rests_on = KnowledgeStore.rests_on

    def _rests_on(self, claims):
        claims = list(claims)      # handed on as a list: a generator would be used up by the key
        CHECKS.note("rests_on", (scope_of(self), tuple(sorted({int(c) for c in claims}))))
        return rests_on(self, claims)
    KnowledgeStore.rests_on = _rests_on

    wrap(KnowledgeStore, "_block", lambda self, db, kind, target: (scope_of(self), kind, target))
    wrap(KnowledgeStore, "_own_block", lambda db, kind, target: (getattr(db, "oi_path", "?"), kind, target),
         static=True)
    blocked_among_store = KnowledgeStore._blocked_among

    def _blocked_among_store(self, db, sha256s):
        sha256s = sorted(set(sha256s))      # handed on as a list: a generator would be used up by the key
        CHECKS.note("_blocked_among", (scope_of(self), tuple(sha256s)))
        return blocked_among_store(self, db, sha256s)
    KnowledgeStore._blocked_among = _blocked_among_store
    wrap(KnowledgeStore, "_active", lambda self, db, claim: (scope_of(self), claim))
    wrap(KnowledgeStore, "_status_now", lambda self, claim_id: (scope_of(self), claim_id))
    wrap(KnowledgeStore, "_basis_now", lambda self, claim_id, read=None: (scope_of(self), claim_id))
    wrap(Articles, "_hidden_texts", lambda self, record=True: (scope_of(self.k), record))
    wrap(ScopeContext, "blocked_originals", lambda self: self.scope)
    wrap(ScopeContext, "permitted_copies",
         lambda self, sha256, operations, authority=None: (self.scope, sha256, tuple(sorted(map(str, operations))),
                                                           getattr(authority, "actor", None)))
    blocked_among_ctx = ScopeContext.blocked_among

    def _blocked_among_ctx(self, sha256s):
        sha256s = sorted(set(sha256s))
        CHECKS.note("blocked_among", (self.scope, tuple(sha256s)))
        return blocked_among_ctx(self, sha256s)
    ScopeContext.blocked_among = _blocked_among_ctx
    blocked_among_in = block_sets.blocked_among_in

    def _blocked_among_in(directory, sha256s):
        sha256s = sorted(set(sha256s))
        CHECKS.note("blocked_among_in", (str(directory), tuple(sha256s)))
        return blocked_among_in(directory, sha256s)
    block_sets.blocked_among_in = _blocked_among_in
    blocked_in = block_sets.blocked_in

    def _blocked_in(directory):
        CHECKS.note("blocked_in", str(directory))
        return blocked_in(directory)
    block_sets.blocked_in = _blocked_in


if MODE == "count":
    KnowledgeStore._transaction = _timed_transaction
    _install_checks()


def instrumentation() -> dict:
    """What is wrapped in this process, read from the objects themselves (written into every result)."""
    return {"art": MODE,
            "sqlite3.connect": {"count": "zählend", "locks": "Zeitstempel der Schreibtransaktionen"}.get(
                MODE, "unverändert") if sqlite3.connect is not _connect else "unverändert",
            "KnowledgeStore._transaction": "unverändert" if KnowledgeStore._transaction is _transaction
            else "umhüllt (ältere Sperrzeit mit Öffnen und Warten)",
            "schutzpruefungen": "gezählt" if MODE == "count" else "unverändert",
            "trace": "tracemalloc läuft" if tracemalloc.is_tracing() else "keiner"}

# -- the synthetic stores --------------------------------------------------------------------------------------------

# ``klein``, ``mittel`` and ``p6`` hold protected content (``schutz``: how much of it; phases ``schutzbestand``
# and ``schutz``); their documents and claims include the public documents, the HTML documents and the claims the
# protected content needs, so the totals are the ones named. ``p6`` is the complete data set of criterion P6.
# ``gross`` is the older row of the audit and stays as it was: the documents, claims and workspaces of the
# audit brief's largest row, but the articles and collections of the audit's „klein“, and no protected content.
# ``mini`` is for trying the script out.
LEGACY_KLEIN = {"documents": 100, "claims": 500, "workspaces": 3, "articles": 10, "collections": 1, "parts": 5,
                "shares_per_source": 2, "article_exports": 3, "collection_exports": 1}
SIZES = {
    "mini": {"documents": 70, "claims": 250, "workspaces": 3, "articles": 8, "collections": 1, "parts": 3,
             "shares_per_source": 2, "article_exports": 2, "collection_exports": 1,
             "public_documents": 3, "html_documents": 2, "schutz": 1},
    "klein": {**LEGACY_KLEIN, "public_documents": 6, "html_documents": 4, "schutz": 1},
    "mittel": {"documents": 1000, "claims": 5000, "workspaces": 10, "articles": 100, "collections": 10, "parts": 20,
               "shares_per_source": 4, "article_exports": 10, "collection_exports": 3,
               "public_documents": 30, "html_documents": 10, "schutz": 3},
    "p6": {"documents": 10000, "claims": 50000, "workspaces": 50, "articles": 1000, "collections": 100, "parts": 100,
           "shares_per_source": 4, "article_exports": 10, "collection_exports": 3,
           "public_documents": 100, "html_documents": 40, "schutz": 10},
    "gross": {"documents": 10000, "claims": 50000, "workspaces": 50, "articles": 10, "collections": 1, "parts": 5,
              "shares_per_source": 4, "article_exports": 3, "collection_exports": 1},
}
LIBRARY = "bibliothek"
PUBLIC_LABEL, HTML_LABEL, CASE = "oeffentlich", "html", "altersvorsorge"
PURPOSE = "Weitergabe an die Redaktion"
SOURCE_DOCUMENTS, SOURCE_CLAIMS, QUOTES_PER_DOCUMENT, PASSAGES = 5, 10, 6, 5
BASIS_CLAIMS, CASE_CLAIMS, CASE_DOCUMENTS = 5, 5, 3
FAR_FUTURE = "2099-12-31"
# The articles are written while the workspace holds only the claims they cite; the bulk of the claims follows
# (``more_claims``). The finished store is the same in either order, and it can be built in minutes, not hours.
# The protected content comes last: what it blocks, deletes, revokes and ends was used before.
PHASES = ("workspaces", "documents", "claims", "shares", "articles", "collections", "exports", "more_claims",
          "topics", "schutzbestand", "schutz", "abschluss")
WORDS = ("Altersvorsorge Verwaltungskosten Standarddepot Zulage Geringverdiener Kostendeckel Anhörung Ausschuss "
         "Stellungnahme Verband Förderung Rendite Transparenz Wettbewerb Anbieter Vertrag Garantie Auszahlung "
         "Riester Reform Gesetzentwurf Bundesregierung Sachverständige Verbraucher Beratung Provision Fonds "
         "Versicherung Sparplan Eigenheim Rentenphase Kapitalmarkt Aufsicht Nachweis Meldung Frist").split()
# The seed of the data set at hand (``build --seed``, kept in its state file). It goes into every text that is
# made (the filler and the figures of the quotable sentences) and into the choice of what is protected. None:
# a store built before there was a seed (the texts of the audit). Identifiers and times the domain modules
# give themselves (uids, „now“) are not determined by it: a data set is built once and kept, not built twice.
SEED: int | None = None
# The older ``run`` measures a store in place and may be called again on it: then what a writing scenario names
# (a folder, a purpose, a text) must differ from call to call. On copies it is the same every time.
UNIQUE = ""


def authority(actor: str = "jutta"):
    return cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                                 Operation.REFERENCE, Operation.DELETE})


def sources(size: dict) -> list[str]:
    return [f"quelle-{n:02d}" for n in range(1, size["workspaces"])]


def quote(workspace: str, document: int, number: int) -> str:
    return (f"Der Verband {workspace}-{document} fordert für das Produkt {number} einen Kostendeckel von "
            f"{(document * 7 + number + (SEED or 0)) % 90 + 10} Promille")


def _filler(workspace: str, document: int, chars: int) -> list[str]:
    rng = random.Random(f"{workspace}-{document}" if SEED is None else f"{SEED}/{workspace}-{document}")
    filler = []
    while sum(map(len, filler)) < chars:
        filler.append(" ".join(rng.choice(WORDS) for _ in range(12)) + ".")
    return filler


def document_text(workspace: str, document: int, extra_chars: int = 0) -> str:
    """About 2,000 characters (plus ``extra_chars``): six sentences that can be quoted, and varied filler."""
    lines = [f"Stellungnahme {workspace}-{document} zur Reform der Altersvorsorge", ""]
    lines += [quote(workspace, document, n) + "." for n in range(QUOTES_PER_DOCUMENT)]
    return "\n".join(lines + [""] + _filler(workspace, document, 1400 + extra_chars)) + "\n"


def head_quote(document: int) -> str:
    return f"Nur im Kopf der Seite {HTML_LABEL}-{document} steht ein Kostendeckel von {(document * 3) % 90 + 10} Promille"


def html_text(document: int) -> str:
    """An HTML page with the same quotable sentences in its body and one sentence that stands only in its head."""
    body = "".join(f"<p>{quote(HTML_LABEL, document, n)}.</p>" for n in range(QUOTES_PER_DOCUMENT))
    body += "".join(f"<p>{line}</p>" for line in _filler(HTML_LABEL, document, 1000))
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Stellungnahme {HTML_LABEL}-{document}'
            f'</title><meta name="description" content="{head_quote(document)}"></head><body><h1>Stellungnahme '
            f'{HTML_LABEL}-{document} zur Reform der Altersvorsorge</h1>{body}</body></html>\n')


def sha_of(workspace: str, document: int) -> str:
    return hashlib.sha256(document_text(workspace, document).encode()).hexdigest()


def html_sha(document: int) -> str:
    return hashlib.sha256(html_text(document).encode()).hexdigest()


def knowledge_of(root: Path, workspace: str | None, actor: str = "jutta") -> KnowledgeStore:
    return KnowledgeStore(cli_common.context(str(root), workspace), authority(actor))


def articles_of(root: Path, actor: str = "jutta") -> Articles:
    return Articles(knowledge_of(root, LIBRARY, actor))


def slug(number: int) -> str:
    return f"artikel-{number:04d}"


def collection_slug(number: int) -> str:
    return f"sammlung-{number:03d}"


def rows_in(root: Path, workspace: str | None, table: str, where: str = "") -> int:
    """Bookkeeping only (resuming a build, the inventory): the number of rows of a table of a scope's knowledge
    database."""
    path = cli_common.context(str(root), workspace).directory / "wissen.sqlite3"
    if not path.exists():
        return 0
    with closing(_connect(f"file:{path}?mode=ro", uri=True)) as db:
        return db.execute(f"SELECT COUNT(*) FROM {table} {where}").fetchone()[0]


def _index(ctx, retrieval_id: str, what: str) -> None:
    outcome = documents_service.process(ctx, retrieval_id, authority=authority(), extraction=ExtractionConfig(),
                                        chunking=ChunkConfig())
    if outcome.status != "indexed":
        raise SystemExit(f"document {what}: {outcome}")


def import_document(root: Path, workspace: str, number: int, extra_chars: int = 0, *, label: str | None = None,
                    index: bool = True):
    ctx, auth = cli_common.context(str(root), workspace), authority()
    label = label or workspace
    content = document_text(label, number, extra_chars).encode()
    result = import_original(ctx, auth, content=content, name=f"stellungnahme-{number}.txt",
                             public_url=f"https://www.bundestag.de/resource/blob/{label}-{number}",
                             title=f"Stellungnahme {label}-{number}")
    if index:
        _index(ctx, result.retrieval.retrieval_id, f"{label}-{number}")
    return hashlib.sha256(content).hexdigest()


def put_public(root: Path, number: int, *, label: str = PUBLIC_LABEL, index: bool = True) -> tuple[str, str]:
    """An original of the public area, stored as a connector stores it (the original store of the public scope;
    the import core takes files into workspaces only): (SHA-256, retrieval id)."""
    ctx = cli_common.context(str(root), None)
    content = document_text(label, number).encode()
    url = f"https://www.sec.gov/Archives/edgar/data/{label}-{number}.txt"
    record = OriginalRecord(content, "sec", "document", f"{label}-{number}", url, url, "2026-11-02T10:00:00+00:00",
                            "text/plain", 200, {"title": f"Stellungnahme {label}-{number}"})
    retrieval = ctx.originals().put(record, restrictions=public_restrictions(), authority=authority()).retrieval
    if index:
        _index(ctx, retrieval.retrieval_id, f"{label}-{number}")
    return retrieval.sha256, retrieval.retrieval_id


def confirmed(knowledge: KnowledgeStore, text: str, sha256: str, quoted: str, *, case: str = "",
              expect: str = "verified") -> int:
    """A person's claim with the quote it rests on, confirmed by a second person for its evidence state."""
    made = knowledge.add_claim_with_quote(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                          sha256=sha256, quote=quoted, case=case)
    if made["status"] != expect:
        raise SystemExit(f"claim {text[:40]!r}: quote {made['status']}")
    knowledge.assess(made["claim"], decision="confirmed", note="geprüft", actor="anna",
                     state=knowledge.status(made["claim"])["state"])
    return made["claim"]


def add_claim(knowledge: KnowledgeStore, workspace: str, number: int, documents: int, shas: list[str]) -> int:
    document, sentence = number % documents, number // documents
    return confirmed(knowledge, f"Aussage {workspace}-{number}: Verband {document} verlangt bei Produkt {sentence} "
                                "eine Kostengrenze.", shas[document], quote(workspace, document, sentence))


@contextmanager
def earlier_html_extraction():
    """While this holds, an HTML original gets the text version it got before the HTML text extraction existed:
    its page source (``PAGE_SOURCE``). The text version and the quote are made by the knowledge store as always;
    only the extraction it calls is the earlier one, in this process, as ``tests/test_html_text.py`` does it.
    There is no other way to an „older HTML text version“: today's code makes none."""
    today = source_text.text_of
    source_text.text_of = lambda retrieval, content, pointer=None: (content.decode("utf-8"), source_text.PAGE_SOURCE)
    try:
        yield
    finally:
        source_text.text_of = today


class TimeUp(Exception):
    """``build --time-limit``: stopped between two items; the build goes on from there at the next call."""


class Build:
    def __init__(self, root: Path, size_name: str | None = None, size: dict | None = None, seed: int | None = None,
                 time_limit: float | None = None):
        global SEED
        self.root = root
        self.state_file = root.parent / f"{root.name}.state.json"
        if self.state_file.exists():
            self.state = json.loads(self.state_file.read_text())
            if size_name is not None and self.state["size"] != size_name:
                raise SystemExit(f"{root} was built as {self.state['size']}")
            if seed is not None and self.state.get("seed") != seed:
                raise SystemExit(f"{root} was built with seed {self.state.get('seed')}")
        else:
            if size_name is None:
                raise SystemExit(f"{root} has no state file ({self.state_file}); it was not built by this script")
            self.state = {"size": size_name, "seed": seed, "done": [], "shares": [], "phases": {}}
            if size is not None:
                self.state["size_values"] = size
        self.size_name = self.state["size"]
        self.size = size or self.state.get("size_values") or SIZES[self.size_name]
        self.seed = SEED = self.state.get("seed")
        self.protected = bool(self.size.get("schutz"))
        others = self.size["workspaces"] - 1
        self.public_documents = self.size.get("public_documents", 0) if self.protected else 0
        self.html_documents = self.size.get("html_documents", 0) if self.protected else 0
        self.extra_claims = (2 * self.public_documents + 2 * self.html_documents + BASIS_CLAIMS + CASE_CLAIMS) \
            if self.protected else 0
        self.library_documents = (self.size["documents"] - SOURCE_DOCUMENTS * others - self.public_documents
                                  - self.html_documents)
        self.library_claims = self.size["claims"] - SOURCE_CLAIMS * others - self.extra_claims
        self.first_claims = min(self.library_claims, max(50, self.size["articles"] * PASSAGES))
        self.deadline = time.perf_counter() + time_limit if time_limit else None
        self.made = 0

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(self.state, indent=1, ensure_ascii=False))

    def tick(self) -> None:
        """After every item of a long loop: counted, and the time limit asked."""
        self.made += 1
        if self.deadline is not None and time.perf_counter() > self.deadline:
            raise TimeUp

    def curve(self, name: str, done: int, items: int, seconds: float) -> None:
        """The cost of the last stretch of a loop: [items there are now, items of the stretch, seconds]."""
        self.state.setdefault("verlauf", {}).setdefault(name, []).append([done, items, round(seconds, 3)])
        self.save()

    def run(self, phases) -> None:
        for phase in PHASES:
            if phase not in phases or phase in self.state["done"]:
                continue
            METER.reset()
            self.made = 0
            before = self.state.get("teilweise", {}).pop(phase, {"items": 0, "seconds": 0.0})
            started = time.perf_counter()
            try:
                items = getattr(self, phase)()
            except TimeUp:
                seconds = time.perf_counter() - started
                self.state.setdefault("teilweise", {})[phase] = {"items": before["items"] + self.made,
                                                                 "seconds": round(before["seconds"] + seconds, 2)}
                self.save()
                print(f"{phase}: stopped by the time limit after {self.made} items in {seconds:.1f} s "
                      f"(so far {self.state['teilweise'][phase]}); the next call goes on", flush=True)
                return
            seconds = before["seconds"] + time.perf_counter() - started
            items += before["items"]
            self.state["phases"][phase] = {
                "items": items, "seconds": round(seconds, 2), "per_item_ms": round(1000 * seconds / max(items, 1), 2),
                "instrumentierung": MODE,
                "statements": METER.statements if MODE == "count" and not before["items"] else None,
                "connections": METER.connections if MODE == "count" and not before["items"] else None,
                "statements_per_item": round(METER.statements / max(items, 1), 1)
                if MODE == "count" and not before["items"] else None,
                "write_lock_seconds": round(METER.lock_held, 2) if MODE == "count" else None}
            self.state["done"].append(phase)
            self.save()
            print(f"{phase}: {items} in {seconds:.1f} s ({self.state['phases'][phase]['per_item_ms']} ms each"
                  + (f", {self.state['phases'][phase]['statements_per_item']} statements each" if MODE == "count"
                     else "") + ")", flush=True)

    # each phase returns the number of things it made in this call (an interrupted phase goes on where it stopped)

    def workspaces(self) -> int:
        registry = WorkspaceRegistry(self.root)
        known = {w.label for w in registry.list()[0]} if self.root.exists() else set()
        for position, name in enumerate((LIBRARY, *sources(self.size))):
            if name not in known:
                # every second source workspace excludes external AI (only in a data set with protected content)
                strict = self.protected and position and position % 2 == 0
                registry.create(name, actor="jutta", purpose="Audit-Messung",
                                protection="keine_externe_ki" if strict else "standard")
        return self.size["workspaces"]

    def _documents(self, workspace: str, count: int) -> int:
        start = len(library.originals(knowledge_of(self.root, workspace)))
        chunk, mark, since = (100 if count <= 2000 else 500), time.perf_counter(), start
        for number in range(start, count):
            import_document(self.root, workspace, number)
            if (number + 1) % chunk == 0 or number + 1 == count:
                now = time.perf_counter()
                if workspace == LIBRARY:
                    self.curve(f"documents:{workspace}", number + 1, number + 1 - since, now - mark)
                mark, since = now, number + 1
            if number and number % 1000 == 0:
                print(f"  {workspace}: {number} documents", flush=True)
            self.tick()
        return max(0, count - start)

    def documents(self) -> int:
        made = self._documents(LIBRARY, self.library_documents)
        return made + sum(self._documents(workspace, SOURCE_DOCUMENTS) for workspace in sources(self.size))

    def _claims(self, workspace: str, upto: int, documents: int) -> int:
        knowledge = knowledge_of(self.root, workspace)
        shas = [sha_of(workspace, n) for n in range(documents)]
        start = rows_in(self.root, workspace, "claims")
        chunk, mark, since = (50 if upto <= 1000 else 250), time.perf_counter(), start
        for number in range(start, upto):
            add_claim(knowledge, workspace, number, documents, shas)
            if (number + 1) % chunk == 0 or number + 1 == upto:
                now = time.perf_counter()
                if workspace == LIBRARY:
                    self.curve(f"claims:{workspace}", number + 1, number + 1 - since, now - mark)
                mark, since = now, number + 1
            if number and number % 2500 == 0:
                print(f"  {workspace}: {number} claims", flush=True)
            self.tick()
        return max(0, upto - start)

    def claims(self) -> int:
        made = self._claims(LIBRARY, self.first_claims, self.library_documents)
        return made + sum(self._claims(workspace, SOURCE_CLAIMS, SOURCE_DOCUMENTS) for workspace in sources(self.size))

    def more_claims(self) -> int:
        return self._claims(LIBRARY, self.library_claims, self.library_documents)

    def topics(self) -> int:
        knowledge = knowledge_of(self.root, LIBRARY)
        count = min(40, max(2, self.library_claims // 250))
        for number in range(rows_in(self.root, LIBRARY, "entries"), count):
            topic = knowledge.add_topic(f"thema-{number}", title=f"Thema {number}", actor="jutta")
            for claim in range(number * 10 + 1, number * 10 + 11):
                knowledge.assign(topic, "claim", str(claim), actor="jutta")
        return count

    def shares(self) -> int:
        made = list(self.state["shares"])
        for workspace in sources(self.size)[len(made) // self.size["shares_per_source"]:]:
            knowledge = knowledge_of(self.root, workspace)
            # ``carry``: a stricter source workspace's level goes with the claim (needed only for those)
            records = knowledge.share(list(range(1, self.size["shares_per_source"] + 1)), LIBRARY,
                                      purpose="gemeinsame Bibliothek", actor="jutta", carry=self.protected)
            made += [record["uid"] for record in records]
            self.state["shares"] = made
            self.save()
        return len(made)

    def article_body(self, number: int) -> str:
        lines = [f"# Artikel {number}", ""]
        for passage in range(PASSAGES):
            if passage == 0 and number % 5 == 0 and self.state["shares"]:
                mark = f"[[G:{self.state['shares'][(number // 5) % len(self.state['shares'])]}]]"
            else:
                mark = f"[[A{number * PASSAGES + passage + 1}]]"
            lines += [f"Eigene Darstellung {number}-{passage}: Die Quelle nennt hier eine Grenze für die Kosten "
                      f"{mark}. {{: .quellenaussage}}", ""]
        return "\n".join(lines)

    def article(self, number: int, name: str | None = None) -> None:
        writer, reviewer, name = articles_of(self.root, "jutta"), articles_of(self.root, "anna"), name or slug(number)
        writer.create(name, title=f"Artikel {number}", actor="jutta")
        writer.save(name, self.article_body(number), actor="jutta")
        reviewer.review(name, 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
        for position in range(2, PASSAGES + 2):
            reviewer.review(name, position, asserts_fact=True, basis="belegt", result="ok", actor="anna")
        writer.set_status(name, "in_review", actor="jutta")
        reviewer.set_status(name, "approved", actor="anna", purpose=PURPOSE)

    def articles(self) -> int:
        start = rows_in(self.root, LIBRARY, "articles")
        if start and articles_of(self.root).version(slug(start - 1))["status"] != "approved":
            raise SystemExit(f"{slug(start - 1)} was left unfinished; build this store anew")
        chunk, mark, since = (5 if self.size["articles"] <= 100 else 25), time.perf_counter(), start
        for number in range(start, self.size["articles"]):
            self.article(number)
            if (number + 1) % chunk == 0 or number + 1 == self.size["articles"]:
                now = time.perf_counter()
                self.curve("articles", number + 1, number + 1 - since, now - mark)
                mark, since = now, number + 1
            if number and number % 25 == 0:
                print(f"  {number} articles", flush=True)
            self.tick()
        return max(0, self.size["articles"] - start)

    def collection_parts(self, number: int, parts: int | None = None) -> list[tuple[str, int]]:
        parts = parts or self.size["parts"]
        step = max(1, parts // 2)
        return [(slug((number * step + part) % self.size["articles"]), 1) for part in range(parts)]

    def collections(self) -> int:
        collections = Collections(articles_of(self.root))
        start = rows_in(self.root, LIBRARY, "collection_events")
        for number in range(start, self.size["collections"]):
            name = collection_slug(number)
            mark = time.perf_counter()
            if number >= rows_in(self.root, LIBRARY, "collections"):
                collections.create(name, title=f"Sammlung {number}", kind="buch" if number % 2 else "dossier",
                                   actor="jutta")
            if collections.version(name) is None:
                collections.save(name, self.collection_parts(number), actor="jutta")
            collections.approve(name, purpose=PURPOSE, actor="anna")
            self.curve("collections", number + 1, 1, time.perf_counter() - mark)
            print(f"  collection {number} approved", flush=True)
            self.tick()
        return max(0, self.size["collections"] - start)

    def exports(self) -> int:
        out = self.root.parent / f"{self.root.name}.exporte"
        shutil.rmtree(out, ignore_errors=True)  # an interrupted phase starts anew; records of it stay (noted)
        exporter, collections = Exporter(articles_of(self.root)), Collections(articles_of(self.root))
        for number in range(self.size["article_exports"]):
            exporter.export(slug(number), out / slug(number), purpose=PURPOSE, actor="jutta")
        for number in range(self.size["collection_exports"]):
            collections.export(collection_slug(number), out / collection_slug(number), purpose=PURPOSE, actor="jutta")
        return self.size["article_exports"] + self.size["collection_exports"]

    # -- protected content (issue #198, 4.14): every piece through the domain modules ------------------------------

    def step(self, name: str, work) -> None:
        """One step of the protected content, done once. A step that was interrupted cannot be continued."""
        done = self.state.setdefault("schritte", [])
        if name in done:
            return
        if self.state.get("laufend"):
            raise SystemExit(f"step {self.state['laufend']} was interrupted; build this store anew")
        self.state["laufend"] = name
        self.save()
        started = time.perf_counter()
        work()
        self.state["laufend"] = None
        done.append(name)
        self.save()
        print(f"  {name} ({time.perf_counter() - started:.1f} s)", flush=True)

    def plan(self) -> dict:
        """What is blocked, deleted, revoked and exported before that, chosen with the seed. Numbers of library
        documents and of library claims (claim ``n`` has the id ``n + 1`` and quotes document ``n`` modulo the
        number of library documents).

        The measured scenarios stay untouched: the first articles (``reserved``: those the scenarios write to
        and the parts of collection 0) and everything they cite. Protected content hits the last fifth of the
        articles (``tail``: one cited claim each for a blocked text version, a deleted original, a blocked and a
        deleted claim) and documents and claims no article cites."""
        if "plan" in self.state:
            return self.state["plan"]
        rng = random.Random(f"{self.seed}-schutz")
        k, documents, articles = self.size["schutz"], self.library_documents, self.size["articles"]
        tail, reserved = articles - max(2, articles // 5), max(5, self.size["parts"])
        if reserved > tail or articles * PASSAGES + 6 * k + 2 > documents \
                or self.library_claims > QUOTES_PER_DOCUMENT * documents:
            raise SystemExit("this size has no room for the protected content")
        cited = rng.sample(range(tail * PASSAGES, articles * PASSAGES), 4)
        free_documents = list(range(articles * PASSAGES, documents))
        free_claims = list(range(articles * PASSAGES, self.library_claims))
        public = list(range(self.public_documents))
        for pool in (free_documents, free_claims, public):
            rng.shuffle(pool)

        def take(pool: list, count: int) -> list:
            return [pool.pop() for _ in range(count)]
        shares = len(self.state["shares"])
        used = {(n // 5) % shares for n in range(0, articles, 5)}
        kept = {(n // 5) % shares for n in range(0, reserved, 5)}
        citing = [(n // 5) % shares for n in range(reserved, articles) if n % 5 == 0]
        citing = [i for i in dict.fromkeys(reversed(citing)) if i not in kept]   # last citing article first
        unused = [i for i in range(shares) if i not in used]
        step = max(1, self.size["parts"] // 2)
        whole = [c for c in range(1, self.size["collections"])
                 if all((c * step + part) % articles >= tail and c * step + part < articles
                        for part in range(self.size["parts"]))]
        self.state["plan"] = {
            "tail": tail, "reserved": reserved,
            "text_version_blocked": [cited[0]] + take(free_documents, 2 * k),
            "text_version_deleted": take(free_documents, k),
            "original_deleted": [cited[1]] + take(free_documents, k),
            "claim_blocked": [cited[2]] + take(free_claims, 3 * k),
            "claim_deleted": [cited[3]] + take(free_claims, k),
            "evidence_blocked": take(free_claims, k),
            "public_text_version_blocked": take(public, max(1, self.public_documents // 3)),
            "public_original_deleted": take(public, 1),
            "shares_revoked": citing[:1] + unused[-1:],
            "shares_changed": citing[1:2] + unused[-2:-1],
            "exported_articles": sorted({c // PASSAGES for c in cited}),
            "exported_collection": whole[-1] if whole else None}
        self.save()
        return self.state["plan"]

    def claims_of_document(self, document: int) -> list[int]:
        """The ids of the library claims that quote a library document."""
        return [n + 1 for n in range(document, self.library_claims, self.library_documents)]

    def schutzbestand(self) -> int:
        """What the protected content needs before anything is protected: documents of the public area, HTML
        documents with an older text version, a case, the claims on them, claims on the basis of a share, a
        research release."""
        if not self.protected:
            return 0
        made = self.state.setdefault("schutz", {})
        ctx, knowledge, others = cli_common.context(str(self.root), LIBRARY), knowledge_of(self.root, LIBRARY), \
            sources(self.size)

        def public_documents():
            made["oeffentlich"] = [list(put_public(self.root, n)) for n in range(self.public_documents)]

        def html_documents():
            made["html"] = []
            for n in range(self.html_documents):
                result = import_original(ctx, authority(), content=html_text(n).encode(), name=f"seite-{n}.html",
                                         public_url=f"https://www.bundestag.de/resource/seite/{HTML_LABEL}-{n}",
                                         title=f"Stellungnahme {HTML_LABEL}-{n}")
                _index(ctx, result.retrieval.retrieval_id, f"{HTML_LABEL}-{n}")
                made["html"].append([result.retrieval.sha256, result.retrieval.retrieval_id])

        def case():
            from open_intelligence.cases.store import CaseStore, FoundBy
            cases = CaseStore(ctx)
            cases.create(CASE, title="Reform der Altersvorsorge", question="Wer fordert welchen Kostendeckel?",
                         actor="jutta")
            for n in range(CASE_DOCUMENTS):
                cases.add(CASE, sha_of(LIBRARY, n), role="source", label=f"Verband {n}", authority=authority(),
                          actor="jutta", found_by=FoundBy.of("manual"))

        def claims():
            ids = {"oeffentlich": [], "html_text": [], "html_nur_kopf": [], "grundlage": [], "fall": []}
            for n, (sha, _) in enumerate(made["oeffentlich"]):
                ids["oeffentlich"].append([confirmed(
                    knowledge, f"Aussage {PUBLIC_LABEL}-{n}-{s}: Der öffentliche Verband {n} nennt bei Produkt {s} "
                               "eine Kostengrenze.", sha, quote(PUBLIC_LABEL, n, s)) for s in range(2)])
            for n, (sha, _) in enumerate(made["html"]):
                # quoted when the text version of an HTML original was its page source (see the function)
                with earlier_html_extraction():
                    ids["html_text"].append(confirmed(
                        knowledge, f"Aussage {HTML_LABEL}-{n}-0: Die Seite {n} nennt bei Produkt 0 eine "
                                   "Kostengrenze.", sha, quote(HTML_LABEL, n, 0)))
                    second = head_quote(n) if n % 2 == 0 else quote(HTML_LABEL, n, 1)
                    (ids["html_nur_kopf"] if n % 2 == 0 else ids["html_text"]).append(confirmed(
                        knowledge, f"Aussage {HTML_LABEL}-{n}-1: Die Seite {n} nennt eine weitere Kostengrenze.",
                        sha, second))
                if n % 2:   # every second page also has today's text version, beside the older one
                    knowledge.prepare_text(sha, actor="jutta")
            for n in range(BASIS_CLAIMS):
                ids["grundlage"].append(confirmed(
                    knowledge, f"Grundlagenaussage {n}: Die Bibliothek hält zu Verband {n} einen eigenen Befund "
                               "zur Kostengrenze fest.", sha_of(LIBRARY, n), quote(LIBRARY, n, 5)))
            for n in range(CASE_CLAIMS):
                document = n % CASE_DOCUMENTS
                ids["fall"].append(confirmed(
                    knowledge, f"Fallaussage {n}: Verband {document} nennt im Fall eine Kostengrenze.",
                    sha_of(LIBRARY, document), quote(LIBRARY, document, 4 - n // CASE_DOCUMENTS), case=CASE))
            made["aussagen"] = ids

        def bases():
            records = knowledge_of(self.root, others[0]).share(
                list(range(5, 5 + BASIS_CLAIMS)), LIBRARY, purpose="Grundlage eigener Aussagen", actor="jutta",
                carry=True)
            made["grundlagen_teilungen"] = [record["uid"] for record in records]
            made["grundlagen"] = [knowledge.add_basis(claim, uid, actor="jutta")["id"]
                                  for claim, uid in zip(made["aussagen"]["grundlage"], made["grundlagen_teilungen"])]

        def release():
            valid, _ = release_admin.create(ctx, authority(), [LIBRARY, others[0]], purpose="gemeinsame Recherche",
                                            valid_until=FAR_FUTURE, actor="jutta")
            made["freigaben"] = {"gueltig": valid.release_id}
        for name, work in (("öffentliche Dokumente", public_documents), ("HTML-Dokumente", html_documents),
                           ("Fall", case), ("Aussagen des Schutzbestands", claims),
                           ("Teilungen als Grundlage", bases), ("Recherchefreigabe", release)):
            self.step(f"schutzbestand: {name}", work)
        return self.public_documents + self.html_documents + self.extra_claims

    def _text_version(self, knowledge: KnowledgeStore, sha256: str) -> int:
        return knowledge.text_versions_of(sha256)[0]["id"]

    def _change_evidence(self, workspace: str, claim: int) -> None:
        """A further quote (context) for a claim of a source workspace: its evidence state changes, so a share
        of the earlier state ends (``changed``) until the claim is shared again."""
        document = (claim - 1) % SOURCE_DOCUMENTS
        knowledge_of(self.root, workspace).add_quote(claim, sha256=sha_of(workspace, document),
                                                     quote=quote(workspace, document, 5), actor="jutta",
                                                     direction="context")

    def schutz(self) -> int:
        """The protected content itself: exports first (so that deletions hit them), then revoked and changed
        shares, ended bases, blocks, deletions, revoked and expired research releases."""
        if not self.protected:
            return 0
        from datetime import datetime, timedelta, timezone
        plan, made, others = self.plan(), self.state["schutz"], sources(self.size)
        ctx, knowledge = cli_common.context(str(self.root), LIBRARY), knowledge_of(self.root, LIBRARY)
        per_source = self.size["shares_per_source"]
        out = self.root.parent / f"{self.root.name}.exporte-schutz"

        def exports():
            shutil.rmtree(out, ignore_errors=True)
            for number in plan["exported_articles"]:
                Exporter(articles_of(self.root)).export(slug(number), out / slug(number), purpose=PURPOSE,
                                                        actor="jutta")
            if plan["exported_collection"] is not None:
                name = collection_slug(plan["exported_collection"])
                Collections(articles_of(self.root)).export(name, out / name, purpose=PURPOSE, actor="jutta")

        def shares():
            for index in plan["shares_revoked"]:
                knowledge_of(self.root, others[index // per_source]).revoke_share(
                    self.state["shares"][index], reason="Messdatensatz: Teilung widerrufen", actor="jutta")
            for index in plan["shares_changed"]:
                self._change_evidence(others[index // per_source], index % per_source + 1)
            knowledge_of(self.root, others[0]).revoke_share(made["grundlagen_teilungen"][1],
                                                            reason="Messdatensatz: Teilung widerrufen", actor="jutta")
            self._change_evidence(others[0], 7)     # the claim of the third share that is a basis

        def bases():
            knowledge.end_basis(made["grundlagen"][3], reason="Messdatensatz: Grundlage beendet", actor="jutta")
            knowledge.end_basis(made["grundlagen"][4], reason="Messdatensatz: Grundlage beendet", actor="jutta")
            knowledge.release_from_bases(made["aussagen"]["grundlage"][4],
                                         reason="steht auf den eigenen Belegen der Bibliothek", actor="anna")

        def blocks():
            for number in plan["claim_blocked"]:
                knowledge.block("claim", number + 1, reason="privacy", actor="jutta")
            for number in plan["evidence_blocked"]:
                knowledge.block("evidence", knowledge.evidence(number + 1)[0]["id"], reason="editorial_withdrawal",
                                actor="jutta")
            for document in plan["text_version_blocked"]:
                knowledge.block("text_version", self._text_version(knowledge, sha_of(LIBRARY, document)),
                                reason="source_withdrawn", actor="jutta")
            public = knowledge_of(self.root, None)      # the public area's own block, seen from every workspace
            for document in plan["public_text_version_blocked"]:
                version = public.prepare_text(made["oeffentlich"][document][0], actor="jutta")
                public.block("text_version", version["id"], reason="terms_changed", actor="jutta")

        def deletions():
            for number in plan["claim_deleted"]:
                knowledge.block("claim", number + 1, reason="privacy", actor="jutta", delete=True)
            for document in plan["text_version_deleted"]:
                knowledge.block("text_version", self._text_version(knowledge, sha_of(LIBRARY, document)),
                                reason="legal_requirement", actor="jutta", delete=True)
            for document in plan["original_deleted"]:
                _, retrieval = source_text.find_by_sha(ctx, authority(), sha_of(LIBRARY, document))
                done = delete_original(ctx, authority(), retrieval.retrieval_id, actor="jutta")
                if not done.complete:
                    raise SystemExit(f"deletion of library document {document}: {done.as_dict()}")
            for document in plan["public_original_deleted"]:
                done = delete_original(cli_common.context(str(self.root), None), authority(),
                                       made["oeffentlich"][document][1], actor="jutta")
                if not done.complete:
                    raise SystemExit(f"deletion of public document {document}: {done.as_dict()}")

        def releases():
            registry, second = ResearchReleases(self.root), others[min(1, len(others) - 1)]
            # (the claim indexes a release needs were built for the valid one; nothing is searched through these)
            revoked = registry.create([LIBRARY, second], purpose="befristete Recherche", valid_until=FAR_FUTURE,
                                      actor="jutta")
            registry.revoke(revoked.release_id, actor="jutta", reason="Messdatensatz: Freigabe widerrufen")
            # a release cannot be made expired; it is made for a few seconds and left to expire
            until = (datetime.now(timezone.utc) + timedelta(seconds=3)).isoformat()
            expired = registry.create([LIBRARY, second], purpose="kurze Recherche", valid_until=until, actor="jutta")
            time.sleep(4)
            made["freigaben"].update(widerrufen=revoked.release_id, abgelaufen=expired.release_id)
        for name, work in (("Exporte vor den Löschungen", exports), ("Teilungen widerrufen und geändert", shares),
                           ("Grundlagen beendet", bases), ("Sperren", blocks), ("Löschungen", deletions),
                           ("Recherchefreigaben widerrufen und abgelaufen", releases)):
            self.step(f"schutz: {name}", work)
        return sum(len(value) for value in plan.values() if isinstance(value, list)) + 7

    def abschluss(self) -> int:
        """Bring every scope up to date once (what a first reading would record), so that a copy of the data set
        is measured in the state it has after ordinary use; then take the inventory of the protected content."""
        if not self.protected:
            return 0
        settle(self.root, self.size)
        self.state["inventar"] = inventory(self.root, self, full=self.library_claims <= 1000)
        self.save()
        return 1


def settle(root: Path, size: dict) -> None:
    """Every scope read once in full (``claims()`` sweeps what changed outside the database) and its claim index
    built from what is usable now."""
    for workspace in (None, *sources(size), LIBRARY):
        knowledge = knowledge_of(root, workspace)
        if not knowledge.path.is_file():
            continue
        knowledge.claims()
        if workspace is not None:
            knowledge.rebuild_claim_index()


def inventory(root: Path, build: Build, *, full: bool = True) -> dict:
    """The protected content of a data set, read through the domain modules now (and block rows counted).
    ``full`` false (a larger data set, at the end of its build): of the exports only those made before the
    deletions are asked, and the collection export among them is not (checking one costs as much as the page of
    all exports); ``inventory --full`` asks everything."""
    from datetime import datetime, timezone
    state, size = build.state, build.size
    made, plan = state.get("schutz", {}), state.get("plan", {})
    if not made or not plan:
        return {}
    ctx, knowledge, articles = cli_common.context(str(root), LIBRARY), knowledge_of(root, LIBRARY), articles_of(root)
    ids = made["aussagen"]
    expected = {
        "Textfassung im eigenen Bereich gesperrt": [c for d in plan["text_version_blocked"]
                                                    for c in build.claims_of_document(d)],
        "Textfassung im eigenen Bereich gelöscht": [c for d in plan["text_version_deleted"]
                                                    for c in build.claims_of_document(d)],
        "Original im eigenen Bereich gelöscht": [c for d in plan["original_deleted"]
                                                 for c in build.claims_of_document(d)],
        "Textfassung im öffentlichen Bereich gesperrt": [c for d in plan["public_text_version_blocked"]
                                                         for c in ids["oeffentlich"][d]],
        "Original im öffentlichen Bereich gelöscht": [c for d in plan["public_original_deleted"]
                                                      for c in ids["oeffentlich"][d]],
        "Aussage gesperrt": [n + 1 for n in plan["claim_blocked"]],
        "Aussage gelöscht": [n + 1 for n in plan["claim_deleted"]],
        "Beleg gesperrt": [n + 1 for n in plan["evidence_blocked"]],
        "Zitat nur in der älteren HTML-Fassung": ids["html_nur_kopf"],
        "Grundlage: Teilung widerrufen, geändert oder Grundlage beendet": ids["grundlage"][1:4]}
    statuses = {c: knowledge.status(c) for c in sorted({c for group in expected.values() for c in group})}
    total = rows_in(root, LIBRARY, "claims")
    unusable = [c for c, s in statuses.items() if not s["usable"]]

    def block_rows(workspace):
        path = cli_common.context(str(root), workspace).directory / "wissen.sqlite3"
        if not path.exists():
            return {}
        with closing(_connect(f"file:{path}?mode=ro", uri=True)) as db:
            return {f"{kind}/{mode}": count for kind, mode, count in db.execute(
                "SELECT target_kind, mode, COUNT(*) FROM blocks GROUP BY 1, 2 ORDER BY 1, 2")}

    def gone(sha256: str) -> bool:
        try:
            source_text.find_by_sha(ctx, authority(), sha256)
        except source_text.OriginalError:
            return True
        return False
    versions = [knowledge.text_versions_of(sha) for sha, _ in made["html"]]
    if full:
        exports, collection_exports = Exporter(articles).exports(), Collections(articles).exports()
    else:
        exports = [e for n in plan["exported_articles"] for e in Exporter(articles).exports(slug(n))]
        collection_exports = []
    now = datetime.now(timezone.utc)
    return {
        "bereiche_nach_schutzstufe": dict(Counter(w.protection for w in WorkspaceRegistry(root).list()[0])),
        "aussagen": {
            "gesamt_bibliothek": total, "betroffen": len(statuses), "davon_nicht_verwendbar": len(unusable),
            "anteil_nicht_verwendbar": round(len(unusable) / total, 4),
            "je_schutzfall": {name: {"aussagen": len(group), "nicht_verwendbar": sum(not statuses[c]["usable"]
                                                                                     for c in group)}
                              for name, group in expected.items()},
            "gesperrt_oder_geloescht": sum(bool(s["blocked"]) for s in statuses.values()),
            "wortlaut_verborgen": sum(bool(s["text_hidden"]) for s in statuses.values()),
            "zitat_heute": dict(Counter(s["quote"] for s in statuses.values())),
            "grundlagen": dict(Counter(knowledge.status(c)["basis"] for c in ids["grundlage"]))},
        "sperrzeilen_bibliothek": block_rows(LIBRARY), "sperrzeilen_oeffentlich": block_rows(None),
        "originale_gesperrt_fuer_bibliothek": len(ctx.blocked_originals()),
        "davon_im_oeffentlichen_bereich_gesperrt": len(block_sets.blocked_in(root)),
        "originale_geloescht": {
            "eigener_bereich": sum(gone(sha_of(LIBRARY, d)) for d in plan["original_deleted"]),
            "oeffentlicher_bereich": sum(gone(made["oeffentlich"][d][0]) for d in plan["public_original_deleted"])},
        "teilungen_gegeben": dict(Counter(record["status"] for workspace in sources(size)
                                          for record in knowledge_of(root, workspace).shares())),
        "teilungen_in_der_bibliothek": dict(Counter(item["status"] for item in shared.received(ctx, authority()))),
        "grundlagen": dict(Counter(basis["status"] for c in ids["grundlage"] for basis in knowledge.bases(c))),
        "recherchefreigaben": dict(Counter(r.state(now) for r in ResearchReleases(root).list()[0])),
        "exporte_vollstaendig_geprueft": full,
        "exporte_artikel": {"gesamt": len(exports), "gelten_nicht_mehr": sum(not e["holds"] for e in exports),
                            "von_loeschung_betroffen": sum(bool(e["erased_by"]) for e in exports)},
        "exporte_sammlungen": {"gesamt": len(collection_exports),
                               "gelten_nicht_mehr": sum(not e["holds"] for e in collection_exports),
                               "von_loeschung_betroffen": sum(bool(e["erased_by"]) for e in collection_exports)},
        "exportierte_artikel_ohne_geltende_freigabe": sum(not articles.approval(slug(n))["holds"]
                                                          for n in plan["exported_articles"]),
        "html": {"dokumente": len(versions),
                 "aeltere_fassung_seitenquelltext": sum(v["superseded"] for vs in versions for v in vs),
                 "heutige_fassung_daneben": sum(not v["superseded"] for vs in versions for v in vs)},
        "fall": {"name": CASE, "aussagen": len(ids["fall"])}}


# -- data sets as files: the copy that is kept, its manifest, the copies that are measured -------------------------

def clone(source: Path, target: Path) -> None:
    """A copy of a directory at ``target`` (which is replaced). On macOS a clone of every file (APFS, ``cp -c``):
    the same bytes, written to only in the copy."""
    shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "darwin":
        subprocess.run(["cp", "-cR", str(source), str(target)], check=True)
    else:
        shutil.copytree(source, target, symlinks=True)


def listing(directory: Path) -> dict:
    """Every file below ``directory``: relative path -> [bytes, SHA-256] (a link: ["link", target])."""
    found = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            found[str(path.relative_to(directory))] = ["link", os.readlink(path)]
        elif path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1 << 20), b""):
                    digest.update(block)
            found[str(path.relative_to(directory))] = [path.stat().st_size, digest.hexdigest()]
    return found


def listing_digest(files: dict) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def manifest_path(root: Path) -> Path:
    return root.parent.parent / f"{root.parent.name}.manifest.json"


def head_commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unbekannt"


def machine() -> dict:
    name = platform.machine()
    if sys.platform == "darwin":
        try:
            name = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                  check=True).stdout.strip() or name
        except (OSError, subprocess.CalledProcessError):
            pass
    return {"geraet": name, "system": f"{platform.system()} {platform.release()}", "python": sys.version.split()[0],
            "sqlite": sqlite3.sqlite_version, "commit": head_commit(),
            "last_1_5_15_min": [round(v, 2) for v in os.getloadavg()]}


def freeze(args) -> None:
    """Write the manifest of the data set a store belongs to (its directory: the store, its state file, its
    exports), beside that directory. From then on ``verify`` shows whether it is still the same."""
    root = Path(args.root[0] if isinstance(args.root, list) else args.root).resolve()
    build = Build(root)
    files = listing(root.parent)
    manifest = {"datensatz": str(root.parent), "groesse": build.size_name, "werte": build.size, "seed": build.seed,
                "erstellt": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **machine(), "dateien": len(files),
                "bytes": sum(v[0] for v in files.values() if v[0] != "link"),
                "sha256_der_liste": listing_digest(files), "liste": files}
    manifest_path(root).write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(f"{manifest_path(root)}: {manifest['dateien']} Dateien, {manifest['bytes']} Bytes, "
          f"SHA-256 der Liste {manifest['sha256_der_liste']}")


def unchanged(root: Path, *, quiet: bool = False) -> dict:
    """Whether the data set of ``root`` is still the one its manifest describes."""
    path = manifest_path(root)
    if not path.exists():
        return {"manifest": None, "unveraendert": None}
    manifest = json.loads(path.read_text())
    files = listing(root.parent)
    same = listing_digest(files) == manifest["sha256_der_liste"]
    if not same and not quiet:
        before = manifest["liste"]
        for name in sorted(set(before) | set(files)):
            if before.get(name) != files.get(name):
                print(f"  verändert: {name}: {before.get(name)} -> {files.get(name)}")
    return {"manifest": str(path), "sha256_der_liste": manifest["sha256_der_liste"], "unveraendert": same}


def verify(args) -> None:
    for name in args.root:
        found = unchanged(Path(name).resolve())
        print(f"{name}: {'kein Manifest' if found['manifest'] is None else 'unverändert' if found['unveraendert'] else 'VERÄNDERT'}"
              + (f" (SHA-256 der Liste {found['sha256_der_liste']})" if found.get("sha256_der_liste") else ""))
        if found["unveraendert"] is False:
            raise SystemExit(1)


def work_copy(root: Path, base: Path | None, tag: str) -> Path:
    """A fresh copy of the data set of ``root`` to measure on; returns the store in the copy."""
    target = (base or root.parent.parent / "arbeit") / tag
    clone(root.parent, target)
    return target / root.name


def discard(copy: Path | None) -> None:
    if copy is not None:
        shutil.rmtree(copy.parent, ignore_errors=True)


# -- measuring -------------------------------------------------------------------------------------------------------

class ScenarioError(Exception):
    """A scenario did not do what it measures (a page answered with an error, a form was refused)."""


class Scenario:
    """``prepare()`` does what is not measured (the session of a page, the version an approval needs) and
    returns the callable that is. ``writing``: it changes the store, so every run needs a fresh copy."""

    def __init__(self, prepare, note: str = "", writing: bool = False):
        self.prepare, self.note, self.writing = prepare, note, writing

    def call(self) -> None:
        """Prepare and run, as the older commands measure it (the counts start after the preparation)."""
        work = self.prepare()
        METER.reset()
        CHECKS.reset()
        work()


BASE_URL = "http://127.0.0.1:8123"


def redaktion(root: Path, *, manage: bool = False, export_dir: Path | None = None):
    """(client, configuration, application) of a Redaktion of the library with an open session."""
    from starlette.testclient import TestClient
    from open_intelligence.redaktion.app import Config, create_app
    token = "t" * 43
    config = Config(str(root), LIBRARY, "jutta", token, export_dir=str(export_dir) if export_dir else None,
                    manage_releases=manage)
    app = create_app(config)
    client = TestClient(app, base_url=BASE_URL, follow_redirects=False)
    if client.get(f"/?token={token}").status_code != 303:
        raise ScenarioError("the session of the Redaktion could not be opened")
    return client, config, app


def page_scenario(root: Path, path, note: str = "", *, manage: bool = False) -> Scenario:
    """A GET of a page of the Redaktion of the library; only the page itself is measured, not the login.
    ``path`` may be a function that finds the address first (not measured)."""
    def prepare():
        client, _, _ = redaktion(root, manage=manage)
        target = path() if callable(path) else path

        def get():
            response = client.get(target)
            if response.status_code != 200:
                raise ScenarioError(f"{target}: {response.status_code} {response.text[:300]}")
        return get
    return Scenario(prepare, note)


def page(root: Path, path: str):
    """As before, for the older series: a callable that opens a session and gets the page."""
    return page_scenario(root, path).call


def submit(client, config, path: str, data: dict, *, message: bool = True) -> str:
    """A form of the Redaktion sent as the browser sends it; returns where the answer leads."""
    response = client.post(path, data={**data, "csrf": config.csrf}, headers={"origin": BASE_URL})
    location = response.headers.get("location", "")
    if response.status_code != 303 or (message and "ok=" not in location):
        raise ScenarioError(f"POST {path}: {response.status_code} {location} {response.text[:300]}")
    return location


def submit_until_done(client, config, app, path: str, data: dict, succeeded, *, wait: float = 6 * 3600) -> str:
    """A form of the Redaktion whose work may be taken on as a job: the time of this call is the **whole**
    time from the request to the successful end of the work, whichever way the Redaktion does it.

    - The request does the work itself (today, B-18): the answer leads back with ``ok=``.
    - The request starts a job (K3a): the answer leads to the page of the job. The job is waited for (its
      object if the application knows it under the last part of the address, else its page is asked until it
      no longer shows a running job), an error of the job is an error here, and the page of the finished job
      is asked once, as the browser does.

    In both cases ``succeeded()`` must then confirm the result in the store or on disk; a request that was only
    accepted is not a measurement. Returns ``"anfrage"`` or ``"auftrag"``."""
    location = submit(client, config, path, data, message=False)
    if "ok=" in location:
        way = "anfrage"
    else:
        way, deadline = "auftrag", time.monotonic() + wait
        job = app.state.jobs.get(location.split("?")[0].rsplit("/", 1)[1])
        while True:
            if job is not None and not job.running:
                if job.error is not None:
                    raise ScenarioError(f"POST {path}: the job failed: {job.error}")
                if client.get(location).status_code not in (200, 303):
                    raise ScenarioError(f"POST {path}: the page of the finished job did not answer")
                break
            if job is None and client.get(location).status_code == 303:   # the finished page leads on
                break
            if time.monotonic() > deadline:
                raise ScenarioError(f"POST {path}: the job did not end within {wait} s")
            time.sleep(0.005)
    if not succeeded():
        raise ScenarioError(f"POST {path}: answered ({way}), but the result is not there")
    return way


def measured(name: str, work, *, repeat: int = 1, memory: bool = False, note: str = "") -> dict:
    """Run ``work`` ``repeat`` times; the row holds the median time and the counts of the last run."""
    times = []
    for _ in range(repeat):
        METER.reset()
        started = time.perf_counter()
        work()
        times.append(time.perf_counter() - started)
    row = {"vorgang": name, "sekunden": round(statistics.median(times), 3), "anweisungen": METER.statements,
           "pragma": METER.pragmas, "wiederholungen": None if METER.keys_full else METER.repeats,
           "verbindungen": METER.connections, "je_datenbank": dict(METER.by_database.most_common(4)),
           "haeufigste": [[count, text] for text, count in METER.by_text.most_common(3)],
           "schreibsperre_s": round(METER.lock_held, 3), "laengste_sperre_s": round(METER.lock_longest, 3),
           "hinweis": note}
    if memory:
        tracemalloc.start()
        work()
        row["python_spitze_mib"] = round(tracemalloc.get_traced_memory()[1] / 2**20, 1)
        tracemalloc.stop()
    print(f"{name}: {row['sekunden']} s, {row['anweisungen']} statements ({row['pragma']} PRAGMA, "
          f"{row['wiederholungen']} repeated), {row['verbindungen']} connections, write lock "
          f"{row['schreibsperre_s']} s" + (f", peak {row['python_spitze_mib']} MiB" if memory else ""), flush=True)
    return row


# Which scenarios answer which criterion (docs/audits/korrekturplan-vor-c2-4.md 4.3; issue #198, section 6).
P2_PAGES = ("Seite / (Übersicht)", "Seite /quellen", "Seite /aussage/7", "Seite /artikel (Liste)",
            "Seite /artikel/artikel-0001", "Seite /artikel/artikel-0000", "Seite /geteilt", "Seite /themen",
            "Seite /recherche")
P3 = ("Seite /sammlung/sammlung-000", "SCHREIBEN Sammlung: Freigabe (approve)", "SCHREIBEN Sammlung: Export",
      "SCHREIBEN HTTP Sammlung freigeben", "SCHREIBEN HTTP Sammlung exportieren")
P4B = ("Aussage: status() einer Aussage", "Teilung: shared.standing() für eine",
       "Weitergabeprüfung eines Originals (_passable)")


def prepared(root: Path, build: Build) -> dict[str, Scenario]:
    """name -> scenario. Reading scenarios first; the writing ones (``SCHREIBEN``, ``AUFBAU``) change the store."""
    size, state = build.size, build.state
    library_ctx = cli_common.context(str(root), LIBRARY)
    out = root.parent / f"{root.name}.messung"
    own, shared_article = slug(1), slug(0)       # article 0 cites a share in its first passage, article 1 does not
    first_share = state["shares"][0] if state["shares"] else None
    made, plan = state.get("schutz") or {}, state.get("plan") or {}
    found: dict[str, Scenario] = {}
    unique = UNIQUE

    def knowledge():
        return knowledge_of(root, LIBRARY)

    def articles():
        return articles_of(root)

    def collections():
        return Collections(articles_of(root))

    def read(name: str, work, note: str = "") -> None:
        found[name] = Scenario(lambda: work, note)

    def write(name: str, work, note: str = "einmal je Kopie", setup=None) -> None:
        def prepare():
            value = setup() if setup else None
            return (lambda: work(value)) if setup else work
        found[name] = Scenario(prepare, note, writing=True)

    def show(name: str, path, note: str = "", **options) -> None:
        found[name] = page_scenario(root, path, note, **options)

    def new_collection_version() -> int:
        name, parts = collection_slug(0), build.collection_parts(0)
        latest = collections().version(name)
        # the same parts in reverse order (and back again at the next call): a new version that can be approved
        wanted = parts[::-1] if [p["slug"] for p in latest["parts"]] == [p[0] for p in parts] else parts
        return collections().save(name, wanted, actor="jutta")["number"]

    def retrieval_of(document: int) -> str:
        return source_text.find_by_sha(library_ctx, authority(), sha_of(LIBRARY, document))[1].retrieval_id

    # knowledge
    read("Aussage: status() einer Aussage", lambda: knowledge().status(7))
    read("Aussage: evidence_view() einer Aussage", lambda: knowledge().evidence_view(7))
    read("Aussagen: claims() des Bereichs", lambda: knowledge().claims())
    read("Aussagen: usable_claims() des Bereichs", lambda: knowledge().usable_claims())
    read("Aussagenindex neu aufbauen", lambda: knowledge().rebuild_claim_index())
    read("Themen: entries()", lambda: knowledge().entries())
    if made and plan:
        ids = made["aussagen"]
        read("Aussage: status() bei im öffentlichen Bereich gesperrter Textfassung",
             lambda: knowledge().status(ids["oeffentlich"][plan["public_text_version_blocked"][0]][0]))
        read("Aussage: status() mit älterer HTML-Fassung", lambda: knowledge().status(ids["html_text"][0]),
             "die heutige Textfassung wird in jedem Aufruf neu gewonnen")
        read("Aussage: status() mit Grundlage (Teilung aktiv)", lambda: knowledge().status(ids["grundlage"][0]))
    # documents
    read("Bibliothek: library.originals()", lambda: library.originals(knowledge()))
    read("Volltextsuche im Bereich (library.search)", lambda: library.search(knowledge(), "Kostendeckel"))
    read("Sperren des Bereichs: ctx.blocked_originals()", lambda: library_ctx.blocked_originals())
    read("Weitergabeprüfung eines Originals (_passable)", lambda: Exporter(articles())._passable(sha_of(LIBRARY, 3)))
    # shares
    read("Geteiltes Wissen: shared.received()", lambda: shared.received(library_ctx, authority()),
         f"{len(state['shares'])} Teilungen aus {size['workspaces'] - 1} Bereichen")
    read("Teilung: shared.standing() für eine", lambda: shared.standing(library_ctx, authority(), [first_share]))
    # articles
    read("Artikel: articles() (Liste)", lambda: articles().articles(), f"{size['articles']} Artikel")
    read("Artikel: version() eines Artikels", lambda: articles().version(own))
    read("Artikel: problems() ohne Teilung", lambda: articles().problems(own), "5 Passagen, 5 Aussagen")
    read("Artikel: problems() mit Teilung", lambda: articles().problems(shared_article), "1 Passage zitiert Teilung")
    read("Artikel: approval()", lambda: articles().approval(own))
    read("Artikel: Exportvorprüfung (preflight)", lambda: Exporter(articles()).preflight(own, purpose=PURPOSE))
    read("Artikel: Exportvorprüfung mit Teilung",
         lambda: Exporter(articles()).preflight(shared_article, purpose=PURPOSE))
    read("Exporte: Exporter.exports() (alle)", lambda: Exporter(articles()).exports())
    # collections
    read("Sammlungen: collections() (Übersicht)", lambda: collections().collections(),
         f"{size['collections']} Sammlungen je {size['parts']} Teile")
    read("Sammlung: problems()", lambda: collections().problems(collection_slug(0), purpose=PURPOSE),
         f"{size['parts']} Teile")
    read("Sammlung: approval()", lambda: collections().approval(collection_slug(0)))
    read("Sammlung: Exportvorprüfung (preflight)",
         lambda: collections().preflight(collection_slug(0), purpose=PURPOSE))
    read("Sammlungsexporte: Collections.exports()", lambda: collections().exports())
    # every page of the Redaktion (P1); the pages of P2 are named in ``P2_PAGES``
    show("Seite / (Übersicht)", "/")
    show("Seite /quellen", "/quellen")
    show("Seite /quelle/<id>", lambda: f"/quelle/{retrieval_of(3)}")
    show("Seite /original/<id>", lambda: f"/original/{retrieval_of(3)}")
    show("Seite /textfassung/<id>", lambda: f"/textfassung/{knowledge().text_versions_of(sha_of(LIBRARY, 3))[0]['id']}")
    show("Seite /aussage/7", "/aussage/7")
    show("Seite /pruefungen", "/pruefungen")
    show("Seite /themen", "/themen")
    show("Seite /eintrag/1", "/eintrag/1")
    show("Seite /geteilt", "/geteilt")
    show("Seite /artikel (Liste)", "/artikel")
    show(f"Seite /artikel/{own}", f"/artikel/{own}")
    show(f"Seite /artikel/{shared_article}", f"/artikel/{shared_article}", "zitiert eine Teilung")
    show(f"Seite /artikel/{own}/bearbeiten (Artikeleditor)", f"/artikel/{own}/bearbeiten")
    show(f"Seite /artikel/{own}/passage/2", f"/artikel/{own}/passage/2")
    show(f"Seite /artikel/{own}/versionen", f"/artikel/{own}/versionen")
    show(f"Seite /artikel/{own}/vorschau", f"/artikel/{own}/vorschau")
    show(f"Seite /artikel/{own}/arbeitsfassung.md", f"/artikel/{own}/arbeitsfassung.md")
    show(f"Seite /artikel/{own}/export", f"/artikel/{own}/export")
    show(f"Seite /artikel/{own}/sammelpruefung", f"/artikel/{own}/sammelpruefung")
    show("Seite /dossiers", "/dossiers")
    show("Seite /sammlungen", "/sammlungen")
    show(f"Seite /sammlung/{collection_slug(0)}", f"/sammlung/{collection_slug(0)}", f"{size['parts']} Teile")
    show("Seite /exporte", "/exporte")
    show("Seite /recherche", "/recherche")
    show("Seite /recherche?q=Kostendeckel", "/recherche?q=Kostendeckel")
    show("Seite /recherche/freigaben", "/recherche/freigaben", "Redaktion mit --manage-releases", manage=True)
    show("Seite /faelle", "/faelle")
    if made and plan:
        show(f"Seite /fall/{CASE}", f"/fall/{CASE}", f"{CASE_CLAIMS} Aussagen im Fall")
        affected = slug(plan["exported_articles"][-1])
        show(f"Seite /artikel/{affected} (von Schutzinhalten betroffen)", f"/artikel/{affected}")
    # writing: every run starts from a fresh copy of the data set
    write("SCHREIBEN Dokument aufnehmen und indexieren", lambda: import_document(root, LIBRARY, 10_000_000 + (time.time_ns() % 1_000_000 if unique else 0)))
    write("SCHREIBEN Aussage mit Zitat anlegen und bestätigen",
          lambda shas: add_claim(knowledge(), LIBRARY, 5 * 2 + 1, 2, shas),
          setup=lambda: [sha_of(LIBRARY, n) for n in range(2)])
    write("SCHREIBEN Artikel: save() einer neuen Fassung",
          lambda: articles().save(slug(2), build.article_body(2).replace("Eigene Darstellung",
                                                                         f"Neue Darstellung{unique}"),
                                  actor="jutta"))
    write("SCHREIBEN Artikel: Passage prüfen (review)",
          lambda: articles_of(root, "anna").review(slug(3), 2, asserts_fact=True, basis="belegt", result="ok",
                                                   actor="anna"))
    write("SCHREIBEN Artikel: Freigabe für weiteren Zweck",
          lambda: articles_of(root, "anna").set_status(slug(4), "approved", actor="anna",
                                                       purpose=f"Messung{unique}"))
    write("SCHREIBEN Artikel: Export",
          lambda: Exporter(articles()).export(own, out / f"a-artikel{unique}", purpose=PURPOSE, actor="jutta"))
    write("SCHREIBEN Sammlung: neue Fassung speichern", new_collection_version)
    write("SCHREIBEN Sammlung: Freigabe (approve)",
          lambda number: collections().approve(collection_slug(0), purpose=PURPOSE, actor="anna", basis=number),
          f"{size['parts']} Teile; die neue Fassung entsteht vorher", setup=new_collection_version)
    write("SCHREIBEN Sammlung: Export",
          lambda: collections().export(collection_slug(0), out / f"s-sammlung{unique}", purpose=PURPOSE, actor="jutta"),
          f"{size['parts']} Teile")
    write("SCHREIBEN Teilung anlegen (share)",
          lambda: knowledge_of(root, sources(size)[0]).share([SOURCE_CLAIMS], LIBRARY, purpose="Messung",
                                                             actor="jutta", carry=True))

    # the same through the routes of the Redaktion, measured until the work has ended successfully: today the
    # request is answered only when the work is done (B-18); as a job, the job is waited for (submit_until_done)
    def session(with_new_version: bool):
        def setup():
            number = new_collection_version() if with_new_version else collections().version(collection_slug(0))["number"]
            (out / "redaktion").mkdir(parents=True, exist_ok=True)
            return (*redaktion(root, export_dir=out / "redaktion"), number)
        return setup
    whole = "Gesamtdauer von der Anfrage bis zum erfolgreichen Abschluss (in der Anfrage oder als Auftrag)"
    write("SCHREIBEN HTTP Sammlung freigeben (POST /sammlung/<slug>/freigeben)",
          lambda s: submit_until_done(
              s[0], s[1], s[2], f"/sammlung/{collection_slug(0)}/freigeben",
              {"purpose": PURPOSE, "note": "", "basis_version": str(s[3])},
              lambda: collections().version(collection_slug(0), s[3])["status"] == "approved"),
          f"{size['parts']} Teile; {whole}; geprüft: die Fassung ist freigegeben", setup=session(True))
    write("SCHREIBEN HTTP Sammlung exportieren (POST /sammlung/<slug>/export)",
          lambda s: submit_until_done(
              s[0], s[1], s[2], f"/sammlung/{collection_slug(0)}/export",
              {"purpose": PURPOSE, "folder": "s-http", "basis_version": str(s[3])},
              lambda: (out / "redaktion" / "s-http" / "index.html").is_file()),
          f"{size['parts']} Teile; {whole}; geprüft: der Export liegt im Ordner", setup=session(False))

    def article_export_job(s):
        client, config, app, _ = s
        number = articles().version(own)["number"]
        location = submit(client, config, f"/artikel/{own}/export",
                          {"purpose": PURPOSE, "folder": "a-http", "basis_version": str(number)}, message=False)
        job = app.state.jobs.get(location.rsplit("/", 1)[1])
        while job.running:
            time.sleep(0.005)
        if job.error is not None:
            raise ScenarioError(f"export job: {job.error}")
        if client.get(location).status_code != 303:      # the page of the finished job leads back with the result
            raise ScenarioError("the page of the finished job did not answer with the result")
    write("SCHREIBEN HTTP Artikel exportieren (Auftrag bis fertig, mit Auftragsseite)", article_export_job,
          "POST /artikel/<slug>/export, dann /artikel/<slug>/auftrag/<id>", setup=session(False))

    # the cost of building, at the size the data set has (P6: „Kosten je Aussage“)
    def some_claims(shas):
        for n, sha in enumerate(shas):
            confirmed(knowledge(), f"Messaussage {n}: Verband {n} nennt eine weitere Kostengrenze.", sha,
                      quote(LIBRARY, n, 5))
    write("AUFBAU 20 Aussagen mit Zitat anlegen und bestätigen", some_claims, "Kosten je Aussage = Zeit / 20",
          setup=lambda: [sha_of(LIBRARY, n) for n in range(20)])

    def some_documents():
        for n in range(5):
            import_document(root, LIBRARY, 20_000_000 + n)
    write("AUFBAU 5 Dokumente aufnehmen und indexieren", some_documents, "Kosten je Dokument = Zeit / 5")
    write("AUFBAU 1 Artikel anlegen, 6 Passagen prüfen, freigeben",
          lambda: build.article(1, name="messartikel"), "zitiert dieselben Aussagen wie Artikel 1")
    return found


def scenarios(root: Path, build: Build) -> dict:
    """name -> (callable, note), as the older commands use it: preparation and work in one call."""
    return {name: (scenario.call, scenario.note) for name, scenario in prepared(root, build).items()}


def sizes_on_disk(root: Path) -> dict:
    files = [p for p in root.rglob("*") if p.is_file()]
    databases = sorted(((p.stat().st_size, str(p.relative_to(root))) for p in files if p.suffix == ".sqlite3"),
                       reverse=True)
    return {"dateien": len(files), "gesamt_mib": round(sum(p.stat().st_size for p in files) / 2**20, 1),
            "groesste_datenbanken": [[round(size / 2**20, 2), name] for size, name in databases[:6]]}


# -- counter-experiments: a change tried in this process only ---------------------------------------------------

def variant_sha_index() -> None:
    """``documents/source_text.find_by_sha`` reads every stored retrieval of every readable partition and
    compares the SHA-256 in Python (``store.list(authority=…)`` without a filter). This variant answers a
    complete SHA-256 from the index of the original store (``OriginalStore.list(sha256=…)``) with the same
    result; a prefix goes the old way."""
    original = source_text.find_by_sha

    def find_by_sha(ctx, authority, digest: str):
        if not re.fullmatch(r"[0-9a-f]{64}", digest or ""):
            return original(ctx, authority, digest)
        hits = [(store, r) for store in ctx.readable() if store.exists()
                for r in store.list(authority=authority, sha256=digest)]
        if not hits:
            raise source_text.OriginalError(f"no stored original with SHA-256 {digest}… in {ctx.label}")
        return max(hits, key=lambda hit: hit[1].retrieved_at)
    source_text.find_by_sha = find_by_sha


VARIANTS = {"sha-index": variant_sha_index}


def chosen(found: dict, args) -> list[str]:
    only = [name.strip() for name in args.only.split(",")] if args.only else None
    skip = [name.strip() for name in args.skip.split(",")] if getattr(args, "skip", None) else []
    return [name for name in found if (not only or any(part in name for part in only))
            and not any(part in name for part in skip)]


# -- the three kinds of run on copies of a data set (issue #198, 4.14) -------------------------------------------

def _summary(entries: list[dict]) -> dict:
    """The write transactions of one run of a scenario, for the knowledge databases and for the other stores."""
    def part(rows):
        return {"transaktionen": len(rows), "halten_summe_s": round(sum(r["halten_s"] for r in rows), 4),
                "halten_laengste_s": round(max((r["halten_s"] for r in rows), default=0.0), 4),
                "warten_summe_s": round(sum(r["warten_s"] for r in rows), 4),
                "oeffnen_summe_s": round(sum(r["oeffnen_s"] or 0.0 for r in rows), 4)}
    knowledge = [r for r in entries if r["datenbank"] == "wissen.sqlite3"]
    return {"wissen": part(knowledge), "andere": part([r for r in entries if r["datenbank"] != "wissen.sqlite3"])}


def _median_summary(runs: list[dict]) -> dict:
    return {group: {key: round(statistics.median(run[group][key] for run in runs), 4) for key in runs[0][group]}
            for group in runs[0]}


def one(root: Path, base: Path | None, name: str, repeat: int, tag: str) -> dict:
    """One scenario of a ``count``, ``time`` or ``locks`` run on fresh copies of the data set of ``root``.

    A writing scenario runs ``repeat`` times, each time once on a copy of its own (identical starting copies).
    A reading scenario runs ``repeat`` times one after the other on one copy of its own: its first call is the
    first reading of the kept data set, and every time is reported. A count run makes one call."""
    row, copy, times, runs = {"vorgang": name}, None, [], []
    try:
        copy = work_copy(root, base, tag)
        scenario = prepared(copy, Build(copy))[name]
        row.update(schreibend=scenario.writing, hinweis=scenario.note)
        for number in range(1 if MODE == "count" else repeat):
            if number and scenario.writing:
                discard(copy)
                copy = work_copy(root, base, tag)
            work = prepared(copy, Build(copy))[name].prepare()
            METER.reset()
            CHECKS.reset()
            LOCKS.clear()
            started = time.perf_counter()
            work()
            times.append(time.perf_counter() - started)
            if MODE == "locks":
                runs.append(_summary(list(LOCKS)))
    except (Exception, SystemExit) as error:  # noqa: BLE001 - reported with the row; the run goes on
        row["fehler"] = f"{type(error).__name__}: {error}"[:600]
    finally:
        discard(copy)
    if times:
        row.update(sekunden=round(statistics.median(times), 4), zeiten_s=[round(t, 4) for t in times])
    if MODE == "count" and times:
        row.pop("zeiten_s")
        row["sekunden_mit_zaehlung"] = row.pop("sekunden")       # no measurement of time: the counting is in it
        row.update(anweisungen=METER.statements, pragma=METER.pragmas,
                   wiederholungen=None if METER.keys_full else METER.repeats, verbindungen=METER.connections,
                   je_datenbank=dict(METER.by_database.most_common(4)),
                   haeufigste=[[count, text] for text, count in METER.by_text.most_common(3)],
                   transaktionen=METER.transactions, schutzpruefungen=CHECKS.row())
    if MODE == "locks" and runs:
        row.update(sperren=_median_summary(runs), sperren_je_lauf=runs)
    return row


def table_of(rows: list[dict]) -> str:
    if MODE == "count":
        lines = ["| Datensatz | Vorgang | SQL-Anweisungen | davon PRAGMA | exakte Wiederholungen | Verbindungen | "
                 "Schutzprüfungen | davon wiederholt | Quote P5 |", "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for row in rows:
            if "fehler" in row:
                lines.append(f"| {row['datensatz']} | {row['vorgang']} | FEHLER: {row['fehler'][:120]} | | | | | | |")
                continue
            checks = row["schutzpruefungen"]
            quota = "" if checks["quote"] is None else f"{100 * checks['quote']:.1f} %"
            lines.append(f"| {row['datensatz']} | {row['vorgang']} | {row['anweisungen']} | {row['pragma']} | "
                         f"{'' if row['wiederholungen'] is None else row['wiederholungen']} | {row['verbindungen']} "
                         f"| {checks['aufrufe']} | {checks['wiederholt']} | {quota} |")
    elif MODE == "locks":
        lines = ["| Datensatz | Vorgang | Zeit (s) | Schreibtransaktionen Wissen | Sperre gehalten Summe (s) | längste "
                 "(s) | Warten auf die Sperre (s) | Öffnen (s) | andere Speicher: Transaktionen | gehalten (s) |",
                 "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for row in rows:
            if "fehler" in row:
                lines.append(f"| {row['datensatz']} | {row['vorgang']} | FEHLER: {row['fehler'][:120]} | | | | | | | |")
                continue
            own, other = row["sperren"]["wissen"], row["sperren"]["andere"]
            lines.append(f"| {row['datensatz']} | {row['vorgang']} | {row['sekunden']} | {own['transaktionen']:g} | "
                         f"{own['halten_summe_s']} | {own['halten_laengste_s']} | {own['warten_summe_s']} | "
                         f"{own['oeffnen_summe_s']} | {other['transaktionen']:g} | {other['halten_summe_s']} |")
    else:
        lines = ["| Datensatz | Vorgang | Zeit, Median (s) | einzelne Läufe (s) |", "|---|---|---:|---|"]
        for row in rows:
            if "fehler" in row:
                lines.append(f"| {row['datensatz']} | {row['vorgang']} | FEHLER: {row['fehler'][:120]} | |")
                continue
            lines.append(f"| {row['datensatz']} | {row['vorgang']} | {row['sekunden']} | "
                         f"{', '.join(str(t) for t in row['zeiten_s'])} |")
    return "\n".join(lines)


def run_on_copies(args) -> None:
    """``count``, ``time`` and ``locks``: the chosen scenarios of every data set named, on fresh copies."""
    if MODE == "plain" and (sqlite3.connect is not _connect or KnowledgeStore._transaction is not _transaction
                            or tracemalloc.is_tracing()):
        raise SystemExit("a time run must not be instrumented")
    base = Path(args.work).resolve() if args.work else None
    result = {"art": MODE, "instrumentierung": instrumentation(), "wiederholungen_je_vorgang": args.repeat,
              "begonnen": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **machine(), "datensaetze": [], "messungen": []}
    rows = result["messungen"]

    def keep():
        if args.json:
            Path(args.json).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    for number, name in enumerate(args.root):
        root = Path(name).resolve()
        build = Build(root)
        label = args.label.split(",")[number] if args.label else f"{root.parent.parent.name}"
        kept = {"manifest": None, "unveraendert": None} if args.no_verify else unchanged(root, quiet=True)
        if kept["unveraendert"] is False:
            raise SystemExit(f"{root.parent} is not the data set of its manifest any more (see 'verify')")
        result["datensaetze"].append({"name": label, "pfad": str(root.parent), "groesse": build.size_name,
                                      "seed": build.seed, **kept})
        names = chosen(prepared(root, build), args)
        default = MODE == "locks" and not args.only    # a locks run is about the writing scenarios
        for scenario in names:
            if default and not scenario.startswith(("SCHREIBEN", "AUFBAU")):
                continue
            row = {"datensatz": label, **one(root, base, scenario, args.repeat, f"{MODE}-{os.getpid()}")}
            rows.append(row)
            print(f"[{label}] {scenario}: " + (row["fehler"] if "fehler" in row else json.dumps(
                {k: row[k] for k in ("sekunden", "zeiten_s", "anweisungen", "wiederholungen") if k in row}
                | ({"P5": row["schutzpruefungen"]["quote"]} if "schutzpruefungen" in row else {})
                | ({"sperre_wissen": row["sperren"]["wissen"]} if "sperren" in row else {}), ensure_ascii=False)),
                flush=True)
            keep()
        if not args.no_verify and kept["manifest"]:
            after = unchanged(root, quiet=True)
            result["datensaetze"][-1]["unveraendert_nach_dem_lauf"] = after["unveraendert"]
    result.update(beendet=time.strftime("%Y-%m-%dT%H:%M:%S%z"), last_am_ende=[round(v, 2) for v in os.getloadavg()],
                  rss_spitze_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                                       / (2**20 if sys.platform == "darwin" else 1024), 1))
    keep()
    print(table_of(rows))


def show_inventory(args) -> None:
    for name in args.root:
        root = Path(name).resolve()
        copy = work_copy(root, Path(args.work).resolve() if args.work else None, f"inventar-{os.getpid()}")
        try:
            print(json.dumps({"datensatz": str(root.parent),
                              "inventar": inventory(copy, Build(copy), full=args.full)}, indent=1,
                             ensure_ascii=False))
        finally:
            discard(copy)


# -- the series with real blocks (issue #198, 4.14 and P4 b) ------------------------------------------------------

# Of the blocks of the series: a quarter each on text versions of the workspace's own originals and of
# originals of the public area (blocked there, seen from the workspace), the rest on claims and topic entries.
BLOCK_MIX = (("text_version_own", 0.25), ("text_version_public", 0.25), ("claim", 0.40), ("entry", 0.10))


def real_blocks(args) -> None:
    """Copies of a data set with 0, 1,000 and 10,000 **real** blocks: set by ``KnowledgeStore.block`` on targets
    that exist. The targets are a stock made for this series through the domain modules (originals with their
    text versions in the library and in the public area, claims, topic entries); the stock is the same in every
    copy, only the number of blocked targets differs, so nothing else grows from one step to the next. No block
    hits what the scenarios read. Each step is kept as a data set of its own (``<out>/sperren-N/ausgang``)."""
    source, out = Path(args.root[0]).resolve(), Path(args.out).resolve()
    counts = sorted(int(value) for value in args.counts.split(","))
    top = max(counts)
    work = out / "bau"
    if (out / f"sperren-{top}").exists():
        raise SystemExit(f"{out} holds the series already")
    clone(source.parent, work)
    root = work / source.name
    build = Build(root)
    ctx, knowledge, public = cli_common.context(str(root), LIBRARY), knowledge_of(root, LIBRARY), \
        knowledge_of(root, None)
    stock = {kind: round(top * share) for kind, share in BLOCK_MIX}
    targets, started = [], time.perf_counter()
    for number in range(stock["text_version_own"]):
        content = document_text("vorrat-eigen", number).encode()
        import_original(ctx, authority(), content=content, name=f"vorrat-{number}.txt",
                        public_url=f"https://www.bundestag.de/resource/blob/vorrat-eigen-{number}",
                        title=f"Vorrat {number}")
        version = knowledge.prepare_text(hashlib.sha256(content).hexdigest(), actor="jutta")
        targets.append(("text_version_own", version["id"]))
    for number in range(stock["text_version_public"]):
        sha, _ = put_public(root, number, label="vorrat-oeffentlich", index=False)
        targets.append(("text_version_public", public.prepare_text(sha, actor="jutta")["id"]))
    for number in range(stock["claim"]):
        targets.append(("claim", knowledge.add_claim(f"Vorratsaussage {number}: ohne Beleg, nur als Ziel einer Sperre.",
                                                     kind="quellenaussage", actor="jutta", rendering="sinngemaess")))
    for number in range(stock["entry"]):
        targets.append(("entry", knowledge.add_topic(f"vorrat-{number}", title=f"Vorrat {number}", actor="jutta")))
    random.Random(f"{build.seed}-sperren").shuffle(targets)
    made = time.perf_counter() - started
    print(f"stock: {dict(Counter(kind for kind, _ in targets))} in {made:.1f} s", flush=True)
    build.state["sperrreihe"] = {"vorrat": dict(Counter(kind for kind, _ in targets)), "vorrat_sekunden": round(made, 1),
                                 "quelle": str(source.parent), "stufen": {}}
    done = 0
    for count in counts:
        started = time.perf_counter()
        for kind, target in targets[done:count]:
            if kind == "text_version_public":
                public.block("text_version", target, reason="terms_changed", actor="jutta")
            else:
                knowledge.block("text_version" if kind == "text_version_own" else kind, target,
                                reason="source_withdrawn" if kind == "text_version_own" else "privacy", actor="jutta")
        seconds = time.perf_counter() - started
        settle(root, build.size)
        build.state["sperrreihe"]["stufen"][str(count)] = {
            "sperren": dict(Counter(kind for kind, _ in targets[:count])), "sekunden_fuer_neue_sperren": round(seconds, 1),
            "ms_je_sperre": round(1000 * seconds / max(1, count - done), 2),
            "sperrzeilen_bibliothek": rows_in(root, LIBRARY, "blocks"),
            "sperrzeilen_oeffentlich": rows_in(root, None, "blocks"),
            "originale_gesperrt_fuer_bibliothek": len(ctx.blocked_originals())}
        build.state["sperrreihe"]["sperren"] = count
        build.save()
        done = count
        kept = out / f"sperren-{count}" / "ausgang"
        clone(work, kept)
        freeze(argparse.Namespace(root=str(kept / source.name)))
        print(f"sperren-{count}: {build.state['sperrreihe']['stufen'][str(count)]}", flush=True)
    shutil.rmtree(work, ignore_errors=True)


# -- the series of P4 (b): one thing grows, the three point checks are measured -------------------------------------

def p4b(args) -> None:
    """Build the data sets of two series of P4 (b), each step kept as a data set of its own
    (``<base>/<series>-N/ausgang``): ``aussagen`` (100, 500 and 2,000 claims in a library of 400 documents) and
    ``dokumente`` (100, 1,000 and 10,000 documents, 100 claims). Each has one source workspace with a share and
    one approved article, so ``status()``, the standing of a share and the check of an original can be asked.
    The third series, 0 to 10,000 blocks, is ``sperren``. Measured with ``count`` and ``time`` (``--only`` the
    three checks, see ``P4B``)."""
    base = Path(args.base).resolve()
    for series in args.series.split(","):
        steps = {"aussagen": (100, 500, 2000), "dokumente": (100, 1000, 10000)}[series]
        if (base / f"{series}-{steps[-1]}").exists():
            print(f"{series}: already built")
            continue
        work = base / f"{series}-bau"
        shutil.rmtree(work, ignore_errors=True)
        root = work / "store"
        documents = 400 if series == "aussagen" else steps[0]
        build = Build(root, f"p4b-{series}", {**LEGACY_KLEIN, "workspaces": 2, "articles": 1, "shares_per_source": 1,
                                              "documents": documents + SOURCE_DOCUMENTS, "claims": 100 + SOURCE_CLAIMS},
                      seed=args.seed)
        build.workspaces()
        build._documents(LIBRARY, documents)
        build._documents(sources(build.size)[0], SOURCE_DOCUMENTS)
        build._claims(sources(build.size)[0], SOURCE_CLAIMS, SOURCE_DOCUMENTS)
        build._claims(LIBRARY, 50, 100 if series == "dokumente" else documents)
        build.shares()
        build.article(0)
        for step in steps:
            started = time.perf_counter()
            if series == "aussagen":
                build._claims(LIBRARY, step, documents)
            else:
                build._claims(LIBRARY, 100, 100)
                build._documents(LIBRARY, step)
            settle(root, build.size)
            build.state["reihe"] = {"reihe": series, "stufe": step, "sekunden": round(time.perf_counter() - started, 1)}
            build.save()
            kept = base / f"{series}-{step}" / "ausgang"
            clone(work, kept)
            freeze(argparse.Namespace(root=str(kept / "store")))
            print(f"{series}-{step}: built in {build.state['reihe']['sekunden']} s", flush=True)
        shutil.rmtree(work, ignore_errors=True)


# -- P6: what the build of the complete data set would take, from the curves of the builds made -------------------

def extrapolate(args) -> None:
    """From the state files of built data sets (``--state``, smallest first): the cost per claim, document,
    article and collection part as it was measured while each data set grew, and what follows for ``p6``. The
    cost per claim is fitted as ``a + b · claims in the workspace`` per data set; ``a`` and ``b`` are then
    carried to the documents of ``p6`` in proportion to the number of library documents between the two largest
    data sets given (a straight line through two points: an estimate, not a measurement)."""
    def fit(points):
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        if len(points) < 2 or len(set(xs)) < 2:
            return (ys[0] if ys else 0.0), 0.0
        mx, my = statistics.fmean(xs), statistics.fmean(ys)
        slope = sum((x - mx) * (y - my) for x, y in points) / sum((x - mx) ** 2 for x in xs)
        return my - slope * mx, slope

    def line(first, second, at):
        (x1, y1), (x2, y2) = first, second
        return y1 if x1 == x2 else y1 + (y2 - y1) * (at - x1) / (x2 - x1)
    found = []
    for name in args.state:
        state = json.loads(Path(name).read_text())
        build = Build(Path(name[:-len(".state.json")]))
        curve = state.get("verlauf", {}).get(f"claims:{LIBRARY}", [])
        points = [(done - items / 2, 1000 * seconds / items) for done, items, seconds in curve if items]
        a, b = fit(points)
        phases = {**{k: v for k, v in state.get("teilweise", {}).items()}, **state["phases"]}

        def each(phase):
            return round(1000 * phases[phase]["seconds"] / max(1, phases[phase]["items"]), 2) if phase in phases else None
        collections = state.get("verlauf", {}).get("collections", [])
        found.append({
            "datensatz": state["size"], "seed": state.get("seed"), "dokumente_bibliothek": build.library_documents,
            "aussagen_bibliothek": build.library_claims, "aussagen_beim_schreiben_der_artikel": build.first_claims,
            "fertige_phasen": state["done"],
            "ms_je_aussage_erste": round(points[0][1], 2) if points else None,
            "ms_je_aussage_letzte": round(points[-1][1], 2) if points else None,
            "ms_je_aussage_mittel": round(1000 * sum(s for _, _, s in curve) / max(1, sum(i for _, i, _ in curve)), 2)
            if curve else None,
            "anpassung_ms_je_aussage": {"a_ms": round(a, 3), "b_ms_je_vorhandener_aussage": round(b, 6)},
            "ms_je_dokument": each("documents"), "ms_je_artikel": each("articles"),
            "ms_je_sammlungsteil": round(1000 * sum(s for _, _, s in collections)
                                         / max(1, len(collections) * build.size["parts"]), 2) if collections else None,
            "teile_je_sammlung": build.size["parts"]})
    print(json.dumps(found, indent=1, ensure_ascii=False))
    usable = [f for f in found if f["ms_je_aussage_mittel"] is not None]
    if len(usable) < 2:
        return
    small, large = usable[-2], usable[-1]
    documents = SIZES["p6"]["documents"] - SOURCE_DOCUMENTS * 49 - 140
    claims = SIZES["p6"]["claims"] - SOURCE_CLAIMS * 49 - (2 * 140 + BASIS_CLAIMS + CASE_CLAIMS)
    first = 5 * SIZES["p6"]["articles"]

    def carried(key, sub=None, x="dokumente_bibliothek", at=documents):
        value = (lambda f: f[key][sub]) if sub else (lambda f: f[key])
        if value(small) is None or value(large) is None:
            return None
        return max(0.0, line((small[x], value(small)), (large[x], value(large)), at))
    a = carried("anpassung_ms_je_aussage", "a_ms")
    b = max(0.0, large["anpassung_ms_je_aussage"]["b_ms_je_vorhandener_aussage"])
    seconds_claims = (a * claims + b * claims * claims / 2) / 1000
    per_article = carried("ms_je_artikel", x="aussagen_beim_schreiben_der_artikel", at=first)
    per_part = carried("ms_je_sammlungsteil", x="aussagen_beim_schreiben_der_artikel", at=first)
    per_document = carried("ms_je_dokument")
    estimate = {
        "grundlage": [small["datensatz"], large["datensatz"]],
        "p6": {"dokumente_bibliothek": documents, "aussagen_bibliothek": claims, "artikel": 1000,
               "sammlungsteile": 100 * 100},
        "ms_je_aussage_bei_leerem_bereich_geschaetzt": round(a, 2),
        "ms_je_aussage_am_ende_geschaetzt": round(a + b * claims, 2),
        "stunden_aussagen": round(seconds_claims / 3600, 2),
        "stunden_dokumente": None if per_document is None else round(per_document * 10000 / 3.6e6, 2),
        "stunden_artikel": None if per_article is None else round(per_article * 1000 / 3.6e6, 2),
        "stunden_sammlungen": None if per_part is None else round(per_part * 10000 / 3.6e6, 2)}
    estimate["stunden_gesamt_ohne_schutzinhalte_und_exporte"] = round(sum(
        v for k, v in estimate.items() if k.startswith("stunden_") and v is not None), 2)
    print(json.dumps({"hochrechnung_p6": estimate}, indent=1, ensure_ascii=False))
    if args.json:
        Path(args.json).write_text(json.dumps({"datensaetze": found, "hochrechnung_p6": estimate}, indent=1,
                                              ensure_ascii=False))


# -- the older commands: one store, measured in place ----------------------------------------------------------------

def run(args) -> None:
    global UNIQUE
    UNIQUE = f"-{time.time_ns()}"
    root = Path(args.root).resolve()
    build = Build(root)
    state = build.state
    found = scenarios(root, build)
    rows = []
    for name in chosen(found, args):
        work, note = found[name]
        writing = name.startswith(("SCHREIBEN", "AUFBAU"))
        if writing and args.no_writes:
            continue
        rows.append(measured(name, work, repeat=1 if writing else args.repeat, note=note))
        if args.json:  # after every row: a long run that is interrupted keeps what it measured
            Path(args.json).write_text(json.dumps({"groesse": state["size"], "ohne_zaehlung": PLAIN,
                                                   "variante": args.variant, "messungen": rows},
                                                  indent=1, ensure_ascii=False))
    result = {"groesse": state["size"], "ohne_zaehlung": PLAIN, "variante": args.variant,
              "aufbau": state["phases"],
              "platte": sizes_on_disk(root),
              "rss_spitze_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
              "python": sys.version.split()[0], "sqlite": sqlite3.sqlite_version, "messungen": rows}
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1, ensure_ascii=False))
    print(table(rows))
    print(json.dumps({k: result[k] for k in ("platte", "rss_spitze_mib", "python", "sqlite")}, ensure_ascii=False))


def table(rows: list[dict]) -> str:
    lines = ["| Vorgang | Zeit (s) | SQL-Anweisungen | davon PRAGMA | exakte Wiederholungen | Verbindungen | "
             "Schreibsperre (s) | häufigste Anweisung |", "|---|---:|---:|---:|---:|---:|---:|---|"]
    for row in rows:
        top = f"{row['haeufigste'][0][0]}× `{row['haeufigste'][0][1][:60]}`" if row["haeufigste"] else ""
        repeats = "" if row["wiederholungen"] is None else row["wiederholungen"]
        lines.append(f"| {row['vorgang']} | {row['sekunden']} | {row['anweisungen']} | {row['pragma']} | {repeats} | "
                     f"{row['verbindungen']} | {row['schreibsperre_s'] or ''} | {top} |")
    return "\n".join(lines)


def profile(args) -> None:
    """Where the time of one scenario goes: the functions of the package with the largest cumulative time."""
    import cProfile
    import io
    import pstats
    root = Path(args.root).resolve()
    found = scenarios(root, Build(root))
    name = chosen(found, args)[0]
    profiler = cProfile.Profile()
    profiler.enable()
    found[name][0]()
    profiler.disable()
    stream = io.StringIO()
    pstats.Stats(profiler, stream=stream).sort_stats("cumulative").print_stats(400)
    print(name)
    shown = 0
    for line in stream.getvalue().splitlines():
        if ("open_intelligence" in line or "sqlite3" in line) and "scripts/audit" not in line:
            print(line.replace(str(Path(__file__).resolve().parents[2]) + "/", "")[:170])
            shown += 1
            if shown >= args.lines:
                break


def deletion(args) -> None:
    """Deleting one claim (``block(..., delete=True)``) on a copy of the store: the wording is erased from every
    free text of the database, so the cost grows with the database."""
    root = Path(args.root).resolve()
    copy = root.parent / f"{root.name}.loeschkopie"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(root, copy)
    try:
        knowledge = knowledge_of(copy, LIBRARY)
        rows = [measured("Aussage sperren (block)", lambda: knowledge.block("claim", 11, reason="privacy",
                                                                           actor="jutta")),
                measured("Aussage löschen (block, delete=True)",
                         lambda: knowledge.block("claim", 12, reason="privacy", actor="jutta", delete=True))]
        print(table(rows))
        if args.json:
            Path(args.json).write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def plans(args) -> None:
    """The query plan of every distinct SELECT a scenario runs: which of them read a whole table (``SCAN``
    without an index), how often they run in the scenario and how many rows the table has in this store."""
    root = Path(args.root).resolve()
    found = scenarios(root, Build(root))
    counts: Counter = Counter()
    full: dict = {}
    for name in chosen(found, args):
        found[name][0]()
        for text, value in METER.full.items():
            full[text] = value
        for text, count in METER.by_text.items():
            counts[text] += count
    print(f"{len(full)} verschiedene Anweisungen in: {', '.join(chosen(found, args))}")
    print("| Ausführungen | Tabelle ganz gelesen | Zeilen der Tabelle | Anweisung |\n|---:|---|---:|---|")
    for text, (path, sql, parameters) in sorted(full.items(), key=lambda item: -counts[item[0][:140]]):
        if not sql.upper().startswith("SELECT") or not path or not Path(path).exists():
            continue
        with closing(_connect(f"file:{path}?mode=ro", uri=True)) as db:
            try:
                plan = [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + sql, [None] * parameters)]
            except sqlite3.Error:
                continue
            scanned = [step.split()[1] for step in plan if step.startswith("SCAN") and "USING" not in step
                       and not step.split()[1].startswith(("sqlite_", "("))]
            for table_name in dict.fromkeys(scanned):
                try:
                    rows = db.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
                except sqlite3.Error:
                    continue
                print(f"| {counts[text[:140]]} | {table_name} | {rows} | `{sql[:110]}` |")


def blocks(args) -> None:
    """The older series: how the cost grows with the table of blocks when rows for claims that do not exist are
    added **directly** to a copy of the store (the only SQL this script writes itself). Such rows reach neither
    the blocked originals nor the blocks of text versions; the series with real blocks is ``sperren``."""
    import uuid
    root = Path(args.root).resolve()
    state = Build(root).state
    rows = []
    for count in [int(value) for value in args.counts.split(",")]:
        copy = root.parent / f"{root.name}.sperren-{count}"
        marker = copy.parent / f"{copy.name}.state.json"
        shutil.rmtree(copy, ignore_errors=True)
        shutil.copytree(root, copy)
        marker.write_text(json.dumps(state))
        try:
            path = cli_common.context(str(copy), LIBRARY).directory / "wissen.sqlite3"
            with closing(_connect(path)) as db:
                db.executemany("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor, uid) VALUES "
                               "('claim', ?, 'blocked', 'privacy', '2026-11-28T00:00:00+00:00', 'messung', ?)",
                               [(10_000_000 + number, str(uuid.uuid4())) for number in range(count)])
                db.commit()
            found = scenarios(copy, Build(copy))
            for name in chosen(found, args):
                rows.append(measured(f"{name}, {count} Zeilen in blocks", found[name][0], repeat=args.repeat))
        finally:
            shutil.rmtree(copy, ignore_errors=True)
            marker.unlink(missing_ok=True)
    print(table(rows))
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def scaling(args) -> None:
    """How single operations grow with one parameter, on small stores built here: the number of workspaces a
    share is read across, the size of a quoted document, the number of claims of the workspace an article lives
    in, and the number of parts of a collection."""
    base = Path(args.root).resolve()
    series = args.series.split(",")
    rows = []
    if "bereiche" in series:   # one share, read in the library, with more and more other workspaces in the store
        for workspaces in (2, 5, 10, 25, 50):
            root = base / f"bereiche-{workspaces}" / "store"
            if not root.exists():
                build = Build(root, "klein", {**LEGACY_KLEIN, "workspaces": workspaces})
                build.workspaces()
                build._documents("quelle-01", SOURCE_DOCUMENTS)
                build._claims("quelle-01", SOURCE_CLAIMS, SOURCE_DOCUMENTS)
                knowledge_of(root, "quelle-01").share([1], LIBRARY, purpose="Messung", actor="jutta")
                for name in sources(build.size)[1:]:
                    knowledge_of(root, name).entries()   # a knowledge database in every workspace, as after any use
            ctx = cli_common.context(str(root), LIBRARY)
            rows.append(measured(f"shared.received(): 1 Teilung, {workspaces} Arbeitsbereiche im Speicher",
                                 lambda ctx=ctx: shared.received(ctx, authority()), repeat=args.repeat))
    if "dokument" in series:   # one document of growing size, one claim quoting it
        for kilobytes in (2, 100, 1000, 5000):
            root = base / f"dokument-{kilobytes}" / "store"
            if not root.exists():
                WorkspaceRegistry(root).create(LIBRARY, actor="jutta", purpose="Audit-Messung",
                                               protection="standard")
                sha = import_document(root, LIBRARY, 0, extra_chars=kilobytes * 1000)
                knowledge = knowledge_of(root, LIBRARY)
                made = knowledge.add_claim_with_quote("Eine Aussage zum großen Dokument.", kind="quellenaussage",
                                                      rendering="sinngemaess", actor="jutta", sha256=sha,
                                                      quote=quote(LIBRARY, 0, 3))
                knowledge.assess(made["claim"], decision="confirmed", note="geprüft", actor="anna",
                                 state=knowledge.status(made["claim"])["state"])
            knowledge = knowledge_of(root, LIBRARY)
            for name, work in (("status()", lambda k=knowledge: k.status(1)),
                               ("evidence_view()", lambda k=knowledge: k.evidence_view(1)),
                               ("verify()", lambda k=knowledge: k.verify(1, actor="jutta"))):
                rows.append(measured(f"{name} einer Aussage, Dokument {kilobytes} kB", work,
                                     repeat=1 if name == "verify()" else args.repeat, memory=True))
    if "aussagen" in series:   # one approved article; the workspace gets more and more claims it does not cite
        root = base / "aussagen" / "store"
        build = Build(root, "klein", {**LEGACY_KLEIN, "documents": 400, "claims": 2000, "workspaces": 1,
                                      "articles": 1})
        if not root.exists():
            build.workspaces()
            build._documents(LIBRARY, 400)
            build._claims(LIBRARY, 50, 400)
            build.article(0)
        for claims in (100, 250, 500, 1000, 2000):
            build._claims(LIBRARY, claims, 400)
            for name, work in (
                    ("status() einer Aussage", lambda: knowledge_of(root, LIBRARY).status(7)),
                    ("usable_claims() des Bereichs", lambda: knowledge_of(root, LIBRARY).usable_claims()),
                    ("Articles.version() eines Artikels", lambda: articles_of(root).version(slug(0))),
                    ("Articles.problems() eines Artikels", lambda: articles_of(root).problems(slug(0))),
                    ("Exporter.preflight() eines Artikels",
                     lambda: Exporter(articles_of(root)).preflight(slug(0), purpose=PURPOSE)),
                    ("Seite / (Übersicht)", page(root, "/")),
                    ("Seite /artikel/artikel-0000", page(root, "/artikel/artikel-0000"))):
                rows.append(measured(f"{name}, {claims} Aussagen im Bereich", work, repeat=args.repeat))
    if "teile" in series:      # collections of more and more parts, in a workspace of 200 claims
        root = base / "teile" / "store"
        build = Build(root, "klein", {**LEGACY_KLEIN, "documents": 60, "claims": 200, "workspaces": 1,
                                      "articles": 40})
        if not root.exists():
            build.workspaces()
            build._documents(LIBRARY, 60)
            build._claims(LIBRARY, 200, 60)
            build.articles()
        out = base / "teile" / f"exporte-{int(time.time())}"
        for parts in (5, 10, 20, 40):
            name = f"teile-{parts}"

            def collections():
                return Collections(articles_of(root))
            if name not in {c["slug"] for c in collections().collections()}:
                collections().create(name, title=f"{parts} Teile", kind="dossier", actor="jutta")
            if collections().version(name) is None:
                collections().save(name, build.collection_parts(0, parts), actor="jutta")
            if not collections().version(name)["approvals"]:
                rows.append(measured(f"Collections.approve(), {parts} Teile",
                                     lambda: collections().approve(name, purpose=PURPOSE, actor="anna")))
            for label, work in (
                    ("Collections.problems()", lambda: collections().problems(name, purpose=PURPOSE)),
                    ("Collections.approval()", lambda: collections().approval(name)),
                    ("Collections.preflight()", lambda: collections().preflight(name, purpose=PURPOSE)),
                    (f"Seite /sammlung/{name}", page(root, f"/sammlung/{name}"))):
                rows.append(measured(f"{label}, {parts} Teile", work, repeat=args.repeat))
            rows.append(measured(f"Collections.export(), {parts} Teile",
                                 lambda: collections().export(name, out / name, purpose=PURPOSE, actor="jutta")))
    print(table(rows))
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("--size", required=True, choices=tuple(SIZES))
    build.add_argument("--seed", type=int, help="goes into every text and every choice; kept with the data set")
    build.add_argument("--phases", default=",".join(PHASES))
    build.add_argument("--time-limit", type=float, help="stop between two items after this many seconds")
    build.add_argument("--count", action="store_true", help="count statements while building (times then include it)")
    run_ = commands.add_parser("run")
    run_.add_argument("--no-writes", action="store_true")
    profile_ = commands.add_parser("profile")
    profile_.add_argument("--lines", type=int, default=25)
    scaling_ = commands.add_parser("scaling")
    scaling_.add_argument("--series", default="bereiche,dokument,aussagen,teile")
    deletion_ = commands.add_parser("deletion")
    plans_ = commands.add_parser("plans")
    blocks_ = commands.add_parser("blocks")
    blocks_.add_argument("--counts", default="0,1000,10000")
    freeze_ = commands.add_parser("freeze")
    for command in (build, run_, profile_, scaling_, deletion_, plans_, blocks_, freeze_):
        command.add_argument("--root", required=True)
    on_copies = {name: commands.add_parser(name) for name in ("count", "time", "locks")}
    verify_, inventory_, sperren_ = (commands.add_parser(name) for name in ("verify", "inventory", "sperren"))
    sperren_.add_argument("--out", required=True)
    sperren_.add_argument("--counts", default="0,1000,10000")
    for command in (*on_copies.values(), verify_, inventory_, sperren_):
        command.add_argument("--root", required=True, action="append",
                             help="the store of a kept data set (…/ausgang/store); may be given several times")
    inventory_.add_argument("--full", action="store_true", help="ask every export, also those of collections")
    for command in (*on_copies.values(), inventory_):
        command.add_argument("--work", help="where the copies are made (default: beside the data set, arbeit/)")
    for command in on_copies.values():
        command.add_argument("--label", help="names of the data sets in the result, comma-separated")
        command.add_argument("--no-verify", action="store_true", help="do not compare the data set with its manifest")
    p4b_ = commands.add_parser("p4b")
    p4b_.add_argument("--base", required=True)
    p4b_.add_argument("--seed", type=int, required=True)
    p4b_.add_argument("--series", default="aussagen,dokumente")
    extrapolate_ = commands.add_parser("extrapolate")
    extrapolate_.add_argument("--state", required=True, action="append")
    for command in (run_, profile_, plans_, blocks_, *on_copies.values()):
        command.add_argument("--only")
        command.add_argument("--skip")
    for command in (run_, profile_, plans_, blocks_):
        command.add_argument("--variant", choices=tuple(VARIANTS))
    for command in (run_, scaling_, blocks_, *on_copies.values()):
        command.add_argument("--repeat", type=int, default=3)
    for command in (run_, scaling_, deletion_, blocks_, extrapolate_, *on_copies.values()):
        command.add_argument("--json")
    args = parser.parse_args()
    if getattr(args, "variant", None):
        VARIANTS[args.variant]()
    if args.command == "build":
        if args.size in ("mini", "klein", "mittel", "p6") and args.seed is None \
                and not (Path(args.root).resolve().parent / f"{Path(args.root).name}.state.json").exists():
            raise SystemExit("a data set with protected content is built with a seed (--seed)")
        Build(Path(args.root).resolve(), args.size, seed=args.seed, time_limit=args.time_limit).run(
            args.phases.split(","))
    else:
        {"run": run, "profile": profile, "deletion": deletion, "scaling": scaling, "plans": plans, "blocks": blocks,
         "freeze": freeze, "verify": verify, "inventory": show_inventory, "count": run_on_copies,
         "time": run_on_copies, "locks": run_on_copies, "sperren": real_blocks, "p4b": p4b,
         "extrapolate": extrapolate}[args.command](args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Measurements for the architecture and code audit after C2.3 (docs/audits/architecture-audit-after-c2-3.md).

Builds synthetic stores **through the domain modules** (import core, ``KnowledgeStore``, ``Articles``,
``Exporter``, ``Collections``) and measures, for selected operations, the run time, the number of SQLite
statements and connections, how many of the statements are connection set-up (PRAGMA) or exact repetitions of
an earlier statement with the same parameters, the statements repeated most often, how long the write lock of
the knowledge database is held, and memory. Nothing here changes product code: the instrumentation wraps
``sqlite3.connect`` and ``KnowledgeStore._transaction`` in this process only. The script's own SQL is limited
to counting rows (so that an interrupted build can go on where it stopped), to reading query plans, and, in
the ``blocks`` series only, to adding rows to the table of blocks in a throw-away copy of the store.

    uv run python scripts/audit/measure.py build --root DIR --size klein|mittel|gross [--phases a,b,…]
    uv run python scripts/audit/measure.py run     --root DIR [--only NAME,…] [--skip NAME,…] [--repeat 3]
    uv run python scripts/audit/measure.py profile --root DIR --only NAME
    uv run python scripts/audit/measure.py deletion --root DIR      # works on a copy of the store
    uv run python scripts/audit/measure.py scaling  --root DIR [--series bereiche,dokument,aussagen,teile]
    uv run python scripts/audit/measure.py plans   --root DIR --only NAME,…   # statements that read a whole table
    uv run python scripts/audit/measure.py blocks  --root DIR --only NAME,… [--counts 0,1000,10000]

``OI_AUDIT_PLAIN=1`` switches the statement counting off (times without the overhead of counting).
``--variant sha-index`` (run, profile) is a counter-experiment: one change tried in this process only, to
measure what it would bring (see ``VARIANTS``). It changes no file of the package.

A „statement“ is one call of ``execute``/``executemany``/``executescript`` on a connection or a cursor (what a
profile shows as ``sqlite3.Connection.execute``), including the PRAGMAs every new connection runs. An „exact
repetition“ is a statement whose text and parameters were already executed earlier in the same measured
operation; in an operation that writes nothing, its answer cannot have changed inside this database. Times
depend on the machine; counts do not.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import random
import re
import resource
import shutil
import sqlite3
import statistics
import sys
import time
import tracemalloc

PLAIN = os.environ.get("OI_AUDIT_PLAIN") == "1"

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


def _counting_connect(database, *args, **options):
    METER.connections += 1
    options.setdefault("factory", _Connection)
    connection = _connect(database, *args, **options)
    try:
        connection.oi_path = str(database).split("?")[0].removeprefix("file:")
        connection.oi_name = Path(connection.oi_path).name
    except AttributeError:
        pass
    return connection


if not PLAIN:
    sqlite3.connect = _counting_connect

from open_intelligence import cli_common  # noqa: E402 - after the instrumentation
from open_intelligence.acquisition.imports import import_original  # noqa: E402
from open_intelligence.core.foundation import Operation  # noqa: E402
from open_intelligence.data.scope import WorkspaceRegistry  # noqa: E402
from open_intelligence.documents import service as documents_service  # noqa: E402
from open_intelligence.documents.chunking import ChunkConfig  # noqa: E402
from open_intelligence.documents.extract import ExtractionConfig  # noqa: E402
from open_intelligence.knowledge import library, shared  # noqa: E402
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


KnowledgeStore._transaction = _timed_transaction

# -- the synthetic stores --------------------------------------------------------------------------------------------

# „gross“ has the documents, claims and workspaces of the audit brief's largest row, but the articles and
# collections of „klein“: at the measured cost per operation, 1,000 reviewed and approved articles and 100
# collections of 100 parts cannot be built through the domain modules in reasonable time (see the report).
SIZES = {
    "klein": {"documents": 100, "claims": 500, "workspaces": 3, "articles": 10, "collections": 1, "parts": 5,
              "shares_per_source": 2, "article_exports": 3, "collection_exports": 1},
    "mittel": {"documents": 1000, "claims": 5000, "workspaces": 10, "articles": 100, "collections": 10, "parts": 20,
               "shares_per_source": 4, "article_exports": 10, "collection_exports": 3},
    "gross": {"documents": 10000, "claims": 50000, "workspaces": 50, "articles": 10, "collections": 1, "parts": 5,
              "shares_per_source": 4, "article_exports": 3, "collection_exports": 1},
}
LIBRARY = "bibliothek"
PURPOSE = "Weitergabe an die Redaktion"
SOURCE_DOCUMENTS, SOURCE_CLAIMS, QUOTES_PER_DOCUMENT, PASSAGES = 5, 10, 6, 5
# The articles are written while the workspace holds only the claims they cite; the bulk of the claims follows
# (``more_claims``). The finished store is the same in either order, and it can be built in minutes, not hours.
PHASES = ("workspaces", "documents", "claims", "shares", "articles", "collections", "exports", "more_claims",
          "topics")
WORDS = ("Altersvorsorge Verwaltungskosten Standarddepot Zulage Geringverdiener Kostendeckel Anhörung Ausschuss "
         "Stellungnahme Verband Förderung Rendite Transparenz Wettbewerb Anbieter Vertrag Garantie Auszahlung "
         "Riester Reform Gesetzentwurf Bundesregierung Sachverständige Verbraucher Beratung Provision Fonds "
         "Versicherung Sparplan Eigenheim Rentenphase Kapitalmarkt Aufsicht Nachweis Meldung Frist").split()


def authority(actor: str = "jutta"):
    return cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                                 Operation.REFERENCE, Operation.DELETE})


def sources(size: dict) -> list[str]:
    return [f"quelle-{n:02d}" for n in range(1, size["workspaces"])]


def quote(workspace: str, document: int, number: int) -> str:
    return (f"Der Verband {workspace}-{document} fordert für das Produkt {number} einen Kostendeckel von "
            f"{(document * 7 + number) % 90 + 10} Promille")


def document_text(workspace: str, document: int, extra_chars: int = 0) -> str:
    """About 2,000 characters (plus ``extra_chars``): six sentences that can be quoted, and varied filler."""
    rng = random.Random(f"{workspace}-{document}")
    lines = [f"Stellungnahme {workspace}-{document} zur Reform der Altersvorsorge", ""]
    lines += [quote(workspace, document, n) + "." for n in range(QUOTES_PER_DOCUMENT)]
    filler = []
    while sum(map(len, filler)) < 1400 + extra_chars:
        filler.append(" ".join(rng.choice(WORDS) for _ in range(12)) + ".")
    return "\n".join(lines + [""] + filler) + "\n"


def sha_of(workspace: str, document: int) -> str:
    return hashlib.sha256(document_text(workspace, document).encode()).hexdigest()


def knowledge_of(root: Path, workspace: str, actor: str = "jutta") -> KnowledgeStore:
    return KnowledgeStore(cli_common.context(str(root), workspace), authority(actor))


def articles_of(root: Path, actor: str = "jutta") -> Articles:
    return Articles(knowledge_of(root, LIBRARY, actor))


def slug(number: int) -> str:
    return f"artikel-{number:04d}"


def collection_slug(number: int) -> str:
    return f"sammlung-{number:03d}"


def rows_in(root: Path, workspace: str, table: str) -> int:
    """Bookkeeping only (resuming a build): the number of rows of a table of a workspace's knowledge database."""
    path = cli_common.context(str(root), workspace).directory / "wissen.sqlite3"
    if not path.exists():
        return 0
    with closing(_connect(f"file:{path}?mode=ro", uri=True)) as db:
        return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def import_document(root: Path, workspace: str, number: int, extra_chars: int = 0):
    ctx, auth = cli_common.context(str(root), workspace), authority()
    content = document_text(workspace, number, extra_chars).encode()
    result = import_original(ctx, auth, content=content, name=f"stellungnahme-{number}.txt",
                             public_url=f"https://www.bundestag.de/resource/blob/{workspace}-{number}",
                             title=f"Stellungnahme {workspace}-{number}")
    outcome = documents_service.process(ctx, result.retrieval.retrieval_id, authority=auth,
                                        extraction=ExtractionConfig(), chunking=ChunkConfig())
    if outcome.status != "indexed":
        raise SystemExit(f"document {workspace}-{number}: {outcome}")
    return hashlib.sha256(content).hexdigest()


def add_claim(knowledge: KnowledgeStore, workspace: str, number: int, documents: int, shas: list[str]) -> int:
    document, sentence = number % documents, number // documents
    made = knowledge.add_claim_with_quote(
        f"Aussage {workspace}-{number}: Verband {document} verlangt bei Produkt {sentence} eine Kostengrenze.",
        kind="quellenaussage", rendering="sinngemaess", actor="jutta", sha256=shas[document],
        quote=quote(workspace, document, sentence))
    if made["status"] != "verified":
        raise SystemExit(f"claim {workspace}-{number}: quote {made['status']}")
    knowledge.assess(made["claim"], decision="confirmed", note="geprüft", actor="anna",
                     state=knowledge.status(made["claim"])["state"])
    return made["claim"]


class Build:
    def __init__(self, root: Path, size_name: str, size: dict | None = None):
        self.root, self.size_name, self.size = root, size_name, size or SIZES[size_name]
        self.state_file = root.parent / f"{root.name}.state.json"
        self.state = json.loads(self.state_file.read_text()) if self.state_file.exists() else {
            "size": size_name, "done": [], "shares": [], "phases": {}}
        if self.state["size"] != size_name:
            raise SystemExit(f"{root} was built as {self.state['size']}")
        self.library_documents = self.size["documents"] - SOURCE_DOCUMENTS * (self.size["workspaces"] - 1)
        self.library_claims = self.size["claims"] - SOURCE_CLAIMS * (self.size["workspaces"] - 1)
        self.first_claims = min(self.library_claims, max(50, self.size["articles"] * PASSAGES))

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(self.state, indent=1))

    def run(self, phases) -> None:
        for phase in PHASES:
            if phase not in phases or phase in self.state["done"]:
                continue
            METER.reset()
            started = time.perf_counter()
            items = getattr(self, phase)()
            seconds = time.perf_counter() - started
            self.state["phases"][phase] = {
                "items": items, "seconds": round(seconds, 2), "statements": METER.statements,
                "connections": METER.connections, "per_item_ms": round(1000 * seconds / max(items, 1), 2),
                "statements_per_item": round(METER.statements / max(items, 1), 1),
                "write_lock_seconds": round(METER.lock_held, 2)}
            self.state["done"].append(phase)
            self.save()
            print(f"{phase}: {items} in {seconds:.1f} s ({self.state['phases'][phase]['per_item_ms']} ms, "
                  f"{self.state['phases'][phase]['statements_per_item']} statements each)", flush=True)

    # each phase returns the number of things it made in this call (an interrupted phase goes on where it stopped)

    def workspaces(self) -> int:
        registry = WorkspaceRegistry(self.root)
        known = {w.label for w in registry.list()[0]} if self.root.exists() else set()
        for name in (LIBRARY, *sources(self.size)):
            if name not in known:
                registry.create(name, actor="jutta", purpose="Audit-Messung", protection="standard")
        return self.size["workspaces"]

    def _documents(self, workspace: str, count: int) -> int:
        start = len(library.originals(knowledge_of(self.root, workspace)))
        for number in range(start, count):
            import_document(self.root, workspace, number)
            if number and number % 1000 == 0:
                print(f"  {workspace}: {number} documents", flush=True)
        return max(0, count - start)

    def documents(self) -> int:
        made = self._documents(LIBRARY, self.library_documents)
        return made + sum(self._documents(workspace, SOURCE_DOCUMENTS) for workspace in sources(self.size))

    def _claims(self, workspace: str, upto: int, documents: int) -> int:
        knowledge = knowledge_of(self.root, workspace)
        shas = [sha_of(workspace, n) for n in range(documents)]
        start = rows_in(self.root, workspace, "claims")
        for number in range(start, upto):
            add_claim(knowledge, workspace, number, documents, shas)
            if number and number % 2500 == 0:
                print(f"  {workspace}: {number} claims", flush=True)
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
            records = knowledge.share(list(range(1, self.size["shares_per_source"] + 1)), LIBRARY,
                                      purpose="gemeinsame Bibliothek", actor="jutta")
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

    def article(self, number: int) -> None:
        writer, reviewer, name = articles_of(self.root, "jutta"), articles_of(self.root, "anna"), slug(number)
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
        for number in range(start, self.size["articles"]):
            self.article(number)
            if number and number % 25 == 0:
                print(f"  {number} articles", flush=True)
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
            if number >= rows_in(self.root, LIBRARY, "collections"):
                collections.create(name, title=f"Sammlung {number}", kind="buch" if number % 2 else "dossier",
                                   actor="jutta")
            if collections.version(name) is None:
                collections.save(name, self.collection_parts(number), actor="jutta")
            collections.approve(name, purpose=PURPOSE, actor="anna")
            print(f"  collection {number} approved", flush=True)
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


# -- measuring -------------------------------------------------------------------------------------------------------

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


def page(root: Path, path: str):
    """A GET of a page of the Redaktion of the library; only the page itself is counted, not the login."""
    from starlette.testclient import TestClient
    from open_intelligence.redaktion.app import Config, create_app
    token, base = "t" * 43, "http://127.0.0.1:8123"

    def get():
        client = TestClient(create_app(Config(str(root), LIBRARY, "jutta", token)), base_url=base,
                            follow_redirects=False)
        client.get(f"/?token={token}")
        METER.reset()
        response = client.get(path)
        if response.status_code != 200:
            raise SystemExit(f"{path}: {response.status_code} {response.text[:300]}")
    return get


def scenarios(root: Path, build: Build) -> dict:
    """name -> (callable, note). Reading scenarios first; the writing ones add versions and exports."""
    size, state = build.size, build.state
    library_ctx = cli_common.context(str(root), LIBRARY)
    out = root.parent / f"{root.name}.messung-{int(time.time())}"
    own, shared_article = slug(1), slug(0)       # article 0 cites a share in its first passage, article 1 does not
    first_share = state["shares"][0] if state["shares"] else None
    shas = [sha_of(LIBRARY, n) for n in range(2)]

    def knowledge():
        return knowledge_of(root, LIBRARY)

    def articles():
        return articles_of(root)

    def collections():
        return Collections(articles_of(root))

    def new_collection_version():
        name, parts = collection_slug(0), build.collection_parts(0)
        latest = collections().version(name)
        # the same parts in reverse order (and back again at the next call): a new version that can be approved
        wanted = parts[::-1] if [p["slug"] for p in latest["parts"]] == [p[0] for p in parts] else parts
        collections().save(name, wanted, actor="jutta")

    return {
        # knowledge
        "Aussage: status() einer Aussage": (lambda: knowledge().status(7), ""),
        "Aussage: evidence_view() einer Aussage": (lambda: knowledge().evidence_view(7), ""),
        "Aussagen: claims() des Bereichs": (lambda: knowledge().claims(), ""),
        "Aussagen: usable_claims() des Bereichs": (lambda: knowledge().usable_claims(), ""),
        "Aussagenindex neu aufbauen": (lambda: knowledge().rebuild_claim_index(), ""),
        "Themen: entries()": (lambda: knowledge().entries(), ""),
        # documents
        "Bibliothek: library.originals()": (lambda: library.originals(knowledge()), ""),
        "Volltextsuche im Bereich (library.search)": (lambda: library.search(knowledge(), "Kostendeckel"), ""),
        "Sperren des Bereichs: ctx.blocked_originals()": (lambda: library_ctx.blocked_originals(), ""),
        "Weitergabeprüfung eines Originals (_passable)": (
            lambda: Exporter(articles())._passable(sha_of(LIBRARY, 3)), ""),
        # shares
        "Geteiltes Wissen: shared.received()": (lambda: shared.received(library_ctx, authority()),
                                               f"{len(state['shares'])} Teilungen aus {size['workspaces'] - 1} "
                                               "Bereichen"),
        "Teilung: shared.standing() für eine": (lambda: shared.standing(library_ctx, authority(), [first_share]), ""),
        # articles
        "Artikel: articles() (Liste)": (lambda: articles().articles(), f"{size['articles']} Artikel"),
        "Artikel: version() eines Artikels": (lambda: articles().version(own), ""),
        "Artikel: problems() ohne Teilung": (lambda: articles().problems(own), "5 Passagen, 5 Aussagen"),
        "Artikel: problems() mit Teilung": (lambda: articles().problems(shared_article), "1 Passage zitiert Teilung"),
        "Artikel: approval()": (lambda: articles().approval(own), ""),
        "Artikel: Exportvorprüfung (preflight)": (lambda: Exporter(articles()).preflight(own, purpose=PURPOSE), ""),
        "Artikel: Exportvorprüfung mit Teilung": (
            lambda: Exporter(articles()).preflight(shared_article, purpose=PURPOSE), ""),
        "Exporte: Exporter.exports() (alle)": (lambda: Exporter(articles()).exports(), ""),
        # collections
        "Sammlungen: collections() (Übersicht)": (lambda: collections().collections(),
                                                  f"{size['collections']} Sammlungen je {size['parts']} Teile"),
        "Sammlung: problems()": (lambda: collections().problems(collection_slug(0), purpose=PURPOSE),
                                 f"{size['parts']} Teile"),
        "Sammlung: approval()": (lambda: collections().approval(collection_slug(0)), ""),
        "Sammlung: Exportvorprüfung (preflight)": (
            lambda: collections().preflight(collection_slug(0), purpose=PURPOSE), ""),
        "Sammlungsexporte: Collections.exports()": (lambda: collections().exports(), ""),
        # Redaktion pages
        "Seite / (Übersicht)": (page(root, "/"), ""),
        "Seite /quellen": (page(root, "/quellen"), ""),
        "Seite /aussage/7": (page(root, "/aussage/7"), ""),
        "Seite /pruefungen": (page(root, "/pruefungen"), ""),
        "Seite /themen": (page(root, "/themen"), ""),
        "Seite /geteilt": (page(root, "/geteilt"), ""),
        "Seite /artikel (Liste)": (page(root, "/artikel"), ""),
        f"Seite /artikel/{own}": (page(root, f"/artikel/{own}"), ""),
        f"Seite /artikel/{shared_article}": (page(root, f"/artikel/{shared_article}"), ""),
        "Seite /sammlungen": (page(root, "/sammlungen"), ""),
        f"Seite /sammlung/{collection_slug(0)}": (page(root, f"/sammlung/{collection_slug(0)}"), ""),
        "Seite /exporte": (page(root, "/exporte"), ""),
        "Seite /recherche?q=Kostendeckel": (page(root, "/recherche?q=Kostendeckel"), ""),
        # writing (each call adds something; run once)
        "SCHREIBEN Dokument aufnehmen und indexieren": (
            lambda: import_document(root, LIBRARY, 10_000_000 + time.time_ns() % 1_000_000), "einmal"),
        "SCHREIBEN Aussage mit Zitat anlegen und bestätigen": (
            lambda: add_claim(knowledge(), LIBRARY, 5 * 2 + 1, 2, shas), "einmal"),
        "SCHREIBEN Artikel: save() einer neuen Fassung": (
            lambda: articles().save(slug(2), build.article_body(2).replace("Eigene Darstellung",
                                                                           f"Neue Darstellung {time.time_ns()}"),
                                    actor="jutta"), "einmal"),
        "SCHREIBEN Artikel: Passage prüfen (review)": (
            lambda: articles_of(root, "anna").review(slug(3), 2, asserts_fact=True, basis="belegt", result="ok",
                                                     actor="anna"), "einmal"),
        "SCHREIBEN Artikel: Freigabe für weiteren Zweck": (
            lambda: articles_of(root, "anna").set_status(slug(4), "approved", actor="anna",
                                                         purpose=f"Messung {time.time_ns()}"), "einmal"),
        "SCHREIBEN Artikel: Export": (
            lambda: Exporter(articles()).export(own, out / f"a-{time.time_ns()}", purpose=PURPOSE, actor="jutta"),
            "einmal"),
        "SCHREIBEN Sammlung: neue Fassung speichern": (new_collection_version, "einmal"),
        "SCHREIBEN Sammlung: Freigabe (approve)": (
            lambda: collections().approve(collection_slug(0), purpose=PURPOSE, actor="anna"), "einmal"),
        "SCHREIBEN Sammlung: Export": (
            lambda: collections().export(collection_slug(0), out / f"s-{time.time_ns()}", purpose=PURPOSE,
                                         actor="jutta"), "einmal"),
        "SCHREIBEN Teilung anlegen (share)": (
            lambda: knowledge_of(root, sources(size)[0]).share([SOURCE_CLAIMS], LIBRARY, purpose="Messung",
                                                               actor="jutta"), "einmal"),
    }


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
    from open_intelligence.documents import source_text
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


def run(args) -> None:
    root = Path(args.root).resolve()
    state = json.loads((root.parent / f"{root.name}.state.json").read_text())
    build = Build(root, state["size"])
    found = scenarios(root, build)
    rows = []
    for name in chosen(found, args):
        work, note = found[name]
        writing = name.startswith("SCHREIBEN")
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
    state = json.loads((root.parent / f"{root.name}.state.json").read_text())
    found = scenarios(root, Build(root, state["size"]))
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
    state = json.loads((root.parent / f"{root.name}.state.json").read_text())
    found = scenarios(root, Build(root, state["size"]))
    counts: Counter = Counter()
    full: dict = {}
    for name in chosen(found, args):
        METER.reset()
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
    """How the cost grows with the table of blocks. The synthetic stores hold no blocks; here rows for claims
    that do not exist are added **directly** to a copy of the store (the only SQL this script writes itself),
    as blocks and deletions of other content would leave them."""
    import uuid
    root = Path(args.root).resolve()
    state = json.loads((root.parent / f"{root.name}.state.json").read_text())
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
            found = scenarios(copy, Build(copy, state["size"]))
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
                build = Build(root, "klein", {**SIZES["klein"], "workspaces": workspaces})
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
        build = Build(root, "klein", {**SIZES["klein"], "documents": 400, "claims": 2000, "workspaces": 1,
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
        build = Build(root, "klein", {**SIZES["klein"], "documents": 60, "claims": 200, "workspaces": 1,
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
    build.add_argument("--phases", default=",".join(PHASES))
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
    for command in (build, run_, profile_, scaling_, deletion_, plans_, blocks_):
        command.add_argument("--root", required=True)
    for command in (run_, profile_, plans_, blocks_):
        command.add_argument("--only")
        command.add_argument("--skip")
        command.add_argument("--variant", choices=tuple(VARIANTS))
    for command in (run_, scaling_, blocks_):
        command.add_argument("--repeat", type=int, default=3)
    for command in (run_, scaling_, deletion_, blocks_):
        command.add_argument("--json")
    args = parser.parse_args()
    if getattr(args, "variant", None):
        VARIANTS[args.variant]()
    if args.command == "build":
        Build(Path(args.root).resolve(), args.size).run(args.phases.split(","))
    else:
        {"run": run, "profile": profile, "deletion": deletion, "scaling": scaling, "plans": plans,
         "blocks": blocks}[args.command](args)


if __name__ == "__main__":
    main()

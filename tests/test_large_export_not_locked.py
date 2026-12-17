"""A large export does not fail with "database is locked" (#207, Paket 3 point 1; audit finding neue-fehler-2).

The export records its manifest inside a write transaction of the knowledge database, and then, still inside it,
runs its last checks and the release, which open further connections that read. Once the transaction's pages no
longer fit SQLite's page cache, SQLite writes them out early ("cache spill") and takes the exclusive (or pending)
lock for it; from then on a new reading connection of the same call cannot begin to read: the export waited five
seconds and failed. That
happened for a manifest from about 0.82 MB (some 200 cited claims with long quotes). Now a write transaction keeps
its pages in memory until COMMIT (``PRAGMA cache_spill=OFF``), when the readers have finished.

The quick tests make the page cache tiny, so that the same happens with a small article; the heavy test builds an
article whose manifest is larger than 1 MB, with the normal cache (``test_large_export_not_locked_heavy.py``).
"""

from __future__ import annotations

import time
from contextlib import contextmanager

import pytest

from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import COLLECTION_KINDS, KnowledgeStore

from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)


@pytest.fixture
def tiny_cache(monkeypatch):
    """Every connection to a knowledge database gets a page cache of a few pages (the fault, not the code)."""
    opened = KnowledgeStore._db

    @contextmanager
    def small(self):
        with opened(self) as db:
            db.execute("PRAGMA cache_size = 4")
            yield db
    monkeypatch.setattr(KnowledgeStore, "_db", small)


def test_an_article_export_whose_transaction_outgrows_the_page_cache_is_written(setup, tmp_path, tiny_cache):
    s = setup
    review_and_approve(s)
    started = time.monotonic()
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert (tmp_path / "out" / "manifest.json").is_file()
    assert time.monotonic() - started < 5               # it did not wait for a lock


def test_a_collection_export_whose_transaction_outgrows_the_page_cache_is_written(setup, tmp_path, tiny_cache):
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title="S", kind=COLLECTION_KINDS[0], actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna", note="freigegeben")
    started = time.monotonic()
    collections.export("sammlung", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert (tmp_path / "out").is_dir()
    assert time.monotonic() - started < 5



def test_other_write_transactions_still_write_their_pages_out_early(setup, tiny_cache):
    """Only the recording of an export keeps its pages until COMMIT: any other write transaction still spills, so
    a large migration or erasure keeps its memory bounded (a reader that begins after the spill is refused)."""
    import sqlite3
    k = setup["knowledge"]

    def grown_then_read():
        with k._transaction() as db:
            db.execute("CREATE TABLE spill_probe (x)")
            db.executemany("INSERT INTO spill_probe VALUES (?)", [("x" * 3000,)] * 200)
            reader = sqlite3.connect(k.path, timeout=0.2, isolation_level=None)
            try:
                reader.execute("SELECT count(*) FROM sqlite_master").fetchone()
                return "read"
            except sqlite3.OperationalError:
                return "refused"
            finally:
                reader.close()
                db.execute("DROP TABLE spill_probe")

    assert grown_then_read() == "refused"
    with k.pages_kept_until_commit():
        assert grown_then_read() == "read"

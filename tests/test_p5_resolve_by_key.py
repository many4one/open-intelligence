"""Paket 5 (wert-listen-3): looking a retrieval up by its id uses the key of ``retrievals``, not a pass over the
whole table.

``OriginalStore.resolve`` is called for every capture of every document by ``documents status``, ``rebuild``, the
source search and every single-original page (through ``ScopeContext.find_original``). With ``retrieval_id LIKE ?``
SQLite cannot use the primary key (LIKE ignores case, the key compares bytes), so every lookup read every retrieval
of the partition, and a store that does not hold the id read them a second time (the question for unclassified
rows). The tests take down the statements ``resolve`` really sends (``k3a_plans.recording``) and the steps SQLite
takes (``k3a_plans.counting``), and check that the answers stay those of today: found, not found, ambiguous,
unclassified, invalid.
"""

from __future__ import annotations

import sqlite3

import pytest

from k3a_plans import counting, recording
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.sources import PUBLIC_PROVIDERS, RULES
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore, StoreError

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.REFERENCE}), "test")


def _store(directory) -> OriginalStore:
    return OriginalStore(directory, scope="public", rules=RULES, public_providers=PUBLIC_PROVIDERS)


def _fill(store: OriginalStore, first: int, count: int) -> list[str]:
    ids = []
    for number in range(first, first + count):
        record = OriginalRecord(f"synthetic original {number}".encode(), "sec", "filing-document", f"doc-{number}.xml",
                                f"https://example.test/{number}", f"https://example.test/{number}",
                                "2026-10-26T10:00:00+00:00", None, 200, {})
        ids.append(store.put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval.retrieval_id)
    return ids


@pytest.fixture
def filled(tmp_path):
    store = _store(tmp_path / "store")
    return store, _fill(store, 0, 40)


def _passes(log):
    return [(statement.sql, line) for statement in log if statement.reads("retrievals")
            for table, line in statement.full_passes() if table == "retrievals"]


@pytest.mark.parametrize("length", [32, 8, 6])
def test_p5_resolve_by_a_full_id_searches_the_key(filled, monkeypatch, length):
    """A full id and a prefix of it (as the command line takes one) both search the key."""
    store, ids = filled
    with recording(monkeypatch, store.directory) as log:
        found = store.resolve(ids[17][:length], authority=AUTHORITY)
    assert found.retrieval_id == ids[17]
    assert [s for s in log if s.reads("retrievals")], "resolve read no retrievals"
    assert _passes(log) == [], f"resolve goes through every retrieval: {_passes(log)}"


@pytest.mark.parametrize("missing", ["0" * 32, "0" * 8])
def test_p5_resolve_of_an_id_this_store_does_not_hold_searches_the_key_twice(filled, monkeypatch, missing):
    """The answer ``not_found`` asks two questions (this partition, then unclassified rows); neither reads all."""
    store, _ = filled
    with recording(monkeypatch, store.directory) as log:
        with pytest.raises(StoreError) as error:
            store.resolve(missing, authority=AUTHORITY)
    assert error.value.code == "not_found"
    assert len([s for s in log if s.reads("retrievals")]) == 2
    assert _passes(log) == [], f"resolve goes through every retrieval: {_passes(log)}"


def _fixed_ids(monkeypatch):
    """Retrieval ids (and temporary file names) from a counter instead of ``uuid4``: the same ids at every run. The
    steps of a prefix lookup depend on whether a row follows the one found (SQLite reads it to see that it no longer
    matches); with random ids the id looked up was sometimes the last of the first twenty and then no longer."""
    import hashlib
    import types
    import uuid
    from open_intelligence.data import original_store
    counter = iter(range(10 ** 6))
    fixed = types.SimpleNamespace(uuid4=lambda: uuid.UUID(hashlib.sha256(f"p5-{next(counter)}".encode())
                                                          .hexdigest()[:32]))
    monkeypatch.setattr(original_store, "uuid", fixed)


def test_p5_the_effort_of_resolve_does_not_grow_with_the_retrievals(tmp_path, monkeypatch):
    _fixed_ids(monkeypatch)
    store = _store(tmp_path / "store")
    ids = _fill(store, 0, 20)
    # the id looked up has a row after it before and after the 300 more: the lookups compare like with like
    assert sorted(ids).index(ids[5]) < len(ids) - 1

    def effort(retrieval_id):
        with counting(monkeypatch, store.directory, only="index.sqlite3") as steps:
            try:
                store.resolve(retrieval_id, authority=AUTHORITY)
            except StoreError:
                pass
        return sum(steps.values())
    before = (effort(ids[5]), effort("0" * 32), effort(ids[5][:8]), effort("0" * 8))
    _fill(store, 20, 300)
    after = (effort(ids[5]), effort("0" * 32), effort(ids[5][:8]), effort("0" * 8))
    assert after == before, f"steps (found, not found) before {before}, after 300 more retrievals {after}"


def test_p5_the_answers_of_resolve_stay_those_of_today(filled):
    """Same rows as ``LIKE prefix%`` for full ids, prefixes of 6 to 31 characters, ambiguous, missing, upper case,
    invalid, and an unclassified row stored before scopes existed."""
    store, ids = filled
    # A legacy row, as an upgrade from schema 1 leaves it: the id of ids[0] with another first character (with the
    # same one it would be ids[0] itself and could not be stored a second time).
    legacy = ("f" if ids[0][0] != "f" else "e") + ids[0][1:]
    with sqlite3.connect(store.index) as db:
        db.execute("INSERT INTO retrievals SELECT ?, sha256, provider, record_kind, "
                   "record_id, source_url, final_url, retrieved_at, stored_at, content_type, http_status, "
                   "restrictions, metadata, actor, purpose, 'unclassified' FROM retrievals WHERE retrieval_id = ?",
                   (legacy, ids[0]))

    def like(prefix):
        with sqlite3.connect(store.index) as db:
            rows = db.execute("SELECT retrieval_id FROM retrievals WHERE scope = ? AND retrieval_id LIKE ? LIMIT 2",
                              (store.scope, prefix + "%")).fetchall()
            unclassified = db.execute("SELECT 1 FROM retrievals WHERE scope = 'unclassified' AND retrieval_id LIKE ? "
                                      "LIMIT 1", (prefix + "%",)).fetchone()
        if not rows:
            return "unclassified" if unclassified else "not_found"
        return "ambiguous_id" if len(rows) > 1 else rows[0][0]

    def answer(prefix):
        try:
            return store.resolve(prefix, authority=AUTHORITY).retrieval_id
        except StoreError as error:
            return error.code

    prefixes = {legacy, legacy[:10], "0" * 32, "abcdef"}
    for retrieval_id in ids:
        prefixes.update(retrieval_id[:length] for length in (6, 7, 12, 31, 32))
    prefixes.update(a[:n] for a in ids for b in ids if a != b for n in range(6, 32) if a[:n] == b[:n])  # ambiguous
    for prefix in sorted(prefixes):
        assert answer(prefix) == like(prefix), prefix
    assert answer(legacy) == "unclassified"
    assert answer(ids[3].upper()) == "invalid_id"  # the check before any statement is unchanged
    assert answer(ids[3][:5]) == "invalid_id"
    assert answer(ids[3] + "*") == "invalid_id"

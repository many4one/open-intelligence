"""Real SQLite boundaries, independent interpreters and fixed LEI integration."""

from dataclasses import replace
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from open_intelligence.core.foundation import (
    ExecutionContext, Grant, Operation, SourceIdentity, SourceRestrictions,
    SourceVersion, TestAuthorization, digest,
)
from open_intelligence.data.local_sources import CapturedSource, COMPONENT as PROCESSOR
from open_intelligence.data import persistence as storage
from open_intelligence.runtime.definition import PolicySnapshot

NOW = 1792785000
ORIGINAL = b"bounded captured original\n" * 1800
PURPOSE = "local storage boundary test"
VERSION = SourceVersion(SourceIdentity("test-original"), digest(ORIGINAL), len(ORIGINAL))
RESTRICTIONS = SourceRestrictions(PURPOSE, frozenset(Operation))
CAPTURE_CONTEXT = ExecutionContext(PROCESSOR, "run-original/acquire/attempt-1", PURPOSE,
                                   (("representation", "original-bytes"),))
CONTEXT = ExecutionContext(storage.COMPONENT, "storage-operation-1", PURPOSE, storage.CONFIGURATION)


def policy(version=VERSION):
    return PolicySnapshot(TestAuthorization("local-operator", "explicit test grant", PURPOSE,
        frozenset(Grant(storage.COMPONENT, op, version) for op in
                  (Operation.READ, Operation.PERSIST, Operation.DELETE))), (RESTRICTIONS,), True, True)


def candidate(data=ORIGINAL):
    version = SourceVersion(VERSION.source, digest(data), len(data))
    return dict(captured=CapturedSource(version, data, "/historical/source"),
        capture_context=CAPTURE_CONTEXT, captured_at=NOW, restrictions=RESTRICTIONS,
        provenance={"producing_run": "run-original", "acquisition": "controlled offline fixture"},
        limitations=("integrity is not authenticity or truth",), context=CONTEXT, policy=policy(version))


def put(store, identity="operation-1", **changes):
    return store.put(identity, **(candidate() | changes))


def get(store, identity="operation-1", version=VERSION, **changes):
    return store.get(identity, version, **({"context": CONTEXT, "policy": policy(version)} | changes))


def status(store):
    return store.status("operation-1", VERSION, context=CONTEXT, policy=policy())


@pytest.fixture
def store(tmp_path):
    return storage.LocalOriginalStore(tmp_path / "store", clock=lambda: NOW)


def assert_code(code, function, *args, **kwargs):
    with pytest.raises(storage.StorageFailure) as error:
        function(*args, **kwargs)
    assert error.value.code == code


def worker(mode, directory, boundary="none"):
    """Each invocation starts a fresh Python interpreter and SQLite connection."""
    s = storage.LocalOriginalStore(Path(directory), clock=lambda: NOW)
    if mode == "write":
        def interrupt(name):
            if name == boundary:
                os._exit(73)  # No Python cleanup, rollback or finalizers.
        storage._boundary = interrupt
        put(s)
        print("committed")
    elif mode == "read":
        state = status(s)
        if state == "committed":
            record = get(s)
            assert record.captured.original == ORIGINAL
            assert record.metadata["capture_context"]["operation_id"] == CAPTURE_CONTEXT.operation_id
        print(state)
    elif mode == "deny":
        assert_code("denied", get, s, policy=None)
        print("denied")


def invoke(mode, directory, boundary="none"):
    return subprocess.run([sys.executable, str(Path(__file__).resolve()), mode, str(directory), boundary],
                          capture_output=True, text=True, timeout=20)


def test_true_process_write_restart_read_and_denial(tmp_path):
    directory = tmp_path / "store"
    for mode, output in (("write", "committed"), ("read", "committed"), ("deny", "denied")):
        process = invoke(mode, directory)
        assert process.returncode == 0, process.stderr
        assert process.stdout.strip() == output


@pytest.mark.parametrize("boundary,expected", [
    ("before_intent_commit", "missing"), ("intent_committed", "incomplete"),
    ("original_chunk", "incomplete"), ("before_reference", "incomplete"),
    ("before_commit", "incomplete"), ("after_commit", "committed"),
])
def test_abrupt_process_interruption_and_real_journal_recovery(tmp_path, boundary, expected):
    directory = tmp_path / "store"
    interrupted = invoke("write", directory, boundary)
    assert interrupted.returncode == 73, interrupted.stderr
    if boundary in {"original_chunk", "before_reference", "before_commit"}:
        assert (directory / "originals.sqlite3-journal").is_file()
    restarted = invoke("read", directory)
    assert restarted.returncode == 0, restarted.stderr
    assert restarted.stdout.strip() == expected
    retried = invoke("write", directory)
    assert retried.returncode == 0, retried.stderr
    assert invoke("read", directory).stdout.strip() == "committed"
    with sqlite3.connect(directory / "originals.sqlite3") as db:
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM operations").fetchone() == (1,)


def test_interrupted_schema_can_be_initialized_by_next_authorized_write(tmp_path):
    directory = tmp_path / "store"
    assert invoke("write", directory, "before_schema_commit").returncode == 73
    assert invoke("write", directory).returncode == 0
    assert invoke("read", directory).stdout.strip() == "committed"


@pytest.mark.parametrize("boundary", ["intent_committed", "original_chunk", "before_reference", "before_commit", "after_commit"])
def test_existing_commit_survives_interrupted_later_write(tmp_path, boundary):
    directory = tmp_path / "store"
    s = storage.LocalOriginalStore(directory, clock=lambda: NOW)
    prior = candidate(b"a distinct prior original")
    s.put("prior-operation", **prior)
    assert invoke("write", directory, boundary).returncode == 73
    assert get(s, "prior-operation", prior["captured"].version).captured.original == prior["captured"].original


def test_lost_acknowledgement_is_uncertain_then_reconciles(store, monkeypatch):
    def lose_ack(name):
        if name == "after_commit":
            raise OSError("simulated lost acknowledgement")
    monkeypatch.setattr(storage, "_boundary", lose_ack)
    assert_code("commit_uncertain", put, store)
    assert status(store) == "committed"
    monkeypatch.setattr(storage, "_boundary", lambda _: None)
    put(store)
    assert get(store).captured.original == ORIGINAL


def test_actual_sqlite_commit_lock_failure_is_uncertain_then_incomplete(store, monkeypatch):
    prior = candidate(b"prior small original")
    store.put("prior", **prior)
    open_store = store._open
    @contextmanager
    def no_early_spill(**kwargs):
        with open_store(**kwargs) as db:
            # Keep this small transaction dirty until COMMIT so the injected
            # reader blocks publication itself, rather than an earlier spill.
            db.execute("PRAGMA cache_spill=OFF")
            yield db
    monkeypatch.setattr(store, "_open", no_early_spill)
    reader = sqlite3.connect(store.path, isolation_level=None)
    def lock_publication(name):
        if name == "before_commit":
            reader.execute("BEGIN")
            reader.execute("SELECT count(*) FROM operations").fetchone()
    monkeypatch.setattr(storage, "_boundary", lock_publication)
    try:
        assert_code("commit_uncertain", store.put, "operation-1", **candidate(b"new small original"))
    finally:
        reader.close()
    version = candidate(b"new small original")["captured"].version
    assert store.status("operation-1", version, context=CONTEXT, policy=policy(version)) == "incomplete"
    assert get(store, "prior", prior["captured"].version).captured.original == prior["captured"].original


@pytest.mark.parametrize("kind", ["mutated", "truncated", "wrong_key", "missing"])
def test_corrupt_or_missing_committed_original_fails_closed(store, kind):
    put(store)
    with sqlite3.connect(store.path) as db:
        if kind == "missing":
            db.execute("DELETE FROM originals")
        elif kind == "wrong_key":
            db.execute("UPDATE originals SET version_key='another-version'")
        else:
            content = b"X" + ORIGINAL[1:] if kind == "mutated" else ORIGINAL[:-1]
            db.execute("UPDATE originals SET content=?", (content,))
    assert_code("missing_original" if kind == "missing" else "corrupt_original", get, store)
    assert_code("missing_original" if kind == "missing" else "corrupt_original", put, store)


def test_wrong_requested_version_never_substitutes(store):
    put(store)
    changed = replace(VERSION, source=SourceIdentity("another-source"))
    assert_code("conflict", get, store, version=changed)


@pytest.mark.parametrize("change", ["bytes", "provenance", "operation_context"])
def test_immutable_operation_collision_and_logical_deduplication(store, change):
    put(store)
    put(store)
    put(store, "second-capture")
    values = candidate()
    if change == "bytes":
        values = candidate(b"different bytes")
    elif change == "provenance":
        values["provenance"] = {"producing_run": "a-different-run"}
    else:
        values["capture_context"] = replace(CAPTURE_CONTEXT, operation_id="different-acquisition")
    assert_code("conflict", store.put, "operation-1", **values)
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (1,)
        assert db.execute("SELECT count(*) FROM operations").fetchone() == (2,)


@pytest.mark.parametrize("kind", ["none", "empty_grants", "purpose", "component", "restrictions", "disclosure", "retention"])
def test_current_authority_and_restrictions_not_stored_grants(store, kind):
    put(store)
    p, c = policy(), CONTEXT
    if kind == "none":
        p = None
    elif kind == "empty_grants":
        p = replace(p, authorization=replace(p.authorization, grants=frozenset()))
    elif kind == "purpose":
        c = replace(c, purpose="different-purpose")
    elif kind == "component":
        c = replace(c, component=PROCESSOR)
    elif kind == "restrictions":
        p = replace(p, restrictions=(replace(RESTRICTIONS, allowed_operations=frozenset()),))
    elif kind == "disclosure":
        p = replace(p, present_locally=False)
    else:
        p = replace(p, retain_provenance=False)
    assert_code("denied", get, store, context=c, policy=p)
    record = get(store)
    assert "grants" not in json.dumps(record.metadata)
    assert record.metadata["authorization_ref"]["authorization_ref"]


def test_denied_operations_do_not_even_create_storage(tmp_path):
    s = storage.LocalOriginalStore(tmp_path / "never-created")
    assert_code("denied", put, s, policy=None)
    assert_code("denied", get, s, policy=None)
    assert_code("denied", s.delete, "operation-1", VERSION, context=CONTEXT, policy=None)
    assert not s.directory.exists()


@pytest.mark.parametrize("operation", [Operation.PERSIST, Operation.DELETE])
def test_read_permission_does_not_grant_storage_mutations(store, operation):
    put(store)
    p = policy()
    p = replace(p, authorization=replace(p.authorization,
        grants=frozenset(g for g in p.authorization.grants if g.operation != operation)))
    if operation == Operation.PERSIST:
        assert_code("denied", put, store, "denied-write", policy=p)
    else:
        assert_code("denied", store.delete, "operation-1", VERSION, context=CONTEXT, policy=p)
    assert get(store).captured.original == ORIGINAL


def test_capture_integrity_checked_before_any_persistent_copy(store):
    bad = replace(candidate()["captured"], original=b"changed bytes with stale version")
    assert_code("invalid_capture", put, store, captured=bad)
    assert not store.directory.exists()


def test_default_reservation_limit_and_maximum_original(store):
    values = candidate(b"x" * storage.MAX_ORIGINAL)
    completed = 0
    while True:
        try:
            store.put(f"capture-{completed}", **values)
        except storage.StorageFailure as error:
            assert error.code == "limit"
            break
        completed += 1
    assert 1 < completed < storage.MAX_OPERATIONS
    version = values["captured"].version
    assert get(store, "capture-0", version).captured.original == values["captured"].original
    with sqlite3.connect(store.path) as db:
        used = db.execute("SELECT sum(reserved) FROM operations").fetchone()[0]
        assert used <= storage.MAX_RESERVED < used + version.byte_length
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (1,)
    assert store.path.stat().st_size <= storage.MAX_PAGES * 4096


def test_default_operation_count_limit(store):
    values = candidate(b"small")
    for ordinal in range(storage.MAX_OPERATIONS):
        store.put(f"capture-{ordinal}", **values)
    assert_code("limit", store.put, "one-too-many", **values)


def test_real_writer_lock_is_explicitly_busy(store):
    put(store)
    with sqlite3.connect(store.path) as db:
        db.execute("BEGIN IMMEDIATE")
        assert_code("busy", put, store, "competing-write")
    assert get(store).captured.original == ORIGINAL


def test_unreadable_sqlite_structure_is_not_an_empty_success(store):
    put(store)
    store.path.write_bytes(b"damaged SQLite file")
    assert_code("corrupt", get, store)


def test_stored_restrictions_cannot_be_broadened_by_current_policy(store):
    narrower = replace(RESTRICTIONS, allowed_operations=frozenset({Operation.PERSIST}))
    put(store, restrictions=narrower)
    assert_code("denied", get, store)


@pytest.mark.parametrize("limit", ["original", "metadata", "operations", "reserved"])
def test_explicit_limits_apply_across_connections_and_intents(store, monkeypatch, limit):
    if limit == "original":
        assert_code("limit", store.put, "large", **candidate(b"x" * (storage.MAX_ORIGINAL + 1)))
    elif limit == "metadata":
        assert_code("limit", put, store, provenance={"large": "x" * storage.MAX_METADATA})
    else:
        put(store)
        if limit == "operations":
            monkeypatch.setattr(storage, "MAX_OPERATIONS", 1)
        else:
            monkeypatch.setattr(storage, "MAX_RESERVED", 1)
        assert_code("limit", put, store, "second")
        assert get(store).captured.original == ORIGINAL


def test_incomplete_intent_reserves_space_until_authorized_cleanup(store, monkeypatch):
    def fail(name):
        if name == "intent_committed":
            raise OSError("interruption")
    monkeypatch.setattr(storage, "_boundary", fail)
    assert_code("io_failure", put, store)
    assert status(store) == "incomplete"
    monkeypatch.setattr(storage, "MAX_OPERATIONS", 1)
    assert_code("limit", put, store, "second")
    store.delete("operation-1", VERSION, context=CONTEXT, policy=policy())
    assert status(store) == "missing"


def test_actual_sqlite_full_rolls_back_publication_and_preserves_prior_commit(store, monkeypatch):
    put(store, "prior")
    with sqlite3.connect(store.path) as db:
        pages = db.execute("PRAGMA page_count").fetchone()[0]
    monkeypatch.setattr(storage, "MAX_PAGES", pages + 3)
    values = candidate(b"Y" * storage.MAX_ORIGINAL)
    version = values["captured"].version
    assert_code("disk_full", store.put, "full", **values)
    assert get(store, "prior").captured.original == ORIGINAL
    assert store.status("full", version, context=CONTEXT, policy=policy(version)) == "incomplete"


@pytest.mark.parametrize("boundary", ["original_chunk", "before_reference", "before_commit"])
def test_io_write_failure_does_not_publish(store, monkeypatch, boundary):
    def failure(name):
        if name == boundary:
            raise OSError(28, "simulated ENOSPC")
    monkeypatch.setattr(storage, "_boundary", failure)
    assert_code("disk_full", put, store)
    assert status(store) == "incomplete"
    assert_code("incomplete", get, store)


def test_expiry_and_explicit_reference_aware_cleanup(store):
    put(store)
    put(store, "second")
    expired = storage.LocalOriginalStore(store.directory, clock=lambda: NOW + storage.RETENTION_SECONDS)
    assert_code("expired", get, expired)
    expired.delete("operation-1", VERSION, context=CONTEXT, policy=policy())
    assert get(store, "second").captured.original == ORIGINAL
    expired.delete("second", VERSION, context=CONTEXT, policy=policy())
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT count(*) FROM originals").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM operations").fetchone() == (0,)


def test_retention_revocation_still_allows_explicitly_authorized_cleanup(store):
    put(store)
    revoked_retention = replace(policy(), retain_provenance=False, present_locally=False)
    assert_code("denied", get, store, policy=revoked_retention)
    store.delete("operation-1", VERSION, context=CONTEXT, policy=revoked_retention)
    assert status(store) == "missing"


def test_unsupported_format_and_damaged_metadata_fail_closed(store):
    put(store)
    with sqlite3.connect(store.path) as db:
        db.execute("PRAGMA user_version=999")
    assert_code("unsupported_format", get, store)
    with sqlite3.connect(store.path) as db:
        db.execute("PRAGMA user_version=1")
        db.execute("UPDATE operations SET metadata=x'7b7d'")
    assert_code("corrupt_metadata", get, store)


def test_unsupported_journal_is_refused_without_changing_it(store):
    put(store)
    with sqlite3.connect(store.path) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    assert_code("unsupported_journal", get, store)
    with sqlite3.connect(store.path) as db:
        assert db.execute("PRAGMA journal_mode").fetchone() == ("wal",)


def test_genuine_cli_write_process_then_independent_read_and_denial(tmp_path):
    from open_intelligence.runtime import lei_profile as lei
    from open_intelligence.data import lei_cdf as xml
    args = ["--actor", "local-test-operator", "--store", str(tmp_path / "lei"),
            "--storage-operation", "gleif-capture-1"]
    def cli(command, *extra):
        return subprocess.run([sys.executable, "-m", "open_intelligence", command, *args, *extra],
                              capture_output=True, text=True, timeout=30)
    written = cli("persist-lei")
    assert written.returncode == 0, written.stderr
    assert cli("persist-lei").stdout.startswith("committed (existing")
    read = cli("read-stored-lei", "--json")
    assert read.returncode == 0, read.stderr
    result = json.loads(read.stdout)
    assert result["fulfilled"] and result["outcome"] == "SUCCESS"
    assert len([a for a in result["artifacts"] if "/admit/" in a["identity"]]) == 6
    assert result["definition"]["prior_run"]
    assert "historical Run not reconstructed" in result["definition"]["change_reason"]
    assert result["usage"]["input_bytes"] == lei.VERSION.byte_length
    assert result["usage"]["network_calls"] == result["usage"]["model_calls"] == 0
    denied = cli("read-stored-lei", "--deny-storage-read")
    assert denied.returncode == 2 and denied.stderr.strip() == "Storage refused: denied"
    assert not denied.stdout
    with sqlite3.connect(tmp_path / "lei" / "originals.sqlite3") as db:
        original = db.execute("SELECT content FROM originals").fetchone()[0]
        assert original == (xml.ASSETS / "GoldenCopy_lei.xml").read_bytes()
        metadata = json.loads(db.execute("SELECT metadata FROM operations").fetchone()[0])
        assert "publisher-response" in metadata["provenance"]["publication"] or "pasted XML" in metadata["provenance"]["publication"]
        db.execute("UPDATE originals SET content=?", (b"X" + original[1:],))
    corrupt = cli("read-stored-lei")
    assert corrupt.returncode == 2 and "corrupt_original" in corrupt.stderr
    # Packaged XML still exists; the reading path must not fall back to it.


if __name__ == "__main__":
    worker(*sys.argv[1:])

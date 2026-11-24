from hashlib import sha256
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import (
    OperatorAuthority, OriginalRecord, OriginalStore, StoreError,
)
from fixed_rules import NONE, FixedRules

PURPOSE = "open-source-research"
ALL = frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE})
PUBLIC = SourceRestrictions(PURPOSE, frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE}))
ROOT = Path(__file__).resolve().parents[1]


def authority(operations=ALL, purpose=PURPOSE):
    return OperatorAuthority("tester", purpose, frozenset(operations), "test operator")


def record(content=b"<xml>original</xml>", record_id="0000320193", **changes):
    values = dict(content=content, provider="example", record_kind="document", record_id=record_id,
                  source_url="https://files.example.org/doc", final_url="https://files.example.org/doc",
                  retrieved_at="2026-10-25T10:00:00+00:00", content_type="text/xml", http_status=200,
                  metadata={"form": "10-K"})
    values.update(changes)
    return OriginalRecord(**values)


def test_put_read_preserves_bytes_hash_and_metadata(tmp_path):
    store = OriginalStore(tmp_path / "store", rules=NONE, scope="public", public_providers={"example"})
    content = bytes(range(256)) * 4096  # 1 MiB, binary
    result = store.put(record(content), restrictions=PUBLIC, authority=authority())
    stored = result.retrieval
    assert not result.already_stored and stored.sha256 == sha256(content).hexdigest()
    assert stored.byte_length == len(content) and stored.metadata == {"form": "10-K"}
    assert stored.source_url == "https://files.example.org/doc" and stored.restrictions == PUBLIC
    retrieval, data = store.read(stored.retrieval_id[:8], authority=authority())
    assert data == content and retrieval == stored
    path = tmp_path / "store/objects" / stored.sha256[:2] / stored.sha256[2:4] / stored.sha256
    assert path.read_bytes() == content and oct(path.stat().st_mode & 0o777) == "0o600"


def test_readback_in_a_new_process_after_restart(tmp_path):
    store_dir = tmp_path / "store"
    stored = OriginalStore(store_dir, rules=NONE, scope="public", public_providers={"example"}).put(record(b"survives restart"), restrictions=PUBLIC,
                                          authority=authority()).retrieval
    code = ("import sys, hashlib\n"
            "from open_intelligence.core.foundation import Operation\n"
            "from open_intelligence.data.original_store import OriginalStore, OperatorAuthority\n"
            "class NoRules:\n    def current(self, retrieval): return None\n"
            "a = OperatorAuthority('other-process', 'open-source-research', frozenset({Operation.READ}), 'test')\n"
            "r, data = OriginalStore(sys.argv[1], rules=NoRules(), scope='public', public_providers={'example'}).read(sys.argv[2], authority=a)\n"
            "print(hashlib.sha256(data).hexdigest(), data.decode())\n")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]))
    output = subprocess.run([sys.executable, "-c", code, str(store_dir), stored.retrieval_id],
                            capture_output=True, text=True, env=env, check=True).stdout.split()
    assert output == [stored.sha256, "survives", "restart"]


def test_identical_bytes_are_stored_once_but_each_retrieval_is_traceable(tmp_path):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    first = store.put(record(b"same"), restrictions=PUBLIC, authority=authority())
    second = store.put(record(b"same", retrieved_at="2026-10-26T10:00:00+00:00"),
                       restrictions=PUBLIC, authority=authority())
    assert not first.already_stored and second.already_stored
    assert first.retrieval.retrieval_id != second.retrieval.retrieval_id
    assert [r.retrieved_at for r in store.list(authority=authority())] == [
        "2026-10-25T10:00:00+00:00", "2026-10-26T10:00:00+00:00"]
    objects = [p for p in (tmp_path / "objects").rglob("*") if p.is_file()]
    assert len(objects) == 1


def test_tampered_object_fails_read_and_verify_and_is_repaired_by_new_download(tmp_path):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    stored = store.put(record(b"genuine bytes"), restrictions=PUBLIC, authority=authority()).retrieval
    path = next(p for p in (tmp_path / "objects").rglob("*") if p.is_file())
    path.write_bytes(b"tampered bytes")
    with pytest.raises(StoreError) as error:
        store.read(stored.retrieval_id, authority=authority())
    assert error.value.code == "integrity_failed"
    assert store.verify(authority=authority()) == [(stored, "integrity_failed")]
    again = store.put(record(b"genuine bytes"), restrictions=PUBLIC, authority=authority())
    assert again.repaired and not again.already_stored
    assert store.read(stored.retrieval_id, authority=authority())[1] == b"genuine bytes"


def test_missing_object_is_reported(tmp_path):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    stored = store.put(record(b"to vanish"), restrictions=PUBLIC, authority=authority()).retrieval
    next(p for p in (tmp_path / "objects").rglob("*") if p.is_file()).unlink()
    assert store.verify(authority=authority(), retrieval_id=stored.retrieval_id)[0][1] == "missing_original"


@pytest.mark.parametrize("operations,operation", [({Operation.READ}, "put"),
                                                  ({Operation.PERSIST}, "read"),
                                                  ({Operation.READ, Operation.PERSIST}, "delete")])
def test_operator_authority_is_required(tmp_path, operations, operation):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    stored = store.put(record(), restrictions=PUBLIC, authority=authority()).retrieval
    limited = authority(operations)
    with pytest.raises(StoreError) as error:
        if operation == "put":
            store.put(record(b"new"), restrictions=PUBLIC, authority=limited)
        elif operation == "read":
            store.read(stored.retrieval_id, authority=limited)
        else:
            store.delete(stored.retrieval_id, authority=limited)
    assert error.value.code == "denied"


def test_source_restrictions_bind_purpose(tmp_path):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    no_storage = SourceRestrictions(PURPOSE, frozenset({Operation.READ}))
    with pytest.raises(StoreError) as error:
        store.put(record(), restrictions=no_storage, authority=authority())
    assert error.value.code == "restricted"
    stored = store.put(record(), restrictions=PUBLIC, authority=authority()).retrieval
    other_purpose = authority(purpose="marketing")
    with pytest.raises(StoreError) as error:
        store.read(stored.retrieval_id, authority=other_purpose)
    assert error.value.code == "restricted"


def test_stored_metadata_cannot_widen_current_restrictions(tmp_path):
    store = OriginalStore(tmp_path, rules=FixedRules({"example": PUBLIC}), scope="public", public_providers={"example"})
    stored = store.put(record(), restrictions=PUBLIC, authority=authority()).retrieval
    widened = json.dumps({"purpose": "marketing", "allowed_operations": ["delete", "persist", "read"]})
    with sqlite3.connect(tmp_path / "index.sqlite3") as db:
        db.execute("UPDATE retrievals SET restrictions=?", (widened,))
    with pytest.raises(StoreError) as error:  # stored restriction (now wrong purpose) denies
        store.read(stored.retrieval_id, authority=authority())
    assert error.value.code == "restricted"
    with pytest.raises(StoreError):  # and a marketing operator is still bound by the trusted current restriction
        store.read(stored.retrieval_id, authority=authority(purpose="marketing"))


def test_delete_removes_bytes_only_with_last_reference(tmp_path):
    store = OriginalStore(tmp_path, rules=NONE, scope="public", public_providers={"example"})
    a = store.put(record(b"shared"), restrictions=PUBLIC, authority=authority()).retrieval
    b = store.put(record(b"shared"), restrictions=PUBLIC, authority=authority()).retrieval
    assert store.delete(a.retrieval_id, authority=authority()) is False
    assert store.read(b.retrieval_id, authority=authority())[1] == b"shared"
    assert store.delete(b.retrieval_id, authority=authority()) is True
    assert not [p for p in (tmp_path / "objects").rglob("*") if p.is_file()]
    assert store.list(authority=authority()) == []


def test_limits_and_paths(tmp_path):
    store = OriginalStore(tmp_path / "s", max_bytes=10, rules=NONE, scope="public", public_providers={"example"})
    with pytest.raises(StoreError) as error:
        store.put(record(b"x" * 11), restrictions=PUBLIC, authority=authority())
    assert error.value.code == "too_large"
    # Remote identifiers never become paths.
    stored = OriginalStore(tmp_path / "t", rules=NONE, scope="public", public_providers={"example"}).put(record(b"ok", record_id="../../etc/passwd"),
                                               restrictions=PUBLIC, authority=authority()).retrieval
    assert stored.record_id == "../../etc/passwd" and not (tmp_path / "etc").exists()
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "t")
    with pytest.raises(StoreError) as error:
        OriginalStore(link, rules=NONE, scope="public", public_providers={"example"}).list(authority=authority())
    assert error.value.code == "unsupported_path"


def test_missing_store_and_bad_ids(tmp_path):
    store = OriginalStore(tmp_path / "nothing", rules=NONE, scope="public", public_providers={"example"})
    with pytest.raises(StoreError) as error:
        store.list(authority=authority())
    assert error.value.code == "missing_store"
    OriginalStore(tmp_path / "x", rules=NONE, scope="public", public_providers={"example"}).put(record(), restrictions=PUBLIC, authority=authority())
    for bad in ("", "abc", "zzzzzzzz", "../../.."):
        with pytest.raises(StoreError):
            OriginalStore(tmp_path / "x", rules=NONE, scope="public", public_providers={"example"}).resolve(bad, authority=authority())

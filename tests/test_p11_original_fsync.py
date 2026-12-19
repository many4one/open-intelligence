"""Paket 11 (#207), part C, datenschicht-1 (owner decision 5 of 19.12.2026): a new original survives a power
failure with its path. After its bytes are written and renamed into place, the folder of the file and the two
folders above it (``objects/ab/cd``, ``objects/ab``, ``objects/``) are synchronised, every time, before any metadata
names the bytes. (Text versions, the journal and workspaces follow in the cleanup package.) Synthetic data only.
"""

from __future__ import annotations

import sqlite3

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.data.original_store import OriginalRecord, OriginalStore
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.cli_common import context
from test_p11_index_removal import AUTHORITY


def record(content: bytes, name: str) -> OriginalRecord:
    return OriginalRecord(content, "sec", "document", name, f"https://example.test/{name}",
                          f"https://example.test/{name}", "2026-12-19T10:00:00+00:00", "text/plain", 200, {})


@pytest.fixture
def originals(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor="tester", purpose="open-source-research", protection="standard")
    return context(root, None).originals()


def watched(monkeypatch, originals, content: bytes):
    """The folders synchronised while ``content`` is stored, each with whether metadata named the bytes then."""
    from hashlib import sha256
    digest, synced = sha256(content).hexdigest(), []
    real = OriginalStore._fsync_dir

    def fsync_dir(path):
        named = False
        if originals.index.exists():
            db = sqlite3.connect(originals.index)
            try:
                named = db.execute("SELECT count(*) FROM retrievals WHERE sha256 = ?", (digest,)).fetchone()[0] > 0
            finally:
                db.close()
        synced.append((path, named))
        return real(path)
    monkeypatch.setattr(OriginalStore, "_fsync_dir", staticmethod(fsync_dir))
    originals.put(record(content, f"{digest[:8]}.txt"), restrictions=public_restrictions(), authority=AUTHORITY)
    return digest, synced


def test_a_new_original_synchronises_its_folder_and_the_two_above_before_its_metadata(monkeypatch, originals):
    digest, synced = watched(monkeypatch, originals, b"Ein neues Original.")
    objects = originals.objects
    expected = [objects / digest[:2] / digest[2:4], objects / digest[:2], objects]
    assert [path for path, _ in synced] == expected
    assert not any(named for _, named in synced), "metadata named the bytes before their folders were synchronised"


def test_every_level_is_synchronised_also_where_the_folders_exist(monkeypatch, originals):
    """A second original in the same folders: they exist already (perhaps made by a run that stopped before its
    synchronisation), and are synchronised again."""
    import itertools
    first = None
    for n in itertools.count():
        content = f"Original {n}".encode()
        from hashlib import sha256
        digest = sha256(content).hexdigest()
        if first is None:
            first = digest
            originals.put(record(content, "eins.txt"), restrictions=public_restrictions(), authority=AUTHORITY)
        elif digest[:4] == first[:4] or n > 200000:
            break
    if digest[:4] != first[:4]:
        pytest.skip("no second content in the same folders found")
    assert (originals.objects / digest[:2] / digest[2:4]).is_dir()
    _, synced = watched(monkeypatch, originals, content)
    assert [path for path, _ in synced] == [originals.objects / digest[:2] / digest[2:4],
                                            originals.objects / digest[:2], originals.objects]


def test_bytes_already_stored_are_not_written_again(monkeypatch, originals):
    content = b"Schon da."
    originals.put(record(content, "a.txt"), restrictions=public_restrictions(), authority=AUTHORITY)
    _, synced = watched(monkeypatch, originals, content)
    assert synced == []

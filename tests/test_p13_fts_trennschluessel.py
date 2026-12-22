"""#207 Paket 13, stage E (finding W3 of the review of the wait step; K2/ADR-080, the deletion promise).

FTS5 keeps a separator key per leaf page of a segment in ``chunks_fts_idx``: the beginning of the page's first term.
'secure-delete' removes a deleted term from the page but not that key, so a word that occurred only in a removed
original could stay in plain text in ``documents.sqlite3``. Every step of a removal now replaces such keys before it
commits (``DocumentIndex._clean_separators``).

The full-text tables of the package, and what a deletion promises of them:

- ``chunks_fts`` in ``documents.sqlite3`` of every scope (public area and workspaces): its rows go by
  ``DocumentIndex.remove_documents`` / ``remove_capture`` (originals delete, block erasure of a text version, the
  deletion journal, ``rebuild-index``). Here the leak was; the tests below fail on the state before.
- ``claims_fts`` in ``aussagenindex.sqlite3``: never thinned out; every block or deletion removes the whole file
  (``ClaimIndex.clear``) and it is built again from what is usable. No separator key of a deleted claim stays; the
  test holds that.

The index is given small pages ('pgsz' 64), so that many leaf boundaries fall on the words of the removed original
(on a real index of 100,000 documents one did by chance). Synthetic data only, no network."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cli_common import context
from open_intelligence.data import claim_index as claim_index_module
from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import Piece, document, process, root, sha, store  # noqa: F401  (root: fixture)

# In blocks of ten that alternate, so that pages keep words of the originals that stay when their first word goes (a
# page that goes empty loses its key in FTS5 itself). Within a block the words differ in their last character only,
# so a key of a removed word is that whole word; no word that stays begins as a removed one, so no key of a word
# that stays, followed by the byte of its page number, reads as a removed word.
GONE = [f"qzv{n:04d}{d}" for n in range(0, 48, 2) for d in range(10)]     # the words of the removed originals
KEPT = [f"qzv{n:04d}{d}" for n in range(1, 48, 2) for d in range(10)]     # words of the originals that stay


def small_pages(path: Path, size: int = 64) -> None:
    """Leaf pages of ``size`` bytes for every segment written from now on (FTS5's 'pgsz')."""
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")          # as every connection of the package
        table = "claims_fts" if path.name == claim_index_module.FILENAME else "chunks_fts"
        db.execute(f"INSERT INTO {table}({table}, rank) VALUES ('pgsz', ?)", (size,))
    finally:
        db.close()


def put(index: DocumentIndex, n: int, words: list[str], *, chunks: int = 4) -> None:
    per = -(-len(words) // chunks)
    pieces = [Piece(f"{n}-{i}", i, "Stellungnahme zum Kostendeckel " + " ".join(words[i * per:(i + 1) * per]))
              for i in range(chunks)]
    index.replace(sha(n), document=document(chunks), chunks=pieces,
                  capture={"retrieval_id": f"r{n}", "provider": "local-file", "record_kind": "file",
                           "record_id": f"f{n}.txt"})


def _varint(data: bytes, at: int) -> tuple[int, int]:
    value = 0
    for _ in range(8):
        byte = data[at]
        at += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, at
    return (value << 8) | data[at], at + 1


def separators(path: Path, table: str = "chunks_fts") -> list[tuple[int, bytes, bytes | None]]:
    """Every separator key of the table: (segment, key, first term of its page; None if the page is not there any
    more, as after an incremental merge took it over), read here on its own (FTS5's leaf format), not with the code
    under test."""
    db = sqlite3.connect(path)
    try:
        found = []
        for segment, key, pgno in db.execute(f"SELECT segid, term, pgno FROM {table}_idx"):
            row = db.execute(f"SELECT block FROM {table}_data WHERE id = ?",
                             ((segment << 37) + (pgno >> 1),)).fetchone()
            first = None
            if row is not None:
                block = row[0]
                leaf = int.from_bytes(block[2:4], "big")
                if leaf < len(block):
                    offset, _ = _varint(block, leaf)
                    size, start = _varint(block, offset)
                    first = block[start:start + size]
            found.append((segment, bytes(key), first))
        return found
    finally:
        db.close()


def stale(path: Path, table: str = "chunks_fts") -> list:
    """The keys of pages that are there whose first term no longer begins with them (what a removed first term
    leaves)."""
    return [(s, k, f) for s, k, f in separators(path, table) if k and f is not None and not f.startswith(k)]


def leaks(path: Path, words: list[str]) -> list[bytes]:
    """Keys that give away more of a removed word than the words still in the index do: a key that is not the
    beginning of its page's first term (or whose page is gone) and is the beginning of a word of ``words`` that no
    chunk holds any more, but of no word a chunk still holds."""
    db = sqlite3.connect(path)
    try:
        present = {w.lower() for (text,) in db.execute("SELECT text || ' ' || heading_path FROM chunks")
                   for w in re.findall(r"\w+", text)}
    finally:
        db.close()
    removed = [w for w in words if w not in present]
    found = []
    for _, key, first in separators(path):
        if not key or (first is not None and first.startswith(key)):
            continue
        text = key[1:].decode("utf-8", "replace")
        if any(w.startswith(text) for w in removed) and not any(w.startswith(text) for w in present):
            found.append(key)
    return found


def raw(path: Path) -> bytes:
    data = b""
    for name in (path.name, path.name + "-journal", path.name + "-wal"):
        if (path.parent / name).exists():
            data += (path.parent / name).read_bytes()
    return data


def left_over(path: Path, words: list[str]) -> list[str]:
    data = raw(path)
    return [word for word in words if word.encode() in data]


def _u32(data: bytes, at: int) -> int:
    return int.from_bytes(data[at:at + 4], "big")


def _u16(data: bytes, at: int) -> int:
    return int.from_bytes(data[at:at + 2], "big")


def pages_of(path: Path) -> tuple[int, dict[int, str], dict[int, list[tuple[int, int]]]]:
    """The database file read here on its own (SQLite's file format), not with the code under test: the page size,
    what each page is ('b-tree', 'overflow', 'freelist trunk', 'freelist leaf') and the unused space of each b-tree
    page as file offsets [a, b): the gap between its cell pointer array and its cell content area, and its
    freeblocks. Every page of the file is one of these, exactly once, or the reading fails."""
    data = path.read_bytes()
    assert data[:16] == b"SQLite format 3\x00", path
    size = _u16(data, 16)
    size = 65536 if size == 1 else size                 # the value 1 stands for 65536
    usable = size - data[20]                            # less the reserved space at the end of every page
    count = len(data) // size
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        roots = [r for (r,) in db.execute("SELECT rootpage FROM sqlite_schema WHERE rootpage > 0")]
    finally:
        db.close()
    kind_of: dict[int, str] = {}
    unused: dict[int, list[tuple[int, int]]] = {}

    def mark(page: int, kind: str) -> None:
        assert 1 <= page <= count, (page, count, kind)
        assert page not in kind_of, (page, kind_of[page], kind)
        kind_of[page] = kind

    def overflow(first: int) -> None:
        while first:
            mark(first, "overflow")
            first = _u32(data, (first - 1) * size)

    def payload(cell: int, length: int, table: bool) -> None:
        """The overflow chain of a cell whose payload of ``length`` bytes starts at ``cell`` (SQLite's rules)."""
        most = usable - 35 if table else (usable - 12) * 64 // 255 - 23
        if length <= most:
            return
        least = (usable - 12) * 32 // 255 - 23
        local = least + (length - least) % (usable - 4)
        local = local if local <= most else least
        overflow(_u32(data, cell + local))

    pending = [1, *roots]
    while pending:
        page = pending.pop()
        mark(page, "b-tree")
        base = (page - 1) * size
        head = base + (100 if page == 1 else 0)
        kind = data[head]
        assert kind in (2, 5, 10, 13), (page, kind)
        cells = _u16(data, head + 3)
        start = _u16(data, head + 5) or 65536
        pointers = head + (12 if kind in (2, 5) else 8)
        ranges = [(pointers + 2 * cells, base + start)]
        block = _u16(data, head + 1)
        while block:
            ranges.append((base + block, base + block + _u16(data, base + block + 2)))
            block = _u16(data, base + block)
        unused[page] = ranges
        for i in range(cells):
            cell = base + _u16(data, pointers + 2 * i)
            if kind in (2, 5):                          # interior page: its children are b-tree pages too
                pending.append(_u32(data, cell))
                cell += 4
            if kind == 5:                               # table interior: a child and a row id, no payload
                continue
            length, at = _varint(data, cell)
            if kind == 13:
                _, at = _varint(data, at)               # the row id
            payload(at, length, kind == 13)
        if kind in (2, 5):
            pending.append(_u32(data, head + 8))        # the right-most child
    trunk, free = _u32(data, 32), 0
    while trunk:
        mark(trunk, "freelist trunk")
        leaves = _u32(data, (trunk - 1) * size + 4)
        for i in range(leaves):
            mark(_u32(data, (trunk - 1) * size + 8 + 4 * i), "freelist leaf")
        free += 1 + leaves
        trunk = _u32(data, (trunk - 1) * size)
    assert free == _u32(data, 36), (free, _u32(data, 36))
    assert sorted(kind_of) == list(range(1, count + 1)), "a page of the file is none of the kinds read here"
    return size, kind_of, unused


def outside_unused_space(path: Path, words: list[str]) -> list[tuple[str, int, str]]:
    """Every place where a word of ``words`` stands in the bytes of the database file or its journal, other than the
    unused space of a b-tree page (between its cell pointers and its cell content, or a freeblock; E1, ADR-080
    section 5): (word, offset, what holds it). A cell, a page header, an overflow or free page and the journal are no
    unused space; a word that reaches out of the unused space counts as well."""
    found = []
    for suffix in ("-journal", "-wal"):
        extra = path.parent / (path.name + suffix)
        if extra.exists():
            content = extra.read_bytes()
            found += [(w, content.find(w.encode()), suffix[1:]) for w in words if w.encode() in content]
    size, kind_of, unused = pages_of(path)
    data = path.read_bytes()
    for word in words:
        needle = word.encode()
        at = data.find(needle)
        while at >= 0:
            page = at // size + 1
            if not any(a <= at and at + len(needle) <= b for a, b in unused.get(page, [])):
                found.append((word, at, kind_of.get(page, "beyond the pages")))
            at = data.find(needle, at + 1)
    return found


def compacted_holds(path: Path, words: list[str]) -> list[str]:
    """The words of ``words`` that a copy of the database written anew with ``VACUUM`` (what ``knowledge compact``
    does to the file) still holds anywhere in its bytes."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / path.name
        shutil.copy(path, copy)
        db = sqlite3.connect(copy, isolation_level=None)
        try:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("VACUUM")
        finally:
            db.close()
        data = raw(copy)
        return [w for w in words if w.encode() in data]



def keys_of(path: Path, words: list[str]) -> list[str]:
    """The words that stand whole as a separator key."""
    wanted = {b"0" + word.encode() for word in words}
    return sorted({k[1:].decode() for _, k, _ in separators(path) if k in wanted})


def whole(path: Path) -> None:
    db = sqlite3.connect(path, isolation_level=None)
    try:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('integrity-check', 1)")
    finally:
        db.close()


def finds(index: DocumentIndex, word: str) -> set[str]:
    return {hit.sha256 for hit in index.search(f'"{word}"', limit=50)}


def three_removed(tmp_path: Path, scope: str) -> DocumentIndex:
    """Ten originals, three of them (1, 2, 3) with words found nowhere else, as in the case of W3 (three documents of
    the index of 100,000)."""
    index = DocumentIndex(tmp_path, scope=scope)
    put(index, 11, KEPT[:20])
    small_pages(index.path)
    for n in range(4, 11):
        put(index, n, KEPT[(n - 4) * 30:(n - 3) * 30] if n < 10 else KEPT)
    for n in (1, 2, 3):
        put(index, n, GONE[(n - 1) * 80:n * 80])
    assert keys_of(index.path, GONE), "no page begins with a word of the removed originals: the test proves nothing"
    return index


# -- documents.sqlite3: chunks_fts -------------------------------------------------------------------------------

@pytest.mark.parametrize("scope", ["public", "private:" + "ab" * 16], ids=["public", "workspace"])
@pytest.mark.parametrize("how", ["remove_documents", "remove_capture"])
def test_a_removal_leaves_no_word_of_the_removed_originals_as_a_separator_key(tmp_path, scope, how):
    index = three_removed(tmp_path, scope)
    if how == "remove_documents":
        assert index.remove_documents([sha(1), sha(2), sha(3)])["documents"] == 3
    else:
        for n in (1, 2, 3):
            assert index.remove_capture(f"r{n}")["documents"] == 1
    assert index.holds_any([sha(n) for n in (1, 2, 3)]) == []
    assert keys_of(index.path, GONE) == []
    assert stale(index.path) == [] and leaks(index.path, GONE) == []
    assert outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)
    # what stays is found as before, by full word and by beginning
    for word in (KEPT[0], KEPT[55], KEPT[239]):
        assert finds(index, word)
    assert {h.sha256 for h in index.search("qzv0001*", limit=50)} == {sha(11), sha(4), sha(10)}
    assert finds(index, GONE[5]) == set()


def test_removing_one_chunk_at_a_time_leaves_no_such_key_either(tmp_path, monkeypatch):
    """Every step cleans what it removed: one chunk per transaction, as under load."""
    monkeypatch.setattr(index_module, "STEP_SECONDS", 0.0)
    monkeypatch.setattr(index_module, "PAUSE_SECONDS", 0.0)
    index = three_removed(tmp_path, "public")
    index.remove_documents([sha(2)])
    index.remove_documents([sha(1), sha(3)])
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)


def test_a_key_of_a_page_an_incremental_merge_has_dropped_goes_too(tmp_path, monkeypatch):
    """An incremental merge takes pages over from the front of a segment and drops them, but FTS5 keeps their keys
    (it starts every search in the segment at the first page left). Such a key of a removed word goes as well, without
    a rewrite of the whole table."""
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 11, KEPT[:20])
    small_pages(index.path)
    db = sqlite3.connect(index.path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('automerge', 0)")
        db.close()
        for n in range(4, 11):
            put(index, n, KEPT[(n - 4) * 30:(n - 3) * 30] if n < 10 else KEPT)
        for n in (1, 2, 3):
            put(index, n, GONE[(n - 1) * 80:n * 80])
        db = sqlite3.connect(index.path, isolation_level=None)
        db.execute("PRAGMA secure_delete=ON")
        db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('merge', 4)")     # one step of a merge
    finally:
        db.close()
    dropped = [k for _, k, first in separators(index.path) if first is None and k[1:].decode() in GONE]
    assert dropped, "no dropped page has a key of a removed word: the test proves nothing"
    results = []
    real = getattr(DocumentIndex, "_clean_separators", None)

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    if real is not None:
        monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents([sha(1), sha(2), sha(3)])
    assert leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    assert results and -1 not in results and sum(results) >= len(dropped)       # no rewrite of the whole table
    assert not {k for _, k, _ in separators(index.path)} & set(dropped)
    whole(index.path)
    assert finds(index, KEPT[55]) and finds(index, GONE[1]) == set()


def test_a_word_only_in_the_heading_path_of_a_removed_chunk_is_no_key_either(tmp_path):
    """The full-text table holds the heading path too; its words are removed terms as well."""
    index = DocumentIndex(tmp_path, scope="public")
    put(index, 11, KEPT[:20])
    small_pages(index.path)
    for n in range(4, 11):
        put(index, n, KEPT[(n - 4) * 30:(n - 3) * 30] if n < 10 else KEPT)
    for n in (1, 2, 3):
        words = GONE[(n - 1) * 80:n * 80]
        pieces = [Piece(f"{n}-{i}", i, "Stellungnahme zum Kostendeckel", headings=tuple(words[i * 20:(i + 1) * 20]))
                  for i in range(4)]
        index.replace(sha(n), document=document(4), chunks=pieces,
                      capture={"retrieval_id": f"r{n}", "provider": "local-file", "record_kind": "file",
                               "record_id": f"f{n}.txt"})
    assert keys_of(index.path, GONE)
    index.remove_documents([sha(1), sha(2), sha(3)])
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)


def test_a_page_that_does_not_look_as_fts5_writes_it_falls_back_to_one_rebuild(tmp_path, monkeypatch):
    index = three_removed(tmp_path, "public")
    results = []
    real = DocumentIndex._clean_separators

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(lambda db, segment, page: None))
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents([sha(1), sha(2), sha(3)])
    assert -1 in results
    assert stale(index.path) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)
    assert finds(index, KEPT[55])


def test_a_key_whose_page_is_missing_and_not_dropped_by_a_merge_means_the_table_is_derived_again(tmp_path,
                                                                                                monkeypatch):
    """Only a page before the first one its segment still has was dropped by a merge; any other missing page (here: a
    key of a segment without pages) means the table is not as FTS5 writes it, and the step derives it again from the
    chunks ('rebuild'), which leaves no such key."""
    index = three_removed(tmp_path, "public")
    db = sqlite3.connect(index.path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=ON")
        db.execute("INSERT INTO chunks_fts_idx (segid, term, pgno) VALUES (999, ?, 4)", (b"0" + GONE[1].encode(),))
    finally:
        db.close()
    results = []
    real = DocumentIndex._clean_separators

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents([sha(1), sha(2), sha(3)])
    assert -1 in results
    assert stale(index.path) == [] and leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)


def test_a_first_term_that_is_a_key_already_means_the_table_is_derived_again(tmp_path, monkeypatch):
    """Two keys of a segment are never equal; if the first term to put in place of a key is a key of its segment
    already, the table is not as FTS5 writes it, and the step derives it again ('rebuild') instead of failing."""
    index = three_removed(tmp_path, "public")
    monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(lambda db, segment, page: db.execute(
        "SELECT max(term) FROM main.chunks_fts_idx WHERE segid = ?", (segment,)).fetchone()[0]))
    results = []
    real = DocumentIndex._clean_separators

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents([sha(1), sha(2), sha(3)])
    assert -1 in results and index.holds_any([sha(1), sha(2), sha(3)]) == []
    assert leaks(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)


def test_the_in_memory_terms_are_emptied_after_every_step(tmp_path, monkeypatch):
    index = three_removed(tmp_path, "public")
    left = []
    real = DocumentIndex._clean_separators

    def watched(db, gone):
        result = real(db, gone)
        left.append(db.execute(f"SELECT count(*) FROM {index_module._TERMS}.terms").fetchone()[0])
        return result
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents([sha(1)])
    assert left and set(left) == {0}


def test_the_removal_tokenizes_as_the_full_text_table_does():
    assert f"tokenize='{index_module.TOKENIZE}'" in index_module.SCHEMA


def test_only_the_removal_steps_and_the_replacement_of_an_original_delete_chunks():
    """Every way that removes what a deletion promises to remove goes through ``_remove_chunks``; ``replace`` (a
    new processing of an original that stays) is the only other."""
    source = Path(index_module.__file__).read_text(encoding="utf-8")
    assert len(re.findall(r"DELETE FROM chunks\b", source)) == 2
    assert source.count('db.execute("DELETE FROM chunks WHERE sha256 = ?", (sha256_hex,))') == 1     # replace
    assert source.count('db.execute("DELETE FROM chunks WHERE id = ?", (row[0],))') == 1              # a step


def test_the_in_memory_terms_are_gone_after_a_removal_and_after_a_failed_one(tmp_path, monkeypatch):
    index = three_removed(tmp_path, "public")
    seen = []
    real = DocumentIndex._detach_terms

    def watched(db):
        real(db)
        seen.append([row[1] for row in db.execute("PRAGMA database_list")])
    monkeypatch.setattr(DocumentIndex, "_detach_terms", staticmethod(watched))
    index.remove_documents([sha(1)])

    def broken(db, gone):
        raise OSError("disk full")
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(broken))
    with pytest.raises(OSError):
        index.remove_documents([sha(2)])
    assert seen == [["main"], ["main"]]
    assert index.holds_any([sha(2)]) == [sha(2)]            # the failed removal stays open, nothing of it committed
    assert stale(index.path) == []


# -- the byte check of a removal: unused page space only (E1, ADR-080 section 5) -----------------------------------

def test_the_byte_check_finds_the_words_of_the_originals_before_their_removal(tmp_path):
    """Before the removal every word of the removed originals stands in a cell, and a copy written anew by
    ``VACUUM`` holds every one: the checks after a removal can fail."""
    index = three_removed(tmp_path, "public")
    found = outside_unused_space(index.path, GONE)
    assert {w for w, _, _ in found} == set(GONE)
    assert {holder for _, _, holder in found} <= {"b-tree", "overflow"}
    assert set(compacted_holds(index.path, GONE)) == set(GONE)


def _planted(tmp_path: Path, page_size: int) -> Path:
    path = tmp_path / "planted.sqlite3"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute(f"PRAGMA page_size={page_size}")
        db.execute("PRAGMA secure_delete=OFF")          # a freed page keeps its bytes here
        db.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, body BLOB)")
        db.execute("CREATE INDEX t_body ON t (substr(body, 1, 8))")
        for n in range(30):
            db.execute("INSERT INTO t (body) VALUES (?)", (f"filler{n:04d} ".encode() * 3,))
    finally:
        db.close()
    return path


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_byte_check_reports_a_word_in_a_cell_an_overflow_page_and_a_free_page(tmp_path, page_size):
    path = _planted(tmp_path, page_size)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=OFF")
        db.execute("INSERT INTO t (body) VALUES (?)", (b"qzvcell01",))
        db.execute("INSERT INTO t (body) VALUES (?)", (b"x" * (2 * page_size) + b"qzvover01",))
        db.execute("INSERT INTO t (id, body) VALUES (999, ?)", (b"y" * (3 * page_size) + b"qzvfree01",))
        db.execute("DELETE FROM t WHERE id = 999")
    finally:
        db.close()
    _, kind_of, _ = pages_of(path)
    assert {"b-tree", "overflow"} <= set(kind_of.values()) and any(k.startswith("freelist") for k in
                                                                   kind_of.values())
    found = {w: holder for w, _, holder in outside_unused_space(path, ["qzvcell01", "qzvover01", "qzvfree01"])}
    assert found["qzvcell01"] == "b-tree" and found["qzvover01"] == "overflow"
    assert found["qzvfree01"].startswith("freelist")
    assert compacted_holds(path, ["qzvcell01", "qzvover01", "qzvfree01"]) == ["qzvcell01", "qzvover01"]


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_byte_check_lets_a_word_only_in_the_unused_space_of_a_page_pass(tmp_path, page_size):
    """A word between the cell pointers and the cell content of a page (as SQLite's rebuild of a page can leave one,
    E1) is no finding of the byte check; it is in the bytes of the file, and a copy written anew holds it no more."""
    path = _planted(tmp_path, page_size)
    _, kind_of, unused = pages_of(path)
    page, (a, b) = next((p, r[0]) for p, r in sorted(unused.items()) if r[0][1] - r[0][0] >= 40)
    data = bytearray(path.read_bytes())
    data[a + 10:a + 19] = b"qzvgap001"
    path.write_bytes(bytes(data))
    whole_file = sqlite3.connect(path)
    try:
        assert whole_file.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        whole_file.close()
    assert left_over(path, ["qzvgap001"]) == ["qzvgap001"] and kind_of[page] == "b-tree"
    assert outside_unused_space(path, ["qzvgap001"]) == []
    assert compacted_holds(path, ["qzvgap001"]) == []
    # a word that begins in the unused space and ends in the first byte of the cell content is a finding
    assert data[b] < 0x80
    span = "qzvspan0" + chr(data[b])
    data[b - 8:b] = b"qzvspan0"
    path.write_bytes(bytes(data))
    assert [(w, at) for w, at, _ in outside_unused_space(path, [span, "qzvgap001"])] == [(span, b - 8)]


def test_the_byte_check_reports_a_word_in_the_journal(tmp_path):
    path = _planted(tmp_path, 4096)
    (tmp_path / "planted.sqlite3-journal").write_bytes(b"\x00" * 100 + b"qzvjour01")
    assert outside_unused_space(path, ["qzvjour01"]) == [("qzvjour01", 100, "journal")]


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_byte_check_lets_a_word_in_a_freeblock_pass_but_not_one_in_the_cell_behind_it(tmp_path, page_size):
    """A row deleted from the middle of a page leaves a freeblock (unused space), and the cell right behind it is no
    unused space."""
    path = _planted(tmp_path, page_size)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=OFF")          # the freed cell keeps its bytes
        # cells are written downwards: the row inserted first stands right behind the one inserted after it
        db.execute("INSERT INTO t (id, body) VALUES (500, ?)", (b"qzvbehind" + b"b" * 40,))
        db.execute("INSERT INTO t (id, body) VALUES (501, ?)", (b"f" * 40 + b"qzvfblock",))
        db.execute("INSERT INTO t (id, body) VALUES (502, ?)", (b"after" * 8,))
        db.execute("DELETE FROM t WHERE id = 501")
    finally:
        db.close()
    whole_file = sqlite3.connect(path)
    try:
        assert whole_file.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        whole_file.close()
    size, _, unused = pages_of(path)
    data = path.read_bytes()
    at = data.find(b"qzvfblock")
    behind = data.find(b"qzvbehind")
    page = at // size + 1
    assert behind // size + 1 == page and len(unused[page]) >= 2       # the gap and at least one freeblock
    block = next((a, b) for a, b in unused[page][1:] if a <= at < b)   # the word stands in a freeblock
    assert block[1] <= behind
    assert outside_unused_space(path, ["qzvfblock"]) == []
    assert [(w, holder) for w, _, holder in outside_unused_space(path, ["qzvbehind"])] == [("qzvbehind", "b-tree")]


def _as_sqlite_counts(path: Path) -> None:
    """The kinds and the unused space read by ``pages_of`` agree with SQLite's own count (the ``dbstat`` table): every
    b-tree and overflow page, and per b-tree page the bytes of its gap and freeblocks plus its fragmented bytes
    (header byte 7, too small to be read as a range) are the unused bytes SQLite counts."""
    size, kind_of, unused = pages_of(path)
    data = path.read_bytes()
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT pageno, pagetype, unused FROM dbstat").fetchall()
    finally:
        db.close()
    assert {p for p, _, _ in rows} == {p for p, k in kind_of.items() if k in ("b-tree", "overflow")}
    for page, kind, count in rows:
        if kind == "overflow":
            assert kind_of[page] == "overflow", page
            continue
        assert kind_of[page] == "b-tree", page
        fragments = data[(page - 1) * size + (100 if page == 1 else 0) + 7]
        assert sum(b - a for a, b in unused[page]) + fragments == count, (page, unused[page], fragments, count)


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_unused_space_read_here_is_what_sqlite_counts_as_unused(tmp_path, page_size):
    path = _planted(tmp_path, page_size)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=OFF")
        db.execute("CREATE INDEX t_whole ON t (body)")
        for n in range(400):                            # interior pages of the table and of both indexes
            db.execute("INSERT INTO t (body) VALUES (?)", (f"row{n:05d} ".encode() * (page_size // 400 + 3),))
        db.execute("INSERT INTO t (body) VALUES (?)", (b"o" * (3 * page_size),))
        db.execute("DELETE FROM t WHERE id % 7 = 3")    # freeblocks in the middle of pages
    finally:
        db.close()
    _as_sqlite_counts(path)
    _, kind_of, unused = pages_of(path)
    assert any(len(r) >= 2 for r in unused.values())
    db = sqlite3.connect(path)
    try:
        assert {t for (t,) in db.execute("SELECT pagetype FROM dbstat")} == {"internal", "leaf", "overflow"}
    finally:
        db.close()


def test_the_unused_space_of_the_full_text_index_is_what_sqlite_counts_as_unused(tmp_path):
    index = three_removed(tmp_path, "public")
    _as_sqlite_counts(index.path)
    index.remove_documents([sha(n) for n in (1, 2, 3)])
    _as_sqlite_counts(index.path)


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_byte_check_reports_a_word_on_a_freelist_trunk_page_and_on_a_freelist_leaf_page(tmp_path, page_size):
    """The first page freed into an empty freelist becomes its trunk page; it keeps its old bytes behind its list of
    leaf pages, as every leaf page keeps them. A word on any freed page is a finding."""
    path = _planted(tmp_path, page_size)
    piece = b"y" * (page_size // 4) + b"qzvfreeall"
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA secure_delete=OFF")
        assert db.execute("PRAGMA freelist_count").fetchone()[0] == 0
        db.execute("INSERT INTO t (id, body) VALUES (999, ?)", (piece * 16,))      # four overflow pages and more
        db.execute("DELETE FROM t WHERE id = 999")
    finally:
        db.close()
    _, kind_of, _ = pages_of(path)
    free = {p for p, k in kind_of.items() if k.startswith("freelist")}
    assert sorted(kind_of[p] for p in free).count("freelist trunk") == 1 and len(free) >= 4
    size = pages_of(path)[0]
    found = outside_unused_space(path, ["qzvfreeall"])
    assert {holder for _, _, holder in found} == {"freelist trunk", "freelist leaf"}
    assert {at // size + 1 for _, at, _ in found} == free             # every freed page, the trunk among them
    assert compacted_holds(path, ["qzvfreeall"]) == []


@pytest.mark.parametrize("page_size", [4096, 65536])
def test_the_byte_check_follows_the_overflow_chain_of_an_index_cell(tmp_path, page_size):
    """An index cell spills over sooner than a table cell (SQLite's smaller local maximum for index pages): a key
    longer than that maximum but short enough for the table cell has its tail on an overflow page of the index."""
    path = _planted(tmp_path, page_size)
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("CREATE INDEX t_whole ON t (body)")
        db.execute("INSERT INTO t (body) VALUES (?)", (b"k" * (page_size // 2) + b"qzvindex1",))
    finally:
        db.close()
    found = outside_unused_space(path, ["qzvindex1"])
    assert sorted(holder for _, _, holder in found) == ["b-tree", "overflow"]   # the table cell, the index tail


# -- the command: originals delete, public area and workspace ----------------------------------------------------

HTML_WORDS = GONE[:120]


def test_originals_delete_leaves_no_word_of_the_original_as_a_separator_key_in_any_index(root, capsys, monkeypatch):
    from open_intelligence.data.original_store import OriginalRecord
    from open_intelligence.acquisition.common import public_restrictions
    from test_p11_index_removal import AUTHORITY
    html = ("<html><body><h1>Bericht</h1>" + "".join(f"<p>Absatz {' '.join(HTML_WORDS[i:i + 12])}</p>"
                                                      for i in range(0, len(HTML_WORDS), 12))
            + "</body></html>").encode()
    record = OriginalRecord(html, "sec", "document", "doc.html", "https://example.test/doc.html",
                            "https://example.test/doc.html", "2026-12-19T10:00:00+00:00", "text/html", 200, {})
    original = context(root, None).originals().put(record, restrictions=public_restrictions(),
                                                   authority=AUTHORITY).retrieval
    paths = []
    for workspace in (None, "alpha"):
        ctx = context(root, workspace)
        index = ctx.document_index()
        put(index, 9, KEPT[:20])
        small_pages(index.path)
        assert process(root, original.retrieval_id, workspace).status == "indexed"
        for n in range(10, 18):         # more segments: FTS5 merges them with the original's (automerge)
            put(index, n, KEPT[(n - 10) * 30:(n - 9) * 30])
        assert keys_of(index.path, HTML_WORDS)
        paths.append(index.path)
    capsys.readouterr()
    assert acquisition_cli.main(["originals", "delete", original.retrieval_id, "--confirm", "--json", "--actor",
                                 "tester", "--store", str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert [s["document_index"]["documents"] for s in report["scopes"]] == [1, 1]
    for path in paths:
        assert stale(path) == [] and leaks(path, HTML_WORDS) == [] and outside_unused_space(path, HTML_WORDS) == []
        assert compacted_holds(path, HTML_WORDS) == []
        whole(path)


# -- aussagenindex.sqlite3: claims_fts ---------------------------------------------------------------------------

def test_the_claim_index_keeps_no_separator_key_of_a_cleared_claim(tmp_path):
    """The claim index is never thinned out: a block or deletion removes the file (``clear``) and it is built again
    from what is usable. A word of a claim that is no longer in it is nowhere in the bytes, also when it stood as a
    separator key."""
    index = claim_index_module.ClaimIndex(tmp_path, scope="public")
    index.rebuild([(1, " ".join(KEPT[:5]))], fingerprint="a", protection=None)
    small_pages(index.path)
    claims = [(n, " ".join(GONE[n * 4:(n + 1) * 4]) if n < 40 else " ".join(KEPT[(n - 40) * 4:(n - 39) * 4]))
              for n in range(2, 80)]
    index.rebuild(claims, fingerprint="b", protection=None)
    assert {k[1:].decode() for _, k, _ in separators(index.path, "claims_fts")} & set(GONE)
    index.clear()
    assert not index.path.exists()
    index.rebuild([c for c in claims if c[0] >= 40], fingerprint="c", protection=None)
    assert left_over(index.path, GONE) == [] and stale(index.path, "claims_fts") == []

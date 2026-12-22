"""#207 Paket 13, correction 1: what a removal from the document index still left in ``chunks_fts`` (K2/ADR-080).

1. Consumed segments. An incremental merge of FTS5 takes its input segments over into its output a few pages per
   write; an input it has taken over whole is marked empty in the structure record (first and last page 0), but its
   pages and keys stay in the file until the merge ends, which can be many writes later. 'secure-delete' overwrites a
   removed row where the merge put it (the output); the copy in the consumed input stayed, every word in plain text
   (also on d644ddd: 86 of 576 words of three removed originals in the file afterwards). Every step of a removal now
   deletes the pages and keys of consumed segments, and a removal ends only when none is left.
2. Separator keys that are only the beginning of a removed word (review of stage E, finding E2) and a page whose first
   term sorts before its key (finding E3): the tests of stage E had neither.

Small pages ('pgsz' 64) so that a few originals give many pages, segments and merges. Synthetic data only."""

from __future__ import annotations

import bisect
import sqlite3
from pathlib import Path

import pytest

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import Piece, document, sha
from test_p13_fts_trennschluessel import (compacted_holds, leaks, outside_unused_space, separators, small_pages,
                                          whole)

LETTERS = "abcdefghijklmnopqrstuvwx"


def words(repeat: int) -> tuple[list[str], list[str]]:
    """Words of nine characters: the letter after the 'w' is one of the even ones for words that stay and one of the
    odd ones for words of the removed originals, ``repeat`` words of each beginning of three letters."""
    return ([f"w{a}{b}{n:06d}" for a in LETTERS[0::2] for b in LETTERS for n in range(repeat)],
            [f"w{a}{b}{n:06d}" for a in LETTERS[1::2] for b in LETTERS for n in range(repeat)])


# Two of each beginning: with these the incremental merges of the eleven originals leave consumed segments that hold
# removed words.
KEPT, GONE = words(2)
# Three of each beginning: page boundaries (two terms a page) then also fall in the middle of a beginning, and a page
# that begins with a removed word after a page whose last word differs from it in the third letter has a key of four
# bytes ("0wbf"), the beginning of removed words only.
KEPT3, GONE3 = words(3)
TARGETS = [sha(1), sha(2), sha(3)]


def put(index: DocumentIndex, n: int, words: list[str], *, chunks: int = 4) -> None:
    per = -(-len(words) // chunks)
    pieces = [Piece(f"{n}-{i}", i, " ".join(words[i * per:(i + 1) * per])) for i in range(chunks)]
    index.replace(sha(n), document=document(chunks), chunks=pieces,
                  capture={"retrieval_id": f"r{n}", "provider": "local-file", "record_kind": "file",
                           "record_id": f"f{n}.txt"})


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA secure_delete=ON")           # as every connection of the package
    return db


def filled(directory: Path, *, automerge: bool = True, optimized: bool = False, kept: list[str] = KEPT,
           gone: list[str] = GONE) -> DocumentIndex:
    """Eight originals of words that stay, then three (1, 2, 3) of words found nowhere else. ``optimized``: then all
    in one segment ('optimize'), so that pages of words that stay and of removed words alternate in it."""
    index = DocumentIndex(directory, scope="public")
    put(index, 11, kept[:10])
    small_pages(index.path)
    if not automerge:
        db = connect(index.path)
        try:
            db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('automerge', 0)")
        finally:
            db.close()
    for n in range(4, 11):
        put(index, n, kept[(n - 4) * len(kept) // 7:(n - 3) * len(kept) // 7])
    for n in (1, 2, 3):
        put(index, n, gone[(n - 1) * len(gone) // 3:n * len(gone) // 3])
    if optimized:
        db = connect(index.path)
        try:
            db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")
        finally:
            db.close()
    return index


def varint(value: int) -> bytes:
    """SQLite's varint (values below 2**56 here)."""
    if value < 0x80:
        return bytes([value])
    parts = []
    while value:
        parts.append(value & 0x7F)
        value >>= 7
    parts.reverse()
    return bytes([p | 0x80 for p in parts[:-1]] + [parts[-1]])


def structure(path: Path) -> list[tuple[int, int, int]]:
    """(segment, first page, last page) of every segment, read here on its own from FTS5's structure record."""
    db = sqlite3.connect(path)
    try:
        block = db.execute("SELECT block FROM chunks_fts_data WHERE id = 10").fetchone()[0]
    finally:
        db.close()
    at = 8 if block[4:8] == b"\xff\x00\x00\x01" else 4
    values = []
    while at < len(block):
        value = 0
        while True:
            byte = block[at]
            at += 1
            value = (value << 7) | (byte & 0x7F)
            if not byte & 0x80:
                break
        values.append(value)
    assert block[4:8] != b"\xff\x00\x00\x01", "the second form of the record: read it with its extra fields"
    levels, at, found = values[0], 3, []
    for _ in range(levels):
        count = values[at + 1]
        at += 2
        for _ in range(count):
            found.append(tuple(values[at:at + 3]))
            at += 3
    return found


def consumed_with_words(path: Path, words: list[str]) -> list[int]:
    """The segments marked empty that still hold one of ``words`` in their pages."""
    db = sqlite3.connect(path)
    try:
        out = []
        for segment, first, last in structure(path):
            if first == 0 and last == 0:
                blocks = b"".join(bytes(b) for (b,) in db.execute(
                    "SELECT block FROM chunks_fts_data WHERE id BETWEEN ? AND ?",
                    (segment << 37, ((segment + 1) << 37) - 1)))
                if any(w[1:].encode() in blocks for w in words):
                    out.append(segment)
        return out
    finally:
        db.close()


def key_leaks(path: Path) -> list[bytes]:
    """Every separator key that is the beginning of no term the full-text table still holds (FTS5's own vocabulary),
    found here independently of the code under test."""
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE VIRTUAL TABLE temp.vocabulary USING fts5vocab(main, chunks_fts, row)")
        present = sorted(b"0" + term.encode() for (term,) in db.execute("SELECT term FROM temp.vocabulary"))
        found = []
        for (key,) in db.execute("SELECT term FROM chunks_fts_idx"):
            key = bytes(key)
            at = bisect.bisect_left(present, key)
            if key and not (at < len(present) and present[at].startswith(key)):
                found.append(key)
        return found
    finally:
        db.close()


def finds(index: DocumentIndex, word: str) -> set[str]:
    return {hit.sha256 for hit in index.search(f'"{word}"', limit=50)}


# -- 1. consumed segments -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("how", ["remove_documents", "remove_capture"])
def test_a_removal_leaves_no_word_in_a_segment_a_running_merge_has_consumed(tmp_path, monkeypatch, how):
    """Without a rewrite of the whole table: a key left of a consumed segment would make every later step that meets
    it derive the table again ('rebuild', minutes at 100,000 documents)."""
    index = filled(tmp_path)
    assert consumed_with_words(index.path, GONE), "no consumed segment holds a removed word: the test proves nothing"
    results, real = [], getattr(DocumentIndex, "_clean_separators", None)      # None: the code before stage E

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    if real is not None:
        monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    if how == "remove_documents":
        assert index.remove_documents(TARGETS)["documents"] == 3
    else:
        for n in (1, 2, 3):
            assert index.remove_capture(f"r{n}")["documents"] == 1
    assert index.holds_any(TARGETS) == []
    assert consumed_with_words(index.path, GONE) == []
    assert outside_unused_space(index.path, GONE) == [] and key_leaks(index.path) == []
    assert compacted_holds(index.path, GONE) == []
    assert results and -1 not in results
    db = sqlite3.connect(index.path)
    try:
        empty = [s for s, first, last in structure(index.path) if first == 0 and last == 0]
        assert empty and not db.execute(f"SELECT 1 FROM chunks_fts_idx WHERE segid IN ({', '.join(map(str, empty))})"
                                        ).fetchall()
    finally:
        db.close()
    whole(index.path)
    for word in (KEPT[0], KEPT[100], KEPT[-1]):
        assert finds(index, word)
    assert finds(index, GONE[7]) == set()


def test_the_index_goes_on_after_its_consumed_segments_were_dropped(tmp_path):
    """FTS5 skips a consumed segment and deletes its pages itself when the merge ends; that the pages are gone
    earlier changes nothing for it: more originals, the merge to its end, every check of SQLite and FTS5."""
    index = filled(tmp_path)
    index.remove_documents(TARGETS)
    for n in range(20, 30):
        put(index, n, KEPT[(n - 20) * 30:(n - 19) * 30])
    db = connect(index.path)
    try:
        for _ in range(50):
            db.execute("INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('merge', 500)")
        db.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('optimize')")
    finally:
        db.close()
    whole(index.path)
    assert finds(index, KEPT[30]) >= {sha(21)} and finds(index, GONE[3]) == set()
    assert outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []


def test_a_removal_drops_consumed_segments_a_portion_per_step_and_is_open_until_none_is_left(tmp_path, monkeypatch):
    """One page or key per statement and no time: every step drops one portion. While some are left the removal
    is not done (the original's document row is still there), and stopped at such a step it stays open; the next run
    finishes it."""
    monkeypatch.setattr(index_module, "_DROP_PORTION", 1)
    monkeypatch.setattr(index_module, "STEP_SECONDS", 0.0)
    monkeypatch.setattr(index_module, "PAUSE_SECONDS", 0.0)
    index = filled(tmp_path)
    steps, real = [], DocumentIndex._drop_consumed

    def watched(db):
        steps.append(real(db))
        if len(steps) == 40:
            raise KeyboardInterrupt("stopped in the middle")
        return steps[-1]
    monkeypatch.setattr(DocumentIndex, "_drop_consumed", staticmethod(watched))
    with pytest.raises(KeyboardInterrupt):
        index.remove_documents(TARGETS)
    assert steps[:39] and all(steps[:39])                  # every step so far left some for the next
    assert index.holds_any(TARGETS)                        # stopped: the removal is open
    whole(index.path)
    monkeypatch.setattr(DocumentIndex, "_drop_consumed", staticmethod(real))
    index.remove_documents(TARGETS)
    assert index.holds_any(TARGETS) == [] and consumed_with_words(index.path, GONE) == []
    assert outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)


def test_the_removal_reads_the_structure_record_as_fts5_writes_it(tmp_path):
    index = filled(tmp_path)
    db = connect(index.path)
    try:
        expected = [s for s, first, last in structure(index.path) if first == 0 and last == 0]
        assert expected and DocumentIndex._consumed(db) == expected
    finally:
        db.close()


def _record(db, block: bytes) -> None:
    db.execute("UPDATE chunks_fts_data SET block = ? WHERE id = 10", (block,))


def _with_pages(db, *segments: int) -> None:
    for segment in segments:
        db.execute("INSERT INTO chunks_fts_data (id, block) VALUES (?, x'00')", ((segment << 37) + 1,))


@pytest.fixture
def scratch():
    """A database with FTS5's two shadow tables only, for structure records written here by hand."""
    db = sqlite3.connect(":memory:", isolation_level=None)
    db.execute("CREATE TABLE chunks_fts_data (id INTEGER PRIMARY KEY, block BLOB)")
    db.execute("CREATE TABLE chunks_fts_idx (segid, term, pgno, PRIMARY KEY (segid, term)) WITHOUT ROWID")
    db.execute("INSERT INTO chunks_fts_data VALUES (10, x'')")
    yield db
    db.close()


FIRST = b"\x00\x00\x00\x07" + varint(2) + varint(3) + varint(300) + \
    varint(4) + varint(2) + varint(5) + varint(0) + varint(0) + varint(6) + varint(1) + varint(9) + \
    varint(0) + varint(1) + varint(7) + varint(0) + varint(0)


def test_the_first_form_of_the_record(scratch):
    _with_pages(scratch, 5, 6, 7)
    _record(scratch, FIRST)
    assert DocumentIndex._consumed(scratch) == [5, 7]


def test_the_second_form_of_the_record(scratch):
    """The second form (FTS5 writes it for tables with tombstones): a mark after the cookie, the origin counter, and
    five more varints per segment."""
    extra = varint(1) + varint(2) + varint(0) + varint(0) + varint(40)
    block = b"\x00\x00\x00\x07" + b"\xff\x00\x00\x01" + varint(1) + varint(2) + varint(300) + varint(12) + \
        varint(0) + varint(2) + varint(5) + varint(0) + varint(0) + extra + varint(6) + varint(1) + varint(9) + extra
    _with_pages(scratch, 5, 6)
    _record(scratch, block)
    assert DocumentIndex._consumed(scratch) == [5]


def test_a_consumed_segment_without_pages_or_keys_is_nothing_to_do(scratch):
    _with_pages(scratch, 6)
    scratch.execute("INSERT INTO chunks_fts_idx VALUES (7, x'30', 2)")      # a key of 7, no page
    _record(scratch, FIRST)
    assert DocumentIndex._consumed(scratch) == [7]


@pytest.mark.parametrize("block", [FIRST[:-1], FIRST + b"\x00", FIRST.replace(varint(3), varint(4), 1),
                                   FIRST[:3], b"\x00\x00\x00\x07\x01"],
                         ids=["cut-short", "a-byte-more", "other-count", "no-cookie", "level-missing"])
def test_a_record_that_does_not_look_as_fts5_writes_it_is_not_read(scratch, block):
    _with_pages(scratch, 5, 6, 7)
    _record(scratch, block)
    assert DocumentIndex._consumed(scratch) is None


def test_a_structure_record_that_cannot_be_read_makes_the_step_derive_the_table_again(tmp_path, monkeypatch):
    index = filled(tmp_path)
    monkeypatch.setattr(DocumentIndex, "_consumed", staticmethod(lambda db: None))
    rebuilt = []
    real = DocumentIndex._drop_consumed

    def watched(db):
        before = db.total_changes
        result = real(db)
        rebuilt.append(db.total_changes - before)
        return result
    monkeypatch.setattr(DocumentIndex, "_drop_consumed", staticmethod(watched))
    index.remove_documents(TARGETS)
    assert rebuilt and all(n > 0 for n in rebuilt)
    assert consumed_with_words(index.path, GONE) == [] and outside_unused_space(index.path, GONE) == []
    assert compacted_holds(index.path, GONE) == []
    whole(index.path)
    assert finds(index, KEPT[100])


# -- 2. keys that are only the beginning of a removed word; a first term before its key (E2, E3) -------------------

def test_a_key_that_is_only_the_beginning_of_a_removed_word_goes_too(tmp_path):
    """A page that begins with a removed word after a page of words that stay has a key of a few letters, the
    beginning of removed words only; it gives away part of a removed word and goes as well (ADR-080 amendment of
    stage E: 'as a whole word or its beginning')."""
    index = filled(tmp_path, automerge=False, optimized=True, kept=KEPT3, gone=GONE3)
    gone = {b"0" + w.encode() for w in GONE3}
    kept = [b"0" + w.encode() for w in KEPT3]
    short = [k for _, k, first in separators(index.path) if k not in gone and len(k) < 9
             and any(g.startswith(k) for g in gone) and not any(w.startswith(k) for w in kept)]
    assert short, "no key is only the beginning of a removed word: the test proves nothing"
    index.remove_documents(TARGETS)
    assert key_leaks(index.path) == [] and leaks(index.path, GONE3) == []
    assert not {k for _, k, _ in separators(index.path)} & set(short)
    whole(index.path)


def test_a_page_whose_first_term_sorts_before_its_key_means_the_table_is_derived_again(tmp_path, monkeypatch):
    """FTS5 writes a key that is the beginning of its page's first term, so never one after it; a page whose first
    term sorts before its key is not as FTS5 writes it, and putting that term in the key's place would disorder the
    keys of the segment. The step derives the table again ('rebuild') instead."""
    index = filled(tmp_path, automerge=False, optimized=True, kept=KEPT3, gone=GONE3)
    monkeypatch.setattr(DocumentIndex, "_first_term", staticmethod(
        lambda db, segment, page: b"0!" + segment.to_bytes(2, "big") + page.to_bytes(4, "big")))
    results, real = [], DocumentIndex._clean_separators

    def watched(db, gone):
        results.append(real(db, gone))
        return results[-1]
    monkeypatch.setattr(DocumentIndex, "_clean_separators", staticmethod(watched))
    index.remove_documents(TARGETS)
    assert -1 in results
    assert key_leaks(index.path) == [] and outside_unused_space(index.path, GONE3) == []
    assert compacted_holds(index.path, GONE3) == []
    whole(index.path)
    assert finds(index, KEPT3[100])

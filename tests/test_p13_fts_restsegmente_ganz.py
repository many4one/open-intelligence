"""#207 Paket 13, correction 2 (review of correction 1, finding K1-1): one step of a removal empties a consumed segment
whole, not one portion of it.

``_drop_consumed`` deletes the keys and pages of a consumed segment ``_DROP_PORTION`` at a time and goes on while a
portion deletes something and the step has time. A step that deleted one portion and then said "nothing left" would
leave the rest of the segment (words of the removed original in plain text) and the removal would count as done.
The tests of correction 1 had consumed segments of at most 57 pages, which fit in one portion of 64; here a portion
is two, so every consumed segment is larger than one portion, and the removal of one original is one step.

Small pages ('pgsz' 64). Synthetic data only."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from open_intelligence.documents import index as index_module
from open_intelligence.documents.index import DocumentIndex

from test_p11_index_removal import sha
from test_p13_fts_restsegmente import GONE, consumed_with_words, filled, structure
from test_p13_fts_trennschluessel import whole

PORTION = 2


def held(path: Path) -> dict[int, int]:
    """Pages and keys each consumed segment (first and last page 0 in the structure record) still has, counted here
    on its own."""
    db = sqlite3.connect(path)
    try:
        out = {}
        for segment, first, last in structure(path):
            if first == 0 and last == 0:
                pages = db.execute("SELECT count(*) FROM chunks_fts_data WHERE id BETWEEN ? AND ?",
                                   (segment << 37, ((segment + 1) << 37) - 1)).fetchone()[0]
                keys = db.execute("SELECT count(*) FROM chunks_fts_idx WHERE segid = ?", (segment,)).fetchone()[0]
                if pages or keys:
                    out[segment] = pages + keys
        return out
    finally:
        db.close()


def test_one_step_empties_a_consumed_segment_larger_than_a_portion(tmp_path, monkeypatch):
    monkeypatch.setattr(index_module, "_DROP_PORTION", PORTION)
    monkeypatch.setattr(index_module, "STEP_SECONDS", 60.0)        # time never ends the step here
    monkeypatch.setattr(index_module, "PAUSE_SECONDS", 0.0)
    index = filled(tmp_path)
    before = held(index.path)
    assert before and max(before.values()) > 2 * PORTION, \
        "no consumed segment is larger than a portion: the test proves nothing"
    assert consumed_with_words(index.path, GONE)
    steps, real = [], DocumentIndex._drop_consumed

    def counted(db):
        steps.append(real(db))
        return steps[-1]
    monkeypatch.setattr(DocumentIndex, "_drop_consumed", staticmethod(counted))
    assert index.remove_documents([sha(1)])["documents"] == 1
    assert steps == [False], "the removal took more than one step: the test proves nothing"
    assert held(index.path) == {}
    assert consumed_with_words(index.path, GONE) == []
    whole(index.path)

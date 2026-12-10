"""K3a (#198 section 4.3), step 3.1: the export of an article behind a block the indexes do not show.

The faults of ``tests/test_k3a_two_readings.py`` (an index that is formally sound and lacks the entry of the
block or of the blocked text version, a table that reads as empty), asked of a real export: an approved article
that cites a claim and quotes its source, whose text version is then blocked. Nothing is written.
"""

import sqlite3

import pytest

from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, review_and_approve, root, rules, setup  # noqa: F401
from test_k3a_two_readings import FAULTS

REFUSALS = (ExportError, StoreError, KnowledgeError, sqlite3.DatabaseError)


def written(directory) -> list:
    return sorted(path.name for path in directory.rglob("*")) if directory.exists() else []


def blocked_source(s) -> int:
    """The article is approved; then the text version its claim quotes is blocked. Its id."""
    review_and_approve(s)
    [evidence] = s["knowledge"].evidence(s["claim"])
    s["knowledge"].block("text_version", evidence["text_version"], reason="privacy", actor="jutta")
    return evidence["text_version"]


def test_the_export_is_given_without_a_block_and_refused_behind_one(setup, tmp_path):  # noqa: F811
    """What the question is worth on a sound store."""
    review_and_approve(setup)
    setup["exporter"].export("bericht", tmp_path / "frei", purpose=PURPOSE, actor="jutta")
    assert written(tmp_path / "frei")
    [evidence] = setup["knowledge"].evidence(setup["claim"])
    setup["knowledge"].block("text_version", evidence["text_version"], reason="privacy", actor="jutta")
    with pytest.raises(REFUSALS):
        setup["exporter"].export("bericht", tmp_path / "gesperrt", purpose=PURPOSE, actor="jutta")
    assert written(tmp_path / "gesperrt") == []


# A table of text versions that reads as empty: code that reads a row of it for another purpose fails on the
# missing row before it asks for a block. A failure, and nothing is written.
BROKEN_ROWS = (TypeError, KeyError, IndexError)


@pytest.mark.parametrize("fault", list(FAULTS))
def test_no_export_behind_a_block_that_a_fault_hides_from_the_indexes(setup, tmp_path, fault):  # noqa: F811
    """The export is refused and writes nothing; the check before it names an obstacle or is refused itself."""
    version = blocked_source(setup)
    FAULTS[fault](setup["knowledge"].path, version)
    failures = REFUSALS + (BROKEN_ROWS if "the table text_versions" in fault else ())
    out = tmp_path / "ausgabe"
    with pytest.raises(failures):
        setup["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    assert written(out) == []
    try:
        check = setup["exporter"].preflight("bericht", purpose=PURPOSE)
    except failures:
        return
    assert check["obstacles"], "the check before the export sees nothing in its way"

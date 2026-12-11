"""K3a (#198 section 4.3), step 3.1: the decision about an output asks the blocks by key, and still fails closed.

``data.protection`` asks ``ScopeContext.blocked_among`` for the originals of its subject. What ADR-079 says of
the decision stays: block data that cannot be read (the workspace's own or the public area's) refuses every
output, also for a subject without any original, where no original is asked for.
"""

import sqlite3
import uuid

import pytest

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data import blocks, protection
from open_intelligence.data.protection import Output
from protection_fixtures import AUTHORITY, PURPOSE, original
from test_protection_decision import FILES, TEXT, no_permit_left, refusal, root  # noqa: F401 - fixtures

CANNOT_BE_READ = "the blocks of this workspace cannot be read now, so nothing may leave"


def _no_table(path):
    db = sqlite3.connect(path)
    try:
        db.execute("CREATE TABLE IF NOT EXISTS text_versions (id INTEGER PRIMARY KEY, original_sha256 TEXT)")
        db.execute("DROP TABLE IF EXISTS blocks")
        db.execute("PRAGMA user_version = 1")
        db.commit()
    finally:
        db.close()


DAMAGE = {"damaged": lambda path: path.write_bytes(b"this is no database " * 300),
          "directory": lambda path: (path.unlink(missing_ok=True), path.mkdir()),
          "no-table": _no_table}


def _subject(root, with_original):  # noqa: F811
    """A case of the workspace with one original, or with none: a subject whose facts are complete and name no
    original at all, so nothing is asked of the blocks."""
    ctx = context(root, "offen")
    cases = CaseStore(ctx)
    cases.create("fall", title="Titel des Falls", actor="tester")
    if with_original:
        cases.add("fall", original(root, "offen", TEXT).sha256, role="source", label="Quelle", authority=AUTHORITY,
                  actor="tester", found_by=FoundBy.of("manual"))
    subject = cases.output_subject("fall")
    subject.made_from()
    assert len(subject.facts(ctx, AUTHORITY).originals) == (1 if with_original else 0)
    return ctx, subject


def _decide(ctx, subject, way):
    return protection.decide_output(ctx, AUTHORITY, subject, way, PURPOSE, files=FILES, target="/x/ziel",
                                    operation=uuid.uuid4().hex)


@pytest.mark.parametrize("damage", sorted(DAMAGE))
@pytest.mark.parametrize("where", ["own", "public"])
@pytest.mark.parametrize("way", list(Output))
@pytest.mark.parametrize("with_original", [True, False], ids=["an original", "no original"])
def test_block_data_that_cannot_be_read_refuses_every_output(root, way, where, damage, with_original):  # noqa: F811
    ctx, subject = _subject(root, with_original)
    protection.withdraw(_decide(ctx, subject, way))                    # readable block data: permitted
    DAMAGE[damage]((ctx.directory if where == "own" else ctx.root) / blocks.KNOWLEDGE_DATABASE)
    assert CANNOT_BE_READ in refusal(lambda: _decide(ctx, subject, way))

"""The child processes of ``test_flow_model_kill`` (K4 §5.3): a checker run on the draft of a flowing text that
ends itself hard (SIGKILL) at a named place of the one write (``Articles.store_model_result``), and a second
process that writes to the same knowledge database meanwhile. Run as a script::

    flow_model_children.py checker <store> <when>      when: before | marked | after | never
    flow_model_children.py writer <store> <stop file>

The network is replaced below the guard (``flow_model_helpers``); nothing here reaches one."""

import os
import signal
import sqlite3
import sys
import time

from open_intelligence import cli_common
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import flowroles
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

from flow_model_helpers import ACTOR, OPS, Net, answer, hints, local

WRITER_SECONDS = 120        # the writer ends by itself after this, whatever the test does (no child is left behind)
HINTS = hints({"position": 2, "kind": "kritik", "explanation": "Zu allgemein."},
              {"position": 3, "kind": "ohne_beleg", "explanation": "Ohne Beleg.", "replacement": "Ein belegter Satz."})


def articles_of(root: str) -> Articles:
    ctx = cli_common.context(root, "alpha")
    return Articles(KnowledgeStore(ctx, cli_common.operator_authority(ACTOR, OPS)))


def die() -> None:
    os.kill(os.getpid(), signal.SIGKILL)


def checker(root: str, when: str) -> None:
    articles = articles_of(root)
    Net([answer(HINTS)]).install()
    real_use, real_propose = protection.use_run, KnowledgeStore.propose

    def use_run(ctx, run, by, *, ledger):
        if when == "before":            # the run and its proposals are written, nothing is committed or marked
            die()
        real_use(ctx, run, by, ledger=ledger)
        if when == "marked":            # the proof is marked as used, the commit has not come
            die()

    def propose(self, *args, **kwargs):
        done = real_propose(self, *args, **kwargs)
        if when == "after" and kwargs.get("also") is not None:      # right after the commit of the one write
            die()
        return done
    protection.use_run = use_run
    KnowledgeStore.propose = propose
    made = flowroles.check_draft(articles, "text", local(), actor=ACTOR, env={})
    print("DONE", made["run"], len(made["proposals"]), flush=True)


def writer(root: str, stop: str) -> None:
    """A comment per transaction on the same article until the stop file stands; each commit is reported."""
    articles = articles_of(root)
    number, end = 0, time.monotonic() + WRITER_SECONDS
    while not os.path.exists(stop) and time.monotonic() < end:
        try:
            articles.comment("text", f"Notiz {number + 1}", actor="zweite")
        except (KnowledgeError, StoreError, sqlite3.OperationalError):
            continue                    # the database was busy: the same comment once more
        number += 1
        print("W", number, flush=True)
    print("END", number, flush=True)


if __name__ == "__main__":
    {"checker": checker, "writer": writer}[sys.argv[1]](*sys.argv[2:])

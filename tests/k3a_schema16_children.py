"""A process that opens a knowledge database and is killed in the middle of its schema migration (K3a, schema
step 16), importable by name so that a spawned process can run it (``test_k3a_schema16``).

``killed_at`` opens the knowledge store of a workspace exactly as the application does. Before that it wraps
``sqlite3.connect`` for the one database file: every statement of the connection is looked at, and the process
kills itself (SIGKILL: no rollback, no close, nothing of Python runs any more) right **before** the first
statement inside a write transaction that contains ``marker``. A process that never meets the marker ends
normally with code 0."""

import os
import signal
import sqlite3


def killed_at(root: str, workspace: str, marker: str) -> None:
    from open_intelligence.cli_common import context
    from open_intelligence.knowledge.store import KnowledgeStore
    from protection_fixtures import AUTHORITY

    # This process is about the step to 16 alone, as the tests that start it (their ``held_at_16`` does not reach a
    # spawned process): the step to 17 (#204) does not run here.
    from open_intelligence.knowledge import store as knowledge_store
    knowledge_store.SCHEMA_VERSION = 16

    ctx = context(root, workspace)
    path = str(ctx.directory / "wissen.sqlite3")
    real = sqlite3.connect

    class Watched(sqlite3.Connection):
        def execute(self, sql, *parameters):
            if self.in_transaction and marker in " ".join(sql.split()):
                os.kill(os.getpid(), signal.SIGKILL)
            return super().execute(sql, *parameters)

    def connect(database, *args, **kwargs):
        if str(database) == path:
            kwargs.setdefault("factory", Watched)
        return real(database, *args, **kwargs)
    sqlite3.connect = connect
    with KnowledgeStore(ctx, AUTHORITY)._db():
        pass

"""#171, #169: several **processes** that open the same SQLite database at the same moment create or migrate it
exactly once, and none of them fails.

The thread tests (``test_document_index_init``, ``test_store_schema_concurrency``) share one interpreter and one
SQLite library instance; here every opener is a process of its own (``spawn``: a fresh interpreter, its own
connections and file locks), as two commands or a command and the Redaktion are. For every database the
processes wait for each other at a barrier and then open it; afterwards the database must be at its current
version, intact, and (for a database an older version wrote) hold every old row exactly once."""

import multiprocessing

import pytest

import schema_children
from schema_children import KINDS, LEGACY, check, prepare

SPAWN = multiprocessing.get_context("spawn")
PROCESSES = 4
ROUNDS = 5


def open_at_once(tasks) -> list[str]:
    """Open every task's database from PROCESSES processes at the same moment; all their failures."""
    barrier, results = SPAWN.Barrier(PROCESSES), SPAWN.Queue()
    processes = [SPAWN.Process(target=schema_children.child, args=(tasks, barrier, results))
                 for _ in range(PROCESSES)]
    for process in processes:
        process.start()
    errors = [error for _ in processes for error in results.get(timeout=180)]
    for process in processes:
        process.join(30)
        assert process.exitcode == 0
    return errors


def tasks_for(tmp_path, legacy: bool) -> list:
    tasks = []
    for attempt in range(ROUNDS):
        for kind in (LEGACY if legacy else KINDS):
            root = tmp_path / f"{kind}-{attempt}"
            prepare(root, kind, legacy)
            tasks.append((root, kind, legacy))
    return tasks


def test_processes_create_every_new_store_exactly_once(tmp_path):
    """Initialization: document index, entity store, original store, case store and knowledge store, new."""
    tasks = tasks_for(tmp_path, legacy=False)
    assert open_at_once(tasks) == []
    for root, kind, legacy in tasks:
        check(root, kind, legacy)


def test_processes_migrate_every_older_store_exactly_once(tmp_path):
    """Migration: index format 1, graph format 1, original store format 1, cases version 1 and knowledge
    version 4, each with rows; every old row is there once afterwards and no step ran twice (a second run
    of a step fails on its own tables or would copy rows again)."""
    tasks = tasks_for(tmp_path, legacy=True)
    assert open_at_once(tasks) == []
    for root, kind, legacy in tasks:
        check(root, kind, legacy)


def test_a_process_that_opens_again_changes_nothing(tmp_path):
    """After the parallel creation and migration, further openers find the current version and write nothing."""
    tasks = [(tmp_path / f"{kind}-{int(legacy)}", kind, legacy) for legacy in (False, True) for kind in KINDS]
    for root, kind, legacy in tasks:
        prepare(root, kind, legacy)
    assert open_at_once(tasks) == []
    before = {str(root): schema_children.path_of(root, kind, legacy).read_bytes() for root, kind, legacy in tasks}
    assert open_at_once(tasks) == []
    for root, kind, legacy in tasks:
        check(root, kind, legacy)
        assert schema_children.path_of(root, kind, legacy).read_bytes() == before[str(root)], (kind, legacy)


@pytest.mark.parametrize("kind", KINDS)
def test_the_helpers_check_what_they_claim(tmp_path, kind):
    """The fixture of an older version really is older, and ``check`` refuses it until it is opened."""
    prepare(tmp_path, kind, True)
    with pytest.raises(AssertionError):
        check(tmp_path, kind, True)
    schema_children.open_store(tmp_path, kind, True)
    check(tmp_path, kind, True)

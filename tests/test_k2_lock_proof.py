"""K2, A5 of #192 (L30): the proof that the deletion lock is held, bound to store, process, thread and lock.

``holds_deletion_lock`` is what ``read_run``, ``use_run`` and the erasure context ask; it never takes the lock.
A bare context variable would say "held" for another store, in a thread with a copied context, in an asyncio
task run after the release and in a forked child (shown by the prototype of supplement A); the bound proof says
"not held" in each of them."""

import asyncio
import contextvars
import os
import threading

import pytest

from open_intelligence.data.scope import deletion_lock, holds_deletion_lock


def test_held_only_in_this_thread_for_this_store_and_in_the_kind_taken(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert not holds_deletion_lock(a)
    with deletion_lock(a, exclusive=False):
        assert holds_deletion_lock(a) and not holds_deletion_lock(a, exclusive=True)
        assert not holds_deletion_lock(b)
    with deletion_lock(a, exclusive=True):
        assert holds_deletion_lock(a, exclusive=True) and holds_deletion_lock(a)
    assert not holds_deletion_lock(a)


def test_not_held_in_another_thread_with_or_without_a_copied_context(tmp_path):
    seen = {}
    with deletion_lock(tmp_path, exclusive=False):
        plain = threading.Thread(target=lambda: seen.update(plain=holds_deletion_lock(tmp_path)))
        plain.start(), plain.join()
        copied = contextvars.copy_context()
        thread = threading.Thread(target=lambda: copied.run(lambda: seen.update(copied=holds_deletion_lock(tmp_path))))
        thread.start(), thread.join()
    assert seen == {"plain": False, "copied": False}


def test_not_held_in_a_task_that_runs_after_the_release(tmp_path):
    async def later():
        await asyncio.sleep(0.01)
        return holds_deletion_lock(tmp_path)
    loop = asyncio.new_event_loop()
    try:
        with deletion_lock(tmp_path, exclusive=False):
            task = loop.create_task(later())            # copies the context while the lock is held
        assert loop.run_until_complete(task) is False
    finally:
        loop.close()


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork")
def test_not_held_in_a_forked_child(tmp_path):
    with deletion_lock(tmp_path, exclusive=False):
        read, write = os.pipe()
        pid = os.fork()
        if pid == 0:                                    # the child inherits the descriptor and the context
            os.write(write, b"1" if holds_deletion_lock(tmp_path) else b"0")
            os._exit(0)
        os.waitpid(pid, 0)
        assert os.read(read, 1) == b"0"
        os.close(read), os.close(write)


def test_not_held_once_the_lock_file_is_another_file(tmp_path):
    with deletion_lock(tmp_path, exclusive=False):
        lock = tmp_path / ".deletion.lock"
        lock.unlink()
        lock.write_text("")                             # someone replaced it: the descriptor is no longer that file
        assert not holds_deletion_lock(tmp_path)

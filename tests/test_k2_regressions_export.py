"""K2, finding N5 (#192): the preflight and the record of an export write while a deletion may run.

``Exporter.preflight`` writes verifications and ``Exporter.export`` records the export; ADR-080 (6.3) demands that
every write of derived content checks under the shared deletion lock that its originals are still held. On the
starting point ``3d3cc43`` neither takes the lock, so both finish while a deletion holds it exclusively. Marked
``xfail(strict=True)`` until K2 connects them (see ``tests/test_k2_regressions.py``)."""

import threading

import pytest

from open_intelligence.data.scope import deletion_lock
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)

not_yet = pytest.mark.xfail(strict=True, reason="K2: this write does not take the deletion lock yet")


def _finishes_while_a_deletion_holds_the_lock(root, work) -> bool:
    finished, errors = threading.Event(), []

    def run():
        try:
            work()
        except Exception as error:   # noqa: BLE001 - reported below
            errors.append(error)
        finally:
            finished.set()
    with deletion_lock(root, exclusive=True):
        worker = threading.Thread(target=run)
        worker.start()
        meanwhile = finished.wait(1.0)
    worker.join(30)
    assert errors == []
    return meanwhile


@not_yet
def test_n5_the_preflight_waits_for_a_running_deletion(setup, root):
    review_and_approve(setup)
    assert not _finishes_while_a_deletion_holds_the_lock(
        root, lambda: setup["exporter"].preflight("bericht", purpose=PURPOSE))


@not_yet
def test_n5_an_export_is_not_recorded_while_a_deletion_holds_the_lock(setup, root, tmp_path):
    review_and_approve(setup)
    assert not _finishes_while_a_deletion_holds_the_lock(
        root, lambda: setup["exporter"].export("bericht", tmp_path / "export", purpose=PURPOSE, actor="jutta"))

"""K2, L25 for the report export (#192, 5.2, 5.3; review of check point 2): a report exported with ``--out-dir``.

The staging of the export is made before anything is collected. A deletion while the report is made refuses
its release, nothing reaches the target, the staging is removed, the deletion is finished once the report has
ended, and no wording of the deleted original is anywhere in the store afterwards. The lock order is held: the
report leaves the shared deletion lock it writes its record under before its release takes the target lock and
then the deletion lock itself."""

import contextlib
import threading

import pytest

from open_intelligence.acquisition.deletion import delete_original, pending, purge_pending
from open_intelligence.cli_common import context
from open_intelligence.data import output, scope as scopes
from open_intelligence.reports import cli as report_cli, pipeline
from test_documents import AUTHORITY, no_network, process, root, store  # noqa: F401 (fixtures)
from test_reports import HTML, QUESTION, run, setup  # noqa: F401 (fixture)

WORDING = "Bei 76 Fällen wurde Kapitalertragsteuer"     # stands in HTML, the original the report quotes


def files_holding(root, needle: str) -> list[str]:
    data = needle.encode()
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and data in p.read_bytes())


def retrieval_of(root, needle: bytes):
    ctx = context(root, None)
    return next(r for r in ctx.originals().list(authority=AUTHORITY)
                if needle in ctx.originals().read(r.retrieval_id, authority=AUTHORITY)[1])


@pytest.mark.parametrize("deleted", ["another original", "the original the report quotes"])
def test_l25_a_deletion_while_the_report_is_made_refuses_its_export_and_leaves_no_wording(setup, tmp_path,
                                                                                            monkeypatch, capsys,
                                                                                            deleted):
    root, _ = setup
    ctx = context(root, None)
    if deleted == "another original":
        target = store(root, None, b"<p>Ein anderes Dokument ohne Bezug zur Frage.</p>", name="anders.html")
    else:
        target = retrieval_of(root, HTML)
    real, done = pipeline.compose, []

    def compose_then_delete(*args, **kwargs):          # in the middle: passages collected, the model asked
        text = real(*args, **kwargs)
        done.append(delete_original(ctx, AUTHORITY, target.retrieval_id, actor="tester"))
        return text
    out = tmp_path / "bericht"
    with monkeypatch.context() as patched:            # only this patch; the model set-up of ``setup`` stays
        patched.setattr(pipeline, "compose", compose_then_delete)
        code = run(root, QUESTION, "--out-dir", str(out))
    err = capsys.readouterr().err
    assert done, "the deletion was not reached while the report was made"
    # refused: by the release (the deletion identity changed), for the quoted original already by the check of the
    # report's originals before it (#163), or (since work package 3) already when the proof of the report's model
    # run is recorded (E-1 point 4: a deletion since the run began); every way before anything reaches the target
    assert code != 0 and ("was deleted while this output was being made" in err
                          or "was deleted or restricted while it was written" in err
                          or "was deleted while this run was made" in err), err
    assert not out.exists()
    assert [p.name for p in (root / output.STAGING).iterdir() if not p.name.startswith(".ziel-")] == []
    assert not done[0].complete and len(pending(root)) == 1     # it waited for the report's running staging
    assert [r.complete for r in purge_pending(ctx, AUTHORITY, actor="tester")] == [True]
    if deleted == "the original the report quotes":
        assert files_holding(root, WORDING) == [], "the wording of the deleted original stays in the store"
    again = tmp_path / "danach"
    assert run(root, QUESTION, "--out-dir", str(again)) in (0, 1, 3) and (again / "report.json").is_file()
    if deleted == "the original the report quotes":     # no wording comes back: not in the store, not in the new report
        assert files_holding(root, WORDING) == []
        assert WORDING not in (again / "report.json").read_text(encoding="utf-8")


def test_l25_the_report_export_keeps_the_lock_order(setup, tmp_path, monkeypatch):
    """Rank 2 (target) is never waited for while the report holds rank 3 (deletion lock); in the release the
    target lock comes before the shared deletion lock."""
    root, _ = setup
    events, held = [], threading.local()
    real_lock, real_target = scopes.deletion_lock, output.Staging._target_lock

    @contextlib.contextmanager
    def deletion_lock(where, *, exclusive):
        events.append(("deletion lock", "enter", "exclusive" if exclusive else "shared"))
        held.depth = getattr(held, "depth", 0) + 1
        try:
            with real_lock(where, exclusive=exclusive):
                yield
        finally:
            held.depth -= 1
            events.append(("deletion lock", "exit", ""))

    @contextlib.contextmanager
    def target_lock(self, resolved):
        events.append(("target lock", "enter", f"deletion lock held: {getattr(held, 'depth', 0)}"))
        with real_target(self, resolved):
            yield
        events.append(("target lock", "exit", ""))
    with monkeypatch.context() as patched:
        patched.setattr(report_cli, "deletion_lock", deletion_lock)
        patched.setattr(output, "deletion_lock", deletion_lock)
        patched.setattr(output.Staging, "_target_lock", target_lock)
        assert run(root, QUESTION, "--out-dir", str(tmp_path / "bericht")) in (0, 3)
    targets = [i for i, e in enumerate(events) if e[:2] == ("target lock", "enter")]
    assert len(targets) == 1, events
    assert events[targets[0]][2] == "deletion lock held: 0", events      # no deletion lock held while waiting
    after = events[targets[0] + 1:]
    assert after[0] == ("deletion lock", "enter", "shared"), events       # then rank 3, inside the release

"""K2, work package 2 (#192, section 5; ADR-079 amendment K2, E-3): outputs and deletions.

- L25: every way out ends without output when any original of the store is deleted after its staging (or, for a
  response, its deletion identity) was taken, whether or not the deleted original was part of it; and every way
  takes its staging before it reads (a static check over the source).
- L16: deletions before, during and after an output; a release that holds its locks makes a deletion wait; a
  deletion that waits does not hold up another output's shared lock (U1).
- L20: what a deletion removes of the staging and what it leaves: running stagings and foreign external
  directories stay, orphaned internal stagings go.
- L26: the order in which the parts of a staging are removed; an interruption after any part leaves every later
  part, and the next run removes the rest.
- N21: an output bound to a case is refused after the case is deleted and made again under the same name, also
  where the case is used indirectly (source marks of an article bound at its approval).
"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import threading

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original, pending, purge_pending
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output, originals_subject
from open_intelligence.data.scope import WorkspaceRegistry, deletion_identity, deletion_lock
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)
from test_k1_file_ways import article, knowledge_cli_run, nothing_left, workspace
from test_k1_regressions import WAYS, a_case, rep

DELETED_MEANWHILE = "was deleted while this"


def unrelated(ctx):
    """An original of the same store that no output here uses."""
    return rep.put(ctx, "Ein Dokument, das mit keiner Ausgabe zu tun hat. " * 3, "fremd.txt", "lobbyregister")


@contextmanager
def deletion_after_staging(ctx, retrieval_id):
    """Right after any staging of the store is made (before anything is read for it), an original is deleted."""
    real, done = output.Staging.__init__, []

    def init(self, staged_ctx):
        real(self, staged_ctx)
        if not done:
            done.append(delete_original(ctx, rep.AUTH, retrieval_id, actor=rep.ACTOR))
    output.Staging.__init__ = init
    try:
        yield done
    finally:
        output.Staging.__init__ = real


@contextmanager
def deletion_after_begin(ctx, retrieval_id):
    real, done = output.begin, []

    def begin(begun_ctx):
        since = real(begun_ctx)
        if not done:
            done.append(delete_original(ctx, rep.AUTH, retrieval_id, actor=rep.ACTOR))
        return since
    output.begin = begin
    try:
        yield done
    finally:
        output.begin = real


def finished_afterwards(ctx):
    """The deletion waited for the output (its staging was running); once that ended, it is finished."""
    assert len(pending(ctx.root)) == 1
    assert [r.complete for r in purge_pending(ctx, rep.AUTH, actor=rep.ACTOR)] == [True]


# -- L25: every way out --------------------------------------------------------------------------------

@pytest.mark.parametrize("way", sorted(WAYS))
def test_l25_a_way_of_a_case_or_an_original_ends_without_output_after_a_deletion(tmp_path, way):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    out = tmp_path / "aus"
    with deletion_after_staging(ctx, other.retrieval_id) as done:
        code, line = rep.quiet(*WAYS[way](store, "offen", out, letter, order))
    assert done, f"{way}: no staging was made"
    nothing_left(store, tmp_path, out)
    assert code != 0 and DELETED_MEANWHILE in line, f"{way}: exit {code}, {line}"
    finished_afterwards(ctx)
    code, line = rep.quiet(*WAYS[way](store, "offen", out, letter, order))   # made again, it goes out
    assert code == 0, f"{way}: {line}"


@pytest.mark.parametrize("command, name", [("preview", "seite.html"), ("export", "fassung.md")])
def test_l25_preview_and_working_copy_end_without_output_after_a_deletion(tmp_path, command, name):
    store, ctx, _, _, _, _ = article(tmp_path)
    other = unrelated(ctx)
    out = tmp_path / "aus" / name if command == "preview" else tmp_path / name
    with deletion_after_staging(ctx, other.retrieval_id) as done:
        code, text = knowledge_cli_run(store, "article", command, "bericht", "--out", str(out))
    assert done and code != 0 and DELETED_MEANWHILE in text and not out.exists(), text
    finished_afterwards(ctx)


@pytest.mark.parametrize("download", ["preview", "working copy"])
def test_l25_a_download_ends_without_response_after_a_deletion(tmp_path, download):
    store, ctx, knowledge, articles, _, _ = article(tmp_path)
    other = unrelated(ctx)
    from open_intelligence.knowledge.export import Exporter
    make = (lambda: Exporter(articles).preview_response("bericht")) if download == "preview" \
        else (lambda: articles.markdown_response("bericht"))
    with deletion_after_begin(ctx, other.retrieval_id) as done:
        with pytest.raises(KnowledgeError, match=DELETED_MEANWHILE):
            make()
    assert done and pending(ctx.root) == []          # a response holds no staging: the deletion finished at once
    assert make()                                    # made again, it is decided


@pytest.mark.parametrize("kind", ["article", "collection"])
def test_l25_a_released_export_ends_without_output_and_record_after_a_deletion(setup, tmp_path, kind):
    s = setup
    review_and_approve(s)
    other = unrelated(s["ctx"])
    out = tmp_path / "export"
    if kind == "article":
        run = lambda: s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")  # noqa: E731
        table = "exports"
    else:
        from open_intelligence.knowledge.collections import Collections
        collections = Collections(s["articles"])
        collections.create("mappe", title="Mappe", kind="dossier", actor="jutta")
        collections.save("mappe", [("bericht", 1)], actor="jutta")
        collections.approve("mappe", purpose=PURPOSE, note="geprüft", actor="anna")
        run = lambda: collections.export("mappe", out, purpose=PURPOSE, actor="jutta")  # noqa: E731
        table = "collection_exports"
    with deletion_after_staging(s["ctx"], other.retrieval_id) as done:
        with pytest.raises((ExportError, KnowledgeError, StoreError)) as refused:
            run()
    assert done and not out.exists()
    assert DELETED_MEANWHILE in str(refused.value) or any(DELETED_MEANWHILE in o for o in
                                                          getattr(refused.value, "obstacles", []))
    with s["knowledge"]._db() as db:
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    finished_afterwards(s["ctx"])
    assert run()["export"]


def test_l25_the_ftm_export_ends_without_output_after_a_deletion(tmp_path, capsys):
    from test_graph import _stored
    from open_intelligence.acquisition.common import public_restrictions as allowed
    from open_intelligence.graph import cli as graph_cli
    _, _, ids, common = _stored(tmp_path, lambda provider: allowed())
    assert graph_cli.main(["import", *ids.values(), *common]) == 0
    ctx = cli_common.context(str(tmp_path / "store"), None)
    other = rep.put(ctx, "Ein öffentliches Dokument ohne Bezug. " * 3, "fremd.txt", "lobbyregister")
    out = tmp_path / "ftm"
    with deletion_after_staging(ctx, other.retrieval_id) as done:
        code = graph_cli.main(["export-ftm", "--output", str(out), *common])
    assert done and code != 0 and not out.exists()
    assert DELETED_MEANWHILE in capsys.readouterr().err
    finished_afterwards(ctx)


def test_l25_every_way_out_makes_its_staging_or_takes_its_identity_before_it_reads():
    """Static: in every function of the package that releases a staging or answers a response, the staging is
    made (``output.staging``) or the identity taken (``output.begin``) before any other call of the function, but
    for checks of the arguments that read nothing. Listed exceptions say why."""
    import ast
    package = Path(output.__file__).resolve().parents[1]
    makers = {"staging", "begin"}
    found, problems = [], []
    for path in sorted(package.rglob("*.py")):
        relative = str(path.relative_to(package))
        if relative == "data/output.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            calls = [c for c in ast.walk(function) if isinstance(c, ast.Call)]
            releases = [c for c in calls if getattr(c.func, "attr", None) in ("release", "respond")
                        and "output" in ast.unparse(c.func) or getattr(c.func, "attr", None) == "release"
                        and "stage" in ast.unparse(c.func)]
            if not releases:
                continue
            made = [c for c in calls if getattr(c.func, "attr", None) in makers
                    and ast.unparse(c.func).startswith("output.")]
            found.append(f"{relative}:{function.name}")
            if not made and "stage" not in [a.arg for a in function.args.args + function.args.kwonlyargs]:
                problems.append(f"{relative}:{function.name}: releases without making its staging or taking "
                                "the identity, and is given no staging")
    assert problems == []
    assert len(found) >= 11, found


# -- L16: deletions before, during and after an output -------------------------------------------------

def put_out(root, workspace_name, sha, target):
    ctx = cli_common.context(str(root), workspace_name)
    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text("<p>Seite</p>", encoding="utf-8")
        return stage.release(rep.AUTH, originals_subject([sha]), Output.INTERNAL, "Ansicht", target)


def test_l16_no_output_starts_while_a_deletion_is_open(tmp_path, monkeypatch):
    from open_intelligence.acquisition import deletion
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    monkeypatch.setattr(deletion, "_temporaries", lambda c: (_ for _ in ()).throw(OSError("simulated")))
    assert not delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR).complete
    monkeypatch.undo()
    with pytest.raises(StoreError, match="not finished"):
        put_out(store, "offen", letter.sha256, tmp_path / "aus")
    with pytest.raises(StoreError, match="not finished"):
        output.begin(ctx)
    purge_pending(ctx, rep.AUTH, actor=rep.ACTOR)
    assert put_out(store, "offen", letter.sha256, tmp_path / "aus")["files"]


def test_l16_a_deletion_while_the_content_is_written_refuses_the_release_and_waits_for_the_staging(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    target = tmp_path / "aus"
    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text("<p>Seite</p>", encoding="utf-8")
        result = delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR)
        assert not result.complete and "running output" in json.dumps(result.as_dict())
        with pytest.raises(StoreError, match=DELETED_MEANWHILE) as refused:
            stage.release(rep.AUTH, originals_subject([letter.sha256]), Output.INTERNAL, "Ansicht", target)
        assert refused.value.output == output.NOT_PLACED
    assert not target.exists()
    finished_afterwards(ctx)


def test_l16_a_deletion_waits_while_a_release_holds_its_locks_and_the_output_goes_out_whole(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    target = tmp_path / "aus"
    holding, go, finished = threading.Event(), threading.Event(), threading.Event()
    results = {}

    def deleting():
        holding.wait(10)
        results["deletion"] = delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR)
        finished.set()
    worker = threading.Thread(target=deleting)
    worker.start()
    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text("<p>Seite</p>", encoding="utf-8")
        with stage.locked(target):
            holding.set()
            assert not finished.wait(0.5), "the deletion ran while the release held the shared deletion lock"
            results["record"] = stage.release(rep.AUTH, originals_subject([letter.sha256]), Output.INTERNAL,
                                              "Ansicht", target)
    worker.join(10)
    assert (target / "index.html").read_text() == "<p>Seite</p>" and results["record"]["files"]
    assert results["deletion"].complete                     # after the release its staging was gone already


def test_l16_a_waiting_deletion_does_not_hold_up_a_release_that_has_begun(tmp_path):
    """U1: a release that waits for the shared lock while a deletion waits for the exclusive one, with another
    holder of the shared lock: no deadlock; both end."""
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    done = {}

    def deleting():
        done["deletion"] = delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR)

    def releasing():
        try:
            done["output"] = put_out(store, "offen", letter.sha256, tmp_path / "aus")
        except StoreError as error:
            done["output"] = error
    with deletion_lock(store, exclusive=False):
        deleter = threading.Thread(target=deleting)
        deleter.start()
        releaser = threading.Thread(target=releasing)
        releaser.start()
        releaser.join(0.5)
    deleter.join(20)
    releaser.join(20)
    assert not deleter.is_alive() and not releaser.is_alive()
    assert "deletion" in done and "output" in done


def test_l16_after_the_output_is_placed_nothing_of_it_is_left_in_the_store(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    put_out(store, "offen", letter.sha256, tmp_path / "aus")
    result = delete_original(ctx, rep.AUTH, letter.retrieval_id, actor=rep.ACTOR)
    assert result.complete
    assert [p.name for p in (store / output.STAGING).iterdir() if not p.name.startswith(".ziel-")] == []


def test_l16_a_response_begun_before_a_deletion_is_refused_and_one_after_it_is_decided(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    since = output.begin(ctx)
    delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR)
    with pytest.raises(StoreError, match=DELETED_MEANWHILE):
        output.respond(ctx, rep.AUTH, originals_subject([letter.sha256]), Output.INTERNAL, "Ansicht", b"x",
                       since=since)
    assert output.respond(ctx, rep.AUTH, originals_subject([letter.sha256]), Output.INTERNAL, "Ansicht", b"x",
                          since=output.begin(ctx))[0] == b"x"


# -- L20: running and foreign stagings stay, orphaned internal ones go ------------------------------------

def ended(ctx, text):
    stage = output.Staging(ctx)
    (stage.path / "index.html").write_text(text, encoding="utf-8")
    import fcntl
    fcntl.flock(stage._lock, fcntl.LOCK_UN)
    os.close(stage._lock)
    stage._lock = None
    return stage


def test_l20_a_deletion_leaves_running_and_foreign_ones_and_removes_orphaned_internal_ones(tmp_path):
    store = workspace(tmp_path)
    WorkspaceRegistry(store).create("andere", actor=rep.ACTOR, purpose="K2", protection="standard")
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other_ctx = cli_common.context(str(store), "andere")
    orphan = ended(ctx, "<p>verwaist</p>")
    orphan_other = ended(other_ctx, "<p>verwaist, anderer Bereich</p>")
    beside = tmp_path / "ziele"
    beside.mkdir()
    foreign = beside / f".bericht.unfertig-{'f' * 32}"           # looks alike, recorded by nobody
    foreign.mkdir()
    (foreign / "inhalt.html").write_text("fremd")
    with output.staging(other_ctx) as running:                    # running, another workspace
        (running.path / "index.html").write_text("<p>läuft</p>")
        result = delete_original(ctx, rep.AUTH, letter.retrieval_id, actor=rep.ACTOR)
        assert not result.complete                                # waits for the running one
        assert (running.path / "index.html").read_text() == "<p>läuft</p>"
        assert not orphan.directory.exists() and not orphan_other.directory.exists()
        assert (foreign / "inhalt.html").read_text() == "fremd"
    finished_afterwards(ctx)
    assert (foreign / "inhalt.html").read_text() == "fremd"


def test_l20_an_external_directory_that_is_not_the_stagings_own_is_left_and_keeps_the_deletion_open(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    stage = ended(ctx, "<p>verwaist</p>")
    beside = tmp_path / "ziele"
    beside.mkdir()
    hidden = beside / f".bericht.unfertig-{stage.uid}"
    hidden.mkdir()                                                # no marker file of the output: not its own
    (hidden / "inhalt.html").write_text("bleibt")
    info = os.stat(hidden)
    (store / output.STAGING / f"{stage.uid}.ziel").write_text(json.dumps(
        {"parent": str(beside), "name": hidden.name, "device": info.st_dev, "inode": info.st_ino}))
    result = delete_original(ctx, rep.AUTH, letter.retrieval_id, actor=rep.ACTOR)
    assert not result.complete and "marker" in json.dumps(result.as_dict())
    assert (hidden / "inhalt.html").read_text() == "bleibt"
    assert (store / output.STAGING / f"{stage.uid}.ziel").exists()      # the record stays while it may matter


# -- L26: the order in which a staging is removed ---------------------------------------------------------

PARTS = ["hidden directory", "record (.ziel)", "staging directory", "identity (.epoche)", "lock"]
# After an interruption at the synchronisation following each part: which parts are still there. Two chains
# (#192 5.5, as precised at check point 2): outside the store the hidden directory, then its record; inside the
# store the staging directory, then its identity; the lock only when both are done. The part whose
# synchronisation failed is unlinked already, but not proven, so its chain stops there and the lock stays.
AFTER_STOP = {
    0: [False, True, False, False, True],     # hidden directory not proven: its record stays, the inside goes on
    1: [False, False, False, False, True],    # record not proven: the lock stays, the next run proves it
    2: [False, False, False, True, True],     # staging directory not proven: its identity stays
    3: [False, False, False, False, True],    # identity not proven: the lock stays
    4: [False, False, False, False, False],   # lock removed, its synchronisation not proven: reported
}


@pytest.mark.parametrize("stop", sorted(AFTER_STOP))
def test_l26_an_interruption_after_any_part_leaves_what_its_chain_still_needs_and_the_next_run_removes_the_rest(
        tmp_path, monkeypatch, stop):
    store = workspace(tmp_path)
    ctx, _, _, _ = a_case(store, "offen", tmp_path)
    stage = ended(ctx, "<p>verwaist</p>")
    beside = tmp_path / "ziele"
    beside.mkdir()
    hidden = beside / f".bericht.unfertig-{stage.uid}"
    hidden.mkdir()
    (hidden / f".oi-ausgabe-{stage.uid}").write_text("")
    info = os.stat(hidden)
    root = store / output.STAGING
    (root / f"{stage.uid}.ziel").write_text(json.dumps(
        {"parent": str(beside), "name": hidden.name, "device": info.st_dev, "inode": info.st_ino}))
    parts = [hidden, root / f"{stage.uid}.ziel", root / stage.uid, root / f"{stage.uid}.{output.EPOCH}",
             root / f"{stage.uid}.lock"]
    count, real_sync = [], output._sync

    def sync(directory):                      # the synchronisation after each part; the interruption comes there
        count.append(directory)
        if len(count) == stop + 1:
            raise OSError(5, "simulated interruption")
        real_sync(directory)
    monkeypatch.setattr(output, "_sync", sync)
    real_remove_recorded = output._remove_recorded

    def remove_recorded(record, uid):         # the hidden directory's synchronisation counts as the first
        removed = real_remove_recorded(record, uid)
        sync(beside)
        return removed
    monkeypatch.setattr(output, "_remove_recorded", remove_recorded)
    swept = output.sweep(ctx)
    monkeypatch.undo()
    assert swept.left, "the interruption was not reported"
    assert [p.exists() for p in parts] == AFTER_STOP[stop], PARTS[stop]
    swept = output.sweep(ctx)
    assert swept.left == [] and not any(p.exists() for p in parts)


# -- N21: a case deleted and made again under the same name ----------------------------------------------

def test_n21_a_running_output_of_a_case_is_refused_after_the_case_is_made_again_under_its_name(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, law, _ = a_case(store, "offen", tmp_path)
    cases = CaseStore(ctx)
    members = cases.members("f")
    target = tmp_path / "aus"
    with output.staging(ctx) as stage:
        subject = cases.output_subject("f")
        subject.made_from()
        (stage.path / "index.html").write_text("<p>Fall</p>")
        cases.delete("f", authority=rep.AUTH, actor=rep.ACTOR)
        cases.create("f", title="Ein anderer Fall gleichen Namens", actor=rep.ACTOR)
        for m in members:
            cases.add("f", m.sha256, role=m.role, label=m.label, authority=rep.AUTH, actor=rep.ACTOR,
                      found_by=FoundBy.of("manual"))
        with pytest.raises(StoreError) as refused:
            stage.release(rep.AUTH, subject, Output.THIRD_PARTY, "Weitergabe", target)
        assert refused.value.code == "protection" and refused.value.output == output.NOT_PLACED
    assert not target.exists() and protection.outstanding() == 0


def test_n21_source_marks_bound_at_approval_do_not_hold_for_a_case_made_again_under_the_same_name(setup):
    s = setup
    review_and_approve(s, case="f")
    cases = s["cases"]
    assert s["exporter"].preflight("bericht", purpose=PURPOSE, case="f")["obstacles"] == []
    members = cases.members("f")
    cases.delete("f", authority=s["knowledge"].authority, actor="jutta")
    cases.create("f", title="F", actor="jutta")
    for m in members:
        details = {k: m.found_by.get(k) for k in ("kind", "date") if m.found_by.get(k)}
        cases.add("f", m.sha256, role=m.role, label=m.label, authority=s["knowledge"].authority, actor="jutta",
                  found_by=FoundBy.of("manual", **details))
    obstacles = s["exporter"].preflight("bericht", purpose=PURPOSE, case="f")["obstacles"]
    assert any("deleted and made again" in o for o in obstacles), obstacles


# -- R2, R5: no way out without the deletion identity taken before ---------------------------------------------

def test_r2_a_response_without_the_identity_taken_before_is_refused(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    subject = originals_subject([letter.sha256])
    with pytest.raises(TypeError):
        output.respond(ctx, rep.AUTH, subject, Output.INTERNAL, "Ansicht", b"x")          # since is required
    for since in (None, (), ("a" * 32,), "x"):
        with pytest.raises(StoreError, match="taken before"):
            output.respond(ctx, rep.AUTH, subject, Output.INTERNAL, "Ansicht", b"x", since=since)
    assert protection.outstanding() == 0


def test_r5_compare_pages_are_put_out_only_from_the_staging_made_before_the_comparison(tmp_path):
    from open_intelligence.comparison import pages, run as comparison_run
    store = workspace(tmp_path)
    ctx, letter, law, order = a_case(store, "offen", tmp_path)
    result = comparison_run.run(comparison_run.load_order(order), actor=rep.ACTOR, ctx=ctx, authority=rep.AUTH)
    out = tmp_path / "aus"
    with pytest.raises(TypeError):
        pages.put_out(ctx, rep.AUTH, result, out, purpose="Ansicht")                       # stage is required
    with pytest.raises(StoreError, match="staging made before"):
        pages.put_out(ctx, rep.AUTH, result, out, purpose="Ansicht", stage=None)
    assert not out.exists()


def test_r5_no_way_out_offers_an_optional_staging_or_identity():
    """Static: no function of the package that puts content out takes a staging or an identity that may be left
    out (a default of None), so no caller can let it be made after the content."""
    import ast
    package = Path(output.__file__).resolve().parents[1]
    found = []
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for function in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            args = function.args
            named = args.args[len(args.args) - len(args.defaults):] if args.defaults else []
            pairs = list(zip(named, args.defaults)) + [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults)
                                                        if d is not None]
            for arg, default in pairs:
                if arg.arg in ("stage", "since") and isinstance(default, ast.Constant) and default.value is None:
                    found.append(f"{path.relative_to(package)}:{function.name}({arg.arg}=None)")
    # ``KnowledgeStore.propose`` puts nothing out (it stores into the knowledge layer); supplement A, A2, of #192
    # decides that it compares with the identity read when it begins if none is handed in. Its lock span and that
    # fallback are tested in ``test_k2_run_proofs.py`` (L27, L31). Every way out stays without an optional one.
    assert found == ["knowledge/store.py:propose(since=None)"], found


def test_r3_a_hidden_directory_whose_removal_was_not_proven_is_proven_by_the_next_run(tmp_path, monkeypatch):
    """The hidden directory outside the store is gone, its folder's synchronisation failed: the record stays, and
    the next run synchronises that folder (although nothing is left to remove) before the record goes."""
    store = workspace(tmp_path)
    ctx, _, _, _ = a_case(store, "offen", tmp_path)
    stage = ended(ctx, "<p>verwaist</p>")
    beside = tmp_path / "ziele"
    beside.mkdir()
    hidden = beside / f".bericht.unfertig-{stage.uid}"
    hidden.mkdir()
    (hidden / f".oi-ausgabe-{stage.uid}").write_text("")
    info = os.stat(hidden)
    record = store / output.STAGING / f"{stage.uid}.ziel"
    record.write_text(json.dumps({"parent": str(beside), "name": hidden.name, "device": info.st_dev,
                                  "inode": info.st_ino}))
    folder = os.stat(beside)
    real, synced = os.fsync, []

    def fsync(fd, fail=True):
        stat = os.fstat(fd)
        if (stat.st_dev, stat.st_ino) == (folder.st_dev, folder.st_ino):
            synced.append(True)
            if fail and len(synced) == 1:
                raise OSError(5, "simulated: removed, not synchronised")
        return real(fd)
    monkeypatch.setattr(output.os, "fsync", fsync)
    first = output.sweep(ctx)
    assert not hidden.exists() and record.exists() and first.left
    swept = output.sweep(ctx)
    monkeypatch.undo()
    assert len(synced) >= 2, "the next run did not synchronise the folder the hidden directory was in"
    assert swept.left == [] and not record.exists()


# -- L29: the deletion identifier through stops, losses and restores, with running outputs ------------------------

def _running(ctx, target):
    stage = output.Staging(ctx)
    (stage.path / "index.html").write_text("<p>Seite</p>", encoding="utf-8")
    return stage


def _release_refused(stage, sha, target):
    with pytest.raises((StoreError, Exception)) as refused:
        stage.release(rep.AUTH, originals_subject([sha]), Output.INTERNAL, "Ansicht", target)
    stage.discard()
    assert not target.exists()
    return str(refused.value)


@pytest.mark.parametrize("stop", ["after the journal entry", "after the new file, before its folder is synchronised"])
def test_l29_a_deletion_stopped_while_renewing_releases_no_output_that_began_before(tmp_path, monkeypatch, stop):
    from open_intelligence.acquisition import deletion as deletion_module
    from open_intelligence.data import scope as scopes
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    other = unrelated(ctx)
    stage = _running(ctx, tmp_path / "aus")
    real_renew, real_sync = scopes.renew_deletion_identity, scopes.fsync_directory
    if stop == "after the journal entry":
        monkeypatch.setattr(deletion_module, "renew_deletion_identity",
                            lambda *a, **k: (_ for _ in ()).throw(KeyboardInterrupt("ends before the new file")))
    else:
        def sync(directory):
            if Path(directory).name == scopes.IDENTIFIER_DIRECTORY:
                raise KeyboardInterrupt("ends after os.replace, before the folder is synchronised")
            return real_sync(directory)
        monkeypatch.setattr(scopes, "fsync_directory", sync)
    with pytest.raises(KeyboardInterrupt):
        delete_original(ctx, rep.AUTH, other.retrieval_id, actor=rep.ACTOR)
    monkeypatch.undo()
    assert len(pending(store)) == 1                       # the deletion is open: nothing is released
    assert "deleted" in _release_refused(stage, letter.sha256, tmp_path / "aus")
    before = deletion_identity(store)[0]
    purge_pending(ctx, rep.AUTH, actor=rep.ACTOR)
    assert deletion_identity(store)[0] != before and pending(store) == []


@pytest.mark.parametrize("restored", ["the file of the identity the output holds", "an older identifier file"])
def test_l29_a_restored_identifier_file_releases_no_output_that_began_before(tmp_path, restored):
    from open_intelligence.data import scope as scopes
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    path = store / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER
    older = path.read_bytes()
    delete_original(ctx, rep.AUTH, unrelated(ctx).retrieval_id, actor=rep.ACTOR)
    held = path.read_bytes()
    stage = _running(ctx, tmp_path / "aus")
    made_under = deletion_identity(store)
    delete_original(ctx, rep.AUTH, rep.put(ctx, "Noch ein Dokument. " * 4, "zwei.txt", "lobbyregister").retrieval_id,
                    actor=rep.ACTOR)
    path.unlink()
    path.write_bytes(held if restored.startswith("the file") else older)      # put back from a "backup"
    now = deletion_identity(store)
    if now == made_under:
        _release_refused(stage, letter.sha256, tmp_path / "aus")              # not reached unless the inode repeats
        pytest.skip("the file system gave the restored file the old inode; the procedure (--repair, A6) holds")
    assert "deleted" in _release_refused(stage, letter.sha256, tmp_path / "aus")
    # the procedure after every restore: a new identifier under the exclusive lock
    assert rep.quiet(__import__("open_intelligence.acquisition.cli", fromlist=["main"]).main,
                     ["originals", "verify", "--repair", *rep.common(store, "offen")])[0] in (0, 3)
    assert deletion_identity(store)[0] not in (older.decode().strip(), held.decode().strip())


def test_l29_no_output_begins_while_the_identifier_is_missing_empty_or_invalid(tmp_path):
    from open_intelligence.data import scope as scopes
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    path = store / scopes.IDENTIFIER_DIRECTORY / scopes.IDENTIFIER
    for state in ("missing", "empty", "not hex", "too short"):
        if path.exists():
            path.unlink()
        if state != "missing":
            path.write_text({"empty": "", "not hex": "z" * 32, "too short": "ab"}[state])
        with pytest.raises(StoreError):
            put_out(store, "offen", letter.sha256, tmp_path / f"aus-{state.replace(' ', '-')}")
        with pytest.raises((StoreError, Exception)):
            output.begin(ctx)
        assert not (tmp_path / f"aus-{state.replace(' ', '-')}").exists()


# -- R6: the hidden directory of a copy across file systems, removed by the writer itself -----------------------

def _across(monkeypatch):
    """The copy across file systems, also when the target lies on the same one (as there, through a hidden
    directory next to the target that is recorded in the store)."""
    def move(self, own_fd, sealed_fd, sealed, parent, name, identity, permit, single):
        parent_fd = os.open(parent, os.O_RDONLY)
        try:
            self._copy_across(sealed_fd, parent, parent_fd, name, permit, single)
            output._finish(lambda: os.fsync(parent_fd), name, "its entry in the folder may not be durable yet")
        finally:
            os.close(parent_fd)
    monkeypatch.setattr(output.Staging, "_move", move)


def test_r6_the_record_of_the_hidden_directory_goes_only_after_its_folder_is_synchronised(tmp_path, monkeypatch):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    folder = tmp_path / "ziele"
    folder.mkdir()
    _across(monkeypatch)
    events, real_fsync, real_unlink = [], os.fsync, os.unlink
    mine = os.stat(folder)

    def fsync(fd):
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) == (mine.st_dev, mine.st_ino):
            events.append(("sync folder", sorted(p.name for p in folder.iterdir())))
        return real_fsync(fd)

    def unlink(path, *a, **k):
        if str(path).endswith(".ziel"):
            events.append(("record removed", sorted(p.name for p in folder.iterdir())))
        return real_unlink(path, *a, **k)
    monkeypatch.setattr(output.os, "fsync", fsync)
    monkeypatch.setattr(output.os, "unlink", unlink)
    put_out(store, "offen", letter.sha256, folder / "bericht")
    monkeypatch.undo()
    removed = events.index(next(e for e in events if e[0] == "record removed"))
    hidden_gone = [i for i, (what, names) in enumerate(events) if what == "sync folder"
                   and not any(n.startswith(".bericht.unfertig-") for n in names)]
    assert hidden_gone and hidden_gone[0] < removed, events
    assert (folder / "bericht" / "index.html").is_file()


def test_r6_a_failed_synchronisation_after_the_hidden_directory_keeps_its_record_until_a_later_run_proves_it(
        tmp_path, monkeypatch):
    store = workspace(tmp_path)
    ctx, letter, _, _ = a_case(store, "offen", tmp_path)
    folder = tmp_path / "ziele"
    folder.mkdir()
    _across(monkeypatch)
    real_fsync, mine = os.fsync, os.stat(folder)

    def fsync(fd):                     # every synchronisation of the target's folder after the hidden one is gone
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) == (mine.st_dev, mine.st_ino) and \
                not any(p.name.startswith(".bericht.unfertig-") for p in folder.iterdir()):
            raise OSError(5, "simulated: removed, not synchronised")
        return real_fsync(fd)
    monkeypatch.setattr(output.os, "fsync", fsync)
    try:
        put_out(store, "offen", letter.sha256, folder / "bericht")
    except StoreError as error:        # the output is placed; a last step may report itself
        assert error.output == output.IN_TARGET
    monkeypatch.undo()
    root = store / output.STAGING
    records = list(root.glob("*.ziel"))
    assert len(records) == 1, "the record went although the removal of the hidden directory was not proven"
    assert (root / records[0].name.replace(".ziel", ".lock")).exists()
    swept = output.sweep(ctx)                                   # a later run without the fault proves and removes
    assert swept.left == [] and not list(root.glob("*.ziel"))
    assert not [p for p in folder.iterdir() if p.name.startswith(".")]

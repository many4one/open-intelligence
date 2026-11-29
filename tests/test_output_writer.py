"""K1, ADR-079: the writer stages in the store, decides at the last moment and moves only what was decided.
Nothing lies in the target before that decision; nothing existing is overwritten; what an ended process left
is removed, what a running one holds is not."""

from hashlib import sha256
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import textwrap
import threading

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE
from open_intelligence.cli_common import context
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Output, originals_subject
from protection_fixtures import AUTHORITY, PURPOSE, make_store, original, set_manifest, workspace_id

TEXT = b"Der Verband fordert einen Kostendeckel von zwoelf Promille. " * 3
PAGE = "<h1>Bericht</h1><p>Kostendeckel</p>"
OTHER_FS = Path("/dev/shm")
other_file_system = pytest.mark.skipif(
    not OTHER_FS.is_dir() or not os.access(OTHER_FS, os.W_OK), reason="needs a second file system (/dev/shm)")


@pytest.fixture
def root(tmp_path):
    return make_store(tmp_path)


@pytest.fixture
def shm():
    directory = OTHER_FS / f"oi-test-{os.getpid()}-{os.urandom(4).hex()}"
    directory.mkdir()
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture(autouse=True)
def nothing_left(root):
    yield
    assert protection.outstanding() == 0, "a permit was left in the register"
    left = [p.name for p in (root / output.STAGING).iterdir()] if (root / output.STAGING).exists() else []
    assert left == [], f"stagings left in the store: {left}"


def put_out(root, workspace, target, *, way=Output.THIRD_PARTY, sha=None, single=None, files=None, authority=AUTHORITY):
    sha = sha or original(root, workspace, TEXT).sha256
    ctx = context(root, workspace)
    with output.staging(ctx) as stage:
        for name, text in (files or {"index.html": PAGE, "kern/seite.css": "body{}"}).items():
            (stage.path / name).parent.mkdir(parents=True, exist_ok=True)
            (stage.path / name).write_text(text, encoding="utf-8")
        return stage.release(authority, originals_subject([sha]), way, PURPOSE, target, single=single)


def refusal(call):
    with pytest.raises(StoreError) as caught:
        call()
    assert caught.value.code == "protection", caught.value
    return str(caught.value)


def tree(directory):
    return sorted(str(p.relative_to(directory)) for p in Path(directory).rglob("*"))


# -- what works ---------------------------------------------------------------------------------------

def test_a_directory_goes_out_complete_and_the_record_names_its_files(root, tmp_path):
    target = tmp_path / "aus" / "bericht"
    target.parent.mkdir()
    record = put_out(root, "offen", target)
    assert (target / "index.html").read_text() == PAGE and (target / "kern/seite.css").read_text() == "body{}"
    assert [f["path"] for f in record["files"]] == ["index.html", "kern/seite.css"]
    assert record["files"][0]["sha256"] == sha256(PAGE.encode()).hexdigest()
    assert record["target"] == str(target.resolve()) and record["level"] == "standard"


def test_a_single_file_goes_out_and_an_empty_directory_may_be_the_target(root, tmp_path):
    put_out(root, "offen", tmp_path / "kopie.txt", files={"kopie.txt": "abc"}, single="kopie.txt")
    assert (tmp_path / "kopie.txt").read_text() == "abc"
    (tmp_path / "leer").mkdir()
    put_out(root, "offen", tmp_path / "leer")
    assert (tmp_path / "leer" / "index.html").is_file()


@other_file_system
def test_onto_another_file_system_the_content_arrives_complete(root, shm):
    put_out(root, "offen", shm / "bericht")
    assert tree(shm) == ["bericht", "bericht/index.html", "bericht/kern", "bericht/kern/seite.css"]
    put_out(root, "offen", shm / "kopie.txt", files={"kopie.txt": "abc"}, single="kopie.txt")
    assert (shm / "kopie.txt").read_text() == "abc" and len(tree(shm)) == 5      # no hidden directory left


def test_an_internal_working_output_of_an_internal_upload_works(root, tmp_path):
    sha = original(root, "streng", TEXT, provider=LOCAL_FILE).sha256
    put_out(root, "streng", tmp_path / "arbeitsfassung.md", way=Output.INTERNAL, sha=sha,
            files={"a.md": "# Entwurf"}, single="a.md")
    assert (tmp_path / "arbeitsfassung.md").read_text() == "# Entwurf"


# -- nothing in the target before the last decision ----------------------------------------------------

@pytest.mark.parametrize("workspace, reason", [("ohne", "not set or unknown"), ("unbekannt", "not set or unknown")])
def test_a_refused_output_leaves_nothing_anywhere(root, tmp_path, workspace, reason):
    target = tmp_path / "aus"
    assert reason in refusal(lambda: put_out(root, workspace, target))
    assert tree(tmp_path) == ["store"] + [f"store/{p}" for p in tree(tmp_path / "store")] and not target.exists()


def _watch_the_decision(monkeypatch, seen):
    real = protection.decide_output

    def decide(ctx, authority, subject, way, purpose, *, files, target, operation):
        seen(Path(target))
        return real(ctx, authority, subject, way, purpose, files=files, target=target, operation=operation)
    monkeypatch.setattr(protection, "decide_output", decide)


@pytest.mark.parametrize("place", ["same", "other"])
def test_no_byte_is_in_the_target_folder_when_the_decision_is_made(root, tmp_path, monkeypatch, place, request):
    if place == "other":
        if not OTHER_FS.is_dir():
            pytest.skip("needs a second file system (/dev/shm)")
        folder = request.getfixturevalue("shm")
    else:
        folder = tmp_path / "aus"
        folder.mkdir()
    found = []
    _watch_the_decision(monkeypatch, lambda target: found.append(tree(target.parent)))
    put_out(root, "offen", folder / "bericht")
    assert found == [[]], "something lay in the target folder before the decision"
    assert (folder / "bericht" / "index.html").is_file()


def test_a_level_removed_between_staging_and_release_stops_the_output(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    ctx = context(root, "offen")
    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text(PAGE)
        set_manifest(root, workspace_id(root, "offen"), protection=None)         # while the content was prepared
        assert "not set or unknown" in refusal(lambda: stage.release(
            AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, tmp_path / "aus"))
    assert not (tmp_path / "aus").exists()


# -- targets ------------------------------------------------------------------------------------------

def test_nothing_existing_is_overwritten(root, tmp_path):
    (tmp_path / "voll").mkdir()
    (tmp_path / "voll" / "alt.txt").write_text("bleibt")
    (tmp_path / "datei").write_text("bleibt")
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "voll"))
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "datei"))
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "datei", files={"a": "neu"}, single="a"))
    (tmp_path / "leer").mkdir()
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "leer", files={"a": "neu"}, single="a"))
    assert (tmp_path / "voll" / "alt.txt").read_text() == "bleibt" and (tmp_path / "datei").read_text() == "bleibt"
    assert tree(tmp_path / "leer") == []


def test_a_target_in_the_store_or_behind_a_symbolic_link_is_refused(root, tmp_path):
    assert "outside the store" in refusal(lambda: put_out(root, "offen", root / "aus"))
    assert "outside the store" in refusal(lambda: put_out(root, "offen", root / "workspaces" / "aus"))
    (tmp_path / "hinein").symlink_to(root)                                    # a link that leads into the store
    assert "outside the store" in refusal(lambda: put_out(root, "offen", tmp_path / "hinein" / "aus"))
    (tmp_path / "ziel").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "ziel")                         # the target itself is a link
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "link"))
    (tmp_path / "ins-leere").symlink_to(tmp_path / "gibt-es-nicht")
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "ins-leere"))
    assert "does not exist" in refusal(lambda: put_out(root, "offen", tmp_path / "fehlt" / "aus"))
    assert tree(tmp_path / "ziel") == []


def _after_the_decision(monkeypatch, then):
    real = protection.decide_output

    def decide(*args, **kwargs):
        permit = real(*args, **kwargs)
        then(Path(kwargs["target"]))
        return permit
    monkeypatch.setattr(protection, "decide_output", decide)


def test_a_target_folder_swapped_after_the_check_gets_nothing(root, tmp_path, monkeypatch):
    """Between the last decision and the move someone replaces the target's folder by a link to another one."""
    folder, elsewhere = tmp_path / "aus", tmp_path / "woanders"
    folder.mkdir()
    elsewhere.mkdir()

    def swap(target):
        folder.rename(tmp_path / "aus-alt")
        folder.symlink_to(elsewhere)
    _after_the_decision(monkeypatch, swap)
    assert "changed since it was checked" in refusal(lambda: put_out(root, "offen", folder / "bericht"))
    assert tree(elsewhere) == [] and tree(tmp_path / "aus-alt") == []


def test_a_parent_folder_swapped_after_the_check_gets_nothing(root, tmp_path, monkeypatch):
    (tmp_path / "a" / "aus").mkdir(parents=True)
    (tmp_path / "b" / "aus").mkdir(parents=True)

    def swap(target):
        (tmp_path / "a").rename(tmp_path / "a-alt")
        (tmp_path / "a").symlink_to(tmp_path / "b")
    _after_the_decision(monkeypatch, swap)
    assert "changed since it was checked" in refusal(lambda: put_out(root, "offen", tmp_path / "a" / "aus" / "bericht"))
    assert tree(tmp_path / "b" / "aus") == [] and tree(tmp_path / "a-alt" / "aus") == []


def test_a_target_that_appears_after_the_check_is_not_replaced(root, tmp_path, monkeypatch):
    def appear(target):
        target.mkdir()
        (target / "fremd.txt").write_text("von jemand anderem")
    _after_the_decision(monkeypatch, appear)
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "bericht"))
    assert tree(tmp_path / "bericht") == ["fremd.txt"]
    monkeypatch.undo()
    _after_the_decision(monkeypatch, lambda target: target.write_text("von jemand anderem"))
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "k.txt", files={"a": "x"}, single="a"))
    assert (tmp_path / "k.txt").read_text() == "von jemand anderem"


# -- the files that move are the files that were decided -----------------------------------------------

def _staged(root):
    [directory] = [p for p in (root / output.STAGING).iterdir() if p.is_dir()]
    return directory / "inhalt"


@pytest.mark.parametrize("change", ["content", "added", "removed"])
@pytest.mark.parametrize("place", ["same", "other"])
def test_a_staged_file_changed_after_the_decision_does_not_go_out(root, tmp_path, monkeypatch, change, place, request):
    if place == "other":
        if not OTHER_FS.is_dir():
            pytest.skip("needs a second file system (/dev/shm)")
        folder = request.getfixturevalue("shm")
    else:
        folder = tmp_path

    def tamper(target):
        staged = _staged(root)
        if change == "content":
            (staged / "index.html").write_text("<p>etwas anderes, Geschütztes</p>")
        elif change == "added":
            (staged / "geheim.txt").write_text("nicht entschieden")
        else:
            (staged / "kern" / "seite.css").unlink()
    _after_the_decision(monkeypatch, tamper)
    assert "issued for another content" in refusal(lambda: put_out(root, "offen", folder / "bericht"))
    assert tree(folder) == ([] if place == "other" else ["store"] + [f"store/{p}" for p in tree(root)])


def test_links_in_the_staging_are_refused(root, tmp_path):
    secret = tmp_path / "geheim.txt"
    secret.write_text("nicht für draußen")
    sha = original(root, "offen", TEXT).sha256
    for make in (lambda stage: (stage.path / "link").symlink_to(secret),
                 lambda stage: os.link(secret, stage.path / "hart"),
                 lambda stage: (stage.path / "ordner").symlink_to(tmp_path)):
        with output.staging(context(root, "offen")) as stage:
            (stage.path / "index.html").write_text(PAGE)
            make(stage)
            assert "no plain file" in refusal(lambda stage=stage: stage.release(
                AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, tmp_path / "aus"))
    assert not (tmp_path / "aus").exists() and secret.read_text() == "nicht für draußen"


def test_an_empty_staging_and_a_second_release_are_refused(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    with output.staging(context(root, "offen")) as stage:
        assert "nothing was staged" in refusal(lambda: stage.release(
            AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, tmp_path / "aus"))
        (stage.path / "index.html").write_text(PAGE)
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, tmp_path / "aus")
        assert "released already" in refusal(lambda: stage.release(
            AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, tmp_path / "aus2"))
    assert not (tmp_path / "aus2").exists()


# -- parallel outputs, interrupted outputs, cleaning up -------------------------------------------------

def test_of_two_outputs_into_the_same_target_exactly_one_succeeds(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    for round_ in range(5):
        target, results, start = tmp_path / f"ziel-{round_}", [], threading.Barrier(4)

        def attempt(number, target=target, results=results, start=start):
            start.wait()
            try:
                put_out(root, "offen", target, sha=sha, files={"index.html": f"Ausgabe {number}"})
                results.append(number)
            except StoreError as error:
                assert "overwrites nothing" in str(error)
        threads = [threading.Thread(target=attempt, args=(n,)) for n in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert len(results) == 1
        assert (target / "index.html").read_text() == f"Ausgabe {results[0]}"      # whole, from one of them


CHILD = textwrap.dedent("""
    import os, sys
    sys.path.insert(0, {tests!r})
    from open_intelligence.cli_common import context
    from open_intelligence.data import output, protection
    from open_intelligence.data.protection import Output, originals_subject
    from protection_fixtures import AUTHORITY, PURPOSE
    root, target, sha, point = sys.argv[1:5]
    def die(*args, **kwargs):
        os._exit(9)
    real_decide, real_fsync, real_place = protection.decide_output, os.fsync, output._place_directory
    if point == "before-decision":
        protection.decide_output = die
    elif point == "after-decision":
        protection.redeem = die
    elif point == "during-copy":
        os.fsync = die
    elif point == "before-place":
        output._place_directory = die
    stage = output.Staging(context(root, "offen"))
    (stage.path / "index.html").write_text("<p>vertraulicher Inhalt</p>")
    (stage.path / "zwei.html").write_text("<p>zweite Datei</p>")
    if point == "hold":
        print("staged", flush=True)
        sys.stdin.read()
        os._exit(0)
    stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target)
    print("released", flush=True)
""")


def _child(root, target, sha, point, **options):
    code = CHILD.format(tests=str(Path(__file__).parent))
    return subprocess.Popen([sys.executable, "-c", code, str(root), str(target), sha, point],
                            stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True, **options)


@pytest.mark.parametrize("point", ["before-decision", "after-decision", "before-place"])
def test_a_process_that_ends_at_any_point_leaves_nothing_in_the_target(root, tmp_path, point):
    sha = original(root, "offen", TEXT).sha256
    folder = tmp_path / "aus"
    folder.mkdir()
    child = _child(root, folder / "bericht", sha, point)
    assert child.wait(timeout=60) == 9
    assert tree(folder) == []
    assert any(p.is_dir() for p in (root / output.STAGING).iterdir())        # its staging is still in the store
    removed = output.sweep(context(root, "offen"))
    assert len(removed) == 1 and str(root / output.STAGING) in removed[0]


@other_file_system
@pytest.mark.parametrize("point", ["during-copy", "before-place"])
def test_an_interrupted_copy_onto_another_file_system_is_recorded_and_removed(root, shm, point):
    sha = original(root, "offen", TEXT).sha256
    child = _child(root, shm / "bericht", sha, point)
    assert child.wait(timeout=60) == 9
    left = tree(shm)
    assert not (shm / "bericht").exists()                    # the target itself never appeared
    assert left and all(name.startswith(".bericht.unfertig-") for name in left)
    (shm / ".fremd.unfertig-0000").mkdir()                   # someone else's, though it looks alike
    (shm / "nachbar.txt").write_text("bleibt")
    removed = output.sweep(context(root, "offen"))
    assert any(".bericht.unfertig-" in path for path in removed)
    assert tree(shm) == [".fremd.unfertig-0000", "nachbar.txt"]


def test_cleaning_up_leaves_a_running_output_alone(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    child = _child(root, tmp_path / "aus", sha, "hold")
    try:
        assert child.stdout.readline().strip() == "staged"
        held = [p for p in (root / output.STAGING).iterdir() if p.is_dir()]
        assert len(held) == 1 and (held[0] / "inhalt" / "index.html").is_file()
        assert output.sweep(context(root, "offen")) == []                    # held by the running process
        put_out(root, "offen", tmp_path / "andere", sha=sha)                 # another output works meanwhile
        assert (held[0] / "inhalt" / "index.html").is_file()
        child.send_signal(signal.SIGKILL)
        child.wait(timeout=30)
        assert len(output.sweep(context(root, "offen"))) == 1                # now it belongs to nobody
    finally:
        child.kill()
        child.wait(timeout=30)
    assert not (tmp_path / "aus").exists()


def test_the_staging_lies_in_the_store_and_not_in_the_systems_temporary_directory(root, tmp_path, monkeypatch):
    elsewhere = tmp_path / "tmp"
    elsewhere.mkdir()
    monkeypatch.setenv("TMPDIR", str(elsewhere))
    import tempfile
    tempfile.tempdir = None
    try:
        with output.staging(context(root, "offen")) as stage:
            assert root.resolve() in stage.path.resolve().parents
            (stage.path / "index.html").write_text(PAGE)
            assert tree(elsewhere) == []
    finally:
        tempfile.tempdir = None


# -- responses to the browser --------------------------------------------------------------------------

def test_a_response_is_decided_for_its_exact_bytes(root):
    sha = original(root, "offen", TEXT, provider=LOCAL_FILE).sha256
    ctx, body = context(root, "offen"), "# Arbeitsfassung".encode()
    sent, record = output.respond(ctx, AUTHORITY, originals_subject([sha]), Output.INTERNAL, PURPOSE, body)
    assert sent is body and record["target"] is None and record["level"] == "standard"
    assert record["content_sha256"] == protection.content_digest((("response", sha256(body).hexdigest(), len(body)),))
    assert "exact bytes" in refusal(lambda: output.respond(ctx, AUTHORITY, originals_subject([sha]), Output.INTERNAL,
                                                           PURPOSE, "ein Text"))


@pytest.mark.parametrize("workspace", ["ohne", "unbekannt"])
def test_a_response_is_refused_without_a_level_and_for_a_blocked_original(root, workspace):
    sha = original(root, workspace, TEXT).sha256
    refusal(lambda: output.respond(context(root, workspace), AUTHORITY, originals_subject([sha]), Output.INTERNAL,
                                   PURPOSE, b"x"))


def test_a_level_removed_between_building_a_response_and_sending_it_stops_it(root):
    sha = original(root, "offen", TEXT).sha256
    ctx, body = context(root, "offen"), b"# fertig gebaute Antwort"            # built while the level still held
    set_manifest(root, workspace_id(root, "offen"), protection=None)
    assert "not set or unknown" in refusal(lambda: output.respond(ctx, AUTHORITY, originals_subject([sha]),
                                                                  Output.INTERNAL, PURPOSE, body))

"""K1, ADR-079: the writer stages in the store, decides at the last moment and moves only what was decided.
Nothing lies in the target before that decision; nothing existing is overwritten; what an ended process left
is removed, what a running one holds is not."""

import errno
from hashlib import sha256
import os
from pathlib import Path
import re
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
TARGET_LOCK = re.compile(r"\.ziel-\d\d\.lock")
# A directory on another file system than the test's temporary directory: /dev/shm on Linux, or what
# OI_TEST_OTHER_FS names (on macOS a RAM disk or another volume; docs/audits, appendix D).
OTHER_FS = Path(os.environ.get("OI_TEST_OTHER_FS") or "/dev/shm")
other_file_system = pytest.mark.skipif(
    not OTHER_FS.is_dir() or not os.access(OTHER_FS, os.W_OK),
    reason="needs a second file system (/dev/shm, or OI_TEST_OTHER_FS)")


def test_the_second_file_system_is_another_one(tmp_path):
    if not OTHER_FS.is_dir() or not os.access(OTHER_FS, os.W_OK):
        pytest.skip("needs a second file system (/dev/shm, or OI_TEST_OTHER_FS)")
    assert os.stat(OTHER_FS).st_dev != os.stat(tmp_path).st_dev, "the tests across file systems would test nothing"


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
    left = [p.name for p in (root / output.STAGING).iterdir() if not TARGET_LOCK.fullmatch(p.name)] \
        if (root / output.STAGING).exists() else []       # the lock files of targets stay, by design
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
            pytest.skip("needs a second file system (/dev/shm, or OI_TEST_OTHER_FS)")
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

def _own(root, part):
    [directory] = [p for p in (root / output.STAGING).iterdir() if p.is_dir()]
    return directory / part


def _folder(place, tmp_path, request):
    if place == "same":
        return tmp_path
    if not OTHER_FS.is_dir():
        pytest.skip("needs a second file system (/dev/shm, or OI_TEST_OTHER_FS)")
    return request.getfixturevalue("shm")


@pytest.mark.parametrize("change", ["content", "added", "removed", "open handle"])
@pytest.mark.parametrize("place", ["same", "other"])
def test_what_the_caller_does_to_its_staging_after_the_check_changes_nothing_that_goes_out(
        root, tmp_path, monkeypatch, change, place, request):
    """The files that move are copies only the writer made. A late write, a forgotten open handle or a file
    added by the caller's code after the check reaches the caller's own files, which stay behind."""
    folder = _folder(place, tmp_path, request)
    sha = original(root, "offen", TEXT).sha256
    with output.staging(context(root, "offen")) as stage:
        (stage.path / "kern").mkdir()
        (stage.path / "kern" / "seite.css").write_text("body{}")
        handle = open(stage.path / "index.html", "w")        # the caller writes and forgets to close
        handle.write(PAGE)
        handle.flush()

        def late(target):
            staged = _own(root, "inhalt")
            if change == "content":
                (staged / "index.html").write_text("<p>etwas anderes, Geschütztes</p>")
            elif change == "added":
                (staged / "geheim.txt").write_text("nicht entschieden")
            elif change == "removed":
                (staged / "kern" / "seite.css").unlink()
            else:
                handle.write("<p>später angehängt, nicht entschieden</p>")
                handle.flush()
        _after_the_decision(monkeypatch, late)
        record = stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, folder / "bericht")
        handle.close()
    assert (folder / "bericht" / "index.html").read_text() == PAGE            # what was decided, nothing else
    assert sorted(p.name for p in (folder / "bericht").rglob("*") if p.is_file()) == ["index.html", "seite.css"]
    assert [f["sha256"] for f in record["files"]] == [sha256(PAGE.encode()).hexdigest(), sha256(b"body{}").hexdigest()]


def _tamper_sealed(root, change, tmp_path):
    sealed = _own(root, "geprueft")
    if change == "content":
        os.chmod(sealed / "index.html", 0o600)
        (sealed / "index.html").write_text("<p>etwas anderes, Geschütztes</p>")
        os.chmod(sealed / "index.html", 0o400)
    elif change == "same content, other file":                # replaced by a file that hashes the same
        (sealed / "index.html").unlink()
        (sealed / "index.html").write_text(PAGE)
        os.chmod(sealed / "index.html", 0o400)
    elif change == "replaced by a link":
        (tmp_path / "geheim.txt").write_text("nicht für draußen")
        (sealed / "index.html").unlink()
        (sealed / "index.html").symlink_to(tmp_path / "geheim.txt")
    elif change == "second name":
        os.link(sealed / "index.html", tmp_path / "zweiter-name.html")
    elif change == "added":
        (sealed / "geheim.txt").write_text("nicht entschieden")
    elif change == "removed":
        (sealed / "kern" / "seite.css").unlink()
    elif change == "permissions":
        os.chmod(sealed / "index.html", 0o666)
    elif change == "touched":
        os.utime(sealed / "index.html", (1, 1))


SEALED_CHANGES = ["content", "same content, other file", "replaced by a link", "second name", "added", "removed",
                  "permissions", "touched"]


@pytest.mark.parametrize("change", SEALED_CHANGES)
@pytest.mark.parametrize("place", ["same", "other"])
def test_a_checked_file_changed_after_the_decision_does_not_go_out(root, tmp_path, monkeypatch, change, place, request):
    """Another process reaches into the store and changes the sealed copy between the decision and the move:
    every such change alters the file's inode or its time of last change, and the output is refused."""
    folder = _folder(place, tmp_path, request)
    before = tree(folder)
    _after_the_decision(monkeypatch, lambda target: _tamper_sealed(root, change, tmp_path))
    text = refusal(lambda: put_out(root, "offen", folder / "bericht"))
    assert "changed after the decision" in text or "no plain file" in text
    assert not (folder / "bericht").exists()
    assert [p for p in tree(folder) if p not in before and "geheim" not in p and "zweiter" not in p and "store" not in p] == []


@pytest.mark.parametrize("change", ["content", "added", "removed", "same content, other file", "replaced by a link"])
def test_a_checked_file_changed_at_the_very_move_is_taken_back(root, tmp_path, monkeypatch, change):
    """The last comparison has passed and the rename is about to happen when the sealed copy is changed. The
    writer compares once more after the rename, through the directory it holds open, and removes the output."""
    real = output._place_directory

    def place(source_fd, source, parent_fd, name):
        _tamper_sealed(root, change, tmp_path)
        real(source_fd, source, parent_fd, name)
    monkeypatch.setattr(output, "_place_directory", place)
    assert "the output was removed again" in refusal(lambda: put_out(root, "offen", tmp_path / "bericht"))
    assert not (tmp_path / "bericht").exists()


def test_a_single_checked_file_changed_at_the_very_move_is_taken_back(root, tmp_path, monkeypatch):
    real = output._place_file

    def place(source_fd, source, parent_fd, name):
        _tamper_sealed(root, "content", tmp_path)
        real(source_fd, source, parent_fd, name)
    monkeypatch.setattr(output, "_place_file", place)
    assert "the output was removed again" in refusal(lambda: put_out(
        root, "offen", tmp_path / "k.html", files={"index.html": PAGE}, single="index.html"))
    assert not (tmp_path / "k.html").exists()


def test_what_goes_out_can_be_read_and_changed_by_its_owner_like_any_file(root, tmp_path):
    """Sealed files are read-only only until they are placed."""
    put_out(root, "offen", tmp_path / "bericht")
    put_out(root, "offen", tmp_path / "a.md", files={"a.md": "# Entwurf"}, single="a.md")
    for path, mode in ((tmp_path / "bericht", 0o755), (tmp_path / "bericht" / "kern", 0o755),
                       (tmp_path / "bericht" / "index.html", 0o644), (tmp_path / "a.md", 0o644)):
        assert oct(path.stat().st_mode & 0o777) == oct(mode), path
    (tmp_path / "a.md").write_text("# weitergeschrieben")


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
        real_write, calls = output._write_all, []
        def write(fd, data):
            calls.append(1)
            if len(calls) == 3:          # two files are sealed in the store; the third write is the copy across
                die()
            real_write(fd, data)
        output._write_all = write
    elif point == "while-writing":
        real_os_write = os.write
        def os_write(fd, data):
            real_os_write(fd, bytes(data)[:5])     # a few bytes of the first file are on disk when it ends
            die()
        output.os.write = os_write
    elif point == "before-place":
        output._place_directory = die
    elif point == "while-sealing":
        real_copy = output._copy_tree
        output._copy_tree = lambda *a, **k: (real_copy(*a, **k), die())[1]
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


@pytest.mark.parametrize("point", ["while-writing", "while-sealing", "before-decision", "after-decision", "before-place"])
def test_a_process_that_ends_at_any_point_leaves_nothing_in_the_target(root, tmp_path, point):
    sha = original(root, "offen", TEXT).sha256
    folder = tmp_path / "aus"
    folder.mkdir()
    child = _child(root, folder / "bericht", sha, point)
    assert child.wait(timeout=60) == 9
    assert tree(folder) == []
    assert any(p.is_dir() for p in (root / output.STAGING).iterdir())        # its staging is still in the store
    swept = output.sweep(context(root, "offen"))
    assert len(swept.removed) == 1 and str(root / output.STAGING) in swept.removed[0] and swept.left == []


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
    swept = output.sweep(context(root, "offen"))
    assert any(".bericht.unfertig-" in path for path in swept.removed) and swept.left == []
    assert tree(shm) == [".fremd.unfertig-0000", "nachbar.txt"]


def test_cleaning_up_leaves_a_running_output_alone(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    child = _child(root, tmp_path / "aus", sha, "hold")
    try:
        assert child.stdout.readline().strip() == "staged"
        held = [p for p in (root / output.STAGING).iterdir() if p.is_dir()]
        assert len(held) == 1 and (held[0] / "inhalt" / "index.html").is_file()
        assert output.sweep(context(root, "offen")) == output.Swept()        # held by the running process
        put_out(root, "offen", tmp_path / "andere", sha=sha)                 # another output works meanwhile
        assert (held[0] / "inhalt" / "index.html").is_file()
        child.send_signal(signal.SIGKILL)
        child.wait(timeout=30)
        assert len(output.sweep(context(root, "offen")).removed) == 1        # now it belongs to nobody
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
    since = output.begin(ctx)        # K2 (E-3): the deletion identity is taken before the body is made
    sent, record = output.respond(ctx, AUTHORITY, originals_subject([sha]), Output.INTERNAL, PURPOSE, body,
                                  since=since)
    assert sent is body and record["target"] is None and record["level"] == "standard"
    assert record["content_sha256"] == protection.content_digest((("response", sha256(body).hexdigest(), len(body)),))
    assert "exact bytes" in refusal(lambda: output.respond(ctx, AUTHORITY, originals_subject([sha]), Output.INTERNAL,
                                                           PURPOSE, "ein Text", since=since))


@pytest.mark.parametrize("workspace", ["ohne", "unbekannt"])
def test_a_response_is_refused_without_a_level_and_for_a_blocked_original(root, workspace):
    sha = original(root, workspace, TEXT).sha256
    ctx = context(root, workspace)
    refusal(lambda: output.respond(ctx, AUTHORITY, originals_subject([sha]), Output.INTERNAL, PURPOSE, b"x",
                                   since=output.begin(ctx)))


def test_a_level_removed_between_building_a_response_and_sending_it_stops_it(root):
    sha = original(root, "offen", TEXT).sha256
    ctx = context(root, "offen")
    since = output.begin(ctx)                                                  # K2: taken before it was built
    body = b"# fertig gebaute Antwort"                                         # built while the level still held
    set_manifest(root, workspace_id(root, "offen"), protection=None)
    assert "not set or unknown" in refusal(lambda: output.respond(ctx, AUTHORITY, originals_subject([sha]),
                                                                  Output.INTERNAL, PURPOSE, body, since=since))


# -- the lock of a target ------------------------------------------------------------------------------

LOCKER = textwrap.dedent("""
    import fcntl, os, sys
    sys.path.insert(0, {tests!r})
    from pathlib import Path
    from open_intelligence.cli_common import context
    from open_intelligence.data import output
    root, target, mode = sys.argv[1:4]
    stage = output.Staging(context(root, "offen"))
    real = fcntl.flock
    def flock(fd, operation):
        if mode == "try" and operation == fcntl.LOCK_EX:          # do not wait: say whether the target is free
            try:
                real(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                print("busy", flush=True)
                os._exit(0)
            return
        if mode == "wait" and operation == fcntl.LOCK_EX:
            print("opened", flush=True)                           # the lock file is open, now wait for it
        real(fd, operation)
    output.fcntl.flock = flock
    with stage._target_lock(Path(target)):
        print("holds", flush=True)
        sys.stdin.readline()
    print("released", flush=True)
    sys.stdin.readline()
    os._exit(0)
""")


def _locker(root, target, mode):
    code = LOCKER.format(tests=str(Path(__file__).parent))
    return subprocess.Popen([sys.executable, "-c", code, str(root), str(target), mode],
                            stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True)


def test_a_target_is_held_by_one_process_at_a_time_also_while_others_wait(root, tmp_path):
    """A holds the target. B has opened the lock file and waits. A releases, B holds. C must find the target
    held. With a lock file that is removed on release, B would hold the removed file while C creates and locks
    a new one: two holders of one target."""
    target = tmp_path / "ziel"
    original(root, "offen", TEXT)
    first, second, third = _locker(root, target, "hold"), None, None
    try:
        assert first.stdout.readline().strip() == "holds"
        second = _locker(root, target, "wait")
        assert second.stdout.readline().strip() == "opened"        # B has the lock file open and blocks on it
        first.stdin.write("\n")
        first.stdin.flush()
        assert first.stdout.readline().strip() == "released"
        assert second.stdout.readline().strip() == "holds"         # B got it once A let go
        third = _locker(root, target, "try")
        assert third.stdout.readline().strip() == "busy", "a third process got the target while the second holds it"
    finally:
        for child in (first, second, third):
            if child is not None:
                child.kill()
                child.wait(timeout=30)
    lock_files = sorted(p.name for p in (root / output.STAGING).glob(".ziel-*.lock"))
    assert len(lock_files) == 1                                    # one stable file for this target, kept
    output.sweep(context(root, "offen"))
    assert sorted(p.name for p in (root / output.STAGING).glob(".ziel-*.lock")) == lock_files


def test_the_lock_files_of_targets_are_a_fixed_number_and_sweeping_keeps_them(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    for number in range(output.TARGET_LOCKS * 2):
        put_out(root, "offen", tmp_path / f"k{number}.txt", sha=sha, files={"a": "x"}, single="a")
    locks = [p for p in (root / output.STAGING).iterdir()]
    assert all(TARGET_LOCK.fullmatch(p.name) for p in locks) and 1 < len(locks) <= output.TARGET_LOCKS
    assert output.sweep(context(root, "offen")) == output.Swept()
    assert sorted((root / output.STAGING).iterdir()) == sorted(locks)


# -- an existing empty directory as target --------------------------------------------------------------

def test_an_existing_empty_directory_is_used_and_nothing_else_is_ever_replaced(root, tmp_path, monkeypatch):
    """The decided behaviour: a target directory that exists and is empty is taken (as the commands document:
    "new or empty folder"). The rename replaces an empty directory only; whatever appears in or at the target
    after the check stops the output and stays as it is. The same on Linux and macOS."""
    target = tmp_path / "ziel"
    target.mkdir()
    put_out(root, "offen", target)
    assert (target / "index.html").read_text() == PAGE

    cases = {
        "a file put into the empty directory": lambda t: (t / "fremd.txt").write_text("von jemand anderem"),
        "the empty directory replaced by a file": lambda t: (t.rmdir(), t.write_text("von jemand anderem")),
        "the empty directory replaced by a link to a directory": lambda t: (t.rmdir(), t.symlink_to(tmp_path / "woanders")),
        "the empty directory replaced by a link to nothing": lambda t: (t.rmdir(), t.symlink_to(tmp_path / "nichts")),
    }
    (tmp_path / "woanders").mkdir()
    for number, (what, change) in enumerate(cases.items()):
        target = tmp_path / f"ziel-{number}"
        target.mkdir()
        _after_the_decision(monkeypatch, change)
        assert "overwrites nothing" in refusal(lambda target=target: put_out(root, "offen", target)), what
        monkeypatch.undo()
        if target.is_symlink():
            assert os.readlink(target) in (str(tmp_path / "woanders"), str(tmp_path / "nichts")), what
        elif target.is_dir():
            assert tree(target) == ["fremd.txt"], what
        else:
            assert target.read_text() == "von jemand anderem", what
    assert tree(tmp_path / "woanders") == []


def test_an_empty_directory_swapped_for_another_empty_one_loses_nothing(root, tmp_path, monkeypatch):
    target = tmp_path / "ziel"
    target.mkdir()

    def swap(t):
        t.rmdir()
        t.mkdir()
    _after_the_decision(monkeypatch, swap)
    put_out(root, "offen", target)                              # an empty directory was replaced: nothing lost
    assert (target / "index.html").read_text() == PAGE


def test_a_refused_placement_leaves_no_empty_directory_of_its_own(root, tmp_path, monkeypatch):
    real = os.rename

    def fail(source, name, **kwargs):
        if source != "geprueft":
            return real(source, name, **kwargs)
        raise OSError(errno.ENOTEMPTY, "Directory not empty")     # the number differs between Linux and macOS
    monkeypatch.setattr(output.os, "rename", fail)
    assert "overwrites nothing" in refusal(lambda: put_out(root, "offen", tmp_path / "ziel"))
    assert not (tmp_path / "ziel").exists()


# -- cleaning up removes only what the writer made -------------------------------------------------------

def _interrupted_copy(root, shm):
    sha = original(root, "offen", TEXT).sha256
    child = _child(root, shm / "bericht", sha, "during-copy")
    assert child.wait(timeout=60) == 9
    [record] = list((root / output.STAGING).glob("*.ziel"))
    [hidden] = [p for p in shm.iterdir() if p.name.startswith(".bericht.unfertig-")]
    return record, hidden


@other_file_system
@pytest.mark.parametrize("swap", ["another directory in its place", "a link in its place", "the record points elsewhere",
                                  "the record names another directory", "the marker is gone", "the record is damaged"])
def test_cleaning_up_never_removes_a_directory_it_did_not_make_and_keeps_its_record(root, shm, tmp_path, swap):
    """Whatever stands at the recorded place and is not the directory the writer made is left alone. And the
    record stays: it is the only trace of where content of the interrupted output may still lie."""
    import json
    record, hidden = _interrupted_copy(root, shm)
    precious = tmp_path / "fremd"
    precious.mkdir()
    (precious / "wichtig.txt").write_text("gehört jemand anderem")
    if swap == "another directory in its place":
        hidden.rename(shm / "beiseite")
        hidden.mkdir()
        (hidden / "wichtig.txt").write_text("gehört jemand anderem")
        (hidden / hidden.name.replace(".bericht.unfertig-", ".oi-ausgabe-")).write_text("")   # even with a marker
        precious = hidden
    elif swap == "a link in its place":
        hidden.rename(shm / "beiseite")
        hidden.symlink_to(precious, target_is_directory=True)
    elif swap == "the record points elsewhere":
        data = json.loads(record.read_text())
        (precious / hidden.name).mkdir()
        (precious / hidden.name / "wichtig.txt").write_text("gehört jemand anderem")
        record.write_text(json.dumps({**data, "parent": str(precious)}))
    elif swap == "the record names another directory":
        data = json.loads(record.read_text())
        record.write_text(json.dumps({**data, "parent": str(precious.parent), "name": precious.name}))
    elif swap == "the marker is gone":
        for marker in hidden.glob(".oi-ausgabe-*"):
            marker.unlink()
        (hidden / "wichtig.txt").write_text("inzwischen von jemand anderem benutzt")
    else:
        record.write_text("{kaputt")
    swept = output.sweep(context(root, "offen"))
    assert all(output.STAGING in path for path in swept.removed), swept        # only the staging in the store
    assert (precious / "wichtig.txt").is_file() or (precious / hidden.name / "wichtig.txt").is_file()
    if swap == "the marker is gone":
        assert (hidden / "wichtig.txt").is_file()
    assert [path for path, _ in swept.left] == [str(record)] and record.is_file()     # reported, and the record stays
    assert (root / output.STAGING / record.name.replace(".ziel", ".lock")).is_file()  # so the next sweep looks again
    assert output.sweep(context(root, "offen")).left == swept.left
    record.unlink()                                                                    # the operator settled it
    (root / output.STAGING / record.name.replace(".ziel", ".lock")).unlink()


@other_file_system
def test_cleaning_up_removes_the_directory_it_made(root, shm):
    record, hidden = _interrupted_copy(root, shm)
    swept = output.sweep(context(root, "offen"))
    assert str(hidden) in swept.removed and swept.left == [] and not hidden.exists() and not record.exists()


@other_file_system
def test_a_record_whose_directory_is_gone_is_dropped(root, shm):
    record, hidden = _interrupted_copy(root, shm)
    shutil.rmtree(hidden)
    swept = output.sweep(context(root, "offen"))
    assert swept.left == [] and not record.exists()


@other_file_system
def test_a_removal_that_fails_is_not_reported_as_done_and_the_record_stays(root, shm, monkeypatch):
    record, hidden = _interrupted_copy(root, shm)
    real = output.os.unlink

    def unlink(name, **kwargs):
        if str(name).endswith(".html"):
            raise PermissionError(13, "Permission denied")
        return real(name, **kwargs)
    monkeypatch.setattr(output.os, "unlink", unlink)
    swept = output.sweep(context(root, "offen"))
    assert str(hidden) not in swept.removed and hidden.is_dir()
    left = dict(swept.left)
    assert str(record) in left and "could not be emptied" in left[str(record)]
    assert swept.removed == [] and record.is_file()          # nothing is called removed that is still there
    monkeypatch.undo()
    swept = output.sweep(context(root, "offen"))                             # the next sweep finishes it
    assert str(hidden) in swept.removed and swept.left == [] and not hidden.exists() and not record.exists()


@other_file_system
def test_a_directory_exchanged_while_it_is_being_removed_is_not_touched(root, shm, tmp_path, monkeypatch):
    """The hidden directory is verified and emptied through its opened descriptor. Its name is exchanged for
    another directory before the name is removed: that other directory keeps its content."""
    record, hidden = _interrupted_copy(root, shm)
    real = output._empty
    state = {"swapped": False}

    def empty_then_swap(fd, last=None):
        real(fd, last)
        if not state["swapped"]:
            state["swapped"] = True
            hidden.rename(shm / "beiseite")                                 # ours, emptied, moved away
            hidden.mkdir()
            (hidden / "wichtig.txt").write_text("gehört jemand anderem")
    monkeypatch.setattr(output, "_empty", empty_then_swap)
    swept = output.sweep(context(root, "offen"))
    assert (hidden / "wichtig.txt").read_text() == "gehört jemand anderem"
    assert str(hidden) not in swept.removed and "was not touched" in swept.left[0][1] and record.is_file()
    record.unlink()
    (root / output.STAGING / record.name.replace(".ziel", ".lock")).unlink()


def test_a_staging_replaced_by_a_link_is_not_followed(root, tmp_path):
    sha = original(root, "offen", TEXT).sha256
    child = _child(root, tmp_path / "aus", sha, "before-decision")
    assert child.wait(timeout=60) == 9
    [staging_directory] = [p for p in (root / output.STAGING).iterdir() if p.is_dir()]
    precious = tmp_path / "fremd"
    precious.mkdir()
    (precious / "wichtig.txt").write_text("gehört jemand anderem")
    shutil.rmtree(staging_directory)
    staging_directory.symlink_to(precious, target_is_directory=True)
    swept = output.sweep(context(root, "offen"))
    assert (precious / "wichtig.txt").read_text() == "gehört jemand anderem"
    assert swept.removed == [] and "no directory any more" in swept.left[0][1]
    staging_directory.unlink()
    assert output.sweep(context(root, "offen")).left == []


# -- every byte is written, and what was written is what was read ----------------------------------------

BIG = "Zeile mit Inhalt, der vollständig ankommen muss.\n" * 4000


@pytest.mark.parametrize("place", ["same", "other"])
def test_a_write_that_takes_only_part_of_the_bytes_is_continued(root, tmp_path, monkeypatch, place, request):
    """``os.write`` may write fewer bytes than it was given. The file that goes out is complete."""
    folder = _folder(place, tmp_path, request)
    real, calls = os.write, []

    def partial(fd, data):
        calls.append(len(data))
        return real(fd, bytes(data)[:max(1, len(data) // 3)])
    monkeypatch.setattr(output.os, "write", partial)
    record = put_out(root, "offen", folder / "bericht", files={"index.html": BIG, "klein.txt": "abc"})
    monkeypatch.undo()
    assert (folder / "bericht" / "index.html").read_text() == BIG and (folder / "bericht" / "klein.txt").read_text() == "abc"
    assert record["files"][0]["sha256"] == sha256(BIG.encode()).hexdigest() and record["files"][0]["bytes"] == len(BIG.encode())
    assert len(calls) > 4                                    # the writes were indeed continued


@pytest.mark.parametrize("place", ["same", "other"])
@pytest.mark.parametrize("failure", ["no space", "nothing written", "other bytes on disk", "shorter on disk"])
def test_a_write_that_fails_or_stores_something_else_puts_nothing_out(root, tmp_path, monkeypatch, place, failure, request):
    """A full disk, a write that makes no progress, or a file that does not hold what was read: the release
    fails, the target does not appear, nothing is left in the store."""
    folder = _folder(place, tmp_path, request)
    before = tree(folder)
    real, state = os.write, {"calls": 0}
    last_stage = 2 if place == "other" else 1                # across file systems the second copy is the one hit

    def write(fd, data):
        state["calls"] += 1
        hit = state["calls"] == last_stage
        if hit and failure == "no space":
            raise OSError(errno.ENOSPC, "No space left on device")
        if hit and failure == "nothing written":
            return 0
        if hit and failure == "other bytes on disk":
            return real(fd, bytes(len(data)))                # the right number of bytes, but zeros
        if hit and failure == "shorter on disk":
            real(fd, bytes(data)[:3])
            return len(data)                                 # claims everything was written
        return real(fd, data)
    monkeypatch.setattr(output.os, "write", write)
    with pytest.raises((StoreError, OSError)) as caught:
        put_out(root, "offen", folder / "bericht", files={"index.html": PAGE})
    monkeypatch.undo()
    if failure in ("other bytes on disk", "shorter on disk"):
        assert "was not written completely" in str(caught.value)
    assert not (folder / "bericht").exists()
    assert [p for p in tree(folder) if not p.startswith("store")] == [p for p in before if not p.startswith("store")]
    assert state["calls"] >= last_stage


# -- across file systems: the same checks as on one ------------------------------------------------------

def _tamper_hidden(shm, change, tmp_path):
    [hidden] = [p for p in shm.iterdir() if p.name.startswith(".bericht.unfertig-")]
    content = hidden / "inhalt"
    os.chmod(content, 0o700)
    if change == "content":
        os.chmod(content / "index.html", 0o600)
        (content / "index.html").write_text("<p>etwas anderes, Geschütztes</p>")
        os.chmod(content / "index.html", 0o400)
    elif change == "same content, other file":
        (content / "index.html").unlink()
        (content / "index.html").write_text(PAGE)
        os.chmod(content / "index.html", 0o400)
    elif change == "added":
        (content / "geheim.txt").write_text("nicht entschieden")
    elif change == "removed":
        (content / "kern" / "seite.css").unlink()
    elif change == "replaced by a link":
        (tmp_path / "geheim.txt").write_text("nicht für draußen")
        (content / "index.html").unlink()
        (content / "index.html").symlink_to(tmp_path / "geheim.txt")


@other_file_system
@pytest.mark.parametrize("change", ["content", "same content, other file", "added", "removed", "replaced by a link"])
@pytest.mark.parametrize("moment", ["before placing", "at the very move"])
def test_the_copy_on_the_other_file_system_is_checked_like_the_sealed_files(root, shm, tmp_path, monkeypatch, change, moment):
    """The copy next to the target is read-only, its files' identity is recorded, and it is compared before
    and after it is placed. A change by another process there is refused, or the output is taken back."""
    if moment == "before placing":
        real = output._place_checked

        def place(holder_fd, holder_name, content_fd, expected, parent_fd, name, single, *modes):
            _tamper_hidden(shm, change, tmp_path)
            real(holder_fd, holder_name, content_fd, expected, parent_fd, name, single, *modes)
        monkeypatch.setattr(output, "_place_checked", place)
        wanted = ("changed after the decision", "no plain file")
    else:
        real = output._place_directory

        def place(source_fd, source, parent_fd, name):
            _tamper_hidden(shm, change, tmp_path)
            real(source_fd, source, parent_fd, name)
        monkeypatch.setattr(output, "_place_directory", place)
        wanted = ("the output was removed again", "no plain file")
    text = refusal(lambda: put_out(root, "offen", shm / "bericht"))
    assert any(part in text for part in wanted), text
    assert tree(shm) == []                                    # neither the output nor the hidden directory


@other_file_system
def test_the_copy_on_the_other_file_system_is_read_only_until_it_is_placed(root, shm, monkeypatch):
    seen = {}
    real = output._place_checked

    def place(holder_fd, holder_name, content_fd, expected, parent_fd, name, single, *modes):
        [hidden] = [p for p in shm.iterdir() if p.name.startswith(".bericht.unfertig-")]
        seen["hidden"] = oct(hidden.stat().st_mode & 0o777)
        seen["files"] = sorted(oct(p.stat().st_mode & 0o777) for p in (hidden / "inhalt").rglob("*") if p.is_file())
        real(holder_fd, holder_name, content_fd, expected, parent_fd, name, single, *modes)
    monkeypatch.setattr(output, "_place_checked", place)
    put_out(root, "offen", shm / "bericht")
    assert seen == {"hidden": "0o700", "files": ["0o400", "0o400"]}
    assert oct((shm / "bericht" / "index.html").stat().st_mode & 0o777) == "0o644"      # usual permissions once placed
    assert oct((shm / "bericht").stat().st_mode & 0o777) == "0o755"


def test_an_output_that_cannot_be_taken_back_says_that_it_is_still_there(root, tmp_path, monkeypatch):
    real_place, real_remove = output._place_directory, output._remove_tree

    def place(source_fd, source, parent_fd, name):
        _tamper_sealed(root, "content", tmp_path)
        real_place(source_fd, source, parent_fd, name)

    def remove(parent_fd, name, expected=None):
        if name == "bericht":
            raise output.NotRemoved("bericht could not be emptied (Permission denied)")
        return real_remove(parent_fd, name, expected)
    monkeypatch.setattr(output, "_place_directory", place)
    monkeypatch.setattr(output, "_remove_tree", remove)
    text = refusal(lambda: put_out(root, "offen", tmp_path / "bericht"))
    assert "could NOT be removed again" in text and "look at bericht" in text
    monkeypatch.undo()
    os.chmod(tmp_path / "bericht", 0o700)
    shutil.rmtree(tmp_path / "bericht")


# -- what became of the output, in every error after the placing ----------------------------------------

def outcome(call):
    with pytest.raises(StoreError) as caught:
        call()
    return caught.value.output, str(caught.value)


def test_an_error_before_the_placing_says_that_nothing_was_placed(root, tmp_path):
    assert outcome(lambda: put_out(root, "ohne", tmp_path / "aus"))[0] == output.NOT_PLACED
    (tmp_path / "datei").write_text("bleibt")
    assert outcome(lambda: put_out(root, "offen", tmp_path / "datei", files={"a": "x"}, single="a"))[0] == output.NOT_PLACED


@pytest.mark.parametrize("failing", ["stat of the checked file", "opening the placed file", "stat of the placed file"])
def test_a_single_file_that_cannot_be_examined_after_it_was_placed_is_taken_back(root, tmp_path, monkeypatch, failing):
    """The link into the target has been made. Then the file system refuses the look at it. That counts as
    "not as checked": the file is removed again, and the error says so."""
    real_place, real_stat, real_open, real_fstat = output._place_file, os.stat, os.open, os.fstat
    state = {"placed": False}

    def place(source_fd, source, parent_fd, name):
        real_place(source_fd, source, parent_fd, name)
        state["placed"] = True

    def stat_(path, *args, **kwargs):
        if state["placed"] and failing == "stat of the checked file" and path == "a.md":
            state["placed"] = False
            raise OSError(errno.EIO, "Input/output error")
        return real_stat(path, *args, **kwargs)

    def open_(path, flags, *args, **kwargs):
        if state["placed"] and failing == "opening the placed file" and path == "k.md":
            state["placed"] = False
            raise OSError(errno.EACCES, "Permission denied")
        return real_open(path, flags, *args, **kwargs)

    def fstat_(fd):
        if state["placed"] and failing == "stat of the placed file" and state.get("opened") == fd:
            state["placed"] = False
            raise OSError(errno.EIO, "Input/output error")
        return real_fstat(fd)

    def open_recording(path, flags, *args, **kwargs):
        fd = open_(path, flags, *args, **kwargs)
        if state["placed"] and path == "k.md":
            state["opened"] = fd
        return fd
    monkeypatch.setattr(output, "_place_file", place)
    monkeypatch.setattr(output.os, "stat", stat_)
    monkeypatch.setattr(output.os, "open", open_recording)
    monkeypatch.setattr(output.os, "fstat", fstat_)
    what, text = outcome(lambda: put_out(root, "offen", tmp_path / "k.md", files={"a.md": "# Entwurf"}, single="a.md"))
    monkeypatch.undo()
    assert what == output.TAKEN_BACK and "the output was removed again" in text
    assert not (tmp_path / "k.md").exists()


def test_a_single_file_that_cannot_be_examined_and_not_removed_is_said_to_be_still_there(root, tmp_path, monkeypatch):
    real_place, real_open, real_unlink = output._place_file, os.open, os.unlink
    state = {"placed": False}

    def place(source_fd, source, parent_fd, name):
        real_place(source_fd, source, parent_fd, name)
        state["placed"] = True

    def open_(path, flags, *args, **kwargs):
        if state["placed"] and path == "k.md":
            raise OSError(errno.EACCES, "Permission denied")
        return real_open(path, flags, *args, **kwargs)

    def unlink(path, **kwargs):
        if state["placed"] and path == "k.md":
            raise OSError(errno.EPERM, "Operation not permitted")
        return real_unlink(path, **kwargs)
    monkeypatch.setattr(output, "_place_file", place)
    monkeypatch.setattr(output.os, "open", open_)
    monkeypatch.setattr(output.os, "unlink", unlink)
    what, text = outcome(lambda: put_out(root, "offen", tmp_path / "k.md", files={"a.md": "# Entwurf"}, single="a.md"))
    monkeypatch.undo()
    assert what == output.IN_TARGET and "could NOT be removed again" in text and "look at k.md" in text
    assert (tmp_path / "k.md").read_text() == "# Entwurf"            # as the error says: it is there


@pytest.mark.parametrize("step, single", [("fchmod", True), ("open up", False), ("fsync of the folder", True),
                                          ("fsync of the folder", False)])
def test_a_last_step_that_fails_leaves_the_complete_output_and_says_so(root, tmp_path, monkeypatch, step, single):
    """The output was placed and found as checked. Giving it its usual permissions, or making its entry
    durable, fails. It stays, complete, and the caller is told that it is in the target."""
    real_place_file, real_place_dir, real_fchmod, real_fsync = (output._place_file, output._place_directory, os.fchmod,
                                                                 os.fsync)
    state = {"placed": False}

    def placed(real):
        def place(*args):
            real(*args)
            state["placed"] = True
        return place

    def fchmod(fd, mode):
        if state["placed"] and step == "fchmod" and mode == 0o644:
            raise OSError(errno.EPERM, "Operation not permitted")
        return real_fchmod(fd, mode)

    def open_up(fd, modes=None):
        raise OSError(errno.EPERM, "Operation not permitted")

    def fsync(fd):
        if state["placed"] and step == "fsync of the folder":
            raise OSError(errno.EIO, "Input/output error")
        return real_fsync(fd)
    monkeypatch.setattr(output, "_place_file", placed(real_place_file))
    monkeypatch.setattr(output, "_place_directory", placed(real_place_dir))
    monkeypatch.setattr(output.os, "fchmod", fchmod)
    monkeypatch.setattr(output.os, "fsync", fsync)
    if step == "open up":
        monkeypatch.setattr(output, "_open_up", open_up)
    if single:
        what, text = outcome(lambda: put_out(root, "offen", tmp_path / "k.md", files={"a.md": "# Entwurf"}, single="a.md"))
    else:
        what, text = outcome(lambda: put_out(root, "offen", tmp_path / "bericht"))
    monkeypatch.undo()
    assert what == output.IN_TARGET and "lies complete at" in text and "a last step failed" in text
    if single:
        assert (tmp_path / "k.md").read_text() == "# Entwurf"
    else:
        os.chmod(tmp_path / "bericht", 0o755)
        assert (tmp_path / "bericht" / "index.html").read_text() == PAGE
        for path in [tmp_path / "bericht", *(tmp_path / "bericht").rglob("*")]:
            os.chmod(path, 0o755 if path.is_dir() else 0o644)
    assert not [p for p in (root / output.STAGING).iterdir() if p.is_dir()]     # the staging is gone all the same
    if step == "fsync of the folder":
        # K2 (#192, 5.5; justified change of this test): with every fsync failing, the removal of the staging is
        # not proven, so its markers stay (its lock and its deletion identity, no content) until a sweep without
        # the fault removes them; nothing of the content stays.
        left = [p.name for p in (root / output.STAGING).iterdir() if not TARGET_LOCK.fullmatch(p.name)]
        assert left and all(name.endswith((".lock", ".epoche")) for name in left), left
        swept = output.sweep(context(root, "offen"))
        assert swept.left == [] and swept.running == []


def test_taking_back_and_refusing_say_what_became_of_a_directory(root, tmp_path, monkeypatch):
    real = output._place_directory

    def place(source_fd, source, parent_fd, name):
        _tamper_sealed(root, "content", tmp_path)
        real(source_fd, source, parent_fd, name)
    monkeypatch.setattr(output, "_place_directory", place)
    what, _ = outcome(lambda: put_out(root, "offen", tmp_path / "bericht"))
    assert what == output.TAKEN_BACK and not (tmp_path / "bericht").exists()


# -- the marker of an interrupted copy outlives a removal that fails half way -----------------------------

@other_file_system
def test_a_removal_that_fails_half_way_keeps_the_marker_for_the_next_attempt(root, shm, monkeypatch):
    """The marker file is what tells the next sweep that the directory is the writer's. It goes last: if it
    went first and the rest could not be removed, the remains would never be recognized again."""
    record, hidden = _interrupted_copy(root, shm)
    [marker] = list(hidden.glob(".oi-ausgabe-*"))
    real_listdir, real_unlink = os.listdir, os.unlink

    def listdir(fd):                                    # the worst order: the marker first
        return sorted(real_listdir(fd), key=lambda name: not name.startswith(".oi-ausgabe-"))

    def unlink(name, **kwargs):
        if str(name).endswith(".html"):
            raise PermissionError(13, "Permission denied")
        return real_unlink(name, **kwargs)
    monkeypatch.setattr(output.os, "listdir", listdir)
    monkeypatch.setattr(output.os, "unlink", unlink)
    swept = output.sweep(context(root, "offen"))
    assert str(hidden) not in swept.removed and marker.is_file() and record.is_file()
    monkeypatch.setattr(output.os, "unlink", real_unlink)          # the cause is gone; the order stays the worst
    swept = output.sweep(context(root, "offen"))
    assert str(hidden) in swept.removed and swept.left == [] and not hidden.exists() and not record.exists()


# -- checkpoint 2: the permissions a caller staged its files with -----------------------------------------

@pytest.mark.parametrize("single", [False, True], ids=["folder", "single file"])
def test_placed_files_keep_the_permissions_they_were_staged_with(root, tmp_path, single):
    """The frozen report export writes its files for the operator only (0600); the writer must not widen that.
    Never more than 0755, and the owner can always read and write."""
    sha = original(root, "offen", TEXT).sha256
    with output.staging(context(root, "offen")) as stage:
        for name, mode in (("privat.json", 0o600), ("seite.html", 0o644), ("weit.sh", 0o777)):
            if single and name != "privat.json":
                continue
            (stage.path / name).write_text("x", encoding="utf-8")
            os.chmod(stage.path / name, mode)
        target = tmp_path / ("p.json" if single else "aus")
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target,
                      single="privat.json" if single else None)
    if single:
        assert oct(target.stat().st_mode & 0o777) == "0o600"
    else:
        assert {p.name: oct(p.stat().st_mode & 0o777) for p in target.iterdir()} == {
            "privat.json": "0o600", "seite.html": "0o644", "weit.sh": "0o755"}


# -- fourth review: an error after the placing is never reported as "not placed" ------------------------------

@pytest.mark.parametrize("single", [False, True], ids=["folder", "single file"])
@pytest.mark.parametrize("step", ["removing the staging", "closing after the check", "withdrawing the permit"])
def test_an_error_of_cleaning_up_after_the_placing_is_not_reported_as_not_placed(root, tmp_path, monkeypatch,
                                                                              single, step):
    """The output lies complete in the target; then a step of cleaning up fails. Either the release succeeds
    (the staging is left for the next sweep) or its error says ``in target``. On ``8b88937`` the error of such
    a step carried ``not placed``."""
    target = tmp_path / ("k.md" if single else "bericht")
    state = {"placed": False}
    real_file, real_dir = output._place_file, output._place_directory

    def placed(real):
        def place(*args):
            real(*args)
            state["placed"] = True
        return place
    monkeypatch.setattr(output, "_place_file", placed(real_file))
    monkeypatch.setattr(output, "_place_directory", placed(real_dir))
    if step == "removing the staging":
        real_remove = output._remove_tree

        def remove(parent_fd, name, *args, **options):
            if state["placed"] and name != "geprueft":
                raise OSError(errno.EIO, "Input/output error")
            return real_remove(parent_fd, name, *args, **options)
        monkeypatch.setattr(output, "_remove_tree", remove)
    elif step == "closing after the check":
        real_fstat = output.os.fstat

        def fstat(fd):
            if state["placed"] and not state.get("raised"):
                state["raised"] = True
                raise RuntimeError("an error no step expects")
            return real_fstat(fd)
        monkeypatch.setattr(output.os, "fstat", fstat)
    else:
        def withdraw(permit):
            if state["placed"]:
                raise RuntimeError("an error no step expects")
        monkeypatch.setattr(output.protection, "withdraw", withdraw)
    try:
        if single:
            put_out(root, "offen", target, files={"a.md": "# Entwurf"}, single="a.md")
        else:
            put_out(root, "offen", target)
        outcome_ = "released"
    except Exception as error:  # noqa: BLE001 - whatever is raised must say where the output is
        outcome_ = getattr(error, "output", "no outcome named")
    monkeypatch.undo()
    assert state["placed"] and os.path.lexists(target)
    assert outcome_ in ("released", output.IN_TARGET, output.TAKEN_BACK), outcome_
    if outcome_ == output.TAKEN_BACK:
        assert not os.path.lexists(target)
    swept = output.sweep(context(root, "offen"))          # what could not be removed then is removed now
    assert swept.left == [] and (step != "removing the staging" or swept.removed)


# -- review of checkpoint 2 (B3): taking an output back, for a caller whose own record failed -----------------

@pytest.mark.parametrize("single", [False, True], ids=["folder", "single file"])
def test_take_back_removes_only_what_this_staging_placed(root, tmp_path, single):
    ctx = context(root, "offen")
    sha = original(root, "offen", TEXT).sha256
    target = tmp_path / ("k.md" if single else "bericht")
    with output.staging(ctx) as stage:
        assert stage.take_back() == output.NOT_PLACED                      # nothing placed yet
        (stage.path / "a.md").write_text("# Entwurf", encoding="utf-8")
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target,
                      single="a.md" if single else None)
        assert os.path.lexists(target)
        assert stage.take_back() == output.TAKEN_BACK and not os.path.lexists(target)
        assert stage.take_back() == output.NOT_PLACED                      # taken back by the writer: nothing is out
    assert tree(tmp_path) == ["store"] or not [p for p in tmp_path.iterdir() if p.name != "store"]


@pytest.mark.parametrize("what", ["another folder at the name", "another file at the name", "the folder was exchanged",
                                  "the folder was moved away", "nothing at the name"])
def test_take_back_does_not_take_a_missing_output_for_one_that_never_went_out(root, tmp_path, what):
    """Review of ``aab3125``: the output was placed, then it or its folder was moved. That it is not found is
    no proof that nothing went out. ``take_back`` reported ``not placed`` for a folder that was gone and for a
    name that was empty; now it says that the whereabouts are unknown, names the place, and removes nothing."""
    ctx = context(root, "offen")
    sha = original(root, "offen", TEXT).sha256
    (tmp_path / "ziel").mkdir()
    target = tmp_path / "ziel" / "bericht"
    with output.staging(ctx) as stage:
        (stage.path / "a.md").write_text("# Entwurf", encoding="utf-8")
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target)
        if what in ("the folder was exchanged", "the folder was moved away"):
            (tmp_path / "ziel").rename(tmp_path / "ziel-alt")
            if what == "the folder was exchanged":
                (tmp_path / "ziel" / "bericht").mkdir(parents=True)
                (tmp_path / "ziel" / "bericht" / "fremd.txt").write_text("fremd")
        else:
            target.rename(tmp_path / "beiseite")
            if what == "another folder at the name":
                target.mkdir()
                (target / "fremd.txt").write_text("fremd")
            elif what == "another file at the name":
                target.write_text("fremd")
        with pytest.raises(StoreError) as caught:
            stage.take_back()
        assert caught.value.output == output.UNKNOWN and "not known" in str(caught.value)
        assert str(target) in str(caught.value)                             # the place it was put in is named
    if what in ("another folder at the name", "the folder was exchanged"):
        assert (target / "fremd.txt").read_text() == "fremd"                # not ours: not touched
    elif what == "another file at the name":
        assert target.read_text() == "fremd"
    kept = tmp_path / "ziel-alt" / "bericht" if "folder was" in what else tmp_path / "beiseite"
    assert (kept / "a.md").read_text() == "# Entwurf"                       # and what was moved away is not followed


def test_undo_lets_the_callers_error_go_on_or_says_that_the_output_could_not_be_removed(root, tmp_path):
    ctx = context(root, "offen")
    sha = original(root, "offen", TEXT).sha256
    target, failure = tmp_path / "bericht", RuntimeError("the commit failed")
    with output.staging(ctx) as stage:
        (stage.path / "a.md").write_text("# Entwurf", encoding="utf-8")
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target)
        output.undo(stage, failure)                                          # taken back: the caller raises its own error
        assert failure.output == output.TAKEN_BACK and not target.exists()
    with output.staging(ctx) as stage:
        (stage.path / "a.md").write_text("# Entwurf", encoding="utf-8")
        stage.release(AUTHORITY, originals_subject([sha]), Output.THIRD_PARTY, PURPOSE, target)
        target.rename(tmp_path / "beiseite")
        target.mkdir()
        with pytest.raises(StoreError) as caught:
            output.undo(stage, failure)
        assert caught.value.output == output.UNKNOWN and caught.value.__cause__ is failure

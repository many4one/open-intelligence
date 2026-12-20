"""Paket 13, datenschicht-2 (ADR-079 section 11.5, section 7): the preview puts this software's KERN files beside
its page and overwrites nothing there: no foreign file, nothing behind a link, no folder in the store."""

import os
import threading

import pytest

from open_intelligence.comparison import pages
from open_intelligence.knowledge.store import KnowledgeError
from test_export import no_network, root, rules, setup  # noqa: F401  (fixtures)

CSS = "kern.min.css"


def _preview(s, path):
    return s["exporter"].preview("bericht", path)


def test_a_second_preview_in_the_same_folder_keeps_the_identical_kern_files(setup, tmp_path):
    first = _preview(setup, tmp_path / "v" / "a.html")
    before = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in (tmp_path / "v" / "kern").rglob("*") if p.is_file()}
    assert len(before) == len(pages.KERN_FILES)
    _preview(setup, tmp_path / "v" / "b.html")
    after = {p: (p.stat().st_ino, p.stat().st_mtime_ns) for p in (tmp_path / "v" / "kern").rglob("*") if p.is_file()}
    assert after == before and first.exists()
    assert not [p for p in (tmp_path / "v").rglob(".oi-kern-*")]


@pytest.mark.parametrize("name", [CSS, "fonts/FiraSans-Regular.woff2", "README.md"])
def test_a_foreign_file_in_kern_refuses_before_the_page_and_stays(setup, tmp_path, name):
    target = tmp_path / "v" / "kern" / name
    target.parent.mkdir(parents=True)
    target.write_text("meine eigene Datei")
    with pytest.raises(KnowledgeError, match=f"no preview: kern/{name} exists.*overwrites nothing"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert target.read_text() == "meine eigene Datei"
    assert not (tmp_path / "v" / "seite.html").exists()
    assert sorted(p.relative_to(tmp_path / "v").as_posix() for p in (tmp_path / "v").rglob("*")) == sorted(
        {"kern", f"kern/{name}"} | ({"kern/fonts"} if "/" in name else set()))


def test_a_foreign_file_of_the_same_size_refuses(setup, tmp_path):
    size = len((pages.KERN_DIR / CSS).read_bytes())
    target = tmp_path / "v" / "kern" / CSS
    target.parent.mkdir(parents=True)
    target.write_bytes(b"x" * size)
    with pytest.raises(KnowledgeError, match="overwrites nothing"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert target.read_bytes() == b"x" * size


@pytest.mark.parametrize("thing", ["folder", "dangling link", "pipe"])
def test_something_else_at_a_kern_file_refuses_and_stays(setup, tmp_path, thing):
    target = tmp_path / "v" / "kern" / CSS
    target.parent.mkdir(parents=True)
    if thing == "folder":
        target.mkdir()
    elif thing == "dangling link":
        target.symlink_to(tmp_path / "nirgends")
    else:
        os.mkfifo(target)
    with pytest.raises(KnowledgeError, match="overwrites nothing"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert os.path.lexists(target) and not (tmp_path / "nirgends").exists()


def test_a_link_at_a_kern_file_is_not_followed(setup, tmp_path):
    victim = tmp_path / "opfer.txt"
    victim.write_text("bleibt")
    (tmp_path / "v" / "kern").mkdir(parents=True)
    (tmp_path / "v" / "kern" / CSS).symlink_to(victim)
    with pytest.raises(KnowledgeError, match="overwrites nothing"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert victim.read_text() == "bleibt" and (tmp_path / "v" / "kern" / CSS).is_symlink()


def test_a_link_to_an_identical_file_is_refused_too(setup, tmp_path):
    copy = tmp_path / "copy.css"
    copy.write_bytes((pages.KERN_DIR / CSS).read_bytes())
    (tmp_path / "v" / "kern").mkdir(parents=True)
    (tmp_path / "v" / "kern" / CSS).symlink_to(copy)
    with pytest.raises(KnowledgeError, match="overwrites nothing"):
        _preview(setup, tmp_path / "v" / "seite.html")


@pytest.mark.parametrize("where", ["kern", "kern/fonts"])
def test_a_linked_kern_folder_is_not_followed_even_into_the_store(setup, root, tmp_path, where):
    inside = root / "fremd"
    inside.mkdir()
    (tmp_path / "v" / "kern").mkdir(parents=True) if where == "kern/fonts" else (tmp_path / "v").mkdir()
    (tmp_path / "v" / where).symlink_to(inside, target_is_directory=True)
    with pytest.raises(KnowledgeError, match="is not a folder of this software's KERN files"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert list(inside.iterdir()) == [] and not (tmp_path / "v" / "seite.html").exists()


def test_a_file_where_kern_belongs_refuses(setup, tmp_path):
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "kern").write_text("kein Ordner")
    with pytest.raises(KnowledgeError, match="not a folder"):
        _preview(setup, tmp_path / "v" / "seite.html")
    assert (tmp_path / "v" / "kern").read_text() == "kein Ordner"


def test_a_target_in_the_store_leaves_no_folder_there(setup, root):
    with pytest.raises(KnowledgeError, match="outside the store"):
        _preview(setup, root / "neu" / "tief" / "seite.html")
    assert not (root / "neu").exists()


def test_a_foreign_file_made_after_the_check_is_not_overwritten(setup, tmp_path, monkeypatch):
    """Race: someone puts a file at a KERN name while the page is made."""
    folder = tmp_path / "v"
    real = pages.check_assets

    def check_then_race(fd):
        real(fd)
        (folder / "kern").mkdir()
        (folder / "kern" / CSS).write_text("dazwischen")
    monkeypatch.setattr(pages, "check_assets", check_then_race)
    with pytest.raises(KnowledgeError, match="written to .*seite.html, but its KERN files were not.*not this software"):
        _preview(setup, folder / "seite.html")
    assert (folder / "kern" / CSS).read_text() == "dazwischen"
    assert not [p for p in folder.rglob(".oi-kern-*")]


def test_a_link_made_after_the_check_is_not_followed(setup, tmp_path, monkeypatch):
    folder, victim = tmp_path / "v", tmp_path / "opfer.txt"
    victim.write_text("bleibt")
    real = pages.check_assets

    def check_then_race(fd):
        real(fd)
        (folder / "kern").mkdir()
        (folder / "kern" / CSS).symlink_to(victim)
    monkeypatch.setattr(pages, "check_assets", check_then_race)
    with pytest.raises(KnowledgeError, match="KERN files were not"):
        _preview(setup, folder / "seite.html")
    assert victim.read_text() == "bleibt"


def test_a_folder_exchanged_while_the_page_is_made_gets_no_kern_files(setup, tmp_path, monkeypatch):
    folder = tmp_path / "v"
    real = pages.check_assets

    def check_then_exchange(fd):
        real(fd)
        folder.rename(tmp_path / "alt")
        folder.mkdir()
    monkeypatch.setattr(pages, "check_assets", check_then_exchange)
    with pytest.raises(KnowledgeError, match="was exchanged"):
        _preview(setup, folder / "seite.html")
    assert not (tmp_path / "alt" / "kern").exists() and not (folder / "kern").exists()


def test_two_previews_into_one_folder_at_once_both_succeed(setup, tmp_path):
    folder, errors, barrier = tmp_path / "v", [], threading.Barrier(2)

    def one(name):
        barrier.wait()
        try:
            _preview(setup, folder / name)
        except Exception as error:   # noqa: BLE001 — collected and asserted below
            errors.append(error)
    threads = [threading.Thread(target=one, args=(n,)) for n in ("a.html", "b.html")]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    assert errors == []
    for name in pages.KERN_FILES:
        assert (folder / "kern" / name).read_bytes() == (pages.KERN_DIR / name).read_bytes()


def test_add_assets_never_replaces_under_a_concurrent_writer(tmp_path):
    """Direct: many writers into one folder; every file complete, no temporary file left."""
    (tmp_path / "v").mkdir()
    fds = [os.open(tmp_path / "v", os.O_RDONLY) for _ in range(8)]
    errors = []

    def go(fd):
        try:
            pages.add_assets(fd)
        except Exception as error:   # noqa: BLE001
            errors.append(error)
    threads = [threading.Thread(target=go, args=(fd,)) for fd in fds]
    [t.start() for t in threads]
    [t.join(60) for t in threads]
    [os.close(fd) for fd in fds]
    assert errors == []
    assert sorted(p.relative_to(tmp_path / "v" / "kern").as_posix()
                  for p in (tmp_path / "v" / "kern").rglob("*") if p.is_file()) == sorted(pages.KERN_FILES)


@pytest.mark.parametrize("first", ["missing", "foreign"])
def test_without_hard_links_the_files_are_created_in_place_and_nothing_is_replaced(tmp_path, monkeypatch, first):
    import errno

    def no_links(*args, **kwargs):
        raise OSError(errno.ENOTSUP, "Operation not supported")
    monkeypatch.setattr(pages.os, "link", no_links)
    (tmp_path / "v" / "kern").mkdir(parents=True)
    if first == "foreign":
        (tmp_path / "v" / "kern" / CSS).write_text("meins")
    fd = os.open(tmp_path / "v", os.O_RDONLY)
    try:
        if first == "foreign":
            with pytest.raises(pages.AssetsInTheWay):
                pages.add_assets(fd)
            assert (tmp_path / "v" / "kern" / CSS).read_text() == "meins"
        else:
            assert sorted(pages.add_assets(fd)) == sorted(pages.KERN_FILES)
            for name in pages.KERN_FILES:
                assert (tmp_path / "v" / "kern" / name).read_bytes() == (pages.KERN_DIR / name).read_bytes()
    finally:
        os.close(fd)
    assert not list((tmp_path / "v").rglob(".oi-kern-*"))


def test_a_folder_removed_while_the_page_is_made_is_a_refusal_of_the_kern_files(tmp_path):
    """The identity of the held folder cannot be compared (it is gone): a refusal, no raw error, nothing made."""
    folder = tmp_path / "v"
    folder.mkdir()
    with pages.assets_beside(folder) as add:
        folder.rename(tmp_path / "weg")
        with pytest.raises(pages.AssetsInTheWay, match="the folder of the page was removed or exchanged"):
            add()
    assert not (tmp_path / "weg" / "kern").exists() and not folder.exists()


@pytest.mark.parametrize("where", ["folder", "parent"])
def test_a_file_where_the_folder_of_the_page_belongs_refuses_and_stays(setup, tmp_path, where):
    (tmp_path / "datei").write_text("meins")
    target = tmp_path / "datei" / "seite.html" if where == "folder" else tmp_path / "datei" / "unter" / "seite.html"
    with pytest.raises(KnowledgeError, match="no preview: the folder of the page is a file"):
        _preview(setup, target)
    assert (tmp_path / "datei").read_text() == "meins"


def test_the_refusals_name_no_absolute_path(setup, tmp_path):
    target = tmp_path / "v" / "kern" / CSS
    target.parent.mkdir(parents=True)
    target.write_text("meins")
    with pytest.raises(KnowledgeError) as refused:
        _preview(setup, tmp_path / "v" / "seite.html")
    assert str(tmp_path) not in str(refused.value) and "/v/" not in str(refused.value)

"""#207 Paket 13, open points of p13-befunde-C.md:

1. A target in the store is found by the identity of its folders, not only by the text of its path: on a file system
   that does not tell upper from lower case (the default on macOS), ``…/STORE/x`` is ``…/store/x``. The writer
   (``data/output.py``), the preview, the export and the case package refuse it and leave nothing in the store.
2. A foreign file that begins with the bytes of a KERN file and is longer is not taken for it.
3. A preview page named ``kern`` is refused before the page is made (the KERN files go into ``kern/`` beside it).

Synthetic stores only; no network."""

import os
from pathlib import Path

import pytest

from open_intelligence.cases import package
from open_intelligence.cases.store import CaseStore
from open_intelligence.comparison import pages
from open_intelligence.data import output
from open_intelligence.knowledge.store import KnowledgeError
from test_export import PURPOSE, no_network, root, rules, setup  # noqa: F401  (fixtures)
from test_k1_file_ways import a_case, rep, workspace
from test_output_writer import put_out, refusal

CSS = "kern.min.css"


def _other_spelling(path: Path) -> Path:
    """The same folder under another spelling of its name; skipped where the file system tells the two apart."""
    variant = path.parent / path.name.swapcase()
    if not variant.exists() or not os.path.samefile(variant, path):
        pytest.skip("this file system tells upper from lower case")
    return variant


# -- 1. another spelling of the store ------------------------------------------------------------------------------

def test_in_store_finds_another_spelling_of_the_store(tmp_path):
    store = tmp_path / "store"
    (store / "innen").mkdir(parents=True)
    variant = _other_spelling(store)
    assert output.in_store(variant, store)
    assert output.in_store(variant / "innen" / "neu" / "tief", store)       # not there yet: its folders decide
    assert not output.in_store(tmp_path / "daneben", store)
    assert not output.in_store(tmp_path, store)


def test_in_store_by_text_alone_when_the_store_is_not_there_yet(tmp_path):
    store = tmp_path / "store"
    assert output.in_store(store / "x", store) and not output.in_store(tmp_path / "y", store)


def test_the_writer_refuses_a_target_under_another_spelling_of_the_store(tmp_path):
    store = workspace(tmp_path)
    variant = _other_spelling(store)
    before = set(os.listdir(store))
    assert "outside the store" in refusal(lambda: put_out(store, "offen", variant / "aus"))
    assert not (store / "aus").exists() and not (store / "AUS").exists()
    assert set(os.listdir(store)) - before <= {str(output.STAGING)}


def test_the_preview_refuses_another_spelling_of_the_store_and_makes_nothing_there(setup, root):
    variant = _other_spelling(root)
    with pytest.raises(KnowledgeError, match="outside the store"):
        setup["exporter"].preview("bericht", variant / "x" / "seite.html")
    assert not (root / "x").exists()


def test_the_export_refuses_another_spelling_of_the_store_and_makes_nothing_there(setup, root):
    variant = _other_spelling(root)
    with pytest.raises(KnowledgeError, match="outside the store"):
        setup["exporter"].export("bericht", variant / "neu" / "ex", purpose=PURPOSE, actor="jutta")
    assert not (root / "neu").exists()


def test_the_case_package_refuses_another_spelling_of_the_store_and_records_no_release(tmp_path):
    store = workspace(tmp_path)
    ctx, *_ = a_case(store, "offen", tmp_path)
    variant = _other_spelling(store)
    with pytest.raises(package.PackageError, match="outside the store"):
        package.build(CaseStore(ctx), "f", variant / "pk", recipient="Empfängerin", purpose="Weitergabe",
                      actor=rep.ACTOR, store_root=str(variant), workspace="offen", pdf=False)
    assert not (store / "pk").exists()
    assert CaseStore(ctx).releases("f") == []


# -- 2. a longer file with the same beginning ----------------------------------------------------------------------

def test_a_longer_file_that_begins_with_the_kern_bytes_is_refused_and_stays(setup, tmp_path):
    target = tmp_path / "v" / "kern" / CSS
    target.parent.mkdir(parents=True)
    foreign = (pages.KERN_DIR / CSS).read_bytes() + b"\n/* meins */"
    target.write_bytes(foreign)
    with pytest.raises(KnowledgeError, match=f"kern/{CSS} exists.*overwrites nothing"):
        setup["exporter"].preview("bericht", tmp_path / "v" / "seite.html")
    assert target.read_bytes() == foreign
    assert not (tmp_path / "v" / "seite.html").exists()


def test_the_comparison_of_a_kern_file_reads_one_byte_past_its_length(tmp_path):
    data = (pages.KERN_DIR / CSS).read_bytes()
    (tmp_path / "gleich").write_bytes(data)
    (tmp_path / "laenger").write_bytes(data + b"x")
    (tmp_path / "kuerzer").write_bytes(data[:-1])
    fd = os.open(tmp_path, os.O_RDONLY)
    try:
        assert pages._same_file(fd, "gleich", data) is True
        assert pages._same_file(fd, "laenger", data) is False
        assert pages._same_file(fd, "kuerzer", data) is False
        assert pages._same_file(fd, "fehlt", data) is None
    finally:
        os.close(fd)


# -- 3. a page named kern ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["kern", "KERN", "Kern"])
def test_a_preview_page_named_kern_is_refused_before_anything_is_made(setup, tmp_path, name):
    with pytest.raises(KnowledgeError, match="named kern") as refused:
        setup["exporter"].preview("bericht", tmp_path / "v" / name)
    assert not (tmp_path / "v").exists()
    assert str(tmp_path) not in str(refused.value)


def test_a_page_whose_name_only_contains_kern_is_written(setup, tmp_path):
    page = setup["exporter"].preview("bericht", tmp_path / "v" / "kern.html")
    assert page.is_file() and (tmp_path / "v" / "kern" / CSS).is_file()

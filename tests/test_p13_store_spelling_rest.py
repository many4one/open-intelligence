"""#207 Paket 13, open points 2 and 3 of p13-befunde-D.md: ``collection export`` and ``case package --report`` find
another spelling of the store too (on a file system that does not tell upper from lower case, ``…/STORE`` is
``…/store``). The export leaves no folder there and records nothing; a file of the store is no report under any
spelling. Synthetic stores only; no network."""

import os
from types import SimpleNamespace

import pytest

from open_intelligence.cases import package
from open_intelligence.knowledge.store import KnowledgeError
from test_collections import book, made, plain_store, prepared, root  # noqa: F401  (fixtures)
from test_shared_use import RELEASE


def _other_spelling(path):
    variant = path.parent / path.name.swapcase()
    if not variant.exists() or not os.path.samefile(variant, path):
        pytest.skip("this file system tells upper from lower case")
    return variant


def test_the_collection_export_refuses_another_spelling_of_the_store_and_makes_nothing_there(root, made):
    _, _, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    variant = _other_spelling(root)
    before = set(os.listdir(root))
    with pytest.raises(KnowledgeError, match="outside the store"):
        collections.export("band", variant / "neu" / "ex", purpose=RELEASE, actor="jutta")
    assert not (root / "neu").exists()
    assert set(os.listdir(root)) == before
    assert collections.exports("band") == []


def test_a_file_of_the_store_is_no_report_under_another_spelling_either(tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    (store / "bericht.md").write_text("# Bericht\n", encoding="utf-8")
    variant = _other_spelling(store)
    ctx = SimpleNamespace(root=str(store))
    for path in (store / "bericht.md", variant / "bericht.md"):
        with pytest.raises(package.PackageError, match="a file inside the store is no report") as refused:
            package._report_bytes(ctx, None, path)
        assert str(tmp_path) not in str(refused.value)

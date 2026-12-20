"""Paket 13, datenschicht-2: the case package checks its target before it makes any folder: a target in the store
leaves no folder there, and a file at the target is refused with a message, not a raw error."""

import pytest

from open_intelligence.cases import package
from open_intelligence.cases.store import CaseStore
from test_k1_file_ways import a_case, rep, workspace


def _build(ctx, store, out):
    return package.build(CaseStore(ctx), "f", out, recipient="Empfängerin", purpose="Weitergabe", actor=rep.ACTOR,
                         store_root=str(store), workspace="offen", pdf=False)


def test_a_package_target_in_the_store_leaves_no_folder_there(tmp_path):
    store = workspace(tmp_path)
    ctx, *_ = a_case(store, "offen", tmp_path)
    with pytest.raises(package.PackageError, match="outside the store"):
        _build(ctx, store, store / "pk" / "tief")
    assert not (store / "pk").exists()
    assert CaseStore(ctx).releases("f") == []


def test_a_file_at_the_package_target_is_refused_and_stays(tmp_path):
    store = workspace(tmp_path)
    ctx, *_ = a_case(store, "offen", tmp_path)
    (tmp_path / "datei").write_text("meins")
    with pytest.raises(package.PackageError, match="is not a folder"):
        _build(ctx, store, tmp_path / "datei")
    assert (tmp_path / "datei").read_text() == "meins"


def test_the_refusal_of_a_file_target_names_no_absolute_path(tmp_path):
    store = workspace(tmp_path)
    ctx, *_ = a_case(store, "offen", tmp_path)
    (tmp_path / "datei").write_text("meins")
    with pytest.raises(package.PackageError) as refused:
        _build(ctx, store, tmp_path / "datei")
    assert str(tmp_path) not in str(refused.value)

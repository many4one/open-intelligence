"""Paket 10 (#207), Teil C, B-12 (owner decision 8 of 19.12.2026): the folder of an article or collection export that
is not found where it was written (moved, or not reachable now) is neither "gilt" nor, for its files alone,
"betroffen": every list says "Ordner nicht gefunden oder nicht erreichbar (verschoben?) – Dateien nicht geprüft".
What the content gives still makes an export "betroffen". The article page lists only exports that are really
affected (synthetic store, no network)."""

import json
import os

import pytest

from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import FOLDER_NOT_FOUND, export_state
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 - fixtures
from test_redaktion import client


def exported(s, tmp_path):
    review_and_approve(s)
    out = tmp_path / "export"
    s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
    return out


def collected(s, tmp_path):
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    collections.save("sammlung", [("bericht", None)], actor="jutta")
    collections.approve("sammlung", purpose=PURPOSE, actor="anna")
    out = tmp_path / "sammlung"
    collections.export("sammlung", out, purpose=PURPOSE, actor="jutta")
    return collections, out


def listed(root, capsys, what) -> str:
    capsys.readouterr()
    assert knowledge_cli.main([what, "exports", "--actor", "jutta", "--store", str(root), "--workspace", "fall"]) == 0
    return capsys.readouterr().out


def test_an_export_in_place_holds(setup, tmp_path):
    exported(setup, tmp_path)
    [row] = setup["exporter"].exports("bericht")
    assert row["holds"] and "folder_not_found" not in row and export_state(row) == "gilt"


def test_a_moved_export_folder_is_neither_valid_nor_affected(setup, root, tmp_path, capsys):
    out = exported(setup, tmp_path)
    out.rename(tmp_path / "anderswo")
    [row] = setup["exporter"].exports("bericht")
    assert not row["holds"] and row["affected"] == [] and row["folder_not_found"]
    assert export_state(row) == FOLDER_NOT_FOUND
    line = listed(root, capsys, "article")
    assert FOLDER_NOT_FOUND in line and "betroffen" not in line and ": gilt" not in line
    c = client(root)
    exports_page = c.get("/exporte").text
    assert FOLDER_NOT_FOUND in exports_page and "status-nein\">betroffen" not in exports_page
    export_page = c.get("/artikel/bericht/export").text
    assert FOLDER_NOT_FOUND in export_page and "status-nein\">betroffen" not in export_page
    assert "Betroffene Exporte" not in c.get("/artikel/bericht").text
    assert str(tmp_path) not in json.dumps(row["affected"])


def test_content_reasons_still_make_a_moved_export_affected(setup, root, tmp_path, capsys):
    out = exported(setup, tmp_path)
    out.rename(tmp_path / "anderswo")
    setup["knowledge"].block("claim", setup["claim"], reason="privacy", actor="jutta")
    [row] = setup["exporter"].exports("bericht")
    assert not row["holds"] and row["affected"] and row["folder_not_found"]
    assert export_state(row).startswith("betroffen – ") and export_state(row).endswith(FOLDER_NOT_FOUND)
    assert "Betroffene Exporte" in client(root).get("/artikel/bericht").text


def test_a_changed_file_in_a_folder_in_place_still_makes_the_export_affected(setup, tmp_path):
    out = exported(setup, tmp_path)
    (out / "index.html").write_text("anders", encoding="utf-8")
    [row] = setup["exporter"].exports("bericht")
    assert not row["holds"] and "file changed: index.html" in row["affected"]


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every folder")
def test_a_folder_that_cannot_be_read_is_not_found_either(setup, tmp_path):
    out = exported(setup, tmp_path)
    os.chmod(out, 0)
    try:
        [row] = setup["exporter"].exports("bericht")
    finally:
        os.chmod(out, 0o700)
    assert not row["holds"] and row["affected"] == [] and row["folder_not_found"]


def test_a_moved_collection_folder_is_neither_valid_nor_affected(setup, root, tmp_path, capsys):
    collections, out = collected(setup, tmp_path)
    [row] = collections.exports("sammlung")
    assert row["holds"] and "folder_not_found" not in row
    out.rename(tmp_path / "anderswo")
    [row] = collections.exports("sammlung")
    assert not row["holds"] and row["affected"] == [] and row["folder_not_found"]
    line = listed(root, capsys, "collection")
    assert FOLDER_NOT_FOUND in line and "betroffen" not in line
    page = client(root).get("/sammlung/sammlung").text
    assert FOLDER_NOT_FOUND in page and "status-nein\">betroffen" not in page


def test_content_reasons_still_make_a_moved_collection_export_affected(setup, tmp_path):
    collections, out = collected(setup, tmp_path)
    out.rename(tmp_path / "anderswo")
    setup["knowledge"].block("claim", setup["claim"], reason="privacy", actor="jutta")
    [row] = collections.exports("sammlung")
    assert not row["holds"] and row["affected"] and row["folder_not_found"]
    assert export_state(row).startswith("betroffen – ")

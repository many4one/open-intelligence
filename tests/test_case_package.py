"""Auswertungspaket, web version (#120, slice 1): pages, excerpts of statements, official originals,
the list of sources and the release note."""

import hashlib
import json
import re
import socket
import sqlite3

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
# the far ends of the statement carry markers that no excerpt may reach
FAR_BEFORE = "Anfangsmarke des Dokuments. " + "Einleitender Absatz über die Geschichte des Verbands und seine Mitglieder. " * 20
FAR_AFTER = "Schlussbemerkung zu ganz anderen Themen der Bankenaufsicht und der Einlagensicherung. " * 20 + "Endmarke des Dokuments."


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("the package tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, content: bytes, name, provider, content_type="text/plain"):
    record = OriginalRecord(content, provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00", content_type, 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                                authority=AUTHORITY).retrieval


@pytest.fixture
def case(root, tmp_path):
    statement = FAR_BEFORE + "Wir schlagen vor: " + SHARED + ". " + FAR_AFTER
    letter = put(root, statement.encode(), "stellungnahme.txt", "lobbyregister")
    law = put(root, ("Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.").encode(), "drucksache.txt", "dip")
    order = tmp_path / "order.json"
    order.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall Paket", "settings": {"min_tokens": 8},
                                 "sources": [{"label": "Verband: Stellungnahme", "sha256": letter.sha256,
                                              "date": "2026-01-10", "note": "Kann urheberrechtlich geschützt sein.",
                                              "link": "https://www.lobbyregister.bundestag.de/sg1.pdf"}],
                                 "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": law.sha256,
                                              "date": "2026-02-01", "link": "https://dserver.bundestag.de/btd/21/1.pdf"}]}))
    assert cli(root, "import", "f", str(order)) == 0
    return {"statement": statement, "letter": letter, "law": law}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test")
    return root


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def package(root, out, *extra):
    return cli(root, "package", "f", "--out", str(out), "--recipient", "Finanzwende",
               "--purpose", "Hilfestellung zur Recherche", *extra)


def test_the_web_version_shows_statements_as_excerpts_and_official_documents_in_full(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out) == 0
    pages = {p.name: p.read_text() for p in out.glob("*.html")}
    # the statement: only the passage with some context, linked to the register
    excerpt = pages["text-S1.html"]
    assert SHARED[:60] in excerpt and "Wir schlagen vor" in excerpt
    assert "Anfangsmarke" not in excerpt and "Endmarke" not in excerpt
    assert "https://www.lobbyregister.bundestag.de/sg1.pdf" in excerpt and case["letter"].sha256 in excerpt
    assert "Kann urheberrechtlich geschützt sein." in excerpt
    # every jump from a pair page lands on an anchor of the excerpt page
    pair = next(text for name, text in pages.items() if name.startswith("paar-"))
    anchors = re.findall(r'href="text-S1\.html#(c\d+)"', pair)
    assert anchors and all(f'id="{a}"' in excerpt for a in anchors)
    # the official document: full text page and the original itself
    assert "Begründung." in pages["text-T1.html"] and "Ende." in pages["text-T1.html"]
    [original] = (out / "originale").iterdir()
    assert hashlib.sha256(original.read_bytes()).hexdigest() == case["law"].sha256
    assert f'href="originale/{original.name}"' in pages["quellen.html"]
    # no statement text in full anywhere in the package, and no register entry
    everything = "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())
    assert "Anfangsmarke" not in everything and "Endmarke" not in everything
    assert all("noindex" in text for text in pages.values())


def test_the_release_note_names_recipient_purpose_actor_and_every_document(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out) == 0
    note = json.loads((out / "freigabe.json").read_text())
    assert note["recipient"] == "Finanzwende" and note["purpose"] == "Hilfestellung zur Recherche"
    assert note["actor"] == "tester" and note["case"] == "f"
    docs = {d["key"]: d for d in note["documents"]}
    assert docs["S1"]["included"] == "Ausschnitte" and docs["S1"]["sha256"] == case["letter"].sha256
    assert docs["T1"]["included"] == "vollständig" and docs["T1"]["file"].startswith("originale/")
    # every file of the package is listed with its checksum
    files = {f["path"]: f["sha256"] for f in note["files"]}
    assert files["index.html"] == hashlib.sha256((out / "index.html").read_bytes()).hexdigest()
    assert "Finanzwende" in (out / "freigabe.html").read_text()
    index = (out / "index.html").read_text()
    assert 'href="quellen.html"' in index and 'href="freigabe.html"' in index
    # and the release is recorded in the case
    [release] = CaseStore(context(root, "fall")).releases("f")
    assert release["recipient"] == "Finanzwende" and release["manifest_sha256"] == note["manifest_sha256"]


def test_a_statement_with_permission_is_shown_in_full_and_the_permission_is_named(root, case, tmp_path):
    out = tmp_path / "paket"
    assert package(root, out, "--full-text", "S1=Erlaubnis des Verbands per E-Mail vom 21.11.2026") == 0
    assert "Endmarke" in (out / "text-S1.html").read_text()
    docs = {d["key"]: d for d in json.loads((out / "freigabe.json").read_text())["documents"]}
    assert docs["S1"]["included"] == "vollständig" and "Erlaubnis des Verbands" in docs["S1"]["permission"]
    # the statement goes in as its text, never as the stored register entry
    assert docs["S1"]["file"].endswith(".txt")


def test_a_package_needs_recipient_purpose_and_an_empty_folder(root, case, tmp_path, capsys):
    out = tmp_path / "paket"
    assert cli(root, "package", "f", "--out", str(out), "--recipient", "", "--purpose", "x") != 0
    assert not out.exists()
    out.mkdir()
    (out / "alt.txt").write_text("x")
    assert package(root, out) != 0
    assert package(root, tmp_path / "neu", "--full-text", "S9=gibt es nicht") != 0


def test_version_3_database_gains_the_releases_table(root, case):
    path = context(root, "fall").directory / "cases.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE releases")
        db.execute("PRAGMA user_version = 3")
    assert CaseStore(context(root, "fall")).releases("f") == []
    with sqlite3.connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4

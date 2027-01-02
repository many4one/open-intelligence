"""The organisations over the cases of several workspaces (ADR-085). Everything here is invented; no network.

A1 an organisation is joined over workspaces by its register number, with its newest entry; A2 a workspace that is not ``standard``
is counted, never read; A3 an entry blocked in one workspace is shown from none; A4 a person is no organisation; A5 what a person
rejected does not count; A6 a title that repeats hidden wording is hidden; A7 a workspace that cannot be read is said, not left out
silently; A8 the page shows several cases first and links only into its own workspace; A9 reading changes nothing."""

import hashlib
import json
import re

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases import actors
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.data import sqlite_schema
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore

from test_cases import AUTHORITY
from test_redaktion import client

READER = operator_authority("jutta", set(READ_OPERATIONS))
SECRET = "Dieser lange Satz ist gesperrt und darf nirgends mehr stehen"


def entry(number, name, *, version=1, identity="ORGANIZATION", day="2026-11-19", papers=1):
    return {"registerNumber": number, "sourceDate": f"{day}T10:00:00+01:00",
            "registerEntryDetails": {"version": version, "detailsPageUrl": f"https://www.lobbyregister.bundestag.de/suche/{number}/{version}"},
            "lobbyistIdentity": {"identity": identity, "name": name, "lastName": name},
            "financialExpenses": {"relatedFiscalYearEnd": "2025-12-31", "financialExpensesEuro": {"from": 10001, "to": 20000}},
            "statements": {"statements": [{"text": {"text": f"Stellungnahme {n} von {name}"}} for n in range(papers)]}}


def add(root, workspace, case, data, *, match="printed-matter", confirmed=0):
    """Put a register entry and its statements into a case, as ``collect_lobbyregister`` records them. Returns (SHA-256, member ids)."""
    number, body = data["registerNumber"], json.dumps(data).encode()
    url = f"https://api.lobbyregister.bundestag.de/{number}/{hashlib.sha256(body).hexdigest()[:8]}"
    stored = context(root, None).originals().put(
        OriginalRecord(body, "lobbyregister", "registerentry", f"{number}-{len(body)}", url, url, "2026-11-19T10:00:00+00:00", "application/json", 200, {}),
        restrictions=public_restrictions(), authority=AUTHORITY).retrieval
    cases = CaseStore(context(root, workspace))
    found = FoundBy.from_json({"method": "lobbyregister", "register_number": number, "match": match})
    made = [cases.add(case, stored.sha256, role="hint", label=f"Lobbyregister {number}", authority=AUTHORITY, actor="tester", status="proposed",
                      found_by=found.with_(key=f"lobbyregister:{number}"))]
    for n in range(len(data["statements"]["statements"])):
        made.append(cases.add(case, stored.sha256, role="source", label=f"Stellungnahme {n}", authority=AUTHORITY, actor="tester", status="proposed",
                              pointer=f"/statements/statements/{n}/text/text", found_by=found.with_(key=f"lobbyregister-statement:{number}-{n}")))
    if confirmed:
        cases.review(case, [m.id for m in made[1:1 + confirmed]], "confirmed", actor="tester")
    return stored.sha256, [m.id for m in made]


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name, level in (("eins", "standard"), ("zwei", "standard"), ("streng", "keine_externe_ki"), ("offen", None)):
        WorkspaceRegistry(root).create(name, actor="tester", purpose="test", protection=level)
        CaseStore(context(root, name)).create(f"fall-{name}", title=f"Gesetz {name}", actor="tester")
    return root


def read(root):
    return actors.overview(root, READER)


def names(found):
    return {one["entry"]["name"]: [c["case"] for c in one["cases"]] for one in found["actors"]}


def test_a1_one_organisation_over_two_workspaces(root):
    add(root, "eins", "fall-eins", entry("R000001", "Verband alt", papers=2), confirmed=1)
    add(root, "zwei", "fall-zwei", entry("R000001", "Verband neu", version=2), match="topic")
    add(root, "zwei", "fall-zwei", entry("R000002", "Verein"))
    found = read(root)
    assert names(found) == {"Verband neu": ["fall-eins", "fall-zwei"], "Verein": ["fall-zwei"]}
    first, second = found["actors"][0]["cases"]
    assert (first["papers"], first["confirmed"], first["match"]) == (2, 1, "printed-matter")
    assert (second["papers"], second["confirmed"], second["match"]) == (1, 0, "topic")
    assert found["actors"][0]["entry"]["spent"] == [10001, 20000] and found["actors"][0]["entry"]["version"] == 2


@pytest.mark.parametrize("workspace", ["streng", "offen"])
def test_a2_a_stricter_workspace_is_counted_and_never_read(root, workspace, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    add(root, workspace, f"fall-{workspace}", entry("R000001", "Verband"))
    add(root, workspace, f"fall-{workspace}", entry("R000009", "Nur hier"))
    opened, real = [], actors.cli_common.context
    monkeypatch.setattr(actors.cli_common, "context", lambda store, ref: opened.append(ref) or real(store, ref))
    found = read(root)
    assert names(found) == {"Verband": ["fall-eins"]} and found["left_out"] == 2
    assert len(opened) == 2 and WorkspaceRegistry(root).resolve(workspace).workspace_id not in opened
    assert f"Gesetz {workspace}" not in client(root, "eins").get("/organisationen?alle=ja").text


def test_a2_a_level_made_stricter_while_reading_counts(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    add(root, "zwei", "fall-zwei", entry("R000001", "Verband"))
    real = actors._of_case

    def then_stricter(cases, case, authority):
        found = real(cases, case, authority)
        if case["name"] == "fall-zwei":
            WorkspaceRegistry(root).set_protection("zwei", "keine_externe_ki", actor="tester")
        return found
    monkeypatch.setattr(actors, "_of_case", then_stricter)
    found = read(root)
    assert names(found) == {"Verband": ["fall-eins"]} and found["left_out"] == 3


@pytest.mark.parametrize("where", ["eins", None])
def test_a3_an_entry_blocked_in_one_place_is_shown_from_none(root, where):
    sha256, _ = add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    assert add(root, "zwei", "fall-zwei", entry("R000001", "Verband"))[0] == sha256
    assert len(read(root)["actors"][0]["cases"]) == 2
    knowledge = KnowledgeStore(context(root, where), AUTHORITY)
    version = knowledge.prepare_text(sha256, pointer="/statements/statements/0/text/text", actor="tester")
    knowledge.block("text_version", version["id"], reason="legal_requirement", actor="tester")
    found = read(root)
    assert found["actors"] == [] and found["hidden"] == 2
    assert "Verband" not in client(root, "zwei").get("/organisationen?alle=ja").text


def test_a4_a_person_is_no_organisation(root):
    add(root, "eins", "fall-eins", entry("R000003", "Mustermann", identity="NATURAL"))
    add(root, "eins", "fall-eins", entry("R000004", "Ohne Angabe", identity=None))
    found = read(root)
    assert found["actors"] == [] and found["persons"] == 2
    page = client(root, "eins").get("/organisationen?alle=ja").text
    assert "Mustermann" not in page and "Ohne Angabe" not in page and "R000003" not in page


def test_a5_what_was_rejected_does_not_count(root):
    _, ids = add(root, "eins", "fall-eins", entry("R000001", "Verband", papers=2))
    cases = CaseStore(context(root, "eins"))
    cases.review("fall-eins", ids[1:2], "rejected", actor="tester")
    assert read(root)["actors"][0]["cases"][0]["papers"] == 1
    cases.review("fall-eins", ids, "rejected", actor="tester")
    assert read(root)["actors"] == []


def test_a6_a_title_or_name_with_hidden_wording_is_hidden(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", f"Verband: {SECRET}"))
    add(root, "eins", "fall-eins", entry("R000002", "Verein"))
    monkeypatch.setattr(actors, "_typed_obstacles", lambda ctx, authority, fields, own: [k for k, v in fields.items() if SECRET in v])
    found = read(root)
    assert set(names(found)) == {"[gesperrt]", "Verein"} and {c["title"] for a in found["actors"] for c in a["cases"]} == {"Gesetz eins"}
    monkeypatch.setattr(actors, "_typed_obstacles", lambda ctx, authority, fields, own: ["cannot be checked"])
    assert set(names(read(root))) == {"[gesperrt]"}


def test_a7_a_workspace_that_cannot_be_read_is_said(root):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    context(root, "zwei").directory.joinpath("cases.sqlite3").write_bytes(b"no database" * 100)
    found = read(root)
    assert found["unread"] == 1 and names(found) == {"Verband": ["fall-eins"]}
    assert "ließ sich gerade nicht lesen" in client(root, "eins").get("/organisationen").text


def test_a8_the_page(root):
    add(root, "eins", "fall-eins", entry("R000001", "Verband <b>A</b>"))
    add(root, "zwei", "fall-zwei", entry("R000001", "Verband <b>A</b>"))
    add(root, "zwei", "fall-zwei", entry("R000002", "Verein"))
    c = client(root, "eins")
    page = c.get("/organisationen").text
    assert "Verband &lt;b&gt;A&lt;/b&gt;" in page and "Verein" not in page and "10.001 bis 20.000 Euro" in page
    assert 'href="/fall/fall-eins"' in page and "/fall/fall-zwei" not in page and "(Arbeitsbereich zwei)" in page
    assert "2 Arbeitsbereiche fehlen" in page and "tragen die Organisationen selbst ein" in page
    assert "Verein" in c.get("/organisationen?alle=ja").text and "Verein" in c.get("/organisationen?q=verein").text
    assert "Nichts gefunden" in c.get("/organisationen?q=gibtesnicht").text
    assert 'href="/organisationen"' in c.get("/faelle").text
    assert client(root, login=False).get("/organisationen").status_code == 403


def test_a9_reading_changes_nothing(root):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))

    def state():
        return {p.relative_to(root): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*"))
                if p.is_file() and not re.search(r"-(wal|shm)$", p.name)}
    before = state()
    read(root)
    assert state() == before


def test_a3_an_entry_that_may_not_be_shown_now_is_left_out(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    monkeypatch.setattr(CaseStore, "show_states", lambda self, digests, authority: dict.fromkeys(digests, "unavailable"))
    found = read(root)
    assert found["actors"] == [] and found["hidden"] == 1


def test_a3_nothing_is_shown_while_the_blocks_of_one_workspace_cannot_be_read(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    real = ScopeContext.blocked_among

    def fails(self, sha256s):
        if "zwei" in self.label:
            raise OSError("unreadable")
        return real(self, sha256s)
    monkeypatch.setattr(ScopeContext, "blocked_among", fails)
    found = read(root)
    assert found["actors"] == [] and found["hidden"] == 1


def test_a4_an_entry_of_another_number_names_nobody(root):
    _, ids = add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    cases = CaseStore(context(root, "eins"))
    with cases._db() as db:
        db.execute("UPDATE members SET found_by = replace(found_by, 'R000001', 'R000007')")
    assert read(root)["actors"] == []


def test_a7_another_workspace_behind_an_identifier_is_not_read(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    real, wrong = context(root, "eins"), WorkspaceRegistry(root).resolve("zwei").workspace_id
    asked = actors.cli_common.context
    monkeypatch.setattr(actors.cli_common, "context", lambda store, ref: real if ref == wrong else asked(store, ref))
    found = read(root)
    assert found["actors"] == [] and (found["unread"], found["hidden"]) == (1, 1)        # what „zwei“ blocks is not known
    assert "nicht alle Sperren geprüft" in client(root, "eins").get("/organisationen").text


def test_a3_a_block_counts_even_if_the_cases_of_its_workspace_cannot_be_read(root, monkeypatch):
    sha256, _ = add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    add(root, "zwei", "fall-zwei", entry("R000001", "Verband"))
    knowledge = KnowledgeStore(context(root, "zwei"), AUTHORITY)
    version = knowledge.prepare_text(sha256, pointer="/statements/statements/0/text/text", actor="tester")
    knowledge.block("text_version", version["id"], reason="legal_requirement", actor="tester")
    real = CaseStore.list

    def broken(self, *args, **kwargs):
        if "zwei" in self.ctx.label:
            raise json.JSONDecodeError("damaged", "", 0)        # a damaged row takes down one workspace, not the page
        return real(self, *args, **kwargs)
    monkeypatch.setattr(CaseStore, "list", broken)
    found = read(root)
    assert found["actors"] == [] and (found["unread"], found["hidden"]) == (1, 1)


def test_a3_an_entry_hidden_beside_one_that_is_shown_is_counted(root, monkeypatch):
    old, _ = add(root, "eins", "fall-eins", entry("R000001", "Verband alt"))
    add(root, "eins", "fall-eins", entry("R000001", "Verband neu", version=2))
    real = CaseStore.show_states
    monkeypatch.setattr(CaseStore, "show_states", lambda self, digests, authority: {**real(self, digests, authority), old: "unavailable"})
    found = read(root)
    assert names(found) == {"Verband neu": ["fall-eins"]} and found["hidden"] == 1


@pytest.mark.parametrize("where", ["fall-eins", "fall-zwei"])
def test_a6_a_name_hidden_in_one_workspace_is_shown_from_none(root, monkeypatch, where):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    add(root, "zwei", "fall-zwei", entry("R000001", "Verband", version=2))
    real = actors._of_case

    def covered(cases, case, authority):
        found, *rest = real(cases, case, authority)
        if case["name"] == where:
            found = [{**one, "entry": {**one["entry"], "name": actors.HIDDEN_MARK}} for one in found]
        return found, *rest
    monkeypatch.setattr(actors, "_of_case", covered)
    assert list(names(read(root))) == [actors.HIDDEN_MARK]


def test_a9_a_workspace_of_another_schema_version_is_not_migrated(root, monkeypatch):
    add(root, "eins", "fall-eins", entry("R000001", "Verband"))
    seen = []
    real = CaseStore.list
    monkeypatch.setattr(CaseStore, "list", lambda self, *a, **k: seen.append(sqlite_schema._READING_ONLY.get()) or real(self, *a, **k))
    read(root)
    assert seen == [True, True]

"""New documents for a case (``cases.news`` and the page „Neue Dokumente“). The interfaces are those of ``test_case_collect``; no network.

N1 looking stores nothing and lists what the case lacks; N2 only what was picked from the list shown is stored, as a proposal, with its text;
N3 of a register entry only the statements that stood in the list; N4 what may not be read here asks nothing and brings nothing; N5 a recorded
search term with hidden wording is not sent; N6 set aside stays away, a further statement comes back; N7 a source that fails or lacks its key is
named and the other one still answers; N8 a list does not serve a later case of the same name; N9 the key of the register goes through a pipe."""

import copy
import json
import time

import pytest

from open_intelligence.cases import news
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import news as page_module

import test_case_collect as official
from test_case_collect import cli, root, server  # noqa: F401
from test_redaktion import client, post

AUTH = OperatorAuthority("jutta", "open-source-research", frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS, Operation.REFERENCE}), "test")
ADDRESS = "/fall/f/neues"
SG1, SG2 = "lobbyregister-statement:SG1", "lobbyregister-statement:SG2"


@pytest.fixture
def entries(monkeypatch):
    """The register of these tests, free to change."""
    changed = copy.deepcopy(official.ENTRIES)
    monkeypatch.setattr(official, "ENTRIES", changed)
    return changed


@pytest.fixture
def c(root, server, entries, monkeypatch):  # noqa: F811
    monkeypatch.setattr(page_module, "TRANSPORT", server)
    assert cli(root, "create", "f", "--title", "StromVKG", "--anchor", "dip-vorgang:334922") == 0
    return client(root)


def cases_of(root):  # noqa: F811
    return CaseStore(context(root, "fall"))


def keys(root):  # noqa: F811
    return {m.found_by.key for m in cases_of(root).members("f")}


def wait(c):
    deadline = time.monotonic() + 60
    while 'http-equiv="refresh"' in (page := c.get(ADDRESS).text):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    return page


def look(c):
    assert post(c, ADDRESS, c.get(ADDRESS).text, schritt="nachsehen").status_code == 303
    return wait(c)


def pick(c, page, step, *chosen, liste=None):
    shown = page.split('name="liste" value="')[1].split('"')[0] if liste is None else liste
    return post(c, ADDRESS, page, schritt=step, liste=shown, auswahl=list(chosen))


def offered(page):
    return [part.split('"')[0] for part in page.split('name="auswahl" value="')[1:]]


def add_statement(entries, number, sid, project):
    entries[number]["statements"]["statements"].append(
        {"statementNumber": sid, "regulatoryProjectNumber": project, "regulatoryProjectTitle": "Nachtrag", "text": {"text": "Ein Nachtrag zum Entwurf."},
         "recipientGroups": [{"sendingDate": "2026-08-01"}]})


def test_n1_looking_lists_what_is_missing_and_stores_nothing(root, c, server):  # noqa: F811
    page = look(c)
    assert offered(page)[:3] == ["dip:drucksache:2", "dip:drucksache:3", "dip:drucksache:1"] or set(offered(page)) >= {
        "dip:drucksache:1", "dip:drucksache:2", "dip:drucksache:3"}
    assert "Verband" in page and "Fremd" not in page and "Stand laut Bundestag" in page and "„StromVKG“" in page
    assert keys(root) == set() and cases_of(root).searches("f") == []
    for name in ("fall", None):
        assert not context(root, name).originals().exists() or context(root, name).originals().list(authority=AUTH) == []
    assert not any("-text/" in url or url.endswith(".pdf") for url in server.urls)


def test_n2_only_what_was_picked_is_stored_as_a_proposal_with_its_text(root, c):  # noqa: F811
    page = look(c)
    assert pick(c, page, "uebernehmen").status_code == 400                                       # nothing picked
    assert pick(c, page, "uebernehmen", "dip:drucksache:99").status_code == 400                  # never stood there
    assert pick(c, page, "uebernehmen", "dip:drucksache:1", liste="erfunden").status_code == 400
    assert keys(root) == set()
    assert pick(c, page, "uebernehmen", "dip:drucksache:1").status_code == 303
    page = wait(c)
    [member] = cases_of(root).members("f")
    assert member.found_by.key == "dip:drucksache:1" and member.status == "proposed" and member.role == "target"
    assert "1 Eintrag ist neu im Fall, als Vorschlag." in page and "dip:drucksache:1" not in offered(page) and "dip:drucksache:2" in offered(page)
    assert KnowledgeStore(context(root, "fall"), AUTH).text_versions_of(member.sha256)
    assert cases_of(root).searches("f") == []           # no member rests on the register
    assert "dip:drucksache:1" not in offered(look(c))


def test_n3_of_an_entry_only_the_statements_of_the_list_are_added(root, c, entries):  # noqa: F811
    page = look(c)
    assert "lobbyregister:R000001" in offered(page) and "2 neue Stellungnahmen" in page
    add_statement(entries, "R000001", "SG9", "RV0000001")           # between the list and the click
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    wait(c)
    assert {"lobbyregister:R000001", SG1, SG2} <= keys(root) and "lobbyregister-statement:SG9" not in keys(root)
    assert {s["query"] for s in cases_of(root).searches("f")} >= {"293/26", "StromVKG"}
    page = look(c)
    assert "Die Organisation ist schon im Fall." in page and "1 neue Stellungnahme:" in page and "Nachtrag, gesendet am 1.8.2026" in page
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    wait(c)
    assert "lobbyregister-statement:SG9" in keys(root)


def test_n3_a_statement_gone_since_the_list_is_named(root, c, entries):  # noqa: F811
    pick(c, look(c), "uebernehmen", "dip:drucksache:1")
    wait(c)
    page = look(c)
    entries["R000001"]["statements"]["statements"].pop(0)
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    assert "hat sich seit dem Nachsehen geändert" in wait(c)
    assert SG1 not in keys(root) and SG2 in keys(root)


def collected(root):  # noqa: F811
    assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
    assert cli(root, "confirm", "f", "--role", "source") == 0
    return {m.found_by.key: m for m in cases_of(root).members("f")}, KnowledgeStore(context(root, "fall"), AUTH)


def withhold(knowledge, member) -> None:
    version = knowledge.prepare_text(member.sha256, pointer=member.pointer, actor="jutta")
    knowledge.block("text_version", version["id"], reason="privacy", actor="jutta")


def register_questions(server):  # noqa: F811
    from urllib.parse import parse_qs, urlsplit
    return [parse_qs(urlsplit(u).query)["q"][0] for u in server.urls if "/registerentries?" in u]


def test_n4_what_may_not_be_read_here_asks_nothing_and_brings_nothing(root, c, server, entries):  # noqa: F811
    members, knowledge = collected(root)
    add_statement(entries, "R000001", "SG9", "RV0000001")
    add_statement(entries, "R000002", "SG8", "RV0000003")
    page = look(c)
    assert set(offered(page)) == {"lobbyregister:R000001", "lobbyregister:R000002"}
    for key in (SG1, "dip:drucksache:1"):
        withhold(knowledge, members[key])
    # the list was made before the block
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    assert "gesperrt" in wait(c) and "lobbyregister-statement:SG9" not in keys(root)
    server.urls.clear()
    page = look(c)
    assert offered(page) == ["lobbyregister:R000002"] and "Netz GmbH" not in page
    assert "293/26" not in register_questions(server) and "21/6998" in register_questions(server)


def newer(entries, number, sid, project):
    """A later version of the entry, as the register publishes one with every change."""
    add_statement(entries, number, sid, project)
    entries[number]["registerEntryDetails"]["version"] += 1
    entries[number]["accountDetails"]["lastUpdateDate"] = "2026-08-02T00:00:00"


@pytest.mark.parametrize("blocked", ["before", "after"])
def test_n4_a_later_version_of_a_hidden_register_entry_stays_out(root, c, entries, blocked):  # noqa: F811
    members, knowledge = collected(root)
    newer(entries, "R000001", "SG9", "RV0000001")
    if blocked == "before":
        withhold(knowledge, members[SG1])
        page = look(c)
        assert offered(page) == [] and "Netz GmbH" not in page
        return
    page = look(c)
    withhold(knowledge, members[SG1])
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    assert "gesperrt" in wait(c) and "lobbyregister-statement:SG9" not in keys(root)


def test_n4_a_procedure_known_only_from_a_hidden_document_is_not_asked(root, c, server):  # noqa: F811
    assert cli(root, "create", "g", "--title", "ohne Anker") == 0
    assert cli(root, "collect", "g", "--dip-vorgang", "334922", "--no-lobbyregister") == 0
    store = cases_of(root)
    assert news.procedures_of(store.get("g"), store.members("g")) == ["334922"]
    knowledge = KnowledgeStore(context(root, "fall"), AUTH)
    for member in store.members("g"):
        withhold(knowledge, member)
    server.urls.clear()
    asked = []
    found = news.look(store, "g", authority=AUTH, dip=type("Never", (), {"procedure": lambda self, number: asked.append(number)})())
    assert found.unasked == ["bundestag", news.REGISTER] and not asked and found.items == []


def test_n5_a_search_term_with_hidden_wording_is_not_sent(root, c, server):  # noqa: F811
    _, knowledge = collected(root)
    store = cases_of(root)
    member = next(m for m in store.members("f") if m.found_by.key == SG1)
    quote = "regulatorisch vorgeschriebenen Schwarzstart- und Betriebsversuchen"
    for query in (quote, "Strommarkt", "99/1234"):
        store.record_search("f", source=news.REGISTER, query=query, found=0, taken=0, actor="jutta")
    store.record_search("f", source="adressen", query="https://intern.example/geheim", found=None, taken=0, actor="jutta")
    look(c)
    assert quote in register_questions(server) and "Strommarkt" in register_questions(server)
    claim = knowledge.add_verbatim_claim(sha256=member.sha256, pointer=member.pointer, quote=quote, actor="jutta", case="f")["claim"]
    knowledge.block("evidence", knowledge.evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    server.urls.clear()
    page = look(c)
    asked = register_questions(server)
    assert quote not in asked and "Strommarkt" in asked and "99/1234" not in asked and not any("intern.example" in q for q in asked)
    assert "1 früheres Suchwort wurde nicht gesendet" in page and "Schwarzstart" not in page


def test_n5_a_title_with_hidden_wording_is_covered(root, c, entries):  # noqa: F811
    members, knowledge = collected(root)
    quote = "regulatorisch vorgeschriebenen Schwarzstart- und Betriebsversuchen"
    member = members[SG1]
    claim = knowledge.add_verbatim_claim(sha256=member.sha256, pointer=member.pointer, quote=quote, actor="jutta", case="f")["claim"]
    knowledge.block("evidence", knowledge.evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    add_statement(entries, "R000002", "SG8", "RV0000003")
    entries["R000002"]["statements"]["statements"][-1]["regulatoryProjectTitle"] = "Zu " + quote
    page = look(c)
    assert "lobbyregister:R000002" in offered(page) and "Schwarzstart" not in page


def test_n6_set_aside_stays_away_until_something_new_or_called_back(root, c, entries):  # noqa: F811
    collected(root)
    add_statement(entries, "R000002", "SG8", "RV0000003")
    page = look(c)
    assert offered(page) == ["lobbyregister:R000002"]
    assert pick(c, page, "weglegen", "lobbyregister:R000002").status_code == 303
    assert "Es gibt nichts Neues." in (page := look(c)) and offered(page) == []
    [kept] = (root.parent / "einordnung/planung/weggelegt").iterdir()
    assert json.loads(kept.read_text())["weg"] == ["lobbyregister-statement:SG8", "lobbyregister:R000002"]
    assert "Verband" not in kept.read_text() and "StromVKG" not in kept.read_text()
    add_statement(entries, "R000002", "SG7", "RV0000003")
    page = look(c)
    assert offered(page) == ["lobbyregister:R000002"] and "1 neue Stellungnahme:" in page
    pick(c, page, "uebernehmen", "lobbyregister:R000002")
    wait(c)
    assert "lobbyregister-statement:SG7" in keys(root) and "lobbyregister-statement:SG8" not in keys(root)      # what was set aside is not fetched
    post(c, ADDRESS, c.get(ADDRESS).text, schritt="zurueckholen")
    assert offered(look(c)) == ["lobbyregister:R000002"]
    kept.write_text("kein JSON")
    assert c.get(ADDRESS).status_code == 400 and kept.read_text() == "kein JSON"


def test_n7_a_source_without_a_key_or_an_answer_is_named(root, c, server, monkeypatch):  # noqa: F811
    monkeypatch.delenv("LOBBYREGISTER_API_KEY")
    page = look(c)
    assert "scripts/bundestag-schluessel.sh lobbyregister" in page and "dip:drucksache:1" in offered(page) and "Zuletzt vollständig" not in page
    assert not register_questions(server)
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", "lobby-test")
    usual = server.__class__.__call__

    def broken(self, url, headers, timeout):
        return official.FakeResponse(401, b"{}", {}) if "lobbyregister" in url else usual(self, url, headers, timeout)
    monkeypatch.setattr(server.__class__, "__call__", broken)
    page = look(c)
    assert "Die Liste ist unvollständig. Lobbyregister, StromVKG: der Zugangsschlüssel wurde abgelehnt." in page and "dip:drucksache:1" in offered(page)
    assert "Zuletzt vollständig" not in page and "lobby-test" not in page
    monkeypatch.setattr(server.__class__, "__call__", usual)
    assert "Zuletzt vollständig nachgesehen" in look(c)
    for name in ("LOBBYREGISTER_API_KEY", "DIP_API_KEY"):
        monkeypatch.delenv(name)
    server.urls.clear()
    assert post(c, ADDRESS, c.get(ADDRESS).text, schritt="nachsehen").status_code == 400 and not server.urls


def test_n8_a_list_does_not_serve_a_later_case_of_the_name(root, c, server, entries):  # noqa: F811
    from open_intelligence.acquisition import dip
    from open_intelligence.acquisition.http import Fetcher
    from open_intelligence.cases.destination import store_for
    page, store = look(c), cases_of(root)
    connector = dip.DIPConnector(Fetcher(dip.policy(), transport=server, sleep=lambda s: None), "dip-test")
    seen = news.look(store, "f", authority=AUTH, dip=connector)
    pick(c, page, "weglegen", "dip:drucksache:2")
    assert cli(root, "delete", "f") == 0 and cli(root, "create", "f", "--title", "Neu", "--anchor", "dip-vorgang:334922") == 0
    assert offered(c.get(ADDRESS).text) == [] and pick(c, page, "uebernehmen", "dip:drucksache:1").status_code == 400
    with pytest.raises(CaseError, match="steht nicht in der Liste"):
        news.adopt(store, seen, ["dip:drucksache:1", "dip:drucksache:99"], store_for(store.ctx), authority=AUTH, actor="jutta", dip=connector)
    with pytest.raises(CaseError, match="created again"):
        news.adopt(store, seen, ["dip:drucksache:1"], store_for(store.ctx), authority=AUTH, actor="jutta", dip=connector)
    assert keys(root) == set() and "dip:drucksache:2" in offered(look(c))       # nor does what was set aside


def test_n8_the_file_takes_public_numbers_only(root, c):  # noqa: F811
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.planning import Aside
    aside = Aside(Articles(KnowledgeStore(context(root, "fall"), AUTH)), root.parent, ("f", 0))
    with pytest.raises(KnowledgeError):
        aside.put(["Ein Titel"])
    assert not aside.path.exists()
    WorkspaceRegistry(root).create("zwei", actor="tester", purpose="test", protection="standard")
    other = Aside(Articles(KnowledgeStore(context(root, "zwei"), AUTH)), root.parent, ("f", 0))
    aside.put(["dip:drucksache:1"])
    assert other.read()["weg"] == [] and aside.read()["weg"] == ["dip:drucksache:1"]


def test_n9_the_starter_hands_the_key_of_the_register_over_through_a_pipe(root, tmp_path):  # noqa: F811
    from test_starter import PUBLIC, SCRIPTS, environment
    import subprocess
    import sys
    security, fake, answers = tmp_path / "security", tmp_path / "python", tmp_path / "antworten"
    security.write_text('#!/bin/bash\ncase " $* " in *" open-intelligence-lobbyregister "*) ;; *) exit 44;; esac\n'
                        'case "$1" in add-*) echo "ADD $*"; exit 0;; esac\n[ "${!#}" = -w ] && echo erfunden-0816\nexit 0\n')
    fake.write_text(f'#!/bin/bash\ncase " $* " in *" redaktion "*) ;; *) exec {sys.executable} "$@";; esac\necho "ARGS $*"; env\n'
                    'echo "KEY $(cat <&"$OI_REGISTER_KEY_FD")"\n')
    for program in (security, fake):
        program.chmod(0o755)
    answers.write_text(PUBLIC + "\n")
    given = environment(OI_STARTER_ANSWERS=str(answers), OI_STARTER_PYTHON=str(fake), OI_STARTER_SECURITY=str(security))
    done = subprocess.run(["bash", "-x", str(SCRIPTS / "redaktion-starten.sh"), str(root)], capture_output=True, text=True, timeout=120, env=given)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert "KEY erfunden-0816" in lines and not any("0816" in line for line in lines if not line.startswith("KEY ")) and "0816" not in done.stderr
    kept = subprocess.run(["bash", str(SCRIPTS / "bundestag-schluessel.sh"), "lobbyregister"], capture_output=True, text=True, timeout=60, env=given)
    assert kept.returncode == 0 and "-s open-intelligence-lobbyregister" in kept.stdout and kept.stdout.splitlines()[-2].endswith("-w")
    wrong = subprocess.run(["bash", str(SCRIPTS / "bundestag-schluessel.sh"), "erfunden-0816"], capture_output=True, text=True, timeout=60, env=given)
    assert wrong.returncode == 2 and "0816" not in wrong.stdout + wrong.stderr


# -- what the independent reading found -----------------------------------------------------------------

def answers(server, monkeypatch, instead):  # noqa: F811
    usual = server.__class__.__call__
    monkeypatch.setattr(server.__class__, "__call__", lambda self, url, headers, timeout: instead(url) or usual(self, url, headers, timeout))


def test_r1_a_case_made_anew_during_the_download_gets_nothing(root, c, server, monkeypatch):  # noqa: F811
    page, done = look(c), []

    def swap(url):
        if url.endswith("drucksache-text/2") and not done:
            done.append(1)
            assert cli(root, "delete", "f") == 0 and cli(root, "create", "f", "--title", "Ganz anders") == 0
    answers(server, monkeypatch, swap)
    pick(c, page, "uebernehmen", "dip:drucksache:1", "dip:drucksache:2", "lobbyregister:R000002")
    wait(c)
    assert done and keys(root) == set() and cases_of(root).searches("f") == []


def test_r2_a_blocked_later_version_keeps_the_organisation_out(root, c, entries):  # noqa: F811
    _, knowledge = collected(root)
    newer(entries, "R000001", "SG9", "RV0000001")
    pick(c, look(c), "uebernehmen", "lobbyregister:R000001")
    wait(c)
    withhold(knowledge, next(m for m in cases_of(root).members("f") if m.found_by.key.endswith("SG9")))
    newer(entries, "R000001", "SG10", "RV0000001")
    page = look(c)
    assert offered(page) == [] and "Netz GmbH" not in page


def test_r3_an_answer_of_another_shape_ends_only_itself(root, c, entries):  # noqa: F811
    entries["R000003"]["regulatoryProjects"] = [{"x": 1}]
    page = look(c)
    assert "Eintrag R000003: die Antwort war nicht zu verwenden" in page and "Zuletzt vollständig" not in page
    assert {"dip:drucksache:1", "lobbyregister:R000002"} <= set(offered(page))
    entries["R000002"]["registerEntryDetails"] = None
    pick(c, page, "uebernehmen", "dip:drucksache:1", "lobbyregister:R000002", "dip:drucksache:2")
    page = wait(c)
    assert "2 Einträge sind neu im Fall" in page and "Nicht geholt: Verband" in page and "lobbyregister:R000002" in offered(page)
    assert keys(root) == {"dip:drucksache:1", "dip:drucksache:2"}


def test_r4_wording_hidden_after_the_look_leaves_the_page_and_is_not_recorded(root, c, entries):  # noqa: F811
    members, knowledge = collected(root)
    quote, member, store = "regulatorisch vorgeschriebenen Schwarzstart- und Betriebsversuchen", members[SG1], cases_of(root)
    store.record_search("f", source=news.REGISTER, query=quote, found=0, taken=0, actor="jutta")
    add_statement(entries, "R000002", "SG8", "RV0000003")
    page = look(c)
    assert quote in page
    claim = knowledge.add_verbatim_claim(sha256=member.sha256, pointer=member.pointer, quote=quote, actor="jutta", case="f")["claim"]
    knowledge.block("evidence", knowledge.evidence(claim)[0]["id"], reason="privacy", actor="jutta")
    assert "Schwarzstart" not in c.get(ADDRESS).text
    pick(c, page, "uebernehmen", "lobbyregister:R000002")
    wait(c)
    asked = [s["query"] for s in store.searches("f")]
    assert asked.count(quote) == 1 and asked.count("StromVKG") == 2


def test_r5_a_blocked_document_taken_out_of_the_case_is_not_offered(root, c):  # noqa: F811
    members, knowledge = collected(root)
    store = cases_of(root)
    for key in ("dip:drucksache:2", SG1):
        withhold(knowledge, members[key])
    for member in store.members("f"):
        if member.sha256 in (members["dip:drucksache:2"].sha256, members[SG1].sha256):
            store.remove("f", member.id, reason="gesperrt", actor="jutta", authority=AUTH)
    page = look(c)
    assert offered(page) == [] and "21/6998" not in page and "Netz GmbH" not in page
    store.remove("f", members["dip:drucksache:3"].id, reason="doppelt", actor="jutta", authority=AUTH)
    assert offered(look(c)) == ["dip:drucksache:3"]


def test_r6_searches_are_recorded_once_and_with_those_that_failed(root, c, server, entries, monkeypatch):  # noqa: F811
    answers(server, monkeypatch, lambda url: official.FakeResponse(401, b"{}", {}) if "q=21%2F6998" in url else None)
    page = look(c)
    pick(c, page, "uebernehmen", "lobbyregister:R000002")
    page = wait(c)
    pick(c, page, "uebernehmen", "lobbyregister:R000001")
    wait(c)
    asked = {s["query"]: s for s in cases_of(root).searches("f")}
    assert len(asked) == len(cases_of(root).searches("f")) and asked["21/6998"]["note"].startswith("failed") and asked["21/6998"]["found"] is None


def test_r7_a_list_cut_off_is_not_called_complete(root, c, server, monkeypatch):  # noqa: F811
    collected(root)
    usual = server.__class__.json
    monkeypatch.setattr(server.__class__, "json", staticmethod(
        lambda payload: usual({**payload, "totalResultCount": 900} if "totalResultCount" in payload else payload)))
    page = look(c)
    assert "Die Liste ist unvollständig" in page and "Zuletzt vollständig" not in page and "Es gibt nichts Neues." not in page


def test_r8_a_bill_without_its_text_stays_in_the_list(root, c, server, monkeypatch):  # noqa: F811
    down = [1]
    answers(server, monkeypatch, lambda url: official.FakeResponse(404, b"{}", {}) if "-text/" in url and down else None)
    pick(c, look(c), "uebernehmen", "dip:drucksache:1")
    page = wait(c)
    assert keys(root) == set() and "gerade nicht zu bekommen" in page and "dip:drucksache:1" in offered(page)
    down.clear()
    pick(c, page, "uebernehmen", "dip:drucksache:1")
    wait(c)
    assert [m.role for m in cases_of(root).members("f")] == ["target"]


def test_r9_terms_that_may_come_from_a_hidden_procedure_are_not_sent(root, c, server):  # noqa: F811
    assert cli(root, "create", "g", "--title", "ohne Anker") == 0 and cli(root, "collect", "g", "--dip-vorgang", "334922") == 0
    store, knowledge = cases_of(root), KnowledgeStore(context(root, "fall"), AUTH)
    for member in store.members("g"):
        if member.found_by.key.startswith("dip"):
            withhold(knowledge, member)

    class Never:
        def search(self, query, *, limit):
            raise AssertionError(query)
    found = news.look(store, "g", authority=AUTH, register=Never())
    assert found.held_back == 2 and news.REGISTER in found.unasked and not found.complete


@pytest.mark.parametrize("last", [False, True])
def test_r1_a_case_made_anew_ends_the_run(root, c, server, monkeypatch, last):  # noqa: F811
    """Nothing more is fetched, and nothing of the later case counts as adopted."""
    page, after = look(c), []

    def swap(url):
        if after:
            after.append(url)
        elif url.endswith("drucksache-text/2"):
            after.append("")
            assert cli(root, "delete", "f") == 0 and cli(root, "create", "f", "--title", "Ganz anders") == 0
            assert cli(root, "collect", "f", "--dip-vorgang", "334922") == 0
            after[:] = [""]
    answers(server, monkeypatch, swap)
    page_keys = ["dip:drucksache:2"] if last else ["dip:drucksache:2", "lobbyregister:R000002"]
    pick(c, page, "uebernehmen", *page_keys)
    wait(c)
    job = c.app.state.jobs.last("neues:f")
    assert isinstance(job.error, CaseError) and after == [""]
    searches = [s["query"] for s in cases_of(root).searches("f")]
    assert len(searches) == len(set(searches))

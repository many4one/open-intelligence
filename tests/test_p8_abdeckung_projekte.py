"""Paket 8, second part (veroeffentlichen-1, owner decision 6): the outputs for coverage, Regelungsvorhaben and
hearing matches compute as before and only leave out the finished rows that concern an original that may not be
shown here now (blocked in the knowledge layer, withdrawn, or not checkable at the moment); no number changes.
``case order`` refuses when the order would name such an original.

Every field that could carry something of a hidden document holds its own marker word. Each marker is visible while
nothing is hidden and gone afterwards. Synthetic originals only, no network."""

import json
import re
import socket

import pytest

from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases import coverage, hearings, projects
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import USAGE, context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden und dazu weitere Worte")
STATEMENT_POINTER = "/statements/statements/0/text/text"

# one marker per field of the document that is hidden; the visible document has its own words
ENTRY_MARKERS = {"organisation": "Markorga", "register number": "R900001", "entry link": "markverweis",
                 "project number": "RV9000001", "project title": "Marktitel", "description": "Markbeschreibung",
                 "printed matter": "21/9901", "statement number": "SG900001", "statement link": "markpdf",
                 "member note": "Marknotiz"}
HEARING_MARKERS = {"hearing label": "Markanhoerer", "hearing note": "Markanhoernotiz",
                   "hearing link": "markanhoerverweis"}
VISIBLE = ("Sichtorg", "R900002", "RV9000002", "Sichttitel", "Sichtanhoerer")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, content: bytes, name, media="text/plain"):
    record = OriginalRecord(content, LOCAL_FILE, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00", media, 200, {})
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=AUTHORITY).retrieval


def entry(number, org, project, title, description, printed, statement, text):
    return json.dumps({
        "registerNumber": number, "lobbyistIdentity": {"name": org},
        "registerEntryDetails": {"detailsPageUrl": f"https://example.test/{org.lower()}"},
        "regulatoryProjects": {"regulatoryProjects": [{
            "regulatoryProjectNumber": project, "title": title, "description": description,
            "printedMatters": [{"printingNumber": printed}]}]},
        "statements": {"statements": [{"statementNumber": statement, "regulatoryProjectNumber": project,
                                       "text": {"text": text}}]}}).encode()


def add_entry(store, retrieval, number, org, project, statement, *, link, pdf, note):
    base = FoundBy.of(Method.LOBBYREGISTER, register_number=number, match="title", regulatory_projects=[project])
    store.add("f", retrieval.sha256, role="hint", label=f"Lobbyregister {number}: {org}", authority=AUTHORITY,
              actor="tester", found_by=base.with_(detail=f"{project} Vorhaben"), status="proposed", link=link,
              note=note)
    return store.add("f", retrieval.sha256, role="source", label=f"{org}: Stellungnahme 2026-05-01 ({statement})",
                     authority=AUTHORITY, actor="tester", status="proposed", link=pdf, note=note,
                     pointer=STATEMENT_POINTER,
                     found_by=base.with_(statement=statement, project=project, date="2026-05-01",
                                         detail=f"{project} Vorhaben"))


@pytest.fixture
def case(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="Prüffall", question="Wer?", actor="tester")
    hidden = put(root, entry("R900001", "Markorga Verband", "RV9000001", "Marktitel Vorhaben", "Markbeschreibung",
                             "21/9901", "SG900001", "Erster Text " + SHARED), "markorga.json", "application/json")
    shown = put(root, entry("R900002", "Sichtorg Verband", "RV9000002", "Sichttitel Vorhaben", "Sichtbeschreibung",
                            "21/9902", "SG900002", "Zweiter Text " + SHARED), "sichtorg.json", "application/json")
    a = add_entry(store, hidden, "R900001", "Markorga Verband", "RV9000001", "SG900001",
                  link="https://example.test/markverweis", pdf="https://example.test/markpdf.pdf", note="Marknotiz")
    add_entry(store, shown, "R900002", "Sichtorg Verband", "RV9000002", "SG900002",
              link="https://example.test/sichtverweis", pdf="https://example.test/sichtpdf.pdf", note="Sichtnotiz")
    target = put(root, b"Gesetz: " + SHARED.encode(), "gesetz.txt")
    store.add("f", target.sha256, role="target", label="Gesetz", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of(Method.MANUAL))
    for name, who, text in (("markanhoer.txt", "Markanhoerer", "Erster Text " + SHARED),
                            ("sichtanhoer.txt", "Sichtanhoerer", "Zweiter Text " + " ".join(SHARED.split()[:10]))):
        original = put(root, text.encode(), name)
        store.add("f", original.sha256, role="source", status="proposed", authority=AUTHORITY, actor="tester",
                  label=f"{who}: Stellungnahme zur Anhörung am 2026-06-01 (Thema)",
                  note="Markanhoernotiz" if who.startswith("Mark") else "Sichtanhoernotiz",
                  link=f"https://example.test/{'markanhoerverweis' if who.startswith('Mark') else 'sichtverweis2'}",
                  found_by=FoundBy.of(Method.HEARING, hearing_url="https://example.test/anhoerung",
                                      date="2026-06-01", author=who))
    store.record_search("f", source="lobbyregister", query="suchwort", found=2, taken=2, actor="tester")
    return {"root": root, "store": store, "a": a, "hidden": hidden,
            "hearing": next(m for m in store.members("f") if m.label.startswith("Markanhoerer"))}


def cli(root, *argv):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


def block(root, sha256, capsys, *pointer):
    """Block the text of this original in the workspace (privacy), as a person does on the command line."""
    def knowledge(*argv):
        assert knowledge_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"]) == 0
    capsys.readouterr()
    knowledge("text", "prepare", sha256, *pointer)
    number = re.search(r"Textfassung T(\d+)", capsys.readouterr().out).group(1)
    knowledge("block", "text_version", number, "--reason", "privacy")
    capsys.readouterr()
    assert context(root, "fall").original_blocked(sha256)


def output(root, capsys, *argv):
    capsys.readouterr()
    code = cli(root, *argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def coverage_outputs(case, capsys):
    store = case["store"]
    _, text, err_text = output(case["root"], capsys, "coverage", "f")
    _, raw, err_json = output(case["root"], capsys, "coverage", "f", "--json")
    page = coverage.page(coverage.build(store, "f", AUTHORITY))
    return {"text": text + err_text, "json": raw + err_json, "page": page}, json.loads(raw)


def test_coverage_shows_every_marker_until_the_entry_is_blocked_and_keeps_every_number(case, capsys):
    before, cov = coverage_outputs(case, capsys)
    for kind, text in before.items():
        for marker in ("Markorga", "R900001"):
            assert marker in text, (kind, marker)
        for marker in ("Sichtorg", "R900002"):
            assert marker in text, (kind, marker)
    assert "markverweis" in before["json"] and "markverweis" in before["page"]
    assert "hidden_rows" not in cov

    block(case["root"], case["hidden"].sha256, capsys, "--pointer", STATEMENT_POINTER)
    after, cov_after = coverage_outputs(case, capsys)
    for kind, text in after.items():
        for marker in (*ENTRY_MARKERS.values(), *HEARING_MARKERS.values()):
            assert marker not in text, (kind, marker)
        assert "Sichtorg" in text and "R900002" in text, kind
    # computed as before: every count stays, only the finished row is left out
    assert cov_after["counts"] == cov["counts"]
    assert cov_after["statements"] == cov["statements"]
    assert cov_after["hidden_rows"] == 1
    assert len(cov_after["organisations"]) == len(cov["organisations"]) - 1
    assert "1 Zeile(n) nicht gezeigt" in after["text"] and "1 Zeile(n) nicht gezeigt" in after["page"]
    # the heading of the group keeps its count, though one of its rows is not shown
    assert re.search(r"<h2>Zu bestätigen \(2\)</h2>", after["page"])


def test_coverage_leaves_out_a_same_text_line_that_names_a_hidden_member(case, capsys, monkeypatch):
    """The texts of a hidden member are not compared today either; a line of the comparison that still names one
    (the answer changed between reading the text and the check) is left out, its count stays."""
    store = case["store"]
    cov = coverage.build(store, "f", AUTHORITY)
    assert cov["same_text"] or cov["contained"], "the set-up gives the two statements the same words"
    assert "Markorga" in json.dumps(cov["same_text"] + cov["contained"], ensure_ascii=False)
    states = ScopeContext.show_states

    def open_answer(self, sha256s, operations, *, authority):
        found = states(self, sha256s, operations, authority=authority)
        return {s: ("unavailable" if s == case["hidden"].sha256 else state) for s, state in found.items()}
    monkeypatch.setattr(ScopeContext, "show_states", open_answer)
    after = coverage.build(store, "f", AUTHORITY)
    text = json.dumps(after, ensure_ascii=False) + coverage.page(after) + "\n".join(coverage.describe(after))
    for marker in ENTRY_MARKERS.values():
        assert marker not in text, marker
    assert after["counts"] == cov["counts"] and after["statements"] == cov["statements"]
    assert after["hidden_rows"] == 1 + len(cov["same_text"]) + len(cov["contained"])


def test_projects_leave_out_the_group_of_a_blocked_entry_and_refuse_to_show_or_decide_it(case, capsys):
    store = case["store"]
    code, text, err = output(case["root"], capsys, "projects", "f", "--all")
    _, raw, _ = output(case["root"], capsys, "projects", "f", "--all", "--json")
    for marker in ("Markorga", "RV9000001", "Marktitel", "SG900001"):
        assert marker in raw, marker
    for marker in ("Markorga", "RV9000001", "Marktitel"):
        assert marker in text, marker
    assert "Markbeschreibung" in raw and "21/9901" in raw and "R900001" in raw
    _, single, _ = output(case["root"], capsys, "project", "f", "RV9000001")
    assert "Markbeschreibung" in single and "SG900001" in single
    full = projects.groups(store, "f", AUTHORITY)

    block(case["root"], case["hidden"].sha256, capsys, "--pointer", STATEMENT_POINTER)
    code, text, err = output(case["root"], capsys, "projects", "f", "--all")
    code_json, raw, err_json = output(case["root"], capsys, "projects", "f", "--all", "--json")
    assert code == code_json == 0
    for out in (text, err, raw, err_json):
        for marker in (*ENTRY_MARKERS.values(), *HEARING_MARKERS.values()):
            assert marker not in out, marker
    assert "RV9000002" in text and "Sichttitel" in raw
    assert "1 Regelungsvorhaben nicht gezeigt" in err and "1 Regelungsvorhaben nicht gezeigt" in err_json
    after = projects.groups(store, "f", AUTHORITY)
    assert [g for g in full if g["project"] != "RV9000001"] == after    # the other groups exactly as before

    # the group is neither shown nor decided; the message names nothing of it beyond what was typed
    for argv in (("project", "f", "RV9000001"), ("project", "f", "RV9000001", "--confirm", "--yes")):
        code, out, err = output(case["root"], capsys, *argv)
        assert code == USAGE and "may not be shown here now" in err
        for marker in ENTRY_MARKERS.values():
            if marker != "RV9000001":
                assert marker not in out + err, marker
    assert store.reviews("f") == {}
    with pytest.raises(CaseError, match="may not be shown here now"):
        projects.find(store, "f", AUTHORITY, "RV9000001")


def test_hearing_matches_leave_out_the_row_of_a_blocked_statement(case, capsys):
    store = case["store"]
    _, text, _ = output(case["root"], capsys, "hearing", "f", "--match-only")
    _, raw, _ = output(case["root"], capsys, "hearing", "f", "--match-only", "--json")
    assert "Markanhoerer" in text and "Markanhoerer" in raw and "Sichtanhoerer" in text
    rows = hearings.match(store, "f", AUTHORITY)

    block(case["root"], case["hearing"].sha256, capsys)
    code, text, err = output(case["root"], capsys, "hearing", "f", "--match-only")
    code_json, raw, err_json = output(case["root"], capsys, "hearing", "f", "--match-only", "--json")
    assert code == code_json == 0
    for out in (text, err, raw, err_json):
        for marker in HEARING_MARKERS.values():
            assert marker not in out, marker
    assert "Sichtanhoerer" in text and "Sichtanhoerer" in raw
    assert "1 Zeile(n) nicht gezeigt" in err and "1 Zeile(n) nicht gezeigt" in err_json
    after, left_out = hearings.shown_match(store, "f", AUTHORITY)
    assert after == [r for r in rows if r["member"] != case["hearing"].id] and left_out == 1
    assert hearings.match(store, "f", AUTHORITY) == rows[:0] + [         # the computation itself is unchanged
        r if r["member"] != case["hearing"].id else {**r, "verdict": "no text", "closest": None} for r in rows]


def test_a_hearing_match_whose_closest_paper_is_hidden_is_left_out(case, capsys, monkeypatch):
    store = case["store"]
    rows = hearings.match(store, "f", AUTHORITY)
    named = next(r for r in rows if r["member"] == case["hearing"].id)
    assert named["closest"] and named["closest"]["label"].startswith("Markorga")
    other = next(r for r in rows if r["member"] != case["hearing"].id)
    assert other["closest"]["label"].startswith("Sichtorg")
    states = ScopeContext.show_states

    def open_answer(self, sha256s, operations, *, authority):
        found = states(self, sha256s, operations, authority=authority)
        return {s: ("unavailable" if s == case["hidden"].sha256 else state) for s, state in found.items()}
    monkeypatch.setattr(ScopeContext, "show_states", open_answer)
    after, left_out = hearings.shown_match(store, "f", AUTHORITY)
    assert "Markorga" not in json.dumps(after, ensure_ascii=False)
    assert after == [r for r in rows if r["member"] != case["hearing"].id] and left_out == 1


def test_case_order_refuses_when_it_would_name_a_hidden_original(case, capsys, tmp_path):
    store = case["store"]
    store.confirm("f", [case["a"].id], actor="tester")
    code, out, _ = output(case["root"], capsys, "order", "f")
    assert code == 0 and "Markorga" in out and "markpdf" in out and "Marknotiz" in out

    block(case["root"], case["hidden"].sha256, capsys, "--pointer", STATEMENT_POINTER)
    for argv in (("order", "f"), ("order", "f", "--output", str(tmp_path / "auftrag.json"))):
        code, out, err = output(case["root"], capsys, *argv)
        assert code == USAGE, argv
        assert out == "" and f"member {case['a'].id}" in err and "may not be shown here now" in err
        for marker in (*ENTRY_MARKERS.values(), case["hidden"].sha256[:12]):
            assert marker not in out + err, marker
    assert not (tmp_path / "auftrag.json").exists()
    # the raw order of the store stays as it was: the comparison keys S1, T1 … do not move
    assert store.order("f", workspace="fall")["sources"][0]["sha256"] == case["hidden"].sha256
    with pytest.raises(CaseError, match="may not be shown here now"):
        store.shown_order("f", workspace="fall", authority=AUTHORITY)


def test_nothing_is_left_out_while_everything_may_be_shown(case, capsys):
    store = case["store"]
    assert store.not_shown([m.sha256 for m in store.members("f")], authority=AUTHORITY) == set()
    cov = coverage.build(store, "f", AUTHORITY)
    assert "hidden_rows" not in cov
    store.confirm("f", [case["a"].id], actor="tester")
    assert store.shown_order("f", workspace="fall", authority=AUTHORITY) == store.order("f", workspace="fall")


def test_the_states_of_many_originals_are_those_of_one(case):
    ctx = case["store"].ctx
    shas = [m.sha256 for m in case["store"].members("f")] + ["0" * 64]
    many = ctx.show_states(shas, (Operation.READ,), authority=AUTHORITY)
    assert many == {s: ctx.show_state(s, (Operation.READ,), authority=AUTHORITY) for s in shas}
    assert many["0" * 64] != "ok"


def test_consultation_matches_leave_out_the_row_of_a_blocked_statement(case, capsys):
    store, root = case["store"], case["root"]
    original = put(root, ("Erster Text " + SHARED).encode() + b" Ministerium", "markministerium.txt")
    store.add("f", original.sha256, role="source", status="proposed", authority=AUTHORITY, actor="tester",
              label="Markministerium: Stellungnahme zum Referentenentwurf", note="Markministeriumnotiz",
              found_by=FoundBy.of(Method.CONSULTATION, date="2026-04-01"))
    _, text, _ = output(root, capsys, "consultation", "f", "--match-only")
    assert "Markministerium" in text
    block(root, original.sha256, capsys)
    for argv in (("consultation", "f", "--match-only"), ("consultation", "f", "--match-only", "--json")):
        code, out, err = output(root, capsys, *argv)
        assert code == 0 and "Markministerium" not in out + err
        assert "1 Zeile(n) nicht gezeigt" in err


def test_a_match_row_of_a_member_that_left_the_case_meanwhile_is_left_out(case, monkeypatch):
    store = case["store"]
    rows = hearings.match(store, "f", AUTHORITY)
    gone = {**rows[0], "member": 999, "label": "Markgegangen"}
    monkeypatch.setattr(hearings, "match", lambda *args, **kwargs: rows + [gone])
    shown, left_out = hearings.shown_match(store, "f", AUTHORITY)
    assert shown == rows and left_out == 1


def test_coverage_leaves_out_a_contained_line_that_names_a_hidden_member(case, monkeypatch):
    store = case["store"]
    sources = [m.id for m in store.members("f") if m.role == "source" and m.found_by.method is Method.LOBBYREGISTER]
    monkeypatch.setattr(coverage, "_same_text", lambda texts: ([], [(sources[0], sources[1], 0.95)]))
    cov = coverage.build(store, "f", AUTHORITY)
    assert "Markorga" in cov["contained"][0]["shorter"] and "hidden_rows" not in cov
    states = ScopeContext.show_states
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        s: ("withdrawn" if s == case["hidden"].sha256 else state)
        for s, state in states(self, sha256s, operations, authority=authority).items()})
    after = coverage.build(store, "f", AUTHORITY)
    assert after["contained"] == [] and after["hidden_rows"] == 2      # the organisation's row and the line
    assert "Markorga" not in json.dumps(after, ensure_ascii=False) + coverage.page(after)


@pytest.mark.parametrize("fault", ["store", "database", "file"])
def test_block_data_that_cannot_be_read_leaves_every_state_open(case, monkeypatch, fault):
    import sqlite3
    from open_intelligence.data.original_store import StoreError
    ctx = case["store"].ctx
    error = {"store": StoreError("store_unavailable", "x"), "database": sqlite3.DatabaseError("x"),
             "file": OSError("x")}[fault]

    def broken(self, sha256s):
        raise error
    monkeypatch.setattr(ScopeContext, "blocked_among", broken)
    shas = [m.sha256 for m in case["store"].members("f")]
    assert set(ctx.show_states(shas, (Operation.READ,), authority=AUTHORITY).values()) == {"unavailable"}
    assert case["store"].not_shown(shas, authority=AUTHORITY) == set(shas)


def test_a_store_that_cannot_be_read_leaves_the_state_of_its_original_open(case, monkeypatch):
    import sqlite3
    ctx = case["store"].ctx
    permitted = ScopeContext.permitted_copies
    for error in (OSError("x"), sqlite3.OperationalError("x")):
        def copies(self, sha256, operations, *, authority):
            if sha256 == case["hidden"].sha256:
                raise error
            return permitted(self, sha256, operations, authority=authority)
        monkeypatch.setattr(ScopeContext, "permitted_copies", copies)
        shas = [m.sha256 for m in case["store"].members("f")]
        states = ctx.show_states(shas, (Operation.READ,), authority=AUTHORITY)
        assert states[case["hidden"].sha256] == "unavailable"
        assert {s for s, state in states.items() if state != "ok"} == {case["hidden"].sha256}


# correction round: each test below fails with one weaker fix (an organisation's originals taken only from its
# statements, a group's only from its first statement, a confirmed group counted in the note of the open list,
# the order checked on its sources only)

def test_coverage_leaves_out_an_organisation_whose_register_hint_alone_is_blocked(case, capsys):
    """The hint (register entry, role hint) and the statement are different originals; only the hint's original is
    blocked. The organisation's name and link come from the hint, so its row is left out."""
    store, root = case["store"], case["root"]
    hint = put(root, json.dumps({"registerNumber": "R900003", "lobbyistIdentity": {"name": "Hinweisorg Verband"}})
               .encode(), "hinweisorg.json", "application/json")
    statement = put(root, entry("R900003", "Hinweisorg Verband", "RV9000003", "Hinweistitel", "Hinweisbeschreibung",
                                "21/9903", "SG900003", "Ganz eigene Worte ohne Gemeinsamkeit mit den anderen Papieren"),
                    "hinweisstellungnahme.json", "application/json")
    base = FoundBy.of(Method.LOBBYREGISTER, register_number="R900003", match="title", regulatory_projects=["RV9000003"])
    store.add("f", hint.sha256, role="hint", label="Lobbyregister R900003: Hinweisorg Verband", authority=AUTHORITY,
              actor="tester", found_by=base.with_(detail="RV9000003 Vorhaben"), status="proposed",
              link="https://example.test/hinweisverweis")
    store.add("f", statement.sha256, role="source", label="Hinweisorg Verband: Stellungnahme 2026-05-01 (SG900003)",
              authority=AUTHORITY, actor="tester", status="proposed", pointer=STATEMENT_POINTER,
              link="https://example.test/hinweispdf.pdf",
              found_by=base.with_(statement="SG900003", project="RV9000003", date="2026-05-01"))
    before, cov = coverage_outputs(case, capsys)
    for kind, text in before.items():
        assert "Hinweisorg" in text and "R900003" in text, kind
    assert "hinweisverweis" in before["json"] and "hinweisverweis" in before["page"]

    block(root, hint.sha256, capsys, "--pointer", "/lobbyistIdentity/name")
    assert not context(root, "fall").original_blocked(statement.sha256)
    after, cov_after = coverage_outputs(case, capsys)
    for kind, text in after.items():
        for marker in ("Hinweisorg", "R900003", "hinweisverweis", "hinweispdf"):
            assert marker not in text, (kind, marker)
        assert "Sichtorg" in text and "Markorga" in text, kind
    assert cov_after["counts"] == cov["counts"] and cov_after["statements"] == cov["statements"]
    assert cov_after["hidden_rows"] == 1
    assert "1 Zeile(n) nicht gezeigt" in after["text"] and "1 Zeile(n) nicht gezeigt" in after["page"]


def test_a_project_is_left_out_when_its_second_statement_alone_is_blocked(case, capsys):
    """One Regelungsvorhaben, two statements on different originals; only the second one's original is blocked."""
    store, root = case["store"], case["root"]
    members = []
    for statement, day, words in (("SG900003", "2026-05-01", "Erste eigene Worte"),
                                  ("SG900004", "2026-05-02", "Zweite eigene Worte")):
        original = put(root, entry("R900003", "Zweiorg Verband", "RV9000003", "Zweititel Vorhaben",
                                   "Zweibeschreibung", "21/9903", statement, words + " ohne Gemeinsamkeit"),
                       f"zweiorg-{statement}.json", "application/json")
        base = FoundBy.of(Method.LOBBYREGISTER, register_number="R900003", match="title",
                          regulatory_projects=["RV9000003"])
        members.append(store.add("f", original.sha256, role="source", authority=AUTHORITY, actor="tester",
                                 label=f"Zweiorg Verband: Stellungnahme {day} ({statement})", status="proposed",
                                 pointer=STATEMENT_POINTER,
                                 found_by=base.with_(statement=statement, project="RV9000003", date=day)))
    markers = ("Zweiorg", "RV9000003", "Zweititel", "Zweibeschreibung", "SG900003", "SG900004", "R900003")
    _, text, _ = output(root, capsys, "projects", "f", "--all")
    _, raw, _ = output(root, capsys, "projects", "f", "--all", "--json")
    _, single, _ = output(root, capsys, "project", "f", "RV9000003")
    for marker in markers:
        assert marker in raw and marker in single, marker
    assert "Zweiorg" in text and "RV9000003" in text

    block(root, members[1].sha256, capsys, "--pointer", STATEMENT_POINTER)
    assert not context(root, "fall").original_blocked(members[0].sha256)
    for argv in (("projects", "f"), ("projects", "f", "--all"), ("projects", "f", "--all", "--json")):
        code, out, err = output(root, capsys, *argv)
        assert code == 0, argv
        for marker in markers:
            assert marker not in out + err, (argv, marker)
        assert "1 Regelungsvorhaben nicht gezeigt" in err, argv
        assert "RV9000002" in out and "RV9000001" in out, argv
    for argv in (("project", "f", "RV9000003"), ("project", "f", "RV9000003", "--confirm", "--yes")):
        code, out, err = output(root, capsys, *argv)
        assert code == USAGE and "may not be shown here now" in err, argv
        for marker in markers:
            if marker != "RV9000003":
                assert marker not in out + err, (argv, marker)
    assert store.reviews("f") == {}


def test_the_note_of_the_open_projects_does_not_count_a_confirmed_group_it_would_not_list(case, capsys):
    """Without --all only open and mixed groups are listed; a confirmed group that is left out is not counted."""
    store, root = case["store"], case["root"]
    store.confirm("f", [case["a"].id], actor="tester")
    _, raw, _ = output(root, capsys, "projects", "f", "--all", "--json")
    assert {g["project"]: g["state"] for g in json.loads(raw)}["RV9000001"] == "confirmed"

    block(root, case["hidden"].sha256, capsys, "--pointer", STATEMENT_POINTER)
    for argv in (("projects", "f"), ("projects", "f", "--json")):
        code, out, err = output(root, capsys, *argv)
        assert code == 0 and "nicht gezeigt" not in err, argv
        assert "RV9000002" in out and "Markorga" not in out + err, argv
    for argv in (("projects", "f", "--all"), ("projects", "f", "--all", "--json")):
        code, out, err = output(root, capsys, *argv)
        assert code == 0 and "1 Regelungsvorhaben nicht gezeigt" in err, argv
        assert "Markorga" not in out + err, argv


def test_case_order_refuses_when_a_blocked_original_is_a_confirmed_target(case, capsys, tmp_path):
    store, root = case["store"], case["root"]
    store.confirm("f", [case["a"].id], actor="tester")
    target = put(root, b"Zielgesetz mit eigenen Worten", "markziel.txt")
    added = store.add("f", target.sha256, role="target", label="Markziel Gesetzentwurf", note="Markzielnotiz",
                      link="https://example.test/markzielverweis", authority=AUTHORITY, actor="tester",
                      found_by=FoundBy.of(Method.MANUAL))
    code, out, _ = output(root, capsys, "order", "f")
    assert code == 0 and "Markziel" in out and "Markzielnotiz" in out and "markzielverweis" in out

    block(root, target.sha256, capsys)
    assert not context(root, "fall").original_blocked(case["hidden"].sha256)
    for argv in (("order", "f"), ("order", "f", "--output", str(tmp_path / "auftrag.json"))):
        code, out, err = output(root, capsys, *argv)
        assert code == USAGE, argv
        assert out == "" and f"member {added.id}" in err and "may not be shown here now" in err, argv
        for marker in ("Markziel", "Markzielnotiz", "markzielverweis", target.sha256[:12]):
            assert marker not in out + err, (argv, marker)
    assert not (tmp_path / "auftrag.json").exists()


def test_the_coverage_page_file_is_refused_by_the_release_decision_not_filtered(tmp_path, capsys):
    """``case coverage --out`` keeps its release decision: with a blocked original among the members the page is not
    written at all (it is not a filtered page). Public register entries, so the page may be put out before."""
    from open_intelligence.acquisition.common import public_restrictions
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="Prüffall", question="Wer?", actor="tester")
    retrievals = []
    for number, org, project, statement in (("R900001", "Markorga Verband", "RV9000001", "SG900001"),
                                            ("R900002", "Sichtorg Verband", "RV9000002", "SG900002")):
        record = OriginalRecord(entry(number, org, project, "Titel", "Beschreibung", "21/9901", statement,
                                      f"{org} eigene Worte"), "lobbyregister", "registerentry", number,
                                f"https://example.test/{number}", f"https://example.test/{number}",
                                "2026-11-17T10:00:00+00:00", "application/json", 200, {})
        retrieval = context(root, "fall").originals().put(record, restrictions=public_restrictions(),
                                                          authority=AUTHORITY).retrieval
        add_entry(store, retrieval, number, org, project, statement, link=f"https://example.test/{org[:4]}verweis",
                  pdf=f"https://example.test/{org[:4]}pdf.pdf", note="")
        retrievals.append(retrieval)
    code, _, _ = output(root, capsys, "coverage", "f", "--out", str(tmp_path / "vorher.html"))
    assert code == 0 and "Markorga" in (tmp_path / "vorher.html").read_text(encoding="utf-8")
    block(root, retrievals[0].sha256, capsys, "--pointer", STATEMENT_POINTER)
    code, out, err = output(root, capsys, "coverage", "f", "--out", str(tmp_path / "nachher.html"))
    assert code != 0 and not (tmp_path / "nachher.html").exists()
    assert "protection" in err and "page written" not in out
    # the release decision's own refusal names no part of the original's SHA-256 (owner decision of 18.12.2026), and
    # names, numbers and links of the entry do not appear
    for marker in ("Markorga", "R900001", "Markverweis", "SG900001", retrievals[0].sha256[:8]):
        assert marker not in out + err, marker


def test_one_note_for_left_out_rows_and_one_mark_for_a_hidden_original_word_as_before():
    """C5: ``left_out_note`` (coverage, hearings, consultations, Regelungsvorhaben) and ``mark_for`` (members, the
    message of an unreadable member, removal notes) give the wordings each place gave before, byte for byte."""
    from open_intelligence.cases import coverage
    from open_intelligence.cases.store import FoundBy, Member, Unreadable, left_out_note, mark_for
    cause = "das hier zurzeit nicht gezeigt werden darf (gesperrt, entzogen oder derzeit nicht prüfbar)"
    assert left_out_note(2, "rows") == f"2 Zeile(n) nicht gezeigt: sie nennen ein Dokument, {cause}"
    assert left_out_note(1, "projects") == f"1 Regelungsvorhaben nicht gezeigt: es beruht auf einem Dokument, {cause}"
    assert left_out_note(0, "rows") == left_out_note(0, "projects") == ""
    assert coverage._hidden_note(3) == f"3 Zeile(n) nicht gezeigt: sie nennen ein Dokument, {cause}; gezählt ist es weiter"
    assert [mark_for(s) for s in ("blocked", "withdrawn", "unavailable")] == [
        "[gesperrt]", "[gesperrt]", "[derzeit nicht prüfbar]"]
    member = Member(7, "a" * 64, "r" * 32, "source", "GEHEIMLABEL", "", "", FoundBy.of("manual"), "confirmed",
                    "2026-12-18T00:00:00+00:00", "t")
    assert str(Unreadable(member, "x", state="unavailable")) == \
        "member 7 ([derzeit nicht prüfbar]): may not be read here now (unavailable)"
    assert str(Unreadable(member, "x", state="blocked")) == "member 7 ([gesperrt]): may not be read here now (blocked)"
    assert str(Unreadable(member, "gone")) == "member 7 (GEHEIMLABEL): gone"

"""The Redaktion, part one (B5, ADR-068): session token, host and origin checks, CSRF, escaping, scope
separation, and reviewing claims through forms exactly as on the command line."""

import json
import re

import pytest
from starlette.testclient import TestClient

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion.app import Config, create_app
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    WorkspaceRegistry(root).create("anderer", actor="jutta", purpose="test", protection="standard")
    return root


@pytest.fixture
def data(root):
    statement = put(root, STATEMENT, "stellungnahme.txt")
    cases = CaseStore(context(root, "fall"))
    cases.create("altersvorsorge", title="Altersvorsorgereform", question="Wer forderte was?", actor="jutta")
    cases.add("altersvorsorge", statement.sha256, role="source", label="Verband <b>X</b>", authority=AUTHORITY,
              actor="jutta", found_by=FoundBy.of("manual"))
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Der Verband fordert einen <script>alert(1)</script> Deckel.", kind="quellenaussage",
                                rendering="sinngemaess",
                                actor="jutta", case="altersvorsorge")
    knowledge.add_quote(claim, sha256=statement.sha256, quote=QUOTE, actor="jutta")
    return {"knowledge": knowledge, "claim": claim, "statement": statement}


def client(root, workspace="fall", login=True, app=None):
    app = app or create_app(Config(str(root), workspace, "jutta", TOKEN))
    c = TestClient(app, base_url=BASE, follow_redirects=False)
    if login:
        assert c.get(f"/?token={TOKEN}").status_code == 303
    return c


def csrf(page: str) -> str:
    return re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)


def post(c, path, page, **fields):
    return c.post(path, data={"csrf": csrf(page), **fields}, headers={"Origin": BASE})


def option(page: str, key: str) -> str:
    """The value of the document option shown with ``key`` (S1 …) on a claim page."""
    import html
    return html.unescape(re.search(rf"<option value='([^']+)'>{key} – ", page).group(1))


def test_nothing_without_the_start_token(root, data):
    c = client(root, login=False)
    assert c.get("/").status_code == 403
    assert c.get("/kern/kern.min.css").status_code == 403
    assert c.get("/?token=" + "x" * 43).status_code == 403
    response = c.get(f"/fall/altersvorsorge?token={TOKEN}")
    assert response.status_code == 303 and response.headers["location"] == "/fall/altersvorsorge"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie.replace("Strict", "strict")
    assert c.get("/fall/altersvorsorge").status_code == 200


def test_other_host_names_are_refused(root, data):
    c = client(root)
    assert c.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert c.get("/", headers={"Host": "localhost:8123"}).status_code == 200


def test_every_page_is_escaped_and_sent_with_a_strict_policy(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}")
    assert page.status_code == 200
    assert "<script>alert(1)</script>" not in page.text and "&lt;script&gt;" in page.text
    assert "default-src 'none'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-store" and page.headers["referrer-policy"] == "same-origin"
    case = c.get("/fall/altersvorsorge").text
    assert "Verband &lt;b&gt;X&lt;/b&gt;" in case and "S1" in case


def test_the_claim_page_shows_the_original_next_to_the_evidence(root, data):
    page = client(root).get(f"/aussage/{data['claim']}").text
    assert f"<mark>{QUOTE}</mark>" in page and data["statement"].sha256[:16] in page
    assert "Belegstand 2" in page and "Bestätigen ist erst möglich" not in page


def test_a_form_needs_the_csrf_token_and_the_same_origin(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    path = f"/aussage/{data['claim']}/pruefen"
    fields = {"decision": "confirmed", "note": "steht so da", "state": "2"}
    assert c.post(path, data={**fields, "csrf": "0" * 64}, headers={"Origin": BASE}).status_code == 403
    assert c.post(path, data={**fields, "csrf": csrf(page)}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert c.post(path, data={**fields, "csrf": csrf(page)}).status_code == 403  # neither Origin nor Referer
    assert c.post(path, data={**fields, "csrf": csrf(page)}, headers={"Origin": "null"}).status_code == 403
    assert data["knowledge"].assessments(data["claim"]) == []
    response = post(c, path, page, **fields, actor="jemand-anderes")
    assert response.status_code == 303
    assessment = data["knowledge"].assessments(data["claim"])[0]
    assert (assessment["actor"], assessment["decision"], assessment["note"]) == ("jutta", "confirmed", "steht so da")
    assert data["knowledge"].status(data["claim"])["usable"]


def test_the_store_rules_apply_to_forms_too(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    stale = post(c, f"/aussage/{data['claim']}/pruefen", page, decision="confirmed", note="x", state="1")
    assert stale.status_code == 400 and "evidence state 2, not 1" in stale.text
    empty = post(c, f"/aussage/{data['claim']}/pruefen", page, decision="rejected", note=" ", state="2")
    assert empty.status_code == 400


def test_a_new_claim_and_its_evidence_can_be_added_through_the_forms(root, data):
    c = client(root)
    page = c.get("/fall/altersvorsorge").text
    response = post(c, "/fall/altersvorsorge/aussage", page, text="Der Verband will Aktienfonds.", kind="quellenaussage", rendering="sinngemaess")
    assert response.status_code == 303
    claim = int(re.search(r"/aussage/(\d+)", response.headers["location"]).group(1))
    page = c.get(f"/aussage/{claim}").text
    assert "Bestätigen ist erst möglich" in page
    added = post(c, f"/aussage/{claim}/beleg", page, doc=option(page, "S1"), quote="Positivliste um Aktienfonds",
                 direction="supports")
    assert added.status_code == 303 and "verifiziert" in c.get(added.headers["location"]).text
    early = post(c, f"/aussage/{claim}/pruefen", page, decision="confirmed", note="x", state="1")
    assert early.status_code == 400
    assert data["knowledge"].claim(claim)["created_by"] == "jutta"


def test_a_blocked_claim_shows_no_text_and_has_no_forms(root, data):
    data["knowledge"].block("claim", data["claim"], reason="privacy", actor="jutta")
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    assert "alert(1)" not in page and "[gesperrt]" in page and "/pruefen" not in page
    assert "alert(1)" not in c.get("/fall/altersvorsorge").text


def test_the_redaktion_sees_only_its_own_workspace(root, data):
    other = client(root, workspace="anderer")
    assert other.get("/fall/altersvorsorge").status_code == 400  # no such case there
    assert "alert(1)" not in other.get(f"/aussage/{data['claim']}").text


def test_a_withdrawn_source_is_not_shown_in_the_text_view(root, data):
    c = client(root)
    version = data["knowledge"].evidence(data["claim"])[0]["text_version"]
    assert c.get(f"/textfassung/{version}").status_code == 200
    context(root, "fall").originals().delete(data["statement"].retrieval_id, authority=AUTHORITY)
    page = c.get(f"/textfassung/{version}")
    assert page.status_code == 400 and QUOTE not in page.text
    assert QUOTE not in c.get(f"/aussage/{data['claim']}").text


# -- review of #151 ---------------------------------------------------------------------------------

def test_the_start_address_opens_one_session_only_and_is_not_the_session(root, data):
    app = create_app(Config(str(root), "fall", "jutta", TOKEN))
    first = client(root, app=app)
    assert TOKEN not in first.cookies.get("oi_redaktion", "") and first.cookies.get("oi_redaktion")
    second = client(root, app=app, login=False)
    assert second.get(f"/?token={TOKEN}").status_code == 403  # e.g. from the shell or browser history
    second.cookies.set("oi_redaktion", TOKEN)
    assert second.get("/").status_code == 403
    assert first.get("/").status_code == 200


def test_the_document_chosen_for_evidence_is_bound_to_its_original(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    chosen = option(page, "S1")
    other = put(root, "Ein anderes Papier: Positivliste um Aktienfonds.", "anderes.txt")
    cases = CaseStore(context(root, "fall"))
    cases.add("altersvorsorge", other.sha256, role="source", label="Anderer", authority=AUTHORITY, actor="jutta",
              found_by=FoundBy.of("manual"))
    first = next(m for m in cases.members("altersvorsorge") if m.sha256 == data["statement"].sha256)
    cases.remove("altersvorsorge", first.id, reason="Test", actor="jutta", authority=AUTHORITY)  # S1 now names the other paper
    refused = post(c, f"/aussage/{data['claim']}/beleg", page, doc=chosen, quote="Positivliste um Aktienfonds")
    assert refused.status_code == 400 and "nicht (mehr) bestätigtes Mitglied" in refused.text
    forged = json.dumps({"sha256": other.sha256, "pointer": "", "key": "S7"})
    refused = post(c, f"/aussage/{data['claim']}/beleg", page, doc=forged, quote="Positivliste um Aktienfonds")
    assert refused.status_code == 400 and "anderes Dokument" in refused.text
    evidence = [e for e in data["knowledge"].evidence(data["claim"])]
    assert len(evidence) == 1  # nothing was added to the wrong original


def test_a_protected_claim_cannot_be_judged_or_changed_through_forms(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    context(root, "fall").originals().delete(data["statement"].retrieval_id, authority=AUTHORITY)
    shown = c.get(f"/aussage/{data['claim']}").text
    assert "geschützt" in shown and "/pruefen" not in shown and "/beleg" not in shown
    for path, fields in ((f"/aussage/{data['claim']}/pruefen", {"decision": "confirmed", "note": "x", "state": "3"}),
                         (f"/aussage/{data['claim']}/pruefen", {"decision": "rejected", "note": "x", "state": "3"}),
                         (f"/aussage/{data['claim']}/beleg", {"doc": "{}", "quote": "Positivliste"})):
        response = post(c, path, page, **fields)
        assert response.status_code == 400 and "ist geschützt" in response.text
    assert data["knowledge"].assessments(data["claim"]) == []


def test_bad_numbers_and_malformed_requests_are_answered_not_crashed(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    for fields in ({"decision": "confirmed", "note": "x", "state": "abc"},
                   {"decision": "confirmed", "note": "x", "state": "2", "replacement": "1e9"},
                   {"decision": "confirmed", "note": "x"}):
        response = post(c, f"/aussage/{data['claim']}/pruefen", page, **fields)
        assert response.status_code == 400 and "Eingabe ungültig" in response.text
    response = post(c, f"/aussage/{data['claim']}/beleg", page, doc="kein json", quote="x y z")
    assert response.status_code == 400
    response = post(c, f"/aussage/{data['claim']}/beleg", page, doc=option(page, "S1"), quote="x y z", replaces="-1")
    assert response.status_code == 400
    broken = c.post(f"/aussage/{data['claim']}/pruefen", content=b"--x\r\nkaputt", headers={
        "Origin": BASE, "Content-Type": "multipart/form-data; boundary=x"})
    assert broken.status_code in (400, 403)
    assert c.get("/aussage/999999").status_code == 400 and c.get("/textfassung/abc").status_code == 404


# -- B7: forms found missing during acceptance ------------------------------------------------------

def test_a_history_finding_and_a_corrected_claim_can_be_added_in_the_browser(root, data):
    from test_cases import LAW_V1, LAW_V2
    cases = CaseStore(context(root, "fall"))
    for text, name, kind, date in ((LAW_V1, "v1.txt", "gesetzentwurf", "2026-01-01"),
                                   (LAW_V2, "v2.txt", "gesetzesbeschluss", "2026-03-01")):
        original = put(root, text, name, None)
        cases.add("altersvorsorge", original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
        # its text version, as the job „Text gewinnen“ makes it: a request of the Redaktion makes none
        data["knowledge"].prepare_text(original.sha256, actor="jutta")
    c = client(root)
    page = c.get("/fall/altersvorsorge").text
    created = post(c, "/fall/altersvorsorge/aussage", page, text="§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess")
    claim = int(re.search(r"/aussage/(\d+)", created.headers["location"]).group(1))
    page = c.get(f"/aussage/{claim}").text
    import html
    fassung = html.unescape(re.search(r"<option value='([^']+)'>T2 – ", page).group(1))
    added = post(c, f"/aussage/{claim}/verlauf", page, vorschrift="§ 1", fassung=fassung)
    assert added.status_code == 303 and "unverändert" in c.get(added.headers["location"]).text
    status = data["knowledge"].status(claim)
    assert status["finding"] == "verified" and status["evidenced"]
    before = len(data["knowledge"].evidence(claim))
    wrong = json.dumps({"key": "T2", "sha256": "0" * 64})
    refused = post(c, f"/aussage/{claim}/verlauf", page, vorschrift="§ 1", fassung=wrong)
    assert refused.status_code == 400 and "anderes Dokument" in refused.text
    assert len(data["knowledge"].evidence(claim)) == before  # nothing stored for a changed Fassung
    # a corrected wording: new claim that supersedes, then "korrigiert" with it
    corrected = post(c, "/fall/altersvorsorge/aussage", page, text="§ 1 bleibt wörtlich gleich.", kind="tatsache",
                     supersedes=str(claim), rendering="sinngemaess")
    successor = int(re.search(r"/aussage/(\d+)", corrected.headers["location"]).group(1))
    page = c.get(f"/aussage/{claim}").text
    assert f'<option value="{successor}">A{successor}</option>' in page
    done = post(c, f"/aussage/{claim}/pruefen", page, decision="corrected", note="genauer gefasst", state="2",
                replacement=str(successor))
    assert done.status_code == 303 and data["knowledge"].status(claim)["superseded_by"] == [successor]


def test_a_new_claim_needs_a_chosen_kind(root, data):
    c = client(root)
    page = c.get("/fall/altersvorsorge").text
    assert '<option value="" selected disabled>– Art wählen –</option>' in page
    refused = post(c, "/fall/altersvorsorge/aussage", page, text="Ein Satz.", kind="", rendering="sinngemaess")
    assert refused.status_code == 400 and "Art der Aussage wählen" in refused.text

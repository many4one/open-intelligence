"""C1.3: topics, assignment of documents, claims and cases to several topics without copies, contradictions
between claims, the entry page with its claims side by side, and removing an assignment with a reason."""

import sqlite3

import pytest

from open_intelligence.cases import cli as cases_cli
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, put
from test_library_protection import block, refuse
from test_redaktion import client, csrf, data, post, root  # noqa: F401 - fixtures
from test_redaktion_library import EVERYTHING, connector_original, indexed, rows, shown


def flat(page: str) -> str:
    """The text of a page with every run of white space as one blank."""
    return " ".join(shown(page).split())


def knowledge_of(root, workspace="fall"):
    return KnowledgeStore(context(root, workspace), EVERYTHING)


def topic(c, name, title):
    response = post(c, "/themen", c.get("/themen").text, kurzname=name, titel=title)
    assert response.status_code == 303 and response.headers["location"].startswith("/eintrag/"), response.text
    return int(response.headers["location"].split("/eintrag/")[1].split("?")[0])


def second_claim(root, text="Der Verband lehnt jeden Deckel ab."):
    knowledge = knowledge_of(root)
    return knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                               case="altersvorsorge")


# -- the rules live in the knowledge store ----------------------------------------------------------------------

def test_a_topic_has_a_short_name_and_exists_once(root, data):
    knowledge = knowledge_of(root)
    entry = knowledge.add_topic("altersvorsorge", title="Altersvorsorge", actor="jutta")
    assert knowledge.entry(entry)["identity"] == "thema:altersvorsorge" and knowledge.entry(entry)["kind"] == "thema"
    for bad in ("", "Mit Leerzeichen", "ä", "-anfang", "x" * 70, "a/b"):
        with pytest.raises(KnowledgeError):
            knowledge.add_topic(bad, title="T", actor="jutta")
    with pytest.raises(KnowledgeError, match="already exists"):
        knowledge.add_topic("altersvorsorge", title="Noch einmal", actor="jutta")


def test_assignments_follow_one_rule_per_kind_and_exist_once(root, data):
    knowledge = knowledge_of(root)
    thema = knowledge.add_topic("kosten", title="Kosten", actor="jutta")
    organisation = knowledge.add_entry(kind="organisation", identity="lobbyregister:R000123", title="BVI", actor="jutta")
    sha = data["statement"].sha256
    links = [knowledge.assign(thema, "original", sha, actor="jutta"),
             knowledge.assign(thema, "claim", str(data["claim"]), actor="jutta"),
             knowledge.assign(thema, "case", "altersvorsorge", actor="jutta")]
    view = knowledge.entry_view(thema)
    assert {(a["kind"], a["relation"]) for a in view["assignments"]} == {
        ("original", "part_of"), ("claim", "concerns"), ("case", "concerns")}
    assert view["originals"] == [sha] and [c["id"] for c in view["claims"]] == [data["claim"]]
    with pytest.raises(KnowledgeError, match="already"):
        knowledge.assign(thema, "original", sha, actor="jutta")
    with pytest.raises(KnowledgeError, match="topic"):
        knowledge.assign(organisation, "original", sha, actor="jutta")  # only a topic takes assignments
    with pytest.raises(KnowledgeError):
        knowledge.assign(thema, "entry", str(organisation), actor="jutta")
    with pytest.raises(KnowledgeError):
        knowledge.assign(thema, "original", "f" * 64, actor="jutta")  # not stored here
    with pytest.raises(KnowledgeError, match="reason"):
        knowledge.unlink(links[0], reason="  ", actor="jutta")
    knowledge.unlink(links[0], reason="gehört nicht zum Thema", actor="jutta")
    view = knowledge.entry_view(thema)
    assert view["originals"] == []
    assert [(r["kind"], r["reason"]) for r in view["removed"]] == [("original", "gehört nicht zum Thema")]
    knowledge.assign(thema, "original", sha, actor="jutta")  # after a removal it may be assigned again


def test_only_two_different_claims_contradict_each_other_once(root, data):
    knowledge = knowledge_of(root)
    other = second_claim(root)
    link = knowledge.contradict(data["claim"], other, actor="jutta", note="Deckel ja oder nein")
    for a, b in ((data["claim"], other), (other, data["claim"])):
        with pytest.raises(KnowledgeError, match="already"):
            knowledge.contradict(a, b, actor="jutta")
    with pytest.raises(KnowledgeError):
        knowledge.contradict(other, other, actor="jutta")
    assert [(c["other"], c["note"]) for c in knowledge.contradictions(data["claim"])] == [(other, "Deckel ja oder nein")]
    assert [c["other"] for c in knowledge.contradictions(other)] == [data["claim"]]
    # a contradiction is for people to weigh: it changes no status
    assert knowledge.status(data["claim"])["support"] == "open"
    knowledge.unlink(link, reason="kein Widerspruch, andere Frage", actor="jutta")
    assert knowledge.contradictions(other) == []


# -- acceptance: one document in two topics and two cases, without a copy ------------------------------------------

def test_one_document_in_two_topics_and_two_cases_without_a_copy(root, data):
    c = client(root)
    document = indexed(root, connector_original(root))
    CaseStore(context(root, "fall")).create("zweiter", title="Zweiter Fall", actor="jutta")
    store = context(root, "fall").originals()
    before = len(store.list(authority=EVERYTHING))
    first, second = topic(c, "rente", "Rente"), topic(c, "kosten", "Kosten")
    page = f"/quelle/{document.retrieval_id}"
    for entry in (first, second):
        assert post(c, f"{page}/thema", c.get(page).text, thema=str(entry)).status_code == 303
    for case in ("altersvorsorge", "zweiter"):
        assert post(c, f"{page}/fall", c.get(page).text, zielfall=case, rolle="hint").status_code == 303
    assert len(store.list(authority=EVERYTHING)) == before  # no copy: the same stored original everywhere
    text = shown(c.get(page).text)
    assert "Rente" in text and "Kosten" in text and "altersvorsorge" in text and "zweiter" in text
    [row] = [r for r in rows(c.get("/quellen").text) if "Entwurf eines Reformgesetzes" in r]
    assert "Rente" in row and "Kosten" in row
    for entry in (first, second):
        assert "Entwurf eines Reformgesetzes" in shown(c.get(f"/eintrag/{entry}").text)
    # the library can be narrowed to a topic
    assert len(rows(c.get("/quellen", params={"thema": str(first)}).text)) == 1
    members = [m for name in ("altersvorsorge", "zweiter") for m in CaseStore(context(root, "fall")).members(name)
               if m.sha256 == document.sha256]
    assert len(members) == 2 and {m.retrieval_id for m in members} == {document.retrieval_id}


def test_claims_and_cases_are_assigned_to_a_topic_and_listed_on_its_page(root, data):
    c = client(root)
    entry = topic(c, "deckel", "Kostendeckel")
    claim_page = f"/aussage/{data['claim']}"
    assert post(c, f"{claim_page}/thema", c.get(claim_page).text, thema=str(entry)).status_code == 303
    assert "Kostendeckel" in shown(c.get(claim_page).text)
    page = f"/eintrag/{entry}"
    assert post(c, f"{page}/zuordnen", c.get(page).text, art="fall", wert="altersvorsorge").status_code == 303
    other = second_claim(root)
    assert post(c, f"{page}/zuordnen", c.get(page).text, art="aussage", wert=str(other)).status_code == 303
    text = shown(c.get(page).text)
    assert f"A{data['claim']}" in text and f"A{other}" in text and "Altersvorsorgereform" in text
    assert "<script>alert(1)</script>" not in c.get(page).text  # the claim's text is escaped here too
    listing = shown(c.get("/themen").text)
    assert "Kostendeckel" in listing and "thema:deckel" in listing
    # the same assignment twice is refused, with the reason shown
    again = post(c, f"{page}/zuordnen", c.get(page).text, art="aussage", wert=str(other))
    assert again.status_code == 400 and "bereits" in again.text


# -- contradictions and "strittig" ---------------------------------------------------------------------------------

def test_a_contradiction_is_made_in_the_browser_and_shown_on_the_entry_page(root, data):
    c = client(root)
    other = second_claim(root)
    entry = topic(c, "deckel", "Kostendeckel")
    knowledge = knowledge_of(root)
    for claim in (data["claim"], other):
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    claim_page = f"/aussage/{data['claim']}"
    made = post(c, f"{claim_page}/widerspruch", c.get(claim_page).text, andere=str(other), note="Deckel ja oder nein")
    assert made.status_code == 303
    assert f"widerspricht A{other}" in flat(c.get(claim_page).text)
    assert f"widerspricht A{data['claim']}" in flat(c.get(f"/aussage/{other}").text)
    page = shown(c.get(f"/eintrag/{entry}").text)
    assert "Widersprüche" in page and f"A{data['claim']}" in page and f"A{other}" in page and "Deckel ja oder nein" in page
    # two people who decide differently: the claim is "strittig", visibly, on the entry page
    state = knowledge.status(other)["state"]
    knowledge.assess(other, decision="rejected", note="trägt nicht", actor="jutta", state=state)
    knowledge.assess(other, decision="uncertain", note="unklar", actor="kollegin", state=state)
    assert knowledge.status(other)["support"] == "disputed"
    assert "strittig" in shown(c.get(f"/eintrag/{entry}").text)
    for bad in (str(data["claim"]), "999", "abc", ""):
        assert post(c, f"{claim_page}/widerspruch", c.get(claim_page).text, andere=bad).status_code == 400


# -- removing with a reason ------------------------------------------------------------------------------------------

def test_an_assignment_is_removed_only_with_a_reason_which_is_kept(root, data):
    c = client(root)
    entry = topic(c, "deckel", "Kostendeckel")
    knowledge = knowledge_of(root)
    link = knowledge.assign(entry, "claim", str(data["claim"]), actor="jutta")
    page = f"/eintrag/{entry}"
    refused = post(c, f"/zuordnung/{link}/entfernen", c.get(page).text, grund=" ", zurueck=page)
    assert refused.status_code == 400
    done = post(c, f"/zuordnung/{link}/entfernen", c.get(page).text, grund="betrifft ein anderes Thema", zurueck=page)
    assert done.status_code == 303 and done.headers["location"].startswith(page)
    text = shown(c.get(page).text)
    assert "betrifft ein anderes Thema" in text and "Entfernte Zuordnungen" in text
    assert knowledge.entry_view(entry)["claims"] == []
    with sqlite3.connect(knowledge.path) as db:  # a note, not a deletion: the link row is still there
        assert db.execute("SELECT count(*) FROM links WHERE id = ?", (link,)).fetchone()[0] == 1
    # the address to go back to is a path of this Redaktion, never another site
    other = knowledge.assign(entry, "case", "altersvorsorge", actor="jutta")
    away = post(c, f"/zuordnung/{other}/entfernen", c.get(page).text, grund="x", zurueck="//example.org/")
    assert away.status_code == 303 and away.headers["location"].startswith("/themen")


def test_a_case_member_is_removed_with_a_reason_that_stays_recorded(root, data, capsys):
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    with pytest.raises(CaseError, match="reason"):
        cases.remove("altersvorsorge", member.id, reason=" ", actor="jutta", authority=EVERYTHING)
    assert len(cases.members("altersvorsorge")) == 1
    cases.remove("altersvorsorge", member.id, reason="falsches Dokument", actor="jutta", authority=EVERYTHING)
    assert cases.members("altersvorsorge") == []
    [note] = cases.removals("altersvorsorge", authority=EVERYTHING)
    assert (note["sha256"], note["role"], note["reason"], note["removed_by"]) == (
        member.sha256, "source", "falsches Dokument", "jutta")
    # the same original may become a member again; the note stays
    cases.add("altersvorsorge", member.sha256, role="source", label="wieder da", authority=AUTHORITY, actor="jutta",
              found_by=FoundBy.of("manual"))
    assert len(cases.removals("altersvorsorge", authority=EVERYTHING)) == 1
    [again] = cases.members("altersvorsorge")
    # the command line asks for the reason too
    assert cases_cli.main(["remove", "altersvorsorge", str(again.id), "--reason", "doch nicht", "--workspace",
                           "fall", "--store", str(root), "--actor", "jutta"]) == 0
    assert [n["reason"] for n in cases.removals("altersvorsorge", authority=EVERYTHING)] == ["falsches Dokument", "doch nicht"]


def test_a_document_leaves_a_case_in_the_browser_with_a_reason(root, data):
    c = client(root)
    page = f"/quelle/{data['statement'].retrieval_id}"
    cases = CaseStore(context(root, "fall"))
    [member] = cases.members("altersvorsorge")
    refused = post(c, f"{page}/fall-entfernen", c.get(page).text, mitgliedsfall="altersvorsorge", mitglied=str(member.id), grund="")
    assert refused.status_code == 400 and len(cases.members("altersvorsorge")) == 1
    done = post(c, f"{page}/fall-entfernen", c.get(page).text, mitgliedsfall="altersvorsorge", mitglied=str(member.id),
                grund="gehört in einen anderen Fall")
    assert done.status_code == 303 and cases.members("altersvorsorge") == []
    assert cases.removals("altersvorsorge", authority=EVERYTHING)[0]["reason"] == "gehört in einen anderen Fall"
    assert "keinem zugeordnet" in shown(c.get(page).text)


def test_a_version_6_case_database_gains_the_removal_notes_and_keeps_its_members(root, data):
    cases = CaseStore(context(root, "fall"))
    with sqlite3.connect(cases.path) as db:
        db.execute("DROP TABLE member_removals")
        db.execute("PRAGMA user_version = 6")
    assert len(cases.members("altersvorsorge")) == 1 and cases.removals("altersvorsorge", authority=EVERYTHING) == []
    with sqlite3.connect(cases.path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 8


# -- protection ------------------------------------------------------------------------------------------------------

def test_a_blocked_or_withdrawn_original_is_not_on_the_topic_page_or_in_its_counts(root, data, monkeypatch):
    c = client(root)
    visible = indexed(root, connector_original(root, name="offen", title="Offenes Papier", text="Offen zur Rente."))
    blocked = indexed(root, connector_original(root, name="zu", title="Gesperrtes Papier", text="Gesperrt zur Rente."))
    withdrawn = indexed(root, connector_original(root, name="weg", title="Entzogenes Papier", text="Entzogen."))
    entry = topic(c, "rente", "Rente")
    knowledge = knowledge_of(root)
    for retrieval in (visible, blocked, withdrawn):
        knowledge.assign(entry, "original", retrieval.sha256, actor="jutta", note="Notiz zu " + retrieval.record_id)
    assert "3 Dokumente" in shown(c.get("/themen").text)
    block(root, blocked)
    refuse(monkeypatch, withdrawn.retrieval_id)
    page = shown(c.get(f"/eintrag/{entry}").text)
    assert "Offenes Papier" in page and "Gesperrtes Papier" not in page and "Entzogenes Papier" not in page
    assert "Notiz zu zu" not in page and "Notiz zu weg" not in page
    assert blocked.sha256[:12] not in c.get(f"/eintrag/{entry}").text
    assert "1 Dokument" in shown(c.get("/themen").text) and "3 Dokumente" not in shown(c.get("/themen").text)
    # nothing new is assigned from a document that may not be shown
    assert post(c, f"/quelle/{blocked.retrieval_id}/thema", c.get("/themen").text, thema=str(entry)).status_code == 400
    with pytest.raises(KnowledgeError):
        knowledge_of(root).assign(entry, "original", blocked.sha256, actor="jutta")


def test_a_blocked_claim_shows_no_text_on_the_topic_page(root, data):
    c = client(root)
    entry = topic(c, "deckel", "Kostendeckel")
    knowledge = knowledge_of(root)
    other = second_claim(root, "GEHEIMER-WORTLAUT der zweiten Aussage.")
    knowledge.assign(entry, "claim", str(other), actor="jutta")
    knowledge.contradict(data["claim"], other, actor="jutta", note="GEHEIME-NOTIZ")
    knowledge.assign(entry, "claim", str(data["claim"]), actor="jutta")
    knowledge.block("claim", other, reason="privacy", actor="jutta")
    for address in (f"/eintrag/{entry}", f"/aussage/{data['claim']}"):
        page = c.get(address).text
        assert "GEHEIMER-WORTLAUT" not in page and "GEHEIME-NOTIZ" not in page, address


def test_topics_stay_in_their_workspace(root, data):
    c = client(root)
    entry = topic(c, "rente", "Rente")
    foreign = put(root, "Ein Papier des anderen Bereichs.", "fremd.txt", workspace="anderer")
    assert post(c, f"/quelle/{foreign.retrieval_id}/thema", c.get("/themen").text, thema=str(entry)).status_code == 400
    with pytest.raises(KnowledgeError):
        knowledge_of(root).assign(entry, "original", foreign.sha256, actor="jutta")
    other = client(root, workspace="anderer")
    assert "Rente" not in shown(other.get("/themen").text)
    assert other.get(f"/eintrag/{entry}").status_code == 400


def test_the_topic_forms_need_the_session_token_and_origin(root, data):
    c = client(root)
    entry = topic(c, "rente", "Rente")
    token = csrf(c.get("/themen").text)
    assert c.post("/themen", data={"kurzname": "x", "titel": "X"}, headers={"Origin": "http://127.0.0.1:8123"}).status_code == 403
    assert c.post(f"/eintrag/{entry}/zuordnen", data={"csrf": token, "art": "fall", "wert": "altersvorsorge"},
                  headers={"Origin": "https://example.org"}).status_code == 403
    assert client(root, login=False).get("/themen").status_code == 403
    assert knowledge_of(root).entry_view(entry)["assignments"] == []


def test_a_deleted_original_leaves_a_topic_without_a_trace_on_its_pages(root, data):
    from open_intelligence.acquisition.deletion import delete_original
    c = client(root)
    target = indexed(root, connector_original(root, name="loeschen", title="Zu löschendes Papier",
                                              text="Dieser Wortlaut wird gelöscht und darf nirgends bleiben."))
    entry = topic(c, "rente", "Rente")
    knowledge_of(root).assign(entry, "original", target.sha256, actor="jutta",
                              note="Dieser Wortlaut wird gelöscht und darf nirgends bleiben.")
    assert "Zu löschendes Papier" in shown(c.get(f"/eintrag/{entry}").text)
    delete_original(context(root, "fall"), EVERYTHING, target.retrieval_id, actor="jutta")
    for address in (f"/eintrag/{entry}", "/themen", "/quellen"):
        page = c.get(address).text
        assert "Zu löschendes Papier" not in page and "Wortlaut wird gelöscht" not in page, address
    assert "0 Dokumente" in flat(c.get("/themen").text)
    with sqlite3.connect(knowledge_of(root).path) as db:  # the note repeated the deleted wording: it is gone
        assert "Wortlaut" not in repr(db.execute("SELECT note FROM links").fetchall())

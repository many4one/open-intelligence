"""C1.4: research releases and the personal research view over several workspaces (docs/c1-plan.md §6).

Acceptance: without a release no other workspace (not even numbers); with a release, confirmed claims on one
topic are found in several cases; a blocked source vanishes from hits, numbers and facets without rebuilding;
a revocation holds at once. And the view stores nothing in another scope.
"""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import sqlite3

import pytest

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data import sqlite_schema
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalStore, StoreError
from open_intelligence.data.releases import ReleaseError, ResearchReleases
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import service as documents_service
from open_intelligence.documents.index import QueryError
from open_intelligence.knowledge import cli as knowledge_cli, research
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_knowledge import put
from test_library_protection import block, refuse
from test_redaktion import root  # noqa: F401 - fixture
from test_redaktion_library import EVERYTHING, connector_original, indexed

FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
TEXTS = {"fall": "Der Verband A fordert einen Kostendeckel von einem Prozent für das Standarddepot.",
         "anderer": "Der Verband B lehnt den Kostendeckel für das Standarddepot ausdrücklich ab.",
         "dritter": "Ein dritter Verband hält den Kostendeckel für das Standarddepot für zu niedrig."}
QUOTES = {"fall": "fordert einen Kostendeckel von einem Prozent", "anderer": "lehnt den Kostendeckel",
          "dritter": "hält den Kostendeckel"}


def store_of(root, workspace):
    return KnowledgeStore(context(root, workspace), EVERYTHING)


def filled(root, workspace, *, confirm=True):
    """A workspace with one indexed statement, a case, a claim quoting the statement (confirmed), and the topic
    ``thema:kostendeckel`` with that claim."""
    statement = indexed(root, connector_original(root, workspace, name=f"papier-{workspace}",
                                                 title=f"Stellungnahme {workspace}", text=TEXTS[workspace]), workspace)
    cases = CaseStore(context(root, workspace))
    cases.create(f"reform-{workspace}", title=f"Reform ({workspace})", actor="jutta")
    cases.add(f"reform-{workspace}", statement.sha256, role="source", label="Stellungnahme", authority=EVERYTHING,
              actor="jutta", found_by=FoundBy.of("manual"))
    knowledge = store_of(root, workspace)
    made = knowledge.add_claim_with_quote(f"Aussage aus {workspace}: Position zum Kostendeckel.",
                                          kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                          sha256=statement.sha256, quote=QUOTES[workspace],
                                          case=f"reform-{workspace}")
    if confirm:
        knowledge.assess(made["claim"], decision="confirmed", note="geprüft", actor="jutta",
                         state=knowledge.status(made["claim"])["state"])
    topic = knowledge.add_topic("kostendeckel", title="Kostendeckel", actor="jutta")
    knowledge.assign(topic, "claim", str(made["claim"]), actor="jutta")
    knowledge.rebuild_claim_index()
    return {"statement": statement, "claim": made["claim"], "topic": topic}


@pytest.fixture
def three(root):
    WorkspaceRegistry(root).create("dritter", actor="jutta", purpose="test", protection="standard")
    return {name: filled(root, name) for name in ("fall", "anderer", "dritter")}


def release(root, *workspaces, person="jutta", until=FUTURE):
    return ResearchReleases(root).create(list(workspaces), purpose="Vergleich der Positionen zum Kostendeckel",
                                         valid_until=until, actor="jutta", person=person)


def documents(root, query="Kostendeckel", workspace="fall", person="jutta", **options):
    return research.documents(context(root, workspace), EVERYTHING, query, person=person, **options)


def claims(root, query="Kostendeckel", workspace="fall", person="jutta", **options):
    return research.claims(context(root, workspace), EVERYTHING, query, person=person, **options)


def labels(report):
    return sorted({r["scope_label"] for r in report["results"]})


def snapshot(directory):
    """Every file below a directory with its content hash: what a reader must leave exactly as it was."""
    return {str(p.relative_to(directory)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file() and p.name != ".deletion.lock"}


# -- releases --------------------------------------------------------------------------------------------------------

def test_a_release_names_purpose_workspaces_person_time_and_validity(root, three):
    made = release(root, "fall", "anderer")
    stored = json.loads((root / "research_releases" / f"{made.release_id}.json").read_text())
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    assert stored["purpose"] == "Vergleich der Positionen zum Kostendeckel"
    assert stored["workspaces"] == [ids["fall"], ids["anderer"]]
    assert (stored["person"], stored["created_by"], stored["revoked"]) == ("jutta", "jutta", None)
    assert stored["created_at"] and stored["valid_until"].startswith(FUTURE)
    [listed], invalid = ResearchReleases(root).list()
    assert listed == made and invalid == [] and listed.state(datetime.now(timezone.utc)) == "valid"


@pytest.mark.parametrize("change, message", [
    ({"workspaces": ["fall"]}, "at least two"), ({"workspaces": ["fall", "fall"]}, "at least two"),
    ({"workspaces": ["fall", "gibt-es-nicht"]}, "no such workspace"), ({"purpose": " "}, "purpose"),
    ({"purpose": "eine\nzweite Zeile"}, "purpose"), ({"valid_until": "2020-01-01"}, "future"),
    ({"valid_until": "bald"}, "valid until"), ({"valid_until": ""}, "valid until"), ({"actor": " "}, "who")])
def test_a_release_is_refused_unless_everything_it_must_name_is_there(root, three, change, message):
    values = {"workspaces": ["fall", "anderer"], "purpose": "Zweck", "valid_until": FUTURE, "actor": "jutta"} | change
    with pytest.raises(ReleaseError, match=message):
        ResearchReleases(root).create(values.pop("workspaces"), **values)
    assert ResearchReleases(root).list() == ([], [])


def test_a_workspace_without_a_protection_level_is_in_no_release(root, three):
    WorkspaceRegistry(root).create("ohne", actor="jutta", purpose="test")
    with pytest.raises(ReleaseError, match="no protection level"):
        release(root, "fall", "ohne")


def test_a_revocation_is_recorded_and_final(root, three):
    made = release(root, "fall", "anderer")
    with pytest.raises(ReleaseError, match="reason"):
        ResearchReleases(root).revoke(made.release_id, actor="jutta", reason=" ")
    revoked = ResearchReleases(root).revoke(made.release_id[:8], actor="kollegin", reason="Recherche beendet")
    assert revoked.revoked["by"] == "kollegin" and revoked.revoked["reason"] == "Recherche beendet"
    assert revoked.state(datetime.now(timezone.utc)) == "revoked"
    with pytest.raises(ReleaseError, match="already revoked"):
        ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="noch einmal")
    assert ResearchReleases(root).get(made.release_id).purpose == made.purpose  # nothing of it is deleted


# -- acceptance ------------------------------------------------------------------------------------------------------

def test_without_a_release_no_other_workspace_is_searched_counted_or_named(root, three):
    for report in (documents(root), claims(root), claims(root, "", topic="thema:kostendeckel")):
        assert labels(report) == ["workspace fall (" + context(root, "fall").scope.split(":")[1][:8] + ")"]
        assert len(report["results"]) == 1
        text = json.dumps(report, ensure_ascii=False)
        assert "anderer" not in text and "dritter" not in text and "Verband B" not in text
        assert [p["kind"] for p in report["parts"]] == ["own", "public"]
        assert sum(f["count"] for f in report["facets"]["scope"]) == 1
    assert research.topics(context(root, "fall"), EVERYTHING, person="jutta") == [
        {"identity": "thema:kostendeckel", "title": "Kostendeckel"}]


def test_with_a_release_confirmed_claims_on_one_topic_are_found_in_several_cases(root, three):
    release(root, "fall", "anderer")
    for report in (claims(root), claims(root, "", topic="thema:kostendeckel"),
                   claims(root, "Position", topic="thema:kostendeckel")):
        assert {(r["scope_label"], r["case"], r["text"]) for r in report["results"]} == {
            (context(root, "fall").label, "reform-fall", "Aussage aus fall: Position zum Kostendeckel."),
            ("anderer", "reform-anderer", "Aussage aus anderer: Position zum Kostendeckel.")}
        assert "dritter" not in json.dumps(report, ensure_ascii=False)  # the release does not name it
        for hit in report["results"]:
            assert hit["status"]["support"] == "confirmed" and hit["status"]["quote"] == "verified"
            [evidence] = hit["evidence"]
            assert evidence["quote"] in QUOTES.values() and evidence["title"]
            assert hit["topics"] == [{"identity": "thema:kostendeckel", "title": "Kostendeckel"}]
            assert hit["case_title"].startswith("Reform (")
        assert {f["value"]: f["count"] for f in report["facets"]["topic"]} == {"Kostendeckel": 2}
        assert len(report["facets"]["case"]) == 2 and len(report["facets"]["scope"]) == 2
    found = documents(root)
    assert {r["title"] for r in found["results"]} == {"Stellungnahme fall", "Stellungnahme anderer"}
    other = next(r for r in found["results"] if r["title"] == "Stellungnahme anderer")
    assert other["scope"] == "released" and other["retrieval_id"] is None  # no address of this Redaktion
    assert other["cases"] == [{"name": "reform-anderer", "title": "Reform (anderer)"}]
    assert "lehnt den" in other["passages"][0]["snippet"]


def test_only_usable_claims_are_found(root, three):
    release(root, "fall", "anderer")
    knowledge = store_of(root, "anderer")
    open_ = knowledge.add_claim("Noch nicht geprüfte Aussage zum Kostendeckel.", kind="einordnung",
                                rendering="interpretation", actor="jutta")
    rejected = filled_claim = knowledge.add_claim_with_quote(
        "Verworfene Aussage zum Kostendeckel.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
        sha256=three["anderer"]["statement"].sha256, quote=QUOTES["anderer"], case="reform-anderer")["claim"]
    knowledge.assess(rejected, decision="rejected", note="falsch", actor="jutta",
                     state=knowledge.status(rejected)["state"])
    knowledge.rebuild_claim_index()
    assert filled_claim and open_
    assert [r["text"] for r in claims(root)["results"] if r["scope"] == "released"] == [
        "Aussage aus anderer: Position zum Kostendeckel."]


@pytest.mark.parametrize("change", ["block", "refuse", "block the claim", "new decision"])
def test_a_source_blocked_afterwards_vanishes_from_hits_numbers_and_facets_without_rebuilding(
        root, three, monkeypatch, change):
    release(root, "fall", "anderer")
    built = context(root, "anderer").claim_index().meta()
    assert len(documents(root)["results"]) == 2 and len(claims(root)["results"]) == 2
    if change == "block":
        block(root, three["anderer"]["statement"], "anderer")
    elif change == "refuse":
        refuse(monkeypatch, three["anderer"]["statement"].retrieval_id)
    elif change == "block the claim":
        store_of(root, "anderer").block("claim", three["anderer"]["claim"], reason="privacy", actor="jutta")
    else:
        knowledge = store_of(root, "anderer")
        knowledge.assess(three["anderer"]["claim"], decision="rejected", note="doch nicht", actor="kollegin",
                         state=knowledge.status(three["anderer"]["claim"])["state"])
    if change in ("refuse", "new decision"):  # nothing was rebuilt: the index is the one built before
        assert context(root, "anderer").claim_index().meta() == built
    for report in (claims(root), claims(root, "", topic="thema:kostendeckel")):
        assert [r["scope"] for r in report["results"]] == ["own"]
        text = json.dumps(report["results"], ensure_ascii=False) + json.dumps(report["facets"], ensure_ascii=False)
        assert "anderer" not in text and "lehnt" not in text
        assert [f["count"] for f in report["facets"]["scope"]] == [1]
        assert next(p for p in report["parts"] if p["label"] == "anderer")["results"] == 0
    found = documents(root)
    if change in ("block", "refuse"):
        assert [r["title"] for r in found["results"]] == ["Stellungnahme fall"]
        assert "anderer" not in json.dumps(found["results"], ensure_ascii=False)
    else:
        assert len(found["results"]) == 2  # the document itself is still shown; only the claim is not usable


def test_a_revocation_and_an_expiry_hold_at_the_next_search(root, three):
    made = release(root, "fall", "anderer")
    assert len(claims(root)["results"]) == 2 and len(documents(root)["results"]) == 2
    later = datetime.now(timezone.utc) + timedelta(days=31)
    for report in (claims(root, now=later), documents(root, now=later)):  # expired
        assert len(report["results"]) == 1 and "anderer" not in json.dumps(report, ensure_ascii=False)
    ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="beendet")
    for report in (claims(root), documents(root), claims(root, "", topic="thema:kostendeckel")):
        assert len(report["results"]) == 1 and "anderer" not in json.dumps(report, ensure_ascii=False)


# -- who a release is for, and what it does not open -----------------------------------------------------------------

def test_a_release_is_for_one_person_and_the_workspaces_it_names(root, three):
    release(root, "fall", "anderer")
    assert len(claims(root, person="kollegin")["results"]) == 1          # not her release
    assert len(claims(root, workspace="dritter")["results"]) == 1        # not named: sees nothing of the others
    assert labels(claims(root, workspace="anderer")) == ["fall", context(root, "anderer").label]  # symmetric
    release(root, "fall", "dritter", person="kollegin")
    assert len(claims(root, person="kollegin")["results"]) == 2
    assert "anderer" not in json.dumps(claims(root, person="kollegin"), ensure_ascii=False)


def test_several_releases_add_up_and_a_workspace_is_searched_once(root, three):
    release(root, "fall", "anderer")
    release(root, "fall", "anderer", "dritter")
    report = claims(root)
    assert len(report["results"]) == 3
    other = next(p for p in report["parts"] if p["label"] == "anderer")
    assert other["results"] == 1 and len(other["releases"]) == 2


def test_a_release_file_that_does_not_hold_together_opens_nothing(root, three):
    made = release(root, "fall", "anderer")
    path = root / "research_releases" / f"{made.release_id}.json"
    original = path.read_text()
    for damage in (lambda d: d.update(valid_until="immer"), lambda d: d.update(release_id="0" * 32),
                   lambda d: d.update(workspaces=d["workspaces"][:1]), lambda d: d.update(format="x"),
                   lambda d: d.update(revoked="nein"), lambda d: d.pop("person")):
        data = json.loads(original)
        damage(data)
        path.write_text(json.dumps(data))
        assert len(claims(root)["results"]) == 1, data
        assert ResearchReleases(root).list() == ([], [path.name])
    path.write_text("{")
    assert len(claims(root)["results"]) == 1
    path.write_text(original)
    assert len(claims(root)["results"]) == 2


def test_a_workspace_that_lost_its_protection_level_or_is_gone_is_left_out(root, three):
    release(root, "fall", "anderer", "dritter")
    manifest = context(root, "anderer").directory / "workspace.json"
    data = json.loads(manifest.read_text())
    data.pop("protection")
    manifest.write_text(json.dumps(data))
    report = claims(root)
    assert sorted(p["label"] for p in report["parts"] if p["kind"] == "released") == ["dritter"]
    assert len(report["results"]) == 2 and "anderer" not in json.dumps(report, ensure_ascii=False)


def test_the_public_area_has_no_releases_and_searches_itself_only(root, three):
    release(root, "fall", "anderer")
    public = indexed(root, put(root, "Ein öffentliches Papier zum Kostendeckel.", "oeffentlich.txt", None), None)
    report = research.documents(context(root, None), EVERYTHING, "Kostendeckel", person="jutta")
    assert [r["title"] for r in report["results"]] == ["oeffentlich.txt"]
    assert [p["kind"] for p in report["parts"]] == ["own"]
    # a workspace finds the public original once, as the public area's
    found = documents(root)
    assert sorted((r["title"], r["scope"]) for r in found["results"]) == [
        ("Stellungnahme anderer", "released"), ("Stellungnahme fall", "own"), ("oeffentlich.txt", "public")]
    assert next(p for p in found["parts"] if p["kind"] == "public")["results"] == 1
    assert public.sha256


def test_what_this_workspace_blocked_is_no_result_from_another_scope_either(root, three):
    """The same bytes are stored in ``anderer``; this workspace blocked them. The strictest rule holds for what
    the view combines: neither the document nor a claim that rests on it is shown here."""
    release(root, "fall", "anderer")
    same = indexed(root, connector_original(root, "fall", name="papier-anderer", title="Stellungnahme anderer",
                                            text=TEXTS["anderer"]), "fall")
    assert same.sha256 == three["anderer"]["statement"].sha256
    block(root, same, "fall")
    assert [r["title"] for r in documents(root)["results"]] == ["Stellungnahme fall"]
    assert [r["scope"] for r in claims(root)["results"]] == ["own"]
    assert len(claims(root, workspace="anderer")["results"]) == 2  # there it is not blocked


# -- reading only ----------------------------------------------------------------------------------------------------

def test_the_view_stores_nothing_in_another_scope(root, three, monkeypatch):
    release(root, "fall", "anderer")
    other = context(root, "anderer").directory
    before, public_before = snapshot(other), snapshot(root / "originals") if (root / "originals").exists() else {}
    for _ in range(2):
        documents(root), claims(root), claims(root, "", topic="thema:kostendeckel")
        research.topics(context(root, "fall"), EVERYTHING, person="jutta")
    assert snapshot(other) == before
    # also when a permission was withdrawn there: its own store would record that, the view must not
    refuse(monkeypatch, three["anderer"]["statement"].retrieval_id)
    assert len(claims(root)["results"]) == 1 and len(documents(root)["results"]) == 1
    assert snapshot(other) == before
    assert not (root / "wissen.sqlite3").exists()  # no knowledge database appears in the public area
    assert public_before == (snapshot(root / "originals") if (root / "originals").exists() else {})


def test_a_read_only_knowledge_store_refuses_every_write_and_hides_what_it_cannot_record(root, three, monkeypatch):
    reader = KnowledgeStore(context(root, "anderer"), EVERYTHING, read_only=True)
    claim = three["anderer"]["claim"]
    assert reader.status(claim)["usable"] and reader.claim(claim)["text"]
    for write in (lambda: reader.add_claim("x", kind="einordnung", rendering="interpretation", actor="jutta"),
                  lambda: reader.block("claim", claim, reason="privacy", actor="jutta"),
                  lambda: reader.assess(claim, decision="rejected", note="x", actor="jutta", state=1),
                  lambda: reader.rebuild_claim_index(), lambda: reader.add_topic("neu", title="Neu", actor="jutta")):
        with pytest.raises(KnowledgeError):
            write()
    refuse(monkeypatch, three["anderer"]["statement"].retrieval_id)
    assert reader.claim(claim)["text"] is None and not reader.status(claim)["usable"]
    assert reader.usable_claims([claim]) == []
    with sqlite3.connect(reader.path) as db:  # nothing was recorded
        assert db.execute("SELECT count(*) FROM invalidations").fetchone() == (0,)
    missing = KnowledgeStore(context(root, None), EVERYTHING, read_only=True)
    with pytest.raises(KnowledgeError):
        missing.claims()
    assert not missing.path.exists()


def test_a_store_behind_its_schema_is_not_migrated_by_the_view(root, three):
    release(root, "fall", "anderer")
    cases = CaseStore(context(root, "anderer"))
    with sqlite3.connect(cases.path) as db:
        db.execute("PRAGMA user_version = 8")
    before = snapshot(context(root, "anderer").directory)
    for report in (claims(root), documents(root)):
        part = next(p for p in report["parts"] if p["label"] == "anderer")
        assert part["problem"] and part["results"] == 0 and len(report["results"]) == 1
    assert snapshot(context(root, "anderer").directory) == before
    with pytest.raises(sqlite_schema.Behind), sqlite_schema.reading_only():
        cases.list()
    assert cases.list()  # opened in its own scope, it is brought up to date as before
    assert len(claims(root)["results"]) == 2


def test_a_scope_whose_originals_cannot_be_read_now_contributes_nothing(root, three, monkeypatch):
    release(root, "fall", "anderer")
    real = OriginalStore.list

    def broken(self, **kwargs):
        if self.scope == context(root, "anderer").scope:
            raise StoreError("store_unavailable", "OperationalError")
        return real(self, **kwargs)
    monkeypatch.setattr(OriginalStore, "list", broken)
    found = documents(root)
    assert [r["scope"] for r in found["results"]] == ["own"]
    assert next(p for p in found["parts"] if p["label"] == "anderer")["problem"]
    assert [r["scope"] for r in claims(root)["results"]] == ["own"]  # its claim cannot be checked now


# -- the claim index -------------------------------------------------------------------------------------------------

def test_the_claim_index_is_derived_rebuilt_on_demand_and_says_what_it_is(root, three):
    index = context(root, "fall").claim_index()
    meta = index.meta()
    assert meta["scope"] == context(root, "fall").scope and meta["protection"] == "standard"
    assert meta["tool"] and meta["version"] == "1" and meta["claims"] == "1" and meta["built_at"]
    knowledge = store_of(root, "fall")
    assert knowledge.claim_index_state()["current"]
    new = knowledge.add_claim_with_quote("Zweite Aussage zum Standarddepot.", kind="quellenaussage",
                                         rendering="sinngemaess", actor="jutta",
                                         sha256=three["fall"]["statement"].sha256, quote=QUOTES["fall"])["claim"]
    knowledge.assess(new, decision="confirmed", note="ok", actor="jutta", state=knowledge.status(new)["state"])
    assert not knowledge.claim_index_state()["current"]
    # this scope's own index is brought up to date by its own search
    assert [r["number"] for r in claims(root, "Standarddepot")["results"]] == [new]
    assert knowledge.claim_index_state()["current"]
    index.clear()
    assert index.meta() is None and not index.path.exists()
    assert len(claims(root, "Standarddepot")["results"]) == 1 and index.meta()["claims"] == "2"


def test_another_scopes_index_is_used_as_it_is_and_reported_when_missing_or_behind(root, three):
    release(root, "fall", "anderer")
    knowledge = store_of(root, "anderer")
    new = knowledge.add_claim_with_quote("Neue Aussage zum Kostendeckel.", kind="quellenaussage",
                                         rendering="sinngemaess", actor="jutta",
                                         sha256=three["anderer"]["statement"].sha256, quote=QUOTES["anderer"])["claim"]
    knowledge.assess(new, decision="confirmed", note="ok", actor="jutta", state=knowledge.status(new)["state"])
    report = claims(root)
    part = next(p for p in report["parts"] if p["label"] == "anderer")
    assert part["results"] == 1 and "nicht aktuell" in part["notes"][0]  # the new claim is not in the index yet
    context(root, "anderer").claim_index().clear()
    report = claims(root)
    part = next(p for p in report["parts"] if p["label"] == "anderer")
    assert part["results"] == 0 and "kein Aussagenindex" in part["notes"][0]
    assert not context(root, "anderer").claim_index().path.exists()  # and it is not built from here
    assert len(claims(root, "", topic="thema:kostendeckel")["results"]) == 2  # a topic needs no index
    knowledge.rebuild_claim_index()
    assert len(claims(root)["results"]) == 3


def test_a_block_or_deletion_removes_the_claim_index(root, three):
    index = context(root, "fall").claim_index()
    assert index.search('"kostendeckel"', 10) == [three["fall"]["claim"]]
    store_of(root, "fall").block("claim", three["fall"]["claim"], reason="privacy", actor="jutta", delete=True)
    assert not index.path.exists()
    assert claims(root)["results"] == [] and index.meta()["claims"] == "0"
    assert "Kostendeckel" not in index.path.read_bytes().decode("latin-1")


def test_creating_a_release_builds_the_claim_indexes_of_its_workspaces(root, three):
    for name in ("fall", "anderer"):
        context(root, name).claim_index().clear()
    made = release(root, "fall", "anderer")
    built = release_admin.build_indexes(context(root, "fall"), made, EVERYTHING)
    assert sorted(built.values()) == [1, 1] and len(claims(root)["results"]) == 2
    assert context(root, "dritter").claim_index().meta()["built_at"]  # untouched: not named


# -- queries ---------------------------------------------------------------------------------------------------------

def test_a_query_that_cannot_be_searched_is_an_error_of_the_request(root, three):
    for call in (lambda: documents(root, ""), lambda: documents(root, "?!"), lambda: claims(root, ""),
                 lambda: claims(root, '"')):
        with pytest.raises(QueryError):
            call()


def test_excerpts_need_the_permission_to_pass_them_on(root, three):
    reading = OperatorAuthority("jutta", "open-source-research", frozenset(
        {Operation.READ, Operation.PROCESS, Operation.PERSIST}), "test")
    with pytest.raises(StoreError):
        research.documents(context(root, "fall"), reading, "Kostendeckel", person="jutta")
    with pytest.raises(StoreError):
        research.claims(context(root, "fall"), reading, "Kostendeckel", person="jutta")


# -- command line ----------------------------------------------------------------------------------------------------

def cli(root, *arguments, actor="jutta", workspace="fall"):
    return knowledge_cli.main([*arguments, "--actor", actor, "--store", str(root), "--workspace", workspace])


def test_the_command_line_creates_lists_and_revokes_a_release_and_searches(root, three, capsys):
    assert cli(root, "research", "claims", "Kostendeckel") == 0
    assert "anderer" not in capsys.readouterr().out
    assert cli(root, "research", "release", "--workspaces", "fall", "--purpose", "x", "--valid-until", FUTURE) == 2
    assert cli(root, "research", "release", "--workspaces", "fall,anderer", "--purpose", "Vergleich",
               "--valid-until", FUTURE) == 0
    assert "nichts wird kopiert" in capsys.readouterr().out
    [made], _ = ResearchReleases(root).list()
    assert cli(root, "research", "releases") == 0
    listed = capsys.readouterr().out
    assert made.release_id[:12] in listed and "gültig" in listed and "fall, anderer" in listed
    assert cli(root, "research", "claims", "--topic", "kostendeckel") == 0
    out = capsys.readouterr().out
    assert "anderer, Fall reform-anderer" in out and "Beleg: " in out and "durchsucht: anderer (1 Treffer)" in out
    assert cli(root, "research", "documents", "Kostendeckel") == 0
    assert "anderer: Stellungnahme anderer" in capsys.readouterr().out
    assert cli(root, "research", "documents", "Kostendeckel", "--json") == 0
    assert len(json.loads(capsys.readouterr().out)["results"]) == 2
    assert cli(root, "research", "revoke", made.release_id[:8], "--reason", "beendet") == 0
    capsys.readouterr()
    assert cli(root, "research", "claims", "Kostendeckel") == 0
    assert "anderer" not in capsys.readouterr().out
    assert cli(root, "research", "releases") == 0
    assert "widerrufen" in capsys.readouterr().out
    assert cli(root, "research", "claims", "?!") == 2 and cli(root, "research", "claims") == 2
    assert cli(root, "claim-index") == 0
    assert "1 verwendbare Aussagen" in capsys.readouterr().out


# -- Redaktion -------------------------------------------------------------------------------------------------------

from test_redaktion import TOKEN, client, post  # noqa: E402
from test_redaktion_library import shown  # noqa: E402
from open_intelligence.redaktion import research as research_pages  # noqa: E402
from open_intelligence.redaktion.app import Config, create_app  # noqa: E402

ADMIN = "/recherche/freigaben"


def managing(root, workspace="fall"):
    """A Redaktion the operator started to manage releases as well (``--manage-releases``)."""
    return client(root, workspace, app=create_app(Config(str(root), workspace, "jutta", TOKEN,
                                                         manage_releases=True)))


def test_the_research_page_searches_only_this_workspace_until_a_release_is_created_in_the_browser(root, three):
    c = managing(root)
    page = c.get("/recherche?q=Kostendeckel&was=aussagen").text
    assert "Aussage aus fall" in page and "Aussage aus anderer" not in page and "1 Treffer" in shown(page)
    admin = c.get(ADMIN).text
    assert "Für diesen Arbeitsbereich gibt es keine Recherchefreigabe" in shown(admin)
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    # creating needs a workspace, a purpose and a date
    for fields in ({"zweck": "Vergleich", "gueltig_bis": FUTURE},
                   {"bereich": ids["anderer"], "zweck": " ", "gueltig_bis": FUTURE},
                   {"bereich": ids["anderer"], "zweck": "Vergleich", "gueltig_bis": "2020-01-01"},
                   {"bereich": "0" * 32, "zweck": "Vergleich", "gueltig_bis": FUTURE}):
        assert post(c, "/recherche/freigabe", admin, **fields).status_code == 400
    assert ResearchReleases(root).list() == ([], [])
    made = post(c, "/recherche/freigabe", admin, bereich=ids["anderer"], zweck="Vergleich der <b>Positionen</b>",
                gueltig_bis=FUTURE)
    assert made.status_code == 303 and made.headers["location"].startswith(ADMIN)
    [release_], _ = ResearchReleases(root).list()
    assert release_.workspaces == (ids["fall"], ids["anderer"]) and release_.person == "jutta"
    page = c.get("/recherche?q=Kostendeckel&was=aussagen").text
    text = shown(page)
    assert "Aussage aus anderer" in text and "2 Treffer" in text and "Fall Reform (anderer)" in text
    assert "lehnt den Kostendeckel" in text and "Thema Kostendeckel" in text and "Prüfung: bestätigt" in text
    assert "Vergleich der <b>Positionen</b>" not in page and "gültig bis" in text  # escaped
    # a hit of this workspace has an address here, a hit of another workspace has none
    assert f'href="/aussage/{three["fall"]["claim"]}"' in page
    assert page.count('href="/aussage/') == 1
    found = c.get("/recherche?q=Kostendeckel").text
    assert "Stellungnahme anderer" in found and f'/quelle/{three["anderer"]["statement"].retrieval_id}' not in found
    assert f'href="/quelle/{three["fall"]["statement"].retrieval_id}"' in found
    assert "dritter" not in found
    by_topic = shown(c.get("/recherche?was=aussagen&thema=thema:kostendeckel").text)
    assert "2 Treffer" in by_topic and "Themen: Kostendeckel (2)" in by_topic
    # revoking needs a reason and holds at once
    admin = c.get(ADMIN).text
    assert post(c, f"/recherche/freigabe/{release_.release_id}/widerrufen", admin, grund=" ").status_code == 400
    assert post(c, f"/recherche/freigabe/{release_.release_id}/widerrufen", admin, grund="beendet").status_code == 303
    page = c.get("/recherche?q=Kostendeckel&was=aussagen").text
    assert "Aussage aus anderer" not in page and "1 Treffer" in shown(page) and "anderer" not in page
    admin = c.get(ADMIN).text
    assert "widerrufen am" in shown(admin) and "beendet" in admin


def test_the_research_view_names_no_workspace_that_no_valid_release_for_this_person_names(root, three):
    """Other workspaces exist, and releases that do not hold for this view: one revoked, one expired, one for
    another person, one between two other workspaces. The view (page, search, numbers, facets, topic list) says
    nothing about any of them, in a Redaktion that manages releases as in one that does not."""
    WorkspaceRegistry(root).create("geheimprojekt", actor="jutta", purpose="test", protection="standard")
    revoked = release(root, "fall", "anderer")
    ResearchReleases(root).revoke(revoked.release_id, actor="jutta", reason="Widerrufsgrund-X")
    release(root, "fall", "dritter", person="kollegin")
    release(root, "anderer", "dritter")
    expired = release(root, "fall", "geheimprojekt")
    path = root / "research_releases" / f"{expired.release_id}.json"
    data = json.loads(path.read_text())
    data["valid_until"] = "2020-01-01T00:00:00+00:00"
    path.write_text(json.dumps(data))
    for c in (client(root), managing(root)):
        for address in ("/recherche", "/recherche?q=Kostendeckel", "/recherche?q=Kostendeckel&was=aussagen",
                        "/recherche?was=aussagen&thema=thema:kostendeckel"):
            page = c.get(address).text
            for word in ("anderer", "dritter", "geheimprojekt", "kollegin", "Widerrufsgrund-X", revoked.purpose,
                         revoked.release_id[:8]):
                assert word not in page, (address, word)
            assert 'name="bereich"' not in page
        assert "keine Recherchefreigabe" in shown(c.get("/recherche").text)
    # with a valid release for this person: exactly the workspace it names
    release(root, "fall", "dritter")
    page = client(root).get("/recherche?q=Kostendeckel&was=aussagen").text
    assert "dritter" in page and "Aussage aus dritter" in page
    for word in ("anderer", "geheimprojekt", "kollegin", "Widerrufsgrund-X"):
        assert word not in page, word


def test_releases_are_managed_only_in_a_redaktion_started_for_it(root, three):
    made = release(root, "fall", "anderer")
    ids = {w.label: w.workspace_id for w in WorkspaceRegistry(root).list()[0]}
    c = client(root)  # an ordinary Redaktion: no list of workspaces, no list of releases, no change
    page = c.get(ADMIN)
    assert page.status_code == 403 and "dritter" not in page.text and "anderer" not in page.text
    assert ADMIN not in c.get("/recherche").text and "--manage-releases" in c.get("/recherche").text
    token = c.get("/themen").text
    assert post(c, "/recherche/freigabe", token, bereich=ids["dritter"], zweck="x",
                gueltig_bis=FUTURE).status_code == 403
    assert post(c, f"/recherche/freigabe/{made.release_id}/widerrufen", token, grund="x").status_code == 403
    assert len(ResearchReleases(root).list()[0]) == 1 and ResearchReleases(root).get(made.release_id).revoked is None
    c = managing(root)  # the management names the possible targets and every release of this workspace
    admin = c.get(ADMIN).text
    assert c.get(ADMIN).status_code == 200 and f'value="{ids["dritter"]}"' in admin and "anderer" in admin
    assert ADMIN in c.get("/recherche").text and "keine Anmeldung" in shown(admin)


def test_the_research_page_refuses_what_it_cannot_search(root, three):
    c = client(root)
    for address in ("/recherche?q=%3F%21", "/recherche?q=x&was=alles", "/recherche?q=x&art=semantisch",
                    "/recherche?q=x&art=unbekannt"):
        assert c.get(address).status_code == 400, address
    assert c.get("/recherche").status_code == 200 and c.get("/recherche?was=aussagen").status_code == 200
    assert "Recherche" in shown(c.get("/").text)  # in the navigation


def test_the_forms_of_the_management_need_the_session_and_its_token(root, three):
    made = release(root, "fall", "anderer")
    assert client(root, login=False).get("/recherche").status_code in (303, 401, 403)
    c = managing(root)
    for address, fields in (("/recherche/freigabe", {"zweck": "x", "gueltig_bis": FUTURE}),
                            (f"/recherche/freigabe/{made.release_id}/widerrufen", {"grund": "x"})):
        assert c.post(address, data={**fields, "csrf": "falsch"}).status_code in (400, 403)
    assert ResearchReleases(root).get(made.release_id).revoked is None


def test_a_release_is_shown_and_revoked_only_from_a_workspace_it_names(root, three):
    made = release(root, "anderer", "dritter")
    c = managing(root)
    admin = c.get(ADMIN).text
    assert made.purpose not in admin  # not a release of this workspace: not listed here either
    assert post(c, f"/recherche/freigabe/{made.release_id}/widerrufen", admin, grund="x").status_code == 400
    assert ResearchReleases(root).get(made.release_id).revoked is None


def test_the_public_area_has_a_research_page_without_releases(root, three):
    c = managing(root, None)
    assert c.get("/recherche").status_code == 200 and "Recherchefreigabe" not in c.get("/recherche").text
    admin = c.get(ADMIN).text
    assert 'name="bereich"' not in admin and "anderer" not in admin
    assert post(c, "/recherche/freigabe", c.get("/themen").text, zweck="x", gueltig_bis=FUTURE).status_code == 400


def test_semantic_search_is_offered_only_with_a_local_model(root, three, monkeypatch):
    from test_embeddings import FakeEncoder
    c = client(root)
    assert 'name="art"' not in c.get("/recherche").text
    release(root, "fall", "anderer")
    monkeypatch.setattr(research_pages, "ENCODER", lambda directory: FakeEncoder())
    for name in ("fall", "anderer"):
        documents_service.embed(context(root, name), authority=EVERYTHING, encoder=FakeEncoder())
    c = client(root)
    assert 'name="art"' in c.get("/recherche").text
    for mode in ("semantisch", "hybrid"):
        page = shown(c.get(f"/recherche?q=Kostendeckel+Standarddepot&art={mode}").text)
        assert "Stellungnahme fall" in page and "Stellungnahme anderer" in page, mode


# -- review of 6c9ba63 -----------------------------------------------------------------------------------------------
# 1. document hits keep the partition they were found in

from open_intelligence.acquisition.common import public_restrictions  # noqa: E402
from open_intelligence.data.original_store import OriginalRecord  # noqa: E402

BOTH = "Dasselbe Gutachten zum Kostendeckel liegt im Arbeitsbereich und im öffentlichen Bereich."


def same_bytes(root, *, index=("fall", None)):
    """Identical bytes stored in workspace ``fall`` (titled „Privater Titel“) and in the public area (titled
    „Öffentlicher Titel“), each indexed only where ``index`` says."""
    copies = {}
    for workspace, title, provider in (("fall", "Privater Titel", "bundestag-anhoerung"),
                                       (None, "Öffentlicher Titel", "sec")):
        record = OriginalRecord(BOTH.encode(), provider, "document", "gutachten", "https://example.test/g",
                                "https://example.test/g", "2026-11-20T10:00:00+00:00", "text/plain", 200,
                                {"title": title})
        copies[workspace] = context(root, workspace).originals().put(
            record, restrictions=public_restrictions(), authority=EVERYTHING).retrieval
        if workspace in index:
            indexed(root, copies[workspace], workspace)
    assert copies["fall"].sha256 == copies[None].sha256
    return copies


def refuse_operation(monkeypatch, retrieval_id, operation):
    """The current source rules no longer permit ``operation`` for this retrieval (everything else stays)."""
    real = OriginalStore.check

    def check(self, retrieval, asked, **kwargs):
        if retrieval.retrieval_id == retrieval_id and asked == operation:
            raise StoreError("restricted", "not permitted any more")
        return real(self, retrieval, asked, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", check)


def gutachten_hits(root):
    return sorted((r["scope"], r["title"], r["retrieval_id"]) for r in documents(root, "Gutachten")["results"])


def test_a_hit_is_shown_as_the_copy_of_the_partition_it_was_found_in(root, three):
    copies = same_bytes(root)
    assert gutachten_hits(root) == [("own", "Privater Titel", copies["fall"].retrieval_id),
                                    ("public", "Öffentlicher Titel", copies[None].retrieval_id)]
    report = documents(root, "Gutachten")
    assert next(p for p in report["parts"] if p["kind"] == "public")["results"] == 1
    assert next(p for p in report["parts"] if p["kind"] == "own")["results"] == 1


@pytest.mark.parametrize("index", [("fall",), (None,)])
def test_a_copy_that_is_not_indexed_lends_nothing_to_the_hit_of_the_other_partition(root, three, index):
    copies = same_bytes(root, index=index)
    found = "fall" if index == ("fall",) else None
    assert gutachten_hits(root) == [("own" if found else "public",
                                     "Privater Titel" if found else "Öffentlicher Titel",
                                     copies[found].retrieval_id)]


@pytest.mark.parametrize("refused", ["fall", None])
def test_a_copy_that_may_not_be_read_is_no_hit_and_names_nothing_of_the_other(root, three, monkeypatch, refused):
    copies = same_bytes(root)
    refuse(monkeypatch, copies[refused].retrieval_id)
    shown_ = None if refused == "fall" else "fall"
    assert gutachten_hits(root) == [("public" if refused == "fall" else "own",
                                     "Öffentlicher Titel" if refused == "fall" else "Privater Titel",
                                     copies[shown_].retrieval_id)]
    text = json.dumps(documents(root, "Gutachten"), ensure_ascii=False)
    assert ("Privater Titel" if refused == "fall" else "Öffentlicher Titel") not in text
    assert copies[refused].retrieval_id not in text


@pytest.mark.parametrize("gated", ["fall", None])
def test_a_passage_of_a_partition_that_fails_the_library_gate_is_not_shown_through_the_other(
        root, three, monkeypatch, gated):
    """Only the copy of one partition is indexed, and exactly that copy fails the library's gate (it may be read
    and quoted, but not processed): the copy of the other partition passes but has no passage. Nothing is a hit:
    a passage is never shown on the strength of another partition's copy."""
    copies = same_bytes(root, index=(gated,))
    refuse_operation(monkeypatch, copies[gated].retrieval_id, Operation.PROCESS)
    report = documents(root, "Gutachten")
    assert report["results"] == [] and all(p["results"] == 0 for p in report["parts"])
    assert "Titel" not in json.dumps(report, ensure_ascii=False)


def test_a_released_workspace_contributes_only_its_own_partition(root, three):
    """The public area is searched once, from the scope the view is opened in."""
    release(root, "fall", "anderer")
    copies = same_bytes(root, index=(None,))
    hits = gutachten_hits(root)
    assert hits == [("public", "Öffentlicher Titel", copies[None].retrieval_id)]


# 3. a failing index build leaves no release

from open_intelligence.knowledge import release_admin  # noqa: E402


def test_a_release_whose_indexes_cannot_be_built_is_not_created_and_can_be_tried_again(root, three, monkeypatch):
    for name in ("fall", "anderer"):
        context(root, name).claim_index().clear()
    real, calls = KnowledgeStore.rebuild_claim_index, []

    def failing(self):
        calls.append(self.ctx.label)
        if len(calls) == 2:
            raise sqlite3.OperationalError("disk I/O error")
        return real(self)
    monkeypatch.setattr(KnowledgeStore, "rebuild_claim_index", failing)
    arguments = dict(purpose="Vergleich", valid_until=FUTURE, actor="jutta")
    with pytest.raises(sqlite3.OperationalError):
        release_admin.create(context(root, "fall"), EVERYTHING, ["fall", "anderer"], **arguments)
    assert len(calls) == 2 and ResearchReleases(root).list() == ([], [])
    assert not (root / "research_releases").exists() or list((root / "research_releases").glob("*.json")) == []
    assert len(claims(root)["results"]) == 1  # nothing of the other workspace
    assert cli(root, "research", "release", "--workspaces", "fall,anderer", "--purpose", "x", "--valid-until",
               FUTURE) == 0  # the third and fourth call succeed
    assert len(ResearchReleases(root).list()[0]) == 1 and len(claims(root)["results"]) == 2


def test_a_release_that_would_be_refused_builds_no_index(root, three, monkeypatch):
    calls = []
    monkeypatch.setattr(KnowledgeStore, "rebuild_claim_index", lambda self: calls.append(1))
    with pytest.raises(ReleaseError):
        release_admin.create(context(root, "fall"), EVERYTHING, ["fall", "anderer"], purpose=" ",
                             valid_until=FUTURE, actor="jutta")
    assert calls == []


# 4. the fingerprint of the claim index

@pytest.mark.parametrize("change", [
    "UPDATE claims SET text = text || ' (geändert)' WHERE id = 1",
    "UPDATE assessments SET decision = 'rejected'",
    "UPDATE evidence SET quote_status = 'not_found'",
    "UPDATE evidence SET direction = 'context'",
    "UPDATE invalidations SET cause = 'withdrawn'",
    "UPDATE claims SET supersedes = NULL, kind = 'hypothese' WHERE id = 1",
])
def test_the_index_is_behind_after_a_change_of_an_existing_row(root, three, change):
    """Not only new rows: a changed row (the same number of rows, the same newest id) makes the index behind."""
    knowledge = store_of(root, "anderer")
    assert knowledge.claim_index_state()["current"]
    with sqlite3.connect(knowledge.path) as db:
        db.execute("INSERT INTO invalidations (evidence, cause, detail, at, actor) SELECT 1, 'changed', '', '', '' "
                   "WHERE NOT EXISTS (SELECT 1 FROM invalidations)") if "invalidations" in change else None
    if "invalidations" in change:
        knowledge.rebuild_claim_index()
        assert knowledge.claim_index_state()["current"]
    with sqlite3.connect(knowledge.path) as db:
        assert db.execute(change).rowcount >= 1
    assert not knowledge.claim_index_state()["current"]


def test_reading_and_rebuilding_leave_the_index_current(root, three, monkeypatch):
    """The fingerprint is taken from the state the index was built from: what the build itself records (a
    withdrawn permission) does not make the fresh index look behind."""
    knowledge = store_of(root, "anderer")
    refuse(monkeypatch, three["anderer"]["statement"].retrieval_id)
    assert knowledge.rebuild_claim_index()["claims"] == "0"
    assert knowledge.claim_index_state()["current"]
    knowledge.claims(), knowledge.status(three["anderer"]["claim"])
    assert store_of(root, "anderer").claim_index_state()["current"]


def test_what_changes_outside_the_database_does_not_show_in_the_fingerprint(root, three, monkeypatch):
    """The remaining limit, on purpose: a source's rules are not in the knowledge database. A claim that was not
    usable when the index was built and is usable again without any change there is found by its topic at once,
    by words only after the index is built again; a claim that stopped being usable is never shown."""
    release(root, "fall", "anderer")
    with monkeypatch.context() as patch:
        refuse_operation(patch, three["anderer"]["statement"].retrieval_id, Operation.READ)
        reader = KnowledgeStore(context(root, "anderer"), EVERYTHING, read_only=True)
        assert reader.usable_claims() == []
        context(root, "anderer").claim_index().rebuild([], fingerprint=reader.claim_fingerprint(),
                                                       protection="standard")
    state = store_of(root, "anderer").claim_index_state()
    assert state["current"] and state["meta"]["claims"] == "0"  # the index does not know that it is behind
    assert [r["scope"] for r in claims(root)["results"]] == ["own"]
    assert len(claims(root, "", topic="thema:kostendeckel")["results"]) == 2
    store_of(root, "anderer").rebuild_claim_index()
    assert len(claims(root)["results"]) == 2


# -- review of b4262e9 -----------------------------------------------------------------------------------------------
# 1. a release is checked again before anything of a search is given out

from open_intelligence.data.releases import Release  # noqa: E402
from open_intelligence.knowledge import library  # noqa: E402
from open_intelligence.knowledge.claim_index import ClaimIndex  # noqa: E402

SEARCHES = {
    "documents": (lambda root: documents(root), library, "search_partitions"),
    "claims": (lambda root: claims(root), KnowledgeStore, "usable_claims"),
    "claims of a topic": (lambda root: claims(root, "", topic="thema:kostendeckel"), KnowledgeStore, "usable_claims"),
}


def during(monkeypatch, target, name, act):
    """Run ``act`` once, at the end of the first call of ``target.name`` that reads the workspace ``anderer``:
    while a search is under way, after it read that workspace."""
    real, done = getattr(target, name), []

    def wrapped(*args, **kwargs):
        result = real(*args, **kwargs)
        store = args[0]
        if not done and "anderer" in store.ctx.label:
            done.append(True)
            act()
        return result
    monkeypatch.setattr(target, name, wrapped)
    return done


@pytest.mark.parametrize("search", list(SEARCHES))
@pytest.mark.parametrize("change", ["revoked", "damaged", "protection lost"])
def test_a_release_that_ends_while_a_search_runs_gives_nothing_of_that_search(root, three, monkeypatch,
                                                                               search, change):
    made = release(root, "fall", "anderer")
    run, target, name = SEARCHES[search]
    assert len(run(root)["results"]) == 2
    path = root / "research_releases" / f"{made.release_id}.json"

    def end():
        if change == "revoked":
            ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="sofort")
        elif change == "damaged":
            path.write_text("{")
        else:
            manifest = context(root, "anderer").directory / "workspace.json"
            data = json.loads(manifest.read_text())
            data.pop("protection")
            manifest.write_text(json.dumps(data))
    done = during(monkeypatch, target, name, end)
    report = run(root)
    assert done == [True]  # the other workspace had been read when the release ended
    assert [r["scope"] for r in report["results"]] == ["own"]
    text = json.dumps(report, ensure_ascii=False)
    assert "anderer" not in text and "lehnt" not in text
    assert [p["kind"] for p in report["parts"]] == ["own", "public"]
    assert sum(f["count"] for f in report["facets"]["scope"]) == 1


def test_a_workspace_still_named_by_another_valid_release_stays(root, three, monkeypatch):
    first = release(root, "fall", "anderer")
    release(root, "fall", "anderer", "dritter")
    done = during(monkeypatch, KnowledgeStore, "usable_claims",
                  lambda: ResearchReleases(root).revoke(first.release_id, actor="jutta", reason="sofort"))
    report = claims(root)
    assert done == [True] and len(report["results"]) == 3
    other = next(p for p in report["parts"] if p["label"] == "anderer")
    assert [r["release_id"] for r in other["releases"]] != [first.release_id] and len(other["releases"]) == 1


def test_the_topic_list_names_nothing_of_a_release_that_ended_meanwhile(root, three, monkeypatch):
    made = release(root, "fall", "anderer")
    knowledge = store_of(root, "anderer")
    only = knowledge.add_topic("nur-dort", title="Nur dort", actor="jutta")
    knowledge.assign(only, "claim", str(three["anderer"]["claim"]), actor="jutta")
    listed = lambda: [t["identity"] for t in research.topics(context(root, "fall"), EVERYTHING, person="jutta")]  # noqa: E731
    assert listed() == ["thema:kostendeckel", "thema:nur-dort"]
    done = during(monkeypatch, KnowledgeStore, "usable_claims",
                  lambda: ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="sofort"))
    assert listed() == ["thema:kostendeckel"] and done == [True]


# 3. the topics of the view are those with a usable claim

def test_a_topic_without_a_usable_claim_is_not_in_the_topic_list(root, three, monkeypatch):
    release(root, "fall", "anderer")
    listed = lambda: [t["identity"] for t in research.topics(context(root, "fall"), EVERYTHING, person="jutta")]  # noqa: E731
    knowledge, own = store_of(root, "anderer"), store_of(root, "fall")
    secret = knowledge.add_topic("vertrauliches-vorhaben", title="Vertrauliches Vorhaben", actor="jutta")
    assert listed() == ["thema:kostendeckel"]  # a topic without any claim
    unchecked = knowledge.add_claim("Noch ungeprüft.", kind="einordnung", rendering="interpretation", actor="jutta")
    knowledge.assign(secret, "claim", str(unchecked), actor="jutta")
    own.assign(own.add_topic("leer", title="Leeres Thema", actor="jutta"), "original",
               three["fall"]["statement"].sha256, actor="jutta")
    assert listed() == ["thema:kostendeckel"]  # only an unchecked claim; in this workspace only a document
    knowledge.assign(secret, "claim", str(three["anderer"]["claim"]), actor="jutta")
    assert listed() == ["thema:kostendeckel", "thema:vertrauliches-vorhaben"]
    # the claim stops being usable: blocked, or its source's permission withdrawn (nothing is recorded there)
    refuse(monkeypatch, three["anderer"]["statement"].retrieval_id)
    assert listed() == ["thema:kostendeckel"]
    page = json.dumps(claims(root, "", topic="thema:vertrauliches-vorhaben"), ensure_ascii=False)
    assert "Vertrauliches Vorhaben" not in page


# 2. the claim index and writes during its build

def test_a_write_between_the_last_check_and_the_stored_index_marks_the_index_as_behind(root, three, monkeypatch):
    """The fingerprint and the claims are read from one state (read again until it stands still). A write after
    that, before the index is stored, cannot be excluded across two files: it is found right after storing, the
    index is marked as behind in itself, and every search compares again anyway."""
    knowledge = store_of(root, "fall")
    real, written = ClaimIndex.rebuild, []

    def write_meanwhile(self, rows, **meta):
        if written:
            return real(self, rows, **meta)
        written.append(True)
        other = store_of(root, "fall")
        new = other.add_claim_with_quote("Inzwischen bestätigte Aussage zum Standarddepot.", kind="quellenaussage",
                                         rendering="sinngemaess", actor="jutta",
                                         sha256=three["fall"]["statement"].sha256, quote=QUOTES["fall"])["claim"]
        other.assess(new, decision="confirmed", note="ok", actor="jutta", state=other.status(new)["state"])
        return real(self, rows, **meta)
    monkeypatch.setattr(ClaimIndex, "rebuild", write_meanwhile)
    meta = knowledge.rebuild_claim_index()
    monkeypatch.setattr(ClaimIndex, "rebuild", real)
    assert meta["claims"] == "1" and meta["fingerprint"] == ""          # says of itself that it is behind
    assert context(root, "fall").claim_index().meta()["fingerprint"] == ""
    assert not knowledge.claim_index_state()["current"]
    assert len(claims(root, "Standarddepot")["results"]) == 1           # the next search builds it again
    assert knowledge.claim_index_state()["current"] and context(root, "fall").claim_index().meta()["claims"] == "2"


def test_a_write_while_the_usable_claims_are_read_is_not_missed(root, three, monkeypatch):
    knowledge = store_of(root, "fall")
    real, calls = KnowledgeStore.usable_claims, []

    def write_meanwhile(self, ids=None):
        found = real(self, ids)
        if not calls:
            calls.append(True)
            other = store_of(root, "fall")
            new = other.add_claim_with_quote("Währenddessen bestätigt: Standarddepot.", kind="quellenaussage",
                                             rendering="sinngemaess", actor="jutta",
                                             sha256=three["fall"]["statement"].sha256, quote=QUOTES["fall"])["claim"]
            other.assess(new, decision="confirmed", note="ok", actor="jutta", state=other.status(new)["state"])
        return found
    monkeypatch.setattr(KnowledgeStore, "usable_claims", write_meanwhile)
    meta = knowledge.rebuild_claim_index()
    assert meta["claims"] == "2" and meta["fingerprint"] and knowledge.claim_index_state()["current"]


# 4. a release is validated in full when it is read and when it is stored

def stored_release(root, made, **changes):
    path = root / "research_releases" / f"{made.release_id}.json"
    data = json.loads(path.read_text())
    data.update(changes)
    path.write_text(json.dumps(data))
    return path


@pytest.mark.parametrize("changes", [
    {"revoked": {"at": "irgendwann", "by": "jutta", "reason": "x"}},
    {"revoked": {"at": "2026-01-01T00:00:00", "by": "jutta", "reason": "x"}},           # no time zone
    {"revoked": {"at": "2000-01-01T00:00:00+00:00", "by": "jutta", "reason": "x"}},     # before it was created
    {"revoked": {"at": "2999-01-01T00:00:00+00:00", "by": "jutta", "reason": "x"}},     # in the future
    {"revoked": {"at": "2026-11-27T00:00:00+00:00", "by": " ", "reason": "x"}},
    {"revoked": {"at": "2026-11-27T00:00:00+00:00", "by": "jutta", "reason": ""}},
    {"revoked": {"at": "2026-11-27T00:00:00+00:00", "by": "jutta", "reason": "x", "undone": True}},
    {"revoked": {}}, {"revoked": False},
    {"valid_until": "2000-01-01T00:00:00+00:00"},                                       # before it was created
    {"created_at": "2999-01-01T00:00:00+00:00", "valid_until": "2999-06-01T00:00:00+00:00"},  # created in the future
    {"purpose": "zwei\nZeilen"}, {"purpose": "x" * 501}, {"person": "ju\ttta"}, {"created_by": 7},
    {"workspaces": "fall,anderer"}, {"extra": "feld"},
])
def test_a_stored_release_that_does_not_hold_together_in_time_or_content_is_no_release(root, three, changes):
    made = release(root, "fall", "anderer")
    if "revoked" in changes and isinstance(changes["revoked"], dict) and changes["revoked"].get("at", "").startswith(
            "2026-11-27"):
        changes = {"revoked": {**changes["revoked"], "at": made.created_at}}
    path = stored_release(root, made, **changes)
    assert ResearchReleases(root).list() == ([], [path.name])
    assert len(claims(root)["results"]) == 1
    with pytest.raises(ReleaseError):
        ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="x")


def test_a_release_is_validated_again_when_it_is_stored(root, three):
    releases = ResearchReleases(root)
    good = releases.checked(["fall", "anderer"], purpose="Zweck", valid_until=FUTURE, actor="jutta")
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    for change in ({"workspaces": good.workspaces[:1]}, {"workspaces": (good.workspaces[0], "0" * 32)},
                   {"workspaces": (good.workspaces[0], "..")}, {"purpose": " "}, {"purpose": "a\nb"},
                   {"valid_until": past}, {"valid_until": "bald"}, {"person": ""}, {"release_id": "../../x"},
                   {"revoked": {"at": good.created_at, "by": "jutta", "reason": "x"}},
                   {"created_at": "2999-01-01T00:00:00+00:00"}):
        with pytest.raises(ReleaseError):
            releases.save(Release(**{**good.__dict__, **change}))
    WorkspaceRegistry(root).create("ohne", actor="jutta", purpose="test")
    ohne = next(w.workspace_id for w in WorkspaceRegistry(root).list()[0] if w.label == "ohne")
    with pytest.raises(ReleaseError, match="protection"):
        releases.save(Release(**{**good.__dict__, "workspaces": (good.workspaces[0], ohne)}))
    assert releases.list() == ([], []) and list((root / "research_releases").glob("*.json")) == [] \
        if (root / "research_releases").exists() else True
    assert releases.save(good) == good and releases.get(good.release_id) == good
    with pytest.raises(ReleaseError, match="exists"):
        releases.save(good)


# -- review of bb8c610: the whole answer of the page rests on one last reading of the releases ----------------------

PAGES = ["/recherche?q=Kostendeckel&was=aussagen", "/recherche?q=Kostendeckel",
         "/recherche?was=aussagen&thema=thema:kostendeckel", "/recherche"]


@pytest.mark.parametrize("address", PAGES)
@pytest.mark.parametrize("moment", ["after the search", "after the topic list"])
def test_a_release_revoked_while_the_page_is_put_together_leaves_nothing_of_it_in_the_answer(
        root, three, monkeypatch, address, moment):
    """The search is finished and checked, then the page still reads the topics and the releases. A revocation
    at that time must not leave the results of the finished search (or anything else of the workspace) in the
    HTTP answer."""
    made = release(root, "fall", "anderer")
    knowledge = store_of(root, "anderer")
    only = knowledge.add_topic("nur-dort", title="Nur-dort-Thema", actor="jutta")
    knowledge.assign(only, "claim", str(three["anderer"]["claim"]), actor="jutta")
    c = client(root)
    before = c.get(address).text
    assert "anderer" in before and "Nur-dort-Thema" in before
    real, calls = research._topics, []

    def wrapped(*args, **kwargs):
        calls.append(True)
        if moment == "after the search":  # the search report exists already; the topics are read next
            ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="sofort")
            return real(*args, **kwargs)
        found = real(*args, **kwargs)     # the topics of both workspaces were read as well
        ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="sofort")
        return found
    monkeypatch.setattr(research, "_topics", wrapped)
    response = c.get(address)
    assert response.status_code == 200 and calls
    page = response.text
    for word in ("anderer", "Aussage aus anderer", "Stellungnahme anderer", "lehnt den", "Nur-dort-Thema",
                 "thema:nur-dort", made.purpose):
        assert word not in page, word
    text = shown(page)
    assert "keine Recherchefreigabe" in text
    if "q=" in address or "thema=" in address:
        assert "1 Treffer" in text and "2 Treffer" not in text
        assert "Aussage aus fall" in page or "Stellungnahme fall" in page


def test_the_view_is_one_answer_on_one_last_reading_of_the_releases(root, three, monkeypatch):
    """The same for every entry point: ``research.view`` gives report, topics and released workspaces together,
    and nothing in it is of a workspace the last reading of the releases does not name."""
    made = release(root, "fall", "anderer")
    real = research._topics

    def topics_then_revoke(*args, **kwargs):
        found = real(*args, **kwargs)
        ResearchReleases(root).revoke(made.release_id, actor="jutta", reason="sofort")
        return found
    monkeypatch.setattr(research, "_topics", topics_then_revoke)
    view = research.view(context(root, "fall"), EVERYTHING, person="jutta", what="claims", query="Kostendeckel")
    assert [r["scope"] for r in view["report"]["results"]] == ["own"]
    assert [p["kind"] for p in view["report"]["parts"]] == ["own", "public"]
    assert [f["count"] for f in view["report"]["facets"]["scope"]] == [1]
    assert {f["value"]: f["count"] for f in view["report"]["facets"]["topic"]} == {"Kostendeckel": 1}
    assert view["released"] == [] and "anderer" not in json.dumps(view["report"], ensure_ascii=False)
    assert [t["identity"] for t in view["topics"]] == ["thema:kostendeckel"]

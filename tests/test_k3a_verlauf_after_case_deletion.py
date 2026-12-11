"""K3a (#198): a claim whose evidence is a Verlauf finding of a case is not verified, not usable, once that case
is deleted, at once and not only after the next ``knowledge verify``.

A Verlauf finding is computed from the case (its Fassungen); a claim keeps its evidence when its case is deleted, but
nothing can compute the finding again. ``verify`` records that as ``unavailable`` („the claim belongs to no case that
could be computed“); until it ran, the status read the last check (``recomputed``, ``ok``) and called the finding
verified and the claim usable. The status now reads the same fact ``verify`` reads, from the lookup it already makes
(``_claim_row`` -> ``_case_presence``: the case of the claim exists now, was not made again after a deletion): a
supporting Verlauf finding of a claim without a present case is ``unavailable``.

Every consumer asks the one status (``KnowledgeStore._status_for``): the claim page and the research view of the
Redaktion, the approval and its check before storing it, sharing, collections, the preflight and export, the list
of exports. Checked here for a complete deletion and one that stopped before its last step (deletion mark
``finished = 0``), and as counter-checks: a claim without a case, a quote-only claim of the deleted case, and a
Verlauf claim of a case that exists stay as they were; the status reads no further database and no more statements.
"""

import re

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import shared
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_export import AUTHORITY, PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401

LIBRARY = "bibliothek"


@pytest.fixture
def world(setup):
    """``setup`` of test_export (case f, its usable quote claim ``quote``), with a Verlauf claim ``finding`` of case
    f, confirmed by a person, cited by the approved article ``befund``; and a second case g with its own Verlauf
    claim ``other``."""
    s = setup
    k = s["knowledge"]
    finding = k.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                          actor="jutta", case="f")
    k.add_history(finding, designation="§ 1", version="T2", actor="jutta")
    k.assess(finding, decision="confirmed", note="Verlauf", actor="jutta", state=k.status(finding)["state"])
    cases = s["cases"]
    cases.create("g", title="G", actor="jutta")
    for member in cases.members("f"):
        cases.add("g", member.sha256, role=member.role, label=member.label, authority=AUTHORITY, actor="jutta",
                  found_by=member.found_by)
    other = k.add_claim("§ 1 bleibt auch hier unverändert.", kind="tatsache", rendering="sinngemaess",
                        actor="jutta", case="g")
    k.add_history(other, designation="§ 1", version="T2", actor="jutta")
    k.assess(other, decision="confirmed", note="Verlauf", actor="jutta", state=k.status(other)["state"])
    plain = k.add_claim_with_quote("Der Verband nennt einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                                   actor="jutta", sha256=s["statement"].sha256, quote="Positivliste um Aktienfonds")
    k.assess(plain["claim"], decision="confirmed", note="Zitat", actor="jutta",
             state=k.status(plain["claim"])["state"])
    s["articles"].create("befund", title="Befund", actor="jutta")
    s["articles"].save("befund", f"# Befund\n\nParagraf 1 blieb [[A{finding}]]. {{: .tatsache}}\n", actor="jutta")
    review_and_approve(s, slug="befund")
    for claim in (finding, other, plain["claim"], s["claim"]):
        assert k.status(claim)["usable"], claim
    assert k.status(finding)["finding"] == "verified"
    return {**s, "finding": finding, "other": other, "plain": plain["claim"], "quote": s["claim"]}


def delete_case(s, name="f"):
    s["cases"].delete(name, authority=AUTHORITY, actor="jutta")


def stop_deletion_before_its_last_step(s, monkeypatch, name="f"):
    """``CaseStore.delete`` stops after its first step: the case is gone, the deletion mark is ``finished = 0``."""
    def broken(self, case, *, actor):
        raise OSError("stopped")
    monkeypatch.setattr(KnowledgeStore, "retire_case", broken)
    with pytest.raises(OSError):
        s["cases"].delete(name, authority=AUTHORITY, actor="jutta")
    monkeypatch.undo()
    assert s["cases"].unfinished_deletions() == [name]


def fresh(s):
    """The knowledge store as a new reader opens it (nothing kept from before the deletion)."""
    return KnowledgeStore(s["ctx"], AUTHORITY)


@pytest.mark.parametrize("how", ("complete", "interrupted"))
def test_a_verlauf_finding_of_a_deleted_case_is_not_verified_and_the_claim_not_usable(world, monkeypatch, how):
    s = world
    if how == "complete":
        delete_case(s)
    else:
        stop_deletion_before_its_last_step(s, monkeypatch)
    for k in (s["knowledge"], fresh(s)):
        status = k.status(s["finding"])
        assert status["finding"] == "unavailable" and not status["usable"] and not status["evidenced"]
        assert status["support"] == "confirmed"            # the person's decision stays; it is not usable on it
        assert k._status_now(s["finding"])["usable"] is False
        assert s["finding"] not in {c["id"] for c in k.usable_claims()}
    # what ``knowledge verify`` records for it says the same
    outcomes = s["knowledge"].verify(s["finding"], actor="jutta")
    assert [o["result"] for o in outcomes] == ["unavailable"]
    assert s["knowledge"].status(s["finding"])["finding"] == "unavailable"


@pytest.mark.parametrize("how", ("complete", "interrupted"))
def test_claims_without_a_verlauf_of_the_deleted_case_and_those_of_an_existing_case_stay_as_they_are(
        world, monkeypatch, how):
    s = world
    before = {c: s["knowledge"].status(c) for c in (s["other"], s["plain"], s["quote"])}
    if how == "complete":
        delete_case(s)
    else:
        stop_deletion_before_its_last_step(s, monkeypatch)
    for claim, then in before.items():
        now = fresh(s).status(claim)
        assert now["usable"] and now["finding"] == then["finding"] and now["quote"] == then["quote"], claim
    assert fresh(s).status(s["other"])["finding"] == "verified"


def test_a_claim_without_a_case_stays_usable(world):
    s = world
    k = s["knowledge"]
    loose = k.add_claim_with_quote("Ohne Fall.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                   sha256=s["statement"].sha256, quote="Positivliste um Aktienfonds")["claim"]
    k.assess(loose, decision="confirmed", note="Zitat", actor="jutta", state=k.status(loose)["state"])
    delete_case(s)
    assert fresh(s).status(loose)["usable"] and fresh(s).status(loose)["finding"] == "none"


def test_an_article_approved_before_the_deletion_no_longer_holds_and_is_not_exported(world, tmp_path):
    s = world
    assert s["articles"].approval("befund")["holds"]
    delete_case(s)
    articles, exporter = s["articles"], s["exporter"]
    problems = articles.problems("befund")
    assert [p["code"] for p in problems if p.get("claim") == s["finding"]] == ["claim_unusable"]
    assert [p["finding"] for p in problems if p.get("claim") == s["finding"]] == ["unavailable"]
    assert not articles.approval("befund")["holds"]
    found = exporter.preflight("befund", purpose=PURPOSE)
    assert any(o.startswith(f"claim A{s['finding']}") for o in found["obstacles"])
    with pytest.raises(ExportError):
        exporter.export("befund", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_an_article_cannot_be_approved_on_it_after_the_deletion(world):
    s = world
    articles = s["articles"]
    articles.save("befund", f"# Befund\n\nParagraf 1 blieb weiter [[A{s['finding']}]]. {{: .tatsache}}\n",
                  actor="jutta")
    delete_case(s)
    position = next(p["position"] for p in articles.passages("befund") if p["claims"])
    with pytest.raises(KnowledgeError, match="cited claims not usable"):
        articles.review("befund", position, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    articles.set_status("befund", "in_review", actor="jutta")
    with pytest.raises(KnowledgeError):
        articles.set_status("befund", "approved", actor="anna", purpose=PURPOSE)


def test_an_export_made_before_the_deletion_is_shown_as_affected(world, tmp_path):
    s = world
    record = s["exporter"].export("befund", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    assert record
    assert all(e["holds"] for e in s["exporter"].exports("befund"))
    delete_case(s)
    [export] = s["exporter"].exports("befund")
    assert not export["holds"] and f"claim A{s['finding']} is no longer usable" in export["affected"]


def test_a_collection_with_the_article_has_the_problem_too(world):
    s = world
    collections = Collections(s["articles"])
    collections.create("d", title="D", kind="dossier", actor="jutta")
    collections.save("d", [("befund", None)], actor="jutta")
    assert not any("not usable" in str(p) for p in collections.problems("d"))
    delete_case(s)
    assert any(f"A{s['finding']}" in str(p) and "usable" in str(p) for p in collections.problems("d"))


def test_it_is_neither_shared_nor_read_as_usable_from_a_share(world, root):
    s = world
    WorkspaceRegistry(root).create(LIBRARY, actor="jutta", purpose="Bibliothek", protection="standard")
    k = s["knowledge"]
    [before] = k.share([s["finding"]], LIBRARY, purpose="Bibliothek", actor="jutta")
    lib = s["ctx"].__class__.workspace(root, LIBRARY, rules=s["ctx"].rules)
    assert shared.standing(lib, AUTHORITY, [before["uid"]])[before["uid"]]["status"] == shared.ACTIVE
    delete_case(s)
    assert shared.standing(lib, AUTHORITY, [before["uid"]])[before["uid"]]["status"] != shared.ACTIVE
    with pytest.raises(KnowledgeError, match="usable"):
        fresh(s).share([s["finding"]], LIBRARY, purpose="noch einmal", actor="jutta")


def test_the_redaktion_shows_it_as_not_usable_and_the_research_view_leaves_it_out(world, root, tmp_path):
    from starlette.testclient import TestClient
    from open_intelligence.redaktion.app import Config, create_app
    from test_redaktion import BASE, TOKEN
    s = world
    app = create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte")))
    c = TestClient(app, base_url=BASE, follow_redirects=False)
    assert c.get(f"/?token={TOKEN}").status_code == 303

    def usable_on_its_page() -> str:
        return re.search(r"<td>(ja|nein)(?:<br>|</td>)", c.get(f"/aussage/{s['finding']}").text).group(1)

    def found_by_the_research_view() -> bool:
        return f'href="/aussage/{s["finding"]}"' in c.get("/recherche?was=aussagen&q=unverändert").text
    assert usable_on_its_page() == "ja" and found_by_the_research_view()
    delete_case(s)
    assert usable_on_its_page() == "nein" and not found_by_the_research_view()


def test_the_status_reads_no_more_than_before(world, monkeypatch, root):
    """The fact comes from the lookup the status made already (``_case_presence`` in ``_claim_row``, for every
    claim that names a case): the status of the Verlauf claim opens the case database as often after the deletion
    as before it, and as often as that of a Verlauf claim of a case that exists; a claim without a case opens it
    not at all; and it sends the same statements to the same databases as the status of that Verlauf claim of an
    existing case (``k3a_plans``)."""
    from k3a_plans import recording
    s = world
    opened = []
    real = CaseStore._db

    def counted(self, *args, **kwargs):
        opened.append(1)
        return real(self, *args, **kwargs)
    monkeypatch.setattr(CaseStore, "_db", counted)

    def opens(claim) -> int:
        opened.clear()
        fresh(s)._status_now(claim)
        return len(opened)

    def statements(claim) -> list[tuple[str, str]]:
        k = fresh(s)
        with recording(monkeypatch, root) as seen:
            k._status_now(claim)
        return [(statement.database, statement.sql) for statement in seen]
    before = opens(s["finding"])
    delete_case(s)
    assert opens(s["finding"]) == before == opens(s["other"]) and opens(s["plain"]) == 0
    assert statements(s["finding"]) == statements(s["other"])

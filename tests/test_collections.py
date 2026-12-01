"""C2.3 (ADR-078): collections (dossier, buch) as ordered lists of immutable article versions.

A collection never has more rights than its parts: every rule is asked from ``Articles`` and ``Exporter`` for the
article versions it names. The tests build on the workspaces, shares and claims of the tests of C2.1 and C2.2.
"""

import json
import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import SCHEMA_VERSION, KnowledgeError, table_digests
import shutil

from test_redaktion import client, post
from test_redaktion_library import shown
from test_research import filled, store_of
from test_shared_use import (ON_CLAIM, OWN, RELEASE, cli, dump, foreign, library, own_claim, reviewed, revoke)
from test_shares import LIBRARY, rows, share

OTHER = "Veröffentlichung im Newsletter"


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Two stores built once for this module and copied for every test (building them anew for each test costs
    most of its time): ``plain`` has the workspaces ``fall`` and ``anderer`` with a usable claim each and the
    library; ``ready`` has in addition a share of the claim of ``fall`` with the library, a usable claim of the
    library's own, and the two articles ``geteilt`` and ``eigen``, reviewed and approved for ``RELEASE``."""
    plain = tmp_path_factory.mktemp("vorlage-leer") / "store"
    for name in ("fall", "anderer"):
        WorkspaceRegistry(plain).create(name, actor="jutta", purpose="test", protection="standard")
    WorkspaceRegistry(plain).create(LIBRARY, actor="jutta", purpose="gemeinsame Bibliothek", protection="standard")
    data = {name: filled(plain, name) for name in ("fall", "anderer")}
    ready = tmp_path_factory.mktemp("vorlage-fertig") / "store"
    shutil.copytree(plain, ready)
    record = share(ready, data["fall"]["claim"])
    claim = own_claim(ready)
    write(ready, "geteilt", f"{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}")
    write(ready, "eigen", f"{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}")
    return {"plain": plain, "ready": ready, "data": {**data, "ready": {"record": record, "claim": claim}}}


@pytest.fixture
def root(tmp_path, prepared, request):
    """A store of its own for the test, copied from ``ready`` (from ``plain`` for a test that asks for
    ``plain_store``)."""
    root = tmp_path / "store"
    shutil.copytree(prepared["plain" if "plain_store" in request.fixturenames else "ready"], root)
    return root


@pytest.fixture
def plain_store():
    """Asked for by a test that builds its own shares and articles: its ``root`` is copied from ``plain``."""


@pytest.fixture
def made(prepared):
    """The claims of ``fall`` and ``anderer`` and, under ``ready``, what the prepared store holds besides: the
    share and the library's own claim."""
    return prepared["data"]


def write(root, slug, body, *, purposes=(RELEASE,), title=None):
    """An article of the library with ``body`` as its one passage after the heading, reviewed and approved for
    ``purposes`` (none: reviewed, in review)."""
    _, articles = library(root)
    if slug not in {a["slug"] for a in articles.articles()}:
        articles.create(slug, title=title or slug.capitalize(), actor="jutta")
    articles.save(slug, f"# {title or slug.capitalize()}\n\n{body}\n", actor="jutta")
    reviewed(articles, slug)
    articles.set_status(slug, "in_review", actor="jutta")
    for purpose in purposes:
        articles.set_status(slug, "approved", actor="anna", purpose=purpose)
    return articles.version(slug)["number"]


def setting(root, made):
    """What the prepared store holds: two approved articles of the library, ``geteilt`` cites a share of
    ``fall``, ``eigen`` a claim of the library's own. Returns (share record, own claim, Collections)."""
    return made["ready"]["record"], made["ready"]["claim"], Collections(library(root)[1])


def book(root, made, *, kind="buch"):
    record, claim, collections = setting(root, made)
    collections.create("band", title="Kostenfragen", kind=kind, actor="jutta")
    collections.save("band", [("geteilt", None), ("eigen", None)], actor="jutta")
    return record, claim, collections


def fresh(root):
    return Collections(library(root)[1])


# -- collections and versions ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["dossier", "buch"])
def test_a_collection_is_an_ordered_list_of_article_versions_and_holds_no_text(root, made, kind):
    record, claim, collections = setting(root, made)
    collections.create("band", title="Kostenfragen", kind=kind, actor="jutta")
    assert collections.version("band") is None
    version = collections.save("band", [("geteilt", None), ("eigen", 1)], actor="jutta")
    _, articles = library(root)
    assert (version["number"], version["status"], version["kind"], version["title"]) == (1, "draft", kind,
                                                                                          "Kostenfragen")
    assert [(p["slug"], p["version"], p["sha256"]) for p in version["parts"]] == [
        (slug, 1, articles.version(slug)["sha256"]) for slug in ("geteilt", "eigen")]
    knowledge, _ = library(root)
    stored = "\n".join(str(r) for r in rows(knowledge.path, "SELECT * FROM collection_versions"))
    assert OWN not in stored and ON_CLAIM not in stored  # references, not text
    # another order is another version with another SHA-256; the same parts in the same order are nothing new
    with pytest.raises(KnowledgeError, match="nothing changed"):
        collections.save("band", [("geteilt", 1), ("eigen", 1)], actor="jutta")
    second = collections.save("band", [("eigen", 1), ("geteilt", 1)], actor="jutta")
    third = collections.save("band", [("eigen", 1), ("geteilt", 1)], actor="jutta", title="Kostenfragen, neu")
    assert len({version["sha256"], second["sha256"], third["sha256"]}) == 3
    assert [v["number"] for v in collections.versions("band")] == [1, 2, 3]
    assert collections.version("band", 1)["parts"] == version["parts"]  # earlier versions stay as they were
    listed = {c["slug"]: c for c in collections.collections()}
    assert (listed["band"]["kind"], listed["band"]["latest"]["number"], listed["band"]["title"]) == (
        kind, 3, "Kostenfragen, neu")


@pytest.mark.parametrize("what", ["kind", "name", "twice", "no parts", "unknown article", "unknown version",
                                  "same article twice", "old basis", "title"])
def test_what_a_collection_refuses(root, made, what):
    record, claim, collections = setting(root, made)
    collections.create("band", title="Kostenfragen", kind="dossier", actor="jutta")
    knowledge, _ = library(root)
    with pytest.raises(KnowledgeError):
        if what == "kind":
            collections.create("anders", title="x", kind="artikel", actor="jutta")
        elif what == "name":
            collections.create("Kein Name", title="x", kind="buch", actor="jutta")
        elif what == "twice":
            collections.create("band", title="x", kind="buch", actor="jutta")
        elif what == "no parts":
            collections.save("band", [], actor="jutta")
        elif what == "unknown article":
            collections.save("band", [("gibt-es-nicht", None)], actor="jutta")
        elif what == "unknown version":
            collections.save("band", [("eigen", 7)], actor="jutta")
        elif what == "same article twice":
            collections.save("band", [("eigen", 1), ("geteilt", 1), ("eigen", 1)], actor="jutta")
        elif what == "old basis":
            collections.save("band", [("eigen", 1)], actor="jutta")
            collections.save("band", [("geteilt", 1)], actor="jutta", basis=0)
        else:
            collections.save("band", [("eigen", 1)], actor="jutta", title="zwei\nZeilen")
    assert len(rows(knowledge.path, "SELECT 1 FROM collection_versions")) == (1 if what == "old basis" else 0)
    assert len(rows(knowledge.path, "SELECT 1 FROM collections")) == 1


def test_nothing_of_a_collection_is_changed_or_deleted(root, made):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    knowledge, _ = library(root)
    for statement in ("DELETE FROM collections", "DELETE FROM collection_versions", "DELETE FROM collection_events",
                      "UPDATE collections SET kind = 'dossier'", "UPDATE collection_versions SET parts = '[]'",
                      "UPDATE collection_versions SET sha256 = '" + "0" * 64 + "'",
                      "UPDATE collection_events SET purpose = 'x'", "UPDATE collection_events SET version_sha256 = 'x'",
                      "INSERT INTO collections (slug, kind, title, created_at, created_by) VALUES ('x', 'heft', 'x', "
                      "'x', 'x')"):
        with pytest.raises(sqlite3.DatabaseError):
            with sqlite3.connect(knowledge.path) as db:
                db.execute(statement)


# -- approval --------------------------------------------------------------------------------------------------------

def test_an_approval_is_bound_to_version_order_parts_and_purpose(root, made):
    record, claim, collections = book(root, made)
    version = collections.approve("band", purpose=RELEASE, actor="anna")
    _, articles = library(root)
    [event] = version["approvals"]
    assert (event["purpose"], event["version_sha256"], event["actor"]) == (RELEASE, version["sha256"], "anna")
    assert event["binding"]["parts"] == [
        {"article_uid": articles.article(slug)["uid"], "slug": slug, "version": 1,
         "sha256": articles.version(slug)["sha256"]} for slug in ("geteilt", "eigen")]
    approval = collections.approval("band")
    assert approval["holds"] and [a["purpose"] for a in approval["approvals"]] == [RELEASE]
    with pytest.raises(KnowledgeError, match="already approved"):
        collections.approve("band", purpose=RELEASE, actor="anna")
    with pytest.raises(KnowledgeError):
        collections.approve("band", purpose=" ", actor="anna")
    # another order is another version: it is a draft, and the approval of the earlier version is not its own
    reordered = collections.save("band", [("eigen", 1), ("geteilt", 1)], actor="jutta")
    assert reordered["status"] == "draft" and reordered["approvals"] == []
    assert not collections.approval("band")["holds"]
    assert collections.approval("band", 1)["holds"]  # the earlier version keeps its own approval
    assert collections.preflight("band", purpose=RELEASE)["obstacles"]


def test_parts_approved_for_different_purposes_do_not_make_a_collection_approvable(plain_store, root, made):
    """A collection never has more rights than its parts: each part must be approved for the same purpose."""
    record = share(root, made["fall"]["claim"])
    claim = own_claim(root)
    write(root, "geteilt", f"{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}", purposes=(RELEASE,))
    write(root, "eigen", f"{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}", purposes=(OTHER,))
    write(root, "entwurf", "Ein noch nicht freigegebener Satz. {: .einordnung}", purposes=())
    collections = fresh(root)
    collections.create("band", title="Kostenfragen", kind="dossier", actor="jutta")
    collections.save("band", [("geteilt", None), ("eigen", None), ("entwurf", None)], actor="jutta")
    codes = {(p["position"], p["code"]) for p in collections.problems("band", purpose=RELEASE)}
    assert codes == {(2, "part_other_purpose"), (3, "part_not_approved")}
    assert {(p["position"], p["code"]) for p in collections.problems("band", purpose=OTHER)} == {
        (1, "part_other_purpose"), (3, "part_not_approved")}
    for purpose in (RELEASE, OTHER):
        with pytest.raises(KnowledgeError, match="cannot approve"):
            collections.approve("band", purpose=purpose, actor="anna")
    assert collections.version("band")["status"] == "draft"
    # without the draft, and once every part is approved for the purpose, it can be approved for that purpose only
    collections.save("band", [("geteilt", None), ("eigen", None)], actor="jutta")
    _, articles = library(root)
    articles.set_status("eigen", "approved", actor="anna", purpose=RELEASE)
    fresh(root).approve("band", purpose=RELEASE, actor="anna")
    with pytest.raises(KnowledgeError, match="cannot approve"):
        fresh(root).approve("band", purpose=OTHER, actor="anna")
    approval = fresh(root).approval("band")
    assert approval["holds"] and [a["purpose"] for a in approval["approvals"]] == [RELEASE]


def test_a_withdrawn_collection_is_not_approved_and_not_exported(root, made, tmp_path):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    with pytest.raises(KnowledgeError):
        collections.withdraw("band", note="", actor="anna")
    assert collections.withdraw("band", note="überholt", actor="anna")["status"] == "withdrawn"
    assert not collections.approval("band")["holds"] and collections.version("band")["approvals"] == []
    with pytest.raises(ExportError):
        collections.export("band", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    with pytest.raises(KnowledgeError, match="withdrawn"):
        collections.approve("band", purpose=RELEASE, actor="anna")
    with pytest.raises(KnowledgeError, match="already withdrawn"):
        collections.withdraw("band", note="noch einmal", actor="anna")


# -- later article versions ------------------------------------------------------------------------------------------

def test_a_later_article_version_changes_no_collection_and_ends_no_approval(root, made, tmp_path):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    before = collections.version("band")
    later = write(root, "eigen", f"Eine spätere, andere Fassung des Textes [[A{claim}]]. {{: .einordnung}}",
                  purposes=())  # a later version exists, and it is not even approved
    assert later == 2
    collections = fresh(root)
    now = collections.version("band")
    assert (now["number"], now["sha256"], now["parts"]) == (before["number"], before["sha256"], before["parts"])
    assert collections.approval("band")["holds"] and collections.problems("band", purpose=RELEASE) == []
    assert collections.newer("band") == [{"position": 2, "article": "eigen", "version": 1, "latest": 2,
                                          "latest_status": "in_review"}]
    out = tmp_path / "aus"
    collections.export("band", out, purpose=RELEASE, actor="jutta")
    page = (out / "02-eigen.html").read_text()
    assert ON_CLAIM in page and "spätere, andere Fassung" not in page  # the version the collection names
    [exported] = collections.exports("band")
    assert exported["holds"]
    # taking the later version in is a new version of the collection, and it needs its own approval
    updated = collections.save("band", [("geteilt", 1), ("eigen", 2)], actor="jutta")
    assert updated["number"] == 2 and updated["status"] == "draft"
    with pytest.raises(KnowledgeError, match="cannot approve"):
        collections.approve("band", purpose=RELEASE, actor="anna")  # the later article version is not approved
    library(root)[1].set_status("eigen", "approved", actor="anna", purpose=RELEASE)
    fresh(root).approve("band", purpose=RELEASE, actor="anna")
    assert fresh(root).newer("band") == [] and fresh(root).approval("band", 1)["holds"]
    assert fresh(root).exports("band")[0]["holds"]  # the export of the earlier version is what it was


def test_a_collection_can_name_an_earlier_article_version(root, made, tmp_path):
    record, claim, collections = setting(root, made)
    write(root, "eigen", f"Eine spätere Fassung des Textes [[A{claim}]]. {{: .einordnung}}")
    collections = fresh(root)
    collections.create("band", title="Kostenfragen", kind="buch", actor="jutta")
    version = collections.save("band", [("eigen", 1), ("geteilt", None)], actor="jutta")
    assert [(p["slug"], p["version"]) for p in version["parts"]] == [("eigen", 1), ("geteilt", 1)]
    collections.approve("band", purpose=RELEASE, actor="anna")
    collections.export("band", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    manifest = json.loads((tmp_path / "aus" / "manifest.json").read_text())
    assert [(p["article"]["slug"], p["version"]["number"]) for p in manifest["parts"]] == [("eigen", 1), ("geteilt", 1)]
    assert ON_CLAIM in (tmp_path / "aus" / "01-eigen.html").read_text()


# -- export ----------------------------------------------------------------------------------------------------------

def test_an_export_holds_every_part_in_order_with_its_checksum_and_nothing_foreign(root, made, tmp_path):
    record, claim, collections = book(root, made)
    version = collections.approve("band", purpose=RELEASE, actor="anna")
    out = tmp_path / "aus"
    result = collections.export("band", out, purpose=RELEASE, actor="jutta")
    manifest = json.loads((out / "manifest.json").read_text())
    _, articles = library(root)
    assert manifest["collection"]["kind"] == "buch" and manifest["version"]["sha256"] == version["sha256"]
    assert manifest["approval"]["purpose"] == RELEASE
    assert [(p["position"], p["file"], p["article"]["slug"], p["version"]["sha256"]) for p in manifest["parts"]] == [
        (1, "01-geteilt.html", "geteilt", articles.version("geteilt")["sha256"]),
        (2, "02-eigen.html", "eigen", articles.version("eigen")["sha256"])]
    assert manifest["parts"][0]["shares"][0]["share"] == record["uid"]
    assert [c["id"] for c in manifest["parts"][1]["claims"]] == [claim]
    index = (out / "index.html").read_text()
    assert index.index("01-geteilt.html") < index.index("02-eigen.html") and "Kostenfragen" in index
    assert OWN in (out / "01-geteilt.html").read_text() and ON_CLAIM in (out / "02-eigen.html").read_text()
    assert result["parts"] == 2 and {f["path"] for f in manifest["files"]} >= {"index.html", "01-geteilt.html",
                                                                              "02-eigen.html"}
    for path in out.rglob("*"):
        if path.is_file():
            assert not foreign(path.read_bytes().decode("utf-8", "replace")), path.name
    [exported] = collections.exports("band")
    assert exported["holds"] and exported["affected"] == [] and [p["affected"] for p in exported["parts"]] == [[], []]
    assert Exporter(articles).exports() == []  # no export of a single article was recorded by the way


@pytest.mark.parametrize("obstacle", ["not approved", "share revoked", "own claim blocked", "part withdrawn",
                                      "other purpose", "folder in the store"])
def test_an_export_is_written_whole_or_not_at_all(root, made, tmp_path, obstacle):
    record, claim, collections = book(root, made)
    if obstacle != "not approved":
        collections.approve("band", purpose=RELEASE, actor="anna")
    out = tmp_path / "aus"
    if obstacle == "share revoked":
        revoke(root, record)
    elif obstacle == "own claim blocked":
        store_of(root, LIBRARY).block("claim", claim, reason="privacy", actor="jutta")
    elif obstacle == "part withdrawn":
        library(root)[1].set_status("eigen", "withdrawn", actor="anna", note="überholt")
    elif obstacle == "folder in the store":
        out = context(root, LIBRARY).directory / "aus"
    with pytest.raises(KnowledgeError):
        fresh(root).export("band", out, purpose=OTHER if obstacle == "other purpose" else RELEASE, actor="jutta")
    assert not out.exists() and not [p for p in tmp_path.iterdir() if p.name.startswith(".")]
    assert rows(library(root)[0].path, "SELECT count(*) FROM collection_exports") == [(0,)]


# -- affected --------------------------------------------------------------------------------------------------------

def test_a_revoked_share_shows_in_the_collection_its_approval_and_its_exports(root, made, tmp_path):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    out = tmp_path / "aus"
    collections.export("band", out, purpose=RELEASE, actor="jutta")
    revoke(root, record)
    collections = fresh(root)
    problems = collections.problems("band", purpose=RELEASE)
    assert {(p["position"], p["article"], p["code"]) for p in problems} == {(1, "geteilt", "part_problem")}
    assert any(p["detail"]["code"] == "share_unusable" for p in problems)
    approval = collections.approval("band")
    assert not approval["holds"] and approval["status"] == "approved"  # still recorded, no longer holding
    with pytest.raises(KnowledgeError, match="cannot approve"):
        collections.approve("band", purpose=OTHER, actor="anna")
    check = collections.preflight("band", purpose=RELEASE)
    assert check["obstacles"] and all(o.startswith("part 1 (geteilt") for o in check["obstacles"])
    with pytest.raises(ExportError):
        collections.export("band", tmp_path / "neu", purpose=RELEASE, actor="jutta")
    assert not (tmp_path / "neu").exists()
    [exported] = collections.exports("band")
    assert not exported["holds"] and all(a.startswith("part 1 (geteilt") for a in exported["affected"])
    first, second = exported["parts"]
    assert first["affected"] and first["passages"] == [{"position": 2, "claims": [], "marks": [],
                                                        "shares": [record["uid"]]}]
    assert second["affected"] == [] and second["passages"] == []
    assert (out / "01-geteilt.html").is_file()  # what was handed on cannot be called back
    assert not foreign(dump(library(root)[0].path))


@pytest.mark.parametrize("what", ["claim blocked", "claim deleted", "basis ended", "evidence state",
                                  "article withdrawn"])
def test_blocks_deletions_and_changes_of_a_part_reach_the_collection(root, made, tmp_path, what):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    collections.export("band", tmp_path / "aus", purpose=RELEASE, actor="jutta")
    knowledge = store_of(root, LIBRARY)
    if what == "claim blocked":
        knowledge.block("claim", claim, reason="privacy", actor="jutta")
    elif what == "claim deleted":
        knowledge.block("claim", claim, reason="privacy", actor="jutta", delete=True)
    elif what == "basis ended":
        basis = knowledge.add_basis(claim, record["uid"], actor="jutta")
        knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    elif what == "evidence state":
        [sha] = knowledge.claim_sources(claim)
        knowledge.add_quote(claim, sha256=sha, quote="Standarddepot", actor="jutta", direction="context")
    else:
        library(root)[1].set_status("eigen", "withdrawn", actor="anna", note="überholt")
    collections = fresh(root)
    assert {p["position"] for p in collections.problems("band", purpose=RELEASE)} == {2}
    assert not collections.approval("band")["holds"]
    with pytest.raises(ExportError):
        collections.export("band", tmp_path / "neu", purpose=RELEASE, actor="jutta")
    [exported] = collections.exports("band")
    assert not exported["holds"]
    assert [bool(p["affected"]) for p in exported["parts"]] == [False, True]
    if what == "claim deleted":  # the deleted wording is in no manifest of a collection either
        assert "Eigene Einordnung: Die Branche" not in dump(library(root)[0].path)


def test_the_same_article_in_several_collections_is_affected_in_each(root, made, tmp_path):
    record, claim, collections = setting(root, made)
    for slug, kind, parts in (("dossier-a", "dossier", [("geteilt", 1), ("eigen", 1)]),
                              ("buch-b", "buch", [("eigen", 1), ("geteilt", 1)]),
                              ("dossier-c", "dossier", [("eigen", 1)])):
        collections.create(slug, title=slug, kind=kind, actor="jutta")
        collections.save(slug, parts, actor="jutta")
        collections.approve(slug, purpose=RELEASE, actor="anna")
        collections.export(slug, tmp_path / slug, purpose=RELEASE, actor="jutta")
    assert all(e["holds"] for e in collections.exports())
    revoke(root, record)
    collections = fresh(root)
    assert {c: collections.approval(c)["holds"] for c in ("dossier-a", "buch-b", "dossier-c")} == {
        "dossier-a": False, "buch-b": False, "dossier-c": True}
    hit = {e["slug"]: [p["position"] for p in e["parts"] if p["affected"]] for e in collections.exports()}
    assert hit == {"dossier-a": [1], "buch-b": [2], "dossier-c": []}


def test_the_strictest_level_of_the_parts_holds_for_the_collection(plain_store, root, made, tmp_path):
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    record = share(root, made["fall"]["claim"], carry=True)
    claim = own_claim(root)
    write(root, "geteilt", f"{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}")
    write(root, "eigen", f"{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}")
    collections = fresh(root)
    collections.create("band", title="Kostenfragen", kind="buch", actor="jutta")
    collections.create("nur-eigen", title="Eigenes", kind="dossier", actor="jutta")
    collections.save("band", [("eigen", 1), ("geteilt", 1)], actor="jutta")
    collections.save("nur-eigen", [("eigen", 1)], actor="jutta")
    assert context(root, LIBRARY).protection == "standard"
    assert collections.protection("band") == "keine_externe_ki" and collections.protection("nur-eigen") == "standard"
    revoke(root, record)
    assert fresh(root).protection("band") is None  # a part of which nothing may leave


# -- concurrent changes ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change", ["share revoked", "part withdrawn", "basis added", "new collection version",
                                    "collection withdrawn"])
@pytest.mark.parametrize("step", ["approval", "export"])
def test_a_change_between_the_check_and_the_record_stops_approval_and_export(root, made, monkeypatch, tmp_path,
                                                                             step, change):
    record, claim, collections = book(root, made)
    if step == "export":
        collections.approve("band", purpose=RELEASE, actor="anna")
    real = Collections.problems if step == "approval" else Collections.preflight
    done = []

    def after_the_check(self, slug, **options):
        found = real(self, slug, **options)
        if not done:
            done.append(True)
            if change == "share revoked":
                revoke(root, record)
            elif change == "part withdrawn":
                library(root)[1].set_status("eigen", "withdrawn", actor="anna", note="überholt")
            elif change == "basis added":
                store_of(root, LIBRARY).add_basis(claim, record["uid"], actor="jutta")
            elif change == "new collection version":
                fresh(root).save("band", [("eigen", 1), ("geteilt", 1)], actor="jutta")
            else:
                fresh(root).withdraw("band", note="überholt", actor="anna")
        return found
    monkeypatch.setattr(Collections, real.__name__, after_the_check)
    out = tmp_path / "aus"
    if step == "approval":
        with pytest.raises(KnowledgeError):
            collections.approve("band", purpose=RELEASE, actor="anna")
    elif change == "new collection version":
        # the export names its version: a later version of the collection does not stop the export of this one
        collections.export("band", out, purpose=RELEASE, actor="jutta", number=1)
    else:
        with pytest.raises(KnowledgeError):
            collections.export("band", out, purpose=RELEASE, actor="jutta", number=1)
    monkeypatch.undo()
    assert done == [True]
    knowledge, _ = library(root)
    if step == "approval":
        assert rows(knowledge.path, "SELECT count(*) FROM collection_events WHERE status = 'approved'") == [(0,)]
    elif change != "new collection version":
        assert not out.exists() and rows(knowledge.path, "SELECT count(*) FROM collection_exports") == [(0,)]
        assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]


# -- schema ----------------------------------------------------------------------------------------------------------

def test_the_step_to_version_13_adds_the_tables_keeps_every_row_and_uid_and_can_run_again(root, made):
    record, claim, collections = setting(root, made)
    knowledge, articles = library(root)
    reviews = articles.reviews("geteilt")
    with sqlite3.connect(knowledge.path) as db:  # the database as C2.2 left it
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name LIKE "
                                  "'collection%'").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        for table in ("collection_exports", "collection_events", "collection_versions", "collections"):
            db.execute(f"DROP TABLE {table}")
        db.execute("PRAGMA user_version = 12")
    before = table_digests(knowledge.path)
    assert not [t for t in before["tables"] if t.startswith("collection")]
    for _ in range(2):
        report = store_of(root, LIBRARY).migrate()
        assert (report["to"], report["problems"]) == (SCHEMA_VERSION, [])
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(
                after["tables"][name][k] for k in ("rows", "content", "uids")), name
    collections = fresh(root)
    assert library(root)[1].reviews("geteilt") == reviews and collections.collections() == []
    collections.create("band", title="Kostenfragen", kind="buch", actor="jutta")
    made_version = collections.save("band", [("geteilt", 1), ("eigen", 1)], actor="jutta")
    with sqlite3.connect(knowledge.path) as db:  # once more over a database that has the tables and rows
        db.execute("PRAGMA user_version = 12")
    assert store_of(root, LIBRARY).migrate()["problems"] == []
    assert fresh(root).version("band")["uid"] == made_version["uid"]


# -- the same rules for every entry point ----------------------------------------------------------------------------

def test_the_command_line_and_the_redaktion_decide_as_the_functions_do(root, made, tmp_path, capsys):
    record, claim, _ = setting(root, made)
    with pytest.raises(SystemExit):  # only dossier and buch
        cli(root, "collection", "create", "band", "--title", "Kostenfragen", "--kind", "heft")
    capsys.readouterr()
    assert cli(root, "collection", "create", "band", "--title", "Kostenfragen", "--kind", "buch") == 0
    assert cli(root, "collection", "save", "band", "--part", "geteilt", "--part", "geteilt") == 2
    assert cli(root, "collection", "save", "band", "--part", "geteilt", "--part", "eigen:1") == 0
    assert cli(root, "collection", "preflight", "band", "--purpose", RELEASE) == 3  # not approved yet
    assert cli(root, "collection", "release", "band", "--purpose", RELEASE, "--out", str(tmp_path / "zu-frueh")) == 4
    assert not (tmp_path / "zu-frueh").exists()
    assert cli(root, "collection", "approve", "band", "--purpose", OTHER) == 2  # the parts are approved for another
    assert cli(root, "collection", "approve", "band", "--purpose", RELEASE) == 0
    capsys.readouterr()
    assert cli(root, "collection", "show", "band") == 0
    out = capsys.readouterr().out
    assert "1. geteilt Fassung 1" in out and "2. eigen Fassung 1" in out and RELEASE in out
    assert cli(root, "collection", "release", "band", "--purpose", RELEASE, "--out", str(tmp_path / "aus")) == 0
    assert (tmp_path / "aus" / "02-eigen.html").is_file()
    c = client(root, LIBRARY)
    assert 'href="/sammlungen"' in c.get("/artikel").text
    page = shown(c.get("/sammlungen").text)
    assert "Kostenfragen" in page and "Buch" in page
    page = c.get("/sammlung/band").text
    assert "freigegeben, ohne Hindernis" in shown(page) and RELEASE in shown(page) and "gilt" in shown(page)
    # the Redaktion refuses what the functions refuse, and stores nothing
    refused = post(c, "/sammlung/band/speichern", page, title="Kostenfragen", teile="eigen\ngeteilt\neigen:1")
    assert refused.status_code == 400 and "höchstens einmal" in shown(refused.text)
    refused = post(c, "/sammlung/band/freigeben", page, purpose=OTHER, basis_version="1")
    assert refused.status_code == 400 and "nicht für" in shown(refused.text)
    assert fresh(root).version("band")["number"] == 1
    made_dossier = post(c, "/sammlungen", c.get("/sammlungen").text, title="Kurzdossier", slug="kurz", kind="dossier")
    assert made_dossier.status_code in (200, 303)
    saved = post(c, "/sammlung/kurz/speichern", c.get("/sammlung/kurz").text, title="Kurzdossier", teile="eigen")
    assert saved.status_code in (200, 303) and fresh(root).version("kurz")["parts"][0]["version"] == 1
    approved_ = post(c, "/sammlung/kurz/freigeben", c.get("/sammlung/kurz").text, purpose=RELEASE, basis_version="1")
    assert approved_.status_code in (200, 303) and fresh(root).approval("kurz")["holds"]
    exported = post(c, "/sammlung/kurz/export", c.get("/sammlung/kurz").text, purpose=RELEASE, folder="kurzdossier", basis_version="1")
    assert exported.status_code in (200, 303)
    [record_] = fresh(root).exports("kurz")
    assert record_["holds"] and (c.app.state.config.export_dir / "kurzdossier" / "01-eigen.html").is_file()
    outside = post(c, "/sammlung/kurz/export", c.get("/sammlung/kurz").text, purpose=RELEASE, folder="../draussen", basis_version="1")
    assert outside.status_code == 400
    # a later article version: shown, and nothing changes
    write(root, "eigen", f"Eine spätere Fassung [[A{claim}]]. {{: .einordnung}}", purposes=())
    page = shown(c.get("/sammlung/band").text)
    assert "Es gibt Fassung 2" in page and "bleibt bei Fassung 1" in page and "gilt nicht mehr" not in page
    # the share is revoked: both adapters show the collection and its export as affected, part by part
    revoke(root, record)
    page = c.get("/sammlung/band").text
    assert "betroffen" in shown(page) and "gilt nicht mehr" in shown(page) and "Teil 1 (geteilt, Fassung 1)" in shown(page)
    assert not foreign(page) and "Freigabe gilt nicht mehr" in shown(page)
    assert "Freigabe gilt nicht mehr" not in shown(c.get("/sammlung/kurz").text)
    assert "freigegeben, ohne Hindernis" in shown(c.get("/sammlung/kurz").text)  # the other collection is untouched
    capsys.readouterr()
    assert cli(root, "collection", "exports") == 0
    out = capsys.readouterr().out
    assert "band Fassung 1" in out and "betroffen" in out and "part 1 (geteilt" in out and "kurz Fassung 1" in out
    assert cli(root, "collection", "approval", "band") == 0 and "gilt nicht" in capsys.readouterr().out
    assert cli(root, "collection", "release", "band", "--purpose", RELEASE, "--out", str(tmp_path / "neu")) == 4
    assert not (tmp_path / "neu").exists()
    refused = post(c, "/sammlung/band/export", page, purpose=RELEASE, folder="band-neu", basis_version="1")
    assert refused.status_code == 400 and not (c.app.state.config.export_dir / "band-neu").exists()
    assert cli(root, "collection", "withdraw", "band", "--note", "Teilung widerrufen") == 0
    assert fresh(root).version("band")["status"] == "withdrawn"


# == review of PR #184 (c487f2c) =====================================================================================

def test_a_withdrawal_is_bound_to_the_version_the_person_saw(root, made, capsys):
    """Finding 1: a page left open (or a command with the version it was meant for) never withdraws a version
    saved since. The same check as for an approval."""
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    c = client(root, LIBRARY)
    stale = c.get("/sammlung/band").text                     # shows version 1
    collections.save("band", [("eigen", 1)], actor="jutta")  # version 2, saved meanwhile
    fresh(root).approve("band", purpose=RELEASE, actor="anna")
    assert 'name="basis_version" value="1"' in stale.split("/zurueckziehen")[1].split("</form>")[0]
    refused = post(c, "/sammlung/band/zurueckziehen", stale, note="überholt", basis_version="1")  # as the form sends
    assert refused.status_code in (400, 409) and "Fassung 2" in shown(refused.text)
    assert cli(root, "collection", "withdraw", "band", "--note", "überholt", "--basis-version", "1") == 2
    with pytest.raises(KnowledgeError, match="look at it again"):
        fresh(root).withdraw("band", note="überholt", actor="anna", basis=1)
    assert [v["status"] for v in fresh(root).versions("band")] == ["approved", "approved"]  # nothing withdrawn
    done = post(c, "/sammlung/band/zurueckziehen", c.get("/sammlung/band").text, note="überholt",
                basis_version="2")
    assert done.status_code in (200, 303)
    assert [v["status"] for v in fresh(root).versions("band")] == ["approved", "withdrawn"]


def test_the_page_of_a_collection_shows_one_version_throughout(root, made, monkeypatch):
    """Finding 2: a version saved between the readings of the page does not mix into it."""
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    real, done = Collections.version, []

    def then_another_is_saved(self, slug, number=None):
        found = real(self, slug, number)
        if not done:
            done.append(True)
            fresh(root).save(slug, [("eigen", 1)], actor="jutta", title="Nur noch ein Teil")  # version 2, a draft
        return found
    monkeypatch.setattr(Collections, "version", then_another_is_saved)
    page = client(root, LIBRARY).get("/sammlung/band")
    monkeypatch.undo()
    text = shown(page.text)
    assert done == [True] and page.status_code == 200
    assert "Fassung 1" in text and "Kostenfragen" in text and "Nur noch ein Teil" not in text
    # the approval, the parts and their state are those of version 1, not of the draft saved meanwhile
    assert RELEASE in text and "Diese Fassung ist nicht freigegeben" not in text
    assert text.count("freigegeben, ohne Hindernis") == 2
    assert 'name="basis_version" value="1"' in page.text and 'name="basis_version" value="2"' not in page.text


def test_the_overview_tells_the_recorded_status_from_an_approval_that_holds(root, made, capsys):
    """Finding 3: a collection affected through one of its parts is not listed as approved without more."""
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    collections.create("kurz", title="Kurzdossier", kind="dossier", actor="jutta")
    collections.save("kurz", [("eigen", 1)], actor="jutta")
    collections.approve("kurz", purpose=RELEASE, actor="anna")
    collections.create("entwurf", title="Entwurf", kind="dossier", actor="jutta")
    collections.save("entwurf", [("eigen", 1)], actor="jutta")
    c = client(root, LIBRARY)
    assert shown(c.get("/sammlungen").text).count("freigegeben, Freigabe gilt") == 2
    revoke(root, record)
    listed = {x["slug"]: x["latest"] for x in fresh(root).collections()}
    assert {k: (v["status"], v["holds"]) for k, v in listed.items()} == {
        "band": ("approved", False), "kurz": ("approved", True), "entwurf": ("draft", None)}
    text = shown(c.get("/sammlungen").text)
    assert text.count("Freigabe gilt nicht mehr") == 1 and text.count("freigegeben, Freigabe gilt") == 1
    capsys.readouterr()
    assert cli(root, "collection", "list") == 0
    out = capsys.readouterr().out
    assert "band (buch)" in out and "approved (Freigabe gilt nicht mehr)" in out
    assert "approved (Freigabe gilt)" in out and "draft, 1 Teile" in out


@pytest.mark.parametrize("stricter", ["the sharing workspace", "this workspace", "no level any more"])
def test_a_protection_level_made_stricter_marks_exports_of_articles_and_collections(root, made, tmp_path, stricter):
    """Finding 4: what was handed on under a level that no longer holds is recognisably affected."""
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    collections.export("band", tmp_path / "band", purpose=RELEASE, actor="jutta")
    _, articles = library(root)
    for slug in ("geteilt", "eigen"):
        Exporter(articles).export(slug, tmp_path / slug, purpose=RELEASE, actor="jutta")
    manifest = json.loads((tmp_path / "band" / "manifest.json").read_text())
    assert [p["protection"] for p in manifest["parts"]] == ["standard", "standard"]
    assert json.loads((tmp_path / "eigen" / "manifest.json").read_text())["protection"] == "standard"
    assert all(e["holds"] for e in Exporter(articles).exports()) and fresh(root).exports()[0]["holds"]
    if stricter == "the sharing workspace":
        WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    elif stricter == "this workspace":
        WorkspaceRegistry(root).set_protection(LIBRARY, "keine_externe_ki", actor="jutta")
    else:
        manifest_file = context(root, LIBRARY).directory / "workspace.json"
        data = json.loads(manifest_file.read_text())
        data.pop("protection")
        manifest_file.write_text(json.dumps(data))
    _, articles = library(root)
    single = {e["slug"]: e for e in Exporter(articles).exports()}
    hit = {"the sharing workspace": {"geteilt"}}.get(stricter, {"geteilt", "eigen"})  # only what the share reaches
    assert {slug for slug, e in single.items() if not e["holds"]} == hit
    assert all("protection level" in " ".join(single[slug]["affected"]) for slug in hit)
    [exported] = fresh(root).exports()
    assert not exported["holds"]
    assert {p["article"] for p in exported["parts"] if p["affected"]} == hit
    assert "protection level" in " ".join(exported["affected"])
    if stricter == "the sharing workspace":  # the passage that cites the share is named
        assert single["geteilt"]["passages"] == [{"position": 2, "claims": [], "marks": [],
                                                  "shares": [record["uid"]]}]
    page = shown(client(root, LIBRARY).get("/sammlung/band").text)
    assert "betroffen" in page and "Schutzstufe" in page


# -- what the faster reading left out is still checked ---------------------------------------------------------------
# In c487f2c three readings were dropped: the article's full approval per part in the export preflight (left to the
# article's own preflight), the collection's full approval in the list of exports (left to each part's check), and
# the repeated reading of a part per purpose. Each case below must be refused or marked as before.

CASES = ["share revoked", "part withdrawn", "text of a part changed", "part approved for another purpose only",
         "no protection level", "claim of a part not usable"]


def spoil(root, made, case):
    record, claim = made["ready"]["record"], made["ready"]["claim"]
    knowledge = store_of(root, LIBRARY)
    if case == "share revoked":
        revoke(root, record)
        return 1
    if case == "part withdrawn":
        library(root)[1].set_status("eigen", "withdrawn", actor="anna", note="überholt")
    elif case == "text of a part changed":
        with sqlite3.connect(knowledge.path) as db:  # as after a wording was erased from the stored version
            db.execute("DROP TRIGGER IF EXISTS article_versions_fixed")   # K2: only an erasure record may change it
            db.execute("UPDATE article_versions SET sha256 = ? WHERE article = (SELECT id FROM articles WHERE "
                       "slug = 'eigen')", ("f" * 64,))
    elif case == "part approved for another purpose only":
        with sqlite3.connect(knowledge.path) as db:  # the article's approval is for another purpose than recorded
            db.execute("DROP TRIGGER IF EXISTS article_events_fixed")
            db.execute("UPDATE article_events SET purpose = ? WHERE status = 'approved' AND version = (SELECT v.id "
                       "FROM article_versions v JOIN articles a ON a.id = v.article WHERE a.slug = 'eigen')",
                       (OTHER,))
    elif case == "no protection level":
        manifest_file = context(root, LIBRARY).directory / "workspace.json"
        data = json.loads(manifest_file.read_text())
        data.pop("protection")
        manifest_file.write_text(json.dumps(data))
        return None  # every part
    else:
        knowledge.block("claim", claim, reason="privacy", actor="jutta")
    return 2


@pytest.mark.parametrize("case", CASES)
def test_every_way_a_part_fails_still_stops_preflight_and_export_and_marks_exports(root, made, tmp_path, case):
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    collections.export("band", tmp_path / "vorher", purpose=RELEASE, actor="jutta")
    position = spoil(root, made, case)
    collections = fresh(root)
    check = collections.preflight("band", purpose=RELEASE)
    assert check["obstacles"]
    if position:
        assert all(o.startswith(f"part {position} (") for o in check["obstacles"]), check["obstacles"]
    with pytest.raises(ExportError):
        collections.export("band", tmp_path / "danach", purpose=RELEASE, actor="jutta")
    assert not (tmp_path / "danach").exists() and not [p for p in tmp_path.iterdir() if p.name.startswith(".")]
    assert len(rows(library(root)[0].path, "SELECT 1 FROM collection_exports")) == 1
    [exported] = collections.exports("band")
    assert not exported["holds"]
    assert [p["position"] for p in exported["parts"] if p["affected"]] == ([position] if position else [1, 2])
    if case != "no protection level":  # (the level is no matter of the approval; it stops every way out)
        assert not collections.approval("band")["holds"]
        assert {p["position"] for p in collections.problems("band", purpose=RELEASE)} == {position}


def test_several_purposes_are_each_judged_from_one_reading_of_the_parts(root, made, monkeypatch):
    """One reading of a part serves every purpose, and each purpose still gets its own answer."""
    record, claim, collections = book(root, made)
    _, articles = library(root)
    articles.set_status("eigen", "approved", actor="anna", purpose=OTHER)  # only ``eigen`` has the second purpose
    collections = fresh(root)
    collections.approve("band", purpose=RELEASE, actor="anna")
    knowledge, _ = library(root)
    with sqlite3.connect(knowledge.path) as db:  # a second approval of the collection its parts do not carry
        db.execute("INSERT INTO collection_events (version, status, purpose, version_sha256, at, actor) "
                   "SELECT version, status, ?, version_sha256, at, actor FROM collection_events", (OTHER,))
    read = []
    real = Articles.approval
    monkeypatch.setattr(Articles, "approval", lambda self, slug, number=None: read.append(slug) or real(
        self, slug, number))
    approval = fresh(root).approval("band")
    monkeypatch.undo()
    assert sorted(read) == ["eigen", "geteilt"]  # each part once, for both purposes
    by_purpose = {a["purpose"]: a for a in approval["approvals"]}
    assert by_purpose[RELEASE]["holds"] and not by_purpose[OTHER]["holds"] and not approval["holds"]
    assert [(p["position"], p["code"]) for p in by_purpose[OTHER]["problems"]] == [(1, "part_other_purpose")]
    # and the export for the purpose a part lacks is refused by that part's own preflight
    check = fresh(root).preflight("band", purpose=OTHER)
    assert check["obstacles"] and all(o.startswith("part 1 (geteilt") for o in check["obstacles"])


# == second review of PR #184 (c53d5c8) ==============================================================================

@pytest.mark.parametrize("stricter", ["the sharing workspace", "this workspace"])
@pytest.mark.parametrize("what", ["article", "collection"])
def test_a_level_made_stricter_while_an_export_is_written_stops_it(root, made, monkeypatch, tmp_path, what, stricter):
    """The level in the manifest is read when the manifest is written. Made stricter after that and before the
    export is recorded, the export must not go out with the earlier level in its manifest."""
    record, claim, collections = book(root, made)
    collections.approve("band", purpose=RELEASE, actor="anna")
    real, done = Exporter._described, []

    def then_the_level_changes(self, slug, raw, check, purpose):
        found = real(self, slug, raw, check, purpose)
        if not done:
            done.append(found["protection"])
            WorkspaceRegistry(root).set_protection("fall" if stricter == "the sharing workspace" else LIBRARY,
                                                   "keine_externe_ki", actor="jutta")
        return found
    monkeypatch.setattr(Exporter, "_described", then_the_level_changes)
    out = tmp_path / "aus"
    with pytest.raises(ExportError, match="protection level changed"):
        if what == "article":
            Exporter(library(root)[1]).export("geteilt", out, purpose=RELEASE, actor="jutta")
        else:
            collections.export("band", out, purpose=RELEASE, actor="jutta")
    monkeypatch.undo()
    assert done == ["standard"] and not out.exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".")]
    knowledge, articles = library(root)
    assert rows(knowledge.path, "SELECT (SELECT count(*) FROM exports) + (SELECT count(*) FROM collection_exports)") \
        == [(0,)]
    # exported again, the manifest states the level that holds
    if what == "article":
        Exporter(articles).export("geteilt", out, purpose=RELEASE, actor="jutta")
        assert json.loads((out / "manifest.json").read_text())["protection"] == "keine_externe_ki"
        assert Exporter(articles).exports()[0]["holds"]
    else:
        fresh(root).export("band", out, purpose=RELEASE, actor="jutta")
        levels = [p["protection"] for p in json.loads((out / "manifest.json").read_text())["parts"]]
        assert levels == (["keine_externe_ki", "standard"] if stricter == "the sharing workspace"
                          else ["keine_externe_ki", "keine_externe_ki"])
        assert fresh(root).exports()[0]["holds"]


def test_on_the_command_line_a_version_is_bound_when_it_is_named(root, made, capsys):
    """ADR-078: ``--basis-version`` binds a command to the version named; without it the command acts on the
    latest version, as the article commands do. The Redaktion always sends the version its page showed."""
    record, claim, collections = book(root, made)
    collections.save("band", [("eigen", 1)], actor="jutta")  # version 2
    for command in (("approve", "--purpose", RELEASE), ("withdraw", "--note", "überholt"),
                    ("save", "--part", "geteilt")):
        assert cli(root, "collection", command[0], "band", *command[1:], "--basis-version", "1") == 2
    assert [v["status"] for v in fresh(root).versions("band")] == ["draft", "draft"]
    assert cli(root, "collection", "approve", "band", "--purpose", RELEASE, "--basis-version", "2") == 0
    assert cli(root, "collection", "withdraw", "band", "--note", "überholt") == 0  # no version named: the latest
    assert [v["status"] for v in fresh(root).versions("band")] == ["draft", "withdrawn"]
    c = client(root, LIBRARY)
    for path, fields in (("/sammlung/band/freigeben", {"purpose": RELEASE}), ("/sammlung/band/zurueckziehen",
                                                                             {"note": "x"})):
        assert post(c, path, c.get("/sammlung/band").text, **fields).status_code == 400  # no version: refused

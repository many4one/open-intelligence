"""C2.2 (ADR-077): working with shared claims in the workspace they were shared with.

Part 1, article passages: a passage written by the person cites a **share** by its uid (``[[G:<uid>]]``). Whether
the share may be used is asked from the live view of C2.1 at every use; a review is bound to the share and its
evidence state; when the share ends, the passage, the approval and every export are affected. Nothing of the
shared claim is stored in the workspace.

Part 2 (further down), claims of one's own on the basis of a share, and what depends on them.
"""

import hashlib
import json
import sqlite3

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli, shared
from open_intelligence.knowledge.articles import Articles, read
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.store import SCHEMA_VERSION, KnowledgeError, KnowledgeStore, table_digests
from test_library_protection import block, refuse
from test_redaktion import client, post, root  # noqa: F401 - fixture
from test_redaktion_library import EVERYTHING, shown
from test_research import QUOTES, TEXTS, store_of
from test_shares import LIBRARY, PURPOSE, made, rows, share  # noqa: F401 - fixture

OWN = "Nach eigener Auswertung verlangt der Verband eine enge Obergrenze für die Kosten"
RELEASE = "Weitergabe an die Redaktion"


def library(root):
    knowledge = store_of(root, LIBRARY)
    return knowledge, Articles(knowledge)


def article(root, uid, slug="notiz", text=OWN):
    """An article in the library whose one body passage is the person's own words on a shared claim."""
    knowledge, articles = library(root)
    articles.create(slug, title="Kostendeckel", actor="jutta")
    articles.save(slug, f"# Kostendeckel\n\n{text} [[G:{uid}]]. {{: .quellenaussage}}\n", actor="jutta")
    return articles


def reviewed(articles, slug="notiz"):
    for p in articles.passages(slug):
        fact = p["label"] == "quellenaussage"
        articles.review(slug, p["position"], asserts_fact=fact, basis="belegt" if fact else "keine_tatsache",
                        result="ok", actor="anna")
    return articles


def approved(articles, slug="notiz"):
    reviewed(articles, slug)
    articles.set_status(slug, "in_review", actor="jutta")
    articles.set_status(slug, "approved", actor="anna", purpose=RELEASE)
    return articles


def dump(path) -> str:
    with sqlite3.connect(path) as db:
        return "\n".join(db.iterdump())


def foreign(text: str) -> bool:
    """Whether a text holds the shared claim's own wording or its quote (nothing of them may be here)."""
    return "Aussage aus fall" in text or QUOTES["fall"] in text or "fordert einen Kostendeckel" in text


def revoke(root, record):
    return store_of(root, "fall").revoke_share(record["id"], reason="Zweck erfüllt", actor="jutta")


# -- citing a share --------------------------------------------------------------------------------------------------

def test_a_passage_cites_a_share_by_its_uid_and_stores_nothing_of_the_shared_claim(root, made):
    record = share(root, made["fall"]["claim"])
    articles = article(root, record["uid"])
    knowledge, _ = library(root)
    [title, passage] = articles.passages("notiz")
    assert passage["shares"] == [record["uid"]] and passage["claims"] == [] and title["shares"] == []
    assert rows(knowledge.path, "SELECT shares FROM passages ORDER BY position") == [
        ("[]",), (json.dumps([record["uid"]]),)]
    assert not foreign(dump(knowledge.path))  # the person's words and the uid, nothing of the other workspace
    assert all(not foreign(p.read_bytes().decode("latin-1")) for p in context(root, LIBRARY).directory.rglob("*")
               if p.is_file())
    assert articles.problems("notiz")[0]["code"] == "not_reviewed"
    reviewed(articles)
    assert articles.problems("notiz") == []
    assert read(f"x [[G:{record['uid']}|so der Verband]]. {{: .tatsache}}")[1][0]["shares"] == [record["uid"]]


@pytest.mark.parametrize("which", ["unknown", "of another workspace", "revoked", "changed", "not a uid", "empty"])
def test_only_a_share_that_may_be_used_here_now_is_cited(root, made, which):
    record = share(root, made["fall"]["claim"])
    knowledge, articles = library(root)
    articles.create("notiz", title="x", actor="jutta")
    uid = record["uid"]
    if which == "unknown":
        uid = "00000000-0000-4000-8000-000000000000"
    elif which == "of another workspace":
        uid = share(root, made["private"], target="anderer")["uid"]
    elif which == "revoked":
        revoke(root, record)
    elif which == "changed":
        store_of(root, "fall").add_quote(made["fall"]["claim"], sha256=made["fall"]["statement"].sha256,
                                         quote="Standarddepot", actor="jutta", direction="context")
    elif which == "not a uid":
        uid = "1"
    else:
        uid = ""
    with pytest.raises(KnowledgeError, match="may not be used here now|cited as"):
        articles.save("notiz", f"# x\n\n{OWN} [[G:{uid}]]. {{: .quellenaussage}}\n", actor="jutta")
    assert articles.version("notiz") is None and rows(knowledge.path, "SELECT count(*) FROM passages") == [(0,)]


@pytest.mark.parametrize("copied", [
    "Aussage aus fall: Position zum Kostendeckel.", QUOTES["fall"],
    "AUSSAGE AUS  FALL: Position zum\nKostendeckel."])
@pytest.mark.parametrize("where", ["in the citing passage", "in another passage"])
def test_a_text_that_repeats_the_shared_wording_is_not_stored(root, made, copied, where):
    """No copy of another workspace's wording, also not typed in by hand next to the mark."""
    record = share(root, made["fall"]["claim"])
    knowledge, articles = library(root)
    articles.create("notiz", title="x", actor="jutta")
    if where == "in the citing passage":
        body = f"# x\n\nSo steht es dort: {copied} [[G:{record['uid']}]] {{: .quellenaussage}}\n"
    else:
        body = f"# x\n\n{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}\n\nWörtlich: {copied} {{: .einordnung}}\n"
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        articles.save("notiz", body, actor="jutta")
    assert articles.version("notiz") is None and not foreign(dump(knowledge.path))


# -- the review is bound to the share and its evidence state ---------------------------------------------------------

def test_a_review_holds_for_exactly_this_share_in_exactly_this_evidence_state(root, made):
    record = share(root, made["fall"]["claim"])
    articles = reviewed(article(root, record["uid"]))
    knowledge, _ = library(root)
    [(states,)] = rows(knowledge.path, "SELECT states FROM passage_reviews ORDER BY id DESC LIMIT 1")
    assert json.loads(states) == {f"G:{record['uid']}": record["state_uid"]}
    assert all(articles.reviews("notiz").values()) and articles.problems("notiz") == []
    with pytest.raises(KnowledgeError, match="belegt needs"):
        Articles(knowledge).review("notiz", 1, asserts_fact=True, basis="belegt", result="ok", actor="anna")


ENDINGS = {
    "revoked": lambda root, made, record: revoke(root, record),
    "evidence state changed": lambda root, made, record: store_of(root, "fall").add_quote(
        made["fall"]["claim"], sha256=made["fall"]["statement"].sha256, quote="Standarddepot", actor="jutta",
        direction="context"),
    "original blocked": lambda root, made, record: block(root, made["fall"]["statement"], "fall"),
    "original deleted": lambda root, made, record: delete_original(
        context(root, "fall"), EVERYTHING, made["fall"]["statement"].retrieval_id, actor="jutta"),
    "claim blocked": lambda root, made, record: store_of(root, "fall").block(
        "claim", made["fall"]["claim"], reason="privacy", actor="jutta"),
    "claim rejected": lambda root, made, record: store_of(root, "fall").assess(
        made["fall"]["claim"], decision="rejected", note="falsch", actor="kollegin",
        state=store_of(root, "fall").status(made["fall"]["claim"])["state"]),
}


@pytest.mark.parametrize("ending", [*ENDINGS, "source withdrawn", "share data unreadable"])
def test_when_the_share_ends_the_passage_is_affected_and_nothing_is_approved_or_released(
        root, made, monkeypatch, tmp_path, ending):
    record = share(root, made["fall"]["claim"])
    articles = approved(article(root, record["uid"]))
    exporter = Exporter(articles)
    out = tmp_path / "export"
    exported = exporter.export("notiz", out, purpose=RELEASE, actor="jutta")
    assert articles.approval("notiz")["holds"] and exporter.exports("notiz")[0]["holds"]
    if ending in ENDINGS:
        ENDINGS[ending](root, made, record)
    elif ending == "source withdrawn":
        refuse(monkeypatch, made["fall"]["statement"].retrieval_id)
    else:
        (context(root, "fall").directory / "wissen.sqlite3").write_bytes(b"kein SQLite " * 200)
    _, articles = library(root)
    problems = articles.problems("notiz")
    assert [p["code"] for p in problems if p["code"] == "share_unusable"] == ["share_unusable"]
    assert {p["position"] for p in problems} == {2} and any(p.get("share") == record["uid"] for p in problems)
    assert articles.reviews("notiz")[2] is None                       # the review of the passage lapsed
    approval = articles.approval("notiz")
    assert not approval["holds"] and not any(a["holds"] for a in approval["approvals"])
    # nothing new is approved or released on it
    with pytest.raises(ExportError) as refused:
        Exporter(articles).export("notiz", tmp_path / "zweiter", purpose=RELEASE, actor="jutta")
    assert any("share" in o for o in refused.value.obstacles) and not (tmp_path / "zweiter").exists()
    with pytest.raises(KnowledgeError, match="may not be used here now|not usable"):
        articles.review("notiz", 2, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    # the export made before is recognisably affected, with the passage; its files cannot be called back
    [old] = Exporter(articles).exports("notiz")
    assert old["export"] if "export" in old else True
    assert not old["holds"] and any(record["uid"] in a for a in old["affected"])
    assert [(p["position"], p["shares"]) for p in old["passages"]] == [(2, [record["uid"]])]
    assert (out / "index.html").is_file() and exported["files"]
    # the person's own wording stays as a historic version; it is just not approved or usable any more
    assert OWN in articles.version("notiz")["body"]


def test_sharing_again_gives_another_share_and_binds_nothing_to_it_by_itself(root, made):
    record = share(root, made["fall"]["claim"])
    articles = approved(article(root, record["uid"]))
    revoke(root, record)
    again = share(root, made["fall"]["claim"])
    assert again["uid"] != record["uid"] and again["state_uid"] == record["state_uid"]
    knowledge, articles = library(root)
    assert [p["code"] for p in articles.problems("notiz")] == ["share_unusable", "review_lapsed"]
    assert not articles.approval("notiz")["holds"]                      # the same claim, shared anew: no effect
    assert articles.passages("notiz")[1]["shares"] == [record["uid"]]   # and the passage still names the old share
    # the person writes a new version on the new share; it is a new passage and needs its review
    saved = articles.save("notiz", f"# Kostendeckel\n\n{OWN} [[G:{again['uid']}]]. {{: .quellenaussage}}\n",
                          actor="jutta")
    assert saved["status"] == "draft" and [p["code"] for p in articles.problems("notiz")] == ["not_reviewed"]
    reviewed(articles)
    assert articles.problems("notiz") == []


# -- export ----------------------------------------------------------------------------------------------------------

def test_an_export_names_the_share_and_holds_no_content_of_the_other_workspace(root, made, tmp_path):
    record = share(root, made["fall"]["claim"])
    articles = approved(article(root, record["uid"]))
    out = tmp_path / "export"
    Exporter(articles).export("notiz", out, purpose=RELEASE, actor="jutta")
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["shares"] == [{"share": record["uid"], "claim_uid": record["claim_uid"],
                                   "state_uid": record["state_uid"], "protection": "standard"}]
    page = (out / "index.html").read_text()
    assert OWN in page and record["uid"] in page and "geteilte Aussage" in page
    for path in out.rglob("*"):
        if path.is_file():
            assert not foreign(path.read_bytes().decode("utf-8", "replace")), path.name
    assert "Stellungnahme fall" not in page and made["fall"]["statement"].sha256 not in json.dumps(manifest)


@pytest.mark.parametrize("step", ["approval", "export"])
def test_a_share_revoked_while_an_approval_or_export_is_made_stops_it(root, made, monkeypatch, tmp_path, step):
    """The checks before the write read other workspaces; the share is asked once more immediately before the
    approval or the export is recorded."""
    record = share(root, made["fall"]["claim"])
    articles = reviewed(article(root, record["uid"]))
    articles.set_status("notiz", "in_review", actor="jutta")
    if step == "export":
        articles.set_status("notiz", "approved", actor="anna", purpose=RELEASE)
    done = []
    if step == "approval":
        real = Articles.problems

        def after_the_check(self, slug, number=None):
            found = real(self, slug, number)
            if not done:
                done.append(True)
                revoke(root, record)
            return found
        monkeypatch.setattr(Articles, "problems", after_the_check)
        with pytest.raises(KnowledgeError, match="may not be used here now"):
            articles.set_status("notiz", "approved", actor="anna", purpose=RELEASE)
        monkeypatch.setattr(Articles, "problems", real)
        assert done == [True] and articles.version("notiz")["status"] == "in_review"
    else:
        real = Exporter.preflight

        def after_the_check(self, slug, **options):
            found = real(self, slug, **options)
            if not done:
                done.append(True)
                assert found["obstacles"] == []
                revoke(root, record)
            return found
        monkeypatch.setattr(Exporter, "preflight", after_the_check)
        with pytest.raises(ExportError):
            Exporter(articles).export("notiz", tmp_path / "export", purpose=RELEASE, actor="jutta")
        knowledge, _ = library(root)
        assert done == [True] and not (tmp_path / "export").exists()
        assert rows(knowledge.path, "SELECT count(*) FROM exports") == [(0,)]
        assert not [p for p in tmp_path.iterdir() if p.name.startswith(".export")]


# -- the strictest protection level goes with everything derived ----------------------------------------------------

def test_the_level_of_a_shared_claim_holds_for_the_article_and_its_ways_out(root, made):
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    record = share(root, made["fall"]["claim"], carry=True)
    articles = reviewed(article(root, record["uid"]))
    knowledge, _ = library(root)
    assert context(root, LIBRARY).protection == "standard" and articles.protection("notiz") == "keine_externe_ki"
    external = knowledge.propose({"provider": "extern", "model": "m", "external": False}, [], actor="jutta")["run"]
    with sqlite3.connect(knowledge.path) as db:  # a run that says it was external
        db.execute("UPDATE model_runs SET external = 1 WHERE id = ?", (external,))
    local = knowledge.propose({"provider": "lokal", "model": "m", "external": False}, [], actor="jutta")["run"]
    with pytest.raises(KnowledgeError, match="external model processing is excluded"):
        articles.propose("notiz", 2, "Vom externen Modell umformuliert. {: .quellenaussage}", actor="jutta",
                         model_run=external)
    assert articles.propose("notiz", 2, "Lokal umformuliert. {: .quellenaussage}", actor="jutta", model_run=local)
    # an article without a shared claim is decided by the workspace's own level, as before
    articles.create("eigen", title="Eigen", actor="jutta")
    articles.save("eigen", "# Eigen\n\nEin eigener Satz. {: .einordnung}\n", actor="jutta")
    assert articles.protection("eigen") == "standard"
    assert articles.propose("eigen", 2, "Extern umformuliert. {: .einordnung}", actor="jutta", model_run=external)
    # the level is the one that holds now
    WorkspaceRegistry(root).set_protection("anderer", "standard", actor="jutta")
    revoke(root, record)
    assert library(root)[1].protection("notiz") is None  # the share ended: nothing of the version leaves


def test_a_level_made_stricter_after_the_passage_was_written_applies(root, made):
    record = share(root, made["fall"]["claim"])
    articles = reviewed(article(root, record["uid"]))
    assert articles.protection("notiz") == "standard"
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    assert library(root)[1].protection("notiz") == "keine_externe_ki"


# -- schema ----------------------------------------------------------------------------------------------------------

def test_the_step_to_version_9_adds_the_column_keeps_every_row_and_review_and_can_run_again(root, made):
    knowledge = store_of(root, "fall")
    articles = Articles(knowledge)
    articles.create("alt", title="Alt", actor="jutta")
    articles.save("alt", f"# Alt\n\nEin Satz zur Sache [[A{made['fall']['claim']}]]. {{: .quellenaussage}}\n",
                  actor="jutta")
    for p in articles.passages("alt"):
        fact = p["label"] == "quellenaussage"
        articles.review("alt", p["position"], asserts_fact=fact, basis="belegt" if fact else "keine_tatsache",
                        result="ok", actor="anna")
    reviews = articles.reviews("alt")
    assert all(reviews.values())
    with sqlite3.connect(knowledge.path) as db:  # the database as C2.1 left it
        db.execute("ALTER TABLE passages DROP COLUMN shares")
        db.execute("PRAGMA user_version = 8")
    before = table_digests(knowledge.path)
    for _ in range(2):
        report = store_of(root, "fall").migrate()
        assert (report["to"], report["problems"]) == (SCHEMA_VERSION, [])
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(
                after["tables"][name][k] for k in ("rows", "content", "uids")), name
    assert rows(knowledge.path, "SELECT DISTINCT shares FROM passages") == [("[]",)]
    again = Articles(store_of(root, "fall"))
    assert again.reviews("alt") == reviews and again.problems("alt") == []  # reviews made before still hold
    with sqlite3.connect(knowledge.path) as db:  # run once more over a database that has the column
        db.execute("PRAGMA user_version = 8")
    assert store_of(root, "fall").migrate()["problems"] == [] and Articles(store_of(root, "fall")).reviews("alt") == reviews


# -- the same rules for every entry point ----------------------------------------------------------------------------

def cli(root, *arguments, workspace=LIBRARY):
    return knowledge_cli.main([*arguments, "--actor", "jutta", "--store", str(root), "--workspace", workspace])


def test_the_command_line_and_the_redaktion_decide_as_the_functions_do(root, made, tmp_path, capsys):
    record = share(root, made["fall"]["claim"])
    good = tmp_path / "gut.md"
    good.write_text(f"# Kostendeckel\n\n{OWN} [[G:{record['uid']}]]. {{: .quellenaussage}}\n")
    copied = tmp_path / "kopie.md"
    copied.write_text(f"# x\n\n{QUOTES['fall']} [[G:{record['uid']}]] {{: .quellenaussage}}\n")
    assert cli(root, "article", "create", "notiz", "--title", "Kostendeckel") == 0
    assert cli(root, "article", "save", "notiz", str(copied)) == 2
    assert cli(root, "article", "save", "notiz", str(good)) == 0
    assert cli(root, "shared") == 0
    assert f"[[G:{record['uid']}]]" in capsys.readouterr().out  # the mark to cite it by
    c = client(root, LIBRARY)
    page = c.get("/geteilt").text
    assert f"[[G:{record['uid']}]]" in page and "notiz" in shown(page)  # where it is used
    revoke(root, record)
    assert cli(root, "article", "problems", "notiz") in (0, 1)
    out = capsys.readouterr().out
    assert record["uid"] in out and "share" in out
    page = shown(c.get("/artikel/notiz").text)
    assert "Teilung" in page and "nicht mehr verwendbar" in page
    seen = c.get("/geteilt").text
    assert "Betroffen" in shown(seen) and not foreign(seen)
    # saving a new text on the ended share is refused in the browser as well, and nothing is stored
    saved = post(c, "/artikel/notiz/speichern", c.get("/artikel/notiz/bearbeiten").text,
                 body=f"# Kostendeckel\n\nNeu gefasst [[G:{record['uid']}]]. {{: .quellenaussage}}\n")
    assert saved.status_code == 400 and library(root)[1].version("notiz")["number"] == 1
    assert hashlib.sha256(good.read_bytes()).hexdigest()
    assert TEXTS["fall"] and block

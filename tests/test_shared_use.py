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
import uuid

import pytest

from open_intelligence.data import output  # K2: the deletion identity taken before a run

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.cli_common import context
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli, shared
from open_intelligence.knowledge.articles import Articles, read
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.store import SCHEMA_VERSION, UID_PATTERN, KnowledgeError, KnowledgeStore, table_digests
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
    external = knowledge.propose({"provider": "extern", "model": "m", "external": False}, [], actor="jutta", since=output.begin(knowledge.ctx))["run"]
    with sqlite3.connect(knowledge.path) as db:  # a run that says it was external
        db.execute("UPDATE model_runs SET external = 1 WHERE id = ?", (external,))
    local = knowledge.propose({"provider": "lokal", "model": "m", "external": False}, [], actor="jutta", since=output.begin(knowledge.ctx))["run"]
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


def without_erasure_schema(db) -> None:
    """The database as it was before schema version 14 (K2): no erasure records and none of their triggers. A test
    that builds an older database from a current one (or a table without its constraints) takes them out first,
    since they name the tables it drops or changes; the migration makes them again."""
    from open_intelligence.knowledge import erasure
    for name in erasure.triggers(db):
        db.execute(f"DROP TRIGGER IF EXISTS {name}")
    db.execute("DROP TABLE IF EXISTS erasures")
    db.execute("DROP TABLE IF EXISTS erasure_guard")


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
        without_erasure_schema(db)                 # K2 (schema 14) came later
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


# == part 2: own claims on the basis of a share, and what depends on them (ADR-077) ==================================

OWN_TEXT = "Eigene Einordnung: Die Branche ist in der Frage der Kosten uneins."
ON_CLAIM = "Wie unsere Einordnung zeigt, bleibt die Kostenfrage in der Branche strittig"


def own_claim(root, workspace=LIBRARY, text=OWN_TEXT, source="anderer"):
    """A usable claim of ``workspace`` in its own words, with its own evidence (a public statement it holds)."""
    from test_research import connector_original, indexed
    mark = hashlib.sha256(f"{workspace}:{text}".encode()).hexdigest()[:8]
    held = indexed(root, connector_original(root, workspace, name=f"papier-eigen-{mark}",
                                            title=f"Eigenes Papier {mark}",
                                            text=f"{TEXTS['dritter']} (Papier {mark})"), workspace)
    knowledge = store_of(root, workspace)
    claim = knowledge.add_claim_with_quote(text, kind="einordnung", rendering="sinngemaess", actor="jutta",
                                           sha256=held.sha256, quote=QUOTES["dritter"])["claim"]
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta", state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"]
    return claim


def based(root, made):
    """The library's own usable claim, on the basis of the share of the claim of ``fall``."""
    record = share(root, made["fall"]["claim"])
    claim = own_claim(root)
    basis = store_of(root, LIBRARY).add_basis(claim, record["uid"], actor="jutta")
    return record, claim, basis


def on_claim(root, claim, slug="einordnung"):
    knowledge, articles = library(root)
    articles.create(slug, title="Kostenfrage", actor="jutta")
    articles.save(slug, f"# Kostenfrage\n\n{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}\n", actor="jutta")
    return articles


def test_a_basis_binds_a_claim_to_a_share_and_its_evidence_state_and_copies_nothing(root, made):
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    assert (basis["claim"], basis["share"], basis["holds"], basis["status"]) == (claim, record["uid"], True, "active")
    assert basis["state_uid"] == record["state_uid"] and basis["actor"] == "jutta" and basis["ended_at"] is None
    assert UID_PATTERN.fullmatch(basis["uid"])
    status = knowledge.status(claim)
    assert (status["basis"], status["basis_protection"], status["usable"]) == ("ok", "standard", True)
    assert [b["share"] for b in status["bases"]] == [record["uid"]]
    assert not foreign(dump(knowledge.path))  # the reference, nothing of what the share says
    with pytest.raises(sqlite3.DatabaseError):  # what a basis names is fixed
        with sqlite3.connect(knowledge.path) as db:
            db.execute("UPDATE claim_bases SET share = 'x'")
    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(knowledge.path) as db:
            db.execute("DELETE FROM claim_bases")


def test_a_basis_is_not_evidence(root, made):
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, LIBRARY)
    bare = knowledge.add_claim("Eine Einordnung ganz ohne eigenen Beleg.", kind="einordnung",
                               rendering="interpretation", actor="jutta")
    before = knowledge.status(bare)
    knowledge.add_basis(bare, record["uid"], actor="jutta")
    after = knowledge.status(bare)
    assert after["basis"] == "ok" and not after["usable"]  # the reference alone makes nothing usable
    for key in ("state", "quote", "support", "corroboration", "finding", "effective_kind"):
        assert after[key] == before[key], key
    assert knowledge.evidence(bare) == []
    with pytest.raises(KnowledgeError, match="not usable now"):  # and it is not shared onward as evidenced
        knowledge.share([bare], "anderer", purpose=PURPOSE, actor="jutta")


@pytest.mark.parametrize("which", ["unknown", "malformed", "other_target", "revoked", "twice", "wording"])
def test_only_a_share_usable_here_now_is_a_basis_and_the_claim_is_in_own_words(root, made, which):
    record = share(root, made["fall"]["claim"])
    claim = own_claim(root)
    knowledge = store_of(root, LIBRARY)
    uid, match = record["uid"], "may not be used here now"
    if which == "unknown":
        uid = str(uuid.uuid4())
    elif which == "malformed":
        uid, match = "../x", "names a share by its uid"
    elif which == "other_target":
        uid = share(root, made["private"], target="anderer")["uid"]
    elif which == "revoked":
        revoke(root, record)
    elif which == "twice":
        knowledge.add_basis(claim, uid, actor="jutta")
        match = "already has share"
    else:
        claim = own_claim(root, text=f"Der Verband {QUOTES['fall']}, sagen wir.")
        match = "repeats the wording"
    with pytest.raises(KnowledgeError, match=match):
        knowledge.add_basis(claim, uid, actor="jutta")
    assert len(rows(knowledge.path, "SELECT 1 FROM claim_bases")) == (1 if which == "twice" else 0)


@pytest.mark.parametrize("how", [*ENDINGS, "source withdrawn", "share data unreadable", "level unset"])
def test_when_the_share_ends_everything_that_rests_on_it_is_affected(root, made, monkeypatch, tmp_path, how):
    """share -> own claim -> passage -> article -> export: each one is affected, by every way a share ends."""
    record, claim, _ = based(root, made)
    articles = approved(on_claim(root, claim), "einordnung")
    knowledge = store_of(root, LIBRARY)
    exporter = Exporter(articles)
    out = exporter.export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
    assert exporter.exports("einordnung")[0]["holds"]
    assert not any(foreign(p.read_text(errors="replace")) for p in (tmp_path / "aus").rglob("*") if p.is_file()), out
    onward = store_of(root, LIBRARY).share([claim], "anderer", purpose=PURPOSE, actor="jutta")[0]
    assert shared.standing(context(root, "anderer"), EVERYTHING, [onward["uid"]])[onward["uid"]]["status"] == "active"
    version = articles.version("einordnung")
    if how in ENDINGS:
        ENDINGS[how](root, made, record)
    elif how == "source withdrawn":
        refuse(monkeypatch, made["fall"]["statement"].retrieval_id)
    elif how == "share data unreadable":
        (context(root, "fall").directory / "wissen.sqlite3").write_bytes(b"kein SQLite " * 200)
    else:  # the sharing workspace has no protection level any more: nothing leaves it
        manifest = context(root, "fall").directory / "workspace.json"
        data = json.loads(manifest.read_text())
        data.pop("protection")
        manifest.write_text(json.dumps(data))
    knowledge, articles = library(root)
    status = knowledge.status(claim)
    assert status["basis"] == "affected" and not status["usable"] and status["basis_protection"] is None
    assert status["quote"] == "verified" and status["support"] == "confirmed"  # its own checks are as they were
    assert not knowledge.usable_claims([claim])
    [problem] = [p for p in articles.problems("einordnung") if p["code"] == "claim_unusable"]
    assert problem["basis"] == "affected" and problem["shares"] == [record["uid"]]
    assert not articles.approval("einordnung")["holds"]
    assert articles.protection("einordnung") is None
    exporter = Exporter(articles)
    assert any(f"A{claim}" in a for a in exporter.exports("einordnung")[0]["affected"])
    assert exporter.preflight("einordnung", purpose=RELEASE)["obstacles"]
    with pytest.raises(ExportError):
        exporter.export("einordnung", tmp_path / "neu", actor="jutta", purpose=RELEASE)
    assert not (tmp_path / "neu").exists() or not list((tmp_path / "neu").iterdir())
    # the claim is no usable basis for anything onward: neither a new share nor the one already given
    with pytest.raises(KnowledgeError, match="not usable now"):
        knowledge.share([claim], "anderer", purpose="noch einmal", actor="jutta")
    assert shared.standing(context(root, "anderer"), EVERYTHING, [onward["uid"]])[onward["uid"]]["status"] != "active"
    # what the person wrote stays, as a version of its own, in the same words
    kept = articles.version("einordnung")
    assert (kept["number"], kept["body"]) == (version["number"], version["body"]) and ON_CLAIM in kept["body"]
    assert knowledge.claim(claim)["text"] == OWN_TEXT
    assert not foreign(dump(knowledge.path))
    dependents = articles.dependents()[record["uid"]]
    assert dependents["claims"] == [claim]
    assert [(p["slug"], p["via"]) for p in dependents["passages"]] == [("einordnung", claim)]


def test_ending_the_basis_frees_nothing_and_after_a_persons_decision_reviews_and_exports_do_not_come_back(
        root, made, tmp_path):
    record, claim, basis = based(root, made)
    articles = approved(on_claim(root, claim), "einordnung")
    exporter = Exporter(articles)
    exporter.export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
    revoke(root, record)
    knowledge, articles = library(root)
    with pytest.raises(KnowledgeError, match="must not be empty"):
        knowledge.end_basis(basis["id"], reason="", actor="jutta")
    with pytest.raises(KnowledgeError, match="one line"):
        knowledge.end_basis(basis["id"], reason="zwei\nZeilen", actor="jutta")
    ended = knowledge.end_basis(basis["id"], reason="Teilung widerrufen; die Einordnung steht für sich", actor="jutta")
    assert ended["status"] == "ended" and ended["ended_by"] == "jutta" and not ended["holds"]
    with pytest.raises(KnowledgeError, match="already ended"):
        knowledge.end_basis(basis["id"], reason="noch einmal", actor="jutta")
    status = knowledge.status(claim)
    assert (status["basis"], status["usable"]) == ("ended", False)  # ending the basis frees nothing by itself
    knowledge.release_from_bases(claim, reason="steht auf dem eigenen Papier", actor="anna")
    status = knowledge.status(claim)
    assert (status["basis"], status["usable"]) == ("released", True)  # a person decided, on its own evidence
    # the passage was reviewed for the claim on that basis: it is reviewed again, nothing comes back by itself
    assert "review_lapsed" in {p["code"] for p in articles.problems("einordnung")}
    assert not articles.approval("einordnung")["holds"]
    assert not Exporter(articles).exports("einordnung")[0]["holds"]


def test_sharing_again_makes_no_basis_of_the_new_share(root, made):
    record, claim, basis = based(root, made)
    articles = reviewed(on_claim(root, claim), "einordnung")
    revoke(root, record)
    again = share(root, made["fall"]["claim"])
    assert again["uid"] != record["uid"]
    knowledge, articles = library(root)
    status = knowledge.status(claim)
    assert status["basis"] == "affected" and [b["share"] for b in status["bases"]] == [record["uid"]]
    assert "claim_unusable" in {p["code"] for p in articles.problems("einordnung")}
    # a person names the new share: another basis, and the passage is reviewed again
    knowledge.end_basis(basis["id"], reason="neu geteilt", actor="jutta")
    new = knowledge.add_basis(claim, again["uid"], actor="jutta")
    assert new["id"] != basis["id"]
    assert not knowledge.status(claim)["usable"]  # the earlier basis was ended: a person decides first
    knowledge.release_from_bases(claim, reason="neu geteilt, neu als Grundlage genannt", actor="anna")
    assert knowledge.status(claim)["usable"] and knowledge.status(claim)["basis"] == "ok"
    assert {p["code"] for p in articles.problems("einordnung")} == {"review_lapsed"}
    assert [b["status"] for b in knowledge.bases(claim)] == ["released", "active"]


@pytest.mark.parametrize("step", ["approval", "export"])
def test_a_share_revoked_while_a_dependent_approval_or_export_is_made_stops_it(root, made, monkeypatch, tmp_path,
                                                                                step):
    record, claim, _ = based(root, made)
    articles = reviewed(on_claim(root, claim), "einordnung")
    articles.set_status("einordnung", "in_review", actor="jutta")
    if step == "export":
        articles.set_status("einordnung", "approved", actor="anna", purpose=RELEASE)
    done = []
    real = Articles.problems if step == "approval" else Exporter.preflight

    def after_the_check(self, slug, *args, **options):  # the share is revoked after the checks before the write
        found = real(self, slug, *args, **options)
        if not done:
            done.append(True)
            revoke(root, record)
        return found
    monkeypatch.setattr(Articles if step == "approval" else Exporter, real.__name__, after_the_check)
    if step == "approval":
        with pytest.raises(KnowledgeError, match="may not be used here now"):
            articles.set_status("einordnung", "approved", actor="anna", purpose=RELEASE)
        assert articles.version("einordnung")["status"] == "in_review"
    else:
        with pytest.raises(ExportError):
            Exporter(articles).export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
        assert not (tmp_path / "aus").exists()
        assert rows(library(root)[0].path, "SELECT count(*) FROM exports") == [(0,)]
    assert done == [True]


def test_the_level_of_the_share_goes_with_the_claim_its_passages_and_every_share_onward(root, made):
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    record = share(root, made["fall"]["claim"], carry=True)
    claim = own_claim(root)
    knowledge = store_of(root, LIBRARY)
    knowledge.add_basis(claim, record["uid"], actor="jutta")
    assert context(root, LIBRARY).protection == "standard"
    assert knowledge.status(claim)["basis_protection"] == "keine_externe_ki"
    articles = reviewed(on_claim(root, claim), "einordnung")
    assert articles.protection("einordnung") == "keine_externe_ki"  # through the claim, no share is cited
    run = knowledge.propose({"provider": "lokal", "model": "m", "external": False}, [], actor="jutta", since=output.begin(knowledge.ctx))["run"]
    with sqlite3.connect(knowledge.path) as db:
        db.execute("UPDATE model_runs SET external = 1 WHERE id = ?", (run,))
    with pytest.raises(KnowledgeError, match="external model processing is excluded"):
        articles.propose("einordnung", 2, "Extern umformuliert. {: .einordnung}", actor="jutta", model_run=run)
    # onward: the third workspace is standard as well, so the stricter level must be carried, and it arrives
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    onward = knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta", carry=True)[0]
    there = shared.standing(context(root, "anderer"), EVERYTHING, [onward["uid"]])[onward["uid"]]
    assert (there["status"], there["protection"]) == ("active", "keine_externe_ki")
    # one step further: a claim there on that basis, and its article
    far = own_claim(root, "anderer", text="Dritte Einordnung in ganz eigenen Worten zur Kostenfrage.")
    store_of(root, "anderer").add_basis(far, onward["uid"], actor="jutta")
    assert store_of(root, "anderer").status(far)["basis_protection"] == "keine_externe_ki"
    # a level made stricter later arrives the same way; revoking the first share ends the whole chain
    revoke(root, record)
    assert store_of(root, "anderer").status(far)["basis"] == "affected"
    assert not store_of(root, "anderer").status(far)["usable"]


def test_a_chain_of_shares_that_comes_back_to_itself_is_no_basis(root, made):
    """library claim on a share of ``anderer``, whose claim is on a share of the library's claim: a circle."""
    first = own_claim(root)                                             # the library's claim
    out = store_of(root, LIBRARY).share([first], "anderer", purpose=PURPOSE, actor="jutta")[0]
    there = own_claim(root, "anderer", text="Einordnung des anderen Bereichs in eigenen Worten.")
    store_of(root, "anderer").add_basis(there, out["uid"], actor="jutta")
    back = store_of(root, "anderer").share([there], LIBRARY, purpose=PURPOSE, actor="jutta")[0]
    knowledge = store_of(root, LIBRARY)
    knowledge.add_basis(first, back["uid"], actor="jutta")              # closes the circle
    for workspace, claim in ((LIBRARY, first), ("anderer", there)):
        status = store_of(root, workspace).status(claim)                # the reading ends, and fails closed
        assert status["basis"] == "affected" and not status["usable"]
    for workspace, uid in ((LIBRARY, back["uid"]), ("anderer", out["uid"])):
        assert shared.standing(context(root, workspace), EVERYTHING, [uid])[uid]["status"] != "active"
    basis = knowledge.bases(first)[0]
    knowledge.end_basis(basis["id"], reason="Kreis aufgelöst", actor="jutta")
    knowledge.release_from_bases(first, reason="steht auf dem eigenen Papier", actor="anna")
    assert store_of(root, LIBRARY).status(first)["usable"] and store_of(root, "anderer").status(there)["usable"]


def test_blocking_or_deleting_a_claim_with_a_basis_leaves_no_reason_text_and_ends_its_use(root, made):
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    knowledge.end_basis(basis["id"], reason="GEHEIMER GRUND", actor="jutta")
    knowledge.add_basis(claim, record["uid"], actor="jutta")
    knowledge.block("claim", claim, reason="privacy", actor="jutta", delete=True)
    assert "GEHEIMER GRUND" not in dump(knowledge.path)
    with pytest.raises(KnowledgeError):
        knowledge.add_basis(claim, record["uid"], actor="jutta")
    assert not store_of(root, LIBRARY).usable_claims([claim])


def test_the_step_to_version_10_adds_the_table_keeps_every_row_and_uid_and_can_run_again(root, made):
    record = share(root, made["fall"]["claim"])
    articles = reviewed(article(root, record["uid"]))
    knowledge = store_of(root, LIBRARY)
    reviews = articles.reviews("notiz")
    with sqlite3.connect(knowledge.path) as db:  # the database as the first part of C2.2 left it
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'claim_bases'"
                                  ).fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute("DROP TABLE claim_bases")
        db.execute("PRAGMA user_version = 9")
    before = table_digests(knowledge.path)
    assert "claim_bases" not in before["tables"]
    for _ in range(2):
        report = store_of(root, LIBRARY).migrate()
        assert (report["to"], report["problems"]) == (SCHEMA_VERSION, [])
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(
                after["tables"][name][k] for k in ("rows", "content", "uids")), name
        assert after["tables"]["claim_bases"]["rows"] == 0
    again = Articles(store_of(root, LIBRARY))
    assert again.reviews("notiz") == reviews and again.problems("notiz") == []
    claim = own_claim(root)
    made_basis = store_of(root, LIBRARY).add_basis(claim, record["uid"], actor="jutta")
    with sqlite3.connect(knowledge.path) as db:  # once more over a database that has the table and a row
        db.execute("PRAGMA user_version = 9")
    assert store_of(root, LIBRARY).migrate()["problems"] == []
    assert [b["uid"] for b in store_of(root, LIBRARY).bases(claim)] == [made_basis["uid"]]


def test_bases_follow_the_same_rules_on_the_command_line_and_in_the_redaktion(root, made, capsys):
    record = share(root, made["fall"]["claim"])
    claim = own_claim(root)
    copy = own_claim(root, text=f"Der Verband {QUOTES['fall']}, sagen wir.")
    assert cli(root, "basis", "add", str(copy), record["uid"]) == 2
    assert cli(root, "basis", "add", str(claim), str(uuid.uuid4())) == 2
    assert cli(root, "basis", "add", str(claim), record["uid"]) == 0
    assert cli(root, "basis", "list", str(claim)) == 0
    out = capsys.readouterr().out
    assert record["uid"] in out and "gültig" in out and "belegt ist sie dadurch nicht" in out
    assert cli(root, "show", str(claim)) == 0 and "Grundlage: geteilte Aussage" in capsys.readouterr().out
    on_claim(root, claim)
    c = client(root, LIBRARY)
    page = c.get(f"/aussage/{claim}").text
    assert record["uid"] in page and "nicht belegt" in shown(page)
    refused = post(c, f"/aussage/{copy}/grundlage", c.get(f"/aussage/{copy}").text, teilung=record["uid"])
    assert refused.status_code == 400 and "eigenen Worten" in shown(refused.text)
    seen = shown(c.get("/geteilt").text)
    assert f"A{claim}" in seen and "über Aussage" in seen
    revoke(root, record)
    assert cli(root, "show", str(claim)) == 0
    out = capsys.readouterr().out
    assert "nicht verwendbar" in out and "Grundlage nicht mehr verwendbar" in out
    page = shown(c.get(f"/aussage/{claim}").text)
    assert "Teilung widerrufen" in page and "Grundlage nicht mehr verwendbar" in page
    assert "Diese Aussage nennt eine geteilte Aussage als Grundlage" in page
    seen = c.get("/geteilt").text
    assert "Betroffen" in shown(seen) and f"A{claim}" in shown(seen) and not foreign(seen)
    assert "Grundlage" in shown(c.get("/artikel/einordnung").text)
    [basis] = store_of(root, LIBRARY).bases(claim)
    assert cli(root, "basis", "end", str(basis["id"]), "--reason", "") == 2
    done = post(c, f"/grundlage/{basis['id']}/beenden", c.get(f"/aussage/{claim}").text, grund="Teilung widerrufen")
    assert done.status_code in (200, 303) and not store_of(root, LIBRARY).status(claim)["usable"]
    page = shown(c.get(f"/aussage/{claim}").text)
    assert "Entscheidung offen" in page and "Gilt diese Aussage ohne ihre frühere Grundlage?" in page
    assert cli(root, "show", str(claim)) == 0 and "Entscheidung einer Person offen" in capsys.readouterr().out
    assert cli(root, "basis", "release", str(claim), "--reason", "") == 2
    freed = post(c, f"/aussage/{claim}/grundlage/loesen", c.get(f"/aussage/{claim}").text, grund="eigener Beleg trägt")
    assert freed.status_code in (200, 303) and store_of(root, LIBRARY).status(claim)["usable"]
    assert "Aussage gilt ohne sie" in shown(c.get(f"/aussage/{claim}").text)
    assert cli(root, "basis", "release", str(claim), "--reason", "noch einmal") == 2
    assert cli(root, "basis", "end", str(basis["id"]), "--reason", "noch einmal") == 2


# == review of PR #183 (4e2d71e): three findings, each with a test that fails there ==================================

def test_ending_the_only_basis_does_not_make_the_claim_usable_again(root, made, tmp_path):
    """Finding 1: a claim whose only basis was ended must not become usable by that alone, in no place."""
    record, claim, basis = based(root, made)
    articles = approved(on_claim(root, claim), "einordnung")
    Exporter(articles).export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
    knowledge = store_of(root, LIBRARY)
    knowledge.end_basis(basis["id"], reason="nicht mehr gebraucht", actor="jutta")  # the share itself still stands
    knowledge, articles = library(root)
    status = knowledge.status(claim)
    assert not status["usable"] and status["basis"] == "ended"
    assert status["usable_on_its_own"] and status["support"] == "confirmed"       # its own checks are untouched
    assert not knowledge.usable_claims([claim])
    assert "claim_unusable" in {p["code"] for p in articles.problems("einordnung")}
    assert not articles.approval("einordnung")["holds"]
    assert not Exporter(articles).exports("einordnung")[0]["holds"]
    with pytest.raises(ExportError):
        Exporter(articles).export("einordnung", tmp_path / "neu", actor="jutta", purpose=RELEASE)
    with pytest.raises(KnowledgeError, match="not usable now"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    # the dependency stays on record, whatever happens later, and cannot be rewritten or removed
    [row] = knowledge.bases(claim)
    assert (row["share"], row["state_uid"], row["actor"], row["ended_by"]) == (
        record["uid"], record["state_uid"], "jutta", "jutta")
    assert row["ended_reason"] == "nicht mehr gebraucht" and row["status"] == "ended" and row["released_at"] is None
    for statement in ("DELETE FROM claim_bases", "UPDATE claim_bases SET share = 'x'",
                      "UPDATE claim_bases SET ended_at = NULL, ended_by = NULL, ended_reason = NULL",
                      "UPDATE claim_bases SET level = 'x'"):  # the level of an ended basis is fixed
        with pytest.raises(sqlite3.DatabaseError):
            with sqlite3.connect(knowledge.path) as db:
                db.execute(statement)


def test_only_a_persons_decision_under_stated_conditions_releases_a_claim_from_an_ended_basis(root, made):
    """Finding 1: when a person may decide that a claim stands without its earlier basis, and what is kept."""
    record = share(root, made["fall"]["claim"])
    knowledge = store_of(root, LIBRARY)
    with pytest.raises(KnowledgeError, match="no ended basis"):
        knowledge.release_from_bases(own_claim(root, text="Eine Einordnung ohne jede Grundlage."), reason="x",
                                     actor="anna")
    # a claim without evidence of its own does not stand on its own
    bare = knowledge.add_claim("Eine Einordnung ganz ohne eigenen Beleg.", kind="einordnung",
                               rendering="interpretation", actor="jutta")
    first = knowledge.add_basis(bare, record["uid"], actor="jutta")
    with pytest.raises(KnowledgeError, match="no ended basis"):  # the basis is not ended: nothing to decide
        knowledge.release_from_bases(bare, reason="x", actor="anna")
    knowledge.end_basis(first["id"], reason="beendet", actor="jutta")
    with pytest.raises(KnowledgeError, match="does not stand on its own"):
        knowledge.release_from_bases(bare, reason="soll gelten", actor="anna")
    # an evidenced claim no person decided on does not either
    from test_research import connector_original, indexed
    held = indexed(root, connector_original(root, LIBRARY, name="papier-offen", title="Offenes Papier",
                                            text=TEXTS["dritter"] + " (offen)"), LIBRARY)
    undecided = knowledge.add_claim_with_quote("Noch von niemandem geprüfte Einordnung.", kind="einordnung",
                                               rendering="sinngemaess", actor="jutta", sha256=held.sha256,
                                               quote=QUOTES["dritter"])["claim"]
    second = knowledge.add_basis(undecided, record["uid"], actor="jutta")
    knowledge.end_basis(second["id"], reason="beendet", actor="jutta")
    with pytest.raises(KnowledgeError, match="does not stand on its own"):
        knowledge.release_from_bases(undecided, reason="soll gelten", actor="anna")
    # a usable claim: with a reason, by a named person, recorded once with the evidence state it was made for
    claim = own_claim(root)
    basis = knowledge.add_basis(claim, record["uid"], actor="jutta")
    knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    for reason in ("", "zwei\nZeilen"):
        with pytest.raises(KnowledgeError):
            knowledge.release_from_bases(claim, reason=reason, actor="anna")
    assert not knowledge.status(claim)["usable"]
    [done] = knowledge.release_from_bases(claim, reason="der eigene Beleg trägt die Einordnung", actor="anna")
    assert (done["released_by"], done["released_reason"]) == ("anna", "der eigene Beleg trägt die Einordnung")
    assert done["released_state"] == knowledge.status(claim)["state_uid"] and done["status"] == "released"
    assert (done["share"], done["ended_by"]) == (record["uid"], "jutta")  # the earlier dependency stays on record
    assert knowledge.status(claim)["usable"] and knowledge.status(claim)["basis"] == "released"
    with pytest.raises(KnowledgeError, match="no ended basis"):
        knowledge.release_from_bases(claim, reason="noch einmal", actor="anna")
    for statement in ("DELETE FROM basis_releases", "UPDATE basis_releases SET actor = 'x'",
                      "UPDATE basis_releases SET state_uid = (SELECT uid FROM evidence_states "
                      "WHERE uid != basis_releases.state_uid LIMIT 1)"):  # certainly another state
        with pytest.raises(sqlite3.DatabaseError):  # the decision is never taken back or rewritten
            with sqlite3.connect(knowledge.path) as db:
                db.execute(statement)
    # a basis that is not ended still has to hold: the decision frees from ended bases only
    again = knowledge.add_basis(claim, record["uid"], actor="jutta")
    assert knowledge.status(claim)["basis"] == "ok"
    revoke(root, record)
    assert knowledge.status(claim)["basis"] == "affected" and not knowledge.status(claim)["usable"]
    assert again["id"] != basis["id"]


def test_the_protection_level_of_an_ended_basis_stays_with_the_claim(root, made):
    """Finding 1: releasing a claim from its basis must not lift the level that came with the share."""
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    record = share(root, made["fall"]["claim"], carry=True)
    claim = own_claim(root)
    knowledge = store_of(root, LIBRARY)
    basis = knowledge.add_basis(claim, record["uid"], actor="jutta")
    revoke(root, record)
    knowledge.end_basis(basis["id"], reason="widerrufen", actor="jutta")
    knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    status = knowledge.status(claim)
    assert status["usable"] and status["basis_protection"] == "keine_externe_ki"
    articles = reviewed(on_claim(root, claim), "einordnung")
    assert articles.protection("einordnung") == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")


@pytest.mark.parametrize("copied", ["Aussage aus fall: Position zum Kostendeckel.", QUOTES["fall"],
                                    "AUSSAGE AUS  FALL: Position zum\nKostendeckel."])
@pytest.mark.parametrize("where", ["in the citing passage", "in another passage"])
@pytest.mark.parametrize("basis_is", ["active", "ended", "released"])
def test_a_passage_on_a_claim_that_rests_on_a_share_does_not_repeat_the_shared_wording(root, made, copied, where,
                                                                                    basis_is):
    """Finding 2: share -> own claim -> article passage. No mark of the share is in the text."""
    record, claim, basis = based(root, made)
    knowledge, articles = library(root)
    if basis_is != "active":
        knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    if basis_is == "released":
        knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    articles.create("indirekt", title="x", actor="jutta")
    if where == "in the citing passage":
        body = f"# x\n\nDort heißt es: {copied} [[A{claim}]] {{: .einordnung}}\n"
    else:
        body = f"# x\n\n{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}\n\nWörtlich: {copied} {{: .einordnung}}\n"
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        articles.save("indirekt", body, actor="jutta")
    assert articles.version("indirekt") is None and not foreign(dump(knowledge.path))
    # the person's own words on the same claim are stored
    articles.save("indirekt", f"# x\n\n{ON_CLAIM} [[A{claim}]]. {{: .einordnung}}\n", actor="jutta")
    # and no later way of writing text gets around it
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        articles.save("indirekt", body, actor="jutta")
    run = knowledge.propose({"provider": "lokal", "model": "m", "external": False}, [], actor="jutta", since=output.begin(knowledge.ctx))["run"]
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        proposal = articles.propose("indirekt", 2, f"{copied} [[A{claim}]] {{: .einordnung}}", actor="jutta",
                                    model_run=run)
        articles.take_over(proposal["id"], actor="jutta")
    assert articles.version("indirekt")["number"] == 1 and not foreign(dump(knowledge.path))


def test_the_indirect_wording_lock_holds_on_the_command_line_and_in_the_redaktion(root, made, tmp_path):
    """Finding 2, through both adapters."""
    record, claim, _ = based(root, made)
    copied = tmp_path / "kopie.md"
    copied.write_text(f"# x\n\nSo steht es dort: {QUOTES['fall']} [[A{claim}]] {{: .einordnung}}\n")
    assert cli(root, "article", "create", "indirekt", "--title", "x") == 0
    assert cli(root, "article", "save", "indirekt", str(copied)) == 2
    c = client(root, LIBRARY)
    saved = post(c, "/artikel/indirekt/speichern", c.get("/artikel/indirekt/bearbeiten").text,
                 body=copied.read_text())
    assert saved.status_code == 400 and "eigenen Worten" in shown(saved.text)
    knowledge, articles = library(root)
    assert articles.version("indirekt") is None and not foreign(dump(knowledge.path))


@pytest.mark.parametrize("change", ["ended", "ended and released", "added", "replaced"])
@pytest.mark.parametrize("when", ["after the review", "during the approval"])
def test_a_basis_changed_between_review_and_approval_stops_the_approval(root, made, monkeypatch, change, when):
    """Finding 3: a basis of a cited claim that is ended, added or replaced after the passages were reviewed
    (``after the review``), or after the problems were read and before the approval is stored (``during the
    approval``), is seen; an approval on outdated conditions is not stored."""
    first = share(root, made["fall"]["claim"])
    other = share(root, made["anderer"]["claim"], workspace="anderer")
    claim = own_claim(root)
    knowledge = store_of(root, LIBRARY)
    basis = None if change == "added" else knowledge.add_basis(claim, first["uid"], actor="jutta")
    articles = reviewed(on_claim(root, claim), "einordnung")
    articles.set_status("einordnung", "in_review", actor="jutta")
    assert articles.problems("einordnung") == []

    def alter():
        store = store_of(root, LIBRARY)
        if change in ("ended", "ended and released", "replaced"):
            store.end_basis(basis["id"], reason="beendet", actor="jutta")
        if change == "ended and released":
            store.release_from_bases(claim, reason="eigener Beleg", actor="anna")
        if change in ("added", "replaced"):
            store.add_basis(claim, other["uid"] if change == "replaced" else first["uid"], actor="jutta")
        if change == "replaced":
            store.release_from_bases(claim, reason="andere Grundlage genannt", actor="anna")

    done = []
    if when == "after the review":
        alter()
    else:
        real = Articles.problems

        def after_the_check(self, slug, number=None):
            found = real(self, slug, number)
            if not done:
                done.append(True)
                alter()
            return found
        monkeypatch.setattr(Articles, "problems", after_the_check)
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("einordnung", "approved", actor="anna", purpose=RELEASE)
    monkeypatch.undo()
    _, articles = library(root)
    assert articles.version("einordnung")["status"] == "in_review"
    assert not articles.approval("einordnung")["approvals"]
    assert (when == "after the review") or done == [True]
    # looked at again by a person, on what holds now, it can be approved (unless the claim is not usable)
    if change != "ended":
        for p in articles.passages("einordnung"):
            articles.review("einordnung", p["position"], asserts_fact=False, basis="keine_tatsache", result="ok",
                            actor="anna")
        articles.set_status("einordnung", "approved", actor="anna", purpose=RELEASE)
        assert articles.approval("einordnung")["holds"]


def test_a_basis_changed_between_preflight_and_export_stops_the_export(root, made, monkeypatch, tmp_path):
    """Finding 3, on the way out: the bases of the cited claims as the preflight saw them, compared again."""
    record, claim, basis = based(root, made)
    articles = approved(on_claim(root, claim), "einordnung")
    real, done = Exporter.preflight, []

    def after_the_check(self, slug, **options):
        found = real(self, slug, **options)
        if not done:
            done.append(True)
            store = store_of(root, LIBRARY)
            store.end_basis(basis["id"], reason="beendet", actor="jutta")
            store.release_from_bases(claim, reason="eigener Beleg", actor="anna")
        return found
    monkeypatch.setattr(Exporter, "preflight", after_the_check)
    with pytest.raises(ExportError):
        Exporter(articles).export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
    assert done == [True] and not (tmp_path / "aus").exists()
    assert rows(library(root)[0].path, "SELECT count(*) FROM exports") == [(0,)]


@pytest.mark.parametrize("was", ["version 10", "interim state with a decision in columns"])
def test_the_steps_to_version_12_keep_every_basis_and_decision_and_can_run_again(root, made, was):
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    state_uid = knowledge.status(claim)["state_uid"]
    with sqlite3.connect(knowledge.path) as db:
        without_erasure_schema(db)                 # K2 (schema 14) came later
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name IN "
                                  "('claim_bases', 'basis_releases')").fetchall():
            db.execute(f"DROP TRIGGER {name}")
        db.execute("DROP TABLE basis_releases")
        if was == "version 10":  # the database as 4e2d71e left it: no level, no decision
            db.execute("ALTER TABLE claim_bases DROP COLUMN level")
            db.execute("PRAGMA user_version = 10")
        else:                    # as 83a89cf left it: one decision, kept in columns of the basis
            for column in ("released_at", "released_by", "released_reason", "released_state"):
                db.execute(f"ALTER TABLE claim_bases ADD COLUMN {column} TEXT")
            db.execute("UPDATE claim_bases SET ended_at = '2026-11-27T10:00:00+00:00', ended_by = 'jutta', "
                       "ended_reason = 'beendet', released_at = '2026-11-27T11:00:00+00:00', released_by = 'anna', "
                       "released_reason = 'eigener Beleg', released_state = ?", (state_uid,))
            db.execute("PRAGMA user_version = 11")
    before = table_digests(knowledge.path)
    for _ in range(2):
        report = store_of(root, LIBRARY).migrate()
        assert (report["to"], report["problems"]) == (SCHEMA_VERSION, [])
        after = table_digests(knowledge.path, {t: v["columns"] for t, v in before["tables"].items()})
        for name, old in before["tables"].items():
            assert (old["rows"], old["content"], old["uids"]) == tuple(
                after["tables"][name][k] for k in ("rows", "content", "uids")), name
    knowledge = store_of(root, LIBRARY)
    [kept] = knowledge.bases(claim)
    assert (kept["uid"], kept["share"]) == (basis["uid"], record["uid"])
    if was == "version 10":
        assert kept["holds"] and kept["level"] is None
        # a basis from before the step has no recorded level: the strictest counts, before and after its end
        assert knowledge.status(claim)["basis_protection"] == "keine_externe_ki"
        knowledge.end_basis(kept["id"], reason="beendet", actor="jutta")
        knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
        assert knowledge.status(claim)["basis_protection"] == "keine_externe_ki"
    else:  # the decision is taken over once, as it was recorded, and counts for the state it was made for
        assert rows(knowledge.path, "SELECT basis, claim, state_uid, at, actor, reason FROM basis_releases") == [
            (kept["id"], claim, state_uid, "2026-11-27T11:00:00+00:00", "anna", "eigener Beleg")]
        assert kept["status"] == "released" and knowledge.status(claim)["usable"]
        assert knowledge.status(claim)["basis_protection"] == "standard"  # the level recorded with the basis
    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(knowledge.path) as db:
            db.execute("UPDATE claim_bases SET share = 'x'")


# == second review of PR #183 (83a89cf): three further findings, each with a test that fails there ==================

def corrected(root, claim, text="Korrigierte eigene Einordnung: Die Kostenfrage bleibt in der Branche offen.",
              workspace=LIBRARY, confirm=True):
    """A corrected version of ``claim`` (``supersedes``), with evidence of its own and a person's confirmation."""
    knowledge = store_of(root, workspace)
    [sha] = knowledge.claim_sources(claim)
    new = knowledge.add_claim(text, kind="einordnung", rendering="sinngemaess", actor="jutta", supersedes=claim)
    knowledge.add_quote(new, sha256=sha, quote=QUOTES["dritter"], actor="jutta")
    if confirm:
        knowledge.assess(new, decision="confirmed", note="geprüft", actor="anna",
                         state=knowledge.status(new)["state"])
    return new


def test_a_corrected_claim_keeps_the_basis_of_the_claim_it_corrects(root, made, tmp_path):
    """Finding 1: share -> claim -> corrected claim -> passage -> approval/export, then the share is revoked."""
    record, claim, basis = based(root, made)
    new = corrected(root, claim)
    knowledge = store_of(root, LIBRARY)
    [own] = knowledge.bases(new)
    assert (own["share"], own["state_uid"], own["holds"], own["claim"]) == (record["uid"], record["state_uid"],
                                                                           True, new)
    assert own["id"] != basis["id"] and own["uid"] != basis["uid"]  # a row of its own, explicit and stable
    status = knowledge.status(new)
    assert (status["basis"], status["usable"]) == ("ok", True)
    articles = approved(on_claim(root, new), "einordnung")
    Exporter(articles).export("einordnung", tmp_path / "aus", actor="jutta", purpose=RELEASE)
    onward = knowledge.share([new], "anderer", purpose=PURPOSE, actor="jutta")[0]
    assert articles.dependents()[record["uid"]]["claims"] == [claim, new]
    revoke(root, record)
    knowledge, articles = library(root)
    status = knowledge.status(new)
    assert (status["basis"], status["usable"]) == ("affected", False)
    [problem] = [p for p in articles.problems("einordnung") if p["code"] == "claim_unusable"]
    assert problem["claim"] == new and problem["shares"] == [record["uid"]]
    assert not articles.approval("einordnung")["holds"]
    assert not Exporter(articles).exports("einordnung")[0]["holds"]
    with pytest.raises(ExportError):
        Exporter(articles).export("einordnung", tmp_path / "neu", actor="jutta", purpose=RELEASE)
    with pytest.raises(KnowledgeError, match="not usable now"):
        knowledge.share([new], "anderer", purpose="noch einmal", actor="jutta")
    assert shared.standing(context(root, "anderer"), EVERYTHING, [onward["uid"]])[onward["uid"]]["status"] != "active"


def test_a_corrected_claim_is_not_released_by_a_decision_made_for_its_predecessor(root, made):
    """Finding 1: no automatic release along the chain, over more than one correction."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    assert knowledge.status(claim)["usable"]
    second = corrected(root, claim)
    for new in (second, lambda: corrected(root, second,
                                          text="Nochmals korrigiert: Die Kostenfrage ist weiter strittig.")):
        new = new() if callable(new) else new
        third = new
        status = knowledge.status(new)
        assert status["usable_on_its_own"] and (status["basis"], status["usable"]) == ("ended", False), new
        [row] = knowledge.bases(new)
        assert (row["share"], row["status"], row["ended_by"], row["released_at"]) == (record["uid"], "ended",
                                                                                      "jutta", None)
    with pytest.raises(KnowledgeError, match="not usable now"):
        knowledge.share([third], "anderer", purpose=PURPOSE, actor="jutta")
    articles = on_claim(root, third)
    assert "claim_unusable" in {p["code"] for p in articles.problems("einordnung")}
    knowledge.release_from_bases(third, reason="auch die Korrektur trägt der eigene Beleg", actor="anna")
    assert knowledge.status(third)["usable"] and not knowledge.status(second)["usable"]


@pytest.mark.parametrize("copied", ["Aussage aus fall: Position zum Kostendeckel.", QUOTES["fall"]])
@pytest.mark.parametrize("basis_is", ["active", "ended"])
def test_a_corrected_claim_does_not_repeat_the_shared_wording(root, made, copied, basis_is):
    """Finding 1: the wording lock on the way share -> claim -> corrected claim (and its passages)."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    if basis_is == "ended":
        knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    count = len(knowledge.claims())
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        knowledge.add_claim(f"Korrigiert: {copied}", kind="einordnung", rendering="sinngemaess", actor="jutta",
                            supersedes=claim)
    assert len(knowledge.claims()) == count and not foreign(dump(knowledge.path))
    new = corrected(root, claim, confirm=False)
    _, articles = library(root)
    articles.create("korrektur", title="x", actor="jutta")
    with pytest.raises(KnowledgeError, match="repeats the wording of the shared claim"):
        articles.save("korrektur", f"# x\n\nDort heißt es: {copied} [[A{new}]] {{: .einordnung}}\n", actor="jutta")
    assert not foreign(dump(knowledge.path))


def test_the_protection_level_goes_along_a_chain_of_corrections(root, made):
    """Finding 1: the inherited level through a corrected claim, for onward shares, articles and external AI."""
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    record = share(root, made["fall"]["claim"], carry=True)
    claim = own_claim(root)
    knowledge = store_of(root, LIBRARY)
    basis = knowledge.add_basis(claim, record["uid"], actor="jutta")
    new = corrected(root, claim)
    assert knowledge.status(new)["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([new], "anderer", purpose=PURPOSE, actor="jutta")
    articles = reviewed(on_claim(root, new), "einordnung")
    assert articles.protection("einordnung") == "keine_externe_ki"
    run = knowledge.propose({"provider": "lokal", "model": "m", "external": False}, [], actor="jutta", since=output.begin(knowledge.ctx))["run"]
    with sqlite3.connect(knowledge.path) as db:
        db.execute("UPDATE model_runs SET external = 1 WHERE id = ?", (run,))
    with pytest.raises(KnowledgeError, match="external model processing is excluded"):
        articles.propose("einordnung", 2, "Extern umformuliert. {: .einordnung}", actor="jutta", model_run=run)
    # the predecessor's basis is ended and decided on; a further correction still carries the level
    knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    [own] = knowledge.bases(new)
    knowledge.end_basis(own["id"], reason="beendet", actor="jutta")
    knowledge.release_from_bases(new, reason="eigener Beleg", actor="anna")
    third = corrected(root, new, text="Nochmals korrigiert: Die Kostenfrage ist weiter strittig.")
    knowledge.release_from_bases(third, reason="eigener Beleg", actor="anna")
    status = store_of(root, LIBRARY).status(third)
    assert status["usable"] and status["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([third], "anderer", purpose=PURPOSE, actor="jutta")


def test_a_claim_corrected_before_the_rule_does_not_lose_the_dependency(root, made):
    """Finding 1: a corrected claim without rows of its own (made before bases were copied) fails closed."""
    record, claim, basis = based(root, made)
    new = corrected(root, claim)
    knowledge = store_of(root, LIBRARY)
    with sqlite3.connect(knowledge.path) as db:  # as it would be had the claim been corrected at 83a89cf
        db.execute("DROP TRIGGER claim_bases_kept")
        db.execute("DELETE FROM claim_bases WHERE claim = ?", (new,))
    knowledge = store_of(root, LIBRARY)
    knowledge.migrate()
    status = knowledge.status(new)
    assert (status["basis"], status["usable"], status["basis_protection"]) == ("ended", False, "keine_externe_ki")
    [row] = knowledge.bases(new)
    assert (row["status"], row["share"], row["of"]) == ("inherited", record["uid"], claim)
    with pytest.raises(KnowledgeError, match="no ended basis"):  # nothing was ended: there is nothing to decide
        knowledge.release_from_bases(new, reason="eigener Beleg", actor="anna")
    assert not knowledge.status(new)["usable"]
    knowledge.add_basis(new, record["uid"], actor="jutta")  # a person names the basis for the corrected claim
    [row] = knowledge.bases(new)
    assert (row["status"], row["share"], row["claim"]) == ("active", record["uid"], new)
    assert knowledge.status(new)["basis"] == "ok" and knowledge.status(new)["usable"]


@pytest.mark.parametrize("how", ["made stricter, then revoked", "revoked", "source unreadable", "evidence state changed"])
def test_a_level_that_cannot_be_told_at_the_end_of_a_basis_is_the_strictest(root, made, how):
    """Finding 2: a stricter level that held once is not lost when the share is revoked or unreadable."""
    record, claim, basis = based(root, made)  # named while both workspaces are ``standard``
    if how == "made stricter, then revoked":
        WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
        assert store_of(root, LIBRARY).status(claim)["basis_protection"] == "keine_externe_ki"
        revoke(root, record)
    elif how == "revoked":
        revoke(root, record)
    elif how == "source unreadable":
        (context(root, "fall").directory / "wissen.sqlite3").write_bytes(b"kein SQLite " * 200)
    else:
        ENDINGS["evidence state changed"](root, made, record)
    knowledge = store_of(root, LIBRARY)
    ended = knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    assert ended["level"] == "keine_externe_ki"
    knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    status = knowledge.status(claim)
    assert status["usable"] and status["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    articles = reviewed(on_claim(root, claim), "einordnung")
    assert articles.protection("einordnung") == "keine_externe_ki"


def test_a_level_read_reliably_at_the_end_of_a_basis_is_kept_and_never_undercut(root, made):
    """Finding 2: no blanket strictness where the level can be told; and a recorded stricter level stays."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    assert knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")["level"] == "standard"
    again = knowledge.add_basis(claim, record["uid"], actor="jutta")
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
    assert knowledge.end_basis(again["id"], reason="beendet", actor="jutta")["level"] == "keine_externe_ki"
    knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    assert knowledge.status(claim)["basis_protection"] == "keine_externe_ki"  # the strictest of all its bases


def test_a_level_made_stricter_while_a_claim_is_shared_onward_is_not_undercut(root, made, monkeypatch):
    """Finding 2: the inherited level between the check of the levels and the write of the share."""
    record, claim, _ = based(root, made)
    knowledge = store_of(root, LIBRARY)
    real, done = KnowledgeStore._store_shares, []

    def later(self, *arguments):
        if not done:
            done.append(True)
            WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="jutta")
        return real(self, *arguments)
    monkeypatch.setattr(KnowledgeStore, "_store_shares", later)
    with pytest.raises(KnowledgeError, match="became stricter meanwhile"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    assert done == [True] and rows(knowledge.path, "SELECT count(*) FROM shares") == [(0,)]
    with pytest.raises(KnowledgeError, match="less strict"):  # asked again: the explicit decision is needed
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    [onward] = knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta", carry=True)
    assert onward["source_protection"] == "keine_externe_ki"


def test_the_decision_holds_for_the_evidence_state_it_was_made_for_and_no_other(root, made):
    """Finding 3: ``released_state`` is evaluated. Another evidence state needs a new decision."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")
    [first] = knowledge.release_from_bases(claim, reason="eigener Beleg trägt", actor="anna")
    before = knowledge.status(claim)
    assert before["usable"] and first["released_state"] == before["state_uid"]
    articles = reviewed(on_claim(root, claim), "einordnung")
    assert articles.problems("einordnung") == []
    # the claim gets another evidence state, and a person confirms it for that state
    [sha] = knowledge.claim_sources(claim)
    knowledge.add_quote(claim, sha256=sha, quote="Standarddepot", actor="jutta", direction="context")
    knowledge.assess(claim, decision="confirmed", note="erneut geprüft", actor="anna",
                     state=knowledge.status(claim)["state"])
    status = knowledge.status(claim)
    assert status["state_uid"] != before["state_uid"] and status["usable_on_its_own"]
    assert (status["basis"], status["usable"]) == ("ended", False)  # the decision was for the earlier state
    [row] = knowledge.bases(claim)
    assert row["status"] == "ended" and row["released_lapsed"] and row["released_state"] == before["state_uid"]
    assert "claim_unusable" in {p["code"] for p in library(root)[1].problems("einordnung")}
    with pytest.raises(KnowledgeError, match="not usable now"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    # a new decision, for the state the claim has now; the earlier one stays on record
    [second] = knowledge.release_from_bases(claim, reason="auch mit dem weiteren Beleg", actor="anna")
    assert second["released_state"] == status["state_uid"] and knowledge.status(claim)["usable"]
    assert rows(knowledge.path, "SELECT state_uid, actor, reason FROM basis_releases ORDER BY id") == [
        (before["state_uid"], "anna", "eigener Beleg trägt"), (status["state_uid"], "anna", "auch mit dem weiteren Beleg")]
    with pytest.raises(KnowledgeError, match="no ended basis"):
        knowledge.release_from_bases(claim, reason="noch einmal", actor="anna")


def test_corrections_and_lapsed_decisions_show_on_the_command_line_and_in_the_redaktion(root, made, capsys):
    record, claim, basis = based(root, made)
    c = client(root, LIBRARY)
    assert cli(root, "claim", "add", "--text", f"Korrigiert: {QUOTES['fall']}", "--kind", "einordnung",
               "--rendering", "sinngemaess", "--supersedes", str(claim)) == 2
    assert "repeats the wording" in capsys.readouterr().err
    new = corrected(root, claim)
    assert record["uid"] in c.get(f"/aussage/{new}").text
    assert cli(root, "basis", "list", str(new)) == 0 and record["uid"] in capsys.readouterr().out
    knowledge = store_of(root, LIBRARY)
    [own] = knowledge.bases(new)
    knowledge.end_basis(own["id"], reason="beendet", actor="jutta")
    knowledge.release_from_bases(new, reason="eigener Beleg", actor="anna")
    [sha] = knowledge.claim_sources(new)
    knowledge.add_quote(new, sha256=sha, quote="Standarddepot", actor="jutta", direction="context")
    page = shown(c.get(f"/aussage/{new}").text)
    assert "galt für einen früheren Belegstand" in page and "Entscheidung offen" in page
    assert cli(root, "show", str(new)) == 0 and "Entscheidung einer Person offen" in capsys.readouterr().out


# == third review of PR #183 (2e607b2): two narrow findings on the level that stays ==================================

def test_merging_the_same_basis_along_a_chain_keeps_the_strictest_level_ever_recorded(root, made):
    """Finding 1: an ended basis recorded a stricter level than the basis that is not ended for the same share
    and evidence state. The corrected claim takes the one that is not ended, and the stricter level with it."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    with sqlite3.connect(knowledge.path) as db:  # an earlier, ended basis for the same share, stricter then
        db.execute("INSERT INTO claim_bases (claim, share, state_uid, source, at, actor, level, ended_at, ended_by, "
                   "ended_reason) SELECT claim, share, state_uid, source, at, actor, 'keine_externe_ki', "
                   "'2026-11-27T10:00:00+00:00', 'jutta', 'beendet' FROM claim_bases WHERE id = ?", (basis["id"],))
    knowledge.release_from_bases(claim, reason="eigener Beleg", actor="anna")
    assert knowledge.status(claim)["basis_protection"] == "keine_externe_ki"
    second = corrected(root, claim)
    third = corrected(root, second, text="Nochmals korrigiert: Die Kostenfrage ist weiter strittig.")
    knowledge = store_of(root, LIBRARY)
    for new in (second, third):
        [own] = knowledge.bases(new)
        assert (own["status"], own["level"]) == ("active", "keine_externe_ki"), new  # not ended, and the level kept
    status = knowledge.status(third)
    assert status["usable"] and status["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([third], "anderer", purpose=PURPOSE, actor="jutta")
    assert reviewed(on_claim(root, third), "einordnung").protection("einordnung") == "keine_externe_ki"


def test_a_basis_named_anew_for_a_corrected_claim_does_not_undercut_its_predecessors_level(root, made):
    """Finding 1: the corrected claim has a row of its own for the share (named by a person, at the level of
    today), and the claim it corrects recorded a stricter one."""
    record, claim, basis = based(root, made)
    new = corrected(root, claim)
    knowledge = store_of(root, LIBRARY)
    with sqlite3.connect(knowledge.path) as db:
        db.execute("UPDATE claim_bases SET level = 'keine_externe_ki' WHERE id = ?", (basis["id"],))
        db.execute("DROP TRIGGER claim_bases_kept")  # the corrected claim as made before bases were copied
        db.execute("DELETE FROM claim_bases WHERE claim = ?", (new,))
    knowledge = store_of(root, LIBRARY)
    knowledge.migrate()
    named = knowledge.add_basis(new, record["uid"], actor="jutta")
    assert named["level"] == "standard" and knowledge.status(new)["basis"] == "ok"
    assert knowledge.status(new)["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([new], "anderer", purpose=PURPOSE, actor="jutta")


def test_a_basis_without_a_recorded_level_counts_as_the_strictest_everywhere(root, made):
    """Finding 2: no recorded level is never read as today's level: while the basis holds, when it is ended,
    and when a corrected claim takes it over."""
    record, claim, basis = based(root, made)
    knowledge = store_of(root, LIBRARY)
    with sqlite3.connect(knowledge.path) as db:  # a row as made before the level was recorded
        db.execute("UPDATE claim_bases SET level = NULL WHERE id = ?", (basis["id"],))
    status = knowledge.status(claim)
    assert status["usable"] and status["basis_protection"] == "keine_externe_ki"
    with pytest.raises(KnowledgeError, match="less strict"):
        knowledge.share([claim], "anderer", purpose=PURPOSE, actor="jutta")
    assert reviewed(on_claim(root, claim), "einordnung").protection("einordnung") == "keine_externe_ki"
    new = corrected(root, claim)
    [own] = knowledge.bases(new)
    assert (own["status"], own["level"]) == ("active", "keine_externe_ki")
    assert knowledge.end_basis(basis["id"], reason="beendet", actor="jutta")["level"] == "keine_externe_ki"


# -- review of 90a5263 (D1): the claim index after a change the library's own database does not hold ------------------

@pytest.mark.parametrize("change", [*ENDINGS, "source withdrawn", "public area blocked"])
def test_the_claim_index_invariant_holds_when_its_fingerprint_does_not_change(root, made, monkeypatch, change):
    """A change outside the library's database makes an indexed claim unusable: the share it rests on ends (each way
    of ``ENDINGS``, in the other workspace), the source rules withdraw the original, or the public area blocks the text
    of the original the claim quotes. The library's fingerprint stays the same, yet the entry is reported (every
    entry is checked, not only when the fingerprint differs), and ``purge-derived`` removes the index."""
    from open_intelligence.acquisition.deletion import purge_pending
    from test_knowledge import put
    from test_research import indexed
    knowledge, ctx = store_of(root, LIBRARY), context(root, LIBRARY)
    if change == "public area blocked":
        public = indexed(root, put(root, f"{TEXTS['dritter']} (öffentlich)", "oeffentlich.txt", workspace=None), None)
        claim = knowledge.add_claim_with_quote(OWN_TEXT, kind="einordnung", rendering="sinngemaess", actor="jutta",
                                               sha256=public.sha256, quote=QUOTES["dritter"])["claim"]
        knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                         state=knowledge.status(claim)["state"])
    else:
        record, claim, _ = based(root, made)
    assert knowledge.status(claim)["usable"]
    knowledge.rebuild_claim_index()
    assert claim in ctx.claim_index().texts() and knowledge.unfinished_deletions() == []
    before = knowledge.claim_fingerprint()
    assert ctx.claim_index().meta()["fingerprint"] == before       # the index is current: an equal fingerprint
    if change in ENDINGS:
        ENDINGS[change](root, made, record)
    elif change == "source withdrawn":
        refuse(monkeypatch, made["fall"]["statement"].retrieval_id)
    else:
        block(root, public, None)
    assert knowledge.claim_fingerprint() == before             # the library's database holds nothing of the change
    # asked first, while the fingerprint is still the same (a reader's check may record what it found afterwards)
    assert any("claim index still holds a text that is not indexed now" in p for p in knowledge.unfinished_deletions())
    assert claim in ctx.claim_index().texts() and claim not in [c["id"] for c in knowledge.usable_claims([claim])]
    assert any("claim index" in p for p in knowledge.verify_store()["problems"])
    purge_pending(ctx, EVERYTHING, actor="jutta")
    assert not ctx.claim_index().path.exists() and knowledge.unfinished_deletions() == []


def test_a_change_of_the_case_store_leaves_every_index_entry_indexable_and_nothing_is_reported(root, made):
    """The case store decides which case a claim belongs to, never whether it is usable or what its text is
    (``_status_now``, ``_claim_row``): after the claim's case is deleted the entry is still one the store indexes,
    so the check reports nothing and the index stays."""
    from open_intelligence.cases.store import CaseStore
    knowledge, ctx = store_of(root, "fall"), context(root, "fall")
    claim = made["fall"]["claim"]
    knowledge.rebuild_claim_index()
    before = knowledge.claim_fingerprint()
    CaseStore(ctx).delete("reform-fall", authority=EVERYTHING, actor="jutta")
    assert knowledge.claim_fingerprint() == before
    assert knowledge.claim(claim)["former_case"] == "reform-fall"
    assert [c["id"] for c in knowledge.usable_claims([claim])] == [claim]
    assert ctx.claim_index().texts()[claim] == knowledge.claim(claim)["text"]
    assert knowledge.unfinished_deletions() == []

"""K1, checkpoint 2 (ADR-079): every file way is decided by ``data/protection`` and put out by ``data/output``.

Driven through the command-line entry points and the stores, as an operator does. For each way: the
refusals (level, blocked and forbidding sources, internal uploads, changes while the output is made), that
nothing lies in the target after a refusal, and that what is permitted still works. The subjects the knowledge
layer and the cases make for the decision are tested here as well: which sources they name, and that a caller
cannot have one thing checked and put out another."""

from contextlib import contextmanager
import json
import os
import re
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases import package
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.comparison import cli as comparison_cli, run as comparison
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.data.protection import Output
from open_intelligence.data.scope import MANIFEST, WorkspaceRegistry
from open_intelligence.graph import cli as graph_cli
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_export import (AUTHORITY, OPEN, PURPOSE, no_network, review_and_approve, root, rules, setup,  # noqa: F401
                         store_original)
from test_k1_regressions import HANDED_ON, WAYS, a_case, rep

NO_REFERENCE = SourceRestrictions(public_restrictions().purpose,
                                  frozenset(public_restrictions().allowed_operations) - {Operation.REFERENCE})


def workspace(tmp_path, level="standard", name="offen"):
    store = tmp_path / "store"
    WorkspaceRegistry(store).create(name, actor=rep.ACTOR, purpose="Nachstellung", **({"protection": level} if level else {}))
    return store


def second_copy(ctx, retrieval, text, restrictions):
    """Another stored copy of the same bytes, fetched later, under other rules."""
    record = OriginalRecord(text.encode(), retrieval.provider, "document", retrieval.record_id, retrieval.source_url,
                            retrieval.source_url, "2026-11-20T10:00:00+00:00", "text/plain", 200, {})
    return ctx.originals().put(record, restrictions=restrictions, authority=rep.AUTH).retrieval


def block(ctx, retrieval, quote):
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    knowledge.add_verbatim_claim(sha256=retrieval.sha256, quote=quote, actor=rep.ACTOR)
    knowledge.block("text_version", knowledge.text_versions_of(retrieval.sha256)[0]["id"], reason="privacy",
                    actor=rep.ACTOR)
    assert retrieval.sha256 in ctx.blocked_originals()


def drop_level(store, name="offen"):
    registry = WorkspaceRegistry(store)
    path = registry.path(registry.resolve(name).workspace_id) / MANIFEST
    data = json.loads(path.read_text())
    data.pop("protection", None)
    path.write_text(json.dumps(data))


def nothing_left(store, tmp_path, out):
    """Neither the target nor a rest next to it, and no staging in the store."""
    assert not os.path.lexists(out), f"{out} was written"
    assert not [p.name for p in tmp_path.iterdir() if p.name.startswith(".")]
    for staging in store.rglob(output.STAGING):
        assert [p.name for p in staging.iterdir() if not p.name.startswith(".ziel-")] == []


# == A2: sources that must not be passed on, on every way to third parties ============================

OBSTACLES = {
    "blocked": "blocked",
    "a copy that forbids next to one that allows": "may not be used for this",
    "internal upload": "internal upload",
}
# to third parties: the package, the coverage page, the order file, a copy to hand on; the operator's own
# working outputs: the local compare view and the personal working copy (ADR-079, section 11)
THIRD = {**{way: WAYS[way] for way in ("case package (3)", "coverage page (7)", "order file (8)")}, **{
    way: call for way, call in HANDED_ON.items() if "(5)" in way}}
WORKING = {way: WAYS[way] for way in ("compare pages (4)", "case compare (4)", "copy of an original (5)")}


def prepared(tmp_path, obstacle):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path, upload=obstacle == "internal upload")
    if obstacle == "blocked":
        block(ctx, letter, rep.SHARED[:60])
    elif obstacle.startswith("a copy"):
        second_copy(ctx, letter, rep.STATEMENT, NO_REFERENCE)
    return store, letter, order


@pytest.mark.parametrize("way", sorted(THIRD))
@pytest.mark.parametrize("obstacle", sorted(OBSTACLES))
def test_a_source_that_may_not_be_passed_on_stops_every_way_to_third_parties(tmp_path, way, obstacle):
    store, letter, order = prepared(tmp_path, obstacle)
    out = tmp_path / "aus"
    code, line = rep.quiet(*THIRD[way](store, "offen", out, letter, order))
    nothing_left(store, tmp_path, out)
    assert code != 0, f"{way}: exit {code}, {line}"
    if not (obstacle == "blocked" and "(3)" in way):   # (the package cannot even read a blocked document)
        assert OBSTACLES[obstacle] in line, f"{way}: {line}"


@pytest.mark.parametrize("way", sorted(WORKING))
@pytest.mark.parametrize("obstacle", sorted(OBSTACLES))
def test_a_working_output_respects_blocks_and_not_the_rules_for_passing_on(tmp_path, way, obstacle):
    """Owner's decisions 1 and 2: the local compare view and the personal working copy stay possible where
    only passing on is not allowed; a block stops them as it stops everything."""
    store, letter, order = prepared(tmp_path, obstacle)
    out = tmp_path / "aus"
    code, line = rep.quiet(*WORKING[way](store, "offen", out, letter, order))
    if obstacle == "blocked":
        nothing_left(store, tmp_path, out)
        assert code != 0 and "blocked" in line, f"{way}: {line}"
    else:
        assert code == 0 and os.path.lexists(out), f"{way}: {line}"


def test_an_original_that_was_deleted_stops_the_ways_of_its_case(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    case = CaseStore(ctx)
    subject = case.output_subject("f")
    subject.made_from()
    ctx.originals().delete(letter.retrieval_id, authority=rep.AUTH)
    with pytest.raises(StoreError, match="no longer stored"):
        protection.decide_output(ctx, AUTHORITY_OUT, subject, Output.THIRD_PARTY, "Weitergabe",
                                 files=[("a", "0" * 64, 1)], target=None, operation="x")
    for way in ("coverage page (7)", "order file (8)", "case package (3)"):
        out = tmp_path / "aus"
        code, line = rep.quiet(*WAYS[way](store, "offen", out, letter, order))
        assert code != 0 and not os.path.lexists(out), f"{way}: {line}"


AUTHORITY_OUT = cli_common.operator_authority(rep.ACTOR, {Operation.READ, Operation.REFERENCE, Operation.PROCESS})


# == A1: the level, also for targets a service uploads ===============================================

@pytest.mark.parametrize("way", sorted(WAYS))
def test_keine_externe_ki_puts_nothing_into_a_synchronized_folder(tmp_path, way):
    store = workspace(tmp_path, "keine_externe_ki", "streng")
    _, letter, _, order = a_case(store, "streng", tmp_path)
    (tmp_path / "Dropbox").mkdir()
    out = tmp_path / "Dropbox" / "aus"
    code, line = rep.quiet(*WAYS[way](store, "streng", out, letter, order))
    assert code != 0 and "synchronized folder" in line and not os.path.lexists(out), f"{way}: {line}"
    elsewhere = tmp_path / "aus"          # the same output into a folder no service uploads is permitted
    code, line = rep.quiet(*WAYS[way](store, "streng", elsewhere, letter, order))
    assert code == 0 and os.path.lexists(elsewhere), f"{way}: {line}"


# == A4: a change between the making of the output and the last decision ==============================

@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("change", ["blocked", "level removed"])
def test_a_change_while_the_output_is_made_stops_it_at_the_last_decision(tmp_path, monkeypatch, way, change):
    """The content is made and staged; then the source is blocked or the level removed; then the writer
    decides. Nothing reaches the target."""
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    real, done = output.Staging.release, []

    def release(self, *args, **options):
        assert any(self.path.iterdir()), "the content was staged before the decision"
        if not done:
            done.append(True)
            block(ctx, letter, rep.SHARED[:60]) if change == "blocked" else drop_level(store)
        return real(self, *args, **options)
    monkeypatch.setattr(output.Staging, "release", release)
    out = tmp_path / "aus"
    code, line = rep.quiet(*WAYS[way](store, "offen", out, letter, order))
    assert done == [True]
    nothing_left(store, tmp_path, out)
    assert code != 0 and ("blocked" if change == "blocked" else "protection level") in line, f"{way}: {line}"
    if "package" in way:
        assert CaseStore(ctx).releases("f") == []          # and no release is recorded


# == way 3: decision, move and record of a package ===================================================

def test_a_package_whose_record_fails_after_the_move_does_not_stay(tmp_path, monkeypatch):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    real, out = CaseStore.recording_release, tmp_path / "paket"

    @contextmanager
    def failing(self, name, note, *, actor):
        with real(self, name, note, actor=actor) as release_id:
            yield release_id
            assert out.is_dir()            # the package was moved into place: now the commit fails
            raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(CaseStore, "recording_release", failing)
    with pytest.raises(sqlite3.OperationalError):
        package.build(CaseStore(ctx), "f", out, recipient="Empfängerin", purpose="Weitergabe", actor=rep.ACTOR,
                      store_root=str(store), workspace="offen", pdf=False)
    monkeypatch.undo()
    nothing_left(store, tmp_path, out)
    assert CaseStore(ctx).releases("f") == []


def test_a_package_is_recorded_only_with_its_files_in_place(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    out = tmp_path / "paket"
    note = package.build(CaseStore(ctx), "f", out, recipient="Empfängerin", purpose="Weitergabe", actor=rep.ACTOR,
                         store_root=str(store), workspace="offen", pdf=False)
    (release,) = CaseStore(ctx).releases("f")
    assert release["manifest_sha256"] == note["manifest_sha256"]
    listed = {entry["path"] for entry in note["files"]}
    assert listed | {"freigabe.json"} == {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    with pytest.raises(package.PackageError, match="not empty"):   # nothing is written over a package
        package.build(CaseStore(ctx), "f", out, recipient="E", purpose="W", actor=rep.ACTOR, store_root=str(store),
                      workspace="offen", pdf=False)
    assert len(CaseStore(ctx).releases("f")) == 1


# == way 4: the workspace of the command line, and the rule for full texts ===========================

def test_an_order_that_names_another_workspace_is_refused(tmp_path):
    """B-16: the workspace is the one of the command line; an order file does not choose it."""
    store = workspace(tmp_path)
    WorkspaceRegistry(store).create("anderer", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    _, letter, law, order = a_case(store, "offen", tmp_path)
    for named, given in (("anderer", "offen"), ("offen", None), ("offen", "anderer")):
        path = tmp_path / f"auftrag-{named}-{given}.json"
        path.write_text(json.dumps({**json.loads(order.read_text()), "workspace": named}))
        out = tmp_path / "aus"
        arguments = [str(path), "--out", str(out), "--actor", rep.ACTOR, "--store", str(store)]
        code, line = rep.quiet(comparison_cli.main, arguments + (["--workspace", given] if given else []))
        assert code == cli_common.USAGE and "names the workspace" in line and not os.path.lexists(out), line
        with pytest.raises(comparison.OrderError):
            comparison.run(comparison.load_order(path), store=str(store), actor=rep.ACTOR, workspace=given)
    path.write_text(json.dumps({**json.loads(order.read_text()), "workspace": "offen"}))   # the same one: fine
    assert rep.quiet(comparison_cli.main, [str(path), "--out", str(tmp_path / "gut"), *rep.common(store, "offen")])[0] == 0


def test_the_local_compare_view_shows_full_texts_and_says_what_it_is(tmp_path):
    """Owner's decision 1: the local view stays as it was (full stored texts), as an internal working output.
    Every page set says so; what is handed on is a package, which shows excerpts where it must."""
    store = workspace(tmp_path)
    _, letter, law, order = a_case(store, "offen", tmp_path)
    out = tmp_path / "aus"
    assert rep.quiet(comparison_cli.main, [str(order), "--out", str(out), *rep.common(store, "offen")])[0] == 0
    statement = (out / "text-S1.html").read_text()
    assert "(Ausschnitte)" not in statement and "Einleitender Absatz über den Verband" in statement
    assert "Interne Arbeitsansicht – nicht zur Weitergabe" in (out / "index.html").read_text()
    record = json.loads((out / "ergebnis.json").read_text())
    assert record["output"] == "internal working output (local view, not for passing on)"
    assert not any(d.get("excerpt_only") for d in record["documents"])
    paket = tmp_path / "paket"            # the same case handed on: excerpts of the statement, no such note
    assert rep.quiet(*WAYS["case package (3)"](store, "offen", paket, letter, order))[0] == 0
    assert "(Ausschnitte)" in (paket / "text-S1.html").read_text()
    assert "Interne Arbeitsansicht" not in (paket / "uebersicht.html").read_text() if (
        paket / "uebersicht.html").exists() else "Interne Arbeitsansicht" not in (paket / "index.html").read_text()


# == way 6: FtM export, every source of every entity =================================================

def test_the_ftm_export_needs_every_source_the_graph_was_read_from(tmp_path, capsys):
    from test_graph import _stored
    from open_intelligence.acquisition.common import public_restrictions as allowed
    _, _, ids, common = _stored(tmp_path, lambda provider: allowed())
    assert graph_cli.main(["import", *ids.values(), *common]) == 0
    out = tmp_path / "ftm"
    assert graph_cli.main(["export-ftm", "--output", str(out), *common]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["entities.ftm.json", "oi-sidecar.json"]
    sidecar = json.loads((out / "oi-sidecar.json").read_text())
    assert len(sidecar["sources"]) == len(ids) > 1          # entities merged from several sources
    assert graph_cli.main(["export-ftm", "--output", str(out), *common]) != 0     # nothing is overwritten
    assert "overwrites nothing" in capsys.readouterr().err
    # one of the sources is blocked: the whole export stays in, also the entities of the other sources
    ctx = cli_common.context(str(tmp_path / "store"), None)
    blocked = ctx.find_original(next(iter(ids.values())), authority=rep.AUTH)[1]
    # a real block (a text version of the original, blocked in the knowledge layer), not a replaced reading
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    version = knowledge.prepare_text(blocked.sha256, actor="t")
    knowledge.block("text_version", version["id"], reason="privacy", actor="t")
    assert ctx.blocked_originals() == {blocked.sha256} and ctx.original_blocked(blocked.sha256)
    again = tmp_path / "ftm-2"
    assert graph_cli.main(["export-ftm", "--output", str(again), *common]) != 0
    assert "blocked" in capsys.readouterr().err and not again.exists()


# == ways 9 and 10: preview and working copy =========================================================

def article(tmp_path, level="standard"):
    store = workspace(tmp_path, level)
    ctx = cli_common.context(str(store), "offen")
    letter = rep.put(ctx, rep.STATEMENT, "stellungnahme.txt", "lobbyregister")
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    claim = knowledge.add_verbatim_claim(sha256=letter.sha256, quote=rep.SHARED[:60], actor=rep.ACTOR)["claim"]
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor=rep.ACTOR)
    articles.save("bericht", f"# Titel\n\nDer Verband schreibt dazu [[A{claim}]]. {{: .quellenaussage}}\n\n"
                             "Eine Einordnung. {: .einordnung}\n", actor=rep.ACTOR)
    return store, ctx, knowledge, articles, letter, claim


def knowledge_cli_run(store, *arguments):
    """(exit code, everything the command wrote): the whole text, since a message that begins with a long
    path is cut off in the one line ``rep.quiet`` keeps."""
    import contextlib
    import io
    written = io.StringIO()
    with contextlib.redirect_stdout(written), contextlib.redirect_stderr(written):
        try:
            code = knowledge_cli.main([*arguments, *rep.common(store, "offen")])
        except SystemExit as stop:
            code = stop.code
    return code, written.getvalue()


@pytest.mark.parametrize("command, name", [("preview", "seite.html"), ("export", "fassung.md")])
def test_preview_and_working_copy_are_written_by_the_writer_and_need_a_level(tmp_path, command, name):
    store, ctx, _, _, _, _ = article(tmp_path)
    out = tmp_path / "aus" / name if command == "preview" else tmp_path / name
    assert knowledge_cli_run(store, "article", command, "bericht", "--out", str(out))[0] == 0
    first = out.read_bytes()
    assert b"Der Verband schreibt dazu" in first
    code, line = knowledge_cli_run(store, "article", command, "bericht", "--out", str(out))
    assert code != 0 and "overwrites nothing" in line and out.read_bytes() == first
    drop_level(store)
    other = out.with_name("zweite-" + name)
    code, line = knowledge_cli_run(store, "article", command, "bericht", "--out", str(other))
    assert code != 0 and "protection level" in line and not other.exists()


def test_a_working_output_is_no_output_to_third_parties(tmp_path):
    """A preview does not check source marks, so its sources are not known completely: the subject made for it
    is refused for anything but an internal working output."""
    store, ctx, knowledge, articles, letter, claim = article(tmp_path)
    subject = articles.output_subject("bericht")
    subject.shown()
    facts = subject.facts(ctx, AUTHORITY_OUT)
    assert facts.working and facts.originals == (letter.sha256,)
    files = [("a", "0" * 64, 1)]
    with pytest.raises(StoreError, match="internal working output"):
        protection.decide_output(ctx, AUTHORITY_OUT, subject, Output.THIRD_PARTY, "x", files=files, target=None,
                                 operation="op")
    permit = protection.decide_output(ctx, AUTHORITY_OUT, subject, Output.INTERNAL, "x", files=files, target=None,
                                      operation="op")
    protection.withdraw(permit)
    assert protection.outstanding() == 0


def test_an_internal_working_output_respects_blocks_but_not_the_rules_for_passing_on(tmp_path):
    """E3: level and blocks. A source that may be read but not referenced does not stop a preview; a blocked
    one hides its passage, and the rest is shown."""
    store, ctx, knowledge, articles, letter, claim = article(tmp_path)
    second_copy(ctx, letter, rep.STATEMENT, NO_REFERENCE)
    page = Exporter(articles).preview_response("bericht").decode()
    assert "Der Verband schreibt dazu" in page
    knowledge.block("claim", claim, reason="privacy", actor=rep.ACTOR)
    page = Exporter(Articles(KnowledgeStore(ctx, rep.AUTH))).preview_response("bericht").decode()
    assert "Der Verband schreibt dazu" not in page and "[gesperrt]" in page and "Eine Einordnung" in page


@pytest.mark.parametrize("download", ["preview", "working copy"])
@pytest.mark.parametrize("change", ["claim blocked", "original blocked", "level removed"])
def test_a_download_is_decided_for_its_bytes_after_they_were_made(tmp_path, monkeypatch, download, change):
    """A4 for responses to the browser: the page is built, then something changes, then the bytes are decided.
    The response is refused; what was built is not sent."""
    store, ctx, knowledge, articles, letter, claim = article(tmp_path)
    name = "_preview_page" if download == "preview" else "_working_copy"
    owner = Exporter if download == "preview" else Articles
    real, done = getattr(owner, name), []

    def then_it_changes(self, *args, **options):
        made = real(self, *args, **options)
        assert "Der Verband schreibt dazu" in made
        done.append(True)
        if change == "claim blocked":
            KnowledgeStore(ctx, rep.AUTH).block("claim", claim, reason="privacy", actor=rep.ACTOR)
        elif change == "original blocked":
            other = KnowledgeStore(ctx, rep.AUTH)
            other.block("text_version", other.text_versions_of(letter.sha256)[0]["id"], reason="privacy", actor=rep.ACTOR)
        else:
            drop_level(store)
        return made
    monkeypatch.setattr(owner, name, then_it_changes)
    with pytest.raises(KnowledgeError) as refused:
        if download == "preview":
            Exporter(articles).preview_response("bericht")
        else:
            articles.markdown_response("bericht")
    assert done == [True] and protection.outstanding() == 0
    assert {"claim blocked": "hidden while the output was made", "original blocked": "hidden while the output was made",
            "level removed": "may leave now"}[change] in str(refused.value)


def test_the_redaktion_sends_exactly_the_decided_bytes(tmp_path, monkeypatch):
    from starlette.testclient import TestClient
    from open_intelligence.redaktion.app import Config, create_app
    store, ctx, knowledge, articles, letter, claim = article(tmp_path)
    decided = []
    real = output.respond

    def respond(ctx_, authority, subject, way, purpose, body, **since):   # K2: ``since`` passed on unchanged
        assert way is Output.INTERNAL
        answer = real(ctx_, authority, subject, way, purpose, body, **since)
        decided.append(answer[0])
        return answer
    monkeypatch.setattr(output, "respond", respond)
    token = "t" * 40
    client = TestClient(create_app(Config(str(store), "offen", rep.ACTOR, token)), base_url="http://127.0.0.1:8765",
                        follow_redirects=False)
    assert client.get(f"/?token={token}").status_code == 303
    for path in ("/artikel/bericht/vorschau", "/artikel/bericht/arbeitsfassung.md"):
        response = client.get(path)
        assert response.status_code == 200 and response.content == decided[-1]
        assert "Der Verband schreibt dazu" in response.text
    assert len(decided) == 2
    drop_level(store)
    for path in ("/artikel/bericht/vorschau", "/artikel/bericht/arbeitsfassung.md"):
        response = client.get(path)
        assert response.status_code != 200 and "Der Verband schreibt dazu" not in response.text
        assert "protection level" in response.text or "Schutzstufe" in response.text or response.status_code >= 400


# == the subjects: every basis that is used, cited or not ============================================

def test_an_article_version_names_also_the_sources_it_does_not_cite(setup, tmp_path):
    """Evidence that contradicts or only gives context is not cited in the export, but the claim rests on it:
    its original counts. (Until K1 only the originals of supporting evidence were checked.)"""
    s = setup
    context_source = store_original(s["ctx"], "Ein Gutachten widerspricht: Der Deckel war nie gefordert worden.",
                                    "gutachten.txt")
    s["cases"].add("f", context_source.sha256, role="source", label="Gutachten", authority=AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual"))
    s["knowledge"].add_quote(s["claim"], sha256=context_source.sha256, quote="Der Deckel war nie gefordert worden",
                             actor="jutta", direction="contradicts")
    s["knowledge"].assess(s["claim"], decision="confirmed", note="trotz Widerspruch", actor="anna",
                          state=s["knowledge"].status(s["claim"])["state"])
    review_and_approve(s)
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert check["obstacles"] == []
    assert context_source.sha256 not in {source["sha256"] for source in check["sources"]}     # not cited
    subject = s["articles"].output_subject("bericht", purpose=PURPOSE)
    subject.shown()
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert facts.complete and not facts.working and not facts.obstacles
    # the cited statement, the uncited contradicting source, and both Fassungen of the Vorschrift mark
    assert set(facts.originals) == {s["statement"].sha256, context_source.sha256, s["t1"].sha256, s["t2"].sha256}
    # a second copy of the uncited source that forbids referencing stops the export at the decision
    record = OriginalRecord(b"Ein Gutachten widerspricht: Der Deckel war nie gefordert worden.", "local_file",
                            "document", "gutachten.txt", "https://example.test/gutachten.txt",
                            "https://example.test/gutachten.txt", "2026-11-25T10:00:00+00:00", "text/plain", 200,
                            {"public_url": "https://example.test/gutachten.txt"})
    s["ctx"].originals().put(record, restrictions=SourceRestrictions(OPEN.purpose, frozenset(
        OPEN.allowed_operations) - {Operation.REFERENCE}), authority=AUTHORITY)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    assert context_source.sha256[:12] in refused.value.obstacles[0]
    assert not (tmp_path / "aus").exists() and s["exporter"].exports() == []


def test_the_facts_of_a_subject_are_read_without_writing(setup):
    """A released export asks inside the transaction that records it: a subject that swept or recorded
    anything there would wait for its own lock."""
    s = setup
    review_and_approve(s)
    subject = s["articles"].output_subject("bericht", purpose=PURPOSE)
    subject.shown()
    claims = s["knowledge"].output_subject([s["claim"]])
    with s["knowledge"]._transaction() as db:
        before = db.execute("SELECT total_changes()").fetchone()[0]
        assert subject.facts(s["ctx"], AUTHORITY).complete
        assert claims.facts(s["ctx"], AUTHORITY).originals == (s["statement"].sha256,)
        assert db.execute("SELECT total_changes()").fetchone()[0] == before


def test_a_released_subject_needs_the_approval_and_what_was_shown(setup):
    s = setup
    subject = s["articles"].output_subject("bericht", purpose=PURPOSE)
    subject.shown()
    assert any("not approved" in text for text in subject.facts(s["ctx"], AUTHORITY).obstacles)
    review_and_approve(s)
    unprepared = s["articles"].output_subject("bericht", purpose=PURPOSE)       # nothing was made from it
    assert any("not prepared" in text for text in unprepared.facts(s["ctx"], AUTHORITY).obstacles)
    other = s["articles"].output_subject("bericht", purpose="Ein anderer Zweck")
    other.shown()
    assert any("not approved" in text for text in other.facts(s["ctx"], AUTHORITY).obstacles)
    good = s["articles"].output_subject("bericht", purpose=PURPOSE)
    good.shown()
    assert good.facts(s["ctx"], AUTHORITY).obstacles == ()
    s["knowledge"].block("claim", s["claim"], reason="privacy", actor="jutta")   # after the page was made
    assert any("hidden while the output was made" in text for text in good.facts(s["ctx"], AUTHORITY).obstacles)


def test_a_collection_is_decided_for_the_versions_it_names_also_older_ones(setup, tmp_path):
    """A collection keeps naming the article version it was built from. Its subject resolves that version,
    not the article's latest, with everything that version rests on."""
    s = setup
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("band", title="Band", kind="dossier", actor="jutta")
    collections.save("band", [("bericht", 1)], actor="jutta")
    collections.approve("band", purpose=PURPOSE, actor="anna")
    s["articles"].save("bericht", "# Neu\n\nEin ganz anderer Text ohne Quellen. {: .einordnung}\n", actor="jutta")
    assert s["articles"].version("bericht")["number"] == 2
    subject = collections.output_subject("band", purpose=PURPOSE)
    for position in (1,):
        subject.part(position).shown()
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert facts.complete and facts.obstacles == ()
    assert set(facts.originals) == {s["statement"].sha256, s["t1"].sha256, s["t2"].sha256}   # those of version 1
    result = collections.export("band", tmp_path / "band", purpose=PURPOSE, actor="jutta")
    assert result["parts"] == 1 and (tmp_path / "band" / "01-bericht.html").is_file()
    # the statement behind version 1 is blocked: the next export of the collection is refused
    knowledge = s["knowledge"]
    knowledge.block("text_version", knowledge.text_versions_of(s["statement"].sha256)[0]["id"], reason="privacy",
                    actor="jutta")
    with pytest.raises(KnowledgeError):
        Collections(Articles(KnowledgeStore(s["ctx"], AUTHORITY))).export("band", tmp_path / "band-2", purpose=PURPOSE,
                                                                          actor="jutta")
    assert not (tmp_path / "band-2").exists()


def test_subjects_are_made_by_their_resolvers_only(setup):
    from open_intelligence.cases import subjects as case_subjects
    from open_intelligence.knowledge import subjects
    s = setup
    for make in (lambda: subjects.ArticleVersionSubject(object(), s["articles"], "bericht", None, None),
                 lambda: subjects.ClaimsSubject(object(), s["knowledge"], (s["claim"],)),
                 lambda: subjects.CollectionVersionSubject(object(), None, "band", None, PURPOSE),
                 lambda: case_subjects.CaseSubject(object(), s["cases"], "f")):
        with pytest.raises(StoreError, match="made by its resolver"):
            make()

    class Lookalike(subjects.ArticleVersionSubject):       # a subclass is not the class the decision knows
        pass
    fake = Lookalike.__new__(Lookalike)
    fake.reference, fake.kind = "x", "article_version"
    with pytest.raises(StoreError, match="no subject made by a resolver"):
        protection.decide_output(s["ctx"], AUTHORITY, fake, Output.INTERNAL, "x", files=[("a", "0" * 64, 1)],
                                 target=None, operation="op")
    assert set(protection.RESOLVERS) == {"originals", "article_version", "collection_version", "claims", "book", "case"}


def test_a_case_names_every_member_and_what_goes_out_in_full(setup):
    s = setup
    hint = store_original(s["ctx"], "Ein nur vorgeschlagenes Papier.", "vorschlag.txt")
    s["cases"].add("f", hint.sha256, role="source", label="Vorschlag", authority=AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual"), status="proposed")
    subject = s["cases"].output_subject("f")
    assert any("nothing was prepared" in text for text in subject.facts(s["ctx"], AUTHORITY).obstacles)
    subject.made_from([s["statement"].sha256, s["t1"].sha256], full_text=[s["t1"].sha256])
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert set(facts.originals) == {s["statement"].sha256, s["t1"].sha256, s["t2"].sha256, hint.sha256}
    assert facts.full_text == (s["t1"].sha256,) and facts.complete and facts.obstacles == ()
    with pytest.raises(StoreError, match="no member of the case"):
        s["cases"].output_subject("f").made_from(["f" * 64])
    with pytest.raises(StoreError, match="no member of the case"):      # in full, but not in the output
        s["cases"].output_subject("f").made_from([s["t1"].sha256], full_text=[s["t2"].sha256])
    # a case deleted and made again under the same name is another case: the subject of the first refuses
    from open_intelligence.knowledge.store import READ_OPERATIONS
    s["cases"].delete("f", authority=cli_common.operator_authority("jutta", set(READ_OPERATIONS)), actor="jutta")
    s["cases"].create("f", title="F", actor="jutta")
    assert not subject.facts(s["ctx"], AUTHORITY).complete


def test_claims_as_a_subject_carry_their_sources_and_the_level_of_their_bases(setup):
    s = setup
    subject = s["knowledge"].output_subject([s["claim"]])
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert facts.originals == (s["statement"].sha256,) and facts.complete and not facts.obstacles
    s["knowledge"].block("claim", s["claim"], reason="privacy", actor="jutta")
    assert any("may not be shown" in text for text in subject.facts(s["ctx"], AUTHORITY).obstacles)
    with pytest.raises(KnowledgeError):
        s["knowledge"].output_subject([999])


# == review of checkpoint 2 ===========================================================================
# B1: the subject is bound to what the output was made from

CASE_WAYS = ("case package (3)", "case compare (4)", "coverage page (7)", "order file (8)")


@pytest.mark.parametrize("way", CASE_WAYS)
@pytest.mark.parametrize("change", ["removed", "exchanged"])
def test_a_document_that_leaves_the_case_while_the_output_is_made_stops_it(tmp_path, monkeypatch, way, change):
    """The content was made from the case as it was; then a document is removed (or exchanged for another);
    then the writer decides. On ``9049c1e`` the decision looked at the members of that moment only: the removed
    document was no longer checked and its content went out."""
    store = workspace(tmp_path)
    ctx, letter, law, order = a_case(store, "offen", tmp_path)
    cases = CaseStore(ctx)
    other = rep.put(ctx, "Ein anderes Papier. " + rep.STATEMENT, "anderes.txt", "lobbyregister")
    done = []

    def the_case_changes():
        if not done:
            done.append(True)
            member = next(m for m in cases.members("f") if m.sha256 == letter.sha256)
            cases.remove("f", member.id, reason="gehört nicht zum Vorhaben", actor=rep.ACTOR,
                         authority=cli_common.operator_authority(rep.ACTOR, {Operation.READ}))
            if change == "exchanged":
                cases.add("f", other.sha256, role="source", label="Anderes Papier", authority=rep.AUTH,
                          actor=rep.ACTOR, found_by=FoundBy.of("manual"))
    if "package" in way:
        # the package decides inside the transaction that records the release, which keeps every other writer
        # of the case out; the change comes after the pages were made and before that transaction begins
        real_recording = CaseStore.recording_release

        def recording(self, *args, **options):
            the_case_changes()
            return real_recording(self, *args, **options)
        monkeypatch.setattr(CaseStore, "recording_release", recording)
    else:
        real = output.Staging.release

        def release(self, *args, **options):
            assert any(self.path.iterdir())
            the_case_changes()
            return real(self, *args, **options)
        monkeypatch.setattr(output.Staging, "release", release)
    out = tmp_path / "aus"
    code, line = rep.quiet(*WAYS[way](store, "offen", out, letter, order))
    monkeypatch.undo()
    assert done == [True]
    nothing_left(store, tmp_path, out)
    assert code != 0 and "changed while the output was made" in line, f"{way}: {line}"
    if "package" in way:
        assert cases.releases("f") == []


def test_a_removed_document_is_still_checked_by_the_decision(tmp_path):
    """Not only refused for the change: what the output was made from stays in the facts, so the original
    that left the case is among those the decision reads."""
    store = workspace(tmp_path)
    ctx, letter, law, order = a_case(store, "offen", tmp_path)
    cases = CaseStore(ctx)
    subject = cases.output_subject("f")
    subject.made_from([letter.sha256, law.sha256])
    member = next(m for m in cases.members("f") if m.sha256 == letter.sha256)
    cases.remove("f", member.id, reason="falsch", actor=rep.ACTOR,
                 authority=cli_common.operator_authority(rep.ACTOR, {Operation.READ}))
    facts = subject.facts(ctx, AUTHORITY_OUT)
    assert letter.sha256 in facts.originals and facts.obstacles


def test_evidence_or_approval_that_changes_while_an_article_is_exported_stops_it(setup, tmp_path):
    """The same for article and collection outputs: the page was made from one evidence state of each cited
    claim and under one approval. If either is another one at the decision, nothing leaves, and the originals
    the page was made from stay among those the decision checks."""
    s = setup
    review_and_approve(s)
    subject = s["articles"].output_subject("bericht", purpose=PURPOSE)
    subject.shown()
    assert subject.facts(s["ctx"], AUTHORITY).obstacles == ()
    # the quote the page shows is replaced by one from another document of the case
    other = store_original(s["ctx"], "Ein zweites Papier: Der Verband fordert einen Kostendeckel.", "zweites.txt")
    s["cases"].add("f", other.sha256, role="source", label="Zweites Papier", authority=AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual"))
    evidence = next(e for e in s["knowledge"].evidence(s["claim"]) if e["active"])
    s["knowledge"].add_quote(s["claim"], sha256=other.sha256, quote="Der Verband fordert einen Kostendeckel",
                             actor="jutta", replaces=evidence["id"])
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert any("evidence of claim" in text and "changed while the output was made" in text for text in facts.obstacles)
    assert {s["statement"].sha256, other.sha256} <= set(facts.originals)      # the old source and the new one
    # and through a collection that names the version
    collections = Collections(s["articles"])
    collections.create("band", title="Band", kind="dossier", actor="jutta")
    collections.save("band", [("bericht", 1)], actor="jutta")
    whole = collections.output_subject("band", purpose=PURPOSE)
    whole.part(1)._shown_claims = dict(subject._shown_claims)      # as made before the evidence changed
    whole.part(1)._shown_hidden = subject._shown_hidden
    assert any("changed while the output was made" in text for text in whole.facts(s["ctx"], AUTHORITY).obstacles)


def test_an_approval_given_anew_while_the_export_is_made_stops_it(setup):
    s = setup
    review_and_approve(s)
    subject = s["articles"].output_subject("bericht", purpose=PURPOSE)
    subject.shown()
    s["articles"].set_status("bericht", "draft", actor="anna", note="noch einmal ansehen")
    review_and_approve(s)                                   # approved again: another approval than the page saw
    assert any("approval" in text and "changed while the output was made" in text
               for text in subject.facts(s["ctx"], AUTHORITY).obstacles)


# B2, B3: what became of the output when its record fails; taking back only through the writer

def a_last_step_fails(monkeypatch):
    """The output is placed and found as checked; then giving it its permissions fails (``IN_TARGET``)."""
    def open_up(fd, modes=None):
        raise OSError(13, "Permission denied")
    monkeypatch.setattr(output, "_open_up", open_up)


@pytest.mark.parametrize("failure", ["the commit fails", "a last step of the writer fails"])
@pytest.mark.parametrize("kind", ["article", "collection", "package"])
def test_an_output_that_is_not_recorded_is_taken_back_by_the_writer(setup, tmp_path, monkeypatch, kind, failure):
    """Whether the writer returned or raised after placing: if the record is not committed, the output does
    not stay. On ``9049c1e`` an error of the writer after the placing (``in target``) left the folder in the
    target without a record, because only a successful return counted as moved."""
    s = setup
    review_and_approve(s)
    out = tmp_path / "aus"
    collections = Collections(s["articles"])
    if kind == "collection":
        collections.create("band", title="Band", kind="dossier", actor="jutta")
        collections.save("band", [("bericht", 1)], actor="jutta")
        collections.approve("band", purpose=PURPOSE, actor="anna")
    if failure == "the commit fails":
        owner, name = (CaseStore, "recording_release") if kind == "package" else (type(s["knowledge"]), "_transaction")
        real = getattr(owner, name)

        @contextmanager
        def failing(self, *args, **options):
            with real(self, *args, **options) as inner:
                yield inner
                if out.exists():
                    raise sqlite3.OperationalError("disk I/O error")
        monkeypatch.setattr(owner, name, failing)
    else:
        a_last_step_fails(monkeypatch)
    with pytest.raises(Exception) as raised:
        if kind == "article":
            s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
        elif kind == "collection":
            collections.export("band", out, purpose=PURPOSE, actor="jutta")
        else:
            package.build(s["cases"], "f", out, recipient="E", purpose="W", actor="jutta",
                          store_root=str(s["ctx"].root), workspace="fall", pdf=False)
    monkeypatch.undo()
    assert not os.path.lexists(out), f"left without a record: {raised.value}"
    assert getattr(raised.value, "output", None) == output.TAKEN_BACK
    assert s["exporter"].exports() == [] and collections.exports() == [] and s["cases"].releases("f") == []
    assert not [p.name for p in tmp_path.iterdir() if p.name.startswith(".")]


@pytest.mark.parametrize("kind", ["article", "package"])
def test_taking_back_touches_nothing_that_is_not_the_output_and_says_so(setup, tmp_path, monkeypatch, kind):
    """The commit fails after the move, and meanwhile something else stands at the target's name. The direct
    ``rmtree`` of ``9049c1e`` deleted whatever stood there and reported nothing. The writer removes only what
    it placed: the foreign folder stays, and the error says that the output could not be taken back."""
    s = setup
    review_and_approve(s)
    out, aside = tmp_path / "aus", tmp_path / "beiseite"
    owner, name = (CaseStore, "recording_release") if kind == "package" else (type(s["knowledge"]), "_transaction")
    real = getattr(owner, name)

    @contextmanager
    def failing(self, *args, **options):
        with real(self, *args, **options) as inner:
            yield inner
            if out.exists():
                out.rename(aside)                       # someone moves the output away …
                out.mkdir()
                (out / "fremd.txt").write_text("gehört nicht zur Ausgabe")     # … and puts something else there
                raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(owner, name, failing)
    with pytest.raises(Exception) as raised:
        if kind == "article":
            s["exporter"].export("bericht", out, purpose=PURPOSE, actor="jutta")
        else:
            package.build(s["cases"], "f", out, recipient="E", purpose="W", actor="jutta",
                          store_root=str(s["ctx"].root), workspace="fall", pdf=False)
    monkeypatch.undo()
    assert (out / "fremd.txt").read_text() == "gehört nicht zur Ausgabe"
    assert getattr(raised.value, "output", None) == output.UNKNOWN and "not known" in str(raised.value)
    assert isinstance(raised.value.__cause__, sqlite3.OperationalError)
    assert s["exporter"].exports() == [] and s["cases"].releases("f") == []


def test_a_refusal_keeps_saying_what_became_of_the_output(setup, tmp_path, monkeypatch):
    """A refusal of the writer becomes an ``ExportError`` for the caller; what it says about the output must
    not get lost on the way."""
    s = setup
    review_and_approve(s)
    drop = WorkspaceRegistry(s["ctx"].root)
    real = output.Staging.release

    def release(self, *args, **options):
        path = drop.path(drop.resolve("fall").workspace_id) / MANIFEST
        data = json.loads(path.read_text())
        data.pop("protection", None)
        path.write_text(json.dumps(data))
        return real(self, *args, **options)
    monkeypatch.setattr(output.Staging, "release", release)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "aus", purpose=PURPOSE, actor="jutta")
    assert refused.value.output == output.NOT_PLACED and not (tmp_path / "aus").exists()


# B4: reports and other files handed to a package

REPORT_FACTS = "---\nAutorin: Jutta\nStand: 29.11.2026\nHilfsmittel: keine\nGeprüft durch: Anna\n---\n"


def package_with(s, tmp_path, report_text=None, *, report_path=None, confirmed=True, **options):
    path = report_path
    if report_text is not None:
        path = tmp_path / "bericht.md"
        path.write_text(report_text, encoding="utf-8")
    return package.build(s["cases"], "f", tmp_path / "paket", recipient="E", purpose="W", actor="jutta",
                         store_root=str(s["ctx"].root), workspace="fall", pdf=False,
                         reports=[path] if path else [], reports_confirmed=confirmed, **options)


def test_a_report_in_the_persons_own_words_still_goes_into_a_package(setup, tmp_path):
    note = package_with(setup, tmp_path, REPORT_FACTS + "# Auswertung\n\nDer Verband äußert sich [[S1]].\n")
    assert note["reports"][0]["marks"] == 1 and (tmp_path / "paket" / "index.html").is_file()


def test_a_working_copy_of_an_article_is_no_report(setup, tmp_path):
    """``article export`` writes a Markdown file that has every fact a report needs. Handed to a package it
    would carry an article past its approval. It says of itself that it is no release, and is refused."""
    s = setup
    copy = s["articles"].export_markdown("bericht")
    assert "nicht zur Weitergabe" in copy
    for text in (copy, re.sub(r"\[\[[^\]]*\]\]", "", copy)):          # also with its marks taken out
        with pytest.raises(package.PackageError, match="internal working copy"):
            package_with(s, tmp_path, text)
    assert not (tmp_path / "paket").exists() and s["cases"].releases("f") == []


def test_a_report_that_carries_protected_content_of_the_workspace_is_refused(setup, tmp_path):
    s = setup
    with pytest.raises(package.PackageError, match="cites claims or shares"):
        package_with(s, tmp_path, REPORT_FACTS + f"# Auswertung\n\nDazu [[A{s['claim']}]].\n")
    wording = s["knowledge"].claim(s["claim"])["text"]
    s["knowledge"].block("claim", s["claim"], reason="privacy", actor="jutta")
    with pytest.raises(package.PackageError) as refused:
        package_with(s, tmp_path, REPORT_FACTS + f"# Auswertung\n\n{wording}\n")
    assert "repeats the wording of hidden claim" in str(refused.value) and wording[:30] not in str(refused.value)
    assert not (tmp_path / "paket").exists() and s["cases"].releases("f") == []


def test_a_file_inside_the_store_is_no_report_and_page_names_are_only_names(setup, tmp_path):
    s = setup
    inside = s["ctx"].directory / "notiz.md"
    inside.write_text(REPORT_FACTS + "# Auswertung\n\nText.\n", encoding="utf-8")
    with pytest.raises(package.PackageError, match="inside the store"):
        package_with(s, tmp_path, report_path=inside)
    earlier = tmp_path / "ergebnis.json"
    for content in ('{"history": {"chains": [{"id": "Vertrauliche Angabe 4711"}]}}', '{"kein": "Verlauf"}', "nicht json"):
        earlier.write_text(content)
        with pytest.raises(package.PackageError) as refused:
            package_with(s, tmp_path, keep_names_from=earlier)
        assert "--keep-page-names" in str(refused.value) and "4711" not in str(refused.value)
    assert not (tmp_path / "paket").exists()


# the owner's decisions 2 and 3: full texts, bans and recorded permissions

def stored(ctx, text, name, provider, **metadata):
    record = OriginalRecord(text.encode(), provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00", "text/plain", 200, metadata)
    return ctx.originals().put(record, restrictions=public_restrictions(), authority=rep.AUTH).retrieval


def copy_of(store, retrieval, out, *extra):
    from open_intelligence.acquisition import cli as acquisition_cli
    return rep.quiet(acquisition_cli.main, ["originals", "export", retrieval.retrieval_id, "--output", str(out),
                                            *extra, *rep.common(store, "offen")])


def test_a_copy_to_hand_on_is_a_full_text_and_a_ban_is_not_passed_by(tmp_path):
    """Decision 2: a copy is the whole original. As a personal working copy it is written (level and blocks);
    handed on, the rule for full texts applies: an official document goes out, a statement that may only be
    quoted does not, and a document whose source forbids passing it on in full never does."""
    store = workspace(tmp_path)
    ctx = cli_common.context(str(store), "offen")
    official = stored(ctx, rep.LAW, "drucksache.txt", "dip")
    statement = stored(ctx, rep.STATEMENT, "stellungnahme.txt", "lobbyregister")
    banned = stored(ctx, "Gesperrter Volltext. " + rep.LAW, "gesperrt.txt", "dip", full_text_disclosure=False)
    for number, (retrieval, handed_on) in enumerate(((official, None), (statement, "needs a recorded permission"),
                                                     (banned, "may not be passed on in full"))):
        own, third = tmp_path / f"eigen-{number}.txt", tmp_path / f"weiter-{number}.txt"
        code, line = copy_of(store, retrieval, own)
        assert code == 0 and "personal working copy, not for passing on" in line and own.is_file()
        code, line = copy_of(store, retrieval, third, "--for-third-parties")
        if handed_on is None:
            assert code == 0 and "a copy to hand on" in line and third.is_file()
        else:
            assert code != 0 and handed_on in line and not third.exists(), line     # and no working copy instead
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("weiter")) == ["weiter-0.txt"]


def decide_case(ctx, cases, sha_full, permissions=None):
    subject = cases.output_subject("f")
    subject.made_from(full_text=sha_full, permissions=permissions)
    permit = protection.decide_output(ctx, AUTHORITY_OUT, subject, Output.THIRD_PARTY, "Weitergabe",
                                      files=[("a", "0" * 64, 1)], target=None, operation="op")
    protection.withdraw(permit)
    return permit.record()


def test_every_full_text_of_a_package_is_named_and_a_permission_is_recorded_as_one(tmp_path):
    """Decision 3: a document that goes out in full on the operator's recorded permission is named to the
    decision as a full text, with the permission. Without one it is refused; with one it is allowed and the
    permit says on whose word; a ban of the source is lifted by no reason."""
    store = workspace(tmp_path)
    ctx, letter, law, order = a_case(store, "offen", tmp_path)
    cases = CaseStore(ctx)
    with pytest.raises(StoreError, match="needs a recorded permission"):
        decide_case(ctx, cases, [letter.sha256])
    record = decide_case(ctx, cases, [letter.sha256, law.sha256], {letter.sha256: "Erlaubnis des Verbands vom 1.11.2026"})
    assert sorted(record["full_text"]) == sorted([letter.sha256, law.sha256])
    assert record["full_text_permissions"] == [{"sha256": letter.sha256, "basis": "recorded by the operator",
                                                "permission": "Erlaubnis des Verbands vom 1.11.2026"}]
    for bad in ({law.sha256: ""}, {letter.sha256: "x" * 501}, {letter.sha256: "Zeile\nzwei\x00"}):
        with pytest.raises(StoreError):
            decide_case(ctx, cases, [letter.sha256, law.sha256], bad)
    out = tmp_path / "paket"                       # through the command: the package names both in full
    code, line = rep.quiet(case_cli_main(), ["package", "f", "--out", str(out), "--recipient", "E", "--purpose", "W",
                                             "--full-text", "S1=Erlaubnis des Verbands", "--no-pdf",
                                             *rep.common(store, "offen")])
    assert code == 0, line
    note = json.loads((out / "freigabe.json").read_text())
    assert [(d["included"], d.get("permission")) for d in note["documents"]] == [
        ("vollständig", "Erlaubnis des Verbands"), ("vollständig", None)]


def test_a_ban_on_full_texts_is_not_lifted_by_a_reason_someone_types(tmp_path):
    store = workspace(tmp_path)
    ctx = cli_common.context(str(store), "offen")
    banned = stored(ctx, rep.STATEMENT, "stellungnahme.txt", "lobbyregister", full_text_disclosure=False)
    law = rep.put(ctx, rep.LAW, "drucksache.txt", "dip")
    order = rep.order_file(tmp_path, banned.sha256, law.sha256)
    assert rep.quiet(case_cli_main(), ["import", "f", str(order), *rep.common(store, "offen")])[0] == 0
    cases = CaseStore(ctx)
    with pytest.raises(StoreError, match="a recorded permission does not lift this ban"):
        decide_case(ctx, cases, [banned.sha256], {banned.sha256: "Der Verband hat es mündlich erlaubt"})
    out = tmp_path / "paket"
    code, line = rep.quiet(case_cli_main(), ["package", "f", "--out", str(out), "--recipient", "E", "--purpose", "W",
                                             "--full-text", "S1=Der Verband hat es erlaubt", "--no-pdf",
                                             *rep.common(store, "offen")])
    assert code != 0 and not out.exists() and cases.releases("f") == [], line


def case_cli_main():
    from open_intelligence.cases import cli
    return cli.main


# remaining conditions of the review of ``aab3125``

def test_a_package_with_reports_needs_the_operators_confirmation_of_their_origin(setup, tmp_path):
    """No check recognizes every protected content in a text a person wrote. So the operator says expressly
    that the reports are theirs to pass on; without that nothing is built, with it the statement is recorded."""
    s = setup
    text = REPORT_FACTS + "# Auswertung\n\nDer Verband äußert sich [[S1]].\n"
    with pytest.raises(package.PackageError, match="needs the operator's confirmation"):
        package_with(s, tmp_path, text, confirmed=False)
    assert not (tmp_path / "paket").exists() and s["cases"].releases("f") == []
    note = package_with(s, tmp_path, text)
    assert note["reports_confirmation"] == {"by": "jutta", "statement": package.REPORT_CONFIRMATION}
    assert json.loads((tmp_path / "paket" / "freigabe.json").read_text())["reports_confirmation"]["by"] == "jutta"
    code, line = rep.quiet(case_cli_main(), ["package", "f", "--out", str(tmp_path / "p2"), "--recipient", "E",
                                             "--purpose", "W", "--no-pdf", "--report", str(tmp_path / "bericht.md"),
                                             "--actor", "jutta", "--store", str(s["ctx"].root), "--workspace", "fall"])
    assert code != 0 and "--confirm-report-origin" in line and not (tmp_path / "p2").exists()
    note = package_with(s, tmp_path / "ohne", None) if (tmp_path / "ohne").mkdir() is None else None
    assert "reports_confirmation" not in note                    # a package without reports needs none


def test_a_report_is_checked_again_right_before_the_decision(setup, tmp_path, monkeypatch):
    """The report passed the check when the build began. While the pages are made, the claim whose wording it
    repeats is blocked. The check runs again before the decision: nothing leaves, nothing is recorded."""
    s = setup
    wording = s["knowledge"].claim(s["claim"])["text"]
    real, done = package._build, []

    def build(*args, **options):
        made = real(*args, **options)
        done.append(True)
        s["knowledge"].block("claim", s["claim"], reason="privacy", actor="jutta")
        return made
    monkeypatch.setattr(package, "_build", build)
    with pytest.raises(package.PackageError, match="repeats the wording of hidden claim"):
        package_with(s, tmp_path, REPORT_FACTS + f"# Auswertung\n\n{wording}\n")
    assert done == [True] and not (tmp_path / "paket").exists() and s["cases"].releases("f") == []

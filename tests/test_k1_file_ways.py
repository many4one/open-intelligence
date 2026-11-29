"""K1, checkpoint 2 (ADR-079): every file way is decided by ``data/protection`` and put out by ``data/output``.

Driven through the command-line entry points and the stores, as an operator does. For each way: the
refusals (level, blocked and forbidding sources, internal uploads, changes while the output is made), that
nothing lies in the target after a refusal, and that what is permitted still works. The subjects the knowledge
layer and the cases make for the decision are tested here as well: which sources they name, and that a caller
cannot have one thing checked and put out another."""

from contextlib import contextmanager
import json
import os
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
from test_k1_regressions import WAYS, a_case, rep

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


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("obstacle", sorted(OBSTACLES))
def test_a_source_that_may_not_be_passed_on_stops_every_way_to_third_parties(tmp_path, way, obstacle):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path, upload=obstacle == "internal upload")
    if obstacle == "blocked":
        block(ctx, letter, rep.SHARED[:60])
    elif obstacle.startswith("a copy"):
        second_copy(ctx, letter, rep.STATEMENT, NO_REFERENCE)
    out = tmp_path / "aus"
    call, arguments = WAYS[way](store, "offen", out, letter, order)
    code, line = rep.quiet(call, arguments)
    nothing_left(store, tmp_path, out)
    assert code != 0, f"{way}: exit {code}, {line}"
    if not (obstacle == "blocked" and "(5)" not in way and "(7)" not in way and "(8)" not in way):
        # (a blocked document cannot even be read for the pages; the message is then the reader's)
        assert OBSTACLES[obstacle] in line, f"{way}: {line}"


def test_an_original_that_was_deleted_stops_the_ways_of_its_case(tmp_path):
    store = workspace(tmp_path)
    ctx, letter, _, order = a_case(store, "offen", tmp_path)
    case = CaseStore(ctx)
    subject = case.output_subject("f")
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


def test_compare_pages_show_only_excerpts_of_a_document_that_may_not_go_out_in_full(tmp_path):
    """The statement of the Lobbyregister may be quoted, not passed on in full: its page shows the passages
    with shared wording, as in a package; the official document goes out in full."""
    store = workspace(tmp_path)
    _, letter, law, order = a_case(store, "offen", tmp_path)
    out = tmp_path / "aus"
    assert rep.quiet(comparison_cli.main, [str(order), "--out", str(out), *rep.common(store, "offen")])[0] == 0
    statement = (out / "text-S1.html").read_text()
    assert "(Ausschnitte)" in statement and "(Ausschnitte)" not in (out / "text-T1.html").read_text()
    record = json.loads((out / "ergebnis.json").read_text())
    assert [d.get("excerpt_only", False) for d in record["documents"]] == [True, False]
    assert "Begründung." in (out / "text-T1.html").read_text()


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
    real = type(ctx).blocked_originals
    try:
        type(ctx).blocked_originals = lambda self: real(self) | {blocked.sha256}
        again = tmp_path / "ftm-2"
        assert graph_cli.main(["export-ftm", "--output", str(again), *common]) != 0
        assert "blocked" in capsys.readouterr().err and not again.exists()
    finally:
        type(ctx).blocked_originals = real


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
    return rep.quiet(knowledge_cli.main, [*arguments, *rep.common(store, "offen")])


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

    def respond(ctx_, authority, subject, way, purpose, body):
        assert way is Output.INTERNAL
        answer = real(ctx_, authority, subject, way, purpose, body)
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
                 lambda: case_subjects.CaseSubject(object(), s["cases"], "f", ())):
        with pytest.raises(StoreError, match="made by its resolver"):
            make()

    class Lookalike(subjects.ArticleVersionSubject):       # a subclass is not the class the decision knows
        pass
    fake = Lookalike.__new__(Lookalike)
    fake.reference, fake.kind = "x", "article_version"
    with pytest.raises(StoreError, match="no subject made by a resolver"):
        protection.decide_output(s["ctx"], AUTHORITY, fake, Output.INTERNAL, "x", files=[("a", "0" * 64, 1)],
                                 target=None, operation="op")
    assert set(protection.RESOLVERS) == {"originals", "article_version", "collection_version", "claims", "case"}


def test_a_case_names_every_member_and_what_goes_out_in_full(setup):
    s = setup
    hint = store_original(s["ctx"], "Ein nur vorgeschlagenes Papier.", "vorschlag.txt")
    s["cases"].add("f", hint.sha256, role="source", label="Vorschlag", authority=AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual"), status="proposed")
    subject = s["cases"].output_subject("f", full_text=[s["t1"].sha256])
    facts = subject.facts(s["ctx"], AUTHORITY)
    assert set(facts.originals) == {s["statement"].sha256, s["t1"].sha256, s["t2"].sha256, hint.sha256}
    assert facts.full_text == (s["t1"].sha256,) and facts.complete
    gone = s["cases"].output_subject("f", full_text=["f" * 64])
    assert gone.facts(s["ctx"], AUTHORITY).obstacles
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

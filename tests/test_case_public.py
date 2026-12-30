"""What the connectors of a case fetch lies in the public area (ADR-084, owner decision of 30.12.2026), except where the
workspace keeps it to itself. Scripted answers of the official interfaces, no network."""

import sqlite3

import pytest

import test_bundestag_hearings as hearing_test
import test_case_collect as collect_test
import test_ministry_consultation as consultation_test
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.destination import PublicFirst, store_for
from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import FAILED, OK, PARTIAL, context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli

KEEPER = OperatorAuthority("tester", "open-source-research",
                           frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
WAYS = {
    "collect": (collect_test, ["--dip-vorgang", "334922", "--draft-bill"], {"dip", "lobbyregister", "ministry-draft-bill"}),
    "hearing": (hearing_test, [hearing_test.HEARING], {"bundestag-anhoerung"}),
    "consultation": (consultation_test, [consultation_test.PAGE_URL], {"ministerium-stellungnahme"}),
}


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name, level in (("fall", "standard"), ("zweiter", "standard"), ("streng", "keine_externe_ki")):
        WorkspaceRegistry(root).create(name, actor="tester", purpose="test", protection=level)
    return root


@pytest.fixture
def serve(monkeypatch):
    monkeypatch.setenv("DIP_API_KEY", "dip-test")
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", "lobby-test")

    def use(way):
        server = WAYS[way][0].Server()
        monkeypatch.setattr(case_cli, "TRANSPORT", server)
        return server
    return use


def fetch(root, way, workspace="fall", case="f"):
    where = ["--actor", "tester", "--store", str(root), "--workspace", workspace]
    if case not in {c["name"] for c in CaseStore(context(root, workspace)).list()}:
        assert case_cli.main(["create", case, "--title", "Fall", *where]) == OK
    return case_cli.main([way, case, *WAYS[way][1], *where])


def held(root, workspace=None):
    store = context(root, workspace).originals()
    return store.list(authority=KEEPER) if store.exists() else []


def keep_as_before(monkeypatch):
    """The workspace's copies as the connectors stored them until this change."""
    monkeypatch.setattr(case_cli, "store_for", lambda ctx: ctx.originals())


def knowledge(root, capsys, *argv):
    assert knowledge_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"]) == 0
    return capsys.readouterr().out


def number_of(text, letter):
    return __import__("re").search(rf"\b{letter}(\d+)", text).group(1)


@pytest.mark.parametrize("way", WAYS)
def test_what_a_case_fetches_is_public_and_every_workspace_reads_it(root, serve, way):
    serve(way)
    assert fetch(root, way) in (OK, PARTIAL)
    assert held(root, "fall") == [] and {r.provider for r in held(root)} == WAYS[way][2]
    members = CaseStore(context(root, "fall")).members("f")
    assert members and {m.sha256 for m in members} <= {r.sha256 for r in held(root)}
    other = context(root, "zweiter")
    for retrieval in held(root):
        assert other.show_state(retrieval.sha256, (Operation.READ,), authority=KEEPER) == "ok"


@pytest.mark.parametrize("way", ["hearing", "consultation"])
def test_statements_of_others_stay_barred_from_being_passed_on_in_full(root, serve, way):
    serve(way)
    fetch(root, way)
    for retrieval in held(root):
        assert context(root, "zweiter").disclosure(retrieval.sha256, authority=KEEPER).barred


@pytest.mark.parametrize("way", WAYS)
def test_a_stricter_workspace_keeps_everything(root, serve, way):
    serve(way)
    assert fetch(root, way, "streng") in (OK, PARTIAL)
    assert held(root) == [] and {r.provider for r in held(root, "streng")} == WAYS[way][2]


@pytest.mark.parametrize("way", WAYS)
def test_a_second_run_stores_nothing_versioned_again(root, serve, way):
    server = serve(way)
    fetch(root, way)
    before = {(r.retrieval_id) for r in held(root) if r.metadata.get("version")}
    fetch(root, way, "zweiter", "g")                          # another workspace finds what the first one fetched
    assert {r.retrieval_id for r in held(root) if r.metadata.get("version")} == before and before
    assert held(root, "zweiter") == [] and server.urls


def test_an_unblocked_copy_of_the_workspace_becomes_public_when_fetched_again(root, serve, monkeypatch):
    serve("hearing")
    with monkeypatch.context() as m:
        keep_as_before(m)
        first = fetch(root, "hearing")
    own = held(root, "fall")
    assert own and held(root) == []
    assert fetch(root, "hearing") == first
    assert {r.sha256 for r in held(root)} == {r.sha256 for r in own}
    assert held(root, "fall") == own                                                       # its copies stay


@pytest.mark.parametrize("reason", ["privacy", "legal_requirement", "other"])
@pytest.mark.parametrize("target", ["text_version", "claim", "evidence"])
def test_what_the_workspace_blocked_does_not_become_public(root, serve, monkeypatch, capsys, target, reason):
    serve("hearing")
    with monkeypatch.context() as m:
        keep_as_before(m)
        fetch(root, "hearing")
    own = held(root, "fall")
    blocked = own[0]
    text = number_of(knowledge(root, capsys, "text", "prepare", blocked.sha256), "Textfassung T")
    if target == "text_version":
        number = text
    else:
        from open_intelligence.knowledge.store import KnowledgeStore, READ_OPERATIONS
        from open_intelligence.cli_common import operator_authority
        k = KnowledgeStore(context(root, "fall"), operator_authority("tester", READ_OPERATIONS))
        quote = k.read_text(int(text)).strip().splitlines()[0][:60]
        made = k.add_claim_with_quote("Aussage", kind="quellenaussage", actor="tester", rendering="sinngemaess",
                                      sha256=blocked.sha256, quote=quote)
        number = str(made["claim"] if target == "claim" else made["evidence"])
    knowledge(root, capsys, "block", target, number, "--reason", reason)
    fetch(root, "hearing")
    public = {r.sha256 for r in held(root)}
    assert blocked.sha256 not in public and public == {r.sha256 for r in own} - {blocked.sha256}
    assert len([r for r in held(root, "fall") if r.sha256 == blocked.sha256]) == 1          # and is not fetched twice


def _record(content, record_id="papier", kind="hearing-statement"):
    from open_intelligence.data.original_store import OriginalRecord
    url = "https://www.bundestag.de/resource/blob/1/papier.pdf"
    return OriginalRecord(content, "bundestag-anhoerung", kind, record_id, url, url, "2026-12-30T08:00:00+00:00",
                          "text/plain", 200, {"version": "1"})


def _put(store, content, **which):
    from open_intelligence.acquisition.common import web_source_restrictions
    return store.put(_record(content, **which), restrictions=web_source_restrictions(True), authority=KEEPER).retrieval


def _block(root, capsys, sha256, *how):
    number = number_of(knowledge(root, capsys, "text", "prepare", sha256), "Textfassung T")
    knowledge(root, capsys, "block", "text_version", number, "--reason", "privacy", *how)


@pytest.mark.parametrize("how", [[], ["--delete"]], ids=["blocked", "text deleted"])
@pytest.mark.parametrize("first_in", ["fall", None], ids=["held privately", "held publicly"])
def test_no_other_version_or_kind_of_a_blocked_document_becomes_public(root, capsys, first_in, how):
    ctx = context(root, "fall")
    first = _put(context(root, first_in).originals(), b"Erste Fassung des Papiers.\n")
    store = store_for(ctx)
    _block(root, capsys, first.sha256, *how)
    assert _put(store, b"Zweite Fassung des Papiers.\n").scope == ctx.scope
    assert _put(store, b"Volltext des Papiers.\n", kind="hearing-text").scope == ctx.scope
    assert _put(store, b"Erste Fassung des Papiers.\n", record_id="anders").scope == ctx.scope       # the same bytes
    assert _put(store, b"Ein anderes Papier.\n", record_id="frei").scope == "public"
    found = store.latest("bundestag-anhoerung", "hearing-statement", "frei", authority=KEEPER)
    assert found.scope == "public" and store.read(found.retrieval_id, authority=KEEPER)[1] == b"Ein anderes Papier.\n"


def test_a_blocked_public_document_is_not_fetched_again(root, serve, capsys):
    server = serve("hearing")
    fetch(root, "hearing")
    before = held(root)
    _block(root, capsys, before[0].sha256)
    asked = len(server.urls)
    fetch(root, "hearing")
    assert held(root) == before and held(root, "fall") == []
    assert before[0].source_url not in server.urls[asked:]


def test_a_blocked_history_comparison_keeps_its_versions(root, monkeypatch):
    from open_intelligence.data import blocks
    ctx = context(root, "fall")
    from open_intelligence.knowledge.store import KnowledgeStore, READ_OPERATIONS
    from open_intelligence.cli_common import operator_authority
    KnowledgeStore(ctx, operator_authority("tester", READ_OPERATIONS)).entries()
    kept = _put(ctx.originals(), b"Fassung im Verlauf.\n")
    real = blocks._rests_on
    monkeypatch.setattr(blocks, "RESTING_BY_INDEX", "SELECT 'history_ref', 1, 'privacy'")
    monkeypatch.setattr(blocks, "ROWS_BY_TABLE", "SELECT 'history_ref', 1, 'blocked', NULL, NULL, NULL")
    monkeypatch.setattr(blocks, "_rests_on", lambda db, kind, target: {kept.sha256} if kind == "history_ref"
                        else real(db, kind, target))
    assert blocks.touched_in(ctx.directory, [kept.sha256, "0" * 64]) == {kept.sha256}


def test_the_level_counts_for_every_document_of_a_run(root):
    ctx = context(root, "fall")
    store = store_for(ctx)
    assert _put(store, b"Eins.\n", record_id="eins").scope == "public"
    WorkspaceRegistry(root).set_protection("fall", "keine_externe_ki", actor="tester")
    assert _put(store, b"Zwei.\n", record_id="zwei").scope == ctx.scope
    assert store.latest("bundestag-anhoerung", "hearing-statement", "eins", authority=KEEPER) is None


def test_a_workspace_without_a_level_keeps_everything(root):
    import json
    ctx = context(root, "fall")
    [manifest] = [p for p in ctx.directory.glob("*.json") if "protection" in p.read_text()]
    manifest.write_text(json.dumps({k: v for k, v in json.loads(manifest.read_text()).items() if k != "protection"}))
    ctx = context(root, "fall")
    assert ctx.protection is None and _put(store_for(ctx), b"Eins.\n").scope == ctx.scope


def test_everything_stored_of_a_document_is_found_by_the_index(root):
    store = context(root, "fall").originals()
    made = [_put(store, f"{n}\n".encode(), kind=kind).sha256 for n, kind in enumerate("abca")]
    _put(store, b"andere\n", record_id="anderes", kind="b")
    assert sorted(store.digests_of("bundestag-anhoerung", "papier", authority=KEEPER)) == sorted(made)
    assert store.digests_of("dip", "papier", authority=KEEPER) == []


# -- what a person sees of them --------------------------------------------------------------------------------------

def _library(root, workspace="fall"):
    from open_intelligence.cli_common import operator_authority
    from open_intelligence.knowledge.store import KnowledgeStore, READ_OPERATIONS
    return KnowledgeStore(context(root, workspace), operator_authority(
        "tester", {*READ_OPERATIONS, Operation.REFERENCE}))


def test_the_library_and_its_search_hold_the_public_documents_of_the_cases(root, capsys):
    from open_intelligence.cases.store import FoundBy
    from open_intelligence.documents import cli as documents_cli
    from open_intelligence.knowledge import library, research
    where = ["--actor", "tester", "--store", str(root), "--workspace", "fall"]
    ctx = context(root, "fall")
    ours = _put(store_for(ctx), "Der Verband fordert einen Kostendeckel.\n".encode())
    unrelated = _put(context(root, None).originals(), "Ein Kostendeckel aus keinem Fall.\n".encode(), record_id="fremd")
    cases = CaseStore(ctx)
    cases.create("f", title="Fall", actor="tester")
    cases.add("f", ours.sha256, role="source", label="Papier", authority=KEEPER, actor="tester",
              found_by=FoundBy.of("bundestag-hearing"))
    knows, word = _library(root), "Kostendeckel"
    assert ours.scope == "public" and [r.sha256 for _, r in library.originals(knows)] == [ours.sha256]
    assert library.originals(_library(root, "zweiter")) == []
    assert documents_cli.main(["process", "--all", *where]) == OK
    assert ctx.document_index().current(unrelated.sha256) is None
    assert set(library.search(knows, word).hits) == {ours.sha256}
    assert set(library.search(knows, word, only={ours.sha256}).hits) == {ours.sha256}
    assert library.search(knows, word, only={unrelated.sha256}).hits == {}
    assert {h["sha256"] for h in library.search_partitions(knows, word)} == {ours.sha256}
    [found] = research.documents(ctx, knows.authority, word, person="tester")["results"]
    assert found["sha256"] == ours.sha256 and found["cases"] == [{"name": "f", "title": "Fall"}]
    # prepared in the public area too: still one stored copy, so one hit; what only that index holds is found there
    assert documents_cli.main(["process", "--all", *where[:4]]) == OK
    both = research.documents(ctx, knows.authority, word, person="tester")["results"]
    assert sorted(h["sha256"] for h in both) == sorted([ours.sha256, unrelated.sha256])
    # a public document of no case, prepared here, is searched on its own page alone
    assert documents_cli.main(["process", unrelated.retrieval_id, *where]) == OK
    assert set(library.search(knows, word, only={unrelated.sha256}).hits) == {unrelated.sha256}
    assert set(library.search(knows, word).hits) == {ours.sha256}
    _block(root, capsys, ours.sha256)
    assert library.originals(knows) == [] and library.search(knows, word).hits == {}
    assert library.search(knows, word, only={ours.sha256}).hits == {}
    assert library.search_partitions(knows, word) == []


def test_the_search_asks_only_for_public_originals_that_pass_the_gate(root, capsys, monkeypatch):
    from open_intelligence.knowledge import library
    public = context(root, None).originals()
    free, blocked = (_put(public, f"{n} Kostendeckel.\n".encode(), record_id=n) for n in ("frei", "zu"))
    _block(root, capsys, blocked.sha256)
    asked, real = [], library.service.search
    monkeypatch.setattr(library.service, "search", lambda *a, **k: asked.append(k["only"]) or real(*a, **k))
    library.search(_library(root), "Kostendeckel", only={free.sha256, blocked.sha256, "0" * 64})
    assert asked == [{free.sha256}]


def test_the_page_quellen_lists_and_finds_them(root, monkeypatch):
    from test_redaktion_addresses import client
    from open_intelligence.cases.store import FoundBy
    ctx = context(root, "fall")
    ours = _put(store_for(ctx), "Der Verband fordert einen Kostendeckel.\n".encode())
    cases = CaseStore(ctx)
    cases.create("f", title="Fall", actor="tester")
    cases.add("f", ours.sha256, role="source", label="Papier", authority=KEEPER, actor="tester",
              found_by=FoundBy.of("bundestag-hearing"))
    from open_intelligence.documents import cli as documents_cli
    assert documents_cli.main(["process", "--all", "--actor", "t", "--store", str(root), "--workspace", "fall"]) == OK
    c = client(root)
    for address in ("/quellen", "/quellen?fall=f", "/quellen?q=Kostendeckel"):
        page = c.get(address).text
        assert f"/quelle/{ours.retrieval_id}" in page and "öffentlicher Bereich</span>" in page, address
    assert "Kostendeckel" in c.get(f"/quelle/{ours.retrieval_id}?q=Kostendeckel").text


def test_a_case_file_that_cannot_be_read_is_said(root, capsys):
    from open_intelligence.documents import cli as documents_cli
    (context(root, "fall").directory / "cases.sqlite3").write_bytes(b"keine Datenbank" * 100)
    assert documents_cli.main(["process", "--all", "--actor", "t", "--store", str(root), "--workspace", "fall"]) != OK
    assert "the cases of this workspace cannot be read" in capsys.readouterr().err


def test_another_laws_draft_of_the_same_file_name_is_no_newer_version(root):
    """Two workspaces, two laws, both drafts called 1-Referentenentwurf.pdf."""
    from open_intelligence.acquisition.common import public_restrictions
    from open_intelligence.cases import versions
    from open_intelligence.cases.store import FoundBy
    from open_intelligence.data.original_store import OriginalRecord

    def draft(workspace, content, address, day, site="www."):
        url = f"https://{site}bundesfinanzministerium.de/{address}"
        record = OriginalRecord(content, "ministry-draft-bill", "draft-bill-pdf", "1-Referentenentwurf.pdf", url, url,
                                f"2026-12-{day}T08:00:00+00:00", "application/pdf", 200, {"official_link": url})
        return store_for(context(root, workspace)).put(record, restrictions=public_restrictions(),
                                                       authority=KEEPER).retrieval
    ours = draft("fall", b"%PDF-1 A", "Gesetz-A/1-Referentenentwurf.pdf?v=1", 10)
    cases = CaseStore(context(root, "fall"))
    cases.create("f", title="Fall", actor="tester")
    cases.add("f", ours.sha256, role="target", label="Entwurf", authority=KEEPER, actor="tester",
              found_by=FoundBy.of("lobbyregister-draft-bill"))
    draft("zweiter", b"%PDF-1 B", "Gesetz-B/1-Referentenentwurf.pdf?v=1", 12)
    assert versions.newer_versions(cases, "f", authority=KEEPER) == []
    newer = draft("zweiter", b"%PDF-1 A neu", "Gesetz-A/1-Referentenentwurf.pdf?v=2", 11)   # B was fetched after it
    assert [n.sha256 for n in versions.newer_versions(cases, "f", authority=KEEPER)] == [newer.sha256]
    bare = draft("zweiter", b"%PDF-1 A noch neuer", "Gesetz-A/1-Referentenentwurf.pdf?v=3", 13, site="")
    assert [n.sha256 for n in versions.newer_versions(cases, "f", authority=KEEPER)] == [bare.sha256]


def test_an_original_the_workspace_also_stores_is_listed_once(root, serve, monkeypatch):
    from open_intelligence.knowledge import library
    serve("hearing")
    with monkeypatch.context() as m:
        keep_as_before(m)
        fetch(root, "hearing")
    fetch(root, "hearing")
    assert held(root) and {r.scope for _, r in library.originals(_library(root))} == {context(root, "fall").scope}


def test_block_data_that_cannot_be_read_makes_nothing_public(root, serve, capsys):
    serve("hearing")
    fetch(root, "hearing", case="vorher")
    before = held(root)
    database = context(root, "fall").directory / "wissen.sqlite3"
    first = before[0].sha256
    knowledge(root, capsys, "text", "prepare", first)
    with sqlite3.connect(database) as db:
        db.execute("DROP TABLE blocks")
    store = store_for(context(root, "fall"))
    with pytest.raises(StoreError):
        _put(store, b"Neues Papier.\n")
    assert held(root) == before and fetch(root, "hearing", case="vorher") == FAILED


def test_the_store_that_stands_for_both(root):
    assert isinstance(store_for(context(root, "fall")), PublicFirst)
    assert store_for(context(root, None)).scope == "public"

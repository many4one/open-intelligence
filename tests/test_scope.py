"""PUBLIC / PRIVATE scope separation: these tests attempt the forbidden accesses and
check that they fail, rather than only checking that a scope column exists."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from open_intelligence.acquisition import cli
from open_intelligence.acquisition.sources import PUBLIC_PROVIDERS, RULES
from open_intelligence.cli_common import context
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore, StoreError
from open_intelligence.data.scope import ScopeContext, ScopeError, WorkspaceRegistry
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph.store import EntityStore

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "fixtures/inv-001"
SEC = FIXTURES / "verified-acquisition/SEC.body"
G1 = FIXTURES / "verified-acquisition/G1.body"
AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE, Operation.PROCESS,
                                         Operation.REFERENCE}), "test")


def record(content, provider="sec", kind="filing-document", record_id="doc.xml"):
    return OriginalRecord(content, provider, kind, record_id, f"https://example.test/{record_id}",
                          f"https://example.test/{record_id}", "2026-10-26T10:00:00+00:00", None, 200, {})


@pytest.fixture
def root(tmp_path):
    return tmp_path / "store"


@pytest.fixture
def workspaces(root):
    registry = WorkspaceRegistry(root)
    return registry.create("alpha", actor="tester", purpose="open-source-research", protection="standard"), \
        registry.create("beta", actor="tester", purpose="open-source-research", protection="standard")


def public_ctx(root):
    return ScopeContext.public(root, public_providers=PUBLIC_PROVIDERS, rules=RULES)


def put(ctx, content, **kw):
    return ctx.originals().put(record(content, **kw), restrictions=public_restrictions(),
                               authority=AUTHORITY).retrieval


def objects(directory):
    return sorted(p for p in (directory / "objects").rglob("*") if p.is_file())


# -- identical bytes in PUBLIC and PRIVATE ------------------------------------------

def test_identical_bytes_in_public_and_private_share_nothing(root, workspaces):
    alpha, _ = workspaces
    pub = public_ctx(root)
    priv = ScopeContext.workspace(root, "alpha", rules=RULES)
    public_result = pub.originals().put(record(b"same bytes"), restrictions=public_restrictions(), authority=AUTHORITY)
    private_result = priv.originals().put(record(b"same bytes"), restrictions=public_restrictions(),
                                          authority=AUTHORITY)
    # no existence signal across scopes: the workspace stores its own copy
    assert not public_result.already_stored and not private_result.already_stored
    assert private_result.retrieval.scope == alpha.scope and public_result.retrieval.scope == "public"
    assert len(objects(root)) == 1 and len(objects(priv.directory)) == 1
    # deleting one scope's copy never depends on, or removes, the other's bytes
    assert priv.originals().delete(private_result.retrieval.retrieval_id, authority=AUTHORITY) is True
    _, content = pub.originals().read(public_result.retrieval.retrieval_id, authority=AUTHORITY)
    assert content == b"same bytes"


# -- forbidden private access ----------------------------------------------------------

def test_private_originals_are_unreachable_from_public_and_other_workspaces(root, workspaces):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), b"alpha private")
    public = put(public_ctx(root), b"public doc", record_id="pub.xml")
    for ctx in (public_ctx(root), ScopeContext.workspace(root, "beta", rules=RULES)):
        with pytest.raises(StoreError) as error:
            ctx.find_original(secret.retrieval_id, authority=AUTHORITY)
        assert error.value.code == "not_found"
        with pytest.raises(StoreError):  # also not by a short id prefix
            ctx.find_original(secret.retrieval_id[:6], authority=AUTHORITY)
        assert secret.retrieval_id not in {r.retrieval_id for r in ctx.originals().list(authority=AUTHORITY)}
    # a workspace may read public inputs
    holder, found = ScopeContext.workspace(root, "beta", rules=RULES).find_original(public.retrieval_id, authority=AUTHORITY)
    assert found.scope == "public" and holder.directory == root


def test_cli_cannot_show_or_export_a_private_original_from_public(root, workspaces, tmp_path, capsys):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), b"alpha private")
    common = ["--actor", "tester", "--store", str(root)]
    assert cli.main(["originals", "show", secret.retrieval_id, *common]) == cli.USAGE
    assert cli.main(["originals", "export", secret.retrieval_id, "--output", str(tmp_path / "x"), *common]) == cli.USAGE
    assert cli.main(["originals", "delete", secret.retrieval_id, "--confirm", "--workspace", "beta", *common]) == \
        cli.USAGE
    assert not (tmp_path / "x").exists()
    assert cli.main(["originals", "show", secret.retrieval_id, "--workspace", "alpha", *common]) == cli.OK
    assert secret.sha256 in capsys.readouterr().out


def test_store_refuses_a_partition_opened_with_another_scope(root, workspaces):
    alpha, beta = workspaces
    put(public_ctx(root), b"public doc")
    with pytest.raises(StoreError) as error:
        OriginalStore(root, rules=RULES, scope=alpha.scope).list(authority=AUTHORITY)
    assert error.value.code == "scope_mismatch"  # directory is not the workspace's own
    with pytest.raises(StoreError) as error:
        OriginalStore(WorkspaceRegistry(root).path(alpha.workspace_id), rules=RULES, scope="public").list(authority=AUTHORITY)
    assert error.value.code == "scope_mismatch"
    # a workspace partition copied under another workspace's id is refused
    target = WorkspaceRegistry(root).path(beta.workspace_id)
    shutil.copy(WorkspaceRegistry(root).path(alpha.workspace_id) / "index.sqlite3", target / "index.sqlite3")
    with pytest.raises(StoreError) as error:
        OriginalStore(target, rules=RULES, scope=beta.scope).list(authority=AUTHORITY)
    assert error.value.code == "scope_mismatch"


# -- private imports never create public entries ----------------------------------------

def test_private_import_never_reaches_the_public_area(root, workspaces, tmp_path, capsys):
    note = tmp_path / "interview-notes.txt"
    note.write_text("Confidential interview notes.")
    common = ["--actor", "tester", "--store", str(root)]
    assert cli.main(["originals", "import", str(note), *common]) == cli.USAGE  # no workspace: refused
    assert "never stored in the public area" in capsys.readouterr().err
    assert not (root / "index.sqlite3").exists()
    assert cli.main(["originals", "import", str(note), "--workspace", "alpha", "--json", *common]) == cli.OK
    stored = json.loads(capsys.readouterr().out)
    assert stored["scope"].startswith("private:") and stored["provider"] == LOCAL_FILE
    assert Operation.EXTERNAL_PROCESS.value not in stored["restrictions"]["allowed_operations"]
    assert not (root / "index.sqlite3").exists()
    # even a direct call cannot write a non-public provider into the public store
    with pytest.raises(StoreError) as error:
        public_ctx(root).originals().put(record(b"x", provider=LOCAL_FILE), restrictions=private_file_restrictions(),
                                         authority=AUTHORITY)
    assert error.value.code == "not_public_source"
    assert cli.main(["originals", "list", *common]) == cli.NOTHING
    capsys.readouterr()
    link = tmp_path / "link.txt"
    link.symlink_to(note)
    assert cli.main(["originals", "import", str(link), "--workspace", "alpha", *common]) == cli.USAGE



def test_a_public_url_is_provenance_and_external_processing_needs_the_opt_in(root, workspaces, tmp_path, capsys,
                                                                           monkeypatch):
    """ADR-072 (amending ADR-067): a stated public address is kept as provenance but never permits external
    processing by itself; the explicit opt-in does, unless the website forbids it."""
    from open_intelligence.acquisition import common as acq_common
    paper = tmp_path / "positionspapier.pdf"
    paper.write_bytes(b"%PDF-1.4 public paper")
    url = "https://ec.europa.eu/info/law/better-regulation/have-your-say/attachment.pdf"
    common = ["--actor", "tester", "--store", str(root), "--workspace", "alpha"]
    # the address alone: kept as the source, external processing not permitted
    assert cli.main(["originals", "import", str(paper), "--public-url", url, "--json", *common]) == cli.OK
    stored = json.loads(capsys.readouterr().out)
    assert stored["provider"] == LOCAL_FILE and stored["source_url"] == url
    assert Operation.EXTERNAL_PROCESS.value not in stored["restrictions"]["allowed_operations"]
    decision = stored["metadata"]["external_ai"]
    assert decision["permitted"] is False and decision["opt_in"] is False and decision["website_permits"] is True
    assert decision["site"] == "ec.europa.eu" and decision["rule"] == "ADR-072" and stored["metadata"]["public_url"] == url
    [r] = [x for x in context(root, "alpha").originals().list(authority=AUTHORITY) if x.source_url == url]
    assert Operation.EXTERNAL_PROCESS not in RULES.current(r).allowed_operations
    # with the explicit opt-in: permitted, now and by the current rule
    copy = tmp_path / "positionspapier-2.pdf"
    copy.write_bytes(b"%PDF-1.4 public paper, second copy")
    assert cli.main(["originals", "import", str(copy), "--public-url", url, "--allow-external-processing", "--json",
                     *common]) == cli.OK
    stored = json.loads(capsys.readouterr().out)
    assert Operation.EXTERNAL_PROCESS.value in stored["restrictions"]["allowed_operations"]
    assert stored["metadata"]["external_ai"]["opt_in"] is True
    [r] = [x for x in context(root, "alpha").originals().list(authority=AUTHORITY) if x.sha256 == stored["sha256"]]
    assert Operation.EXTERNAL_PROCESS in RULES.current(r).allowed_operations

    # a known prohibition of the website (or a parent domain) wins
    monkeypatch.setitem(acq_common.SITE_CHECKS, "verbot.example", acq_common.TermsCheck(
        "Nutzungsbedingungen verbot.example", "2026-11-24", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“"))
    other = tmp_path / "other.pdf"
    other.write_bytes(b"%PDF-1.4 other")
    assert cli.main(["originals", "import", str(other), "--public-url", "https://docs.verbot.example/a.pdf",
                     *common]) == cli.OK
    out = capsys.readouterr().out
    assert "not permitted – the website forbids it" in out and "docs.verbot.example/a.pdf" in out
    assert cli.main(["originals", "import", str(other), "--public-url", "https://docs.verbot.example/a.pdf",
                     "--allow-external-processing", *common]) == cli.USAGE  # the opt-in cannot override it
    assert "--allow-external-processing is refused" in capsys.readouterr().err

    # an internal file: not permitted, and the output says how to mark a public download
    note = tmp_path / "intern.txt"
    note.write_text("internal")
    assert cli.main(["originals", "import", str(note), *common]) == cli.OK
    out = capsys.readouterr().out
    assert "not permitted (internal file)" in out and "--allow-external-processing" in out
    note2 = tmp_path / "intern2.txt"
    note2.write_text("internal, released by its owner")
    assert cli.main(["originals", "import", str(note2), "--allow-external-processing", "--json", *common]) == cli.OK
    stored = json.loads(capsys.readouterr().out)
    assert Operation.EXTERNAL_PROCESS.value in stored["restrictions"]["allowed_operations"]
    assert stored["source_url"] == "local-file:intern2.txt" and stored["metadata"]["external_ai"]["permitted"]


@pytest.mark.parametrize("url", ["ftp://example.org/a.pdf", "not a url", "https://user:secret@example.org/a.pdf",
                                 "https://example.org/" + "a" * 2050])
def test_import_refuses_an_unusable_public_url(root, workspaces, tmp_path, url, capsys):
    paper = tmp_path / "a.pdf"
    paper.write_bytes(b"%PDF-1.4")
    common = ["--actor", "tester", "--store", str(root), "--workspace", "alpha"]
    assert cli.main(["originals", "import", str(paper), "--public-url", url, *common]) == cli.USAGE
    assert cli.main(["originals", "import", str(paper), "--public-url", url, "--allow-external-processing",
                     *common]) == cli.USAGE
    assert context(root, "alpha").originals().list(authority=AUTHORITY) == []

# -- scope-conform listing and search ------------------------------------------------------

def test_listing_is_scoped(root, workspaces, capsys):
    put(public_ctx(root), b"public doc", record_id="public.xml")
    put(ScopeContext.workspace(root, "alpha", rules=RULES), b"alpha doc", record_id="alpha.xml")
    common = ["--actor", "tester", "--store", str(root), "--json"]
    listed = {}
    for scope in (None, "alpha", "beta"):
        code = cli.main(["originals", "list", *common, *(["--workspace", scope] if scope else [])])
        listed[scope] = [r["record_id"] for r in json.loads(capsys.readouterr().out)]
        assert code == cli.OK
    assert listed == {None: ["public.xml"], "alpha": ["alpha.xml"], "beta": []}


def _graph(root, workspace, *ids):
    args = ["--actor", "tester", "--store", str(root)] + (["--workspace", workspace] if workspace else [])
    return graph_cli.main(["import", *ids, *args])


def _show(root, workspace, text):
    args = ["--actor", "tester", "--store", str(root), "--json"] + (["--workspace", workspace] if workspace else [])
    return graph_cli.main(["show", text, *args])


def test_graph_queries_and_name_hints_stay_inside_their_scope(root, workspaces, capsys):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), SEC.read_bytes(), record_id="SEC.body")
    public = put(public_ctx(root), G1.read_bytes(), provider="gleif", kind="lei-record", record_id="G1.body")
    assert _graph(root, "alpha", secret.retrieval_id) == 0
    assert _graph(root, None, public.retrieval_id) == 0
    capsys.readouterr()
    assert _show(root, None, "Devasini") == graph_cli.NOTHING      # only in alpha's graph
    assert _show(root, "beta", "Devasini") == graph_cli.NOTHING
    assert _show(root, "alpha", "Devasini") == graph_cli.OK
    capsys.readouterr()
    # Tether Holdings appears in both graphs; a public query shows only public assertions and hints
    assert _show(root, None, "2549009GCAXB65G4OZ82") == graph_cli.OK
    (entity,) = json.loads(capsys.readouterr().out)
    assert {a["source"]["retrieval_id"] for a in entity["assertions"]} == {public.retrieval_id}
    public_graph = EntityStore(root / "graph.sqlite3", scope="public").dump()
    public_entities = {row[0] for row in public_graph["entities"]}
    assert all(c["entity_id"] in public_entities for c in entity["name_candidates"])
    assert secret.sha256 not in {row[0] for row in public_graph["sources"]}
    assert "oi-sec-cik-0001830081" not in public_entities  # an entity known only from alpha's private input


# -- missing or manipulated scope identifiers ---------------------------------------------------

@pytest.mark.parametrize("scope", [None, "", "PUBLIC", "private", "private:", "private:../../etc",
                                   "private:" + "g" * 32, "unclassified"])
def test_invalid_scope_values_are_refused(root, scope):
    with pytest.raises(StoreError) as error:
        OriginalStore(root, rules=RULES, scope=scope)
    assert error.value.code == "invalid_scope"


def test_store_without_scope_cannot_be_constructed(root):
    with pytest.raises(TypeError):
        OriginalStore(root)


@pytest.mark.parametrize("reference", ["../alpha", "alpha/..", "unknown", "abc", "a" * 70, "", "-rf"])
def test_unknown_or_malformed_workspace_references_are_refused(root, workspaces, reference, capsys):
    with pytest.raises(ScopeError):
        ScopeContext.workspace(root, reference, rules=RULES)
    code = cli.main(["originals", "list", f"--workspace={reference}", "--actor", "t", "--store", str(root)])
    assert code == cli.USAGE
    assert not (root / "index.sqlite3").exists()  # never fell back to the public area


def test_scope_context_cannot_be_forged(root):
    with pytest.raises(ScopeError):
        ScopeContext(object(), root, "public", root, "public", frozenset(), RULES)


def test_tampered_or_planted_workspace_directories_are_not_usable(root, workspaces, tmp_path):
    alpha, beta = workspaces
    registry = WorkspaceRegistry(root)
    manifest = registry.path(beta.workspace_id) / "workspace.json"
    data = json.loads(manifest.read_text())
    data["workspace_id"] = alpha.workspace_id  # claims to be another workspace
    manifest.write_text(json.dumps(data))
    with pytest.raises(ScopeError):
        ScopeContext.workspace(root, "beta", rules=RULES)
    planted = root / "workspaces" / ("f" * 32)
    planted.symlink_to(registry.path(alpha.workspace_id))
    valid, invalid = registry.list()
    assert [w.label for w in valid] == ["alpha"] and sorted(invalid) == sorted([beta.workspace_id, "f" * 32])


def test_stored_metadata_cannot_change_the_scope(root, workspaces):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), b"alpha private")
    index = WorkspaceRegistry(root).path(workspaces[0].workspace_id) / "index.sqlite3"
    db = sqlite3.connect(index)
    db.execute("UPDATE retrievals SET scope = 'public'")
    db.commit()
    db.close()
    # the partition is still alpha's; a row claiming 'public' is simply not part of alpha any more
    with pytest.raises(StoreError) as error:
        ScopeContext.workspace(root, "alpha", rules=RULES).find_original(secret.retrieval_id, authority=AUTHORITY)
    assert error.value.code == "not_found"
    with pytest.raises(StoreError):
        public_ctx(root).find_original(secret.retrieval_id, authority=AUTHORITY)


# -- public inputs, private results ---------------------------------------------------------------

def test_public_input_analyzed_in_a_workspace_stays_private(root, workspaces, capsys):
    public = put(public_ctx(root), SEC.read_bytes(), record_id="SEC.body")
    assert _graph(root, "alpha", public.retrieval_id) == 0
    capsys.readouterr()
    alpha_graph = EntityStore(ScopeContext.workspace(root, "alpha", rules=RULES).graph_path,
                              scope=workspaces[0].scope)
    assert alpha_graph.counts()["assertions"] > 0
    assert not (root / "graph.sqlite3").exists()  # nothing derived was written to the public area
    assert _show(root, "alpha", "Devasini") == graph_cli.OK
    assert _show(root, None, "Devasini") == graph_cli.NOTHING


def test_private_analysis_files_cannot_be_imported_elsewhere(root, workspaces, capsys):
    public = put(public_ctx(root), SEC.read_bytes(), record_id="SEC.body")
    alpha = ScopeContext.workspace(root, "alpha", rules=RULES)
    alpha.analyses_dir.mkdir()
    analysis = {"analysis_id": "a1", "scope": alpha.scope, "findings": [],
                "source": {"sha256": public.sha256, "retrieval_id": public.retrieval_id, "scope": "public"}}
    path = alpha.analyses_dir / "a1.json"
    path.write_text(json.dumps(analysis))
    common = ["--actor", "tester", "--store", str(root)]
    assert graph_cli.main(["import-analysis", str(path), *common]) == graph_cli.USAGE           # into public
    assert graph_cli.main(["import-analysis", str(path), "--workspace", "beta", *common]) == graph_cli.USAGE
    # copying the file into the public analyses directory does not launder it
    (root / "analyses").mkdir()
    shutil.copy(path, root / "analyses/a1.json")
    assert graph_cli.main(["import-analysis", str(root / "analyses/a1.json"), *common]) == graph_cli.USAGE
    assert "another scope" in capsys.readouterr().err
    assert not (root / "graph.sqlite3").exists()
    assert graph_cli.main(["import-analysis", str(path), "--workspace", "alpha", *common]) == graph_cli.OK


# -- unauthorized disclosure through graph references --------------------------------------------------

def test_graph_references_into_other_scopes_are_not_disclosed(root, workspaces, capsys):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), SEC.read_bytes(), record_id="SEC.body")
    assert _graph(root, "alpha", secret.retrieval_id) == 0
    capsys.readouterr()
    # someone copies alpha's graph into the public area, or into beta
    shutil.copy(ScopeContext.workspace(root, "alpha", rules=RULES).graph_path, root / "graph.sqlite3")
    shutil.copy(ScopeContext.workspace(root, "alpha", rules=RULES).graph_path, ScopeContext.workspace(root, "beta", rules=RULES).graph_path)
    assert _show(root, None, "Devasini") == graph_cli.USAGE
    assert _show(root, "beta", "Devasini") == graph_cli.USAGE
    assert graph_cli.main(["export-ftm", "--output", str(root.parent / "out"), "--actor", "t", "--store",
                           str(root)]) == graph_cli.USAGE
    assert not (root.parent / "out").exists()
    assert "belongs to another scope" in capsys.readouterr().err


def test_forged_capture_references_in_a_graph_are_not_disclosed(root, workspaces, capsys):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), SEC.read_bytes(), record_id="SEC.body")
    public = put(public_ctx(root), SEC.read_bytes(), record_id="SEC.body")  # same bytes, public capture
    assert _graph(root, None, public.retrieval_id) == 0
    assert _show(root, None, "Devasini") == graph_cli.OK
    capsys.readouterr()
    # a capture row in the public graph pointing at alpha's private retrieval
    db = sqlite3.connect(root / "graph.sqlite3")
    db.execute("INSERT INTO source_captures VALUES (?,?,NULL)", (secret.sha256, secret.retrieval_id))
    db.commit()
    assert _show(root, None, "Devasini") == graph_cli.USAGE
    # a shortened reference that could match by prefix is refused as well
    db.execute("DELETE FROM source_captures WHERE retrieval_id = ?", (secret.retrieval_id,))
    db.execute("INSERT INTO source_captures VALUES (?,?,NULL)", (public.sha256, public.retrieval_id[:8]))
    db.commit()
    db.close()
    assert _show(root, None, "Devasini") == graph_cli.USAGE
    err = capsys.readouterr().err
    assert "not stored in a scope readable here" in err or "invalid capture reference" in err


def test_strictest_capture_of_identical_bytes_governs_disclosure(root, capsys):
    pub = public_ctx(root)
    open_capture = put(pub, SEC.read_bytes(), record_id="SEC.body")
    narrow = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS,
                                                                   Operation.PERSIST}))  # no REFERENCE
    narrow_capture = pub.originals().put(record(SEC.read_bytes(), record_id="SEC-again.body"), restrictions=narrow,
                                         authority=AUTHORITY).retrieval
    assert open_capture.sha256 == narrow_capture.sha256
    assert _graph(root, None, open_capture.retrieval_id) == 0
    assert _show(root, None, "Devasini") == graph_cli.OK
    assert _graph(root, None, narrow_capture.retrieval_id) == 0      # same bytes: no new assertions
    capsys.readouterr()
    assert _show(root, None, "Devasini") == graph_cli.USAGE          # the narrower capture now applies too
    assert "do not permit reference" in capsys.readouterr().err


# -- data stored before scopes ---------------------------------------------------------------------------

V1_SCHEMA = """
CREATE TABLE objects (sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64),
    byte_length INTEGER NOT NULL CHECK (byte_length >= 0), first_stored_at TEXT NOT NULL);
CREATE TABLE retrievals (retrieval_id TEXT PRIMARY KEY, sha256 TEXT NOT NULL REFERENCES objects(sha256),
    provider TEXT NOT NULL, record_kind TEXT NOT NULL, record_id TEXT NOT NULL,
    source_url TEXT NOT NULL, final_url TEXT NOT NULL, retrieved_at TEXT NOT NULL, stored_at TEXT NOT NULL,
    content_type TEXT, http_status INTEGER, restrictions TEXT NOT NULL, metadata TEXT NOT NULL,
    actor TEXT NOT NULL, purpose TEXT NOT NULL);
CREATE INDEX retrievals_record ON retrievals(provider, record_kind, record_id);
CREATE INDEX retrievals_object ON retrievals(sha256);
PRAGMA user_version = 1;
"""


def legacy_store(root, items):
    """A store exactly as format 1 wrote it (before scopes)."""
    root.mkdir(parents=True)
    db = sqlite3.connect(root / "index.sqlite3")
    db.executescript(V1_SCHEMA)
    ids = {}
    for name, (content, provider, restrictions) in items.items():
        digest = sha256(content).hexdigest()
        path = root / "objects" / digest[:2] / digest[2:4] / digest
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        db.execute("INSERT OR IGNORE INTO objects VALUES (?,?,?)", (digest, len(content), "2026-10-01T00:00:00+00:00"))
        rid = sha256(name.encode()).hexdigest()[:32]
        db.execute("INSERT INTO retrievals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (rid, digest, provider, "filing-document", name, f"https://example.test/{name}",
                    f"https://example.test/{name}", "2026-10-01T00:00:00+00:00", "2026-10-01T00:00:00+00:00",
                    None, 200, json.dumps({"purpose": restrictions.purpose, "allowed_operations": sorted(
                        o.value for o in restrictions.allowed_operations)}, sort_keys=True), "{}", "old", "open-source-research"))
        ids[name] = rid
    db.commit()
    db.close()
    return ids


def snapshot(root):
    db = sqlite3.connect(root / "index.sqlite3")
    rows = db.execute("SELECT retrieval_id, sha256, provider, record_kind, record_id, source_url, final_url, "
                      "retrieved_at, stored_at, content_type, http_status, restrictions, metadata, actor, purpose "
                      "FROM retrievals ORDER BY retrieval_id").fetchall()
    db.close()
    return rows, {p.name: p.read_bytes() for p in objects(root)}


def test_data_from_before_scopes_is_never_silently_public(root, capsys):
    narrow = SourceRestrictions("open-source-research", frozenset({Operation.READ}))
    ids = legacy_store(root, {"public.xml": (SEC.read_bytes(), "sec", public_restrictions()),
                              "unknown.xml": (b"unknown origin", "example", public_restrictions()),
                              "changed.xml": (b"changed terms", "sec", narrow),
                              "tampered.xml": (b"tampered bytes", "sec", public_restrictions())})
    tampered = next(p for p in objects(root) if p.read_bytes() == b"tampered bytes")
    tampered.write_bytes(b"TAMPERED")
    common = ["--actor", "tester", "--store", str(root)]
    before = snapshot(root)
    # first use upgrades the format; nothing becomes public and nothing is usable yet
    assert cli.main(["originals", "list", *common]) == cli.NOTHING
    assert "4 original(s) were stored before scopes" in capsys.readouterr().out
    assert cli.main(["originals", "show", ids["public.xml"], *common]) == cli.USAGE
    assert "not classified" in capsys.readouterr().err
    assert cli.main(["originals", "classify-public", *common]) == cli.OK  # dry run
    out = capsys.readouterr().out
    assert "1 of 4 unclassified original(s) can become public. Nothing changed" in out
    assert "not a trusted public source" in out and "restrictions differ" in out and "integrity check failed" in out
    assert cli.main(["originals", "list", *common]) == cli.NOTHING
    capsys.readouterr()
    assert cli.main(["originals", "classify-public", "--confirm", *common]) == cli.OK
    assert "Classified 1 original(s) as public" in capsys.readouterr().out
    assert cli.main(["originals", "list", "--json", *common]) == cli.OK
    assert [r["retrieval_id"] for r in json.loads(capsys.readouterr().out)] == [ids["public.xml"]]
    # the migration rewrote no bytes and lost no metadata; the decision is recorded
    assert snapshot(root) == before
    (event,) = OriginalStore(root, rules=RULES, scope="public").scope_events()
    assert event["retrieval_id"] == ids["public.xml"] and event["actor"] == "tester"
    assert event["from_scope"] == "unclassified" and event["to_scope"] == "public" and event["basis"]
    remaining = OriginalStore(root, rules=RULES, scope="public").legacy_list(authority=AUTHORITY)
    assert sorted(r.record_id for r in remaining) == ["changed.xml", "tampered.xml", "unknown.xml"]


def test_old_store_cannot_be_opened_as_a_workspace(root):
    legacy_store(root / "workspaces" / ("a" * 32), {"x.xml": (b"x", "sec", public_restrictions())})
    with pytest.raises(StoreError) as error:
        OriginalStore(root / "workspaces" / ("a" * 32), rules=RULES, scope="private:" + "a" * 32).list(authority=AUTHORITY)
    assert error.value.code == "scope_mismatch"


def test_old_graph_is_withheld_until_its_originals_are_classified(root, capsys):
    ids = legacy_store(root, {"SEC.body": (SEC.read_bytes(), "sec", public_restrictions())})
    # a format-1 graph, as written before scopes: one source row, no capture table
    from open_intelligence.graph.importers import import_original
    from open_intelligence.graph.store import Source
    db = sqlite3.connect(root / "graph.sqlite3")
    db.executescript(V1_GRAPH)
    digest = sha256(SEC.read_bytes()).hexdigest()
    db.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?,?)",
               (digest, ids["SEC.body"], "sec", "filing-document", "SEC.body", "https://example.test/SEC.body",
                "2026-10-01T00:00:00+00:00", None, json.dumps(public_restrictions_dict(), sort_keys=True)))
    db.commit()
    db.close()
    store = EntityStore(root / "graph.sqlite3", scope="public")
    assert store.captures(digest) == [(ids["SEC.body"], public_restrictions_dict())]  # upgraded, nothing lost
    with store.transaction() as writer:
        import_original(writer, Source(digest, ids["SEC.body"], "sec", "filing-document", "SEC.body",
                                       "https://example.test/SEC.body", "2026-10-01T00:00:00+00:00"),
                        SEC.read_bytes())
    assert _show(root, None, "Devasini") == graph_cli.USAGE
    assert "classify it with 'originals classify-public'" in capsys.readouterr().err
    assert cli.main(["originals", "classify-public", "--confirm", "--actor", "t", "--store", str(root)]) == cli.OK
    capsys.readouterr()
    assert _show(root, None, "Devasini") == graph_cli.OK


V1_GRAPH = """
CREATE TABLE sources (
    sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64), retrieval_id TEXT NOT NULL,
    provider TEXT NOT NULL, record_kind TEXT NOT NULL, record_id TEXT NOT NULL,
    source_url TEXT NOT NULL, retrieved_at TEXT NOT NULL, content_type TEXT, restrictions TEXT);
CREATE TABLE entities (
    entity_id TEXT PRIMARY KEY, schema TEXT NOT NULL, identity_scheme TEXT, identity_value TEXT,
    scope_sha256 TEXT REFERENCES sources(sha256));
CREATE TABLE relationships (
    rel_id TEXT PRIMARY KEY, schema TEXT NOT NULL,
    source_entity TEXT NOT NULL REFERENCES entities(entity_id),
    target_entity TEXT NOT NULL REFERENCES entities(entity_id), role_key TEXT NOT NULL,
    UNIQUE (schema, source_entity, target_entity, role_key));
CREATE TABLE assertions (
    assertion_id TEXT PRIMARY KEY, target_kind TEXT NOT NULL CHECK (target_kind IN ('entity', 'relationship')),
    target_id TEXT NOT NULL, source_sha256 TEXT NOT NULL REFERENCES sources(sha256),
    locator TEXT NOT NULL, quote TEXT, quote_status TEXT NOT NULL, extractor TEXT NOT NULL,
    support TEXT, note TEXT, asserted TEXT NOT NULL);
CREATE TABLE statements (
    entity_id TEXT NOT NULL, prop TEXT NOT NULL, value TEXT NOT NULL,
    assertion_id TEXT NOT NULL REFERENCES assertions(assertion_id),
    PRIMARY KEY (entity_id, prop, value, assertion_id));
CREATE INDEX assertions_target ON assertions(target_kind, target_id);
CREATE INDEX statements_value ON statements(prop, value);
PRAGMA user_version = 1;
"""


def public_restrictions_dict():
    r = public_restrictions()
    return {"purpose": r.purpose, "allowed_operations": sorted(o.value for o in r.allowed_operations)}


# -- behaviour after a process restart -------------------------------------------------------------------------

def test_scopes_hold_in_a_new_process(root, workspaces):
    secret = put(ScopeContext.workspace(root, "alpha", rules=RULES), b"alpha private")
    public = put(public_ctx(root), b"public doc", record_id="pub.xml")
    code = ("import sys\n"
            "from open_intelligence.acquisition.cli import _authority\n"
            "from open_intelligence.cli_common import context\n"
            "from open_intelligence.data.original_store import StoreError\n"
            "a = _authority('restart')\n"
            "root, secret, public = sys.argv[1:4]\n"
            "result = []\n"
            "for ws in (None, 'alpha', 'beta'):\n"
            "    for rid in (secret, public):\n"
            "        try:\n"
            "            context(root, ws).find_original(rid, authority=a)\n"
            "            result.append('read')\n"
            "        except StoreError as e:\n"
            "            result.append(e.code)\n"
            "print(' '.join(result))\n")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(REPO / "src"), os.environ.get("PYTHONPATH", "")]))
    output = subprocess.run([sys.executable, "-c", code, str(root), secret.retrieval_id, public.retrieval_id],
                            capture_output=True, text=True, env=env, check=True).stdout.split()
    assert output == ["not_found", "read", "read", "read", "not_found", "read"]


# -- existing connectors and commands keep working -------------------------------------------------------------

@pytest.fixture
def run(monkeypatch, root, fake_transport, capsys):
    monkeypatch.setattr(cli, "TRANSPORT", fake_transport)

    def invoke(*argv):
        code = cli.main(list(argv) + ["--actor", "cli-test", "--store", str(root)])
        out = capsys.readouterr()
        return code, out.out, out.err
    invoke.transport = fake_transport
    return invoke


def test_connector_downloads_go_to_the_selected_scope(run, root, workspaces, acquisition_helpers):
    lei = "2549009GCAXB65G4OZ82"
    base = "https://api.gleif.org/api/v1/lei-records"
    fixtures, R = acquisition_helpers["gleif_fixtures"], acquisition_helpers["FakeResponse"]
    for _ in range(2):
        run.transport.add(f"{base}/{lei}", R(200, (fixtures / "verified-acquisition/G1.body").read_bytes()))
        for level in ("direct", "ultimate"):
            run.transport.add(f"{base}/{lei}/{level}-parent-reporting-exception",
                              R(200, (fixtures / f"gleif-parent-exceptions/success/G1-{level}.body").read_bytes()))
    code, out, _ = run("acquire", "gleif", lei, "--workspace", "alpha")
    assert code == cli.OK and "workspace alpha" in out and out.count("STORED: ") == 3
    code, out, _ = run("acquire", "gleif", lei)
    assert code == cli.OK and "(public)" in out and out.count("STORED: ") == 3  # not "already stored"
    alpha = ScopeContext.workspace(root, "alpha", rules=RULES).originals().list(authority=cli._authority("t"))
    public = public_ctx(root).originals().list(authority=cli._authority("t"))
    assert alpha and public and {r.scope for r in alpha} == {workspaces[0].scope} and {r.scope for r in public} == {"public"}
    assert {r.retrieval_id for r in alpha}.isdisjoint({r.retrieval_id for r in public})
    code, out, _ = run("originals", "verify", "--workspace", "alpha")
    assert code == cli.OK and f"Verified {len(alpha)} retrieval(s)" in out


def test_workspace_commands(root, capsys):
    common = ["--actor", "tester", "--store", str(root)]
    assert cli.main(["workspace", "list", *common]) == cli.NOTHING
    assert cli.main(["workspace", "create", "case-1", *common]) == cli.USAGE  # the operator states a level
    assert cli.main(["workspace", "create", "case-1", "--protection", "standard", *common]) == cli.OK
    assert "not access control" in capsys.readouterr().out
    assert cli.main(["workspace", "create", "case-1", "--protection", "standard", *common]) == cli.USAGE  # unique
    assert cli.main(["workspace", "create", "../escape", "--protection", "standard", *common]) == cli.USAGE
    assert cli.main(["workspace", "list", "--json", *common]) == cli.OK
    listed = json.loads(capsys.readouterr().out)
    assert [w["label"] for w in listed["workspaces"]] == ["case-1"] and listed["invalid_directories"] == []
    assert not (root.parent / "escape").exists()

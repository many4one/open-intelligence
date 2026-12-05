"""Preview and released export of articles (B4, ADR-068): preflight with renewed checks, passing-on
rules, source marks bound at approval, manifest, KERN HTML, exclusion of internal content, atomic
writing, recorded exports and whether they still hold."""

import copy
import json
import socket

import pytest

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import LOCAL_FILE, PUBLIC_SOURCE_OPERATIONS, RESEARCH_PURPOSE
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.comparison import pages
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import ExportError, Exporter, verify_files
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, recompute_case
from test_cases import LAW_V1, LAW_V2
from test_knowledge import QUOTE, STATEMENT

PURPOSE = "Weitergabe an Finanzwende"
SECRET_COMMENT = "Interner Hinweis: Quelle telefonisch bestätigt"
SECRET_NOTE = "Prüfnotiz nur für uns"
SECRET_PROPOSAL = "Unveröffentlichter Modellvorschlag zur Umformulierung"
OPEN = SourceRestrictions(RESEARCH_PURPOSE, PUBLIC_SOURCE_OPERATIONS)
AUTHORITY = OperatorAuthority("jutta", RESEARCH_PURPOSE, frozenset(
    {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("export tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    return root


@pytest.fixture
def rules():
    return FixedRules({LOCAL_FILE: OPEN, "sec": OPEN})  # current rules known for both kinds of source


def store_original(ctx, text, name, *, public=True, provider=None, restrictions=OPEN):
    """A statement downloaded from a public page (or, ``public=False``, an internal upload), or with
    ``provider`` a public-area original."""
    metadata = {"public_url": f"https://example.test/{name}"} if public and provider is None else {}
    record = OriginalRecord(text.encode(), provider or LOCAL_FILE, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-24T10:00:00+00:00", "text/plain", 200, metadata)
    return ctx.originals().put(record, restrictions=restrictions, authority=AUTHORITY).retrieval


@pytest.fixture
def setup(root, rules):
    """A case with a statement (S1) and two versions of a law (T1, T2), a usable claim from the
    statement and an article citing the claim, the statement, a quote in it and a Vorschrift."""
    ctx = ScopeContext.workspace(root, "fall", rules=rules)
    public = ScopeContext.public(root, rules=rules, public_providers=frozenset({"sec"}))
    statement = store_original(ctx, STATEMENT, "stellungnahme.txt")
    t1 = store_original(public, LAW_V1, "v1.txt", provider="sec")
    t2 = store_original(public, LAW_V2, "v2.txt", provider="sec")
    cases = CaseStore(ctx)
    cases.create("f", title="F", actor="jutta")
    cases.add("f", statement.sha256, role="source", label="Verband: Stellungnahme", authority=AUTHORITY,
              actor="jutta", found_by=FoundBy.of("manual"))
    for original, kind, date in ((t1, "gesetzentwurf", "2026-01-01"), (t2, "gesetzesbeschluss", "2026-03-01")):
        cases.add("f", original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    calls = []
    honest = {}

    def compute(case, actor):  # counts computations; returns what the test sets, else the honest result
        calls.append(case)
        return honest.get("override") or recompute_case(ctx, case, actor)
    knowledge = KnowledgeStore(ctx, AUTHORITY, compute=compute)
    claim = knowledge.add_claim("Der Verband fordert einen Kostendeckel von einem Prozentpunkt.", kind="quellenaussage",
                                rendering="sinngemaess",
                                actor="jutta", case="f")
    knowledge.add_quote(claim, sha256=statement.sha256, quote=QUOTE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note=SECRET_NOTE, actor="anna", state=2)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor="jutta")
    body = (f"# Kostendeckel\n\n## Forderungen\n\nDer Verband verlangte einen niedrigen Deckel [[A{claim}]]. "
            "{: .quellenaussage}\n\nIn seiner Stellungnahme [[S1]] heißt es: [[S1 > \"Positivliste um Aktienfonds\"]]. "
            "{: .quellenaussage}\n\nDas Ziel blieb gleich [[§ 1]]. {: .tatsache}\n\nDas war deutlich. {: .einordnung}\n")
    articles.save("bericht", body, actor="jutta", tools="Claude (Anthropic)")
    return {"ctx": ctx, "public": public, "knowledge": knowledge, "articles": articles, "claim": claim,
            "statement": statement, "t1": t1, "t2": t2, "body": body, "exporter": Exporter(articles), "calls": calls,
            "honest": honest, "cases": cases}


def review_and_approve(s, purpose=PURPOSE, slug="bericht", case=None):
    articles = s["articles"]
    for p in articles.passages(slug):
        fact = p["label"] in ("tatsache", "quellenaussage")
        basis = "belegt" if p["claims"] else ("allgemein_bekannt" if fact else "keine_tatsache")
        articles.review(slug, p["position"], asserts_fact=fact, basis=basis, result="ok", actor="anna",
                        note=SECRET_NOTE)
    if articles.version(slug)["status"] == "draft":
        articles.set_status(slug, "in_review", actor="jutta", note="bitte gegenlesen, anna")
    articles.set_status(slug, "approved", actor="anna", purpose=purpose, note="freigegeben nach Rücksprache", case=case)


def test_a_released_export_has_kern_html_a_manifest_and_nothing_internal(setup, tmp_path):
    s = setup
    s["articles"].comment("bericht", SECRET_COMMENT, actor="anna", position=3)
    s["articles"].propose("bericht", 6, f"{SECRET_PROPOSAL}. {{: .einordnung}}", actor="anna")
    review_and_approve(s)
    result = s["exporter"].export("bericht", tmp_path / "export", purpose=PURPOSE, actor="jutta")
    out = tmp_path / "export"
    page = (out / "index.html").read_text()
    manifest = json.loads((out / "manifest.json").read_text())
    assert 'href="kern/kern.min.css"' in page and (out / "kern" / "kern.min.css").is_file()
    assert "Quellenaussage</span>" in page and "Einordnung</span>" in page
    assert f"„{QUOTE}“" in page and "„Positivliste um Aktienfonds“" in page and "Vorschrift § 1" in page
    assert s["statement"].sha256[:16] in page and "Vorschau" not in page
    everything = page + (out / "manifest.json").read_text()
    for internal in (SECRET_COMMENT, SECRET_NOTE, SECRET_PROPOSAL, "anna", "Rücksprache", "gegenlesen"):
        assert internal not in everything
    assert manifest["format"] == "open-intelligence/article-export/v2"
    assert manifest["version"]["sha256"] == s["articles"].version("bericht")["sha256"]
    # durable uids (ADR-070) name what the export rests on, beside the local numbers
    from open_intelligence.knowledge.store import UID_PATTERN
    assert manifest["version"]["uid"] == s["articles"].version("bericht")["uid"]
    assert manifest["article"]["uid"] == s["articles"].article("bericht")["uid"]
    named = [manifest["approval"]["uid"]] + [c["uid"] for c in manifest["claims"]] + [
        c["state_uid"] for c in manifest["claims"]] + [e["evidence_uid"] for c in manifest["claims"] for e in c["evidence"]]
    named += [e.get("text_version_uid") or e.get("history_ref_uid") for c in manifest["claims"] for e in c["evidence"]]
    assert all(UID_PATTERN.match(u) for u in named) and len(named) == len(set(named))
    assert manifest["approval"]["purpose"] == PURPOSE and manifest["approval"]["approved_by"] == "recorded internally"
    used = {src["sha256"]: src["used_by"] for src in manifest["sources"]}
    assert used[s["statement"].sha256] and used[s["t1"].sha256] == ["[[§ 1]]"] and used[s["t2"].sha256] == ["[[§ 1]]"]
    assert all(src["full_text"] is False for src in manifest["sources"])
    assert manifest["marks"]["S1 > \"Positivliste um Aktienfonds\""]["chars"]
    assert verify_files(out, manifest, result["manifest_sha256"]) == []
    assert [(r["purpose"], r["holds"]) for r in s["exporter"].exports("bericht")] == [(PURPOSE, True)]
    assert not any(p.name.startswith(".export.unfertig") for p in tmp_path.iterdir())


def test_the_html_is_the_same_for_the_same_inputs_and_one_export_computes_the_case_once(setup, tmp_path):
    review_and_approve(setup)
    setup["calls"].clear()
    setup["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta")
    assert setup["calls"] == ["f"]  # marks and claims share one computation
    setup["exporter"].export("bericht", tmp_path / "b", purpose=PURPOSE, actor="jutta")
    assert (tmp_path / "a" / "index.html").read_bytes() == (tmp_path / "b" / "index.html").read_bytes()


def test_no_export_without_an_approval_for_this_version_and_purpose(setup, tmp_path):
    s = setup
    with pytest.raises(ExportError, match="not approved for"):
        s["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    review_and_approve(s)
    with pytest.raises(ExportError, match="not approved for 'Veröffentlichung'"):
        s["exporter"].export("bericht", tmp_path / "x", purpose="Veröffentlichung", actor="jutta")
    s["articles"].save("bericht", s["body"] + "\nNachtrag. {: .ueberleitung}\n", actor="jutta")
    with pytest.raises(ExportError, match="version 2 is not approved"):
        s["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "x").exists()
    assert s["exporter"].export("bericht", tmp_path / "v1", purpose=PURPOSE, actor="jutta", number=1)["version"] == 1


# -- passing on (review of #150, finding 1) ---------------------------------------------------------

def test_reading_and_keeping_a_source_is_not_permission_to_pass_it_on(setup, rules, tmp_path):
    s = setup
    review_and_approve(s)
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset(
        {Operation.READ, Operation.PROCESS, Operation.PERSIST}))  # no REFERENCE
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("may not be passed on" in o and "reference" in o for o in raised.value.obstacles)
    del rules.table[LOCAL_FILE]  # no current rules known for the source: in doubt, no export
    assert any("no trusted restrictions configured" in o
               for o in s["exporter"].preflight("bericht", purpose=PURPOSE)["obstacles"])
    rules.table[LOCAL_FILE] = OPEN
    local_only = Exporter(Articles(KnowledgeStore(s["ctx"], OperatorAuthority(
        "jutta", RESEARCH_PURPOSE, frozenset({Operation.READ, Operation.PROCESS, Operation.PERSIST}), "test"),
        compute=s["knowledge"].compute)))
    assert any("REFERENCE" in o for o in local_only.preflight("bericht", purpose=PURPOSE)["obstacles"])
    assert not (tmp_path / "x").exists()


def test_an_internal_upload_without_a_public_origin_is_not_passed_on(setup, tmp_path):
    s = setup
    internal = store_original(s["ctx"], "Interne Notiz: " + STATEMENT, "notiz.txt", public=False)
    CaseStore(s["ctx"]).add("f", internal.sha256, role="source", label="Interne Notiz", authority=AUTHORITY,
                            actor="jutta", found_by=FoundBy.of("manual"))
    claim = s["knowledge"].add_claim("Intern belegt.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                     case="f")
    s["knowledge"].add_quote(claim, sha256=internal.sha256, quote="Interne Notiz", actor="jutta")
    s["knowledge"].assess(claim, decision="confirmed", note="ok", actor="jutta", state=2)
    s["articles"].create("intern", title="Intern", actor="jutta")
    s["articles"].save("intern", f"# Intern\n\nSiehe [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    review_and_approve(s, slug="intern")
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("intern", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("internal upload without a public origin" in o for o in raised.value.obstacles)


# -- direct history marks (finding 2) ---------------------------------------------------------------

def test_a_direct_history_mark_brings_its_fassungen_into_manifest_checks_and_later_review(setup, root, tmp_path):
    s = setup
    s["articles"].create("verlauf", title="Verlauf", actor="jutta")
    s["articles"].save("verlauf", "# Verlauf\n\nDas Ziel blieb gleich [[§ 1]]. {: .tatsache}\n", actor="jutta")
    review_and_approve(s, slug="verlauf", case="f")
    s["exporter"].export("verlauf", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    manifest = json.loads((tmp_path / "e" / "manifest.json").read_text())
    assert {src["sha256"] for src in manifest["sources"]} == {s["t1"].sha256, s["t2"].sha256}
    s["public"].originals().delete(s["t1"].retrieval_id, authority=AUTHORITY)
    affected = s["exporter"].exports("verlauf")[0]["affected"]
    assert any(s["t1"].sha256[:12] in a for a in affected)
    assert any(s["t1"].sha256[:12] in o or "cannot be computed" in o
               for o in s["exporter"].preflight("verlauf", purpose=PURPOSE)["obstacles"])


# -- renewed verification (finding 3) ---------------------------------------------------------------

def test_a_damaged_stored_text_version_stops_the_export(setup, tmp_path):
    s = setup
    review_and_approve(s)
    version = next(e for e in s["knowledge"].evidence(s["claim"]))["text_version"]
    path = s["knowledge"].texts / f"{s['knowledge'].text_version(version)['sha256']}.txt"
    path.write_text("verändert")
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("unavailable" in o and "does not match" in o for o in raised.value.obstacles)


def test_a_changed_history_finding_at_export_time_needs_a_new_human_review(setup, tmp_path):
    s = setup
    claim = s["knowledge"].add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache",
                                     rendering="sinngemaess", actor="jutta", case="f")
    s["knowledge"].add_history(claim, designation="§ 1", version="T2", actor="jutta")
    s["knowledge"].assess(claim, decision="confirmed", note="Verlauf", actor="jutta", state=2)
    s["articles"].create("befund", title="Befund", actor="jutta")
    s["articles"].save("befund", f"# Befund\n\nParagraf 1 blieb [[A{claim}]]. {{: .tatsache}}\n", actor="jutta")
    review_and_approve(s, slug="befund")
    changed = copy.deepcopy(recompute_case(s["ctx"], "f", "jutta"))
    chain = next(c for c in changed["history"]["chains"] if c["steps"][1] and c["steps"][1]["number"] == "1")
    chain["steps"][1]["state"] = "geändert"
    s["honest"]["override"] = changed
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("befund", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("changed" in o for o in raised.value.obstacles)
    status = s["knowledge"].status(claim)
    assert status["support"] == "review_again" and not status["usable"]
    s["honest"].pop("override")  # even if the parser computes the old finding again
    assert s["exporter"].preflight("befund", purpose=PURPOSE)["obstacles"]


# -- binding of source marks (finding 4) ------------------------------------------------------------

def test_an_approval_keeps_its_sources_when_the_case_order_or_the_case_changes(setup, tmp_path):
    s = setup
    review_and_approve(s)
    approval = s["articles"].approval("bericht")["approvals"][0]
    assert approval["binding"]["case"] == "f" and approval["binding"]["marks"]["S1"]["sha256"] == s["statement"].sha256
    other = store_original(s["ctx"], "Ein anderes Papier: Positivliste um Aktienfonds und mehr.", "anderes.txt")
    s["cases"].add("f", other.sha256, role="source", label="Anderer Verband", authority=AUTHORITY, actor="jutta",
                   found_by=FoundBy.of("manual"))
    first = next(m for m in s["cases"].members("f") if m.sha256 == s["statement"].sha256)
    s["cases"].remove("f", first.id, reason="Test", actor="jutta", authority=AUTHORITY)  # S1 now names the other paper
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert any("[[S1]] means something else than at approval" in o for o in check["obstacles"])
    s["cases"].create("g", title="G", actor="jutta")
    assert any("bound to case f, not g" in o
               for o in s["exporter"].preflight("bericht", purpose=PURPOSE, case="g")["obstacles"])


def test_a_changed_finding_of_a_direct_history_mark_needs_a_new_approval(setup, tmp_path):
    s = setup
    review_and_approve(s)
    changed = copy.deepcopy(recompute_case(s["ctx"], "f", "jutta"))
    chain = next(c for c in changed["history"]["chains"] if c["steps"][1] and c["steps"][1]["number"] == "1")
    chain["steps"][1]["state"] = "geändert"
    s["honest"]["override"] = changed
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("[[§ 1]] means something else" in o for o in raised.value.obstacles)


def test_an_approval_with_unresolvable_marks_is_refused(setup):
    s = setup
    for broken, expected in (('[[S1 > "steht nicht im Papier"]]', "quote is not in the text of S1"),
                             ("[[S9]]", "no confirmed document S9"), ("[[§ 77]]", "unknown mark")):
        s["articles"].save("bericht", s["body"].replace("[[S1]]", broken), actor="jutta")
        with pytest.raises(KnowledgeError, match=expected.replace("[", r"\[")):
            review_and_approve(s)
    s["articles"].create("ohne", title="Ohne", actor="jutta")
    s["articles"].save("ohne", "# Ohne\n\nSiehe [[S1]]. {: .quellenaussage}\n", actor="jutta")
    with pytest.raises(KnowledgeError, match="names no case"):
        review_and_approve(s, slug="ohne")
    s["articles"].set_status("ohne", "approved", actor="jutta", purpose=PURPOSE, case="f")
    assert s["exporter"].preflight("ohne", purpose=PURPOSE)["marks"]["S1"]["kind"] == "document"


def test_the_preflight_checks_sources_and_claims_again_at_export_time(setup, rules, tmp_path):
    review_and_approve(setup)
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    with pytest.raises(ExportError) as raised:
        setup["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("no longer holds" in o for o in raised.value.obstacles)
    assert not (tmp_path / "x").exists()


# -- integrity of exports (finding 5) ---------------------------------------------------------------

def test_an_export_affected_later_is_shown_as_such(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    (tmp_path / "e" / "index.html").write_text("verändert")
    s["knowledge"].block("claim", s["claim"], reason="source_withdrawn", actor="jutta")
    row = s["exporter"].exports()[0]
    assert not row["holds"]
    assert f"claim A{s['claim']} is no longer usable" in row["affected"]
    assert "file changed: index.html" in row["affected"]
    assert "the approval for this purpose no longer holds" in row["affected"]


def test_a_changed_or_missing_manifest_marks_the_export_as_affected(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    manifest = tmp_path / "e" / "manifest.json"
    manifest.write_text(manifest.read_text().replace("Weitergabe an Finanzwende", "Veröffentlichung"))
    assert "manifest.json differs from the manifest recorded with the export" in s["exporter"].exports()[0]["affected"]
    manifest.unlink()
    assert "manifest.json is missing" in s["exporter"].exports()[0]["affected"]


def test_a_failure_while_writing_leaves_no_folder_and_no_recorded_export(setup, tmp_path, monkeypatch):
    review_and_approve(setup)

    def broken(out_dir):
        (out_dir / "kern").mkdir()
        raise OSError("disk full")
    monkeypatch.setattr(pages, "write_assets", broken)
    with pytest.raises(OSError, match="disk full"):
        setup["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    assert not (tmp_path / "e").exists() and list(tmp_path.iterdir()) == [tmp_path / "store"]
    assert setup["exporter"].exports() == []


def test_the_export_folder_must_be_new_or_empty_and_outside_the_store(setup, root, tmp_path):
    review_and_approve(setup)
    with pytest.raises(KnowledgeError, match="outside the store"):
        setup["exporter"].export("bericht", root / "export", purpose=PURPOSE, actor="jutta")
    (tmp_path / "voll").mkdir()
    (tmp_path / "voll" / "x.txt").write_text("x")
    with pytest.raises(KnowledgeError, match="not an empty folder"):
        setup["exporter"].export("bericht", tmp_path / "voll", purpose=PURPOSE, actor="jutta")
    (tmp_path / "leer").mkdir()
    assert setup["exporter"].export("bericht", tmp_path / "leer", purpose=PURPOSE, actor="jutta")["files"] > 2


# -- preview (finding 6) ----------------------------------------------------------------------------

def test_a_preview_states_the_review_as_it_is_and_is_not_recorded(setup, tmp_path):
    s = setup
    page = s["exporter"].preview("bericht", tmp_path / "vorschau" / "seite.html").read_text()
    total = len(s["articles"].passages("bericht"))
    assert "Vorschau – nicht freigegeben, nicht zur Weitergabe" in page and "noindex" in page
    assert f"0 von {total} Passagen gültig fachlich geprüft, {total} offen" in page
    assert "wurde vor der Freigabe einzeln fachlich geprüft" not in page and "Jede Passage ist gekennzeichnet" not in page
    s["articles"].review("bericht", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="jutta")
    # K1 (ADR-079): an output overwrites nothing, so the second preview gets a new name (it wrote over the
    # first until then); the first one is still what it was
    page = s["exporter"].preview("bericht", tmp_path / "vorschau" / "seite-2.html").read_text()
    assert f"1 von {total} Passagen gültig fachlich geprüft" in page
    with pytest.raises(KnowledgeError, match="overwrites nothing"):
        s["exporter"].preview("bericht", tmp_path / "vorschau" / "seite.html")
    assert f"0 von {total} Passagen" in (tmp_path / "vorschau" / "seite.html").read_text()
    assert s["exporter"].exports() == []


def test_the_command_line_checks_releases_and_lists_exports(setup, root, tmp_path, capsys, monkeypatch):
    review_and_approve(setup)
    # The command line builds its own store from the stored originals; use the test's rules.
    from open_intelligence.acquisition import sources
    monkeypatch.setattr(sources, "RULES", setup["ctx"].rules)
    args = ["--actor", "jutta", "--store", str(root), "--workspace", "fall"]
    assert knowledge_cli.main(["article", "preflight", "bericht", "--purpose", PURPOSE, *args]) == 0
    assert knowledge_cli.main(["article", "release", "bericht", "--purpose", "Unbekannt", "--out",
                               str(tmp_path / "no"), *args]) == 4
    assert not (tmp_path / "no").exists()
    assert knowledge_cli.main(["article", "release", "bericht", "--purpose", PURPOSE, "--out",
                               str(tmp_path / "yes"), *args]) == 0
    capsys.readouterr()
    assert knowledge_cli.main(["article", "exports", *args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["holds"] is True


# -- final review of #150 ---------------------------------------------------------------------------

def test_a_claim_confirmed_again_on_other_evidence_does_not_revive_an_old_export(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    s["knowledge"].add_quote(s["claim"], sha256=s["statement"].sha256, quote="Positivliste um Aktienfonds",
                             actor="jutta", direction="context")
    s["knowledge"].assess(s["claim"], decision="confirmed", note="neu belegt", actor="jutta", state=3)
    for p in s["articles"].passages("bericht"):  # the passages are reviewed again, the approval holds again
        fact = p["label"] in ("tatsache", "quellenaussage")
        basis = "belegt" if p["claims"] else ("allgemein_bekannt" if fact else "keine_tatsache")
        s["articles"].review("bericht", p["position"], asserts_fact=fact, basis=basis, result="ok", actor="anna")
    assert s["articles"].approval("bericht")["holds"]
    row = s["exporter"].exports()[0]
    assert not row["holds"] and f"claim A{s['claim']}: evidence state 2 at export, now 3" in row["affected"]


def test_a_failed_commit_after_the_move_leaves_no_unrecorded_export(setup, tmp_path, monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    review_and_approve(setup)
    store, target = setup["knowledge"], tmp_path / "e"
    original = store._transaction

    @contextmanager
    def failing():
        with original() as db:
            yield db
            if target.exists():  # the folder was moved into place: now the commit fails
                raise sqlite3.OperationalError("disk I/O error")
    monkeypatch.setattr(store, "_transaction", failing)
    with pytest.raises(sqlite3.OperationalError):
        setup["exporter"].export("bericht", target, purpose=PURPOSE, actor="jutta")
    monkeypatch.undo()
    assert not target.exists() and list(tmp_path.iterdir()) == [tmp_path / "store"]
    assert setup["exporter"].exports() == []


def test_an_export_made_with_a_v1_manifest_is_still_checked_as_before(setup, tmp_path):
    """Exports written before ADR-070 have no uids in their manifest (format v1). They are listed and
    checked as before: still valid while nothing changed, affected when something did."""
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "alt", purpose=PURPOSE, actor="jutta")
    path = tmp_path / "alt" / "manifest.json"
    manifest = json.loads(path.read_text())

    def without_uids(value):
        if isinstance(value, dict):
            return {k: without_uids(v) for k, v in value.items() if k != "uid" and not k.endswith("_uid")}
        if isinstance(value, list):
            return [without_uids(v) for v in value]
        return value
    old = {**without_uids(manifest), "format": "open-intelligence/article-export/v1"}
    assert "uid" not in json.dumps(old)
    raw = (json.dumps(old, indent=1, ensure_ascii=False, sort_keys=True) + "\n").encode()
    path.write_bytes(raw)
    from open_intelligence.core.foundation import digest
    with s["knowledge"]._db() as db:
        db.execute("DROP TRIGGER exports_fixed")       # K2: a recorded export changes only by an erasure record
        db.execute("UPDATE exports SET manifest = ?, manifest_sha256 = ?", (json.dumps(old), digest(raw)))
    assert [(r["purpose"], r["holds"]) for r in s["exporter"].exports("bericht")] == [(PURPOSE, True)]
    s["knowledge"].block("text_version", 1, reason="source_withdrawn", actor="jutta")
    assert not s["exporter"].exports("bericht")[0]["holds"]


def test_the_final_release_reads_the_protection_level_again(setup, root, tmp_path):
    """A workspace that loses its level (or whose manifest becomes unreadable) while the long preflight
    runs exports nothing: the level is read again right before the final release."""
    from open_intelligence.data.scope import MANIFEST
    s = setup
    review_and_approve(s)
    registry = WorkspaceRegistry(root)
    path = registry.path(registry.resolve("fall").workspace_id) / MANIFEST

    def meanwhile(step, done, total):
        if step == "Dateien schreiben":  # the preflight has passed; the release is still to come
            data = json.loads(path.read_text())
            data.pop("protection")
            path.write_text(json.dumps(data))
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta", progress=meanwhile)
    assert "not set or unknown" in refused.value.obstacles[0]
    assert not (tmp_path / "out").exists() and not list(tmp_path.glob(".out.unfertig-*"))
    assert s["exporter"].exports() == []


def test_without_a_level_the_preflight_stops_at_once_without_checking_evidence(setup, root, monkeypatch):
    from open_intelligence.data.scope import MANIFEST
    s = setup
    review_and_approve(s)
    registry = WorkspaceRegistry(root)
    path = registry.path(registry.resolve("fall").workspace_id) / MANIFEST
    data = json.loads(path.read_text())
    data.pop("protection")
    path.write_text(json.dumps(data))
    monkeypatch.setattr(type(s["knowledge"]), "verify", lambda *a, **k: pytest.fail("evidence was checked"))
    check = s["exporter"].preflight("bericht", purpose=PURPOSE)
    assert len(check["obstacles"]) == 1 and "protection level is not set or unknown" in check["obstacles"][0]

"""Preview and released export of articles (B4, ADR-068): preflight, source marks against the case,
manifest, KERN HTML, exclusion of internal content, recorded exports and whether they still hold."""

import json
import socket

import pytest

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import ExportError, Exporter, verify_files
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_cases import LAW_V1, LAW_V2
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put

PURPOSE = "Weitergabe an Finanzwende"
SECRET_COMMENT = "Interner Hinweis: Quelle telefonisch bestätigt"
SECRET_NOTE = "Prüfnotiz nur für uns"
SECRET_PROPOSAL = "Unveröffentlichter Modellvorschlag zur Umformulierung"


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
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test")
    return root


@pytest.fixture
def rules():
    return FixedRules()


@pytest.fixture
def setup(root, rules):
    """A case with a statement (S1) and two versions of a law (T1, T2), a usable claim from the
    statement and an article citing the claim and the case."""
    ctx = ScopeContext.workspace(root, "fall", rules=rules)
    statement = put(root, STATEMENT, "stellungnahme.txt")
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    cases = CaseStore(ctx)
    cases.create("f", title="F", actor="jutta")
    cases.add("f", statement.sha256, role="source", label="Verband: Stellungnahme", authority=AUTHORITY,
              actor="jutta", found_by=FoundBy.of("manual"))
    for original, kind, date in ((t1, "gesetzentwurf", "2026-01-01"), (t2, "gesetzesbeschluss", "2026-03-01")):
        cases.add("f", original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    claim = knowledge.add_claim("Der Verband fordert einen Kostendeckel von einem Prozentpunkt.", kind="quellenaussage",
                                actor="jutta", case="f")
    knowledge.add_quote(claim, sha256=statement.sha256, quote=QUOTE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note=SECRET_NOTE, actor="anna", state=2)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor="jutta")
    body = (f"# Kostendeckel\n\n## Forderungen\n\nDer Verband verlangte einen niedrigen Deckel [[A{claim}]]. "
            "{: .quellenaussage}\n\nIn seiner Stellungnahme [[S1]] heißt es: [[S1 > \"Positivliste um Aktienfonds\"]]. "
            "{: .quellenaussage}\n\nDas Ziel blieb gleich [[§ 1]]. {: .tatsache}\n\nDas war deutlich. {: .einordnung}\n")
    articles.save("bericht", body, actor="jutta", tools="Claude (Anthropic)")
    return {"ctx": ctx, "knowledge": knowledge, "articles": articles, "claim": claim, "statement": statement,
            "body": body, "exporter": Exporter(articles)}


def review_and_approve(s, purpose=PURPOSE):
    articles = s["articles"]
    for p in articles.passages("bericht"):
        fact = p["label"] in ("tatsache", "quellenaussage")
        basis = "belegt" if p["claims"] else ("allgemein_bekannt" if fact else "keine_tatsache")
        articles.review("bericht", p["position"], asserts_fact=fact, basis=basis, result="ok", actor="anna",
                        note=SECRET_NOTE)
    if articles.version("bericht")["status"] == "draft":
        articles.set_status("bericht", "in_review", actor="jutta", note="bitte gegenlesen, anna")
    articles.set_status("bericht", "approved", actor="anna", purpose=purpose, note="freigegeben nach Rücksprache")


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
    assert manifest["format"] == "open-intelligence/article-export/v1"
    assert manifest["version"]["sha256"] == s["articles"].version("bericht")["sha256"]
    assert manifest["approval"]["purpose"] == PURPOSE and manifest["approval"]["approved_by"] == "recorded internally"
    assert {src["sha256"] for src in manifest["sources"]} >= {s["statement"].sha256}
    assert all(src["full_text"] is False for src in manifest["sources"])
    assert manifest["marks"]["S1 > \"Positivliste um Aktienfonds\""]["chars"]
    assert verify_files(out, manifest) == [] and result["manifest_sha256"]
    recorded = s["exporter"].exports("bericht")
    assert [(r["purpose"], r["holds"]) for r in recorded] == [(PURPOSE, True)]


def test_the_html_is_the_same_for_the_same_inputs(setup, tmp_path):
    review_and_approve(setup)
    setup["exporter"].export("bericht", tmp_path / "a", purpose=PURPOSE, actor="jutta")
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
    # The approved earlier version can still be exported, for its purpose only.
    assert s["exporter"].export("bericht", tmp_path / "v1", purpose=PURPOSE, actor="jutta", number=1)["version"] == 1


def test_the_preflight_checks_sources_and_claims_again_at_export_time(setup, rules, tmp_path):
    review_and_approve(setup)
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    with pytest.raises(ExportError) as raised:
        setup["exporter"].export("bericht", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any("no longer holds" in o for o in raised.value.obstacles)
    assert any("not permitted any more" in o or "cannot be read now" in o for o in raised.value.obstacles)
    assert not (tmp_path / "x").exists()


def test_source_marks_must_resolve_against_the_case_documents(setup, tmp_path):
    s = setup
    for broken, expected in (('[[S1 > "steht nicht im Papier"]]', "quote is not in the text of S1"),
                             ("[[S9]]", "no confirmed document S9"), ("[[§ 77]]", "unknown mark")):
        s["articles"].save("bericht", s["body"].replace("[[S1]]", broken), actor="jutta")
        review_and_approve(s)
        check = s["exporter"].preflight("bericht", purpose=PURPOSE)
        assert any(expected in o for o in check["obstacles"]), (broken, check["obstacles"])
    s["articles"].create("ohne", title="Ohne", actor="jutta")
    s["articles"].save("ohne", "# Ohne\n\nSiehe [[S1]]. {: .quellenaussage}\n", actor="jutta")
    assert any("names no case" in o for o in s["exporter"].preflight("ohne", purpose=PURPOSE)["obstacles"])
    assert s["exporter"].preflight("ohne", purpose=PURPOSE, case="f")["marks"]["S1"]["kind"] == "document"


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


def test_the_export_folder_must_be_new_or_empty_and_outside_the_store(setup, root, tmp_path):
    review_and_approve(setup)
    with pytest.raises(KnowledgeError, match="outside the store"):
        setup["exporter"].export("bericht", root / "export", purpose=PURPOSE, actor="jutta")
    (tmp_path / "voll").mkdir()
    (tmp_path / "voll" / "x.txt").write_text("x")
    with pytest.raises(KnowledgeError, match="not an empty folder"):
        setup["exporter"].export("bericht", tmp_path / "voll", purpose=PURPOSE, actor="jutta")


def test_a_preview_is_marked_and_not_recorded(setup, tmp_path):
    path = setup["exporter"].preview("bericht", tmp_path / "vorschau" / "seite.html")
    page = path.read_text()
    assert "Vorschau – nicht freigegeben, nicht zur Weitergabe" in page and "noindex" in page
    assert setup["exporter"].exports() == []


def test_the_command_line_checks_releases_and_lists_exports(setup, root, tmp_path, capsys):
    review_and_approve(setup)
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

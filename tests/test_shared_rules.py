"""C1.0e: one set of domain and protection rules for the command line, the Redaktion and any later entry point.

Every rule here lives in the knowledge store, ``Articles`` or the import core; each test drives it through
more than one entry point and shows that none of them gets around it, and that what protects or audits
content (blocking, deletion, releasing a text, re-checking evidence) stays possible.
"""

import json

import pytest

from open_intelligence.acquisition import cli as acquisition_cli, common as acq_common
from open_intelligence.acquisition.imports import ImportRefused, content_type_of, import_original
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles, VersionConflict
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put
from test_redaktion import client, data, post, root  # noqa: F401 - fixtures


EXTERNAL_AUTHORITY = OperatorAuthority("jutta", AUTHORITY.purpose, frozenset(AUTHORITY.operations) | {
    Operation.EXTERNAL_PROCESS}, "test")


def knowledge(root, *argv) -> int:
    return knowledge_cli.main([*argv, "--actor", "jutta", "--store", str(root), "--workspace", "fall"])


def second_member(root, text="Ein zweites Papier: " + STATEMENT, name="zweites.txt"):
    other = put(root, text, name)
    CaseStore(context(root, "fall")).add("altersvorsorge", other.sha256, role="source", label="Zweites",
                                         authority=AUTHORITY, actor="jutta", found_by=FoundBy.of("manual"))
    return other


# -- the state names: one table, no gaps --------------------------------------------------------------

def test_the_command_line_names_a_request_for_more_research(root, data, capsys):
    data["knowledge"].assess(data["claim"], decision="research", note="Zweite Quelle suchen", actor="jutta",
                             state=2)
    assert knowledge(root, "claim", "list") == 0
    assert knowledge(root, "show", str(data["claim"])) == 0
    assert "weitere Recherche verlangt" in capsys.readouterr().out


# -- how a claim renders its source must be stated, everywhere --------------------------------------

def test_a_claim_without_its_rendering_is_refused_on_every_entry_point(root, data):
    k = data["knowledge"]
    with pytest.raises(KnowledgeError, match="renders its source"):
        k.add_claim("Ohne Angabe.", kind="tatsache", actor="jutta", rendering="")
    with pytest.raises(KnowledgeError, match="add_verbatim_claim"):
        k.add_claim("Laut x: „y“", kind="quellenaussage", actor="jutta", rendering="woertlich")
    with pytest.raises(SystemExit):  # --rendering is required
        knowledge(root, "claim", "add", "--text", "Ohne Angabe.", "--kind", "tatsache")
    c = client(root)
    page = c.get("/fall/altersvorsorge").text
    assert post(c, "/fall/altersvorsorge/aussage", page, text="Ohne Angabe.", kind="tatsache").status_code == 400
    assert all(claim["text"] != "Ohne Angabe." for claim in k.claims())


# -- protected content is changed through no entry point ---------------------------------------------

@pytest.mark.parametrize("how", ["blocked", "withdrawn"])
def test_protected_content_cannot_be_changed_through_any_entry_point(root, data, how):
    k, claim = data["knowledge"], data["claim"]
    other = second_member(root)
    sibling = k.add_claim("Eine andere Einordnung.", kind="einordnung", rendering="interpretation", actor="jutta",
                          case="altersvorsorge")
    c = client(root)
    page = c.get(f"/aussage/{claim}").text
    if how == "blocked":
        k.block("claim", claim, reason="legal_requirement", actor="jutta")
    else:  # the original is deleted: its evidence is withdrawn and the claim's own text hidden
        context(root, "fall").originals().delete(data["statement"].retrieval_id, authority=AUTHORITY)
    state = k.states(claim)[-1]["number"]
    refused = "blocked|protected"

    # the knowledge store itself
    with pytest.raises(KnowledgeError, match=refused):
        k.assess(claim, decision="rejected", note="x", actor="jutta", state=state)
    with pytest.raises(KnowledgeError, match=refused):
        k.add_quote(claim, sha256=other.sha256, quote="Ein zweites Papier", actor="jutta")
    with pytest.raises(KnowledgeError, match=refused):
        k.link(("claim", str(claim)), "contradicts", ("claim", str(sibling)), actor="jutta")
    with pytest.raises(KnowledgeError, match=refused):
        k.add_claim("Korrektur.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                    case="altersvorsorge", supersedes=claim)
    # the command line
    assert knowledge(root, "assess", str(claim), "--decision", "rejected", "--note", "x", "--state", str(state)) != 0
    assert knowledge(root, "evidence", "add", str(claim), "--sha256", other.sha256, "--quote",
                     "Ein zweites Papier") != 0
    assert knowledge(root, "link", f"claim:{claim}", "contradicts", f"claim:{sibling}") != 0
    assert knowledge(root, "claim", "add", "--text", "Korrektur.", "--kind", "quellenaussage", "--rendering",
                     "sinngemaess", "--case", "altersvorsorge", "--supersedes", str(claim)) != 0
    # the Redaktion
    doc = json.dumps({"sha256": other.sha256, "pointer": "", "key": ""})
    for path, fields in ((f"/aussage/{claim}/pruefen", {"decision": "rejected", "note": "x", "state": str(state)}),
                         (f"/aussage/{claim}/beleg", {"doc": doc, "quote": "Ein zweites Papier"})):
        response = post(c, path, page, **fields)
        assert response.status_code == 400 and ("gesperrt" in response.text or "geschützt" in response.text)

    assert k.assessments(claim) == []
    assert len(k.evidence(claim)) == 1
    assert k.links("claim", str(claim)) == []
    assert all(row["supersedes"] != claim for row in k.claims())
    # what protects or audits it stays possible
    k.verify(claim, actor="jutta")
    if how == "withdrawn":
        k.release_text(claim, actor="jutta", note="eigene Worte")  # a person decides the text repeats nothing withdrawn
        k.assess(claim, decision="rejected", note="beruht auf zurückgezogenem Beleg", actor="jutta", state=state)
    assert k.block("claim", claim, reason="legal_requirement", actor="jutta", delete=True)["mode"] == "deleted"


def test_a_case_claim_takes_evidence_only_from_confirmed_documents_of_its_case(root, data):
    k, claim = data["knowledge"], data["claim"]
    outside = put(root, "Ein fremdes Papier: Positivliste um Aktienfonds.", "fremd.txt")
    with pytest.raises(KnowledgeError, match="no confirmed document of case altersvorsorge"):
        k.add_quote(claim, sha256=outside.sha256, quote="Positivliste um Aktienfonds", actor="jutta")
    with pytest.raises(KnowledgeError, match="no confirmed document"):
        k.add_verbatim_claim(sha256=outside.sha256, quote="Positivliste um Aktienfonds", actor="jutta",
                             case="altersvorsorge")
    assert knowledge(root, "evidence", "add", str(claim), "--sha256", outside.sha256, "--quote",
                     "Positivliste um Aktienfonds") != 0
    c = client(root)
    page = c.get(f"/aussage/{claim}").text
    forged = json.dumps({"sha256": outside.sha256, "pointer": "", "key": ""})
    refused = post(c, f"/aussage/{claim}/beleg", page, doc=forged, quote="Positivliste um Aktienfonds")
    assert refused.status_code == 400 and "nicht (mehr) bestätigtes Mitglied" in refused.text
    assert len(k.evidence(claim)) == 1
    # a claim without a case may cite any original this workspace may read
    free = k.add_claim("Ohne Fall.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    assert k.add_quote(free, sha256=outside.sha256, quote="Positivliste um Aktienfonds", actor="jutta")["status"] \
        == "verified"


# -- what waits for a person: one rule for the count and the list ------------------------------------

def test_the_overview_counts_exactly_what_the_open_reviews_list(root, data):
    k = data["knowledge"]
    statement = data["statement"]
    verbatim = k.add_verbatim_claim(sha256=statement.sha256, quote=QUOTE, actor="jutta", case="altersvorsorge")
    rejected = k.add_claim("Verworfen.", kind="einordnung", rendering="interpretation", actor="jutta",
                           case="altersvorsorge")
    k.assess(rejected, decision="rejected", note="trägt nicht", actor="jutta", state=1)
    statuses = {c["id"]: k.status(c["id"]) for c in k.claims()}
    assert statuses[verbatim["claim"]]["decided_by_wording"] and not statuses[verbatim["claim"]]["needs_decision"]
    assert not statuses[rejected]["needs_decision"]
    assert statuses[data["claim"]]["needs_decision"]
    c = client(root)
    overview = c.get("/").text
    reviews = c.get("/pruefungen").text
    waiting = [i for i, s in statuses.items() if s["needs_decision"]]
    assert waiting == [data["claim"]]
    assert f'href="/aussage/{data["claim"]}"' in reviews
    assert f'href="/aussage/{verbatim["claim"]}"' not in reviews and f'href="/aussage/{rejected}"' not in reviews
    assert '<a href="/pruefungen">1</a>' in overview  # the overview counts that one claim, as the list shows it


# -- a change made on an older version is never stored over a newer one ------------------------------

@pytest.fixture
def article(root):
    articles = Articles(KnowledgeStore(context(root, "fall"), AUTHORITY))
    articles.create("bericht", title="Bericht", actor="jutta")
    articles.save("bericht", "# Bericht\n\nErster Satz. {: .ueberleitung}\n", actor="jutta", basis=0)
    return articles


def test_the_version_check_is_made_in_the_transaction_that_stores_the_change(root, article):
    other = Articles(KnowledgeStore(context(root, "fall"), AUTHORITY))
    stale = article._raw_version("bericht")
    other.save("bericht", "# Bericht\n\nZweiter Satz. {: .ueberleitung}\n", actor="anna", basis=1)
    # the page (or a slow request) still sees version 1 when it reads; the transaction sees version 2
    article._raw_version = lambda slug, number=None: stale if number is None else Articles._raw_version(
        article, slug, number)
    with pytest.raises(VersionConflict, match="now at version 2"):
        article.save("bericht", "# Bericht\n\nDritter Satz. {: .ueberleitung}\n", actor="jutta", basis=1)
    with pytest.raises(VersionConflict):  # also without a basis: this body was not written on version 2
        article.save("bericht", "# Bericht\n\nDritter Satz. {: .ueberleitung}\n", actor="jutta")
    assert [v["number"] for v in other.versions("bericht")] == [1, 2]


def test_every_change_of_an_article_checks_the_version_it_was_made_on(root, article):
    article.save("bericht", "# Bericht\n\nZweiter Satz. {: .ueberleitung}\n", actor="anna", basis=1)
    for change in (lambda: article.review("bericht", 2, asserts_fact=False, basis="keine_tatsache", result="ok",
                                          actor="jutta", seen=1),
                   lambda: article.comment("bericht", "Hinweis", actor="jutta", basis=1),
                   lambda: article.propose("bericht", 2, "Anders. {: .ueberleitung}", actor="jutta", basis=1),
                   lambda: article.set_status("bericht", "in_review", actor="jutta", basis=1),
                   lambda: article.restore("bericht", 1, actor="jutta", basis=1),
                   lambda: article.review_batch("bericht", {1: False}, actor="jutta", basis_version=1)):
        with pytest.raises(VersionConflict):
            change()
    assert article.reviews("bericht") == {1: None, 2: None}
    assert article.comments("bericht") == [] and article.proposals("bericht") == []
    assert article.version("bericht")["status"] == "draft" and len(article.versions("bericht")) == 2


def test_a_joint_review_is_stored_completely_or_not_at_all(root, article, monkeypatch):
    article.save("bericht", "# Bericht\n\n## Teil\n\nErster Satz. {: .ueberleitung}\n", actor="jutta", basis=1)
    candidates = [p["position"] for p in article.batch_candidates("bericht")]
    assert len(candidates) >= 2
    original = Articles._prepare_review
    calls = []

    def save_a_new_version_halfway(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 2:  # someone saves a new version while the joint review is being checked
            Articles(KnowledgeStore(context(root, "fall"), AUTHORITY)).save(
                "bericht", "# Bericht\n\nNeu. {: .ueberleitung}\n", actor="anna", basis=2)
        return original(self, *args, **kwargs)
    monkeypatch.setattr(Articles, "_prepare_review", save_a_new_version_halfway)
    with pytest.raises(VersionConflict):
        article.review_batch("bericht", {p: False for p in candidates}, actor="jutta", basis_version=2)
    monkeypatch.undo()
    assert all(review is None for review in article.reviews("bericht", 2).values())


def test_the_command_line_and_the_redaktion_refuse_a_change_on_an_older_version(root, article, tmp_path, capsys):
    article.save("bericht", "# Bericht\n\nZweiter Satz. {: .ueberleitung}\n", actor="anna", basis=1)
    body = tmp_path / "bericht.md"
    body.write_text("# Bericht\n\nAuf Version 1 geschrieben. {: .ueberleitung}\n")
    assert knowledge(root, "article", "save", "bericht", str(body), "--basis-version", "1") != 0
    assert "now at version 2" in capsys.readouterr().err
    assert knowledge(root, "article", "comment", "bericht", "Hinweis", "--basis-version", "1") != 0
    c = client(root)
    page = c.get("/artikel/bericht/bearbeiten").text
    stale = post(c, "/artikel/bericht/speichern", page, body="# Bericht\n\nAnders. {: .ueberleitung}\n",
                 basis_version="1")
    assert stale.status_code == 400 and "nichts wurde gespeichert" in stale.text
    assert len(article.versions("bericht")) == 2
    assert knowledge(root, "article", "save", "bericht", str(body), "--basis-version", "2") == 0


# -- one import core for every entry point -----------------------------------------------------------

@pytest.fixture
def strict(root):
    WorkspaceRegistry(root).create("streng", actor="jutta", purpose="test", protection="keine_externe_ki")
    return context(root, "streng")


def test_the_import_core_applies_every_rule_before_anything_is_stored(root, strict, monkeypatch):
    ctx = context(root, "fall")
    with pytest.raises(ImportRefused) as refused:
        import_original(context(root, None), AUTHORITY, content=b"x", name="x.txt")
    assert refused.value.code == "public_area"
    with pytest.raises(ImportRefused) as refused:
        import_original(strict, AUTHORITY, content=b"Interna", name="intern.txt", allow_external=True)
    assert refused.value.code == "protection"
    for url, code in (("ftp://example.test/a.pdf", "url"), ("https://nutzer:geheim@example.test/a", "url_credentials")):
        with pytest.raises(ImportRefused) as refused:
            import_original(ctx, AUTHORITY, content=b"Text", name="a.txt", public_url=url)
        assert refused.value.code == code
    monkeypatch.setitem(acq_common.SITE_CHECKS, "verbot.example", acq_common.TermsCheck(
        "Nutzungsbedingungen verbot.example", "2026-11-25", "Vorbehalt", prohibition="„Keine Verarbeitung durch KI.“"))
    with pytest.raises(ImportRefused) as refused:
        import_original(ctx, AUTHORITY, content=b"Text", name="a.txt", public_url="https://verbot.example/a",
                        allow_external=True)
    assert refused.value.code == "forbidden_by_site"
    small = context(root, "fall")
    small.originals = lambda **options: type(ctx).originals(ctx, max_bytes=10)
    with pytest.raises(ImportRefused) as refused:
        import_original(small, AUTHORITY, content=b"x" * 11, name="gross.txt")
    assert refused.value.code == "too_large"
    assert ctx.originals().list(authority=AUTHORITY) == [] and strict.originals().list(authority=AUTHORITY) == []


def test_the_import_core_takes_the_type_from_the_content_and_only_the_file_name(root):
    ctx = context(root, "fall")
    done = import_original(ctx, AUTHORITY, content=STATEMENT.encode(), name="../../etc/stellungnahme.pdf")
    assert done.retrieval.record_id == "stellungnahme.pdf"
    assert done.retrieval.content_type == "text/plain"  # not a PDF, whatever the name says
    assert content_type_of(b"%PDF-1.4 ...") == "application/pdf"
    assert content_type_of(b'{"text": "a"}') == "application/json"
    assert content_type_of(b"\x00\x01binary") == "application/octet-stream"
    assert not done.external_permitted and done.source_url == "local-file:stellungnahme.pdf"
    for bad in ("", "..", "a\nb.txt", "x" * 300):
        with pytest.raises(ImportRefused):
            import_original(ctx, AUTHORITY, content=b"Text", name=bad)


def test_the_command_line_import_is_an_adapter_of_the_core(root, strict, tmp_path, capsys):
    file = tmp_path / "intern.txt"
    file.write_text(STATEMENT)
    common = ["--actor", "jutta", "--store", str(root)]
    assert acquisition_cli.main(["originals", "import", str(file), "--workspace", "fall", "--json", *common]) == 0
    via_cli = json.loads(capsys.readouterr().out)
    via_core = import_original(context(root, "anderer"), AUTHORITY, content=file.read_bytes(), name=file.name)
    described = via_core.retrieval.describe()
    for key in ("provider", "record_kind", "record_id", "source_url", "content_type", "sha256", "restrictions"):
        assert via_cli[key] == described[key], key
    assert {k: v for k, v in via_cli["metadata"].items()} == described["metadata"]
    assert acquisition_cli.main(["originals", "import", str(file), "--allow-external-processing", "--workspace",
                                 "streng", *common]) != 0
    assert "--allow-external-processing is refused" in capsys.readouterr().err
    assert strict.originals().list(authority=AUTHORITY) == []


# -- one module for the text of an original; two quote checks kept apart -----------------------------

def test_the_text_of_an_original_has_one_module_and_order_errors_stay_their_own():
    assert issubclass(comparison.OrderError, source_text.OriginalError)
    # no second implementation: the comparison and the case report use the very same functions
    assert comparison.text_of is source_text.text_of and comparison.read_permitted is source_text.read_permitted
    from open_intelligence.ai import evidence
    from open_intelligence.cases import report
    assert report.quote_pattern is source_text.quote_pattern
    assert evidence.Verifier is not None  # the byte-level check of the original stays a module of its own


# -- a stated public address never permits external processing by itself (ADR-072) ------------------

def test_an_internal_document_with_any_public_address_is_not_released_for_external_ai(root):
    from open_intelligence.data import protection
    from open_intelligence.data.original_store import StoreError
    ctx = context(root, "fall")

    def external_ai(sha256):          # the one decision (ADR-079), asked for an external model endpoint
        return protection.examine_model_request(ctx, EXTERNAL_AUTHORITY, protection.originals_subject([sha256]),
                                                protection.ModelEndpoint("https://models.example.net/v1"), env={})
    internal = b"Vertraulicher Vermerk: interne Verhandlungsposition."
    done = import_original(ctx, AUTHORITY, content=internal, name="vermerk.txt",
                           public_url="https://www.bundesregierung.de/irgendein-dokument.pdf")
    assert not done.external_permitted and done.metadata["external_ai"]["website_permits"]
    assert source_text.find_by_sha(ctx, EXTERNAL_AUTHORITY, done.retrieval.sha256)
    with pytest.raises(StoreError):  # neither the stored rule nor the current rule lets it out
        external_ai(done.retrieval.sha256)
    released = import_original(ctx, AUTHORITY, content=internal + b" (freigegeben)", name="vermerk-frei.txt",
                               public_url="https://www.bundesregierung.de/irgendein-dokument.pdf",
                               allow_external=True)
    assert released.external_permitted
    assert external_ai(released.retrieval.sha256) == "external"


def test_an_import_from_before_the_rule_loses_its_permission_without_an_opt_in(root):
    """Imported earlier with an address alone (stored with EXTERNAL_PROCESS, no opt-in recorded): the
    current rule withdraws it, so it no longer goes to an external model (fail closed)."""
    from open_intelligence.acquisition.common import LOCAL_FILE, web_source_restrictions
    from open_intelligence.data import protection
    from open_intelligence.data.original_store import OriginalRecord, StoreError
    ctx = context(root, "fall")
    url = "https://ec.europa.eu/info/law/consultation.pdf"
    record = OriginalRecord(b"Interner Text mit alter Freigabe", LOCAL_FILE, "file", "alt.txt", url, url,
                            "2026-11-24T10:00:00+00:00", "text/plain", None,
                            {"public_url": url, "external_ai": {"permitted": True, "rule": "ADR-067"}})
    old = ctx.originals().put(record, restrictions=web_source_restrictions(True), authority=AUTHORITY).retrieval
    assert source_text.find_by_sha(ctx, EXTERNAL_AUTHORITY, old.sha256)
    with pytest.raises(StoreError):
        protection.examine_model_request(ctx, EXTERNAL_AUTHORITY, protection.originals_subject([old.sha256]),
                                         protection.ModelEndpoint("https://models.example.net/v1"), env={})

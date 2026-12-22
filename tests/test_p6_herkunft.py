"""Paket 6 (#207): what the Redaktion and the released page say about where a document comes from and whether it
may be passed on, said in time and from the same rules the export uses.

- r3-alltag-8: a file the person uploaded is cited on the released page as taken in as a file, with its stated
  address marked as not checked; never as „abgerufen“, and without the internal provider code.
- r3-alltag-7: an internal upload (no public address) is shown with „Weitergabe: nicht geklärt“ on its page and in
  the library, over every stored copy of the same bytes, and the article page names it before the approval.
- r3-alltag-12: an empty file is refused at import; the job's final message reads the search index as the page
  of the document does.
"""

import re
from urllib.parse import unquote

import pytest

from open_intelligence.acquisition.imports import ImportRefused, import_original
from open_intelligence.cases.store import FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data import protection
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore
from test_export import no_network, review_and_approve, rules, setup, store_original  # noqa: F401 - fixtures
from test_export import AUTHORITY as EXPORT_AUTHORITY, PURPOSE
from test_knowledge import AUTHORITY, QUOTE, STATEMENT
from test_redaktion import client
from test_redaktion import data, root  # noqa: F401 - fixtures (the same store for both halves)
from test_redaktion_sources import finish, stored, upload

UNSETTLED = "nicht geklärt (intern, keine öffentliche Adresse)"


def _released(s, tmp_path) -> str:
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "export", purpose=PURPOSE, actor="jutta")
    return (tmp_path / "export" / "index.html").read_text()


# -- r3-alltag-8 -----------------------------------------------------------------------------------------------

def test_an_uploaded_file_is_cited_as_taken_in_as_a_file_with_its_address_not_checked(setup, tmp_path):
    page = _released(setup, tmp_path)
    sha = setup["statement"].sha256[:16]
    cited = re.findall(r"\(([^()]*)SHA-256 " + sha, page)
    assert cited, "the statement is cited on the released page"
    for line in cited:
        assert "als Datei aufgenommen am 24.11.2026" in line and "Adresse wie angegeben, nicht überprüft" in line
        assert "abgerufen" not in line
    assert "local-file" not in page          # the internal provider code is not shown to readers


def test_a_retrieved_source_is_still_cited_as_retrieved(setup, tmp_path):
    page = _released(setup, tmp_path)
    assert f"(sec, abgerufen 24.11.2026, SHA-256 {setup['t1'].sha256[:16]}" in page


# -- r3-alltag-7: the one rule, its wording and the notice before the approval ---------------------------------

def test_the_one_rule_names_an_upload_without_a_stated_address_as_internal(setup):
    ctx = setup["ctx"]
    internal = store_original(ctx, "Interne Notiz.", "notiz.txt", public=False)
    assert protection.internal_upload(internal)
    assert not protection.internal_upload(setup["statement"])            # an upload with a stated address
    assert not protection.internal_upload(setup["t1"])                   # a retrieved source
    assert protection.internal_copy(ctx, internal.sha256, authority=EXPORT_AUTHORITY) is not None
    assert protection.internal_copy(ctx, setup["statement"].sha256, authority=EXPORT_AUTHORITY) is None


def test_the_same_bytes_uploaded_with_an_address_stay_internal_while_an_internal_copy_is_stored(setup):
    ctx = setup["ctx"]
    text = "Interne Notiz, später mit Adresse."
    store_original(ctx, text, "notiz.txt", public=False)
    again = store_original(ctx, text, "notiz-oeffentlich.txt", public=True)
    assert not protection.internal_upload(again)
    assert protection.internal_copy(ctx, again.sha256, authority=EXPORT_AUTHORITY) is not None


def _internal_article(s, slug="intern"):
    internal = store_original(s["ctx"], "Interne Notiz: " + STATEMENT, "notiz.txt", public=False)
    s["cases"].add("f", internal.sha256, role="source", label="Interne Notiz", authority=EXPORT_AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    claim = s["knowledge"].add_claim("Intern belegt.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                     case="f")
    s["knowledge"].add_quote(claim, sha256=internal.sha256, quote="Interne Notiz", actor="jutta")
    s["knowledge"].assess(claim, decision="confirmed", note="ok", actor="jutta", state=2)
    s["articles"].create(slug, title="Intern", actor="jutta")
    s["articles"].save(slug, f"# Intern\n\nSiehe [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    return internal, claim


def test_the_article_names_a_source_that_may_not_be_passed_on_before_the_approval(setup):
    internal, claim = _internal_article(setup)
    found = setup["articles"].passing_on_notices("intern")
    assert [(n["claim"], n["original_sha256"], n["title"], n["position"]) for n in found] == [
        (claim, internal.sha256, "notiz.txt", 2)]
    version, passages = setup["articles"].shown("intern")
    assert setup["articles"].passing_on_notices("intern", passages=passages) == found
    # a notice, not an obstacle: the approval stays possible, the export still refuses (unchanged)
    assert not [p for p in setup["articles"].problems("intern") if "intern" in p["problem"]]
    # an article whose sources may all be passed on gets no such notice
    assert setup["articles"].passing_on_notices("bericht") == []


def test_the_command_line_names_the_source_before_the_approval_too(setup, root, capsys):
    internal, claim = _internal_article(setup)
    capsys.readouterr()
    assert knowledge_cli.main(["article", "problems", "intern", "--workspace", "fall", "--actor", "jutta",
                               "--store", str(root)]) == 0
    printed = capsys.readouterr().out
    assert re.search(rf"Hinweis: Passage 2: A{claim} stützt sich auf „notiz.txt“ .*nicht geklärt", printed), printed
    assert "Interne Notiz" not in printed          # the title, never the wording


def test_the_notice_gives_no_title_of_a_hidden_or_unusable_claim(setup):
    internal, claim = _internal_article(setup)
    setup["knowledge"].assess(claim, decision="rejected", note="nein", actor="jutta", state=2)
    # the claim is no longer usable: that is an obstacle already; no notice repeats it
    assert setup["articles"].passing_on_notices("intern") == []


# -- r3-alltag-7 in the Redaktion ------------------------------------------------------------------------------

def _weitergabe(text: str) -> str:
    found = re.search(r"<th>Weitergabe</th><td>([^<]*)</td>", text)
    return found.group(1) if found else ""


def test_an_internal_upload_says_that_passing_it_on_is_not_settled(root):
    c = client(root)
    page = c.get("/quellen").text
    shown, _ = finish(c, upload(c, page, "vermerk.txt", b"Interner Vermerk. Die Kammer rechnet mit Stellen.",
                                titel="Vermerk"))
    assert _weitergabe(shown.text) == UNSETTLED
    assert f"Weitergabe: {UNSETTLED}" in c.get("/quellen").text
    page = c.get("/quellen").text
    shown, _ = finish(c, upload(c, page, "papier.txt", b"Papier mit Adresse. Der Verband fordert.",
                                titel="Papier", adresse="https://example.org/papier.txt"))
    assert _weitergabe(shown.text) == "nur Auszüge"


def test_the_same_bytes_with_an_address_are_not_settled_while_the_internal_copy_is_stored(root):
    c = client(root)
    content = b"Interner Vermerk, spaeter mit Adresse."
    page = c.get("/quellen").text
    finish(c, upload(c, page, "vermerk.txt", content, titel="Vermerk"))
    page = c.get("/quellen").text
    shown, _ = finish(c, upload(c, page, "vermerk2.txt", content, titel="Vermerk mit Adresse",
                                adresse="https://example.org/v.txt"))
    assert _weitergabe(shown.text) == UNSETTLED
    listed = c.get("/quellen").text
    assert listed.count(f"Weitergabe: {UNSETTLED}") == 2 and "Weitergabe: nur Auszüge" not in listed


def test_the_article_page_shows_the_notice_with_title_and_claim(root, data):
    knowledge = data["knowledge"]
    claim = data["claim"]
    knowledge.assess(claim, decision="confirmed", note="ok", actor="jutta", state=2)
    articles = Articles(KnowledgeStore(context(root, "fall"), AUTHORITY))
    articles.create("a", title="A", actor="jutta")
    articles.save("a", f"# A\n\nSiehe [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    page = client(root).get("/artikel/a").text
    assert "Hinweis vor der Freigabe" in page and "nichts weitergegeben" in page
    notice = page[page.index("nichts weitergegeben"):]
    assert f"A{claim}" in notice and "stellungnahme.txt" in notice
    assert QUOTE not in notice


# -- r3-alltag-12 ----------------------------------------------------------------------------------------------

def test_an_empty_file_is_refused_by_the_import_core(root):
    ctx = context(root, "fall")
    with pytest.raises(ImportRefused) as refused:
        import_original(ctx, AUTHORITY, content=b"", name="leer.txt")
    assert refused.value.code == "empty"
    assert ctx.originals().list(authority=AUTHORITY) == []


def test_an_empty_upload_is_refused_and_nothing_is_stored(root):
    c = client(root)
    page = c.get("/quellen").text
    response = upload(c, page, "leer.txt", b"", titel="leer")
    assert response.status_code == 400 and "leer" in response.text
    assert stored(root) == []


def test_the_final_message_reads_the_index_as_the_page_of_the_document_does(root):
    c = client(root)
    page = c.get("/quellen").text
    shown, location = finish(c, upload(c, page, "leerzeichen.txt", b"   \n\n   \n", titel="nur Leerraum"))
    location = unquote(location)
    assert "Abschnitte im Suchindex" not in shown.text     # the page: nothing of it is in the index
    assert "Suche: im Suchindex" not in location
    assert "Suche: Indexierung fehlgeschlagen" in location or "Suche: Format nicht unterstützt" in location


def test_the_final_message_of_a_good_file_names_the_sections(root):
    c = client(root)
    page = c.get("/quellen").text
    shown, location = finish(c, upload(c, page, "gut.txt", ("Gutachten. " + STATEMENT).encode(), titel="Gut"))
    location = unquote(location)
    assert "Abschnitte im Suchindex" in shown.text
    assert re.search(r"Suche: indexiert: \d+ Abschnitte im Suchindex", location), location

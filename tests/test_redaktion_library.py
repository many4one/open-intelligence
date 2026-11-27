"""C1.2: the library of a workspace. Every original of the workspace is listed, also without a case; filters and
the full-text search stay inside the workspace; a claim is made from a document without any case, reviewed and
cited in an article; what is blocked or may not be read shows nowhere, not in results, counts or filters."""

import html
import re

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore, StoreError
from open_intelligence.documents import service as documents_service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge import library
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeStore, table_digests
from test_knowledge import AUTHORITY, STATEMENT, put
from test_redaktion import BASE, client, csrf, data, post, root  # noqa: F401 - fixtures
from test_redaktion_sources import finish, upload

EVERYTHING = OperatorAuthority("jutta", "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}), "test")
GUTACHTEN = ("Gutachten zur Reform der Altersvorsorge. Die Kommission empfiehlt einen Kostendeckel von einem "
             "Prozent für geförderte Produkte. Die Verwaltungskosten sollen jährlich veröffentlicht werden.")


def indexed(root, retrieval, workspace="fall"):
    ctx = context(root, workspace)
    outcome = documents_service.process(ctx, retrieval.retrieval_id, authority=EVERYTHING,
                                        extraction=ExtractionConfig(), chunking=ChunkConfig())
    assert outcome.status == "indexed", outcome
    return retrieval


def connector_original(root, workspace="fall", *, name="284023", title="Entwurf eines Reformgesetzes",
                       text="Der Gesetzentwurf sieht eine Zulage für Geringverdiener vor."):
    """An original as a connector stores it: a provider, a title and dates in its metadata, no case."""
    address = f"https://www.bundestag.de/resource/blob/{name}"
    record = OriginalRecord(text.encode(), "bundestag-anhoerung", "hearing-statement", name, address, address,
                            "2026-11-20T10:00:00+00:00", "text/plain", 200,
                            {"title": title, "author": "Finanzausschuss", "dates": {"hearing_date": "2026-03-16"}})
    return context(root, workspace).originals().put(record, restrictions=public_restrictions(),
                                                    authority=EVERYTHING).retrieval


def rows(page: str) -> list[str]:
    """The table rows of the library, as text."""
    if '<table class="bibliothek">' not in page:
        return []
    table = page.split('<table class="bibliothek">')[1].split("</table>")[0]
    return [html.unescape(re.sub(r"<[^>]+>", " ", r)) for r in table.split("<tr")[2:]]


def shown(page: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", page.split("<main")[-1].split("</main>")[0]))


def gutachten(c, **fields):
    """A document uploaded without any case, with its text version and search index."""
    page, location = finish(c, upload(c, c.get("/quellen").text, "gutachten.txt", GUTACHTEN.encode(),
                                      titel="Gutachten der Kommission", verfasser="Kommission", datum="2026-10-01",
                                      **fields))
    return location.split("?")[0]


# -- the library ----------------------------------------------------------------------------------------------

def test_every_original_of_the_workspace_is_listed_also_without_a_case(root, data):
    c = client(root)
    document = gutachten(c)
    connector = indexed(root, connector_original(root))
    page = c.get("/quellen").text
    listed = rows(page)
    assert len(listed) == 3  # the upload, the connector's original and the case document of the fixture
    [upload_row] = [r for r in listed if "Gutachten der Kommission" in r]
    for expected in ("Kommission", "2026-10-01", "intern", "Textfassung", "Abschnitte im Suchindex",
                     "keinem Fall", "externe KI: nicht erlaubt", "Standard"):
        assert expected in upload_row, expected
    [connector_row] = [r for r in listed if "Entwurf eines Reformgesetzes" in r]
    for expected in ("bundestag-anhoerung", "2026-03-16", connector.sha256[:12], "keinem Fall"):
        assert expected in connector_row, expected
    [case_row] = [r for r in listed if "stellungnahme.txt" in r]
    assert "Altersvorsorgereform" in case_row
    assert "Themen" in page and "ab C1.3" in page  # the column is there; assigning topics follows in C1.3
    assert f'href="{document}"' in page and f'href="/quelle/{connector.retrieval_id}"' in page
    assert "3 von 3 Dokumenten" in shown(page)


def test_filters_narrow_the_list_and_the_count(root, data):
    c = client(root)
    gutachten(c)
    indexed(root, connector_original(root))
    connector_original(root, name="999", title="Zweite Stellungnahme", text="Noch ohne Verarbeitung.")

    def listed(**params):
        page = c.get("/quellen", params=params).text
        return rows(page), shown(page)
    found, text = listed(herkunft="bundestag-anhoerung")
    assert len(found) == 2 and "2 von 4 Dokumenten" in text
    found, _ = listed(herkunft="local-file")
    assert len(found) == 2 and all("intern" in r for r in found)
    found, _ = listed(fall="-")
    assert len(found) == 3 and not any("stellungnahme.txt" in r for r in found)
    found, _ = listed(fall="altersvorsorge")
    assert [("stellungnahme.txt" in r) for r in found] == [True]
    found, _ = listed(stand="index")
    assert {("Gutachten" in r, "Entwurf" in r) for r in found} == {(True, False), (False, True)}
    found, _ = listed(stand="offen")
    assert len(found) == 2 and any("Zweite Stellungnahme" in r for r in found)
    found, _ = listed(titel="kommission")
    assert len(found) == 1 and "Gutachten der Kommission" in found[0]
    found, text = listed(titel="gibt es nicht")
    assert found == [] and "0 von 4 Dokumenten" in text
    found, _ = listed(herkunft="bundestag-anhoerung", stand="index")
    assert len(found) == 1 and "Entwurf eines Reformgesetzes" in found[0]
    assert c.get("/quellen", params={"herkunft": "<script>"}).status_code == 200  # an unknown value finds nothing


def test_the_full_text_search_stays_inside_the_workspace(root, data):
    c = client(root)
    document = gutachten(c)
    indexed(root, connector_original(root))
    indexed(root, put(root, "Ein Kostendeckel im anderen Bereich.", "fremd.txt", workspace="anderer"), "anderer")
    indexed(root, put(root, "Ein Kostendeckel im öffentlichen Bereich.", "oeffentlich.txt", workspace=None), None)
    page = c.get("/quellen", params={"q": "Kostendeckel"}).text
    found = rows(page)
    assert len(found) == 1 and "Gutachten der Kommission" in found[0] and "Kostendeckel" in found[0]
    assert "fremd" not in page and "oeffentlich" not in page and "anderen Bereich" not in page
    assert "1 von 3 Dokumenten" in shown(page)
    assert rows(c.get("/quellen", params={"q": "Zulage Geringverdiener"}).text)[0].count("Entwurf") == 1
    assert rows(c.get("/quellen", params={"q": "Kostendeckel", "herkunft": "bundestag-anhoerung"}).text) == []
    assert rows(c.get("/quellen", params={"q": "Wortdasesnichtgibt"}).text) == []
    # the hits of a search are also shown on the document's own page
    assert "Kostendeckel" in shown(c.get(document, params={"q": "Kostendeckel"}).text).split("Suchtreffer")[1]
    other = client(root, workspace="anderer").get("/quellen", params={"q": "Kostendeckel"}).text
    assert len(rows(other)) == 1 and "fremd.txt" in other and "Gutachten" not in other


def test_a_query_that_cannot_be_searched_is_answered_not_crashed(root, data):
    c = client(root)
    gutachten(c)
    for query in ('"', "()", "x" * 600, "AND OR NOT", "*"):
        answer = c.get("/quellen", params={"q": query})
        assert answer.status_code in (200, 400), query


# -- protection: blocked or unreadable originals show nowhere -------------------------------------------------------

def test_a_blocked_original_is_in_no_result_count_or_filter(root, data):
    c = client(root)
    document = gutachten(c)
    blocked = indexed(root, connector_original(root, text="Geheimer Kostendeckel im gesperrten Dokument."))
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    version = knowledge.prepare_text(blocked.sha256, actor="jutta")
    assert len(rows(c.get("/quellen", params={"q": "Kostendeckel"}).text)) == 2
    knowledge.block("text_version", version["id"], reason="source_withdrawn", actor="jutta")
    page = c.get("/quellen").text
    assert len(rows(page)) == 2 and "2 von 2 Dokumenten" in shown(page)
    assert "Entwurf eines Reformgesetzes" not in page and "bundestag-anhoerung" not in page  # not even as a filter
    assert blocked.sha256[:12] not in page and blocked.retrieval_id not in page
    found = c.get("/quellen", params={"q": "Kostendeckel"}).text
    assert len(rows(found)) == 1 and "Geheimer" not in found and "1 von 2 Dokumenten" in shown(found)
    assert rows(c.get("/quellen", params={"herkunft": "bundestag-anhoerung"}).text) == []
    refused = c.get(f"/quelle/{blocked.retrieval_id}")
    assert refused.status_code == 400 and "Entwurf eines Reformgesetzes" not in refused.text
    made = post(c, f"/quelle/{blocked.retrieval_id}/woertlich", c.get(document).text, quote="Geheimer Kostendeckel")
    assert made.status_code == 400
    assert KnowledgeStore(context(root, "fall"), AUTHORITY).claims()[-1]["id"] == data["claim"]  # nothing made


def test_an_original_that_may_not_be_read_now_is_in_no_result_count_or_filter(root, data, monkeypatch):
    c = client(root)
    gutachten(c)
    closed = indexed(root, connector_original(root, text="Kostendeckel in einem Dokument ohne Leseerlaubnis."))
    real = OriginalStore.check

    def check(self, retrieval, operation, **kwargs):
        if retrieval.retrieval_id == closed.retrieval_id:
            raise StoreError("restricted", "not permitted any more")
        return real(self, retrieval, operation, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", check)
    page = c.get("/quellen").text
    assert len(rows(page)) == 2 and "2 von 2 Dokumenten" in shown(page)
    assert "Entwurf eines Reformgesetzes" not in page and "bundestag-anhoerung" not in page
    found = c.get("/quellen", params={"q": "Kostendeckel"}).text
    assert len(rows(found)) == 1 and "ohne Leseerlaubnis" not in found
    assert c.get(f"/quelle/{closed.retrieval_id}").status_code == 400


def test_originals_of_another_workspace_never_show(root, data):
    foreign = indexed(root, put(root, "Fremdes Gutachten mit Kostendeckel.", "fremd.txt", workspace="anderer"),
                      "anderer")
    c = client(root)
    page = c.get("/quellen").text
    assert "fremd.txt" not in page and foreign.sha256[:12] not in page
    assert c.get(f"/quelle/{foreign.retrieval_id}").status_code == 400
    made = post(c, f"/quelle/{foreign.retrieval_id}/woertlich", page, quote="Fremdes Gutachten")
    assert made.status_code == 400


def test_the_library_gate_and_its_search_as_functions(root, data):
    """The rule lives in ``knowledge.library``: any entry point gets the same originals and hits."""
    visible = indexed(root, connector_original(root))
    blocked = indexed(root, connector_original(root, name="2", title="Gesperrt", text="Zulage, aber gesperrt."))
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    knowledge.block("text_version", knowledge.prepare_text(blocked.sha256, actor="jutta")["id"],
                    reason="source_withdrawn", actor="jutta")
    assert {r.retrieval_id for _, r in library.originals(knowledge)} == {visible.retrieval_id,
                                                                        data["statement"].retrieval_id}
    hits = library.search(knowledge, "Zulage")
    assert set(hits) == {visible.sha256} and hits[visible.sha256][0]["snippet"]
    with pytest.raises(StoreError):
        library.original(knowledge, blocked.retrieval_id)
    with pytest.raises(StoreError):  # searching shows excerpts: the operator's permission to pass them on is needed
        library.search(KnowledgeStore(context(root, "fall"), AUTHORITY), "Zulage")
    # the search of the documents module itself: excluded originals are neither results nor counted as withheld
    report = documents_service.search(context(root, "fall"), "Zulage", authority=EVERYTHING, own_only=True,
                                      excluded=frozenset({blocked.sha256}))
    assert [r["source_sha256"] for r in report["results"]] == [visible.sha256]
    assert report["coverage"]["withheld_results"] == 0 and report["coverage"]["searched_indexes"] == [
        context(root, "fall").scope]


def test_reading_the_library_changes_no_stored_data(root, data):
    c = client(root)
    document = gutachten(c)
    indexed(root, connector_original(root))
    ctx = context(root, "fall")
    paths = [ctx.directory / "wissen.sqlite3", ctx.directory / "cases.sqlite3", ctx.originals().index]
    before = [table_digests(p) for p in paths]
    for address in ("/quellen", "/quellen?q=Kostendeckel", "/quellen?fall=-&stand=index", document,
                    document + "?q=Kostendeckel"):
        assert c.get(address).status_code == 200
    assert [table_digests(p) for p in paths] == before


def test_the_public_area_has_a_library_but_no_upload(root, data):
    indexed(root, put(root, "Öffentliches Papier zum Kostendeckel.", "papier.txt", workspace=None), None)
    c = client(root, workspace=None)
    page = c.get("/quellen").text
    assert "papier.txt" in page and 'enctype="multipart/form-data"' not in page
    assert "stellungnahme.txt" not in page  # the workspace's originals are not the public area's
    assert len(rows(c.get("/quellen", params={"q": "Kostendeckel"}).text)) == 1


# -- the document page and a claim without a case ------------------------------------------------------------------

def test_a_claim_from_a_document_without_a_case_is_reviewed_and_cited_in_an_article(root, data):
    """The acceptance of C1.2: imported Gutachten, no case; claim, review, article."""
    c = client(root)
    document = gutachten(c)
    page = c.get(document).text
    assert "Aussage aus diesem Dokument" in page and "Gutachten zur Reform der Altersvorsorge" in page  # its text
    made = post(c, f"{document}/aussage", page, text="Die Kommission will die Kosten geförderter Produkte begrenzen.",
                kind="quellenaussage", rendering="sinngemaess",
                quote="Die Kommission empfiehlt einen Kostendeckel von einem Prozent")
    assert made.status_code == 303 and "/aussage/" in made.headers["location"], made.text
    claim_address = made.headers["location"].split("?")[0]
    claim_id = int(claim_address.rsplit("/", 1)[1])
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.claim(claim_id)
    assert claim["case_name"] in ("", None) and knowledge.status(claim_id)["quote"] == "verified"
    assert not knowledge.status(claim_id)["usable"]  # a person's own words: a person must confirm them
    claim_page = c.get(claim_address).text
    assert "Gutachten der Kommission" in claim_page and "ohne Fall" in claim_page
    assert f'{document}?aussage={claim_id}' in claim_page  # further evidence is added on the document's page
    assert "A%d" % claim_id in c.get("/pruefungen").text
    reviewed = post(c, f"{claim_address}/pruefen", claim_page, decision="confirmed", note="trägt die Aussage",
                    state=str(knowledge.status(claim_id)["state"]))
    assert reviewed.status_code == 303 and knowledge.status(claim_id)["usable"]
    assert post(c, "/artikel", c.get("/artikel").text, slug="kosten", title="Kosten der Altersvorsorge",
                kind="artikel").status_code == 303
    taken = post(c, "/artikel/kosten/uebernehmen", c.get("/artikel/kosten").text, claim=str(claim_id))
    assert taken.status_code == 303, taken.text
    version = Articles(knowledge).version("kosten")
    assert f"[[A{claim_id}]]" in version["body"] and "Kosten geförderter Produkte begrenzen" in version["body"]
    # the document's page names the place it is cited from
    cited = shown(c.get(document).text)
    assert f"A{claim_id}" in cited and "Die Kommission empfiehlt einen Kostendeckel" in cited.split("Belegstellen")[1]


def test_a_verbatim_claim_from_a_document_without_a_case(root, data):
    c = client(root)
    document = gutachten(c)
    made = post(c, f"{document}/woertlich", c.get(document).text,
                quote="Die Verwaltungskosten sollen jährlich veröffentlicht werden.")
    assert made.status_code == 303, made.text
    claim_id = int(made.headers["location"].split("?")[0].rsplit("/", 1)[1])
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    status = knowledge.status(claim_id)
    assert status["wording"] == "technisch_geprueft" and status["usable"] and not knowledge.claim(claim_id)["case_name"]
    assert "Gutachten der Kommission" in knowledge.claim(claim_id)["text"]
    refused = post(c, f"{document}/woertlich", c.get(document).text, quote="Das steht dort nicht.")
    assert refused.status_code == 400 and len(knowledge.claims()) == 2  # nothing made of a quote that is not there


def test_evidence_from_the_document_page_for_an_existing_claim(root, data):
    c = client(root)
    document = gutachten(c)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    own = knowledge.add_claim("Die Kosten sollen offengelegt werden.", kind="quellenaussage", rendering="sinngemaess",
                              actor="jutta")
    page = c.get(document, params={"aussage": own}).text
    assert f'value="{own}"' in page
    added = post(c, f"{document}/beleg", page, aussage=str(own),
                 quote="Die Verwaltungskosten sollen jährlich veröffentlicht werden.", direction="supports")
    assert added.status_code == 303 and knowledge.status(own)["quote"] == "verified"
    # the rule of the knowledge store holds here too: a case's claim takes evidence only from its case's documents
    refused = post(c, f"{document}/beleg", page, aussage=str(data["claim"]), quote="Die Verwaltungskosten sollen",
                   direction="supports")
    assert refused.status_code == 400 and "bestätigtes Mitglied des Falls" in html.unescape(refused.text)
    missing = post(c, f"{document}/beleg", page, aussage="9999", quote="Die Verwaltungskosten sollen")
    assert missing.status_code == 400


def test_a_claim_may_be_put_into_a_case_only_if_the_document_is_one_of_its_documents(root, data):
    c = client(root)
    document = gutachten(c)
    page = c.get(document).text
    assert 'name="fall"' not in page  # the document belongs to no case: nothing to choose
    refused = post(c, f"{document}/woertlich", page, quote="Die Verwaltungskosten sollen", fall="altersvorsorge")
    assert refused.status_code == 400
    own = f"/quelle/{data['statement'].retrieval_id}"
    page = c.get(own).text
    assert 'name="fall"' in page and "altersvorsorge" in page  # a confirmed document of that case
    made = post(c, f"{own}/woertlich", page, quote=STATEMENT[:40], fall="altersvorsorge")
    assert made.status_code == 303
    claim_id = int(made.headers["location"].split("?")[0].rsplit("/", 1)[1])
    assert KnowledgeStore(context(root, "fall"), AUTHORITY).claim(claim_id)["case_name"] == "altersvorsorge"


def test_the_forms_of_the_document_page_need_the_session_and_its_token(root, data):
    c = client(root)
    document = gutachten(c)
    for path in ("/aussage", "/woertlich", "/beleg"):
        wrong = c.post(document + path, data={"csrf": "falsch", "quote": "x"}, headers={"Origin": BASE})
        assert wrong.status_code == 403
        assert c.post(document + path, data={"csrf": csrf(c.get(document).text), "quote": "x"},
                      headers={"Origin": "https://example.org"}).status_code == 403

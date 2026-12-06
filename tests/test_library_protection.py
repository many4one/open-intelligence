"""Review of PR #175 (C1.2): blocks hold in every search path at query time; the library's filters restrict a
search before its limit; the places a document is cited from show nothing a current rule hides; identical
bytes stored twice are decided by one rule everywhere; a claim with its quote is stored whole or not at all."""

import html
import json
import re

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalRecord, OriginalStore, StoreError
from open_intelligence.documents import cli as documents_cli, service as documents_service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig
from open_intelligence.knowledge import library
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_embeddings import FakeEncoder
from test_knowledge import AUTHORITY, put
from test_redaktion import client, csrf, data, post, root  # noqa: F401 - fixtures
from test_redaktion_library import EVERYTHING, connector_original, gutachten, indexed, rows, shown
from test_redaktion_sources import finish, upload

SECRET = "Geheime Steuer im gesperrten Dokument: Kapitalertragsteuer wird erstattet."
OPEN = "Offene Steuer im lesbaren Dokument: Kapitalertragsteuer wird erstattet."


def block(root, retrieval, workspace="fall"):
    knowledge = KnowledgeStore(context(root, workspace), EVERYTHING)
    version = knowledge.prepare_text(retrieval.sha256, actor="jutta")
    knowledge.block("text_version", version["id"], reason="source_withdrawn", actor="jutta")


def blocked_and_open(root):
    visible = indexed(root, connector_original(root, name="offen", title="Offen", text=OPEN))
    blocked = indexed(root, connector_original(root, name="zu", title="Gesperrt", text=SECRET))
    block(root, blocked)
    return visible, blocked


def refuse(monkeypatch, *retrieval_ids):
    """The current source rules no longer permit anything for these retrievals."""
    real = OriginalStore.check

    def check(self, retrieval, operation, **kwargs):
        if retrieval.retrieval_id in retrieval_ids:
            raise StoreError("restricted", "not permitted any more")
        return real(self, retrieval, operation, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", check)


# -- 1. blocks in every search path -------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["words", "semantic", "hybrid"])
def test_no_search_mode_shows_a_blocked_original(root, data, mode):
    visible, blocked = blocked_and_open(root)
    ctx = context(root, "fall")
    encoder = None if mode == "words" else FakeEncoder()
    if encoder:
        documents_service.embed(ctx, authority=EVERYTHING, encoder=encoder)
    # the caller passes no exclusion of its own: the search itself knows the blocks of its scope
    report = documents_service.search(ctx, "Steuer Kapitalertragsteuer", authority=EVERYTHING, mode=mode,
                                      match="any", encoder=encoder, diagnostics=True)
    assert [r["source_sha256"] for r in report["results"]] == [visible.sha256]
    assert report["coverage"]["withheld_results"] == 0 and report["coverage"]["indexed_documents"] == 1
    everything = json.dumps(report, ensure_ascii=False)
    assert blocked.sha256 not in everything and "Geheime" not in everything and blocked.retrieval_id not in everything


def test_the_command_line_search_leaves_out_a_blocked_original(root, data, capsys):
    visible, blocked = blocked_and_open(root)
    assert documents_cli.main(["search", "Kapitalertragsteuer", "--workspace", "fall", "--actor", "jutta",
                               "--store", str(root), "--json"]) == 0
    out = capsys.readouterr().out
    assert visible.sha256 in out and blocked.sha256 not in out and "Geheime" not in out
    assert json.loads(out)["coverage"]["withheld_results"] == 0
    assert documents_cli.main(["search", "Geheime", "--workspace", "fall", "--actor", "jutta", "--store",
                               str(root)]) != 0  # nothing found
    assert "Geheime Steuer" not in capsys.readouterr().out


def test_a_block_holds_for_its_scope_and_for_everyone_who_reads_that_scope(root, data):
    """A workspace's block hides the original there only; a block in the public area also hides the public
    original from every workspace that searches the public index."""
    public = indexed(root, put(root, SECRET, "oeffentlich.txt", workspace=None), None)

    def found(workspace):
        report = documents_service.search(context(root, workspace), "Kapitalertragsteuer", authority=EVERYTHING)
        return [r["source_sha256"] for r in report["results"]]
    assert found("fall") == found("anderer") == found(None) == [public.sha256]
    block(root, public, "fall")  # the workspace blocks its own text version of the public original
    assert found("fall") == [] and found("anderer") == found(None) == [public.sha256]
    block(root, public, None)    # the public area blocks it
    assert found("fall") == found("anderer") == found(None) == []


def test_rebuilding_the_index_does_not_bring_a_blocked_original_back(root, data):
    visible, blocked = blocked_and_open(root)
    ctx = context(root, "fall")
    rebuilt = documents_service.rebuild(ctx, authority=EVERYTHING, reprocess=True, extraction=ExtractionConfig(),
                                        chunking=ChunkConfig())
    assert rebuilt["reprocessed"]
    report = documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING)
    assert [r["source_sha256"] for r in report["results"]] == [visible.sha256]


def test_blocks_that_cannot_be_read_close_the_search(root, data):
    blocked_and_open(root)
    ctx = context(root, "fall")
    (ctx.directory / "wissen.sqlite3").write_bytes(b"keine Datenbank")
    with pytest.raises(Exception) as refused:  # no result rather than one that may be blocked
        documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING)
    assert "results" not in str(refused.value)


def test_the_disclosure_check_of_other_readers_refuses_a_blocked_original(root, data):
    """The review cockpit and the report pipeline decide with ``service._Authorizer``: it knows the blocks too."""
    visible, blocked = blocked_and_open(root)
    ctx = context(root, "fall")
    gate = documents_service._Authorizer(ctx, EVERYTHING)
    captures = {d["sha256"]: d["captures"] for d in ctx.document_index().documents()}
    assert gate.problems(visible.sha256, captures[visible.sha256]) == []
    assert gate.problems(blocked.sha256, captures[blocked.sha256]) == ["blocked"]


# -- 2. filters before the limit ----------------------------------------------------------------------------

def many_better_hits(root, count=210):
    """One document that mentions the word once in a long text, and many short ones that are all about it."""
    filler = "Die Anhörung behandelt die Finanzierung der Pflege und andere Fragen der Verwaltung. " * 40
    target = indexed(root, connector_original(root, name="ziel", title="Zieldokument",
                                              text=filler + "Am Rande wird ein Kostendeckel erwähnt. " + filler))
    for n in range(count):
        indexed(root, connector_original(root, name=f"laut{n}", title=f"Lautes Papier {n}",
                                         text=f"Kostendeckel Kostendeckel Kostendeckel Papier {n}."))
    return target


def test_a_filter_restricts_the_search_before_its_limit(root, data):
    target = many_better_hits(root)
    c = client(root)
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    everything = library.search(knowledge, "Kostendeckel")
    assert target.sha256 not in everything.hits and everything.more  # 210 better passages come first
    narrowed = library.search(knowledge, "Kostendeckel", only={target.sha256})
    assert list(narrowed.hits) == [target.sha256] and not narrowed.more and not narrowed.incomplete
    page = c.get("/quellen", params={"q": "Kostendeckel", "titel": "Zieldokument"}).text
    assert len(rows(page)) == 1 and "Zieldokument" in rows(page)[0] and "1 von 212 Dokumenten" in shown(page)
    assert "weitere Fundstellen" not in shown(page)
    unfiltered = shown(c.get("/quellen", params={"q": "Kostendeckel"}).text)
    assert "weitere Fundstellen" in unfiltered  # true here: more passages match than were evaluated
    # the document's own page searches in this document
    own = shown(c.get(f"/quelle/{target.retrieval_id}", params={"q": "Kostendeckel"}).text).split("Suchtreffer")[1]
    assert "Kostendeckel" in own and "Keine Treffer" not in own


def test_a_search_that_could_not_look_at_every_passage_says_so(root, data, monkeypatch):
    target = many_better_hits(root, count=60)
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    monkeypatch.setattr(documents_service, "SCAN_LIMIT", 20)
    monkeypatch.setattr(documents_service, "MAX_SQL_SET", 0)  # as with a set too large for the query itself
    result = library.search(knowledge, "Kostendeckel", only={target.sha256})
    assert result.hits == {} and result.incomplete and not result.more
    page = shown(client(root).get("/quellen", params={"q": "Kostendeckel", "titel": "Zieldokument"}).text)
    assert "nicht alle Fundstellen geprüft" in page and "0 von 62 Dokumenten" in page
    monkeypatch.undo()
    assert not library.search(knowledge, "Kostendeckel", only={target.sha256}).incomplete


# -- 3. the places a document is cited from -------------------------------------------------------------------

def two_sources(root):
    """A claim in a person's words that rests on two documents."""
    first = indexed(root, connector_original(root, name="a", title="Erste Quelle", text="Die erste Quelle nennt "
                                                                                       "einen Kostendeckel."))
    second = indexed(root, connector_original(root, name="b", title="Zweite Quelle", text="Die zweite Quelle nennt "
                                                                                         "eine vertrauliche Zahl."))
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Beide Quellen zusammen: Kostendeckel und die vertrauliche Zahl 42.",
                                kind="quellenaussage", rendering="quellenuebergreifend", actor="jutta")
    knowledge.add_quote(claim, sha256=first.sha256, quote="einen Kostendeckel", actor="jutta")
    knowledge.add_quote(claim, sha256=second.sha256, quote="eine vertrauliche Zahl", actor="jutta")
    return first, second, claim


def test_the_citing_claims_text_is_hidden_when_another_source_lost_its_permission(root, data, monkeypatch):
    first, second, claim = two_sources(root)
    c = client(root)
    page = shown(c.get(f"/quelle/{first.retrieval_id}").text)
    assert "vertrauliche Zahl 42" in page.split("Belegstellen")[1]
    refuse(monkeypatch, second.retrieval_id)
    cited = shown(c.get(f"/quelle/{first.retrieval_id}").text).split("Belegstellen")[1]
    assert "vertrauliche Zahl" not in cited and "[gesperrt]" in cited  # the claim may repeat the lost source
    assert f"A{claim}" in cited and "einen Kostendeckel" in cited      # its quote from this document stays
    quotes = KnowledgeStore(context(root, "fall"), AUTHORITY).quotes_from(first.sha256)
    assert [(q["claim"], q["claim_text"]) for q in quotes] == [(claim, None)]


def test_the_citing_claims_text_is_hidden_while_a_permission_cannot_be_checked(root, data, monkeypatch):
    first, second, claim = two_sources(root)
    real = OriginalStore.list

    def unreadable(self, *, authority, provider=None, sha256=None):
        if sha256 == second.sha256:
            raise StoreError("store_unavailable", "the store cannot be read now")
        return real(self, authority=authority, provider=provider, sha256=sha256)
    monkeypatch.setattr(OriginalStore, "list", unreadable)
    cited = shown(client(root).get(f"/quelle/{first.retrieval_id}").text).split("Belegstellen")[1]
    assert "vertrauliche Zahl" not in cited and "[gesperrt]" in cited
    monkeypatch.undo()  # nothing was withdrawn for good: checkable again, shown again
    assert "vertrauliche Zahl 42" in shown(client(root).get(f"/quelle/{first.retrieval_id}").text)


def test_a_blocked_claim_or_evidence_is_no_place_a_document_is_cited_from(root, data):
    first, second, claim = two_sources(root)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    [quote] = knowledge.quotes_from(second.sha256)
    knowledge.block("evidence", quote["evidence"], reason="privacy", actor="jutta")
    assert knowledge.quotes_from(second.sha256) == []
    [other] = knowledge.quotes_from(first.sha256)
    assert other["claim_text"] is None  # the claim rests on blocked evidence: its text is not shown
    knowledge.block("claim", claim, reason="privacy", actor="jutta")
    assert knowledge.quotes_from(first.sha256) == []


# -- 4. identical bytes stored twice ------------------------------------------------------------------------

def stored_twice(root, text="Dasselbe Papier zum Kostendeckel, zweimal gespeichert."):
    first = connector_original(root, name="eins", title="Erste Kopie", text=text)
    address = "https://www.bundesfinanzministerium.de/zwei"
    record = OriginalRecord(text.encode(), "ministerium-stellungnahme", "consultation-statement", "zwei",
                            address, address,
                            "2026-11-21T10:00:00+00:00", "text/plain", 200, {"title": "Zweite Kopie"})
    second = context(root, "fall").originals().put(record, restrictions=public_restrictions(),
                                                   authority=EVERYTHING).retrieval
    assert first.sha256 == second.sha256 and first.retrieval_id != second.retrieval_id
    indexed(root, first)
    return first, second


def decisions(c, root, retrieval, page) -> dict:
    """What every entry point decides about one stored copy."""
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    try:
        library.original(knowledge, retrieval.retrieval_id)
        function = True
    except StoreError:
        function = False
    listed = c.get("/quellen").text
    made = post(c, f"/quelle/{retrieval.retrieval_id}/woertlich", page, quote="Dasselbe Papier zum Kostendeckel")
    return {"list": f"/quelle/{retrieval.retrieval_id}" in listed,
            "page": c.get(f"/quelle/{retrieval.retrieval_id}").status_code == 200,
            "original": c.get(f"/original/{retrieval.retrieval_id}").status_code == 200, "function": function,
            "write": made.status_code == 303,
            "search": retrieval.sha256 in library.search(knowledge, "Kostendeckel").hits}


def test_two_copies_of_the_same_bytes_are_decided_alike_everywhere(root, data, monkeypatch):
    first, second = stored_twice(root)
    # the text version of these bytes, as the job „Text gewinnen“ makes it: a request of the Redaktion makes none
    KnowledgeStore(context(root, "fall"), EVERYTHING).prepare_text(first.sha256, actor="jutta")
    c = client(root)
    page = c.get("/quellen").text
    allowed = dict.fromkeys(("list", "page", "original", "function", "write", "search"), True)
    assert decisions(c, root, first, page) == allowed and decisions(c, root, second, page) == allowed
    refuse(monkeypatch, second.retrieval_id)  # one copy's source rules no longer permit reading
    refused = dict.fromkeys(allowed, False)
    # derived text, passages and quotes belong to the bytes: the strictest copy decides, in every entry point
    assert decisions(c, root, first, page) == refused
    assert decisions(c, root, second, page) == refused
    listed = c.get("/quellen").text
    assert "Erste Kopie" not in listed and "Zweite Kopie" not in listed and first.sha256[:12] not in listed


def test_copies_in_different_partitions_are_decided_separately(root, data, monkeypatch):
    """The same bytes in the workspace and in the public area: each partition by its own copies (documents.md)."""
    text = "Ein Papier zum Kostendeckel, öffentlich und im Bereich."
    own = indexed(root, connector_original(root, name="eigen", title="Eigene Kopie", text=text))
    public = indexed(root, put(root, text, "oeffentlich.txt", workspace=None), None)
    assert own.sha256 == public.sha256
    refuse(monkeypatch, public.retrieval_id)
    c = client(root)
    assert "Eigene Kopie" in c.get("/quellen").text and c.get(f"/quelle/{own.retrieval_id}").status_code == 200
    assert c.get(f"/quelle/{public.retrieval_id}").status_code == 400


# -- 5. smaller corrections ---------------------------------------------------------------------------------

def test_a_claim_with_its_quote_is_stored_whole_or_not_at_all(root, data, monkeypatch):
    c = client(root)
    document = gutachten(c)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    before = len(knowledge.claims())

    def send(**fields):
        form = {"text": "Die Kommission will die Kosten begrenzen.", "kind": "quellenaussage",
                "rendering": "sinngemaess", "quote": "Die Kommission empfiehlt einen Kostendeckel", **fields}
        return post(c, f"{document}/aussage", c.get(document).text, **form)
    assert send(quote="ab").status_code == 400 and len(knowledge.claims()) == before       # too short to be a quote
    assert send(rendering="woertlich").status_code == 400 and len(knowledge.claims()) == before
    real = KnowledgeStore._insert_quote

    def failing(self, *args, **kwargs):
        raise KnowledgeError("the evidence could not be stored")
    monkeypatch.setattr(KnowledgeStore, "_insert_quote", failing)
    assert send().status_code == 400 and len(knowledge.claims()) == before                  # no claim without its quote
    monkeypatch.setattr(KnowledgeStore, "_insert_quote", real)
    # a quote that is not in the text is stored on purpose, and said so: the claim is a hypothesis until evidenced
    made = send(quote="Das steht dort so nicht.")
    assert made.status_code == 303 and len(knowledge.claims()) == before + 1
    claim_id = int(made.headers["location"].split("?")[0].rsplit("/", 1)[1])
    status = knowledge.status(claim_id)
    assert status["quote"] == "not_found" and status["effective_kind"] == "hypothese" and not status["usable"]
    assert "Hypothese" in html.unescape(c.get(made.headers["location"]).text)
    good = send()
    assert good.status_code == 303 and len(knowledge.claims()) == before + 2


def ids(page: str) -> list[str]:
    return re.findall(r'\sid="([^"]+)"', page)


def test_no_html_id_is_given_twice(root, data):
    c = client(root)
    document = gutachten(c)
    for address in ("/quellen", document, document + "?q=Kostendeckel"):
        found = ids(c.get(address).text)
        assert len(found) == len(set(found)), sorted(i for i in set(found) if found.count(i) > 1)


@pytest.mark.parametrize("value", ["²", "-1", "0", "1.5", "abc", "9" * 40, "", "٣", "1e3", " 2 "])
def test_the_page_number_is_taken_only_as_a_plain_number(root, data, value):
    c = client(root)
    gutachten(c)
    answer = c.get("/quellen", params={"seite": value})
    assert answer.status_code == 200 and "Gutachten der Kommission" in answer.text
    assert c.get("/quelle/" + data["statement"].retrieval_id, params={"aussage": value}).status_code == 200


def test_the_reasons_about_external_ai_are_german(root, data):
    c = client(root)
    document = gutachten(c)
    page = shown(c.get(document).text)
    for english in ("source restrictions", "do not permit", "internal file", "opt-in", "for purpose"):
        assert english not in page, english
    assert "nicht erlaubt" in page and "interne Datei" in page
    allowed, _ = finish(c, upload(c, c.get("/quellen").text, "papier.txt", b"Ein anderes, oeffentliches Papier.",
                                  adresse="https://ec.europa.eu/papier.pdf", extern="ja"))
    assert "explicit" not in shown(allowed.text) and "ausdrücklich" in shown(allowed.text)

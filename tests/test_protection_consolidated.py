"""Final review of PR #175: one reading of the blocks for every access (a block in the public area holds for
every workspace that reads it); statistics and ranking of the semantic search over the permitted documents
only; the frozen review interface knows the blocks; identical bytes in the knowledge layer follow the
strictest copy of their partition (ADR-036), partitions being decided separately."""

import sqlite3

import pytest

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalRecord, OriginalStore, StoreError
from open_intelligence.documents import service as documents_service
from open_intelligence.knowledge import library
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.review.sources import ReviewData, ReviewError
from test_embeddings import FakeEncoder
from test_knowledge import AUTHORITY, put
from test_library_protection import OPEN, SECRET, block, blocked_and_open, refuse, stored_twice
from test_redaktion import client, data, root  # noqa: F401 - fixtures
from test_redaktion_library import EVERYTHING, connector_original, indexed, shown

PUBLIC_TEXT = "Ein öffentliches Papier: Die Kapitalertragsteuer wird erstattet, sagt die Behörde."


def confirmed_claim(root, sha256, quote, workspace="fall", text="Die Behörde erstattet die Steuer."):
    """A claim in a person's words with a verified quote, confirmed: usable until something changes."""
    knowledge = KnowledgeStore(context(root, workspace), AUTHORITY)
    made = knowledge.add_claim_with_quote(text, kind="quellenaussage", actor="jutta", rendering="sinngemaess",
                                          sha256=sha256, quote=quote)
    knowledge.assess(made["claim"], decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(made["claim"])["state"])
    assert knowledge.status(made["claim"])["usable"]
    return made


# -- 1. one reading of the blocks ---------------------------------------------------------------------------

def test_a_public_block_closes_every_access_from_a_workspace(root, data):
    public = indexed(root, put(root, PUBLIC_TEXT, "papier.txt", workspace=None), None)
    made = confirmed_claim(root, public.sha256, "Die Kapitalertragsteuer wird erstattet")
    other = confirmed_claim(root, public.sha256, "sagt die Behörde", workspace="anderer")
    c = client(root)
    assert c.get(f"/quelle/{public.retrieval_id}").status_code == 200
    assert c.get(f"/textfassung/{made['text_version']}").status_code == 200
    block(root, public, None)  # the public area blocks its text of the public original

    for workspace, claim in (("fall", made), ("anderer", other)):
        ctx = context(root, workspace)
        knowledge = KnowledgeStore(ctx, EVERYTHING)
        assert public.sha256 in ctx.blocked_originals() and public.sha256 in knowledge.blocked_originals()
        # library, document page, stored original
        with pytest.raises(StoreError):
            library.original(knowledge, public.retrieval_id)
        with pytest.raises(StoreError) as refused:
            knowledge.read_original(public.retrieval_id)
        assert refused.value.code == "blocked"
        assert library.search(knowledge, "Kapitalertragsteuer").hits == {}
        # text versions
        assert knowledge.text_version(claim["text_version"])["blocked"]
        assert knowledge.text_versions_of(public.sha256) == []
        for read in (lambda: knowledge.read_text(claim["text_version"]),
                     lambda: knowledge.prepare_text(public.sha256, actor="jutta"),
                     lambda: knowledge.add_quote(claim["claim"], sha256=public.sha256, quote="Ein öffentliches Papier",
                                                 actor="jutta"),
                     lambda: knowledge.add_verbatim_claim(sha256=public.sha256, quote="Ein öffentliches Papier",
                                                          actor="jutta")):
            with pytest.raises(KnowledgeError):
                read()
        # claims and evidence
        status = knowledge.status(claim["claim"])
        assert not status["usable"] and not status["evidenced"]
        assert knowledge.claim(claim["claim"])["text"] is None  # it may repeat the blocked text
        [evidence] = knowledge.evidence(claim["claim"])
        assert evidence["hidden"] and evidence["quote"] is None
        assert knowledge.quotes_from(public.sha256) == []
        assert knowledge.verify(claim["claim"], actor="jutta") == []  # nothing active is left to verify
        # search
        report = documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING)
        assert report["results"] == [] and report["coverage"]["withheld_results"] == 0
    # the Redaktion of the workspace
    for address in (f"/quelle/{public.retrieval_id}", f"/original/{public.retrieval_id}",
                    f"/textfassung/{made['text_version']}"):
        assert c.get(address).status_code == 400, address
    page = shown(c.get(f"/aussage/{made['claim']}").text)
    assert "[gesperrt]" in page and "Kapitalertragsteuer wird erstattet" not in page
    assert "Kapitalertragsteuer" not in shown(c.get("/quellen", params={"q": "Kapitalertragsteuer"}).text).split(
        "Dokumenten")[1]


def test_a_workspaces_own_block_holds_there_only(root, data):
    public = indexed(root, put(root, PUBLIC_TEXT, "papier.txt", workspace=None), None)
    made = confirmed_claim(root, public.sha256, "Die Kapitalertragsteuer wird erstattet")
    other = confirmed_claim(root, public.sha256, "sagt die Behörde", workspace="anderer")
    KnowledgeStore(context(root, "fall"), EVERYTHING).block("text_version", made["text_version"],
                                                            reason="privacy", actor="jutta")
    assert not KnowledgeStore(context(root, "fall"), AUTHORITY).status(made["claim"])["usable"]
    elsewhere = KnowledgeStore(context(root, "anderer"), AUTHORITY)
    assert elsewhere.status(other["claim"])["usable"] and elsewhere.read_text(other["text_version"])
    assert public.sha256 not in context(root, "anderer").blocked_originals()
    assert public.sha256 not in context(root, None).blocked_originals()


@pytest.mark.parametrize("damage", ["garbage", "tables"])
def test_block_data_that_cannot_be_read_closes_every_access(root, data, damage):
    public = indexed(root, put(root, PUBLIC_TEXT, "papier.txt", workspace=None), None)
    made = confirmed_claim(root, public.sha256, "Die Kapitalertragsteuer wird erstattet")
    path = context(root, None).directory / "wissen.sqlite3"
    KnowledgeStore(context(root, None), EVERYTHING).claims()  # the public area has a knowledge database
    if damage == "garbage":
        path.write_bytes(b"keine Datenbank " * 64)
    else:  # a database of the right version whose block tables are gone: nothing reliable can be read
        with sqlite3.connect(path) as db:
            db.execute("DROP TABLE blocks")
    ctx = context(root, "fall")
    knowledge = KnowledgeStore(ctx, EVERYTHING)
    for read in (ctx.blocked_originals, lambda: knowledge.status(made["claim"]),
                 lambda: knowledge.read_text(made["text_version"]), lambda: library.originals(knowledge),
                 lambda: knowledge.read_original(public.retrieval_id),
                 lambda: documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING)):
        with pytest.raises(StoreError) as refused:
            read()
        assert refused.value.code == "store_unavailable"
    c = client(root)
    assert c.get(f"/quelle/{public.retrieval_id}").status_code == 500
    assert "Kapitalertragsteuer" not in c.get("/quellen").text


def test_one_implementation_reads_the_blocks(root, data):
    """The search, the knowledge store and the library ask the scope context; the documents module does not
    import the knowledge layer."""
    import inspect

    from open_intelligence.data import blocks
    from open_intelligence.documents import index, service
    for module in (service, index, blocks):
        assert "open_intelligence.knowledge" not in inspect.getsource(module), module.__name__
    visible, blocked = blocked_and_open(root)
    ctx = context(root, "fall")
    expected = frozenset({blocked.sha256})
    assert ctx.blocked_originals() == expected == frozenset(KnowledgeStore(ctx, EVERYTHING).blocked_originals())
    assert blocks.blocked_in(ctx.directory) == set(expected) and blocks.blocked_in(ctx.root) == set()
    assert blocks.blocked_in(root / "gibt-es-nicht") == set()  # no knowledge database: no blocks


# -- 2. semantic search: statistics and ranking over the permitted documents -----------------------------------

def embedded(root, workspace="fall"):
    documents_service.embed(context(root, workspace), authority=EVERYTHING, encoder=FakeEncoder())


def test_missing_vectors_are_counted_for_permitted_documents_only(root, data):
    visible = indexed(root, connector_original(root, name="offen", title="Offen", text=OPEN))
    embedded(root)
    blocked = indexed(root, connector_original(root, name="zu", title="Gesperrt", text=SECRET))  # no vectors yet
    unselected = indexed(root, connector_original(root, name="neben", title="Daneben", text="Wetter und Regen."))
    ctx = context(root, "fall")

    def missing(**kw):
        report = documents_service.search(ctx, "Steuer", authority=EVERYTHING, mode="semantic",
                                          encoder=FakeEncoder(), **kw)
        return report["coverage"]["chunks_without_vectors"]
    assert missing() == 2  # the two documents indexed after the embedding run
    block(root, blocked)
    assert missing() == 1  # the blocked one is not counted any more
    assert missing(only={visible.sha256}) == 0 and missing(only={unselected.sha256}) == 1
    assert missing(excluded=frozenset({unselected.sha256})) == 0


@pytest.mark.parametrize("mode", ["words", "semantic", "hybrid"])
def test_blocked_and_unselected_documents_take_no_place_before_the_scan_limit(root, data, monkeypatch, mode):
    """Many better passages in blocked and in unselected documents, and a scan limit of two rows: the one
    permitted document is still found, and nothing is reported as incomplete."""
    wanted = indexed(root, connector_original(root, name="ziel", title="Ziel",
                                              text="Am Rande: Steuer. " + "Wetter " * 30))
    loud = [indexed(root, connector_original(root, name=f"laut{n}", title=f"Laut {n}",
                                             text=f"Steuer Steuer Steuer {n}")) for n in range(6)]
    embedded(root)
    for retrieval in loud[:3]:
        block(root, retrieval)
    monkeypatch.setattr(documents_service, "SCAN_LIMIT", 2)
    ctx = context(root, "fall")
    report = documents_service.search(ctx, "Steuer", authority=EVERYTHING, mode=mode, match="any",
                                      encoder=None if mode == "words" else FakeEncoder(), only={wanted.sha256},
                                      limit=5)
    assert [r["source_sha256"] for r in report["results"]] == [wanted.sha256]
    assert report["coverage"]["scan_limit_reached"] == []
    # without the selection the scan limit is reached, and said: three unblocked better documents remain
    report = documents_service.search(ctx, "Steuer", authority=EVERYTHING, mode=mode, match="any",
                                      encoder=None if mode == "words" else FakeEncoder(), limit=5)
    assert report["coverage"]["scan_limit_reached"] == [ctx.scope]
    assert not {r["source_sha256"] for r in report["results"]} & {r.sha256 for r in loud[:3]}


# -- 3. the frozen review interface ------------------------------------------------------------------------

def test_the_review_interface_shows_nothing_of_a_blocked_original(root, data):
    visible, blocked = blocked_and_open(root)
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    ids = {d["sha256"]: [c["chunk_id"] for c in context(root, "fall").document_index().chunks(d["sha256"])]
           for d in context(root, "fall").document_index().documents()}
    assert review.original(visible.retrieval_id)["retrieval"]["sha256"] == visible.sha256
    assert "Offene Steuer" in review.extracted_text(visible.sha256)
    assert review.chunks_for(visible.sha256, quote="Offene Steuer")
    with pytest.raises(ReviewError):
        review.original(blocked.retrieval_id)
    assert review.extracted_text(blocked.sha256) is None
    assert review.chunks_for(blocked.sha256, quote="Geheime Steuer") == []
    assert review.chunk(ids[blocked.sha256][0]) == {"chunk_id": ids[blocked.sha256][0], "withheld": ["blocked"]}
    assert review._evidence(blocked.retrieval_id, "Geheime Steuer", None)["status"] == "original_unavailable"
    found = review.search("Kapitalertragsteuer")
    assert [r["source_sha256"] for r in found["results"]] == [visible.sha256]
    assert review.overview()["documents"] == 1  # the open one; the blocked one is not counted
    assert blocked.retrieval_id not in str(review.related(visible))


def test_the_review_interface_knows_a_block_set_while_it_runs(root, data):
    visible = indexed(root, connector_original(root, name="offen", title="Offen", text=OPEN))
    review = ReviewData(str(root), workspace="fall", actor="jutta")  # one long session
    assert review.original(visible.retrieval_id)
    block(root, visible)
    with pytest.raises(ReviewError):
        review.original(visible.retrieval_id)
    assert review.extracted_text(visible.sha256) is None and review.search("Steuer")["results"] == []


# -- 4. identical bytes in the knowledge layer ----------------------------------------------------------------

def rows_of(root, table, workspace="fall"):
    with sqlite3.connect(context(root, workspace).directory / "wissen.sqlite3") as db:
        return db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()


def test_the_strictest_copy_of_a_partition_decides_in_the_knowledge_layer(root, data, monkeypatch):
    first, second = stored_twice(root)
    made = confirmed_claim(root, first.sha256, "Dasselbe Papier zum Kostendeckel", text="Das Papier nennt den Deckel.")
    evidence_before, assessments_before = rows_of(root, "evidence"), rows_of(root, "assessments")
    c = client(root)
    assert c.get(f"/textfassung/{made['text_version']}").status_code == 200
    refuse(monkeypatch, second.retrieval_id)  # one of the two copies no longer permits reading
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    status = knowledge.status(made["claim"])
    assert not status["usable"] and not status["evidenced"]  # one readable copy is not enough any more
    [evidence] = knowledge.evidence(made["claim"])
    assert evidence["invalidated"]["cause"] == "withdrawn" and evidence["hidden"]
    assert knowledge.claim(made["claim"])["text"] is None
    with pytest.raises(KnowledgeError):
        knowledge.read_text(made["text_version"])
    with pytest.raises((KnowledgeError, StoreError)):
        knowledge.prepare_text(first.sha256, actor="jutta")
    assert c.get(f"/textfassung/{made['text_version']}").status_code == 400
    assert c.get(f"/original/{first.retrieval_id}").status_code == 400
    assert "Dasselbe Papier" not in shown(c.get(f"/aussage/{made['claim']}").text)
    # nothing stored was removed or rewritten: evidence, ids and the person's decision are all there
    assert rows_of(root, "evidence") == evidence_before and rows_of(root, "assessments") == assessments_before
    assert knowledge.claim(made["claim"])["id"] == made["claim"]


def test_a_permission_that_cannot_be_checked_now_withdraws_nothing(root, data, monkeypatch):
    first, second = stored_twice(root)
    made = confirmed_claim(root, first.sha256, "Dasselbe Papier zum Kostendeckel", text="Das Papier nennt den Deckel.")
    real = OriginalStore.list

    def unreadable(self, *, authority, provider=None, sha256=None):
        if sha256 == first.sha256:
            raise StoreError("store_unavailable", "the store cannot be read now")
        return real(self, authority=authority, provider=provider, sha256=sha256)
    monkeypatch.setattr(OriginalStore, "list", unreadable)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    status = knowledge.status(made["claim"])
    assert status["quote"] == "unavailable" and not status["usable"]
    assert rows_of(root, "invalidations") == []  # hidden for now, not withdrawn for good
    monkeypatch.undo()
    assert KnowledgeStore(context(root, "fall"), AUTHORITY).status(made["claim"])["usable"]


def same_bytes_in_both_partitions(root, text="Ein Papier zum Kostendeckel, im Bereich und öffentlich."):
    own = indexed(root, connector_original(root, name="eigen", title="Eigene Kopie", text=text))
    public = indexed(root, put(root, text, "oeffentlich.txt", workspace=None), None)
    assert own.sha256 == public.sha256
    return own, public


@pytest.mark.parametrize("refused,readable", [("public", True), ("own", True), ("both", False)])
def test_partitions_are_decided_separately(root, data, monkeypatch, refused, readable):
    """The same bytes in the workspace and in the public area: a partition whose every copy permits is enough;
    each copy's page follows its own partition."""
    own, public = same_bytes_in_both_partitions(root)
    made = confirmed_claim(root, own.sha256, "Ein Papier zum Kostendeckel", text="Das Papier nennt den Deckel.")
    refuse(monkeypatch, *{"public": [public.retrieval_id], "own": [own.retrieval_id],
                          "both": [own.retrieval_id, public.retrieval_id]}[refused])
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    assert knowledge.status(made["claim"])["usable"] is readable
    if readable:  # the text is read from the partition that permits, whichever copy is newer
        assert knowledge.prepare_text(own.sha256, actor="jutta")["id"] == made["text_version"]
        assert knowledge.read_text(made["text_version"])
    c = client(root)
    assert (c.get(f"/quelle/{own.retrieval_id}").status_code == 200) is (refused == "public")
    assert (c.get(f"/quelle/{public.retrieval_id}").status_code == 200) is (refused == "own")


def test_two_public_copies_of_which_one_forbids_are_not_readable_in_a_workspace(root, data, monkeypatch):
    text = "Zweimal öffentlich gespeichert: der Kostendeckel."
    first = indexed(root, put(root, text, "eins.txt", workspace=None), None)
    second = put(root, text, "zwei.txt", workspace=None)
    assert first.sha256 == second.sha256 and first.retrieval_id != second.retrieval_id
    made = confirmed_claim(root, first.sha256, "der Kostendeckel", text="Das Papier nennt den Deckel.")
    refuse(monkeypatch, second.retrieval_id)
    assert not KnowledgeStore(context(root, "fall"), AUTHORITY).status(made["claim"])["usable"]
    assert client(root).get(f"/quelle/{first.retrieval_id}").status_code == 400


def test_a_case_reads_its_documents_by_the_same_rule(root, data, monkeypatch):
    first, second = stored_twice(root)
    cases = CaseStore(context(root, "fall"))
    member = cases.add("altersvorsorge", first.sha256, role="source", label="Doppelt", authority=AUTHORITY,
                       actor="jutta", found_by=FoundBy.of("manual"))
    assert "Kostendeckel" in cases.text(member, authority=AUTHORITY)
    refuse(monkeypatch, second.retrieval_id)
    with pytest.raises(Exception) as unreadable:
        cases.text(member, authority=AUTHORITY)
    assert "Unreadable" in type(unreadable.value).__name__


def test_external_ai_needs_every_copy_of_the_partition(root, data):
    """An internal upload and a copy that permits external AI, the same bytes: the upload's rule still holds."""
    from test_redaktion_sources import finish, upload
    c = client(root)
    text = b"Dieselben Bytes, einmal intern und einmal mit Erlaubnis."
    page, _ = finish(c, upload(c, c.get("/quellen").text, "intern.txt", text))
    finish(c, upload(c, c.get("/quellen").text, "frei.txt", text, adresse="https://ec.europa.eu/frei.txt",
                     extern="ja"))
    knowledge = KnowledgeStore(context(root, "fall"), EVERYTHING)
    copies = [r for _, r in library.originals(knowledge) if r.record_id in ("intern.txt", "frei.txt")]
    assert len(copies) == 2 and copies[0].sha256 == copies[1].sha256
    for retrieval in copies:  # no page says „erlaubt“ for bytes one of whose copies forbids it
        assert "Externe KI nicht erlaubt" in " ".join(shown(c.get(f"/quelle/{retrieval.retrieval_id}").text).split())
    from open_intelligence import cli_common
    from open_intelligence.core.foundation import Operation
    opted_in = KnowledgeStore(context(root, "fall"), cli_common.operator_authority("jutta", {
        Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.EXTERNAL_PROCESS}))
    # K1 (ADR-079): whether content may go to an external model is asked of the one decision, before a request,
    # no longer of the knowledge store when a run is stored (which now takes the proof of the run instead).
    from open_intelligence.data import protection
    from open_intelligence.data.original_store import StoreError
    external = protection.ModelEndpoint("https://models.example.net/v1")

    def asked(sha):
        return protection.examine_model_request(opted_in.ctx, opted_in.authority,
                                                protection.originals_subject([sha]), external, env={})
    with pytest.raises(StoreError):  # also for an operator who opted in to external AI for this run
        asked(copies[0].sha256)
    with pytest.raises(KnowledgeError):  # and without a proof nothing of such a run is stored
        opted_in._external_permitted({"external": True, "inputs": [copies[0].sha256]}, [])
    finish(c, upload(c, c.get("/quellen").text, "nur-frei.txt", b"Andere Bytes, nur mit Erlaubnis gespeichert.",
                     adresse="https://ec.europa.eu/nur-frei.txt", extern="ja"))
    [alone] = [r for _, r in library.originals(knowledge) if r.record_id == "nur-frei.txt"]
    assert asked(alone.sha256) == "external"  # every copy permits: accepted


# -- last review of PR #175 -----------------------------------------------------------------------------------

from open_intelligence.documents import source_text  # noqa: E402
from open_intelligence.knowledge.articles import Articles  # noqa: E402
from test_knowledge import LAW_V1, LAW_V2, case_with_versions  # noqa: E402


def law_case(root):
    """A case whose two Fassungen are public originals, and a usable claim that rests on a Verlauf finding."""
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    cases = case_with_versions(root, t1, t2)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Die Vorschrift wurde im Verfahren geändert.", kind="tatsache",
                                rendering="zusammenfassung", actor="jutta", case="f")
    knowledge.add_history(claim, designation="§ 1", version="T2", actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta", state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"]
    return t1, t2, cases, claim


# 1. case texts and comparisons

@pytest.mark.parametrize("where", ["fall", None], ids=["private Sperre", "öffentliche Sperre"])
def test_a_blocked_original_is_not_read_for_case_texts_or_comparisons(root, data, where):
    t1, t2, cases, _ = law_case(root)
    member = next(m for m in cases.members("f") if m.sha256 == t1.sha256)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    assert "§ 1" in cases.text(member, authority=AUTHORITY)
    assert source_text.read_permitted(context(root, "fall"), AUTHORITY, t1.sha256)[1]
    assert knowledge.compute("f", "jutta")["history"]
    block(root, t1, where)
    with pytest.raises(source_text.OriginalError):
        source_text.read_permitted(context(root, "fall"), AUTHORITY, t1.sha256)
    with pytest.raises(Exception) as unreadable:
        cases.text(member, authority=AUTHORITY)
    assert "Unreadable" in type(unreadable.value).__name__ and "§ 1" not in str(unreadable.value)
    with pytest.raises(Exception) as refused:  # no Verlauf is computed from a blocked Fassung
        knowledge.compute("f", "jutta")
    assert LAW_V1[:40] not in str(refused.value)
    other = context(root, "anderer")  # a private block holds in its workspace only; a public one everywhere
    if where is None:
        with pytest.raises(source_text.OriginalError):
            source_text.read_permitted(other, AUTHORITY, t1.sha256)
    else:
        assert source_text.read_permitted(other, AUTHORITY, t1.sha256)[1]


# 2. history evidence

@pytest.mark.parametrize("where", ["fall", None], ids=["private Sperre", "öffentliche Sperre"])
def test_a_blocked_original_protects_the_history_findings_that_rest_on_it(root, data, where):
    t1, t2, _, claim = law_case(root)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    articles = Articles(knowledge)
    articles.create("verlauf", title="Der Verlauf", actor="jutta")
    articles.take_over("verlauf", claim, actor="jutta")
    kept = {table: rows_of(root, table) for table in ("evidence", "history_refs", "assessments", "claims")}
    block(root, t1, where)  # one of the Fassungen the finding was computed from
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    status = knowledge.status(claim)
    assert not status["usable"] and not status["evidenced"] and status["finding"] == "none"
    [evidence] = knowledge.evidence(claim)
    assert evidence["hidden"] and not evidence["active"]
    assert knowledge.claim(claim)["text"] is None  # it may repeat what the blocked Fassung said
    assert knowledge.states(claim)[-1]["evidence"] == []
    # in the article: the taken-over passage no longer counts as checked
    blocked_in_article = str(Articles(knowledge).problems("verlauf"))
    assert f"A{claim}" in blocked_in_article or str(claim) in blocked_in_article
    # nothing stored was removed or rewritten: evidence, the finding's snapshot, the person's decision
    assert {table: rows_of(root, table) for table in kept} == kept
    # the other workspace: untouched by a private block
    assert (t1.sha256 in context(root, "anderer").blocked_originals()) is (where is None)


# 3. the frozen review interface and current source permissions

def test_the_review_interface_respects_a_withdrawn_permission_without_a_block(root, data, monkeypatch):
    visible = indexed(root, connector_original(root, name="offen", title="Offen", text=OPEN))
    closed = indexed(root, connector_original(root, name="zu", title="Entzogen", text=SECRET))
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert "Geheime" in review.extracted_text(closed.sha256) and review.original(closed.retrieval_id)
    assert review.chunks_for(closed.sha256, quote="Geheime Steuer")
    refuse(monkeypatch, closed.retrieval_id)  # the source's current rules no longer permit reading; no block
    assert closed.sha256 not in context(root, "fall").blocked_originals()
    assert review.extracted_text(closed.sha256) is None
    assert review.chunks_for(closed.sha256, quote="Geheime Steuer") == []
    with pytest.raises(ReviewError):
        review.original(closed.retrieval_id)
    assert review._evidence(closed.retrieval_id, "Geheime Steuer", None)["status"] == "original_unavailable"
    assert "Offene Steuer" in review.extracted_text(visible.sha256) and review.original(visible.retrieval_id)


def test_the_review_interface_applies_the_strictest_copy_of_a_partition(root, data, monkeypatch):
    first, second = stored_twice(root)
    # the index record names both captures; it is decided as a whole, as in the search
    added = documents_service.process(context(root, "fall"), second.retrieval_id, authority=EVERYTHING,
                                      extraction=documents_service.ExtractionConfig(),
                                      chunking=documents_service.ChunkConfig())
    assert added.status == "capture_added"
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert review.original(first.retrieval_id) and review.extracted_text(first.sha256)
    refuse(monkeypatch, second.retrieval_id)
    for retrieval in (first, second):
        with pytest.raises(ReviewError):
            review.original(retrieval.retrieval_id)
    assert review.extracted_text(first.sha256) is None and review.chunks_for(first.sha256, quote="Dasselbe") == []


# 4. the stored original, asked for directly at the knowledge store

@pytest.mark.parametrize("refused", ["own", "public"])
def test_read_original_decides_by_the_partition_that_was_asked_for(root, data, monkeypatch, refused):
    own, public = same_bytes_in_both_partitions(root)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    assert knowledge.read_original(own.retrieval_id)[1] == knowledge.read_original(public.retrieval_id)[1]
    closed, still_open = (own, public) if refused == "own" else (public, own)
    refuse(monkeypatch, closed.retrieval_id)
    with pytest.raises(StoreError) as denied:  # a permitted copy elsewhere releases nothing
        knowledge.read_original(closed.retrieval_id)
    assert denied.value.code == "restricted"
    retrieval, content = knowledge.read_original(still_open.retrieval_id)
    assert retrieval.retrieval_id == still_open.retrieval_id and content


def test_read_original_needs_every_copy_of_the_partition_asked_for(root, data, monkeypatch):
    first, second = stored_twice(root)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    assert knowledge.read_original(first.retrieval_id)[1]
    refuse(monkeypatch, second.retrieval_id)
    for retrieval in (first, second):
        with pytest.raises(StoreError):
            knowledge.read_original(retrieval.retrieval_id)


# -- final review: every stored copy in search and review, blocks fail closed, changes during a search ----------

import os  # noqa: E402
import threading  # noqa: E402

from open_intelligence.data import blocks as blocks_module  # noqa: E402
from open_intelligence.documents.index import DocumentIndex  # noqa: E402


def test_search_withholds_an_original_whose_copy_outside_the_index_forbids(root, data, monkeypatch):
    """Two copies of the same bytes in the workspace, only the first indexed: when the second no longer permits,
    the strictest copy decides (ADR-036), in the search as in the library, not only the indexed captures."""
    first, second = stored_twice(root)
    ctx = context(root, "fall")
    assert documents_service.search(ctx, "Kostendeckel", authority=EVERYTHING)["results"]
    refuse(monkeypatch, second.retrieval_id)
    knowledge = KnowledgeStore(ctx, EVERYTHING)
    with pytest.raises(StoreError):
        library.original(knowledge, first.retrieval_id)  # the library already decides over every copy
    report = documents_service.search(ctx, "Kostendeckel", authority=EVERYTHING)
    assert report["results"] == [] and report["coverage"]["withheld_results"] >= 1
    assert library.search(knowledge, "Kostendeckel").hits == {}


def test_review_withholds_an_original_whose_copy_outside_the_index_forbids(root, data, monkeypatch):
    first, second = stored_twice(root)
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert review.extracted_text(first.sha256)
    [chunk] = [c["chunk_id"] for c in review.chunks_for(first.sha256, quote="Kostendeckel")]
    refuse(monkeypatch, second.retrieval_id)
    assert review.extracted_text(first.sha256) is None
    assert review.chunks_for(first.sha256, quote="Kostendeckel") == []
    assert "withheld" in review.chunk(chunk)


def test_a_forbidding_copy_in_another_partition_withholds_nothing_here(root, data, monkeypatch):
    """Partitions are decided separately (ADR-059): a public copy of the same bytes that forbids does not
    withhold the workspace's own permitted copy."""
    first, _ = stored_twice(root)
    public = put(root, "Dasselbe Papier zum Kostendeckel, zweimal gespeichert.", "kopie.txt", workspace=None)
    assert public.sha256 == first.sha256
    refuse(monkeypatch, public.retrieval_id)
    report = documents_service.search(context(root, "fall"), "Kostendeckel", authority=EVERYTHING, own_only=True)
    assert [r["source_sha256"] for r in report["results"]] == [first.sha256]


@pytest.mark.parametrize("make", ["directory", "dangling link", "link loop"])
def test_blocks_fail_closed_when_the_knowledge_database_is_not_a_regular_file(root, data, make):
    ctx = context(root, "fall")
    path = ctx.directory / "wissen.sqlite3"
    path.unlink(missing_ok=True)
    if make == "directory":
        path.mkdir()
    elif make == "dangling link":
        path.symlink_to(ctx.directory / "nicht-vorhanden.sqlite3")
    else:
        path.symlink_to(path)
    with pytest.raises(StoreError) as refused:
        ctx.blocked_originals()
    assert refused.value.code == "store_unavailable"
    with pytest.raises(StoreError):
        documents_service.search(ctx, "Steuer", authority=EVERYTHING)


@pytest.mark.parametrize("call", ["lstat", "stat"])
def test_blocks_fail_closed_when_the_knowledge_database_cannot_be_examined(root, data, monkeypatch, call):
    """An error while looking at the file (no permission to the directory, I/O error) is a store error too, never
    an unhandled exception and never "nothing blocked" (``os.path.exists`` and ``lexists`` would say "missing")."""
    ctx = context(root, "fall")
    KnowledgeStore(ctx, EVERYTHING).blocked_originals()  # the database exists
    if call == "lstat":
        real = os.lstat

        def lstat(path, *args, **kwargs):
            if str(path).endswith("wissen.sqlite3"):
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)
        monkeypatch.setattr(blocks_module.os, "lstat", lstat)
    else:
        real_stat = type(ctx.directory).stat

        def stat(self, *args, **kwargs):
            if self.name == "wissen.sqlite3":
                raise PermissionError(13, "Permission denied")
            return real_stat(self, *args, **kwargs)
        monkeypatch.setattr(type(ctx.directory), "stat", stat)
    with pytest.raises(StoreError) as refused:
        blocks_module.blocked_in(ctx.directory)
    assert refused.value.code == "store_unavailable"


def _paused_search(root, during):
    """Run a search that stops once its ranking is made and every hit in it authorized, run ``during``
    meanwhile, then let it finish. Returns the search report."""
    ctx = context(root, "fall")
    real, paused, go = documents_service._ranked_words, threading.Event(), threading.Event()

    def ranked(*args, **kwargs):
        hits = real(*args, **kwargs)
        paused.set()
        assert go.wait(20)
        return hits
    report = {}
    documents_service._ranked_words = ranked
    try:
        worker = threading.Thread(target=lambda: report.update(documents_service.search(
            ctx, "Kapitalertragsteuer", authority=EVERYTHING, own_only=True)))
        worker.start()
        assert paused.wait(20)
        during()
        go.set()
        worker.join(30)
    finally:
        documents_service._ranked_words = real
    assert not worker.is_alive()
    return report


def test_a_block_set_while_a_search_runs_is_not_in_its_results(root, data):
    """The search read the blocks at its start; a block committed before it returns must hold for what it
    returns (the knowledge layer promises: shown nowhere)."""
    visible, blocked = blocked_and_open(root)
    target = indexed(root, connector_original(root, name="spaeter", title="Später gesperrt",
                                              text="Die Kapitalertragsteuer wird später gesperrt."))
    report = _paused_search(root, lambda: block(root, target))
    assert target.sha256 not in {r["source_sha256"] for r in report["results"]}
    assert "später gesperrt" not in repr(report)


def test_a_permission_withdrawn_while_a_search_runs_is_not_in_its_results(root, data, monkeypatch):
    target = indexed(root, connector_original(root, name="entzogen", title="Entzogen",
                                              text="Die Kapitalertragsteuer, dann nicht mehr erlaubt."))
    assert _paused_search(root, lambda: None)["results"]  # found when nothing changes meanwhile
    report = _paused_search(root, lambda: refuse(monkeypatch, target.retrieval_id))
    assert report["results"] == []
    assert "nicht mehr erlaubt" not in repr(report)


def test_an_original_deleted_while_a_search_runs_is_not_in_its_results(root, data):
    target = indexed(root, connector_original(root, name="geloescht", title="Gelöscht",
                                              text="Die Kapitalertragsteuer eines gelöschten Originals."))
    store = context(root, "fall").originals()
    assert _paused_search(root, lambda: None)["results"]  # found when nothing changes meanwhile
    report = _paused_search(root, lambda: store.delete(target.retrieval_id, authority=EVERYTHING))
    assert report["results"] == []
    assert "gelöschten Originals" not in repr(report)


# -- second final review: stored content of the review interface, protection that changes during a search ------

import json  # noqa: E402

from open_intelligence.review.sources import CLAIMS_FORMAT  # noqa: E402

SECRET_STATEMENT = "GEHEIME-AUSSAGE-AUS-DER-ANALYSE"


def stored_analysis(root, retrieval, workspace="fall"):
    """A stored AI analysis of ``retrieval`` as ``analyze-original`` writes it (the fields the review reads)."""
    ctx = context(root, workspace)
    ctx.analyses_dir.mkdir(parents=True, exist_ok=True)
    analysis_id = "a" * 32
    (ctx.analyses_dir / f"{analysis_id}.json").write_text(json.dumps({
        "scope": ctx.scope, "model": {"model": "m"},
        "source": {"retrieval_id": retrieval.retrieval_id, "sha256": retrieval.sha256, "title": "Geheimer Titel"},
        "findings": [{"id": "f1", "type": "claim", "content": {"statement": SECRET_STATEMENT},
                      "quote": "Kapitalertragsteuer", "evidence": {"byte_start": 4, "byte_end": 23,
                                                                   "quote": "Kapitalertragsteuer"}}]}))
    return analysis_id


def saved_run(tmp_path, name, data):
    runs = tmp_path / "runs"
    runs.mkdir(exist_ok=True)
    (runs / name).write_text(json.dumps(data))
    return runs


def secret_original(root):
    return indexed(root, connector_original(root, name="analyse", title="Analysiert",
                                            text="Die Kapitalertragsteuer, gespeichert analysiert."))


@pytest.mark.parametrize("change", ["block", "refuse"])
def test_stored_analyses_of_a_protected_original_show_nothing_of_it(root, data, monkeypatch, change):
    target = secret_original(root)
    analysis = stored_analysis(root, target)
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert review.analyses() and SECRET_STATEMENT in repr(review.findings(analysis))
    block(root, target) if change == "block" else refuse(monkeypatch, target.retrieval_id)
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert review.analyses() == [] and review.overview()["analyses"] == 0
    shown = repr(review.findings(analysis))
    assert SECRET_STATEMENT not in shown and "Kapitalertragsteuer" not in shown and "Geheimer Titel" not in shown


@pytest.mark.parametrize("change", ["block", "refuse"])
def test_saved_claims_of_a_protected_original_show_nothing_of_it(root, data, tmp_path, monkeypatch, change):
    target = secret_original(root)
    runs = saved_run(tmp_path, "aussagen.json", {"format": CLAIMS_FORMAT, "claims": [
        {"id": "c1", "statement": SECRET_STATEMENT, "quote": "Kapitalertragsteuer", "retrieval_id": target.retrieval_id}]})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    assert SECRET_STATEMENT in repr(review.run("aussagen.json"))
    block(root, target) if change == "block" else refuse(monkeypatch, target.retrieval_id)
    shown = repr(review.run("aussagen.json"))
    assert SECRET_STATEMENT not in shown and "Kapitalertragsteuer" not in shown


def test_saved_claims_without_a_checkable_original_are_withheld_even_with_a_demo_mark(root, data, tmp_path,
                                                                                   monkeypatch):
    target = secret_original(root)
    claims = [{"id": "c1", "statement": SECRET_STATEMENT, "quote": "irgendwas", "retrieval_id": "0" * 32}]
    runs = saved_run(tmp_path, "produktiv.json", {"format": CLAIMS_FORMAT, "claims": claims})
    saved_run(tmp_path, "demo.json", {"format": CLAIMS_FORMAT, "demo": True, "claims": claims + [
        {"id": "c2", "statement": "ECHTE-QUELLE", "quote": "Kapitalertragsteuer", "retrieval_id": target.retrieval_id}]})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    assert SECRET_STATEMENT not in repr(review.run("produktiv.json"))  # not checkable: withheld
    demo = review.run("demo.json")
    assert SECRET_STATEMENT not in repr(demo) and demo["withheld"] == 1  # a mark in the file is no permission
    assert "ECHTE-QUELLE" in repr(demo)  # what names a stored, permitted original is shown, demo or not
    refuse(monkeypatch, target.retrieval_id)
    assert "ECHTE-QUELLE" not in repr(review.run("demo.json"))  # "demo" unlocks nothing that is stored


@pytest.mark.parametrize("change", ["block", "refuse"])
def test_saved_rankings_of_a_protected_original_show_nothing_of_it(root, data, tmp_path, monkeypatch, change):
    target = secret_original(root)
    report = documents_service.search(context(root, "fall"), "Kapitalertragsteuer", authority=EVERYTHING)
    assert report["results"]
    runs = saved_run(tmp_path, "suche.json", report)
    saved_run(tmp_path, "vergleich.json", {"rankings": {"q1": {"words": [
        {"rank": 1, "chunk_id": r["chunk_id"], "sha256": r["source_sha256"], "text": r["text"]}
        for r in report["results"]]}}, "model": None})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    assert "gespeichert analysiert" in repr(review.run("suche.json"))
    block(root, target) if change == "block" else refuse(monkeypatch, target.retrieval_id)
    for name in ("suche.json", "vergleich.json"):
        shown = repr(review.run(name))
        assert "gespeichert analysiert" not in shown and target.sha256 not in shown, name


def test_saved_rankings_without_a_checkable_original_are_withheld(root, data, tmp_path):
    runs = saved_run(tmp_path, "fremd.json", {"query": "q", "results": [
        {"rank": 1, "chunk_id": "c", "source_sha256": "f" * 64, "text": "FREMDER-TEXT"}]})
    assert "FREMDER-TEXT" not in repr(ReviewData(str(root), workspace="fall", actor="jutta",
                                                 runs_dir=runs).run("fremd.json"))


def test_related_originals_follow_the_current_source_rules(root, data, monkeypatch):
    first = connector_original(root, name="verwandt", title="Text", text="Erste Fassung des Eintrags.")
    second = connector_original(root, name="verwandt", title="PDF", text="Zweite Fassung des Eintrags.")
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert [r["retrieval_id"] for r in review.related(first)] == [second.retrieval_id]
    refuse(monkeypatch, second.retrieval_id)
    assert review.related(first) == []


def test_a_block_during_a_hybrid_search_leaves_no_trace_in_ranks_and_counts(root, data):
    """Ranks, scores, counts and diagnostics of what a search returns are computed without an original that was
    blocked while it ran: the search runs again (``SEARCH_ATTEMPTS``)."""
    target = indexed(root, connector_original(root, name="zuerst", title="Bester Treffer",
                                              text="Kapitalertragsteuer Kapitalertragsteuer Kapitalertragsteuer."))
    indexed(root, connector_original(root, name="danach", title="Zweiter",
                                     text="Die Kapitalertragsteuer wird erstattet."))
    ctx = context(root, "fall")
    encoder = FakeEncoder()
    documents_service.embed(ctx, authority=EVERYTHING, encoder=encoder)
    real, calls = documents_service._ranked_words, []

    def ranked(*args, **kwargs):
        hits = real(*args, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            block(root, target)
        return hits
    documents_service._ranked_words = ranked
    try:
        report = documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING, mode="hybrid",
                                          encoder=encoder, diagnostics=True, own_only=True)
    finally:
        documents_service._ranked_words = real
    assert len(calls) == 2  # searched again
    assert target.sha256 not in repr(report)
    [result] = report["results"]
    assert result["scores"]["bm25_rank"] == 1
    assert [c["rank"] for c in report["diagnostics"]["candidates"]["bm25"]] == [1]
    assert report["coverage"]["withheld_results"] == 0 and report["coverage"]["indexed_documents"] == 1


def test_a_search_whose_protection_keeps_changing_stops_with_a_store_error(root, data, monkeypatch):
    targets = [indexed(root, connector_original(root, name=f"wechsel{i}", title=f"W{i}",
                                                text=f"Die Kapitalertragsteuer Nummer {i}.")) for i in range(3)]
    real, calls = documents_service._ranked_words, []

    def ranked(*args, **kwargs):
        hits = real(*args, **kwargs)
        block(root, targets[len(calls)])
        calls.append(1)
        return hits
    monkeypatch.setattr(documents_service, "_ranked_words", ranked)
    with pytest.raises(StoreError) as stopped:
        documents_service.search(context(root, "fall"), "Kapitalertragsteuer", authority=EVERYTHING, own_only=True)
    assert stopped.value.code == "changed" and "Kapitalertragsteuer" not in str(stopped.value)


def test_the_review_reports_a_search_stopped_for_changing_protection(root, data, monkeypatch):
    target = indexed(root, connector_original(root, name="wechsel", title="W", text="Die Kapitalertragsteuer hier."))
    monkeypatch.setattr(documents_service, "SEARCH_ATTEMPTS", 1)
    real = documents_service._ranked_words

    def ranked(*args, **kwargs):
        hits = real(*args, **kwargs)
        block(root, target)
        return hits
    monkeypatch.setattr(documents_service, "_ranked_words", ranked)
    with pytest.raises(ReviewError, match="changed"):
        ReviewData(str(root), workspace="fall", actor="jutta").search("Kapitalertragsteuer")


# -- third final review: origin partition of saved results, "demo" unlocks nothing, overview, last check ----------

SHARED_BYTES = "Die Kapitalertragsteuer, privat und öffentlich mit denselben Bytes gespeichert."


def private_and_public_copy(root):
    """The same bytes stored (and indexed) in the workspace and in the public area: two partitions."""
    private = indexed(root, connector_original(root, name="geteilt", title="Privat", text=SHARED_BYTES))
    public = put(root, SHARED_BYTES, "geteilt.txt", workspace=None)
    assert public.sha256 == private.sha256 and public.retrieval_id != private.retrieval_id
    return private, public


def saved_search(tmp_path, root, name="suche.json"):
    report = documents_service.search(context(root, "fall"), "Kapitalertragsteuer", authority=EVERYTHING,
                                      own_only=True)
    assert report["results"] and all(r["index_scope"].startswith("private:") for r in report["results"])
    return saved_run(tmp_path, name, report), report


def test_a_permitted_public_copy_never_releases_a_saved_result_of_a_private_copy(root, data, tmp_path, monkeypatch):
    private, public = private_and_public_copy(root)
    runs, report = saved_search(tmp_path, root)
    saved_run(tmp_path, "vergleich.json", {"rankings": {"q": {"words": [
        {"rank": 1, "chunk_id": r["chunk_id"], "sha256": r["source_sha256"],
         "retrieval_id": r["sources"][0]["retrieval_id"], "text": r["text"]} for r in report["results"]]}}})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    shown = review.run("suche.json")
    [entry] = shown["queries"]["Kapitalertragsteuer"]["words"]
    assert entry["index_scope"] == report["results"][0]["index_scope"] and entry["sources"]  # origin kept
    refuse(monkeypatch, private.retrieval_id)  # the public copy still permits everything
    for name in ("suche.json", "vergleich.json"):
        assert "privat und öffentlich" not in repr(review.run(name)), name


def test_saved_results_that_cannot_be_traced_to_a_partition_are_withheld(root, data, tmp_path):
    target = secret_original(root)
    runs = saved_run(tmp_path, "alt.json", {"rankings": {"q": {"words": [
        {"rank": 1, "chunk_id": "c", "sha256": target.sha256, "text": "ALTDATEN-OHNE-HERKUNFT"}]}}})
    saved_run(tmp_path, "alt-suche.json", {"query": "q", "results": [
        {"rank": 1, "chunk_id": "c", "source_sha256": target.sha256, "text": "ALTDATEN-OHNE-HERKUNFT"}]})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    for name in ("alt.json", "alt-suche.json"):
        assert "ALTDATEN-OHNE-HERKUNFT" not in repr(review.run(name)), name


def test_saved_results_of_a_deleted_original_are_withheld(root, data, tmp_path):
    target = secret_original(root)
    runs, _ = saved_search(tmp_path, root)
    context(root, "fall").originals().delete(target.retrieval_id, authority=EVERYTHING)
    shown = repr(ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs).run("suche.json"))
    assert "gespeichert analysiert" not in shown


def test_a_demo_mark_in_a_productive_file_unlocks_nothing(root, data, tmp_path):
    target = secret_original(root)
    runs = saved_run(tmp_path, "markiert.json", {"format": CLAIMS_FORMAT, "demo": True, "claims": [
        {"id": "c1", "statement": SECRET_STATEMENT, "quote": "x", "retrieval_id": "0" * 32}]})
    saved_run(tmp_path, "markiert-suche.json", {"demo": True, "query": "q", "results": [
        {"rank": 1, "chunk_id": "c", "source_sha256": "f" * 64, "index_scope": "public", "text": "FREMDER-TEXT",
         "sources": [{"retrieval_id": "0" * 32}]}]})
    review = ReviewData(str(root), workspace="fall", actor="jutta", runs_dir=runs)
    assert SECRET_STATEMENT not in repr(review.run("markiert.json"))
    assert "FREMDER-TEXT" not in repr(review.run("markiert-suche.json"))
    assert target  # the workspace has stored originals; none of them is named


def test_findings_check_the_scope_of_the_analysis_like_the_list(root, data):
    target = secret_original(root)
    analysis = stored_analysis(root, target)
    path = context(root, "fall").analyses_dir / f"{analysis}.json"
    record = json.loads(path.read_text())
    record["scope"] = context(root, "anderer").scope  # an analysis of another scope, copied here
    path.write_text(json.dumps(record))
    review = ReviewData(str(root), workspace="fall", actor="jutta")
    assert review.analyses() == []
    assert SECRET_STATEMENT not in repr(review.findings(analysis))


def test_the_overview_counts_only_documents_that_may_be_shown_now(root, data, monkeypatch):
    shown = indexed(root, connector_original(root, name="zaehlen1", title="A", text="Erstes zählbares Dokument."))
    withdrawn = indexed(root, connector_original(root, name="zaehlen2", title="B", text="Zweites zählbares Dokument."))
    before = ReviewData(str(root), workspace="fall", actor="jutta").overview()
    refuse(monkeypatch, withdrawn.retrieval_id)
    after = ReviewData(str(root), workspace="fall", actor="jutta").overview()
    assert after["documents"] == before["documents"] - 1 and after["chunks"] < before["chunks"]
    assert shown


def test_a_block_after_ranking_while_the_report_is_assembled_is_still_caught(root, data):
    """The last check runs immediately before the report is returned: a block that lands while coverage and
    diagnostics are computed (after ranking) still makes the search run again."""
    target = indexed(root, connector_original(root, name="spaet", title="Spät",
                                              text="Die Kapitalertragsteuer, spät gesperrt."))
    ctx = context(root, "fall")
    real_ranked, real_documents = documents_service._ranked_words, DocumentIndex.documents
    state = {"ranked": 0, "blocked": False}

    def ranked(*args, **kwargs):
        hits = real_ranked(*args, **kwargs)
        state["ranked"] += 1  # only now: the ranking itself may read the documents too
        return hits

    def documents(self, *args, **kwargs):
        if state["ranked"] and not state["blocked"]:  # the coverage count, after the ranking
            state["blocked"] = True
            block(root, target)
        return real_documents(self, *args, **kwargs)
    documents_service._ranked_words, DocumentIndex.documents = ranked, documents
    try:
        report = documents_service.search(ctx, "Kapitalertragsteuer", authority=EVERYTHING, own_only=True,
                                          diagnostics=True)
    finally:
        documents_service._ranked_words, DocumentIndex.documents = real_ranked, real_documents
    assert state["blocked"] and state["ranked"] == 2
    assert target.sha256 not in repr(report)

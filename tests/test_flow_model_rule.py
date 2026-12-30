"""The draft of a flowing text to a model (ADR-082): the subject and the decision.

A flowing text that is a draft may go to a model with the wording of its locked quotes; it goes into no output.
Every claim the text ever used (cited in any version, offered to the writer, repeated word for word) must be
usable now, and every original behind those claims must permit the request for the class of the endpoint. The
network is replaced below the guard (``flow_model_helpers``); the conditions carry the names of the design
(P1, P2, M1 to M16 and M18; M17 was taken out by the owner's decision of 22.12.2026)."""

import hashlib
import sqlite3

import pytest

from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import import_original
from open_intelligence.ai.model import ModelError, ModelGuard, guarded
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.protection import Facts, Output
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge import flowroles, subjects
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore

from flow_model_helpers import HOSTED, KEY, WITH_CONSENT, Net, answer, hosted, local, register, rows
from test_flowtext import ACTOR, AUTH, PURPOSE, Q1, Q2, Q3, Q4, body, flow, ordinary, release, run, s  # noqa: F401

OPEN = "Ein offenes Papier nennt eine Quote von vierzig Prozent für alle Gremien"
PLAIN = "# Kostendeckel\n\nEin eigener Satz der Autorin ohne Zitat.\n"


@pytest.fixture
def net(s, monkeypatch):
    """The store of ``test_flowtext`` with a registered local runtime, the network replaced below the guard, and
    one more original that permits external processing with a verbatim claim on it (``open``)."""
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    register(s["root"])
    free = import_original(s["ctx"], AUTH, content=f"Offen. {OPEN}. Ende.".encode(), name="offen.txt",
                           public_url="https://www.bundestag.de/offen", allow_external=True).retrieval
    s["free"] = free
    s["open"] = s["k"].add_verbatim_claim(sha256=free.sha256, quote=OPEN, actor=ACTOR)["claim"]
    return Net([answer("Der Entwurf.")]).install(monkeypatch.setattr)


def cites(s, *names: str, extra: str = "") -> str:
    """A flowing body that cites these claims, each in a sentence of its own."""
    return "# Kostendeckel\n\n" + "\n\n".join(f"Satz {n} sagt etwas [[A{s[name]}]]." for n, name in
                                               enumerate(names, 1)) + f"\n{extra}"


def ask(s, slug: str = "text", *, config=None, authority=AUTH, offered=(), instruction: str = "", between=None,
        material: bool = True):
    """One request with the draft through the guard, made as a role makes it: (reply, proof of the run, facts)."""
    ctx, articles = s["ctx"], s["articles"]
    since = output.begin(ctx)
    subject = articles.model_subject(slug, offered=offered)
    made = subject.material(instruction=instruction) if material else {
        "form": None, "title": "", "body": "", "passages": [], "quotes": {}, "instruction": ""}
    if between:
        between()
    guard = ModelGuard(ctx, authority, subject, since=since, env={})
    reply = guarded(config or local(), guard).complete(flowroles._messages("checker", made))
    return reply, guard.finish(), subject


def refused(s, net, *args, **kwargs) -> str:
    before = len(net.posted)
    with pytest.raises(ModelError) as caught:
        ask(s, *args, **kwargs)
    assert caught.value.kind == "config" and str(caught.value).startswith("not sent:"), caught.value
    assert len(net.posted) == before, "a refused request was written"
    for wording in (Q1, Q2, Q3, Q4, OPEN, KEY):
        assert wording not in str(caught.value)
    return str(caught.value)


def text_version_of(s, claim: int) -> int:
    return next(e["text_version"] for e in s["k"].evidence(claim) if e["kind"] == "quote")


# -- the rule: red before, green after -------------------------------------------------------------------------

def test_a_draft_and_the_wording_of_its_quotes_reach_a_registered_local_model(s, net):
    articles = flow(s)
    reply, proof, _ = ask(s, instruction="Bitte prüfen.")
    assert reply.text == "Der Entwurf."
    sent = net.sent()
    assert sent["user"]["body"] == body(s) and sent["user"]["title"] == "Kostendeckel"
    assert Q1 in sent["user"]["quotes"][f"A{s['q1']}"] and Q2 in sent["user"]["quotes"][f"A{s['q2']}"]
    assert sent["user"]["instruction"] == "Bitte prüfen." and Q3 not in sent["raw"] and Q4 not in sent["raw"]
    version = articles.version("text")
    request, = proof["requests"]
    assert request["subject"] == {"kind": "article_version", "version_sha256": version["sha256"],
                                  "reference": f"{articles.article('text')['uid']}/1/model"}
    assert proof["external"] is False and proof["originals"] == [s["letter"].sha256]
    assert request["endpoint"]["class"] == "local"


def test_a_draft_in_review_goes_too_and_the_material_is_made_once(s, net):
    articles = flow(s)
    articles.set_status("text", "in_review", actor=ACTOR)
    ask(s)
    subject = articles.model_subject("text")
    subject.material()
    with pytest.raises(KnowledgeError, match="made already"):
        subject.material()


# -- P1, P2: no output, and the flag belongs to this subject alone ---------------------------------------------

FILES = [("a.md", "0" * 64, 1)]


@pytest.mark.parametrize("way", [Output.INTERNAL, Output.THIRD_PARTY])
def test_p2_a_draft_resolved_for_a_model_is_no_output(s, net, way):
    articles = flow(s)
    subject = articles.model_subject("text")
    subject.material()
    with pytest.raises(StoreError, match="resolved for a request to a model"):
        protection.decide_output(s["ctx"], AUTH, subject, way, "Ansicht", files=FILES, target=None, operation="op")
    with pytest.raises(StoreError, match="resolved for a request to a model"):
        output.respond(s["ctx"], AUTH, subject, way, "Ansicht", b"x", since=output.begin(s["ctx"]))


def endpoint():
    return protection.ModelEndpoint("http://127.0.0.1:11434/v1", ("127.0.0.1",))


def test_p1_the_flag_on_another_kind_or_with_working_is_refused(s, net, monkeypatch):
    articles = flow(s)
    ctx = s["ctx"]
    claims = s["k"].output_subject([s["q1"]])
    real = subjects.ClaimsSubject.facts
    assert protection.examine_model_request(ctx, AUTH, claims, endpoint(), env={}) == "local"
    for flag in (True, "ja", 1, None):
        monkeypatch.setattr(subjects.ClaimsSubject, "facts", lambda self, c, a, flag=flag: Facts(
            **{**real(self, c, a).__dict__, "model_only": flag}))
        with pytest.raises(StoreError, match="not those of a draft resolved for a model"):
            protection.examine_model_request(ctx, AUTH, claims, endpoint(), env={})
        with pytest.raises(StoreError, match="not those of a draft resolved for a model"):
            protection.decide_output(ctx, AUTH, claims, Output.INTERNAL, "Ansicht", files=FILES, target=None,
                                     operation="op")
    subject = articles.model_subject("text")
    subject.material()
    assert protection.examine_model_request(ctx, AUTH, subject, endpoint(), env={}) == "local"
    model_facts = subjects.ArticleVersionSubject._model_facts
    monkeypatch.setattr(subjects.ArticleVersionSubject, "_model_facts", lambda self, c, a: Facts(
        **{**model_facts(self, c, a).__dict__, "working": True}))
    with pytest.raises(StoreError, match="not those of a draft resolved for a model"):
        protection.examine_model_request(ctx, AUTH, subject, endpoint(), env={})


def test_the_facts_of_a_draft_say_model_only_and_never_working(s, net):
    flow(s)
    _, _, subject = ask(s)
    facts = subject.facts(s["ctx"], AUTH)
    assert facts.model_only is True and facts.working is False and facts.complete is True
    assert Facts(s["ctx"].scope, "x", (), True).model_only is False


# -- the working subject and the purpose subject behave as before; M1 ------------------------------------------

def test_the_working_and_the_purpose_subject_go_to_no_model_as_before(s, net):
    articles = flow(s)
    for purpose, why in ((None, "internal working output"), (PURPOSE, "cannot be exported or previewed yet")):
        subject = articles.output_subject("text", purpose=purpose)
        subject.shown()
        assert subject.facts(s["ctx"], AUTH).model_only is False
        guard = ModelGuard(s["ctx"], AUTH, subject, since=output.begin(s["ctx"]), env={})
        with pytest.raises(ModelError, match=why):
            guarded(local(), guard).complete([{"role": "user", "content": "x"}])
        with pytest.raises(protection.StoreError, match="only a draft resolved for a model"):
            subject.material()
    assert net.posted == []
    assert articles.output_subject("text").reference.endswith("/1/working")
    assert articles.output_subject("text", purpose=PURPOSE).reference.endswith("/1")


def test_m1_a_draft_for_a_model_has_no_purpose_and_offers_claims_by_number(s, net):
    articles = flow(s)
    token = subjects._TOKEN
    for make in (lambda: subjects.ArticleVersionSubject(token, articles, "text", None, PURPOSE, for_model=True),
                 lambda: subjects.ArticleVersionSubject(token, articles, "text", None, None, for_model=1),
                 lambda: subjects.ArticleVersionSubject(token, articles, "text", None, None, offered=(s["q3"],)),
                 lambda: subjects.ArticleVersionSubject(object(), articles, "text", None, None, for_model=True),
                 lambda: articles.model_subject("text", offered=["A3"]),
                 lambda: articles.model_subject("text", offered=[True])):
        with pytest.raises(StoreError):
            make()
    with pytest.raises(KnowledgeError, match="no article"):
        articles.model_subject("fehlt")


# -- M2, M3: only the draft of a flowing text -------------------------------------------------------------------

def test_m2_an_ordinary_article_goes_to_no_model(s, net):
    ordinary(s)
    assert "only the draft of a flowing text" in refused(s, net, "artikel")


@pytest.mark.parametrize("state", ["released", "withdrawn", "a later version"])
def test_m3_a_version_that_is_no_draft_goes_to_no_model(s, net, state):
    articles = flow(s, text=cites(s, "q1"))

    def later():
        articles.save("text", cites(s, "q1", extra="\nEin weiterer Satz.\n"), actor=ACTOR)
    if state == "released":
        release(articles)
    elif state == "withdrawn":
        articles.set_status("text", "withdrawn", actor=ACTOR, note="zurück")
    assert "is no draft now" in refused(s, net, between=later if state == "a later version" else None)


# -- M4: what is sent was prepared --------------------------------------------------------------------------------

def test_m4_without_the_material_nothing_is_sent(s, net):
    s["articles"].create("text", title="Kostendeckel", actor=ACTOR, flow="bericht", body=PLAIN)
    assert "was not prepared for a request to a model" in refused(s, net, material=False)
    ask(s)


# -- M5, M6: nothing hidden is masked and sent; the stored body holds the rules ----------------------------------

def block_quote_only(s, claim: int) -> None:
    """The quote of a claim blocked on its own and the claim's text released by a person: the claim is shown, the
    wording of its quote is hidden."""
    k = s["k"]
    evidence = next(e["id"] for e in k.evidence(claim) if e["kind"] == "quote")
    k.block("evidence", evidence, reason="legal_requirement", actor=ACTOR)
    k.release_text(claim, actor=ACTOR, note="der Text der Aussage wiederholt nichts Geschütztes")
    assert k.rests_on([claim])[claim]["hidden"] is None


def test_m5_a_passage_that_repeats_wording_blocked_later_stops_the_draft(s, net):
    flow(s, text=f"# Kostendeckel\n\nDas Papier schreibt: {Q3}.\n")
    ask(s)
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    assert "holds hidden wording" in refused(s, net)


def test_m5_alone_a_hidden_quote_whose_claim_is_shown_stops_the_draft(s, net):
    flow(s, text=f"# Kostendeckel\n\nDas Papier schreibt: {Q3}.\n")
    block_quote_only(s, s["q3"])
    said = refused(s, net)
    assert "holds hidden wording" in said and "may not be shown" not in said


def test_m5_a_hidden_title_stops_the_draft(s, net):
    flow(s, text=f"# {Q3}\n\nEin eigener Satz.\n")
    block_quote_only(s, s["q3"])
    assert "holds hidden wording" in refused(s, net)


def test_m6_a_source_mark_planted_in_the_stored_body_stops_the_draft(s, net, monkeypatch):
    articles = flow(s, text=PLAIN)
    monkeypatch.setattr(articles_module, "flow_problems", lambda text: [])
    articles.save("text", PLAIN + "\nEin Satz mit Quellenmarke [[S1]].\n", actor=ACTOR)
    monkeypatch.undo()
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    net.install(monkeypatch.setattr)
    assert "breaks the rules of a flowing text" in refused(s, net)


# -- M7, M8: what is sent as a quote is a locked quote now, in the state it was read in ---------------------------

def test_m7_an_offered_paraphrase_is_no_locked_quote(s, net):
    flow(s, text=PLAIN)
    assert f"claim A{s['para']} is no verbatim claim" in refused(s, net, offered=[s["para"]])
    ask(s, offered=[s["q1"]])


def test_m7_a_quote_that_no_longer_stands_stops_the_draft(s, net, monkeypatch):
    flow(s, text=cites(s, "q1", "q2"))
    real = KnowledgeStore._verify_quote
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: (
        ("changed", "the quote no longer stands at the recorded place") if row["quote"] == Q2 else real(self, row)))
    assert f"claim A{s['q2']} is not verbatim" in refused(s, net)
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: (_ for _ in ()).throw(OSError("disk")))
    assert "cannot be verified now" in refused(s, net)


def test_m7_a_quote_whose_wording_is_hidden_as_another_claims_is_not_sent(s, net):
    """The same sentence quoted from a second, permitted original: its claim is usable, but its wording is the
    wording of a quote that is hidden here, so it is handed to no model."""
    k = s["k"]
    copy = import_original(s["ctx"], AUTH, content=f"Kopie. {Q3}. Ende der Kopie.".encode(), name="kopie.txt",
                           public_url="https://www.bundestag.de/kopie").retrieval
    s["q3b"] = k.add_verbatim_claim(sha256=copy.sha256, quote=Q3, actor=ACTOR)["claim"]
    flow(s, text=cites(s, "q3b"))
    ask(s)
    k.block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    assert f"claim A{s['q3b']} may not be sent" in refused(s, net)


def test_m8_evidence_changed_between_the_material_and_the_request(s, net):
    flow(s, text=cites(s, "q1"))

    def context():      # evidence that gives context: the one supporting quote stays, the evidence state is new
        s["k"].add_quote(s["q1"], sha256=s["paper"].sha256, quote=Q3, actor=ACTOR, direction="context")
    said = refused(s, net, between=context)
    assert f"the evidence of claim A{s['q1']} changed" in said and "locked quotes" not in said
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["letter"].sha256, s["paper"].sha256}     # what gives context counts too


def test_m8_an_offered_claim_is_bound_as_a_cited_one(s, net):
    flow(s, text=PLAIN)

    def context():
        s["k"].add_quote(s["q3"], sha256=s["letter"].sha256, quote=Q1, actor=ACTOR, direction="context")
    assert f"the evidence of claim A{s['q3']} changed" in refused(s, net, offered=[s["q3"]], between=context)


# -- M9, M10: every claim the text ever used is usable now --------------------------------------------------------

def removed(s, name: str = "q3", slug: str = "text") -> Articles:
    """A flowing text whose version 1 cited the claim and whose version 2 no longer does (the X3 case)."""
    articles = flow(s, slug=slug, text=cites(s, "q1", name))
    articles.save(slug, cites(s, "q1"), actor=ACTOR)
    assert articles.cited_ever(slug) == {s["q1"], s[name]}
    assert {c for p in articles.passages(slug) for c in p["claims"]} == {s["q1"]}
    return articles


def test_m9_a_removed_quote_whose_claim_is_blocked_stops_the_draft(s, net):
    removed(s)
    ask(s)
    s["k"].block("claim", s["q3"], reason="privacy", actor=ACTOR)
    assert f"claim A{s['q3']}, which this text uses or used, may not be shown" in refused(s, net)


def test_m9_a_removed_quote_whose_claim_is_deleted_stops_the_draft(s, net):
    removed(s)
    s["k"].block("claim", s["q3"], reason="privacy", actor=ACTOR, delete=True)
    assert f"claim A{s['q3']}, which this text uses or used, may not be shown" in refused(s, net)


def test_m9_a_claim_that_does_not_exist_leaves_the_facts_incomplete(s, net, monkeypatch):
    flow(s, text=PLAIN)
    with pytest.raises(KnowledgeError, match="no claim 4711"):
        ask(s, offered=[4711])                                  # the material is not made for it
    removed(s, slug="zwei")
    real = KnowledgeStore.rests_on

    def gone(self, claims):
        return {claim: {**state, "uid": None} if claim == s["q3"] else state
                for claim, state in real(self, claims).items()}
    assert "not completely known" in refused(
        s, net, "zwei", between=lambda: monkeypatch.setattr(KnowledgeStore, "rests_on", gone))
    assert net.posted == []


@pytest.mark.parametrize("basis, said", [
    ({"state": "ended", "protection": "standard", "bases": []}, "a share claim A{q3} rests on may not be used"),
    ({"state": "affected", "protection": None, "bases": []}, "a share claim A{q3} rests on may not be used"),
    ({"state": "ok", "protection": None, "bases": []}, "no known protection level"),
    (KnowledgeError("the basis cannot be read"), "not completely known"),
])
def test_m10_the_basis_of_every_used_claim_holds(s, net, monkeypatch, basis, said):
    removed(s)
    real = KnowledgeStore._basis_now

    def now(self, claim, read=None):
        if claim != s["q3"]:
            return real(self, claim, read)
        if isinstance(basis, Exception):
            raise basis
        return basis
    monkeypatch.setattr(KnowledgeStore, "_basis_now", now)
    assert said.format(q3=s["q3"]) in refused(s, net)


def test_m10_the_level_inherited_through_a_used_claim_counts(s, net, monkeypatch):
    """A claim the text no longer cites rested on a share of a workspace without external AI: that level stays."""
    second = "Ein zweites offenes Papier nennt eine Frist von neun Wochen für den Bericht"
    free = import_original(s["ctx"], AUTH, content=f"Offen zwei. {second}. Ende.".encode(), name="offen2.txt",
                           public_url="https://www.bundestag.de/offen2", allow_external=True).retrieval
    s["open2"] = s["k"].add_verbatim_claim(sha256=free.sha256, quote=second, actor=ACTOR)["claim"]
    articles = flow(s, text=cites(s, "open", "open2"))
    articles.save("text", cites(s, "open"), actor=ACTOR)
    net.addresses = ("203.0.113.5",)
    _, proof, _ = ask(s, config=hosted(), authority=WITH_CONSENT)
    assert set(proof["originals"]) == {s["free"].sha256, free.sha256}
    real = KnowledgeStore._basis_now
    monkeypatch.setattr(KnowledgeStore, "_basis_now", lambda self, claim, read=None: (
        {"state": "released", "protection": "keine_externe_ki", "bases": []} if claim == s["open2"]
        else real(self, claim, read)))
    assert "keine_externe_ki" in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    net.addresses = ("127.0.0.1",)
    ask(s)                                                                   # a local model may still be asked


# -- M11, M12: every original behind the used claims permits the request ------------------------------------------

def test_m11_the_originals_of_active_evidence_are_named_whatever_else_is_found(s, net, monkeypatch):
    flow(s, text=cites(s, "q1", "q3"))
    monkeypatch.setattr(KnowledgeStore, "sources_ever", lambda self, claims: {int(c): [] for c in claims})
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["letter"].sha256, s["paper"].sha256}


def test_m9_a_removed_quote_whose_original_is_blocked_stops_the_draft(s, net):
    """The claim of the removed quote is hidden with its blocked text version: M9 refuses (M12 alone is
    ``test_m12_alone_…`` below)."""
    removed(s)
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["letter"].sha256, s["paper"].sha256}
    s["k"].block("text_version", text_version_of(s, s["q3"]), reason="legal_requirement", actor=ACTOR)
    assert f"claim A{s['q3']}, which this text uses or used, may not be shown" in refused(s, net)


def test_m9_a_removed_quote_whose_original_is_deleted_stops_the_draft(s, net):
    removed(s)
    assert delete_original(s["ctx"], AUTH, s["paper"].retrieval_id, actor=ACTOR).complete
    assert f"claim A{s['q3']}, which this text uses or used, may not be shown" in refused(s, net)


def test_m11_what_the_material_was_made_from_stays_checked(s, net, monkeypatch):
    """The originals bound when the material was made are named, also if the store names none later."""
    articles = flow(s, text=cites(s, "q1", "q3"))
    subject = articles.model_subject("text")
    subject.material()
    real = KnowledgeStore.rests_on
    monkeypatch.setattr(KnowledgeStore, "rests_on", lambda self, claims: {
        claim: {**state, "originals": []} for claim, state in real(self, claims).items()})
    monkeypatch.setattr(KnowledgeStore, "sources_ever", lambda self, claims: {int(c): [] for c in claims})
    facts = subject.facts(s["ctx"], AUTH)
    assert set(facts.originals) == {s["letter"].sha256, s["paper"].sha256} and facts.obstacles == ()


def test_m11_the_originals_the_claims_rest_on_now_are_named(s, net, monkeypatch):
    """Also if nothing was bound for them and the evidence ever recorded names none."""
    articles = flow(s, text=cites(s, "q1", "q3"))
    subject = articles.model_subject("text")
    subject.material()
    subject._bound = {claim: (state, ()) for claim, (state, _) in subject._bound.items()}
    monkeypatch.setattr(KnowledgeStore, "sources_ever", lambda self, claims: {int(c): [] for c in claims})
    facts = subject.facts(s["ctx"], AUTH)
    assert set(facts.originals) == {s["letter"].sha256, s["paper"].sha256} and facts.obstacles == ()


def test_m5_a_title_that_repeats_hidden_wording_stops_the_draft(s, net, monkeypatch):
    flow(s, text=cites(s, "q1"))
    monkeypatch.setattr(Articles, "title_hidden", lambda self, title, texts=None: True)
    assert "holds hidden wording" in refused(s, net)


def test_m14_a_title_that_repeats_a_quote_binds_the_draft_to_its_source(s, net, monkeypatch):
    """The title as stored is read for repeated wording like the body (here: a title the body does not hold)."""
    articles = flow(s, text=cites(s, "q1"))
    subject = articles.model_subject("text")
    subject.material()
    real = Articles._raw_version
    monkeypatch.setattr(Articles, "_raw_version", lambda self, slug, number=None: {
        **real(self, slug, number), "title": f"Das Papier: {Q3}"})
    facts = subject.facts(s["ctx"], AUTH)
    assert s["paper"].sha256 in facts.originals


def test_the_material_holds_no_claim_whose_wording_may_not_be_shown(s, net):
    articles = flow(s, text=cites(s, "q1"))
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    with pytest.raises(KnowledgeError, match=f"the wording of claim A{s['q3']} may not be shown now"):
        articles.model_subject("text", offered=[s["q3"]]).material()
    assert net.posted == []


def test_a_version_whose_text_was_rewritten_since_is_not_the_one_that_was_resolved(s, net, monkeypatch):
    """An erasure rewrites a body and its SHA-256 under the same number: the subject was resolved for the other."""
    flow(s, text=cites(s, "q1"))
    real = Articles._raw_version

    def rewritten():
        monkeypatch.setattr(Articles, "_raw_version", lambda self, slug, number=None: {
            **real(self, slug, number), "sha256": "0" * 64})
    assert "not completely known" in refused(s, net, between=rewritten)


def test_m12_a_removed_quote_whose_original_forbids_external_goes_local_only(s, net):
    articles = flow(s, text=cites(s, "open", "q3"))
    articles.save("text", cites(s, "open"), actor=ACTOR)
    net.addresses = ("203.0.113.5",)
    said = refused(s, net, config=hosted(), authority=WITH_CONSENT)
    assert s["paper"].sha256[:12] in said
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["free"].sha256, s["paper"].sha256} and proof["external"] is False


def test_m12_alone_withdrawn_evidence_whose_text_was_released_still_counts(s, net):
    """The original of a removed quote is gone; a person released the claim's text. The claim is shown and has no
    active evidence left, yet the text was written with that original: nothing goes to a model."""
    removed(s)
    k = s["k"]
    s["ctx"].originals().delete(s["paper"].retrieval_id, authority=AUTH)        # gone, without its cleanup
    assert k.claim(s["q3"])["text_hidden"]
    k.release_text(s["q3"], actor=ACTOR, note="eigener Text")
    state = k.rests_on([s["q3"]])[s["q3"]]
    assert state["hidden"] is None and state["originals"] == []
    assert k.sources_ever([s["q3"]]) == {s["q3"]: [s["paper"].sha256]}
    assert s["paper"].sha256[:12] in refused(s, net)


def test_m12_evidence_whose_original_cannot_be_named_leaves_the_facts_incomplete(s, net, monkeypatch):
    removed(s)
    monkeypatch.setattr(KnowledgeStore, "sources_ever",
                        lambda self, claims: {int(c): None if int(c) == s["q3"] else [] for c in claims})
    assert "not completely known" in refused(s, net)


def test_sources_ever_names_contradicting_evidence_and_says_what_it_cannot_name(s):
    k = s["k"]
    k.add_quote(s["q1"], sha256=s["paper"].sha256, quote=Q3, actor=ACTOR, direction="contradicts")
    assert k.sources_ever([s["q1"], s["q4"], 4711]) == {
        s["q1"]: sorted([s["letter"].sha256, s["paper"].sha256]), s["q4"]: [s["upload"].sha256], 4711: []}
    real = KnowledgeStore._sources
    for broken in (lambda self, db, row: [], lambda self, db, row: ["kein-hash"],
                   lambda self, db, row: (_ for _ in ()).throw(TypeError("no row"))):
        KnowledgeStore._sources = broken
        try:
            assert k.sources_ever([s["q1"]]) == {s["q1"]: None}
        finally:
            KnowledgeStore._sources = real


# -- M13: what earlier runs were given stays counted --------------------------------------------------------------

def test_m13_a_quote_offered_once_and_never_cited_stays_counted(s, net):
    articles = s["articles"]
    articles.create("text", title="Kostendeckel", actor=ACTOR, flow="bericht")
    net.replies = [answer("Ein Satz der Schreiberin ohne Zitat.")]
    made = flowroles.write_draft(articles, "text", local(), actor=ACTOR, instruction="Schreibe.",
                                 offered=[s["q3"]], env={})
    assert articles.proposal_runs("text") == [{"id": made["run"], "inputs": [s["paper"].sha256],
                                               "established": True}]
    articles.decide(made["proposals"][0], adopt=True, actor=ACTOR)
    assert articles.cited_ever("text") == set()
    _, proof, _ = ask(s)
    assert proof["originals"] == [s["paper"].sha256]                    # nothing cited, nothing offered now
    # M13 alone: the claim is shown (its text released by a person), nothing cites or offers it now, and its
    # original is gone; only the inputs of the earlier run still name it
    s["ctx"].originals().delete(s["paper"].retrieval_id, authority=AUTH)
    s["k"].release_text(s["q3"], actor=ACTOR, note="eigener Text")
    assert s["k"].rests_on([s["q3"]])[s["q3"]]["hidden"] is None
    said = refused(s, net)
    assert s["paper"].sha256[:12] in said and "may not be shown" not in said


def test_m13_a_proposal_linked_to_a_bare_run_leaves_the_facts_incomplete(s, net):
    articles = flow(s, text=PLAIN)
    ask(s)
    articles.propose("text", 2, "Ein anderer Satz.", actor=ACTOR, model_run=run(s, external=False))
    assert articles.proposal_runs("text")[0]["established"] is False
    assert "not completely known" in refused(s, net)


def test_m13_a_proposal_linked_to_a_proved_run_without_the_marker_leaves_the_facts_incomplete(s, net):
    articles, k, ctx = flow(s, text=PLAIN), s["k"], s["ctx"]
    since = output.begin(ctx)
    guard = ModelGuard(ctx, AUTH, k.output_subject([s["q1"]]), since=since, env={})
    reply = guarded(local(), guard).complete([{"role": "user", "content": "x"}])
    proof = guard.finish()
    stored = k.propose({"provider": "anthropic", "model": "m", "inputs": proof["originals"], "proof": proof["run"],
                        "result": reply.text}, [], actor=ACTOR, since=since)
    assert stored["outcome"] == "ok"
    articles.propose("text", 2, "Ein anderer Satz.", actor=ACTOR, model_run=stored["run"])
    assert articles.proposal_runs("text") == [{"id": stored["run"], "inputs": [], "established": False}]
    assert "not completely known" in refused(s, net)


@pytest.mark.parametrize("change", ['{"flow": {"format": 2}, "run_proof": {}}', '{"flow": {"format": true}, '
                                    '"run_proof": {}}', '{"flow": {"format": 1}}', '{"flow": 1, "run_proof": {}}',
                                    "[]", "kein JSON", "inputs"])
def test_m13_a_run_is_established_only_with_its_proof_its_marker_and_its_inputs(s, net, change):
    import sqlite3
    articles = flow(s, text=PLAIN)
    net.replies = [answer('{"hints": [{"position": 2, "kind": "kritik", "explanation": "Zu kurz."}]}')]
    made = flowroles.check_draft(articles, "text", local(), actor=ACTOR, env={})
    assert articles.proposal_runs("text")[0]["established"] is True
    with sqlite3.connect(s["k"].path) as db:
        if change == "inputs":
            db.execute("UPDATE model_runs SET inputs = ? WHERE id = ?", ('["kein-hash"]', made["run"]))
        else:
            db.execute("UPDATE model_runs SET configuration = ? WHERE id = ?", (change, made["run"]))
    assert articles.proposal_runs("text") == [{"id": made["run"], "inputs": [], "established": False}]
    assert "not completely known" in refused(s, net)


# -- M14: wording repeated word for word is used ------------------------------------------------------------------

def test_m14_wording_of_an_uncited_claim_in_the_body_counts_its_original(s, net):
    """The X1 case: a sentence of a stored quote typed into the text without its mark."""
    flow(s, text=f"# Kostendeckel\n\nSatz [[A{s['open']}]].\n\nDas Papier schreibt: {Q3}.\n")
    net.addresses = ("203.0.113.5",)
    assert s["paper"].sha256[:12] in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["free"].sha256, s["paper"].sha256}


def test_m14_wording_of_an_uncited_claim_in_the_instruction_counts_its_original(s, net):
    flow(s, text=cites(s, "open"))
    net.addresses = ("203.0.113.5",)
    ask(s, config=hosted(), authority=WITH_CONSENT, instruction="Schreibe über die Frist.")
    said = refused(s, net, config=hosted(), authority=WITH_CONSENT, instruction=f"Baue ein: {Q3}.")
    assert s["paper"].sha256[:12] in said
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s, instruction=f"Baue ein: {Q3}.")
    assert set(proof["originals"]) == {s["free"].sha256, s["paper"].sha256}


def test_m14_wording_of_an_uncited_claim_in_the_title_counts_its_original(s, net):
    flow(s, text=f"# {Q3}\n\nSatz [[A{s['open']}]].\n")
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {s["free"].sha256, s["paper"].sha256}


def test_m14_the_wording_of_a_sent_quote_counts_every_claim_that_holds_it(s, net):
    """The same sentence is a quote of a second original: sending it uses that original too."""
    copy = import_original(s["ctx"], AUTH, content=f"Abschrift. {OPEN}. Ende.".encode(), name="abschrift.txt",
                           public_url="https://www.bundestag.de/abschrift").retrieval
    s["k"].add_verbatim_claim(sha256=copy.sha256, quote=OPEN, actor=ACTOR)
    flow(s, text=cites(s, "open"))
    net.addresses = ("203.0.113.5",)
    assert copy.sha256[:12] in refused(s, net, config=hosted(), authority=WITH_CONSENT)


def test_m14_a_failed_look_up_of_the_marks_refuses(s, net, monkeypatch):
    flow(s, text=cites(s, "q1"))
    ask(s)
    assert "marks of the wordings are not complete" in refused(
        s, net, between=lambda: monkeypatch.setattr(articles_module, "marks_open", lambda db: True))


def test_repeated_claims_names_shown_and_hidden_claims_and_nothing_short(s):
    texts = s["articles"]._hidden_texts(record=False)
    normal = articles_module._text
    assert texts.repeated_claims(normal(f"Vorweg. {Q1}. Danach.")) == {s["q1"], s["para"]}
    assert texts.repeated_claims(normal("Der Verband fordert einen Kostendeckel")) == set()
    assert texts.repeated_claims(normal("Ein Satz, den niemand gespeichert hat, mit genug Zeichen.")) == set()
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    assert s["articles"]._hidden_texts(record=False).repeated_claims(normal(f"{Q3}")) == {s["q3"]}


# -- M15: the instruction is checked like the text ----------------------------------------------------------------

def test_m15_an_instruction_with_blocked_wording_is_refused(s, net):
    flow(s, text=PLAIN)
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    assert "the instruction repeats" in refused(s, net, instruction=f"Verwende: {Q3}.")


def test_m15_also_when_the_wording_is_blocked_between_the_material_and_the_request(s, net):
    flow(s, text=PLAIN)
    assert "the instruction repeats" in refused(
        s, net, instruction=f"Verwende: {Q3}.",
        between=lambda: s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR))


def test_m15_alone_an_instruction_that_repeats_a_hidden_quote_of_a_shown_claim(s, net):
    flow(s, text=PLAIN)
    block_quote_only(s, s["q3"])
    said = refused(s, net, instruction=f"Verwende: {Q3}.")
    assert "the instruction repeats the quote of hidden evidence" in said and "may not be shown" not in said


# -- M16: the level -------------------------------------------------------------------------------------------------

def test_m16_the_level_of_the_version_decides(s, net, monkeypatch):
    flow(s, text=cites(s, "open"))
    net.addresses = ("203.0.113.5",)
    ask(s, config=hosted(), authority=WITH_CONSENT)
    monkeypatch.setattr(Articles, "protection", lambda self, slug, number=None: "keine_externe_ki")
    assert "keine_externe_ki" in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    monkeypatch.setattr(Articles, "protection", lambda self, slug, number=None: None)
    assert "no protection level" in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    monkeypatch.setattr(Articles, "protection",
                        lambda self, slug, number=None: (_ for _ in ()).throw(KnowledgeError("unreadable")))
    assert "no protection level" in refused(s, net, config=hosted(), authority=WITH_CONSENT)


def test_m16_a_workspace_without_external_ai_sends_no_draft_outside(s, net):
    flow(s, text=PLAIN)
    WorkspaceRegistry(s["root"]).set_protection("alpha", "keine_externe_ki", actor=ACTOR)
    net.addresses = ("203.0.113.5",)
    assert "keine_externe_ki" in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    net.addresses = ("127.0.0.1",)
    ask(s)


# -- an interview quote (owner decision of 22.12.2026): it goes with the draft, under the rules of the rest -----

SAID = "Wir bleiben bei unserer Forderung nach einem festen Deckel"


def interviewed(s, name: str = "open") -> str:
    """A flowing body with one locked quote (the claim ``name``) and an interview quote."""
    return (f"# Kostendeckel\n\nEin eigener Satz.\n\n> [[A{s[name]}]]\n\n"
            f"> {SAID}.\n> — Anna Muster, 2026-12-01\n")


def test_a_draft_with_an_interview_quote_reaches_an_external_endpoint_with_consent(s, net):
    """No level comes from the interview quote: the level of the workspace, the consent for the run and the
    rules of the locked quote's original decide, and here all three permit."""
    flow(s, text=interviewed(s))
    net.addresses = ("203.0.113.5",)
    _, proof, subject = ask(s, config=hosted(), authority=WITH_CONSENT)
    assert len(net.posted) == 1
    sent = net.sent()
    assert SAID in sent["user"]["body"] and "— Anna Muster, 2026-12-01" in sent["user"]["body"]
    assert OPEN in sent["user"]["quotes"][f"A{s['open']}"]
    assert proof["external"] is True and proof["endpoint_classes"] == ["external"]
    assert proof["originals"] == [s["free"].sha256]
    assert "keine_externe_ki" not in subject.facts(s["ctx"], AUTH).levels


def test_a_draft_with_an_interview_quote_stays_inside_a_workspace_without_external_ai(s, net):
    """The only way to keep an interview local: the level of the workspace (no rule of a source is stored)."""
    flow(s, text=interviewed(s))
    WorkspaceRegistry(s["root"]).set_protection("alpha", "keine_externe_ki", actor=ACTOR)
    net.addresses = ("203.0.113.5",)
    assert "keine_externe_ki" in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    assert net.posted == []
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s)
    assert proof["external"] is False and SAID in net.sent()["user"]["body"]


def test_a_draft_with_an_interview_quote_is_not_sent_outside_without_consent_for_the_run(s, net):
    flow(s, text=interviewed(s))
    net.addresses = ("203.0.113.5",)
    assert "operator authority does not permit external-process" in refused(s, net, config=hosted())
    assert net.posted == []


def test_a_draft_with_an_interview_quote_goes_local_when_the_locked_quotes_source_forbids_external(s, net):
    flow(s, text=interviewed(s, "q3"))
    net.addresses = ("203.0.113.5",)
    assert s["paper"].sha256[:12] in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    assert net.posted == []
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s)
    assert proof["external"] is False and proof["endpoint_classes"] == ["local"]
    assert proof["originals"] == [s["paper"].sha256]
    sent = net.sent()
    assert SAID in sent["user"]["body"] and Q3 in sent["user"]["quotes"][f"A{s['q3']}"]


@pytest.mark.parametrize("quoted", [
    "1. > {said}.\n   > — Anna Muster, 2026-12-01",
    "- > {said}.\n  > — Anna Muster, 2026-12-01",
    "<blockquote>{said}. — Anna Muster, 2026-12-01</blockquote>",
])
def test_quoted_text_in_another_form_brings_no_level_either(s, net, quoted):
    flow(s, text=cites(s, "open", extra="\n" + quoted.format(said=SAID) + "\n"))
    net.addresses = ("203.0.113.5",)
    _, proof, subject = ask(s, config=hosted(), authority=WITH_CONSENT)
    assert proof["external"] is True and SAID in net.sent()["raw"]
    assert "keine_externe_ki" not in subject.facts(s["ctx"], AUTH).levels


# -- the rules that were there hold for the new subject ----------------------------------------------------------

def test_without_the_operators_consent_for_the_run_no_draft_goes_outside(s, net):
    flow(s, text=cites(s, "open"))
    net.addresses = ("203.0.113.5",)
    assert "operator authority does not permit external-process" in refused(s, net, config=hosted())
    ask(s, config=hosted(), authority=WITH_CONSENT)


def test_the_provider_does_not_decide_the_class_of_the_endpoint(s, net):
    """The Anthropic protocol at the registered loopback address is local; at an address that is not registered
    it is external and needs the consent and the permission of every original."""
    from open_intelligence.ai.model import ModelConfig
    flow(s, text=cites(s, "q1"))
    _, proof, _ = ask(s)
    assert proof["endpoint_classes"] == ["local"]
    elsewhere = ModelConfig("http://127.0.0.1:9999/v1", "m", api_key=KEY, provider="anthropic")
    assert "operator authority does not permit external-process" in refused(s, net, config=elsewhere)
    assert s["letter"].sha256[:12] in refused(s, net, config=elsewhere, authority=WITH_CONSENT)
    assert HOSTED.startswith("https://")


def test_a_refused_request_leaves_no_proof_and_the_reads_change_no_byte(s, net):
    articles = flow(s)
    articles.add_hint("text", 2, "kritik", "Zu lang.", actor="pruefer", model_run=run(s, external=False))
    path = s["k"].path

    def digest() -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    before = digest()
    assert s["k"].sources_ever([s["q1"], s["q3"], s["para"]])[s["q3"]] == [s["paper"].sha256]
    assert articles.cited_ever("text") == {s["q1"], s["q2"]}
    assert [r["established"] for r in articles.proposal_runs("text")] == [False]
    assert articles._hidden_texts(record=False).repeated_claims(articles_module._text(Q1))
    assert digest() == before
    subject = articles.model_subject("text")
    subject.material()
    before = digest()
    facts = subject.facts(s["ctx"], AUTH)
    assert facts.complete is False and digest() == before
    assert rows(path, "SELECT count(*) AS n FROM model_runs")[0]["n"] == 1


# -- added after the review: parts of conditions that no test pinned ----------------------------------------------

def test_m5_alone_hidden_wording_that_runs_across_two_passages_stops_the_draft(s, net):
    """No single passage repeats the hidden quote; the text as a whole does."""
    cut = Q3.index(" ", len(Q3) // 2)
    articles = flow(s, text=f"# Kostendeckel\n\nDas Papier schreibt: {Q3[:cut]}\n\n{Q3[cut + 1:]} und mehr.\n")
    ask(s)
    block_quote_only(s, s["q3"])
    raw = articles._raw_version("text")
    hidden, across = articles._hidden(raw["body"], articles._raw_passages(raw), record=False)
    assert hidden == {} and across and not articles.title_hidden(raw["title"])
    said = refused(s, net)
    assert "holds hidden wording" in said and "may not be shown" not in said


def test_m8_a_sent_claim_that_was_not_bound_with_the_material_counts_as_changed(s, net):
    articles = flow(s, text=cites(s, "q1", "q3"))
    subject = articles.model_subject("text")
    subject.material()
    assert subject.facts(s["ctx"], AUTH).obstacles == ()
    del subject._bound[s["q3"]]
    said, = subject.facts(s["ctx"], AUTH).obstacles
    assert f"the evidence of claim A{s['q3']} changed" in said and "was not prepared" in said


def test_the_instruction_of_the_material_is_a_text(s, net):
    articles = flow(s, text=PLAIN)
    for instruction in (None, 7, ["Schreibe."], b"Schreibe."):
        with pytest.raises(KnowledgeError, match="the instruction to a model is a text"):
            articles.model_subject("text").material(instruction=instruction)


def test_sources_ever_names_the_original_of_replaced_evidence(s):
    k = s["k"]
    first = next(e["id"] for e in k.evidence(s["q1"]) if e["kind"] == "quote")
    k.add_quote(s["q1"], sha256=s["paper"].sha256, quote=Q3, actor=ACTOR, replaces=first)
    assert k.rests_on([s["q1"]])[s["q1"]]["originals"] == [s["paper"].sha256]         # what it rests on now
    assert k.sources_ever([s["q1"]]) == {s["q1"]: sorted([s["letter"].sha256, s["paper"].sha256])}


def test_m12_a_quote_that_once_rested_on_an_original_without_the_permission_goes_local_only(s, net):
    """The evidence of a locked quote was replaced by the same wording in an original that permits external
    processing. The draft was written with the first original too: it still decides."""
    k = s["k"]
    wording = "Ein Vermerk nennt eine Obergrenze von dreißig Tagen für jede Auskunft"
    closed = import_original(s["ctx"], AUTH, content=f"Vermerk. {wording}. Ende.".encode(), name="vermerk.txt",
                             public_url="https://www.bundestag.de/vermerk").retrieval
    opened = import_original(s["ctx"], AUTH, content=f"Abdruck. {wording}. Ende.".encode(), name="abdruck.txt",
                             public_url="https://www.bundestag.de/abdruck", allow_external=True).retrieval
    s["moved"] = k.add_verbatim_claim(sha256=closed.sha256, quote=wording, actor=ACTOR)["claim"]
    first = next(e["id"] for e in k.evidence(s["moved"]) if e["kind"] == "quote")
    k.add_quote(s["moved"], sha256=opened.sha256, quote=wording, actor=ACTOR, replaces=first)
    assert k.rests_on([s["moved"]])[s["moved"]]["originals"] == [opened.sha256]
    flow(s, text=cites(s, "moved"))
    net.addresses = ("203.0.113.5",)
    assert closed.sha256[:12] in refused(s, net, config=hosted(), authority=WITH_CONSENT)
    net.addresses = ("127.0.0.1",)
    _, proof, _ = ask(s)
    assert set(proof["originals"]) == {closed.sha256, opened.sha256}


def test_m15_an_instruction_may_name_a_mark(s, net):
    """The instruction is no text of the article: a mark in it is no citation that would have to be checked."""
    flow(s, text=cites(s, "q1"))
    ask(s, instruction=f"Verwende [[A{s['q1']}]] im zweiten Absatz und nicht [[A{s['q3']}]].")
    assert f"[[A{s['q1']}]]" in net.sent()["user"]["instruction"]


def test_the_facts_of_a_draft_write_nothing_also_when_something_waits_to_be_recorded(s, net, monkeypatch):
    """A quote that no longer stands and an original that is gone without its cleanup: the readings that record
    would write both down now (for a claim the text cites, and for wording it repeats). ``facts`` is asked inside
    the decision and reads only."""
    articles, k = flow(s, text=cites(s, "q1", "q3", extra=f"\nDas Papier schreibt: {Q3}.\n")), s["k"]
    subject = articles.model_subject("text")
    subject.material()
    s["ctx"].originals().delete(s["paper"].retrieval_id, authority=AUTH)
    real = KnowledgeStore._verify_quote
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: (
        ("changed", "the quote no longer stands at the recorded place") if row["quote"] == Q1 else real(self, row)))

    def stored() -> list:
        with sqlite3.connect(f"file:{k.path}?mode=ro", uri=True) as db:
            return [db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                    for table, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE "
                                             "'sqlite_%' ORDER BY name").fetchall()]
    before = stored()
    facts = subject.facts(s["ctx"], AUTH)
    assert any(f"claim A{s['q1']} is not verbatim" in o for o in facts.obstacles)
    assert any(f"claim A{s['q3']} is not usable now" in o for o in facts.obstacles)
    assert stored() == before
    # a reading that records does write here (so the comparison above compares something)
    articles._locked_quote(s["q3"])
    assert stored() != before

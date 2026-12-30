"""Flowing text with locked quotes (ADR-082), store layer.

A flowing text is an article whose versions carry ``fliesstext-v1/<form>`` in ``article_versions.parser``. Its
locked quotes are verbatim claims (``[[A7]]``); it has no labels and no review of single passages; its release
needs every hint decided. An ordinary article beside it keeps every rule it had. What is not built yet (export,
preview, collections) refuses a flowing text."""

import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.acquisition.imports import import_original
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import flowtext
from open_intelligence.knowledge.articles import (FLOW_NO_EXPORT, FLOW_NO_PART, PARSER, Articles, VersionConflict,
                                                  flow_problems)
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german, problem_text

OPS = {Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.REFERENCE, Operation.DELETE}
ACTOR = "jutta"
AUTH = cli_common.operator_authority(ACTOR, OPS)
PURPOSE = "Veröffentlichung auf der Website"
Q1 = "Der Verband fordert einen Kostendeckel von zwölf Promille"
Q2 = "Die Aufsicht soll jährlich über alle Kosten der Fonds berichten"
Q3 = "Ein drittes Papier nennt eine Frist von sechs Monaten für die Umstellung"
Q4 = "Die interne Notiz hält eine Absprache über die Gebühren fest"
INTERVIEW = "> Wir bleiben bei unserer Forderung.\n> — Anna Muster, 2026-12-01"


@pytest.fixture
def s(tmp_path):
    """A workspace with two public originals and an internal upload, verbatim claims on each (q1, q2 from the
    letter, q3 from the paper, q4 from the upload), a paraphrase a person confirmed (para) and one nobody decided
    (undecided)."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="flow", protection="standard")
    ctx = cli_common.context(str(root), "alpha")
    letter = import_original(ctx, AUTH, content=f"Stellungnahme. {Q1}. {Q2}. Ende der Stellungnahme.".encode(),
                             name="brief.txt", public_url="https://www.bundestag.de/brief").retrieval
    paper = import_original(ctx, AUTH, content=f"Papier. {Q3}. Ende des Papiers.".encode(), name="papier.txt",
                            public_url="https://www.bundestag.de/papier").retrieval
    upload = import_original(ctx, AUTH, content=f"Notiz. {Q4}. Ende der Notiz.".encode(), name="notiz.txt").retrieval
    k = KnowledgeStore(ctx, AUTH)
    made = {"root": root, "ctx": ctx, "k": k, "articles": Articles(k), "letter": letter, "paper": paper,
            "upload": upload}
    for name, original, quote in (("q1", letter, Q1), ("q2", letter, Q2), ("q3", paper, Q3), ("q4", upload, Q4)):
        made[name] = k.add_verbatim_claim(sha256=original.sha256, quote=quote, actor=ACTOR)["claim"]
    made["para"] = k.add_claim("Der Verband will die Kosten begrenzen, sagt er sinngemäß.", kind="quellenaussage",
                               rendering="sinngemaess", actor=ACTOR)
    k.add_quote(made["para"], sha256=letter.sha256, quote=Q1, actor=ACTOR)
    k.assess(made["para"], decision="confirmed", note="geprüft", actor="anna", state=2)
    made["undecided"] = k.add_claim("Die Aufsicht soll berichten, heißt es dort sinngemäß.", kind="quellenaussage",
                                    rendering="sinngemaess", actor=ACTOR)
    k.add_quote(made["undecided"], sha256=letter.sha256, quote=Q2, actor=ACTOR)
    return made


def body(s, *, extra: str = "") -> str:
    return (f"# Kostendeckel\n\nDer Verband äußert sich zu den Kosten [[A{s['q1']}]].\n\n> [[A{s['q2']}]]\n\n"
            f"{INTERVIEW}\n\n## Einordnung\n\nDas ist eine eigene Einschätzung der Autorin.\n{extra}")


def flow(s, slug: str = "text", form: str = "bericht", text: str | None = None) -> Articles:
    s["articles"].create(slug, title="Kostendeckel", actor=ACTOR, flow=form, body=text or body(s))
    return s["articles"]


def ordinary(s, slug: str = "artikel") -> Articles:
    s["articles"].create(slug, title="Artikel", actor=ACTOR)
    s["articles"].save(slug, f"# Artikel\n\nDer Verband äußert sich zu den Kosten [[A{s['q1']}]].\n", actor=ACTOR)
    return s["articles"]


def release(articles: Articles, slug: str = "text") -> dict:
    articles.set_status(slug, "in_review", actor=ACTOR)
    return articles.set_status(slug, "approved", actor=ACTOR, purpose=PURPOSE)


def codes(articles: Articles, slug: str = "text") -> set[str]:
    return {p["code"] for p in articles.problems(slug)}


def parsers(s, slug: str) -> list[str]:
    with sqlite3.connect(f"file:{s['k'].path}?mode=ro", uri=True) as db:
        return [r[0] for r in db.execute("SELECT v.parser FROM article_versions v JOIN articles a ON a.id = v.article "
                                         "WHERE a.slug = ? ORDER BY v.number", (slug,))]


def run(s, *, external: bool) -> int:
    """A recorded model run (one that says it ran outside this machine, if ``external``)."""
    k = s["k"]
    made = k.propose({"provider": "extern" if external else "lokal", "model": "m", "external": False}, [],
                     actor=ACTOR, since=output.begin(k.ctx))["run"]
    if external:
        with sqlite3.connect(k.path) as db:
            db.execute("UPDATE model_runs SET external = 1 WHERE id = ?", (made,))
    return made


# -- the marker ------------------------------------------------------------------------------------------------

def test_the_forms_and_the_opinion_line():
    assert len(flowtext.FORMS) == 11 and set(flowtext.OPINION_FORMS) == {"kommentar", "kolumne", "glosse"}
    for form in flowtext.FORMS:
        assert flowtext.form_of(flowtext.marker(form)) == form
        assert flowtext.opinion_line(form) == ("Meinung der Autorin" if form in flowtext.OPINION_FORMS else None)
    assert flowtext.opinion_line(None) is None
    for no_marker in (PARSER, "", None, "fliesstext-v1", "fliesstext-v1/unbekannt", "fliesstext-v2/bericht",
                      "fliesstext-v1/bericht/x"):
        assert flowtext.form_of(no_marker) is None
    with pytest.raises(KnowledgeError, match="form of a flowing text"):
        flowtext.marker("gedicht")


def test_creating_a_flowing_text_stores_the_article_and_version_one_together(s):
    articles = s["articles"]
    made = articles.create("text", title="Kostendeckel", actor=ACTOR, flow="kommentar", body=body(s), tools="Claude")
    version = articles.version("text")
    assert made == articles.article("text")["id"] and version["number"] == 1 and version["status"] == "draft"
    assert parsers(s, "text") == ["fliesstext-v1/kommentar"] and articles.flow_form("text") == "kommentar"
    assert version["tools"] == "Claude" and version["title"] == "Kostendeckel"
    # without a body: the title as its one heading, for a draft that arrives as a proposal
    articles.create("leer", title="Noch leer", actor=ACTOR, flow="bericht")
    assert articles.version("leer")["body"] == "# Noch leer\n" and articles.problems("leer") == []


def test_a_refused_first_version_leaves_no_article_behind(s):
    articles = s["articles"]
    with pytest.raises(KnowledgeError, match="source mark"):
        articles.create("text", title="Kostendeckel", actor=ACTOR, flow="bericht", body="# T\n\nSatz [[S1]].\n")
    with pytest.raises(KnowledgeError, match="no article text"):
        articles.article("text")
    with pytest.raises(KnowledgeError, match="form of a flowing text"):
        articles.create("text", title="Kostendeckel", actor=ACTOR, flow="gedicht")
    with pytest.raises(KnowledgeError, match="created without text"):
        articles.create("text", title="Kostendeckel", actor=ACTOR, body="# T\n")
    with pytest.raises(KnowledgeError, match="created without text"):
        articles.create("text", title="Kostendeckel", actor=ACTOR, tools="Claude")
    # what a new article must meet holds for a flowing one too (the body alone would be accepted)
    good = "# T\n\nEin Satz.\n"
    for given, message in (({"slug": "Kein Slug!"}, "article name: lowercase letters"),
                           ({"kind": "unbekannt"}, "kind of an article must be one of"),
                           ({"title": "  "}, "an article needs a title"),
                           ({"title": "Offen [[ im Titel"}, "the title ")):
        named = {"slug": "text", "title": "Kostendeckel", "kind": "artikel", **given}
        with pytest.raises(KnowledgeError, match=message):
            articles.create(named.pop("slug"), actor=ACTOR, flow="bericht", body=good, **named)
    assert articles.articles() == []
    flow(s)
    with pytest.raises(KnowledgeError, match="already exists"):
        flow(s)
    assert parsers(s, "text") == ["fliesstext-v1/bericht"]


def test_an_ordinary_article_keeps_its_marker_and_its_rules_beside_a_flowing_text(s):
    articles = flow(s)
    ordinary(s)
    assert parsers(s, "artikel") == [PARSER] and articles.flow_form("artikel") is None
    assert codes(articles, "artikel") == {"no_label", "not_reviewed"}
    articles.set_status("artikel", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="cannot approve: 3 problems"):
        articles.set_status("artikel", "approved", actor=ACTOR, purpose=PURPOSE)
    # and it is reviewed and approved as ever
    articles.save("artikel", f"# Artikel\n\nDer Verband äußert sich [[A{s['q1']}]]. {{: .quellenaussage}}\n",
                  actor=ACTOR)
    articles.review("artikel", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    articles.review("artikel", 2, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    assert articles.problems("artikel") == []
    assert release(articles, "artikel")["status"] == "approved" and parsers(s, "artikel") == [PARSER, PARSER]


def test_saving_keeps_the_marker_and_a_change_of_form_is_a_new_version(s):
    articles = flow(s)
    assert articles.save("text", body(s), actor=ACTOR)["unchanged"] is True
    assert articles.save("text", body(s), actor=ACTOR, flow="bericht")["unchanged"] is True
    changed = articles.save("text", body(s, extra="\nNoch ein Satz.\n"), actor=ACTOR)
    assert changed["unchanged"] is False and changed["number"] == 2
    form = articles.save("text", body(s, extra="\nNoch ein Satz.\n"), actor=ACTOR, flow="kommentar")
    assert form["unchanged"] is False and form["number"] == 3 and form["sha256"] == changed["sha256"]
    assert parsers(s, "text") == ["fliesstext-v1/bericht", "fliesstext-v1/bericht", "fliesstext-v1/kommentar"]
    assert articles.flow_form("text") == "kommentar" and articles.flow_form("text", 1) == "bericht"
    with pytest.raises(KnowledgeError, match="form of a flowing text"):
        articles.save("text", body(s), actor=ACTOR, flow="gedicht")
    with pytest.raises(VersionConflict):
        articles.save("text", body(s), actor=ACTOR, basis=1)


def test_an_article_never_holds_both_kinds(s):
    articles = flow(s)
    ordinary(s)
    with pytest.raises(KnowledgeError, match="versions of an ordinary article"):
        articles.save("artikel", body(s), actor=ACTOR, flow="bericht")
    with pytest.raises(KnowledgeError, match="this article is a flowing text"):
        articles.import_markdown(body(s, extra="\nImportiert.\n").encode(), name="datei.md", slug="text", actor=ACTOR)
    working_copy = articles.export_markdown("text")
    with pytest.raises(KnowledgeError, match="this article is a flowing text"):
        articles.import_markdown(working_copy.replace("eigene", "andere").encode(), name="kopie.md", slug="text",
                                 actor=ACTOR)
    with pytest.raises(KnowledgeError, match="this article is a flowing text"):
        articles.take_over("text", s["q3"], actor=ACTOR)
    assert parsers(s, "text") == ["fliesstext-v1/bericht"] and parsers(s, "artikel") == [PARSER]
    # an imported file makes an ordinary article, as before
    articles.import_markdown(b"# Neu\n\nEin Satz. {: .einordnung}\n", name="neu.md", slug="neu", actor=ACTOR)
    assert parsers(s, "neu") == [PARSER]
    # an article without a version has no kind yet: its first version decides
    articles.create("spaet", title="Später", actor=ACTOR)
    articles.save("spaet", "# Später\n\nEin Satz.\n", actor=ACTOR, flow="essay")
    assert parsers(s, "spaet") == ["fliesstext-v1/essay"]


def test_restoring_and_adopting_keep_the_marker(s):
    articles = flow(s, form="glosse")
    articles.save("text", body(s, extra="\nNoch ein Satz.\n"), actor=ACTOR, flow="bericht")
    restored = articles.restore("text", 1, actor=ACTOR)
    assert restored["number"] == 3 and parsers(s, "text")[-1] == "fliesstext-v1/glosse"
    proposal = articles.propose("text", 6, "Das ist die neue Einschätzung der Autorin.", actor=ACTOR)
    assert articles.decide(proposal, adopt=True, actor=ACTOR)["version"]
    assert parsers(s, "text")[-1] == "fliesstext-v1/glosse" and "neue Einschätzung" in articles.version("text")["body"]


FLOW_CODES = {"title_rule", "flow_source_mark", "flow_shown_text", "flow_share", "flow_block_quote",
              "quote_not_verbatim", "quote_unverifiable", "source_not_passable"}

# -- what saving refuses ---------------------------------------------------------------------------------------

REFUSED = {
    "no title": ("Ein Satz ohne Titel.\n", "exactly one title"),
    "a title without text": ("# {{: .meinung}}\n\nEin Satz.\n", "exactly one title"),
    "two titles": ("# Eins\n\nEin Satz.\n\n# Zwei\n", "exactly one title"),
    "a document mark": ("# T\n\nEin Satz [[S1]].\n", "source mark"),
    "a quote mark": ('# T\n\nEin Satz [[S1 > "Der Verband fordert"]].\n', "source mark"),
    "a Vorschrift mark": ("# T\n\nEin Satz [[MinStG § 87]].\n", "source mark"),
    "a shown text": ("# T\n\nEin Satz [[A{q1}|der Verband]].\n", "a shown text is not possible"),
    "a share": ("# T\n\nEin Satz [[G:11111111-1111-4111-8111-111111111111]].\n", "a flowing text cites no share"),
    "a paraphrase": ("# T\n\nEin Satz [[A{para}]].\n", "A{para} is no verbatim claim"),
    "a claim nobody decided": ("# T\n\nEin Satz [[A{undecided}]].\n", "A{undecided} is not usable now"),
    "a block quote of free text": ("# T\n\n> Ein frei geschriebenes Zitat.\n", "block quote"),
    "a block quote with a claim and more": ("# T\n\n> Wie es heißt [[A{q1}]]\n", "block quote"),
    "an interview quote that cites": ("# T\n\n> So ist es [[A{q1}]].\n> — Anna Muster, 2026-12-01\n", "block quote"),
    "an interview quote without a day": ("# T\n\n> So ist es.\n> — Anna Muster\n", "block quote"),
    "an interview quote with a day that is none": ("# T\n\n> So ist es.\n> — Anna Muster, 2026-02-30\n", "block quote"),
    "an interview quote without a name": ("# T\n\n> So ist es.\n> — ?!, 2026-12-01\n", "block quote"),
    "an interview quote with words before the dash": (
        "# T\n\n> So ist es.\n> sagte sie — Anna Muster, 2026-12-01\n", "block quote"),
    "an interview quote with words after the day": (
        "# T\n\n> So ist es.\n> — Anna Muster, 2026-12-01 und weiter\n", "block quote"),
    "an interview quote without words": ("# T\n\n> — Anna Muster, 2026-12-01\n", "block quote"),
    # what saving refuses of every version stays refused
    "a malformed mark": ("# T\n\nEin Satz [[A{q1}.\n", "not closed"),
    "no text": ("  \n", "needs text"),
}


@pytest.mark.parametrize("case", sorted(REFUSED))
def test_saving_a_flowing_version_refuses_and_stores_nothing(s, case, monkeypatch):
    articles = flow(s)
    if case == "a share":       # as if the share were valid here: a flowing text cites none all the same
        monkeypatch.setattr(Articles, "_protect_shares", lambda self, text, passages: None)
    text, message = (part.format(**{k: v for k, v in s.items() if isinstance(v, int)}) for part in REFUSED[case])
    with pytest.raises(KnowledgeError, match=message):
        articles.save("text", text, actor=ACTOR)
    with pytest.raises(KnowledgeError, match=message):
        articles.create("neu", title="T", actor=ACTOR, flow="bericht", body=text)
    assert parsers(s, "text") == ["fliesstext-v1/bericht"] and len(articles.articles()) == 1
    # the same text is no reason to refuse an ordinary article, unless every version is refused for it
    if case not in ("a malformed mark", "no text", "a share"):
        articles.create("artikel", title="Artikel", actor=ACTOR)
        assert articles.save("artikel", text, actor=ACTOR)["number"] == 1
        # and no rule of a flowing body is a problem of it
        assert not codes(articles, "artikel") & FLOW_CODES


def test_the_parts_of_a_flowing_text_that_are_accepted(s):
    text = (f"# Titel\n\nEin Satz mit zwei Zitaten [[A{s['q1']}]] und [[A{s['q3']}]] und [einem Link](https://example.org).\n\n"
            f"> [[A{s['q2']}]]\n\n> Erste Zeile.\n> Zweite Zeile.\n> — Dr. Anna Muster, Vorstand, 2026-12-01\n\n"
            "## Zwischentitel\n\n- ein Punkt\n- noch ein Punkt\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
    assert flow_problems(text) == []
    articles = flow(s, text=text)
    assert articles.problems("text") == []
    kinds = [p["kind"] for p in articles.passages("text")]
    assert kinds.count("quote") == 2 and kinds[0] == "title"


def test_a_flowing_text_may_not_cite_or_repeat_hidden_wording(s):
    articles = flow(s)
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="may not be used in an article"):
        articles.save("text", body(s, extra=f"\nDazu [[A{s['q3']}]].\n"), actor=ACTOR)
    with pytest.raises(KnowledgeError, match="repeats"):
        articles.save("text", body(s, extra=f"\n{Q3}.\n"), actor=ACTOR)
    assert articles.version("text")["number"] == 1


def test_a_claim_with_a_second_quote_is_no_locked_quote(s):
    articles = flow(s)
    k = s["k"]
    assert articles._quote_evidence(s["q1"])["quote"] == Q1
    k.add_quote(s["q3"], sha256=s["letter"].sha256, quote=Q1, actor=ACTOR)
    assert articles._quote_evidence(s["q3"]) is None
    with pytest.raises(KnowledgeError, match=f"claim A{s['q3']} is not usable now; a flowing text cites only"):
        articles.save("text", body(s, extra=f"\nDazu [[A{s['q3']}]].\n"), actor=ACTOR)
    # also if everything else said it were one: the one quote is asked for on its own
    seeming = {"usable": True, "wording": "technisch_geprueft"}
    assert articles._locked_quote(s["q3"], status=seeming)["code"] == "quote_not_verbatim"
    assert articles._locked_quote(s["q1"], status=seeming) is None
    assert articles._locked_quote(s["q1"], status={**seeming, "wording": "zu_pruefen"})["code"] == "quote_not_verbatim"
    assert articles._locked_quote(s["q1"], status={**seeming, "usable": False})["code"] == "claim_unusable"
    # a claim that does not exist is not usable, in and outside a write transaction
    assert articles._locked_quote(4711) == articles._locked_quote(4711, recorded=True) == {
        "code": "claim_unusable", "claim": 4711, "problem": "claim A4711 is not usable now"}


def test_evidence_against_a_claim_is_for_people_and_leaves_its_one_quote_the_supporting_one(s):
    """Evidence that contradicts a verbatim claim makes it a claim for people to weigh: not usable, so no locked
    quote. The one quote of a locked quote is the supporting one; evidence against it is not counted as a second."""
    articles, k = flow(s), s["k"]
    k.add_quote(s["q1"], sha256=s["paper"].sha256, quote=Q3, actor=ACTOR, direction="contradicts")
    row = articles._quote_evidence(s["q1"])
    assert row["quote"] == Q1 and row["direction"] == "supports"
    assert articles._locked_quote(s["q1"])["code"] == "claim_unusable"
    assert articles._locked_quote(s["q1"], status={"usable": True, "wording": "technisch_geprueft"}) is None
    assert codes(articles) == {"claim_unusable"}
    with pytest.raises(KnowledgeError, match=f"claim A{s['q1']} is not usable now; a flowing text cites only"):
        articles.save("text", body(s, extra="\nNeu.\n"), actor=ACTOR)


def test_a_claim_that_rests_on_a_finding_is_no_locked_quote(s):
    """A verbatim claim of the system may rest on a computed Verlauf finding. Its wording is technically checked and
    it is usable, but it has no place in a text version to read again: it is no locked quote."""
    from open_intelligence.acquisition.common import public_restrictions
    from open_intelligence.cases.store import CaseStore, FoundBy
    from open_intelligence.data.original_store import OriginalRecord
    from test_cases import LAW_V1, LAW_V2
    articles, k = flow(s), s["k"]
    public = cli_common.context(str(s["root"]), None)
    cases = CaseStore(s["ctx"])
    cases.create("f", title="F", actor=ACTOR)
    cases.add("f", s["letter"].sha256, role="source", label="Brief", authority=AUTH, actor=ACTOR,
              found_by=FoundBy.of("manual"))
    for text, name, kind, date in ((LAW_V1, "v1.txt", "gesetzentwurf", "2026-01-01"),
                                   (LAW_V2, "v2.txt", "gesetzesbeschluss", "2026-03-01")):
        record = OriginalRecord(text.encode(), "sec", "document", name, f"https://example.test/{name}",
                                f"https://example.test/{name}", "2026-11-24T10:00:00+00:00", "text/plain", 200, {})
        law = public.originals().put(record, restrictions=public_restrictions(), authority=AUTH).retrieval
        cases.add("f", law.sha256, role="target", label=kind, authority=AUTH, actor=ACTOR,
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    finding = k.add_verbatim_finding(case="f", designation="§ 1", version="T2", actor=ACTOR)["claim"]
    status = k.status(finding)
    assert status["usable"] and status["wording"] == "technisch_geprueft"
    assert articles._quote_evidence(finding) is None
    with pytest.raises(KnowledgeError, match=f"claim A{finding} does not rest on exactly one quote"):
        articles.save("text", body(s, extra=f"\nDer Verlauf zeigt es [[A{finding}]].\n"), actor=ACTOR)
    assert articles.version("text")["number"] == 1


def test_a_hidden_quote_is_not_verified(s, monkeypatch):
    articles = flow(s)
    real = Articles._quote_evidence
    monkeypatch.setattr(Articles, "_quote_evidence", lambda self, claim: {**real(self, claim), "hidden": "withdrawn"})
    found = articles._locked_quote(s["q1"])
    assert found["code"] == "quote_unverifiable" and "its quote is hidden" in found["problem"]
    assert codes(articles) == {"quote_unverifiable"}


def errors() -> dict:
    from open_intelligence.data.original_store import StoreError
    return {"KnowledgeError": KnowledgeError("no such thing"), "OSError": OSError("disk"),
            "StoreError": StoreError("store_unavailable", "the index cannot be read")}


@pytest.mark.parametrize("error", ["KnowledgeError", "OSError", "StoreError"])
def test_a_source_that_cannot_be_checked_may_not_be_passed_on(s, monkeypatch, error):
    articles = flow(s)

    def unreadable(self, sha):
        raise errors()[error]
    monkeypatch.setattr(Exporter, "_passable", unreadable)
    found = articles._not_passable(s["q1"])
    assert found["code"] == "source_not_passable" and "cannot be checked now" in found["problem"]
    assert codes(articles) == {"source_not_passable"}


def test_flow_problems_names_a_share_mark_in_any_form():
    for mark in ("[[G:11111111-1111-4111-8111-111111111111]]", "[[G:kaputt]]"):
        assert [(p["position"], p["code"]) for p in flow_problems(f"# T\n\nEin Satz {mark}.\n")] == [(2, "flow_share")]


# -- problems and release ----------------------------------------------------------------------------------------

def test_a_flowing_text_is_released_without_labels_and_passage_reviews(s):
    articles = flow(s)
    assert articles.problems("text") == [] and articles.waiting() == []
    assert articles.batch_candidates("text") == []
    approved = release(articles)
    assert approved["status"] == "approved" and articles.approval("text")["holds"] is True
    assert articles.approval("text")["approvals"][0]["purpose"] == PURPOSE
    # a further purpose, and a new version starts as draft again
    articles.set_status("text", "approved", actor=ACTOR, purpose="Weitergabe an Finanzwende")
    assert len(articles.approval("text")["approvals"]) == 2
    assert articles.save("text", body(s, extra="\nNeu.\n"), actor=ACTOR)["status"] == "draft"


def test_a_flowing_text_has_no_review_of_single_passages(s):
    articles = flow(s)
    with pytest.raises(KnowledgeError, match="no review of a passage: a flowing text"):
        articles.review("text", 2, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    with pytest.raises(KnowledgeError, match="no joint review: a flowing text"):
        articles.review_batch("text", {1: False}, actor="anna", basis_version=1)
    with pytest.raises(KnowledgeError, match="this article is a flowing text"):
        articles.take_over("text", s["q3"], actor=ACTOR)
    with sqlite3.connect(f"file:{s['k'].path}?mode=ro", uri=True) as db:
        assert db.execute("SELECT COUNT(*) FROM passage_reviews").fetchone()[0] == 0
    assert articles.version("text")["number"] == 1


def test_a_stored_version_is_held_to_the_rules_of_its_body_again(s, monkeypatch):
    """A version stored otherwise than through ``save`` (an earlier rule, a body rewritten by an erasure): what
    ``flow_problems`` finds is a problem of the version, so it is not released."""
    from open_intelligence.knowledge import articles as module
    articles = flow(s)
    monkeypatch.setattr(module, "flow_problems", lambda text: [])
    articles.save("text", f"# Eins\n\nSatz [[A{s['q1']}|gezeigt]].\n\n> frei\n\n# Zwei\n", actor=ACTOR)
    monkeypatch.undo()
    found = articles.problems("text")
    assert [(p["position"], p["code"]) for p in found] == [(None, "title_rule"), (2, "flow_shown_text"),
                                                           (3, "flow_block_quote")]
    articles.set_status("text", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="cannot approve: 3 problems"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    for problem in found:
        said = problem_text(problem)
        assert said != problem["problem"] and ("Fließtext" in said or "gesperrtes Zitat" in said)


# -- locked quotes: what the machine proves stays proved ---------------------------------------------------------

def hidden_texts(articles: Articles, slug: str = "text") -> list[int]:
    return [p["position"] for p in articles.passages(slug) if p["text"] is None]


def unreleasable(articles: Articles, slug: str = "text") -> None:
    assert articles.problems(slug) and articles.approval(slug)["holds"] is False
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status(slug, "approved", actor=ACTOR, purpose="Ein weiterer Zweck")


def text_version_of(s, claim: int) -> int:
    return next(e["text_version"] for e in s["k"].evidence(claim) if e["kind"] == "quote")


@pytest.mark.parametrize("released", [False, True])
def test_a_blocked_source_makes_the_version_unreleasable_and_withholds_its_passages(s, released):
    articles = flow(s)
    ordinary(s)
    if released:
        release(articles)
    else:
        articles.set_status("text", "in_review", actor=ACTOR)
    s["k"].block("text_version", text_version_of(s, s["q1"]), reason="legal_requirement", actor=ACTOR)
    assert hidden_texts(articles) == [2, 3] and hidden_texts(articles, "artikel") == [2]   # as an article does
    assert codes(articles) == {"hidden"} == codes(articles, "artikel") - {"not_reviewed"}
    shown = articles.version("text")["body"]
    assert "[gesperrt] (Passage 2)" in shown and f"[[A{s['q1']}]]" not in shown
    unreleasable(articles)


def test_a_deleted_text_version_makes_the_version_unreleasable(s):
    articles = flow(s)
    release(articles)
    s["k"].block("text_version", text_version_of(s, s["q1"]), reason="privacy", actor=ACTOR, delete=True)
    assert hidden_texts(articles) == [2, 3]
    unreleasable(articles)


def test_a_hidden_wording_makes_the_version_unreleasable_and_is_withheld_where_it_is_repeated(s):
    articles = flow(s, text=body(s, extra=f"\nWörtlich hieß es: {Q3}.\n\nDazu auch [[A{s['q3']}]].\n"))
    release(articles)
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    assert hidden_texts(articles) == [7, 8]
    assert Q3 not in (articles.version("text")["body"] or "") and Q3 not in articles.export_markdown("text")
    assert codes(articles) == {"hidden"}
    unreleasable(articles)


def test_a_quote_whose_place_cannot_be_read_is_a_problem_never_an_error(s):
    articles = flow(s)
    release(articles)
    k = s["k"]
    path = k._text_path(k.text_version(text_version_of(s, s["q1"]))["sha256"])
    kept = path.read_bytes()
    path.unlink()
    found = articles.problems("text")
    assert {(p["position"], p["code"], p["claim"]) for p in found} == {(2, "quote_unverifiable", s["q1"]),
                                                                    (3, "quote_unverifiable", s["q2"])}
    assert all("Zitat von A" in problem_text(p) for p in found)
    unreleasable(articles)
    with pytest.raises(KnowledgeError, match="cannot be verified now"):
        articles.save("text", body(s, extra="\nNeu.\n"), actor=ACTOR)
    path.write_bytes(kept)
    assert articles.problems("text") == [] and articles.approval("text")["holds"] is True


def test_a_quote_that_no_longer_stands_at_its_place_is_not_verbatim(s, monkeypatch):
    articles = flow(s)
    release(articles)
    real = KnowledgeStore._verify_quote
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: (
        ("changed", "the quote no longer stands at the recorded place") if row["quote"] == Q2 else real(self, row)))
    found = articles.problems("text")
    assert [(p["position"], p["code"], p["claim"]) for p in found] == [(3, "quote_not_verbatim", s["q2"])]
    assert "nicht wörtlich belegt" in problem_text(found[0])
    unreleasable(articles)
    with pytest.raises(KnowledgeError, match="is not verbatim"):
        articles.save("text", body(s, extra="\nNeu.\n"), actor=ACTOR)
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: (_ for _ in ()).throw(OSError("disk")))
    assert codes(articles) == {"quote_unverifiable"}


@pytest.mark.parametrize("error", ["KnowledgeError", "OSError", "StoreError"])
def test_a_verification_that_fails_is_a_problem_never_an_error_and_never_a_pass(s, monkeypatch, error):
    articles = flow(s)
    articles.set_status("text", "in_review", actor=ACTOR)

    def fails(self, row):
        raise errors()[error]
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", fails)
    assert {(p["code"], p["claim"]) for p in articles.problems("text")} == {
        ("quote_unverifiable", s["q1"]), ("quote_unverifiable", s["q2"])}
    assert articles._changed_since(articles._raw_version("text"), {}) == f"claim A{s['q1']} cannot be verified now"
    with pytest.raises(KnowledgeError, match="cannot approve: 2 problems"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)


def test_the_place_is_read_by_the_verification_of_the_store(s):
    """``_locked_quote`` asks ``KnowledgeStore._verify_quote`` for the recorded place; a place that holds other
    words is ``changed``."""
    articles = flow(s)
    row = articles._quote_evidence(s["q1"])
    assert s["k"]._verify_quote(row)[0] == "ok"
    assert s["k"]._verify_quote({**row, "char_start": row["char_start"] + 1})[0] == "changed"


def test_a_source_that_may_not_be_passed_on_is_a_problem(s):
    articles = flow(s)
    # saving is possible: a draft may rest on an internal upload, its release may not
    articles.save("text", body(s, extra=f"\nIntern hieß es [[A{s['q4']}]].\n"), actor=ACTOR)
    found = articles.problems("text")
    assert [(p["position"], p["code"], p["claim"]) for p in found] == [(7, "source_not_passable", s["q4"])]
    assert "internal upload" in found[0]["problem"] and Q4 not in found[0]["problem"]
    assert problem_text(found[0]).startswith(f"Die Quelle von A{s['q4']} darf nicht weitergegeben werden: Original ")
    articles.set_status("text", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="cannot approve: 1 problems"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    # the rule is the export's: an ordinary article learns it as a notice and is refused at the export
    assert articles._not_passable(s["q1"]) is None
    assert Exporter(articles)._passable(s["upload"].sha256)[0] in found[0]["problem"]


def test_a_withdrawn_source_makes_the_version_unreleasable(s):
    articles = flow(s, text=f"# Frist\n\nDas Papier nennt eine Frist [[A{s['q3']}]].\n")
    release(articles)
    s["ctx"].originals().delete(s["paper"].retrieval_id, authority=AUTH)     # gone, without its cleanup
    assert hidden_texts(articles) == [2]
    unreleasable(articles)


def test_the_last_check_before_a_release_reads_the_quotes_again(s, monkeypatch):
    """Inside the transaction that stores the approval (``_changed_since``): a quote that cannot be read, or a
    source that may not be passed on, since the problems were read."""
    articles = flow(s, text=body(s, extra=f"\nIntern hieß es [[A{s['q4']}]].\n"))
    articles.set_status("text", "in_review", actor=ACTOR)
    version = articles._raw_version("text")
    assert articles._changed_since(version, {}) == articles._not_passable(s["q4"])["problem"]
    # an ordinary article is asked for its reviews there, as ever
    ordinary(s)
    assert "review of passage 1" in articles._changed_since(articles._raw_version("artikel"), {})
    monkeypatch.setattr(Articles, "problems", lambda self, slug, number=None, texts=None: [])
    with pytest.raises(KnowledgeError, match=f"cannot approve: the source of claim A{s['q4']} may not be passed on"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    articles.save("text", body(s), actor=ACTOR)
    articles.set_status("text", "in_review", actor=ACTOR)
    k = s["k"]
    k._text_path(k.text_version(text_version_of(s, s["q1"]))["sha256"]).unlink()
    with pytest.raises(KnowledgeError, match=f"cannot approve: claim A{s['q1']} cannot be verified now"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    assert articles.version("text")["status"] == "in_review"


def test_erasing_the_source_removes_its_wording_from_a_flowing_body_as_from_an_article(s):
    articles = flow(s, text=f"# Frist\n\nWörtlich: {Q3}.\n\n> [[A{s['q3']}]]\n\nEin eigener Satz bleibt.\n")
    articles.create("artikel", title="Frist", actor=ACTOR)
    articles.save("artikel", f"# Frist\n\nWörtlich: {Q3}. {{: .quellenaussage}}\n\nEin eigener Satz bleibt. "
                             "{: .einordnung}\n", actor=ACTOR)
    release(articles)
    delete_original(s["ctx"], AUTH, s["paper"].retrieval_id, actor=ACTOR)
    k = KnowledgeStore(s["ctx"], AUTH)
    articles = Articles(k)
    stored = {slug: articles._raw_version(slug)["body"] for slug in ("text", "artikel")}
    for slug, text in stored.items():
        assert Q3 not in text and "Ein eigener Satz bleibt." in text, slug
    held = [str(p.relative_to(s["root"])) for p in s["root"].rglob("*")
            if p.is_file() and Q3.encode() in p.read_bytes()]
    assert held == []
    assert articles.flow_form("text") == "bericht" and articles.approval("text")["holds"] is False
    with pytest.raises(KnowledgeError, match="cannot approve"):
        articles.set_status("text", "approved", actor=ACTOR, purpose="Ein weiterer Zweck")


def test_a_release_whose_text_an_erasure_rewrote_no_longer_holds(s, monkeypatch):
    """A flowing text of free text only: no cited claim turns unusable and no passage review lapses when a
    deletion rewrites its body. Its approval lapsed with the erased text, so the release holds no more, as that of
    an ordinary article; a person releases the rewritten text anew."""
    articles = flow(s, text=f"# Frist\n\nWörtlich hieß es: {Q3}.\n\nEin eigener Satz bleibt.\n")
    articles.create("artikel", title="Frist", actor=ACTOR)
    articles.save("artikel", f"# Frist\n\nWörtlich hieß es: {Q3}. {{: .einordnung}}\n\nEin eigener Satz bleibt. "
                             "{: .einordnung}\n", actor=ACTOR)
    for position in (1, 2, 3):
        articles.review("artikel", position, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    release(articles)
    release(articles, "artikel")
    assert articles.approval("text")["holds"] is True and articles.approval("artikel")["holds"] is True
    delete_original(s["ctx"], AUTH, s["paper"].retrieval_id, actor=ACTOR)
    articles = Articles(KnowledgeStore(s["ctx"], AUTH))
    raw = articles._raw_version("text")
    assert Q3 not in raw["body"] and raw["status"] == "approved"
    assert raw["approvals"] == [] and len(raw["lapsed_approvals"]) == 1
    for slug in ("text", "artikel"):
        approval = articles.approval(slug)
        assert approval["holds"] is False and approval["approvals"] == [], slug
    assert {a["slug"]: a["latest"]["holds"] for a in articles.articles()} == {"text": False, "artikel": False}
    # nothing else stands in the way: the rewritten text is released anew, by a person
    assert articles.problems("text") == []
    from open_intelligence.knowledge import articles as module
    # later than the erasure, whatever the clock
    monkeypatch.setattr(module, "_now", lambda: "2099-01-01T00:00:00+00:00")
    articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    approval = articles.approval("text")
    assert approval["holds"] is True and [a["holds"] for a in approval["approvals"]] == [True]


# -- hints -----------------------------------------------------------------------------------------------------

def test_the_encoding_of_a_hint():
    text = flowtext.encode_hint("abweichung", "Der Satz  sagt mehr\nals das Zitat.", "Neuer Satz.\n\nZweiter Absatz.\n")
    assert text == "Hinweis (abweichung): Der Satz sagt mehr als das Zitat.\n---\nNeuer Satz.\n\nZweiter Absatz."
    assert flowtext.decode_hint(text) == {"kind": "abweichung", "explanation": "Der Satz sagt mehr als das Zitat.",
                                          "replacement": "Neuer Satz.\n\nZweiter Absatz."}
    assert flowtext.decode_hint(flowtext.encode_hint("kritik", "Zu lang.")) == {
        "kind": "kritik", "explanation": "Zu lang.", "replacement": ""}
    assert flowtext.HINT_KINDS == ("abweichung", "ohne_beleg", "rechtschreibung", "kritik")
    for no_hint in ("Ein neuer Satz.", "Hinweis (kritik): ohne Trennzeile", "Hinweis (lob): gut\n---\nx",
                    "Hinweis (kritik):\n---\nx", "", None):
        assert flowtext.decode_hint(no_hint) is None
    with pytest.raises(KnowledgeError, match="kind of a hint"):
        flowtext.encode_hint("lob", "gut")
    with pytest.raises(KnowledgeError, match="says what it found"):
        flowtext.encode_hint("kritik", "  ")


def test_hints_are_listed_decoded_and_decided_by_a_person(s):
    articles = flow(s)
    with_text = articles.add_hint("text", 6, "abweichung", "Der Satz sagt mehr als das Zitat.", actor="prüfer",
                                  replacement="Das ist eine vorsichtige Einschätzung der Autorin.")
    without = articles.add_hint("text", 2, "kritik", "Der Einstieg ist schwach.", actor="prüfer",
                                model_run=run(s, external=False))
    plain = articles.propose("text", 6, "Ein schlichter Vorschlag ohne Hinweis.", actor=ACTOR)
    listed = articles.hints("text")
    assert [(h["id"], h["version"], h["position"], h["kind"], h["origin"], h["decided"]) for h in listed] == [
        (with_text, 1, 6, "abweichung", "person", None), (without, 1, 2, "kritik", "model", None)]
    assert listed[0]["explanation"] == "Der Satz sagt mehr als das Zitat." and listed[1]["replacement"] == ""
    assert listed[0]["replacement"] == "Das ist eine vorsichtige Einschätzung der Autorin."
    assert listed[1]["model_run"] and listed[0]["model_run"] is None and listed[0]["actor"] == "prüfer"
    assert len(articles.proposals("text")) == 3 and plain not in [h["id"] for h in listed]
    # a hint without a new wording can only be left as it is
    with pytest.raises(KnowledgeError, match=f"hint {without} proposes no new wording"):
        articles.decide(without, adopt=True, actor=ACTOR)
    assert articles.decide(without, adopt=False, actor=ACTOR)["decision"] == "rejected"
    # adopting takes the replacement alone, never the line of the hint
    adopted = articles.decide(with_text, adopt=True, actor=ACTOR)
    text = articles.version("text")["body"]
    assert adopted["version"] and "vorsichtige Einschätzung" in text and "Hinweis" not in text and "---" not in text
    assert "eigene Einschätzung" not in text and articles.flow_form("text") == "bericht"
    assert [h["decided"] for h in articles.hints("text")] == ["adopted", "rejected"]
    with pytest.raises(KnowledgeError, match="already decided"):
        articles.decide(with_text, adopt=False, actor=ACTOR)


def test_a_hint_of_an_earlier_version_is_adopted_where_its_passage_stands_unchanged(s):
    articles = flow(s)
    stays = articles.add_hint("text", 6, "rechtschreibung", "Tippfehler.", actor="prüfer",
                              replacement="Das ist eine eigene Einschätzung der Verfasserin.")
    goes = articles.add_hint("text", 2, "ohne_beleg", "Behauptung ohne Beleg.", actor="prüfer",
                             replacement="Der Verband äußert sich.")
    plain = articles.propose("text", 6, "Ein schlichter Vorschlag.", actor=ACTOR)
    # version 2: a paragraph in front (the passage of ``stays`` moves), the passage of ``goes`` rewritten
    articles.save("text", body(s).replace("Der Verband äußert sich zu den Kosten",
                                          "Vorab ein neuer Absatz.\n\nDer Verband spricht über die Kosten"),
                  actor=ACTOR)
    with pytest.raises(KnowledgeError, match=f"the passage of proposal {goes} .version 1. is not found unchanged"):
        articles.decide(goes, adopt=True, actor=ACTOR)
    assert articles.decide(goes, adopt=False, actor=ACTOR)["decision"] == "rejected"
    assert articles.decide(stays, adopt=True, actor=ACTOR)["version"]
    text = articles.version("text")["body"]
    assert articles.version("text")["number"] == 3 and "Einschätzung der Verfasserin" in text
    assert "Vorab ein neuer Absatz." in text and "Einschätzung der Autorin" not in text
    # the passage of the plain proposal is gone with that: it can only be left
    with pytest.raises(KnowledgeError, match="not found unchanged"):
        articles.decide(plain, adopt=True, actor=ACTOR)
    # an adopted replacement is held to the rules of a flowing text
    bad = articles.add_hint("text", 2, "kritik", "Mit Quelle.", actor="prüfer", replacement="Siehe [[S1]].")
    with pytest.raises(KnowledgeError, match="source mark"):
        articles.decide(bad, adopt=True, actor=ACTOR)
    assert articles.version("text")["number"] == 3


def test_of_two_equal_passages_the_one_at_the_same_position_is_meant(s):
    twice = "# Titel\n\nDerselbe Satz steht zweimal.\n\nDerselbe Satz steht zweimal.\n"
    articles = flow(s, text=twice)
    second = articles.add_hint("text", 3, "kritik", "Doppelt.", actor="prüfer", replacement="Der zweite Satz ist neu.")
    moved = articles.add_hint("text", 3, "kritik", "Doppelt.", actor="prüfer", replacement="Anders.")
    articles.save("text", twice + "\nEin Schluss.\n", actor=ACTOR)
    articles.decide(second, adopt=True, actor=ACTOR)
    assert articles.version("text")["body"] == ("# Titel\n\nDerselbe Satz steht zweimal.\n\nDer zweite Satz ist neu."
                                                "\n\nEin Schluss.\n")
    # both equal passages moved: none is the one the hint was given on
    articles.save("text", "# Titel\n\nVorab.\n\nVorab zwei.\n\nDerselbe Satz steht zweimal.\n\nDerselbe Satz steht "
                          "zweimal.\n", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="not found unchanged"):
        articles.decide(moved, adopt=True, actor=ACTOR)


def test_an_equal_passage_elsewhere_is_not_the_one_a_hint_was_given_on(s):
    """The hinted passage stood twice. It is rewritten, its twin stays: the hint is not adopted into the twin."""
    twin = "Siehe dazu den Bericht der Aufsicht."
    articles = flow(s, text=f"# Titel\n\n{twin}\n\nMitte.\n\n{twin}\n")
    first = articles.add_hint("text", 2, "kritik", "Unklar.", actor="prüfer", replacement="Ersetzt.")
    last = articles.add_hint("text", 4, "kritik", "Unklar.", actor="prüfer", replacement="Am Ende ersetzt.")
    after = f"# Titel\n\nDer erste Verweis ist neu geschrieben.\n\nMitte.\n\n{twin}\n"
    articles.save("text", after, actor=ACTOR)
    with pytest.raises(KnowledgeError, match=f"the passage of proposal {first} .version 1. is not found unchanged"):
        articles.decide(first, adopt=True, actor=ACTOR)
    assert articles.version("text")["number"] == 2 and articles.version("text")["body"] == after
    assert articles.decide(first, adopt=False, actor=ACTOR)["decision"] == "rejected"
    # the hint on the twin itself, which stands unchanged at its position, is adopted there
    articles.decide(last, adopt=True, actor=ACTOR)
    assert articles.version("text")["body"] == after.replace(twin, "Am Ende ersetzt.")
    # a passage that stood once and got a twin later: the hint is still adopted at its own position
    once = articles.add_hint("text", 3, "kritik", "Knapp.", actor="prüfer", replacement="Die Mitte, ausgeführt.")
    now = articles.version("text")["body"]
    articles.save("text", now + "\nMitte.\n", actor=ACTOR)
    articles.decide(once, adopt=True, actor=ACTOR)
    assert articles.version("text")["body"] == now.replace("Mitte.", "Die Mitte, ausgeführt.") + "\nMitte.\n"


def test_a_hint_is_not_adopted_onto_a_version_saved_meanwhile(s, monkeypatch):
    """``decide`` builds on the latest version it read; a version saved since then is a conflict, not a ground."""
    articles = flow(s)
    hint = articles.add_hint("text", 6, "kritik", "Zu allgemein.", actor="prüfer", replacement="Genauer gesagt.")
    real = Articles._passage_again

    def saved_meanwhile(self, row, latest):
        passage = real(self, row, latest)
        self.save("text", body(s, extra="\nInzwischen gespeichert.\n"), actor="anna")
        return passage
    monkeypatch.setattr(Articles, "_passage_again", saved_meanwhile)
    with pytest.raises(VersionConflict):
        articles.decide(hint, adopt=True, actor=ACTOR)
    assert articles.version("text")["number"] == 2 and articles.hints("text")[0]["decided"] is None


def test_an_ordinary_article_takes_no_hint_and_keeps_its_rule_for_proposals(s):
    articles = ordinary(s)
    with pytest.raises(KnowledgeError, match="a hint is given on a flowing text"):
        articles.add_hint("artikel", 2, "kritik", "Zu lang.", actor="prüfer")
    assert articles.hints("artikel") == []
    # a proposal that reads like a hint is spliced whole, and one of an earlier version is not adopted
    like = articles.propose("artikel", 2, flowtext.encode_hint("kritik", "Zu lang.", "Kürzer. {: .einordnung}"),
                            actor=ACTOR)
    old = articles.propose("artikel", 2, "Ein anderer Satz. {: .einordnung}", actor=ACTOR)
    articles.decide(like, adopt=True, actor=ACTOR)
    assert "Hinweis (kritik): Zu lang." in articles.version("artikel")["body"] and articles.hints("artikel") == []
    with pytest.raises(KnowledgeError, match="propose again"):
        articles.decide(old, adopt=True, actor=ACTOR)
    # and its release does not wait for a proposal
    assert codes(articles, "artikel") >= {"not_reviewed"}


def test_a_hint_names_a_model_run_that_exists_and_may_have_run(s):
    articles = flow(s)
    with pytest.raises(KnowledgeError, match="no model run 4711"):
        articles.add_hint("text", 2, "kritik", "Zu lang.", actor="prüfer", model_run=4711)
    with pytest.raises(KnowledgeError, match="no model run 4711"):
        articles.propose("text", 2, "Ein anderer Satz.", actor="prüfer", model_run=4711)
    external, local = run(s, external=True), run(s, external=False)
    assert articles.add_hint("text", 2, "kritik", "Zu lang.", actor="prüfer", model_run=external)
    WorkspaceRegistry(s["root"]).set_protection("alpha", "keine_externe_ki", actor=ACTOR)
    articles = Articles(KnowledgeStore(cli_common.context(str(s["root"]), "alpha"), AUTH))
    for add in (lambda run_: articles.add_hint("text", 2, "kritik", "Zu lang.", actor="prüfer", model_run=run_),
                lambda run_: articles.propose("text", 2, "Ein anderer Satz.", actor="prüfer", model_run=run_)):
        with pytest.raises(KnowledgeError, match="external model processing is excluded"):
            add(external)
        assert add(local)
    assert len(articles.hints("text")) == 2 and len(articles.proposals("text")) == 3


def test_a_hint_repeats_no_hidden_wording_and_is_hidden_with_its_passage(s):
    articles = flow(s)
    hint = articles.add_hint("text", 2, "kritik", "Der Einstieg ist schwach.", actor="prüfer", replacement="Besser so.")
    s["k"].block("claim", s["q3"], reason="legal_requirement", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="repeats|may not be used"):
        articles.add_hint("text", 6, "abweichung", f"Dort steht: {Q3}.", actor="prüfer")
    s["k"].block("claim", s["q1"], reason="legal_requirement", actor=ACTOR)
    listed = articles.hints("text")
    assert [(h["id"], h["kind"], h["hidden"], h["explanation"], h["replacement"], h["decided"]) for h in listed] == [
        (hint, "kritik", True, None, None, None)]


# -- the release waits for every hint ------------------------------------------------------------------------------

def test_no_release_while_a_hint_or_a_proposal_of_any_version_is_open(s):
    articles = flow(s)
    # what is open on another flowing text or on an ordinary article does not count here
    flow(s, slug="anderer")
    ordinary(s)
    articles.add_hint("anderer", 6, "kritik", "Dort offen.", actor="prüfer")
    articles.propose("artikel", 2, "Ein Vorschlag dort. {: .einordnung}", actor=ACTOR)
    hint = articles.add_hint("text", 6, "kritik", "Zu allgemein.", actor="prüfer")
    proposal = articles.propose("text", 6, "Ein schlichter Vorschlag.", actor=ACTOR)
    articles.save("text", body(s, extra="\nNeu in Version zwei.\n"), actor=ACTOR)
    # open hints are no problem of the version
    assert articles.problems("text") == [] and articles.hints("text")[0]["version"] == 1
    articles.set_status("text", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match=f"cannot approve: 2 hints or proposals are not decided, e.g. {hint}"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    articles.decide(hint, adopt=False, actor=ACTOR)
    with pytest.raises(KnowledgeError, match=f"cannot approve: 1 hints or proposals are not decided, e.g. {proposal}"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    assert articles.version("text")["status"] == "in_review"
    articles.decide(proposal, adopt=False, actor=ACTOR)
    assert articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)["status"] == "approved"
    # a hint given after the release ends nothing that was released; a further release waits for it
    later = articles.add_hint("text", 6, "kritik", "Noch etwas.", actor="prüfer")
    assert articles.approval("text")["holds"] is True and articles.problems("text") == []
    with pytest.raises(KnowledgeError, match="1 hints or proposals are not decided"):
        articles.set_status("text", "approved", actor=ACTOR, purpose="Ein weiterer Zweck")
    articles.decide(later, adopt=False, actor=ACTOR)
    articles.set_status("text", "approved", actor=ACTOR, purpose="Ein weiterer Zweck")
    # and the other flowing text still waits for its own hint
    articles.set_status("anderer", "in_review", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="cannot approve: 1 hints or proposals are not decided"):
        articles.set_status("anderer", "approved", actor=ACTOR, purpose=PURPOSE)
    assert german("3 hints or proposals are not decided, e.g. 4; adopt each or leave it as it is first").startswith(
        "3 Hinweise oder Vorschläge sind noch nicht entschieden")


@pytest.mark.parametrize("unseen", ["before the transaction", "inside the transaction"])
def test_the_hints_are_asked_before_the_release_and_again_inside_its_transaction(s, monkeypatch, unseen):
    """Each of the two looks refuses on its own: the one before (so nothing is begun for a text with open hints)
    and the one inside the writing transaction (a hint given since the first look)."""
    articles = flow(s)
    hint = articles.add_hint("text", 6, "kritik", "Zu allgemein.", actor="prüfer")
    articles.set_status("text", "in_review", actor=ACTOR)
    real, asked = Articles._undecided, []

    def one_sees_none(db, article_id):
        asked.append(db.in_transaction)
        return [] if db.in_transaction == (unseen == "inside the transaction") else real(db, article_id)
    monkeypatch.setattr(Articles, "_undecided", staticmethod(one_sees_none))
    with pytest.raises(KnowledgeError, match=f"cannot approve: 1 hints or proposals are not decided, e.g. {hint}"):
        articles.set_status("text", "approved", actor=ACTOR, purpose=PURPOSE)
    assert asked == ([False, True] if unseen == "before the transaction" else [False])
    assert articles.version("text")["status"] == "in_review"


def test_the_release_of_an_ordinary_article_waits_for_no_proposal(s):
    articles = ordinary(s)
    articles.save("artikel", "# Artikel\n\nEine Einordnung. {: .einordnung}\n", actor=ACTOR)
    articles.review("artikel", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    articles.review("artikel", 2, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    articles.propose("artikel", 2, "Eine andere Einordnung. {: .einordnung}", actor=ACTOR)
    assert release(articles, "artikel")["status"] == "approved"


# -- what is not built yet refuses -----------------------------------------------------------------------------------

def test_no_export_and_no_preview_of_a_flowing_text(s, tmp_path):
    articles = flow(s)
    release(articles)
    exporter = Exporter(articles)
    check = exporter.preflight("text", purpose=PURPOSE)
    assert check["obstacles"] == [FLOW_NO_EXPORT] and check["claims"] == []
    with pytest.raises(ExportError, match="cannot be exported or previewed yet"):
        exporter.export("text", tmp_path / "export", purpose=PURPOSE, actor=ACTOR)
    assert not (tmp_path / "export").exists() and exporter.exports("text") == []
    for preview in (lambda: exporter.preview_html("text"), lambda: exporter.preview_response("text"),
                    lambda: exporter.preview("text", tmp_path / "vorschau" / "seite.html")):
        with pytest.raises(KnowledgeError, match="no preview: a flowing text"):
            preview()
    assert not (tmp_path / "vorschau" / "seite.html").exists()
    assert german(FLOW_NO_EXPORT).startswith("Ein Fließtext lässt sich noch nicht exportieren")
    # the subject of a released output says so too, by whatever way it is asked
    facts = articles.output_subject("text", purpose=PURPOSE).facts(s["ctx"], AUTH)
    assert any(FLOW_NO_EXPORT in obstacle for obstacle in facts.obstacles)
    # the internal working copy stays possible
    assert "interne Arbeitsfassung" in articles.export_markdown("text")


def test_an_ordinary_article_is_previewed_as_before_beside_a_flowing_text(s):
    articles = flow(s)
    ordinary(s)
    assert "Artikel" in Exporter(articles).preview_html("artikel")
    facts = articles.output_subject("artikel", purpose=PURPOSE).facts(s["ctx"], AUTH)
    assert not any("flowing text" in obstacle for obstacle in facts.obstacles)
    assert Exporter(articles).preflight("artikel", purpose=PURPOSE)["obstacles"] != [FLOW_NO_EXPORT]


def test_the_output_of_a_flowing_draft_for_a_purpose_stays_refused(s):
    articles = flow(s)
    facts = articles.output_subject("text", purpose=PURPOSE).facts(s["ctx"], AUTH)
    assert any("is not approved for" in obstacle for obstacle in facts.obstacles)


def test_a_flowing_text_is_no_part_of_a_collection(s):
    articles = flow(s)
    ordinary(s)
    release(articles)
    collections = Collections(articles)
    collections.create("band", title="Band", kind="dossier", actor=ACTOR)
    with pytest.raises(KnowledgeError, match="part 2: a flowing text .ADR-082. cannot be part of a collection yet"):
        collections.save("band", [("artikel", None), ("text", None)], actor=ACTOR)
    with pytest.raises(KnowledgeError, match="part 1: a flowing text"):
        collections.save("band", [("text", 1)], actor=ACTOR)
    assert collections.version("band") is None
    assert collections.save("band", [("artikel", None)], actor=ACTOR)["number"] == 1
    assert german(FLOW_NO_PART) == "Ein Fließtext kann noch kein Teil einer Sammlung sein."


# -- the German messages -----------------------------------------------------------------------------------------------

def test_every_new_problem_has_a_german_message(s, monkeypatch):
    articles = flow(s)
    seen = flow_problems(f"Ohne Titel [[S1]] [[A1|x]] [[G:11111111-1111-4111-8111-111111111111]].\n\n> frei\n")
    seen += [articles._locked_quote(s["para"]), articles._locked_quote(s["undecided"]),
             articles._locked_quote(4711), articles._not_passable(s["q4"]),
             articles._locked_quote(s["q1"], status={"usable": True, "wording": "zu_pruefen"})]
    monkeypatch.setattr(KnowledgeStore, "_verify_quote", lambda self, row: ("unreadable", "no text version"))
    seen.append(articles._locked_quote(s["q1"]))
    assert {p["code"] for p in seen} == {"title_rule", "flow_source_mark", "flow_shown_text", "flow_share",
                                         "flow_block_quote", "quote_not_verbatim", "claim_unusable",
                                         "quote_unverifiable", "source_not_passable"}
    for problem in seen:
        # a claim that is not usable is said by the save, with the ending that names the flowing text
        said = problem_text({"position": 1, **problem}) if problem["code"] != "claim_unusable" \
            else german(f"{problem['problem']}; a flowing text cites only locked quotes")
        assert said != problem["problem"] and not said.startswith(("a ", "claim ", "the ")), problem["code"]


def test_the_german_forms_leave_the_sentences_of_an_ordinary_article_alone():
    """``claim A7 is not usable now`` is what the last check of an ordinary article says (``_changed_since``), also
    as the reason of a part of a collection: no form of a flowing text may take it."""
    bare = "claim A7 is not usable now"
    assert german(bare) == bare
    assert german(f"cannot approve: part 2 (mein-artikel, version 3): {bare}") == (
        f"Keine Freigabe: Teil 2 (mein-artikel, Fassung 3): {bare}")
    for message in (bare, f"cannot approve: {bare}", f"cannot approve: part 2 (mein-artikel, version 3): {bare}",
                    f"cannot approve: 1 problems, e.g. part 2 (mein-artikel): {bare}",
                    f"{bare} (the share it rests on may not be used here now, or a basis was ended)"):
        assert "Fließtext" not in german(message) and "gesperrte" not in german(message), message
    assert german(f"{bare}; a flowing text cites only locked quotes") == (
        "A7 ist derzeit nicht verwendbar; ein Fließtext zitiert nur gesperrte Zitate.")


def test_the_last_check_of_an_ordinary_article_says_its_own_sentence(s):
    """The sentence the forms above leave alone is the one an ordinary article gets, beside a flowing text."""
    articles = ordinary(s)
    flow(s)
    s["k"].block("claim", s["q1"], reason="legal_requirement", actor=ACTOR)
    for slug in ("artikel", "text"):
        assert articles._changed_since(articles._raw_version(slug), {}) == f"claim A{s['q1']} is not usable now"

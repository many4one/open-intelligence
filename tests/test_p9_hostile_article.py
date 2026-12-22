"""Paket 9 (#207), hostile tests first: hidden wording in every free field beside the article text, against every
way out of an article (E: the released export, its page and manifest; V: the preview; W: the internal working
copy; C: the export of a collection).

Each case asks one thing: the hidden wording H, typed into one field, never reaches the way out. It holds when the
field is refused where it is typed, when the way out refuses, or when the way out does not carry it. What Paket 9
closes in a later stage is marked ``xfail(strict=True)`` with that stage; the stage that closes it removes the mark.

The stages of Paket 9 (``docs/audits/vereinfachungsplan.md``, Paket 9; the steps of its build plan):
stage 1 steps 1–2 (this file), stage 2 step 3 (``case correct``), stage 3 step 4 (article fields), stage 4 step 5
(collections), stage 5 step 6 (labels in the article export), stage 6 step 7 (package and share), stage 7 step 8
(``[[`` in passages), stage 8 steps 9–10 (the title sentence, shown texts in quotation marks).

The last test pins the bytes of every way out without anything hidden (dates, times, uids and digests that depend
on them replaced by their order of first appearance): what Paket 9 adds may only refuse, never change them."""

import hashlib
import json
import re
from datetime import datetime, timezone

import pytest

from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, recompute_case
from open_intelligence.data.scope import ScopeContext
from test_cases import LAW_V1, LAW_V2
from test_export import (AUTHORITY, PURPOSE, no_network, review_and_approve, root, rules, setup,  # noqa: F401
                         store_original)
from test_knowledge import QUOTE, STATEMENT

H = "Die Aufsicht hat den geheimen Vermerk zur Fondsliste nie veröffentlicht."
REFUSED = (KnowledgeError, ExportError)


# Closed (orchestration stage 3): the one rule for article fields (plan step 4), the collection's title and purpose
# (plan step 5) and the labels in the article export (plan step 6); closed (orchestration stage 4): package and share
# (plan step 7), '[[' in passages (plan step 8) and shown texts in quotation marks (plan step 10). No mark is left.


def hide(s, wording=H):
    """``wording`` becomes hidden: a claim that holds it, blocked (privacy)."""
    claim = s["knowledge"].add_claim(wording, kind="hypothese", rendering="interpretation", actor="jutta")
    s["knowledge"].block("claim", claim, reason="privacy", actor="jutta")
    return claim


def refused(make) -> bool:
    """Whether ``make()`` is refused."""
    try:
        make()
    except REFUSED:
        return True
    return False


def files(out) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


def carries(outputs, needle=H) -> list[str]:
    """The outputs (name → text or bytes) that carry ``needle``."""
    found = []
    for name, data in outputs.items():
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        if needle in text or json.dumps(needle)[1:-1] in text:
            found.append(name)
    return found


# -- the ways out ----------------------------------------------------------------------------------------------------

def way_preview(s, tmp_path, slug="bericht"):
    try:
        return {"preview": s["exporter"].preview_html(slug)}
    except REFUSED:
        return {}


def way_working_copy(s, tmp_path, slug="bericht"):
    try:
        return {"working copy": s["articles"].export_markdown(slug)}
    except REFUSED:
        return {}


def way_export(s, tmp_path, slug="bericht", purpose=PURPOSE, approve=True):
    if approve and refused(lambda: review_and_approve(s, purpose=purpose, slug=slug)) \
            and s["articles"].version(slug)["status"] != "approved":
        return {}
    out = tmp_path / f"export-{slug}"
    if refused(lambda: s["exporter"].export(slug, out, purpose=purpose, actor="jutta")):
        return {}
    return files(out)


def way_collection(s, tmp_path, slug="bericht", purpose=PURPOSE, title="Sammlung", approve=True):
    if approve and refused(lambda: review_and_approve(s, purpose=purpose, slug=slug)) \
            and s["articles"].version(slug)["status"] != "approved":
        return {}
    collections = Collections(s["articles"])
    if refused(lambda: collections.create("sammlung", title=title, kind="dossier", actor="jutta")):
        return {}
    if refused(lambda: collections.save("sammlung", [(slug, None)], actor="jutta")):
        return {}
    if refused(lambda: collections.approve("sammlung", purpose=purpose, actor="anna")):
        return {}
    out = tmp_path / "sammlung"
    if refused(lambda: collections.export("sammlung", out, purpose=purpose, actor="jutta")):
        return {}
    return files(out)


WAYS = {"E": way_export, "V": way_preview, "W": way_working_copy, "C": way_collection}


# -- tools -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("way", sorted(WAYS))
def test_hidden_wording_in_the_tools_reaches_no_way_out(setup, tmp_path, way):
    s = setup
    hide(s)
    if refused(lambda: s["articles"].save("bericht", s["body"], actor="jutta", tools=H)):
        return
    assert carries(WAYS[way](s, tmp_path)) == []


# -- the purpose of an approval --------------------------------------------------------------------------------------

@pytest.mark.parametrize("way", ["E", "C"])
def test_hidden_wording_as_the_purpose_of_an_approval_reaches_no_way_out(setup, tmp_path, way):
    s = setup
    hide(s)
    assert carries(WAYS[way](s, tmp_path, purpose=H)) == []


# -- the title given beside the text (protected since Paket 6) -------------------------------------------------------

def test_hidden_wording_as_a_title_beside_the_text_is_refused_where_it_is_typed(setup):
    s = setup
    hide(s)
    with pytest.raises(KnowledgeError):
        s["articles"].create("zweiter", title=H, actor="jutta")
    body = s["body"].split("\n", 2)[2]                # the body without its heading: the title is given beside it
    with pytest.raises(KnowledgeError):
        s["articles"].save("bericht", body, actor="jutta", title=H)


# -- '[[' hidden by invisible characters in the fields beside the text -----------------------------------------------

INVISIBLE = ["\u200b", "\u00ad", "\u2060", "\ufeff", "\u200c"]


def seen(text: str) -> str:
    """What a reader sees: the text without invisible format characters."""
    import unicodedata
    return "".join(c for c in text if unicodedata.category(c) != "Cf")


def shown_titles(outputs) -> list[str]:
    found = []
    for name, data in outputs.items():
        text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
        found += re.findall(r"<h1>(.*?)</h1>|<title>(.*?)</title>|^Titel: (.*)$|^Hilfsmittel: (.*)$", text, re.M)
        found += re.findall(r"mit Hilfe von ([^.<]*)", text)
    return ["".join(f) if isinstance(f, tuple) else f for f in found]


@pytest.mark.parametrize("way", ["E", "V", "W"])
@pytest.mark.parametrize("invisible", INVISIBLE)
def test_a_mark_hidden_by_an_invisible_character_in_the_title_beside_the_text_is_not_shown(setup, tmp_path, way,
                                                                                           invisible):
    s = setup
    body = s["body"].split("\n", 2)[2]
    if refused(lambda: s["articles"].save("bericht", body, actor="jutta", title=f"Titel [{invisible}[S1]] x")):
        return
    assert [t for t in shown_titles(WAYS[way](s, tmp_path)) if "[[" in seen(t)] == []


@pytest.mark.parametrize("way", ["E", "V", "W"])
def test_a_mark_hidden_by_an_invisible_character_in_the_tools_is_not_shown(setup, tmp_path, way):
    s = setup
    if refused(lambda: s["articles"].save("bericht", s["body"], actor="jutta", tools="Claude [\u200b[S1]]")):
        return
    assert [t for t in shown_titles(WAYS[way](s, tmp_path)) if "[[" in seen(t)] == []


# -- the collection's own fields ---------------------------------------------------------------------------------------

def test_hidden_wording_as_the_title_of_a_collection_reaches_no_way_out(setup, tmp_path):
    s = setup
    hide(s)
    assert carries(way_collection(s, tmp_path, title=H)) == []


def test_hidden_wording_as_the_title_of_a_saved_collection_reaches_no_way_out(setup, tmp_path):
    s = setup
    hide(s)
    review_and_approve(s)
    collections = Collections(s["articles"])
    collections.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    if refused(lambda: collections.save("sammlung", [("bericht", None)], actor="jutta", title=H)):
        return
    out = tmp_path / "sammlung"
    if refused(lambda: collections.approve("sammlung", purpose=PURPOSE, actor="anna")) \
            or refused(lambda: collections.export("sammlung", out, purpose=PURPOSE, actor="jutta")):
        return
    assert carries(files(out)) == []


def test_hidden_wording_as_the_purpose_of_a_collection_reaches_no_way_out(setup, tmp_path):
    s = setup
    hide(s)
    review_and_approve(s)
    if refused(lambda: s["articles"].set_status("bericht", "approved", actor="anna", purpose=H)):
        return
    assert carries(way_collection(s, tmp_path, purpose=H, approve=False)) == []


# -- the labels of the case ----------------------------------------------------------------------------------------------

def labelled(root, rules, label):
    """``test_export.setup`` with ``label`` as the case's label of the statement S1."""
    ctx = ScopeContext.workspace(root, "fall", rules=rules)
    public = ScopeContext.public(root, rules=rules, public_providers=frozenset({"sec"}))
    statement = store_original(ctx, STATEMENT, "stellungnahme.txt")
    t1 = store_original(public, LAW_V1, "v1.txt", provider="sec")
    t2 = store_original(public, LAW_V2, "v2.txt", provider="sec")
    cases = CaseStore(ctx)
    cases.create("f", title="F", actor="jutta")
    cases.add("f", statement.sha256, role="source", label=label, authority=AUTHORITY, actor="jutta",
              found_by=FoundBy.of("manual"))
    for original, kind, date in ((t1, "gesetzentwurf", "2026-01-01"), (t2, "gesetzesbeschluss", "2026-03-01")):
        cases.add("f", original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    knowledge = KnowledgeStore(ctx, AUTHORITY, compute=lambda case, actor: recompute_case(ctx, case, actor))
    claim = knowledge.add_claim("Der Verband fordert einen Kostendeckel von einem Prozentpunkt.",
                                kind="quellenaussage", rendering="sinngemaess", actor="jutta", case="f")
    knowledge.add_quote(claim, sha256=statement.sha256, quote=QUOTE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=2)
    articles = Articles(knowledge)
    articles.create("bericht", title="Bericht", actor="jutta")
    body = (f"# Kostendeckel\n\n## Forderungen\n\nDer Verband verlangte einen niedrigen Deckel [[A{claim}]]. "
            "{: .quellenaussage}\n\nIn seiner Stellungnahme [[S1]] heißt es: [[S1 > \"Positivliste um Aktienfonds\"]]. "
            "{: .quellenaussage}\n\nDas Ziel blieb gleich [[§ 1]]. {: .tatsache}\n\nDas war deutlich. {: .einordnung}\n")
    articles.save("bericht", body, actor="jutta", tools="Claude (Anthropic)")
    return {"ctx": ctx, "knowledge": knowledge, "articles": articles, "claim": claim, "statement": statement,
            "body": body, "exporter": Exporter(articles), "cases": cases}


def test_the_label_of_a_case_document_is_shown_on_every_way_out_that_names_sources(root, rules, tmp_path):
    """The case tests below rest on this: the label reaches the page and the manifest of an export and the export
    of a collection (the preview names no checked source)."""
    s = labelled(root, rules, "Verband: Stellungnahme")
    for way in ("E", "C"):
        assert carries(WAYS[way](s, tmp_path), "Verband: Stellungnahme"), way


@pytest.mark.parametrize("way", ["E", "C"])
def test_hidden_wording_as_the_label_of_a_case_document_reaches_no_way_out(root, rules, tmp_path, way):
    s = labelled(root, rules, H)
    hide(s)
    assert carries(WAYS[way](s, tmp_path)) == []


# -- '[[' in passages and shown texts in quotation marks -----------------------------------------------------------------

@pytest.mark.parametrize("invisible", INVISIBLE)
def test_a_mark_hidden_by_an_invisible_character_in_a_passage_is_refused(setup, invisible):
    s = setup
    with pytest.raises(KnowledgeError):
        s["articles"].save("bericht", s["body"] + f"\nText [{invisible}[S1]] hier. {{: .einordnung}}\n", actor="jutta")


def test_a_mark_in_the_label_of_a_link_is_refused(setup):
    s = setup
    with pytest.raises(KnowledgeError):
        s["articles"].save("bericht", s["body"] + "\nSiehe [a [[S1|](https://example.org/q). {: .einordnung}\n",
                           actor="jutta")


def test_a_shown_text_in_quotation_marks_that_is_not_the_verified_quote_is_refused(setup):
    s = setup
    with pytest.raises(KnowledgeError):
        s["articles"].save("bericht", s["body"] + "\nSiehe [[S1|Stellungnahme „Zukunft der Altersvorsorge“]]. "
                           "{: .einordnung}\n", actor="jutta")


# -- without anything hidden, every way out keeps its bytes ---------------------------------------------------------------

def normal(data: bytes) -> str:
    """``data`` with what depends on the moment replaced: times and today's date by a placeholder, uids, retrieval
    ids, workspace ids and SHA-256 digests (a digest of a page holds the page's date) by their order of first
    appearance.
    Everything else stays byte for byte."""
    text = data.decode("utf-8", "replace")
    today = datetime.now(timezone.utc)
    text = text.replace(today.strftime("%d.%m.%Y"), "<heute>").replace(today.strftime("%Y-%m-%d"), "<heute-iso>")
    text = re.sub(r"(?:<heute-iso>|\d{4}-\d{2}-\d{2})T[0-9:.]+(?:\+00:00|Z)?", "<zeit>", text)
    for pattern, name in ((r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "uid"),
                          (r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", "sha"),
                          (r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", "id"),
                          (r"(?<=\()[0-9a-f]{8}(?=\))", "arbeitsbereich")):
        seen_ = {}
        text = re.sub(pattern, lambda m: f"<{name}{seen_.setdefault(m.group(0), len(seen_))}>", text)
    return text


def digests(outputs: dict) -> dict[str, str]:
    return {name: hashlib.sha256(normal(data if isinstance(data, bytes) else data.encode()).encode()).hexdigest()[:16]
            for name, data in outputs.items() if "/kern/" not in name}


def everything(s, tmp_path) -> dict:
    """Every way out of the article world without anything hidden: preview, working copy, the export and the
    export of a collection."""
    found = {f"V/{k}": v for k, v in way_preview(s, tmp_path).items()}
    found.update({f"W/{k}": v for k, v in way_working_copy(s, tmp_path).items()})
    found.update({f"E/{k}": v for k, v in way_export(s, tmp_path).items()})
    found.update({f"C/{k}": v for k, v in way_collection(s, tmp_path, approve=False).items()})
    return found


PINNED = {   # the state before Paket 9 (eae3319); a change here is a change of what goes out
    "C/01-bericht.html": "492d73c4dfaefeea",
    "C/index.html": "88dc762e265ac0c7",
    "C/manifest.json": "b7601a945281c19e",
    "E/index.html": "492d73c4dfaefeea",
    "E/manifest.json": "3ee2c48b5b2fdb89",
    "V/preview": "a1c34951af329151",
    "W/working copy": "fe66ac69212039bc",
}


def test_without_anything_hidden_every_way_out_keeps_its_bytes(setup, tmp_path):
    got = digests(everything(setup, tmp_path))
    assert got == PINNED

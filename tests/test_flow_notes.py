"""Quotes that hang on the numbered notes of a flowing text (ADR-082, addendum of 30.12.2026).

N1 a quote hangs only on the source it comes from; N2 what is found, and what is not with its reason, is said before
anything is stored, and all of it is stored or nothing; N3 writing never loses or moves a quote unnoticed; N4 the pages show
the quotes and no mark; N5 a blocked document behind a note stops release and package, in a case or in none; N6 the package
holds the quotes, once each, without a day for a paper of the register of lobbyists."""

import json
import re

import pytest

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.data import addresses
from open_intelligence.data.original_store import LOCAL_FILE, OriginalRecord
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge import flownotes, flowown, flowtext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.flowexport import Packages
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import TEXT_PREPARE, KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from open_intelligence.redaktion.editor import PURPOSE
from open_intelligence.redaktion.messages import german
from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, saved, t  # noqa: F401
from test_flowtext import AUTH
from test_lesung import CONSENT, NO_EXTERNAL, OPEN, RULES, runs, s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401
from test_redaktion import post
from test_redaktion_library import shown

LAW, PAPER, OTHER = "https://example.org/gesetz.pdf", "https://www.lobbyregister.bundestag.de/media/papier.pdf", \
    "https://example.org/anderes"
FIRST, SECOND, TWICE = "Der Deckel liegt bei einem Prozent.", "Die Frist endet im Mai.", "Das gilt für alle Verträge."
LAW_TEXT = f"Seite eins. {TWICE}\f{FIRST} {TWICE}\f{SECOND}"
PAPER_TEXT = "Wir halten den Deckel für zu niedrig. Mehr sagen wir nicht."
OTHER_TEXT = "Ganz andere Worte stehen in diesem Papier."
SEO = {"titel": "Kosten", "beschreibung": "Was es kostet.", "adresse": "kosten"}
NOTED = ("# Kosten\n\nDer Deckel ist niedrig.[1](" + LAW + "#page=2)[2](" + PAPER + ") Das endet bald.[3](" + LAW + "#page=3)\n\n"
         "## Quellen\n\n1. [Gesetz, PDF-Seite 2](" + LAW + "#page=2)\n2. [Papier](" + PAPER + ")\n3. [Gesetz, PDF-Seite 3]("
         + LAW + "#page=3)\n4. [Ohne Dokument](https://example.org/fehlt)\n")


def keep(ctx, text, url, *, provider="dip", restrictions=OPEN, metadata=None, final=None, kind="document",
         content_type="text/plain"):
    record = OriginalRecord(text.encode(), provider, kind, url, url, final or url, "2026-11-24T10:00:00+00:00", content_type,
                            200, metadata or {})
    return ctx.originals().put(record, restrictions=restrictions, authority=CONSENT).retrieval


@pytest.fixture
def n(t):  # noqa: F811
    """The article "kosten" with four sources: a law and a paper of the register (documents of no case), and one that is
    not stored."""
    t["gesetz"], t["papier"] = keep(t["ctx"], LAW_TEXT, LAW), keep(t["ctx"], PAPER_TEXT, PAPER, provider="lobbyregister")
    t["anderes"] = keep(t["ctx"], OTHER_TEXT, OTHER)
    t["texts"].save("kosten", flowtext.with_seo(NOTED, SEO), actor="jutta")
    return t


def claim(n, original, quote, **more) -> int:
    return n["k"].add_verbatim_claim(sha256=n[original].sha256, quote=quote, actor="jutta", **more)["claim"]


def look(n, *quotes, case=""):
    notes = flownotes.Notes(KnowledgeStore(n["ctx"], CONSENT), "kosten", case=case)
    return notes, notes.look_up(flownotes.items_of([dict(zip(("nummer", "zitat", "seite"), q)) for q in quotes]), actor="jutta")


def hang(n, *quotes, case="") -> dict:
    notes, items = look(n, *quotes, case=case)
    assert not any(i.said for i in items), [i.said for i in items]
    return notes.save(items, basis=notes.version["number"], actor="jutta")


def hanging(n) -> dict[int, tuple[int, ...]]:
    return {line.number: line.claims for line in flowown.source_lines(body(n)) if line.claims}


def count(n) -> int:
    return len(n["k"].claims())


# -- the line of a source ------------------------------------------------------------------------------------------------

def test_one_reader_knows_a_source_line_with_and_without_quotes():
    line = flowown.source_line(f"12. [Gesetz, PDF-Seite 5]({LAW}#page=5) [[A340]] [[A341]]")
    assert (line.number, line.label, line.address, line.claims) == (12, "Gesetz, PDF-Seite 5", f"{LAW}#page=5", (340, 341))
    assert flowown.source_line(f"12. [Gesetz]({LAW})").claims == ()
    for other in (f"12. [Gesetz]({LAW}) dazu Worte [[A3]]", "12. Gesetz [[A3]]", f"[Gesetz]({LAW}) [[A3]]"):
        assert flowown.source_line(other) is None


def test_taking_the_quotes_out_and_putting_them_back_changes_nothing():
    full = flowown.hung(NOTED, {line.start: [line.number, 9] for line in flowown.source_lines(NOTED)[:3]})
    assert flowown.without_quotes(full) == NOTED and "[[A" not in flowown.without_quotes(full)
    assert flowown.with_quotes(full, NOTED) == (full, []) and flowown.with_quotes(full, full) == (full, [])
    assert flowown.hung(full, {flowown.source_lines(full)[0].start: [1, 1]}) == full       # each claim once


def marked() -> str:
    return flowown.hung(NOTED, {line.start: [100 + line.number] for line in flowown.source_lines(NOTED)[:3]})


@pytest.mark.parametrize("change, found, gone", [
    (lambda b: b.replace("Papier]", "Ein Papier vom Mai]"), {1: (101,), 2: (102,), 3: (103,)}, []),       # another name
    (lambda b: b.replace("PDF-Seite 3](" + LAW + "#page=3", "PDF-Seite 4](" + LAW + "#page=4"),
     {1: (101,), 2: (102,), 3: (103,)}, []),                                                              # another page
    (lambda b: b.replace("\n2. [Papier]", "\n7. [Papier]"), {1: (101,), 7: (102,), 3: (103,)}, []),        # only its number
    (lambda b: b.replace(f"\n2. [Papier]({PAPER})", ""), {1: (101,), 3: (103,)}, [2]),                      # taken out
    (lambda b: b.replace("\n1. [Gesetz", "\n8. [Gesetz").replace("\n3. [Gesetz", "\n1. [Gesetz").replace("\n8. [", "\n3. ["),
     {3: (101,), 2: (102,), 1: (103,)}, []),                                                # two of one document swapped
    (lambda b: b.replace(f"\n1. [Gesetz, PDF-Seite 2]({LAW}#page=2)", "").replace("\n3. [Gesetz", "\n1. [Gesetz"),
     {2: (102,), 1: (103,)}, [1]),                                                        # taken out, the next moved up
    (lambda b: b.replace(f"\n2. [Papier]({PAPER})", "").replace("\n4. [Ohne", "\n2. [Ohne"), {1: (101,), 3: (103,)}, [2]),
    (lambda b: b.split("## Quellen")[0], {}, [1, 2, 3])])
def test_n3_a_quote_goes_with_its_source_or_is_counted_as_gone(change, found, gone):
    text, lost = flowown.with_quotes(marked(), change(NOTED))
    assert {line.number: line.claims for line in flowown.source_lines(text) if line.claims} == found
    assert [line.number for line in lost] == gone


@pytest.mark.parametrize("change", [
    lambda b: b.replace(f"[Papier]({PAPER})", f"[Papier]({OTHER})"),                 # the same number, another document
    lambda b: b.replace(f"[Papier]({PAPER})", f"Papier, {PAPER}"),                   # no line of a source any more
    # both sources of one document renumbered and on other pages: which was which?
    lambda b: b.replace("\n1. [Gesetz", "\n8. [Gesetz").replace("\n3. [Gesetz", "\n9. [Gesetz").replace("#page=2)\n", "#page=7)\n")
        .replace("#page=3)\n4.", "#page=8)\n4."),
    # another name and another page at the same number: the same source, or a new one of this document?
    lambda b: b.replace(f"3. [Gesetz, PDF-Seite 3]({LAW}#page=3)", f"3. [Begründung]({LAW}#page=9)"),
    # one source taken out, another place of the same document put in under a new number
    lambda b: b.replace(f"\n3. [Gesetz, PDF-Seite 3]({LAW}#page=3)", "") + f"5. [Gesetz, PDF-Seite 9]({LAW}#page=9)\n",
    # one taken out, the next moved up and given another page
    lambda b: b.replace(f"\n1. [Gesetz, PDF-Seite 2]({LAW}#page=2)", "").replace(f"\n3. [Gesetz, PDF-Seite 3]({LAW}#page=3)",
                                                                                f"\n1. [Gesetz, PDF-Seite 9]({LAW}#page=9)")])
def test_n3_a_line_nobody_can_assign_any_more_is_refused(change):
    with pytest.raises(flowown.SourceChanged) as caught:
        flowown.with_quotes(marked(), change(NOTED))
    assert "Nummer und Adresse" in german(str(caught.value)) and "holds" not in german(str(caught.value))


def test_n3_of_two_lines_that_are_alike_none_is_guessed():
    old = f"## Quellen\n\n1. [Gesetz]({LAW}) [[A101]]\n2. [Gesetz]({LAW}) [[A102]]\n"
    with pytest.raises(flowown.SourceChanged):
        flowown.with_quotes(old, f"## Quellen\n\n5. [Gesetz]({LAW})\n")


def test_n3_one_of_two_sources_with_one_address_can_get_another_name():
    old = f"## Quellen\n\n1. [Gesetz, § 4]({LAW}) [[A101]]\n3. [Gesetz, § 9]({LAW}) [[A103]]\n"
    text, gone = flowown.with_quotes(old, f"## Quellen\n\n1. [Gesetz, § 4 Abs. 1]({LAW})\n3. [Gesetz, § 9]({LAW})\n")
    assert [line.claims for line in flowown.source_lines(text)] == [(101,), (103,)] and gone == []
    with pytest.raises(flowown.SourceChanged):       # one taken out, the other moved up and named anew
        flowown.with_quotes(old, f"## Quellen\n\n1. [Gesetz, § 9 Abs. 1]({LAW})\n")


def test_n3_a_heading_in_the_list_does_not_drop_the_quotes_below_it():
    for new in (marked().replace("\n3. [Gesetz", "\n\n### Weitere\n\n3. [Gesetz"), marked().replace("\n1. [", "\n### A\n\n1. [")):
        with pytest.raises(flowown.SourceChanged) as caught:
            flowown.with_quotes(marked(), flowown.without_quotes(new))
        assert "keine andere Überschrift" in german(str(caught.value))


def test_n3_a_source_taken_out_whole_is_no_changed_line():
    text = f"1. Erstens\n2. Zweitens\n\n{marked()}"
    assert [x.number for x in flowown.with_quotes(text, text.split("## Quellen")[0])[1]] == [1, 2, 3]
    new = NOTED.replace(f"\n2. [Papier]({PAPER})", "") + f"5. [Anderes Papier]({PAPER}-2)\n"
    assert [x.number for x in flowown.with_quotes(marked(), new)[1]] == [2]


def test_a_source_line_may_end_with_any_space():
    assert flowown.source_line(f"2. [Papier]({PAPER})\u00a0").address == PAPER
    assert flowown.hung(f"## Quellen\n\n2. [Papier]({PAPER})\u00a0\n", {12: [5]}).endswith(f"({PAPER}) [[A5]]\n")


# -- which documents an address stands for ----------------------------------------------------------------------------------

def test_an_address_leads_to_every_document_stored_under_it(n):
    ctx = n["ctx"]
    moved = keep(ctx, "Umgezogen.", "https://example.org/alt", final="https://example.org/neu",
                 metadata={"redirects": ["https://example.org/zwischen"], "official_link": "https://example.org/amtlich"})
    reserved = keep(ctx, "{}", "https://example.org/alt", provider=addresses.PROVIDER, kind=addresses.RESERVATION)
    asked = ["http://EXAMPLE.org:80/alt#page=4", "https://example.org/neu", "https://example.org/zwischen",
             "https://example.org/amtlich", "https://example.org/x/../alt", "https://example.org/alt?x=1", "mailto:a@b.c"]
    found = flownotes.held(n["k"], asked)
    assert [[x.sha256 for x in found[url]] for url in asked] == [[moved.sha256]] * 5 + [[], []]
    assert reserved.sha256 not in {x.sha256 for rows in found.values() for x in rows}


@pytest.mark.parametrize("stored", ["https://example.org/pa\tpier", "https://example.org/a%%41b", "https://example.org/%70apier",
                                    "https://example.org/a%2Fb", "https://example.org/./papier"])
def test_an_address_written_oddly_is_found_like_every_other(n, stored):
    keep(n["ctx"], f"Text zu {stored!r}.", stored)
    asked = stored.replace("https:", "http:")
    assert len(flownotes.held(n["k"], [asked])[asked]) == 1


def test_an_address_leads_to_a_document_of_a_case_whatever_was_decided_on_it(n):
    record = keep(n["ctx"], json.dumps({"rede": f"{FIRST} So steht es."}), "https://example.org/datensatz.json",
                  content_type="application/json")
    CaseStore(n["ctx"]).add("f", record.sha256, role="source", label="Protokoll", authority=CONSENT, actor="jutta",
                            link="https://example.org/protokoll", pointer="/rede", found_by=FoundBy.of("manual"),
                            status="proposed")
    (found,) = flownotes.held(n["k"], ["https://example.org/protokoll"])["https://example.org/protokoll"]
    assert (found.sha256, found.pointer) == (record.sha256, "/rede")


# -- N1: a quote hangs on its own source ---------------------------------------------------------------------------------------

def test_n1_a_quote_of_another_document_is_refused_when_saving_and_when_releasing(n, monkeypatch):
    wrong = claim(n, "anderes", "Ganz andere Worte")
    text = body(n).replace(f"[Papier]({PAPER})", f"[Papier]({PAPER}) [[A{wrong}]]")
    with pytest.raises(KnowledgeError) as caught:
        n["texts"].save("kosten", text, actor="jutta")
    assert "stammt nicht aus dem Dokument" in german(str(caught.value))
    with monkeypatch.context() as m:            # stored before the rule
        m.setattr(flownotes, "origin_problems", lambda articles, body: [])
        n["texts"].save("kosten", text, actor="jutta")
    (problem,) = n["texts"].problems("kosten")
    assert problem["code"] == "quote_other_source" and problem["claim"] == wrong and problem["position"]
    assert "stammt nicht aus dem Dokument" in german(
        n["texts"]._changed_since(n["texts"]._raw_version("kosten"), {}))


def test_n1_a_quote_of_its_own_source_hangs_there(n):
    right = claim(n, "papier", "Wir halten den Deckel für zu niedrig.")
    n["texts"].save("kosten", body(n).replace(f"[Papier]({PAPER})", f"[Papier]({PAPER}) [[A{right}]]"), actor="jutta")
    assert hanging(n) == {2: (right,)} and Articles(KnowledgeStore(n["ctx"], AUTH)).problems("kosten") == []


def test_n1_the_official_address_and_the_one_of_a_case_name_the_document_too(n):
    ctx, linked = n["ctx"], keep(n["ctx"], "Die Rede im Wortlaut.", "https://example.org/datei")
    official = keep(ctx, "Der amtliche Wortlaut.", "https://example.org/kopie", metadata={"official_link": "https://example.org/fehlt"})
    CaseStore(ctx).add("f", linked.sha256, role="source", label="Rede", authority=CONSENT, actor="jutta",
                       link="https://example.org/fehlt", found_by=FoundBy.of("manual"), status="proposed")
    for original, quote in ((linked, "Die Rede"), (official, "Der amtliche")):
        number = n["k"].add_verbatim_claim(sha256=original.sha256, quote=quote, actor="jutta")["claim"]
        line = f"4. [Ohne Dokument](https://example.org/fehlt) [[A{number}]]"
        assert flownotes.origin_problems(n["texts"], f"## Quellen\n\n{line}\n") == []


def test_n1_an_origin_that_cannot_be_checked_is_no_origin(n, monkeypatch):
    text = f"## Quellen\n\n2. [Papier]({PAPER}) [[A{claim(n, 'papier', 'Mehr sagen wir')}]]\n"
    assert flownotes.origin_problems(n["texts"], text) == []

    def broken(*_):
        raise KnowledgeError("weg")
    monkeypatch.setattr(flownotes, "_addresses", broken)
    assert [x["code"] for x in flownotes.origin_problems(n["texts"], text)] == ["quote_other_source"]


def test_n1_a_field_of_a_record_is_no_quote_for_the_address_of_another_field(n):
    record = keep(n["ctx"], json.dumps({"s": [{"t": "Wir wollen den Deckel."}, {"t": "Wir hassen den Deckel."}]}),
                  "https://example.org/r.json", content_type="application/json")
    for at, link in enumerate(("https://example.org/fehlt", "https://example.org/b.pdf")):
        CaseStore(n["ctx"]).add("f", record.sha256, role="source", label=f"P{at}", authority=CONSENT, actor="jutta", link=link,
                                pointer=f"/s/{at}/t", found_by=FoundBy.of("manual"))
    for at, quote, wrong in ((0, "Wir wollen den Deckel.", []), (1, "Wir hassen den Deckel.", ["quote_other_source"])):
        number = n["k"].add_verbatim_claim(sha256=record.sha256, pointer=f"/s/{at}/t", quote=quote, actor="jutta")["claim"]
        text = f"## Quellen\n\n4. [Ohne Dokument](https://example.org/fehlt) [[A{number}]]\n"
        assert [x["code"] for x in flownotes.origin_problems(n["texts"], text)] == wrong


# -- N2: looking up and hanging ---------------------------------------------------------------------------------------------

def test_n2_every_quote_is_said_with_its_page_or_with_why_it_is_missing(n):
    before = count(n)
    notes, items = look(n, (1, FIRST), (1, "  Der Deckel   liegt bei einem Prozent. "), (1, TWICE), (1, TWICE, 2), (3, FIRST, 3),
                        (2, FIRST), (2, "Das steht nirgends geschrieben"), (4, FIRST), (9, FIRST))
    said = [i.said for i in items]
    assert said[:2] == ["", ""] and [i.found_page for i in items[:2]] == [2, 2]
    assert said[2] == "steht auf mehreren Seiten (1, 2); nenne die Seite" and said[3] == "" and items[3].found_page == 2
    assert said[4] == "steht nicht auf Seite 3, sondern auf Seite 2"
    assert said[5] == "steht so nicht im gespeicherten Dokument; es steht im Dokument der Fußnote 1, 3"
    assert said[6] == "steht so nicht im gespeicherten Dokument"
    assert said[7] == "unter dieser Adresse ist kein Dokument gespeichert"
    assert said[8] == "diese Nummer steht nicht im Quellenverzeichnis"
    report = notes.report(items)
    assert "9 Zitate, 3 gefunden, 6 nicht" in report and "Fußnoten ohne Zitat: 2, 3, 4" in report and FIRST not in report
    assert count(n) == before and n["texts"].version("kosten")["number"] == 2


def test_n2_the_quote_that_was_meant_is_taken_not_the_first_place(n):
    hang(n, (1, TWICE, 2))
    (number,), = hanging(n).values()
    (evidence,) = n["k"].evidence(number)
    assert evidence["page"] == 2 and evidence["char_start"] == LAW_TEXT.rindex(TWICE)


def test_n2_the_text_stays_and_the_same_quote_is_one_claim(n):
    text, before = body(n), count(n)
    made = hang(n, (1, FIRST), (3, SECOND), (3, FIRST, 2))
    assert made["origin"] == "imported" and made["source_name"] == flownotes.SOURCE_NAME and made["status"] == "draft"
    found = hanging(n)
    assert set(found) == {1, 3} and found[1][0] in found[3] and count(n) == before + 2
    first, seo = flowtext.split_seo(body(n))
    assert flowtext.with_seo(flowown.without_quotes(first), seo) == text
    assert hang(n, (1, FIRST))["unchanged"] and count(n) == before + 2
    assert n["texts"].own_text("kosten") == n["texts"].own_text("kosten", 2)          # nothing of it is hers


def test_n2_a_claim_belongs_to_the_case_only_where_the_document_is_confirmed_there(n):
    CaseStore(n["ctx"]).add("f", n["gesetz"].sha256, role="source", label="Gesetz", authority=CONSENT, actor="jutta",
                            found_by=FoundBy.of("manual"))
    hang(n, (1, FIRST), (2, "Mehr sagen wir nicht."), case="f")
    found = hanging(n)
    assert [n["k"].claim(found[at][0])["case_name"] or "" for at in (1, 2)] == ["f", ""]


@pytest.mark.parametrize("how", ["blocked", "no_external", "hidden_quote", "hidden_public"])
def test_n2_what_may_not_be_read_is_one_answer(n, how):
    quote = "Mehr sagen wir nicht."
    if how == "blocked":
        version, _ = n["k"].stored_text(n["papier"].sha256, "", TEXT_PREPARE)
        n["k"].block("text_version", version["id"], reason="legal_requirement", actor="jutta")
    elif how == "no_external":
        keep(n["ctx"], PAPER_TEXT, "https://example.org/kopie", restrictions=NO_EXTERNAL)
    elif how == "hidden_quote":
        hidden = claim(n, "papier", "sagen wir nicht")
        n["k"].block("evidence", n["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
    else:
        public = ScopeContext.public(n["root"], rules=RULES, public_providers=frozenset({"dip"}))
        keep(public, PAPER_TEXT, "https://example.org/kopie")
        store = KnowledgeStore(public, CONSENT)
        hidden = store.add_verbatim_claim(sha256=n["papier"].sha256, quote="sagen wir nicht", actor="jutta")["claim"]
        store.block("evidence", store.evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
    before = count(n)
    notes, (item,) = look(n, (2, quote))
    assert item.said == flownotes.NOT_CHECKABLE
    with pytest.raises(ReadingError, match="keines der Zitate"):
        notes.save([item], basis=2, actor="jutta")
    assert count(n) == before and hanging(n) == {}


def hide(n, original, quote):
    n["k"].block("evidence", n["k"].evidence(claim(n, original, quote))[0]["id"], reason="privacy", actor="jutta")


def test_n2_that_another_source_holds_hidden_words_is_not_said(n):
    hide(n, "gesetz", SECOND)
    _, (_, item) = look(n, (1, FIRST), (2, SECOND))
    assert item.said == flownotes.NOT_CHECKABLE


def test_n2_words_that_overlap_a_hidden_place_of_another_source_are_not_said_to_stand_there(n):
    hide(n, "gesetz", "Deckel liegt bei einem Prozent.")
    _, (_, item) = look(n, (3, SECOND), (2, "einem Prozent. Das gilt"))
    assert item.said == flownotes.NOT_THERE


@pytest.mark.parametrize("asked", [(2, SECOND), (3, SECOND), (3, SECOND, 2)])
def test_n2_words_hidden_in_a_third_document_get_the_same_answer_everywhere(n, asked):
    n["drittes"] = keep(n["ctx"], f"Drittes Papier. {SECOND} Ende.", "https://example.org/drittes")
    hide(n, "drittes", SECOND)
    _, (_, item) = look(n, (1, FIRST), asked)
    assert item.said == flownotes.NOT_CHECKABLE


def test_n2_a_quote_too_long_to_store_is_said_before_anything_is_stored(n):
    keep(n["ctx"], "Los. " + "Wort " * 450 + "Ende.", "https://example.org/fehlt")
    _, (good, item) = look(n, (1, FIRST), (4, "Wort " * 450))
    assert not good.said and item.said == "zu lang: höchstens 2000 Zeichen, dieses hat 2249"


def test_n2_the_pdf_is_read_before_the_text_of_the_register(n, monkeypatch):
    record = keep(n["ctx"], json.dumps({"s": "Wir halten den Deckel für zu niedrig. Nur im Register."}),
                  "https://example.org/eintrag.json", content_type="application/json", provider="lobbyregister")
    CaseStore(n["ctx"]).add("f", record.sha256, role="source", label="Eintrag", authority=CONSENT, actor="jutta", link=PAPER,
                            pointer="/s", found_by=FoundBy.of("manual"))
    real = flownotes.Notes._form
    monkeypatch.setattr(flownotes.Notes, "_form", staticmethod(lambda r: "pdf" if real(r) == "plain" else real(r)))
    _, (both, only) = look(n, (2, "Wir halten den Deckel für zu niedrig."), (2, "Nur im Register."))
    assert both.document.sha256 == n["papier"].sha256 and not both.remark
    assert only.document.sha256 == record.sha256 and "nicht im gespeicherten PDF" in only.remark


def test_n2_a_claim_of_a_case_is_not_used_for_a_text_without_one(n):
    CaseStore(n["ctx"]).add("f", n["gesetz"].sha256, role="source", label="Gesetz", authority=CONSENT, actor="jutta",
                            found_by=FoundBy.of("manual"))
    old = claim(n, "gesetz", FIRST, case="f")
    hang(n, (1, FIRST))
    assert old not in hanging(n)[1]


def test_n2_the_answer_counts_from_the_start_of_the_reading(n, monkeypatch):
    given = {}
    monkeypatch.setattr(flownotes, "handed_out", lambda k, text, originals, **more: given.update(more) or text)
    notes, items = look(n, (1, FIRST))
    notes.hand_out(notes.report(items))
    assert given["since"] == notes.since


def test_n2_a_source_whose_name_repeats_hidden_words_is_not_cited(n):
    hide(n, "gesetz", FIRST)
    keep(n["ctx"], "Ein Papier ohne Geheimnis.", "https://example.org/fehlt", metadata={"title": f"Bericht: {FIRST}"})
    _, (item,) = look(n, (4, "Papier ohne Geheimnis"))
    assert item.said == flownotes.NOT_CHECKABLE


def test_n2_a_claim_that_is_no_locked_quote_any_more_is_not_used_again(n, monkeypatch):
    old, real = claim(n, "gesetz", FIRST), Articles._locked_quote
    monkeypatch.setattr(Articles, "_locked_quote", lambda self, number, **more: {"code": "claim_unusable", "problem": "weg"}
                        if number == old else real(self, number, **more))
    hang(n, (1, FIRST))
    assert len(hanging(n)[1]) == 1 and old not in hanging(n)[1]


def test_n2_an_article_that_waits_or_holds_something_blocked_gets_no_quotes(n, monkeypatch):
    notes, items = look(n, (1, FIRST))
    before = count(n)
    with monkeypatch.context() as m:
        m.setattr(Articles, "open_drafts", lambda self, slug: [1])
        with pytest.raises(ReadingError, match="wartet noch ein Vorschlag"):
            notes.save(items, basis=2, actor="jutta")
    assert count(n) == before
    notes.save(items, basis=2, actor="jutta")
    n["k"].block("claim", hanging(n)[1][0], reason="privacy", actor="jutta")
    with pytest.raises(ReadingError, match="gesperrte Stelle"):
        look(n, (1, FIRST))


def test_n2_what_may_not_be_passed_on_is_named_and_not_hung(n, monkeypatch):
    monkeypatch.setattr(Exporter, "_passable", lambda self, sha: ("not settled", None))
    _, (item,) = look(n, (2, "Mehr sagen wir nicht."))
    assert item.said == "die Quelle darf nicht weitergegeben werden"


def test_n2_the_answer_is_decided_and_recorded_before_it_is_given(n):
    before = len(runs(n))
    notes, items = look(n, (1, FIRST), (2, "Das steht nirgends geschrieben"))
    text = notes.report(items)
    assert notes.hand_out(text) == text
    record = max(runs(n), key=lambda r: json.dumps(r).count("transmission"))
    assert len(runs(n)) == before + 1 and record["requests"]


def test_n2_a_quote_hidden_since_the_reading_stops_the_answer(n):
    hidden = claim(n, "papier", "Mehr sagen wir")
    notes, items = look(n, (1, FIRST), (2, "Wir halten den Deckel"))
    n["k"].block("evidence", n["k"].evidence(hidden)[0]["id"], reason="privacy", actor="jutta")
    with pytest.raises(ReadingError):
        notes.hand_out(notes.report(items))


def test_n2_nothing_is_stored_on_another_version(n):
    before = count(n)
    notes, items = look(n, (1, FIRST))
    with pytest.raises(ReadingError, match="Version 2"):
        notes.save(items, basis=1, actor="jutta")
    n["texts"].save("kosten", body(n).replace("Das endet bald.", "Das endet sehr bald."), actor="jutta")
    assert count(n) == before
    with pytest.raises(KnowledgeError):
        notes.save(items, basis=2, actor="jutta")
    assert hanging(n) == {}


@pytest.mark.parametrize("data", [None, {}, [], [{"nummer": "1", "zitat": "zwei Worte"}], [{"nummer": 1, "zitat": "eins"}],
                                  [{"nummer": True, "zitat": "zwei Worte"}], [{"nummer": 1, "zitat": "zwei Worte", "seite": 0}],
                                  [{"nummer": 1, "zitat": "zwei Worte", "quelle": "x"}]])
def test_n2_a_file_of_another_form_is_refused(data):
    with pytest.raises(ReadingError):
        flownotes.items_of(data)


def run(n, tmp_path, *more, consent=True) -> int:
    path = tmp_path / "zitate.json"
    path.write_text(json.dumps([{"nummer": 1, "zitat": FIRST}, {"nummer": 4, "zitat": FIRST}]))
    return lesung_cli.main(["zitate", "kosten", str(path), *(["--extern-erlauben"] if consent else []), "--store", str(n["root"]),
                            "--workspace", "fall", "--actor", "jutta", *more])


def test_n2_the_command_looks_first_and_stores_only_when_told(n, tmp_path, capsys):
    assert run(n, tmp_path, consent=False) == cli_common.USAGE and "--extern-erlauben" in capsys.readouterr().err
    assert run(n, tmp_path) == cli_common.INTEGRITY         # one of them is missing
    out = capsys.readouterr().out
    assert "2 Zitate, 1 gefunden, 1 nicht" in out and "Gespeichert" not in out and hanging(n) == {}
    for half in (("--speichern",), ("--artikel-version", "2")):
        assert run(n, tmp_path, *half) == cli_common.USAGE and "zusammen" in capsys.readouterr().err
    assert run(n, tmp_path, "--speichern", "--artikel-version", "2") == cli_common.INTEGRITY
    assert "Gespeichert als Version 3" in capsys.readouterr().out and set(hanging(n)) == {1}


# -- N3, N4: the pages ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def h(n):
    hang(n, (1, FIRST), (1, TWICE, 2), (2, "Mehr sagen wir nicht."))
    return n


def test_n4_no_page_shows_a_mark_and_the_list_counts_the_quotes(h):
    page = h["c"].get(HERE).text
    assert 'data-belege="1:2 2:1"' in page and "[[A" not in page.split("Schreibweise")[0]
    read = h["c"].get(f"{HERE}?ansicht=lesen").text
    assert "2 Zitate" in shown(read) and "1 Zitat " in shown(read) and "[[A" not in read
    assert read.count("/zitat/1?fussnote=seite") == 2 and f'href="{LAW}#page=3"' in read      # the third has none: as before
    printed = h["c"].get(f"{HERE}?ansicht=druck").text
    assert "[[A" not in printed and not re.search(r"\bA\d+\b", shown(printed))


def test_n4_a_note_shows_its_quotes_with_what_stands_around_them(h):
    for way in ("fenster", "seite"):
        words = " ".join(shown(h["c"].get(f"{HERE}/zitat/1?fussnote={way}").text).split())
        assert FIRST in words and TWICE in words and "Seite 2" in words and "prüft das Programm nicht" in words
        assert not re.search(r"\bA\d+\b", words)
    assert "kein Zitat gespeichert" in shown(h["c"].get(f"{HERE}/zitat/4?fussnote=fenster").text)
    assert "steht nicht im Quellenverzeichnis" in shown(h["c"].get(f"{HERE}/zitat/77?fussnote=fenster").text)
    number = hanging(h)[1][0]
    assert f"A{number}" in shown(h["c"].get(f"{HERE}/zitat/{number}").text)      # the window of a locked quote is as it was


def test_n4_a_hidden_quote_is_not_shown_behind_its_note(h):
    number = hanging(h)[2][0]
    h["k"].block("evidence", h["k"].evidence(number)[0]["id"], reason="privacy", actor="jutta")
    for page in (HERE, f"{HERE}?ansicht=lesen", f"{HERE}/zitat/2?fussnote=fenster"):
        assert "Mehr sagen wir nicht" not in h["c"].get(page).text


def test_n4_a_quote_hidden_in_another_document_is_not_shown_behind_its_note_either(h):
    h["zweites"] = keep(h["ctx"], "Anderswo steht auch: Mehr sagen wir nicht. Und Schluss.", "https://example.org/zweites")
    hide(h, "zweites", "Mehr sagen wir nicht.")
    assert "Mehr sagen wir nicht" not in h["c"].get(f"{HERE}/zitat/2?fussnote=fenster").text


def test_n4_two_sources_of_one_name_and_address_show_their_own_quotes(h):
    h["texts"].save("kosten", body(h).replace(f"3. [Gesetz, PDF-Seite 3]({LAW}#page=3)", f"3. [Gesetz, PDF-Seite 2]({LAW}#page=2)")
                    .replace(f"[3]({LAW}#page=3)", f"[3]({LAW}#page=2)"), actor="jutta")
    read = h["c"].get(f"{HERE}?ansicht=lesen").text
    items = {number: "belege" in rest for number, rest in re.findall(r'<li value="(\d+)">(.*?)</li>', read, re.S)}
    assert items == {"1": True, "2": True, "3": False, "4": False}


def test_n3_saving_the_page_keeps_every_quote(h):
    before = hanging(h)
    text = shown(re.search(r'<textarea id="text_0"[^>]*>(.*?)</textarea>', h["c"].get(HERE).text, re.S)[1]).strip("\n")
    assert saved(h).headers["location"].count("nichts%20zu%20speichern") == 1
    answered = saved(h, text_0=text.replace("Der Deckel ist niedrig.", "Der Deckel ist zu niedrig."))
    assert answered.status_code == 303 and hanging(h) == before and "zu niedrig" in body(h)


def test_n3_a_source_taken_out_is_said_with_its_quotes(h):
    text = shown(re.search(r'<textarea id="text_0"[^>]*>(.*?)</textarea>', h["c"].get(HERE).text, re.S)[1]).strip("\n")
    answered = saved(h, text_0=text.replace(f"\n2. [Papier]({PAPER})", "").replace(f"[2]({PAPER})", ""))
    assert "1%20Zitat%20weg" in answered.headers["location"] and set(hanging(h)) == {1}


def test_n3_a_source_changed_beyond_telling_is_refused_and_the_words_stay(h):
    text = shown(re.search(r'<textarea id="text_0"[^>]*>(.*?)</textarea>', h["c"].get(HERE).text, re.S)[1]).strip("\n")
    before = body(h)
    answered = saved(h, text_0=text.replace(PAPER, OTHER) + "\n\nMein neuer Satz.")
    assert answered.status_code == 400 and "Nummer und Adresse" in answered.text and "Mein neuer Satz." in answered.text
    assert body(h) == before


# -- N5: what is blocked --------------------------------------------------------------------------------------------------------

def release(n):
    articles = Articles(KnowledgeStore(n["ctx"], AUTH))
    articles.set_status("kosten", "in_review", actor="jutta")
    articles.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE, licence="cc-by")
    return articles


def block(n, original):
    version, _ = n["k"].stored_text(n[original].sha256, "", TEXT_PREPARE)
    n["k"].block("text_version", version["id"], reason="legal_requirement", actor="jutta")


def test_n5_a_blocked_document_of_no_case_stops_the_release(n):
    block(n, "papier")
    with pytest.raises(KnowledgeError) as caught:
        release(n)
    assert "Dokument hinter der Quelle 2 ist gesperrt" in german(str(caught.value))
    assert Articles(KnowledgeStore(n["ctx"], AUTH)).version("kosten")["status"] != "approved"


@pytest.mark.parametrize("line", ["2. [Papier]({}), abgerufen am 3. Mai 2026", "- [Papier]({})", "2) [Papier]({})",
                                  "2. Papier, [Fundstelle]({})", "2. [Gesetz](" + LAW + ") und [Papier]({})", "Siehe {}.",
                                  "Siehe <{}>", "[{}]({})", "Siehe {}," + LAW, "Siehe {};" + LAW, "Siehe {}…", "| Papier | {}|",
                                  "Papier, " + PAPER.removeprefix("https://"),
                                  "Siehe »{}«.", "Siehe {}–dort.", "Siehe `{}`.",
                                  "Siehe {}**jetzt**", "[{}](" + LAW + ")"])
def test_n5_an_address_on_a_line_of_another_form_counts_too(n, line, tmp_path):
    text = body(n).replace(f"2. [Papier]({PAPER})", line.replace("{}", PAPER)).replace(f"[2]({PAPER})", "")
    n["texts"].save("kosten", text, actor="jutta")
    articles = release(n)
    Packages(articles).export("kosten", tmp_path / "vorher", purpose=PURPOSE, actor="jutta")
    block(n, "papier")
    assert "gesperrt" in " ".join(german(x) for x in Packages(articles).exports("kosten")[0]["affected"])
    (problem,) = articles.problems("kosten")
    assert problem["code"] == "note_source_blocked" and "Internetadresse, deren Dokument gesperrt ist" in german(problem["problem"])
    with pytest.raises(ExportError):
        Packages(articles).export("kosten", tmp_path / "nachher", purpose=PURPOSE, actor="jutta")


def test_n5_a_link_in_the_text_and_an_address_with_a_stroke_count_too(n):
    n["strich"] = keep(n["ctx"], "Gesperrtes Papier.", "https://example.org/a|b")
    block(n, "strich")
    for text in ("- [Mehr](https://example.org/a|b)", "Mehr steht [hier](https://example.org/a|b).", "| [x](https://example.org/a|b) |",
                 f"Siehe https://example.org/a|b[7]({LAW}#page=2).",
                 f"## Quellen\n\n1. [Gesetz]({LAW})\n\n### Weitere\n\n5. [Mehr](https://example.org/a|b), Mai"):
        assert [x["code"] for x in flownotes.source_problems(n["texts"], f"# T\n\n{text}\n")] == ["note_source_blocked"]


def test_n5_a_link_leads_only_where_it_leads(n):
    n["kurz"] = keep(n["ctx"], "Gesperrtes Papier.", "https://example.org/teil")
    block(n, "kurz")
    for url in ("https://example.org/teil,12", "https://web.archive.org/web/2020/https://example.org/teil"):
        assert flownotes.source_problems(n["texts"], f"[x]({url}) und [1]({url})\n\n## Quellen\n\n1. [x]({url})\n") == []


def test_n5_cases_that_cannot_be_read_stop_the_text(n, monkeypatch):
    text = f"## Quellen\n\n2. [Papier]({PAPER}) [[A{claim(n, 'papier', 'Mehr sagen wir')}]]\n"

    def broken(self):
        raise CaseError("weg")
    monkeypatch.setattr(CaseStore, "linked", broken)
    assert [x["code"] for x in flownotes.source_problems(n["texts"], text)] == ["note_source_unchecked"]
    assert [x["code"] for x in flownotes.origin_problems(n["texts"], text)] == ["quote_other_source"]


def test_n5_an_address_with_brackets_and_a_note_without_a_line_count_too(n):
    url = "https://example.org/wiki/Deckel_(Recht)"
    n["klammer"] = keep(n["ctx"], "Gesperrtes Papier.", url)
    block(n, "klammer")
    block(n, "anderes")
    text = f"Satz.[9]({OTHER})\n\n## Quellen\n\n1. [Deckel]({url})\n2. [Gesetz]({LAW})\n"
    assert [x["code"] for x in flownotes.source_problems(n["texts"], text)] == ["note_source_blocked"] * 2


def test_n5_a_document_that_may_not_be_passed_on_stops_the_release(n):
    keep(n["ctx"], "Ein internes Papier.", "https://example.org/fehlt", provider=LOCAL_FILE)
    (problem,) = Articles(KnowledgeStore(n["ctx"], AUTH)).problems("kosten")
    assert problem["code"] == "note_source_not_passable" and problem["note"] == 4
    assert "Quelle 4 darf nicht weitergegeben werden" in german(problem["problem"])


def test_n5_a_block_set_after_the_release_ends_it_and_stops_the_package(n, tmp_path):
    articles = release(n)
    block(n, "papier")
    assert not articles.approval("kosten", 2)["holds"]
    with pytest.raises(ExportError) as caught:
        Packages(articles).export("kosten", tmp_path / "paket", purpose=PURPOSE, actor="jutta")
    assert "eine Quelle ist gesperrt: Fußnote 2" in " ".join(german(o) for o in caught.value.obstacles)
    assert not (tmp_path / "paket").exists()


def test_n5_a_block_set_in_the_last_moment_stops_the_release(n):
    articles = Articles(KnowledgeStore(n["ctx"], AUTH))
    version = articles._raw_version("kosten")
    assert articles._changed_since(version, {}) is None
    block(n, "papier")
    assert "Quelle 2 ist gesperrt" in german(articles._changed_since(version, {}))


def test_n5_documents_that_cannot_be_checked_stop_the_release(n, monkeypatch):
    def broken(*_, **__):
        raise OSError("weg")
    monkeypatch.setattr(flownotes, "held", broken)
    (problem,) = Articles(KnowledgeStore(n["ctx"], AUTH)).problems("kosten")
    assert problem["code"] == "note_source_unchecked" and "nicht prüfen" in german(problem["problem"])


def test_n5_a_block_after_the_package_is_reported(n, tmp_path):
    articles = release(n)
    Packages(articles).export("kosten", tmp_path / "paket", purpose=PURPOSE, actor="jutta")
    block(n, "papier")
    (listed,) = Packages(articles).exports("kosten")
    assert "gesperrt" in " ".join(german(x) for x in listed["affected"])


# -- N6: the package --------------------------------------------------------------------------------------------------------------

def test_n6_the_package_holds_the_quotes_at_their_source(h, tmp_path):
    for name, day in (("gesetz", "2026-05-18"), ("papier", "2026-06-01")):
        CaseStore(h["ctx"]).add("f", h[name].sha256, role="source", label=name, authority=CONSENT, actor="jutta",
                                found_by=FoundBy.of("manual", date=day))
    Packages(release(h)).export("kosten", tmp_path / "paket", purpose=PURPOSE, actor="jutta")
    text = (tmp_path / "paket" / "paket.json").read_text()
    rows = {row["nummer"]: row for row in json.loads(text)["quellen"]}
    law, paper = h["gesetz"].sha256, h["papier"].sha256
    assert "[[A" not in text and set(rows) == {1, 2, 3, 4}
    assert rows[1]["belege"] == [{"wortlaut": q, "seite": 2, "datum": "2026-05-18", "original_sha256": law} for q in (FIRST, TWICE)]
    assert rows[2]["belege"] == [{"wortlaut": "Mehr sagen wir nicht.", "seite": None, "datum": None, "original_sha256": paper}]
    assert rows[3]["belege"] == [] and rows[3]["original_sha256"] == law            # stored in no case, but under this address
    assert rows[4]["original_sha256"] is None


def test_n6_a_quote_from_research_and_from_a_mark_is_one(h, monkeypatch):
    packages, real = Packages(Articles(KnowledgeStore(h["ctx"], AUTH))), Packages._research
    at, sha = LAW_TEXT.index(FIRST), h["gesetz"].sha256
    text = f"{sha[:12]}-{h['k'].stored_text(sha, '', TEXT_PREPARE)[0]['sha256'][:12]}"
    same = {"wortlaut": FIRST, "seite": 2, "datum": "2026-01-01", "original_sha256": sha}
    other = {"wortlaut": SECOND, "seite": 3, "datum": None, "original_sha256": sha}

    def research(self, *given):
        found = real(self, *given)
        return {**found, "quotes": {1: [((text, at, at + len(FIRST)), same),
                                        ((text, LAW_TEXT.index(SECOND), len(LAW_TEXT)), other)]}}
    monkeypatch.setattr(Packages, "_research", research)
    row = packages.preflight("kosten", purpose=PURPOSE)["package"]["rows"][1]
    assert [q["wortlaut"] for q in row["belege"]] == [FIRST, TWICE, SECOND]


def packaged(n) -> dict[int, dict]:
    return Packages(Articles(KnowledgeStore(n["ctx"], AUTH))).preflight("kosten", purpose=PURPOSE)["package"]["rows"]


@pytest.mark.parametrize("way", ["http", "elsewhere", "link", "fetched"])
def test_n6_a_paper_of_the_register_has_no_day_however_it_is_named(n, way):
    """Written with http, cited where its author put it up, or linked in a case only."""
    address = PAPER.replace("https:", "http:") if way == "http" else "https://example.org/verband.pdf"
    text, sha, provider = "Ein Papier des Verbands.", "", "lobbyregister" if way == "elsewhere" else "dip"
    if way == "http":
        sha, text = n["papier"].sha256, "Mehr sagen wir nicht."
    else:
        sha = keep(n["ctx"], text, address, provider=provider, metadata={"date": "2026-06-01"}).sha256
    if way == "fetched":            # by another connector, from the register as well
        keep(n["ctx"], text, PAPER + "x")
    CaseStore(n["ctx"]).add("f", sha, role="source", label="P", authority=CONSENT, actor="jutta",
                            link=PAPER if way == "link" else "", found_by=FoundBy.of("manual", date="2026-06-01"))
    n["texts"].save("kosten", body(n).replace(PAPER, address), actor="jutta")
    hang(n, (2, text))
    assert [q["datum"] for q in packaged(n)[2]["belege"]] == [None]
    if way == "elsewhere":
        assert "1.6.2026" not in shown(n["c"].get(f"{HERE}/zitat/2?fussnote=fenster").text)


def test_n6_the_day_of_every_other_document_is_shown(n):
    keep(n["ctx"], "Ein Papier mit Datum.", "https://example.org/fehlt", metadata={"date": "2026-06-01"})
    hang(n, (4, "Ein Papier mit Datum."))
    assert "1.6.2026" in shown(n["c"].get(f"{HERE}/zitat/4?fussnote=fenster").text)


def test_n6_quotes_of_two_fields_are_two_and_the_same_words_on_one_page_are_one(n, monkeypatch):
    record = keep(n["ctx"], json.dumps({"s": [{"t": "Wir wollen den Deckel."}, {"t": "Wir hassen den Deckel. Wir hassen den Deckel."}]}),
                  "https://example.org/r.json", content_type="application/json")
    for at in (0, 1):
        CaseStore(n["ctx"]).add("f", record.sha256, role="source", label=f"P{at}", authority=CONSENT, actor="jutta",
                                link="https://example.org/fehlt", pointer=f"/s/{at}/t", found_by=FoundBy.of("manual"))
    hang(n, (4, "Wir wollen den Deckel."), (4, "Wir hassen den Deckel."))
    real = Packages._research

    def research(self, *given):
        again = {"wortlaut": "Wir hassen den Deckel.", "seite": None, "datum": None, "original_sha256": record.sha256}
        return {**real(self, *given), "quotes": {4: [(("x", 23, 45), again)]}}
    monkeypatch.setattr(Packages, "_research", research)
    assert [q["wortlaut"] for q in packaged(n)[4]["belege"]] == ["Wir wollen den Deckel.", "Wir hassen den Deckel."]


def test_n6_the_day_is_that_of_the_field_the_quote_comes_from(n):
    record = keep(n["ctx"], json.dumps({"s": [{"t": "Wir wollen den Deckel."}, {"t": "Wir hassen den Deckel."}]}),
                  "https://example.org/r.json", content_type="application/json")
    for at, link, day in ((0, "https://example.org/a.pdf", "2020-01-01"), (1, "https://example.org/fehlt", "2026-05-05")):
        CaseStore(n["ctx"]).add("f", record.sha256, role="source", label=f"P{at}", authority=CONSENT, actor="jutta", link=link,
                                pointer=f"/s/{at}/t", found_by=FoundBy.of("manual", date=day))
    hang(n, (4, "Wir hassen den Deckel."))
    assert [q["datum"] for q in packaged(n)[4]["belege"]] == ["2026-05-05"]

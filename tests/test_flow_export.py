"""The released package of a flowing text for the public site (ADR-082, addendum of 29.12.2026).

P1 it holds what a person released, in parts, with every note at its source; P2 no release, no package; P3 nothing goes
out while anything it rests on is blocked or hidden, also behind a note no claim names; P4 what a reader could not use
stops it; P5 a picture that could run or load something, or says something hidden, does not go out; P6 a block set while it
is made stops it, and one set later is reported; P7 the button makes it and nothing is published."""

import json
import re
import time

import pytest

from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.data import protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import MANIFEST, WorkspaceRegistry
from open_intelligence.knowledge import flowblocks, flowexport
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.export import FLOW_NO_EXPORT, Exporter, ExportError, verify_files
from open_intelligence.knowledge.flowexport import Packages, parts, picture_words
from open_intelligence.knowledge.lesung_ansicht import View
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.editor import PURPOSE
from open_intelligence.redaktion.messages import german

from test_asking import a  # noqa: F401
from test_flow_article import BODY, HERE, MINE, extended, ordered, t, write  # noqa: F401
from test_lesung import CONSENT, SECRET, s  # noqa: F401
from test_lesung_redaktion import DEMAND, d, hide_quote  # noqa: F401
from test_flowtext import AUTH
from test_redaktion import post
from test_redaktion_library import shown

LETTER = "https://example.org/brief.pdf"
SEO = {"titel": "Kosten", "beschreibung": "Was es kostet.", "adresse": "kosten"}
OTHER = "Inländische Fonds begrüßen wir"
SVG = '<svg xmlns="http://www.w3.org/2000/svg"><title>Weg</title><text x="1">Der Weg</text></svg>'


@pytest.fixture
def linked(t, monkeypatch):  # noqa: F811
    """The letter has a public address, and the article "kosten" a sentence of hers and a picture in its folder."""
    real = View._address
    monkeypatch.setattr(View, "_address", lambda self, e: (f"{LETTER}#page=2", "Brief, PDF-Seite 2")
                        if self.documents[e["kennung"]].sha256 == t["letter"].sha256 else real(self, e))
    documents = flowexport.marks_module.documents

    def with_link(ctx, case):
        return {key: {**m, "link": LETTER} if m["sha256"] == t["letter"].sha256 else m
                for key, m in documents(ctx, case).items()}
    monkeypatch.setattr(flowexport.marks_module, "documents", with_link)
    write(t)
    t["folder"] = t["orders"].folder.parent.parent / "bilder" / t["orders"].folder.name
    t["folder"].mkdir(parents=True)
    (t["folder"] / "weg.svg").write_text(SVG)
    return t


@pytest.fixture
def p(linked):
    """With a taken research result: a locked quote and a note."""
    t = linked  # noqa: F811
    order = ordered(t)
    extended(t, order)
    view = View(KnowledgeStore(t["ctx"], CONSENT), t["orders"].result(order))
    view.into_article(t["orders"], actor="jutta")
    change(t, lambda body: body.replace("## Der Deckel", "![Der Weg](bild:weg.svg)\n\n## Der Deckel"), seo=SEO)
    return t


@pytest.fixture
def by_hand(linked):
    """A note to the letter that a person wrote: no research order, no quote kept."""
    change(linked, lambda b: b.replace("dritter Satz der KI.", f"dritter Satz der KI.[2]({LETTER}#page=2)").rstrip()
           + f"\n2. [Brief, PDF-Seite 2]({LETTER}#page=2)\n", seo=SEO)
    return linked


def change(t, how, *, seo=None) -> None:
    from open_intelligence.knowledge import flowtext
    text, kept = flowtext.split_seo(t["texts"].shown("kosten")[0]["body"])
    t["texts"].save("kosten", flowtext.with_seo(how(text), kept if seo is None else seo), actor="jutta")


def released(t) -> None:
    articles = Articles(KnowledgeStore(t["ctx"], AUTH))
    articles.set_status("kosten", "in_review", actor="jutta")
    articles.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE, licence="cc-by")


def seen(page: str) -> str:
    return re.search(r'name="bilder" value="([^"]*)"', page)[1]


def packages(t) -> Packages:
    return Packages(Articles(KnowledgeStore(t["ctx"], AUTH)))


def export(t, tmp_path, name="paket", **given):
    return packages(t).export("kosten", tmp_path / name, purpose=PURPOSE, actor="jutta", **given)


def refused(t, tmp_path) -> str:
    with pytest.raises((ExportError, StoreError)) as caught:
        export(t, tmp_path)
    assert not (tmp_path / "paket").exists() and Exporter(t["texts"]).exports("kosten") == []
    return " ".join(german(o) for o in getattr(caught.value, "obstacles", [str(caught.value)]))


def checked(t) -> str:
    return " ".join(german(o) for o in packages(t).preflight("kosten", purpose=PURPOSE)["obstacles"])


# -- P1, P2 ------------------------------------------------------------------------------------------------------------

def test_p1_the_package_holds_the_released_text_with_every_note_at_its_source(p, tmp_path):
    released(p)
    out = export(p, tmp_path)
    folder = tmp_path / "paket"
    assert sorted(str(f.relative_to(folder)) for f in folder.rglob("*") if f.is_file()) == \
        ["bilder/weg.svg", "manifest.json", "paket.json"]
    found = json.loads((folder / "paket.json").read_text())
    assert found["format"] == "open-intelligence/denkgut-paket/v1" and found["titel"] == "Kosten" and found["seo"] == SEO
    text = json.dumps(found["inhalt"], ensure_ascii=False)
    assert MINE in text and "[[A" not in text and "ziel" not in text and "Suchtitel" not in text and "## " not in text
    assert [b["art"] for b in found["inhalt"]] == \
        ["absatz", "tabelle", "bild", "ueberschrift", "absatz", "zitat", "absatz"]
    mark = found["inhalt"][5]["zitat"]
    assert found["zitate"][mark]["wortlaut"] == DEMAND and found["zitate"][mark]["original_sha256"] == p["letter"].sha256
    assert found["inhalt"][4]["inhalt"][1] == {"quelle": 2}
    first, second = found["quellen"]
    assert (first["nummer"], first["seite"], first["belege"], first["original_sha256"]) == (1, "3", [], None)
    assert (second["nummer"], second["seite"], second["original_sha256"]) == (2, "2", p["letter"].sha256)
    assert [b["wortlaut"] for b in second["belege"]] == [DEMAND]
    assert found["bilder"][0]["datei"] == "bilder/weg.svg" == found["inhalt"][2]["datei"]
    assert any("Ohne gespeichertes Zitat" in h and h.endswith("Fußnote 1.") for h in out["hints"])
    manifest = json.loads((folder / "manifest.json").read_text())
    assert verify_files(folder, manifest) == [] and "review of single sentences" in manifest["preflight"]["checks"][0]
    assert "Fußnote 2" in next(s for s in manifest["sources"] if s["sha256"] == p["letter"].sha256)["used_by"]
    # what she must decide about herself stays out of what a page is made of
    assert "Claude" not in json.dumps(found, ensure_ascii=False)
    assert Exporter(Articles(KnowledgeStore(p["ctx"], AUTH))).exports("kosten")[0]["holds"]


def test_p1_the_parts_are_what_the_page_shows():
    from open_intelligence.redaktion.orders import _with_claims, as_html

    def html(pieces):
        out = ""
        for x in pieces:
            if "quelle" in x:
                out += str(x["quelle"])
                continue
            out += x["zitat"] if "zitat" in x else x["text"]
        return out
    text = ("## A **b**\n\nSatz *kursiv* und ***beides***, 2*3*4.[1](https://e.org/a) [mehr](https://e.org/b) [[A3]]\n\n- eins\n"
            "  weiter\n- zwei\n\n1. x\n2. y\n\n| K | L |\n|---|---|\n| 1 | <b>2</b> |\n\nBeschlossen am\n25. Juni 2026 dort.\n")
    found, wrong = parts(text)
    assert wrong == [] and [b["art"] for b in found] == ["ueberschrift", "absatz", "liste", "liste", "tabelle", "absatz"]
    words = [html(b["inhalt"]) if "inhalt" in b else " ".join(html(x) for x in b["punkte"]) if "punkte" in b else
             " ".join(html(c) for row in b["zeilen"] for c in row) for b in found]
    page = shown(re.sub(r"</?(?:strong|em|a|sup)\b[^>]*>", "", str(as_html(text, _with_claims))))
    assert " ".join(re.sub(r"<(?!/?b>)[^>]*>", " ", page).split()) == " ".join(" ".join(words).split())
    assert flowblocks.runs("***x***") == [("x", True, True)]


def test_p1_an_interview_and_her_opinion_are_named_as_such(t, tmp_path):  # noqa: F811
    t["texts"].create("rede", title="Rede", actor="jutta", flow="kommentar",
                      body="# Rede\n\nSie sagte:\n\n> Das ist zu teuer.\n> — Kim Muster, 2026-12-01\n\n## Angaben für Suchmaschinen"
                           "\n\n- Suchtitel: Rede\n- Kurzbeschreibung: Eine Rede.\n- Adresse: rede\n")
    articles = Articles(KnowledgeStore(t["ctx"], AUTH))
    articles.set_status("rede", "in_review", actor="jutta")
    articles.set_status("rede", "approved", actor="jutta", purpose=PURPOSE, licence="cc-by")
    Packages(articles).export("rede", tmp_path / "rede", purpose=PURPOSE, actor="jutta")
    found = json.loads((tmp_path / "rede" / "paket.json").read_text())
    assert found["inhalt"][1] == {"art": "gespraech", "zeilen": [[{"text": "Das ist zu teuer."}]], "name": "Kim Muster",
                                  "datum": "2026-12-01"}
    assert found["meinung"] == "Meinung der Autorin" and found["quellen"] == []


def test_p2_without_her_release_there_is_no_package(p, tmp_path):
    assert "freigegeben" in refused(p, tmp_path)
    released(p)
    write(p, MINE, MINE + " Und mehr.")         # a new version is a draft again
    assert "freigegeben" in refused(p, tmp_path)


def test_p2_the_released_page_of_an_ordinary_article_stays_closed_to_it_and_the_package_to_others(p, tmp_path):
    released(p)
    articles = Articles(KnowledgeStore(p["ctx"], AUTH))
    with pytest.raises(ExportError, match="cannot be exported or previewed yet"):
        Exporter(articles).export("kosten", tmp_path / "seite", purpose=PURPOSE, actor="jutta")
    assert Exporter(articles).preflight("kosten", purpose=PURPOSE)["obstacles"] == [FLOW_NO_EXPORT]
    articles.create("alt", title="Alt", actor="jutta")
    articles.save("alt", "# Alt\n\nText. {: .einordnung}\n", actor="jutta")
    with pytest.raises(KnowledgeError, match="nur ein Fließtext"):
        Packages(articles).preflight("alt", purpose=PURPOSE)
    with pytest.raises(StoreError, match="only a flowing text"):
        articles.package_subject("alt", 1, purpose=PURPOSE, originals=[])


# -- P3, P6: blocks -----------------------------------------------------------------------------------------------------

def test_p1_a_page_added_to_a_name_by_hand_keeps_the_quote_at_its_source():
    """A register text has no pages; the page a person adds to the line must not cost it its quote."""
    def rows(*names):
        return {at: {"adresse": "https://register.example/a.pdf", "bezeichnung": name} for at, name in enumerate(names, 1)}
    number = lambda names, label="Verband: SG1": flowexport._number_of(rows(*names), "https://register.example/a.pdf", label)
    assert number(["Verband, PDF-Seite 18", "Verband: SG1, PDF-Seite 5"]) == 2
    assert number(["Verband, PDF-Seite 18", "Verband: SG1, PDF-Seite 2–3"]) == 2
    assert number(["Verband: SG1, PDF-Seite 5", "Verband: SG1"]) == 2                       # the exact name first
    assert number(["Verband: SG1, PDF-Seite 5", "Verband: SG1, PDF-Seite 7"]) is None       # one of two: not guessed
    assert number(["Verband: SG10, PDF-Seite 5", "Verband: SG1 Anlage, PDF-Seite 5"]) is None
    assert number(["Verband: SG1, PDF-Seite 5", "Verband"], "Verband: SG1, PDF-Seite 7") is None


def without_the_locked_quote(p):
    """The note stays, no claim of the text names the letter any more."""
    change(p, lambda body: re.sub(r"\n> \[\[A\d+\]\]\n", "\n", body))


def bar(p):
    """The whole letter is blocked."""
    version = p["k"].text_versions_of(p["letter"].sha256)[0]["id"]
    p["k"].block("text_version", version, reason="legal_requirement", actor="jutta")


def test_p3_a_blocked_document_behind_a_note_stops_the_package(p, tmp_path):
    without_the_locked_quote(p)
    released(p)
    bar(p)
    assert "gesperrt" in refused(p, tmp_path)
    assert checked(p)               # said at once, not only by the decision at the end


def test_p3_a_hidden_quote_behind_a_sentence_stops_the_package(p, tmp_path):
    without_the_locked_quote(p)
    released(p)
    hide_quote(p, "letter", DEMAND)
    said = refused(p, tmp_path)
    assert "inzwischen gesperrt" in said and DEMAND not in said
    assert "inzwischen gesperrt" in checked(p)


def test_p3_a_result_older_than_a_deletion_is_said_so(p):
    """Another document of the case was deleted with its hidden quote: there is no block to lift."""
    from open_intelligence.acquisition.deletion import delete_original
    released(p)
    p["k"].add_verbatim_claim(sha256=p["law"].sha256, quote="Erlaubt sind inländische Fonds.", actor="jutta", case="f")
    hide_quote(p, "law", "Erlaubt sind inländische Fonds.")
    assert "Löschung" not in checked(p)
    assert delete_original(p["ctx"], CONSENT, p["law"].retrieval_id, actor="jutta").complete
    said = checked(p)
    assert "älter als eine Löschung" in said and "hebe die Sperre auf" not in said


def test_p3_a_document_of_a_case_behind_a_note_counts_without_any_research(by_hand, tmp_path):
    released(by_hand)
    assert checked(by_hand) == ""
    bar(by_hand)
    assert "gesperrt" in refused(by_hand, tmp_path)
    assert checked(by_hand)


def test_p3_the_decision_knows_every_original_behind_the_notes(p, tmp_path):
    without_the_locked_quote(p)
    released(p)
    articles = Articles(KnowledgeStore(p["ctx"], AUTH))
    check = Packages(articles).preflight("kosten", purpose=PURPOSE)
    subject = Packages(articles)._subject("kosten", check["version"]["number"], PURPOSE, check)
    subject.shown()
    facts = subject.facts(p["ctx"], AUTH)
    assert p["letter"].sha256 in facts.originals and facts.obstacles == ()


def test_p3_a_source_whose_rules_forbid_passing_it_on_stops_the_package_at_once(p, monkeypatch):
    without_the_locked_quote(p)
    released(p)
    real = Packages._passable
    monkeypatch.setattr(Packages, "_passable", lambda self, sha: ("darf nicht hinaus", None)
                        if sha == p["letter"].sha256 else real(self, sha))
    assert "darf nicht hinaus" in checked(p)


def test_p3_a_source_without_an_address_is_checked_like_every_other(p, monkeypatch, tmp_path):
    """A document without a public address stands in the sentence by its name; nothing in the list leads to it."""
    monkeypatch.setattr(View, "_address", lambda self, e: (None, "Internes Papier"))
    documents = flowexport.marks_module.documents

    def without(ctx, case):
        return {key: {**m, "link": ""} for key, m in documents(ctx, case).items()}
    monkeypatch.setattr(flowexport.marks_module, "documents", without)
    without_the_locked_quote(p)
    released(p)
    export(p, tmp_path)
    manifest = json.loads((tmp_path / "paket" / "manifest.json").read_text())
    assert [s["used_by"] for s in manifest["sources"]] == [["Quelle ohne Webadresse"]] and len(manifest["places"]) == 1
    monkeypatch.setattr(protection, "internal_upload", lambda retrieval: True)
    assert "Original" in checked(p) and "Weitergabe" in checked(p) or "upload" in checked(p).lower()


def test_p3_a_tray_that_was_left_behind_stops_the_package(p, tmp_path):
    released(p)
    p["orders"].folder.rename(tmp_path / "weg")
    assert "fehlt im Ordner der Aufträge" in refused(p, tmp_path)


def test_p3_an_order_that_cannot_be_read_stops_the_package(p, tmp_path):
    released(p)
    next(p["orders"].folder.glob("*/entschieden-1.json")).write_text("kaputt")
    assert "nicht lesbar" in refused(p, tmp_path)


def test_p3_without_a_protection_level_nothing_goes_out_and_no_note_is_looked_up(p, tmp_path, monkeypatch):
    released(p)
    registry = WorkspaceRegistry(p["root"])
    path = registry.path(registry.resolve("fall").workspace_id) / MANIFEST
    path.write_text(json.dumps({k: v for k, v in json.loads(path.read_text()).items() if k != "protection"}))
    monkeypatch.setattr(Packages, "_package", lambda *a: pytest.fail("read on"))
    refused(p, tmp_path)


@pytest.mark.parametrize("what", ["quote", "original"])
def test_p6_a_block_set_while_the_package_is_made_stops_it(p, tmp_path, monkeypatch, what):
    without_the_locked_quote(p)
    released(p)
    real = Packages._contents

    def late(self, *args):
        real(self, *args)
        if what == "quote":
            hide_quote(p, "letter", DEMAND)
        else:
            bar(p)
    monkeypatch.setattr(Packages, "_contents", late)
    refused(p, tmp_path)


def test_p6_a_block_set_later_is_said_of_the_package(p, tmp_path):
    without_the_locked_quote(p)
    released(p)
    export(p, tmp_path)
    exporter = Exporter(Articles(KnowledgeStore(p["ctx"], AUTH)))
    assert exporter.exports("kosten")[0]["holds"]
    hide_quote(p, "letter", DEMAND)
    found = exporter.exports("kosten")[0]
    assert not found["holds"] and any("inzwischen gesperrt" in german(why) for why in found["affected"])
    (tmp_path / "paket").rename(tmp_path / "verschoben")        # also when its files cannot be looked at
    assert any("inzwischen gesperrt" in german(why) for why in exporter.exports("kosten")[0]["affected"])


def test_p6_the_file_finder_leaves_in_a_folder_does_not_break_the_package(p, tmp_path):
    """macOS writes ``.DS_Store`` into every folder looked at in Finder; anything else that was not exported counts."""
    folder = tmp_path / "paket"
    released(p)
    export(p, tmp_path)
    manifest = json.loads((folder / "manifest.json").read_text())
    for at in (folder, folder / "bilder"):
        at.mkdir(exist_ok=True)
        (at / ".DS_Store").write_bytes(b"\0\0\0\1Bud1")
    assert verify_files(folder, manifest) == []
    assert Exporter(Articles(KnowledgeStore(p["ctx"], AUTH))).exports("kosten")[0]["holds"]
    for name in ("ds_store", ".DS_Store.txt", "._paket.json", "bilder/.DS_Store2"):
        (folder / name).write_text("x")
        assert verify_files(folder, manifest) == [f"file not in the manifest: {name}"], name
        (folder / name).unlink()
    (folder / ".DS_Store").unlink()
    (folder / ".DS_Store").symlink_to(folder / "paket.json")
    assert verify_files(folder, manifest) == ["file not in the manifest: .DS_Store"]


def test_p6_a_source_blocked_later_is_said_of_the_package_too(by_hand, tmp_path):
    p = by_hand
    released(p)
    export(p, tmp_path)
    assert json.loads((tmp_path / "paket" / "manifest.json").read_text())["places"] == []
    exporter = Exporter(Articles(KnowledgeStore(p["ctx"], AUTH)))
    assert exporter.exports("kosten")[0]["holds"]
    bar(p)
    found = exporter.exports("kosten")[0]
    assert not found["holds"] and any("Quelle dieses Pakets" in german(why) for why in found["affected"])


def test_p6_wording_of_a_drawing_hidden_later_is_said_of_the_package(p, tmp_path):
    (p["folder"] / "weg.svg").write_text(SVG.replace("Der Weg", OTHER))
    released(p)
    export(p, tmp_path)
    exporter = Exporter(Articles(KnowledgeStore(p["ctx"], AUTH)))
    assert exporter.exports("kosten")[0]["holds"]
    hide_quote(p, "letter", OTHER)
    found = exporter.exports("kosten")[0]
    assert not found["holds"] and any("Quellenangaben oder Bildern" in german(w) for w in found["affected"])


def test_p6_the_last_check_of_every_export_is_asked_too(p, tmp_path, monkeypatch):
    released(p)

    def gone(self, *args):
        raise ExportError(["zuletzt abgelehnt"])
    monkeypatch.setattr(Exporter, "_final_check", gone)
    assert "zuletzt abgelehnt" in refused(p, tmp_path)


def test_p3_a_result_taken_into_a_later_version_does_not_count_for_an_earlier_one(p):
    [(order, number)], lost = p["orders"].taken("kosten", 99)
    assert (number, lost) == (1, 0) and p["orders"].taken("kosten", 3) == ([(order, 1)], 0)
    assert p["orders"].taken("kosten", 2) == ([], 0) and p["orders"].taken("anders", 99) == ([], 0)


def test_p3_cases_that_cannot_be_read_stop_the_package(p, tmp_path, monkeypatch):
    released(p)

    class Broken(CaseStore):
        def list(self):
            raise CaseError("kaputt")
    monkeypatch.setattr(flowexport, "CaseStore", Broken)
    assert "Dokumente der Fälle sind gerade nicht lesbar" in checked(p)


def test_p3_a_covered_name_of_a_source_stops_the_package(p, tmp_path, monkeypatch):
    released(p)
    monkeypatch.setattr(View, "label", lambda self, kennung: flowexport.LABEL_COVERED)
    assert "Bezeichnung der Quelle 2 enthält gesperrten Wortlaut" in refused(p, tmp_path)


# -- P4, P5 ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("how, why", [
    (lambda b: b.replace("[1](https://example.org/gesetz.pdf#page=3)", "[7](https://example.org/gesetz.pdf#page=3)"),
     "Fußnote 7 steht so nicht"),
    (lambda b: b.replace("KI.[1](https://example.org/gesetz.pdf#page=3)", "KI.[1](https://example.org/anders.pdf)"),
     "Fußnote 1 steht so nicht"),
    (lambda b: b.replace("Ein dritter Satz", "{{12}} Ein dritter Satz"), "Marke des Programms"),
    (lambda b: b.replace("2. [Brief", "1. [Brief"), "die Nummer 1 steht zweimal"),
    (lambda b: b.replace("\n2. [Brief", "\n\nSiehe[1](https://example.org/gesetz.pdf#page=3)\n\n2. [Brief"),
     "im Quellenverzeichnis steht eine Fußnote"),
    (lambda b: b.replace("## Quellen", "Siehe (Nr. 12).\n\n## Quellen"),
     "Verweise auf Einträge")])
def test_p4_what_a_reader_could_not_use_stops_the_package(p, tmp_path, how, why):
    change(p, how)
    released(p)
    assert why in refused(p, tmp_path)


@pytest.mark.parametrize("title, seo, picture, why", [
    ("Kosten [[A1]]", {}, "Weg", "im Titel steht noch eine Marke"), ("Kosten[1](https://e.org/a)", {}, "Weg", "im Titel steht ein Link"),
    ("Kosten", {"titel": "Kosten {{12}}"}, "Weg", "(Suchtitel) steht noch eine Marke"),
    ("Kosten", {}, "Weg {{nr 3}}", "in einer Bildbeschreibung steht noch eine Marke")])
def test_p4_a_mark_in_a_plain_field_stops_the_package(p, title, seo, picture, why):
    """These fields go out as they are typed. The article is no released one here: only what is said of the field counts."""
    from open_intelligence.knowledge import flowtext
    raw = {"title": title, "number": 1, "body": flowtext.with_seo(f"# Kosten\n\n![{picture}](bild:weg.svg)\n", {**SEO, **seo})}
    obstacles = []
    packages(p)._package("kosten", raw, {"approval": None, "sources": [], "claims": []}, obstacles, [])
    assert any(why in o for o in obstacles), obstacles


def test_p4_a_title_loses_its_signs(p, tmp_path):
    change(p, lambda b: b.replace("# Kosten", "# *Kosten* 2027", 1))
    released(p)
    export(p, tmp_path)
    assert json.loads((tmp_path / "paket" / "paket.json").read_text())["titel"] == "Kosten 2027"


def test_p4_a_quote_without_proof_is_named():
    assert parts("**fett [[A1]] mehr**[²](https://e.org/a)")[0][0]["inhalt"] == [
        {"text": "fett ", "fett": True}, {"zitat": "A1"}, {"text": " mehr", "fett": True},
        {"text": "²", "adresse": "https://e.org/a"}]
    assert parts("> Einfach so.\n") == ([], ["im Text steht ein Zitat ohne Beleg"])


def test_p4_without_the_fields_for_search_engines_there_is_no_package(p, tmp_path):
    change(p, lambda b: b, seo={"titel": "Kosten"})
    released(p)
    said = refused(p, tmp_path)
    assert "Kurzbeschreibung" in said and "Adresse" in said and "Suchtitel" not in said


@pytest.mark.parametrize("bad", [
    '<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg" onload="x()"/>',
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:x="http://www.w3.org/1999/xlink"><use x:href="https://e.org/a.svg"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect fill="url(https://e.org/a)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>@import "a"</style></svg>',
    '<?xml-stylesheet href="a.css"?><svg xmlns="http://www.w3.org/2000/svg"/>',
    '<g xmlns="http://www.w3.org/2000/svg"/>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect style="fill:\\75rl(https://e.org/a)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect style="fill:image-set(\'https://e.org/a\' 1x)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect cursor="image-set(\'https://e.org/a\' 1x), auto"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect cursor="\\75rl(https://e.org/a), auto"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect filter="\\75rl(https://e.org/a)"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect mask="src(\'https://e.org/a\')"/></svg>',
    '<?xml version="1.0" encoding="utf-7"?><svg xmlns="http://www.w3.org/2000/svg"/>',
    '<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg"/>', "<html/>", "kein Bild"])
def test_p5_a_drawing_that_could_run_or_load_something_is_refused(bad):
    with pytest.raises(ValueError):
        picture_words("a.svg", bad.encode())


def test_p5_the_words_of_a_drawing_are_read_and_another_picture_must_be_one():
    found = picture_words("a.svg", SVG.replace("<text", "<!-- alt --><g aria-label='Name'>frei</g><text").replace(
        "Der Weg", "<tspan>We</tspan><tspan>ge</tspan>").encode())
    assert all(word in found.split() for word in ("Weg", "alt", "Name", "frei", "Wege"))
    with pytest.raises(ValueError):
        picture_words("a.svg", SVG.encode("utf-16"))
    assert picture_words("a.png", b"\x89PNG\r\n\x1a\nx") is None
    with pytest.raises(ValueError):
        picture_words("a.png", b"<html>")


def test_p5_a_drawing_may_use_its_own_parts_and_turn_them():
    drawn = ('<svg xmlns="http://www.w3.org/2000/svg"><g transform="skewX(3) rotate(2)" aria-label="Kosten (in Euro)">'
             '<rect fill="url(#a)" stroke="rgb(1,2,3)" clip-path="url(#b)"/></g></svg>')
    assert "Kosten (in Euro)" in picture_words("a.svg", drawn.encode())


def test_p5_a_picture_changed_after_the_release_does_not_go_out(p, tmp_path):
    released(p)
    assert packages(p).preflight("kosten", purpose=PURPOSE)["obstacles"] == []
    (p["folder"] / "weg.svg").write_text(SVG.replace("Der Weg", "Ein anderer Weg"))
    assert "Bild weg.svg wurde nach der Freigabe geändert" in refused(p, tmp_path)
    page = p["c"].get(HERE).text
    assert "nicht das, mit dem du diese Fassung freigegeben hast" in page and "Für Denkgut ausgeben" not in page
    number = str(p["texts"].version("kosten")["number"])
    assert post(p["c"], f"{HERE}/freigeben", page, basis_version=number, bilder=seen(page), lizenz="cc-by").status_code == 303
    assert "Für Denkgut ausgeben" in p["c"].get(HERE).text and str(p["texts"].version("kosten")["number"]) == number
    export(p, tmp_path)
    assert "Ein anderer Weg" in (tmp_path / "paket" / "bilder" / "weg.svg").read_text()


def test_p5_a_release_from_before_pictures_were_bound_is_asked_again(p, tmp_path, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(flowexport, "picture_sums", lambda body, folder: {})
        released(p)
    assert "gehört noch nicht zu ihr; gib den Artikel neu frei" in refused(p, tmp_path)
    assert "Mit diesem Bild freigeben" in p["c"].get(HERE).text


def test_p5_a_missing_or_unusable_picture_costs_no_release(p, tmp_path):
    released(p)
    articles = Articles(KnowledgeStore(p["ctx"], AUTH))
    articles.set_status("kosten", "approved", actor="jutta", purpose="Weitergabe")
    export(p, tmp_path)
    number = str(p["texts"].version("kosten")["number"])
    drawing = p["folder"] / "weg.svg"
    for change_it, why in ((drawing.unlink, "gibt es nicht"),
                           (lambda: drawing.write_text(SVG.replace("<title>", "<script/><title>")), "nichts zu suchen")):
        change_it()
        page = p["c"].get(HERE).text
        assert why in page and "freigeben</button>" not in page and "Für Denkgut ausgeben" not in page
        assert post(p["c"], f"{HERE}/freigeben", page, basis_version=number).status_code == 400
        assert p["texts"].version("kosten")["status"] == "approved"
        assert Exporter(articles).exports("kosten")[0]["holds"]
    drawing.write_text(SVG.replace("Der Weg", "Neuer Weg"))
    page = p["c"].get(HERE).text
    assert post(p["c"], f"{HERE}/freigeben", page, basis_version=number, bilder=seen(page), lizenz="cc-by").status_code == 303
    assert sorted(a["purpose"] for a in p["texts"].version("kosten")["approvals"]) == sorted(["Weitergabe", PURPOSE])
    with pytest.raises(KnowledgeError, match="already approved"):
        articles.set_status("kosten", "approved", actor="jutta", purpose=PURPOSE, licence="cc-by")


def test_p5_a_picture_changed_since_she_opened_the_page_is_not_released(p):
    page, number = p["c"].get(HERE).text, str(p["texts"].version("kosten")["number"])
    (p["folder"] / "weg.svg").write_text(SVG.replace("Der Weg", "Ein anderer Weg"))
    answer = post(p["c"], f"{HERE}/freigeben", page, basis_version=number, bilder=seen(page), lizenz="cc-by")
    assert answer.status_code == 400 and "seit du die Seite geöffnet hast" in answer.text
    assert p["texts"].version("kosten")["status"] == "draft"


def test_p5_a_text_whose_picture_is_missing_is_not_released(p):
    (p["folder"] / "weg.svg").unlink()
    with pytest.raises(KnowledgeError, match="cannot approve: Bild weg.svg: dieses Bild gibt es nicht"):
        released(p)
    answer = post(p["c"], f"{HERE}/freigeben", p["c"].get(HERE).text,
                  basis_version=str(p["texts"].version("kosten")["number"]))
    assert answer.status_code == 400 and "Freigabe nicht möglich: Bild weg.svg" in answer.text


def test_p5_hidden_wording_in_a_drawing_stops_the_package(p, tmp_path):
    (p["folder"] / "weg.svg").write_text(SVG.replace("Der Weg", DEMAND))
    without_the_locked_quote(p)
    change(p, lambda b: re.sub(r"Der Verband wollte[^\n]*\n", "", b))
    released(p)
    hide_quote(p, "letter", DEMAND)
    said = refused(p, tmp_path)
    assert "Beschriftung des Bildes weg.svg" in said and DEMAND not in said


# -- P7 ----------------------------------------------------------------------------------------------------------------------

def test_p7_the_button_puts_the_package_into_a_folder_and_says_that_nothing_is_published(p):
    assert "Für Denkgut ausgeben" not in p["c"].get(HERE).text
    page = p["c"].get(HERE).text
    number = str(p["texts"].version("kosten")["number"])
    assert post(p["c"], f"{HERE}/freigeben", page, basis_version=number, bilder=seen(page), lizenz="cc-by").status_code == 303
    page = p["c"].get(HERE).text
    form = re.search(r'<form[^>]*action="/artikel/kosten/export".*?</form>', page, re.S)[0]
    fields = dict(re.findall(r'name="(purpose|folder|basis_version)" value="([^"]*)"', form))
    started = post(p["c"], "/artikel/kosten/export", page, **fields)
    assert started.status_code == 303, started.text
    for _ in range(600):
        answer = p["c"].get(started.headers["location"], follow_redirects=False)
        if answer.status_code != 200:
            break
        time.sleep(0.05)
    assert answer.status_code == 303 and answer.headers["location"].startswith(HERE), answer.text
    said = p["c"].get(answer.headers["location"]).text
    assert "Im Internet steht damit noch nichts" in said and "Paket vom" in said
    folder = p["root"].parent / "exporte" / fields["folder"]
    assert (folder / "paket.json").is_file()


def test_p7_a_refusal_leads_back_to_the_article_in_plain_words(p):
    released(p)
    page = p["c"].get(HERE).text
    (p["folder"] / "weg.svg").unlink()
    form = re.search(r'<form[^>]*action="/artikel/kosten/export".*?</form>', page, re.S)[0]
    fields = dict(re.findall(r'name="(purpose|folder|basis_version)" value="([^"]*)"', form))
    started = post(p["c"], "/artikel/kosten/export", page, **fields)
    for _ in range(600):
        answer = p["c"].get(started.headers["location"], follow_redirects=False)
        if "läuft" not in answer.text:
            break
        time.sleep(0.05)
    assert answer.status_code == 400 and "Kein Paket: Bild weg.svg" in answer.text and f'href="{HERE}"' in answer.text


def test_the_package_is_a_known_way_out():
    assert any("knowledge/flowexport.py" in way.modules for way in protection.WAYS)

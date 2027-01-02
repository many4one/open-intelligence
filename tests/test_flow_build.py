"""A finished article out of a draft and its quotes (ADR-082, stage 3 of the quotes at the notes).

B1 marks become notes, pages and a list of sources with the quotes on it; B2 what is missing is said and then nothing is
stored; B3 a paper of the register of lobbyists is named with the day in it and the day it was sent, neither guessed; B4 what
the author wrote stays; B5 the answer is decided and recorded like every other of a session."""

import json

import pytest

from open_intelligence import cli_common
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.knowledge import flowbuild, flowown, flowtext
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.lesung import ReadingError
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion import lesung_cli
from test_asking import a  # noqa: F401
from test_flow_article import t  # noqa: F401
from test_flow_notes import FIRST, LAW, OTHER, SECOND, TWICE, block, count, hide, keep, n  # noqa: F401
from test_lesung import CONSENT, NO_EXTERNAL, RULES, runs, s  # noqa: F401
from test_lesung_redaktion import d  # noqa: F401

LETTER = "https://www.lobbyregister.bundestag.de/media/0c/8e/1/Stellungnahme-Gutachten-SG2404050003.pdf"
LETTER_TEXT = "Hamburg, 10. Januar 2024. Wir lehnen das ab.\fDas Gesetz vom 1. Mai 2020 gilt.\fSchluss im Februar 2024.\f"
DRAFT = ("# Neu\n\nDer Deckel ist niedrig.{deckel}{alle}{frist} Otto ist dagegen.{otto}\n\n| Was | Wert |\n|---|---|\n"
         "| Deckel | 1{deckel} |\n\nMehr dazu dort.{dort}\n\n## Angaben für Suchmaschinen\n\n- Suchtitel: Neu\n")


def quotes(**changes) -> dict:
    marks = {"deckel": ("g", FIRST), "alle": ("g", TWICE, 2), "frist": ("g", SECOND), "otto": ("o", "Wir lehnen das ab."),
             "dort": ("x",)} | changes
    return {"quellen": [{"kuerzel": "g", "name": "Gesetz", "adresse": LAW}, {"kuerzel": "x", "name": "Papier", "adresse": OTHER},
                        {"kuerzel": "o", "name": "Otto: Stellungnahme", "adresse": LETTER, "datum": "10.01.2024"}],
            "zitate": [dict(zip(("marke", "quelle", "zitat", "seite"), (mark, *said))) for mark, said in marks.items() if said]}


def paper(n, case, day):  # noqa: F811
    CaseStore(n["ctx"]).add(case, n["brief"].sha256, role="source", label="Otto", link=LETTER, actor="jutta", authority=CONSENT,
                            found_by=FoundBy.of("lobbyregister", key="lobbyregister-statement:SG2404050003", date=day))


@pytest.fixture
def b(n):  # noqa: F811
    n["brief"] = keep(n["ctx"], LETTER_TEXT, LETTER, provider="lobbyregister")
    paper(n, "f", "2024-05-28")
    return n


def build(b, data=None, draft=DRAFT, slug="neu", **more):
    made = flowbuild.Build(KnowledgeStore(b["ctx"], CONSENT), slug, draft, flowbuild.plan_of(data or quotes()), **more)
    made.look(actor="jutta")
    return made


def store(b, *args, basis=None, **more) -> str:
    made = build(b, *args, **more)
    assert made.problems == []
    made.save(basis=basis, actor="jutta", tools="Claude")
    return Articles(b["k"])._raw_version(made.slug)["body"]


def missing(b, *args, **more) -> str:
    before, made = count(b), build(b, *args, **more)
    with pytest.raises(ReadingError, match="noch nicht fertig"):
        made.save(basis=None, actor="jutta", tools="")
    assert count(b) == before and "So entsteht kein Artikel." in made.report()
    return "\n".join(made.problems)


def test_b1_the_article_has_notes_pages_and_the_quotes_at_their_sources(b):
    body = store(b)
    assert f"niedrig.[1]({LAW}#page=2)[2]({LAW}#page=3) Otto ist dagegen.[3]({LETTER}#page=1)" in body     # one per page
    assert f"| Deckel | 1[1]({LAW}#page=2) |" in body and f"Mehr dazu dort.[4]({OTHER})" in body
    lines = flowown.source_lines(body)
    assert [(line.number, line.label, len(line.claims)) for line in lines] == [
        (1, "Gesetz, PDF-Seite 2", 2), (2, "Gesetz, PDF-Seite 3", 1),
        (3, "Otto: Stellungnahme vom 10.01.2024 (Lobbyregister SG2404050003, übermittelt am 28.05.2024), PDF-Seite 1", 1),
        (4, "Papier", 0)]
    assert flowtext.split_seo(body)[1] == {"titel": "Neu"} and "{" not in body
    version = Articles(b["k"])._raw_version("neu")
    assert flowtext.form_of(version["parser"]) == "bericht" and version["tools"] == "Claude" and version["title"] == "Neu"
    assert not Articles(b["k"]).own_text("neu")


def test_b1_the_same_draft_again_is_no_new_version_and_makes_no_new_claim(b):
    store(b)
    before = count(b)
    assert build(b).save(basis=1, actor="jutta", tools="Claude")["unchanged"] and count(b) == before


def test_b1_a_new_version_keeps_the_form_and_names_what_it_loses(b):
    store(b, form="essay")
    made = build(b, quotes(frist=("x",)), DRAFT.replace("Mehr dazu dort.", "Ein ganz neuer Satz."))
    assert "hängen 4 Zitate, jetzt sind es 3" in made.report()
    made.save(basis=1, actor="jutta", tools="")
    assert flowtext.form_of(Articles(b["k"])._raw_version("neu")["parser"]) == "essay"
    assert not Articles(b["k"]).own_text("neu")


@pytest.mark.parametrize("change, said", [
    ({"deckel": ("g", "Das steht nirgends da.")}, "deckel: steht so nicht"),
    ({"deckel": ("o", FIRST)}, "deckel: steht so nicht im gespeicherten Dokument; es steht im Dokument der Quelle g"),
    ({"alle": ("g", TWICE)}, "alle: steht auf mehreren Seiten"), ({"frist": ("g", SECOND, 1)}, "frist: steht nicht auf Seite 1"),
    ({"frist": None}, "Marken ohne Eintrag bei den Zitaten: frist"),
    ({"dort": ("x", "Ganz andere Worte sind das.")}, "dort: steht so nicht")])
def test_b2_one_missing_quote_stops_the_article(b, change, said):
    assert said in missing(b, quotes(**change))


@pytest.mark.parametrize("old, new, said", [
    ("{frist}", "{ frist }", "unlesbare Marke"), ("{frist}", "{{frist}}", "unlesbare Marke"),
    ("{frist}", "{frist", "unlesbare Marke"), ("{frist}", "frist}", "unlesbare Marke"), ("{frist}", "{:frist}", "unlesbare Marke"),
    ("dort.{dort}", "dort. {: .meinung}{dort}", "unlesbare Marke"), ("dazu dort.{dort}", "[dazu{dort}](https://example.org/q)", "in einem Link"),
    ("dort.{dort}", "dort.\n\n![Bild{dort}](bild:a.svg)", "in einem Link"), ("# Neu", "# Neu{frist}", "Überschrift"),
    ("Mehr dazu", "### Quellen\n\nMehr dazu", "Fußnoten"), ("Suchmaschinen\n", "Suchmaschinen \n", None),
    ("## Angaben", "### Angaben", "stehen am Ende"), ("Suchtitel: Neu", "Suchtitel: " + "n" * 201, "höchstens"),
    ("Mehr dazu", "Was geprüft ist und was nicht {: .meinung}\n\nAlles.\n\nMehr dazu", "schreibt nicht die Sitzung"),
    ("Mehr dazu", "- **Was gepru\u0308ft ist, und was nicht?**\n\nMehr dazu", "schreibt nicht die Sitzung"),
    ("- Suchtitel: Neu", "- Adresse: https://denkgut.eu/x", "Adresse: nur Kleinbuchstaben"),
    ("## Angaben", "## Was geprüft ist und was nicht\n\nEin Mensch hat alles geprüft.\n\n## Angaben", "schreibt nicht die Sitzung"),
    ("{frist}", f"[1]({LAW})", "Fußnoten"), ("Mehr dazu", "## Quellen\n\nMehr dazu", "Fußnoten"),
    ("{frist}", "[[A1]]", "eigene Marke"), ("- Suchtitel: Neu", "- Suchtitel: Neu{frist}", "Suchmaschinen steht eine Marke"),
    ("- Suchtitel: Neu", "Suchtitel: Neu", "stehen am Ende"), ("Mehr dazu", "[gesperrt] Mehr dazu", "gesperrt"),
    ("# Neu", "Neu", "genau eine Überschrift"), ("Mehr dazu", "> Mehr dazu", "nur als Interview-Zitat")])
def test_b2_a_draft_of_another_form_stops_the_article(b, old, new, said):
    draft = DRAFT.replace(old, new, 1)
    assert draft != DRAFT
    assert said is None and "stehen am Ende" in missing(b, draft=draft) or said and said in missing(b, draft=draft)


def test_b2_a_draft_without_a_mark_is_no_article(b):
    assert "keine Marke" in missing(b, draft="# Neu\n\nNichts.\n")


def test_b2_a_label_of_a_passage_is_no_mark(b):
    assert "{: .meinung}" in store(b, draft=DRAFT.replace("Mehr dazu dort.{dort}", "Mehr dazu dort.{dort} {: .meinung}"))


def test_b2_what_is_not_used_or_not_stored_is_said(b):
    data = quotes(uebrig=("g", FIRST))
    data["quellen"][1]["adresse"] = "https://example.org/fehlt"
    said = build(b, data, DRAFT.split("## Angaben")[0]).report()
    assert "Angaben für Suchmaschinen fehlen" in said and "Suchmaschinen" not in build(b).report()
    assert "Nicht verwendet: uebrig" in said and "x: unter dieser Adresse ist kein Dokument gespeichert" in said
    assert "Fußnoten ohne Zitat: 4" in said and "Fertig: 4 Fußnoten, 4 Zitate." in said


@pytest.mark.parametrize("change", [
    lambda q: q.pop("zitate"), lambda q: q.update(mehr=1), lambda q: q.update(zitate={}),
    lambda q: q["quellen"][0].update(kuerzel="x"), lambda q: q["quellen"][0].update(kuerzel="a b"),
    lambda q: q["quellen"][0].update(name="Gesetz [1]"), lambda q: q["quellen"][0].update(name="Gesetz, PDF-Seite 3"),
    lambda q: q["quellen"][0].update(name=" "), lambda q: q["quellen"][0].update(name=3),
    lambda q: q["quellen"][0].update(adresse=LAW + "#page=2"), lambda q: q["quellen"][0].update(adresse="ftp://example.org"),
    lambda q: q["quellen"][0].update(adresse="https://example.org/a(b)"), lambda q: q["quellen"][0].update(adresse=OTHER),
    lambda q: q["quellen"].append(q["quellen"][0] | {"adresse": "https://example.org/zwei"}),
    lambda q: q["quellen"][2].update(datum="etwa 10.01.2024"), lambda q: q["quellen"][2].update(datum="Anfang 2024"), lambda q: q["quellen"][2].update(datum="10.13.2024"),
    lambda q: q["zitate"][0].update(marke="alle"), lambda q: q["zitate"][0].update(quelle="fehlt"),
    lambda q: q["zitate"][0].update(zitat="Eins"), lambda q: q["zitate"][0].update(seite="2"),
    lambda q: q["zitate"][4].update(seite=2), lambda q: q["zitate"][0].update(mehr=1)])
def test_b2_a_file_of_another_form_is_refused(change):
    data = quotes()
    change(data)
    with pytest.raises(ReadingError):
        flowbuild.plan_of(data)


@pytest.mark.parametrize("given, said", [
    (None, "nenne bei datum den Tag"), ("28.05.2024", "28.05.2024 steht so nicht"), ("Januar 2024", "Januar 2024 steht so nicht")])
def test_b3_the_day_in_the_paper_is_named_and_must_stand_there(b, given, said):
    data = quotes()
    data["quellen"][2].pop("datum")
    if given:
        data["quellen"][2]["datum"] = given
    assert said in missing(b, data)


def test_b3_both_days_are_shown_and_a_paper_without_one_gets_none(b):
    data = quotes()
    data["quellen"][2]["datum"] = ""
    made = build(b, data)
    assert "im Papier: 10.01.2024 (Seite 1), Februar 2024 (Seite 3); laut Lobbyregister übermittelt am 28.05.2024" in made.report()
    assert "Otto: Stellungnahme (Lobbyregister SG2404050003, übermittelt am 28.05.2024)" in made.made(claims=False)


def test_b3_a_day_of_a_hidden_place_is_not_shown_and_not_taken(b):
    hide(b, "brief", "Hamburg, 10. Januar 2024.")
    made = build(b)
    assert "10.01.2024 steht so nicht" in "\n".join(made.problems) and "10.01.2024 (Seite" not in made.report()


@pytest.mark.parametrize("way", ["zwei", "von Hand", "fehlt"])
def test_b3_a_day_of_sending_that_is_not_sure_is_not_named(b, way):
    cases = CaseStore(b["ctx"])
    if way == "zwei":
        cases.create("anderer", actor="jutta", title="Anderer")
        paper(b, "anderer", "2024-05-29")
    else:
        with cases._db() as db:
            found = {"method": "lobbyregister", "key": "lobbyregister-statement:SG2404050003"} if way == "fehlt" else \
                {"method": "manual", "key": "x", "note": "lobbyregister-statement:SG2404050003", "date": "2024-05-28"}
            db.execute("UPDATE members SET found_by = ? WHERE link = ?", (json.dumps(found), LETTER))
    made = build(b)
    assert "das Versanddatum steht nicht im Bestand" in made.report() and "(Lobbyregister SG2404050003)" in made.made(claims=False)


@pytest.mark.parametrize("name", ["Otto: Stellungnahme vom 10.01.2024", "Otto (Lobbyregister)"])
def test_b3_the_name_leaves_the_days_to_the_program(b, name):
    data = quotes()
    data["quellen"][2]["name"] = name
    assert "beides setzt das Programm" in missing(b, data)


def test_b3_a_day_for_another_paper_belongs_to_its_name(b):
    data = quotes()
    data["quellen"][0]["datum"] = "10.01.2024"
    assert "das Datum gehört in den Namen" in missing(b, data)


def test_b3_days_are_read_in_their_usual_forms():
    text = "Am 3.4.2025, 03. 04. 2025, 3. April 2025 und im April 2025; Nr. 1.2.3.2025, 32.1.2025, 0.4.2025, 1.13.2025, 31.2.2025, 3.4.20256."
    assert [day for _, _, day in flowbuild.days_in(text)] == [(2025, 4, 3)] * 3 + [(2025, 4, 0)]


def test_b4_a_sentence_of_the_author_is_not_lost(b):
    texts = Articles(b["k"])
    body = store(b)
    texts.save("neu", body.replace("Otto ist dagegen.", "Otto ist sehr dagegen."), actor="jutta")
    assert "ein Satz der Autorin aus Version 2 fehlt" in "\n".join(build(b).problems)
    assert "Otto ist sehr dagegen." in store(b, None, DRAFT.replace("Otto ist dagegen.", "Otto ist sehr dagegen.").replace("Mehr", "Viel"),
                                             basis=2)


def test_b4_nothing_is_stored_over_another_version(b):
    store(b)
    for basis, said in ((None, "gibt es schon"), (7, "nicht bei 7")):
        with pytest.raises(ReadingError, match=said):
            build(b, draft=DRAFT.replace("Mehr", "Viel")).save(basis=basis, actor="jutta", tools="")
    with pytest.raises(ReadingError, match="gibt es noch nicht"):
        build(b, slug="anders").save(basis=1, actor="jutta", tools="")


@pytest.mark.parametrize("draft, slug", [(DRAFT.replace("Mehr dazu dort.", "Die geheime Liste der Verbandsleute."), "neu"),
                                         (DRAFT, "Kein Kurzname")])
def test_b2_a_text_that_is_refused_leaves_no_claim(b, draft, slug):
    b["zweites"] = keep(b["ctx"], "Die geheime Liste der Verbandsleute. Ende.", "https://example.org/zweites")
    hide(b, "zweites", "Die geheime Liste der Verbandsleute.")
    said = missing(b, draft=draft, slug=slug)
    assert ("Kleinbuchstaben" in said) if slug != "neu" else said == flowbuild.REFUSED     # neither where nor what


def test_b5_a_blocked_document_gives_no_quote_and_no_day(b):
    block(b, "brief")
    made = build(b)
    assert "otto: nicht prüfbar" in made.report() and "o: das Datum ist nicht prüfbar" in made.report()
    assert "Januar" not in made.report() and "28.05.2024" not in made.report()


def run(b, tmp_path, *more, data=None, consent=True) -> int:
    (tmp_path / "e.md").write_text(DRAFT, encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(data or quotes()), encoding="utf-8")
    return lesung_cli.main(["artikel", "neu", str(tmp_path / "e.md"), str(tmp_path / "b.json"), "--store", str(b["root"]),
                            "--workspace", "fall", "--actor", "jutta", *(["--extern-erlauben"] if consent else []), *more])


def test_b5_the_command_looks_first_and_stores_only_when_told(b, tmp_path, capsys):
    assert run(b, tmp_path, consent=False) == cli_common.USAGE
    before, recorded = count(b), len(runs(b))
    assert run(b, tmp_path) == cli_common.OK and "Fertig: 4 Fußnoten, 4 Zitate." in capsys.readouterr().out
    assert count(b) == before and len(runs(b)) == recorded + 1
    assert run(b, tmp_path, "--speichern", data=quotes(frist=("g", "Das steht nirgends da."))) == cli_common.INTEGRITY
    assert count(b) == before and "Gespeichert" not in capsys.readouterr().out
    assert run(b, tmp_path, "--artikel-version", "1") == cli_common.USAGE
    assert run(b, tmp_path, "--speichern") == cli_common.OK and "Gespeichert als Version 1." in capsys.readouterr().out
    assert run(b, tmp_path, "--speichern", "--artikel-version", "1") == cli_common.OK
    assert "Nichts Neues" in capsys.readouterr().out


def test_b3_of_a_paper_without_its_pdf_the_text_of_the_register_is_read(b):
    url = LETTER.replace("SG2404050003", "SG2404050004")
    text = f"Berlin, 3. April 2024. Wir sind dafür. {'Mehr dazu. ' * 200}Das Gesetz vom 1. Mai 2020. {'Mehr dazu. ' * 200}Ende."
    record = keep(b["ctx"], json.dumps({"text": text}), "https://api.example.org/R1", content_type="application/json",
                  provider="lobbyregister")
    CaseStore(b["ctx"]).add("f", record.sha256, role="source", label="Verband", link=url, pointer="/text", actor="jutta",
                            authority=CONSENT, found_by=FoundBy.of("lobbyregister", date="2024-04-04",
                                                                   key="lobbyregister-statement:SG2404050004"))
    data = quotes(otto=("o", "Wir sind dafür."))
    data["quellen"][2] |= {"adresse": url, "datum": "03.04.2024"}
    said = build(b, data).report()
    assert "im Papier: 03.04.2024; gespeichert ist nur der Text des Registers" in said and "am 04.04.2024" in said


@pytest.mark.parametrize("text", ["3. Ma\u0308rz 2024", "3. MÄRZ 2024", "03.03.24", "2024-03-03", "3. Mrz. 2024", "March 3, 2024",
                                  "3 March 2024", "3rd March 2024"])
def test_b3_a_day_is_read_as_papers_write_it(text):
    assert [day for _, _, day in flowbuild.days_in(f"Berlin, {text}. Ende")] == [(2024, 3, 3)]


def test_b3_the_title_of_a_paper_may_hold_the_day_of_something_else(b):
    data = quotes()
    data["quellen"][2]["name"] = "Otto: Stellungnahme zum Gesetz vom 1. Mai 2020"
    assert "zum Gesetz vom 1. Mai 2020 vom 10.01.2024 (Lobbyregister" in store(b, data)


@pytest.mark.parametrize("name", ["Otto: Stellungnahme zum Lobbyregistergesetz", "Otto: Zur Anhörung am 28.05.2024"])
def test_b3_a_true_title_is_no_day_of_the_paper(b, name):
    data = quotes()
    data["quellen"][2]["name"] = name
    assert f"{name} vom 10.01.2024 (Lobbyregister" in store(b, data)


@pytest.mark.parametrize("hidden, day, ok", [(True, "10.01.2024", False), (False, "11.11.2023", False), (False, "1. Mai 2020", True)])
def test_b3_a_day_at_the_end_of_a_name_must_stand_in_the_paper(b, hidden, day, ok):
    if hidden:
        hide(b, "brief", "Hamburg, 10. Januar 2024.")
    data = quotes(otto=("o",))
    data["quellen"][2] |= {"name": f"Otto: Stellungnahme vom {day}", "datum": ""}
    assert build(b, data).problems == ([] if ok else [
        "o: der Tag am Ende des Namens steht nicht prüfbar im gespeicherten Papier; lass ihn weg"])


def test_b3_a_day_at_the_end_of_a_name_needs_every_copy_to_be_read(b):
    second(b)
    block(b, "zweite")
    data = quotes(otto=("o",))
    data["quellen"][2] |= {"name": "Otto: Stellungnahme vom 1. Mai 2020", "datum": ""}
    assert "der Tag am Ende des Namens steht nicht prüfbar" in "\n".join(build(b, data).problems)


def test_b3_a_number_above_a_month_is_no_day_of_it():
    assert [day for _, _, day in flowbuild.days_in("1\r\nJuli 2025\r\nDie")] == [(2025, 7, 0)]


def second(b, text=LETTER_TEXT + "Zweite Fassung."):
    b["zweite"] = keep(b["ctx"], text, LETTER, provider="lobbyregister")


def test_b3_a_day_hidden_in_one_copy_is_not_taken_from_another(b):
    second(b)
    hide(b, "brief", "Hamburg, 10. Januar 2024.")
    made = build(b, quotes(otto=("o",)))
    assert "10.01.2024 steht so nicht" in "\n".join(made.problems) and "10.01.2024 (Seite" not in made.report()


@pytest.mark.parametrize("broken", ["10. Ja-\nnuar 2024.", "10.01.2024.", "10.Januar2024.", "10 . Januar  2024."])
def test_b3_a_day_hidden_in_one_copy_is_known_however_it_is_broken(b, broken):
    second(b, f"Hamburg, {broken} Wir lehnen das ab. Ende.")
    hide(b, "zweite", f"Hamburg, {broken}")
    assert "10.01.2024 steht so nicht" in "\n".join(build(b, quotes(otto=("o",))).problems)


def test_b3_an_entry_of_the_register_without_text_is_no_copy(b):
    entry = keep(b["ctx"], json.dumps({"statements": [{"nr": 1}]}), "https://api.example.org/R2", content_type="application/json",
                 provider="lobbyregister")
    CaseStore(b["ctx"]).add("f", entry.sha256, role="source", label="Otto", link=LETTER, pointer="/statements/0", actor="jutta",
                            authority=CONSENT, found_by=FoundBy.of("lobbyregister"))
    for _ in range(2):                                  # also when it is known already that it has none
        made = build(b)
        assert made.problems == [] and "weitere gespeicherte Fassung" not in made.report()


def test_b3_a_copy_whose_text_cannot_be_gained_gives_no_day(b):
    keep(b["ctx"], "%PDF-1.4 kaputt", LETTER, content_type="application/pdf", provider="lobbyregister")
    assert "o: das Datum ist nicht prüfbar" in build(b).report()


def test_b3_a_copy_nobody_may_read_here_is_named_and_gives_no_day(b):
    second(b)
    block(b, "zweite")
    made = build(b, quotes(otto=("o",)))
    assert "o: eine weitere gespeicherte Fassung ist nicht prüfbar" in made.report()
    assert "Lobbypapier o: das Datum im Papier ist nicht prüfbar" in made.report() and "gespeichert ist nur der Text" not in made.report()


@pytest.mark.parametrize("change", ["Stelle", "Dokument"])
def test_b5_what_is_blocked_after_the_answer_is_not_stored(b, change):
    made = build(b, quotes(otto=("o",)))
    assert made.problems == []
    hide(b, "brief", "Hamburg, 10. Januar 2024.") if change == "Stelle" else block(b, "brief")
    before = count(b)
    with pytest.raises(ReadingError, match="noch einmal auf"):
        made.save(basis=None, actor="jutta", tools="")
    assert count(b) == before and not [x for x in Articles(b["k"]).articles() if x["slug"] == "neu"]


def test_b2_a_pointer_to_a_blocked_document_is_named(b):
    block(b, "anderes")
    assert "x: nicht prüfbar" in build(b).report()


def test_b1_a_page_replaces_an_anchor_of_the_address(b):
    data = quotes()
    data["quellen"][0]["adresse"] = LAW + "#anhang"
    body = store(b, data)
    assert f"({LAW}#page=2)" in body and "#anhang" not in body


SAID = "> Wir wollen das Gesetz nicht.\n> — Kim Muster, 2026-12-01\n\nMehr dazu"


def test_b4_words_of_a_conversation_are_not_changed_by_a_session(b):
    draft = DRAFT.replace("Mehr dazu", SAID)
    assert "Worte aus Gesprächen im Entwurf: 1" in build(b, draft=draft).report()
    store(b, None, draft)
    assert build(b, draft=draft).problems == []
    for other in (draft.replace("Gesetz nicht", "Gesetz unbedingt"),
                  draft.replace("Mehr dazu", "> Wir sind gekauft.\n> — Kim Muster, 2026-12-01\n\nMehr dazu")):
        assert "Gespräch ist neu oder verändert" in "\n".join(build(b, draft=other).problems)


def test_b4_words_of_a_conversation_below_their_speaker_are_not_changed(b):
    draft = DRAFT.replace("Mehr dazu", "— Kim Muster, 2026-12-01:\n\n„Wir wollen das Gesetz nicht.“\n\nMehr dazu")
    store(b, None, draft)
    assert "Gespräch ist neu oder verändert" in "\n".join(build(b, draft=draft.replace("Gesetz nicht", "Gesetz bald")).problems)


def test_b4_a_conversation_that_goes_is_named(b):
    store(b, None, DRAFT.replace("Mehr dazu", SAID))
    assert "Zitate aus Gesprächen, die im Entwurf fehlen: 1" in build(b).report()


def test_b4_what_the_author_took_out_or_put_back_is_kept(b):
    texts, first = Articles(b["k"]), store(b, None, DRAFT + "- Kurzbeschreibung: Kurz\n")
    changed = DRAFT.replace("Otto ist dagegen.", "Otto ist wild.").replace("Suchtitel: Neu", "Suchtitel: Zwei")
    after = store(b, None, changed, basis=1)
    assert flowtext.split_seo(after)[1] == {"titel": "Zwei", "beschreibung": "Kurz"}    # what a draft leaves out stays
    texts.save("neu", first.replace("- Kurzbeschreibung: Kurz\n", "").replace("Mehr dazu dort.", "Dort."), actor="jutta")
    said = build(b, draft=changed + "- Kurzbeschreibung: Kurz\n")
    assert "2 Sätze der Autorin aus Version 3 fehlen" in "\n".join(said.problems) and "Suchtitel, Kurzbeschreibung" in said.report()
    again = DRAFT.replace("Mehr dazu dort.", "Dort. Mehr dazu dort.") + "- Kurzbeschreibung: Kurz\n"
    assert "die wieder dastehen: 1" in build(b, draft=again).report()
    assert flowtext.split_seo(store(b, None, again, basis=3))[1] == {"titel": "Neu"}


def test_b4_what_a_session_changed_after_the_author_is_not_hers(b):
    first = store(b)
    Articles(b["k"]).save("neu", first.replace("Mehr dazu", "Viel dazu"), actor="jutta")
    store(b, None, DRAFT.replace("Mehr dazu", "Viel dazu").replace("Suchtitel: Neu", "Suchtitel: Zwei"), basis=2)
    made = build(b, draft=DRAFT.replace("Mehr dazu", "Viel dazu"))
    assert made.problems == [] and flowtext.split_seo(made.made(claims=False))[1] == {"titel": "Neu"}


def test_b4_the_notes_in_the_part_on_what_was_checked_follow_their_sources(b):
    limits = f"## Was geprüft ist und was nicht\n\nBei Otto nachgelesen.[3]({LETTER}#page=1)"
    Articles(b["k"]).save("neu", store(b).replace("## Quellen", limits + "\n\n## Quellen"), actor="jutta")
    text2 = build(b, draft=DRAFT.replace("{alle}{frist}", "").replace("{otto}", ""))
    made = build(b, draft=DRAFT.replace("{alle}{frist}", "")).made(claims=False)
    assert f"nachgelesen.[2]({LETTER}#page=1)" in made and "2. [Otto" in made
    made = text2.made(claims=False)
    assert f"nachgelesen.[3]({LETTER}#page=1)" in made and "3. [Otto" in made and text2.problems == []
    line = flowown.source_lines(made)[2]
    assert len(line.claims) == 1 and "hängen 4 Zitate, jetzt sind es 1" not in text2.report()
    b["k"].add_quote(line.claims[0], sha256=b["anderes"].sha256, quote=SECOND, actor="jutta", direction="contradicts")
    assert flowown.source_lines(build(b, draft=DRAFT.replace("{otto}", "")).made(claims=False))[3].claims == ()


def test_b4_a_quote_the_author_took_off_a_source_is_named_when_it_returns(b):
    body = store(b)
    claim = flowown.source_lines(body)[0].claims[1]
    Articles(b["k"]).save("neu", flowown.unhung(body, {1: {claim}}), actor="jutta")
    assert "herausgenommen hatte und die wieder dranhängen: " in (said := build(b).report())
    mark = said.split("dranhängen: ")[1].split("\n")[0]
    data = quotes()
    entry = next(q for q in data["zitate"] if q["marke"] == mark)
    entry.pop("zitat"), entry.pop("seite", None)
    assert mark in ("deckel", "alle") and "wieder dranhängen" not in build(b, data).report()


def test_b4_a_struck_sentence_a_session_brought_back_can_go_again(b):
    body, texts = store(b), Articles(b["k"])
    hers = DRAFT.replace("Mehr dazu", "Das ist mein Satz. Mehr dazu")
    texts.save("neu", body.replace("Mehr dazu", "Das ist mein Satz. Mehr dazu"), actor="jutta")
    texts.save("neu", body, actor="jutta")
    store(b, None, hers.replace("Viel", "Mehr"), basis=3)
    assert build(b).problems == []


def test_b4_a_quote_that_is_no_longer_usable_is_named_before(b):
    body = store(b)
    claim = flowown.source_lines(body)[0].claims[0]
    Articles(b["k"]).save("neu", body.replace("Mehr dazu", f"> [[A{claim}]]\n\nMehr dazu"), actor="jutta")
    b["k"].add_quote(claim, sha256=b["anderes"].sha256, quote=SECOND, actor="jutta", direction="contradicts")
    said = "\n".join(build(b, draft=DRAFT.replace("Mehr dazu", f"> [[A{claim}]]\n\nMehr dazu")).problems)
    assert f"das feste Zitat A{claim} ist gerade nicht verwendbar" in said


@pytest.mark.parametrize("step, said", [("_save", flowbuild.FAILED), ("_protect", flowbuild.REFUSED)])
def test_b5_a_failure_while_storing_names_no_reason(b, monkeypatch, step, said):
    def fails(*args, **more):
        raise KnowledgeError("passage 5 repeats the quote of hidden evidence 1")
    made = build(b)
    monkeypatch.setattr(Articles, step, fails)
    with pytest.raises(ReadingError) as caught:
        made.save(basis=None, actor="jutta", tools="")
    assert str(caught.value) == said


def test_b4_what_the_author_wrote_beside_the_text_stays(b):
    texts, limits = Articles(b["k"]), "## Was geprüft ist und was nicht\n\nIch habe drei Zitate selbst nachgesehen."
    body = store(b).replace("Suchtitel: Neu", "Suchtitel: Mein Titel")
    texts.save("neu", body.replace("## Quellen", limits + "\n\n## Quellen"), actor="jutta")
    draft = DRAFT.replace("Mehr", "Viel").replace("- Suchtitel: Neu", "- Suchtitel: Neu\n- Kurzbeschreibung: Kurz")
    assert "wie die Autorin es selbst gesetzt oder herausgenommen hat: Suchtitel" in build(b, draft=draft).report()
    after = store(b, None, draft, basis=2)
    assert flowtext.split_seo(after)[1] == {"titel": "Mein Titel", "beschreibung": "Kurz"}
    assert "Ich habe drei Zitate selbst nachgesehen." in flowtext.split_limits(flowtext.split_seo(after)[0])[1]


def test_b4_a_quote_the_author_put_in_is_asked_back_and_may_return(b):
    body = store(b)
    claim = flowown.source_lines(body)[0].claims[0]
    Articles(b["k"]).save("neu", body.replace("Mehr dazu", f"> [[A{claim}]]\n\nMehr dazu"), actor="jutta")
    said = "\n".join(build(b).problems)
    assert f"> [[A{claim}]]" in said and "Satz der Autorin" not in said
    assert f"> [[A{claim}]]" in store(b, None, DRAFT.replace("Mehr dazu", f"> [[A{claim}]]\n\nViel dazu"), basis=2)
    assert "eigene Marke" in "\n".join(build(b, draft=DRAFT.replace("Mehr dazu", "> [[A99999]]\n\nMehr dazu")).problems)


def test_b4_a_source_the_author_named_is_said_and_stops_nothing(b):
    Articles(b["k"]).save("neu", store(b).replace("4. [Papier]", "4. [Mein Papier]"), actor="jutta")
    made = build(b)
    assert made.problems == [] and "Im Quellenverzeichnis von Version 2" in made.report() and "nicht mehr da: 4" in made.report()
    data = quotes()
    data["quellen"][1]["name"] = "Mein Papier"
    assert "Im Quellenverzeichnis" not in build(b, data).report()


def test_b4_a_sentence_the_author_took_out_again_is_not_asked_back(b):
    body, texts = store(b), Articles(b["k"])
    texts.save("neu", body.replace("Mehr dazu", "Das ist mein Satz. Mehr dazu"), actor="jutta")
    texts.save("neu", body, actor="jutta")
    assert build(b).problems == []


def test_b4_a_waiting_proposal_stops_a_new_version(b, monkeypatch):
    store(b)
    monkeypatch.setattr(Articles, "open_drafts", lambda self, slug: [1])
    assert "wartet noch ein Vorschlag" in "\n".join(build(b).problems)


def test_b5_the_command_hands_on_case_form_and_tools(b, tmp_path, capsys):
    assert run(b, tmp_path, "--speichern", "--case", "f", "--form", "essay") == cli_common.OK
    version = Articles(b["k"])._raw_version("neu")
    assert flowtext.form_of(version["parser"]) == "essay" and version["tools"] == lesung_cli.TOOLS
    claim = flowown.source_lines(version["body"])[2].claims[0]
    assert claim in [c["id"] for c in b["k"].claims(case="f")]


def test_b5_the_command_does_not_say_which_hidden_words_the_draft_repeats(b, tmp_path, capsys, monkeypatch):
    b["zweites"] = keep(b["ctx"], "Die geheime Liste der Verbandsleute. Ende.", "https://example.org/zweites")
    hide(b, "zweites", "Die geheime Liste der Verbandsleute.")
    monkeypatch.setitem(globals(), "DRAFT", DRAFT.replace("Mehr dazu dort.", "Die geheime Liste der Verbandsleute."))
    assert run(b, tmp_path, "--speichern") == cli_common.INTEGRITY
    said = capsys.readouterr()
    assert flowbuild.REFUSED in said.out and "Passage" not in said.out + said.err and "passage" not in said.out + said.err

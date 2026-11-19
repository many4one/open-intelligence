"""Structure of a version of a German law: Artikel, Vorschriften (§) and Begründung sections."""

from open_intelligence.comparison import structure

# A Mantelgesetz as pdftotext gives it: an outer table of contents of the Artikel, an inner
# one of the §§ of Artikel 1, a page header, a reference line that starts with "§", an
# amending Artikel, an Inkrafttreten, and a Begründung followed by an attached statement.
MANTEL = """Entwurf eines Gesetzes zur Sicherung der Versorgung
Der Bundestag hat das folgende Gesetz beschlossen:
Inhaltsübersicht
Artikel 1

Gesetz über Kapazitäten (Kapazitätengesetz – KapG)

Artikel 2

Änderung der Gebührenverordnung

Artikel 3

Inkrafttreten

Artikel 1
Gesetz über Kapazitäten
(Kapazitätengesetz – KapG)
Inhaltsübersicht
Abschnitt 1
Allgemeine Bestimmungen
§1

Ziel

§2

Begriffsbestimmungen

§ 2a

Anwendungsbereich

Abschnitt 1
Allgemeine Bestimmungen
§1
Ziel
(1) Ziel dieses Gesetzes ist die Versorgungssicherheit.
§2
Begriffsbestimmungen
Im Sinne dieses Gesetzes ist eine Anlage jede Einrichtung zur Erzeugung von Strom, die nach
§ 12
Absatz 3 zugelassen ist.
\fSeite 2 Drucksache 293/26
– 2 –
§ 2a
Anwendungs-
bereich
Dieses Gesetz gilt für Anlagen nach § 2.
§ 28 Absatz 4 Satz 2 bleibt unberührt.
\fDrucksache 293/26

- 3 § 3
Übergang
Bis 2027 gilt das alte Recht.
Anlage 1 (zu § 2)
Werte
1. Wert 5
Artikel 2
Änderung der Gebührenverordnung
Die Gebührenverordnung vom 19. August 2021 wird wie folgt geändert:
1.
§ 1 Absatz 1 wird wie folgt geändert:
„§ 5a
Neue Gebühr
Die Gebühr beträgt 100 Euro.“
Artikel 3
Inkrafttreten
Dieses Gesetz tritt am Tag nach der Verkündung in Kraft.
Begründung
A. Allgemeiner Teil
Das Gesetz sichert die Versorgung.
B. Besonderer Teil
Zu Artikel 1 (Kapazitätengesetz)
Zu § 1 (Ziel)
Die Vorschrift nennt das Ziel.
Zu § 2 (Begriffsbestimmungen)
Zu Nummer 1
Definiert die Anlage.
Zu § 2a (Anwendungsbereich)
Regelt den Anwendungsbereich.
Zu Artikel 2
Folgeänderung.
Zu Artikel 3
Regelt das Inkrafttreten.
Stellungnahme des Nationalen Normenkontrollrates gem. § 6 Absatz 1 NKRG
Der Rat hat keine Einwände.
"""


def by_number(items):
    return {(i.article, i.number): i for i in items}


def test_articles_skip_the_table_of_contents_and_keep_their_titles():
    parsed = structure.parse(MANTEL)
    assert [(a.number, a.title, a.amending) for a in parsed.articles] == [
        ("1", "Gesetz über Kapazitäten (Kapazitätengesetz – KapG)", False),
        ("2", "Änderung der Gebührenverordnung", True),
        ("3", "Inkrafttreten", False)]
    first = parsed.articles[0]
    assert MANTEL[first.start:].startswith("Artikel 1\nGesetz über Kapazitäten")


def test_provisions_of_a_new_law_skip_its_inner_table_and_reference_lines():
    parsed = structure.parse(MANTEL)
    provisions = parsed.articles[0].provisions
    assert [(p.article, p.number, p.title) for p in provisions] == [
        ("1", "1", "Ziel"), ("1", "2", "Begriffsbestimmungen"), ("1", "2a", "Anwendungsbereich"),
        ("1", "3", "Übergang")]
    two = provisions[1]
    text = MANTEL[two.start:two.end]
    assert text.startswith("§2\nBegriffsbestimmungen") and "nach\n§ 12\nAbsatz 3 zugelassen" in text
    assert MANTEL[provisions[2].start:provisions[2].end].rstrip().endswith("§ 28 Absatz 4 Satz 2 bleibt unberührt.\n"
                                                                            "\fDrucksache 293/26\n\n- 3")


def test_a_page_number_before_a_heading_and_annexes_after_the_last_provision():
    parsed = structure.parse(MANTEL)
    last = parsed.articles[0].provisions[-1]
    assert MANTEL[last.start:last.end] == "§ 3\nÜbergang\nBis 2027 gilt das alte Recht.\n"
    assert MANTEL[last.end:].startswith("Anlage 1 (zu § 2)") and last.end < parsed.articles[1].start


def test_amending_and_other_articles_have_no_provisions():
    parsed = structure.parse(MANTEL)
    assert parsed.articles[1].provisions == () and parsed.articles[2].provisions == ()
    assert "„§ 5a" in MANTEL[parsed.articles[1].start:parsed.articles[1].end]


def test_law_text_ends_where_the_begruendung_begins():
    parsed = structure.parse(MANTEL)
    assert MANTEL[parsed.law_end:].startswith("Begründung\n")
    assert parsed.articles[-1].end == parsed.law_end


def test_explanations_belong_to_articles_and_provisions_and_stop_before_attachments():
    parsed = structure.parse(MANTEL)
    explanations = by_number(parsed.explanations)
    assert set(explanations) == {("1", None), ("1", "1"), ("1", "2"), ("1", "2a"), ("2", None), ("3", None)}
    two = explanations[("1", "2")]
    assert MANTEL[two.start:two.end] == "Zu § 2 (Begriffsbestimmungen)\nZu Nummer 1\nDefiniert die Anlage.\n"
    last = explanations[("3", None)]
    assert MANTEL[last.start:last.end] == "Zu Artikel 3\nRegelt das Inkrafttreten.\n"


def test_a_law_without_articles_has_one_implicit_article():
    text = "Gesetz über X\n§ 1\nZweck\nDer Zweck ist X.\n§ 2\nInkrafttreten\nDas Gesetz tritt in Kraft.\n"
    parsed = structure.parse(text)
    assert [(a.number, len(a.provisions)) for a in parsed.articles] == [(None, 2)]
    assert [(p.article, p.number, p.title) for p in parsed.articles[0].provisions] == [
        (None, "1", "Zweck"), (None, "2", "Inkrafttreten")]


ANNEXES = """Artikel 1
Gesetz über Kapazitäten
§ 1
Ziel
Ziel ist die Versorgung mit einer anderen
Anlage
oder mehreren.
§ 2
Erfüllung mit einer anderen
Anlage
(1) Die Erfüllung ist zulässig.
Anlage 1
(zu § 2 Absatz 1)
Methodik
1. Die Werte ergeben sich aus der Tabelle.
Anlage
Nein
Anlage 2 (zu § 2)
Produktherkunft
Batterien aus der Union.
Artikel 2
Inkrafttreten
Dieses Gesetz tritt in Kraft.
"""


def test_annexes_are_units_after_the_last_provision():
    article = structure.parse(ANNEXES).articles[0]
    assert [(p.number, p.title) for p in article.provisions] == [("1", "Ziel"),
                                                                ("2", "Erfüllung mit einer anderen Anlage")]
    assert [(a.article, a.number, a.title, a.kind) for a in article.annexes] == [
        ("1", "Anlage 1", "Methodik", "anlage"), ("1", "Anlage 2", "Produktherkunft", "anlage")]
    first, second = article.annexes
    assert ANNEXES[first.start:first.end].startswith("Anlage 1\n(zu § 2 Absatz 1)\nMethodik")
    assert "Anlage\nNein\n" in ANNEXES[first.start:first.end]  # a table cell, not a new annex
    assert first.end == second.start and second.end == structure.parse(ANNEXES).articles[1].start
    assert structure.parse(ANNEXES).units()[-1] == second


def test_annexes_after_the_last_article_belong_to_the_law_they_refer_to():
    text = ("Artikel 1\nGesetz über X\n§ 1\nZiel\nText.\n§ 2\nWerte\nNach Anlage 1.\n"
            "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n"
            "Anlage 1 (zu § 2)\nWerte\n1. Wert 5\nAnlage 2 (zu § 1)\nZiele\nA und B.\n")
    first, second = structure.parse(text).articles
    assert [(a.article, a.number, a.title) for a in first.annexes] == [("1", "Anlage 1", "Werte"),
                                                                       ("1", "Anlage 2", "Ziele")]
    assert first.provisions[-1].end == second.start and second.annexes == ()
    assert text[first.annexes[1].start:first.annexes[1].end] == "Anlage 2 (zu § 1)\nZiele\nA und B.\n"


def test_section_headings_between_provisions_belong_to_neither():
    text = ("§ 1\nZiel\nDer Zweck ist X.\nUnterabschnitt 2\nWirkung und Erlöschen\n\n§ 2\nWirkung\nText.\n"
            "Abschnitt 3\nSchluss\n§ 3\nEnde\nText nach\nAbschnitt 3\ndes Gesetzes.\n"
            "\fDrucksache 293/26\n\n- 14 Unterabschnitt 2\n\nBesondere Voraussetzungen\n\n§ 4\nVierter\nText.\n")
    first, second, third, fourth = structure.parse(text).provisions()
    assert text[first.start:first.end] == "§ 1\nZiel\nDer Zweck ist X.\n"
    assert text[third.end:].startswith("\fDrucksache 293/26\n\n- 14 Unterabschnitt 2") or \
        text[third.end:].startswith("- 14 Unterabschnitt 2")
    assert text[second.start:second.end] == "§ 2\nWirkung\nText.\n"
    assert text[third.start:third.end].startswith("§ 3\nEnde\nText nach\nAbschnitt 3\ndes Gesetzes.\n")
    assert "Unterabschnitt" not in text[third.start:third.end]


def test_a_wrapped_provision_title_is_joined():
    text = ("§ 1\nGebotstermine für die Ausschreibungen für Kapazitäten,\nFestlegungskompetenz\n(1) Text.\n"
            "§ 2\nAnforderungen an die Betriebsfähigkeit der\nAnlage mit Wasserstoff\n(1) Text.\n"
            "§ 3\nAnwendungs-\nbereich\nText.\n"
            "§ 4\nErfüllung der Verpflichtung mit\n\neiner anderen Anlage\n(1) Text.\n"
            "§ 5\nSicherheit für die Pönale für einen unvollständigen\nFunktionsnachweis\n(1) Text.\n"
            "§ 6\nPönale bei unvollständigem Funktionsnachweis\n(1) Text.\n")
    assert [p.title for p in structure.parse(text).provisions()] == [
        "Gebotstermine für die Ausschreibungen für Kapazitäten, Festlegungskompetenz",
        "Anforderungen an die Betriebsfähigkeit der Anlage mit Wasserstoff", "Anwendungsbereich",
        "Erfüllung der Verpflichtung mit einer anderen Anlage",
        "Sicherheit für die Pönale für einen unvollständigen Funktionsnachweis",
        "Pönale bei unvollständigem Funktionsnachweis"]


def test_explanations_only_for_a_committee_report():
    report = "Bericht der Abgeordneten\nB. Besonderer Teil\nZu § 1 (Ziel)\nRedaktionell.\nZu § 3 (Ausschreibungen)\nGeändert.\n"
    parsed = structure.parse(report, law_text=False)
    assert parsed.articles == () and parsed.law_end == 0
    assert [(e.article, e.number) for e in parsed.explanations] == [(None, "1"), (None, "3")]


def test_as_dict_gives_byte_offsets_into_the_utf8_text():
    parsed = structure.parse(MANTEL)
    data = parsed.as_dict(MANTEL)
    provision = data["articles"][0]["provisions"][1]
    raw = MANTEL.encode("utf-8")
    assert raw[provision["byte_start"]:provision["byte_end"]].decode("utf-8").startswith("§2\nBegriffsbestimmungen")
    assert data["method"] == structure.VERSION


def test_annexes_of_an_amended_law_are_not_annexes_of_the_enacted_law():
    text = ("Artikel 1\nGesetz über X (X-Gesetz – XG)\n§ 1\nZiel\nText.\n§ 2\nWerte\nNach Anlage 1.\n"
            "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n"
            "Anhang 1\n(zu Artikel 2 Nummer 6)\nAnlage 4\n(zu Artikel 247 § 2)\nFormular\nText des Formulars.\n"
            "Anlage 1 (zu § 2)\nWerte\n1. Wert 5\n")
    first = structure.parse(text).articles[0]
    assert [a.number for a in first.annexes] == ["Anlage 1"]


def test_an_annex_to_a_paragraph_the_law_does_not_have_is_not_its_annex():
    text = ("Artikel 1\nGesetz über X (X-Gesetz – XG)\n§ 1\nZiel\nText.\n§ 2\nWerte\nNach Anlage 1.\n"
            "Anlage (zu § 16)\nEffektiver Jahreszins\nFormel.\n"
            "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n")
    assert structure.parse(text).articles[0].annexes == ()


def test_a_table_of_articles_is_skipped_even_when_its_heading_is_glued_to_another_line():
    # BR-Drs. 550/25: the extraction appended "Inhaltsübersicht" to the line before it
    text = MANTEL.replace("beschlossen:\nInhaltsübersicht\n", "beschlosInhaltsübersicht\n\nsen:\n")
    assert [(a.number, a.title) for a in structure.parse(text).articles] == [
        (a.number, a.title) for a in structure.parse(MANTEL).articles]
    assert structure.parse(text).articles[0].end - structure.parse(text).articles[0].start > 200


def test_headings_only_articles_are_kept_when_the_numbering_does_not_start_again():
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "In § 1 wird die Angabe „a“ ersetzt.\nArtikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n")
    assert [a.number for a in structure.parse(text).articles] == ["1", "2"]


def test_a_wrapped_artikel_title_keeps_the_hyphen_before_und():
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Wertpapiererwerbs-\n"
            "und Übernahmegesetzes\nIn § 1 wird die Angabe „a“ ersetzt.\nArtikel 2\nInkrafttreten\n"
            "Dieses Gesetz tritt in Kraft.\n")
    assert structure.parse(text).articles[0].title == "Änderung des Wertpapiererwerbs- und Übernahmegesetzes"


def test_a_wrapped_amending_title_is_read_to_its_end():
    # Referentenentwurf and BR-Drs. 550/25 (Standortfördergesetz) wrap these titles
    for title, rest in (("Änderung der Verordnung über die Satzung der Bundesanstalt", "für Finanzdienstleistungsaufsicht"),
                        ("Änderung der Verordnung über Anforderungen an elektronische", "Wertpapierregister")):
        text = (f"Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\n{title}\n{rest}\n"
                "Die Verordnung vom 29. April 2002 wird wie folgt geändert:\n1.\n§ 8 wird gestrichen.\n"
                "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n")
        assert structure.parse(text).articles[0].title == f"{title} {rest}"

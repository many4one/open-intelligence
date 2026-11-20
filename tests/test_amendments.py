"""Amending instructions (Änderungen) of amending Artikel and the amended provisions they target."""

from open_intelligence.comparison import amendments

BILL = """Der Bundestag hat das folgende Gesetz beschlossen:
Artikel 1
Änderung des Bürgerlichen Gesetzbuchs
Das Bürgerliche Gesetzbuch in der Fassung der Bekanntmachung vom 2. Januar 2002 wird wie folgt geändert:
1.

Die Inhaltsübersicht wird wie folgt geändert:
a)

Die Angabe zu Untertitel 4 wird ersetzt.
2.

In § 79a Absatz 1 Satz 1 wird die Angabe „alt“ durch die Angabe „neu“ ersetzt.
3.

§ 356b wird wie folgt geändert:
a)

Nach Absatz 1 wird der folgende Absatz 1a eingefügt:
„(1a) Der Widerruf ist zu erklären bei Verträgen,
1.

die durch ein Grundpfandrecht besichert sind,
2.

die zinsfrei sind.“
\fDrucksache 21/1851

– 8 –

b)

Absatz 3 wird gestrichen.
4.

\fDrucksache 21/1851

– 9 –

§ 356f wird gestrichen.
5.

Nach § 356b wird der folgende § 356c eingefügt:
„§ 356c
Neue Vorschrift
Text.“
6.

In den §§ 491 und 492 wird jeweils das Wort „Darlehen“ ersetzt.
7.

Anlage 4 wird gestrichen.
Artikel 2
Änderung des Einführungsgesetzes zum Bürgerlichen Gesetzbuche
Das Einführungsgesetz wird wie folgt geändert:
1.

Artikel 247 wird wie folgt geändert:
a)

§ 6 wird wie folgt geändert:
aa)

Absatz 1 wird ersetzt.
b)

Die Überschrift wird ersetzt.
Artikel 3
Änderung des Gesetzes über die Musterfeststellung
Das Gesetz wird wie folgt geändert:
1.

§ 2 wird gestrichen.
Artikel 4
Inkrafttreten
Dieses Gesetz tritt am Tag nach der Verkündung in Kraft.
"""


def found(text=BILL):
    return [(i.article, i.number, i.sub, i.law_key, i.kind, i.target) for i in amendments.read(text)]


def test_instructions_are_numbered_outside_quotes_and_name_their_target():
    assert found()[:9] == [
        ("1", "1", None, "BGB", "sonstige", None),
        ("1", "2", None, "BGB", "§", "79a"),
        ("1", "3", None, "BGB", "§", "356b"),
        ("1", "4", None, "BGB", "§", "356f"),
        ("1", "5", None, "BGB", "§", "356c"),          # the inserted §, not the one it follows
        ("1", "6", None, "BGB", "§", "491"),
        ("1", "6", None, "BGB", "§", "492"),            # one instruction, two targets
        ("1", "7", None, "BGB", "Anlage", "4"),
        ("2", "1", "a", "EGBGB", "Artikel §", "247 § 6")]


def test_an_artikel_of_an_amended_law_is_split_by_its_paragraphs_and_the_rest_stays_with_the_artikel():
    assert found()[9:11] == [("2", "1", "b", "EGBGB", "Artikel", "247"),
                             ("3", "1", None, "Gesetz über die Musterfeststellung", "§", "2")]


def test_spans_cover_the_whole_instruction_including_its_quoted_text():
    instructions = amendments.read(BILL)
    three = next(i for i in instructions if i.number == "3")
    text = BILL[three.start:three.end]
    assert text.startswith("3.\n") and "„(1a) Der Widerruf" in text and "Absatz 3 wird gestrichen." in text
    assert "§ 356f" not in text
    assert three.head == "§ 356b wird wie folgt geändert:"


def test_units_group_instructions_by_amended_provision():
    units = amendments.units(amendments.read(BILL))
    assert [u.key for u in units][:4] == ["BGB|sonstige", "BGB|§ 79a", "BGB|§ 356b", "BGB|§ 356f"]
    assert next(u for u in units if u.key == "BGB|§ 491").label == "BGB § 491"
    assert next(u for u in units if u.key == "EGBGB|Artikel 247 § 6").label == "EGBGB Artikel 247 § 6"
    assert next(u for u in units if u.key == "BGB|sonstige").label == "BGB: Sonstige Änderungen"


def test_law_names_and_their_abbreviations():
    assert amendments.law_of("Änderung des Bürgerlichen Gesetzbuchs") == ("Bürgerliches Gesetzbuch", "BGB")
    assert amendments.law_of("Änderung des Kreditwesengesetzes") == ("Kreditwesengesetz", "KWG")
    assert amendments.law_of("Weitere Änderung des Einkommensteuergesetzes") == ("Einkommensteuergesetz", "EStG")
    assert amendments.law_of("Änderung der Preisangabenverordnung") == ("Preisangabenverordnung", "PAngV")
    assert amendments.law_of("Änderung des Gesetzes über die Musterfeststellung") == (
        "Gesetz über die Musterfeststellung", None)
    assert amendments.law_of("Inkrafttreten") is None


def test_an_inserted_instruction_number_with_a_letter_follows_its_number():
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n1.\n§ 1 wird gestrichen.\n9.\n§ 9 wird gestrichen.\n"
            "2.\n§ 2 wird gestrichen.\n2a.\n§ 2a wird gestrichen.\n3.\n§ 3 wird gestrichen.\n")
    assert [(i.number, i.target) for i in amendments.read(text)] == [
        ("1", "1"), ("2", "2"), ("2a", "2a"), ("3", "3")]   # "9." in between is out of sequence


def test_text_on_the_number_line_and_artikel_with_one_unnumbered_instruction():
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n1. § 18a wird wie folgt geändert:\na)\nAbsatz 1 wird ersetzt.\n"
            "2. In § 25 Absatz 2 wird das Wort „alt“ ersetzt.\n"
            "Artikel 2\nÄnderung der Institutsvergütungsverordnung\n"
            "Die Institutsvergütungsverordnung vom 16. Dezember 2013 (BGBl. I S. 4270), die zuletzt durch Artikel 1\n"
            "der Verordnung vom 14. Februar 2023 geändert worden ist, wird wie folgt geändert:\n"
            "§ 5 Absatz 1 Nummer 4 und 5 wird durch die folgenden Nummern 4 bis 5a ersetzt:\n„4.\nsie nicht …;\n5.\n…“.\n"
            "Artikel 3\nÄnderung des Börsengesetzes\n"
            "In § 3 Absatz 1 des Börsengesetzes vom 16. Juli 2007 (BGBl. I S. 1330), das zuletzt durch Artikel 2 des "
            "Gesetzes vom 1. Mai 2024 geändert worden ist, wird die Angabe „alt“ durch die Angabe „neu“ ersetzt.\n"
            "Artikel 4\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n")
    assert [(i.article, i.number, i.law_key, i.kind, i.target) for i in amendments.read(text)] == [
        ("1", "1", "KWG", "§", "18a"), ("1", "2", "KWG", "§", "25"),
        ("2", "1", "Institutsvergütungsverordnung", "§", "5"), ("3", "1", "BörsG", "§", "3")]


def test_a_page_number_merged_into_the_first_instruction_number():
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Unterlassungsklagengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n\n\f- 33 1.\n\nDrucksache 434/25\n\n"
            "§ 2 Absatz 2 Nummer 14 wird ersetzt.\n\n2.\n\n§ 14 Absatz 1 wird ersetzt.\n")
    assert [(i.number, i.law_key, i.kind, i.target) for i in amendments.read(text)] == [
        ("1", "UKlaG", "§", "2"), ("2", "UKlaG", "§", "14")]


def test_a_list_letter_before_a_table_of_contents_instruction_is_skipped():
    body = "1.\n\nb)\n\nIn der Inhaltsübersicht wird die Angabe zu den §§ 18 und 19 durch die folgende Angabe ersetzt:\n„§ 18“."
    assert [(i.kind, i.target) for i in amendments.read_body(body, "Preisangabenverordnung", "PAngV")] == [
        ("sonstige", None)]


def test_a_bracketed_note_after_the_artikel_title_is_not_part_of_the_law_name():
    # Referentenentwürfe note the planned entry into force after the title (BMF, Altersvorsorgereformgesetz)
    assert amendments.law_of("Weitere Änderung des Einkommensteuergesetzes [1.1.2027]") == (
        "Einkommensteuergesetz", "EStG")
    assert amendments.law_of("Änderung der Altersvorsorge-Durchführungsverordnung [TnV]") == (
        "Altersvorsorge-Durchführungsverordnung", None)


MISPLACED = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
             "Das Gesetz wird wie folgt geändert:\n1.\n\n§ 5 wird gestrichen.\n\n2.\n\n"
             "§ 6 wird durch den folgenden § 6 ersetzt:\n\n„§ 6\nVerordnung\n\n"
             # the extraction put the number of the next instruction into the quoted list
             "3.\n\n1.\n\nzu den Informationspflichten,\n\n2.\n\nzu den Mustern.“\n\n"
             "§ 7 wird wie folgt geändert:\na)\n\nAbsatz 1 wird gestrichen.\n\n4.\n\n§ 8 wird gestrichen.\n\n"
             "5.\n\n§ 9 wird gestrichen.\n")


def test_a_lost_instruction_number_does_not_swallow_the_following_instructions():
    found = amendments.read(MISPLACED)
    assert [(i.number, i.target, i.number_inferred) for i in found] == [
        ("1", "5", False), ("2", "6", False), ("3", "7", True), ("4", "8", False), ("5", "9", False)]
    six, seven = found[1], found[2]
    assert "„§ 6" in MISPLACED[six.start:six.end] and "§ 7 wird" not in MISPLACED[six.start:six.end]
    assert MISPLACED[seven.start:seven.end].startswith("§ 7 wird wie folgt geändert:")


def test_a_skipped_number_without_an_unnumbered_head_is_still_followed():
    text = MISPLACED.replace("§ 7 wird wie folgt geändert:\na)\n\nAbsatz 1 wird gestrichen.\n\n", "")
    found = amendments.read(text)
    assert [(i.number, i.target) for i in found] == [("1", "5"), ("2", "6"), ("4", "8"), ("5", "9")]


def test_coordinated_law_names_keep_their_hyphen_and_lose_the_genitive():
    assert amendments.law_of("Änderung des Wertpapiererwerbs- und Übernahmegesetzes") == (
        "Wertpapiererwerbs- und Übernahmegesetz", "WpÜG")
    assert amendments.law_of("Änderung des Sanierungs- und Abwicklungsgesetzes") == (
        "Sanierungs- und Abwicklungsgesetz", "SAG")
    assert amendments.law_of("Änderung des Gesetzes für dringliche Änderungen im Finanzmarkt- und Steuerbereich") == (
        "Gesetz für dringliche Änderungen im Finanzmarkt- und Steuerbereich", None)


def test_an_unclosed_quote_before_the_artikel_does_not_hide_their_instructions():
    # BT-Drs. 21/2507: a „ in the preamble is never closed
    text = MISPLACED.replace("Der Bundestag hat", "Zum Begriff „Standort siehe unten.\nDer Bundestag hat")
    assert [i.target for i in amendments.read(text)] == ["5", "6", "7", "8", "9"]


# Patterns from BR-Drs. 768/25 and BT-Drs. 21/2507: the extraction puts an instruction's number
# before the last sub-item of the instruction before it, or several numbers before their heads.
AHEAD = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Einkommensteuergesetzes\n"
         "Das Gesetz wird wie folgt geändert:\n1.\n\n§ 10a wird wie folgt geändert:\na)\n\nAbsatz 1 wird gestrichen.\n"
         "b)\n\nNach Absatz 2 Satz 3 wird der folgende Satz eingefügt:\n„Absatz 1 Satz 5 ist anzuwenden.“\n\n"
         "c)\n2.\n\nIn Absatz 3 Satz 3 und 4 wird jeweils die Angabe „60 Euro“ durch die Angabe\n„120 Euro“ ersetzt.\n\n"
         "§ 22 Nummer 5 Satz 7 wird durch den folgenden Satz ersetzt:\n„Bei erstmaligem Bezug.“\n\n"
         "3.\n\n§ 52 wird wie folgt geändert:\na)\n\nAbsatz 1 wird gestrichen.\n\n"
         "\f-5e)\n4.\n\nDrucksache 768/25\n\nDer bisherige Absatz 51a wird zu Absatz 51b.\n\n"
         "§ 79 wird wie folgt geändert:\na)\n\nIn Satz 2 wird die Angabe „60“ ersetzt.\n\n"
         "5.\n\n6.\n\n§ 82 wird gestrichen.\n\n§ 84 wird wie folgt geändert:\na)\n\nSatz 1 wird gestrichen.\n\n"
         "7.\n\n§ 86 wird gestrichen.\n")


def test_numbers_ahead_of_their_heads_get_the_heads_in_order():
    found = amendments.read(AHEAD)
    assert [(i.number, i.target) for i in found] == [
        ("1", "10a"), ("2", "22"), ("3", "52"), ("4", "79"), ("5", "82"), ("6", "84"), ("7", "86")]
    first, second, fourth = found[0], found[1], found[3]
    # the sub-item text stays with the instruction it belongs to
    assert "„120 Euro“ ersetzt." in AHEAD[first.start:first.end]
    assert AHEAD[second.start:second.end].startswith("§ 22 Nummer 5")
    assert AHEAD[fourth.start:fourth.end].startswith("§ 79 wird")
    assert [i.head_moved for i in found] == [False, True, False, True, True, True, False]


def test_a_numbered_list_of_relative_instructions_is_left_alone():
    # an Artikel whose only target is named before the list: no § heads to move to
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "§ 5 des Gesetzes wird wie folgt geändert:\n1.\n\nIn Absatz 1 wird die Angabe „a“ ersetzt.\n\n"
            "2.\n\nAbsatz 2 wird gestrichen.\n")
    assert [(i.number, i.head_moved) for i in amendments.read(text)] == [("1", False), ("2", False)]


def test_a_hyphen_after_und_does_not_make_another_law():
    assert amendments.law_of("Änderung der Wertpapierdienstleistungs-Verhaltens- und -Organisationsverordnung") == \
        amendments.law_of("Änderung der Wertpapierdienstleistungs-Verhaltens- und Organisationsverordnung")


def test_a_number_whose_head_the_extraction_lost_is_not_given_a_later_head():
    # BT-Drs. 21/2507, Spruchverfahrensgesetz: "2." is followed by its sub-items, its head is missing
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n1.\n\n§ 1 wird gestrichen.\n\n2.\n\na)\n\n"
            "In Nummer 6 wird die Angabe „a“ ersetzt.\n\nb)\n\nNummer 7 wird gestrichen.\n\n"
            "§ 5 Satz 1 wird wie folgt geändert:\na)\n\nNummer 7 wird gestrichen.\n")
    assert [(i.number, i.target, i.head_moved) for i in amendments.read(text)] == [
        ("1", "1", False), ("2", None, False)]


def test_a_number_between_a_head_and_its_sub_items_gets_the_next_head():
    # Standortfördergesetz, Artikel 42: "4. § 11 … geändert: [page] 5. a) … b) … § 15 …"
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Kreditwesengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n1.\n\n§ 11 Absatz 9 Satz 1 wird wie folgt geändert:\n\n\f- 62 -\n\n"
            "2.\n\na) In den Nummern 1 und 4 wird die Angabe „a“ ersetzt.\n\nb) Nummer 5 wird gestrichen.\n\n"
            "Nach § 15 Absatz 5 wird der folgende Absatz 5a eingefügt:\n„(5a) Text.“\n\n3.\n\n§ 16 wird gestrichen.\n")
    found = amendments.read(text)
    assert [(i.number, i.target, i.head_moved) for i in found] == [("1", "11", False), ("2", "15", True), ("3", "16", False)]
    assert "b) Nummer 5 wird gestrichen." in text[found[0].start:found[0].end]


def test_a_number_between_two_sub_items_gets_the_next_head():
    # BT-Drs. 21/2507, Börsengesetz: "7. § 12 …: a) … ersetzt. 8. b) Absatz 2 wird gestrichen. § 16 …"
    text = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Börsengesetzes\n"
            "Das Gesetz wird wie folgt geändert:\n1.\n\n§ 12 wird wie folgt geändert:\na)\n\n"
            "In Absatz 1 wird die Angabe „Abs. 4“ durch die Angabe „Absatz 10“ ersetzt.\n\n2.\n\n"
            "b) Absatz 2 wird gestrichen.\n\n§ 16 Absatz 2 wird wie folgt geändert:\na)\n\nSatz 1 wird gestrichen.\n")
    assert [(i.number, i.target, i.head_moved) for i in amendments.read(text)] == [("1", "12", False), ("2", "16", True)]


def test_tax_company_and_identity_laws_of_the_pilot_have_their_abbreviations():
    # Mindeststeuer, CSRD and eIDAS bills (pilot BdB): citations use these abbreviations
    for title, abbreviation in (("Änderung des Mindeststeuergesetzes", "MinStG"),
                                ("Änderung des Außensteuergesetzes", "AStG"),
                                ("Änderung des Einführungsgesetzes zum Handelsgesetzbuch", "EGHGB"),
                                ("Änderung des Einführungsgesetzes zum Aktiengesetz", "EGAktG"),
                                ("Änderung des Gesetzes betreffend die Gesellschaften mit beschränkter Haftung", "GmbHG"),
                                ("Änderung des Genossenschaftsgesetzes", "GenG"),
                                ("Änderung des Publizitätsgesetzes", "PublG"),
                                ("Änderung des Lieferkettensorgfaltspflichtengesetzes", "LkSG"),
                                ("Änderung des Vertrauensdienstegesetzes", "VDG"),
                                ("Änderung des Onlinezugangsgesetzes", "OZG"),
                                ("Änderung des Personalausweisgesetzes", "PAuswG")):
        assert amendments.law_of(title)[1] == abbreviation, title

"""Regressions from the quality audit of 22.11.2026 (Finanzwende cases Mindeststeuer and
Altersvorsorge). Each test uses the passage of the stored original (text as pdftotext gives it)
in which the error occurred; the citation names printed matter and the place."""

from open_intelligence.comparison import amendments, history, run as comparison

ENACTING = "Der Bundestag hat das folgende Gesetz beschlossen:\n"
END = "\nArtikel 9\nInkrafttreten\nDieses Gesetz tritt am Tag nach der Verkündung in Kraft.\n"

# BR-Drs. 428/25, page 5/6: page number "- 5 -" glued to instruction 6 ("\f-56.").
MINSTG_PAGE_GLUE = (
    ENACTING + "Artikel 1\nÄnderung des Mindeststeuergesetzes\nDas Mindeststeuergesetz wird wie folgt geändert:\n"
    + "".join(f"{n}.\n\nIn § {n + 9} wird die Angabe „alt“ durch die Angabe „neu“ ersetzt.\n" for n in range(1, 5)) +
    "\n\n5.\n\nIn § 15 Absatz 2 Nummer 3 wird die Angabe „Rechnungslegungsstandstandards“\ndurch die Angabe "
    "„Rechnungslegungstandards“ ersetzt.\n\n\x0c-56.\n\nDrucksache 428/25\n\n§ 18 wird wie folgt geändert:\na)\n\n"
    "Nummer 14 wird durch die folgende Nummer 14 ersetzt:\n„14. vermehrt oder vermindert um Anpassungen nach den "
    "Teilen 6 und 7 (§§ 64\nbis 67 und 69 bis 74).“\n\nb)\n\nNummer 15 wird gestrichen.\n\n7.\n\n"
    "In § 26 Absatz 2 Satz 1 wird die Angabe „alt“ durch die Angabe „neu“ ersetzt.\n" + END)

# Referentenentwurf BMF 01.12.2025 (Altersvorsorge), Artikel 1: page "- 7 -" glued to instruction 1 ("\f-71.").
ESTG_PAGE_GLUE = (
    ENACTING + "Artikel 1\nÄnderung des Einkommensteuergesetzes [TnV]\nDas Einkommensteuergesetz in der Fassung der "
    "Bekanntmachung vom 8. Oktober\n2009 (BGBl. I S. 3366, 3862), das zuletzt durch Artikel 1 des Gesetzes vom "
    "14. Juli 2025\n(BGBl. 2025 I Nr. 161) geändert worden ist, wird wie folgt geändert:\n\n\x0c-71.\n\n"
    "Bearbeitungsstand: 01.12.2025 11:21\n\n§ 82 wird wie folgt geändert:\na)\n\nAbsatz 1 Satz 8 wird durch den "
    "folgenden Satz ersetzt:\n„Bei einer Wiederaufnahme der Selbstnutzung gelten\n1.\n\nim Beitragsjahr des "
    "Wegzugs auch die nach dem Wegzug und\n\n2.\n\nim Beitragsjahr des Wiedereinzugs auch die vor dem "
    "Wiedereinzug\n\ngeleisteten Beiträge als Altersvorsorgebeiträge nach\nSatz 1.“\nb)\n\nAbsatz 5 wird "
    "gestrichen.\n\n2.\n\nIn § 90 Absatz 4 Satz 1 Nummer 3 wird die Angabe „von Amts wegen“ durch die Angabe "
    "„nach Nummer 1, 2 oder 4“ ersetzt.\n\n3.\n\n§ 92 Satz 1 Nummer 2 wird durch die folgende Nummer 2 ersetzt:\n"
    "„2.\n\ndie Ermittlungsergebnisse (§ 90) im abgelaufenen Beitragsjahr,“.\n" + END)

FVG_INTRO = ("Artikel 2\nÄnderung des Finanzverwaltungsgesetzes\nDas Finanzverwaltungsgesetz in der Fassung der "
             "Bekanntmachung vom 4. April 2006 (BGBl. I S. 846,\n1202) wird wie folgt geändert:\n")
FVG_TAIL = ("a)\n\nIn Nummer 48 wird die Angabe „Abgabenordnung.“ durch die Angabe „Abgabenordnung;“ ersetzt.\n\n2.\n\n"
            "Absatz 1a Satz 2 wird durch den folgenden Satz ersetzt:\n„Dies gilt nicht für Fälle des Absatzes 1 Satz 1 "
            "Nummer 1, 5, 48 und 49.“\n")
# BR-Drs. 428/25: the § in instruction 1, instruction 2 names only "Absatz 1a".
FVG_BR = ENACTING + FVG_INTRO + "1.\n\n§ 5 Absatz 1 Satz 1 wird wie folgt geändert:\n" + FVG_TAIL + END
# BT-Drs. 21/1865: the § once for the whole Artikel ("§ 5 wird wie folgt geändert: 1. Absatz 1 …").
FVG_BT = ENACTING + FVG_INTRO + "§ 5 wird wie folgt geändert:\n1.\n\nAbsatz 1 Satz 1 wird wie folgt geändert:\n" + FVG_TAIL + END


def targets(text):
    return [(i.number, i.kind, i.target) for i in amendments.read(text)]


def test_a_page_number_glued_to_the_instruction_number_does_not_lose_the_instruction():
    found = targets(MINSTG_PAGE_GLUE)
    assert ("6", "§", "18") in found
    fifteen = next(i for i in amendments.read(MINSTG_PAGE_GLUE) if i.target == "15")
    assert "§ 18" not in MINSTG_PAGE_GLUE[fifteen.start:fifteen.end]  # § 18 no longer inside § 15


def test_a_glued_page_number_at_the_start_of_an_artikel_keeps_all_its_instructions():
    assert targets(ESTG_PAGE_GLUE) == [("1", "§", "82"), ("2", "§", "90"), ("3", "§", "92")]


def test_a_page_number_that_does_not_continue_the_counting_is_not_an_instruction():
    text = MINSTG_PAGE_GLUE.replace("\x0c-56.", "\x0c-58.")  # would be instruction 8 after 5: not read
    assert "8" not in [n for n, _, _ in targets(text)]


def test_an_artikel_that_amends_one_paragraph_names_it_once_for_all_its_instructions():
    assert targets(FVG_BT) == [("1", "§", "5"), ("2", "§", "5")]


def test_an_instruction_naming_only_an_absatz_belongs_to_the_paragraph_before():
    assert targets(FVG_BR) == [("1", "§", "5"), ("2", "§", "5")]


def test_both_printings_of_the_artikel_give_the_same_amended_provision():
    result = history.build([history.Version("T2", "gesetzentwurf", None, FVG_BR, "a"),
                                    history.Version("T3", "gesetzentwurf", None, FVG_BT, "b")]).as_dict()["amended"]
    assert [c["label"] for c in result["chains"]] == ["FVG § 5"]
    assert [s["state"] for s in result["chains"][0]["steps"]] == ["erste Fassung", "unverändert"]


AMEND = ENACTING + "Artikel 1\nÄnderung des Einkommensteuergesetzes\nDas Einkommensteuergesetz wird wie folgt geändert:\n1.\n\n{}\n" + END


def amended_step(earlier, later, head=("", "")):
    versions = [history.Version("T1", "gesetzentwurf", None, head[0] + AMEND.format(earlier), "a"),
                history.Version("T2", "gesetzentwurf", None, head[1] + AMEND.format(later), "b")]
    return history.build(versions).amended[0].steps[1]


def amended_states(earlier, later, head=("", "")):
    return amended_step(earlier, later, head).as_dict()


def marks(step):
    """What the page marks in a step's text: (kind, text) of every changed or removed segment."""
    return [(s.kind, s.text) for s in step.shown if s.kind != "text"]


def test_a_word_split_or_joined_by_the_extraction_is_no_change():
    # BR-Drs. 768/25 vs BT-Drs. 21/4088, § 82 EStG ("Abga benordnung") and BR-Drs. 428/25, § 7 MinStG ("Gesetzeskeine")
    step = amended_states("In § 82 wird die Angabe „Abgabenordnung“ ersetzt.", "In § 82 wird die Angabe „Abga benordnung“ ersetzt.")
    assert step["state"] == "unverändert" and step["diff"] == []
    step = amended_states("In § 7 gilt für Zwecke dieses Gesetzeskeine Ausnahme.", "In § 7 gilt für Zwecke dieses Gesetzes keine Ausnahme.")
    assert step["state"] == "unverändert"


def test_a_spelling_correction_printed_in_both_forms_is_editorial():
    # BR-Drs. 428/25 p. 18 prints "zu Grunde zu legen", BT-Drs. 21/1865 "zugrunde zu legen" (§ 82b Abs. 5 MinStG)
    step = amended_states("In § 82b ist der Mindeststeuersatz zu Grunde zu legen.", "In § 82b ist der Mindeststeuersatz zugrunde zu legen.")
    assert step["state"] == history.State.EDITORIAL == "redaktionell geändert"
    assert step["diff"] == [{"op": "replace", "old": "zu Grunde", "new": "zugrunde", "kind": "Schreibweise"}]


BR_HEAD = "Bundesrat Drucksache 428/25\nGesetzentwurf der Bundesregierung\nEntwurf eines Gesetzes zur Anpassung des Mindeststeuergesetzes\nA. Problem und Ziel\n"
BT_HEAD = "Deutscher Bundestag Drucksache 21/1865\nGesetzentwurf der Bundesregierung\nEntwurf eines Gesetzes zur Anpassung des\nMindeststeuergesetzes\nA. Problem und Ziel\n"


def test_a_changed_word_between_printings_with_the_same_title_is_a_change():
    # BR-Drs. 428/25 → BT-Drs. 21/1865: same government bill, same title; § 93 "Ergänzungsteuer" →
    # "Ergänzungssteuer" and § 87a "Nummer" → "Absatz" are other words, not a listed spelling
    step = amended_states("In § 93 wird die Ergänzungsteuer erhoben.", "In § 93 wird die Ergänzungssteuer erhoben.", head=(BR_HEAD, BT_HEAD))
    assert step["state"] == "geändert"
    step = amended_states("In § 87a wird die Angabe „Nummer 2“ ersetzt.", "In § 87a wird die Angabe „Absatz 2“ ersetzt.", head=(BR_HEAD, BT_HEAD))
    assert step["state"] == "geändert" and step["diff"] == [{"op": "replace", "old": "Nummer", "new": "Absatz"}]


def test_an_extraction_artefact_next_to_a_changed_word_keeps_only_the_change():
    step = amended_states("In § 82 gilt die Abga benordnung weiterhin.", "In § 82 gilt die Abgabenordnung sofort.")
    assert step["state"] == "geändert"
    assert step["diff"] == [{"op": "replace", "old": "weiterhin", "new": "sofort"}]


def test_a_spelling_next_to_a_changed_word_is_a_change_with_both_shown():
    step = amended_states("In § 84 ist zu Grunde weiterhin zu legen.", "In § 84 ist zugrunde sofort zu legen.")
    assert step["state"] == "geändert"
    assert step["diff"] == [{"op": "replace", "old": "zu Grunde", "new": "zugrunde", "kind": "Schreibweise"},
                            {"op": "replace", "old": "weiterhin", "new": "sofort"}]


def test_the_detail_page_marks_the_same_words_as_the_result():
    step = amended_step("In § 82 gilt die Abga benordnung weiterhin.", "In § 82 gilt die Abgabenordnung sofort.")
    # the marks come from the comparison that gives the state: the extraction artefact is not marked
    assert step.compared and marks(step) == [("removed", "weiterhin"), ("wording", "sofort")]
    assert "Abgabenordnung" in "".join(s.text for s in step.shown if s.kind == "text")


# BR-Drs. 428/25 p. 13 and BT-Drs. 21/1865 p. 17, § 66 MinStG: the printed structure really differs
# (sub-items "aa)"/"bb)" vs one sentence "vor Nummer 1 … und wird").
MINSTG_66_BR = ("In Absatz 5 wird in der Angabe Nummer 1:\naa) die Angabe „oder ein ähnlicher Geschäftsvorfall“ durch die Angabe "
                "„im Rahmen eines Zusammenschlusses“ ersetzt und\nbb) die Angabe „oder dem“ gestrichen.")
MINSTG_66_BT = ("In Absatz 5 wird in der Angabe vor Nummer 1 die Angabe „oder ein ähnlicher Geschäftsvorfall“ durch\ndie Angabe "
                "„im Rahmen eines Zusammenschlusses“ ersetzt und wird die Angabe „oder dem“ gestrichen.")


def test_a_differently_structured_instruction_in_the_original_is_a_change():
    step = amended_states(MINSTG_66_BR.replace("Absatz 5", "§ 66 Absatz 5"), MINSTG_66_BT.replace("Absatz 5", "§ 66 Absatz 5"))
    assert step["state"] == "geändert"
    assert {"op": "insert", "old": "", "new": "vor"} in step["diff"]


AVDV_INTRO = (ENACTING + "Artikel 9\nÄnderung der Altersvorsorge-Durchführungsverordnung\nDie Altersvorsorge-"
              "Durchführungsverordnung wird wie folgt geändert:\n")
AVDV_REST = ("a)\n\nIn Absatz 1 wird die Angabe „die Familienkassen“ durch die Angabe „die Familienkassen der Bundesagentur für "
             "Arbeit“ ersetzt.\n\nb)\n\nAbsatz 2a wird gestrichen.\n\n§ 9 wird durch den folgenden § 9 ersetzt:\n\n„§ 9\n"
             "Besondere Mitteilungspflicht“\n" + END)
# BR-Drs. 768/25 p. 31/32: "1. § 5 wird wie folgt geändert:" ends the page; pdftotext puts the "2." of the
# next instruction (§ 9, page 32) after the page header, before "a)".
AVDV_BR = AVDV_INTRO + "1.\n\n§ 5 wird wie folgt geändert:\n\n\x0cDrucksache 768/25\n\n2.\n\n- 32 -\n\n" + AVDV_REST
# BT-Drs. 21/4088 p. 34: both numbers before the heads.
AVDV_BT = AVDV_INTRO + "1.\n\n2.\n\n§ 5 wird wie folgt geändert:\n" + AVDV_REST


def test_an_instruction_number_the_extraction_moved_is_not_compared_as_a_word():
    result = history.build([history.Version("T3", "gesetzentwurf", None, AVDV_BR, "a"),
                                    history.Version("T4", "gesetzentwurf", None, AVDV_BT, "b")]).as_dict()["amended"]
    five = next(c for c in result["chains"] if c["label"].endswith("§ 5"))
    assert [s["state"] for s in five["steps"]] == ["erste Fassung", "unverändert"]
    assert five["steps"][0]["instructions"][0]["blank"]  # the place of the moved "2." is kept, not deleted


def test_a_page_header_inside_an_earlier_version_does_not_make_shared_wording_look_new():
    # Referentenentwurf 08.08.2025 (page 21/22) vs BR-Drs. 428/25, § 87 Abs. 1 Satz 2 MinStG
    t1 = ("Sofern die Anforderungen für den CbCR-Safe-Harbour für ein getestetes\n\n\x0c- 21 -\n\n"
          "Bearbeitungsstand: 05.08.2025 07:36\n\nSteuerhoheitsgebiet nicht erfüllt sind oder nach diesem Gesetz "
          "erforderliche Anpassungen unterblieben sind, scheidet die Anwendung des § 84 aus.")
    t2 = ("Sofern die Anforderungen für den CbCR-Safe-Harbour für ein getestetes Steuerhoheitsgebiet nicht erfüllt "
          "sind oder nach diesem Gesetz erforderliche Anpassungen unterblieben sind, scheidet die Anwendung des § 84 aus.")
    statement = ("Nach § 87 Abs. 1 S. 2 MinStG-E soll, sofern die Anforderungen für den CbCR-Safe-Harbour für ein "
                 "getestetes Steuerhoheitsgebiet nicht erfüllt sind, die Anwendung ausscheiden.")
    documents = [{"key": "S1", "role": "source", "text": statement},
                 {"key": "T1", "role": "target", "text": t1}, {"key": "T2", "role": "target", "text": t2}]
    pairs = {(p["source"], p["target"]): p for p in comparison.compare(documents)}
    rows = pairs[("S1", "T2")]["matches"]
    assert rows and all(row["new_vs_earlier"] is False for row in rows)


def test_numbers_separated_by_a_comma_are_not_joined_like_an_extraction_artefact():
    # "Nummer 1, 2 oder 3" and "Nummer 12 oder 3" have the same digits, but a comma stands between 1 and 2
    step = amended_states("In § 10 werden die Fälle der Nummer 1, 2 oder 3 erfasst.",
                          "In § 10 werden die Fälle der Nummer 12 oder 3 erfasst.")
    assert step["state"] == "geändert"
    assert step["diff"] == [{"op": "replace", "old": "1 2", "new": "12"}]
    assert marks(amended_step("In § 10 werden die Fälle der Nummer 1, 2 oder 3 erfasst.",
                              "In § 10 werden die Fälle der Nummer 12 oder 3 erfasst.")) == [("removed", "1 2"), ("wording", "12")]


def test_a_word_split_at_a_line_break_is_still_an_extraction_artefact():
    step = amended_states("In § 82 gilt die Abgaben-\nordnung.", "In § 82 gilt die Abga\nbenordnung.")
    assert step["state"] == "unverändert"


def test_a_word_hyphenated_across_a_page_break_is_one_word():
    # BT-Drs. 21/4088, § 82 EStG: "Abga-" ends the page, "benordnung" follows after the page header
    from open_intelligence.comparison import history
    text = history.clean("die Abga-\n\n\x0cDeutscher Bundestag – 21. Wahlperiode\n\n– 12 –\n\nDrucksache 21/4088\n\nbenordnung gilt")
    assert [w.norm for w in history.words(text)] == ["die", "abgabenordnung", "gilt"]


def test_digits_separated_by_spaces_are_never_joined_like_an_extraction_artefact():
    # a struck-out amount in a register text ("1 800 3 000 Euro") is not the number "18003000"
    step = amended_states("In § 10a werden bis zu 1 800 3 000 Euro abgezogen.", "In § 10a werden bis zu 18003000 Euro abgezogen.")
    assert step["state"] == "geändert"
    assert step["diff"] == [{"op": "replace", "old": "1 800 3 000", "new": "18003000"}]
    assert marks(amended_step("In § 10a werden bis zu 1 800 3 000 Euro abgezogen.",
                              "In § 10a werden bis zu 18003000 Euro abgezogen.")) == [("removed", "1 800 3 000"),
                                                                                    ("wording", "18003000")]


def test_letters_and_digits_mixed_are_not_joined_either():
    step = amended_states("In § 5 gilt Nummer 5 c weiter.", "In § 5 gilt Nummer 5c weiter.")
    assert step["state"] == "geändert"


def test_a_page_header_of_the_federal_law_gazette_is_no_change():
    # BGBl. 2026 I Nr. 156 (verkündete Fassung des Altersvorsorgereformgesetzes), page 2/3, § 90 EStG:
    # the running head of the gazette and "Seite 2 von 24" stand inside the instruction
    earlier = "In § 90 Absatz 4 Satz 1 Nummer 3 wird die Angabe „von Amts wegen“ durch die Angabe ersetzt."
    later = ("In § 90 Absatz 4 Satz 1 Nummer 3 wird die Angabe „von Amts\n\n\x0cBundesgesetzblatt Jahrgang 2026 Teil I "
             "Nr. 156, ausgegeben zu Bonn am 29. Mai 2026\n\nSeite 2 von 24\n\nwegen“ durch die Angabe ersetzt.")
    step = amended_states(earlier, later)
    assert step["state"] == "unverändert" and step["diff"] == []
    assert history.clean("a\n\x0cBundesgesetzblatt Jahrgang 2026 Teil I Nr. 156, ausgegeben zu Bonn am 29. Mai 2026\n"
                         "Seite 3 von 24\nb") == "a\nb"
    assert amendments._HEADER.fullmatch("Seite 12 von 24")
    assert amendments._HEADER.fullmatch("Bundesgesetzblatt Jahrgang 2026 Teil I Nr. 156, ausgegeben zu Bonn am 29. Mai 2026")


# BR-Drs. 206/26 (Gesetzesbeschluss Altersvorsorgereformgesetz), page 8, Artikel 3: the extraction moved the
# instruction numbers "2." and "3." into the quoted new text of instruction 1; their heads stand unnumbered after it
ESTG_TWO_NUMBERS_LOST = (
    ENACTING + "Artikel 3\nWeitere Änderung des Einkommensteuergesetzes\nDas Einkommensteuergesetz, das zuletzt durch "
    "Artikel 1 dieses Gesetzes geändert worden ist, wird wie folgt\ngeändert:\n1.\n\n§ 10a Absatz 6 wird durch den "
    "folgenden Absatz 6 ersetzt:\n„(6) Für die Anwendung der Absätze 1 bis 5 stehen den Steuerpflichtigen nach Absatz 1 "
    "Satz 4\ndie unbeschränkt einkommensteuerpflichtigen Personen gleich,\n\n2.\n\n3.\n\n1.\n\ndie aus einem "
    "ausländischen gesetzlichen Alterssicherungssystem eine Leistung erhalten,\n\n2.\n\ndie unmittelbar vor dem Bezug "
    "begünstigt waren und\n\n3.\n\ndie noch nicht das 67. Lebensjahr vollendet haben.“\n\n§ 22 Nummer 5 wird wie folgt "
    "geändert:\na)\n\nIn Satz 2 wird die Angabe „§ 92a Absatz 2 Satz 4 Nummer 1“ durch die Angabe „§ 92a Absatz 2 "
    "Satz 3\nNummer 1“ ersetzt.\n\nb)\n\nDie Sätze 5 und 6 werden gestrichen.\n\n§ 52 wird wie folgt geändert:\na)\n\n"
    "Die bisherigen Absätze 30a und 30b werden zu den Absätzen 30b und 30c.\n\n4.\n\nIn § 79 Satz 3 wird jeweils die "
    "Angabe „steuerpflichtig“ durch die Angabe „einkommensteuerpflichtig“ ersetzt.\n\n5.\n\nIn § 82 Absatz 4 Nummer 4 "
    "wird die Angabe „§ 92a Absatz 2 Satz 4 Nummer 1“ durch die Angabe „§ 92a Absatz 2 Satz 3 Nummer 1“ ersetzt.\n" + END)


def test_two_instruction_numbers_moved_into_a_quote_do_not_lose_the_rest_of_the_artikel():
    assert targets(ESTG_TWO_NUMBERS_LOST) == [("1", "§", "10a"), ("2", "§", "22"), ("3", "§", "52"),
                                               ("4", "§", "79"), ("5", "§", "82")]


def test_a_jump_in_the_counting_without_moved_numbers_is_not_bridged():
    # "4." after "1." with no "2." and "3." inside a quote in between: not an instruction (as before)
    text = ESTG_TWO_NUMBERS_LOST.replace("\n\n2.\n\n3.\n\n1.\n\ndie aus", "\n\n1.\n\ndie aus")
    assert [t[0] for t in targets(text)] == ["1"]

"""History of each Vorschrift across the versions (Fassungen) of a law: matching and state."""

from open_intelligence.comparison import history

V1 = """Artikel 1
Gesetz über Kapazitäten
§ 1
Ziel
Ziel ist die Versorgungssicherheit mit Strom in Deutschland.
§ 2
Begriffe
Im Sinne dieses Gesetzes ist eine Anlage jede Einrichtung zur Erzeugung von Strom aus Gas.
§ 3
Altregel
Die Bundesnetzagentur prüft jährlich die Einhaltung der Regeln für alte Anlagen.
§ 4
Verfahren
Gebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben. Die Frist für jedes Gebot
beträgt vier Wochen nach der Bekanntmachung des Gebotstermins.
§ 5
Pönale
Wer die Frist versäumt, zahlt eine Pönale von zehn Prozent des Gebotswerts an den Netzbetreiber.
Artikel 2
Inkrafttreten
Dieses Gesetz tritt am Tag nach der Verkündung in Kraft.
"""

# The next version: § 1 only broken across a page (header, hyphenation), § 2 changed by two
# words, § 3 struck out, § 4 split into §§ 3 and 4, a new § 5, the old § 5 now § 6.
V2 = """Artikel 1
Gesetz über Kapazitäten
§ 1
Ziel
Ziel ist die Versorgungs-
\fDrucksache 293/26

- 2 -
sicherheit mit Strom in Deutschland.
§ 2
Begriffe
Im Sinne dieses Gesetzes ist eine Anlage jede Einrichtung zur Erzeugung von Strom aus Gas oder Wasserstoff.
§ 3
Elektronische Gebote
Gebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben.
§ 4
Frist
Die Frist für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des Gebotstermins.
§ 5
Kostenerstattung
Die Übertragungsnetzbetreiber erhalten ihre Kosten über eine Umlage erstattet.
§ 6
Pönale
Wer die Frist versäumt, zahlt eine Pönale von zehn Prozent des Gebotswerts an den Netzbetreiber.
Artikel 2
Inkrafttreten
Dieses Gesetz tritt am Tag nach der Verkündung in Kraft.
"""

# The third version merges §§ 3 and 4 again into § 3.
V3 = V2.replace("""§ 3
Elektronische Gebote
Gebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben.
§ 4
Frist
Die Frist""", """§ 3
Gebote und Frist
Gebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben. Die Frist""").replace(
    "§ 5\nKostenerstattung", "§ 4\nKostenerstattung").replace("§ 6\nPönale", "§ 5\nPönale")


def run(*texts):
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text) for n, text in enumerate(texts, 1)]
    return history.build(versions).as_dict()


def chain_of(result, version, number):
    index = result["versions"].index(version)
    return next(c for c in result["chains"] if c["steps"][index] and c["steps"][index].get("number") == number)


def states(chain):
    return [step and step["state"] for step in chain["steps"]]


def test_unchanged_across_a_page_break_and_hyphenation():
    result = run(V1, V2)
    ziel = chain_of(result, "T1", "1")
    assert states(ziel) == ["erste Fassung", "unverändert"]
    assert ziel["steps"][1]["link"]["certain"] is True and ziel["steps"][1]["diff"] == []


def test_a_changed_word_is_a_change_with_a_word_diff():
    step = chain_of(run(V1, V2), "T1", "2")["steps"][1]
    assert step["state"] == "geändert" and step["link"]["certain"] is True
    assert step["diff"] == [{"op": "insert", "old": "", "new": "oder Wasserstoff"}]


def test_renumbering_alone_is_no_change_but_is_shown():
    step = chain_of(run(V1, V2), "T1", "5")["steps"][1]
    assert step["number"] == "6" and step["state"] == "unverändert" and step["renumbered_from"] == "5"


def test_struck_out_and_new_provisions():
    result = run(V1, V2)
    assert states(chain_of(result, "T1", "3")) == ["erste Fassung", "gestrichen"]
    new = chain_of(result, "T2", "5")
    assert states(new) == [None, "neu"] and new["steps"][1]["title"] == "Kostenerstattung"


def test_a_split_is_shown_not_silently_assigned():
    result = run(V1, V2)
    kept = chain_of(result, "T1", "4")
    assert kept["steps"][1]["number"] == "4" and kept["steps"][1]["state"] == "geändert"
    assert kept["steps"][1]["link"]["certain"] is False  # other title, part of the text: to be confirmed
    split = chain_of(result, "T2", "3")
    assert split["steps"][1]["state"] == "neu"
    assert split["steps"][1]["split_from"] == {"version": "T1", "article": "1", "number": "4"}


def test_a_merge_is_shown_and_states_follow_each_version():
    result = run(V1, V2, V3)
    merged_away = chain_of(result, "T2", "3")
    assert states(merged_away) == [None, "neu", "gestrichen"]
    assert merged_away["steps"][2]["merged_into"] == {"version": "T3", "article": "1", "number": "3"}
    kept = chain_of(result, "T1", "4")
    assert [s and s.get("number") for s in kept["steps"]] == ["4", "4", "3"]
    assert states(chain_of(result, "T1", "3")) == ["erste Fassung", "gestrichen", None]
    assert states(chain_of(result, "T1", "1")) == ["erste Fassung", "unverändert", "unverändert"]


def test_annexes_have_a_history_of_their_own():
    annex = "Anlage 1 (zu § 4)\nSchwarzstart\nAusgenommen sind Maßnahmen der Netzbetreiber nach Artikel 44.\n"
    later = annex.replace("Netzbetreiber", "Netzbetreiber sowie regulatorisch vorgeschriebene Schwarzstartversuche")
    result = run(V1.replace("Artikel 2\n", annex + "Artikel 2\n"), V2.replace("Artikel 2\n", later + "Artikel 2\n"))
    chain = chain_of(result, "T1", "Anlage 1")
    assert states(chain) == ["erste Fassung", "geändert"] and chain["steps"][1]["kind"] == "anlage"
    assert chain["steps"][1]["diff"] == [{"op": "insert", "old": "",
                                          "new": "sowie regulatorisch vorgeschriebene Schwarzstartversuche"}]
    assert chain_of(result, "T1", "5")["steps"][1]["kind"] == "vorschrift"


def decided(earlier, later, decision):
    (ev, eu), (lv, lu) = earlier, later
    return {"earlier": {"sha256": ev, "unit": eu}, "later": {"sha256": lv, "unit": lu}, "decision": decision,
            "by": "tester", "at": "2026-11-18T10:00:00+00:00"}


def run_decided(decisions, *texts):
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text, f"sha{n}") for n, text in enumerate(texts, 1)]
    return history.build(versions, decisions).as_dict()


def test_a_person_confirms_an_uncertain_match():
    step = chain_of(run_decided([decided(("sha1", "1/4"), ("sha2", "1/4"), "same")], V1, V2), "T1", "4")["steps"][1]
    assert step["number"] == "4" and step["link"]["certain"] is True
    assert step["link"]["decided"] == {"decision": "same", "by": "tester", "at": "2026-11-18T10:00:00+00:00"}


def test_a_person_rejects_a_match_and_one_the_system_did_not_propose():
    result = run_decided([decided(("sha1", "1/4"), ("sha2", "1/4"), "different"),
                          decided(("sha1", "1/3"), ("sha2", "1/5"), "same")], V1, V2)
    four = chain_of(result, "T1", "4")
    assert four["steps"][1]["number"] == "3"  # the next best wording, as a proposal
    assert four["steps"][1]["link"]["certain"] is False
    assert chain_of(result, "T2", "4")["steps"][1]["state"] == "neu"
    forced = chain_of(result, "T1", "3")["steps"][1]
    assert forced["number"] == "5" and forced["state"] == "geändert" and forced["link"]["certain"] is True


def test_proposals_list_what_a_person_should_decide():
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text) for n, text in enumerate((V1, V2), 1)]
    proposals = history.build(versions).proposals()
    assert [(p["kind"], p["earlier"]["number"], p["later"]["number"]) for p in proposals] == [
        ("match", "4", "4"), ("split", "4", "3")]


def test_page_headers_are_dropped_even_after_a_page_number_merged_into_a_list_item():
    segment = "Angaben zum Netz,\n\n\f- 23 9.\n\nDrucksache 293/26\n\ndie Nummer der Messlokation\n"
    assert history.clean(segment) == "Angaben zum Netz,\n\n9.\ndie Nummer der Messlokation\n"
    page = "anzuwenden.\n\n\fDrucksache 293/26\n\n- 34 -\n\nWenn die Gebote gleich sind"
    assert history.clean(page) == "anzuwenden.\n\nWenn die Gebote gleich sind"


def test_spans_point_into_each_version():
    result = run(V1, V2)
    step = chain_of(result, "T1", "2")["steps"][1]
    assert V2[step["start"]:step["end"]].startswith("§ 2\nBegriffe\n")
    assert result["method"] == history.VERSION


MASSGABEN = """Gesetzesbeschluss des Deutschen Bundestages
Der Deutsche Bundestag hat aufgrund der Beschlussempfehlung den Entwurf eines Gesetzes über Kapazitäten
mit beigefügten Maßgaben, im Übrigen unverändert angenommen.
1. § 2 wird wie folgt geändert:
a) Die Wörter „aus Gas“ werden gestrichen.
§ 7
"""


def test_a_version_that_is_only_amending_instructions_is_not_read_as_struck_out_but_as_massgaben():
    result = run(V1, V2, MASSGABEN)
    # not a complete text: its Maßgaben become the last step of every Verlauf, nothing is struck out
    assert result["versions"] == ["T1", "T2", "T3"] and result["skipped"] == []
    assert result["massgaben"]["version"] == "T3"
    assert all(len(c["steps"]) == 3 for c in result["chains"])
    assert not any(c["steps"][2] and c["steps"][2]["state"] == "gestrichen" for c in result["chains"])
    assert all(c["steps"][2]["state"] in ("unverändert", "durch Maßgabe geändert")
               for c in result["chains"] if c["steps"][1] and c["steps"][1]["state"] != "gestrichen")


def test_massgaben_before_the_last_complete_version_stay_skipped():
    result = run(V1, MASSGABEN, V2)
    assert result["versions"] == ["T1", "T3"] and "massgaben" not in result
    assert result["skipped"] == [{"version": "T2", "reason": "nur Maßgaben (Änderungen), kein Volltext"}]


def test_a_version_without_any_vorschrift_is_skipped_when_others_have_some():
    result = run(V1, "<!doctype html><title>Referentenentwurf</title>", V2)
    assert result["versions"] == ["T1", "T3"]
    assert result["skipped"] == [{"version": "T2", "reason": "keine Vorschrift erkannt"}]


def test_page_headers_between_list_letters_are_dropped_too():
    segment = "informiert wurde.“\n\n\fDrucksache 21/1851\n\nc)\n\n–8–\n\nDeutscher Bundestag – 21. Wahlperiode\n\nAbsatz 3 wird ersetzt."
    assert "Bundestag" not in history.clean(segment) and "–8–" not in history.clean(segment)
    assert "c)" in history.clean(segment) and "Absatz 3 wird ersetzt." in history.clean(segment)


def test_hyphenated_compounds_compare_equal_however_the_line_broke():
    def norms(text):
        return [w.norm for w in history.words(text)]
    a = norms("für Allgemein-Verbraucherdarlehensverträge und Kreditinstitute")
    b = norms("für Allgemein-\nVerbraucherdarlehensverträge und Kreditinstitute")
    c = norms("für Allgemein\u00adVerbraucherdarlehensverträge und Kreditinstitute")
    assert a == b == c == ["für", "allgemeinverbraucherdarlehensverträge", "und", "kreditinstitute"]
    assert norms("§§ 491-493") == ["491", "493"]
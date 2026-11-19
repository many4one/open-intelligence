"""Statements per Vorschrift: citations ("zitiert") and shared wording ("Wortlaut geteilt")."""

from open_intelligence.comparison import history, references

T1 = """Artikel 1
Gesetz über Kapazitäten (Kapazitätengesetz – KapG)
§ 1
Ziel
Ziel ist die Versorgungssicherheit mit Strom in Deutschland.
§ 2
Frist
Die Frist für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des Gebotstermins.
Anlage 1 (zu § 2)
Werte
Die Werte ergeben sich aus der Tabelle der Bundesnetzagentur.
Artikel 2
Inkrafttreten
Dieses Gesetz tritt in Kraft.
"""
T2 = T1.replace("""§ 2
Frist""", """§ 2
Gebote
Gebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben.
§ 3
Frist""")


def versions():
    return [history.Version("T1", "referentenentwurf", "2026-04-01", T1, "a" * 64),
            history.Version("T2", "gesetzentwurf", "2026-05-01", T2, "b" * 64)]


def test_citations_name_this_law_another_law_or_none():
    text = ("Wir schlagen vor, § 2 Abs. 3 KapG zu streichen. Nach § 13 EnWG und § 5 des Energiewirtschaftsgesetzes\n"
            "gilt anderes. § 1\nsollte bleiben, ebenso Artikel 1 § 2 und §§ 1 bis 3 KapG-E sowie Anlage 1.")
    found = [(c["kind"], c["article"], c["numbers"], c["law"]) for c in references.citations(text, ("KapG",))]
    assert found == [("§", None, ["2"], "this"), ("§", None, ["13"], "other"), ("§", None, ["5"], "other"),
                     ("§", None, ["1"], "unnamed"), ("§", "1", ["2"], "this"), ("§", None, ["1", "2", "3"], "this"),
                     ("Anlage", None, ["1"], "unnamed")]
    first = references.citations(text, ("KapG",))[0]
    assert text[first["start"]:first["end"]] == "§ 2 Abs. 3 KapG"


def test_other_laws_named_before_on_the_next_line_or_with_an_adjective():
    text = ("Keine Prüfung (CEEAG § 341). Förderung wie im KWK-Bereich (§ 10\nKWKAusV). Nach § 771 des "
            "Bürgerlichen Gesetzbuchs gilt das. Aber § 2\nsollte bleiben.")
    assert [(c["numbers"], c["law"]) for c in references.citations(text, ("KapG",))] == [
        (["341"], "other"), (["10"], "other"), (["771"], "other"), (["2"], "unnamed")]


def test_a_narrow_space_inside_a_citation_is_read():
    assert references.citations("nach § 2 Absatz 1 KapG", ("KapG",))[0]["numbers"] == ["2"]


def build(sources, pairs=()):
    vs = versions()
    result = history.build(vs)
    references.attach(result, vs, sources, list(pairs))
    return result


def chain(result, version, number):
    index = result["versions"].index(version)
    return next(c for c in result["chains"] if c["steps"][index] and c["steps"][index].get("number") == number)


def test_a_citation_counts_in_the_version_current_at_the_statements_date_and_follows_the_chain():
    result = build([{"key": "S1", "date": "2026-04-15", "text": "Bitte § 2 KapG streichen; § 1 bleibt."}])
    frist = chain(result, "T1", "2")  # § 2 in T1, § 3 in T2
    assert [(s["source"], s["relation"], s["version"], s["number"], s["named"]) for s in frist["statements"]] == [
        ("S1", "zitiert", "T1", "2", True)]
    assert [(s["number"], s["named"]) for s in chain(result, "T1", "1")["statements"]] == [("1", False)]
    assert chain(result, "T2", "2").get("statements", []) == []  # the new § 2 of T2 was not meant


def test_unclear_citations_are_listed_not_guessed():
    result = build([{"key": "S1", "date": "2026-03-01", "text": "§ 2 KapG ist zu streng."},
                    {"key": "S2", "date": None, "text": "§ 1 KapG"},
                    {"key": "S3", "date": "2026-05-02", "text": "§ 9 KapG fehlt."}])
    assert [(u["source"], u["reason"]) for u in result["unclear"]] == [
        ("S1", "vor der ersten Fassung"), ("S2", "ohne Datum"), ("S3", "in T2 nicht vorhanden")]


def test_shared_wording_is_attached_to_the_unit_that_holds_it():
    start = T2.index("Gebote werden elektronisch")
    pairs = [{"source": "S1", "target": "T2", "matches": [
        {"target": {"chars": [start, start + 60]}, "equal_tokens": 9, "reference_only": False, "new_vs_earlier": True},
        {"target": {"chars": [0, 5]}, "equal_tokens": 2, "reference_only": True, "new_vs_earlier": False}]},
             {"source": "S1", "target": "T9", "matches": [{"target": {"chars": [0, 9]}, "equal_tokens": 9,
                                                           "reference_only": False, "new_vs_earlier": False}]}]
    result = build([{"key": "S1", "date": "2026-04-20", "text": "Gebote werden elektronisch über die Plattform"}],
                   pairs)
    gebote = chain(result, "T2", "2")
    assert [(s["relation"], s["version"], s["equal_tokens"], s["new_vs_earlier"]) for s in gebote["statements"]] == [
        ("Wortlaut geteilt", "T2", 9, True)]


def test_numbers_with_oder_and_a_spaced_letter_still_reach_the_law_name():
    text = ("ein Bankgeschäft im Sinne des § 1 Absatz 1 Satz 2 Nummern 4 oder 10 des Kreditwesengesetzes und "
            "§ 7 a Abs. 5 VVG sowie § 2 Nrn. 1 bis 3 KapG.")
    assert [(c["numbers"], c["law"]) for c in references.citations(text, ("KapG",))] == [
        (["1"], "other"), (["7a"], "other"), (["2"], "this")]


def test_a_chain_with_i_v_m_takes_the_law_named_at_its_end():
    text = "Darlehen (vgl. §§ 1 Abs. 1, 4 Abs. 1 Nr. 1, Nr. 2 i. V. m. § 1 Abs. 3 BauSparkG). Und § 2 KapG."
    assert [(c["numbers"], c["law"]) for c in references.citations(text, ("KapG",))] == [
        (["1"], "other"), (["1"], "other"), (["2"], "this")]


def test_an_unnamed_citation_whose_title_does_not_fit_is_unclear():
    sources = [{"key": "S1", "date": "2026-04-15",
                "text": "Zu Artikel 1: Verordnung zum KapG\n§ 1 Sachkundeprüfung\nWir begrüßen das.\n§ 2 Frist\nGut so.\n"
                        "§ 1 sollte bleiben."}]
    result = build(sources)
    assert [(u["unit"], u["reason"]) for u in result["unclear"]] == [("1", "anderer Titel: Sachkundeprüfung")]
    assert [s["number"] for c in result["chains"] for s in c.get("statements", [])] == ["1", "2"]


def test_only_a_short_heading_line_counts_as_a_title_and_one_shared_word_fits():
    sources = [{"key": "S1", "date": "2026-04-15", "text": (
        "Zum KapG:\n§ 1 Abs 1 bleibt.\n§ 2 Ab-satz 3 ist gut.\n§ 1 Ziffer 4a erlischt.\n"
        "§ 2 Die Frist für jedes Gebot ist zu kurz und sollte verlängert werden, meinen wir.\n"
        "§ 2\nFrist verlängern\n§ 1 Ziel des Gesetzes\n")}]
    result = build(sources)
    assert result["unclear"] == []
    assert sorted(s["number"] for c in result["chains"] for s in c.get("statements", [])) == ["1", "2"]


def test_unnamed_citations_count_only_when_the_statement_names_the_law_somewhere():
    result = build([{"key": "S1", "date": "2026-04-15", "text": "Bausparkassen dürfen nach § 1 nur Wohnzwecke finanzieren."},
                    {"key": "S2", "date": "2026-04-15", "text": "Zum KapG: § 1 sollte bleiben."}])
    assert [(u["source"], u["reason"]) for u in result["unclear"]] == [("S1", "Gesetz in der Stellungnahme nicht genannt")]
    assert [s["source"] for c in result["chains"] for s in c.get("statements", [])] == ["S2"]

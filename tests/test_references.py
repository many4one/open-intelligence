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
    return references.find(result, vs, sources, list(pairs)).into(result.as_dict())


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


# --- G1b: citations of amended laws ------------------------------------------------------------

MANTEL = """Der Bundestag hat das folgende Gesetz beschlossen:
Artikel 1
Änderung des Bürgerlichen Gesetzbuchs
Das Bürgerliche Gesetzbuch wird wie folgt geändert:
1.
In § 356b Absatz 1 wird das Wort „schriftlich“ durch das Wort „in Textform“ ersetzt.
2.
§ 79a wird gestrichen.
Artikel 2
Änderung des Einführungsgesetzes zum Bürgerlichen Gesetzbuche
Das Einführungsgesetz wird wie folgt geändert:
1.
Artikel 247 wird wie folgt geändert:
a)
§ 6 wird gestrichen.
Artikel 3
Gesetz über Kapazitäten (Kapazitätengesetz – KapG)
§ 1
Ziel
Ziel ist die Versorgung.
Artikel 4
Inkrafttreten
Dieses Gesetz tritt in Kraft.
"""


def mantel_result(sources, pairs=()):
    vs = [history.Version("T1", "gesetzentwurf", "2026-01-01", MANTEL, "a" * 64)]
    result = history.build(vs)
    return references.find(result, vs, sources, list(pairs)).into(result.as_dict())


def amended_chain(result, label):
    return next(c for c in result["amended"]["chains"] if c["label"] == label)


def test_citations_name_amended_laws_by_abbreviation_suffix_or_full_name():
    laws = references.amended_laws([("Bürgerliches Gesetzbuch", "BGB"),
                                    ("Einführungsgesetz zum Bürgerlichen Gesetzbuche", "EGBGB")])
    text = ("§ 356b BGB, § 491 BGB-E, § 79a des Bürgerlichen Gesetzbuchs, Art. 247 § 6 EGBGB-neu, "
            "§ 13 EnWG und § 1 KapG.")
    found = [(c["numbers"], c["article"], c["law"], c.get("amended_law")) for c in
             references.citations(text, ("KapG",), laws)]
    assert found == [(["356b"], None, "amended", "BGB"), (["491"], None, "amended", "BGB"),
                     (["79a"], None, "amended", "BGB"), (["6"], "247", "amended", "EGBGB"),
                     (["13"], None, "other", None), (["1"], None, "this", None)]


def test_amended_citations_attach_to_the_amended_provision_or_are_listed_as_not_amended():
    result = mantel_result([{"key": "S1", "date": "2026-02-01",
                             "text": "Zu § 356b BGB: gut. Art. 247 § 6 EGBGB bitte erhalten. Auch § 999 BGB ändern!"}])
    assert [(s["source"], s["relation"], s["citation"]) for s in amended_chain(result, "BGB § 356b")["statements"]] == [
        ("S1", "zitiert", "§ 356b BGB")]
    assert [s["citation"] for s in amended_chain(result, "EGBGB Artikel 247 § 6")["statements"]] == ["Art. 247 § 6 EGBGB"]
    assert [(n["source"], n["law"], n["unit"]) for n in result["amended"]["not_amended"]] == [("S1", "BGB", "§ 999")]


def test_an_unnamed_citation_counts_for_the_one_law_the_statement_names():
    result = mantel_result([{"key": "S1", "date": "2026-02-01", "text": "Zur Änderung des BGB: § 79a bitte nicht streichen."},
                            {"key": "S2", "date": "2026-02-01", "text": "Zu BGB und EGBGB: § 79a bleibt."}])
    # S2 names two laws of the bill, but only the BGB has a § 79a
    assert [s["source"] for s in amended_chain(result, "BGB § 79a")["statements"]] == ["S1", "S2"]
    assert result["unclear"] == []


def test_shared_wording_with_an_instruction_attaches_to_its_amended_provision():
    start = MANTEL.index("In § 356b Absatz 1")
    pairs = [{"source": "S1", "target": "T1", "matches": [
        {"target": {"chars": [start, start + 40]}, "equal_tokens": 9, "reference_only": False, "new_vs_earlier": False}]}]
    result = mantel_result([{"key": "S1", "date": "2026-02-01", "text": "…"}], pairs)
    assert [(s["relation"], s["equal_tokens"]) for s in amended_chain(result, "BGB § 356b")["statements"]] == [
        ("Wortlaut geteilt", 9)]


def test_with_several_laws_named_a_bare_number_counts_for_the_only_one_that_has_it():
    result = mantel_result([{"key": "S1", "date": "2026-02-01",
                             "text": "Zum KapG und zum BGB: § 1 ist gut, § 356b nicht. § 2 fehlt."}])
    ziel = next(c for c in result["chains"] if c["steps"][0]["number"] == "1")
    assert [(s["source"], s["named"]) for s in ziel["statements"]] == [("S1", False)]      # only KapG has a § 1
    assert [s["citation"] for s in amended_chain(result, "BGB § 356b")["statements"]] == ["§ 356b"]
    assert [(u["unit"], u["reason"]) for u in result["unclear"]] == [("2", "in keinem genannten Gesetz des Entwurfs")]


# Citations from statements on the Altersvorsorgereformgesetz and the Standortfördergesetz that were
# read wrongly (G1b acceptance, #113).
LAWS = references.amended_laws([("Einkommensteuergesetz", "EStG"), ("Kreditwesengesetz", "KWG"),
                                ("Wertpapierinstitutsgesetz", "WpIG"), ("Börsengesetz", "BörsG"),
                                ("Versicherungsvertragsgesetz", "VVG"),
                                ("Altersvorsorgeverträge-Zertifizierungsgesetz", "AltZertG"),
                                ("Wertpapierprospektgesetz", "WpPG")])


def cited(text):
    return [(c["numbers"], c["law"], c["amended_law"]) for c in references.citations(text, (), LAWS)]


def test_a_citation_wrapped_onto_the_next_line_reaches_its_law():
    assert cited("Streichung von § 45b\r\nAbsatz 9 EStG ....... 11") == [(["45b"], "amended", "EStG")]


def test_a_citation_with_und_absatz_reaches_the_law_named_in_the_genitive():
    assert cited("nach § 15 Absatz 5 Nummer 4 und Absatz 5a des Wertpapierinstitutsgesetzes keiner") == [
        (["15"], "amended", "WpIG")]


def test_a_law_with_an_ordinal_or_a_lowercase_first_letter_is_another_law():
    assert cited("in Anlehnung an § 2 Abs. 1 Nr. 1 lit. c\r\n5. VermBG so angepasst") == [(["2"], "other", None)]
    assert cited("des § 21 eWpG entstehen") == [(["21"], "other", None)]


def test_a_commentary_marginal_number_is_not_a_citation_of_a_law():
    assert cited("Kommentar zum Zahlungsverkehrsrecht, 1. Auflage, § 22, Rn. 3; entsprechend") == [
        (["22"], "other", None)]


def test_coordinated_citations_take_the_law_named_at_their_end():
    assert cited("Angemessenheitsprüfung in § 6 und § 61 VVG verzichtet") == [
        (["6"], "amended", "VVG"), (["61"], "amended", "VVG")]


def test_a_newline_inside_the_qualifier_does_not_lose_another_law():
    assert cited("nach § 4 Abs. 1 Satz\r\n1 Nr. 8 SpruchG, § 39 Abs. 3 Satz 8 BörsG eine") == [
        (["4"], "other", None), (["39"], "amended", "BörsG")]


def test_a_law_name_split_at_a_line_end_is_still_recognised():
    laws = references.amended_laws([("Einführungsgesetz zum Bürgerlichen Gesetzbuche", "EGBGB"),
                                    ("Börsenzulassungs-Verordnung", "BörsZulV")])
    text = ("gemäß Artikel 247 § 6 Abs. 1 S. 1 Nr. 17 und Abs. 2 S. 1 und S. 2 des Einführungsgesetzes zum "
            "Bürger-lichen Gesetzbuche über sein Widerrufsrecht; § 48 Absatz 2 Satz 2 Nr. 4 und Nr. 8 BörsZulV")
    found = references.citations(text, (), laws)
    assert [(c["numbers"], c["law"], c["amended_law"]) for c in found] == [
        (["6"], "amended", "EGBGB"), (["48"], "amended", "BörsZulV")]
    assert text[found[0]["start"]:found[0]["end"]].endswith("Bürger-lichen Gesetzbuche")


def test_bezuege_are_found_per_chain_and_the_verlauf_stays_as_it_was():
    start = MANTEL.index("In § 356b Absatz 1")
    row = {"target": {"chars": [start, start + 40]}, "equal_tokens": 9, "reference_only": False, "new_vs_earlier": False}
    pairs = [{"source": "S1", "target": "T1", "matches": [row, {**row, "equal_tokens": 4, "new_vs_earlier": True}]}]
    vs = [history.Version("T1", "gesetzentwurf", "2026-01-01", MANTEL, "a" * 64)]
    verlauf = history.build(vs)
    before = verlauf.as_dict()
    found = references.find(verlauf, vs, [{"key": "S1", "date": "2026-02-01", "text": "§ 356b BGB"}], pairs)
    chain = next(c for c in verlauf.amended if c.amended.label == "BGB § 356b")
    shared = [b for b in found.of(chain.id) if b.relation == references.GETEILT]
    # the same passage twice is one Bezug, counted twice, its shared words added up
    assert [(b.count, b.equal_tokens, b.new_vs_earlier) for b in shared] == [(2, 13, True)]
    assert [b.relation for b in found.of(chain.id)] == [references.ZITIERT, references.GETEILT]
    assert verlauf.as_dict() == before  # the Verlauf is not changed by finding its Bezüge

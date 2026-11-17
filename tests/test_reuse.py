"""Deterministic text-reuse detection (documents.reuse)."""
from open_intelligence.documents import reuse

PASSAGE = ("In dem Sonderfall eines sogenannten Leerverkaufs, bei dem der Verkäufer die Aktien selbst erst "
           "beschaffen muss und der Erwerb dieser Wertpapiere durch den Veräußerer erst zu einem Zeitpunkt "
           "möglich ist, in dem bereits der Dividendenabschlag vorgenommen wurde")


def test_tokens_join_line_end_hyphens_and_keep_exact_ranges():
    text = "Der Leerver-\n  kaufs und die Kapitalertragsteuer-Anrechnung, Absatz 2a."
    toks = reuse.tokens(text)
    assert [t.norm for t in toks] == ["der", "leerverkaufs", "und", "die", "kapitalertragsteuer", "anrechnung",
                                      "absatz", "2a"]
    assert text[toks[1].start:toks[1].end] == "Leerver-\n  kaufs"
    assert reuse.tokens("Kapitalertragsteuer Anrechnung")[1].norm == "anrechnung"
    assert [t.norm for t in reuse.tokens("Cum-\nEx")] == ["cum", "ex"]        # capital after the break: a real compound


def test_an_embedded_passage_is_found_with_exact_ranges_on_both_sides():
    source = "Vorspann ohne Bezug. " + PASSAGE + ". Nachspann eines anderen Themas."
    target = "Ganz anderer Anfang, viele Worte davor. " + PASSAGE.replace("Leerverkaufs", "Leerver-\nkaufs") + " und Ende."
    [match] = reuse.find(source, target)
    assert source[match.source_start:match.source_end] == PASSAGE
    assert target[match.target_start:match.target_end].startswith("In dem Sonderfall")
    assert target[match.target_start:match.target_end].endswith("vorgenommen wurde")
    assert match.share_equal == 1.0 and match.differences == []


def test_small_changes_stay_one_region_and_are_listed():
    changed = PASSAGE.replace("der Verkäufer", "der Veräußerer").replace("bereits ", "")
    [match] = reuse.find(PASSAGE, changed)
    assert match.equal_tokens == match.source_tokens - 2
    assert ("replace", "Verkäufer", "Veräußerer") in match.differences
    assert ("delete", "bereits", "") in match.differences
    assert 0.9 < match.share_equal < 1.0


def test_short_or_boilerplate_overlaps_are_not_reported():
    assert reuse.find("nach Maßgabe der folgenden Vorschriften", "Es gilt nach Maßgabe der folgenden Vorschriften.") == []
    phrase = "im Sinne des Satzes 1 des Gesetzes über die Einkommensteuer in der jeweils geltenden Fassung"
    target = " ".join([phrase] * 60)
    assert reuse.find(phrase, target, max_occurrences=50) == []
    assert len(reuse.find(phrase, target, max_occurrences=100)) == 60


def test_every_occurrence_and_determinism():
    target = "A. " + PASSAGE + " B. Dazwischen steht ein ganz anderer Absatz mit eigenen Worten. " + PASSAGE
    first = reuse.find(PASSAGE, target)
    assert len(first) == 2 and first[0].target_start < first[1].target_start
    assert [m.as_dict() for m in first] == [m.as_dict() for m in reuse.find(PASSAGE, target)]


def test_byte_offsets():
    text = "Veräußerer ist ß"
    assert reuse.byte_offset(text, text.index("ist")) == len("Veräußerer ".encode())

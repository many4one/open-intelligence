"""History of amended provisions (geänderte Vorschriften, "BGB § 356b") across the versions."""

from open_intelligence.comparison import history

HEAD = "Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Bürgerlichen Gesetzbuchs\n" \
       "Das Bürgerliche Gesetzbuch wird wie folgt geändert:\n"
TAIL = "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n"

V1 = HEAD + ("1.\nIn § 1 Absatz 1 wird das Wort „alt“ durch das Wort „neu“ ersetzt.\n"
             "2.\n§ 2 wird gestrichen.\n") + TAIL
# § 1 changed differently and now instruction 2, § 2 no longer changed, § 3 changed for the first time
V2 = HEAD + ("1.\nIn § 3 Absatz 2 wird das Wort „Darlehen“ ersetzt.\n"
             "2.\nIn § 1 Absatz 1 wird das Wort „alt“ durch das Wort „jung“ ersetzt.\n") + TAIL
V3 = V2  # the same instructions again


def build(*texts):
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text, f"sha{n}") for n, text in enumerate(texts, 1)]
    return history.build_amended(versions)


def chain(result, label):
    return next(c for c in result["chains"] if c["label"] == label)


def states(c):
    return [s and s["state"] for s in c["steps"]]


def test_states_of_amended_provisions_follow_law_and_number_not_the_instruction_number():
    result = build(V1, V2, V3)
    assert result["versions"] == ["T1", "T2", "T3"]
    assert states(chain(result, "BGB § 1")) == ["erste Fassung", "geändert", "unverändert"]
    assert states(chain(result, "BGB § 2")) == ["erste Fassung", "Änderung entfallen", None]
    assert states(chain(result, "BGB § 3")) == [None, "neu geändert", "unverändert"]


def test_the_word_diff_compares_the_instructions_without_their_numbers():
    step = chain(build(V1, V2), "BGB § 1")["steps"][1]
    assert step["diff"] == [{"op": "replace", "old": "neu", "new": "jung"}]
    assert [(i["article"], i["number"]) for i in step["instructions"]] == [("1", "2")]
    assert V2[step["instructions"][0]["start"]:].startswith("2.\nIn § 1 Absatz 1")


def test_chains_are_grouped_by_law_and_carry_a_key():
    result = build(V1, V2)
    first = chain(result, "BGB § 1")
    assert (first["law_key"], first["unit"], first["id"]) == ("BGB", "BGB|§ 1", "A1")

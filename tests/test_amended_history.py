"""History of amended provisions (geänderte Vorschriften, "BGB § 356b") across the versions."""

import pytest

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
    return history.build(versions).as_dict()["amended"]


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


def test_the_typed_history_names_states_and_kinds():
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text, f"sha{n}") for n, text in enumerate((V1, V2), 1)]
    result = history.build(versions)
    one = next(c for c in result.amended if c.amended.label == "BGB § 1")
    assert one.kind == "amended" and [s.state for s in one.steps] == [history.State.FIRST, history.State.CHANGED]
    two = next(c for c in result.amended if c.amended.label == "BGB § 2")
    assert two.steps[1].state is history.State.AMENDMENT_DROPPED and not two.steps[1].present
    # what CONTEXT.md rules out cannot be built: a geänderte Vorschrift is never "gestrichen"
    with pytest.raises(ValueError, match="no state of a geänderte Vorschrift"):
        history.Chain("A9", (history.Step(history.State.REMOVED),), one.amended)
    with pytest.raises(ValueError, match="no state of a Vorschrift"):
        history.Chain("V9", (history.Step(history.State.NEWLY_AMENDED),))


def test_each_version_is_read_once_for_both_histories(monkeypatch):
    from open_intelligence.comparison import structure
    calls = []
    parse = structure.parse
    monkeypatch.setattr(structure, "parse", lambda text, **kw: calls.append(text) or parse(text, **kw))
    texts = (V1 + "\n", V2 + "\n")
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, t, f"sha{n}") for n, t in enumerate(texts, 1)]
    history.build(versions)
    assert sorted(calls) == sorted(texts)


def test_seventeen_versions_are_each_read_once_across_all_steps(monkeypatch):
    """Each version keeps its reading: the Verlauf, the amended history and the references read
    17 different versions 17 times, not once per step (a cache of 16 entries evicted them)."""
    from open_intelligence.comparison import references, structure
    calls = []
    parse = structure.parse
    monkeypatch.setattr(structure, "parse", lambda text, **kw: calls.append(text) or parse(text, **kw))
    texts = [(V1 if n % 2 else V2).replace("Inkrafttreten", f"Inkrafttreten der Fassung {n}") for n in range(17)]
    assert len(set(texts)) == 17
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, t, f"sha{n}") for n, t in enumerate(texts, 1)]
    found = history.build(versions)
    result = references.find(found, versions, [], []).into(found.as_dict())
    assert len(result["versions"]) == 17 and sorted(calls) == sorted(texts)


# § 2 is amended in T1, no longer in T2, and again in T3: a gap in its Verlauf
BACK_CHANGED = V2.replace(TAIL, "3.\n§ 2 wird aufgehoben.\n" + TAIL)
BACK_SAME = V2.replace(TAIL, "3.\n§ 2 wird gestrichen.\n" + TAIL)


def gap_chain(third):
    versions = [history.Version(f"T{n}", "gesetzentwurf", None, text, f"sha{n}")
                for n, text in enumerate((V1, V2, third), 1)]
    verlauf = history.build(versions)
    return verlauf, next(c for c in verlauf.amended if c.amended.label == "BGB § 2")


def gap_page(verlauf, chain):
    from open_intelligence.comparison import history_pages, references, run
    docs = {key: {"key": key, "label": f"Fassung {key}"} for key in verlauf.versions}
    result = run.Result({"title": "F", "documents": list(docs.values())}, [], verlauf, references.References())
    return history_pages.chain_page(result, chain, docs, {})


def test_after_a_gap_the_state_is_against_the_version_before_and_the_marks_against_the_last_amending_one():
    verlauf, two = gap_chain(BACK_CHANGED)
    assert [s and s.state for s in two.steps] == [history.State.FIRST, history.State.AMENDMENT_DROPPED,
                                                  history.State.NEWLY_AMENDED]
    step = two.steps[2]
    assert step.since == "T1" and not step.compared and step.diff == ()
    assert [(s.kind, s.text) for s in step.shown if s.kind != "text"] == [("removed", "gestrichen"),
                                                                       ("wording", "aufgehoben")]
    # the reading aid is shown, not stored: the result format is unchanged
    assert "since" not in str(verlauf.as_dict()) and verlauf.as_dict()["amended"]["chains"][1]["steps"][2]["diff"] == []
    page = gap_page(verlauf, two)
    assert "Lesehilfe: markiert gegenüber T1" in page and "<mark>aufgehoben</mark>" in page
    assert "<del>gestrichen</del>" in page and "neu geändert" in page


def test_after_a_gap_with_the_same_wording_the_reading_aid_says_so():
    verlauf, two = gap_chain(BACK_SAME)
    step = two.steps[2]
    assert step.state == history.State.NEWLY_AMENDED and step.since == "T1"
    assert all(s.kind == "text" for s in step.shown)
    page = gap_page(verlauf, two)
    assert "Lesehilfe: Die Änderungen lauten wie in T1" in page and "<mark>" not in page


def test_without_a_gap_there_is_no_reading_aid():
    verlauf, _ = gap_chain(BACK_SAME)
    one = next(c for c in verlauf.amended if c.amended.label == "BGB § 1")
    assert all(s is None or s.since is None for s in one.steps)
    assert "Lesehilfe" not in gap_page(verlauf, one)

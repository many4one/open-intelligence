"""The quote of another claim at the place of a hidden one is shown on no page, and no new quote is taken there
(#207, Paket 2d; the rest of r3-wege-2): the claim page (``evidence_view``), the research hits, the page of an
original (``quotes_from``); the context shown around a free quote does not show a hidden one; ``add_quote`` and
``add_claim_with_quote`` refuse such a place. A quote that only overlaps a hidden one, and the same words in
another original, stay as they are."""

from __future__ import annotations

import pytest

from open_intelligence.knowledge import research
from open_intelligence.knowledge.store import KnowledgeError

from test_knowledge import STATEMENT
from test_export import QUOTE, no_network, root, rules, setup  # noqa: F401
from test_hidden_wording_ways import OVERLAP, PART, _hidden_quote


def _claim(s, quote, sha=None):
    k = s["knowledge"]
    claim = k.add_claim("Der Verband will den Deckel im Depot.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    evidence = k.add_quote(claim, sha256=sha or s["statement"].sha256, quote=quote, actor="jutta")["evidence"]
    return claim, evidence


def _shown(item):
    return item["quote"] is not None and not item["hidden"]


@pytest.mark.parametrize("mode", ["evidence", "claim"])
@pytest.mark.parametrize("quote", [QUOTE, PART], ids=["the same place", "a place within it"])
def test_the_claim_page_does_not_show_a_quote_at_a_hidden_place(setup, mode, quote):
    s = setup
    claim, evidence = _claim(s, quote)
    hidden = _hidden_quote(s, mode=mode)
    (item,) = [i for i in s["knowledge"].evidence_view(claim) if i["id"] == evidence]
    assert not _shown(item) and f"hidden evidence {hidden}" in item["hidden"]
    assert "excerpt" not in item and PART not in str(item)


def test_the_claim_page_shows_a_quote_that_only_overlaps_a_hidden_one_without_the_hidden_words(setup):
    s = setup
    claim, evidence = _claim(s, OVERLAP)
    _hidden_quote(s, PART)
    (item,) = [i for i in s["knowledge"].evidence_view(claim) if i["id"] == evidence]
    assert _shown(item) and item["quote"] == OVERLAP
    excerpt = item["excerpt"]["before"] + item["excerpt"]["quote"] + item["excerpt"]["after"]
    assert PART not in excerpt and "[gesperrt]" in excerpt


def test_the_context_of_a_free_quote_does_not_show_a_hidden_one_nearby(setup):
    s = setup
    claim, evidence = _claim(s, OVERLAP)
    before = s["knowledge"].evidence_view(claim)[0]["excerpt"]
    assert PART in before["before"] + before["quote"] + before["after"]
    _hidden_quote(s, PART)
    after = s["knowledge"].evidence_view(claim)[0]["excerpt"]
    assert PART not in after["before"] + after["quote"] + after["after"]
    assert len(after["before"]) == len(before["before"]) and len(after["after"]) == len(before["after"])


def test_the_research_hits_do_not_show_a_quote_at_a_hidden_place(setup):
    s = setup
    claim, _ = _claim(s, PART)
    s["knowledge"].assess(claim, decision="confirmed", note="geprüft", actor="anna", state=2)
    assert [e["quote"] for e in research._evidence(s["knowledge"], claim)] == [PART]
    _hidden_quote(s)
    assert research._evidence(s["knowledge"], claim) == []


def test_the_page_of_an_original_does_not_list_a_quote_at_a_hidden_place(setup):
    s = setup
    _, evidence = _claim(s, PART)
    _, free = _claim(s, OVERLAP)
    assert {q["evidence"] for q in s["knowledge"].quotes_from(s["statement"].sha256)} >= {evidence, free}
    _hidden_quote(s)
    listed = {q["evidence"] for q in s["knowledge"].quotes_from(s["statement"].sha256)}
    assert evidence not in listed and free in listed


@pytest.mark.parametrize("quote", [QUOTE, PART], ids=["the same place", "a place within it"])
def test_no_new_quote_is_taken_at_a_hidden_place(setup, quote):
    s = setup
    k = s["knowledge"]
    hidden = _hidden_quote(s)
    claim = k.add_claim("Eine neue Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    with pytest.raises(KnowledgeError) as refused:
        k.add_quote(claim, sha256=s["statement"].sha256, quote=quote, actor="jutta")
    assert f"hidden evidence {hidden}" in str(refused.value) and PART not in str(refused.value)
    with pytest.raises(KnowledgeError):
        k.add_claim_with_quote("Noch eine.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                               sha256=s["statement"].sha256, quote=quote)
    assert not k.evidence(claim)


def test_a_new_quote_holding_a_hidden_one_whole_is_not_taken(setup):
    s = setup
    _hidden_quote(s, PART)
    claim = s["knowledge"].add_claim("Eine neue Aussage.", kind="quellenaussage", rendering="sinngemaess",
                                     actor="jutta")
    with pytest.raises(KnowledgeError):
        s["knowledge"].add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")


def test_a_new_quote_that_only_overlaps_or_comes_from_another_original_is_taken(setup):
    from test_export import store_original
    s = setup
    _hidden_quote(s, PART)
    other = store_original(s["ctx"], "Abschrift: " + STATEMENT, "abschrift.txt")
    k = s["knowledge"]
    claim = k.add_claim("Eine neue Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.add_quote(claim, sha256=s["statement"].sha256, quote=OVERLAP, actor="jutta")
    k.add_quote(claim, sha256=other.sha256, quote=PART, actor="jutta")
    assert len(k.evidence(claim)) == 2


# -- after the reading: deleted wording, another text version, short quotes, the command line ----------------

def _deleted_hidden(s, quote=QUOTE):
    k = s["knowledge"]
    other = k.add_claim("Eine andere Aussage über die Stellungnahme.", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta")
    evidence = k.add_quote(other, sha256=s["statement"].sha256, quote=quote, actor="jutta")["evidence"]
    k.block("evidence", evidence, reason="privacy", actor="jutta", delete=True)
    return evidence


def test_a_deleted_hidden_quote_hides_its_place_and_frees_the_rest_of_the_original(setup):
    s = setup
    claim, within = _claim(s, PART)
    _, free = _claim(s, OVERLAP)
    hidden = _deleted_hidden(s, PART)
    shown = {i["id"]: i for i in s["knowledge"].evidence_view(claim)}
    assert f"hidden evidence {hidden}" in shown[within]["hidden"]
    assert free in {q["evidence"] for q in s["knowledge"].quotes_from(s["statement"].sha256)}
    k = s["knowledge"]
    new = k.add_claim("Eine neue Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.add_quote(new, sha256=s["statement"].sha256, quote=OVERLAP, actor="jutta")
    with pytest.raises(KnowledgeError):
        k.add_quote(new, sha256=s["statement"].sha256, quote=PART, actor="jutta")


def _in_another_text(s, monkeypatch):
    """The asked quotes stand in a text of the same original with another SHA-256."""
    k = s["knowledge"]
    real = k.hidden_place

    def other_text(db, original, text_sha, chars, quote, *, skip=None):
        return real(db, original, None if text_sha else text_sha, chars, quote, skip=skip)
    monkeypatch.setattr(k, "hidden_place", other_text)


def test_in_another_text_a_short_quote_within_a_hidden_one_is_no_hit(setup, monkeypatch):
    s = setup
    _hidden_quote(s)
    _in_another_text(s, monkeypatch)
    with s["knowledge"]._db() as db:
        assert s["knowledge"].hidden_place(db, s["statement"].sha256, "x", None, "im Standarddepot") is None
        assert s["knowledge"].hidden_place(db, s["statement"].sha256, "x", None, PART)


def test_the_context_masks_a_hidden_wording_from_another_text_version(setup, monkeypatch):
    s = setup
    k = s["knowledge"]
    claim, _ = _claim(s, OVERLAP)
    _hidden_quote(s, PART)
    real = k._hidden_quotes
    monkeypatch.setattr(k, "_hidden_quotes", lambda db, sha: [{**row, "text_sha256": "another"}
                                                              for row in real(db, sha)])
    excerpt = k.evidence_view(claim)[0]["excerpt"]
    assert PART not in excerpt["before"] + excerpt["quote"] + excerpt["after"]


def test_the_command_line_does_not_show_a_quote_at_a_hidden_place(setup, capsys):
    from open_intelligence.knowledge import cli as knowledge_cli
    s = setup
    claim, evidence = _claim(s, PART)
    _hidden_quote(s)
    root = s["ctx"].root
    for extra in ([], ["--json"]):
        capsys.readouterr()
        knowledge_cli.main(["show", str(claim), "--store", str(root), "--workspace", "fall",
                            "--actor", "jutta", *extra])
        assert PART not in capsys.readouterr().out


def test_a_deleted_hidden_wording_that_cannot_be_read_now_refuses_the_comparison(setup, monkeypatch):
    s = setup
    k = s["knowledge"]
    hidden = _deleted_hidden(s)

    def unreadable(version):
        raise KnowledgeError("the text cannot be read now")
    monkeypatch.setattr(k, "read_text", unreadable)
    with k._db() as db:
        found = k.hidden_place(db, s["statement"].sha256, None, None, "Eine ganz andere Stelle des Dokuments")
    assert found and f"hidden evidence {hidden}" in found and "cannot be compared" in found

"""Hidden wording goes out on none of the remaining ways (#207, Paket 2d; audit findings r3-wege-2, -3, -4, -6).

- Shares: ``test_shared_hidden_ways.py`` (r3-wege-3).
- A cited claim whose quote is the place of a hidden quote of the same original, lies within it or holds it whole,
  stops approval and export; a quote that only overlaps one does not, nor the same words in another original (r3-wege-2; owner decision 2: a block keeps its scope). A source mark that
  quotes such a place is an obstacle.
- A comment or resolution note that repeats a hidden wording is not shown and not stored (r3-wege-6).
- The manifest says only what the export checked about shared wording (r3-wege-4).
"""

from __future__ import annotations

import pytest

from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError

from test_knowledge import STATEMENT
from test_export import (AUTHORITY, PURPOSE, QUOTE, SECRET_COMMENT, no_network, review_and_approve, root, rules,  # noqa: F401
                         setup)

SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro."
PART = "Kostendeckel im Standarddepot"                       # lies within QUOTE
OVERLAP = "auf einen Prozentpunkt festzulegen und die Positivliste"   # overlaps QUOTE's end, is not within it


def _hidden_quote(s, quote=QUOTE, *, mode="evidence"):
    """Another claim with ``quote`` of the statement, blocked by its evidence or as a claim."""
    k = s["knowledge"]
    other = k.add_claim("Eine andere Aussage über die Stellungnahme.", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta")
    evidence = k.add_quote(other, sha256=s["statement"].sha256, quote=quote, actor="jutta")["evidence"]
    if mode == "evidence":
        k.block("evidence", evidence, reason="privacy", actor="jutta")
    else:
        k.block("claim", other, reason="privacy", actor="jutta")
    return evidence


def _cited(s, quote):
    k = s["knowledge"]
    claim = k.add_claim("Der Verband will den Deckel im Depot.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_quote(claim, sha256=s["statement"].sha256, quote=quote, actor="jutta")
    k.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=2)
    s["articles"].create("w", title="T", actor="jutta")
    s["articles"].save("w", f"# T\n\nEigene Worte zum Deckel [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    return claim


# -- quotes of cited claims and source marks (r3-wege-2) ------------------------------------------------------

@pytest.mark.parametrize("mode", ["evidence", "claim"])
@pytest.mark.parametrize("quote", [QUOTE, PART], ids=["the same place", "a place within it"])
def test_a_cited_claim_quoting_a_hidden_place_stops_approval_and_export(setup, tmp_path, mode, quote):
    s = setup
    claim = _cited(s, quote)
    hidden = _hidden_quote(s, mode=mode)
    problems = [p for p in s["articles"].problems("w") if p["code"] == "claim_repeats_hidden"]
    assert problems and problems[0]["claim"] == claim and f"evidence {hidden}" in problems[0]["problem"]
    assert not any(PART in p["problem"] for p in problems)
    with pytest.raises(KnowledgeError):
        review_and_approve(s, slug="w", case="f")
    with pytest.raises((ExportError, KnowledgeError)):
        s["exporter"].export("w", tmp_path / "w", purpose=PURPOSE, actor="jutta", case="f")


def test_a_cited_claim_whose_quote_only_overlaps_a_hidden_one_is_approved(setup):
    s = setup
    _cited(s, OVERLAP)
    _hidden_quote(s)
    assert not [p for p in s["articles"].problems("w") if p["code"] == "claim_repeats_hidden"]
    review_and_approve(s, slug="w", case="f")


def test_a_cited_claim_whose_quote_holds_a_hidden_place_whole_stops_approval(setup):
    s = setup
    _cited(s, QUOTE)
    _hidden_quote(s, PART)
    assert [p for p in s["articles"].problems("w") if p["code"] == "claim_repeats_hidden"]


def test_the_same_words_quoted_from_another_original_are_not_the_hidden_place(setup):
    from test_export import store_original
    s = setup
    other = store_original(s["ctx"], "Abschrift: " + STATEMENT, "abschrift.txt")
    k = s["knowledge"]
    claim = k.add_claim("Der Verband will den Deckel im Depot.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta")
    k.add_quote(claim, sha256=other.sha256, quote=PART, actor="jutta")
    _hidden_quote(s)
    assert k.hands_on_hidden(claim, s["articles"]._hidden_texts(record=False)) is None


def test_a_block_set_after_approval_stops_the_export_of_a_quote_within_it(setup, tmp_path):
    s = setup
    _cited(s, PART)
    review_and_approve(s, slug="w", case="f")
    _hidden_quote(s)
    with pytest.raises(ExportError):
        s["exporter"].export("w", tmp_path / "w", purpose=PURPOSE, actor="jutta", case="f")
    assert not (tmp_path / "w").exists()


def test_in_another_text_version_of_the_same_original_the_wording_decides(setup):
    s = setup
    k = s["knowledge"]
    hidden = _hidden_quote(s)
    with k._db() as db:
        assert k.hidden_place(db, s["statement"].sha256, None, None, "kostendeckel  IM Standarddepot") == \
            f"the quote of hidden evidence {hidden}"
        assert k.hidden_place(db, s["statement"].sha256, None, None, OVERLAP) is None
        assert k.hidden_place(db, s["t1"].sha256, None, None, PART) is None      # another original


@pytest.mark.parametrize("quote", [QUOTE, PART])
def test_a_source_mark_quoting_a_hidden_place_is_an_obstacle(setup, tmp_path, quote):
    s = setup
    _hidden_quote(s)
    s["articles"].create("m", title="M", actor="jutta")
    s["articles"].save("m", f"# M\n\nIn der Stellungnahme [[S1]] steht es: [[S1 > \"{quote}\"]]. "
                            "{: .quellenaussage}\n", actor="jutta") if quote == PART else None
    if quote == QUOTE:          # the whole hidden quote is refused already when the text is stored
        with pytest.raises(KnowledgeError, match="repeats"):
            s["articles"].save("m", f"# M\n\nEs steht: [[S1 > \"{quote}\"]]. {{: .quellenaussage}}\n",
                               actor="jutta")
        return
    with pytest.raises(KnowledgeError) as refused:
        review_and_approve(s, slug="m", case="f")
    assert "hidden evidence" in str(refused.value) and PART not in str(refused.value)


def test_a_source_mark_quoting_beside_a_hidden_place_is_approved(setup):
    s = setup
    _hidden_quote(s, PART)
    s["articles"].create("m", title="M", actor="jutta")
    s["articles"].save("m", "# M\n\nEs steht [[S1]]: [[S1 > \"Positivliste um Aktienfonds\"]]. "
                            "{: .quellenaussage}\n", actor="jutta")
    review_and_approve(s, slug="m", case="f")


# -- comments (r3-wege-6) ------------------------------------------------------------------------------------

def _block_secret(s):
    k = s["knowledge"]
    hidden = k.add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.block("claim", hidden, reason="privacy", actor="jutta")
    return hidden


def test_a_comment_repeating_a_hidden_sentence_is_not_shown_after_the_block(setup):
    s = setup
    a = s["articles"]
    hidden = s["knowledge"].add_claim(SECRET, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    repeating = a.comment("bericht", "Hier fehlt: " + SECRET, actor="anna", position=4)
    plain = a.comment("bericht", SECRET_COMMENT, actor="anna", position=4)
    a.resolve(plain, actor="jutta", note="Laut Papier: " + SECRET)
    s["knowledge"].block("claim", hidden, reason="privacy", actor="jutta")
    shown = {c["id"]: c for c in a.comments("bericht")}
    assert shown[repeating]["hidden"] and shown[repeating]["text"] is None
    assert shown[plain]["hidden"] and shown[plain]["resolution"] is None          # its note repeats it
    assert SECRET not in a.export_markdown("bericht", with_comments=True)


def test_a_comment_or_note_repeating_a_hidden_sentence_is_not_stored(setup):
    s = setup
    a = s["articles"]
    _block_secret(s)
    with pytest.raises(KnowledgeError, match="the comment repeats the wording of hidden claim"):
        a.comment("bericht", "Bitte streichen: " + SECRET, actor="anna", position=4)
    plain = a.comment("bericht", SECRET_COMMENT, actor="anna", position=4)
    with pytest.raises(KnowledgeError, match="the resolution note repeats"):
        a.resolve(plain, actor="jutta", note="Gestrichen war: " + SECRET)
    a.resolve(plain, actor="jutta", note="erledigt")
    assert {c["id"]: c for c in a.comments("bericht")}[plain]["text"] == SECRET_COMMENT


# -- the manifest says what was checked (r3-wege-4) ------------------------------------------------------------

def test_the_manifest_does_not_claim_more_about_shared_wording_than_was_checked(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "out", purpose=PURPOSE, actor="jutta")
    manifest = (tmp_path / "out" / "manifest.json").read_text(encoding="utf-8")
    assert "no content of a shared claim in this export" not in manifest
    assert "a text that cites no share is not recognized" in manifest


def test_a_deleted_hidden_quote_in_another_text_is_compared_by_the_wording_at_its_place(setup):
    """The wording of a deleted hidden quote is read from its place in its own text, for comparing only."""
    s = setup
    k = s["knowledge"]
    other = k.add_claim("Eine andere Aussage über die Stellungnahme.", kind="quellenaussage",
                        rendering="sinngemaess", actor="jutta")
    evidence = k.add_quote(other, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")["evidence"]
    k.block("evidence", evidence, reason="privacy", actor="jutta", delete=True)
    with k._db() as db:
        found = k.hidden_place(db, s["statement"].sha256, None, None, PART)
    assert found == f"the quote of hidden evidence {evidence}"
    with k._db() as db:
        assert k.hidden_place(db, s["statement"].sha256, None, None, "Eine ganz andere Stelle des Dokuments") is None


def test_a_block_set_while_the_preflight_ran_stops_the_export_of_a_source_mark(setup, tmp_path, monkeypatch):
    """The final check inside the recording transaction asks the marks again (#207, Paket 2d)."""
    from open_intelligence.knowledge.export import Exporter
    s = setup
    s["articles"].create("m", title="M", actor="jutta")
    s["articles"].save("m", f"# M\n\nIn der Stellungnahme [[S1]] steht es: [[S1 > \"{PART}\"]]. "
                            "{: .quellenaussage}\n", actor="jutta")
    review_and_approve(s, slug="m", case="f")
    real = Exporter.preflight

    def preflight_then_block(self, *args, **options):
        check = real(self, *args, **options)
        _hidden_quote(s)
        return check
    monkeypatch.setattr(Exporter, "preflight", preflight_then_block)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("m", tmp_path / "m", purpose=PURPOSE, actor="jutta", case="f")
    assert "hidden evidence" in str(refused.value) and not (tmp_path / "m").exists()


def test_a_block_set_after_approval_stops_the_export_of_a_source_mark_within_it(setup, tmp_path):
    s = setup
    s["articles"].create("m", title="M", actor="jutta")
    s["articles"].save("m", f"# M\n\nIn der Stellungnahme [[S1]] steht es: [[S1 > \"{PART}\"]]. "
                            "{: .quellenaussage}\n", actor="jutta")
    review_and_approve(s, slug="m", case="f")
    _hidden_quote(s)
    with pytest.raises(ExportError) as refused:
        s["exporter"].export("m", tmp_path / "m", purpose=PURPOSE, actor="jutta", case="f")
    assert "hidden evidence" in str(refused.value) and PART not in str(refused.value)
    assert not (tmp_path / "m").exists()

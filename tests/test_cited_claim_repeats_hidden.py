"""A cited claim whose own text repeats hidden wording does not leave (#207, Paket 2a; audit finding neue-fehler-4).

Before, an article that cited a usable claim by its identifier passed approval and export although the claim's
text repeated the sentence of a blocked claim or a blocked quote; the sentence stood in the page and the manifest.
Now the text of every cited claim is compared with the hidden wordings, at approval, in the export preflight and
in the final check of the export; owner decision 1 of 17.12.2026: refused also when the same sentence comes from
another, permitted source.
"""

from __future__ import annotations

import pytest

from open_intelligence.knowledge.export import ExportError
from open_intelligence.knowledge.store import KnowledgeError

from test_export import PURPOSE, QUOTE, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)

SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro"
OWN_WORDS = "Eigene Worte zur Forderung [[A{c}]]. {{: .quellenaussage}}"


def _usable(s, text):
    k = s["knowledge"]
    claim = k.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta", case="f")
    k.add_quote(claim, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(claim, decision="confirmed", note="geprüft", actor="anna", state=2)
    return claim


def _article(s, cited):
    s["articles"].create("w", title="T", actor="jutta")
    s["articles"].save("w", "# T\n\n" + OWN_WORDS.format(c=cited) + "\n", actor="jutta")


def _export(s, tmp_path):
    out = tmp_path / "w"
    s["exporter"].export("w", out, purpose=PURPOSE, actor="jutta", case="f")
    return (out / "index.html").read_text(encoding="utf-8") + (out / "manifest.json").read_text(encoding="utf-8")


def _block_secret_claim(s, delete=False):
    k = s["knowledge"]
    hidden = k.add_claim(SECRET + ".", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.block("claim", hidden, reason="privacy", actor="jutta", delete=delete)
    return hidden


def test_a_cited_claim_repeating_a_blocked_claim_is_no_approval_and_no_export(setup, tmp_path):
    s = setup
    cited = _usable(s, "Laut Stellungnahme gilt: " + SECRET + ".")
    _article(s, cited)
    hidden = _block_secret_claim(s)
    problems = s["articles"].problems("w")
    assert any(p["code"] == "claim_repeats_hidden" and p["claim"] == cited for p in problems)
    assert not any(SECRET in p["problem"] for p in problems)          # the message never quotes the wording
    assert any(f"A{hidden}" in p["problem"] for p in problems if p["code"] == "claim_repeats_hidden")
    with pytest.raises(KnowledgeError):
        review_and_approve(s, slug="w", case="f")


def test_a_block_set_after_the_approval_stops_the_export(setup, tmp_path):
    s = setup
    cited = _usable(s, SECRET + ".")
    _article(s, cited)
    review_and_approve(s, slug="w", case="f")
    _block_secret_claim(s)
    assert any("claim A" in o and "repeats" in o for o in s["exporter"].preflight("w", purpose=PURPOSE, case="f")["obstacles"])
    with pytest.raises((ExportError, KnowledgeError)):
        _export(s, tmp_path)
    assert not (tmp_path / "w").exists() or SECRET not in "".join(
        p.read_text(encoding="utf-8") for p in (tmp_path / "w").rglob("*") if p.is_file())


def test_a_cited_claim_repeating_a_blocked_quote_is_refused(setup, tmp_path):
    s = setup
    k = s["knowledge"]
    other = k.add_claim("Eine andere Aussage mit eigenem Beleg.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    evidence = k.add_quote(other, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    cited = _usable(s, "In der Stellungnahme heißt es: " + QUOTE + ".")
    _article(s, cited)
    review_and_approve(s, slug="w", case="f")
    k.block("evidence", evidence["evidence"], reason="privacy", actor="jutta")
    assert any(p["code"] == "claim_repeats_hidden" for p in s["articles"].problems("w"))
    with pytest.raises((ExportError, KnowledgeError)):
        _export(s, tmp_path)


def test_controls_nothing_hidden_exports_and_a_deletion_erases(setup, tmp_path):
    s = setup
    cited = _usable(s, "Laut Stellungnahme gilt: " + SECRET + ".")
    _article(s, cited)
    review_and_approve(s, slug="w", case="f")
    assert SECRET in _export(s, tmp_path)                 # nothing hidden: the claim's text goes out as before
    _block_secret_claim(s, delete=True)                    # a deletion erases the wording in the cited claim
    assert SECRET not in s["knowledge"].claim(cited)["text"]
    assert not any(p["code"] == "claim_repeats_hidden" for p in s["articles"].problems("w"))


def test_a_block_between_the_check_and_the_stored_approval_stops_the_approval(setup, monkeypatch):
    s = setup
    cited = _usable(s, "Laut Stellungnahme gilt: " + SECRET + ".")
    _article(s, cited)
    articles = s["articles"]
    problems, armed = articles.problems, [True]

    def problems_then_block(*args, **kwargs):
        found = problems(*args, **kwargs)
        if armed and armed.pop():
            _block_secret_claim(s)                      # after the problems were read, before the approval is stored
        return found
    monkeypatch.setattr(articles, "problems", problems_then_block)
    with pytest.raises(KnowledgeError, match="repeats the wording of hidden claim"):
        review_and_approve(s, slug="w", case="f")
    assert articles.version("w")["status"] != "approved"


def test_a_block_between_the_preflight_and_the_written_export_stops_the_export(setup, tmp_path, monkeypatch):
    s = setup
    cited = _usable(s, "Laut Stellungnahme gilt: " + SECRET + ".")
    _article(s, cited)
    review_and_approve(s, slug="w", case="f")
    exporter = s["exporter"]
    preflight = exporter.preflight

    def preflight_then_block(*args, **kwargs):
        check = preflight(*args, **kwargs)
        assert not check["obstacles"]
        _block_secret_claim(s)                          # after the preflight, before the files are released
        return check
    monkeypatch.setattr(exporter, "preflight", preflight_then_block)
    with pytest.raises(ExportError, match="repeats the wording of hidden claim"):
        _export(s, tmp_path)
    out = tmp_path / "w"
    assert not out.exists() or SECRET not in "".join(
        p.read_text(encoding="utf-8", errors="replace") for p in out.rglob("*") if p.is_file())


def test_a_collection_with_such_an_article_cannot_be_approved(setup):
    from open_intelligence.knowledge.collections import Collections
    from open_intelligence.knowledge.store import COLLECTION_KINDS
    s = setup
    cited = _usable(s, "Laut Stellungnahme gilt: " + SECRET + ".")
    _article(s, cited)
    review_and_approve(s, slug="w", case="f")
    collections = Collections(s["articles"])
    collections.create("sammlung", title="S", kind=COLLECTION_KINDS[0], actor="jutta")
    collections.save("sammlung", [("w", None)], actor="jutta")
    assert collections.problems("sammlung", purpose=PURPOSE) == []
    _block_secret_claim(s)
    found = collections.problems("sammlung", purpose=PURPOSE)
    assert any(p["code"] == "part_problem" and p["detail"]["code"] == "claim_repeats_hidden" for p in found)
    assert not any(SECRET in p["problem"] for p in found)
    with pytest.raises(KnowledgeError):
        collections.approve("sammlung", purpose=PURPOSE, actor="anna", note="freigegeben")

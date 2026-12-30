"""The purpose of a share that repeats a quote whose original may no longer be used is shown as ``[gesperrt]`` on both
sides, also when nobody has read the claim of that quote since (found by an independent reading on 25.12.2026)."""

from open_intelligence.knowledge.store import KnowledgeStore
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, made, received  # noqa: F401 - fixture


def test_both_sides_of_a_share_show_its_purpose_alike(root, made, monkeypatch):
    k = store_of(root, "fall")
    with k._db() as db:
        quote = db.execute("SELECT quote FROM evidence WHERE claim = ? AND kind = 'quote'",
                           (made["private"],)).fetchone()["quote"]
    assert len(quote) > 20
    k.share([made["private"]], LIBRARY, purpose=quote, actor="jutta")
    shown = lambda: (store_of(root, "fall").shares()[0]["purpose"], received(root)[0]["purpose"])    # noqa: E731
    assert shown() == (quote, quote)
    monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha, cache: ("unavailable", "not reachable now"))
    assert shown() == ("[gesperrt]", "[gesperrt]")

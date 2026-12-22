"""Paket 9 (#207), Korrektur 1, shares: the purpose of a share that repeats wording hidden later (in the workspace
that shared it, or in the one it is shared with) is ``[gesperrt]`` where the share is read and where it is listed
(owner question 2 of Korrektur 1, built as the default: reads only, the share itself is not changed, what may be used
is still decided by ``shared.standing`` alone); ``[[`` with each of five invisible characters and hidden wording
written otherwise are refused as the purpose of a share."""

import json
import unicodedata

import pytest

from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import shared
from open_intelligence.knowledge.articles import HIDDEN, HiddenWordings
from open_intelligence.knowledge.store import KnowledgeError
from test_p9_hostile_article import H, INVISIBLE
from test_p9_hostile_share import hide
from test_redaktion import root  # noqa: F401 - fixture
from test_research import store_of
from test_shares import LIBRARY, PURPOSE, made, received  # noqa: F401 - fixture

VARIANTS = {"decomposed umlauts": unicodedata.normalize("NFD", H),
            "markdown inside": H.replace("geheimen Vermerk", "**geheimen Vermerk**"),
            "doubled spaces": H.replace(" ", "  ")}


def dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def share(root, made, purpose):
    return store_of(root, "fall").share([made["private"]], LIBRARY, purpose=purpose, actor="jutta")


@pytest.mark.parametrize("where", ["fall", LIBRARY])
def test_a_purpose_hidden_later_is_gesperrt_where_the_share_is_read(root, made, where):
    purpose = f"Zweck: {H}"
    share(root, made, purpose)
    assert [item["purpose"] for item in received(root)] == [purpose]
    hide(root) if where == "fall" else store_of(root, LIBRARY).block(
        "claim", store_of(root, LIBRARY).add_claim(H, kind="hypothese", rendering="interpretation", actor="jutta"),
        reason="privacy", actor="jutta")
    items = received(root)
    assert [item["purpose"] for item in items] == [HIDDEN] and H not in dump(items)
    assert items[0]["status"] == "active"           # the share itself is not changed, only how its purpose is shown


def test_a_purpose_hidden_later_is_gesperrt_where_the_shares_are_listed(root, made):
    purpose = f"Zweck: {H}"
    share(root, made, purpose)
    assert [s["purpose"] for s in store_of(root, "fall").shares()] == [purpose]
    hide(root)
    listed = store_of(root, "fall").shares()
    assert [s["purpose"] for s in listed] == [HIDDEN] and H not in dump(listed)


def test_a_purpose_that_cannot_be_checked_now_is_not_shown(root, made, monkeypatch):
    share(root, made, PURPOSE)

    def incomplete(self, normalized):
        raise StoreError("store_unavailable", "the marks of the wordings are not complete")
    monkeypatch.setattr(HiddenWordings, "look_up", incomplete)
    assert [item["purpose"] for item in received(root)] == [HIDDEN]


def test_a_workspace_that_cannot_be_read_now_shows_no_purpose(root, made, monkeypatch):
    share(root, made, PURPOSE)
    from open_intelligence.knowledge import articles

    def unreadable(self, *, record=True):
        raise KnowledgeError("cannot be read now")
    monkeypatch.setattr(articles.Articles, "_hidden_texts", unreadable)
    items = shared.received(store_of(root, LIBRARY).ctx, store_of(root, LIBRARY).authority)
    assert [item["purpose"] for item in items] == [HIDDEN]


def test_the_uids_alone_are_read_without_the_purposes(root, made, monkeypatch):
    share(root, made, PURPOSE)
    monkeypatch.setattr(shared, "_shown_purposes", lambda *args: pytest.fail("the purposes were asked"))
    library = store_of(root, LIBRARY)
    assert [item["purpose"] for item in shared.received(library.ctx, library.authority, purposes=False)] == [PURPOSE]


@pytest.mark.parametrize("invisible", INVISIBLE)
def test_brackets_kept_apart_in_the_purpose_of_a_share_are_refused(root, made, invisible):
    with pytest.raises(KnowledgeError, match="nothing shared: the purpose of the share holds \\[\\["):
        share(root, made, f"Zweck [{invisible}[A1]]")
    assert received(root) == []


@pytest.mark.parametrize("variant", sorted(VARIANTS))
def test_hidden_wording_written_otherwise_as_the_purpose_of_a_share(root, made, variant):
    share(root, made, f"Zweck: {VARIANTS[variant]}")
    hide(root)
    items = received(root)
    assert [item["purpose"] for item in items] == [HIDDEN] and VARIANTS[variant] not in dump(items)
    with pytest.raises(KnowledgeError, match="nothing shared: the purpose of the share repeats"):
        share(root, made, f"Ein anderer Zweck: {VARIANTS[variant]}")


# -- the pages of the Redaktion (the check of stage 3: the collection page named a hidden purpose) -------------------------

def test_no_page_of_the_redaktion_names_a_purpose_hidden_later(root, made):
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.collections import Collections
    from test_redaktion import client
    purpose = f"Weitergabe: {H}"
    share(root, made, purpose)
    library = store_of(root, LIBRARY)
    articles = Articles(library)
    articles.create("eigen", title="Eigen", actor="jutta")
    articles.save("eigen", "# Eigen\n\nDas war deutlich. {: .einordnung}\n", actor="jutta")
    for p in articles.passages("eigen"):
        articles.review("eigen", p["position"], asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    articles.set_status("eigen", "in_review", actor="jutta")
    articles.set_status("eigen", "approved", actor="anna", purpose=purpose)
    collections = Collections(articles)
    collections.create("band", title="Band", kind="dossier", actor="jutta")
    collections.save("band", [("eigen", None)], actor="jutta")
    collections.approve("band", purpose=purpose, actor="anna")
    c = client(root, LIBRARY)
    pages = ("/sammlung/band", "/artikel/eigen/versionen", "/geteilt")
    assert all(purpose in c.get(page).text for page in pages)        # what the test below rests on
    hide(root)                                                         # hidden where the share comes from …
    library.block("claim", library.add_claim(H, kind="hypothese", rendering="interpretation", actor="jutta"),
                  reason="privacy", actor="jutta")                     # … and in the library
    for page in pages:
        text = c.get(page).text
        assert H not in text and "Vermerk zur Fondsliste" not in text, page

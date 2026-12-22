"""K3a (#198 section 4.5): the hidden wordings are read once in a call of a public method.

``Articles._hidden_texts`` reads every claim and every quote of the workspace to find the wordings that may
not be repeated. A public method that shows several versions (``versions``, ``articles``, ``comments``,
``proposals``, ``diff``) read them once for every version, and the editor of the Redaktion once for the version
and once more for its passages. Now each call reads them once and hands them on; ``Articles.shown`` gives a
version and its passages from one computation.

Held here:

- every such call reads the hidden wordings once, however many versions it shows;
- each gives what the computation of one version after the other gives, with real blocks;
- nothing is kept: the object holds no wordings, a block between two calls works in the second, and the check
  before a write reads anew, also right after a page was computed (T5).
"""

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import HIDDEN, Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_k3a_redaktion import redaktion, root, text  # noqa: F401
from test_knowledge import AUTHORITY

SECRET = "Der Vorstand hat die Rückstellung für das Verfahren um vierzig Millionen Euro erhöht."
OTHER = "Die Aufsicht hat dem Institut eine Frist von sechs Wochen für die Nachbesserung gesetzt."
PLAIN = "Ein Absatz in eigenen Worten, der nichts wiederholt."


def knowledge(root) -> KnowledgeStore:
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def claim(store, words: str) -> int:
    return store.add_claim(words, kind="quellenaussage", rendering="sinngemaess", actor="jutta")


@pytest.fixture
def written(root):
    """Two articles. ``bericht`` has three versions, comments on two of them and proposals on two; version 1 and
    a proposal repeat the wording of one claim, version 2 cites another. ``notiz`` has one version that repeats
    the first wording. Nothing is blocked yet."""
    store = knowledge(root)
    secret, other = claim(store, SECRET), claim(store, OTHER)
    articles = Articles(store)
    articles.create("bericht", title="Bericht", actor="jutta")
    articles.save("bericht", f"# Bericht\n\n{SECRET}\n\n{PLAIN}\n", actor="jutta")
    articles.comment("bericht", "Zur ersten Fassung, zweiter Absatz.", actor="anna", position=2)
    articles.comment("bericht", "Zur ersten Fassung im Ganzen.", actor="anna")
    articles.propose("bericht", 3, f"{PLAIN} {SECRET}", actor="anna")
    articles.propose("bericht", 3, "Ein anderer Vorschlag in eigenen Worten.", actor="anna")
    articles.save("bericht", f"# Bericht\n\nDie Aufsicht setzte eine Frist [[A{other}]].\n\n{PLAIN}\n", actor="jutta")
    articles.comment("bericht", "Zur zweiten Fassung, zweiter Absatz.", actor="anna", position=2)
    articles.propose("bericht", 2, "Die Aufsicht setzte dem Institut eine Frist.", actor="anna")
    articles.save("bericht", f"# Bericht\n\n{PLAIN}\n\nNoch ein eigener Absatz.\n", actor="jutta")
    articles.create("notiz", title="Notiz", actor="jutta")
    articles.save("notiz", f"# Notiz\n\n{SECRET}\n", actor="jutta")
    return {"secret": secret, "other": other}


@pytest.fixture
def blocked(root, written):
    """The same, with the first claim blocked: version 1 of ``bericht``, one proposal and ``notiz`` now repeat
    hidden wording."""
    knowledge(root).block("claim", written["secret"], reason="privacy", actor="jutta")
    return written


class Readings:
    """How often the hidden wordings were read (``Articles._hidden_texts``)."""

    def __init__(self, monkeypatch):
        self.count, read = 0, Articles._hidden_texts

        def counted(articles, **kwargs):
            self.count += 1
            return read(articles, **kwargs)
        monkeypatch.setattr(Articles, "_hidden_texts", counted)


CALLS = {
    "versions": lambda a: a.versions("bericht"),
    "articles": lambda a: a.articles(),
    "comments": lambda a: a.comments("bericht"),
    "proposals": lambda a: a.proposals("bericht"),
    "diff": lambda a: a.diff("bericht", 1, 3),
    "shown": lambda a: a.shown("bericht"),
    "version": lambda a: a.version("bericht"),
    "passages": lambda a: a.passages("bericht"),
}


# -- once in a call ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(CALLS))
def test_a_call_reads_the_hidden_wordings_once(root, blocked, monkeypatch, name):
    articles = Articles(knowledge(root))
    readings = Readings(monkeypatch)
    assert CALLS[name](articles)
    assert readings.count == 1, f"{name} read the hidden wordings {readings.count} times"


def test_the_editor_reads_the_hidden_wordings_once(root, written, tmp_path, monkeypatch):
    _, client = redaktion(root, tmp_path)
    readings = Readings(monkeypatch)
    page = client.get("/artikel/bericht/bearbeiten")
    assert page.status_code == 200 and "Noch ein eigener Absatz." in text(page.text)
    assert readings.count == 1, f"the editor read the hidden wordings {readings.count} times"


def test_a_list_of_nothing_reads_no_hidden_wordings(root, monkeypatch):
    """No article, no comment, no proposal: nothing is shown, so nothing is read for it."""
    articles = Articles(knowledge(root))
    articles.create("leer", title="Leer", actor="jutta")
    readings = Readings(monkeypatch)
    assert articles.versions("leer") == [] and articles.comments("leer") == [] and articles.proposals("leer") == []
    assert articles.shown("leer") == (None, [])
    assert readings.count == 0


# -- the same answers ----------------------------------------------------------------------------------------

def one_by_one(articles: Articles, slug: str, number: int):
    """A version and its passages, each computed on its own (the way before this step)."""
    return articles._shown(articles._raw_version(slug, number))


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_shown_gives_the_version_and_the_passages(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    for number in (1, 2, 3, None):
        version, passages = articles.shown("bericht", number)
        assert version == articles.version("bericht", number) and passages == articles.passages("bericht", number)
        assert (version, passages) == one_by_one(articles, "bericht", number or 3)


def test_the_fixture_hides_what_it_says(root, blocked):
    """The comparisons below are not comparisons of open texts only."""
    articles = Articles(knowledge(root))
    version, passages = articles.shown("bericht", 1)
    assert version["protected"] and [p["position"] for p in passages if p["hidden"]] == [2]
    assert SECRET not in str(version) + str(passages)
    assert not articles.shown("bericht", 3)[0]["protected"]


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_the_versions_are_those_of_one_version_after_the_other(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    expected = [{k: v for k, v in one_by_one(articles, "bericht", n)[0].items() if k != "body"} for n in (1, 2, 3)]
    assert articles.versions("bericht") == expected


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_the_list_of_articles_names_the_latest_version_as_it_may_be_shown(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    rows = {row["slug"]: row for row in articles.articles()}
    assert rows["bericht"]["title"] == "Bericht" and rows["bericht"]["latest"] == {"number": 3, "status": "draft"}
    assert rows["notiz"]["title"] == "Notiz"   # its title passage is not hidden (approved 18.12.2026, #207 Paket 6)
    assert rows["notiz"]["latest"] == {"number": 1, "status": "draft"}


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_the_comments_are_hidden_as_their_versions_say(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    rows = articles.comments("bericht")
    assert [row["number"] for row in rows] == [1, 1, 2]
    for row in rows:
        version, passages = one_by_one(articles, "bericht", row["number"])
        hidden = (row["position"] in {p["position"] for p in passages if p["hidden"]}
                  or (row["position"] is None and bool(version["protected"])))
        assert row["hidden"] == hidden and (row["text"] is None) == hidden
    assert [row["hidden"] for row in rows] == ([True, True, False] if state == "blocked" else [False] * 3)
    assert [row for row in rows if row["number"] == 2] == articles.comments("bericht", 2)


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_the_proposals_are_hidden_as_their_versions_and_their_texts_say(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    rows = articles.proposals("bericht")
    assert [(row["number"], row["position"]) for row in rows] == [(1, 3), (1, 3), (2, 2)]
    assert [row["hidden"] for row in rows] == ([True, False, False] if state == "blocked" else [False] * 3)
    assert all((row["text"] is None) == row["hidden"] for row in rows)
    assert SECRET not in str(rows) or state == "written"


def test_a_proposal_on_a_hidden_passage_is_hidden(root, written):
    """The other reason: the passage the proposal stands at is hidden, its own text repeats nothing."""
    store = knowledge(root)
    store.block("claim", written["other"], reason="privacy", actor="jutta")
    rows = Articles(store).proposals("bericht")
    assert [row["hidden"] for row in rows] == [False, False, True] and rows[2]["text"] is None


def test_a_proposal_on_a_passage_that_repeats_hidden_wording_is_hidden(root, written):
    """The third reason: the passage repeats a wording that is hidden now; it cites nothing, and the proposal
    is written in other words."""
    store = knowledge(root)
    articles = Articles(store)
    articles.propose("notiz", 2, "Ein Vorschlag in ganz eigenen Worten.", actor="anna")
    assert [row["hidden"] for row in articles.proposals("notiz")] == [False]
    store.block("claim", written["secret"], reason="privacy", actor="jutta")
    rows = articles.proposals("notiz")
    assert [row["hidden"] for row in rows] == [True] and rows[0]["text"] is None


@pytest.mark.parametrize("state", ["written", "blocked"])
def test_the_comparison_of_two_versions_is_that_of_their_passages(root, request, state):
    request.getfixturevalue(state)
    articles = Articles(knowledge(root))
    changes = articles.diff("bericht", 1, 3)
    assert changes and (SECRET in str(changes)) == (state == "written")
    if state == "blocked":
        assert HIDDEN in str(changes)


def test_a_version_that_does_not_exist_is_refused_before_anything_is_read(root, written, monkeypatch):
    articles = Articles(knowledge(root))
    readings = Readings(monkeypatch)
    with pytest.raises(KnowledgeError, match="no version 9"):
        articles.diff("bericht", 1, 9)
    assert readings.count == 0


# -- nothing is kept (T5) ------------------------------------------------------------------------------------

def test_the_object_keeps_no_hidden_wordings(root, blocked):
    articles = Articles(knowledge(root))
    for call in CALLS.values():
        call(articles)
    assert list(vars(articles)) == ["k"]
    assert not [name for name, value in vars(Articles).items() if isinstance(value, (list, dict, set, tuple))]


@pytest.mark.parametrize("name", sorted(CALLS))
def test_a_block_between_two_calls_works_in_the_second(root, written, name):
    """One object, two calls, a block between them (set through another object, as another request does)."""
    articles = Articles(knowledge(root))
    before = str(CALLS[name](articles))
    knowledge(root).block("claim", written["secret"], reason="privacy", actor="jutta")
    knowledge(root).block("claim", written["other"], reason="privacy", actor="jutta")
    after = str(CALLS[name](articles))
    assert SECRET not in after
    if name not in ("shown", "version", "passages"):      # the latest version repeats and cites nothing
        assert before != after


def test_the_check_before_a_write_reads_anew(root, written, monkeypatch):
    """A page is computed, then the claim is blocked, then the text is saved: the write is refused, and it read
    the hidden wordings itself (it was handed none)."""
    articles = Articles(knowledge(root))
    version, _ = articles.shown("bericht")
    knowledge(root).block("claim", written["secret"], reason="privacy", actor="jutta")
    readings = Readings(monkeypatch)
    with pytest.raises(KnowledgeError, match="may not be used in an article"):
        articles.save("bericht", f"# Bericht\n\n{SECRET}\n", actor="jutta", basis=version["number"])
    assert readings.count == 1
    with pytest.raises(KnowledgeError, match="may not be used in an article"):
        articles.propose("bericht", 2, SECRET, actor="anna")
    assert readings.count == 3                            # the passage as shown, then the check of the new text
    with pytest.raises(KnowledgeError, match="cannot be restored"):
        articles.restore("bericht", 1, actor="jutta")
    assert articles.version("bericht")["number"] == 3

"""K3a (#198): a claim mark whose number no stored claim can have (``[[A<digits>]]`` with more digits than ``int``
converts, 4,300, or a number above the largest INTEGER of SQLite, 2**63 - 1, from 19 digits on) is a mark of a
claim that does not exist, on every path, and nothing fails on it uncontrolled.

What a mark of a claim that does not exist meets today, and so the overlong one now:

- **reading** (``articles.read``): the passage cites a number no claim has; nothing is shortened to a valid one;
- **saving, importing, proposing** (store, command line, Redaktion; a proposal may come from a model): refused,
  „cites claim A…, which does not exist“; nothing is stored;
- **checks before approval and export** (``problems``, ``Exporter.preflight``, ``export``, the preview, the
  Redaktion's pages and its preflight job): the claim is reported as one that does not exist, or the passage is
  hidden, and the export is refused. Only a body stored outside the product can hold such a mark (every way in
  refuses it); the tests write one into the database directly.
- **numbers in addresses and forms of the Redaktion** (claims, passages, versions, parts of a collection): an
  address with more than 12 digits is not found (404), a form or query number with more than 12 digits is refused
  as input (both as ``_number``); a version of a collection part that no row can have is a version that does not
  exist.

No message repeats the digits of such a number in full: it names the first 12 and their count
(``store.NoRow``). Before this change ``int`` raised a ValueError (more than 4,300 digits) and SQLite an
OverflowError (above 2**63 - 1): tracebacks on the command line, server errors in the Redaktion.
"""

import re
import socket
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles, claim_marks, foreign_text_obstacles, read
from open_intelligence.knowledge.export import ExportError, Exporter
from open_intelligence.knowledge.store import KnowledgeError
from test_articles import (AUTHORITY, PURPOSE, approve, articles, knowledge, root, rules,  # noqa: F401 - fixtures
                           review_all_ok, usable_claim)

LENGTHS = (1, 18, 19, 20, 4299, 4300, 4301, 100_000)
LARGEST = 2 ** 63 - 1
SHOWN = 12          # digits a message repeats of a number no row can have


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def nines(length: int) -> str:
    return "9" * length


def no_row(digits: str) -> bool:
    """Whether no stored row can have the number ``digits`` (more than 4,300 digits or above 2**63 - 1)."""
    significant = digits.lstrip("0")
    return len(significant) > 19 or int(significant or "0") > LARGEST


def assert_bounded(message: str, digits: str) -> None:
    """A message about the mark ``digits``: a number no row can have is named by its first digits and their count,
    never in full; any other number as it is (as a claim that does not exist is named today)."""
    if no_row(digits):
        assert f"{digits[:SHOWN]}… ({len(digits)} digits)" in message
        assert digits[:SHOWN + 1] not in message
        assert len(message) < 400
    else:
        assert f"A{int(digits)}" in message


def mark_body(digits: str, extra: str = "") -> str:
    return f"# Titel\n\nDer Verband verlangte einen Deckel [[A{digits}]]. {{: .quellenaussage}}\n{extra}"


def store_body(knowledge, slug: str, body: str) -> None:
    """Write ``body`` over the latest version of ``slug`` in the database itself, as no way of the product can
    (every one refuses the mark): the erasure triggers that keep a version fixed are lifted for this one statement
    and made again as they were. The passages derived at saving stay as they were."""
    with sqlite3.connect(knowledge.path) as db:
        triggers = db.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' AND tbl_name = "
                              "'article_versions'").fetchall()
        for name, _ in triggers:
            db.execute(f"DROP TRIGGER {name}")
        db.execute("UPDATE article_versions SET body = ? WHERE id = (SELECT v.id FROM article_versions v JOIN "
                   "articles a ON a.id = v.article WHERE a.slug = ? ORDER BY v.number DESC LIMIT 1)", (body, slug))
        for _, sql in triggers:
            db.execute(sql)


# -- reading ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("length", LENGTHS)
def test_reading_a_mark_never_fails_and_never_shortens_its_number(length):
    digits = nines(length)
    _, passages = read(mark_body(digits))
    assert claim_marks(passages[1]["text"]) == [digits]        # the scanner gives the mark as written
    (claim,) = passages[1]["claims"]
    if no_row(digits):
        assert claim < 1                                        # a number no claim has, not a shortened one
        assert_bounded(f"A{claim}", digits)
    else:
        assert claim == int(digits)


def test_leading_zeros_do_not_count_and_a_zero_stays_claim_zero():
    _, passages = read("# T\n\nEins [[A" + "0" * 100_000 + "7]]. {: .tatsache}\n\nNull [[A" + "0" * 5000
                       + "]]. {: .tatsache}\n\nGrenze [[A" + "0" * 4000 + str(LARGEST) + "]]. {: .tatsache}\n")
    assert [p["claims"] for p in passages[1:]] == [[7], [0], [LARGEST]]


# -- saving, importing, proposing -------------------------------------------------------------------------------------

@pytest.mark.parametrize("length", LENGTHS)
def test_saving_importing_and_proposing_refuse_it_as_a_claim_that_does_not_exist(articles, knowledge, root, length):
    digits = nines(length)
    claim, _, _ = usable_claim(knowledge, root)
    articles.create("a", title="A", actor="tester")
    articles.save("a", mark_body(str(claim)), actor="tester")
    for attempt in (lambda: articles.save("a", mark_body(digits), actor="tester"),
                    lambda: articles.import_markdown(mark_body(digits).encode(), name="a.md", slug="a",
                                                     actor="tester"),
                    lambda: articles.import_markdown(mark_body(digits).encode(), name="b.md", slug="b",
                                                     actor="tester"),
                    lambda: articles.propose("a", 2, f"Neu [[A{digits}]]. {{: .quellenaussage}}", actor="tester")):
        with pytest.raises(KnowledgeError, match=r"cites claim A.*, which does not exist") as refused:
            attempt()
        assert_bounded(str(refused.value), digits)
    assert [v["number"] for v in articles.versions("a")] == [1] and articles.proposals("a") == []
    assert [a["slug"] for a in articles.articles()] == ["a"]


def test_a_valid_mark_beside_an_overlong_one_keeps_working(articles, knowledge, root):
    claim, _, _ = usable_claim(knowledge, root)
    long = nines(5000)
    both = mark_body(str(claim), f"\nUnd noch [[A{long}|so]]. {{: .quellenaussage}}\n")
    _, passages = read(both)
    assert passages[1]["claims"] == [claim] and passages[2]["claims"][0] < 1
    articles.create("a", title="A", actor="tester")
    with pytest.raises(KnowledgeError, match="passage 3 cites claim A") as refused:
        articles.save("a", both, actor="tester")      # as beside a claim that does not exist: the text is refused
    assert_bounded(str(refused.value), long)
    saved = articles.save("a", mark_body("0" * 5000 + str(claim)), actor="tester")   # the same claim, zeros before
    assert saved["number"] == 1 and articles.passages("a")[1]["claims"] == [claim]
    with pytest.raises(KnowledgeError, match="cites claim A0, which does not exist"):   # [[A0]] as before
        articles.save("a", mark_body("0"), actor="tester")


def test_a_text_for_a_package_is_checked_as_before(knowledge, root):
    found = foreign_text_obstacles(knowledge.ctx, AUTHORITY, mark_body(nines(5000)))
    assert any("[[A…]]" in f for f in found) and not any(nines(SHOWN + 1) in f for f in found)


# -- checks, preview and export of a body stored with such a mark -----------------------------------------------------

def approved_with_stored_mark(articles, knowledge, claim: int, digits: str) -> None:
    """Article ``a``, approved, citing ``claim`` twice; then its stored body cites ``digits`` in the second place."""
    articles.create("a", title="A", actor="tester")
    articles.save("a", mark_body(str(claim), f"\nUnd noch [[A{claim}]]. {{: .quellenaussage}}\n"), actor="tester")
    review_all_ok(articles, "a")
    approve(articles, "a")
    store_body(knowledge, "a", mark_body(str(claim), f"\nUnd noch [[A{digits}]]. {{: .quellenaussage}}\n"))


@pytest.fixture(params=(19, 4301, 100_000))
def stored(request, articles, knowledge, root):
    digits = nines(request.param)
    claim, _, _ = usable_claim(knowledge, root)
    approved_with_stored_mark(articles, knowledge, claim, digits)
    return digits, claim


def test_problems_and_the_case_of_the_cited_claims_read_it_as_a_claim_that_does_not_exist(articles, stored):
    articles.problems("a")                       # reads the passages stored at saving; no number of the text
    assert articles.case_of(articles._raw_version("a")["body"]) is None    # the claim of the test has no case


def test_the_preflight_reports_it_as_a_claim_that_does_not_exist(articles, stored):
    digits, claim = stored
    steps = []
    found = Exporter(articles).preflight("a", purpose=PURPOSE, progress=lambda step, done, total: steps.append(step))
    missing = [o for o in found["obstacles"] if o.startswith(f"claim A{digits[:SHOWN]}")]
    assert len(missing) == 1 and "no claim" in missing[0]
    assert_bounded(missing[0], digits)
    assert [c["id"] for c in found["claims"]] == [claim]           # the valid mark beside it is checked as before
    assert not any(digits[:SHOWN + 1] in o for o in found["obstacles"] + steps)


def test_the_export_is_refused(articles, stored, tmp_path):
    digits, _ = stored
    with pytest.raises(ExportError) as refused:
        Exporter(articles).export("a", tmp_path / "out", purpose=PURPOSE, actor="tester")
    assert any(o.startswith(f"claim A{digits[:SHOWN]}… ") for o in refused.value.obstacles)
    assert not any(digits[:SHOWN + 1] in o for o in refused.value.obstacles)
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_the_preview_is_refused_as_for_a_claim_that_does_not_exist(articles, stored):
    digits, _ = stored
    with pytest.raises(KnowledgeError, match="no claim") as refused:
        Exporter(articles).preview_html("a")
    assert_bounded(str(refused.value), digits)


# -- command line -----------------------------------------------------------------------------------------------------

def cli(root, *argv) -> int:
    return knowledge_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])


@pytest.mark.parametrize("length", (19, 4301, 100_000))
def test_the_command_line_refuses_saving_and_importing_it_without_a_traceback(root, tmp_path, capsys, length):
    digits = nines(length)
    file = tmp_path / "a.md"
    file.write_text(mark_body(digits), encoding="utf-8")
    assert cli(root, "article", "create", "a", "--title", "A") == cli_common.OK
    capsys.readouterr()
    for argv in (("article", "save", "a", str(file)), ("article", "import", str(file), "--slug", "b")):
        assert cli(root, *argv) == cli_common.USAGE
        err = capsys.readouterr().err
        assert "cites claim A" in err and "which does not exist" in err
        assert_bounded(err, digits)


@pytest.mark.parametrize("length", (19, 4301, 100_000))
def test_a_collection_part_of_such_a_version_is_a_version_that_does_not_exist(root, tmp_path, capsys, length):
    digits = nines(length)
    file = tmp_path / "a.md"
    file.write_text("# A\n\nEin Satz. {: .meinung}\n", encoding="utf-8")
    assert cli(root, "article", "create", "a", "--title", "A") == cli_common.OK
    assert cli(root, "article", "save", "a", str(file)) == cli_common.OK
    assert cli(root, "collection", "create", "d", "--title", "D", "--kind", "dossier") == cli_common.OK
    capsys.readouterr()
    assert cli(root, "collection", "save", "d", "--part", f"a:{digits}") == cli_common.USAGE
    err = capsys.readouterr().err
    assert "has no version" in err                                    # as a version that does not exist
    assert f"{digits[:SHOWN]}… ({length} digits)" in err and digits[:SHOWN + 1] not in err
    assert cli(root, "collection", "save", "d", "--part", "a:0") == cli_common.USAGE   # 0 is refused as before
    assert "ARTICLE or ARTICLE:VERSION" in capsys.readouterr().err


# -- Redaktion --------------------------------------------------------------------------------------------------------

REDAKTION_LENGTHS = (19, 4301, 30_000)       # an address longer than about 32,000 characters is not sent at all


@pytest.fixture
def redaktion(tmp_path):
    """(store, client, claim): a Redaktion with a usable claim and the approved article ``a`` that cites it."""
    from open_intelligence.cli_common import context
    from open_intelligence.data.scope import WorkspaceRegistry
    from open_intelligence.knowledge.store import KnowledgeStore
    from open_intelligence.redaktion.app import Config, create_app
    from starlette.testclient import TestClient
    from test_redaktion import BASE, TOKEN
    root = tmp_path / "redaktion"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    client = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte"))),
                        base_url=BASE, follow_redirects=False, raise_server_exceptions=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim, _, _ = usable_claim(knowledge, root)
    articles = Articles(knowledge)
    articles.create("a", title="A", actor="jutta")
    articles.save("a", mark_body(str(claim), f"\nUnd noch [[A{claim}]]. {{: .quellenaussage}}\n"), actor="jutta")
    review_all_ok(articles, "a")
    approve(articles, "a")
    return knowledge, client, claim


def refusal(response) -> str:
    """The message of a refused request (a refused text is shown again in its form for editing; that is the
    person's own text, not a message)."""
    assert response.status_code == 400, response.status_code
    return re.search(r'<p class="fehler" role="alert">(.*?)</p>', response.text, re.S).group(1)


@pytest.mark.parametrize("length", REDAKTION_LENGTHS)
def test_the_redaktion_refuses_saving_and_importing_it(redaktion, length):
    from test_redaktion import BASE, csrf, post
    _, c, _ = redaktion
    digits = nines(length)
    page = c.get("/artikel/a/bearbeiten").text
    text = refusal(post(c, "/artikel/a/speichern", page, body=mark_body(digits), basis_version="1"))
    assert text.startswith("passage 2 cites claim A") and "which does not exist" in text
    assert_bounded(text, digits)
    imported = c.post("/artikel-import", data={"csrf": csrf(page), "slug": "b", "tools": ""},
                      files={"datei": ("b.md", mark_body(digits).encode(), "text/markdown")}, headers={"Origin": BASE})
    text = refusal(imported)
    assert "cites claim A" in text
    assert_bounded(text, digits)


@pytest.mark.parametrize("length", REDAKTION_LENGTHS)
def test_the_redaktion_shows_an_article_stored_with_it_without_a_server_error(redaktion, length):
    from test_redaktion import post
    from test_redaktion_writing import run_job
    knowledge, c, claim = redaktion
    digits = nines(length)
    store_body(knowledge, "a", mark_body(str(claim), f"\nUnd noch [[A{digits}]]. {{: .quellenaussage}}\n"))
    for path in ("/artikel/a", "/artikel/a/bearbeiten", "/artikel/a/passage/2", "/artikel/a/passage/3",
                 "/artikel/a/versionen", "/artikel/a/export", "/artikel/a/arbeitsfassung.md"):
        assert c.get(path).status_code == 200, path
    preview = refusal(c.get("/artikel/a/vorschau"))                 # „no claim …“, as for any claim that does not exist
    assert "no claim" in preview
    assert_bounded(preview, digits)
    check = run_job(c, post(c, "/artikel/a/vorpruefung", c.get("/artikel/a/export").text, purpose=PURPOSE,
                            basis_version="1")).text
    assert "kein Export möglich" in check and f"{digits[:SHOWN]}… ({length} digits)" in check
    assert digits[:SHOWN + 1] not in check


@pytest.mark.parametrize("length", REDAKTION_LENGTHS)
def test_a_number_of_more_than_12_digits_in_an_address_names_nothing(redaktion, length):
    _, c, claim = redaktion
    digits = nines(length)
    for path in (f"/aussage/{digits}", f"/artikel/a/passage/{digits}", f"/textfassung/{digits}",
                 f"/eintrag/{digits}"):
        assert c.get(path).status_code == 404, path
    assert c.get(f"/aussage/{nines(12)}").status_code == 400                   # a claim that does not exist
    assert c.get(f"/aussage/{'0' * 11}{claim}").status_code == 200            # leading zeros, as before


@pytest.mark.parametrize("length", REDAKTION_LENGTHS)
def test_a_number_of_more_than_12_digits_in_a_form_or_query_is_refused(redaktion, length):
    from test_redaktion import post
    _, c, claim = redaktion
    digits = nines(length)
    assert refusal(c.get(f"/artikel/a/versionen?a=1&b={digits}")) == "Eingabe ungültig: Versionen sind Zahlen"
    assert refusal(c.get(f"/artikel/a/vorschau?version={digits}")) == "Eingabe ungültig: Version ist eine Zahl"
    page = c.get("/artikel/a").text
    assert refusal(post(c, "/artikel/a/sammelpruefung", page, **{f"p{digits}": "nein"}, basis_version="1")) \
        == "Eingabe ungültig: Passage muss eine Zahl sein"
    assert refusal(post(c, "/artikel/a/uebernehmen", page, claim=str(claim), after=digits, basis_version="1")) \
        == "Eingabe ungültig: after muss eine Zahl sein"


@pytest.mark.parametrize("length", REDAKTION_LENGTHS)
def test_the_redaktion_names_a_collection_part_of_such_a_version_one_that_does_not_exist(redaktion, length):
    from test_redaktion import post
    _, c, _ = redaktion
    digits = nines(length)
    post(c, "/sammlungen", c.get("/sammlungen").text, slug="d", title="D", kind="dossier")
    text = refusal(post(c, "/sammlung/d/speichern", c.get("/sammlung/d").text, teile=f"a:{digits}", title="",
                        basis_version="0"))
    assert text.startswith("article a has no version")
    assert f"{digits[:SHOWN]}… ({length} digits)" in text and digits[:SHOWN + 1] not in text

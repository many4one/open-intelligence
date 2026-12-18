"""Paket 6 (#207): „Hilfsmittel“ is taken as given, and the status form offers only possible steps.

r3-alltag-4: the tools of a version are part of what a version says to readers („Geschrieben von … mit Hilfe
von …“). „Not given“ (``None``; no ``--tools``; no form field) keeps the latest version's entry; „empty“ (``""``)
clears it. A changed entry makes a new version (draft, without approval), also when the text is the same;
unchanged passages keep their review. The rule lives in ``Articles.save``; the command line and the Redaktion
only tell „not given“ from „empty“ (``tools_given``).

r3-alltag-9: the status form offers only the moves possible from the present status (``moves``); a refused
move names the way; restoring a version whose text is the latest's says „unverändert“.
"""

import json
import re

import pytest

from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import articles as module
from open_intelligence.knowledge.articles import TRANSITIONS
from open_intelligence.knowledge.store import KnowledgeError
from test_articles import PURPOSE, approve, articles, knowledge, no_network, review_all_ok, root, rules  # noqa: F401
from test_redaktion import BASE, TOKEN, post  # noqa: F401
from test_redaktion import data  # noqa: F401 - fixture
from open_intelligence.redaktion.app import Config, create_app
from starlette.testclient import TestClient

BODY = "# A\n\nText. {: .ueberleitung}\n\nNoch ein Satz. {: .meinung}\n"


def _reviewed_and_approved(articles, tools="Claude"):
    articles.create("a", title="A", actor="tester")
    articles.save("a", BODY, actor="tester", tools=tools)
    review_all_ok(articles, "a")
    approve(articles, "a")
    return articles.version("a")


# -- r3-alltag-4: the rule in Articles.save --------------------------------------------------------------

def test_not_given_keeps_the_entry_and_the_approval(articles):
    _reviewed_and_approved(articles)
    again = articles.save("a", BODY, actor="tester")             # tools not given
    assert again["unchanged"] and again["number"] == 1 and again["status"] == "approved"
    changed = articles.save("a", BODY + "\nNeu. {: .meinung}\n", actor="tester")
    assert changed["number"] == 2 and changed["tools"] == "Claude"


def test_an_empty_entry_clears_the_tools_also_without_a_text_change(articles):
    _reviewed_and_approved(articles)
    cleared = articles.save("a", BODY, actor="tester", tools="")
    assert not cleared["unchanged"] and cleared["number"] == 2 and cleared["tools"] == ""
    assert cleared["status"] == "draft" and cleared["approvals"] == []
    assert articles.problems("a") == []                          # unchanged passages keep their review
    assert articles.approval("a", 1)["approvals"][0]["purpose"] == PURPOSE
    assert articles.save("a", BODY, actor="tester", tools="")["unchanged"]


def test_a_changed_entry_alone_makes_a_new_version(articles):
    _reviewed_and_approved(articles)
    changed = articles.save("a", BODY, actor="tester", tools="Claude, DeepL")
    assert not changed["unchanged"] and changed["number"] == 2 and changed["tools"] == "Claude, DeepL"
    assert changed["status"] == "draft"
    assert articles.save("a", BODY, actor="tester", tools=" Claude, DeepL ")["unchanged"]


def test_a_working_copy_without_tools_is_imported_back_unchanged(articles):
    articles.create("a", title="A", actor="tester")
    articles.save("a", BODY, actor="tester", tools="")
    copy = articles.export_markdown("a")
    assert "Hilfsmittel: keine angegeben" in copy
    again = articles.import_markdown(copy.encode(), name="a.md", slug="a", actor="tester")
    assert again["unchanged"] and again["tools"] == ""


def test_tools_given_tells_not_given_from_empty():
    assert module.tools_given(None, {}) is None
    assert module.tools_given(None, {"tools": "Claude"}) == "Claude"
    assert module.tools_given("", {}) == ""
    assert module.tools_given("  ", {"tools": "Claude"}) == "Claude"
    assert module.tools_given("DeepL", {"tools": "Claude"}) == "DeepL"
    assert module.tools_given(None, {"tools": "keine angegeben"}) == ""


# -- r3-alltag-4: the command line -----------------------------------------------------------------------

def test_the_command_line_keeps_the_entry_unless_tools_are_given(articles, root, tmp_path, capsys):
    _reviewed_and_approved(articles)
    source = tmp_path / "a.md"
    source.write_text(BODY)
    args = ["--actor", "tester", "--store", str(root), "--workspace", "fall", "--json"]

    def run(*argv):
        code = knowledge_cli.main([*argv, *args])
        return code, json.loads(capsys.readouterr().out or "null")
    code, out = run("article", "save", "a", str(source))
    assert code == 0 and out["unchanged"] and out["number"] == 1 and out["tools"] == "Claude"
    assert articles.version("a")["status"] == "approved"
    source.write_text(BODY + "\nNeu. {: .meinung}\n")
    code, out = run("article", "save", "a", str(source))
    assert code == 0 and out["number"] == 2 and out["tools"] == "Claude"
    # Clearing from the command line: the facts block says so, as the working copy writes it. (``--tools ""``
    # cannot be told from a missing option while its recorded default is "" – tests/cli_contract.json.)
    source.write_text("---\nHilfsmittel: keine angegeben\n---\n" + BODY + "\nNeu. {: .meinung}\n")
    code, out = run("article", "save", "a", str(source))
    assert code == 0 and out["number"] == 3 and out["tools"] == ""


# -- r3-alltag-4 and -9: the Redaktion -----------------------------------------------------------------

@pytest.fixture
def c(root, tmp_path):
    app = create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte")))
    client = TestClient(app, base_url=BASE, follow_redirects=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return client


def _form(c, slug="a"):
    return c.get(f"/artikel/{slug}/bearbeiten").text


def _shown(response):
    from urllib.parse import unquote
    return unquote(response.headers.get("location", "")) if response.status_code == 303 else response.text


def test_the_editor_clears_and_changes_the_tools_on_their_own(c, articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta", tools="Claude")
    response = post(c, "/artikel/a/speichern", _form(c), body=BODY, tools="Claude, DeepL", basis_version="1")
    assert "Version 2 gespeichert" in _shown(response)
    assert articles.version("a")["tools"] == "Claude, DeepL"
    response = post(c, "/artikel/a/speichern", _form(c), body=BODY.replace("Text.", "Text, neu."), tools="",
                    basis_version="2")
    assert "Version 3 gespeichert" in _shown(response)
    assert articles.version("a")["tools"] == ""
    assert "mit Hilfe von" not in c.get("/artikel/a/vorschau").text


def test_a_form_without_the_tools_field_keeps_the_entry(c, articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta", tools="Claude")
    response = post(c, "/artikel/a/speichern", _form(c), body=BODY, basis_version="1")
    assert "keine Änderung" in _shown(response)
    post(c, "/artikel/a/speichern", _form(c), body=BODY + "\nNeu. {: .meinung}\n", basis_version="1")
    assert articles.version("a")["tools"] == "Claude"


def _options(page):
    form = page.split('action="/artikel/a/status"')[1].split("</form>")[0] if 'action="/artikel/a/status"' in page \
        else ""
    return re.findall(r'<option value="(\w+)"', form)


def test_the_status_form_offers_only_possible_steps(c, articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta")
    assert _options(c.get("/artikel/a").text) == ["in_review", "withdrawn"]
    articles.set_status("a", "in_review", actor="jutta")
    assert _options(c.get("/artikel/a").text) == ["draft", "approved", "withdrawn"]
    articles.set_status("a", "withdrawn", actor="jutta", note="aus Versehen")
    page = c.get("/artikel/a").text
    assert _options(page) == [] and "nur mit einer neuen Version" in page


def test_moves_follow_the_transitions():
    assert module.moves("draft") == ["in_review", "withdrawn"]
    assert module.moves("in_review") == ["draft", "approved", "withdrawn"]
    assert module.moves("approved") == ["draft", "approved", "withdrawn"]
    assert module.moves("withdrawn") == []
    for status, targets in TRANSITIONS.items():
        assert set(module.moves(status)) == targets | {"withdrawn"}


def test_a_refused_step_names_the_way(c, articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta")
    review_all_ok(articles, "a")
    with pytest.raises(KnowledgeError, match="cannot become approved; first in_review"):
        articles.set_status("a", "approved", actor="jutta", purpose=PURPOSE)
    page = c.get("/artikel/a").text
    response = post(c, "/artikel/a/status", page, to="approved", purpose=PURPOSE, basis_version="1", note="",
                    case="")
    assert "zuerst „in fachlicher Prüfung“" in _shown(response)
    articles.set_status("a", "withdrawn", actor="jutta", note="aus Versehen")
    with pytest.raises(KnowledgeError, match="cannot become draft; only a new version"):
        articles.set_status("a", "draft", actor="jutta")
    response = post(c, "/artikel/a/status", c.get("/artikel/a").text, to="draft", basis_version="1", note="",
                    case="")
    assert "nur mit einer neuen Version" in _shown(response)


def test_restoring_the_same_text_says_unchanged(c, articles):
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta")
    articles.save("a", BODY + "\nNeu. {: .meinung}\n", actor="jutta")
    articles.save("a", BODY, actor="jutta")                      # version 3 has the text of version 1
    articles.set_status("a", "withdrawn", actor="jutta", note="aus Versehen")
    page = c.get("/artikel/a/versionen").text
    assert 'name="number" value="1"' in page
    response = post(c, "/artikel/a/wiederherstellen", page, number="1", basis_version="3")
    shown = _shown(response)
    assert "unverändert" in shown and "wiederhergestellt" not in shown
    assert articles.version("a")["number"] == 3 and articles.version("a")["status"] == "withdrawn"


def test_a_version_stored_with_tools_not_given_says_without_tools(c, articles):
    """A version stored earlier with the working copy's „keine angegeben“ (owner decision 18.12.2026: the file
    line is the way to clear the tools) never reads „mit Hilfe von keine angegeben“ on the page."""
    articles.create("a", title="A", actor="jutta")
    articles.save("a", BODY, actor="jutta", tools=module.NO_TOOLS_GIVEN)
    page = c.get("/artikel/a/vorschau").text
    assert "mit Hilfe von" not in page and "ohne Hilfsmittel" in page

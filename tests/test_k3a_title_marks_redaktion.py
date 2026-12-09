"""K3a, N-1 (#201): the title rule for source marks through the forms of the Redaktion.

The rule sits in ``Articles`` (``create``, ``save``, ``problems``), so the Redaktion enforces it as the command line
does; here only that the forms refuse in German, and that a title stored before the rule is named on the article's
page as an obstacle of the whole article (it belongs to no passage).
"""

from open_intelligence.knowledge import articles as articles_module
from test_redaktion import data, post, root  # noqa: F401 - fixtures
from test_redaktion_writing import app, c, write  # noqa: F401 - fixtures

MARK = '[[S1 > "frei erfundener Wortlaut"]]'
BROKEN = '[[S1 >\n"frei erfundener Wortlaut"]]'
TEXT = "Erster Satz. {: .ueberleitung}\n"


def test_the_form_does_not_create_an_article_with_a_source_mark_in_its_title(c, data):  # noqa: F811
    for title in (f"Kostendeckel {MARK}", f"Kostendeckel {BROKEN}", "Kostendeckel `[[S1]]`"):
        refused = post(c, "/artikel", c.get("/artikel").text, title=title, slug="deckel", kind="artikel")
        assert refused.status_code == 400 and "Im Titel steht eine Quellenmarke" in refused.text
        assert "frei erfundener" not in refused.text.replace(title, "")
        assert c.get("/artikel/deckel").status_code == 400      # no such article


def test_a_title_stored_before_the_rule_is_named_as_an_obstacle_of_the_whole_article(c, data, monkeypatch):  # noqa: F811
    with monkeypatch.context() as earlier:
        earlier.setattr(articles_module, "title_marks", lambda text: [], raising=False)
        assert post(c, "/artikel", c.get("/artikel").text, title=f"Kostendeckel {MARK}", slug="deckel",
                    kind="artikel").status_code == 303
        assert write(c, "deckel", TEXT).status_code == 303
    page = c.get("/artikel/deckel").text
    assert "Hindernis (ganzer Artikel): fehlerhafte Marke: Im Titel steht eine Quellenmarke" in page
    assert "Passage None" not in page and "a source mark in the title" not in page

"""What a person took out of an article does not go out from the research it came from; the page of a source (ADR-082)."""

import html
import json
import re

import pytest

from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.knowledge import flowexport
from open_intelligence.knowledge.lesung_ablage import Orders

from test_asking import a  # noqa: F401
from test_flow_article import HERE, body, t  # noqa: F401
from test_flow_export import LETTER, PURPOSE, export, linked, p, packages, released, without_the_locked_quote  # noqa: F401
from test_flow_notes import hang, hanging
from test_lesung import CONSENT, OPEN, s  # noqa: F401
from test_lesung_redaktion import DEMAND, d  # noqa: F401
from test_redaktion import post


def quotes(tmp_path) -> list[str]:
    package = json.loads((tmp_path / "paket/paket.json").read_text())
    return [one["wortlaut"] for source in package["quellen"] for one in source["belege"]]


def found_twice(p) -> int:  # noqa: F811
    """The place the research found hangs on the line of its source too; the number of its claim."""
    without_the_locked_quote(p)
    store = p["ctx"].originals()
    content = store.read(p["letter"].retrieval_id, authority=CONSENT)
    content = content if isinstance(content, bytes) else next(one for one in content if isinstance(one, bytes))
    store.put(OriginalRecord(content, "dip", "document", LETTER, LETTER, LETTER, "2026-11-24T10:00:00+00:00", p["letter"].content_type, 200, {}),
              restrictions=OPEN, authority=CONSENT)
    hang(p, (2, DEMAND))
    return hanging(p)[2][0]


@pytest.mark.parametrize("later", [False, True], ids=["found before", "found again afterwards"])
def test_a_quote_taken_out_does_not_come_back_from_the_research(p, tmp_path, monkeypatch, later):  # noqa: F811
    claim = found_twice(p)
    page = p["c"].get(HERE).text
    fields = {name: html.unescape(re.search(rf'name="{name}" value="([^"]*)"', page)[1]) for name in ("basis_version", "zitate")}
    texts = {m[1]: html.unescape(m[2]) for m in re.finditer(r'<textarea[^>]*name="(text_\d+)"[^>]*>\n?(.*?)</textarea>', page, re.S)}
    assert post(p["c"], f"{HERE}/speichern", page, heraus=f"2:{claim}", **fields, **texts).status_code == 303 and 2 not in hanging(p)
    released(p)
    if later:       # the person took a result over after that, which has the passage again
        number = p["texts"].version("kosten")["number"]
        monkeypatch.setattr(Orders, "accepted_as", lambda self, order, result: number)
    export(p, tmp_path)
    assert bool(quotes(tmp_path)) is later


def test_a_quote_that_went_with_its_sentence_comes_back_with_it(p, tmp_path):  # noqa: F811
    claim = found_twice(p)
    whole = body(p).replace(f" [[A{claim}]]", "")
    line = next(one for one in whole.split("\n") if one.startswith("2. ["))
    p["texts"].save("kosten", re.sub(r"\[2\]\([^)]*\)", "", whole).replace(line + "\n", "").replace("\n" + line, ""), actor="jutta")
    assert 2 not in hanging(p)
    p["texts"].save("kosten", whole, actor="jutta")
    released(p)
    export(p, tmp_path)
    assert quotes(tmp_path)


def test_a_quote_only_the_research_brought_goes_out_and_is_said(p, tmp_path):  # noqa: F811
    released(p)
    assert any("das Fenster der Fußnote nicht zeigt: Fußnote 2" in hint for hint in packages(p).preflight("kosten", purpose=PURPOSE)["hints"])
    export(p, tmp_path)
    assert quotes(tmp_path)


def test_the_page_of_the_file_goes_before_a_page_the_name_speaks_of():
    def page(label):
        return flowexport.Packages._listed(f"1. [{label}]({LETTER}#page=12)", [])[0][1]["seite"]
    assert [page(label) for label in ("Drucksache, Seite 3 der Anlage, PDF-Seite 12", "Bericht, Seite 9", "Bericht")] == ["12", "9", "12"]

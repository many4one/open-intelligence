"""Paket 10 (#207), finding B1 of stage A: a member's link is checked for hidden wording also as a reader decodes it
(``CaseStore.link_forms``): percent-encoded, with ``+`` for spaces and with ``-`` or ``_`` between the words, as an
address copied from the address bar carries it. On the order file, the coverage page and the package alike."""

from urllib.parse import quote, quote_plus

import pytest

from open_intelligence.cases.store import CaseStore, link_forms
from open_intelligence.cli_common import context
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import hide, pack

ENCODED = {"percent": "https://example.test/" + quote(H),
           "plus": "https://example.test/?q=" + quote_plus(H),
           "hyphens": "https://example.test/" + H.replace(" ", "-"),
           "underscores": "https://example.test/" + H.replace(" ", "_")}


def _link(root, link):
    cases = CaseStore(context(root, "fall"))
    member = cases.compared("f")[0]
    with cases._db() as db:
        db.execute("UPDATE members SET link = ? WHERE id = ?", (link, member.id))


def _order(root, out):
    return cli(root, "order", "f", "--output", str(out))


def _coverage(root, out):
    return cli(root, "coverage", "f", "--out", str(out))


WAYS = {"order": (_order, "auftrag.json", "no order file: the link of member"),
        "coverage": (_coverage, "abdeckung.html", "no coverage page: the link of member"),
        "package": (pack, "paket", "no package: the link of member")}


@pytest.mark.parametrize("way", sorted(WAYS))
@pytest.mark.parametrize("form", sorted(ENCODED))
def test_hidden_wording_in_an_encoded_link_does_not_go_out(root, case, tmp_path, capsys, form, way):
    assert H not in ENCODED[form]
    _link(root, ENCODED[form])
    hide(root)
    make, name, refusal = WAYS[way]
    out = tmp_path / "aus" / name
    out.parent.mkdir()
    capsys.readouterr()
    assert make(root, out) != 0
    said = capsys.readouterr()
    assert refusal in said.err
    assert not out.exists() or carries(files(out)) == []
    assert ENCODED[form] not in said.err and H not in said.err


@pytest.mark.parametrize("way", sorted(WAYS))
def test_an_encoded_link_without_hidden_wording_goes_out_unchanged(root, case, tmp_path, way):
    link = "https://example.test/" + quote("Eine harmlose Seite") + "?a=b+c&d=e-f_g"
    _link(root, link)
    hide(root)
    make, name, _ = WAYS[way]
    out = tmp_path / name
    assert make(root, out) == 0
    if way == "order":
        assert link in out.read_text(encoding="utf-8")


def test_the_forms_of_a_link():
    assert link_forms("") == "" and link_forms("https://a.test/x") == "https://a.test/x"
    assert link_forms("https://a.test/a%20b+c-d_e").split("\n") == [
        "https://a.test/a%20b+c-d_e", "https://a.test/a b c-d_e", "https://a.test/a b c d e"]

"""Paket 9 (#207), hostile tests first: hidden wording typed into a case (its title and question, the label and note
of a member, the query of a recorded search) never reaches an Auswertungspaket of the case (P). The stages are named
in ``test_p9_hostile_article``; the fields are typed with ``case correct`` (stage 2) before the wording is hidden
(since stage 3 ``case correct`` refuses a field that repeats wording hidden at that moment)."""

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from test_case_package import case, cli, no_network, root  # noqa: F401 - fixtures
from test_p9_hostile_article import H, carries, files
from test_p9_hostile_package import hide, pack


def typed(root, field):
    cases = CaseStore(context(root, "fall"))
    if field == "search":
        cases.record_search("f", source="lobbyregister", query=H, found=1, taken=1, actor="tester")
        return
    option = {"title": ("--title",), "question": ("--question",), "label": ("--member", "1", "--label"),
              "note": ("--member", "1", "--note")}[field]
    assert cli(root, "correct", "f", *option, H) == 0


FIELDS = ("label", "note", "question", "search", "title")      # each reaches the package today (eae3319)


@pytest.mark.parametrize("field", FIELDS)
def test_hidden_wording_typed_into_a_case_does_not_reach_its_package(root, case, tmp_path, field):
    typed(root, field)
    hide(root)
    out = tmp_path / "paket"
    pack(root, out)
    assert carries(files(out) if out.is_dir() else {}) == []


@pytest.mark.parametrize("field", FIELDS)
def test_the_case_fields_reach_the_package_when_nothing_is_hidden(root, case, tmp_path, field):
    """The test above rests on this: without anything hidden, what was typed is in the package."""
    typed(root, field)
    out = tmp_path / "paket"
    assert pack(root, out) == 0
    assert carries(files(out))

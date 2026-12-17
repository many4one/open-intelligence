"""The read-only list of approvals that would lapse through Paket 2c (#207; owner decision of 17.12.2026)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from open_intelligence.knowledge.store import KnowledgeStore

from test_export import AUTHORITY, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "approvals_lapsing_visible.py"
SECRET = "Frau Beispiel schuldet dem Verband 4711 Euro"
BOLD = "Frau Beispiel **schuldet** dem Verband 4711 Euro"


def _script():
    spec = importlib.util.spec_from_file_location("approvals_lapsing_visible", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _approved(s, slug, body):
    s["articles"].create(slug, title=slug.upper(), actor="jutta")
    s["articles"].save(slug, f"# {slug.upper()}\n\n{body} {{: .meinung}}\n", actor="jutta")
    review_and_approve(s, slug=slug, case="f")


def _block(s):
    k = s["knowledge"]
    claim = k.add_claim(SECRET + ".", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    k.block("claim", claim, reason="privacy", actor="jutta")
    return claim


def test_an_approval_that_repeats_a_hidden_wording_only_in_markup_is_listed(setup, capsys):
    s = setup
    _approved(s, "fett", BOLD + ".")
    _approved(s, "sauber", "Eine ganz andere Aussage über den Verband.")
    claim = _block(s)
    module = _script()
    entries = module.scan_scope(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True))
    assert [(e["slug"], e["version"]) for e in entries] == [("fett", 1)]
    assert entries[0]["repeats"] == [f"the wording of hidden claim A{claim}"]
    assert module.main(["--store", str(s["ctx"].root), "--workspace", "fall", "--json"]) == 1
    out = capsys.readouterr().out
    assert SECRET not in out and "schuldet" not in out and json.loads(out)["entries"][0]["slug"] == "fett"


def test_an_approval_already_caught_by_the_earlier_comparison_is_not_listed(setup):
    s = setup
    _approved(s, "schlicht", SECRET + ".")
    _block(s)
    assert _script().scan_scope(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True)) == []


def test_a_cited_claim_with_the_wording_in_markup_is_listed(setup):
    s = setup
    k = s["knowledge"]
    from test_export import QUOTE
    cited = k.add_claim("Laut Stellungnahme: " + BOLD + ".", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta", case="f")
    k.add_quote(cited, sha256=s["statement"].sha256, quote=QUOTE, actor="jutta")
    k.assess(cited, decision="confirmed", note="geprüft", actor="anna", state=2)
    s["articles"].create("w", title="W", actor="jutta")
    s["articles"].save("w", f"# W\n\nEigene Worte [[A{cited}]]. {{: .quellenaussage}}\n", actor="jutta")
    review_and_approve(s, slug="w", case="f")
    claim = _block(s)
    (entry,) = _script().scan_scope(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True))
    assert entry["slug"] == "w" and entry["repeats"] == [f"cited claim A{cited}: the wording of hidden claim A{claim}"]


def test_nothing_hidden_nothing_listed_and_the_store_is_not_written(setup):
    s = setup
    _approved(s, "fett", BOLD + ".")
    before = s["knowledge"].path.read_bytes()
    assert _script().main(["--store", str(s["ctx"].root), "--workspace", "fall"]) == 0
    assert s["knowledge"].path.read_bytes() == before


def test_an_approved_collection_with_such_an_article_version_is_listed(setup):
    from open_intelligence.knowledge.collections import Collections
    from test_export import PURPOSE
    s = setup
    _approved(s, "fett", BOLD + ".")
    _approved(s, "sauber", "Eine ganz andere Aussage über den Verband.")
    collections = Collections(s["articles"])
    for slug, parts in (("band", [("fett", None), ("sauber", None)]), ("rein", [("sauber", None)])):
        collections.create(slug, title=slug, kind="buch", actor="jutta")
        collections.save(slug, parts, actor="jutta")
        collections.approve(slug, purpose=PURPOSE, actor="anna")
    _block(s)
    entries = _script().scan_scope(KnowledgeStore(s["ctx"], AUTHORITY, read_only=True))
    assert [(e["kind"], e["slug"]) for e in entries] == [("article", "fett"), ("collection", "band")]
    assert entries[1]["parts"] == ["fett version 1"]

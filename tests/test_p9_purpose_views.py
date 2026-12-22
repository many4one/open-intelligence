"""Paket 9 (#207): the purpose of an approval that repeats wording hidden later is ``[gesperrt]`` in every view of the
version, of an article and of a collection (the lists of its versions and status changes, its approvals and their
problems), not only where an approval is asked for (``approval``) and in the lists of exports. Found by the check of
stage 3: ``version`` and ``versions`` still named it."""

import json

from open_intelligence.knowledge.collections import Collections
from test_export import AUTHORITY, PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401
from test_p9_hostile_article import H, hide

PURPOSE_H = f"Weitergabe: {H}"


def dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def test_an_article_names_a_purpose_hidden_later_nowhere(setup, tmp_path):
    s = setup
    review_and_approve(s, purpose=PURPOSE_H)
    s["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE_H, actor="jutta")
    hide(s)
    views = {"version": s["articles"].version("bericht"), "versions": s["articles"].versions("bericht"),
             "shown": s["articles"].shown("bericht")[0], "editable": s["articles"].editable("bericht")[0],
             "article": s["articles"].article("bericht"), "approval": s["articles"].approval("bericht"),
             "exports": s["exporter"].exports("bericht"),
             "preflight": s["exporter"].preflight("bericht", purpose=PURPOSE_H)["obstacles"]}
    assert [name for name, view in views.items() if H in dump(view)] == []
    version = s["articles"].version("bericht")
    assert [a["purpose"] for a in version["approvals"]] == ["[gesperrt]"]
    assert version["status_event"]["purpose"] == "[gesperrt]"


def test_an_article_keeps_its_purposes_while_nothing_is_hidden(setup):
    s = setup
    review_and_approve(s, purpose=PURPOSE_H)
    version = s["articles"].version("bericht")
    assert [a["purpose"] for a in version["approvals"]] == [PURPOSE_H]
    assert [e["purpose"] for e in version["events"] if e["status"] == "approved"] == [PURPOSE_H]
    assert [a["purpose"] for v in s["articles"].versions("bericht") for a in v["approvals"]] == [PURPOSE_H]


def collection(s, purpose):
    review_and_approve(s, purpose=purpose)
    c = Collections(s["articles"])
    c.create("sammlung", title="Sammlung", kind="dossier", actor="jutta")
    c.save("sammlung", [("bericht", None)], actor="jutta")
    c.approve("sammlung", purpose=purpose, actor="anna")
    return c


def test_a_collection_names_a_purpose_hidden_later_nowhere(setup, tmp_path):
    s = setup
    c = collection(s, PURPOSE_H)
    c.export("sammlung", tmp_path / "c", purpose=PURPOSE_H, actor="jutta")
    hide(s)
    views = {"collections": c.collections(), "version": c.version("sammlung"), "versions": c.versions("sammlung"),
             "approval": c.approval("sammlung"), "exports": c.exports("sammlung"),
             "problems": c.problems("sammlung")}
    assert [name for name, view in views.items() if H in dump(view)] == []
    assert [a["purpose"] for a in c.version("sammlung")["approvals"]] == ["[gesperrt]"]
    assert c.approval("sammlung")["holds"] is False


def test_a_collection_keeps_its_purposes_while_nothing_is_hidden(setup):
    s = setup
    c = collection(s, PURPOSE)
    assert [a["purpose"] for a in c.version("sammlung")["approvals"]] == [PURPOSE]
    assert c.approval("sammlung")["holds"] is True

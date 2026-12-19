"""Paket 10: a package is judged by the documents recorded when it was made, not by the members of the case today
(taken over from the review of Korrektur 1). Synthetic store, no network."""

from open_intelligence.cases.store import OTHER_MEMBERS, FoundBy, Method
from test_case_package import AUTHORITY, case, cli, no_network, put, root  # noqa: F401
from test_library_protection import block
from test_p9_hostile_package import pack
from test_p10_korrektur1 import HINT_LINK, HINT_NAME, cases, hint, packed, released, views  # noqa: F401


def all_views_clean(root, capsys, hint_entry):
    shown = views(root, capsys)
    for name, text in shown.items():
        assert "Geheimverband" not in text, name
        assert HINT_LINK not in text, name
        assert hint_entry.sha256[:12] not in text, name
        assert "r9.txt" not in text, name
    return shown


def test_hint_removed_from_case_after_packing_then_blocked_still_affects(root, case, hint, packed, capsys):
    store = cases(root)
    member = next(m for m in store.members("f") if m.sha256 == hint.sha256)
    store.remove("f", member.id, reason="nicht mehr nötig", actor="tester", authority=AUTHORITY)
    assert released(root)[0]["holds"]
    block(root, hint)
    [row] = released(root)
    assert not row["holds"] and row["affected"] == [f"{OTHER_MEMBERS}: 1 gesperrt"]
    all_views_clean(root, capsys, hint)


def test_hint_added_after_first_package_affects_only_the_second(root, case, tmp_path, capsys):
    assert pack(root, tmp_path / "p1") == 0
    entry = put(root, b"Registereintrag R9 Geheimverband Nordwest mit genug Text fuer eine Textfassung.", "r9.txt",
                "lobbyregister")
    cases(root).add("f", entry.sha256, role="hint", label=HINT_NAME, authority=AUTHORITY, actor="tester",
                    found_by=FoundBy.of(Method.LOBBYREGISTER, register_number="R9"), link=HINT_LINK)
    assert pack(root, tmp_path / "p2") == 0
    block(root, entry)
    first, second = released(root)
    assert first["holds"] and not second["holds"]
    assert second["affected"] == [f"{OTHER_MEMBERS}: 1 gesperrt"]
    all_views_clean(root, capsys, entry)

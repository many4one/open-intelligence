"""K2, L6 for exports (#192, 4.3; ADR-080 section 3): a recorded export whose record a deletion erased is reported
as affected by that deletion, with the deletion as its cause, not merely as a changed manifest."""

from open_intelligence import cli_common
from open_intelligence.acquisition.deletion import delete_original
from open_intelligence.core.foundation import Operation
from test_export import PURPOSE, no_network, review_and_approve, root, rules, setup  # noqa: F401 (fixtures)
from test_knowledge import QUOTE

DELETING = cli_common.operator_authority("jutta", {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                                   Operation.REFERENCE, Operation.DELETE})


def test_l6_an_export_whose_record_was_erased_is_affected_by_the_deletion(setup, tmp_path):
    s = setup
    review_and_approve(s)
    s["exporter"].export("bericht", tmp_path / "e", purpose=PURPOSE, actor="jutta")
    [row] = s["exporter"].exports("bericht")
    assert row["holds"] and not row["erased_by"]
    assert QUOTE.encode() in s["knowledge"].path.read_bytes()
    assert delete_original(s["ctx"], DELETING, s["statement"].retrieval_id, actor="jutta").complete
    [row] = s["exporter"].exports("bericht")
    assert not row["holds"] and row["erased_by"]
    assert row["affected"][0].startswith("affected by a deletion: deleted wording was erased from its record")
    assert QUOTE.encode() not in s["knowledge"].path.read_bytes()
    assert s["knowledge"].verify_store()["problems"] == []

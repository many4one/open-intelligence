"""A barring block of a history comparison (a claim, its history evidence or the history reference) bars the
originals the comparison rests on (#207, Paket 2d, r3-wege-5)."""

import json

import pytest

from open_intelligence.data import blocks

from test_export import no_network, root, rules, setup  # noqa: F401  (fixtures)


def _history(setup):
    s = setup
    k = s["knowledge"]
    claim = k.add_claim("Der Entwurf weicht ab.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                        case="f")
    made = k.add_history(claim, designation="§ 1", version="T2", direction="contradicts", actor="jutta")
    with k._db() as db:
        inputs = {i["sha256"] for i in json.loads(db.execute(
            "SELECT inputs FROM history_refs WHERE id = ?", (made["history_ref"],)).fetchone()[0])}
    return k, claim, made, inputs


@pytest.mark.parametrize("target", ["claim", "evidence", "history_ref"])
def test_a_barring_block_of_a_history_comparison_bars_its_originals(setup, target):
    k, claim, made, inputs = _history(setup)
    assert inputs and blocks.passing_on_barred(setup["ctx"], inputs) == {}
    k.block(target, {"claim": claim, "evidence": made["evidence"], "history_ref": made["history_ref"]}[target],
            reason="permission_revoked", actor="jutta")
    assert set(blocks.passing_on_barred(setup["ctx"], inputs)) == inputs


def test_a_history_comparison_blocked_for_privacy_bars_nothing(setup):
    k, claim, made, inputs = _history(setup)
    k.block("claim", claim, reason="privacy", actor="jutta")
    assert blocks.passing_on_barred(setup["ctx"], inputs) == {}

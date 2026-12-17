"""A claim or quote blocked for a reason that forbids passing on keeps the whole document from leaving (#207,
Paket 2d, r3-wege-5; owner decision of 17.12.2026): case packages, copies for third parties and requests to a
model outside this machine are refused for legal_requirement, permission_revoked, terms_changed and
source_withdrawn; privacy, other and editorial withdrawal keep their scope (the blocked place only)."""

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks, protection
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from open_intelligence.knowledge.store import REASONS, KnowledgeStore

from test_case_package import SHARED, case, no_network, package, root  # noqa: F401  (fixtures)

ALL = OperatorAuthority("jutta", "open-source-research", frozenset(Operation), "test")
BARRING = sorted(blocks.PASSING_ON_BARRED_BY)
KEEPING = sorted(set(REASONS) - blocks.PASSING_ON_BARRED_BY)
QUOTE = SHARED.replace("ergeben", "haben")[:80]
EXTERNAL = protection.ModelEndpoint("https://api.example.test/v1", ("203.0.113.5",))


def _block(root, case, reason, *, target="evidence", workspace="fall", delete=False):
    k = KnowledgeStore(context(root, workspace), ALL)
    made = k.add_claim_with_quote("Eigene Aussage über den Entwurf.", kind="quellenaussage", rendering="sinngemaess",
                                  actor="jutta", sha256=case["law"].sha256, quote=QUOTE)
    evidence = k.evidence(made["claim"])[0]["id"]
    k.block(target, evidence if target == "evidence" else made["claim"], reason=reason, actor="jutta", delete=delete)
    return k


def _copy(root, case, tmp_path):
    out = tmp_path / "kopie.txt"
    try:
        code = acquisition_cli.main(["originals", "export", case["law"].retrieval_id, "--output", str(out),
                                   "--for-third-parties", "--store", str(root), "--workspace", "fall",
                                   "--actor", "jutta"])
    except SystemExit as stop:
        code = stop.code
    return code, out


def _external(root, case):
    return protection.examine_model_request(context(root, "fall"), ALL,
                                            protection.originals_subject([case["law"].sha256]), EXTERNAL, env={})


def test_the_reasons_that_bar_passing_on_are_the_owners_four():
    assert BARRING == ["legal_requirement", "permission_revoked", "source_withdrawn", "terms_changed"]
    assert KEEPING == ["editorial_withdrawal", "other", "privacy"]


@pytest.mark.parametrize("target", ["evidence", "claim"])
@pytest.mark.parametrize("reason", BARRING)
def test_a_barring_block_keeps_the_document_out_of_a_case_package(root, case, tmp_path, reason, target):
    _block(root, case, reason, target=target)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") != 0
    assert not out.exists() or not any(out.rglob("*.html"))


@pytest.mark.parametrize("reason", KEEPING)
def test_a_block_for_another_reason_keeps_its_scope_and_the_package_goes(root, case, tmp_path, reason):
    _block(root, case, reason)
    out = tmp_path / "paket"
    assert package(root, out, "--no-pdf") == 0
    assert any(out.rglob("*.html"))


def test_a_package_goes_without_any_block(root, case, tmp_path):
    assert package(root, tmp_path / "paket", "--no-pdf") == 0


@pytest.mark.parametrize("reason", BARRING)
def test_a_barring_block_refuses_a_copy_for_third_parties(root, case, tmp_path, reason):
    _block(root, case, reason)
    code, out = _copy(root, case, tmp_path)
    assert code != 0 and not out.exists()


@pytest.mark.parametrize("reason", KEEPING)
def test_a_copy_for_third_parties_goes_under_a_block_for_another_reason(root, case, tmp_path, reason):
    _block(root, case, reason)
    code, out = _copy(root, case, tmp_path)
    assert code == 0 and out.exists()


@pytest.mark.parametrize("reason", BARRING)
def test_a_barring_block_refuses_a_request_to_an_external_model(root, case, reason):
    _block(root, case, reason)
    with pytest.raises(StoreError) as refused:
        _external(root, case)
    assert reason in str(refused.value) and "as a whole may not be passed on" in str(refused.value)
    assert QUOTE not in str(refused.value)


@pytest.mark.parametrize("reason", KEEPING)
def test_an_external_model_request_is_not_refused_for_another_reason(root, case, reason):
    _block(root, case, reason)
    _external(root, case)


def test_a_deleted_barring_block_still_bars(root, case, tmp_path):
    _block(root, case, "legal_requirement", delete=True)
    assert package(root, tmp_path / "paket", "--no-pdf") != 0


def test_a_barring_block_in_the_public_area_bars_the_workspace(root, case, tmp_path):
    _block(root, case, "terms_changed", workspace=None)
    assert package(root, tmp_path / "paket", "--no-pdf") != 0
    with pytest.raises(StoreError):
        _external(root, case)


def test_a_barring_block_on_another_document_bars_nothing_here(root, case, tmp_path):
    k = KnowledgeStore(context(root, "fall"), ALL)
    made = k.add_claim_with_quote("Eigene Aussage über die Stellungnahme.", kind="quellenaussage",
                                  rendering="sinngemaess", actor="jutta", sha256=case["letter"].sha256,
                                  quote=SHARED[:80])
    k.block("claim", made["claim"], reason="legal_requirement", actor="jutta")
    assert blocks.passing_on_barred(context(root, "fall"), [case["law"].sha256]) == {}
    assert blocks.passing_on_barred(context(root, "fall"), [case["letter"].sha256]) == {
        case["letter"].sha256: "legal_requirement"}


def test_an_internal_working_copy_is_not_passing_on(root, case, tmp_path):
    _block(root, case, "legal_requirement")
    out = tmp_path / "eigen.txt"
    try:
        code = acquisition_cli.main(["originals", "export", case["law"].retrieval_id, "--output", str(out),
                                   "--store", str(root), "--workspace", "fall", "--actor", "jutta"])
    except SystemExit as stop:
        code = stop.code
    assert code == 0 and out.exists()


# --- damaged block data, the trusted endpoint ---------------------------------------------------------

def _database(root, workspace="fall"):
    import sqlite3
    return sqlite3.connect(context(root, workspace).directory / blocks.KNOWLEDGE_DATABASE)


def test_a_block_that_names_evidence_not_there_refuses(root, case):
    _block(root, case, "privacy")
    with _database(root) as db:
        db.execute("INSERT INTO blocks (target_kind, target_id, reason, mode, actor, at) "
                   "SELECT 'evidence', 9999, 'legal_requirement', mode, actor, at FROM blocks LIMIT 1")
    with pytest.raises(StoreError) as refused:
        blocks.passing_on_barred(context(root, "fall"), [case["law"].sha256])
    assert refused.value.code == "store_unavailable"
    with pytest.raises(StoreError):
        _external(root, case)


def test_block_data_without_its_index_refuses(root, case, tmp_path):
    _block(root, case, "privacy")
    with _database(root) as db:
        db.execute("DROP INDEX blocks_target")
    with pytest.raises(StoreError):
        blocks.passing_on_barred(context(root, "fall"), [case["law"].sha256])
    assert package(root, tmp_path / "paket", "--no-pdf") != 0


def test_a_barring_block_refuses_a_request_to_an_administratively_trusted_endpoint(root, case):
    _block(root, case, "source_withdrawn")
    with pytest.raises(StoreError) as refused:
        protection.examine_model_request(context(root, "fall"), ALL,
                                         protection.originals_subject([case["law"].sha256]), EXTERNAL,
                                         env={protection.TRUSTED_ENDPOINTS: EXTERNAL.base_url})
    assert "source_withdrawn" in str(refused.value)


@pytest.mark.parametrize("fault", ["the index lacks the block", "the table reads as empty"])
def test_a_barring_block_behind_a_silent_fault_is_never_answered_free(root, case, tmp_path, fault):
    """The index reading and the table reading are compared; a fault SQLite does not report refuses."""
    import k3a_silent_faults as faults
    _block(root, case, "legal_requirement")
    path = context(root, "fall").directory / blocks.KNOWLEDGE_DATABASE
    if fault == "the index lacks the block":
        faults.lacking(path, "blocks_target", "blocks", "target_kind, target_id", "target_kind = 'evidence'")
    else:
        faults.emptied(path, "blocks", faults.TABLE_LEAF)
    with pytest.raises(StoreError) as refused:
        blocks.passing_on_barred(context(root, "fall"), [case["law"].sha256])
    assert refused.value.code == "store_unavailable"
    assert package(root, tmp_path / "paket", "--no-pdf") != 0

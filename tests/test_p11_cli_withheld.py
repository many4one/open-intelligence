"""Paket 11 (#207), correction 1: the command line still says ``warnings withheld`` for a run whose original was
blocked while it ran.

Since decision 8 (19.12.2026) a run of an original that is already blocked is refused before it starts, so the
changed test ``test_k3a_blocked_warnings::test_a_failed_run_shows_no_warning_of_a_blocked_original`` shows the
refusal. A block set during the extraction (no deletion: the deletion identity stays) does not stop that one run;
its failure must still be printed without the warning's text and with the fixed note, as text and as JSON. The
warning of an original that may be shown is still printed. Synthetic data only, no network.
"""

from __future__ import annotations

import pytest

from open_intelligence.documents import cli as documents_cli, service

from test_documents import root, run  # noqa: F401
from test_k3a_blocked_warnings import HARMLESS, SECRET, block, failing, two  # noqa: F401


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_run_that_fails_after_a_block_set_meanwhile_withholds_its_warning(root, two, capsys, monkeypatch,  # noqa: F811
                                                                          as_json):
    blocked, shown = two
    real, done = service.extract, []

    def extracting(*args, **kwargs):
        if not done:
            done.append(1)
            block(root, blocked, delete=False)
        return real(*args, **kwargs)
    monkeypatch.setattr(service, "extract", extracting)
    monkeypatch.setattr(documents_cli, "DOCLING", failing(SECRET))
    code, out = run(root, "process", blocked.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    assert done, "the block was not set during the run"
    assert code == 4 and "FAILED" in out.upper()
    assert SECRET not in out, "the message of a failed run shows a warning of an original blocked meanwhile"
    assert service.WARNINGS_WITHHELD in out
    monkeypatch.setattr(documents_cli, "DOCLING", failing(HARMLESS))
    code, out = run(root, "process", shown.retrieval_id, *(["--json"] if as_json else []), workspace="alpha",
                    capsys=capsys)
    assert code == 4 and HARMLESS in out, "the reason of a failed run of an original that may be shown is gone"

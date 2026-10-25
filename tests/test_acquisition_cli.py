from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from open_intelligence.acquisition import cli, gleif, sec

ROOT = Path(__file__).resolve().parents[1]
GLEIF = "https://api.gleif.org/api/v1"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK0000123456.json"
LEI = "2549009GCAXB65G4OZ82"
DOC_10K = "https://www.sec.gov/Archives/edgar/data/123456/000012345626000008/ex-10k.htm"
DOC_8K = "https://www.sec.gov/Archives/edgar/data/123456/000012345626000010/ex8k.htm"


@pytest.fixture
def run(monkeypatch, tmp_path, fake_transport, capsys):
    monkeypatch.setattr(cli, "TRANSPORT", fake_transport)
    monkeypatch.setenv("OI_SEC_USER_AGENT", "Open Intelligence Test ops@example.org")
    store = tmp_path / "store"

    def invoke(*argv, actor=True):
        args = list(argv) + (["--actor", "cli-test", "--store", str(store)] if actor else [])
        code = cli.main(args)
        out = capsys.readouterr()
        return code, out.out, out.err

    invoke.store, invoke.transport = store, fake_transport
    return invoke


def sec_routes(transport, helpers, *, eightk=None):
    payload = helpers["submissions_payload"]("123456", "EXAMPLE CORP", [
        {"accessionNumber": "0000123456-26-000010", "filingDate": "2026-10-01", "form": "8-K",
         "primaryDocument": "ex8k.htm"},
        {"accessionNumber": "0000123456-26-000008", "filingDate": "2026-03-01", "form": "10-K",
         "primaryDocument": "ex-10k.htm"}])
    transport.add(SUBMISSIONS, helpers["json_response"](payload, content_type="application/json"))
    transport.add(DOC_10K, helpers["FakeResponse"](200, b"<html>annual report</html>", {"Content-Type": "text/html"}))
    transport.add(DOC_8K, eightk or helpers["FakeResponse"](200, b"<html>current report</html>"))


def test_research_gleif_shows_all_candidates_and_downloads_nothing(run, acquisition_helpers):
    record, response = acquisition_helpers["gleif_record"], acquisition_helpers["json_response"]
    run.transport.add(f"{GLEIF}/lei-records?filter%5Bentity.legalName%5D=Example&page%5Bsize%5D=50&page%5Bnumber%5D=1",
                      response({"meta": {"pagination": {"lastPage": 1, "total": 2}},
                                "data": [record(LEI, "EXAMPLE AG"), record("984500967FB0F9003A22", "EXAMPLE SA")]}))
    code, out, _ = run("research", "Example", "--source", "gleif")
    assert code == cli.OK
    assert "2 candidates found (several possible companies; choose one)" in out
    assert "EXAMPLE AG  LEI 2549009GCAXB65G4OZ82" in out and "EXAMPLE SA" in out
    assert "Nothing downloaded yet" in out and not run.store.exists()


def test_research_reports_no_match_and_unavailable_provider_distinctly(run, acquisition_helpers):
    response, R = acquisition_helpers["json_response"], acquisition_helpers["FakeResponse"]
    for key in ("filter%5Bentity.legalName%5D", "filter%5Bfulltext%5D"):
        run.transport.add(f"{GLEIF}/lei-records?{key}=Zzz&page%5Bsize%5D=50&page%5Bnumber%5D=1",
                          response({"data": []}))
    code, out, _ = run("research", "Zzz", "--source", "gleif")
    assert code == cli.NOTHING and "GLEIF: no company found" in out
    run.transport.add(sec.CIK_LOOKUP_URL, R(503, b""))
    code, out, _ = run("research", "Zzz", "--source", "sec")
    assert code == cli.FAILED and "provider temporarily unavailable" in out


def test_research_sec_caches_official_name_list_in_the_store(run, acquisition_helpers):
    lookup = b"EXAMPLE CORP:0000123456:\nEXAMPLE CORP HOLDINGS:0000654321:\n"
    run.transport.add(sec.CIK_LOOKUP_URL, acquisition_helpers["FakeResponse"](200, lookup))
    code, out, _ = run("research", "example corp", "--source", "sec")
    assert code == cli.OK and "2 candidates found" in out and "CIK 0000123456" in out
    code, out, _ = run("research", "example corp holdings", "--source", "sec", "--json")
    result = json.loads(out)["results"][0]
    assert result["status"] == "single_candidate" and result["candidates"][0]["identifier"] == "0000654321"
    assert run.transport.urls().count(sec.CIK_LOOKUP_URL) == 1  # second search used the verified stored copy
    assert "stored copy" in result["notes"][0]


def test_research_by_cik_lists_filings_without_downloading_them(run, acquisition_helpers):
    sec_routes(run.transport, acquisition_helpers)
    code, out, _ = run("research", "--cik", "123456", "--form", "10-K")
    assert code == cli.OK and "EXAMPLE CORP  CIK 0000123456" in out
    assert "10-K" in out and "ex-10k.htm" in out and "ex8k.htm" not in out
    assert run.transport.urls() == [SUBMISSIONS]


def test_acquire_sec_commits_documents_and_reports_duplicates(run, acquisition_helpers):
    sec_routes(run.transport, acquisition_helpers)
    code, out, _ = run("acquire", "sec", "123456", "--max-filings", "2")
    assert code == cli.OK and out.count("STORED: ") == 3 and "Result: SUCCESS - 3 original(s) committed" in out
    expected = sha256(b"<html>annual report</html>").hexdigest()
    assert f"sha256 {expected}" in out
    code, out, _ = run("acquire", "sec", "123456", "--form", "10-K", "--max-filings", "1", "--json")
    report = json.loads(out)
    assert code == cli.OK and {i["status"] for i in report["items"]} == {"already_stored"}
    assert report["items"][1]["record_id"] == "0000123456-26-000008/ex-10k.htm"


def test_partial_failure_keeps_successful_downloads(run, acquisition_helpers):
    sec_routes(run.transport, acquisition_helpers, eightk=acquisition_helpers["FakeResponse"](404, b""))
    code, out, _ = run("acquire", "sec", "123456")
    assert code == cli.PARTIAL
    assert "NOT STORED: 8-K 2026-10-01" in out and "not found at the provider" in out
    assert "Result: PARTIAL - 2 original(s) committed" in out and "1 failed" in out
    code, out, _ = run("originals", "list")
    assert code == cli.OK and "ex-10k.htm" in out and "ex8k.htm" not in out


def test_no_matching_filings_is_not_success(run, acquisition_helpers):
    sec_routes(run.transport, acquisition_helpers)
    code, out, _ = run("acquire", "sec", "123456", "--form", "S-1")
    assert code == cli.NOTHING and "Company found, but no filings match form(s) S-1" in out


def test_blocked_or_rate_limited_sec_is_explained(run, acquisition_helpers):
    run.transport.add(SUBMISSIONS, acquisition_helpers["FakeResponse"](403, b""))
    code, out, _ = run("acquire", "sec", "123456")
    assert code == cli.FAILED and "request refused by the provider" in out and "Result: FAILED - 0" in out
    run.transport.routes[SUBMISSIONS] = [acquisition_helpers["FakeResponse"](429, b"", {"Retry-After": "1"})]
    code, out, _ = run("acquire", "sec", "123456")
    assert code == cli.FAILED and "rate-limited" in out


def test_missing_user_agent_stops_before_any_request(run, monkeypatch):
    monkeypatch.delenv("OI_SEC_USER_AGENT")
    code, _, err = run("acquire", "sec", "123456")
    assert code == cli.USAGE and "User-Agent" in err and run.transport.calls == []


def test_unknown_identifier_is_no_match(run, acquisition_helpers):
    run.transport.add(f"{GLEIF}/lei-records/{LEI}", acquisition_helpers["FakeResponse"](404, b""))
    code, out, _ = run("acquire", "gleif", LEI)
    assert code == cli.FAILED and f"no company with LEI {LEI}" in out
    code, _, err = run("acquire", "gleif", "123")
    assert code == cli.USAGE and "not a valid LEI" in err


def test_acquire_gleif_stores_record_and_exceptions(run, acquisition_helpers):
    root, R = acquisition_helpers["gleif_fixtures"], acquisition_helpers["FakeResponse"]
    run.transport.add(f"{GLEIF}/lei-records/{LEI}", R(200, (root / "verified-acquisition/G1.body").read_bytes()))
    for level in ("direct", "ultimate"):
        run.transport.add(f"{GLEIF}/lei-records/{LEI}/{level}-parent-reporting-exception",
                          R(200, (root / f"gleif-parent-exceptions/success/G1-{level}.body").read_bytes()))
    code, out, _ = run("acquire", "gleif", LEI)
    assert code == cli.OK and out.count("STORED: ") == 3
    assert "parent (direct): no direct parent reported; exception category" in out


def stored_ids(run):
    code, out, _ = run("originals", "list", "--json")
    return [r["retrieval_id"] for r in json.loads(out)]


def test_export_verify_tamper_and_delete(run, acquisition_helpers, tmp_path):
    sec_routes(run.transport, acquisition_helpers)
    run("acquire", "sec", "123456", "--form", "10-K", "--max-filings", "1")
    submissions_id, document_id = stored_ids(run)
    code, out, _ = run("originals", "show", document_id[:8])
    shown = json.loads(out)
    assert shown["metadata"]["accession_number"] == "0000123456-26-000008"
    assert shown["restrictions"]["purpose"] == "open-source-research" and "terms" in shown["metadata"]
    target = tmp_path / "export.htm"
    code, out, _ = run("originals", "export", document_id, "--output", str(target))
    assert code == cli.OK and target.read_bytes() == b"<html>annual report</html>" and "verified" in out
    code, _, err = run("originals", "export", document_id, "--output", str(target))
    assert code == cli.USAGE and "already exists" in err
    code, out, _ = run("originals", "verify")
    assert code == cli.OK and "2 ok, 0 failed" in out
    path = run.store / "objects" / shown["sha256"][:2] / shown["sha256"][2:4] / shown["sha256"]
    path.write_bytes(b"<html>forged</html>")
    code, out, _ = run("originals", "verify")
    assert code == cli.INTEGRITY and "FAIL" in out and "integrity_failed" in out
    code, _, err = run("originals", "export", document_id, "--output", str(tmp_path / "x"))
    assert code == cli.INTEGRITY and not (tmp_path / "x").exists()
    code, _, err = run("originals", "delete", document_id)
    assert code == cli.USAGE and "--confirm" in err
    code, out, _ = run("originals", "delete", document_id, "--confirm")
    assert code == cli.OK and "stored bytes removed" in out and stored_ids(run) == [submissions_id]


def test_operator_identity_is_required(run):
    with pytest.raises(SystemExit) as stop:
        run("originals", "list", actor=False)
    assert stop.value.code == 2
    code, _, err = cli.main(["originals", "list", "--actor", "  "]), None, None
    assert code == cli.USAGE


def test_installed_entry_point_reads_back_after_restart(run, acquisition_helpers, tmp_path):
    sec_routes(run.transport, acquisition_helpers)
    run("acquire", "sec", "123456", "--form", "10-K", "--max-filings", "1")
    document_id = stored_ids(run)[1]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "src"), os.environ.get("PYTHONPATH", "")]))
    env.pop("OI_SEC_USER_AGENT", None)
    base = [sys.executable, "-m", "open_intelligence", "originals"]
    common = ["--actor", "restart-check", "--store", str(run.store)]
    verify = subprocess.run(base + ["verify"] + common, capture_output=True, text=True, env=env)
    assert verify.returncode == 0 and "2 ok, 0 failed" in verify.stdout
    target = tmp_path / "after-restart.htm"
    export = subprocess.run(base + ["export", document_id, "--output", str(target)] + common,
                            capture_output=True, text=True, env=env)
    assert export.returncode == 0 and target.read_bytes() == b"<html>annual report</html>"

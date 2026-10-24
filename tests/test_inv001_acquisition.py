"""Synthetic transport/format cases; never evidence of official reachability."""

import importlib.util
import base64
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest


spec = importlib.util.spec_from_file_location(
    "inv001_acquisition", Path(__file__).resolve().parents[1] / "scripts/inv001_acquisition.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def fake_curl(monkeypatch, body, *, status=200, code=0, content_type="application/xml",
              connect=200, content_encoding=None, timeout=False):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        assert kwargs == {"capture_output": True, "timeout": 25}
        assert command[:2] == ["curl", "--disable"]
        assert "--insecure" not in command and "--location" not in command
        assert command[command.index("--proto") + 1] == "=https"
        if body is not None:
            Path(command[command.index("--output") + 1]).write_bytes(body)
        headers = (f"HTTP/1.1 {connect} Connection\r\nProxy-Authorization: hidden\r\n\r\n"
                   f"HTTP/2 {status}\r\nContent-Type: {content_type}\r\nSet-Cookie: hidden\r\n")
        if content_encoding:
            headers += "Content-Encoding: " + content_encoding + "\r\n"
        Path(command[command.index("--dump-header") + 1]).write_bytes((headers + "\r\n").encode())
        if timeout:
            raise subprocess.TimeoutExpired(command, 25)
        metrics = {"http_code": status, "http_connect": connect,
                   "url_effective": command[-1]}
        return SimpleNamespace(returncode=code, stdout=json.dumps(metrics).encode(),
                               stderr=b"secret identity or proxy credentials must not escape")

    monkeypatch.setattr(probe.subprocess, "run", run)
    return calls


def test_missing_sec_identity_never_requests(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        pytest.fail("SEC request without truthful configured identity")
    monkeypatch.setattr(probe.subprocess, "run", forbidden)
    result = probe.acquire(probe.SOURCES[0], tmp_path, "", "curl 8.14.1")
    assert result["outcome"] == "BLOCKED"
    for key in ("http_status", "final_url", "response_headers", "byte_length", "sha256"):
        assert result[key] is None


@pytest.mark.parametrize("value", ["", "app no-contact", "app a@example.com", "app x@y.org\r\nInjected: 1"])
def test_bad_identity(value):
    assert not probe.contact_configured(value)


def test_original_bytes_and_safe_metadata(monkeypatch, tmp_path):
    body = b'<?xml version="1.0" encoding="UTF-8"?>\r\n<doc>synthetic &amp; fixture</doc>\r\n'
    fake_curl(monkeypatch, body)
    result = probe.acquire(probe.SOURCES[0], tmp_path, "SyntheticTest operator@unit.invalid", "curl 8.14.1")
    assert result["outcome"] == "SUCCESS"
    assert (tmp_path / result["body_path"]).read_bytes() == body
    assert result["sha256"] == probe.digest(body)
    assert result["byte_length"] == len(body)
    assert result["body_complete"] is True
    assert result["character_encoding"] is None  # No HTTP charset was observed.
    assert result["validation"]["F1_F2_F3_locations"] is None
    assert result["validation"]["sec_schema_validation"] == "unavailable"
    assert "hidden" not in json.dumps(result)
    assert "operator@" not in json.dumps(result)
    assert result["response_headers"] == {"content-type": "application/xml"}


@pytest.mark.parametrize("status,code,connect,reason", [
    (0, 56, 403, "proxy_connect_denied"), (403, 0, 200, "http_error"),
    (429, 0, 200, "http_error"), (302, 0, 200, "redirect_not_followed"),
    (0, 60, 200, "tls_verification_failed"), (200, 63, 200, "download_size_limit"),
    (200, 28, 200, "timeout"),
])
def test_failures_are_not_original_success(monkeypatch, tmp_path, status, code, connect, reason):
    fake_curl(monkeypatch, b"partial or error", status=status, code=code, connect=connect)
    result = probe.acquire(probe.SOURCES[1], tmp_path, "", "curl 8.14.1")
    assert result["outcome"] == "FAILED"
    assert result["failure_category"] == reason
    assert result["body_path"].startswith("failed/")
    if not status:
        assert result["http_status"] is None and result["final_url"] is None
        assert result["response_headers"] is None
    assert "secret identity" not in json.dumps(result)


def test_process_timeout_retains_partial(monkeypatch, tmp_path):
    fake_curl(monkeypatch, b"partial", timeout=True)
    result = probe.acquire(probe.SOURCES[1], tmp_path, "", "curl 8.14.1")
    assert result["failure_category"] == "process_timeout"
    assert result["body_complete"] is False
    assert (tmp_path / result["body_path"]).read_bytes() == b"partial"


@pytest.mark.parametrize("body", [b"<broken>", b'<!DOCTYPE x [<!ENTITY x SYSTEM "file:///etc/passwd">]><x>&x;</x>',
                                   b'<!DOCTYPE x SYSTEM "https://unit.invalid/remote"><x/>',
                                   b"<x>\xff</x>", b"<x>" * 300 + b"</x>" * 300])
def test_unsafe_or_unsupported_xml_is_unverified(body):
    assert probe.validate_body(probe.SOURCES[0], body)["outcome"] == "UNVERIFIED"


@pytest.mark.parametrize("media,encoding", [("text/html", None), ("application/xml", "gzip")])
def test_200_wrong_representation_is_unverified(monkeypatch, tmp_path, media, encoding):
    fake_curl(monkeypatch, b"<html/>", content_type=media, content_encoding=encoding)
    result = probe.acquire(probe.SOURCES[0], tmp_path, "Test operator@unit.invalid", "curl 8.14.1")
    assert result["outcome"] == "UNVERIFIED"
    assert result["body_path"].startswith("unverified/")


def gleif_body(lei):
    return json.dumps({"data": {"id": lei, "attributes": {"lei": lei,
        "entity": {"legalName": {"name": "SYNTHETIC UNIT FIXTURE"}, "jurisdiction": "ZZ"},
        "registration": {"status": "SYNTHETIC"}}, "relationships": {
        "direct-parent": {"links": {"related": "https://unit.invalid/do-not-follow"}},
        "direct-parent-reporting-exception": {"links": {"related": "https://unit.invalid/exception"}}}}}).encode()


def test_gleif_fields_do_not_verify_relationships(monkeypatch, tmp_path):
    body = gleif_body(probe.SOURCES[1][2])
    calls = fake_curl(monkeypatch, body, content_type="application/vnd.api+json")
    result = probe.acquire(probe.SOURCES[1], tmp_path, "", "curl 8.14.1")
    assert result["outcome"] == "SUCCESS" and len(calls) == 1
    check = result["validation"]
    assert check["lei_matches_request"] is True
    assert check["identity_match_to_sec"] is None
    assert check["relationships_verified"] is False
    assert len(check["parent_or_exception_links"]) == 2
    assert (tmp_path / result["body_path"]).read_bytes() == body


@pytest.mark.parametrize("body", [b"not json", b'{"data": NaN}', b'{"data": null, "data": {}}',
                                   b"[]", b'{"data":null}', gleif_body("WRONG")])
def test_json_and_lei_failures(body):
    assert probe.validate_body(probe.SOURCES[1], body)["outcome"] == "UNVERIFIED"


def test_main_checkpoints_partial_and_reports_blocked(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)
    monkeypatch.setattr(probe.subprocess, "check_output", lambda *a, **k: "curl 8.14.1 test\n")
    fake_curl(monkeypatch, gleif_body(probe.SOURCES[1][2]), content_type="application/json")
    assert probe.main() == 2
    manifest = json.loads(Path("work/inv001-acquisition/manifest.json").read_text())
    assert [a["outcome"] for a in manifest["attempts"]] == ["BLOCKED", "SUCCESS", "UNVERIFIED"]
    assert manifest["success_rate"] == 1 / 3
    assert manifest["outcome"] == "BLOCKED"
    assert manifest["github_billable_minutes"] is None
    assert "BLOCKED: 1/3" in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        probe.main()


@pytest.mark.parametrize("body", [b"not json", b'{"data":NaN}',
    b'{"data":{},"data":{}}', b'{"data":null}', b'{"data":{},"errors":[]}'])
def test_exception_json_errors_are_not_semantic_success(body):
    assert probe.validate_body(probe.PARENT_EXCEPTIONS[0], body)["outcome"] == "UNVERIFIED"


def test_parent_profile_only_fixed_requests_and_exact_handoff(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "MUST_NOT_BE_USED_OR_EMITTED")
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)
    monkeypatch.setattr(probe.subprocess, "check_output", lambda *a, **k: "curl 8.14.1 test\n")
    body = b'{"data":[]}\r\n'
    calls = fake_curl(monkeypatch, body, content_type="application/json")
    assert probe.main(parent_exceptions=True) == 0
    assert len(calls) == 4
    assert [c[-1] for c in calls] == [s[1] for s in probe.PARENT_EXCEPTIONS]
    for command in calls:
        assert "SEC_USER_AGENT" not in " ".join(command) and "MUST_NOT" not in " ".join(command)
    output = Path("work/inv001-acquisition")
    manifest = json.loads((output / "manifest.json").read_bytes())
    assert manifest["intended_acquisitions"] == 4 and manifest["success_rate"] == 1
    assert all(a["validation"]["exception_semantics"] == "pending_offline_review" for a in manifest["attempts"])
    log = capsys.readouterr().out
    assert "MUST_NOT" not in log and "hidden" not in log and "secret identity" not in log
    chunks = {}
    for line in log.splitlines():
        if line.startswith("INV001_HANDOFF "):
            item = json.loads(line.split(" ", 1)[1])
            chunks.setdefault(item["path"], []).append(item)
    assert len(chunks) == 5
    for path, records in chunks.items():
        assert len(records) == records[0]["chunks"]
        decoded = base64.b64decode("".join(x["base64"] for x in sorted(records, key=lambda x: x["index"])), validate=True)
        assert decoded == (output / path).read_bytes()
        assert len(decoded) == records[0]["byte_length"] and probe.digest(decoded) == records[0]["sha256"]
    manifest["attempts"][0]["body_path"] = "../forbidden"
    with pytest.raises(ValueError, match="Unexpected handoff path"):
        probe.emit_parent_handoff(output, manifest)


def test_parent_profile_preserves_all_http_failures(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(probe.time, "sleep", lambda _: None)
    monkeypatch.setattr(probe.subprocess, "check_output", lambda *a, **k: "curl 8.14.1 test\n")
    calls = fake_curl(monkeypatch, b'{"errors":[{"status":"404"}]}', status=404, content_type="application/json")
    assert probe.main(parent_exceptions=True) == 1
    manifest = json.loads(Path("work/inv001-acquisition/manifest.json").read_bytes())
    assert len(calls) == 4 and manifest["successful_acquisitions"] == 0
    assert all(a["http_status"] == 404 and a["body_path"].startswith("failed/") for a in manifest["attempts"])

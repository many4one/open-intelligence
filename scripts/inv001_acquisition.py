"""Fixed-endpoint research probe; no application ingestion or Claim admission.

Run from the checkout with `uv run --locked python scripts/inv001_acquisition.py`.
SEC_USER_AGENT must be supplied by the operator; it is never written to output.
"""

from datetime import datetime, timezone
from email.message import Message
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import time

from lxml import etree

from open_intelligence.core.foundation import digest


SOURCES = (
    ("SEC", "https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml", None),
    ("G1", "https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82", "2549009GCAXB65G4OZ82"),
    ("G2", "https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22", "984500967FB0F9003A22"),
)
MAX_BYTES = 65536
HEADERS = {"content-type", "content-encoding", "content-length", "date", "etag",
           "last-modified", "retry-after"}
TOOL = "inv001-acquisition/1"


def now():
    return datetime.now(timezone.utc).isoformat()


def contact_configured(value):
    """Syntax guard only; the operator is responsible for truthful identity."""
    return (bool(value) and len(value) <= 256 and value.isascii()
            and not any(ord(c) < 32 or ord(c) == 127 for c in value)
            and bool(re.fullmatch(r"\S.+\s+.*[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}.*", value))
            and not re.search(r"@(example\.(com|org|net)|localhost)\b", value, re.I))


def validate_body(source, body):
    """Small format/field observations using installed lxml and stdlib JSON.

    No SEC schema, F1–F3 extractor, identity bridge or GLEIF engine is added.
    """
    if source[0] == "SEC":
        result = {"xml_well_formed": None, "sec_schema_validation": "unavailable",
                  "F1_F2_F3_locations": None,
                  "missing_capability": "No supported SEC field/byte-location profile; manual review required"}
        # Restrict this experiment to bounded UTF-8 XML, as with existing XML work.
        try:
            body.decode("utf-8-sig")
        except UnicodeError:
            return result | {"outcome": "UNVERIFIED", "reason": "unsupported_xml_encoding"}
        try:
            if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
                return result | {"outcome": "UNVERIFIED", "reason": "dtd_or_entity_forbidden"}
            parser = etree.XMLParser(resolve_entities=False, load_dtd=False,
                                     no_network=True, huge_tree=False,
                                     attribute_defaults=False, collect_ids=False)
            tree = etree.fromstring(body, parser)
            if tree.getroottree().docinfo.encoding.upper() not in {"UTF-8", "UTF8"}:
                return result | {"outcome": "UNVERIFIED", "reason": "unsupported_xml_encoding"}
        except etree.LxmlError:
            return result | {"outcome": "UNVERIFIED",
                             "reason": "malformed_or_unsupported_xml"}
        return result | {"outcome": "CHECKED", "xml_well_formed": True}
    try:
        record = json.loads(body, object_pairs_hook=unique_keys,
                            parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError):
        return {"outcome": "UNVERIFIED", "reason": "invalid_json"}
    data = record.get("data") if isinstance(record, dict) else None
    attrs = data.get("attributes") if isinstance(data, dict) else None
    if (not isinstance(attrs, dict) or data.get("id") != source[2]
            or attrs.get("lei") != source[2]):
        return {"outcome": "UNVERIFIED", "json_valid": True,
                "reason": "unexpected_record_or_lei_mismatch"}
    entity, registration = attrs.get("entity"), attrs.get("registration")
    if not isinstance(entity, dict) or not isinstance(registration, dict):
        return {"outcome": "UNVERIFIED", "json_valid": True,
                "reason": "unexpected_entity_or_registration_shape"}
    relationships = data.get("relationships", {})
    return {"outcome": "CHECKED", "json_valid": True, "returned_lei": attrs["lei"],
            "lei_matches_request": True,
            "entity_fields": {k: entity.get(k) for k in (
                "legalName", "otherNames", "jurisdiction", "registeredAt",
                "registeredAs", "creationDate", "status")},
            "registration_fields": {k: registration.get(k) for k in (
                "initialRegistrationDate", "lastUpdateDate", "nextRenewalDate",
                "status", "managingLou", "corroborationLevel")},
            "parent_or_exception_links": {
                k: v.get("links") if isinstance(v, dict) else None
                for k, v in relationships.items()
                if "parent" in k.lower() or "exception" in k.lower()
            } if isinstance(relationships, dict) else None,
            "identity_match_to_sec": None, "relationships_verified": False,
            "missing_capability": "No supported GLEIF JSON analysis/identity profile; links not followed"}


def reject_constant(value):
    raise ValueError("Non-JSON numeric constant")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Ambiguous duplicate JSON key")
        result[key] = value
    return result


def acquire(source, output, sec_identity, curl_version):
    start = time.monotonic()
    item = dict(source_id=source[0], requested_url=source[1], started_at=now(),
                completed_at=None, duration_seconds=None, http_status=None,
                final_url=None, response_headers=None, content_type=None,
                character_encoding=None, content_encoding=None, byte_length=None,
                sha256=None, body_path=None, body_complete=None,
                outcome="BLOCKED", failure_category=None, validation=None,
                curl_exit_code=None, proxy_connect_status=None, tool=TOOL)
    if not curl_version:
        item["failure_category"] = "curl_8_4_or_newer_required"
    elif source[0] == "SEC" and not contact_configured(sec_identity):
        item["failure_category"] = "sec_contact_identity_missing_or_invalid"
    else:
        with tempfile.TemporaryDirectory(dir=output) as scratch:
            scratch = Path(scratch)
            body_path, headers_path = scratch / "body", scratch / "headers"
            agent = sec_identity if source[0] == "SEC" else "OpenIntelligenceAcquisition/1 (https://github.com/many4one/open-intelligence)"
            # No shell, redirects, retries, compression decoding, cookies or auth.
            # curl >=8.4 enforces max-filesize also without Content-Length.
            command = ["curl", "--disable", "--silent", "--show-error",
                       "--proto", "=https", "--connect-timeout", "10",
                       "--max-time", "20", "--max-filesize", str(MAX_BYTES),
                       "--user-agent", agent, "--header", "Accept-Encoding: identity",
                       "--header", "Accept: application/xml" if source[0] == "SEC"
                       else "Accept: application/vnd.api+json",
                       "--output", str(body_path), "--dump-header", str(headers_path),
                       "--write-out", "%{json}", source[1]]
            metrics = {}
            try:
                proc = subprocess.run(command, capture_output=True, timeout=25)
                item["curl_exit_code"] = proc.returncode
                # stderr may contain proxy credentials/identity: never persist it.
                metrics = json.loads(proc.stdout)
            except subprocess.TimeoutExpired:
                item["failure_category"] = "process_timeout"
            except (ValueError, OSError):
                item["failure_category"] = "transport_metadata_unavailable"
            status = metrics.get("http_code") or metrics.get("response_code")
            item["http_status"] = status if status else None
            item["proxy_connect_status"] = metrics.get("http_connect") or None
            if status:
                item["final_url"] = metrics.get("url_effective") or None
                # Only allowlisted final-origin headers; never CONNECT headers.
                blocks = headers_path.read_bytes().split(b"\r\n\r\n") if headers_path.exists() else []
                blocks = [b for b in blocks if b.startswith(b"HTTP/")]
                headers = {}
                for line in blocks[-1].decode("latin-1").splitlines()[1:] if blocks else []:
                    key, sep, value = line.partition(":")
                    if sep and key.lower() in HEADERS:
                        headers[key.lower()] = value.strip()[:1024]
                item["response_headers"] = headers or None
                item["content_type"] = headers.get("content-type")
                item["content_encoding"] = headers.get("content-encoding")
                msg = Message()
                if item["content_type"]:
                    msg["Content-Type"] = item["content_type"]
                    item["character_encoding"] = msg.get_content_charset()
            item["outcome"] = "FAILED"
            if not item["failure_category"]:
                code = item["curl_exit_code"]
                item["failure_category"] = (
                    "proxy_connect_denied" if item["proxy_connect_status"] in {403, 407} else
                    "download_size_limit" if code == 63 else
                    "timeout" if code == 28 else
                    "tls_verification_failed" if code in {51, 60} else
                    "network_or_transport_error" if code else
                    "redirect_not_followed" if status and 300 <= status < 400 else
                    "http_error" if status != 200 else None)
            if body_path.exists():
                body = body_path.read_bytes()
                item.update(byte_length=len(body), sha256=digest(body),
                            body_complete=item["curl_exit_code"] == 0 and bool(status))
                if item["failure_category"] is None:
                    item["outcome"] = "UNVERIFIED"
                    media = (item["content_type"] or "").split(";")[0].strip().lower()
                    expected = {"application/xml", "text/xml"} if source[0] == "SEC" else {
                        "application/json", "application/vnd.api+json"}
                    if item["content_encoding"] not in {None, "identity"} or media not in expected:
                        item["failure_category"] = "unexpected_media_or_content_encoding"
                    else:
                        item["validation"] = validate_body(source, body)
                        if item["validation"]["outcome"] == "CHECKED":
                            item["outcome"] = "SUCCESS"
                        else:
                            item["failure_category"] = item["validation"]["reason"]
                destination = output / item["outcome"].lower() / (source[0] + ".body")
                destination.parent.mkdir(exist_ok=True)
                body_path.replace(destination)
                item["body_path"] = str(destination.relative_to(output))
            elif item["failure_category"] is None:
                item.update(outcome="UNVERIFIED", failure_category="response_body_unavailable")
    item.update(completed_at=now(), duration_seconds=time.monotonic() - start)
    return item


def main():
    start, started = time.monotonic(), now()
    # A fresh directory prevents stale bodies from masquerading as this capture.
    output = Path("work/inv001-acquisition")
    output.mkdir(parents=True, exist_ok=False)
    try:
        version = subprocess.check_output(["curl", "--disable", "--version"], text=True).splitlines()[0]
        numbers = re.match(r"curl (\d+)\.(\d+)\.(\d+)", version)
        curl_version = version if numbers and tuple(map(int, numbers.groups())) >= (8, 4, 0) else None
    except (OSError, subprocess.CalledProcessError):
        curl_version = None
    manifest = {"schema_version": 1, "experiment": "INV-001-cloud-acquisition",
                "record_kind": "actual_execution", "started_at": started,
                "runtime": {"tool": TOOL, "python": platform.python_version(),
                            "curl": curl_version, "lxml": etree.LXML_VERSION,
                            "script_sha256": digest(Path(__file__).read_bytes())},
                "github": {key: os.environ.get(key) for key in (
                    "GITHUB_REPOSITORY", "GITHUB_SHA", "GITHUB_RUN_ID",
                    "GITHUB_RUN_ATTEMPT", "RUNNER_OS", "RUNNER_ARCH")},
                "limits": {"max_body_bytes": MAX_BYTES, "connect_seconds": 10,
                           "request_seconds": 20, "process_seconds": 25,
                           "interval_seconds": 2, "retries": 0, "redirects": 0},
                "attempts": [], "github_job_duration_seconds": None,
                "github_billable_minutes": None, "artifact_upload_confirmed": None,
                "limitations": ["HTTPS attribution and hashes do not prove factual truth",
                                "No SEC schema/F1-F3 profile or Core admission",
                                "No cross-source identity or parent relationship verification",
                                "No imported chat-derived research inputs"]}
    for index, source in enumerate(SOURCES):
        if index:
            time.sleep(2)
        manifest["attempts"].append(acquire(source, output, os.environ.get("SEC_USER_AGENT", ""), curl_version))
        item = manifest["attempts"][-1]
        print(f"{item['source_id']}: {item['outcome']} ({item['failure_category'] or 'bounded_checks_passed'})")
        # Checkpoint partial evidence after each independent endpoint.
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    successes = sum(a["outcome"] == "SUCCESS" for a in manifest["attempts"])
    blocked = any(a["outcome"] == "BLOCKED" for a in manifest["attempts"])
    manifest.update(completed_at=now(), duration_seconds=time.monotonic() - start,
                    successful_acquisitions=successes, intended_acquisitions=3,
                    success_rate=successes / 3,
                    outcome="BLOCKED" if blocked else "PASS" if successes == 3 else "FAIL")
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{manifest['outcome']}: {successes}/3 acquisitions; see manifest.json")
    return 0 if manifest["outcome"] == "PASS" else 2 if blocked else 1


if __name__ == "__main__":
    raise SystemExit(main())

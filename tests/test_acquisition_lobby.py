"""Lobbyregister, LDA and FARA connectors with a scripted transport (no network).

LDA and FARA fixtures are real API responses and real CSV excerpts (fixtures/sources/lda,
fixtures/sources/fara); Lobbyregister payloads are synthetic in the shape of the official
OpenAPI schema (no key was available when the fixtures were made).
"""

from hashlib import sha256
import io
import json
from pathlib import Path
import urllib.parse
import zipfile

import pytest

from open_intelligence.acquisition import cli, fara, lda, lobbyregister
from open_intelligence.data.original_store import OriginalStore
from open_intelligence.acquisition.sources import RULES

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures/sources"
LR_KEY = "LRTESTKEY0123456789abcdefghijklmn"
LR = lobbyregister.API
LDA = lda.API
FA = fara.API
FakeResponse = json_response = None


@pytest.fixture(autouse=True)
def _helpers(acquisition_helpers):
    global FakeResponse, json_response
    FakeResponse, json_response = acquisition_helpers["FakeResponse"], acquisition_helpers["json_response"]


@pytest.fixture
def run(monkeypatch, tmp_path, fake_transport, capsys):
    monkeypatch.setattr(cli, "TRANSPORT", fake_transport)
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", LR_KEY)
    monkeypatch.delenv("LDA_API_KEY", raising=False)
    store = tmp_path / "store"

    def invoke(*argv):
        code = cli.main(["lobby", *argv, "--actor", "lobby-test", "--store", str(store)])
        out = capsys.readouterr()
        return code, out.out, out.err

    invoke.store, invoke.transport = store, fake_transport
    return invoke


def records(store_dir, provider):
    return OriginalStore(store_dir, rules=RULES, scope="public").list(authority=cli._authority("lobby-test"), provider=provider)


def objects(store_dir):
    return [p for p in (store_dir / "objects").rglob("*") if p.is_file()]


# -- Lobbyregister ---------------------------------------------------------------------

def lr_entry(number="R001234", version=3, updated="2026-09-01T10:00:00+02:00", name="Beispiel Verband e.V.",
             source_date="2026-10-26T08:00:00+01:00"):
    versions = [{"registerEntryId": 100 + v, "version": v, "legislation": "GL2024",
                 "validFromDate": f"2025-0{v}-01T00:00:00+01:00", "versionActiveLobbyist": True,
                 "jsonDetailUrl": f"{LR}/registerentries/{number}/{v}"} for v in range(1, version + 1)]
    return {"$schema": "https://www.lobbyregister.bundestag.de/json-schemas/current/x.json",
            "source": "Lobbyregister beim Deutschen Bundestag", "sourceDate": source_date,
            "registerNumber": number,
            "registerEntryDetails": {"registerEntryId": 100 + version, "legislation": "GL2024", "version": version,
                                     "detailsPageUrl": f"https://www.lobbyregister.bundestag.de/suche/{number}/{100 + version}",
                                     "pdfUrl": f"https://www.lobbyregister.bundestag.de/media/{number}-v{version}.pdf",
                                     "validFromDate": "2025-03-01T00:00:00+01:00"},
            "accountDetails": {"activeLobbyist": True, "firstPublicationDate": "2022-03-01T00:00:00+01:00",
                               "lastUpdateDate": updated, "registerEntryVersions": versions},
            "lobbyistIdentity": {"identity": "ORGANIZATION", "name": name},
            "codeOfConduct": {"ownCodeOfConduct": True,
                              "codeOfConductPdfUrl": "https://www.lobbyregister.bundestag.de/media/coc-1234.pdf"},
            "statements": {"statementsPresent": True, "statements": [
                {"statementNumber": "SG2025010100001", "pdfUrl": "https://example.org/elsewhere.pdf"}]}}


def lr_search_url(query, cursor=None):
    params = {"q": query, "format": "json", **({"cursor": cursor} if cursor else {})}
    return f"{LR}/registerentries?" + urllib.parse.urlencode(params)


def lr_routes(t, *, entry=None, second=True):
    entry = entry or lr_entry()
    other = lr_entry("R005678", version=1, name="Andere GmbH")
    t.add(lr_search_url("Beispiel"), json_response({"resultCount": 1, "totalResultCount": 2, "cursor": "C1",
                                                    "results": [entry]}, content_type="application/json"))
    t.add(lr_search_url("Beispiel", "C1"), json_response(
        {"resultCount": 1, "totalResultCount": 2, "cursor": "C1" if not second else "C2",
         "results": [other] if second else []}, content_type="application/json"))
    t.add(lr_search_url("Beispiel", "C2"), json_response({"resultCount": 0, "totalResultCount": 2, "results": []},
                                                         content_type="application/json"))
    for e in (entry, other):
        t.add(f"{LR}/registerentries/{e['registerNumber']}", json_response(e, content_type="application/json"))
        for v in range(1, e["registerEntryDetails"]["version"]):
            t.add(f"{LR}/registerentries/{e['registerNumber']}/{v}",
                  json_response(lr_entry(e["registerNumber"], version=v), content_type="application/json"))
        t.add(e["registerEntryDetails"]["pdfUrl"], FakeResponse(200, b"%PDF-1.7 entry", {"Content-Type": "application/pdf"}))
    t.add("https://www.lobbyregister.bundestag.de/media/coc-1234.pdf",
          FakeResponse(200, b"%PDF-1.4 code of conduct", {"Content-Type": "application/pdf"}))


def test_lobbyregister_search_paginates_with_cursor_and_sends_key_only_in_header(run):
    lr_routes(run.transport)
    code, out, _ = run("de", "search", "Beispiel", "--max-results", "5")
    assert code == 0 and "R001234  v3" in out and "R005678  v1" in out
    assert "registerentries?q=Beispiel: 2 found, 2 taken, 3 page(s)" in out
    assert all(h.get("Authorization") == "ApiKey " + LR_KEY for u, h in run.transport.calls)
    assert all(LR_KEY not in u for u in run.transport.urls())
    assert not records(run.store, "lobbyregister") if run.store.exists() else True


def test_lobbyregister_acquire_entry_versions_pdf_and_documents_without_duplicates(run):
    lr_routes(run.transport)
    code, out, _ = run("de", "acquire", "Beispiel", "--max-documents", "1", "--versions", "1", "--documents", "2",
                       "--pdf", "--json")
    report = json.loads(out)
    assert code == 0, out
    by_id = {i["record_id"]: i for i in report["items"]}
    assert set(by_id) == {"R001234", "R001234/2", "R001234/code-of-conduct/coc-1234.pdf"}  # statement elsewhere skipped
    main = by_id["R001234"]
    assert main["metadata"]["entry_version"] == 3 and main["metadata"]["published_versions"] == [1, 2, 3]
    assert main["dates"]["last_update"] == "2026-09-01T10:00:00+02:00"
    refs = main["metadata"]["document_references"]
    assert {r["kind"] for r in refs} == {"code-of-conduct", "statement"}  # references kept even if not downloaded
    pdf = next(p for p in main["parts"] if p["record_kind"] == "registerentry-pdf")
    assert pdf["sha256"] == sha256(b"%PDF-1.7 entry").hexdigest()
    stored = records(run.store, "lobbyregister")
    assert sorted(r.record_kind for r in stored) == ["registerentry", "registerentry-pdf", "registerentry-version",
                                                    "supplementary-document"]
    assert all(LR_KEY not in json.dumps(r.describe()) for r in stored)

    calls = len(run.transport.calls)
    code, out, _ = run("de", "acquire", "Beispiel", "--max-documents", "1", "--versions", "1", "--documents", "2",
                       "--pdf", "--json")
    again = json.loads(out)
    new_urls = run.transport.urls()[calls:]
    assert again["parts"]["stored"] == 0 and again["documents"]["unchanged"] == 2  # entry + immutable version
    assert again["documents"]["already_stored"] == 1  # unversioned document re-fetched, identical bytes
    assert not any(u.endswith("/R001234") or u.endswith("/R001234/2") or u.endswith("-v3.pdf") for u in new_urls)
    assert len(objects(run.store)) == 4


def test_lobbyregister_changed_entry_is_kept_as_a_new_original(run):
    lr_routes(run.transport)
    run("de", "acquire", "--number", "R001234", "--versions", "0")
    assert run.transport.urls().count(f"{LR}/registerentries/R001234") == 1  # discovery fetch is reused
    changed = lr_entry(updated="2026-10-20T09:00:00+02:00", source_date="2026-10-26T09:00:00+01:00")
    run.transport.routes[f"{LR}/registerentries/R001234"] = [json_response(changed, content_type="application/json")]
    code, out, _ = run("de", "acquire", "--number", "R001234", "--versions", "0", "--json")
    item = json.loads(out)["items"][0]
    assert code == 0 and item["parts"][0]["status"] == "stored"
    entries = [r for r in records(run.store, "lobbyregister") if r.record_kind == "registerentry"]
    assert len(entries) == 2 and len({r.sha256 for r in entries}) == 2  # nothing overwritten


def test_lobbyregister_errors(run, monkeypatch):
    monkeypatch.delenv("LOBBYREGISTER_API_KEY")
    code, out, _ = run("de", "search", "Beispiel")
    assert code == 2 and "LOBBYREGISTER_API_KEY" in out and not run.transport.calls
    monkeypatch.setenv("LOBBYREGISTER_API_KEY", LR_KEY)
    run.transport.add(lr_search_url("Beispiel"), FakeResponse(401, b'{"errorCode":"UNAUTHORIZED"}'))
    code, out, _ = run("de", "search", "Beispiel")
    assert code == 4 and "check LOBBYREGISTER_API_KEY" in out and LR_KEY not in out
    run.transport.routes[lr_search_url("Beispiel")] = [FakeResponse(403, b"forbidden")]
    assert run("de", "search", "Beispiel")[0] == 4
    run.transport.routes[lr_search_url("Beispiel")] = [FakeResponse(200, b"<html>maintenance</html>")]
    code, out, _ = run("de", "search", "Beispiel")
    assert code == 4 and "not JSON" in out
    code, out, _ = run("de", "acquire", "--number", "X12")
    assert code == 2 and "R001234" in out
    run.transport.add(f"{LR}/registerentries/R000001", FakeResponse(404, b'{"status":404}'))
    code, out, _ = run("de", "acquire", "--number", "R000001")
    assert code == 4 and "not_found" in out


def test_lobbyregister_retries_429_and_reports_partial_and_size_failures(run):
    entry = lr_entry()
    run.transport.add(f"{LR}/registerentries/R001234", FakeResponse(429, b"", {"Retry-After": "1"}),
                      json_response(entry, content_type="application/json"))
    run.transport.add(entry["registerEntryDetails"]["pdfUrl"],
                      FakeResponse(200, b"%PDF-" + b"x" * (2 * 1024 * 1024), {"Content-Type": "application/pdf"}))
    code, out, _ = run("de", "acquire", "--number", "R001234", "--versions", "0", "--pdf", "--max-mb", "1", "--json")
    item = json.loads(out)["items"][0]
    assert code == 3 and item["status"] == "partial"  # the entry is stored, the oversized PDF is not
    assert "larger than the configured size limit" in json.dumps(item["parts"])
    run.transport.routes[entry["registerEntryDetails"]["pdfUrl"]] = [FakeResponse(200, b"<html>error page</html>")]
    code, out, _ = run("de", "acquire", "--number", "R001234", "--versions", "0", "--pdf", "--refresh", "--json")
    assert code == 3 and "not a PDF" in out


# -- LDA ---------------------------------------------------------------------------------

def lda_routes(t, *, detail_for=None, page_size=3):
    page1 = json.loads((FIX / "lda/filings-microsoft-q2-2025-page1.json").read_text())
    page2 = json.loads((FIX / "lda/filings-microsoft-q2-2025-page2.json").read_text())
    first = f"{LDA}filings/?" + urllib.parse.urlencode({"filing_year": 2025, "filing_type": "Q2",
                                                       "client_name": "Microsoft", "page_size": page_size})
    t.add(first, FakeResponse(200, (FIX / "lda/filings-microsoft-q2-2025-page1.json").read_bytes(),
                              {"Content-Type": "application/json"}))
    t.add(page1["next"], FakeResponse(200, (FIX / "lda/filings-microsoft-q2-2025-page2.json").read_bytes(),
                                      {"Content-Type": "application/json"}))
    filings = page1["results"] + page2["results"]
    for f in filings:
        detail = detail_for(f) if detail_for else f
        t.add(f["url"], json_response(detail, content_type="application/json"))
        t.add(f["filing_document_url"], FakeResponse(200, f"<html>{f['filing_uuid']}</html>".encode(),
                                                     {"Content-Type": "text/html; charset=utf-8"}))
        for role in ("registrant", "client"):
            t.add(f[role]["url"], json_response(f[role], content_type="application/json"))
    return first, filings


def test_lda_search_registrants_and_clients(run, monkeypatch):
    for kind, fixture in (("registrants", "registrants-microsoft"), ("clients", "clients-microsoft")):
        name = "registrant_name" if kind == "registrants" else "client_name"
        run.transport.add(f"{LDA}{kind}/?" + urllib.parse.urlencode({name: "Microsoft", "page_size": 20}),
                          FakeResponse(200, (FIX / f"lda/{fixture}.json").read_bytes(), {"Content-Type": "application/json"}))
    run.transport.add(f"{LDA}clients/?client_name=Microsoft&page=2&page_size=3",
                      json_response({"count": 113, "next": None, "results": []}, content_type="application/json"))
    code, out, _ = run("us", "search", "Microsoft")
    assert code == 0 and "id 25204  MICROSOFT CORPORATION" in out and "(registrant: HARBINGER STRATEGIES, LLC)" in out
    assert "clients?client_name=Microsoft: 113 found, 3 taken" in out
    assert all("Authorization" not in h for _, h in run.transport.calls)  # anonymous
    monkeypatch.setenv("LDA_API_KEY", "abc123token")
    run("us", "search", "Microsoft", "--kind", "registrants")
    assert run.transport.calls[-1][1]["Authorization"] == "Token abc123token"


def test_lda_acquire_filings_follows_next_and_keeps_record_types_and_flags(run):
    first, filings = lda_routes(run.transport)
    code, out, _ = run("us", "acquire", "Microsoft", "--year", "2025", "--type", "Q2", "--max-documents", "3", "--json")
    report = json.loads(out)
    assert code == 0, out
    filing_items = [i for i in report["items"] if i["metadata"].get("form") == "LD-2"]
    assert len(filing_items) == 3 and first in run.transport.urls()
    item = filing_items[0]
    assert item["metadata"]["filing_type"] == "Q2" and item["metadata"]["income"] == "50000.00"
    assert item["metadata"]["amendment"] is False and item["dates"]["posted"].startswith("2025-07-08")
    doc = next(p for p in item["parts"] if p["record_kind"] == "lda-filing-document")
    assert doc["sha256"] == sha256(f"<html>{item['record_id']}</html>".encode()).hexdigest()
    kinds = {r.record_kind for r in records(run.store, "lda")}
    assert kinds == {"lda-filing", "lda-filing-document", "lda-registrant", "lda-client"}
    party_ids = {i["record_id"] for i in report["items"] if "/" in i["record_id"]}
    assert any(p.startswith("registrants/") for p in party_ids) and any(p.startswith("clients/") for p in party_ids)

    calls = len(run.transport.calls)
    code, out, _ = run("us", "acquire", "Microsoft", "--year", "2025", "--type", "Q2", "--max-documents", "3", "--json")
    again = json.loads(out)
    assert again["parts"]["stored"] == 0
    statuses = {i["record_id"].split("/")[0]: i["status"] for i in again["items"]}
    assert statuses["registrants"] == "unchanged" and statuses["clients"] == "already_stored"  # no marker -> re-fetched
    assert not any(u.endswith("/print/") for u in run.transport.urls()[calls:])  # dt_posted unchanged


def test_lda_amended_filing_and_changed_posting_are_new_originals(run):
    first, filings = lda_routes(run.transport, page_size=1)
    run("us", "acquire", "Microsoft", "--year", "2025", "--type", "Q2", "--max-documents", "1", "--no-parties")
    f = filings[0]
    amended = {**f, "dt_posted": "2025-08-01T10:00:00-04:00", "filing_type": "2A",
               "filing_type_display": "2nd Quarter - Amendment"}
    page = json.loads((FIX / "lda/filings-microsoft-q2-2025-page1.json").read_text())
    page["results"][0] = amended
    run.transport.routes[first] = [json_response(page, content_type="application/json")]
    run.transport.routes[f["url"]] = [json_response(amended, content_type="application/json")]
    code, out, _ = run("us", "acquire", "Microsoft", "--year", "2025", "--type", "Q2", "--max-documents", "1",
                       "--no-parties", "--json")
    item = json.loads(out)["items"][0]
    assert item["metadata"]["amendment"] is True and item["parts"][0]["status"] == "stored"
    versions = [r for r in records(run.store, "lda") if r.record_kind == "lda-filing"]
    assert len(versions) == 2 and len({r.sha256 for r in versions}) == 2


def test_lda_contribution_report_and_filing_id(run):
    contribution = json.loads((FIX / "lda/contributions-page.json").read_text())["results"][0]
    uuid = contribution["filing_uuid"]
    run.transport.add(f"{LDA}contributions/{uuid}/", json_response(contribution, content_type="application/json"))
    run.transport.add(contribution["filing_document_url"], FakeResponse(200, b"<html>LD-203</html>"))
    run.transport.add(contribution["registrant"]["url"], json_response(contribution["registrant"],
                                                                       content_type="application/json"))
    code, out, _ = run("us", "acquire", "--filing-id", uuid, "--contributions", "--json")
    item = json.loads(out)["items"][0]
    assert code == 0 and item["metadata"]["form"] == "LD-203" and item["metadata"]["lobbyist"] == "KRISTIN RUBIN"
    assert {p["record_kind"] for p in item["parts"]} == {"lda-contribution", "lda-contribution-document"}
    code, out, _ = run("us", "acquire", "--filing-id", "not-a-uuid")
    assert code == 2 and "UUID" in out


def test_lda_errors_429_400_404(run):
    run.transport.add(f"{LDA}registrants/?" + urllib.parse.urlencode({"registrant_name": "X", "page_size": 20}),
                      FakeResponse(429, b'{"detail":"Request was throttled."}', {"Retry-After": "1596"}))
    code, out, _ = run("us", "search", "X", "--kind", "registrants")
    assert code == 4 and "rate_limited" in out and "not waiting" in out  # Retry-After beyond the backoff cap
    run.transport.add(f"{LDA}filings/?" + urllib.parse.urlencode({"filing_year": 1990, "client_name": "X",
                                                                 "page_size": 10}),
                      FakeResponse(400, (FIX / "lda/error-400.json").read_bytes()))
    assert run("us", "acquire", "X", "--year", "1990")[0] == 4
    uuid = "00000000-0000-0000-0000-000000000000"
    run.transport.add(f"{LDA}filings/{uuid}/", FakeResponse(404, (FIX / "lda/error-404.json").read_bytes()))
    code, out, _ = run("us", "acquire", "--filing-id", uuid)
    assert code == 4 and "not_found" in out


def test_lda_invalid_key_and_server_errors(run, monkeypatch):
    monkeypatch.setenv("LDA_API_KEY", "wrongkey")
    url = f"{LDA}registrants/?" + urllib.parse.urlencode({"registrant_name": "X", "page_size": 20})
    run.transport.add(url, FakeResponse(401, b'{"detail":"Invalid token."}'))
    code, out, _ = run("us", "search", "X", "--kind", "registrants")
    assert code == 4 and "check LDA_API_KEY" in out and "wrongkey" not in out
    run.transport.routes[url] = [FakeResponse(502, b""), FakeResponse(503, b""), FakeResponse(500, b""),
                                 FakeResponse(504, b"")]
    code, out, _ = run("us", "search", "X", "--kind", "registrants")
    assert code == 4 and "unavailable (HTTP 504 after 4 attempt(s))" in out  # 1 request + 3 retries
    with pytest.raises(SystemExit):  # not a documented filing period: rejected before any request
        run("us", "acquire", "X", "--period", "spring")


def test_lda_partial_failure_and_malformed_detail(run):
    first, filings = lda_routes(run.transport, page_size=2)
    run.transport.routes[filings[0]["filing_document_url"]] = [FakeResponse(503, b"")]
    run.transport.routes[filings[1]["url"]] = [FakeResponse(200, b"<html>not json</html>")]
    code, out, _ = run("us", "acquire", "Microsoft", "--year", "2025", "--type", "Q2", "--max-documents", "2",
                       "--no-parties", "--json")
    report = json.loads(out)
    assert code == 3 and report["documents"]["partial"] == 2
    text = json.dumps(report["items"])
    assert "temporarily unavailable" in text and "not JSON" in text


# -- FARA ----------------------------------------------------------------------------------

def bulk_zip(dataset, *, rows_text=None, member=None, extra=None, compress=zipfile.ZIP_DEFLATED):
    name = fara.DATASETS[dataset]
    data = rows_text if rows_text is not None else (FIX / f"fara/{name}.csv.excerpt").read_bytes()
    buffer = io.BytesIO()
    # A fixed timestamp: the archive is built twice in a test and compared by SHA-256; with the
    # current time it differs when the two builds fall on two sides of a 2-second boundary.
    with zipfile.ZipFile(buffer, "w", compress) as archive:
        archive.writestr(zipfile.ZipInfo(member or f"{name}.csv", date_time=(2026, 10, 25, 9, 15, 8)), data,
                         compress_type=compress)
        for extra_name, extra_data in (extra or {}).items():
            archive.writestr(zipfile.ZipInfo(extra_name, date_time=(2026, 10, 25, 9, 15, 8)), extra_data,
                             compress_type=compress)
    return buffer.getvalue()


def cp1252_registrants():
    """Real excerpt plus one name with a Windows-1252 apostrophe (byte 0x92), as found in the real files."""
    data = (FIX / "fara/FARA_All_Registrants.csv.excerpt").read_bytes()
    return data.replace(b"Wiss & Partners LLP", b"Wiss \x92n Partners LLP")


def fara_bulk_routes(t, registrants=None, principals=None):
    t.add(f"{fara.BULK_BASE}FARA_All_Registrants.csv.zip",
          FakeResponse(200, registrants or bulk_zip("registrants", rows_text=cp1252_registrants()),
                       {"Content-Type": "application/zip", "Last-Modified": "Sun, 25 Oct 2026 09:15:09 GMT"}))
    t.add(f"{fara.BULK_BASE}FARA_All_ForeignPrincipals.csv.zip",
          FakeResponse(200, principals or bulk_zip("foreign-principals"), {"Content-Type": "application/zip"}))


def test_fara_bulk_is_stored_validated_decoded_and_versioned(run):
    fara_bulk_routes(run.transport)
    code, out, _ = run("fara", "bulk", "--dataset", "registrants", "--json")
    result = json.loads(out)
    assert code == 0, out
    (detail,) = result["datasets"]
    assert detail["encoding"] == "cp1252" and detail["rows"] == 5 and detail["change"]["previous_version"] is False
    assert detail["last_modified"] == "Sun, 25 Oct 2026 09:15:09 GMT"
    original = bulk_zip("registrants", rows_text=cp1252_registrants())
    assert detail["sha256"] == sha256(original).hexdigest()
    store = OriginalStore(run.store, rules=RULES, scope="public")
    table, _ = __import__("open_intelligence.acquisition.lobby", fromlist=["x"]).bulk_table(
        store, cli._authority("lobby-test"), "registrants")
    assert any(r["Name"] == "Wiss ’n Partners LLP" for r in table.rows)  # reproducible from the stored original

    code, out, _ = run("fara", "bulk", "--dataset", "registrants", "--json")  # same bytes again
    detail = json.loads(out)["datasets"][0]
    assert detail["change"]["same_bytes_as_before"] is True and len(objects(run.store)) == 1

    changed = cp1252_registrants() + b'"9999","10/25/2026","","New Registrant LLC","","","","","",""\r\n'
    run.transport.routes[f"{fara.BULK_BASE}FARA_All_Registrants.csv.zip"] = [
        FakeResponse(200, bulk_zip("registrants", rows_text=changed), {"Content-Type": "application/zip"})]
    detail = json.loads(run("fara", "bulk", "--dataset", "registrants", "--json")[1])["datasets"][0]
    assert detail["change"]["added"] == 1 and detail["change"]["removed"] == 0 and detail["change"]["rows_before"] == 5
    assert len(objects(run.store)) == 2  # both versions kept


def test_fara_rows_with_unescaped_quotes_are_reported_not_guessed(run):
    """The official foreign-principals file has rows like this (unescaped quote -> extra field)."""
    good = (FIX / "fara/FARA_All_ForeignPrincipals.csv.excerpt").read_bytes()
    broken = (b'"06/30/2025","Trace Group Hold Plc","06/17/2024","BULGARIA","7424","06/17/2024",'
              b'"BlackSummit Capital LLC","Nikola obrazopisov" 12 Sofia, Region Triaditsa","","","",""\r\n')
    run.transport.add(f"{fara.BULK_BASE}FARA_All_ForeignPrincipals.csv.zip",
                      FakeResponse(200, bulk_zip("foreign-principals", rows_text=good + broken)))
    code, out, _ = run("fara", "bulk", "--dataset", "foreign-principals", "--json")
    detail = json.loads(out)["datasets"][0]
    assert code == 0 and detail["rows"] == 5 and detail["malformed_rows"] == 1
    assert any("kept raw, not mapped" in c for c in detail["checks"])


@pytest.mark.parametrize("archive, reason", [
    (lambda: b"not a zip", "not a readable ZIP"),
    (lambda: bulk_zip("registrants", extra={"other.csv": "x"}), "expected exactly one CSV"),
    (lambda: bulk_zip("registrants", member="../FARA_All_Registrants.csv"), "is not the expected"),
    (lambda: bulk_zip("registrants", rows_text=b'"A","B"\r\n"1","2"\r\n'), "columns differ"),
    (lambda: bulk_zip("registrants", rows_text=(FIX / "fara/FARA_All_Registrants.csv.excerpt").read_bytes()
                      .split(b"\n")[0] + b'\n"1","2"\r\n'), "no well-formed rows"),
    (lambda: bulk_zip("registrants", rows_text=(FIX / "fara/FARA_All_Registrants.csv.excerpt").read_bytes()
                      + b'"' + b"0" * 3_000_000 + b'"\r\n'), "compression ratio"),
])
def test_fara_unsafe_or_malformed_bulk_is_flagged_not_extracted(run, archive, reason):
    run.transport.add(f"{fara.BULK_BASE}FARA_All_Registrants.csv.zip", FakeResponse(200, archive()))
    code, out, _ = run("fara", "bulk", "--dataset", "registrants", "--json")
    result = json.loads(out)
    assert code in (3, 4) and reason in json.dumps(result)
    assert result["report"]["documents"]["partial"] == 1  # the served bytes are kept as evidence, marked invalid


def test_fara_search_is_local_over_stored_bulk_and_reuses_it(run):
    fara_bulk_routes(run.transport)
    code, out, _ = run("fara", "search", "Tourism")
    assert code == 0 and "Local search in the official FARA bulk datasets" in out, out
    assert "7784" in out and "foreign principal name" in out and "UNITED ARAB EMIRATES" in out
    calls = len(run.transport.calls)
    code, out, _ = run("fara", "search", "hill & knowlton")
    assert code == 0 and "7784" in out and "registrant name" in out
    assert len(run.transport.calls) == calls  # bulk copy younger than 24 h is re-used
    assert run("fara", "search", "zzzz-nothing")[0] == 1


REG_ZIP = f"{fara.BULK_BASE}FARA_All_Registrants.csv.zip"
FP_ZIP = f"{fara.BULK_BASE}FARA_All_ForeignPrincipals.csv.zip"


@pytest.mark.parametrize("failure, reason", [
    (lambda: FakeResponse(503, b"down"), "temporarily unavailable"),
    (lambda: FakeResponse(200, b"<html>maintenance</html>", {"Content-Type": "text/html"}), "not a readable ZIP"),
])
def test_fara_failed_refresh_uses_older_copy_only_with_a_visible_stale_status(run, failure, reason):
    """Review #40: a failed bulk refresh must not be hidden behind an older stored copy."""
    fara_bulk_routes(run.transport)
    assert run("fara", "search", "Tourism")[0] == 0
    first = {r.record_id: r for r in records(run.store, "fara") if r.record_kind == "bulk-zip"}
    run.transport.routes[REG_ZIP] = [failure()]

    code, out, _ = run("fara", "search", "Tourism", "--refresh-bulk", "--json")
    result = json.loads(out)
    assert code == 3 and result["status"] == "partial"  # results exist, but they are not current
    assert any(h["registration_number"] == "7784" for h in result["results"])
    reg = next(d for d in result["datasets"] if d["dataset"] == "registrants")
    assert reg["source"] == "older stored copy" and reg["stale"] is True and reason in reg["failure"]
    assert reg["retrieved_at"] == first["FARA_All_Registrants"].retrieved_at and reg["age_hours"] >= 0
    assert reg["sha256"] == first["FARA_All_Registrants"].sha256
    fp = next(d for d in result["datasets"] if d["dataset"] == "foreign-principals")
    assert fp["source"] == "downloaded" and not fp.get("failure")
    assert any("refresh failed" in w and "Newer registrations may be missing" in w for w in result["warnings"])

    code, out, _ = run("fara", "search", "Tourism", "--refresh-bulk")
    assert code == 3 and "WARNING: FARA registrants: refresh failed" in out and "(older stored copy)" in out

    # A failed refresh is not silently skipped later either: without --refresh-bulk the copy is younger than
    # 24 h, but a newer invalid original (case 2) forces a new download, and the failure is shown again.
    calls = len(run.transport.calls)
    code, out, _ = run("fara", "search", "Tourism", "--json")
    if reason == "not a readable ZIP":
        assert code == 3 and len(run.transport.calls) > calls
        assert json.loads(out)["datasets"][0]["source"] == "older stored copy"
    else:
        assert code == 0 and len(run.transport.calls) == calls  # nothing new was stored: valid copy re-used

    code, out, _ = run("fara", "bulk", "--dataset", "registrants", "--json")
    detail = json.loads(out)["datasets"][0]
    assert code == 4 and detail["stale"] is True and reason in detail["failure"]


def test_fara_acquire_by_name_reports_a_stale_bulk_copy(run):
    fara_bulk_routes(run.transport)
    fara_registration_routes(run.transport)
    run("fara", "bulk", "--dataset", "registrants", "--dataset", "foreign-principals")
    run.transport.routes[FP_ZIP] = [FakeResponse(503, b"down")]
    code, out, _ = run("fara", "acquire", "Tourism", "--refresh-bulk", "--pdf", "0", "--max-documents", "1", "--json")
    report = json.loads(out)
    assert code == 3 and report["documents"]["failed"] == 0  # the registration itself was stored completely
    assert any(d["dataset"] == "foreign-principals" and d["stale"] for d in report["bulk_datasets"])
    assert any("FARA foreign-principals: refresh failed" in n for n in report["notes"])


def test_fara_without_any_valid_bulk_copy_fails_clearly(run):
    run.transport.add(REG_ZIP, FakeResponse(503, b"down"))
    run.transport.add(FP_ZIP, FakeResponse(503, b"down"))
    code, out, _ = run("fara", "search", "Tourism", "--json")
    result = json.loads(out)
    assert code == 4 and result["status"] == "failed"
    assert {d["source"] for d in result["datasets"]} == {"unavailable"}


def test_fara_search_warns_about_records_that_could_not_be_searched(run):
    """Review #40: rows with unescaped quotes stay raw in the original; a search says it could not see them."""
    good = (FIX / "fara/FARA_All_ForeignPrincipals.csv.excerpt").read_bytes()
    broken = (b'"06/30/2025","Trace Group Hold Plc","06/17/2024","BULGARIA","7424","06/17/2024",'
              b'"BlackSummit Capital LLC","Nikola obrazopisov" 12 Sofia, Region Triaditsa","","","",""\r\n')
    served = bulk_zip("foreign-principals", rows_text=good + broken)
    fara_bulk_routes(run.transport, principals=served)

    code, out, _ = run("fara", "search", "Trace Group", "--json")
    result = json.loads(out)
    assert code == 1 and result["results"] == []  # no structured hit ...
    (cov,) = result["coverage"]
    rows_in_file = len(good.splitlines()) + 1
    assert cov == {"dataset": "foreign-principals", "unsearched_rows": 1, "row_numbers": [rows_in_file],
                   "query_in_unsearched_rows": [rows_in_file], "original": cov["original"]}
    warning = next(w for w in result["warnings"] if "could not be split" in w)
    assert "The search term occurs as text in 1 of them" in warning and "No hit is not proof" in warning

    code, out, _ = run("fara", "search", "Tourism")  # a hit elsewhere still carries the coverage warning
    assert code == 0 and "WARNING: FARA foreign-principals: 1 record(s) could not be split" in out
    assert "occurs as text" not in out

    stored = next(r for r in records(run.store, "fara") if r.record_id == "FARA_All_ForeignPrincipals")
    assert stored.sha256 == sha256(served).hexdigest() and stored.retrieval_id.startswith(cov["original"][:12])
    _, content = OriginalStore(run.store, rules=RULES, scope="public").read(stored.retrieval_id, authority=cli._authority("lobby-test"))
    assert broken in zipfile.ZipFile(io.BytesIO(content)).read("FARA_All_ForeignPrincipals.csv")  # unchanged


def fara_registration_routes(t, number="7784"):
    t.add(f"{FA}RegDocs/json/{number}", FakeResponse(200, (FIX / "fara/regdocs-7784.json").read_bytes(),
                                                     {"Content-Type": "application/json;charset=ISO-8859-1"}))
    t.add(f"{FA}ForeignPrincipals/json/Active/{number}",
          FakeResponse(200, (FIX / "fara/foreign-principals-active-7784.json").read_bytes(),
                       {"Content-Type": "application/json;charset=ISO-8859-1"}))
    t.add(f"{FA}ForeignPrincipals/json/Terminated/{number}",
          FakeResponse(200, (FIX / "fara/empty-rowset.json").read_bytes(), {"Content-Type": "application/json"}))
    t.add(f"{FA}ShortFormRegistrants/json/Active/{number}",
          FakeResponse(200, (FIX / "fara/short-forms-active-7784.json").read_bytes(), {"Content-Type": "application/json"}))
    for name in ("Exhibit-AB", "Short-Form", "Registration-Statement", "Exhibit-C"):
        t.add(f"https://efile.fara.gov/docs/7784-{name}-20261022-1.pdf",
              FakeResponse(200, f"%PDF-1.5 {name}".encode(), {"Content-Type": "application/pdf"}))


def test_fara_acquire_registration_metadata_and_newest_pdf(run):
    fara_registration_routes(run.transport)
    code, out, _ = run("fara", "acquire", "--registration-number", "7784", "--pdf", "1", "--json")
    report = json.loads(out)
    assert code == 0, out
    reg = next(i for i in report["items"] if i["record_id"] == "7784")
    assert {p["record_kind"] for p in reg["parts"]} == {"regdocs", "foreign-principals-active",
                                                        "foreign-principals-terminated", "short-forms-active"}
    (pdf,) = [i for i in report["items"] if i["record_id"].startswith("7784/")]
    # newest date stamp first; equal dates are ordered by URL (descending), deterministically
    assert pdf["record_id"] == "7784/7784-Short-Form-20261022-1.pdf"
    assert pdf["metadata"]["document_type"] == "Short-Form"
    assert pdf["metadata"]["short_form_name"] == "Macdonald, Jessica Emily Margaret"
    assert pdf["parts"][0]["sha256"] == sha256(b"%PDF-1.5 Short-Form").hexdigest()
    # the FARA servers answer 403 to the default Python-urllib agent (seen live): every request declares one
    assert all(h.get("User-Agent", "").startswith("OpenIntelligence/") for _, h in run.transport.calls)

    code, out, _ = run("fara", "acquire", "--registration-number", "7784", "--pdf", "1", "--json")
    again = json.loads(out)
    assert again["parts"]["stored"] == 0 and again["parts"]["already_stored"] == 5  # no markers: re-fetched, identical
    assert len(objects(run.store)) == 5


def test_fara_api_errors_and_throttling(run):
    run.transport.add(f"{FA}RegDocs/json/1", FakeResponse(429, b"Request rate too high", {"Retry-After": "1"}),
                      FakeResponse(200, (FIX / "fara/empty-rowset.json").read_bytes()))
    run.transport.add(f"{FA}ForeignPrincipals/json/Active/1", FakeResponse(200, b"{ Success: false, Message: \"Error\" }"))
    run.transport.add(f"{FA}ForeignPrincipals/json/Terminated/1", FakeResponse(500, (FIX / "fara/error-500.json").read_bytes()))
    run.transport.add(f"{FA}ShortFormRegistrants/json/Active/1", FakeResponse(200, b'{"ROWSET":""}'))
    code, out, _ = run("fara", "acquire", "--registration-number", "1", "--pdf", "0", "--json")
    item = json.loads(out)["items"][0]
    assert code == 3 and item["status"] == "partial"
    text = json.dumps(item["parts"])
    assert "not a JSON result" in text and "temporarily unavailable" in text
    assert run.transport.urls().count(f"{FA}RegDocs/json/1") == 2  # 429 retried
    assert run("fara", "acquire", "--registration-number", "12ab")[0] == 2


def test_fara_lists_are_stored_and_dates_validated(run):
    run.transport.add(f"{FA}Registrants/json/Active",
                      FakeResponse(200, (FIX / "fara/registrants-active-excerpt.json").read_bytes(),
                                   {"Content-Type": "application/json;charset=ISO-8859-1"}))
    code, out, _ = run("fara", "list", "--status", "active", "--max-results", "2")
    assert code == 0 and "4 registrants listed" in out and "7784: Gulf Hill & Knowlton" in out
    (stored,) = [r for r in records(run.store, "fara") if r.record_kind == "registrants-list"]
    assert stored.record_id == "active"
    code, out, _ = run("fara", "list", "--status", "new", "--from", "2026-01-01", "--to", "03-31-2026")
    assert code == 2 and "MM-DD-YYYY" in out


def test_fara_rows_decode_declared_charset():
    body = '{"ROWSET":{"ROW":{"FP_NAME":"Société Générale"}}}'.encode("iso-8859-1")
    assert fara.rows(body, "application/json;charset=ISO-8859-1", "x") == [{"FP_NAME": "Société Générale"}]
    with pytest.raises(Exception):
        fara.rows(b"<html>", "text/html", "x")


def test_lobby_pilot_runs_sources_independently_twice(tmp_path, fake_transport, monkeypatch):
    import importlib.util
    monkeypatch.setattr(cli, "TRANSPORT", fake_transport)
    monkeypatch.delenv("LOBBYREGISTER_API_KEY", raising=False)
    fara_bulk_routes(fake_transport)
    fara_registration_routes(fake_transport)
    fake_transport.add(f"{FA}RegDocs/json/7784", FakeResponse(200, (FIX / "fara/regdocs-7784.json").read_bytes(),
                                                             {"Content-Type": "application/json;charset=ISO-8859-1"}))
    plan = {"name": "test", "pause_seconds": 0, "sources": [
        {"label": "Deutschland Lobbyregister", "steps": [["de", "search", "Siemens"]]},
        {"label": "USA FARA", "steps": [["fara", "bulk", "--dataset", "registrants", "--dataset", "foreign-principals"],
                                        ["fara", "search", "Tourism"],
                                        ["fara", "acquire", "--registration-number", "AUTO_FARA_REGISTRATION",
                                         "--pdf", "1"]]}]}
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    spec = importlib.util.spec_from_file_location("lobby_pilot", ROOT / "scripts/lobby_pilot.py")
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    code = pilot.main(str(tmp_path / "plan.json"), str(tmp_path / "store"), str(tmp_path / "out"))
    inventory = json.loads((tmp_path / "out/inventory.json").read_text())
    assert code == 3 and inventory["status"] == "partial"  # required DE source failed (no key), FARA succeeded
    assert [(s["run"], s["ok"]) for s in inventory["sources"]] == [("Deutschland Lobbyregister", False),
                                                                  ("USA FARA", True)]
    acquire = inventory["first_run"][1]["steps"][2]
    assert acquire["args"][3] == "7784" and acquire["code"] == 0  # newest active registration with an active foreign principal
    report = (tmp_path / "out/inventory.md").read_text()
    assert "Gesamtstatus: TEILWEISE" in report and "LOBBYREGISTER_API_KEY" in report
    assert "Wiederholung (Lauf 2): 0 Originale wegen unveränderter Versionsangabe" in report
    assert "`lobby fara search Tourism` → exit 0\n  - 2 Treffer;" in report and "Datenbasis registrants: stored copy" in report
    assert "0 Bytes" not in report
    assert "nicht die Originale" in report
    plan["sources"] = [dict(plan["sources"][1], optional=True)]
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    assert pilot.main(str(tmp_path / "plan.json"), str(tmp_path / "store"), str(tmp_path / "out2")) == 4


# -- credentials across redirects (all connectors that send a key) ----------------------

@pytest.mark.parametrize("module, connector, api_url, other", [
    ("lobbyregister", lambda f: lobbyregister.LobbyregisterConnector(f, LR_KEY), f"{LR}/registerentries/R001234",
     "https://www.lobbyregister.bundestag.de/x.pdf"),
    ("dip", lambda f: __import__("open_intelligence.acquisition.dip", fromlist=["x"]).DIPConnector(f, LR_KEY),
     "https://search.dip.bundestag.de/api/v1/drucksache/1", "https://dserver.bundestag.de/btd/20/001/2000001.pdf"),
])
def test_api_keys_are_not_forwarded_when_the_api_redirects_to_another_allowed_host(module, connector, api_url, other,
                                                                                 fake_transport):
    from open_intelligence.acquisition import dip
    from open_intelligence.acquisition.collect import Part
    from open_intelligence.acquisition.http import Fetcher
    policy = {"lobbyregister": lobbyregister, "dip": dip}[module].policy()
    assert urllib.parse.urlsplit(other).hostname in policy.allowed_hosts  # the redirect itself is allowed
    fake_transport.add(api_url, FakeResponse(302, b"", {"Location": other}))
    fake_transport.add(other, FakeResponse(200, b"%PDF-1.7", {"Content-Type": "application/pdf"}))
    fetched = connector(Fetcher(policy, transport=fake_transport, sleep=lambda s: None)).fetch(
        Part("x", api_url))
    assert fetched.final_url == other
    (_, first), (_, second) = fake_transport.calls
    assert first["Authorization"] == "ApiKey " + LR_KEY
    assert "Authorization" not in second and LR_KEY not in json.dumps(second)


def test_lda_token_is_kept_on_the_same_host_and_cross_host_redirects_are_refused(fake_transport):
    from open_intelligence.acquisition.collect import Part
    from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher
    connector = lda.LDAConnector(Fetcher(lda.policy(True), transport=fake_transport, sleep=lambda s: None),
                                 "abc123token")
    fake_transport.add(f"{LDA}filings/1/", FakeResponse(301, b"", {"Location": "/api/v1/filings/1/?x=1"}))
    fake_transport.add(f"{LDA}filings/1/?x=1", json_response({"filing_uuid": "1"}, content_type="application/json"))
    connector.fetch(Part("filing", f"{LDA}filings/1/"))
    assert [h.get("Authorization") for _, h in fake_transport.calls] == ["Token abc123token"] * 2
    fake_transport.add(f"{LDA}filings/2/", FakeResponse(302, b"", {"Location": "https://lda.senate.gov/api/v1/filings/2/"}))
    with pytest.raises(FetchError) as error:
        connector.fetch(Part("filing", f"{LDA}filings/2/"))
    assert error.value.kind is FailureKind.UNSAFE_REDIRECT and len(fake_transport.calls) == 3

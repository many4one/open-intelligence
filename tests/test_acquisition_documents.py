"""Bundestag DIP and federal case-law connectors with a scripted transport (no network).

NeuRIS fixtures are real API responses (fixtures/sources/neuris); the RII table of
contents excerpt is the real format; DIP payloads and the RII decision ZIP are
synthetic, built in the documented shapes.
"""

from hashlib import sha256
import io
import json
from pathlib import Path
import urllib.parse
import zipfile

import pytest

from open_intelligence.acquisition import caselaw, cli, dip
from open_intelligence.data.original_store import OriginalStore
from open_intelligence.acquisition.sources import RULES

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures/sources"
API = dip.API
KEY = "TESTKEY.abcdefghijklmnopqrstuvwxyz0123456789"
NEURIS = caselaw.NEURIS_BASE


FakeResponse = json_response = None


@pytest.fixture(autouse=True)
def _helpers(acquisition_helpers):
    global FakeResponse, json_response
    FakeResponse, json_response = acquisition_helpers["FakeResponse"], acquisition_helpers["json_response"]


@pytest.fixture
def run(monkeypatch, tmp_path, fake_transport, capsys):
    monkeypatch.setattr(cli, "TRANSPORT", fake_transport)
    monkeypatch.setenv("DIP_API_KEY", KEY)
    store = tmp_path / "store"

    def invoke(*argv):
        code = cli.main(list(argv) + ["--actor", "doc-test", "--store", str(store)])
        out = capsys.readouterr()
        return code, out.out, out.err

    invoke.store, invoke.transport = store, fake_transport
    return invoke


def dip_url(endpoint, params):
    return API + endpoint + "?" + urllib.parse.urlencode(params)


def drucksache(doc_id, title, *, number="20/100", date="2024-03-01", updated="2024-03-02T10:00:00+01:00"):
    return {"id": str(doc_id), "typ": "Dokument", "dokumentart": "Drucksache", "drucksachetyp": "Kleine Anfrage",
            "dokumentnummer": number, "wahlperiode": 20, "herausgeber": "BT", "datum": date, "aktualisiert": updated,
            "titel": title, "autoren_anzahl": 0, "vorgangsbezug_anzahl": 1,
            "urheber": [{"bezeichnung": "X", "titel": "Fraktion X"}],
            "vorgangsbezug": [{"id": "900", "titel": title, "vorgangstyp": "Kleine Anfrage"}],
            "fundstelle": {"id": str(doc_id), "dokumentart": "Drucksache", "dokumentnummer": number, "datum": date,
                           "herausgeber": "BT", "urheber": [], "verteildatum": "2024-03-04",
                           "pdf_url": f"https://dserver.bundestag.de/btd/20/001/{doc_id}.pdf"},
            "pdf_hash": f"md5-{doc_id}"}


def dip_routes(t, *, text_ok=True, second_page=True):
    first = [drucksache(11, "Cum-Cum-Geschäfte und\n Steuerausfälle", number="20/11"),
             drucksache(12, "Antwort zu Cum-Ex-Geschäften", number="20/12", date="2024-02-01")]
    search = [("f.titel", "Cum-Cum"), ("f.titel", "Cum-Ex")]
    t.add(dip_url("drucksache", search), json_response({"numFound": 3, "cursor": "C1", "documents": first},
                                                      content_type="application/json"))
    t.add(dip_url("drucksache", search + [("cursor", "C1")]), json_response(
        {"numFound": 3, "cursor": "C2", "documents": [drucksache(13, "Cum-Ex Bericht", number="20/13",
                                                                 date="2023-01-01")] if second_page else []},
        content_type="application/json"))
    t.add(dip_url("drucksache", search + [("cursor", "C2")]),
          json_response({"numFound": 3, "cursor": "C2", "documents": []}, content_type="application/json"))
    t.add(dip_url("vorgang", search), json_response({"numFound": 1, "cursor": "V1", "documents": [
        {"id": "900", "titel": "Cum-Cum-Geschäfte", "vorgangstyp": "Kleine Anfrage"}]}, content_type="application/json"))
    t.add(dip_url("vorgang", search + [("cursor", "V1")]),
          json_response({"numFound": 1, "cursor": "V1", "documents": []}, content_type="application/json"))
    t.add(dip_url("vorgangsposition", [("f.vorgang", "900")]), json_response({"numFound": 2, "cursor": "P1", "documents": [
        {"id": "1", "vorgangsposition": "Kleine Anfrage", "fundstelle": {"id": "11", "dokumentart": "Drucksache"}},
        {"id": "2", "vorgangsposition": "Antwort", "fundstelle": {"id": "14", "dokumentart": "Drucksache"}}]},
        content_type="application/json"))
    t.add(dip_url("vorgangsposition", [("f.vorgang", "900"), ("cursor", "P1")]),
          json_response({"numFound": 2, "cursor": "P1", "documents": []}, content_type="application/json"))
    t.add(dip_url("drucksache", [("f.id", "14")]), json_response({"numFound": 1, "cursor": "D1", "documents": [
        drucksache(14, "Antwort der Bundesregierung", number="20/14", date="2024-04-01")]},
        content_type="application/json"))
    for doc_id in (11, 12, 13, 14):
        meta = drucksache(doc_id, "x")
        t.add(f"{API}drucksache/{doc_id}", json_response(meta, content_type="application/json"))
        if text_ok:
            t.add(f"{API}drucksache-text/{doc_id}", json_response(
                {**meta, "text": f"Deutscher Bundestag Drucksache 20/{doc_id}\nCum-Cum Cum-Cum Dividendenarbitrage"},
                content_type="application/json"))
        t.add(f"https://dserver.bundestag.de/btd/20/001/{doc_id}.pdf",
              FakeResponse(200, b"%PDF-1.4 drucksache " + str(doc_id).encode(), {"Content-Type": "application/pdf"}))


def test_dip_search_uses_title_filter_cursor_and_procedures(run):
    dip_routes(run.transport)
    code, out, _ = run("dip", "search", "Cum-Cum", '"Cum-Ex"')
    assert code == 0
    assert "20/14" in out and "Antwort der Bundesregierung" in out  # found via the procedure
    assert out.index("20/11") < out.index("20/12") < out.index("20/13")  # title matches, newest first
    assert out.index("20/13") < out.index("20/14")  # then documents linked to matching procedures
    assert "drucksache?f.titel=Cum-Cum, f.titel=Cum-Ex: 3 found, 3 taken, 3 page(s)" in out
    sent = [h for url, h in run.transport.calls if url.startswith(API)]
    assert all(h["Authorization"] == "ApiKey " + KEY for h in sent)
    assert all("apikey" not in url.lower() for url, _ in run.transport.calls)
    assert not any("drucksache/11" in url for url in run.transport.urls())  # search downloads nothing


def test_dip_acquire_stores_metadata_text_and_pdf_without_duplicates(run):
    dip_routes(run.transport)
    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--json")
    report = json.loads(out)
    assert code == 0 and report["documents"]["stored"] == 4 and report["parts"]["stored"] == 12
    item = next(i for i in report["items"] if i["record_id"] == "11")
    assert item["matches"] == {"Cum-Cum": 3}  # title + text, counted case-insensitively
    assert item["dates"] == {"document_date": "2024-03-01", "distribution_date": "2024-03-04",
                             "record_updated": "2024-03-02T10:00:00+01:00"}
    assert item["metadata"]["document_number"] == "20/11" and item["metadata"]["parliamentary_term"] == 20
    pdf = next(p for p in item["parts"] if p["record_kind"] == "drucksache-pdf")
    assert pdf["sha256"] == sha256(b"%PDF-1.4 drucksache 11").hexdigest()

    store = OriginalStore(run.store, rules=RULES, scope="public")
    authority = cli._authority("doc-test")
    retrievals = store.list(authority=authority, provider="dip")
    assert len(retrievals) == 12
    assert all(KEY not in json.dumps(r.describe()) for r in retrievals)
    text = next(r for r in retrievals if r.record_kind == "drucksache-text" and r.record_id == "11")
    assert text.metadata["terms"].startswith("Deutscher Bundestag/Bundesrat – DIP")
    assert text.metadata["title"] == "Cum-Cum-Geschäfte und Steuerausfälle"

    calls = len(run.transport.calls)
    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--json")
    again = json.loads(out)
    assert code == 0 and again["documents"]["unchanged"] == 4 and again["parts"]["stored"] == 0
    assert not any("/drucksache/1" in u or u.endswith(".pdf") for u in run.transport.urls()[calls:])
    assert len(store.list(authority=authority, provider="dip")) == 12  # no new records

    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--refresh", "--json")
    refreshed = json.loads(out)
    assert refreshed["documents"]["already_stored"] == 4 and refreshed["parts"]["stored"] == 0
    objects = [p for p in (run.store / "objects").rglob("*") if p.is_file()]
    assert len(objects) == 12  # identical bytes are stored once; only retrieval events are added


def test_dip_procedure_documents_have_their_own_budget(run):
    """Procedure expansion runs even when the title results fill --max-documents, within its own limit."""
    dip_routes(run.transport)
    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--max-documents", "2",
                       "--procedure-documents", "1", "--json")
    report = json.loads(out)
    found_by = {i["record_id"]: i["metadata"]["found_by"] for i in report["items"]}
    assert code == 0 and report["processed"] == 3 and set(found_by) == {"11", "12", "14"}
    assert found_by["14"].startswith("linked to procedure 900") and found_by["11"].startswith("title search")
    assert "procedure expansion (1 procedures checked): 1 additional document(s)" in " ".join(report["notes"])

    calls = len(run.transport.calls)
    code, out, _ = run("dip", "search", "Cum-Cum", "Cum-Ex", "--max-results", "2", "--procedure-documents", "0",
                       "--json")
    assert [d["record_id"] for d in json.loads(out)["documents"]] == ["11", "12"]
    assert not any("vorgang" in u for u in run.transport.urls()[calls:])


def test_dip_changed_document_is_fetched_again(run):
    dip_routes(run.transport)
    run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--no-procedures")
    changed = drucksache(11, "Cum-Cum-Geschäfte und Steuerausfälle", number="20/11", updated="2024-05-01T00:00:00+02:00")
    search = [("f.titel", "Cum-Cum"), ("f.titel", "Cum-Ex")]
    run.transport.routes[dip_url("drucksache", search)] = [json_response(
        {"numFound": 1, "cursor": "C9", "documents": [changed]}, content_type="application/json")]
    run.transport.routes[dip_url("drucksache", search + [("cursor", "C9")])] = [json_response(
        {"numFound": 1, "cursor": "C9", "documents": []}, content_type="application/json")]
    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--no-procedures", "--json")
    item = json.loads(out)["items"][0]
    assert {p["record_kind"]: p["status"] for p in item["parts"]} == {
        "drucksache": "already_stored", "drucksache-text": "already_stored", "drucksache-pdf": "unchanged"}


def test_dip_missing_full_text_is_a_limitation_not_a_failure(run):
    dip_routes(run.transport, text_ok=False, second_page=False)
    for doc_id in (11, 12, 14):
        run.transport.add(f"{API}drucksache-text/{doc_id}", FakeResponse(404, b'{"code":404}'))
    code, out, _ = run("dip", "acquire", "Cum-Cum", "Cum-Ex", "--max-documents", "2", "--procedure-documents", "0",
                       "--json")
    report = json.loads(out)
    assert code == 0 and report["processed"] == 2
    assert all(any("DIP full text: not published" in x for x in i["limitations"]) for i in report["items"])


def test_dip_requires_key_and_reports_refusal_and_bad_responses(run, monkeypatch):
    monkeypatch.delenv("DIP_API_KEY")
    code, out, _ = run("dip", "search", "Cum-Cum")
    assert code == 2 and "DIP_API_KEY" in out and not run.transport.calls
    monkeypatch.setenv("DIP_API_KEY", KEY)
    run.transport.add(dip_url("drucksache", [("f.titel", "Cum-Cum")]), FakeResponse(401, b'{"code":401}'))
    code, out, _ = run("dip", "search", "Cum-Cum")
    assert code == 4 and "check DIP_API_KEY" in out and KEY not in out
    run.transport.routes[dip_url("drucksache", [("f.titel", "Cum-Cum")])] = [FakeResponse(200, b"<html>maintenance")]
    code, out, _ = run("dip", "search", "Cum-Cum")
    assert code == 4 and "not JSON" in out
    run.transport.routes[dip_url("drucksache", [("f.titel", "Cum-Cum")])] = [json_response({"documents": "x"})]
    code, out, _ = run("dip", "search", "Cum-Cum")
    assert code == 4 and "lacks documents" in out


def test_dip_temporary_failure_is_retried(run):
    url = dip_url("drucksache", [("f.dokumentnummer", "20/11")])
    run.transport.add(url, FakeResponse(503, b""), json_response(
        {"numFound": 1, "cursor": "Z", "documents": [drucksache(11, "Cum-Cum")]}, content_type="application/json"))
    run.transport.add(dip_url("drucksache", [("f.dokumentnummer", "20/11"), ("cursor", "Z")]),
                      json_response({"numFound": 1, "cursor": "Z", "documents": []}, content_type="application/json"))
    code, out, _ = run("dip", "search", "--number", "20/11")
    assert code == 0 and "Cum-Cum" in out and run.transport.urls().count(url) == 2


# -- NeuRIS ---------------------------------------------------------------------

def neuris_routes(t):
    for size in (10, 30):  # acquire and search defaults
        t.add(f"{NEURIS}/v1/rechtsprechung?" + urllib.parse.urlencode(
            {"searchTerm": '"Cum-Cum"', "size": size, "pageIndex": 0}),
            FakeResponse(200, (FIX / "neuris/search-cum-cum-phrase.json").read_bytes(),
                         {"Content-Type": "application/json"}))
    t.add(f"{NEURIS}/v1/rechtsprechung/STRE202210037",
          FakeResponse(200, (FIX / "neuris/KORE600092017.json").read_bytes(), {"Content-Type": "application/json"}))
    t.add(f"{NEURIS}/v1/rechtsprechung/STRE202210037.xml",
          FakeResponse(200, (FIX / "neuris/KORE600092017.xml").read_bytes(), {"Content-Type": "application/xml"}))


def test_neuris_search_and_acquire_store_xml_with_metadata(run):
    neuris_routes(run.transport)
    code, out, _ = run("caselaw", "search", "Cum-Cum")
    assert code == 0 and "I R 22/20" in out and "BFH, Urteil vom 2. Februar 2022" in out
    code, out, _ = run("caselaw", "acquire", "Cum-Cum", "--json")
    report = json.loads(out)
    item = report["items"][0]
    assert code == 0 and item["status"] == "stored"
    assert item["metadata"]["court"] == "BFH" and item["metadata"]["file_numbers"] == ["I R 22/20"]
    assert item["metadata"]["decision_type"] == "Urteil" and item["metadata"]["ecli"].startswith("ECLI:DE:BFH:2022")
    assert item["dates"] == {"decision_date": "2022-02-02"}
    xml = next(p for p in item["parts"] if p["record_kind"] == "decision-xml")
    assert xml["sha256"] == sha256((FIX / "neuris/KORE600092017.xml").read_bytes()).hexdigest()
    assert item["matches"].get("Cum-Cum") is None  # the stand-in XML is about Cum/Ex, matched exactly
    code, out, _ = run("caselaw", "acquire", "Cum-Cum", "--json")
    assert json.loads(out)["documents"]["already_stored"] == 1  # re-fetched (no version marker), not duplicated


def test_unversioned_decision_is_refetched_and_a_change_is_stored(run):
    """NeuRIS publishes no version marker: every run fetches again; identical bytes are not stored twice,
    changed bytes become a new original."""
    neuris_routes(run.transport)
    xml_url = f"{NEURIS}/v1/rechtsprechung/STRE202210037.xml"
    original = (FIX / "neuris/KORE600092017.xml").read_bytes()
    run("caselaw", "acquire", "Cum-Cum")
    code, out, _ = run("caselaw", "acquire", "Cum-Cum", "--json")
    parts = {p["record_kind"]: p for p in json.loads(out)["items"][0]["parts"]}
    assert code == 0 and parts["decision-xml"]["status"] == "already_stored"
    assert run.transport.urls().count(xml_url) == 2

    updated = original.replace(b"</akn:akomaNtoso>", b"<!-- corrected -->\n</akn:akomaNtoso>")
    run.transport.routes[xml_url] = [FakeResponse(200, updated, {"Content-Type": "application/xml"})]
    code, out, _ = run("caselaw", "acquire", "Cum-Cum", "--json")
    parts = {p["record_kind"]: p for p in json.loads(out)["items"][0]["parts"]}
    assert code == 0 and parts["decision-xml"]["status"] == "stored"
    assert parts["decision-xml"]["sha256"] == sha256(updated).hexdigest()
    assert parts["decision"]["status"] == "already_stored"
    store = OriginalStore(run.store, rules=RULES, scope="public")
    xml_records = [r for r in store.list(authority=cli._authority("doc-test"), provider="neuris")
                   if r.record_kind == "decision-xml"]
    assert len(xml_records) == 3 and {r.sha256 for r in xml_records} == {sha256(original).hexdigest(),
                                                                        sha256(updated).hexdigest()}
    objects = [p for p in (run.store / "objects").rglob("*") if p.is_file()]
    assert len(objects) == 3  # metadata JSON once, both XML versions once each


def test_neuris_pagination_follows_next_link_up_to_the_limit(run):
    page0 = (FIX / "neuris/search-bgh-page0.json").read_bytes()
    base = {"court": "BGH", "dateFrom": "2021-07-01", "dateTo": "2021-07-31"}
    run.transport.add(f"{NEURIS}/v1/rechtsprechung?" + urllib.parse.urlencode({**base, "size": 7, "pageIndex": 0}),
                      FakeResponse(200, page0, {"Content-Type": "application/json"}))
    run.transport.add(f"{NEURIS}/v1/rechtsprechung?pageIndex=1&size=5",
                      FakeResponse(200, page0, {"Content-Type": "application/json"}))
    code, out, _ = run("caselaw", "search", "--court", "BGH", "--from", "2021-07-01", "--to", "2021-07-31",
                       "--max-results", "7", "--json")
    report = json.loads(out)
    assert code == 0 and report["found"] == 5  # page 2 repeats page 1 here; duplicates are dropped
    assert "150 found" in report["notes"][0]


def test_neuris_unavailable_xml_makes_the_document_partial(run):
    neuris_routes(run.transport)
    run.transport.routes[f"{NEURIS}/v1/rechtsprechung/STRE202210037.xml"] = [FakeResponse(404, b"")]
    code, out, _ = run("caselaw", "acquire", "Cum-Cum", "--json")
    report = json.loads(out)
    assert code == 3 and report["items"][0]["status"] == "partial"
    assert "not published at the source" in json.dumps(report["items"][0]["parts"])


# -- Rechtsprechung im Internet ---------------------------------------------------

def decision_zip(name, text):
    """Synthetic decision ZIP (the real member layout could not be retrieved from CI)."""
    xml = (f'<?xml version="1.0" encoding="utf-8"?><dokument><doknr>{name}</doknr><gertyp>BGH</gertyp>'
           f'<entsch-datum>20100105</entsch-datum><aktenzeichen>4 StR 478/09</aktenzeichen>'
           f'<doktyp>Beschluss</doktyp><gruende><p>{text}</p></gruende></dokument>').encode()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{name}.xml", xml)
    return buffer.getvalue(), xml


def test_rii_table_of_contents_is_parsed_and_filtered():
    entries = caselaw.parse_toc((FIX / "rii/rii-toc-excerpt.xml").read_bytes())
    assert len(entries) == 12 and entries[0] == {
        "document_id": "JURE100054597", "court": "BVerwG 9. Senat", "decision_date": "2010-01-08",
        "file_number": "9 B 3/09", "modified": "2026-04-14T21:14:20.772Z",
        "zip_url": "https://www.rechtsprechung-im-internet.de/jportal/docs/bsjrs/jb-JURE100054597.zip"}
    bgh = caselaw.select(entries, court="BGH", date_to="2010-01-13")
    assert [e["file_number"] for e in bgh][:3] == ["2 StR 447/09", "2 StR 428/09", "2 ARs 569/09"]
    assert all(e["court"].startswith("BGH") for e in bgh)  # newest first, then by document id
    assert [e["document_id"] for e in caselaw.select(entries, file_number="ix  zb 72/08")] == ["JURE100055033"]
    with pytest.raises(Exception):
        caselaw.parse_toc(b"<html>blocked</html>")
    combined = [{**entries[0], "file_number": "I R 51/23 (I R 20/18), I R 51/23, I R 20/18"}]
    assert caselaw.select(combined, file_number="I R 20/18") == combined  # any listed number matches
    assert caselaw.select(combined, file_numbers=("X R 1/99", "i r 51/23")) == combined
    assert caselaw.select(combined, file_number="I R 5/23") == []


def test_rii_local_keyword_filter_stores_only_matching_decisions(run):
    toc = (FIX / "rii/rii-toc-excerpt.xml").read_bytes()
    run.transport.add(caselaw.RII_TOC, FakeResponse(200, toc, {"Content-Type": "application/xml"}))
    hit, hit_xml = decision_zip("JURE100055470", "Wertpapierleihe über den Dividendenstichtag")
    miss, _ = decision_zip("JURE100055469", "Verkehrsunfall")
    base = "https://www.rechtsprechung-im-internet.de/jportal/docs/bsjrs/jb-"
    run.transport.add(base + "JURE100055470.zip", FakeResponse(200, hit, {"Content-Type": "application/zip"}))
    for doc in ("JURE100055469", "JURE100055467", "JURE100055468"):
        run.transport.add(base + doc + ".zip", FakeResponse(200, miss, {"Content-Type": "application/zip"}))
    code, out, _ = run("caselaw", "acquire", "Wertpapierleihe", "--source", "rii", "--court", "BGH 4",
                       "--from", "2010-01-01", "--json")
    report = json.loads(out)
    assert code == 0, out
    stored = [i for i in report["items"] if i["status"] == "stored"]
    assert len(stored) == 1 and stored[0]["record_id"] == "JURE100055470"
    assert stored[0]["matches"] == {"Wertpapierleihe": 1}
    xml_part = next(p for p in stored[0]["parts"] if p["record_kind"] == "decision-xml")
    assert xml_part["sha256"] == sha256(hit_xml).hexdigest()
    assert report["documents"]["not_matching"] == len(report["items"]) - 1
    store = OriginalStore(run.store, rules=RULES, scope="public")
    kinds = sorted(r.record_kind for r in store.list(authority=cli._authority("doc-test"), provider="rii"))
    assert kinds == ["decision-xml", "decision-zip", "toc"]
    xml_record = next(r for r in store.list(authority=cli._authority("doc-test"), provider="rii")
                      if r.record_kind == "decision-xml")
    assert xml_record.metadata["xml_fields"]["decision_type"] == "Beschluss"
    assert xml_record.metadata["archive_sha256"] == sha256(hit).hexdigest()

    calls = len(run.transport.calls)
    code, out, _ = run("caselaw", "search", "--source", "rii", "--court", "BGH 4", "--json")
    assert code == 0 and caselaw.RII_TOC not in run.transport.urls()[calls:]  # stored TOC re-used
    assert "stored table of contents" in json.loads(out)["notes"][0]


def test_rii_needs_a_filter_and_rejects_unsafe_archives(run):
    code, out, _ = run("caselaw", "search", "Cum-Cum", "--source", "rii")
    assert code == 2 and "no keyword search" in out and not run.transport.calls
    toc = (FIX / "rii/rii-toc-excerpt.xml").read_bytes()
    run.transport.add(caselaw.RII_TOC, FakeResponse(200, toc))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.xml", "<x/>")
    run.transport.add("https://www.rechtsprechung-im-internet.de/jportal/docs/bsjrs/jb-JURE100054597.zip",
                      FakeResponse(200, buffer.getvalue()))
    code, out, _ = run("caselaw", "acquire", "--source", "rii", "--file-number", "9 B 3/09", "--json")
    report = json.loads(out)
    assert code in (3, 4) and report["items"][0]["status"] in ("failed", "partial")
    assert "unsafe" in out


def test_rii_blocked_network_is_explained(run):
    run.transport.add(caselaw.RII_TOC, TimeoutError("timed out"))
    code, out, _ = run("caselaw", "search", "--source", "rii", "--court", "BFH")
    assert code == 4 and "cloud networks" in out


def test_pilot_runs_twice_and_writes_an_inventory(tmp_path, fake_transport, monkeypatch):
    import importlib.util
    from open_intelligence.acquisition import http
    for term in ("Cum-Cum", "Cum/Cum", "Cum-Ex", "Cum/Ex", "Dividendenarbitrage", "Dividendenstripping"):
        fake_transport.add(f"{NEURIS}/v1/rechtsprechung?" + urllib.parse.urlencode(
            {"searchTerm": f'"{term}"', "size": 15, "pageIndex": 0}),
            FakeResponse(200, (FIX / "neuris/search-cum-cum-phrase.json").read_bytes()))
    fake_transport.add(f"{NEURIS}/v1/rechtsprechung?" + urllib.parse.urlencode(
        {"searchTerm": '"Wertpapierleihe"', "court": "BFH", "size": 5, "pageIndex": 0}),
        FakeResponse(200, (FIX / "neuris/search-cum-cum-phrase.json").read_bytes()))
    fake_transport.add(f"{NEURIS}/v1/rechtsprechung/STRE202210037",
                       FakeResponse(200, (FIX / "neuris/KORE600092017.json").read_bytes()))
    fake_transport.add(f"{NEURIS}/v1/rechtsprechung/STRE202210037.xml",
                       FakeResponse(200, (FIX / "neuris/KORE600092017.xml").read_bytes()))
    fake_transport.add(caselaw.RII_TOC, TimeoutError("timed out"))
    original = http.Fetcher.__init__
    monkeypatch.setattr(http.Fetcher, "__init__", lambda self, policy, **kw: original(
        self, policy, transport=fake_transport, sleep=lambda s: None))
    monkeypatch.delenv("DIP_API_KEY", raising=False)
    spec = importlib.util.spec_from_file_location("source_pilot", ROOT / "scripts/source_pilot.py")
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    # DIP (required) cannot run without a key -> partial, not success
    assert pilot.main(str(ROOT / "examples/pilot-cum-cum.json"), str(tmp_path / "store"), str(tmp_path / "out")) == 3
    inventory = json.loads((tmp_path / "out/inventory.json").read_text())
    assert inventory["status"] == "partial" and inventory["exit_code"] == 3
    assert [(s["optional"], s["ok"]) for s in inventory["sources"]] == [
        (False, False), (False, True), (False, True), (True, False), (True, False)]
    first, second = inventory["first_run"], inventory["second_run"]
    assert [r["status"] for r in first] == ["not_run", "ran", "ran", "failed", "failed"]
    assert first[1]["documents"]["stored"] == 1 and first[2]["documents"]["already_stored"] == 1
    assert second[1]["parts"] == {"stored": 0, "already_stored": 2, "unchanged": 0, "failed": 0}
    report = (tmp_path / "out/inventory.md").read_text()
    assert "Dokumente gefunden (eindeutig): 1" in report and "DIP_API_KEY" in report and "cloud networks" in report
    assert "Gesamtstatus: TEILWEISE" in report and "fehlgeschlagen, optional (best effort)" in report
    assert "nicht die Originale" in report

    # without the DIP entry only optional sources fail -> degraded (exit 2)
    config = json.loads((ROOT / "examples/pilot-cum-cum.json").read_text())
    del config["dip"]
    (tmp_path / "no-dip.json").write_text(json.dumps(config))
    assert pilot.main(str(tmp_path / "no-dip.json"), str(tmp_path / "store"), str(tmp_path / "out2")) == 2
    assert "Gesamtstatus: EINGESCHRÄNKT" in (tmp_path / "out2/inventory.md").read_text()


def test_pilot_refuses_a_plan_without_required_sources(tmp_path, fake_transport, monkeypatch):
    import importlib.util
    from open_intelligence.acquisition import http
    original = http.Fetcher.__init__
    monkeypatch.setattr(http.Fetcher, "__init__", lambda self, policy, **kw: original(
        self, policy, transport=fake_transport, sleep=lambda s: None))
    spec = importlib.util.spec_from_file_location("source_pilot", ROOT / "scripts/source_pilot.py")
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)
    for config in ({"caselaw": [{"source": "neuris", "terms": ["Cum-Cum"], "optional": True}]}, {}):
        (tmp_path / "plan.json").write_text(json.dumps(config))
        assert pilot.main(str(tmp_path / "plan.json"), str(tmp_path / "store"), str(tmp_path / "out")) == 4
    assert not fake_transport.calls and not (tmp_path / "out").exists()


def test_pilot_overall_status_distinguishes_success_degraded_partial_failed():
    import importlib.util
    spec = importlib.util.spec_from_file_location("source_pilot", ROOT / "scripts/source_pilot.py")
    pilot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pilot)

    def run(ok=True, optional=False, stored=1, failed_docs=0):
        documents = {"stored": stored, "failed": failed_docs, "partial": 0}
        return ({"run": "r", "config": {"optional": optional}, "status": "ran", "documents": documents} if ok
                else {"run": "r", "config": {"optional": optional}, "status": "failed", "message": "down"})

    def status(*runs):
        return pilot.overall(list(runs), list(runs))[0]

    assert status(run(), run(optional=True)) == "success"
    assert status(run(), run(ok=False, optional=True)) == "degraded"
    assert status(run(), run(ok=False)) == "partial"
    assert status(run(failed_docs=1, stored=2)) == "partial"  # failed documents are not success
    assert status(run(ok=False), run(ok=True, optional=True)) == "failed"
    assert status() == "failed"  # empty plan
    assert status(run(optional=True)) == "failed"  # only optional sources, even if they succeeded
    assert status(run(optional=True), run(ok=False, optional=True)) == "failed"
    assert pilot.EXIT == {"success": 0, "degraded": 2, "partial": 3, "failed": 4}

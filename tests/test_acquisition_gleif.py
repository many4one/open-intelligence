import json

import pytest

from open_intelligence.acquisition import gleif
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher

BASE = "https://api.gleif.org/api/v1"
LEI_A, LEI_B, LEI_PARENT = "2549009GCAXB65G4OZ82", "984500967FB0F9003A22", "529900T8BM49AURSDO55"


def search_url(name, page, key="filter%5Bentity.legalName%5D"):
    return f"{BASE}/lei-records?{key}={name}&page%5Bsize%5D=50&page%5Bnumber%5D={page}"


def connector(transport):
    return gleif.GLEIFConnector(Fetcher(gleif.policy(), transport=transport, sleep=lambda s: None))


def page(records, current, last, total):
    return {"meta": {"pagination": {"currentPage": current, "perPage": 50, "lastPage": last, "total": total}},
            "data": records}


def test_lei_validation():
    assert gleif.valid_lei(LEI_A) and gleif.valid_lei(LEI_B) and gleif.valid_lei(LEI_PARENT)
    assert not gleif.valid_lei("2549009GCAXB65G4OZ83") and not gleif.valid_lei("abc")
    assert not gleif.valid_lei("2549009gcaxb65g4oz82")


def test_name_search_follows_pagination_and_keeps_all_candidates(fake_transport, acquisition_helpers):
    record, response = acquisition_helpers["gleif_record"], acquisition_helpers["json_response"]
    first = [record(LEI_A, f"EXAMPLE HOLDING {i}") for i in range(50)]
    second = [record(LEI_B, "EXAMPLE HOLDING LAST", country="SV", city="San Salvador")]
    fake_transport.add(search_url("Example+Holding", 1), response(page(first, 1, 2, 51)))
    fake_transport.add(search_url("Example+Holding", 2), response(page(second, 2, 2, 51)))
    result = connector(fake_transport).search("Example Holding", max_results=100)
    assert len(result.candidates) == 51 and result.total == 51 and "legal name" in result.method
    last = result.candidates[-1]
    assert (last.identifier, last.name, last.details["country"], last.details["city"]) == (
        LEI_B, "EXAMPLE HOLDING LAST", "SV", "San Salvador")
    assert fake_transport.calls[0][1]["Accept"] == "application/vnd.api+json"


def test_search_falls_back_to_full_text_and_reports_truncation(fake_transport, acquisition_helpers):
    record, response = acquisition_helpers["gleif_record"], acquisition_helpers["json_response"]
    fake_transport.add(search_url("Acme", 1), response(page([], 1, 1, 0)))
    fake_transport.add(search_url("Acme", 1, "filter%5Bfulltext%5D"),
                       response(page([record(LEI_A, "ACME GMBH"), record(LEI_B, "ACME SA")], 1, 4, 180)))
    result = connector(fake_transport).search("Acme", max_results=2)
    assert [c.identifier for c in result.candidates] == [LEI_A, LEI_B] and result.total == 180
    assert "full text" in result.method and any("showing 2 of 180" in n for n in result.notes)


def test_search_without_any_match(fake_transport, acquisition_helpers):
    response = acquisition_helpers["json_response"]
    fake_transport.add(search_url("Nonexistent+Co", 1), response(page([], 1, 1, 0)))
    fake_transport.add(search_url("Nonexistent+Co", 1, "filter%5Bfulltext%5D"), response(page([], 1, 1, 0)))
    result = connector(fake_transport).search("Nonexistent Co")
    assert result.candidates == () and result.total == 0


def test_lookup_by_lei_uses_real_record_shape(fake_transport, acquisition_helpers):
    body = (acquisition_helpers["gleif_fixtures"] / "verified-acquisition/G1.body").read_bytes()
    fake_transport.add(f"{BASE}/lei-records/{LEI_A}", acquisition_helpers["FakeResponse"](200, body))
    candidate, download = connector(fake_transport).lookup(LEI_A.lower())
    assert candidate.identifier == LEI_A and candidate.name.startswith("TETHER HOLDINGS")
    assert download.fetched.body == body and download.record_kind == "lei-record"
    assert download.metadata["golden_copy_publish_date"] == "2026-10-24T00:00:00Z"


def test_invalid_lei_makes_no_request(fake_transport):
    with pytest.raises(ValueError):
        connector(fake_transport).lookup("NOT-AN-LEI")
    assert fake_transport.calls == []


def test_lookup_rejects_a_record_for_another_lei(fake_transport, acquisition_helpers):
    fake_transport.add(f"{BASE}/lei-records/{LEI_A}",
                       acquisition_helpers["json_response"]({"data": acquisition_helpers["gleif_record"](LEI_B, "X")}))
    with pytest.raises(InvalidResponse):
        connector(fake_transport).lookup(LEI_A)


def test_unknown_lei_is_not_found(fake_transport, acquisition_helpers):
    fake_transport.add(f"{BASE}/lei-records/{LEI_A}", acquisition_helpers["FakeResponse"](404, b"{}"))
    with pytest.raises(FetchError) as error:
        connector(fake_transport).lookup(LEI_A)
    assert error.value.kind is FailureKind.NOT_FOUND


def test_acquire_keeps_reporting_exceptions_and_fabricates_no_parent(fake_transport, acquisition_helpers):
    root, R = acquisition_helpers["gleif_fixtures"], acquisition_helpers["FakeResponse"]
    fake_transport.add(f"{BASE}/lei-records/{LEI_A}", R(200, (root / "verified-acquisition/G1.body").read_bytes()))
    for level in ("direct", "ultimate"):
        fake_transport.add(f"{BASE}/lei-records/{LEI_A}/{level}-parent-reporting-exception",
                           R(200, (root / f"gleif-parent-exceptions/success/G1-{level}.body").read_bytes()))
    result = connector(fake_transport).acquire(LEI_A)
    assert [d.record_kind for d in result.downloads] == [
        "lei-record", "direct-parent-reporting-exception", "ultimate-parent-reporting-exception"]
    assert [(p.level, p.outcome, p.parent_lei) for p in result.parents] == [
        ("direct", "reporting_exception", None), ("ultimate", "reporting_exception", None)]
    assert "NATURAL_PERSONS" in result.parents[0].detail and result.failures == []


def test_acquire_reads_reported_parent_relationship(fake_transport, acquisition_helpers):
    record, response = acquisition_helpers["gleif_record"], acquisition_helpers["json_response"]
    links = {"direct": {"relationship-record": "x", "lei-record": "y"}, "ultimate": {}}
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}", response({"data": record(LEI_B, "CHILD AG", parent_links=links)}))
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}/direct-parent-relationship", response({"data": {
        "type": "relationship-records", "attributes": {"relationship": {
            "startNode": {"id": LEI_B, "type": "LEI"}, "endNode": {"id": LEI_PARENT, "type": "LEI"},
            "type": "IS_DIRECTLY_CONSOLIDATED_BY"}}}}))
    result = connector(fake_transport).acquire(LEI_B)
    direct, ultimate = result.parents
    assert (direct.outcome, direct.parent_lei) == ("relationship", LEI_PARENT)
    assert ultimate.outcome == "not_reported" and ultimate.parent_lei is None
    assert result.downloads[-1].metadata["relationship_type"] == "IS_DIRECTLY_CONSOLIDATED_BY"
    assert f"{BASE}/lei-records/{LEI_B}/ultimate-parent-relationship" not in fake_transport.urls()


def test_missing_relationship_record_and_partial_failure(fake_transport, acquisition_helpers):
    record, response, R = (acquisition_helpers[k] for k in ("gleif_record", "json_response", "FakeResponse"))
    links = {"direct": {"relationship-record": "x"}, "ultimate": {"reporting-exception": "y"}}
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}", response({"data": record(LEI_B, "CHILD AG", parent_links=links)}))
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}/direct-parent-relationship", R(404, b"{}"))
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}/ultimate-parent-reporting-exception", R(503, b""))
    result = connector(fake_transport).acquire(LEI_B)
    assert [p.outcome for p in result.parents] == ["not_available", "failed"]
    assert len(result.downloads) == 1 and len(result.failures) == 1
    assert result.failures[0][1].kind is FailureKind.UNAVAILABLE


def test_remote_links_never_choose_the_url(fake_transport, acquisition_helpers):
    record, response = acquisition_helpers["gleif_record"], acquisition_helpers["json_response"]
    links = {"direct": {"reporting-exception": "https://evil.example.com/steal"}, "ultimate": {}}
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}", response({"data": record(LEI_B, "X", parent_links=links)}))
    fake_transport.add(f"{BASE}/lei-records/{LEI_B}/direct-parent-reporting-exception", response({"data": {
        "type": "reporting-exceptions", "attributes": {"category": "DIRECT_ACCOUNTING_CONSOLIDATION_PARENT",
                                                       "reason": "NON_CONSOLIDATING"}}}))
    connector(fake_transport).acquire(LEI_B)
    assert all(url.startswith(BASE) for url in fake_transport.urls())


def test_non_json_response_is_invalid(fake_transport, acquisition_helpers):
    fake_transport.add(search_url("Acme", 1), acquisition_helpers["FakeResponse"](200, b"<html>maintenance</html>"))
    with pytest.raises(InvalidResponse):
        connector(fake_transport).search("Acme")

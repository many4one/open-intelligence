import pytest

from open_intelligence.acquisition import sec
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher

UA = "Open Intelligence Test ops@example.org"
LOOKUP = (b"EXAMPLE CORP:0000123456:\n"
          b"EXAMPLE CORP /DE/:0000123456:\n"
          b"EXAMPLE CORPORATION HOLDINGS LLC:0000654321:\n"
          b"EXAMPLES FUND TRUST:0000777777:\n"
          b"UNRELATED INC:0000999999:\n"
          b"malformed line without cik\n")


def connector(transport, agent=UA):
    return sec.SECConnector(Fetcher(sec.policy(), transport=transport, sleep=lambda s: None), agent)


@pytest.mark.parametrize("agent", [None, "", "no contact", "ops@example.org", "Org\nInjected: x a@b.org",
                                   "x" * 190 + " a@example.org"])
def test_user_agent_must_declare_name_and_contact(agent, fake_transport):
    with pytest.raises(ValueError):
        connector(fake_transport, agent)
    assert fake_transport.calls == []


def test_cik_normalization():
    assert sec.normalize_cik("320193") == sec.normalize_cik("CIK0000320193") == "0000320193"
    for bad in ("", "0", "12345678901", "12a", "../1"):
        with pytest.raises(ValueError):
            sec.normalize_cik(bad)


def test_name_matching_groups_former_names_and_ranks_exact_first():
    candidates, total, entities = sec.match_names(LOOKUP, "Example Corp")
    assert entities == 4 and total == 1  # distinct CIKs; "corp" must match a whole word
    first, = candidates
    assert (first.identifier, first.details["match"]) == ("0000123456", "exact name")
    assert first.matched_names == ("EXAMPLE CORP", "EXAMPLE CORP /DE/")
    other, = sec.match_names(LOOKUP, "Example Corporation")[0]
    assert other.identifier == "0000654321" and other.details["match"] == "name starts with query"


def test_name_matching_missing_and_whole_words_only():
    assert sec.match_names(LOOKUP, "Nonexistent Widgets")[0] == []
    assert [c.identifier for c in sec.match_names(LOOKUP, "example")[0]] == ["0000123456", "0000654321"]
    with pytest.raises(ValueError):
        sec.match_names(LOOKUP, "  -- ")
    with pytest.raises(InvalidResponse):
        sec.match_names(b"<html>error</html>", "example")


def test_search_uses_official_name_list(fake_transport, acquisition_helpers):
    fake_transport.add(sec.CIK_LOOKUP_URL, acquisition_helpers["FakeResponse"](200, LOOKUP))
    c = connector(fake_transport)
    fetched = c.fetch_name_list()
    result = c.search("example", fetched.body, max_results=1)
    assert [x.identifier for x in result.candidates] == ["0000123456"] and result.total == 2
    assert any("showing 1 of 2" in n for n in result.notes)
    assert fake_transport.calls[0][1]["User-Agent"] == UA


def submissions(helpers):
    return helpers["submissions_payload"]("123456", "EXAMPLE CORP", [
        {"accessionNumber": "0000123456-26-000010", "filingDate": "2026-10-01", "form": "8-K",
         "primaryDocument": "ex8k.htm", "primaryDocDescription": "8-K"},
        {"accessionNumber": "0000123456-26-000009", "filingDate": "2026-08-01", "form": "SCHEDULE 13D",
         "primaryDocument": "xslSCHEDULE_13D_X01/primary_doc.xml"},
        {"accessionNumber": "0000123456-26-000008", "filingDate": "2026-03-01", "form": "10-K",
         "primaryDocument": "ex-10k.htm", "reportDate": "2025-12-31"},
        {"accessionNumber": "0000123456-26-000007", "filingDate": "2026-02-01", "form": "10-K",
         "primaryDocument": "../../secret"},
        {"accessionNumber": "bad", "filingDate": "2026-01-01", "form": "10-K", "primaryDocument": "x.htm"},
        {"accessionNumber": "0000123456-25-000001", "filingDate": "2025-03-01", "form": "10-K",
         "primaryDocument": ""},
    ])


def test_lookup_by_cik_and_filing_selection(fake_transport, acquisition_helpers):
    payload = submissions(acquisition_helpers)
    fake_transport.add("https://data.sec.gov/submissions/CIK0000123456.json",
                       acquisition_helpers["json_response"](payload, content_type="application/json"))
    candidate, download, data = connector(fake_transport).lookup("123456")
    assert (candidate.identifier, candidate.name) == ("0000123456", "EXAMPLE CORP")
    assert candidate.details["tickers"] == ["EXM"] and download.record_kind == "submissions"
    latest, total = sec.filings(data, "0000123456", limit=2)
    assert total == 6 and [f.form for f in latest] == ["8-K", "SCHEDULE 13D"]
    assert latest[1].document == "primary_doc.xml"  # raw original, not the XSL rendering
    annual, _ = sec.filings(data, "0000123456", forms=("10-k",), limit=5)
    assert [(f.accession, f.document) for f in annual] == [
        ("0000123456-26-000008", "ex-10k.htm"),
        ("0000123456-25-000001", "0000123456-25-000001.txt")]  # unsafe and malformed entries skipped
    assert annual[0].url == "https://www.sec.gov/Archives/edgar/data/123456/000012345626000008/ex-10k.htm"
    assert annual[0].report_date == "2025-12-31"
    assert sec.filings(data, "0000123456", forms=("S-1",))[0] == []


def test_submissions_for_another_cik_or_bad_shape_are_rejected(fake_transport, acquisition_helpers):
    payload = acquisition_helpers["submissions_payload"]("999", "OTHER", [])
    fake_transport.add("https://data.sec.gov/submissions/CIK0000123456.json",
                       acquisition_helpers["json_response"](payload))
    with pytest.raises(InvalidResponse):
        connector(fake_transport).lookup("123456")
    with pytest.raises(InvalidResponse):
        sec.filings({"filings": {"recent": {"form": ["10-K"]}}}, "0000123456")


def test_document_download_preserves_identifiers(fake_transport, acquisition_helpers):
    filing = sec.Filing("0000123456", "0000123456-26-000008", "10-K", "2026-03-01", None, "ex-10k.htm", "Annual")
    fake_transport.add(filing.url, acquisition_helpers["FakeResponse"](200, b"<html>10-K</html>",
                                                                       {"Content-Type": "text/html"}))
    download = connector(fake_transport).download(filing)
    assert download.record_id == "0000123456-26-000008/ex-10k.htm"
    assert download.metadata["accession_number"] == "0000123456-26-000008"
    assert download.metadata["form"] == "10-K" and download.metadata["cik"] == "0000123456"
    assert download.fetched.content_type == "text/html"


def test_sec_refusal_is_not_retried(fake_transport, acquisition_helpers):
    fake_transport.add("https://data.sec.gov/submissions/CIK0000123456.json",
                       acquisition_helpers["FakeResponse"](403, b"Request Rate Threshold Exceeded"))
    with pytest.raises(FetchError) as error:
        connector(fake_transport).lookup("123456")
    assert error.value.kind is FailureKind.FORBIDDEN and len(fake_transport.calls) == 1


def test_sec_policy_stays_below_published_rate():
    policy = sec.policy()
    assert policy.min_interval >= 0.1 * 5 and policy.max_retries <= 2
    assert policy.allowed_hosts == frozenset({"www.sec.gov", "data.sec.gov"})

"""Shared fakes for acquisition tests: a scripted HTTPS transport and realistic payloads."""

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The stages of the suite. A test file named here takes 5 seconds or more (measured on the whole suite on
# 2026-12-11); every test of it gets the marker ``schwer`` when the suite is collected. The quick stage, which
# the CI runs on every push to a pull request, is ``pytest -m "not schwer"``; the whole suite is ``pytest``.
# The quick stage proves nothing about protection on its own: the heavy files hold the tests of shares,
# collections, marks and the K1 to K3a proofs. No test file is changed for this; ``tests/test_stages.py`` checks
# that every name is a file.
HEAVY = frozenset({
    "test_case_package", "test_collections", "test_deletion", "test_export", "test_k1_file_ways",
    "test_k1_model_ways", "test_k2_content_contract", "test_k2_regressions", "test_k2_trigger_proof",
    "test_k3a_child_process", "test_k3a_diagnostics", "test_k3a_docling_limits", "test_k3a_isolation",
    "test_k3a_long_marks", "test_k3a_mark_comparison", "test_k3a_mark_consistency", "test_k3a_markdown_blocks",
    "test_k3a_messages", "test_k3a_page_cost", "test_k3a_pattern_runtime", "test_k3a_pdf_diagnostics",
    "test_k3a_query_plans", "test_k3a_redaktion", "test_k3a_share_marks", "test_k3a_source_marks",
    "test_k3a_statuses", "test_k3a_text_failures", "test_k3a_text_reuse", "test_k3a_two_readings",
    "test_k3a_verlauf_after_case_deletion", "test_large_export_not_locked_heavy",
    "test_protection_consolidated", "test_redaktion_writing",
    "test_research", "test_shared_use", "test_shared_use_real_document", "test_shares",
    "test_store_schema_concurrency", "test_topics_protection"})


def pytest_collection_modifyitems(items):
    for item in items:
        if Path(str(item.fspath)).stem in HEAVY:
            item.add_marker(pytest.mark.schwer)
GLEIF_FIXTURES = ROOT / "fixtures/inv-001"


class FakeResponse:
    def __init__(self, status=200, body=b"", headers=None, *, announce=True, fail_read=None):
        self.status = status
        self._body = body
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        if announce and "content-length" not in self.headers:
            self.headers["content-length"] = str(len(body))
        self._fail_read = fail_read
        self._position = 0
        self.closed = False

    def read(self, size):
        if self._fail_read is not None and self._position >= self._fail_read:
            raise TimeoutError("simulated read timeout")
        chunk = self._body[self._position:self._position + size]
        self._position += len(chunk)
        return chunk

    def close(self):
        self.closed = True

    def fresh(self):
        """An unread copy, so a repeated route behaves like a new HTTP response."""
        copy = FakeResponse(self.status, self._body, self.headers, announce=False, fail_read=self._fail_read)
        return copy


class FakeTransport:
    """Scripted responses per exact URL; each call consumes the next scripted item."""

    def __init__(self, routes=None):
        self.routes = {url: list(items) for url, items in (routes or {}).items()}
        self.calls = []

    def add(self, url, *items):
        self.routes.setdefault(url, []).extend(items)
        return self

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers)))
        items = self.routes.get(url)
        if not items:
            raise AssertionError(f"unexpected request: {url}")
        item = items.pop(0) if len(items) > 1 else items[0]
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item()
        if isinstance(item, FakeResponse):
            return item if item._position == 0 and not item.closed else item.fresh()
        return FakeResponse(*item) if isinstance(item, tuple) else item

    def urls(self):
        return [url for url, _ in self.calls]


def json_response(payload, status=200, content_type="application/vnd.api+json"):
    return FakeResponse(status, json.dumps(payload).encode(), {"Content-Type": content_type})


def gleif_record(lei, name, *, parent_links=None, country="DE", city="Berlin"):
    """A GLEIF lei-records item in the documented JSON:API shape."""
    links = parent_links or {}
    return {"type": "lei-records", "id": lei, "attributes": {
        "lei": lei,
        "entity": {"legalName": {"name": name, "language": "en"}, "otherNames": [],
                   "legalAddress": {"country": country, "city": city}, "jurisdiction": country,
                   "status": "ACTIVE"},
        "registration": {"status": "ISSUED", "corroborationLevel": "FULLY_CORROBORATED"}},
        "relationships": {f"{level}-parent": {"links": value} for level, value in links.items()}}


def submissions_payload(cik, name, filings):
    """data.sec.gov submissions shape with the columnar filings.recent block."""
    columns = ("accessionNumber", "filingDate", "reportDate", "form", "primaryDocument", "primaryDocDescription")
    recent = {column: [f.get(column, "") for f in filings] for column in columns}
    return {"cik": str(int(cik)), "name": name, "tickers": ["EXM"], "exchanges": ["Nasdaq"],
            "sicDescription": "Services", "entityType": "operating", "stateOfIncorporation": "DE",
            "formerNames": [], "filings": {"recent": recent, "files": []}}


@pytest.fixture
def fake_transport():
    return FakeTransport()


@pytest.fixture
def no_sleep():
    slept = []
    return slept, slept.append


@pytest.fixture
def acquisition_helpers():
    return {"FakeResponse": FakeResponse, "FakeTransport": FakeTransport, "json_response": json_response,
            "gleif_record": gleif_record, "submissions_payload": submissions_payload,
            "gleif_fixtures": GLEIF_FIXTURES}

"""Shared fakes for acquisition tests: a scripted HTTPS transport and realistic payloads."""

import ipaddress
import json
import os
from pathlib import Path
import signal
import socket
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The stages of the suite. A test file named here takes 5 seconds or more (measured on the whole suite on
# 2026-12-11); every test of it gets the marker ``schwer`` when the suite is collected. The quick stage, which
# the CI runs on every push to a pull request, is ``pytest -m "not schwer"``; the whole suite is ``pytest``.
# The quick stage proves nothing about protection on its own: the heavy files hold the tests of shares,
# collections, marks and the K1 to K3a proofs. No test file is changed for this; ``tests/test_stages.py`` checks
# that every name is a file.
HEAVY = frozenset({
    "test_book_export", "test_book_length", "test_book_sources",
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
    "test_store_schema_concurrency", "test_topics_protection",
    # measured on the quick stage on 2026-12-17; moved with the owner's approval of that day (#207, Paket 4)
    "test_k3a_paging", "test_k3a_hidden_once", "test_k3a_key_checks", "test_k3a_collection_jobs",
    # new on this branch (#207), 5 seconds or more
    "test_hidden_wording_ways", "test_hidden_wording_visible", "test_hidden_wording_visible_deletion",
    "test_hidden_wording_edges", "test_cited_claim_repeats_hidden", "test_fresh_last_check",
    # new on this branch (#207, Paket 5), 5 seconds or more
    "test_p5_original_and_forms",
    # new on this branch (#207, Paket 9), 5 seconds or more
    "test_p9_hostile_article", "test_p9_fields", "test_p9_passage_marks", "test_p9_korrektur_artikel",
    "test_p9_korrektur_teilung", "test_p9_korrektur2_artikel", "test_p9_korrektur4",
    "test_p9_korrektur5_blockzitat",
    # new on this branch (#207, Paket 10), 5 seconds or more
    "test_p10_exportordner",
    # new on this branch (#207, Paket 11), 5 seconds or more
    "test_p11_index_kill", "test_p11_text_deletion_kill",
    # new on this branch (#207, Paket 12), 5 seconds or more
    "test_p12_wartezeit", "test_p12_wholeness", "test_p12_wholeness_kill", "test_p12_passing_on",
    # new on this branch (#207, Paket 13), 5 seconds or more
    "test_p13_claim_search_full", "test_p13_fts_trennschluessel_kill", "test_p13_fts_restsegmente_kill",
    "test_p13_alte_trennschluessel_kill", "test_p13_verdichten_kill",
    "test_package_hidden_places", "test_public_hidden_fields", "test_public_hidden_reports",
    "test_public_hidden_articles", "test_public_hidden_shares",
    # the start dialog and the practice store, 5 seconds or more
    "test_starter",
    # flowing text with locked quotes (ADR-082), 5 seconds or more
    "test_flowtext",
    # reading by a Claude session (ADR-083), 5 seconds or more
    "test_lesung", "test_lesung_redaktion",
    # the draft of a flowing text to a model (ADR-082), 5 seconds or more
    "test_flow_model_rule", "test_flow_roles",
    # the cost rule and the command line of a flowing text (ADR-082), 5 seconds or more
    "test_flow_cost", "test_flow_cli", "test_asking",
    # the page of an article, its package for the public site and the quote put into a text (ADR-082), 5 seconds or more
    "test_flow_article", "test_flow_editor", "test_flow_export", "test_flow_notes", "test_take_quote",
    # quotes at the notes, stage 2 (ADR-082), 5 seconds or more
    "test_flow_notes_guard", "test_flow_build",
    # new on the branch quellen/fragdenstaat, 5 seconds or more
    "test_flow_filing", "test_flow_dossier", "test_flow_check",
    # what the law said before, in a reading (ADR-083), 5 seconds or more
    "test_prior_law_reading",
    # book projects (ADR-082), 5 seconds or more
    "test_books",
})


def pytest_collection_modifyitems(items):
    for item in items:
        if Path(str(item.fspath)).stem in HEAVY:
            item.add_marker(pytest.mark.schwer)


# == Network guard and time limit of every test (K4 section 5.3; owner approval of 17.12.2026, #207 Paket 4) ======
# No test reaches the network: a connection or name lookup to anything but this machine (loopback, a Unix socket)
# fails the test. Tests that need a server start one on loopback; tests of acquisition use scripted transports.
# Child processes the tests start are not covered here; each has its own time limit where it is started.
_LOCAL_NAMES = {"localhost", "localhost.localdomain", "", None}


def _local(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host in _LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _guarded(real, describe):
    def guard(*args, **kwargs):
        target = describe(*args, **kwargs)
        if target is not None and not _local(target):
            pytest.fail(f"a test tried to reach the network ({real.__name__})")
        return real(*args, **kwargs)
    guard.__name__ = real.__name__
    return guard


def _address_of(sock, address, *_):
    if sock.family not in (socket.AF_INET, socket.AF_INET6):
        return None                                     # a Unix socket stays on this machine
    return address[0] if isinstance(address, tuple) else address


def _sent_to(sock, data, *rest):
    return _address_of(sock, rest[-1]) if rest else None


def pytest_configure(config):
    socket.socket.connect = _guarded(socket.socket.connect, _address_of)
    socket.socket.connect_ex = _guarded(socket.socket.connect_ex, _address_of)
    socket.socket.sendto = _guarded(socket.socket.sendto, _sent_to)
    socket.getaddrinfo = _guarded(socket.getaddrinfo, lambda host, *_, **__: host)


# A test (its set-up, call and tear-down each) that runs longer than this is stopped and fails. Above the longest
# test of the whole suite measured on 2026-12-17; ``OI_TEST_SECONDS`` sets another limit (0: none).
TEST_SECONDS = float(os.environ.get("OI_TEST_SECONDS", "600"))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    if not TEST_SECONDS or threading.current_thread() is not threading.main_thread():
        yield
        return

    def stop(*_):
        pytest.fail(f"the test ran longer than {TEST_SECONDS:g} seconds (OI_TEST_SECONDS)", pytrace=True)
    before = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, TEST_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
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

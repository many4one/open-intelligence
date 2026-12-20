"""Paket 13 (#207), einstieg-abruf-3: every retrieval ends, also on a faulty answer of the remote side, and says
why it ended early; ``--match-only`` never goes to the network.

All answers are scripted (no network). The slow-server tests run a server on this machine (loopback only)."""

import ast
import json
from pathlib import Path
import socket
import threading
import time
import urllib.parse

import pytest

from open_intelligence.acquisition import caselaw, cli as acq_cli, dip, gleif, http, lda, lobbyregister
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.http import FailureKind, Fetcher, FetchError, FetchPolicy

SRC = Path(__file__).resolve().parents[1] / "src/open_intelligence/acquisition"
NEURIS = caselaw.NEURIS_BASE


class Endless:
    """A transport that answers every request with ``page(n)``, n counting the requests; it never stops by itself."""

    def __init__(self, page, *, give_up=500):
        self.page, self.calls, self.give_up = page, [], give_up

    def __call__(self, url, headers, timeout):
        from conftest import FakeResponse
        self.calls.append(url)
        if len(self.calls) > self.give_up:   # the test's own stop: reaching it means the connector would not end
            raise AssertionError("the connector did not stop paging")
        return FakeResponse(200, json.dumps(self.page(len(self.calls))).encode(), {"Content-Type": "application/json"})


def fetcher(transport, host):
    return Fetcher(FetchPolicy(allowed_hosts=frozenset({host}), min_interval=0, max_retries=0),
                   transport=transport, sleep=lambda s: None)


# -- NeuRIS: endless pagination, repeating cursor, malformed pages ---------------------------------------------------

def _invalid_member_page(n):
    return {"totalItems": 5, "member": [{"item": {"documentNumber": "not-valid"}}],
            "view": {"next": f"/v1/rechtsprechung?pageIndex={n}&size=5"}}


def test_neuris_ends_at_its_page_limit_and_says_so():
    """Today: a server whose members never validate and that always names a next page is followed without end."""
    transport = Endless(_invalid_member_page)
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    assert connector.search(court="BGH", max_results=5) == []
    assert len(transport.calls) == caselaw.MAX_PAGES
    assert f"stopped after {caselaw.MAX_PAGES} pages" in connector.stats[-1]


def test_neuris_stops_when_the_service_names_a_page_it_already_sent():
    same = {"totalItems": 5, "member": [], "view": {"next": "/v1/rechtsprechung?pageIndex=1&size=5"}}
    transport = Endless(lambda n: same)
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    assert connector.search(court="BGH", max_results=5) == []
    assert len(transport.calls) == 2
    assert "already sent" in connector.stats[-1]


def test_neuris_stops_on_a_cycle_of_two_pages():
    pages = {1: "/v1/rechtsprechung?pageIndex=1&size=5", 0: "/v1/rechtsprechung?pageIndex=2&size=5"}
    transport = Endless(lambda n: {"member": [], "view": {"next": pages[n % 2]}})
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    connector.search(court="BGH", max_results=5)
    assert len(transport.calls) == 3 and "already sent" in connector.stats[-1]


def test_neuris_after_an_empty_or_filtered_page_still_continues():
    """Kept as today: a page with no usable member does not end the search; the next page is read."""
    good = {"item": {"documentNumber": "KORE600092017", "headline": "x"}}
    answers = {1: {"member": [], "view": {"next": "/v1/rechtsprechung?pageIndex=1&size=1"}},
               2: {"member": [{"item": {"documentNumber": "bad"}}],
                   "view": {"next": "/v1/rechtsprechung?pageIndex=2&size=1"}},
               3: {"member": [good]}}
    transport = Endless(lambda n: answers[n])
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    assert [d.record_id for d in connector.search(court="BGH", max_results=1)] == ["KORE600092017"]
    assert len(transport.calls) == 3 and "stopped" not in connector.stats[-1]


@pytest.mark.parametrize("page", [
    {"member": [{"item": {"documentNumber": "KORE600092017"}, "textMatches": 7}]},
    {"member": [{"item": {"documentNumber": "KORE600092017", "fileNumbers": 3}}]},
    {"member": [{"item": {"documentNumber": "KORE600092017", "decisionDate": 20240101}}]},
    {"member": [], "view": ["not", "a", "dict"]},
    {"member": [], "view": "/v1/rechtsprechung?pageIndex=1"},
], ids=["textMatches-number", "fileNumbers-number", "decisionDate-number", "view-list", "view-string"])
def test_neuris_a_malformed_page_does_not_crash_the_search(page):
    """Today each of these ends in a Python error (TypeError/AttributeError) instead of a result or a message."""
    transport = Endless(lambda n: page, give_up=1)
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    connector.search(court="BGH", max_results=5)
    assert len(transport.calls) == 1


@pytest.mark.parametrize("field,value", [("textMatches", 7), ("textMatches", "Treffer"), ("fileNumbers", 3),
                                         ("fileNumbers", "XI ZR 1/20"), ("decisionDate", 20240101)])
def test_neuris_a_field_in_the_wrong_format_is_passed_over(field, value):
    """The decision is still found; only the field in the wrong format is left out (not read as something else)."""
    item = {"documentNumber": "KORE600092017", "headline": "Urteil"}
    member = {"item": item}
    if field == "textMatches":
        member["textMatches"] = value
    else:
        item[field] = value
    transport = Endless(lambda n: {"member": [member]}, give_up=1)
    connector = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de"))
    [found] = connector.search(court="BGH", max_results=5)
    assert found.record_id == "KORE600092017"
    assert "decision_date" not in found.dates
    assert not found.provider_matches
    assert not found.metadata.get("file_numbers")


@pytest.mark.parametrize("page", [{"no": "member"}, {"member": "x"}, [1, 2]])
def test_neuris_a_page_without_members_is_an_invalid_answer(page):
    connector = caselaw.NeurisConnector(fetcher(Endless(lambda n: page, give_up=1),
                                                "testphase.rechtsinformationen.bund.de"))
    with pytest.raises(InvalidResponse):
        connector.search(court="BGH")


def test_caselaw_search_names_the_page_limit_in_its_notes(monkeypatch, tmp_path, capsys):
    transport = Endless(_invalid_member_page)
    monkeypatch.setattr(acq_cli, "TRANSPORT", transport)
    code = acq_cli.main(["caselaw", "search", "--court", "BGH", "--json", "--actor", "t", "--store",
                         str(tmp_path / "store")])
    report = json.loads(capsys.readouterr().out)
    assert len(transport.calls) == caselaw.MAX_PAGES
    assert any(f"stopped after {caselaw.MAX_PAGES} pages" in n for n in report["notes"])
    assert code != 0   # nothing found; the run still ends


# -- the other paging connectors end too (pins today's behaviour) ----------------------------------------------------

def test_dip_ends_on_endless_and_repeating_cursors():
    endless = Endless(lambda n: {"numFound": 10**6, "documents": [{"id": "x"}], "cursor": f"c{n}"})
    dip.DIPConnector(fetcher(endless, "search.dip.bundestag.de"), "K" * 40)._list("/drucksache", [], 5)
    assert len(endless.calls) == dip.MAX_PAGES
    repeating = Endless(lambda n: {"numFound": 10**6, "documents": [{"id": "x"}], "cursor": "same"})
    dip.DIPConnector(fetcher(repeating, "search.dip.bundestag.de"), "K" * 40)._list("/drucksache", [], 5)
    assert len(repeating.calls) == 2


def test_lobbyregister_ends_on_endless_and_repeating_cursors():
    endless = Endless(lambda n: {"results": [{"registerNumber": "bad"}], "cursor": f"c{n}"})
    connector = lobbyregister.LobbyregisterConnector(fetcher(endless, "api.lobbyregister.bundestag.de"), "k")
    connector.search("Bank", limit=5)
    assert len(endless.calls) == lobbyregister.MAX_PAGES


def test_lda_ends_on_an_endless_next_link():
    endless = Endless(lambda n: {"count": 10**6, "results": [], "next": lda.API + f"filings/?page={n + 1}"})
    lda.LDAConnector(fetcher(endless, urllib.parse.urlsplit(lda.API).hostname), "k")._list(
        "filings", {"filing_year": 2024}, 5)
    assert len(endless.calls) == lda.MAX_PAGES


def test_gleif_ends_on_endless_full_pages():
    record = {"id": "x", "attributes": {}}
    endless = Endless(lambda n: {"data": [record] * gleif.PAGE_SIZE, "meta": {"pagination": {"total": 10**6}}},
                      give_up=1000)
    try:
        gleif.GLEIFConnector(fetcher(endless, urllib.parse.urlsplit(gleif.BASE).hostname)).search(
            "Bank", max_results=10**6)
    except Exception:
        pass   # what a record says does not matter here; only that the loop ends
    assert len(endless.calls) <= 2 * gleif.MAX_PAGES


def test_every_paging_loop_of_a_connector_names_a_page_limit():
    """A ``while`` loop in a connector or case module that requests from the remote side must name MAX_PAGES."""
    unbounded, paging = [], []
    for path in sorted([*SRC.glob("*.py"), *(SRC.parent / "cases").glob("*.py")]):
        if path.name in ("http.py", "robots.py"):
            continue   # http.py bounds attempts and redirects itself (tested in test_acquisition_http.py)
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.While):
                continue
            text = ast.unparse(node)
            requests = any(word in text for word in ("fetcher.get", "self._get(", "json_body(", "_json("))
            if requests:
                paging.append(path.name)
                if "MAX_PAGES" not in text:
                    unbounded.append(f"{path.name}:{node.lineno}")
    assert unbounded == []
    # not vacuous: the paging loops known today are found by the test
    assert {"caselaw.py", "dip.py", "gleif.py", "lda.py", "lobbyregister.py"} <= set(paging)


# -- a slow server: one attempt ends at its deadline --------------------------------------------------------------

def test_a_slow_body_ends_at_the_deadline_and_is_not_retried(acquisition_helpers):
    R = acquisition_helpers["FakeResponse"]
    now = [0.0]

    class Slow(R):
        def read(self, size):
            now[0] += 60.0   # each chunk arrives just inside ``timeout``
            return b"x"

    calls = []

    def transport(url, headers, timeout):
        calls.append(url)
        return Slow(200, b"", {"Content-Type": "text/plain"}, announce=False)

    f = Fetcher(FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), max_bytes=10**9, min_interval=0,
                            max_retries=3), transport=transport, sleep=lambda s: None, clock=lambda: now[0])
    with pytest.raises(FetchError) as error:
        f.get("https://api.example.org/slow")
    assert error.value.kind is FailureKind.INTERRUPTED and "longer than" in error.value.detail
    assert len(calls) == 1 and now[0] <= http.ATTEMPT_DEADLINE + 120


def test_a_deadline_while_connecting_is_not_retried():
    calls = []

    def transport(url, headers, timeout):
        calls.append(url)
        raise http.DeadlineExceeded("the answer took longer than 900 s")

    f = Fetcher(FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), min_interval=0, max_retries=3),
                transport=transport, sleep=lambda s: None)
    with pytest.raises(FetchError) as error:
        f.get("https://api.example.org/slow")
    assert error.value.kind is FailureKind.UNAVAILABLE and "not retried" in error.value.detail
    assert len(calls) == 1


class _Raw:
    """What urllib hands back: a body read in pieces; ``after`` runs once the first piece is read."""

    def __init__(self, pieces, after=None):
        import email.message
        self.pieces, self.after, self.headers, self.status = list(pieces), after, email.message.Message(), 200

    def read(self, size):
        if not self.pieces and self.after is not None:   # the socket is shut now: the read ends as at the end
            self.after()
            self.after = None
        return self.pieces.pop(0) if self.pieces else b""

    def close(self):
        pass


def test_a_body_cut_short_at_the_deadline_is_never_taken_as_complete():
    """The socket shut at the deadline ends the read like a regular end of the body (no Content-Length): the
    response says the deadline passed instead of handing back what came so far as the whole original."""
    watch = http._Watch(1000.0)
    try:
        raw = _Raw([b"<xml>first half"], after=watch._expire)   # the deadline passes during the second read
        calls = []

        def transport(url, headers, timeout):
            calls.append(url)
            return http._UrllibResponse(raw, 200, watch)

        f = Fetcher(FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), min_interval=0, max_retries=3),
                    transport=transport, sleep=lambda s: None)
        with pytest.raises(FetchError) as error:
            f.get("https://api.example.org/doc.xml")
        assert error.value.kind is FailureKind.INTERRUPTED and "longer than" in error.value.detail
        assert len(calls) == 1
    finally:
        watch.cancel()


def test_a_read_that_fails_because_the_socket_was_shut_names_the_deadline():
    watch = http._Watch(1000.0)

    class Broken(_Raw):
        def read(self, size):
            watch._expire()
            raise OSError("socket shut")
    try:
        with pytest.raises(http.DeadlineExceeded):
            http._UrllibResponse(Broken([]), 200, watch).read(10)
    finally:
        watch.cancel()


class _Dripping:
    """A server on this machine: answers headers (or not) and then sends one byte every ``every`` seconds."""

    def __init__(self, *, headers=True, every=0.05, status=True):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port, self.headers, self.every, self.stop = self.sock.getsockname()[1], headers, every, threading.Event()
        self.status = status
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        try:
            conn, _ = self.sock.accept()
        except OSError:
            return
        conn.recv(65536)
        try:
            if self.headers:
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n")
                while not self.stop.is_set():
                    conn.sendall(b"1\r\nx\r\n")
                    time.sleep(self.every)
            else:
                if self.status:
                    conn.sendall(b"HTTP/1.1 200 OK\r\n")
                while not self.stop.is_set():
                    conn.sendall(b"X")
                    time.sleep(self.every)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.stop.set()
        self.sock.close()


@pytest.mark.parametrize("headers,status", [(True, True), (False, True), (False, False)],
                         ids=["slow-body", "slow-headers", "slow-status-line"])
def test_the_real_transport_ends_a_dripping_server_at_the_deadline(monkeypatch, headers, status):
    monkeypatch.setattr(http, "ATTEMPT_DEADLINE", 1.0)
    server = _Dripping(headers=headers, status=status)
    outcome = {}

    def client():
        started = time.monotonic()
        try:
            response = http.urllib_transport(f"http://127.0.0.1:{server.port}/", {}, 5.0)
            try:
                while response.read(65536):
                    pass
            finally:
                response.close()
            outcome["end"] = "complete"
        except BaseException as error:   # noqa: BLE001 - the test looks at what ended the read
            outcome["end"] = error
        outcome["seconds"] = time.monotonic() - started

    reader = threading.Thread(target=client, daemon=True)
    reader.start()
    reader.join(6.0)
    ended = not reader.is_alive()
    server.close()   # ends the server, and so a read the deadline did not end
    assert ended, "the read was still running after 6 s"
    assert isinstance(outcome["end"], http.DeadlineExceeded) and outcome["seconds"] < 4.0


def test_the_https_path_of_the_real_transport_is_watched_too(monkeypatch):
    """Every real request goes over HTTPS (check_url): the deadline is wired into the HTTPS handler as well. The
    HTTPS connection connects like a plain one here, so no certificate is needed; the wiring is what is tested."""
    import http.client as http_client
    monkeypatch.setattr(http, "ATTEMPT_DEADLINE", 1.0)
    monkeypatch.setattr(http_client.HTTPSConnection, "connect", http_client.HTTPConnection.connect)
    server = _Dripping(headers=True)
    outcome = {}

    def client():
        try:
            response = http.urllib_transport(f"https://127.0.0.1:{server.port}/", {}, 5.0)
            try:
                while response.read(65536):
                    pass
            finally:
                response.close()
            outcome["end"] = "complete"
        except BaseException as error:   # noqa: BLE001 - the test looks at what ended the read
            outcome["end"] = error

    reader = threading.Thread(target=client, daemon=True)
    reader.start()
    reader.join(6.0)
    ended = not reader.is_alive()
    server.close()
    assert ended, "the read over the HTTPS path was still running after 6 s"
    assert isinstance(outcome["end"], http.DeadlineExceeded)


def test_a_socket_attached_after_the_deadline_is_shut_at_once():
    """The deadline can pass while the name is resolved or TLS is set up: the socket is shut as soon as it comes, in
    both directions. No read waits: what had already arrived may still be read (Linux hands it out, macOS drops it),
    then the read ends with the end of the stream, never with a timeout; writing fails and the other side reads
    the end."""
    watch = http._Watch(1000)
    try:
        watch._expire()
        ours, theirs = socket.socketpair()
        try:
            theirs.sendall(b"noch etwas")
            watch.attach(ours)
            ours.settimeout(0.5)
            read = b""
            for _ in range(len(b"noch etwas") + 1):     # at most one read per byte, then the end must have come
                part = ours.recv(100)                   # socket.timeout here would be a read that waits
                if part == b"":
                    break
                read += part
            else:
                pytest.fail("the shut socket did not end its stream")
            assert b"noch etwas".startswith(read)       # only what had arrived before, nothing after
            with pytest.raises(OSError):
                ours.sendall(b"x")                      # shut for writing too
            theirs.settimeout(0.5)
            assert theirs.recv(100) == b""              # and the other side reads the end
        finally:
            ours.close()
            theirs.close()
    finally:
        watch.cancel()


def test_closing_a_quick_answer_ends_its_deadline_timer(monkeypatch):
    """A quick answer arrives whole, and closing it stops the timer (no thread waits out the deadline)."""
    body = b"y" * 300000
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)

    def serve():
        conn, _ = sock.accept()
        conn.recv(65536)
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n\r\n" % len(body) + body)
        conn.close()
    threading.Thread(target=serve, daemon=True).start()
    watches = []

    class Recorded(http._Watch):
        def __init__(self, seconds):
            super().__init__(seconds)
            watches.append(self)
    monkeypatch.setattr(http, "_Watch", Recorded)
    try:
        response = http.urllib_transport(f"http://127.0.0.1:{sock.getsockname()[1]}/", {}, 5.0)
        got = b""
        while chunk := response.read(65536):
            got += chunk
        response.close()
    finally:
        sock.close()
    assert got == body
    [watch] = watches
    watch._timer.join(2.0)
    assert not watch._timer.is_alive() and not watch.expired.is_set()


@pytest.mark.parametrize("field", ["courtName", "courtType", "judicialBody", "location", "documentType", "ecli"])
@pytest.mark.parametrize("value", [["U"], {"x": 1}, 5])
def test_neuris_a_text_field_in_another_format_is_passed_over_and_the_search_prints(monkeypatch, tmp_path, capsys,
                                                                                    field, value):
    item = {"documentNumber": "KORE600092017", "headline": "Urteil", field: value}
    transport = Endless(lambda n: {"member": [{"item": item}]}, give_up=50)
    [found] = caselaw.NeurisConnector(fetcher(transport, "testphase.rechtsinformationen.bund.de")).search(
        court="BGH", max_results=5)
    assert all(isinstance(v, str) for k, v in found.metadata.items() if k != "file_numbers")
    monkeypatch.setattr(acq_cli, "TRANSPORT", Endless(lambda n: {"member": [{"item": item}]}, give_up=50))
    code = acq_cli.main(["caselaw", "search", "--court", "BGH", "--actor", "t", "--store", str(tmp_path / "s")])
    assert code == 0 and "KORE600092017" in capsys.readouterr().out


# -- --match-only never goes to the network ----------------------------------------------------------------------

@pytest.fixture
def case_root(tmp_path):
    from open_intelligence.data.scope import WorkspaceRegistry
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    return root


@pytest.mark.parametrize("command,url", [
    ("consultation", "https://www.bundesfinanzministerium.de/Content/DE/x/0-Gesetz.html"),
    ("hearing", "https://www.bundestag.de/ausschuesse/a07_finanzen/anhoerungen/123"),
])
def test_match_only_with_a_page_makes_no_request(monkeypatch, case_root, capsys, command, url):
    from open_intelligence.cases import cli as case_cli
    requests = []

    def no_network(url, headers, timeout):
        requests.append(url)
        raise AssertionError("--match-only made a request")
    monkeypatch.setattr(case_cli, "TRANSPORT", no_network)

    def cli(*argv):
        return case_cli.main([*argv, "--actor", "tester", "--store", str(case_root), "--workspace", "fall"])
    assert cli("create", "f", "--title", "T") == 0
    capsys.readouterr()
    assert cli(command, "f", url, "--match-only") == 0
    assert requests == []
    assert "--match-only: the page is not fetched" in capsys.readouterr().err


# -- einstieg-abruf-5 (the message only): a replaced damaged copy is named ---------------------------------------

def test_a_replaced_damaged_copy_is_named_after_a_collection(monkeypatch, tmp_path, capsys, fake_transport,
                                                            acquisition_helpers):
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_acquisition_documents import FIX, neuris_routes
    import test_acquisition_documents as tad
    monkeypatch.setattr(tad, "FakeResponse", acquisition_helpers["FakeResponse"])
    neuris_routes(fake_transport)
    monkeypatch.setattr(acq_cli, "TRANSPORT", fake_transport)
    store = tmp_path / "store"
    argv = ["caselaw", "acquire", "Cum-Cum", "--actor", "t", "--store", str(store)]
    assert acq_cli.main(argv) == 0
    capsys.readouterr()
    xml = (FIX / "neuris/KORE600092017.xml").read_bytes()
    damaged = [p for p in (store / "objects").rglob("*") if p.is_file() and p.read_bytes() == xml]
    assert len(damaged) == 1
    damaged[0].chmod(0o644)
    damaged[0].write_bytes(b"x" + xml[1:])
    assert acq_cli.main(argv) == 0
    out = capsys.readouterr().out
    assert out.count("[replaced a stored copy that had failed verification]") == 1


def test_a_replaced_copy_in_a_case_collection_is_noted_without_a_title():
    """The original may be blocked here (Paket 8): the note names no title, no label and no SHA-256."""
    from types import SimpleNamespace
    from open_intelligence.cases.intake import Intake
    intake = Intake(None, "f", authority=None, actor="tester")
    secret = "Geheimer Titel des Originals"
    outcome = SimpleNamespace(item=SimpleNamespace(title=secret),
                              parts=[{"record_kind": "decision-xml", "status": "stored", "sha256": "a" * 64,
                                      "repaired": True},
                                     {"record_kind": "metadata", "status": "already_stored", "sha256": "b" * 64}])
    intake.stored([outcome])
    assert intake.report.notes == ["a stored copy that had failed verification was replaced by the fresh download"]
    assert not any(secret in n or "a" * 16 in n for n in intake.report.notes + intake.report.problems)


def test_no_replacement_no_note():
    from types import SimpleNamespace
    from open_intelligence.cases.intake import Intake
    intake = Intake(None, "f", authority=None, actor="tester")
    intake.stored([SimpleNamespace(item=SimpleNamespace(title="T"),
                                   parts=[{"record_kind": "x", "status": "stored", "sha256": "a" * 64}])])
    assert intake.report.notes == []

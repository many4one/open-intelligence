"""Paket 5, abdeckung-9: a compressed response is refused, not stored as the original.

The fetcher asks for ``Accept-Encoding: identity`` so the stored bytes are exactly what the source
serves. A server that compresses anyway would otherwise have its gzip bytes stored and hashed as the
document (and a gzip-compressed robots.txt read as "no rules").
"""

import gzip

import pytest

from open_intelligence.acquisition import ministry_consultation as mc
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher, FetchPolicy

URL = "https://api.example.org/a"


def fetcher(transport):
    return Fetcher(FetchPolicy(allowed_hosts=frozenset({"api.example.org", "www.example.org"}), max_retries=2,
                               min_interval=0, backoff=1), transport=transport, sleep=lambda s: None)


@pytest.mark.parametrize("encoding", ["gzip", "br", "deflate", "x-gzip", "GZIP", "identity, gzip"])
def test_a_compressed_response_is_refused_without_retry(encoding, acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    body = gzip.compress(b"<html><body>Text</body></html>")
    transport = T({URL: [R(200, body, {"Content-Type": "text/html", "Content-Encoding": encoding})] * 3})
    with pytest.raises(FetchError) as error:
        fetcher(transport).get(URL)
    assert error.value.kind is FailureKind.HTTP_ERROR and error.value.status == 200
    assert "content-encoding" in error.value.detail.lower()
    assert len(transport.calls) == 1


@pytest.mark.parametrize("headers", [{}, {"Content-Encoding": "identity"}, {"Content-Encoding": " Identity "}])
def test_an_uncompressed_response_is_still_returned(headers, acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({URL: [R(200, b"plain", {"Content-Type": "text/plain", **headers})]})
    assert fetcher(transport).get(URL).body == b"plain"


def test_a_compressed_robots_txt_counts_as_unreadable(acquisition_helpers):
    """A gzip robots.txt is not read as an empty file that allows everything."""
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    robots_txt = gzip.compress(b"User-agent: *\nDisallow: /\n")
    transport = T({"https://www.example.org/robots.txt":
                   [R(200, robots_txt, {"Content-Type": "text/plain", "Content-Encoding": "gzip"})]})
    connector = mc.ConsultationConnector(fetcher(transport))
    assert connector.rules("https://www.example.org/seite.html").unreachable
    assert not connector.allowed("https://www.example.org/seite.html")


class _Socket:
    def __init__(self, data: bytes):
        self.data = data

    def makefile(self, mode, *args, **kwargs):
        import io
        return io.BytesIO(self.data)


def _parsed(head: bytes, body: bytes):
    import http.client
    from open_intelligence.acquisition.http import _UrllibResponse
    raw = http.client.HTTPResponse(_Socket(head + b"Content-Length: %d\r\n\r\n" % len(body) + body))
    raw.begin()
    return _UrllibResponse(raw, raw.status)


def test_a_repeated_content_encoding_keeps_all_its_values():
    """Two header lines (gzip, then identity) mean gzip, identity: the compression is not hidden by the last line."""
    response = _parsed(b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\nContent-Encoding: identity\r\n", b"x")
    assert response.headers["content-encoding"] == "gzip, identity"


def test_a_compressed_response_with_a_repeated_header_is_refused(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    body = gzip.compress(b"Text")
    transport = T({URL: [R(200, body, {"Content-Type": "text/plain", "Content-Encoding": "gzip, identity"})]})
    with pytest.raises(FetchError):
        fetcher(transport).get(URL)
    transport = T({URL: [R(200, b"plain", {"Content-Type": "text/plain", "Content-Encoding": "identity, identity"})]})
    assert fetcher(transport).get(URL).body == b"plain"


def test_other_repeated_headers_keep_their_last_value():
    """Only Content-Encoding is joined: a repeated Content-Length, Retry-After or Location stays one value."""
    response = _parsed(b"HTTP/1.1 302 Found\r\nLocation: https://a.de/one\r\nLocation: https://b.de/two\r\n"
                       b"Retry-After: 3600\r\nRetry-After: 3600\r\n", b"")
    assert response.headers["location"] == "https://b.de/two"
    assert response.headers["retry-after"] == "3600"
    assert "content-encoding" not in response.headers


def test_a_cut_off_body_with_a_repeated_content_length_is_still_noticed(acquisition_helpers):
    import http.client
    from open_intelligence.acquisition.http import _UrllibResponse
    raw = http.client.HTTPResponse(_Socket(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 10\r\n"
                                           b"Content-Length: 10\r\n\r\nabc"))
    raw.begin()
    response = _UrllibResponse(raw, raw.status)
    with pytest.raises(FetchError) as error:
        fetcher(lambda url, headers, timeout: response).get(URL)
    assert error.value.kind is FailureKind.INTERRUPTED

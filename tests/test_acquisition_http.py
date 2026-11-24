from hashlib import sha256
import json

import pytest

from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher, FetchPolicy

HOST = "https://api.example.org"


def fetcher(transport, sleeps, **policy):
    clock = iter(range(0, 10_000))
    settings = dict(allowed_hosts=frozenset({"api.example.org", "files.example.org"}), max_bytes=1000,
                    max_retries=2, min_interval=0, backoff=1, max_backoff=30)
    settings.update(policy)
    return Fetcher(FetchPolicy(**settings), transport=transport, sleep=sleeps.append,
                   monotonic=lambda: next(clock), wall=lambda: 1_700_000_000)


def test_success_records_hash_metadata_and_no_request_headers(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    body = b'{"ok": true}'
    transport = T({HOST + "/a": [R(200, body, {"Content-Type": "application/json", "Set-Cookie": "x"})]})
    result = fetcher(transport, []).get(HOST + "/a", headers={"User-Agent": "Org admin@example.org"})
    assert result.body == body and result.sha256 == sha256(body).hexdigest() and result.byte_length == len(body)
    assert result.status == 200 and result.attempts == 1 and result.content_type == "application/json"
    assert result.retrieved_at.startswith("2023-11-14T22:13:20")
    assert "set-cookie" not in result.headers and "admin@example.org" not in json.dumps(result.headers)
    assert transport.calls[0][1]["User-Agent"] == "Org admin@example.org"
    assert transport.calls[0][1]["Accept-Encoding"] == "identity"


@pytest.mark.parametrize("url", [
    "http://api.example.org/a", "https://evil.example.com/a", "https://api.example.org:8443/a",
    "https://user:pw@api.example.org/a", "file:///etc/passwd", "https://169.254.169.254/latest",
    "https://api.example.org.evil.com/a", "not a url",
])
def test_unsafe_destinations_are_blocked_without_a_request(url, acquisition_helpers):
    transport = acquisition_helpers["FakeTransport"]()
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(url)
    assert error.value.kind is FailureKind.BLOCKED_DESTINATION and transport.calls == []


def test_redirect_to_allowed_host_is_followed_and_recorded(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(301, b"", {"Location": "https://files.example.org/b"})],
                   "https://files.example.org/b": [R(200, b"data")]})
    result = fetcher(transport, []).get(HOST + "/a")
    assert result.final_url == "https://files.example.org/b" and result.redirects == ("https://files.example.org/b",)
    assert result.requested_url == HOST + "/a" and result.body == b"data"


CREDENTIALS = {"Authorization": "ApiKey SECRET-1", "cookie": "session=SECRET-2", "X-API-Key": "SECRET-3",
               "Proxy-Authorization": "Basic SECRET-4", "Api-Key": "SECRET-5"}


def test_credentials_are_not_forwarded_to_another_allowed_host(acquisition_helpers):
    """Redirect api -> files -> api: credentials only on the first request, never restored."""
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(302, b"", {"Location": "https://files.example.org/b"})],
                   "https://files.example.org/b": [R(307, b"", {"Location": HOST + "/c"})],
                   HOST + "/c": [R(200, b"data")]})
    result = fetcher(transport, []).get(HOST + "/a", headers={**CREDENTIALS, "User-Agent": "Org", "Accept": "x/y"})
    assert result.body == b"data" and len(transport.calls) == 3
    first, second, third = (headers for _, headers in transport.calls)
    assert all(first[k] == v for k, v in CREDENTIALS.items())
    for later in (second, third):
        assert "SECRET" not in json.dumps(later)
        assert later["User-Agent"] == "Org" and later["Accept"] == "x/y"  # non-credential headers are kept


def test_credentials_are_kept_on_a_same_host_redirect(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(301, b"", {"Location": "/v2/a"})], HOST + "/v2/a": [R(200, b"ok")]})
    fetcher(transport, []).get(HOST + "/a", headers={"Authorization": "Token SECRET"})
    assert [h.get("Authorization") for _, h in transport.calls] == ["Token SECRET", "Token SECRET"]


def test_refusal_after_withheld_credentials_says_why(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(302, b"", {"Location": "https://files.example.org/b"})],
                   "https://files.example.org/b": [R(401, b"no")]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a", headers={"Authorization": "ApiKey SECRET"})
    assert error.value.kind is FailureKind.FORBIDDEN and "not forwarded to another host" in str(error.value)
    assert "SECRET" not in str(error.value) and "Authorization" not in transport.calls[1][1]


@pytest.mark.parametrize("location", ["https://evil.example.com/x", "http://files.example.org/x",
                                      "https://169.254.169.254/", "//evil.example.com/x"])
def test_unsafe_redirect_is_refused(location, acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(302, b"", {"Location": location})]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a")
    assert error.value.kind is FailureKind.UNSAFE_REDIRECT and transport.urls() == [HOST + "/a"]


def test_redirect_loop_is_bounded(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(302, b"", {"Location": "/a"})]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, [], max_redirects=2).get(HOST + "/a")
    assert error.value.kind is FailureKind.TOO_MANY_REDIRECTS and len(transport.calls) == 3


def test_a_caller_clears_each_redirect_target_before_it_is_requested(acquisition_helpers):
    """``before_redirect`` sees every validated target first; what it raises ends the fetch."""
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]

    def routes():
        return {HOST + "/a": [R(301, b"", {"Location": "https://files.example.org/b"})],
                "https://files.example.org/b": [R(302, b"", {"Location": "/c"})],
                "https://files.example.org/c": [R(200, b"data")]}
    seen = []
    result = fetcher(T(routes()), []).get(HOST + "/a", before_redirect=seen.append)
    assert seen == ["https://files.example.org/b", "https://files.example.org/c"] and result.body == b"data"

    def refuse(url):
        raise ValueError(f"excluded: {url}")
    transport = T(routes())
    with pytest.raises(ValueError, match="excluded: https://files.example.org/b"):
        fetcher(transport, []).get(HOST + "/a", before_redirect=refuse)
    assert transport.urls() == [HOST + "/a"]                       # the target was not requested

    seen = []                                                      # an unsafe target is refused before
    transport = T({HOST + "/a": [R(302, b"", {"Location": "https://evil.example.com/x"})]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a", before_redirect=seen.append)
    assert error.value.kind is FailureKind.UNSAFE_REDIRECT and seen == []


@pytest.mark.parametrize("status,kind", [(404, FailureKind.NOT_FOUND), (403, FailureKind.FORBIDDEN),
                                         (401, FailureKind.FORBIDDEN), (418, FailureKind.HTTP_ERROR)])
def test_non_retryable_statuses_fail_once(status, kind, acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(status, b"no")]})
    sleeps = []
    with pytest.raises(FetchError) as error:
        fetcher(transport, sleeps).get(HOST + "/a")
    assert error.value.kind is kind and error.value.status == status
    assert len(transport.calls) == 1 and sleeps == []


def test_rate_limit_honors_retry_after_then_succeeds(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(429, b"", {"Retry-After": "7"}), R(200, b"ok")]})
    sleeps = []
    result = fetcher(transport, sleeps).get(HOST + "/a")
    assert result.body == b"ok" and result.attempts == 2 and sleeps == [7]


def test_rate_limit_exhausts_bounded_retries(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(429, b"")]})
    sleeps = []
    with pytest.raises(FetchError) as error:
        fetcher(transport, sleeps).get(HOST + "/a")
    assert error.value.kind is FailureKind.RATE_LIMITED and error.value.attempts == 3
    assert sleeps == [1, 2]  # exponential backoff, max_retries=2


def test_excessive_retry_after_is_not_waited_for(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(503, b"", {"Retry-After": "3600"})]})
    sleeps = []
    with pytest.raises(FetchError) as error:
        fetcher(transport, sleeps).get(HOST + "/a")
    assert error.value.kind is FailureKind.UNAVAILABLE and "not waiting" in error.value.detail
    assert sleeps == [] and len(transport.calls) == 1


def test_server_errors_and_timeouts_are_retried(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(502, b""), TimeoutError("connect timeout"), R(200, b"fine")]})
    result = fetcher(transport, []).get(HOST + "/a")
    assert result.body == b"fine" and result.attempts == 3


def test_persistent_timeouts_report_provider_unavailable(acquisition_helpers):
    T = acquisition_helpers["FakeTransport"]
    transport = T({HOST + "/a": [TimeoutError("timeout")]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a")
    assert error.value.kind is FailureKind.UNAVAILABLE and error.value.attempts == 3


def test_announced_oversize_is_refused_before_reading(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    response = R(200, b"x" * 10, {"Content-Length": "5000"})
    transport = T({HOST + "/a": [response]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a")
    assert error.value.kind is FailureKind.TOO_LARGE and response._position == 0 and response.closed
    assert len(transport.calls) == 1  # never retried


def test_streamed_oversize_without_length_is_refused(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(200, b"x" * 70_000, announce=False)]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, [], max_bytes=65_536).get(HOST + "/a")
    assert error.value.kind is FailureKind.TOO_LARGE


def test_truncated_body_is_retried_and_reported_as_interrupted(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(200, b"abc", {"Content-Length": "10"})]})
    with pytest.raises(FetchError) as error:
        fetcher(transport, []).get(HOST + "/a")
    assert error.value.kind is FailureKind.INTERRUPTED and error.value.attempts == 3


def test_read_failure_mid_body_then_success(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    body = b"y" * 200_000
    transport = T({HOST + "/a": [R(200, body, fail_read=65_536), R(200, body)]})
    result = fetcher(transport, [], max_bytes=300_000).get(HOST + "/a")
    assert result.byte_length == len(body) and result.attempts == 2


def test_requests_to_one_host_are_spaced(acquisition_helpers):
    T, R = acquisition_helpers["FakeTransport"], acquisition_helpers["FakeResponse"]
    transport = T({HOST + "/a": [R(200, b"1")], HOST + "/b": [R(200, b"2")]})
    sleeps = []
    times = iter([0.0, 0.2, 0.2])
    f = Fetcher(FetchPolicy(allowed_hosts=frozenset({"api.example.org"}), min_interval=1.0),
                transport=transport, sleep=sleeps.append, monotonic=lambda: next(times))
    f.get(HOST + "/a")
    f.get(HOST + "/b")
    assert sleeps == [pytest.approx(0.8)]


def test_invalid_policy_is_rejected():
    with pytest.raises(ValueError):
        FetchPolicy(allowed_hosts=frozenset())
    with pytest.raises(ValueError):
        FetchPolicy(allowed_hosts=frozenset({"API.example.org"}))

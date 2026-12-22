"""Shared, provider-independent HTTPS fetcher.

Responsibilities: destination allowlist (SSRF protection), manual and validated
redirects, timeouts, bounded retries with backoff, per-host rate limiting,
bounded streaming reads, SHA-256 and retrieval metadata. Provider-specific
headers (for example a declared User-Agent) are supplied by the connector.
Request headers are never logged or returned.

A caller can pass ``before_redirect`` to ``Fetcher.get``: it is called with each
validated redirect target before that address is requested (a connector checks the
target site's robots.txt there); whatever it raises ends the fetch.

Credentials (``Authorization``, ``Proxy-Authorization``, ``Cookie``, ``X-Api-Key``,
``Api-Key``) are sent only to the origin they were given for: a redirect to another
host, even an allowed one, is followed without them, and they are not restored if a
later redirect returns to the first host.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from enum import StrEnum
from hashlib import sha256
import http.client
import socket
import threading
import time
from typing import Callable, Protocol
import urllib.error
import urllib.parse
import urllib.request

from open_intelligence import tls

CHUNK = 65536
RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
REDIRECT_STATUS = frozenset({301, 302, 303, 307, 308})
KEPT_HEADERS = ("content-type", "content-length", "last-modified", "etag", "date")
CREDENTIAL_HEADERS = frozenset({"authorization", "proxy-authorization", "cookie", "x-api-key", "api-key"})
# One attempt (connect, headers and body) ends after this many seconds, however slowly the server sends
# (#207, Paket 13). ``timeout`` bounds a single wait for data; a server that sends a byte now and then would
# otherwise keep one download going for days. Sized for the largest download (200 MiB) on a slow line.
ATTEMPT_DEADLINE = 900.0


class DeadlineExceeded(TimeoutError):
    """An attempt ran longer than ATTEMPT_DEADLINE. Not retried: a slow server stays slow."""


class FailureKind(StrEnum):
    BLOCKED_DESTINATION = "blocked_destination"  # URL not https / host not allowed
    UNSAFE_REDIRECT = "unsafe_redirect"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    NOT_FOUND = "not_found"                      # HTTP 404 / 410
    FORBIDDEN = "forbidden"                      # HTTP 401 / 403, never retried
    RATE_LIMITED = "rate_limited"                # HTTP 429 after bounded retries
    UNAVAILABLE = "unavailable"                  # 5xx, timeout, connection error
    HTTP_ERROR = "http_error"                    # other unexpected status
    TOO_LARGE = "too_large"
    INTERRUPTED = "interrupted"                  # body shorter than announced / read failed


class FetchError(Exception):
    def __init__(self, kind: FailureKind, detail: str, *, url: str, status: int | None = None,
                 attempts: int = 0):
        self.kind, self.detail, self.url, self.status, self.attempts = kind, detail, url, status, attempts
        super().__init__(f"{kind}: {detail}")


@dataclass(frozen=True)
class FetchPolicy:
    allowed_hosts: frozenset[str]
    max_bytes: int = 10 * 1024 * 1024
    timeout: float = 30.0
    max_retries: int = 2
    min_interval: float = 1.0
    backoff: float = 2.0
    max_backoff: float = 60.0
    max_redirects: int = 3

    def __post_init__(self):
        if (not self.allowed_hosts or any(h != h.lower() or not h for h in self.allowed_hosts)
                or self.max_bytes <= 0 or self.timeout <= 0 or self.max_retries < 0
                or self.min_interval < 0 or self.max_redirects < 0):
            raise ValueError("invalid fetch policy")


@dataclass(frozen=True)
class Fetched:
    requested_url: str
    final_url: str
    status: int
    body: bytes = field(repr=False)
    sha256: str
    byte_length: int
    retrieved_at: str
    headers: dict
    attempts: int
    redirects: tuple[str, ...] = ()

    @property
    def content_type(self) -> str | None:
        return self.headers.get("content-type")


class RawResponse(Protocol):
    status: int
    headers: dict

    def read(self, size: int) -> bytes: ...

    def close(self) -> None: ...


Transport = Callable[[str, dict, float], RawResponse]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # The fetcher validates and follows redirects itself.


class _Watch:
    """Ends an attempt at its deadline: shuts the sockets it was given, so a blocked read returns at once."""

    def __init__(self, seconds: float):
        self.expired = threading.Event()
        self._sockets, self._lock = [], threading.Lock()
        self._timer = threading.Timer(seconds, self._expire)
        self._timer.daemon = True
        self._timer.start()

    def attach(self, sock) -> None:
        with self._lock:
            self._sockets.append(sock)
        if self.expired.is_set():
            self._shut(sock)

    def _expire(self) -> None:
        self.expired.set()
        with self._lock:
            sockets = list(self._sockets)
        for sock in sockets:
            self._shut(sock)

    @staticmethod
    def _shut(sock) -> None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def check(self) -> None:
        if self.expired.is_set():
            raise DeadlineExceeded(f"the answer took longer than {ATTEMPT_DEADLINE:g} s")

    def cancel(self) -> None:
        self._timer.cancel()


class _WatchedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, watch: "_Watch | None" = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._watch = watch

    def connect(self):
        super().connect()
        if self._watch is not None:
            self._watch.attach(self.sock)


class _WatchedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, watch: "_Watch | None" = None, **kwargs):
        super().__init__(*args, **kwargs)
        self._watch = watch

    def connect(self):
        super().connect()
        if self._watch is not None:
            self._watch.attach(self.sock)


def _watched(handler: urllib.request.HTTPSHandler) -> urllib.request.HTTPSHandler:
    """The handler of ``tls`` (system trust store, its own TLS context), opening connections that report their
    socket to the request's watch."""
    def https_open(req):
        return handler.do_open(_WatchedHTTPSConnection, req, context=handler._context,
                               watch=getattr(req, "oi_watch", None))
    handler.https_open = https_open
    return handler


class _WatchedHTTPHandler(urllib.request.HTTPHandler):
    """Only for tests against a server on this machine: the fetcher itself requests HTTPS only (check_url)."""

    def http_open(self, req):
        return self.do_open(_WatchedHTTPConnection, req, watch=getattr(req, "oi_watch", None))


class _UrllibResponse:
    def __init__(self, raw, status, watch: "_Watch | None" = None):
        self._raw, self.status, self._watch = raw, status, watch
        self.headers = {k.lower(): v for k, v in raw.headers.items()}
        # A repeated Content-Encoding keeps all its values, joined as RFC 9110 joins a list: a compression named in
        # an earlier line is not hidden by a later ``identity``. Every other header keeps its last value.
        codings = raw.headers.get_all("content-encoding")
        if codings:
            self.headers["content-encoding"] = ", ".join(codings)

    def read(self, size):
        if self._watch is not None:
            self._watch.check()
        try:
            chunk = self._raw.read(size)
        except (OSError, http.client.HTTPException):
            if self._watch is not None:
                self._watch.check()   # the socket was shut at the deadline: say so, not "read failed"
            raise
        if self._watch is not None:
            self._watch.check()   # a shut socket ends the read early; its short result is not the whole body
        return chunk

    def close(self):
        if self._watch is not None:
            self._watch.cancel()
        self._raw.close()


def urllib_transport(url: str, headers: dict, timeout: float) -> RawResponse:
    """Default transport. Honors standard proxy environment variables; certificates are
    verified against the operating system's trust store (``tls``)."""
    watch = _Watch(ATTEMPT_DEADLINE)
    opener = urllib.request.build_opener(_NoRedirect, _watched(tls.https_handler()), _WatchedHTTPHandler())
    request = urllib.request.Request(url, headers=headers, method="GET")
    request.oi_watch = watch
    try:
        raw = opener.open(request, timeout=timeout)
        return _UrllibResponse(raw, raw.status, watch)
    except urllib.error.HTTPError as error:  # 3xx/4xx/5xx still carry headers and body
        return _UrllibResponse(error, error.code, watch)
    except BaseException:
        expired = watch.expired.is_set()
        watch.cancel()
        if expired:
            raise DeadlineExceeded(f"the answer took longer than {ATTEMPT_DEADLINE:g} s") from None
        raise


def check_url(url: str, allowed_hosts: frozenset[str]) -> str:
    """Return the normalized URL or raise BLOCKED_DESTINATION."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        raise FetchError(FailureKind.BLOCKED_DESTINATION, "malformed URL", url=url) from None
    host = (parts.hostname or "").lower()
    if (parts.scheme != "https" or host not in allowed_hosts or port not in (None, 443)
            or parts.username is not None or parts.password is not None):
        raise FetchError(FailureKind.BLOCKED_DESTINATION,
                         "destination is not an allowed HTTPS host", url=url)
    return urllib.parse.urlunsplit(("https", host, parts.path or "/", parts.query, ""))


def _host(url: str) -> str:
    return (urllib.parse.urlsplit(url).hostname or "").lower()  # check_url fixes scheme https, port 443


def _retry_after(value: str | None, now: float) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - now)
    except (TypeError, ValueError):
        return None


class Fetcher:
    def __init__(self, policy: FetchPolicy, *, transport: Transport = urllib_transport,
                 monotonic=time.monotonic, sleep=time.sleep, wall=time.time, clock=time.monotonic):
        self.policy, self.transport = policy, transport
        self._monotonic, self._sleep, self._wall = monotonic, sleep, wall
        self._clock = clock   # for ATTEMPT_DEADLINE only; ``monotonic`` paces the requests
        self._last: dict[str, float] = {}

    def _throttle(self, host: str):
        last = self._last.get(host)
        if last is not None:
            wait = self.policy.min_interval - (self._monotonic() - last)
            if wait > 0:
                self._sleep(wait)
        self._last[host] = self._monotonic()

    def _read(self, response: RawResponse, url: str, started: float | None = None) -> bytes:
        limit = self.policy.max_bytes
        announced = response.headers.get("content-length")
        expected = int(announced) if announced and announced.strip().isdigit() else None
        if expected is not None and expected > limit:
            raise FetchError(FailureKind.TOO_LARGE, f"announced {expected} bytes exceeds limit {limit}",
                             url=url, status=response.status)
        chunks, total = [], 0
        while True:
            chunk = response.read(CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if started is not None and self._clock() - started > ATTEMPT_DEADLINE:
                raise DeadlineExceeded(f"the answer took longer than {ATTEMPT_DEADLINE:g} s")
            if total > limit:
                raise FetchError(FailureKind.TOO_LARGE, f"body exceeds limit {limit} bytes",
                                 url=url, status=response.status)
            chunks.append(chunk)
        if expected is not None and total != expected:
            raise FetchError(FailureKind.INTERRUPTED, f"received {total} of {expected} announced bytes",
                             url=url, status=response.status)
        return b"".join(chunks)

    def get(self, url: str, *, headers: dict | None = None,
            before_redirect: Callable[[str], None] | None = None) -> Fetched:
        requested = check_url(url, self.policy.allowed_hosts)
        current, redirects, attempts, retries = requested, [], 0, 0
        send = dict(headers or {})
        withheld = False  # credentials dropped after a cross-host redirect
        send.setdefault("Accept-Encoding", "identity")  # store bytes exactly as served
        while True:
            attempts += 1
            self._throttle(urllib.parse.urlsplit(current).hostname)
            delay = None
            started = self._clock()
            try:
                response = self.transport(current, send, self.policy.timeout)
            except DeadlineExceeded as error:
                raise FetchError(FailureKind.UNAVAILABLE, f"{error}; not retried", url=current,
                                 attempts=attempts) from None
            except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
                    http.client.HTTPException, OSError) as error:
                failure = FetchError(FailureKind.UNAVAILABLE, f"connection failed ({type(error).__name__})",
                                     url=current, attempts=attempts)
            else:
                try:
                    status = response.status
                    if status == 200:
                        encoding = (response.headers.get("content-encoding") or "").strip().lower()
                        codings = {c.strip() for c in encoding.split(",")} - {"", "identity"}
                        if codings:   # asked for identity: compressed bytes are not the original
                            raise FetchError(FailureKind.HTTP_ERROR,
                                             f"response has Content-Encoding {encoding!r}; only uncompressed "
                                             "responses are stored", url=current, status=status, attempts=attempts)
                        try:
                            body = self._read(response, current, started)
                        except DeadlineExceeded as error:
                            raise FetchError(FailureKind.INTERRUPTED, f"{error}; not retried", url=current,
                                             status=status, attempts=attempts) from None
                        except FetchError as error:
                            if error.kind is FailureKind.TOO_LARGE:
                                error.attempts = attempts
                                raise
                            failure = error
                        except (socket.timeout, TimeoutError, http.client.HTTPException, OSError) as error:
                            failure = FetchError(FailureKind.INTERRUPTED, f"read failed ({type(error).__name__})",
                                                 url=current, status=status)
                        else:
                            kept = {k: response.headers[k] for k in KEPT_HEADERS if k in response.headers}
                            return Fetched(requested, current, status, body, sha256(body).hexdigest(), len(body),
                                           datetime.fromtimestamp(self._wall(), timezone.utc).isoformat(),
                                           kept, attempts, tuple(redirects))
                    elif status in REDIRECT_STATUS:
                        location = response.headers.get("location")
                        if len(redirects) >= self.policy.max_redirects:
                            raise FetchError(FailureKind.TOO_MANY_REDIRECTS, "redirect limit reached",
                                             url=current, status=status, attempts=attempts)
                        if not location:
                            raise FetchError(FailureKind.UNSAFE_REDIRECT, "redirect without location",
                                             url=current, status=status, attempts=attempts)
                        target = urllib.parse.urljoin(current, location)
                        try:
                            following = check_url(target, self.policy.allowed_hosts)
                        except FetchError:
                            raise FetchError(FailureKind.UNSAFE_REDIRECT,
                                             "redirect to a destination that is not allowed",
                                             url=current, status=status, attempts=attempts) from None
                        if before_redirect is not None:
                            before_redirect(following)  # raises to stop: the target is then not requested
                        if _host(following) != _host(current):
                            kept = {k: v for k, v in send.items() if k.lower() not in CREDENTIAL_HEADERS}
                            withheld = withheld or len(kept) != len(send)
                            send = kept
                        current = following
                        redirects.append(current)
                        attempts -= 1  # a validated redirect is not a retry
                        continue
                    elif status in (404, 410):
                        raise FetchError(FailureKind.NOT_FOUND, f"HTTP {status}", url=current,
                                         status=status, attempts=attempts)
                    elif status in (401, 403):
                        raise FetchError(FailureKind.FORBIDDEN, f"HTTP {status} (access refused; not retried)"
                                         + ("; credentials are not forwarded to another host after a redirect"
                                            if withheld else ""),
                                         url=current, status=status, attempts=attempts)
                    elif status in RETRYABLE_STATUS:
                        kind = FailureKind.RATE_LIMITED if status == 429 else FailureKind.UNAVAILABLE
                        failure = FetchError(kind, f"HTTP {status}", url=current, status=status)
                        delay = _retry_after(response.headers.get("retry-after"), self._wall())
                    else:
                        raise FetchError(FailureKind.HTTP_ERROR, f"unexpected HTTP {status}", url=current,
                                         status=status, attempts=attempts)
                finally:
                    response.close()
            failure.attempts = attempts
            if retries >= self.policy.max_retries:
                failure.detail += f" after {attempts} attempt(s)"
                raise failure
            if delay is not None and delay > self.policy.max_backoff:
                failure.detail += f"; server asked to wait {int(delay)} s, not waiting"
                raise failure
            retries += 1
            self._sleep(min(self.policy.max_backoff,
                            delay if delay is not None else self.policy.backoff * 2 ** (retries - 1)))

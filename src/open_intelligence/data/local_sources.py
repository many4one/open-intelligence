"""Bounded local byte capture and exact reference resolution; no general parser."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from open_intelligence.core.foundation import (
    ExecutionContext, Operation, SourceLocation, SourceRestrictions,
    SourceVersion, TestAuthorization, digest, local_component,
)

COMPONENT = local_component("local-source-processor", __file__)
MAX_SOURCE_BYTES = 16 * 1024


class SourceState(StrEnum):
    MISSING = "missing"
    INACCESSIBLE = "inaccessible"
    INVALID = "invalid"
    EMPTY = "available-empty"
    AVAILABLE = "available"
    PARTIAL = "partially-processed"


@dataclass(frozen=True)
class SourceRequest:
    path: Path
    expected_version: SourceVersion
    restrictions: SourceRestrictions


@dataclass(frozen=True)
class CapturedSource:
    version: SourceVersion
    original: bytes
    resolved_path: str


@dataclass(frozen=True)
class ProcessingResult:
    request: SourceRequest
    state: SourceState
    captured: CapturedSource | None
    processed_bytes: int
    context: ExecutionContext
    authorization: TestAuthorization | None
    limitations: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return self.state in {SourceState.AVAILABLE, SourceState.EMPTY}


class ByteReader(Protocol):
    def __call__(self, path: Path, limit: int) -> bytes: ...


def read_local(path: Path, limit: int) -> bytes:
    with path.open("rb") as stream:
        return stream.read(limit)


def acquire_local(request: SourceRequest, *, context: ExecutionContext,
                  authorization: TestAuthorization | None,
                  max_processed_bytes: int = MAX_SOURCE_BYTES,
                  reader: ByteReader = read_local) -> ProcessingResult:
    """Capture up to 16 KiB unchanged. Reader injection is for controlled IO tests."""
    def result(state: SourceState, reason: str, captured: CapturedSource | None = None,
               processed: int = 0) -> ProcessingResult:
        return ProcessingResult(request, state, captured, processed, context,
                                authorization, (reason,) if reason else ())

    expected = request.expected_version
    if (not context.valid() or context.component != COMPONENT
            or dict(context.configuration) != {
                "max_source_bytes": str(MAX_SOURCE_BYTES),
                "max_processed_bytes": str(max_processed_bytes),
                "representation": "utf-8-original-bytes",
            }
            or not isinstance(expected, SourceVersion) or not expected.valid()
            or type(max_processed_bytes) is not int
            or not 0 <= max_processed_bytes <= MAX_SOURCE_BYTES):
        return result(SourceState.INVALID, "invalid acquisition bindings or configuration")
    if not isinstance(authorization, TestAuthorization) or any(
        not authorization.permits(context, op, expected)
        or not request.restrictions.permits(context.purpose, op)
        for op in (Operation.READ, Operation.PROCESS)
    ):
        return result(SourceState.INACCESSIBLE, "test authorization or source restriction denied")
    try:
        original = reader(request.path, MAX_SOURCE_BYTES + 1)
        resolved_path = str(request.path.resolve())
    except FileNotFoundError:
        return result(SourceState.MISSING, "original not found")
    except PermissionError:
        return result(SourceState.INACCESSIBLE, "filesystem permission denied")
    except OSError:
        return result(SourceState.INACCESSIBLE, "source IO unavailable")
    if len(original) > MAX_SOURCE_BYTES:
        return result(SourceState.INVALID, "source exceeds 16 KiB capture limit; not captured")
    actual = SourceVersion(expected.source, digest(original), len(original))
    captured = CapturedSource(actual, original, resolved_path)
    if actual != expected:
        return result(SourceState.INVALID, "expected/actual content version mismatch", captured)
    try:
        original.decode("utf-8")
    except UnicodeDecodeError:
        return result(SourceState.INVALID, "unsupported representation: invalid UTF-8", captured)
    processed = min(len(original), max_processed_bytes)
    if not original:
        return result(SourceState.EMPTY, "observed empty original", captured)
    if processed < len(original):
        return result(SourceState.PARTIAL, "processing byte limit; remainder unprocessed",
                      captured, processed)
    return result(SourceState.AVAILABLE, "", captured, processed)


@dataclass(frozen=True)
class ResolvedReference:
    content: bytes | None
    processing: ProcessingResult | None
    reasons: tuple[str, ...]
    limitations: tuple[str, ...]

    @property
    def processing_context(self) -> ExecutionContext | None:
        return self.processing.context if self.processing else None

    @property
    def complete_processing(self) -> bool:
        return self.processing is not None and self.processing.complete


class LocalSourceReferences:
    """In-memory originals; callers supply current authorization on every lookup.

    Restrictions are trusted test inputs. Replacing a restriction snapshot must
    happen here as well as in grants; this is not a Host policy service/cache.
    """
    def __init__(self, results: tuple[ProcessingResult, ...]):
        self._results = results

    def resolve(self, location: SourceLocation, *, context: ExecutionContext,
                authorization: TestAuthorization | None,
                operation: Operation = Operation.REFERENCE) -> ResolvedReference:
        if not isinstance(location, SourceLocation) or not location.valid():
            return ResolvedReference(None, None, ("malformed source location",), ())
        if (not isinstance(authorization, TestAuthorization)
                or not authorization.permits(context, operation, location.version)):
            return ResolvedReference(None, None, ("current test authorization denied",), ())
        matches = [item for item in self._results
                   if item.request.expected_version == location.version]
        if len(matches) != 1:
            return ResolvedReference(None, None, ("source version unavailable or ambiguous",), ())
        item = matches[0]
        if not item.request.restrictions.permits(context.purpose, operation):
            return ResolvedReference(None, None, ("source restriction denied",), ())
        capture = item.captured
        if (item.state not in {SourceState.AVAILABLE, SourceState.PARTIAL}
                or capture is None or capture.version != location.version
                or digest(capture.original) != location.version.sha256
                or len(capture.original) != location.version.byte_length):
            return ResolvedReference(None, item, ("no valid captured version",), item.limitations)
        if not 0 <= location.start < location.end <= item.processed_bytes <= len(capture.original):
            return ResolvedReference(None, item, ("location outside processed coverage",), item.limitations)
        return ResolvedReference(capture.original[location.start:location.end], item,
                                 (), item.limitations)

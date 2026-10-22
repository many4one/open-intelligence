"""Bounded local byte capture and exact reference resolution; no general parser."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from open_intelligence.core.foundation import (
    ExecutionContext, Operation, SourceLocation, SourceRestrictions,
    SourceVersion, TestAuthorization, digest, local_component, nonempty,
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
        return (self.state in {SourceState.AVAILABLE, SourceState.EMPTY}
                and not self.consistency_reasons())

    def consistency_reasons(self) -> tuple[str, ...]:
        """Validate the captured processing snapshot without rereading its path.

        This checks internal consistency and declared historical authority only;
        it does not authenticate a snapshot or renew permission for present use.
        """
        if self.state not in {SourceState.AVAILABLE, SourceState.EMPTY, SourceState.PARTIAL}:
            return ("processing result not reusable",)
        if (not isinstance(self.context, ExecutionContext) or not self.context.valid()
                or self.context.component != COMPONENT):
            return ("inconsistent processing attribution",)
        configuration = dict(self.context.configuration)
        try:
            limit = int(configuration["max_processed_bytes"])
        except (KeyError, ValueError):
            return ("inconsistent processing configuration",)
        if (not 0 <= limit <= MAX_SOURCE_BYTES or configuration != {
            "max_source_bytes": str(MAX_SOURCE_BYTES),
            "max_processed_bytes": str(limit),
            "representation": "utf-8-original-bytes",
        }):
            return ("inconsistent processing configuration",)
        capture = self.captured
        expected = self.request.expected_version
        if (not isinstance(capture, CapturedSource)
                or not isinstance(expected, SourceVersion) or not expected.valid()
                or capture.version != expected or not isinstance(capture.original, bytes)
                or len(capture.original) != expected.byte_length
                or len(capture.original) > MAX_SOURCE_BYTES
                or digest(capture.original) != expected.sha256
                or not nonempty(capture.resolved_path)
                or not Path(capture.resolved_path).is_absolute()):
            return ("inconsistent captured original/version",)
        if (not isinstance(self.authorization, TestAuthorization) or any(
            not self.authorization.permits(self.context, operation, expected)
            for operation in (Operation.READ, Operation.PROCESS)
        )):
            return ("inconsistent original processing authority",)
        try:
            capture.original.decode("utf-8")
        except UnicodeDecodeError:
            return ("inconsistent processing representation",)
        extent = min(len(capture.original), limit)
        expected_state = (SourceState.EMPTY if not capture.original else
                          SourceState.PARTIAL if extent < len(capture.original) else
                          SourceState.AVAILABLE)
        if (type(self.processed_bytes) is not int or self.processed_bytes != extent
                or self.state != expected_state):
            return ("inconsistent processing state/byte coverage",)
        if (not isinstance(self.limitations, tuple)
                or not all(nonempty(item) for item in self.limitations)
                or (self.state == SourceState.PARTIAL
                    and "processing byte limit; remainder unprocessed" not in self.limitations)
                or (self.state == SourceState.EMPTY
                    and "observed empty original" not in self.limitations)):
            return ("inconsistent processing limitations",)
        return ()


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
                   if item.request.expected_version == location.version
                   or (item.captured is not None and item.captured.version == location.version)]
        if len(matches) != 1:
            return ResolvedReference(None, None, ("source version unavailable or ambiguous",), ())
        item = matches[0]
        if not item.request.restrictions.permits(context.purpose, operation):
            return ResolvedReference(None, None, ("source restriction denied",), ())
        consistency = item.consistency_reasons()
        if consistency:
            return ResolvedReference(None, item, consistency, item.limitations)
        capture = item.captured
        if item.state not in {SourceState.AVAILABLE, SourceState.PARTIAL} or capture is None:
            return ResolvedReference(None, item, ("no valid captured version",), item.limitations)
        if not 0 <= location.start < location.end <= item.processed_bytes <= len(capture.original):
            return ResolvedReference(None, item, ("location outside processed coverage",), item.limitations)
        return ResolvedReference(capture.original[location.start:location.end], item,
                                 (), item.limitations)

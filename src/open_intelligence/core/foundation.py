"""Shared basic types: source versions and byte locations, operations, source restrictions."""

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def is_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class SourceIdentity:
    identity: str


@dataclass(frozen=True)
class SourceVersion:
    source: SourceIdentity
    sha256: str
    byte_length: int

    def valid(self) -> bool:
        return (isinstance(self.source, SourceIdentity) and nonempty(self.source.identity)
                and is_digest(self.sha256) and type(self.byte_length) is int
                and self.byte_length >= 0)


@dataclass(frozen=True)
class SourceLocation:
    """Half-open byte offsets in an immutable original, never a mutable path."""
    version: SourceVersion
    start: int
    end: int

    def valid(self) -> bool:
        return (isinstance(self.version, SourceVersion) and self.version.valid()
                and type(self.start) is int and type(self.end) is int
                and 0 <= self.start < self.end <= self.version.byte_length)


class Operation(StrEnum):
    READ = "read"
    PROCESS = "process"
    PROPOSE = "propose"
    REFERENCE = "reference"
    ADMIT = "admit"
    CONSUME = "consume"
    COMBINE = "combine"
    PERSIST = "persist"
    DELETE = "delete"
    # Sending source content to a model service outside this host (ADR-039).
    EXTERNAL_PROCESS = "external-process"


@dataclass(frozen=True)
class SourceRestrictions:
    purpose: str
    allowed_operations: frozenset[Operation]

    def permits(self, purpose: str, operation: Operation) -> bool:
        return self.purpose == purpose and operation in self.allowed_operations

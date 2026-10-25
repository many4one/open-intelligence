"""Small component-test contracts for MVP1-02; not platform-wide schemas."""

from dataclasses import asdict, dataclass
from enum import StrEnum
from hashlib import sha256
import json
from pathlib import Path


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


def is_digest(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


def nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class Component:
    identity: str
    version: str
    implementation_digest: str

    def valid(self) -> bool:
        return (nonempty(self.identity) and nonempty(self.version)
                and self.version not in {"latest", "unknown"}
                and is_digest(self.implementation_digest))


def local_component(identity: str, module: str) -> Component:
    """Bind the actual local module bytes, independently of a Git checkout."""
    return Component(identity, "0.1.0", digest(Path(module).read_bytes()))


@dataclass(frozen=True)
class ExecutionContext:
    component: Component
    operation_id: str
    purpose: str
    configuration: tuple[tuple[str, str], ...]

    @property
    def configuration_digest(self) -> str:
        return digest(json.dumps(self.configuration, separators=(",", ":")).encode())

    def valid(self) -> bool:
        return (isinstance(self.component, Component) and self.component.valid()
                and nonempty(self.operation_id) and nonempty(self.purpose)
                and isinstance(self.configuration, tuple) and bool(self.configuration)
                and all(isinstance(item, tuple) and len(item) == 2
                        and all(nonempty(part) for part in item)
                        for item in self.configuration)
                and len({item[0] for item in self.configuration}) == len(self.configuration))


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


@dataclass(frozen=True)
class Grant:
    component: Component
    operation: Operation
    version: SourceVersion


@dataclass(frozen=True)
class TestAuthorization:
    """Trusted test-harness input ONLY. No Host authentication/enforcement claim.

    The caller must supply a fresh snapshot at each operation. Source/producer
    content is never consulted to construct grants. No ambient/default authority.
    """
    __test__ = False
    actor: str
    basis: str
    purpose: str
    grants: frozenset[Grant]

    def permits(self, context: ExecutionContext, operation: Operation,
                version: SourceVersion) -> bool:
        return (context.valid() and nonempty(self.actor) and nonempty(self.basis)
                and self.purpose == context.purpose
                and Grant(context.component, operation, version) in self.grants)


@dataclass(frozen=True)
class SourceRestrictions:
    purpose: str
    allowed_operations: frozenset[Operation]

    def permits(self, purpose: str, operation: Operation) -> bool:
        return self.purpose == purpose and operation in self.allowed_operations


@dataclass(frozen=True)
class ValidationResult:
    target: str
    context: ExecutionContext
    authorization: TestAuthorization | None
    checks: tuple[str, ...]
    reasons: tuple[str, ...]
    limitations: tuple[str, ...] = ()

    @property
    def passed(self) -> bool:
        return not self.reasons


@dataclass(frozen=True)
class ProposedEvidence:
    location: SourceLocation
    quotation: bytes
    role: str  # claimed relationship, never assessed support


@dataclass(frozen=True)
class TestProduction:
    __test__ = False
    adapter: Component
    fixture_revision: str
    mode: str = "deterministic-fixture-test"
    pack: Component | None = None
    model: None = None
    prompt: None = None

    def valid(self) -> bool:
        return (isinstance(self.adapter, Component) and self.adapter.valid()
                and nonempty(self.fixture_revision)
                and self.mode == "deterministic-fixture-test"
                and (self.pack is None or isinstance(self.pack, Component) and self.pack.valid())
                and self.model is None and self.prompt is None)


@dataclass(frozen=True)
class StructuredProduction:
    """Additive non-AI attribution for this bounded LEI increment only.

    Not a universal ingestion contract, schema-validity attestation, permission
    or semantic assessment. Runtime binds the actual processor and mappings.
    """
    adapter: Component
    transformation_revision: str
    schema_sha256: str
    field_mapping_sha256: str
    mode: str = "deterministic-lei-cdf-3.1"
    pack: Component | None = None
    model: None = None
    prompt: None = None

    def valid(self) -> bool:
        return (isinstance(self.adapter, Component) and self.adapter.valid()
                and self.transformation_revision == "lei-cdf-selected-level1/v1"
                and is_digest(self.schema_sha256) and is_digest(self.field_mapping_sha256)
                and self.mode == "deterministic-lei-cdf-3.1"
                and (self.pack is None or isinstance(self.pack, Component) and self.pack.valid())
                and self.model is None and self.prompt is None)


@dataclass(frozen=True)
class ReportedRoleProduction:
    """Bounded SEC signature-role attribution; no schema/truth attestation."""
    adapter: Component
    mapping_sha256: str
    revision: str = "sec13d-first-signature-role/v1"
    mode: str = "deterministic-sec13d-reported-role"
    pack: Component | None = None
    model: None = None
    prompt: None = None

    def valid(self) -> bool:
        return (isinstance(self.adapter, Component) and self.adapter.valid()
                and is_digest(self.mapping_sha256)
                and self.revision == "sec13d-first-signature-role/v1"
                and self.mode == "deterministic-sec13d-reported-role"
                and (self.pack is None or isinstance(self.pack, Component) and self.pack.valid())
                and self.model is None and self.prompt is None)


@dataclass(frozen=True)
class ReportedPurchaseProduction:
    """Deterministic reported-purchase attribution; no semantic attestation."""
    adapter: Component
    mapping_sha256: str
    revision: str = "sec13d-reported-purchase/v1"
    mode: str = "deterministic-sec13d-reported-purchase"
    pack: Component | None = None
    model: None = None
    prompt: None = None

    def valid(self) -> bool:
        return (isinstance(self.adapter, Component) and self.adapter.valid()
                and is_digest(self.mapping_sha256)
                and self.revision == "sec13d-reported-purchase/v1"
                and self.mode == "deterministic-sec13d-reported-purchase"
                and (self.pack is None or isinstance(self.pack, Component) and self.pack.valid())
                and self.model is None and self.prompt is None)


@dataclass(frozen=True)
class ClaimProposal:
    identity: str
    assertion: str
    subject: str
    predicate: str
    value: str
    evidence: ProposedEvidence
    context: ExecutionContext
    production: TestProduction | StructuredProduction | ReportedRoleProduction | ReportedPurchaseProduction
    processing_operation_id: str
    authorization: TestAuthorization | None
    limitations: tuple[str, ...]


def proposal_fingerprint(proposal: ClaimProposal) -> str:
    # Authorization is separate history, not Claim content. Its immutable snapshot
    # remains on the proposal and admission records for permitted inspection.
    content = asdict(proposal)
    content.pop("authorization")
    content["evidence"]["quotation"] = proposal.evidence.quotation.hex()
    return digest(json.dumps(content, sort_keys=True, separators=(",", ":")).encode())


class AssessmentStatus(StrEnum):
    NOT_PERFORMED = "not-performed"


@dataclass(frozen=True)
class AdmittedClaim:
    """Produced by Core admission; holds no factual-truth or global-usability flag."""
    proposal: ClaimProposal
    admission: ValidationResult
    proposal_fingerprint: str
    semantic_assessment: AssessmentStatus = AssessmentStatus.NOT_PERFORMED
    human_review: AssessmentStatus = AssessmentStatus.NOT_PERFORMED

"""One trusted LEI profile's fixed work handlers in the existing Runtime.

The runner owns scheduling, Attempts, shared counters, deadline, cancellation,
history reservations and outcomes. No second runner or extension registry lives
here. Supplied XML and the provenance manifest grant no authority.
"""

from dataclasses import dataclass, replace
import json
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
from io import BytesIO
from lxml import etree

from open_intelligence.analysis import lei_reference as analysis
from open_intelligence.core import admission, foundation
from open_intelligence.core.foundation import (
    AdmittedClaim, ExecutionContext, Grant, Operation, SourceIdentity, SourceRestrictions, SourceVersion,
    ValidationResult,
    TestAuthorization, digest, local_component, nonempty,
)
from open_intelligence.data import lei_cdf as xml
from open_intelligence.data import local_sources as local
from open_intelligence.runtime.definition import Limits, PolicySnapshot, reader_binding
from open_intelligence.runtime.compositions import Dependency
from open_intelligence.runtime.records import encode

PROFILE = "MVP1-07 bounded real-world LEI examples/v1"
BASIS = "MVP1-07 owner decisions 1A/2B/3B/4B/5B/6A/7A/8B; bounded LEI contracts/v1"
PURPOSE = "inspect selected official LEI-CDF 3.1 real-world examples"
VERSION = SourceVersion(SourceIdentity("gleif-official-2021-examples:XML/GoldenCopy_lei.xml"), xml.ORIGINAL_HASH, 31332)
REQUIRED = ("preflight", "acquire", "validate", "extract", "admit", "compare", "present")
MANIFEST_HASH = "0fe491ea8bfa863b59b9214dab9ba21d04c45266c2d74688e3cd28129547cdef"


def executable_components():
    from open_intelligence.runtime import runner, records, presentation
    return (local_component("bounded-lei-runtime-profile", __file__), runner.COMPONENT,
            local_component("core-foundation", foundation.__file__), admission.COMPONENT,
            xml.COMPONENT, analysis.PACK, analysis.PRODUCER, analysis.CONSUMER,
            local_component("runtime-records", records.__file__),
            local_component("runtime-presentation", presentation.__file__))


@dataclass(frozen=True)
class LEIRunDefinition:
    identity: str
    actor: str
    authorization_basis: str
    sources: tuple[local.SourceRequest, ...]
    dataset_root: Path
    io_reader: object
    components: tuple[object, ...]
    publication: str
    limits: Limits = Limits()
    xml_limits: xml.XMLLimits = xml.XMLLimits()
    accepted_profile: str = PROFILE
    format_version: str = "LEI-CDF 3.1"
    selection: str = "lei-reference"
    selected_pack: object = analysis.PACK
    selected_leis: tuple[str, ...] = analysis.SELECTED
    input_origin: str = "captured-official-example"
    prior_run: str | None = None
    change_reason: str | None = None
    model: str = "not applicable — deterministic XML processing; no AI"

    @property
    def fingerprint(self):
        return digest(encode(self))

    @property
    def processing_bytes(self):
        return self.xml_limits.input_bytes


def define_lei_run(*, actor, authorization_basis, root=None, expected_version=VERSION,
                   limits=Limits(), xml_limits=xml.XMLLimits(), reader=local.read_local,
                   prior_run=None, change_reason=None):
    if expected_version != VERSION and (not nonempty(prior_run) or not nonempty(change_reason)):
        raise ValueError("material source change requires a new linked Run and reason")
    root = (Path(root) if root is not None else xml.ASSETS).resolve()
    try:
        with (xml.ASSETS / "provenance.json").open("rb") as stream:
            publication = stream.read(8193).decode("utf-8")
    except (OSError, UnicodeError):
        raise ValueError("pinned publication metadata unavailable") from None
    return LEIRunDefinition("run-" + str(uuid4()), actor, authorization_basis,
        (local.SourceRequest(root / "GoldenCopy_lei.xml", expected_version,
                            SourceRestrictions(PURPOSE, frozenset(Operation))),),
        root, reader_binding(reader), executable_components(), publication,
        limits, xml_limits, input_origin="captured-official-example" if expected_version == VERSION else
        "controlled-synthetic-negative-variant", prior_run=prior_run, change_reason=change_reason)


def renew_lei_run(prior, *, reason, **changes):
    if not nonempty(reason):
        raise ValueError("linked Run requires an attributable reason")
    return define_lei_run(actor=prior.actor, authorization_basis=prior.authorization_basis,
        root=changes.pop("root", prior.dataset_root),
        expected_version=changes.pop("expected_version", prior.sources[0].expected_version),
        limits=changes.pop("limits", prior.limits), xml_limits=changes.pop("xml_limits", prior.xml_limits),
        prior_run=prior.identity, change_reason=reason, **changes)


def local_lei_policy(d):
    """Explicit local demo harness authority, never supplied by the corpus."""
    grants = frozenset(Grant(component, operation, d.sources[0].expected_version)
        for component, operations in (
            (xml.COMPONENT, (Operation.READ, Operation.PROCESS, Operation.REFERENCE)),
            (analysis.PRODUCER, (Operation.PROPOSE, Operation.REFERENCE)),
            (admission.COMPONENT, (Operation.ADMIT, Operation.REFERENCE)),
            (analysis.CONSUMER, (Operation.CONSUME, Operation.COMBINE, Operation.REFERENCE)),
            (analysis.PACK, (Operation.REFERENCE,))) for operation in operations)
    return PolicySnapshot(TestAuthorization(d.actor, d.authorization_basis, PURPOSE, grants),
                          (d.sources[0].restrictions,), True, True)


def permits_inspection(d, p):
    if (not isinstance(p, PolicySnapshot) or not p.present_locally or not p.retain_provenance
            or not isinstance(p.authorization, TestAuthorization) or p.authorization.actor != d.actor
            or p.authorization.purpose != PURPOSE or len(p.restrictions) != 1):
        return False
    ctx = ExecutionContext(analysis.CONSUMER, d.identity + "/inspect", PURPOSE, analysis.CONSUMER_CONFIGURATION)
    return all(p.authorization.permits(c, op, d.sources[0].expected_version)
               and p.restrictions[0].permits(PURPOSE, op)
               and d.sources[0].restrictions.permits(PURPOSE, op)
               for c, ops in ((ctx, (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE)),
                              (replace(ctx, component=analysis.PACK), (Operation.REFERENCE,))) for op in ops)


@dataclass(frozen=True)
class Work:
    identity: str
    component: object
    configuration: tuple
    required: tuple[Dependency, ...] = ()


@dataclass(frozen=True)
class Binding:
    contract_basis: str = BASIS
    limitations: tuple[str, ...] = analysis.LIMITATIONS


@dataclass(frozen=True)
class RecordAdmission:
    """Actual Core output with a reference instead of a duplicate proposal copy.

    The Claim and validation are the objects returned by Core, never reconstructed
    or admitted here. Refused proposals remain on the referenced producer batch.
    """
    proposal_ref: str
    validation: ValidationResult
    claim: AdmittedClaim | None


class LEIExecution:
    """Only fixed trusted handlers; the existing runner executes these Steps."""
    def __init__(self, definition):
        self.d = definition
        self.binding = Binding()
        self.required = REQUIRED
        self.seconds = min(definition.limits.seconds, definition.xml_limits.seconds)
        runtime = local_component("bounded-lei-runtime-profile", __file__)
        self.specifications = {s.identity: s for s in (
            Work("preflight", runtime, (("contract", BASIS),)),
            Work("acquire", xml.COMPONENT, xml.configuration(definition.xml_limits),
                 (Dependency("preflight", "validated-run/v1"),)),
            Work("validate", xml.COMPONENT, xml.configuration(definition.xml_limits), (Dependency("acquire", "captured-xml/v1"),)),
            Work("extract", analysis.PRODUCER, analysis.PRODUCER_CONFIGURATION, (Dependency("validate", "whole-xsd-valid/v1"),)),
            Work("admit", admission.COMPONENT, admission.ADMISSION_CONFIGURATION, (Dependency("extract", "validated-record-proposals/v1"),)),
            Work("compare", analysis.CONSUMER, analysis.CONSUMER_CONFIGURATION, (Dependency("admit", "independently-admitted-records/v1"),)),
            Work("present", runtime, (("contract", BASIS),)),
        )}

    def preflight(self, p):
        d = self.d
        if (not isinstance(d.sources, tuple) or len(d.sources) != 1
                or not isinstance(d.sources[0], local.SourceRequest)):
            return ("invalid_lei_source_or_resource_bindings",)
        reasons = []
        if (type(d) is not LEIRunDefinition or not nonempty(d.actor) or not nonempty(d.authorization_basis)
                or not nonempty(d.identity) or d.accepted_profile != PROFILE or d.format_version != "LEI-CDF 3.1"
                or d.selection != "lei-reference" or d.selected_pack != analysis.PACK
                or d.input_origin != ("captured-official-example" if d.sources[0].expected_version == VERSION else
                                       "controlled-synthetic-negative-variant")
                or d.selected_leis != analysis.SELECTED or d.components != executable_components()
                or d.model != "not applicable — deterministic XML processing; no AI"
                or digest(d.publication.encode()) != MANIFEST_HASH):
            reasons.append("incompatible_immutable_lei_definition")
        if (not d.limits.valid() or not d.xml_limits.valid()
                or not d.sources[0].expected_version.valid()
                or d.sources[0].expected_version.source != VERSION.source
                or d.sources[0].path != d.dataset_root / "GoldenCopy_lei.xml"):
            reasons.append("invalid_lei_source_or_resource_bindings")
        if (bool(d.prior_run) != bool(d.change_reason) or d.prior_run == d.identity
                or d.sources[0].expected_version != VERSION and not (nonempty(d.prior_run) and nonempty(d.change_reason))):
            reasons.append("material_change_requires_linked_run")
        if (not isinstance(p, PolicySnapshot) or not isinstance(p.authorization, TestAuthorization)
                or len(p.restrictions) != 1 or not permits_inspection(d, p)
                or p.authorization.basis != d.authorization_basis):
            reasons.append("current_host_authority_or_retention_unavailable")
            return tuple(reasons)
        expected = local_lei_policy(d)
        for grant in expected.authorization.grants:
            if (grant not in p.authorization.grants
                    or not p.restrictions[0].permits(PURPOSE, grant.operation)
                    or not d.sources[0].restrictions.permits(PURPOSE, grant.operation)):
                reasons.append("required_lei_operation_denied")
        try:
            xml.pinned_assets()
            with (xml.ASSETS / "official-samples.zip").open("rb") as stream:
                archive = stream.read(7111)
            if digest(archive) != xml.ARCHIVE_HASH:
                reasons.append("official_archive_version_mismatch")
            else:
                # Only this pinned, small original container/member is accepted.
                # No ZIP paths are ever extracted to the filesystem at runtime.
                with ZipFile(BytesIO(archive)) as z:
                    member = z.read("XML/GoldenCopy_lei.xml")
                if digest(member) != xml.ORIGINAL_HASH or len(member) != VERSION.byte_length:
                    reasons.append("official_member_lineage_mismatch")
        except (xml.XMLFailure, OSError, ValueError, KeyError):
            reasons.append("pinned_publication_or_schema_unavailable")
        return tuple(dict.fromkeys(reasons))

    def context(self, work, ordinal):
        s = self.specifications[work]
        return ExecutionContext(s.component, self.d.identity + f"/{work}/attempt-{ordinal}", PURPOSE, s.configuration)

    def restriction(self, p):
        accepted = self.d.sources[0].restrictions
        if len(p.restrictions) != 1 or p.restrictions[0].purpose != PURPOSE:
            return SourceRestrictions(PURPOSE, frozenset())
        return SourceRestrictions(PURPOSE, accepted.allowed_operations & p.restrictions[0].allowed_operations)

    def references(self, get, p):
        return xml.References(get("acquire"), get("validate"), self.restriction(p))

    def permitted(self, p, ctx, operations):
        version = self.d.sources[0].expected_version
        if (not isinstance(p.authorization, TestAuthorization) or p.authorization.actor != self.d.actor
                or p.authorization.purpose != PURPOSE or not p.retain_provenance):
            return False
        restriction = self.restriction(p)
        return all(p.authorization.permits(ctx, op, version) and restriction.permits(PURPOSE, op)
                   for op in operations)

    def input_refs(self, work, get):
        if work == "preflight":
            return ("accepted-definition:" + self.d.fingerprint,)
        if work == "acquire":
            return ("original:sha256:" + self.d.sources[0].expected_version.sha256,
                    "archive:sha256:" + xml.ARCHIVE_HASH + ":XML/GoldenCopy_lei.xml")
        names = {"validate": ("acquire",), "extract": ("acquire", "validate"),
                 "admit": ("extract", "acquire", "validate"),
                 "compare": ("admit", "acquire", "validate"), "present": REQUIRED[:-1]}[work]
        refs = tuple(self.d.identity + "/" + n for n in names if get(n) is not None)
        if work in ("compare", "present"):
            refs += tuple(self.d.identity + "/admit/" + lei for lei in self.d.selected_leis
                          if get("admit/" + lei) is not None)
        return refs

    @staticmethod
    def decisions(get):
        return tuple(d for lei in analysis.SELECTED if isinstance(
            d := get("admit/" + lei), RecordAdmission))

    @staticmethod
    def admission_gaps(get):
        return tuple(g for lei in analysis.SELECTED if isinstance(g := get("admit/" + lei), analysis.RecordGap))

    @staticmethod
    def claims(get):
        return tuple(d.claim for d in LEIExecution.decisions(get) if d.claim is not None)

    def fulfilled(self, get):
        return {c.proposal.subject for c in self.claims(get)} == set(self.d.selected_leis)

    def coverage(self, get):
        validation, batch = get("validate"), get("extract")
        failures = (len(batch.rejected) + len(self.admission_gaps(get))
                    + sum(d.claim is None for d in self.decisions(get))) if isinstance(batch, analysis.ProposalBatch) else None
        return (f"XSD validation: {'complete applicable document' if isinstance(validation, xml.Validation) else 'not completed'}",
                f"records inspected: {validation.records if isinstance(validation, xml.Validation) else 0}; selected: {len(self.d.selected_leis)}; admitted: {len(self.claims(get))}",
                f"record failures: {failures if failures is not None else 'processing unavailable'}")

    def _admit_records(self, ctx, p, *, get, checkpoint, retain):
        from open_intelligence.runtime.runner import WorkOutput
        refs = self.references(get, p)
        decision_refs, failure_refs = [], []
        for proposal in get("extract").proposals:
            checkpoint()
            failure = None
            try:
                decision = admission.evaluate_admission(proposal, references=refs, context=ctx,
                                                        authorization=p.authorization)
            except (ValueError, OSError, TypeError, AttributeError):
                failure = "core_record_execution_failure"
            else:
                if type(decision) is not admission.AdmissionDecision or decision.proposal != proposal:
                    failure = "invalid_core_record_output"
                else:
                    output = RecordAdmission(proposal.identity, decision.validation, decision.claim)
                    if len(encode(output)) > 16384:
                        failure = "core_record_output_limit"
            if failure is not None:
                failure_refs.append(retain(proposal.subject, analysis.RecordGap(None, proposal.subject, failure)))
            else:
                decision_refs.append(retain(proposal.subject, output))
        result = {"decision_refs": tuple(decision_refs), "failure_refs": tuple(failure_refs)}
        usable = bool(self.claims(get))
        return WorkOutput(result, "SUCCESS" if usable else "FAILED",
            "record_admission_failures_retained" if failure_refs or any(x.claim is None for x in self.decisions(get)) else "")

    def _inspect_records(self, ctx, p, *, get, invoke, checkpoint):
        from open_intelligence.runtime.runner import WorkOutput
        refs = self.references(get, p)
        if (not self.permitted(p, ctx, (Operation.REFERENCE, Operation.CONSUME, Operation.COMBINE))
                or not self.permitted(p, replace(ctx, component=analysis.PACK), (Operation.REFERENCE,))):
            return WorkOutput(None, "BLOCKED", "current_downstream_use_denied")
        exploratory, strict = [], []
        for claim in self.claims(get):
            checkpoint()
            contract = admission.EffectiveConsumerContract("lei-record-inspection", "1", BASIS, PURPOSE,
                ctx, (claim.proposal.evidence.location.version,), True, False, False)
            exploratory.append(admission.check_consumer_inputs((claim,), contract=contract,
                references=refs, authorization=p.authorization))
            strict.append(admission.check_consumer_inputs((claim,), contract=replace(contract,
                identity="lei-record-established-support", allow_unassessed=False, require_established_support=True),
                references=refs, authorization=p.authorization))
            if refs.resolve(claim.proposal.evidence.location, context=ctx,
                            authorization=p.authorization, operation=Operation.COMBINE).reasons:
                return WorkOutput(None, "BLOCKED", "current_combination_denied")
        result = {"exploratory": tuple(exploratory), "strict": tuple(strict), "interpretation": None}
        if not exploratory or any(not x.eligible for x in exploratory):
            return WorkOutput(result, "BLOCKED", "required_current_record_eligibility_unmet")
        interpretation = invoke("compare", lambda: analysis.inspect(tuple(exploratory), context=ctx))
        # Re-read retained Claims after invocation before checking the producer output.
        claims = self.claims(get)
        expected_records = tuple({"lei": c.proposal.subject, "content_date": json.loads(c.proposal.value)["content_date"],
                                  "claim_id": c.proposal.identity} for c in claims)
        fulfilled = {c.proposal.subject for c in claims} == set(self.d.selected_leis)
        if (type(interpretation) is not analysis.Inspection or interpretation.context != ctx
                or interpretation.pack != analysis.PACK or interpretation.adapter != analysis.CONSUMER
                or interpretation.claim_ids != tuple(c.proposal.identity for c in claims)
                or interpretation.records != expected_records or interpretation.comparisons != ()
                or not set(analysis.LIMITATIONS) <= set(interpretation.limitations)
                or not any("cross-snapshot comparison unavailable" in x for x in interpretation.limitations)
                or (not fulfilled and not any("selected record input gaps" in x for x in interpretation.limitations))
                or len(encode(interpretation)) > 16384):
            return WorkOutput(result, "FAILED", "invalid_lei_inspection_output_contract")
        result["interpretation"] = interpretation
        return WorkOutput(result)

    def perform(self, work, ctx, p, *, get, invoke, checkpoint, counters, reader, retain):
        from open_intelligence.runtime.runner import WorkOutput, Stop
        from open_intelligence.runtime.records import Outcome
        d = self.d
        if (not isinstance(p.authorization, TestAuthorization) or p.authorization.actor != d.actor
                or p.authorization.purpose != PURPOSE or not p.retain_provenance):
            return WorkOutput(None, "BLOCKED", "current_authority_or_retention_unavailable")
        if d.components != executable_components():
            return WorkOutput(None, "BLOCKED", "actual_lei_executable_binding_changed")
        try:
            if work == "preflight":
                return WorkOutput({"contract_basis": BASIS, "whole_input_validation_required": True,
                    "partial_record_policy": "continue independent valid selected records only after full XSD validation",
                    "selected_record_count": len(d.selected_leis)})
            if work == "acquire":
                def counted(path, maximum):
                    checkpoint()
                    data = reader(path, maximum)
                    counters["input_sources"] += 1
                    counters["input_bytes"] += len(data)
                    checkpoint()
                    return data
                result = xml.capture(replace(d.sources[0], restrictions=self.restriction(p)), root=d.dataset_root,
                    context=ctx, authorization=p.authorization, limits=d.xml_limits, reader=counted, checkpoint=checkpoint)
                return WorkOutput(result)
            if work == "validate":
                return WorkOutput(invoke("validate", lambda: xml.validate(get("acquire"), context=ctx,
                    authorization=p.authorization, limits=d.xml_limits, checkpoint=checkpoint)))
            if work == "extract":
                refs = self.references(get, p)
                if not self.permitted(p, ctx, (Operation.PROPOSE, Operation.REFERENCE)):
                    return WorkOutput(None, "BLOCKED", "current_proposal_use_denied")
                pack = replace(ctx, component=analysis.PACK)
                if not self.permitted(p, pack, (Operation.REFERENCE,)):
                    return WorkOutput(None, "BLOCKED", "current_pack_use_denied")
                result = invoke(work, lambda: analysis.propose(get("acquire"), get("validate"), context=ctx,
                    authorization=p.authorization, references=refs, checkpoint=checkpoint))
                errors = analysis.proposal_errors(result, captured=get("acquire"), validated=get("validate"),
                    context=ctx, authorization=p.authorization, references=refs, limits=d.xml_limits)
                if errors:
                    return WorkOutput(None, "FAILED", "; ".join(errors))
                return WorkOutput(result, "SUCCESS" if result.proposals else "FAILED",
                                  "record_scoped_failures_retained" if result.rejected else "")
            if work == "admit":
                return self._admit_records(ctx, p, get=get, checkpoint=checkpoint, retain=retain)
            if work == "compare":
                return self._inspect_records(ctx, p, get=get, invoke=invoke, checkpoint=checkpoint)
            if work == "present":
                if not permits_inspection(d, p):
                    return WorkOutput(None, "BLOCKED", "local_presentation_restricted")
                return WorkOutput({"selected": len(d.selected_leis), "admitted": len(self.claims(get)),
                                   "full_selected_work_fulfilled": self.fulfilled(get)})
        except etree.LxmlError:
            return WorkOutput(None, "FAILED", "xml_processing_contract_failed")
        except xml.XMLFailure as error:
            if error.code in {"input_byte_limit", "processing_time_limit", "nesting_limit", "element_limit", "record_limit", "expanded_content_limit", "location_mapping_limit"}:
                raise Stop(Outcome.BUDGET_EXHAUSTED, error.code) from None
            return WorkOutput({"failure": error.code}, "FAILED", error.code)
        raise ValueError("unbound LEI work")


def render_text(result):
    d = result.definition
    v = result.artifact("validate")
    claims = LEIExecution.claims(result.artifact)
    lines = ["Selected source: " + ("GLEIF official 2021 LEI-CDF 3.1 testing examples" if d.input_origin == "captured-official-example"
                                  else "controlled synthetic negative variant of the GLEIF example"),
             f"Snapshot content date: {v.content_date if isinstance(v, xml.Validation) else 'validation unavailable'}",
             f"Technical execution: {result.outcome}; selected work: {'fulfilled' if result.fulfilled else 'UNFULFILLED'}",
             *result.coverage, "Captured original sha256: " + d.sources[0].expected_version.sha256,
             "Semantic support: unassessed; human review/acceptance: not performed."]
    def atom(node):
        return node["text"] if node is not None else "not supplied in selected XML"
    for claim in claims:
        payload = json.loads(claim.proposal.value)
        fields = payload["fields"]
        address = fields["legal_address"]
        address_text = ", ".join(atom(c) for c in address["children"]) if address else "not supplied in selected XML"
        authority = fields["registration_authority"]
        authority_text = "; ".join(c["element"] + "=" + atom(c) for c in authority["children"]) if authority else "not supplied in selected XML"
        date_labels = (("Initial LEI registration", "initial_registration_date"), ("Last update", "last_update_date"),
                       ("Next renewal", "next_renewal_date"), ("Entity creation", "entity_creation_date"),
                       ("Entity expiration", "entity_expiration_date"))
        lines += [f"{payload['lei']}: {atom(fields['legal_name'])}",
                  "  Legal address: " + address_text, "  Registration: " + authority_text,
                  "  Entity status: " + atom(fields["entity_status"]) + "; registration status: " + atom(fields["registration_status"]),
                  "  Dates: " + "; ".join(label + "=" + atom(fields[k]) for label, k in date_labels),
                  f"  Original record {payload['ordinal']}, bytes [{claim.proposal.evidence.location.start},{claim.proposal.evidence.location.end})"]
        if fields["other_names"] is not None:
            lines.append("  Other names: " + "; ".join(atom(n) + " " + str(dict(n["attributes"]))
                for n in fields["other_names"]["children"]))
    batch = result.artifact("extract")
    if isinstance(batch, analysis.ProposalBatch):
        for gap in batch.rejected + batch.excluded:
            lines.append(f"Record {gap.ordinal if gap.ordinal else 'unavailable'} ({gap.lei}): {gap.reason}")
    for decision in LEIExecution.decisions(result.artifact):
        if decision.claim is None:
            lines.append("Core admission refused: " + "; ".join(decision.validation.reasons))
    for gap in LEIExecution.admission_gaps(result.artifact):
        lines.append(f"Record {gap.lei}: {gap.reason}")
    inspection = (result.artifact("compare") or {}).get("interpretation")
    lines.append("Comparison: same-entity cross-snapshot comparison unavailable in this corpus." if inspection else
                 "Inspection/comparison unavailable; failed or blocked work remains.")
    for step in result.steps:
        if step.status != "SUCCESS":
            lines.append(f"{step.status}: {step.work}: {step.reason}")
    lines += ["Limitations: " + "; ".join(analysis.LIMITATIONS),
              "Provenance: original archive/member, source bytes, schema, field mappings, actual configuration and Attempts retained; use --json for permitted inspection."]
    return "\n".join(lines)

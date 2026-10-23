"""Fixed offline LEI application path using current local harness authority."""

from dataclasses import replace
import time

from open_intelligence.core.foundation import ExecutionContext, Grant, Operation
from open_intelligence.data.local_sources import CapturedSource
from open_intelligence.data import persistence as storage
from open_intelligence.data import lei_cdf as xml
from open_intelligence.runtime import lei_profile as lei
from open_intelligence.runtime.runner import run


def storage_access(definition, operation, *, deny_read=False):
    """Host/harness inputs, never recovered from persisted policy or provenance."""
    policy = lei.local_lei_policy(definition)
    grants = frozenset(Grant(storage.COMPONENT, op, lei.VERSION)
        for op in (Operation.READ, Operation.PERSIST, Operation.DELETE)
        if not (deny_read and op == Operation.READ))
    return (ExecutionContext(storage.COMPONENT, operation, lei.PURPOSE, storage.CONFIGURATION),
            replace(policy, authorization=replace(policy.authorization, grants=grants)))


def persist(directory, operation, actor):
    definition = lei.define_lei_run(actor=actor,
        authorization_basis="explicit local CLI original-retention harness grant/v1")
    context, policy = storage_access(definition, operation)
    store = storage.LocalOriginalStore(directory)
    state = store.status(operation, lei.VERSION, context=context, policy=policy)
    if state == "committed":
        return "committed (existing operation; no new analytical Run)"
    if state == "incomplete":
        raise storage.StorageFailure("incomplete")
    run_policy = lei.local_lei_policy(definition)
    result = run(definition, policy_provider=lambda _: run_policy)
    capture = result.artifact("acquire")
    if not result.fulfilled or not isinstance(capture, xml.Capture):
        raise storage.StorageFailure("source_run_unfulfilled")
    store.put(operation,
        CapturedSource(capture.request.expected_version, capture.original, capture.resolved_path),
        capture_context=capture.context, captured_at=int(time.time()),
        restrictions=capture.request.restrictions,
        provenance={"producing_run": definition.identity,
            "run_definition_fingerprint": definition.fingerprint,
            "profile": definition.accepted_profile, "publication": definition.publication,
            "stored_scope": "exact Level 1 XML member and descriptive capture context only; "
                "archive and schemas remain pinned package assets; no complete Run history"},
        limitations=xml.LIMITATIONS + ("byte integrity does not establish authenticity or factual truth",
            "complete historical Run and Claims are not persisted"),
        context=context, policy=policy)
    return "committed"


def read(directory, operation, actor, *, deny_read=False):
    initial = lei.define_lei_run(actor=actor,
        authorization_basis="explicit local CLI persisted-original reading harness grant/v1")
    context, policy = storage_access(initial, operation, deny_read=deny_read)
    store = storage.LocalOriginalStore(directory)
    stored = store.get(operation, lei.VERSION, context=context, policy=policy)
    provenance = stored.metadata["provenance"]
    if (provenance.get("profile") != lei.PROFILE
            or provenance.get("publication") != initial.publication
            or not provenance.get("producing_run")):
        raise storage.StorageFailure("unsupported_capture_profile")

    def reader(path, maximum):
        if path != initial.sources[0].path or maximum != xml.XMLLimits().input_bytes + 1:
            raise storage.StorageFailure("unsupported_source_request")
        # Recheck present authority and original integrity at the actual IO boundary.
        return store.get(operation, lei.VERSION, context=context, policy=policy).captured.original

    definition = lei.define_lei_run(actor=actor, authorization_basis=initial.authorization_basis,
        reader=reader, prior_run=stored.metadata["provenance"]["producing_run"],
        change_reason="authorized reprocessing of a persisted original; historical Run not reconstructed")
    current = lei.local_lei_policy(definition)
    result = run(definition, policy_provider=lambda _: current, reader=reader)
    return result, current


def delete(directory, operation, actor):
    definition = lei.define_lei_run(actor=actor,
        authorization_basis="explicit local CLI persisted-original cleanup harness grant/v1")
    context, policy = storage_access(definition, operation)
    storage.LocalOriginalStore(directory).delete(operation, lei.VERSION, context=context, policy=policy)

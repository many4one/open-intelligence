"""Test help for K1 (ADR-079, way 15): a model run with the proof the guard of the model adapter records.

``KnowledgeStore.propose`` stores a run that names originals only with that proof. The tests of the knowledge
layer do not ask a model; ``proven`` makes the proof the way the guard does, through the decision itself
(``decide_model_request``, ``redeem``, ``record_run``), with the results of the local checks handed in as a
guard would report them. If the decision refuses, ``proven`` raises its refusal: such a run is never sent, so
there is nothing to store."""

import hashlib
import uuid

from open_intelligence.data import output, protection
from open_intelligence.data.scope import WorkspaceRegistry

LOCAL_URL = "http://127.0.0.1:11434/v1"
EXTERNAL_URL = "https://models.example.net/v1"
PASSED = tuple((name, "passed", "as a guard reports it") for name in protection.LOCAL_CHECKS)


def proven(ctx, authority, run: dict, originals, *, kind: str = "local", proposals=(), result: str | None = None) -> dict:
    """``run`` with the proof of one decided and answered request over ``originals``, and the answer the
    ``proposals`` are read from (by default the proposals as JSON, as a model would give them)."""
    import json
    if result is None:
        result = json.dumps({"proposals": list(proposals)}, ensure_ascii=False)
    subject = protection.originals_subject(list(originals))
    since = output.begin(ctx)                 # the deletion identity before the run, as the guard takes it (K2)
    if kind == "local":
        WorkspaceRegistry(ctx.root).register_local_runtime(ctx.scope.split(":", 1)[1], base_url=LOCAL_URL,
                                                           runtime="ollama", model="m", actor="tester")
        endpoint, checks = protection.ModelEndpoint(LOCAL_URL + "/chat/completions", ("127.0.0.1",)), PASSED
    else:
        endpoint, checks = protection.ModelEndpoint(EXTERNAL_URL + "/chat/completions", ("203.0.113.5",)), ()
    body = hashlib.sha256(uuid.uuid4().bytes).hexdigest()
    operation = uuid.uuid4().hex
    permit = protection.decide_model_request(ctx, authority, subject, endpoint, body, operation=operation,
                                             checks=checks, env={})
    protection.redeem(permit, ctx=ctx, authority=authority, way=permit.way, operation=operation,
                      content_sha256=body, endpoint=endpoint)
    answer = hashlib.sha256(result.encode()).hexdigest()
    proof = protection.record_run(ctx, authority, uuid.uuid4().hex, [{
        "permit": permit, "transmission": protection.ANSWERED, "answer_sha256": answer,
        "response_sha256": hashlib.sha256(b"response " + result.encode()).hexdigest()}], since=since)
    return {**run, "proof": proof["run"], "result": result}

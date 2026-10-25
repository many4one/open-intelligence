"""Experiment observer only. No reference assertions/evaluation manifest input.

CLI mode executes the production CLI unchanged. Other modes inject exactly one
review fault through existing APIs; their output is explicitly observer-labelled.
"""
import atexit
from dataclasses import replace
import json
import os
from pathlib import Path
import runpy
import sys
import time

audit_path, mode, *args = sys.argv[1:]
root = Path.cwd().resolve()
source_path = root/'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
opens, network = [], []
stored_cli = mode == 'cli' and args[0] == 'read-stored-sec'

def audit(event, values):
    if event in ('socket.connect', 'socket.connect_ex', 'socket.getaddrinfo'):
        network.append(event)
        raise PermissionError('offline experiment')
    if event == 'open' and isinstance(values[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(values[0])).resolve()
        if path.is_relative_to(root/'docs'):
            opens.append(str(path.relative_to(root)))
            if stored_cli or path != source_path:
                raise PermissionError('reference/fallback read forbidden')

sys.addaudithook(audit)
atexit.register(lambda: Path(audit_path).write_text(json.dumps({
    'pid':os.getpid(), 'doc_opens':opens, 'network_events':network})+'\n'))
if mode == 'cli':
    sys.argv = ['open-intelligence', *args]
    runpy.run_module('open_intelligence', run_name='__main__')
    raise SystemExit('unreachable')

import argparse
from open_intelligence.analysis import sec_role as producer
from open_intelligence.core import admission
from open_intelligence.core.foundation import Operation, SourceIdentity, SourceVersion, SourceRestrictions
from open_intelligence.data import persistence as storage
from open_intelligence.runtime import sec_profile as sec, runner
from open_intelligence.runtime.presentation import render_json
from open_intelligence.runtime.records import value

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--source-id', required=True)
parser.add_argument('--sha256', required=True)
parser.add_argument('--byte-length', type=int, required=True)
parser.add_argument('--actor', required=True)
parser.add_argument('--store', type=Path, required=True)
a = parser.parse_args(args)
version = SourceVersion(SourceIdentity(a.source_id), a.sha256, a.byte_length)
d = sec.define_sec_run(a.source, version, actor=a.actor,
    authorization_basis='explicit remediation experiment local harness grant/v1')
policy = sec.local_sec_policy(d)

if mode.startswith('evidence-') or mode == 'revoked-admit':
    if mode.startswith('evidence-'):
        original = producer.propose
        def forged(*args, **kwargs):
            p = original(*args, **kwargs)
            return replace(p, evidence=replace(p.evidence, role=mode.removeprefix('evidence-')))
        producer.propose = forged
    def current(work):
        if mode == 'revoked-admit' and work == 'admit':
            return replace(policy, authorization=replace(policy.authorization, grants=frozenset(
                g for g in policy.authorization.grants
                if not (g.component == admission.COMPONENT and g.operation == Operation.ADMIT))))
        return policy
    result = runner.run(d, policy_provider=current)
    print(render_json(result, policy=policy))
else:
    # An authorized full-original setup Run is historical, not a Claim produced
    # after the source is restricted. Count setup and recovery separately.
    setup = runner.run(d, policy_provider=lambda _: policy)
    capture = setup.artifact('acquire')
    ctx, storage_policy = sec.storage_access(d, 'restricted-original')
    allowed = SourceRestrictions(sec.PURPOSE, frozenset((Operation.READ, Operation.PERSIST)))
    if mode == 'retention-policy':
        storage_policy = replace(storage_policy, restrictions=(allowed,))
        sec.persist_original(setup, a.store, 'restricted-original', context=ctx, policy=storage_policy)
    elif mode == 'stored-restriction':
        storage.LocalOriginalStore(a.store).put('restricted-original', capture.captured,
            capture_context=capture.context, captured_at=int(time.time()), restrictions=allowed,
            provenance={'profile':sec.PROFILE, 'producing_run':d.identity,
                        'run_definition_fingerprint':d.fingerprint},
            limitations=('source newly restricted to reading/retention; no analytical use',),
            context=ctx, policy=replace(storage_policy, restrictions=(allowed,)))
    else:
        raise SystemExit('unsupported observer case')
    stored = storage.LocalOriginalStore(a.store).get('restricted-original', version,
                                                    context=ctx, policy=storage_policy)
    observed = {'record_kind':'observer-labelled restriction exercise', 'setup_run':d.identity,
        'setup_claims_before_restriction':len(sec.SECExecution.claims(setup.artifact)),
        'setup_capture_context':capture.context, 'stored_metadata':stored.metadata,
        'retention_policy':storage_policy, 'recovery_policy_history':[], 'recovery_definition':None}
    actual_run = runner.run
    def traced(definition, **kwargs):
        observed['recovery_definition'] = definition
        provider = kwargs['policy_provider']
        def trace_policy(boundary):
            p = provider(boundary)
            observed['recovery_policy_history'].append({'boundary':boundary, 'policy':p})
            return p
        return actual_run(definition, **{**kwargs, 'policy_provider':trace_policy})
    runner.run = traced
    admitted = []
    actual_admit = admission.evaluate_admission
    def traced_admit(*args, **kwargs):
        result = actual_admit(*args, **kwargs)
        if result.claim:
            admitted.append(result.claim)
        return result
    admission.evaluate_admission = traced_admit
    try:
        result, current_policy = sec.read_original(a.store, 'restricted-original', version,
            actor=a.actor, authorization_basis='fresh broad remediation caller grant/v1')
        observed['recovery_result'] = json.loads(render_json(result, policy=current_policy))
        observed['recovery_refusal'] = None
    except (runner.PreflightRefusal, storage.StorageFailure) as error:
        observed['recovery_result'] = None
        observed['recovery_refusal'] = error if isinstance(error, runner.PreflightRefusal) else error.code
    observed['recovery_admitted_claims'] = len(admitted)
    print(json.dumps(value(observed, full_authority=True), sort_keys=True, separators=(',',':')))

# INV-001-01 baseline — reproducible commands

These are the actual observation commands, not a new application component.
Use a fresh isolated checkout of `a822308692305bedc8f9cb16d2a3c1c625a3dc28`,
with CPython 3.12.14 and the existing lockfile. The working directory is that
checkout. Keep the reference documents and evaluation JSON out of application
inputs. No network/source-acquisition script is executed.

```sh
UV_CACHE_DIR=/workspace/work/uv-cache UV_PYTHON_DOWNLOADS=never uv sync --locked --offline
mkdir -p work/inv001-baseline
git fetch origin research/inv-001-01-application-baseline
git show FETCH_HEAD:docs/research/INV-001-01-baseline/freeze.json > work/inv001-baseline/freeze-template.json
```

The recorded session reused the already populated `/workspace/work/uv-cache`.
The Git fetch obtains only this PR's observer record, not investigation data.
No runtime worker contacts GitHub. Adjust the cache path if replaying elsewhere.
Offline reproduction requires the locked packages already cached; installing
missing dependencies is setup, not a successful application run. The local store
must be fresh; do not overwrite/reuse an operation from an earlier write.

The caller supplies literal source-version bindings and task-scoped harness
authority. The code below includes no finding text, expected roles, quotations,
reference byte ranges, identity decisions or reference/evaluation-file reads.
It cannot create a Claim or an investigative result. Storage metadata records a
local recapture; it does not relabel that time as the original HTTP acquisition.

```sh
cat > work/inv001-baseline/worker.py <<'PY'
"""Command transcript helper: calls existing APIs only; no extraction or references."""
import json
import os
from pathlib import Path
import runpy
import sys
import time

ROOT = Path.cwd().resolve()
MODE = sys.argv[1]
SOURCES = (('SEC', 'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body', '8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f', 14450, 'https://www.sec.gov/Archives/edgar/data/1830081/000110465925010616/primary_doc.xml', 'docs/investigations/INV-001-inputs/verified-acquisition/manifest.json'), ('G1', 'docs/investigations/INV-001-inputs/verified-acquisition/G1.body', 'de26c3e68309fa962c9f7f3f7731d3a3a395685c148d77cbc83aa5be08b99a39', 3996, 'https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82', 'docs/investigations/INV-001-inputs/verified-acquisition/manifest.json'), ('G2', 'docs/investigations/INV-001-inputs/verified-acquisition/G2.body', '8aea2802a489432c3b0d85b2ad0f8838eb35736286f01b7c03ba424be04eca8b', 4003, 'https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22', 'docs/investigations/INV-001-inputs/verified-acquisition/manifest.json'), ('G1-direct', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/success/G1-direct.body', '995cfc12084a0c8927e298e019829eba28cf457e6cde04ed689d716ecbeafb2d', 532, 'https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82/direct-parent-reporting-exception', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/manifest.json'), ('G1-ultimate', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/success/G1-ultimate.body', 'eeeec0f78e6564596ac9c09fcb0d83c52229a11e29b4a740e909ae66bf6456de', 536, 'https://api.gleif.org/api/v1/lei-records/2549009GCAXB65G4OZ82/ultimate-parent-reporting-exception', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/manifest.json'), ('G2-direct', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/success/G2-direct.body', 'd7552e1f8dedeeb6bf361c34b290759604fb5af1f8aaa0ef35d321096e867e93', 533, 'https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22/direct-parent-reporting-exception', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/manifest.json'), ('G2-ultimate', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/success/G2-ultimate.body', '56da589e83aed2401d450e8917ae70622a0c3f7a279d65c11a8c7e13af6ed7d0', 537, 'https://api.gleif.org/api/v1/lei-records/984500967FB0F9003A22/ultimate-parent-reporting-exception', 'docs/investigations/INV-001-inputs/gleif-parent-exceptions/manifest.json'))
PURPOSE = 'INV-001 existing-API baseline'
ACTOR = 'Codex task operator'
BASIS = 'explicit task authorization for bounded local capture/reference/persistence; existing caller-supplied harness'
doc_opens, network_attempts = [], []
allowed = {(ROOT / s[1]).resolve() for s in SOURCES} if MODE == 'write' else set()


def observe(event, args):
    if event in ('socket.connect', 'socket.connect_ex', 'socket.getaddrinfo'):
        network_attempts.append(event)
        raise PermissionError('offline baseline')
    if event == 'open' and isinstance(args[0], (str, bytes, os.PathLike)):
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(ROOT / 'docs'):
            doc_opens.append(str(path.relative_to(ROOT)))
            if path not in allowed:
                raise PermissionError('reference and original files excluded from this phase')


sys.addaudithook(observe)
if MODE == 'cli':
    sys.argv = ['open-intelligence', *sys.argv[2:]]
    runpy.run_module('open_intelligence', run_name='__main__')
    raise SystemExit(0)

from open_intelligence.core.foundation import (
    ExecutionContext, Grant, Operation, SourceIdentity, SourceLocation,
    SourceRestrictions, SourceVersion, TestAuthorization, digest,
)
from open_intelligence.data import local_sources as local, persistence as storage
from open_intelligence.runtime.definition import PolicySnapshot, define_run, processor_configuration
from open_intelligence.runtime.records import value


def authorize(version, component, operations):
    return TestAuthorization(ACTOR, BASIS, PURPOSE,
        frozenset(Grant(component, op, version) for op in operations))


if MODE == 'selector':
    try:
        define_run(ROOT, actor=ACTOR, authorization_basis=BASIS, dataset='INV-001')
    except ValueError as error:
        print(json.dumps({'entry_point': 'runtime.definition.define_run', 'refused': str(error),
                          'doc_opens': doc_opens, 'network_attempts': network_attempts}))
        raise SystemExit(2)
    raise RuntimeError('Unexpected INV-001 dataset acceptance')

store = storage.LocalOriginalStore(ROOT / 'work/inv001-baseline/store')
rows = []
for sid, path, sha, size, url, http_manifest in SOURCES:
    version = SourceVersion(SourceIdentity(url), sha, size)
    operations = frozenset((Operation.READ, Operation.PROCESS, Operation.REFERENCE, Operation.PERSIST))
    restriction = SourceRestrictions(PURPOSE, operations)
    context = ExecutionContext(local.COMPONENT, 'baseline/' + sid + '/capture', PURPOSE,
                               processor_configuration(local.MAX_SOURCE_BYTES))
    request = local.SourceRequest(ROOT / path, version, restriction)
    storage_context = ExecutionContext(storage.COMPONENT, 'baseline/' + sid + '/storage',
                                       PURPOSE, storage.CONFIGURATION)
    policy = PolicySnapshot(authorize(version, storage.COMPONENT, (Operation.READ, Operation.PERSIST)),
                            (restriction,), True, True)
    if MODE == 'write':
        captured = local.acquire_local(request, context=context,
            authorization=authorize(version, local.COMPONENT, operations))
        row = {'id': sid, 'state': captured.state, 'processed_bytes': captured.processed_bytes,
               'complete': captured.complete, 'limitations': captured.limitations,
               'context': value(captured.context)}
        if captured.captured is None or not captured.complete:
            rows.append(row)
            continue
        resolved = local.LocalSourceReferences((captured,)).resolve(SourceLocation(version, 0, size),
            context=context, authorization=authorize(version, local.COMPONENT, (Operation.REFERENCE,)))
        row['reference'] = {'reasons': resolved.reasons, 'byte_length': len(resolved.content or b''),
            'sha256': digest(resolved.content or b''), 'matches_capture': resolved.content == captured.captured.original,
            'processing_context': value(resolved.processing_context)}
        if sid == 'SEC':
            denied = local.acquire_local(request, context=context, authorization=None)
            row['capture_without_authority'] = {'state': denied.state, 'captured': denied.captured is not None,
                                               'limitations': denied.limitations}
            denied_reference = local.LocalSourceReferences((captured,)).resolve(
                SourceLocation(version, 0, size), context=context, authorization=None)
            row['reference_without_authority'] = {'payload_returned': denied_reference.content is not None,
                                                  'reasons': denied_reference.reasons}
        row['storage_operation'] = store.put('baseline-' + sid, captured.captured,
            capture_context=captured.context, captured_at=int(time.time()), restrictions=restriction,
            provenance={'source_url': url, 'original_http_manifest': http_manifest,
                'origin_commit': 'a822308692305bedc8f9cb16d2a3c1c625a3dc28',
                'capture_kind': 'local recapture of committed original; no fresh HTTP acquisition'},
            limitations=('integrity is not authenticity or factual accuracy',
                         'original bytes and descriptive context only; no Claims, Run or business interpretation'),
            context=storage_context, policy=policy)
    elif MODE == 'read':
        stored = store.get('baseline-' + sid, version, context=storage_context, policy=policy)
        row = {'id': sid, 'byte_length': len(stored.captured.original),
               'sha256': digest(stored.captured.original), 'version': value(stored.captured.version),
               'metadata': stored.metadata}
        if sid == 'SEC':
            try:
                store.get('baseline-' + sid, version, context=storage_context, policy=None)
            except storage.StorageFailure as error:
                row['read_without_authority'] = {'refused': error.code, 'payload_returned': False}
    else:
        raise ValueError('Unknown phase')
    rows.append(row)

print(json.dumps({'mode': MODE, 'pid': os.getpid(), 'rows': rows,
    'doc_opens': doc_opens, 'network_attempts': network_attempts,
    'investigation_claim_producer_invoked': False, 'core_admission_invoked': False,
    'analytical_run_created': False}, sort_keys=True))
PY
```

Freeze the application commit, lock/runtime configuration, seven original
lengths/digests and v0.3/v0.4 reference digests **before execution**. The committed
[freeze record](freeze.json) is the observed session's freeze; it is not consumed
by the application. For a new reproduction, prepare a new observer-side record
with those same bindings and current setup paths. The worker's documented
configuration is already literal; no evaluation manifest feeds it.

Prepare a new observer freeze from the reviewed template, verifying inputs and
code before starting any worker. Only the observer reads this template:

```sh
.venv/bin/python - <<'PY'
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json, platform, subprocess
base = Path("work/inv001-baseline")
f = json.loads((base / "freeze-template.json").read_bytes())
assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == f["application_commit"]
for item in f["sources"] + f["modules"] + f["evaluation_only_references"]:
    assert sha256(Path(item["path"]).read_bytes()).hexdigest() == item["sha256"]
assert sha256((base / "worker.py").read_bytes()).hexdigest() == f["worker_sha256"]
f["frozen_at_utc"] = datetime.now(timezone.utc).isoformat()
f["python"], f["platform"] = platform.python_version(), platform.platform()
(base / "freeze.json").write_text(json.dumps(f, indent=2) + "\n")
PY
```

The following is the actual Linux parent-process measurement driver. It reads
and updates only the observer's freeze before starting any worker. It records
fresh child PIDs, exit status, monotonic wall time and `wait4` CPU/RSS/IO usage.
It uses no findings or reference content. Its seven commands are also listed in
`freeze.json`; each child gets only a mode and CLI arguments. The 60-second
observer timeout is not a new production Runtime/storage limit.

```sh
cat > work/inv001-baseline/execute.py <<'PY'
"""Record one fresh process per existing-interface call; compare references later."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import time

root=Path.cwd(); output=root/'work/inv001-baseline'
worker=str(output/'worker.py'); python=str(root/'.venv/bin/python')
actor='Codex task operator'
sec='docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
specs=[('cli-help',['cli','--help']),
       ('cli-sec',['cli','analyze-lei','--actor',actor,'--source',sec,'--json']),
       ('cli-store-sec',['cli','persist-lei','--actor',actor,'--store',str(output/'unsupported-cli-store'),
           '--storage-operation','inv001-sec','--source',sec]),
       ('api-selector',['selector']),('api-capture-store',['write']),
       ('api-restart-read',['read']),
       ('cli-positive-control',['cli','analyze-lei','--actor',actor,'--json'])]
fpath=output/'freeze.json';freeze=json.loads(fpath.read_bytes())
freeze['commands']=[{'id':sid,'argv':[python,worker,*args]} for sid,args in specs]
freeze['commands_frozen_at_utc']=datetime.now(timezone.utc).isoformat()
fpath.write_text(json.dumps(freeze,indent=2)+'\n')
measurements=[]
for sid,args in specs:
    stdout=output/(sid+'.stdout');stderr=output/(sid+'.stderr')
    started=datetime.now(timezone.utc).isoformat();tick=time.perf_counter()
    with stdout.open('wb') as out,stderr.open('wb') as err:
        process=subprocess.Popen([python,worker,*args],stdout=out,stderr=err,start_new_session=True)
        timeout=False
        while True:
            pid,status,usage=os.wait4(process.pid,os.WNOHANG)
            if pid:break
            if time.perf_counter()-tick>60:
                timeout=True;os.killpg(process.pid,signal.SIGKILL)
                pid,status,usage=os.wait4(process.pid,0);break
            time.sleep(0.01)
        process.returncode=os.waitstatus_to_exitcode(status)
    row={'id':sid,'pid':pid,'argv':[python,worker,*args],'started_at_utc':started,
        'finished_at_utc':datetime.now(timezone.utc).isoformat(),'exit_code':process.returncode,
        'timeout':timeout,'elapsed_seconds':time.perf_counter()-tick,
        'user_seconds':usage.ru_utime,'system_seconds':usage.ru_stime,
        'peak_rss_kib':usage.ru_maxrss,'filesystem_input_blocks':usage.ru_inblock,
        'filesystem_output_blocks':usage.ru_oublock,'stdout_bytes':stdout.stat().st_size,
        'stderr_bytes':stderr.stat().st_size}
    measurements.append(row)
    print(json.dumps(row),flush=True)
    if sid in ('api-capture-store','api-restart-read','cli-positive-control') and process.returncode:
        print(stderr.read_text(),flush=True)
        break
(output/'measurements.json').write_text(json.dumps(measurements,indent=2)+'\n')
PY
.venv/bin/python work/inv001-baseline/execute.py
```

After all child processes finish, an **external assessment** may read the frozen
references and compare them with the saved stdout/stderr. That assessment checks
capture/reference/restart digests, source identities and producer/Run absence;
it does not supply new Claims to Core or rerun the application with answers.
The [results](results.json) contain extracted observed metadata, control-Run
summary, output hashes and per-command measurements. Full raw logs and the SQLite
database remain only in ignored `work/inv001-baseline/`; they are not PR inputs.
New runs legitimately change PIDs, UUIDs, timestamps, timings and output hashes.
The source digests and supported/blocked conclusions should remain assessable.

`write` allows Python audit `open` events only for the seven original files under
`docs/`; `read`, `selector` and `cli` allow none. Python network-connect/name-lookup
events are refused. This is an observation guard, not hostile-process isolation.
The reader cannot fall back to the repository's original source files. The
production store still enforces current caller-supplied policy and byte integrity.

To replay individual commands after preparing the helper:

```sh
.venv/bin/python work/inv001-baseline/worker.py cli --help
.venv/bin/python work/inv001-baseline/worker.py cli analyze-lei --actor 'Codex task operator' --source docs/investigations/INV-001-inputs/verified-acquisition/SEC.body --json
.venv/bin/python work/inv001-baseline/worker.py cli persist-lei --actor 'Codex task operator' --store work/inv001-baseline/unsupported-cli-store --storage-operation inv001-sec --source docs/investigations/INV-001-inputs/verified-acquisition/SEC.body
.venv/bin/python work/inv001-baseline/worker.py selector
.venv/bin/python work/inv001-baseline/worker.py write
.venv/bin/python work/inv001-baseline/worker.py read
.venv/bin/python work/inv001-baseline/worker.py cli analyze-lei --actor 'Codex task operator' --json
```

The two unsupported CLI commands and unknown dataset selector are expected to
exit 2, not be treated as shell-sequence success. Use the driver to preserve all
statuses and continue to independent supported probes. Choose either the driver
or an individual fresh-store sequence; do not repeat the write on the same store.
The final CLI command is explicitly a **bundled LEI positive control**, not an
INV-001 run. Do not substitute its six Claims for F1–F3.

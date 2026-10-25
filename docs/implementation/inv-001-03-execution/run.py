"""Finite external observer: execute production CLI, then compare separately."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import signal
import subprocess
import time

from open_intelligence.analysis import sec_role


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat()


parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
a = parser.parse_args()
root = Path.cwd().resolve()
base = a.output.resolve()
base.mkdir(parents=True, exist_ok=False)
if subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', 'src', 'tests']).returncode:
    raise SystemExit('Commit production/tests before the execution freeze')
original = root/'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
body = original.read_bytes()
assert (len(body), sha256(body).hexdigest()) == (14450, '8da12be8c382e595528d2ed2de6df49b5c2510b73a96718af1699a939dc8f24f')
manifest_path = root/'docs/investigations/INV-001-inputs/verified-acquisition/manifest.json'
manifest = json.loads(manifest_path.read_bytes())
acquisition, = [x for x in manifest['attempts'] if x['source_id'] == 'SEC']
identity = acquisition['requested_url']
source = {'identity': identity, 'path': str(original), 'sha256': sha256(body).hexdigest(), 'byte_length': len(body)}
# Mutations are test inputs in scratch space; the original is never edited.
negative = body.replace(b') purchased 103,333,333', b') did not purchase 103,333,333')
(base/'negated.xml').write_bytes(negative)
dtd = body.replace(b'<edgarSubmission', b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/blocked.dtd"><edgarSubmission', 1)
(base/'dtd.xml').write_bytes(dtd)
malformed = body.replace(b'</edgarSubmission>', b'')
(base/'malformed.xml').write_bytes(malformed)
common = ['--source-id', identity, '--sha256', source['sha256'], '--byte-length', '14450',
          '--actor', 'codex-inv001-f3-operator', '--role-scope', 'first-two-and-purchase', '--json']
store = ['--store', str(base/'store'), '--storage-operation', 'inv001-f3-original']

def rebound(path, data):
    return ['analyze-sec', '--source', str(path), '--source-id', identity, '--sha256', sha256(data).hexdigest(),
            '--byte-length', str(len(data)), '--actor', 'codex-inv001-f3-operator', '--role-scope', 'first-two-and-purchase', '--json']

mutations = {
    'quantity-rebound': body.replace(b') purchased 103,333,333', b') purchased 103,333,334'),
    'contradiction-rebound': body.replace(b'do not have the right', b'have the right'),
    'ambiguous-rebound': body.replace(b'</fundsSource>', b'</fundsSource><fundsSource>Different purchase</fundsSource>'),
}
for name, data in mutations.items():
    (base/(name+'.xml')).write_bytes(data)
old_store = ['--store', str(base/'old-store'), '--storage-operation', 'inv001-f2-original']
old_scope = [*common[:-3], '--role-scope', 'first-two', '--json']
specs = [
    ('original', 'original', ['analyze-sec', '--source', str(original), *common, *store]),
    ('recovery', 'stored', ['read-stored-sec', *common, *store]),
    ('first-only', 'original', ['analyze-sec', '--source', str(original), *common[:-3], '--role-scope', 'first', '--json']),
    ('first-two', 'original', ['analyze-sec', '--source', str(original), *old_scope, *old_store]),
    ('denied-expansion', 'stored', ['read-stored-sec', *common, *old_store]),
    ('modified-old-pin', 'negative', ['analyze-sec', '--source', str(base/'negated.xml'), *common]),
    ('negated-rebound', 'negative', rebound(base/'negated.xml', negative)),
    *[(name, 'negative', rebound(base/(name+'.xml'), data)) for name, data in mutations.items()],
    ('external-dtd', 'negative', rebound(base/'dtd.xml', dtd)),
    ('malformed-xml', 'negative', rebound(base/'malformed.xml', malformed)),
    ('missing-original', 'negative', ['analyze-sec', '--source', str(base/'missing.xml'), *common]),
    ('denied-storage', 'stored', ['read-stored-sec', *common, *store, '--deny-storage-read']),
]

guard = root/'docs/implementation/inv-001-01-execution/cli_guard.py'
paths = [Path(p) for p in subprocess.check_output(['git', 'ls-files', 'src', 'pyproject.toml', 'uv.lock']).decode().splitlines()]
references = [Path('docs/investigations/INV-001-reference-v0.3.md'), Path('docs/investigations/INV-001-evidence-manifest-v0.3.json')]
freeze = {'record_kind':'external execution freeze; never application input', 'frozen_at_utc':stamp(),
    'application_commit':subprocess.check_output(['git', 'rev-parse', 'HEAD']).decode().strip(),
    'main_baseline':'05433ed88178538c4bfa2089f0ceecc88033c5c6',
    'production_sha256':{str(p):digest(p) for p in paths}, 'reference_sha256':{str(p):digest(p) for p in references},
    'source':source, 'acquisition_manifest_sha256':digest(manifest_path), 'acquisition':acquisition,
    'configuration':dict(sec_role.configuration('first-two-and-purchase')), 'xml_limits':repr(sec_role.LIMITS),
    'guard_path':str(guard.relative_to(root)), 'guard_sha256':digest(guard),
    'commands':[{'id':sid, 'mode':mode, 'argv':args} for sid, mode, args in specs]}
(base/'freeze.json').write_text(json.dumps(freeze, indent=2)+'\n')
measurements = []
for sid, mode, args in specs:
    started, tick = stamp(), time.perf_counter()
    audit_path = base/(sid+'.audit.json')
    argv = [str(root/'.venv/bin/python'), str(guard), str(audit_path), mode, *args]
    with (base/(sid+'.stdout')).open('wb') as stdout, (base/(sid+'.stderr')).open('wb') as stderr:
        process = subprocess.Popen(argv, stdout=stdout, stderr=stderr, start_new_session=True,
                                   env={**os.environ, 'PYTHONDONTWRITEBYTECODE':'1'})
        timed_out = False
        while True:
            pid, status, usage = os.wait4(process.pid, os.WNOHANG)
            if pid:
                break
            if time.perf_counter()-tick > 20:
                timed_out = True
                os.killpg(process.pid, signal.SIGKILL)
                pid, status, usage = os.wait4(process.pid, 0)
                break
            time.sleep(0.01)
        process.returncode = os.waitstatus_to_exitcode(status)
    entry = {'id':sid, 'pid':pid, 'argv':argv, 'started_at_utc':started, 'finished_at_utc':stamp(),
        'wall_seconds':time.perf_counter()-tick, 'user_seconds':usage.ru_utime, 'system_seconds':usage.ru_stime,
        'peak_rss_kib':usage.ru_maxrss, 'exit_code':process.returncode, 'observer_timeout':timed_out,
        'stdout_sha256':digest(base/(sid+'.stdout')), 'stdout_bytes':(base/(sid+'.stdout')).stat().st_size,
        'stderr':(base/(sid+'.stderr')).read_text(), 'audit':json.loads(audit_path.read_bytes())}
    measurements.append(entry)
(base/'measurements.json').write_text(json.dumps(measurements, indent=2)+'\n')
print(json.dumps({'executed':len(measurements), 'application_commit':freeze['application_commit'], 'output':str(base)}))

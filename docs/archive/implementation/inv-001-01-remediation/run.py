"""Finite reproduction of this remediation cycle, outside production code.

Run at repository root with --output pointing to a fresh work directory. Workers
receive original/version/authority only; frozen references are comparison-only.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, default=Path('work/sec-role-remediation'))
a = parser.parse_args()
root = Path.cwd(); base = a.output.resolve()
if subprocess.run(['git','diff','--quiet','HEAD','--','src','pyproject.toml','uv.lock']).returncode:
    raise SystemExit('commit production bytes before freezing an execution')
if base.exists():
    raise SystemExit('a fresh output/store directory is required')
base.mkdir(parents=True)
worker = base/'worker.py'; shutil.copyfile(Path(__file__).with_name('worker.py'), worker)
source_path = Path('docs/investigations/INV-001-inputs/verified-acquisition/SEC.body')
body = source_path.read_bytes()
acquisition = json.loads(source_path.with_name('manifest.json').read_bytes())
sec, = [x for x in acquisition['attempts'] if x['source_id']=='SEC']
assert len(body)==sec['byte_length']==14450 and sha256(body).hexdigest()==sec['sha256']
source = {'path':str(source_path), 'identity':sec['final_url'], 'sha256':sec['sha256'], 'byte_length':len(body)}
def integrity(path):
    data = path.read_bytes()
    return {'path':str(path), 'byte_length':len(data), 'sha256':sha256(data).hexdigest()}
version = ['--source-id',source['identity'],'--sha256',source['sha256'],'--byte-length',str(len(body)),
           '--actor','Codex remediation task operator']
store = ['--store',str(base/'original-store'),'--storage-operation','real-original']
specs = []
def add(name, mode, args, mutation, expected_exit, expected_claims=0):
    specs.append({'id':name,'mode':mode,'argv':args,'mutation_or_injection':mutation,
                  'expected_exit':expected_exit,'expected_claims':expected_claims})
add('original','cli',['analyze-sec','--source',str(source_path),*version,*store,'--json'],
    'unchanged original; caller-bound frozen version; full explicit local grants/restrictions',0,1)
add('recovery','cli',['read-stored-sec',*version,*store,'--json'],
    'new CLI process; all repository document/source reads denied; stored original only',0,1)
mutations = {
 'negated-occupation':(body.replace(b'The principal occupation of ',b'It is false that The principal occupation of ',1),
    'prepend It is false that to the original occupation clause'),
 'void-signature':(body.replace(b'<signatureDetails>',b'<signatureDetails><commentText>This signature is void. The role below is an obsolete example.</commentText>',1),
    'insert the exact review void/obsolete notice as first signatureDetails child'),
 'contradictory-role':(body.replace(b'Title: President',b'Title: Contradictory role',1),
    'change first signature role while retaining occupation; correct new version pin'),
 'malformed-xml':(body.replace(b'</edgarSubmission>',b'',1),'remove root closing tag'),
 'external-dtd':(body.replace(b'<edgarSubmission',b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/blocked.dtd"><edgarSubmission',1),
    'insert an external DTD declaration; network denied by observation hook'),
 'different-event-date':(body.replace(b'<dateOfEvent>02/07/2025',b'<dateOfEvent>02/06/2025',1),
    'change only event date; supported-profile equality restriction, not SEC validity'),
 'test-status':(body.replace(b'<liveTestFlag>LIVE</liveTestFlag>',b'<liveTestFlag>TEST</liveTestFlag>',1),'LIVE to TEST'),
 'duplicate-details':(body.replace(b'</signatureDetails>',b'</signatureDetails><signatureDetails/>',1),'add empty second details container'),
 'qualified-title-attribute':(body.replace(b'<title>',b'<title status="void">',1),'add status=void attribute to first title'),
}
for name,(changed,description) in mutations.items():
    assert changed != body
    path=base/(name+'.xml'); path.write_bytes(changed)
    bound=['--source-id',source['identity'],'--sha256',sha256(changed).hexdigest(),
           '--byte-length',str(len(changed)),'--actor','Codex remediation task operator']
    add(name,'cli',['analyze-sec','--source',str(path),*bound,'--json'],description,1)
add('modified-old-pin','cli',['analyze-sec','--source',str(base/'contradictory-role.xml'),*version,'--json'],
    'modified source under unchanged original digest/length pin',1)
add('missing-original','cli',['analyze-sec','--source',str(base/'missing.xml'),*version,'--json'],'absent local file',1)
add('denied-storage-read','cli',['read-stored-sec',*version,*store,'--deny-storage-read','--json'],
    'fresh caller explicitly lacks storage READ grant; no stdout payload',2)
for name,description in [
 ('evidence-contradicts','replace only proposed Evidence.role with contradicts'),
 ('evidence-context','replace only proposed Evidence.role with context'),
 ('evidence-qualifies','replace only proposed Evidence.role with qualifies'),
 ('revoked-admit','revoke current Core ADMIT grant at admit boundary'),
 ('retention-policy','retain with READ/PERSIST-only current source restriction, then attempt broad-grant recovery'),
 ('stored-restriction','store READ/PERSIST-only restriction through existing storage API, then broad-grant recovery')]:
    add(name,name,['--source',str(source_path),*version,'--store',str(base/(name+'-store'))],description,0)
references = [Path('docs/investigations/INV-001-reference-v0.3.md'),
              Path('docs/investigations/INV-001-evidence-manifest-v0.3.json')]
from open_intelligence.analysis import sec_role
freeze = {'application_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
    'reviewed_head':'f2c68db2ac68a1d06a6c8251e439759d8a22ff49','source':source,
    'modules':[integrity(p) for p in sorted(Path('src').rglob('*.py'))]+[integrity(Path('pyproject.toml')),integrity(Path('uv.lock'))],
    'reference_for_external_comparison_only':[integrity(p) for p in references],
    'observer_files':[integrity(Path(__file__).resolve().relative_to(root)),
                      integrity(Path(__file__).resolve().with_name('worker.py').relative_to(root)),
                      integrity(Path(__file__).resolve().with_name('compare.py').relative_to(root))],
    'actual_extraction_configuration':sec_role.configuration(),'worker_sha256':sha256(worker.read_bytes()).hexdigest(),
    'cases':specs,'frozen_at_utc':datetime.now(timezone.utc).isoformat()}
(base/'freeze.json').write_text(json.dumps(freeze,indent=2)+'\n')
measurements=[]
for spec in specs:
    name=spec['id']; audit=base/(name+'.audit.json')
    cmd=[sys.executable,str(worker),str(audit),spec['mode'],*spec['argv']]
    tick=time.perf_counter(); started=datetime.now(timezone.utc).isoformat()
    with (base/(name+'.stdout')).open('wb') as out,(base/(name+'.stderr')).open('wb') as err:
        p=subprocess.Popen(cmd,stdout=out,stderr=err,start_new_session=True)
        while True:
            pid,status,usage=os.wait4(p.pid,os.WNOHANG)
            if pid:break
            if time.perf_counter()-tick>30:
                os.killpg(p.pid,signal.SIGKILL);pid,status,usage=os.wait4(p.pid,0);break
            time.sleep(0.01)
        p.returncode=os.waitstatus_to_exitcode(status)
    raw=(base/(name+'.stdout')).read_bytes()
    row={'id':name,'command':cmd,'pid':pid,'started_at_utc':started,
         'finished_at_utc':datetime.now(timezone.utc).isoformat(),'exit_code':p.returncode,
         'wall_seconds':time.perf_counter()-tick,'user_seconds':usage.ru_utime,'system_seconds':usage.ru_stime,
         'peak_rss_kib':usage.ru_maxrss,'stdout_bytes':len(raw),'stdout_sha256':sha256(raw).hexdigest(),
         'stderr':(base/(name+'.stderr')).read_text(),'audit':json.loads(audit.read_bytes())}
    measurements.append(row); print(name,p.returncode,flush=True)
(base/'measurements.json').write_text(json.dumps(measurements,indent=2)+'\n')

from datetime import datetime, timezone
from hashlib import sha256
import json,os,signal,subprocess,time
from pathlib import Path

root=Path.cwd();base=root/'work/sec-role-execution';f=json.loads((base/'freeze.json').read_bytes())
source=f['source'];version=['--source-id',source['identity'],'--sha256',source['sha256'],'--byte-length',str(source['byte_length']),'--actor','Codex task operator']
storage=['--store',str(base/'store'),'--storage-operation','inv001-sec-original']
bad=(base/'contradictory.xml').read_bytes();forbidden=(base/'forbidden.xml').read_bytes()
specs=[('real-original','original',['analyze-sec','--source',source['path'],*version,*storage,'--json']),
 ('fresh-process-recovery','stored',['read-stored-sec',*version,*storage,'--json']),
 ('modified-old-version','negative',['analyze-sec','--source',str(base/'contradictory.xml'),*version,'--json']),
 ('contradiction-rebound','negative',['analyze-sec','--source',str(base/'contradictory.xml'),*version[:-6],
    '--sha256',sha256(bad).hexdigest(),'--byte-length',str(len(bad)),'--actor','Codex task operator','--json']),
 ('forbidden-xml','negative',['analyze-sec','--source',str(base/'forbidden.xml'),'--source-id','negative-dtd',
    '--sha256',sha256(forbidden).hexdigest(),'--byte-length',str(len(forbidden)),'--actor','Codex task operator','--json']),
 ('missing-original','negative',['analyze-sec','--source',str(base/'missing.xml'),*version,'--json'])]
# Build the rebinding explicitly; no expected finding is supplied to any process.
specs[3]=('contradiction-rebound','negative',['analyze-sec','--source',str(base/'contradictory.xml'),
 '--source-id',source['identity'],'--sha256',sha256(bad).hexdigest(),'--byte-length',str(len(bad)),
 '--actor','Codex task operator','--json'])
f['commands']=[{'id':sid,'argv':args} for sid,mode,args in specs]
f['guard_sha256']=sha256((base/'cli_guard.py').read_bytes()).hexdigest()
f['commands_frozen_at_utc']=datetime.now(timezone.utc).isoformat();(base/'freeze.json').write_text(json.dumps(f,indent=2)+'\n')
results=[]
for sid,mode,args in specs:
    start=datetime.now(timezone.utc).isoformat();tick=time.perf_counter()
    audit=base/(sid+'.audit.json')
    with (base/(sid+'.json')).open('wb') as out,(base/(sid+'.stderr')).open('wb') as err:
        p=subprocess.Popen([str(root/'.venv/bin/python'),str(base/'cli_guard.py'),str(audit),mode,*args],stdout=out,stderr=err,start_new_session=True)
        while True:
            pid,status,usage=os.wait4(p.pid,os.WNOHANG)
            if pid:break
            if time.perf_counter()-tick>30:
                os.killpg(p.pid,signal.SIGKILL);pid,status,usage=os.wait4(p.pid,0);break
            time.sleep(0.01)
        p.returncode=os.waitstatus_to_exitcode(status)
    entry={'id':sid,'pid':pid,'started_at_utc':start,'finished_at_utc':datetime.now(timezone.utc).isoformat(),
        'exit_code':p.returncode,'wall_seconds':time.perf_counter()-tick,'user_seconds':usage.ru_utime,
        'system_seconds':usage.ru_stime,'peak_rss_kib':usage.ru_maxrss,
        'stdout_bytes':(base/(sid+'.json')).stat().st_size,'stderr':(base/(sid+'.stderr')).read_text(),
        'audit':json.loads(audit.read_bytes())}
    results.append(entry);print(json.dumps(entry),flush=True)
(base/'measurements.json').write_text(json.dumps(results,indent=2)+'\n')

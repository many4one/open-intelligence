"""Actions orchestrator; fixed fixture gates, eight immutable PDF inputs."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from common import write,slug,sha

ROOT=Path('work/e7a');OUT=ROOT/'output'
COMPOSE=['docker','compose','-f','experiments/opensearch/e7a/compose.yaml']

def server_stats():
    p=subprocess.run(COMPOSE+['exec','-T','tika','sh','-c','cat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.peak /sys/fs/cgroup/cpu.stat'],capture_output=True,text=True,timeout=15)
    if p.returncode:return None
    lines=p.stdout.splitlines()
    return {'memory_current':int(lines[0]),'memory_peak_cumulative':int(lines[1]),
            'cpu_usage_usec':int(next(l.split()[1] for l in lines if l.startswith('usage_usec ')))}

def execute(method,input_name,output_name,timeout=1200):
    service='docling' if method=='C' else 'tools'
    command=COMPOSE+['run','--rm','--no-deps',service,'/experiment/worker.py',method,'/input/'+input_name,'/output/'+output_name]
    start=time.monotonic();samples=[];stop=threading.Event()
    def monitor():
        while not stop.is_set():
            value=server_stats()
            if value:samples.append({'elapsed_seconds':time.monotonic()-start,**value})
            stop.wait(.25)
    thread=threading.Thread(target=monitor,daemon=True) if method=='B' else None
    if thread:thread.start()
    log=OUT/'logs'/output_name.replace('/','-');log.parent.mkdir(parents=True,exist_ok=True)
    with log.with_suffix('.log').open('w') as f:
        try:p=subprocess.run(command,stdout=f,stderr=subprocess.STDOUT,timeout=timeout);code=p.returncode
        except subprocess.TimeoutExpired:code=124
    stop.set()
    if thread:thread.join(timeout=20)
    record={'exit_code':code,'dispatcher_wall_seconds':time.monotonic()-start,'command':command,
            'server_samples':samples,'server_sample_interval_target_seconds':.25 if method=='B' else None}
    if samples:
        record['server_cpu_seconds_observed_delta']=(samples[-1]['cpu_usage_usec']-samples[0]['cpu_usage_usec'])/1e6
        record['server_ram_sampled_max_bytes']=max(s['memory_current'] for s in samples)
        record['server_peak_cumulative_bytes']=samples[-1]['memory_peak_cumulative']
    write(OUT/(output_name+'-dispatcher.json'),record)
    path=OUT/(output_name+'.json')
    if not path.exists():write(path,{'method':method,'status':'failed','error':'Worker exit '+str(code),'text':''})
    return code==0 and json.loads(path.read_text())['status'] in ('ok','partial')

def main():
    manifest=json.load(open(ROOT/'input/input-manifest.json'));setup=json.load(open(ROOT/'setup.json'))
    OUT.mkdir(parents=True,exist_ok=True);gates={};runs=[]
    for method in 'ABC':
        if setup.get(method)!='ready':
            gates[method]={'status':'blocked','reason':setup.get(method+'_error','image/models/server unavailable')};continue
        ok=execute(method,'sample-report.pdf','smoke/'+method,timeout=600)
        if method=='B' and ok:ok=execute(method,'long-smoke.pdf','smoke/B-long',timeout=600)
        gates[method]={'status':'ready' if ok else 'blocked','reason':None if ok else 'Fixture smoke failed; see full logs'}
    write(OUT/'smoke-gates.json',gates)
    for document in manifest['documents']:
        for method in 'ABC':
            name='full/'+slug(document['doc_id'])+'/'+method
            if document['status']!='ready' or gates.get(method,{}).get('status')!='ready':
                write(OUT/(name+'.json'),{'method':method,'status':'blocked','doc_id':document['doc_id'],
                      'reason':document.get('error') if document['status']!='ready' else gates[method]['reason'],'text':''})
                continue
            ok=execute(method,document['file'],name)
            runs.append({'doc_id':document['doc_id'],'method':method,'success':ok})
            assert sha((ROOT/'input'/document['file']).read_bytes())==document['sha256'],'Input PDF changed'
    write(OUT/'execution.json',{'fixture_gates':gates,'runs':runs,'complete_methods':
        {m:sum(r['success'] for r in runs if r['method']==m) for m in 'ABC'}})
    print(json.dumps({'gates':gates,'completed':len(runs)}))

if __name__=='__main__':main()

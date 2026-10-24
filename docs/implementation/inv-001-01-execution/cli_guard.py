"""CLI observation only: no extraction, proposal creation or reference input."""
import atexit
import json
import os
from pathlib import Path
import runpy
import sys

root=Path.cwd().resolve()
audit_path=Path(sys.argv[1]);mode=sys.argv[2]
opens=[];network=[]
original=root/'docs/investigations/INV-001-inputs/verified-acquisition/SEC.body'
def audit(event,args):
    if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo'):
        network.append(event);raise PermissionError('offline execution')
    if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
        path=Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(root/'docs'):
            opens.append(str(path.relative_to(root)))
            if mode!='original' or path!=original:
                raise PermissionError('no reference/original fallback reads in this phase')
sys.addaudithook(audit)
atexit.register(lambda:audit_path.write_text(json.dumps({'pid':os.getpid(),'doc_opens':opens,'network_events':network})+'\n'))
sys.argv=['open-intelligence',*sys.argv[3:]]
runpy.run_module('open_intelligence',run_name='__main__')

"""Actions server/client/host resources with explicit cumulative-peak caveats."""
import json
import os
from pathlib import Path
from common import load,write

p=Path('work/e7b/output');lines=(p/'server-cgroup.txt').read_text().splitlines() if (p/'server-cgroup.txt').is_file() else []
values={k:int(v) for line in lines[1:] for k,v in [line.split()]} if lines else None
usage=load(p/'host-resources.json') if (p/'host-resources.json').exists() else {}
write(p/'resources-b.json',{'server_memory_peak_bytes':int(lines[0]) if lines else None,'server_cpu_stat':values,
    'client':load(p/'client-resources.json'),'node_phase_snapshots':load(p/'node-resources.json'),
    'host_diagnosis_and_matching':usage,'representation':load(p/'representation.json'),
    'import_search_diagnostic_wall_seconds':int(os.environ['E7B_SEARCH_SECONDS']),
    'runner':'ubuntu-24.04; 2 server CPUs, 2 client CPUs; server2GiB/heap512MiB/client512MiB',
    'limits':['Server RAM peak and cgroup CPU cumulative for startup and both indices; not independent variant peaks.',
              'Producer stopped before server-cgroup collection: absent values are unknown, never reconstructed from another run.',
              'Process CPU deltas approximate phase work, including background tasks; no per-query CPU precision.',
              'Search latency one cold-ish Top50 and one full diagnostic per question/condition; not a load benchmark.',
              'Candidate matched-count measured; Lucene documents internally scored/read are not exposed.',
              'Index store size includes unused baseline vectors; B replacement chunks have no vectors.']})

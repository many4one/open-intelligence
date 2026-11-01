"""Actions-runner timing and sampled host resources; no network or extra packages."""
import argparse
import json
from pathlib import Path
import shutil
import signal
import subprocess
import time
import os

from quality_common import write_json

OUT = Path('work/opensearch/results')


def monitor():
    running = True
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    samples, max_ram, max_disk, max_cpu, total_busy, last = 0, 0, 0, 0., 0, None
    while running:
        mem = {line.split(':')[0]: int(line.split()[1]) * 1024
               for line in Path('/proc/meminfo').read_text().splitlines()}
        ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
        total, idle = sum(ticks), ticks[3] + ticks[4]
        if last:
            delta = total - last[0]
            busy = delta - (idle - last[1])
            total_busy += busy
            max_cpu = max(max_cpu, 100 * busy / delta if delta else 0)
        last = total, idle
        max_ram = max(max_ram, mem['MemTotal'] - mem['MemAvailable'])
        max_disk = max(max_disk, shutil.disk_usage('.').used)
        samples += 1
        write_json(OUT / 'runner-sampled.json', {'sample_interval_seconds': 1, 'samples': samples,
            'runner_memory_total_bytes': mem['MemTotal'], 'runner_memory_sampled_peak_bytes': max_ram,
            'runner_disk_used_sampled_peak_bytes': max_disk, 'runner_cpu_utilization_sampled_max_percent': max_cpu,
            'runner_cpu_busy_seconds': total_busy / os.sysconf('SC_CLK_TCK'), 'runner_cores': os.cpu_count()})
        time.sleep(1)


def timed(name, command):
    start = time.monotonic()
    result = subprocess.run(command)
    path = OUT / 'timings.json'
    data = json.loads(path.read_text()) if path.is_file() else {}
    data[name] = {'seconds': time.monotonic() - start, 'exit_code': result.returncode}
    write_json(path, data)
    raise SystemExit(result.returncode)


def collect():
    data = {'opensearch_limit_bytes': 2147483648, 'jvm_heap_limit_bytes': 536870912,
            'client_limit_bytes': 536870912}
    for key, name in [('timings', 'timings.json'), ('runner_sampled', 'runner-sampled.json')]:
        p = OUT / name
        data[key] = json.loads(p.read_text()) if p.is_file() else {'unavailable': True}
    peak = subprocess.run(['docker', 'compose', 'exec', '-T', 'opensearch', 'cat', '/sys/fs/cgroup/memory.peak'],
                          text=True, capture_output=True)
    data['opensearch_cgroup_peak_bytes'] = int(peak.stdout.strip()) if peak.returncode == 0 else None
    p = OUT / 'opensearch-quality.json'
    if p.is_file():
        os_results = json.loads(p.read_text())
        data['client_cgroup_peak_bytes'] = os_results.get('client_peak_cgroup_bytes')
        data['import'] = os_results.get('import')
        data['index_primary_store_bytes'] = os_results.get('stats', {}).get('_all', {}).get('primaries', {}).get('store', {}).get('size_in_bytes')
        data['jvm'] = {n: v['jvm'] for n, v in os_results.get('nodes', {}).get('nodes', {}).items()}
    write_json(OUT / 'resources.json', data)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['monitor', 'timed', 'collect'])
    p.add_argument('rest', nargs=argparse.REMAINDER)
    args = p.parse_args()
    if args.mode == 'monitor':
        monitor()
    elif args.mode == 'timed':
        timed(args.rest[0], args.rest[1:])
    else:
        collect()

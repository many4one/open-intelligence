"""Facts about this machine that decide which local models can run: chip, GPU, unified memory,
free memory, free disk, operating system, Metal, and which runtimes are installed.

Everything is read with system tools (``sysctl``, ``system_profiler``, ``vm_stat``, ``sw_vers``,
``df``); nothing is installed or changed. On other systems only memory, disk and the runtimes
are reported. ``run`` is injectable for tests.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess

RUNTIMES = {"ollama": ["ollama", "--version"], "llama.cpp": ["llama-server", "--version"],
            "mlx-lm": ["mlx_lm.generate", "--help"]}


def _run(command: list[str]) -> str | None:
    if not shutil.which(command[0]):
        return None
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (done.stdout or done.stderr).strip() if done.returncode == 0 else None


def _gb(value: float) -> float:
    return round(value / 1024 ** 3, 1)


def probe(run=_run, system: str | None = None, home: str | None = None) -> dict:
    system = system or platform.system()
    usage = shutil.disk_usage(home or os.path.expanduser("~"))
    result = {"system": system, "machine": platform.machine(), "free_disk_gb": _gb(usage.free),
              "total_disk_gb": _gb(usage.total), "chip": None, "gpu": None, "gpu_cores": None, "metal": None,
              "unified_memory_gb": None, "available_memory_gb": None, "os_version": None, "apple_silicon": False,
              "gpu_memory_limit_mb": None, "runtimes": {}}
    if system == "Darwin":
        result["os_version"] = run(["sw_vers", "-productVersion"])
        result["chip"] = run(["sysctl", "-n", "machdep.cpu.brand_string"])
        result["apple_silicon"] = platform.machine() == "arm64" or "Apple" in (result["chip"] or "")
        memory = run(["sysctl", "-n", "hw.memsize"])
        result["unified_memory_gb"] = _gb(int(memory)) if memory and memory.isdigit() else None
        result["performance_cores"] = run(["sysctl", "-n", "hw.perflevel0.physicalcpu"])
        result["efficiency_cores"] = run(["sysctl", "-n", "hw.perflevel1.physicalcpu"])
        limit = run(["sysctl", "-n", "iogpu.wired_limit_mb"])
        result["gpu_memory_limit_mb"] = int(limit) if limit and limit.isdigit() else None   # 0 = system default
        displays = run(["system_profiler", "SPDisplaysDataType", "-json"])
        try:
            gpu = (json.loads(displays or "{}").get("SPDisplaysDataType") or [{}])[0]
            result["gpu"] = gpu.get("sppci_model") or gpu.get("_name")
            result["gpu_cores"] = gpu.get("sppci_cores")
            result["metal"] = gpu.get("spdisplays_mtlgpufamilysupport") or gpu.get("spdisplays_metal")
        except (ValueError, IndexError, AttributeError):
            pass
        stats, page = run(["vm_stat"]) or "", 16384
        size = re.search(r"page size of (\d+) bytes", stats)
        page = int(size.group(1)) if size else page
        counts = {k: int(v) for k, v in re.findall(r"Pages (free|inactive|speculative|purgeable):\s+(\d+)", stats)}
        if counts:
            result["available_memory_gb"] = _gb(sum(counts.values()) * page)
    else:
        try:
            with open("/proc/meminfo", encoding="ascii") as handle:
                values = dict(re.findall(r"(\w+):\s+(\d+) kB", handle.read()))
            result["unified_memory_gb"] = _gb(int(values["MemTotal"]) * 1024)
            result["available_memory_gb"] = _gb(int(values.get("MemAvailable", 0)) * 1024)
        except (OSError, KeyError, ValueError):
            pass
        result["os_version"] = platform.release()
    for name, command in RUNTIMES.items():
        output = run(command)
        result["runtimes"][name] = None if output is None else (output.splitlines() or ["installed"])[0][:120]
    return result

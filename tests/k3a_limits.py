"""Child processes under hard limits, for the tests of K3a that run old code as a reference or measure a
pathological input (#198, sub-package „B-20 and markdown_blocks“).

An old regular expression with a run time of the square of its input, and the old block reader that never ended
and took memory without bound, must never run in the pytest process. ``run`` and ``run_all`` start a child that

- has a CPU limit (``RLIMIT_CPU``; the kernel ends it with SIGXCPU, on Linux and on macOS);
- has an address-space limit where the platform takes one (``RLIMIT_AS``, enforced on Linux; macOS takes the call
  for some values and does not enforce it, so it is not relied upon);
- watches its own peak memory in a thread and ends itself with exit code 97 above the cap (works for looping
  Python code, which lets other threads run; not for a single long call into C);
- is watched from the parent, which reads its resident memory with ``ps`` every 50 ms and kills it above the cap,
  and kills it when the wall-clock time is over.

Whatever ends the child, the parent reports it in ``Done.stopped`` (``cpu``, ``memory``, ``wall`` or None).
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import time

TESTS = Path(__file__).resolve().parent
SELF_STOP = 97

PREAMBLE = r'''
import os as _os, resource as _resource, sys as _sys, threading as _threading, time as _time


def _peak():
    # The peak resident memory of this process. On Linux ``ru_maxrss`` is not that: it keeps the high-water mark
    # of the process image before ``execve``, which a child started with fork and exec takes over from its parent
    # (a pytest process that holds PyTorch ends every child at once). ``VmHWM`` of /proc/self/status is the peak
    # of this image alone. macOS has no /proc, and its ``ru_maxrss`` (bytes) starts anew with the new image.
    if _sys.platform == "darwin":
        return _resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss
    with open("/proc/self/status", "rb") as status:
        for line in status:
            if line.startswith(b"VmHWM:"):
                return int(line.split()[1]) * 1024           # kB
    return _resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss * 1024


def _watch(cap):
    while True:
        if _peak() > cap:
            _os.write(2, b"MEMORY LIMIT: the child ended itself above its cap\n")
            _os._exit(97)
        _time.sleep(0.01)


_threading.Thread(target=_watch, args=(int(_os.environ["K3A_RSS_CAP"]),), daemon=True).start()
'''


@dataclass
class Done:
    returncode: int
    stdout: str
    stderr: str
    stopped: str | None        # "cpu", "memory", "wall" or None
    peak_rss_mib: float        # the largest resident memory the parent saw
    seconds: float

    def describe(self) -> str:
        return (f"returncode {self.returncode}, stopped by: {self.stopped}, peak resident memory seen "
                f"{self.peak_rss_mib:.0f} MiB, {self.seconds:.1f} s\n--- stderr ---\n{self.stderr[-3000:]}")


def _limits(cpu: int, address_space_mib: int):
    def apply():
        resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
        if sys.platform != "darwin":                       # not enforced on macOS (see the module text)
            size = address_space_mib * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (size, size))
    return apply


def _resident(pids: list[int]) -> dict[int, float]:
    """Resident memory in MiB of the living processes among ``pids``."""
    if not pids:
        return {}
    listed = subprocess.run(["ps", "-o", "pid=,rss=", "-p", ",".join(map(str, pids))], capture_output=True,
                            text=True).stdout
    found = {}
    for line in listed.splitlines():
        parts = line.split()
        if len(parts) == 2:
            found[int(parts[0])] = int(parts[1]) / 1024
    return found


def run_all(jobs: list[dict]) -> list[Done]:
    """Run the jobs at the same time, each ``{"code": …, "argv": […], "cpu": s, "wall": s, "rss_mib": n}``
    (defaults: 10 s CPU, 60 s wall clock, 400 MiB)."""
    running = []
    for job in jobs:
        cap = job.get("rss_mib", 400)
        out, err = tempfile.TemporaryFile(), tempfile.TemporaryFile()
        env = {**os.environ, "K3A_RSS_CAP": str(cap * 1024 * 1024),
               "PYTHONPATH": os.pathsep.join(filter(None, [str(TESTS), os.environ.get("PYTHONPATH", "")]))}
        process = subprocess.Popen([sys.executable, "-c", PREAMBLE + job["code"], *job.get("argv", [])],
                                   stdout=out, stderr=err, env=env,
                                   preexec_fn=_limits(job.get("cpu", 10), 4 * cap + 2048))
        running.append({"process": process, "out": out, "err": err, "cap": cap, "wall": job.get("wall", 60),
                        "started": time.monotonic(), "stopped": None, "peak": 0.0, "ended": None})
    while any(r["ended"] is None for r in running):
        alive = [r for r in running if r["ended"] is None]
        resident = _resident([r["process"].pid for r in alive])
        for r in alive:
            process = r["process"]
            r["peak"] = max(r["peak"], resident.get(process.pid, 0.0))
            if process.poll() is None:
                if r["peak"] > r["cap"]:
                    r["stopped"] = "memory"
                    process.kill()
                elif time.monotonic() - r["started"] > r["wall"]:
                    r["stopped"] = "wall"
                    process.kill()
            if process.poll() is not None or r["stopped"]:
                process.wait()
                r["ended"] = time.monotonic()
        time.sleep(0.05)
    done = []
    for r in running:
        code = r["process"].returncode
        stopped = r["stopped"]
        if stopped is None and code == -signal.SIGXCPU:
            stopped = "cpu"
        if stopped is None and code == SELF_STOP:
            stopped = "memory"
        texts = []
        for handle in (r["out"], r["err"]):
            handle.seek(0)
            texts.append(handle.read().decode("utf-8", "replace"))
            handle.close()
        done.append(Done(code, texts[0], texts[1], stopped, r["peak"], r["ended"] - r["started"]))
    return done


def run(code: str, *argv: str, cpu: int = 10, wall: int = 60, rss_mib: int = 400) -> Done:
    return run_all([{"code": code, "argv": list(argv), "cpu": cpu, "wall": wall, "rss_mib": rss_mib}])[0]

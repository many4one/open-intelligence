#!/usr/bin/env python3
"""Does a memory limit on a child process take effect on this machine? (K3a, #198, 4.10)

An investigation, not product code: it starts a child that takes more memory than a limit allows and reports
what each means of limiting it does. Nothing is installed and nothing outside this process tree is changed.

    uv run python scripts/audit/child_memory_limit.py [--limit-mib 256] [--want-mib 2048] [--repeat 5]
                                                      [--json FILE]

The child takes ``want`` MiB in blocks of one size and writes to every page. Means tried:

- ``setrlimit`` in the child before ``exec``, with the limit itself (``RLIMIT_AS``, ``RLIMIT_DATA``,
  ``RLIMIT_RSS``): what a Linux system enforces;
- ``RLIMIT_AS`` **relative** to the virtual size the child starts with (limit = that size + the limit asked
  for), set by ``/bin/sh`` (``ulimit -v``) right before ``exec``. macOS refuses a limit below the current
  virtual size, and a process there starts with hundreds of GiB of reserved address space;
- ``memorystatus_control`` (the macOS kernel's own per-process limit), asked for by the parent;
- a watchdog in the parent: it reads the child's memory at an interval and kills the child's process group
  when the limit is passed. Reported with the largest memory the child reached (the overshoot).

Two things are reported apart, and neither stands in for the other:

- **harte Grenze** (a hard limit): the **system** refused the memory: the child itself met the refusal
  (``MemoryError``) and ended without the memory it wanted; nobody had to kill it. Only this is a memory limit
  in the sense of a Linux ``RLIMIT_AS``. A row is „ja“ only if that held in **every** repetition. The memory
  seen beyond the limit is given for these rows too: the relative ``RLIMIT_AS`` bounds the address space the
  child adds after its start, not what it holds, so the child may hold what it had at its start on top.
- **nachträglicher Abbruch** (ended after the fact): the child got past the limit and was killed by the watchdog
  before it had everything it wanted. The row gives the memory it reached beyond the limit. That number is what
  was **observed** in these runs (smallest and largest of ``--repeat`` runs), **not a bound**: it depends on
  how fast the child takes memory, on how the system schedules the watching thread, and on the load of the
  machine. Nothing here guarantees that a later run stays below the largest value seen.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import json
import os
import platform
import resource
import signal
import subprocess
import sys
import threading
import time

KIB, MIB = 2**10, 2**20
CHILD = r"""
import sys, time
want, size, pause = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
held = []
try:
    while len(held) * size < want:
        held.append(bytearray(size))       # zero-filled: every page is written
        if pause:
            time.sleep(pause)
    print(f"GOT {len(held) * size}", flush=True)
except MemoryError:
    print(f"MEMORYERROR {len(held) * size}", flush=True)
    sys.exit(3)
"""


# -- reading a process's memory without a new dependency (libproc on macOS, /proc on Linux) --------------------------

class _RUsageInfoV2(ctypes.Structure):
    _fields_ = [("ri_uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
        "ri_user_time", "ri_system_time", "ri_pkg_idle_wkups", "ri_interrupt_wkups", "ri_pageins",
        "ri_wired_size", "ri_resident_size", "ri_phys_footprint", "ri_proc_start_abstime",
        "ri_proc_exit_abstime", "ri_child_user_time", "ri_child_system_time", "ri_child_pkg_idle_wkups",
        "ri_child_interrupt_wkups", "ri_child_pageins", "ri_child_elapsed_abstime", "ri_diskio_bytesread",
        "ri_diskio_byteswritten")]


_LIBPROC = ctypes.CDLL(ctypes.util.find_library("proc"), use_errno=True) if sys.platform == "darwin" else None


def memory_of(pid: int) -> int | None:
    """Bytes of memory the process holds now: its physical footprint on macOS (what the system counts against
    it, compressed pages included), its resident set on Linux. None once it is gone."""
    if _LIBPROC is not None:
        info = _RUsageInfoV2()
        if _LIBPROC.proc_pid_rusage(pid, 2, ctypes.byref(info)) != 0:
            return None
        return int(info.ri_phys_footprint)
    try:
        with open(f"/proc/{pid}/statm") as handle:
            return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except OSError:
        return None


def virtual_size(argv: list[str]) -> int:
    """The virtual size (bytes) a process of this program has right after its start, waiting for input."""
    seen = []
    for _ in range(5):
        child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.15)
        out = subprocess.run(["ps", "-o", "vsz=", "-p", str(child.pid)], capture_output=True, text=True).stdout
        child.kill()
        child.wait()
        if out.strip():
            seen.append(int(out) * KIB)
    return max(seen)


# -- the means ---------------------------------------------------------------------------------------------------

def child_argv(want: int, size: int, pause: float = 0.0) -> list[str]:
    return [sys.executable, "-I", "-c", CHILD, str(want), str(size), str(pause)]


def observed(argv: list[str], want: int, limit: int, *, preexec=None, watchdog: float | None = None) -> dict:
    """Run the child; a safety net kills it at ``want`` + 1 GiB whatever is tried."""
    child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                             preexec_fn=preexec)
    peak, killed_at, started = 0, None, time.perf_counter()

    def watch():
        nonlocal peak, killed_at
        while child.poll() is None:
            now = memory_of(child.pid) or 0
            peak = max(peak, now)
            if (watchdog is not None and now > limit) or now > want + 1024 * MIB:
                killed_at = time.perf_counter() - started
                os.killpg(child.pid, signal.SIGKILL)
                return
            time.sleep(watchdog if watchdog is not None else 0.002)
    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    out, err = child.communicate()
    watcher.join(timeout=2)
    said = out.decode().strip() or (err.decode().strip().splitlines() or [""])[-1][-120:]
    got = int(said.split()[1]) if said.startswith(("GOT", "MEMORYERROR")) else None
    short = child.returncode != 0 and (got is None or got < want)   # it did not get all it wanted
    return {"exit": child.returncode, "said": said, "peak_mib": round(peak / MIB),
            "got_mib": None if got is None else round(got / MIB),
            "killed_after_s": None if killed_at is None else round(killed_at, 3),
            "over_limit_mib": max(0, round((peak - limit) / MIB)),
            "hard_limit": short and killed_at is None,
            "ended_after_the_fact": short and killed_at is not None and peak < want}


def repeated(times: int, run) -> dict:
    """``run`` this many times: the first run's row, with what all runs showed. A hard limit must hold in every
    run; the memory beyond the limit is given as the smallest and the largest value seen."""
    rows = [run() for _ in range(times)]
    over = [row.get("over_limit_mib", 0) for row in rows]
    return {**rows[0], "runs": times, "hard_limit": all(row.get("hard_limit") for row in rows),
            "ended_after_the_fact": all(row.get("ended_after_the_fact") for row in rows),
            "over_limit_mib_seen": [min(over), max(over)], "peak_mib": max(row.get("peak_mib", 0) for row in rows)}


def absolute_rlimit(name: str, limit: int, want: int, size: int) -> dict:
    which = getattr(resource, name)

    def preexec():
        try:
            resource.setrlimit(which, (limit, limit))
        except (ValueError, OSError) as error:   # reported through the exit code: nothing else leaves a preexec
            os.write(2, f"setrlimit refused: {type(error).__name__}: {error}\n".encode())
            os._exit(97)
    row = observed(child_argv(want, size), want, limit, preexec=preexec)
    if row["exit"] == 97:   # the limit was never set: nothing was limited
        row["hard_limit"] = row["ended_after_the_fact"] = False
    return row


def relative_rlimit(base: int, limit: int, want: int, size: int) -> dict:
    """``ulimit -v`` (RLIMIT_AS) at the start size of the child plus ``limit``, set by the shell that execs it."""
    argv = ["/bin/sh", "-c", 'ulimit -v "$0" || exit 96; exec "$@"', str((base + limit) // KIB),
            *child_argv(want, size)]
    return observed(argv, want, limit)


def memorystatus(limit: int, want: int, size: int) -> dict:
    """The kernel's per-process limit (jetsam). Not a public interface for ordinary processes; tried only to
    know whether it can be used at all without special rights."""
    if sys.platform != "darwin":
        return {"hard_limit": False, "ended_after_the_fact": False, "said": "macOS only"}
    libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    child = subprocess.Popen(child_argv(want, size, 0.01), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
    answers = {}
    for label, command in (("SET_JETSAM_HIGH_WATER_MARK", 5), ("SET_JETSAM_TASK_LIMIT", 6)):
        ctypes.set_errno(0)
        result = libc.memorystatus_control(ctypes.c_uint32(command), ctypes.c_int32(child.pid),
                                           ctypes.c_uint32(limit // MIB), None, ctypes.c_size_t(0))
        answers[label] = "accepted" if result == 0 else f"refused ({os.strerror(ctypes.get_errno())})"
    out, _ = child.communicate()
    said = out.decode().strip()
    return {"exit": child.returncode, "said": said, "answers": answers, "ended_after_the_fact": False,
            "hard_limit": child.returncode != 0 and not said.startswith("GOT")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit-mib", type=int, default=256)
    parser.add_argument("--want-mib", type=int, default=2048)
    parser.add_argument("--repeat", type=int, default=5, help="runs per row (default 5)")
    parser.add_argument("--json")
    args = parser.parse_args()
    limit, want = args.limit_mib * MIB, args.want_mib * MIB
    sizes = (4 * KIB, 64 * KIB, MIB, 4 * MIB, 64 * MIB)
    base = virtual_size([sys.executable, "-I", "-c", "import sys; sys.stdin.read()"])
    rows = []
    for name in ("RLIMIT_AS", "RLIMIT_DATA", "RLIMIT_RSS"):
        for size in (4 * KIB, 64 * MIB):
            rows.append({"mittel": f"setrlimit {name} = Grenze", "block": size,
                         **repeated(args.repeat, lambda: absolute_rlimit(name, limit, want, size))})
    for size in sizes:
        rows.append({"mittel": "RLIMIT_AS = Startgröße + Grenze (ulimit -v)", "block": size,
                     **repeated(args.repeat, lambda: relative_rlimit(base, limit, want, size))})
    rows.append({"mittel": "memorystatus_control", "block": MIB, **memorystatus(limit, want, MIB)})
    for interval in (0.05, 0.01, 0.002):
        for size, pause in ((4 * KIB, 0.0), (64 * MIB, 0.0), (8 * MIB, 0.01)):
            rows.append({"mittel": f"Überwachung alle {round(interval * 1000)} ms", "block": size,
                         "langsam": bool(pause),
                         **repeated(args.repeat, lambda: observed(child_argv(want, size, pause), want, limit,
                                                                  watchdog=interval))})
    machine = {"system": platform.platform(), "machine": platform.machine(), "python": sys.version.split()[0],
               "limit_mib": args.limit_mib, "want_mib": args.want_mib, "start_virtual_gib": round(base / 2**30, 2),
               "rlimits": {name: resource.getrlimit(getattr(resource, name))
                           for name in ("RLIMIT_AS", "RLIMIT_DATA", "RLIMIT_RSS")}}
    print(json.dumps(machine, ensure_ascii=False))
    print("| Mittel | Blockgröße | harte Grenze | nachträglicher Abbruch | Ende (erster Lauf) | "
          "beobachtet über der Grenze, kleinster bis größter Wert (MiB) | Läufe | Bemerkung |")
    print("|---|---:|---|---|---|---:|---:|---|")
    for row in rows:
        block = f"{row['block'] // KIB} KiB" if row["block"] < MIB else f"{row['block'] // MIB} MiB"
        remark = "; ".join(filter(None, [
            "langsames Kind (8 MiB je 10 ms)" if row.get("langsam") else "",
            ", ".join(f"{k}: {v}" for k, v in row.get("answers", {}).items())]))
        seen = row.get("over_limit_mib_seen")
        print(f"| {row['mittel']} | {block} | {'ja' if row['hard_limit'] else 'nein'} | "
              f"{'ja' if row['ended_after_the_fact'] else 'nein'} | exit {row.get('exit')}, {row.get('said')} | "
              f"{'' if seen is None else f'{seen[0]} bis {seen[1]}'} | {row.get('runs', 1)} | {remark} |")
    print("\nDie Werte „über der Grenze“ sind Beobachtungen dieser Läufe auf diesem Gerät, keine zugesicherte "
          "Obergrenze.")
    if args.json:
        with open(args.json, "w") as handle:
            json.dump({"machine": machine, "rows": rows}, handle, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()

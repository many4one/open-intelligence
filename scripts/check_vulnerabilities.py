"""Known vulnerabilities of every package in uv.lock, asked from PyPI (which carries the OSV entries per version).

    uv run python scripts/check_vulnerabilities.py [uv.lock]

Sends only package names and versions to pypi.org. No dependency beyond the standard library.

Exit code 0: every package was asked and none has an entry in force. 1: at least one entry in force.
2: at least one package could not be judged (not reachable, invalid answer, answer for another version);
an unjudged package is never counted as clean.

What this source does not show (docs/audits/k0-dokumentverarbeitung.md, section 1):
- only advisories that the PyPA database or OSV has linked to this package name and version on PyPI; an
  advisory published only on GitHub or by the project, or one without version ranges, is missing;
- no severity; no statement whether the vulnerable code is reachable here;
- builds from another index (torch and torchvision "+cpu" from download.pytorch.org) are asked under their
  public version on PyPI; the build itself is not judged;
- nothing about system programs (pdftotext, Ghostscript), model files, the Python interpreter or uv;
- an entry marked as withdrawn is listed but does not count;
- the answer is as current as PyPI at the time of the call.
"""

from __future__ import annotations

import json
import sys
import tomllib
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def locked_packages(lock_text: str) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
    """Every package of the lock file: (name, version, note) to ask, and (name, version, reason) not asked.
    Only the project itself is not asked. A package without a version is reported, never dropped."""
    asked, skipped = [], []
    for package in tomllib.loads(lock_text).get("package", []):
        name, version, source = package.get("name", "?"), package.get("version"), package.get("source", {})
        if "editable" in source or "virtual" in source:
            skipped.append((name, version or "-", "the project itself"))
        elif not version:
            skipped.append((name, "-", "no version in the lock file (git, path or URL source): judge by hand"))
        else:
            registry = source.get("registry", "")
            note = "" if "pypi.org" in registry else f"locked from {registry or 'an unknown source'}, asked on PyPI"
            asked.append((name, version, note))
    return sorted(set(asked)), sorted(set(skipped))


def fetch(name: str, version: str) -> bytes:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as reply:
        return reply.read()


def judge(raw: bytes, name: str, version: str) -> tuple[list[dict], list[dict]]:
    """(entries in force, withdrawn entries) of one answer. Raises ValueError when the answer cannot be trusted
    to describe this package and version: then the package counts as not judged."""
    try:
        data = json.loads(raw)
    except ValueError as error:
        raise ValueError(f"answer is not JSON ({error})") from None
    if not isinstance(data, dict) or not isinstance(data.get("info"), dict):
        raise ValueError("answer has no package description")  # noqa: TRY004
    told = (str(data["info"].get("name", "")), str(data["info"].get("version", "")))
    if _same_name(told[0]) != _same_name(name) or told[1] != version:
        raise ValueError(f"answer describes {told[0] or '?'} {told[1] or '?'}")
    entries = data.get("vulnerabilities")
    if not isinstance(entries, list):
        raise ValueError("answer has no list of vulnerabilities")  # noqa: TRY004
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ValueError("a vulnerability entry has no id")
    return [e for e in entries if not e.get("withdrawn")], [e for e in entries if e.get("withdrawn")]


def _same_name(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def ask(package: tuple[str, str, str], fetcher=fetch) -> dict:
    name, version, note = package
    public = version.split("+")[0]   # PyPI knows no local version ("+cpu")
    try:
        in_force, withdrawn = judge(fetcher(name, public), name, public)
    except Exception as error:  # noqa: BLE001 - every failure is reported per package and makes the run fail
        return {"name": name, "version": version, "note": note, "error": f"{type(error).__name__}: {error}"[:200]}
    return {"name": name, "version": version, "note": note, "in_force": in_force, "withdrawn": withdrawn}


def main(argv: list[str], fetcher=fetch, out=sys.stdout) -> int:
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        print(__doc__, file=sys.stderr)
        return 2
    lock = Path(argv[0]) if argv else ROOT / "uv.lock"
    packages, skipped = locked_packages(lock.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda p: ask(p, fetcher), packages))
    failed = [r for r in results if "error" in r]
    hits = [r for r in results if r.get("in_force")]
    withdrawn = [r for r in results if r.get("withdrawn")]
    by_hand = [s for s in skipped if s[2] != "the project itself"]
    print(f"{len(packages) + len(skipped)} packages in {lock.name}: {len(packages) - len(failed)} judged, "
          f"{len(hits)} with entries in force, {len(failed)} not judged, {len(skipped)} not asked", file=out)
    for name, version, reason in skipped:
        print(f"NOT ASKED   {name} {version}: {reason}", file=out)
    for r in failed:
        print(f"NOT JUDGED  {r['name']} {r['version']}: {r['error']}", file=out)
    for r in results:
        if r["note"] and "error" not in r:
            print(f"NOTE        {r['name']} {r['version']}: {r['note']}", file=out)
    for r in withdrawn:
        for entry in r["withdrawn"]:
            print(f"WITHDRAWN   {r['name']} {r['version']}  {entry['id']} (does not count)", file=out)
    for r in hits:
        for entry in r["in_force"]:
            aliases = entry.get("aliases") if isinstance(entry.get("aliases"), list) else []
            cve = ", ".join(a for a in aliases if isinstance(a, str) and a.startswith("CVE")) or "-"
            fixed_in = entry.get("fixed_in") if isinstance(entry.get("fixed_in"), list) else []
            print(f"{r['name']} {r['version']}  {entry['id']}  {cve}  fixed in: "
                  f"{', '.join(map(str, fixed_in)) or 'no fixed version'}", file=out)
    return 2 if failed or by_hand else 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

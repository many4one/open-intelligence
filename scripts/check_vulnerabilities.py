"""Known vulnerabilities of every locked package, asked from PyPI (which carries the OSV entries per version).

    uv export --locked --all-groups --all-extras --no-emit-project --no-hashes -o /tmp/req.txt
    uv run python scripts/check_vulnerabilities.py /tmp/req.txt

Sends only package names and versions to pypi.org. Exit code 1 if any package has an entry that is not
withdrawn, 2 if a package could not be asked. No dependency beyond the standard library.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor


def ask(package: tuple[str, str]) -> tuple[str, str, list[dict], str | None]:
    name, version = package
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version.split('+')[0]}/json", timeout=60) as reply:
            entries = json.load(reply).get("vulnerabilities", [])
    except Exception as error:  # noqa: BLE001 - reported per package
        return name, version, [], str(error)[:120]
    return name, version, [e for e in entries if not e.get("withdrawn")], None


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    with open(sys.argv[1], encoding="utf-8") as handle:
        packages = sorted({(m.group(1), m.group(2)) for line in handle
                           for m in [re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;]+)", line.strip())] if m})
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(ask, packages))
    failed = [(n, v, e) for n, v, _, e in results if e]
    hits = [(n, v, entries) for n, v, entries, _ in results if entries]
    print(f"{len(packages)} packages asked; {len(hits)} with known vulnerabilities; {len(failed)} could not be asked")
    for name, version, error in failed:
        print(f"NOT ASKED  {name} {version}: {error}")
    for name, version, entries in hits:
        for entry in entries:
            cve = ", ".join(a for a in entry.get("aliases", []) if a.startswith("CVE")) or "-"
            fixed = ", ".join(entry.get("fixed_in") or []) or "no fixed version"
            print(f"{name} {version}  {entry['id']}  {cve}  fixed in: {fixed}")
    return 2 if failed else 1 if hits else 0


if __name__ == "__main__":
    raise SystemExit(main())

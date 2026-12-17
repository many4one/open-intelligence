"""Evidence recorded as withdrawn although its original may be read here now (#207, Paket 3 point 7).

    uv run python scripts/withdrawn_but_permitted.py --store PATH [--workspace LABEL] [--json]

Before Paket 3 a technical fault (a damaged or missing register of originals) could be recorded as a permanent
withdrawal while a claim was read. This lists, for the public area and every workspace (or the one named), the
evidence that is recorded as withdrawn although every original it rests on is stored and permitted here now.

Reads only: it opens every knowledge database read-only, records nothing and restores nothing. Whether such
evidence is to count again is a person's decision. The list names identifiers, dates and who recorded the
withdrawal, never a wording or a quote. It is a script, not a command of the program.

Exit code 0: nothing found. 1: at least one entry. 2: a knowledge database could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import READ_OPERATIONS, KnowledgeStore


def scan(store: Path, workspace: str | None = None) -> tuple[list[dict], list[str]]:
    """(entries, problems) for the public area and every workspace, or only ``workspace``."""
    authority = cli_common.operator_authority("system (nur lesende Liste)", READ_OPERATIONS)
    if workspace is not None:
        labels = [workspace]
    else:
        listed, _ = WorkspaceRegistry(store).list()
        labels = [None] + [w.label for w in listed]
    entries, problems = [], []
    for label in labels:
        area = label or "public"
        try:
            ctx = cli_common.context(store, label)
            knowledge = KnowledgeStore(ctx, authority, read_only=True)
            if not knowledge.path.is_file():
                continue
            entries += [{"area": area, **entry} for entry in knowledge.withdrawn_but_permitted()]
        except Exception as error:   # noqa: BLE001 - every failure is reported, none is taken for "nothing found"
            problems.append(f"{area}: not readable ({type(error).__name__})")
    return entries, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--workspace")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    entries, problems = scan(args.store, args.workspace)
    if args.json:
        print(json.dumps({"entries": entries, "problems": problems}, indent=1))
    else:
        for e in entries:
            print(f"{e['area']}: evidence {e['evidence']} of claim A{e['claim']} ({e['kind']}), recorded as withdrawn "
                  f"{e['withdrawn_at']} by {e['withdrawn_by']}; original(s) {', '.join(e['originals'])} permitted now")
        for p in problems:
            print(f"PROBLEM {p}")
        print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}, {len(problems)} problem(s)")
    return 2 if problems else 1 if entries else 0


if __name__ == "__main__":
    sys.exit(main())

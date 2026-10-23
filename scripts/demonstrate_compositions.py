"""Deterministic A/B/C integration demonstrations using the installed package.

C uses a bound trusted IO harness to simulate a branch read failure, not a new
source version, alternate component, successful substitute or CLI fault API.
"""

import argparse
from pathlib import Path

from open_intelligence.data import local_sources
from open_intelligence.runtime.definition import define_run, local_policy
from open_intelligence.runtime.presentation import render_json, render_text
from open_intelligence.runtime.records import Outcome
from open_intelligence.runtime.runner import run


def branch_failure_reader(path, limit):
    if path.name == "source-a.txt":
        raise OSError("controlled fixture branch read failure")
    return local_sources.read_local(path, limit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("A", "B", "C"), required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--fixture-root", type=Path, default=Path.cwd())
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    reader = branch_failure_reader if args.scenario == "C" else local_sources.read_local
    d = define_run(args.fixture_root, actor=args.actor, authorization_basis="explicit composition demonstration harness/v1",
                   composition="sequential-review" if args.scenario == "A" else "branched-review", reader=reader)
    p = local_policy(d)
    result = run(d, policy_provider=lambda _: p, reader=reader)
    states = {s.work: s.status for s in result.steps}
    if args.scenario == "C":
        assert result.outcome == Outcome.PARTIAL_SUCCESS and not result.fulfilled
        assert states["acquire-a"] == "FAILED" and states["admit-b"] == "SUCCESS"
        assert states["compare"] == "BLOCKED"
        assert result.artifact("admit-b").claim and result.artifact("summarize") is None
    else:
        assert result.outcome == Outcome.SUCCESS and result.fulfilled
        upstream = ("admit-a", "admit-b") if args.scenario == "B" else ("compare",)
        consuming = next(s for s in result.steps if s.work == ("compare" if args.scenario == "B" else "summarize")).attempts[0]
        assert all(d.identity + "/" + work in consuming.input_refs for work in upstream)
        if args.scenario == "B":
            assert result.artifact("admit-a").claim.proposal.identity != result.artifact("admit-b").claim.proposal.identity
            assert result.artifact("compare")["exploratory"].eligible
    print((render_json if args.json else render_text)(result, policy=p))
    return 0  # The expected partial outcome in C is a passing demonstration.


if __name__ == "__main__":
    raise SystemExit(main())

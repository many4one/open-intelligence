"""python -m open_intelligence.evaluation COMMAND ...

    snapshot INDEX                         digests of chunks, documents and captures
    coverage INDEX [--dimensions N]        vector coverage (exit 1 if incomplete)
    record-baseline   --baseline INDEX --candidate INDEX --baseline-role snapshot|embedded INPUTS [--out F]
                                           first record: snapshot identity and coverage checked, inputs
                                           recorded (not compared); exit 0 if the snapshot checks pass
    verify-comparable --baseline INDEX --candidate INDEX --baseline-role snapshot|embedded INPUTS
        --expect RECORDED.json [--out F]   the comparability gate: exit 0 only if snapshots, coverage and
                                           the recorded questions, gold and retrieval parameters all match
    INPUTS = --questions F --gold DIR --limit N --mode M [--mode M ...] --commit SHA --dimensions N
             [--baseline-dimensions N]
    compare-rankings SAVED.json RECOMPUTED.json [--k 10] [--score-tolerance 0]
        [--questions F] [--mode M ...]     the question/mode matrix that both files must contain
        [--tolerance MODE=BOUND ...] [--gate]
                                           exit 0 only if every ranking is identical in order and scores;
                                           with --gate: PASS, PASS-NOT-BIT-IDENTICAL (within the bounds) or FAIL
    public-scope INDEX [--provider P ...]  exit 0 only for public scope and allowed providers (default
                                           dip, lda, neuris) - checked before anything is published
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from open_intelligence.evaluation import comparable


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("snapshot")
    p.add_argument("index")
    p = sub.add_parser("coverage")
    p.add_argument("index")
    p.add_argument("--dimensions", type=int)
    for name in ("record-baseline", "verify-comparable"):
        p = sub.add_parser(name)
        p.add_argument("--baseline", required=True)
        p.add_argument("--candidate", required=True)
        p.add_argument("--baseline-role", choices=comparable.BASELINE_ROLES, required=True,
                       help="snapshot: the corpus index without vectors; embedded: an index with vectors of its own")
        p.add_argument("--questions", required=True)
        p.add_argument("--gold", required=True)
        p.add_argument("--limit", type=int, required=True)
        p.add_argument("--mode", action="append", required=True)
        p.add_argument("--commit", required=True)
        p.add_argument("--dimensions", type=int, required=True)
        p.add_argument("--baseline-dimensions", type=int)
        if name == "verify-comparable":
            p.add_argument("--expect", required=True, help="the report recorded for the baseline (record-baseline)")
        p.add_argument("--out")
    p = sub.add_parser("compare-rankings")
    p.add_argument("saved")
    p.add_argument("recomputed")
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--score-tolerance", type=float, default=0.0)
    p.add_argument("--questions", help="questions file: every question must be in both rankings")
    p.add_argument("--mode", action="append", help="mode every question must have in both rankings (repeatable)")
    p.add_argument("--tolerance", action="append", default=[], metavar="MODE=BOUND",
                   help="score bound per mode for --gate (e.g. semantic=0.005)")
    p.add_argument("--gate", action="store_true", help="PASS, PASS-NOT-BIT-IDENTICAL or FAIL instead of identical")
    p = sub.add_parser("public-scope")
    p.add_argument("index")
    p.add_argument("--provider", action="append", help="allowed provider (repeatable; default dip, lda, neuris)")
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            comparable.require_public(args.index)
            result, ok = comparable.snapshot(args.index), True
        elif args.command == "coverage":
            comparable.require_public(args.index)
            result = comparable.coverage(args.index, dimensions=args.dimensions)
            ok = result["complete"]
        elif args.command in ("record-baseline", "verify-comparable"):
            inputs = dict(baseline_role=args.baseline_role, questions=args.questions, gold=args.gold,
                          limit=args.limit, modes=args.mode, commit=args.commit, dimensions=args.dimensions,
                          baseline_dimensions=args.baseline_dimensions)
            if args.command == "record-baseline":
                result = comparable.record(args.baseline, args.candidate, **inputs)
                ok = result["snapshot_ok"]
            else:
                expect = json.loads(Path(args.expect).read_text(encoding="utf-8"))
                result = comparable.verify(args.baseline, args.candidate, expect=expect, **inputs)
                ok = result["ok"]
        elif args.command == "public-scope":
            problems = comparable.scope_problems(args.index, tuple(args.provider or comparable.PUBLIC_PROVIDERS))
            result, ok = {"index": Path(args.index).name, "problems": problems, "public": not problems}, not problems
        else:
            tolerances = {}
            for item in args.tolerance:
                mode, _, bound = item.partition("=")
                try:
                    tolerances[mode] = float(bound)
                except ValueError:
                    raise comparable.ComparabilityError(f"--tolerance {item!r}: expected MODE=NUMBER") from None
            questions = ([q["id"] for q in json.loads(Path(args.questions).read_text(encoding="utf-8"))["questions"]]
                         if args.questions else None)
            result = comparable.compare_rankings(json.loads(Path(args.saved).read_text(encoding="utf-8")),
                                                 json.loads(Path(args.recomputed).read_text(encoding="utf-8")),
                                                 k=args.k, score_tolerance=args.score_tolerance, questions=questions,
                                                 modes=args.mode, tolerances=tolerances)
            if args.gate:
                result["gate"], result["gate_detail"] = comparable.gate(result)
                ok = result["gate"] != "FAIL"
            else:
                ok = result["identical"]
    except comparable.ComparabilityError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error) as error:
        # an input file that is missing, no JSON or not built as expected: named by its kind only, since the
        # message of such an error can repeat what the file holds
        print(f"error: an input file could not be read as expected ({type(error).__name__})", file=sys.stderr)
        return 2
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if getattr(args, "out", None):
        try:   # a new file only: nothing that exists is overwritten, and no link is followed
            with open(args.out, "x", encoding="utf-8") as handle:
                handle.write(text + "\n")
        except OSError as error:
            print(f"error: --out {args.out}: {error.strerror}", file=sys.stderr)
            return 2
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

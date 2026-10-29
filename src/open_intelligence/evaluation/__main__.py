"""python -m open_intelligence.evaluation COMMAND ...

    snapshot INDEX                         digests of chunks, documents and captures
    coverage INDEX [--dimensions N]        vector coverage (exit 1 if incomplete)
    verify-comparable --baseline INDEX --candidate INDEX --questions F --gold DIR --limit N
        --mode M [--mode M ...] --commit SHA --dimensions N [--expect RECORDED.json] [--out REPORT.json]
                                           exit 0 only if comparable, complete and (with --expect)
                                           the questions, gold and retrieval parameters are the recorded ones
    compare-rankings SAVED.json RECOMPUTED.json [--k 10] [--score-tolerance 0]
                                           exit 0 only if every ranking is identical in order and scores
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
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
    p = sub.add_parser("verify-comparable")
    p.add_argument("--baseline", required=True)
    p.add_argument("--candidate", required=True)
    p.add_argument("--questions", required=True)
    p.add_argument("--gold", required=True)
    p.add_argument("--limit", type=int, required=True)
    p.add_argument("--mode", action="append", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--dimensions", type=int, required=True)
    p.add_argument("--expect", help="comparability report recorded for the baseline")
    p.add_argument("--out")
    p = sub.add_parser("compare-rankings")
    p.add_argument("saved")
    p.add_argument("recomputed")
    p.add_argument("--k", type=int, default=10)
    p.add_argument("--score-tolerance", type=float, default=0.0)
    args = parser.parse_args(argv)
    try:
        if args.command == "snapshot":
            result, ok = comparable.snapshot(args.index), True
        elif args.command == "coverage":
            result = comparable.coverage(args.index, dimensions=args.dimensions)
            ok = result["complete"]
        elif args.command == "verify-comparable":
            expect = json.loads(Path(args.expect).read_text(encoding="utf-8")) if args.expect else None
            result = comparable.verify(args.baseline, args.candidate, questions=args.questions, gold=args.gold,
                                       limit=args.limit, modes=args.mode, commit=args.commit,
                                       dimensions=args.dimensions, expect=expect)
            ok = result["ok"]
        else:
            result = comparable.compare_rankings(json.loads(Path(args.saved).read_text(encoding="utf-8")),
                                                 json.loads(Path(args.recomputed).read_text(encoding="utf-8")),
                                                 k=args.k, score_tolerance=args.score_tolerance)
            ok = result["identical"]
    except comparable.ComparabilityError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    text = json.dumps(result, indent=1, ensure_ascii=False)
    if getattr(args, "out", None):
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

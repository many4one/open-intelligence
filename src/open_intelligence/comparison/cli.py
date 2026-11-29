"""``compare``: run a comparison order and write its HTML pages and result data.

    open-intelligence compare ORDER.json --out NEW_DIR --actor NAME [--workspace WS] [--store STORE]
"""

import argparse
import json
import sys
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.comparison import pages, run
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError
from open_intelligence.documents.source_text import OriginalError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence compare", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("order", help=f"comparison order (JSON, format {run.ORDER_FORMAT})")
    parser.add_argument("--out", required=True, help="new or empty directory for index.html, the pair pages and "
                                                     "ergebnis.json (an output overwrites nothing)")
    cli_common.add_common(parser)
    return parser


def execute(order: dict, out: Path, *, store: str, actor: str, workspace: str | None, as_json: bool,
            subject=None, order_bytes: bytes | None = None) -> int:
    """Run ``order`` and put its pages out into ``out`` (``pages.put_out``: decided, then moved)."""
    try:
        # The context is the one of the command line (B-16). The operator's command is the consent to hand the
        # pages on (REFERENCE); whether the content may leave is decided by ``data/protection``.
        ctx = cli_common.context(store, workspace)
        authority = cli_common.operator_authority(actor, {Operation.READ, Operation.REFERENCE, Operation.PROCESS})
        result = run.run(order, actor=actor, ctx=ctx, authority=authority)
        written = pages.put_out(ctx, authority, result, out, purpose=f"compare pages: {result.record['title']}",
                                subject=subject, order=order_bytes)
    except (OriginalError, StoreError, ScopeError, OSError) as error:   # also an original that cannot be read
        print(f"Comparison not possible: {error}", file=sys.stderr)
        return cli_common.USAGE if isinstance(error, (run.OrderError, ScopeError)) else cli_common.FAILED
    record = result.record
    if as_json:
        print(json.dumps({"out": str(out), "files": [str(p) for p in written],
                          "pairs": [{k: p[k] for k in ("source", "target", "summary")} for p in record["pairs"]]},
                         indent=1, ensure_ascii=False))
        return cli_common.OK
    print(f"{record['title']}: {len(record['documents'])} documents, {len(record['pairs'])} pairs")
    for pair in record["pairs"]:
        s = pair["summary"]
        print(f"  {pair['source']} → {pair['target']}: {s['passages']} passage(s), {s['equal_tokens']} equal words"
              + (f", {s['reference_only']} reference-only" if s["reference_only"] else ""))
    print(f"Open {out / 'index.html'}")
    return cli_common.OK


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        order = run.load_order(Path(args.order))
    except (run.OrderError, OSError) as error:
        print(f"Comparison not possible: {error}", file=sys.stderr)
        return cli_common.USAGE if isinstance(error, run.OrderError) else cli_common.FAILED
    return execute(order, Path(args.out), store=args.store, actor=args.actor, workspace=args.workspace,
                   as_json=args.json)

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
    parser.add_argument("--out", required=True, help="new or empty directory for the local view: index.html, the pair "
                                                     "pages and ergebnis.json (nothing is overwritten; not for "
                                                     "passing on)")
    cli_common.add_common(parser)
    return parser


def execute(order, out: Path, *, store: str, actor: str, workspace: str | None, as_json: bool,
            subject=None, order_bytes: bytes | None = None) -> int:
    """Run ``order`` and put its pages out into ``out`` as the local view (``pages.put_out``: decided as an
    internal working output, then moved). ``order`` is the order itself, or a function that reads it and
    returns ``(order, order_bytes, subject)`` (a case's order, its bytes and the case's subject); it is called
    only once the staging exists, so that nothing is read before (E-3)."""
    ctx = authority = None
    try:
        # The context is the one of the command line (B-16). The pages are the operator's local view: an
        # internal working output, decided by ``data/protection`` for the level and the blocks.
        ctx = cli_common.context(store, workspace)
        authority = cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS})
        from open_intelligence.data import output
        with output.staging(ctx) as stage:             # before the comparison reads anything (E-3)
            if callable(order):
                order, order_bytes, subject = order()
            result = run.run(order, actor=actor, ctx=ctx, authority=authority)
            written = pages.put_out(ctx, authority, result, out,
                                    purpose=f"local compare view: {result.record['title']}",
                                    subject=subject, order=order_bytes, stage=stage)
    except (OriginalError, StoreError, ScopeError, OSError) as error:   # also an original that cannot be read
        # an original that may not be shown here now is named by its key only (run.refusal)
        print(f"Comparison not possible: {run.refusal(ctx, authority, error)}", file=sys.stderr)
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

"""``compare``: run a comparison order and write its HTML pages and result data.

    open-intelligence compare ORDER.json --out DIR --actor NAME [--workspace WS] [--store STORE] [--replace]
"""

import argparse
import json
import sys
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.comparison import pages, run
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence compare", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("order", help=f"comparison order (JSON, format {run.ORDER_FORMAT})")
    parser.add_argument("--out", required=True, help="directory for index.html, the pair pages and ergebnis.json")
    parser.add_argument("--replace", action="store_true", help="overwrite the pages in a non-empty --out")
    cli_common.add_common(parser)
    return parser


def out_is_free(out: Path, replace: bool) -> bool:
    if out.exists() and any(out.iterdir()) and not replace:
        print(f"{out} is not empty; use --replace to overwrite its pages", file=sys.stderr)
        return False
    return True


def execute(order_path: Path, out: Path, *, store: str, actor: str, workspace: str | None,
            as_json: bool) -> int:
    """Run the order at ``order_path`` and write its pages to ``out``."""
    try:
        order = run.load_order(order_path)
        result = run.run(order, store=store, actor=actor, workspace=workspace)
    except (run.OrderError, StoreError, ScopeError, OSError) as error:
        print(f"Comparison not possible: {error}", file=sys.stderr)
        return cli_common.USAGE if isinstance(error, (run.OrderError, ScopeError)) else cli_common.FAILED
    written = pages.render(result, out)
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
    out = Path(args.out)
    if not out_is_free(out, args.replace):
        return cli_common.USAGE
    return execute(Path(args.order), out, store=args.store, actor=args.actor, workspace=args.workspace,
                   as_json=args.json)

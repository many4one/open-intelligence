"""Set up the clearly labelled demonstration data of the review interface.

    python scripts/review_demo.py --store STORE --review-dir REVIEW_DIR

Creates the private workspace ``review-demo`` in STORE (if it does not exist), imports the
two fictional documents of ``examples/review-demo`` into it, processes them with the
normal extraction and chunking (small chunks, so that neighbours are visible), and writes
``REVIEW_DIR/runs/demo-claims.json``: hand-written example statements with quotations,
marked as demo data. The interface checks every quotation against the stored original
when it shows it; one is deliberately wrong. Nothing is downloaded, no model is called.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeError, WorkspaceRegistry
from open_intelligence.documents import service
from open_intelligence.documents.chunking import ChunkConfig
from open_intelligence.documents.extract import ExtractionConfig

WORKSPACE = "review-demo"
FIXTURES = Path(__file__).resolve().parents[1] / "examples" / "review-demo"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", required=True)
    parser.add_argument("--review-dir", required=True)
    parser.add_argument("--actor", default="demo")
    args = parser.parse_args(argv)
    try:
        WorkspaceRegistry(Path(args.store)).create(WORKSPACE, actor=args.actor, purpose=RESEARCH_PURPOSE)
    except ScopeError as error:
        if "already exists" not in str(error):
            raise
    ctx = context(args.store, WORKSPACE)
    authority = operator_authority(args.actor, (Operation.READ, Operation.PERSIST, Operation.PROCESS))
    ids = {}
    for path in sorted(FIXTURES.glob("*.html")):
        record = OriginalRecord(path.read_bytes(), LOCAL_FILE, "file", path.name, f"local-file:{path.name}",
                                f"local-file:{path.name}", datetime.now(timezone.utc).isoformat(), "text/html", None,
                                {"original_filename": path.name, "imported_by": "review demo (fictional document)"})
        retrieval = ctx.originals().put(record, restrictions=private_file_restrictions(), authority=authority).retrieval
        outcome = service.process(ctx, retrieval.retrieval_id, authority=authority, extraction=ExtractionConfig(),
                                  chunking=ChunkConfig(target_chars=400, max_chars=800))
        ids[path.name] = retrieval.retrieval_id
        print(f"{path.name}: {outcome.status}, {outcome.chunks} chunk(s), retrieval {retrieval.retrieval_id[:12]}")
    claims = json.loads((FIXTURES / "claims.json").read_text(encoding="utf-8"))
    for claim in claims["claims"]:
        claim["retrieval_id"] = ids[claim.pop("file")]
    runs = Path(args.review_dir) / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    (runs / "demo-claims.json").write_text(json.dumps(claims, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"demo claims: {runs / 'demo-claims.json'}\nstart: python -m open_intelligence.review --store {args.store} "
          f"--workspace {WORKSPACE} --review-dir {args.review_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

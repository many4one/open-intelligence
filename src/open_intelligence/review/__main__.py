"""Start the local review interface (Streamlit, bound to 127.0.0.1 only).

    uv run --with streamlit==1.50.0 python -m open_intelligence.review --store STORE \
        [--workspace NAME] [--review-dir DIR] [--reviewer owner] [--port 8501]

Streamlit is optional and not installed with the platform. The interface only reads the
store; ratings and exports are written under ``--review-dir``. Usage statistics of
Streamlit are switched off, the server is not reachable from other machines.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

from open_intelligence.cli_common import DEFAULT_STORE
from open_intelligence.review.ratings import REVIEWER

DEFAULT_REVIEW_DIR = "open-intelligence-review"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.review", description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", default=os.environ.get("OI_STORE", DEFAULT_STORE))
    parser.add_argument("--workspace", help="private workspace (label or id); default: public area")
    parser.add_argument("--review-dir", default=os.environ.get("OI_REVIEW_DIR", DEFAULT_REVIEW_DIR),
                        help="ratings, exports and saved runs (runs/*.json)")
    parser.add_argument("--reviewer", default="owner")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args(argv)
    if importlib.util.find_spec("streamlit") is None:
        print("Streamlit is not installed. Start with:\n  uv run --with streamlit==1.50.0 python -m "
              "open_intelligence.review --store ...", file=sys.stderr)
        return 2
    if not Path(args.store).is_dir():
        print(f"store directory not found: {args.store}", file=sys.stderr)
        return 2
    if not REVIEWER.fullmatch(args.reviewer):
        print("--reviewer: 1-40 letters, digits, '.', '_' or '-'", file=sys.stderr)
        return 2
    env = {**os.environ, "OI_REVIEW_STORE": str(Path(args.store).resolve()),
           "OI_REVIEW_WORKSPACE": args.workspace or "", "OI_REVIEW_DIR": str(Path(args.review_dir).resolve()),
           "OI_REVIEW_REVIEWER": args.reviewer}
    app = Path(__file__).with_name("app.py")
    command = [sys.executable, "-m", "streamlit", "run", str(app), "--server.address", "127.0.0.1",
               "--server.port", str(args.port), "--server.headless", "true", "--browser.gatherUsageStats", "false",
               "--global.developmentMode", "false", "--client.toolbarMode", "minimal"]
    print(f"Review interface: http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    return subprocess.call(command, env=env)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

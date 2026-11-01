"""Start the local review interface (Streamlit, bound to 127.0.0.1 only).

    uv run --with streamlit==1.50.0 python -m open_intelligence.review --store STORE \
        [--workspace NAME] [--review-dir DIR] [--reviewer owner] [--port 8501]
    uv run --with streamlit==1.50.0 python -m open_intelligence.review --gold eval/gold/v1 [--store STORE]

Streamlit is optional and not installed with the platform. The interface only reads the
store and the gold files; ratings and exports are written under ``--review-dir``, gold
review decisions to ``--decisions`` (append-only). With ``--gold`` the page "Gold-Standard
prüfen" is shown; a store is then optional. Usage statistics of Streamlit are switched
off, the server listens on 127.0.0.1 only. In GitHub Codespaces (``--codespaces``, set
automatically there) the port is reached through the codespace's private port forwarding,
which requires the GitHub login. Streamlit's origin (CORS) and XSRF checks stay on; the
codespace's forwarded address is added as the one allowed origin. The gold page also lets
only that address and 127.0.0.1/localhost save or back up (``OI_REVIEW_ALLOWED_ORIGINS``).
The Codespaces port forwarding replaces the browser's Origin with ``https://localhost:<port>``;
in Codespaces mode that origin is configured as the proxy's (``OI_REVIEW_PROXY_ORIGINS``) and
accepted only if Sec-Fetch-Site and X-Forwarded-Host, when present, do not contradict it.
``--relax-origin-checks`` switches Streamlit's checks off as a last resort if the proxy
needs it (the page's own origin check for writing stays). The reviewer name is a label,
not a verified identity: one owner per codespace, not a multi-user setup.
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


def streamlit_option(name: str) -> bool:
    """Whether the installed Streamlit knows a configuration option."""
    try:
        from streamlit import config
        config.get_option(name)
        return True
    except Exception:   # noqa: BLE001 - unknown option or Streamlit missing
        return False


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m open_intelligence.review", description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", default=os.environ.get("OI_STORE", DEFAULT_STORE))
    parser.add_argument("--workspace", help="private workspace (label or id); default: public area")
    parser.add_argument("--review-dir", default=os.environ.get("OI_REVIEW_DIR", DEFAULT_REVIEW_DIR),
                        help="ratings, exports and saved runs (runs/*.json)")
    parser.add_argument("--reviewer", default="owner")
    parser.add_argument("--port", type=int, default=8501)
    parser.add_argument("--gold", help="gold directory (e.g. eval/gold/v1): adds the page 'Gold-Standard prüfen'")
    parser.add_argument("--decisions", default=os.environ.get("OI_GOLD_DECISIONS", "eval/gold-review/decisions.jsonl"),
                        help="append-only file of the gold review decisions")
    parser.add_argument("--review-branch", default="gold-review/owner", help="GitHub branch for 'In GitHub sichern'")
    parser.add_argument("--verification-branch", default="eval/gold-standard",
                        help="branch whose gold-evaluation runs are searched for the PDF verification ('*': every "
                             "branch of the repository); each run is checked against these gold files either way")
    parser.add_argument("--codespaces", action="store_true", default=os.environ.get("CODESPACES") == "true",
                        help="running in GitHub Codespaces (set automatically there)")
    parser.add_argument("--relax-origin-checks", action="store_true",
                        help="switch Streamlit's CORS/XSRF checks off (last resort behind a proxy; the gold page "
                             "still allows writing only from the allowed origins)")
    args = parser.parse_args(argv)
    if importlib.util.find_spec("streamlit") is None:
        print("Streamlit is not installed. Start with:\n  uv run --with streamlit==1.50.0 python -m "
              "open_intelligence.review --store ...", file=sys.stderr)
        return 2
    if args.gold and not (Path(args.gold) / "candidates.jsonl").is_file():
        print(f"gold directory not found: {args.gold}", file=sys.stderr)
        return 2
    if not Path(args.store).is_dir() and not args.gold:
        print(f"store directory not found: {args.store}", file=sys.stderr)
        return 2
    if not REVIEWER.fullmatch(args.reviewer):
        print("--reviewer: 1-40 letters, digits, '.', '_' or '-'", file=sys.stderr)
        return 2
    env = {**os.environ, "OI_REVIEW_STORE": str(Path(args.store).resolve()) if Path(args.store).is_dir() else "",
           "OI_REVIEW_WORKSPACE": args.workspace or "", "OI_REVIEW_DIR": str(Path(args.review_dir).resolve()),
           "OI_REVIEW_REVIEWER": args.reviewer, "OI_REVIEW_GOLD": str(Path(args.gold).resolve()) if args.gold else "",
           "OI_GOLD_DECISIONS": str(Path(args.decisions).resolve()), "OI_GOLD_REVIEW_BRANCH": args.review_branch,
           "OI_GOLD_VERIFICATION_BRANCH": args.verification_branch}
    app = Path(__file__).with_name("app.py")
    command = [sys.executable, "-m", "streamlit", "run", str(app), "--server.address", "127.0.0.1",
               "--server.port", str(args.port), "--server.headless", "true", "--browser.gatherUsageStats", "false",
               "--global.developmentMode", "false", "--client.toolbarMode", "minimal"]
    url = f"http://127.0.0.1:{args.port}"
    origins = [f"http://127.0.0.1:{args.port}", f"http://localhost:{args.port}"]
    env["OI_REVIEW_PROXY_ORIGINS"] = env["OI_REVIEW_FORWARDED_HOST"] = ""      # only Codespaces mode sets them
    if args.codespaces:            # the private forwarded port has another origin; it requires the GitHub login
        name, domain = os.environ.get("CODESPACE_NAME"), os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")
        if name and domain:
            forwarded = f"https://{name}-{args.port}.{domain}"
            origins.append(forwarded)
            # the port forwarding replaces the browser's Origin with this one (observed in a real codespace)
            env["OI_REVIEW_PROXY_ORIGINS"] = f"https://localhost:{args.port}"
            env["OI_REVIEW_FORWARDED_HOST"] = f"{name}-{args.port}.{domain}"
            url = f"{forwarded} (private: only with your GitHub login)"
            if streamlit_option("server.corsAllowedOrigins"):
                command += ["--server.corsAllowedOrigins", forwarded]
    if args.relax_origin_checks:
        command += ["--server.enableCORS", "false", "--server.enableXsrfProtection", "false"]
    env["OI_REVIEW_ALLOWED_ORIGINS"] = ",".join(origins)
    print(f"Review interface: {url}  (Ctrl+C to stop)", flush=True)
    return subprocess.call(command, env=env)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

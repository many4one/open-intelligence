"""Bootstrap and explicitly selected local deterministic fixture demonstration."""

import argparse
from importlib.metadata import version
import sys
from pathlib import Path

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging


def main() -> int:
    parser = argparse.ArgumentParser(description="Open Intelligence bootstrap")
    parser.add_argument(
        "--version", action="version", version=version("open-intelligence")
    )
    parser.add_argument("command", nargs="?", choices=("analyze-fixture", "analyze-lei"))
    parser.add_argument("--pack", choices=("founding-year", "assertion-inventory"), default="founding-year",
                        help="explicit trusted local analytical Pack selection")
    parser.add_argument("--composition", choices=("sequential-review", "branched-review"),
                        help="trusted predefined analysis (requires founding-year Pack)")
    parser.add_argument("--actor", help="actual local operator identity for the fixture demonstration")
    parser.add_argument("--dataset", choices=("original-conflict", "matching-years", "different-conflict"),
                        default="original-conflict", help="explicit trusted local input dataset selection")
    parser.add_argument("--fixture-root", type=Path, default=Path.cwd(),
                        help="repository root containing the two exact fixtures")
    parser.add_argument("--json", action="store_true", help="inspect permitted mandatory Provenance")
    args = parser.parse_args()

    try:
        settings = Settings.from_env()
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2

    if args.command == "analyze-fixture":
        from open_intelligence.runtime.definition import define_run, local_policy
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal, run
        if not args.actor or not args.actor.strip():
            parser.error("analyze-fixture requires --actor identifying the actual local operator")
        try:
            definition = define_run(args.fixture_root, actor=args.actor, selection=args.pack, dataset=args.dataset,
                composition=args.composition,
                authorization_basis="explicit local CLI fixture-test harness grant/v1")
        except ValueError as error:
            parser.error(str(error))
        policy = local_policy(definition)
        try:
            result = run(definition, policy_provider=lambda boundary: policy)
        except PreflightRefusal as refusal:
            from open_intelligence.runtime.records import encode
            if args.json:
                print(encode(refusal).decode())
            else:
                print(f"Preflight REFUSED: {refusal.run_id}; actor={refusal.actor}; "
                      f"local authority={refusal.authorization_basis}; {refusal.timestamp}; "
                      + "; ".join(refusal.reasons))
            return 2
        print((render_json if args.json else render_text)(result, policy=policy))
        return 0 if result.fulfilled else 1

    if args.command == "analyze-lei":
        from open_intelligence.runtime.lei_profile import define_lei_run, local_lei_policy
        from open_intelligence.runtime.presentation import render_json, render_text
        from open_intelligence.runtime.runner import PreflightRefusal, run
        if not args.actor or not args.actor.strip():
            parser.error("analyze-lei requires --actor identifying the actual local operator")
        if args.composition or args.pack != "founding-year" or args.dataset != "original-conflict":
            parser.error("analyze-lei uses the fixed LEI profile; Pack/dataset/composition options apply to analyze-fixture")
        try:
            definition = define_lei_run(actor=args.actor,
                authorization_basis="explicit local CLI LEI example-inspection harness grant/v1")
            policy = local_lei_policy(definition)
            result = run(definition, policy_provider=lambda _: policy)
        except (PreflightRefusal, ValueError, OSError):
            print('{"preflight":"refused; LEI requirements unavailable"}' if args.json else
                  "Preflight REFUSED: LEI requirements unavailable.")
            return 2
        print((render_json if args.json else render_text)(result, policy=policy))
        return 0 if result.fulfilled else 1

    logger = configure_logging(settings.log_level)
    logger.info("bootstrap_ready")
    print("Open Intelligence bootstrap ready.")
    return 0

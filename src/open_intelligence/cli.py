"""Entry point: dispatches to the research, graph and analysis commands; without a
command it checks the configuration and reports that the installation is ready."""

import argparse
from importlib.metadata import version
import sys

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging

ACQUISITION_COMMANDS = ("research", "acquire", "originals", "dip", "caselaw", "lobby", "workspace")


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in ACQUISITION_COMMANDS:
        from open_intelligence.acquisition import cli as acquisition_cli
        return acquisition_cli.main(sys.argv[1:])
    if len(sys.argv) > 1 and sys.argv[1] == "graph":
        from open_intelligence.graph import cli as graph_cli
        return graph_cli.main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "analyze-original":
        from open_intelligence.ai import cli as ai_cli
        return ai_cli.main(sys.argv[2:])
    parser = argparse.ArgumentParser(
        description="Open Intelligence. Commands: " + ", ".join(ACQUISITION_COMMANDS)
        + ", graph, analyze-original (each has --help).")
    parser.add_argument("--version", action="version", version=version("open-intelligence"))
    parser.parse_args()

    try:
        settings = Settings.from_env()
    except ValueError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2
    logger = configure_logging(settings.log_level)
    logger.info("bootstrap_ready")
    print("Open Intelligence bootstrap ready.")
    return 0

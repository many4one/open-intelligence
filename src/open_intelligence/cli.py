"""Entry point: dispatches to the research, graph and analysis commands; without a
command it checks the configuration and reports that the installation is ready."""

import argparse
from importlib.metadata import version
import sys

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging

ACQUISITION_COMMANDS = ("research", "acquire", "originals", "dip", "caselaw", "lobby", "workspace")
COMMANDS = (
    ("research", "find candidate companies in GLEIF and SEC EDGAR"),
    ("acquire", "download and store originals of one company (GLEIF, SEC EDGAR)"),
    ("dip", "search and store Bundestag DIP documents"),
    ("caselaw", "search and store federal court decisions"),
    ("lobby", "search and store lobbying and foreign-agent register records"),
    ("originals", "list, show, export, verify, delete or import stored originals"),
    ("workspace", "create or list private research workspaces"),
    ("analyze-original", "AI analysis of a stored original with verified quotations"),
    ("graph", "entity and relationship store, FollowTheMoney export"),
)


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
        prog="open-intelligence", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Open Intelligence: retrieve sources, analyze them and check results against the originals.",
        epilog="commands (each has --help):\n" + "\n".join(f"  {name:<17} {text}" for name, text in COMMANDS)
        + "\n\nWithout a command, the configuration is checked and the installation reported ready.")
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

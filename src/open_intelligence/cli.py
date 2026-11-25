"""Entry point: dispatches to the research, graph and analysis commands; without a
command it checks the configuration and reports that the installation is ready."""

import argparse
from importlib.metadata import version
import sys

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging

# The single command table: what --help advertises is exactly what is dispatched.
COMMANDS = (
    ("research", "acquisition", "find candidate companies in GLEIF and SEC EDGAR"),
    ("acquire", "acquisition", "download and store originals of one company (GLEIF, SEC EDGAR)"),
    ("dip", "acquisition", "search and store Bundestag DIP documents"),
    ("caselaw", "acquisition", "search and store federal court decisions"),
    ("lobby", "acquisition", "search and store lobbying and foreign-agent register records"),
    ("originals", "acquisition", "list, show, export, verify, delete or import stored originals"),
    ("workspace", "acquisition", "create or list private research workspaces"),
    ("analyze-original", "analysis", "AI analysis of a stored original with verified quotations"),
    ("graph", "graph", "entity and relationship store, FollowTheMoney export"),
    ("documents", "documents", "extract stored originals (local) and search them (full text, semantic)"),
    ("report", "report", "write a cited report from stored documents with a language model"),
    ("compare", "compare", "find shared wording between stored documents; HTML pages per pair"),
    ("case", "case", "collect stored originals under a research question and compare them"),
    ("knowledge", "knowledge", "claims with evidence and reviews, knowledge entries and links"),
    ("redaktion", "redaktion", "local editorial workplace in the browser (127.0.0.1 only)"),
)
ACQUISITION_COMMANDS = tuple(name for name, target, _ in COMMANDS if target == "acquisition")


def _dispatch(command: str, argv: list[str]) -> int:
    """Run ``command``; ``argv`` are the arguments after the command name."""
    target = next(t for name, t, _ in COMMANDS if name == command)
    if target == "acquisition":
        from open_intelligence.acquisition import cli as acquisition_cli
        return acquisition_cli.main([command, *argv])
    if target == "graph":
        from open_intelligence.graph import cli as graph_cli
        return graph_cli.main(argv)
    if target == "documents":
        from open_intelligence.documents import cli as documents_cli
        return documents_cli.main(argv)
    if target == "compare":
        from open_intelligence.comparison import cli as compare_cli
        return compare_cli.main(argv)
    if target == "case":
        from open_intelligence.cases import cli as case_cli
        return case_cli.main(argv)
    if target == "redaktion":
        from open_intelligence.redaktion import cli as redaktion_cli
        return redaktion_cli.main(argv)
    if target == "knowledge":
        from open_intelligence.knowledge import cli as knowledge_cli
        return knowledge_cli.main(argv)
    if target == "report":
        from open_intelligence.reports import cli as report_cli
        return report_cli.main(argv)
    from open_intelligence.ai import cli as ai_cli
    return ai_cli.main(argv)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in {name for name, _, _ in COMMANDS}:
        return _dispatch(sys.argv[1], sys.argv[2:])
    parser = argparse.ArgumentParser(
        prog="open-intelligence", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Open Intelligence: retrieve sources, analyze them and check results against the originals.",
        epilog="commands (each has --help):\n" + "\n".join(f"  {name:<17} {text}" for name, _, text in COMMANDS)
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

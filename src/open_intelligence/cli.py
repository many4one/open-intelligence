"""Executable startup check; no analytical work is performed."""

import argparse
from importlib.metadata import version
import sys

from open_intelligence.config import Settings
from open_intelligence.logging import configure_logging


def main() -> int:
    parser = argparse.ArgumentParser(description="Open Intelligence bootstrap")
    parser.add_argument(
        "--version", action="version", version=version("open-intelligence")
    )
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

"""The command-line contract: commands, options, positionals, defaults, choices and
required flags must not change unintentionally. ``cli_contract.json`` was recorded
before the CLI refactoring; update it only together with a deliberate CLI change
(``python tests/cli_contract.py > tests/cli_contract.json``)."""

import argparse
import contextlib
import io
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import cli_contract  # noqa: E402

RECORDED = json.loads((Path(__file__).parent / "cli_contract.json").read_text())


def test_cli_contract_is_unchanged():
    assert cli_contract.contract() == RECORDED


def _leaf_parsers():
    from open_intelligence.acquisition import cli as acquisition
    from open_intelligence.ai import cli as ai
    from open_intelligence.graph import cli as graph

    def walk(parser, path):
        subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
        if not subs:
            yield path, parser
        for action in subs:
            for name, sub in action.choices.items():
                yield from walk(sub, path + (name,))
    yield from walk(acquisition.build_parser(), ())
    yield from walk(graph.build_parser(), ("graph",))
    yield ("analyze-original",), ai.build_parser()


@pytest.mark.parametrize("option", ["--actor", "--store", "--workspace"])
def test_common_options_mean_the_same_everywhere(option):
    seen = {}
    for path, parser in _leaf_parsers():
        for action in parser._actions:
            if option in action.option_strings:
                seen[" ".join(path)] = (action.help, action.required, action.default)
    assert len(seen) >= (14 if option != "--workspace" else 13)
    assert len(set(seen.values())) == 1, seen


def test_exit_codes_are_shared():
    from open_intelligence import cli_common
    from open_intelligence.acquisition import cli as acquisition, documents, lobby, originals_cli
    from open_intelligence.ai import cli as ai
    from open_intelligence.graph import cli as graph
    for module in (acquisition, documents, lobby, originals_cli, ai, graph):
        for name in ("OK", "NOTHING", "USAGE", "PARTIAL", "FAILED", "INTEGRITY"):
            if hasattr(module, name):
                assert getattr(module, name) == getattr(cli_common, name), (module.__name__, name)


def test_graph_and_analysis_do_not_depend_on_the_acquisition_cli():
    root = Path(__file__).resolve().parents[1] / "src/open_intelligence"
    for path in (root / "graph/cli.py", root / "ai/cli.py"):
        assert "acquisition.cli" not in path.read_text() and "acquisition import cli" not in path.read_text()


def test_top_level_help_lists_every_command(monkeypatch):
    from open_intelligence import cli
    monkeypatch.setattr(sys, "argv", ["open-intelligence", "--help"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 0
    listed = {line.split()[0] for line in out.getvalue().split("commands (each has --help):")[1].splitlines()
              if line.startswith("  ")}
    assert listed == set(cli.ACQUISITION_COMMANDS) | {"graph", "analyze-original"}

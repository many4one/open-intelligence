"""The command-line contract: commands, options, positionals, defaults, choices and
required flags must not change unintentionally. ``cli_contract.json`` was recorded
before the CLI refactoring; update it only together with a deliberate CLI change
(``python tests/cli_contract.py > tests/cli_contract.json``)."""

import argparse
import ast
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
    from open_intelligence.documents import cli as documents
    yield from walk(documents.build_parser(), ("documents",))
    from open_intelligence.reports import cli as report
    yield ("report",), report.build_parser()
    from open_intelligence.cases import cli as case
    from open_intelligence.comparison import cli as compare
    from open_intelligence.knowledge import cli as knowledge
    from open_intelligence.redaktion import cli as redaktion
    yield from walk(case.build_parser(), ("case",))
    yield ("compare",), compare.build_parser()
    yield from walk(knowledge.build_parser(), ("knowledge",))
    yield ("redaktion",), redaktion.build_parser()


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


def _imported_modules(path: Path, package: str) -> set[str]:
    """Every module (and ``module.name``) a source file imports, from its syntax tree."""
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:  # relative import: resolve against the file's package
                parent = package.rsplit(".", node.level - 1)[0] if node.level > 1 else package
                base = f"{parent}.{base}" if base else parent
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return found


@pytest.mark.parametrize("relative,package", [("graph/cli.py", "open_intelligence.graph"),
                                              ("ai/cli.py", "open_intelligence.ai")])
def test_graph_and_analysis_do_not_depend_on_the_acquisition_cli(relative, package):
    path = Path(__file__).resolve().parents[1] / "src/open_intelligence" / relative
    imported = _imported_modules(path, package)
    assert "open_intelligence.cli_common" in imported  # sanity: the inspection sees real imports
    assert "open_intelligence.acquisition.cli" not in imported


def _top_level_help(monkeypatch) -> str:
    from open_intelligence import cli
    monkeypatch.setattr(sys, "argv", ["open-intelligence", "--help"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 0
    return out.getvalue()


def test_top_level_help_lists_exactly_the_command_table(monkeypatch):
    from open_intelligence import cli
    text = _top_level_help(monkeypatch).split("commands (each has --help):")[1]
    listed = [line.split()[0] for line in text.splitlines() if line.startswith("  ")]
    assert listed == [name for name, _, _ in cli.COMMANDS]


def test_command_table_matches_the_real_parsers():
    """The table cannot drift from what the acquisition parser actually implements."""
    from open_intelligence import cli
    from open_intelligence.acquisition import cli as acquisition
    (subcommands,) = [a for a in acquisition.build_parser()._actions if isinstance(a, argparse._SubParsersAction)]
    assert set(cli.ACQUISITION_COMMANDS) == set(subcommands.choices) == set(acquisition.COMMANDS)


def test_every_advertised_command_is_dispatched_to_its_module(monkeypatch):
    from open_intelligence import cli
    from open_intelligence.acquisition import cli as acquisition
    from open_intelligence.ai import cli as ai
    from open_intelligence.cases import cli as case
    from open_intelligence.comparison import cli as compare
    from open_intelligence.documents import cli as documents
    from open_intelligence.graph import cli as graph
    from open_intelligence.knowledge import cli as knowledge
    from open_intelligence.redaktion import cli as redaktion
    from open_intelligence.reports import cli as report
    targets = {"acquisition": acquisition, "graph": graph, "analysis": ai, "documents": documents, "report": report,
               "compare": compare, "case": case, "knowledge": knowledge,
               "redaktion": redaktion}
    for name, target, _ in cli.COMMANDS:
        calls = []
        for key, module in targets.items():
            monkeypatch.setattr(module, "main", lambda argv, key=key: calls.append((key, argv)) or 42)
        monkeypatch.setattr(sys, "argv", ["open-intelligence", name, "--example", "value"])
        assert cli.main() == 42
        expected = [name, "--example", "value"] if target == "acquisition" else ["--example", "value"]
        assert calls == [(target, expected)], name
    monkeypatch.undo()


@pytest.mark.parametrize("name", [name for name, _, _ in __import__("open_intelligence.cli").cli.COMMANDS])
def test_every_advertised_command_reaches_its_real_parser(monkeypatch, name):
    """End to end without mocks: ``open-intelligence NAME --help`` shows that command's own usage."""
    from open_intelligence import cli
    monkeypatch.setattr(sys, "argv", ["open-intelligence", name, "--help"])
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 0
    assert out.getvalue().startswith(f"usage: open-intelligence {name}")

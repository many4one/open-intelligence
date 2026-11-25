"""Machine-readable description of every command-line parser (options, positionals,
defaults, choices, required flags, nested commands), used to detect unintended
changes to the command-line contract. Help texts are deliberately excluded."""

import argparse
import os
import sys

ENV = ("OI_STORE", "OI_MODEL", "OI_MODEL_BASE_URL", "OI_ALLOW_EXTERNAL_MODEL", "OI_SEC_USER_AGENT")


class _Captured(Exception):
    def __init__(self, parser):
        self.parser = parser


def _capture(call):
    """Run ``call`` until it parses its arguments and return that parser."""
    original = argparse.ArgumentParser.parse_args

    def capture(self, *args, **kwargs):
        raise _Captured(self)
    argparse.ArgumentParser.parse_args = capture
    try:
        call()
    except _Captured as captured:
        return captured.parser
    finally:
        argparse.ArgumentParser.parse_args = original
    raise AssertionError("no parser was built")


def _value(value):
    if isinstance(value, range):
        return f"range({value.start}, {value.stop})"
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_value(v) for v in value]
    if callable(value):
        return getattr(value, "__name__", type(value).__name__)
    return value


def describe(parser):
    result = {}
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if isinstance(action, argparse._SubParsersAction):
            result["<commands>"] = {name: describe(sub) for name, sub in sorted(action.choices.items())}
            result["<commands-required>"] = action.required
            continue
        key = " ".join(action.option_strings) or f"<{action.dest}>"
        result[key] = {"dest": action.dest, "action": type(action).__name__, "required": action.required,
                       "default": _value(action.default), "choices": _value(action.choices),
                       "nargs": action.nargs, "type": _value(action.type), "const": _value(action.const),
                       "metavar": action.metavar}
    return result


def contract() -> dict:
    saved = {k: os.environ.pop(k) for k in ENV if k in os.environ}
    argv = sys.argv
    try:
        from open_intelligence import cli as top
        from open_intelligence.acquisition import cli as acquisition
        from open_intelligence.ai import cli as ai
        from open_intelligence.documents import cli as documents
        from open_intelligence.graph import cli as graph
        from open_intelligence.reports import cli as report
        from open_intelligence.cases import cli as case
        from open_intelligence.comparison import cli as compare
        from open_intelligence.knowledge import cli as knowledge
        from open_intelligence.redaktion import cli as redaktion
        sys.argv = ["open-intelligence"]
        return {"top": describe(_capture(top.main)),
                "acquisition": describe(_capture(lambda: acquisition.main(["--help"]))),
                "graph": describe(_capture(lambda: graph.main(["--help"]))),
                "analyze-original": describe(_capture(lambda: ai.main(["--help"]))),
                "documents": describe(_capture(lambda: documents.main(["--help"]))),
                "report": describe(_capture(lambda: report.main(["--help"]))),
                # Since C1.0e (D8): the commands C1 changes, so that every change to them is deliberate.
                "case": describe(case.build_parser()),
                "compare": describe(compare.build_parser()),
                "knowledge": describe(knowledge.build_parser()),
                "redaktion": describe(redaktion.build_parser())}
    finally:
        sys.argv = argv
        os.environ.update(saved)


if __name__ == "__main__":
    import json
    print(json.dumps(contract(), indent=1, sort_keys=True))

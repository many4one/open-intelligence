"""The documents that apply today name only commands, options and files that exist (#207, Paket 1).

Every ``open-intelligence …`` (and ``docker compose run --rm oi …``) in README, DEVELOPMENT, CONTEXT, AGENTS and the
active guides under ``docs/`` is compared with the recorded command line (``tests/cli_contract.json``): each command
and subcommand must exist, a fixed choice (``originals verify``) must be one of its choices and every option must
belong to the command or one of the commands above it. Every relative link must lead to a file that exists.
History (``docs/archive/``, ``docs/audits/``, the ADR files) is not read: it records what was, not what is.

Reads files only; changes nothing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACTIVE = ("README.md", "DEVELOPMENT.md", "CONTEXT.md", "AGENTS.md", "docs/deployment.md", "docs/documents.md",
          "docs/plan.md", "docs/eingefroren.md")
CONTRACT = json.loads((ROOT / "tests" / "cli_contract.json").read_text(encoding="utf-8"))
COMMAND = re.compile(r"(?:open-intelligence|docker compose run --rm oi)((?:[ \t]+[^\s`|;&>#)]+)+)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
PLACEHOLDER = re.compile(r"^[<\[{\"'$…]|[|…*]|\.\.\.$")
# Options of other programs that the documents name (uv, pytest, git, docker, rsync, sqlite3, pdftotext …)
NOT_OURS = {"--locked", "--frozen", "--no-dev", "--group", "--extra", "--rm", "--numeric-ids", "--reprocess-all"}
# Commands that were removed: named only where a document says that they were removed.
REMOVED = {"report", "analyze-original"}


def _top() -> dict:
    """The command names a person types first, each with its recorded parser."""
    found = {}
    for group, node in CONTRACT.items():
        if group == "top":
            continue
        if group == "acquisition":
            found.update(node["<commands>"])
        else:
            found[group] = node
    return found


TOP = _top()
INLINE = re.compile(r"`([^`\n]+)`")


def _all_options(node) -> set[str]:
    found = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key.startswith("--"):
                found.add(key)
            found |= _all_options(value)
    return found


ALL_OPTIONS = _all_options(CONTRACT) | {"--help", "--version"}


def _options(node: dict) -> set[str]:
    return {key for key in node if key.startswith("-")}


def _first_choices(node: dict) -> set[str] | None:
    """The fixed choices the first word after a command must be one of: its ``<action>`` (or ``<kind>``), or,
    when every positional of the command has fixed choices, any of them. None when the first word is free."""
    positionals = {key: value for key, value in node.items()
                   if key.startswith("<") and key.endswith(">") and not key.startswith("<commands")}
    for key in ("<action>", "<kind>"):
        if isinstance((positionals.get(key) or {}).get("choices"), list):
            return set(positionals[key]["choices"])
    if positionals and all(isinstance(v.get("choices"), list) for v in positionals.values()):
        return set().union(*(v["choices"] for v in positionals.values()))
    return None


def check_command(tokens: list[str], line: str = "") -> str | None:
    """Why this written command does not exist as written, or None. ``line``: the whole line, which may say
    that a command was removed."""
    if not tokens or tokens[0].startswith("-"):
        return None                                         # the bare entry point or --version
    name = tokens[0]
    if PLACEHOLDER.search(name):
        return None
    if name in REMOVED and re.search(r"removed|entfernt", line, re.IGNORECASE):
        return None
    if name not in TOP:
        return f"no command {name!r}"
    chain, node = [TOP[name]], TOP[name]
    rest = tokens[1:]
    first = _first_choices(node)
    for token in rest:
        if token.startswith("--"):
            option = token.split("=", 1)[0]
            if option not in {"--help"} and not any(option in _options(n) for n in chain):
                return f"{' '.join(tokens[:1])}: no option {option}"
            continue
        commands = node.get("<commands>")
        alternatives = token.split("|")
        if commands is not None and len(alternatives) > 1 and all(re.fullmatch(r"[a-z-]+", a) for a in alternatives):
            # `preflight|release`: each must exist; the words after them are checked against the first
            missing = [a for a in alternatives if a not in commands]
            if missing:
                return f"{name}: no subcommand {missing[0]!r}"
            node = commands[alternatives[0]]
            chain.append(node)
            first = _first_choices(node)
            continue
        if token.startswith("-") or PLACEHOLDER.search(token):
            continue
        if commands is not None:
            if token not in commands:
                return f"{name}: no subcommand {token!r}"
            node = commands[token]
            chain.append(node)
            first = _first_choices(node)
            continue
        if first is not None and token not in first:
            return f"{name}: {token!r} is none of {sorted(first)}"
        first = None
    return None


def _commands_in(text: str) -> list[tuple[int, list[str], str]]:
    """(line number, words, context): the context is the line with the heading of its section, which may say that
    the section lists removed parts."""
    found, heading, fenced = [], "", False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        if line.startswith("#") and not line.startswith("#!") and not fenced:
            heading = line
        context = f"{heading}\n{line}"
        matched = list(COMMAND.finditer(line))
        for match in matched:
            found.append((number, match.group(1).split(), context))
        if fenced or matched:
            continue
        # A command written inline without the program name (`originals delete ID --confirm`)
        for span in INLINE.findall(line):
            words = span.split()
            if words and words[0] in TOP and len(words) > 1:
                found.append((number, words, context))
    return found


def _loose_options(text: str) -> list[tuple[int, str, str]]:
    """Options named on their own (`--out`): each must be an option of some command."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        for span in INLINE.findall(line):
            for option in re.findall(r"(?<![\w-])(--[a-z][a-z0-9-]*)", span):
                found.append((number, option, line))
    return found


def test_every_written_command_and_option_exists():
    wrong = []
    for name in ACTIVE:
        for number, tokens, context in _commands_in((ROOT / name).read_text(encoding="utf-8")):
            why = check_command(tokens, context + ("\nentfernt" if name == "docs/eingefroren.md" else ""))
            if why:
                wrong.append(f"{name}:{number}: {why}")
    assert not wrong, "\n".join(wrong)


def test_every_option_named_on_its_own_exists():
    wrong = [f"{name}:{number}: {option}" for name in ACTIVE
             for number, option, line in _loose_options((ROOT / name).read_text(encoding="utf-8"))
             if option not in ALL_OPTIONS and option not in NOT_OURS
             and not re.search(r"removed|entfernt", line, re.IGNORECASE)]
    assert not wrong, "\n".join(wrong)


def test_every_relative_link_leads_to_a_file():
    wrong = []
    for name in ACTIVE:
        path = ROOT / name
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for target in LINK.findall(line):
                if re.match(r"^(?:[a-z]+:|#)", target) or PLACEHOLDER.search(target):
                    continue
                if not (path.parent / target.split("#", 1)[0]).exists():
                    wrong.append(f"{name}:{number}: {target}")
    assert not wrong, "\n".join(wrong)


def test_the_check_itself_finds_a_wrong_command_option_and_choice():
    """Counter-proof: the check is not empty."""
    assert check_command(["originals", "verify", "--repair", "--actor", "x"]) is None
    assert check_command(["knowledge", "article", "export", "w", "--out", "d"]) is None
    assert check_command(["originals", "verify", "--allow-external"]) is not None
    assert check_command(["originals", "vanish"]) is not None
    assert check_command(["knowledge", "artikel", "export"]) is not None
    assert check_command(["analyze-original", "x"]) is not None
    assert check_command(["analyze-original"], "`analyze-original` was removed") is None
    assert check_command(["knowledge", "block", "claim", "7", "--reason", "privacy"]) is None
    assert check_command(["knowledge", "block", "satz", "7"]) is not None

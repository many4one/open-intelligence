#!/usr/bin/env python3
"""Code and test figures for the architecture and code audit after C2.3 (docs/audits/…), from the sources alone.

    uv run python scripts/audit/metrics.py code  [--root DIR]            # DIR: a checkout (default: this one)
    uv run python scripts/audit/metrics.py tests [--root DIR] [--junit FILE]

``code`` prints, as Markdown: files, lines, classes and functions per package; the largest files and functions;
the functions with the highest cyclomatic complexity; duplicated code; imports between the packages (at module
level and inside functions) with cycles; and accesses to private names of other modules. ``tests`` prints the
size of the test suite and, with the JUnit file of a run (``pytest --junitxml``), the time per test file and the
slowest tests.

Definitions (kept simple on purpose, the same for every commit they are applied to):
- code line: a line that is not blank and not only a comment (docstrings count);
- cyclomatic complexity of a function: 1 + the number of ``if``/``elif``, ``for``, ``while``, ``except``,
  conditional expressions, comprehension loops and conditions, ``case`` clauses and the extra operands of
  ``and``/``or``, without the bodies of nested functions;
- duplicated code: a window of eight consecutive code lines (stripped) that occurs at two places or more;
- private access across modules: an attribute ``x._name`` (not ``self``/``cls``, no dunder) whose name is not
  defined in the accessing file, and ``from … import _name``.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from pathlib import Path
import re
import tomllib
import xml.etree.ElementTree as ElementTree

PACKAGE = "open_intelligence"
WINDOW = 8
FROZEN = ("gold", "review", "evaluation", "report", "analyze", "finalize")  # test files of the frozen components (removed 2026-12-11)


def code_lines(text: str) -> list[tuple[int, str]]:
    return [(number, line.strip()) for number, line in enumerate(text.splitlines(), 1)
            if line.strip() and not line.strip().startswith("#")]


class Complexity(ast.NodeVisitor):
    def __init__(self):
        self.value = 1

    def generic_visit(self, node):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.match_case)):
            self.value += 1
        elif isinstance(node, ast.BoolOp):
            self.value += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            self.value += 1 + len(node.ifs)
        super().generic_visit(node)

    def visit_FunctionDef(self, node):  # nested functions count on their own
        pass

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = generic_visit


def complexity(function: ast.AST) -> int:
    visitor = Complexity()
    for child in ast.iter_child_nodes(function):
        visitor.visit(child)
    return visitor.value


def package_of(path: Path, source: Path) -> str:
    parts = path.relative_to(source).parts
    return parts[0] if len(parts) > 1 else "(Wurzel)"


def module_name(path: Path, source: Path) -> str:
    return ".".join(path.relative_to(source).with_suffix("").parts)


def md_table(header: list[str], rows: list[list]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" if i == 0 else "---:" for i in range(len(header))) + "|"]
    return "\n".join(lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows])


def strongly_connected(graph: dict[str, set[str]]) -> list[list[str]]:
    """Tarjan; only the components with more than one node."""
    index, low, on_stack, stack, found, counter = {}, {}, set(), [], [], [0]

    def visit(node):
        index[node] = low[node] = counter[0]
        counter[0] += 1
        stack.append(node)
        on_stack.add(node)
        for target in graph.get(node, ()):
            if target not in index:
                visit(target)
                low[node] = min(low[node], low[target])
            elif target in on_stack:
                low[node] = min(low[node], index[target])
        if low[node] == index[node]:
            component = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == node:
                    break
            if len(component) > 1:
                found.append(sorted(component))

    import sys
    sys.setrecursionlimit(10000)
    for node in sorted(graph):
        if node not in index:
            visit(node)
    return sorted(found)


def code(root: Path) -> None:
    source = root / "src" / PACKAGE
    files = sorted(source.rglob("*.py"))
    per_package: dict[str, Counter] = defaultdict(Counter)
    functions, sizes, defined, accesses, private_imports = [], [], defaultdict(set), [], []
    edges_top, edges_deferred = Counter(), Counter()
    module_graph: dict[str, set[str]] = defaultdict(set)
    modules = {module_name(path, source) for path in files}
    windows: dict[int, list[tuple[str, int]]] = defaultdict(list)
    lines_of: dict[str, list[tuple[int, str]]] = {}
    for path in files:
        text = path.read_text(encoding="utf-8")
        name, package = module_name(path, source), package_of(path, source)
        tree = ast.parse(text)
        lines = code_lines(text)
        lines_of[name] = lines
        counter = per_package[package]
        counter["Dateien"] += 1
        counter["Zeilen"] += len(text.splitlines())
        counter["Codezeilen"] += len(lines)
        sizes.append((len(text.splitlines()), name))
        for start in range(len(lines) - WINDOW + 1):
            windows[hash("\n".join(line for _, line in lines[start:start + WINDOW]))].append((name, start))
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                child.parent = parent
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                counter["Klassen"] += 1
                defined[name].add(node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                counter["Funktionen"] += 1
                defined[name].add(node.name)
                functions.append((node.end_lineno - node.lineno + 1, complexity(node), f"{name}.{node.name}",
                                  node.lineno))
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
                defined[name].add(node.attr)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                defined[name].add(node.id)
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                deferred, parent = False, getattr(node, "parent", None)
                while parent is not None:
                    deferred = deferred or isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef))
                    parent = getattr(parent, "parent", None)
                targets = []
                if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == PACKAGE:
                    base = node.module.split(".")[1:]
                    for alias in node.names:
                        full = ".".join(base + [alias.name])
                        targets.append(full if full in modules else ".".join(base) if base else alias.name)
                        if alias.name.startswith("_") and not alias.name.startswith("__"):
                            private_imports.append((name, ".".join(base), alias.name, node.lineno))
                elif isinstance(node, ast.Import):
                    targets += [".".join(a.name.split(".")[1:]) for a in node.names if a.name.split(".")[0] == PACKAGE]
                for target in filter(None, targets):
                    target_package = target.split(".")[0] if "." in target or (source / target).is_dir() else "(Wurzel)"
                    if target_package != package:
                        (edges_deferred if deferred else edges_top)[(package, target_package)] += 1
                    if target in modules and target != name:
                        module_graph[name].add(target)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr.startswith("_") and not node.attr.startswith("__") \
                    and not (isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")) \
                    and node.attr not in defined[name]:
                accesses.append((name, node.attr, node.lineno))
    for name in list(defined):  # second pass is not needed: definitions of a file are complete before its accesses
        pass

    print("### Umfang je Paket\n")
    rows = [[package, c["Dateien"], c["Zeilen"], c["Codezeilen"], c["Klassen"], c["Funktionen"]]
            for package, c in sorted(per_package.items(), key=lambda item: -item[1]["Codezeilen"])]
    total = [sum(row[i] for row in rows) for i in range(1, 6)]
    print(md_table(["Paket", "Dateien", "Zeilen", "Codezeilen", "Klassen", "Funktionen"], rows + [["**Summe**", *total]]))

    print("\n### Größte Dateien\n")
    print(md_table(["Modul", "Zeilen"], [[name, size] for size, name in sorted(sizes, reverse=True)[:12]]))

    print("\n### Längste Funktionen\n")
    print(md_table(["Funktion", "Zeilen", "Komplexität"],
                   [[f"{name} (Zeile {line})", length, value] for length, value, name, line
                    in sorted(functions, reverse=True)[:15]]))

    print("\n### Höchste zyklomatische Komplexität\n")
    print(md_table(["Funktion", "Komplexität", "Zeilen"],
                   [[f"{name} (Zeile {line})", value, length] for length, value, name, line
                    in sorted(functions, key=lambda f: -f[1])[:20]]))
    values = sorted(f[1] for f in functions)
    print(f"\nFunktionen: {len(values)}; Komplexität Median {values[len(values) // 2]}, 90. Perzentil "
          f"{values[int(len(values) * 0.9)]}, über 15: {sum(v > 15 for v in values)}, über 25: "
          f"{sum(v > 25 for v in values)}; Funktionen über 60 Zeilen: {sum(f[0] > 60 for f in functions)}.")

    duplicated: dict[str, set[int]] = defaultdict(set)
    partner: dict[tuple[str, int], tuple[str, int]] = {}
    for places in windows.values():
        if len(places) > 1:
            for name, start in places:
                duplicated[name].update(range(start, start + WINDOW))
                partner[(name, start)] = next(p for p in places if p != (name, start))
    all_lines = sum(len(lines) for lines in lines_of.values())
    doubled = sum(len(found) for found in duplicated.values())
    print(f"\n### Duplikate\n\nCodezeilen in mehrfach vorkommenden Fenstern von {WINDOW} Zeilen: {doubled} von "
          f"{all_lines} ({100 * doubled / all_lines:.1f} %).\n")
    runs = []
    for name, found in duplicated.items():
        ordered = sorted(found)
        start = previous = ordered[0]
        for index in ordered[1:] + [None]:
            if index is None or index != previous + 1:
                other = partner.get((name, start))
                runs.append((previous - start + 1, name, lines_of[name][start][0], lines_of[name][previous][0],
                             f"{other[0]}:{lines_of[other[0]][other[1]][0]}" if other else ""))
                start = index
            previous = index
    seen, rows = set(), []
    for length, name, first, last, other in sorted(runs, reverse=True):
        key = tuple(sorted((name, other.split(":")[0])))
        if key in seen or len(rows) >= 14:
            continue
        seen.add(key)
        rows.append([f"{name}:{first}–{last}", length, other])
    print(md_table(["Stelle", "Codezeilen", "auch in"], rows))

    print("\n### Importe zwischen den Paketen (Anzahl: auf Modulebene / innerhalb von Funktionen)\n")
    packages = sorted({p for edge in list(edges_top) + list(edges_deferred) for p in edge})
    print(md_table(["von ↓ nach →", *packages],
                   [[a, *[f"{edges_top[(a, b)] or ''}{'/' + str(edges_deferred[(a, b)]) if edges_deferred[(a, b)] else ''}"
                          or "·" for b in packages]] for a in packages]))
    for label, edges in (("auf Modulebene", edges_top), ("einschließlich verzögerter Importe",
                                                         edges_top + edges_deferred)):
        graph = defaultdict(set)
        for (a, b) in edges:
            graph[a].add(b)
        cycles = strongly_connected(graph)
        print(f"\nZyklen zwischen Paketen ({label}): " + ("; ".join(" ↔ ".join(c) for c in cycles) or "keine"))
    cycles = strongly_connected(module_graph)
    print("\nZyklen zwischen Modulen (alle Importe): " + ("; ".join(", ".join(c) for c in cycles) or "keine"))

    print("\n### Zugriffe auf private Namen anderer Module\n")
    owners = defaultdict(set)
    for name, names in defined.items():
        for item in names:
            if item.startswith("_"):
                owners[item].add(name)
    by_pair: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for name, attr, _ in accesses:
        owner = sorted(owners.get(attr, {"(unbekannt)"}))
        by_pair[(name, owner[0] if len(owner) == 1 else "(mehrere)")][attr] += 1
    rows = sorted(([name, owner, sum(c.values()), ", ".join(f"{a} ({n})" for a, n in c.most_common(6))]
                   for (name, owner), c in by_pair.items() if owner not in ("(unbekannt)",)),
                  key=lambda row: -row[2])
    print(md_table(["zugreifendes Modul", "Eigentümer", "Zugriffe", "häufigste Namen"], rows[:22]))
    print(f"\nSumme der Zugriffe: {sum(row[2] for row in rows)} in {len({row[0] for row in rows})} Modulen; "
          f"`from … import _name`: {len(private_imports)}"
          + (" (" + ", ".join(sorted({f"{m}←{o}.{n}" for m, o, n, _ in private_imports})[:12]) + ")"
             if private_imports else "") + ".")

    lock = root / "uv.lock"
    project = tomllib.loads((root / "pyproject.toml").read_text())
    print("\n### Abhängigkeiten\n")
    print("Laufzeit: " + ", ".join(project["project"].get("dependencies", [])) + ".")
    for group, items in project.get("dependency-groups", {}).items():
        print(f"Gruppe `{group}`: " + ", ".join(map(str, items)) + ".")
    if lock.exists():
        locked = re.findall(r"^\[\[package\]\]", lock.read_text(), re.M)
        print(f"Gesperrte Pakete in uv.lock: {len(locked)}.")

    docs = [p for p in (root / "docs").rglob("*.md")] if (root / "docs").exists() else []
    active = [p for p in docs if "archive" not in p.parts]
    templates = list(source.rglob("*.j2"))
    print("\n### Dokumentation und Vorlagen\n")
    print(f"Markdown-Dateien unter docs/: {len(docs)} ({sum(len(p.read_text(errors='replace').splitlines()) for p in docs)} "
          f"Zeilen), davon außerhalb von docs/archive: {len(active)} "
          f"({sum(len(p.read_text(errors='replace').splitlines()) for p in active)} Zeilen); ADR-Dateien: "
          f"{len(list((root / 'docs' / 'architecture' / 'decisions').glob('0*.md')))}; README.md: "
          f"{len((root / 'README.md').read_text().splitlines())} Zeilen; Jinja-Vorlagen: {len(templates)} "
          f"({sum(len(p.read_text().splitlines()) for p in templates)} Zeilen).")


def tests(root: Path, junit: Path | None) -> None:
    files = sorted((root / "tests").glob("test_*.py"))
    rows, total = [], Counter()
    for path in files:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
        functions = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]
        frozen = any(word in path.name for word in FROZEN)
        row = {"datei": path.name, "zeilen": len(text.splitlines()), "testfunktionen": len(functions),
               "monkeypatch": text.count("monkeypatch.setattr"), "sql": len(re.findall(r"\.execute\(", text)),
               "eingefroren": frozen}
        rows.append(row)
        for key in ("zeilen", "testfunktionen", "monkeypatch", "sql"):
            total[key] += row[key]
            total[("eingefroren", key)] += row[key] if frozen else 0
    helpers = [p for p in (root / "tests").glob("*.py") if not p.name.startswith("test_")]
    print("### Testsuite (statisch)\n")
    print(f"Testdateien: {len(files)} (dazu {len(helpers)} Hilfsmodule), Zeilen {total['zeilen']}, Testfunktionen "
          f"{total['testfunktionen']} (ohne Parametrisierung), `monkeypatch.setattr` {total['monkeypatch']}, "
          f"`.execute(`-Aufrufe in Tests {total['sql']}. Davon zu eingefrorenen Bausteinen (Dateinamen mit "
          f"{', '.join(FROZEN)}): {sum(r['eingefroren'] for r in rows)} Dateien, {total[('eingefroren', 'zeilen')]} "
          f"Zeilen, {total[('eingefroren', 'testfunktionen')]} Testfunktionen.\n")
    if junit is None:
        print(md_table(["Datei", "Zeilen", "Testfunktionen", "monkeypatch", ".execute("],
                       [[r["datei"], r["zeilen"], r["testfunktionen"], r["monkeypatch"], r["sql"]]
                        for r in sorted(rows, key=lambda r: -r["zeilen"])[:25]]))
        return
    cases = ElementTree.parse(junit).getroot().iter("testcase")
    per_file, slowest, count, seconds, skipped = Counter(), [], Counter(), 0.0, 0
    for case in cases:
        name = case.get("classname", "").split(".")[-1] + ".py"
        duration = float(case.get("time") or 0)
        per_file[name] += duration
        count[name] += 1
        seconds += duration
        skipped += case.find("skipped") is not None
        slowest.append((duration, f"{name}::{case.get('name')}"))
    by_name = {r["datei"]: r for r in rows}
    print(f"Lauf: {sum(count.values())} Testfälle ({skipped} übersprungen), Summe der Einzelzeiten {seconds:.0f} s.\n")
    listed = [[name, count[name], f"{duration:.1f}", f"{100 * duration / seconds:.1f} %",
               f"{1000 * duration / count[name]:.0f}", "ja" if by_name.get(name, {}).get("eingefroren") else ""]
              for name, duration in per_file.most_common(25)]
    print(md_table(["Datei", "Testfälle", "Sekunden", "Anteil", "ms je Fall", "eingefroren"], listed))
    frozen_seconds = sum(d for n, d in per_file.items() if by_name.get(n, {}).get("eingefroren"))
    print(f"\nEingefrorene Bausteine: {frozen_seconds:.0f} s ({100 * frozen_seconds / seconds:.1f} %) in "
          f"{sum(count[n] for n in per_file if by_name.get(n, {}).get('eingefroren'))} Testfällen. "
          f"Die zehn langsamsten Dateien: {100 * sum(d for _, d in per_file.most_common(10)) / seconds:.0f} % der Zeit.\n")
    print(md_table(["Testfall", "Sekunden"], [[name[:150], f"{duration:.1f}"] for duration, name
                                               in sorted(slowest, reverse=True)[:20]]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=("code", "tests"))
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    parser.add_argument("--junit")
    args = parser.parse_args()
    if args.what == "code":
        code(Path(args.root).resolve())
    else:
        tests(Path(args.root).resolve(), Path(args.junit) if args.junit else None)


if __name__ == "__main__":
    main()

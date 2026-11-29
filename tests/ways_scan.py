"""Finds, in the package's source, every call through which content could leave a workspace: files written,
processes started, network modules imported, HTTP responses made. Used by ``test_ways_out.py``."""

import ast
from collections import Counter
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "open_intelligence"
WRITE_METHODS = {"write_text", "write_bytes", "mkdir", "rename", "symlink_to", "hardlink_to", "touch"}
WRITE_FUNCTIONS = {("os", name) for name in ("replace", "rename", "link", "symlink", "open", "makedirs", "mkdir")} | {
    ("shutil", name) for name in ("copy", "copy2", "copyfile", "copytree", "move")} | {
    ("tempfile", name) for name in ("mkdtemp", "mkstemp", "NamedTemporaryFile", "TemporaryDirectory", "TemporaryFile")}
PROCESS = {("subprocess", name) for name in ("run", "Popen", "check_output", "check_call", "call")} | {
    ("os", name) for name in ("system", "popen", "execv", "execve", "execvp", "posix_spawn", "fork")}
RESPONSES = {"Response", "HTMLResponse", "PlainTextResponse", "JSONResponse", "FileResponse", "StreamingResponse",
             "RedirectResponse", "TemplateResponse"}
NETWORK_MODULES = ("socket", "ssl", "urllib.request", "http.client", "http.server", "webbrowser", "truststore",
                   "httpx", "requests", "aiohttp", "smtplib", "ftplib", "telnetlib", "xmlrpc", "asyncio")


def _mode(call: ast.Call, position: int) -> str:
    if len(call.args) > position and isinstance(call.args[position], ast.Constant):
        return str(call.args[position].value)
    return next((str(k.value.value) for k in call.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)), "r")


def scan(package: Path = PACKAGE) -> dict[str, dict[str, int]]:
    """module (path relative to the package) -> {"write" | "process" | "network" | "response": number of calls}."""
    found = {}
    for path in sorted(package.rglob("*.py")):
        counts = Counter()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                hits = sum(1 for name in names if any(
                    name == module or name.startswith(module + ".") for module in NETWORK_MODULES))
                if hits:
                    counts["network"] += hits
            elif isinstance(node, ast.Call):
                function = node.func
                if isinstance(function, ast.Attribute):
                    base = function.value.id if isinstance(function.value, ast.Name) else None
                    if (base, function.attr) in PROCESS:
                        counts["process"] += 1
                    elif (base, function.attr) in WRITE_FUNCTIONS or (function.attr in WRITE_METHODS and base != "os"):
                        counts["write"] += 1
                    elif function.attr == "open" and base not in ("os", "webbrowser") and any(
                            c in _mode(node, 0) for c in "wax+"):
                        counts["write"] += 1
                    elif function.attr == "ZipFile" and any(c in _mode(node, 1) for c in "wax"):
                        counts["write"] += 1
                    elif function.attr in RESPONSES:
                        counts["response"] += 1
                elif isinstance(function, ast.Name):
                    if function.id == "open" and any(c in _mode(node, 1) for c in "wax+"):
                        counts["write"] += 1
                    elif function.id in RESPONSES:
                        counts["response"] += 1
        if counts:
            found[str(path.relative_to(package))] = dict(sorted(counts.items()))
    return found


def data_imports(package: Path = PACKAGE, forbidden=("knowledge", "cases", "comparison", "redaktion")) -> list[str]:
    """Every import in ``data/`` of a module above it, at module level or inside a function."""
    found = []
    for path in sorted((package / "data").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else (
                [f"{node.module}.{alias.name}" for alias in node.names] if isinstance(node, ast.ImportFrom) and node.module else [])
            found += [f"{path.name}:{node.lineno}: {name}" for name in names
                      if any(name.startswith(f"open_intelligence.{module}") for module in forbidden)]
    return found

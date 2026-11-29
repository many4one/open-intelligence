"""Finds, in the package's source, the calls through which content could leave a workspace: files written,
databases opened, processes started, network modules used, HTTP responses made, and code reached dynamically.
Used by ``test_ways_out.py``.

It resolves names through the imports and simple assignments of each module, so an alias
(``import subprocess as sp``, ``from os import replace as move``, ``run = subprocess.run``) and a function
passed on without being called (``pool.submit(subprocess.run, …)``) are seen.

**It is a static scan and no proof.** It does not see: what a library does on its own (SQLite's journal, a
document converter's temporary files, a browser's profile); a name built at run time (``getattr(os, name)``),
which is why dynamic imports and ``eval`` are counted as their own category and have to be looked at; a write
through an object whose method has another name than the usual ones; code outside the package."""

import ast
from collections import Counter
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "open_intelligence"

WRITE = {f"os.{n}" for n in ("replace", "rename", "renames", "link", "symlink", "open", "makedirs", "mkdir", "write",
                             "pwrite", "writev", "sendfile", "copy_file_range", "truncate", "ftruncate", "mkfifo",
                             "mknod")} | {
    f"shutil.{n}" for n in ("copy", "copy2", "copyfile", "copyfileobj", "copytree", "move", "make_archive",
                            "unpack_archive")} | {
    f"tempfile.{n}" for n in ("mkdtemp", "mkstemp", "NamedTemporaryFile", "TemporaryDirectory", "TemporaryFile",
                              "SpooledTemporaryFile")}
OPEN_FOR_WRITING = {"open": 1, "io.open": 1, "os.fdopen": 1, "codecs.open": 1, "gzip.open": 1, "bz2.open": 1,
                    "lzma.open": 1, "tarfile.open": 1, "zipfile.ZipFile": 1}       # name -> position of the mode
WRITE_METHODS = {"write_text", "write_bytes", "mkdir", "rename", "symlink_to", "hardlink_to", "touch"}
DATABASE = {"sqlite3.connect", "dbm.open", "shelve.open"}
PROCESS = {f"subprocess.{n}" for n in ("run", "Popen", "check_output", "check_call", "call", "getoutput",
                                       "getstatusoutput")} | {
    f"os.{n}" for n in ("system", "popen", "execv", "execve", "execvp", "execvpe", "execl", "execle", "execlp",
                        "posix_spawn", "posix_spawnp", "spawnv", "spawnve", "spawnl", "spawnlp", "spawnvp", "fork",
                        "forkpty", "startfile")} | {
    "pty.spawn", "asyncio.create_subprocess_exec", "asyncio.create_subprocess_shell",
    "concurrent.futures.ProcessPoolExecutor", "multiprocessing.Process", "multiprocessing.Pool"}
NETWORK = ("socket", "ssl", "urllib.request", "http.client", "http.server", "socketserver", "webbrowser", "truststore",
           "httpx", "requests", "urllib3", "aiohttp", "websockets", "smtplib", "ftplib", "imaplib", "poplib",
           "telnetlib", "xmlrpc", "paramiko", "grpc", "uvicorn")
RESPONSES = {"Response", "HTMLResponse", "PlainTextResponse", "JSONResponse", "FileResponse", "StreamingResponse",
             "RedirectResponse", "TemplateResponse"}
DYNAMIC = {"importlib.import_module", "importlib.util.spec_from_file_location", "__import__", "eval", "exec",
           "ctypes.CDLL", "ctypes.cdll", "runpy.run_path", "runpy.run_module"}


def _in(name: str, modules) -> bool:
    return any(name == module or name.startswith(module + ".") for module in modules)


def _constant(call: ast.Call, position: int, keyword: str = "mode", default: str = "r") -> str:
    if len(call.args) > position and isinstance(call.args[position], ast.Constant):
        return str(call.args[position].value)
    return next((str(k.value.value) for k in call.keywords if k.arg == keyword and isinstance(k.value, ast.Constant)),
                default if len(call.args) <= position and not any(k.arg == keyword for k in call.keywords) else "?")


class _Module:
    def __init__(self, tree: ast.AST):
        self.names: dict[str, str] = {}      # local name -> what it stands for ("subprocess.run", "os", …)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.names[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                for alias in node.names:
                    self.names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        for _ in range(3):                   # run = subprocess.run; launch = run
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    stands_for = self.resolve(node.value)
                    if stands_for and stands_for != node.targets[0].id and (
                            stands_for.split(".")[0] in {n.split(".")[0] for n in WRITE | PROCESS | DATABASE | DYNAMIC}
                            or _in(stands_for, NETWORK) or stands_for in OPEN_FOR_WRITING):
                        self.names.setdefault(node.targets[0].id, stands_for)

    def resolve(self, node) -> str | None:
        """The qualified name an expression stands for, as far as imports and simple assignments say."""
        if isinstance(node, ast.Name):
            return self.names.get(node.id, node.id if node.id in ("open", "eval", "exec", "__import__") else None)
        if isinstance(node, ast.Attribute):
            base = self.resolve(node.value)
            return f"{base}.{node.attr}" if base else None
        return None


def scan(package: Path = PACKAGE) -> dict[str, dict[str, int]]:
    """module (path relative to the package) -> {category: number of places}. Categories: write, database,
    process, network, response, dynamic."""
    found = {}
    for path in sorted(package.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module, counts, called = _Module(tree), Counter(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import | ast.ImportFrom):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [
                    f"{node.module}.{alias.name}" for alias in node.names] if node.module else []
                counts["network"] += len({name for name in names if _in(name, NETWORK)} and [1])
                counts["dynamic"] += 1 if any(_in(name, ("ctypes", "cffi")) for name in names) else 0
            if not isinstance(node, ast.Call):
                continue
            called.add(id(node.func))
            name = module.resolve(node.func)
            attribute = node.func.attr if isinstance(node.func, ast.Attribute) else None
            if name in PROCESS:
                counts["process"] += 1
            elif name in DATABASE:
                counts["database"] += 1
            elif name in DYNAMIC:
                counts["dynamic"] += 1
            elif name in OPEN_FOR_WRITING:
                if any(c in _constant(node, OPEN_FOR_WRITING[name]) for c in "wax+?"):
                    counts["write"] += 1
            elif name in WRITE:
                counts["write"] += 1
            elif (name and name.split(".")[-1] in RESPONSES and (name.startswith("starlette") or "." not in name)) \
                    or attribute == "TemplateResponse" or (name is None and isinstance(node.func, ast.Name)
                                                           and node.func.id in RESPONSES):
                counts["response"] += 1
            elif name is None and attribute in WRITE_METHODS:
                counts["write"] += 1
            elif name is None and attribute == "open" and any(c in _constant(node, 0) for c in "wax+"):
                counts["write"] += 1                              # path.open("w"); a non-literal first argument is
                #                                                   an archive member or a request, not a mode
            elif name is None and attribute == "replace" and len(node.args) == 1 and not node.keywords:
                counts["write"] += 1                              # Path.replace(target); str.replace takes two
        for node in ast.walk(tree):     # a sensitive function passed on without being called here
            if isinstance(node, ast.Name | ast.Attribute) and id(node) not in called \
                    and isinstance(getattr(node, "ctx", None), ast.Load):
                name = module.resolve(node)
                if name in PROCESS:
                    counts["process"] += 1
                elif name in WRITE or name in DATABASE:
                    counts["write" if name in WRITE else "database"] += 1
                elif name in DYNAMIC:
                    counts["dynamic"] += 1
        counts = {category: number for category, number in sorted(counts.items()) if number}
        if counts:
            found[str(path.relative_to(package))] = counts
    return found


def data_imports(package: Path = PACKAGE, forbidden=("knowledge", "cases", "comparison", "redaktion")) -> list[str]:
    """Every import in ``data/`` of a module above it, at module level or inside a function, also through
    ``importlib.import_module`` with a literal name."""
    found = []
    for path in sorted((package / "data").rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else (
                [f"{node.module}.{alias.name}" for alias in node.names] if isinstance(node, ast.ImportFrom) and node.module else [])
            if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str) and getattr(node.func, "attr", getattr(node.func, "id", "")) in (
                        "import_module", "__import__"):
                names = [node.args[0].value]
            found += [f"{path.name}:{node.lineno}: {name}" for name in names
                      if any(name.startswith(f"open_intelligence.{module}") for module in forbidden)]
    return found

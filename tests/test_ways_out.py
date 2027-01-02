"""K1, ADR-079 (acceptance criterion 2.10.7): the list of ways out is complete against the code.

A scan of the package's source finds every module that writes files, opens a database, starts processes,
imports a network module, makes an HTTP response or reaches code dynamically. The scan is static: what it
cannot see is said in ``ways_scan.py`` and in appendix D of the audit report; this test does not claim more. Each such module is either named by a way in ``protection.WAYS`` or listed
below as a place that stays inside the store (with the reason). The number of such calls per module is
recorded: a new caller in a module that is already known changes the number and fails the test, until someone
has looked at it and entered it."""

import pytest

from open_intelligence.data import protection
from ways_scan import data_imports, scan

# module -> why its calls let nothing out of a workspace
INSIDE = {
    "acquisition/deletion.py": "the deletion journal, inside the store",
    "cases/report.py": "Chrome prints a case page to PDF; its profile, cache, crash data and temporary files lie in "
                       "the staging of the store, reached by a short link (examined: appendix D). The socket is bound "
                       "and never used: the port the page's requests are pointed at",
    "cases/store.py": "the case database's directory, inside the store",
    "data/claim_index.py": "the claim index, inside the store",
    "data/original_store.py": "the original store itself",
    "data/protection.py": "the proof of a model run (core: digests and commitments; texts beside it) and the mark of "
                          "its use, in the workspace's directory",
    "knowledge/erasure.py": "erasures of the proofs of model runs (intermediate files, texts, cores in place, marks), "
                            "in the workspace's directory",
    "data/output.py": "the writer: the one place that moves content out, only with a permit",
    "data/releases.py": "research releases, inside the store",
    "data/scope.py": "workspace directories, manifests and locks, and the deletion identifier, inside the store",
    "data/sqlite_schema.py": "opens a store's database read-only (K2: the one way to do that outside a store)",
    "documents/docling_child.py": "the child of Docling (K3a, F6) writes its result on its own standard output to "
                                  "its parent (documents/docling_run.py), no file",
    "documents/index.py": "the document index, inside the store",
    "documents/source_text.py": "pdftotext reads a PDF from standard input and answers on standard output. The two "
                                "dynamic calls (K3a): the macOS system library at its fixed path "
                                "(/usr/lib/libproc.dylib), used only to ask locally how much memory the child holds "
                                "(proc_pid_rusage); no content of a document is passed on",
    "graph/store.py": "the graph database, inside the store",
    "knowledge/filing.py": "the series and the topic a person chose for an article, and the names of added topics, beside the "
                           "store (ADR-082)",
    "knowledge/lesung_ablage.py": "the tray of research orders beside the store (ADR-083): orders and results of a "
                                  "reading, places and the session's words, no quote",
    "knowledge/store.py": "text versions and the knowledge database, inside the store",
    "knowledge/texts.py": "asks pdftotext for its version",
    "redaktion/app.py": "pages for the operator's own browser (no-store); the display of an original is noted "
                        "in appendix D as a responsibility of the operator's browser",
    "redaktion/cli.py": "serves the Redaktion on the loopback address only (uvicorn), probes a local port and "
                        "opens the operator's browser at that address",
    "redaktion/editor.py": "shows a picture of an article, from the folder beside the store, to the operator's own browser",
    "redaktion/sources.py": "redirects after an upload",
    "reports/store.py": "report records in the workspace's own directory",
}
# module -> calls found. Change a number only after looking at the new call and entering it above or in WAYS.
INVENTORY = {
    "acquisition/deletion.py": {"write": 5},
    "acquisition/http.py": {"network": 3},
    "acquisition/originals_cli.py": {"write": 1},
    "ai/model.py": {"network": 2, "process": 2},
    "cases/coverage.py": {"write": 1},
    "cases/package.py": {"write": 18},
    "cases/report.py": {"network": 1, "process": 1, "write": 2},
    "cases/store.py": {"database": 1, "write": 1},
    "comparison/pages.py": {"write": 18},
    "data/claim_index.py": {"database": 2, "write": 1},
    "data/original_store.py": {"database": 1, "write": 7},
    "data/protection.py": {"write": 12},
    "knowledge/erasure.py": {"write": 13},
    "data/output.py": {"write": 37},
    "data/releases.py": {"write": 4},
    "data/scope.py": {"write": 18},
    "data/sqlite_schema.py": {"database": 1},
    "documents/docling_child.py": {"write": 1},
    "documents/index.py": {"database": 1, "write": 1},
    "documents/source_text.py": {"dynamic": 2, "process": 1},
    "graph/cli.py": {"write": 2},
    "graph/store.py": {"database": 1, "write": 1},
    "knowledge/articles.py": {"write": 1},
    "knowledge/lesung_ablage.py": {"write": 6},
    "knowledge/collections.py": {"write": 4},
    "knowledge/bookexport.py": {"write": 5},
    "knowledge/export.py": {"write": 5},
    "knowledge/filing.py": {"write": 1},
    "knowledge/flowexport.py": {"write": 4},
    "knowledge/store.py": {"database": 2, "write": 6},
    "knowledge/texts.py": {"process": 1},
    "redaktion/app.py": {"response": 12},
    "redaktion/cli.py": {"network": 3},
    "redaktion/editor.py": {"response": 1},
    "redaktion/sources.py": {"response": 2},
    "redaktion/writing.py": {"response": 3},
    "reports/store.py": {"write": 2},
    "tls.py": {"network": 3},
}


def test_every_call_that_could_let_content_out_is_known():
    found = scan()
    new = {m: c for m, c in found.items() if INVENTORY.get(m) != c}
    gone = sorted(set(INVENTORY) - set(found))
    assert not new and not gone, (
        f"calls that write files, start processes, use the network or answer HTTP changed: {new or ''} "
        f"{('no longer there: ' + str(gone)) if gone else ''}. Look at each, enter the module in protection.WAYS "
        "or in INSIDE, then record the new numbers in INVENTORY.")


def test_every_such_module_belongs_to_a_way_or_stays_inside_the_store():
    in_ways = {module for way in protection.WAYS for module in way.modules}
    assert not in_ways & set(INSIDE), "a module is either a way out or inside, not both"
    assert set(INVENTORY) == in_ways | set(INSIDE), (
        f"unclassified: {sorted(set(INVENTORY) - in_ways - set(INSIDE))}; "
        f"classified but without such calls: {sorted((in_ways | set(INSIDE)) - set(INVENTORY))}")
    assert all(reason.strip() for reason in INSIDE.values())


def test_every_decided_file_way_goes_through_the_writer():
    """A module of a way that is decided here puts content out through ``data/output`` (staging and release, or
    a decided response), and no file way is left open or on the earlier interface."""
    import ast
    from pathlib import Path
    import open_intelligence
    package = Path(open_intelligence.__file__).parent
    for way in protection.WAYS:
        if way.number in (13, 14, 15):
            continue                      # model requests: through the guard of the adapter (below)
        assert way.state in (protection.DECIDED, protection.OWN_CHECK, protection.EXEMPT), way
        if way.state != protection.DECIDED or way.number == 10:   # 10: decided in the modules of way 9 (its note)
            continue
        for module in way.modules:
            tree = ast.parse((package / module).read_text(encoding="utf-8"))
            imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                        and node.module == "open_intelligence.data" for alias in node.names}
            assert "output" in imported, f"way {way.number}: {module} does not use data/output"
    # model requests: the adapter sends through the guard only, and the earlier interface has no caller left
    model = (package / "ai/model.py").read_text(encoding="utf-8")
    assert "post=_no_guard" in model and "urllib.request" not in model
    for module in package.rglob("*.py"):
        text = module.read_text(encoding="utf-8")
        assert "authorize(" not in text.replace("authorize(d", ""), f"{module}: the earlier interface is used"
        assert "GuardedModel" not in text and "Way." not in text.replace("WayOut.", ""), module
    # the earlier interfaces are gone: one decision, no second one beside it
    from open_intelligence.ai import model as model_module
    from open_intelligence.data import protection as decision
    assert not hasattr(decision, "authorize") and not hasattr(decision, "Way")
    assert not hasattr(model_module, "GuardedModel")
    writing = (package / "redaktion/writing.py").read_text(encoding="utf-8")
    assert "preview_response(" in writing and "markdown_response(" in writing
    assert "preview_html(" not in writing and "export_markdown(" not in writing


def test_the_list_of_ways_is_whole_and_says_how_each_is_decided():
    numbers = [way.number for way in protection.WAYS]
    assert numbers == list(range(1, len(numbers) + 1)) and len(numbers) >= 18
    states = {protection.DECIDED, protection.EARLIER, protection.OWN_CHECK, protection.OPEN, protection.EXEMPT}
    for way in protection.WAYS:
        assert way.state in states and way.name
        if way.state in (protection.EXEMPT, protection.OWN_CHECK) or not way.modules:
            assert way.note, f"way {way.number} needs its reason"


def test_data_imports_nothing_from_the_modules_above_it():
    """Neither at module level nor inside a function (ADR-079: no cycle between data/ and knowledge/)."""
    assert data_imports() == []


def _scan_of(tmp_path, source: str) -> dict:
    (tmp_path / "m.py").write_text(source)
    return scan(tmp_path).get("m.py", {})


@pytest.mark.parametrize("source, expected", [
    # the plain forms
    ("from pathlib import Path\ndef f(p):\n    Path(p).write_text('x')\n    open(p, 'wb')\n    open(p)\n", {"write": 2}),
    ("import subprocess\nsubprocess.run(['x'])\n", {"process": 1}),
    ("import socket\nfrom urllib.request import urlopen\n", {"network": 2}),
    ("from starlette.responses import PlainTextResponse\ndef f():\n    return PlainTextResponse('x')\n", {"response": 1}),
    ("import sqlite3\nsqlite3.connect('x')\n", {"database": 1}),
    # aliases of modules and of functions
    ("import subprocess as sp\nsp.run(['x'])\n", {"process": 1}),
    ("from subprocess import run as start\nstart(['x'])\n", {"process": 1}),
    ("from os import replace as move\nmove('a', 'b')\n", {"write": 1}),
    ("import os as system\nsystem.replace('a', 'b')\nsystem.system('x')\n", {"process": 1, "write": 1}),
    ("import shutil as sh\nsh.copyfile('a', 'b')\n", {"write": 1}),
    ("import sqlite3 as db\ndb.connect('x')\n", {"database": 1}),
    ("import urllib.request as web\n", {"network": 1}),
    ("import io\nio.open('x', 'w')\n", {"write": 1}),
    # a name assigned to a function, and that name assigned again
    ("import subprocess\nrun = subprocess.run\nstart = run\nstart(['x'])\n", {"process": 3}),
    ("import os\nmove = os.replace\nmove('a', 'b')\n", {"write": 2}),
    # a function handed on without being called here
    ("import subprocess\ndef f(pool):\n    pool.submit(subprocess.run, ['x'])\n", {"process": 1}),
    ("import os, functools\nmove = functools.partial(os.replace, 'a')\n", {"write": 1}),
    ("import shutil\nHANDLERS = {'copy': shutil.copy2}\n", {"write": 1}),
    # further operations
    ("import os\ndef f(fd):\n    os.write(fd, b'x')\n    os.sendfile(1, fd, 0, 9)\n", {"write": 2}),
    ("import tempfile\ntempfile.mkdtemp()\n", {"write": 1}),
    ("import os\nos.posix_spawn('x', [], {})\nos.fork()\n", {"process": 2}),
    ("import multiprocessing\nmultiprocessing.Process(target=print)\n", {"process": 1}),
    ("import tarfile, zipfile\ntarfile.open('x', 'w')\nzipfile.ZipFile('x', 'w')\nzipfile.ZipFile('x')\n", {"write": 2}),
    ("def f(p, mode):\n    open(p, mode)\n    p.open('a')\n    p.replace(q)\n", {"write": 3}),   # unknown mode counts
    ("import uvicorn\n", {"network": 1}),
    # code reached dynamically is its own category: it has to be looked at by a person
    ("import importlib\nimportlib.import_module('subprocess').run(['x'])\n", {"dynamic": 1}),
    ("eval('1')\nexec('x = 1')\n__import__('os')\n", {"dynamic": 3}),
    ("import ctypes\n", {"dynamic": 1}),
    ("import importlib.util\nspec = importlib.util.spec_from_file_location('m', 'x.py')\n", {"dynamic": 1}),
    # what is no such call
    ("def f(text, archive, opener):\n    text.replace('a', 'b')\n    archive.open(text)\n    opener.open(text, timeout=3)\n"
     "    open(text).read()\n    return text.rename\n", {}),
])
def test_the_scan_sees_aliases_indirect_use_and_further_operations(tmp_path, source, expected):
    assert _scan_of(tmp_path, source) == expected


def test_what_the_scan_does_not_see_is_known():
    """Not a claim of completeness: these reach the file system or the network and the scan finds nothing.
    A name built at run time, an object's own method, a library's own behaviour."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as work:
        for source in ("import os\ndef f(name):\n    getattr(os, name)('a', 'b')\n",
                       "def f(handle):\n    handle.write(b'x')\n",
                       "def f(connection):\n    connection.execute('VACUUM INTO ?', ('copy.db',))\n",
                       "def f(converter, source):\n    return converter.convert(source)\n"):
            assert _scan_of(Path(work), source) == {}


def test_the_scan_finds_imports_of_higher_modules_in_data_also_inside_functions(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "x.py").write_text(
        "import importlib\ndef f():\n    from open_intelligence.knowledge.store import KnowledgeStore\n"
        "    import open_intelligence.cases.store\n    return importlib.import_module('open_intelligence.redaktion.app')\n")
    assert data_imports(tmp_path) == ["x.py:3: open_intelligence.knowledge.store.KnowledgeStore",
                                      "x.py:4: open_intelligence.cases.store",
                                      "x.py:5: open_intelligence.redaktion.app"]



def test_no_way_is_open_or_decided_through_the_earlier_interface():
    assert [way.number for way in protection.WAYS if way.state in (protection.OPEN, protection.EARLIER)] == []


def test_only_frozen_modules_use_the_temporary_directory_of_the_system():
    """K1, work package 7 (R12): content is prepared in a staging inside the store, never in the system's
    temporary directory. The PDF print used it for Chrome's profile until K1. The two modules left are frozen
    (gold standard and its Git exchange, way 18)."""
    import ast
    from pathlib import Path
    import open_intelligence
    package = Path(open_intelligence.__file__).parent
    using = set()
    for module in package.rglob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            if any(name == "tempfile" or name.startswith("tempfile.") for name in names):
                using.add(module.relative_to(package).as_posix())
    assert using == set(), using   # the frozen gold review, which did, was removed

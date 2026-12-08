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
    "ai/cli.py": "analysis records in the workspace's own directory (a .tmp file, then os.replace)",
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
    "knowledge/store.py": "text versions and the knowledge database, inside the store",
    "knowledge/texts.py": "asks pdftotext for its version",
    "redaktion/app.py": "pages for the operator's own browser (no-store); the display of an original is noted "
                        "in appendix D as a responsibility of the operator's browser",
    "redaktion/cli.py": "serves the Redaktion on the loopback address only (uvicorn), probes a local port and "
                        "opens the operator's browser at that address",
    "redaktion/sources.py": "redirects after an upload",
    "reports/store.py": "report records in the workspace's own directory",
}
# module -> calls found. Change a number only after looking at the new call and entering it above or in WAYS.
INVENTORY = {
    "acquisition/deletion.py": {"write": 5},
    "acquisition/http.py": {"network": 3},
    "acquisition/originals_cli.py": {"write": 1},
    "ai/cli.py": {"write": 3},
    "ai/model.py": {"network": 2, "process": 2},
    "cases/coverage.py": {"write": 1},
    "cases/package.py": {"write": 18},
    "cases/report.py": {"network": 1, "process": 1, "write": 2},
    "cases/store.py": {"database": 1, "write": 1},
    "comparison/pages.py": {"write": 11},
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
    "evaluation/__main__.py": {"write": 1},
    "evaluation/comparable.py": {"database": 1},
    "graph/cli.py": {"write": 2},
    "graph/store.py": {"database": 1, "write": 1},
    "knowledge/articles.py": {"write": 1},
    "knowledge/collections.py": {"write": 4},
    "knowledge/export.py": {"write": 5},
    "knowledge/store.py": {"database": 2, "write": 6},
    "knowledge/texts.py": {"process": 1},
    "redaktion/app.py": {"response": 12},
    "redaktion/cli.py": {"network": 3},
    "redaktion/sources.py": {"response": 2},
    "redaktion/writing.py": {"response": 3},
    "reports/cli.py": {"write": 4},
    "reports/store.py": {"write": 2},
    "review/__main__.py": {"process": 1},
    "review/gitsync.py": {"process": 2, "write": 4},
    "review/gold.py": {"dynamic": 1, "process": 1, "write": 10},
    "review/ratings.py": {"write": 5},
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


def test_the_evaluation_result_holds_no_wording_and_no_identifier_of_a_chunk(tmp_path):
    """Way 19 (frozen): what ``evaluation … --out`` writes comes from ``comparable.snapshot`` and
    ``comparable.coverage`` of an index file named by path. It is counts, the scope, provider names and digests
    over everything; no text, no chunk id, no SHA-256 of an original."""
    import json

    from open_intelligence.cli_common import context
    from open_intelligence.documents import service
    from open_intelligence.documents.chunking import ChunkConfig
    from open_intelligence.documents.extract import ExtractionConfig
    from open_intelligence.evaluation import comparable
    from protection_fixtures import AUTHORITY, make_store, original
    root = make_store(tmp_path)
    marker = "Vertrauliche Angabe 4711 zum Verfahren"
    made = original(root, "streng", f"<html><body><h1>Gutachten</h1><p>{marker}.</p></body></html>".encode(), name="g.html")
    ctx = context(root, "streng")
    assert service.process(ctx, made.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                           chunking=ChunkConfig()).status == "indexed"
    index = service.own_index(ctx)
    chunk_ids = [c["chunk_id"] for c in index.chunks(made.sha256)]
    written = json.dumps([comparable.snapshot(index.path), comparable.coverage(index.path)], ensure_ascii=False)
    assert chunk_ids and marker in " ".join(c["text"] for c in index.chunks(made.sha256))
    assert marker not in written and "Gutachten" not in written and made.sha256 not in written
    assert not any(chunk_id in written for chunk_id in chunk_ids) and made.retrieval_id not in written
    assert json.loads(written)[0]["scope"].startswith("private:")       # it does say whose index it was


def _two_indexes(tmp_path):
    from open_intelligence.cli_common import context
    from open_intelligence.documents import service
    from open_intelligence.documents.chunking import ChunkConfig
    from open_intelligence.documents.extract import ExtractionConfig
    from protection_fixtures import AUTHORITY, make_store, original
    root = make_store(tmp_path)
    page = b"<html><body><h1>Bericht</h1><p>Vertrauliche Angabe 4711 zum Verfahren.</p></body></html>"
    found = {}
    for workspace in (None, "streng"):
        made = original(root, workspace, page, name="g.html")
        ctx = context(root, workspace)
        assert service.process(ctx, made.retrieval_id, authority=AUTHORITY, extraction=ExtractionConfig(),
                               chunking=ChunkConfig()).status == "indexed"
        found[workspace or "public"] = service.own_index(ctx).path
    return found["public"], found["streng"]


def _evaluation_inputs(tmp_path):
    import json

    from open_intelligence.evaluation import comparable
    questions = tmp_path / "questions.json"
    questions.write_text(json.dumps({"questions": [{"id": "q1", "question": "Vergaben"}]}))
    gold = tmp_path / "gold"
    gold.mkdir()
    (gold / "candidates.jsonl").write_text("{}\n")
    (gold / "MANIFEST.sha256").write_text(f"{comparable.file_sha256(gold / 'candidates.jsonl')}  candidates.jsonl\n")
    return ["--baseline-role", "snapshot", "--questions", str(questions), "--gold", str(gold), "--limit", "50",
            "--mode", "semantic", "--dimensions", "4"]


def test_the_evaluation_takes_indexes_of_the_public_area_only(tmp_path, capsys):
    """Way 19 has no protection decision, so it is limited to public corpora: every command that reads an index
    refuses a workspace's, whichever of the two indexes it is, and writes nothing."""
    from open_intelligence.evaluation import __main__ as cli, comparable
    public, private = _two_indexes(tmp_path)
    inputs, out = _evaluation_inputs(tmp_path), tmp_path / "ergebnis.json"
    for command in (["snapshot", str(private)], ["coverage", str(private)],
                    ["record-baseline", "--baseline", str(private), "--candidate", str(public), *inputs, "--commit", "abc", "--out", str(out)],
                    ["record-baseline", "--baseline", str(public), "--candidate", str(private), *inputs, "--commit", "abc", "--out", str(out)],
                    ["verify-comparable", "--baseline", str(public), "--candidate", str(private), *inputs, "--commit", "abc",
                     "--expect", str(tmp_path / "questions.json"), "--out", str(out)]):
        assert cli.main(command) == 2, command
        printed = capsys.readouterr()
        assert "not public" in printed.err and "4711" not in printed.out + printed.err and not out.exists()
        assert "private:" not in printed.out                       # nothing about the private index was reported
    with pytest.raises(comparable.ComparabilityError, match="not public"):
        comparable.record(public, private, baseline_role="snapshot", questions=tmp_path / "questions.json",
                          gold=tmp_path / "gold", limit=50, modes=["semantic"], commit="abc", dimensions=4)
    assert cli.main(["snapshot", str(public)]) == 0 and '"scope": "public"' in capsys.readouterr().out
    assert cli.main(["public-scope", str(private)]) == 1          # the check itself still answers for any index


def test_the_evaluation_writes_only_checked_parameters_into_a_new_file(tmp_path, capsys):
    from open_intelligence.evaluation import __main__ as cli
    public, _ = _two_indexes(tmp_path)
    inputs, out = _evaluation_inputs(tmp_path), tmp_path / "ergebnis.json"
    run = ["record-baseline", "--baseline", str(public), "--candidate", str(public), *inputs]
    for commit in ("Vertrauliche Angabe 4711", "abc; rm -rf", "g" * 8, "a" * 41):
        assert cli.main([*run, "--commit", commit, "--out", str(out)]) == 2 and not out.exists(), commit
        assert "hexadecimal" in capsys.readouterr().err
    assert cli.main([*run[:-4], "--mode", "Vertrauliche Angabe", "--dimensions", "4", "--commit", "abc", "--out", str(out)]) == 2
    assert "retrieval mode" in capsys.readouterr().err and not out.exists()
    cli.main([*run, "--commit", "abc", "--out", str(out)])
    first = out.read_text()
    assert first and "4711" not in first
    assert cli.main([*run, "--commit", "abc", "--out", str(out)]) == 2          # an existing file is not overwritten
    assert "File exists" in capsys.readouterr().err and out.read_text() == first
    (tmp_path / "ziel.json").write_text("bleibt")
    (tmp_path / "link.json").symlink_to(tmp_path / "ziel.json")
    assert cli.main([*run, "--commit", "abc", "--out", str(tmp_path / "link.json")]) == 2
    assert (tmp_path / "ziel.json").read_text() == "bleibt"


SECRET = "Vertrauliche Angabe 4711 zum Verfahren"


def _expect_with(tmp_path, public, inputs, capsys, **changes):
    """A recorded report for the public index, then changed as a manipulated ``--expect`` file would be."""
    import json

    from open_intelligence.evaluation import __main__ as cli
    recorded = tmp_path / f"recorded-{len(list(tmp_path.glob('recorded-*')))}.json"
    assert cli.main(["record-baseline", "--baseline", str(public), "--candidate", str(public), *inputs, "--commit",
                     "abc", "--out", str(recorded)]) in (0, 1)
    capsys.readouterr()
    data = json.loads(recorded.read_text())
    data.update(changes)
    recorded.write_text(json.dumps(data, ensure_ascii=False))
    return recorded


@pytest.mark.parametrize("field", ["format", "baseline", "shared_inputs", "retrieval", "retrieval digest",
                                   "baseline_vectors", "implementation", "code_commit", "everything", "extra keys",
                                   "not an object"])
def test_wording_in_a_manipulated_expect_file_appears_nowhere(tmp_path, capsys, field):
    """``--expect`` is a file handed in. What the result repeats of it is only a value of the expected form:
    a text put where a digest, a format or a commit belongs is shown neither in the result file nor on the
    terminal, whatever the comparison says."""
    import json

    from open_intelligence.evaluation import __main__ as cli
    public, _ = _two_indexes(tmp_path)
    inputs = _evaluation_inputs(tmp_path)
    nested = {"text": SECRET, "more": [SECRET, {"deep": SECRET}]}
    changes = {
        "format": {"format": SECRET},
        "baseline": {"baseline": {"chunks_digest": SECRET, "documents_digest": nested, "captures_digest": [SECRET]}},
        "shared_inputs": {"shared_inputs": {"questions_sha256": SECRET, "gold_manifest_sha256": nested}},
        "retrieval": {"retrieval": SECRET},
        "retrieval digest": {"retrieval": {"digest": SECRET}},
        "baseline_vectors": {"baseline_vectors": {"model": SECRET, "model_digest": nested, "dimensions": SECRET,
                                                  "vectors_digest": SECRET, "note": SECRET}},
        "implementation": {"implementation": {"digest": SECRET}},
        "code_commit": {"code_commit": SECRET, "implementation": None},
        "everything": {"format": SECRET, "baseline": SECRET, "shared_inputs": SECRET, "retrieval": {"digest": nested},
                       "baseline_vectors": SECRET, "implementation": {"digest": nested}, "code_commit": nested},
        "extra keys": {SECRET: SECRET, "kind": SECRET, "checks": [SECRET]},
    }.get(field, {})
    expect = _expect_with(tmp_path, public, inputs, capsys, **changes)
    if field == "not an object":
        expect.write_text(json.dumps([SECRET, {"format": SECRET}]))
    out = tmp_path / "ergebnis.json"
    for role in ("snapshot", "embedded"):
        run = ["verify-comparable", "--baseline", str(public), "--candidate", str(public),
               *[role if previous == "--baseline-role" else value for previous, value in zip([""] + inputs, inputs)],
               "--commit", "abc", "--expect", str(expect), "--out", str(out)]
        code = cli.main(run)
        printed = capsys.readouterr()
        written = out.read_text() if out.exists() else ""
        for place, text in (("stdout", printed.out), ("stderr", printed.err), ("the result file", written)):
            assert "4711" not in text and "Vertrauliche" not in text, f"{role}: wording of --expect in {place}"
        assert code in (1, 2)                                    # and a manipulated record never passes the gate
        out.unlink(missing_ok=True)


def test_an_untouched_expect_file_is_still_repeated_and_passes(tmp_path, capsys):
    """The other side: recorded values of the expected form are shown as before."""
    import json

    from open_intelligence.evaluation import __main__ as cli, comparable
    public, _ = _two_indexes(tmp_path)
    inputs = _evaluation_inputs(tmp_path)
    expect = _expect_with(tmp_path, public, inputs, capsys)
    recorded = json.loads(expect.read_text())
    report = comparable.verify(public, public, expect=recorded, baseline_role="snapshot",
                               questions=tmp_path / "questions.json", gold=tmp_path / "gold", limit=50,
                               modes=["semantic"], commit="abc", dimensions=4)
    by_check = {c["check"]: c for c in report["checks"]}
    assert by_check["recorded_baseline_chunks_digest"]["baseline"] == recorded["baseline"]["chunks_digest"]
    assert by_check["recorded_baseline_chunks_digest"]["equal"] and by_check["recorded_report_format"]["equal"]
    assert report["implementation_compared"]["recorded_commit"] == "abc"
    assert comparable.NOT_SHOWN not in json.dumps(report)


def test_names_in_an_index_or_a_rankings_file_that_are_no_identifiers_are_not_repeated(tmp_path, capsys):
    """The rest of what a result names comes from the index (providers, scope, embedding model) and, for
    ``compare-rankings``, from two files handed in (question ids, modes). An index or a file that holds
    something else there is refused, and what it holds is not printed."""
    import json
    import sqlite3

    from open_intelligence.evaluation import __main__ as cli
    public, _ = _two_indexes(tmp_path)
    manipulated = tmp_path / "manipuliert.sqlite3"
    manipulated.write_bytes(public.read_bytes())
    with sqlite3.connect(manipulated) as db:
        db.execute("UPDATE captures SET provider = ?", (SECRET,))
    for command in (["snapshot", str(manipulated)], ["coverage", str(manipulated)], ["public-scope", str(manipulated)]):
        assert cli.main(command) == 2
        printed = capsys.readouterr()
        assert "4711" not in printed.out + printed.err and "not of the expected form" in printed.err
    odd_name = tmp_path / f"{SECRET}.sqlite3"
    odd_name.write_bytes(public.read_bytes())
    inputs = _evaluation_inputs(tmp_path)
    cli.main(["record-baseline", "--baseline", str(odd_name), "--candidate", str(public), *inputs, "--commit", "abc"])
    assert "4711" not in capsys.readouterr().out                  # the file's own name is not repeated either
    ranking = {"rankings": {"q1": {"words": [{"chunk_id": "c1", "score": 1.0}]}}}
    for saved, recomputed in (({"rankings": {SECRET: ranking["rankings"]["q1"]}}, ranking),
                              ({"rankings": {"q1": {SECRET: []}}}, ranking),
                              ({"rankings": {"q1": SECRET}}, ranking), ({"rankings": SECRET}, ranking)):
        (tmp_path / "a.json").write_text(json.dumps(saved))
        (tmp_path / "b.json").write_text(json.dumps(recomputed))
        assert cli.main(["compare-rankings", str(tmp_path / "a.json"), str(tmp_path / "b.json")]) == 2
        printed = capsys.readouterr()
        assert "4711" not in printed.out + printed.err
    (tmp_path / "a.json").write_text("{kein JSON " + SECRET)
    assert cli.main(["compare-rankings", str(tmp_path / "a.json"), str(tmp_path / "b.json")]) == 2
    assert "4711" not in "".join(capsys.readouterr())
    (tmp_path / "a.json").write_text(json.dumps(ranking))
    (tmp_path / "b.json").write_text(json.dumps(ranking))
    assert cli.main(["compare-rankings", str(tmp_path / "a.json"), str(tmp_path / "b.json")]) in (0, 1)
    assert "q1/words" in capsys.readouterr().out                   # identifiers are still named


def test_free_text_in_an_embedding_profile_is_not_reported(tmp_path, capsys):
    """Fourth review of checkpoint 1: the description of the embedding profile is read from the index and may
    hold strings of up to 300 characters. A result reports its known fields in their forms, the prefixes as
    digests, and counts anything else; no text of the profile is copied."""
    import hashlib
    import json
    import sqlite3

    from open_intelligence.documents.index import EMBEDDING_SCHEMA
    from open_intelligence.evaluation import __main__ as cli
    public, _ = _two_indexes(tmp_path)
    profile = {"model": "m-1", "dimensions": 4, "revision": "r1", "max_tokens": 512, "query_prefix": SECRET,
               "document_prefix": "passage: ", "hinweis": SECRET, "files_digest": "ab" * 32}
    with sqlite3.connect(public) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'embedding_model'").fetchone():
            db.executescript(EMBEDDING_SCHEMA.replace("PRAGMA user_version = 2;", ""))
        db.execute("DELETE FROM embedding_model")
        db.execute("INSERT INTO embedding_model VALUES (1, 'm-1', ?, 4, ?, '2026-11-29T10:00:00+00:00')",
                   ("ab" * 32, json.dumps(profile)))
    cli.main(["coverage", str(public)])
    printed = capsys.readouterr()
    assert "4711" not in printed.out + printed.err and "Vertrauliche" not in printed.out + printed.err
    reported = json.loads(printed.out)["model_description"]
    assert reported == {"model": "m-1", "revision": "r1", "dimensions": 4, "max_tokens": 512,
                        "files_digest": "ab" * 32, "other_fields": 1,
                        "query_prefix_sha256": hashlib.sha256(SECRET.encode()).hexdigest(),
                        "document_prefix_sha256": hashlib.sha256(b"passage: ").hexdigest()}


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
    assert using == {"review/gold.py", "review/gitsync.py"}, using

"""K1, ADR-079 (acceptance criterion 2.10.7): the list of ways out is complete against the code.

A scan of the package's source finds every module that writes files, starts processes, imports a network
module or makes an HTTP response. Each such module is either named by a way in ``protection.WAYS`` or listed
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
    "cases/report.py": "Chrome prints a case page to PDF with a temporary profile: K1 moves the profile into the "
                       "staging of the store and examines Chrome (appendix D)",
    "cases/store.py": "the case database's directory, inside the store",
    "data/claim_index.py": "the claim index, inside the store",
    "data/original_store.py": "the original store itself",
    "data/output.py": "the writer: the one place that moves content out, only with a permit",
    "data/releases.py": "research releases, inside the store",
    "data/scope.py": "workspace directories, manifests and locks, inside the store",
    "documents/index.py": "the document index, inside the store",
    "documents/source_text.py": "pdftotext reads a PDF from standard input and answers on standard output",
    "graph/store.py": "the graph database, inside the store",
    "knowledge/store.py": "text versions and the knowledge database, inside the store",
    "knowledge/texts.py": "asks pdftotext for its version",
    "redaktion/app.py": "pages for the operator's own browser (no-store); the display of an original is noted "
                        "in appendix D as a responsibility of the operator's browser",
    "redaktion/cli.py": "probes a local port and opens the operator's browser at the local address",
    "redaktion/sources.py": "redirects after an upload",
    "reports/store.py": "report records in the workspace's own directory",
}
# module -> calls found. Change a number only after looking at the new call and entering it above or in WAYS.
INVENTORY = {
    "acquisition/deletion.py": {"write": 5}, "acquisition/http.py": {"network": 3},
    "acquisition/originals_cli.py": {"write": 2}, "ai/cli.py": {"write": 3}, "ai/model.py": {"network": 2},
    "cases/cli.py": {"write": 4}, "cases/package.py": {"write": 18}, "cases/report.py": {"process": 1, "write": 1},
    "cases/store.py": {"write": 1}, "comparison/pages.py": {"write": 9}, "data/claim_index.py": {"write": 1},
    "data/original_store.py": {"write": 6}, "data/output.py": {"write": 21}, "data/releases.py": {"write": 3},
    "data/scope.py": {"write": 6}, "documents/index.py": {"write": 1}, "documents/source_text.py": {"process": 1},
    "evaluation/__main__.py": {"write": 1}, "graph/cli.py": {"write": 3}, "graph/store.py": {"write": 1},
    "knowledge/cli.py": {"write": 1}, "knowledge/collections.py": {"write": 6}, "knowledge/export.py": {"write": 7},
    "knowledge/store.py": {"write": 4}, "knowledge/texts.py": {"process": 1}, "redaktion/app.py": {"response": 12},
    "redaktion/cli.py": {"network": 2}, "redaktion/sources.py": {"response": 2},
    "redaktion/writing.py": {"response": 3}, "reports/cli.py": {"write": 3}, "reports/store.py": {"write": 2},
    "review/__main__.py": {"process": 1}, "review/gitsync.py": {"process": 2, "write": 4},
    "review/gold.py": {"process": 1, "write": 10}, "review/ratings.py": {"write": 5}, "tls.py": {"network": 3},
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


def test_the_scan_sees_what_it_is_there_to_see(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "x.py").write_text(
        "def f():\n    from open_intelligence.knowledge.store import KnowledgeStore\n    return KnowledgeStore\n")
    (tmp_path / "neu.py").write_text(
        "import socket, subprocess\nfrom urllib.request import urlopen\nfrom pathlib import Path\n"
        "def f(p):\n    Path(p).write_text('x')\n    open(p, 'wb').write(b'x')\n    open(p).read()\n"
        "    subprocess.run(['x'])\n    return PlainTextResponse('x')\n")
    assert scan(tmp_path) == {"neu.py": {"network": 2, "process": 1, "response": 1, "write": 2}}
    assert data_imports(tmp_path) == ["x.py:2: open_intelligence.knowledge.store.KnowledgeStore"]


@pytest.mark.xfail(strict=True, reason="K1 is not finished: ways are still open or use the earlier interface. "
                                       "This mark goes when the last way is connected.")
def test_no_way_is_open_or_decided_through_the_earlier_interface():
    assert [way.number for way in protection.WAYS if way.state in (protection.OPEN, protection.EARLIER)] == []

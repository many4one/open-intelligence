"""K1 (audit II, B-01, B-06, B-07): the reproductions of ``scripts/audit/reproduce.py`` as regression tests.

Each test drives the command-line entry points as an operator does and demands the refusal. On the commit
before K1 every one of them fails, because the content goes out; that is what ``xfail(strict=True)`` records
while K1 is being built. A mark is removed in the commit that connects its way to the protection decision
(a test that passes while still marked fails the suite), and the finished K1 has no such mark left."""

import importlib.util
import json
import os
from pathlib import Path
import re

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases import cli as case_cli
from open_intelligence.comparison import cli as comparison_cli
from open_intelligence.data.scope import WorkspaceRegistry

_spec = importlib.util.spec_from_file_location("audit_reproduce",
                                               Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
rep = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rep)
os.environ.pop("OI_AUDIT_PLAIN", None)   # set by the script for its own runs; nothing here depends on it

not_connected = pytest.mark.xfail(strict=True, reason="K1: this way is not connected to the protection decision yet")
MARKER = "Vertrauliche Angabe 4711 zum Verfahren"


def a_case(root, workspace, tmp_path, *, upload=False):
    """A workspace with a statement and a bill, and a case that compares them."""
    ctx = cli_common.context(str(root), workspace)
    if upload:   # an internal upload without a public origin
        letter = import_original(ctx, rep.AUTH, content=rep.STATEMENT.encode(), name="vermerk.txt").retrieval
    else:
        letter = rep.put(ctx, rep.STATEMENT, "stellungnahme.txt", "lobbyregister")
    law = rep.put(ctx, rep.LAW, "drucksache.txt", "dip")
    order = rep.order_file(tmp_path, letter.sha256, law.sha256)
    assert rep.quiet(case_cli.main, ["import", "f", str(order), *rep.common(root, workspace)])[0] == 0
    return ctx, letter, law, order


def without_level(root, name="ohne-stufe", level=None):
    WorkspaceRegistry(root).create(name, actor=rep.ACTOR, purpose="Nachstellung")
    if level:   # a level this version does not know
        manifest = cli_common.context(str(root), name).directory / "workspace.json"
        manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "protection": level}))
    return name


WAYS = {
    "case package (3)": lambda root, ws, out, letter, order: (case_cli.main, [
        "package", "f", "--out", str(out), "--recipient", "Empfängerin", "--purpose", "Weitergabe", *rep.common(root, ws)]),
    "compare pages (4)": lambda root, ws, out, letter, order: (comparison_cli.main, [
        str(order), "--out", str(out), *rep.common(root, ws)]),
    "case compare (4)": lambda root, ws, out, letter, order: (case_cli.main, [
        "compare", "f", "--out", str(out), *rep.common(root, ws)]),
    "copy of an original (5)": lambda root, ws, out, letter, order: (acquisition_cli.main, [
        "originals", "export", letter.retrieval_id, "--output", str(out), *rep.common(root, ws)]),
    "coverage page (7)": lambda root, ws, out, letter, order: (case_cli.main, [
        "coverage", "f", "--out", str(out), *rep.common(root, ws)]),
    "order file (8)": lambda root, ws, out, letter, order: (case_cli.main, [
        "order", "f", "--output", str(out), *rep.common(root, ws)]),
}


# The file ways that are not connected to the decision yet: their refusal tests are expected to fail. A way is
# taken out of this set in the commit that connects it; with checkpoint 2 of K1 the set is empty.
NOT_CONNECTED: frozenset = frozenset()


def ways(names):
    return [pytest.param(way, marks=not_connected) if way in NOT_CONNECTED else way for way in sorted(names)]


@pytest.mark.parametrize("way", ways(WAYS))
@pytest.mark.parametrize("level", [None, "rein_lokal"], ids=["no level", "unknown level"])
def test_without_a_known_level_nothing_is_written(tmp_path, way, level):
    """Scenario ``wege-hinaus``: a workspace without a level, or with one this version does not know."""
    root = tmp_path / "store"
    workspace = without_level(root, level=level)
    _, letter, _, order = a_case(root, workspace, tmp_path)
    out = tmp_path / "aus"
    call, arguments = WAYS[way](root, workspace, out, letter, order)
    code, line = rep.quiet(call, arguments)
    assert not os.path.lexists(out), f"{way}: written although no level is set ({rep.files_of(out) or 'a file'})"
    assert code != 0 and "protection level" in line, f"{way}: exit {code}, {line}"


@pytest.mark.parametrize("way", sorted(WAYS))
def test_with_a_level_and_permitted_sources_every_way_still_works(tmp_path, way):
    """The other side of the same scenario: a system that refuses everything would not pass."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    _, letter, _, order = a_case(root, "offen", tmp_path)
    out = tmp_path / "aus"
    call, arguments = WAYS[way](root, "offen", out, letter, order)
    code, line = rep.quiet(call, arguments)
    assert code == 0, f"{way}: exit {code}, {line}"
    assert out.is_file() or rep.files_of(out), f"{way}: nothing was written"


# The ways that pass content on to third parties. The compare pages and the plain copy of an original are the
# operator's own working outputs (owner's decisions 1 and 2 in the review of checkpoint 2, ADR-079 section 11):
# they stay possible for an internal upload, and say what they are.
HANDED_ON = {
    "case package (3)": WAYS["case package (3)"],
    "copy of an original, to hand on (5)": lambda root, ws, out, letter, order: (acquisition_cli.main, [
        "originals", "export", letter.retrieval_id, "--output", str(out), "--for-third-parties", *rep.common(root, ws)]),
}


@pytest.mark.parametrize("way", sorted(HANDED_ON))
def test_an_internal_upload_without_a_public_origin_is_not_passed_on(tmp_path, way):
    """Scenario ``interner-upload``: the knowledge export refuses such a source; so does every other way to
    third parties."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("intern", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    _, memo, _, order = a_case(root, "intern", tmp_path, upload=True)
    out = tmp_path / "aus"
    call, arguments = HANDED_ON[way](root, "intern", out, memo, order)
    code, line = rep.quiet(call, arguments)
    holding = [f for f in rep.files_of(out) if rep.SHARED[:50] in re.sub(
        r"<[^>]+>", "", (out / f).read_text(errors="ignore")).replace("­", "")] if out.is_dir() else []
    assert not os.path.lexists(out), f"{way}: wording of the internal upload went out in {holding or 'a file'}"
    assert code != 0 and "internal upload" in line, f"{way}: exit {code}, {line}"


@pytest.mark.parametrize("way", ["compare pages (4)", "case compare (4)", "copy of an original (5)"])
def test_the_operators_own_working_outputs_stay_possible_for_an_internal_upload(tmp_path, way):
    """The local compare view and the personal working copy are internal working outputs: decided for the
    level and the blocks, not for passing on, and marked as what they are. Nothing turns a refused output to
    third parties into one of them: they are commands of their own."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("intern", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    _, memo, _, order = a_case(root, "intern", tmp_path, upload=True)
    out = tmp_path / "aus"
    call, arguments = WAYS[way](root, "intern", out, memo, order)
    code, line = rep.quiet(call, arguments)
    assert code == 0, f"{way}: exit {code}, {line}"
    if out.is_dir():
        assert "Interne Arbeitsansicht – nicht zur Weitergabe" in (out / "index.html").read_text()
        assert json.loads((out / "ergebnis.json").read_text())["output"].startswith("internal working output")
    else:
        assert "personal working copy, not for passing on" in line

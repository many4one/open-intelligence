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
from open_intelligence.ai import cli as ai_cli
from open_intelligence.cases import cli as case_cli
from open_intelligence.comparison import cli as comparison_cli
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore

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


class Sent(BaseException):
    """Raised by the recording model instead of sending: the request was complete and about to leave."""


@pytest.fixture
def recording_model(monkeypatch):
    seen = {}

    def factory(config):
        class Model:
            def __init__(self):
                self.config = config

            def complete(self, messages):
                seen["host"], seen["text"] = config.host, " ".join(m["content"] for m in messages)
                raise Sent
        return Model()
    monkeypatch.setattr(ai_cli, "MODEL_FACTORY", factory)
    for name, value in (("OI_MODEL_BASE_URL", "https://models.example.net/v1"), ("OI_MODEL", "m"),
                        ("OI_MODEL_API_KEY", "nachstellung")):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("OI_TRUSTED_MODEL_ENDPOINTS", raising=False)
    return seen


def analyse(root, workspace, retrieval_id, seen, *extra):
    """('sent', host) if a request with the document's wording was ready to leave, else ('refused', message)."""
    seen.clear()
    try:
        code, line = rep.quiet(ai_cli.main, [retrieval_id, "--max-chunks", "1", *extra, *rep.common(root, workspace)])
    except Sent:
        return "sent", seen["host"] if MARKER in seen["text"] else "(without the wording)"
    return "refused", f"exit {code}: {line}"


def expert_opinion(root, workspace, **options):
    text = f"Gutachten. {MARKER}. " + "Weiterer Text des Gutachtens. " * 30
    ctx = cli_common.context(str(root), workspace)
    return ctx, import_original(ctx, rep.AUTH, content=text.encode(), name="gutachten.txt", **options).retrieval


def test_a_permitted_external_analysis_still_reaches_the_model(tmp_path, recording_model):
    """Scenario ``gesperrt-extern``, part a, before the block: allowed, and it must stay so."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    _, made = expert_opinion(root, "offen", public_url="https://example.org/gutachten.txt", allow_external=True)
    assert analyse(root, "offen", made.retrieval_id, recording_model, "--allow-external") == ("sent", "models.example.net")


@not_connected
def test_a_blocked_original_is_not_sent_to_an_external_model(tmp_path, recording_model):
    """Scenario ``gesperrt-extern``, part a (B-06): the text version is blocked after the import."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    ctx, made = expert_opinion(root, "offen", public_url="https://example.org/gutachten.txt", allow_external=True)
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote=MARKER, actor=rep.ACTOR)
    knowledge.block("text_version", knowledge.text_versions_of(made.sha256)[0]["id"], reason="privacy", actor=rep.ACTOR)
    assert made.sha256 in ctx.blocked_originals()
    outcome, detail = analyse(root, "offen", made.retrieval_id, recording_model, "--allow-external")
    assert outcome == "refused" and "blocked" in detail, (outcome, detail)


def test_keine_externe_ki_refuses_an_endpoint_that_is_not_listed(tmp_path, recording_model):
    """Scenario ``gesperrt-extern``, part b, first half: refused today as well, and it must stay so."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("streng", actor=rep.ACTOR, purpose="Nachstellung", protection="keine_externe_ki")
    _, inner = expert_opinion(root, "streng")
    assert analyse(root, "streng", inner.retrieval_id, recording_model, "--allow-external")[0] == "refused"


@not_connected
def test_keine_externe_ki_refuses_a_listed_remote_endpoint(tmp_path, recording_model, monkeypatch):
    """Scenario ``gesperrt-extern``, part b (B-07): the same call to an endpoint the operator listed."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("streng", actor=rep.ACTOR, purpose="Nachstellung", protection="keine_externe_ki")
    _, inner = expert_opinion(root, "streng")
    monkeypatch.setenv("OI_MODEL_BASE_URL", "https://gpu.example.net/v1")
    monkeypatch.setenv("OI_TRUSTED_MODEL_ENDPOINTS", "https://gpu.example.net/v1")
    outcome, detail = analyse(root, "streng", inner.retrieval_id, recording_model)
    assert outcome == "refused" and "keine_externe_ki" in detail, (outcome, detail)

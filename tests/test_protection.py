"""C1.0c: the workspace protection level and the one place that decides every way out (data/protection.py)."""

import json
import subprocess

import pytest

from open_intelligence.documents import source_text
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from open_intelligence.data.protection import Way, authorize
from open_intelligence.data.scope import MANIFEST, ScopeError, WorkspaceRegistry
from open_intelligence.knowledge.store import KnowledgeStore, recompute_case
from test_cases import LAW_V1, LAW_V2
from test_knowledge import AUTHORITY, STATEMENT, case_with_versions, no_network, put  # noqa: F401 - fixture

OUT = OperatorAuthority("tester", "open-source-research",
                        AUTHORITY.operations | {Operation.EXTERNAL_PROCESS, Operation.REFERENCE}, "test")


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    registry = WorkspaceRegistry(root)
    registry.create("offen", actor="tester", purpose="test", protection="standard")
    registry.create("streng", actor="tester", purpose="test", protection="keine_externe_ki")
    registry.create("ohne", actor="tester", purpose="test")  # no level stated
    return root


def test_without_a_level_nothing_leaves_the_workspace(root):
    ctx = context(root, "ohne")
    assert ctx.protection is None
    for way in Way:
        with pytest.raises(StoreError, match="protection level is not set or unknown"):
            authorize(ctx, OUT, way)


def test_an_unknown_level_in_the_manifest_counts_as_none(root):
    registry = WorkspaceRegistry(root)
    path = registry.path(registry.resolve("offen").workspace_id) / MANIFEST
    data = json.loads(path.read_text())
    for value in ("offen", "STANDARD", 3, None, ["standard"]):
        path.write_text(json.dumps({**data, "protection": value}))
        assert context(root, "offen").protection is None
        with pytest.raises(StoreError, match="not set or unknown"):
            authorize(context(root, "offen"), OUT, Way.EXPORT)


def test_keine_externe_ki_refuses_external_processing_whatever_a_source_permits(root):
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)  # a public original permits it
    ctx = context(root, "streng")
    pair = source_text.find_by_sha(ctx, OUT, public.sha256)
    with pytest.raises(StoreError, match="excludes external model processing"):
        authorize(ctx, OUT, Way.EXTERNAL_AI, originals=[pair])
    assert authorize(ctx, OUT, Way.EXPORT)["level"] == "keine_externe_ki"  # a local export is no external AI
    assert authorize(context(root, "offen"), OUT, Way.EXTERNAL_AI,
                     originals=[source_text.find_by_sha(context(root, "offen"), OUT, public.sha256)])


def test_standard_still_needs_the_operator_and_every_original(root):
    private = put(root, STATEMENT, "intern.txt", "offen")  # imported without the opt-in
    ctx = context(root, "offen")
    with pytest.raises(StoreError):
        authorize(ctx, AUTHORITY, Way.EXTERNAL_AI)  # the operator did not opt in
    with pytest.raises(StoreError):
        authorize(ctx, OUT, Way.EXTERNAL_AI, originals=[source_text.find_by_sha(ctx, OUT, private.sha256)])


@pytest.mark.parametrize("way", [Way.UPLOAD, Way.PUBLICATION, Way.NETWORK])
@pytest.mark.parametrize("label", ["offen", "streng"])
def test_no_level_is_a_permission_for_upload_publication_or_sending_content(root, way, label):
    with pytest.raises(StoreError, match="needs a permission of its own"):
        authorize(context(root, label), OUT, way)


def test_the_public_area_has_the_standard_level(root):
    assert context(root, None).protection == "standard"


def test_the_level_is_set_by_the_operator_only_stricter_and_recorded(root):
    registry = WorkspaceRegistry(root)
    assert registry.set_protection("ohne", "standard", actor="jutta").protection == "standard"
    assert registry.set_protection("ohne", "keine_externe_ki", actor="jutta").protection == "keine_externe_ki"
    with pytest.raises(ScopeError, match="only be made stricter"):
        registry.set_protection("ohne", "standard", actor="jutta")
    with pytest.raises(ScopeError, match="must be one of"):
        registry.set_protection("ohne", "egal", actor="jutta")
    data = json.loads((registry.path(registry.resolve("ohne").workspace_id) / MANIFEST).read_text())
    assert [(h["before"], h["level"], h["actor"]) for h in data["protection_history"]] == [
        (None, "standard", "jutta"), ("standard", "keine_externe_ki", "jutta")]


def test_an_external_model_run_is_refused_in_a_workspace_without_external_ai(root):
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    store = KnowledgeStore(context(root, "streng"), OUT)
    # K1 (ADR-079, way 15): the level refuses the request itself, so no proof of such a run exists, and a run
    # that names originals is stored only with one. Until K1 the refusal came when the run was stored.
    from model_runs import proven
    run = {"provider": "x", "model": "y", "external": True, "inputs": [public.sha256]}
    with pytest.raises(StoreError, match="keine_externe_ki"):
        proven(store.ctx, OUT, run, [public.sha256], kind="external")
    result = store.propose(run,
                           [{"text": "Der Verband fordert etwas.", "kind": "quellenaussage",
                             "evidence": [{"sha256": public.sha256, "quote": "Positivliste um Aktienfonds"}]}],
                           actor="tester")
    assert result["outcome"] == "failed" and store.claims() == []
    assert "proof of the run" in store.model_run(result["run"])["detail"]


def test_the_import_refuses_an_external_ai_opt_in_in_a_strict_workspace(root, tmp_path, capsys):
    from open_intelligence.acquisition import cli
    file = tmp_path / "intern.txt"
    file.write_text(STATEMENT)
    common = ["--actor", "tester", "--store", str(root)]
    assert cli.main(["originals", "import", str(file), "--allow-external-processing", "--workspace", "streng",
                     *common]) != cli.OK
    assert "--allow-external-processing is refused" in capsys.readouterr().err
    assert context(root, "streng").originals().list(authority=AUTHORITY) == []
    assert cli.main(["originals", "import", str(file), "--workspace", "streng", *common]) == cli.OK
    stored = context(root, "streng").originals().list(authority=AUTHORITY)
    assert stored[0].metadata["workspace_protection"] == "keine_externe_ki"


def test_no_temporary_file_outside_the_workspace_while_reading_a_pdf_or_computing_a_case(root, monkeypatch):
    import tempfile
    calls = []
    original_run = subprocess.run

    def recording(args, **kwargs):
        calls.append((args, kwargs.get("input") is not None))
        return original_run(args, **kwargs)

    def forbidden(*args, **kwargs):
        raise AssertionError("a temporary file or folder was created")
    monkeypatch.setattr(subprocess, "run", recording)
    monkeypatch.setattr(tempfile, "TemporaryDirectory", forbidden)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", forbidden)
    monkeypatch.setattr(tempfile, "mkdtemp", forbidden)

    class Pdf:
        content_type = "application/pdf"
        retrieval_id = "x" * 12
    try:
        source_text.text_of(Pdf(), b"%PDF-1.4 not really a pdf")
    except source_text.OriginalError:
        pass  # no text layer, or pdftotext missing: either way nothing was written to a temporary file
    if calls:
        assert calls[-1][0][:4] == ["pdftotext", "-enc", "UTF-8", "-"] and calls[-1][1]
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions_in(root, "offen", t1, t2)
    assert recompute_case(context(root, "offen"), "f", "tester")["format"] == comparison.RESULT_FORMAT


def case_with_versions_in(root, label, t1, t2):
    from open_intelligence.cases.store import CaseStore, FoundBy
    cases = CaseStore(context(root, label))
    cases.create("f", title="F", actor="tester")
    for original, kind, date in ((t1, "gesetzentwurf", "2026-01-01"), (t2, "gesetzesbeschluss", "2026-03-01")):
        cases.add("f", original.sha256, role="target", label=kind, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    letter = put(root, "Brief: " + STATEMENT, "brief.txt", label)
    cases.add("f", letter.sha256, role="source", label="Brief", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))


# -- review of #159: the level is read now, changes are serialized ----------------------------------

def _manifest(root, label):
    registry = WorkspaceRegistry(root)
    return registry.path(registry.resolve(label).workspace_id) / MANIFEST


def test_the_level_is_read_at_every_decision_and_unreadable_counts_as_unknown(root):
    ctx = context(root, "offen")  # built while the level is standard
    assert authorize(ctx, OUT, Way.EXPORT)["level"] == "standard"
    WorkspaceRegistry(root).set_protection("offen", "keine_externe_ki", actor="jutta")
    with pytest.raises(StoreError, match="excludes external model processing"):
        authorize(ctx, OUT, Way.EXTERNAL_AI)  # the same, earlier context sees the stricter level
    path = _manifest(root, "offen")
    kept = path.read_bytes()
    for damage in (b"{not json", b""):
        path.write_bytes(damage)
        assert ctx.protection is None
        with pytest.raises(StoreError, match="not set or unknown"):
            authorize(ctx, OUT, Way.EXPORT)
    path.write_bytes(kept)
    path.chmod(0)
    try:
        assert ctx.protection is None
    finally:
        path.chmod(0o600)
    assert ctx.protection == "keine_externe_ki"


def test_a_level_made_stricter_during_an_analysis_stops_the_next_request(root):
    from open_intelligence.ai.model import GuardedModel, ModelError
    public = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    ctx = context(root, "offen")
    pair = source_text.find_by_sha(ctx, OUT, public.sha256)
    sent = []

    class Model:
        config = None

        def complete(self, messages):
            sent.append(messages)
            WorkspaceRegistry(root).set_protection("offen", "keine_externe_ki", actor="jutta")  # meanwhile
            return "reply"
    model = GuardedModel(Model(), lambda: authorize(ctx, OUT, Way.EXTERNAL_AI, originals=[pair]))
    assert model.complete([{"role": "user", "content": "erster Auszug"}]) == "reply"
    with pytest.raises(ModelError, match="not sent") as refused:
        model.complete([{"role": "user", "content": "zweiter Auszug"}])
    assert refused.value.kind == "config" and len(sent) == 1  # the second excerpt never left


def test_parallel_level_changes_never_lose_the_stricter_level_or_history(root):
    import sys
    script = ("import sys\n"
              "from open_intelligence.data.scope import ScopeError, WorkspaceRegistry\n"
              "try:\n"
              "    w = WorkspaceRegistry(sys.argv[1]).set_protection('ohne', sys.argv[2], actor=sys.argv[3])\n"
              "    print('ok', w.protection)\n"
              "except ScopeError as error:\n"
              "    print('refused', error)\n")
    levels = ["standard", "keine_externe_ki"] * 6
    workers = [subprocess.Popen([sys.executable, "-c", script, str(root), level, f"p{i}"], stdout=subprocess.PIPE,
                                text=True) for i, level in enumerate(levels)]
    outputs = [w.communicate(timeout=60)[0] for w in workers]
    assert all(o.startswith(("ok", "refused")) for o in outputs), outputs
    assert context(root, "ohne").protection == "keine_externe_ki"  # a stricter level is never overwritten
    history = json.loads(_manifest(root, "ohne").read_text())["protection_history"]
    assert [h["before"] for h in history] == [None] + [h["level"] for h in history[:-1]]  # an unbroken chain
    assert history[-1]["level"] == "keine_externe_ki" and len(history) <= 2
    refused = [o for o in outputs if o.startswith("refused")]
    assert all("only be made stricter" in o for o in refused)

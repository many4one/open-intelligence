"""Device selection for the local models: CPU always, the Apple GPU (MPS) only after a
test computation on it succeeded."""

from pathlib import Path
import sys
import types

import pytest

from open_intelligence.documents import device as devices

sys.path.insert(0, str(Path(__file__).parent))
from test_documents import HTML, no_network, process, root, run, store  # noqa: E402,F401 (fixtures)
from open_intelligence.documents.index import DocumentIndex  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_probe(monkeypatch):
    monkeypatch.setattr(devices, "_PROBED", {})
    monkeypatch.delenv(devices.ENV_DEVICE, raising=False)
    monkeypatch.delenv("PYTORCH_ENABLE_MPS_FALLBACK", raising=False)


def fake_torch(monkeypatch, *, available, works=True):
    class Tensor:
        def __matmul__(self, other):
            if not works:
                raise RuntimeError("MPS backend out of memory")
            return self

        def sum(self):
            return self

        def item(self):
            return 64.0 ** 3

    torch = types.ModuleType("torch")
    torch.backends = types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: available))
    torch.ones = lambda shape, device=None: Tensor()
    monkeypatch.setitem(sys.modules, "torch", torch)


def test_cpu_needs_nothing_and_invalid_devices_are_refused(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", None)          # importing torch would fail
    assert devices.resolve("cpu") == ("cpu", "requested")
    with pytest.raises(devices.DeviceError):
        devices.resolve("cuda")


def test_auto_falls_back_to_cpu_without_torch_or_gpu(monkeypatch):
    monkeypatch.setitem(sys.modules, "torch", None)
    device, reason = devices.resolve("auto")
    assert device == "cpu" and "PyTorch is not installed" in reason
    with pytest.raises(devices.DeviceError, match="not usable"):
        devices.resolve("mps")


def test_apple_gpu_is_used_only_when_a_test_computation_works(monkeypatch):
    fake_torch(monkeypatch, available=True)
    assert devices.resolve(None) == ("mps", "test computation on the Apple GPU succeeded")
    import os
    assert os.environ["PYTORCH_ENABLE_MPS_FALLBACK"] == "1"


def test_reported_but_unusable_gpu_inside_a_virtual_machine(monkeypatch):
    fake_torch(monkeypatch, available=True, works=False)       # GitHub's macOS runners behave like this
    device, reason = devices.resolve("auto")
    assert device == "cpu" and "RuntimeError" in reason
    with pytest.raises(devices.DeviceError):
        devices.resolve("mps")


def test_environment_variable_selects_the_device(monkeypatch):
    fake_torch(monkeypatch, available=False)
    monkeypatch.setenv(devices.ENV_DEVICE, "cpu")
    assert devices.resolve(None)[0] == "cpu"
    monkeypatch.setenv(devices.ENV_DEVICE, "mps")
    with pytest.raises(devices.DeviceError):
        devices.resolve(None)


def test_the_device_used_is_recorded_for_pdfs_only(root, capsys, monkeypatch):
    # not via sys.modules["torch"] = None: processing imports parts of a real Docling, which
    # would then remember a missing PyTorch for the rest of the test session
    monkeypatch.setattr(devices, "mps_status", lambda: (False, "test: no Apple GPU"))
    pdf = store(root, None, b"%PDF-1.4 synthetic", name="report.pdf", content_type="application/pdf")
    html = store(root, None, HTML)
    code, out = run(root, "process", pdf.retrieval_id, html.retrieval_id, capsys=capsys)
    assert code == 0 and "via docling on cpu" in out
    configurations = {d["format"]: d["configuration"] for d in DocumentIndex(root, scope="public").documents()}
    assert configurations["pdf"]["device"] == "cpu" and "device" not in configurations["html"]
    from open_intelligence.documents import cli as documents_cli
    code = documents_cli.main(["process", "--all", "--device", "mps", "--actor", "t", "--store", str(root)])
    assert code == 2 and "Apple GPU is not usable" in capsys.readouterr().err

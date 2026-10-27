"""Which processor the local models (Docling, embeddings) run on.

- ``cpu``: always available; the reference.
- ``mps``: the GPU of Apple silicon Macs (Metal Performance Shaders, via PyTorch). Used
  only after a small test computation on it succeeded: PyTorch can report MPS as
  available inside virtual machines where it does not work.
- ``auto`` (default): ``mps`` when it works, otherwise ``cpu``.

The device does not change what is stored as derived data, only how fast it is
computed; results may differ in the last digits. The device actually used is recorded
with each processed document and each embedding run. Nothing here downloads anything.
"""

from __future__ import annotations

import os

DEVICES = ("auto", "cpu", "mps")
ENV_DEVICE = "OI_DEVICE"
_PROBED: dict = {}


class DeviceError(RuntimeError):
    """A requested device is not usable here (safe message)."""


def mps_status() -> tuple[bool, str]:
    """(usable, reason) for the Apple GPU, probed once per process."""
    if "mps" in _PROBED:
        return _PROBED["mps"]
    try:
        import torch
    except ImportError:
        _PROBED["mps"] = (False, "PyTorch is not installed")
        return _PROBED["mps"]
    backend = getattr(torch.backends, "mps", None)
    if backend is None or not backend.is_available():
        _PROBED["mps"] = (False, "this PyTorch build or machine has no Apple GPU (MPS)")
        return _PROBED["mps"]
    try:
        x = torch.ones((64, 64), device="mps")
        ok = float((x @ x).sum().item()) == 64.0 ** 3
        _PROBED["mps"] = (ok, "test computation on the Apple GPU succeeded" if ok
                          else "test computation on the Apple GPU gave a wrong result")
    except Exception as error:  # noqa: BLE001 - e.g. Metal unavailable inside a virtual machine
        _PROBED["mps"] = (False, f"test computation on the Apple GPU failed ({type(error).__name__})")
    return _PROBED["mps"]


def resolve(requested: str | None = None) -> tuple[str, str]:
    """(device, reason). ``auto`` falls back to the CPU; an explicit ``mps`` that does not
    work raises ``DeviceError``."""
    requested = (requested or os.environ.get(ENV_DEVICE) or "auto").strip().lower()
    if requested not in DEVICES:
        raise DeviceError(f"device must be one of {', '.join(DEVICES)}")
    if requested == "cpu":
        return "cpu", "requested"
    usable, reason = mps_status()
    if usable:
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")   # rare unsupported operations run on the CPU
        return "mps", reason
    if requested == "mps":
        raise DeviceError(f"the Apple GPU is not usable: {reason}")
    return "cpu", f"auto: {reason}"

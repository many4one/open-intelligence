"""The model catalogue (``models.json``, or a file given with ``--models``) and memory estimates."""

from __future__ import annotations

from importlib import resources
import json
from pathlib import Path

from open_intelligence.bench.adapters import ModelEntry
from open_intelligence.research.model import ResearchError

SYSTEM_RESERVE_GB = 2.0
USABLE_SHARE = 0.70      # of unified memory; macOS limits GPU-wired memory to roughly this share
RUNTIME_OVERHEAD_GB = 0.5
CHARS_PER_TOKEN = 2.8    # conservative for German text with numbers; used for planning, not billing


def load(path: Path | None = None) -> dict[str, ModelEntry]:
    if path is None:
        text = resources.files("open_intelligence.bench").joinpath("models.json").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    entries = {}
    for raw in data.get("models") or []:
        entry = ModelEntry.from_dict(raw)
        if entry.key in entries:
            raise ResearchError("config", f"model key {entry.key} appears twice")
        entries[entry.key] = entry
    return entries


def memory_estimate_gb(entry: ModelEntry, context_tokens: int | None = None) -> float | None:
    """Estimated unified memory of a loaded local model: weights + key/value cache for the
    context window + runtime overhead. An estimate (see models.json); measure with ``/api/ps``."""
    size, per_1k = entry.info.get("download_gb"), entry.info.get("kv_mb_per_1k_tokens")
    if size is None or per_1k is None:
        return None
    tokens = context_tokens or entry.context_window or 0
    return round(size * 1.05 + per_1k * tokens / 1000 / 1024 + RUNTIME_OVERHEAD_GB, 1)


def usable_memory_gb(unified_memory_gb: float) -> float:
    return round(unified_memory_gb * USABLE_SHARE - SYSTEM_RESERVE_GB, 1)


def recommend(entries: dict[str, ModelEntry], unified_memory_gb: float, free_disk_gb: float | None = None) -> dict:
    """For each tier, the largest catalogue model whose estimate fits the usable memory, at a
    32k window if possible, else at 16k (then long documents need the structured method)."""
    usable = usable_memory_gb(unified_memory_gb)
    result = {"unified_memory_gb": unified_memory_gb, "usable_for_model_gb": usable,
              "rule": f"{int(USABLE_SHARE * 100)} % of unified memory minus {SYSTEM_RESERVE_GB} GB for the system",
              "tiers": {}, "rejected": []}
    for tier in ("small", "medium", "large"):
        best = None
        for entry in entries.values():
            if entry.info.get("tier") != tier or entry.adapter != "ollama":
                continue
            fit = None
            for window in (32768, 16384):
                if window > (entry.context_window or window):
                    continue
                need = memory_estimate_gb(entry, window)
                if need is not None and need <= usable:
                    fit = {"key": entry.key, "model": entry.model, "context_window": window, "estimated_memory_gb": need,
                           "download_gb": entry.info.get("download_gb"), "basis": entry.info.get("basis"),
                           "disk_ok": None if free_disk_gb is None else entry.info["download_gb"] + 5 <= free_disk_gb,
                           "long_documents": "whole document" if window >= 32768 else "structured method only"}
                    break
            if fit is None:
                result["rejected"].append({"key": entry.key, "estimated_memory_gb_at_16k": memory_estimate_gb(entry, 16384)})
            elif best is None or (fit["context_window"], fit["download_gb"]) > (best["context_window"], best["download_gb"]):
                best = fit
        result["tiers"][tier] = best
    return result


def context_plan(entry: ModelEntry, input_chars: int, max_output_tokens: int) -> dict:
    """Does a request of ``input_chars`` fit the context window? Planning estimate only."""
    estimated = int(input_chars / CHARS_PER_TOKEN) + 300
    window = entry.context_window
    return {"estimated_input_tokens": estimated, "max_output_tokens": max_output_tokens, "context_window": window,
            "fits": window is None or estimated + max_output_tokens <= window,
            "basis": f"{CHARS_PER_TOKEN} characters per token (planning estimate)"}

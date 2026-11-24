"""History references: a claim's pointer to a computed finding of a Verlauf (ADR-068).

A finding is one step of a chain in the result of ``case compare`` (``ergebnis.json``): the
Zustand of a Vorschrift, Anlage or geänderte Vorschrift in one Fassung, with its Änderungen and
word comparison against the previous Fassung. Chain ids (``A17``) and document keys (``T3``) change
when a case gains members or the parser changes, so a reference is kept by what does not:

- a **stable key** from legal designations: the geänderte Vorschrift's unit (``EStG|§ 10a``) or the
  Vorschrift as the Fassung names it (``Artikel 1 § 5``), plus the SHA-256 of that Fassung;
- the **inputs**: SHA-256 and kind of every Fassung the Verlauf was computed from;
- the **processing**: history and comparison method versions and the software version;
- a **snapshot** of the step itself, so the finding stays readable when it can no longer be
  computed the same way.

``find_again`` looks the key up in a newer result; a different step means the finding changed and
the claim must be reviewed again; the snapshot is never replaced.
"""

from __future__ import annotations

import json

from open_intelligence.core.foundation import digest
from open_intelligence.knowledge.texts import software_version

FAMILIES = ("amended", "provision")


class HistoryRefError(ValueError):
    pass


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _norm(text: str) -> str:
    return " ".join(text.replace("§", " § ").split())


def _provision_label(step: dict) -> str | None:
    if not step or "number" not in step:
        return None
    number = str(step["number"])
    unit = number if number.startswith("Anlage") else f"§ {number}"
    return _norm(f"Artikel {step['article']} {unit}" if step.get("article") else unit)


def _family(record: dict, family: str) -> tuple[list[dict], list[str]]:
    history = record.get("history")
    if not isinstance(history, dict):
        raise HistoryRefError("the result has no Verlauf (no versions of a law compared)")
    part = history.get("amended") or {} if family == "amended" else history
    return part.get("chains") or [], part.get("versions") or []


def _documents(record: dict) -> dict[str, dict]:
    return {d["key"]: d for d in record.get("documents") or [] if isinstance(d, dict) and d.get("key")}


def _version(doc: dict | None) -> dict | None:
    return {"sha256": doc["sha256"], "kind": doc.get("kind"), "label": doc.get("label", "")} if doc else None


def _find(chains: list[dict], versions: list[str], index: int, family: str, designation: str):
    wanted = _norm(designation)
    for chain in chains:
        steps = chain.get("steps") or []
        step = steps[index] if index < len(steps) else None
        if step is None:
            continue
        if family == "amended":
            names = {_norm(chain.get("label") or ""), _norm((chain.get("unit") or "").replace("|", " "))}
            if wanted in names:
                return chain, step, chain["unit"]
        elif _provision_label(step) == wanted:
            return chain, step, wanted
    return None


def locate(record: dict, designation: str, version: str) -> dict:
    """The reference to ``designation`` (``EStG § 10a``, ``Artikel 1 § 5``, ``§ 5``, ``Anlage 2``) in the
    Fassung with document key ``version`` (``T3``) of a comparison result. Geänderte Vorschriften are
    looked up first. Returns the fields a reference stores."""
    documents = _documents(record)
    if version not in documents:
        raise HistoryRefError(f"the result has no document {version}")
    for family in FAMILIES:
        chains, versions = _family(record, family)
        if version not in versions:
            continue
        index = versions.index(version)
        found = _find(chains, versions, index, family, designation)
        if found is None:
            continue
        chain, step, unit = found
        inputs = [_version(documents.get(v)) for v in versions]
        if any(v is None for v in inputs):
            raise HistoryRefError("the result names a Fassung it does not describe")
        snapshot = {"family": family, "unit": unit, "label": chain.get("label") or designation.strip(),
                    "version": _version(documents[version]),
                    "previous": inputs[index - 1] if index else None, "step": step}
        history = record["history"]
        return {"key": f"{family}|{unit}", "family": family, "unit": unit, "label": snapshot["label"],
                "version_sha256": documents[version]["sha256"], "version_kind": documents[version].get("kind"),
                "inputs": inputs, "inputs_sha256": digest(canonical([[v["sha256"], v["kind"]] for v in inputs]).encode()),
                "processing": {"history": history.get("method"), "comparison": record.get("method"),
                               "history_parameters": history.get("parameters"), "software": software_version(),
                               "result_created_at": record.get("created_at")},
                "snapshot": snapshot, "snapshot_sha256": digest(canonical(snapshot).encode())}
    raise HistoryRefError(f"no Vorschrift or geänderte Vorschrift „{designation}“ in Fassung {version}")


def find_again(record: dict, ref: dict) -> tuple[str, str]:
    """("ok" | "changed" | "missing", detail): the same finding in a newer result ``record``."""
    snapshot = ref["snapshot"]
    keys = [d["key"] for d in record.get("documents") or [] if d.get("sha256") == ref["version_sha256"]]
    try:
        chains, versions = _family(record, ref["family"])
    except HistoryRefError as error:
        return "missing", str(error)
    present = [k for k in keys if k in versions]
    if not present:
        return "missing", "the Fassung is not part of the newer Verlauf"
    index = versions.index(present[0])
    designation = snapshot["label"] if ref["family"] == "amended" else ref["unit"]
    found = _find(chains, versions, index, ref["family"], designation)
    if found is None:
        return "missing", f"„{snapshot['label']}“ is no longer found in this Fassung"
    _, step, _ = found
    notes = []
    history = record.get("history") or {}
    if history.get("method") != ref["processing"].get("history"):
        notes.append(f"Verfahren {ref['processing'].get('history')} → {history.get('method')}")
    if canonical(step) != canonical(snapshot["step"]):
        changed = sorted(k for k in set(step) | set(snapshot["step"]) if step.get(k) != snapshot["step"].get(k))
        return "changed", "; ".join(notes + [f"geändert: {', '.join(changed)}"])
    return "ok", "; ".join(notes) or "unverändert"


def describe(ref: dict) -> str:
    step = ref["snapshot"]["step"]
    return f"{ref['label']} in {ref['snapshot']['version']['label'] or ref['version_kind']}: {step.get('state', '?')}"

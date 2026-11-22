"""Review of register statements by Regelungsvorhaben (regulatory project).

A register search proposes many statements; most can be judged by the project they were filed
under ("Reform der steuerlich geförderten privaten Altersvorsorge" or "Kleinanlegerstrategie").
This module groups the case's register statements by the project's register id (``RV…``) and
shows, before anything is decided, the organisation, the project's title and description as
the stored register entry gives them, why the project was found, and every statement with its
date and state. A person confirms or rejects a group at once and may except single papers;
excepted papers and undecided groups stay open. Decisions are recorded per paper
(``CaseStore.review``).

Project, title and description are self-declarations in the register (structured fields).
"""

from __future__ import annotations

import json
import re

from open_intelligence import cli_common
from open_intelligence.acquisition import lobbyregister
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.comparison import run as comparison
from open_intelligence.data.original_store import StoreError

STATES = {"confirmed": "bestätigt", "rejected": "verworfen", "open": "offen"}
_PROJECT = re.compile(r"^(RV\d+)\b")


def project_of(found_by: dict) -> str:
    """The register id of the project a statement member was filed under."""
    return found_by.get("project") or (_PROJECT.match(found_by.get("detail") or "") or [None, ""])[1] or ""


def _entries(store: CaseStore, authority, digests: set[str]) -> dict[str, dict]:
    """Stored register entries (JSON) by SHA-256; an entry that cannot be read is left out."""
    found = {}
    for digest in digests:
        try:
            holder, retrieval = comparison.find_by_sha(store.ctx, authority, digest)
            retrieval, content = holder.read(retrieval.retrieval_id, authority=authority,
                                             current=cli_common.current_restrictions(retrieval))
            found[digest] = json.loads(content)
        except (comparison.OrderError, StoreError, ValueError, OSError):
            continue
    return found


def groups(store: CaseStore, name: str, authority) -> list[dict]:
    """Every project of the case with its register statements, open groups first."""
    members = [m for m in store.members(name)
               if m.found_by.get("method") == "lobbyregister" and m.found_by.get("statement")]
    reviews = store.reviews(name)
    entries = _entries(store, authority, {m.sha256 for m in members})
    by_project: dict[str, dict] = {}
    for m in members:
        project = project_of(m.found_by)
        if not project:
            continue
        entry = entries.get(m.sha256) or {}
        group = by_project.get(project)
        if group is None:
            info = next((p for p in (entry.get("regulatoryProjects") or {}).get("regulatoryProjects") or []
                         if isinstance(p, dict) and p.get("regulatoryProjectNumber") == project), {})
            group = by_project[project] = {
                "project": project, "register_number": m.found_by.get("register_number") or "",
                "organisation": lobbyregister.entry_name(entry) if entry else m.label.split(": Stellungnahme")[0],
                "title": " ".join(str(info.get("title") or "").split()),
                "description": " ".join(str(info.get("description") or "").split()),
                "printed_matters": [x.get("printingNumber") for x in info.get("printedMatters") or []
                                    if isinstance(x, dict) and x.get("printingNumber")],
                "match": m.found_by.get("match") or "", "statements": []}
        review = reviews.get(m.id)
        state = review["decision"] if review else ("confirmed" if m.status == "confirmed" else "open")
        group["statements"].append({
            "member": m.id, "statement": m.found_by.get("statement"), "date": m.found_by.get("date") or "",
            "role": m.role, "has_text": m.role == "source", "state": state,
            **({"decided_by": review["decided_by"], "decided_at": review["decided_at"], "note": review["note"]}
               if review else {})})
    result = []
    for group in by_project.values():
        group["statements"].sort(key=lambda s: (s["date"], s["statement"] or ""))
        states = {s["state"] for s in group["statements"]}
        group["state"] = "open" if "open" in states else states.pop() if len(states) == 1 else "mixed"
        result.append(group)
    order = {"open": 0, "mixed": 1, "confirmed": 2, "rejected": 3}
    result.sort(key=lambda g: (order[g["state"]], g["organisation"].lower(), g["project"]))
    return result


def find(store: CaseStore, name: str, authority, project: str) -> dict:
    project = project.strip().upper()
    group = next((g for g in groups(store, name, authority) if g["project"] == project), None)
    if group is None:
        raise CaseError(f"case {name} has no register statements filed under {project} (see 'case projects')")
    return group


def plan(group: dict, decision: str, excepted: list[str]) -> dict:
    """What a decision on the group would change: the members it applies to, those excepted
    (they stay as they are) and those already decided that way. Excepted papers are named by
    statement number (SG…) or member id."""
    wanted = {e.strip().upper() for e in excepted if e.strip()}
    names = {s["statement"].upper() for s in group["statements"] if s["statement"]} | {
        str(s["member"]) for s in group["statements"]}
    unknown = sorted(wanted - names)
    if unknown:
        raise CaseError(f"{', '.join(unknown)} is not a paper of {group['project']}")
    apply, kept, already = [], [], []
    for s in group["statements"]:
        if (s["statement"] or "").upper() in wanted or str(s["member"]) in wanted:
            kept.append(s)
        elif s["state"] == decision:
            already.append(s)
        else:
            apply.append(s)
    return {"decision": decision, "apply": apply, "excepted": kept, "already": already}


def decide(store: CaseStore, name: str, group: dict, decision: str, excepted: list[str], *, actor: str,
           note: str = "") -> dict:
    step = plan(group, decision, excepted)
    if step["apply"]:
        store.review(name, [s["member"] for s in step["apply"]], decision, actor=actor, project=group["project"],
                     note=note)
    return step


def describe_group(group: dict) -> list[str]:
    lines = [f"{group['project']}  {group['title'] or '(ohne Titel im gespeicherten Eintrag)'}",
             f"  Organisation: {group['organisation']}" + (f" ({group['register_number']})" if group["register_number"]
                                                           else ""),
             f"  gefunden über: {group['match'] or '–'}"
             + (f"; Drucksachen im Vorhaben: {', '.join(group['printed_matters'])}" if group["printed_matters"] else "")]
    if group["description"]:
        text = group["description"]
        lines.append(f"  Beschreibung (Selbstangabe): {text[:400]}{'…' if len(text) > 400 else ''}")
    lines.append(f"  Stellungnahmen ({len(group['statements'])}):")
    for s in group["statements"]:
        lines.append(f"    {s['date'] or '—':<10}  {s['statement'] or '–':<14}  {STATES[s['state']]:<10}"
                     + ("" if s["has_text"] else "  (kein Text im Register)")
                     + (f"  – {s['decided_by']}, {s['decided_at'][:10]}" if s.get("decided_by") else ""))
    return lines


def describe_list(items: list[dict]) -> list[str]:
    lines = []
    for g in items:
        counts = {}
        for s in g["statements"]:
            counts[s["state"]] = counts.get(s["state"], 0) + 1
        dates = [s["date"] for s in g["statements"] if s["date"]]
        span = f"{min(dates)} – {max(dates)}" if dates else "ohne Datum"
        lines.append(f"{g['project']:<10} {g['organisation'][:45]:<45} {g['title'][:60]:<60} [{g['match']}] "
                     f"{len(g['statements'])} Papier(e), {span}; "
                     + ", ".join(f"{n} {STATES[k]}" for k, n in sorted(counts.items())))
    return lines


def describe_plan(step: dict, *, done: bool) -> list[str]:
    verb = {"confirmed": "bestätigt", "rejected": "verworfen"}[step["decision"]]
    lines = [(f"{len(step['apply'])} Papier(e) {verb}" if done else
              f"Vorschau: {len(step['apply'])} Papier(e) würden {verb}")
             + (": " + ", ".join(s["statement"] or str(s["member"]) for s in step["apply"]) if step["apply"] else "")]
    if step["excepted"]:
        lines.append("  ausgenommen, bleiben wie sie sind: " + ", ".join(
            f"{s['statement'] or s['member']} ({STATES[s['state']]})" for s in step["excepted"]))
    if step["already"]:
        lines.append(f"  schon {verb}: " + ", ".join(s["statement"] or str(s["member"]) for s in step["already"]))
    if not done:
        lines.append("  Nichts geändert. Mit --yes ausführen.")
    return lines

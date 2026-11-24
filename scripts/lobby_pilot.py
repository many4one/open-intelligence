"""Bounded live pilot for the official lobbying registers (Lobbyregister, LDA, FARA).

Runs each configured source independently through the ``lobby`` CLI (the same code
path a user runs), twice against the same store, and writes an inventory with
retrieval evidence (SHA-256, sizes, versions, repeat behaviour). No model calls.

Exit status (shared with scripts/source_pilot.py): 0 success, 2 degraded (only
optional sources failed), 3 partial (a required source failed, something was
stored), 4 failed. Sources are required unless marked ``"optional": true``.

A step argument ``AUTO_FARA_REGISTRATION`` is replaced by the newest active FARA
registration with an active foreign principal in the stored bulk data.

Usage: python scripts/lobby_pilot.py PLAN.json STORE_DIR OUT_DIR
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import time

from open_intelligence.acquisition import cli, lobby
from open_intelligence.acquisition.sources import RULES

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("source_pilot", HERE / "source_pilot.py")
source_pilot = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(source_pilot)
AUTO = "AUTO_FARA_REGISTRATION"


def invoke(args: list[str], store: str) -> tuple[int, dict | None, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["lobby", *args, "--json", "--actor", "lobby-pilot", "--store", store])
    text = out.getvalue()
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    return code, data, (text if data is None else "") + err.getvalue()


def auto_registration(store: str) -> str | None:
    from open_intelligence.data.original_store import OriginalStore
    authority = cli._authority("lobby-pilot")
    try:
        table, _, _ = lobby.usable_bulk(OriginalStore(store, rules=RULES, scope="public"), authority, "foreign-principals")
    except (ValueError, OSError):
        return None
    if table is None:
        return None
    active = [r for r in table.rows if not r.get("Foreign Principal Termination Date")
              and r.get("Registration Number", "").isdigit()]
    return max(active, key=lambda r: int(r["Registration Number"]))["Registration Number"] if active else None


def documents_of(data: dict | None) -> dict:
    report = (data or {}).get("report") if isinstance(data, dict) and "datasets" in data else data
    return (report or {}).get("documents") or {}


def run_source(source: dict, store: str, pause: float = 5.0) -> dict:
    steps, totals, failed_steps = [], {"stored": 0, "already_stored": 0, "unchanged": 0, "partial": 0, "failed": 0}, 0
    for index, raw in enumerate(source["steps"]):
        if index:
            time.sleep(pause)  # each step is a new process-level fetcher; keep a gap for the providers' rate limits
        args = list(raw)
        if AUTO in args:
            number = auto_registration(store)
            if number is None:
                steps.append({"args": raw, "code": 4, "error": "no active registration with a foreign principal "
                                                               "in the stored bulk data"})
                failed_steps += 1
                continue
            args = [number if a == AUTO else a for a in args]
        try:
            code, data, error = invoke(args, store)
        except Exception as exc:  # a crash in one step is a failed step, not a crashed pilot
            code, data, error = 4, None, f"{type(exc).__name__}: {exc}"
        step = {"args": args, "code": code, "result": data, "error": error.strip()[:500] or None}
        for key in totals:
            totals[key] += documents_of(data).get(key, 0)
        if code != 0:
            failed_steps += 1
        steps.append(step)
    ran = any(s.get("result") for s in steps)
    totals["failed"] += failed_steps
    return {"run": source["label"], "config": {"optional": bool(source.get("optional"))},
            "status": "ran" if ran else "failed", "documents": totals, "steps": steps,
            "message": "; ".join(f"{' '.join(s['args'][:2])}: exit {s['code']} {s.get('error') or ''}".strip()
                                 for s in steps if s["code"] != 0)}


def parts_of(data) -> list[dict]:
    report = data.get("report") if isinstance(data, dict) and "datasets" in data else data
    return [p for i in (report or {}).get("items", []) for p in i["parts"]] if isinstance(report, dict) else []


def markdown(plan, first, second, status) -> str:
    label = source_pilot.LABEL[status]
    lines = [f"## Live-Pilot: {plan.get('name', 'Lobbyregister')}", "",
             f"**Gesamtstatus: {label}** (Exit-Code {source_pilot.EXIT[status]})", "",
             "Ohne KI. Ein Registereintrag dokumentiert, was gemeldet wurde; er ist keine Feststellung über "
             "Personen oder Organisationen.", ""]
    for a, b in zip(first, second):
        ok = source_pilot.source_ok(a) and source_pilot.source_ok(b)
        lines.append(f"### {a['run']}: {'ok' if ok else 'FEHLGESCHLAGEN' + (' (optional)' if a['config']['optional'] else ' (erforderlich)')}")
        if a.get("message"):
            lines.append(f"- Probleme Lauf 1: {a['message']}")
        if b.get("message"):
            lines.append(f"- Probleme Lauf 2: {b['message']}")
        for step in a["steps"]:
            lines.append(f"- `lobby {' '.join(step['args'])}` → exit {step['code']}")
            data = step.get("result") or {}
            if isinstance(data, dict) and "results" in data:
                results = data["results"]
                count = sum(len(v) for v in results.values()) if isinstance(results, dict) else len(results)
                lines.append(f"  - {count} Treffer" + (f"; {data['note']}" if data.get("note") else ""))
                for d in data.get("datasets") or []:
                    lines.append(f"  - Datenbasis {d['dataset']}: {d.get('source')}"
                                 + (f", abgerufen {d['retrieved_at']} ({d['age_hours']} h alt)" if d.get("retrieved_at") else "")
                                 + (f" – VERALTET, Aktualisierung fehlgeschlagen ({d['failure']})" if d.get("stale") else "")
                                 + (f" – NICHT VERFÜGBAR ({d['failure']})" if d.get("source") == "unavailable" else ""))
                for warning in data.get("warnings") or []:
                    lines.append(f"  - Hinweis: {warning}")
            elif isinstance(data, dict) and "datasets" in data:
                for item in ((data.get("report") or {}).get("items") or []):
                    for p in item["parts"]:
                        if p["status"] == "failed":
                            lines.append(f"  - {item['record_id']}: {p.get('error')}")
                for d in data["datasets"]:
                    if d.get("rows") is None:
                        lines.append(f"  - Bulk {d['dataset']}: NICHT VERFÜGBAR – {d.get('failure')}")
                        continue
                    lines.append(f"  - Bulk {d['dataset']}: {d.get('rows', 0):,} Zeilen"
                                 + (f" (+{d['malformed_rows']} fehlerhaft, roh behalten)" if d.get("malformed_rows") else "")
                                 + ", "
                                 f"Kodierung {d.get('encoding')}, {d.get('byte_length', 0):,} Bytes, sha256 "
                                 f"`{str(d.get('sha256'))[:16]}…`, Last-Modified {d.get('last_modified')}"
                                 + (f" – VERALTET: Aktualisierung fehlgeschlagen ({d['failure']}), verwendet wird die "
                                    f"Kopie vom {d['retrieved_at']} ({d['age_hours']} h alt)" if d.get("stale") else ""))
                for warning in data.get("warnings") or []:
                    lines.append(f"  - Hinweis: {warning}")
            elif isinstance(data, dict) and "items" in data:
                for item in data["items"][:12]:
                    shas = ", ".join(f"{p['record_kind']} {p['status']} `{p['sha256'][:12]}…` {p['byte_length']:,} B"
                                     if p.get("sha256") else f"{p['record_kind']} {p['status']} {p.get('error', '')}"
                                     for p in item["parts"])
                    lines.append(f"  - {item['record_id']}: {' '.join(item['title'].split())[:90]} — {shas}")
        second_parts = [p for s in b["steps"] for p in parts_of(s.get("result"))]
        counts = {k: sum(1 for p in second_parts if p["status"] == k) for k in ("stored", "unchanged", "already_stored",
                                                                                "failed")}
        lines.append(f"- Wiederholung (Lauf 2): {counts['unchanged']} Originale wegen unveränderter Versionsangabe nicht "
                     f"abgerufen, {counts['already_stored']} erneut abgerufen und byte-identisch, {counts['stored']} "
                     f"neu gespeichert (geänderte Inhalte), {counts['failed']} fehlgeschlagen")
        lines.append("")
    lines.append("Speicherung: Der Store liegt in GitHub Actions nur für die Dauer des Laufs auf dem flüchtigen Runner; "
                 "als Artefakt bleiben 7 Tage lang Inventar und SQLite-Index, nicht die Originale. Kein dauerhaftes "
                 "Archiv.")
    return "\n".join(lines) + "\n"


def main(plan_path: str, store: str, out_dir: str) -> int:
    plan = json.loads(Path(plan_path).read_text())
    sources = plan.get("sources") or []
    if not any(not s.get("optional") for s in sources):
        print("The plan must configure at least one required source (\"optional\" not true).", file=sys.stderr)
        return source_pilot.EXIT["failed"]
    pause = float(plan.get("pause_seconds", 5))
    first = [run_source(s, store, pause) for s in sources]
    second = [run_source(s, store, pause) for s in sources]
    status, summary = source_pilot.overall(first, second)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "inventory.json").write_text(json.dumps({"plan": plan, "status": status,
                                                    "exit_code": source_pilot.EXIT[status], "sources": summary,
                                                    "first_run": first, "second_run": second},
                                                   indent=1, ensure_ascii=False))
    report = markdown(plan, first, second, status)
    (out / "inventory.md").write_text(report)
    print(report)
    return source_pilot.EXIT[status]


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))

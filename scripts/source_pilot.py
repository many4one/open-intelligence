"""Bounded acquisition run over official document sources, from a query file; writes a source inventory.

Runs every configured search twice against the same store to show that repeated
acquisition stores nothing twice. No model calls; keyword matches are counted on
the sources' own text and say nothing about what a document asserts.

Usage: python scripts/source_pilot.py QUERIES.json STORE_DIR OUT_DIR
(DIP needs DIP_API_KEY; rechtsprechung-im-internet.de refuses many cloud networks.)

A source marked ``"optional": true`` in the query file is best effort. Exit status:
0 success (every source ran without failed documents in both passes),
2 degraded (only optional sources failed), 3 partial (a required source failed,
but something was stored), 4 failed (no required source ran successfully, or the
query file configures no required source).
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

from open_intelligence.acquisition import caselaw, dip, documents
from open_intelligence.acquisition.collect import collect
from open_intelligence.acquisition.common import InvalidResponse, RESEARCH_PURPOSE
from open_intelligence.acquisition.http import Fetcher, FetchError
from open_intelligence.acquisition.sources import RULES
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalStore, StoreError

AUTHORITY = OperatorAuthority("source-pilot", RESEARCH_PURPOSE,
                              frozenset({Operation.READ, Operation.PERSIST}), "bounded pilot run")


def run_dip(config, store, keywords):
    connector = dip.DIPConnector(Fetcher(dip.policy()), dip.api_key())
    items = connector.search(config["terms"], max_results=config.get("max_documents", 30),
                             procedure_documents=config.get("procedure_documents", 10),
                             date_from=config.get("from"), date_to=config.get("to"),
                             procedures=config.get("procedures", True), pdf=config.get("pdf", True))
    return connector, items, ()


def run_caselaw(config, store, keywords, found_file_numbers=()):
    source = config["source"]
    terms = documents.phrases(config.get("terms"))
    limit = config.get("max_documents", 10)
    if source == caselaw.NEURIS:
        connector = caselaw.NeurisConnector(Fetcher(caselaw.neuris_policy()))
        found, seen = [], set()
        for term in terms or [None]:
            for item in connector.search(f'"{term}"' if term else None, court=config.get("court"),
                                         date_from=config.get("from"), date_to=config.get("to"), max_results=limit):
                if item.record_id not in seen:
                    seen.add(item.record_id)
                    found.append(item)
        found.sort(key=lambda i: (i.dates.get("decision_date") or "", i.record_id), reverse=True)
        return connector, found[:limit], ()
    connector = caselaw.RIIConnector(Fetcher(caselaw.rii_policy()))
    entries, note = documents.rii_toc(connector, store, AUTHORITY, False)
    numbers = tuple(found_file_numbers) if config.get("file_numbers_from_previous_runs") else ()
    numbers += tuple(config.get("file_numbers", ()))
    chosen = caselaw.select(entries, court=config.get("court"), date_from=config.get("from"), date_to=config.get("to"),
                            file_numbers=numbers)
    connector.stats.append(f"{note}: {len(entries)} entries, {len(chosen)} match court/date"
                           + (f" and one of {len(numbers)} file numbers found by the runs above" if numbers else ""))
    return connector, [connector.discovered(e) for e in chosen[:config.get("max_scan", 40)]], tuple(terms)


def one_pass(plan, store, keywords):
    results, file_numbers, unreachable = [], [], {}
    for label, config, runner in plan:
        provider = dip.PROVIDER if runner is run_dip else config["source"]
        entry = {"run": label, "provider": provider, "config": config}
        if provider in unreachable:  # do not wait for the same unreachable source twice
            results.append({**entry, "status": "failed", "message": unreachable[provider]})
            continue
        try:
            connector, items, required = (runner(config, store, keywords) if runner is run_dip
                                          else runner(config, store, keywords, file_numbers))
            outcomes = collect(store, connector, items, authority=AUTHORITY,
                               restrictions=documents.RESTRICTIONS[provider], keywords=tuple(keywords),
                               required_terms=required,
                               max_documents=config.get("max_documents", 10) + config.get("procedure_documents", 0))
            notes = dip.describe_stats(connector.stats) if provider == dip.PROVIDER else list(connector.stats)
            entry.update(documents.acquire_report(provider, outcomes, notes, len(items)))
            file_numbers += [n for o in outcomes if o.status != "not_matching"
                             for n in o.item.metadata.get("file_numbers", []) if n not in file_numbers]
            entry["status"] = "ran"
        except ValueError as error:
            entry.update({"status": "not_run", "message": str(error)})
        except (FetchError, InvalidResponse, StoreError) as error:
            entry.update({"status": "failed", "message": documents._failure(error, documents.LABELS[provider])})
            if isinstance(error, FetchError) and error.kind.value == "unavailable":
                unreachable[provider] = entry["message"]
        results.append(entry)
    return results


EXIT = {"success": 0, "degraded": 2, "partial": 3, "failed": 4}
LABEL = {"success": "ERFOLG", "degraded": "EINGESCHRÄNKT (nur optionale Quellen fehlgeschlagen)",
         "partial": "TEILWEISE (eine erforderliche Quelle ist fehlgeschlagen)", "failed": "FEHLGESCHLAGEN"}


def source_ok(run) -> bool:
    d = run.get("documents") or {}
    return run["status"] == "ran" and not d.get("failed") and not d.get("partial")


def overall(first, second) -> tuple[str, list[dict]]:
    """Overall status and, per configured source, whether it succeeded in both passes."""
    sources = [{"run": a["run"], "optional": bool(a["config"].get("optional")),
                "ok": source_ok(a) and source_ok(b),
                "message": a.get("message") or b.get("message") or ""} for a, b in zip(first, second)]
    required = [s for s in sources if not s["optional"]]
    if not required:  # an empty plan or optional sources only can never count as success
        status = "failed"
    elif all(s["ok"] for s in sources):
        status = "success"
    elif all(s["ok"] for s in required):
        status = "degraded"
    elif any(s["ok"] or r["status"] == "ran" and r["documents"]["stored"]
             for s, r in zip(sources, first) if not s["optional"]):
        status = "partial"
    else:
        status = "failed"
    return status, sources


def markdown(config, first, second, store_dir) -> str:
    lines = [f"## Quelleninventar: {config.get('name', 'Pilot')}", "",
             "Automatisch erzeugt, ohne KI. Treffer = Vorkommen der Suchbegriffe im Text der Quelle; "
             "sie sagen nichts darüber aus, was das Dokument behauptet. Vorwürfe in Dokumenten sind keine "
             "festgestellten Tatsachen.", ""]
    status, sources = overall(first, second)
    lines += [f"**Gesamtstatus: {LABEL[status]}** (Exit-Code {EXIT[status]})", ""]
    for s in sources:
        state = "ok" if s["ok"] else ("fehlgeschlagen, optional (best effort)" if s["optional"]
                                      else "FEHLGESCHLAGEN (erforderlich)")
        lines.append(f"- {s['run']}: {state}" + ("" if s["ok"] or not s["message"] else f" – {s['message']}"))
    lines.append("")
    ran = [r for r in first if r["status"] == "ran"]
    items = [(r["provider"], i) for r in ran for i in r["items"]]
    unique = {(p, i["record_id"]) for p, i in items}
    kept = {(p, i["record_id"]) for p, i in items if i["status"] in ("stored", "partial", "already_stored", "unchanged")}
    discarded = {(p, i["record_id"]) for p, i in items if i["status"] == "not_matching"}
    failed = {(p, i["record_id"]) for p, i in items if i["status"] == "failed"}
    limited = {(p, i["record_id"]) for p, i in items if i["limitations"]
               or any(x["status"] == "failed" for x in i["parts"])}
    repeats_first = sum(1 for p, i in items if i["status"] in ("unchanged", "already_stored"))
    second_parts = [r["parts"] for r in second if r["status"] == "ran"]
    second_unchanged = sum(x["unchanged"] for x in second_parts)
    second_identical = sum(x["already_stored"] for x in second_parts)
    second_kept = second_unchanged + second_identical
    second_new = sum(x["stored"] for x in second_parts)
    lines += ["### Zusammenfassung", "",
              f"- Dokumente gefunden (eindeutig): {len(unique)}"
              + (f", davon ohne Suchbegriff im Text verworfen: {len(discarded)}" if discarded else ""),
              f"- Originale gespeichert bzw. vorhanden: {len(kept)} Dokumente; fehlgeschlagen: {len(failed)}",
              f"- Duplikate vermieden: {repeats_first} Mehrfachfunde in Lauf 1; Lauf 2 (Wiederholung): "
              f"{second_kept} Originale nicht erneut gespeichert ({second_unchanged} mit unveränderter "
              f"Versionsangabe nicht abgerufen, {second_identical} ohne Versionsangabe erneut abgerufen und "
              f"byte-identisch), {second_new} neu gespeichert",
              f"- Dokumente mit Einschränkungen (z. B. kein Volltext, Teil nicht abrufbar): {len(limited)}",
              "- Nicht ausgeführt/fehlgeschlagen: " + ("; ".join(f"{r['run']}: {r['message']}" for r in first
                                                            if r["status"] != "ran") or "–"), ""]
    for run in first:
        label = documents.LABELS[run["provider"]]
        lines.append(f"### {run['run']}" + ("" if run["run"] == label else f" ({label})")
                     + (" – optional" if run["config"].get("optional") else ""))
        if run["status"] != "ran":
            lines += ["", f"Nicht ausgeführt / fehlgeschlagen: {run['message']}", ""]
            continue
        for note in run.get("notes", []):
            lines.append(f"- {note}")
        lines += ["", "| Datum | Kennung | Titel | Treffer | Gespeichert | Einschränkungen |", "|---|---|---|---|---|---|"]
        for item in run["items"]:
            m = item["metadata"]
            ident = m.get("document_number") or "; ".join(m.get("file_numbers") or []) or item["record_id"]
            date_name, date = next(iter(item["dates"].items()), ("", ""))
            hits = ", ".join(f"{k} ×{v}" for k, v in item["matches"].items()) or "–"
            parts = ", ".join(f"{p['record_kind']}: {p['status']}" for p in item["parts"]) or item["status"]
            xml = next((p["details"] for p in item["parts"] if p.get("details")), None)
            if xml:
                parts += " (" + ", ".join(f"{k}={v}" for k, v in xml.get("xml_fields", {}).items()) \
                    + f"; {xml.get('archive_member', '')})"
            limits = "; ".join(item["limitations"] + [p["error"] for p in item["parts"] if p["status"] == "failed"])
            title = " ".join(item["title"].split()).replace("|", "/")[:90]
            if str(m.get("found_by", "")).startswith("linked to procedure"):
                title = "[über Vorgang] " + title
            lines.append(f"| {date} | [{ident}]({item['link']}) | {title} | {hits} | {parts} | {limits or '–'} |")
        lines.append("")
    lines.append(f"Store: `{store_dir}` (SQLite-Index + inhaltsadressierte Originale, SHA-256). In GitHub Actions "
                 "liegt dieser Store nur für die Dauer des Laufs auf dem flüchtigen Runner; als Artefakt bleiben "
                 "7 Tage lang nur Inventar und SQLite-Index erhalten, nicht die Originale. Ein grüner Lauf zeigt "
                 "erfolgreiche Speicherung während des Laufs, kein dauerhaftes externes Archiv.")
    return "\n".join(lines) + "\n"


def main(config_path, store_dir, out_dir) -> int:
    config = json.loads(Path(config_path).read_text())
    keywords = config.get("report_keywords", [])
    plan = []
    if config.get("dip"):
        plan.append(("Bundestag DIP", config["dip"], run_dip))
    for index, entry in enumerate(config.get("caselaw", []), 1):
        plan.append((f"Rechtsprechung {index}: {entry['source']}" + (f" {entry['court']}" if entry.get("court") else ""),
                     entry, run_caselaw))
    if not any(not entry.get("optional") for _, entry, _ in plan):
        print("The query file must configure at least one required source (\"optional\" not true).",
              file=sys.stderr)
        return EXIT["failed"]
    store = OriginalStore(store_dir, rules=RULES, scope="public", public_providers=frozenset(documents.RESTRICTIONS))
    first, second = one_pass(plan, store, keywords), one_pass(plan, store, keywords)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    status, sources = overall(first, second)
    (out / "inventory.json").write_text(json.dumps({"config": config, "status": status, "exit_code": EXIT[status],
                                                    "sources": sources, "first_run": first, "second_run": second},
                                                   indent=1, ensure_ascii=False))
    report = markdown(config, first, second, store_dir)
    (out / "inventory.md").write_text(report)
    print(report)
    status, _ = overall(first, second)
    return EXIT[status]


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))

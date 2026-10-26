"""Command ``lobby``: official lobbying and foreign-agent registers.

    lobby de search|acquire     Lobbyregister des Deutschen Bundestages (API V2, key required)
    lobby us search|acquire     U.S. Lobbying Disclosure Act, LDA.gov (anonymous or LDA_API_KEY)
    lobby fara search|acquire|list|bulk   U.S. FARA eFile (API v1 and official bulk ZIPs)

All originals go through the shared collection loop (``collect``): version markers
where the source has them, re-fetch without one, identical bytes stored once.
A register entry documents what was declared or filed; it is not a finding about
the person or organisation.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json

from open_intelligence.acquisition import fara, lda, lobbyregister
from open_intelligence.acquisition.collect import Discovered, Part, collect
from open_intelligence.acquisition.common import InvalidResponse
from open_intelligence.acquisition.documents import (
    RESTRICTIONS, _failure, acquire_report, print_acquire,
)
from open_intelligence.acquisition.http import FetchError
from open_intelligence.data.original_store import StoreError
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE

BULK_MAX_AGE_HOURS = 24
LABELS = {"de": "Lobbyregister des Deutschen Bundestages", "us": "U.S. Lobbying Disclosure Act (LDA.gov)",
          "fara": "U.S. FARA eFile"}


def _exit(report: dict, discovered: int) -> int:
    if not discovered:
        return NOTHING
    d = report["documents"]
    good = d["stored"] + d["already_stored"] + d["unchanged"] + d["partial"]
    return OK if good and not (d["failed"] or d["partial"]) else PARTIAL if good else FAILED


def _emit(args, report):
    print(json.dumps(report, indent=2, ensure_ascii=False)) if args.json else print_acquire(report)


def _merge(reports: list[dict], provider: str, notes: list[str]) -> dict:
    items = [i for r in reports for i in r["items"]]
    keys = ("stored", "already_stored", "unchanged", "partial", "failed", "not_matching")
    return {"provider": provider, "label": reports[0]["label"] if reports else provider,
            "discovered": sum(r["discovered"] for r in reports), "processed": len(items),
            "documents": {k: sum(r["documents"][k] for r in reports) for k in keys},
            "parts": {k: sum(r["parts"][k] for r in reports) for k in ("stored", "already_stored", "unchanged", "failed")},
            "notes": notes, "items": items}


def _collect(store, connector, items, authority, args, *, limit=None):
    outcomes = collect(store, connector, items, authority=authority, restrictions=RESTRICTIONS[connector.provider],
                       refresh=args.refresh, max_documents=limit or args.max_documents)
    return acquire_report(connector.provider, outcomes, [], len(items)), outcomes


# -- Germany -------------------------------------------------------------------------

def run_de(args, fetcher_factory, store_factory, authority) -> int:
    connector = lobbyregister.LobbyregisterConnector(fetcher_factory(lobbyregister.policy(args.max_mb * 1024 * 1024)),
                                                     lobbyregister.api_key())
    if args.action == "search":
        results = connector.search(args.query, limit=args.max_results)
        if args.json:
            print(json.dumps({"provider": connector.provider, "notes": connector.stats, "results": [
                {"register_number": r.get("registerNumber"),
                 "name": (r.get("lobbyistIdentity") or {}).get("name"),
                 "version": (r.get("registerEntryDetails") or {}).get("version"),
                 "last_update": (r.get("accountDetails") or {}).get("lastUpdateDate"),
                 "active": (r.get("accountDetails") or {}).get("activeLobbyist")} for r in results]},
                indent=2, ensure_ascii=False))
        else:
            print(f"{LABELS['de']}: {len(results)} entr{'y' if len(results) == 1 else 'ies'}")
            for r in results:
                d, a = r.get("registerEntryDetails") or {}, r.get("accountDetails") or {}
                ident = r.get("lobbyistIdentity") or {}
                name = ident.get("name") or " ".join(x for x in (ident.get("firstName"), ident.get("lastName")) if x)
                print(f"  {r['registerNumber']}  v{d.get('version')}  updated {str(a.get('lastUpdateDate'))[:10]}  "
                      f"{'active' if a.get('activeLobbyist') else 'inactive'}  {name}")
            for note in connector.stats:
                print(f"  note: {note}")
            print("  Nothing downloaded yet. Use 'lobby de acquire' to store entries.")
        return OK if results else NOTHING
    store = store_factory(args)
    entries = [connector.entry(args.number)] if args.number else connector.search(args.query, limit=args.max_documents)
    items = [i for e in entries for i in connector.discovered(e, versions=args.versions, documents=args.documents,
                                                              pdf=args.pdf)]
    report, _ = _collect(store, connector, items, authority, args, limit=len(items))
    report["notes"] = list(connector.stats)
    _emit(args, report)
    return _exit(report, len(items))


# -- USA, LDA -----------------------------------------------------------------------

def run_us(args, fetcher_factory, store_factory, authority) -> int:
    key = lda.api_key()
    connector = lda.LDAConnector(fetcher_factory(lda.policy(bool(key), args.max_mb * 1024 * 1024)), key)
    if args.action == "search":
        kinds = [args.kind] if args.kind else ["registrants", "clients"]
        out = {kind: connector.search(kind, args.query, limit=args.max_results) for kind in kinds}
        if args.json:
            print(json.dumps({"provider": connector.provider, "notes": connector.stats, "results": out},
                             indent=2, ensure_ascii=False))
        else:
            for kind, found in out.items():
                print(f"{LABELS['us']} {kind}: {len(found)} shown")
                for r in found:
                    owner = (r.get("registrant") or {}).get("name") if kind != "registrants" else None
                    print(f"  id {r.get('id')}  {r.get('name') or ' '.join(x for x in (r.get('first_name'), r.get('last_name')) if x)}"
                          + (f"  (registrant: {owner})" if owner else ""))
            for note in connector.stats:
                print(f"  note: {note}")
            print("  Names are listed as filed; equal names are not merged. Nothing downloaded yet.")
        return OK if any(out.values()) else NOTHING
    store = store_factory(args)
    kind = "contribution" if args.contributions else "filing"
    if args.filing_id:
        items = [connector.filing(args.filing_id, kind=kind)]
    else:
        filters = {"filing_year": args.year, "filing_period": args.period, "filing_type": args.type,
                   f"{args.role}_name": args.query}
        if kind == "contribution":
            filters = {k: v for k, v in filters.items() if k in lda.CONTRIBUTION_FILTERS}
            items = connector.contributions(filters, limit=args.max_documents)
        else:
            items = connector.filings(filters, limit=args.max_documents)
    report, outcomes = _collect(store, connector, items, authority, args)
    reports = [report]
    if args.parties:
        parties, seen = [], set()
        for o in outcomes:
            for role, kind_name in (("registrant", "registrants"), ("client", "clients")):
                party = o.item.metadata.get(role)
                if party and party.get("id") and (kind_name, party["id"]) not in seen:
                    seen.add((kind_name, party["id"]))
                    parties.append(connector.discovered_party(kind_name, party))
        if parties:
            reports.append(_collect(store, connector, parties, authority, args, limit=len(parties))[0])
    merged = _merge(reports, connector.provider, list(connector.stats))
    _emit(args, merged)
    return _exit(merged, merged["discovered"])


# -- USA, FARA ----------------------------------------------------------------------

def bulk_table(store, authority, dataset: str, *, retrieval_id: str | None = None):
    """Read a stored bulk original (latest unless given); returns (table, retrieval) or (None, None)."""
    if retrieval_id:
        retrieval = store.resolve(retrieval_id, authority=authority)
    else:
        retrieval = store.latest(fara.PROVIDER, "bulk-zip", fara.DATASETS[dataset], authority=authority)
    if retrieval is None:
        return None, None
    _, content = store.read(retrieval.retrieval_id, authority=authority, current=RESTRICTIONS[fara.PROVIDER])
    return fara.read_bulk(content, dataset), retrieval


def usable_bulk(store, authority, dataset: str, *, other_than: str | None = None):
    """The newest stored version of a dataset that validates (optionally with bytes other than ``other_than``).

    Returns (table, retrieval, skipped): ``skipped`` lists newer stored versions that do not validate
    (kept as originals, never read as data)."""
    if store.latest(fara.PROVIDER, "bulk-zip", fara.DATASETS[dataset], authority=authority) is None:
        return None, None, []  # nothing stored yet (also creates an empty store, as acquisition does)
    versions = sorted((r for r in store.list(authority=authority, provider=fara.PROVIDER)
                       if r.record_kind == "bulk-zip" and r.record_id == fara.DATASETS[dataset]
                       and r.sha256 != other_than), key=lambda r: r.retrieved_at, reverse=True)
    skipped = []
    for retrieval in versions:
        try:
            return bulk_table(store, authority, dataset, retrieval_id=retrieval.retrieval_id)[0], retrieval, skipped
        except ValueError as error:
            skipped.append({"retrieval_id": retrieval.retrieval_id, "retrieved_at": retrieval.retrieved_at,
                            "error": str(error)})
    return None, None, skipped


def previous_bulk(store, authority, dataset: str, current_sha: str):
    """The most recent valid stored version of a dataset with different bytes, if any."""
    table, retrieval, _ = usable_bulk(store, authority, dataset, other_than=current_sha)
    return table, retrieval


def _age_hours(retrieved_at: str) -> float:
    return round((datetime.now(timezone.utc) - datetime.fromisoformat(retrieved_at)).total_seconds() / 3600, 1)


def _used(dataset, table, retrieval, source, **extra) -> dict:
    """What a search or acquisition actually used: which stored copy, how old, how complete."""
    return {"dataset": dataset, "source": source, "retrieval_id": retrieval.retrieval_id,
            "sha256": retrieval.sha256, "byte_length": retrieval.byte_length,
            "retrieved_at": retrieval.retrieved_at, "age_hours": _age_hours(retrieval.retrieved_at),
            "last_modified": (retrieval.metadata.get("response_headers") or {}).get("last-modified"),
            "rows": len(table.rows), "malformed_rows": len(table.malformed),
            "columns": table.columns, "encoding": table.encoding, "checks": table.checks, **extra}


def fara_bulk(connector, store, authority, args, datasets, *, refresh=True) -> tuple[dict, list[dict], dict]:
    """Download (or, unless ``refresh``, re-use a valid stored copy younger than 24 h of) bulk datasets.

    Returns (report, details, tables). If a download or its validation fails, the newest valid stored
    copy is used instead and marked: ``source`` "older stored copy", ``stale`` true, ``failure`` with the
    reason, and its retrieval time and age. Without any valid copy ``source`` is "unavailable"."""
    reports, details, tables = [], [], {}
    for dataset in datasets:
        if not refresh:
            table, retrieval, skipped = usable_bulk(store, authority, dataset)
            if retrieval is not None and not skipped and _age_hours(retrieval.retrieved_at) < BULK_MAX_AGE_HOURS:
                details.append(_used(dataset, table, retrieval, "stored copy"))
                tables[dataset] = table
                continue
        report, outcomes = _collect(store, connector, [connector.bulk(dataset)], authority, args, limit=1)
        reports.append(report)
        parts = outcomes[0].parts
        part = next((p for p in parts if p["record_kind"] == "bulk-zip" and p.get("retrieval_id")), None)
        failure = "; ".join(p["error"] for p in parts if p.get("status") == "failed" and p.get("error")) or None
        if part is not None and failure is None:
            try:
                table, retrieval = bulk_table(store, authority, dataset, retrieval_id=part["retrieval_id"])
            except ValueError as error:
                failure = f"downloaded file is invalid: {error}"
            else:
                old, old_retrieval = previous_bulk(store, authority, dataset, retrieval.sha256)
                details.append(_used(dataset, table, retrieval, "downloaded", change={
                    **fara.diff_tables(old, table), "compared_with": old_retrieval.sha256 if old_retrieval else None,
                    "same_bytes_as_before": part["status"] == "already_stored"}))
                tables[dataset] = table
                continue
        failure = failure or "download failed"
        table, retrieval, _ = usable_bulk(store, authority, dataset)
        if table is None:
            details.append({"dataset": dataset, "source": "unavailable", "failure": failure,
                            **({"invalid_original": part["retrieval_id"]} if part else {})})
            continue
        details.append(_used(dataset, table, retrieval, "older stored copy", stale=True, failure=failure,
                             **({"invalid_original": part["retrieval_id"]} if part else {})))
        tables[dataset] = table
    merged = _merge(reports, fara.PROVIDER, []) if reports else None
    return merged, details, tables


def bulk_warnings(details: list[dict], tables: dict, query: str | None = None) -> tuple[list[str], list[dict]]:
    """Warnings about stale or missing datasets and about records that could not be searched.

    Rows with a different field count stay unchanged in the stored original but are not split into
    columns, so a structured search cannot see them; for each dataset the number of such rows, and in
    how many of them the search term occurs as plain text, is reported."""
    warnings, coverage = [], []
    for d in details:
        if d["source"] == "older stored copy":
            warnings.append(f"FARA {d['dataset']}: refresh failed ({d['failure']}); using the stored copy retrieved "
                            f"{d['retrieved_at']} ({d['age_hours']} h old, sha256 {d['sha256'][:16]}...). "
                            "Newer registrations may be missing.")
        elif d["source"] == "unavailable":
            warnings.append(f"FARA {d['dataset']}: not available ({d['failure']}) and no valid stored copy; "
                            "this dataset was not searched.")
    wanted = " ".join((query or "").split()).casefold()
    for dataset, table in tables.items():
        if not table.malformed:
            continue
        retrieval_id = next((d["retrieval_id"] for d in details if d["dataset"] == dataset and d.get("retrieval_id")),
                            None)
        rows = [n for n, _ in table.malformed]
        in_raw = [n for n, values in table.malformed if wanted and wanted in " ".join(values).casefold()]
        coverage.append({"dataset": dataset, "unsearched_rows": len(rows), "row_numbers": rows[:50],
                         "query_in_unsearched_rows": in_raw[:50], "original": retrieval_id})
        warnings.append(f"FARA {dataset}: {len(rows)} record(s) could not be split into columns and were not "
                        f"searched (CSV rows {', '.join(map(str, rows[:5]))}{', ...' if len(rows) > 5 else ''}); "
                        f"they are kept unchanged in the stored original {str(retrieval_id)[:12]}. "
                        + (f"The search term occurs as text in {len(in_raw)} of them (rows "
                           f"{', '.join(map(str, in_raw[:5]))}); check the original. " if in_raw else "")
                        + "No hit is not proof that no such record exists.")
    return warnings, coverage


def run_fara(args, fetcher_factory, store_factory, authority) -> int:
    connector = fara.FARAConnector(fetcher_factory(fara.policy(args.max_mb * 1024 * 1024)))
    store = store_factory(args)
    if args.action == "bulk":
        datasets = args.dataset or ["registrants"]
        merged, details, tables = fara_bulk(connector, store, authority, args, datasets)
        warnings, coverage = bulk_warnings(details, tables)
        if args.json:
            print(json.dumps({"report": merged, "datasets": details, "coverage": coverage, "warnings": warnings},
                             indent=2, ensure_ascii=False))
        else:
            print_acquire(merged)
            for d in details:
                print(f"  {d['dataset']}: {d['source']}" + (
                    f", {d['rows']:,} rows, encoding {d['encoding']}, last modified {d['last_modified']}, "
                    f"retrieved {d['retrieved_at']}" if d.get("rows") is not None else "")
                    + (f"; change: {d['change']}" if d.get("change") else ""))
            for warning in warnings:
                print(f"  WARNING: {warning}")
        bad = sum(1 for d in details if d.get("failure"))
        return FAILED if bad == len(details) else PARTIAL if bad else OK
    if args.action == "list":
        if args.status == "new":
            path = fara.new_path(args.date_from, args.date_to)
            record_id = f"new/{args.date_from}/{args.date_to}"
        else:
            path = f"Registrants/json/{args.status.capitalize()}"
            record_id = args.status
        item = Discovered(fara.PROVIDER, record_id, f"FARA registrants ({record_id})", fara.API + path, {},
                          (Part(f"registrants-list", fara.API + path, description="registrant list"),),
                          {"list": args.status})
        report, outcomes = _collect(store, connector, [item], authority, args, limit=1)
        stored = next((p for p in outcomes[0].parts if p.get("retrieval_id")), None)
        if stored:
            retrieval, content = store.read(stored["retrieval_id"], authority=authority,
                                            current=RESTRICTIONS[fara.PROVIDER])
            listed = fara.rows(content, retrieval.content_type, "registrant list")
            report["notes"] = [f"{len(listed)} registrants listed"] + [
                f"{r.get('Registration_Number') or r.get('REGISTRATION_x0020_NUMBER')}: "
                f"{r.get('Name') or r.get('NAME')}" for r in listed[:args.max_results]]
        _emit(args, report)
        return _exit(report, 1)
    bulk_used, bulk_warn = [], []
    if args.action == "search" or (args.action == "acquire" and not args.registration_number):
        _, details, tables = fara_bulk(connector, store, authority, args, ["registrants", "foreign-principals"],
                                       refresh=args.refresh_bulk)
        registrants, principals = tables.get("registrants"), tables.get("foreign-principals")
        bulk_warn, coverage = bulk_warnings(details, tables, args.query)
        bulk_used = [{k: d.get(k) for k in ("dataset", "source", "retrieval_id", "sha256", "retrieved_at",
                                            "age_hours", "rows", "malformed_rows", "stale", "failure") if k in d}
                     for d in details]
        degraded = any(d.get("failure") for d in details)
        if registrants is None:
            message = "FARA: the registrants bulk dataset could not be obtained; see 'lobby fara bulk'."
            print(json.dumps({"provider": "fara", "status": "failed", "message": message, "datasets": bulk_used,
                              "warnings": bulk_warn}, indent=2, ensure_ascii=False) if args.json else message)
            for warning in [] if args.json else bulk_warn:
                print(f"  WARNING: {warning}")
            return FAILED
        hits = fara.search_tables(args.query, registrants, principals,
                                  limit=args.max_results if args.action == "search" else args.max_documents)
        basis = "; ".join(f"{d['dataset']} sha256 {d['sha256'][:16]}... retrieved {d['retrieved_at']} ({d['source']})"
                          for d in details if d.get("sha256"))
        note = (f"Local search in the official FARA bulk datasets ({basis}); the FARA API has no name search. "
                "A registration is not a finding of unlawful conduct.")
        if args.action == "search":
            if args.json:
                print(json.dumps({"provider": "fara", "status": "partial" if degraded else "ok", "note": note,
                                  "datasets": bulk_used, "coverage": coverage, "warnings": bulk_warn,
                                  "results": hits}, indent=2, ensure_ascii=False))
            else:
                print(f"{LABELS['fara']}: {len(hits)} registration(s) for \"{args.query}\"")
                for h in hits:
                    state = f"terminated {h['termination_date']}" if h["termination_date"] else "active"
                    print(f"  {h['registration_number']:>6}  {h['registration_date']}  {state:<22} {h['registrant']}"
                          f"  [{h['matched']}]")
                    for fp in h["foreign_principals"][:3]:
                        print(f"          foreign principal: {fp['name']} ({fp['country']})")
                for warning in bulk_warn:
                    print(f"  WARNING: {warning}")
                print(f"  note: {note}")
            return PARTIAL if degraded else OK if hits else NOTHING
        numbers = [(h["registration_number"], h["registrant"]) for h in hits]
    else:
        numbers = [(fara.registration_number(args.registration_number), None)]
    reports = []
    for number, name in numbers[:args.max_documents]:
        report, outcomes = _collect(store, connector, [connector.registration(number, name=name)], authority, args,
                                    limit=1)
        reports.append(report)
        regdocs = next((p for p in outcomes[0].parts if p["record_kind"] == "regdocs" and p.get("retrieval_id")), None)
        if regdocs and args.pdf:
            retrieval, content = store.read(regdocs["retrieval_id"], authority=authority,
                                            current=RESTRICTIONS[fara.PROVIDER])
            try:
                docs = connector.documents(number, fara.rows(content, retrieval.content_type, "RegDocs"),
                                           limit=args.pdf)
            except InvalidResponse:
                docs = []
            if docs:
                reports.append(_collect(store, connector, docs, authority, args, limit=len(docs))[0])
    merged = _merge(reports, fara.PROVIDER, list(connector.stats) + bulk_warn)
    if bulk_used:
        merged["bulk_datasets"] = bulk_used
    _emit(args, merged)
    code = _exit(merged, merged["discovered"])
    return PARTIAL if code in (OK, NOTHING) and any(d.get("failure") for d in bulk_used) else code


def run(args, *, fetcher_factory, store_factory, authority) -> int:
    runner = {"de": run_de, "us": run_us, "fara": run_fara}[args.register]
    try:
        if args.action in ("search", "acquire") and getattr(args, "query", None) is None and not (
                getattr(args, "number", None) or getattr(args, "filing_id", None)
                or getattr(args, "registration_number", None)):
            raise ValueError("give a search term or an identifier")
        return runner(args, fetcher_factory, store_factory, authority)
    except ValueError as error:
        print(f"lobby {args.register}: {error}")
        return USAGE
    except (FetchError, InvalidResponse, StoreError) as error:
        message = _failure(error, LABELS[args.register])
        if isinstance(error, FetchError) and error.status == 401:
            message += {"de": " - check LOBBYREGISTER_API_KEY", "us": " - check LDA_API_KEY"}.get(args.register, "")
        print(json.dumps({"command": f"lobby {args.register}", "status": "failed", "message": message})
              if args.json else message)
        return FAILED


def add_parsers(sub, common):
    p = sub.add_parser("lobby", help="official lobbying and foreign-agent registers (DE Lobbyregister, US LDA, FARA)")
    registers = p.add_subparsers(dest="register", required=True)

    de = registers.add_parser("de", help="Lobbyregister des Deutschen Bundestages (needs LOBBYREGISTER_API_KEY)")
    de.add_argument("action", choices=("search", "acquire"))
    de.add_argument("query", nargs="?", help="free-text search term")
    de.add_argument("--number", help="register number, e.g. R001234 (acquire)")
    de.add_argument("--versions", type=int, default=1, choices=range(0, 21), metavar="N",
                    help="also store up to N earlier published versions per entry (default 1)")
    de.add_argument("--documents", type=int, default=0, choices=range(0, 21), metavar="N",
                    help="also store up to N referenced supplementary documents per entry (default 0)")
    de.add_argument("--pdf", action="store_true", help="also store the official PDF of the entry")
    _limits(de, 5)
    common(de)

    us = registers.add_parser("us", help="U.S. Lobbying Disclosure Act filings (LDA.gov; optional LDA_API_KEY)")
    us.add_argument("action", choices=("search", "acquire"))
    us.add_argument("query", nargs="?", help="name of a registrant, client or lobbyist")
    us.add_argument("--kind", choices=tuple(lda.NAME_FILTERS), help="search: only this record type")
    us.add_argument("--role", choices=("client", "registrant", "lobbyist"), default="client",
                    help="acquire: match the name as client (default), registrant or lobbyist")
    us.add_argument("--filing-id", help="acquire one filing by its UUID")
    us.add_argument("--contributions", action="store_true", help="acquire LD-203 contribution reports instead")
    us.add_argument("--year", type=int, help="filing year")
    us.add_argument("--period", choices=lda.PERIODS, help="filing period")
    us.add_argument("--type", help="filing type code, e.g. RR (LD-1), Q2 (LD-2), 2A (amendment)")
    us.add_argument("--no-parties", dest="parties", action="store_false",
                    help="do not store the registrant and client records of acquired filings")
    _limits(us, 10)
    common(us)

    fa = registers.add_parser("fara", help="U.S. Foreign Agents Registration Act (FARA eFile API and bulk data)")
    fa.add_argument("action", choices=("search", "acquire", "list", "bulk"))
    fa.add_argument("query", nargs="?", help="search/acquire: registrant or foreign principal name (local search)")
    fa.add_argument("--registration-number", help="acquire one registration")
    fa.add_argument("--pdf", type=int, default=1, choices=range(0, 21), metavar="N",
                    help="acquire: newest N filing PDFs per registration (default 1)")
    fa.add_argument("--dataset", action="append", choices=tuple(fara.DATASETS), help="bulk: dataset (repeatable)")
    fa.add_argument("--status", choices=("active", "terminated", "new"), default="active", help="list: which list")
    fa.add_argument("--from", dest="date_from", help="list --status new: from date MM-DD-YYYY")
    fa.add_argument("--to", dest="date_to", help="list --status new: to date MM-DD-YYYY")
    fa.add_argument("--refresh-bulk", action="store_true",
                    help="search/acquire: download the bulk datasets even if a stored copy is younger than 24 h")
    _limits(fa, 3)
    common(fa)


def _limits(p, default_documents):
    p.add_argument("--max-results", type=int, default=20, choices=range(1, 201), metavar="N",
                   help="search: results listed (default 20)")
    p.add_argument("--max-documents", type=int, default=default_documents, choices=range(1, 101), metavar="N",
                   help=f"acquire: hard limit of records acquired (default {default_documents})")
    p.add_argument("--refresh", action="store_true", help="acquire: fetch again even if stored and unchanged")

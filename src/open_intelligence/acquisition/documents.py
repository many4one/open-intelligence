"""Commands ``dip`` and ``caselaw``: search official document sources and store originals.

Each positional term is searched as a phrase; several terms are combined with OR.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re

from open_intelligence.acquisition import caselaw, dip, fara, lda, lobbyregister
from open_intelligence.acquisition.collect import Outcome, collect, store_fetched
from open_intelligence.acquisition.common import InvalidResponse, public_restrictions
from open_intelligence.acquisition.http import FetchError
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE

TOC_MAX_AGE = timedelta(hours=24)
RESTRICTIONS = {dip.PROVIDER: public_restrictions(), caselaw.NEURIS: public_restrictions(),
                caselaw.RII: public_restrictions(), lobbyregister.PROVIDER: public_restrictions(),
                lda.PROVIDER: public_restrictions(), fara.PROVIDER: public_restrictions()}
LABELS = {dip.PROVIDER: "Bundestag DIP", caselaw.NEURIS: "Rechtsinformationsportal des Bundes (NeuRIS)",
          caselaw.RII: "Rechtsprechung im Internet", lobbyregister.PROVIDER: "Lobbyregister des Deutschen Bundestages",
          lda.PROVIDER: "U.S. Lobbying Disclosure Act (LDA.gov)", fara.PROVIDER: "U.S. FARA eFile"}
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(value: str | None, name: str) -> str | None:
    if value and not _DATE.match(value):
        raise ValueError(f"{name} must be a date like 2024-01-31")
    return value


def phrases(terms) -> list[str]:
    return [t.strip().strip('"').strip() for t in terms or [] if t.strip().strip('"').strip()]


def _failure(error: Exception, label: str) -> str:
    if isinstance(error, FetchError):
        hint = ""
        if error.status == 401:
            hint = " - check DIP_API_KEY"
        elif error.kind.value == "unavailable" and "rechtsprechung-im-internet" in error.url:
            hint = (" - the site refuses connections from many cloud networks; run from another network "
                    "or use --source neuris")
        return f"{label}: {error.kind.value} ({error.detail}){hint}"
    return f"{label}: {error}"


def _dip_connector(args, fetcher_factory):
    return dip.DIPConnector(fetcher_factory(dip.policy(args.max_mb * 1024 * 1024)), dip.api_key())


def discover_dip(args, connector):
    if args.number:
        return connector.by_number(args.number, kind=args.kind, pdf=not args.no_pdf)
    terms = phrases(args.terms)
    if not terms:
        raise ValueError("give at least one search term or --number")
    return connector.search(terms, date_from=_date(args.date_from, "--from"), date_to=_date(args.date_to, "--to"),
                            updated_since=args.updated_since, periods=tuple(args.period or ()),
                            doc_types=tuple(args.type or ()), procedures=not args.no_procedures,
                            max_results=args.max_results if args.action == "search" else args.max_documents,
                            procedure_documents=args.procedure_documents,
                            pdf=not args.no_pdf)


def rii_toc(connector, store, authority, refresh: bool) -> tuple[list[dict], str]:
    """The official table of contents, re-used from the store for 24 hours (verified on read)."""
    if store is not None and not refresh:
        cached = store.latest(caselaw.RII, "toc", "rii-toc.xml", authority=authority)
        if cached is not None and datetime.now(timezone.utc) - datetime.fromisoformat(cached.retrieved_at) < TOC_MAX_AGE:
            _, content = store.read(cached.retrieval_id, authority=authority)
            return caselaw.parse_toc(content), f"stored table of contents retrieved {cached.retrieved_at}"
    fetched = connector.fetch_toc()
    entries = caselaw.parse_toc(fetched.body)
    if store is not None:
        store_fetched(store, fetched, provider=caselaw.RII, record_kind="toc", record_id="rii-toc.xml",
                      metadata={"description": "official table of contents of rechtsprechung-im-internet.de",
                                "entries": len(entries)}, terms=caselaw.TERMS[caselaw.RII],
                      restrictions=RESTRICTIONS[caselaw.RII], authority=authority)
    return entries, f"table of contents retrieved {fetched.retrieved_at}"


def discover_caselaw(args, connector, store, authority):
    terms = phrases(args.terms)
    date_from, date_to = _date(args.date_from, "--from"), _date(args.date_to, "--to")
    limit = args.max_results if args.action == "search" else args.max_documents
    if args.source == caselaw.NEURIS:
        found, seen = [], set()
        for term in terms or [None]:
            for item in connector.search(f'"{term}"' if term else None, court=args.court, date_from=date_from,
                                         date_to=date_to, file_number=args.file_number, doc_type=args.type,
                                         max_results=limit):
                if item.record_id not in seen:
                    seen.add(item.record_id)
                    found.append(item)
        found.sort(key=lambda i: (i.dates.get("decision_date") or "", i.record_id), reverse=True)
        return found[:limit], terms, ()
    if not (args.court or args.file_number or date_from or date_to):
        raise ValueError("rechtsprechung-im-internet.de has no keyword search: narrow the candidates with "
                         "--court, --from/--to or --file-number (terms are then matched locally)")
    entries, note = rii_toc(connector, store, authority, args.refresh_toc)
    chosen = caselaw.select(entries, court=args.court, date_from=date_from, date_to=date_to,
                            file_number=args.file_number)
    connector.stats.append(f"{note}: {len(entries)} entries, {len(chosen)} match court/date/file number")
    scan = chosen[:args.max_scan] if terms else chosen[:limit]
    if terms and len(chosen) > len(scan):
        connector.stats.append(f"only the {len(scan)} newest candidates are scanned for the terms (--max-scan)")
    return [connector.discovered(e) for e in scan], terms, tuple(terms)


def search_report(provider, items, notes) -> dict:
    return {"provider": provider, "label": LABELS[provider], "found": len(items), "notes": notes,
            "documents": [{"record_id": i.record_id, "title": i.title, "dates": i.dates, "link": i.link,
                           "metadata": i.metadata, "provider_matches": list(i.provider_matches)} for i in items]}


def print_search(report):
    print(f"{report['label']}: {report['found']} document(s)")
    for d in report["documents"]:
        m = d["metadata"]
        date = next(iter(d["dates"].values()), "")
        kind = m.get("document_type") or m.get("decision_type") or ""
        number = m.get("document_number") if report["provider"] == dip.PROVIDER else \
            "; ".join(m.get("file_numbers") or [])
        print(f"  {date:<10} {kind[:22]:<22} {number or '':<16} {d['title'][:110]}")
        print(f"             {d['link']}")
        for snippet in d["provider_matches"][:1]:
            print(f"             match: {snippet[:160]}")
    for note in report["notes"]:
        print(f"  note: {note}")
    if report["found"]:
        print("  Nothing downloaded yet. Use 'acquire' with the same arguments to store the originals.")


def acquire_report(provider, outcomes: list[Outcome], notes, discovered: int) -> dict:
    counts = {s: sum(1 for o in outcomes if o.status == s)
              for s in ("stored", "already_stored", "unchanged", "partial", "failed", "not_matching")}
    parts = [p for o in outcomes for p in o.parts]
    return {"provider": provider, "label": LABELS[provider], "discovered": discovered, "processed": len(outcomes),
            "documents": counts, "parts": {s: sum(1 for p in parts if p["status"] == s)
                                           for s in ("stored", "already_stored", "unchanged", "failed")},
            "notes": notes, "items": [o.as_dict() for o in outcomes]}


def print_acquire(report):
    print(f"{report['label']}: {report['discovered']} discovered, {report['processed']} processed")
    state = {"stored": "STORED", "already_stored": "ALREADY STORED (identical bytes; retrieval recorded)",
             "unchanged": "UNCHANGED (stored before, not fetched again)", "partial": "PARTIAL",
             "failed": "FAILED", "not_matching": "NO TERM IN TEXT (not stored)"}
    for item in report["items"]:
        date = next(iter(item["dates"].values()), "")
        print(f"  {state[item['status']]}: {date} {item['title'][:100]}")
        print(f"      {item['link']}")
        if item["matches"]:
            print("      terms: " + ", ".join(f"{k} x{v}" for k, v in item["matches"].items()))
        for p in item["parts"]:
            if p["status"] == "failed":
                print(f"      not stored: {p['error']}")
            else:
                print(f"      {p['record_kind']:<22} {p['status']:<15} id {p['retrieval_id'][:12]}  "
                      f"{p['byte_length']:>10,} bytes  sha256 {p['sha256'][:16]}..."
                      + ("  [replaced a stored copy that had failed verification]" if p.get("repaired") else ""))
        for limitation in item["limitations"]:
            print(f"      limitation: {limitation}")
    d, p = report["documents"], report["parts"]
    print(f"Result: {d['stored']} new, {d['already_stored']} re-retrieved with identical bytes, {d['unchanged']} "
          f"unchanged, {d['partial']} partial, {d['failed']} failed"
          + (f", {d['not_matching']} without the terms" if d["not_matching"] else "")
          + f"; parts: {p['stored']} stored, {p['already_stored'] + p['unchanged']} not duplicated")
    for note in report["notes"]:
        print(f"  note: {note}")


def run(args, *, fetcher_factory, store_factory, authority) -> int:
    command = args.command
    try:
        if command == "dip":
            connector = _dip_connector(args, fetcher_factory)
            store = store_factory(args) if args.action == "acquire" else None
            items, keywords, required = discover_dip(args, connector), phrases(args.terms), ()
            notes = dip.describe_stats(connector.stats)
            provider = dip.PROVIDER
        else:
            provider = args.source
            factory = caselaw.NeurisConnector if provider == caselaw.NEURIS else caselaw.RIIConnector
            policy = caselaw.neuris_policy() if provider == caselaw.NEURIS else caselaw.rii_policy()
            connector = factory(fetcher_factory(policy))
            store = store_factory(args) if args.action == "acquire" or provider == caselaw.RII else None
            items, keywords, required = discover_caselaw(args, connector, store, authority)
            notes = list(connector.stats)
    except ValueError as error:
        print(f"{command}: {error}")
        return USAGE
    except (FetchError, InvalidResponse) as error:
        message = _failure(error, LABELS.get(getattr(args, "source", None) or dip.PROVIDER, command))
        print(json.dumps({"command": command, "status": "failed", "message": message}) if args.json else message)
        return FAILED
    if args.action == "search":
        report = search_report(provider, items, notes)
        print(json.dumps(report, indent=2, ensure_ascii=False)) if args.json else print_search(report)
        return OK if items else NOTHING
    outcomes = collect(store, connector, items, authority=authority, restrictions=RESTRICTIONS[provider],
                       keywords=tuple(keywords), required_terms=required, refresh=args.refresh,
                       max_documents=args.max_documents + (getattr(args, "procedure_documents", 0)
                                                           if command == "dip" and not args.number else 0))
    report = acquire_report(provider, outcomes, notes, len(items))
    print(json.dumps(report, indent=2, ensure_ascii=False)) if args.json else print_acquire(report)
    if not items:
        return NOTHING
    d = report["documents"]
    good = d["stored"] + d["already_stored"] + d["unchanged"] + d["partial"]
    return OK if good and not (d["failed"] or d["partial"]) else PARTIAL if good else \
        NOTHING if not d["failed"] else FAILED


def add_parsers(sub, common):
    p = sub.add_parser("dip", help="search Bundestag DIP and store parliamentary documents (needs DIP_API_KEY)")
    p.add_argument("action", choices=("search", "acquire"))
    p.add_argument("terms", nargs="*", help="title search terms (each a phrase; several = OR)")
    p.add_argument("--number", help="exact document number instead of terms, e.g. 20/1234")
    p.add_argument("--kind", choices=tuple(dip.KINDS), default="drucksache", help="with --number")
    p.add_argument("--from", dest="date_from", help="document date from (YYYY-MM-DD)")
    p.add_argument("--to", dest="date_to", help="document date to (YYYY-MM-DD)")
    p.add_argument("--updated-since", help="only documents updated since this time (ISO 8601), for incremental runs")
    p.add_argument("--period", type=int, action="append", help="parliamentary term (repeatable)")
    p.add_argument("--type", action="append", help="Drucksache type, e.g. 'Kleine Anfrage' (repeatable)")
    p.add_argument("--no-procedures", action="store_true",
                   help="do not add documents of procedures (Vorgänge) whose title matches")
    p.add_argument("--procedure-documents", type=int, default=10, choices=range(0, 51), metavar="N",
                   help="separate limit for documents added from matching procedures (default 10)")
    p.add_argument("--no-pdf", action="store_true", help="store metadata and DIP text only")
    _limits(p)
    common(p)

    p = sub.add_parser("caselaw", help="search official federal court decisions and store the originals")
    p.add_argument("action", choices=("search", "acquire"))
    p.add_argument("terms", nargs="*", help="search terms (each a phrase; several = OR)")
    p.add_argument("--source", choices=(caselaw.NEURIS, caselaw.RII), default=caselaw.NEURIS,
                   help="neuris: rechtsinformationen.bund.de API (default); rii: rechtsprechung-im-internet.de")
    p.add_argument("--court", help="e.g. BFH, BGH, 'BGH 1. Strafsenat'")
    p.add_argument("--from", dest="date_from", help="decision date from (YYYY-MM-DD)")
    p.add_argument("--to", dest="date_to", help="decision date to (YYYY-MM-DD)")
    p.add_argument("--file-number", help="Aktenzeichen, e.g. 'I R 88/13'")
    p.add_argument("--type", help="neuris: decision type, e.g. Urteil or Beschluss")
    p.add_argument("--max-scan", type=int, default=50, choices=range(1, 1001), metavar="N",
                   help="rii with terms: newest candidates downloaded and checked locally (default 50)")
    p.add_argument("--refresh-toc", action="store_true", help="rii: download the table of contents again now")
    _limits(p, default_documents=10)
    common(p)


def _limits(p, default_documents=30):
    p.add_argument("--max-results", type=int, default=30, choices=range(1, 201), metavar="N",
                   help="search: documents listed (default 30)")
    p.add_argument("--max-documents", type=int, default=default_documents, choices=range(1, 201), metavar="N",
                   help=f"acquire: hard limit of documents processed (default {default_documents}, max 200)")
    p.add_argument("--refresh", action="store_true", help="acquire: fetch again even if stored and unchanged")

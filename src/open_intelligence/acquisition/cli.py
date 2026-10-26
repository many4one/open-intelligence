"""Commands: research, acquire, originals, dip, caselaw, lobby, workspace.

Scope: without ``--workspace`` a command works in the PUBLIC area (store root), which
only accepts the trusted public sources below. With ``--workspace`` it works in that
private workspace: downloads and imports are stored there, and only that workspace
and PUBLIC can be read. ``--workspace`` selects a workspace that the operator created
with ``workspace create``; it is not authentication (see ``data/scope.py``).

Exit codes: 0 success, 1 nothing found / no matching filings, 2 usage,
configuration or authorization error, 3 partial success, 4 failed (nothing
committed), 5 integrity verification failed.
"""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import mimetypes
import os
from pathlib import Path
import sys
import uuid

from open_intelligence.acquisition import caselaw, dip, documents, fara, gleif, lda, lobby, lobbyregister, sec
from open_intelligence.acquisition.common import (
    LOCAL_FILE, RESEARCH_PURPOSE, Download, InvalidResponse, SearchResult, private_file_restrictions,
    public_restrictions,
)
from open_intelligence.acquisition.http import FailureKind, FetchError, Fetcher
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import (
    OperatorAuthority, OriginalRecord, OriginalStore, StoreError,
)
from open_intelligence.data.scope import ScopeContext, ScopeError, WorkspaceRegistry, is_private

COMMANDS = ("research", "acquire", "originals", "dip", "caselaw", "lobby", "workspace")
OK, NOTHING, USAGE, PARTIAL, FAILED, INTEGRITY = 0, 1, 2, 3, 4, 5
NAME_LIST_MAX_AGE = timedelta(hours=24)
TRUSTED_RESTRICTIONS = {gleif.PROVIDER: public_restrictions(), sec.PROVIDER: public_restrictions(),
                        **documents.RESTRICTIONS}
TERMS = {gleif.PROVIDER: gleif.TERMS, sec.PROVIDER: sec.TERMS, dip.PROVIDER: dip.TERMS, **caselaw.TERMS,
         lobbyregister.PROVIDER: lobbyregister.TERMS, lda.PROVIDER: lda.TERMS, fara.PROVIDER: fara.TERMS}
PROVIDER_NAMES = {gleif.PROVIDER: "GLEIF", sec.PROVIDER: "SEC EDGAR", **documents.LABELS}
# The only providers that may write into the PUBLIC area.
PUBLIC_PROVIDERS = frozenset(TRUSTED_RESTRICTIONS)


def context(store, workspace: str | None) -> ScopeContext:
    """The trusted scope context of one CLI invocation. An empty or blank workspace
    reference is an error, never a silent fallback to the public area."""
    if workspace is not None:
        return ScopeContext.workspace(store, workspace, public_providers=PUBLIC_PROVIDERS)
    return ScopeContext.public(store, public_providers=PUBLIC_PROVIDERS)


def current_restrictions(retrieval):
    """Current trusted restrictions of a stored retrieval (None = none configured). For a
    file the operator imported into a workspace, the restrictions set at import are the
    operator's decision; they can only narrow what the operator authority permits."""
    if retrieval.provider == LOCAL_FILE and is_private(retrieval.scope):
        return retrieval.restrictions
    return TRUSTED_RESTRICTIONS.get(retrieval.provider)

# Fetchers are built here so tests can substitute a transport.
TRANSPORT = None


def _fetcher(policy):
    return Fetcher(policy) if TRANSPORT is None else Fetcher(policy, transport=TRANSPORT,
                                                              sleep=lambda s: None)


def _authority(actor: str) -> OperatorAuthority:
    return OperatorAuthority(actor.strip(), RESEARCH_PURPOSE,
                             frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE}),
                             "explicit local CLI operator invocation")


def _sec_connector(args) -> sec.SECConnector:
    agent = args.sec_user_agent or os.environ.get("OI_SEC_USER_AGENT")
    return sec.SECConnector(_fetcher(sec.policy(args.max_mb * 1024 * 1024)), agent)


def describe_failure(error: Exception, subject: str) -> tuple[str, str]:
    """Map a failure to (status, user message)."""
    if isinstance(error, FetchError):
        if error.kind is FailureKind.NOT_FOUND:
            return "not_found", f"{subject}: not found at the provider ({error.detail})"
        if error.kind is FailureKind.FORBIDDEN:
            return "blocked", (f"{subject}: request refused by the provider ({error.detail}). For SEC this "
                               "usually means the User-Agent was rejected or access is blocked under fair-access rules.")
        if error.kind is FailureKind.RATE_LIMITED:
            return "rate_limited", f"{subject}: rate-limited by the provider ({error.detail}); try again later"
        if error.kind is FailureKind.UNAVAILABLE:
            return "provider_unavailable", f"{subject}: provider temporarily unavailable ({error.detail})"
        if error.kind in (FailureKind.BLOCKED_DESTINATION, FailureKind.UNSAFE_REDIRECT,
                          FailureKind.TOO_MANY_REDIRECTS):
            return "download_blocked", f"{subject}: download blocked for safety ({error.detail})"
        return "download_failed", f"{subject}: download failed ({error.kind.value}: {error.detail})"
    if isinstance(error, InvalidResponse):
        return "invalid_response", f"{subject}: provider answered in an unexpected format ({error})"
    if isinstance(error, StoreError):
        if error.code == "integrity_failed":
            return "integrity_failed", f"{subject}: stored original failed integrity verification"
        return "storage_failed", f"{subject}: storage failed ({error})"
    return "failed", f"{subject}: failed ({type(error).__name__})"


def _store(store: OriginalStore, download: Download, provider: str, authority) -> dict:
    fetched = download.fetched
    metadata = dict(download.metadata)
    metadata.update({"terms": TERMS[provider], "fetch_attempts": fetched.attempts,
                     "redirects": list(fetched.redirects), "response_headers": fetched.headers})
    result = store.put(OriginalRecord(fetched.body, provider, download.record_kind, download.record_id,
                                      fetched.requested_url, fetched.final_url, fetched.retrieved_at,
                                      fetched.content_type, fetched.status, metadata),
                       restrictions=TRUSTED_RESTRICTIONS[provider], authority=authority)
    r = result.retrieval
    return {"status": "already_stored" if result.already_stored else "stored",
            "repaired": result.repaired, "retrieval_id": r.retrieval_id, "record_kind": r.record_kind,
            "record_id": r.record_id, "sha256": r.sha256, "byte_length": r.byte_length,
            "source_url": r.source_url}


# -- research --------------------------------------------------------------

def _sec_name_list(connector, store, authority, refresh) -> tuple[bytes, str]:
    """Official name list, cached in the store for 24 hours (verified on read)."""
    if store is not None and not refresh:
        cached = store.latest(sec.PROVIDER, "cik-lookup-data", "all", authority=authority)
        if cached is not None:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(cached.retrieved_at)
            if age < NAME_LIST_MAX_AGE:
                _, content = store.read(cached.retrieval_id, authority=authority,
                                        current=TRUSTED_RESTRICTIONS[sec.PROVIDER])
                return content, f" (stored copy retrieved {cached.retrieved_at})"
    fetched = connector.fetch_name_list()
    if store is not None:
        _store(store, Download(fetched, "cik-lookup-data", "all", {"description": "official EDGAR name/CIK list"}),
               sec.PROVIDER, authority)
    return fetched.body, f" (retrieved {fetched.retrieved_at})"


def _search_provider(provider, args, store, authority) -> dict:
    label = PROVIDER_NAMES[provider]
    try:
        if provider == gleif.PROVIDER:
            connector = gleif.GLEIFConnector(_fetcher(gleif.policy()))
            if args.lei:
                candidate, download = connector.lookup(args.lei)
                found = SearchResult(provider, args.lei, (candidate,), 1, "GLEIF API, exact LEI lookup")
            else:
                found = connector.search(args.name, max_results=args.max_results)
        else:
            connector = _sec_connector(args)
            if args.cik:
                candidate, download, submissions = connector.lookup(args.cik)
                listed, total = sec.filings(submissions, candidate.identifier, forms=tuple(args.form or ()),
                                            limit=args.max_results)
                found = SearchResult(provider, args.cik, (candidate,), 1, "SEC EDGAR submissions API, exact CIK lookup",
                                     (f"{total} recent filings listed by SEC",))
                return {"provider": provider, "label": label, **_result_fields(found),
                        "filings": [{"form": f.form, "filing_date": f.filing_date, "accession": f.accession,
                                     "document": f.document, "url": f.url} for f in listed]}
            lookup, note = _sec_name_list(connector, store, authority, args.refresh_name_list)
            found = connector.search(args.name, lookup, max_results=args.max_results, source_note=note)
    except ValueError as error:
        return {"provider": provider, "label": label, "status": "usage_error", "message": str(error)}
    except (FetchError, InvalidResponse, StoreError) as error:
        status, message = describe_failure(error, label)
        if status == "not_found" and (args.lei or args.cik):
            status, message = "no_match", f"{label}: no company with identifier {args.lei or args.cik}"
        return {"provider": provider, "label": label, "status": status, "message": message}
    return {"provider": provider, "label": label, **_result_fields(found)}


def _result_fields(found: SearchResult) -> dict:
    count = len(found.candidates)
    status = "no_match" if count == 0 else "single_candidate" if count == 1 and found.total == 1 else "multiple_candidates"
    return {"status": status, "query": found.query, "method": found.method, "total": found.total,
            "notes": list(found.notes),
            "candidates": [{"id_type": c.id_type, "identifier": c.identifier, "name": c.name,
                            "details": c.details, "matched_names": list(c.matched_names)} for c in found.candidates]}


def _print_research(item, actor):
    label = item["label"]
    status = item["status"]
    if status in ("usage_error",) or "candidates" not in item:
        print(f"{label}: {item['message']}")
        return
    headline = {"no_match": "no company found", "single_candidate": "1 candidate found",
                "multiple_candidates": f"{len(item['candidates'])} candidates found (several possible companies; choose one)"}[status]
    print(f"{label}: {headline} for \"{item['query']}\" [{item['method']}]")
    for index, c in enumerate(item["candidates"], 1):
        details = ", ".join(f"{k}={v if not isinstance(v, list) else '/'.join(map(str, v))}"
                            for k, v in c["details"].items())
        print(f"  {index:>2}. {c['name']}  {c['id_type']} {c['identifier']}" + (f"  ({details})" if details else ""))
        extra = [n for n in c["matched_names"] if n != c["name"]]
        if extra:
            print(f"      also listed as: {'; '.join(extra)}")
    for f in item.get("filings", []):
        print(f"      filing {f['filing_date']}  {f['form']:<10} {f['accession']}  {f['document']}")
    for note in item["notes"]:
        print(f"  note: {note}")
    if item["candidates"]:
        source, id_type = ("gleif", "LEI") if item["provider"] == gleif.PROVIDER else ("sec", "CIK")
        print(f"  Nothing downloaded yet. To acquire: open-intelligence acquire {source} <{id_type}> --actor \"{actor}\"")


def research(args) -> int:
    if not args.name and not args.lei and not args.cik:
        raise SystemExit("research needs a company name, --lei or --cik")
    if args.lei and args.cik:
        raise SystemExit("use either --lei or --cik")
    providers = ([gleif.PROVIDER] if args.lei else [sec.PROVIDER] if args.cik
                 else [gleif.PROVIDER, sec.PROVIDER] if args.source == "all" else [args.source])
    if args.lei and args.source == "sec" or args.cik and args.source == "gleif":
        raise SystemExit("--lei applies to GLEIF and --cik to SEC")
    authority = _authority(args.actor)
    store = context(args.store, args.workspace).originals() if sec.PROVIDER in providers and not args.cik else None
    results = [_search_provider(p, args, store, authority) for p in providers]
    if args.json:
        print(json.dumps({"command": "research", "results": results}, indent=2, ensure_ascii=False))
    else:
        for item in results:
            _print_research(item, args.actor)
    found = [r for r in results if r["status"] in ("single_candidate", "multiple_candidates")]
    failed = [r for r in results if r["status"] not in ("single_candidate", "multiple_candidates", "no_match")]
    if any(r["status"] == "usage_error" for r in results):
        return USAGE
    return (OK if found and not failed else PARTIAL if found else FAILED if failed else NOTHING)


# -- acquire -----------------------------------------------------------------

def _acquire_report(provider, company, items, failures, notes, args):
    stored = [i for i in items if i["status"] in ("stored", "already_stored")]
    if failures and stored:
        overall, code = "PARTIAL", PARTIAL
    elif failures:
        overall, code = "FAILED", FAILED
    elif notes.get("no_filings"):
        overall, code = "NO MATCHING FILINGS", NOTHING
    else:
        overall, code = "SUCCESS", OK
    if any(f["status"] == "integrity_failed" for f in failures):
        code = INTEGRITY
    report = {"command": "acquire", "provider": provider, "company": company, "overall": overall,
              "committed": len(stored), "failed": len(failures), "items": items, "failures": failures,
              **{k: v for k, v in notes.items() if k != "no_filings"}}
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return code
    label = PROVIDER_NAMES[provider]
    if company:
        print(f"{label}: {company['name']} ({company['id_type']} {company['identifier']})")
    for line in notes.get("parents", []):
        print(f"  parent ({line['level']}): {line['detail']}")
    if notes.get("no_filings"):
        print(f"  Company found, but no filings match {notes['no_filings']}.")
    for item in items:
        state = "STORED" if item["status"] == "stored" else "ALREADY STORED (identical bytes; new retrieval recorded)"
        if item.get("repaired"):
            state += " [replaced a stored copy that had failed verification]"
        print(f"  {state}: {item['record_kind']} {item['record_id']}")
        print(f"      id {item['retrieval_id'][:12]}  {item['byte_length']:,} bytes  sha256 {item['sha256']}")
    for failure in failures:
        print(f"  NOT STORED: {failure['message']}")
    print(f"Result: {overall} - {len(stored)} original(s) committed to {args.store} ({getattr(args, 'scope_label', 'public')})"
          + (f", {len(failures)} failed" if failures else ""))
    return code


def acquire(args) -> int:
    authority = _authority(args.actor)
    store = context(args.store, args.workspace).originals(max_bytes=args.max_mb * 1024 * 1024)
    items, failures, notes, company = [], [], {}, None

    def keep(download, provider):
        try:
            items.append(_store(store, download, provider, authority))
        except StoreError as error:
            status, message = describe_failure(error, f"{download.record_kind} {download.record_id}")
            failures.append({"status": status, "message": message})

    if args.provider == gleif.PROVIDER:
        connector = gleif.GLEIFConnector(_fetcher(gleif.policy()))
        try:
            result = connector.acquire(args.identifier)
        except ValueError as error:
            print(f"GLEIF: {error}", file=sys.stderr)
            return USAGE
        except (FetchError, InvalidResponse) as error:
            status, message = describe_failure(error, "GLEIF LEI record")
            if status == "not_found":
                status, message = "no_match", f"GLEIF: no company with LEI {args.identifier}"
            failures.append({"status": status, "message": message})
            return _acquire_report(gleif.PROVIDER, None, items, failures, notes, args)
        c = result.candidate
        company = {"name": c.name, "id_type": c.id_type, "identifier": c.identifier, "details": c.details}
        for download in result.downloads:
            keep(download, gleif.PROVIDER)
        notes["parents"] = [{"level": p.level, "outcome": p.outcome, "detail": p.detail, "parent_lei": p.parent_lei}
                            for p in result.parents]
        for what, error in result.failures:
            status, message = describe_failure(error, f"GLEIF {what}")
            failures.append({"status": status, "message": message})
        return _acquire_report(gleif.PROVIDER, company, items, failures, notes, args)

    try:
        connector = _sec_connector(args)
        candidate, submissions_download, submissions = connector.lookup(args.identifier)
    except ValueError as error:
        print(f"SEC EDGAR: {error}", file=sys.stderr)
        return USAGE
    except (FetchError, InvalidResponse) as error:
        status, message = describe_failure(error, "SEC submissions")
        if status == "not_found":
            status, message = "no_match", f"SEC EDGAR: no company with CIK {args.identifier}"
        failures.append({"status": status, "message": message})
        return _acquire_report(sec.PROVIDER, None, items, failures, notes, args)
    company = {"name": candidate.name, "id_type": "CIK", "identifier": candidate.identifier,
               "details": candidate.details}
    keep(submissions_download, sec.PROVIDER)
    try:
        selected, total = sec.filings(submissions, candidate.identifier, forms=tuple(args.form or ()),
                                      limit=args.max_filings)
    except InvalidResponse as error:
        failures.append(dict(zip(("status", "message"), describe_failure(error, "SEC filing list"))))
        return _acquire_report(sec.PROVIDER, company, items, failures, notes, args)
    if not selected:
        notes["no_filings"] = (f"form(s) {', '.join(args.form)}" if args.form else "any form") + \
            f" among {total} recent filings"
    for filing in selected:
        subject = f"{filing.form} {filing.filing_date} {filing.accession}/{filing.document}"
        try:
            download = connector.download(filing)
        except (FetchError, InvalidResponse, ValueError) as error:
            status, message = describe_failure(error, subject)
            failures.append({"status": status, "message": message})
            continue
        keep(download, sec.PROVIDER)
    return _acquire_report(sec.PROVIDER, company, items, failures, notes, args)


# -- originals ---------------------------------------------------------------

def _import_file(args, ctx: ScopeContext, authority) -> int:
    if not ctx.is_private:
        raise SystemExit("originals import needs --workspace: private files are never stored in the public area")
    path = Path(args.id)
    if path.is_symlink() or not path.is_file():
        raise SystemExit("originals import needs an existing regular file (not a symbolic link)")
    store = ctx.originals()
    if path.stat().st_size > store.max_bytes:
        raise SystemExit(f"file exceeds the store limit of {store.max_bytes:,} bytes")
    name = path.name
    imported_at = datetime.now(timezone.utc).isoformat()
    record = OriginalRecord(path.read_bytes(), LOCAL_FILE, "file", name, f"local-file:{name}", f"local-file:{name}",
                            imported_at, mimetypes.guess_type(name)[0], None,
                            {"original_filename": name, "imported_by": "local operator file selection"})
    restrictions = private_file_restrictions(args.allow_external_processing)
    r = store.put(record, restrictions=restrictions, authority=authority).retrieval
    if args.json:
        print(json.dumps(r.describe(), indent=2, ensure_ascii=False))
        return OK
    print(f"STORED in {ctx.label}: {name}\n    id {r.retrieval_id[:12]}  {r.byte_length:,} bytes  sha256 {r.sha256}\n"
          f"    external model processing {'permitted' if args.allow_external_processing else 'not permitted'}")
    return OK


def _legacy(args, ctx: ScopeContext, authority) -> int:
    if ctx.is_private:
        raise SystemExit("data from before scopes exists only in the public area; omit --workspace")
    store = ctx.originals()
    if not store.index.exists():
        print("No stored originals.")
        return NOTHING
    rows = store.legacy_list(authority=authority)
    plan = [(r, store.classification_problem(r, TRUSTED_RESTRICTIONS.get(r.provider))) for r in rows]
    apply = args.action == "classify-public" and args.confirm
    done = []
    if apply:
        for r, problem in plan:
            if problem is None:
                done.append(store.classify_public(
                    r.retrieval_id, authority=authority, trusted=TRUSTED_RESTRICTIONS[r.provider],
                    basis="operator classification of an original stored before scopes: trusted public "
                          "source, unchanged trusted restrictions, SHA-256 verified").retrieval_id)
    if args.json:
        print(json.dumps([{**r.describe(), "classifiable": p is None, "problem": p,
                           "classified_now": r.retrieval_id in done} for r, p in plan], indent=2, ensure_ascii=False))
        return OK if plan else NOTHING
    if not plan:
        print("No unclassified originals: everything stored before scopes has been classified.")
        return NOTHING
    for r, problem in plan:
        state = ("CLASSIFIED PUBLIC" if r.retrieval_id in done else "can become public") if problem is None \
            else f"stays unclassified: {problem}"
        print(f"{r.retrieval_id[:12]}  {r.provider:<8} {r.record_kind[:30]:<30} {r.record_id[:30]:<30} {state}")
    ready = sum(1 for _, p in plan if p is None)
    if apply:
        print(f"Classified {len(done)} original(s) as public (recorded with actor, time and basis); "
              f"{len(plan) - len(done)} stay unclassified and are not used.")
    else:
        print(f"{ready} of {len(plan)} unclassified original(s) can become public. Nothing changed"
              + ("; re-run 'originals classify-public --confirm' to classify them." if ready else "."))
    return OK


def originals(args) -> int:
    authority = _authority(args.actor)
    ctx = context(args.store, args.workspace)
    action = args.action
    if action == "import":
        return _import_file(args, ctx, authority)
    if action in ("legacy-list", "classify-public"):
        return _legacy(args, ctx, authority)
    store = ctx.originals()
    if action == "list":
        rows = store.list(authority=authority, provider=args.provider) if store.index.exists() else []
        if args.json:
            print(json.dumps([r.describe() for r in rows], indent=2, ensure_ascii=False))
            return OK
        if not rows:
            print(f"No stored originals in {ctx.label}.")
            legacy = store.unclassified_count()
            if legacy:
                print(f"{legacy} original(s) were stored before scopes and are not classified yet; "
                      "review them with 'originals legacy-list'.")
            return NOTHING
        print(f"{'id':<12}  {'provider':<8} {'kind':<34} {'record':<34} {'bytes':>11}  retrieved (UTC)")
        for r in rows:
            print(f"{r.retrieval_id[:12]}  {r.provider:<8} {r.record_kind:<34} {r.record_id[:34]:<34} "
                  f"{r.byte_length:>11,}  {r.retrieved_at[:19]}")
        return OK
    if not args.id and action != "verify":
        raise SystemExit(f"originals {action} needs a retrieval id")
    if action == "show":
        _, retrieval = ctx.find_original(args.id, authority=authority)
        print(json.dumps(retrieval.describe(), indent=2, ensure_ascii=False))
        return OK
    if action == "verify":
        results = store.verify(authority=authority, retrieval_id=args.id)
        bad = [(r, code) for r, code in results if code != "ok"]
        for r, code in results:
            print(f"{'OK  ' if code == 'ok' else 'FAIL'}  {r.retrieval_id[:12]}  sha256 {r.sha256}"
                  + ("" if code == "ok" else f"  ({code})"))
        print(f"Verified {len(results)} retrieval(s): {len(results) - len(bad)} ok, {len(bad)} failed")
        return INTEGRITY if bad else OK if results else NOTHING
    if action == "export":
        if not args.output:
            raise SystemExit("originals export needs --output FILE")
        output = Path(args.output)
        if output.exists() or output.is_symlink():
            raise SystemExit("output file already exists; choose a new path")
        holder, retrieval = ctx.find_original(args.id, authority=authority)
        retrieval, content = holder.read(retrieval.retrieval_id, authority=authority,
                                         current=current_restrictions(retrieval))
        temp = output.parent / f".{output.name}.{uuid.uuid4().hex}.tmp"
        with open(temp, "xb") as handle:
            handle.write(content)
        os.replace(temp, output)
        if sha256(output.read_bytes()).hexdigest() != retrieval.sha256:
            print("Export written but its SHA-256 does not match; do not use it.", file=sys.stderr)
            return INTEGRITY
        print(f"Exported {retrieval.byte_length:,} bytes to {output} (sha256 {retrieval.sha256}, verified)")
        return OK
    if action == "delete":
        if not args.confirm:
            raise SystemExit("deleting needs --confirm")
        retrieval = store.resolve(args.id, authority=authority)
        removed = store.delete(retrieval.retrieval_id, authority=authority,
                               current=current_restrictions(retrieval))
        print(f"Deleted retrieval {retrieval.retrieval_id[:12]}"
              + ("; stored bytes removed (physical erasure on disk is not guaranteed)" if removed
                 else "; bytes kept because another retrieval references them"))
        return OK
    raise SystemExit(f"unknown originals action {action}")


# -- parser ------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence",
                                     description="Search official sources (SEC EDGAR, GLEIF, Bundestag DIP, "
                                                 "federal court decisions), download originals, manage stored originals")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p, *, network=True):
        p.add_argument("--actor", required=True, help="identity of the local operator running this command")
        p.add_argument("--store", default=os.environ.get("OI_STORE", "open-intelligence-store"),
                       help="original-store directory (default: $OI_STORE or ./open-intelligence-store)")
        p.add_argument("--workspace", help="private workspace (label or id) to work in; default: public area")
        p.add_argument("--json", action="store_true", help="machine-readable output")
        if network:
            p.add_argument("--sec-user-agent", help="SEC User-Agent with contact email (default: $OI_SEC_USER_AGENT)")
            p.add_argument("--max-mb", type=int, default=50, choices=range(1, 257), metavar="MB",
                           help="maximum size of one downloaded original (default 50)")

    p = sub.add_parser("research", help="find candidate companies (downloads nothing except the SEC name list)")
    p.add_argument("name", nargs="?", help="company name")
    p.add_argument("--source", choices=("gleif", "sec", "all"), default="all")
    p.add_argument("--lei", help="exact GLEIF lookup by LEI")
    p.add_argument("--cik", help="exact SEC lookup by CIK (also lists recent filings)")
    p.add_argument("--form", action="append", help="with --cik: only list these form types")
    p.add_argument("--max-results", type=int, default=20, choices=range(1, 101), metavar="N")
    p.add_argument("--refresh-name-list", action="store_true", help="re-download the SEC name list now")
    common(p)

    p = sub.add_parser("acquire", help="download and store originals for one identified company")
    p.add_argument("provider", choices=(gleif.PROVIDER, sec.PROVIDER))
    p.add_argument("identifier", help="LEI (gleif) or CIK (sec)")
    p.add_argument("--form", action="append", help="sec: only these form types (repeatable), e.g. --form 10-K")
    p.add_argument("--max-filings", type=int, default=3, choices=range(1, 21), metavar="N",
                   help="sec: most recent matching filings to download (default 3, max 20)")
    common(p)

    p = sub.add_parser("originals", help="list, show, export, verify, delete or import stored originals")
    p.add_argument("action", choices=("list", "show", "export", "verify", "delete", "import", "legacy-list",
                                      "classify-public"))
    p.add_argument("id", nargs="?", help="retrieval id (at least 6 characters); import: path of a local file")
    p.add_argument("--provider", choices=tuple(TERMS) + (LOCAL_FILE,), help="list: only this provider")
    p.add_argument("--output", help="export: new file to write")
    p.add_argument("--confirm", action="store_true", help="delete / classify-public: confirm the change")
    p.add_argument("--allow-external-processing", action="store_true",
                   help="import: permit sending this file's text to an external model service later")
    common(p, network=False)

    p = sub.add_parser("workspace", help="create or list private research workspaces")
    p.add_argument("action", choices=("create", "list"))
    p.add_argument("label", nargs="?", help="create: short name of the new workspace")
    p.add_argument("--actor", required=True, help="identity of the local operator running this command")
    p.add_argument("--store", default=os.environ.get("OI_STORE", "open-intelligence-store"),
                   help="store directory (default: $OI_STORE or ./open-intelligence-store)")
    p.add_argument("--json", action="store_true", help="machine-readable output")

    def document_common(p):
        p.add_argument("--actor", required=True, help="identity of the local operator running this command")
        p.add_argument("--store", default=os.environ.get("OI_STORE", "open-intelligence-store"),
                       help="original-store directory (default: $OI_STORE or ./open-intelligence-store)")
        p.add_argument("--json", action="store_true", help="machine-readable output")
        p.add_argument("--workspace", help="private workspace (label or id) to work in; default: public area")
        p.add_argument("--max-mb", type=int, default=64, choices=range(1, 257), metavar="MB",
                       help="maximum size of one downloaded original (default 64)")

    documents.add_parsers(sub, document_common)
    lobby.add_parsers(sub, document_common)
    return parser


def workspace(args) -> int:
    registry = WorkspaceRegistry(args.store)
    if args.action == "create":
        if not args.label:
            raise SystemExit("workspace create needs a label")
        created = registry.create(args.label, actor=args.actor, purpose=RESEARCH_PURPOSE)
        if args.json:
            print(json.dumps(created.__dict__, indent=2))
        else:
            print(f"Created private workspace {created.label} (id {created.workspace_id}). Use --workspace "
                  f"{created.label} to store, analyze and query data in it; it can read the public area, "
                  "nothing else. This separates data for one local operator; it is not access control.")
        return OK
    valid, invalid = registry.list()
    if args.json:
        print(json.dumps({"workspaces": [w.__dict__ for w in valid], "invalid_directories": invalid}, indent=2))
        return OK if valid else NOTHING
    for w in valid:
        print(f"{w.workspace_id[:12]}  {w.label:<24} created {w.created_at[:19]} by {w.created_by}")
    for name in invalid:
        print(f"IGNORED (not a valid workspace): workspaces/{name[:40]}")
    if not valid:
        print("No workspaces. Create one with 'workspace create LABEL'.")
    return OK if valid else NOTHING


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        print("--actor must identify the local operator", file=sys.stderr)
        return USAGE
    try:
        if args.command == "workspace":
            return workspace(args)
        ctx = context(args.store, args.workspace)
        args.scope_label = ctx.label
        store_factory = lambda a: ctx.originals(max_bytes=a.max_mb * 1024 * 1024)  # noqa: E731
        if args.command == "lobby":
            return lobby.run(args, fetcher_factory=_fetcher, authority=_authority(args.actor),
                             store_factory=store_factory)
        if args.command in ("dip", "caselaw"):
            return documents.run(args, fetcher_factory=_fetcher, authority=_authority(args.actor),
                                 store_factory=store_factory)
        return {"research": research, "acquire": acquire, "originals": originals}[args.command](args)
    except ScopeError as error:
        print(f"Workspace: {error}", file=sys.stderr)
        return USAGE
    except SystemExit as stop:
        if isinstance(stop.code, str):
            print(stop.code, file=sys.stderr)
            return USAGE
        raise
    except StoreError as error:
        status, message = describe_failure(error, "store")
        print(message if status != "storage_failed" else f"Store: {error}", file=sys.stderr)
        return INTEGRITY if error.code == "integrity_failed" else USAGE if error.code in (
            "denied", "restricted", "missing_store", "invalid_id", "not_found", "ambiguous_id", "unclassified",
            "scope_mismatch", "invalid_scope", "not_public_source", "not_classifiable") else FAILED

"""Commands ``originals`` (list, show, export, verify, delete, import, data from before
scopes) and ``workspace`` (create, list) on the local store.

Scope rules are those of ``data/scope.py``: without ``--workspace`` the public area,
with it that private workspace (which may also read public originals). Files can only
be imported into a workspace. A file imported with ``--public-url`` was downloaded from a public
page and permits external model processing unless that website forbids it; any other file is
internal material and permits it only with ``--allow-external-processing`` (ADR-067).
"""

from datetime import datetime, timezone
from hashlib import sha256
import json
import mimetypes
import os
from pathlib import Path
import sys
import urllib.parse
import uuid

from open_intelligence.acquisition.common import (
    LOCAL_FILE, RESEARCH_PURPOSE, external_ai_for_url, private_file_restrictions, web_source_restrictions,
)
from open_intelligence.acquisition.sources import TERMS, TRUSTED_RESTRICTIONS
from open_intelligence.cli_common import (
    INTEGRITY, NOTHING, OK, add_common, context, operator_authority,
)
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeContext, WorkspaceRegistry
from open_intelligence.documents.index import DocumentIndex

OPERATIONS = (Operation.READ, Operation.PERSIST, Operation.DELETE)


def add_parsers(sub):
    p = sub.add_parser("originals", help="list, show, export, verify, delete or import stored originals")
    p.add_argument("action", choices=("list", "show", "export", "verify", "delete", "import", "legacy-list",
                                      "classify-public"))
    p.add_argument("id", nargs="?", help="retrieval id (at least 6 characters); import: path of a local file")
    p.add_argument("--provider", choices=tuple(TERMS) + (LOCAL_FILE,), help="list: only this provider")
    p.add_argument("--output", help="export: new file to write")
    p.add_argument("--confirm", action="store_true", help="delete / classify-public: confirm the change")
    p.add_argument("--public-url", metavar="URL",
                   help="import: the public web address the file was downloaded from; stored as its source, and "
                        "external model processing is permitted unless that website forbids it (ADR-067)")
    p.add_argument("--allow-external-processing", action="store_true",
                   help="import: permit sending this internal file's text to an external model service later")
    add_common(p)

    p = sub.add_parser("workspace", help="create or list private research workspaces, or set a protection level")
    p.add_argument("action", choices=("create", "list", "protect"))
    p.add_argument("label", nargs="?", help="create, protect: short name of the workspace")
    p.add_argument("--protection", choices=PROTECTION_LEVELS,
                   help="create (required), protect: protection level; it can only be made stricter. "
                        "keine_externe_ki excludes external model processing whatever a source permits")
    add_common(p, workspace=False)


def _import_file(args, ctx: ScopeContext, authority) -> int:
    if not ctx.is_private:
        raise SystemExit("originals import needs --workspace: private files are never stored in the public area")
    path = Path(args.id)
    if path.is_symlink() or not path.is_file():
        raise SystemExit("originals import needs an existing regular file (not a symbolic link)")
    store = ctx.originals()
    if path.stat().st_size > store.max_bytes:
        raise SystemExit(f"file exceeds the store limit of {store.max_bytes:,} bytes")
    if args.allow_external_processing and ctx.protection == "keine_externe_ki":
        raise SystemExit(f"{ctx.label} excludes external model processing (protection level keine_externe_ki); "
                         "--allow-external-processing is refused")
    name = path.name
    imported_at = datetime.now(timezone.utc).isoformat()
    metadata = {"original_filename": name, "imported_by": "local operator file selection",
                "workspace_protection": ctx.protection or "unknown"}
    if args.public_url:
        if args.allow_external_processing:
            raise SystemExit("--public-url decides external processing from the website; omit "
                             "--allow-external-processing")
        url = args.public_url.strip()
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or len(url) > 2048:
            raise SystemExit("--public-url needs an http(s) address with a host name (at most 2048 characters)")
        if parts.username or parts.password:
            raise SystemExit("--public-url must not contain a user name or password; a public page needs none")
        decision = external_ai_for_url(url)
        metadata.update({"public_url": url, "origin": "downloaded by the operator from a public web address "
                                                      "(stated at import, not verified)",
                         "external_ai": decision})
        from open_intelligence.acquisition.sources import no_full_text_for_url
        ban = no_full_text_for_url(url)
        if ban:  # the source's terms forbid passing such documents on in full
            metadata.update({"full_text_disclosure": False, "full_text_ban": {"source": ban[0], "reason": ban[1]}})
        permitted = decision["permitted"]
        restrictions = web_source_restrictions(permitted)
        source_url = url
    else:
        permitted = args.allow_external_processing
        metadata.update({"origin": "internal file (no public web address stated)",
                         "external_ai": {"permitted": permitted, "rule": "ADR-067",
                                         "reason": "internal file: explicit opt-in at import" if permitted
                                         else "internal file: not permitted without an explicit opt-in"}})
        restrictions = private_file_restrictions(permitted)
        source_url = f"local-file:{name}"
    record = OriginalRecord(path.read_bytes(), LOCAL_FILE, "file", name, source_url, source_url,
                            imported_at, mimetypes.guess_type(name)[0], None, metadata)
    r = store.put(record, restrictions=restrictions, authority=authority).retrieval
    if args.json:
        print(json.dumps(r.describe(), indent=2, ensure_ascii=False))
        return OK
    print(f"STORED in {ctx.label}: {name}\n    id {r.retrieval_id[:12]}  {r.byte_length:,} bytes  sha256 {r.sha256}")
    if args.public_url:
        print(f"    source {source_url}\n    external model processing {'permitted' if permitted else 'not permitted'}"
              f" – {metadata['external_ai']['reason']}")
        if metadata.get("full_text_disclosure") is False:
            print(f"    never passed on in full: {metadata['full_text_ban']['reason']}")
    elif permitted:
        print("    external model processing permitted (explicit opt-in for this internal file)")
    else:
        print("    external model processing not permitted (internal file). If it was downloaded from a public page, "
              "import it with --public-url URL; to permit an internal file, use --allow-external-processing")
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
    authority = operator_authority(args.actor, OPERATIONS)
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
        retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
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
        removed = store.delete(retrieval.retrieval_id, authority=authority)
        print(f"Deleted retrieval {retrieval.retrieval_id[:12]}"
              + ("; stored bytes removed (physical erasure on disk is not guaranteed)" if removed
                 else "; bytes kept because another retrieval references them"))
        derived = DocumentIndex(ctx.directory, scope=ctx.scope).remove_capture(retrieval.retrieval_id)
        if derived["captures"]:
            print(f"Removed it from this scope's document index ({derived['documents']} document(s) no longer "
                  "indexed); other workspaces' indexes withhold it until 'documents rebuild-index'")
        from open_intelligence.reports import store as reports
        pruned = reports.prune_after_delete(ctx, args.actor)
        if pruned["removed"]:
            print(f"Removed {len(pruned['removed'])} stored report(s) that used it")
        for name, reason in pruned["skipped"]:
            print(f"Report folder {name} not checked: {reason}", file=sys.stderr)
        return OK
    raise SystemExit(f"unknown originals action {action}")


def workspace(args) -> int:
    registry = WorkspaceRegistry(args.store)
    if args.action == "protect":
        if not args.label or not args.protection:
            raise SystemExit("workspace protect needs a label and --protection")
        changed = registry.set_protection(args.label, args.protection, actor=args.actor)
        print(f"Workspace {changed.label}: protection level {changed.protection}. Nothing leaves a workspace "
              "without a set level; keine_externe_ki excludes external model processing.")
        return OK
    if args.action == "create":
        if not args.label:
            raise SystemExit("workspace create needs a label")
        if not args.protection:
            raise SystemExit("workspace create needs --protection (standard or keine_externe_ki): the operator "
                             "decides it; nothing leaves a workspace without one")
        created = registry.create(args.label, actor=args.actor, purpose=RESEARCH_PURPOSE,
                                  protection=args.protection)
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
        print(f"{w.workspace_id[:12]}  {w.label:<24} created {w.created_at[:19]} by {w.created_by}  "
              f"protection {w.protection or 'NOT SET (nothing may leave)'}")
    for name in invalid:
        print(f"IGNORED (not a valid workspace): workspaces/{name[:40]}")
    if not valid:
        print("No workspaces. Create one with 'workspace create LABEL'.")
    return OK if valid else NOTHING

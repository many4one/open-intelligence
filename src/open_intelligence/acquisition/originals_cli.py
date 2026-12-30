"""Commands ``originals`` (list, show, export, verify, delete, import, data from before
scopes) and ``workspace`` (create, list) on the local store.

Scope rules are those of ``data/scope.py``: without ``--workspace`` the public area,
with it that private workspace (which may also read public originals). Files can only
be imported into a workspace. A file imported with ``--public-url`` was downloaded from a public
page (recorded as stated, not verified); external model processing of any imported file is permitted only
with ``--allow-external-processing``, and refused if the stated website forbids it (ADR-072).
"""

import json
import os
from pathlib import Path
import sys

from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
from open_intelligence.acquisition.deletion import (PURGE_OPERATIONS, delete_original, pending, purge_derived,
                                                   purge_pending)
from open_intelligence.acquisition.imports import ImportRefused, import_original
from open_intelligence.acquisition.sources import TERMS, TRUSTED_RESTRICTIONS
from open_intelligence.cli_common import (
    FAILED, INTEGRITY, NOTHING, OK, PARTIAL, add_common, context, operator_authority,
)
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks, output, protection
from open_intelligence.data.compaction import FREE_SPACE
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS, ScopeContext, WorkspaceRegistry

OPERATIONS = (Operation.READ, Operation.PERSIST, Operation.DELETE)
# ``originals list`` and ``legacy-list``: in place of the name of an original blocked here (``blocks``)
NAME_WITHHELD = blocks.NAME_WITHHELD


def add_parsers(sub):
    p = sub.add_parser("originals", help="list, show, export, verify, delete or import stored originals")
    p.add_argument("action", choices=("list", "show", "export", "verify", "delete", "purge-derived", "import",
                                      "legacy-list", "classify-public"))
    p.add_argument("id", nargs="?", help="retrieval id (at least 6 characters); import: path of a local file")
    p.add_argument("--provider", choices=tuple(TERMS) + (LOCAL_FILE,), help="list: only this provider")
    p.add_argument("--output", help="export: new file to write (a personal working copy, not for passing on)")
    p.add_argument("--for-third-parties", action="store_true",
                   help="export: the copy is to be handed on; decided with the rules for passing on (full text)")
    p.add_argument("--confirm", action="store_true",
                   help="delete / purge-derived / classify-public: confirm the change")
    p.add_argument("--sha256", help="purge-derived ID: SHA-256 of the deleted original, checked against the journal")
    p.add_argument("--repair", action="store_true",
                   help="verify: write a new deletion identifier (after a restore of the store, or if it is not "
                        "valid); every output or model run that began before fails its check and has to be made again")
    p.add_argument("--public-url", metavar="URL",
                   help="import: the public web address the file was downloaded from; stored as its source (stated, "
                        "not verified). It never permits external model processing by itself (ADR-072)")
    p.add_argument("--title", default="", help="import: the document's title (stored as stated)")
    p.add_argument("--author", default="", help="import: its author or issuing organisation (stored as stated)")
    p.add_argument("--date", default="", help="import: its date, YYYY, YYYY-MM or YYYY-MM-DD (stored as stated)")
    p.add_argument("--allow-external-processing", action="store_true",
                   help="import: permit sending this file's text to an external model service later; refused if "
                        "the workspace or the stated website forbids it")
    add_common(p)

    p = sub.add_parser("workspace", help="create or list private research workspaces, or set a protection level")
    p.add_argument("action", choices=("create", "list", "protect", "register-model-runtime"))
    p.add_argument("label", nargs="?", help="create, protect, register-model-runtime: short name of the workspace")
    p.add_argument("--base-url", help="register-model-runtime: literal loopback address of the runtime, "
                                      "e.g. http://127.0.0.1:11434/v1")
    p.add_argument("--runtime", help="register-model-runtime: name of its process as the system shows it (ollama)")
    p.add_argument("--model", help="register-model-runtime: the model it serves")
    p.add_argument("--model-digest", default="", help="register-model-runtime: SHA-256 of the model file, if known")
    p.add_argument("--protection", choices=PROTECTION_LEVELS,
                   help="create (required), protect: protection level; it can only be made stricter. "
                        "keine_externe_ki excludes external model processing whatever a source permits")
    add_common(p, workspace=False)


# How the command line names a refusal of the import core (its own options), by code.
_REFUSED = {"public_area": "originals import needs --workspace: private files are never stored in the public area",
            "protection": "{}; --allow-external-processing is refused",
            "forbidden_by_site": "{}; --allow-external-processing is refused",
            "url": "--public-url needs an http(s) address with a host name (at most 2048 characters)",
            "url_credentials": "--public-url must not contain a user name or password; a public page needs none"}


def _import_file(args, ctx: ScopeContext, authority) -> int:
    """The command line's adapter of the import core: it reads a regular file (never through a symbolic
    link) and shows the answer; the rules are those of ``acquisition.imports``."""
    path = Path(args.id)
    if path.is_symlink() or not path.is_file():
        raise SystemExit("originals import needs an existing regular file (not a symbolic link)")
    if ctx.is_private and path.stat().st_size > ctx.originals().max_bytes:  # refused before reading it
        raise SystemExit(f"file exceeds the store limit of {ctx.originals().max_bytes:,} bytes")
    try:
        done = import_original(ctx, authority, content=path.read_bytes(), name=path.name,
                               public_url=args.public_url, allow_external=args.allow_external_processing,
                               title=args.title, author=args.author, date=args.date)
    except ImportRefused as refused:
        raise SystemExit(_REFUSED.get(refused.code, "originals import: {}").format(refused)) from None
    r = done.retrieval
    if args.json:
        print(json.dumps(r.describe(), indent=2, ensure_ascii=False))
        return OK
    print(f"STORED in {ctx.label}: {r.record_id}\n    id {r.retrieval_id[:12]}  {r.byte_length:,} bytes  "
          f"sha256 {r.sha256}")
    if args.public_url:
        permitted = "permitted" if done.external_permitted else "not permitted"
        print(f"    source {done.source_url}\n    external model processing {permitted} – "
              f"{done.metadata['external_ai']['reason']}")
        if done.full_text_ban:
            print(f"    never passed on in full: {done.full_text_ban['reason']}")
        if not done.external_permitted:
            print("    a stated address alone does not permit it; to permit it, import with "
                  "--allow-external-processing")
    elif done.external_permitted:
        print("    external model processing permitted (explicit opt-in for this internal file)")
    else:
        print("    external model processing not permitted (internal file). Give the public address with "
              "--public-url URL; to permit external processing, use --allow-external-processing")
    for copy in done.earlier:   # the same bytes where this workspace reads, never another workspace (Paket 6)
        print(f"    same file already stored: id {copy.retrieval.retrieval_id[:12]} in "
              f"{'the public area' if copy.scope == 'public' else ctx.label}, stored {copy.retrieval.stored_at[:10]}")
    if done.passing_on_change == "now_barred":
        print("    note: this copy states no public origin, so no copy of these bytes may be passed on while it is "
              "stored (outputs citing it become affected); to undo, delete it: "
              f"originals delete {r.retrieval_id[:12]} --workspace {args.workspace} --confirm")
    elif done.passing_on_change == "still_barred":
        print("    note: an earlier copy without a public origin stays stored and still bars passing these bytes on")
    return OK


def _legacy(args, ctx: ScopeContext, authority) -> int:
    if ctx.is_private:
        raise SystemExit("data from before scopes exists only in the public area; omit --workspace")
    store = ctx.originals()
    if not store.exists():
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
    # The rows as ``originals list`` gives them: one whose bytes are blocked here is shown without its names (Paket 8).
    shown, withheld = blocks.described_listing(ctx, [r for r, _ in plan])
    if args.json:
        print(json.dumps([{**row, "classifiable": p is None, "problem": p,
                           "classified_now": r.retrieval_id in done} for row, (r, p) in zip(shown, plan)],
                         indent=2, ensure_ascii=False))
        return OK if plan else NOTHING
    if not plan:
        print("No unclassified originals: everything stored before scopes has been classified.")
        return NOTHING
    for row, (r, problem) in zip(shown, plan):
        state = ("CLASSIFIED PUBLIC" if r.retrieval_id in done else "can become public") if problem is None \
            else f"stays unclassified: {problem}"
        record = withheld if row["record_id"] is None else row["record_id"][:30]
        print(f"{r.retrieval_id[:12]}  {r.provider:<8} {r.record_kind[:30]:<30} {record:<30} {state}")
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
    if action not in ("delete", "purge-derived") and pending(ctx.root):  # never forget an unfinished deletion
        print(f"WARNING: {len(pending(ctx.root))} deletion(s) not completely cleaned; run "
              "'originals purge-derived --confirm'", file=sys.stderr)
    if action == "import":
        return _import_file(args, ctx, authority)
    if action in ("legacy-list", "classify-public"):
        return _legacy(args, ctx, authority)
    store = ctx.originals()
    if action == "list":
        rows = store.list(authority=authority, provider=args.provider) if store.exists() else []
        shown, withheld = blocks.described_listing(ctx, rows)   # an original blocked here: without its names (Paket 8)
        if args.json:
            print(json.dumps(shown, indent=2, ensure_ascii=False))
            return OK
        if not rows:
            print(f"No stored originals in {ctx.label}.")
            if ctx.is_private:
                print("What its cases fetched from public sources lies in the public area: run without --workspace.")
            legacy = store.unclassified_count()
            if legacy:
                print(f"{legacy} original(s) were stored before scopes and are not classified yet; "
                      "review them with 'originals legacy-list'.")
            return NOTHING
        print(f"{'id':<12}  {'provider':<8} {'kind':<34} {'record':<34} {'bytes':>11}  retrieved (UTC)")
        for r in shown:
            record = withheld if r["record_id"] is None else r["record_id"][:34]
            print(f"{r['retrieval_id'][:12]}  {r['provider']:<8} {r['record_kind']:<34} {record:<34} "
                  f"{r['byte_length']:>11,}  {r['retrieved_at'][:19]}")
        return OK
    if not args.id and action not in ("verify", "purge-derived"):
        raise SystemExit(f"originals {action} needs a retrieval id")
    if action == "show":
        _, retrieval = ctx.find_original(args.id, authority=authority)
        [shown] = blocks.described(ctx, [retrieval])   # blocked here: without its names (Paket 8)
        print(json.dumps(shown, indent=2, ensure_ascii=False))
        return OK
    if action == "verify":
        if args.repair:
            from open_intelligence.data.scope import deletion_lock, renew_deletion_identity
            with deletion_lock(ctx.root, exclusive=True):
                renew_deletion_identity(ctx.root)
            print("A new deletion identifier is written; outputs and model runs that began before have to be made again.")
        # Every database this scope reads, before anything opens it (#207 Paket 12): a damaged one is named and not
        # opened, an interrupted write is restored through its store's own connection and said so.
        from open_intelligence.data import store_check
        from open_intelligence.knowledge.store import READ_OPERATIONS, wholeness
        whole = wholeness(ctx, operator_authority(args.actor, READ_OPERATIONS))   # opening the knowledge database too
        for found in whole.findings:
            print(f"{'DAMAGED' if found.state == store_check.DAMAGED else 'NOT CHECKED'}  {found.line()}")
        for note in whole.note_lines() + whole.not_checked:   # the document index's content: by default not (stage D)
            print(f"NOTE    {note}")
        unsettled = PARTIAL if whole.unsettled else OK
        if whole.names("index.sqlite3"):
            print(f"Verified no retrieval: the index of originals of {ctx.label} was not read")
            return INTEGRITY if whole.damaged else unsettled
        results = store.verify(authority=authority, retrieval_id=args.id)
        bad = [(r, code) for r, code in results if code != "ok"]
        try:   # owner decision Q1: the line of an original blocked here is marked so; unreadable block data marks none
            if whole.names("wissen.sqlite3") or whole.names("wissen.sqlite3", "public area"):
                raise StoreError("store_unavailable")      # named above: not opened, so nothing waits for it
            blocked = ctx.blocked_among([r.sha256 for r, _ in results]) if results else frozenset()
        except StoreError:
            blocked = frozenset()
        for r, code in results:
            print(f"{'OK  ' if code == 'ok' else 'FAIL'}  {r.retrieval_id[:12]}  sha256 {r.sha256}"
                  + ("" if code == "ok" else f"  ({code})") + (blocks.BLOCKED_SUFFIX if r.sha256 in blocked else ""))
        orphans = [] if args.id else store.orphans()
        for path in orphans:   # bytes no retrieval refers to (B-25): reported, never removed here
            print(f"ORPHAN  {path}  (no retrieval refers to it)")
        if not args.id:        # files of a kind the content contract does not know (L22): reported, never removed
            from open_intelligence.data import content_contract
            unknown = content_contract.unclassified_files(ctx.root)
            if ctx.is_private:    # its own partition and the public area's files, never another workspace's
                others = f"workspaces{os.sep}"
                unknown = [p for p in unknown
                           if not p.startswith(others) or p.startswith(f"{others}{ctx.directory.name}{os.sep}")]
            for path in unknown:
                print(f"UNKNOWN {path}  (a kind of file the content contract does not know)")
            orphans = orphans + unknown
        print(f"Verified {len(results)} retrieval(s): {len(results) - len(bad)} ok, {len(bad)} failed"
              + (f"; {len(orphans)} file(s) without a retrieval" if orphans else ""))
        if bad or orphans or whole.damaged:
            return INTEGRITY
        return unsettled if whole.unsettled else OK if results else NOTHING
    if action == "export":
        if not args.output:
            raise SystemExit("originals export needs --output FILE")
        target = Path(args.output)
        if target.exists() or target.is_symlink():
            raise SystemExit("output file already exists; choose a new path")
        # A copy is the whole original, and the decision is told so (ADR-079, section 11). Two different
        # operations: by default a **personal working copy** for the operator (an internal working output:
        # level and blocks); with --for-third-parties a copy **to hand on** (the operator's consent to
        # reference it, every stored copy's rules, no internal upload without a public origin, and the rule
        # for full texts: a ban of the source is never passed by, and a source that is not official is not
        # handed on in full here). A refused copy for third parties is never written as a working copy instead.
        if args.for_third_parties:
            asking, way = operator_authority(args.actor, {Operation.READ, Operation.REFERENCE}), protection.Output.THIRD_PARTY
            purpose = "copy of a stored original, to hand on"
        else:
            asking, way = operator_authority(args.actor, {Operation.READ}), protection.Output.INTERNAL
            purpose = "personal working copy of a stored original (not for passing on)"
        with output.staging(ctx) as stage:             # before the original is read (E-3)
            if args.for_third_parties:      # the index of originals and the blocks are whole (#207 Paket 12, decision 7)
                from open_intelligence.knowledge import store as knowledge_store   # the marks of the wordings
                stage.check_whole(("index.sqlite3", "wissen.sqlite3"), also=knowledge_store.passing_on_marks)
            holder, retrieval = ctx.find_original(args.id, authority=authority)
            retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
            (stage.path / target.name).write_bytes(content)
            record = stage.release(asking, protection.originals_subject([retrieval.sha256],
                                                                        full_text=[retrieval.sha256]),
                                   way, purpose, target, single=target.name)
        if record["files"][0]["sha256"] != retrieval.sha256:
            print("Export written but its SHA-256 does not match; do not use it.", file=sys.stderr)
            return INTEGRITY
        output_path = target
        kind = "a copy to hand on" if args.for_third_parties else "a personal working copy, not for passing on"
        print(f"Exported {kind}: {retrieval.byte_length:,} bytes to {output_path} (sha256 {retrieval.sha256}, "
              "verified)")
        return OK
    if action in ("delete", "purge-derived"):
        if not args.confirm:
            raise SystemExit(f"{action} needs --confirm")
        purger = operator_authority(args.actor, PURGE_OPERATIONS)
        if action == "delete":
            return _report_deletion(delete_original(ctx, purger, args.id, actor=args.actor), args)
        if not args.id:  # finish every pending deletion of this store (after an error or a stopped process)
            results = purge_pending(ctx, purger, actor=args.actor)
            if not results:
                print("No pending deletions: every deleted original's derived data is cleaned.")
                return NOTHING
            codes = [_report_deletion(done, args) for done in results]
            return FAILED if FAILED in codes else OK
        try:  # one pending deletion: only one the journal records (id, scope, and SHA-256 if given)
            done = purge_derived(ctx, purger, retrieval_id=args.id, sha256=args.sha256, actor=args.actor)
        except StoreError as error:
            raise SystemExit(f"purge-derived: {error.detail or error}") from None
        return _report_deletion(done, args)
    raise SystemExit(f"unknown originals action {action}")


def _report_deletion(done, args) -> int:
    """Show what a deletion cleaned in each affected scope, what it kept and why, and every failure."""
    if args.json:
        print(json.dumps(done.as_dict(), indent=2, ensure_ascii=False))
    else:
        if done.bytes_removed is not None:
            print(f"Deleted retrieval {done.retrieval_id[:12]}"
                  + ("; stored bytes removed (physical erasure on disk is not guaranteed)" if done.bytes_removed
                     else "; bytes kept because another retrieval references them"))
        for scope in done.scopes:
            parts = [f"document index {scope.document_index.get('captures', 0)} capture(s)",
                     f"knowledge {len(scope.knowledge)} text version(s)/history reference(s)",
                     f"entity store {scope.graph.get('assertions', 0)} assertion(s)",
                     f"reports {len(scope.reports)}", f"analyses {len(scope.analyses)}"]
            kept = "; another permitted copy of the same bytes backs it here, derived content resting on it is kept" \
                if scope.still_stored else ""
            if scope.case_members:
                kept += f"; named as a member of case(s) {', '.join(scope.case_members)} (case metadata kept)"
            print(f"  {scope.scope}: removed " + ", ".join(parts) + kept)
            if scope.deleted_text:
                print(f"  {scope.scope}: removed what was still held of deleted text versions: document index "
                      f"{scope.deleted_text.get('documents', 0)} original(s), text files "
                      f"{scope.deleted_text.get('texts', 0)}")
            if scope.document_index.get("converted") or scope.deleted_text.get("converted"):
                print(f"  {scope.scope}: the document index was converted once; from now on a removal overwrites the "
                      "deleted search entries at once (secure-delete), and no removal rewrites the whole index")
            if scope.document_index.get("cleaned") or scope.deleted_text.get("cleaned"):
                print(f"  {scope.scope}: the document index was cleaned once: search keys holding words of removed "
                      "originals, left by removals before, are gone")
        reports = sum(len(scope.reports) for scope in done.scopes)
        if reports:
            print(f"Removed {reports} stored report(s) that used it")
        print("Kept: " + "; ".join(done.kept))
        print("Not reached: " + "; ".join(done.not_covered))
        print(FREE_SPACE)               # E1 (#207 Paket 13): until the store is compacted
    if done.complete:
        return OK
    for error in done.errors + [f"{s.scope}: {e}" for s in done.scopes for e in s.errors]:
        print(f"NOT CLEANED: {error}", file=sys.stderr)
    print("The deletion is incomplete and stays pending. Fix the cause and run: originals purge-derived --confirm",
          file=sys.stderr)
    return FAILED


def workspace(args) -> int:
    registry = WorkspaceRegistry(args.store)
    if args.action == "protect":
        if not args.label or not args.protection:
            raise SystemExit("workspace protect needs a label and --protection")
        changed = registry.set_protection(args.label, args.protection, actor=args.actor)
        print(f"Workspace {changed.label}: protection level {changed.protection}. Nothing leaves a workspace "
              "without a set level; keine_externe_ki excludes external model processing.")
        return OK
    if args.action == "register-model-runtime":
        if not (args.label and args.base_url and args.runtime and args.model):
            raise SystemExit("workspace register-model-runtime needs a label, --base-url, --runtime and --model")
        entry = registry.register_local_runtime(args.label, base_url=args.base_url, runtime=args.runtime,
                                                model=args.model, model_digest=args.model_digest, actor=args.actor)
        print(f"Workspace {args.label}: {entry['runtime']} with {entry['model']} at {entry['base_url']} registered "
              "as a local model runtime. Before every request the address, the process at the port and the model "
              "are checked. A registration is your statement, not proof that the runtime sends nothing on: keep "
              "it without network access while it serves protected content.")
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

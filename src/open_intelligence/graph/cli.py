"""``graph`` commands: import stored originals or analysis results, query, export to FtM.

Scope: each scope partition has its own graph (``graph.sqlite3`` in the public root or
in the workspace directory). With ``--workspace`` a command imports into and queries
only that workspace's graph; it may use public originals as inputs, and what it
derives stays in the workspace. Analysis files are imported only from the same
scope's ``analyses`` directory.

Disclosure (``show``, ``export-ftm``) is checked per contributing original, for every
recorded capture of it, with the original store's existing permission check: the
operator authority must permit READ and REFERENCE, and both the restrictions stored
with the original and the current trusted restrictions of its provider must permit
them for the operator's purpose. Captures are looked up only in partitions this scope
may read; a reference to anything else counts as not permitted.
Restrictions only narrow; they never authorize. If any contributing original is not
permitted, missing from the original store (deleted: run ``graph revoke-source``) or
has no trusted restrictions, nothing is shown or written (fail closed). ``--actor``
is a recorded name, not authentication; the original store has no separate export
operation, so files written by ``export-ftm`` are outside its control once written.

Exit codes: 0 success, 1 nothing found, 2 usage/permission, 4 failed, 5 integrity failure.
"""

import argparse
import json
from pathlib import Path
import sys

from open_intelligence.cli_common import (
    FAILED, INTEGRITY, NOTHING, OK, USAGE, add_common, context, operator_authority,
)
from open_intelligence.core.foundation import Operation
from open_intelligence.data import output, protection
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import ScopeContext, ScopeError, deletion_lock
from open_intelligence.graph import ftm
from open_intelligence.graph.importers import ImportError_, import_analysis, import_original
from open_intelligence.graph.store import EntityStore, Source


def graph_path(store) -> Path:
    """The public area's graph (kept for scripts); workspaces use ``ScopeContext.graph_path``."""
    return Path(store) / "graph.sqlite3"


def source_of(retrieval) -> Source:
    return Source(retrieval.sha256, retrieval.retrieval_id, retrieval.provider, retrieval.record_kind,
                  retrieval.record_id, retrieval.source_url, retrieval.retrieved_at, retrieval.content_type,
                  retrieval.describe()["restrictions"])


def _read(ctx: ScopeContext, retrieval_id: str, authority):
    holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
    retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
    holder.check(retrieval, Operation.PROCESS, authority=authority)
    return retrieval, content


DISCLOSE = (Operation.READ, Operation.REFERENCE)


def disclosure_problems(store: EntityStore, ctx: ScopeContext, authority, shas) -> list[str]:
    """Reasons why data derived from these originals may not be shown or exported (empty = permitted).
    Every capture of every original must be readable in this scope and permit disclosure."""
    known = {row[0]: row for row in store.dump()["sources"]}
    problems = []
    for sha in sorted(shas):
        row = known.get(sha)
        label = f"{row[2]} {row[4]} (sha256 {sha[:16]}...)" if row else f"sha256 {sha[:16]}..."
        captures = store.captures(sha) if row else []
        if not captures:
            problems.append(f"{label}: source not recorded in the entity store")
            continue
        for retrieval_id, _ in captures:
            try:
                if not isinstance(retrieval_id, str) or len(retrieval_id) != 32:
                    raise StoreError("not_found", "invalid capture reference")
                holder, retrieval = ctx.find_original(retrieval_id, authority=authority)
                if retrieval.retrieval_id != retrieval_id or retrieval.sha256 != sha:
                    raise StoreError("not_found", "retrieval does not hold this original")
                for operation in DISCLOSE:
                    holder.check(retrieval, operation, authority=authority, configured=True)
            except StoreError as error:
                hint = {"not_found": "; the original is not stored in a scope readable here - run "
                                     "'graph revoke-source' if it was deleted",
                        "missing_store": "; the original is not stored here - run 'graph revoke-source'",
                        "unclassified": "; classify it with 'originals classify-public'"}.get(error.code, "")
                problems.append(f"{label}: {error}{hint}")
    return problems


def _refuse(problems: list[str], what: str) -> int:
    print(f"Not {what}: derived data from these originals may not be disclosed:", file=sys.stderr)
    for problem in problems:
        print("  " + problem, file=sys.stderr)
    return USAGE


def describe_assertion(a: dict) -> str:
    s = a["source"]
    where = a["locator"].get("bytes") or a["locator"].get("json_pointer") or a["locator"]
    extractor = a["extractor"].get("model") or a["extractor"].get("component")
    line = (f"      [{s['provider']} {s['record_kind']} {s['record_id']}, sha256 {s['sha256'][:16]}..., at {where}, "
            f"{a['quote_status']}, by {extractor}]")
    if a["quote"]:
        quote = " ".join(a["quote"].split())
        line += f"\n        \"{quote[:200]}{'...' if len(quote) > 200 else ''}\""
    values = a["asserted"]["properties"]
    if values:
        line += "\n        asserts: " + "; ".join(f"{k}={'/'.join(v)}" for k, v in values.items())
    if a["asserted"]["extensions"]:
        line += "\n        OI extensions: " + json.dumps(a["asserted"]["extensions"], ensure_ascii=False)[:300]
    if a.get("support"):
        line += f"\n        support: {a['support'].get('status')}"
    if a.get("note"):
        line += f"\n        note: {a['note']}"
    return line


def show(store: EntityStore, text: str, as_json: bool, *, ctx: ScopeContext, authority) -> int:
    entities = store.find(text)
    if not entities:
        print(f"No entity matches {text!r}.")
        return NOTHING
    report, shas = [], set()
    for entity in entities:
        entity["relationships"] = store.relationships(entity["entity_id"])
        entity["name_candidates"] = store.name_candidates(entity["entity_id"])
        report.append(entity)
        shas.update(a["source"]["sha256"] for a in entity["assertions"])
        shas.update(a["source"]["sha256"] for r in entity["relationships"] for a in r["assertions"])
        shas.update(a["source"]["sha256"] for c in entity["name_candidates"]
                    for a in store.entity(c["entity_id"])["assertions"])
    problems = disclosure_problems(store, ctx, authority, shas)
    if problems:
        return _refuse(problems, "shown")
    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return OK
    for e in report:
        identity = f"{e['identity']['scheme']} {e['identity']['value']}" if e["identity"] else "no hard identifier"
        print(f"{e['schema']} {', '.join(e['properties'].get('name', ['?']))}  [{e['entity_id']}; {identity}]")
        for prop, values in sorted(e["properties"].items()):
            if prop != "name":
                print(f"    {prop}: {'; '.join(values)}")
        print(f"  {len(e['assertions'])} source assertion(s) about this entity:")
        for a in e["assertions"]:
            print(describe_assertion(a))
        for c in e["name_candidates"]:
            print(f"  possible same entity (NOT merged): {c['entity_id']} - shared name {c['shared_names']}")
        for r in e["relationships"]:
            role = f" ({r['role_key']})" if r["role_key"] else ""
            print(f"  {r['schema']}{role}: {r['source_name']} -> {r['target_name']}  "
                  f"[{r['rel_id']}; {len(r['assertions'])} assertion(s)]")
            for a in r["assertions"]:
                print(describe_assertion(a))
        print()
    return OK


def analysis_record(ctx: ScopeContext, name: str) -> dict:
    """Load an analysis file only from this scope's own analyses directory. A file from
    another workspace, a copy elsewhere or a symbolic link is refused, so a private
    result cannot be imported into the public graph or into another workspace."""
    path = Path(name)
    if path.is_symlink() or not path.is_file():
        raise ScopeError(f"{path.name}: not a regular analysis file")
    if path.resolve().parent != ctx.analyses_dir.resolve():
        raise ScopeError(f"{path.name}: analysis files are imported only from the analyses directory of "
                         f"{ctx.label}")
    record = json.loads(path.read_text())
    recorded = record.get("scope")
    if recorded is None and ctx.is_private:
        raise ScopeError(f"{path.name}: analysis from before scopes; it can only be imported in the public area")
    if recorded is not None and recorded != ctx.scope:
        raise ScopeError(f"{path.name}: analysis belongs to another scope")
    return record


COMMANDS = {"import": "import stored GLEIF/SEC 13D originals", "import-analysis": "import verified findings "
            "of analyze-original results", "show": "show entities, relationships and their source assertions",
            "export-ftm": "export FollowTheMoney entities and the OI sidecar", "stats": "count stored rows",
            "revoke-source": "remove everything derived from one original"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="open-intelligence graph",
                                     description="Source-aware entity and relationship store")
    sub = parser.add_subparsers(dest="action", required=True)
    for name, summary in COMMANDS.items():
        p = sub.add_parser(name, help=summary)
        add_common(p, json=False)
        if name == "import":
            p.add_argument("ids", nargs="+", help="retrieval ids of stored originals")
        elif name == "import-analysis":
            p.add_argument("files", nargs="+", help="analysis JSON files from analyze-original")
        elif name == "show":
            p.add_argument("text", help="entity id, identifier (LEI/CIK) or part of a name")
            p.add_argument("--json", action="store_true", help="machine-readable output")
        elif name == "revoke-source":
            p.add_argument("sha256", help="SHA-256 of the original whose derived assertions are removed")
        elif name == "export-ftm":
            p.add_argument("--output", required=True, help="directory for entities.ftm.json and oi-sidecar.json")
    return parser



def _put_out_ftm(store, ctx, authority, args, stage):
    """The FtM export as an output to third parties, read and written inside ``stage`` (made before anything
    was read, E-3). Returns (entities, problems, target), or an exit code if it is refused."""
    problems = disclosure_problems(store, ctx, authority, {row[0] for row in store.dump()["sources"]})
    if problems:
        return _refuse(problems, "exported")
    entities, sidecar = ftm.export(store)
    sidecar["scope"] = ctx.scope
    problems = [p for e in entities for p in ftm.validate(e)]
    target = Path(args.output)
    # An output to third parties (ADR-079). Every original the exported entities, relationships and
    # assertions were read from counts (the sources of the sidecar that goes out, which every
    # assertion refers to), so an entity merged from several sources goes out only if all of them may.
    used = sorted({source["sha256"] for source in sidecar["sources"].values()})
    known = set(sidecar["sources"])
    if any(a["source_document"] not in known for a in sidecar["assertions"].values()):
        return _refuse(["an assertion names a source that is not in the export"], "exported")
    handing_on = operator_authority(args.actor, {Operation.READ, Operation.REFERENCE})
    (stage.path / "entities.ftm.json").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entities))
    (stage.path / "oi-sidecar.json").write_text(json.dumps(sidecar, indent=1, ensure_ascii=False))
    stage.release(handing_on, protection.originals_subject(used), protection.Output.THIRD_PARTY,
                  "FollowTheMoney export", target)
    return entities, problems, target


def main(argv) -> int:
    args = build_parser().parse_args(argv)
    if not args.actor.strip():
        print("--actor must name the local operator", file=sys.stderr)
        return USAGE
    authority = operator_authority(args.actor, (Operation.READ, Operation.PROCESS, Operation.REFERENCE))
    try:
        ctx = context(args.store, args.workspace)
    except ScopeError as error:
        print(f"Workspace: {error}", file=sys.stderr)
        return USAGE
    store = EntityStore(ctx.graph_path, scope=ctx.scope)
    try:
        if args.action == "import":
            for retrieval_id in args.ids:
                retrieval, content = _read(ctx, retrieval_id, authority)
                with deletion_lock(ctx.root, exclusive=False):
                    if not ctx.holds(retrieval.retrieval_id, authority=authority):
                        print(f"{retrieval.retrieval_id[:12]}: deleted while it was imported; nothing of it was kept",
                              file=sys.stderr)
                        return FAILED
                    with store.transaction() as writer:
                        writer.source(source_of(retrieval))
                        importer = import_original(writer, source_of(retrieval), content)
                r = writer.result
                print(f"{retrieval.retrieval_id[:12]} {retrieval.provider} {retrieval.record_kind} via {importer}: "
                      f"{r.assertions_new} new assertion(s), {r.assertions_existing} already stored; "
                      f"{len(r.entity_ids)} entities, {len(r.relationship_ids)} relationships touched")
        elif args.action == "import-analysis":
            for path in args.files:
                record = analysis_record(ctx, path)
                retrieval, content = _read(ctx, record["source"]["retrieval_id"], authority)
                if retrieval.sha256 != record["source"].get("sha256"):
                    raise ImportError_(f"{Path(path).name}: the stored original does not match the analysed bytes")
                with deletion_lock(ctx.root, exclusive=False):
                    if not ctx.holds(retrieval.retrieval_id, authority=authority):
                        print(f"{Path(path).name}: its original was deleted while it was imported; nothing was kept",
                              file=sys.stderr)
                        return FAILED
                    with store.transaction() as writer:
                        writer.source(source_of(retrieval))
                        skipped = import_analysis(writer, source_of(retrieval), record, content,
                                                  retrieval.content_type)
                r = writer.result
                print(f"{Path(path).name}: {r.assertions_new} new, {r.assertions_existing} already stored; "
                      f"not imported: {skipped['malformed']} malformed finding(s), "
                      f"{skipped['unverified']} unverified quotation(s), "
                      f"{skipped['failed_verification']} quotation(s) not confirmed at the stated byte range, "
                      f"{skipped['unsupported_type']} finding(s) without an FtM target (e.g. claims)")
        elif args.action == "show":
            return show(store, args.text, args.json, ctx=ctx, authority=authority)
        elif args.action == "revoke-source":
            removed = store.revoke_source(args.sha256)
            print("Removed: " + ", ".join(f"{v} {k}" for k, v in removed.items()))
            return OK if removed["sources"] else NOTHING
        elif args.action == "stats":
            print(json.dumps(store.counts(), indent=2))
        else:
            with output.staging(ctx) as stage:          # before anything is read for the export (E-3)
                result = _put_out_ftm(store, ctx, authority, args, stage)
            if isinstance(result, int):
                return result
            entities, problems, target = result
            print(f"Wrote {len(entities)} FtM entities and the OI sidecar to {target}; "
                  f"schema problems: {len(problems)}")
            for p in problems:
                print("  " + p)
            return FAILED if problems else OK
    except ScopeError as error:
        print(f"Scope: {error}", file=sys.stderr)
        return USAGE
    except StoreError as error:
        print(f"Store: {error}", file=sys.stderr)
        return INTEGRITY if error.code == "integrity_failed" else USAGE
    except (ImportError_, ValueError, KeyError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return FAILED
    return OK

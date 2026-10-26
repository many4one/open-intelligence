"""``graph`` commands: import stored originals or analysis results, query, export to FtM.

Disclosure (``show``, ``export-ftm``) is checked per contributing original with the
original store's existing permission check: the operator authority must permit READ
and REFERENCE, and both the restrictions stored with the original and the current
trusted restrictions of its provider must permit them for the operator's purpose.
Restrictions only narrow; they never authorize. If any contributing original is not
permitted, missing from the original store (deleted: run ``graph revoke-source``) or
has no trusted restrictions, nothing is shown or written (fail closed). ``--actor``
is a recorded name, not authentication; the original store has no separate export
operation, so files written by ``export-ftm`` are outside its control once written.

Exit codes: 0 success, 1 nothing found, 2 usage/permission, 4 failed, 5 integrity failure.
"""

import argparse
import json
import os
from pathlib import Path
import sys

from open_intelligence.acquisition.cli import TRUSTED_RESTRICTIONS
from open_intelligence.acquisition.common import RESEARCH_PURPOSE
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalStore, StoreError
from open_intelligence.graph import ftm
from open_intelligence.graph.importers import ImportError_, import_analysis, import_original
from open_intelligence.graph.store import EntityStore, Source

OK, NOTHING, USAGE, FAILED, INTEGRITY = 0, 1, 2, 4, 5


def graph_path(store: str) -> Path:
    return Path(store) / "graph.sqlite3"


def source_of(retrieval) -> Source:
    return Source(retrieval.sha256, retrieval.retrieval_id, retrieval.provider, retrieval.record_kind,
                  retrieval.record_id, retrieval.source_url, retrieval.retrieved_at, retrieval.content_type,
                  retrieval.describe()["restrictions"])


def _read(originals: OriginalStore, retrieval_id: str, authority):
    retrieval = originals.resolve(retrieval_id, authority=authority)
    current = TRUSTED_RESTRICTIONS.get(retrieval.provider)
    retrieval, content = originals.read(retrieval.retrieval_id, authority=authority, current=current)
    originals.check(retrieval, Operation.PROCESS, authority=authority, current=current)
    return retrieval, content


DISCLOSE = (Operation.READ, Operation.REFERENCE)


def disclosure_problems(store: EntityStore, originals: OriginalStore, authority, shas) -> list[str]:
    """Reasons why data derived from these originals may not be shown or exported (empty = permitted)."""
    known = {row[0]: row for row in store.dump()["sources"]}
    problems = []
    for sha in sorted(shas):
        row = known.get(sha)
        label = f"{row[2]} {row[4]} (sha256 {sha[:16]}...)" if row else f"sha256 {sha[:16]}..."
        if row is None:
            problems.append(f"{label}: source not recorded in the entity store")
            continue
        current = TRUSTED_RESTRICTIONS.get(row[2])
        if current is None:
            problems.append(f"{label}: no trusted restrictions configured for provider '{row[2]}'")
            continue
        try:
            retrieval = originals.resolve(row[1], authority=authority)
            if retrieval.sha256 != sha:
                raise StoreError("not_found", "retrieval does not hold this original")
            for operation in DISCLOSE:
                originals.check(retrieval, operation, authority=authority, current=current)
        except StoreError as error:
            hint = "; the original is no longer stored - run 'graph revoke-source'" \
                if error.code in ("not_found", "missing_store") else ""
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


def show(store: EntityStore, text: str, as_json: bool, *, originals: OriginalStore, authority) -> int:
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
    problems = disclosure_problems(store, originals, authority, shas)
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


def main(argv) -> int:
    parser = argparse.ArgumentParser(prog="open-intelligence graph",
                                     description="Source-aware entity and relationship store")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("import", "import-analysis", "show", "export-ftm", "stats", "revoke-source"):
        p = sub.add_parser(name)
        p.add_argument("--actor", required=True, help="local operator name (recorded; not authentication)")
        p.add_argument("--store", default=os.environ.get("OI_STORE", "open-intelligence-store"))
        if name == "import":
            p.add_argument("ids", nargs="+", help="retrieval ids of stored originals")
        elif name == "import-analysis":
            p.add_argument("files", nargs="+", help="analysis JSON files from analyze-original")
        elif name == "show":
            p.add_argument("text", help="entity id, identifier (LEI/CIK) or part of a name")
            p.add_argument("--json", action="store_true")
        elif name == "revoke-source":
            p.add_argument("sha256", help="SHA-256 of the original whose derived assertions are removed")
        elif name == "export-ftm":
            p.add_argument("--output", required=True, help="directory for entities.ftm.json and oi-sidecar.json")
    args = parser.parse_args(argv)
    if not args.actor.strip():
        print("--actor must name the local operator", file=sys.stderr)
        return USAGE
    authority = OperatorAuthority(args.actor.strip(), RESEARCH_PURPOSE,
                                  frozenset({Operation.READ, Operation.PROCESS, Operation.REFERENCE}),
                                  "explicit local CLI operator invocation")
    store = EntityStore(graph_path(args.store))
    try:
        if args.action == "import":
            originals = OriginalStore(args.store)
            for retrieval_id in args.ids:
                retrieval, content = _read(originals, retrieval_id, authority)
                with store.transaction() as writer:
                    writer.source(source_of(retrieval))
                    importer = import_original(writer, source_of(retrieval), content)
                r = writer.result
                print(f"{retrieval.retrieval_id[:12]} {retrieval.provider} {retrieval.record_kind} via {importer}: "
                      f"{r.assertions_new} new assertion(s), {r.assertions_existing} already stored; "
                      f"{len(r.entity_ids)} entities, {len(r.relationship_ids)} relationships touched")
        elif args.action == "import-analysis":
            originals = OriginalStore(args.store)
            for path in args.files:
                record = json.loads(Path(path).read_text())
                retrieval, content = _read(originals, record["source"]["retrieval_id"], authority)
                with store.transaction() as writer:
                    writer.source(source_of(retrieval))
                    skipped = import_analysis(writer, source_of(retrieval), record, content, retrieval.content_type)
                r = writer.result
                print(f"{Path(path).name}: {r.assertions_new} new, {r.assertions_existing} already stored; "
                      f"not imported: {skipped['unverified']} unverified quotation(s), "
                      f"{skipped['failed_verification']} quotation(s) not confirmed at the stated byte range, "
                      f"{skipped['unsupported_type']} finding(s) without an FtM target (e.g. claims)")
        elif args.action == "show":
            return show(store, args.text, args.json, originals=OriginalStore(args.store), authority=authority)
        elif args.action == "revoke-source":
            removed = store.revoke_source(args.sha256)
            print("Removed: " + ", ".join(f"{v} {k}" for k, v in removed.items()))
            return OK if removed["sources"] else NOTHING
        elif args.action == "stats":
            print(json.dumps(store.counts(), indent=2))
        else:
            problems = disclosure_problems(store, OriginalStore(args.store), authority,
                                           {row[0] for row in store.dump()["sources"]})
            if problems:
                return _refuse(problems, "exported")
            entities, sidecar = ftm.export(store)
            problems = [p for e in entities for p in ftm.validate(e)]
            output = Path(args.output)
            output.mkdir(parents=True, exist_ok=True)
            (output / "entities.ftm.json").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entities))
            (output / "oi-sidecar.json").write_text(json.dumps(sidecar, indent=1, ensure_ascii=False))
            print(f"Wrote {len(entities)} FtM entities and the OI sidecar to {output}; "
                  f"schema problems: {len(problems)}")
            for p in problems:
                print("  " + p)
            return FAILED if problems else OK
    except StoreError as error:
        print(f"Store: {error}", file=sys.stderr)
        return INTEGRITY if error.code == "integrity_failed" else USAGE
    except (ImportError_, ValueError, KeyError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return FAILED
    return OK

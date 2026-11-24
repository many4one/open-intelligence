"""Tether demo: store the verified SEC/GLEIF originals from fixtures/inv-001, import them
twice into the entity store, query the Devasini / Tether relationships, export to
FollowTheMoney and rebuild from the export. No network, no model calls.

Usage: python scripts/tether_graph_demo.py STORE_DIR
"""

import json
from pathlib import Path
import sys

from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.acquisition.sources import RULES
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph import ftm
from open_intelligence.graph.store import EntityStore

ROOT = Path(__file__).resolve().parents[1] / "fixtures/inv-001"
AUTHORITY = OperatorAuthority("tether-graph-demo", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST}), "demo script")


def stored_fixtures(store_dir: Path) -> list[str]:
    """Put the fixture originals into an original store with their recorded acquisition metadata."""
    originals, ids = OriginalStore(store_dir, rules=RULES, scope="public", public_providers={"sec", "gleif"}), []
    for folder, kinds in (("verified-acquisition", {"SEC": ("sec", "filing-document"), "G1": ("gleif", "lei-record"),
                                                     "G2": ("gleif", "lei-record")}),
                          ("gleif-parent-exceptions", None)):
        manifest = json.loads((ROOT / folder / "manifest.json").read_text())
        for attempt in manifest["attempts"]:
            source_id = attempt["source_id"]
            path = ROOT / folder / f"{source_id}.body"
            if not path.exists():
                path = ROOT / folder / "success" / f"{source_id}.body"
            provider, kind = (kinds or {}).get(source_id, ("gleif", "reporting-exception"))
            record = OriginalRecord(path.read_bytes(), provider, kind, attempt["requested_url"].rsplit("/", 2)[-2]
                                    if kind == "reporting-exception" else attempt["requested_url"].rsplit("/", 1)[-1],
                                    attempt["requested_url"], attempt.get("final_url") or attempt["requested_url"],
                                    attempt["completed_at"], (attempt.get("response_headers") or {}).get("content-type"),
                                    attempt.get("http_status"), {"fixture": f"fixtures/inv-001/{folder}"})
            ids.append(originals.put(record, restrictions=public_restrictions(), authority=AUTHORITY).retrieval.retrieval_id)
    return ids


def main(store_dir):
    store_dir = Path(store_dir)
    ids = stored_fixtures(store_dir)
    graph = EntityStore(graph_cli.graph_path(store_dir), scope="public")
    for round_number in (1, 2):
        print(f"--- import round {round_number}")
        graph_cli.main(["import", *ids, "--actor", "demo", "--store", str(store_dir)])
        print("counts:", graph.counts())
    print("--- query: Devasini")
    graph_cli.main(["show", "Devasini", "--actor", "demo", "--store", str(store_dir)])
    print("--- query: Tether Holdings")
    graph_cli.main(["show", "Tether Holdings", "--actor", "demo", "--store", str(store_dir)])
    entities, sidecar = ftm.export(graph)
    problems = [p for e in entities for p in ftm.validate(e)]
    rebuilt = EntityStore(store_dir / "graph-rebuilt-from-ftm.sqlite3", scope="public")
    ftm.import_ftm(rebuilt, entities, sidecar)
    print(f"--- FtM export: {len(entities)} entities, schema problems: {problems or 'none'}; "
          f"round trip differences: {ftm.compare(graph.dump(), rebuilt.dump()) or 'none'}")
    print("--- lost without the OI sidecar:")
    for item in ftm.unrepresentable(graph):
        print(f"  {item['field']}: {item['reason']} ({item['occurrences']}x)")


if __name__ == "__main__":
    main(sys.argv[1])

"""Compatibility check run in CI (needs network and ``followthemoney`` installed ad hoc).

1. Builds the Tether demo store from the fixtures and exports it to FtM.
2. Loads every exported entity with the real followthemoney library (untrusted mode, so
   all values are re-validated) and reports schema errors and every value FtM changes.
3. Downloads the published ICIJ Offshore Leaks CSV archive, checks each member's header
   against the mapping and imports only rows that mention the demo names (no full import).

Writes a Markdown summary. Exit 1 only if the FtM check finds a schema error.
Usage: python scripts/ftm_compat_check.py WORK_DIR SUMMARY.md
"""

import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import urllib.request
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tether_graph_demo import stored_fixtures  # noqa: E402

from open_intelligence.graph import cli as graph_cli  # noqa: E402
from open_intelligence.graph import ftm  # noqa: E402
from open_intelligence.graph.offshore_leaks import NODE_FILES, RELATIONSHIP_FILE, import_csv  # noqa: E402
from open_intelligence.graph.store import EntityStore, Source  # noqa: E402
from open_intelligence import tls  # noqa: E402

ICIJ_URL = "https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip"
NEEDLES = ("tether", "devasini")
csv.field_size_limit(1 << 24)


def check_with_followthemoney(entities: list[dict]) -> tuple[list[str], list[str], str]:
    import followthemoney
    from followthemoney import model
    errors, changes = [], []
    ids = {e["id"] for e in entities}
    for entity in entities:
        schema = model.get(entity["schema"])
        if schema is None:
            errors.append(f"{entity['id']}: unknown schema {entity['schema']}")
            continue
        for prop in entity["properties"]:
            if prop not in schema.properties:
                errors.append(f"{entity['id']}: {schema.name} has no property {prop!r}")
        proxy = model.get_proxy(entity, cleaned=False)
        if proxy.id != entity["id"]:
            errors.append(f"{entity['id']}: FtM changed the id to {proxy.id!r}")
        for prop in schema.required:
            if not proxy.get(prop):
                errors.append(f"{entity['id']}: required {prop!r} empty after FtM cleaning")
        cleaned = proxy.to_dict()["properties"]
        for prop, values in entity["properties"].items():
            after = cleaned.get(prop, [])
            if sorted(values) != sorted(after):
                changes.append(f"{entity['id']} {prop}: {values} -> {after}")
            if prop in schema.properties and schema.properties[prop].type.name == "entity":
                errors.extend(f"{entity['id']} {prop}: dangling reference {v}" for v in values if v not in ids)
    return errors, changes, getattr(followthemoney, "__version__", "?")


def offshore_leaks(work: Path, graph: EntityStore) -> list[str]:
    lines = [f"Source: {ICIJ_URL} (ICIJ; ODbL / CC BY-SA). Only rows whose name contains "
             f"{' or '.join(NEEDLES)} are imported; name hits are not identity."]
    archive = work / "offshore-leaks.zip"
    hasher = sha256()
    try:
        request = urllib.request.Request(ICIJ_URL, headers={"User-Agent": "open-intelligence-compat-check"})
        with urllib.request.urlopen(request, timeout=300, context=tls.context()) as response, \
                archive.open("wb") as out:
            while chunk := response.read(1 << 20):
                hasher.update(chunk)
                out.write(chunk)
    except OSError as error:
        return lines + [f"Download not possible: {type(error).__name__}: {error}. Header check skipped."]
    digest, retrieved_at = hasher.hexdigest(), datetime.now(timezone.utc).isoformat(timespec="seconds")
    source = Source(digest, "icij-" + digest[:16], "icij", "offshore-leaks-csv", archive.name, ICIJ_URL,
                    retrieved_at, "application/zip",
                    {"license": "ODbL 1.0 (database), CC BY-SA (contents); attribution to ICIJ required"})
    lines.append(f"Archive: {archive.stat().st_size} bytes, sha256 `{digest}`")
    lines += ["", "| member | rows | required columns missing | columns not in mapping |", "|---|---|---|---|"]
    matched_nodes, kept_rows, columns_seen = set(), {}, {}
    with zipfile.ZipFile(archive) as z, graph.transaction() as writer:
        writer.source(source)
        members = sorted(z.namelist(), key=lambda n: Path(n).name == RELATIONSHIP_FILE)  # nodes first
        for name in members:
            member = Path(name).name
            if not member.endswith(".csv"):
                continue
            with z.open(name) as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")

                def keep(row, member=member):
                    if member == RELATIONSHIP_FILE:
                        hit = row["node_id_start"] in matched_nodes or row["node_id_end"] in matched_nodes
                    else:
                        hit = member in NODE_FILES and any(n in (row.get("name") or "").lower() for n in NEEDLES)
                        if hit:
                            matched_nodes.add(row["node_id"])
                    if hit:
                        kept_rows.setdefault(member, []).append(row)
                    return hit

                try:
                    counts = import_csv(writer, source, member, text, keep=keep)
                except ValueError as error:
                    lines.append(f"| {member} | not read | {error} | |")
                    continue
                report = counts["header"]
                lines.append(f"| {member} | {counts['rows']} (imported {counts['imported']}) | none | "
                             f"{report['unexpected'] or 'none'} |")
                columns_seen[member] = report["columns"]
    lines += ["", "Columns per member:"] + [f"- {m}: {', '.join(c)}" for m, c in columns_seen.items()]
    (work / "offshore-leaks-matched-rows.json").write_text(json.dumps(kept_rows, indent=1, ensure_ascii=False))
    lines.append("")
    lines.append(f"Name-matched nodes: {len(matched_nodes)} (rows in the workflow artifact, not listed here). "
                 "They stay separate `oi-icij-*` entities; the store only records name-candidate hints:")
    for entity_id in ("oi-sec-cik-0002050373", "oi-sec-cik-0002025889", "oi-sec-cik-0002049832"):
        hints = [c["entity_id"] for c in graph.name_candidates(entity_id) if c["entity_id"].startswith("oi-icij-")]
        lines.append(f"- {entity_id}: {len(hints)} ICIJ node(s) with an identical normalized name (not merged)")
    return lines


def main(work_dir: str, summary_path: str) -> int:
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    ids = stored_fixtures(work / "store")
    for _ in (1, 2):
        graph_cli.main(["import", *ids, "--actor", "ci-compat", "--store", str(work / "store")])
    graph = EntityStore(graph_cli.graph_path(work / "store"), scope="public")
    counts = graph.counts()
    entities, sidecar = ftm.export(graph)
    (work / "entities.ftm.json").write_text("".join(json.dumps(e) + "\n" for e in entities))
    errors, changes, version = check_with_followthemoney(entities)
    rebuilt = EntityStore(work / "rebuilt.sqlite3", scope="public")
    ftm.import_ftm(rebuilt, entities, sidecar)
    lines = ["## FollowTheMoney compatibility", "",
             f"Tether demo store after two identical imports: {counts}",
             f"Exported {len(entities)} entities; checked with followthemoney {version} (values re-validated).",
             f"- schema errors: {len(errors)}", *[f"  - {e}" for e in errors],
             f"- values changed by FtM normalization: {len(changes)}", *[f"  - `{c}`" for c in changes],
             f"- round trip FtM + OI sidecar -> store: {ftm.compare(graph.dump(), rebuilt.dump()) or 'no differences'}",
             "", "## ICIJ Offshore Leaks format check", ""]
    lines += offshore_leaks(work, graph)
    Path(summary_path).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))

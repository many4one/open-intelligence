"""Mapping of the published ICIJ Offshore Leaks CSV format into the entity store.

Header-driven: only the columns needed for identity are required; every other column is
kept as an OI extension. Node ids are ICIJ's own identifiers (scheme ``icij``), so a
node is one entity across imports. ICIJ ``SAME_NAME_AS`` / ``SAME_ID_AS`` links stay
links, they never merge entities. Relationship kinds are not interpreted beyond ICIJ's
own labels: every edge becomes an FtM ``UnknownLink`` with ICIJ's ``link``/``rel_type``
as role, until the meaning of each label has been reviewed.

Provenance is row-level: the archive's SHA-256, the CSV member name and the row number.
"""

from __future__ import annotations

from collections.abc import Iterable
import csv
import io

from open_intelligence.graph.store import Evidence, Identity, Source, Writer, canonical

NODE_FILES = {"nodes-entities.csv": "Company", "nodes-officers.csv": "LegalEntity",
              "nodes-intermediaries.csv": "LegalEntity", "nodes-others.csv": "LegalEntity"}
SKIPPED_FILES = {"nodes-addresses.csv"}  # FtM Address is outside the mapped subset for now
RELATIONSHIP_FILE = "relationships.csv"
SKIPPED_RELATIONSHIPS = {"registered_address"}  # points to address nodes, which are skipped
REQUIRED = {"node": {"node_id", "name"}, "relationship": {"node_id_start", "node_id_end", "rel_type"}}
# Node columns: node properties in ICIJ's offshoreleaks-data-packages (graphql/schema.graphql, documentation/datashape.html).
# Relationship columns beyond the required ones are not documented there; the names below are
# expectations that the CI header check confirms or refutes. Anything else is reported.
EXPECTED = {"node": {"node_id", "name", "sourceID", "valid_until", "jurisdiction", "jurisdiction_description",
                     "countries", "country_codes", "note", "status", "address", "company_type", "type",
                     "incorporation_date", "inactivation_date", "struck_off_date", "dorm_date", "closed_date",
                     "service_provider", "ibcRUC"},
            "relationship": {"node_id_start", "node_id_end", "rel_type", "link", "status", "start_date",
                             "end_date", "sourceID"}}


def check_header(member: str, header: list[str]) -> dict:
    kind = "relationship" if member == RELATIONSHIP_FILE else "node"
    columns = set(header)
    return {"member": member, "kind": kind, "missing_required": sorted(REQUIRED[kind] - columns),
            "unexpected": sorted(columns - EXPECTED[kind]), "columns": header}


def _evidence(source: Source, member: str, row_number: int, row: dict) -> Evidence:
    return Evidence(source.sha256, {"archive_member": member, "row": row_number}, canonical(row),
                    "registry_field", {"kind": "structured-field", "component": "icij-offshore-leaks-csv"})


def import_csv(writer: Writer, source: Source, member: str, text: str | Iterable[str], *,
               keep=lambda row: True) -> dict:
    """Import rows of one CSV member (text or an iterable of lines) for which ``keep(row)`` is
    true. Returns counts."""
    reader = csv.DictReader(io.StringIO(text) if isinstance(text, str) else text)
    header = check_header(member, reader.fieldnames or [])
    if header["missing_required"]:
        raise ValueError(f"{member}: missing columns {header['missing_required']}")
    counts = {"rows": 0, "imported": 0, "skipped": 0, "header": header}
    for row_number, row in enumerate(reader, 2):  # row 1 is the header
        counts["rows"] += 1
        if (member in SKIPPED_FILES or not keep(row)
                or member == RELATIONSHIP_FILE and row["rel_type"].lower() in SKIPPED_RELATIONSHIPS):
            counts["skipped"] += 1
            continue
        if member == RELATIONSHIP_FILE:
            start = writer.entity("LegalEntity", identity=Identity("icij", row["node_id_start"]))
            end = writer.entity("LegalEntity", identity=Identity("icij", row["node_id_end"]))
            label = row.get("link") or row["rel_type"]
            dates = {"startDate": [row.get("start_date") or ""], "endDate": [row.get("end_date") or ""]}
            writer.assert_relationship("UnknownLink", start, end, _evidence(source, member, row_number, row),
                                       {"role": [label], "status": [row.get("status") or ""], **dates},
                                       role=f"{row['rel_type']}: {label}",
                                       extensions={"icij_rel_type": row["rel_type"],
                                                   "icij_source_id": row.get("sourceID")})
        else:
            schema = NODE_FILES.get(member)
            if schema is None:
                counts["skipped"] += 1
                continue
            entity_id = writer.entity(schema, identity=Identity("icij", row["node_id"]))
            extras = {k: v for k, v in row.items() if k not in ("node_id", "name") and v}
            writer.assert_entity(entity_id, _evidence(source, member, row_number, row),
                                 {"name": [row["name"]]}, {"icij_columns": extras})
        counts["imported"] += 1
    return counts

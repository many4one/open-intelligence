"""FollowTheMoney (FtM) export and re-import.

``export`` writes canonical entities and relationships as FtM entities (``id``, ``schema``,
``properties``) plus a *sidecar* with everything FtM cannot carry: per-assertion source
SHA-256, locators, exact quotations, quotation status, extractor/model, support verdicts,
OI extensions, identity basis and original (un-normalized) values. ``import_ftm`` rebuilds
the store from both; ``compare`` reports differences, and ``unrepresentable`` lists what an
FtM-only consumer loses.

The schema subset in ``ftm_schema.json`` was extracted from followthemoney 4.11.1 (MIT,
see that file for the commit) by ``scripts/extract_ftm_schema.py``.
"""

from __future__ import annotations

from importlib.resources import files
import json
import re

from open_intelligence.graph.store import EntityStore, Source, canonical

SCHEMA = json.loads(files("open_intelligence.graph").joinpath("ftm_schema.json").read_text())
ID_PATTERN = re.compile(r"^[0-9a-zA-Z]([0-9a-zA-Z.\-]*[0-9a-zA-Z])?$")
SIDECAR_FORMAT = "open-intelligence/ftm-sidecar/v1"


def ftm_value(kind: str, value: str) -> str:
    """The value as FtM would clean it, for the property types OI uses."""
    if kind == "country":
        return value.strip().lower()
    if kind == "date":
        return value.strip()[:10]
    return value.strip()


def validate(entity: dict) -> list[str]:
    """Problems against the pinned FtM schema subset (unknown schema/property, missing required, bad id)."""
    problems = []
    schema = SCHEMA["schemas"].get(entity.get("schema"))
    if schema is None:
        return [f"{entity.get('id')}: schema {entity.get('schema')!r} not in the mapped FtM subset"]
    if not ID_PATTERN.match(entity.get("id") or "") or len(entity["id"]) > 200:
        problems.append(f"{entity.get('id')}: not a valid FtM entity id")
    for prop, values in entity.get("properties", {}).items():
        if prop not in schema["properties"]:
            problems.append(f"{entity['id']}: {entity['schema']} has no property {prop!r}")
        if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
            problems.append(f"{entity['id']}: {prop} must be a list of non-empty strings")
    for prop in schema["required"]:
        if not entity.get("properties", {}).get(prop):
            problems.append(f"{entity['id']}: required property {prop!r} missing")
    return problems


def _document_id(sha256: str) -> str:
    return "oi-doc-" + sha256[:40]


def export(store: EntityStore) -> tuple[list[dict], dict]:
    dump = store.dump()
    schemas = SCHEMA["schemas"]
    entities, sidecar = [], {"format": SIDECAR_FORMAT, "ftm_version": SCHEMA["version"],
                             "ftm_commit": SCHEMA["commit"], "sources": {}, "entities": {},
                             "relationships": {}, "assertions": {}}
    for sha, retrieval_id, provider, kind, record_id, url, retrieved, content_type, restrictions in dump["sources"]:
        props = {"fileName": [record_id.rsplit("/", 1)[-1] or record_id], "sourceUrl": [url],
                 "retrievedAt": [retrieved[:10]], "publisher": [provider]}
        if content_type:
            props["mimeType"] = [content_type.split(";")[0].strip()]
        entities.append({"id": _document_id(sha), "schema": "Document", "properties": props})
        sidecar["sources"][_document_id(sha)] = {
            "sha256": sha, "retrieval_id": retrieval_id, "provider": provider, "record_kind": kind,
            "record_id": record_id, "source_url": url, "retrieved_at": retrieved, "content_type": content_type,
            "restrictions": restrictions and json.loads(restrictions),
            "captures": [{"retrieval_id": rid, "restrictions": r and json.loads(r)}
                         for s2, rid, r in dump["source_captures"] if s2 == sha]}

    for assertion_id, kind, target, sha, locator, quote, status, extractor, support, note, asserted in dump["assertions"]:
        sidecar["assertions"][assertion_id] = {
            "target_kind": kind, "target_id": target, "source_document": _document_id(sha), "locator": json.loads(locator),
            "quote": quote, "quote_status": status, "extractor": json.loads(extractor),
            "support": json.loads(support) if support else None, "note": note, "asserted": json.loads(asserted)}
    statements = {}
    for entity_id, prop, value, assertion_id in dump["statements"]:
        statements.setdefault(entity_id, []).append((prop, value, assertion_id))
    for entity_id, schema, scheme, identity_value, scope in dump["entities"]:
        types = schemas[schema]["properties"]
        props, provenance = {}, []
        for prop, value, assertion_id in statements.get(entity_id, []):
            cleaned = ftm_value(types.get(prop, "string"), value)
            props.setdefault(prop, [])
            if cleaned not in props[prop]:
                props[prop].append(cleaned)
            provenance.append({"prop": prop, "value": value, "ftm_value": cleaned, "assertion_id": assertion_id})
        entities.append({"id": entity_id, "schema": schema, "properties": props})
        sidecar["entities"][entity_id] = {"identity": {"scheme": scheme, "value": identity_value} if scheme else None,
                                          "scoped_to_source": scope, "statements": provenance}
    for rel_id, schema, source_entity, target_entity, role_key in dump["relationships"]:
        edge = schemas[schema]["edge"]
        types = schemas[schema]["properties"]
        props = {edge["source"]: [source_entity], edge["target"]: [target_entity]}
        documents = []
        for assertion_id, data in sidecar["assertions"].items():
            if data["target_id"] != rel_id:
                continue
            for prop, values in data["asserted"]["properties"].items():
                for value in values:
                    cleaned = ftm_value(types.get(prop, "string"), value)
                    props.setdefault(prop, [])
                    if cleaned not in props[prop]:
                        props[prop].append(cleaned)
            documents.append(data["source_document"])
        props["proof"] = sorted(set(documents))
        entities.append({"id": rel_id, "schema": schema, "properties": props})
        sidecar["relationships"][rel_id] = {"role_key": role_key,
                                            "assertions": sorted(a for a, d in sidecar["assertions"].items()
                                                                 if d["target_id"] == rel_id)}
    return entities, sidecar


def import_ftm(store: EntityStore, entities: list[dict], sidecar: dict) -> None:
    """Rebuild a store from FtM entities plus the OI sidecar."""
    if sidecar.get("format") != SIDECAR_FORMAT:
        raise ValueError("unsupported sidecar")
    by_id = {e["id"]: e for e in entities}
    with store.transaction() as writer:
        for document_id, s in sidecar["sources"].items():
            if document_id not in by_id:
                raise ValueError(f"document {document_id} missing from FtM entities")
            writer.source(Source(s["sha256"], s["retrieval_id"], s["provider"], s["record_kind"], s["record_id"],
                                 s["source_url"], s["retrieved_at"], s["content_type"], s["restrictions"]))
            for capture in s.get("captures", []):  # every capture keeps its own restrictions
                writer.db.execute("INSERT OR IGNORE INTO source_captures VALUES (?,?,?)",
                                  (s["sha256"], capture["retrieval_id"],
                                   None if capture["restrictions"] is None else canonical(capture["restrictions"])))
        for entity_id, side in sidecar["entities"].items():
            entity = by_id[entity_id]
            identity = side["identity"]
            writer.db.execute("INSERT OR IGNORE INTO entities VALUES (?,?,?,?,?)",
                              (entity_id, entity["schema"], identity and identity["scheme"],
                               identity and identity["value"], side["scoped_to_source"]))
        schemas = SCHEMA["schemas"]
        for rel_id, side in sidecar["relationships"].items():
            entity = by_id[rel_id]
            edge = schemas[entity["schema"]]["edge"]
            writer.db.execute("INSERT OR IGNORE INTO relationships VALUES (?,?,?,?,?)",
                              (rel_id, entity["schema"], entity["properties"][edge["source"]][0],
                               entity["properties"][edge["target"]][0], side["role_key"]))
        for assertion_id, a in sidecar["assertions"].items():
            sha = sidecar["sources"][a["source_document"]]["sha256"]
            writer.db.execute("INSERT OR IGNORE INTO assertions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (assertion_id, a["target_kind"], a["target_id"], sha, canonical(a["locator"]),
                               a["quote"], a["quote_status"], canonical(a["extractor"]),
                               canonical(a["support"]) if a["support"] is not None else None, a["note"],
                               canonical(a["asserted"])))
        for entity_id, side in sidecar["entities"].items():
            ftm_props = by_id[entity_id]["properties"]
            for s in side["statements"]:
                if s["ftm_value"] not in ftm_props.get(s["prop"], []):
                    raise ValueError(f"sidecar value of {entity_id}.{s['prop']} not present in the FtM entity")
                writer.db.execute("INSERT OR IGNORE INTO statements VALUES (?,?,?,?)",
                                  (entity_id, s["prop"], s["value"], s["assertion_id"]))


def compare(a: dict, b: dict) -> list[str]:
    """Differences between two ``EntityStore.dump()`` results."""
    differences = []
    for table in a:
        left, right = {canonical(r) for r in a[table]}, {canonical(r) for r in b[table]}
        if left != right:
            differences.append(f"{table}: {len(left - right)} rows only before, {len(right - left)} only after")
    return differences


def unrepresentable(store: EntityStore) -> list[dict]:
    """What a consumer of the FtM entities alone (without sidecar) cannot recover, with counts."""
    dump = store.dump()
    entities, _ = export(store)
    by_id = {e["id"]: e for e in entities}
    report = {}

    def add(field, reason):
        report.setdefault(field, {"field": field, "reason": reason, "occurrences": 0})["occurrences"] += 1

    for assertion_id, kind, target, sha, locator, quote, status, extractor, support, note, asserted in dump["assertions"]:
        add("source SHA-256", "FtM Document.contentHash is a checksum without algorithm; OI uses SHA-256")
        add("locator (byte range / JSON pointer)", "no FtM property for a position inside a document")
        if quote:
            add("exact quotation", "no FtM property for the quoted bytes")
        add("quotation status", "no FtM property")
        add("extractor / model provenance", "no FtM property for the producing component or model")
        if support:
            add("semantic-support verdict", "no FtM property")
        if note:
            add("assertion note (e.g. how names were resolved)", "no FtM property")
        if json.loads(asserted)["extensions"]:
            add("OI extensions (e.g. GLEIF reporting exceptions, SEC codes, Person CIK)", "no matching FtM property")
    per_target = {}
    for row in dump["assertions"]:
        per_target.setdefault(row[2], set()).add(row[3])
    for target, sources in per_target.items():
        if len(sources) > 1 and target in by_id:
            add("which source asserted which value", "FtM merges values; per-source attribution is lost")
    for entity_id, schema, scheme, value, scope in dump["entities"]:
        if scope:
            add("identity basis (source-scoped, not merged)", "FtM ids carry no identity rule")
    for entity_id, prop, value, _ in dump["statements"]:
        types = SCHEMA["schemas"][by_id[entity_id]["schema"]]["properties"]
        if ftm_value(types.get(prop, "string"), value) != value:
            add("original value before FtM normalization", f"e.g. {prop} {value!r}")
    return list(report.values())

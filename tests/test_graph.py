import json
from hashlib import sha256
from pathlib import Path

import pytest

from open_intelligence.acquisition.sources import PUBLIC_PROVIDERS
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore
from open_intelligence.ai.document import prepare
from open_intelligence.ai.evidence import Verifier
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph import ftm
from open_intelligence.graph.importers import ImportError_, import_analysis, import_original
from open_intelligence.graph.offshore_leaks import check_header, import_csv
from open_intelligence.graph.store import EntityStore, Source
from open_intelligence.acquisition.sources import RULES

ROOT = Path(__file__).resolve().parents[1] / "fixtures/inv-001"
SEC = ROOT / "verified-acquisition/SEC.body"
FIXTURES = [("sec", "filing-document", SEC),
            ("gleif", "lei-record", ROOT / "verified-acquisition/G1.body"),
            ("gleif", "lei-record", ROOT / "verified-acquisition/G2.body")] + [
    ("gleif", "reporting-exception", ROOT / f"gleif-parent-exceptions/success/{g}-{level}.body")
    for g in ("G1", "G2") for level in ("direct", "ultimate")]
HOLDINGS_LEI, HOLDINGS_CIK, INVESTMENTS_CIK, DEVASINI_CIK = (
    "oi-lei-2549009gcaxb65g4oz82", "oi-sec-cik-0002025889", "oi-sec-cik-0002049832", "oi-sec-cik-0002050373")


def source(body: bytes, provider="sec", kind="filing-document", retrieval_id="r1", record_id="primary_doc.xml"):
    return Source(sha256(body).hexdigest(), retrieval_id, provider, kind, record_id,
                  f"https://example.test/{record_id}", "2026-10-24T12:00:00+00:00", None)


def load(store, items=FIXTURES, retrieval_id="r1"):
    for provider, kind, path in items:
        body = path.read_bytes()
        s = source(body, provider, kind, retrieval_id, path.name)
        with store.transaction() as writer:
            writer.source(s)
            import_original(writer, s, body)


@pytest.fixture
def store(tmp_path):
    graph = EntityStore(tmp_path / "graph.sqlite3", scope="public")
    load(graph)
    return graph


def test_tether_relationships_with_evidence(store):
    relationships = {(r["schema"], r["source"], r["target"]): r for r in store.relationships(DEVASINI_CIK)}
    president = relationships[("Directorship", DEVASINI_CIK, HOLDINGS_CIK)]
    administrator = relationships[("Directorship", DEVASINI_CIK, INVESTMENTS_CIK)]
    assert president["role_key"] == "president" and administrator["role_key"] == "sole administrator"
    body = SEC.read_bytes()
    for rel in (president, administrator):
        (a,) = rel["assertions"]
        start, end = a["locator"]["bytes"]
        assert body[start:end].decode() == a["quote"] and a["quote_status"] == "exact_in_original"
        assert a["source"]["sha256"] == sha256(body).hexdigest()
        assert a["extractor"]["component"] == "sec13d-signature-role-producer"
        assert a["asserted"]["properties"]["date"] == ["2025-02-07"]
        assert a["asserted"]["extensions"]["date_basis"].startswith("signature date")
    ownership = relationships[("Ownership", DEVASINI_CIK, "oi-sec-cik-0001830081")]
    (a,) = ownership["assertions"]
    assert a["asserted"]["properties"]["percentage"] == ["32.6"]
    start, end = a["locator"]["field_bytes"]["percentage"]  # every value is located, not only the quote
    assert body[start:end] == b"<percentOfClass>32.6</percentOfClass>"
    assert store.entity("oi-sec-cik-0001830081")["properties"]["name"] == ["Rumble Inc."]


def test_repeated_imports_create_no_duplicates(store):
    before = store.dump()
    load(store)                          # same bytes, same retrieval
    assert store.dump() == before
    load(store, retrieval_id="r2")       # same bytes, another retrieval: only a second capture is recorded
    after = store.dump()
    assert {k: v for k, v in after.items() if k != "source_captures"} == \
        {k: v for k, v in before.items() if k != "source_captures"}
    assert len(after["source_captures"]) == 2 * len(before["source_captures"])
    assert all(store.captures(sha)[1][0] == "r2" for sha, *_ in after["sources"])
    assert store.counts() == {"sources": 7, "entities": 6, "relationships": 5, "assertions": 15, "statements": 29}


def test_entities_are_not_merged_by_name(store):
    sec_entity, gleif_entity = store.entity(HOLDINGS_CIK), store.entity(HOLDINGS_LEI)
    assert sec_entity["identity"]["scheme"] == "sec-cik" and gleif_entity["identity"]["scheme"] == "lei"
    assert [c["entity_id"] for c in store.name_candidates(HOLDINGS_CIK)] == [HOLDINGS_LEI]
    assert "not merged" in store.name_candidates(HOLDINGS_CIK)[0]["status"]
    exceptions = [a["asserted"]["extensions"]["gleif_parent_reporting_exception"]
                  for a in gleif_entity["assertions"] if "gleif_parent_reporting_exception" in a["asserted"]["extensions"]]
    assert sorted((e["level"], e["reason"]) for e in exceptions) == [("direct", "NATURAL_PERSONS"),
                                                                    ("ultimate", "NATURAL_PERSONS")]
    assert not any(r["schema"] == "Ownership" and r["target"] == HOLDINGS_LEI for r in store.relationships())


def test_conflicting_sources_stay_separate_assertions(store, tmp_path):
    # Test-made variant of the filing (not a real document): another percentage.
    variant = SEC.read_bytes().replace(b"<percentOfClass>32.6</percentOfClass>",
                                       b"<percentOfClass>30.1</percentOfClass>", 1)
    s = source(variant, record_id="variant-for-test.xml")
    before = store.dump()
    with store.transaction() as writer:
        writer.source(s)
        import_original(writer, s, variant)
    (holdings,) = [r for r in store.relationships(HOLDINGS_CIK) if r["schema"] == "Ownership"]
    assert sorted(a["asserted"]["properties"]["percentage"][0] for a in holdings["assertions"]) == ["30.1", "32.6"]
    assert len({a["source"]["sha256"] for a in holdings["assertions"]}) == 2
    entities, _ = ftm.export(store)
    exported = next(e for e in entities if e["id"] == holdings["rel_id"])
    assert sorted(exported["properties"]["percentage"]) == ["30.1", "32.6"]
    lost = {item["field"] for item in ftm.unrepresentable(store)}
    assert "which source asserted which value" in lost
    # Revoking the variant (e.g. its original was deleted) removes exactly what it contributed.
    assert store.revoke_source(s.sha256) == {"statements": 7, "assertions": 9, "relationships": 0,
                                             "entities": 0, "captures": 1, "sources": 1}
    assert store.dump() == before


def test_ftm_export_validates_and_round_trips(store, tmp_path):
    entities, sidecar = ftm.export(store)
    assert [p for e in entities for p in ftm.validate(e)] == []
    assert {e["schema"] for e in entities} == {"Document", "Person", "Company", "LegalEntity", "Directorship", "Ownership"}
    directorship = next(e for e in entities if e["schema"] == "Directorship" and e["properties"]["role"] == ["President"])
    assert directorship["properties"]["director"] == [DEVASINI_CIK]
    assert directorship["properties"]["proof"][0].startswith("oi-doc-")
    holdings = next(e for e in entities if e["id"] == HOLDINGS_LEI)
    assert holdings["properties"]["jurisdiction"] == ["sv"]  # FtM-normalized; original "SV" in the sidecar
    rebuilt = EntityStore(tmp_path / "rebuilt.sqlite3", scope="public")
    ftm.import_ftm(rebuilt, json.loads(json.dumps(entities)), json.loads(json.dumps(sidecar)))
    assert ftm.compare(store.dump(), rebuilt.dump()) == []
    lost = {item["field"] for item in ftm.unrepresentable(store)}
    assert {"exact quotation", "locator (byte range / JSON pointer)", "source SHA-256",
            "original value before FtM normalization"} <= lost


def test_ftm_validation_and_sidecar_consistency_failures(store, tmp_path):
    assert ftm.validate({"id": "bad id!", "schema": "Person", "properties": {"cikCode": ["1"]}}) == [
        "bad id!: not a valid FtM entity id", "bad id!: Person has no property 'cikCode'",
        "bad id!: required property 'name' missing"]
    assert "not in the mapped FtM subset" in ftm.validate({"id": "x", "schema": "Vessel", "properties": {}})[0]
    entities, sidecar = ftm.export(store)
    for entity in entities:
        if entity["id"] == DEVASINI_CIK:
            entity["properties"]["name"] = ["Someone Else"]
    with pytest.raises(ValueError):
        ftm.import_ftm(EntityStore(tmp_path / "x.sqlite3", scope="public"), entities, sidecar)


def analysis_record(body: bytes, quote: str, *, support=None):
    """Synthetic analysis record whose evidence location is what analyze-original's verifier reports."""
    check = Verifier(body, prepare(body, "text/xml"), "text/xml").check(quote)
    start = check.byte_start
    return {"analysis_id": "a1", "source": {"sha256": sha256(body).hexdigest(), "retrieval_id": "r1"},
            "model": {"model": "test-model", "endpoint_host": "models.example.test", "prompt_version": "general-extraction/v1"},
            "findings": [
                {"id": "f1", "type": "relationship", "quote": quote,
                 "content": {"subject": "Tether Holdings, S.A. de C.V.", "predicate": "files statement with",
                             "object": "Tether Investments, S.A. de C.V.", "attributes": {}},
                 "evidence": {"verified": True, "status": "exact_in_original", "byte_start": start,
                              "byte_end": start + len(quote)},
                 "semantic_support": support or {"status": "not_assessed"}},
                {"id": "f2", "type": "relationship", "quote": "invented text",
                 "content": {"subject": "A", "predicate": "owns", "object": "B", "attributes": {}},
                 "evidence": {"verified": False, "status": "not_found"}, "semantic_support": {"status": "not_assessed"}},
                {"id": "f3", "type": "claim", "quote": quote, "content": {"statement": "x"},
                 "evidence": {"verified": True, "status": "exact_in_original", "byte_start": start,
                              "byte_end": start + len(quote)}, "semantic_support": {"status": "not_assessed"}}]}


def test_llm_findings_keep_quotes_support_and_model_and_never_merge_by_name(store):
    body = SEC.read_bytes()
    s = source(body)
    record = analysis_record(body, "Tether Holdings, S.A. de C.V.")
    with store.transaction() as writer:
        skipped = import_analysis(writer, s, record, body, "text/xml")
    assert skipped == {"malformed": 0, "unverified": 1, "failed_verification": 0, "unsupported_type": 1}
    (link,) = [r for r in store.relationships() if r["schema"] == "UnknownLink"]
    # LLM-named entities are scoped to the document: not the CIK entities, only a name hint.
    assert link["source"].startswith("oi-name-") and link["source"] != HOLDINGS_CIK
    assert HOLDINGS_CIK in [c["entity_id"] for c in store.name_candidates(link["source"])]
    (a,) = link["assertions"]
    assert a["extractor"] == {"kind": "llm", "model": "test-model", "endpoint_host": "models.example.test",
                              "prompt_version": "general-extraction/v1", "analysis_id": "a1", "finding_id": "f1"}
    before = store.dump()
    judged = analysis_record(body, "Tether Holdings, S.A. de C.V.", support={"status": "supported"})
    judged["support_model"] = "judge"  # analyze-original records the support model with every verdict
    with store.transaction() as writer:
        import_analysis(writer, s, judged, body, "text/xml")
    after = store.dump()
    assert len(after["assertions"]) == len(before["assertions"])  # same evidence, verdict updated in place
    (link,) = [r for r in store.relationships() if r["schema"] == "UnknownLink"]
    assert link["assertions"][0]["support"] == {"status": "supported", "assessed_by": "judge"}
    other = source(b"another document", record_id="other.txt")
    with pytest.raises(ImportError_):
        with store.transaction() as writer:
            import_analysis(writer, other, record, b"another document")
    with pytest.raises(ImportError_):  # bytes that are not the analysed original
        with store.transaction() as writer:
            import_analysis(writer, s, record, body + b" ", "text/xml")


def test_claimed_verification_is_rechecked_against_the_original(store):
    """`verified: true` in an analysis file is a claim; a wrong quotation or byte range creates no assertion."""
    body = SEC.read_bytes()
    s = source(body)
    good = analysis_record(body, "Tether Holdings, S.A. de C.V.")
    f1 = good["findings"][0]
    start, end = f1["evidence"]["byte_start"], f1["evidence"]["byte_end"]
    tampered = []
    for quote, b_start, b_end in (("Tether Holdings, S.A. de C.X.", start, end),   # quotation not in the source
                                  (f1["quote"], start + 1, end + 1),               # shifted byte range
                                  (f1["quote"], start, end + 40),                  # range too long
                                  (f1["quote"], len(body) - 5, len(body) + 25),    # outside the original
                                  (f1["quote"], None, None)):                      # no range at all
        tampered.append({**f1, "id": f"t{len(tampered)}", "quote": quote,
                         "evidence": {"verified": True, "status": "exact_in_original",
                                      "byte_start": b_start, "byte_end": b_end}})
    before = store.dump()
    with store.transaction() as writer:
        skipped = import_analysis(writer, s, {**good, "findings": tampered}, body, "text/xml")
    assert skipped == {"malformed": 0, "unverified": 0, "failed_verification": 5, "unsupported_type": 0}
    after = store.dump()
    assert after["assertions"] == before["assertions"] and after["entities"] == before["entities"]
    assert not [r for r in store.relationships() if r["schema"] == "UnknownLink"]

    # the correct location is accepted and the status is the one determined here, not the file's
    with store.transaction() as writer:
        import_analysis(writer, s, {**good, "findings": [{**f1, "evidence": {**f1["evidence"],
                                                                            "status": "claimed-anything"}}]},
                        body, "text/xml")
    (link,) = [r for r in store.relationships() if r["schema"] == "UnknownLink"]
    assert link["assertions"][0]["quote_status"] == "exact_in_original"
    assert link["assertions"][0]["locator"] == {"bytes": [start, end]}


def test_offshore_leaks_rows_keep_row_provenance_and_links(tmp_path):
    # Synthetic rows in the published column layout; real headers are checked in CI.
    entities_csv = ("node_id,name,jurisdiction,sourceID,valid_until,internal_id\n"
                    "10001,EXAMPLE TRUST LTD,BVI,Panama Papers,The Panama Papers data is current through 2015,77\n")
    officers_csv = ("node_id,name,countries,sourceID,valid_until\n"
                    "20002,Jane Example,Italy,Panama Papers,The Panama Papers data is current through 2015\n"
                    "20003,Jane Example,Italy,Paradise Papers,The Paradise Papers data is current through 2014\n")
    relationships_csv = ("node_id_start,node_id_end,rel_type,link,status,start_date,end_date,sourceID\n"
                         "20002,10001,officer_of,shareholder of,,01-JAN-2010,,Panama Papers\n"
                         "20002,20003,same_name_as,same name as,,,,Paradise Papers\n"
                         "20002,30004,registered_address,registered address,,,,Panama Papers\n")
    store = EntityStore(tmp_path / "graph.sqlite3", scope="public")
    archive = source(b"zip bytes", "icij", "offshore-leaks-csv", record_id="full-oldb.LATEST.zip")
    for _ in range(2):
        with store.transaction() as writer:
            writer.source(archive)
            for member, text in (("nodes-entities.csv", entities_csv), ("nodes-officers.csv", officers_csv),
                                 (("relationships.csv"), relationships_csv)):
                import_csv(writer, archive, member, text)
    assert store.counts()["entities"] == 3 and store.counts()["relationships"] == 2
    jane = [e for e in store.find("Jane Example")]
    assert len(jane) == 2  # same name, different ICIJ nodes: not merged
    (holding,) = [r for r in store.relationships("oi-icij-20002") if r["target"] == "oi-icij-10001"]
    assert holding["schema"] == "UnknownLink" and holding["role_key"] == "officer of shareholder of"
    assert holding["assertions"][0]["locator"] == {"archive_member": "relationships.csv", "row": 2}
    assert check_header("nodes-entities.csv", ["node_id", "name", "new_column"])["unexpected"] == ["new_column"]
    with pytest.raises(ValueError):
        with store.transaction() as writer:
            import_csv(writer, archive, "relationships.csv", "start,end\n1,2\n")


def test_cli_import_show_export(tmp_path, capsys):
    authority = OperatorAuthority("t", "open-source-research", frozenset({Operation.READ, Operation.PERSIST}), "test")
    originals = OriginalStore(tmp_path / "store", rules=RULES, scope="public", public_providers=PUBLIC_PROVIDERS)
    ids = []
    for provider, kind, path in FIXTURES:
        record = OriginalRecord(path.read_bytes(), provider, kind, path.name, f"https://example.test/{path.name}",
                                f"https://example.test/{path.name}", "2026-10-24T12:00:00+00:00", None, 200, {})
        ids.append(originals.put(record, restrictions=public_restrictions(), authority=authority).retrieval.retrieval_id)
    common = ["--actor", "t", "--store", str(tmp_path / "store")]
    assert graph_cli.main(["import", *ids, *common]) == 0
    assert graph_cli.main(["import", *ids, *common]) == 0
    out = capsys.readouterr().out
    assert out.count("0 new assertion(s)") == len(FIXTURES)
    assert graph_cli.main(["show", "Devasini", "--json", *common]) == 0
    (devasini,) = json.loads(capsys.readouterr().out)
    roles = sorted(a["asserted"]["properties"]["role"][0] for r in devasini["relationships"]
                   if r["schema"] == "Directorship" for a in r["assertions"])
    assert roles == ["President", "Sole Administrator"]
    assert graph_cli.main(["show", "Nobody Of That Name", *common]) == 1
    graph = EntityStore(tmp_path / "store/graph.sqlite3", scope="public")
    assert all(json.loads(row[-1])["purpose"] == "open-source-research" for row in graph.dump()["sources"])
    assert graph_cli.main(["export-ftm", "--output", str(tmp_path / "ftm"), *common]) == 0
    lines = (tmp_path / "ftm/entities.ftm.json").read_text().splitlines()
    assert len(lines) == 18 and json.loads((tmp_path / "ftm/oi-sidecar.json").read_text())["ftm_version"] == "4.11.1"
    sec_object = next(p for p in (tmp_path / "store/objects").rglob("*")
                      if p.is_file() and p.read_bytes() == SEC.read_bytes())
    sec_object.write_bytes(b"tampered")
    capsys.readouterr()
    assert graph_cli.main(["import", ids[0], *common]) == 5


def _stored(tmp_path, restrictions_for):
    authority = OperatorAuthority("t", "open-source-research",
                                  frozenset({Operation.READ, Operation.PERSIST, Operation.DELETE}), "test")
    originals = OriginalStore(tmp_path / "store", rules=RULES, scope="public", public_providers=PUBLIC_PROVIDERS)
    ids = {}
    for provider, kind, path in FIXTURES:
        record = OriginalRecord(path.read_bytes(), provider, kind, path.name, f"https://example.test/{path.name}",
                                f"https://example.test/{path.name}", "2026-10-24T12:00:00+00:00", None, 200, {})
        ids[path.name] = originals.put(record, restrictions=restrictions_for(path), authority=authority
                                       ).retrieval.retrieval_id
    return originals, authority, ids, ["--actor", "t", "--store", str(tmp_path / "store")]


def test_restrictions_that_do_not_permit_reference_block_show_and_export(tmp_path, capsys):
    from open_intelligence.core.foundation import SourceRestrictions
    no_reference = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS,
                                                                         Operation.PERSIST}))
    _, _, ids, common = _stored(tmp_path, lambda p: no_reference if p == SEC else public_restrictions())
    assert graph_cli.main(["import", *ids.values(), *common]) == 0  # processing is permitted
    capsys.readouterr()
    assert graph_cli.main(["show", "Devasini", "--json", *common]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "do not permit reference" in out.err and "SEC.body" in out.err
    # the GLEIF entity itself is permitted, but its name candidate (shown with it) comes from the SEC filing
    assert graph_cli.main(["show", "984500967FB0F9003A22", *common]) == 2
    assert "SEC.body" in capsys.readouterr().err
    assert graph_cli.main(["export-ftm", "--output", str(tmp_path / "ftm"), *common]) == 2
    assert not (tmp_path / "ftm").exists() and "Not exported" in capsys.readouterr().err


def test_current_trusted_restrictions_and_deleted_originals_also_block(tmp_path, capsys, monkeypatch):
    from open_intelligence.core.foundation import SourceRestrictions
    originals, authority, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    assert graph_cli.main(["import", *ids.values(), *common]) == 0
    capsys.readouterr()
    # stored restrictions permit it, but the current trusted restrictions for SEC no longer do
    from open_intelligence.acquisition import sources
    narrowed = dict(sources.TRUSTED_RESTRICTIONS)
    narrowed["sec"] = SourceRestrictions("open-source-research", frozenset({Operation.READ, Operation.PROCESS}))
    monkeypatch.setattr(sources, "TRUSTED_RESTRICTIONS", narrowed)
    assert graph_cli.main(["show", "Devasini", *common]) == 2
    assert "do not permit reference" in capsys.readouterr().err
    monkeypatch.undo()
    # the original was deleted from the store: derived data is withheld until revoked
    originals.delete(ids["SEC.body"], authority=authority)
    assert graph_cli.main(["show", "Devasini", *common]) == 2
    assert "graph revoke-source" in capsys.readouterr().err
    assert graph_cli.main(["revoke-source", sha256(SEC.read_bytes()).hexdigest(), *common]) == 0
    assert graph_cli.main(["export-ftm", "--output", str(tmp_path / "ftm"), *common]) == 0


def test_cli_import_analysis_rechecks_evidence(tmp_path, capsys):
    originals, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    body = SEC.read_bytes()
    record = analysis_record(body, "Tether Holdings, S.A. de C.V.")
    record["source"]["retrieval_id"] = ids["SEC.body"]
    raw = body.index(b"Tether Holdings, S.A. de C.V.")  # verbatim bytes, but not document text the model saw
    record["findings"][0]["evidence"].update(byte_start=raw, byte_end=raw + 29)
    (tmp_path / "store/analyses").mkdir()
    (tmp_path / "store/analyses/analysis.json").write_text(json.dumps(record))
    assert graph_cli.main(["import-analysis", str(tmp_path / "store/analyses/analysis.json"), *common]) == 0
    out = capsys.readouterr().out
    assert "0 new" in out and "1 quotation(s) not confirmed at the stated byte range" in out
    assert EntityStore(tmp_path / "store/graph.sqlite3", scope="public").counts()["assertions"] == 0


def test_malformed_findings_are_not_imported(store):
    """Structural minimum for an assertion (ported from the removed Core admission): a known
    type and non-empty subject, predicate and object, or entity name and type."""
    body = SEC.read_bytes()
    s = source(body)
    record = analysis_record(body, "Tether Holdings, S.A. de C.V.")
    good = record["findings"][0]
    variants = [None, "text", {**good, "type": "unknown"}, {**good, "content": None},
                {**good, "content": {**good["content"], "predicate": ""}},
                {**good, "content": {**good["content"], "subject": "   "}},
                {**good, "content": {**good["content"], "object": ["B"]}},
                {**good, "type": "entity", "content": {"name": "", "entity_type": "person"}},
                {**good, "type": "entity", "content": {"name": "X"}},
                {**good, "evidence": "verified"}]
    record["findings"] = variants
    before = store.dump()
    with store.transaction() as writer:
        skipped = import_analysis(writer, s, record, body, "text/xml")
    assert skipped["malformed"] == len(variants) and store.dump() == before


@pytest.mark.parametrize("verdict,support_model", [
    ({"status": "supported"}, None),                  # no recorded support model
    ({"status": "proven true"}, "judge"),            # not a support status
    ("supported", "judge"),                           # not a verdict record
    ({"status": "supported"}, "   "),
])
def test_unattributed_or_malformed_support_verdicts_are_not_trusted(store, verdict, support_model):
    body = SEC.read_bytes()
    record = analysis_record(body, "Tether Holdings, S.A. de C.V.", support=None)
    record["findings"][0]["semantic_support"] = verdict
    if support_model is not None:
        record["support_model"] = support_model
    with store.transaction() as writer:
        import_analysis(writer, source(body), record, body, "text/xml")
    (link,) = [r for r in store.relationships() if r["schema"] == "UnknownLink"]
    assert link["assertions"][0]["support"]["status"] == "not_assessed"


@pytest.mark.parametrize("prefix", [b'<!DOCTYPE edgarSubmission [<!ENTITY x SYSTEM "file:///etc/passwd">]>',
                                    b'<!DOCTYPE edgarSubmission SYSTEM "https://unit.invalid/x.dtd">'])
def test_sec_import_refuses_declarations_and_writes_nothing(store, prefix):
    body = SEC.read_bytes().replace(b"<edgarSubmission", prefix + b"<edgarSubmission", 1)
    before = store.dump()
    with pytest.raises(ImportError_):
        with store.transaction() as writer:
            s = source(body)
            writer.source(s)
            import_original(writer, s, body)
    assert store.dump() == before

"""Paket 8 (regel-verborgen-2): the graph commands ask the blocks of the knowledge layer.

``graph show`` (text and ``--json``), ``graph import`` and ``graph import-analysis`` refuse an original whose text
version is blocked, here or in the public area; a search whose matches all rest on blocked originals answers exactly
as one that matches nothing (same text, same exit code); a blocked original is not named, not even by its digest or part
of it (owner decision 6), so no source name, record name, entity name, digest or quote of it is printed. The
names printed beside a relationship count: an original that only names a relationship's end refuses too. ``graph stats`` and ``graph revoke-source`` keep
working. Nothing is deleted from the entity store by a block. One marker word per field: visible while nothing
is blocked, gone afterwards."""

import json
from hashlib import sha256

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks
from open_intelligence.data.original_store import StoreError
from open_intelligence.graph import cli as graph_cli
from open_intelligence.graph.store import EntityStore, Evidence
from open_intelligence.knowledge.store import KnowledgeStore

from test_graph import SEC, _stored, analysis_record

AUTH = cli_common.operator_authority("t", {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                           Operation.REFERENCE, Operation.DELETE})
SEC_SHA = sha256(SEC.read_bytes()).hexdigest()
# one marker word per field of what the graph prints about the SEC filing
MARKERS = {"record name": "SEC.body", "entity name": "Devasini", "record kind": "filing-document",
           "quote": "Tether Holdings", "role": "president"}


def _ctx(tmp_path):
    return cli_common.context(str(tmp_path / "store"), None)


def _block(tmp_path, sha=SEC_SHA):
    knowledge = KnowledgeStore(_ctx(tmp_path), AUTH)
    version = knowledge.prepare_text(sha, actor="t")
    knowledge.block("text_version", version["id"], reason="privacy", actor="t")
    assert _ctx(tmp_path).original_blocked(sha)


def _run(capsys, *argv):
    code = graph_cli.main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def _imported(tmp_path, capsys):
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    assert _run(capsys, "import", *ids.values(), *common)[0] == 0
    return ids, common


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_show_refuses_a_blocked_original_and_does_not_name_it(tmp_path, capsys, as_json):
    ids, common = _imported(tmp_path, capsys)
    extra = ["--json"] if as_json else []
    code, out, err = _run(capsys, "show", "Devasini", *extra, *common)
    assert code == 0 and err == ""
    for field, marker in MARKERS.items():
        assert marker in out, field                       # visible while nothing is blocked
    nothing = _run(capsys, "show", "Nichtsdergleichen", *extra, *common)
    _block(tmp_path)
    code, out, err = _run(capsys, "show", "Devasini", *extra, *common)
    for field, marker in MARKERS.items():                 # gone once it is blocked (the query itself is echoed)
        assert marker not in out.replace("'Devasini'", "") + err, field
    # every match rests on the blocked filing alone: the answer of a search that matches nothing (decision 6)
    assert (code, out, err) == (nothing[0], nothing[1].replace("Nichtsdergleichen", "Devasini"), nothing[2])
    assert (code, out, err) == (cli_common.NOTHING, "No entity matches 'Devasini'.\n", "")
    # an entity read from the blocked filing only through its name candidate is refused as well
    code, out, err = _run(capsys, "show", "984500967FB0F9003A22", *extra, *common)
    assert code == 2 and out == "" and "SEC.body" not in err and "blocked" in err


def test_nothing_is_deleted_from_the_entity_store_and_stats_and_revoke_still_work(tmp_path, capsys):
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    before = graph.dump()
    _block(tmp_path)
    assert _run(capsys, "show", "Devasini", *common)[0] == cli_common.NOTHING
    assert graph.dump() == before                        # the block hides; it deletes nothing (README)
    code, out, _ = _run(capsys, "stats", *common)
    assert code == 0 and json.loads(out) == graph.counts()
    code, out, _ = _run(capsys, "revoke-source", SEC_SHA, *common)
    assert code == 0 and "Removed:" in out
    assert SEC_SHA not in {row[0] for row in graph.dump()["sources"]}


def test_an_unrelated_block_does_not_hide_other_entities(tmp_path, capsys):
    ids, common = _imported(tmp_path, capsys)
    gleif = [p for p in ids if p.startswith("G2-")]
    other = _ctx(tmp_path).find_original(ids[gleif[0]], authority=AUTH)[1].sha256
    code, before, _ = _run(capsys, "show", "Devasini", *common)
    assert code == 0
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    entities = graph.find("Devasini")
    for entity in entities:
        entity["relationships"] = graph.relationships(entity["entity_id"])
        entity["name_candidates"] = graph.name_candidates(entity["entity_id"])
    from open_intelligence.graph import disclosure      # imported here, so the file also runs on the base
    if other in disclosure.shown_sources(graph, entities):
        pytest.skip("the fixture's Devasini entity reads this GLEIF record")
    _block(tmp_path, other)
    assert _run(capsys, "show", "Devasini", *common)[1:] == (before, "")


def test_import_refuses_a_blocked_original_and_keeps_nothing_of_it(tmp_path, capsys):
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    _block(tmp_path)
    code, out, err = _run(capsys, "import", ids["SEC.body"], *common)
    assert code == 2 and out == ""
    assert "blocked" in err and "SEC.body" not in err and "sec" not in err and SEC_SHA[:8] not in err
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    assert SEC_SHA not in {row[0] for row in graph.dump()["sources"]}
    # another, unblocked original is imported as before
    assert _run(capsys, "import", ids["G1.body"], *common)[0] == 0


def test_import_asks_again_under_the_deletion_lock(tmp_path, capsys, monkeypatch):
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    real = graph_cli._read

    def read_then_block(*args, **kwargs):   # blocked after it was read, before the import writes
        result = real(*args, **kwargs)
        _block(tmp_path)
        return result
    monkeypatch.setattr(graph_cli, "_read", read_then_block)
    code, out, err = _run(capsys, "import", ids["SEC.body"], *common)
    assert code == 2 and out == "" and "blocked" in err and "SEC.body" not in err
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    assert SEC_SHA not in {row[0] for row in graph.dump()["sources"]}


def test_import_analysis_refuses_a_blocked_original(tmp_path, capsys):
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    body = SEC.read_bytes()
    record = analysis_record(body, "Tether Holdings, S.A. de C.V.")
    record["source"]["retrieval_id"] = ids["SEC.body"]
    (tmp_path / "store/analyses").mkdir()
    path = tmp_path / "store/analyses/analysis.json"
    path.write_text(json.dumps(record))
    _block(tmp_path)
    code, out, err = _run(capsys, "import-analysis", str(path), *common)
    assert code == 2 and out == "" and "blocked" in err and "Tether" not in err
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    assert graph.dump()["assertions"] == []


def test_unreadable_block_data_refuses_show_and_import(tmp_path, capsys, monkeypatch):
    ids, common = _imported(tmp_path, capsys)

    def damaged(directory, sha256s):
        raise StoreError("store_unavailable", "block data cannot be read")
    monkeypatch.setattr(blocks, "blocked_among_in", damaged)
    code, out, _ = _run(capsys, "show", "Devasini", *common)
    assert code == 2 and out == ""
    code, out, _ = _run(capsys, "import", ids["G1.body"], *common)
    assert code == 2 and out == ""


def test_a_block_in_the_public_area_holds_for_a_workspace_graph(tmp_path, capsys):
    from open_intelligence.data.scope import WorkspaceRegistry
    ids, common = _imported(tmp_path, capsys)
    WorkspaceRegistry(tmp_path / "store").create("fall", actor="t", purpose="open-source-research")
    ws = [*common, "--workspace", "fall"]
    assert _run(capsys, "import", ids["SEC.body"], *ws)[0] == 0
    code, out, _ = _run(capsys, "show", "Devasini", *ws)
    assert code == 0 and "SEC.body" in out
    _block(tmp_path)                                      # blocked in the public area
    code, out, err = _run(capsys, "show", "Devasini", *ws)
    assert (code, out, err) == (cli_common.NOTHING, "No entity matches 'Devasini'.\n", "")


def test_import_analysis_asks_again_under_the_deletion_lock(tmp_path, capsys, monkeypatch):
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    record = analysis_record(SEC.read_bytes(), "Tether Holdings, S.A. de C.V.")
    record["source"]["retrieval_id"] = ids["SEC.body"]
    (tmp_path / "store/analyses").mkdir()
    path = tmp_path / "store/analyses/analysis.json"
    path.write_text(json.dumps(record))
    real = graph_cli._read

    def read_then_block(*args, **kwargs):
        result = real(*args, **kwargs)
        _block(tmp_path)
        return result
    monkeypatch.setattr(graph_cli, "_read", read_then_block)
    code, out, err = _run(capsys, "import-analysis", str(path), *common)
    assert code == 2 and out == "" and "blocked" in err and "Tether" not in err
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    assert graph.dump()["assertions"] == [] and SEC_SHA not in {row[0] for row in graph.dump()["sources"]}


def test_the_bytes_of_a_blocked_original_are_not_read_for_an_import(tmp_path, capsys, monkeypatch):
    from open_intelligence.data.original_store import OriginalStore
    _, _, ids, common = _stored(tmp_path, lambda p: public_restrictions())
    _block(tmp_path)
    real, read = OriginalStore.read, []

    def spy(self, retrieval_id, *args, **kwargs):
        read.append(retrieval_id)
        return real(self, retrieval_id, *args, **kwargs)
    monkeypatch.setattr(OriginalStore, "read", spy)
    assert _run(capsys, "import", ids["SEC.body"], *common)[0] == 2
    assert ids["SEC.body"] not in read


ENDPOINT_MARK = "AAAZEBRAMARK"   # sorts before every other name: it is the name printed beside the relationship


def _relationship_named_by_another_original(tmp_path, capsys):
    """A relationship read from the SEC filing whose end gets the marker name from another original only, which
    contributes nothing else to what ``graph show`` prints about the relationship's source entity."""
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    relationship = graph.relationships()[0]
    assert {a["source"]["sha256"] for a in relationship["assertions"]} == {SEC_SHA}
    shown = graph.find(relationship["source"])
    assert [e["entity_id"] for e in shown] == [relationship["source"]]
    before = set()
    for entity in shown:
        before.update(a["source"]["sha256"] for a in entity["assertions"])
        for r in graph.relationships(entity["entity_id"]):
            before.update(a["source"]["sha256"] for a in r["assertions"])
        before.update(a["source"]["sha256"] for c in graph.name_candidates(entity["entity_id"])
                      for a in graph.entity(c["entity_id"])["assertions"])
    other = sorted({row[0] for row in graph.dump()["sources"]} - before)[0]
    with graph.transaction() as writer:
        writer.assert_entity(relationship["target"], Evidence(other, {"bytes": [0, 4]}, None, "registry_field",
                                                              {"kind": "registry-field"}), {"name": [ENDPOINT_MARK]})
    return relationship, other, common


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_relationship_end_named_only_by_a_blocked_original_is_not_shown(tmp_path, capsys, as_json):
    relationship, other, common = _relationship_named_by_another_original(tmp_path, capsys)
    extra = ["--json"] if as_json else []
    code, out, err = _run(capsys, "show", relationship["source"], *extra, *common)
    assert code == 0 and ENDPOINT_MARK in out                 # visible while nothing is blocked
    _block(tmp_path, other)
    code, out, err = _run(capsys, "show", relationship["source"], *extra, *common)
    assert code == 2 and out == "" and ENDPOINT_MARK not in err and other[:8] not in err
    assert "1 contributing original(s) blocked" in err


def test_export_ftm_refuses_a_blocked_original_without_naming_it(tmp_path, capsys):
    ids, common = _imported(tmp_path, capsys)
    code, out, err = _run(capsys, "export-ftm", "--output", str(tmp_path / "ftm"), *common)
    assert code == 0 and "Devasini" in (tmp_path / "ftm" / "entities.ftm.json").read_text()
    _block(tmp_path)
    code, out, err = _run(capsys, "export-ftm", "--output", str(tmp_path / "ftm2"), *common)
    assert code == 2 and out == "" and not (tmp_path / "ftm2").exists()
    assert "1 contributing original(s) blocked" in err and "graph revoke-source" in err
    for marker in (*MARKERS.values(), SEC_SHA[:8], "sha256 "):
        assert marker not in err


def test_the_disclosure_rule_lives_in_one_module_for_every_command():
    from open_intelligence.graph import disclosure
    assert not hasattr(graph_cli, "disclosure_problems") and not hasattr(graph_cli, "_refuse_blocked")
    assert graph_cli.disclosure is disclosure


def _all_sources_around(graph, entity_id):
    """Every original that contributes anything to the entity, its relationships, its name candidates or any
    relationship end (a superset of what ``graph show`` prints), computed here without ``graph.disclosure``."""
    found = {a["source"]["sha256"] for a in graph.entity(entity_id)["assertions"]}
    for r in graph.relationships(entity_id):
        found.update(a["source"]["sha256"] for a in r["assertions"])
        for end in (r["source"], r["target"]):
            found.update(a["source"]["sha256"] for a in graph.entity(end)["assertions"])
    for c in graph.name_candidates(entity_id):
        found.update(a["source"]["sha256"] for a in graph.entity(c["entity_id"])["assertions"])
    return found


def _mark_name(graph, entity_id, sha):
    with graph.transaction() as writer:
        writer.assert_entity(entity_id, Evidence(sha, {"bytes": [0, 4]}, None, "registry_field",
                                                 {"kind": "registry-field"}), {"name": [ENDPOINT_MARK]})


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_relationship_source_end_named_only_by_a_blocked_original_is_not_shown(tmp_path, capsys, as_json):
    """The mirror of the test above: the marker names the relationship's source end, ``graph show`` asks for
    the target entity."""
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    relationship = graph.relationships()[0]
    assert [e["entity_id"] for e in graph.find(relationship["target"])] == [relationship["target"]]
    unused = {row[0] for row in graph.dump()["sources"]} - _all_sources_around(graph, relationship["target"])
    other = sorted(unused)[0]
    _mark_name(graph, relationship["source"], other)
    extra = ["--json"] if as_json else []
    code, out, err = _run(capsys, "show", relationship["target"], *extra, *common)
    assert code == 0 and ENDPOINT_MARK in out                 # visible while nothing is blocked
    _block(tmp_path, other)
    code, out, err = _run(capsys, "show", relationship["target"], *extra, *common)
    assert code == 2 and out == "" and ENDPOINT_MARK not in err and other[:8] not in err
    assert "1 contributing original(s) blocked" in err


def test_a_blocked_original_whose_capture_is_broken_is_still_not_named(tmp_path, capsys):
    """A blocked original is only counted, never put through the capture check, whose message would name its
    provider, record and digest prefix."""
    import re
    import sqlite3
    ids, common = _imported(tmp_path, capsys)
    _block(tmp_path)
    db = sqlite3.connect(_ctx(tmp_path).graph_path)
    with db:
        db.execute("UPDATE source_captures SET retrieval_id = 'broken' WHERE sha256 = ?", (SEC_SHA,))
    db.close()
    for argv in [("show", "Devasini"), ("show", "Devasini", "--json")]:   # matches resting on it alone: no match
        assert _run(capsys, *argv, *common) == (cli_common.NOTHING, "No entity matches 'Devasini'.\n", ""), argv
    runs = [("show", "984500967FB0F9003A22"), ("export-ftm", "--output", str(tmp_path / "ftm"))]
    for argv in runs:
        code, out, err = _run(capsys, *argv, *common)
        assert code == 2 and out == "", argv
        assert "1 contributing original(s) blocked" in err, argv
        assert "SEC.body" not in err and "filing-document" not in err, argv      # record name and kind
        assert not re.search(r"\bsec\b", err, re.IGNORECASE), argv               # provider name
        assert SEC_SHA[:16] not in err and SEC_SHA[:8] not in err and "sha256 " not in err, argv


def test_a_relationship_end_beyond_the_first_portion_named_by_a_blocked_original_is_not_shown(tmp_path, capsys):
    """More than 500 relationship ends: the names are looked up in portions; the only end named by the blocked
    original lies beyond the first portion."""
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    relationship = graph.relationships()[0]
    shown = relationship["source"]
    rel_sha = {a["source"]["sha256"] for a in relationship["assertions"]}.pop()
    ends = [f"oi-zz-{n:04d}" for n in range(600)]             # sort after every fixture id
    evidence = Evidence(rel_sha, {"bytes": [0, 4]}, None, "registry_field", {"kind": "registry-field"})
    with graph.transaction() as writer:
        for end in ends:
            writer.entity("LegalEntity", entity_id=end)
            writer.assert_relationship("Ownership", shown, end, evidence, {})
    unused = {row[0] for row in graph.dump()["sources"]} - _all_sources_around(graph, shown)
    other = sorted(unused)[0]
    _mark_name(graph, ends[-1], other)
    endpoints = {shown, *ends} | {e for r in graph.relationships(shown) for e in (r["source"], r["target"])}
    assert sorted(endpoints).index(ends[-1]) >= 500           # beyond the first portion
    code, out, err = _run(capsys, "show", shown, *common)
    assert code == 0 and ENDPOINT_MARK in out                 # visible while nothing is blocked
    _block(tmp_path, other)
    for extra in ([], ["--json"]):
        code, out, err = _run(capsys, "show", shown, *extra, *common)
        assert code == 2 and out == "" and ENDPOINT_MARK not in err and other[:8] not in err
        assert "1 contributing original(s) blocked" in err


def test_a_match_is_left_out_only_when_every_matched_statement_rests_on_a_blocked_original():
    """Marker word: match. ``disclosure.matches``: a name match stays while one of the originals of its matched
    statements is not blocked, whatever the entity's other assertions rest on; a match by id or identifier (None)
    stays while one of the entity's assertions is not blocked; one without assertions matched by its id rests on
    nothing blocked and stays; with nothing blocked the list is returned as it is."""
    from open_intelligence.graph import disclosure

    class Ctx:
        def __init__(self, blocked):
            self.blocked = frozenset(blocked)

        def blocked_among(self, shas):
            return self.blocked & set(shas)

    def entity(name, *shas):
        return {"entity_id": name, "assertions": [{"source": {"sha256": sha}} for sha in shas]}
    found = [entity("mixed", "a", "b"), entity("blocked", "a", "a"), entity("bare"), entity("free", "c"),
             entity("named-by-blocked", "a", "c"), entity("named-by-both", "a", "c")]
    matched = {"mixed": None, "blocked": None, "bare": None, "free": frozenset({"c"}),
               "named-by-blocked": frozenset({"a"}), "named-by-both": frozenset({"a", "c"})}
    assert [e["entity_id"] for e in disclosure.matches(Ctx({"a"}), found, matched)] == [
        "mixed", "bare", "free", "named-by-both"]
    assert disclosure.matches(Ctx(()), found, matched) is found
    assert disclosure.matches(Ctx({"a", "b", "c"}), found, matched) == [found[2]]


NAME_MARK = "QQQNAMENSMARKE"


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_name_given_only_by_a_blocked_original_matches_nothing(tmp_path, capsys, as_json):
    """An entity whose other properties come from a visible original gets a name from another original only; once
    that original is blocked, a search for the name answers as one that matches nothing (not a refusal that says a
    blocked original contributed)."""
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    entity_id = graph.relationships()[0]["target"]
    unused = {row[0] for row in graph.dump()["sources"]} - _all_sources_around(graph, entity_id)
    other = sorted(unused)[0]
    with graph.transaction() as writer:
        writer.assert_entity(entity_id, Evidence(other, {"bytes": [0, 4]}, None, "registry_field",
                                                 {"kind": "registry-field"}), {"alias": [NAME_MARK]})
    assert {a["source"]["sha256"] for a in graph.entity(entity_id)["assertions"]} - {other}   # other properties
    extra = ["--json"] if as_json else []
    code, out, err = _run(capsys, "show", NAME_MARK, *extra, *common)
    assert code == 0 and NAME_MARK in out and entity_id in out          # visible before the block
    nothing = _run(capsys, "show", "Nichtsdergleichen", *extra, *common)
    _block(tmp_path, other)
    code, out, err = _run(capsys, "show", NAME_MARK, *extra, *common)
    assert (code, out, err) == (nothing[0], nothing[1].replace("Nichtsdergleichen", NAME_MARK), nothing[2])
    assert (code, out, err) == (cli_common.NOTHING, f"No entity matches {NAME_MARK!r}.\n", "")
    # asked by its id, the entity is found and refused: its alias rests on the blocked original (not named)
    code, out, err = _run(capsys, "show", entity_id, *extra, *common)
    assert code == 2 and out == "" and NAME_MARK not in err and other[:8] not in err


@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
def test_a_relationship_end_named_by_an_original_that_does_not_permit_disclosure_refuses(tmp_path, capsys,
                                                                                         monkeypatch, as_json):
    """Q4 (a tightening, README): the original that only names a relationship's end is not blocked, but its rules
    do not permit ``reference`` here; ``graph show`` refuses, as for any other contributing original."""
    from open_intelligence.data.original_store import OriginalStore
    relationship, other, common = _relationship_named_by_another_original(tmp_path, capsys)
    extra = ["--json"] if as_json else []
    assert _run(capsys, "show", relationship["source"], *extra, *common)[0] == 0
    real = OriginalStore.check

    def refuse_reference(self, retrieval, operation, *args, **kwargs):
        if retrieval.sha256 == other and operation == Operation.REFERENCE:
            raise StoreError("not_permitted", "the restrictions of this original do not permit reference")
        return real(self, retrieval, operation, *args, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", refuse_reference)
    code, out, err = _run(capsys, "show", relationship["source"], *extra, *common)
    assert code == 2 and out == "" and ENDPOINT_MARK not in err and "do not permit reference" in err
    assert not _ctx(tmp_path).original_blocked(other)


def test_a_name_found_by_its_normalised_form_rests_on_its_own_original(tmp_path, capsys):
    """A search that finds a name only by its normalised form (accents, punctuation): the match rests on the
    original that gives that name, as for a match by the plain text. Another original blocked changes nothing; the
    name's own original blocked leaves no match."""
    ids, common = _imported(tmp_path, capsys)
    graph = EntityStore(_ctx(tmp_path).graph_path, scope="public")
    entity_id = graph.relationships()[0]["target"]
    unused = sorted({row[0] for row in graph.dump()["sources"]} - _all_sources_around(graph, entity_id))
    assert len(unused) >= 2
    own, unrelated = unused[0], unused[1]
    with graph.transaction() as writer:
        writer.assert_entity(entity_id, Evidence(own, {"bytes": [0, 4]}, None, "registry_field",
                                                 {"kind": "registry-field"}), {"alias": ["Qüx-Namensmarke"]})
    assert graph.find_matched("qux namensmarke") == {entity_id: frozenset({own})}     # by the normalised form only
    code, before, err = _run(capsys, "show", "qux namensmarke", *common)
    assert code == 0 and entity_id in before
    _block(tmp_path, unrelated)
    assert _run(capsys, "show", "qux namensmarke", *common) == (0, before, "")
    _block(tmp_path, own)
    assert _run(capsys, "show", "qux namensmarke", *common) == (
        cli_common.NOTHING, "No entity matches 'qux namensmarke'.\n", "")

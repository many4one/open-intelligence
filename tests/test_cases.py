"""Cases: members in the case database, generated comparison orders and the case command."""

import json
import socket

import pytest

from open_intelligence.documents import source_text
from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions, public_restrictions
from open_intelligence.cases import cli as case_cli
from open_intelligence.cases.store import CaseError, CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("cases tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, text, name, workspace=None):
    # K1 (ADR-079): the pages of a comparison are an output to third parties, and an internal upload without a
    # public origin is not passed on (tests/test_k1_regressions.py). The documents of these tests are files
    # downloaded from a public page, as ``originals import --public-url`` records them; until K1 they were
    # stored without that origin, which the compare pages did not look at.
    metadata = {} if workspace is None else {"public_url": f"https://example.test/{name}"}
    record = OriginalRecord(text.encode(), "sec" if workspace is None else LOCAL_FILE, "document", name,
                            f"https://example.test/{name}", f"https://example.test/{name}",
                            "2026-11-17T10:00:00+00:00", "text/plain", 200, metadata)
    restrictions = public_restrictions() if workspace is None else private_file_restrictions()
    return context(root, workspace).originals().put(record, restrictions=restrictions,
                                                    authority=AUTHORITY).retrieval


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    WorkspaceRegistry(root).create("anderer", actor="tester", purpose="test", protection="standard")
    return root


def cli(root, *argv, workspace="fall"):
    return case_cli.main([*argv, "--actor", "tester", "--store", str(root)]
                         + (["--workspace", workspace] if workspace else []))


def test_members_are_resolved_by_hash_prefix_and_record_how_they_were_found(root):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    law = put(root, "Gesetz: " + SHARED, "gesetz.txt")  # public original, readable from the workspace
    store = CaseStore(context(root, "fall"))
    store.create("fall-1", title="Testfall", question="Wer hat mitgewirkt?", anchor="dip-vorgang:1", actor="tester")
    member = store.add("fall-1", letter.sha256[:12], role="source", label="Brief", authority=AUTHORITY,
                       actor="tester", found_by=FoundBy.from_json({"method": "manual", "detail": "aus Akten"}))
    assert member.sha256 == letter.sha256 and member.retrieval_id == letter.retrieval_id
    store.add("fall-1", law.sha256, role="target", label="Gesetz", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.from_json({"method": "manual"}))
    assert [m.role for m in store.members("fall-1")] == ["source", "target"]
    assert store.members("fall-1")[0].found_by.as_json() == {"method": "manual", "detail": "aus Akten"}
    with pytest.raises(CaseError, match="already"):
        store.add("fall-1", law.sha256, role="target", label="nochmal", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual"}))


def test_originals_of_another_workspace_cannot_join_a_case(root):
    hidden = put(root, "Geheim: " + SHARED, "geheim.txt", "anderer")
    store = CaseStore(context(root, "fall"))
    store.create("fall-1", title="T", actor="tester")
    with pytest.raises(source_text.OriginalError, match="no stored original"):
        store.add("fall-1", hidden.sha256, role="source", label="x", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual"}))


def test_cases_are_separate_per_area(root):
    CaseStore(context(root, "fall")).create("fall-1", title="T", actor="tester")
    assert CaseStore(context(root, "anderer")).list() == []
    assert CaseStore(context(root, None)).list() == []


@pytest.mark.parametrize("name", ["", "Großbuchstaben", "mit leer", "-start", "x" * 65])
def test_case_names_are_restricted(root, name):
    with pytest.raises(CaseError):
        CaseStore(context(root, "fall")).create(name, title="T", actor="tester")


def test_order_uses_confirmed_members_in_the_order_they_were_added(root):
    docs = [put(root, f"Dokument {n}: " + SHARED, f"d{n}.txt", "fall") for n in range(4)]
    store = CaseStore(context(root, "fall"))
    store.create("f", title="T", question="Q", actor="tester", min_tokens=9)
    for doc, role, status in zip(docs, ("target", "source", "target", "hint"),
                                 ("confirmed", "confirmed", "proposed", "confirmed")):
        store.add("f", doc.sha256, role=role, label=doc.record_id, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual"}), status=status, link="https://example.test/x.pdf")
    order = store.order("f", workspace="fall")
    assert [s["label"] for s in order["sources"]] == ["d1.txt"]
    assert [t["label"] for t in order["targets"]] == ["d0.txt"]  # proposed target and hint left out
    assert order["case"] == "f" and order["workspace"] == "fall" and order["settings"] == {"min_tokens": 9}
    proposed = next(m for m in store.members("f") if m.status == "proposed")
    store.review("f", [proposed.id], "confirmed", actor="tester")
    assert [t["label"] for t in store.order("f", workspace="fall")["targets"]] == ["d0.txt", "d2.txt"]


def test_target_kind_comes_from_how_the_version_was_found(root):
    docs = [put(root, f"Fassung {n}: " + SHARED, f"v{n}.txt", "fall") for n in range(7)]
    store = CaseStore(context(root, "fall"))
    store.create("f", title="T", actor="tester")
    found = [{"method": "lobbyregister-draft-bill", "date": "2026-04-27"},
             {"method": "dip-procedure", "position": "Gesetzentwurf", "date": "2026-05-15"},
             {"method": "dip-procedure", "position": "Beschlussempfehlung und Bericht", "date": "2026-07-08"},
             {"method": "dip-procedure", "position": "Unterrichtung über Gesetzesbeschluss des BT", "date": "2026-07-10"},
             {"method": "manual", "kind": "gesetzentwurf", "date": "2026-06-08"},
             {"method": "manual", "date": "2026-08-01"},  # no kind: stays a whole text as before
             {"method": "dip-procedure", "position": "Unterrichtung über Stellungnahme des BR", "date": "2026-06-18"}]
    for doc, found_by in zip(docs, found):
        store.add("f", doc.sha256, role="target", label=doc.record_id, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json(found_by))
    source = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    store.add("f", source.sha256, role="source", label="Brief", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.from_json({"method": "manual"}))
    targets = store.order("f", workspace="fall")["targets"]
    assert [(t["label"], t.get("kind")) for t in targets] == [
        ("v0.txt", "referentenentwurf"), ("v1.txt", "gesetzentwurf"), ("v4.txt", "gesetzentwurf"),
        ("v6.txt", None), ("v2.txt", "beschlussempfehlung"), ("v3.txt", "gesetzesbeschluss"), ("v5.txt", None)]
    assert "kind" not in store.order("f", workspace="fall")["sources"][0]


def test_kind_is_only_for_targets_and_only_known_kinds(root):
    doc = put(root, SHARED, "d.txt", "fall")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="T", actor="tester")
    with pytest.raises(CaseError, match="only for a target"):
        store.add("f", doc.sha256, role="source", label="S", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual", "kind": "gesetzentwurf"}))
    with pytest.raises(CaseError, match="kind must be one of"):
        store.add("f", doc.sha256, role="target", label="T", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual", "kind": "synopse"}))


def test_order_kind_is_checked_and_carried_into_the_result(root, tmp_path, capsys):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    law = put(root, "Gesetz: " + SHARED, "gesetz.txt")
    order = {"format": comparison.ORDER_FORMAT, "title": "F", "workspace": "fall", "settings": {"min_tokens": 8},
             "sources": [{"label": "Brief", "sha256": letter.sha256}],
             "targets": [{"label": "Gesetz", "sha256": law.sha256, "kind": "gesetzesbeschluss"}]}
    path = tmp_path / "order.json"
    path.write_text(json.dumps(order))
    assert cli(root, "import", "f", str(path)) == 0
    assert cli(root, "show", "f") == 0
    assert "Gesetz  [gesetzesbeschluss]" in capsys.readouterr().out
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    assert [d.get("kind") for d in record["documents"]] == [None, "gesetzesbeschluss"]
    for bad in ({"targets": [{"label": "G", "sha256": law.sha256, "kind": "synopse"}]},
                {"sources": [{"label": "B", "sha256": letter.sha256, "kind": "gesetzentwurf"}]}):
        path.write_text(json.dumps({**order, **bad}))
        with pytest.raises(comparison.OrderError, match="kind"):
            comparison.load_order(path)


def test_result_holds_the_structure_of_versions_with_a_kind(root, tmp_path):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    draft = put(root, "Entwurf\n§ 1\nZweck\n" + SHARED + ".\n§ 2\nInkrafttreten\nDas Gesetz tritt in Kraft.\n"
                "Begründung\nZu § 1 (Zweck)\nErläutert den Zweck.\n", "entwurf.txt")
    plain = put(root, "Gesetz: " + SHARED, "gesetz.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "F", "workspace": "fall",
                                "settings": {"min_tokens": 8}, "sources": [{"label": "Brief", "sha256": letter.sha256}],
                                "targets": [{"label": "Entwurf", "sha256": draft.sha256, "kind": "gesetzentwurf"},
                                            {"label": "Gesetz", "sha256": plain.sha256}]}))
    assert cli(root, "import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    documents = json.loads((out / "ergebnis.json").read_text())["documents"]
    structured = documents[1]["structure"]
    assert [(p["number"], p["title"]) for p in structured["articles"][0]["provisions"]] == [
        ("1", "Zweck"), ("2", "Inkrafttreten")]
    assert [(e["number"], e["heading"]) for e in structured["explanations"]] == [("1", "Zu § 1 (Zweck)")]
    assert "structure" not in documents[0] and "structure" not in documents[2]  # source; target without kind


def test_result_holds_the_history_across_versions_not_the_synopsis(root, tmp_path):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    law = "§ 1\nZweck\n" + SHARED + ".\n§ 2\nInkrafttreten\nDas Gesetz tritt in Kraft.\n"
    draft = put(root, law, "entwurf.txt")
    synopsis = put(root, "Synopse\n§ 1\nZweck\nunverändert\n", "synopse.txt")
    final = put(root, law.replace("Das Gesetz tritt", "Dieses Gesetz tritt morgen"), "beschluss.txt")
    targets = [{"label": "Entwurf", "sha256": draft.sha256, "kind": "gesetzentwurf", "date": "2026-01-01"},
               {"label": "Synopse", "sha256": synopsis.sha256, "kind": "beschlussempfehlung", "date": "2026-02-01"},
               {"label": "Beschluss", "sha256": final.sha256, "kind": "gesetzesbeschluss", "date": "2026-03-01"}]
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "F", "workspace": "fall",
                                "settings": {"min_tokens": 8}, "sources": [{"label": "Brief", "sha256": letter.sha256}],
                                "targets": targets}))
    assert cli(root, "import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    assert record["history"]["versions"] == ["T1", "T3"]  # the Beschlussempfehlung is no version
    assert record["history"]["skipped"] == []
    states = {c["steps"][0]["number"]: [s["state"] for s in c["steps"]] for c in record["history"]["chains"]}
    assert states == {"1": ["erste Fassung", "unverändert"], "2": ["erste Fassung", "geändert"]}


LAW_V1 = ("§ 1\nZiel\nZiel ist die Versorgungssicherheit mit Strom in Deutschland.\n"
          "§ 2\nVerfahren\nGebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben. Die Frist "
          "für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des Gebotstermins.\n")
LAW_V2 = ("§ 1\nZiel\nZiel ist die Versorgungssicherheit mit Strom in Deutschland.\n"
          "§ 2\nElektronische Gebote\nGebote werden elektronisch über die Plattform der Bundesnetzagentur abgegeben.\n"
          "§ 3\nFrist\nDie Frist für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des Gebotstermins.\n")


def test_cli_matches_lists_proposals_and_match_records_a_decision(root, tmp_path, capsys):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    v1, v2 = put(root, LAW_V1, "v1.txt"), put(root, LAW_V2, "v2.txt")
    assert cli(root, "create", "f", "--title", "T", "--min-tokens", "8") == 0
    assert cli(root, "add", "f", letter.sha256, "--role", "source", "--label", "Brief") == 0
    assert cli(root, "add", "f", v1.sha256, "--role", "target", "--label", "Entwurf", "--kind", "gesetzentwurf") == 0
    assert cli(root, "add", "f", v2.sha256, "--role", "target", "--label", "Beschluss", "--kind",
               "gesetzesbeschluss") == 0
    capsys.readouterr()
    assert cli(root, "matches", "f") == 0
    shown = capsys.readouterr().out
    assert "T1 Artikel – § 2 Verfahren → T2 Artikel – § 3 Frist" in shown and "to decide" in shown
    assert "split: T2 § 2 Elektronische Gebote from T1 § 2" in shown
    assert cli(root, "match", "f", "T1", "§ 2", "T2", "§ 3", "--same") == 0
    assert cli(root, "match", "f", "T1", "§ 9", "T2", "§ 3", "--same") != 0  # no such Vorschrift
    capsys.readouterr()
    assert cli(root, "matches", "f") == 0
    assert "decided: same" in capsys.readouterr().out
    order = CaseStore(context(root, "fall")).order("f", workspace="fall")
    assert order["assignments"] == [{"earlier": {"sha256": v1.sha256, "unit": "/2"},
                                     "later": {"sha256": v2.sha256, "unit": "/3"}, "decision": "same",
                                     "by": "tester", "at": order["assignments"][0]["at"]}]
    assert cli(root, "match", "f", "T1", "§ 2", "T2", "§ 3", "--different") == 0  # a new decision replaces it
    assert CaseStore(context(root, "fall")).order("f", workspace="fall")["assignments"][0]["decision"] == "different"
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    chain = next(c for c in record["history"]["chains"] if c["steps"][0] and c["steps"][0]["number"] == "2")
    assert chain["steps"][1]["number"] == "2"  # § 3 was rejected; the other part is proposed


def test_result_attaches_statements_to_the_vorschriften_they_cite_or_share_wording_with(root, tmp_path):
    letter = put(root, "Zu § 2: Die Frist für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des "
                 "Gebotstermins, so unser Vorschlag. Nach § 13 EnWG gilt anderes.", "brief.txt", "fall")
    v1, v2 = put(root, LAW_V1, "v1.txt"), put(root, LAW_V2, "v2.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({
        "format": comparison.ORDER_FORMAT, "title": "F", "workspace": "fall", "settings": {"min_tokens": 8},
        "sources": [{"label": "Brief", "sha256": letter.sha256, "date": "2026-02-01"}],
        "targets": [{"label": "Entwurf", "sha256": v1.sha256, "kind": "gesetzentwurf", "date": "2026-01-01"},
                    {"label": "Beschluss", "sha256": v2.sha256, "kind": "gesetzesbeschluss", "date": "2026-03-01"}]}))
    assert cli(root, "import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    by_first = {c["steps"][0]["number"]: c for c in record["history"]["chains"] if c["steps"][0]}
    cited = by_first["2"]["statements"]
    assert [(s["relation"], s["version"], s["number"]) for s in cited] == [
        ("zitiert", "T1", "2"), ("Wortlaut geteilt", "T1", "2"), ("Wortlaut geteilt", "T2", "3")]
    assert record["history"]["unclear"] == []


def test_pages_show_the_history_of_each_vorschrift_with_its_statements(root, tmp_path):
    letter = put(root, "Zu § 2 KapG: Die Frist für jedes Gebot beträgt vier Wochen nach der Bekanntmachung des "
                 "Gebotstermins, so unser Vorschlag.", "brief.txt", "fall")
    law1 = "Artikel 1\nGesetz über Kapazitäten (Kapazitätengesetz – KapG)\n" + LAW_V1 + \
        "Artikel 2\nInkrafttreten\nDas Gesetz tritt in Kraft.\nBegründung\nZu Artikel 1\nZu § 2 (Verfahren)\n" \
        "Die Frist schützt die Bieter.\n"
    law2 = "Artikel 1\nGesetz über Kapazitäten (Kapazitätengesetz – KapG)\n" + LAW_V2.replace(
        "vier Wochen", "sechs Wochen") + "Artikel 2\nInkrafttreten\nDas Gesetz tritt in Kraft.\n"
    v1, v2 = put(root, law1, "v1.txt"), put(root, law2, "v2.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({
        "format": comparison.ORDER_FORMAT, "title": "Fall <KapG>", "workspace": "fall", "settings": {"min_tokens": 8},
        "sources": [{"label": "Brief des Verbands", "sha256": letter.sha256, "date": "2026-02-01"}],
        "targets": [{"label": "Entwurf", "sha256": v1.sha256, "kind": "gesetzentwurf", "date": "2026-01-01"},
                    {"label": "Beschluss", "sha256": v2.sha256, "kind": "gesetzesbeschluss", "date": "2026-03-01"}]}))
    assert cli(root, "import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    assert 'href="verlauf.html"' in (out / "index.html").read_text()
    overview = (out / "verlauf.html").read_text()
    assert "Fall &lt;KapG&gt;" in overview and "<script" not in overview
    assert "§ 3" in overview and "geändert" in overview and "neu" in overview and "unverändert" in overview
    record = json.loads((out / "ergebnis.json").read_text())
    frist = next(c for c in record["history"]["chains"] if c["steps"][0] and c["steps"][0]["number"] == "2")
    name = f"vorschrift-{frist['id']}.html"
    assert f'href="{name}"' in overview
    page = (out / name).read_text()
    assert "T1" in page and "T2" in page and "§ 3 Frist" in page
    assert "<del>vier</del>" in page and "<mark>sechs</mark>" in page          # word diff to the earlier version
    assert "zu entscheiden" in page                                            # uncertain match (title changed)
    assert "Die Frist schützt die Bieter." in page                             # Begründung of this Vorschrift
    assert "Brief des Verbands" in page and "zitiert" in page and "<mark>§ 2 KapG</mark>" in page
    assert 'href="text-S1.html"' in page and "Wortlaut geteilt" in page
    assert page.index("2026-01-01") < page.index("Brief des Verbands") < page.index("2026-03-01")  # by date


def test_result_holds_the_amending_instructions_of_each_version(root, tmp_path):
    letter = put(root, "Brief: " + SHARED, "brief.txt", "fall")
    bill = ("Der Bundestag hat das folgende Gesetz beschlossen:\nArtikel 1\nÄnderung des Bürgerlichen Gesetzbuchs\n"
            "Das Bürgerliche Gesetzbuch wird wie folgt geändert:\n1.\n§ 356b wird gestrichen.\n"
            "Artikel 2\nInkrafttreten\nDieses Gesetz tritt in Kraft.\n" + SHARED + "\n")
    version = put(root, bill, "entwurf.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "F", "workspace": "fall",
                                "settings": {"min_tokens": 8}, "sources": [{"label": "Brief", "sha256": letter.sha256}],
                                "targets": [{"label": "Entwurf", "sha256": version.sha256, "kind": "gesetzentwurf"}]}))
    assert cli(root, "import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    (chain,) = record["history"]["amended"]["chains"]
    assert (chain["label"], chain["steps"][0]["state"]) == ("BGB § 356b", "erste Fassung")
    (instruction,) = record["documents"][1]["amendments"]
    assert (instruction["unit"], instruction["law"], instruction["number"]) == ("BGB|§ 356b", "Bürgerliches Gesetzbuch", "1")
    raw = bill.encode("utf-8")
    assert raw[instruction["byte_start"]:instruction["byte_end"]].decode().startswith("1.\n§ 356b wird gestrichen.")


def test_import_keeps_date_and_json_pointer(root, tmp_path):
    entry = put(root, json.dumps({"statements": [{"text": "Stellungnahme " + SHARED}]}), "eintrag.json", "fall")
    law = put(root, "Gesetz: " + SHARED, "gesetz.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "F",
                                "sources": [{"label": "S", "sha256": entry.sha256, "date": "2026-02-01",
                                             "json_pointer": "/statements/0/text"}],
                                "targets": [{"label": "G", "sha256": law.sha256, "date": "2026-03-01"}]}))
    assert cli(root, "import", "f", str(path)) == 0
    source = next(m for m in CaseStore(context(root, "fall")).members("f") if m.role == "source")
    assert source.pointer == "/statements/0/text" and source.found_by.get("date") == "2026-02-01"


def test_version_2_database_gains_the_decisions_table(root):
    import sqlite3
    store = CaseStore(context(root, "fall"))
    store.create("alt", title="Alt", actor="tester")
    with sqlite3.connect(store.path) as db:
        db.execute("DROP TABLE assignments")
        db.execute("PRAGMA user_version = 2")
    assert store.get("alt")["title"] == "Alt"
    assert store.assignments("alt") == []


def test_cli_add_kind_for_a_target(root, capsys):
    doc = put(root, SHARED, "d.txt", "fall")
    assert cli(root, "create", "f", "--title", "Titel") == 0
    assert cli(root, "add", "f", doc.sha256[:12], "--role", "source", "--label", "B", "--kind", "gesetzentwurf") != 0
    assert cli(root, "add", "f", doc.sha256[:12], "--role", "target", "--label", "Referentenentwurf BMF",
               "--kind", "referentenentwurf") == 0
    capsys.readouterr()
    assert cli(root, "show", "f", "--json") == 0
    assert json.loads(capsys.readouterr().out)["members"][0]["found_by"]["kind"] == "referentenentwurf"


def test_order_needs_both_roles(root):
    doc = put(root, SHARED, "d.txt", "fall")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="T", actor="tester")
    store.add("f", doc.sha256, role="source", label="S", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.from_json({"method": "manual"}))
    with pytest.raises(CaseError, match="no confirmed target"):
        store.order("f", workspace="fall")


def test_link_must_be_http(root):
    doc = put(root, SHARED, "d.txt", "fall")
    store = CaseStore(context(root, "fall"))
    store.create("f", title="T", actor="tester")
    with pytest.raises(CaseError, match="http"):
        store.add("f", doc.sha256, role="source", label="S", authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.from_json({"method": "manual"}), link="javascript:alert(1)")


def test_cli_from_import_to_pages(root, tmp_path, capsys):
    letter = put(root, "Sehr geehrte Damen und Herren, " + SHARED + ". Mit freundlichen Grüßen", "brief.txt", "fall")
    law = put(root, "Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende.", "gesetz.txt")
    order_path = tmp_path / "order.json"
    order_path.write_text(json.dumps({"format": comparison.ORDER_FORMAT, "title": "Fall aus Datei",
                                      "workspace": "fall", "settings": {"min_tokens": 8},
                                      "sources": [{"label": "Brief", "sha256": letter.sha256}],
                                      "targets": [{"label": "Gesetz", "sha256": law.sha256}]}))
    assert cli(root, "import", "f", str(order_path)) == 0
    assert cli(root, "import", "f", str(order_path)) == 0  # again: nothing duplicated
    assert "0 member(s) imported" in capsys.readouterr().out
    assert cli(root, "show", "f") == 0
    shown = capsys.readouterr().out
    assert "imported – comparison order order.json" in shown and "Fall aus Datei" in shown
    out = tmp_path / "ansicht"
    assert cli(root, "compare", "f", "--out", str(out)) == 0
    assert "S1 → T1: 1 passage(s)" in capsys.readouterr().out
    assert json.loads((out / "auftrag.json").read_text())["case"] == "f"
    record = json.loads((out / "ergebnis.json").read_text())
    assert record["case"] == "f" and record["pairs"][0]["summary"]["passages"] == 1
    assert 'href="auftrag.json"' in (out / "index.html").read_text()
    assert cli(root, "compare", "f", "--out", str(out)) != 0  # not empty: an output overwrites nothing (K1)


def test_cli_add_list_confirm_remove(root, capsys):
    doc = put(root, SHARED, "d.txt", "fall")
    assert cli(root, "create", "f", "--title", "Titel", "--anchor", "dip-vorgang:7") == 0
    assert cli(root, "add", "f", doc.sha256[:12], "--role", "source", "--label", "Brief", "--proposed",
               "--found-by", "Hinweis aus Recherche") == 0
    assert cli(root, "list") == 0
    assert "f: Titel (1 source)" in capsys.readouterr().out
    assert cli(root, "show", "f", "--json") == 0
    shown = json.loads(capsys.readouterr().out)
    member = shown["members"][0]
    assert member["status"] == "proposed" and member["found_by"]["detail"] == "Hinweis aus Recherche"
    assert cli(root, "confirm", "f", str(member["id"])) == 0
    with pytest.raises(SystemExit):  # a reason is needed (C1.3)
        cli(root, "remove", "f", str(member["id"]))
    assert cli(root, "remove", "f", str(member["id"]), "--reason", "falsch") == 0
    assert cli(root, "remove", "f", str(member["id"]), "--reason", "falsch") != 0
    assert cli(root, "show", "nicht-da") != 0


def test_every_confirmation_leaves_a_review_record(root, capsys):
    """case confirm records who confirmed which member and when, with an optional note (Prüfvermerk),
    as case project --confirm does; confirming by role records each member it confirms."""
    docs = [put(root, f"Text {n}: " + SHARED, f"d{n}.txt", "fall") for n in range(3)]
    assert cli(root, "create", "f", "--title", "Titel") == 0
    for doc, role in zip(docs, ("source", "target", "target")):
        assert cli(root, "add", "f", doc.sha256[:12], "--role", role, "--label", doc.record_id, "--proposed") == 0
    ids = [m.id for m in CaseStore(context(root, "fall")).members("f")]
    assert cli(root, "confirm", "f", str(ids[0]), "--note", "Brief gelesen, gehört zum Vorhaben") == 0
    assert cli(root, "confirm", "f", "--role", "target") == 0
    capsys.readouterr()
    store = CaseStore(context(root, "fall"))
    assert all(m.status == "confirmed" for m in store.members("f"))
    reviews = store.reviews("f")
    assert sorted(reviews) == ids
    assert reviews[ids[0]]["decision"] == "confirmed" and reviews[ids[0]]["decided_by"] == "tester"
    assert reviews[ids[0]]["note"] == "Brief gelesen, gehört zum Vorhaben" and reviews[ids[0]]["decided_at"]
    assert reviews[ids[1]]["note"] == "" and reviews[ids[1]]["project"] == ""
    assert cli(root, "confirm", "f", "999") != 0  # an unknown member: nothing recorded
    assert sorted(store.reviews("f")) == ids

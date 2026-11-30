"""A Gesetzesbeschluss "mit beigefügten Maßgaben": its Maßgaben as changes of the previous version."""

from open_intelligence.comparison import history, massgaben

BILL = """Der Bundestag hat das folgende Gesetz beschlossen:
Artikel 1
Änderung des Bürgerlichen Gesetzbuchs
Das Bürgerliche Gesetzbuch wird wie folgt geändert:
1.
§ 79a wird gestrichen.
2.
In § 356b Absatz 1 wird das Wort „alt“ ersetzt.
3.
§ 358 wird gestrichen.
Artikel 2
Änderung des Kreditwesengesetzes
Das Kreditwesengesetz wird wie folgt geändert:
1.
§ 18a wird gestrichen.
Artikel 3
Gesetz über Kapazitäten (Kapazitätengesetz – KapG)
§ 1
Ziel
Ziel ist die Versorgung.
§ 2
Frist
Die Frist beträgt vier Wochen.
Artikel 4
Inkrafttreten
Dieses Gesetz tritt in Kraft.
"""

BESCHLUSS = """Gesetzesbeschluss des Deutschen Bundestages
Der Deutsche Bundestag hat den Entwurf eines Gesetzes mit beigefügten Maßgaben, im Übrigen unverändert angenommen.
1.
Die Überschrift wird durch die folgende Überschrift ersetzt:
„Entwurf eines Gesetzes über Kredite“.
2.
Artikel 1 Nummer 2 wird durch die folgende Nummer 2 ersetzt:
‚2. In § 356b Absatz 1 wird das Wort „jung“ ersetzt.‘
3.
Artikel 1 wird wie folgt geändert:
a)
Nach Nummer 3 wird die folgende Nummer 3a eingefügt:
‚3a. § 400 wird gestrichen.‘
4.
Artikel 3 § 2 wird durch den folgenden § 2 ersetzt:
‚§ 2
Frist
Die Frist beträgt sechs Wochen.‘
5.
Nach Artikel 2 wird der folgende Artikel 2a eingefügt:
„Artikel 2a
Änderung des Börsengesetzes
In § 3 Absatz 1 des Börsengesetzes wird das Wort „alt“ durch das Wort „neu“ ersetzt.“
"""


def test_each_massgabe_names_what_it_changes():
    found = massgaben.read(BESCHLUSS, history.read(BILL))
    assert [(m["number"], m["units"], m["provisions"], m["new_units"]) for m in found] == [
        ("1", [], [], []),
        ("2", ["BGB|§ 356b"], [], []),
        ("3", [], [], ["BGB|§ 400"]),
        ("4", [], [["3", "2"]], []),
        ("5", [], [], ["BörsG|§ 3"])]
    assert found[0]["resolved"] is False and all(m["resolved"] for m in found[1:])
    assert BESCHLUSS[found[1]["start"]:].startswith("2.\nArtikel 1 Nummer 2 wird")


def versions():
    return [history.Version("T1", "gesetzentwurf", "2026-01-01", BILL, "a" * 64),
            history.Version("T2", "gesetzesbeschluss", "2026-03-01", BESCHLUSS, "b" * 64)]


def states(chain):
    return [s and s["state"] for s in chain["steps"]]


def test_both_histories_take_the_massgaben_as_their_last_step():
    g1 = history.build(versions()).as_dict()
    amended = g1["amended"]
    assert g1["versions"] == amended["versions"] == ["T1", "T2"] and g1["skipped"] == []
    by_label = {c["label"]: c for c in amended["chains"]}
    assert states(by_label["BGB § 356b"]) == ["erste Fassung", "durch Maßgabe geändert"]
    assert by_label["BGB § 356b"]["steps"][1]["massgaben"] == ["2"]
    assert states(by_label["BGB § 79a"]) == ["erste Fassung", "unverändert"]
    assert by_label["BGB § 79a"]["steps"][1]["carried"] is True
    assert states(by_label["BGB § 400"]) == [None, "neu geändert"]
    assert states(by_label["BörsG § 3"]) == [None, "neu geändert"]
    frist = next(c for c in g1["chains"] if c["steps"][0]["number"] == "2")
    ziel = next(c for c in g1["chains"] if c["steps"][0]["number"] == "1")
    assert states(frist) == ["erste Fassung", "durch Maßgabe geändert"] and frist["steps"][1]["massgaben"] == ["4"]
    assert states(ziel) == ["erste Fassung", "unverändert"] and ziel["steps"][1]["carried"] is True
    assert [m["number"] for m in g1["massgaben"]["unresolved"]] == ["1"]


def test_compare_writes_the_massgaben_step_and_pages_show_it(tmp_path):
    import json
    from open_intelligence.cases import cli as case_cli
    from open_intelligence.data.scope import WorkspaceRegistry
    from tests.test_cases import AUTHORITY, put  # noqa: F401 - reuse the helpers
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    letter = put(root, "Zum KapG: § 2 ist zu kurz. Die Frist beträgt vier Wochen, das reicht nicht aus für uns.", "brief.txt", "fall")
    bill, beschluss = put(root, BILL, "entwurf.txt"), put(root, BESCHLUSS, "beschluss.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": "open-intelligence/comparison-order/v1", "title": "F", "workspace": "fall",
                                "settings": {"min_tokens": 8},
                                "sources": [{"label": "Brief", "sha256": letter.sha256, "date": "2026-04-01"}],
                                "targets": [{"label": "Entwurf", "sha256": bill.sha256, "kind": "gesetzentwurf",
                                             "date": "2026-01-01"},
                                            {"label": "Beschluss", "sha256": beschluss.sha256,
                                             "kind": "gesetzesbeschluss", "date": "2026-03-01"}]}))
    run = lambda *argv: case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])
    assert run("import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert run("compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    h = record["history"]
    assert h["versions"] == ["T1", "T2"] and h["skipped"] == [] and h["amended"]["versions"] == ["T1", "T2"]
    frist = next(c for c in h["chains"] if c["steps"][0]["number"] == "2")
    assert frist["steps"][1]["state"] == "durch Maßgabe geändert"
    assert [s["version"] for s in frist.get("statements", []) if s["relation"] == "zitiert"] == ["T1"]
    page = (out / f"vorschrift-{frist['id']}.html").read_text()
    assert "durch Maßgabe geändert" in page and "Artikel 3 § 2 wird durch den folgenden § 2 ersetzt" in page
    ziel = next(c for c in h["chains"] if c["steps"][0]["number"] == "1")
    assert "unverändert angenommen" in (out / f"vorschrift-{ziel['id']}.html").read_text()


def test_renamed_chains_keep_their_pages_and_statements(tmp_path):
    """A package that keeps the page names of an earlier one renames chains; the pages follow."""
    import json
    from open_intelligence.comparison import pages, run
    from open_intelligence.data.scope import WorkspaceRegistry
    from tests.test_cases import put
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    # a narrow no-break space inside the citation, as register texts have it ("§\u202f2")
    letter = put(root, "Zum KapG: §\u202f2 ist zu kurz. Die Frist beträgt vier Wochen, das reicht nicht aus für uns.",
                 "brief.txt", "fall")
    bill, beschluss = put(root, BILL, "entwurf.txt"), put(root, BESCHLUSS, "beschluss.txt")
    order = {"format": "open-intelligence/comparison-order/v1", "title": "F", "workspace": "fall", "_sha256": "x",
             "settings": {"min_tokens": 8},
             "sources": [{"label": "Brief", "sha256": letter.sha256, "date": "2026-04-01"}],
             "targets": [{"label": "Entwurf", "sha256": bill.sha256, "kind": "gesetzentwurf", "date": "2026-01-01"},
                         {"label": "Beschluss", "sha256": beschluss.sha256, "kind": "gesetzesbeschluss",
                          "date": "2026-03-01"}]}
    # K1 (B-16): the workspace is the caller's; an order no longer chooses it, so it is named here
    result = run.run(order, store=str(root), actor="tester", workspace="fall")
    frist = next(c for c in result.history.chains if c.steps[0].position.number == "2")
    renamed = result.renamed({frist.id: "V99"})
    assert [b.relation for b in renamed.references.of("V99")] == [b.relation for b in result.references.of(frist.id)]
    out = tmp_path / "ansicht"
    pages.render(renamed, out)
    page = (out / "vorschrift-V99.html").read_text()
    assert "durch Maßgabe geändert" in page and "zitiert in T1" in page
    assert "<mark>§ 2</mark>" in page and "\u202f" not in page  # the citation is shown with a plain space
    assert 'href="vorschrift-V99.html"' in (out / "verlauf.html").read_text()
    assert not (out / f"vorschrift-{frist.id}.html").exists()
    assert json.loads((out / "ergebnis.json").read_text())["title"] == "F"


def test_a_comparison_reads_each_version_once(tmp_path, monkeypatch):
    """One comparison run reads each version once and hands the reading to the stored structure,
    the amendments, both histories and the Maßgaben."""
    import json
    from open_intelligence.comparison import run, structure
    from open_intelligence.data.scope import WorkspaceRegistry
    from tests.test_cases import put
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    letter = put(root, "Zum KapG: § 2 ist zu kurz. Die Frist beträgt vier Wochen, das reicht nicht aus für uns.",
                 "brief.txt", "fall")
    bill, beschluss = put(root, BILL, "entwurf.txt", "fall"), put(root, BESCHLUSS, "beschluss.txt", "fall")
    order = {"format": "open-intelligence/comparison-order/v1", "title": "F", "workspace": "fall",
             "sources": [{"label": "Brief", "sha256": letter.sha256, "date": "2026-04-01"}],
             "targets": [{"label": "Entwurf", "sha256": bill.sha256, "kind": "gesetzentwurf", "date": "2026-01-01"},
                         {"label": "Beschluss", "sha256": beschluss.sha256, "kind": "gesetzesbeschluss",
                          "date": "2026-03-01"}]}
    path = tmp_path / "order.json"
    path.write_text(json.dumps(order))
    calls = []
    parse = structure.parse
    monkeypatch.setattr(structure, "parse", lambda text, **kw: calls.append(text) or parse(text, **kw))
    # K1 (B-16): the workspace is the caller's; an order no longer chooses it, so it is named here
    record = run.run(run.load_order(path), store=str(root), actor="tester", workspace="fall").record
    assert record["history"]["massgaben"]["version"] == "T2"
    # each version once (a Maßgabe that inserts an Artikel is read on its own, as before)
    assert calls.count(BILL) == 1 and calls.count(BESCHLUSS) == 1


NESTED = """Gesetzesbeschluss
Der Bundestag hat den Entwurf mit beigefügten Maßgaben, im Übrigen unverändert angenommen.
1.
Artikel 2 wird wie folgt geändert:
a)
Vor Nummer 1 wird die folgende Nummer 1 eingefügt:
‚1. Die Inhaltsübersicht wird wie folgt geändert:
a)
Die Angabe zu § 31 wird ersetzt.‘
b)
Die bisherige Nummer 1 wird zu Nummer 2.
c)
Nach der neuen Nummer 2 werden die folgenden Nummern 3 und 4 eingefügt:
‚3. § 31 wird gestrichen.
4. Nach § 37 wird der folgende § 37a eingefügt:
„§ 37a
Scoring
(1) Text.“‘
2.
Artikel 1 wird wie folgt geändert:
a)
Nummer 1 wird durch die folgende Nummer 1 ersetzt:
‚1.
b)
In § 79b wird das Wort „alt“ ersetzt.‘
Nach Nummer 3 wird die folgende Nummer 4 eingefügt:
„4. § 18 wird gestrichen.“
3.
Die bisherigen Nummern 4 bis 6 werden zu den Nummern 5 bis 7.
Nach Artikel 3 wird der folgende Artikel 3a eingefügt:
„Artikel 3a
Gesetz zur Förderung klimaneutraler Mobilität (KliNeMFöG)
Förderungen können ab dem 1. Januar 2026 gewährt werden.“
"""


def test_nested_and_inserted_instructions_inside_massgaben():
    found = massgaben.read(NESTED, history.read(BILL))
    assert sorted(found[0]["new_units"]) == ["KWG|sonstige", "KWG|§ 31", "KWG|§ 37a"] and found[0]["units"] == []
    assert found[1]["units"] == ["BGB|§ 79a"] and sorted(found[1]["new_units"]) == ["BGB|§ 18", "BGB|§ 79b"]
    assert found[2]["resolved"] is True and found[2]["inserted_articles"] == [
        {"number": "3a", "title": "Gesetz zur Förderung klimaneutraler Mobilität (KliNeMFöG)"}]


def test_pages_group_amended_provisions_by_law_and_list_what_is_not_amended(tmp_path):
    import json
    from open_intelligence.cases import cli as case_cli
    from open_intelligence.data.scope import WorkspaceRegistry
    from tests.test_cases import put
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    letter = put(root, "Zu § 356b BGB: das Wort sollte bleiben. Bitte auch § 999 BGB ändern.", "brief.txt", "fall")
    bill, beschluss = put(root, BILL, "entwurf.txt"), put(root, BESCHLUSS, "beschluss.txt")
    path = tmp_path / "order.json"
    path.write_text(json.dumps({"format": "open-intelligence/comparison-order/v1", "title": "Kredite", "workspace": "fall",
                                "settings": {"min_tokens": 8},
                                "sources": [{"label": "Brief des Verbands", "sha256": letter.sha256, "date": "2026-02-01"}],
                                "targets": [{"label": "Entwurf", "sha256": bill.sha256, "kind": "gesetzentwurf",
                                             "date": "2026-01-01"},
                                            {"label": "Beschluss", "sha256": beschluss.sha256,
                                             "kind": "gesetzesbeschluss", "date": "2026-03-01"}]}))
    run = lambda *argv: case_cli.main([*argv, "--actor", "tester", "--store", str(root), "--workspace", "fall"])
    assert run("import", "f", str(path)) == 0
    out = tmp_path / "ansicht"
    assert run("compare", "f", "--out", str(out)) == 0
    record = json.loads((out / "ergebnis.json").read_text())
    overview = (out / "verlauf.html").read_text()
    assert "<script" not in overview
    assert overview.index("Kapazitätengesetz") < overview.index("<details")          # enacted law first
    assert "<summary>BGB" in overview and "<summary>BörsG" in overview and "<summary>KWG" in overview
    assert overview.index("<summary>BGB") < overview.index("<summary>KWG")            # more references first
    chain = next(c for c in record["history"]["amended"]["chains"] if c["label"] == "BGB § 356b")
    name = f"geaendert-{chain['id']}.html"
    assert f'href="{name}"' in overview
    assert "Im Entwurf nicht geändert" in overview and "BGB § 999" in overview and "Brief des Verbands" in overview
    page = (out / name).read_text()
    assert "In § 356b Absatz 1 wird das Wort" in page                                  # the instruction text
    assert "durch Maßgabe geändert" in page and "Artikel 1 Nummer 2 wird durch die folgende Nummer 2 ersetzt" in page
    assert "Brief des Verbands" in page and "<mark>§ 356b BGB</mark>" in page
    assert page.index("2026-01-01") < page.index("Brief des Verbands") < page.index("2026-03-01")
    kept = next(c for c in record["history"]["amended"]["chains"] if c["label"] == "BGB § 79a")
    assert "unverändert angenommen" in (out / f"geaendert-{kept['id']}.html").read_text()

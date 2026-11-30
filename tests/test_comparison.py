"""Comparison orders, their execution against the original store, and the static pages."""

import json
import socket

import pytest

from open_intelligence.documents import source_text
from open_intelligence.acquisition.common import public_restrictions
from open_intelligence.cli_common import context
from open_intelligence.comparison import cli as compare_cli
from open_intelligence.comparison import pages, run
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord

AUTHORITY = OperatorAuthority("tester", "open-source-research",
                              frozenset({Operation.READ, Operation.PERSIST, Operation.PROCESS}), "test")

SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
LETTER = ("Sehr geehrte Damen und Herren, " + SHARED + ". Wir bitten um eine gesetzliche Klarstellung. "
          "Ferner verweisen wir auf § 43 Abs. 1 Satz 1 Nr. 1 und Nr. 1a des Einkommensteuergesetzes sowie "
          "§ 44 Abs. 1 Satz 3 des Einkommensteuergesetzes. Mit freundlichen Grüßen")
DRAFT = ("Begründung. Zu Nummer 7. " + SHARED.replace("ergeben sich", "haben sich") + ". Die Neuregelung "
         "schafft Klarheit <script>alert(1)</script>.\fSeite zwei: es gilt § 43 Abs. 1 Satz 1 Nr. 1 und Nr. 1a des "
         "Einkommensteuergesetzes sowie § 44 Abs. 1 Satz 3 des Einkommensteuergesetzes entsprechend.")
UNRELATED = "Ein ganz anderer Text über Zölle, Tabak und Branntwein ohne jede Übereinstimmung mit dem Schreiben. " * 3


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("comparison tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def put(root, text, name, *, as_json=False):
    content = json.dumps({"text": text}).encode() if as_json else text.encode()
    record = OriginalRecord(content, "sec", "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00",
                            "application/json" if as_json else "text/plain", 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                               authority=AUTHORITY).retrieval


def order_file(tmp_path, sources, targets, **extra):
    order = {"format": run.ORDER_FORMAT, "title": "Testfall <b>", "sources": sources, "targets": targets,
             "settings": {"min_tokens": 8}, **extra}
    path = tmp_path / "order.json"
    path.write_text(json.dumps(order), encoding="utf-8")
    return path


@pytest.fixture
def case(tmp_path):
    root = tmp_path / "store"
    letter = put(root, LETTER, "brief.txt")
    draft = put(root, DRAFT, "entwurf.json", as_json=True)
    other = put(root, UNRELATED, "anderes.txt")
    path = order_file(tmp_path, [{"label": "Brief", "sha256": letter.sha256[:16]}],
                      [{"label": "Entwurf", "sha256": draft.sha256, "link": "https://example.test/e.pdf"},
                       {"label": "Anderes", "sha256": other.sha256}])
    return root, path


# --- order validation -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("change, message", [
    ({"format": "x"}, "format"),
    ({"sources": []}, "sources"),
    ({"targets": [{"label": "T"}]}, "sha256"),
    ({"targets": [{"label": "", "sha256": "a" * 64}]}, "label"),
    ({"sources": [{"label": "S", "sha256": "ABCDEF123456"}]}, "sha256"),
    ({"sources": [{"label": "S", "sha256": "abc"}]}, "sha256"),
    ({"title": " "}, "title"),
])
def test_invalid_orders_are_refused(tmp_path, change, message):
    order = {"format": run.ORDER_FORMAT, "title": "T", "sources": [{"label": "S", "sha256": "a" * 64}],
             "targets": [{"label": "T", "sha256": "b" * 64}], **change}
    path = tmp_path / "o.json"
    path.write_text(json.dumps(order))
    with pytest.raises(run.OrderError, match=message):
        run.load_order(path)


def test_order_that_is_not_json_is_refused(tmp_path):
    path = tmp_path / "o.json"
    path.write_text("{nope")
    with pytest.raises(run.OrderError, match="not JSON"):
        run.load_order(path)


def test_order_records_its_own_hash(case):
    _, path = case
    order = run.load_order(path)
    assert len(order["_sha256"]) == 64


# --- reference-only passages ------------------------------------------------------------------------------------

def test_reference_only_marks_pure_citations_but_not_content():
    assert run.reference_only("§ 43 Abs. 1 Satz 1 Nr. 1 und Nr. 1a des Einkommensteuergesetzes sowie § 44 Abs. 1")
    assert not run.reference_only(SHARED)


# --- execution ----------------------------------------------------------------------------------------------------

def test_run_finds_shared_wording_with_provenance_and_locations(case):
    root, path = case
    result = run.run(run.load_order(path), store=str(root), actor="tester")
    record, documents = result.record, result.documents
    assert record["format"] == run.RESULT_FORMAT and record["method"] == "text-reuse/v1"
    assert [d["key"] for d in record["documents"]] == ["S1", "T1", "T2"]
    assert all("text" not in d for d in record["documents"])
    assert record["documents"][1]["representation"] == "JSON field /text"
    assert record["documents"][1]["link"] == "https://example.test/e.pdf"
    assert record["documents"][0]["link"] == "https://example.test/brief.txt"  # falls back to the source URL
    by_pair = {(p["source"], p["target"]): p for p in record["pairs"]}
    draft = by_pair[("S1", "T1")]
    assert draft["summary"]["passages"] == 1 and draft["summary"]["reference_only"] == 1
    substantive = next(m for m in draft["matches"] if not m["reference_only"])
    s0, s1 = substantive["source"]["chars"]
    assert "Ausschüttungstermin" in documents[0]["text"][s0:s1]
    t0, t1 = substantive["target"]["utf8_bytes"]
    assert "Ausschüttungstermin" in documents[1]["text"].encode()[t0:t1].decode()
    cited = next(m for m in draft["matches"] if m["reference_only"])
    assert cited["target"]["pages"] == [2]
    assert by_pair[("S1", "T2")]["matches"] == []


def test_unknown_hash_is_an_order_error(case, tmp_path):
    root, _ = case
    missing = order_file(tmp_path, [{"label": "S", "sha256": "f" * 64}], [{"label": "T", "sha256": "e" * 64}])
    with pytest.raises(source_text.OriginalError, match="no stored original"):
        run.run(run.load_order(missing), store=str(root), actor="tester")


def test_pdf_without_text_layer_is_refused():
    class Retrieval:
        content_type = "application/pdf"
        retrieval_id = "0123456789abcdef"
    with pytest.raises(source_text.OriginalError):
        source_text.text_of(Retrieval(), b"%PDF-1.4 no text here")


# --- pages ----------------------------------------------------------------------------------------------------------

def test_render_writes_escaped_overview_pair_pages_and_result(case, tmp_path):
    root, path = case
    result = run.run(run.load_order(path), store=str(root), actor="tester")
    record, documents = result.record, result.documents
    out = tmp_path / "ansicht"
    written = pages.render(result, out)
    names = sorted(p.name for p in written)
    assert names == ["ergebnis.json", "index.html", "paar-S1-T1.html", "text-S1.html", "text-T1.html", "text-T2.html"]
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "Testfall &lt;b&gt;" in index and "Testfall <b>" not in index
    assert 'href="paar-S1-T1.html"' in index and "paar-S1-T2.html" not in index
    pair = (out / "paar-S1-T1.html").read_text(encoding="utf-8")
    assert "<script" not in pair and "&lt;script&gt;" in pair
    assert "<mark>haben</mark>" in pair and "<mark>ergeben</mark>" in pair
    assert "<details>" in pair and "nur Verweise" in pair
    assert 'href="https://example.test/e.pdf#page=1"' in pair
    assert json.loads((out / "ergebnis.json").read_text())["pairs"][0]["summary"]["passages"] == 1
    # labels lead to the locally stored text, the outside source is a separate link
    assert 'href="text-S1.html#c' in pair and 'href="text-T1.html"' in index


def test_render_copies_kern_assets_and_pages_load_nothing_from_the_network(case, tmp_path):
    root, path = case
    result = run.run(run.load_order(path), store=str(root), actor="tester")
    record, documents = result.record, result.documents
    out = tmp_path / "ansicht"
    pages.render(result, out)
    for name in pages.KERN_FILES:
        assert (out / "kern" / name).read_bytes() == (pages.KERN_DIR / name).read_bytes()
    for page in out.glob("*.html"):
        head = page.read_text(encoding="utf-8").split("</head>")[0]
        assert '<link rel="stylesheet" href="kern/kern.min.css">' in head
        assert "http" not in head and "<script" not in head
    font_css = (out / "kern" / "fira-sans.css").read_text(encoding="utf-8")
    for url in ("fonts/FiraSans-Regular.woff2", "fonts/FiraSans-SemiBold.woff2"):
        assert url in font_css and (out / "kern" / url).exists()


def test_text_page_shows_full_text_pages_and_passages(case, tmp_path):
    root, path = case
    result = run.run(run.load_order(path), store=str(root), actor="tester")
    record, documents = result.record, result.documents
    pages.render(result, tmp_path / "ansicht")
    draft = (tmp_path / "ansicht" / "text-T1.html").read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in draft and "<script>" not in draft
    assert '<span class="pagebreak">Seite 2</span>' in draft
    assert draft.count('<a id="c') == 2 and 'class="same"' in draft
    assert "Seite zwei" in draft  # nothing of the text is left out
    other = (tmp_path / "ansicht" / "text-T2.html").read_text(encoding="utf-8")
    assert "0 Bereiche" in other


def test_link_only_allows_http_and_adds_pdf_page():
    assert pages._link("javascript:alert(1)", "x") == "x"
    assert pages._link("https://a.test/f.pdf", "f", 3) == '<a href="https://a.test/f.pdf#page=3">f</a>'
    assert pages._link("https://a.test/f.html", "f", 3) == '<a href="https://a.test/f.html">f</a>'


# --- command ----------------------------------------------------------------------------------------------------

def test_cli_writes_pages_and_overwrites_nothing(case, tmp_path, capsys):
    # K1 (ADR-079): an output overwrites nothing. Until then --replace wrote new pages over those of an earlier
    # run; the option is gone, and a second run needs a new folder.
    root, path = case
    out = tmp_path / "ansicht"
    common = ["--actor", "tester", "--store", str(root)]
    assert compare_cli.main([str(path), *common, "--out", str(out)]) == 0
    assert "S1 → T1: 1 passage(s)" in capsys.readouterr().out
    before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
    assert compare_cli.main([str(path), *common, "--out", str(out)]) != 0
    assert "overwrites nothing" in capsys.readouterr().err
    assert {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()} == before
    with pytest.raises(SystemExit):
        compare_cli.main([str(path), *common, "--out", str(out), "--replace"])
    capsys.readouterr()
    assert compare_cli.main([str(path), *common, "--out", str(tmp_path / "ansicht-2"), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["pairs"][0]["summary"]["passages"] == 1


def test_cli_reports_order_errors(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("[]")
    code = compare_cli.main([str(bad), "--actor", "t", "--store", str(tmp_path / "s"), "--out", str(tmp_path / "o")])
    assert code != 0 and "Comparison not possible" in capsys.readouterr().err

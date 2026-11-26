"""The text version of an HTML original is its visible text (the existing deterministic preparation,
``ai.document.prepare`` with ``visible=True``), and a quote is verified in it only where it stands as one
contiguous passage: never across a block boundary, never with hidden content, never with words added.

The stored original and its SHA-256 never change; an older text version (the page source) and the evidence
resting on it stay as they are and are re-verified against that older text."""

import hashlib
import json
import socket
import time

import pytest

from open_intelligence.acquisition.imports import import_original
from open_intelligence.ai.document import prepare
from open_intelligence.cli_common import context
from open_intelligence.documents import source_text
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY
from test_redaktion import root  # noqa: F401 - fixture


def page(body: str, head: str = "<title>Titel der Seite</title>") -> bytes:
    return f'<!doctype html><html lang="de"><head><meta charset="utf-8">{head}</head><body>{body}</body></html>' \
        .encode()


def stored(root, content: bytes, name="seite.html"):
    return import_original(context(root, "fall"), AUTHORITY, content=content, name=name).retrieval


def check(root, content: bytes, *quotes: str) -> list[str]:
    retrieval = stored(root, content, name=f"seite-{hashlib.sha256(content).hexdigest()[:8]}.html")
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Die Seite sagt etwas.", kind="quellenaussage", rendering="sinngemaess",
                                actor="jutta")
    return [knowledge.add_quote(claim, sha256=retrieval.sha256, quote=q, actor="jutta")["status"] for q in quotes]


def text(content: bytes) -> str:
    class Retrieval:
        content_type, retrieval_id = "text/html; charset=utf-8", "x" * 32
    return source_text.text_of(Retrieval, content)[0]


# -- what is visible, and in which order -------------------------------------------------------------------

def test_inline_elements_and_links_do_not_break_a_sentence(root):
    content = page('<p>Der <a href="/verband?a=1&amp;b=2">Verband</a> <strong>fordert</strong> einen '
                   '<em>Kosten</em>deckel von <span class="zahl">2&nbsp;%</span>.</p>')
    assert text(content) == "Der Verband fordert einen Kostendeckel von 2 %."
    assert check(root, content, "Der Verband fordert einen Kostendeckel von 2 %.", "fordert einen Kostendeckel") \
        == ["verified", "verified"]


def test_entities_are_decoded(root):
    content = page("<p>Gr&uuml;&szlig;e &amp; Dank f&#252;r &#x201E;alles&#x201C; &ndash; Bundes&shy;tag</p>")
    assert text(content) == "Grüße & Dank für „alles“ – Bundes­tag"
    assert check(root, content, "Grüße & Dank für „alles“", "Bundestag") == ["verified", "verified"]
    assert check(root, content, "Gr&uuml;&szlig;e") == ["not_found"]  # the markup is no wording


def test_blocks_are_separated_and_a_quote_never_joins_them(root):
    content = page("<h2>Wir fordern</h2><p>keine Steuer.</p><ul><li>Erstens</li><li>zweitens</li></ul>"
                   "<table><tr><td>Spalte eins</td><td>Spalte zwei</td></tr></table><div>A</div><div>B</div>")
    assert text(content) == "Wir fordern\n\nkeine Steuer.\n\nErstens\n\nzweitens\n\nSpalte eins\n\nSpalte zwei\n\nA\n\nB"
    assert check(root, content, "Wir fordern keine Steuer.", "Erstens zweitens", "eins Spalte zwei",
                 "Wir fordern", "keine Steuer.") == ["not_found", "not_found", "not_found", "verified", "verified"]


def test_a_line_break_inside_a_paragraph_is_no_block_boundary(root):
    content = page("<p>Der Verband fordert<br>einen Deckel.</p>")
    assert text(content) == "Der Verband fordert\neinen Deckel."
    assert check(root, content, "Der Verband fordert einen Deckel.") == ["verified"]


def test_navigation_items_are_not_joined_into_one_quote(root):
    content = page('<header><nav><ul><li><a href="/s">Steuern</a></li><li><a href="/r">senken</a></li></ul></nav>'
                   '</header><main><h1>Stellungnahme</h1><p>Steuern senken ist nicht unser Ziel.</p></main>'
                   '<aside>Siehe auch</aside><footer>Impressum</footer>')
    found = check(root, content, "Steuern senken ist nicht unser Ziel.", "Stellungnahme Steuern",
                  "Ziel. Siehe auch", "senken Stellungnahme")
    assert found == ["verified", "not_found", "not_found", "not_found"]


def test_hidden_content_is_never_citable(root):
    content = page("<p>Sichtbar eins.</p><script>var s = 'Skripttext';</script><style>p{}</style>"
                   "<noscript>Ohne Skript</noscript><template><p>Vorlage</p></template>"
                   "<p hidden>Versteckt per Attribut</p><div style=\"display: NONE\">Versteckt per Stil</div>"
                   "<span style='visibility:hidden'>Unsichtbar</span><svg><text>Grafiktext</text></svg>"
                   "<p>Der Verband fordert<span hidden> keinen</span> einen Deckel.</p>",
                   head="<title>Kopftitel</title><meta name=\"description\" content=\"Beschreibung\">")
    shown = text(content)
    for hidden in ("Skripttext", "p{}", "Ohne Skript", "Vorlage", "Versteckt", "Unsichtbar", "Grafiktext",
                   "Kopftitel", "Beschreibung", "keinen"):
        assert hidden not in shown, hidden
    assert check(root, content, "Versteckt per Attribut", "Kopftitel", "fordert keinen einen Deckel",
                 "Der Verband fordert einen Deckel.") == ["not_found", "not_found", "not_found", "verified"]


def test_a_word_hidden_is_an_attribute_value_only_when_it_is_the_attribute(root):
    content = page('<p class="hidden-xs" title="hidden">Sichtbar trotz Klasse.</p>'
                   '<p data-hidden="true">Sichtbar trotz Datenattribut.</p>')
    assert check(root, content, "Sichtbar trotz Klasse.", "Sichtbar trotz Datenattribut.") == ["verified", "verified"]


def test_several_equal_passages_are_reported(root):
    content = page("<p>Wir fordern einen Deckel.</p><p>Wir fordern einen Deckel.</p>")
    retrieval = stored(root, content)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Die Seite sagt etwas.", kind="quellenaussage", rendering="sinngemaess",
                                actor="jutta")
    added = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="Wir fordern einen Deckel.", actor="jutta")
    assert added["status"] == "verified" and "first of 2 occurrences" in added["method"]


def test_utf8_and_a_declared_single_byte_charset(root):
    content = page("<p>Ärger über „Gebühren“ – 10 € 🙂 ﬁnal.</p>")
    assert check(root, content, "Ärger über „Gebühren“ – 10 € 🙂 ﬁnal.") == ["verified"]
    latin = ('<!doctype html><html><head><meta charset="windows-1252"></head><body><p>Gebühr für Änderungen</p>'
             '</body></html>').encode("cp1252")
    assert text(latin) == "Gebühr für Änderungen"


# -- deliberately misleading structures -------------------------------------------------------------------

def test_markup_that_tries_to_smuggle_text(root):
    content = page('<p><a title="a > b" href="/x">Link</a> Text</p>'
                   "<!-- <p>Geheimkommentar</p> --><p>Nach dem Kommentar</p>"
                   "<div hidden><div>innen</div>noch versteckt</div><p>danach sichtbar</p>"
                   "<div hidden><script>var t = '</div>';</script>auch versteckt</div><p>Ende</p>"
                   "<p>&lt;p&gt;kein Block&lt;/p&gt; im Satz</p><![CDATA[ CDATA-Text ]]>")
    shown = text(content)
    assert "b\">" not in shown and "Link Text" in shown
    for hidden in ("Geheimkommentar", "innen", "noch versteckt", "auch versteckt", "CDATA-Text"):
        assert hidden not in shown, hidden
    assert "danach sichtbar" in shown and "Ende" in shown
    assert check(root, content, "Link Text", "<p>kein Block</p> im Satz", "noch versteckt danach sichtbar",
                 "Geheimkommentar") == ["verified", "verified", "not_found", "not_found"]


def test_an_unclosed_hidden_element_hides_the_rest(root):
    content = page("<p>Davor sichtbar.</p><div hidden><p>versteckt</p><p>und nie geschlossen")
    shown = text(content)
    assert shown == "Davor sichtbar."  # fail closed: hidden content is never shown as text


def test_a_quote_with_added_or_changed_words_is_refused(root):
    content = page("<p>Der Verband fordert einen Deckel.</p>")
    assert check(root, content, "Der Verband fordert einen niedrigen Deckel.", "Der Verband forderte einen Deckel.",
                 "Der Verband fordert Deckel.", "Der Verband\nfordert einen Deckel.") \
        == ["not_found", "not_found", "not_found", "verified"]  # white space in the quote itself is only spacing


# -- the original, older text versions, the other formats ----------------------------------------------

def test_the_original_is_unchanged_and_the_text_version_has_its_own_hash(root):
    content = page("<p>Ein Absatz mit <b>Fett</b>.</p>")
    retrieval = stored(root, content)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    version = knowledge.prepare_text(retrieval.sha256, actor="jutta")
    assert version["representation"] == source_text.HTML_VISIBLE and version["tool"] == "html-visible-text"
    assert version["sha256"] == hashlib.sha256("Ein Absatz mit Fett.".encode()).hexdigest() != retrieval.sha256
    _, again = context(root, "fall").originals().read(retrieval.retrieval_id, authority=AUTHORITY)
    assert again == content and hashlib.sha256(again).hexdigest() == retrieval.sha256


def test_an_older_page_source_text_version_and_its_evidence_stay_as_they_are(root, monkeypatch, capsys):
    content = page('<p>Der Verband fordert <a href="/d">einen Deckel</a>.</p>')
    retrieval = stored(root, content)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Der Verband fordert einen Deckel.", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta")
    # as before this change: the text version was the page source
    monkeypatch.setattr(source_text, "text_of",
                        lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
    old = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="Der Verband fordert", actor="jutta")
    monkeypatch.undo()
    [first] = knowledge.text_versions_of(retrieval.sha256)
    assert first["representation"] == source_text.PAGE_SOURCE and first["superseded"]
    assert knowledge.reextract(first["id"])["same"] is False  # today's extraction would differ: it says so
    # the old evidence is re-verified against its own (older) text, at its recorded characters
    [result] = knowledge.verify(claim, actor="jutta")
    assert result["result"] == "ok"
    with knowledge._db() as db:
        row = db.execute("SELECT text_version, char_start, char_end FROM evidence WHERE id = ?",
                         (old["evidence"],)).fetchone()
    assert tuple(row)[0] == first["id"]
    # preparing again is an explicit step: a new text version of its own, the old one untouched
    assert knowledge_cli.main(["text", "prepare", retrieval.sha256, "--workspace", "fall", "--actor", "jutta",
                               "--store", str(root), "--json"]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["prepared"]["representation"] == source_text.HTML_VISIBLE
    assert [v["id"] for v in shown["versions"]] == [first["id"], shown["prepared"]["id"]]
    assert [v["superseded"] for v in shown["versions"]] == [True, False]
    new = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="Der Verband fordert einen Deckel.",
                              actor="jutta")
    assert new["status"] == "verified" and new["text_version"] == shown["prepared"]["id"]
    with knowledge._db() as db:
        assert tuple(db.execute("SELECT text_version, char_start, char_end FROM evidence WHERE id = ?",
                                (old["evidence"],)).fetchone()) == tuple(row)
    assert knowledge.text_version(first["id"])["sha256"] == first["sha256"]


def test_plain_text_markdown_and_json_are_unchanged(root):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    for name, content, kind in (("a.txt", b"Wir fordern\n\nkeine Steuer.", "UTF-8 text of the original"),
                                ("b.md", b"# Titel\n\nWir fordern\n\nkeine Steuer.", "UTF-8 text of the original")):
        retrieval = stored(root, content, name=name)
        claim = knowledge.add_claim("x", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
        added = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="Wir fordern keine Steuer.", actor="jutta")
        assert added["status"] == "verified", name  # as before: any white space between words
        assert knowledge.text_versions_of(retrieval.sha256)[0]["representation"] == kind
    pattern = source_text.quote_pattern("Wir fordern keine Steuer")
    assert pattern.search("Wir for-\nder n\n\nkeine Steuer") is None and pattern.search("Wir for-\ndern\n\nkeine Steuer")


def test_the_byte_level_preparation_is_unchanged(root):
    content = page("<nav><a>Start</a></nav><p hidden>Versteckt</p><p>Text</p>")
    prepared = prepare(content, "text/html")
    assert "Versteckt" in prepared.text and "\n\n" not in prepared.text  # ai.evidence and the index see as before
    assert prepared.text == prepare(content, "text/html", visible=False).text


def test_the_html_quote_pattern_tolerates_only_spacing_and_soft_hyphens():
    pattern = source_text.quote_pattern("Wir fordern keine Steuer", source_text.HTML_VISIBLE)
    assert pattern.search("Wir fordern keine Steuer") and pattern.search("Wir fordern\nkeine Steu­er")
    for other in ("Wir fordern\n\nkeine Steuer", "Wir for-\ndern keine Steuer", "Wir fordern \nkeine Steuer",
                  "Wir fordern keine Ste-uer"):
        assert pattern.search(other) is None, other


# -- limits of the parser ---------------------------------------------------------------------------------

def test_the_parser_runs_no_script_loads_nothing_and_stays_linear(root, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("network access")
    monkeypatch.setattr(socket, "socket", no_network)
    assert text(page("<p>a <Äb und </Ü c</p>")) == "a <Äb und </Ü c"  # no ASCII letter after "<": text
    content = page('<img src="https://example.org/x.png"><link rel="stylesheet" href="https://example.org/s.css">'
                   '<iframe src="https://example.org/"></iframe><script src="https://example.org/a.js"></script>'
                   '<base href="https://example.org/"><p>Nur dieser Text.</p>')
    assert text(content) == "Nur dieser Text."
    for hostile in (b"<div hidden>" * 50_000, b"<a title='>'>x" * 50_000, b"<!--" + b"x" * 1_000_000,
                    b"<div hidden>" + b"<div>" * 50_000 + b"</div>" * 50_001 + b"<p>danach</p>",
                    b"<p>" + b"&amp;" * 200_000 + b"</p>", b"<" * 200_000):
        started = time.monotonic()
        text(b"<!doctype html><html><body>" + hostile)
        assert time.monotonic() - started < 10, hostile[:20]


def test_the_redaktion_shows_a_superseded_text_version_and_prepares_it_again(root, monkeypatch):
    from test_redaktion import BASE, client, csrf
    content = page("<p>Ein Absatz der Seite.</p>")
    retrieval = stored(root, content)
    monkeypatch.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
    KnowledgeStore(context(root, "fall"), AUTHORITY).prepare_text(retrieval.sha256, actor="jutta")
    monkeypatch.undo()
    c = client(root)
    shown = c.get(f"/quelle/{retrieval.retrieval_id}").text
    assert "Frühere Aufbereitung" in shown and f'action="/quelle/{retrieval.retrieval_id}/verarbeiten"' in shown
    response = c.post(f"/quelle/{retrieval.retrieval_id}/verarbeiten", data={"csrf": csrf(shown)},
                      headers={"Origin": BASE})
    location = response.headers["location"]
    deadline = time.monotonic() + 10
    while (job := c.get(location)).status_code != 303 and time.monotonic() < deadline:
        time.sleep(0.05)
    versions = KnowledgeStore(context(root, "fall"), AUTHORITY).text_versions_of(retrieval.sha256)
    assert [v["superseded"] for v in versions] == [True, False]
    assert f'action="/quelle/{retrieval.retrieval_id}/verarbeiten"' not in c.get(job.headers["location"]).text

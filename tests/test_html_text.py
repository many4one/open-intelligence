"""The text version of an HTML original is the deterministic HTML text extraction (the existing preparation,
``ai.document.prepare`` with ``html_text=True``; the markup is read, no page is rendered), and a quote is
verified in it only where it stands as one contiguous passage: never across a block boundary, never with
content the markup hides, never with words added.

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
    assert text(content) == "Grüße & Dank für „alles“ – Bundes\u00adtag"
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
    assert version["representation"] == source_text.HTML_TEXT and version["tool"] == "html-text-extraction"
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
    assert shown["prepared"]["representation"] == source_text.HTML_TEXT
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
    assert prepared.text == prepare(content, "text/html", html_text=False).text


def test_the_html_quote_pattern_tolerates_only_spacing_and_soft_hyphens():
    pattern = source_text.quote_pattern("Wir fordern keine Steuer", source_text.HTML_TEXT)
    assert pattern.search("Wir fordern keine Steuer") and pattern.search("Wir fordern\nkeine Steu\u00ader")
    for other in ("Wir fordern\n\nkeine Steuer", "Wir for-\ndern keine Steuer", "Wir fordern \nkeine Steuer",
                  "Wir fordern keine Ste-uer"):
        assert pattern.search(other) is None, other


# -- limits of the parser ---------------------------------------------------------------------------------

def test_the_parser_runs_no_script_loads_nothing_and_stays_linear(root, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("network access")
    monkeypatch.setattr(socket, "socket", no_network)
    # no ASCII letter after "<": text; after "</" a browser reads a comment up to the next ">"
    assert text(page("<p>a <Äb und </Ü c</p>")) == "a <Äb und"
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


# -- review of PR #168: self-closing tags, end tags, details, hiding styles, Unicode, historical quotes --------

def hidden_from(content: bytes, *secrets: str) -> str:
    shown = text(content)
    for secret in secrets:
        assert secret not in shown, (secret, shown)
    return shown


def test_a_slash_does_not_close_an_ordinary_html_element(root):
    assert hidden_from(page("<div hidden/>Verborgener Text</div><p>Danach</p>"), "Verborgener") == "Danach"
    assert hidden_from(page("<script/>Verborgener Text</script><p>Danach</p>"), "Verborgener") == "Danach"
    assert hidden_from(page("<style/>Verborgener Text</style><p>Danach</p>"), "Verborgener") == "Danach"
    assert hidden_from(page("<div hidden><div/>innen</div>noch versteckt<span/></div><p>sichtbar</p>"),
                       "innen", "versteckt") == "sichtbar"
    assert hidden_from(page("<div hidden><div hidden/>a</div>b</div><p>sichtbar</p>"), "a\n", "b\n") == "sichtbar"
    # void elements have no content, with or without the slash; SVG (foreign content) is never text
    assert text(page("<p>Text<br/>weiter <img hidden/>und <input hidden>Rest</p>")) == "Text\nweiter und Rest"
    assert hidden_from(page("<svg><text/>Grafik</svg><p>sichtbar</p>"), "Grafik") == "sichtbar"
    assert check(root, page("<div hidden/>Verborgener Text</div><p>Danach</p>"), "Verborgener Text") == ["not_found"]


def test_end_tags_are_recognized_by_their_whole_name(root):
    assert hidden_from(page('<script>var a = "</scriptXYZ>Geheim";</script><p>Sichtbar</p>'), "Geheim") == "Sichtbar"
    assert hidden_from(page("<style>p{} </styleXYZ> .Geheim{}</style><p>Sichtbar</p>"), "Geheim") == "Sichtbar"
    assert hidden_from(page("<div hidden><textarea></div></textarea>Geheim</div><p>Sichtbar</p>"),
                       "Geheim") == "Sichtbar"
    assert hidden_from(page("<div hidden><title></div></title>Geheim</div><p>Sichtbar</p>"), "Geheim") == "Sichtbar"
    assert hidden_from(page("<div hidden><!-- </div> -->Geheim</div><p>Sichtbar</p>"), "Geheim") == "Sichtbar"
    assert hidden_from(page('<div hidden><script>"</div>"</script>Geheim</div><p>Sichtbar</p>'), "Geheim") \
        == "Sichtbar"
    assert hidden_from(page("<div hidden><divx>Geheim</divx></div><p>Sichtbar</p>"), "Geheim") == "Sichtbar"


def test_false_end_tags_in_the_head(root):
    head = '<title>Kopftitel</title></headx><script>var s = "</head><p>Geheim</p>";</script><meta content="Meta">'
    content = ('<!doctype html><html><head>' + head + '</head><body><p>Sichtbar</p></body></html>').encode()
    assert hidden_from(content, "Kopftitel", "Geheim", "Meta") == "Sichtbar"
    without_end = '<!doctype html><html><head><title>Kopftitel</title><bodyx>x</bodyx><body><p>Sichtbar</p>'.encode()
    assert "Kopftitel" not in text(without_end) and text(without_end).endswith("Sichtbar")


def test_a_closed_details_element_shows_only_its_summary(root):
    content = page("<details><summary>Zusammenfassung</summary><p>Ausgeklappter Inhalt</p>"
                   "<details open><summary>Innen</summary>Auch innen</details></details><p>Danach</p>"
                   "<details open><summary>Offen</summary><p>Offener Inhalt</p></details>")
    shown = hidden_from(content, "Ausgeklappter", "Innen", "Auch innen")
    assert shown == "Zusammenfassung\n\nDanach\n\nOffen\n\nOffener Inhalt"
    assert check(root, content, "Ausgeklappter Inhalt", "Offener Inhalt") == ["not_found", "verified"]


@pytest.mark.parametrize("style", ["display&colon;none", "display:/* Kommentar */none", "dis&#112;lay: none",
                                   "DISPLAY : NONE !important", "color: red; display:none", "visibility&#58;hidden",
                                   "display:\\6e one", "display: none;"])
def test_hiding_inline_styles_with_entities_comments_and_escapes(root, style):
    content = page(f'<p style="{style}">Geheim</p><p>Sichtbar</p>')
    assert hidden_from(content, "Geheim") == "Sichtbar"


@pytest.mark.parametrize("style", ["display:block", "color:red", "content:'display:none'", "visibility: visible"])
def test_styles_that_hide_nothing(root, style):
    assert text(page(f'<p style="{style}">Sichtbar</p>')) == "Sichtbar"


def _maps_back(prepared, content: bytes, word: str):
    start = prepared.text.index(word)
    first, last = prepared.byte_range(start, start + len(word))
    assert content[first:last].decode("utf-8") == word


@pytest.mark.parametrize("visible", [False, True])
def test_a_capital_i_with_dot_shifts_no_position(root, visible):
    content = ("<!doctype html><html><body><p>" + "İ" * 20 + "</p><script>geheim</script>"
               "<p>sichtbar und weiter</p><p>" + "İstanbul" * 5 + "</p><style>.x{}</style><div hidden>versteckt</div>"
               "<p>Ende İ</p></body></html>").encode()
    prepared = prepare(content, "text/html", html_text=visible)
    blocks = ["İ" * 20, "sichtbar und weiter", "İstanbul" * 5] + ([] if visible else ["versteckt"]) + ["Ende İ"]
    assert prepared.text == ("\n\n" if visible else "\n").join(blocks)
    for word in ("İ" * 20, "sichtbar und weiter", "İstanbul", "Ende İ"):
        _maps_back(prepared, content, word)
    if visible:
        assert "versteckt" not in prepared.text
        assert check(root, content, "sichtbar und weiter", "Ende İ") == ["verified", "verified"]


def _old_quote(root, monkeypatch, content, quote):
    """A quote added before this change: in the page source, as the text version was then."""
    retrieval = stored(root, content)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Die Seite sagt etwas.", kind="quellenaussage", rendering="sinngemaess",
                                actor="jutta")
    monkeypatch.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
    added = knowledge.add_quote(claim, sha256=retrieval.sha256, quote=quote, actor="jutta")
    monkeypatch.undo()
    assert added["status"] == "verified"
    return knowledge, claim, retrieval, added


def test_a_historical_quote_found_only_in_the_page_source_needs_a_new_check(root, monkeypatch):
    content = page('<p>Der Verband fordert einen Deckel.</p><div hidden>Der Verband fordert nichts.</div>',
                   head="<title>Verband fordert Abschaffung</title>")
    knowledge, claim, retrieval, old = _old_quote(root, monkeypatch, content, "Verband fordert Abschaffung")
    with knowledge._db() as db:
        before = tuple(db.execute("SELECT * FROM evidence WHERE id = ?", (old["evidence"],)).fetchone())
    status = knowledge.status(claim)
    assert status["quote"] == "recheck" and not status["evidenced"] and not status["usable"]
    assert knowledge.verify(claim, actor="jutta")[0]["result"] == "ok"  # reproducible in its own text version
    with knowledge._db() as db:  # nothing of the historical evidence is changed or removed
        assert tuple(db.execute("SELECT * FROM evidence WHERE id = ?", (old["evidence"],)).fetchone()) == before
    # a hidden passage is no way out either
    _, hidden_claim, _, _ = _old_quote(root, monkeypatch, page("<p>Sichtbar.</p><p hidden>Der Verband fordert "
                                                               "nichts.</p>"), "Der Verband fordert nichts.")
    assert knowledge.status(hidden_claim)["quote"] == "recheck"
    # the person quotes again from the current text version, replacing the old evidence: checked again
    new = knowledge.add_quote(claim, sha256=retrieval.sha256, quote="Der Verband fordert einen Deckel.",
                              actor="jutta", replaces=old["evidence"])
    assert new["status"] == "verified" and knowledge.status(claim)["quote"] == "verified"


def test_a_historical_quote_that_is_still_in_the_extracted_text_stays_usable(root, monkeypatch):
    content = page("<p>Der Verband <b>fordert</b> einen Deckel.</p>")
    knowledge, claim, _, _ = _old_quote(root, monkeypatch, content, "einen Deckel.")
    assert knowledge.status(claim)["quote"] == "verified"


@pytest.mark.parametrize("html_text", [False, True])
def test_the_text_without_byte_map_is_the_same_text(html_text):
    for body in ("<p>Der <a>Verband</a> fordert&nbsp;einen Deckel.</p><script>x</script>",
                 "<p>" + "İ" * 5 + "</p><div hidden>a</div><details><summary>S</summary>T</details><br>Ende  ",
                 "<p>a</p>\n\n<p> b </p><!-- c --><![CDATA[d]]>&shy;&amp;", "<p>offen <b"):
        content = page(body)
        mapped, bare = prepare(content, "text/html", html_text=html_text), \
            prepare(content, "text/html", html_text=html_text, byte_map=False)
        assert bare.text == mapped.text and len(bare.starts) == len(bare.ends) == 0


# -- second review of PR #168: the current check of a historical quote fails closed; more parser edge cases ----

from open_intelligence.knowledge import texts  # noqa: E402


def _confirmed(root, monkeypatch, content, quote):
    """A historical quote (page source) of a claim a person has confirmed: usable as long as nothing fails."""
    knowledge, claim, retrieval, old = _old_quote(root, monkeypatch, content, quote)
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"]
    return knowledge, claim, retrieval, old


@pytest.mark.parametrize("error", [IndexError("array index out of range"), ValueError("not decodable"),
                                   RecursionError("too deep"), OSError("read failed")])
def test_a_historical_quote_whose_current_extraction_fails_is_not_usable(root, monkeypatch, error):
    knowledge, claim, _, old = _confirmed(root, monkeypatch, page("<p>Der Verband <b>fordert</b> einen Deckel.</p>"),
                                          "einen Deckel.")

    def broken(*args, **kwargs):
        raise error
    monkeypatch.setattr(texts, "extract", broken)
    status = knowledge.status(claim)
    assert status["quote"] == "unavailable" and not status["evidenced"] and not status["usable"]
    today = status["quote_today"][old["evidence"]]
    assert today["state"] == "unavailable" and type(error).__name__ in today["detail"]
    # still reproducible in its own, historical text version; nothing about the failure is stored
    assert knowledge.verify(claim, actor="jutta")[0]["result"] == "ok"
    monkeypatch.undo()
    status = knowledge.status(claim)
    assert status["quote"] == "verified" and status["usable"] and status["quote_today"] == {}


def test_a_historical_quote_whose_original_bytes_are_missing_is_not_usable(root, monkeypatch):
    knowledge, claim, retrieval, old = _confirmed(root, monkeypatch, page("<p>Der Verband fordert einen Deckel.</p>"),
                                                  "einen Deckel.")
    context(root, "fall").originals()._object_path(retrieval.sha256).unlink()  # the record stays, the bytes are gone
    status = knowledge.status(claim)
    assert status["quote"] == "unavailable" and not status["usable"]
    assert status["quote_today"][old["evidence"]]["state"] == "unavailable"
    assert knowledge.verify(claim, actor="jutta")[0]["result"] == "ok"  # the stored text version still holds it


def test_not_there_any_more_and_not_checkable_are_told_apart(root, monkeypatch):
    content = page("<p>Sichtbar.</p>", head="<title>Nur im Kopf</title>")
    knowledge, claim, _, old = _old_quote(root, monkeypatch, content, "Nur im Kopf")
    gone = knowledge.status(claim)
    assert gone["quote"] == "recheck" and gone["quote_today"][old["evidence"]]["state"] == "recheck"
    monkeypatch.setattr(texts, "extract", lambda *a, **k: (_ for _ in ()).throw(ValueError("kaputt")))
    failed = knowledge.status(claim)
    assert failed["quote"] == "unavailable" and failed["quote_today"][old["evidence"]]["state"] == "unavailable"
    assert not gone["evidenced"] and not failed["evidenced"]


def test_the_claim_page_and_the_command_line_show_why_a_historical_quote_waits(root, monkeypatch, capsys):
    from test_redaktion import client
    content = page("<p>Sichtbar.</p>", head="<title>Nur im Kopf</title>")
    knowledge, claim, retrieval, old = _old_quote(root, monkeypatch, content, "Nur im Kopf")
    today = knowledge.prepare_text(retrieval.sha256, actor="jutta")  # today's text version, as the job „Text gewinnen“ makes it
    show = ["show", str(claim), "--workspace", "fall", "--actor", "jutta", "--store", str(root)]
    shown = client(root).get(f"/aussage/{claim}").text
    assert "neu zu belegen" in shown and "nicht im heutigen Text" in shown
    assert knowledge_cli.main(show) == 0
    assert "Neu zu belegen" in capsys.readouterr().out
    knowledge._text_path(today["sha256"]).unlink()  # the stored text of today's version is gone: no check today
    monkeypatch.setattr(texts, "extract", lambda *a, **k: (_ for _ in ()).throw(ValueError("kaputt")))
    shown = client(root).get(f"/aussage/{claim}").text
    assert "Heutige Prüfung nicht möglich" in shown and "nicht verwendbar" in shown
    assert knowledge_cli.main(show) == 0
    assert "Heutige Prüfung nicht möglich" in capsys.readouterr().out


def test_other_formats_are_not_read_for_the_current_check(root, monkeypatch):
    retrieval = stored(root, b"Wir fordern keine Steuer.", name="a.txt")
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("x", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(claim, sha256=retrieval.sha256, quote="keine Steuer.", actor="jutta")
    monkeypatch.setattr(texts, "extract", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read")))
    status = knowledge.status(claim)
    assert status["quote"] == "verified" and status["quote_today"] == {}


def shows(body: str, expected: str, *secrets: str):
    assert hidden_from(page(body), *secrets) == expected, body


def test_what_looks_like_a_tag_inside_an_attribute_value():
    shows('<p title="</p><div hidden>">Sichtbar</p>', "Sichtbar")
    shows('<a ="><div hidden title="x">Verborgen</div><p>Danach</p>', "Danach", "Verborgen")
    shows("<div hidden title=</div>>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows('<div hidden><a title="</div>">Verborgen</a></div><p>Danach</p>', "Danach", "Verborgen")
    shows("<p title='a>b' hidden>Verborgen</p><p>Danach</p>", "Danach", "Verborgen")
    shows("<div style=a=b;display:none>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<div/hidden>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<DIV HIDDEN=until-found>Verborgen</DiV><p>Danach</p>", "Danach", "Verborgen")
    shows('<div a="1"hidden>Verborgen</div><p>Danach</p>', "Danach", "Verborgen")
    # as a browser reads them: "hidden" is here the value of a, or part of an attribute name
    shows("<div a= hidden>Sichtbar</div>", "Sichtbar")
    shows('<div x"hidden>Sichtbar</div>', "Sichtbar")
    shows('<div hidden></div x=">">Sichtbar', "Sichtbar")
    shows("<div hidden></div hidden>Sichtbar", "Sichtbar")


def test_only_html_white_space_ends_a_tag_name():
    shows("<div hidden>a</div\u00a0>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<script>x</script\u00a0>Verborgen</script><p>Danach</p>", "Danach", "Verborgen")
    # "div" followed by an em space is another element's name: the first </div> closes the hidden one
    shows("<div hidden><div\u2003>Verborgen</div>Sichtbar</div><p>Danach</p>", "Sichtbar\n\nDanach", "Verborgen")
    shows("<div\fhidden>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<p>a</p><div\u00a0hidden>Sichtbar</div\u00a0hidden>", "a\n\nSichtbar")


def test_comments_end_as_in_a_browser():
    shows("<!--><div hidden>-->Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<!---><div hidden>-->Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<!-- a --!><div hidden>-->Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows('<!x a="><div hidden>">Verborgen</div><p>Danach</p>', "Danach", "Verborgen")
    shows("<?php ><div hidden> ?>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<![CDATA[ ><div hidden> ]]>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("</ Verborgen><p>Danach</p>", "Danach", "Verborgen")
    shows("<div hidden><!x </div> >Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<div hidden></!</div>>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<div hidden><!-- </div> --!></div><p>Danach</p>", "Danach")
    shows("<div hidden><!--></div>Sichtbar", "Sichtbar")
    shows("<p>a</>b <3 und 1 < 2</p>", "ab <3 und 1 < 2")


def test_scripts_and_raw_text_end_as_in_a_browser():
    shows("<script><!--<script></script>Verborgen--></script><p>Danach</p>", "Danach", "Verborgen")
    shows("<script><!--<script>x-->y</script><p>Danach</p>", "Danach")
    shows("<script><!-->x</script><p>Danach</p>", "Danach")
    shows("<script><!-- x </script><p>Danach</p>", "Danach")
    shows("<div hidden><script><!--<script></script></div>--></script>Verborgen</div><p>Danach</p>", "Danach",
          "Verborgen")
    shows("<textarea><!--</textarea><div hidden>-->Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<p>a</p><title>Verborgen</title><noembed>Verborgen</noembed><noframes>Verborgen</noframes>"
          "<xmp>Verborgen</xmp><textarea>Verborgen</textarea><p>Danach</p>", "a\n\nDanach", "Verborgen")
    shows("<p><ruby>漢<rp>(Verborgen</rp><rt>kan</rt><rp>)</rp></ruby></p>", "漢kan", "Verborgen")
    shows("<div hidden><plaintext></div>Verborgen", "", "Verborgen")
    shows("<p>a</p><plaintext><b>x</b>", "a")
    # a page without <head>: its title is still no text
    assert text(b"<!doctype html><title>Kopftitel</title><style>p{}</style><p>Sichtbar</p>") == "Sichtbar"
    assert text(b"<!doctype html><html hidden><body><p>Verborgen</p></body></html>") == ""
    assert text(b"<!doctype html><body hidden><p>Verborgen</p>") == ""


def test_foreign_content_is_never_text_and_an_ambiguous_end_hides_the_rest():
    shows('<p>Vor <svg><title>Symbol</title><path d="M0 0"/></svg> nach</p>', "Vor nach", "Symbol")
    shows("<svg><style>.a{}</style><text>Grafik</text></svg><p>Danach</p>", "Danach", "Grafik")
    shows("<p>Formel <math><mi>x</mi><annotation>Verborgen</annotation></math> Ende</p>", "Formel Ende", "Verborgen")
    shows('<div hidden><svg/><script>"</div>"</script>Verborgen</div><p>Danach</p>', "Danach", "Verborgen")
    # read as HTML and read as SVG/MathML these end at different places: nothing after them is shown
    for body in ("<div hidden><svg><title><div></title></svg></div>Verborgen</div><p>Danach</p>",
                 '<svg><title><a x="</title></svg>">Verborgen</svg><p>Danach</p>',
                 "<math><style><div hidden></style>Verborgen</div><p>Danach</p>",
                 "<svg><![CDATA[ > </svg> ]]>Verborgen</svg><p>Danach</p>",
                 '<svg><p><script>var x = "</svg>Verborgen";</script></p></svg><p>Danach</p>'):
        hidden_from(page("<p>Davor</p>" + body), "Verborgen")
        assert text(page("<p>Davor</p>" + body)).startswith("Davor")


def test_only_a_summary_that_is_the_first_element_of_closed_details_is_shown():
    shows("<details><div><summary>Verborgen</summary></div>Auch</details><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<details>Verborgen<!-- k --><summary>Zusammenfassung</summary>Auch</details>", "Zusammenfassung",
          "Verborgen", "Auch")
    shows("<details><p>Verborgen</p><summary>S</summary></details><p>Danach</p>", "Danach", "Verborgen")
    shows("<details><summary hidden>Verborgen</summary>Auch</details><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<details><summary>S <details><summary>T </summary> Verborgen </details> mehr </details><p>Danach</p>",
          "S\n\nT\n\nmehr\n\nDanach", "Verborgen")
    shows("<details><summary>S</details> nach <div hidden>Verborgen</div></summary><p>Danach</p>",
          "S\n\nnach\n\nDanach", "Verborgen")


def test_entities_are_decoded_as_a_browser_decodes_them():
    shows("<p>&alpha &amp &notit; &ampx &#65 &copy 2026 &alpha; &unbekannt;</p>",
          "&alpha & ¬it; &x A © 2026 α &unbekannt;")


def test_a_tag_that_never_ends_shows_nothing_more():
    shows("<p>Sichtbar</p><div hidden", "Sichtbar")
    shows('<p>Sichtbar</p><a title="x>Verborgen</a><p>Auch</p>', "Sichtbar", "Verborgen", "Auch")
    shows("<p>Sichtbar</p><div hidden><p>Verborgen</p><div>", "Sichtbar", "Verborgen")


def test_nested_details_and_long_runs_stay_linear():
    for hostile in ("<details><summary>" * 20_000, "<details><summary>x</summary>" * 20_000,
                    "<svg><title>" * 20_000, '<a ="' * 50_000, "<!-->" * 100_000, "</ x" * 100_000,
                    "<script><!--<script>" * 20_000, "<div hidden><svg></svg></div>" * 20_000,
                    "<div hidden><td><table>" + "<div>" * 50_000 + "</td>" * 50_000,
                    "<table hidden>" + "<table>" * 50_000 + "</td>" * 50_000,
                    "<span hidden>" + "<p>" * 50_000 + "</div>" * 50_000 + "</span>" * 50_000,
                    "<div hidden><template>" + "<td>" * 50_000 + "</table>" * 50_000 + "</template>" * 50_000):
        started = time.monotonic()
        text(page(hostile))
        assert time.monotonic() - started < 10, hostile[:24]


def test_an_end_tag_behind_a_table_cell_or_object_does_not_close_the_hidden_element():
    # as a browser builds the tree: an end tag closes nothing across a table, a cell, a caption, an object or a
    # template that was opened inside the element
    shows("<div hidden><table><tr><td></div>Verborgen</td></tr></table>Auch</div><p>Danach</p>", "Danach",
          "Verborgen", "Auch")
    shows("<div hidden><table><caption></div>Verborgen</caption></table></div><p>Danach</p>", "Danach", "Verborgen")
    shows("<div hidden><object></div>Verborgen</object>Auch</div><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<b hidden><table><td></b>Verborgen</td></table>Auch</b><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<div hidden><table><div></table>Verborgen</div><p>Danach</p>", "Danach", "Verborgen")
    shows("<div hidden><table><tr><td>a</td></tr></table></div><p>Sichtbar</p>", "Sichtbar")
    shows("<table hidden><tr><td><table><tr><td>a</td></tr></table>Verborgen</td></tr></table><p>Danach</p>",
          "Danach", "Verborgen")
    shows("<div hidden><table><tr><td></div>Verborgen", "", "Verborgen")


def test_end_tags_a_browser_ignores_do_not_end_a_hidden_element():
    # an inline or unknown element is not closed by its end tag while a block opened inside it is still open
    shows("<span hidden><p></span>Verborgen</p>Auch</span><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<my-box hidden><div></my-box>Verborgen</div></my-box><p>Danach</p>", "Danach", "Verborgen")
    shows("<canvas><div></canvas>Verborgen</div></canvas><p>Danach</p>", "Danach", "Verborgen")
    shows("<span hidden><table><tr><td></span>Verborgen</td></tr></table></span><p>Danach</p>", "Danach", "Verborgen")
    shows("<span hidden><div><span>a</span></div></span><p>Sichtbar</p>", "Sichtbar")
    # a paragraph is not closed across a button, a list item not across a list opened inside it
    shows("<p hidden><button></p>Verborgen</button>Auch</p><p>Danach</p>", "Danach", "Verborgen", "Auch")
    shows("<ul><li hidden><ul></li>Verborgen</ul>Auch</li></ul><p>Danach</p>", "Danach", "Verborgen", "Auch")
    # </body> and </html> close nothing: what follows still belongs to the hidden body
    assert text(b"<!doctype html><html><body hidden><p>Verborgen</p></body><p>Auch</p></html><p>Noch</p>") == ""
    assert text(b'<!doctype html><html style="display:none"><body><p>Verborgen</p></body></html><p>Auch</p>') == ""
    # a table closes its cells and rows, written out or not; a template closes what is open in it
    shows("<div hidden><table><tr><td>a<td>b<tr><td>c</table></div><p>Sichtbar</p>", "Sichtbar")
    shows("<div hidden><table><caption>a</table></div><p>Sichtbar</p>", "Sichtbar")
    shows("<div hidden><template><table><td></template></div><p>Sichtbar</p>", "Sichtbar")
    shows("<div hidden><table><td><template></table>Verborgen</template></td></table></div><p>Danach</p>", "Danach",
          "Verborgen")
    shows("<b hidden><div></b>Sichtbar</div>", "Sichtbar")

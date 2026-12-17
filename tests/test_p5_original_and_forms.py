"""Paket 5: the page „Original“ shows umlauts of an original that is not UTF-8 (abdeckung-6), and the forms of the
Redaktion take an article as long as one that can be imported, and a joint review of more than a thousand
passages (r2-3)."""

import re

import pytest
from starlette.testclient import TestClient

from open_intelligence.acquisition.common import LOCAL_FILE, private_file_restrictions
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.redaktion.app import Config, create_app
from open_intelligence.redaktion.writing import MAX_IMPORT_BYTES
from test_knowledge import AUTHORITY
from test_redaktion import BASE, TOKEN, data, post, root  # noqa: F401 - fixtures


@pytest.fixture
def c(root, tmp_path):
    client = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte"))),
                        base_url=BASE, follow_redirects=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return client


def put_bytes(root, content: bytes, name: str, content_type: str):
    record = OriginalRecord(content, LOCAL_FILE, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-24T10:00:00+00:00", content_type, 200, {})
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=AUTHORITY).retrieval


# -- abdeckung-6 ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("content, content_type", [
    ('<!doctype html><html><head><meta charset="windows-1252"></head><body><p>Müller prüft</p></body></html>'
     .encode("cp1252"), "text/html"),
    ("<html><body><p>Müller prüft</p></body></html>".encode("iso-8859-1"), "text/html; charset=iso-8859-1"),
    ("Müller prüft den Text.".encode("cp1252"), "text/plain"),
])
def test_the_original_shows_umlauts_of_an_original_that_is_not_utf8(c, root, content, content_type):
    original = put_bytes(root, content, "seite", content_type)
    shown = c.get(f"/original/{original.retrieval_id}")
    assert shown.status_code == 200 and shown.headers["content-type"].startswith("text/plain")
    assert "Müller prüft" in shown.text   # not „M�ller pr�ft“
    assert shown.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("written", ["charset=utf-16", "charset=koi8-r", "Content-Type: text/plain; charset=utf-16"])
def test_a_charset_written_inside_a_plain_text_is_not_its_encoding(c, root, written):
    """A plain text in windows-1252 that mentions a charset (a quoted mail header) is still shown with its umlauts."""
    for text in (f"Müller prüft. {written}\n", f"Müller prüft. {written}\n\n"):    # even and odd length
        original = put_bytes(root, text.encode("cp1252"), "brief", "text/plain")
        assert "Müller prüft." in c.get(f"/original/{original.retrieval_id}").text


def test_the_charset_of_the_content_type_of_a_plain_text_is_used(c, root):
    original = put_bytes(root, "Мюллер проверяет.".encode("koi8-r"), "brief", "text/plain; charset=koi8-r")
    assert "Мюллер проверяет." in c.get(f"/original/{original.retrieval_id}").text


def test_the_original_keeps_utf8_and_json_as_they_are(c, root):
    utf8 = put_bytes(root, "Müller prüft; charset=iso-8859-1 steht nur im Text.".encode(), "notiz", "text/plain")
    assert "Müller prüft" in c.get(f"/original/{utf8.retrieval_id}").text
    js = put_bytes(root, '{"text": "Müller prüft", "x": "charset=iso-8859-1"}'.encode(), "dip", "application/json")
    assert "Müller prüft" in c.get(f"/original/{js.retrieval_id}").text


# -- r2-3 ----------------------------------------------------------------------------------------------

PARAGRAPH = "Wort ist lang und hat Umlaute: ä ö ü. " * 30 + "{: .einordnung}\n\n"


def test_an_article_as_long_as_an_importable_one_can_be_saved_in_the_form(c):
    page = c.get("/artikel").text
    assert post(c, "/artikel", page, title="Buch", slug="buch", kind="artikel").status_code == 303
    body = "# Buch\n\n" + PARAGRAPH * ((MAX_IMPORT_BYTES - 100) // len(PARAGRAPH.encode()))
    assert 1024 * 1024 < len(body.encode()) <= MAX_IMPORT_BYTES
    edit = c.get("/artikel/buch/bearbeiten").text
    saved = post(c, "/artikel/buch/speichern", edit, body=body, basis_version="")
    assert saved.status_code == 303, saved.text[:200]   # not 400 „Formular nicht lesbar“
    assert "Version 1 gespeichert" in c.get(saved.headers["location"]).text


def test_an_article_in_another_script_with_crlf_line_ends_can_be_saved_in_the_form(c):
    """URL-encoded, a Cyrillic article grows to about three times its size and a CR LF to six bytes."""
    page = c.get("/artikel").text
    assert post(c, "/artikel", page, title="Kyrill", slug="kyrill", kind="artikel").status_code == 303
    line = "Абзац о регулировании банков. {: .einordnung}\r\n\r\n"
    body = "# Kyrill\r\n\r\n" + line * ((MAX_IMPORT_BYTES - 100) // len(line.encode()))
    assert len(body.encode()) <= MAX_IMPORT_BYTES
    edit = c.get("/artikel/kyrill/bearbeiten").text
    saved = post(c, "/artikel/kyrill/speichern", edit, body=body, basis_version="")
    assert saved.status_code == 303, saved.status_code   # not 400 „Formular nicht lesbar“


def test_a_joint_review_of_more_than_a_thousand_passages_is_read(c):
    page = c.get("/artikel").text
    assert post(c, "/artikel", page, title="Lang", slug="lang", kind="artikel").status_code == 303
    body = "# Lang\n\n" + "".join(f"Absatz {i}. {{: .einordnung}}\n\n" for i in range(1200))
    edit = c.get("/artikel/lang/bearbeiten").text
    assert post(c, "/artikel/lang/speichern", edit, body=body, basis_version="").status_code == 303
    batch = c.get("/artikel/lang/sammelpruefung").text
    count = len(set(re.findall(r'name="p(\d+)"', batch)))
    assert count >= 1200, count
    # More than a thousand fields in one form. Only the first passages are decided (a full decision of 1200
    # passages takes about a minute in the store); the rest are sent undecided, which the handler skips.
    fields = {f"p{i}": ("nein" if i <= 5 else "") for i in range(1, count + 1)}
    done = post(c, "/artikel/lang/sammelpruefung", batch, basis_version="1", **fields)
    assert done.status_code == 303, done.text[:200]   # not 400 „Formular nicht lesbar“ (more than 1000 fields)
    assert "5 Passagen entschieden" in c.get(done.headers["location"]).text


def test_a_body_beyond_the_limit_is_still_refused(c, monkeypatch):
    from open_intelligence.redaktion import app as redaktion_app
    page = c.get("/artikel").text
    monkeypatch.setattr(redaktion_app, "MAX_BODY_BYTES", 4096)
    refused = post(c, "/artikel", page, title="x" * 10_000, slug="x", kind="artikel")
    assert refused.status_code == 413


def test_a_text_field_may_hold_any_article_that_can_be_imported_url_encoded_within_the_body_limit():
    from open_intelligence.redaktion import app, writing
    assert app.MAX_FIELD_BYTES >= 6 * writing.MAX_IMPORT_BYTES      # three per UTF-8 byte, six per CR LF
    assert app.MAX_FIELD_BYTES < app.MAX_BODY_BYTES


def test_a_text_field_beyond_its_limit_is_refused_not_a_server_error(c, monkeypatch):
    from open_intelligence.redaktion import app as redaktion_app
    page = c.get("/artikel").text
    monkeypatch.setattr(redaktion_app, "MAX_FIELD_BYTES", 4096)
    refused = post(c, "/artikel", page, title="x" * 10_000, slug="x", kind="artikel")
    assert refused.status_code == 400 and "Formular nicht lesbar" in refused.text

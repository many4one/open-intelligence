"""Paket 5 (abdeckung-1, abdeckung-5, B-26): a second Redaktion in the same browser does not lock the first one out;
foreign characters in the start token, the session cookie or the form key are refused, never a server error; every
answer carries the browser protection headers, error pages too; and only a message the Redaktion itself made is shown
as its message (``?ok=``)."""

import re

import pytest
from starlette.testclient import TestClient

from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.redaktion.app import Config, create_app

TOKEN_A, TOKEN_B = "a" * 43, "b" * 43
PROTECTION = ("content-security-policy", "x-content-type-options", "referrer-policy", "cache-control",
              "x-frame-options")


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="jutta", purpose="test", protection="standard")
    return root


def _csrf(page: str) -> str:
    return re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)


# -- abdeckung-1 ---------------------------------------------------------------------------------------

def test_a_second_redaktion_in_the_same_browser_does_not_lock_out_the_first(root):
    first = create_app(Config(str(root), "fall", "jutta", TOKEN_A))
    second = create_app(Config(str(root), "fall", "jutta", TOKEN_B))
    a = TestClient(first, base_url="http://127.0.0.1:8001", follow_redirects=False)
    b = TestClient(second, base_url="http://127.0.0.1:8002", follow_redirects=False)
    b._cookies = a._cookies  # one browser, one cookie jar: cookies belong to the host, not to the port
    assert a.get(f"/?token={TOKEN_A}").status_code == 303
    assert a.get("/artikel").status_code == 200
    assert b.get(f"/?token={TOKEN_B}").status_code == 303
    assert b.get("/artikel").status_code == 200
    assert a.get("/artikel").status_code == 200  # the first one still opens
    assert b.get("/artikel").status_code == 200


def test_the_shared_cookie_does_not_grow_without_bound_and_opens_nothing_foreign(root):
    a = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN_A)), base_url="http://127.0.0.1:8001",
                   follow_redirects=False)
    stale = {"Cookie": "oi_redaktion=" + ".".join(f"{n:043d}" for n in range(50)) + "." + "y" * 10}
    assert a.get("/", headers=stale).status_code == 403  # foreign or malformed values open nothing
    login = a.get(f"/?token={TOKEN_A}", headers=stale)
    assert login.status_code == 303
    value = re.search(r"oi_redaktion=([^;]*)", login.headers["set-cookie"]).group(1)
    assert len(value.split(".")) <= 8 and "y" * 10 not in value.split(".")
    assert a.get("/", headers={"Cookie": f"oi_redaktion={value}"}).status_code == 200


# -- abdeckung-5 and B-26: foreign characters ----------------------------------------------------------

def test_foreign_characters_in_token_cookie_and_form_key_are_refused_not_a_server_error(root):
    c = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN_A)), base_url="http://127.0.0.1:8001",
                   follow_redirects=False, raise_server_exceptions=False)
    assert c.get("/?token=%C3%BC").status_code == 403
    assert c.get("/", headers={"Cookie": "oi_redaktion=ü".encode()}).status_code == 403  # as a browser sends it
    assert c.get(f"/?token={TOKEN_A}").status_code == 303
    answer = c.post("/fall/x/aussage", data={"csrf": "ü"}, headers={"Origin": "http://127.0.0.1:8001"})
    assert answer.status_code == 403, answer.text


# -- B-26: protection headers on every answer ----------------------------------------------------------

def test_every_answer_carries_the_protection_headers_error_pages_too(root):
    app = create_app(Config(str(root), "fall", "jutta", TOKEN_A))
    c = TestClient(app, base_url="http://127.0.0.1:8001", follow_redirects=False, raise_server_exceptions=False)
    assert c.get(f"/?token={TOKEN_A}").status_code == 303
    answers = {"kern": c.get("/kern/kern.min.css"), "404": c.get("/gibt-es-nicht"),
               "405": c.post("/", data={"csrf": _csrf(c.get("/").text)}, headers={"Origin": "http://127.0.0.1:8001"}),
               "400 host": c.get("/", headers={"Host": "evil.example"})}
    assert [answers[k].status_code for k in ("kern", "404", "405", "400 host")] == [200, 404, 405, 400]

    async def broken(request):
        raise RuntimeError("kaputt")
    app.router.add_route("/kaputt", broken)
    answers["500"] = c.get("/kaputt")
    assert answers["500"].status_code == 500
    for name, answer in answers.items():
        missing = [h for h in PROTECTION if h not in answer.headers]
        assert not missing, (name, missing)


# -- B-26: ?ok= ----------------------------------------------------------------------------------------

def test_a_text_in_the_address_is_not_shown_as_a_message_of_the_program(root):
    c = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN_A)), base_url="http://127.0.0.1:8001",
                   follow_redirects=False)
    assert c.get(f"/?token={TOKEN_A}").status_code == 303
    page = c.get("/?ok=Ihre+Sitzung+ist+abgelaufen").text
    assert "Ihre Sitzung ist abgelaufen" not in page


def test_a_message_the_redaktion_made_is_still_shown(root):
    c = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN_A)), base_url="http://127.0.0.1:8001",
                   follow_redirects=False)
    assert c.get(f"/?token={TOKEN_A}").status_code == 303
    done = c.post("/schutzstufe", data={"csrf": _csrf(c.get("/").text), "level": "keine_externe_ki"},
                  headers={"Origin": "http://127.0.0.1:8001"})
    assert done.status_code == 303 and done.headers["location"].startswith("/?ok="), done.text
    assert "Schutzstufe: keine externe KI" in c.get(done.headers["location"]).text
    tampered = done.headers["location"].replace("Schutzstufe", "Schutzstuf")
    assert "Schutzstuf: keine externe KI" not in c.get(tampered).text


def test_the_narrow_policy_of_a_pdf_original_is_not_widened(root):
    """A handler's own, stricter value stays: the browser's PDF viewer gets its narrow policy, not the page's."""
    from test_knowledge import put
    pdf = put(root, "%PDF-1.4 kein echtes PDF", "bericht.pdf")
    c = TestClient(create_app(Config(str(root), "fall", "jutta", TOKEN_A)), base_url="http://127.0.0.1:8001",
                   follow_redirects=False)
    assert c.get(f"/?token={TOKEN_A}").status_code == 303
    opened = c.get(f"/original/{pdf.retrieval_id}")
    assert opened.headers["content-type"] == "application/pdf"
    assert opened.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    assert opened.headers["x-frame-options"] == "DENY" and opened.headers["cache-control"] == "no-store"

"""The FragDenStaat reader with a scripted transport (no network).

The payloads are synthetic, in the shape of the platform's published serializers
(github.com/okfde/froide, ``froide/foirequest/serializers.py``).
"""

import json
import urllib.parse

import pytest

from open_intelligence.acquisition import fragdenstaat as fds
from open_intelligence.cli_common import FAILED, NOTHING, OK, PARTIAL, USAGE


class Response:
    def __init__(self, payload, status=200, headers=None):
        self.status, self.headers = status, {"content-type": "application/json", **(headers or {})}
        self._body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def read(self, size):
        chunk, self._body = self._body[:size], self._body[size:]
        return chunk

    def close(self):
        pass


def record(number=1, **changes):
    return {"id": number, "url": f"/anfrage/frage-{number}/", "title": f"Frage {number}", "status": "resolved",
            "readable_status": "Anfrage abgelehnt", "refusal_reason": "§ 4 IFG", "created_at": "2026-04-15T10:00:00+02:00",
            "last_message": "2026-05-19T10:00:00+02:00", "description": "Bitte senden Sie mir …", "user": 4711,
            "public_body": {"name": "Bundesministerium für Wirtschaft und Energie"}, **changes}


def message(**changes):
    return {"timestamp": "2026-05-19T10:00:00+02:00", "is_response": True, "subject": "Bescheid", "content": "Abgelehnt.",
            "content_hidden": False, "sender": "Erika Beispiel", "attachments": [], **changes}


def page(objects, total=None):
    return {"meta": {"limit": 50, "next": None, "offset": 0, "previous": None,
                     "total_count": len(objects) if total is None else total}, "objects": objects}


@pytest.fixture
def run(monkeypatch, capsys):
    def invoke(answer, *argv):
        calls = []

        def transport(url, headers, timeout):
            calls.append((url, headers))
            result = answer(url) if callable(answer) else answer
            if isinstance(result, Exception):
                raise result
            return result if isinstance(result, Response) else Response(result)
        monkeypatch.setattr(fds, "TRANSPORT", transport)
        code = fds.main(list(argv))
        out = capsys.readouterr()
        return code, out.out, out.err, calls
    return invoke


def query(url):
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_search_sends_the_filters_and_shows_status_and_address(run):
    code, out, _, calls = run(page([record()]), "suche", "EnBW & RWE", "--behoerde", "bmwe", "--seit", "2026-01-01")
    assert code == OK
    assert calls[0][0].startswith("https://fragdenstaat.de/api/v1/request/search/?")
    assert query(calls[0][0]) == {"q": "EnBW & RWE", "publicbody": "bmwe", "first_after": "2026-01-01", "limit": "20",
                                  "offset": "0"}
    for text in ("1 Anfragen gefunden", "Frage 1  (Nr. 1)", "Bundesministerium für Wirtschaft", "Anfrage abgelehnt",
                 "§ 4 IFG", "gestellt: 2026-04-15", "https://fragdenstaat.de/anfrage/frage-1/"):
        assert text in out


def test_the_request_names_the_program_and_nobody_else(run):
    _, _, _, calls = run(page([record()]), "suche", "Gas")
    headers = {name.lower(): value for name, value in calls[0][1].items()}
    assert headers["user-agent"] == "OpenIntelligence/0.1" and "many4one" not in str(headers)


def test_search_reads_further_pages_up_to_the_limit(run):
    def answer(url):
        q = query(url)
        start, size = int(q["offset"]), int(q["limit"])
        return page([record(n) for n in range(start + 1, start + size + 1)], total=500)
    code, out, _, calls = run(answer, "suche", "Gas", "--anzahl", "70", "--json")
    data = json.loads(out)
    assert (code, data["gesamt"]) == (OK, 500)
    assert [e["id"] for e in data["anfragen"]] == list(range(1, 71))
    assert [(query(u)["offset"], query(u)["limit"]) for u, _ in calls] == [("0", "50"), ("50", "20")]


def test_search_ends_when_the_server_repeats_a_page(run):
    code, out, _, calls = run(page([record()], total=500), "suche", "Gas", "--anzahl", "200", "--json")
    assert code == PARTIAL and len(json.loads(out)["anfragen"]) == 1 and len(calls) == 2


def test_smaller_pages_than_asked_for_lose_nothing(run):
    def answer(url):
        start = int(query(url)["offset"])
        return page([record(n) for n in range(start + 1, min(start + 20, 60) + 1)], total=60)
    code, out, err, _ = run(answer, "suche", "Gas", "--anzahl", "60", "--json")
    assert (code, err) == (OK, "") and [e["id"] for e in json.loads(out)["anfragen"]] == list(range(1, 61))


def test_a_shortfall_is_named(run):
    code, _, err, _ = run(page([], total=500), "suche", "Gas")
    assert code == PARTIAL and "Unvollständig" in err and "500" in err


def test_nothing_found_differs_from_not_reachable(run):
    code, out, err, _ = run(page([]), "suche", "xyz")
    assert code == NOTHING and "0 Anfragen gefunden" in out and not err
    code, out, err, calls = run(ConnectionResetError(), "suche", "xyz")
    assert code == FAILED and not out and "nicht erreichbar" in err and len(calls) == 2


def test_one_request_with_messages_and_public_attachments(run):
    files = [{"name": "bescheid.pdf", "filetype": "application/pdf", "approved": True,
              "site_url": "https://fragdenstaat.de/anfrage/frage-1/2/anhang/bescheid.pdf"},
             {"name": "ungeprueft.pdf", "approved": False, "site_url": "https://fragdenstaat.de/x"}]
    detail = record(messages=[message(is_response=False, subject="Antrag", content="Meine Frage"),
                              message(attachments=files)])
    code, out, _, calls = run(detail, "anfrage", "1")
    assert code == OK and calls[0][0] == "https://fragdenstaat.de/api/v1/request/1/"
    assert out.index("Antragstellende Person: Antrag") < out.index("Behörde: Bescheid")
    assert "bescheid.pdf" in out and "ungeprueft.pdf" not in out
    assert "Nicht öffentliche Anhänge: 1" in out


def test_an_attachment_address_elsewhere_is_not_shown(run):
    files = [{"name": "a.pdf", "approved": True, "site_url": "https://fragdenstaat.de.example.org/a.pdf"}]
    _, out, _, _ = run(record(messages=[message(attachments=files)]), "anfrage", "1")
    assert "a.pdf" in out and "example.org" not in out


def test_another_host_is_never_asked(run):
    moved = Response({}, 302, {"location": "https://example.org/api/"})
    code, _, err, calls = run(lambda url: moved, "suche", "Gas")
    assert code == FAILED and err and [urllib.parse.urlsplit(u).netloc for u, _ in calls] == ["fragdenstaat.de"]


def test_the_fields_naming_the_requester_are_left_out(run):
    detail = record(messages=[message(is_response=False)])
    for extra in ((), ("--json",)):
        _, out, _, _ = run(detail, "anfrage", "1", *extra)
        assert "Erika Beispiel" not in out and "4711" not in out


def test_a_hidden_text_is_named_as_hidden(run):
    detail = record(messages=[message(content="geheim", content_hidden=True)])
    _, out, _, _ = run(detail, "anfrage", "1")
    assert "nicht öffentlich" in out and "geheim" not in out
    assert "geheim" not in run(detail, "anfrage", "1", "--json")[1]


def test_a_request_by_its_short_address(run):
    code, out, _, calls = run(record(7, messages=[]), "anfrage", "https://fragdenstaat.de/a/7/")
    assert code == OK and "(Nr. 7)" in out and len(calls) == 1


@pytest.mark.parametrize("address", ["https://fragdenstaat.de/anfrage/frage-8/",
                                     "https://fragdenstaat.de/en/request/frage-8/#nachricht-1"])
def test_a_request_by_its_page_address(run, address):
    def answer(url):
        return page([record(7)]) if "slug=" in url else record(7, messages=[])
    code, out, _, calls = run(answer, "anfrage", address)
    assert code == OK and "(Nr. 7)" in out and len(calls) == 2 and query(calls[0][0])["slug"] == "frage-8"


def test_an_unknown_request_is_nothing_found(run):
    code, out, err, _ = run(page([]), "anfrage", "https://fragdenstaat.de/anfrage/gibt-es-nicht/")
    assert (code, out) == (NOTHING, "") and "nicht gefunden" in err
    code, out, err, _ = run(Response({}, 404), "anfrage", "1")
    assert (code, out) == (NOTHING, "") and "nicht gefunden" in err


@pytest.mark.parametrize("address", ["https://example.org/anfrage/x/", "http://fragdenstaat.de/a/7/",
                                     "https://fragdenstaat.de@example.org/a/7/", "https://fragdenstaat.de/klagen/", "x"])
def test_another_address_is_refused_without_a_request(run, address):
    code, _, err, calls = run(page([]), "anfrage", address)
    assert code == USAGE and err and not calls


@pytest.mark.parametrize("answer", [b"<html>", [], {"objects": []}, {"meta": {"total_count": 1}},
                                    page([{"title": "ohne Nummer"}])])
def test_an_unexpected_answer_is_a_failure_not_an_empty_result(run, answer):
    code, out, err, _ = run(Response(answer), "suche", "Gas")
    assert code == FAILED and not out and "Unerwartete Antwort" in err


@pytest.mark.parametrize("detail", [record(2, messages=[]), record(1), record(1, messages=[message(attachments=None)]),
                                    record(1, messages=[message(is_response=None)])])
def test_a_wrong_or_incomplete_request_is_a_failure(run, detail):
    code, out, err, _ = run(detail, "anfrage", "1")
    assert code == FAILED and not out and "Unerwartete Antwort" in err


def test_a_foreign_page_address_is_replaced_and_control_characters_are_removed(run):
    _, out, _, _ = run(page([record(url="//example.org/x", title="Frage\x1b[31m rot")]), "suche", "Gas")
    assert "https://fragdenstaat.de/a/1/" in out and "example.org" not in out and "\x1b" not in out


@pytest.mark.parametrize("argv", [("suche", " "), ("suche", "Gas", "--anzahl", "0"), ("suche", "Gas", "--anzahl", "201")])
def test_bad_input_sends_nothing(run, argv):
    code, _, err, calls = run(page([]), *argv)
    assert code == USAGE and err and not calls


def test_controls_never_reach_the_terminal_and_the_wording_stays(run):
    text = "§\u00a04 Nr.\u00a01, 10\u202f000 Euro\u2028neue Zeile\x9b31m\x7f\u202e\ud800Ende"
    detail = record(title="Frage\n  Stand: gefälscht", messages=[message(content=text)])
    code, out, _, _ = run(detail, "anfrage", "1")
    assert code == OK and "§\u00a04 Nr.\u00a01, 10\u202f000 Euro\nneue Zeile31mEnde" in out
    assert "\n  Stand: gefälscht" not in out
    code, out, _, _ = run(detail, "anfrage", "1", "--json")
    assert code == OK and out.isascii() and "\x7f" not in out
    assert json.loads(out)["nachrichten"][0]["text"] == text
    code, out, _, _ = run(page([record(description=text)]), "suche", "Gas", "--json")
    assert code == OK and out.isascii() and json.loads(out)["anfragen"][0]["beschreibung"] == text

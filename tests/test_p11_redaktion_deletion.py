"""Paket 11 (#207), part C, in the Redaktion: the job that builds the search index refuses an original whose text
version is deleted (decision 8 of 17.12.2026), and the answer to a deletion says what is not finished yet.

Through the browser forms, with the fixtures of the Redaktion's tests. Synthetic data only, no network.
"""

from __future__ import annotations

import re
import time

from open_intelligence.cli_common import context
from open_intelligence.data import output
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY, STATEMENT
from test_redaktion import client, csrf, data, post, root  # noqa: F401 - fixtures
from test_redaktion import BASE
from test_redaktion_writing import public_claim  # noqa: F401 - fixture

WORD = "qzvredaktionsmarke5521"


def upload(c, page, name, content):
    return c.post("/quellen", data={"csrf": csrf(page)}, files={"datei": (name, content)}, headers={"Origin": BASE})


def ended(c, response, wait=20.0) -> str:
    """Follow an import job until it has ended; returns the last page's text."""
    assert response.status_code == 303 and "/quellen/auftrag/" in response.headers["location"], response.text
    location, deadline = response.headers["location"], time.monotonic() + wait
    while True:
        page = c.get(location)
        if page.status_code != 200 or 'http-equiv="refresh"' not in page.text:
            return page.text
        assert time.monotonic() < deadline
        time.sleep(0.05)


def rows(root) -> list[str]:
    index = context(root, "fall").document_index()
    return [d["sha256"] for d in index.documents()] if index.exists() else []


def test_the_job_of_the_redaktion_does_not_index_a_deleted_original_again(root, data):  # noqa: F811
    c = client(root)
    content = f"Gutachten. {STATEMENT} Kennwort {WORD}.".encode()
    ended(c, upload(c, c.get("/quellen").text, "gutachten.txt", content))
    [first] = [r for r in context(root, "fall").originals().list(authority=AUTHORITY) if r.record_id == "gutachten.txt"]
    assert first.sha256 in rows(root)
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    [version] = knowledge.text_versions_of(first.sha256)
    knowledge.block("text_version", version["id"], reason="privacy", actor="jutta", delete=True)
    assert first.sha256 not in rows(root)

    ended(c, upload(c, c.get("/quellen").text, "gutachten-noch-einmal.txt", content))   # the same bytes again
    assert first.sha256 not in rows(root), "the Redaktion's job indexed a deleted original again"
    path = context(root, "fall").document_index().path
    assert WORD.encode() not in path.read_bytes()


def test_the_answer_to_a_deletion_says_what_is_not_finished(root, data, public_claim, monkeypatch):  # noqa: F811
    """A step after the commit fails (the sweep of the stagings): the deletion stands, and the page says so."""
    def failing(root):
        raise OSError("simulated")
    monkeypatch.setattr(output, "remove_for_deletion", failing)
    c = client(root)
    claim_page = c.get(f"/aussage/{public_claim}").text
    version = re.search(r'name="kind" value="text_version"><input type="hidden" name="id" value="(\d+)"', claim_page)
    done = post(c, "/sperren", claim_page, kind="text_version", id=version.group(1), claim=str(public_claim),
                reason="privacy", delete="ja", confirm="ja")
    assert done.status_code == 303
    shown = c.get(done.headers["location"]).text
    assert "Noch nicht abgeschlossen" in shown and "purge-derived" in shown
    assert str(root) not in shown

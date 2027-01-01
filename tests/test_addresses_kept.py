"""What a workspace blocked or deleted does not become public when its address is fetched again (ADR-084, point 3)."""

import sqlite3

import pytest

from open_intelligence.cli_common import context
from open_intelligence.data.original_store import OriginalStore
from open_intelligence.knowledge.store import KnowledgeStore

from test_addresses import AUTHORITY, SENTENCE, URL, Site, article, ctx, documents, fetch, root  # noqa: F401


def public(ctx) -> list:  # noqa: F811
    return documents(context(ctx.root, None))


@pytest.mark.parametrize("body", [SENTENCE, "Neue Fassung. " + SENTENCE], ids=["same file", "changed page"])
@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "text deleted"])
@pytest.mark.parametrize("private", [True, False], ids=["first private", "first public"])
def test_what_is_kept_here_stays_here(ctx, body, delete, private):  # noqa: F811
    site = Site().put(URL, article())
    [first] = fetch(ctx, site, private=private)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    text = knowledge.prepare_text(first.sha256, actor="jutta")["id"]
    knowledge.block("text_version", text, reason="privacy", actor="jutta", delete=delete)
    before = [r.sha256 for r in public(ctx)]
    [again] = fetch(ctx, site.put(URL, article(body=body)))
    assert [r.sha256 for r in public(ctx)] == before and "gesperrt oder gelöscht" in again.private


def test_a_block_on_another_document_changes_nothing(ctx):  # noqa: F811
    other = "https://www.zeitung.de/anderes"
    site = Site().put(URL, article()).put(other, article(body="Ein ganz anderer Artikel über den Deckel."))
    [first] = fetch(ctx, site, private=True)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    knowledge.block("text_version", knowledge.prepare_text(first.sha256, actor="jutta")["id"], reason="privacy", actor="jutta")
    [result] = fetch(ctx, site, other)
    assert result.ok and not result.private and len(public(ctx)) == 1


def test_the_blocked_file_under_another_address_stays_too(ctx):  # noqa: F811
    other = "https://www.zeitung.de/kopie"
    site = Site().put(URL, article()).put(other, article())
    [first] = fetch(ctx, site, private=True)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    knowledge.block("text_version", knowledge.prepare_text(first.sha256, actor="jutta")["id"], reason="privacy", actor="jutta")
    [result] = fetch(ctx, site, other)
    assert result.private and public(ctx) == []


def test_a_reading_that_failed_once_lets_nothing_out(ctx, monkeypatch):  # noqa: F811
    other = "https://www.zeitung.de/anderes"
    site = Site().put(URL, article()).put(other, article(body="Ein ganz anderer Artikel über den Deckel."))
    [first] = fetch(ctx, site, private=True)
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    knowledge.block("text_version", knowledge.prepare_text(first.sha256, actor="jutta")["id"], reason="privacy", actor="jutta")
    site.put(URL, article(body="Neue Fassung. " + SENTENCE))
    read, failed = OriginalStore.stored_addresses, []

    def once(self, *, authority):
        if not failed:
            failed.append(1)
            raise sqlite3.OperationalError("database is locked")
        return read(self, authority=authority)
    monkeypatch.setattr(OriginalStore, "stored_addresses", once)
    results = fetch(ctx, site, other, URL)
    assert failed and [r.ok for r in results] == [False, True]
    assert "gesperrt oder gelöscht" in results[1].private and public(ctx) == []

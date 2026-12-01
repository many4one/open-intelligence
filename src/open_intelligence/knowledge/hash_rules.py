"""One hash rule per table (ADR-080 section 3; K2, N19 of #192): used when a row is saved and when it is erased.

Each rule is SHA-256 over UTF-8 and nothing else: the body of an article version as it is; for a passage
``canonical([kind, label, text])`` and, for its context, ``canonical([title, section, table_head, [text hashes of
its neighbours]])``; for a version of a collection the JSON object ``{"kind", "title", "parts": [[article uid,
version number, version SHA-256], ...]}`` with sorted keys and no spaces. ``canonical`` is JSON with sorted keys,
no spaces and non-ASCII characters as they are. ``tests/test_k2_hash_rules.py`` recomputes every stored hash
with its own implementation (only ``hashlib`` and ``json``) and ``knowledge verify`` does the same in operation.

The title a passage's context is bound to is the heading of the article body when it was saved
(``articles.read``). When a passage is erased, it is taken from the stored row: the version's title if the
version has a passage of kind ``title`` (then the version title is that heading), else none."""

from __future__ import annotations

import json

from open_intelligence.core.foundation import digest


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def article_version(body: str) -> str:
    """``article_versions.sha256``: the body only; the title is not part of it."""
    return digest(body.encode("utf-8"))


def passage_text(kind: str, label: str | None, text: str) -> str:
    """``passages.text_sha256``."""
    return digest(canonical([kind, label, text]).encode())


def passage_context(title: str | None, kind: str, section: str, table_head: str, neighbours: list[str]) -> str:
    """``passages.context_sha256``: the title (none for the title passage itself), the section, the table head
    and the text hashes of the direct neighbours in the same section, in their order."""
    return digest(canonical([title if kind != "title" else None, section, table_head, list(neighbours)]).encode())


def collection_version(kind: str, title: str, parts: list[dict]) -> str:
    """``collection_versions.sha256``: kind, title and the parts in their order, each by the uid of its article,
    the number of the article version and that version's SHA-256 (the titles listed in ``parts`` are not part
    of it)."""
    bound = {"kind": kind, "title": title,
             "parts": [[p["article_uid"], p["version"], p["sha256"]] for p in parts]}
    return digest(json.dumps(bound, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

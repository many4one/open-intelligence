"""Newer stored versions of a case member's source (r4-faelle-1).

A member names one stored original by its SHA-256 (and, in a JSON original, one field by its pointer). When a
collection fetches the same document again and it has changed, the new version is stored as a new original of
the same record (provider, record kind, record id), but the member keeps the version it has: comparisons and
packages stay reproducible. That must never happen silently. ``newer`` says, from what is stored and without
any further record, whether the source has a newer version than the member uses; every entry point shows it
(``case collect`` and the other collectors through ``Intake``, ``case show``, the Redaktion's case page,
``case package`` and the package's release note). Nothing here exchanges a member: the way to the newer version
is to remove the member and collect again, which proposes the newer version for a person to confirm.

What counts as newer: every record (provider, record kind, record id) that holds the member's bytes in a partition
the case may read is looked at, not only the retrieval the member was given (the same bytes can come from DIP and
from a hearing page, or be imported by hand as well), and in a collection run also the record of the part it just
stored, when it is of the same provider and record kind as one of those (another part of the same document, such as
DIP's full text beside the member's PDF, is not a version of it). A record whose newest stored retrieval (by its
retrieval time) has other bytes than the member has a newer version; the newest such one that may be shown is
named. A record that returns to the member's bytes has no newer version. A hand import (``local-file``) has no
record that publishes versions and is never compared. For a member that is one field of a JSON original (a register
statement), the field is compared, not the file: a register entry changes whenever any of its statements does.
The register statement is found again by its number (format-specific reading of the Lobbyregister's JSON,
labelled so), and a statement that had no text and now has one is said so.

Protection: a notice is about two originals, so both must be showable here now (``ScopeContext.show_state``:
not blocked, every copy permits reading, not withdrawn). Otherwise nothing is said about the newer version, not
even that it exists; the member itself is shown and handled as before. A notice names the member's number and
label, dates and SHA-256 prefixes, never a wording.

A member that holds earlier law (``cases.prior_law``) has no newer version: it is in the case because it is the older one.

Known limit: only the newest stored retrieval of each record is looked at. If it may not be shown here, an older
but still newer version that may is not named either.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
import sqlite3
import urllib.parse

from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks
from open_intelligence.data.original_store import LOCAL_FILE, StoreError
from open_intelligence.documents import source_text

DRAFT_PROVIDER = "ministry-draft-bill"   # cases.collect.DRAFT_PROVIDER (which imports this package)
CHANGED, TEXT_PUBLISHED, GONE = "changed", "text-published", "gone"
_STATEMENT = re.compile(r"^/statements/statements/(\d+)(/.*)?$")


@dataclass(frozen=True)
class Newer:
    member: object          # cases.store.Member
    kind: str               # CHANGED | TEXT_PUBLISHED | GONE
    sha256: str             # the newer stored original
    retrieved_at: str       # when it was retrieved

    def as_dict(self) -> dict:
        return {"member": self.member.id, "label": self.member.label, "kind": self.kind,
                "used_sha256": self.member.sha256, "newer_sha256": self.sha256, "retrieved_at": self.retrieved_at}


def _records(ctx, authority, sha256: str, part: dict | None) -> set[tuple[str, str, str]]:
    """Every record (provider, record kind, record id) that holds these bytes in a partition the case may read,
    whichever retrieval the member was given; hand imports (``local-file``) have no versions and are left out.
    With ``part`` (the part a collection run just stored for the member's finding), also that part's record, if it
    has the provider and record kind of one of those records."""
    records = {(r.provider, r.record_kind, r.record_id) for store in ctx.readable() if store.exists()
               for r in store.list(authority=authority, sha256=sha256)}
    records = {record for record in records if record[0] != LOCAL_FILE}
    if part and part.get("retrieval_id"):
        _, stored = ctx.find_original(part["retrieval_id"], authority=authority)
        # only a record of the same kind as one holding the member's bytes is a version of it: another part of
        # the same document (DIP's full text beside the member's PDF, under the same key) is not
        if (stored.provider, stored.record_kind) in {(provider, kind) for provider, kind, _ in records}:
            records.add((stored.provider, stored.record_kind, stored.record_id))
    return records


def _address(retrieval) -> tuple[str, str]:
    """Host and path a draft bill was named by, without the query (there the ministries put the version)."""
    url = urllib.parse.urlsplit((retrieval.metadata or {}).get("official_link") or retrieval.source_url or "")
    return (url.hostname or "").removeprefix("www."), url.path


def _newest_draft(ctx, authority, record, sha256: str):
    """``_newest`` for a draft bill: its record id is a file name such as ``1-Referentenentwurf.pdf``, which other laws'
    drafts have too, and in the public area those of every workspace lie together (ADR-084). Only what came from the
    same address as the member's bytes is a version of it."""
    provider, kind, record_id = record
    stored = [r for store in ctx.readable() if store.exists()
              for copies in store.copies_of(store.digests_of(provider, record_id, authority=authority),
                                            authority=authority).values()
              for r in copies if (r.provider, r.record_kind, r.record_id) == record]
    own = {_address(r) for r in stored if r.sha256 == sha256}
    return max((r for r in stored if _address(r) in own), key=lambda r: r.retrieved_at, default=None)


def _newest(ctx, authority, record, sha256: str):
    if record[0] == DRAFT_PROVIDER:
        return _newest_draft(ctx, authority, record, sha256)
    newest = None
    for store in ctx.readable():
        if not store.exists():
            continue
        found = store.latest(*record, authority=authority)
        if found is not None and (newest is None or found.retrieved_at > newest.retrieved_at):
            newest = found
    return newest


def _numbered(data, pointer: str, number: str | None) -> bool:
    """Whether the member's pointer names a register statement that carries this statement number (format-specific
    reading of the Lobbyregister's JSON); a statement without a number is found again by its place."""
    match = _STATEMENT.match(pointer)
    if not (match and number):
        return False
    statement = source_text.resolve_pointer(data, f"/statements/statements/{match.group(1)}")
    return isinstance(statement, dict) and statement.get("statementNumber") == number


def _statement(data, pointer: str, number: str | None):
    """(value at the member's pointer, the text of its statement) in a stored JSON original; with ``number`` the
    register statement is found by its number. ``None`` when the original no longer holds it."""
    match = _STATEMENT.match(pointer)
    if match and number:
        statements = source_text.resolve_pointer(data, "/statements/statements")
        index = next((i for i, s in enumerate(statements) if isinstance(s, dict)
                      and s.get("statementNumber") == number), None) if isinstance(statements, list) else None
        if index is None:
            return None
        pointer = f"/statements/statements/{index}{match.group(2) or ''}"
    elif match:
        index = int(match.group(1))
    value = source_text.resolve_pointer(data, pointer)
    if value is None:
        return None
    if not match:
        return value, value
    statement = source_text.resolve_pointer(data, f"/statements/statements/{index}")
    text = statement.get("text") if isinstance(statement, dict) else None
    return value, (text.get("text") if isinstance(text, dict) else None)


def _json(ctx, authority, sha256: str, cache: dict):
    if sha256 not in cache:
        try:
            cache[sha256] = json.loads(source_text.read_permitted(ctx, authority, sha256)[1])
        except ValueError:
            cache[sha256] = None
    return cache[sha256]


def newer(cases, member, *, authority, cache: dict | None = None, part: dict | None = None) -> Newer | None:
    """The newer stored version of ``member``'s source, if there is one that may be named here now. ``part``: the
    part a collection run stored for the member's finding (its record is looked at too). Fails quietly: a store
    that cannot be read now (also an SQLite error) names nothing, and never breaks the page or command that asks."""
    try:
        return _newer(cases, member, authority, {} if cache is None else cache, part)
    except (StoreError, source_text.OriginalError, OSError, sqlite3.Error):
        return None


def _newer(cases, member, authority, cache: dict, part: dict | None) -> Newer | None:
    ctx = cases.ctx
    if member.recht:        # earlier law is meant to be the older text (``cases.prior_law``)
        return None
    # the member itself must be showable here now; otherwise nothing is said about any version of it
    if ctx.show_state(member.sha256, (Operation.READ,), authority=authority) != "ok":
        return None
    candidates = {}
    for record in _records(ctx, authority, member.sha256, part):
        latest = _newest(ctx, authority, record, member.sha256)
        if latest is not None and latest.sha256 != member.sha256:
            candidates[latest.retrieval_id] = latest
    # the newest first; a newer version must be showable here now, otherwise nothing is said about it
    for latest in sorted(candidates.values(), key=lambda r: (r.retrieved_at, r.retrieval_id), reverse=True):
        if ctx.show_state(latest.sha256, (Operation.READ,), authority=authority) != "ok":
            continue
        item = _compare(ctx, authority, member, latest, cache)
        if item is not None:
            return item
    return None


def _compare(ctx, authority, member, latest, cache: dict) -> Newer | None:
    if not member.pointer:
        return Newer(member, CHANGED, latest.sha256, latest.retrieved_at)
    old, new = _json(ctx, authority, member.sha256, cache), _json(ctx, authority, latest.sha256, cache)
    if old is None or new is None:
        return None
    number = member.found_by.get("statement")
    number = number if _numbered(old, member.pointer, number) else None
    before, after = _statement(old, member.pointer, number), _statement(new, member.pointer, number)
    if after is None:
        return Newer(member, GONE, latest.sha256, latest.retrieved_at) if before is not None else None
    if before is not None and before[0] == after[0]:
        return None
    published = (not member.pointer.endswith("/text/text") and isinstance(after[1], str) and after[1].strip()
                 and not (before is not None and isinstance(before[1], str) and before[1].strip()))
    return Newer(member, TEXT_PUBLISHED if published else CHANGED, latest.sha256, latest.retrieved_at)


def newer_versions(cases, name: str, *, authority, members=None) -> list[Newer]:
    """Every member of case ``name`` (or of ``members``) whose source has a newer stored version."""
    cache: dict = {}
    found = []
    members = cases.members(name) if members is None else members
    with blocks.opened_together():
        for member in members:
            item = newer(cases, member, authority=authority, cache=cache)
            if item is not None:
                found.append(item)
    return found


def newer_shown(cases, shown, *, authority) -> dict[int, Newer]:
    """``newer_versions`` of the members of ``shown`` (``CaseStore.members_shown``) that are shown, by member id. A
    member hidden there is named by none, even if the state of its original changed since: the page or command
    that lists ``shown`` says nothing of a newer version of a member it does not name (Paket 8)."""
    visible = [s.member for s in shown if not s.hidden]
    return {n.member.id: n for n in newer_versions(cases, None, authority=authority, members=visible)}


def describe(item: Newer, case: str) -> str:
    """One line for the command line."""
    m, when = item.member, item.retrieved_at[:10]
    head = f"member {m.id} ({m.label[:70]}): "
    if item.kind == GONE:
        return (head + f"the newest stored version of the source (retrieved {when}) no longer contains it; the case "
                f"keeps {m.sha256[:12]}")
    way = (f"nothing was exchanged; to use it: case remove {case} {m.id} --reason …, then collect again "
           "(the newer version is proposed)")
    if item.kind == TEXT_PUBLISHED:
        return head + f"the register now has a text for this statement (retrieved {when}); it stays a hint; " + way
    return (head + f"the source has a newer version (retrieved {when}, SHA-256 {item.sha256[:12]}); the case still "
            f"uses {m.sha256[:12]}; " + way)

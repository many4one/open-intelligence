"""The organisations of the register of lobbyists over the cases of several workspaces (ADR-085).

The one reading across workspaces besides sharing and releasing. It reads, stores nothing and hands out nothing but what is named here:
the organisation as its register entry names it, and per case the title, how the entry was found and how many of its statements the case has.

Left out, and only counted:
- a workspace whose protection level is not ``standard``: a stricter one, and one without a known level (``protection.stricter``),
- an entry that may not be shown in the workspace of its case, or that any workspace read here has blocked,
- an entry of a natural person, or one that does not say it is of an organisation.
What a person rejected in a case does not count for it. A title or name that repeats hidden wording of the workspace it comes from is not shown."""

from __future__ import annotations

from collections import Counter
import json
import re
import sqlite3

from open_intelligence import cli_common
from open_intelligence.acquisition.lobbyregister import entry_name
from open_intelligence.cases.store import HIDDEN_MARK, CaseError, CaseStore, Method, Unreadable, _typed_obstacles, member_state
from open_intelligence.data import blocks, scope, sqlite_schema
from open_intelligence.data.original_store import StoreError

OPEN_LEVEL = "standard"
STATEMENT = "lobbyregister-statement:"
MATCHES = ("printed-matter", "title", "topic")          # the strongest first
PAGES = "https://www.lobbyregister.bundestag.de/"
# RuntimeError: a workspace at another schema version (``sqlite_schema.Behind``), or an error of the knowledge store; ValueError: a damaged row
_FAILURES = (CaseError, StoreError, scope.ScopeError, OSError, sqlite3.Error, RuntimeError, ValueError)


def _inner(data, *names):
    for name in names:
        data = data.get(name) if isinstance(data, dict) else None
    return data


def _entry(number: str, content: bytes) -> dict | None:
    """What is shown of a register entry, or None if it is not the entry of an organisation with this number."""
    try:
        data = json.loads(content)
    except ValueError:
        return None
    if not isinstance(data, dict) or data.get("registerNumber") != number \
            or _inner(data, "lobbyistIdentity", "identity") != "ORGANIZATION":
        return None
    version, link = _inner(data, "registerEntryDetails", "version"), _inner(data, "registerEntryDetails", "detailsPageUrl")
    day = re.match(r"\d{4}-\d{2}-\d{2}", str(data.get("sourceDate") or ""))
    spent = [_inner(data, "financialExpenses", "financialExpensesEuro", end) for end in ("from", "to")]
    year = re.match(r"\d{4}", str(_inner(data, "financialExpenses", "relatedFiscalYearEnd") or ""))
    return {"name": entry_name(data), "version": version if type(version) is int else None, "day": day[0] if day else "",
            "link": link if isinstance(link, str) and link.startswith(PAGES) else "",
            "spent": spent if all(type(n) is int for n in spent) else None, "year": year[0] if year else ""}


def _shown(ctx, authority, fields: dict) -> dict:
    """``fields``, with ``HIDDEN_MARK`` for each that repeats hidden wording of this workspace or cannot be checked now."""
    if not _typed_obstacles(ctx, authority, fields, own=False):
        return fields
    return {key: HIDDEN_MARK if _typed_obstacles(ctx, authority, {key: value}, own=False) else value for key, value in fields.items()}


def _of_case(cases: CaseStore, case: dict, authority) -> tuple[list[dict], int, int]:
    """(per organisation of the case what the overview says of it, entries not shown, entries of no organisation)."""
    reviews = cases.reviews(case["name"])
    members = [m for m in cases.members(case["name"]) if m.found_by.method is Method.LOBBYREGISTER
               and m.found_by.get("register_number") and member_state(m, reviews.get(m.id)) != "rejected"]
    by_number: dict[str, list] = {}
    for one in cases.members_shown(case["name"], authority=authority, members=members):
        by_number.setdefault(one.member.found_by.get("register_number"), []).append(one)
    found, hidden, others = [], 0, 0
    for number, listed in by_number.items():
        covered = len({one.member.sha256 for one in listed if one.hidden})
        listed = [one.member for one in listed if not one.hidden]
        entries, unread = [], covered
        for member in {m.sha256: m for m in listed}.values():
            try:
                entries.append((_entry(number, cases.content(member, authority=authority)), member.sha256))
            except Unreadable:
                unread += 1
        known = [(entry, sha256) for entry, sha256 in entries if entry]
        if not known:
            hidden, others = hidden + unread, others + (not unread)
            continue
        hidden += unread
        entry, _ = max(known, key=lambda one: (one[0]["version"] or 0, one[0]["day"]))
        papers = {m.found_by.key: m for m in listed if m.found_by.key.startswith(STATEMENT)}.values()
        matches = {m.found_by.get("match") for m in listed}
        found.append({"number": number, "entry": entry, "originals": {m.sha256 for m in listed},
                      "match": next((m for m in MATCHES if m in matches), ""), "papers": len(papers),
                      "confirmed": sum(m.status == "confirmed" for m in papers)})
    names = _shown(cases.ctx, authority, {"title": case["title"], **{one["number"]: one["entry"]["name"] for one in found}})
    for one in found:
        one["entry"] = {**one["entry"], "name": names[one["number"]]}
        one["title"] = names["title"]
    return found, hidden, others


def overview(root, authority) -> dict:
    """``actors``: each organisation with its newest entry read here and its ``cases``, those in most cases first. ``left_out``:
    workspaces not read for their protection level; ``unread``: workspaces that could not be read now; ``hidden`` and
    ``persons``: entries left out, counted per case."""
    registry = scope.WorkspaceRegistry(root)
    workspaces, invalid = registry.list()
    left_out, unread, counts, rows, contexts, unknown = 0, len(invalid), Counter(), [], [], False
    for workspace in workspaces:
        if workspace.protection != OPEN_LEVEL:
            left_out += 1
            continue
        try:
            ctx = cli_common.context(root, workspace.workspace_id)
            if ctx.scope != workspace.scope:
                raise scope.ScopeError("another workspace answers to this identifier")
        except _FAILURES:
            unread, unknown = unread + 1, True      # what it blocks cannot be asked
            continue
        contexts.append(ctx)            # what it blocks counts even if its cases cannot be read
        try:
            cases, here, seen = CaseStore(ctx), [], Counter()
            with sqlite_schema.reading_only(), blocks.opened_together():
                for case in cases.list():
                    found, hidden, others = _of_case(cases, case, authority)
                    seen.update(hidden=hidden, persons=others)
                    here += [{**one, "workspace": workspace, "case": case["name"]} for one in found]
        except _FAILURES:
            unread += 1
            continue
        rows += here
        counts += seen
    wanted, blocked, failed = {sha256 for row in rows for sha256 in row["originals"]}, set(), set()
    if unknown:
        failed |= wanted
    for ctx in contexts:
        try:
            with sqlite_schema.reading_only():
                blocked |= ctx.blocked_among(wanted)
        except _FAILURES:       # what it blocks is not known now: nothing is shown on a guess
            failed |= wanted
    kept = [row for row in rows if not row["originals"] & (blocked | failed)]
    counts["hidden"] += len(rows) - len(kept)
    open_now = {one.workspace_id for one in registry.list()[0] if one.protection == OPEN_LEVEL}     # a level made stricter meanwhile counts
    left_out += len({one.workspace_id for one in workspaces if one.protection == OPEN_LEVEL} - open_now)
    covered = {row["number"] for row in kept if row["entry"]["name"] == HIDDEN_MARK}       # hidden in one workspace: shown from none
    actors: dict[str, dict] = {}
    for row in kept:
        if row["workspace"].workspace_id not in open_now:
            continue
        actor = actors.setdefault(row["number"], {"number": row["number"], "entry": row["entry"], "cases": []})
        if (row["entry"]["version"] or 0, row["entry"]["day"]) > (actor["entry"]["version"] or 0, actor["entry"]["day"]):
            actor["entry"] = row["entry"]
        actor["cases"].append({key: row[key] for key in ("workspace", "case", "title", "match", "papers", "confirmed")})
    for actor in actors.values():
        if actor["number"] in covered:
            actor["entry"] = {**actor["entry"], "name": HIDDEN_MARK}
        actor["cases"].sort(key=lambda one: (one["title"].casefold(), one["case"]))
    return {"actors": sorted(actors.values(), key=lambda a: (-len(a["cases"]), a["entry"]["name"].casefold(), a["number"])),
            "left_out": left_out, "unread": unread, "hidden": counts["hidden"], "persons": counts["persons"]}

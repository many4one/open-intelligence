"""Approvals that would lapse once hidden wording is compared as the page shows it (#207, Paket 2c).

    uv run python scripts/approvals_lapsing_visible.py --store PATH [--workspace LABEL] [--json]

Paket 2c compares hidden wording as the page shows it: Markdown emphasis, strike-through, code marks, escapes and a
link's address no longer hide a blocked wording, nor does a decomposed umlaut. An approved article version whose text,
or the text of a claim it cites, repeats a hidden wording only in this way was approved before and loses its approval
with the change. This lists them before the change, for the public area and every workspace (or the one named): the
article and version, the hidden claim or quote by its number, and the approved collection versions that contain such
an article version. Shared wordings of other workspaces are not looked at, nor the quotes of cited claims (they are
compared by their place, which Paket 2c does not change). A listed version may already have lost its approval for
another reason.

Reads only: it opens every knowledge database read-only and records nothing; it does not use the stored marks, so it
can be run on a store whose marks were made by the earlier procedure. It names identifiers only, never a wording.
It is a script, not a command of the program.

Exit code 0: nothing found. 1: at least one entry. 2: a knowledge database could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge.articles import Articles, claim_marks
from open_intelligence.knowledge.erasure import repeats
from open_intelligence.knowledge.store import MIN_REUSE_CHARS, READ_OPERATIONS, KnowledgeStore, text_norm, wording_norm


def earlier_norm(text: str) -> str:
    """The comparison before Paket 2c: white space collapsed, case folded."""
    return " ".join((text or "").split()).casefold()


def _hidden(knowledge: KnowledgeStore) -> list[tuple[str, str]]:
    """(what, raw wording) of every hidden claim text and quote, read as ``HiddenWordings`` reads all of them."""
    found = []
    listed = list(Articles(knowledge)._hidden_texts(record=False))
    with knowledge._db() as db:
        for what, _ in listed:
            number = int(what.rsplit(" ", 1)[1].lstrip("A"))
            row = (db.execute("SELECT text FROM claims WHERE id = ?", (number,)) if "claim" in what else
                   db.execute("SELECT quote FROM evidence WHERE id = ?", (number,))).fetchone()
            if row and row[0]:
                found.append((what, row[0]))
    return found


def _lapsing(texts: list[str], hidden: list[tuple[str, str]]) -> list[str]:
    """What the texts repeat now and did not repeat by the earlier comparison (each text normalized once)."""
    now_texts = [text_norm(t) for t in texts]
    before_texts = [earlier_norm(t) for t in texts]
    found = []
    for what, wording in hidden:
        now, before = wording_norm(wording), earlier_norm(wording)
        if len(now) < MIN_REUSE_CHARS:
            continue
        if any(repeats(now, t) for t in now_texts) and \
                not any(len(before) >= MIN_REUSE_CHARS and repeats(before, t) for t in before_texts):
            found.append(what)
    return found


def scan_scope(knowledge: KnowledgeStore) -> list[dict]:
    hidden = _hidden(knowledge)
    if not hidden:
        return []
    entries, lapsing = [], set()
    with knowledge._db() as db:
        versions = db.execute(
            "SELECT a.slug, v.number, v.body FROM article_versions v JOIN articles a ON a.id = v.article WHERE "
            "(SELECT status FROM article_events e WHERE e.version = v.id ORDER BY e.id DESC LIMIT 1) = 'approved' "
            "ORDER BY a.slug, v.number").fetchall()
        claims = {row[0]: row[1] or "" for row in db.execute("SELECT id, text FROM claims")}
        collections = db.execute(
            "SELECT c.slug, v.number, v.parts FROM collection_versions v JOIN collections c ON c.id = v.collection "
            "WHERE (SELECT status FROM collection_events e WHERE e.version = v.id ORDER BY e.id DESC LIMIT 1) = "
            "'approved' ORDER BY c.slug, v.number").fetchall()
    for slug, number, body in versions:
        cited = [int(c) for c in claim_marks(body) if str(c).isdigit()]
        found = _lapsing([body], hidden) + [f"cited claim A{c}: {what}" for c in cited
                                            for what in _lapsing([claims.get(c, "")], hidden)]
        if found:
            lapsing.add((slug, number))
            entries.append({"kind": "article", "slug": slug, "version": number, "repeats": found})
    for slug, number, parts in collections:
        affected = [f"{p['slug']} version {p['version']}" for p in json.loads(parts)
                    if (p.get("slug"), p.get("version")) in lapsing]
        if affected:
            entries.append({"kind": "collection", "slug": slug, "version": number, "parts": affected})
    return entries


def scan(store: Path, workspace: str | None = None) -> tuple[list[dict], list[str]]:
    """(entries, problems) for the public area and every workspace, or only ``workspace``."""
    authority = cli_common.operator_authority("system (nur lesende Liste)", READ_OPERATIONS)
    if workspace is not None:
        labels = [workspace]
    else:
        listed, _ = WorkspaceRegistry(store).list()
        labels = [None] + [w.label for w in listed]
    entries, problems = [], []
    for label in labels:
        area = label or "public"
        try:
            ctx = cli_common.context(store, label)
            knowledge = KnowledgeStore(ctx, authority, read_only=True)
            if not knowledge.path.is_file():
                continue
            entries += [{"area": area, **entry} for entry in scan_scope(knowledge)]
        except Exception as error:   # noqa: BLE001 - every failure is reported, none is taken for "nothing found"
            problems.append(f"{area}: not readable ({type(error).__name__})")
    return entries, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--store", required=True, type=Path)
    parser.add_argument("--workspace")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    entries, problems = scan(args.store, args.workspace)
    if args.json:
        print(json.dumps({"entries": entries, "problems": problems}, indent=1))
    else:
        for e in entries:
            if e["kind"] == "article":
                print(f"{e['area']}: article {e['slug']} version {e['version']} would lose its approval; it repeats "
                      + "; ".join(e["repeats"]))
            else:
                print(f"{e['area']}: collection {e['slug']} version {e['version']} would lose its approval through "
                      + ", ".join(e["parts"]))
        for p in problems:
            print(f"PROBLEM {p}")
        print(f"{len(entries)} entr{'y' if len(entries) == 1 else 'ies'}, {len(problems)} problem(s)")
    return 2 if problems else 1 if entries else 0


if __name__ == "__main__":
    sys.exit(main())

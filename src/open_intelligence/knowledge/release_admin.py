"""Managing research releases (C1.4): the operator's side, apart from the personal research view.

``knowledge.research`` is what a person's view may read, and it names no workspace a valid release does not
name. This module is what the **operator** does and sees when deciding about releases: which workspaces could
be named, which releases exist for a workspace, creating one. It is used only where managing is meant: the
command line (``knowledge research release | releases | revoke``, the operator's own invocation, like
``workspace list``) and the management page of a Redaktion started with ``--manage-releases``. Nothing of it
appears in a search result, a count or a facet.

The operator, here as everywhere, is the name given at start (``--actor``); it is not authentication. Whoever
may start a command or a Redaktion on this store with a name acts as that person. C1.4 adds no user
management; separating people is step E.
"""

from __future__ import annotations

from datetime import datetime, timezone

from open_intelligence.data.releases import Release, ResearchReleases
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import KnowledgeStore

STATE_NAMES = {"valid": "gültig", "expired": "abgelaufen", "revoked": "widerrufen"}


def build_indexes(ctx: ScopeContext, release: Release, authority, *, gain_text: bool = True) -> dict[str, int]:
    """Build the claim index of every workspace a release names, from the claims usable there now; returns the
    number of indexed claims per workspace id. Part of creating a release, never of a search: the research
    view itself stores nothing in another scope. ``gain_text``: whether the check of a claim may gain the text
    of an original that has no stored text version (``KnowledgeStore``; false for the Redaktion, K3a #198
    4.9: such a claim is then not usable and not indexed until its text version is made)."""
    built = {}
    for workspace_id in release.workspaces:
        other = ScopeContext.workspace(ctx.root, workspace_id, rules=ctx.rules, public_providers=ctx.public_providers)
        knowledge = KnowledgeStore(other, authority, gain_text=gain_text)
        if knowledge.path.is_file():
            built[workspace_id] = int(knowledge.rebuild_claim_index()["claims"])
    return built


def create(ctx: ScopeContext, authority, workspaces: list[str], *, purpose: str, valid_until: str, actor: str,
           person: str | None = None, gain_text: bool = True) -> tuple[Release, dict[str, int]]:
    """Create a release, in this order: check everything it must name (nothing is stored, nothing built if it
    would be refused); build the claim index of every named workspace; only then store the release. If an
    index cannot be built, the error is raised and **no release exists**: none that looks valid while the
    search it permits would find nothing. An index already built stays (derived data of its own workspace);
    trying again builds all of them anew. Returns (release, indexed claims per workspace id)."""
    releases = ResearchReleases(ctx.root)
    release = releases.checked(workspaces, purpose=purpose, valid_until=valid_until, actor=actor, person=person)
    built = build_indexes(ctx, release, authority, gain_text=gain_text)
    return releases.save(release), built


def targets(ctx: ScopeContext) -> list:
    """The workspaces a release created from ``ctx`` could name besides it: every other workspace of the store
    with a protection level. Management only: this list names workspaces whether or not a release exists."""
    if not ctx.is_private:
        return []
    own = ctx.scope.split(":", 1)[1]
    return [w for w in ResearchReleases(ctx.root).registry.list()[0]
            if w.workspace_id != own and w.protection is not None]


def overview(ctx: ScopeContext, *, person: str, now: datetime | None = None) -> list[dict]:
    """Every release that names the workspace of ``ctx``, newest first, with its state now, the labels of its
    workspaces and whether it is for ``person``. Management only: it also shows revoked and expired releases
    and those for other people."""
    if not ctx.is_private:
        return []
    own = ctx.scope.split(":", 1)[1]
    releases = ResearchReleases(ctx.root)
    names = {w.workspace_id: w.label for w in releases.registry.list()[0]}
    now = now or datetime.now(timezone.utc)
    return [{"release": r, "state": r.state(now), "state_name": STATE_NAMES[r.state(now)], "mine": r.person == person,
             "workspaces": [names.get(w, "nicht mehr vorhanden") for w in r.workspaces]}
            for r in releases.list()[0] if own in r.workspaces]

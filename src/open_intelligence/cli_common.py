"""Shared command-line conventions: exit codes, common options, operator authority and
the trusted scope context of one invocation.

Exit codes (all commands): 0 success, 1 nothing found, 2 usage, configuration or
authorization error, 3 partial success, 4 failed, 5 integrity verification failed.
"""

import os

from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import ScopeContext, is_private

OK, NOTHING, USAGE, PARTIAL, FAILED, INTEGRITY = 0, 1, 2, 3, 4, 5
DEFAULT_STORE = "open-intelligence-store"


def add_common(parser, *, json: bool = True, workspace: bool = True, store_help: str | None = None):
    """--actor, --store and optionally --workspace and --json, identical for every command."""
    parser.add_argument("--actor", required=True,
                        help="name of the local operator, recorded with what is stored (not authentication)")
    parser.add_argument("--store", default=os.environ.get("OI_STORE", DEFAULT_STORE),
                        help=store_help or "store directory (default: $OI_STORE or ./open-intelligence-store)")
    if workspace:
        parser.add_argument("--workspace", help="private workspace (label or id) to work in; default: public area")
    if json:
        parser.add_argument("--json", action="store_true", help="machine-readable output")


def operator_authority(actor: str, operations) -> OperatorAuthority:
    """The local operator's decision for this invocation; it is not authentication."""
    return OperatorAuthority(actor.strip(), RESEARCH_PURPOSE, frozenset(operations),
                             "explicit local CLI operator invocation (not authentication)")


def context(store, workspace: str | None) -> ScopeContext:
    """The trusted scope context of one CLI invocation. An empty or blank workspace
    reference is an error, never a silent fallback to the public area."""
    from open_intelligence.acquisition import sources  # the connectors themselves import this module
    if workspace is not None:
        return ScopeContext.workspace(store, workspace, public_providers=sources.PUBLIC_PROVIDERS)
    return ScopeContext.public(store, public_providers=sources.PUBLIC_PROVIDERS)


def current_restrictions(retrieval):
    """Current trusted restrictions of a stored retrieval (None = none configured). For a
    file the operator imported into a workspace, the restrictions set at import are the
    operator's decision; they can only narrow what the operator authority permits. For a document
    from a public website (a web connector, or a file imported with ``--public-url``) the current
    rule applies (ADR-067) to both addresses stored with it: the one it was requested at and the one
    that served it after a redirect (e.g. bmj.de to bmjv.de). A prohibition of either website, also
    one recorded later, withdraws external processing. Since the stored restrictions apply too, a
    current rule never lifts a stored prohibition."""
    from open_intelligence.acquisition import sources
    if retrieval.provider == LOCAL_FILE and is_private(retrieval.scope):
        if retrieval.metadata.get("public_url"):  # downloaded from a public page: the website's current rule
            return sources.web_restrictions_for_urls(retrieval.source_url, retrieval.final_url)
        return retrieval.restrictions
    if retrieval.provider in sources.WEB_SOURCES:
        return sources.web_restrictions_for_urls(retrieval.source_url, retrieval.final_url)
    return sources.TRUSTED_RESTRICTIONS.get(retrieval.provider)

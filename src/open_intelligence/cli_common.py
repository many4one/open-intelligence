"""Shared command-line conventions: exit codes, common options, operator authority and
the trusted scope context of one invocation.

Exit codes (all commands): 0 success, 1 nothing found, 2 usage, configuration or
authorization error, 3 partial success, 4 failed, 5 integrity verification failed.
"""

import os

from open_intelligence.acquisition.common import RESEARCH_PURPOSE
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.data.scope import ScopeContext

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
        return ScopeContext.workspace(store, workspace, rules=sources.RULES, public_providers=sources.PUBLIC_PROVIDERS)
    return ScopeContext.public(store, rules=sources.RULES, public_providers=sources.PUBLIC_PROVIDERS)

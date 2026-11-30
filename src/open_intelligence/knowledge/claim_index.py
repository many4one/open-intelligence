"""The claim index lives in ``data/`` (it is storage, and ``ScopeContext`` opens it): this name stays for the
knowledge layer and its callers. ``data/`` imports nothing from the modules above it (ADR-079)."""

from open_intelligence.data.claim_index import *  # noqa: F401,F403
from open_intelligence.data.claim_index import ClaimIndex  # noqa: F401

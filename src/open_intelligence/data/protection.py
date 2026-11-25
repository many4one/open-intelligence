"""One place that decides every way content leaves a workspace (C1.0c, docs/c1-plan.md).

Every way out asks ``authorize`` first, before any content moves: a released export, external model
processing, and (not set up yet) upload, publication or sending content over the network. The decision
uses the workspace's protection level, the operator's authority for this run and, for external model
processing, the stored and current rules of every original involved.

Fail closed:

- a workspace whose protection level is not set, not known or not readable lets nothing out; the level is
  read from the manifest at every decision, so a change while a job runs applies to its next way out;
- ``keine_externe_ki`` refuses external model processing whatever a source permits;
- no level is a permission for the other ways: upload, publication and sending content over the network
  need a permission of their own, which does not exist yet (step F), so they are refused.

Ways in (importing, local processing, local indexes) are not decided here; they stay inside the
workspace, and the level travels with it (its manifest).
"""

from __future__ import annotations

from enum import Enum

from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS


class Way(str, Enum):
    EXPORT = "released export"
    EXTERNAL_AI = "external model processing"
    UPLOAD = "upload"
    PUBLICATION = "publication"
    NETWORK = "sending content over the network"


def refused(message: str) -> StoreError:
    return StoreError("protection", message)


def authorize(ctx, authority, way: Way, *, originals=()) -> dict:
    """Allow ``way`` for this context and authority, or raise ``StoreError("protection", …)``.

    ``originals``: (store, retrieval) pairs whose content would leave, checked for EXTERNAL_PROCESS under
    their stored and current rules. Returns what was decided (way, level), for the record."""
    level = getattr(ctx, "protection", None)
    if level not in PROTECTION_LEVELS:
        raise refused(f"{ctx.label}: the protection level is not set or unknown, so no {way.value} is "
                      "allowed; set it with 'workspace protect' (only an explicit level lets content out)")
    # ``ctx.protection`` is read from the manifest at this moment, never from a cache: a level made
    # stricter, removed or made unreadable while a job runs applies here (fail closed).
    if way is Way.EXPORT:
        authority.require(Operation.REFERENCE)
    elif way is Way.EXTERNAL_AI:
        if level == "keine_externe_ki":
            raise refused(f"{ctx.label} excludes external model processing (protection level "
                          "keine_externe_ki), whatever its sources permit")
        authority.require(Operation.EXTERNAL_PROCESS)
        for store, retrieval in originals:
            store.check(retrieval, Operation.EXTERNAL_PROCESS, authority=authority)
    else:
        raise refused(f"{way.value} is not set up and needs a permission of its own; the protection level "
                      f"{level} is no such permission")
    return {"way": way.value, "level": level, "scope": ctx.label}

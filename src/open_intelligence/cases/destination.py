"""Where a case's connectors store what they fetch from public sources (ADR-084, point 3).

What is fetched from the internet belongs to the public area: every workspace may use it. It stays in the workspace

- while its protection level is stricter than the public area's, or not set (``addresses.stays_private``);
- if this workspace has blocked it, deleted its text, or done so with a claim, quote or history comparison resting on
  it: fetching it again must not hand it to the other workspaces. The same holds for every other stored version and
  kind of the document (same provider and record id: a new version, the full text beside the PDF).

Both are asked anew for every document, also during a long run. What the public area holds already stays there.

What the workspace already holds and has not blocked is fetched once more and then lies in the public area too; the
copy in the workspace stays, and its rules go on to apply there.

Limits: a source that gives a new version a new record id (bundestag.de numbers every file of a hearing anew) offers
a new document, which goes to the public area. Deleting a whole original (``originals delete``) is no block: fetched
again it is public, unless its text had been prepared and the very same file comes back.
"""

from __future__ import annotations

from hashlib import sha256

from open_intelligence import cli_common
from open_intelligence.cases.addresses import stays_private
from open_intelligence.data import blocks


def store_for(ctx):
    """The original store, or what stands for it, the connectors of a case in ``ctx`` write to."""
    return PublicFirst(ctx) if ctx.is_private else ctx.originals()


class PublicFirst:
    """What ``acquisition.collect`` asks of an original store: the public area's answers, except for a document
    this workspace keeps to itself. Block data that cannot be read refuses."""

    def __init__(self, ctx):
        self._ctx, self._own = ctx, ctx.originals()
        self._public = cli_common.context(ctx.root, None).originals()

    def _kept(self, provider: str, record_id: str, authority, *digests: str) -> bool:
        """Whether this workspace has blocked this document or something resting on it."""
        held = {sha for store in (self._own, self._public) if store.exists()
                for sha in store.digests_of(provider, record_id, authority=authority)}
        return bool(blocks.touched_in(self._ctx.directory, held | set(digests)))

    def latest(self, provider: str, record_kind: str, record_id: str, *, authority):
        """The newest stored version, to tell whether the source has a newer one."""
        if stays_private(self._ctx, False):
            stores = [self._own]
        elif self._kept(provider, record_id, authority):
            stores = [self._own, self._public]      # wherever it lies: a kept document is not fetched again
        else:
            stores = [self._public]
        found = [store.latest(provider, record_kind, record_id, authority=authority) for store in stores if store.exists()]
        return max((r for r in found if r is not None), key=lambda r: r.retrieved_at, default=None)

    def read(self, retrieval_id: str, *, authority):
        store, retrieval = self._ctx.find_original(retrieval_id, authority=authority)
        return store.read(retrieval.retrieval_id, authority=authority)

    def put(self, record, *, restrictions, authority):
        private = stays_private(self._ctx, False) or self._kept(record.provider, record.record_id, authority,
                                                                sha256(record.content).hexdigest())
        return (self._own if private else self._public).put(record, restrictions=restrictions, authority=authority)

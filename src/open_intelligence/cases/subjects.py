"""What a case is for the protection decision (ADR-079, section 1: resolution).

A case's pages, its package, its coverage page and its order file are made from its members: the stored
originals a person or a search put into it. Every member counts, confirmed or only proposed, because the
coverage of a case names and compares the proposed ones too. The decision (``data/protection``) asks the
subject for these facts at the moment it decides; the subject is made by ``CaseStore.output_subject`` only.

Reads only (the members of the case as stored now), so it may be asked inside the transaction that records a
release.
"""

from __future__ import annotations

from open_intelligence.data import protection
from open_intelligence.data.protection import Facts

_TOKEN = protection.resolver_token(__name__)


class CaseSubject:
    kind = "case"

    def __init__(self, token, store, name: str, full_text: tuple[str, ...]):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (CaseStore.output_subject)")
        self._store, self._name, self._full_text = store, name, full_text
        self._incarnation = store.incarnation(name)          # raises if there is no such case
        self.reference = f"{name}/{self._incarnation}"

    def facts(self, ctx, authority) -> Facts:
        store = self._store
        if store.incarnation(self._name) != self._incarnation:   # deleted and made again meanwhile
            return Facts(store.ctx.scope, self.reference, (), False)
        originals = tuple(sorted({member.sha256 for member in store.members(self._name)}))
        obstacles = ()
        if not set(self._full_text) <= set(originals):
            obstacles = (f"case {self._name}: a document that goes out in full is no member of the case any more",)
        return Facts(store.ctx.scope, self.reference, originals, True,
                     full_text=tuple(sha for sha in self._full_text if sha in originals), obstacles=obstacles)


def case(store, name: str, full_text=()) -> CaseSubject:
    return CaseSubject(_TOKEN, store, name, tuple(dict.fromkeys(full_text)))

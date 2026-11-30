"""What a case is for the protection decision (ADR-079, section 1: resolution).

A case's pages, its package, its coverage page and its order file are made from its members: the stored
originals a person or a search put into it. The decision (``data/protection``) asks the subject for its facts
at the moment it decides; the subject is made by ``CaseStore.output_subject`` only.

**The subject is bound to what the output was made from.** It is made *before* the content, and remembers the
members of the case as they are then. The code that makes the content tells it afterwards which originals
the content holds, which of them in full, and under which recorded permission (``made_from``). When the
decision asks, the members must still be exactly those: a member removed, exchanged, confirmed or added while
the output was made means the output is not the case any more, and nothing leaves. The facts name every
original the content was made from **and** every member (the coverage of a case names and compares proposed
ones too), so a document that was taken out of the case in between is still checked, and refused.

Reads only (the members of the case as stored now), so it may be asked inside the transaction that records a
release.
"""

from __future__ import annotations

from open_intelligence.data import protection
from open_intelligence.data.protection import Facts

_TOKEN = protection.resolver_token(__name__)


class CaseSubject:
    kind = "case"

    def __init__(self, token, store, name: str):
        if token is not _TOKEN:
            raise protection.refused("a subject is made by its resolver (CaseStore.output_subject)")
        self._store, self._name = store, name
        self._incarnation = store.incarnation(name)          # raises if there is no such case
        self._members = self._now()
        self._made: tuple | None = None                      # (originals, full text, permissions) of the content
        self.reference = f"{name}/{self._incarnation}"

    def _now(self) -> tuple:
        return tuple(sorted((member.id, member.sha256, member.role, member.status, member.pointer)
                            for member in self._store.members(self._name)))

    def made_from(self, originals=None, *, full_text=(), permissions=None) -> None:
        """What the content that is about to leave was made from: the SHA-256 of its originals (default: every
        member), those that go out in full, and for those of them that are not official the permission the
        operator recorded (SHA-256 -> text). Only members of the case as it was when the subject was made."""
        members = {sha for _, sha, _, _, _ in self._members}
        used = members if originals is None else set(originals)
        full, permitted = tuple(dict.fromkeys(full_text)), dict(permissions or {})
        if not used <= members or not set(full) <= used or not set(permitted) <= set(full):
            raise protection.refused(f"case {self._name}: the output names a document that is no member of the "
                                     "case, or one in full that it does not hold")
        self._made = (tuple(sorted(used)), full, tuple(sorted((sha, " ".join(str(text).split()))
                                                             for sha, text in permitted.items())))

    def facts(self, ctx, authority) -> Facts:
        store = self._store
        if store.incarnation(self._name) != self._incarnation:   # deleted and made again meanwhile
            return Facts(store.ctx.scope, self.reference, (), False)
        obstacles = []
        if self._made is None:
            obstacles.append(f"case {self._name}: nothing was prepared for this output")
        if self._now() != self._members:
            obstacles.append(f"the documents of case {self._name} changed while the output was made (one was "
                             "removed, exchanged, confirmed or added); make it again")
        used, full, permitted = self._made or ((), (), ())
        originals = tuple(sorted({sha for _, sha, _, _, _ in self._members} | set(used)))
        return Facts(store.ctx.scope, self.reference, originals, True, full_text=full,
                     full_text_permitted=permitted, obstacles=tuple(obstacles))


def case(store, name: str) -> CaseSubject:
    return CaseSubject(_TOKEN, store, name)

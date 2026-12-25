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

**The content is made from what the subject read** (Paket 9, owner decision 3 of 19.12.2026). The subject reads
the case once when it is made: its row (title, question), its members and its recorded searches. The code that
makes the content reads the case through ``store`` (``CaseSubject.store``), a read-only view of the case store that
answers ``get``, ``members`` and ``searches`` for this case from that reading and everything else from the store. A
text changed and changed back while the output is made (A, B, A) therefore never enters it: the content holds the
texts of the reading, the decision compares the reading with the case as stored then, and the one rule of typed
fields is asked for both (``facts``).

Reads only (the members of the case as stored now), so it may be asked inside the transaction that records a
release.
"""

from __future__ import annotations

import copy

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
        read = self._read()
        self._members, self._texts = self._state(*read)
        self.store = _as_read(store, name, *read)            # what the content is made from (decision 3)
        self._made: tuple | None = None                      # (originals, full text, permissions) of the content
        self._fields: dict | None = None                     # the fields a package carries beside the documents
        self._texts_read: tuple = ()                         # (SHA-256, representation, text, hidden places) of the content
        self.reference = f"{name}/{self._incarnation}"

    def _read(self) -> tuple[dict, list, list]:
        """The case as stored now: its row, its members and its recorded searches (each read once)."""
        store, name = self._store, self._name
        return store.get(name), store.members(name), store.searches(name)

    @staticmethod
    def _state(case: dict, members: list, searches: list) -> tuple[tuple, tuple]:
        """The members of a reading (id, SHA-256, role, status, pointer), and its texts: the title and the question,
        the label, note and link of every member, the query and note of every recorded search (Paket 9, owner
        decision 3 of 19.12.2026). An output carries them; one corrected while it was made would leave with a text
        the decision did not read."""
        texts = (case.get("title"), case.get("question"),
                 tuple(sorted((member.id, member.label, member.note, member.link) for member in members)),
                 tuple((search["query"], search["note"]) for search in searches))
        return tuple(sorted((member.id, member.sha256, member.role, member.status, member.pointer)
                            for member in members)), texts

    def _now(self) -> tuple[tuple, tuple]:
        """The members and texts of the case as stored now (``_state``)."""
        return self._state(*self._read())

    def originals(self) -> tuple[str, ...]:
        """The SHA-256 of every member of the case as it was when the subject was made: what the decision checks for
        this output (``facts``; the coverage page of a package names every member). Recorded with a release, so that
        ``CaseStore.released`` asks them all again later (Paket 10)."""
        return tuple(sorted({sha for _, sha, _, _, _ in self._members}))

    def made_from(self, originals=None, *, full_text=(), permissions=None, fields: dict | None = None,
                  texts=(), carried: dict | None = None) -> None:
        """What the content that is about to leave was made from: the SHA-256 of its originals (default: every
        member), those that go out in full, and for those of them that are not official the permission the
        operator recorded (SHA-256 -> text). Only members of the case as it was when the subject was made.
        ``fields`` (a package): what it carries beside the documents and was given for it (``{name: text}``:
        recipient, purpose, hosting, the reason of each full text; ``{}`` for the order file and the coverage page,
        which carry nothing beside the case, Paket 10); with them, the decision asks the one rule of typed fields
        again for these and for what was typed into the case (``CaseStore.field_obstacles``). ``texts`` (a package):
        the stored texts its pages were made from, each with what was hidden of it then (SHA-256, representation, text,
        ``CaseStore.hidden_places``); the decision asks once more, so a quote hidden meanwhile refuses. ``carried`` (a
        package): the texts it holds that are no typed field (``CaseStore.field_obstacles``), asked with ``fields``."""
        members = {sha for _, sha, _, _, _ in self._members}
        used = members if originals is None else set(originals)
        full, permitted = tuple(dict.fromkeys(full_text)), dict(permissions or {})
        if not used <= members or not set(full) <= used or not set(permitted) <= set(full):
            raise protection.refused(f"case {self._name}: the output names a document that is no member of the "
                                     "case, or one in full that it does not hold")
        self._made = (tuple(sorted(used)), full, tuple(sorted((sha, " ".join(str(text).split()))
                                                             for sha, text in permitted.items())))
        self._fields = dict(fields) if fields is not None else None
        self._carried = dict(carried or {})
        self._texts_read = tuple(texts)

    def _hidden_now(self, authority, sha256: str, text: str, representation: str):
        """What is hidden of a document now, or None where that cannot be told (a quote hidden meanwhile whose place
        is not known): not what it was when the output was made, so it refuses."""
        from open_intelligence.knowledge.store import KnowledgeError    # it imports the case store
        try:
            return self._store.hidden_places(authority, sha256, text, representation)
        except KnowledgeError:
            return None

    def facts(self, ctx, authority) -> Facts:
        store = self._store
        if store.incarnation(self._name) != self._incarnation:   # deleted and made again meanwhile
            return Facts(store.ctx.scope, self.reference, (), False)
        obstacles = []
        if self._made is None:
            obstacles.append(f"case {self._name}: nothing was prepared for this output")
        members, texts = self._now()
        if members != self._members:
            obstacles.append(f"the documents of case {self._name} changed while the output was made (one was "
                             "removed, exchanged, confirmed or added); make it again")
        if texts != self._texts:
            # names the kind of text only, never what it says (Paket 9)
            obstacles.append(f"a text of case {self._name} (its title or question, a label, note or link of a "
                             "member, or a search) changed while the output was made; make it again")
        if self._fields is not None:
            # read now, inside the transaction that records the release (ADR-079): a wording hidden, or a field of
            # the case corrected, while the output was made counts (Paket 9, owner decision 7; Paket 10, decision 3)
            # asked for the case as stored now and for the reading the content was made from (``store``): a text
            # hidden since then counts in either
            # (what the package carries besides is the same for both, so it is asked once)
            for found in (store.field_obstacles(self._name, authority, self._fields, self._carried),
                          self.store.field_obstacles(self._name, authority, self._fields)):
                obstacles += [obstacle for obstacle in found if obstacle not in obstacles]
        if any(self._hidden_now(authority, sha, text, representation) != hidden
               for sha, representation, text, hidden in self._texts_read):
            obstacles.append(f"what is hidden of a document of case {self._name} changed while the output was made; "
                             "make it again")
        used, full, permitted = self._made or ((), (), ())
        originals = tuple(sorted({sha for _, sha, _, _, _ in self._members} | set(used)))
        return Facts(store.ctx.scope, self.reference, originals, True, full_text=full,
                     full_text_permitted=permitted, obstacles=tuple(obstacles))


_WRITES = ("create", "add", "remove", "correct", "delete", "review", "confirm", "record_search", "recording_release",
           "decide", "forget_removal_reasons")


def _as_read(store, name: str, case: dict, members: list, searches: list):
    """A read-only view of ``store`` in which the case ``name`` is the reading (``case``, ``members``,
    ``searches``): ``get``, ``members`` and ``searches`` of this case answer from it (copies), every other read goes
    to the store, and every method that writes refuses. Its own methods (``order``, ``compared``,
    ``members_shown``, ``field_obstacles`` …) read through these, so they see the reading too."""
    view = copy.copy(store)
    real_get, real_members, real_searches = store.get, store.members, store.searches
    view.get = lambda asked: dict(case) if asked == name else real_get(asked)
    view.members = lambda asked: list(members) if asked == name else real_members(asked)
    view.searches = lambda asked: [dict(search) for search in searches] if asked == name else real_searches(asked)

    def refused(*args, **kwargs):
        raise protection.refused("the reading an output is made from is read-only (CaseSubject.store)")
    for write in _WRITES:
        setattr(view, write, refused)
    return view


def case(store, name: str) -> CaseSubject:
    return CaseSubject(_TOKEN, store, name)

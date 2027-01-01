"""One place that decides every way content leaves a workspace (C1.0c; ADR-071, amended by ADR-079).

Three parts with separate responsibilities (ADR-079):

- **resolution**: the module that owns a subject (an article version, a case, originals) turns it into the
  facts that matter for protection (``Facts``). Subjects are made only by resolver functions of the owning
  modules (``RESOLVERS``);
- **decision** (this module): ``decide_output`` for content that leaves as files or as a response,
  ``decide_model_request`` for one request to a model. The decision reads the workspace's level, every stored
  copy of every original with its stored and current rules, and the blocks itself, and asks the subject for
  its facts at the moment it decides. A caller supplies none of this;
- **enforcement**: ``data/output.py`` (files, responses) and the guard of the model adapter move content out
  only with a permit this module issued, for exactly what the permit names.

Fail closed:

- a workspace whose protection level is not set, not known or not readable lets nothing out; the level is
  read from the manifest at every decision, so a change while a job runs applies to its next way out;
- a level that is not in ``LEVELS`` allows nothing; so does an inherited level that is unknown;
- a subject whose sources cannot be established completely is refused; so is a source that is blocked, not
  stored, or has one stored copy whose rules forbid;
- a permit is valid once, in this process, for one operation, one target and one content.

What this protects against: programming errors of callers (a forgotten check, facts chosen by the caller, a
permit used for something else). It does not protect against foreign Python code in the same process, which
can replace any function here (ADR-079, section 9).

The earlier interface of ADR-071 (``authorize`` and ``Way``, in which the caller handed in the originals) was
removed with K1; a test holds that it does not come back.

Ways in (importing, local processing, local indexes) are not decided here; they stay inside the
workspace, and the level travels with it (its manifest).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import sys
import threading
import time
from urllib.parse import urlsplit

from open_intelligence.core.foundation import Operation
from open_intelligence.data import addresses, blocks
from open_intelligence.data.original_store import LOCAL_FILE, StoreError
from open_intelligence.data.scope import PROTECTION_LEVELS, new_folders, read_local_runtimes


# The refusal for a subject resting on a blocked original names no identifier of it (decision 6, #207 Paket 8).
BLOCKED_SOURCE = "an original it rests on is blocked here"


def refused(message: str) -> StoreError:
    return StoreError("protection", message)


# =====================================================================================================
# ADR-079: the decision
# =====================================================================================================

@dataclass(frozen=True)
class WayOut:
    """One way content can leave a workspace, or a place that looks like one (audit II, appendix D)."""
    number: int
    name: str
    modules: tuple[str, ...]          # where it starts (paths relative to the package)
    state: str                        # DECIDED | EARLIER | OWN_CHECK | OPEN | EXEMPT
    note: str = ""


DECIDED = "decided here (decide_output / decide_model_request)"
EARLIER = "decided through the earlier interface (authorize), to be moved in K1"   # no way is left here
OWN_CHECK = "inside the store, with a fail-closed check of its own"
OPEN = "not decided yet: to be connected in K1"
EXEMPT = "not decided, for the reason noted"

# The list of ways in one place. A module that writes outside the store, starts a process, opens a network
# connection or answers an HTTP request belongs to an entry here or to the list of places that stay inside
# (tests/test_ways_out.py); a new one fails that test until it is entered.
WAYS = (
    WayOut(1, "article export", ("knowledge/export.py", "knowledge/flowexport.py", "knowledge/bookexport.py"), DECIDED,
           "a flowing text goes out as a package for the public site, and the released chapters of a book with their notes, "
           "through the same staging and decision"),
    WayOut(2, "collection export", ("knowledge/collections.py",), DECIDED),
    WayOut(3, "case package", ("cases/package.py",), DECIDED),
    WayOut(4, "compare pages (the operator's local view)", ("comparison/pages.py",), DECIDED,
           "an internal working output: full stored texts, level and blocks, marked as not for passing on; "
           "what is handed on is a package (way 3)"),
    WayOut(5, "copy of an original", ("acquisition/originals_cli.py",), DECIDED,
           "named to the decision as a full text; two operations: a personal working copy (internal working "
           "output) and, with --for-third-parties, a copy to hand on (rule for full texts)"),
    WayOut(6, "FtM export", ("graph/cli.py",), DECIDED),
    WayOut(7, "coverage page", ("cases/coverage.py",), DECIDED),
    WayOut(8, "order file", ("cases/package.py",), DECIDED),
    WayOut(9, "preview and working copy (command line)", ("knowledge/export.py", "knowledge/articles.py"), DECIDED),
    WayOut(10, "preview and working copy (Redaktion, download)", ("redaktion/writing.py",), DECIDED,
           "the bytes of the response are decided in knowledge/export.py and knowledge/articles.py (output.respond)"),
    WayOut(11, "share", (), OWN_CHECK, "knowledge/store.py:share, knowledge/shared.py; nothing leaves the store"),
    WayOut(12, "research release", (), OWN_CHECK, "knowledge/research.py, data/releases.py; nothing leaves the store"),
    WayOut(13, "model request, endpoint not listed", ("ai/model.py",), DECIDED,
           "decided before every request by the guard of the adapter (ModelGuard.post)"),
    WayOut(14, "model request, endpoint listed", ("ai/model.py",), DECIDED,
           "as 13: a listed endpoint is administratively trusted, never local, and is checked like any other"),
    WayOut(15, "saving model proposals", (), DECIDED,
           "no output itself: KnowledgeStore.propose takes a run that names originals only with the proof of the "
           "run (record_run); C2.4 is its first caller"),
    WayOut(16, "report export (removed)", (), EXEMPT,
           "the report command was removed from the repository on 2026-12-11; the stored reports of existing "
           "stores stay covered by the deletion (reports/store.py)"),
    WayOut(17, "connector requests", ("acquisition/http.py", "tls.py"), EXEMPT,
           "search terms and identifiers to public sources; planned with R1 (ADR-075)"),
    # The numbers of the ways are quoted in ADR-079 and the audits, so a way that no longer exists keeps its
    # number: its code was removed with the frozen components (tag archive/eingefroren-vollstaendig-2026-12-11).
    WayOut(18, "git push of ratings (removed)", (), EXEMPT,
           "the gold review and its Git exchange were removed from the repository on 2026-12-11"),
    WayOut(19, "evaluation result file (removed)", (), EXEMPT,
           "the evaluation package was removed from the repository on 2026-12-11"),
)


class Output(str, Enum):
    """The two kinds of output a workspace knows."""
    THIRD_PARTY = "output to third parties"          # leaves the operator's hands: rules for passing on apply
    INTERNAL = "internal working output"             # a working copy for the operator: level and blocks apply


class Endpoint(str, Enum):
    """Where a model runs, as the decision derives it (never as a caller states it). A class says where a
    request is addressed and what the operator registered. It is no proof of how the request is processed."""
    LOCAL = "local"                                  # addressed to this machine and registered for the workspace
    TRUSTED = "administratively trusted"             # remote, declared by the operator as own infrastructure
    EXTERNAL = "external"                            # everything else


@dataclass(frozen=True)
class Level:
    rank: int                                        # higher is stricter
    outputs: frozenset
    endpoints: frozenset
    synchronized_targets: bool                       # may an output go into a folder a sync service uploads
    unverified_local_process: bool                   # may a local model be asked when the process at its port
    #                                                  could not be checked (never when the check failed)


# One table for every question about a level (B-08). A level that is not here allows nothing.
LEVELS = {
    "standard": Level(0, frozenset(Output), frozenset(Endpoint), True, True),
    "keine_externe_ki": Level(1, frozenset(Output), frozenset({Endpoint.LOCAL}), False, False),
}


def allows(level: str | None, what) -> bool:
    """Whether ``level`` allows an ``Output`` or an ``Endpoint`` class. Unknown level: no."""
    entry = LEVELS.get(level) if isinstance(level, str) else None
    return entry is not None and (what in entry.outputs or what in entry.endpoints)


def strictest(levels) -> str | None:
    """The strictest of ``levels``; None if there is none or one of them is not a known level."""
    levels = list(levels)
    if not levels or any(not isinstance(name, str) or name not in LEVELS for name in levels):
        return None
    return max(levels, key=lambda name: LEVELS[name].rank)


def stricter(level: str, than: str) -> bool:
    """Whether ``level`` is stricter than ``than``; an unknown level counts as stricter than any known one."""
    if level not in LEVELS:
        return True
    return than in LEVELS and LEVELS[level].rank > LEVELS[than].rank


@dataclass(frozen=True)
class Facts:
    """What a subject is, for protection, at the moment it is asked. Made by resolvers only."""
    scope: str                                # the partition the subject belongs to
    reference: str                            # stable identifier of the subject (uid and number, SHA-256 list)
    originals: tuple[str, ...]                # SHA-256 of every original whose content or wording is used
    complete: bool                            # the resolver could establish every source and every basis
    full_text: tuple[str, ...] = ()           # those of ``originals`` that go out in full
    full_text_permitted: tuple = ()           # (SHA-256, permission): a permission the operator recorded for
    #                                           passing one of ``full_text`` on in full; never lifts a ban
    levels: tuple = ()                        # recorded levels of everything inherited (shares, bases, parts)
    obstacles: tuple[str, ...] = ()           # what the owning module finds in the way (approval, share, basis)
    version_sha256: str | None = None         # SHA-256 of the checked version, where the subject has one
    working: bool = False                     # resolved for an internal working output only: sources that could
    #                                           not be established are not listed, so nothing of it is passed on
    model_only: bool = False                  # resolved for a request to a model only (ADR-082: the draft of a
    #                                           flowing text): it goes into no output, of whichever kind


# kind -> (module, class): the only classes the decision accepts as subjects. A class is entered here in the
# step that writes its resolver.
RESOLVERS = {
    "originals": ("open_intelligence.data.protection", "OriginalsSubject"),
    "article_version": ("open_intelligence.knowledge.subjects", "ArticleVersionSubject"),
    "collection_version": ("open_intelligence.knowledge.subjects", "CollectionVersionSubject"),
    "claims": ("open_intelligence.knowledge.subjects", "ClaimsSubject"),
    "book": ("open_intelligence.knowledge.subjects", "BookSubject"),
    "case": ("open_intelligence.cases.subjects", "CaseSubject"),
}
_RESOLVER = object()   # handed to subject classes by their module; a subject built without it is refused there


def resolver_token(module: str):
    """The token a resolver's module needs to build subjects: only for modules entered in ``RESOLVERS``."""
    if module not in {name for name, _ in RESOLVERS.values()}:
        raise refused(f"{module} is no resolver of protection subjects")
    return _RESOLVER


class OriginalsSubject:
    """Stored originals as such: a copy of one, pages made from their text, entities read from them."""
    kind = "originals"

    def __init__(self, token, sha256: tuple[str, ...], full_text: tuple[str, ...]):
        if token is not _RESOLVER:
            raise refused("a subject is made by its resolver (originals_subject)")
        self._sha256, self._full_text = tuple(sha256), tuple(full_text)
        self.reference = digest_of(sorted(self._sha256))

    def facts(self, ctx, authority) -> Facts:
        return Facts(ctx.scope, self.reference, self._sha256, bool(self._sha256), full_text=self._full_text)


def originals_subject(sha256, *, full_text=()) -> OriginalsSubject:
    """The subject for output made of stored originals; ``full_text``: those that go out in full."""
    sha256, full_text = tuple(dict.fromkeys(sha256)), tuple(dict.fromkeys(full_text))
    if any(not _is_sha256(value) for value in sha256) or not set(full_text) <= set(sha256):
        raise refused("originals are named by their SHA-256; what goes out in full is one of them")
    return OriginalsSubject(_RESOLVER, sha256, full_text)


@dataclass(frozen=True)
class ModelEndpoint:
    """Where one request goes, as the guard of the adapter established it before asking."""
    base_url: str
    addresses: tuple[str, ...] = ()           # the addresses the host resolved to; the guard connects to these only
    unix_socket: str | None = None


@dataclass(frozen=True)
class Permit:
    """The decision for one operation. Valid once, only as the object this module issued (``redeem``)."""
    uid: str
    scope: str
    authority: object
    way: str
    purpose: str
    operation: str                            # the one operation it was issued for (set by the enforcement)
    subject_kind: str
    subject_reference: str
    version_sha256: str | None
    originals: tuple[str, ...]
    level: str                                # the level that applied (strictest of workspace and inherited)
    content_sha256: str                       # what leaves: digest of the file list, or of the request body
    files: tuple = ()                         # (relative path, SHA-256, bytes) of every file
    target: str | None = None                 # resolved target directory or file
    endpoint: ModelEndpoint | None = None
    endpoint_class: str | None = None
    endpoint_checks: tuple = ()               # what was and was not checked about a local endpoint
    local_verification: str | None = None     # for a local endpoint: "verified" or "not verified: …"
    issued: float = 0.0
    full_text: tuple = ()                     # those of the originals that go out in full
    full_text_permitted: tuple = ()           # (SHA-256, permission the operator recorded) among them

    def record(self) -> dict:
        """What is kept as evidence of the decision (no authority, no content)."""
        return {"permit": self.uid, "way": self.way, "purpose": self.purpose, "scope": self.scope,
                "level": self.level, "subject": {"kind": self.subject_kind, "reference": self.subject_reference,
                                                 "version_sha256": self.version_sha256},
                "originals": list(self.originals), "full_text": list(self.full_text),
                "full_text_permissions": [{"sha256": sha, "permission": text, "basis": "recorded by the operator"}
                                          for sha, text in self.full_text_permitted],
                "content_sha256": self.content_sha256,
                "files": len(self.files), "target": self.target,
                **({"endpoint": {"base_url": self.endpoint.base_url, "class": self.endpoint_class,
                                 "checks": list(self.endpoint_checks),
                                 "local_verification": self.local_verification}} if self.endpoint else {})}


PERMIT_SECONDS = 900        # an unused permit is dropped after this; no permit is kept beyond its operation
RUN_SECONDS = 6 * 3600      # how long a used permit is remembered for the proof of the run it belongs to
_ISSUED: dict[str, Permit] = {}
_REDEEMED: dict[str, tuple] = {}   # uid -> (permit, when): used permits, until their run is recorded
_REGISTER = threading.Lock()


def digest_of(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def content_digest(files) -> str:
    """The digest that binds a permit to a set of files: paths, SHA-256 and sizes, in path order."""
    return digest_of(sorted([str(path), str(sha), int(size)] for path, sha, size in files))


def _is_sha256(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _issue(permit: Permit) -> Permit:
    now = time.monotonic()
    with _REGISTER:
        for uid in [uid for uid, old in _ISSUED.items() if now - old.issued > PERMIT_SECONDS]:
            del _ISSUED[uid]
        _ISSUED[permit.uid] = permit
    return permit


def withdraw(permit) -> None:
    """Drop a permit that will not be used (a refused or abandoned operation)."""
    with _REGISTER:
        if isinstance(permit, Permit) and _ISSUED.get(permit.uid) is permit:
            del _ISSUED[permit.uid]


def outstanding() -> int:
    """How many issued permits are neither used nor withdrawn (for tests and diagnostics)."""
    with _REGISTER:
        return len(_ISSUED)


def redeem(permit, *, ctx, authority, way, operation: str, content_sha256: str, target: str | None = None,
           endpoint: ModelEndpoint | None = None) -> Permit:
    """Use a permit, once: it must be the very object this module issued in this process and not used or
    withdrawn since, and it must name this workspace, way, operation, content, target and endpoint, and have
    been issued for this very authority object: an authority that merely equals it (same actor, purpose and
    operations, made anew) is another one. Whatever the outcome, the permit is gone from the register
    afterwards."""
    with _REGISTER:   # one holder at a time: of two uses of the same permit at most one finds it
        found = _ISSUED.pop(getattr(permit, "uid", None), None) if isinstance(permit, Permit) else None
        if found is permit:
            now = time.monotonic()
            for uid in [uid for uid, (_, used) in _REDEEMED.items() if now - used > RUN_SECONDS]:
                del _REDEEMED[uid]
            _REDEEMED[permit.uid] = (permit, now)   # known as used, for the proof of its run (``record_run``)
    if found is None or found is not permit:
        raise refused("no valid permit for this operation (not issued by the protection decision here, or "
                      "already used)")
    def spent(message: str):
        with _REGISTER:
            _REDEEMED.pop(permit.uid, None)          # a permit that was not valid for this use proves nothing
        return refused(message)
    if time.monotonic() - permit.issued > PERMIT_SECONDS:
        raise spent("the permit is too old; decide again")
    way = getattr(way, "value", way)
    if authority is not permit.authority:   # the very authority the decision was made for, not one that equals it
        raise spent("the permit was issued for another authority")
    for name, mine, theirs in (("workspace", ctx.scope, permit.scope),
                               ("way", way, permit.way), ("operation", operation, permit.operation),
                               ("content", content_sha256, permit.content_sha256),
                               ("target", target, permit.target), ("endpoint", endpoint, permit.endpoint)):
        if mine != theirs:
            raise spent(f"the permit was issued for another {name}")
    return permit


def _subject_facts(ctx, authority, subject) -> Facts:
    """Ask a subject for its facts now. Only a subject of a class entered in ``RESOLVERS`` is asked; anything
    it cannot establish refuses."""
    kind = getattr(subject, "kind", None)
    module, name = RESOLVERS.get(kind, (None, None)) if isinstance(kind, str) else (None, None)
    cls = getattr(sys.modules.get(module), name, None) if module else None
    if cls is None or type(subject) is not cls:
        raise refused("this is no subject made by a resolver of the module that owns it")
    try:
        facts = subject.facts(ctx, authority)
    except StoreError:
        raise
    except Exception as error:  # noqa: BLE001 - a resolver that fails has established nothing
        raise refused(f"the sources of this {kind} could not be established ({type(error).__name__})") from None
    if type(facts) is not Facts:
        raise refused("a resolver answers with Facts")
    sound = (facts.scope == ctx.scope and isinstance(facts.reference, str) and facts.reference
             and facts.reference == getattr(subject, "reference", None)
             and all(isinstance(group, tuple) for group in (facts.originals, facts.full_text, facts.levels,
                                                             facts.obstacles))
             and all(_is_sha256(sha) for sha in facts.originals) and set(facts.full_text) <= set(facts.originals)
             and isinstance(facts.full_text_permitted, tuple) and all(
                 isinstance(item, tuple) and len(item) == 2 and item[0] in facts.full_text
                 and isinstance(item[1], str) and item[1].strip() and len(item[1]) <= 500
                 and not any(ord(c) < 32 for c in item[1]) for item in facts.full_text_permitted)
             and len({item[0] for item in facts.full_text_permitted}) == len(facts.full_text_permitted)
             and all(isinstance(text, str) for text in facts.obstacles)
             and (facts.version_sha256 is None or _is_sha256(facts.version_sha256)))
    if not sound:
        raise refused("the facts of this subject are incomplete or belong to another workspace")
    # P1 (ADR-082): only an article version is resolved for a model alone, and never as a working subject too.
    if type(facts.model_only) is not bool or (facts.model_only and (facts.working or kind != "article_version")):
        raise refused(f"the facts of this {kind} are not those of a draft resolved for a model")
    if facts.complete is not True or type(facts.working) is not bool:
        raise refused(f"the sources of this {kind} are not completely known, so nothing of it may leave")
    if facts.obstacles:
        raise refused("; ".join(facts.obstacles))
    return facts


def _workspace_level(ctx, facts: Facts, what) -> str:
    """The level that applies: the strictest of the workspace's own and every inherited one; refused if any is
    missing or unknown, or if it does not allow ``what``."""
    own = getattr(ctx, "protection", None)
    name = what.value if isinstance(what, (Output, Endpoint)) else str(what)[:60]
    if own not in LEVELS:
        raise refused(f"{ctx.label}: the protection level is not set or unknown, so no {name} is "
                      "allowed; set it with 'workspace protect' (only an explicit level lets content out)")
    if not isinstance(what, (Output, Endpoint)):
        # The decision knows two kinds of output and three classes of model endpoints. Anything else (an
        # upload, a publication, sending content over the network) is not set up: no level permits it.
        raise refused(f"{name} is not set up and needs a permission of its own; the protection level "
                      f"{own} is no such permission")
    level = strictest([own, *facts.levels])
    if level is None:
        raise refused(f"{ctx.label}: something this rests on has no known protection level, so no "
                      f"{what.value} is allowed")
    if not allows(level, what):
        raise refused(f"{ctx.label} excludes {_NAMES.get(what, what.value)} (protection level {level}), whatever "
                      "its sources permit")
    return level


_NAMES = {Endpoint.EXTERNAL: "external model processing",
          Endpoint.TRUSTED: "model processing at an administratively trusted (remote) endpoint"}


def internal_upload(retrieval) -> bool:
    """Whether a stored retrieval is a file the operator uploaded without stating a public address
    (``acquisition.imports``): passing anything of it on to others is not settled, whatever else permits it. The one
    rule for every way out (``_sources``, ``Exporter``) and for every place that says so beforehand (the
    Redaktion's „Weitergabe“, the notice before an approval)."""
    return retrieval.provider == LOCAL_FILE and not (retrieval.metadata or {}).get("public_url")


def internal_copy(ctx, sha256: str, *, authority):
    """The first stored copy of these bytes, in a partition ``ctx`` reads, that is an internal upload
    (``internal_upload``), or None. Every copy counts, as for the ways out: the same bytes uploaded again with an
    address stay unsettled while the internal copy is stored. Raises what reading the stores raises."""
    for holder in ctx.readable():
        if holder.exists():
            for retrieval in holder.list(authority=authority, sha256=sha256):
                if internal_upload(retrieval):
                    return retrieval
    return None


def internal_uploads(ctx, *, authority) -> set[str]:
    """SHA-256 of every original with a stored copy, in a partition ``ctx`` reads, that is an internal upload
    (``internal_upload``): what ``internal_copy`` says of each, for a list of many originals at once. One question
    per partition, for the uploads alone (by provider, on the index ``retrievals_record``), so it grows with the
    uploads and not with the holdings. Raises what reading the stores raises."""
    found = set()
    for holder in ctx.readable():
        if holder.exists():
            found.update(r.sha256 for r in holder.list(authority=authority, provider=LOCAL_FILE)
                         if internal_upload(r))
    return found


# The kinds of subject whose output to third parties takes whole documents (``_sources``, ``whole``): a case
# package and output made of stored originals (a copy, pages of their text). An article or a collection passes on
# excerpts, which are checked by their place (``KnowledgeStore.hidden_place``).
WHOLE_DOCUMENTS = ("case", "originals")


def _sources(ctx, authority, facts: Facts, operations, *, passing_on: bool, whole: bool = False,
             claude: bool = False) -> None:
    """Every original of the subject, read here and now: not blocked, stored, and **every** stored copy in
    every partition this workspace reads permits ``operations`` under its stored and current rules, which
    must be configured. For a model outside this machine, no copy may come from an address with a stored
    reservation (``addresses.reserved``, ADR-084; ``claude``: it goes to Claude, which a site may expressly allow). ``passing_on``: also the rules for handing content to others (no internal upload
    without a public origin; what goes out in full may be passed on in full). ``whole``: the way takes whole
    documents (a case package, a copy, pages of originals, a request to a model outside this machine), so a
    document with a claim or quote blocked for a reason that forbids passing it on does not go
    (``blocks.passing_on_barred``; #207, Paket 2d)."""
    try:
        # asked by key, also for a subject without originals: the block data must be readable (#198, 4.3)
        blocked = ctx.blocked_among(facts.originals)
        barred = blocks.passing_on_barred(ctx, facts.originals) if whole else {}
    except (StoreError, OSError, sqlite3.Error):
        raise refused("the blocks of this workspace cannot be read now, so nothing may leave") from None
    for sha in facts.originals:
        if sha in blocked:
            # no identifier of a blocked original in the message (decision 6, #207 Paket 8): the operator finds it
            # by the subject (its members, claims or parts), where it is marked as blocked
            raise refused(BLOCKED_SOURCE)
        if sha in barred:
            # named by what rests on it, never by an identifier of the original (decision 6, #207 Paket 8)
            raise refused(f"{blocks.barring_subject(ctx, sha)} is blocked ({barred[sha]}), so the document it rests "
                          "on as a whole may not be passed on")
        copies = []
        try:
            for holder in ctx.readable():
                if holder.exists():
                    copies += [(holder, retrieval) for retrieval in holder.list(authority=authority, sha256=sha)]
            if not copies:
                raise refused(f"original {sha[:12]} is no longer stored here")
            for holder, retrieval in copies:
                for operation in operations:
                    holder.check(retrieval, operation, authority=authority, configured=True)
                if Operation.EXTERNAL_PROCESS in operations and addresses.reserved(ctx, retrieval, authority=authority,
                                                                                         claude=claude):
                    raise refused(f"original {sha[:12]} comes from an internet address with a machine-readable "
                                  "reservation against AI or text and data mining (ADR-084)")
                if passing_on and internal_upload(retrieval):
                    raise refused(f"original {sha[:12]} is an internal upload without a public origin; passing "
                                  "it on is not settled")
            if passing_on and sha in facts.full_text:
                # The whole text goes to others. A ban of the source or of any stored copy always refuses; no
                # permission lifts it. A source that is not official needs a permission the operator recorded
                # for exactly this original; it is named in the permit, as the operator's statement.
                disclosure = ctx.disclosure(sha, authority=authority)
                permission = dict(facts.full_text_permitted).get(sha)
                if disclosure.barred:
                    raise refused(f"original {sha[:12]} may not be passed on in full: {disclosure.reason}"
                                  + (" (a recorded permission does not lift this ban)" if permission else ""))
                if not disclosure.full and not permission:
                    raise refused(f"original {sha[:12]} may not be passed on in full: {disclosure.reason}; it "
                                  "needs a recorded permission")
        except StoreError as error:
            if error.code == "protection":
                raise
            raise refused(f"original {sha[:12]} may not be used for this: {error.detail or error.code}") from None
        except (OSError, sqlite3.Error):
            raise refused(f"original {sha[:12]} cannot be read now, so nothing of it may leave") from None


def standing(ctx, authority, sha256: str, *, full_text: bool = False, permission: str = "") -> str | None:
    """What the decision would refuse now for one original that already went out to third parties as a whole
    document (a case package; ``full_text``: in full, under the operator's recorded ``permission``), or None: the
    rules of ``_sources`` with ``passing_on`` and ``whole``, the one rule, asked again and only read (Paket 10, owner
    decision 5 of 19.12.2026). Issues no permit, records nothing. The refusal names the original as "the document"
    (the caller names it by its key); ask it only for an original that may be shown here now
    (``ScopeContext.show_states``), so a hidden one is named by its key and state alone."""
    facts = Facts(ctx.scope, "-", (sha256,), True, full_text=(sha256,) if full_text else (),
                  full_text_permitted=((sha256, permission),) if full_text and permission else ())
    try:
        _sources(ctx, authority, facts, (Operation.READ, Operation.REFERENCE), passing_on=True, whole=True)
    except StoreError as error:
        return (error.detail or error.code).replace(f"original {sha256[:12]}", "the document")
    return None


def require_level(ctx, what) -> str:
    """The workspace's own level, if it is known and allows ``what`` (an ``Output`` or an ``Endpoint``); a
    refusal otherwise. For a check before costly work begins: it sees the workspace's own level only, never
    what a subject inherits, and it permits nothing. Every output is decided by ``decide_output``."""
    return _workspace_level(ctx, Facts(ctx.scope, "-", (), True), what)


SYNCHRONIZED = (   # folders a service uploads, by the path a target resolves to (heuristic; ADR-079, section 7)
    ("Library", "Mobile Documents"),        # iCloud Drive (also behind ~/Desktop and ~/Documents when enabled)
    ("Library", "CloudStorage"),            # macOS File Provider: Dropbox, OneDrive, Google Drive, Box
    ("Dropbox",), ("OneDrive",), ("Google Drive",), ("GoogleDrive",), ("iCloud Drive",), ("Nextcloud",),
    ("ownCloud",), ("pCloudDrive",), ("Box",), ("MEGA",), ("Sync",),
)


def synchronized_folder(path) -> str | None:
    """The name of the synchronization folder the resolved ``path`` lies in, if it matches a known pattern.
    A heuristic by path names: it does not replace the operator's choice of the target."""
    parts = Path(os.path.realpath(path)).parts
    for pattern in SYNCHRONIZED:
        for at in range(len(parts) - len(pattern) + 1):
            window = parts[at:at + len(pattern)]
            if all(part == wanted or (len(pattern) == 1 and part.startswith(wanted + " "))   # "OneDrive - Firma"
                   or (len(pattern) == 1 and part.startswith(wanted + "-")) for part, wanted in zip(window, pattern, strict=True)):
                return "/".join(pattern)
    return None


def decide_output(ctx, authority, subject, way: Output, purpose: str, *, files, target: str | None,
                  operation: str) -> Permit:
    """Decide whether ``subject`` may leave ``ctx`` as ``files`` (relative path, SHA-256, bytes) into
    ``target`` (None: a response to the operator's browser), or raise ``StoreError("protection", …)``.

    The permit names exactly these files, this target and this operation; the enforcement (``data/output``)
    compares them with what it is about to move and redeems the permit once."""
    if not isinstance(way, Output):
        raise refused("an output is an output to third parties or an internal working output")
    if not isinstance(purpose, str) or not purpose.strip() or not isinstance(operation, str) or not operation:
        raise refused("an output names its purpose and the operation it is decided for")
    files = tuple((str(path), str(sha), int(size)) for path, sha, size in files)
    if not files or any(not _is_sha256(sha) or size < 0 for _, sha, size in files):
        raise refused("an output is decided for the files that leave, named with their SHA-256")
    passing_on = way is Output.THIRD_PARTY
    authority.require(Operation.REFERENCE if passing_on else Operation.READ)
    facts = _subject_facts(ctx, authority, subject)
    if facts.model_only:
        # P2 (ADR-082): a draft resolved for a model is no output, internal or to third parties.
        raise refused("this was resolved for a request to a model; nothing of it leaves as an output")
    if facts.working and passing_on:
        raise refused("this was resolved for an internal working output; nothing of it is passed on to third "
                      "parties")
    level = _workspace_level(ctx, facts, way)
    if target is not None and not LEVELS[level].synchronized_targets:
        service = synchronized_folder(target)
        if service:
            raise refused(f"{ctx.label} (protection level {level}) lets nothing out into a synchronized folder "
                          f"({service})")
    _sources(ctx, authority, facts, (Operation.READ, Operation.REFERENCE) if passing_on else (Operation.READ,),
             passing_on=passing_on, whole=passing_on and getattr(subject, "kind", None) in WHOLE_DOCUMENTS)
    return _issue(Permit(secrets.token_hex(16), ctx.scope, authority, way.value, purpose.strip(), operation,
                         subject.kind, facts.reference, facts.version_sha256, facts.originals, level,
                         content_digest(files), files, target, issued=time.monotonic(), full_text=facts.full_text,
                         full_text_permitted=facts.full_text_permitted if passing_on else ()))


TRUSTED_ENDPOINTS = "OI_TRUSTED_MODEL_ENDPOINTS"
# What the guard of the model adapter establishes about a local endpoint before every request (step 3 of K1
# builds the guard; the decision demands the results already).
PROCESS_CHECK, MODEL_CHECK = "process at the port", "model identity"
LOCAL_CHECKS = ("connected address", PROCESS_CHECK, MODEL_CHECK)
MANDATORY_LOCAL_CHECKS = ("connected address",)   # where the socket is connected can always be established


def _origin(url: str) -> tuple[str, str, int, str]:
    parts = urlsplit(url if isinstance(url, str) else "")
    try:
        port = parts.port
    except ValueError:
        port = None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password \
            or parts.query or parts.fragment:
        raise refused("a model endpoint is an http(s) URL without credentials, query or fragment")
    path = "/" + "/".join(segment for segment in parts.path.split("/") if segment)
    return parts.scheme, parts.hostname.lower().rstrip("."), port or (443 if parts.scheme == "https" else 80), path


def _same_endpoint(url: str, listed: str) -> bool:
    """The exact scheme, host and port, with a path prefix of whole segments."""
    scheme, host, port, path = _origin(url)
    try:
        l_scheme, l_host, l_port, l_path = _origin(listed)
    except StoreError:
        return False
    return (scheme, host, port) == (l_scheme, l_host, l_port) and (
        l_path == "/" or path == l_path or path.startswith(l_path + "/"))


def _loopback(address: str) -> bool:
    try:
        return ipaddress.ip_address(address.strip("[]")).is_loopback
    except ValueError:
        return False


def endpoint_class(ctx, endpoint: ModelEndpoint, *, env=None) -> tuple[Endpoint, dict | None]:
    """The class of ``endpoint`` for ``ctx`` and, for a local one, its registration.

    **Local** needs all of: the connection goes to a Unix socket or to a literal loopback address (a name
    that resolves to one is not enough, and every resolved address must be loopback), and the endpoint is
    registered as a local runtime in the workspace's manifest. This shows where the connection ends. It does
    not show that the runtime processes locally: a tunnel, a proxy or the runtime itself can pass requests
    on (ADR-079, section 5).
    **Administratively trusted**: listed in ``OI_TRUSTED_MODEL_ENDPOINTS``. Such an entry never makes an
    endpoint local.
    **External**: everything else, also an unregistered loopback endpoint."""
    if not isinstance(endpoint, ModelEndpoint):
        raise refused("a model request names the endpoint the adapter established")
    scheme, host, port, path = _origin(endpoint.base_url)
    literal_loopback = _loopback(host) and all(_loopback(address) for address in endpoint.addresses)
    if endpoint.unix_socket or literal_loopback:
        for entry in read_local_runtimes(ctx.directory) if ctx.is_private else ():
            if (endpoint.unix_socket and entry.get("unix_socket") == endpoint.unix_socket) or (
                    not endpoint.unix_socket and isinstance(entry.get("base_url"), str)
                    and _same_endpoint(endpoint.base_url, entry["base_url"])):
                return Endpoint.LOCAL, entry
    listed = (os.environ if env is None else env).get(TRUSTED_ENDPOINTS) or ""
    if any(_same_endpoint(endpoint.base_url, entry.strip()) for entry in listed.split(",") if entry.strip()):
        return Endpoint.TRUSTED, None
    return Endpoint.EXTERNAL, None


def _model_request(ctx, authority, subject, endpoint, env) -> tuple:
    """What every model request is checked for before anything else: the subject's facts, the class of the
    endpoint and the level. (facts, class, registration of a local endpoint, level)."""
    authority.require(Operation.READ)
    facts = _subject_facts(ctx, authority, subject)
    if facts.working:
        raise refused("this was resolved for an internal working output; nothing of it is sent to a model")
    kind, registration = endpoint_class(ctx, endpoint, env=env)
    return facts, kind, registration, _workspace_level(ctx, facts, kind)


def _to_claude(endpoint: ModelEndpoint) -> bool:
    """Whether a request goes to Anthropic itself, not to another service that may offer the same model."""
    parts = urlsplit(endpoint.base_url)
    return parts.scheme == "https" and parts.hostname == "api.anthropic.com" and endpoint.unix_socket is None


def _model_sources(ctx, authority, facts: Facts, kind: Endpoint, endpoint: ModelEndpoint) -> None:
    """The originals of the request for an endpoint of this class: local needs READ and PROCESS; external the
    operator's consent for the run and EXTERNAL_PROCESS of every stored copy; administratively trusted no
    consent per run, but the same permission of every original (E2)."""
    if kind is Endpoint.LOCAL:
        _sources(ctx, authority, facts, (Operation.READ, Operation.PROCESS), passing_on=False)
        return
    if kind is Endpoint.EXTERNAL:
        authority.require(Operation.EXTERNAL_PROCESS)       # the operator's consent for this run
        holder_authority = authority
    else:
        holder_authority = replace(authority, operations=authority.operations | {Operation.EXTERNAL_PROCESS})
    _sources(ctx, holder_authority, facts, (Operation.READ, Operation.EXTERNAL_PROCESS), passing_on=False,
             whole=True, claude=_to_claude(endpoint))


def examine_model_request(ctx, authority, subject, endpoint: ModelEndpoint, *, env=None) -> str:
    """Whether a request with the content of ``subject`` could be sent to ``endpoint`` now, as far as that
    can be said before a connection exists: the class of the endpoint, the level, the operator's consent and
    every stored copy of every original. Returns the class; raises the refusal otherwise.

    **It permits nothing.** No permit is issued, and for a local endpoint the checks of the guard (connected
    address, process at the port, model identity) are still to come. For a refusal before costly work begins,
    and for telling the operator in advance; every request is decided by ``decide_model_request``."""
    facts, kind, _, _ = _model_request(ctx, authority, subject, endpoint, env)
    _model_sources(ctx, authority, facts, kind, endpoint)
    return kind.value


def decide_model_request(ctx, authority, subject, endpoint: ModelEndpoint, request_sha256: str, *,
                         operation: str, purpose: str = "model processing", checks=(), env=None,
                         checked_against: dict | None = None) -> Permit:
    """Decide one request to a model: whether the content of ``subject`` may be sent to ``endpoint`` as the
    request body with ``request_sha256``, or raise ``StoreError("protection", …)``. Asked before every single
    request, also a repeated one.

    By class of the endpoint (derived here): **external** needs the operator's consent for this run
    (EXTERNAL_PROCESS in the authority) and EXTERNAL_PROCESS of every stored copy of every original;
    **administratively trusted** needs no consent for the run but the same permission of every original;
    **local** needs READ and PROCESS. The level decides first: ``keine_externe_ki`` allows local only.

    **The class "local" is no technical proof.** It says that the endpoint is registered for the workspace and
    that the connection is addressed to this machine. Whether the registered runtime answers there, and with
    the registered model, is established by the guard of the adapter and handed in as ``checks``; the
    decision demands a result for every name in ``LOCAL_CHECKS`` and never fills one in itself:

    - a check that is missing refuses (an adapter that does not check cannot ask a local model);
    - a check that failed refuses;
    - ``MANDATORY_LOCAL_CHECKS`` must have passed (they can always be made);
    - the **process at the port** may be "not checked" (with the reason) only where the level allows it
      (``Level.unverified_local_process``): ``standard`` does, ``keine_externe_ki`` does not and refuses;
    - the **model identity** is a question of its own: a contradiction with the registration ("failed") always
      refuses; a checksum that the runtime does not report, or that is not registered, is "not checked";
    - whenever a check was not made, the permit says "not verified" and names it. Nothing that was not checked
      is ever recorded as passed.

    Even "verified" says only that the registered process answers at a local address with the registered
    model. It does not say that this process sends nothing on: network isolation is not established here
    (ADR-079: operational safeguards; a technically enforced level is outside K1).

    Each check is (name, "passed" | "failed" | "not checked", detail)."""
    if not _is_sha256(request_sha256) or not isinstance(operation, str) or not operation:
        raise refused("a model request is decided for its body (SHA-256) and its operation")
    if not _is_hex(operation, 32):
        # P3-R2 of check point 3: the operation of a model request stands in the core of the run's proof; it is
        # the random id the guard makes (``uuid.uuid4().hex``), never a text a caller chose
        raise refused("the operation of a model request is a random id of 32 hexadecimal characters (as the guard "
                      "of the model adapter makes it)")
    facts, kind, registration, level = _model_request(ctx, authority, subject, endpoint, env)
    if kind is Endpoint.LOCAL and checked_against is not None and checked_against != registration:
        # ``checked_against``: the registration the guard compared the runtime with. The manifest is read again
        # here; if it says something else now, the checks were made against another registration.
        raise refused("the registration of this local model runtime changed while the endpoint was checked; "
                      "nothing was sent")
    try:
        checks = tuple((str(name), str(result), str(detail)) for name, result, detail in checks)
    except (TypeError, ValueError):
        raise refused("a check of a local endpoint is (name, result, detail)") from None
    if any(result not in ("passed", "failed", "not checked") for _, result, _ in checks):
        raise refused("a check of a local endpoint is passed, failed or not checked")
    verification = None
    if kind is Endpoint.LOCAL:
        names = [name for name, _, _ in checks]
        missing = [name for name in LOCAL_CHECKS if names.count(name) != 1]
        if missing or len(names) != len(LOCAL_CHECKS):
            raise refused("a local model endpoint is asked only after these checks, each made once: "
                          + ", ".join(LOCAL_CHECKS) + (f" (missing or repeated: {', '.join(missing)})" if missing else ""))
        failed = [f"{name}: {detail}" for name, result, detail in checks if result == "failed"]
        if failed:
            raise refused("the registered local model runtime is not what answers there: " + "; ".join(failed))
        open_checks = [name for name, result, _ in checks if result != "passed"]
        if any(name in MANDATORY_LOCAL_CHECKS for name in open_checks):
            raise refused("a local model endpoint is not asked before these checks have passed: "
                          + ", ".join(MANDATORY_LOCAL_CHECKS))
        if any(result == "not checked" and not detail.strip() for _, result, detail in checks):
            raise refused("a check that was not made names the reason")
        if PROCESS_CHECK in open_checks and not LEVELS[level].unverified_local_process:
            raise refused(f"{ctx.label} (protection level {level}) asks a local model only when the process at "
                          f"its port was checked and is the registered runtime; that check could not be made "
                          f"({dict((name, detail) for name, _, detail in checks)[PROCESS_CHECK]})")
        verification = "verified" if not open_checks else "not verified: " + ", ".join(open_checks)
    _model_sources(ctx, authority, facts, kind, endpoint)
    return _issue(Permit(secrets.token_hex(16), ctx.scope, authority, f"model request ({kind.value})",
                         purpose, operation, subject.kind, facts.reference, facts.version_sha256, facts.originals,
                         level, request_sha256, endpoint=endpoint, endpoint_class=kind.value,
                         endpoint_checks=checks + ((("registration", "registered", json.dumps(
                             registration, sort_keys=True)),) if registration else ()),
                         local_verification=verification, issued=time.monotonic()))


# =====================================================================================================
# ADR-079: the proof of a model run
# =====================================================================================================
# Two different things (owner's precision 3): a **permit** allows one request once, lives in this process and
# is gone when it was used. The **proof of a run** is a file in the workspace that says, afterwards and for
# good, which requests of one run were decided and sent: for what content, to which endpoint of which class,
# with which checks, and which answers came back. A result of a model is taken into the knowledge layer only
# with the proof of the run it came from (``KnowledgeStore.propose``).

RUNS = "modell-laeufe"                  # <workspace directory>/modell-laeufe/<run>.json
RUN_FORMAT_V1 = "open-intelligence/model-run-proof/v1"          # proofs written before K2: free text in the core
RUN_FORMAT = "open-intelligence/model-run-proof/v2"             # the core: a fixed schema, commitments (E-1)
RUN_FORMAT_V1_ERASED = "open-intelligence/model-run-proof/v1-bereinigt"   # a v1 core erased in place: no proof
TEXTS_FORMAT = "open-intelligence/model-run-texts/v1"           # <run>.texte.json: texts and random values
TEXTS = ".texte.json"
V1_ERASED = ".v1-bereinigt-"                                    # <run>.v1-bereinigt-<order>: v1 erasure under way
DELETED_ORIGINAL = ".geloescht"     # <run>.geloescht: the run named a deleted original; no proof, for good (D3)
RUN_NOTE = ("A local endpoint is one that was registered and addressed on this machine; this is no proof of network "
            "isolation. A request of unknown transmission was permitted and begun; it may have reached its endpoint.")
_RUN_UID = "0123456789abcdef"


def _run_path(ctx, run: str) -> Path:
    if not isinstance(run, str) or len(run) != 32 or any(c not in _RUN_UID for c in run):
        raise refused("a model run is named by its id")
    return Path(ctx.directory) / RUNS / f"{run}.json"


def texts_path(ctx, run: str) -> Path:
    """``<run>.texte.json`` beside the core of a proof of format v2."""
    return _run_path(ctx, run).with_name(f"{run}{TEXTS}")


# -- the core of a proof (E-1 of ADR-079): a fixed schema, free text only as commitments ----------------------
#
# Every field of the core is a constant, a value of a closed set, a hexadecimal identifier or digest of fixed
# length, a number, a truth value or ``null``. Every field that can technically hold free text stands in the
# core only as a commitment ``{"feld": <its path>, "festlegung": SHA-256(random ‖ text)}``, with 32 random bytes
# per field; text and random value stand in ``<run>.texte.json``. After an erasure the random value is gone, so
# the commitment can neither be opened nor confirmed by guessing; the core never changes.

_CHECK_RESULTS = ("passed", "failed", "not checked", "registered")
_SUBJECT_KINDS = ("originals", "case", "article_version", "collection_version", "claims")
_FREE = object()            # a field of free text: a commitment (or ``null`` where the field may be empty)


def _free_paths(proof: dict) -> list[tuple]:
    """The paths of every field of free text in a proof as ``record_run`` makes it (the record of each permit)."""
    paths = [("actor",)] + [("local_verification", i) for i in range(len(proof.get("local_verification") or []))]
    for i, request in enumerate(proof.get("requests") or []):
        paths += [("requests", i, "purpose"), ("requests", i, "subject", "reference")]
        paths += [("requests", i, "full_text_permissions", j, "permission")
                  for j in range(len(request.get("full_text_permissions") or []))]
        if request.get("endpoint") is not None:
            paths += [("requests", i, "endpoint", "base_url"), ("requests", i, "endpoint", "local_verification")]
            paths += [("requests", i, "endpoint", "checks", j, 2)
                      for j in range(len(request["endpoint"].get("checks") or []))]
        paths.append(("requests", i, "after"))
    return paths


def field_id(path) -> str:
    return "/".join(str(p) for p in path)


def commitment(random_hex: str, text: str) -> str:
    """SHA-256 over the 32 random bytes and the UTF-8 text."""
    return hashlib.sha256(bytes.fromhex(random_hex) + text.encode("utf-8")).hexdigest()


def _get(value, path):
    for key in path:
        value = value[key]
    return value


def _set(value, path, new):
    for key in path[:-1]:
        value = value[key]
    value[path[-1]] = new


def _split(proof: dict) -> tuple[dict, dict]:
    """The core and the texts of a proof: every free text replaced by its commitment."""
    core = json.loads(json.dumps(proof))
    fields = {}
    for path in _free_paths(proof):
        text = _get(proof, path)
        if text is None:
            continue
        if not isinstance(text, str):
            raise refused("a field of free text in the proof of a run is text")
        random_hex = secrets.token_hex(32)
        fields[field_id(path)] = {"text": text, "zufall": random_hex}
        _set(core, path, {"feld": field_id(path), "festlegung": commitment(random_hex, text)})
    return core, fields


def _is_hex(value, length) -> bool:
    return isinstance(value, str) and len(value) == length and all(c in "0123456789abcdef" for c in value)


def _is_commitment(value, path, nullable=False) -> bool:
    if value is None:
        return nullable
    return (isinstance(value, dict) and set(value) == {"feld", "festlegung"} and value["feld"] == field_id(path)
            and _is_hex(value["festlegung"], 64))


def core_problem(core) -> str | None:
    """Why ``core`` is not a core of format v2, or None. Every field is checked against its type; a field the
    schema does not know, or a value of another type, is a problem (so no free text can stand in the core)."""
    def keys(value, wanted, where):
        if not isinstance(value, dict) or set(value) != set(wanted):
            raise ValueError(f"{where}: fields {sorted(value) if isinstance(value, dict) else type(value).__name__}")
    def hexes(value, length, where):
        if not isinstance(value, list) or not all(_is_hex(v, length) for v in value):
            raise ValueError(f"{where}: not a list of digests")
    try:
        keys(core, ("format", "run", "scope", "actor", "requests", "originals", "endpoint_classes", "external",
                    "synthetic", "unknown_transmissions", "local_verification", "note", "deletion_identifier"), "core")
        if core["format"] != RUN_FORMAT or not _is_hex(core["run"], 32) or core["note"] != RUN_NOTE:
            raise ValueError("format, run or note")
        if not _is_hex(core["deletion_identifier"], 32):
            raise ValueError("deletion_identifier")
        from open_intelligence.data.scope import validate
        validate(core["scope"])
        if not _is_commitment(core["actor"], ("actor",)):
            raise ValueError("actor")
        hexes(core["originals"], 64, "originals")
        classes = {e.value for e in Endpoint}
        if not isinstance(core["endpoint_classes"], list) or not set(core["endpoint_classes"]) <= classes:
            raise ValueError("endpoint_classes")
        if not isinstance(core["external"], bool) or not isinstance(core["synthetic"], bool):
            raise ValueError("external or synthetic")
        if type(core["unknown_transmissions"]) is not int or core["unknown_transmissions"] < 0:
            raise ValueError("unknown_transmissions")
        if not isinstance(core["local_verification"], list) or not all(
                _is_commitment(v, ("local_verification", i)) for i, v in enumerate(core["local_verification"])):
            raise ValueError("local_verification")
        if not isinstance(core["requests"], list) or not core["requests"]:
            raise ValueError("requests")
        ways = {f"model request ({e.value})" for e in Endpoint}
        for i, r in enumerate(core["requests"]):
            at = ("requests", i)
            keys(r, ("permit", "way", "purpose", "scope", "level", "subject", "originals", "full_text",
                     "full_text_permissions", "content_sha256", "files", "target", "endpoint", "request_sha256",
                     "transmission", "response_sha256", "answer_sha256", "operation", "after"), f"request {i}")
            for name, sound in (("permit", _is_hex(r["permit"], 32)), ("way", r["way"] in ways),
                                ("scope", r["scope"] == core["scope"]), ("level", r["level"] in PROTECTION_LEVELS),
                                ("content_sha256", _is_hex(r["content_sha256"], 64)),
                                ("files", type(r["files"]) is int and r["files"] >= 0), ("target", r["target"] is None),
                                ("request_sha256", _is_hex(r["request_sha256"], 64)),
                                ("transmission", r["transmission"] in TRANSMISSIONS),
                                ("response_sha256", r["response_sha256"] is None or _is_hex(r["response_sha256"], 64)),
                                ("answer_sha256", r["answer_sha256"] is None or _is_hex(r["answer_sha256"], 64)),
                                ("operation", _is_hex(r["operation"], 32))):
                if not sound:
                    raise ValueError(f"request {i}: {name} is not a value of its type")
            if not _is_commitment(r["purpose"], (*at, "purpose")) \
                    or not _is_commitment(r["after"], (*at, "after"), nullable=True):
                raise ValueError(f"request {i}: purpose or after")
            keys(r["subject"], ("kind", "reference", "version_sha256"), f"request {i} subject")
            if r["subject"]["kind"] not in _SUBJECT_KINDS \
                    or not _is_commitment(r["subject"]["reference"], (*at, "subject", "reference")) \
                    or not (r["subject"]["version_sha256"] is None or _is_hex(r["subject"]["version_sha256"], 64)):
                raise ValueError(f"request {i}: subject")
            hexes(r["originals"], 64, f"request {i} originals")
            hexes(r["full_text"], 64, f"request {i} full_text")
            if not isinstance(r["full_text_permissions"], list):
                raise ValueError(f"request {i}: full_text_permissions")
            for j, f in enumerate(r["full_text_permissions"]):
                keys(f, ("sha256", "permission", "basis"), f"request {i} permission {j}")
                if not _is_hex(f["sha256"], 64) or f["basis"] != "recorded by the operator" \
                        or not _is_commitment(f["permission"], (*at, "full_text_permissions", j, "permission")):
                    raise ValueError(f"request {i}: permission {j}")
            e = r["endpoint"]
            keys(e, ("base_url", "class", "checks", "local_verification"), f"request {i} endpoint")
            if e["class"] not in classes or not _is_commitment(e["base_url"], (*at, "endpoint", "base_url")) \
                    or not _is_commitment(e["local_verification"], (*at, "endpoint", "local_verification"),
                                          nullable=True) or not isinstance(e["checks"], list):
                raise ValueError(f"request {i}: endpoint")
            for j, check in enumerate(e["checks"]):
                if not (isinstance(check, list) and len(check) == 3
                        and check[0] in (*LOCAL_CHECKS, "registration") and check[1] in _CHECK_RESULTS
                        and _is_commitment(check[2], (*at, "endpoint", "checks", j, 2))):
                    raise ValueError(f"request {i}: check {j}")
    except (ValueError, TypeError, KeyError) as problem:
        return str(problem) or "not a core"
    return None


class ErasureLedger:
    """What the knowledge layer answers about erasures of proofs (E-1 point 2, E-2). ``data/`` defines the
    question and imports nothing from ``knowledge/``; ``knowledge/erasure.py`` gives the answer from the erasure
    records of ``wissen.sqlite3``. Without a ledger, a field without its text is no proof (fail closed)."""

    def chain(self, run: str) -> list[dict]:
        """The completed erasure orders of this run of format v2, first to last: each {uid, predecessor,
        core_sha256, old_sha256, new_sha256, fields: {field: commitment}} with every record of it applied."""
        raise NotImplementedError

    def has_orders(self, run: str) -> bool:
        """Whether any erasure order (of any state and format) names this run."""
        raise NotImplementedError

    def planned(self, run: str) -> bool:
        """Whether an erasure of this run's proof is under way (an order stored, not finished): until it is
        finished the proof is no proof, also while its file still holds the text that is being erased."""
        raise NotImplementedError

    def covers(self, ctx) -> bool:
        """Whether this is the ledger of the store of ``ctx`` (the erasure records of its own database). A ledger of
        another store knows no order of this store's runs; ``read_run`` takes none."""
        raise NotImplementedError


def _resolve(core: dict, texts_bytes: bytes | None, core_sha256: str, run: str, ledger) -> tuple[dict, list]:
    """The proof with every commitment opened from the texts, and the fields that were erased. A field with a
    random value must open its commitment; a field without one counts only if the ledger confirms its erasure:
    a gapless chain of completed orders of this run and core, whose last order names exactly these texts and one
    of whose orders names this field with this commitment. Raises ValueError otherwise."""
    if texts_bytes is None:
        raise ValueError("no texts")
    texts = json.loads(texts_bytes.decode("utf-8"))
    if not isinstance(texts, dict) or set(texts) != {"format", "run", "fields"} or texts["format"] != TEXTS_FORMAT \
            or texts["run"] != run or not isinstance(texts["fields"], dict):
        raise ValueError("not the texts of this run")
    proof, erased, chain = json.loads(json.dumps(core)), [], None
    for path in _free_paths(core):
        value = _get(core, path)
        if value is None:
            continue
        entry = texts["fields"].get(value["feld"])
        if not isinstance(entry, dict) or set(entry) != {"text", "zufall"} or not isinstance(entry["text"], str):
            raise ValueError("a field without its text")
        if entry["zufall"] is not None:
            if not _is_hex(entry["zufall"], 64) or commitment(entry["zufall"], entry["text"]) != value["festlegung"]:
                raise ValueError("a text that does not match its commitment")
        else:
            if chain is None:
                chain = ledger.chain(run) if ledger is not None else []
                texts_sha256 = hashlib.sha256(texts_bytes).hexdigest()
                linked = all((a["uid"] == b["predecessor"]) and a["new_sha256"] == b["old_sha256"]
                             for a, b in zip(chain, chain[1:]))
                if not chain or chain[0]["predecessor"] is not None or not linked \
                        or chain[-1]["new_sha256"] != texts_sha256 \
                        or any(order["core_sha256"] != core_sha256 for order in chain):
                    raise ValueError("an erased field without a confirmed chain of erasures")
            if not any(order["fields"].get(value["feld"]) == value["festlegung"] for order in chain):
                raise ValueError("an erased field that no erasure order names")
            erased.append(value["feld"])
        _set(proof, path, entry["text"])
    if set(texts["fields"]) != {_get(core, p)["feld"] for p in _free_paths(core) if _get(core, p) is not None}:
        raise ValueError("texts of fields the core does not name")
    return proof, sorted(erased)


ANSWERED = "answered"        # the request was written and an answer was received
UNKNOWN_TRANSMISSION = "unknown"   # the request was decided and writing began, no answer was received: it may
#                                    have reached the endpoint in full, in part or not at all
SUBSTITUTE = "substitute"    # decided for a stand-in of the adapter that has no connection (tests): nothing was
#                              sent by this system, and nothing is proven about what the stand-in did
TRANSMISSIONS = (ANSWERED, UNKNOWN_TRANSMISSION, SUBSTITUTE)


def _sync_directory(directory) -> None:
    """Have the entries of ``directory`` kept (``fsync`` of the directory); an ``OSError`` if that fails."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def record_run(ctx, authority, run: str, requests, *, since) -> dict:
    """Write the proof of one model run and return it (see ``_record_run``).

    **Only while nothing was deleted since the run began** (E-1 point 4 of ADR-079, K2): ``since`` is the
    identity of the deletion identifier the run took before its first read (``output.begin``). Under the shared
    deletion lock, with no deletion open, the identity unchanged and every original still stored, the proof is
    written; otherwise nothing is written and the permits go back (it is certain that no proof stands).

    **A used permit stands in the proof of one run.** The permits are taken out of the register of used
    permits one by one, under its lock, before anything is written: of two calls at the same time that name
    the same permit, one gets it and the other is refused; a permit named twice in one call is refused. If
    this call fails **and it is certain that no proof stands**, the permits it took go back, so the run can
    still be recorded. Where that is not certain (the proof was linked to its name and neither confirmed as
    kept nor taken back, also when the call is interrupted there), the permits stay out: their requests are
    not recorded for another run."""
    from open_intelligence.data.scope import deletion_identity, deletion_lock, deletions_open, ScopeError
    reserved: dict = {}
    try:
        with deletion_lock(ctx.root, exclusive=False):
            try:
                now = deletion_identity(ctx.root)
            except ScopeError as error:
                raise refused(f"the deletion identifier cannot be read ({error}); nothing is recorded") from None
            if deletions_open(ctx.root) or since is None or tuple(since) != tuple(now):
                raise refused("an original of this store was deleted while this run was made; its proof is not "
                              "recorded, and nothing of the run is kept")
            return _record_run(ctx, authority, run, requests, reserved, since)
    except BaseException:
        with _REGISTER:
            for uid, entry in reserved.items():      # emptied by ``_record_run`` where the outcome is not certain
                _REDEEMED.setdefault(uid, entry)
        raise


def _record_run(ctx, authority, run: str, requests, reserved: dict, since: tuple) -> dict:
    """Write the proof of one model run and return it. ``requests``: every request of the run the guard was
    permitted to send, in order, each as ``{"permit", "transmission", "response_sha256", "answer_sha256"}``
    (or ``(permit, SHA-256 of the response)`` for an answered one). ``transmission`` says what became of it
    (``TRANSMISSIONS``): **a request without an answer is recorded too**, as of unknown transmission; that no
    answer came is no proof that nothing was sent.

    Only permits this module issued and saw used in this process, for this workspace and this very authority,
    are taken: a caller cannot record a run whose requests were never decided. The file is created once
    (a run is recorded once) inside the workspace's directory. Nothing of a request or a response is in it,
    only their digests."""
    path = _run_path(ctx, run)
    entries, originals, classes = [], set(), set()

    def take(permit):
        """The used permit, taken out of the register for this call (atomic: under the lock)."""
        with _REGISTER:
            entry = _REDEEMED.pop(permit.uid, None)
            if entry is not None:
                reserved[permit.uid] = entry
        return entry[0] if entry is not None else None
    for item in requests:
        after = None
        if isinstance(item, dict):
            permit, state = item.get("permit"), item.get("transmission")
            response, answer = item.get("response_sha256"), item.get("answer_sha256")
            after = item.get("after")           # what a check after the request found (a process that changed)
        else:
            try:
                permit, response = item
            except (TypeError, ValueError):
                raise refused("a request of a run names its permit and what became of it") from None
            state, answer = ANSWERED, None
        used = take(permit) if isinstance(permit, Permit) else None
        if used is None or used is not permit or permit.endpoint is None or permit.scope != ctx.scope \
                or permit.authority is not authority:
            raise refused("the proof of a run names only requests that were decided and sent here, for this "
                          "workspace and this authority")
        if state not in TRANSMISSIONS or (state == ANSWERED) != _is_sha256(response) \
                or (response is not None and not _is_sha256(response)) \
                or (answer is not None and (state != ANSWERED and state != SUBSTITUTE or not _is_sha256(answer))):
            raise refused("a request of a run says what became of it: answered (with the SHA-256 of the response), "
                          "unknown, or decided for a substitute")
        if after is not None and (not isinstance(after, str) or not after.strip() or len(after) > 300):
            raise refused("what a check after a request found is one short line")
        recorded = permit.record()
        if after is not None:   # the verification of before the request did not hold: never recorded as verified
            recorded["endpoint"] = {**recorded["endpoint"], "local_verification": f"not verified: {after.strip()}"}
        entries.append({**recorded, "request_sha256": permit.content_sha256, "transmission": state,
                        "response_sha256": response, "answer_sha256": answer, "operation": permit.operation,
                        "after": after})
        originals |= set(permit.originals)
        classes.add(permit.endpoint_class)
    if not entries:
        raise refused("a run without a request has no proof")
    for sha in sorted(originals):        # every original of the run is still stored (also checked by the identity)
        if not any(holder.exists() and holder.list(authority=authority, sha256=sha) for holder in ctx.readable()):
            raise refused(f"original {sha[:12]} is no longer stored here; the proof of the run is not recorded")
    states = {entry["transmission"] for entry in entries}
    proof = {"format": RUN_FORMAT, "run": run, "scope": ctx.scope, "actor": getattr(authority, "actor", ""),
             "requests": entries, "originals": sorted(originals), "endpoint_classes": sorted(classes),
             # derived, never stated by a caller: anything but a local endpoint left this machine by address
             "external": classes != {Endpoint.LOCAL.value},
             # a run with a stand-in for the adapter proves no request that was really sent
             "synthetic": SUBSTITUTE in states,
             "unknown_transmissions": sum(1 for entry in entries if entry["transmission"] == UNKNOWN_TRANSMISSION),
             "local_verification": sorted({e["endpoint"]["local_verification"] for e in entries
                                           if e["endpoint"]["local_verification"]}),
             "note": RUN_NOTE,
             # the deletion identifier the run took before its first read (128 random bits, no content): whoever
             # stores a result of the run compares it with the one that stands then (P3-R3 of check point 3)
             "deletion_identifier": since[0]}
    for entry in proof["requests"]:          # checks as lists, as they read back from JSON
        entry["endpoint"]["checks"] = [list(check) for check in entry["endpoint"]["checks"]]
    core, fields = _split(proof)
    problem = core_problem(core)
    if problem:
        raise refused(f"the proof of a run holds only values of its schema ({problem}); nothing is recorded")
    text = json.dumps(core, indent=1, ensure_ascii=False, sort_keys=True) + "\n"
    texts = json.dumps({"format": TEXTS_FORMAT, "run": run, "fields": fields}, indent=1, ensure_ascii=False,
                       sort_keys=True) + "\n"
    # The proof appears at its place only whole: it is written and synchronized under a name of its own for
    # this very attempt (a random one, created exclusively) and then linked to the name of the proof. A link
    # fails if the name exists, so no proof is ever overwritten and a run is recorded once. Whatever fails on
    # the way (the directory, opening, writing, flushing, synchronizing, linking), nothing stands at the place
    # of the proof, the unfinished file is removed, and the caller gets a refusal, never half a proof. A file
    # system that cannot link (no hard links) is refused: there is no other step that is exclusive and whole.
    #
    # **The unfinished file is also the sign that the proof is not recorded yet.** It stays beside the proof
    # until the directory is synchronized, and ``read_run`` takes no proof that has one. So no reader, in this
    # process or another, uses a proof between the link and the synchronization; a run whose process ends
    # there has no proof; and where the entry can be neither confirmed nor taken back, what is left is no
    # proof either. In all those cases the permits stay out of the register (``reserved`` is emptied before
    # the link): what is not certain is not recorded a second time.
    unfinished = path.with_name(f"{run}.{secrets.token_hex(8)}.unfertig")
    made = False                     # the unfinished file is this call's own (it created it, exclusively)
    certain_none = True              # nothing stands at the name of the proof because of this call
    texts_made = False               # the texts file is this call's own
    try:
        for folder in new_folders(path.parent):
            folder.mkdir(mode=0o700, exist_ok=True)
        # The texts first (E-1): created exclusively, written and synchronised before the core exists; their entry
        # is kept with the synchronisation of the directory that keeps the core's (the same directory). A texts
        # file without its core is no proof; a deletion removes it.
        try:
            fd = os.open(texts_path(ctx, run), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                         0o600)
        except FileExistsError:
            raise refused("this run was recorded already") from None
        texts_made = True
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(texts)
            handle.flush()
            os.fsync(handle.fileno())
        fd = os.open(unfinished, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        made = True                  # only now: a file that stood at the name is another attempt's, not ours
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        kept, certain_none = dict(reserved), False
        reserved.clear()             # from here on the outcome is not certain until it is established below
        try:
            os.link(unfinished, path)
        except BaseException as error:
            if isinstance(error, OSError):               # the link was not made: certain again
                reserved.update(kept)
                certain_none = True
            if isinstance(error, FileExistsError):
                raise refused("this run was recorded already") from None
            raise
        # The proof is kept only with its entry in the directory: the directory is synchronized, and the one
        # that holds it too (always: another first call may have made the directory a moment ago without
        # having synchronized that yet). Only then is the run recorded, and only then is the proof one.
        try:
            _sync_directory(path.parent)
            _sync_directory(path.parent.parent)
            os.unlink(unfinished)
        except OSError as error:
            # Not known to be kept is not recorded: the entry made here is taken back, **and the withdrawal is
            # synchronized too**. Only if both work is it certain that no proof stands, now and after a power
            # failure; then the permits go back. Otherwise the unfinished companion stays (what stands or may
            # stand again beside it is no proof for any reader) and the permits stay out.
            try:
                os.unlink(path)
                _sync_directory(path.parent)
            except OSError:
                raise refused("the proof of the run could not be written "
                              f"({type(error).__name__}, errno {error.errno}); it is not certain whether a file "
                              "stands at the place of the proof (it is not known to be kept, nor is its "
                              "withdrawal); it is no proof, and the requests of this run are not recorded "
                              "again") from None
            reserved.update(kept)
            certain_none = True
            raise
        # The removal of the companion is what confirms the proof, so it has to be kept as well: the directory
        # is synchronized once more, and then the proof is read the way every reader reads it. Only a proof
        # that reads as confirmed, with the bytes written here, makes the run recorded. If this last
        # synchronization fails, or the proof does not read as confirmed, the run is **not** recorded: the
        # entry is taken back as far as that is possible, and the permits stay out, because it is not certain
        # what a power failure would leave.
        try:
            _sync_directory(path.parent)
            if hashlib.sha256(_read_core(ctx, run).encode("utf-8")).hexdigest() \
                    != hashlib.sha256(text.encode("utf-8")).hexdigest():
                raise ValueError("another file stands at the name of the proof")
        except (OSError, StoreError, ValueError) as error:
            left = False
            try:
                os.unlink(path)
            except OSError:
                try:
                    os.link(path, unfinished)        # cannot be taken back: marked as not confirmed again
                except OSError:
                    left = True                      # neither: nothing more can be done to the file
            try:
                _sync_directory(path.parent)
            except OSError:
                pass
            if left:
                # Said as it is: the run is refused, but the file may go on reading as a proof (Anhang D).
                raise refused("the run is not recorded: its proof could not be confirmed as kept "
                              f"({type(error).__name__}). The file written for it could be neither removed nor "
                              "marked as unconfirmed; it is left at the place of the proof and may still read "
                              "as a proof, although this run was refused. The requests of this run are not "
                              "recorded again") from None
            raise refused("the proof of the run could not be confirmed as kept "
                          f"({type(error).__name__}); the run is not recorded, what was written is no proof, "
                          "and the requests of this run are not recorded again") from None
    except OSError as error:
        raise refused("the proof of the run could not be written "
                      f"({type(error).__name__}, errno {error.errno})") from None
    finally:
        if made and certain_none:    # only its own file, and only where no proof stands that it has to mark
            try:
                os.unlink(unfinished)
            except OSError:
                pass                 # it has another name than a proof and is never read as one
        if texts_made and certain_none:      # no proof stands: its texts go too. If the removal is lost in a power
            try:                             # failure, texts without a core are no proof; a deletion removes them
                os.unlink(texts_path(ctx, run))
            except OSError:
                pass
    return {**proof, "proof_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "erased": []}


def _require_lock(ctx) -> None:
    """``read_run`` and ``use_run`` run only while **this thread** holds the deletion lock of **this store**
    (E-1 point 3, A5 of #192). They never take it themselves."""
    from open_intelligence.data.scope import holds_deletion_lock
    if not holds_deletion_lock(ctx.root):
        raise refused("program error: the proof of a model run is read only under the deletion lock")


def _read_core(ctx, run: str) -> str:
    """The text of the confirmed core of a run, read from one opened file (raises OSError or ValueError otherwise).
    No more than that: ``record_run`` checks with it that the core it wrote reads as confirmed; every reader of a
    proof goes through ``read_run``."""
    path = _run_path(ctx, run)
    # One file, looked at once: it is opened, and everything is asked of that open file. A proof is
    # confirmed when the unfinished file it was written as is gone. That file is a second name of the
    # same file, so **the opened file itself says so** (it has one name, not two), whatever happens to
    # the names meanwhile: a second attempt for the same run that is not confirmed yet is another file,
    # with two names. The directory is listed as well, and explicitly: if it cannot be listed, it cannot
    # be said that no unfinished companion stands there, and then there is no proof (fail closed).
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ValueError("not recorded")
        names = os.listdir(path.parent)
        if any(name.startswith(f"{run}.") and name.endswith(".unfertig") for name in names):
            raise ValueError("not recorded")
        if any(name.startswith(f"{run}{V1_ERASED}") for name in names):
            raise ValueError("an erasure of this proof is under way")
        if f"{run}{DELETED_ORIGINAL}" in names:
            raise ValueError("this run named an original that was deleted")      # D3, also after a new import
        text = handle.read().decode("utf-8")
        after = os.fstat(handle.fileno())
        if after.st_nlink != 1 or (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise ValueError("changed while it was read")
    return text


def read_run(ctx, run: str, *, ledger: ErasureLedger) -> dict:
    """The proof of a run of **this** workspace, as stored; a refusal if there is none, if it is not a proof,
    or if it was written for another workspace or another run (a file copied over from elsewhere).

    Only under the deletion lock of this store, held by the calling thread, and only with the erasure ledger of
    this store (``ledger``, required: a reader without it would not see that a proof was erased, review of
    90a5263). A proof of format v2 is its core, checked against its schema, with every commitment opened from its
    texts; a field whose text was erased counts only as the ``ledger`` confirms (``ErasureLedger``). A proof of
    format v1 (before K2) is read as before, unless an erasure of it is under way or done: then it is no proof
    any more, for good. A run that named an original that was deleted is no proof, for good (D3): its mark
    ``<run>.geloescht`` stays when the same original is imported again."""
    _require_lock(ctx)
    path = _run_path(ctx, run)
    if not isinstance(ledger, ErasureLedger) or not ledger.covers(ctx):
        raise refused("program error: the proof of a model run is read only with the erasure ledger of its own "
                      "store; there is no proof without it")
    from open_intelligence.data.scope import deletions_open
    if deletions_open(ctx.root):
        # While a deletion of this store is open, no proof is read (owner's counter-check on 313504c): between the
        # removal of the bytes and the marks of D3, the same bytes imported again would make the old proof one
        # again. The deletion's own steps never read a proof; ``propose`` refuses during an open deletion anyway.
        raise refused("there is no proof of this model run in this workspace while a deletion is open; finish it "
                      "first (purge-pending)")
    try:
        text = _read_core(ctx, run)
        proof = json.loads(text)
        core_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if isinstance(proof, dict) and proof.get("format") == RUN_FORMAT:
            if core_problem(proof) or proof["run"] != run or proof["scope"] != ctx.scope:
                raise refused("the proof of this model run belongs to another workspace or another run, or is no "
                              "proof")
            if ledger.planned(run):
                raise ValueError("an erasure of this proof is under way")
            texts = texts_path(ctx, run)
            fd = os.open(texts, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(fd, "rb") as handle:
                if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                    raise ValueError("texts")
                texts_bytes = handle.read()
            texts_sha256 = hashlib.sha256(texts_bytes).hexdigest()
            if ledger.has_orders(run):
                # Erased through orders: only the texts the last completed order names are this proof's texts.
                # Earlier texts put back (with their random values) would open their commitments again (review
                # of d9dd896, D3).
                chain = ledger.chain(run)
                if not chain or chain[-1]["new_sha256"] != texts_sha256:
                    raise ValueError("not the texts its last erasure left")
            # A run over an original that is deleted (its bytes are stored in no partition this workspace reads)
            # is no proof any more (D3), whatever texts stand beside its core.
            if not all(any(holder.exists() and holder.has_bytes(sha) for holder in ctx.readable())
                       for sha in proof["originals"]):
                raise ValueError("an original of this run is deleted")
            resolved, erased = _resolve(proof, texts_bytes, core_sha256, run, ledger)
            return {**resolved, "format": RUN_FORMAT, "proof_sha256": core_sha256, "erased": erased,
                    "texts_sha256": texts_sha256}
        if ledger.has_orders(run):
            raise ValueError("a proof of format v1 that a deletion erased is no proof")
    except (OSError, ValueError, UnicodeDecodeError):
        raise refused("there is no proof of this model run in this workspace") from None
    sound = (isinstance(proof, dict) and proof.get("format") == RUN_FORMAT_V1 and proof.get("run") == run
             and proof.get("scope") == ctx.scope and isinstance(proof.get("requests"), list) and proof["requests"]
             and all(isinstance(r, dict) and r.get("scope") == ctx.scope and r.get("transmission") in TRANSMISSIONS
                     and (r["transmission"] == ANSWERED) == _is_sha256(r.get("response_sha256"))
                     and _is_sha256(r.get("request_sha256")) for r in proof["requests"])
             and isinstance(proof.get("external"), bool) and isinstance(proof.get("synthetic"), bool)
             and isinstance(proof.get("originals"), list))
    if not sound:
        raise refused("the proof of this model run belongs to another workspace or another run, or is no proof")
    if not all(isinstance(sha, str) and any(holder.exists() and holder.has_bytes(sha) for holder in ctx.readable())
               for sha in proof["originals"]):
        raise refused("there is no proof of this model run in this workspace")      # an original is deleted (D3)
    return {**proof, "proof_sha256": core_sha256, "erased": []}


def use_run(ctx, run: str, by: str, *, ledger: ErasureLedger) -> None:
    """Mark the proof of a run as used by a stored result, **once**: a marker file next to the proof, created
    exclusively. Of any number of callers at the same time, in this process or another, exactly one creates
    it; every other one, and every later one, is refused.

    **The mark is never taken back.** It is set as the last step inside the transaction that stores the
    result, when everything is written and only the commit is left. From then on the outcome is either
    "stored" or not certain (an error at or after the commit, the end of the process), and in both the proof
    stays used. An error before that step sets no mark. So a proof can be used up without a stored result
    (fail closed: the model run has to be made again), but never be used twice.

    The mark is the existence of the file. It holds the run's id and nothing else: no free text, so there is
    nothing in it a deletion would have to erase (K2). Only under the deletion lock of this store."""
    _require_lock(ctx)
    read_run(ctx, run, ledger=ledger)                    # there is such a proof, of this workspace
    marker = _run_path(ctx, run).with_suffix(".verwendet")
    try:
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError:
        raise refused("the proof of this run was used for a stored run already") from None
    except OSError as error:
        raise refused("the proof of the run could not be marked as used; nothing is stored on it "
                      f"({type(error).__name__}, errno {error.errno})") from None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"run": run}) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        pass                                             # the mark stands; only its note is incomplete
    try:
        _sync_directory(marker.parent)                   # the mark is kept before the commit that relies on it
    except OSError as error:
        raise refused("the mark that the proof of the run is used is not known to be kept; nothing is stored "
                      f"on it, and the proof stays used ({type(error).__name__}, errno {error.errno})") from None

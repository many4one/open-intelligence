"""Research releases (Recherchefreigaben, C1.4): the operator's explicit, purpose-bound and revocable decision
that one person's research view may search several workspaces together (ADR-060, ADR-062; docs/c1-plan.md §6).

Being able to read several workspaces is not enough to search across them. A release names

- its purpose (free text of the operator),
- the workspaces it includes (at least two, by their ids),
- the person it is for and who created it, and when,
- until when it is valid.

It can be revoked; creation and revocation are recorded in the release itself and nothing of it is ever
deleted. It permits one thing: the personal research view of that person, opened in one of the named
workspaces, also reads the other named workspaces. It copies nothing, transfers no knowledge into another
workspace (C2) and publishes nothing (step F); none of these is included in another.

Every request asks ``valid_for`` anew: the files are read again, so a revocation, an expiry, a workspace that
no longer exists or whose protection level is unknown takes effect at the next request. Whatever cannot be
read or does not hold together is not valid (fail closed).

Stored like the workspace manifests: one JSON file per release under ``research_releases/`` in the store,
written atomically, changed only under a lock. This is the operator's record, not source content; nothing
in a source, a model output or an imported file creates or changes a release.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import uuid

from open_intelligence.data.scope import ScopeError, WorkspaceRegistry, _locked, fsync_directory, new_folders

DIRECTORY = "research_releases"
FORMAT = "open-intelligence/research-release/v1"
LOCK = ".releases.lock"
_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_PURPOSE = 500


class ReleaseError(ScopeError):
    """A release cannot be created, read or revoked (safe message, no paths)."""


@dataclass(frozen=True)
class Release:
    release_id: str
    purpose: str
    workspaces: tuple[str, ...]   # workspace ids
    person: str                   # whose research view it is for
    created_by: str
    created_at: str
    valid_until: str
    revoked: dict | None = None   # {"at", "by", "reason"}

    def state(self, now: datetime) -> str:
        """``revoked``, ``expired`` or ``valid`` at ``now``."""
        if self.revoked is not None:
            return "revoked"
        return "valid" if now < _moment(self.valid_until) else "expired"

    def as_dict(self) -> dict:
        return {"release_id": self.release_id, "purpose": self.purpose, "workspaces": list(self.workspaces),
                "person": self.person, "created_by": self.created_by, "created_at": self.created_at,
                "valid_until": self.valid_until, "revoked": self.revoked}


def _moment(value: str) -> datetime:
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError("a time without a time zone")
    return moment


def _now() -> datetime:
    return datetime.now(timezone.utc)


def end_of(value: str) -> str:
    """The validity a person typed, as a stored moment: an ISO date (valid until the end of that day, UTC) or
    an ISO date and time with a time zone. Raises ``ReleaseError`` for anything else."""
    value = (value or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return datetime.fromisoformat(value + "T23:59:59+00:00").isoformat()
        return _moment(value).astimezone(timezone.utc).isoformat()
    except ValueError:
        raise ReleaseError("valid until: a date (YYYY-MM-DD) or a date and time with a time zone") from None


FIELDS = frozenset({"release_id", "purpose", "workspaces", "person", "created_by", "created_at", "valid_until",
                    "revoked"})
SKEW = 300  # seconds a recorded time may lie ahead of this machine's clock


def _line(value, what: str) -> None:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_PURPOSE or any(ord(c) < 32 for c in value):
        raise ReleaseError(f"the release does not hold together ({what})")


def validate(release: Release, *, now: datetime | None = None) -> None:
    """The one check of what a release must be, for every release that is read and every one that is stored;
    raises ``ReleaseError``. Content: an id, at least two different workspace ids, purpose, person and creator
    as one line each. Time: created and valid until are moments with a time zone, created not in the future,
    valid until after created. A revocation names exactly when, by whom and why; its moment lies between the
    creation and now. A release that fails is no release: it permits nothing and is listed as unreadable."""
    now = now or _now()
    try:
        if not (isinstance(release.release_id, str) and _ID.match(release.release_id)):
            raise ReleaseError("the release does not hold together (id)")
        workspaces = release.workspaces
        if not (isinstance(workspaces, tuple) and all(isinstance(w, str) and _ID.match(w) for w in workspaces)
                and len(set(workspaces)) == len(workspaces) >= 2):
            raise ReleaseError("a release includes at least two workspaces")
        for value, what in ((release.purpose, "purpose"), (release.person, "person"),
                            (release.created_by, "created by")):
            _line(value, what)
        created, until = _moment(release.created_at), _moment(release.valid_until)
        if created.timestamp() > now.timestamp() + SKEW or until <= created:
            raise ReleaseError("the release does not hold together (times)")
        if release.revoked is not None:
            revoked = release.revoked
            if not isinstance(revoked, dict) or set(revoked) != {"at", "by", "reason"}:
                raise ReleaseError("the release does not hold together (revocation)")
            _line(revoked["by"], "revoked by"), _line(revoked["reason"], "reason")
            at = _moment(revoked["at"])
            if at < created or at.timestamp() > now.timestamp() + SKEW:
                raise ReleaseError("the release does not hold together (time of revocation)")
    except (ValueError, TypeError, AttributeError):
        raise ReleaseError("the release does not hold together") from None


class ResearchReleases:
    """The research releases of one store."""

    def __init__(self, root):
        self.root = Path(root)
        self.directory = self.root / DIRECTORY
        self.registry = WorkspaceRegistry(self.root)

    def _path(self, release_id: str) -> Path:
        if not _ID.match(release_id or ""):
            raise ReleaseError("invalid release id")
        return self.directory / f"{release_id}.json"

    def _load(self, path: Path) -> Release:
        if path.is_symlink() or not path.is_file():
            raise ReleaseError("no such release")
        try:
            data = json.loads(path.read_text())
            if not isinstance(data, dict) or set(data) != FIELDS | {"format"} or data["format"] != FORMAT:
                raise ValueError("not a release of this format")
            if not isinstance(data["workspaces"], list):
                raise ValueError("workspaces must be a list")
            release = Release(data["release_id"], data["purpose"], tuple(data["workspaces"]), data["person"],
                              data["created_by"], data["created_at"], data["valid_until"], data["revoked"])
        except (OSError, ValueError, KeyError, TypeError):
            raise ReleaseError("the release cannot be read") from None
        if release.release_id != path.stem:
            raise ReleaseError("the release does not hold together")
        validate(release)
        return release

    def _write(self, release: Release) -> None:
        path = self._path(release.release_id)
        temp = self.directory / f".{path.name}.{uuid.uuid4().hex}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(json.dumps({"format": FORMAT, **release.as_dict()}, indent=2, sort_keys=True,
                                    ensure_ascii=False))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        fsync_directory(self.directory)  # the release (or its revocation) survives a power failure (B-25)

    def create(self, workspaces: list[str], *, purpose: str, valid_until: str, actor: str,
               person: str | None = None) -> Release:
        """Create a release for ``person`` (default: the operator who creates it): ``checked``, then ``save``."""
        return self.save(self.checked(workspaces, purpose=purpose, valid_until=valid_until, actor=actor,
                                      person=person))

    def checked(self, workspaces: list[str], *, purpose: str, valid_until: str, actor: str,
                person: str | None = None) -> Release:
        """The release these values would make, checked but **not stored**: nothing holds until ``save``.
        ``workspaces``: labels or ids of at least two workspaces; each must exist and have a protection level
        (nothing leaves a workspace without one). ``valid_until`` (``end_of``) must lie in the future."""
        actor, person = (actor or "").strip(), (person or actor or "").strip()
        purpose = (purpose or "").strip()
        if not actor or not person:
            raise ReleaseError("a release names who creates it and whose research view it is for")
        if not purpose or len(purpose) > MAX_PURPOSE or any(ord(c) < 32 for c in purpose):
            raise ReleaseError(f"a release needs a purpose (one line, at most {MAX_PURPOSE} characters)")
        until = end_of(valid_until)
        if _moment(until) <= _now():
            raise ReleaseError("valid until must lie in the future")
        named = []
        for reference in workspaces:
            try:
                workspace = self.registry.resolve(reference)
            except ScopeError as error:
                raise ReleaseError(f"workspace {str(reference)[:64]!r}: {error}") from None
            if workspace.protection is None:
                raise ReleaseError(f"workspace {workspace.label} has no protection level; nothing leaves it")
            if workspace.workspace_id not in named:
                named.append(workspace.workspace_id)
        if len(named) < 2:
            raise ReleaseError("a release includes at least two workspaces")
        if self.root.is_symlink() or self.directory.is_symlink():
            raise ReleaseError("store paths must not be symbolic links")
        release = Release(uuid.uuid4().hex, purpose, tuple(named), person, actor, _now().isoformat(), until)
        validate(release)
        return release

    def save(self, release: Release) -> Release:
        """Store a new release; from now on it holds. Whatever object is passed, it is checked here again in
        full, as ``checked`` does: what a release must be (``validate``), that it is valid now (not revoked,
        not expired), and that every workspace it names exists and has a protection level now. Time may have
        passed and a workspace may have changed since ``checked``; and nothing is stored on the word of the
        caller."""
        validate(release)
        if release.state(_now()) != "valid":
            raise ReleaseError("only a release that is valid now is stored (not revoked, valid until in the future)")
        for workspace_id in release.workspaces:
            try:
                workspace = self.registry._load(self.registry.path(workspace_id))
            except ScopeError:
                raise ReleaseError("a release names workspaces that exist") from None
            if workspace.protection is None:
                raise ReleaseError(f"workspace {workspace.label} has no protection level; nothing leaves it")
        if self.root.is_symlink() or self.directory.is_symlink():
            raise ReleaseError("store paths must not be symbolic links")
        for folder in new_folders(self.directory):
            folder.mkdir(mode=0o700, exist_ok=True)
        with _locked(self.directory / LOCK):
            if self._path(release.release_id).exists():
                raise ReleaseError("this release exists already")
            self._write(release)
        return release

    def get(self, release_id: str) -> Release:
        return self._load(self._path(release_id))

    def find(self, reference: str) -> Release:
        """A release by its id or a unique prefix of at least 6 characters."""
        reference = (reference or "").strip().lower()
        if not re.fullmatch(r"[0-9a-f]{6,32}", reference):
            raise ReleaseError("a release is named by its id (at least 6 characters)")
        matches = [r for r in self.list()[0] if r.release_id.startswith(reference)]
        if len(matches) != 1:
            raise ReleaseError("no such release" if not matches else "the release id is ambiguous")
        return matches[0]

    def list(self) -> tuple[list[Release], list[str]]:
        """(releases newest first, names of files that are no readable release)."""
        found, invalid = [], []
        if self.directory.is_dir() and not self.directory.is_symlink():
            for path in sorted(self.directory.glob("*.json")):
                try:
                    found.append(self._load(self._path(path.stem)))
                except ReleaseError:
                    invalid.append(path.name)
        return sorted(found, key=lambda r: r.created_at, reverse=True), invalid

    def revoke(self, reference: str, *, actor: str, reason: str) -> Release:
        """Revoke a release, with who, when and why. It holds from the next request on; a revoked release
        stays revoked and stays recorded."""
        actor, reason = (actor or "").strip(), (reason or "").strip()
        if not actor or not reason or len(reason) > MAX_PURPOSE or any(ord(c) < 32 for c in reason):
            raise ReleaseError("revoking a release needs who revokes it and a reason (one line)")
        release_id = self.find(reference).release_id
        with _locked(self.directory / LOCK):
            release = self.get(release_id)  # the current state, read under the lock
            if release.revoked is not None:
                raise ReleaseError("this release is already revoked")
            revoked = Release(**{**release.__dict__, "revoked": {"at": _now().isoformat(), "by": actor,
                                                                  "reason": reason}})
            validate(revoked)
            self._write(revoked)
        return revoked

    def valid_for(self, workspace_id: str, person: str, *, now: datetime | None = None) -> list[tuple[Release, list]]:
        """The releases that let ``person``'s research view, opened in workspace ``workspace_id``, read other
        workspaces now: not revoked, not expired, for this person, naming this workspace. With each, the
        **other** workspaces it names that exist now and have a protection level (``Workspace`` objects); a
        named workspace that is gone, unreadable or without a level is left out. Read anew at every call."""
        now = now or _now()
        person = (person or "").strip()
        found = []
        for release in self.list()[0]:
            if (release.state(now) != "valid" or release.person != person
                    or workspace_id not in release.workspaces):
                continue
            others = []
            for other in release.workspaces:
                if other == workspace_id:
                    continue
                try:
                    workspace = self.registry._load(self.registry.path(other))
                except ScopeError:
                    continue
                if workspace.protection is not None:
                    others.append(workspace)
            found.append((release, others))
        return found

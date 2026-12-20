"""Data scopes for local single-operator use: PUBLIC and private research workspaces.

Every stored original, graph and analysis belongs to exactly one **partition**:

- PUBLIC: the store root. Only providers on the trusted list of public sources may
  write here, so a private import can never create a public entry.
- PRIVATE: ``<store>/workspaces/<id>/``, one directory per workspace (ADR-060/062),
  with its own original index, object files, graph and analyses. Identical bytes in
  another partition are stored again; nothing is shared or deduplicated across them.

A workspace may read PUBLIC originals as inputs; everything it derives is written to
the workspace. It can never read another workspace.

Trust boundary: a ``ScopeContext`` is the trusted execution context. It is built only
by ``ScopeContext.public`` or ``ScopeContext.workspace``, which resolve the workspace
through the store's own registry and verify the partition's recorded scope. Stored
metadata, analysis files, model output and remote content never select or widen a
scope. This separates data for one local operator; it is **not** authentication and
does not protect against other users or processes that can read the store directory
(only its 0700 file permissions do).
"""

from __future__ import annotations

from contextlib import contextmanager
import contextvars
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import stat
import uuid

PUBLIC = "public"
UNCLASSIFIED = "unclassified"  # stored before scopes existed; never used until the operator classifies it
_WORKSPACE_ID = re.compile(r"^[0-9a-f]{32}$")
_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MANIFEST = "workspace.json"
MANIFEST_FORMAT = "open-intelligence/workspace/v1"
# Protection levels of a workspace (C1.0c, docs/c1-plan.md), weakest first. The operator sets one when
# creating a workspace or later, and may only make it stricter. A workspace without a level, or with one
# this code does not know, has an *unknown* level: every way out (export, external AI, upload,
# publication) is refused until a level is set (data/protection.py).
PROTECTION_LEVELS = ("standard", "keine_externe_ki")
PUBLIC_PROTECTION = "standard"  # the public area holds only trusted public sources
LOCK = ".workspace.lock"  # serializes manifest changes of one workspace across processes


DELETION_LOCK = ".deletion.lock"  # deleting an original (exclusive) against writing what derives from one (shared)


@contextmanager
def _locked(path: Path, *, shared: bool = False):
    import fcntl
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


# The refusals of an original's source rules that prove a withdrawal (#207, Paket 3). Every other refusal of the
# original store is a fault that is not decided now (``ScopeContext.refusal``).
WITHDRAWAL_CODES = frozenset({"restricted"})

def fsync_directory(directory) -> None:
    """Synchronise a directory, so that a file created, renamed or removed in it stays so after a power failure."""
    fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def new_folders(directory) -> list[Path]:
    """The folders that are missing up to ``directory``, the outermost first; nothing is created. A caller creates
    each with ``mkdir(mode=0o700, exist_ok=True)``: so every folder of the store it creates is readable only by
    the operator, whichever command comes first, and a folder that exists keeps its permissions (Paket 5,
    abdeckung-11). ``Path.mkdir(mode=0o700, parents=True)`` would give the parents the default permissions."""
    path, missing = Path(directory), []
    while not path.exists() and not path.is_symlink() and path.parent != path:
        missing.append(path)
        path = path.parent
    return missing[::-1] or [Path(directory)]       # an existing path: mkdir(exist_ok=True) checks it is a folder


class _Hold:
    """One acquisition of the deletion lock: bound to the store's lock file (real path, device, inode), to the
    process, the thread and the opened descriptor. Marked inactive before the lock is released; the object is
    shared by every context copied from the one that took it, so the release holds there too (A5 of #192)."""
    __slots__ = ("path", "device", "inode", "fd", "pid", "thread", "exclusive", "active")

    def __init__(self, path: Path, fd: int, exclusive: bool):
        import threading
        info = os.fstat(fd)
        self.path, self.device, self.inode, self.fd = str(path), info.st_dev, info.st_ino, fd
        self.pid, self.thread, self.exclusive, self.active = os.getpid(), threading.get_ident(), exclusive, True


_HELD: contextvars.ContextVar[tuple] = contextvars.ContextVar("deletion_locks_held", default=())


@contextmanager
def deletion_lock(root, *, exclusive: bool, wait: bool = True):
    """Across processes of one store: a deletion and its cleanup hold it exclusively, a write of content
    derived from an original holds it shared from the check that its original is still stored until the
    write is committed. So no write can store anything of an original whose deletion already ran (#163).
    ``wait`` False: ``BlockingIOError`` at once when another holds it (``knowledge compact`` refuses then).

    While it is held, ``holds_deletion_lock`` answers for this thread and this store (K2, A5)."""
    import fcntl
    for folder in new_folders(root):
        folder.mkdir(mode=0o700, exist_ok=True)
    path = Path(os.path.realpath(Path(root) / DELETION_LOCK))
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | (0 if wait else fcntl.LOCK_NB))
        hold = _Hold(path, fd, exclusive)
        token = _HELD.set(_HELD.get() + (hold,))
        try:
            yield
        finally:
            hold.active = False          # before the lock is released: no copied context sees it held after
            _HELD.reset(token)
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def holds_deletion_lock(root, *, exclusive: bool = False) -> bool:
    """Whether **this thread** of **this process** holds the deletion lock of the store at ``root`` now (with
    ``exclusive``: exclusively). Bound to the actual lock: the hold is active, its process and thread are these,
    its path is this store's lock file and its opened descriptor is that very file (A5 of #192). Never takes the
    lock; a caller that needs it held asks this and refuses otherwise."""
    import threading
    path = Path(os.path.realpath(Path(root) / DELETION_LOCK))
    try:
        now = os.stat(path)
    except OSError:
        return False
    for hold in _HELD.get():
        if not (hold.active and hold.pid == os.getpid() and hold.thread == threading.get_ident()
                and hold.path == str(path) and (not exclusive or hold.exclusive)):
            continue
        try:
            opened = os.fstat(hold.fd)
        except OSError:
            continue
        if (opened.st_dev, opened.st_ino) == (hold.device, hold.inode) == (now.st_dev, now.st_ino):
            return True
    return False



IDENTIFIER = "kennung"   # <store>/deletion_identifier/kennung: the deletion identifier (ADR-079 amendment K2, E-3)
IDENTIFIER_DIRECTORY = "deletion_identifier"   # its own folder, beside the journal (deletions/), never in it
_IDENTIFIER = re.compile(r"[0-9a-f]{32}")


def deletion_identity(root) -> tuple[str, int, int]:
    """The identity of the deletion identifier now: (identifier, device, inode of its file). Read while the
    caller holds the deletion lock (shared or exclusive). An operation keeps it from before its first read and
    compares the whole identity later: every deletion writes a new random identifier through a new file, so any
    deletion meanwhile changes it. The identifier is never computed from anything, so none ever comes back.

    A missing or invalid identifier stops every operation (``ScopeError``, #192 5.1): it is never made here,
    under a shared lock. A new one is written only under the exclusive lock: when the store is first created
    (``initialize_deletion_identity``), by every deletion and every ``purge-derived`` that continues one, and by
    ``originals verify --repair`` (after a restore, after a loss, and once for a store made before K2)."""
    path = Path(root) / IDENTIFIER_DIRECTORY / IDENTIFIER
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        raise ScopeError("this store has no deletion identifier; nothing is put out and no model run is recorded "
                         "until 'originals verify --repair' writes one") from None
    except OSError as error:
        raise ScopeError(f"the deletion identifier cannot be read ({error.strerror}); run "
                         "'originals verify --repair'") from None
    try:
        info = os.fstat(fd)
        value = os.read(fd, 64).decode("ascii", "replace").strip()
    finally:
        os.close(fd)
    if not stat.S_ISREG(info.st_mode) or not _IDENTIFIER.fullmatch(value):
        raise ScopeError("the deletion identifier is not valid; nothing is put out and no model run is recorded "
                         "until 'originals verify --repair' or 'originals purge-derived' writes a new one")
    return value, info.st_dev, info.st_ino


def initialize_deletion_identity(root) -> bool:
    """The first identifier of a store that is being created (its root did not exist before): written under the
    exclusive deletion lock, and only if none stands there (it never replaces one). Returns whether it wrote one.
    A store that exists without an identifier is not initialised here; that is a loss or a store made before
    K2, and only ``originals verify --repair`` writes one then."""
    directory = Path(root) / IDENTIFIER_DIRECTORY
    if (directory / IDENTIFIER).exists():
        return False
    with deletion_lock(root, exclusive=True):
        if (directory / IDENTIFIER).exists():
            return False
        _create_identifier(directory)
        return True


def deletions_open(root) -> bool:
    """Whether a deletion of this store is pending in its journal (an entry that cannot be read counts as one:
    fail closed). Read under the deletion lock; no output starts and none is released while one is open."""
    directory = Path(root) / "deletions"
    if directory.is_symlink():
        return True
    if not directory.is_dir():
        return False
    return any(path.suffix == ".json" and not path.name.startswith(".") for path in directory.iterdir())


def _create_identifier(directory: Path) -> None:
    """Create a first identifier: a new file linked to the name only if none stands there (another reader may
    create one at the same moment; then that one counts)."""
    import secrets
    if directory.is_symlink():
        raise ScopeError("the folder of the deletion identifier must not be a symbolic link")
    for folder in new_folders(directory):
        folder.mkdir(mode=0o700, exist_ok=True)
    temp = directory / f".{IDENTIFIER}.{secrets.token_hex(16)}.neu"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(secrets.token_hex(16) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, directory / IDENTIFIER)
        except FileExistsError:
            pass
        fsync_directory(directory)
    finally:
        temp.unlink(missing_ok=True)


def renew_deletion_identity(root, identifier: str | None = None) -> str:
    """Write a new deletion identifier (``identifier`` if given, a new random one otherwise) through a new file;
    only under the exclusive deletion lock, before the first deleting step of a deletion. Returns it."""
    import secrets
    identifier = identifier or secrets.token_hex(16)
    if not _IDENTIFIER.fullmatch(identifier):
        raise ScopeError("a deletion identifier is 32 hexadecimal characters")
    directory = Path(root) / IDENTIFIER_DIRECTORY
    if directory.is_symlink():
        raise ScopeError("the folder of the deletion identifier must not be a symbolic link")
    for folder in new_folders(directory):
        folder.mkdir(mode=0o700, exist_ok=True)
    temp = directory / f".{IDENTIFIER}.{secrets.token_hex(16)}.neu"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as handle:
            handle.write(identifier + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, directory / IDENTIFIER)
        fsync_directory(directory)
    finally:
        temp.unlink(missing_ok=True)
    return identifier


def read_protection(directory: Path) -> str | None:
    """The protection level a workspace's manifest states *now*; None if it is missing, unknown or the
    manifest cannot be read or does not match its directory (fail closed). Read anew at every call."""
    try:
        return WorkspaceRegistry._load(Path(directory)).protection
    except (ScopeError, OSError, ValueError):
        return None


LOCAL_RUNTIMES = "local_model_runtimes"   # manifest key: model runtimes the operator registered as local (ADR-079)


def read_local_runtimes(directory: Path) -> tuple[dict, ...]:
    """The local model runtimes the workspace's manifest registers *now*: runtime, model, checksum of the model
    file, base URL or Unix socket, who and when. () if none, or if the manifest cannot be read or does not
    match its directory: then nothing counts as local (fail closed). Read anew at every call."""
    try:
        WorkspaceRegistry._load(Path(directory))
        entries = json.loads((Path(directory) / MANIFEST).read_text()).get(LOCAL_RUNTIMES, [])
    except (ScopeError, OSError, ValueError):
        return ()
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        return ()
    return tuple(entries)


class ScopeError(Exception):
    """Invalid, unknown or mismatching scope (safe message, no paths)."""


def private(workspace_id: str) -> str:
    if not _WORKSPACE_ID.match(workspace_id or ""):
        raise ScopeError("invalid workspace id")
    return f"private:{workspace_id}"


def validate(scope) -> str:
    """Return ``scope`` if it is PUBLIC or a well-formed private scope; raise otherwise."""
    if scope == PUBLIC:
        return scope
    if isinstance(scope, str) and scope.startswith("private:") and _WORKSPACE_ID.match(scope[8:]):
        return scope
    raise ScopeError("missing or invalid scope")


def is_private(scope: str) -> bool:
    return isinstance(scope, str) and scope.startswith("private:")


@dataclass(frozen=True)
class Workspace:
    workspace_id: str
    label: str
    created_by: str
    created_at: str
    purpose: str
    protection: str | None = None   # None: not set or unknown -> nothing leaves the workspace

    @property
    def scope(self) -> str:
        return private(self.workspace_id)


class WorkspaceRegistry:
    """Workspaces of one store, created only by an explicit operator command."""

    def __init__(self, root):
        self.root = Path(root)
        self.directory = self.root / "workspaces"

    def path(self, workspace_id: str) -> Path:
        private(workspace_id)  # validates; the path is derived only from validated hex
        return self.directory / workspace_id

    @staticmethod
    def _load(directory: Path) -> Workspace:
        if directory.is_symlink() or not directory.is_dir():
            raise ScopeError("workspace directory is missing or a symbolic link")
        manifest = directory / MANIFEST
        if manifest.is_symlink() or not manifest.is_file():
            raise ScopeError("workspace manifest is missing")
        try:
            data = json.loads(manifest.read_text())
            level = data.get("protection")
            workspace = Workspace(data["workspace_id"], data["label"], data["created_by"],
                                  data["created_at"], data["purpose"],
                                  level if isinstance(level, str) and level in PROTECTION_LEVELS else None)
        except (OSError, ValueError, KeyError, TypeError):
            raise ScopeError("workspace manifest is unreadable") from None
        if (data.get("format") != MANIFEST_FORMAT or workspace.workspace_id != directory.name
                or data.get("scope") != private(directory.name)):
            raise ScopeError("workspace manifest does not match its directory")
        return workspace

    def list(self) -> tuple[list[Workspace], list[str]]:
        """(valid workspaces, names of directories that are not valid workspaces)."""
        valid, invalid = [], []
        if self.directory.is_dir() and not self.directory.is_symlink():
            for entry in sorted(self.directory.iterdir()):
                try:
                    if not _WORKSPACE_ID.match(entry.name):
                        raise ScopeError("not a workspace id")
                    valid.append(self._load(entry))
                except ScopeError:
                    invalid.append(entry.name)
        return sorted(valid, key=lambda w: w.label), invalid

    def resolve(self, reference: str) -> Workspace:
        """Exact label, or a unique prefix of at least 6 characters of the workspace id."""
        reference = (reference or "").strip()
        if not (_LABEL.match(reference) or re.fullmatch(r"[0-9a-f]{6,32}", reference)):
            raise ScopeError("invalid workspace reference")
        workspaces, _ = self.list()
        matches = [w for w in workspaces if w.label == reference]
        if not matches and re.fullmatch(r"[0-9a-f]{6,32}", reference):
            matches = [w for w in workspaces if w.workspace_id.startswith(reference)]
        if not matches:
            raise ScopeError("no such workspace; create it with 'workspace create'")
        if len(matches) > 1:
            raise ScopeError("workspace reference is ambiguous")
        return matches[0]

    def register_local_runtime(self, reference: str, *, base_url: str, runtime: str, model: str, actor: str,
                               model_digest: str = "") -> dict:
        """Register a model runtime on this machine for a workspace (ADR-079, sections 5 and 10): the address
        it listens on (a literal loopback address), the name of its process as the system shows it
        (``ollama``, ``llama-server``), the model it serves and, where known, the checksum of the model file.
        Recorded in the manifest with who and when; an entry for the same address replaces the earlier one.

        This is the operator's statement. It makes an endpoint a candidate for the class "local"; before every
        request the guard of the model adapter still checks the connected address, the process at the port
        and the model. It is no proof that the runtime sends nothing on."""
        from urllib.parse import urlsplit
        import ipaddress
        parts = urlsplit((base_url or "").strip())
        try:
            literal = ipaddress.ip_address((parts.hostname or "").strip("[]")).is_loopback
            port = parts.port
        except ValueError:
            literal, port = False, None
        if parts.scheme not in ("http", "https") or not literal or not port or parts.username or parts.query \
                or parts.fragment:
            raise ScopeError("a local model runtime is registered with its literal loopback address and port, "
                             "e.g. http://127.0.0.1:11434/v1 (a host name, also localhost, is not enough)")
        for name, value, limit in (("runtime", runtime, 80), ("model", model, 200), ("actor", actor, 200)):
            if not (value or "").strip() or len(value) > limit or any(ord(c) < 32 for c in value):
                raise ScopeError(f"{name} is required (one line of at most {limit} characters)")
        digest = (model_digest or "").strip().lower().removeprefix("sha256:")
        if digest and (len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)):
            raise ScopeError("the checksum of the model file is a SHA-256 (64 hexadecimal characters)")
        entry = {"base_url": base_url.strip().rstrip("/"), "runtime": runtime.strip(), "model": model.strip(),
                 "model_digest": digest, "registered_by": actor.strip(),
                 "registered_at": datetime.now(timezone.utc).isoformat()}
        directory = self.path(self.resolve(reference).workspace_id)
        with _locked(directory / LOCK):
            self._load(directory)
            data = json.loads((directory / MANIFEST).read_text())
            kept = [e for e in data.get(LOCAL_RUNTIMES, []) if isinstance(e, dict)
                    and e.get("base_url") != entry["base_url"]]
            data[LOCAL_RUNTIMES] = kept + [entry]
            self._write_manifest(directory, data)
        return entry

    def set_protection(self, reference: str, level: str, *, actor: str) -> Workspace:
        """Set the protection level of a workspace: the operator's explicit decision, recorded with who and
        when. A known level can only be made stricter; an unknown one may be set to any level.

        Changes are serialized across processes with an exclusive lock on the workspace's lock file; the
        manifest is read again *inside* the lock, so a stricter level set meanwhile is never overwritten
        and no history entry is lost. Readers see either the old or the new manifest (atomic replace)."""
        if level not in PROTECTION_LEVELS:
            raise ScopeError(f"protection level must be one of {', '.join(PROTECTION_LEVELS)}")
        if not (actor or "").strip():
            raise ScopeError("actor is required")
        directory = self.path(self.resolve(reference).workspace_id)
        with _locked(directory / LOCK):
            workspace = self._load(directory)  # the current state, read under the lock
            data = json.loads((directory / MANIFEST).read_text())
            current = workspace.protection
            if current == level:
                return workspace
            if current is not None and PROTECTION_LEVELS.index(level) < PROTECTION_LEVELS.index(current):
                raise ScopeError(f"the protection level can only be made stricter ({current} -> {level} refused)")
            data["protection"] = level
            data.setdefault("protection_history", []).append(
                {"level": level, "before": current, "at": datetime.now(timezone.utc).isoformat(),
                 "actor": actor.strip()})
            self._write_manifest(directory, data)
            return self._load(directory)

    @staticmethod
    def _write_manifest(directory: Path, data: dict) -> None:
        temp = directory / f".{MANIFEST}.{uuid.uuid4().hex}.tmp"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as handle:
            handle.write(json.dumps(data, indent=2, sort_keys=True))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, directory / MANIFEST)
        fsync_directory(directory)       # a level made stricter survives a power failure too (B-25)

    def create(self, label: str, *, actor: str, purpose: str, protection: str | None = None) -> Workspace:
        from open_intelligence.data.original_store import CREATE_ONLY, OriginalStore
        if not _LABEL.match(label or ""):
            raise ScopeError("label: 1-64 letters, digits, '.', '_' or '-', starting with a letter or digit")
        if not (actor or "").strip():
            raise ScopeError("actor is required")
        for path in (self.root, self.directory):
            if path.is_symlink():
                raise ScopeError("store paths must not be symbolic links")
        if any(w.label == label for w in self.list()[0]):
            raise ScopeError("a workspace with this label already exists")
        if protection is not None and protection not in PROTECTION_LEVELS:
            raise ScopeError(f"protection level must be one of {', '.join(PROTECTION_LEVELS)}")
        workspace = Workspace(uuid.uuid4().hex, label, actor.strip(),
                              datetime.now(timezone.utc).isoformat(), purpose, protection)
        new_store = not self.root.exists()
        for folder in new_folders(self.directory):
            folder.mkdir(mode=0o700, exist_ok=True)
        if new_store:                  # the store is created now: its first deletion identifier (E-3, #192 5.1)
            initialize_deletion_identity(self.root)
        directory = self.path(workspace.workspace_id)
        directory.mkdir(mode=0o700)
        manifest = {"format": MANIFEST_FORMAT, "workspace_id": workspace.workspace_id,
                    "scope": workspace.scope, "label": label, "created_by": workspace.created_by,
                    "created_at": workspace.created_at, "purpose": purpose}
        if protection is not None:
            manifest["protection"] = protection
            manifest["protection_history"] = [{"level": protection, "before": None, "at": workspace.created_at,
                                               "actor": workspace.created_by}]
        self._write_manifest(directory, manifest)
        OriginalStore(directory, scope=workspace.scope, rules=CREATE_ONLY).initialize()  # records the partition's scope
        return workspace


_TOKEN = object()


class ScopeContext:
    """Trusted execution context: which partition is written and which may be read."""

    def __init__(self, token, root: Path, scope: str, directory: Path, label: str,
                 public_providers: frozenset[str], rules):
        if token is not _TOKEN:
            raise ScopeError("use ScopeContext.public or ScopeContext.workspace")
        self.root, self.scope, self.directory, self.label = root, validate(scope), directory, label
        self.public_providers = frozenset(public_providers)
        self.rules = rules  # the sources' current rules (original_store.SourceRules), applied by every store

    @classmethod
    def public(cls, root, *, rules, public_providers=frozenset()) -> "ScopeContext":
        root = Path(root)
        return cls(_TOKEN, root, PUBLIC, root, "public", public_providers, rules)

    @classmethod
    def workspace(cls, root, reference: str, *, rules, public_providers=frozenset()) -> "ScopeContext":
        root = Path(root)
        registry = WorkspaceRegistry(root)
        workspace = registry.resolve(reference)
        return cls(_TOKEN, root, workspace.scope, registry.path(workspace.workspace_id),
                   f"workspace {workspace.label} ({workspace.workspace_id[:8]})", public_providers, rules)

    @property
    def is_private(self) -> bool:
        return is_private(self.scope)

    @property
    def protection(self) -> str | None:
        """The protection level now, never cached: a level made stricter while a command or background job
        runs applies to its next way out. None: not set, unknown or unreadable (nothing may leave)."""
        return PUBLIC_PROTECTION if self.scope == PUBLIC else read_protection(self.directory)

    @property
    def graph_path(self) -> Path:
        return self.directory / "graph.sqlite3"

    @property
    def analyses_dir(self) -> Path:
        return self.directory / "analyses"

    def originals(self, **options):
        """The original store of this context's own partition (read and write)."""
        from open_intelligence.data.original_store import OriginalStore
        return OriginalStore(self.directory, scope=self.scope, rules=self.rules,
                             public_providers=self.public_providers if self.scope == PUBLIC else frozenset(),
                             **options)

    def document_index(self):
        """The document index (derived search data) of this context's own partition. Callers ask the context
        for it, never for its file: the storage behind it may change (docs/plan.md, step D)."""
        from open_intelligence.documents.index import DocumentIndex
        return DocumentIndex(self.directory, scope=self.scope)

    def shares_received(self, uids=None) -> list[tuple]:
        """(sharing workspace, share record) of every share another workspace addressed to this one
        (``data.shares``; C2.1): the records only, no content. Nothing for the public area, which is no
        target of a share. Read anew at every call. With ``uids`` only those shares, asked by their key."""
        if not self.is_private:
            return []
        from open_intelligence.data import shares
        return shares.addressed_to(self.root, self.scope.split(":", 1)[1], uids)

    def claim_index(self):
        """The claim index (derived search data over usable claims, C1.4) of this context's own partition."""
        from open_intelligence.data.claim_index import ClaimIndex
        return ClaimIndex(self.directory, scope=self.scope)

    def readable_document_indexes(self) -> list:
        """(scope, document index) this context may search, own partition first; a workspace also reads PUBLIC."""
        from open_intelligence.documents.index import DocumentIndex
        indexes = [(self.scope, self.document_index())]
        if self.is_private:
            indexes.append((PUBLIC, DocumentIndex(self.root, scope=PUBLIC)))
        return indexes

    def readable(self):
        """Original stores this context may read, own partition first; a workspace also reads PUBLIC."""
        from open_intelligence.data.original_store import OriginalStore
        stores = [self.originals()]
        if self.is_private:
            stores.append(OriginalStore(self.root, scope=PUBLIC, rules=self.rules))
        return stores

    def blocked_originals(self) -> frozenset[str]:
        """SHA-256 of the originals blocked for this scope in the knowledge layer: its own blocks and, for a
        workspace, those of the public area it reads (``data.blocks``, the one place that reads them for every
        module): all of them, for whoever lists or searches the holdings. Unreadable block data raises (fail
        closed)."""
        from open_intelligence.data import blocks
        return blocks.blocked_originals(self)

    def blocked_among(self, sha256s) -> frozenset[str]:
        """Which of these originals are blocked for this scope, asked by their key (``data.blocks``): the
        effort follows the number asked for, not the holdings. Unreadable block data raises (fail closed)."""
        from open_intelligence.data import blocks
        return blocks.blocked_among(self, sha256s)

    def original_blocked(self, sha256: str) -> bool:
        """Whether this one original is blocked for this scope: the single check of whoever shows or reads an
        original (``blocked_among`` for one)."""
        return sha256 in self.blocked_among([sha256])

    def permitted_copies(self, sha256: str, operations, *, authority) -> list[tuple]:
        """(store, retrieval) of every stored copy of these bytes through which this scope may do
        ``operations`` now: the copies of each partition it reads in which **every** copy of the bytes
        permits them.

        Within a partition the strictest copy decides (ADR-036: what is derived from the bytes must not
        weaken a restriction of any contributor), so one permitting copy beside a forbidding one is not
        enough. Partitions are decided separately (ADR-059: captures of identical bytes keep their own
        origin and restrictions; docs/documents.md): a workspace's own copies and the public area's are
        different acquisitions, and a partition whose every copy permits may be read.

        Raises ``StoreError``: ``not_found`` if no readable partition stores the bytes; the refusal of the
        copy that forbids (``restricted`` …) if they are stored but no partition permits; the error of a
        store that could not be read if that left the answer open (the caller cannot check now)."""
        from open_intelligence.data.original_store import StoreError
        permitted, refusal, unreadable = [], None, None
        for store in self.readable():
            if not store.exists():
                continue
            try:
                copies = store.list(authority=authority, sha256=sha256)
            except StoreError as error:
                unreadable = error
                continue
            try:
                self.copies_permit(store, copies, operations, authority=authority)
            except StoreError as error:
                refusal = error
                continue
            permitted += [(store, retrieval) for retrieval in copies]
        if permitted:
            return permitted
        if unreadable is not None:
            raise unreadable
        if refusal is not None:
            raise refusal
        raise StoreError("not_found", "no stored original with this SHA-256 in a readable partition")

    def may_show(self, sha256: str, operations, *, authority) -> bool:
        """Whether anything of (or about) the original with these bytes may be shown in this scope now: it is not
        blocked in the knowledge layer (here or in the public area) and a partition this scope reads stores it
        with every copy permitting ``operations`` (``permitted_copies``). The one answer for free texts that hang
        on an original (notes of relationships, reasons of removals). Fail closed: whatever cannot be established
        (not stored any more, block data or a store unreadable) is False."""
        return self.show_state(sha256, operations, authority=authority) == "ok"

    def refusal(self, sha256: str, error) -> tuple[str, str]:
        """What a refusal of ``permitted_copies`` for this original means (#207, Paket 3): ``("withdrawn", detail)``
        only for a **proven** withdrawal, which callers may record for good; ``("unavailable", detail)`` for
        everything else, which hides and decides nothing. Proven are a refusal by a copy's source rules
        (``WITHDRAWAL_CODES``) and an original that no readable partition stores, where the journal of deletions
        and every readable partition proves that it does not store it (``OriginalStore.absence_proven``; an entry
        of the journal of deletions for a partition read here lets left-over object files count as left over). Damaged metadata, a missing or newly created empty index and a store that
        cannot be read prove nothing."""
        if error.code in WITHDRAWAL_CODES:
            return "withdrawn", f"not permitted any more ({error.code})"
        if error.code == "not_found":
            stores = self.readable()
            recorded = self.deletion_recorded(sha256, {store.scope for store in stores})
            if all(store.absence_proven(sha256, deletion_recorded=recorded) for store in stores):
                return "withdrawn", "the original was deleted here" if recorded else "the original is no longer stored here"
            return "unavailable", "the original is not found here, and the stores do not prove that it is gone"
        return "unavailable", f"original store not checkable ({error.code})"

    def deletion_recorded(self, sha256: str, scopes_read) -> bool:
        """Whether the journal of deletions (``<root>/deletions``, written by ``acquisition/deletion.py`` before
        anything is deleted) names a deletion of this original in one of ``scopes_read`` (a deletion in another
        workspace says nothing about the copies here). A journal or an entry that cannot be read proves
        nothing."""
        import json
        directory = self.root / "deletions"
        try:
            if directory.is_symlink() or not directory.is_dir():
                return False
            for path in directory.glob("*.json"):
                if path.is_symlink() or not path.is_file():
                    continue
                try:
                    entry = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if isinstance(entry, dict) and entry.get("sha256") == sha256 and entry.get("scope") in scopes_read:
                    return True
        except OSError:
            return False
        return False

    def show_state(self, sha256: str, operations, *, authority) -> str:
        """Why ``may_show`` answers as it does: ``ok``; ``blocked`` (in the knowledge layer, here or in the
        public area); ``withdrawn`` (proven: not stored any more, or a copy's rules do not permit ``operations``;
        ``refusal`` says what counts as proof; this stays so until someone changes it); ``unavailable`` (block data or a store cannot be read now: the
        answer is open, nothing may be shown meanwhile, and nothing is to be decided or discarded on it)."""
        return self.show_states([sha256], operations, authority=authority)[sha256]

    def show_states(self, sha256s, operations, *, authority) -> dict[str, str]:
        """``show_state`` of each of these originals, with one question to the block data for all of them
        (``blocked_among``): the effort follows the number asked for, not the holdings. Block data that cannot be
        read leaves every answer open (``unavailable``), as for one."""
        import sqlite3
        from open_intelligence.data.original_store import StoreError
        wanted = list(dict.fromkeys(sha256s))
        try:
            blocked = self.blocked_among(wanted)
        except StoreError as error:
            return {sha256: self.refusal(sha256, error)[0] for sha256 in wanted}
        except (OSError, sqlite3.Error):
            return dict.fromkeys(wanted, "unavailable")
        states = {}
        for sha256 in wanted:
            if sha256 in blocked:
                states[sha256] = "blocked"
                continue
            try:
                self.permitted_copies(sha256, operations, authority=authority)
            except StoreError as error:
                states[sha256] = self.refusal(sha256, error)[0]
            except (OSError, sqlite3.Error):
                states[sha256] = "unavailable"
            else:
                states[sha256] = "ok"
        return states

    @staticmethod
    def copies_permit(store, copies, operations, *, authority, configured: bool = False) -> None:
        """Raise the refusal of the first of ``copies`` (every stored copy of the same bytes in ``store``'s
        partition) that does not permit ``operations`` now: within a partition the strictest copy decides
        (ADR-036). ``configured``: also refuse a copy whose source has no current rules configured. The one
        rule for every reader that decides over copies: ``permitted_copies``, the search and the review."""
        for retrieval in copies:
            for operation in operations:
                store.check(retrieval, operation, authority=authority, configured=configured)

    def disclosure(self, sha256: str, *, authority):
        """Whether the original with this SHA-256 may be passed on in full (``original_store.Disclosure``),
        over every copy of it in a readable partition: a ban on any copy holds for all; it is passed on
        in full if any copy comes from an official source and none is barred."""
        from open_intelligence.data.original_store import Disclosure, StoreError
        found = [self.rules.disclosure(r) for store in self.readable() if store.exists()
                 for r in store.list(authority=authority, sha256=sha256)]
        if not found:
            raise StoreError("not_found", "no stored original with this SHA-256 in a readable partition")
        barred = next((d for d in found if d.barred), None)
        if barred:
            return barred
        return next((d for d in found if d.full), Disclosure(False, False, found[0].reason))

    def holds(self, retrieval_id: str, *, authority) -> bool:
        """Whether the retrieval is still stored in a partition this context may read. The one check every
        write of derived content makes under the shared deletion lock before it commits (#163)."""
        from open_intelligence.data.original_store import StoreError
        try:
            self.find_original(retrieval_id, authority=authority)
            return True
        except StoreError as error:
            if error.code == "unclassified":  # stored, though not readable here
                return True
            if error.code in ("not_found", "missing_store"):
                return False
            raise

    def find_original(self, retrieval_id: str, *, authority):
        """(store, retrieval) for an id in a readable partition; never another workspace."""
        from open_intelligence.data.original_store import StoreError
        found, unclassified = [], None
        for store in self.readable():
            try:
                found.append((store, store.resolve(retrieval_id, authority=authority)))
            except StoreError as error:
                if error.code == "ambiguous_id":
                    raise
                if error.code == "unclassified":
                    unclassified = error
                elif error.code not in ("not_found", "missing_store"):
                    raise
        if len(found) > 1:
            raise StoreError("ambiguous_id", "id prefix matches retrievals in this workspace and in public")
        if found:
            return found[0]
        raise unclassified or StoreError("not_found", f"no stored retrieval with this id in {self.label}"
                                         + (" or public" if self.is_private else ""))

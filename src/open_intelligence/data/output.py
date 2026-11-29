"""The one way files and responses leave a workspace (ADR-079, sections 6 and 7): staged in the store, decided
at the last moment, moved only as what the decision named.

    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text(page)          # the caller writes into the staging only
        record = stage.release(authority, subject, Output.THIRD_PARTY, purpose, target)

``release`` closes the staging, hashes every file through the opened staging directory, asks
``protection.decide_output`` (which asks the subject for its facts now), hashes again, redeems the permit and
moves. Nothing of the content lies in the target directory, or on the target's file system, before that last
decision. A caller never holds a permit for files: it is issued and used here.

- **Same file system:** one rename of the staged directory (or one link of the staged file) into the opened
  target directory. **Another file system:** a copy from the opened staged files into a hidden directory next
  to the target, hashed while it is copied, then the rename. An interrupted copy leaves that hidden directory;
  it is recorded in the store with the operation's id and removed by the next output (``sweep``), never
  anything else.
- **Targets:** resolved once; a target inside the store, an existing file, a non-empty directory or a target
  whose directory changed since it was resolved is refused. Nothing existing is overwritten.
- **Parallel outputs:** each has its own staging under an exclusive lock; outputs into the same target wait for
  each other, and the second finds the target taken.
- **Cleaning up:** a staging whose lock can be taken belongs to a process that ended and is removed; one whose
  lock is held belongs to a running output and is left alone.

Limits: once content is moved it cannot be taken back; a block, a revocation or a stricter level after the
last decision applies to the next output. A process of the same user that changes a staged file between the
second hashing and the rename is not prevented (it could change the target afterwards as well).
"""

from __future__ import annotations

from contextlib import contextmanager
import errno
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import stat
import uuid

from open_intelligence.data import protection
from open_intelligence.data.protection import Output, refused

STAGING = "ausgaben"          # <store>/ausgaben/<uid>/: inside the store, never in the system's temporary directory
_CHUNK = 1024 * 1024
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIRECTORY = getattr(os, "O_DIRECTORY", 0)


def _root(ctx) -> Path:
    root = Path(ctx.root) / STAGING
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _hash_fd(fd: int) -> tuple[str, int]:
    digest, size = hashlib.sha256(), 0
    os.lseek(fd, 0, os.SEEK_SET)
    while chunk := os.read(fd, _CHUNK):
        digest.update(chunk)
        size += len(chunk)
    return digest.hexdigest(), size


def _tree(directory_fd: int, prefix: str = "") -> list[tuple[str, str, int]]:
    """(relative path, SHA-256, bytes) of every file below the opened directory. Only directories and regular
    files with one name are allowed: no symbolic link, no hard link, no device."""
    found = []
    for name in sorted(os.listdir(directory_fd)):
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        path = f"{prefix}{name}"
        if stat.S_ISDIR(info.st_mode):
            child = os.open(name, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=directory_fd)
            try:
                found += _tree(child, path + "/")
            finally:
                os.close(child)
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            fd = os.open(name, os.O_RDONLY | _NOFOLLOW, dir_fd=directory_fd)
            try:
                found.append((path, *_hash_fd(fd)))
            finally:
                os.close(fd)
        else:
            raise refused(f"the staged output holds something that is no plain file ({path})")
    return found


class Staging:
    """One output being prepared: a directory in the store, exclusively locked while its process lives."""

    def __init__(self, ctx):
        self.ctx, self.uid = ctx, uuid.uuid4().hex
        root = _root(ctx)
        pending = root / f".{self.uid}.lock.neu"
        self._lock = os.open(pending, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        fcntl.flock(self._lock, fcntl.LOCK_EX)
        os.rename(pending, root / f"{self.uid}.lock")   # visible to ``sweep`` only once it is held
        self.directory = root / self.uid
        self.directory.mkdir(mode=0o700)
        self.path = self.directory / "inhalt"   # becomes the target directory: readable like any folder made there
        self.path.mkdir(mode=0o755)
        self.released = False

    # -- the target ---------------------------------------------------------------------------------

    def _resolve(self, target, single: bool) -> tuple[Path, str, tuple[int, int]]:
        """(resolved directory, name, its device and inode) of the target, or a refusal."""
        target = Path(target)
        if not target.name or target.name in (".", ".."):
            raise refused("an output needs a target with a name")
        parent = Path(os.path.realpath(target.parent))
        resolved = parent / target.name
        store = Path(os.path.realpath(self.ctx.root))
        if resolved == store or store in resolved.parents:
            raise refused("the target of an output must lie outside the store")
        if not parent.is_dir():
            raise refused(f"the folder {parent} for the output does not exist")
        if os.path.lexists(resolved):
            if single or resolved.is_symlink() or not resolved.is_dir() or any(resolved.iterdir()):
                raise refused(f"{resolved} exists; an output overwrites nothing (give a new name"
                              + ("" if single else " or an empty folder") + ")")
        info = os.stat(parent)
        return parent, target.name, (info.st_dev, info.st_ino)

    @contextmanager
    def _target_lock(self, resolved: Path):
        """Outputs into the same resolved target run one after the other."""
        path = _root(self.ctx) / f".ziel-{hashlib.sha256(str(resolved).encode()).hexdigest()[:32]}.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            # The lock only puts outputs into one target in an order; that nothing is overwritten rests on the
            # placing itself (a link or a rename that fails on an existing name). So its file can go at once.
            path.unlink(missing_ok=True)
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    # -- release ------------------------------------------------------------------------------------

    def release(self, authority, subject, way: Output, purpose: str, target, *, single: str | None = None) -> dict:
        """Decide now and move the staged content to ``target``; raises ``StoreError("protection", …)`` and
        moves nothing otherwise. ``single``: the name of the one staged file that becomes the file ``target``
        (default: the staged directory becomes the directory ``target``). Returns the record of the decision
        with the files moved."""
        if self.released:
            raise refused("this staging was released already")
        parent, name, identity = self._resolve(target, single is not None)
        resolved = parent / name
        with self._target_lock(resolved):
            parent, name, identity = self._resolve(target, single is not None)   # again, now that we hold the target
            stage_fd = os.open(self.path, os.O_RDONLY | _DIRECTORY | _NOFOLLOW)
            permit = None
            try:
                files = _tree(stage_fd)
                if single is not None and [path for path, _, _ in files] != [single]:
                    raise refused("a single-file output stages exactly that one file")
                if not files:
                    raise refused("nothing was staged")
                permit = protection.decide_output(self.ctx, authority, subject, way, purpose, files=files,
                                                  target=str(resolved), operation=self.uid)
                # the files are hashed again after the decision: what moves is what was decided
                again = _tree(stage_fd)
                protection.redeem(permit, ctx=self.ctx, authority=authority, way=way, operation=self.uid,
                                  content_sha256=protection.content_digest(again), target=str(resolved))
                self._move(stage_fd, parent, name, identity, permit, single)
            finally:
                protection.withdraw(permit)
                os.close(stage_fd)
        self.released = True
        self.discard()
        return {**permit.record(), "files": [{"path": path, "sha256": sha, "bytes": size}
                                             for path, sha, size in permit.files]}

    def _move(self, stage_fd: int, parent: Path, name: str, identity: tuple[int, int], permit, single) -> None:
        try:
            parent_fd = os.open(parent, os.O_RDONLY | _DIRECTORY | _NOFOLLOW)
        except OSError:
            raise refused(f"the folder {parent} for the output changed since it was checked") from None
        try:
            info = os.fstat(parent_fd)
            if (info.st_dev, info.st_ino) != identity or Path(os.path.realpath(parent)) != parent:
                raise refused(f"the folder {parent} for the output changed since it was checked")
            if info.st_dev == os.fstat(stage_fd).st_dev:
                if single is not None:
                    _place_file(stage_fd, single, parent_fd, name)
                else:
                    own_fd = os.open(self.directory, os.O_RDONLY | _DIRECTORY | _NOFOLLOW)
                    try:
                        _place_directory(own_fd, self.path.name, parent_fd, name)
                    finally:
                        os.close(own_fd)
            else:
                self._copy_across(stage_fd, parent, parent_fd, name, permit, single)
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)

    def _copy_across(self, stage_fd: int, parent: Path, parent_fd: int, name: str, permit, single) -> None:
        """Target on another file system: copy from the opened staged files into a hidden directory next to
        the target, hashing what is written, and rename it into place only if it is what the permit names."""
        hidden = f".{name}.unfertig-{self.uid}"
        (_root(self.ctx) / f"{self.uid}.ziel").write_text(str(parent / hidden), encoding="utf-8")   # for ``sweep``
        os.mkdir(hidden, 0o755, dir_fd=parent_fd)
        hidden_fd = os.open(hidden, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=parent_fd)
        try:
            copied = []
            for path, _, _ in permit.files:
                folder_fd, opened = hidden_fd, []
                for part in path.split("/")[:-1]:
                    try:
                        os.mkdir(part, 0o755, dir_fd=folder_fd)
                    except FileExistsError:
                        pass
                    folder_fd = os.open(part, os.O_RDONLY | _DIRECTORY | _NOFOLLOW, dir_fd=folder_fd)
                    opened.append(folder_fd)
                source = os.open(path, os.O_RDONLY | _NOFOLLOW, dir_fd=stage_fd)
                written = os.open(path.split("/")[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW,
                                  stat.S_IMODE(os.fstat(source).st_mode), dir_fd=folder_fd)
                try:
                    digest, size = hashlib.sha256(), 0
                    while chunk := os.read(source, _CHUNK):
                        digest.update(chunk)
                        size += len(chunk)
                        os.write(written, chunk)
                    os.fsync(written)
                    copied.append((path, digest.hexdigest(), size))
                finally:
                    os.close(source)
                    os.close(written)
                    for fd in opened:
                        os.close(fd)
            if protection.content_digest(copied) != permit.content_sha256:
                raise refused("a staged file changed after the decision; nothing was put out")
            if single is not None:
                _place_file(hidden_fd, single, parent_fd, name)
            else:
                _place_directory(parent_fd, hidden, parent_fd, name)
        except BaseException:
            shutil.rmtree(parent / hidden, ignore_errors=True)   # ours alone: named with this operation's id
            raise
        finally:
            os.close(hidden_fd)
        if single is not None:
            shutil.rmtree(parent / hidden, ignore_errors=True)
        (_root(self.ctx) / f"{self.uid}.ziel").unlink(missing_ok=True)

    def discard(self) -> None:
        """Remove the staging (also after a release, when only the emptied directory is left)."""
        root = _root(self.ctx)
        _make_removable(self.directory)
        shutil.rmtree(self.directory, ignore_errors=True)
        (root / f"{self.uid}.ziel").unlink(missing_ok=True)
        if self._lock is not None:
            (root / f"{self.uid}.lock").unlink(missing_ok=True)
            fcntl.flock(self._lock, fcntl.LOCK_UN)
            os.close(self._lock)
            self._lock = None


def _taken(error: OSError, name: str):
    if error.errno in (errno.EEXIST, errno.ENOTEMPTY, errno.ENOTDIR, errno.EISDIR):
        return refused(f"{name} appeared in the target folder meanwhile; an output overwrites nothing")
    return error


def _place_file(source_fd: int, source: str, parent_fd: int, name: str) -> None:
    """A link fails if the name exists (a rename would replace the file): nothing is overwritten."""
    try:
        os.link(source, name, src_dir_fd=source_fd, dst_dir_fd=parent_fd)
    except OSError as error:
        raise _taken(error, name) from None


def _place_directory(source_fd: int, source: str, parent_fd: int, name: str) -> None:
    """A rename of a directory succeeds only onto nothing or onto an empty directory."""
    try:
        os.rename(source, name, src_dir_fd=source_fd, dst_dir_fd=parent_fd)
    except OSError as error:
        raise _taken(error, name) from None


def _make_removable(directory: Path) -> None:
    for folder, _, _ in os.walk(directory):
        try:
            os.chmod(folder, 0o700)
        except OSError:
            pass


@contextmanager
def staging(ctx):
    """A staging for one output; whatever happens, nothing of it is left in the store afterwards. Stagings of
    processes that ended are removed first."""
    sweep(ctx)
    stage = Staging(ctx)
    try:
        yield stage
    finally:
        stage.discard()


def sweep(ctx) -> list[str]:
    """Remove what outputs of ended processes left behind: their stagings in the store and, where a copy
    onto another file system was interrupted, the hidden directory recorded for exactly that operation.
    A staging whose lock is held belongs to a running output and is not touched. Returns what was removed."""
    root, removed = _root(ctx), []
    for lock in sorted(root.glob("*.lock")):
        uid = lock.name[:-len(".lock")]
        try:
            fd = os.open(lock, os.O_RDWR | _NOFOLLOW)
        except OSError:
            continue
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                continue   # held: a running output
            record = root / f"{uid}.ziel"
            if record.is_file():
                hidden = Path(record.read_text(encoding="utf-8").strip())
                if hidden.name.endswith(f".unfertig-{uid}") and hidden.is_dir() and not hidden.is_symlink():
                    shutil.rmtree(hidden, ignore_errors=True)
                    removed.append(str(hidden))
                record.unlink(missing_ok=True)
            if (root / uid).is_dir():
                _make_removable(root / uid)
                shutil.rmtree(root / uid, ignore_errors=True)
                removed.append(str(root / uid))
            lock.unlink(missing_ok=True)
        finally:
            os.close(fd)
    return removed


def respond(ctx, authority, subject, way: Output, purpose: str, body: bytes) -> tuple[bytes, dict]:
    """Decide a response to the operator's browser (a download): the permit is bound to exactly these bytes,
    and the bytes returned are the ones that were decided. Nothing is written to disk."""
    if not isinstance(body, bytes):
        raise refused("a response is decided for its exact bytes")
    operation = uuid.uuid4().hex
    files = (("response", hashlib.sha256(body).hexdigest(), len(body)),)
    permit = protection.decide_output(ctx, authority, subject, way, purpose, files=files, target=None,
                                      operation=operation)
    try:
        protection.redeem(permit, ctx=ctx, authority=authority, way=way, operation=operation,
                          content_sha256=protection.content_digest(files), target=None)
    finally:
        protection.withdraw(permit)
    return body, permit.record()

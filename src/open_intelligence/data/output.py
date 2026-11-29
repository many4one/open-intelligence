"""The one way files and responses leave a workspace (ADR-079, sections 6 and 7): staged in the store, decided
at the last moment, moved only as what the decision named.

    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text(page)          # the caller writes into the staging only
        record = stage.release(authority, subject, Output.THIRD_PARTY, purpose, target)

``release`` does, in this order:

1. **Seal.** Every staged file is read through the opened staging directory and written into new files that
   only the writer created (``geprueft/``), hashed while it is copied. What the caller staged is not what
   moves: a file handle the caller forgot to close, or a late write into its staging, changes nothing that
   goes out. The sealed files are read-only until they are placed, and their identity (device, inode, size,
   times of last change) is recorded.
2. **Decide.** ``protection.decide_output`` is asked with the hashes of the sealed files; it asks the subject
   for its facts now.
3. **Verify and place.** The sealed directory is listed again and every file compared with its recorded
   identity; then the permit is redeemed and the content placed: on the same file system one rename of the
   sealed directory (or one link of the sealed file) into the opened target directory; on another file system a
   copy from the sealed files into a hidden directory next to the target, hashed while it is copied, then the
   rename.
4. **Verify once more.** After a rename the same files are compared with their recorded identity again; if one
   changed after all, the output is removed again and the release fails.

Nothing of the content lies in the target directory, or on the target's file system, before the decision. A
caller never holds a permit for files: it is issued and used here.

**What this rules out, and what it does not** (trust model, ADR-079 section 9):

- ruled out: the caller's own code changing, adding or removing staged files after the check (open handles,
  late writes, a second thread still writing): it writes to files that do not move;
- ruled out: a symbolic link, a hard link or anything but plain files and directories going out;
- detected, with the output refused or taken back: any change of a sealed file, of its name or of the list of
  sealed files between the check and the move, by whatever process (content, size, replacement by another
  file, permissions), since each changes the file's inode or its time of last change;
- not ruled out: a process of the same user (or root) that deliberately changes a sealed file in the instants
  between the last comparison and the rename and restores its times with a changed system clock; such a
  process can read the store and change the target afterwards as well. Foreign code in the same process can
  replace any function here. Both are outside the trust model.

**Targets.** Resolved once. A target inside the store, an existing file, a symbolic link or a non-empty
directory is refused. Nothing that holds content is ever replaced: a file is placed with a link, which fails
on an existing name; a directory is renamed onto an empty directory the writer created itself or found empty,
which fails if anything was put into it meanwhile (Linux and macOS alike). The target's directory is opened
once and compared with what was resolved, so a directory or a parent swapped after the check gets nothing.

**Parallel outputs.** Each has its own staging under an exclusive lock. Outputs into the same target are put
in an order by one of a fixed number of lock files (``TARGET_LOCKS``), chosen by the resolved target's path.
These files are created once and never removed, so every process locks the same file for the same target; two
different targets may share a lock file and then simply wait for each other.

**Cleaning up** (``sweep``). A staging whose lock can be taken belongs to a process that ended and is removed;
one whose lock is held belongs to a running output and is left alone. Of an interrupted copy onto another file
system the hidden directory is removed only if it is still the very directory the writer made (device and
inode as recorded in the store, reached without following a link, holding the operation's marker file).

Limits: once content is placed it cannot be taken back; a block, a revocation or a stricter level after the
last decision applies to the next output.
"""

from __future__ import annotations

from contextlib import contextmanager
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import uuid

from open_intelligence.data import protection
from open_intelligence.data.protection import Output, refused

STAGING = "ausgaben"          # <store>/ausgaben/<uid>/: inside the store, never in the system's temporary directory
TARGET_LOCKS = 64             # lock files for targets: created once, never removed
_CHUNK = 1024 * 1024
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
_READ_DIR = os.O_RDONLY | _DIRECTORY | _NOFOLLOW


def _root(ctx) -> Path:
    root = Path(ctx.root) / STAGING
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _identity(info: os.stat_result) -> tuple:
    """What changes whenever a file is written, replaced, linked or given other permissions."""
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_nlink,
            stat.S_IMODE(info.st_mode))


def _walk(directory_fd: int, prefix: str = ""):
    """(relative path, opened directory fd, name, stat) of everything below an opened directory, files and
    directories, without following links. The caller must not keep the fd beyond the iteration step."""
    for name in sorted(os.listdir(directory_fd)):
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        yield f"{prefix}{name}", directory_fd, name, info
        if stat.S_ISDIR(info.st_mode):
            child = os.open(name, _READ_DIR, dir_fd=directory_fd)
            try:
                yield from _walk(child, f"{prefix}{name}/")
            finally:
                os.close(child)


def _copy_tree(source_fd: int, target_fd: int, *, file_mode: int | None) -> list[tuple[str, str, int]]:
    """Copy the plain files and directories below ``source_fd`` into the (empty) opened directory
    ``target_fd``, creating every file anew and hashing what is written; (relative path, SHA-256, bytes).
    Anything that is no plain file with one name, or no directory, is refused. ``file_mode``: permissions of
    the new files (None: those of the source)."""
    copied = []
    for name in sorted(os.listdir(source_fd)):
        info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            os.mkdir(name, 0o755, dir_fd=target_fd)
            source_child = os.open(name, _READ_DIR, dir_fd=source_fd)
            target_child = os.open(name, _READ_DIR, dir_fd=target_fd)
            try:
                copied += [(f"{name}/{path}", sha, size)
                           for path, sha, size in _copy_tree(source_child, target_child, file_mode=file_mode)]
                os.fsync(target_child)
            finally:
                os.close(source_child)
                os.close(target_child)
        elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            source = os.open(name, os.O_RDONLY | _NOFOLLOW, dir_fd=source_fd)
            try:
                opened = os.fstat(source)
                if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
                    raise refused(f"the staged output holds something that is no plain file ({name})")
                mode = stat.S_IMODE(opened.st_mode) if file_mode is None else file_mode
                written = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600, dir_fd=target_fd)
                try:
                    digest, size = hashlib.sha256(), 0
                    while chunk := os.read(source, _CHUNK):
                        digest.update(chunk)
                        size += len(chunk)
                        os.write(written, chunk)
                    os.fchmod(written, mode)
                    os.fsync(written)
                finally:
                    os.close(written)
                copied.append((name, digest.hexdigest(), size))
            finally:
                os.close(source)
        else:
            raise refused(f"the staged output holds something that is no plain file ({name})")
    return copied


def _snapshot(directory_fd: int) -> dict[str, tuple]:
    """relative path -> identity of every file and directory below the opened directory (links refused)."""
    found = {}
    for path, _, _, info in _walk(directory_fd):
        if not (stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
            raise refused(f"the checked output holds something that is no plain file ({path})")
        found[path] = _identity(info) if stat.S_ISREG(info.st_mode) else ("directory", info.st_dev, info.st_ino)
    return found


def _remove_tree(parent_fd: int, name: str, expected: tuple[int, int] | None = None) -> bool:
    """Remove the directory ``name`` in the opened directory, reached without following a link, and only if it
    is the directory with device and inode ``expected`` (when given). True if it was removed."""
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError:
        return False
    if not stat.S_ISDIR(info.st_mode) or (expected is not None and (info.st_dev, info.st_ino) != tuple(expected)):
        return False
    fd = os.open(name, _READ_DIR, dir_fd=parent_fd)
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            return False
        for path, directory_fd, child, child_info in _walk(fd):   # make everything below removable
            if stat.S_ISDIR(child_info.st_mode):
                os.chmod(child, 0o700, dir_fd=directory_fd)
        os.fchmod(fd, 0o700)
    finally:
        os.close(fd)
    shutil.rmtree(name, dir_fd=parent_fd, ignore_errors=True)
    return True


class Staging:
    """One output being prepared: a directory in the store, exclusively locked while its process lives."""

    def __init__(self, ctx):
        self.ctx, self.uid = ctx, uuid.uuid4().hex
        root = _root(ctx)
        pending = root / f".{self.uid}.lock.neu"
        self._lock = os.open(pending, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
        self.directory = root / self.uid
        self.path = self.directory / "inhalt"           # what the caller writes into
        self.released = False
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX)
            os.rename(pending, root / f"{self.uid}.lock")   # visible to ``sweep`` only once it is held
            self.directory.mkdir(mode=0o700)
            self.path.mkdir(mode=0o700)
        except BaseException:
            pending.unlink(missing_ok=True)
            self.discard()
            raise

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
        """Outputs into the same resolved target run one after the other. The lock file is one of
        ``TARGET_LOCKS`` files that are created once and never removed or replaced: whoever locks for this
        target locks the same file. (A lock file that is removed after use lets a waiting process lock the
        removed file while the next one creates and locks a new one.)"""
        slot = int(hashlib.sha256(str(resolved).encode()).hexdigest(), 16) % TARGET_LOCKS
        fd = os.open(_root(self.ctx) / f".ziel-{slot:02d}.lock", os.O_RDWR | os.O_CREAT | _NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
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
            own_fd = os.open(self.directory, _READ_DIR)
            sealed_fd, permit = None, None
            try:
                # 1. seal: new files that only this writer created; the caller's files stay behind
                stage_fd = os.open(self.path.name, _READ_DIR, dir_fd=own_fd)
                try:
                    os.mkdir("geprueft", 0o700, dir_fd=own_fd)
                    sealed_fd = os.open("geprueft", _READ_DIR, dir_fd=own_fd)
                    files = _copy_tree(stage_fd, sealed_fd, file_mode=0o400)
                finally:
                    os.close(stage_fd)
                if single is not None and [path for path, _, _ in files] != [single]:
                    raise refused("a single-file output stages exactly that one file")
                if not files:
                    raise refused("nothing was staged")
                os.fsync(sealed_fd)
                sealed = _snapshot(sealed_fd)
                # 2. decide, for exactly these files
                permit = protection.decide_output(self.ctx, authority, subject, way, purpose, files=files,
                                                  target=str(resolved), operation=self.uid)
                # 3. the sealed files are still the ones that were hashed; then the permit is used and they move
                if _snapshot(sealed_fd) != sealed:
                    raise refused("a checked file changed after the decision; nothing was put out")
                protection.redeem(permit, ctx=self.ctx, authority=authority, way=way, operation=self.uid,
                                  content_sha256=protection.content_digest(files), target=str(resolved))
                self._move(own_fd, sealed_fd, sealed, parent, name, identity, permit, single)
                self.released = True
            finally:
                protection.withdraw(permit)
                if sealed_fd is not None:
                    os.close(sealed_fd)
                if not self.released:
                    _remove_tree(own_fd, "geprueft")     # a refused release leaves no sealed copy behind
                os.close(own_fd)
        self.discard()
        return {**permit.record(), "files": [{"path": path, "sha256": sha, "bytes": size}
                                             for path, sha, size in permit.files]}

    def _move(self, own_fd: int, sealed_fd: int, sealed: dict, parent: Path, name: str, identity: tuple[int, int],
              permit, single) -> None:
        try:
            parent_fd = os.open(parent, _READ_DIR)
        except OSError:
            raise refused(f"the folder {parent} for the output changed since it was checked") from None
        try:
            info = os.fstat(parent_fd)
            if (info.st_dev, info.st_ino) != identity or Path(os.path.realpath(parent)) != parent:
                raise refused(f"the folder {parent} for the output changed since it was checked")
            if info.st_dev != os.fstat(sealed_fd).st_dev:
                self._copy_across(sealed_fd, parent, parent_fd, name, permit, single)
            elif single is not None:
                _place_file(sealed_fd, single, parent_fd, name)
                now = os.stat(single, dir_fd=sealed_fd, follow_symlinks=False)
                was = sealed[single]                     # device, inode, size, mtime, ctime, names, mode
                if (now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns, stat.S_IMODE(now.st_mode), now.st_nlink) \
                        != (was[0], was[1], was[2], was[3], was[6], 2):      # the same file, with one more name
                    os.unlink(name, dir_fd=parent_fd)
                    raise refused("a checked file changed while it was put out; the output was removed again")
                os.chmod(name, 0o644, dir_fd=parent_fd)
            else:
                _place_directory(own_fd, "geprueft", parent_fd, name)
                if _snapshot(sealed_fd) != sealed:       # the opened directory is the one that now is the target
                    _remove_tree(parent_fd, name, (os.fstat(sealed_fd).st_dev, os.fstat(sealed_fd).st_ino))
                    raise refused("a checked file changed while it was put out; the output was removed again")
                _open_up(sealed_fd)
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)

    def _copy_across(self, sealed_fd: int, parent: Path, parent_fd: int, name: str, permit, single) -> None:
        """Target on another file system: copy from the sealed files into a hidden directory next to the
        target, hashing what is written, and rename it into place only if it is what the permit names."""
        hidden = f".{name}.unfertig-{self.uid}"
        os.mkdir(hidden, 0o700, dir_fd=parent_fd)
        made = os.stat(hidden, dir_fd=parent_fd, follow_symlinks=False)
        mine = (made.st_dev, made.st_ino)
        # recorded in the store before any content is copied, so that ``sweep`` can remove exactly this
        # directory after an interruption: its place, its device and inode
        (_root(self.ctx) / f"{self.uid}.ziel").write_text(json.dumps(
            {"parent": str(parent), "name": hidden, "device": mine[0], "inode": mine[1]}), encoding="utf-8")
        hidden_fd = os.open(hidden, _READ_DIR, dir_fd=parent_fd)
        try:
            if (os.fstat(hidden_fd).st_dev, os.fstat(hidden_fd).st_ino) != mine:
                raise refused(f"the folder {parent} for the output changed since it was checked")
            os.close(os.open(f".oi-ausgabe-{self.uid}", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=hidden_fd))
            os.mkdir("inhalt", 0o755, dir_fd=hidden_fd)
            content_fd = os.open("inhalt", _READ_DIR, dir_fd=hidden_fd)
            try:
                copied = _copy_tree(sealed_fd, content_fd, file_mode=0o644)
                os.fsync(content_fd)
                if protection.content_digest(copied) != permit.content_sha256:
                    raise refused("a checked file changed after the decision; nothing was put out")
                if single is not None:
                    _place_file(content_fd, single, parent_fd, name)
                else:
                    _place_directory(hidden_fd, "inhalt", parent_fd, name)
            finally:
                os.close(content_fd)
        finally:
            os.close(hidden_fd)
            _remove_tree(parent_fd, hidden, mine)     # ours alone: the directory made above, by device and inode
        (_root(self.ctx) / f"{self.uid}.ziel").unlink(missing_ok=True)

    def discard(self) -> None:
        """Remove the staging (also after a release, when only the caller's own files are left in it)."""
        root = _root(self.ctx)
        root_fd = os.open(root, _READ_DIR)
        try:
            _remove_tree(root_fd, self.uid)
        finally:
            os.close(root_fd)
        (root / f"{self.uid}.ziel").unlink(missing_ok=True)
        if self._lock is not None:
            (root / f"{self.uid}.lock").unlink(missing_ok=True)
            fcntl.flock(self._lock, fcntl.LOCK_UN)
            os.close(self._lock)
            self._lock = None


def _open_up(directory_fd: int) -> None:
    """Give a placed directory the usual permissions (the sealed files were read-only until now)."""
    os.fchmod(directory_fd, 0o755)
    for _, parent_fd, name, info in _walk(directory_fd):
        os.chmod(name, 0o755 if stat.S_ISDIR(info.st_mode) else 0o644, dir_fd=parent_fd)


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
    """Put a directory at ``name`` without replacing anything that holds content.

    ``rename`` of a directory onto an existing name succeeds only if that name is an **empty directory**, on
    Linux and on macOS; onto a file, a symbolic link or a directory with entries it fails. So the name is
    first made sure to be an empty directory (created here, or found empty), and then renamed onto. If someone
    puts anything into it in between, the rename fails and nothing is replaced; if someone swaps it for
    another empty directory, an empty directory is replaced and nothing is lost."""
    created = False
    try:
        os.mkdir(name, 0o700, dir_fd=parent_fd)
        created = True
    except FileExistsError:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode):
            raise refused(f"{name} appeared in the target folder meanwhile; an output overwrites nothing") from None
    try:
        os.rename(source, name, src_dir_fd=source_fd, dst_dir_fd=parent_fd)
    except OSError as error:
        if created:
            try:
                os.rmdir(name, dir_fd=parent_fd)      # the empty directory made above; fails if it is not empty
            except OSError:
                pass
        raise _taken(error, name) from None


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
    onto another file system was interrupted, the hidden directory made for exactly that operation.

    A staging whose lock is held belongs to a running output and is not touched. A hidden directory is removed
    only if its record in the store names it, its name carries the operation's id, it is reached without
    following a link, it has the recorded device and inode and it holds the operation's marker file. Anything
    else (another directory put in its place, a link, a changed record) is left alone and the record dropped.
    Returns what was removed."""
    root, removed = _root(ctx), []
    root_fd = os.open(root, _READ_DIR)
    try:
        for lock in sorted(root.glob("*.lock")):
            uid = lock.name[:-len(".lock")]
            if lock.name.startswith("."):
                continue                          # the lock files of targets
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
                if record.is_file() and not record.is_symlink():
                    hidden = _remove_recorded(record, uid)
                    if hidden:
                        removed.append(hidden)
                    record.unlink(missing_ok=True)
                if _remove_tree(root_fd, uid):
                    removed.append(str(root / uid))
                lock.unlink(missing_ok=True)
            finally:
                os.close(fd)
    finally:
        os.close(root_fd)
    return removed


def _remove_recorded(record: Path, uid: str) -> str | None:
    """Remove the hidden directory an interrupted copy recorded, if it is still that very directory."""
    try:
        data = json.loads(record.read_text(encoding="utf-8"))
        parent, name, expected = Path(data["parent"]), str(data["name"]), (int(data["device"]), int(data["inode"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not name.endswith(f".unfertig-{uid}") or "/" in name or Path(os.path.realpath(parent)) != parent:
        return None
    try:
        parent_fd = os.open(parent, _READ_DIR)
    except OSError:
        return None
    try:
        try:
            os.stat(f"{name}/.oi-ausgabe-{uid}", dir_fd=parent_fd, follow_symlinks=False)
        except OSError:
            return None                           # not (or no longer) the directory this operation made
        return str(parent / name) if _remove_tree(parent_fd, name, expected) else None
    finally:
        os.close(parent_fd)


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

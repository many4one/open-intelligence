"""The one way files and responses leave a workspace (ADR-079, sections 6 and 7): staged in the store, decided
at the last moment, moved only as what the decision named.

    with output.staging(ctx) as stage:
        (stage.path / "index.html").write_text(page)          # the caller writes into the staging only
        record = stage.release(authority, subject, Output.THIRD_PARTY, purpose, target)

``release`` does, in this order:

1. **Seal.** Every staged file is read through the opened staging directory and written into new files that
   only the writer created (``geprueft/``), hashed while it is copied. Every byte is written (a write that
   takes only part is continued), and the new file is read back: it must hold exactly what was read. What the caller staged is not what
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

**Across file systems** the copy next to the target is made and checked like the sealed files: new files,
written completely and read back, read-only until placed, identity recorded, hashed against the permit,
compared before and after placing, taken back on any difference.

**Cleaning up** (``sweep``). A staging whose lock can be taken belongs to a process that ended and is removed;
one whose lock is held belongs to a running output and is left alone. Of an interrupted copy onto another file
system the hidden directory is removed only if it is still the very directory the writer made (device and
inode as recorded in the store, reached without following a link, holding the operation's marker file), and it
is emptied through its opened descriptor; its name is removed last, with ``rmdir``, so a directory put there
meanwhile is not touched. Nothing counts as removed that is not gone: what could not be removed is reported
with the reason, and the record that names it stays until it is.

Limits: once content is placed it cannot be taken back; a block, a revocation or a stricter level after the
last decision applies to the next output.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import errno
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import stat
import uuid

from open_intelligence.data import protection
from open_intelligence.data.protection import Output, refused
from open_intelligence.data.scope import (ScopeError, deletion_identity as _scope_identity, deletion_lock,
                                         deletions_open, new_folders)

STAGING = "ausgaben"          # <store>/ausgaben/<uid>/: inside the store, never in the system's temporary directory
EPOCH = "epoche"              # <store>/ausgaben/<uid>.epoche: the deletion identity the staging was made under (E-3)
_UID_NAME = re.compile(r"([0-9a-f]{32})(?:\.(lock|ziel|epoche))?")
_RECORD_TEMP = re.compile(r"\.([0-9a-f]{32})\.(?:ziel|epoche)\.[0-9a-f]{32}\.neu")
TARGET_LOCKS = 64             # lock files for targets: created once, never removed
_CHUNK = 1024 * 1024
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
_READ_DIR = os.O_RDONLY | _DIRECTORY | _NOFOLLOW
_LOG = logging.getLogger("open_intelligence.output")     # paths and reasons only, never content


def deletion_identity(root) -> tuple:
    """The identity of the deletion identifier (``data.scope``); a missing or invalid one refuses the output
    like every other obstacle of a way out (code ``protection``)."""
    try:
        return _scope_identity(root)
    except ScopeError as error:
        raise refused(str(error)) from None


def in_store(target, root) -> bool:
    """Whether ``target`` is the store at ``root`` or lies in it: by its resolved path, and by the device and inode
    of every folder of its path that exists, so that another spelling of the same folder is found too (on a file
    system that does not tell upper from lower case, ``…/STORE`` is ``…/store``; #207 Paket 13,
    p13-befunde-C.md 1). Reads only; a folder that cannot be looked at is passed over (its text was compared)."""
    target, store = Path(os.path.realpath(target)), Path(os.path.realpath(root))
    if target == store or store in target.parents:
        return True
    try:
        want = os.stat(store)
    except OSError:
        return False
    for folder in (target, *target.parents):
        try:
            info = os.stat(folder)
        except OSError:
            continue
        if (info.st_dev, info.st_ino) == (want.st_dev, want.st_ino):
            return True
    return False


def _root(ctx) -> Path:
    root = Path(ctx.root) / STAGING
    for folder in new_folders(root):        # the store root too, if this is the first command (#207, Paket 5)
        folder.mkdir(mode=0o700, exist_ok=True)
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
                written = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600, dir_fd=target_fd)
                try:
                    digest, size = hashlib.sha256(), 0
                    while chunk := os.read(source, _CHUNK):
                        digest.update(chunk)
                        size += len(chunk)
                        _write_all(written, chunk)
                    os.fsync(written)
                    # what counts is what stands in the new file: it is read back and compared with what was read
                    stored, stored_size = hashlib.sha256(), 0
                    os.lseek(written, 0, os.SEEK_SET)
                    while chunk := os.read(written, _CHUNK):
                        stored.update(chunk)
                        stored_size += len(chunk)
                    if (stored.hexdigest(), stored_size) != (digest.hexdigest(), size) \
                            or os.fstat(written).st_size != size:
                        raise refused(f"{name} was not written completely; nothing was put out")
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


def _write_all(fd: int, data: bytes) -> None:
    """Write every byte: ``os.write`` may write fewer than it was given."""
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError(errno.EIO, "nothing could be written")
        view = view[written:]


def _snapshot(directory_fd: int) -> dict[str, tuple]:
    """relative path -> identity of every file and directory below the opened directory (links refused)."""
    found = {}
    for path, _, _, info in _walk(directory_fd):
        if not (stat.S_ISDIR(info.st_mode) or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1)):
            raise refused(f"the checked output holds something that is no plain file ({path})")
        found[path] = _identity(info) if stat.S_ISREG(info.st_mode) else ("directory", info.st_dev, info.st_ino)
    return found


# What became of an output when ``release`` fails: every error it raises carries one of these as ``.output``.
NOT_PLACED = "not placed"        # nothing reached the target
TAKEN_BACK = "taken back"        # it was placed, found changed or unverifiable, and removed again
IN_TARGET = "in target"          # it lies in the target (complete, or not removable): the message says which
UNKNOWN = "whereabouts unknown"  # it was placed and is not found at its place any more: it may lie anywhere


def _failed(message: str, output: str):
    error = refused(message)
    error.output = output
    return error


class NotRemoved(Exception):
    """A directory that should have been removed is still there (the reason says why)."""


def _empty(directory_fd: int, last: str | None = None) -> None:
    """Remove everything below the opened directory, through that descriptor: nothing is reached by a path
    that someone could have pointed elsewhere, and no link is followed. ``last``: an entry that is removed only
    when everything else is gone (the marker by which an interrupted removal is recognized and continued)."""
    os.fchmod(directory_fd, 0o700)
    names = sorted(os.listdir(directory_fd), key=lambda name: name == last)
    for name in names:
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        if stat.S_ISDIR(info.st_mode):
            child = os.open(name, _READ_DIR, dir_fd=directory_fd)
            try:
                opened = os.fstat(child)
                if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                    raise NotRemoved(f"{name} was exchanged while it was being removed")
                _empty(child)
            finally:
                os.close(child)
            os.rmdir(name, dir_fd=directory_fd)
        else:
            os.unlink(name, dir_fd=directory_fd)


def _remove_tree(parent_fd: int, name: str, expected: tuple[int, int] | None = None, *,
                 last: str | None = None) -> bool:
    """Remove the directory ``name`` in the opened directory. False: there is no such directory (nothing to
    remove). True: it was the directory with device and inode ``expected`` (when given) and it is gone now.
    Raises ``NotRemoved`` if a directory is there that is not the expected one, or if it could not be removed.

    The directory is opened without following a link and compared with ``expected``; its content is removed
    through that opened descriptor. Only then is the name removed, with ``rmdir``, which removes nothing but
    an empty directory: if someone put another directory at the name meanwhile, it is left as it is (and
    reported), unless it is empty too."""
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    except OSError as error:
        raise NotRemoved(f"{name} cannot be examined ({error.strerror})") from None
    if not stat.S_ISDIR(info.st_mode):
        raise NotRemoved(f"{name} is no directory any more")
    if expected is not None and (info.st_dev, info.st_ino) != tuple(expected):
        raise NotRemoved(f"{name} is not the directory that was made here")
    try:
        fd = os.open(name, _READ_DIR, dir_fd=parent_fd)
    except OSError as error:
        raise NotRemoved(f"{name} cannot be opened ({error.strerror})") from None
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise NotRemoved(f"{name} was exchanged while it was being removed")
        try:
            _empty(fd, last)
        except OSError as error:
            raise NotRemoved(f"{name} could not be emptied ({error.strerror})") from None
    finally:
        os.close(fd)
    try:
        os.rmdir(name, dir_fd=parent_fd)
    except OSError as error:
        raise NotRemoved(f"{name} was emptied but its name could not be removed ({error.strerror}); if another "
                         "directory stands there now, it was not touched") from None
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
        self._placed = False        # the content lies in the target and was found as checked
        self._target = None         # (folder, its device and inode, name, device and inode of what is placed)
        self._in_target = False     # the placing call returned: what was placed stands (or stood) at the name
        self._modes: dict = {}
        self._identity = None       # the deletion identity this staging was made under (E-3)
        self._held = None           # the resolved target while ``locked`` holds its locks
        self.whole = False          # the check before an output to third parties ran and found nothing (#207 P12)
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX)
            os.rename(pending, root / f"{self.uid}.lock")   # visible to ``sweep`` only once it is held
            # Before there is anywhere to write content (ADR-079 amendment K2, E-3): under the shared deletion
            # lock, no deletion may be open, and the identity of the deletion identifier is taken and recorded
            # beside the staging. A deletion that runs after this point changes the identity, so the release
            # refuses; one that ran before it is finished, so nothing read from here on holds its wording.
            with deletion_lock(ctx.root, exclusive=False):
                if deletions_open(ctx.root):
                    raise refused("a deletion of an original is not finished; nothing is put out until it is "
                                  "('originals purge-derived --confirm')")
                self._identity = deletion_identity(ctx.root)
                _write_synced(root / f"{self.uid}.{EPOCH}", json.dumps(list(self._identity)))
            self.directory.mkdir(mode=0o700)
            self.path.mkdir(mode=0o700)
            _sync(root)
        except BaseException:
            pending.unlink(missing_ok=True)
            self.discard()
            raise

    # -- the check before an output to third parties (#207 Paket 12, owner decisions 1, 7 and 8) ------

    def check_whole(self, names=None, *, also=None) -> None:
        """The check before an output to third parties (``store_check.before_passing_on``) for the databases
        ``names`` this output reads (default ``store_check.PASSING_ON``); ``also``: the caller's further check of each
        whole database of the own partition (the knowledge layer's marks of the wordings,
        ``knowledge.store.passing_on_marks``; data imports nothing above it). Called by every way to third parties
        right after its staging, outside any transaction; raises ``StoreError("store_unavailable", …)`` and nothing is
        put out. A release to third parties whose caller did not call it runs the check of wholeness itself
        (``_release``)."""
        check_whole(self.ctx, names, also=also)
        self.whole = True

    # -- the target ---------------------------------------------------------------------------------

    def _resolve(self, target, single: bool) -> tuple[Path, str, tuple[int, int]]:
        """(resolved directory, name, its device and inode) of the target, or a refusal."""
        target = Path(target)
        if not target.name or target.name in (".", ".."):
            raise refused("an output needs a target with a name")
        parent = Path(os.path.realpath(target.parent))
        resolved = parent / target.name
        if in_store(resolved, self.ctx.root):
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
    def locked(self, target, *, single: bool = False):
        """Hold what a release needs, in the fixed order (#192, 5.3): the lock of the target (rank 2), then the
        shared deletion lock (rank 3). For a caller that records its output in a database transaction (rank 4):
        it takes these first and releases inside its transaction, so that no lock of a lower rank is ever waited
        for while a higher one is held. Within it, the identity of the deletion identifier must still be the
        one this staging was made under, and no deletion may be open."""
        if self._held is not None:
            raise refused("this staging holds its locks already")
        parent, name, _ = self._resolve(target, single)
        resolved = parent / name
        with self._target_lock(resolved), deletion_lock(self.ctx.root, exclusive=False):
            self._unchanged_since_made()
            self._held = resolved
            try:
                yield
            finally:
                self._held = None

    def _unchanged_since_made(self) -> None:
        if deletions_open(self.ctx.root) or self._identity is None \
                or deletion_identity(self.ctx.root) != self._identity:
            raise _failed("an original of this store was deleted while this output was being made; nothing was "
                          "put out; make it again", NOT_PLACED)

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
        with the files moved.

        Every error raised here says what became of the output, as ``error.output``: ``NOT_PLACED`` (nothing
        reached the target), ``TAKEN_BACK`` (placed, found changed or unverifiable, removed again) or
        ``IN_TARGET`` (it lies in the target: either complete, with a last step that failed, or changed and not
        removable; the message says which)."""
        try:
            if self._held is None:
                with self.locked(target, single=single is not None):
                    return self._release(authority, subject, way, purpose, target, single)
            return self._release(authority, subject, way, purpose, target, single)
        except Exception as error:
            if not hasattr(error, "output"):
                # whatever fails before the placing leaves the target as it was; once the content is placed
                # and found as checked, an error of a later step never says "not placed"
                error.output = IN_TARGET if self._placed else NOT_PLACED
            raise

    def _release(self, authority, subject, way: Output, purpose: str, target, single: str | None) -> dict:
        if self.released:
            raise refused("this staging was released already")
        if way is Output.THIRD_PARTY and not self.whole:
            # The fallback for a way to third parties that did not check before (#207 Paket 12): the check runs
            # here, inside the locks and perhaps inside the caller's transaction, which it lengthens; never a
            # refusal only because the caller did not run it.
            self.check_whole()
        parent, name, identity = self._resolve(target, single is not None)
        if self._held != parent / name:
            raise refused("an output is released only for the target its locks are held for")
        self._unchanged_since_made()     # under the shared deletion lock, held by ``locked`` until the end
        # the target lock is held (``locked``): resolved once more now that it is
        parent, name, identity = self._resolve(target, single is not None)
        resolved = parent / name
        own_fd = os.open(self.directory, _READ_DIR)
        sealed_fd, permit = None, None
        try:
            # 1. seal: new files that only this writer created; the caller's files stay behind
            stage_fd = os.open(self.path.name, _READ_DIR, dir_fd=own_fd)
            try:
                # the permissions the caller gave its files (0600 for a report, say) are what the placed
                # files get in the end; nothing else of the caller's files is taken over
                self._modes = {path: (stat.S_IMODE(info.st_mode) & 0o755) | 0o600
                               for path, _, _, info in _walk(stage_fd) if stat.S_ISREG(info.st_mode)}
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
            self.released = self._placed = True
        except Exception as error:
            if getattr(error, "output", None) == IN_TARGET:
                self.released = True             # it lies in the target: this staging is not released again
            elif getattr(error, "output", None) == TAKEN_BACK:
                self._in_target = False          # the writer removed it itself: nothing of it stands there
            raise
        finally:
            protection.withdraw(permit)
            if sealed_fd is not None:
                os.close(sealed_fd)
            if not self.released:                    # a refused release leaves no sealed copy behind
                try:
                    _remove_tree(own_fd, "geprueft")
                except NotRemoved as left:
                    _LOG.warning("sealed copy of output %s not removed: %s", self.uid, left)
            os.close(own_fd)
        try:
            self.discard()     # the output is placed: a staging that cannot be removed now is left for ``sweep``
        except OSError as left:
            _LOG.warning("staging %s not removed after its output was placed: %s", self.uid, left)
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
            else:
                self._placing(parent, identity, name, sealed[single][:2] if single is not None
                              else (os.fstat(sealed_fd).st_dev, os.fstat(sealed_fd).st_ino))
                _place_checked(own_fd, "geprueft", sealed_fd, sealed, parent_fd, name, single, self._modes,
                               self._was_placed)
            _finish(lambda: os.fsync(parent_fd), name, "its entry in the folder may not be durable yet")
        finally:
            os.close(parent_fd)

    def _copy_across(self, sealed_fd: int, parent: Path, parent_fd: int, name: str, permit, single) -> None:
        """Target on another file system: the sealed files are copied into a hidden directory next to the
        target and from there placed exactly as on one file system. The copy is made of new files that only
        the writer created, written completely and read back, read-only until placed, with their identity
        recorded; it must hash to what the permit names; it is compared before and after it is placed."""
        hidden = f".{name}.unfertig-{self.uid}"
        os.mkdir(hidden, 0o700, dir_fd=parent_fd)
        made = os.stat(hidden, dir_fd=parent_fd, follow_symlinks=False)
        mine = (made.st_dev, made.st_ino)
        # recorded in the store before any content is copied, so that ``sweep`` can remove exactly this
        # directory after an interruption: its place, its device and inode
        record = _root(self.ctx) / f"{self.uid}.ziel"
        _write_synced(record, json.dumps({"parent": str(parent), "name": hidden, "device": mine[0],
                                          "inode": mine[1]}))
        hidden_fd = os.open(hidden, _READ_DIR, dir_fd=parent_fd)
        try:
            if (os.fstat(hidden_fd).st_dev, os.fstat(hidden_fd).st_ino) != mine:
                raise refused(f"the folder {parent} for the output changed since it was checked")
            os.close(os.open(f".oi-ausgabe-{self.uid}", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=hidden_fd))
            os.mkdir("inhalt", 0o700, dir_fd=hidden_fd)
            content_fd = os.open("inhalt", _READ_DIR, dir_fd=hidden_fd)
            try:
                copied = _copy_tree(sealed_fd, content_fd, file_mode=0o400)
                os.fsync(content_fd)
                if protection.content_digest(copied) != permit.content_sha256:
                    raise refused("a checked file changed after the decision; nothing was put out")
                copy = _snapshot(content_fd)
                parent_info = os.fstat(parent_fd)
                self._placing(parent, (parent_info.st_dev, parent_info.st_ino), name, copy[single][:2]
                              if single is not None else (os.fstat(content_fd).st_dev, os.fstat(content_fd).st_ino))
                _place_checked(hidden_fd, "inhalt", content_fd, copy, parent_fd, name, single, self._modes,
                               self._was_placed)
            finally:
                os.close(content_fd)
        finally:
            os.close(hidden_fd)
            # Ours alone: the directory made above, by device and inode. The same way as every clean-up (R6): the
            # directory, then its folder synchronised, and only then its record (synchronised); if any of it
            # fails, the record stays for ``sweep``. Cleaning up never turns a placed output into "not placed".
            try:
                _remove_external(parent_fd, parent, hidden, self.uid, mine)
                _unlink_synced(_root(self.ctx), record.name)
            except (NotRemoved, OSError) as left:
                _LOG.warning("hidden directory %s of output %s not removed: %s", parent / hidden, self.uid, left)

    def _placing(self, parent: Path, parent_identity: tuple, name: str, identity: tuple) -> None:
        self._target, self._in_target = (parent, tuple(parent_identity), name, tuple(identity)), False

    def _was_placed(self) -> None:
        self._in_target = True

    def take_back(self) -> str:
        """Remove the output this staging placed, for a caller whose own record of it failed (the commit of a
        database after the move). Returns ``NOT_PLACED`` if the writer never placed it (or took it back itself
        already), ``TAKEN_BACK`` if it was removed now.

        Only the very file or directory that was placed is removed (its device and inode, in the very folder
        it was placed in, reached without following a link), a directory through its opened descriptor.

        **Not finding it is no proof that nothing went out.** If the output was placed and its folder is not
        there any more, is another folder now, holds nothing at the name or holds something else there, the
        output was moved or exchanged by someone: it may lie anywhere. That is said with ``UNKNOWN`` and the
        place it was put in; nothing is removed. If it is found and cannot be removed: ``IN_TARGET``."""
        if self._target is None or not self._in_target:
            return NOT_PLACED
        parent, parent_identity, name, identity = self._target
        gone = (f"the output was placed at {parent / name} and is not found there any more ({{}}); where it is "
                "now is not known, and nothing was removed")
        try:
            parent_fd = os.open(parent, _READ_DIR)
        except FileNotFoundError:
            raise _failed(gone.format("its folder is gone"), UNKNOWN) from None
        except OSError as error:
            raise _failed(gone.format(f"its folder cannot be opened: {error.strerror}"), UNKNOWN) from None
        try:
            info = os.fstat(parent_fd)
            if (info.st_dev, info.st_ino) != parent_identity:
                raise _failed(gone.format("another folder stands where its folder was"), UNKNOWN)
            try:
                at_name = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                raise _failed(gone.format("nothing stands at its name"), UNKNOWN) from None
            if (at_name.st_dev, at_name.st_ino) != identity:
                raise _failed(gone.format("something else stands at its name and was not touched"), UNKNOWN)
            try:
                if stat.S_ISDIR(at_name.st_mode):
                    _remove_tree(parent_fd, name, identity)
                else:
                    _unlink_ours(parent_fd, name, identity)
                os.fsync(parent_fd)
            except (NotRemoved, OSError) as left:
                raise _failed(f"the output at {parent / name} could NOT be removed again ({left}); look at it "
                              "there", IN_TARGET) from None
            self._in_target = self._placed = False
            return TAKEN_BACK
        finally:
            os.close(parent_fd)

    def discard(self) -> None:
        """Remove the staging (also after a release, when only the caller's own files are left in it). The
        lock file stays if anything of this output could not be removed, so that ``sweep`` finds it again."""
        root = _root(self.ctx)
        _, left = _remove_parts(root, self.uid)
        clean = not left
        for path, reason in left:               # left for ``sweep``; never an error of the output itself
            _LOG.warning("staging %s not removed: %s (%s)", self.uid, path, reason)
        if self._lock is not None:
            try:
                if clean:
                    _unlink_synced(root, f"{self.uid}.lock")
            except OSError as left:
                _LOG.warning("lock of staging %s not removed: %s", self.uid, left)
            fcntl.flock(self._lock, fcntl.LOCK_UN)
            os.close(self._lock)
            self._lock = None


def _place_checked(holder_fd: int, holder_name: str, content_fd: int, expected: dict, parent_fd: int, name: str,
                   single, modes: dict | None = None, placed=None) -> None:
    """Place the checked content (the opened directory ``content_fd``, named ``holder_name`` in the opened
    ``holder_fd``) at ``name`` in the opened target directory. The same on one file system and across two.

    Before: the content is listed again and must be exactly the recorded files. After: it is compared once
    more through the descriptor that is still open, and what stands at ``name`` must be the very file or
    directory that was placed. Whatever stops that comparison (an error of the file system included) counts
    as a difference: the output is removed again. Only then do the files get their final permissions
    (``modes``: relative path -> permissions, as the caller staged them; 0644 where none is given).

    Every error raised from the placing on says what became of the output (``.output``): taken back, or still
    in the target, with the reason."""
    if _snapshot(content_fd) != expected:
        raise refused("a checked file changed after the decision; nothing was put out")
    if single is not None:
        was = expected[single]                                   # device, inode, size, mtime, ctime, names, mode
        _place_file(content_fd, single, parent_fd, name)
        if placed is not None:
            placed()                 # from here on the output stands at the name: the staging knows it
        placed_fd = None
        with _after_placing(name):
            try:
                try:
                    now = os.stat(single, dir_fd=content_fd, follow_symlinks=False)
                    placed_fd = os.open(name, os.O_RDONLY | _NOFOLLOW, dir_fd=parent_fd)
                    placed = os.fstat(placed_fd)
                    same = (placed.st_dev, placed.st_ino) == (was[0], was[1]) and (
                        now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns, stat.S_IMODE(now.st_mode),
                        now.st_nlink) == (was[0], was[1], was[2], was[3], was[6], 2)   # the same file, one more name
                except OSError:
                    same = False                                     # it cannot be examined: not as checked
                if not same:
                    _take_back(lambda: _unlink_ours(parent_fd, name, (was[0], was[1])), name)
                _finish(lambda: os.fchmod(placed_fd, (modes or {}).get(single, 0o644)), name, "it is still read-only")
            finally:
                if placed_fd is not None:
                    os.close(placed_fd)
        return
    _place_directory(holder_fd, holder_name, parent_fd, name)
    if placed is not None:
        placed()
    with _after_placing(name):
        ours = os.fstat(content_fd)
        try:
            at_name = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            same = (at_name.st_dev, at_name.st_ino) == (ours.st_dev, ours.st_ino) and _unchanged(content_fd, expected)
        except OSError:
            same = False
        if not same:
            _take_back(lambda: _remove_tree(parent_fd, name, (ours.st_dev, ours.st_ino)), name)
        _finish(lambda: _open_up(content_fd, modes or {}), name, "some of its files may still be read-only")


@contextmanager
def _after_placing(name: str):
    """Whatever fails once the content was placed says where the output is: an error that does not say it
    itself (taken back, or in the target) means the output lies in the target and a later step failed. It is
    never reported as not placed."""
    try:
        yield
    except Exception as error:
        if hasattr(error, "output"):
            raise
        raise _failed(f"the output was placed at {name} in the target folder, but a step after that failed "
                      f"({type(error).__name__}: {error}); look at it there", IN_TARGET) from None


def _unlink_ours(parent_fd: int, name: str, identity: tuple[int, int]) -> None:
    """Remove the file at ``name`` only if it is the one that was placed."""
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if (info.st_dev, info.st_ino) != identity:
        raise NotRemoved(f"what stands at {name} now is not what was placed")
    os.unlink(name, dir_fd=parent_fd)


def _take_back(remove, name: str):
    """The placed output is not as checked: remove it again, and say what became of it."""
    try:
        remove()
    except (NotRemoved, OSError) as left:
        raise _failed(f"a checked file changed while it was put out, and the output could NOT be removed again "
                      f"({left}): look at {name} in the target folder", IN_TARGET) from None
    raise _failed("a checked file changed while it was put out; the output was removed again", TAKEN_BACK)


def _finish(step, name: str, consequence: str) -> None:
    """A step after the output was placed and found as checked (permissions, durability). If it fails, the
    output stays where it is, and the error says so."""
    try:
        step()
    except OSError as error:
        raise _failed(f"the output was put out and lies complete at {name} in the target folder, but a last step "
                      f"failed ({error.strerror}): {consequence}", IN_TARGET) from None


def _unchanged(content_fd: int, expected: dict) -> bool:
    """Whether the placed content is still exactly the recorded files. Anything that cannot be listed, or is
    no plain file any more, counts as changed (the output is then taken back, not left where it is)."""
    try:
        return _snapshot(content_fd) == expected
    except Exception:  # noqa: BLE001 - whatever stops the comparison means the content is not as checked
        return False


def _open_up(directory_fd: int, modes: dict | None = None) -> None:
    """Give a placed directory its final permissions (the sealed files were read-only until now): directories
    0755, files as ``modes`` says (the permissions they were staged with), else 0644."""
    os.fchmod(directory_fd, 0o755)
    for path, parent_fd, name, info in _walk(directory_fd):
        os.chmod(name, 0o755 if stat.S_ISDIR(info.st_mode) else (modes or {}).get(path, 0o644), dir_fd=parent_fd)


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


def undo(stage: Staging, error: BaseException) -> None:
    """For an output whose own record failed (an export or a release that was not committed): take the output
    back through the writer and let ``error`` go on. Called in the handler of that failure, before it is raised
    again. If the output cannot be taken back, or is not found where it was placed, that is said instead
    (``IN_TARGET`` or ``UNKNOWN``, with the place), with ``error`` as its cause: an output without a record is never left behind unmentioned.

    The limit that stays: the move and the commit of a database are two steps. A process that is killed
    between them leaves the output in its target without a record; nothing here can undo that."""
    try:
        outcome = stage.take_back()
    except Exception as left:
        if getattr(left, "output", None) not in (IN_TARGET, UNKNOWN):
            left = _failed(f"the output could NOT be removed again ({type(left).__name__}: {left})", IN_TARGET)
        raise left from error
    if outcome == TAKEN_BACK or getattr(error, "output", None) == IN_TARGET:
        try:
            error.output = outcome      # it was in the target and is gone (or nothing of it stands there now)
        except AttributeError:
            pass


def check_whole(ctx, names=None, *, also=None) -> None:
    """The check before an output to third parties (``Staging.check_whole``), also for a way that must read something
    before its staging (the package reads the fields of its case): every database ``names`` (default
    ``store_check.PASSING_ON``) is whole, and ``also`` (the caller's) finds nothing wanting."""
    from open_intelligence.data import store_check
    store_check.before_passing_on(ctx, store_check.PASSING_ON if names is None else names, also=also)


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


@dataclass
class Swept:
    """What ``sweep`` did: what it removed, and what of ended outputs is still there with the reason."""
    removed: list = field(default_factory=list)
    left: list = field(default_factory=list)      # (path or record, reason)
    running: list = field(default_factory=list, compare=False)   # uids of stagings still running (not touched)


def sweep(ctx) -> Swept:
    """Remove what outputs of ended processes left behind: their stagings in the store and, where a copy
    onto another file system was interrupted, the hidden directory made for exactly that operation.

    A staging whose lock is held belongs to a running output and is not touched. A hidden directory is removed
    only if its record in the store names it, its name carries the operation's id, it is reached without
    following a link, it has the recorded device and inode and it holds the operation's marker file; it is
    removed through its opened descriptor.

    The parts go in a fixed order (#192, 5.5), each followed by a synchronisation of its directory: the hidden
    directory, the staging directory, the record of the hidden directory, the deletion identity, the lock. What
    says where content may lie goes last; if a part cannot be removed, every later one stays, and the next sweep
    begins again. Nothing is reported as removed that is not gone."""
    return _sweep(_root(ctx))


def remove_for_deletion(root) -> Swept:
    """The step "staging of outputs" of a deletion (#192, 5.4), under its exclusive deletion lock: every ended
    staging is removed as ``sweep`` removes it; a running one is not touched and listed in ``running``. A
    running staging was made before this deletion (making one needs the shared lock), so its release refuses;
    the deletion is complete only once it has ended and is gone."""
    root = Path(root) / STAGING
    if root.is_symlink():
        raise NotRemoved("the staging folder of outputs is a symbolic link")
    if not root.is_dir():
        return Swept()
    swept = _sweep(root)
    _sync(root)       # also what an output's own clean-up removed before: durable now, before the step counts
    return swept


def _sweep(root: Path) -> Swept:
    result = Swept()
    names = os.listdir(root)
    uids = sorted({m.group(1) for name in names if (m := _UID_NAME.fullmatch(name))}
                  | {m.group(1) for name in names if (m := _RECORD_TEMP.fullmatch(name))})
    for uid in uids:
        lock = root / f"{uid}.lock"
        fd = None
        try:
            if os.path.lexists(lock):
                try:
                    fd = os.open(lock, os.O_RDWR | _NOFOLLOW)
                except OSError as error:
                    result.left.append((str(lock), f"cannot be opened ({error.strerror})"))
                    continue
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    result.running.append(uid)    # held: a running output; not touched
                    continue
            removed, left = _remove_parts(root, uid)
            result.removed += removed
            result.left += left
            if not left and os.path.lexists(lock):
                try:
                    _unlink_synced(root, f"{uid}.lock")                                 # last: the lock
                except OSError as error:
                    result.left.append((str(lock), f"could not be removed ({error.strerror})"))
        finally:
            if fd is not None:
                os.close(fd)
    for path, reason in result.left:
        _LOG.warning("left by an ended output, not removed: %s (%s)", path, reason)
    return result


def _remove_parts(root: Path, uid: str) -> tuple[list[str], list[tuple[str, str]]]:
    """Remove the parts of one staging but its lock, in two chains of #192 5.5, each part followed by a
    synchronisation of its directory. Outside the store: the hidden directory of an interrupted copy, then its
    record ``<uid>.ziel``. Inside the store: the staging directory, then the deletion identity ``<uid>.epoche``.
    A part that cannot be removed or synchronised stops its chain and leaves the later part of it (the record
    stays while the directory it names may hold content; the identity stays while the staging may). Returns
    (removed, left with reasons); the caller removes the lock only if nothing is left."""
    removed, left = [], []
    record = root / f"{uid}.ziel"
    try:                                                   # outside: 1. hidden directory, 3. its record
        if os.path.lexists(record):
            hidden = _remove_recorded(record, uid)
            if hidden:
                removed.append(hidden)
            _unlink_synced(root, record.name)
    except (NotRemoved, OSError) as error:
        left.append((str(record), str(error)))
    try:                                                   # inside: 2. staging directory, 4. its identity
        root_fd = os.open(root, _READ_DIR)
        try:
            gone = _remove_tree(root_fd, uid)
        finally:
            os.close(root_fd)
        _sync(root)
        if gone:
            removed.append(str(root / uid))
        if os.path.lexists(root / f"{uid}.{EPOCH}"):
            _unlink_synced(root, f"{uid}.{EPOCH}")
        for name in os.listdir(root):    # unfinished records of the writer (no content; never a running one's)
            match = _RECORD_TEMP.fullmatch(name)
            if match and match.group(1) == uid and not (name.startswith(f".{uid}.ziel.") and left):
                _unlink_synced(root, name)
    except (NotRemoved, OSError) as error:
        left.append((str(root / uid), str(error)))
    return removed, left


def _write_synced(path: Path, text: str) -> None:
    """Write a small record under its own name and make it and its directory entry durable."""
    temp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.neu")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:          # a record of the writer, written apart from any content
        handle.write(text.encode("utf-8"))
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    _sync(path.parent)


def _unlink_synced(directory: Path, name: str) -> None:
    os.unlink(Path(directory) / name)
    _sync(directory)


def _sync(directory) -> None:
    fd = os.open(directory, _READ_DIR)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _remove_recorded(record: Path, uid: str) -> str | None:
    """Remove the hidden directory an interrupted copy recorded. Returns its path if it was removed, None if
    nothing stands at the recorded place. Raises ``NotRemoved`` if the record cannot be read, or if something
    stands there that is not (or no longer) the directory this operation made, or if it could not be removed."""
    try:
        if record.is_symlink() or not record.is_file():
            raise ValueError("no plain file")
        data = json.loads(record.read_text(encoding="utf-8"))
        parent, name, expected = Path(data["parent"]), str(data["name"]), (int(data["device"]), int(data["inode"]))
    except (OSError, ValueError, KeyError, TypeError):
        raise NotRemoved("the record of an interrupted output cannot be read; where it copied to is unknown") from None
    if not name.endswith(f".unfertig-{uid}") or "/" in name:
        raise NotRemoved("the record of an interrupted output does not name a directory of that output")
    if Path(os.path.realpath(parent)) != parent:
        raise NotRemoved(f"the folder {parent} of an interrupted output is reached through a link now")
    try:
        parent_fd = os.open(parent, _READ_DIR)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise NotRemoved(f"the folder {parent} of an interrupted output cannot be opened ({error.strerror})") from None
    try:
        return _remove_external(parent_fd, parent, name, uid, expected)
    finally:
        os.close(parent_fd)


def _remove_external(parent_fd: int, parent: Path, name: str, uid: str, expected: tuple[int, int]) -> str | None:
    """The one way a hidden directory outside the store is removed (the writer itself after a copy, ``discard``,
    ``sweep``, a deletion and every later run): only the directory this operation made (its marker, its device
    and inode, reached through the opened folder), then the folder synchronised. Also when nothing stands there
    any more (removed by an earlier run whose synchronisation failed), the folder is synchronised, so the caller
    may remove the record that names it only after the removal is durable (5.5, R3, R6). Returns the path
    removed, or None; raises ``NotRemoved`` or ``OSError`` otherwise."""
    try:
        os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        os.fsync(parent_fd)
        return None
    try:
        os.stat(f"{name}/.oi-ausgabe-{uid}", dir_fd=parent_fd, follow_symlinks=False)
    except OSError:
        raise NotRemoved(f"{parent / name} does not hold the marker of the output that recorded it") from None
    removed = _remove_tree(parent_fd, name, expected, last=f".oi-ausgabe-{uid}")
    os.fsync(parent_fd)                           # the removal stands also after a power failure (5.5)
    return str(parent / name) if removed else None


def begin(ctx) -> tuple:
    """For a response to the browser (``respond``): the identity of the deletion identifier, taken before the
    first read of the content that goes out (E-3). Refused while a deletion is open."""
    with deletion_lock(ctx.root, exclusive=False):
        if deletions_open(ctx.root):
            raise refused("a deletion of an original is not finished; nothing is put out until it is "
                          "('originals purge-derived --confirm')")
        return deletion_identity(ctx.root)


def respond(ctx, authority, subject, way: Output, purpose: str, body: bytes, *, since) -> tuple[bytes, dict]:
    """Decide a response to the operator's browser (a download): the permit is bound to exactly these bytes,
    and the bytes returned are the ones that were decided. Nothing is written to disk. ``since`` (required): what
    ``begin`` returned before the body was made; if an original was deleted since, nothing is decided (E-3)."""
    if not isinstance(body, bytes):
        raise refused("a response is decided for its exact bytes")
    if not (isinstance(since, tuple) and len(since) == 3):
        raise refused("a response is decided only with the deletion identity taken before it was made (begin)")
    with deletion_lock(ctx.root, exclusive=False):
        if deletions_open(ctx.root) or deletion_identity(ctx.root) != since:
            raise refused("an original of this store was deleted while this response was being made; make it again")
        return _respond(ctx, authority, subject, way, purpose, body)


def _respond(ctx, authority, subject, way: Output, purpose: str, body: bytes) -> tuple[bytes, dict]:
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

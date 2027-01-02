"""That a release still holds, remembered for the pages until something changes.

Whether the release of a text holds is asked of every quote, its original and every hidden wording (``Articles.approval``).
A page that only shows it may have the answer of the last time **while nothing it came from has changed**. This is for
showing alone: whoever decides, passes on, exports or records asks ``Articles.approval`` itself, which knows nothing of this.

- Only a release that **holds** is remembered, and only of a flowing text (every quote verbatim, no computed finding). One
  that does not hold, or cannot be checked now, is asked again each time.
- It is given again only for the same store, version, source rules, actor and operations, and only while ``_state`` is the same: every
  file the check reads, by device, inode, size, rights and times. Those are the databases of the scope and of the public
  area (so the blocks, the permissions, the copies, the texts and decisions), the manifest of the workspace, the journal of
  deletions, and the text file of every quote that was read. A block, an import, a deletion or a decision changes one of them,
  whoever makes it: this program, the command line or another process.
- The check reads anew (no reading of hidden wordings is handed in), and its answer is kept only if the state was the same
  before and after it and nothing in it is so young that a change could hide in the same tick of the clock (``SETTLED``).
- An answer that came from anywhere else is not remembered: a claim that rests on a share is decided in the workspace that
  shared it, so it is asked each time (``store.reads_noted``).
- What cannot be looked at is never the same. Nothing is written to disk, and no text is kept: a few numbers in the process.
"""

from __future__ import annotations

from collections import OrderedDict
import os
import stat
import threading
import time

from open_intelligence.data import scope as scopes
from open_intelligence.data.blocks import KNOWLEDGE_DATABASE
from open_intelligence.knowledge import flowtext, store as knowledge_store

DATABASES = (KNOWLEDGE_DATABASE, "index.sqlite3", "cases.sqlite3")
BESIDE = ("", "-journal", "-wal", "-shm")      # a change that is not finished stands beside the database
FOLDERS = ("", "objects", "wissen", "wissen/texte")
SETTLED = 2 * 10**9     # nanoseconds: coarser than the times of any file system in use
LIMIT = 500             # releases remembered at once


def _file(path) -> tuple | None:
    """What identifies the content of ``path`` (a link itself, not its target), or None if nothing stands there. Any other
    failure raises ``OSError``."""
    try:
        there = os.lstat(path)
    except FileNotFoundError:
        return None
    return (there.st_dev, there.st_ino, there.st_mode, there.st_uid, there.st_gid, there.st_size, there.st_mtime_ns,
            there.st_ctime_ns)


def _folder(path) -> tuple | None:
    """A folder by identity and rights: its times change with files that do not matter here."""
    there = _file(path)
    return there if there is None or not stat.S_ISDIR(there[2]) else there[:5]


def _state(ctx, texts) -> dict | None:
    """What the check of a release reads, as it stands now (see the module), or None if it cannot be looked at."""
    try:
        found = {}
        for directory in {ctx.root, ctx.directory}:
            for name in FOLDERS:
                found[str(directory / name)] = _folder(directory / name)
            for name in (*(database + beside for database in DATABASES for beside in BESIDE), scopes.MANIFEST):
                found[str(directory / name)] = _file(directory / name)
        journal = ctx.root / "deletions"
        found[str(journal)] = _file(journal)
        if found[str(journal)] is not None:
            found |= {entry: _file(entry) for entry in (str(journal / name) for name in os.listdir(journal))}
        return found | {str(path): _file(path) for path in texts}
    except OSError:
        return None


def _settled(state: dict) -> bool:
    newest = max((max(there[6:]) for there in state.values() if there is not None and len(there) > 5), default=0)
    return newest < time.time_ns() - SETTLED


class Remembered:
    """The releases found to hold, for the pages of one running Redaktion."""

    def __init__(self):
        self._lock = threading.Lock()
        self._known: OrderedDict[tuple, tuple] = OrderedDict()      # key -> (text files read, state)

    def holds(self, articles, version: dict) -> bool:
        """Whether the release of ``version`` (``Articles._raw_version``) is known to hold and nothing changed since."""
        key = self._key(articles, version)
        with self._lock:
            texts, state = self._known.get(key, ((), None))
        if state is None:
            return False
        if _state(articles.k.ctx, texts) == state:
            return True
        with self._lock:
            self._known.pop(key, None)
        return False

    def check(self, articles, slug: str, version: dict) -> dict:
        """``Articles.approval`` of ``version``, asked anew; remembered if it holds for every purpose (see the module)."""
        ctx = articles.k.ctx
        before = _state(ctx, ())
        with knowledge_store.reads_noted() as (texts, sources):
            approval = articles.approval(slug, version["number"])
        texts = frozenset(texts)
        after = _state(ctx, texts)
        if approval["holds"] and all(a["holds"] for a in approval["approvals"]) and flowtext.form_of(version["parser"]) \
                and before is not None and sources <= before.keys() and after is not None and before == {p: there for p, there in after.items() if p not in texts} \
                and _settled(after):
            with self._lock:
                self._known[self._key(articles, version)] = texts, after
                while len(self._known) > LIMIT:
                    self._known.popitem(last=False)
        return approval

    @staticmethod
    def _key(articles, version: dict) -> tuple:
        k = articles.k
        return (str(k.ctx.root), k.ctx.scope, version["id"], version["sha256"], k.read_only, k.authority, id(k.ctx.rules))

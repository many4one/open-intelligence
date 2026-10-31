"""Back up the gold review decisions to GitHub: an explicit commit of one file to a
separate review branch (``gold-review/<name>``), pushed without force.

The working tree and the checked-out branch are not touched: the commit is built from the
review branch on GitHub (or, the first time, from the current commit) plus the decisions
file, with a temporary index. Git uses the credentials of the environment (in a codespace,
those of its GitHub login); this module never reads, stores or prints a token, and every
message from git is redacted before it is shown.

States (``state``): ``in_github`` (the file on the review branch equals the local file),
``local_ahead`` (GitHub has an earlier version of the same append-only file: backing up is
possible), ``not_in_github`` (no review branch or no file there yet), ``remote_ahead`` (GitHub
has more lines, e.g. from another codespace: take them over first), ``remote_only`` (no
local file: it can be restored from GitHub), ``diverged`` (neither is a prefix of the
other: nothing is pushed), ``empty`` and ``unknown`` (GitHub not reachable).
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import tempfile

PROTECTED = frozenset({"main", "master", "eval/gold-standard"})
BRANCH = re.compile(r"gold-review/[A-Za-z0-9][A-Za-z0-9._-]{0,59}")
SECRETS = (re.compile(r"(https?://)[^/\s:@]+(:[^/\s@]*)?@"), re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,})"),
           re.compile(r"(?i)(authorization|x-access-token|password|token)\s*[=:][^\n]*"))


class SyncError(RuntimeError):
    """The backup did not happen; the message (redacted) says why."""


def redact(text: str) -> str:
    text = SECRETS[0].sub(r"\1***@", text or "")
    text = SECRETS[1].sub("***", text)
    return SECRETS[2].sub(lambda m: m.group(1) + "=***", text)


def check_branch(branch: str) -> str:
    if branch in PROTECTED or not BRANCH.fullmatch(branch or ""):
        raise SyncError(f"es werden nur Review-Branches gold-review/<name> beschrieben, nicht {branch!r}")
    return branch


def _git(repo, *args, env=None, timeout=60) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(env or {})})
    except subprocess.TimeoutExpired:
        raise SyncError("git hat nicht rechtzeitig geantwortet (Netzwerk?)") from None


def _ok(result: subprocess.CompletedProcess, what: str) -> str:
    if result.returncode != 0:
        raise SyncError(f"{what} fehlgeschlagen: {redact(result.stderr.strip() or result.stdout.strip())[:400]}")
    return result.stdout.strip()


def _relative(repo, path) -> str:
    repo, path = Path(repo).resolve(), Path(path).resolve()
    if repo not in path.parents:
        raise SyncError("die Entscheidungsdatei muss im Repository liegen")
    return path.relative_to(repo).as_posix()


def fetch(repo, branch: str) -> str | None:
    """The commit of ``branch`` on GitHub after fetching it, None if the branch does not exist.
    Raises SyncError when GitHub cannot be reached."""
    check_branch(branch)
    listed = _git(repo, "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
    _ok(listed, "Verbindung zu GitHub")
    if not listed.stdout.strip():
        return None
    _ok(_git(repo, "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"),
        "Abruf des Review-Branches")                 # updates the remote-tracking ref only (no push)
    return listed.stdout.split()[0]


def _remote_file(repo, commit: str | None, relative: str) -> bytes | None:
    if commit is None:
        return None
    shown = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{relative}"], capture_output=True, timeout=60)
    return shown.stdout if shown.returncode == 0 else None


def _is_prefix(shorter: bytes, longer: bytes) -> bool:
    return longer.startswith(shorter) and (not shorter or shorter.endswith(b"\n"))


def state(repo, path, branch: str) -> dict:
    relative = _relative(repo, path)
    try:
        commit = fetch(repo, branch)
    except SyncError as error:
        return {"state": "unknown", "commit": None, "message": str(error)}
    local = Path(path).read_bytes() if Path(path).is_file() else None
    remote = _remote_file(repo, commit, relative)
    if local is None:
        name = "empty" if remote is None else "remote_only"
    elif remote is None:
        name = "not_in_github"
    elif local == remote:
        name = "in_github"
    elif _is_prefix(remote, local):
        name = "local_ahead"
    elif _is_prefix(local, remote):
        name = "remote_ahead"
    else:
        name = "diverged"
    return {"state": name, "commit": commit, "branch": branch,
            "local_lines": local.count(b"\n") if local else 0, "remote_lines": remote.count(b"\n") if remote else 0}


def _validated(validate, data: bytes, where: str):
    """Run the caller's full check of a decisions file (raises SyncError, never writes)."""
    if validate is None:
        return
    try:
        validate(data)
    except Exception as error:   # noqa: BLE001 - any validation failure stops the transfer
        raise SyncError(f"{where}: Entscheidungsdatei ungültig, nichts übernommen oder übertragen ({error})") from None


def restore(repo, path, branch: str, validate=None) -> dict:
    """Take over the file from GitHub when the local file is missing or an earlier version,
    after ``validate`` (the full check of the decisions format) accepted its bytes. Backing
    up keeps the data; it says nothing about whether the decisions are right."""
    current = state(repo, path, branch)
    if current["state"] not in ("remote_only", "remote_ahead"):
        raise SyncError(f"nichts zu übernehmen (Zustand {current['state']})")
    data = _remote_file(repo, current["commit"], _relative(repo, path))
    _validated(validate, data, "Stand in GitHub")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(path).with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return state(repo, path, branch)


def push(repo, path, branch: str, message: str, validate=None) -> dict:
    """Commit the local file onto the review branch and push it (fast-forward only), after
    ``validate`` accepted it. Returns the new state after checking on GitHub that the branch
    now points to the new commit."""
    check_branch(branch)
    relative = _relative(repo, path)
    if Path(path).is_file():
        _validated(validate, Path(path).read_bytes(), "lokale Datei")
    current = state(repo, path, branch)
    if current["state"] == "in_github":
        return current
    if current["state"] not in ("local_ahead", "not_in_github"):
        raise SyncError({"unknown": "GitHub nicht erreichbar: " + current.get("message", ""),
                         "remote_ahead": "GitHub hat neuere Entscheidungen: zuerst übernehmen",
                         "diverged": "die Entscheidungen in GitHub und hier unterscheiden sich; nichts wurde übertragen",
                         "remote_only": "es gibt keine lokale Entscheidungsdatei", "empty": "es gibt nichts zu sichern"}
                        .get(current["state"], current["state"]))
    parent = current["commit"] or _ok(_git(repo, "rev-parse", "HEAD"), "Lesen des aktuellen Commits")
    blob = _ok(_git(repo, "hash-object", "-w", "--", str(Path(path).resolve())), "Speichern der Datei in Git")
    with tempfile.TemporaryDirectory() as tmp:
        index = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _ok(_git(repo, "read-tree", parent, env=index), "Lesen des Review-Branches")
        _ok(_git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},{relative}", env=index),
            "Hinzufügen der Datei")
        tree = _ok(_git(repo, "write-tree", env=index), "Schreiben des Baums")
    identity = {}
    if _git(repo, "config", "user.email").returncode != 0:      # no identity configured: a neutral one
        identity = {"GIT_AUTHOR_NAME": "gold review", "GIT_AUTHOR_EMAIL": "gold-review@users.noreply.github.com",
                    "GIT_COMMITTER_NAME": "gold review", "GIT_COMMITTER_EMAIL": "gold-review@users.noreply.github.com"}
    commit = _ok(_git(repo, "commit-tree", tree, "-p", parent, "-m", message, env=identity), "Anlegen des Commits")
    pushed = _git(repo, "push", "--porcelain", "origin", f"{commit}:refs/heads/{branch}", timeout=120)
    if pushed.returncode != 0:
        text = redact(pushed.stderr + pushed.stdout)
        if "403" in text or "denied" in text.lower() or "permission" in text.lower():
            raise SyncError("keine Schreibberechtigung für den Review-Branch in GitHub")
        if "non-fast-forward" in text or "fetch first" in text or "[rejected]" in text:
            raise SyncError("GitHub hat die Übertragung abgelehnt (der Review-Branch hat sich inzwischen geändert); "
                            "zuerst übernehmen")
        raise SyncError(f"Übertragung fehlgeschlagen: {text.strip()[:400]}")
    after = fetch(repo, branch)
    if after != commit:
        raise SyncError("GitHub zeigt den neuen Commit nicht auf dem Review-Branch; nicht als gesichert markiert")
    result = state(repo, path, branch)
    if result["state"] != "in_github":
        raise SyncError(f"nach der Übertragung ist der Zustand {result['state']}; nicht als gesichert markiert")
    return result

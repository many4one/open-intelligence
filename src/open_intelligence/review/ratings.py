"""Human ratings of results, kept append-only, and a deliberate export.

Ratings are feedback. They do not train a model and do not change the gold standard or
any other stored data. Every rating is one new line in ``ratings.jsonl``; a changed
rating is a new line that names the one it replaces (``supersedes``), so nothing is
overwritten and every reviewer keeps their own history.

The export writes only the fields the user selected, for the ratings the user selected,
into a new directory under ``<review dir>/exports`` with a manifest of SHA-256 checksums.
Chunk texts, originals, PDFs, embeddings, databases and credentials are never part of it.
"""

from __future__ import annotations

from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import uuid

FORMAT = "open-intelligence/review-rating/v1"
EXPORT_FORMAT = "open-intelligence/review-export/v1"
VALUES = ("relevant", "partial", "not_relevant", "unclear")
FLAGS = ("chunk_boundary_problem", "evidence_missing")
REVIEWER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
TARGET = ("run_id", "query_id", "fact_id", "document_id", "chunk_id")
# fields an export may contain; "reason" is free text and therefore off unless chosen
EXPORT_FIELDS = ("rating_id", "created_at", "reviewer", "run_id", "query_id", "fact_id", "document_id", "chunk_id",
                 "index_version", "value", "flags", "supersedes", "reason")
DEFAULT_EXPORT_FIELDS = tuple(f for f in EXPORT_FIELDS if f != "reason")
MAX_REASON = 4000


class RatingError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def target_of(record: dict) -> tuple:
    return tuple(record.get(k) for k in TARGET)


class RatingStore:
    FILENAME = "ratings.jsonl"

    def __init__(self, directory):
        self.directory = Path(directory)
        self.path = self.directory / self.FILENAME

    def _check(self):
        for path in (self.directory, self.path):
            if path.is_symlink():
                raise RatingError(f"{path} must not be a symbolic link")

    def all(self) -> list[dict]:
        """Every rating in the order written (lines that cannot be read are skipped)."""
        self._check()
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and record.get("format") == FORMAT:
                out.append(record)
        return out

    def history(self, target: dict) -> list[dict]:
        wanted = target_of(target)
        return [r for r in self.all() if target_of(r) == wanted]

    def current(self, target: dict, reviewer: str) -> dict | None:
        """The reviewer's latest rating of this target (None if never rated)."""
        mine = [r for r in self.history(target) if r["reviewer"] == reviewer]
        return mine[-1] if mine else None

    def add(self, *, reviewer: str, value: str, target: dict, index_version: dict | None = None,
            reason: str = "", flags=()) -> dict:
        if not REVIEWER.fullmatch(reviewer or ""):
            raise RatingError("reviewer: 1-40 letters, digits, '.', '_' or '-'")
        if value not in VALUES:
            raise RatingError(f"value must be one of {', '.join(VALUES)}")
        if not set(flags) <= set(FLAGS):
            raise RatingError(f"flags must be among {', '.join(FLAGS)}")
        if not target.get("chunk_id") and not target.get("fact_id"):
            raise RatingError("a rating needs at least a chunk or a fact")
        reason = (reason or "").strip()
        if len(reason) > MAX_REASON:
            raise RatingError(f"reason longer than {MAX_REASON} characters")
        self._check()
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.path, "a+", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)          # one writer at a time; read the latest under the lock
            previous = self.current(target, reviewer)
            record = {"format": FORMAT, "rating_id": uuid.uuid4().hex, "created_at": _now(), "reviewer": reviewer,
                      **{k: target.get(k) for k in TARGET}, "index_version": index_version or {},
                      "value": value, "flags": sorted(set(flags)), "reason": reason,
                      "supersedes": previous["rating_id"] if previous else None}
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return record


def preview(ratings: list[dict], fields) -> list[dict]:
    """The records exactly as an export would write them."""
    unknown = set(fields) - set(EXPORT_FIELDS)
    if unknown:
        raise RatingError(f"fields not exportable: {', '.join(sorted(unknown))}")
    fields = [f for f in EXPORT_FIELDS if f in set(fields)]
    return [{f: r.get(f) for f in fields} for r in ratings]


def export(ratings: list[dict], fields, review_dir) -> Path:
    """Write the selected ratings and fields into a new export directory with a manifest."""
    if not fields:
        raise RatingError("choose at least one exportable field")
    if not ratings:
        raise RatingError("no ratings selected")
    records = preview(ratings, fields)
    fields = list(records[0])
    base = Path(review_dir) / "exports"
    if base.is_symlink():
        raise RatingError(f"{base} must not be a symbolic link")
    directory = base / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8])
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records).encode("utf-8")
    (directory / "ratings.jsonl").write_bytes(data)
    manifest = {"format": EXPORT_FORMAT, "created_at": _now(), "ratings": len(records), "fields": fields,
                "never_included": ["chunk texts", "originals and PDFs", "embeddings", "databases", "credentials"],
                "files": {"ratings.jsonl": {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}}}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n",
                                             encoding="utf-8")
    return directory

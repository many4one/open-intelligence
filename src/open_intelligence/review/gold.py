"""The owner's review of the gold standard (``eval/gold/v1``) in the review cockpit.

The gold files are only read. They are checked first (``scripts/evaluate_gold.py
validate`` and the manifest); if they are invalid or changed without a new manifest, the
review is read-only. The owner's draft decisions are kept apart from the gold files, in
an append-only JSONL file (``eval/gold-review/decisions.jsonl``): one line per span and
field (``status``, ``relevance``, ``comment``), with the time, the reviewer, the gold
manifest and input digests it was made on and the decision it replaces. Nothing is
overwritten; a changed decision is a new line. Drafts never become gold by themselves:
finalization (adjudications.jsonl / gold.jsonl) is a separate, reviewed step.

- ``status``: ``confirmed``, ``rejected`` or ``needs_review``. ``needs_review`` is a work
  state of the review, not a gold status.
- ``relevance``: 0, 1 or 2, chosen separately; relevance 0 does not reject a span.
- A draft that differs from an existing final owner decision in ``adjudications.jsonl``
  needs an explicit acknowledgement and records which decision it would change.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

FORMAT = "open-intelligence/gold-review-decision/v1"
STATUS = ("confirmed", "rejected", "needs_review")
STATUS_LABELS = {"confirmed": "Bestätigen", "rejected": "Ablehnen", "needs_review": "Zur Nachprüfung"}
RELEVANCE = (0, 1, 2)
FIELDS = ("status", "relevance", "comment")
REVIEWER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}")
MAX_COMMENT = 4000
DECISIONS = Path("eval/gold-review/decisions.jsonl")
CACHE = Path("eval/gold-review/.cache")        # not committed: downloaded verification and DIP texts
INPUTS = ("candidates.jsonl", "adjudications.jsonl", "gold.jsonl", "questions.json", "documents.json", "schema.json")


class GoldReviewError(ValueError):
    """A request the gold review cannot serve; the message is shown to the user."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def evaluator(root: Path):
    """``scripts/evaluate_gold.py`` of this repository (validation, matching, precedence)."""
    path = Path(root) / "scripts" / "evaluate_gold.py"
    if "evaluate_gold" in sys.modules and getattr(sys.modules["evaluate_gold"], "__file__", None) == str(path):
        return sys.modules["evaluate_gold"]
    if not path.is_file():
        raise GoldReviewError(f"scripts/evaluate_gold.py nicht gefunden unter {root}")
    spec = importlib.util.spec_from_file_location("evaluate_gold", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["evaluate_gold"] = module          # dataclasses look the module up while it executes
    spec.loader.exec_module(module)
    return module


# -- the gold files (read only) ---------------------------------------------------------

@dataclass
class GoldSet:
    directory: Path
    root: Path
    questions: dict
    documents: dict
    spans: list
    adjudications: list
    confirmed: set
    manifest_sha256: str | None
    inputs_sha256: str
    problems: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def writable(self) -> bool:
        """Decisions may be recorded only on valid gold files that match their manifest."""
        return not self.problems

    @classmethod
    def load(cls, directory, root=None) -> "GoldSet":
        directory = Path(directory).resolve()
        root = Path(root).resolve() if root else directory.parents[2]
        ev = evaluator(root)
        notes: list = []
        problems = ev.validate(directory, notes) + ev.manifest_problems(directory)
        read = lambda name: json.loads((directory / name).read_text(encoding="utf-8"))   # noqa: E731
        try:
            questions = {q["id"]: q for q in read("questions.json")["questions"]}
            documents = {d["doc_id"]: d for d in read("documents.json")["documents"]}
            spans = [r for r in ev.load_jsonl(directory / "candidates.jsonl") if isinstance(r, dict)]
            adjudications = [r for r in ev.load_jsonl(directory / "adjudications.jsonl") if isinstance(r, dict)]
            confirmed = {r.get("span_id") for r in ev.load_jsonl(directory / "gold.jsonl") if isinstance(r, dict)}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise GoldReviewError(f"Gold-Dateien nicht lesbar ({type(error).__name__})") from None
        manifest = directory / "MANIFEST.sha256"
        inputs = {n: _sha256((directory / n).read_bytes()) for n in INPUTS if (directory / n).is_file()}
        return cls(directory, root, questions, documents, spans, adjudications, confirmed,
                   _sha256(manifest.read_bytes()) if manifest.is_file() else None,
                   _sha256(json.dumps(inputs, sort_keys=True).encode()), problems, notes)

    def span(self, span_id: str) -> dict:
        found = [s for s in self.spans if s.get("span_id") == span_id]
        if len(found) != 1:
            raise GoldReviewError(f"unbekannte Stelle {span_id!r}" if not found else f"Stelle {span_id} ist nicht eindeutig")
        return found[0]

    def ids(self) -> list[str]:
        return [s["span_id"] for s in self.spans]


def _role(value):
    return value.get("role") if isinstance(value, dict) else value


def assessments(gold: GoldSet, span_id: str) -> dict:
    """{field: {assessor: [{value, reason, at, final}, ...]}} from adjudications.jsonl."""
    out: dict = {}
    for r in gold.adjudications:
        if r.get("span_id") == span_id:
            out.setdefault(r.get("field"), {}).setdefault(r.get("assessor"), []).append(
                {k: r.get(k) for k in ("value", "reason", "at", "final", "source")})
    return out


def owner_decisions(gold: GoldSet, span_id: str) -> dict:
    """{field: value} of the final owner decisions in adjudications.jsonl (binding)."""
    return {r["field"]: r["value"] for r in gold.adjudications
            if r.get("span_id") == span_id and r.get("assessor") == "owner" and r.get("final") is True}


def disputes(gold: GoldSet, span_id: str) -> list[str]:
    """Fields on which the assessors gave different values (the latest value per assessor)."""
    out = []
    for name, by in assessments(gold, span_id).items():
        latest = {a: (_role(v[-1]["value"]) if name == "speaker" else json.dumps(v[-1]["value"], sort_keys=True))
                  for a, v in by.items()}
        if len(set(latest.values())) > 1:
            out.append(name)
    return sorted(out)


def view(gold: GoldSet, span_id: str, verification: dict | None = None, originals: dict | None = None) -> dict:
    """Everything the page shows for one span, with warnings for what needs attention.
    ``originals`` ({doc_id: DIP text record}, optional) adds where the quote stands in the
    DIP text; every match is listed, none is chosen silently."""
    ev = evaluator(gold.root)
    span = gold.span(span_id)
    by = assessments(gold, span_id)
    relevance = {a: v[-1]["value"] for a, v in (by.get("relevance") or {}).items()}
    counted = next((a for a in ev.PRECEDENCE if a in relevance), None)
    document = gold.documents.get(span.get("doc_id")) or {}
    given = ev.proposed_pages(span, gold.adjudications)
    v = (verification or {}).get(span_id)
    pages = (v or {}).get("pages") or next(iter(given.values()), None)
    url = document.get("pdf_url")
    warnings = []
    if span.get("quote_corrected_from"):
        warnings.append("Der Wortlaut wurde nach Owner-Entscheidung korrigiert; der ursprüngliche Wortlaut steht darunter.")
    if "wording_correction" in by:
        warnings.append("Für diese Stelle liegt ein korrigierter Wortlaut vor (wording_correction).")
    if v is None:
        warnings.append("PDF-Prüfergebnis nicht geladen: Verifikation und ermittelte Seiten unbekannt.")
    elif v.get("status") != "verified":
        warnings.append(f"Im offiziellen PDF nicht verifiziert: {v.get('reason')}")
    if v and (v.get("occurrences") or 1) > 1:
        warnings.append(f"MEHRDEUTIG: {v['occurrences']} Fundstellen im PDF (Seiten {v.get('ambiguous_pages')}). "
                        "Keine wird automatisch gewählt.")
    if v and given and any(sorted(p) != v.get("pages") for p in given.values()):
        warnings.append(f"Seitenangaben weichen ab: angegeben {given}, ermittelt {v.get('pages')}.")
    for name in disputes(gold, span_id):
        warnings.append(f"Bewertungen weichen ab: {name}.")
    original = (originals or {}).get(span.get("doc_id"))
    located = context_of(gold, span, original["text"]) if original else None
    if located is not None and not located["matches"]:
        warnings.append("Das Zitat steht nicht im DIP-Text (Stufen L0–L3).")
    if located is not None and len(located["matches"]) > 1:
        warnings.append(f"MEHRDEUTIG: {len(located['matches'])} Fundstellen im DIP-Text. Keine wird automatisch gewählt.")
    return {"span": span, "questions": [gold.questions.get(q, {"id": q}) for q in span.get("question_ids") or []],
            "document": document, "assessments": by, "relevance": relevance, "relevance_by": counted,
            "relevance_counted": relevance.get(counted) if counted else None,
            "owner": owner_decisions(gold, span_id), "disputes": disputes(gold, span_id),
            "pages_given": given, "pages_verified": (v or {}).get("pages"), "verification": v,
            "pdf_link": f"{url}#page={min(pages)}" if url and pages else url, "warnings": warnings,
            "superseded_by": span.get("superseded_by") or [], "supersedes": span.get("supersedes") or [],
            "original": original, "located": located}


# -- draft decisions (append-only, outside eval/gold/v1) --------------------------------

class DecisionStore:
    def __init__(self, path):
        self.path = Path(path)

    def _check(self):
        for p in (self.path, self.path.parent):
            if p.is_symlink():
                raise GoldReviewError(f"{p} darf kein symbolischer Link sein")

    def all(self) -> list[dict]:
        """Every decision in the order written. A line that is no valid decision makes the
        file unusable (fail closed) instead of being skipped."""
        self._check()
        if not self.path.exists():
            return []
        out = []
        for n, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except ValueError:
                raise GoldReviewError(f"{self.path.name} Zeile {n} ist kein gültiges JSON") from None
            if not (isinstance(record, dict) and record.get("format") == FORMAT and record.get("field") in FIELDS):
                raise GoldReviewError(f"{self.path.name} Zeile {n} ist keine Entscheidung der Gold-Prüfung")
            out.append(record)
        return out

    def current(self, span_id: str) -> dict:
        """{field: latest record} for one span."""
        out = {}
        for r in self.all():
            if r["span_id"] == span_id:
                out[r["field"]] = r
        return out

    def latest(self) -> dict:
        """{span_id: {field: latest record}} for all spans."""
        out: dict = {}
        for r in self.all():
            out.setdefault(r["span_id"], {})[r["field"]] = r
        return out

    def history(self, span_id: str) -> list[dict]:
        return [r for r in self.all() if r["span_id"] == span_id]

    def add(self, gold: GoldSet, span_id: str, *, status=None, relevance=None, comment: str = "",
            reviewer: str = "owner", acknowledge_owner_change: bool = False) -> list[dict]:
        """Record the changed fields of one span as new lines; returns them. Nothing is written
        if anything is wrong (invalid gold files, unknown span, invalid value, unacknowledged
        change of a final owner decision)."""
        if not gold.writable:
            raise GoldReviewError("die Gold-Dateien sind ungültig oder passen nicht zu MANIFEST.sha256; es wird nichts gespeichert")
        gold.span(span_id)
        if not REVIEWER.fullmatch(reviewer or ""):
            raise GoldReviewError("Reviewer: 1-40 Buchstaben, Ziffern, '.', '_' oder '-'")
        if status is not None and status not in STATUS:
            raise GoldReviewError(f"Status muss einer von {', '.join(STATUS)} sein")
        if relevance is not None and not (type(relevance) is int and relevance in RELEVANCE):
            raise GoldReviewError("Relevanz muss 0, 1 oder 2 sein (oder noch nicht entschieden)")
        comment = (comment or "").strip()
        if len(comment) > MAX_COMMENT:
            raise GoldReviewError(f"Kommentar länger als {MAX_COMMENT} Zeichen")
        owner = owner_decisions(gold, span_id)
        conflicts = {}
        if relevance is not None and "relevance" in owner and owner["relevance"] != relevance:
            conflicts["relevance"] = owner["relevance"]
        if status is not None and "status" in owner and owner["status"] != status:
            conflicts["status"] = owner["status"]
        if conflicts and not acknowledge_owner_change:
            raise GoldReviewError("weicht von der verbindlichen Owner-Entscheidung in adjudications.jsonl ab ("
                                  + ", ".join(f"{k}: {v}" for k, v in conflicts.items())
                                  + "); Änderung bitte ausdrücklich bestätigen")
        self._check()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a+", encoding="utf-8") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)            # one writer; read the latest state under the lock
            previous = self.current(span_id)
            wanted = {"status": status, "relevance": relevance, "comment": comment or None}
            save_id, records = uuid.uuid4().hex, []
            for name, value in wanted.items():
                if value is None or (previous.get(name) or {}).get("value") == value:
                    continue                              # not decided, or unchanged
                records.append({"format": FORMAT, "decision_id": uuid.uuid4().hex, "save_id": save_id,
                                "span_id": span_id, "field": name, "value": value, "reviewer": reviewer,
                                "created_at": _now(), "comment": comment,
                                "gold_manifest_sha256": gold.manifest_sha256, "inputs_sha256": gold.inputs_sha256,
                                "supersedes": (previous.get(name) or {}).get("decision_id"),
                                "changes_owner_decision": ({"field": name, "value": conflicts[name]}
                                                           if name in conflicts else None)})
            if not records:
                raise GoldReviewError("nichts zu speichern: keine Entscheidung geändert")
            handle.write("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records))
            handle.flush()
            os.fsync(handle.fileno())
        return records


# -- progress and selection ---------------------------------------------------------------

def progress(gold: GoldSet, store: DecisionStore) -> dict:
    """Counts for the top of the page. Owner field decisions (adjudications.jsonl) and
    final gold spans (gold.jsonl) are counted apart from the draft statuses."""
    latest = store.latest()
    status = {sid: (latest.get(sid, {}).get("status") or {}).get("value") for sid in gold.ids()}
    owner_lines = [r for r in gold.adjudications if r.get("assessor") == "owner" and r.get("final") is True]
    return {"total": len(gold.spans),
            "confirmed": sum(v == "confirmed" for v in status.values()),
            "rejected": sum(v == "rejected" for v in status.values()),
            "needs_review": sum(v == "needs_review" for v in status.values()),
            "open": sum(v is None for v in status.values()),
            "owner_field_decisions": len(owner_lines),
            "spans_with_owner_field_decisions": len({r.get("span_id") for r in owner_lines}),
            "final_gold": len(gold.confirmed)}


FILTERS = {"disputed": "Strittige zuerst", "unresolved": "Noch ungeklärt", "no_owner": "Ohne Owner-Entscheidung",
           "tables": "Tabellenstellen", "duplicates": "Doppelte / mehrdeutige Treffer", "recent": "Zuletzt bearbeitet",
           "all": "Alle"}


def select(gold: GoldSet, store: DecisionStore, *, filter: str = "disputed", doc_id=None, question=None,
           verification: dict | None = None, originals: dict | None = None) -> list[str]:
    """Span ids for the chosen filter, in review order."""
    if filter not in FILTERS:
        raise GoldReviewError(f"unbekannter Filter {filter!r}")
    latest = store.latest()
    spans = [s for s in gold.spans if (doc_id is None or s.get("doc_id") == doc_id)
             and (question is None or question in (s.get("question_ids") or []))]
    status = lambda s: (latest.get(s["span_id"], {}).get("status") or {}).get("value")          # noqa: E731

    def duplicate(s):
        v = (verification or {}).get(s["span_id"]) or {}
        flags = assessments(gold, s["span_id"])
        original = (originals or {}).get(s.get("doc_id"))
        in_text = len(context_of(gold, s, original["text"])["matches"]) > 1 if original else False
        return ((v.get("occurrences") or 1) > 1 or in_text or "duplicate_fact" in (s.get("flags") or [])
                or "part_b_duplicate" in flags)

    if filter == "disputed":
        spans = sorted(spans, key=lambda s: not disputes(gold, s["span_id"]))     # stable: disputed first
    elif filter == "unresolved":
        spans = [s for s in spans if status(s) in (None, "needs_review")]
    elif filter == "no_owner":
        spans = [s for s in spans if not owner_decisions(gold, s["span_id"]) and s["span_id"] not in latest]
    elif filter == "tables":
        spans = [s for s in spans if "table" in s]
    elif filter == "duplicates":
        spans = [s for s in spans if duplicate(s)]
    elif filter == "recent":
        edited = {sid: max(r["created_at"] for r in fields.values()) for sid, fields in latest.items()}
        spans = sorted([s for s in spans if s["span_id"] in edited], key=lambda s: edited[s["span_id"]], reverse=True)
    return [s["span_id"] for s in spans]


def next_unresolved(gold: GoldSet, store: DecisionStore, after: str | None) -> str | None:
    """The next span (in file order, wrapping around) without a draft status or marked for review."""
    order = gold.ids()
    todo = set(select(gold, store, filter="unresolved"))
    start = order.index(after) + 1 if after in order else 0
    return next((sid for sid in order[start:] + order[:start] if sid in todo), None)


# -- optional sources: PDF verification and the eight DIP texts ----------------------------

def run(command: list[str], *, cwd=None, timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def load_verification(cache: Path) -> tuple[dict | None, dict | None]:
    """({span_id: verification}, {run, head_sha, fetched_at}) from the cache, or (None, None)."""
    path, meta = Path(cache) / "verification.jsonl", Path(cache) / "verification.meta.json"
    if not path.is_file():
        return None, None
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {r["span_id"]: r for r in records}, (json.loads(meta.read_text()) if meta.is_file() else None)


def fetch_verification(cache: Path, *, repo: str | None = None, branch: str = "eval/gold-standard",
                       runner=run) -> dict:
    """Download verification.jsonl of the latest successful gold-evaluation run on ``branch``
    (artifact ``gold-evaluation``) with the GitHub CLI of the codespace."""
    where = ["--repo", repo] if repo else []
    listed = runner(["gh", "run", "list", *where, "--workflow", "gold-eval.yml", "--branch", branch,
                     "--status", "success", "--limit", "1", "--json", "databaseId,headSha"])
    if listed.returncode != 0:
        raise GoldReviewError("GitHub: die Läufe der Gold-Evaluation konnten nicht abgefragt werden (Zugriff oder Netzwerk)")
    runs = json.loads(listed.stdout or "[]")
    if not runs:
        raise GoldReviewError(f"kein erfolgreicher Lauf der Gold-Evaluation auf {branch}")
    with tempfile.TemporaryDirectory() as tmp:
        got = runner(["gh", "run", "download", str(runs[0]["databaseId"]), *where, "-n", "gold-evaluation", "-D", tmp])
        source = Path(tmp) / "verification.jsonl"
        if got.returncode != 0 or not source.is_file():
            raise GoldReviewError("GitHub: das Artefakt gold-evaluation konnte nicht geladen werden (abgelaufen oder kein Zugriff)")
        Path(cache).mkdir(parents=True, exist_ok=True)
        shutil.copy(source, Path(cache) / "verification.jsonl")
    meta = {"run": runs[0]["databaseId"], "head_sha": runs[0]["headSha"], "fetched_at": _now(), "branch": branch}
    (Path(cache) / "verification.meta.json").write_text(json.dumps(meta, indent=1))
    return meta


def load_originals(gold: GoldSet, cache: Path) -> dict:
    """{doc_id: {"text", "sha256", "retrieval_id"}} of the DIP texts in the cache."""
    out = {}
    for doc_id, doc in gold.documents.items():
        path = Path(cache) / "originals" / f"{doc['text_original']['retrieval_id']}.json"
        if path.is_file():
            out[doc_id] = json.loads(path.read_text(encoding="utf-8"))
    return out


def fetch_originals(gold: GoldSet, cache: Path, *, repo: str | None = None, runner=run) -> list[str]:
    """Keep only the eight labelled DIP texts: download the frozen corpus release, check its
    SHA-256 against documents.json, read each text original through the store (its SHA-256
    is verified on read and against documents.json), write it to the cache, delete the rest."""
    from open_intelligence.cli_common import context, current_restrictions
    ev = evaluator(gold.root)
    pins = {d["text_original"]["corpus"]["release"]: d["text_original"]["corpus"]["sha256"]
            for d in gold.documents.values()}
    if len(pins) != 1:
        raise GoldReviewError("documents.json muss auf genau ein Korpus-Release verweisen")
    (release, pinned), = pins.items()
    written = []
    with tempfile.TemporaryDirectory() as tmp:
        got = runner(["gh", "release", "download", release, *(["--repo", repo] if repo else []), "-p", "corpus.tar",
                      "-D", tmp])
        tar = Path(tmp) / "corpus.tar"
        if got.returncode != 0 or not tar.is_file():
            raise GoldReviewError(f"GitHub: das Korpus-Release {release} konnte nicht geladen werden")
        if _sha256(tar.read_bytes()) != pinned:
            raise GoldReviewError("das geladene Korpus hat nicht den in documents.json festgehaltenen SHA-256")
        unpacked = runner(["tar", "-xf", str(tar), "-C", tmp])
        if unpacked.returncode != 0:
            raise GoldReviewError("das Korpus konnte nicht entpackt werden")
        ctx = context(Path(tmp) / "store", None)
        (Path(cache) / "originals").mkdir(parents=True, exist_ok=True)
        for doc_id, doc in gold.documents.items():
            original = doc["text_original"]
            holder, retrieval = ctx.find_original(original["retrieval_id"], authority=ev.AUTHORITY)
            _, content = holder.read(retrieval.retrieval_id, authority=ev.AUTHORITY,
                                     current=current_restrictions(retrieval))
            if retrieval.sha256 != original["sha256"] or _sha256(content) != original["sha256"]:
                raise GoldReviewError(f"{doc_id}: das Text-Original weicht von documents.json ab")
            text = json.loads(content).get("text") or ""
            (Path(cache) / "originals" / f"{original['retrieval_id']}.json").write_text(json.dumps(
                {"doc_id": doc_id, "retrieval_id": original["retrieval_id"], "sha256": original["sha256"],
                 "source_url": retrieval.source_url, "retrieved_at": retrieval.retrieved_at, "text": text},
                ensure_ascii=False), encoding="utf-8")
            written.append(doc_id)
    return written                                   # the temporary corpus copy is gone


def context_of(gold: GoldSet, span: dict, text: str, width: int = 500) -> dict:
    """Where the quote stands in the DIP text: every match (never one chosen silently) with
    the surrounding text, or none."""
    ev = evaluator(gold.root)
    found = ev.find_all(span["quote"], text, ev.caption_of(span))
    if not found:
        return {"level": None, "matches": []}
    return {"level": found[0], "matches": [{"start": a, "end": b, "before": text[max(0, a - width):a],
                                            "match": text[a:b], "after": text[b:b + width]} for a, b in found[1]]}

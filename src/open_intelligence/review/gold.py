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
# what each value means (eval/gold/v1/README.md, "Relevance"), shown on the page
RELEVANCE_LABELS = {2: "2 – beantwortet die Frage direkt",
                    1: "1 – relevant, aber nur mit Kontext oder teilweise",
                    0: "0 – nicht relevant oder falsch zugeordnet"}
RELEVANCE_HELP = {2: "Die Stelle liefert selbst die gesuchte Antwort (z. B. eine Zahl der Bundesregierung mit Stichtag).",
                  1: "Sie trägt etwas bei, reicht allein aber nicht: Stichtag oder Bezug fehlen, nur ein Teil der Frage, "
                     "oder eine Angabe Dritter, die die Regierung nicht bestätigt.",
                  0: "Sie hilft für diese Frage nicht, oder die Aussage ist der falschen Person oder Stelle zugeschrieben."}
STATUS_HELP = {"confirmed": "Zitat und Zuordnung stimmen: die Stelle gehört in den Goldstandard.",
               "rejected": "Die Stelle gehört nicht in den Goldstandard (z. B. falsches Zitat, falsche Zuordnung, Dublette).",
               "needs_review": "Noch offen – erscheint wieder bei „Nächste ungeklärte“."}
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


def unlocated_in_pdf(v: dict | None) -> bool:
    """The PDF check found no single location: more than one match, or the two readings of the
    PDF disagree (``ambiguous``/``conflicting``). The wording status stays separate."""
    return bool(v) and ((v.get("occurrences") or 1) > 1 or v.get("localization") in ("ambiguous", "conflicting"))


def view(gold: GoldSet, span_id: str, verification: dict | None = None, originals: dict | None = None,
         layouts: dict | None = None, decisions: "DecisionStore | None" = None) -> dict:
    """Everything the page shows for one span, with warnings for what needs attention.
    ``originals`` ({doc_id: DIP text record}, optional) adds where the quote stands in the
    DIP text; every match is listed, none is chosen silently. ``layouts`` ({doc_id:
    page_layout} from the PDF verification, optional) adds the page breaks of the PDF to that
    context, for showing only."""
    ev = evaluator(gold.root)
    span = gold.span(span_id)
    by = assessments(gold, span_id)
    relevance = {a: v[-1]["value"] for a, v in (by.get("relevance") or {}).items()}
    counted = next((a for a in ev.PRECEDENCE if a in relevance), None)
    document = gold.documents.get(span.get("doc_id")) or {}
    given = ev.proposed_pages(span, gold.adjudications)
    v = (verification or {}).get(span_id)
    unlocated = unlocated_in_pdf(v)
    ambiguous = bool(v) and unlocated and v.get("localization") != "conflicting"
    located_pages = None if unlocated else (v or {}).get("pages")     # only a single match is a location
    pages = None if unlocated else located_pages or next(iter(given.values()), None)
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
    stale = stale_fields(gold, decisions, span_id) if decisions is not None else []
    if stale:
        warnings.append("Grundlage geändert seit deiner Entscheidung (" + ", ".join(stale) + "): bitte erneut prüfen. "
                        "Die frühere Entscheidung bleibt im Verlauf; eine erneute Bestätigung desselben Werts ist möglich.")
    match = (v or {}).get("match_class")
    if match == "MATCH_WITH_PAGE_ARTIFACTS":
        warnings.append("Im PDF nur gefunden, wenn nachgewiesene Seitenkopf- oder Seitenfußzeilen weggelassen werden "
                        "(eigene Klasse, kein exakter Treffer). Die weggelassenen Bereiche stehen unten.")
    elif match == "NEEDS_MANUAL_REVIEW":
        warnings.append(f"Menschliche Prüfung nötig: {v.get('review_reason') or 'siehe PDF-Prüfung'}.")
    if v and v.get("localization") == "conflicting":
        warnings.append(f"WIDERSPRÜCHLICH: Lesereihenfolge und Layout des PDF nennen verschiedene Seiten "
                        f"({v.get('candidate_pages')}). Keine wird als Fundstelle gewählt; der Wortlaut ist davon "
                        "getrennt geprüft.")
    if v and (v.get("occurrences") or 1) > 1:
        warnings.append(f"MEHRDEUTIG: {v['occurrences']} Fundstellen im PDF (Seiten {v.get('ambiguous_pages')}). "
                        "Keine wird automatisch gewählt.")
    if located_pages and given and any(sorted(p) != located_pages for p in given.values()):
        warnings.append(f"Seitenangaben weichen ab: angegeben {given}, ermittelt {v.get('pages')}.")
    for name in disputes(gold, span_id):
        warnings.append(f"Bewertungen weichen ab: {name}.")
    original = (originals or {}).get(span.get("doc_id"))
    located = context_of(gold, span, original["text"]) if original else None
    layout = (layouts or {}).get(span.get("doc_id"))
    if located is not None:
        located["pages"] = page_marks(gold, original["text"], layout) if layout else None
        for m in located["matches"]:
            hi = m["end"] + len(m["after"])
            m["marks"] = [k for k in (located["pages"] or {}).get("marks", [])
                          if (k["kind"] == "break" and m["offset"] <= k["position"] <= hi)
                          or (k["kind"] == "edge" and k["start"] < hi and m["offset"] < k["end"])]
    if located is not None and not located["matches"]:
        warnings.append("Das Zitat steht nicht im DIP-Text (Stufen L0–L3).")
    if located is not None and len(located["matches"]) > 1:
        warnings.append(f"MEHRDEUTIG: {len(located['matches'])} Fundstellen im DIP-Text. Keine wird automatisch gewählt.")
    return {"span": span, "questions": [gold.questions.get(q, {"id": q}) for q in span.get("question_ids") or []],
            "document": document, "assessments": by, "relevance": relevance, "relevance_by": counted,
            "relevance_counted": relevance.get(counted) if counted else None,
            "owner": owner_decisions(gold, span_id), "disputes": disputes(gold, span_id),
            "pages_given": given, "pages_verified": located_pages, "pdf_ambiguous": ambiguous,
            "pdf_unlocated": unlocated, "verification": v,
            "pdf_link": f"{url}#page={min(pages)}" if url and pages else url, "warnings": warnings,
            "superseded_by": span.get("superseded_by") or [], "supersedes": span.get("supersedes") or [],
            "original": original, "located": located, "stale": stale,
            "adopted": adopted_fields(gold, decisions, span_id) if decisions is not None else []}


# -- integrity of the gold files and origin of a write request ----------------------------

def integrity(gold: GoldSet) -> list[dict]:
    """Every file of the gold directory and every MANIFEST.sha256 entry: the expected (listed)
    and actual SHA-256 and whether they agree. Read only; nothing is re-signed."""
    listed, manifest = {}, gold.directory / "MANIFEST.sha256"
    if manifest.is_file():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            digest, _, name = line.partition("  ")
            if name:
                listed[name] = digest
    actual = evaluator(gold.root).manifest(gold.directory)
    rows = []
    for name in sorted(set(listed) | set(actual)):
        expected, found = listed.get(name), actual.get(name)
        status = ("ok" if expected == found else "missing" if found is None else
                  "not in MANIFEST.sha256" if expected is None else "changed")
        rows.append({"file": name, "expected_sha256": expected, "actual_sha256": found, "status": status})
    if not manifest.is_file():
        rows.insert(0, {"file": "MANIFEST.sha256", "expected_sha256": None, "actual_sha256": None, "status": "missing"})
    return rows


def origin_decision(headers: dict, *, allowed: list[str], proxy_origins: list[str] = (),
                    forwarded_host: str | None = None) -> tuple[bool, str]:
    """Whether a request may write (save, back up), from the headers of the connection.

    - ``allowed``: origins a browser sends when it opens the page directly (127.0.0.1,
      localhost, the codespace's forwarded address).
    - ``proxy_origins``: the origin that the GitHub Codespaces port forwarding puts in place
      of the browser's (observed 2026-10-30: ``https://localhost:8501``); configured only in
      Codespaces mode. Accepted only if nothing in the request contradicts it: a
      ``Sec-Fetch-Site`` header must say ``same-origin``, an ``X-Forwarded-Host`` header must
      be this codespace's address.

    No Origin header (no browser, e.g. the app test) is accepted; every other origin is not."""
    h = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    origin = h.get("origin")
    if origin is None:
        return True, "keine Origin-Angabe (kein Browser)"
    if origin in allowed:
        return True, f"Herkunft {origin} ist konfiguriert"
    if origin in proxy_origins:
        site, host = h.get("sec-fetch-site"), h.get("x-forwarded-host")
        if site is not None and site != "same-origin":
            return False, f"Herkunft {origin} über den Codespaces-Proxy, aber Sec-Fetch-Site: {site}"
        if host is not None and forwarded_host and host.split(",")[0].strip() != forwarded_host:
            return False, f"Herkunft {origin} über den Codespaces-Proxy, aber X-Forwarded-Host: {host}"
        return True, (f"Herkunft {origin} ist die konfigurierte Codespaces-Weiterleitung"
                      + (f" (X-Forwarded-Host {host})" if host else "") + (f", Sec-Fetch-Site {site}" if site else ""))
    return False, f"Aufruf von fremder Herkunft ({origin})"


# -- draft decisions (append-only, outside eval/gold/v1) --------------------------------

KEYS = frozenset({"format", "decision_id", "save_id", "span_id", "field", "value", "reviewer", "created_at",
                  "comment", "gold_manifest_sha256", "inputs_sha256", "supersedes", "changes_owner_decision"})
BASIS = "basis_sha256"                 # since 30.10.: what the decision judged (``span_basis``); older lines lack it
HEX32, HEX64, SPAN = re.compile(r"[0-9a-f]{32}"), re.compile(r"[0-9a-f]{64}"), re.compile(r"G[0-9]+")


def _hex(pattern, value, optional=False) -> bool:
    return (optional and value is None) or (isinstance(value, str) and bool(pattern.fullmatch(value)))


def _decision_problems(r) -> list[str]:
    """Every rule of one decision record (the format ``DecisionStore.add`` writes)."""
    if not isinstance(r, dict):
        return ["kein Objekt"]
    problems = []
    if set(r) - {BASIS} != KEYS:
        problems.append("Felder " + ", ".join(sorted((set(r) - {BASIS}) ^ KEYS)) + " fehlen oder sind unbekannt")
    if BASIS in r and not _hex(HEX64, r[BASIS]):
        problems.append("basis_sha256 ungültig")
    if r.get("format") != FORMAT:
        problems.append("falsches Format")
    if not (_hex(HEX32, r.get("decision_id")) and _hex(HEX32, r.get("save_id"))):
        problems.append("decision_id/save_id ungültig")
    if not (isinstance(r.get("span_id"), str) and SPAN.fullmatch(r["span_id"])):
        problems.append("span_id ungültig")
    field, value = r.get("field"), r.get("value")
    if field == "status" and value not in STATUS:
        problems.append(f"Status {value!r} ungültig")
    elif field == "relevance" and not (type(value) is int and value in RELEVANCE):
        problems.append(f"Relevanz {value!r} ungültig")
    elif field == "comment" and not (isinstance(value, str) and value.strip() and len(value) <= MAX_COMMENT):
        problems.append("Kommentar ungültig")
    elif field not in FIELDS:
        problems.append(f"Feld {field!r} unbekannt")
    if not REVIEWER.fullmatch(str(r.get("reviewer") or "")):
        problems.append("reviewer ungültig")
    try:
        if datetime.fromisoformat(str(r.get("created_at"))).tzinfo is None:
            problems.append("created_at ohne Zeitzone")
    except ValueError:
        problems.append("created_at ungültig")
    if not (isinstance(r.get("comment"), str) and len(r["comment"]) <= MAX_COMMENT):
        problems.append("comment ungültig")
    if not (_hex(HEX64, r.get("gold_manifest_sha256"), optional=True) and _hex(HEX64, r.get("inputs_sha256"))):
        problems.append("Gold-/Input-Digest ungültig")
    if not _hex(HEX32, r.get("supersedes"), optional=True):
        problems.append("supersedes ungültig")
    change = r.get("changes_owner_decision")
    if change is not None and not (isinstance(change, dict) and set(change) == {"field", "value"}
                                   and change["field"] == field):
        problems.append("changes_owner_decision ungültig")
    return problems


def parse_decisions(text: str, gold: GoldSet | None = None, name: str = "decisions.jsonl") -> list[dict]:
    """The records of a decisions file, fully checked: every record valid, decision ids
    unique, each record replaces exactly the latest earlier one of its span and field (an
    unbroken history), and - with ``gold`` - every span known. Raises on the first problem;
    nothing is skipped."""
    out, seen, latest = [], set(), {}
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            raise GoldReviewError(f"{name} Zeile {n} ist kein gültiges JSON") from None
        problems = _decision_problems(record)
        if problems:
            raise GoldReviewError(f"{name} Zeile {n} ist keine gültige Entscheidung: {'; '.join(problems)}")
        if record["decision_id"] in seen:
            raise GoldReviewError(f"{name} Zeile {n}: decision_id doppelt")
        key = (record["span_id"], record["field"])
        if record["supersedes"] != latest.get(key):
            raise GoldReviewError(f"{name} Zeile {n}: Verlauf unterbrochen ({key[0]} {key[1]} ersetzt nicht die "
                                  "vorherige Entscheidung)")
        if gold is not None and record["span_id"] not in set(gold.ids()):
            raise GoldReviewError(f"{name} Zeile {n}: unbekannte Stelle {record['span_id']}")
        seen.add(record["decision_id"])
        latest[key] = record["decision_id"]
        out.append(record)
    return out

class DecisionStore:
    def __init__(self, path):
        self.path = Path(path)

    def _check(self):
        for p in (self.path, self.path.parent):
            if p.is_symlink():
                raise GoldReviewError(f"{p} darf kein symbolischer Link sein")

    def all(self) -> list[dict]:
        """Every decision in the order written, fully checked (``parse_decisions``). A line
        that is no valid decision makes the file unusable (fail closed) instead of being
        skipped."""
        self._check()
        if not self.path.exists():
            return []
        return parse_decisions(self.path.read_text(encoding="utf-8"), name=self.path.name)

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
            save_id, records, basis = uuid.uuid4().hex, [], span_basis(gold, span_id)
            for name, value in wanted.items():
                if value is None or ((previous.get(name) or {}).get("value") == value
                                     and not is_stale(gold, previous[name])):
                    continue                              # not decided, or unchanged and still valid
                records.append({"format": FORMAT, "decision_id": uuid.uuid4().hex, "save_id": save_id,
                                "span_id": span_id, "field": name, "value": value, "reviewer": reviewer,
                                "created_at": _now(), "comment": comment,
                                "gold_manifest_sha256": gold.manifest_sha256, "inputs_sha256": gold.inputs_sha256,
                                BASIS: basis,
                                "supersedes": (previous.get(name) or {}).get("decision_id"),
                                "changes_owner_decision": ({"field": name, "value": conflicts[name]}
                                                           if name in conflicts else None)})
            if not records:
                raise GoldReviewError("nichts zu speichern: keine Entscheidung geändert")
            handle.write("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records))
            handle.flush()
            os.fsync(handle.fileno())
        return records


def span_basis(gold: GoldSet, span_id: str) -> str:
    """SHA-256 of what a decision on one span judges: the span record, its lines in
    adjudications.jsonl, its questions and its document. A change of another span leaves it."""
    span = gold.span(span_id)
    data = {"span": span, "adjudications": [r for r in gold.adjudications if r.get("span_id") == span_id],
            "questions": [gold.questions.get(q) for q in span.get("question_ids") or []],
            "document": gold.documents.get(span.get("doc_id")), "final": span_id in gold.confirmed}
    return _sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode())


FINALIZATION = "finalization.json"
FINALIZATION_FORMAT = "open-intelligence/gold-finalization/v1"


def span_content(gold: GoldSet, span_id: str) -> str:
    """SHA-256 of what a decision on a span judged, as far as finalization does not change
    it: the span record without its status, its questions and its document. A later change
    of quote, speaker, Stichtag, question or table meaning changes it."""
    span = {k: v for k, v in gold.span(span_id).items() if k != "status"}
    data = {"span": span, "questions": [gold.questions.get(q) for q in span.get("question_ids") or []],
            "document": gold.documents.get(span.get("doc_id"))}
    return _sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode())


def adoptions(gold: GoldSet) -> dict:
    """{decision_id: entry} of ``finalization.json`` in the gold directory - only if the gold
    files are intact (the file is covered by MANIFEST.sha256). Empty otherwise."""
    path = gold.directory / FINALIZATION
    if gold.problems or not path.is_file():
        return {}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("format") != FINALIZATION_FORMAT:
            return {}
        return {a["decision_id"]: a for a in record["adopted"]
                if isinstance(a, dict) and {"decision_id", "span_id", "field", "value", "content_sha256"} <= set(a)}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def decision_state(gold: GoldSet, record: dict, adopted: dict | None = None) -> str:
    """``adopted``: taken over by the finalization for exactly this span, field and value, and
    what it judged is unchanged since; ``stale``: its basis changed (to be reviewed again);
    ``draft``: valid, not taken over."""
    entry = (adoptions(gold) if adopted is None else adopted).get(record["decision_id"])
    if (entry is not None and entry["span_id"] == record["span_id"] and entry["field"] == record["field"]
            and entry["value"] == record["value"] and entry["content_sha256"] == span_content(gold, record["span_id"])):
        return "adopted"
    return "stale" if is_stale(gold, record) else "draft"


def is_stale(gold: GoldSet, record: dict) -> bool:
    """A decision whose basis changed since it was written. Lines from before 30.10. carry no
    span basis; they stay valid only while all gold inputs are as they were."""
    if BASIS in record:
        return record[BASIS] != span_basis(gold, record["span_id"])
    return record.get("inputs_sha256") != gold.inputs_sha256


JUDGED = ("status", "relevance")


def stale_fields(gold: GoldSet, store: "DecisionStore", span_id: str, latest: dict | None = None,
                 adopted: dict | None = None) -> list[str]:
    """Fields of a span whose latest decision is stale: to be reviewed again (never overwritten).
    A decision the finalization took over is not stale while what it judged is unchanged."""
    current = (latest if latest is not None else store.latest()).get(span_id, {})
    adopted = adoptions(gold) if adopted is None else adopted
    return sorted(f for f in JUDGED if f in current and decision_state(gold, current[f], adopted) == "stale")


def adopted_fields(gold: GoldSet, store: "DecisionStore", span_id: str, latest: dict | None = None,
                   adopted: dict | None = None) -> list[str]:
    current = (latest if latest is not None else store.latest()).get(span_id, {})
    adopted = adoptions(gold) if adopted is None else adopted
    return sorted(f for f in JUDGED if f in current and decision_state(gold, current[f], adopted) == "adopted")


# -- progress and selection ---------------------------------------------------------------

def progress(gold: GoldSet, store: DecisionStore) -> dict:
    """Counts for the top of the page. Owner field decisions (adjudications.jsonl) and
    final gold spans (gold.jsonl) are counted apart from the draft statuses."""
    latest, adopted = store.latest(), adoptions(gold)
    stale = {sid for sid in gold.ids() if stale_fields(gold, store, sid, latest, adopted)}
    taken = {sid for sid in gold.ids() if "status" in adopted_fields(gold, store, sid, latest, adopted)}
    status = {sid: None if "status" in stale_fields(gold, store, sid, latest, adopted) else
              (latest.get(sid, {}).get("status") or {}).get("value") for sid in gold.ids() if sid not in taken}
    owner_lines = [r for r in gold.adjudications if r.get("assessor") == "owner" and r.get("final") is True]
    return {"total": len(gold.spans),
            "confirmed": sum(v == "confirmed" for v in status.values()),
            "rejected": sum(v == "rejected" for v in status.values()),
            "needs_review": sum(v == "needs_review" for v in status.values()),
            "open": sum(v is None for v in status.values()),          # includes stale statuses
            "stale": len(stale), "adopted": len(taken),
            "owner_field_decisions": len(owner_lines),
            "spans_with_owner_field_decisions": len({r.get("span_id") for r in owner_lines}),
            "final_gold": len(gold.confirmed)}


FILTERS = {"disputed": "Strittige zuerst", "unresolved": "Noch ungeklärt", "no_owner": "Ohne Owner-Entscheidung",
           "tables": "Tabellenstellen", "duplicates": "Doppelte, mehrdeutige oder widersprüchliche Treffer", "recent": "Zuletzt bearbeitet",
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
        return (unlocated_in_pdf(v) or in_text or "duplicate_fact" in (s.get("flags") or [])
                or "part_b_duplicate" in flags)

    if filter == "disputed":
        spans = sorted(spans, key=lambda s: not disputes(gold, s["span_id"]))     # stable: disputed first
    elif filter == "unresolved":
        adopted = adoptions(gold)
        spans = [s for s in spans if stale_fields(gold, store, s["span_id"], latest, adopted)
                 or ("status" not in adopted_fields(gold, store, s["span_id"], latest, adopted)
                     and status(s) in (None, "needs_review"))]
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


def gold_digest(gold: GoldSet) -> str:
    """Digest of the current gold files (the manifest that measure writes into results.json)."""
    files = evaluator(gold.root).manifest(gold.directory)
    return _sha256(json.dumps(files, sort_keys=True).encode())


RUN_FILES = {"verification.jsonl": "verification_sha256", "pdfs.json": "pdfs_sha256",
             "results.json": "results_sha256"}


def _run_report(folder: Path, results: str) -> tuple[list[dict], dict, dict]:
    records = [json.loads(line) for line in (folder / "verification.jsonl").read_text(encoding="utf-8").splitlines()
               if line.strip()]
    return (records, json.loads((folder / "pdfs.json").read_text(encoding="utf-8")),
            json.loads((folder / results).read_text(encoding="utf-8")))


def load_verification(cache: Path, gold: GoldSet) -> tuple[dict | None, dict | None]:
    """({span_id: verification}, meta) from the cache - only if the three files of the run are
    unchanged since they were fetched and pass ``report_problems`` of the gold evaluation for
    the current gold files (gold manifest, DIP corpus, PDFs, every span from its listed PDF);
    otherwise (None, meta with ``rejected``) so that the page says why nothing is shown.
    (None, None) if nothing was loaded."""
    folder, meta_path = Path(cache), Path(cache) / "verification.meta.json"
    if not (folder / "verification.jsonl").is_file():
        return None, None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        changed = [name for name, key in RUN_FILES.items()
                   if not (folder / name).is_file() or meta.get(key) != _sha256((folder / name).read_bytes())]
        if changed:
            return None, {**meta, "rejected": "Prüfbericht im Cache unvollständig oder verändert (" + ", ".join(changed)
                          + ") – bitte neu laden"}
        records, pdfs, results = _run_report(folder, "results.json")
        problems = evaluator(gold.root).report_problems(gold.directory, records, pdfs, results)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None, {"rejected": "Prüfbericht im Cache ist unlesbar"}
    if problems:
        return None, {**meta, "rejected": "Prüfbericht passt nicht zu Gold-Stand, DIP-Korpus oder PDFs: "
                      + "; ".join(problems)}
    return {r["span_id"]: r for r in records}, meta


MATCH_LABELS = {
    "EXACT_MATCH": "Exakter Treffer (L0–L2, nichts weggelassen)",
    "MATCH_WITH_RUNNING_HEADERS": "Treffer mit weggelassener Kopfzeile (L3, Regel vom 28.10.)",
    "MATCH_WITH_PAGE_ARTIFACTS": "Treffer nur ohne nachgewiesene Seitenkopf- oder Seitenfußzeilen "
                                 "(eigene Klasse, nicht als exakter Treffer gezählt)",
    "NEEDS_MANUAL_REVIEW": "Menschliche Prüfung nötig",
    "NOT_FOUND": "Nicht gefunden",
}


def load_page_layout(cache: Path, meta: dict | None) -> tuple[dict | None, str | None]:
    """({doc_id: page_layout}, problem) from the ``pdfs.json`` of the same run as the loaded
    PDF verification (checked against its SHA-256 in the meta file). (None, reason) if the run
    has none (before 30.10) or the file does not match."""
    path = Path(cache) / "pdfs.json"
    if not meta or meta.get("rejected"):
        return None, None                         # nothing is shown from a run that did not pass
    if not meta.get("pdfs_sha256") or not path.is_file():
        return None, "Das geladene Prüfergebnis enthält keine Seitenangaben (Lauf vor dem 30.10.). Bitte neu laden."
    if _sha256(path.read_bytes()) != meta["pdfs_sha256"]:
        return None, "Seitenangaben im Cache wurden verändert – nicht verwendet. Bitte neu laden."
    try:
        documents = json.loads(path.read_text(encoding="utf-8"))["documents"]
        layouts = {d["doc_id"]: d["page_layout"] for d in documents if d.get("page_layout")}
    except (OSError, ValueError, KeyError, TypeError):
        return None, "Seitenangaben im Cache sind unlesbar – nicht verwendet."
    if not layouts:
        return None, "Das geladene Prüfergebnis enthält keine Seitenangaben (Lauf vor dem 30.10.). Bitte neu laden."
    return layouts, None


def page_marks(gold: GoldSet, text: str, layout: dict) -> dict:
    """Where the page breaks of the official PDF fall in the DIP text, for showing them only:
    a break is placed where the end of a PDF page is found exactly once in the DIP text and the
    start of the next page follows it; the rows at the page edges (``page_layout.edges``) are
    marked where they stand next to that break. The DIP text is not changed and nothing is
    checked by this. Breaks that cannot be placed this way are counted, not guessed."""
    ev = evaluator(gold.root)
    marks, unplaced = [], 0
    for b in layout.get("breaks") or []:
        position = None
        for width in (80, 40):
            anchor = b["end_text"][-width:].strip()
            found = ev.find_all(anchor, text) if anchor else None
            if found and len(found[1]) == 1:
                position = found[1][0][1]
                break
        follow = b["start_text"][:40].strip()
        if position is not None and follow:
            after = ev.find_all(follow, text[position:position + 600])
            position = position if after and len(after[1]) == 1 else None
        if position is None:
            unplaced += 1
            continue
        marks.append({"kind": "break", "position": position, "after_page": b["after_page"]})
        window = [(max(0, position - 800), min(len(text), position + 800))]
        for e in layout.get("edges") or []:
            if not ((e["page"] == b["after_page"] and e["edge"] == "bottom") or
                    (e["page"] == b["after_page"] + 1 and e["edge"] == "top")):
                continue
            found = ev._matches(e["text"], text, window)
            if found and len(found[1]) == 1:
                marks.append({"kind": "edge", "start": found[1][0][0], "end": found[1][0][1], "page": e["page"],
                              "edge": e["edge"], "identified": e["identified"], "text": e["text"]})
    return {"marks": marks, "unplaced": unplaced, "breaks": len(layout.get("breaks") or [])}


def fetch_verification(cache: Path, gold: GoldSet, *, repo: str | None = None, branch: str = "eval/gold-standard",
                       runner=run, limit: int = 20) -> dict:
    """Download the PDF verification of the newest successful gold-evaluation run on ``branch``
    (among the last ``limit``) whose files pass ``report_problems`` of the gold evaluation for
    the current gold files: same gold manifest, same DIP corpus, the acquired PDFs, every span
    from its listed PDF. A run that does not pass is never kept or shown; if none passes, the
    reason for the newest one is given. ``branch="*"`` looks at the runs of every branch of the
    repository (the browser test uses it); the branch only chooses the candidates, the check of
    each run is the same."""
    where = ["--repo", repo] if repo else []
    on = [] if branch == "*" else ["--branch", branch]
    listed = runner(["gh", "run", "list", *where, "--workflow", "gold-eval.yml", *on,
                     "--status", "success", "--limit", str(limit), "--json", "databaseId,headSha"])
    if listed.returncode != 0:
        raise GoldReviewError("GitHub: die Läufe der Gold-Evaluation konnten nicht abgefragt werden (Zugriff oder Netzwerk)")
    runs = json.loads(listed.stdout or "[]")
    if not runs:
        raise GoldReviewError("kein erfolgreicher Lauf der Gold-Evaluation" +
                              ("" if branch == "*" else f" auf {branch}"))
    ev, reasons = evaluator(gold.root), []
    for candidate in runs:
        with tempfile.TemporaryDirectory() as tmp:
            got = runner(["gh", "run", "download", str(candidate["databaseId"]), *where, "-n", "gold-evaluation",
                          "-D", tmp])
            folder = Path(tmp)
            if got.returncode != 0 or not all((folder / f).is_file() for f in
                                              ("verification.jsonl", "pdfs.json", "run-1/results.json")):
                reasons.append(f"Lauf {candidate['databaseId']}: Artefakt fehlt oder ist unvollständig")
                continue
            try:
                problems = ev.report_problems(gold.directory, *_run_report(folder, "run-1/results.json"))
            except (ValueError, KeyError, TypeError, AttributeError):
                problems = ["Dateien unlesbar"]
            if problems:
                reasons.append(f"Lauf {candidate['databaseId']}: " + "; ".join(problems))
                continue
            Path(cache).mkdir(parents=True, exist_ok=True)
            for name, source in (("verification.jsonl", "verification.jsonl"), ("pdfs.json", "pdfs.json"),
                                 ("results.json", "run-1/results.json")):
                shutil.copy(folder / source, Path(cache) / name)
            meta = {"run": candidate["databaseId"], "head_sha": candidate["headSha"], "fetched_at": _now(),
                    "branch": branch, "gold_digest": gold_digest(gold),
                    **{key: _sha256((Path(cache) / name).read_bytes()) for name, key in RUN_FILES.items()}}
            (Path(cache) / "verification.meta.json").write_text(json.dumps(meta, indent=1))
            return meta
    raise GoldReviewError(f"kein Lauf der Gold-Evaluation (letzte {len(runs)}) passt zu genau diesen Gold-Dateien, "
                          f"diesem DIP-Korpus und den PDFs; es wird keine PDF-Prüfung angezeigt. Neuester: {reasons[0]}")


def load_originals(gold: GoldSet, cache: Path) -> tuple[dict, list[str]]:
    """({doc_id: {"text", "sha256", ...}}, problems) of the DIP texts in the cache. The stored
    original bytes are checked against the SHA-256 in documents.json on every load; a text
    that does not match is left out and named in ``problems``."""
    out, problems = {}, []
    for doc_id, doc in gold.documents.items():
        original = doc["text_original"]
        raw = Path(cache) / "originals" / f"{original['retrieval_id']}.original"
        meta = Path(cache) / "originals" / f"{original['retrieval_id']}.json"
        if not raw.is_file():
            continue
        content = raw.read_bytes()
        if _sha256(content) != original["sha256"]:
            problems.append(f"{doc_id}: DIP-Text im Cache passt nicht zum SHA-256 in documents.json – nicht verwendet")
            continue
        try:
            info = json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else {}
            text = json.loads(content).get("text") or ""
        except ValueError:
            problems.append(f"{doc_id}: DIP-Text im Cache unlesbar – nicht verwendet")
            continue
        out[doc_id] = {**info, "doc_id": doc_id, "sha256": original["sha256"], "text": text}
    return out, problems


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
            folder = Path(cache) / "originals"
            (folder / f"{original['retrieval_id']}.original").write_bytes(content)     # checked on every load
            (folder / f"{original['retrieval_id']}.json").write_text(json.dumps(
                {"doc_id": doc_id, "retrieval_id": original["retrieval_id"], "sha256": original["sha256"],
                 "source_url": retrieval.source_url, "retrieved_at": retrieval.retrieved_at}), encoding="utf-8")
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
                                            "match": text[a:b], "after": text[b:b + width],
                                            "offset": max(0, a - width)} for a, b in found[1]]}

"""The knowledge database of one scope (``wissen.sqlite3``, ADR-068).

What is stored, in the words of CONTEXT.md:

- **Wissenseintrag** (``entries``): a lasting subject, named by an identifier from an existing source.
- **Aussage** (``claims``): immutable; a correction is a new claim that ``supersedes`` the old one.
  A claim from a model names its **Modelllauf** (``model_runs``); an Einordnung is always a person's.
- **Beleg** (``evidence``): a verified-or-not quote in a stored **Textfassung** (``text_versions``,
  the text itself kept as a file) or a **Verlaufsreferenz** (``history_refs``). Evidence is replaced
  by new evidence, never edited.
- **Belegstand** (``evidence_states``): every change of a claim's active evidence makes a new,
  numbered state with a digest; a **Prüfvermerk** (``assessments``) names the state it judged, so a
  confirmation of an earlier state no longer counts (``erneut zu prüfen``).
- **Beziehung** (``links``), removed only by an appended removal.
- **Sperrung/Löschung** (``blocks``): blocked content is no longer active anywhere; a deletion also
  removes the content (text, quote, text file) and leaves the block row as a tombstone. This is the
  one case in which rows are changed: append-only must not prevent a legally required deletion.

Reading an original goes through the scope's original stores with the operator's authority, as for
cases, so a claim can only cite what this scope may read; storing a text version needs PERSIST.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import uuid

from open_intelligence.cases.report import quote_pattern
from open_intelligence.comparison import run as comparison
from open_intelligence.core.foundation import Operation, digest
from open_intelligence.data.original_store import StoreError
from open_intelligence.knowledge import history_refs, texts

ENTRY_KINDS = ("organisation", "vorschrift", "regelungsvorhaben", "thema", "sonstiges")
IDENTITY_SCHEMES = ("lobbyregister", "vorschrift", "dip-vorgang", "thema", "gleif", "sonstiges")
CLAIM_KINDS = ("registerangabe", "quellenaussage", "tatsache", "uebereinstimmung", "einordnung", "hypothese")
# Kinds that state something a source must carry; without verified evidence they count as hypotheses.
FACTUAL_KINDS = frozenset({"registerangabe", "quellenaussage", "tatsache", "uebereinstimmung"})
DIRECTIONS = ("supports", "contradicts", "context")
STAGES = {"support": ("confirmed", "corrected", "rejected", "uncertain"),
          "corroboration": ("corroborated", "none")}
LINK_KINDS = ("claim", "entry", "case", "original", "history_ref")
RELATIONS = ("concerns", "contradicts", "supports", "mentions", "part_of")
BLOCK_TARGETS = ("claim", "evidence", "text_version")
READ_OPERATIONS = (Operation.READ, Operation.PROCESS, Operation.PERSIST)
_IDENTITY = re.compile(r"^([a-z-]+):(\S.*)$")
_IN = lambda values: "(" + ", ".join(f"'{v}'" for v in values) + ")"  # noqa: E731

SCHEMA = f"""
CREATE TABLE entries (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN {_IN(ENTRY_KINDS)}),
    identity TEXT NOT NULL UNIQUE, title TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE model_runs (
    id INTEGER PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL, model_version TEXT NOT NULL DEFAULT '',
    configuration TEXT NOT NULL, external INTEGER NOT NULL CHECK (external IN (0, 1)), inputs TEXT NOT NULL,
    prompt_sha256 TEXT NOT NULL DEFAULT '', outcome TEXT NOT NULL CHECK (outcome IN ('ok', 'failed')),
    detail TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE claims (
    id INTEGER PRIMARY KEY, text TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN {_IN(CLAIM_KINDS)}),
    origin TEXT NOT NULL CHECK (origin IN ('person', 'model')), model_run INTEGER REFERENCES model_runs(id),
    case_name TEXT NOT NULL DEFAULT '', supersedes INTEGER REFERENCES claims(id),
    created_at TEXT NOT NULL, created_by TEXT NOT NULL,
    CHECK ((origin = 'model') = (model_run IS NOT NULL)),
    CHECK (NOT (kind = 'einordnung' AND origin = 'model')));
CREATE TABLE text_versions (
    id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL, original_sha256 TEXT NOT NULL, retrieval_id TEXT NOT NULL,
    pointer TEXT NOT NULL DEFAULT '', representation TEXT NOT NULL, tool TEXT NOT NULL, tool_version TEXT NOT NULL,
    chars INTEGER NOT NULL, pages INTEGER, created_at TEXT NOT NULL, created_by TEXT NOT NULL,
    UNIQUE (sha256, original_sha256, pointer));
CREATE TABLE history_refs (
    id INTEGER PRIMARY KEY, key TEXT NOT NULL, family TEXT NOT NULL, unit TEXT NOT NULL, label TEXT NOT NULL,
    version_sha256 TEXT NOT NULL, version_kind TEXT, inputs TEXT NOT NULL, inputs_sha256 TEXT NOT NULL,
    processing TEXT NOT NULL, snapshot TEXT NOT NULL, snapshot_sha256 TEXT NOT NULL,
    result_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, created_by TEXT NOT NULL);
CREATE TABLE evidence (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id),
    kind TEXT NOT NULL CHECK (kind IN ('quote', 'history')),
    direction TEXT NOT NULL CHECK (direction IN {_IN(DIRECTIONS)}),
    text_version INTEGER REFERENCES text_versions(id), char_start INTEGER, char_end INTEGER,
    byte_start INTEGER, byte_end INTEGER, page INTEGER, quote TEXT,
    quote_status TEXT CHECK (quote_status IN ('verified', 'not_found')), quote_method TEXT,
    history_ref INTEGER REFERENCES history_refs(id), replaces INTEGER REFERENCES evidence(id),
    added_at TEXT NOT NULL, added_by TEXT NOT NULL,
    CHECK ((kind = 'quote') = (text_version IS NOT NULL AND quote_status IS NOT NULL)),
    CHECK ((kind = 'history') = (history_ref IS NOT NULL)));
CREATE TABLE evidence_states (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id), number INTEGER NOT NULL,
    digest TEXT NOT NULL, evidence TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (claim, number));
CREATE TABLE verifications (
    id INTEGER PRIMARY KEY, evidence INTEGER NOT NULL REFERENCES evidence(id),
    result TEXT NOT NULL CHECK (result IN ('ok', 'changed', 'missing', 'not_found')),
    detail TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE assessments (
    id INTEGER PRIMARY KEY, claim INTEGER NOT NULL REFERENCES claims(id),
    state INTEGER NOT NULL REFERENCES evidence_states(id),
    stage TEXT NOT NULL CHECK (stage IN ('support', 'corroboration')), decision TEXT NOT NULL,
    note TEXT NOT NULL CHECK (length(trim(note)) > 0), replacement INTEGER REFERENCES claims(id),
    at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE links (
    id INTEGER PRIMARY KEY, from_kind TEXT NOT NULL CHECK (from_kind IN {_IN(LINK_KINDS)}), from_id TEXT NOT NULL,
    relation TEXT NOT NULL CHECK (relation IN {_IN(RELATIONS)}),
    to_kind TEXT NOT NULL CHECK (to_kind IN {_IN(LINK_KINDS)}), to_id TEXT NOT NULL,
    basis INTEGER REFERENCES claims(id), note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE link_removals (
    link INTEGER PRIMARY KEY REFERENCES links(id), reason TEXT NOT NULL, at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE blocks (
    id INTEGER PRIMARY KEY, target_kind TEXT NOT NULL CHECK (target_kind IN {_IN(BLOCK_TARGETS)}),
    target_id INTEGER NOT NULL, mode TEXT NOT NULL CHECK (mode IN ('blocked', 'deleted')),
    reason TEXT NOT NULL CHECK (length(trim(reason)) > 0), at TEXT NOT NULL, actor TEXT NOT NULL);
CREATE INDEX evidence_claim ON evidence(claim);
CREATE INDEX assessments_claim ON assessments(claim);
CREATE INDEX links_from ON links(from_kind, from_id);
CREATE INDEX links_to ON links(to_kind, to_id);
PRAGMA user_version = 1;
"""


class KnowledgeError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _text(value: str, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise KnowledgeError(f"{what} must not be empty")
    return value.strip()


class KnowledgeStore:
    """Knowledge of one scope context. Every method opens the database for one operation; changes
    that belong together (a claim's evidence and its new evidence state) are one transaction."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.path = ctx.directory / "wissen.sqlite3"
        self.texts = ctx.directory / "wissen" / "texte"

    # -- database -------------------------------------------------------------------------------

    @contextmanager
    def _db(self, *, create: bool = False):
        if not self.path.exists() and not create:
            raise KnowledgeError(f"no knowledge in {self.ctx.label}")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.executescript("BEGIN IMMEDIATE;" + SCHEMA + "COMMIT;")
            elif version != 1:
                raise KnowledgeError(f"{self.path} has an unknown schema version {version}")
            yield db
        finally:
            db.close()

    @contextmanager
    def _transaction(self):
        with self._db(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    def _read_db(self):
        return self._db(create=True)

    # -- entries --------------------------------------------------------------------------------

    def add_entry(self, *, kind: str, identity: str, title: str, actor: str) -> int:
        if kind not in ENTRY_KINDS:
            raise KnowledgeError(f"kind of an entry must be one of {', '.join(ENTRY_KINDS)}")
        match = _IDENTITY.match(identity or "")
        if not match or match.group(1) not in IDENTITY_SCHEMES:
            raise KnowledgeError(f"identity must be scheme:value with a scheme of {', '.join(IDENTITY_SCHEMES)}")
        with self._transaction() as db:
            try:
                return db.execute("INSERT INTO entries (kind, identity, title, created_at, created_by) "
                                  "VALUES (?, ?, ?, ?, ?)",
                                  (kind, identity.strip(), _text(title, "title"), _now(), actor)).lastrowid
            except sqlite3.IntegrityError:
                raise KnowledgeError(f"an entry {identity} already exists in {self.ctx.label}") from None

    def entries(self) -> list[dict]:
        with self._read_db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM entries ORDER BY id")]

    def entry(self, ref: str | int) -> dict:
        with self._read_db() as db:
            row = db.execute("SELECT * FROM entries WHERE id = ? OR identity = ?", (str(ref), str(ref))).fetchone()
        if row is None:
            raise KnowledgeError(f"no entry {ref} in {self.ctx.label}")
        return dict(row)

    # -- model runs and claims ------------------------------------------------------------------

    @staticmethod
    def _insert_run(db, run: dict, actor: str) -> int:
        return db.execute(
            "INSERT INTO model_runs (provider, model, model_version, configuration, external, inputs, prompt_sha256, "
            "outcome, detail, at, actor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_text(run.get("provider", ""), "provider"), _text(run.get("model", ""), "model"),
             run.get("model_version", ""), json.dumps(run.get("configuration") or {}, sort_keys=True),
             1 if run.get("external") else 0, json.dumps(run.get("inputs") or [], sort_keys=True),
             run.get("prompt_sha256", ""), run.get("outcome", "ok"), run.get("detail", ""), _now(), actor)).lastrowid

    def _check_case(self, case: str) -> str:
        if case:
            from open_intelligence.cases.store import CaseError, CaseStore
            try:
                CaseStore(self.ctx).get(case)
            except CaseError as error:
                raise KnowledgeError(str(error)) from None
        return case

    def _insert_claim(self, db, *, text: str, kind: str, actor: str, case: str, supersedes: int | None,
                      origin: str, model_run: int | None) -> int:
        if kind not in CLAIM_KINDS:
            raise KnowledgeError(f"kind of a claim must be one of {', '.join(CLAIM_KINDS)}")
        if kind == "einordnung" and origin != "person":
            raise KnowledgeError("an Einordnung is always a person's; a model may propose a hypothesis instead")
        if supersedes is not None:
            old = db.execute("SELECT id FROM claims WHERE id = ?", (supersedes,)).fetchone()
            if old is None:
                raise KnowledgeError(f"no claim {supersedes} to supersede")
        claim = db.execute("INSERT INTO claims (text, kind, origin, model_run, case_name, supersedes, created_at, "
                           "created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                           (_text(text, "the text of a claim"), kind, origin, model_run, case, supersedes, _now(),
                            actor)).lastrowid
        self._new_state(db, claim, "claim created")
        return claim

    def add_claim(self, text: str, *, kind: str, actor: str, case: str = "", supersedes: int | None = None) -> int:
        """A person's claim. ``supersedes`` names the claim this one corrects."""
        case = self._check_case(case)
        with self._transaction() as db:
            return self._insert_claim(db, text=text, kind=kind, actor=actor, case=case, supersedes=supersedes,
                                      origin="person", model_run=None)

    def propose(self, run: dict, proposals: list[dict], *, authority, actor: str) -> dict:
        """Store the outcome of one model run: the run itself and, if it succeeded, its proposals as
        claims of origin ``model`` with their quote evidence. Proposals are never confirmed. If the
        run failed, or storing any proposal fails, no proposal is stored and the run is recorded as
        failed; existing knowledge is never touched. Returns {run, claims, outcome}."""
        if run.get("outcome", "ok") == "ok":
            try:
                prepared = [(p, [self._prepare_quote(e, authority=authority, actor=actor)
                                 for e in p.get("evidence") or []]) for p in proposals]
                with self._transaction() as db:
                    run_id = self._insert_run(db, run, actor)
                    claims = []
                    for proposal, evidence in prepared:
                        case = self._check_case(proposal.get("case", ""))
                        claim = self._insert_claim(db, text=proposal.get("text", ""), kind=proposal.get("kind", ""),
                                                   actor=actor, case=case, supersedes=None, origin="model",
                                                   model_run=run_id)
                        for item, (version, check) in zip(proposal.get("evidence") or [], evidence):
                            self._insert_quote(db, claim, version, check, item.get("direction", "supports"),
                                               actor, None)
                        claims.append(claim)
                return {"run": run_id, "claims": claims, "outcome": "ok"}
            except (KnowledgeError, StoreError, comparison.OrderError, sqlite3.DatabaseError) as error:
                run = {**run, "outcome": "failed", "detail": f"not stored: {error}"}
        with self._transaction() as db:
            run_id = self._insert_run(db, {**run, "outcome": "failed"}, actor)
        return {"run": run_id, "claims": [], "outcome": "failed"}

    def claim(self, claim_id: int) -> dict:
        with self._read_db() as db:
            row = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no claim {claim_id} in {self.ctx.label}")
        return dict(row)

    def claims(self, *, case: str | None = None) -> list[dict]:
        with self._read_db() as db:
            sql, args = "SELECT * FROM claims", ()
            if case is not None:
                sql, args = sql + " WHERE case_name = ?", (case,)
            return [dict(r) for r in db.execute(sql + " ORDER BY id", args)]

    # -- text versions --------------------------------------------------------------------------

    def _text_path(self, sha: str) -> Path:
        return self.texts / f"{sha}.txt"

    def _write_text(self, text: str, sha: str) -> None:
        path = self._text_path(sha)
        if path.is_file() and not path.is_symlink() and digest(path.read_bytes()) == sha:
            return
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = path.parent / f".tmp-{uuid.uuid4().hex}"
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(text.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        finally:
            if temp.exists():
                temp.unlink()

    def read_text(self, version_id: int) -> str:
        """The stored text of a text version, checked against its SHA-256."""
        version = self.text_version(version_id)
        if version["blocked"]:
            raise KnowledgeError(f"text version {version_id} is {version['blocked']}")
        path = self._text_path(version["sha256"])
        if path.is_symlink() or not path.is_file():
            raise KnowledgeError(f"the text of text version {version_id} is missing")
        data = path.read_bytes()
        if digest(data) != version["sha256"]:
            raise KnowledgeError(f"the text of text version {version_id} does not match its SHA-256")
        return data.decode("utf-8")

    def text_version(self, version_id: int) -> dict:
        with self._read_db() as db:
            row = db.execute("SELECT * FROM text_versions WHERE id = ?", (version_id,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no text version {version_id}")
            block = self._block(db, "text_version", version_id)
        return {**dict(row), "blocked": block}

    def _original(self, sha256: str, authority):
        holder, retrieval = comparison.find_by_sha(self.ctx, authority, sha256)
        for operation in READ_OPERATIONS:
            holder.check(retrieval, operation, authority=authority)
        retrieval, content = holder.read(retrieval.retrieval_id, authority=authority)
        return retrieval, content

    def _text_version(self, sha256: str, pointer: str, *, authority, actor: str) -> tuple[dict, str]:
        """(text version row, text) for an original, creating and storing it the first time."""
        retrieval, content = self._original(sha256, authority)
        try:
            extracted = texts.extract(retrieval, content, pointer or None)
        except (comparison.OrderError, ValueError, OSError, subprocess.TimeoutExpired) as error:
            raise KnowledgeError(f"no text for {retrieval.sha256[:12]}: {error}") from None
        text = extracted["text"]
        sha = digest(text.encode("utf-8"))
        self._write_text(text, sha)
        with self._transaction() as db:
            row = db.execute("SELECT * FROM text_versions WHERE sha256 = ? AND original_sha256 = ? AND pointer = ?",
                             (sha, retrieval.sha256, pointer or "")).fetchone()
            if row is None:
                pages = text.count("\f") + 1 if "\f" in text else None
                db.execute("INSERT INTO text_versions (sha256, original_sha256, retrieval_id, pointer, representation, "
                           "tool, tool_version, chars, pages, created_at, created_by) "
                           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                           (sha, retrieval.sha256, retrieval.retrieval_id, pointer or "", extracted["representation"],
                            extracted["tool"], extracted["tool_version"], len(text), pages, _now(), actor))
                row = db.execute("SELECT * FROM text_versions WHERE sha256 = ? AND original_sha256 = ? AND pointer = ?",
                                 (sha, retrieval.sha256, pointer or "")).fetchone()
            if self._block(db, "text_version", row["id"]):
                raise KnowledgeError(f"text version {row['id']} of this original is blocked")
        return dict(row), text

    def reextract(self, version_id: int, *, authority) -> dict:
        """Extract the original again with today's tool: {same, tool_version, sha256}."""
        version = self.text_version(version_id)
        retrieval, content = self._original(version["original_sha256"], authority)
        extracted = texts.extract(retrieval, content, version["pointer"] or None)
        sha = digest(extracted["text"].encode("utf-8"))
        return {"same": sha == version["sha256"], "sha256": sha, "tool_version": extracted["tool_version"]}

    # -- evidence -------------------------------------------------------------------------------

    @staticmethod
    def _check_quote(text: str, quote: str) -> dict:
        quote = " ".join((quote or "").split())
        if len(quote) < 3:
            raise KnowledgeError("a quote needs at least three characters")
        found = list(quote_pattern(quote).finditer(text))
        if not found:
            return {"quote": quote, "status": "not_found", "method": "not found in the text version"}
        start, end = found[0].span()
        return {"quote": quote, "status": "verified", "start": start, "end": end,
                "method": "found in the text version (white space and line-end hyphens tolerated)"
                          + (f"; first of {len(found)} occurrences" if len(found) > 1 else "")}

    def _prepare_quote(self, item: dict, *, authority, actor: str) -> tuple[dict, dict]:
        version, text = self._text_version(_text(item.get("sha256", ""), "sha256"), item.get("pointer", ""),
                                           authority=authority, actor=actor)
        check = self._check_quote(text, item.get("quote", ""))
        if check["status"] == "verified":
            check["byte_start"] = len(text[:check["start"]].encode("utf-8"))
            check["byte_end"] = len(text[:check["end"]].encode("utf-8"))
            check["page"] = texts.page_of(text, check["start"])
        return version, check

    def _insert_quote(self, db, claim: int, version: dict, check: dict, direction: str, actor: str,
                      replaces: int | None) -> int:
        if direction not in DIRECTIONS:
            raise KnowledgeError(f"direction must be one of {', '.join(DIRECTIONS)}")
        evidence = db.execute(
            "INSERT INTO evidence (claim, kind, direction, text_version, char_start, char_end, byte_start, byte_end, "
            "page, quote, quote_status, quote_method, replaces, added_at, added_by) "
            "VALUES (?, 'quote', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (claim, direction, version["id"], check.get("start"), check.get("end"), check.get("byte_start"),
             check.get("byte_end"), check.get("page"), check["quote"], check["status"], check["method"], replaces,
             _now(), actor)).lastrowid
        self._new_state(db, claim, f"evidence {evidence} added" + (f", replacing {replaces}" if replaces else ""))
        return evidence

    def _replaceable(self, db, claim: int, replaces: int | None) -> None:
        if db.execute("SELECT id FROM claims WHERE id = ?", (claim,)).fetchone() is None:
            raise KnowledgeError(f"no claim {claim} in {self.ctx.label}")
        if replaces is not None and replaces not in self._active(db, claim):
            raise KnowledgeError(f"evidence {replaces} is no active evidence of claim {claim}")

    def add_quote(self, claim: int, *, sha256: str, quote: str, authority, actor: str, pointer: str = "",
                  direction: str = "supports", replaces: int | None = None) -> dict:
        """Evidence from a stored original: the quote is looked up in its stored text version. A quote
        that is not found is kept as such (the claim then counts as a hypothesis)."""
        self.claim(claim)
        version, check = self._prepare_quote({"sha256": sha256, "pointer": pointer, "quote": quote},
                                             authority=authority, actor=actor)
        with self._transaction() as db:
            self._replaceable(db, claim, replaces)
            evidence = self._insert_quote(db, claim, version, check, direction, actor, replaces)
        return {"evidence": evidence, "status": check["status"], "text_version": version["id"],
                "page": check.get("page"), "method": check["method"]}

    def add_history(self, claim: int, *, record: dict, designation: str, version: str, authority, actor: str,
                    direction: str = "supports", replaces: int | None = None) -> dict:
        """Evidence from a computed Verlauf: the finding for ``designation`` in Fassung ``version`` of a
        comparison result. Every Fassung it was computed from must be readable here."""
        if direction not in DIRECTIONS:
            raise KnowledgeError(f"direction must be one of {', '.join(DIRECTIONS)}")
        self.claim(claim)
        try:
            ref = history_refs.locate(record, designation, version)
        except history_refs.HistoryRefError as error:
            raise KnowledgeError(str(error)) from None
        for item in ref["inputs"]:
            try:
                self._original(item["sha256"], authority)
            except (comparison.OrderError, StoreError) as error:
                raise KnowledgeError(f"Fassung {item['sha256'][:12]} of the Verlauf is not readable here: {error}") from None
        with self._transaction() as db:
            self._replaceable(db, claim, replaces)
            ref_id = db.execute(
                "INSERT INTO history_refs (key, family, unit, label, version_sha256, version_kind, inputs, inputs_sha256, "
                "processing, snapshot, snapshot_sha256, result_sha256, created_at, created_by) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ref["key"], ref["family"], ref["unit"], ref["label"], ref["version_sha256"], ref["version_kind"],
                 json.dumps(ref["inputs"]), ref["inputs_sha256"], json.dumps(ref["processing"], sort_keys=True),
                 history_refs.canonical(ref["snapshot"]), ref["snapshot_sha256"],
                 digest(history_refs.canonical(record).encode()), _now(), actor)).lastrowid
            evidence = db.execute(
                "INSERT INTO evidence (claim, kind, direction, history_ref, replaces, added_at, added_by) "
                "VALUES (?, 'history', ?, ?, ?, ?, ?)", (claim, direction, ref_id, replaces, _now(), actor)).lastrowid
            self._new_state(db, claim, f"evidence {evidence} added" + (f", replacing {replaces}" if replaces else ""))
        return {"evidence": evidence, "history_ref": ref_id, "finding": history_refs.describe(ref)}

    def history_ref(self, ref_id: int) -> dict:
        with self._read_db() as db:
            row = db.execute("SELECT * FROM history_refs WHERE id = ?", (ref_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no history reference {ref_id}")
        ref = dict(row)
        for key in ("inputs", "processing", "snapshot"):
            ref[key] = json.loads(ref[key])
        return ref

    # -- evidence states ------------------------------------------------------------------------

    @staticmethod
    def _block(db, kind: str, target: int) -> str | None:
        row = db.execute("SELECT mode FROM blocks WHERE target_kind = ? AND target_id = ? ORDER BY id DESC LIMIT 1",
                         (kind, target)).fetchone()
        return row["mode"] if row else None

    def _active(self, db, claim: int) -> list[int]:
        """Ids of a claim's active evidence: not replaced, not blocked, its text version not blocked."""
        rows = db.execute("SELECT * FROM evidence WHERE claim = ? ORDER BY id", (claim,)).fetchall()
        replaced = {r["replaces"] for r in rows if r["replaces"] is not None}
        return [r["id"] for r in rows if r["id"] not in replaced and not self._block(db, "evidence", r["id"])
                and not (r["text_version"] and self._block(db, "text_version", r["text_version"]))]

    def _state_digest(self, db, evidence_ids: list[int]) -> str:
        items = []
        for evidence_id in evidence_ids:
            r = db.execute("SELECT e.*, t.sha256 AS text_sha256, h.snapshot_sha256 FROM evidence e "
                           "LEFT JOIN text_versions t ON t.id = e.text_version "
                           "LEFT JOIN history_refs h ON h.id = e.history_ref WHERE e.id = ?", (evidence_id,)).fetchone()
            items.append([r["id"], r["kind"], r["direction"], r["text_sha256"], r["char_start"], r["char_end"],
                          r["quote"], r["quote_status"], r["snapshot_sha256"]])
        return digest(history_refs.canonical(items).encode())

    def _new_state(self, db, claim: int, reason: str) -> None:
        """Append a new evidence state if the claim's active evidence differs from its latest state."""
        active = self._active(db, claim)
        state_digest = self._state_digest(db, active)
        latest = db.execute("SELECT number, digest FROM evidence_states WHERE claim = ? ORDER BY number DESC LIMIT 1",
                            (claim,)).fetchone()
        if latest and latest["digest"] == state_digest:
            return
        db.execute("INSERT INTO evidence_states (claim, number, digest, evidence, reason, created_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (claim, (latest["number"] if latest else 0) + 1, state_digest,
                                                 json.dumps(active), reason, _now()))

    def _current_state(self, db, claim: int) -> dict:
        row = db.execute("SELECT * FROM evidence_states WHERE claim = ? ORDER BY number DESC LIMIT 1", (claim,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no claim {claim} in {self.ctx.label}")
        return dict(row)

    def states(self, claim: int) -> list[dict]:
        with self._read_db() as db:
            return [{**dict(r), "evidence": json.loads(r["evidence"])}
                    for r in db.execute("SELECT * FROM evidence_states WHERE claim = ? ORDER BY number", (claim,))]

    # -- assessments ----------------------------------------------------------------------------

    def assess(self, claim: int, *, decision: str, note: str, actor: str, state: int, stage: str = "support",
               replacement: int | None = None) -> int:
        """A person's assessment of ``claim`` in evidence state number ``state``, which must be its
        current state (so nobody confirms evidence they have not seen). ``corrected`` names the
        ``replacement`` claim, which must supersede this one."""
        if stage not in STAGES or decision not in STAGES[stage]:
            raise KnowledgeError(f"decision for {stage} must be one of {', '.join(STAGES.get(stage, ()))}")
        note = _text(note, "the reason (note) of an assessment")
        with self._transaction() as db:
            current = self._current_state(db, claim)
            if current["number"] != state:
                raise KnowledgeError(f"claim {claim} is now in evidence state {current['number']}, not {state}; "
                                     "look at the current evidence first")
            if self._block(db, "claim", claim):
                raise KnowledgeError(f"claim {claim} is blocked")
            if decision == "corrected":
                row = db.execute("SELECT supersedes FROM claims WHERE id = ?", (replacement,)).fetchone()
                if row is None or row["supersedes"] != claim:
                    raise KnowledgeError("a correction names the new claim that supersedes this one (replacement)")
            elif replacement is not None:
                raise KnowledgeError("only a correction names a replacement claim")
            return db.execute("INSERT INTO assessments (claim, state, stage, decision, note, replacement, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                              (claim, current["id"], stage, decision, note, replacement, _now(), actor)).lastrowid

    def assessments(self, claim: int) -> list[dict]:
        with self._read_db() as db:
            return [dict(r) for r in db.execute(
                "SELECT a.*, s.number AS state_number FROM assessments a JOIN evidence_states s ON s.id = a.state "
                "WHERE a.claim = ? ORDER BY a.id", (claim,))]

    # -- verification ---------------------------------------------------------------------------

    def verify(self, claim: int, *, actor: str, result: dict | None = None) -> list[dict]:
        """Check every active piece of evidence again and record the outcome: a quote must stand at the
        same place in its stored text version; a history reference is looked up in ``result`` (a newer
        comparison result), if given. Returns one {evidence, result, detail} per piece checked."""
        with self._read_db() as db:
            active = self._active(db, claim)
            rows = [dict(db.execute("SELECT * FROM evidence WHERE id = ?", (e,)).fetchone()) for e in active]
        outcomes = []
        for row in rows:
            if row["kind"] == "quote":
                outcome = self._verify_quote(row)
            elif result is not None:
                outcome = history_refs.find_again(result, self.history_ref(row["history_ref"]))
            else:
                continue
            outcomes.append({"evidence": row["id"], "result": outcome[0], "detail": outcome[1]})
        with self._transaction() as db:
            for item in outcomes:
                db.execute("INSERT INTO verifications (evidence, result, detail, at, actor) VALUES (?, ?, ?, ?, ?)",
                           (item["evidence"], item["result"], item["detail"], _now(), actor))
        return outcomes

    def _verify_quote(self, row: dict) -> tuple[str, str]:
        if row["quote_status"] != "verified":
            return "not_found", "the quote was not found when the evidence was added"
        try:
            text = self.read_text(row["text_version"])
        except KnowledgeError as error:
            return "missing", str(error)
        if quote_pattern(row["quote"]).fullmatch(text[row["char_start"]:row["char_end"]]):
            return "ok", f"at characters {row['char_start']}–{row['char_end']} of text version {row['text_version']}"
        return "changed", "the quote no longer stands at the recorded place"

    # -- status ---------------------------------------------------------------------------------

    def status(self, claim_id: int) -> dict:
        """The three separate checks of a claim for its current evidence state, and whether it may be
        used in an article. Nothing is combined into one seal (ADR-064)."""
        with self._read_db() as db:
            claim = db.execute("SELECT * FROM claims WHERE id = ?", (claim_id,)).fetchone()
            if claim is None:
                raise KnowledgeError(f"no claim {claim_id} in {self.ctx.label}")
            state = self._current_state(db, claim_id)
            evidence = [dict(db.execute("SELECT * FROM evidence WHERE id = ?", (e,)).fetchone())
                        for e in json.loads(state["evidence"])]
            failed = []
            for item in evidence:
                last = db.execute("SELECT result, detail FROM verifications WHERE evidence = ? ORDER BY id DESC LIMIT 1",
                                  (item["id"],)).fetchone()
                if last and last["result"] != "ok":
                    failed.append((item["id"], last["result"], last["detail"]))
            assessments = [dict(r) for r in db.execute(
                "SELECT a.*, s.number AS state_number FROM assessments a JOIN evidence_states s ON s.id = a.state "
                "WHERE a.claim = ? ORDER BY a.id", (claim_id,))]
            superseded_by = [r["id"] for r in db.execute("SELECT id FROM claims WHERE supersedes = ?", (claim_id,))]
            blocked = self._block(db, "claim", claim_id)
        supporting = [e for e in evidence if e["direction"] == "supports"]
        if not supporting:
            quote = "none"
        elif all(e["kind"] == "history" or e["quote_status"] == "verified" for e in supporting):
            quote = "verified"
        else:
            quote = "not_found"
        support = self._decision(assessments, "support", state["number"])
        if failed and support == "confirmed":
            support = "review_again"
        corroboration = self._decision(assessments, "corroboration", state["number"])
        effective = claim["kind"] if (quote == "verified" or claim["kind"] not in FACTUAL_KINDS) else "hypothese"
        usable = (quote == "verified" and support == "confirmed" and not superseded_by and not blocked)
        return {"claim": claim_id, "kind": claim["kind"], "effective_kind": effective, "origin": claim["origin"],
                "state": state["number"], "quote": quote, "support": support, "corroboration": corroboration,
                "contradicting_evidence": [e["id"] for e in evidence if e["direction"] == "contradicts"],
                "failed_checks": [{"evidence": e, "result": r, "detail": d} for e, r, d in failed],
                "superseded_by": superseded_by, "blocked": blocked, "usable": usable}

    @staticmethod
    def _decision(assessments: list[dict], stage: str, number: int) -> str:
        """The latest decision of every person for the current state; unanimous, or ``disputed``.
        Assessments of earlier states only make the claim ``review_again``."""
        latest = {}
        for item in assessments:
            if item["stage"] == stage:
                latest[item["actor"]] = item
        current = [a["decision"] for a in latest.values() if a["state_number"] == number]
        if not current:
            return "review_again" if latest else "open"
        return current[0] if len(set(current)) == 1 else "disputed"

    # -- links ----------------------------------------------------------------------------------

    def link(self, from_ref: tuple[str, str], relation: str, to_ref: tuple[str, str], *, actor: str,
             authority=None, basis: int | None = None, note: str = "") -> int:
        """A relationship between two things this scope knows (``("claim", "3")``, ``("entry", "2")``,
        ``("case", "altersvorsorge")``, ``("original", sha256)``, ``("history_ref", "1")``)."""
        if relation not in RELATIONS:
            raise KnowledgeError(f"relation must be one of {', '.join(RELATIONS)}")
        ends = [self._end(kind, str(ident), authority) for kind, ident in (from_ref, to_ref)]
        if relation == "contradicts" and not (from_ref[0] == to_ref[0] == "claim"):
            raise KnowledgeError("only claims contradict each other")
        with self._transaction() as db:
            if basis is not None and db.execute("SELECT id FROM claims WHERE id = ?", (basis,)).fetchone() is None:
                raise KnowledgeError(f"no claim {basis} as basis")
            return db.execute("INSERT INTO links (from_kind, from_id, relation, to_kind, to_id, basis, note, at, actor) "
                              "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (*ends[0], relation, *ends[1], basis, note, _now(), actor)).lastrowid

    def _end(self, kind: str, ident: str, authority) -> tuple[str, str]:
        if kind not in LINK_KINDS:
            raise KnowledgeError(f"kind must be one of {', '.join(LINK_KINDS)}")
        if kind in ("claim", "history_ref") and not ident.isdigit():
            raise KnowledgeError(f"{kind}:{ident}: the id of a {kind} is a number")
        if kind == "claim":
            self.claim(int(ident))
        elif kind == "entry":
            ident = str(self.entry(ident)["id"])
        elif kind == "history_ref":
            self.history_ref(int(ident))
        elif kind == "case":
            self._check_case(ident)
        else:
            if authority is None:
                raise KnowledgeError("linking an original needs the operator's authority")
            try:
                ident = comparison.find_by_sha(self.ctx, authority, ident)[1].sha256
            except comparison.OrderError as error:
                raise KnowledgeError(str(error)) from None
        return kind, ident

    def unlink(self, link_id: int, *, reason: str, actor: str) -> None:
        with self._transaction() as db:
            if db.execute("SELECT id FROM links WHERE id = ?", (link_id,)).fetchone() is None:
                raise KnowledgeError(f"no link {link_id}")
            try:
                db.execute("INSERT INTO link_removals VALUES (?, ?, ?, ?)",
                           (link_id, _text(reason, "reason"), _now(), actor))
            except sqlite3.IntegrityError:
                raise KnowledgeError(f"link {link_id} is already removed") from None

    def links(self, kind: str, ident: str) -> list[dict]:
        """Current links from or to a thing."""
        with self._read_db() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM links WHERE ((from_kind = ? AND from_id = ?) OR (to_kind = ? AND to_id = ?)) "
                "AND id NOT IN (SELECT link FROM link_removals) ORDER BY id", (kind, ident, kind, ident))]

    def entry_view(self, ref: str | int) -> dict:
        """An entry with its claims (and their status), the cases they come from and the contradictions
        between them; competing claims stand side by side."""
        entry = self.entry(ref)
        claim_ids, cases = [], set()
        for link in self.links("entry", str(entry["id"])):
            other = (link["from_kind"], link["from_id"]) if link["to_kind"] == "entry" else (link["to_kind"], link["to_id"])
            if other[0] == "claim":
                claim_ids.append(int(other[1]))
            elif other[0] == "case":
                cases.add(other[1])
        claims = []
        for claim_id in dict.fromkeys(claim_ids):
            claim = self.claim(claim_id)
            if claim["case_name"]:
                cases.add(claim["case_name"])
            claims.append({**claim, "status": self.status(claim_id)})
        contradictions = []
        for claim_id in claim_ids:
            for link in self.links("claim", str(claim_id)):
                pair = sorted((int(link["from_id"]), int(link["to_id"])))
                if link["relation"] == "contradicts" and pair not in contradictions:
                    contradictions.append(pair)
        return {"entry": entry, "claims": claims, "cases": sorted(cases), "contradictions": contradictions}

    # -- blocking and deletion ------------------------------------------------------------------

    def block(self, kind: str, target: int, *, reason: str, actor: str, delete: bool = False) -> dict:
        """Block (or delete) a claim, a piece of evidence or a text version for a stated reason. Blocked
        evidence is no longer active, so affected claims get a new evidence state and must be reviewed
        again. A deletion also removes the content; the block row stays as a tombstone."""
        if kind not in BLOCK_TARGETS:
            raise KnowledgeError(f"kind must be one of {', '.join(BLOCK_TARGETS)}")
        reason = _text(reason, "the reason of a blocking")
        with self._transaction() as db:
            table = {"claim": "claims", "evidence": "evidence", "text_version": "text_versions"}[kind]
            row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (target,)).fetchone()
            if row is None:
                raise KnowledgeError(f"no {kind} {target}")
            if self._block(db, kind, target) == "deleted":
                raise KnowledgeError(f"{kind} {target} is already deleted")
            db.execute("INSERT INTO blocks (target_kind, target_id, mode, reason, at, actor) VALUES (?, ?, ?, ?, ?, ?)",
                       (kind, target, "deleted" if delete else "blocked", reason, _now(), actor))
            if kind == "claim":
                affected = []
                if delete:
                    db.execute("UPDATE claims SET text = '' WHERE id = ?", (target,))
                    db.execute("UPDATE evidence SET quote = '' WHERE claim = ?", (target,))
            elif kind == "evidence":
                affected = [row["claim"]]
                if delete:
                    db.execute("UPDATE evidence SET quote = '' WHERE id = ?", (target,))
            else:
                affected = [r["claim"] for r in db.execute("SELECT DISTINCT claim FROM evidence WHERE text_version = ?",
                                                            (target,))]
                if delete:
                    db.execute("UPDATE evidence SET quote = '' WHERE text_version = ?", (target,))
            for claim in affected:
                self._new_state(db, claim, f"{kind} {target} {'deleted' if delete else 'blocked'}: {reason}")
        if kind == "text_version" and delete:
            others = self._text_users(row["sha256"], target)
            path = self._text_path(row["sha256"])
            if not others and path.is_file() and not path.is_symlink():
                path.unlink()
        return {"kind": kind, "id": target, "mode": "deleted" if delete else "blocked", "claims": affected}

    def _text_users(self, sha: str, except_id: int) -> list[int]:
        with self._read_db() as db:
            rows = db.execute("SELECT id FROM text_versions WHERE sha256 = ? AND id != ?", (sha, except_id)).fetchall()
            return [r["id"] for r in rows if self._block(db, "text_version", r["id"]) != "deleted"]

    def prune(self, *, authority, actor: str, apply: bool = False) -> list[dict]:
        """Text versions whose original is gone from this scope or may no longer be read or kept
        (ADR-040). With ``apply`` they are deleted (their evidence becomes inactive, the claims need a
        new review); without, they are only listed."""
        with self._read_db() as db:
            versions = [dict(r) for r in db.execute("SELECT * FROM text_versions ORDER BY id")
                        if self._block(db, "text_version", r["id"]) != "deleted"]
        found = []
        for version in versions:
            try:
                self._original(version["original_sha256"], authority)
            except (comparison.OrderError, StoreError) as error:
                found.append({"text_version": version["id"], "original": version["original_sha256"],
                              "reason": f"original no longer readable or permitted here: {error}"})
        if apply:
            for item in found:
                self.block("text_version", item["text_version"], reason=item["reason"], actor=actor, delete=True)
        return found

    # -- reading a claim in full ----------------------------------------------------------------

    def evidence(self, claim: int) -> list[dict]:
        """All evidence of a claim, oldest first, with whether it is active."""
        with self._read_db() as db:
            active = set(self._active(db, claim))
            rows = [dict(r) for r in db.execute("SELECT * FROM evidence WHERE claim = ? ORDER BY id", (claim,))]
            for row in rows:
                row["active"] = row["id"] in active
                row["blocked"] = self._block(db, "evidence", row["id"])
        return rows

    def model_run(self, run_id: int) -> dict:
        with self._read_db() as db:
            row = db.execute("SELECT * FROM model_runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            raise KnowledgeError(f"no model run {run_id}")
        return dict(row)

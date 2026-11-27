"""Read-only adapters from the review interface to existing data.

Everything is read through the same paths and checks as the command line:

- search: ``documents.service.search`` (only results whose originals currently permit
  READ and REFERENCE are shown, the rest is counted as withheld);
- chunks: the document index of the scope (and the public index from a workspace), shown
  only after the same disclosure check as a search result;
- originals: ``ScopeContext.find_original`` and ``OriginalStore.read`` with the current
  trusted restrictions (SHA-256 is verified on read);
- stored AI analyses of the scope (``analyses/<id>.json``): every quotation is checked
  again against the original with ``ai.evidence`` when it is shown;
- saved runs: JSON files in one configured directory (``scripts/compare_search.py``
  output, ``documents search --json`` output, or a claims file), selected by name only.

Nothing is written, nothing is sent anywhere. Missing locations are reported as missing,
never estimated.
"""

from __future__ import annotations

import json
from pathlib import Path
import re

from open_intelligence.ai.document import prepare
from open_intelligence.ai.evidence import Verifier, key
from open_intelligence.cli_common import context, operator_authority
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import service
from open_intelligence.documents.index import FORMAT_VERSION, QueryError

CLAIMS_FORMAT = "open-intelligence/review-claims/v1"
MAX_RUN_BYTES = 20 * 2**20
RUN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.json")
HEX32 = re.compile(r"[0-9a-f]{32}")


class ReviewError(Exception):
    """A request the review interface cannot serve; the message is shown to the user."""


def content_kind(content_type: str | None, content: bytes) -> str:
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind == "application/pdf" or content[:5] == b"%PDF-":
        return "pdf"
    if "json" in kind or content.lstrip()[:1] in (b"{", b"["):
        return "json"
    if "html" in kind:
        return "html"
    if "xml" in kind:
        return "xml"
    if kind.startswith("text/") or not kind:
        return "text"
    return "binary"


class ReviewData:
    def __init__(self, store, *, workspace: str | None = None, actor: str = "owner", runs_dir=None):
        store = Path(store)
        if not store.is_dir():
            raise ReviewError(f"store directory not found: {store}")
        self.ctx = context(store, workspace)
        self.actor = actor
        self.authority = operator_authority(actor, service.DISCLOSE)
        self.runs_dir = Path(runs_dir) if runs_dir else None

    # -- overview ---------------------------------------------------------------------
    def _withheld(self, sha256: str, captures: list) -> list[str]:
        """Why nothing of this original may be shown now (the search's disclosure check, asked anew every
        time): it is blocked, or a capture's stored or current source rules no longer permit reading and
        passing on. ``captures``: every capture the shown content comes from; the strictest decides."""
        return service._Authorizer(self.ctx, self.authority).problems(sha256, captures)

    def _copies(self, store, sha256: str) -> list[dict]:
        """Every stored copy of these bytes in ``store``'s partition, as captures for ``_withheld``."""
        return [{"retrieval_id": r.retrieval_id} for r in store.list(authority=self.authority, sha256=sha256)]

    def _retrieval_withheld(self, retrieval_id) -> list[str] | None:
        """For stored content that names one original: why it may not be shown now ([] if it may), or None if no
        readable partition stores that original (nothing to check it against). Every copy of its bytes in its
        partition decides, as for the original itself."""
        if not isinstance(retrieval_id, str) or not HEX32.fullmatch(retrieval_id):
            return None
        try:
            holder, retrieval = self.ctx.find_original(retrieval_id, authority=self.authority)
            return self._withheld(retrieval.sha256, self._copies(holder, retrieval.sha256))
        except StoreError as error:
            return None if error.code == "not_found" else [error.code]

    def _result_withheld(self, sha256, *, index_scope=None, sources=None, retrieval_id=None) -> list[str] | None:
        """For a saved search result: why it may not be shown now ([] if it may), decided in the partition it
        came from and over the sources it names, never over another partition's copy of the same bytes (a
        permitted public copy does not release a result of a private one). ``index_scope`` and ``sources``: as
        ``documents search --json`` saves them; ``retrieval_id``: as ``scripts/compare_search.py`` saves it.
        None if the result cannot be traced to a stored original of one partition (old data): never shown."""
        if not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256):
            return None
        if retrieval_id is not None and not sources:
            sources = [{"retrieval_id": retrieval_id}]
        if not isinstance(sources, list) or not sources:
            return None
        try:
            holders = set()
            for source in sources:
                rid = source.get("retrieval_id") if isinstance(source, dict) else None
                if not isinstance(rid, str) or not HEX32.fullmatch(rid):
                    return None
                holder, retrieval = self.ctx.find_original(rid, authority=self.authority)
                if retrieval.sha256 != sha256:
                    return None
                holders.add(holder.scope)
            if len(holders) != 1 or (index_scope is not None and holders != {index_scope}):
                return None  # not traceable to exactly the partition it says it came from
        except StoreError as error:
            return None if error.code == "not_found" else [error.code]
        return self._withheld(sha256, sources)

    @staticmethod
    def _shown(problems: list[str] | None) -> bool:
        """Stored content is shown only if the original it names, in its partition, permits it now. Content that
        names no stored original cannot be checked and is never shown; a "demo" mark inside a file is a label,
        not a permission. Synthetic data comes from a trusted origin of its own: the ``review-demo`` workspace
        (``scripts/review_demo.py``), whose fictional originals are stored and checked like any other."""
        return problems == []

    def _indexed(self, sha256: str):
        """The chunks of a document as indexed, for every readable index whose record may be shown now (per
        index record, as the search decides); nothing if it is blocked or no longer permitted."""
        for _, index in service.readable_indexes(self.ctx):
            chunks = index.chunk_locations(sha256)
            record = next((d for d in index.documents() if d["sha256"] == sha256), {}) if chunks else {}
            if chunks and not self._withheld(sha256, record.get("captures", [])):
                yield chunks

    def overview(self) -> dict:
        # counted only what may be shown now, per index record as the search decides (blocks included)
        authorizer = service._Authorizer(self.ctx, self.authority)
        documents = [(scope, d) for scope, index in service.readable_indexes(self.ctx) for d in index.documents()
                     if not authorizer.problems(d["sha256"], d.get("captures", []))]
        model = service.own_index(self.ctx).embedding_model() or {}
        return {"label": self.ctx.label, "scope": self.ctx.scope, "documents": len(documents),
                "chunks": sum(d["chunk_count"] for _, d in documents), "analyses": len(self.analyses()),
                "runs": len(self.runs()), "embedding_model": model.get("model")}

    # -- search -----------------------------------------------------------------------
    def search(self, query: str, *, match: str = "all", limit: int = 20) -> dict:
        try:
            return service.search(self.ctx, query, authority=self.authority, limit=limit, match=match)
        except (QueryError, StoreError) as error:  # StoreError: blocks unreadable, or protection kept changing
            raise ReviewError(str(error)) from None

    # -- chunks -----------------------------------------------------------------------
    def chunk(self, chunk_id: str) -> dict:
        """The chunk with neighbours, document metadata and its sources; withheld (with the
        reasons) when an original no longer permits disclosure."""
        for scope, index in service.readable_indexes(self.ctx):
            window = index.chunk_window(chunk_id)
            if window is None:
                continue
            captures = window["document"].get("captures", [])
            problems = self._withheld(window["chunk"]["sha256"], captures)
            if problems:
                return {"chunk_id": chunk_id, "withheld": sorted(set(problems))}
            return {**window, "index_scope": scope, "sources": captures,
                    "index_version": self.index_version(window["document"])}
        raise ReviewError(f"chunk {chunk_id} is not in the document index of {self.ctx.label}")

    def index_version(self, document: dict) -> dict:
        model = service.own_index(self.ctx).embedding_model() or {}
        return {"index_format": FORMAT_VERSION, "processing_digest": document.get("processing_digest"),
                "engine": document.get("engine"), "engine_version": document.get("engine_version"),
                "embedding_model": model.get("digest")}

    def chunks_for(self, sha256: str, *, byte_range=None, quote: str | None = None) -> list[dict]:
        """Chunks of a document that hold a piece of evidence: by overlapping original byte
        ranges where the index has them, otherwise by finding the quotation in the chunk
        text (method stated with every result)."""
        out = []
        for chunks in self._indexed(sha256):
            if byte_range and all(c["byte_start"] is not None for c in chunks):
                start, end = byte_range
                out = [{"chunk_id": c["chunk_id"], "method": "original byte ranges overlap"}
                       for c in chunks if c["byte_start"] < end and c["byte_end"] > start]
            if not out and quote:
                wanted = key(quote)
                out = [{"chunk_id": c["chunk_id"], "method": "quotation found in the chunk text (no byte ranges)"}
                       for c in chunks if wanted and wanted in key(c["text"])]
            if out:
                return out
        return out

    # -- originals --------------------------------------------------------------------
    def original(self, retrieval_id: str) -> dict:
        """Stored original (SHA-256 verified on read) with what it is and how to show it."""
        if not isinstance(retrieval_id, str) or not HEX32.fullmatch(retrieval_id):
            raise ReviewError("invalid retrieval id")
        try:
            holder, retrieval = self.ctx.find_original(retrieval_id, authority=self.authority)
            # every copy of these bytes in the partition asked for must permit now (the strictest decides)
            problems = self._withheld(retrieval.sha256, self._copies(holder, retrieval.sha256))
            if problems:
                raise StoreError(problems[0], "the text of this original is blocked" if problems == ["blocked"]
                                 else "the source's rules do not permit showing it now")
            _, content = holder.read(retrieval_id, authority=self.authority)
        except StoreError as error:
            raise ReviewError(f"original {retrieval_id[:12]}… not available: {error.code}"
                              + (f" ({error})" if str(error) else "")) from None
        kind = content_kind(retrieval.content_type, content)
        text = None
        if kind in ("json", "html", "xml", "text"):
            try:
                text = prepare(content, retrieval.content_type).text
            except (ValueError, LookupError, UnicodeDecodeError):
                text = None
        return {"retrieval": retrieval.describe(), "kind": kind, "content": content, "text": text,
                "related": self.related(retrieval)}

    def related(self, retrieval) -> list[dict]:
        """Other stored originals of the same source record (e.g. the PDF of a DIP text), each only if it may be
        shown now: not blocked, and every copy of its bytes in its partition permits (as for the original)."""
        out = []
        for store in self.ctx.readable():
            try:
                candidates = store.list(authority=self.authority, provider=retrieval.provider)
                out += [r.describe() for r in candidates
                        if r.record_id == retrieval.record_id and r.retrieval_id != retrieval.retrieval_id
                        and not self._withheld(r.sha256, self._copies(store, r.sha256))]
            except StoreError:
                continue
        return out

    def extracted_text(self, sha256: str) -> str | None:
        """The extracted text of a document as indexed (its chunks in order)."""
        chunks = next(self._indexed(sha256), None)
        return "\n\n".join(c["text"] for c in chunks) if chunks else None

    def _verifier(self, retrieval_id: str):
        original = self.original(retrieval_id)
        retrieval = original["retrieval"]
        return Verifier(original["content"], prepare(original["content"], retrieval["content_type"]),
                        retrieval["content_type"]), retrieval

    def _evidence(self, retrieval_id: str | None, quote: str, stored: dict | None) -> dict:
        """Check a quotation against the original now; never trusts a stored result."""
        if not retrieval_id:
            return {"status": "no_source", "verified": False, "method": "no original referenced", "chunks": []}
        try:
            verifier, retrieval = self._verifier(retrieval_id)
        except ReviewError as error:
            return {"status": "original_unavailable", "verified": False, "method": str(error), "chunks": []}
        if stored and stored.get("byte_start") is not None:
            check = verifier.check_location(quote, stored.get("byte_start"), stored.get("byte_end"))
        else:
            check = verifier.check(quote)
        result = check.as_dict()
        byte_range = [check.byte_start, check.byte_end] if check.verified else None
        result["chunks"] = self.chunks_for(retrieval["sha256"], byte_range=byte_range, quote=quote)
        result["sha256"] = retrieval["sha256"]
        return result

    # -- stored AI analyses -----------------------------------------------------------
    def analyses(self) -> list[dict]:
        directory = self.ctx.analyses_dir
        if not directory.is_dir() or directory.is_symlink():
            return []
        out = []
        for path in sorted(directory.glob("*.json")):
            if path.is_symlink() or not HEX32.fullmatch(path.stem):
                continue
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if record.get("scope") != self.ctx.scope:
                continue
            source = record.get("source") or {}
            if self._retrieval_withheld(source.get("retrieval_id")) != []:
                continue  # its original may not be shown now, or is gone: neither its metadata nor its count
            out.append({"analysis_id": path.stem, "source": source, "model": (record.get("model") or {}).get("model"),
                        "findings": len(record.get("findings") or [])})
        return out

    def findings(self, analysis_id: str) -> list[dict]:
        if not HEX32.fullmatch(analysis_id or ""):
            raise ReviewError("invalid analysis id")
        path = self.ctx.analyses_dir / f"{analysis_id}.json"
        if path.is_symlink() or not path.is_file():
            raise ReviewError(f"analysis {analysis_id[:12]}… not found in {self.ctx.label}")
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ReviewError(f"analysis {analysis_id[:12]}… cannot be read") from None
        if not isinstance(record, dict) or record.get("scope") != self.ctx.scope:
            return []  # an analysis of another scope, as in ``analyses``
        rid = (record.get("source") or {}).get("retrieval_id")
        if self._retrieval_withheld(rid) != []:
            return []  # statements, quotations and stored evidence repeat the original: shown only while it may be
        out = []
        for f in record.get("findings") or []:
            content = f.get("content") or {}
            statement = content.get("statement") or content.get("name") or json.dumps(content, ensure_ascii=False)
            out.append({"id": f.get("id"), "type": f.get("type"), "statement": statement, "quote": f.get("quote", ""),
                        "retrieval_id": rid, "stored_evidence": f.get("evidence"),
                        "semantic_support": (f.get("semantic_support") or {}).get("status", "not_assessed"),
                        "evidence": self._evidence(rid, f.get("quote", ""), f.get("evidence"))})
        return out

    # -- saved runs -------------------------------------------------------------------
    def runs(self) -> list[str]:
        if self.runs_dir is None or not self.runs_dir.is_dir() or self.runs_dir.is_symlink():
            return []
        return sorted(p.name for p in self.runs_dir.iterdir()
                      if RUN_NAME.fullmatch(p.name) and p.is_file() and not p.is_symlink())

    def run(self, name: str) -> dict:
        """A saved run by file name: rankings (``queries``) or claims (``claims``)."""
        if name not in self.runs():
            raise ReviewError(f"no saved run named {name!r}")
        path = self.runs_dir / name
        if path.stat().st_size > MAX_RUN_BYTES:
            raise ReviewError(f"run {name} is larger than {MAX_RUN_BYTES // 2**20} MiB")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            raise ReviewError(f"run {name} is not valid JSON") from None
        run_id = path.stem
        # A saved run repeats stored content (statements, quotations, ranked chunk texts). Each entry is checked
        # now against the protection of the original it names, in its own partition; what may not be shown, or
        # cannot be traced, is left out (counted as withheld, a blocked original not even that). "demo" is shown
        # as a label only (``_shown``).
        demo, withheld = bool(data.get("demo")), [0]

        def keep(problems) -> bool:
            if self._shown(problems):
                return True
            withheld[0] += not (problems and "blocked" in problems)
            return False

        def entry_shown(entry) -> bool:
            return keep(self._result_withheld(entry.get("sha256"), index_scope=entry.get("index_scope"),
                                              sources=entry.get("sources"), retrieval_id=entry.get("retrieval_id")))
        if data.get("format") == CLAIMS_FORMAT:
            claims = [{"id": c.get("id"), "statement": c.get("statement", ""), "quote": c.get("quote", ""),
                       "retrieval_id": c.get("retrieval_id"), "fact_id": c.get("fact_id"),
                       "query_id": c.get("query_id"),
                       "evidence": self._evidence(c.get("retrieval_id"), c.get("quote", ""), None)}
                      for c in data.get("claims") or [] if keep(self._retrieval_withheld(c.get("retrieval_id")))]
            return {"run_id": run_id, "kind": "claims", "demo": demo, "label": data.get("label"),
                    "claims": claims, "withheld": withheld[0]}
        if isinstance(data.get("rankings"), dict):           # scripts/compare_search.py
            queries = {qid: {mode: [e for e in entries if isinstance(e, dict) and entry_shown(e)]
                             for mode, entries in modes.items() if isinstance(entries, list)}
                       for qid, modes in data["rankings"].items() if isinstance(modes, dict)}
            return {"run_id": run_id, "kind": "rankings", "model": data.get("model"), "queries": queries,
                    "withheld": withheld[0]}
        if isinstance(data.get("results"), list):             # documents search --json
            entries = [{"rank": r.get("rank"), "chunk_id": r.get("chunk_id"), "sha256": r.get("source_sha256"),
                        "index_scope": r.get("index_scope"), "sources": r.get("sources"),
                        "text": r.get("text", "")} for r in data["results"] if isinstance(r, dict)]
            return {"run_id": run_id, "kind": "rankings", "model": data.get("embedding_model"),
                    "queries": {data.get("query", "query"): {data.get("mode", "words"): [
                        e for e in entries if entry_shown(e)]}}, "withheld": withheld[0]}
        raise ReviewError(f"run {name} has an unknown format")

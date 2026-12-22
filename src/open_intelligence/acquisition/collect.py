"""Provider-neutral acquisition of discovered documents into the original store.

A connector discovers documents (``Discovered``) through its official interface
and describes, per document, the parts to download (``Part``: metadata response,
full text, original file). ``collect`` downloads and stores them:

- Parts already stored with the same provider version marker are not fetched
  again (``unchanged``). A part without a version marker is always fetched
  again, because an unknown version is no proof that nothing changed. Fetched
  bytes identical to a stored original add a retrieval event without a second
  copy (``already_stored``); changed bytes are stored as a new original.
- A failed optional part (e.g. no full text published) is a limitation of the
  document, not a failure of the run.
- With ``required_terms`` a document whose downloaded text contains none of the
  terms is not stored (local keyword filtering for sources without server-side
  search).
- ``restrictions`` apply to every stored original. With ``restrictions_for`` they
  are decided for each fetched original instead, from the address it was requested
  at and the one that served it (e.g. a website's rule on external model processing
  after a redirect); the metadata it returns is recorded with the original.

Keyword matches are counted on the source's own text; they say where a term
occurs, nothing about what the document asserts.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
import json
import re

from open_intelligence.acquisition.http import FailureKind, Fetched, FetchError
from open_intelligence.core.foundation import SourceRestrictions
from open_intelligence.data.original_store import OperatorAuthority, OriginalRecord, OriginalStore, StoreError


@dataclass(frozen=True)
class Part:
    """One original to download for a discovered document."""
    record_kind: str
    url: str
    version: str | None = None     # provider change marker; None = unknown
    optional: bool = False         # missing -> limitation, not failure
    description: str = ""
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Discovered:
    provider: str
    record_id: str                 # official identifier of the document
    title: str
    link: str                      # official human-readable / citable location
    dates: dict                    # named dates, e.g. {"decision_date": ...}; never merged
    parts: tuple[Part, ...]
    metadata: dict = field(default_factory=dict)
    provider_matches: tuple[str, ...] = ()   # match context reported by the provider's search


@dataclass
class Outcome:
    item: Discovered
    status: str = "pending"        # stored | already_stored | unchanged | not_matching | failed | partial
    parts: list = field(default_factory=list)
    limitations: list = field(default_factory=list)
    matches: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        i = self.item
        return {"provider": i.provider, "record_id": i.record_id, "title": i.title, "link": i.link,
                "dates": i.dates, "metadata": i.metadata, "status": self.status, "matches": self.matches,
                "provider_matches": list(i.provider_matches), "parts": self.parts,
                "limitations": self.limitations}


def keyword_matches(text: str, terms: Iterable[str]) -> dict:
    """Case-insensitive occurrence counts of each term (quotes around a term are ignored)."""
    folded = (text or "").casefold()
    counts = {}
    for term in terms:
        needle = term.strip().strip('"').casefold()
        if needle:
            counts[term.strip().strip('"')] = len(re.findall(re.escape(needle), folded))
    return {k: v for k, v in counts.items() if v}


def store_fetched(store: OriginalStore, fetched: Fetched, *, provider: str, record_kind: str, record_id: str,
                  metadata: dict, terms: str, restrictions: SourceRestrictions,
                  authority: OperatorAuthority, content: bytes | None = None,
                  content_type: str | None = None) -> dict:
    """Store one original (``content`` overrides the fetched body for a member of a fetched archive)."""
    meta = dict(metadata)
    meta.update({"terms": terms, "fetch_attempts": fetched.attempts, "redirects": list(fetched.redirects),
                 "response_headers": fetched.headers})
    result = store.put(OriginalRecord(fetched.body if content is None else content, provider, record_kind, record_id,
                                      fetched.requested_url, fetched.final_url, fetched.retrieved_at,
                                      fetched.content_type if content is None else content_type,
                                      fetched.status, meta),
                       restrictions=restrictions, authority=authority)
    r = result.retrieval
    details = {k: metadata[k] for k in ("archive_member", "xml_fields") if metadata.get(k)}
    return {"record_kind": record_kind, "status": "already_stored" if result.already_stored else "stored",
            "retrieval_id": r.retrieval_id, "sha256": r.sha256, "byte_length": r.byte_length,
            "source_url": r.source_url, **({"details": details} if details else {}),
            **({"repaired": True} if result.repaired else {})}   # einstieg-abruf-5: said as in ``cli._store``


def describe(error: Exception) -> str:
    if isinstance(error, FetchError):
        return {FailureKind.NOT_FOUND: "not published at the source (HTTP 404/410)",
                FailureKind.FORBIDDEN: "access refused by the source (HTTP 401/403)",
                FailureKind.RATE_LIMITED: "rate-limited by the source",
                FailureKind.UNAVAILABLE: "source temporarily unavailable",
                FailureKind.TOO_LARGE: "larger than the configured size limit"}.get(
                    error.kind, error.kind.value) + f" ({error.detail})"
    if isinstance(error, StoreError):
        return f"storage failed ({error.code})"
    return f"{type(error).__name__}: {error}"


class Connector:
    """Interface the connectors implement (duck-typed; listed for reference)."""
    provider: str
    terms: str

    def fetch(self, part: Part) -> Fetched: ...

    def extra_parts(self, part: Part, fetched: Fetched) -> list[tuple[Part, bytes, str | None]]:
        """Originals contained in a fetched part (e.g. the XML inside a ZIP archive)."""
        return []

    def text(self, part: Part, content: bytes, content_type: str | None) -> str | None:
        """Plain text of a part for keyword matching, or None if the part has no text."""
        return None


def collect(store: OriginalStore, connector, items: Iterable[Discovered], *, authority: OperatorAuthority,
            restrictions: SourceRestrictions, keywords: tuple[str, ...] = (), required_terms: tuple[str, ...] = (),
            refresh: bool = False, max_documents: int = 30,
            progress: Callable[[Outcome], None] = lambda o: None,
            restrictions_for: Callable[[Fetched], tuple[SourceRestrictions, dict]] | None = None) -> list[Outcome]:
    outcomes = []
    for item in items:
        if len([o for o in outcomes if o.status != "not_matching"]) >= max_documents:
            break
        outcome = Outcome(item)
        outcomes.append(outcome)
        text_parts, pending = [item.title], []
        for part in item.parts:
            previous = None if refresh or part.version is None else store.latest(
                connector.provider, part.record_kind, item.record_id, authority=authority)
            if previous is not None and previous.metadata.get("version") == part.version:
                outcome.parts.append({"record_kind": part.record_kind, "status": "unchanged",
                                      "retrieval_id": previous.retrieval_id, "sha256": previous.sha256,
                                      "byte_length": previous.byte_length, "source_url": previous.source_url})
                if keywords or required_terms:
                    _, content = store.read(previous.retrieval_id, authority=authority)
                    text_parts.append(connector.text(part, content, previous.content_type) or "")
                continue
            try:
                fetched = connector.fetch(part)
            except (FetchError, ValueError) as error:
                note = f"{part.description or part.record_kind}: {describe(error)}"
                if part.optional and isinstance(error, FetchError) and error.kind is FailureKind.NOT_FOUND:
                    outcome.limitations.append(note)
                else:
                    outcome.parts.append({"record_kind": part.record_kind, "status": "failed", "error": note})
                continue
            pending.append((part, fetched, None, fetched.content_type))
            try:
                extras = connector.extra_parts(part, fetched)
            except ValueError as error:
                outcome.parts.append({"record_kind": f"{part.record_kind} content", "status": "failed",
                                      "error": f"{part.description or part.record_kind}: {error}"})
                extras = []
            for extra, content, content_type in extras:
                pending.append((extra, fetched, content, content_type))
        for part, fetched, content, content_type in pending:
            body = fetched.body if content is None else content
            try:
                text = connector.text(part, body, content_type)
            except ValueError as error:
                text = None
                outcome.limitations.append(f"{part.description or part.record_kind}: text not readable ({error})")
            if text is None and part.metadata.get("expects_text"):
                outcome.limitations.append(f"{part.description or part.record_kind}: contains no full text")
            text_parts.append(text or "")
        full_text = "\n".join(text_parts)
        outcome.matches = keyword_matches(full_text, keywords or required_terms)
        if required_terms and not keyword_matches(full_text, required_terms):
            outcome.status = "not_matching"
            progress(outcome)
            continue
        for part, fetched, content, content_type in pending:
            stored, decided = (restrictions, {}) if restrictions_for is None else restrictions_for(fetched)
            metadata = {"document": item.record_id, "title": item.title, "official_link": item.link,
                        "dates": item.dates, **item.metadata, **part.metadata, **decided,
                        "version": part.version}  # the change marker must not be overridden by provider fields
            try:
                outcome.parts.append(store_fetched(store, fetched, provider=connector.provider,
                                                   record_kind=part.record_kind, record_id=item.record_id,
                                                   metadata=metadata, terms=connector.terms,
                                                   restrictions=stored, authority=authority,
                                                   content=content, content_type=content_type))
            except StoreError as error:
                outcome.parts.append({"record_kind": part.record_kind, "status": "failed",
                                      "error": f"{part.record_kind}: {describe(error)}"})
        states = {p["status"] for p in outcome.parts}
        if not states or states == {"failed"}:
            outcome.status = "failed"
        elif "failed" in states:
            outcome.status = "partial"
        elif "stored" in states:
            outcome.status = "stored"
        elif "already_stored" in states:
            outcome.status = "already_stored"
        else:
            outcome.status = "unchanged"
        progress(outcome)
    return outcomes


def json_body(fetched_or_bytes, what: str):
    from open_intelligence.acquisition.common import InvalidResponse
    body = fetched_or_bytes.body if isinstance(fetched_or_bytes, Fetched) else fetched_or_bytes
    try:
        return json.loads(body)
    except (UnicodeDecodeError, ValueError):
        raise InvalidResponse(f"{what}: response is not JSON") from None

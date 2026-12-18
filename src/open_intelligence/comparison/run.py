"""Comparison orders and their execution against the original store."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from open_intelligence import cli_common
from open_intelligence.comparison import history, references, structure
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import reuse
from open_intelligence.documents.source_text import OriginalError, read_permitted, text_of

ORDER_FORMAT = "open-intelligence/comparison-order/v1"
# What a target is in a law's procedure (optional; see CONTEXT.md). A Beschlussempfehlung is
# a committee synopsis, not a complete version (Fassung) of the law.
VERSION_KINDS = ("referentenentwurf", "gesetzentwurf", "beschlussempfehlung", "gesetzesbeschluss")
FASSUNG_KINDS = ("referentenentwurf", "gesetzentwurf", "gesetzesbeschluss")
RESULT_FORMAT = "open-intelligence/comparison/v1"
NOTE = ("Gemeinsamer Wortlaut zeigt, dass Text übereinstimmt. Er zeigt nicht, wer ihn zuerst geschrieben hat, "
        "warum er übernommen wurde oder welche Wirkung er hatte.")
_SHA = re.compile(r"[0-9a-f]{12,64}")

# Words that make up references between legal provisions (German): a passage made only of
# these, numbers and short tokens ("§ 43 Abs. 1 Satz 1 Nr. 1") is marked, not dropped. A
# general heuristic for statute language, not a rule about particular documents.
REFERENCE_WORDS = frozenset(["im", "in", "sinne", "des", "der", "die", "das", "dem", "den", "abs", "absatz", "absatzes", "nr", "nummer", "nummern", "satz", "satzes", "sätze", "buchstabe", "buchstaben", "und", "oder", "sowie", "bis", "vom", "von", "auf", "nach", "gemäß", "gilt", "gelten", "entsprechend", "fällen", "fall", "falle", "art", "artikel", "gesetzes", "gesetz", "einkommensteuergesetzes", "estg", "kstg", "ao", "abgabenordnung", "hgb", "kwg", "ustg", "zu", "zur"])
MIN_CONTENT_TOKENS = 5


class OrderError(OriginalError):
    """A comparison order that is not valid (an original it names that cannot be read is an
    ``OriginalError``)."""


def load_order(path: Path) -> dict:
    return load_order_bytes(Path(path).read_bytes(), str(path))


def load_order_bytes(raw: bytes, path: str = "order") -> dict:
    """An order from its bytes, checked as ``load_order`` checks a file (no file needed)."""
    try:
        order = json.loads(raw)
    except ValueError as error:
        raise OrderError(f"{path}: not JSON ({error})") from None
    if not isinstance(order, dict) or order.get("format") != ORDER_FORMAT:
        raise OrderError(f"{path}: format must be {ORDER_FORMAT}")
    for role in ("sources", "targets"):
        items = order.get(role)
        if not isinstance(items, list) or not items:
            raise OrderError(f"{path}: '{role}' must be a non-empty list")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not item["label"].strip():
                raise OrderError(f"{path}: every entry in '{role}' needs a label")
            if not isinstance(item.get("sha256"), str) or not _SHA.fullmatch(item["sha256"]):
                raise OrderError(f"{path}: {item.get('label')}: sha256 must be 12 to 64 lowercase hex characters")
            date = item.get("date")
            if date is not None and (not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)):
                raise OrderError(f"{path}: {item.get('label')}: date must be YYYY-MM-DD")
            kind = item.get("kind")
            if kind is not None and (role != "targets" or kind not in VERSION_KINDS):
                raise OrderError(f"{path}: {item.get('label')}: kind is only for targets and must be one of "
                                 f"{', '.join(VERSION_KINDS)}")
            pointer = item.get("json_pointer")
            if pointer is not None and (not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) > 300):
                raise OrderError(f"{path}: {item.get('label')}: json_pointer must look like /a/0/b")
    if not isinstance(order.get("title"), str) or not order["title"].strip():
        raise OrderError(f"{path}: title is required")
    for decision in order.get("assignments") or []:
        sides = [decision.get(k) if isinstance(decision, dict) else None for k in ("earlier", "later")]
        if not all(isinstance(s, dict) and isinstance(s.get("sha256"), str) and _SHA.fullmatch(s["sha256"])
                   and isinstance(s.get("unit"), str) for s in sides) or decision.get("decision") not in (
                "same", "different"):
            raise OrderError(f"{path}: every assignment needs earlier/later sha256 and unit and a decision "
                             "of same or different")
    order["_sha256"] = sha256(raw).hexdigest()
    return order


def _location(doc: dict, start: int, end: int) -> dict:
    text = doc["text"]
    found = {"chars": [start, end], "utf8_bytes": [reuse.byte_offset(text, start), reuse.byte_offset(text, end)]}
    if "\f" in text:
        found["pages"] = sorted({text[:start].count("\f") + 1, text[:end].count("\f") + 1})
    return found


def reference_only(text: str) -> bool:
    content = [t.norm for t in reuse.tokens(text)
               if t.norm not in REFERENCE_WORDS and not t.norm.isdigit() and len(t.norm) > 2]
    return len(content) < MIN_CONTENT_TOKENS


OVERLAP = 0.5  # share of a passage that must overlap another to count as the same place


def _overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    shared = min(a[1], b[1]) - max(a[0], b[0])
    return shared > 0 and shared >= OVERLAP * (a[1] - a[0])


NOT_NEW_SHARE = 0.8  # share of a later passage's words found in an earlier version: not new


def _in_earlier(passage: str, earlier: list[str], min_tokens: int) -> bool:
    """Whether at least NOT_NEW_SHARE of the passage's words occur in one of the earlier target texts.
    Page headers and page numbers are left out on both sides (``history.clean``; ``earlier`` is
    already cleaned): a header inside a passage of the earlier version must not make it look new."""
    passage = history.clean(passage)
    words = len(reuse.tokens(passage)) or 1
    for text in earlier:
        found = sum(m.equal_tokens for m in reuse.find(passage, text, min_tokens=min_tokens))
        if found >= NOT_NEW_SHARE * words:
            return True
    return False


def _annotate(sources: list[dict], targets: list[dict], pairs: dict, min_tokens: int) -> None:
    """General markers on every passage, computed from the texts alone:

    - ``new_vs_earlier``: the wording of this passage in the target does not occur in any
      earlier target (targets in the order given, e.g. draft → committee report → law);
      ``None`` for the first target. A cheap test on the source spans selects candidates;
      each candidate's target wording is then searched in the earlier targets (at least
      ``NOT_NEW_SHARE`` of its words found there: not new). Shows where wording appears
      later, not who caused it.
    - ``sources_sharing``: how many sources match the same place in this target; a law's
      title or a widely quoted provision is shared by many.
    """
    probe = max(6, min_tokens // 2)
    cleaned = [history.clean(t["text"]) for t in targets]
    for t_index, target in enumerate(targets):
        places = [(s["key"], tuple(r["target"]["chars"])) for s in sources
                  for r in pairs[(s["key"], target["key"])]["matches"]]
        for source in sources:
            earlier = [tuple(r["source"]["chars"]) for other in targets[:t_index]
                       for r in pairs[(source["key"], other["key"])]["matches"]]
            for row in pairs[(source["key"], target["key"])]["matches"]:
                span = tuple(row["source"]["chars"])
                if t_index == 0:
                    row["new_vs_earlier"] = None
                elif any(_overlaps(span, e) for e in earlier):
                    row["new_vs_earlier"] = False
                else:
                    t0, t1 = row["target"]["chars"]
                    row["new_vs_earlier"] = not _in_earlier(target["text"][t0:t1], cleaned[:t_index], probe)
                place = tuple(row["target"]["chars"])
                row["sources_sharing"] = len({key for key, other in places if _overlaps(place, other)})


def compare(documents: list[dict], *, min_tokens: int = reuse.MIN_TOKENS) -> list[dict]:
    """Every source against every target. ``documents`` carry ``key``, ``role`` and ``text``;
    targets are expected in procedural order (earlier versions first)."""
    sources = [d for d in documents if d["role"] == "source"]
    targets = [d for d in documents if d["role"] == "target"]
    pairs = {}
    for source in sources:
        source_tokens = len(reuse.tokens(source["text"])) or 1
        for target in targets:
            rows = []
            for m in reuse.find(source["text"], target["text"], min_tokens=min_tokens):
                rows.append({**m.as_dict(), "source": _location(source, m.source_start, m.source_end),
                             "target": _location(target, m.target_start, m.target_end),
                             "reference_only": reference_only(source["text"][m.source_start:m.source_end])})
            pairs[(source["key"], target["key"])] = {"source": source["key"], "target": target["key"],
                                                     "matches": rows, "_source_tokens": source_tokens}
    _annotate(sources, targets, pairs, min_tokens)
    for pair in pairs.values():
        rows = pair["matches"]
        substantive = [r for r in rows if not r["reference_only"]]
        new = [r for r in substantive if r["new_vs_earlier"]]
        pair["summary"] = {"passages": len(substantive), "reference_only": len(rows) - len(substantive),
                           "equal_tokens": sum(r["equal_tokens"] for r in substantive),
                           "longest": max((r["equal_tokens"] for r in substantive), default=0),
                           "new_passages": len(new), "new_equal_tokens": sum(r["equal_tokens"] for r in new),
                           "source_share": round(min(1.0, sum(r["source_tokens"] for r in rows)
                                                     / pair.pop("_source_tokens")), 3)}
    return list(pairs.values())


@dataclass
class Result:
    """A comparison: ``record`` (written as ergebnis.json), ``documents`` with their text, and for
    the versions of a law their Verlauf and its Bezüge (shown on the pages, not stored)."""
    record: dict
    documents: list[dict]
    history: history.History | None = None
    references: references.References | None = None

    def renamed(self, ids: dict[str, str]) -> Result:
        """The same result with chain ids (and so page names) changed as ``ids`` says (old -> new),
        as an Auswertungspaket does to keep the page names of one handed out before."""
        if self.history is None or all(old == new for old, new in ids.items()):
            return self
        return Result(self.record, self.documents, self.history.renamed(ids), self.references.renamed(ids))


def run(order: dict, *, store: str | None = None, actor: str, workspace: str | None = None, ctx=None,
        authority=None, text=None) -> Result:
    """Resolve the order's documents and compare them. An adapter hands in the context and the authority it
    works with (``ctx``, ``authority``; B-16); without them they are made from ``store``, ``workspace`` and
    ``actor`` as before. ``text``: where the text of a document comes from (``load``)."""
    ctx, documents = load(order, store=store, actor=actor, workspace=workspace, ctx=ctx, authority=authority,
                          text=text)
    min_tokens = int((order.get("settings") or {}).get("min_tokens", reuse.MIN_TOKENS))
    record = {"format": RESULT_FORMAT, "title": order["title"].strip(), "description": (order.get("description") or "").strip(),
              "order_sha256": order["_sha256"], "case": order.get("case"), "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
              "context": ctx.label, "actor": actor, "method": reuse.VERSION,
              "parameters": {"seed": reuse.SEED, "min_tokens": min_tokens, "max_gap": reuse.MAX_GAP,
                             "reference_only_below_content_tokens": MIN_CONTENT_TOKENS, "overlap": OVERLAP,
                             "not_new_share": NOT_NEW_SHARE},
              "documents": [{k: v for k, v in d.items() if k not in ("text", "reading")} for d in documents],
              "pairs": compare(documents, min_tokens=min_tokens), "note": NOTE}
    versions = versions_of(documents)
    if not versions:
        return Result(record, documents)
    verlauf = history.build(versions, order.get("assignments") or ())
    found = references.find(verlauf, versions, [d for d in documents if d["role"] == "source"], record["pairs"])
    record["history"] = found.into(verlauf.as_dict())
    return Result(record, documents, verlauf, found)


def refusal(ctx, authority, error) -> str:
    """What a message may say of ``error`` of ``load``. An original of the order that may not be shown here now
    (``ScopeContext.show_state``: blocked, withdrawn or deleted, not checkable now) is named by the order's key
    and that state alone, not by its SHA-256 or what a store said of it (Paket 8). An original no readable
    partition holds (deleted, or never stored here, e.g. a mistyped SHA-256 in a hand-written order) is "not stored
    here": the two cannot be told apart, and neither is said to be withdrawn."""
    from open_intelligence.core.foundation import Operation
    from open_intelligence.documents.source_text import FULL_SHA256
    digest = getattr(error, "digest", None)
    if ctx is None or not isinstance(digest, str) or FULL_SHA256.fullmatch(digest) is None:
        return str(error)
    state = ctx.show_state(digest, (Operation.READ,), authority=authority)
    if state == "ok":
        return str(error)
    if state == "withdrawn":
        try:
            held = any(store.list(authority=authority, sha256=digest) for store in ctx.readable() if store.exists())
        except (StoreError, OSError):
            held = True
        if not held:
            return f"document {error.document} is not stored here"
    return f"document {error.document} may not be read here now ({state})"


def versions_of(documents: list[dict]) -> list[history.Version]:
    """The versions (Fassungen) of the law in procedural order; a Beschlussempfehlung is a
    synopsis, not a version."""
    return [history.Version(d["key"], d["kind"], d["date"], d["text"], d["sha256"], d.get("reading"))
            for d in documents if d["role"] == "target" and d["kind"] in FASSUNG_KINDS]


def load(order: dict, *, store: str | None = None, actor: str, workspace: str | None = None,
         roles: tuple[str, ...] = ("source", "target"), ctx=None, authority=None, text=None) -> tuple:
    """(context, documents with text and, for targets with a kind, their structure).

    ``text(retrieval, content, pointer)``: (text, representation) of a document that was read here, if the
    caller holds its text already; None if it does not and the text is to be gained from the bytes
    (``text_of``), as it is without ``text``; it raises if the text may not be gained here. The knowledge
    store hands in its stored text versions (K3a, #198 4.8), so a Verlauf it computes gains no text that is
    stored already."""
    from open_intelligence.core.foundation import Operation
    if authority is None:
        authority = cli_common.operator_authority(actor, {Operation.READ, Operation.PROCESS})
    if ctx is None:
        ctx = cli_common.context(store, workspace)
    # The workspace is the caller's, never one an order file names (B-16): an order that names another one than
    # the caller works in is refused, so no file decides which workspace is read.
    named = order.get("workspace")
    if named is not None:
        from open_intelligence.data.scope import ScopeError
        try:
            same = cli_common.context(ctx.root, named).scope == ctx.scope
        except ScopeError:
            same = False
        if not same:
            raise OrderError(f"the order names the workspace {named!r}, the command works in {ctx.label}; "
                             "nothing is read")
    documents = []
    for role, prefix in (("source", "S"), ("target", "T")):
        if role not in roles:
            continue
        for number, item in enumerate(order[role + "s"], 1):
            try:
                retrieval, content = read_permitted(ctx, authority, item["sha256"])
            except (OriginalError, StoreError, OSError) as error:   # it stays what it is; ``refusal`` decides
                # what a message may name of it
                error.document, error.digest = f"{prefix}{number}", item["sha256"]
                raise
            held = text(retrieval, content, item.get("json_pointer")) if text is not None else None
            text_now, representation = held or text_of(retrieval, content, item.get("json_pointer"))
            documents.append({"key": f"{prefix}{number}", "role": role, "label": item["label"].strip(),
                              "note": (item.get("note") or "").strip(), "link": item.get("link") or retrieval.source_url,
                              "sha256": retrieval.sha256, "retrieval_id": retrieval.retrieval_id,
                              "provider": retrieval.provider, "record_kind": retrieval.record_kind,
                              "record_id": retrieval.record_id, "scope": retrieval.scope,
                              "date": item.get("date") or None, "kind": item.get("kind"),
                              "representation": representation, "chars": len(text_now),
                              "pages": text_now.count("\f") + 1 if "\f" in text_now else None, "text": text_now})
    for document in documents:
        # Versions of a law get their structure (Artikel, Vorschriften, Begründung); a
        # Beschlussempfehlung is a synopsis, so only its report's Begründung sections are read.
        # A version is read once here; its reading goes with the document to ``versions_of``.
        if document["kind"]:
            if document["kind"] == "beschlussempfehlung":
                parsed = structure.parse(document["text"], law_text=False)
            else:
                document["reading"] = history.read(document["text"])
                parsed = document["reading"].structure
            document["structure"] = parsed.as_dict(document["text"])
        # Versions of a law also get their amending instructions and the amended provisions
        # they target ("BGB § 356b"); a Beschlussempfehlung is not read (G1b).
        if document["kind"] in FASSUNG_KINDS:
            document["amendments"] = [
                {"article": i.article, "number": i.number, "sub": i.sub, "law": i.law, "abbreviation": i.abbreviation,
                 "kind": i.kind, "target": i.target, "unit": i.unit_key, "head": i.head, "start": i.start,
                 "end": i.end, "byte_start": reuse.byte_offset(document["text"], i.start),
                 "byte_end": reuse.byte_offset(document["text"], i.end),
                 **({"number_inferred": True} if i.number_inferred else {}),
                 **({"head_moved": True} if i.head_moved else {})}
                for i in document["reading"].instructions]
    return ctx, documents

"""Source marks of an article resolved against a case, and their binding to an approval (B4).

A mark names a case document by its key (``[[S16]]``), a quote in it (``[[S16 > "Zitat"]]``) or a
Vorschrift of the case's Verlauf (``[[MinStG § 87]]``). Keys like S16 and T3 are positions in the
case's order and move when members are added or removed, so an approval records what each mark
meant when it was given: the case, the SHA-256 (and text field) of the document, the quote's place
and the SHA-256 of the text it was found in, and for a Vorschrift the SHA-256 of every Fassung its
Verlauf was computed from and a digest of the computed finding. An export compares the marks as they
resolve now with that binding; a different document, place or finding means the approval must be
reviewed again.
"""

from __future__ import annotations

import re
import unicodedata

from open_intelligence.cases.report import mark_place, mark_spans, token_kind, token_spans
from open_intelligence.cases.store import CaseError, CaseStore
from open_intelligence.core.foundation import digest
from open_intelligence.data.original_store import StoreError
from open_intelligence.documents import source_text
from open_intelligence.knowledge import texts
from open_intelligence.knowledge.history_refs import canonical
from open_intelligence.knowledge.store import TEXT_MARK

QUOTE = re.compile(r'^(\w+)\s*>\s*["„“](.+?)["“”]$', re.S)
DOC = re.compile(r"^[ST]\d+$")
CLAIM = re.compile(r"^A\d+$")
SHARE = re.compile(r"^G:")  # a share another workspace gave this one (C2.2); checked by ``knowledge.shared``


def seen(text: str | None) -> str:
    """What a reader sees of a text, read only to look for the opening of a mark (``opens_mark``): the text in
    NFC, without the invisible format characters (Unicode category Cf: zero width space and joiners, soft
    hyphen, word joiner, byte order mark …), which a page does not show between two ``[``. Not how wordings are
    compared (``knowledge.store.wording_norm``, Paket 2c: NFC and markup only); look-alike brackets (U+FF3B,
    U+27E6) stay what they are, as a page never reads them as a mark. An ASCII text is its own NFC and holds no
    character of category Cf: it is returned as it is, without reading it character by character."""
    if text is None or text.isascii():
        return text or ""
    return "".join(c for c in unicodedata.normalize("NFC", text or "") if unicodedata.category(c) != "Cf")


def opens_mark(text: str | None) -> bool:
    """Whether a text shown as it stands (a field beside the text of an article: a title given beside it, the
    tools, a purpose, a label) holds ``[[`` as a reader sees it (``seen``): such a field is shown as plain text,
    so a page would show the opening of a mark that no check read (Paket 9)."""
    return "[[" in seen(text)


def source_mark(token: str) -> str | None:
    """What a token of running text (``cases.report.token_spans``) names if it is a source mark: the mark
    without its brackets and without a shown text, white space at its ends removed (``S16``,
    ``S16 > "Zitat"``, ``MinStG § 87``). ``None`` for a link, a code span, a claim mark and a share mark.

    The one reading of a source mark: the checks (``specs``, so ``resolve``, the binding of an approval and the
    preflight of an export) and the pages (``knowledge.export``) both ask here, so a page shows no source mark
    the checks read otherwise. The whole mark is what counts: the key of the document **and** the wording of
    the quote."""
    if token_kind(token) != "mark":
        return None
    spec = token[2:-2].partition("|")[0].strip()
    return None if CLAIM.fullmatch(spec) or SHARE.match(spec) else spec


def specs_in(part: str) -> list[str]:
    """The source marks of one part of a text that a page shows on its own (a paragraph with its lines joined,
    a list item, a heading, one cell of a table), in order: its tokens are read as the page reads them, so a
    link or a code span that begins first takes its characters, and a mark may run over the joined lines. A part
    without ``]]`` holds no mark (every mark token ends with it) and is not read in tokens."""
    if "]]" not in part:
        return []
    found = (source_mark(part[start:end]) for start, end in token_spans(part))
    return [spec for spec in found if spec is not None]


def specs_in_plain_text(text: str) -> list[str]:
    """The source marks in a text that is shown as it stands, without tokens: a title (``<h1>``, ``<title>``, the
    list of a collection). There a code span or a link takes nothing, so every ``[[…]]`` of the text counts
    (``cases.report.mark_spans``) beside what ``specs_in`` reads; the same ``source_mark`` says what each names."""
    found = [source_mark(text[start:end]) for start, end in mark_spans(text)]
    return list(dict.fromkeys([spec for spec in found if spec is not None] + specs_in(text)))


def specs(body: str) -> list[str]:
    """The source marks of an article body (claim marks ``[[A7]]`` and share marks ``[[G:…]]`` excluded), in
    order, each once, without the shown text: those of every part the pages show (``articles.parts``, the
    blocks of ``cases.report.markdown_blocks``), read as the pages read them (``specs_in``). Before K3a the
    body was read line by line, so a mark over two lines of a paragraph, or behind a link that takes a ``[[``,
    was shown by the page and never checked (#201). In time that grows with the text and no faster."""
    from open_intelligence.knowledge.articles import parts  # articles imports this module
    return list(dict.fromkeys(spec for part in parts(body) for spec in specs_in(part)))


def documents(ctx, case: str) -> dict[str, dict]:
    """The case's confirmed documents by key (S1 …, T1 …), as the case pages number them."""
    order = CaseStore(ctx).order(case, workspace=None, need=())
    docs = {}
    for role, prefix in (("sources", "S"), ("targets", "T")):
        for number, item in enumerate(order[role], 1):
            docs[f"{prefix}{number}"] = item
    return docs


def offered_documents(ctx, case: str, *, authority) -> dict[str, dict]:
    """The case's documents a person may pick now (the pickers of the case and claim pages): those of
    ``documents`` whose original may be shown here now (``CaseStore.show_states``, the rule of
    ``members_shown``), under the same keys; a hidden one is left out and the numbers of the others do not move."""
    docs = documents(ctx, case)
    states = CaseStore(ctx).show_states((d["sha256"] for d in docs.values()), authority)
    return {key: d for key, d in docs.items() if states[d["sha256"]] == "ok"}


def labels_by_a_person(ctx, case: str) -> set[str]:
    """The originals (SHA-256) of the case's members whose label a person typed (the one definition,
    ``CaseStore.typed_label``): such a label is a field a person wrote and is held to every rule of a field
    (``articles.field_obstacles``), ``[[`` included; a label a source gave is not (Paket 9)."""
    return {m.sha256 for m in CaseStore(ctx).compared(case) if CaseStore.typed_label(m)}


def _key(label: str) -> str:
    return " ".join(label.replace("§", " § ").lower().split())


def _chain_label(chain: dict) -> str:
    if chain.get("label"):
        return chain["label"]
    number = next(s for s in reversed(chain["steps"]) if s and "number" in s)["number"]
    return number if str(number).startswith("Anlage") else f"§ {number}"


def _finding(record: dict, spec: str) -> dict | None:
    """The chain of a Vorschrift (or geänderte Vorschrift) named ``spec`` in a comparison result."""
    history = record.get("history") or {}
    documents_by_key = {d["key"]: d for d in record.get("documents") or []}
    wanted = _key(spec)
    for part in (history, history.get("amended") or {}):
        for chain in part.get("chains") or []:
            if _key(_chain_label(chain)) != wanted:
                continue
            finding = {k: v for k, v in chain.items() if k not in ("id", "statements", "references")}
            inputs = [documents_by_key[v]["sha256"] for v in part.get("versions") or [] if v in documents_by_key]
            return {"kind": "provision", "label": _chain_label(chain), "inputs": inputs,
                    "finding_sha256": digest(canonical(finding).encode()), "method": history.get("method")}
    return None


def resolve(knowledge, body: str, case: str | None) -> tuple[dict[str, dict], list[str]]:
    """({spec: what it means now}, obstacles). Quotes are looked up in the stored text version of the
    document (``knowledge.stored_text``: the original is read and checked now, its text is not gained again),
    and ``text_sha256``, ``tool``, ``tool_version`` and ``chars`` are those of that text version. A document
    without a stored text version is an obstacle where the store gains no text (the Redaktion), like a
    document that cannot be read. Vorschriften are looked up in the case's Verlauf computed now
    (``knowledge.compute``, so a caller may reuse one computation)."""
    wanted, obstacles, resolved = specs(body), [], {}
    if not wanted:
        return {}, []
    if not case:
        return {}, ["the text has source marks but names no case"]
    try:
        docs = documents(knowledge.ctx, case)
    except CaseError as error:
        return {}, [f"case {case}: {error}"]
    text_by_key, record = {}, None
    for spec in wanted:
        quote = QUOTE.match(spec)
        key = quote.group(1) if quote else spec if DOC.match(spec) else None
        if key is not None:
            doc = docs.get(key)
            if doc is None:
                obstacles.append(f"{mark_place(spec)}: case {case} has no confirmed document {key}")
                continue
            entry = {"kind": "document", "key": key, "label": doc["label"], "sha256": doc["sha256"],
                     "pointer": doc.get("json_pointer", ""), "link": doc.get("link", "")}
            if quote:
                if key not in text_by_key:
                    try:
                        text_by_key[key] = knowledge.stored_text(doc["sha256"], entry["pointer"], TEXT_MARK)
                    except (source_text.OriginalError, StoreError, ValueError, OSError) as error:
                        obstacles.append(f"{mark_place(spec)}: document {key} cannot be read now: {error}")
                        continue
                version, whole = text_by_key[key]
                text = " ".join(quote.group(2).split())
                found = source_text.quote_pattern(text, version["representation"]).search(whole)
                if found is None:
                    obstacles.append(f"{mark_place(spec)}: the quote is not in the text of {key}")
                    continue
                entry.update(kind="quote", quote=text, chars=list(found.span()),
                             page=texts.page_of(whole, found.start()), text_sha256=version["sha256"],
                             tool=version["tool"], tool_version=version["tool_version"])
            resolved[spec] = entry
            continue
        if record is None:
            try:
                record = knowledge.compute(case, knowledge.authority.actor)
            except (source_text.OriginalError, CaseError, StoreError, OSError, ValueError) as error:
                obstacles.append(f"{mark_place(spec)}: the Verlauf of case {case} cannot be computed: {error}")
                record = {}
        finding = _finding(record, spec) if record else None
        if finding is None:
            obstacles.append(f"{mark_place(spec)}: unknown mark, no document or Vorschrift of case {case}")
            continue
        resolved[spec] = finding
    return resolved, obstacles


def hidden_places(knowledge, resolved: dict[str, dict]) -> list[str]:
    """Obstacles for the quote marks of ``resolve`` whose place is the place of a hidden quote, lies within it or
    holds it whole
    (``KnowledgeStore.hidden_place``; #207, Paket 2d, r3-wege-2): such a place is shown nowhere. Asked where an
    approval or an export resolves the marks. Names the document key, never the wording."""
    found = []
    quotes = [(spec, entry) for spec, entry in resolved.items() if entry.get("kind") == "quote"]
    if not quotes or not knowledge.path.is_file():      # no knowledge database yet: nothing is hidden in it
        return found
    try:
        with knowledge._db() as db:
            for spec, entry in quotes:
                hidden = knowledge.hidden_place(db, entry["sha256"], entry["text_sha256"], entry["chars"],
                                                entry["quote"])
                if hidden:
                    found.append(f"[[{entry['key']} > …]]: the quoted place is, lies within or holds {hidden}")
    except StoreError as error:
        found.append(f"what is hidden in this workspace cannot be read now ({error})")
    from open_intelligence.knowledge.articles import HiddenWordings, PublicUnchecked   # it imports this module
    try:        # and those of the public area, whose blocks count in every workspace
        there = HiddenWordings(knowledge, False).places_there(
            (entry["sha256"], entry["text_sha256"], entry["chars"], entry["quote"]) for _, entry in quotes)
        found += [f"[[{entry['key']} > …]]: the quoted place is, lies within or holds {hidden}"
                  for (_, entry), hidden in zip(quotes, there, strict=True) if hidden]
    except PublicUnchecked as error:
        found.append(f"the text {error.reason}")
    return found


# The fields that must not change between approval and export.
_BOUND = {"document": ("sha256", "pointer"), "quote": ("sha256", "pointer", "chars", "text_sha256"),
          "provision": ("inputs", "finding_sha256")}


def differences(bound: dict, now: dict) -> list[str]:
    """How the marks resolve now against what they meant at approval."""
    found = []
    for spec, then in (bound or {}).items():
        current = now.get(spec)
        if current is None:
            found.append(f"{mark_place(spec)} no longer resolves")
        elif current["kind"] != then["kind"] or any(current.get(f) != then.get(f) for f in _BOUND[then["kind"]]):
            found.append(f"{mark_place(spec)} means something else than at approval (document, place or finding changed)")
    for spec in set(now) - set(bound or {}):
        found.append(f"{mark_place(spec)} was not bound at approval")
    return found

"""Experimental method ``analysis-sections``: one request per content section, evidence by line ids.

Built from the existing parts, no second document model:

- sections are the groups of ``segments.batches`` over the heuristic layout segments (a heading
  stays with the following block, a recognizable question with its answer), bounded by
  ``SECTION_BUDGET`` characters of the section's own text (context is not counted, so a long
  speaker hint does not split the document into tiny sections); a larger single unit becomes its own section,
  nothing is cut. Sections that hold only running page headers are skipped (recorded);
- every line of the document has its ``lines`` id; a section shows its own lines (targets) and,
  separately, context lines: the segments ``segments`` lists as context (heading, speaker hint,
  previous block) and the document head (the first ``HEAD_LINES`` lines of page 1);
- the model names ``evidence_lines`` (must lie in the section's own lines) and ``context_lines``
  (may lie in context or section). The code cuts both from the stored text with ``lines``.
  Evidence and context are stored apart (``evidence_pieces`` / ``context_pieces``) and context
  never becomes evidence. An invalid evidence range rejects the item; an invalid context range
  is dropped and counted, the item stays judged on its evidence;
- statements of all sections are merged with their section and request recorded; nothing is
  deduplicated or rewritten, and there is no summary. ``text`` is a model proposal
  (``text_status``); the original wording is in the evidence pieces.

Semantic support and independent corroboration stay ``not_assessed``.
"""

from __future__ import annotations

from collections import Counter
import re

from open_intelligence.bench import lines, schema, segments

VERSION = "line-sections/v1"
SECTION_BUDGET = 3000
HEAD_LINES = 10
CATEGORIES = schema.CATEGORIES[:-1] + ("demand", "other")
REASONS = lines.REASONS + ("not_supplied",)
TEXT_STATUS = "ai_proposal_original_in_evidence"


def sections(doc, seg_items: list[dict], line_items: list[dict], budget: int = SECTION_BUDGET) -> list[dict]:
    """Sections with their target and context line numbers (1-based), in document order."""
    first = doc.entry["pages"][0]["number"]
    head = {l["number"] for l in line_items if l["page"] == first and l["number"] <= HEAD_LINES}

    def numbers(parts):
        return {l["number"] for l in line_items for s in parts if s["char_start"] <= l["char_start"] < s["char_end"]}
    result = []
    for material, targets in segments.batches(seg_items, budget, allow_oversized=True,
                                              size=lambda material, targets: sum(len(t["text"]) for t in targets)):
        target_lines = numbers(targets)
        context_lines = (numbers([s for s in material if s not in targets]) | head) - target_lines
        skipped = all(s["type"] == "page_header" for s in targets) or not target_lines
        result.append({"index": len(result) + 1, "segment_ids": [s["id"] for s in targets],
                       "target_lines": sorted(target_lines), "context_lines": sorted(context_lines),
                       "skipped": "only page headers" if skipped else None})
    return result


def _indent(doc, line: dict) -> str:
    start = max(doc.text.rfind("\n", 0, line["char_start"]), doc.text.rfind("\f", 0, line["char_start"])) + 1
    prefix = doc.text[start:line["char_start"]]
    return prefix if not prefix.strip() else ""


def _block(doc, line_items: list[dict], chosen: list[int]) -> list[str]:
    out, page, previous = [], None, None
    for number in chosen:
        line = line_items[number - 1]
        if line["page"] != page:
            page = line["page"]
            out.append(f"=== Dokument {doc.doc_id} | PDF-Seite {page} ===")
        elif previous is not None and number != previous + 1:
            out.append("[…]")
        out.append(f"{line['id']}| {_indent(doc, line)}{doc.text[line['char_start']:line['char_end']]}")
        previous = number
    return out


def render(doc, line_items: list[dict], section: dict) -> str:
    return "\n".join(["<<<KONTEXT ANFANG>>>", *_block(doc, line_items, section["context_lines"]), "<<<KONTEXT ENDE>>>",
                      "<<<ABSCHNITT ANFANG>>>", *_block(doc, line_items, section["target_lines"]),
                      "<<<ABSCHNITT ENDE>>>"]) + "\n"


def response_schema() -> dict:
    result = lines.response_schema()
    base = result["properties"]["statements"]["items"]["properties"]
    ranges = base["evidence_lines"]
    statement = {"evidence_lines": ranges, "context_lines": ranges, "text": base["text"],
                 "category": {"type": "string", "enum": list(CATEGORIES)}, "speaker": base["speaker"],
                 "actor": {"type": "string"}, "negated": {"type": "boolean"},
                 "qualifications": {"type": "array", "items": {"type": "string"}},
                 "entities": base["entities"], "numbers": base["numbers"], "dates": base["dates"],
                 "uncertainty": base["uncertainty"]}
    result["properties"]["statements"]["items"] = {"type": "object", "additionalProperties": False,
                                                   "required": list(statement), "properties": statement}
    result["title"] = "open-intelligence/bench-analysis-sections/v1"
    for key in ("contradictions", "summary"):
        result["properties"].pop(key)
        result["required"].remove(key)
    return result


def normalize(data) -> dict:
    result = lines.normalize({**data, "summary": "", "contradictions": []} if isinstance(data, dict) else data)
    result["schema_problems"] = [p for p in result["schema_problems"]
                                 if p not in ("missing key summary", "missing key contradictions")]
    result.pop("summary", None)
    result.pop("summary_status", None)
    originals = [s for s in schema._list(data.get("statements"))
                 if isinstance(s, dict) and schema._text(s.get("text") or s.get("statement"))] if isinstance(data, dict) else []
    for item, raw in zip(result["statements"], originals):
        item["category"] = schema._choice(raw.get("category"), CATEGORIES, "other")
        item["actor"] = schema._text(raw.get("actor"), 200)
        item["negated"] = raw.get("negated") if isinstance(raw.get("negated"), bool) else None
        item["qualifications"] = [schema._text(q, 300) for q in schema._list(raw.get("qualifications"))[:10]
                                  if schema._text(q, 300)]
        item["context_lines"] = raw.get("context_lines") if isinstance(raw.get("context_lines"), list) else []
        item["text_status"] = TEXT_STATUS
    return result


def attach(output: dict, corpus, doc, line_items: list[dict], section: dict, counts: Counter):
    """Resolve evidence and context of one section's items in place and count them."""
    targets = set(section["target_lines"])
    supplied = targets | set(section["context_lines"])
    for kind in ("statements", "entities", "relations"):
        for item in output.get(kind) or []:
            lines.attach(item, corpus, doc, line_items, allowed=targets)
            item["section"] = section["index"]
            counts["items"] += 1
            counts[f"{kind}_items"] += 1
            state = ("accepted" if item["evidence"]["valid"] else
                     "no_reference" if item["evidence"]["status"] == "no_line_reference" else "rejected")
            counts[state] += 1
            counts[f"{kind}_{state}"] += 1
            for check in item["line_checks"]:
                counts["ranges"] += 1
                counts["ranges_valid"] += check["valid"]
                if not check["valid"]:
                    counts[f"invalid_{check['reason']}"] += 1
            for piece in item["evidence_pieces"]:
                counts["pieces"] += 1
                counts["pieces_exact"] += piece["bytes_identical"] and piece["page_matches_position"]
                counts["pieces_independently_exact"] += piece["independent_check"]["status"] == "exact"
            if kind != "statements":
                continue
            raw = item.get("context_lines") or []
            context_checks = [lines.check_range(r, line_items, supplied) for r in raw[:lines.MAX_RANGES]]
            item["context_checks"] = context_checks
            item["context_pieces"] = [{**p, "role": "context, not evidence"} for c in context_checks if c["valid"]
                                      for p in lines.pieces(doc, line_items, *c["lines"])]
            counts["context_ranges"] += len(context_checks)
            counts["context_ranges_invalid"] += sum(not c["valid"] for c in context_checks) + max(0, len(raw) - lines.MAX_RANGES)


def summarize(counts: Counter, plan: list[dict]) -> dict:
    result = {k: counts.get(k, 0) for k in ("items", "accepted", "rejected", "no_reference", "ranges", "ranges_valid",
                                           "pieces", "pieces_exact", "pieces_independently_exact", "context_ranges",
                                           "context_ranges_invalid")}
    result["invalid_ranges"] = {r: counts.get(f"invalid_{r}", 0) for r in REASONS}
    result["by_kind"] = {k: {s: counts.get(f"{k}_{s}", 0) for s in ("items", "accepted", "rejected", "no_reference")}
                         for k in ("statements", "entities", "relations")}
    result["sections"] = len(plan)
    result["sections_requested"] = sum(not s["skipped"] for s in plan)
    result["valid"] = result["accepted"]
    return result


def statement_id(section: int, raw_id: str) -> str:
    return f"S{section}-" + re.sub(r"[^A-Za-z0-9.-]", "", raw_id or "A")[:20]

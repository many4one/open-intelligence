"""Run one test: a model analyses a whole document, or answers a question from stated material.

Methods (each recorded with exactly what text the model was given):

- ``analysis-full``: one request with the complete document. Refused, never shortened, if it
  does not fit the model's context window.
- ``analysis-structured``: the document in consecutive page groups that fit the window; the
  statements of all parts are merged. For long documents and small windows.
- ``analysis-segments``: layout segments with explicit context references and separate supporting quotations.
- ``analysis-lines`` (experimental): the complete document with numbered lines; the model names line
  ranges as evidence, the code cuts the quotations and pages (``bench.lines``).
- ``analysis-sections`` (experimental): one request per content section (``bench.sections``) with
  context lines; evidence by line ids as in ``analysis-lines``; merged statements, no summary.
- ``qa-full``: the question with the complete text of the chosen documents.
- ``qa-pages``: whole pages chosen by BM25 over the question's words up to a character budget
  (``research.reading.select_pages_bm25``), a retrieval stand-in that needs no index.
- ``qa-passages``: passages from outside, e.g. an OpenSearch result list (``--passages``).
- ``qa-structured``: stage 1 analyses every document (or reuses stored analysis runs); stage 2
  answers from the verified statements only.

The record keeps the provided context as character ranges of the corpus text, so a missing
fact can later be attributed to "not provided" or "provided but not used" (``metrics``).
Every request passes the cost ledger first; a paid model without a limit does not start.
"""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from importlib import resources
import json
import os
from pathlib import Path
import re
import secrets

from open_intelligence.bench import catalog, lines, schema, sections, segments, validate
from open_intelligence.bench.adapters import ModelEntry
from open_intelligence.bench.corpus import Corpus, CorpusDocument
from open_intelligence.research import reading
from open_intelligence.research.budget import BudgetError, Ledger, Prices, prior_spent
from open_intelligence.research.model import ResearchError
from open_intelligence.research.verify import unsupported_numbers

RUN_FORMAT = "open-intelligence/bench-run/v1"
PROMPT_VERSION = "bench-prompts/v1"
ANALYSIS_METHODS = ("analysis-full", "analysis-structured", "analysis-segments", "analysis-lines", "analysis-sections")
QA_METHODS = ("qa-full", "qa-pages", "qa-passages", "qa-structured")
METHODS = ANALYSIS_METHODS + QA_METHODS
DEFAULT_TOTAL_LIMIT_USD = 5.0


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def prompt(name: str) -> str:
    return resources.files("open_intelligence.bench").joinpath(f"prompts/{name}.txt").read_text(encoding="utf-8")


def render_pages(doc: CorpusDocument, numbers: list[int] | None = None) -> str:
    pages = [p for p in doc.pages.pages if numbers is None or p.number in numbers]
    return "\n".join(f"=== Dokument {doc.doc_id} | PDF-Seite {p.number} | SHA-256 {doc.entry['pdf_sha256'][:12]} ===\n"
                     f"{p.text.rstrip()}\n" for p in pages)


def page_groups(doc: CorpusDocument, part_chars: int) -> list[list[int]]:
    """Consecutive pages in groups of at most ``part_chars`` characters. A single page that is
    larger is refused: nothing is cut."""
    groups, current, used = [], [], 0
    for page in doc.pages.pages:
        size = len(page.text) + 80
        if size > part_chars:
            raise ResearchError("too_large", f"{doc.doc_id} page {page.number} has {size:,} characters; the part "
                                             f"limit is {part_chars:,}. Use a larger context window")
        if current and used + size > part_chars:
            groups.append(current)
            current, used = [], 0
        current.append(page.number)
        used += size
    return groups + ([current] if current else [])


def part_budget_chars(entry: ModelEntry, max_output_tokens: int, system_chars: int) -> int:
    if not entry.context_window:
        return 10 ** 9
    tokens = entry.context_window - max_output_tokens - 400      # context_plan adds 300 tokens of slack
    return max(0, int(tokens * catalog.CHARS_PER_TOKEN) - system_chars - 400)


class _Recorder:
    """Passes requests to the adapter and keeps the latest reply for the run record."""

    def __init__(self, adapter):
        self.adapter, self.reply = adapter, None

    @property
    def last_attempts(self):
        return self.adapter.last_attempts

    def check_input_kept(self, reply, chars):
        return self.adapter.check_input_kept(reply, chars)

    def complete(self, messages, *, max_output_tokens):
        self.reply = None
        self.reply = self.adapter.complete(messages, max_output_tokens=max_output_tokens)
        return self.reply


class Session:
    """One run: the adapter, its cost ledger and the archive of its requests."""

    def __init__(self, adapter, out_dir: Path, *, run_id: str, max_cost_usd: float | None = None,
                 total_limit_usd: float = DEFAULT_TOTAL_LIMIT_USD, max_output_tokens: int | None = None,
                 allow_unverified_prices: bool = False):
        entry: ModelEntry = adapter.entry
        self.adapter, self.entry, self.run_id, self.out_dir = adapter, entry, run_id, Path(out_dir)
        self.max_output_tokens = max_output_tokens or entry.max_output_tokens
        prices, total = None, None
        if entry.location == "api":
            if not entry.prices:
                raise ResearchError("budget", f"{entry.key}: an API model needs prices in the model catalogue")
            if not entry.prices_verified and not allow_unverified_prices:
                raise ResearchError("budget", f"{entry.key}: its prices are not verified against the provider's "
                                              "page. Check them and re-run with --prices-confirmed")
            if max_cost_usd is None or max_cost_usd <= 0:
                raise ResearchError("budget", "an API run needs --max-cost-usd (limit of this run)")
            prices = Prices.from_config(entry.prices)
            try:
                earlier = prior_spent(self.out_dir / "ledger", self.out_dir / "ledger-adjustments.json")
            except BudgetError as error:
                raise ResearchError("budget", str(error)) from None
            total = min(total_limit_usd, earlier["spent_usd"] + max_cost_usd)
            self.prior = earlier
        else:
            self.prior = {"spent_usd": 0.0, "ledgers": []}
        try:
            self.ledger = Ledger(self.out_dir / "ledger" / f"{run_id}.json", ledger_id=run_id, prices=prices,
                                 total_usd=total, prior_spent_usd=self.prior["spent_usd"])
        except BudgetError as error:
            raise ResearchError("budget", str(error)) from None
        self.recorder = _Recorder(adapter)
        self.runner = reading.Runner(self.recorder, self.ledger, None, max_output_tokens={"request": self.max_output_tokens},
                                     max_input_chars=1_200_000, calls_dir=self.out_dir / "calls" / run_id)
        self.chars_sent = 0
        self.raw: list[str] = []
        self.generation_seconds, self.load_seconds, self.memory = 0.0, 0.0, None
        self.prompt_seconds, self.thinking_chars = 0.0, 0

    def request(self, label: str, system: str, user: str, response_schema: dict) -> dict:
        plan = catalog.context_plan(self.entry, len(system) + len(user), self.max_output_tokens)
        if not plan["fits"]:
            raise ResearchError("too_large", f"{label}: about {plan['estimated_input_tokens']:,} input tokens plus "
                                             f"{self.max_output_tokens:,} output tokens exceed the context window of "
                                             f"{plan['context_window']:,}; nothing is cut. Use the structured method "
                                             "or a larger window")
        self.adapter.response_schema = response_schema
        self.chars_sent += len(system) + len(user)
        try:
            return self.runner.request(label, "request", system, user)
        finally:
            self.raw.append(self.recorder.reply.text if self.recorder.reply is not None else "")
            for attempt in self.adapter.last_attempts:
                timings = (attempt.get("response") or {}).get("timings") or {}
                self.generation_seconds += timings.get("eval_duration") or 0.0
                self.load_seconds += timings.get("load_duration") or 0.0
                self.prompt_seconds += timings.get("prompt_eval_duration") or 0.0
                self.thinking_chars += len((attempt.get("response") or {}).get("thinking") or "")
            measured = self.adapter.memory()
            if measured and (self.memory is None or (measured.get("loaded_bytes") or 0) >= (self.memory.get("loaded_bytes") or 0)):
                self.memory = measured

    def usage(self) -> dict:
        calls = self.runner.calls
        prompt_tokens = sum(c.get("prompt_tokens") or 0 for c in calls)
        completion = sum(c.get("completion_tokens") or 0 for c in calls)
        seconds = round(sum(c.get("seconds") or 0 for c in calls), 2)
        basis = self.generation_seconds or seconds
        return {"requests": len(calls), "prompt_tokens": prompt_tokens, "completion_tokens": completion,
                "seconds": seconds,
                "output_tokens_per_second": round(completion / basis, 1) if basis and completion else None,
                "tokens_per_second_basis": "generation time reported by the runtime" if self.generation_seconds
                else "wall time of the requests (includes prompt processing and network)",
                "model_load_seconds": round(self.load_seconds, 2) or None,
                "prompt_processing_seconds": round(self.prompt_seconds, 2) or None,
                "input_tokens_per_second": round(prompt_tokens / self.prompt_seconds, 1) if self.prompt_seconds else None,
                "generation_seconds": round(self.generation_seconds, 2) or None,
                "hidden_reasoning_chars": self.thinking_chars or None,
                "cost_usd": round(self.ledger.spent_usd, 6) if self.ledger.prices else 0.0,
                "cost_basis": "reported usage at full input price" if self.ledger.prices else "local model: no charge",
                "memory": self.memory}


def new_run_id(method: str, entry: ModelEntry, label: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    clean = re.sub(r"[^A-Za-z0-9.]+", "-", f"{method}_{entry.key}_{label}").strip("-")
    return f"{stamp}_{clean}_{secrets.token_hex(2)}"


def _check_permission(session: Session, docs: list[CorpusDocument]):
    if session.entry.location != "api":
        return
    for doc in docs:
        if not doc.external_processing_permitted:
            raise ResearchError("restricted", f"{doc.doc_id}: the source restrictions of this document do not permit "
                                              "external processing; it is not sent to an API")


def _base_record(session: Session, corpus: Corpus, method: str, docs: list[CorpusDocument], system: str) -> dict:
    entry = session.entry
    try:
        identity = session.adapter.identify()
    except ResearchError as error:
        identity = {"error": f"{error.kind}: {error}"}
    return {"format": RUN_FORMAT, "run_id": session.run_id, "created_at": now(), "method": method, "status": "running",
            "corpus": corpus.describe(),
            "documents": [{"doc_id": d.doc_id, "pdf_sha256": d.entry["pdf_sha256"], "text_sha256": d.entry["text_sha256"],
                           "pages": len(d.entry["pages"]), "chars": len(d.text)} for d in docs],
            "model": entry.describe(), "model_identity": identity,
            "prompt": {"version": PROMPT_VERSION, "system_sha256": sha256(system.encode("utf-8")).hexdigest()},
            "disclosure": {"external_transmission": entry.location == "api",
                           "endpoint_host": entry.describe()["endpoint_host"],
                           "authorization": "operator flag --allow-external" if entry.location == "api"
                           else "none needed: the model runs on this machine"}}


def _finish(session: Session, record: dict, output: dict | None, checks: dict | None, error: ResearchError | None):
    record.update(status="failed" if error else "completed", finished_at=now(), usage=session.usage(),
                  calls=session.runner.calls, raw_replies=session.raw, output=output, checks=checks,
                  error=None if error is None else {"kind": error.kind, "message": str(error)})
    record["disclosure"].update(requests=len(session.runner.calls), characters_sent=session.chars_sent)
    session.ledger.close("closed")
    record["ledger"] = {"file": f"ledger/{session.run_id}.json", "spent_usd": round(session.ledger.spent_usd, 6),
                        "limit_usd": session.ledger.total_usd, "prior_spent_usd": session.prior["spent_usd"]}
    path = session.out_dir / "runs" / f"{session.run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return record


def run_analysis(session: Session, corpus: Corpus, doc_id: str, *, method: str = "analysis-full") -> dict:
    doc = corpus.get(doc_id)
    if doc is None:
        raise ResearchError("input", f"document {doc_id} is not in the corpus")
    if method == "analysis-segments":
        return run_segment_analysis(session, corpus, doc)
    if method == "analysis-lines":
        return run_line_analysis(session, corpus, doc)
    if method == "analysis-sections":
        return run_section_analysis(session, corpus, doc)
    system = prompt("analysis")
    _check_permission(session, [doc])
    record = _base_record(session, corpus, method, [doc], system)
    if method == "analysis-full":
        groups = [[p["number"] for p in doc.entry["pages"]]]
    else:
        groups = page_groups(doc, part_budget_chars(session.entry, session.max_output_tokens, len(system)))
    record["context"] = {"kind": "document" if len(groups) == 1 else "page groups", "parts": groups,
                         "ranges": [{"doc_id": doc.doc_id, "char_start": 0, "char_end": len(doc.text)}]}
    merged = {"summary": [], "statements": [], "entities": [], "relations": [], "contradictions": [], "schema_problems": []}
    error = None
    try:
        for index, pages in enumerate(groups, 1):
            note = "" if len(groups) == 1 else (f"Teil {index} von {len(groups)} (PDF-Seiten {pages[0]}–{pages[-1]} "
                                                f"von {len(doc.entry['pages'])}). Analysiere nur diesen Teil.\n")
            user = (f"{note}<<<DOKUMENT ANFANG>>>\n{render_pages(doc, pages)}<<<DOKUMENT ENDE>>>\n"
                    "Gib jetzt das JSON-Objekt zurück.")
            part = schema.normalize_analysis(session.request(f"{doc_id} part {index}", system, user, schema.ANALYSIS_SCHEMA))
            prefix = "" if len(groups) == 1 else f"T{index}-"
            for statement in part["statements"]:
                statement["id"] = prefix + statement["id"]
                statement["part"] = index
            for contradiction in part["contradictions"]:
                contradiction["statement_ids"] = [prefix + i for i in contradiction["statement_ids"]]
            merged["summary"].append(part["summary"])
            for key in ("statements", "entities", "relations", "contradictions", "schema_problems"):
                merged[key] += part[key]
    except ResearchError as failure:
        error = failure
    output = {"format": schema.ANALYSIS_FORMAT, **merged, "summary": "\n\n".join(s for s in merged["summary"] if s)}
    for statement in output["statements"]:
        statement["doc_id"] = doc.doc_id
    checks = validate.validate_output(output, corpus, default_doc=doc.doc_id, context=record["context"]["ranges"])
    return _finish(session, record, output, checks, error)


def run_segment_analysis(session, corpus, doc):
    system = prompt("analysis") + segments.INSTRUCTIONS
    _check_permission(session, [doc])
    record = _base_record(session, corpus, "analysis-segments", [doc], system)
    items = segments.segment(doc)
    record["segmentation"] = {"version": segments.VERSION, "segments": items,
                              "source_restrictions": doc.entry.get("permitted_operations", [])}
    record["context"] = {"kind": "segments", "ranges": [], "parts": []}
    merged = {"summary": [], "statements": [], "entities": [], "relations": [], "contradictions": [], "schema_problems": []}
    error, supplied = None, {}
    try:
        groups = segments.batches(items, min(12000, part_budget_chars(session.entry, session.max_output_tokens, len(system))))
        for index, (material, targets) in enumerate(groups, 1):
            supplied[index] = {s["id"] for s in material}
            record["context"]["parts"].append({"target_ids": [s["id"] for s in targets],
                                                 "supplied_ids": [s["id"] for s in material]})
            record["context"]["ranges"].extend({k: s[k] for k in ("doc_id", "char_start", "char_end")} for s in material)
            part = segments.normalize(session.request(f"{doc.doc_id} segments {index}", system,
                                                       segments.render(material, targets), segments.response_schema()))
            for statement in part["statements"]:
                statement.update(id=f"T{index}-" + statement["id"], part=index, doc_id=doc.doc_id)
            for contradiction in part["contradictions"]:
                contradiction["statement_ids"] = [f"T{index}-" + i for i in contradiction["statement_ids"]]
            merged["summary"].append(part["summary"])
            for key in ("statements", "entities", "relations", "contradictions", "schema_problems"):
                merged[key].extend(part[key])
    except ResearchError as failure:
        error = failure
    output = {"format": schema.ANALYSIS_FORMAT, **merged, "summary": "\n\n".join(merged["summary"])}
    checks = validate.validate_output(output, corpus, default_doc=doc.doc_id, context=record["context"]["ranges"])
    segments.attach_evidence(output, corpus, doc, items, supplied)
    return _finish(session, record, output, checks, error)


def run_line_analysis(session, corpus, doc):
    """One request with the complete document as numbered lines; never split or shortened."""
    system = prompt("analysis_lines")
    _check_permission(session, [doc])
    record = _base_record(session, corpus, "analysis-lines", [doc], system)
    items = lines.lines(doc)
    record["lines"] = lines.describe(doc, items)
    record["context"] = {"kind": "document as numbered lines", "parts": [[p["number"] for p in doc.entry["pages"]]],
                         "ranges": [{"doc_id": doc.doc_id, "char_start": 0, "char_end": len(doc.text)}]}
    output, error = None, None
    try:
        user = (f"<<<DOKUMENT ANFANG>>>\n{lines.render(doc, items)}<<<DOKUMENT ENDE>>>\n"
                "Gib jetzt das JSON-Objekt zurück.")
        output = lines.normalize(session.request(f"{doc.doc_id} lines", system, user, lines.response_schema()))
    except ResearchError as failure:
        error = failure
    if output is None:
        output = lines.normalize({})
        output["schema_problems"] = ["no reply"]
    output["format"] = schema.ANALYSIS_FORMAT
    for statement in output["statements"]:
        statement["doc_id"] = doc.doc_id
    checks = lines.validate_output(output, corpus, doc, items)
    return _finish(session, record, output, checks, error)


def run_section_analysis(session, corpus, doc):
    """One request per content section; statements merged with their section, no summary."""
    from collections import Counter
    system = prompt("analysis_sections")
    _check_permission(session, [doc])
    record = _base_record(session, corpus, "analysis-sections", [doc], system)
    line_items = lines.lines(doc)
    plan = sections.sections(doc, segments.segment(doc), line_items)
    record["lines"] = lines.describe(doc, line_items)
    record["sections"] = {"version": sections.VERSION, "budget": sections.SECTION_BUDGET,
                          "head_lines": sections.HEAD_LINES, "segmentation": segments.VERSION, "plan": plan}
    record["context"] = {"kind": "content sections with context lines",
                         "parts": [s["index"] for s in plan if not s["skipped"]],
                         "ranges": [{"doc_id": doc.doc_id, "char_start": 0, "char_end": len(doc.text)}]}
    output = {"format": schema.ANALYSIS_FORMAT, "summary": "", "summary_status": "none: this method writes no summary",
              "statements": [], "entities": [], "relations": [], "contradictions": [], "schema_problems": []}
    counts, error = Counter(), None
    try:
        for section in plan:
            if section["skipped"]:
                continue
            user = sections.render(doc, line_items, section) + "Gib jetzt das JSON-Objekt zurück."
            part = sections.normalize(session.request(f"{doc.doc_id} section {section['index']}", system, user,
                                                      sections.response_schema()))
            section["request"] = len(session.runner.calls)
            for statement in part["statements"]:
                statement.update(id=sections.statement_id(section["index"], statement["id"]), doc_id=doc.doc_id,
                                 part=section["index"])
            sections.attach(part, corpus, doc, line_items, section, counts)
            output["schema_problems"] += [f"section {section['index']}: {p}" for p in part["schema_problems"]]
            for key in ("statements", "entities", "relations"):
                output[key].extend(part[key])
    except ResearchError as failure:
        error = failure
    checks = sections.summarize(counts, plan)
    return _finish(session, record, output, checks, error)


def _passage_ranges(corpus: Corpus, passages: list[dict]) -> list[dict]:
    """Where each provided passage stands in the corpus text; declared pages if it cannot be found."""
    ranges = []
    for passage in passages:
        doc = corpus.get(passage["doc_id"])
        if doc is None:
            ranges.append({"doc_id": passage["doc_id"], "char_start": 0, "char_end": 0, "resolved": "unknown document"})
            continue
        spans = validate.find_spans(doc, passage["text"])
        if spans:
            ranges.append({"doc_id": doc.doc_id, "char_start": spans[0][0], "char_end": spans[0][1], "resolved": "text"})
            continue
        for number in passage.get("pages") or []:
            span = doc.page_char_range(number)
            if span:
                ranges.append({"doc_id": doc.doc_id, "char_start": span[0], "char_end": span[1],
                               "resolved": "declared page (passage text not found verbatim)"})
    return ranges


def load_passages(path: Path, question_id: str | None = None) -> list[dict]:
    """Passages of a retrieval run: a JSON list of ``{"doc_id", "pages", "text"}`` (the format of
    the archived E8a OpenSearch results), or an object that maps question ids to such lists."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get(question_id) or data.get("passages") or data.get("results")
    if not isinstance(data, list) or not data:
        raise ResearchError("input", f"{path} holds no passages for this question")
    return reading.passages_from_e8a(data)


def run_qa(session: Session, corpus: Corpus, question: dict, *, method: str, doc_ids: list[str] | None = None,
           budget_chars: int = 30000, passages: list[dict] | None = None, analyses: list[dict] | None = None) -> dict:
    docs = [d for d in corpus.documents if doc_ids is None or d.doc_id in doc_ids]
    if not docs:
        raise ResearchError("input", "no document selected")
    system = prompt("answer")
    _check_permission(session, docs)
    record = _base_record(session, corpus, method, docs, system)
    record["question"] = {"id": question["id"], "text": question["question"]}
    error, stage1 = None, []
    if method == "qa-full":
        material = "\n".join(render_pages(d) for d in docs)
        ranges = [{"doc_id": d.doc_id, "char_start": 0, "char_end": len(d.text)} for d in docs]
        context = {"kind": "complete documents"}
    elif method == "qa-pages":
        chosen = reading.select_pages_bm25(question["question"], [d.pages for d in docs], budget_chars)
        material = "\n".join(render_pages(corpus.get(p["doc_id"]), p["pages"]) for p in chosen)
        ranges = [dict(zip(("char_start", "char_end"), corpus.get(p["doc_id"]).page_char_range(p["pages"][0])),
                       doc_id=p["doc_id"]) for p in chosen]
        context = {"kind": "pages chosen by BM25 over the question", "budget_chars": budget_chars,
                   "pages": [{"doc_id": p["doc_id"], "page": p["pages"][0], "bm25": p["bm25"]} for p in chosen]}
    elif method == "qa-passages":
        if not passages:
            raise ResearchError("input", "qa-passages needs --passages")
        material = "\n\n".join(f"=== Dokument {p['doc_id']} | PDF-Seite {(p.get('pages') or ['?'])[0]} | Passage "
                               f"{p['pid']} ===\n{p['text']}" for p in passages)
        ranges = _passage_ranges(corpus, passages)
        context = {"kind": "passages supplied from outside (retrieval result)",
                   "passages": [{"pid": p["pid"], "doc_id": p["doc_id"], "pages": p.get("pages"), "rank": p.get("rank"),
                                 "chars": len(p["text"])} for p in passages]}
    else:
        analyses = list(analyses or [])
        have = {a["documents"][0]["doc_id"] for a in analyses}
        for doc in docs:
            if doc.doc_id not in have:
                stage = run_analysis_inline(session, corpus, doc)
                analyses.append(stage)
                stage1.append({"doc_id": doc.doc_id, "source": "this run", "statements": len(stage["output"]["statements"])})
        lines, ranges = [], []
        for analysis in analyses:
            doc_id = analysis["documents"][0]["doc_id"]
            if corpus.get(doc_id) not in docs:
                continue
            if analysis.get("run_id"):
                stage1.append({"doc_id": doc_id, "source": analysis["run_id"],
                               "statements": len(analysis["output"]["statements"])})
            for statement in analysis["output"]["statements"]:
                evidence = statement.get("evidence") or {}
                if not evidence.get("valid"):
                    continue
                page = evidence.get("found_page")
                lines.append(f"=== Dokument {doc_id} | PDF-Seite {page} | Aussage {statement['id']} ===\n"
                             f"Sprecher: {statement['speaker']} | Unsicherheit: {statement['uncertainty']}\n"
                             f"Aussage: {statement['text']}\nZitat: \"{statement['quote']}\"")
                if evidence.get("char_start") is not None:
                    ranges.append({"doc_id": doc_id, "char_start": evidence["char_start"], "char_end": evidence["char_end"]})
        material = "\n\n".join(lines)
        context = {"kind": "verified statements of a per-document analysis (two stages)", "stage1": stage1}
    record["context"] = {**context, "chars": len(material), "ranges": ranges}
    data = None
    try:
        if not material.strip():
            raise ResearchError("input", "the method provided no material for this question")
        user = (f"Frage ({question['id']}): {question['question']}\n\n<<<MATERIAL ANFANG>>>\n{material}\n"
                "<<<MATERIAL ENDE>>>\nGib jetzt das JSON-Objekt zurück.")
        data = session.request(f"{question['id']} {method}", system, user, schema.ANSWER_SCHEMA)
    except ResearchError as failure:
        error = failure
    output = schema.normalize_answer(data if data is not None else {})
    checks = validate.validate_output(output, corpus, context=ranges)
    quotes = [s["quote"] for s in output["statements"] if s["evidence"]["valid"]]
    checks["answer_numbers_without_verified_quote"] = unsupported_numbers(output["answer"], quotes)
    return _finish(session, record, output, checks, error)


def run_analysis_inline(session: Session, corpus: Corpus, doc: CorpusDocument) -> dict:
    """Stage 1 of ``qa-structured`` inside the same run and ledger (not stored as its own run)."""
    system = prompt("analysis")
    groups = page_groups(doc, part_budget_chars(session.entry, session.max_output_tokens, len(system)))
    statements = []
    for index, pages in enumerate(groups, 1):
        user = f"<<<DOKUMENT ANFANG>>>\n{render_pages(doc, pages)}<<<DOKUMENT ENDE>>>\nGib jetzt das JSON-Objekt zurück."
        part = schema.normalize_analysis(session.request(f"{doc.doc_id} stage 1 part {index}", system, user,
                                                         schema.ANALYSIS_SCHEMA))
        for statement in part["statements"]:
            statement["id"] = f"{statement['id']}" if len(groups) == 1 else f"T{index}-{statement['id']}"
        statements += part["statements"]
    output = {"statements": statements, "entities": [], "relations": []}
    validate.validate_output(output, corpus, default_doc=doc.doc_id)
    return {"documents": [{"doc_id": doc.doc_id}], "output": output}


def estimate(entry: ModelEntry, corpus: Corpus, method: str, doc_ids: list[str], *, questions: int = 1,
             budget_chars: int = 30000, max_output_tokens: int | None = None) -> dict:
    """What a run would send and what it could cost, without contacting any model.

    ``worst_case_usd`` is what the ledger reserves (2 characters per token, full output limit);
    ``expected_usd`` assumes 3.3 characters per token and 40 % of the output limit."""
    docs = [d for d in corpus.documents if d.doc_id in doc_ids]
    max_out = max_output_tokens or entry.max_output_tokens
    system = len(prompt("analysis" if method in ANALYSIS_METHODS else "answer"))
    chars = sum(len(d.text) + 80 * len(d.entry["pages"]) for d in docs)
    if method == "analysis-full":
        requests = [(system + len(d.text) + 80 * len(d.entry["pages"])) for d in docs]
    elif method == "analysis-sections":
        system = len(prompt("analysis_sections"))
        requests = []
        for d in docs:
            items = lines.lines(d)
            requests += [system + len(sections.render(d, items, s)) + 40
                         for s in sections.sections(d, segments.segment(d), items) if not s["skipped"]]
    elif method == "analysis-lines":
        system = len(prompt("analysis_lines"))
        requests = [system + len(lines.render(d, lines.lines(d))) + 60 for d in docs]
    elif method == "analysis-segments":
        system += len(segments.INSTRUCTIONS)
        budget = min(12000, part_budget_chars(entry, max_out, system))
        requests = [system + len(segments.render(material, targets)) for d in docs
                    for material, targets in segments.batches(segments.segment(d), budget)]
    elif method == "analysis-structured":
        budget = part_budget_chars(entry, max_out, system)
        requests = [system + sum(len(d.pages.page(n).text) + 80 for n in group) for d in docs for group in page_groups(d, budget)]
    elif method == "qa-full":
        requests = [system + chars] * questions
    elif method in ("qa-pages", "qa-passages"):
        requests = [system + budget_chars] * questions
    else:
        budget = part_budget_chars(entry, max_out, len(prompt("analysis")))
        stage1 = [len(prompt("analysis")) + sum(len(d.pages.page(n).text) + 80 for n in group)
                  for d in docs for group in page_groups(d, budget)]
        requests = stage1 + [system + min(chars, 400 * 40 * len(docs))] * questions
    plans = [catalog.context_plan(entry, size, max_out) for size in requests]
    result = {"model": entry.key, "location": entry.location, "method": method, "documents": [d.doc_id for d in docs],
              "requests": len(requests), "input_chars": sum(requests), "largest_request_chars": max(requests, default=0),
              "estimated_input_tokens": sum(p["estimated_input_tokens"] for p in plans),
              "max_output_tokens_per_request": max_out, "context_window": entry.context_window,
              "fits_context_window": all(p["fits"] for p in plans),
              "external_transmission": entry.location == "api", "worst_case_usd": None, "expected_usd": None,
              "prices_verified": entry.prices_verified if entry.prices else None,
              "estimated_memory_gb": catalog.memory_estimate_gb(entry)}
    if entry.prices:
        price_in, price_out = entry.prices["input"], entry.prices["output"]
        result["worst_case_usd"] = round(sum((size / 2.0 + 500) * price_in + max_out * price_out for size in requests) / 1e6, 4)
        result["expected_usd"] = round(sum(size / 3.3 * price_in + 0.4 * max_out * price_out for size in requests) / 1e6, 4)
    return result

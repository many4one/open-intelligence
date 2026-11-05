"""Conditions of the phase-B comparison (method v1.1) and the deterministic checks of their output.

Conditions (``CONDITIONS``); every system prompt is the shared core text plus a short
condition text, and the question always comes after the material:

- ``b1``    all documents, all pages, all questions in one request (v1 condition, kept)
- ``b1q``   all documents, all pages, one request per question
- ``b2b``   the archived passages of the earlier retrieval (E8a A0 top 20), one request per question
- ``b2c``   whole pages chosen by a frozen page-level BM25 up to the b2b character budget of the
            same question, one request per question
- ``b2a``   stage 1: one request per document (statements with quotations); stage 2: one
            synthesis over all statements for all questions (v1 condition, kept)
- ``b2a_q`` stage 2 per question over all statements (same stage 1)
- ``b2a_qv`` stage 2 per question over the statements whose quotation was verified on its page
            (same stage 1). This is the product path: unverified statements never reach the answer.

Stage 1 runs once per repetition and feeds every b2a variant of that repetition.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from open_intelligence.ai.model import ModelError
from open_intelligence.reports.pipeline import reply_json
from open_intelligence.research import verify
from open_intelligence.research.budget import BudgetError, Ledger
from open_intelligence.research.model import ExperimentModel, ResearchError, UnknownOutcome
from open_intelligence.research.pages import DocumentText

CONDITIONS = ("b1", "b1q", "b2b", "b2c", "b2a", "b2a_q", "b2a_qv")
B2A = ("b2a", "b2a_q", "b2a_qv")
PROMPT_KEYS = ("core", "b1", "b1q", "passages", "b2a_extract", "b2a_synthesis", "b2a_synthesis_q", "probe")
_TOKEN = re.compile(r"\w+", re.U)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Prompts:
    texts: dict = field(default_factory=dict)
    digests: dict = field(default_factory=dict)

    @classmethod
    def load(cls, base: Path, mapping: dict) -> "Prompts":
        prompts = cls()
        for name in PROMPT_KEYS:
            if name not in (mapping or {}):
                raise ResearchError("config", f"the run configuration names no prompt file for {name}")
            path = Path(base) / mapping[name]
            if not path.is_file():
                raise ResearchError("config", f"prompt file {path} is missing")
            content = path.read_bytes()
            prompts.texts[name] = content.decode("utf-8")
            prompts.digests[name] = {"file": str(mapping[name]), "sha256": sha256(content).hexdigest()}
        return prompts

    def system(self, name: str) -> str:
        return self.texts["core"].rstrip() + "\n\n" + self.texts[name].rstrip() + "\n"


# -- material ------------------------------------------------------------------------------

def render_document(document: DocumentText) -> str:
    return "\n".join(f"=== Dokument {document.doc_id} | PDF-Seite {p.number} | SHA-256 {document.sha256[:12]} ===\n"
                     f"{p.text.rstrip()}\n" for p in document.pages)


def render_passages(passages: list[dict]) -> str:
    blocks = []
    for p in passages:
        pages = ", ".join(str(x) for x in (p.get("pages") or [])) or "?"
        blocks.append(f"<<<{p['pid']} | Dokument {p['doc_id']} | PDF-Seite(n) {pages}>>>\n{p['text']}\n<<<END {p['pid']}>>>")
    return "\n\n".join(blocks)


def render_statements(summaries: list[dict], *, verified_only: bool) -> tuple[str, int]:
    lines, used = [], 0
    for s in summaries:
        chosen = [st for st in s["statements"] if not verified_only or st["check"]["verified"]]
        lines.append(f"## Dokument {s['doc_id']} ({s['document_type_and_date']}), {len(chosen)} Aussage(n)")
        for st in chosen:
            used += 1
            lines.append(f"- {st['ref']} | Sprecher: {st['speaker']} | Seite {st['page']}\n"
                         f"  Aussage: {st['statement']}\n  Zitat: \"{st['quote']}\""
                         + (f"\n  Kontext: {st['context']}" if st.get("context") else ""))
    return "\n".join(lines), used


def render_questions(questions: list[dict]) -> str:
    return "\n".join(f"- {q['id']}: {q['question']}" for q in questions)


def passages_from_e8a(records: list[dict]) -> list[dict]:
    """E8a output records (``A0-<question>-top20.json``) as passages; text and locators unchanged."""
    passages = []
    for i, r in enumerate(records, 1):
        if not isinstance(r, dict) or not r.get("text") or not r.get("doc_id"):
            raise ResearchError("input", f"passage {i} has no text or document")
        passages.append({"pid": f"P{i}", "doc_id": r["doc_id"], "pages": list(r.get("pages") or []),
                         "text": r["text"], "chunk_id": r.get("chunk_id"), "rank": r.get("rank", i)})
    return passages


def _tokens(text: str) -> list[str]:
    return [t.lower() for t in _TOKEN.findall(text or "") if len(t) > 1]


def select_pages_bm25(question: str, documents: list[DocumentText], budget_chars: int, *,
                      k1: float = 1.2, b: float = 0.75) -> list[dict]:
    """Whole pages ranked by BM25 over the question's words (no stop list, no gold knowledge),
    taken in rank order while they fit the remaining character budget; a page that does not
    fit is skipped and the next one tried. Deterministic: ties by document id and page."""
    pages = [(d, p, _tokens(p.text)) for d in documents for p in d.pages if p.text.strip()]
    if not pages:
        return []
    avg = sum(len(t) for _, _, t in pages) / len(pages)
    df = Counter()
    for _, _, tokens in pages:
        df.update(set(tokens))
    n, query, scored = len(pages), set(_tokens(question)), []
    for d, p, tokens in pages:
        tf = Counter(tokens)
        score = 0.0
        for term in query:
            if term in tf:
                idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
                score += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * len(tokens) / avg))
        scored.append((-score, d.doc_id, p.number, d, p))
    scored.sort(key=lambda s: (s[0], s[1], s[2]))
    chosen, used = [], 0
    for neg, _, _, d, p in scored:
        if neg == 0.0:
            break
        if used + len(p.text) > budget_chars:
            continue
        used += len(p.text)
        chosen.append({"pid": f"P{len(chosen) + 1}", "doc_id": d.doc_id, "pages": [p.number], "text": p.text,
                       "bm25": round(-neg, 4), "rank": len(chosen) + 1})
    return chosen


# -- the shared request path ---------------------------------------------------------------

class Runner:
    """Sends every request of a run: size limit, budget check, request, charge, archive, checks."""

    def __init__(self, model: ExperimentModel, ledger: Ledger, prompts: Prompts, *, max_output_tokens: dict,
                 max_input_chars: int, calls_dir: Path | None):
        self.model, self.ledger, self.prompts = model, ledger, prompts
        self.max_output_tokens, self.max_input_chars, self.calls_dir = max_output_tokens, max_input_chars, calls_dir
        self.calls: list[dict] = []

    def _archive(self, record: dict):
        self.calls.append({k: v for k, v in record.items() if k != "attempts"})
        if self.calls_dir is not None:
            self.calls_dir.mkdir(parents=True, exist_ok=True)
            name = f"{len(self.calls):04d}-" + re.sub(r"[^A-Za-z0-9_.-]+", "_", record["label"]) + ".json"
            (self.calls_dir / name).write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def request(self, label: str, budget_key: str, system: str, user: str) -> dict:
        chars = len(system) + len(user)
        max_out = int(self.max_output_tokens[budget_key])
        record = {"label": label, "budget_key": budget_key, "started_at": now(), "input_chars": chars,
                  "max_output_tokens": max_out, "system_sha256": sha256(system.encode()).hexdigest(),
                  "user_sha256": sha256(user.encode()).hexdigest()}
        if chars > self.max_input_chars:
            record["error"] = {"kind": "too_large", "message": f"{chars:,} characters exceed the limit"}
            self._archive(record)
            raise ResearchError("too_large", f"{label}: {chars:,} characters exceed the limit of "
                                             f"{self.max_input_chars:,}; nothing is cut, the request is refused")
        try:
            worst = self.ledger.check(label, chars, max_out)
        except BudgetError as error:
            record["error"] = {"kind": "budget", "message": str(error)}
            self._archive(record)
            raise ResearchError("budget", str(error)) from None
        record["worst_case_usd"] = round(worst, 6)
        reservation = self.ledger.reserve(label, worst)
        reply, failure = None, None
        try:
            reply = self.model.complete([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                        max_output_tokens=max_out)
        except UnknownOutcome as error:
            failure = ResearchError("unknown_outcome", f"{label}: network failure or timeout ({error}); the request "
                                                       "may have been billed and is charged at its worst case")
        except ResearchError as error:
            failure = ResearchError(error.kind, f"{label}: {error}")
        finally:
            attempts = list(self.model.last_attempts)
            record["attempts"] = attempts
            self.ledger.release(reservation)
            if not attempts:      # nothing reached the transport; still charged as unknown
                attempts_to_charge = [{"outcome": "unknown"}]
            else:
                attempts_to_charge = attempts
            for attempt in attempts_to_charge:
                usage = ((attempt.get("response") or {}).get("usage") or {})
                self.ledger.charge(label, worst_case=worst, outcome=attempt.get("outcome", "unknown"),
                                   prompt_tokens=usage.get("prompt_tokens"),
                                   completion_tokens=usage.get("completion_tokens"),
                                   cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                                   reasoning_tokens=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens"))
        if reply is not None:
            record.update(reported_model=reply.reported_model, finish_reason=reply.finish_reason,
                          prompt_tokens=reply.prompt_tokens, completion_tokens=reply.completion_tokens,
                          cached_tokens=reply.cached_tokens, reasoning_tokens=reply.reasoning_tokens,
                          system_fingerprint=reply.system_fingerprint, seconds=reply.seconds)
            try:
                self.model.check_input_kept(reply, chars)
            except ResearchError as error:
                failure = error
            if failure is None and reply.finish_reason == "length":
                failure = ResearchError("truncated_output", f"{label}: the output was cut at {max_out} tokens")
        data = None
        if failure is None:
            try:
                data = reply_json(reply.text)
            except ModelError as error:
                failure = ResearchError("invalid_response", f"{label}: {error}")
        record["finished_at"] = now()
        record["spent_usd_after"] = round(self.ledger.spent_usd, 6)
        if failure is not None:
            record["error"] = {"kind": failure.kind, "message": str(failure)}
        self._archive(record)
        if failure is not None:
            raise failure
        return data


# -- answers and their checks -------------------------------------------------------------

def _answer(item: dict, question_id: str) -> dict:
    evidence = []
    for e in item.get("evidence") or []:
        if not isinstance(e, dict):
            continue
        evidence.append({"id": str(e.get("id") or f"E{len(evidence) + 1}")[:40],
                         "doc_id": str(e.get("doc_id") or "").strip()[:40], "page": verify.page_number(e.get("page")),
                         "page_given": e.get("page"), "quote": str(e.get("quote") or "")[:3000],
                         "speaker": str(e.get("speaker") or "")[:200], "supports": str(e.get("supports") or "")[:600],
                         "passage": e.get("passage"), "ref": e.get("ref")})
    return {"question_id": question_id, "answer_markdown": str(item.get("answer_markdown") or ""),
            "evidence": evidence,
            "contradictions_or_time_states": [str(x)[:800] for x in item.get("contradictions_or_time_states") or []],
            "not_answerable": [str(x)[:800] for x in item.get("not_answerable") or []]}


def _answers(data: dict, questions: list[dict]) -> list[dict]:
    items = data.get("answers")
    if not isinstance(items, list):
        raise ResearchError("invalid_response", "no answers list in the model output")
    known = {q["id"] for q in questions}
    found = {}
    for item in items:
        if isinstance(item, dict) and item.get("question_id") in known and item["question_id"] not in found:
            found[item["question_id"]] = _answer(item, item["question_id"])
    missing = known - set(found)
    if missing:
        raise ResearchError("invalid_response", f"no answer for {', '.join(sorted(missing))}")
    return [found[q["id"]] for q in questions]


def verify_answer(answer: dict, documents: dict, *, passages: list[dict] | None = None,
                  statements: dict | None = None) -> dict:
    """Attach the deterministic checks. ``documents`` maps doc_id to DocumentText; ``statements``
    maps stage-1 statement ids to statements (b2a variants)."""
    verified_quotes = []
    for e in answer["evidence"]:
        document = documents.get(e["doc_id"])
        if document is None:
            e["check"] = {"status": "unknown_document", "verified": False}
        else:
            e["check"] = verify.locate(e["quote"], document, e["page"]).as_dict()
            if e["check"]["verified"]:
                verified_quotes.append(e["quote"])
        if passages is not None:
            passage = next((p for p in passages if p["pid"] == e.get("passage")), None)
            e["check"]["in_passage"] = bool(passage and verify.loose(e["quote"]) in verify.loose(passage["text"]))
        if statements is not None:
            st = statements.get(str(e.get("ref") or ""))
            if st is None:
                e["check"]["ref"] = "unknown_ref"
            else:
                same = verify.loose(e["quote"]) == verify.loose(st["quote"]) or (
                    len(verify.loose(e["quote"])) >= verify.MIN_QUOTE_CHARS
                    and verify.loose(e["quote"]) in verify.loose(st["quote"]))
                e["check"]["ref"] = "matches_statement" if same else "quote_differs_from_statement"
                e["check"]["statement_verified"] = st["check"]["verified"]
    by_status = Counter(e["check"]["status"] for e in answer["evidence"])
    answer["checks"] = {"evidence": len(answer["evidence"]), "by_status": dict(by_status),
                        "verified": sum(1 for e in answer["evidence"] if e["check"].get("verified")),
                        "wrong_page": by_status.get("wrong_page", 0),
                        "unsupported_numbers": verify.unsupported_numbers(answer["answer_markdown"], verified_quotes)}
    if passages is not None:
        answer["checks"]["quotes_not_in_given_passage"] = sum(1 for e in answer["evidence"]
                                                             if not e["check"].get("in_passage"))
    if statements is not None:
        refs = Counter(e["check"].get("ref") for e in answer["evidence"])
        answer["checks"]["refs"] = dict(refs)
        answer["checks"]["evidence_on_unverified_statements"] = sum(
            1 for e in answer["evidence"] if e["check"].get("ref") == "matches_statement"
            and not e["check"].get("statement_verified"))
    return answer


# -- conditions ----------------------------------------------------------------------------

def corpus(documents: list[DocumentText]) -> str:
    return "\n\n".join(render_document(d) for d in documents)


def run_b1(runner: Runner, documents, questions, label: str) -> dict:
    user = ("Material (vollständige Dokumente, seitenweise):\n\n" + corpus(documents)
            + "\n\nForschungsfragen:\n" + render_questions(questions) + "\n\nGib jetzt das JSON-Objekt aus.")
    data = runner.request(label, "b1", runner.prompts.system("b1"), user)
    central = data.get("central_statements") if isinstance(data.get("central_statements"), list) else []
    return {"answers": _answers(data, questions), "central_statements": [c for c in central if isinstance(c, dict)]}


def run_b1q(runner: Runner, documents, question, label: str) -> dict:
    user = ("Material (vollständige Dokumente, seitenweise):\n\n" + corpus(documents)
            + f"\n\nForschungsfrage {question['id']}: {question['question']}\n\nGib jetzt das JSON-Objekt aus.")
    return _answer(runner.request(label, "b1q", runner.prompts.system("b1q"), user), question["id"])


def run_passages(runner: Runner, condition: str, passages, question, label: str) -> dict:
    if not passages:
        raise ResearchError("no_material", f"{label}: no passage or page was selected; nothing is sent")
    user = ("Material (ausgewählte Passagen):\n\n" + render_passages(passages)
            + f"\n\nForschungsfrage {question['id']}: {question['question']}\n\nGib jetzt das JSON-Objekt aus.")
    return _answer(runner.request(label, condition, runner.prompts.system("passages"), user), question["id"])


def run_b2a_stage1(runner: Runner, documents, questions, label: str) -> list[dict]:
    """One extraction request per document. Every statement's quotation is checked against the
    page text of *that* document (the model's doc_id is not trusted)."""
    summaries = []
    for document in documents:
        user = (f"Material (vollständiges Dokument {document.doc_id}, seitenweise):\n\n" + render_document(document)
                + "\n\nForschungsfragen (nicht hier beantworten):\n" + render_questions(questions)
                + "\n\nGib jetzt das JSON-Objekt aus.")
        data = runner.request(f"{label}:{document.doc_id}", "b2a_extract", runner.prompts.system("b2a_extract"), user)
        statements = []
        for i, st in enumerate(data.get("statements") or [], 1):
            if not isinstance(st, dict):
                continue
            local = str(st.get("id") or f"D{i}").strip()[:20] or f"D{i}"
            ref = f"{document.doc_id}:{local}"
            if any(s["ref"] == ref for s in statements):
                ref = f"{document.doc_id}:D{i}#{i}"
            page = verify.page_number(st.get("page"))
            quote = str(st.get("quote") or "")[:3000]
            statements.append({"ref": ref, "statement": str(st.get("statement") or "")[:1500],
                               "speaker": str(st.get("speaker") or "")[:200], "page": page, "page_given": st.get("page"),
                               "quote": quote, "context": (str(st["context"])[:600] if st.get("context") else None),
                               "stichtag_or_period": st.get("stichtag_or_period"),
                               "numbers": st.get("numbers") if isinstance(st.get("numbers"), list) else [],
                               "qualifications": st.get("qualifications") if isinstance(st.get("qualifications"), list) else [],
                               "questions": st.get("questions") if isinstance(st.get("questions"), list) else [],
                               "check": verify.locate(quote, document, page).as_dict()})
        counts = Counter(s["check"]["status"] for s in statements)
        summaries.append({"doc_id": document.doc_id, "sha256": document.sha256,
                          "document_type_and_date": str(data.get("document_type_and_date") or "")[:200],
                          "statements": statements, "checks": {"statements": len(statements), "by_status": dict(counts),
                                                               "verified": sum(s["check"]["verified"] for s in statements)},
                          "declared_limits": data.get("declared_limits") if isinstance(data.get("declared_limits"), list) else []})
    return summaries


def run_b2a_synthesis(runner: Runner, summaries, questions, *, condition: str, label: str):
    verified_only = condition == "b2a_qv"
    material, used = render_statements(summaries, verified_only=verified_only)
    head = ("Material (Aussagenlisten" + (", nur Aussagen mit im Original gefundenem Zitat" if verified_only else "")
            + "):\n\n" + material)
    if condition == "b2a":
        user = head + "\n\nForschungsfragen:\n" + render_questions(questions) + "\n\nGib jetzt das JSON-Objekt aus."
        return _answers(runner.request(label, "b2a", runner.prompts.system("b2a_synthesis"), user), questions), used
    question = questions[0]
    user = head + f"\n\nForschungsfrage {question['id']}: {question['question']}\n\nGib jetzt das JSON-Objekt aus."
    return _answer(runner.request(label, condition, runner.prompts.system("b2a_synthesis_q"), user), question["id"]), used


def statement_index(summaries: list[dict]) -> dict:
    return {st["ref"]: st for s in summaries for st in s["statements"]}


def stage1_checks(summaries: list[dict]) -> dict:
    total = Counter()
    for s in summaries:
        total.update(s["checks"]["by_status"])
    n = sum(total.values())
    return {"statements": n, "by_status": dict(total), "verified": sum(total[k] for k in verify.VERIFIED),
            "not_verified": n - sum(total[k] for k in verify.VERIFIED)}

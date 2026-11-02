"""The four conditions of the phase-B comparison, with a journal of every model call.

- B1: all documents, all pages, one call, all questions.
- B2a: one call per document (statements with quotations), then one synthesis call.
- B2b: the archived passages of the earlier retrieval (E8a A0 top 20), one call per question.
- B2c: whole pages chosen by a frozen page-level BM25, filled up to the same character budget
  as B2b for that question, one call per question.

Every call is checked before it is sent (budget) and after it returns (reported model name
must begin with the requested one; JSON object). Nothing is truncated: an input that does not
fit the configured character limit is refused with an error that names the size.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
import math
from pathlib import Path
import re
import time

from open_intelligence.ai.analyze import Budget
from open_intelligence.ai.model import ModelConfig, ModelError
from open_intelligence.reports.pipeline import reply_json
from open_intelligence.research import verify
from open_intelligence.research.pages import DocumentText

CONDITIONS = ("b1", "b2a", "b2b", "b2c")
PROMPT_FILES = {"b1": "b1_direct.txt", "b2a_summary": "b2_document_summary.txt",
                "b2a_synthesis": "b2_synthesis.txt", "b2b": "b2b_retrieval_passages.txt",
                "b2c": "b2b_retrieval_passages.txt"}
DEFAULT_MAX_INPUT_CHARS = 1_200_000     # about 300k tokens; above this a call is refused, never cut
_TOKEN = re.compile(r"\w+", re.U)
SPEAKERS = ("government", "questioners", "motion", "quoted_third_party")


class ResearchError(Exception):
    def __init__(self, kind: str, message: str):
        self.kind = kind
        super().__init__(message)


@dataclass
class Prompts:
    directory: Path
    texts: dict = field(default_factory=dict)
    digests: dict = field(default_factory=dict)

    @classmethod
    def load(cls, directory) -> "Prompts":
        prompts = cls(Path(directory))
        for name, file in PROMPT_FILES.items():
            path = prompts.directory / file
            if not path.is_file():
                raise ResearchError("config", f"prompt file {path} is missing")
            content = path.read_bytes()
            prompts.texts[name] = content.decode("utf-8")
            prompts.digests[name] = {"file": file, "sha256": sha256(content).hexdigest()}
        return prompts


@dataclass
class Call:
    label: str
    input_chars: int
    prompt_tokens: int | None
    completion_tokens: int | None
    reported_model: str | None
    finish_reason: str | None
    seconds: float
    cost_usd: float | None


@dataclass
class Journal:
    config: ModelConfig
    budget: Budget
    max_input_chars: int = DEFAULT_MAX_INPUT_CHARS
    strict_model: bool = True
    calls: list = field(default_factory=list)

    def summary(self) -> dict:
        return {"requests": len(self.calls),
                "input_chars": sum(c.input_chars for c in self.calls),
                "prompt_tokens": sum(c.prompt_tokens or 0 for c in self.calls),
                "completion_tokens": sum(c.completion_tokens or 0 for c in self.calls),
                "reported_models": sorted({c.reported_model for c in self.calls if c.reported_model}),
                "cost_usd": None if self.config.price_input_per_mtok is None else round(self.budget.spent_usd, 6),
                "seconds": round(sum(c.seconds for c in self.calls), 1),
                "calls": [c.__dict__ for c in self.calls]}


def call_model(model, messages: list[dict], journal: Journal, label: str) -> dict:
    """One checked model call that must return a JSON object."""
    chars = sum(len(m["content"]) for m in messages)
    if chars > journal.max_input_chars:
        raise ResearchError("too_large", f"{label}: {chars:,} characters exceed the limit of "
                                         f"{journal.max_input_chars:,}; nothing is cut, the call is refused")
    estimate = journal.budget.estimate(journal.config, chars)
    if journal.budget.limit_usd is not None and estimate is not None \
            and journal.budget.spent_usd + estimate > journal.budget.limit_usd:
        raise ResearchError("budget", f"{label}: estimated {estimate:.3f} USD would exceed the budget of "
                                      f"{journal.budget.limit_usd:.2f} USD (spent {journal.budget.spent_usd:.3f})")
    started = time.monotonic()
    reply = model.complete(messages)
    seconds = time.monotonic() - started
    journal.budget.add(journal.config, reply.prompt_tokens, reply.completion_tokens)
    cost = None
    if journal.config.price_input_per_mtok is not None and journal.config.price_output_per_mtok is not None:
        cost = ((reply.prompt_tokens or 0) * journal.config.price_input_per_mtok
                + (reply.completion_tokens or 0) * journal.config.price_output_per_mtok) / 1e6
    journal.calls.append(Call(label, chars, reply.prompt_tokens, reply.completion_tokens, reply.reported_model,
                              reply.finish_reason, round(seconds, 2), cost))
    requested = journal.config.model.strip().lower()
    reported = (reply.reported_model or "").strip().lower()
    if journal.strict_model and reported and not reported.startswith(requested):
        raise ResearchError("model_mismatch", f"{label}: the service answered with model {reply.reported_model!r}, "
                                              f"not the requested {journal.config.model!r}; no silent substitution")
    if reply.finish_reason == "length":
        raise ResearchError("truncated_output", f"{label}: the model output was cut at the token limit")
    try:
        return reply_json(reply.text)
    except ModelError as error:
        raise ResearchError("invalid_response", f"{label}: {error}") from None


# -- inputs -------------------------------------------------------------------------------

def render_document(document: DocumentText) -> str:
    parts = []
    for page in document.pages:
        parts.append(f"=== Dokument {document.doc_id} | PDF-Seite {page.number} | SHA-256 {document.sha256[:12]} ===\n"
                     f"{page.text.rstrip()}\n")
    return "\n".join(parts)


def render_questions(questions: list[dict]) -> str:
    return "\n".join(f"- {q['id']}: {q['question']}" for q in questions)


def render_passages(passages: list[dict]) -> str:
    blocks = []
    for p in passages:
        pages = ", ".join(str(x) for x in (p.get("pages") or [])) or "?"
        blocks.append(f"<<<{p['pid']} | Dokument {p['doc_id']} | PDF-Seite(n) {pages}>>>\n{p['text']}\n<<<END {p['pid']}>>>")
    return "\n\n".join(blocks)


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
    n = len(pages)
    query = set(_tokens(question))
    scored = []
    for d, p, tokens in pages:
        tf = Counter(tokens)
        score = 0.0
        for term in query:
            if term not in tf:
                continue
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


# -- conditions ---------------------------------------------------------------------------

def _answers(data: dict, questions: list[dict]) -> list[dict]:
    answers = data.get("answers")
    if not isinstance(answers, list):
        raise ResearchError("invalid_response", "no answers list in the model output")
    known = {q["id"] for q in questions}
    out = []
    for item in answers:
        if isinstance(item, dict) and item.get("question_id") in known:
            out.append(_answer(item))
    missing = known - {a["question_id"] for a in out}
    if missing:
        raise ResearchError("invalid_response", f"no answer for {', '.join(sorted(missing))}")
    return out


def _answer(item: dict) -> dict:
    evidence = []
    for e in item.get("evidence") or []:
        if not isinstance(e, dict):
            continue
        page = e.get("page")
        evidence.append({"id": str(e.get("id") or e.get("ref") or f"E{len(evidence) + 1}")[:40],
                         "doc_id": str(e.get("doc_id") or "")[:40], "page": page if isinstance(page, int) else None,
                         "quote": str(e.get("quote") or "")[:2000],
                         "speaker": e.get("speaker") if e.get("speaker") in SPEAKERS else str(e.get("speaker") or "")[:40],
                         "passage": e.get("passage"), "supports": str(e.get("supports") or "")[:600]})
    return {"question_id": item["question_id"], "answer_markdown": str(item.get("answer_markdown") or ""),
            "evidence": evidence,
            "contradictions_or_time_states": [str(x)[:600] for x in item.get("contradictions_or_time_states") or []],
            "fragments_without_context": [str(x)[:600] for x in item.get("fragments_without_context") or []],
            "not_answerable": [str(x)[:600] for x in item.get("not_answerable") or []]}


def condition_b1(documents: list[DocumentText], questions: list[dict], model, prompts: Prompts,
                 journal: Journal) -> dict:
    corpus = "\n\n".join(render_document(d) for d in documents)
    user = ("Forschungsfragen:\n" + render_questions(questions) + "\n\nDokumente (vollständig, seitenweise):\n\n"
            + corpus + "\n\nGib jetzt das JSON-Objekt aus.")
    data = call_model(model, [{"role": "system", "content": prompts.texts["b1"]}, {"role": "user", "content": user}],
                      journal, "b1")
    return {"condition": "b1", "answers": _answers(data, questions),
            "central_statements": data.get("central_statements") if isinstance(data.get("central_statements"), list) else [],
            "input_chars": len(user)}


def condition_b2a(documents: list[DocumentText], questions: list[dict], model, prompts: Prompts,
                  journal: Journal) -> dict:
    summaries = []
    for document in documents:
        user = ("Forschungsfragen:\n" + render_questions(questions) + f"\n\nDokument {document.doc_id} (vollständig, "
                "seitenweise):\n\n" + render_document(document) + "\n\nGib jetzt das JSON-Objekt aus.")
        data = call_model(model, [{"role": "system", "content": prompts.texts["b2a_summary"]},
                                  {"role": "user", "content": user}], journal, f"b2a:{document.doc_id}")
        statements = data.get("statements") if isinstance(data.get("statements"), list) else []
        summaries.append({"doc_id": document.doc_id, "sha256": document.sha256,
                          "document_type_and_date": str(data.get("document_type_and_date") or "")[:200],
                          "statements": [s for s in statements if isinstance(s, dict)],
                          "declared_limits": data.get("declared_limits") if isinstance(data.get("declared_limits"), list) else []})
    lines = []
    for s in summaries:
        lines.append(f"## Dokument {s['doc_id']} ({s['document_type_and_date']})")
        for st in s["statements"]:
            lines.append(f"- {s['doc_id']}:{st.get('id')} [{st.get('speaker')}] (Seite {st.get('page')}) "
                         f"{st.get('statement')}\n  Zitat: \"{st.get('quote')}\"")
    user = ("Forschungsfragen:\n" + render_questions(questions) + "\n\nAussagenlisten:\n\n" + "\n".join(lines)
            + "\n\nGib jetzt das JSON-Objekt aus.")
    data = call_model(model, [{"role": "system", "content": prompts.texts["b2a_synthesis"]},
                              {"role": "user", "content": user}], journal, "b2a:synthesis")
    return {"condition": "b2a", "answers": _answers(data, questions), "document_summaries": summaries,
            "input_chars": len(user)}


def condition_passages(name: str, question: dict, passages: list[dict], model, prompts: Prompts,
                       journal: Journal) -> dict:
    user = (f"Forschungsfrage {question['id']}: {question['question']}\n\nPassagen:\n\n" + render_passages(passages)
            + "\n\nGib jetzt das JSON-Objekt aus.")
    data = call_model(model, [{"role": "system", "content": prompts.texts[name]}, {"role": "user", "content": user}],
                      journal, f"{name}:{question['id']}")
    data.setdefault("question_id", question["id"])
    answer = _answer({**data, "question_id": question["id"]})
    return {"condition": name, "question_id": question["id"], "answer": answer, "passages": passages,
            "input_chars": len(user)}


# -- verification -------------------------------------------------------------------------

def verify_answer(answer: dict, documents: dict, passages: list[dict] | None = None) -> dict:
    """Attach a deterministic location check to every piece of evidence and the number check
    to the answer text. ``documents`` maps doc_id to DocumentText."""
    verified_quotes = []
    for e in answer["evidence"]:
        document = documents.get(e["doc_id"])
        if document is None:
            e["check"] = {"status": "unknown_document", "verified": False}
            continue
        location = verify.locate(e["quote"], document, e["page"])
        e["check"] = location.as_dict()
        if passages is not None and e.get("passage"):
            passage = next((p for p in passages if p["pid"] == e["passage"]), None)
            e["check"]["in_passage"] = bool(passage and verify.normalize(e["quote"]) in verify.normalize(passage["text"]))
        if location.verified:
            verified_quotes.append(e["quote"])
    counts = Counter(e["check"]["status"] for e in answer["evidence"])
    answer["checks"] = {"evidence": len(answer["evidence"]), "by_status": dict(counts),
                        "verified": sum(1 for e in answer["evidence"] if e["check"].get("verified")),
                        "unsupported_numbers": verify.unsupported_numbers(answer["answer_markdown"], verified_quotes)}
    return answer


def now() -> str:
    return datetime.now(timezone.utc).isoformat()

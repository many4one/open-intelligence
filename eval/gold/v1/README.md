# Gold standard v1: Cum-Ex / Cum-Cum Bundestag documents

This directory holds evidence spans that are labelled independently of the search, so that
the document pipeline (source rendition, extraction, chunking, retrieval) can be measured
against them. It contains data only. The tool is `scripts/evaluate_gold.py`; the procedure
is described in PR #49.

## Files

| file | content |
| --- | --- |
| `questions.json` | the owner's original questions (de-1, de-3, de-4), their `required_facts`, and the excluded LDA questions |
| `documents.json` | the 8 labelled Bundestag documents: number, type, date, official PDF URL, and the DIP text original in the frozen corpus `corpus-2026-10-26` (retrieval id, SHA-256). `pdf_sha256` / `dip_pdf_md5` stay `null` until the PDFs are acquired. |
| `candidates.jsonl` | **proposed** spans (status `candidate`), with who proposed them and how |
| `adjudications.jsonl` | one line per assessment: span, assessor (`claude`, `chatgpt`, `owner`), field, value, whether it is final |
| `gold.jsonl` | **only** spans that are verified in the official PDF and confirmed by the owner (status `confirmed`): 96 since the owner finalization of 2026-10-31. |
| `finalization.json` | evidence of the finalization: the decisions file (source commit, SHA-256), the reviewed input state (commit, manifest, every file's SHA-256), each adopted decision (decision id, span, field, value, SHA-256 of the content it judged) and the SHA-256 of the written data files |
| `schema.json` | JSON Schema of the records (documentation; `evaluate_gold.py validate` checks the same rules) |
| `MANIFEST.sha256` | SHA-256 of every file; `validate` fails when a file changed without a new manifest |

The three layers are never mixed. A candidate becomes gold only through a reviewed change
that adds an owner line in `adjudications.jsonl` and copies the record to `gold.jsonl` with
status `confirmed`. Nothing in this directory is derived from search results.

## Scope and limits

- **Documents:** 8 of the 45 DIP documents in the frozen corpus. 20/14669 (Warburg) is labelled for recovery passages only. Recall is therefore measured against these documents only, and is no statement about the completeness of retrieval in the corpus.
- **LDA (us-3, us-4) is excluded:** the assessor could not reach lda.gov. The register facts stay unverified candidates outside this directory (PR #49).
- **Labels:** G1-G33 proposed by Claude from reading whole documents (DIP text rendition, 2026-10-27). ChatGPT's independent assessment (PR #49, comment 6464876176) was imported on 2026-10-28 (owner decision): relevance, speaker, wording and PDF pages for G1-G33 as `chatgpt` lines in `adjudications.jsonl`, and its additional findings as candidates G34-G68 (`proposed_by: chatgpt`). The quotes are as ChatGPT gave them. Fact ids, number kinds, Stichtag and context fields of G34-G68 are Claude's proposals. Four of ChatGPT's rows were not imported: two repeat G6 and G7 (noted on those spans), and two are incomplete table ranges (21/915: years 2001-2015, institutions 1-18) waiting for a full transcription. ChatGPT's answers to the follow-up questions (PR #51, comment 6466713060) were imported the same day as provisional assessments: the two tables of 21/915 as table-cell candidates G69-G102, corrected wording for G53/G55 (`wording_correction`, checked against the PDF; the original quotes stay), pages for G57/G58, press sources for G6/G7, number kinds (G43 changed in the candidate) and a required-facts list per question next to Claude's (`required_facts_proposals`). For that list, de-3 was added to G13 and de-1 to G55-G58. Adjudication by the owner is pending.
- **Owner decisions of 2026-10-28** (owner lines in `adjudications.jsonl`, `final: true`; no span is confirmed yet, `gold.jsonl` stays empty): G53/G55 take ChatGPT's corrected wording (original in `quote_corrected_from`); G43 and G13 are the same category and fact (253 cases "aufgegriffen und aufgearbeitet" = "in Bearbeitung"); ChatGPT's required facts count; ChatGPT's grades count where they differed (G2, G8, G15, G17, G18, G21, G32, G23, G30); G6/G7 are government statements citing press coverage (`quoted_from`); numbers carry `approximate` and `flags` (BaFin burden: `includes_paid_and_potential`, `not_tax_damage`, `double_count_possible`); G13 also answers de-3, G55-G58 also de-1; the year table of 21/915 has the Stichtag 31.12.2024 of the same answer.
- **Owner finalization of 2026-10-31** (`scripts/finalize_gold.py`; decisions of the gold review page on `gold-review/owner@217e2249`, reviewed gold files of commit `11cd3e09`; procedure in `docs/gold-finalization.md`, rating rules in `docs/gold-bewertungsleitfaden.md`): all 102 spans decided. 96 confirmed and copied to `gold.jsonl`; 6 rejected (G34, G51, G62, G66, G67, G68: `status: rejected` in `candidates.jsonl`). Relevance 42 × 2, 54 × 1, 6 × 0. Claims of movers and questioners (G9, G10, G11, G28, G29, G31, G33) are confirmed as correct records with relevance 1; they stay claims (`C-…`, speaker `motion`/`questioners`), not facts. Each decision is an owner line with `source` (review commit, decision id) and `reason` (the owner's comment). The owner's relevance of 2026-10-28 for G2, G15, G17 and G18 was revised to 1; the new lines name the earlier line in `replaces`, the earlier lines stay. `finalization.json` records what was adopted; `finalize_gold.py --before` rebuilds the reviewed data files from it, byte for byte.
- **Which assessment counts:** owner, then chatgpt, then claude. A later owner decision on the same field counts only if `replaces` names the exact earlier owner line (value, date, source). The report shows the others where they differ.
- **Tables** (`table`): a table cell's quote is its row header and value as printed. With a `caption`, the cell must stand after the caption (within 4,000 characters), so that a short value is found in its table. A quote that starts or ends with a digit never matches part of a longer number. In the recall metrics all cells of one table count as one unit.

## Labelling rules

- **Speaker** (`speaker.role`): `government` (answer of the Bundesregierung), `questioners` (preface and question text of a Kleine/Große Anfrage), `motion` (Antrag), `committee`, `plenary_speaker`, `quoted_third_party` (`quoted_from` names the source). A figure given by questioners or movers is not confirmed by the government.
- **Number semantics** (`number_semantics[].kind`): "reclaimed" (`reclaimed`, `reclaimed_or_not_credited`, `reclaimed_or_refund_rejected`) is not `payment_received`; `suspected_volume_in_progress` is not `estimated_damage`; `reported_burden` (BaFin survey) is not a fiscal assessment.
- **Supersession** (`supersedes` / `superseded_by`) only between spans with the same `data_basis` and definition. For example, G4 (31.12.2024) supersedes G2 (31.12.2023). G19 (BaFin 2025/26, all supervisory areas) does **not** supersede G18 (2021 survey, banks only).
- **Context** (`needs_context`, `context_anchors`): the span is not interpretable alone. The anchors are words that must be present together with it (Stichtag, subject).
- **Relevance** (in `adjudications.jsonl`): 2 = answers the question directly, 1 = relevant with context or partly, 0 = not relevant or wrongly attributed.
- **Quotes** are the wording of DIP's text rendition. Verification against the official PDF (`verify-pdfs`) records the PDF wording and page, and marks unconfirmed spans `unverified`. Quotes are never edited to make them match.
- **Page breaks** (owner decision 2026-10-28): a span may cross a page break. Running headers and page numbers at the top of the next page may be left out (match level `L3`, the removed lines are recorded in `removed_headers`). Footers and other text are never removed.
- **PDF reading** (owner decision 2026-10-28): spans not found in the PDF's reading-order text are looked up in its layout text (`pdftotext -layout`, lines as printed). This keeps table rows together and the hyphen at a line end that reading order drops (`Cum-CumGestaltungen`). Such spans are marked `text_layer: layout`.
- **Wrongly transcribed quotes** stay `unverified` and are not corrected (G53, G55: single instead of double quotation marks). A corrected wording needs a new assessment.

Bundestag documents are official works (§ 5 UrhG). They are quoted here unaltered, and the PDFs themselves are not stored in the repository.

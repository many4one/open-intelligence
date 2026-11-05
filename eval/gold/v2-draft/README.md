# Quality model v2 (draft): statement catalogue for the eight Bundestag documents

Status: **draft**, written on 2026-11-02 as part of the architecture review
([docs/sanierung-2026-11/](../../../docs/sanierung-2026-11/README.md)). Nothing here
changes gold standard v1, which stays archived and unchanged in [`../v1/`](../v1/README.md).

## What this is

A catalogue of the statements the eight official PDFs actually make about the three original
research questions (de-1, de-3, de-4) and five new holdout questions (H1–H5). It was written
by reading the complete documents, **before any model output of the full-text experiment
existed** (method freeze for phase B, see
[`experiments/sanierung/phase-b/METHOD.md`](../../../experiments/sanierung/phase-b/METHOD.md)).
It is the independent reference for phase B3 and the seed of a statement-level quality model.

| file | content |
| --- | --- |
| `aussagenkatalog.jsonl` | 62 statements with 115 verbatim quotes, plus 9 quotes of the same statements in another document (`alternative_evidence`). Every quote verifies on its stated page of the SHA-256-verified PDFs of release `e7a-pdf-extraction-41468708703` with the runner's quotation checker; `verify_catalogue.py` repeats the check, with a falsification control. |
| `REVIEW-2026-11-05.md`, `review-2026-11-05-changes.json` | second review before the phase-B run: sample of 16 statements, whole-catalogue checks, 45 corrections |
| `verify_catalogue.py` | re-checks every quote in the PDFs (`--negative`: falsified variants must fail) |
| `questions.json` | the three v1 questions (original wording) and five holdout questions, each with requirement groups that reference statement ids, and answer-quality checks |
| `migration-v1-v2.json` | mapping of every v1 `fact_id` to v2 statement ids, and v1 spans without a v2 counterpart |
| `schema.json` | record schema |

## Rules that differ from v1

1. **The unit is a statement, not a text span.** A statement is self-contained: subject, value,
   unit, time (Stichtag or period), speaker status. Its evidence is one or more verbatim quotes
   that together carry it (table caption + row, figure + its qualifiers). A bare table cell is
   never a unit.
2. **Several locations may prove one statement.** S02 is proved by 20/12988 p. 1 or 21/548
   p. 2; an answer needs one of them. Repeated statements of the same survey in several
   documents are not independent corroboration and are not counted twice.
3. **One statement, one score.** The 4.8 bn figure and its four qualifiers (v1: G19, G55–G58,
   eight counters over two questions) are one statement (S41). The two tables of 21/915 that
   v1 counts as 34 spans are two statements (S23, S26).
4. **Speaker status is part of correctness.** A motion's estimate presented as a government
   figure is an error, not coverage.
5. **Four levels are reported separately:** document relevance, statement coverage (must/should),
   evidence quality (quote verified; context elements present; semantic support assessed),
   answer quality (checks in `questions.json`, human review).
6. **Holdout.** H1–H5 were not used by any experiment so far. They must not be used for tuning
   before the model is frozen (a frozen version gets a `MANIFEST.sha256` like v1); measure them
   once per candidate architecture.

## Coverage of the documents

| document | statements | notes |
| --- | ---: | --- |
| 21/915 | 20 | includes aggregates v1 lacks: provisions by Land and group (ca. 736 Mio. Euro), case distribution by year as one unit |
| 21/548 | 11 | includes the cross-document proof that no Cum/Cum cases were taken up after § 36a (v1 has it only in 21/915) |
| 21/7322 | 9 | includes the 2025/26 sector tables v1 rejected (G66–G68) |
| 20/14669 | 7 | recovery passages (Warburg) plus the 47 Mio. Euro quote v1 lacks |
| 20/12988 | 6 | |
| 20/14011 | 4 | includes the 19/15/20 breakdown v1 lacks |
| 21/2720 | 3 | |
| 21/226 | 2 | |

## Known limits

- One author (the reviewing agent), one reading pass. Relevance labels (must/should/context)
  are a proposal for the owner's adjudication, as in v1.
- "Verified" means the quote exists in the PDF text layer at the stated page. It says nothing
  about truth; a government figure is a government statement.
- The catalogue covers the eight labelled documents only. Document-level relevance for the
  45-document corpus is not part of this draft.

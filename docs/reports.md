# Reports

> **Eingefroren seit 17.11.2026** ([eingefroren.md](eingefroren.md)): Die Berichtspipeline `report` und
> `reports/render.py` werden nicht weiterentwickelt. Aktiv bleibt nur `reports/store.py` (Bereinigung beim
> Löschen eines Originals).

`open-intelligence report` answers a research question from the stored, processed
documents of the current scope (and public documents) in a cited report.

```text
question
  -> search (documents index; hybrid with a local embedding model, else full text)
  -> passages whose originals permit processing (and external processing, if needed)
  -> model: statements with verbatim quotations, per passage
  -> check 1, quotation (deterministic)
  -> check 2, semantic support (model judgment)
  -> gate: which statements may be used (below)
  -> model: report text from those statements only, with citations
  -> gate for the text: citations, numbers, model text check (below)
  -> report.md, report.html (self-contained, prints well), report.json (full provenance)
```

**Quotation (check 1).** *In the original*: found in the original bytes (HTML/XML/text,
green badge). *Only in the extracted text*: found in what Docling or the JSON rendering
produced (PDF/DOCX/JSON, amber badge); this is not a check against the original.
`--original-only` uses only the first kind. *Not found*: never used.

**Which statements are used.** A report (default) uses only statements with a found
quotation that the model judged *supported*. Missing, unreadable or failed verdicts
exclude a statement (fail closed) and are listed under "Prüfhinweise". `--draft` also
uses *uncertain* and *not checked* statements; the writing model sees each statement's
label (`[supported]`, `[uncertain]`, `[not checked]`) and the report is marked ENTWURF.
`--no-support-check` is allowed only with `--draft`.
In both modes a statement is not used if one of its capitalised words (names,
abbreviations, German nouns; not units such as Mio. or Milliarden, which the number check
covers) does not occur, as a word stem, in the passage or the source label (title,
provider, kind, id, date) the model was given. This deterministic term check stops actors
that occur nowhere in the source, which small models also judge "supported" (real run:
"Die BaFin hat 200 Mio. Euro zurückgefordert" for a passive sentence about figures
published by the BMF). A name that occurs elsewhere in the passage in another role is
left to the model checks.

**Which text is published.** The writing model's output is a proposal, checked block by
block. A summary point or paragraph is published only if it cites usable statements,
every number in it occurs in those statements, its capitalised words occur in the cited
passages or source labels (term check), and the model judges it supported by the cited
quotations (same check as check 2). Headings are checked the same way, otherwise
replaced by "Abschnitt n". The title is fixed ("Recherchebericht: question"); the model's
title and open questions stay in the JSON (open questions are shown only in drafts). A
withheld block appears in the report only as location and reason; its text is in
`report.json` under `quarantine` (in drafts also in a separate section "Nicht belegte
Modellausgabe"). If no statement is usable or no block passes, only `report.json` is
written: it records what was sent to which model, all checks, and for each failed or
unmatched model check the start of the model's reply (`diagnostics`).

**Footnotes.** A footnote stands for one established place of a quotation and names it:
the original byte range in a file (verified quotations), or the position in the extracted
passage (PDF/DOCX/JSON, not checked against the original bytes). The quotation must lie in
the passage the model read; if it occurs there more than once, or only outside that
passage, no single place is claimed ("Fundstelle: nicht eindeutig bestimmbar") and the
finding gets a footnote of its own. Findings share a footnote only at the same place. The
same wording at two places of one document (for example two speakers) gives two
footnotes, and so does the same wording in two documents. Copies of one source in
different files (a decision as HTML and as XML, same provider and record id) keep separate
footnotes: the same wording, once in each file, does not prove the same passage of the
source, and the representations are not aligned structurally. Quotations found in the
passage without a single place have the status `found_no_single_location` (report:
"ohne eindeutige Stelle im Original"); they are found, not verified.

**Corroboration (check 3)** is not assessed. Every report is labelled "Vorläufiger
Recherchebericht auf Basis einzelner Quellen — Aussagen nicht unabhängig bestätigt".
Several passages, copies or retrievals of the same material never count as independent
confirmation. A source reporting something does not make it true.

## Use

```sh
# a local model server on the Mac (Ollama, LM Studio, llama.cpp), OpenAI-compatible
export OI_MODEL_BASE_URL=http://localhost:11434/v1
export OI_TRUSTED_MODEL_ENDPOINTS=http://localhost:11434/v1   # your own infrastructure
export OI_MODEL=<model name in your server>
uv run open-intelligence report "Was sind die bisherigen wichtigsten Ergebnisse zu Cum-Cum?" --actor NAME
uv run open-intelligence report "..." --dry-run --actor NAME          # passages only, no model
uv run open-intelligence report "..." --workspace case-1 --limit 30 --actor NAME
uv run open-intelligence report "..." --draft --actor NAME            # also uncertain statements, marked
uv run open-intelligence report --prune --actor NAME                  # remove reports no longer permitted
```

- With `OI_EMBEDDING_MODEL` set (see [documents.md](documents.md)) passages are found by
  hybrid search, otherwise by full text (any term, ranked by BM25). `--mode` chooses.
- The report is written to a new folder `reports/<time>-<question>/` in the scope's
  directory (store root or workspace), files readable by the owner only. A symbolic link
  there is refused.
- Revocation: a stored report is deleted when an original it used is deleted
  (`originals delete`; a public original also removes workspace reports that used it) or
  when `report --prune` finds an original no longer stored or no longer permitting what
  the report needed (read, reference, process, persist; external processing for reports
  made with an external model). Run `--prune` after narrowing restrictions.
- `--out-dir NEW_DIR` exports to a directory that must not exist yet (files 0600, no
  symbolic links followed). Exports are outside the store and are **not** pruned.
- Exit codes: 0 report written, 1 no passages, no usable statements or no text passed
  the checks, 2 usage or authorization, 3 report written but some model requests failed,
  4 failed (for example: the support check failed, so nothing could be used).

## Models

The report needs one OpenAI-compatible chat endpoint. Typical setups:

- **MacBook Air with 32 GB:** a mid-size open model, e.g. Qwen3.6-27B (dense, Apache-2.0)
  or Qwen3.6-35B-A3B (computes with about 3 B parameters per token, so it is fast), about
  16-20 GB in 4-bit. Not yet evaluated with this pipeline.
- **Rented GPU for large models:** run vLLM (or another OpenAI-compatible server) on the
  GPU machine and reach it through an SSH tunnel, so the server is never exposed:
  `ssh -L 8000:localhost:8000 gpu-host`, then `OI_MODEL_BASE_URL=http://localhost:8000/v1`
  and the same URL in `OI_TRUSTED_MODEL_ENDPOINTS`. Listing it there is your decision to
  treat the rented machine as your own infrastructure. Such an endpoint is administratively
  trusted, never local (K1, ADR-079): passages go to it only from originals whose restrictions
  permit external processing, and not at all from a workspace at `keine_externe_ki`.
- **A model on this machine** is registered for the workspace with its literal loopback address
  (`workspace register-model-runtime`, README) and checked before every request.
- Any endpoint not listed in `OI_TRUSTED_MODEL_ENDPOINTS` is external: passages are sent
  only with `--allow-external`, and only for originals whose restrictions permit external
  processing (private files imported into a workspace do not, unless allowed at import).

Reasoning blocks (`<think>...</think>`) are removed before the model's JSON is read.
The former workflows `report-check.yml` and `report-api-check.yml` were removed on 2026-11-17
(see [eingefroren.md](eingefroren.md)). `report-check.yml` (pull-request
label `run-report-check`) runs the whole pipeline with a small model under Ollama on a
2-core GitHub runner; that checks the pipeline, not the quality of a mid-size model.
`report-api-check.yml` (label `run-report-api`)
runs three questions with the two models configured as repository secrets (`OI_MODEL_A`,
`OI_MODEL_B` at `OI_MODEL_BASE_URL`); that endpoint is external, so only public sources
are sent, with `--allow-external`.

## Limitations

- Check 2 and the text check are model judgments: a small or careless model can judge
  wrongly in both directions. Numbers and capitalised words are also checked
  deterministically, but only for presence: a name that occurs nearby in another role
  passes the term check.
- Quotations from PDF/DOCX/JSON are found in the extracted text, not in the original bytes.
- Exported reports (`--out-dir`) and copies are not revoked.
- Long questions over many documents are limited by `--limit` passages (default 20, at most 60).

# Reports

`open-intelligence report` answers a research question from the stored, processed
documents of the current scope (and public documents) in a cited report.

```text
question
  -> search (documents index; hybrid with a local embedding model, else full text)
  -> passages whose originals permit processing (and external processing, if needed)
  -> model: statements with verbatim quotations, per passage
  -> check 1, quotation (deterministic): against the original bytes for HTML/XML/text,
     against the extracted text for PDF/DOCX/JSON
  -> check 2, semantic support (model, labeled; unsupported statements are dropped)
  -> model: report text from the remaining statements only, with citations
  -> checks of the text (deterministic): citations must name usable statements,
     paragraphs without a citation and numbers missing from the cited statements are flagged
  -> report.md, report.html (self-contained, prints well), report.json (full provenance)
```

Check 3, independent corroboration, is not assessed. A source reporting something does
not make it true; the report says so.

## Use

```sh
# a local model server on the Mac (Ollama, LM Studio, llama.cpp), OpenAI-compatible
export OI_MODEL_BASE_URL=http://localhost:11434/v1
export OI_TRUSTED_MODEL_ENDPOINTS=http://localhost:11434/v1   # your own infrastructure
export OI_MODEL=<model name in your server>
uv run open-intelligence report "Was sind die bisherigen wichtigsten Ergebnisse zu Cum-Cum?" --actor NAME
uv run open-intelligence report "..." --dry-run --actor NAME          # passages only, no model
uv run open-intelligence report "..." --workspace case-1 --limit 30 --actor NAME
```

- With `OI_EMBEDDING_MODEL` set (see [documents.md](documents.md)) passages are found by
  hybrid search, otherwise by full text (any term, ranked by BM25). `--mode` chooses.
- The report is written to `reports/<time>-<question>/` in the scope's directory (store
  root or workspace), files readable by the owner only; `--out-dir` writes elsewhere.
- `--no-support-check` skips check 2 (fewer model requests; statements stay "not checked").
- Exit codes: 0 report written, 1 no passages or no usable statements, 2 usage or
  authorization, 3 report written but some model requests failed, 4 failed.

## Models

The report needs one OpenAI-compatible chat endpoint. Typical setups:

- **MacBook Air with 32 GB:** a mid-size open model, e.g. Qwen3.6-27B (dense, Apache-2.0)
  or Qwen3.6-35B-A3B (computes with about 3 B parameters per token, so it is fast), about
  16-20 GB in 4-bit. Not yet evaluated with this pipeline.
- **Rented GPU for large models:** run vLLM (or another OpenAI-compatible server) on the
  GPU machine and reach it through an SSH tunnel, so the server is never exposed:
  `ssh -L 8000:localhost:8000 gpu-host`, then `OI_MODEL_BASE_URL=http://localhost:8000/v1`
  and the same URL in `OI_TRUSTED_MODEL_ENDPOINTS`. Listing it there is your decision to
  treat the rented machine as your own infrastructure.
- Any endpoint not listed in `OI_TRUSTED_MODEL_ENDPOINTS` is external: passages are sent
  only with `--allow-external`, and only for originals whose restrictions permit external
  processing (private files imported into a workspace do not, unless allowed at import).

Reasoning blocks (`<think>...</think>`) are removed before the model's JSON is read.
The workflow [report-check.yml](../.github/workflows/report-check.yml) (pull-request
label `run-report-check`) runs the whole pipeline with a small model under Ollama on a
2-core GitHub runner; that checks the pipeline, not the quality of a mid-size model.

## Limitations

- The model may still misstate something its quotation does not say; check 2 is a model
  judgment, and names or dates in the report text are not checked deterministically
  (numbers are).
- Quotations from PDF/DOCX/JSON are checked against the extracted text, not the original bytes.
- A report is a file: deleting an original later does not delete reports that quote it.
- Long questions over many documents are limited by `--limit` passages (default 20, at most 60).

# Document extraction and local search

`open-intelligence documents` turns stored originals into a local full-text index.
The index can be searched with BM25 ranking, phrases and snippets.

```text
stored original (original store, unchanged)
  -> extraction: deterministic for HTML/XML/text/JSON, Docling for PDF/DOCX/PPTX/XLSX
  -> structured blocks: headings, paragraphs, list items, captions, tables, page references
  -> deterministic structure-aware chunks
  -> SQLite FTS5 index of the scope (store root or workspace)
  -> results shown only after a current authorization check
```

## Commands

```sh
uv run open-intelligence documents process <ID>... --actor NAME [--workspace W]   # or --all
uv run open-intelligence documents search 'Mueller "40 percent"' --actor NAME [--workspace W] [--provider dip] [--json]
uv run open-intelligence documents search 'Schmidt Invest' --phrase --actor NAME
uv run open-intelligence documents status --actor NAME [--workspace W]
uv run open-intelligence documents rebuild-index --actor NAME [--workspace W] [--reprocess]
```

- `process`
  - Reads each original through the original store. READ and PROCESS must be permitted by the operator, by the restrictions stored with the original, and by the current trusted restrictions.
  - Repeating the command changes nothing (`UNCHANGED`). Identical bytes from another retrieval are recorded as an additional capture, not as duplicate chunks.
  - `--force` re-extracts. `--target-chars` sets the chunk size; the maximum is twice the target.
  - `--ocr` enables local OCR for scanned PDFs (see below).
- `search`
  - All terms must occur; `"quoted words"` are phrases. `--phrase` treats the whole query as one phrase.
  - User input never reaches FTS5 as query syntax.
  - A result is shown only if every capture of its original is still stored and currently permits READ and REFERENCE. Anything else is counted as *withheld* and not shown.
    Each index record is checked on its own captures: the same bytes in a workspace and in the public area are decided separately.
  - Withheld results never push permitted ones out: the ranking is read page by page until enough permitted results are found, up to 2,000 ranked rows per index. If that bound is reached, `coverage.scan_limit_reached` names the index.
  - A workspace searches its own index and the public index, never another workspace.
- `status`: lists processed documents with extraction status and warnings, and stale entries (original deleted or no longer permitted).
- `rebuild-index`
  - Rebuilds the full-text table from the stored chunks.
  - Removes entries whose originals are gone or no longer permit processing.
  - With `--reprocess`, re-extracts every indexed original.
  - Originals are only read, never changed.
- Exit codes: 0 success, 1 nothing found, 2 usage or authorization error, 3 partial (some originals not extractable), 4 failed.

## Formats

| Format | Engine | Structure | Location kept |
| --- | --- | --- | --- |
| HTML | existing deterministic preparation (`ai/document.py`) | h1–h6 headings, table rows and cells, paragraphs | original byte range of the source block, *mapped* through the preparation |
| XML, plain text, JSON | same | lines as paragraphs | same |
| PDF (born-digital) | Docling, optional | headings, paragraphs, lists, captions, tables | page numbers |
| PDF (scanned) | Docling with OCR, only with `--ocr` | as above | page numbers |
| DOCX, PPTX, XLSX | Docling, optional | headings, paragraphs, tables | none (no pages) |
| ZIP archives, images, other binaries | none | marked `unsupported` | – |

Archives such as FARA bulk data or case-law ZIPs are not documents. Their contained originals are stored separately by the connectors.

Locations are reported with the basis they actually have:

- `location.extracted_text`: exact character offsets in the extracted text of the document (all block texts joined by newlines), so that the offsets select exactly the chunk text. `null` for a table part that repeats the header row, because such a part is not one contiguous piece of the extracted text.
- `location.pages`: page references from Docling.
- `location.original_bytes`: given only for deterministic formats. It is the byte range of the block(s) the chunk comes from, mapped through the text preparation. It is **not** a verified quotation location.

Exact quotation verification against original bytes remains the job of `analyze-original` and the graph import (`ai/evidence.py`).

## Docling: offline installation (CPU only)

Docling is an optional dependency group. The standard installation and the regular CI neither install it nor download models.

```sh
# with network access, once
uv sync --locked --group documents                 # Docling, CPU-only PyTorch on Linux
uv run --group documents docling-tools models download layout tableformer -o ~/oi-docling-models
# OCR for scanned PDFs (optional):
uv run --group documents docling-tools models download easyocr -o ~/oi-docling-models

# afterwards, offline
export OI_DOCLING_ARTIFACTS=~/oi-docling-models
uv run --group documents open-intelligence documents process --all --actor NAME
```

During processing:

- The Hugging Face hub is set to offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`) and remote services are disabled.
- Without `OI_DOCLING_ARTIFACTS`, a PDF is recorded as `unsupported` with an explanation. Nothing is downloaded automatically.
- DOCX, PPTX and XLSX need no models.
- OCR runs only with `--ocr`, uses local EasyOCR models with downloads disabled, and is never a silent fallback.
- No GPU is needed.

To move the installation to an offline machine, copy the virtual environment (or a wheelhouse built with `uv export --group documents` and `pip download`) and the model directory.

The workflow [documents-docling.yml](../.github/workflows/documents-docling.yml) installs the group with CPU-only PyTorch, downloads the models once and runs the real Docling tests offline. It also measures time and peak memory on the committed fixtures and public Bundestag PDFs, and posts the result in the pull request.

## Chunking

- A heading closes the current chunk and updates the heading ancestry that every chunk carries.
- Paragraphs are joined up to the target size. Longer blocks are split at sentence boundaries, then at whitespace; each piece is an exact slice of its block.
- A table is its own chunk, with a directly preceding caption if both fit. Large tables are split by rows, with the header row repeated when it takes at most half a chunk. Rows or headers longer than a chunk are split like long text. No chunk exceeds the maximum size.
- Chunk ids hash the source SHA-256, the processing digest (extractor, chunker, Docling version and settings), the position and the text. The same original processed with the same configuration gives the same ids.
- Docling's HybridChunker would download a Hugging Face tokenizer on first use, so sizes are measured in characters instead.

## Storage and scopes

- `documents.sqlite3` lives next to `index.sqlite3` in the partition directory: the store root for the public area, `workspaces/<id>/` for a workspace.
- It records its scope when created; opening it with another scope fails.
- Processing a public original inside a workspace writes the workspace index; the derived data stays private.
- Deleting an original with `originals delete` also removes it from that scope's document index. Other workspaces withhold such entries at search time until `rebuild-index` removes them.

## Limitations

- BM25 scores from the workspace index and the public index have different corpus statistics. Merged results are ordered by score, and each result shows which index it comes from.
- HTML structure is recovered from heading and table-row elements only. XML, text and JSON are indexed line by line.
- No embeddings, semantic search or question answering. A match shows where text occurs; it does not establish that a statement is true.
- Separation of scopes is for one local operator, as everywhere in the store. It is not access control between users.

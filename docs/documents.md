# Document extraction and local search

`open-intelligence documents` turns stored originals into a local full-text index.
The index can be searched with BM25 ranking, phrases and snippets, and optionally by
meaning (semantic search with local embeddings) or both combined (hybrid).

```text
stored original (original store, unchanged)
  -> extraction: deterministic for HTML/XML/text/JSON, Docling for PDF/DOCX/PPTX/XLSX
  -> structured blocks: headings, paragraphs, list items, captions, tables, page references
  -> deterministic structure-aware chunks
  -> SQLite FTS5 index of the scope (store root or workspace)
  -> optional: one embedding vector per chunk (local model, same index file)
  -> results shown only after a current authorization check
```

## Commands

```sh
uv run open-intelligence documents process <ID>... --actor NAME [--workspace W]   # or --all
uv run open-intelligence documents search 'Mueller "40 percent"' --actor NAME [--workspace W] [--provider dip] [--json]
uv run open-intelligence documents search 'Schmidt Invest' --phrase --actor NAME
uv run open-intelligence documents search 'Einfluss auf Krypto-Gesetzgebung' --mode hybrid --actor NAME
uv run open-intelligence documents embed --actor NAME [--workspace W] [--model-dir DIR] [--replace]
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
    `--match any` ranks chunks containing any of the terms by BM25 (common function words such as
    "und" or "the" are dropped from such queries).
  - `--mode semantic` ranks by embedding similarity, `--mode hybrid` fuses the BM25 (any term) and
    semantic rankings by reciprocal rank fusion. Both need a local embedding model (see below).
  - User input never reaches FTS5 as query syntax.
  - A result is shown only if every capture of its original is still stored and currently permits READ and REFERENCE. Anything else is counted as *withheld* and not shown.
    Each index record is checked on its own captures **and on every other stored copy of the same bytes in the same partition**, indexed or not (the strictest copy decides, as in the library; `ScopeContext.copies_permit`). The same bytes in a workspace and in the public area are decided separately.
  - A search is returned only if its protection did not change while it ran: at its end the blocks are read again and every original it returns or lists as a diagnostic candidate is checked again. If a block, a withdrawn permission or a deletion happened meanwhile, the whole search runs once more, so results, ranks, scores, counts and diagnostics never rest on an original that is no longer shown; if the protection changed again, the search stops with an error ("search again"). A page already sent is not recalled.
  - An original whose text version is blocked or deleted in the knowledge layer (`knowledge block text_version …`) is never a result, in any mode and for any caller. The search reads the blocks itself when it runs, through the one reading every module uses (`ScopeContext.blocked_originals`, `data/blocks.py`): those of the searching scope and those of the public area (a block in the public area holds for every workspace, a workspace's block in that workspace). Such an original is left out while ranking, so it appears in no result, snippet, count (`withheld_results`, `indexed_documents`) or diagnostic, and rebuilding the index changes nothing about it. If the blocks cannot be read, the search fails instead of answering. In the semantic and hybrid search a blocked or unselected original is left out before the ranking, so it takes no place before the scan limit, and `coverage.chunks_without_vectors` counts only chunks of originals the search may show.
  - Withheld results never push permitted ones out: the ranking is read page by page until enough permitted results are found, up to 2,000 ranked rows per index. If that bound is reached, `coverage.scan_limit_reached` names the index.
  - A workspace searches its own index and the public index, never another workspace.
- `embed`: computes missing vectors of this scope's index with a local model. Only chunks of
  originals that still permit READ and PROCESS are embedded. Another model is refused unless
  `--replace` (all vectors are recomputed). "Another model" means another profile: model files,
  revision, dimensions, query and document prefixes, token limit and how chunks become text
  (`embeddings.profile_digest`). `digest` remains the file digest used by existing restore
  checks; `profile_digest` is separate. A complete matching legacy description is accepted
  without rewriting the index or its vectors. Missing or mismatching profiles require explicit
  replacement. A vector is stored only if the profile still matches and its row still holds
  the same chunk (chunk id, heading path, text), so a chunk replaced during a run never gets
  the vector of the text it replaced.
- `status`: lists processed documents with extraction status and warnings, embedding coverage, and stale entries (original deleted or no longer permitted).
- `rebuild-index`
  - Rebuilds the full-text table from the stored chunks.
  - Removes entries whose originals are gone or no longer permit processing, as a deletion does: under the
    exclusive deletion lock, in small transactions (about 0.1 s each), the full-text entries overwritten at once.
  - With `--reprocess`, re-extracts every indexed original.
  - Originals are only read, never changed.
- Exit codes: 0 success, 1 nothing found, 2 usage or authorization error, 3 partial (some originals not extractable), 4 failed.

## Formats

| Format | Engine | Structure | Location kept |
| --- | --- | --- | --- |
| HTML | existing deterministic preparation (`ai/document.py`) | h1–h6 headings, table rows and cells, paragraphs | original byte range of the source block, *mapped* through the preparation |
| XML, plain text | same | lines as paragraphs | same |
| JSON (API responses, register filings) | generic JSON rendering | short values as `key.path: value` lines, long or multi-line strings as paragraphs (escapes decoded) | none (decoding changes the characters) |
| PDF (born-digital) | Docling, optional | headings, paragraphs, lists, captions, tables | page numbers |
| PDF (scanned) | Docling with OCR, only with `--ocr` | as above | page numbers |
| DOCX, PPTX, XLSX | Docling, optional | headings, paragraphs, tables | none (no pages) |
| ZIP archives, images, other binaries | none | marked `unsupported` | – |

Archives such as FARA bulk data or case-law ZIPs are not documents. Their contained originals are stored separately by the connectors.

Locations are reported with the basis they actually have:

- `location.extracted_text`: exact character offsets in the extracted text of the document (all block texts joined by newlines), so that the offsets select exactly the chunk text. `null` for a table part that repeats the header row, because such a part is not one contiguous piece of the extracted text.
- `location.pages`: page references from Docling.
- Text taken from Docling: page headers and footers are left out, also a page number that stands alone between dashes (`- 6 -`) where Docling places it wholly in the top or bottom tenth of its page; without a position it stays. A soft hyphen at the end of a line is removed, so the word is whole. Typographic quotation marks arrive as plain ones. A block names the first page it stands on: a paragraph that continues on the next page keeps the first page. Tables of contents and the numbers of enumerations (`(1)`, `a)`) can be missing. This text is derived and normalized: it serves finding, and a quote is verified in the text version of the original (`pdftotext` for a PDF), never in it. Measured on Bundestag prints in [audits/k0-dokumentverarbeitung.md](audits/k0-dokumentverarbeitung.md), section 8.
- `location.original_bytes`: given only for deterministic formats. It is the byte range of the block(s) the chunk comes from, mapped through the text preparation. It is **not** a verified quotation location.

Exact quotation verification against original bytes remains the job of the graph import (`ai/evidence.py`).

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
- **Docling runs in a child process within limits, isolated, never in the process that asks for it** (K3a, F6;
  `documents/docling_run.py`). It uses the protection of the PDF text extraction (`documents/source_text.py`):
  - macOS: `sandbox-exec` with a profile that lets the child read the interpreter, this environment, the package
    and the models, write only in its own temporary folder, and denies network, new processes and other programs;
    Linux: the seccomp filter of `pdftotext` (no new process, no other program); **under Linux nothing keeps the
    child from writing outside its folder or opening a connection**. Without isolation Docling is not started.
  - Limits (provisional, decision of 7.12.2026; to be fixed after measurements of large real documents on both
    systems): wall time 30 min; CPU time 4 × 30 min (`RLIMIT_CPU`, hard); 4 threads (set, not enforced; the CPU
    limit bounds their sum); memory budget 24 GiB, **watched, no hard limit** (macOS: physical footprint; Linux:
    resident set, plus `RLIMIT_AS` 64 GiB, which bounds the address space and not the memory held); one file at most
    1 GiB (`RLIMIT_FSIZE`, hard), its temporary folder at most 2 GiB (watched); output at most 256 MiB; 2,000 pages
    as before. One run of Docling at a time per store; a second one waits. If the process that started the run
    is killed, the child ends as well (a pipe whose write end only that process holds; a thread of the child ends
    it when the pipe ends): measured with real Docling 0.13–0.24 s after the kill (5 runs, a document of 352
    pages, while the models were loaded and during the conversion). Native code that holds Python's interpreter
    lock delays that for as long as it holds it. Once the parent is gone, its watches (memory, wall time,
    temporary folder) are gone too; what still bounds the child then is the CPU limit (4 × 30 min, hard), the
    limit of one file and, on macOS, the profile. A child blocked in native code without using CPU while it
    holds the lock is bounded by none of them; a child that was subverted could ignore the pipe.
  - Its temporary folder is a staging of the store (`ausgaben/`, as for outputs, ADR-079), removed after every run;
    one left by a process that ended is removed by the next run or by a deletion. A run therefore needs a store with
    a deletion identifier, like every output (`originals verify --repair` writes a missing one), and does not
    start while a deletion of an original is not finished.
  - A run that passes a limit, cannot be isolated or **does not end with a result** is ended as a whole process
    group, and **nothing of it is used**. A result is only an output of exactly the form of an extraction with the
    status ok or partial, from a child that ended with 0, whose temporary folder is within its limit when it has ended (one last look, as the watch
    looks only every 0.5 s). A folder whose size cannot be checked completely (a folder in it made unreadable, or
    any other error of the walk but a file that is already gone) counts as past the limit. No result is: a
    conversion that raised, a failure
    Docling reported (also a document it cannot convert at all), Docling or its models not usable
    (`docling_unavailable`, also when checked before a child is started), memory that could not be had
    (`memory_exhausted`, macOS and Linux: any memory error in the worker, also where Docling catches it and would
    only report a page as failed; under Linux also an allocation past the address-space limit), any
    other status or exit code. A relative `OI_DOCLING_ARTIFACTS` is the folder relative to the calling process,
    as before F6. ``partial`` stays a result as before: Docling could not read some pages and says so in its
    warnings, one for every page that failed. Up to 50 warnings are all kept; beyond, the first 49 and one sentence
    that names how many are not shown and how many there were in all („451 further warnings are not shown here
    (500 warnings in all)“). Only the number of single warnings is bounded: status (partial stays partial), pages
    and blocks are unchanged. The number counts warnings, not exactly pages; a warning added last (for example
    that no text was found and a scan needs OCR) is among those not shown. An earlier index of the document stays as it was; the reason
    is kept as a code in the index (table `aborted`, index format 3) and the Redaktion shows its German sentence
    („Die Aufbereitung für die Suche (Docling) dauerte länger als die Zeitgrenze von 1800 s …“). A later successful
    run removes it, and so do the deletion of the original and `rebuild-index` for a retrieval that is gone or no
    longer permitted. The table takes only the fixed codes and a number (a CHECK of the database). An index of
    format 3 with another table of aborts (the weaker check of unreleased states of this branch before 9 December
    2026) is refused on opening, as an unknown format is, and not changed; remove it and build it again.
  - A stand-in of the tests (`docling=`) is held to the same rules: no result is an abort with the same codes,
    and warnings are bounded the same way. What a stand-in does not pass through: the child itself, so not the
    check of the output's form and size, not the limits, and not the refusal of a staging while a deletion is
    open. Tests with a stand-in therefore show what is done with a result or an abort (index, record, messages),
    not the protection; that is tested with the real worker or a stand-in program run as the child
    (`tests/test_k3a_docling_limits.py`), and with real Docling (`tests/test_k3a_docling_real.py`).
  - Docling runs on the CPU in its child: the Apple GPU (MPS) is not reachable under the profile of macOS. The
    blocks are the same as without the protection (measured on macOS with the fixtures and real documents).

To move the installation to an offline machine, copy the virtual environment (or a wheelhouse built with `uv export --group documents` and `pip download`) and the model directory.

The workflow [documents-docling.yml](../.github/workflows/documents-docling.yml) installs the group with CPU-only PyTorch, downloads the models once and runs the real Docling tests offline. It also measures time and peak memory on the committed fixtures and public Bundestag PDFs, and posts the result in the pull request.

## Semantic search: local embeddings (CPU only)

An embedding model turns each chunk into a vector; texts with similar meaning get nearby
vectors. A question then finds passages that share no word with it, also across languages
(a German question, English lobbying filings).

```sh
# with network access, once
uv sync --locked --group embeddings                              # sentence-transformers, CPU-only PyTorch
uv run --group embeddings python scripts/fetch_embedding_model.py ~/oi-embedding-model   # Qwen3-Embedding-0.6B

# afterwards, offline
export OI_EMBEDDING_MODEL=~/oi-embedding-model
uv run --group embeddings open-intelligence documents embed --actor NAME
uv run --group embeddings open-intelligence documents search 'Wer ist verantwortlich?' --mode hybrid --actor NAME
```

- The default model is **Qwen/Qwen3-Embedding-0.6B** (Apache-2.0, 1.2 GB), pinned to the commit
  that was evaluated. In a small comparison (10 German questions on DIP texts, court decisions
  and U.S. LDA filings; one assessor; bge-m3 and granite timed out) it ranked best of the
  measured candidates and found the English filings for German questions, which
  multilingual-e5-small (14 times faster on the CPU) did not. This is an observation on that
  corpus, not a general quality ranking. Another model: `fetch_embedding_model.py MODEL DIR`.
- CPU and Apple GPU give the same vectors (e5-small and bge-m3: cosine 1.000000 in the macOS check); the GPU is
  only faster. Qwen3 embedded about 0.5 chunks per second on two Linux CPU cores.
- `fetch_embedding_model.py` resolves the revision to a commit, downloads only the files
  sentence-transformers needs and writes `oi-embedding.json` (model, commit, prompts, size and
  SHA-256 of every file). This is the only network step.
- Loading checks every listed file, its size and its SHA-256 (recomputed on every load, a few
  seconds for 1.2 GB), sets the Hugging Face hub offline and never runs code from the model
  repository (`trust_remote_code=False`). A changed file stops the command.
- The index stores one model per scope (name, commit, digest of the file list, dimensions)
  and one normalized float32 vector per chunk. Vectors disappear with their chunks
  (re-processing, deletion) and are recomputed by `embed`.
- Similarity of the same model is comparable across the workspace and the public index;
  an index embedded with another model is reported, not mixed in.
- Search is a full comparison with every vector (no approximate index); suitable up to
  some hundred thousand chunks. As in full-text search, the ranking is authorized from the
  top until enough permitted results are found, up to 2,000 rows per index
  (`coverage.scan_limit_reached` names an index where that bound was reached).
- A similarity score ranks passages for reading. It is not evidence that a passage supports
  a statement.

The former workflow `embeddings-compare.yml` (removed on 2026-11-17 with the other experiment
workflows, see [eingefroren.md](eingefroren.md)) compared
candidate models with full-text search on a real corpus (DIP texts and court decisions on
Cum-Cum/Cum-Ex, LDA filings of crypto companies) for the questions in
[semantic-questions.json](../examples/semantic-questions.json), and posts CPU cost and the
pooled top passages per question for relevance judgment.

## CPU or Apple GPU

`process`, `rebuild-index`, `embed` and `search` take `--device auto|cpu|mps` (or `OI_DEVICE`).

- `auto` (default) uses the GPU of an Apple silicon Mac (MPS) when a small test computation
  on it succeeds, otherwise the CPU. `mps` fails with an explanation where the GPU is not usable.
- No GPU is required; everything runs on the CPU. The device changes speed, not the stored
  data (results may differ in the last digits). The device used is recorded per processed PDF
  and per embedding run.
- Since K3a (F6) Docling always runs on the CPU, in its protected child: the GPU is not reachable
  under the sandbox of macOS. `--device` still decides for `embed` and `search`; for a processed
  PDF the device recorded is `cpu`.
- GitHub's macOS runners cannot use the GPU (virtual machines). The workflow
  [mac-check.yml](../.github/workflows/mac-check.yml) checks installation, tests and CPU
  times on Apple silicon there (started by the pull-request label `run-mac-check`). On a real Mac, compare CPU and GPU with:

```sh
uv sync --locked --group documents --group embeddings
uv run --group documents --group embeddings python scripts/measure_devices.py \
  --pdf some.pdf --model-dir ~/oi-embedding-model --store ~/open-intelligence-store
```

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
- Deleting an original with `originals delete` removes it from the document index of every affected scope at once: the scope it was stored in and, for an original of the public area, every workspace (`acquisition/deletion.py`). Where no copy backs it (ADR-080: a public copy never backs a workspace's deletion), the original goes from that index whole, whatever capture still holds it there; where a copy backs it, only the deleted capture goes. Processing refuses a blocked or deleted original (see "Blocked and deleted originals are not processed" below), so nothing of a deleted original's text is indexed again.
- Deleting a text version (`knowledge block text_version ID --reason … --delete`, also in the Redaktion and by `knowledge prune --apply`) takes its original out of the scope's document index at once, after the deletion has committed. A deletion in the public area also takes it out of every workspace's index, with or without a knowledge database there, and removes the workspace's own text files of that original (owner decision 3 of 19.12.2026); ended stagings of outputs are swept as well (decision 6). A step that fails does not undo the deletion: the command says what is left (numbers and scope names only), `knowledge verify` reports it, and `originals purge-derived --confirm` finishes it; so does `documents rebuild-index` for the index. The same finder reports and removes what deletions before Paket 11 left in an index: after the update `knowledge verify` names it once.
- A removal from the index (`DocumentIndex.remove_capture`, `remove_documents`) deletes the chunks of an original in
  small transactions of about 0.1 s with a short pause between them, then its captures, aborted runs and document
  row in one, so a stopped removal is found again and finished. The full-text table overwrites the entries of a
  deleted chunk at once (FTS5 `secure-delete`, ADR-080 amendment of Paket 11): the removed text is in no chunk, hit
  or vector afterwards (pieces can remain in unused page space until `knowledge compact`, see below), and no removal
  rewrites the whole index. A new index has this from its
  creation. An index made before is converted once (`secure-delete` on and one `optimize`, as long as one rewrite of
  the whole full-text table: about three minutes at 100,000 documents, during which other programs on that index
  fail after their 5 s wait) at the first removal of an indexed original from it, under the exclusive deletion
  lock; `originals delete` and `rebuild-index` say so. Opening or reading an index never converts it.
- Separator keys (Paket 13, stage E; ADR-080 amendment of Paket 13). FTS5 keeps for every page of a segment a key
  in `chunks_fts_idx`: the beginning of the page's first term, often the whole word. `secure-delete` removes a
  deleted term from its page but not that key, and FTS5 keeps the keys of pages an incremental merge has dropped
  from the front of a segment, so a word found only in a removed original could stay in plain text in the file (on
  the index of 100,000 documents one of three removed documents' marker words did). Every step of a removal now,
  before its commit, writes its deletions into the segments (`flush`), takes the terms of what it deleted from
  FTS5's own tokenizer in a database in memory, and replaces every key that begins such a term but not its page's
  present first term by that first term; a key of a dropped page goes. It is part of the step's transaction, so a
  stopped removal leaves no such key committed and stays open until it is run again. A page that does not look as
  FTS5 writes it makes the step derive the whole full-text table again (`rebuild`: slow on a large index, and it
  runs inside the step, whose changed pages stay in memory until its COMMIT, so at 100,000 documents it would need
  memory for the whole new table and hold the file for the whole rewrite; it did not happen in any test or
  measurement, because FTS5 does not write such pages). The claim index has no such keys (it is removed whole by
  every block or deletion). An index from which originals were removed before 20.12.2026 can still hold such
  keys. They are cleaned once, automatically (owner decision of 20.12.2026), like the conversion above: at the next
  removal of an indexed original from that index, under the exclusive deletion lock, never on opening. Every key is
  looked at in the steps of that removal (each about 0.1 s, a pause between, so readers wait no longer than behind a
  removal); a key that is not the beginning of its page's present first term is replaced by it, a key of a dropped
  page goes, and consumed segments go with the removal's own steps. A page that does not look as FTS5 writes it makes
  it derive the full-text table again (`rebuild`, as above). The mark that it is done (`oi-separators` in FTS5's
  configuration table) is set by its last step, so a cleanup that is ended starts again at the next removal. A new
  index has the mark from its creation, and `documents rebuild-index` sets it (a table derived again holds no such
  key). `originals delete`, `rebuild-index`, `knowledge block … --delete` and the Redaktion say once that it ran.
- Consumed segments (correction 1 of Paket 13; ADR-080 amendment of Paket 13). An incremental merge marks an input
  segment it has taken over whole as empty, but its pages and keys stay until the merge ends; they still held the
  words of a removed original in plain text, since `secure-delete` overwrites the row where the merge put it. Every
  step of a removal now deletes the pages and keys of such segments as well, a portion of 64 at a time within the
  step's time, and the removal ends only when none is left (until then the original's document row stays and the
  removal is open). A structure record that does not look as FTS5 writes it makes the step derive the table again.
- Unused page space (finding E1 of the review of stage E; owner decision of 20.12.2026, ADR-080 section 5): SQLite
  can leave older copies of cells in the unused space of a page when it rebuilds a page of a table; `secure_delete`
  does not reach them, so a piece of a removed text can stay in the bytes of this file (and of any other database)
  although no row holds it. It is a limit at file level: every deletion says so in one German sentence, and
  `knowledge compact` writes the files anew, after which none is left (docs/deployment.md, "When to compact").
- Measured for the separator keys on the same index of 100,000 documents (Paket 13, stage E): after removing the three
  documents of finding W3 the byte search over the whole file finds the marker word once before (as a key) and not
  at all after. Without other programs the removal of the three took 15.7 s and 13.9 s before and 14.3 s and 14.3 s
  after. With a search, a retrieval and a writer running beside it (cold cache, one original each, few runs): the
  longest commit, so the longest time the removal shut readers out, was 0.31 s to 1.16 s before and 0.65 s to
  1.16 s after; one search overlapped commits of the removal for up to 1.17 s before and 2.25 s after; a removal
  took 9.5 s to 50 s before and 26 s to 62 s after, with more refused commits (2 to 7 before, 4 to 11 after): the
  step now does FTS5's work before its commit and is therefore longer. Two of the runs after failed with "database
  is locked" while opening the index, 5 s to 7 s in, before any step; that comes from the writer beside it and
  happened to the code before as well.
- Measured on a synthetic index of 100,000 documents (49 GB, about 100 chunks each; Paket 11): removing one
  original took 188 s and 222 s in one transaction before, and every search, retrieval and write on the index
  failed meanwhile; after the conversion it takes 6 s to 14 s in 17 or 18 transactions. Each chunk takes 20 ms to
  40 ms, but the first chunk of a removal can take 3 s to 5 s while the file is not in the memory cache (the index
  is larger than the memory), so a program that waits its 5 s for the file can still fail once then. The removing
  connection keeps the pages of a step in memory until its commit (`cache_spill` off), so readers are not shut out
  early while that first chunk is being removed. Measured again with it (three removals): no program failed, the
  longest transaction was 4 s, but a reader still waited up to 4.99 s; staying under 5 s is not shown at this size.
- Readers wait only briefly behind a removal (Paket 12). A commit stops new readers and then waits for every read
  already running; at 100,000 documents one search reads for seconds, so every reader waited that long behind each
  commit of a removal, and the commit itself often failed after 5 s ("database is locked"). Each step's commit now
  waits at most 0.25 s, then 0.5 s, then 1 s for the reads in progress; if they go on longer, the step is rolled back,
  the readers get in, and after a pause of 0.12 s (longer than the 100 ms between two tries of SQLite's lock wait) it
  runs again. The last transaction of a removal does the same. A write lock another writer holds past 5 s is waited
  for again the same way. A step that cannot commit within 120 s fails as before; the deletion stays open and is
  finished later. That happens whenever a single search reads longer than 120 s, also at low load: at 100,000
  documents a search for a frequent word read 145 s and 150 s (second review of the wait step).
- So a reader waits behind a removal at most the longest commit wait (1 s) plus the writing of one commit, and,
  for a refused commit, its rollback. The writing is not bounded by the code; a step writes a few MB. A reader that
  arrives at the start of a window waits as long as the window, so the bound for one reader is the window, not the
  longest wait measured for a retrieval.
- Measured on the same index with three to five programs searching (cold cache), retrieving and in part writing
  (Paket 12 correction; 11 removals at a load of about 1.5 and 8 at a load of about 15, the second with the index
  file read over and over beside it): the longest time one removal shut readers out was between 0.61 s and
  1.24 s at low load (median of all windows 0.6 s) and at most 1.73 s under load (median 1.2 s); a retrieval
  waited at most 1.29 s and 1.31 s behind a removal. A twelfth removal at low load, without the first write into
  the cloned file paid beforehand (see below), shut readers out for 1.81 s. The writing of a commit was not measured
  directly: the window minus its commit wait gives at least about 0.25 s and 0.4 s for the longest, and at most the
  whole window. Before, with the same programs, a removal shut readers out for 3.1 s to 5.5 s, and 4 of 5 failed
  after 7.8 s to 14 s ("database is locked").
- Writing of other programs to the same disk makes the writing of a commit longer, and then the bound above does not
  hold (second review of the wait step, few runs): with one program writing 1 GB with fsync over and over beside
  it, a commit wrote at least 1.6 s and readers were shut out up to 2.6 s; with two such programs a commit wrote at
  least 15 s and readers were shut out up to 16 s. The removal finished in both; before, it failed after 5.7 s to
  6.2 s under the same load.
- The first write into a freshly cloned file (an APFS copy, as made by `cp -c` or a copy in the Finder) costs
  about 1.6 s to 4 s once, for whichever program writes first, independent of the removal (measured with plain
  file writes). In the first measurement of this step it was counted as the writing of the removal's first
  commit; up to 2.8 s were reported then. Whether a local APFS snapshot (Time Machine) brings this cost back after
  every snapshot was not measured.
- The price of the short waits: while searches keep running, most commits of a removal are refused and readers are
  shut out about 70 % to 80 % of the time the removal runs, each new read up to about 1.2 s. Under heavy load
  (load of 15, the index file read beside it) only 1 of 8 removals finished (in 192 s); in 5 a step found the
  reads ended within 1 s in none of its tries for 120 s, so the removal failed and stayed open, one of them only
  after 639 s in which it removed part of the chunks; 2 failed at their first read after 5 s, as before.
- Not changed by this: a reader still waits up to 5 s or more behind the commit of another writer of the index
  (processing, a new capture), which waits for the same long searches in the same way; and a removal whose first
  read cannot get the file within 5 s fails as before.
- The document index needs SQLite 3.46.1 or newer (FTS5 `secure-delete`; up to 3.46.0 deleting from the full-text
  index in that mode can damage it, fixed in 3.46.1). With an older library no index is made, none is converted,
  no original is processed again into an existing index, and nothing is removed from any index, also not from one
  made with a newer SQLite; the command says so, and a deletion stays open. Removing an original whole
  (`remove_documents`: the deletion of an original, the leftovers of deleted text versions, `rebuild-index`) is
  refused even when it has no chunks, and that deletion stays open. Removing a single capture or kept abort that
  deletes no chunk still works below 3.46.1, because it does not touch the full-text table. Processing an original again
  that has chunks is refused before its extraction. `documents rebuild-index` re-derives the full-text table from the
  stored chunks first and refuses only then, when it would remove something. Searching still works with SQLite 3.42
  to 3.46.0. With an SQLite older than 3.42 an index from which anything was ever removed cannot be read at all: the
  first removal raises the format version of the full-text table (from 4 to 5), which FTS5 before 3.42 refuses.

## Limitations

- BM25 scores from the workspace index and the public index have different corpus statistics. Merged results are ordered by score, and each result shows which index it comes from.
- HTML structure is recovered from heading and table-row elements only. XML, text and JSON are indexed line by line.
- No question answering: search returns passages to read. A match shows where text occurs; it does not establish that a statement is true.
- Embedding models truncate long chunks (at most 1024 tokens; e5-small: 512).
- What the protection of Docling (K3a, F6) does **not** guarantee:
  - **No hard memory limit.** The budget is watched (macOS: physical footprint, compressed memory included;
    Linux: resident set); the child is ended after it passed it, and nothing bounds what it holds until then. Under
    Linux `RLIMIT_AS` bounds only the address space, which PyTorch reserves far beyond what it holds. A hard bound
    of the memory held would need cgroups and is not built.
  - **Linux is no file or network isolation.** The seccomp filter refuses new processes and other programs; the
    child can read and write what the user can and open connections. Landlock or similar is a prerequisite for
    productive use under Linux.
  - **Memory adds up across stores and with `pdftotext`.** One run of Docling at a time holds per store, not per
    machine: two stores processed at once (two command lines, or the Redaktion and a command line on another
    store) run two children. Text versions (`pdftotext`, budget 1 GiB each) are not serialized with Docling; in the
    Redaktion each job runs in a thread of its own, and jobs that wait for the lock of Docling wait in the server.
  - **The budget of 24 GiB is per run, not for all runs together.** It is compared with the memory of the one
    child process; that process is the whole tree of the run, because the profile (macOS) and the seccomp filter
    (Linux) refuse any further process. The calling process (command line or Redaktion server) is not counted. On a
    machine with 32 GiB of shared memory one run may hold up to about 24 GiB before it is ended; the system then
    compresses and swaps, and two runs at once (two stores) can together exceed the memory of the machine before
    either reaches its budget.
  - **Threads are set, not enforced**; the CPU limit bounds their sum.
  - **After its parent was killed** the child ends within a fraction of a second (measured), but native code that
    holds Python's interpreter lock delays it, and a subverted child could ignore its lifeline; then only the CPU
    limit (4 × 30 min) ends it, no wall time and no memory watch, and a child blocked without using CPU nothing.
  - **A file or folder the child makes unremovable.** A folder made unreadable (`chmod 000`, macOS and Linux) ends
    the run (its size cannot be checked), nothing of it is used. A file made unchangeable (macOS: `chflags uchg`)
    can still be measured: the result of that run is used. In both cases the folder stays in the store (`ausgaben/`);
    no later run or output uses it. A deletion of an original is then **not complete** (its step "staging of
    outputs" names the folder) until the folder is freed — `chmod -R u+rwx` and, on macOS, `chflags -R nouchg` on the
    folder named — and `originals purge-derived` is run again.
  - **The watch of the temporary folder** walks the folder in the same round as the memory watch; a child that
    makes very many empty files slows every round, and with it the memory watch. A run is ended for the size of
    the folder only (and looked at once more after the child ended), not for the number of files.
  - **Memory of the calling process** (the Redaktion or the command line) while it takes over a result. Three
    kinds of statement, kept apart:
    - *Enforced:* the output is read only up to 256 MiB; more ends the run while it is read (`output_limit`).
      Nothing else bounds what taking it over costs.
    - *Measured* (macOS, Python 3.12, peak resident memory of a fresh process above its start, the output itself
      included; made-up outputs of 256 MiB that are valid extractions; first figure after parsing, second after the
      blocks are made of it): paragraphs of 300 characters 1.2 / 1.3 GiB; one paragraph of 256 MiB with one emoji
      at its start 2.5 / 2.5 GiB (one character outside the Basic Multilingual Plane makes every character of a
      text take 4 bytes); 2 million rows of three short cells and such a paragraph 2.9 / 3.1 GiB (the independent
      review measured 3.2 GiB after parsing and 0.14 GiB more for the blocks in this case); a table of 49 million
      cells of two characters 3.9 / 4.9 GiB; a table of 89 million empty rows 6.5 / 7.2 GiB. An output of 256 MiB
      that is no extraction (only empty lists) 6.5 GiB before it is refused. With real Docling on the product
      path: a generated XLSX of 1.2 million cells (74 MiB of output) about 0.3 GiB; a real document of 352 pages
      gives 1.1 MiB of output.
    - *Estimated, not proven:* the cost follows the number of values, not the bytes (an empty list is 3 bytes of
      JSON and about 80 bytes in Python). None of the figures above is an upper bound; the largest measured is
      7.2 GiB. Chunking and writing the index come on top and are not measured here.
    This memory is not counted in the budget of the child. A bound for it is an open architecture point for the
    audit after K3a.
  - **The size check of the temporary folder fails closed, sometimes for a wrong reason.** Any error of the walk
    ends the run as `temp_limit`, also one that is not the child's doing (a folder replaced by a file between
    listing and reading, no more file descriptors or memory in the calling process); the sentence then names the
    limit although the size was not measured. During a run a child could keep a large folder out of sight of the
    watch (renaming it back and forth; under Linux its `TMPDIR` may be made a link, which slows the watch); the
    look after it ended is what counts before anything is taken.
  - **Any memory error ends the run** (`memory_exhausted`), also one a library catches on purpose to try again
    with less. If the guard cannot be switched on, the run is not made (`limits_not_set`).
  - **Index format 3 is bound to the list of codes**: the table of aborts is compared as text on opening. A new
    code therefore needs a new format version; without one, every existing index of format 3 would be refused.
  - **A page that failed** inside Docling for a reason it caught (other than memory) stays a page that failed in
    a partial result, as before F6; under the macOS profile a refused file access would look like that (not
    seen in the 59 documents compared).
  - **`sandbox-exec`** is marked as deprecated by Apple; without it Docling does not run on macOS.
  - **Speed.** Each run loads the models anew in its child (about 2.5 s on an M6); large documents ran as fast as
    before with 4 threads. The Apple GPU is not used.
  - What Docling reports as warnings of a run that ended normally (for example „Docling: Page 2 failed to parse.“)
    is kept as before F6, in English and possibly with text of the document (open point O-3); the reasons of an
    abort are fixed codes with German sentences. Because a warning may repeat text, it is shown only where its
    original may be shown: `documents status` (also `--json`) prints one fixed note instead of the warnings of an
    original that is blocked or no longer permitted (the decision of the search for an index record), and for the
    same original `documents status --json` gives no record id of any of its captures (for an imported file that is
    its file name; the document stays listed with SHA-256, retrieval ids, status and counts; the index keeps the
    record id; a record whose decision cannot be made, for example because block data cannot be read, is withheld
    the same way and listed as not permitted, and the report goes on), and
    `documents process` prints that note for an original that is blocked while that run extracts it (see below).
    The index keeps the warnings with the row, as it keeps the chunks; a block does not remove them, deleting the
    text version or `originals delete` does.
  - **Blocked and deleted originals are not processed** (owner decision 8 of 17.12.2026, built in Paket 11 of
    #207): an original whose text version is blocked or deleted in the knowledge layer of the scope (for a
    workspace also in the public area) may be processed for search only with a recorded permission by block
    reason and source rules. No such permission can be recorded yet, so `documents process` (also `--force`),
    `documents rebuild-index --reprocess` and the job of the Redaktion refuse it (`refused`, a fixed message
    without wording or path): nothing is extracted, no row, capture or aborted run is written. Block data that
    cannot be read refuses as well (fail closed). The blocks are asked once at the start under the shared deletion
    lock; at each write (a capture added, an aborted run kept, the index written) they are asked again under the
    same lock only if the deletion identifier changed since the start, that is, if a deletion ran meanwhile (or
    the identifier cannot be read). So a deletion during the extraction leaves nothing in the index. **Limit:** a
    block alone does not change the identifier: a block set while one run extracts the original does not stop
    that run; its row is written and withheld wherever it is read, and the next run is refused.
    Because `documents process --all` takes every stored original, each blocked or deleted original is refused
    on every such run: as long as one is stored, the run does not end with success but as partial (or as failed
    if nothing else is processed). A regular run (cron, monitoring) cannot tell a new failure from the exit code
    alone and should read the list of outcomes.
  - A document index of format 3 cannot be opened by a program from before F6 (“unsupported document index
    format”); it can be rebuilt from the originals (`rebuild-index --reprocess`).
- Separation of scopes is for one local operator, as everywhere in the store. It is not access control between users.

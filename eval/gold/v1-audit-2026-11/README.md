# Audit of gold standard v1 (2026-11-02)

Gold standard v1 ([`../v1/`](../v1/README.md)) stays unchanged and archived; its historical
results keep their meaning. This directory holds the independent review of its 96 confirmed
spans against the complete official PDFs (release `e7a-pdf-extraction-41468708703`, SHA-256
verified). The written assessment is
[docs/sanierung-2026-11/A-goldstandard-v1-pruefung.md](../../../docs/sanierung-2026-11/A-goldstandard-v1-pruefung.md).

| file | content |
| --- | --- |
| `classification.jsonl` | one record per span: class A–D, the context a reader needs, flagged problems, the PDF page found in this audit, effective relevance and all assessors' grades |
| `summary.json` | counts |

Classes:

- **A** – self-contained evidence: subject, value and time are in the quoted text, or the text is
  time-independent (31 spans).
- **B** – meaningful only with context: Stichtag, subject, table caption or column header stand
  elsewhere (22 spans).
- **C** – redundant with another span of the same document and fact, where the other span is the
  better evidence (9 spans). Both spans may be correct; the problem is the double count.
- **D** – not an evidence unit on its own: bare table cells `2001 1`, `Institut 1 229 900 000,00`,
  `253` (34 spans, all table cells of 21/915 pages 3–5).

The notes field flags inconsistent grading (`INKONSISTENT`), disputed relevance (`STRITTIG`),
fragments and duplicates. Pages were located by this audit in the PDF text layer; for 90 spans
on a single page, six spans cross a page break (`2-3`) or needed a loose match.

"""Document-centric research path (phase F1 of the 2026-11 architecture review).

Isolated from the production document index: a set of original PDFs is read page by page,
a language model reads whole documents (or the passages of an earlier retrieval, for the
comparison conditions), returns statements with verbatim quotations, and every quotation is
checked deterministically against the page text of the SHA-256-verified original. Nothing
here changes stored data or the existing ``documents``/``report`` commands.

Experimental: results are a comparison of conditions (``experiments/sanierung/phase-b``),
not a product feature. Statements are model interpretations; a found quotation shows that
the page contains the text, not that the statement follows from it or is true.
"""

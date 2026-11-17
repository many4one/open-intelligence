"""Frozen since 2026-11-17 (docs/eingefroren.md): kept and tested, not developed further.

Local review of results against their sources: read-only adapters to existing data
(``sources``), append-only human ratings and a deliberate export (``ratings``), the
owner's gold review (``gold``: draft decisions apart from the gold files; ``gitsync``:
backup of the decisions file to a review branch), and an optional Streamlit interface
(``app``, ``gold_page``, started with ``python -m open_intelligence.review``).

Nothing here changes originals, indexes, analyses or the gold standard. Streamlit is not a
dependency of the platform: only ``app`` and the launcher import it.
"""

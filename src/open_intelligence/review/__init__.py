"""Local review of results against their sources: read-only adapters to existing data
(``sources``), append-only human ratings and a deliberate export (``ratings``), and an
optional Streamlit interface (``app``, started with ``python -m open_intelligence.review``).

Nothing here changes originals, indexes, analyses or the gold standard. Streamlit is not a
dependency of the platform: only ``app`` and the launcher import it.
"""

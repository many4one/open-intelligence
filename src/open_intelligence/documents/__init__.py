"""Document processing for local search: stored original -> extraction -> structured
text -> chunks -> SQLite FTS5 index (one per scope partition) -> authorized results.

Everything here is derived data: it is rebuilt from the originals in the original
store and never replaces them. Extraction runs locally only.
"""

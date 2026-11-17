"""Comparison of documents for shared wording, case by case.

A **comparison order** (``order``) names source documents (e.g. lobby submissions) and target
documents (e.g. versions of a law) by the SHA-256 of their stored originals. ``run`` resolves
them in the store under the usual authorization, takes their text, compares every source with
every target (``documents.reuse``) and returns a result record with provenance. ``pages``
renders the record as self-contained HTML: an overview and one side-by-side page per pair.

No language model. A match shows shared wording, not who wrote it first, why, or its effect.
"""

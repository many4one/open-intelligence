"""Knowledge layer (ADR-068): claims with evidence, evidence states and assessments,
knowledge entries and relationships, stored text versions and history references.

A scope (the public area or a private workspace) keeps them in ``wissen.sqlite3`` next to
``cases.sqlite3``; text versions are files under ``wissen/texte/``. Records are appended, never
rewritten, except where a legally required deletion removes content (a tombstone remains).
Terms: CONTEXT.md, section „Wissen und Redaktion“.
"""

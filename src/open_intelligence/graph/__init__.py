"""Persistent, source-aware entity and relationship store (SQLite), mapped to FollowTheMoney.

Every fact is an *assertion* by one source (original SHA-256 plus locator), attached to
a canonical entity or relationship. Repeated imports are idempotent; different sources
stay separate assertions; entities are only unified through hard identifiers (LEI, CIK).
"""

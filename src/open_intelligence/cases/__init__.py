"""Cases: a research question and the stored originals that belong to it.

A case lives in one partition (the public area or a private workspace) in
``cases.sqlite3``. Each member names a stored original by SHA-256 and records its role
(source, target, hint), how it came into the case and whether a person confirmed it.
Comparison orders are generated from a case instead of being written by hand.
"""

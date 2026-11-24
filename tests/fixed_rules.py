"""Test stand-in for the sources' rules (``original_store.SourceRules``): a fixed table of
current trusted restrictions per provider (a provider not in the table has none configured) and
of the disclosure per provider (default: excerpts only)."""

from open_intelligence.data.original_store import Disclosure

EXCERPTS = Disclosure(False, False, "not an official source")


class FixedRules:
    def __init__(self, table=None, disclosures=None):
        self.table = dict(table or {})
        self.disclosures = dict(disclosures or {})

    def current(self, retrieval):
        return self.table.get(retrieval.provider)

    def disclosure(self, retrieval):
        return self.disclosures.get(retrieval.provider, EXCERPTS)


NONE = FixedRules()  # no current restrictions configured: only the stored ones apply

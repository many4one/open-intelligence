"""Test stand-in for the sources' rules (``original_store.SourceRules``): a fixed table of
current trusted restrictions per provider; a provider not in the table has none configured."""


class FixedRules:
    def __init__(self, table=None):
        self.table = dict(table or {})

    def current(self, retrieval):
        return self.table.get(retrieval.provider)


NONE = FixedRules()  # no current restrictions configured: only the stored ones apply

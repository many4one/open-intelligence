"""#207 Paket 13, p13-befunde-D.md point 4: the German sentence for a database that cannot be checked is pinned on the
refusal ``store_check.before_passing_on`` really raises, not on a sentence typed into the test, so a changed English
sentence cannot fall back to the general one unnoticed. Synthetic store only."""

import sqlite3

from open_intelligence import cli_common
from open_intelligence.data import store_check
from open_intelligence.data.original_store import StoreError
from open_intelligence.redaktion.messages import german

from test_p12_passing_on import LIBRARY, built, made, root  # noqa: F401  (fixtures)


def test_the_refusal_raised_for_a_database_that_cannot_be_checked_is_said_in_german(root, made):  # noqa: F811
    def failing(name, db):
        raise sqlite3.OperationalError("disk I/O error")
    try:
        store_check.before_passing_on(cli_common.context(str(root), LIBRARY), also=failing)
    except StoreError as refused:
        detail = refused.detail
    else:
        raise AssertionError("no refusal")
    said = german(f"store_unavailable: {detail}")
    assert said.startswith("Die Datenbank wissen.sqlite3 lässt sich nicht prüfen"), (detail, said)
    assert "nichts weitergegeben" in said and str(root) not in said

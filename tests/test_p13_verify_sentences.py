"""#207 Paket 13: the German sentence of a refusal for a database that cannot be checked is pinned
(p12-befunde-k1.md, N-K1). Without it the refusal fell back to the general sentence unnoticed."""

from open_intelligence.data import store_check
from open_intelligence.redaktion.messages import german


def test_a_database_that_cannot_be_checked_is_said_so_in_german():
    # the refusal ``store_check.before_passing_on`` raises when its further check cannot read a whole database
    said = german("store_unavailable: database wissen.sqlite3 cannot be checked (SQLITE_ERROR); nothing is put out")
    assert said.startswith("Die Datenbank wissen.sqlite3 lässt sich nicht prüfen"), said
    assert "(SQLITE_ERROR)" in said and "nichts weitergegeben" in said and "knowledge verify" in said


def test_the_other_refusals_keep_their_own_sentences():
    """The sentence above is not the general one, and the four refusals of ``store_check.refusal`` are not it."""
    general = german("store_unavailable: OperationalError")
    for state in (store_check.DAMAGED, store_check.INTERRUPTED, store_check.UNREADABLE, store_check.BUSY):
        said = german("store_unavailable: " + store_check.refusal(store_check.Finding("wissen.sqlite3", state)))
        assert "lässt sich nicht prüfen" not in said and said != general

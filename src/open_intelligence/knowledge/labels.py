"""German names of the states the knowledge layer reports: one table for the command line and the Redaktion.

The stores keep their English state codes; every entry point that shows them to a person uses this table, so a
new state (for example ``research``, C1.0d) is named everywhere at once. ``state_name`` never fails: an unknown
code is shown as it is.
"""

from __future__ import annotations

STATES = {"verified": "verifiziert", "not_found": "nicht gefunden", "none": "kein Beleg", "open": "offen",
          "confirmed": "bestätigt", "corrected": "korrigiert", "rejected": "verworfen", "uncertain": "unsicher",
          "disputed": "strittig", "review_again": "erneut zu prüfen", "corroborated": "bestätigt durch Quellen",
          "unchecked": "ungeprüft", "unavailable": "derzeit nicht prüfbar", "changed": "geändert",
          "research": "weitere Recherche verlangt",
          "recheck": "neu zu belegen (Zitat steht nur in einer früheren Textfassung, nicht im heutigen Text)"}
# A historical quote (``status()["quote_today"]``): why it waits, as the command line says it. The page of a
# claim in the Redaktion words the same states from these sentences and tells one more apart: today's text
# version is not stored (``redaktion/messages.py``, ``TODAY_PAGE``).
TODAY = {
    "recheck": "Neu zu belegen: Das Zitat steht nur in der früheren Textfassung, nicht im heutigen Text des "
               "Originals. Es bleibt dort nachprüfbar, ist aber für eine neue Veröffentlichung nicht verwendbar, "
               "bis es aus der aktuellen Textfassung neu belegt ist.",
    "unavailable": "Heutige Prüfung nicht möglich: Ob das Zitat im heutigen Text des Originals steht, ließ sich "
                   "nicht feststellen. Es bleibt in seiner früheren Textfassung nachprüfbar, ist aber nicht "
                   "verwendbar, bis die Prüfung wieder möglich ist."}


def state_name(code) -> str:
    """The German name of a state code, or the code itself if it has none."""
    return STATES.get(str(code), str(code))

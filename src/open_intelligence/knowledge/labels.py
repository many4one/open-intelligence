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


# What a block reaches (``data.blocks.ways``), named for a person when the block is made and before it, on the
# command line and in the Redaktion alike (#207, Paket 6, r3-wege-5). A note alone is no ban: the ways named
# as blocked are refused by the outputs themselves (``data.protection``).
WAYS = {"place": "die gesperrte Stelle selbst (Anzeige, Artikel, Exporte, Teilungen)",
        "document_text": "der Text dieses Dokuments mit jedem Zitat daraus",
        "case_package": "Fallpakete mit dem ganzen Dokument",
        "third_party_copy": "Kopien und Seiten des Dokuments für Dritte",
        "external_model": "Anfragen mit dem Dokument an Modelle außerhalb dieses Rechners",
        "own_use": "das Dokument für den eigenen Gebrauch und für Modelle auf diesem Rechner",
        "rest_of_document": "die übrigen Stellen desselben Dokuments in anderen Aussagen und Artikeln"}
# Said of a way that stays open, whatever was blocked: what a package leaves out, what refuses it
# (``store.hidden_places``) and what it still shows.
PACKAGE_LIMITS = ("gesperrte Zitate sind darin ausgelassen; ein gesperrtes Zitat, das im Original nicht gefunden wurde, "
                  "verhindert das Paket; bei einem Verlaufsbefund bleibt der Wortlaut des Gesetzes lesbar")
WAY_LIMITS = {"case_package": f" ({PACKAGE_LIMITS})"}
WAY_HINTS = {"block_text_version": "Soll das ganze Dokument nicht mehr hinausgehen, seine Textfassung sperren."}


def ways_text(ways: dict) -> str:
    """One sentence: which ways a block closed and which stay open (``data.blocks.ways``)."""
    closed = "; ".join(WAYS.get(code, code) for code in ways.get("blocked", []))
    text = f"Gesperrt: {closed or '–'}."
    if ways.get("open"):
        text += (" Weiter offen: "
                 + "; ".join(WAYS.get(code, code) + WAY_LIMITS.get(code, "") for code in ways["open"]) + ".")
    if ways.get("unread"):
        text += (" Nicht feststellbar, weil die Sperrdaten gerade nicht lesbar sind (bis dahin verweigert): "
                 + "; ".join(WAYS.get(code, code) for code in ways["unread"]) + ".")
    hint = WAY_HINTS.get(ways.get("hint") or "")
    return text + (f" {hint}" if hint else "")


# The one cleanup of the keys earlier removals left in the document index (#207 Paket 13, owner decision 20.12.2026).
CLEANED_NOTE = ("Der Dokumentindex von {} wurde einmal bereinigt: Suchschlüssel mit Wörtern gelöschter Originale, die "
                "frühere Löschungen hinterlassen hatten, sind entfernt.")


def deletion_notes(result: dict) -> list[str]:
    """After a block or deletion (Paket 11 of #207): what of a deleted text version's text derived data still holds
    because a step failed (``unfinished``), the scopes whose document index was converted or cleaned once on the way,
    and after every deletion that pieces may remain in the free space of the files until ``knowledge compact``
    (``FREE_SPACE``). Numbers and scope names only."""
    notes = []
    if result.get("document_index_converted"):
        notes.append("Der Dokumentindex von " + ", ".join(result["document_index_converted"]) + " wurde einmal "
                     "umgestellt: Löschungen überschreiben die gelöschten Sucheinträge von nun an sofort.")
    if result.get("document_index_cleaned"):
        notes.append(CLEANED_NOTE.format(", ".join(result["document_index_cleaned"])))
    if result.get("unfinished"):
        notes.append("Noch nicht abgeschlossen (die Löschung selbst gilt; 'originals purge-derived --confirm' "
                     "beendet den Rest): " + "; ".join(result["unfinished"]))
    if result.get("mode") == "deleted":         # E1 (#207 Paket 13, owner decision of 20.12.2026)
        from open_intelligence.data.compaction import FREE_SPACE
        notes.append(FREE_SPACE)
    return notes


def passing_on_note(reasons: dict, barring) -> str:
    """Before a claim, a quote or a history comparison is blocked: which reasons also keep the whole document
    from going out, and which leave it open. ``reasons``: code → German name; ``barring``: the codes that bar
    passing on (``data.blocks.PASSING_ON_BARRED_BY``)."""
    barred = [name for code, name in reasons.items() if code in barring]
    kept = [name for code, name in reasons.items() if code not in barring]
    whole = ", ".join(WAYS[code] for code in ("case_package", "third_party_copy", "external_model"))
    return (f"Mit den Gründen {', '.join(barred)} geht auch das ganze Dokument nicht mehr hinaus ({whole}). "
            f"Mit {', '.join(kept)} bleiben diese Wege offen; für Fallpakete gilt dabei: {PACKAGE_LIMITS}. "
            "Soll das ganze Dokument nicht mehr hinausgehen, dafür die Textfassung sperren.")


# A corrected version („korrigierte Fassung“, ``KnowledgeStore.add_claim(supersedes=…)``) replaces the claim it
# corrects at once: the old claim is not usable from that moment, whatever happens to the new one (rule of today,
# kept by the owner's decision 5 in its recommended form; #207, Paket 6, r3-alltag-2). The way back exists only as a
# recorded decision of a person (``KnowledgeStore.end_supersession``: who, when, a reason of a fixed list), never by
# itself. Said before and after, on the command line and in the Redaktion alike.
def supersede_warning(claim) -> str:
    """Before a corrected version of claim ``claim`` is made."""
    return (f"Achtung: Mit dem Anlegen ist A{claim} sofort ersetzt und nicht mehr verwendbar, auch bevor die neue "
            f"Aussage belegt oder geprüft ist. Freigaben von Artikeln, die A{claim} zitieren, gelten dann nicht mehr, "
            f"ihre Exporte sind betroffen. Verwerfen, Sperren oder Löschen der neuen Aussage macht A{claim} nicht "
            "wieder verwendbar. Zurück geht es nur durch eine ausdrücklich festgehaltene Entscheidung "
            f"(„Ersetzung beenden“, mit Name, Zeit und Grund); danach ist A{claim} neu zu prüfen, frühere "
            "Prüfungen und Freigaben kehren nicht zurück.")


def superseded_now(claim, successor) -> str:
    """After claim ``successor`` was made as a corrected version of claim ``claim``."""
    return (f"A{claim} ist ab jetzt durch A{successor} ersetzt und nicht mehr verwendbar; Artikel, die A{claim} "
            "zitieren, verlieren ihre Freigabe. Von selbst wird das nicht rückgängig gemacht: zurück geht es nur "
            "durch eine festgehaltene Entscheidung („Ersetzung beenden“, mit Grund).")


# Why a person ends the replacement of a claim by its corrected version (``SUPERSESSION_END_REASONS`` of the
# knowledge store): a fixed list, no free text.
SUPERSESSION_END_REASONS = {
    "korrektur_irrtuemlich": "Korrektur irrtümlich angelegt",
    "falsche_aussage_ersetzt": "Falsche Aussage als ersetzt angegeben",
    "korrektur_verworfen": "Korrektur verworfen, die frühere Fassung gilt",
    "eigenstaendige_aussage": "Neue Aussage ist eigenständig, keine Korrektur"}


def end_reason_name(code) -> str:
    """The German name of a reason for ending a replacement, or the code itself if it has none."""
    return SUPERSESSION_END_REASONS.get(str(code), str(code))


def supersession_ended(claim, successor, state) -> str:
    """After a person ended the replacement of claim ``claim`` by its corrected version ``successor``."""
    return (f"Ersetzung beendet: A{successor} ersetzt A{claim} nicht mehr (Entscheidung festgehalten). A{claim} hat "
            f"jetzt Belegstand {state} und ist neu zu prüfen; frühere Prüfungen und Freigaben gelten nicht wieder. "
            f"A{successor} bleibt, wie sie ist.")


def supersession_end_line(end) -> str:
    """One ended replacement (``KnowledgeStore.supersession_ends``), for the history of a claim."""
    when = str(end["at"])[:16].replace("T", " ")
    return (f"Ersetzung von A{end['claim']} durch A{end['successor']} beendet am {when} "
            f"von {end['actor']}: {end_reason_name(end['reason'])}")

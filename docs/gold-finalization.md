# Gold-Standard finalisieren

Mit `scripts/finalize_gold.py` werden die Entscheidungen der Ownerin von der Prüfseite (`eval/gold-review/decisions.jsonl` auf `gold-review/owner`) in `eval/gold/v1` übernommen. Der Ablauf ist reproduzierbar und schreibt entweder alles oder nichts.

```
python scripts/finalize_gold.py --gold eval/gold/v1 --decisions decisions.jsonl --source "gold-review/owner@<commit>"            # Plan, nichts wird geschrieben
python scripts/finalize_gold.py ... --preview DIR    # fertige Dateien nur in DIR, für den Diff
python scripts/finalize_gold.py ... --write          # schreiben, nur wenn das Ergebnis gültig ist
```

## Prüfungen vor dem Schreiben

- **Entscheidungsdatei:** Sie wird vollständig geprüft: Format, eindeutige IDs, lückenloser Verlauf, bekannte Stellen (dieselbe Prüfung wie auf der Prüfseite). Jede Zeile muss von der Ownerin stammen und auf genau diesen Gold-Dateien entstanden sein (Gold-Manifest und Input-Digest der Zeile).
- **Letzte Entscheidung:** Je Stelle und Feld gilt die letzte Entscheidung. Frühere bleiben in der Entscheidungsdatei.
- **Vollständigkeit:** Jede Stelle braucht den Status `confirmed` oder `rejected` und eine Relevanz.
- **Was den Lauf stoppt:** „Zur Nachprüfung“, eine fehlende Entscheidung oder „abgelehnt mit Relevanz ≥ 1“. Es wird nichts ergänzt.
- **Erlaubt:** „Bestätigt mit Relevanz 0“: Der Datensatz ist richtig, hilft aber bei der Frage nicht (siehe `gold-bewertungsleitfaden.md`).

## Was geschrieben wird

- **`adjudications.jsonl`:** Je Stelle kommt eine Owner-Zeile für Status und Relevanz hinzu. Sie trägt `source` (Review-Commit und Entscheidungs-ID) und `reason` (dein Kommentar). Bestehende Zeilen bleiben unverändert.
- **Revision einer früheren Entscheidung:** Wurde auf der Prüfseite ausdrücklich bestätigt, dass sich eine frühere Owner-Entscheidung ändert, steht die neue Zeile mit `replaces` (alter Wert, Datum, Quelle). `validate` lässt eine zweite Owner-Entscheidung zum selben Feld nur so zu; die spätere gilt.
- **`candidates.jsonl`:** Abgelehnte Stellen bekommen `status: rejected`. Sonst ändert sich nichts.
- **`gold.jsonl`:** eine Kopie jeder bestätigten Stelle mit `status: confirmed`.
- **`MANIFEST.sha256`:** wird neu geschrieben.
- **Prüfung:** `validate` läuft zuerst auf einer Kopie. Nur ein gültiges Ergebnis ersetzt die Dateien.
- **Unverändert:** Zitate, Seiten, Sprecher, Stichtage, Fragen und Dokumente.

## Rückweg und Tests

- **Rückweg:** `finalize_gold.py --before DIR` stellt den geprüften Stand vor der Finalisierung byte-genau wieder her. Das Manifest ist dann dasselbe, das die Entscheidungen nennen.
- **Tests:** Die Tests der Prüfseite und der Finalisierung sowie der Browser-Test laufen auf diesem Stand.

## Noch offen

`eval/gold/v1/README.md` und `schema.json` beschreiben die Finalisierung und die Felder `source`/`replaces` noch nicht. Sie werden erst nachgezogen, wenn ein PDF-Prüflauf auf dem finalen Stand auf `eval/gold-standard` vorliegt. Jede Änderung an diesen Dateien ändert das Gold-Manifest; ein früherer Prüfbericht passt dann nicht mehr.

# Gold-Standard finalisieren

> **Eingefroren seit 17.11.2026** ([docs/eingefroren.md](eingefroren.md)). Diese Anleitung beschreibt
> den früheren Ablauf. Nicht mehr verfügbar: der Codespaces-Branch, die Workflows
> `gold-review.yml` und `gold-eval.yml` (neue PDF-Prüfläufe) und der Sicherungsbranch
> `gold-review/owner`, der als `archive/gold-review/owner` erhalten bleibt (Stand auch im Tag
> `gold-v1-decisions-2026-10-31`). Lokal startet die Prüfseite weiterhin mit
> `uv run --with streamlit==1.50.0 python -m open_intelligence.review --gold eval/gold/v1`.
> „In GitHub sichern“ nicht verwenden: Es würde einen neuen Branch `gold-review/owner` anlegen.

Mit `scripts/finalize_gold.py` werden die Entscheidungen der Ownerin von der Prüfseite (`eval/gold-review/decisions.jsonl` auf `gold-review/owner`) in `eval/gold/v1` übernommen. Der Ablauf ist reproduzierbar und schreibt entweder alles oder nichts.

```
python scripts/finalize_gold.py --gold eval/gold/v1 --decisions decisions.jsonl --source "gold-review/owner@<commit>" \
    --reviewed-commit <commit der geprüften Gold-Dateien>        # Plan, nichts wird geschrieben
python scripts/finalize_gold.py ... --preview DIR    # fertige Dateien nur in DIR, für den Diff
python scripts/finalize_gold.py ... --write          # schreiben, nur wenn das Ergebnis gültig ist
python scripts/finalize_gold.py --gold eval/gold/v1 --before DIR   # Rückweg zum geprüften Stand
```

`--preview` und `--before` schreiben nur in ein neues oder leeres Verzeichnis außerhalb von `eval/gold/v1`. Ein symbolischer Link, ein Verzeichnis mit Inhalt oder ein Pfad, der das Gold-Verzeichnis enthält oder darin liegt, wird abgelehnt (Exit-Code 2). Es wird nichts gelöscht.

## Prüfungen vor dem Schreiben

- **Entscheidungsdatei:** Sie wird vollständig geprüft: Format, eindeutige IDs, lückenloser Verlauf, bekannte Stellen (dieselbe Prüfung wie auf der Prüfseite). Jede Zeile muss von der Ownerin stammen.
- **Bereits finalisiert:** Liegt `finalization.json` schon vor, wird nichts geschrieben. Dieselben Entscheidungen können nicht ein zweites Mal angewendet werden.
- **Letzte Entscheidung:** Je Stelle und Feld gilt die letzte Entscheidung. Frühere bleiben in der Entscheidungsdatei.
- **Grundlage:** Nur die geltenden Entscheidungen müssen zum aktuellen Inhalt ihrer Stelle passen. Es gilt dieselbe Regel wie auf der Prüfseite (`decision_state`). Hat sich die Grundlage einer geltenden Entscheidung geändert („Erneut prüfen“), stoppt der Lauf. Ältere Zeilen im Verlauf, die durch eine erneute Prüfung ersetzt sind, blockieren nicht.
- **Vollständigkeit:** Jede Stelle braucht den Status `confirmed` oder `rejected` und eine Relevanz.
- **Was den Lauf stoppt:** „Zur Nachprüfung“, eine fehlende Entscheidung oder „abgelehnt mit Relevanz ≥ 1“. Es wird nichts ergänzt.
- **Erlaubt:** „Bestätigt mit Relevanz 0“: Der Datensatz ist richtig, hilft aber bei der Frage nicht (siehe `gold-bewertungsleitfaden.md`).

## Was geschrieben wird

- **`adjudications.jsonl`:** Je Stelle kommt eine Owner-Zeile für Status und Relevanz hinzu. Sie trägt `source` (Review-Commit und Entscheidungs-ID) und `reason` (dein Kommentar). Bestehende Zeilen bleiben unverändert.
- **Revision einer früheren Entscheidung:** Wurde auf der Prüfseite ausdrücklich bestätigt, dass sich eine frühere Owner-Entscheidung ändert, steht die neue Zeile mit `replaces`. Das ist die genaue Identität der ersetzten Zeile: `value`, `at` und `source`. `validate` lässt eine zweite Owner-Entscheidung zum selben Feld nur zu, wenn `replaces` genau der vorigen Owner-Zeile entspricht und der Wert sich ändert. Nur Owner-Zeilen dürfen `replaces` tragen. Die spätere Entscheidung gilt.
- **`finalization.json`:** der Nachweis der Finalisierung. Er enthält:
  - die Entscheidungsdatei (Quelle, SHA-256, Zeilenzahl);
  - den geprüften Stand (Commit, Manifest, Inputs und SHA-256 jeder Datendatei vor der Finalisierung);
  - jede übernommene Entscheidung (Entscheidungs-ID, Stelle, Feld, Wert, SHA-256 des geprüften Inhalts);
  - die SHA-256 der geschriebenen Dateien.

  Die Prüfseite zeigt diese Entscheidungen als „Übernommen (final)“. Das geschieht nur, solange die Gold-Dateien gültig sind und der Inhalt der Stelle unverändert ist.
- **`candidates.jsonl`:** Abgelehnte Stellen bekommen `status: rejected`. Sonst ändert sich nichts.
- **`gold.jsonl`:** eine Kopie jeder bestätigten Stelle mit `status: confirmed`.
- **`MANIFEST.sha256`:** wird neu geschrieben.
- **Prüfung und Austausch:** Das Ergebnis entsteht zuerst in einem temporären Verzeichnis. Dort laufen `validate` und die Manifest-Prüfung. Nur ein gültiges Ergebnis ersetzt die Dateien in `eval/gold/v1`. Vorher wird jede Datei gesichert. Scheitert der Austausch an einer Stelle, etwa weil der Datenträger voll ist, werden alle Dateien aus der Sicherung wiederhergestellt und neu hinzugekommene entfernt. Es bleibt kein Gemisch aus altem und neuem Stand.
- **Unverändert:** Zitate, Seiten, Sprecher, Stichtage, Fragen und Dokumente.

## Rückweg und Tests

- **Rückweg:** `finalize_gold.py --before DIR` schreibt die Datendateien so, wie sie vor der Finalisierung waren. Dazu entfernt es die geschriebenen Owner-Zeilen, setzt die Kandidaten auf `candidate` zurück und streicht die bestätigten Kopien aus `gold.jsonl`. Danach vergleicht es jede Datendatei mit dem SHA-256, den `finalization.json` für den geprüften Stand nennt. Bei einer Abweichung endet es mit Exit-Code 1.
- **README und Schema:** `README.md` und `schema.json` beschreiben die Finalisierung und die Felder `source` und `replaces`. Sie werden beim Rückweg so kopiert, wie sie jetzt sind. Deshalb unterscheidet sich das Manifest des Rückwegs vom geprüften Manifest; die Datendateien sind byte-gleich.
- **Tests:** Die Tests der Prüfseite und der Finalisierung laufen auf dem Rückweg-Stand. Der Browser-Test (`gold-review.yml`) prüft zwei Dinge:
  - den Startpfad auf genau dem geprüften Stand: Die Datendateien kommen aus `--before`; `README.md`, `schema.json` und `MANIFEST.sha256` kommen aus dem geprüften Commit. Jede Datei und das Manifest werden gegen `finalization.json` geprüft. Die PDF-Prüfergebnisse sucht der Test in den Läufen aller Branches (`--verification-branch '*'`). Die Seite übernimmt einen Lauf nur, wenn er genau zu diesen Gold-Dateien, diesem Korpus und diesen PDFs passt;
  - in einem eigenen Schritt die finalen Gold-Dateien mit den übernommenen Entscheidungen. Die Entscheidungsdatei kommt vom Commit, den `finalization.json` nennt, mit demselben SHA-256.

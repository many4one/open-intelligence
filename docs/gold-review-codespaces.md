# Gold-Standard im Browser prüfen (GitHub Codespaces)

Die Prüfung läuft vollständig in GitHub. Auf deinem Rechner wird nichts geklont, installiert oder eingebettet. Es werden keine Modelle und keine kostenpflichtigen Dienste aufgerufen.

## In drei Schritten

1. Im Repository auf den Branch `feat/gold-review-codespaces` wechseln, dann **Code → Codespaces → Create codespace on feat/gold-review-codespaces**.
2. Warten, bis das Setup durchgelaufen ist (beim ersten Mal einige Minuten). Dann die Seite über die Meldung **„Open in Browser“** oder im Reiter **Ports** über die Zeile **„Gold-Prüfung“ (8501)** öffnen.
3. Stellen bewerten und **„Entscheidung speichern“** klicken. Mit **„In GitHub sichern“** werden die Entscheidungen in den Branch `gold-review/owner` übertragen.

## Was die Seite zeigt und was sie nicht tut

- **Fortschritt:** Gesamt, bestätigt, abgelehnt, offen und zurückgestellt beziehen sich auf deine Entwürfe. Deine bisherigen verbindlichen Feldentscheidungen in `adjudications.jsonl` werden getrennt gezählt. Sie sind keine bestätigten Belege.
- **Pro Stelle:**
  - Frage, Zitat (unverändert), Tabellenangaben, Sprecher, Stichtag, Zahlensemantik und Ablösung;
  - die angegebenen PDF-Seiten mit Link auf das offizielle PDF;
  - die Bewertungen von Claude, ChatGPT und Owner nebeneinander. Es gilt: Owner vor ChatGPT vor Claude.
  - Abweichende Bewertungen, korrigierte Wortlaute (G53, G55) und mehrdeutige Fundstellen (G66) werden als Warnung angezeigt. Eine Fundstelle wird nie still ausgewählt.
- **Prüfquellen nur auf Knopfdruck:**
  - die PDF-Prüfergebnisse des letzten Laufs der Gold-Evaluation;
  - die acht gelabelten DIP-Texte aus dem eingefrorenen Korpus, mit SHA-256-Prüfung.
  Fehlen sie, steht das ausdrücklich auf der Seite.
- **Status und Relevanz:**
  - Der Status („Bestätigen“, „Ablehnen“, „Zur Nachprüfung“) und die Relevanz (0, 1, 2 oder „noch nicht entschieden“) werden getrennt gewählt. Relevanz 0 bedeutet nicht „abgelehnt“.
  - Weicht eine Wahl von deiner bestehenden verbindlichen Entscheidung ab, musst du das ausdrücklich bestätigen.
- **Speichern:** Entscheidungen landen in `eval/gold-review/decisions.jsonl`. Jede Änderung ist eine neue Zeile, nichts wird überschrieben. Jede Zeile trägt Zeit, Kommentar, vorherige Entscheidung und den Hash des Gold-Stands.
- **Unverändert bleibt:** `eval/gold/v1`. Ein Entwurf wird nicht von selbst zu Gold. Die Finalisierung (`adjudications.jsonl`, `gold.jsonl`, Manifest) ist ein eigener, geprüfter Schritt nach deiner Freigabe.

## Sichern

- **„Nur im Codespace gespeichert“** heißt: Die Datei liegt nur im Codespace. Wird der Codespace gelöscht, ist sie weg.
- **„In GitHub gesichert“** erscheint erst, wenn GitHub den neuen Commit auf `gold-review/owner` tatsächlich zeigt.
- **Wie gesichert wird:**
  - Übertragen wird nur die Entscheidungsdatei, ohne Force-Push.
  - Es wird nie auf `main` oder `eval/gold-standard` geschrieben.
  - Der ausgecheckte Branch des Codespace bleibt unverändert.
- **Fehlerfälle:** Bei fehlender Berechtigung, Netzwerkfehlern oder neueren Entscheidungen in GitHub wird nichts übertragen, und die Seite sagt warum. Neuere Stände lassen sich mit „Aus GitHub übernehmen“ holen.
- **Neuer Codespace:** In einem neuen Codespace werden die Entscheidungen automatisch aus GitHub übernommen.

## Beenden und Kosten

Einen Codespace stoppst du unter **github.com/codespaces → … → Stop codespace**. Inaktive Codespaces stoppen sich nach der eingestellten Zeit selbst (Standard 30 Minuten). Laufzeit und Speicher zählen gegen dein Codespaces-Kontingent. Ein gestoppter Codespace behält seine Dateien. Erst beim Löschen gehen nicht gesicherte Entscheidungen verloren.

## Falls die Seite nicht erscheint

Im Terminal des Codespace `bash .devcontainer/start.sh` ausführen und danach im Reiter **Ports** die Zeile 8501 öffnen. Der Port bleibt privat. Seine Sichtbarkeit bitte nicht auf „Public“ stellen.

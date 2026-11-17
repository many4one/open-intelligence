# Gold-Standard im Browser prüfen (GitHub Codespaces)

> **Eingefroren seit 17.11.2026** ([docs/eingefroren.md](eingefroren.md)). Diese Anleitung beschreibt
> den früheren Ablauf. Nicht mehr verfügbar: der Codespaces-Branch, die Workflows
> `gold-review.yml` und `gold-eval.yml` (neue PDF-Prüfläufe) und der Sicherungsbranch
> `gold-review/owner`, der als `archive/gold-review/owner` erhalten bleibt (Stand auch im Tag
> `gold-v1-decisions-2026-10-31`). Lokal startet die Prüfseite weiterhin mit
> `uv run --with streamlit==1.50.0 python -m open_intelligence.review --gold eval/gold/v1`.
> „In GitHub sichern“ nicht verwenden: Es würde einen neuen Branch `gold-review/owner` anlegen.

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
- **Seitenwechsel und Trefferklasse (seit 30.10.):**
  - Im Kontext aus dem DIP-Text sind die Seitenwechsel des offiziellen PDF als gestrichelte Linie eingezeichnet. Text vom Seitenrand, etwa die Fußnote auf Seite 1, ist gepunktet umrandet und als „nachgewiesen“ oder „nicht nachgewiesen“ beschriftet.
  - Das ist nur Anzeige: DIP-Text, Zitat und Belegstellen bleiben unverändert. Mit „Originaltext ohne Markierungen zeigen“ siehst du den Text wie bisher.
  - „PDF: Wortlaut im Textlayer“ sagt nur, dass der Wortlaut im PDF steht. „PDF: Fundstelle“ nennt eine Seite nur bei genau einem Treffer; bei mehreren (G66) steht „MEHRDEUTIG“ und es wird keine Seite gewählt.
  - Die PDF-Prüfung wird nur angezeigt, wenn der Bericht zu genau diesen Gold-Dateien, dem DIP-Korpus und den geladenen PDFs gehört (`check-report`, siehe unten verlinkt). Sonst nennt die Seite den Grund.
  - Die Zeile „PDF-Trefferklasse“ sagt, wie die Stelle im PDF gefunden wurde. Werden dabei Seitenränder weggelassen oder müssten sie weggelassen werden, listet eine Tabelle sie mit Nachweis auf. Regeln: [gold-pdf-verification.md](gold-pdf-verification.md).
- **Status und Relevanz:**
  - Der Status („Bestätigen“, „Ablehnen“, „Zur Nachprüfung“) und die Relevanz (0, 1, 2 oder „noch nicht entschieden“) werden getrennt gewählt. Relevanz 0 bedeutet nicht „abgelehnt“.
  - Weicht eine Wahl von deiner bestehenden verbindlichen Entscheidung ab, musst du das ausdrücklich bestätigen.
- **Erneut prüfen:** Jede Entscheidung hält fest, worauf sie sich bezog: die Stelle, ihre Bewertungen, Fragen und das Dokument.
  - Ändert sich davon etwas, zählt die Stelle als „Erneut prüfen“ und als offen, und die Seite warnt.
  - Die frühere Entscheidung bleibt im Verlauf. Du kannst denselben Wert erneut bestätigen.
  - Entscheidungen zu unveränderten Stellen bleiben gültig. Ältere Einträge ohne diese Angabe gelten, solange die Gold-Dateien unverändert sind.
- **Übernommen (final):** Nach der Finalisierung nennt `eval/gold/v1/finalization.json` jede übernommene Entscheidung mit Entscheidungs-ID, Stelle, Feld, Wert und dem Inhalt, der geprüft wurde (Prüfsumme).
  - Solche Entscheidungen zählen als „Übernommen“, nicht als offen.
  - Ändert sich später Zitat, Sprecher, Stichtag, Frage oder Dokument, wird die Stelle wieder „Erneut prüfen“.
  - Der Beleg gilt nur, wenn die Gold-Dateien zu ihrem Manifest passen.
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

## Sicherheit und Grenzen

- **Zugang und Ursprungsprüfung:**
  - Der Server hört nur auf 127.0.0.1. Erreichbar ist er über den privaten Port des Codespace, also nur mit deiner GitHub-Anmeldung.
  - Streamlits Ursprungs- und XSRF-Prüfung bleiben eingeschaltet; als erlaubte Herkunft ist nur die Adresse deines Codespace eingetragen.
  - Zusätzlich speichert und sichert die Seite nur bei einer konfigurierten Herkunft: 127.0.0.1/localhost, die Adresse deines Codespace oder, nur im Codespaces-Modus, `https://localhost:8501`. Die letzte setzt die Codespaces-Weiterleitung an die Stelle der Browser-Herkunft. Sie gilt nur, wenn `Sec-Fetch-Site` und `X-Forwarded-Host`, falls vorhanden, nicht widersprechen. Jede andere Herkunft bekommt nur eine Ansicht.
  - Schreiben ist erst freigegeben, wenn die Integritätsprüfung der Gold-Dateien bestanden ist. Das Feld „Integritätsprüfung und Verbindung“ zeigt jede Datei mit erwartetem und tatsächlichem SHA-256 sowie die Herkunftsangaben der Verbindung.
- **Prüfquellen sind an den Gold-Stand gebunden:**
  - PDF-Prüfergebnisse werden nur aus einem Lauf übernommen, der auf genau diesen Gold-Dateien gemessen wurde. Gesucht wird in den Läufen auf `eval/gold-standard`; `--verification-branch` wählt einen anderen Branch, `'*'` alle Branches. Die Prüfung jedes Laufs bleibt dieselbe.
  - DIP-Texte werden bei jedem Laden gegen den SHA-256 in `documents.json` geprüft.
  - Passt etwas nicht, zeigt die Seite die Quelle nicht an und nennt den Grund.
- **Übernehmen und Übertragen nur nach Prüfung:** Vor jeder Übernahme aus GitHub und vor jeder Sicherung wird die Entscheidungsdatei vollständig geprüft: Format, bekannte Stellen, Werte, lückenloser Verlauf. „In GitHub gesichert“ heißt nur, dass die Daten gesichert sind. Über die fachliche Gültigkeit sagt es nichts.
- **Nur für dich als Owner:** Der Reviewer-Name ist eine Bezeichnung, keine geprüfte Identität. Für mehrere Prüfer oder externe Fachleute ist diese Seite nicht gedacht; dafür wären Anmeldung, Rollen und Herkunft der Bewertungen eigens zu entwerfen.
- **Wenn die Seite hängen bleibt:** Bleibt sie im echten Codespace bei „Please wait…“ stehen, blockiert vermutlich der Proxy die Ursprungsprüfung. Notlösung: den laufenden Server im Terminal „gold-review“ mit Strg+C beenden, dann `bash .devcontainer/start.sh --relax-origin-checks` ausführen. Das schaltet Streamlits Prüfungen ab; die eigene Schreibsperre der Seite für fremde Herkunft bleibt. Bitte melden, falls das nötig war.

## Beenden und Kosten

Einen Codespace stoppst du unter **github.com/codespaces → … → Stop codespace**. Inaktive Codespaces stoppen sich nach der eingestellten Zeit selbst (Standard 30 Minuten). Laufzeit und Speicher zählen gegen dein Codespaces-Kontingent. Ein gestoppter Codespace behält seine Dateien. Erst beim Löschen gehen nicht gesicherte Entscheidungen verloren.

## Falls die Seite nicht erscheint

Im Terminal des Codespace `bash .devcontainer/start.sh` ausführen und danach im Reiter **Ports** die Zeile 8501 öffnen. Der Port bleibt privat. Seine Sichtbarkeit bitte nicht auf „Public“ stellen.

## Behobene Fehler (30.10.2026)

Im ersten echten Codespace (Branch-Stand `2bccb4c`) ließ sich nichts speichern:

- **Fehler 1: „Fremde Herkunft https://localhost:8501“.** Die Codespaces-Weiterleitung ersetzt den Origin des Browsers (`https://<codespace>-8501.app.github.dev`) durch `https://localhost:8501`. Die Seite kannte diese Herkunft nicht.
   - Behoben: Im Codespaces-Modus ist genau diese Herkunft als die der Weiterleitung konfiguriert, mit den Gegenprüfungen von oben. Eine pauschale Freigabe gibt es nicht.
   - Nachgestellt im Workflow `gold-review.yml`: ein Proxy, der den Origin genauso ersetzt.
- **Fehler 2: „Gold-Dateien ungültig oder nicht passend zu MANIFEST.sha256“.** Diese Meldung war eine Folge von Fehler 1. Die Seite zeigte bei jeder Schreibsperre den Text zu den Gold-Dateien, auch wenn nur die Herkunft gesperrt war.
   - Die Gold-Dateien selbst waren in Ordnung: Ein frischer Klon des Branches besteht Validierung und Manifest-Prüfung, alle 7 Dateien haben die erwarteten Hashes.
   - Behoben: Gold-Integrität und Herkunft werden getrennt gemeldet, die Einzelheiten stehen im Feld „Integritätsprüfung und Verbindung“.
   - Nichts an `eval/gold/v1` wurde geändert oder neu signiert.

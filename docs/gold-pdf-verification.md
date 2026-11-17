# PDF-Prüfung der Gold-Stellen: Seitenkopf und Seitenfuß

> **Eingefroren seit 17.11.2026** ([docs/eingefroren.md](eingefroren.md)). Diese Anleitung beschreibt
> den früheren Ablauf. Nicht mehr verfügbar: der Codespaces-Branch, die Workflows
> `gold-review.yml` und `gold-eval.yml` (neue PDF-Prüfläufe) und der Sicherungsbranch
> `gold-review/owner`, der als `archive/gold-review/owner` erhalten bleibt (Stand auch im Tag
> `gold-v1-decisions-2026-10-31`). Lokal startet die Prüfseite weiterhin mit
> `uv run --with streamlit==1.50.0 python -m open_intelligence.review --gold eval/gold/v1`.
> „In GitHub sichern“ nicht verwenden: Es würde einen neuen Branch `gold-review/owner` anlegen.

Gilt für `scripts/evaluate_gold.py verify-pdfs` (Workflow `gold-eval.yml`). Owner-Entscheidung vom 30.10.2026 als Ergänzung zur Festlegung vom 28.10.2026.

## Was unverändert bleibt

- **Regel vom 28.10.:** Die Leiter L0–L3 und das Feld `status` (`verified`/`unverified`) mit `level` bleiben wie bisher. L3 darf Kopfzeilen und Seitenzahlen oben auf der nächsten Seite weglassen. Fußzeilen und sonstiger Text werden dabei nie entfernt.
- **Bisherige Zahlen:** Die Zeile `spans verified in the PDF: …` und die Berichtszeile „PDF: wording in the text layer“ zählen nur diese Regel.
- **Daten:** Gold-Dateien, DIP-Texte, gespeicherte PDFs, Prüfsummen, Byte-Offsets und Provenienz werden nicht verändert. Weggelassen wird nur beim Suchen, in einer Kopie des Textes.

## Drei getrennte Aussagen

- **Wortlaut im PDF (`status`):** „102/102 verifiziert“ heißt nur: Der Wortlaut steht im Textlayer des offiziellen PDF (Regel vom 28.10.). Über die Fundstelle sagt das nichts.
- **Fundstelle im PDF (`localization`):** Beide Lesarten des PDF zählen, die Lesereihenfolge und das Layout. Ihre Treffer stehen in `views`. Dasselbe Vorkommen in beiden Lesarten zählt einmal.
  - `unique`: Jede Lesart, die das Zitat findet, findet es genau einmal und auf derselben Seite. Nur dann gibt es `pages` und `pdf_wording`. Das belegt eine Seite. Dass beide Lesarten dieselben Zeichen getroffen haben, belegt es nicht.
  - `ambiguous`: Eine Lesart findet es mehrfach (derzeit G66). `pages` ist leer. `ambiguous_pages` nennt die Seiten aller Treffer beider Lesarten. `occurrences` ist die höchste Trefferzahl einer Lesart, also eine Untergrenze.
  - `conflicting`: Die Lesarten finden es auf verschiedenen Seiten. Es wird keine Seite gewählt, `candidate_pages` nennt alle.
- **Zitatintegrität im DIP-Text:** Die Zeile „DIP text rendition“ im Bericht. Sie wird unabhängig vom PDF gemessen.

## Was neu ist: die Trefferklasse `match_class`

Jedes Prüfergebnis bekommt zusätzlich eine Klasse. Sie wird getrennt gezählt (eigene Zeile im Bericht, eigener Block in `verify.txt`):

| Klasse | Bedeutung | `status` |
| --- | --- | --- |
| `EXACT_MATCH` | gefunden auf L0–L2, nichts weggelassen | `verified` |
| `MATCH_WITH_RUNNING_HEADERS` | gefunden auf L3 (Regel 28.10). Die weggelassenen Kopfzeilen sind auch nach der strengen Erkennung unten nachgewiesen | `verified` |
| `MATCH_WITH_PAGE_ARTIFACTS` | nur gefunden, wenn nachgewiesene Seitenkopf- oder Seitenfußzeilen weggelassen werden | bleibt `unverified` |
| `NEEDS_MANUAL_REVIEW` | mehrdeutig, oder nur auffindbar, wenn nicht nachgewiesener Text am Seitenrand wegfiele, oder L3 hat Text weggelassen, der nicht als Kopfzeile nachgewiesen ist | unverändert |
| `NOT_FOUND` | nicht gefunden | `unverified` |

## Wann eine Zeile als Seitenkopf oder Seitenfuß gilt

Grundlage sind die Positionen im PDF (`pdftotext -bbox-layout`) und, bei getaggten PDFs, der Strukturbaum (`pdfinfo -struct-text`). Eine Zeile gilt nur dann als nachgewiesen, wenn alles zutrifft:

1. **Am Seitenrand:** Sie steht im oberen oder unteren Randband der Seite, also in den äußeren 15 % der Seitenhöhe und durch einen Abstand oder kleinere Schrift vom Fließtext getrennt (höchstens 4 Zeilen).
2. **Wiederkehrend oder Seitenzahl:** Jeder Teil der Zeile steht mit demselben Wortlaut (Ziffern ausgenommen) auf mindestens einer weiteren Seite an derselben Stelle (±2 pt), oder er ist die Nummer der eigenen Seite. Eine bloße Zahl zählt nur als eigene Seitenzahl.
3. **Kein Inhalt laut PDF:** Bei getaggten PDFs gehört sie nicht zum Strukturbaum.
4. **Eindeutig gefunden:** Sie ist im Lesetext ihrer Seite genau einmal zu finden.

Alles andere am Seitenrand wird aufgeführt, aber nie weggelassen. Das gilt auch für einmalige Fußnoten wie „Die Antwort wurde namens der Bundesregierung … übermittelt.“ auf Seite 1. Owner-Entscheidung 30.10.: Tagging allein genügt nicht. Solche Fußnoten dürfen als mögliche Seitenartefakte gekennzeichnet werden, bleiben aber Teil der Prüfung. Jeder weggelassene Bereich steht im Prüfergebnis: `page_artifacts_skipped` mit Seite, Rand, Wortlaut, Zeichenbereich im Lesetext und Nachweis. Was weggelassen werden müsste, ohne nachgewiesen zu sein, steht in `page_artifacts_would_skip`.

## Herkunft eines Prüfberichts

`evaluate_gold.py check-report` prüft, ob die Dateien eines Laufs zusammengehören: `verification.jsonl`, `pdfs.json` und `run-1/results.json`. Die Gold-Evaluation führt diese Prüfung am Ende jedes Laufs aus, die Gold-Prüfseite vor jeder Anzeige. Geprüft wird:

- **Gold-Stand:** Das Gold-Manifest der Messung entspricht den aktuellen Gold-Dateien.
- **DIP-Korpus:** Alle gelabelten DIP-Texte hatten den SHA-256 aus `documents.json`.
- **PDFs:** Alle offiziellen PDFs wurden mit dem MD5 geladen, den DIP meldet.
- **Stellen:** Jede Stelle steht genau einmal im Bericht, für ihr eigenes Dokument und mit dem SHA-256 des PDF, das in `pdfs.json` für dieses Dokument steht.
- **Eingabe:** `input_sha256` jeder Stelle muss zum heutigen Zitat, zur Tabellenüberschrift und zu den Wortlaut-Korrekturen passen. Nach einer Zitatänderung gilt die alte Prüfung also nicht mehr.
- **Werte:** Fehlende Prüfsummen gelten als Abweichung. MD5 der Datei und MD5 von DIP müssen beide vorhanden und gleich sein. `pdfs.json` nennt das Gold-Manifest der PDF-Prüfung.

Schlägt eine Prüfung fehl, zeigt die Prüfseite keine PDF-Prüfung an. Berichte von vor dem 30.10. tragen noch keinen PDF-SHA-256 je Stelle und werden deshalb abgelehnt.

**Grenze:** `documents.json` legt keine PDF-Prüfsumme fest. Die PDFs sind deshalb über den von DIP gemeldeten MD5 und über ihren SHA-256 im selben Bericht gebunden.

## Für die Gold-Prüfseite

`pdfs.json` enthält pro Dokument unter `page_layout` die Randzeilen mit ihrem Nachweis und die Seitenwechsel (`breaks`). Die Prüfseite kennzeichnet damit Seitenwechsel im DIP-Text. Das ist nur Anzeige: Der DIP-Text bleibt unverändert, die Kennzeichnung prüft nichts.

## Grenzen

- **Nur im Lesetext:** Die strenge Erkennung arbeitet auf dem Lesetext. Für Treffer, die erst im zweiten Lesen mit `-layout` gefunden werden, ist sie nicht verfügbar. Ein L3-Treffer dort bekommt `NEEDS_MANUAL_REVIEW`.
- **Kurze Dokumente:** In Dokumenten mit zwei Seiten kehrt eine Kopfzeile nicht wieder. Sie gilt dann nur über ihre Seitenzahl als nachgewiesen, und nur, wenn die ganze Zeile aus der Seitenzahl besteht.

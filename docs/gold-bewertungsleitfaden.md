# Bewertungsleitfaden Gold-Standard

> **Eingefroren seit 17.11.2026** ([eingefroren.md](eingefroren.md)). Der Goldstandard v1 ist abgeschlossen; dieser
> Leitfaden beschreibt die damalige Bewertung und ist keine aktuelle Arbeitsanweisung.

Owner-Entscheidung vom 31.10.2026. Der Gold-Standard ist ein Messinstrument. Er prüft, ob das System die richtigen Belegstellen findet und richtig zuordnet. Ob eine Aussage wahr ist, prüft er nicht. Auch eine Zahl der Bundesregierung ist „eine Aussage der Bundesregierung“.

## Status: Ist der Datensatz richtig?

- **Bestätigen:** Das Zitat steht so in der Drucksache. Dokument, Sprecher, Stichtag und Tabellenzelle stimmen.
- **Ablehnen:** Etwas davon ist falsch und nicht korrigierbar, etwa wenn das Zitat so nicht existiert oder Zahl und Zelle falsch zugeordnet sind.
- **Nicht ablehnen,** nur weil die Stelle eine Behauptung einer Partei oder der Fragesteller ist. Das regelt der Sprecher.
- **Zur Nachprüfung:** Der Sprecher oder ein anderes Feld ist falsch gekennzeichnet. Bitte mit Kommentar; die Korrektur ist ein eigener Schritt.

## Sprecher: Wer sagt das?

| Sprecher | Bedeutung | Kennung |
| --- | --- | --- |
| `government` | Antwort der Bundesregierung | `F-…` |
| `questioners` | Vorbemerkung oder Frage der Fragesteller | `C-…` |
| `motion` | Antrag einer Fraktion | `C-…` |
| `quoted_third_party` | von der Regierung zitierte Dritte, etwa Presse | |

## Relevanz: Hilft die Stelle bei dieser Frage?

- **2:** beantwortet die Frage direkt, als Aussage derjenigen, die sie beantworten können. Bei Faktfragen sind das Regierung und Behörden.
- **1:** nützlich mit Kontext oder teilweise; oder eine gekennzeichnete Behauptung oder Position, die zur Frage gehört.
- **0:** trägt zur Frage nichts bei.

## Behauptungen von Antragstellern und Fragestellern

Entscheidung: Sie erscheinen in Berichten **nur gekennzeichnet**, nie als Fakt, also etwa „Laut Antrag der Fraktion X …“, und nur, wenn sie zur Frage beitragen.

- **Höchstens Relevanz 1,** nie 2.
- **Fragen nach Darstellungen oder Positionen** (de-3: „Was sagen die Bundestagsdokumente …“): in der Regel 1.
- **Faktfragen** (de-1, de-4): 1 nur, wenn die Behauptung als Kontext hilft, sonst 0.
- **Pflichtfakt:** Eine Behauptung (`C-…`) kann Pflichtfakt einer Positionsfrage sein. Dann muss der Bericht sie nennen, und zwar als Behauptung.
- **Was die Messung prüft:** ob der Bericht diese Kennzeichnung einhält, also ob Sprecher und Fakt-oder-Behauptung richtig zugeordnet sind.

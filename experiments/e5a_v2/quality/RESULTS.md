# E5a-V2: technischer Abbruch bei doppelter Kandidaten-ID

**STOP / No-Go für die unveränderte V2-Ausführung. Die Retrievalhypothese bleibt ungeprüft.**

[Draft-PR #76](https://github.com/many4one/open-intelligence/pull/76), gestapelt auf PR #75. [Einziger Lauf 41380039169](https://github.com/many4one/open-intelligence/actions/runs/41380039169). Methode vor Inferenz registriert in `f07af2e178758831c63f1886d2ef8d703cab3a61`; Startsperre `742be16`; rohe Ergebnisse dauerhaft gesichert in `52ff7e9`.

## Baseline vs. E5a-V2

| Frage | Eingefrorene Kandidaten | Vollständig akzeptierte V2-Bewertungen | R2-Recall@20 Baseline / V2 | Pflichtfakten@20 Baseline / V2 | Relevanz ≥1 @20 Baseline / V2 |
| --- | --- | --- | --- | --- | --- |
| de-1 | 87 | 85, letzter Zweierbatch abgewiesen | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen |
| de-3 | 160 | 0 | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen |
| de-4 | 113 | 0 | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen | nicht neu ausgewertet / nicht gemessen |

Alle 360 Kandidatentexte, Original-SHA-256, Chunk-IDs und RRF-Ränge wurden vor der ersten Inferenz erneut gegen die ursprünglichen Hashes geprüft. `frozen-e1-rrf.json` ist byteidentisch zur ursprünglichen vollständigen E1-B-Union ohne globale 50er-Grenze. Die Ausgangsmetrik aus PR #69 wurde nicht erneut berechnet: Die Goldstufe wurde wegen des technischen Abbruchs nie betreten.

**Keine neuen/verlorenen Goldfundstellen bestimmbar.** Keine finale V2-Rangliste, kein Ranking-Freeze, keine provisorischen Top-20 und kein geladener Goldstandard in dieser Auswertung. Vollständige Qualitätsvergleiche: **0/1**, Evaluationsstarts: **0**. Erfolgsbedingungen bleiben ungeprüft.

## Exakte Fehlerursache

17 reguläre de-1-Batches mit je fünf Kandidaten lieferten vollständige Antworten: **85 akzeptierte Bewertungen**. HTTP-Versuch 18 (`regular/de-1/17`) enthielt die letzten **zwei** Kandidaten. Das Modell antwortete mit **vier** Ratingzeilen:

- `5042c72a7e961737cf74476cd9f5a292cff7e5b7`: einmal, Relevanz 2.
- `ad85e401bbe724ef2c19b79ff1973d3189eb27ea`: **dreimal**, Relevanz 3, 3 und 2; jeweils ein anderer Textbeleg.

Beide angeforderten IDs sind vorhanden; fehlende IDs: **0**, unbekannte IDs: **0**. Das ist eine Mehrfachbewertung desselben Chunks und verletzt den registrierten Einmaligkeitsvertrag. Die vorab erlaubte Nachforderung gilt ausschließlich fehlenden IDs. Sie ist hier nicht anwendbar. Keine Auswahl, Mittelung, Zusammenführung oder stillschweigende Übernahme einer der mehrfachen Bewertungen; keine ergänzten Nullscores und kein bezahlter Reparaturaufruf.

HTTP 200, `finish_reason=stop`, 212 von maximal 4096 Outputtokens; kein Tokenlimit-Abbruch, kein Budget- oder Modellzugangsproblem. Der Adapter gab die Modellantwort korrekt weiter; die Vertragsprüfung stoppte wie registriert. Vollständiger Request und Antwort: `http/18.json`. Einzelprüfung aller 18 Antworten, Inputhashes, Zitatdiagnose und Grund des Nicht-Reparierens: `technical-diagnosis.json`.

## Zitatfehler separat von der Batchgültigkeit

Unter den **85 akzeptierten Bewertungen** sind 51 rohe Stufe-2/3-Bewertungen. Davon haben **6** kein exaktes Chunkzitat: **11.76%** der hohen Bewertungen bzw. **7.06%** aller akzeptierten Bewertungen. Diese 6 Bewertungen besitzen weiterhin ihren Rohscore und die fehlgeschlagene Nachweisprüfung, aber nur **effektive Relevanz 1**. Keine davon wurde als bestätigter antworttragender Beleg ausgegeben. Verteilung der effektiven Stufen: `{"0": 16, "1": 24, "2": 17, "3": 28}`.

Die vier Ratingzeilen des abgewiesenen Zweierbatches werden nur technisch diagnostiziert: 1 ungültige Zitate in vier hohen Rohbewertungen. Diese vier Zeilen sind **keine gültigen V2-Scores** und werden nicht mit den 85 akzeptierten Bewertungen vermischt. de-3/de-4 haben keine Modellbewertungen und keine messbare Zitatfehlerquote.

Exaktes Zitat bestätigt nur Textvorkommen. Semantische Stützung der Modellbewertung und Wahrheit der Quellaussage sind dadurch nicht unabhängig validiert.

## Tatsächliche Kosten, Tokens und Zeit

| Umfang | Inputtokens | darin Cache | Outputtokens | Summe Tokens | Modellkosten USD | Inferenz-HTTP-Versuche |
| --- | --- | --- | --- | --- | --- | --- |
| Historisches E5a einschließlich Probe | 8754 | 0 | 1833 | 10587 | 0,01481400 | 2 |
| E5a-V2 | 42929 | 0 | 4850 | 47779 | **0,05402175** | **18/90** |
| Gesamt | 51683 | 0 | 6683 | 58366 | **0,06883575** | 20 |

Keine ungeklärten Reserven; gemeinsames Restbudget **1,93116425 USD**. Keine Retries, Parameter-Fallbacks, neuen Modellproben oder Nachforderungen. Vor jedem tatsächlichen POST wurde die volle konservative Input-/Output-Reserve gespeichert. Kosten unabhängig aus sämtlichen tatsächlichen Usage-Daten zum unmittelbar vor dem Lauf geprüften Tarif 0,75 Input / 0,075 Cache / 4,50 Output USD pro Million Tokens nachgerechnet; keine Providerrechnung.

- Summe der Modell-HTTP-Latenzen: **32,753061 Sekunden**.
- Zeitspanne vom ersten Requeststart bis zum Ende der letzten Antwort: **32.845805 Sekunden**.
- Zeitspanne des vollständigen Actions-Joblogs einschließlich Vorbereitung, Tests, Restore, Cleanup und Ergebnissicherung: **47.940909 Sekunden**.
- Abbruch: 02.11.2026, **03:53:37 Uhr Europe/Berlin** (`2026-11-02T02:53:37.291821Z`).

## Entscheidung und E5b

**No-Go für die unveränderte V2-Ausführung:** Kleinere Batches ermöglichten 85 vollständige Bewertungen, beseitigten aber den Ausgabevertragsfehler nicht. Kein Nachweis einer besseren oder schlechteren Retrievalqualität; die zentrale Relevanzhypothese wurde wegen des technischen Fehlers nicht ausgewertet. Ein Start von E5b mit semantischer Query-Reformulierung ist aus diesem Ergebnis **nicht gerechtfertigt**. Zunächst müsste ein separat autorisierter Versuch den Einmaligkeitsvertrag zuverlässig erfüllen. In diesem Auftrag keine neue Methode, kein Neustart und kein weiterer Modellaufruf.

## Dauerhafte Sicherung und Validierung

- 19 V2-Tests lokal und in Actions bestanden, einschließlich vollständigem synthetischen 360-Kandidaten-/73-Batch-Lauf; 26 bestehende E5a-Tests bestanden. Projektsuite: **688 passed, 16 skipped**. Modell/HTTP in Tests gemockt.
- Alle 17 erfolgreichen Batches, alle 18 geheimnisfreien HTTP-Requests/-Antworten, Modellparameter, Request-IDs, Zeitpunkte, Tokenjournal, technische Logs, vollständiges Actions-Joblog, eingefrorene Baseline, Terminalstatus und SHA-256-Manifest sind in diesem Draft-PR gespeichert.
- Alle 53 ursprünglichen Resultathashes verifiziert; die 85 gespeicherten Bewertungen anschließend ausschließlich offline aus den hashgeprüften Antworten erneut validiert. Dabei keine Modellaufrufe, keine neuen Ranglisten und keine Goldlabels.
- Methode seit dem bezahlten Lauf unverändert. Startsperre und Terminalstatus bleiben erhalten. Sämtliche ursprünglichen E5a-Artefakte unverändert; die früheren 18 Teilbewertungen wurden nie als V2-Scores übernommen.
- Temporäre SQLite-/ZIP-/Chunk-Eingaben in Actions gelöscht. Codex hat keine großen Eingabeartefakte oder den SQLite-Index heruntergeladen; nur Quellcode und die kleinen PR-Ergebnisdateien.

Drei bekannte Entwicklungsfragen sind kein unabhängiger allgemeiner Qualitätsnachweis. PR bleibt Draft. Kein Merge, keine Produktivintegration, keine neuen Rankingvarianten, keine E5b-Ausführung und keine OpenAleph-Analyse.

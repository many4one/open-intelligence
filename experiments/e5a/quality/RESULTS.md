# E5a: technischer Abbruch, keine Qualitätsauswertung

**No-Go für die unveränderte Ausführung dieses Verfahrens.** Der Modellblocker
ist behoben, der erste reguläre Bewertungsbatch verletzt jedoch den
vorregistrierten Vollständigkeitsvertrag. Deshalb ist ein Qualitäts-Go/No-Go
gegenüber E1-B-RRF **nicht beurteilbar**. Es wurde keine unvollständige Rangliste
ausgewertet und kein Goldstandard geladen.

## Modellzulassung und unveränderte Methode

Die neue Nutzerfreigabe wurde vor jeder Inferenz separat in
[d0a13c68](https://github.com/many4one/open-intelligence/commit/d0a13c68362480c3c1cf374276ed42b9583b3139)
gesichert. Der einzige synthetische Inferenztest war erfolgreich, obwohl der
frühere kostenlose GET-Metadatenzugriff HTTP 404 geliefert hatte. Angefordert
und als Antwortmodell gemeldet wurde `gpt-5.4-mini-2026-03-17`. Es gab keinen
Alias-Fallback oder Wechsel zum größeren Modell.

Snapshot-Auswahl, Probejournal und Preise wurden anschließend vor der ersten
regulären Bewertung im separaten Commit
[2a2c2c29](https://github.com/many4one/open-intelligence/commit/2a2c2c29f6dc06f4ee8f0ec3eee55dc3dee3a8d8)
festgeschrieben. Prompt, Skala 0–3, exakte Nachweisregel, vollständige E1-B-Union,
Batchgröße bis 20 und E1-RRF-Tie-Breaks bleiben bytegleich bzw. unverändert zur
[Methodenregistrierung](https://github.com/many4one/open-intelligence/commit/186a9853a948e36a4de3da4c9f2bff910d01e9f9).
Keine Optimierung oder Reparaturvariante nach Sichtung einer Modellantwort.

## Tatsächlicher Abbruchgrund

Der erste Batch für de-1 enthielt 20 Kandidaten. Die API antwortete mit HTTP 200,
gültigem JSON und `finish_reason=stop`, lieferte aber nur **18 unterschiedliche
Bewertungen**. Es gab keinen Tokenlimit-Abbruch: 1822 von maximal 4096
Ausgabetokens. Zwei IDs fehlen:

- `aebbd24ae1a56b81805521f4edeb10c75950468a`
- `65ca4e00233fd78be3a34b8419bd4b85257d8342`

Die Registrierung verlangt bei fehlenden IDs ausdrücklich `FAIL/incomplete`
und verbietet Qualitätsaussagen aus einer Teilrangliste. Fehlende Bewertungen
wurden weder mit 0 aufgefüllt noch kostenpflichtig nachgefragt. Weitere Batches
wurden nicht gestartet. Es gibt keine vollständigen 360 Bewertungen, keinen
Ranking-Freeze und keinen Goldvergleich.

Von den 18 gelieferten Bewertungen waren 14 auf Stufe 2/3. Zehn hatten ein
exakt im jeweiligen Chunk vorhandenes Zitat, vier hatten keinen gültigen exakten
Nachweis. Diese vier bleiben unbestätigt und erhalten in der isolierten
Validierungsdiagnose gemäß Registrierung effektive Stufe 1. Das akzeptiert den
unvollständigen Batch nicht. Zitatvorkommen ist weder ein Relevanz- noch ein
Wahrheitsnachweis. Vollständige Antwort, fehlende IDs und alle Einzelprüfungen:
[http/02.json](http/02.json), [partial-batch-diagnosis.json](partial-batch-diagnosis.json).

| Frage | Unveränderte E1-B-Kandidaten | Angefordert / geliefert | Neue R2-Recall-, Pflichtfakten- und Relevanz-≥1-Metriken @20 | Neue/verlorene Goldbelege |
| --- | --- | --- | --- | --- |
| de-1 | 87 | 20 / 18; Batch verworfen | nicht gemessen | nicht ausgewertet |
| de-3 | 160 | 0 / 0 | nicht gemessen | nicht ausgewertet |
| de-4 | 113 | 0 / 0 | nicht gemessen | nicht ausgewertet |

Die Eingaben wurden vor der Inferenz erneut vollständig gegen den früheren
Preflight geprüft: alle 87/160/113 Chunks, deren Texte und RRF-Ränge sind
identisch. [input-admission.json](input-admission.json) und
[frozen-e1-rrf.json](frozen-e1-rrf.json) sichern diesen Nachweis. Keine neue Suche,
Query, Embeddings, Dokumentkandidaten, Goldänderung oder zusätzliche Originale.
Der verankerte SQLite-Index wurde ausschließlich in Actions wiederhergestellt,
read-only geprüft und anschließend gelöscht; kein Indexdownload durch Codex.

## Tatsächliche API-Kosten und Budgetkontrolle

| Aufruf | Eingabetokens | Ausgabetokens | Cachetokens | Kosten USD |
| --- | --- | --- | --- | --- |
| Synthetischer Snapshot-Test | 29 | 11 | 0 | 0,00007125 |
| Erster regulärer de-1-Batch | 8725 | 1822 | 0 | 0,01474275 |
| Gesamt | 8754 | 1833 | 0 | **0,01481400** |

Kosten aus tatsächlichen API-Usage-Zählern zum vorab geprüften Standardtarif:
0,75 USD/Mio. Eingabetokens, 0,075 USD/Mio. Cachetokens, 4,50 USD/Mio.
Ausgabetokens. Die explizite Repository-Konfiguration stimmt mit der
[offiziellen Modell-/Preisdokumentation](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
überein. Das ist eine tarifbasierte Berechnung, keine Providerrechnung.

Es gab **2 von maximal 24 tatsächlichen Inferenz-HTTP-Versuchen**, keine
Transportwiederholung und keinen Parameter-Fallback im realen Lauf. Vor dem
Probeversuch wurden maximal 0,00668475 USD reserviert, vor dem regulären
Versuch 0,0509595 USD. Die konservativen Eingabeobergrenzen betrugen 8529 und
43370 Tokens, zusätzlich zu den Ausgabekappen von 64 und 4096. Erst gültige
Usage-Zähler lösten die überschüssige Reserve. Ungeklärte Fehler hätten ihre
volle Reserve behalten. Restbudget: **1,98518600 USD**, ungeklärte Reserven: 0.
Der Probeversuch zählt ausdrücklich zum gemeinsamen Budget.

Die Kontrolle liegt direkt um den bestehenden Adapter-HTTP-Pfad, vor jedem
tatsächlichen POST, einschließlich seiner automatischen Retries und
Parameter-Fallbacks. Request und volle Reservierung werden vor dem Netzwerkzugriff
atomar gespeichert. Wiederaufnahme kann hashgeprüfte erfolgreiche Antworten
ohne neue Inferenz verwenden; unterbrochene unklare Versuche werden nicht blind
wiederholt. Der Terminalstatus sperrt einen weiteren regulären Lauf.

26 technische Tests bestanden lokal und in Actions. Sie prüfen den echten
Adapter und `_post` mit gemocktem urllib-Transport: Endpoint, HTTP-Statusfälle,
Timeouts, Retries, Parameter-Fallbacks, fehlende Tokens, Budget-/Versuchsgrenzen,
Secret-Redaktion, exakte Zitate und Wiederverwendung gespeicherter Bewertungen.
Die reale Ausführung bestätigt das Stoppen auf unvollständigem Modelloutput.

## Provenienz und Entscheidung

- [Probe-Run 41350010250](https://github.com/many4one/open-intelligence/actions/runs/41350010250): ein synthetischer POST, erfolgreich.
- [Bewertungs-Run 41350546837](https://github.com/many4one/open-intelligence/actions/runs/41350546837): genau ein regulärer POST, danach Abbruch; Goldschritte übersprungen.
- Ausgeführter Code: `8ce8c551239b4666375b8c47bd9ffc9b07b53a25`.
- [budget.json](budget.json), [http/01.json](http/01.json), [http/02.json](http/02.json): vollständige geheimnisfreie Requests/Antworten, Parameter, Zeitpunkte, Usage, Antwortmodell und verfügbare Systemmetadaten. System-Fingerprint, soweit vom Provider verfügbar, ist in den Antworten enthalten.
- [provenance.json](provenance.json), [terminal-status.json](terminal-status.json) und [SHA256SUMS](SHA256SUMS): Herkunft, Fehlerzustand und dauerhafte Ergebnisintegrität.

**Kein Qualitäts-Go für dieses Verfahren und keine E5b-Freigabe.** Der technische
Vollständigkeitsvertrag scheitert bereits im ersten Batch. Das ist kein
Nachweis schlechterer Retrievalqualität; die registrierten Qualitätskriterien
bleiben ungeprüft. Vollständige Gold-Evaluationsläufe: **0/1**. Die drei Fragen
bleiben bekannte Entwicklungsdaten, kein unabhängiger Qualitätsnachweis.

Gespeicherte Antworten und ihre Prüfungen können ohne Modellkontakt
reproduziert werden. Eine neue Modellinferenz ist auch bei Temperatur 0 nicht
als byteidentisch nachgewiesen; hier wurde tatsächlich der feste Snapshot
verwendet, kein veränderlicher Alias. Keine bezahlten Antworten wiederholt,
kein Prompt-/Rankingwechsel, kein E5b, keine Produktivintegration und kein Merge.
PR #75 bleibt Draft.

# E6 Volltextvergleich

**Entscheidung: C und D sind keine Kandidaten für weitere Untersuchung nach dem registrierten E6-Kriterium.**

A = SQLite words-any; B = #73-BM25 standard; C = BM25 german; D = german Dokumentindex + lokale Passagen, zyklische Ausgabe. Alle geben 50 Passagen aus.

A/B reproduzieren #73: Top-50 und Zielmetriken identisch.

| Frage | Methode | R2@20 | R≥1@20 | R2@50 | R≥1@50 | Pflichtfakten@20 |
| --- | --- | --- | --- | --- | --- | --- |
| de-1 | A | 1/26 | 3/35 | 12/26 | 15/35 | 0/4 |
| de-1 | B | 4/26 | 6/35 | 5/26 | 8/35 | 0/4 |
| de-1 | C | 1/26 | 3/35 | 5/26 | 7/35 | 0/4 |
| de-1 | D | 1/26 | 2/35 | 1/26 | 2/35 | 0/4 |
| de-3 | A | 0/12 | 1/17 | 0/12 | 1/17 | 1/5 |
| de-3 | B | 1/12 | 2/17 | 1/12 | 3/17 | 2/5 |
| de-3 | C | 0/12 | 1/17 | 0/12 | 4/17 | 1/5 |
| de-3 | D | 0/12 | 1/17 | 0/12 | 1/17 | 1/5 |
| de-4 | A | 3/7 | 4/15 | 4/7 | 11/15 | 2/3 |
| de-4 | B | 4/7 | 6/15 | 4/7 | 6/15 | 3/3 |
| de-4 | C | 2/7 | 4/15 | 5/7 | 8/15 | 2/3 |
| de-4 | D | 0/7 | 2/15 | 2/7 | 6/15 | 0/3 |

Kandidat für weitere Untersuchung nach registriertem Kriterium: {"C": false, "D": false}

Dokumentmetriken und jede Goldstelle: comparison.json. Vollständige Ranglisten: rankings.json.

Nur drei bekannte Entwicklungsfragen; keine Produktionsfreigabe.

## 1. Was der bisherigen Volltextanalyse fehlt

#73 und E6-B verwenden für text und heading_path den Standardanalyzer: Tokenisierung und Kleinschreibung, keine deutschen Stopwörter, keine deutsche Normalisierung und kein Stemming. Das ist technisch eingeschränkt, aber der Test zeigt nicht, dass deutsche Analyse allein die relevanten Lücken schließt.

SQLite FTS5 nutzt unicode61/remove_diacritics=2, Query-Stopwörter für words-any und BM25-Feldgewichte 1.0/0.5. OpenSearch nutzt multi_match best_fields, gleiche Feldgewichte und OR. Diese Methoden sind deshalb keine identischen Token-/Scoringpipelines.

Live-_analyze bestätigt für C/D den eingebauten german-Analyzer in OpenSearch 3.9.0 ohne Zusatzplugin: Häuser/Haus → haus, größere/Größen → gross, Straße/Straßen → strass; die/und werden entfernt. Beide Textfelder liefern dieselben Tokens. Mapping, Defaults, Analyzerproben und jede echte DSL stehen in effective-config.json und e6-opensearch.json.

## 2. Hilft deutsche Sprachverarbeitung?

Für das Erfolgskriterium nein. C verliert bei de-3 G32 (B-Passagenrang 18 → C 67), R2@20 sinkt 1/12 → 0/12 und Pflichtfakten 2/5 → 1/5. Bei de-1 sinkt R2@20 4/26 → 1/26; bei de-4 4/7 → 2/7 und Pflichtfakten 3/3 → 2/3.

Es gibt begrenzte Gewinne bei 50 Passagen: de-3 R≥1 steigt 3/17 → 4/17 (G29 nun 50, G30 nun 40), aber ohne Relevanz-2-Gewinn. Bei de-4 erreicht C R2@50 5/7 statt B/A 4/7. Das gleicht die Regressionen bei 20 nicht aus.

## 3. Dokumente und Seiten

Alle 4451 Chunks haben leere pages. Nur 42 Chunks in 4 Dokumenten besitzen heading_path; 2901 haben keine Byteoffsets. Textoffsets sind vorhanden, aber bei 206 Chunks entspricht die Intervallbreite nicht der gespeicherten Textlänge. Aus diesen Feldern lässt sich kein exakter Seiten- oder Originaldokumenttext rekonstruieren. D indexiert alle bestehenden Texte als Arrays, inklusive möglicher Überlappungen; keine künstlichen Seiten.

Dokumentranking A/B/C = erste Dokumenterscheinung in der vollständigen lexikalischen Chunkrangfolge. D = natives dokumentweites BM25, davon Top20 für lokale Suche. Die folgende Tabelle ist **Dokumentabdeckung, kein Passagenrecall**. Vollständige SHA-Identitäten und Rang jeder Goldstelle stehen in comparison.json.

| Frage | Methode | relevante Dokumente @10 | @20 | @50 | verschiedene Dokumente in Passagen @20 / @50 | alle passenden Dokumente |
| --- | --- | --- | --- | --- | --- | --- |
| de-1 | A | 3/4 | 3/4 | 4/4 | 14 / 22 | 79 |
| de-1 | B | 3/4 | 3/4 | 4/4 | 15 / 22 | 147 |
| de-1 | C | 2/4 | 3/4 | 4/4 | 15 / 29 | 115 |
| de-1 | D | 0/4 | 2/4 | 4/4 | 20 / 20 | 115 |
| de-3 | A | 1/6 | 3/6 | 4/6 | 14 / 29 | 95 |
| de-3 | B | 3/6 | 4/6 | 5/6 | 17 / 30 | 149 |
| de-3 | C | 2/6 | 3/6 | 4/6 | 16 / 28 | 115 |
| de-3 | D | 1/6 | 2/6 | 4/6 | 20 / 20 | 115 |
| de-4 | A | 2/7 | 3/7 | 7/7 | 14 / 27 | 68 |
| de-4 | B | 3/7 | 3/7 | 7/7 | 10 / 23 | 116 |
| de-4 | C | 3/7 | 4/7 | 6/7 | 10 / 21 | 76 |
| de-4 | D | 4/7 | 4/7 | 6/7 | 20 / 20 | 76 |

D liefert bei de-4 4/7 relevante Dokumente in Top10 statt B 3/7. Bei de-1 fällt Top10 dagegen 3/4 → 0/4, bei de-3 3/6 → 1/6. de-3 Top20 fällt 4/6 → 2/6. D verbessert somit keine konsistente Dokumentkandidatenabdeckung.

Theoretische Verfügbarkeit beim Lesen eines ganzen Dokuments ist explizit getrennt: G55 liegt bei de-3 in D-Dokumentrang 13 und wird lokal tatsächlich auf Passagenrang 4 gefunden, aber nicht unter den 50 zyklisch ausgegebenen Passagen. G56/G57/G58 liegen lokal auf Rang 9 und fehlen ebenfalls in der Ausgabe. Diese Kandidaten sind im größeren D-Pool vorhanden, zählen aber nicht als Passagenerfolg. G13/G25/G26 liegen in 21/915, das bei B Dokumentrang 27, bei C 55 und D 65 erreicht; D selektiert es nicht. G30 verbessert sich als C-Passage 60 → 40 gegenüber B, sein Dokument fällt bei D auf Rang 28 und scheidet aus. Lokale Goldränge und Dokument-/lokaler-/Ausgabe-Cutoff stehen in D-local-gold-diagnostics.json.

## 4. Welche Verfahren finden mehr relevante Passagen?

Unter den ersten 20 ist B für de-3 und de-4 am stärksten; für de-1 liegt B ebenfalls vor A/C/D. Bei 50 findet A für de-1 12/26 R2 gegenüber B/C 5/26 und D 1/26. C erreicht bei de-4 den höchsten R2@50-Wert 5/7. Es gibt keinen durchgängigen Gewinner über Fragen und Cutoffs. D liefert trotz mehr gelesener Kandidaten weniger relevante Passagen.

Alle vier Methoden geben genau 50 Passagen aus. D liest 115 / 115 / 76 Dokumenttreffer und tatsächlich 392 / 293 / 333 lokale Kandidaten (de-1 / de-3 / de-4) in je 20 Dokumentsuchen. Dieser höhere Arbeitsaufwand zählt nicht als zusätzlicher Passagenerfolg. Die vollständigen Diagnostikranglisten von A/B/C erweitern ebenfalls nicht den Recall-Ausgabecutoff.

## 5. Ressourcen

Gleicher ubuntu-24.04-Runner mit 2 Kernen; unveränderte digestgebundene Container aus #72; 512 MiB Heap, 2 GiB Serverlimit und 512 MiB Clientlimit. Gemeinsame Eingabeprüfung/Datensatzkonvertierung: 1.286 s. Zeiten je Index enthalten Import, Refresh und vollständige Metadaten-/Vektorrückprüfung; D prüft seine Textarrays exakt zurück.

| Index | Einträge | Import s | beobachtetes Node-CPU-Delta s | primäre Indexbytes | MiB |
| --- | --- | --- | --- | --- | --- |
| B | 4451 | 21.216 | 32.110 | 27901548 | 26.61 |
| C | 4451 | 13.866 | 16.070 | 27116102 | 25.86 |
| D | 201 | 0.843 | 2.050 | 4637331 | 4.42 |

B und C behalten die vorhandenen Vektorfelder/Indexbedingungen, führen aber ausschließlich Volltextqueries aus. D benötigt C plus 4,42 MiB zusätzlichen Dokumentindex; sein Import kostet zusätzlich 0,843 s. Das sind experimentelle Indexgrößen mit Provenienz und bestehenden Vektoren, keine Minimalgrößen eines reinen Textindex.

Kumulierte Server-RAM-Spitze: 1.193 GiB; Client: 271.02 MiB; Runner-Stichprobenspitze: 2.458 GiB. Server-cgroup: 111.812 CPU-s einschließlich Start/aller Methoden; Runner: 186.55 CPU-s bis Sammlung. Start bis gesund: 31.766 s. Keine isolierten RAM-Spitzen je Variante.

| Methode / reine Suchzeit Wall ms | de-1 | de-3 | de-4 |
| --- | --- | --- | --- |
| A | 37.819 | 37.990 | 38.134 |
| B | 84.818 | 32.803 | 16.601 |
| C | 18.723 | 17.781 | 15.790 |
| D | 266.226 | 246.717 | 202.746 |

A enthält produktive Berechtigungsprüfungen; OpenSearch ist eine isolierte öffentliche Probe. D summiert Dokument- und 20 lokale Suchaufrufe. B/C Server-took und sämtliche einzelnen DSL/Zeiten sind gesichert. Keine Latenzverteilung oder Best-of-Auswahl; C/D folgen B in warmer JVM. Diagnostik-Vollranglisten kosten zusätzlich Zeit, getrennt gespeichert.

Die Node-CPU-Zähler sind zu grob für einzelne kurze Suchaufrufe: zahlreiche Null-Deltas bedeuten **keinen** CPU-freien Suchlauf. Importdeltas können Hintergrundarbeit enthalten. track_total_hits zählt passende Treffer (B 3186/3216/3198, C 979/966/738), keine exakt bewerteten Lucene-Kandidaten. Letztere bleiben unbekannt. Aus dem sequentiellen Versuch lässt sich kein belastbarer isolierter RAM-/CPU-Mehrverbrauch pro Methode ableiten.

## 6. Späterer Elasticsearch-Vergleich

Ein bloßer Enginewechsel bei gleichem BM25 und derselben deutschen Lucene-Analyse ist anhand dieser Ergebnisse nicht prioritär: Die geprüfte Analyse funktioniert technisch bereits, ihre Qualität verbessert das Ziel aber nicht. Ein späterer Vergleich wäre nur mit einer konkreten anderen Funktion oder einer eigenständigen Betriebs-/Kostenfrage begründet. E6 startet keinen solchen Versuch.

## Identität, Prüfungen und Reproduktion

Original-SQLite SHA-256: 980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5, vor/nach unverändert. Alle 201 Dokumente/4451 Chunks, erlaubte Provider, Herkunft, gespeichertes Profil und Release-/Corpus-/Snapshotprüfungen bestanden. Jede B/C-Metadaten- und Float32-Rückgabe sowie jeder D-Textwert wurde geprüft. Keine neue Beschaffung, Extraktion, Modellinstallation, Embeddingsuche, Hybridfusion oder LLM-Aufrufe.

Methodenregistrierung: 25d7d9f vor dem ersten Goldvergleich. Ein erster Versuch scheiterte am Client-Pfad vor dem Import; nach Korrektur wurden alle Suchen einmal vollständig ausgeführt. Die finale Auswertung verwendete die bereits gespeicherten Listen, nachdem die Identitätsprüfung eine irrtümliche Übergabe des älteren Release-Goldstands gestoppt hatte. Originalfragen sind bytegleich; maßgeblich ist der unveränderte finale #73-Goldstand mit 96 Bestätigungen. Es gab genau einen abgeschlossenen Goldvergleich, keine Parameterversuche. Details und Run-URLs: technical-history.json und report-recovery.json.

Validierung: 677 Anwendungstests bestanden, 27 optionale übersprungen; 11 bestehende Experimenttests und 2 E6-Grenztests lokal bestanden, die 2 E6-Tests auch im Suchrunner. A/B reproduzieren #73 exakt. Unveränderte Produktionsdateien, interner Single Node ohne Hostports, vollständiges Cleanup.

Die Erzeugerdateien einschließlich der ursprünglichen Zusammenfassung als producer-RESULTS.md wurden bytegleich aus dem finalen Actions-Artefakt übernommen und gegen dessen SHA-256 sowie producer-SHA256SUMS geprüft. resource-summary.json, structure-summary.json, effective-config.json und D-local-gold-diagnostics.json sind ausschließlich Nachauswertungen dieser gespeicherten Daten. SHA256SUMS deckt die dauerhafte Ergebnismenge ab; producer-SHA256SUMS/search-producer-SHA256SUMS erhalten die ursprünglichen Nachweise. Die ausführlichen Server-/Restorelogs verbleiben im siebentägigen Actions-Artefakt; entscheidende Daten hängen nicht von dessen Ablauf ab.

Nach Abschluss stoppen. Draft bleibt ungemergt; keine Produktivintegration. Nur drei bekannte Entwicklungsfragen und ein teilweise gelabelter Korpus: keine allgemeine Qualitätsaussage oder Produktionsfreigabe.

# OpenSearch Schritt 2: Ergebnis und Entscheidung

**Weitere gezielte Untersuchung erforderlich; keine produktive Integration.**

OpenSearch ist auf diesem Goldstandard kein allgemeiner Qualitätsgewinner. BM25 gewinnt einzelne direkte Fundstellen; native Hybrid-RRF verschlechtert de-1 bei 20 Treffern. Die zentralen Kandidatenlücken von de-3 bleiben bestehen. Ein Produktionswechsel ist damit nicht begründet.

Nachweis: [erfolgreicher finaler Lauf](https://github.com/many4one/open-intelligence/actions/runs/41329951733), getesteter Code `1a90d320c2bc5bef4dcf9fb2ff2b35d7f1a2ae5a`. Die Suchparameter und die Methodik wurden vorher im Commit `08c4190d706a55007a33b2f0b4eefa701382598d` festgelegt. Alle 4.451 Chunks aus 201 öffentlichen Dokumenten mit 1.024 Dimensionen wurden importiert, über die API rückgeprüft und vollständig gezählt. Dokument-Vektordigest und wiederhergestellter Digest sind identisch; sämtliche Provenienzfelder und Original-SHA-256 blieben unverändert.

## Qualitätsvergleich

Zähler/Nenner sind relevante Einheiten nach der bestehenden Gold-Evaluation; Tabellenzellen zählen pro Tabelle als eine Einheit. R2 ist Relevanz 2, R1 ist ausschließlich Relevanz 1, R>=1 die kumulative relevante Menge. Pflichtfakten verwenden die unveränderten Owner-Alternativen. Alle 96 Gold-Fundstellen sind owner-bestätigt; alle drei Gold-Fragen sind enthalten.

| Frage | System / Verfahren | R2@20 | R1@20 | R>=1@20 | R2@50 | R1@50 | R>=1@50 | Pflichtfakten@20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| de-1 | sqlite/words-all | 0/26 | 0/9 | 0/35 | 0/26 | 0/9 | 0/35 | 0/4 |
| de-1 | sqlite/words-any | 1/26 | 2/9 | 3/35 | 12/26 | 3/9 | 15/35 | 0/4 |
| de-1 | sqlite/semantic | 2/26 | 0/9 | 2/35 | 5/26 | 0/9 | 5/35 | 2/4 |
| de-1 | sqlite/hybrid | 5/26 | 1/9 | 6/35 | 5/26 | 2/9 | 7/35 | 2/4 |
| de-1 | opensearch/bm25 | 4/26 | 2/9 | 6/35 | 5/26 | 3/9 | 8/35 | 0/4 |
| de-1 | opensearch/knn | 2/26 | 0/9 | 2/35 | 5/26 | 0/9 | 5/35 | 2/4 |
| de-1 | opensearch/hybrid | 1/26 | 1/9 | 2/35 | 6/26 | 3/9 | 9/35 | 0/4 |
| de-3 | sqlite/words-all | 0/12 | 0/5 | 0/17 | 0/12 | 0/5 | 0/17 | 0/5 |
| de-3 | sqlite/words-any | 0/12 | 1/5 | 1/17 | 0/12 | 1/5 | 1/17 | 1/5 |
| de-3 | sqlite/semantic | 0/12 | 0/5 | 0/17 | 0/12 | 0/5 | 0/17 | 0/5 |
| de-3 | sqlite/hybrid | 0/12 | 1/5 | 1/17 | 0/12 | 1/5 | 1/17 | 1/5 |
| de-3 | opensearch/bm25 | 1/12 | 1/5 | 2/17 | 1/12 | 2/5 | 3/17 | 2/5 |
| de-3 | opensearch/knn | 0/12 | 0/5 | 0/17 | 0/12 | 0/5 | 0/17 | 0/5 |
| de-3 | opensearch/hybrid | 0/12 | 1/5 | 1/17 | 1/12 | 1/5 | 2/17 | 1/5 |
| de-4 | sqlite/words-all | 0/7 | 0/8 | 0/15 | 0/7 | 0/8 | 0/15 | 0/3 |
| de-4 | sqlite/words-any | 3/7 | 1/8 | 4/15 | 4/7 | 7/8 | 11/15 | 2/3 |
| de-4 | sqlite/semantic | 2/7 | 4/8 | 6/15 | 3/7 | 4/8 | 7/15 | 1/3 |
| de-4 | sqlite/hybrid | 3/7 | 4/8 | 7/15 | 4/7 | 4/8 | 8/15 | 2/3 |
| de-4 | opensearch/bm25 | 4/7 | 2/8 | 6/15 | 4/7 | 2/8 | 6/15 | 3/3 |
| de-4 | opensearch/knn | 2/7 | 4/8 | 6/15 | 3/7 | 4/8 | 7/15 | 1/3 |
| de-4 | opensearch/hybrid | 3/7 | 4/8 | 7/15 | 4/7 | 4/8 | 8/15 | 2/3 |

Die Zähler von R>=1@50 geben zugleich an, wie viele relevante Einheiten unter den ersten 50 Ergebnissen erscheinen. Für reine Kanäle sind dies die Top-50-Kandidaten; für Hybrid wird die Kandidatenunion zusätzlich je Fundstelle getrennt gespeichert. Die SQLite-Referenz words-all liefert für diese natürlichen Fragen keine Treffer. Die passende OR-Vergleichsreferenz für OpenSearch-BM25 ist words-any.

## de-3: Kandidatensuche und Ranking trennen

G13 (laufende Cum/Cum-Verdachtsfälle), G25/G26 (Regierung: Schäden nicht seriös abschätzbar), G55 (BaFin-Angabe ist keine fiskalische Bewertung) und G30 (zugeschriebene Cum-Ex-Schadensangabe der Fragesteller) sind in den gespeicherten Chunks vorhanden, fehlen aber in beiden Systemen in jedem Top-50-Kanal. Das ist eine Kandidatenlücke innerhalb des untersuchten Cutoffs, kein Verlust erst durch RRF. Ein unbekannter Rang jenseits 50 wird nicht erfunden.

| Fundstelle | Chunk-ID | SQLite Hybrid | OpenSearch BM25 | OpenSearch Hybrid | Diagnose |
| --- | --- | --- | --- | --- | --- |
| G13 | f7cc10bfc8cd34e84ab4667d76e00fc92a457634 | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | outside_top50_channel_candidates |
| G25 | 8fdbad303a7591d8c41401b6cac92aedafbee132 | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | outside_top50_channel_candidates |
| G26 | 8fdbad303a7591d8c41401b6cac92aedafbee132 | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | outside_top50_channel_candidates |
| G30 | c8aca63baf5df2c533924a5940ef1b5c29e6fa3e | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | outside_top50_channel_candidates |
| G32 | 27457dae9528a9ab1b19c90827f19a07e05aad70 | >50 / nicht im beobachteten Pool | 18 | 37 | ranking_21_to_50 |
| G33 | 94f3d1db159e2809f9e3dbf18f5a40bdb83b3b77 | 19 | 6 | 16 | found_at_20 |
| G55 | ad85e401bbe724ef2c19b79ff1973d3189eb27ea | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | >50 / nicht im beobachteten Pool | outside_top50_channel_candidates |

OpenSearch-BM25 findet G32 neu auf Rang 18; die native Fusion verschiebt diese Fundstelle auf Rang 37. Das ist ein Rankingproblem bei 20 Treffern. G33 verbessert sich im Hybrid von Rang 19 auf 16, bleibt aber eine Relevanz-1-Fundstelle. G31 kommt im OpenSearch-BM25 auf Rang 38, fällt aus dem hybriden Top-50-Ergebnis und ist damit ein Fusion-Cutoff. Weitere fehlende relevante de-3-Einheiten im Hybrid@50 sind G27, G28, G29, G31, G52, G53, G54, G56, G57 und G58, zusätzlich zu den fünf gezielt geprüften Fundstellen. Sämtliche Chunks, Kanalränge, strikten/lenienten Ränge, Verschiebungen und Stufen stehen in comparison.json.

Bei de-1 verliert OpenSearch-Hybrid gegenüber SQLite-Hybrid bei 20 Treffern G13, G14, G36 und G37; R2@20 sinkt von 5/26 auf 1/26 und Pflichtfakten von 2/4 auf 0/4. Bei de-4 ist Hybrid auf den verlangten Hauptmetriken gleichauf. kNN und die exakte SQLite-Semantik haben bei allen drei Fragen dieselben Top-50 in identischer Reihenfolge: Die beobachteten de-3-Lücken entstehen hier nicht durch ANN-Verluste gegenüber der exakten Referenz.

## Identische Queries und Wiederholbarkeit

queries.json ist bytegleich zur zuerst im Actions-Runner erzeugten quality_queries_frozen.json (Datei-SHA-256 `addad7f245e3e7c76a36cefa0eac0f1dea2119deeb8a76ff26eaffecbcd15446`). Profilidentität, Query-Präfix, Tokenlimit, Modellrevision und Dateien wurden geprüft. SQLite und OpenSearch erhielten für jede Frage exakt dieselben Little-Endian-Float32-Bytes. Im finalen Replay wurden keine Query- oder Dokument-Embeddings neu berechnet; die Modellgewichte wurden dennoch vollständig verifiziert.

Ein erzwungener technischer Wiederholungslauf vor dem dauerhaften Einfrieren berechnete die Queries neu: Andere Vektorbytes veränderten ausschließlich bei de-1 die semantischen/kNN-Recall@50-Werte (R2 5/26 zu 10/26, jeweils bei beiden Systemen). Die Ursache wurde in diesem Schritt nicht isoliert. Deshalb bleiben ausdrücklich die zuerst erzeugten Vektoren maßgeblich, unabhängig von Qualitätswerten. Der finale Replay reproduziert mit ihnen ALLE Gold-Metriken der ersten Auswertung exakt. Herkunft, beide Hash-Sätze und die beobachteten Differenzen stehen in reproducibility.json; die ursprüngliche Generierung ist in quality_query_origin.json belegt.

## Ressourcen und Laufzeit

Keine Limits erhöht: OpenSearch 2 GiB, Heap 512 MiB, Client 512 MiB. Finaler Lauf:

- Start bis gesundem OpenSearch: 20.839 s (Image-Pull separat).
- Vollimport einschließlich Validierung, Indexierung, Refresh und vollständiger Rückprüfung: 11.334 s.
- OpenSearch-cgroup-Spitze: 1,148,821,504 Bytes (1.070 GiB); Client: 46.60 MiB.
- Gesamter Runner, 1-s-Stichproben: 2.128 GiB RAM-Spitze; 125.68 CPU-s, maximal 100.0% CPU-Auslastung bei 2 Kernen.
- Index-Snapshot nach Refresh: 28,488,412 Bytes (27.17 MiB), 4.451 Chunks. Kein Forcemerge; das ist keine Aussage über die langfristige kompaktierte Größe.

Alle 21 einzelnen Suchlatenzen (Wall und OpenSearch took) stehen in quality-summary.md und comparison.json. Pro Frage/Verfahren wurde genau ein erster Suchaufruf gemessen, keine Best-of-Auswahl. SQLite enthält die bisherigen aktuellen Berechtigungsprüfungen, OpenSearch in diesem isolierten Versuch keine entsprechende produktive Integration. Die Werte sind keine gleichwertigen Produktions-Servicekosten oder belastbare Latenzverteilung. Der RAM-Stichprobenwert umfasst den Runner vom Setup bis zur Ergebnissammlung; der absolute Disk-Wert enthält das vorinstallierte Runner-System, nicht nur den Index.

## Nachweise und Grenzen

- [comparison.json](comparison.json): alle Metriken @20/@50, alle relevanten Fundstellen mit Chunk- und Kanalrängen, de-3 und Änderungen gegenüber SQLite.
- [rankings.json](rankings.json): vollständige geordnete Trefferlisten mit Scores und Chunk-IDs für jede Frage und alle sieben Verfahren.
- [queries.json](queries.json), [query-reuse.json](query-reuse.json), [effective-config.json](effective-config.json), [resources.json](resources.json), [reproducibility.json](reproducibility.json), [SHA256SUMS](SHA256SUMS).
- Anwendungssuite: 677 bestanden, 27 optionale Tests übersprungen. Experimenttests: 11 bestanden. Vollständiger Realimport, identische Querybytes, Isolation und explizites Container-/Netz-/Volume-Cleanup im finalen Actions-Lauf erfolgreich.
- Nur drei Fragen und die gelabelten Quellen des finalisierten Goldstandards; keine allgemeine oder statistisch abgesicherte Qualitätsaussage. Relevanz bedeutet keine Wahrheitsbestätigung. Quote-/Tabellen-Matching und Owner-Bewertungen bleiben unverändert; PDF-Prüfung nicht erneut ausgeführt.
- Alle Downloads, Modellverifikation, Docker und Live-Tests ausschließlich in Actions. Keine externen KI-APIs, neuen Secrets, privaten Daten, veröffentlichten Ports oder Änderungen an src/, Gold und bestehenden Docker-Dateien. Der vorübergehende Recovery-Workflow ist entfernt; final nur contents: read.

## Reproduktion und Aufbewahrung

Im Draft-PR das Label run-opensearch-quality entfernen und erneut hinzufügen oder den Actions-Run neu ausführen. Parameter/Methodik bleiben beim separat eingefrorenen Commit; vorhandene Querybytes werden wiederverwendet. Neue Modellberechnungen sind für die Qualitätsmessung nicht nötig. Der GitHub-Dispatch-Einstieg setzt den Workflow auf dem Default-Branch voraus; dies ist kein Anlass für einen Merge.

Die entscheidenden Ergebnisse sind in diesem Verzeichnis dauerhaft in Git gesichert. Große Logs verbleiben im [Actions-Artefakt](https://github.com/many4one/open-intelligence/actions/runs/41329951733/artifacts/13092004854), Ablauf am **8. November 2026, 18:11:32 Uhr Europe/Berlin**. Exakte UTC-Metadaten und Artefaktdigest: retention.json. Ein erster Lauf wurde nach erfolgreicher Auswertung beim Export überlanger Logzeilen abgebrochen; der Export nutzt jetzt kleine Blöcke mit Prüfsummen und eine eigene Zeitgrenze.

Entscheidungsvorlage: Keine Integration aus diesem Ergebnis ableiten. Falls die Untersuchung weitergeht, gezielt die unverändert fehlenden Kandidaten und den Verlust von BM25-Gewinnen durch die native Fusion untersuchen. Dieses Arbeitspaket enthält keine nachträgliche Parameteroptimierung, keine weiteren Suchverfahren und keine Architekturänderung. Draft bleibt offen; kein Merge.

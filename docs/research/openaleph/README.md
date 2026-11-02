# OpenAleph-Architekturstudie für Open Intelligence

**Empfehlung: wenige Architekturprinzipien übernehmen, keinen OpenAleph-Stack einbinden.** SQLite bleibt Baseline und Fallback. Der bereits vorhandene OpenSearch-Versuch rechtfertigt weitere gezielte Analyse, aber noch keinen produktiven Backendwechsel. Ein zusätzlicher Elasticsearch-Benchmark ist momentan nicht begründet.

Stand: 2. November 2026; Open Intelligence main **7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0**. Analyse und Design im [Draft-PR #78](https://github.com/many4one/open-intelligence/pull/78), keine Implementierung des Suchvorschlags. Externe Quellen wurden ausschließlich über Actions gesammelt, auf vollständige SHAs gebunden und statisch gelesen. Kein neuer Dienst, keine produktive Retrievaländerung, kein Merge.

## Wichtigste Befunde

OpenAleph verbindet FtM-Dokumente und Seiten mit typisierten Elasticsearch-Feldern, gewichteter lexikalischer Suche, Namens-/Identifier-Abfragen und Collection-Filtern. Eine automatische semantische Passagenbewertung oder ein für unsere Sachfragen überlegenes Re-Ranking ist nicht belegt. Entity-Xref ist ein anderes Problem.

Die gespeicherten E1-/E3-Ergebnisse bestätigen **de-3: 0/12 rel=2 und 1/5 Pflichtfakten @20**. Vier zusätzliche besonders relevante Fundstellen liegen in der vollständigen E1-B-Union erst auf Rängen 97/120/120/132; eine weitere relevante auf 136. Acht rel=2-Einheiten fehlen schon in dieser Union. E2 hat einen kleinen @10-Gewinn, aber keinen @20-Gewinn; seine Zahlen wurden hier nur anhand des erhaltenen Berichts geprüft. E4 testete bereits Dokumentauswahl aus Chunk-Top50 ohne Qualitätsgewinn. Ein neuer Dokumentversuch muss daher einen **unabhängigen Dokumentindex** testen.

OpenSearch #73 verbessert de-3 mit reinem BM25 auf **1/12 und 2/5 @20**, verliert aber bei de-1; native Hybrid-Fusion bringt de-3 wieder auf **0/12 und 1/5**. Der Engine-Name allein löst unser Problem nicht. Alle neuen Qualitätsvorteile im Vorschlag sind Hypothesen, keine neuen Messresultate.

## Dokumente und Nachweise

| Dokument | Inhalt |
| --- | --- |
| [architecture-analysis.md](architecture-analysis.md) | tatsächlich implementierte Ingestion, Indizes, Analyzer, Queries, Ranking, Rechte und Rebuild mit commitfesten Codebelegen |
| [comparison.md](comparison.md) | main sowie E1–E4/OpenSearch; belegte Schwächen, Ressourcen und Grenzen |
| [integration-proposal.md](integration-proposal.md) | kleine SearchBackend-Schnittstelle, Suchprojektionen, autorisierte Kandidaten, Quellenauflösung, Migration und A–D-Priorisierung |
| [evaluation-plan.md](evaluation-plan.md) | Hypothesen, unverändertes Gold, @20/@50/@200, Verluststufen, Erfolgs-/Stopkriterien |
| [sources-and-licenses.md](sources-and-licenses.md) | vollständige SHAs, Runs, Artefakte, Versionen, Abhängigkeiten und Lizenzbewertung |
| [evidence/](evidence/) | kompakte dauerhafte Prüfsummen und extrahierte Befunde; kein fremder Quellcode |

## Antworten auf die acht Abschlussfragen

1. **Was macht OpenAleph anders?** Standardmäßig Dokument-/Entity-Treffer mit expliziten Seiten, typisierte Feldprojektionen, starke Namens-/Identifier-Spezialisierung und Collection-Filter im Suchmotor. Unser main liefert Chunks, verbindet BM25 mit persistenten Vektoren und besitzt einen expliziteren Quellen-/Zitatprüfvertrag.
2. **Welche drei Konzepte versprechen den größten Nutzen?** Unabhängige Dokumentkandidaten plus globale Passage-Rückfallliste; präzisere lexikalische Felder für Titel/Namen/Identifier; separates inhaltliches Re-Ranking auf einem nachweislich guten Pool. Der dritte Punkt ist unsere Designhypothese, keine nachgewiesene OpenAleph-Passagefunktion. Nutzen bei de-3 muss jeweils erst gemessen werden.
3. **Was nicht übernehmen?** Den Gesamtstack, AGPL-Such-/Ingestcode, optionale Autorisierung als Adapterdefault, Highlights als Zitatnachweis, weitere ungezielte RRF-Parameteroptimierung und einen harten Dokumentfilter ohne globalen Passagekanal.
4. **Elasticsearch nach OpenSearch benchmarken?** Der erste OpenSearch-Test existiert bereits. Jetzt kein pauschaler ES-Vergleich: Beide nutzen Lucene-basierte lexikalische Technik; es fehlt eine konkrete ES-exklusive Hypothese. Erst bei nachgewiesener OpenSearch-Grenze oder benötigter ES-Funktion einen äquivalenten Adaptervergleich begründen und die konkrete Distribution lizenzrechtlich prüfen.
5. **OpenAleph-Komponenten direkt einbinden?** Für unser belegtes Retrievalproblem kein zwingender technischer Grund. Die Bibliothek ist FtM-/ES-spezifisch, OpenSearch-Kompatibilität nicht getestet; direkte Nutzung erhöht Kopplung und AGPL-Risiko. Gezielt MIT-lizenzierte Normalisierung wäre später separat bewertbar, aber aktuell kein notwendiger Schritt.
6. **Welche Änderungen wären nötig?** Kleine Suchschnittstelle, dünner SQLite-Adapter, später OpenSearch-Adapter; Dokument-/Passagenprojektion mit Generationen; zwingende aktuelle Berechtigungsfilter; neutrale Kandidaten-/Rankingtraces. OriginalStore, Chunking, Embeddingprofil und Verifier zunächst unverändert lassen. Suchindex bleibt jederzeit rekonstruierbare Ableitung.
7. **Kleinstes nächstes Experiment?** Die gespeicherten E1-B-, OpenSearch- und E4-Kandidaten mit geprüfter Identität vergleichen: Welche fehlenden Goldstellen kommen hinzu, welche werden nur schlecht gerankt? Kein Motorstart, keine Inferenz. Danach gezielt unabhängigen Dokumentkanal oder festen Pool-Reranker testen; nicht E4 einfach wiederholen.
8. **Welche Risiken?** AGPL-/Serverlizenz und transitive Abhängigkeiten; zusätzlicher JVM-/Indexbetrieb und ungetestetes ARM64; veraltete ACLs und unzureichende Tenant-Trennung; Query-/Profil-/Mappingdrift, ablaufende Artefakte und Overfitting auf drei bekannte Fragen. Harte Quellen-/Rechtegates und unveränderte Goldauswertung sind Voraussetzung jeder Integration.

## Evidenzgrenzen

Die finale Actions-Sammlung [41394312796](https://github.com/many4one/open-intelligence/actions/runs/41394312796) wurde mit 2.183/2.183 Dateihashes geprüft; der vollständig gepinnte [Replay 41411186654](https://github.com/many4one/open-intelligence/actions/runs/41411186654) lieferte identische Repository-Dateien. Die Studie bestätigt gespeicherte Ergebnisartefakte; sie führt keinen neuen OpenAleph- oder Retrievalbenchmark aus. E2 und E5 haben ausdrücklich schwächere bzw. begrenzte Nachweise. Keine Aussage über einen tatsächlich installierten vollständigen OpenAleph-Abhängigkeitsgraphen, einen rechtlich freigegebenen Gesamtstack oder eine produktionsreife gehostete Mandantenisolation.

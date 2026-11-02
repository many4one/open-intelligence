# E7b: Verlustdiagnose und kontrollierter Poppler-Retrievalvergleich

**Ergebnis:** Das vorab registrierte Verbesserungskriterium ist nicht erfüllt.

Unveränderte Suche; 201 logische Dokumente in beiden Indizes. Acht Dokumente durch die einzige registrierte Poppler-Repräsentation ersetzt, 193 Bestände unverändert rückgeprüft. Kein Produktivcode/Gold geändert, kein Merge.

## Nachweise und Vergleichbarkeit

Methode vor erstem Goldlauf committed: `9248cb2f17b518cc00a959feef8f4342207b1f6e`. Phase-A-Ergebnisse vor Phase B committed: `cc91f3c` (Gate READY).
Phase A: https://github.com/many4one/open-intelligence/actions/runs/41485593956
Phase B: https://github.com/many4one/open-intelligence/actions/runs/41486774682
Fortsetzung ausschließlich gespeicherter Ergebnisse: https://github.com/many4one/open-intelligence/actions/runs/41488226839
E6/#73-Top50-IDs und Scores sowie bisherige Metriken exakt reproduziert; A im selben Phase-B-Lauf mit identischen Top50 und Goldmetriken @10/@20/@50 gegen die committed Phase A rückgeprüft. Vollständige Scores/Trefferbestände identisch; scoregleiche Trefferränge hinter Top50 variieren (baseline-replay-inspection.json).
Downloads/Verarbeitung ausschließlich Actions. Unveränderte Release-, Hash-, Scope-, Original- und Modellprofil-Identitätsprüfungen; kein Modell geladen oder aufgerufen. Mapping/Analyzer/Query/Boosts unverändert. Vollständige DSL und effektive Indexkonfiguration in baseline-replay.json und experiment.json.

Technische Fortsetzung ohne erneute Suche: Der erste B-Lauf stoppte vor Goldauswertung an einer zu strengen Zusatzprüfung auf identische vollständige Ranglisten. Diagnose: nur Tie-Permutationen nach Rang 50 (erste Abweichung de-1:65, de-3:221, de-4:110); G22/de-1 Rang 465 → 466, keine betroffene Cutoff-Metrik. Die registrierte Top50-/Score-Bedingung bleibt unverändert. Ursprüngliche Messdateien unter producer-*.json; die Fortsetzung verwendet dieselben gemessenen Ranglisten und hashidentisch rekonstruierte neue Chunks. Keine Änderung von Suche, Rankingregeln, Gold oder Parametern.

## 1. An welcher Stufe gehen Goldstellen verloren?

96/96 im DIP-Original gefunden; Wortlautstufen: {'L1': 82, 'L0': 10, 'L2': 4}. L0 exakt; L1/L2/L3 ausdrücklich normalisierte vollständige Matches, keine Fragmentzählung.
91/96 vollständig in einem alten Chunk, fünf über Chunkgrenzen: G23, G42, G46, G52, G60. Kein fehlender Originalwortlaut und kein fehlender OpenSearch-/FTS-Eintrag für die betroffenen Chunks nachgewiesen.
Erster Verlust bei 101 Stellen-Frage-Paaren (alle Relevanzstufen, kein Recall-Nenner): {'top50_candidate_cutoff': 70, 'complete_at20': 30, 'ranking_21_50_outside_top20': 1}. Alle besitzen einen vollständigen lexikalischen Rang; daher kein nachgewiesener Verlust durch Nichtindexierung oder völlige lexikalische Unsichtbarkeit.
Verlustmatrix: loss-matrix.json (96 IDs, 101 Paare, alle beteiligten Chunkränge, Originale, Tabellen- und Pflichtfaktzuordnung). Mehrere Gold-IDs können denselben Tabellenblock oder Chunk bezeichnen; 101 ist keine Zahl unabhängiger Retrievaleinheiten. G4/G14 teilen Dokument und Wortlaut.

## 2. Nachgewiesenes Chunking- und Strukturproblem

Die fünf geteilten Zitate sind ein konkreter Chunkgrenzenbefund. 4.451/4.451 alte Chunks haben keine Seiten; nur 42 besitzen heading_path. Fehlende Seiten werden im unveränderten BM25 nicht abgefragt und sind deshalb allein kein bewiesener Rankinggrund.
Historische Textoffsets sind syntaktisch gespeichert, aber ohne vollständigen damaligen Extraktionsexport nicht als exakte Source-Slices verifiziert; PDF-Bytebelege und Abschnittshierarchien bleiben unbekannt. Die neuen Belege verwenden benannte Unicode-Exportpositionen und echte PDF-Seiten, niemals erfundene Bytepositionen.
Vollständige Einzelchunkdarstellung A: 91/96; B: 96/96. B-Darstellung: {'single': 96}.
Die fünf alten Chunkgrenzensplits sind jetzt vollständige Einzelchunks. Ihr Retrievalgewinn ist begrenzt: G23 (Relevanz1) erreicht de-1 Rang 15 statt 73; G42 187→245, G46 240→140, G52/de-3 251→305 und G60/de-4 404→354 bleiben hinter Rang 50. Die zusätzlichen R2-Treffer @20 stammen somit aus vorher bereits vollständigen Einzelchunkstellen; ein isolierter kausaler Chunkingeffekt ist für diese Gewinne nicht bewiesen.
Primär unveränderte Layout-Slices; an jedem Seitenübergang eine allgemeine Lesereihenfolgebrücke. Nur dort streng belegte E7a-Artefakte entfernt, inklusive vollständiger Rohspannen/Beweise. Ungeklärte Ränder und Fußnoten bleiben erhalten. Seiten-/Textrückprüfung für alle neuen Chunks bestanden.

## 3. Tatsächliche Passagenqualität

Primär vollständiger Belegsatz: alle Chunks eines vollständigen Matches müssen geliefert sein. R2 und R≥1 sind die unveränderten, tabellenaggregierten Gold-Einheiten. Legacy-lenient (ein Fragment genügte) und Einzelchunkmetrik stehen getrennt vollständig in comparison.json. Dokumentverfügbarkeit zählt hier niemals als Passage.

| Frage | k | R2 A → B | R≥1 A → B | Pflichtfakten A → B |
| --- | --- | --- | --- | --- |
| de-1 | 10 | 1/26 → 1/26 | 2/35 → 3/35 | 0/4 → 0/4 |
| de-1 | 20 | 4/26 → 7/26 | 6/35 → 12/35 | 0/4 → 0/4 |
| de-1 | 50 | 4/26 → 10/26 | 6/35 → 15/35 | 0/4 → 2/4 |
| de-3 | 10 | 0/12 → 1/12 | 1/17 → 2/17 | 1/5 → 1/5 |
| de-3 | 20 | 1/12 → 2/12 | 2/17 → 4/17 | 2/5 → 2/5 |
| de-3 | 50 | 1/12 → 2/12 | 3/17 → 5/17 | 2/5 → 2/5 |
| de-4 | 10 | 1/7 → 2/7 | 1/15 → 2/15 | 1/3 → 2/3 |
| de-4 | 20 | 3/7 → 2/7 | 5/15 → 2/15 | 3/3 → 2/3 |
| de-4 | 50 | 3/7 → 2/7 | 5/15 → 3/15 | 3/3 → 2/3 |

Zusätzliche vollständige Einzelpassagen werden mit derselben Bewertung geprüft:

| Frage | k | R2 A → B | R≥1 A → B | Pflichtfakten A → B |
| --- | --- | --- | --- | --- |
| de-1 | 10 | 1/26 → 1/26 | 2/35 → 3/35 | 0/4 → 0/4 |
| de-1 | 20 | 4/26 → 7/26 | 6/35 → 12/35 | 0/4 → 0/4 |
| de-1 | 50 | 4/26 → 10/26 | 6/35 → 15/35 | 0/4 → 2/4 |
| de-3 | 10 | 0/12 → 1/12 | 1/17 → 2/17 | 1/5 → 1/5 |
| de-3 | 20 | 1/12 → 2/12 | 2/17 → 4/17 | 2/5 → 2/5 |
| de-3 | 50 | 1/12 → 2/12 | 3/17 → 5/17 | 2/5 → 2/5 |
| de-4 | 10 | 1/7 → 2/7 | 1/15 → 2/15 | 1/3 → 2/3 |
| de-4 | 20 | 3/7 → 2/7 | 5/15 → 2/15 | 3/3 → 2/3 |
| de-4 | 50 | 3/7 → 2/7 | 5/15 → 3/15 | 3/3 → 2/3 |

## 4. Pflichtfakten und entscheidende Belegstellen

Alle bestätigten Pflichtfaktgruppen und ihre einzelnen unterstützenden Goldstellen sind für beide Bedingungen und alle Cutoffs in comparison.json changes gespeichert. Tabellenzellen bleiben captiongebunden; fehlende Teilzitate zählen nicht vollständig.

| Frage | k | neu erfüllte Pflichtfaktgruppen | verlorene Pflichtfaktgruppen | neue Gold-IDs | verlorene Gold-IDs |
| --- | --- | --- | --- | --- | --- |
| de-1 | 10 | — | — | G17,G18 | G24 |
| de-1 | 20 | — | — | G17,G18,G23,G36,G37,G45 | G69,G70,G71,G72,G73,G74,G75,G76,G77,G78 |
| de-1 | 50 | 0: F-cumcum-in-progress-2024; 1: F-cumcum-closed-2024 | — | G13,G14,G17,G18,G23,G36,G37,G44,G45 | G69,G70,G71,G72,G73,G74,G75,G76,G77,G78 |
| de-3 | 10 | 3: F-govt-not-estimable,F-govt-no-evidence-of-damage | 2: C-spengel-28.5 | G27,G30 | G33 |
| de-3 | 20 | 3: F-govt-not-estimable,F-govt-no-evidence-of-damage | 2: C-spengel-28.5 | G27,G30,G31 | G33 |
| de-3 | 50 | 3: F-govt-not-estimable,F-govt-no-evidence-of-damage | 2: C-spengel-28.5 | G27,G29,G30 | G33 |
| de-4 | 10 | 1: F-cumcum-closed-2024 | — | G4 | — |
| de-4 | 20 | — | 2: F-payments-not-recorded,F-payments-scope-final-cases | — | G12,G5,G59 |
| de-4 | 50 | — | 2: F-payments-not-recorded,F-payments-scope-final-cases | — | G5,G59 |

Gezielte Fälle; Ränge vollständiger Belegsatz und Einzelchunk, jeweils A → B:

| Gold | Frage | vollständig A → B | Einzelchunk A → B | B-Erstverlust |
| --- | --- | --- | --- | --- |
| G13 | de-1 | 71 → 24 | 71 → 24 | ranking_21_50_outside_top20 |
| G13 | de-3 | 84 → 74 | 84 → 74 | top50_candidate_cutoff |
| G25 | de-3 | 182 → 245 | 182 → 245 | top50_candidate_cutoff |
| G26 | de-3 | 182 → 245 | 182 → 245 | top50_candidate_cutoff |
| G55 | de-3 | 210 → 227 | 210 → 227 | top50_candidate_cutoff |
| G55 | de-1 | 176 → 177 | 176 → 177 | top50_candidate_cutoff |
| G58 | de-3 | 504 → 227 | 504 → 227 | top50_candidate_cutoff |
| G58 | de-1 | 367 → 177 | 367 → 177 | top50_candidate_cutoff |

## 5. Dokumentverfügbarkeit getrennt von Passage und verbleibende Rankingverluste

Dokumentranking ist die erste Erscheinung jedes logischen Quelldokuments in der vollständigen lexikalischen Chunkrangliste, kein zusätzlicher Suchalgorithmus. Die Kennzahl beantwortet theoretische Quellenverfügbarkeit beim Lesen des ganzen Dokuments. Pro Goldstelle dokumentiert poppler-gold-matrix.json getrennt theoretische Dokumentverfügbarkeit und tatsächlich gelieferte vollständige Belege.

| Frage | Dokumentrecall @10 A → B | @20 A → B | @50 A → B | verschiedene Dokumente in 20 Passagen A → B |
| --- | --- | --- | --- | --- |
| de-1 | 3/4 → 3/4 | 3/4 → 3/4 | 4/4 → 4/4 | 15 → 11 |
| de-3 | 3/6 → 3/6 | 4/6 → 5/6 | 5/6 → 5/6 | 17 → 16 |
| de-4 | 3/7 → 2/7 | 3/7 → 4/7 | 7/7 → 7/7 | 10 → 9 |

Erste B-Verlustpunkte (101 Paare): {'top50_candidate_cutoff': 61, 'complete_at20': 25, 'ranking_21_50_outside_top20': 5, 'no_complete_lexical_match_before_top50': 10}. Verbleibende hintere Ränge sind mit vollständigem Wortlaut und tatsächlicher Indexmitgliedschaft bewiesen; ob andere Rankingverfahren helfen, wurde nicht untersucht.

Zusätzlicher B-Kandidatenverlust: G93–G102 sind zehn vollständig vorhandene Tabellenzellen derselben Tabelle T-21/915-rueckstellungen-institute (eine evaluierte Einheit). Ihre tatsächlichen Belegchunks besitzen bei de-1 keinen lexikalischen Trefferrang; A lag bereits auf Rang 2738. Dies ist kein Text- oder Indexverlust. Ob der Effekt aus Textansicht, Chunkgrenzen oder Tokenisierung der neuen Darstellung stammt, wurde nicht einzeln isoliert.

## Ressourcen und BM25-Störgrößen

| Größe | A | B |
| --- | --- | --- |
| Indexchunks | 4451 | 4573 |
| Acht ersetzte Dokumente: Chunks | 121 | 243 |
| Gesamtlänge: Mittel / Median / p95 / Max Zeichen | 1138.49 / 1397 / 2162 / 3000 | 1152.68 / 1386 / 2757 / 3001 |
| Indexgröße inkl. Metadaten/Vektoren MiB | 27.02 | 26.85 |
| Import inkl. vollständiger Rückprüfung Sekunden | 10.514 | 7.276 |
| OpenSearch-Prozess CPU Import, Sekunden | 12.600 | 9.180 |
| OpenSearch-Prozess CPU Suche inkl. vollständiger Diagnose, Sekunden | 0.000 | 0.770 |

| Frage | Top50 Wall / took ms A | Top50 Wall / took ms B | lexikalische Matches A → B |
| --- | --- | --- | --- |
| de-1 | 51.30 / 44 | 18.81 / 15 | 3186 → 3302 |
| de-3 | 20.56 / 16 | 20.12 / 16 | 3216 → 3336 |
| de-4 | 14.68 / 11 | 19.71 / 15 | 3198 → 3317 |

Server-Gesamtpeak unbekannt MiB; Client-cgroup-Peak 502.74 MiB. Serverlimits 2 GiB / Heap512 MiB / 2 CPUs; Client512 MiB / 2 CPUs; ubuntu-24.04. RAM-Peaks kumulieren Start und beide Indizes, keine unabhängige Variante-B-Zurechnung.
Neue Repräsentation im ursprünglichen Messlauf: 0.111 s Wall, 0.111 s CPU. Wiederverwendete E7a-Extraktion hat hier keine erneute PDF-Extraktionszeit.
OpenSearch-Heap-Snapshots (MiB, keine Peaks): {'before_A_import': 302.4, 'after_A_import': 149.71, 'after_A_searches': 149.71, 'before_B_import': 149.71, 'after_B_import': 278.24, 'after_B_searches': 275.45}.
OpenSearch-Heap-Snapshots vor/nach beiden Importen/Suchen stehen in node-resources.json; keine behaupteten Server-RSS-Peaks. Phase A separat: Server-cgroup-Peak 1103.20 MiB in resources.json, nicht als B-Messwert übernehmen.
CPU-Werte sind Differenzen zeitlich gerasterter OpenSearch-Prozesszähler einschließlich Hintergrundarbeit. Die 0,000 s bei A-Suche bedeuten unveränderten Zählerstand, keinen nachgewiesenen Nullverbrauch. A und B laufen sequenziell auf derselben Instanz; B kann von JVM-/Cache-Aufwärmung profitieren. Keine belastbare Geschwindigkeitsüberlegenheit aus diesen Einzelmessungen ableiten. Der gemessene Client-cgroup-Peak liegt nahe dem 512-MiB-Limit und umfasst beide Bedingungen.
Indexbytes sind kein reiner Textvergleich: A enthält die alten unbenutzten Vektoren für alle Dokumente, B für die acht neuen Texte keine falschen/neu erzeugten Vektoren. Neue Chunkzahl, Textansicht, Überlappung und Korpusstatistik beeinflussen BM25 gemeinsam. Seitenmetadaten allein sind kein isolierter Faktor. Latenz ist je Frage ein einzelner kalter Top50-Aufruf, keine Laststudie. Interne Lucene-Scoringkandidaten unbekannt; lexikalische Treffermenge und ausgegebene Kandidaten vollständig gemessen.

## 6. Entscheidung zur Produktivpipeline

Registrierte Gewinne bei de-1 @20, de-3 @10, de-3 @20, de-4 @10. Materielle Regressionen bei de-4 @20, de-4 @50. Die Verlust- und Gewinndetails einschließlich aller Einzelfakten bleiben in comparison.json.
Keine Änderung der produktiven Dokumentenpipeline durch diesen Vergleich gerechtfertigt. Nachgewiesene bessere Provenienz oder Extraktionsabdeckung ersetzt keinen überzeugenden Retrievalgewinn ohne Regressionen.
Eine spätere Untersuchung sollte nur nach gesondertem Auftrag verbleibende Kandidaten-/Rankingverluste auf unabhängigen Fragen prüfen und Repräsentationseffekte sauber isolieren. Kein weiterer Versuch, kein Merge und keine Produktivintegration in E7b.

## Dauerhafte Dateien

loss-matrix.json und Phase-A-Metriken bleiben erhalten. comparison.json enthält alle Fragen, Cutoffs, Belegbegriffe, Pflichtfaktgruppen und Änderungen; poppler-gold-matrix.json sämtliche neuen Quell-/Seitenbelege und Ränge. baseline-replay.json und experiment.json enthalten vollständige lexikalische Ranglisten, Top50, DSL, Mapping, Analyzer, Indexstatistik und Latenzen. representation.json, identity-checks-b.json, reference-sha256-b.json und resources-b.json sichern Identität/Ressourcen. release.json verankert vollständige neue Chunks und Exportabbildungen im Release; SHA256SUMS prüft alle kompakten Dateien.

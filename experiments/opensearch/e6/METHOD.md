# E6: vorab registrierter Volltextvergleich

Basis: PR #72 (562a1f43), PR #73 (fb9e9515), deren dauerhaft gesicherte
Ergebnisse unter `../results/`. Keine Produktionsänderung, kein Merge.
Diese Registrierung wird vor dem ersten E6-Goldvergleich separat committed.
Genau ein vollständiger Lauf; Wiederholung nur zur technischen Fehlerbehebung.

## Technische Vorprüfung und Hypothesen

#73 index_mapping.json und results/effective-config.json: `text` und
`heading_path` sind `text` ohne Analyzer-Override; keine eigenen Analysis-Settings.
Damit gilt `standard`: Standardtokenisierung, Lowercase, keine deutschen
Stopwörter, keine deutsche Normalisierung und kein Stemming. Die gespeicherten
Vektoren/knn-Settings werden bei E6 niemals für Suche verwendet.
OpenSearch 3.9.0 enthält `german` nativ (Lucene): standard tokenizer, lowercase,
deutsche Stopwörter, german_normalization, light_german-Stemming; kein Plugin.
Der Runner prüft beide Felder mit `_analyze` sowie Mapping/Defaults, bevor er
Qualität misst. Scheitert deutsche Analyse, wird abgebrochen, kein Ersatzversuch.

SQLite: FTS5 `unicode61 remove_diacritics 2`, kein Stemming; words-any entfernt
eine bestehende deutsch/englische Query-Stopwortliste, OR-Literale mit vorhandenen
Phrase-Regeln; BM25-Gewichte Text 1.0 / heading_path 0.5 und deterministische
Sortierung nach Score, SHA, Sequenz. OpenSearch nutzt best_fields, gleiche
Feldgewichte und OR, keine SQLite-Query-Umschreibung. Diese Unterschiede bleiben.

Chunks enthalten SHA-256 als Dokumentidentität, sequence, text, heading_path,
headings, pages, kinds und Text-/Byteoffsets; Herkunft in captures/document.
Der Runner sichert Strukturstatistik und exakte Chunk-Metadaten ohne neue
Extraktion. `pages` ist eine Chunk-Zuordnung, keine Zeichen-zu-Seite-Abbildung.
Ein Chunk kann mehrere Seiten berühren. Aus diesen Daten lässt sich kein exakter
Seitentext garantieren. D nutzt deshalb Dokumente, keine erfundenen Seiten.
Dokumentfelder sind geordnete Arrays **aller unveränderten Chunktexte**;
keine Behauptung, damit Originaldokumente exakt zu rekonstruieren. Überlappungen,
Auslassungen und wiederholte Überschriften bleiben sichtbar und können TF/Länge
verzerren. Kein Entfernen, Ergänzen oder Neu-Extrahieren von Text.

## Festgelegte Methoden und DSL

Originalfragen de-1, de-3, de-4, Gold v1 (96 bestätigte Stellen), 201 Dokumente,
4451 Chunks, dieselben Release-/Corpus-/Gold-/Scope-/Provenienzprüfungen wie #73.
Keine Goldlabels bei Analyzer, Query, Dokumentauswahl oder Ranking.

A: unverändertes `documents.service.search(mode='words', match='any', limit=50)`.
B: unverändertes #73-Mapping und `{multi_match:{query: ORIGINALFRAGE,
fields:['text','heading_path']}}`, size=50, track_total_hits=true, keine Boosts.
C: exakt dieselbe Query und Mapping wie B, aber `analyzer` und `search_analyzer`
beider Textfelder explizit `german`. B und C importieren dieselben gespeicherten
Vektoren nur zum Erhalt derselben Indexbedingungen; keine Vektorquery.
D: zusätzlicher nativer Dokumentindex (ein Eintrag pro SHA) mit `text` und
`heading_path` als Chunk-Arrays und derselben deutschen Analyse. Dieselbe
multi_match-Query rankt Dokumente nach dokumentweitem BM25. Die ersten 20
Dokumente werden gewählt. Pro Dokument dieselbe C-Query mit bool.filter term
sha256, size=50. Ausgabe: zyklisch erst lokale Passage 1 jedes Dokuments in
Dokumentreihenfolge, dann lokale Passage 2 usw., maximal 50 Chunks. Keine
Scores aus verschiedenen Dokumentfiltern addieren. Das begrenzt Dominanz langer
Dokumente und trennt Dokument- von Passagenranking. Die Budgetentscheidung
(20 Dokumente, maximal 1000 abgerufene Passagen, 50 ausgegeben) ist fest.

Zusätzliche **Diagnostik, keine Suchvarianten**: A liest dieselbe FTS-Rangfolge
ohne Service-Ausgabecutoff aus dem ausschließlich öffentlichen Index; B/C lesen
dieselbe Query mit size=4451; D Dokumentliste size=201. Alle Listen komplett
sichern. A/B/C Dokumentranking ist die erste Erscheinung jedes SHA in ihrer
vollständigen Passagenrangfolge (maximaler Passage-Score), kein Goldfilter.
Die ersten 50 Passagen bleiben die Qualitätsliste; weitere Kandidaten fließen
niemals in Recall@20/@50 ein. D sichert zusätzlich sämtliche lokalen Listen.
Suchaufrufe und diagnostische Mehrkosten werden getrennt gemessen.

## Unveränderte Auswertung ohne erneute Extraktion

Nutze #73s dauerhaft gesicherte Gold-Chunk-Zuordnungen aus comparison.json
(alle relevanten Stellen), dieselben `span_ranks`, `question_metrics` und
`supersession` aus evaluate_gold.py. `measure` wird nicht aufgerufen: diese
Routine würde erneut extrahieren/rechunken. Gold-/Snapshotidentitäten werden
wie bisher geprüft. A/B-Zielmetriken und Top-50 müssen #73 exakt reproduzieren;
bei Abweichungen technische Diagnose, keine nachträgliche Optimierung.
Tabellenaggregation, leniente Primärwerte, strikte Ränge und Pflichtfaktenregeln
bleiben unverändert. Nur die angeforderten Recall-/Faktenmetriken ausgeben;
andere Metriken könnten ohne Relevanz-0-Zeilen unvollständig sein.

Je Methode/Frage: R2 und R>=1 @20/@50, Pflichtfakten@20; Rang jeder relevanten
Stelle (strict/lenient, top50 sowie volle gemessene Liste wo vorhanden).
Dokumente: relevante SHA in Top10/20/50, Anzahl verschiedener Dokumente,
Dokumentrang jeder Goldstelle. Theoretische Verfügbarkeit beim Lesen eines
ganzen Dokuments ausdrücklich von ausgegebener relevanter Passage trennen.
Unbekanntes außerhalb gemessener Listen bleibt null, keine erfundenen Ränge.

Erfolg für C/D nur wenn de-3 R2@20 oder Pflichtfakten@20 gegenüber B steigt,
und bei de-1/de-4 beide Werte mindestens B erreichen. Zusätzlich neue/verlorene
Einheiten ausweisen. Alle Methoden maximal 50 ausgegebene Passagen.
Dokumentgewinne werden separat beurteilt. Drei bekannte Entwicklungsfragen
erlauben weder allgemeine Qualitätsaussagen noch Produktionsfreigabe.

## Ressourcen und Sicherung

ubuntu-24.04, unverändertes digestgebundenes Compose aus #72: ein interner
Single Node 3.9.0, 512 MiB Heap, 2 GiB Server / 512 MiB Client. Keine Ports,
keine externen Modelle/APIs, keine Modellinstallation. Nur Actions lädt Releases
und startet Docker. Standardbibliothek plus bestehende gesperrte Abhängigkeiten.
Reihenfolge A, B, C, D; je Query erster Aufruf, keine Latenzverteilung/Best-of.
Import/Refresh/Rückprüfung separat je Index; primäre Indexbytes, Node-CPU-Deltas,
JVM/Container-RAM-Spitzen und Runner-Stichproben. Kumulierte Peaks sind nicht
einzelnen Methoden zuzurechnen; C/D profitieren möglicherweise von warmem JVM.
track_total_hits misst Treffer, nicht exakte Lucene-bewertete Kandidaten; diese
bleiben unbekannt. D gelesene lokale Kandidaten werden exakt gezählt.
DSL, effektive Analyzer/Settings, Ranglisten, Metriken, Ressourcen, Identitäten
und SHA256SUMS dauerhaft im PR-Branch. Keine weiteren Experimente nach Abschluss.

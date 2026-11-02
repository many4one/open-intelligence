# Phase C – Architektur-Audit: Original → Antwort

Geprüft wurde der tatsächliche Weg auf `main` (7ae36fc) und in den Experimentzweigen:
Original → Extraktion → Dokumentstruktur → Chunking → Index → Frage → Dokument-/Passagenauswahl →
Belegaggregation → Antwort → Quellenprüfung. Grundlage sind der Code (`documents/`, `reports/`,
`ai/`), die Experimentberichte E1–E9a und die archivierten E8a-Ausgaben (Release
`e8a-doc-search-dc8ccd004587`, SHA-256 geprüft).

## 1. Der konzeptionelle Fehler liegt vor dem Ranking

Die Pipeline zerlegt Dokumente in Textfenster (1.500 Zielzeichen, höchstens 3.000; in E7b/E8a
Poppler-Layout-Fenster bis 3.001 Zeichen) und behandelt das Fenster als Einheit von Suche,
Ranking, Ausgabe und Beleg. Die Forschungsfragen verlangen aber Aussagen, die aus mehreren
Textelementen bestehen: Zahl + Stichtag-Satz + Gegenstand (G1–G4, G13–G15, G32),
Tabellenzelle + Caption + Spaltenkopf + Einleitungssatz (alle 37 Tabellenstellen), Zahl + vier
Vorbehalte (G19, G55–G58). Das Fenster enthält diese Elemente zufällig oder nicht; die
Fenstergrenze entscheidet, was auffindbar ist (E7b: fünf Goldzitate über Chunkgrenzen
geteilt; nach Reparatur verbessert sich eine Stelle, vier bleiben hinter Rang 50).

Zweitens kennt die Repräsentation die Struktur einer Drucksache nicht: Fragetext und
Antworttext, laufende Kopfzeilen, Fussnoten, Tabellen mit Caption, Vorbemerkung der
Fragesteller gegen Vorbemerkung der Bundesregierung. Alle 4.451 produktiven Chunks haben leere
Seiten, nur 42 einen Überschriftenpfad (E6, Abschnitt 3). Die E7b-Chunks haben Seiten, aber
keine Überschriften.

Drittens ist das Rankingsignal falsch: Die Originalfrage wird als BM25-Query über
Fenstertext gestellt. Fragetexte in Drucksachen wiederholen genau die Wörter der Forschungsfrage
(„Cum-Cum“, „Bundesregierung“, „Kenntnis“, „zurückgefordert“) und werden deshalb hoch
bewertet. Die archivierte E8a-A0-Ausgabe zeigt es:

| Frage | Rang | Dokument / Seite | Inhalt der Passage (Anfang) |
| --- | ---: | --- | --- |
| de-1 | 1 | 21/7322 S. 4 | Rest eines Fragetexts + „Rückstellungen in Höhe von 638 Mio. Euro“ |
| de-1 | 2 | 21/915 S. 13 | IT-Plattform des BZSt |
| de-1 | 6 | 21/915 S. 3 | Tabellenfragment `21 2011 19 2012 …` ohne Caption |
| de-1 | 9, 13, 14, 15 | 20/14011 S. 2, 21/915 S. 16 und 10, 20/14669 S. 4 | Passagen, die mit der laufenden Kopfzeile „Drucksache … Wahlperiode“ beginnen |
| de-3 | 1 | 21/7322 S. 1 | Vorbemerkung der Fragesteller |
| de-3 | 3, 4 | 20/14669 S. 12, 15 | Fragetexte der Grossen Anfrage (E-Mail-Löschung, Kontakte) |
| de-4 | 1 | 21/915 S. 2 | Vorbemerkung der Fragesteller (IAZ) |
| de-4 | 3 | 21/915 S. 5–6 | Tabellenfragment „Institut 9 … Institut 11“ |

Unter den ersten 20 Passagen für de-1 sind nach meiner Durchsicht neun Fragetext-, Kopfzeilen-
oder URL-Fragmente. Das ist kein Parametrierungsfehler von BM25, sondern die Folge, dass
Einheit und Signal nicht zur Aufgabe passen. Deutsche Analyse (E6: C/D), Hybrid mit
Qwen3-Embeddings (#73: de-1 besser, de-3 unverändert leer), native Hybrid-RRF (#73:
schlechter), Teilfragen (E3: negativ), Dokument-zuerst mit lokaler Suche (E4, E6-D: negativ),
Poppler-Repräsentation (E7b: gemischt), hierarchische Regionen (E8a: No-Go) – alle Varianten
bewegen sich innerhalb dieses Rahmens und verschieben einzelne Seitenränge.

E9a bestätigt den Befund von der anderen Seite: Mit Goldkenntnis genügen 15–17 Passagen, um
alle Goldstellen abzudecken. Die Repräsentation enthält also alles; das Problem ist nicht das
Budget von 20, sondern dass ohne Goldkenntnis kein lexikalischer Scorer die richtigen 17 aus
243 wählt – und dass bei 61 Seiten die Auswahl als Problem gar nicht existieren müsste.

## 2. Befund je Stufe

| Stufe | Befund | Schwere |
| --- | --- | --- |
| Beschaffung, Originalspeicher, Provenienz | funktioniert: Originale mit SHA-256, Quellbedingungen, Scopes; E7a hat gezeigt, dass der eingefrorene Store 0/8 PDFs enthielt und nur DIP-Textfassungen – die Beschaffung der amtlichen PDFs war nachzuholen, ist aber jetzt im Adapter abgebildet | gering |
| Extraktion | DIP-Text und Poppler-Text enthalten 96/96 Goldstellen (E7a). Docling-Standardserialisierung verliert Tabellenwortlaut (52/96), native Docling-Tabellen enthalten sie (37/37), Fusszeilen fehlen, Mehrseiten-Provenienz wird auf eine Seite reduziert. Keine Stufe erkennt Frage/Antwort, Caption, Kopfzeile | mittel: Text da, Struktur nicht |
| Dokumentstruktur | nicht modelliert; `heading_path` praktisch leer; Seiten nur in E7b/E8a | **hoch** |
| Chunking | feste Zeichenfenster; Tabellen werden geteilt, Caption getrennt, Stichtag-Sätze abgetrennt | **hoch** (Einheit falsch) |
| Index/Ranking | BM25 über Frage-Wortlaut; Fragetexte und Kopfzeilen dominieren; Embeddings helfen punktuell | **hoch** (Signal falsch) |
| Kontextbildung | 20 × 3.000 Zeichen disjunkte Fragmente, ohne Dokumentreihenfolge; das Modell kann Stichtag und Caption nicht zuordnen | **hoch** |
| Antworterzeugung (`reports/pipeline.py`) | solide konstruiert: Aussagen mit Zitat, deterministische Zitatprüfung, Stützungsurteil, Termprüfung, blockweise Freigabe, Quarantäne; aber nur je Passage, mit `PASSAGE_CHARS` 2.800 und 4 Passagen je Aufruf | gering (Eingabe ist das Problem) |
| Quellenprüfung (`ai/evidence.py`) | deterministisch, byte-genau für HTML/XML/Text, Äquivalenzregeln; für PDF nur gegen extrahierten Text (`found_in_document_extraction`) | gering; Seitenlokalisierung für PDF fehlt |
| Evaluation | misst Passagenrecall gegen Textstellen; keine Antwortbewertung; Pflichtgruppen als ODER-Alternativen; Tabellenzellen als Stellen | **hoch** ([Phase A](A-goldstandard-v1-pruefung.md)) |

**Hauptproblem:** die Kombination aus falscher Einheit (Fenster statt Aussage/Abschnitt/
Dokument), falschem Signal (Frage-Wortlaut als BM25-Query über strukturlose Fenster) und einer
Evaluation, die genau diese Einheit belohnt. Extraktion ist sekundär, Antworterzeugung und
Quellenprüfung sind brauchbar.

## 3. Architekturvarianten

### A. Klassisches Chunk-Retrieval (Ist-Zustand)

Grundsätzliche Grenze: Eine Aussage, die aus Zahl, Stichtag-Satz und Caption besteht, kann ein
Fenster-Scorer nur finden, wenn das Fenster alle drei enthält; die Fenstergrenze ist eine
Zufallsvariable der Zeichenzählung. Für Namen, Kennungen und seltene Begriffe bleibt BM25
stark (das zeigt auch OpenAleph), für natürlichsprachliche Sachfragen über amtliche
Antworten ist es strukturell ungeeignet. Empfehlung: **nicht als Belegauswahl, nur als
Kandidatenquelle auf Dokumentebene.**

### B. Dokumentzentrierte Recherche

Zuerst relevante Dokumente (Metadaten: Titel, Typ, Datum, Urheber, Vorgangsbezug; plus
Dokument-BM25 und optional Dokument-Embedding), dann liest ein Sprachmodell das ganze Dokument
oder grosse Abschnitte. Bundestagsdrucksachen haben 2–20 Seiten (hier), selten mehr als 100;
der Bestand von 61 Seiten passt vollständig in ein Modellfenster (≈ 55.000 Tokens). Das Modell
sieht Frage und Antwort, Caption und Zelle, Stichtag und Zahl zusammen – genau das, was die
Klasse-B- und -D-Stellen brauchen. Grenze: Kosten und Latenz pro Dokument (siehe Phase E);
bei tausenden Dokumenten braucht B eine Vorauswahl (A auf Dokumentebene). Empirisch belegbar
durch Phase B (B1/B2a gegen B2b).

### C. Hierarchische Recherche

Dokument → Abschnitt (in Drucksachen: nummerierte Frage mit Antwort, Vorbemerkungen; in
Urteilen: Gliederung; allgemein: Überschriften) → Tabelle mit Caption → Absatz. E8a hat eine
konservative Variante mit lexikalischem Ranking versucht und verloren; das widerlegt nicht
die Hierarchie, sondern zeigt, dass ein lexikalischer Regionen-Scorer dieselben Fragetext-
Artefakte bevorzugt. Als **Struktur für Belege und Lokalisierung** (Seite, Abschnitt, Tabelle)
ist C notwendig; als Rankingmechanismus allein nicht hinreichend. Prüfbar über Bedingung B2c
(ganze Seiten bei gleichem Budget).

### D. Strukturierte Aussagen und Beleggraph

Das Lesen eines Dokuments (B) erzeugt Aussagen: Subjekt und Entitäten, Sachverhalt, Betrag,
Einheit, Zeitraum/Stichtag, Sprecherstatus, Datenbasis, Vorbehalte, Originalstelle (Dokument,
Seite, Zitat, Byteoffsets wo möglich), Beziehungen (ersetzt, widerspricht, gleiche Angabe in
anderem Dokument). Das ist exakt das Format des Aussagenkatalogs v2, und es löst drei Probleme
zugleich: Rückfragen werden zur Suche über Aussagen statt über Fenster; Widersprüche (54/55
Banken, drei Sektorverteilungen) und Zeitstände (205 → 226,7 Mio.) werden explizit; die
Antwort zitiert Aussagen, deren Zitate deterministisch geprüft sind. Risiko: Die Aussage ist
Modellinterpretation. Sie darf nie den Status einer Tatsache erhalten; Zitatprüfung,
semantische Stützung und Bestätigung bleiben drei getrennte, sichtbare Prüfungen (AGENTS.md).
Der bestehende Graph (`graph/store.py`, Assertions je Quelle) und `ai/evidence.py` sind dafür
gebaut.

### E. Kombination (Empfehlung)

```
Frage ──► Dokumentauswahl (Metadaten + Dokument-BM25/-Embedding, Budget)   [A auf Dokumentebene]
        ──► Dokumentlektüre je Dokument durch das Modell, Seiten/Abschnitte als Kontext   [B + C]
              └─► Aussagen mit Zitat, Seite, Sprecher, Stichtag, Vorbehalten   [D]
                    └─► deterministische Zitatprüfung je Aussage (Seitentext, Original-Bytes wo möglich)
        ──► Antwortsynthese nur aus geprüften Aussagen, mit Aussagen-IDs als Zitaten
              └─► Freigabe blockweise (Zahlen, Namen, Zitate), Prüfstand je Aussage sichtbar
        ──► Aussagenspeicher: Rückfragen suchen in Aussagen und Zitaten, nicht in Fenstern
```

Das interne Arbeitsbudget (wie viele Dokumente das Modell liest) ist entkoppelt von der
Ausgabe (wie viele Belege der Nutzer sieht). Die Begrenzung auf 20 Passagen war eine
Verwechslung dieser beiden Grössen.

## 4. Vergleich der Varianten

| Kriterium | A Chunk-Retrieval | B dokumentzentriert | C hierarchisch | D Aussagen/Graph | E Kombination |
| --- | --- | --- | --- | --- | --- |
| Qualität/Vollständigkeit | nachgewiesen unzureichend (R2@20 de-1 10/26, de-3 3/12) | erwartet hoch; Phase B misst es | abhängig vom Scorer; als Struktur nötig | abhängig von B; macht Vollständigkeit prüfbar | hoch, messbar je Stufe |
| Quellenzuverlässigkeit | Zitat in Passage, Seite in E7b/E8a | Zitat je Aussage, Seite, Original | Seite/Abschnitt | Zitat + Byteoffsets + Status | wie D |
| Tabellenverständnis | nein (Zelle ohne Caption) | ja, wenn Seitentext die Tabelle hält; Docling-native Tabellen als Zusatz | Caption als Knoten | Zelle wird Aussage mit Caption/Spalte | ja |
| Skalierung auf grosse Bestände | gut (Index) | nur mit Vorauswahl; linear in gelesenen Dokumenten | gut für Lokalisierung | Speicher wächst mit Aussagen; Suche darüber günstig | gut: A wählt, B/D lesen, D beantwortet Rückfragen |
| Rechenbedarf/Modellkosten | gering | je Dokument 0,01–0,20 USD (API) oder GPU-Zeit | gering | wie B einmalig je Dokument | B-Kosten einmal je Dokument, danach günstig |
| lokale Ausführbarkeit | ja | ja mit lokalem Modell ≥ 32k Kontext; Qualität zu messen | ja | ja | ja; API nur als Referenz |
| Wiederverwendbarkeit (andere Felder) | hoch, aber falsche Einheit bleibt | hoch, dokumenttypunabhängig | Abschnittserkennung je Dokumenttyp generisch (Überschriften, Captions) | hoch; Schema generisch | hoch |
| Komplexität/Wartung | gering, aber sackgassig | gering | mittel | mittel | mittel |

## 5. OpenAleph als Vergleich

Die belegte Analyse ([PR #78](https://github.com/many4one/open-intelligence/pull/78),
statische Codeanalyse) zeigt: OpenAleph organisiert Recherche um FollowTheMoney-Entitäten;
Dokumente und Seiten sind Entitäten in getrennten Elasticsearch-Buckets; Suche ist
lexikalisch (BM25, typisierte Felder, Namens- und Kennungspfade, Highlighting); es gibt keine
Passagenstruktur, kein Embedding-Retrieval, kein Passage-Re-Ranking, keine Modelllektüre und
keinen Byteoffset-Verifier. Übertragbar ist die Trennung von massgeblichem Speicher und
Suchprojektion, der eigene Dokument-Suchraum und die Entitäten-/Kennungssuche. Nicht
übertragbar ist eine Lösung für unser Problem: OpenAleph beantwortet keine Sachfragen über
Dokumentinhalte; es findet Dokumente und Seiten, die ein Mensch liest. Genau diese
Arbeitsteilung – Suchmaschine für Dokumente, Lektüre für Inhalte – ist die Variante B mit dem
Modell als Leser. Ein Wechsel von OpenSearch zu Elasticsearch ändert daran nichts (E6,
Abschnitt 6, kommt zum selben Schluss).

## 6. Was behalten, was aufgeben

**Behalten:** Originalspeicher und Scopes (`data/`), Konnektoren (`acquisition/`),
Provenienz- und Zitatprüfung (`ai/evidence.py`, `ai/document.py`), Modelladapter
(`ai/model.py`), Report-Freigabe (`reports/pipeline.py`: Zahlen-, Term-, Zitatprüfung,
Quarantäne, Prüfstand je Aussage), Graph mit Assertions je Quelle (`graph/`), die
Experimentdisziplin (Registrierung vor Messung, SHA-gebundene Releases, Actions).

**Ändern:** Extraktion um einen seiten- und strukturbewussten PDF-Pfad erweitern (Poppler
Seitentexte mit Seitenoffsets als Standard, Docling-native Tabellen als Ergänzung);
Dokumentauswahl auf Dokumentebene; Lektüre durch das Modell je Dokument/Abschnitt;
Aussagenspeicher; Evaluation auf Aussagen- und Antwortebene.

**Aufgeben:** das 3.000-Zeichen-Fenster als Belegeinheit; BM25 über Frage-Wortlaut als
Belegauswahl; das Top-20-Passagenbudget als Produktgrenze; Passagenrecall als
Hauptkennzahl.

# E7b: vorab fixierte Verlustdiagnose und ein bedingter Vergleich

Ausgangspunkt main 7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0. Dieser Text
wird vor dem ersten E7b-Gold-Retrievallauf separat committed. Keine nachträgliche
Optimierung. Phase A zuerst; Phase B nur nach dokumentiertem Gate. Kein Merge.

## Identität und unveränderte Baseline

Korpus 201 Dokumente/4451 Chunks; Qwen-Release eval-baseline-qwen-2026-10-29,
SQLite SHA-256 980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5.
Korpus corpus-2026-10-26 und bestehende Release-/Corpus-/Scope-/Provenienzprüfungen.
Gold-MANIFEST SHA-256 57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446,
96 bestätigte IDs, 101 Frage-Stellen-Paare; identische Originalfragen de-1/3/4.
G4/G14 sind zusätzlich als gleicher Dokument/Wortlaut kenntlich zu machen.

Referenzcode #73 fb9e9515631d644e94927ed23387451562f6d75c und E6
930111967d0fe8f1e01ca37b0fa7068bb08b2b87 werden in Actions unverändert restauriert.
Import: originale quality_opensearch.import_all, Batch 32, alle Metadaten und
gespeicherten Vektoren bytegleich rückprüfen; keine Vektorsuche/-berechnung.
Offizielles OpenSearch 3.9.0 mit unverändertem Basisimage-Digest
sha256:3b55f6b6249cfdb92b52ee59adc8a266203ba9ef9f5d82544fad6f1af2f3609e,
ein Shard, keine Replikate, 512 MiB Heap/2 GiB Server, Client 512 MiB.
Originales Mapping, standard-Analyzer, keine neuen Felder/Boosts/Sortierung.
Query: multi_match(query=Originalfrage, fields=[text,heading_path]), size=50,
track_total_hits=true. Zusätzlich dieselbe Query mit size=Indexchunkzahl für
vollständige Diagnostikränge; keine Treffer daraus in Top50 einschleusen.
Top50-IDs und Scores müssen E6 reproduzieren, ebenso #73-IDs und Zielmetriken
@20/@50. Bei Abweichung Phase B BLOCKED, kein scheinbar vergleichbarer Ersatz.

## Phase A: 96 Stellen, vollständige und teilweise Belege getrennt

Alle DIP-Originale über bestehenden OriginalStore mit aktuellen Berechtigungen
lesen und gegen die eingefrorenen SHA prüfen. Keine Extraktion/Rechunkung.
Bestehende find_all/covering/span_ranks/question_metrics und Zahlen-/Captionregeln
verwenden. Exakte L0-, normalisierte L1–L3-, Fragment- und Tabellenbefunde getrennt.
Vollständiger Einzelchunknachweis erfordert den ganzen Zitatwortlaut; globale
Caption-/Fensterzuordnung bleibt maßgeblich. Fragmenttreffer sind keine Belege.

Je Stelle: Quelle, alle Chunk-Runs, vollständige Einzelchunks, unterbrochene/
fehlende Darstellung, tatsächliche SQLite-FTS- und OpenSearch-Indexmitgliedschaft,
Seiten/Abschnitte/Offsets/Originalreferenzen mit Messgrenzen. Ein vorhandener
Offset allein beweist keine gültige Position in einem nicht gesicherten Export.
Je Frage: voller lexikalischer Rang jedes beteiligten Chunks, erster lenienter
Rang, erster vollständig gelieferter Run (strict), vollständiger Einzelchunkrang,
Pflichtfaktzuordnung und erster nachgewiesener Verlustpunkt pro Belegbegriff.
Ursachen: Quelle fehlt; Chunkdarstellung fehlt; Chunkgrenze teilt Zitat;
Index fehlt; kein lexikalischer Treffer vor Top50; Top50-Cutoff; Rang21–50/
Top20-Auswahl; vollständig gefunden. Metadatenmangel wird nicht ohne Nachweis
als Ursache des BM25-Rangs behauptet. Ungeklärtes bleibt unknown.

Legacy-leniente Metriken werden exakt zur Reproduktion ausgewiesen. Primäre
vollständige Evidenz zählt erst, wenn alle Chunks eines vollständigen Matches
geliefert sind. Vollständige Einzelchunkmetrik zusätzlich; fehlende Teile zählen
niemals als vollständiger Treffer. Tabellenaggregation/Pflichtfakten bleiben
question_metrics unverändert, mit jeweils entsprechendem vollständigem Rang.

## Gate vor Phase B

Phase-A-Resultate müssen committed sein. Baseline exakt; alle acht E7a-PDFs und
deren vollständige Exporte gegen E7a-Release-SHA verifiziert; keine schwerwiegende
ungeklärte Provenienz. Technischer Ansatz nur, wenn mindestens eine in der Quelle
vorhandene vollständige Goldstelle nachweisbar über bestehende Chunks geteilt ist.
Fehlende Seiten allein wären kein kausaler BM25-Verbesserungsnachweis.

## Phase B: genau eine neue Repräsentation

Nur E7a-Release e7a-pdf-extraction-41468708703, vollständige PDF-Originale und
gehashte Poppler-A-Exporte (kein erneuter Download bei DIP, keine Modelle).
Layout ist die primäre Text-/Seitenreferenz. Alle anderen 193 Dokumente samt
alten Chunk-IDs und Metadaten/Vektoren bleiben bytegleich. Acht alte DIP-
Chunkmengen vollständig ersetzen; keine alten/neuen Duplikate. Logische
Dokumentidentität verbindet die alten DIP-SHA mit den tatsächlichen PDF-SHA;
beide Indizes müssen exakt dieselben 201 logischen Dokumente enthalten.

Eine feste Repräsentation enthält je PDF:
1. Layout-Einzelseitenfenster, Ziel/Maximum 1500 Zeichen, 300 Zeichen Überlappung.
   Grenzen bevorzugen den letzten Absatz-/Zeilen-/Wortumbruch in der zweiten
   Fensterhälfte, sonst feste Zeichengrenze. Alles bleibt als exakte Export-Slices.
2. Für **jeden** benachbarten Seitenübergang eine Brücke aus den letzten 1500
   und ersten 1500 Zeichen der bereits gesicherten Lesereihenfolge (maximal 3001
   mit Formfeed). Nur dort nach dem unveränderten strengen E7a-Randnachweis
   identified=true belegte Artefaktbereiche entfernen; Quelle/entfernte Bereiche
   und Beweise vollständig behalten. Einmalige Fußnoten/ungeklärte Ränder niemals
   löschen. Keine Goldzitate, Fragen oder Trefferwerte im Fensteralgorithmus.

Layoutfenster erhalten alle Seitenkopf-/Fußnoten-/Tabelleninhalte. Brücken und
Layoutfenster sind Bestandteile derselben vorab fixierten Repräsentation, keine
zusätzlichen Suchvarianten. Ein Seitenwechsel verursacht keine bloße Trennung
in isolierte Seitenindizes; lange Zitate bleiben gegebenenfalls Mehrchunkbelege.
Stabile experimentelle IDs aus PDF-SHA, Methodenhash, Export/Spans und Texthash.
Echte Seiten aus Formfeeds/Original-Exportzuordnung; Mehrseitenbereiche bewahren.
Positionen ausschließlich in benannten Extraktionsexporten, bei bereinigten
Brücken zusätzlich exakte Abbildung auf rohe Exportbereiche. Keine PDF-Byte-
offsets/Abschnittshierarchien erfinden; heading_path bleibt für neue Chunks leer.
Keine neuen Vektoren erzeugen oder alten Vektoren falschen neuen Texten zuordnen.
Unbenutzte Vektorfelder bleiben im gleichen Mapping; ihr geringerer Speicheranteil
bei B wird bei der Größenmessung ausdrücklich als Störgröße ausgewiesen.

Abfrage/Analyzer/Feldgewichte/Ranking/Top50 exakt wie A. Vor B-Goldauswertung
Dokumentidentität, Austausch aller acht Altbestände, 193 unveränderte Bestände,
Textrückprüfung und sämtliche Seiten-/Span-Abbildungen prüfen. Vollständige
Ranglisten sichern. Neue Chunkzahlen, Längenverteilungen und Indexstatistiken
ausweisen: auch diese Änderungen beeinflussen BM25, nicht nur Seitenwissen.

## Metriken, Entscheidung und Ressourcen

Relevanz2, Relevanz>=1 und Pflichtfakten @10/@20/@50 für Legacy-lenient,
vollständigen Belegsatz und Einzelchunk; dieselben Gold-Metrikfunktionen.
Dokumentabdeckung @10/@20/@50 separat (erste logische Dokumenterscheinung in
voller Chunkrangliste), kein Dokumentfund als Passage zählen. Neue/verlorene
Goldstellen und Fakten pro Frage; Repräsentations-/Kandidaten-/Rankingverluste.
Überzeugend nur bei mindestens einer zusätzlichen vollständigen R2-Einheit oder
einem Pflichtfakt @10/@20 und **keiner** R2-/Pflichtfaktenregression bei irgendeiner
Frage/Cutoff 10/20/50 im vollständigen Belegbegriff. Einzelchunkbefunde müssen
den Gewinn tatsächlich stützen; Extraktionsabdeckung allein genügt nicht.

CPU/Walltime, Indexbytes, kumulierte RAM-Peaks mit Grenzen und Suchzeiten je
Frage messen. Kumulative Peaks nicht einzelnen Varianten zuschreiben. Nur
Actions lädt/rekonstruiert/verarbeitet/startet Container; keine externen KI-APIs,
Modelle, produktiven Änderungen. Je Phase ein regulärer Lauf; technische
Reparaturen möglichst mit bestehenden Ergebnissen statt vollständiger Wiederholung.
Kompakte Matrix/Metriken/Ranglisten/Checksums dauerhaft im Branch, große
vollständige experimentelle Chunks/Exports in eigenem digestgebundenem Release.
Nach Ergebnisbericht stoppen, keine Integration und kein Merge.

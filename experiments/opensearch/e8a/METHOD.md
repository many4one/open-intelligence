# E8a – vor der Goldauswertung registrierte Methode

## Geltung und Freeze

Ausgangspunkt main `7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0`.
Genau A0 und eine A1-Variante, drei unveränderte Fragen de-1, de-3, de-4.
Dieses Dokument und alle Implementierungen werden zusammen in einem separaten
Methoden-Commit eingefroren, nachdem ausschließlich synthetische Fixtures geprüft
wurden. REGISTRATION.json nennt anschließend diesen Commit und die Dateihashes.
Der Actions-Lauf prüft den unveränderten Methodenbaum und unveränderte Produktiv-,
Gold- und bisherige Experimentdateien. Kein Merge, keine Produktivintegration.
Die vom Auftrag geforderte Experimentregistrierung und Ergebnisablage ist eine
ausdrückliche Ausnahme zur allgemeinen AGENTS.md-Regel gegen Forschungsprotokolle.

## Eingaben und Provenienz

Nur die acht bereits gesicherten offiziellen Original-PDFs, zusammen 61 Seiten.
E7a Release `e7a-pdf-extraction-41468708703`, E7b Release
`e7b-retrieval-provenance-41488226839`. Alle Archive und Manifeste werden nur in
Actions geladen und vor Entpackung gegen die festen SHA-256 in common.py geprüft.
Zusätzliche Einzel-PDF-, Export-, Text-, Repräsentations- und Rechteprüfungen.
Originale unverändert; keine DIP-Downloads, Modelle, Embeddings oder externen APIs.
E7a-Codeprovenienz `5a3ebc39d9b105bc6282dc5077ac3233b78b0215`,
E7b `0afb5e46cfd5020c3babb839a3a5958fde65483e`, ursprüngliches Mapping
`fb9e9515631d644e94927ed23387451562f6d75c` werden unverändert restauriert.

Die Suchcontainer sehen nur common.py, hierarchy.py, search.py, den zugelassenen
Quellbestand und Fragen als {id, question}. Keine Goldlabels, Zitate, Positionen,
Pflichtfakten, Bewertungsdateien oder Evaluator-Mounts. Gold v1 darf erst der
getrennte Host-Evaluator nach dauerhaft gesicherten Suchausgaben öffnen.
Gold-MANIFEST SHA-256:
`57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446`.

## Gemeinsame technische Bedingungen

OpenSearch 3.9.0 mit gleichem Image-Digest wie E7b, ein Shard, null Replikate,
Standard-Analyzer, 512 MiB Heap, 2 GiB Server-/512 MiB Client-Limit, jeweils 2 CPUs.
Mapping aus #73 einschließlich unbenutztem Vektorfeld Dimension 1024 unverändert.
Importbatch 32, vollständige _source-Rückprüfung. Kein Vektorimport/-suchlauf.
Die Suchindizes enthalten ausschließlich den bekannten Acht-PDF-Bestand.
Damit ändern sich gegenüber E7b im 201-Dokument-Korpus die IDF-Statistiken;
historische E7b-Werte sind keine E8a-Kontrollgruppe.

Für beide Verfahren höchstens **3000 Unicode-Zeichen pro Treffer**, einschließlich
mit ausgegebenem Überschriften-/Tabellenkontext und eingefügten Trenn-Newlines.
Maximal 20 Passagen Hauptauswertung und 50 Diagnose. Eine Top20-Liste ist exakt
das Präfix derselben Top50-Liste. Keine ganzen Dokumente, keine Ausgabe aller
Seiten. Interne vollständige Diagnoseränge sind keine ausgegebenen Belege.

Gemeinsame Ausgabededuplikation nach Ranking: innerhalb desselben Dokuments
NFKC/casefold-Wortfolgen als 5-Wort-Shingles, Schnittmenge geteilt durch kleinere
Shinglemenge >=0,90 bedeutet nahezu identisch. Ersten Treffer behalten und
unterdrückte ID mit Verweis protokollieren. Andere Überlappungen sowie mehrere
Treffer desselben Dokuments bleiben erlaubt und werden explizit verlinkt.
Es wird in Rangreihenfolge bis 50 verschiedener Passagen aufgefüllt.

## A0 – Kontrolle

E7b `new-records.jsonl` unverändert aus dem gehashten Poppler-Release importieren;
keine Rechunkung, Feldänderung oder Erweiterung. Gleiche multi_match-Abfrage:
Originalfrage in fields=[text,heading_path], Standardgewichte/-Suchparameter,
track_total_hits=true. Rohes BM25-Ranking ohne neue Sortierung. Der volle
Suchabruf dient Diagnostik und gemeinsamer Duplikatunterdrückung; er verändert
keinen Score. Ausgabe behält unveränderte Chunk-ID und Quellreferenzen.
E7b-Brücken können 3001 Zeichen enthalten: ausschließlich die Ausgabeschicht
kürzt rechts auf 3000 Zeichen, passt den belegten Exportlokator entsprechend an
und markiert die Kürzung. Keine Rückauffüllung durch Nachbartext in A0.

## A1 – eine hierarchische deterministische Variante

1. Grobe Regionen aus vollständigen Layout-PDF-Seiten bilden. Zusätzlich nur
   konservativ erkennbare nummerierte kurze Überschriften oder explizite
   Table/Tabelle/Tableau-Captions als Abschnittsanfang anerkennen: maximal drei
   Zeilen/160 Zeichen, erste Zeile nummeriert und <=110 folgende Zeichen,
   kein abschließendes Fragezeichen oder Semikolon. Abschnitt reicht bis zur
   nächsten solchen Überschrift; höchstens zwei PDF-Seiten. Unsichere Abschnitte
   werden nicht behauptet. Seitensuche bleibt vollständig vorhanden.
2. Dieselbe lexikalische multi_match-Abfrage über Regionen. Global die ersten
   **24** Regionen wählen, nach BM25 absteigend, Gleichstand lexikalische ID.
   Keine gold-/fragebezogenen Regeln oder Query-Erweiterungen.
3. Feine Passagen ausschließlich auf Seiten der gewählten Regionen durchsuchen.
   Vorher frageunabhängig für beide gesicherten Poppler-Lesereihenfolgen Layout
   und reading_bridge Fenster erzeugen: Body maximal **2400** Zeichen,
   Überlappung **600**. Ende bevorzugt letzter Absatz-, Zeilen-, Wortumbruch in
   der zweiten Fensterhälfte, sonst Zeichengrenze. Benachbarte Absätze bleiben
   im Fenster verbunden. Tabellenzeilen werden durch Zeilenpräferenz erhalten,
   zu lange Tabellen werden nicht als vollständige Tabelle behauptet.
4. Kontext maximal **599** Zeichen: letzte zuverlässig erkannte Überschrift auf
   derselben Seite vor Fensteranfang, sonst letzter vorangehender Absatzblock
   ab Seitenanfang. Kontext und Body als getrennte exakte Quellstücke, mit einem
   Trenn-Newline. Das nimmt Tabellenintroduktionen/Spaltenkopfkontext mit, soweit
   die allgemeinen Textregeln ihn erfassen; keine spezialisierten Tabellenparser.
5. Für jeden benachbarten Seitenübergang in beiden Lesereihenfolgen eine Brücke:
   letzte 1200 Zeichen links, erste 1200 rechts, inklusive Formfeed auf maximal
   2400 Bodyzeichen begrenzt; gleicher Kontextmechanismus. Die im E7b-Export
   dokumentierten entfernten Seitenartefakte bleiben mit Rohabbildung erhalten.
   Keine neuen Löschungen. Tatsächliche PDF-Seiten aus den gesicherten Segmenten.
6. Fine-BM25 nur über zugelassene Kandidaten, Originalfrage, gleiche Textfelder.
   Globaler Score = Fine-BM25 / maximaler Fine-BM25 + **0,20** mal maximaler
   normalisierter BM25 einer gewählten überlappenden Region desselben Dokuments.
   Normalisierung jeweils auf das Frage-Maximum; keine Treffer => leere Liste.
   Gleichstand lexikalische Passagen-ID. Danach gemeinsame Deduplikation.

Parameter und Reihenfolge sind abschließend. Keine weitere Variante,
Goldoptimierung, LLM-, Embedding- oder semantische Reranker-Nutzung.
Alle Passagen liefern Dokumentnummer, PDF-SHA, URL, 1-basierte PDF-Seiten und
Unicode-Intervalle im benannten SHA-256-gehashten Export. Bereinigte Lesefassung
zusätzlich mit jedem zugehörigen rohen Exportintervall. PDF-Byteoffsets sind null.

## Getrennte Auswertung nach dem Freeze

Unverändert Gold v1: 96 bestätigte Stellen und 101 Stellen-Frage-Paare.
Vollständiger Beleg zählt nur, wenn der unveränderte Matcher find_all die ganze
Goldpassage in einem tatsächlich ausgegebenen Treffer findet und ein einzelnes
Quellstück die vollständige disambiguierte Quellstelle abdeckt. Keine künstliche
Zusammenfügung über Lücken oder über verschiedene Ausgabetreffer. Bei Tabellen
muss die Caption im ausgegebenen Treffer vorhanden und der Zellenwortlaut im
Quellbestand nach der unveränderten Caption-/Fensterregel zugeordnet sein.
Teilpassagen zählen nicht als vollständiger Beleg.

Primär `evaluate_gold.question_metrics`, gleiche Relevanz-Präzedenz,
Tabelleneinheiten (doc_id,table_id), Fact-IDs und Pflichtgruppen-Alternativen:
R2, R>=1, vollständig erfüllte Pflichtfaktgruppen @10/@20/@50.
Keine Einzelzelle als unabhängige Einheit zählen; Stelle-Frage-Paare bleiben als
solche sichtbar. Ergänzend @20/@50: vollständige Tabellen (alle relevanten
Goldzellen dieser Tabelle in den gelieferten vollständigen Passagen), korrekte
Dokument-/PDF-Seitenlokalisierung pro belegtem Ausgabetreffer und verschiedene
tatsächlich durch vollständige relevante Passagen belegte Quelldokumente.
Seiten-/Dokumentverfügbarkeit ist ausschließlich separat auszuweisen.

Pro Stelle/Frage: Quellvorkommen in beiden Exporten, vollständige erzeugte
Passagen, Bereichszulassung, lexikalische Kandidaten, Duplikatunterdrückung,
vollständiger globaler Rang und tatsächliche Ausgabe @10/@20/@50.
Erster nachgewiesener Verlustpunkt: Quelle, vollständige Kandidatenbildung,
Bereichsfilter, lexikalische Suche, Deduplikation, Rang>50/Rang21–50,
unvollständige Ausgabe oder falsche Lokalisierung. Mehrere Fehler dürfen sichtbar
bleiben; ein erster Verlustpunkt ist keine isolierte Parameter-Kausalanalyse.
Fehlende relevante Passagen mit unverändertem Goldwortlaut, Pflichtfakt und
Rängen vollständig sichern. Reale Ausgabepassagen für manuelle Prüfung erhalten.

## Vorab definierte Entscheidung

GO nur bei gleichzeitig:
1. Summe vollständiger R2-Einheiten @20 über de-1/3/4 mindestens A0+2.
2. Keine Frage verliert Pflichtfaktgruppen @20 gegenüber A0.
3. de-4 erreicht alle drei Pflichtfaktgruppen @20.
4. Keine falschen Dokument-/PDF-Seitenzuordnungen bei als vollständig gewerteten
   Belegen (für beide Verfahren @20 und @50 prüfen).
5. Gleiches Treffer- und Textbudget eingehalten.

Sonst **No-Go für diese A1-Variante**. Auch ein GO ist nur Machbarkeit auf einem
bekannten goldnahen Bestand, keine allgemeine Qualitätsfreigabe. Empfehlung zu
E8b nur im Bericht, keinen E8b-Lauf starten.

## Einmaliger Lauf, Messung und Ablage

Alle realen Verarbeitungsschritte ausschließlich Actions. Vor dem Suchlauf
atomar ein eindeutig an den Methodencommit gebundenes Prerelease als Lauf-Lock
anlegen. Existierender Lock sperrt jeden zweiten A1-Suchlauf. Sofort nach der
Suche sämtliche Ausgaben und Quellableitungen vor der Goldauswertung dauerhaft
im selben Release sichern. Technische Auswertungsreparaturen dürfen nur diese
Ausgaben wiederverwenden, niemals die Suche neu starten oder Parameter ändern.

Importdauer, Abfragelatenzen, CPU, kumulative RAM-Spitzen (Client-RSS/cgroup,
Server-cgroup soweit lesbar), Indexbytes, Passagen-/Dokumentzahlen messen.
Unbekannt = null mit Erklärung. A1 benötigt zwei Indizes. Keine Performance-
Behauptung aus unpaarigen Einzelmessungen. Bericht, comparison.json,
loss-matrix.json, vollständige Top20/Top50-Ausgaben, Prüfsummen und Ressourcen
im Draft-PR; vollständige Kandidaten/Diagnostik/Quelllokatoren dauerhaft im
SHA-256-gebundenen Release. Danach stoppen; kein Merge, keine Folgeexperimente.

# E9a – nachträgliche Oracle-Diagnose

Diese Methode wird vor dem ersten E9a-Laden der archivierten Forschungsdaten
separat committed. E8a, Goldstandard und Produktivcode bleiben unverändert.
Dies ist keine Retrieval-Variante und keine Bestätigung der Antwortqualität.

## Eingaben und Integrität

Referenz: Draft-PR #83, Commit
`fa27ab05be47c1b2669d1a8c73bee1935fc209a4`;
Produktbasis `7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0`.
Alle realen Eingaben werden ausschließlich in GitHub Actions geladen.
Release `e8a-doc-search-dc8ccd004587`:

| Asset | SHA-256 |
|---|---|
| e8a-evidence.tar.gz | 61f951909c44f3e9c26725c7b7cf4efbabf59e7f3319127680d8a4b5793c4d12 |
| pre-evaluation-search.tar.gz | 3ae0caaef66668f95f09481840d539f8e8a00926562250f68cb897ed58da84e7 |
| release-manifest.json | 9bff8d7c7ab7b3b1c3f9f35c5efb2c146325c70380acffc2080be7abcc7035f8 |

Gold und ursprüngliche Bewertungsimplementierung werden in Actions aus dem
festen Referenzcommit restauriert. Gold-MANIFEST-SHA-256:
`57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446`.
Alle darin genannten Dateien und alle in E8a search-complete.json gesicherten
Dateien werden geprüft. Kandidaten und Inputdateien beider Archive müssen
byteidentisch sein. Die vollständigen Kandidatentexte werden anhand ihrer
gesicherten Quellansichten und Lokatoren erneut geprüft, ohne PDF-Extraktion.
Keine DIP-Abrufe, OpenSearch-Abfragen, neuen Embeddings oder neuen Passagen.

## Reproduktion vor Optimierung

Die ursprünglichen Funktionen occurrences, complete_ids, locate und
evaluate_gold.question_metrics werden unverändert importiert. Sämtliche
registrierten Metriken bei 10/20/50 werden mit comparison.json verglichen;
die vollständige Stellen-Kandidaten-Zuordnung mit loss-matrix.json.
Zusätzlich prüfen wir die bekannten @20-Werte für de-1/de-3/de-4:
A0 R2 10/3/2, R≥1 14/5/3, Pflichtgruppen 2/3/2;
A1 R2 4/0/4, R≥1 8/1/5, Pflichtgruppen 0/1/3.
Bei Abweichung keine Oracle-Bewertung und kein Erfolgsrelease.

## Zulässige Auswahl

Je Frage getrennt die vollständigen erzeugten Mengen A0 (243), A1 (334)
und A0∪A1. Keine Beschränkung auf lexikalische Treffer, Grobfilter oder
ursprüngliche Ränge: deren Wirkung ist gerade Diagnosegegenstand.
Originaltexte, IDs und Quelllokatoren bleiben erhalten. Maximal 20 Passagen,
jeweils maximal 3.000 Unicode-Zeichen; diagnostisch auch 30 und 50.
Keine Verbindung mehrerer Teilpassagen zu einem vollständigen Beleg.
Die gemeinsame E8a-Deduplikation bleibt als symmetrischer Ausschluss
unvereinbarer Paare erhalten (gleiches Dokument, 5-Wort-Shingle-Containment
≥0,90). Damit ist jede Auswahl auch unter E8a-Deduplikation ausgebbar.
Eine separat bezeichnete Relaxation ohne diese Paarbeschränkungen dient nur
der Diagnose, falls Deduplikation vollständige gemeinsame Abdeckung verhindert.
Die Union ist ausschließlich eine diagnostische Obergrenze.

## Zähllogik und exakte Optimierung

Binäre Kandidatenvariablen x; Stellenvariable h ist das logische ODER aller
vollständig passenden, quellengeprüften Kandidaten. E8a-Einheiten sind
einzelne Nichttabellenstellen bzw. eine Einheit je (Dokument, Tabelle), mit
maximaler Relevanz ihrer bewerteten Zellen. Wie in E8a genügt für den Treffer
einer Tabelleneinheit eine vollständig belegte zugehörige Zelle. Das ist
ausdrücklich **kein vollständiger Tabellenbeleg**; dieser benötigt das UND
aller relevanten Goldzellen der Tabelle. Nicht gelabelte Zellen werden nicht
hinzuerfunden. Pflichtgruppen sind ODER über die unveränderten alternativen
fact_id und deren relevante Stellen. Gemeinsame Zellen, mehrere Zuordnungen
und alternative Belege werden über Mengen und Boolesche Verknüpfungen gezählt.

Je Menge, Frage und Budget vier unabhängige ganzzahlige Maximierungen:
R2-Einheiten, Pflichtgruppen, R≥1-Einheiten, vollständige Tabellen.
Haupttabellen zeigen diese **getrennten Maxima**, nicht stillschweigend einen
gemeinsam erreichbaren Metrikvektor. Zusätzlich eine lexikographische Auswahl
(R2, Pflichtgruppen, R≥1, vollständige Tabellen, minimale Passagezahl), mit
eigener tatsächlicher Metrik und ausgewählten IDs/Lokatoren. Jede Stufe fixiert
nur nachweislich optimale vorherige Ziele; bei Zeitlimit wird nicht so getan,
als sei die Lexikographie bewiesen.

OR-Tools CP-SAT 9.14.6206, ein Worker, Seed 0, 180 s je Problem.
Status, zulässiger Zielfunktionswert, mathematische Schranke,
absolute/relative Lücke, Solverstatistik und Modell werden gespeichert.
Nur OPTIMAL mit übereinstimmenden Ganzzahlgrenzen heißt nachweislich optimal.
FEASIBLE ist eine gefundene Lösung, UNKNOWN keine Lösung.
Jeder ausgegebene Zeuge wird unabhängig durch die originale E8a-Zähllogik
nachgerechnet; Ausgabegrenzen, Paarbeschränkungen und Lokatoren werden geprüft.

## Zusätzliche Diagnosen und Bericht

Für jede Pflichtgruppe minimale notwendige Passagezahl einschließlich Zeuge;
für alle individuell erreichbaren R≥1-Einheiten und alle relevanten Stellen
exaktes minimales gemeinsames Budget oder nachgewiesene Unvereinbarkeit.
Damit trennen wir fehlende Kandidaten, Budgetkonflikte und Deduplikation.
Alle nicht gemeinsam belegten Einheiten/Stellen werden je Auswahl benannt;
kein ausgelassenes Element wird als grundsätzlich unmöglich bezeichnet.
Besonders belegreiche Einzelpassagen werden nach unterschiedlichen Einheiten,
Stellen und Gruppen aufgeführt, mit IDs, Seiten, Quellhashes und Exportoffsets.
Die archivierten eligible/raw/full_ranking-Daten werden nur gelesen, um
Verluste nach Grobfilter, lexikalischem Recall, Deduplikation und Rang zu trennen.
Keine Änderung produktiver Suche oder des registrierten E8a-Ergebnisses.

Synthetische Verträge prüfen ODER-Alternativen, gemeinsame Tabellenzellen,
Tabellen-UND, Mehrfachzuordnung, Paarverbote und Budgetkonflikte.
Actions führt die Repositorytests und Experimenttests aus und archiviert
Reproduktion, Solvermodelle, sämtliche Auswahlzeugen, vollständige Texte,
Eingangsprüfsummen, Laufumgebung und Bericht in einem neuen SHA-256-geprüften
Release. Der E9a-PR bleibt Draft und wird nicht gemerged.

Empfehlungen werden erst aus den Ergebnissen abgeleitet. Große Lücke zwischen
Rangfolge und zulässigem Oracle spricht für Ranking/Anfragezerlegung;
fehlende vollständige Kandidaten für Passagebildung; hoher minimaler
Passagenbedarf für Belegaggregation. Diese drei bekannten, goldnahen Fragen
erlauben keine allgemeine Aussage über unbekannte Dokumente oder die
inhaltliche Verlässlichkeit einer generierten Antwort.

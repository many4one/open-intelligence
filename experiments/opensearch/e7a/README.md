# E7a: Original-PDF-Extraktion, Issue #80

**Abgeschlossen:** [Ergebnisbericht](results/RESULTS.md),
[96 Gold-Einzelzeilen](results/gold-spans.json),
[Code-/Seitenaudit](results/location-audit.json) und
[vollständige Release-Outputs](https://github.com/many4one/open-intelligence/releases/tag/e7a-pdf-extraction-41468708703).
Begrenzte E7b-Empfehlung: Poppler mit beiden gespeicherten Lesarten als Referenz.
Doclings unveränderte Standardprojektion ist dafür als primäre Eingabe ungeeignet.

Umfang: Inventar und Extraktion der acht gelabelten amtlichen Bundestags-PDFs
mit Poppler, OpenSearch ingest-attachment/Apache Tika und bestehendem Docling.
Keine Suche, kein Retrieval-Tuning, kein E7b, keine Produktiv-/Goldänderung.
Ausgangspunkt main 7ae36fc; E6 #79 wird nicht gemergt.

Die vorab festgelegte Methode steht in [METHOD.md](METHOD.md). Das vor der
Extraktorimplementierung erzeugte [Inventar](results/inventory-before.json)
prüft tatsächliche Originalbytes: alle acht eingefrorenen DIP-Textfassungen
sind verfügbar, keines der acht PDFs war im restaurierten Korpus vorhanden.
Die fehlenden Originale werden deshalb ausschließlich über den vorhandenen
DIP-Adapter und seine Quellbedingungen nachgeladen. Ein MD5-/SHA-/URL-/Scopefehler
führt zu einer sichtbaren Coverage-Lücke; kein stiller Ersatz.

## Reproduktion in GitHub Actions

Workflow: `.github/workflows/e7a-extraction.yml`, deklariert mit
`workflow_dispatch`. Vor Aufnahme der Workflow-Datei in den Default-Branch
erfolgt der Einstieg über das Label `run-e7a-extraction` am gleichnamigen
Experiment-Draft. GitHubs Dispatch-Einstieg erfordert die Workflow-Datei auf dem
Default-Branch; das ist kein Auftrag, diesen PR zu mergen.

Nur Actions lädt Korpus, amtliche PDFs, Container, Plugin und lokale Docling-
Modelle herunter. Extraktion läuft ohne externe Runtime-Netze und Hostports,
mit festen CPU-/RAM-/Input-/Zeitgrenzen. Modellbereitstellung ist ein eigener
Netzwerkschritt; Docling läuft anschließend offline, ohne OCR oder Remotedienst.
Tika verwendet eine echte Ingest-Pipeline mit `indexed_chars=-1`, keinen
Suchindex. Fixture-Smoketests gehen den acht PDFs voraus. Eine synthetische
lange PDF mit Endmarkierung belegt die Vermeidung des 100000-Zeichenlimits.

`run.py` führt die festen Methoden aus. `worker.py` exportiert ganze Texte und
native Metadaten. `evaluate.py` benutzt die eingefrorenen 96 Goldstellen und
vorhandenen L0–L3-Regeln, kein Ranking. `report.py` erstellt die Messübersicht.
`publish.py` sichert die vollständigen, öffentlich freigegebenen Outputs in
einem eigenen Experiment-Prerelease und kompakte Belege atomar im PR-Branch.
Bestehende Releases, originale PDFs und Produktivdateien bleiben unverändert.

## Befundarten getrennt lesen

- Exakter Wortlaut L0; normalisierte Funde L1–L3 werden nicht als exakt ausgegeben.
- Fundstellen-/Seitenmehrdeutigkeit bleibt sichtbar; Tika-Gesamttext bekommt
  keine erfundenen Seiten oder Byteoffsets.
- Tabellenzellen-/Zeileninhalt wird getrennt von serialisiertem Text geprüft.
- Native Docling-Items und die unveränderte Defaultprojektion werden verglichen.
  Eine page_footer-Klassifikation beweist keine Irrelevanz. Alle prov-Seiten
  bleiben im Audit erhalten, auch wenn Block.page nur prov[0] übernimmt.
- Zitatvorkommen beweist weder semantische Unterstützung noch Wahrheit.
  Fragmentfunde und Kontextanker sind Diagnosen, keine vollständigen Zitate.

Es gibt 96 eindeutige bestätigte Stellen und 101 Span-Frage-Paare. Die primäre
Extraktionsabdeckung zählt jede span_id einmal; Wiederverwendung über Fragen
vergrößert den Nenner nicht. Fehlende Methoden/Originale sind nicht_measured,
werden aber niemals aus der Grundgesamtheit 96 entfernt.
G4/G14 teilen dasselbe Dokument/Zitat; zusätzlich sind die 95 unterschiedlichen
Dokument/Zitat-Paare im Abschlussbericht getrennt ausgewiesen.

## Dauerhafte Belege

Nach Abschluss stehen `results/RESULTS.md`, je Goldstelle `gold-spans.json`,
je Dokument `documents.json`, `docling-audit.json`, Versions-/Modell-/Input-
Manifeste und `SHA256SUMS` dauerhaft im Branch. `release.json` bindet die
vollständigen Extrakt- und PDF-Archive an Run, Commit, Asset-URLs und SHA-256.
Modelldateien und Zugangsdaten sind keine Releaseassets. Ein zusätzliches
Actions-Artefakt dient der Fehlerbehebung, nicht als einzige Aufbewahrung.

`python3 experiments/opensearch/e7a/verify_evidence.py` prüft die gespeicherten
Hash- und Goldidentitäten ohne Download oder PDF-/Modellverarbeitung. Die
temporären Diagnose-/Wiederaufnahme-Workflows sind nach Abschluss entfernt.
Die echte Tika-Kompatibilitätskorrektur ist in TRANSPORT_REPAIR.md und den
Producer-Dateien dokumentiert; sie ändert keine Extraktionsparameter.

Attribution: Deutscher Bundestag/Bundesrat – DIP, jeweilige BT-Drucksache.
Die Extrakte sind maschinelle Ableitungen und kein amtlich bestätigter Wortlaut.
Die offiziellen PDF-Originale werden ausschließlich bytegleich gesichert.

Nach E7a stoppen. Empfehlung für E7b im Abschlussbericht, kein eigenständiger
Start von E7b und kein Merge.

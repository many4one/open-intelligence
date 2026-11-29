# K0: Schwachstellen der optionalen Dokumentverarbeitung

| | |
|---|---|
| Schritt | K0 des [Korrekturplans vor C2.4](korrekturplan-vor-c2-4.md), Befund B-30 des [Auditberichts](architecture-audit-after-c2-3.md) |
| Prüfdatum | 28.11.2026 |
| Ergebnis | Pillow 12.3.0 → 13.0.0, Docling 2.95.0 → 2.154.0, soupsieve 3.0.4 → 4.1.3. Für die Gruppe `documents` bleibt ein Paket mit bekannten Einträgen: transformers 5.8.1, nach der Konfiguration nicht erreichbar (Abschnitt 6). |
| Stand | **Technisch abgenommen und gemergt.** PR #186, Merge-Commit `d519440` auf `main` (28.11.2026); CI auf `main` für diesen Commit grün (`Python validation`, von Hand gestartet). Technische Abnahme durch den Eigentümer am 29.11.2026. **Die lokale Abnahme auf dem Mac steht noch aus** und wird gesondert nachgetragen (Abschnitt 14). Folgearbeiten: Abschnitt 15. |

## 1. Was abgefragt wurde

- **PyPI je Paket und Version** (OSV-Einträge) für alle Pakete in `uv.lock`, vor und nach der Änderung:
  `scripts/check_vulnerabilities.py` (nur Standardbibliothek, Abschnitt 11).
- **Advisory-Listen auf GitHub vollständig**, jede Einzelseite gelesen: docling (43 Advisories auf 5 Seiten),
  docling-core (8), docling-parse (0), docling-ibm-models (0). Kein Advisory nennt eine behobene Version über
  2.154.0, keines ist ohne behobene Version.
- **Pillow:** PyPI meldet für 12.3.0 58 Einträge, für 13.0.0 keinen. Die Advisory-Liste von Pillow wurde nur
  auf der ersten von sieben Seiten gelesen; maßgeblich ist hier die Abfrage je Version.

**Grenzen der Datenquelle PyPI.** Die Abfrage zeigt nur, was die Datenbank der PyPA oder OSV diesem Paketnamen
und dieser Version zugeordnet hat. Sie zeigt nicht:

- Advisories, die nur auf GitHub oder beim Projekt stehen, noch nicht übernommen sind oder keine
  Versionsbereiche nennen. Für Docling wurde deshalb zusätzlich die Liste auf GitHub gelesen;
- die Schwere eines Eintrags und ob der betroffene Code hier erreichbar ist;
- Pakete aus einem anderen Index: torch und torchvision in der Bauart `+cpu` kommen von download.pytorch.org
  und werden unter ihrer öffentlichen Version bei PyPI abgefragt; die Bauart selbst ist damit nicht beurteilt;
- Programme des Systems (pdftotext, Ghostscript), Modelldateien, den Python-Interpreter und uv;
- Einträge, die erst nach der Abfrage erscheinen. Zurückgezogene Einträge werden genannt, zählen aber nicht.

Ein Paket, das nicht beurteilt werden konnte (nicht erreichbar, ungültige Antwort, Antwort zu einer anderen
Version), gilt nie als unauffällig: Der Lauf endet dann mit Fehler.

## 2. Wie Docling hier aufgerufen wird

Davon hängt die Erreichbarkeit ab (`src/open_intelligence/documents/extract.py`):

- Docling erhält nur PDF, DOCX, PPTX und XLSX. Der Konverter wird mit `allowed_formats` auf genau das eine
  Format beschränkt, das `detect_format` aus dem Inhalt bestimmt hat. Andere Archive, gzip, Bilder, JSON, HTML,
  LaTeX, EPUB, ODF und iWork gehen nicht an Docling.
- Aufruf über die Python-Schnittstelle mit einem Datenstrom, nicht über die Kommandozeile von Docling.
- Kein Nachladen aus dem Netz (`enable_remote_services=False`, Offline-Schalter für Hugging Face), keine externen
  Plugins, kein Rendern von HTML.
- Die Redaktion nimmt nur PDF, HTML und Text an. DOCX, PPTX und XLSX kommen über `originals import` und
  `documents process` hinein.

## 3. Docling: Advisories, die 2.95.0 betrafen

Schwere und Bereiche nach den Advisory-Seiten. „Erreichbar“ ist am Code beurteilt.

| Advisory | Schwere | betroffen | behoben in | Voraussetzung | hier erreichbar mit 2.95.0 |
|---|---|---|---|---|---|
| GHSA-5vv3-8qw3-vx9m | Moderate 6.5 | < 2.154.0 | 2.154.0 | PPTX mit sehr vielen Tabellenzellen | **ja** (Rechenzeit) |
| GHSA-j6r9-346p-3jwx | Moderate 6.5 | < 2.154.0 | 2.154.0 | EPUB, PPTX, XLSX mit vielfach verwiesenen Archivteilen | **ja** (PPTX, XLSX) |
| GHSA-39r3-7827-8r2r | Moderate 6.5 | ≥ 2.6.0, < 2.151.1 | 2.151.1 | XLSX mit riesigen Bereichen | **ja** |
| GHSA-5246-gwx6-qh49 | Moderate 5.3 | ≥ 2.6.0, < 2.151.1 | 2.151.1 | Office-Dokument mit eingebettetem EPS, Ghostscript installiert | **ja**, wenn Ghostscript installiert ist |
| GHSA-gv93-x34v-mgwq | Moderate 6.5 | < 2.151.0 | 2.151.0 | PPTX mit großen Archivteilen | **ja** |
| GHSA-969p-q7h6-6fr8 | Moderate 6.5 | < 2.142.1 | 2.142.1 | DOCX, XLSX mit stark komprimierten Teilen | **ja** |
| GHSA-48p5-hc4j-vw33 | Moderate 6.5 | < 2.142.1 | 2.142.1 | XLSX mit riesigem verbundenem Bereich | **ja** |
| GHSA-ph55-ff4r-394x, GHSA-3cr3-8m4c-fpxw, GHSA-g38r-q9hq-84mq | Moderate | ≥ 2.45.0 | 2.154.0, 2.131.0, 2.151.1 | gzip-tar (METS-GBS) | nein: gzip geht nicht an Docling |
| GHSA-4gw8-58r9-7492 | Moderate 6.5 | ≥ 2.13.0, < 2.151.1 | 2.151.1 | USPTO-XML | nein: Format nicht zugelassen |
| GHSA-93mg-6p66-56j5, GHSA-75hv-jmgq-436v | Moderate 6.5 | ≥ 2.73.0 | 2.154.0, 2.142.1 | LaTeX | nein |
| GHSA-x3q2-h9hx-4r4j | High 7.5 | ≥ 2.94.0, < 2.132.0 | 2.132.0 (vollständig erst 2.142.1) | LaTeX mit Tectonic | nein |
| GHSA-m5xp-wvrj-48wx | Moderate 6.5 | ≥ 2.62.0, < 2.142.1 | 2.142.1 | mehrseitiges Bild | nein: Bilder gehen nicht an Docling |
| GHSA-cgc7-9qp3-86m3 | Moderate 6.5 | ≥ 2.0.0, < 2.131.0 | 2.131.0 | HTML, JATS, ODS, BoxNote | nein |
| GHSA-p944-4xh2-x776 | Moderate 4.3 | ≥ 2.16.0, < 2.131.0 | 2.131.0 | DoclingDocument-JSON | nein |
| GHSA-9jxx-vjrv-h2rq | Moderate 6.7 | ≥ 2.27.0, < 2.131.0 | 2.131.0 | installiertes fremdes Docling-Plugin | nein, solange keines installiert ist |
| GHSA-h42j-9hcc-3cwc | Low 2.2 | ≥ 2.83.0, < 2.131.0 | 2.131.0 | OCR-Dienst `kserve_v2_ocr` eingestellt | nein |
| GHSA-q43m-vhcp-mhvm, GHSA-p3fw-7699-7926, GHSA-pc36-qwjq-x68c, GHSA-c96j-6mjg-cc9q, GHSA-69wq-5mw3-2r48 | Low bis Moderate | – | 2.118.1 bis 2.142.1 | Nachladen aus dem Netz oder gerendertes HTML | nein |
| GHSA-q29v-xc37-wh5m, GHSA-pj2v-ggqh-cmq2, GHSA-cjqg-rq2h-2fvj, GHSA-m88r-rg27-5xfg, GHSA-r3xg-rg9j-67fv, GHSA-2j5p-7p5m-cvqr | Moderate bis High | < 2.94.0 | bis 2.94.0 | – | nein: 2.95.0 war nicht betroffen |

Die übrigen Advisories der Liste betreffen erst Versionen nach 2.95.0 (ab 2.100.0 bis 2.143.0) und sind in
2.154.0 behoben: GHSA-73f3-fm24-hwwp (High, nur die Kommandozeile von Docling), GHSA-22fq-rcgj-7r62,
GHSA-hf4h-9fqx-vxqc, GHSA-fjj3-mv58-3ggf, GHSA-7hgp-2gq7-jfvr, GHSA-p85c-4jcv-5vh7, GHSA-cvvj-vhrh-gxp9,
GHSA-h8jf-9f4f-2v9h, GHSA-c2w9-g7hj-xcr8, GHSA-9x7c-8865-v96p, GHSA-g7gr-w7v4-9mxc, GHSA-2q7x-pcqq-p4rm,
GHSA-4xhp-xg4w-8ppm. Deshalb ist 2.154.0 gewählt und keine Zwischenversion: Jede Version zwischen 2.100.0 und
2.153.0 hätte neue, hier erreichbare Einträge mitgebracht (zum Beispiel GHSA-7hgp-2gq7-jfvr für DOCX und PPTX,
GHSA-g7gr-w7v4-9mxc für DOCX).

**docling-core** (8 Advisories): Die gesperrte Version 2.104.0 war von keinem betroffen; jetzt 2.108.0.

## 4. Pillow und soupsieve

- **Pillow 12.3.0 → 13.0.0.** 58 Einträge bei PyPI, alle in 13.0.0 behoben. Erreichbar über Bilder in DOCX, PPTX
  und XLSX; der schwerste ist GHSA-78g4-xqwv-q3g8 (High, Heap-Überlauf in der mitgelieferten libopenjp2).
- **soupsieve 3.0.4 → 4.1.3.** GHSA-mmhr-3c5m-f64f (High 7.5, Rechenzeit bei CSS-Selektoren). Ob Docling für DOCX,
  PPTX oder XLSX Selektoren benutzt, habe ich nicht geprüft; die Anhebung ist klein und ohne Folgeänderung.

## 5. Geänderte Pakete (vollständig)

`pyproject.toml`: `docling==2.154.0`; neu `constraint-dependencies` mit `pillow>=13.0.0`, `soupsieve>=4.0.0`,
`docling-core>=2.104.0`, damit ein späteres `uv lock` nicht zurückfällt. `uv.lock`, 120 statt 117 Pakete:

| Paket | vorher | nachher | Anlass |
|---|---|---|---|
| docling, docling-slim | 2.95.0 | 2.154.0 | Advisories oben |
| pillow | 12.3.0 | 13.0.0 | Advisories oben |
| soupsieve | 3.0.4 | 4.1.3 | GHSA-mmhr-3c5m-f64f |
| docling-core | 2.104.0 | 2.108.0 | von Docling 2.154.0 verlangt |
| docling-parse | 5.11.0 | 7.28.0 | von Docling 2.154.0 verlangt |
| docling-ibm-models | 3.15.0 | 4.0.5 | von Docling 2.154.0 verlangt |
| doclang | 0.8.0 | 0.10.1 | von Docling 2.154.0 verlangt |
| langcodes | – | 3.5.1 | neu, von Docling 2.154.0 verlangt |
| mail-parser | – | 4.12.0 | neu (E-Mail-Formate von Docling; hier nicht zugelassen) |
| olefile | – | 0.47 | neu (ältere Office-Formate; hier nicht zugelassen) |
| python-oxmsg | – | 0.0.2 | neu (Outlook-Nachrichten; hier nicht zugelassen) |
| jsonlines | 4.0.0 | entfällt | nicht mehr verlangt |

Sonst ist nichts geändert, auch torch, torchvision und transformers nicht. Die Laufzeit- und Redaktionspakete
sind unberührt. Für die vier neuen Pakete meldet PyPI keine Einträge. Sie gehören zu Formaten, die
`allowed_formats` ausschließt; installiert werden sie mit der Gruppe `documents` trotzdem.

## 6. Verbleibende Risiken

| Paket | Eintrag | Schwere | Stand | Bewertung |
|---|---|---|---|---|
| transformers 5.8.1 (Gruppen `documents` und `embeddings`) | GHSA-x9r9-c232-4q39 | High 7.8 | keine behobene Version | lädt Code aus einem entfernten Modell-Repository; hier nicht erreichbar, weil Modelle nur lokal geladen werden (Offline-Schalter, `local_files_only`, `trust_remote_code=False`) |
| transformers 5.8.1 | GHSA-xrqw-3rrv-vx5w | High 7.1 | behoben in 5.10.0 | betrifft `save_pretrained`; wird nicht aufgerufen. Anhebung in K4 |
| pytest 8.3.5 (Gruppe `dev`) | GHSA-6w46-j5rx-g56g | Moderate 6.8 | behoben in 9.0.3 | nur Entwicklung, Mehrbenutzersysteme. Anhebung in K4 |

- Die Bewertung „nicht erreichbar“ beruht auf dem Code und der Konfiguration, nicht auf einem Angriffsversuch.
- Neue Advisories nach dem Prüfdatum sind nicht erfasst; `scripts/check_vulnerabilities.py` wiederholt die
  Abfrage.
- Kein Verarbeitungspfad musste gesperrt werden: Für jede erreichbare Schwachstelle gibt es eine behobene,
  verträgliche Version.

## 7. Nachweise

- **Regressionstest** `tests/test_dependency_floors.py`: auf `main` (`505a617`) rot (Pillow, soupsieve, Docling,
  fehlende Schranken), nach der Änderung grün.
- **Extraktion vorher und nachher** mit echtem Docling, je in einer eigenen Umgebung (2.95.0 und 2.154.0), auf
  `fixtures/documents/sample-report.docx` und drei erzeugten Dateien (DOCX, PPTX, XLSX): Blöcke identisch, mit
  einer Ausnahme: Listenpunkte in DOCX sind jetzt `list_item` statt `paragraph` (Text und Reihenfolge gleich).
- **PDF mit Modellen:** vollständiger Vergleich in Abschnitt 8; Zählwerte des Workflows
  `documents-docling.yml` (CPU, offline nach dem Laden der Modelle) stimmen mit den lokalen Läufen überein.
- **Volle Suite** ohne root unter Python 3.12.14 und die Workflows: Abschnitt 12.
- **Offline:** DOCX, PPTX und XLSX mit gesperrtem Netz (jeder Verbindungsaufbau und jede Namensauflösung
  scheitert): keine Netzversuche, keine neuen Dateien im temporären Verzeichnis. PDF mit Modellen: Abschnitt 10.
- **macOS:** Für alle geänderten Pakete enthält `uv.lock` Wheels für macOS arm64 und Python 3.12. Lauf
  `mac-check.yml` auf macOS 15 (Apple Silicon, Python 3.12.14, Lauf zu PR #186): Installation beider Gruppen
  in Ordnung, Suite mit echtem Docling 1964 bestanden, 13 übersprungen; drei PDFs auf CPU und Apple-GPU mit
  gleichem Text und gleicher Zahl von Chunks wie unter Linux. Die Messung der Embeddings fiel dort aus, weil kein
  Korpus-Artefakt mehr vorliegt; das berührt K0 nicht. Der Lauf ersetzt nicht die Abnahme auf dem eigenen Mac.

## 8. PDF-Extraktion: Docling 2.95.0 gegen 2.154.0

**Verfahren.** Beide Versionen in getrennten Umgebungen mit ihren eigenen Modellen (`docling-tools models
download layout tableformer`), dieselben fünf Dateien wie bisher: die zwei Fixtures und die
Bundestagsdrucksachen 20/1, 20/15000 und 21/1. `scripts/compare_extraction.py` (neu) schreibt je Version alle
Blöcke mit Art, Reihenfolge, Seite, Überschriftenebene und Tabellenzellen sowie alle Chunks mit Text, Seiten
und Überschriften heraus und vergleicht sie. Unabhängiger Maßstab für Verlust und Seitenzuordnung ist der
Seitentext von `pdftotext`. Verglichen wird ohne Leerraum, Trennstriche und Anführungszeichen, weil Docling
Zeilen verbindet und typografische Zeichen durch einfache ersetzt.

**Zwei bestätigte Fehler der neuen Version (behoben, Abschnitt 9).**

| | Befund | Bedeutung für das Zitieren |
|---|---|---|
| F1 | **Weiche Trennstriche bleiben im Text.** Ein Wort, das im PDF mit einem weichen Trennstrich (U+00AD) am Zeilenende getrennt ist, kommt als »Grün­ den« an (Trennzeichen und Leerzeichen): 44 Stellen in 20/15000, 3 in 21/1, auch in Tabellenzellen. Mit 2.95.0 kamen diese Wörter in den Drucksachen ganz an. Der Fehler ist der Art nach nicht neu: In der neuen synthetischen Fixture zeigen ihn beide Versionen. | Suche und wörtliches Zitat finden »Gründen«, »Wirtschaftspläne«, »Bekanntmachung« nicht mehr. Ein Zitat aus der Textfassung enthielte ein unsichtbares Zeichen und ein falsches Leerzeichen. |
| F2 | **Seitenzahlen der Kopfzeile als Absätze.** In 20/15000 kommt »- 2 -« bis »- 8 -« je als eigener Absatz an (7 Blöcke; daher 87 statt 80). Die übrige Kopfzeile wird weiter ausgelassen. | Die Zahl steht mitten im Text, wo ein Absatz über die Seite läuft. 5 von 30 Chunks nannten dadurch eine Seite zu viel (zum Beispiel Seiten 1–2, obwohl der Inhalt nur auf Seite 1 steht). |

**Stand nach der Korrektur, je Dokument** (alt / neu):

| Datei | Blöcke | Chunks | Text der Blöcke | Chunk-Texte | Überschriften |
|---|---|---|---|---|---|
| sample-report.pdf | 9 / 8 | 4 / 4 | gleich | gleich | 4 / 4, gleich |
| sample-report.docx | 7 / 7 | 4 / 4 | gleich | identisch | 3 / 3, gleich |
| 2000001.pdf (20/1) | 23 / 23 | 2 / 2 | 7 Unterschiede | 6 Unterschiede | 7 / 7, eine mit anderem Anführungszeichen |
| 2015000.pdf (20/15000) | 80 / 80 | 30 / 30 | 19 Unterschiede | 19 Unterschiede | 23 / 23, gleich |
| 2100001.pdf (21/1) | 15 / 15 | 2 / 2 | gleich | gleich | 4 / 4, gleich |

»Gleich« heißt: gleich ohne Leerraum. Ebene und Seite jeder Überschrift sind in allen Dateien gleich; keine
Überschrift ist hinzugekommen, entfallen oder anders eingestuft.

**Jeder verbleibende Unterschied.**

| | Unterschied | Wo | Bedeutung für das Zitieren |
|---|---|---|---|
| U1 | Tabellenzellen vollständiger: Die alte Version verlor in drei Zellen »Kein Abschluss« und »des vorzeitigen En(des)«; die neue hat den Wortlaut ganz. | 20/15000, Tabelle 4, Seite 6 | Verbesserung: Der Text der Zellen ist jetzt zitierbar. |
| U2 | Absatz über den Seitenwechsel wird geteilt: alt ein Block mit Seite 4, dessen Ende auf Seite 5 steht; neu zwei Blöcke mit Seite 4 und Seite 5. Der Chunk nennt jetzt die Seiten 4 und 5 statt nur 4. | 20/15000, Seiten 4/5 | Verbesserung: Die Seitenangabe stimmt für beide Teile. Der Absatz ist dafür kein einzelner Block mehr. |
| U3 | Absatznummer »(3)« bleibt erhalten; die alte Version ließ sie aus. | 20/1, § 126a | Verbesserung. Die Nummern »(1)«, »(2)«, »(4)« fehlen in beiden Versionen (Grenze G2). |
| U4 | Verirrte »8« (Seitenzahl aus dem Inhaltsverzeichnis) als eigener Absatz entfällt. | 20/15000, Seite 1 | Verbesserung: kein Inhalt. |
| U5 | Anführungszeichen: Das PDF hat deutsche Anführungszeichen („ “). Alt wurden sie zu `'`, neu zu `"`. 12 Stellen, eine davon in einer Überschrift (»§ 126a«). | 20/1, 20/15000 | Kein Verlust, aber anderer Wortlaut: Keine der beiden Fassungen gibt das Zeichen des PDFs wieder. Ein Zitat aus einer alten Textfassung mit `'` passt nicht wörtlich auf eine neue. |
| U6 | Spiegelstriche: alt »-die Geschäftsordnung« (Strich klebt am Wort, Art Listenpunkt); neu in 20/1 »die Geschäftsordnung« als Listenpunkt ohne Strich, in 21/1 und 20/15000 »- die …« beziehungsweise »- Kapitel 0414 …« als Absatz mit Strich. | 20/1 (4 Stellen), 21/1 (5), 20/15000 (3) | Der Wortlaut nach dem Strich ist gleich. Die Art des Blocks wechselt zwischen Listenpunkt und Absatz; sie wird für Zitate nicht benutzt. |
| U7 | Leerzeichen und Trennung: »40 %« statt »40%«, »Verschiedenes - BAMAD« statt »Verschiedenes-BAMAD«, »Haushaltsberatungen« statt »Haushaltsberatun- gen« in einer Zelle. | sample-report.pdf, 20/15000 | Näher am PDF. |
| U8 | Zwei Zeilen desselben Absatzes werden zu einem Block statt zu zweien. | sample-report.pdf, Seite 1 | Keiner; der Chunk-Text ist gleich. |

**Prüfung auf Verlust, Doppelung und falsche Seite (neue Version nach der Korrektur).**

- **Verlust gegenüber der alten Version:** keiner. Jedes Wort der alten Blöcke steht in den neuen, bis auf die
  verirrte »8« (U4); in 20/1 fehlen vier Spiegelstriche (U6), zwei getrennte Wortteile sind jetzt ein Wort (U7).
- **Doppelung:** kein Block kommt doppelt vor, in keiner Datei und keiner Version.
- **Seite:** Jeder Block steht auf der Seite, die er nennt (gegen `pdftotext`), mit einer Ausnahme, die in
  beiden Versionen besteht (G3).
- **Überschriften:** gleich (oben).

**Grenzen, die beide Versionen haben** (nicht durch K0 entstanden, hier erstmals gemessen, nicht geändert):

| | Grenze | Bedeutung |
|---|---|---|
| G1 | Das Inhaltsverzeichnis auf Seite 1 von 20/15000 kommt in keiner Version als Block an. | Seine Einträge stehen als Überschriften im Text; das Verzeichnis selbst ist nicht durchsuchbar und nicht zitierbar. |
| G2 | Nummern und Buchstaben von Aufzählungen (»(1)«, »(2)«, »a)«) fehlen meist; Docling führt sie getrennt vom Text. | Ein Zitat »§ 126a Absatz 2« lässt sich am Text nicht an der Nummer festmachen. |
| G3 | In Tabelle 4 von 20/15000 enthalten zwei Zellen zusätzlich den Text der Nachbarzeile (mehrzeilige Zellen). | Der Wortlaut ist vorhanden, die Zuordnung zur Zeile in diesen zwei Zellen nicht verlässlich. |
| G4 | Ein Block nennt nur seine erste Seite. Läuft ein Absatz über die Seite und teilt Docling ihn nicht, steht sein Ende auf der Folgeseite (neue Fixture, beide Versionen; 20/15000 nur alt). | Die Seitenangabe eines Zitats aus dem Ende eines solchen Absatzes liegt eine Seite zu früh. |
| G5 | Kopf- und Fußzeilen (»Drucksache 20/15000«, Impressum) werden ausgelassen. | So gewollt. |

Nicht geprüft: gescannte PDFs und OCR, PPTX und XLSX mit echten Dokumenten, andere Dokumentarten als
Bundestagsdrucksachen, die Wirkung auf den Suchindex und auf bereits gesetzte Quellenmarken. Fünf Dokumente
sind eine Stichprobe.

## 9. Änderung am Produktivcode

Entgegen der ursprünglichen Absicht ist eine Stelle im Produktivcode geändert, weil F1 und F2 sonst mit der
Anhebung in den Bestand kämen. `src/open_intelligence/documents/extract.py`, Übernahme von Docling-Text in
Blöcke (`_docling_blocks`, `_table_rows`), zwei Regeln nach der Form, nicht nach einem Dokument:

- **Weicher Trennstrich:** U+00AD und der Leerraum dahinter entfallen, in Absätzen, Überschriften,
  Listenpunkten und Tabellenzellen. Ein weicher Trennstrich ist nur am Zeilenende sichtbar; ein echter
  Bindestrich (»Bund-Länder-Ausschuss«, »Ein- und Ausgaben«) bleibt.
- **Seitenzahl zwischen Strichen:** Ein Absatz, der nur aus einer Zahl mit höchstens vier Stellen zwischen zwei
  Strichen besteht (»- 6 -«, »– 12 –«), wird wie Kopf- und Fußzeilen ausgelassen, **wenn Docling ihn ganz im
  oberen oder unteren Zehntel seiner Seite verortet** (Abschnitt 13.1). Ohne Positionsangabe und an jeder anderen
  Stelle der Seite bleibt er ein Block. Überschriften, Listenpunkte und Tabellenzellen bleiben immer.

Sonst ist kein Produktivcode geändert. `EXTRACTOR_VERSION` bleibt: Der Verarbeitungsschlüssel enthält die
Docling-Version, die sich ohnehin ändert. Wird die Änderung nicht gewünscht, lässt sie sich mit ihren Tests
zurücknehmen; F1 und F2 bleiben dann bestehen.

**Tests** (alle scheitern ohne die Änderung):

- `tests/test_documents.py`, ohne Docling: Wort mit weichem Trennstrich in Absatz, Listenpunkt, Überschrift und
  Tabellenzelle; echter Bindestrich bleibt; Seitenzahl im Rand entfällt, sonst bleibt sie (Abschnitt 13.1).
- `tests/test_documents_docling.py`, mit echtem Docling: neue Fixture `fixtures/documents/hyphenated-pages.pdf`
  (erzeugt von `scripts/make_document_fixtures.py`: zwei Seiten, Kopfzeile mit Seitenzahl, Wörter mit weichem
  Trennstrich am Zeilenende, Absatz über den Seitenwechsel). Geprüft werden die Invarianten, nicht die Zahl der
  Blöcke (Abschnitt 13.3). Derselbe Test läuft auf `sample-report.pdf`. Er besteht mit 2.95.0 und mit 2.154.0.

## 10. PDF-Extraktion ohne Netz

Die fünf PDFs (zwei Fixtures, drei Drucksachen) mit Docling 2.154.0 und lokalen Modellen in einem eigenen
Netzwerk-Namensraum ohne Schnittstelle (`unshare -n`: nur ein abgeschaltetes Loopback, keine Namensauflösung),
alle Verbindungsaufrufe des Prozesses und seiner Kinder mit `strace` mitgeschrieben:

- **Verbindungsversuche:** keiner zu einer Netzadresse. Die Spur enthält zwei Aufrufe an den lokalen
  Namensdienst (`/var/run/nscd/socket`, eine Datei, kein Netz), sonst nichts.
- **Ergebnis:** alle fünf `ok`; bei den vier Dateien, die auch mit Netz liefen, Blöcke und Text Zeichen für
  Zeichen gleich.
- **Modelle:** keine Datei im Modellverzeichnis, im Hugging-Face-Cache oder im Torch-Cache neu oder geändert;
  während der Extraktion wird nichts geladen. Die Offline-Schalter setzt der Code selbst.
- **Temporäre Dateien:** Im temporären Verzeichnis bleibt ein leeres Verzeichnis `torchinductor_<Benutzer>`
  zurück, das PyTorch anlegt; mit 2.95.0 ebenso. Während des Laufs entsteht außerdem ein Semaphor unter
  `/dev/shm`, der wieder verschwindet. Kein Dokumentinhalt in einer temporären Datei.

Grenze: gemessen unter Linux; auf macOS gibt es diese Art der Sperre nicht, dort prüft der Test mit gesperrten
Python-Verbindungen.

## 11. Abfrageskript

`scripts/check_vulnerabilities.py` liest jetzt `uv.lock` selbst (vorher eine exportierte Liste) und fragt jedes
Paket darin ab, 119 von 120; das Projekt selbst wird genannt und nicht abgefragt. Ein Paket ohne Version (Git,
Pfad) würde genannt und ließe den Lauf scheitern. Beide Bauarten von torch werden abgefragt, die vom
PyTorch-Index mit Hinweis. Jede Antwort wird geprüft: JSON, Name und Version passen zur Frage, Liste der
Einträge vorhanden, jeder Eintrag mit Kennung.

Tests in `tests/test_check_vulnerabilities.py` (ohne Netz, 20 Fälle): zurückgezogener Eintrag wird genannt und
zählt nicht; HTTP 503, HTTP 404, keine Verbindung und Zeitüberschreitung lassen den Lauf scheitern; neun
ungültige Antworten (kein JSON, fehlende oder falsche Liste, Eintrag ohne Kennung, Antwort zu anderer Version
oder anderem Paket) gelten nie als unauffällig; ein nicht beurteiltes Paket wiegt schwerer als ein Treffer;
jedes Paket der echten `uv.lock` wird abgefragt.

## 12. Abschlussprüfung

- **Bestehende Tests:** keiner entfernt, abgeschwächt oder übersprungen; die Änderungen an Testdateien sind nur
  Ergänzungen.
- **Produktivcode:** nur die in Abschnitt 9 genannte Stelle.
- **Suite und Workflows** auf Commit `4b89528` (Stand der Nachprüfung, vor der Korrekturrunde aus Abschnitt 13):

  | Prüfung | Ergebnis |
  |---|---|
  | Volle Suite ohne root, Python 3.12.14 | 1997 bestanden, 19 übersprungen |
  | CI (`Python validation`), Lock-Prüfung | grün |
  | Docling-Workflow (Linux, CPU, offline) | 2003 bestanden, 13 übersprungen |
  | macOS-Workflow (Apple Silicon, Python 3.12.14) | 2003 bestanden, 13 übersprungen |

  Davor (Commit `9f87623`, nur die Anhebung): Suite 1961 bestanden, 16 übersprungen; beide Workflows je 1964
  bestanden, 13 übersprungen.

## 13. Korrekturrunde vor der Freigabe

### 13.1 Seitenzahl: Position statt Wortlaut

Docling liefert für jeden Block einen Rahmen (`prov[].bbox` mit Ursprung der Koordinaten) und für jede Seite
ihre Größe. Gemessen an 20/15000 mit 2.154.0: Alle sieben Seitenzahlen stehen mit der Unterkante 73 pt unter
der Oberkante einer 842 pt hohen Seite, also in den oberen 8,7 Prozent. In den drei Drucksachen und den zwei
PDF-Fixtures liegt sonst nur ein Block im oberen oder unteren Zehntel: die Überschrift »Deutscher Bundestag« der
Titelseite (20/1 und 20/15000), also echter Inhalt. Die Position entscheidet deshalb nie allein: Ausgelassen
wird nur, was zugleich ein Absatz ist, nur aus einer Zahl zwischen Strichen besteht und ganz im Rand liegt.

Regel: Der Absatz entfällt nur, wenn sein Rahmen **ganz** im oberen oder unteren Zehntel der Seitenhöhe liegt.
In allen anderen Fällen bleibt er als Block erhalten, nichts wird stillschweigend verworfen:

| Fall | Ergebnis |
|---|---|
| Rahmen ganz im oberen oder unteren Zehntel (beide Koordinatenursprünge) | ausgelassen |
| Rahmen im Textbereich der Seite | bleibt |
| Rahmen reicht vom Rand in den Textbereich | bleibt |
| kein Rahmen, keine Seitengröße, Seite nicht im Dokument, unbekannter Ursprung, Rahmen außerhalb der Seite | bleibt |
| Text ähnelt nur einer Seitenzahl (»- 6«, »6«, »2 - 3«, »- 12345 -«) | bleibt |
| Überschrift, Listenpunkt, Tabellenzelle mit diesem Wortlaut | bleibt |

Das Zehntel ist eine Festlegung nach dieser einen Messung; andere Satzspiegel können Kopfzeilen tiefer setzen,
dann bleibt die Seitenzahl als Block stehen (der sichere Fall). Ein Absatz, der im Rand steht und wirklich nur
»- 6 -« lautet, entfiele; das halte ich für Seitenbeiwerk. 20/15000 hat mit der Regel weiter 80 Blöcke.

### 13.2 Normalisierter Text und Zitatnachweis sind getrennt

- `_plain()` wirkt nur auf Text, den Docling liefert, also auf Blöcke und daraus geschnittene Chunks im
  Suchindex (`documents.sqlite3`). Diese Daten sind abgeleitet; sie nennen keine Stelle in den Bytes des
  Originals (`byte_basis` »none«, keine Byte-Bereiche).
- Das Original bleibt Byte für Byte im Originalspeicher. Nichts in K0 schreibt dort.
- Ein Zitat wird nie im Indextext geprüft. `KnowledgeStore` prüft es in der **Textfassung** des Originals; für
  ein PDF macht sie `pdftotext` (`documents/source_text.py`), Docling ist daran nicht beteiligt. Die Textfassung
  wird mit Werkzeug, Version und SHA-256 gespeichert, ein Beleg nennt Textfassung und Zeichenpositionen.
- **Keine Aussage über Originaltreue aus normalisiertem Text:** Der Indextext beweist nichts über den Wortlaut
  des PDFs. Auch die Textfassung ist eine Lesart des PDFs und kein Abbild seiner Bytes: `pdftotext` verbindet
  zum Beispiel in der neuen Fixture selbst getrennte Wörter, in den Drucksachen nicht. »Verifiziert« heißt: Das
  Zitat steht an dieser Stelle dieser gespeicherten Textfassung (Leerraum und Trennung am Zeilenende
  toleriert). Das stand so schon in `source_text.py` und ist durch K0 nicht geändert.
- Folge der Normalisierung für ein Zitat, das jemand aus einem Suchtreffer übernimmt (getestet): Ein über das
  Zeilenende verbundenes Wort wird in der Textfassung gefunden. Ein ersetztes Anführungszeichen (U5), eine
  fehlende Absatznummer (G2) oder eine Passage über den Seitenwechsel wird **nicht gefunden und so gemeldet**;
  die Aussage gilt dann als Hypothese. Nichts tritt an die Stelle des fehlenden Nachweises.

### 13.3 Regressionstest: Reihenfolge und Position

Der bisherige Vergleich der sortierten Zeichen hätte vertauschte Passagen nicht bemerkt. Er ist ersetzt durch
`tests/reading_order.py`: Der Vergleich geht mit einem Zeiger durch den Seitentext von `pdftotext`; jeder Block
muss genau dort beginnen, wo der vorige endet, und auf der Seite, die er nennt. Tabellenzellen zählen Zeile für
Zeile. Für die Chunks: jeder Block einmal und in derselben Reihenfolge, aufsteigende Zeichenpositionen, und ein
Chunk nennt genau die Seiten seiner Blöcke.

`tests/test_reading_order.py` (ohne Docling, läuft überall) zeigt, dass jeder dieser Fehler den Vergleich
scheitern lässt: zwei Passagen vertauscht (mit dem Nachweis, dass der alte Vergleich bestanden hätte), zwei
Tabellenzeilen vertauscht, eine Passage doppelt (direkt, am Ende, eine Tabelle), eine Passage fehlt (Absatz,
letzter Absatz, erste Überschrift, Ende eines Absatzes, Tabellenzeile), Block auf anderer Seite als genannt,
erfundener Text, nicht erklärte Kopfzeile. Andere Schnitte desselben Textes (Absatz am Seitenwechsel geteilt,
zwei Absätze als einer) bestehen: Blockzahlen sind nicht festgeschrieben.

Der Test mit echtem Docling besteht mit 2.95.0 und 2.154.0 auf beiden Fixtures. Grenze: Auf den drei
Drucksachen ordnen `pdftotext` und Docling Bildunterschriften, das Datum der Titelseite und Tabellenzellen
verschieden an; der reihenfolgegenaue Vergleich meldet dort in beiden Versionen dieselben Abweichungen (20/15000:
je 18). Für diese Dokumente gilt deshalb der Vergleich aus Abschnitt 8 (Verlust, Doppelung, Seite je Block).

### 13.4 Dasselbe PDF erst mit der alten, dann mit der neuen Verarbeitungsversion

Integrationstest `tests/test_documents_reprocessing.py`: Die Fixture wird mit dem Stand vor K0 verarbeitet
(Docling 2.95.0, ohne die zwei Regeln); dann entstehen eine Aussage mit zwei Zitatbelegen und eine wörtliche
Aussage; dann wird mit dem heutigen Stand erneut verarbeitet.

| | Ergebnis |
|---|---|
| Belege und Quellenmarken | **bleiben reproduzierbar.** Dieselbe Textfassung (keine zweite entsteht), derselbe Text, dieselben Zeichenpositionen; die Prüfung des Speichers (`verify`) findet jedes Zitat wieder; `reextract` meldet dieselbe Textfassung. Sie hängen nicht an Docling. |
| Suchindex | wird für das Original **als Ganzes ersetzt**: kein Chunk und keine Chunk-Kennung der alten Version bleibt, keine Mischung. Nichts aus dem alten Index wird dem neuen Text zugeordnet. Vorher fand die Suche »compelling« nicht, nachher ja. |
| Erkennbarkeit | Der Eintrag trägt Docling-Version und Verarbeitungsschlüssel; vor der neuen Verarbeitung weicht der Schlüssel vom heutigen ab, und `process` verarbeitet neu statt »unverändert« zu melden. |
| Original | dieselben Bytes. |

Bekannte Lücke, nicht geändert: `documents status` zeigt nicht eigens an, welche Einträge mit einer früheren
Docling-Version entstanden sind; die Version steht je Dokument im Eintrag. Nach dem Mergen behalten bereits
verarbeitete PDFs ihre alten Chunks, bis sie neu verarbeitet werden (`documents rebuild --reprocess`). Die
eingefrorene Prüfoberfläche (`review`) speichert Bewertungen zu Chunk-Kennungen; nach einer neuen Verarbeitung
gibt es diese Kennungen nicht mehr. Beides ist eine Anzeige für einen späteren Schritt, kein stiller Fehler:
Belege sind davon nicht berührt.

### 13.5 Grenzen G2 bis G4: durch K0 nicht verschlimmert

| | alt (2.95.0) | neu (2.154.0) |
|---|---|---|
| G2, Nummern von Aufzählungen in 20/1 (»a)«, »b)«, »c)«, »(1)« bis »(4)«) | alle 7 fehlen | 6 fehlen, »(3)« ist da |
| G3, Tabelle 4 in 20/15000 | 2 Zellen mit Text der Nachbarzeile, dazu fehlende Wörter in 3 Zellen | 2 Zellen mit Text der Nachbarzeile, Wortlaut vollständig |
| G4, Absatz über den Seitenwechsel mit nur einer Seite | 20/15000: 1; neue Fixture: 1 | 20/15000: 0 (wird geteilt); neue Fixture: 1 |

G1 (Inhaltsverzeichnis) ist in beiden Versionen gleich. Keine der Grenzen ist durch K0 schlechter geworden,
zwei sind etwas besser. Sie bleiben **bestehende Qualitätsgrenzen für einen späteren Schritt**; in K0 ist dazu
nichts geändert. Was sie beheben würde, zur Einordnung: G1 und G2 brauchen die Übernahme weiterer Angaben von
Docling (Verzeichnis als eigene Blockart, Aufzählungszeichen), G4 mehrere Seiten je Block, G3 liegt in Doclings
Tabellenerkennung.

### 13.6 Ergebnisse

- **Bestehende Tests:** keiner entfernt, abgeschwächt oder übersprungen. Geändert sind nur Tests, die in diesem
  PR entstanden: die Tests der Seitenzahl-Regel (jetzt mit Position) und der Vergleich im Test mit echtem
  Docling (verschärft).
- **Produktivcode:** nur `documents/extract.py`, die Regel aus 13.1.
- **Suite und Workflows** auf Commit `7b24e4a` (Code und Tests dieser Runde; der Commit danach trägt nur diese
  Tabelle nach):

  | Prüfung | Ergebnis |
  |---|---|
  | Volle Suite ohne root, Python 3.12.14 | 2039 bestanden, 19 übersprungen |
  | CI (`Python validation`), Lock-Prüfung | grün |
  | Docling-Workflow (Linux, CPU, offline) | 2045 bestanden, 13 übersprungen; 20/15000 mit 80 Blöcken, 4 Tabellen, 30 Chunks |
  | macOS-Workflow (Apple Silicon, Python 3.12.14) | 2045 bestanden, 13 übersprungen |

## 14. Abnahme auf dem Mac

**Stand: noch nicht durchgeführt.** Die folgenden Befehle sind für die lokale Abnahme auf dem Mac des Eigentümers
bestimmt; ihr Ergebnis wird hier gesondert nachgetragen. Der macOS-Workflow auf GitHub (Abschnitt 13.6) ersetzt
sie nicht. Der Zweig des PRs ist gemergt; die Abnahme läuft auf `main` ab Commit `d519440`.

```bash
git fetch origin && git checkout main && git pull --ff-only
```

```bash
uv sync --locked --group documents
```

```bash
uv run --locked --group documents python -c "from importlib.metadata import version as v; print('docling', v('docling'), 'pillow', v('pillow'), 'soupsieve', v('soupsieve'))"
```

```bash
uv run --locked --group documents pytest -q
```

Erwartet: `docling 2.154.0 pillow 13.0.0 soupsieve 4.1.3`, Suite grün. Zwei Tests der Fallaufnahme
(`test_bundestag_hearings.py`, `test_ministry_consultation.py`) brauchen `pdftotext`; ohne poppler
(`brew install poppler`) melden sie „no text“ und scheitern. Das hat mit K0 nichts zu tun, fiel aber im ersten
macOS-Lauf dieses PRs auf, weil der Workflow poppler nicht installierte (jetzt ergänzt). Die echten Docling-Tests laufen nur
mit lokal vorhandenen Modellen (`OI_DOCLING_ARTIFACTS`, siehe `docs/documents.md`). Falls ältere Modelle
vorhanden sind:

```bash
uv run --locked --group documents docling-tools models download layout tableformer -o "$OI_DOCLING_ARTIFACTS"
```

```bash
uv run python scripts/check_vulnerabilities.py
```

Erwartet: nur die Einträge zu transformers und pytest aus Abschnitt 6 (Ende mit Code 1).

Vergleich der Extraktion mit eigenen Dokumenten (schreibt nur die genannte Datei):

```bash
uv run --locked --group documents python scripts/compare_extraction.py export /tmp/neu.json fixtures/documents/sample-report.pdf fixtures/documents/hyphenated-pages.pdf
```

## 15. Nach dem Abschluss

- **Offene Qualitätsgrenzen:** G1 bis G4 (Abschnitte 8 und 13.5) stehen in Issue #187. Sie werden in K0 und in
  den Korrekturschritten K1 bis K3a nicht umgesetzt.
- **Keine automatische Neuverarbeitung.** Bereits verarbeitete PDFs behalten ihre Chunks aus der früheren
  Docling-Version. Eine Neuverarbeitung (`documents rebuild --reprocess`, oder `documents process` für ein
  einzelnes Original) ersetzt alle Chunks eines Originals und damit ihre Kennungen; Bewertungen der
  eingefrorenen Prüfoberfläche hängen an diesen Kennungen (Abschnitt 13.4). Sie erfolgt deshalb später,
  kontrolliert und unter Berücksichtigung der vorhandenen Chunk-Bewertungen, nicht als Folge dieses Merges.
  Zitatbelege und Quellenmarken sind davon nicht berührt.
- **Netzwerkfreigaben der Cloud-Umgebung** `open-intelligence` (Entwicklungsumgebung für Agenten-Sitzungen, nicht
  das Produkt; Stand 29.11.2026). Paketregister wie PyPI sind über die Grundeinstellung erreichbar. Zusätzlich
  freigegeben sind genau zwei Hosts:

  | Host | Zweck |
  |---|---|
  | `download.pytorch.org` | Index der CPU-Bauarten von PyTorch. `pyproject.toml` bezieht torch und torchvision für Linux von dort (`[tool.uv.sources]`); ohne den Host scheitern `uv lock` und die Installation der Gruppen `documents` und `embeddings`. |
  | `download-r2.pytorch.org` | Speicherort, auf den dieser Index für die Paketdateien weiterleitet. |

  Die für den PDF-Vergleich vorübergehend freigegebenen Hosts `huggingface.co`, `us.aws.cdn.hf.co` und
  `dserver.bundestag.de` sind am 28.11.2026 wieder entfernt. Ein erneuter Vergleich mit echten Modellen und
  Drucksachen (Abschnitt 8) braucht sie wieder. Die Anwendung selbst lädt zur Laufzeit nichts von diesen Hosts.

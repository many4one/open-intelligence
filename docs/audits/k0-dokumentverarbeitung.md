# K0: Schwachstellen der optionalen Dokumentverarbeitung

| | |
|---|---|
| Schritt | K0 des [Korrekturplans vor C2.4](korrekturplan-vor-c2-4.md), Befund B-30 des [Auditberichts](architecture-audit-after-c2-3.md) |
| Prüfdatum | 28.11.2026 |
| Ergebnis | Pillow 12.3.0 → 13.0.0, Docling 2.95.0 → 2.154.0, soupsieve 3.0.4 → 4.1.3. Für die Gruppe `documents` bleibt ein Paket mit bekannten Einträgen: transformers 5.8.1, nach der Konfiguration nicht erreichbar (unten). |

## 1. Was abgefragt wurde

- **PyPI je Paket und Version** (OSV-Einträge) für alle gesperrten Pakete, vor und nach der Änderung:
  `scripts/check_vulnerabilities.py` (neu, nur Standardbibliothek).
- **Advisory-Listen auf GitHub vollständig**, jede Einzelseite gelesen: docling (43 Advisories auf 5 Seiten),
  docling-core (8), docling-parse (0), docling-ibm-models (0). Kein Advisory nennt eine behobene Version über
  2.154.0, keines ist ohne behobene Version.
- **Pillow:** PyPI meldet für 12.3.0 58 Einträge, für 13.0.0 keinen. Die Advisory-Liste von Pillow wurde nur
  auf der ersten von sieben Seiten gelesen; maßgeblich ist hier die Abfrage je Version.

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
- **PDF mit Modellen** im Workflow `documents-docling.yml` (CPU, offline nach dem Laden der Modelle, Lauf
  46190288398 zu PR #186), verglichen mit dem letzten Lauf unter Docling 2.95.0 (PR #164):

  | Datei | Blöcke vorher | Blöcke nachher | Tabellen | Chunks |
  |---|---:|---:|---|---|
  | sample-report.pdf | 9 | 8 | 1, gleich | 4, gleich |
  | sample-report.docx | 7 | 7 | 1, gleich | 4, gleich |
  | 2000001.pdf | 23 | 23 | 0, gleich | 2, gleich |
  | 2015000.pdf | 80 | 87 | 4, gleich | 30, gleich |
  | 2100001.pdf | 15 | 15 | 0, gleich | 2, gleich |

  Zwei PDFs werden also anders in Blöcke geteilt (neues Layout-Modell in docling-ibm-models 4), bei gleicher
  Zahl von Tabellen und Chunks. **Welche Blöcke sich unterscheiden, habe ich nicht verglichen**: Die Modelle
  sind in der Entwicklungsumgebung nicht ladbar, und der Workflow gibt nur Zählwerte aus. Die echten
  Docling-Tests (Überschriften, Tabelle, Seiten eines PDFs; Textfassung in der Redaktion) bestehen unverändert.
  Folge für den Bestand: Ein bereits verarbeitetes PDF behält seine Blöcke; erst eine neue Verarbeitung teilt
  anders. Zwei neue Hinweise von Docling (`force_full_page_ocr`, `generate_table_images` veraltet) kommen aus
  Docling selbst, nicht aus unserem Aufruf.
- **Volle Suite** ohne root unter Python 3.12.14: 1961 bestanden, 16 übersprungen. Im Workflow mit echtem
  Docling: 1964 bestanden, 13 übersprungen.
- **Offline:** dieselben vier Dateien mit gesperrtem Netz (jeder Verbindungsaufbau und jede Namensauflösung
  scheitert): keine Netzversuche, keine neuen Dateien im temporären Verzeichnis des Systems. Für PDF mit
  Modellen nicht lokal geprüft; der Workflow läuft dafür mit `HF_HUB_OFFLINE=1`.
- **macOS:** Für alle geänderten Pakete enthält `uv.lock` Wheels für macOS arm64 und Python 3.12. Lauf
  `mac-check.yml` auf macOS 15 (Apple Silicon, Python 3.12.14, Lauf zu PR #186): Installation beider Gruppen
  in Ordnung, Suite mit echtem Docling 1964 bestanden, 13 übersprungen; drei PDFs auf CPU und Apple-GPU mit
  gleichem Text und gleicher Zahl von Chunks wie unter Linux. Die Messung der Embeddings fiel dort aus, weil kein
  Korpus-Artefakt mehr vorliegt; das berührt K0 nicht. Der Lauf ersetzt nicht die Abnahme auf dem eigenen Mac.

## 8. Abnahme auf dem Mac

```bash
git fetch origin && git checkout claude/awesome-heisenberg-r3kgb3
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
macOS-Lauf dieses PRs auf, weil der Workflow poppler nicht installierte (jetzt ergänzt). Die drei echten Docling-Tests laufen nur
mit lokal vorhandenen Modellen (`OI_DOCLING_ARTIFACTS`, siehe `docs/documents.md`). Falls ältere Modelle
vorhanden sind:

```bash
uv run --locked --group documents docling-tools models download layout tableformer -o "$OI_DOCLING_ARTIFACTS"
```

```bash
uv export --locked --all-groups --all-extras --no-emit-project --no-hashes -o /tmp/req.txt && uv run python scripts/check_vulnerabilities.py /tmp/req.txt
```

Erwartet: nur die Einträge zu transformers und pytest aus Abschnitt 6.

# E7a abgeschlossen: Original-PDF-Extraktion

**Empfehlung: begrenztes E7b mit Poppler `-layout` und der bereits gemessenen Lesereihenfolge als Referenz. Die unveränderte Docling-Standardprojektion ist als primäre Eingabe ungeeignet. Tika funktioniert vollständig, liefert hier aber keine Seitenlokatoren. Kein Produktionsurteil.**

Issue #80; Draft-PR #81 auf main 7ae36fc. Inventar zuerst (1830e07), Methode vorab fixiert (556217d). E6 #79 bleibt ungemergt. Keine Suche, kein Chunking, keine Embeddings/LLM-Aufrufe, kein E7b, keine Änderungen an Produktivcode oder Gold.

## Grundgesamtheit und Herkunft

Acht amtliche Bundestags-PDFs mit insgesamt **61 Seiten**. Im tatsächlichen restaurierten Originalstore lagen vor Beginn 8/8 DIP-Textoriginale, aber **0/8 PDFs**. Die acht fehlenden PDFs wurden in Actions über den vorhandenen DIP-Adapter beschafft; alle offiziellen URLs, DIP-IDs, Berechtigungen, MIME/Magic, gemeldeten/eigenen MD5 und SHA-256 wurden geprüft. Keine fehlende Quelle wurde ausgelassen. input-manifest.json bindet jede Datei an Retrieval-ID, Quelle, Nutzungsbedingungen und unveränderte DIP-Textidentität.

Gold unverändert: **96 bestätigte span_id, 101 Span-Frage-Paare, 95 verschiedene Dokument/Zitat-Paare**. G4/G14 haben denselben Wortlaut im selben Dokument und zählen primär wie im Gold als zwei IDs, nicht als zwei unabhängige physische Belege. Deduplizierte Dokument/Zitat-Werte: A 94/95, B 93/95, C 51/95. Wiederverwendung über Fragen vergrößert den Nenner nicht.

Die unabhängige vorhandene PDF-Verifikation über beide Poppler-Lesarten findet **alle 96/96** Goldstellen: 93 als EXACT_MATCH-Klasse (L0–L2), 3 als nachgewiesene MATCH_WITH_RUNNING_HEADERS (L3). Alle haben in diesen beiden Lesarten eine eindeutige Seitenlokalisation. Für diese 96 Stellen ist damit kein DIP-vs-PDF-Inhaltsdefizit beobachtet; dies ist ein Wortlautbefund, keine Wahrheits-/Semantikprüfung.

## Vergleich der festen Verfahren

| Methode | Dokumente / Goldstellen gemessen | Wortlaut L0–L3 | exakt L0 | nur normalisiert | zusätzliche native Tabellenzeilen |
| --- | --- | --- | --- | --- | --- |
| A Poppler 25.03.0, -layout | 8/8 · 96/96 | 95/96 | 4/96 | 91/96 | not_provided |
| B OpenSearch/Plugin 3.9.0, Tika 3.2.2 | 8/8 · 96/96 | 93/96 | 10/96 | 83/96 | not_provided |
| C Docling 2.95.0, unveränderte Defaultprojektion | 8/8 · 96/96 | 52/96 | 52/96 | 0/96 | 37/37 Gold-Tabellenzeilen |

L0 bedeutet exakte Zeichenfolge **im jeweiligen Export**, keine Original-PDF-Byteverifikation. C glättet bereits bei der Projektion Leerraum, A erhält Layoutumbrüche; die L0-Zahlen allein sind deshalb kein fairer Extraktorqualitätssieger. Die 37 nativen Tabellenfunde werden nicht in den Wortlautrecall des serialisierten C-Texts hineingerechnet. Exakte/normalisierte Treffer, Stellen-/Seitenstatus, Tabellenzellen, Fragmentierung, Kontextanker und DIP-/PDF-Vergleich stehen je span_id in gold-spans.json.

## Konkrete Befunde: Inhalt, Struktur und Seiten

**Tabellen:** Alle 37 Gold-Tabellenstellen finden sich in nativen C-Zeilen, aber keine als zusammenhängendes Zitat im Standardtext. Ursache ist die Darstellung `Zellenlabel | Zahl` gegenüber dem Goldwortlaut `Zellenlabel Zahl`; die Zahlen werden streng an Wort-/Zahlgrenzen geprüft. Das ist nachgewiesener Serialisierungs-/Strukturunterschied, kein belegter Verlust dieser Zellinhalte. Native Zeilen-/Zellpositionen bleiben im vollständigen Export erhalten. Das bestätigt nicht automatisch die visuelle Korrektheit jeder Tabellenzuordnung.

**Sieben weitere C-Nichtfunde:** G13 (`Anrechnungsbzw.` statt `Anrechnungs- bzw.`), G37 (`BMF -Schreibens` / `Cum-Cum -Transaktionen`), G42 (`Cum-CumGestaltungen`), G44/G52 (`Cum/ Cum-…`) sowie G53/G55 (einfache statt doppelter Anführungszeichen). Vollständige Texte und konkrete Vergleichsausschnitte sind gesichert. Dies sind Zeichen-/Trennungs-/Typografieabweichungen; daraus folgt nicht, dass die jeweiligen Beträge, Aussagen oder die ganze inhaltliche Fundstelle fehlen. Die festgelegten L0–L3-Regeln werden nicht nachträglich zugunsten dieser Funde erweitert.

**Seitenwechsel:** A verfehlt im -layout-Text G58, während die vorab registrierte Lesereihenfolge denselben Wortlaut auf L3 findet. B verfehlt G4/G14 und G58: Drucksachenköpfe beziehungsweise Fußnoten-/Linktext unterbrechen die Passage, und der Tika-Gesamttext liefert keine nachgewiesenen Seitenmarken für die bestehende L3-Regel. Die Ausschnitte zeigen vorhandene Textteile; die Nichtfunde belegen keine vollständige Löschung des fachlichen Inhalts. Keine Kopf-/Fußzeile wird automatisch aus den Originalexports gelöscht.

**Fußzeilen:** 22 native `page_footer`-Items werden nicht in den C-Standardtext übernommen. Alle sind im unabhängigen PDF-Textlayer auffindbar und haben keinen strengen Artefaktnachweis. Darunter stehen bei sechs Antworten auf Seite 1 einmalige Angaben wie „Die Antwort wurde namens der Bundesregierung … übermittelt.“ Das ist ein konkret belegter Projektionsverlust außerhalb der 96 gelabelten Zitate. Die Items liegen schon **außerhalb des Default-Iterators**; `_SKIP_LABELS` ist eine zusätzliche Ausschlussregel. Nur dieses Set zu entfernen würde den beobachteten Verlust nicht beheben. Bei den sieben C-Gold-Nichtfunden ist kein Treffer allein in ausgelassenen Items nachgewiesen; diese Ursachen nicht vermischen.

**Mehrseiten-Provenienz:** 16 emittierte C-Textitems besitzen mehrere native prov-Seiten; die unveränderte Projektion übernimmt jeweils nur prov[0].page_no. Konkrete Goldfehler: G4/G14 und G58 erhalten Default-Seite 2, obwohl die unabhängige Referenz Seite 2–3 belegt. Von 52 C-Wortlautfunden stimmen daher nur **49 Default-Seitenangaben** mit der Referenz überein; „52 eindeutige Seitenreferenzen“ im rohen Producer-Zähler ist kein Beleg für 52 korrekte physische Lokalisierungen. location-audit.json führt Defaultreferenz, native Kandidatenseiten und unabhängige Referenz getrennt auf. Native BBoxes/provs sind Modelllokatoren, keine verifizierten PDF-Byteoffsets.

**Strukturabdeckung:** A exportiert Text für 61/61 Seiten und die BBox-/Tagged-Diagnostik, aber keine semantischen Überschriften-/Tabellen-/Listenobjekte. B liefert nur Gesamttext und Extraktionsmetadaten: Seiten, Abschnitte, Tabellen und Listen bleiben not_provided. C erkennt 41 Überschriften, 9 Tabellen und 176 Listenitems. 40/41 erkannte Überschriftentexte sind in der unabhängigen Referenz wiederauffindbar; ein Titel enthält `Cum-CumGeschäften` statt der getrennten Originalform. Default-Blöcke repräsentieren 57/61 Seiten; native Items 60/61, das native Dokument meldet 61/61 PDF-Seiten. Ein vollständiger Struktur-Gold fehlt: Diese Zähler sind **keine** globale Überschriften-/Tabellenrecall-Quote. Nicht repräsentierte Seiten oder Bilder dürfen nicht als inhaltlich leer erklärt werden.

## Ressourcen und Vollständigkeit

Quoten: je 2 CPUs; Tools-Client 512 MiB, Docling 4 GiB, OpenSearch 2 GiB mit 768 MiB Heap. Interne Netze, keine Hostports, Quellen und Modelle read-only. Jeder A/C-Originaltest lief im eigenen Prozess; keine OCR und keine unbeabsichtigten Remote-Services. Versionen, echte Image-IDs, Modell-Dateihashes, Plugin-JAR-Hashes und Pipeline-Readback sind gesichert.

| Methode, Summe über acht PDFs | Worker-Wall s | Worker-/Child-CPU s | höchste Self-RSS MiB | höchste Worker-cgroup-Spitze MiB | UTF-8 Volltextbytes | vollständige JSONbytes |
| --- | --- | --- | --- | --- | --- | --- |
| A | 37.733 | 37.592 | 44.97 | 38.58 | 190110 | 1448247 |
| B | 2.266 | 0.388 | 30.96 | 18.93 | 181143 | 383398 |
| C | 312.913 | 463.762 | 2038.66 | 1729.25 | 161226 | 1717838 |

A enthält zusätzlich beide Lesarten, BBox-/Tagged- und Randdiagnostik; C enthält Modellladen und nativen Auditexport pro Original. B-Workerwerte schließen die JVM aus: zusätzlich beobachtetes Server-CPU-Delta **3,615 s**, maximale RAM-Stichprobe **1175,98 MiB**, kumulierte Server-cgroup-Spitze **1179,70 MiB** einschließlich Startup und Smoke. Diese Serverpeaks sind nicht einem einzelnen PDF zuzurechnen. Stichproben können Spitzen verpassen; Self-RSS und cgroup sind verschiedene Zähler und werden nicht summiert. Wall-/CPU-Messungen sind einzelne feste Läufe und keine belastbare Verteilung oder Produktionskostenprognose. Alle Einzelwerte und Messgrenzen: documents.json und Dispatcher-Dateien im Vollarchiv.

Tika hat **keinen Binärindex** angelegt; nur _ingest/pipeline/_simulate wurde verwendet. Der synthetische Langtest ergibt **149983 Zeichen**, enthält die Endmarkierung und liest `indexed_chars=-1` aus der realen Pipeline zurück. Damit ist das Standardlimit 100000 im getesteten Pfad ausgeschlossen. Eine Inputgrenze von 16 MiB und Outputgrenze von 16 Mio Zeichen bleibt aktiv. Plugin-/Tika-Versionen, ursprünglicher Fehler und korrigierte DSL: versions-and-cutoff-proof.json, B-compatibility.json und TRANSPORT_REPAIR.md.

Docling-Libraries: docling 2.95.0, docling-core 2.104.0, docling-ibm-models 3.15.0, torch 2.14.1+cpu, torchvision 0.29.1+cpu, transformers 5.8.1. Layout-/Tableformer-Modelle wurden nur in einem expliziten Actions-Netzwerkschritt heruntergeladen; jede lokale Datei und verfügbare Downloadmetadaten sind in model-manifest.json gehasht. Gebaute Image-IDs werden als Laufidentität gesichert; die gebauten Images selbst sind keine Releaseassets. Ein späterer Neubau muss Versions-/Dateihashes prüfen, bevor Werte als identische Reproduktion gelten.

## Empfehlung für E7b und No-Gos

**Go für ein enges E7b mit A als primärer PDF-Text-/Seitenreferenz**, inklusive unveränderter Lesereihenfolge-Diagnostik. Gründe: vollständige Quellenabdeckung, 95/96 zusammenhängende Layout-Wortlautfunde, 96/96 im unabhängigen Zwei-Lesarten-Befund, explizite Seitenwechsel und geringer gemessener Ressourcenbedarf. Das ist eine Empfehlung für den nächsten beauftragten Untersuchungsschritt, keine neue Produktivarchitektur.

**No-Go für die unveränderte C-Standardprojektion als primäre E7b-Eingabe.** Native Tabellen und Provenienzen sind nützlich und sichern die Inhalte, aber die getestete Projektion verwirft einmalige Fußzeilen, reduziert Mehrseitenprovenienz und ändert Zellserialisierung/Zeichen. Ein späteres E7b müsste diese Eigenschaften ausdrücklich experimentell behandeln; E7a ändert den Produktivcode dafür nicht. B ist technisch funktionsfähig, für einen seitenorientierten E7b-Einstieg wegen fehlender Seitenlokatoren und drei unterbrochener Zitate hier weniger geeignet.

E7a belegt nicht, dass die bisherige DIP-Textextraktion generell unbrauchbar ist. Alle 96 Goldstellen sind in DIP und in der PDF-Referenz nachgewiesen. Die bisherige fehlende Seiten-/Überschriftenstruktur ist eine eigene Schwäche. Ob andere Extrakte nach Chunking mehr relevante Suchpassagen liefern, ist **nicht gemessen**; es gab keinerlei Ranking oder neuen Retrieval-Goldvergleich. Semantische Unterstützung und Wahrheit wurden nicht automatisch bestätigt.

## Dauerhafte Belege und Durchführung

- Vollständige Texte, native JSON-Exporte, echte Locator-/Strukturdaten, Fixture-Belege und Ressourcen: https://github.com/many4one/open-intelligence/releases/tag/e7a-pdf-extraction-41468708703 (`full-outputs.tar.gz`, SHA-256 `09719490bc31a0994b3197163da2d3ffb2013e6ebbb89e4c041917aec0f2dac0`).
- Offizielle unveränderte PDF-Originale: derselbe Release, `pdf-originals.tar.gz`, SHA-256 `53e9ae2a25be097553194b7ca74f0248d3fee3d94129577a168dae13cd4c5c24`. Je PDF eigene MD5-/SHA-Bindung in input-manifest.json.
- Die ursprüngliche A/C-Version bleibt unverändert in e7a-pdf-extraction-41465586638 erhalten. A/C wurden bei der B-Wiederaufnahme nicht neu extrahiert; 48 Outputdateien und alle bisherigen Zielmetriken stimmen exakt überein.
- Dauerhaft im Branch: 96 Gold-Einzelzeilen, Dokumentmetriken, Inventar, Codeaudit, Locator-/Nichtfunddiagnostik, Versionen/Modelldigests, finale Zusammenfassung und SHA256SUMS. Die rohe Producer-Zusammenfassung und Prüfsummen sind als producer-RESULTS.md / producer-SHA256SUMS erhalten. Kein Vertrauen allein auf befristete Actions-Artefakte.
- Attribution: Deutscher Bundestag/Bundesrat – DIP, jeweilige BT-Drucksache. Extrakte sind gekennzeichnete maschinelle Ableitungen; PDF-Originale bleiben bytegleich. Keine Modelle oder Zugangsdaten wurden als Releaseassets veröffentlicht.

Actions: Inventar 41462031063; abgebrochene Vorbereitung 41464770246 (Compose-Quota-Typprüfung, vor den Extraktionstests); erfolgreicher A/C-Lauf 41465586638 mit blockiertem B-Fixture; reine Fehlerinspektion 41467898339; erfolgreiche B-Wiederaufnahme 41468708703; reine Auswertung gespeicherter Exporte 41470012566. Drei echte Extraktoren, je ein abgeschlossener Acht-PDF-Durchlauf. Keine goldgesteuerten Varianten oder Wiederholung von A/C. Der ursprüngliche B-Smoke scheiterte reproduzierbar, weil 3.9.0 den attachment-Parameter remove_binary nicht unterstützt. Ein nachgeschalteter nativer remove-Prozessor behebt nur die Binärfeldentfernung; derselbe Tika-Parser und indexed_chars=-1 bleiben unverändert.

Validierung: 677 Anwendungstests bestanden, 27 optionale übersprungen; fünf neue Grenztests für fehlende Originale, MD5-/SHA-Abweichung, Abschneidung, mehrdeutige Seiten-/Textfunde, exakte vs normalisierte Zitate und Tabellenserialisierung bestanden. Alle Methoden bestehen ihre Fixture-Prüfung; B zusätzlich den Langtest. Geschützte Produktiv-/Gold-Dateien unverändert, automatische Container-/Netz-/Volume-Bereinigung.

**E7a ist abgeschlossen. Draft bleibt ungemergt; E7b wurde nicht gestartet.** Acht bekannte Dokumente und dieselben Entwicklungsfragen erlauben keine allgemeine Qualitäts- oder Produktionsfreigabe.

# E7a: festgelegter Extraktionsvergleich, Issue #80

Ausgangspunkt main 7ae36fc. Keine Änderung von src/, Gold, Chunk-IDs,
Produktiv-Compose oder Suchverfahren. E6 #79 bleibt ungemergt. Kein E7b.

## Inventar vor Implementierung

Actions-Inventar 41462031063, dauerhaft committed 1830e07: acht verifizierte
DIP-Textoriginale, **0/8 PDF-Originale** im tatsächlich restaurierten Korpus
corpus-2026-10-26. Quelle/IDs/Hashes/fehlende Bytes in
results/inventory-before.json. Auf Repo-Metadaten wurde nicht vertraut.

## Feste Eingaben und Verfahren

Alle acht Dokumente aus eval/gold/v1/documents.json, in dessen Reihenfolge.
Gold-MANIFEST SHA-256 57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446,
96 bestätigte eindeutige span_id. Mehrfachverwendung für Fragen wird nicht als
zusätzliche Fundstelle gezählt; zusätzlich die Anzahl Span-Frage-Paare melden.
Beschaffung ausschließlich Actions, bestehender DIPConnector/collect/OriginalStore,
offizielle URL muss zum Goldmanifest passen. Bestehende Bytes zuerst verwenden;
beschädigte/widersprüchliche Originale nicht still ersetzen. MD5 von DIP zwingend
gegen eigene Bytes, SHA-256, MIME/Magic, Seitenzahl, Scope und READ/PROCESS prüfen.
Fehlende/ungültige Quellen bleiben als Coverage-Lücke für alle drei Methoden
sichtbar; keine selektive Erfolgsquote und E7b No-Go.

A: Poppler pdftotext -layout -enc UTF-8; zusätzlich reading order und das vorhandene
read_pdf/locate_in_pdf als PDF-Diagnostik. Keine Entfernung von Seitenrändern aus
dem Export. Seiten aus echten Formfeeds, BBox-/Tagged-Referenzen getrennt.
B: OpenSearch 3.9.0 mit echtem ingest-attachment. Basisimage identisch digestgebunden
wie #72/#73: sha256:3b55f6b6249cfdb92b52ee59adc8a266203ba9ef9f5d82544fad6f1af2f3609e.
Plugininstallation nur im Actions-Build; Image-ID, Plugin-Descriptor, JAR-Hashes und
Tika-Versionen sichern. _ingest/pipeline/_simulate mit Base64 einer unveränderlichen
PDF-Kopie, indexed_chars=-1 explizit, remove_binary=true. Kein Index/Suchranking.
Pipeline-Rücklesen plus Smoke-Text über 100000 Zeichen und vollständiges erwartetes
Ende validieren; stiller Standard-Cutoff ist ein Fehler. Maximal 16 MiB PDF,
Textoutput maximal 16 Mio Zeichen, 2 GiB Serverlimit/768 MiB Heap, 2 CPUs.
Tika-Gesamttext bekommt keine erfundenen Seiten/Abschnitte/Tabellen.
C: vorhandenes extract(..., ExtractionConfig(ocr=False, device='cpu')) unverändert,
Docling aus bestehendem locked documents-Dependency-Group. Ein Downloadschritt
für layout/tableformer, danach interne Runtime-Netze und HF_OFFLINE, remote_services
aus. Keine OCR-Variante in E7a; nachgewiesene Scans als No-Go/gesonderten Bedarf
melden. Modelle vor Verarbeitung per Datei-SHA-256/Downloadmetadaten erfassen,
Versionen und Clientimage-ID sichern. Maximal 4 GiB/2 CPUs und 1200 s pro PDF.

Zuerst je Methode die bestehende freigegebene sample-report.pdf-Fixture, danach
die acht echten PDFs. Kann eine Methode technisch nicht starten, reproduzierbaren
Blocker und 0/8 Coverage ausweisen, kein Ersatzextraktor. Keine Parameteroptimierung.
Technische Reparaturen dürfen fertige Original-/Methodenergebnisse wiederverwenden.

## Export und Codeaudit

Pro PDF/Verfahren ganzer Text, versions-/hashgebundener JSON-Export, echte
Locatoren, Struktur-/Seiteninformationen soweit nativ verfügbar, Warnungen und
not_provided für fehlende Fähigkeiten. Textpositionen im Export sind **keine**
PDF-Byteoffsets. Tika-Metadaten unverändert, Poppler-Lesarten separat.
Docling einmal konvertieren; durch Wrapper das echte native Document erhalten,
Default-extract unverändert benutzen. Gesamten nativen Export sichern.
Diagnose allein auf diesem selben Konvertierungsergebnis: alle Text-/Tabellenitems
mit sämtlichen prov-Seiten/BBoxes, Mitgliedschaft im Default-Iterator und
_SKIP_LABELS. Ganze Texte von ausgelassenen page_header/page_footer/picture-Items
gesondert erfassen, nicht nachträglich in C-Qualitätswerte mischen. Einmalige
Fußnoten nicht als irrelevant behandeln. Mehrprovenienz-Items und die Reduktion
auf prov[0].page_no pro Item zeigen; Vergleich nativer vs übernommener Seiten.

## Goldbasierte Extraktionsauswertung, kein Retrieval

Eingefrorene Goldzitate und table.caption mit bestehenden find_all/whole_numbers
und L0–L3 prüfen. L0 exakt, L1–L3 normalisiert bleiben getrennt; kein normalisierter
Text wird als Originalwortlaut ausgegeben. L3-Kopfzeilenbefund nach bestehender
strenger PDF-Regel klassifizieren, keine ungeprüfte Footer-Löschung. Vorhandene
locate_in_pdf und Nachweise aus read_pdf separat vollständig sichern.
Jede Goldstelle genau einmal pro Methode; fehlende Methode/Quelle zählt als
nicht gemessen, nicht als erfolgreich. Strenge Caption-/Zahlenprüfung primär.
Zusätzliche Diagnose: Zitat ohne Caption, Fragmentabdeckung seiner unveränderten
Satzteile (Punkt/Semikolon; mindestens 20 Zeichen) in Originalreihenfolge,
einzelne Tabellencell-/Captionbefunde und Tabellenzeilenkontext. Fragmentfund ist
kein vollständiger Wortlautnachweis und keine automatisch bestätigte Semantik.
Seiten nur aus expliziten native-provs/Formfeeds, Mehrfachtreffer mehrdeutig;
Tika ohne Seitenmetadaten bleibt page not_provided. Vergleich zum gespeicherten
DIP-Text: dortiger Wortlautbefund, unabhängiger Poppler-PDF-Befund und jeder
Extraktorbefund getrennt. Nichtfund bei einem Extraktor bei Fund in einer anderen
PDF-Lesart = Hinweis auf Extraktor-/Reihenfolgeverlust, kein Beweis über den
PDF-Bildinhalt. Verlust nur der Caption-/Seiten-/Tabellenstruktur gesondert.

## Ressourcen, Haltbarkeit, Entscheidung

Feste Reihenfolge Dokumentmanifest; je Original ein Prozess für A/C mit
wall/CPU/Peak-RSS, Runtime ohne externes Netz und ohne Hostports. B pro Request
wall, cgroup CPU-Delta, gesamter Serverpeak und gemessene RSS-Stichproben;
keine Behauptung, kumulierte JVM-Peaks gehörten nur einem Dokument. Explizite
Containerquoten, Outputbytes und gegebenenfalls Indexgröße (B kein Index).
Setup/Modelldownload/Smoke getrennt. Versionen, Image-/Modell-/PDF-Digests sichern.

Kompakte Messungen/96-Stellen-Zeilen/Audits/Checksums dauerhaft im PR-Branch;
vollständige, zugelassene öffentliche Extrakte und unveränderte offizielle PDFs
mit DIP-Provenienz in einem eigenen unveränderlichen Experiment-Prerelease mit
SHA256SUMS. Bestehende Releases werden nicht verändert. Modelle/Geheimnisse sind
keine Releaseassets. Veröffentlichte Texte als maschinelle Ableitungen mit
Attribution kennzeichnen; PDF-Originale bytegleich. Credentialscan vor Upload.
Actions-Artefakt ist zusätzliche Hilfe, keine einzige dauerhafte Ablage.

Empfehlung für E7b ausschließlich aus beobachteter Fundstellen-/Strukturqualität,
Kosten und belegten Einschränkungen. Kein allgemeiner Qualitätssieger aus acht
bekannten Dokumenten, keine semantische Wahrheitsprüfung, kein Retrievalurteil.
Fehlende Quelle oder unmessbare Vollständigkeit => No-Go begründet. Nach E7a stoppen.

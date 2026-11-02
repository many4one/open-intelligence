# E7a: Original-PDF-Extraktion

Grundgesamtheit: 8 Bundestagsdokumente, 96 bestätigte eindeutige Goldstellen, 101 Span-Frage-Paare. Mehrfach verwendete Stellen zählen einmal.

Tatsächlich verfügbare, MD5-/SHA-geprüfte Originale: 8/8. Vor Beschaffung: 0/8 PDFs, 8/8 verifizierte DIP-Textoriginale (Inventarlauf 41462031063).

A = Poppler -layout; B = OpenSearch ingest-attachment/Tika, indexed_chars=-1; C = unveränderte Docling-Standardprojektion ohne OCR. Keine Suche, kein Chunking oder E7b.

| Methode | verarbeitete Dokumente | gemessene Goldstellen | Wortlaut L0–L3 / 96 | exakt L0 / 96 | nur normalisiert / 96 | eindeutige Seitenreferenz / 96 | mehrdeutig | nur native Tabellenzeile |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 8/8 | 96/96 | 95/96 | 4/96 | 91/96 | 95/96 | 0 | 0 |
| B | 8/8 | 96/96 | 93/96 | 10/96 | 83/96 | 0/96 | 0 | 0 |
| C | 8/8 | 96/96 | 52/96 | 52/96 | 0/96 | 52/96 | 0 | 37 |

L0–L3 sind die bestehenden streng zahlenbegrenzten Goldregeln; L1–L3 sind kein exakter Wortlaut. L3/mehrdeutige Treffer bleiben manuell zu prüfen. Tika-Gesamttext erhält keine erfundenen Seiten. Tabellencell-/Zeileninhalt ist von serialisiertem Wortlaut getrennt.

## Dokumente, Struktur und Ressourcen

| Dokument | Methode | Status | Textzeichen | Seiten | Headings / Tabellen / Listen | Wall s | CPU s | Self-RSS MiB | Worker-cgroup-Peak MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 20/12988 | A | ok | 4709 | 2 | not_provided/not_provided/not_provided | 1.186 | 1.149 | 37.25 | 32.91 |
| 20/12988 | B | ok | 4357 | not_provided | not_provided/not_provided/not_provided | 0.447 | 0.052 | 30.70 | 18.74 |
| 20/12988 | C | ok | 3436 | 2 | 4/0/8 | 20.796 | 24.319 | 1205.49 | 948.88 |
| 20/14011 | A | ok | 5503 | 2 | not_provided/not_provided/not_provided | 1.165 | 1.154 | 37.44 | 27.69 |
| 20/14011 | B | ok | 5398 | not_provided | not_provided/not_provided/not_provided | 0.215 | 0.048 | 30.63 | 18.83 |
| 20/14011 | C | ok | 4125 | 2 | 4/0/5 | 20.574 | 24.404 | 1204.58 | 949.70 |
| 21/548 | A | ok | 23397 | 8 | not_provided/not_provided/not_provided | 4.711 | 4.702 | 37.25 | 27.00 |
| 21/548 | B | ok | 22421 | not_provided | not_provided/not_provided/not_provided | 0.253 | 0.057 | 30.60 | 18.84 |
| 21/548 | C | ok | 19846 | 8 | 6/0/28 | 36.973 | 53.982 | 1674.74 | 1333.23 |
| 21/915 | A | ok | 62391 | 19 | not_provided/not_provided/not_provided | 13.498 | 13.449 | 44.84 | 38.58 |
| 21/915 | B | ok | 57435 | not_provided | not_provided/not_provided/not_provided | 0.346 | 0.044 | 30.79 | 18.93 |
| 21/915 | C | ok | 53733 | 19 | 8/7/47 | 88.123 | 149.395 | 2038.66 | 1729.25 |
| 21/7322 | A | ok | 12390 | 4 | not_provided/not_provided/not_provided | 2.582 | 2.555 | 37.11 | 37.95 |
| 21/7322 | B | ok | 11868 | not_provided | not_provided/not_provided/not_provided | 0.224 | 0.050 | 30.72 | 18.63 |
| 21/7322 | C | ok | 10272 | 4 | 6/2/14 | 31.678 | 41.949 | 1458.68 | 1324.50 |
| 21/2720 | A | ok | 9608 | 4 | not_provided/not_provided/not_provided | 1.997 | 1.997 | 36.93 | 27.11 |
| 21/2720 | B | ok | 11153 | not_provided | not_provided/not_provided/not_provided | 0.233 | 0.048 | 30.27 | 18.74 |
| 21/2720 | C | ok | 8595 | 4 | 4/0/2 | 25.901 | 34.756 | 1457.52 | 1112.01 |
| 21/226 | A | ok | 5982 | 2 | not_provided/not_provided/not_provided | 1.098 | 1.099 | 37.14 | 26.99 |
| 21/226 | B | ok | 5471 | not_provided | not_provided/not_provided/not_provided | 0.256 | 0.045 | 30.68 | 18.59 |
| 21/226 | C | ok | 4968 | 2 | 3/0/4 | 20.493 | 24.594 | 1204.15 | 859.66 |
| 20/14669 | A | ok | 63186 | 20 | not_provided/not_provided/not_provided | 11.496 | 11.486 | 44.97 | 30.66 |
| 20/14669 | B | ok | 59795 | not_provided | not_provided/not_provided/not_provided | 0.293 | 0.045 | 30.96 | 18.85 |
| 20/14669 | C | ok | 54116 | 20 | 6/0/68 | 68.375 | 110.362 | 1895.08 | 1549.42 |

A-Zeiten enthalten beide Lesarten und BBox-/Tagged-Diagnostik. B-Worker-RSS schließt die JVM aus; Server-cgroup-Stichproben und CPU-Deltas sind in den Dispatcher-Dateien gesichert, kumulierte Peaks sind nicht pro Original isoliert. C lädt je Original im eigenen Prozess die Modelle. Quoten: 2 CPUs; tools 512 MiB, C 4 GiB, Tika 2 GiB/768 MiB Heap. Kein Hostport, interne Runtime-Netze. Keine Latenzverteilung oder Goldoptimierung.

## Kritische Codeprüfung an denselben Konvertierungen

Die Standardprojektion bleibt unverändert. Native Docling-Items, die durch _SKIP_LABELS oder den Default-Iterator nicht erscheinen, sind separat dokumentiert. page_footer bedeutet nicht automatisch irrelevanter Inhalt. Alle Provenienzen bleiben im nativen Export; Default-Block.page übernimmt nur prov[0].page_no.

- 20/12988: 7 ausgelassene Textitems ohne strengen Artefaktnachweis; 0 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2]; Default-Seiten [1, 2].
  Beispiel page_header [1]: Drucksache 20/ 12988
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 12. September 2024 übermittelt.
  Beispiel page_footer [1]: Die Drucksache enthält zusätzlich - in kleinerer Schrifttype - den Fragetext.
- 20/14011: 7 ausgelassene Textitems ohne strengen Artefaktnachweis; 0 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2]; Default-Seiten [1, 2].
  Beispiel page_header [1]: Drucksache 20/ 14011
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 2. Dezember 2024 übermittelt.
  Beispiel page_footer [1]: Die Drucksache enthält zusätzlich - in kleinerer Schrifttype - den Fragetext.
- 21/548: 19 ausgelassene Textitems ohne strengen Artefaktnachweis; 2 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2, 3, 4, 5, 6, 7, 8]; Default-Seiten [1, 2, 3, 4, 5, 6, 7, 8].
  Beispiel page_header [1]: Deutscher Bundestag
  Beispiel page_header [1]: Drucksache 21/ 548
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 18. Juni 2025 übermittelt.
- 21/915: 31 ausgelassene Textitems ohne strengen Artefaktnachweis; 6 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19]; Default-Seiten [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18].
  Beispiel page_header [1]: Deutscher Bundestag
  Beispiel page_header [1]: Drucksache 21/ 915
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 16. Juli 2025 übermittelt.
- 21/7322: 10 ausgelassene Textitems ohne strengen Artefaktnachweis; 1 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2, 3, 4]; Default-Seiten [1, 2, 3, 4].
  Beispiel page_header [1]: Drucksache 21/ 7322
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 20. Juli 2026 übermittelt.
  Beispiel page_footer [1]: Die Drucksache enthält zusätzlich - in kleinerer Schrifttype - den Fragetext.
- 21/2720: 6 ausgelassene Textitems ohne strengen Artefaktnachweis; 1 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2, 3, 4]; Default-Seiten [1, 2, 3].
  Beispiel page_header [1]: Drucksache 21/ 2720
  Beispiel page_header [2]: Drucksache 21/ 2720
  Beispiel page_header [2]: - 2 -
- 21/226: 5 ausgelassene Textitems ohne strengen Artefaktnachweis; 0 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2]; Default-Seiten [1, 2].
  Beispiel page_header [1]: Drucksache 21/ 226
  Beispiel page_header [2]: Drucksache 21/ 226
  Beispiel page_header [2]: - 2 -
- 20/14669: 30 ausgelassene Textitems ohne strengen Artefaktnachweis; 6 emittierte Items mit mehreren nativen Seiten. Native Seiten [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20]; Default-Seiten [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18].
  Beispiel page_header [1]: Drucksache 20/ 14669
  Beispiel page_footer [1]: Die Antwort wurde namens der Bundesregierung mit Schreiben des Bundesministeriums der Finanzen vom 24. Januar 2025 übermittelt.
  Beispiel page_footer [1]: Die Drucksache enthält zusätzlich - in kleinerer Schrifttype - den Fragetext.

## Konkrete Goldabweichungen (vollständige 96 Einzelzeilen in gold-spans.json)

- G4 21/915: {"A": {"found": true, "level": "L3", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}, "C": {"found": true, "level": "L0", "page_status": "unique_page_reference", "interpretation": "wording_present"}}
- G13 21/915: {"A": {"found": true, "level": "L2", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L2", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G14 21/915: {"A": {"found": true, "level": "L3", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}, "C": {"found": true, "level": "L0", "page_status": "unique_page_reference", "interpretation": "wording_present"}}
- G37 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G42 21/915: {"A": {"found": true, "level": "L2", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L2", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G44 21/915: {"A": {"found": true, "level": "L2", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L2", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G52 21/915: {"A": {"found": true, "level": "L2", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L2", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G53 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "extractor_or_reading_order_difference"}}
- G63 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L0", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G64 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L0", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G65 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L0", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G69 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G70 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G71 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}
- G72 21/915: {"A": {"found": true, "level": "L1", "page_status": "unique_page_reference", "interpretation": "wording_present"}, "B": {"found": true, "level": "L1", "page_status": "not_provided", "interpretation": "wording_present"}, "C": {"found": false, "level": null, "page_status": "not_available", "interpretation": "native_table_content_present_serialization_differs"}}

## Entscheidung und Empfehlung für E7b

Vorläufiger Kandidat nach nachgewiesenem Wortlaut und anschließend Seitenreferenzen: **A**. Das ist eine E7b-Eingabeempfehlung für diese acht bekannten Dokumente, keine Produktivfreigabe und kein allgemeiner Extraktionssieger. Strukturqualität, Tabellen und konkrete Auslassungen sind separat zu berücksichtigen; der Abschlussbericht im PR begründet die Wahl anhand der Einzelbefunde.

Ein Nichtfund bei einem Extraktor trotz unabhängigem PDF-Textlayerfund ist ein Hinweis auf Extraktor-/Reihenfolgeverlust. Ein nativer Tabellenzeilenfund bei fehlendem serialisiertem Match ist Struktur-/Serialisierungsverlust, kein belegter Zellinhaltsverlust. DIP-vs-PDF-Unterschiede stehen separat je Stelle. Nicht bewiesen sind semantische Gleichwertigkeit, Wahrheit sowie spätere Chunking-/Retrievalqualität. Keine Fußnoten werden automatisch als irrelevant gelöscht.

Vollständige öffentlich freigegebene maschinelle Ableitungen, native Exporte, offizielle unveränderte PDFs und Ressourcen liegen im gesonderten Experiment-Prerelease mit SHA-256 (release.json). Kompakte Messungen, Goldzeilen und Audit liegen dauerhaft im Branch. Kein Vertrauen allein auf Actions-Artefakte. Attribution: Deutscher Bundestag/Bundesrat – DIP, jeweilige BT-Drucksache; Extrakte sind ausdrücklich maschinelle Ableitungen.

Produktivcode, Goldstandard und alte Chunkidentitäten unverändert. E6 nicht gemergt. Nach E7a stoppen; kein E7b und kein Merge.

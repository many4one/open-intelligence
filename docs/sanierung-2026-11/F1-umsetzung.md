# Phase F1 – Kleinster Recherchepfad: acht Originale → drei Fragen → geprüfte Belege

Isolierte Umsetzung (Paket `src/open_intelligence/research/`, Befehl `open-intelligence answer`)
als Runner für die vier Bedingungen der [Phase-B-Methode](../../experiments/sanierung/phase-b/METHOD.md)
und als erster Schritt der Option 2 aus [Phase E](E-sanierungsoptionen.md). Produktionsdaten,
`documents`, `report` und der Goldstandard bleiben unverändert. Keine produktive Integration
ohne Freigabe.

## Ablauf

```
PDFs + Manifest (SHA-256, fail closed)                       research/pages.py
  -> Seitentexte (pdftotext -layout je Seite, SHA-256 je Seite, nie gekürzt)
  -> Bedingung                                               research/reading.py
       b1   alle Dokumente, ein Aufruf, alle Fragen
       b2a  je Dokument Aussagen mit Zitaten, dann Synthese
       b2b  archivierte E8a-Passagen (A0 Top 20) je Frage
       b2c  ganze Seiten per Seiten-BM25 bis zum B2b-Budget
  -> Modellaufruf, geprüft: Budget vorher, gemeldeter Modellname nachher, JSON-Objekt,
     kein abgeschnittener Output, kein Aufruf über der Zeichengrenze (Verweigerung statt Kürzung)
  -> deterministische Prüfung je Beleg                        research/verify.py
       exact | normalized | wrong_page | not_found | too_short; Zahlen der Antwort in Belegen
  -> result.json, answers.md je Wiederholung; run-context.json mit Eingabe- und Prompt-Hashes,
     Modellkonfiguration (ohne Schlüssel), Journal aller Aufrufe, Kosten
```

Die drei Prüfstufen bleiben getrennt und sichtbar: Die Zitatprüfung ist automatisch; semantische
Stützung und unabhängige Bestätigung sind in F1 nicht bewertet und werden in `answers.md` so
ausgewiesen. Die B3-Bewertung gegen den Aussagenkatalog ist menschliche Arbeit mit den
Bewertungsbögen der Methode.

## Wiederverwendet

`ai/model.py` (Adapter, Vertrauensgrenze, Preise), `ai/analyze.Budget`,
`ai/evidence.key` (Äquivalenzregeln), `reports/pipeline.reply_json`, `cli_common`
(Exit-Codes, Aktor), Poppler-Pfad aus E7a/E7b, Release-Assets und Prüfsummen aus E7a/E8a.

## Grenzen von F1

- Liest PDFs aus einem Verzeichnis mit Manifest, nicht aus dem Originalspeicher; die
  Scope-/Berechtigungsprüfung des Speichers wird durch die Manifestangabe
  `external_processing_permitted` ersetzt. Die Anbindung an den Speicher ist Etappe F3.
- Kein Aussagenspeicher, keine Rückfragen, keine Dokumentauswahl über acht Dokumente hinaus
  (Etappen F3/F4).
- Zitatprüfung gegen den Poppler-Seitentext; für DIP-Textoriginale mit Byteoffsets ist
  `ai/evidence.Verifier` vorhanden, aber in F1 nicht angebunden.
- Ein Dokument, dessen Seiten die Zeichengrenze eines Aufrufs überschreiten, wird verweigert;
  eine protokollierte Teilung langer Dokumente folgt, wenn sie gebraucht wird (die acht
  Dokumente brauchen sie nicht: grösstes 63.166 Zeichen).

## Getestet

`tests/test_research.py`: Seitenextraktion mit Manifestprüfung (Digest-Abweichung stoppt),
Zitatlokalisierung (exakt, normalisiert mit Trennstrich, Seitenübergang, falsche Seite, nicht
gefunden, zu kurz), Zahlenprüfung, Seitenauswahl unter Budget, alle vier Bedingungen mit einem
Fake-Modell (eine echte, eine erfundene Zitatstelle), Verweigerung bei Modellabweichung,
Budget, abgeschnittener Ausgabe und Zeichengrenze, CLI von Trockenlauf bis Ergebnisdateien,
Verweigerung externer Endpunkte ohne Freigabe. Trockenlauf gegen die acht archivierten PDFs:
61 Seiten, 187.105 Zeichen, alle Digests gleich dem Manifest.

Nicht getestet: ein echter Modelllauf (Blocker siehe [Phase B](B-volltextversuch.md)).

# Claude-Auftrag: lokale Streamlit-Prüfoberfläche (MVP)

Stand: 2026-10-28. Owner-Wunsch: **einfach, lokal, sichtbare Ergebnisse**. Entwicklung parallel zum laufenden Embedding-Download; bitte die laufenden Pipelines und PR #51 nicht verändern.

## Ziel
Ein lokal im Browser nutzbares Prüfcockpit für Open Intelligence. Von einer Analyse/Aussage über Beleg und Chunk zum Originaldokument navigieren, Chunk-Grenzen samt Nachbarchunks sehen und menschliche Bewertungen nachvollziehbar speichern. Keine separate Such-/RAG-Engine.

## Arbeitsgrenzen
- **Dieser Branch basiert auf main.** PR #51 (`eval/gold-standard`) bleibt unabhängig. Adapter für Goldstandard nur, soweit Daten auf diesem Branch verfügbar; andernfalls kleine Fixtures + dokumentierter späterer Anschluss.
- Vor dem Implementieren Repository, Datenmodelle, CLI, Speicherpfade, Beleg-IDs, Provenienz und bestehende Tests prüfen. Bestehende Funktionen wiederverwenden; keine Schemaänderungen ohne vorherige Architekturbegründung im PR.
- Keine Netzfreigabe, keine Cloud, keine neuen LLM/API-Aufrufe, keine neuen Embedding-Downloads. Server nur an `127.0.0.1` binden. Keine Originaldaten oder Secrets ins Repository committen.
- Optionales UI: Core-Pipeline muss ohne Streamlit startbar bleiben.

## MVP in drei Ansichten
1. **Analysen/Suchen:** verfügbare lokale Runs/Berichte und ihre Aussagen/Belege auswählen. Wenn noch kein Datenzugriff existiert: gut gekennzeichnete Demonstrationsdaten, keine erfundenen produktiven Treffer.
2. **Chunk-Prüfung:** Chunk-Text mit Vorgänger/Nachfolger, Chunk-ID, Dokument-ID, Textextraktionsversion, gespeicherten Original-Offsets und Quellverweisen anzeigen, soweit im Datenmodell verfügbar. Fehlende Felder offen kennzeichnen statt zu schätzen. Navigation zurück zur Aussage und zum Original.
3. **Original:** lokale PDF anzeigen, falls vorhanden; bei nicht-PDF die Originaldatei oder extrahierte Textfassung anbieten. Dokument/Seite direkt öffnen, soweit unterstützt; **exakte Highlighting-Markierungen nur bei belastbarer Text-PDF-Zuordnung**. Sichtbar unterscheiden: Seiten-Navigation vs. verifizierte Markierung.

## Bewertung
- Eingaben: relevant / teilweise / nicht relevant / unklar, Freitextbegründung, optional „Chunk-Grenze problematisch“ / „Beleg fehlt“.
- Append-only lokale Bewertungen mit Zeit, Reviewer (standardmäßig `owner`), run_id, query_id, fact_id (falls vorhanden), document_id, chunk_id, Daten-/Index-Version, Bewertungswert. Versionierte Änderungen, keine stillen Überschreibungen.
- Bewertungen sind zunächst **Feedback**, kein automatisches Modelltraining und keine stillschweigende Änderung des Goldstandards; dessen bisherige Owner-Adjudication respektieren.
- Ein einfacher, bewusst auszulösender **Review-Export** (JSON/JSONL mit Manifest und Prüfsummen) zum lokalen Verzeichnis. **Kein automatischer Git-Push** im MVP. Vor Freigabe Liste der enthaltenen Felder anzeigen; PDFs/ganze Chunk-Sammlungen/Embeddings/DB/Secrets standardmäßig ausschließen. Keine unwissentliche Übertragung.

## Technische Präferenzen
- Streamlit als dünne, optional installierbare Oberfläche; schmale Read-only-Adapter zu bestehenden Daten; Bewertungen separat persistieren.
- Zuerst vorhandene Daten lesen, nicht redundante Kopien erzeugen. Kein separater Backend-Server erforderlich. Konfiguration für lokale Corpus-/DB-Pfade; Pfadvalidierung, keine beliebigen Dateizugriffe über Nutzereingabe.
- Mac-Entwicklungsmodus und simpler Startbefehl in README dokumentieren.
- PDF-Viewer-Kompatibilität und Streamlit-Version vor Festlegung testen; Fallback: lokale PDF-Datei öffnen/Download.
- Für nicht verfügbare externe Dateien klarer Fehler statt stillschweigender Datenersatz.

## Abnahme
- Mit Fixture oder existierendem lokalem Run durchklickbar: Aussage -> Chunk -> Dokument -> zurück.
- Nachbarchunks/Metadaten sichtbar; fehlende Provenienz explizit angezeigt.
- Bewertungen über Neustart persistent; anderer Reviewer kann anders bewerten, ohne Owner-Daten zu überschreiben.
- Export zeigt und schreibt nur explizit gewählte, kontrollierte Metadaten.
- Tests für Referenzauflösung, Bewertungspersistenz, Export und nicht vorhandene Dokumente.
- Bestehende Tests unverändert grün. Keine Änderungen an Embedding-Job.
- Screenshot(s) und kurze Anleitung im PR; festhalten, was wirklich aus bestehenden Daten funktioniert und was noch Mock/Fixture ist.

## Vorgehen
Kleinen ersten vertikalen Durchstich statt großer UI-Architektur implementieren. Draft-PR gegen main öffnen, nicht mergen. Dort Datenmodell-Befunde, etwaige Lücken bei Original-/Offset-Verknüpfung und Testnachweise aufschreiben. Owner soll die Bedienung sofort ausprobieren können.
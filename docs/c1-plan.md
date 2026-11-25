# C1: Dokumentenimport, Bibliothek, Themen und fallübergreifende Suche

Stand 25.11.2026, nach der Abnahme von B7 (#155). Architektur- und Umsetzungsplan für den ersten
Abschnitt von Phase C ([plan.md](plan.md#phase-c-allgemeine-recherche--wissens--und-publikationsplattform)).
Er baut auf dem Bestand auf und schreibt nichts um. Er berücksichtigt das langfristige Betriebsziel
(Schritte D–F) und ADR-069, baut aber weder PostgreSQL noch einen Server, noch eine Mandantenverwaltung.

## Ziel

Eine Person kann in der Redaktion beliebige Dokumente (PDF, Studien, Gutachten, Aufsätze, Webseiten)
in einen Arbeitsbereich aufnehmen, sie unabhängig von Fällen in einer Bibliothek finden, Themen und
Fällen zuordnen (auch mehrfach) und über Fälle hinweg in Originalen und bestätigten Aussagen suchen.
Jede Fundstelle führt weiter zum gespeicherten Original. Schutzregeln, Provenienz und
Sperrungen gelten unverändert.

## Was es schon gibt

| Baustein | Stand |
| --- | --- |
| Import einer lokalen Datei | `originals import` (Kommandozeile): nur in einen Arbeitsbereich, keine Symlinks, Größengrenze des Speichers, Herkunft „öffentliche Adresse“ oder „intern“, Regeln nach ADR-066/067 (externe KI, Volltextverbot) |
| Text und Suche | `documents/` (Extraktion mit pdftotext, Docling optional; Chunks; Volltext- und semantischer Index je Bereich, Prüfung bei jedem Treffer) |
| Wissen | `wissen.sqlite3` je Bereich: Einträge (`thema`, `organisation`, …) mit Identität `schema:wert`, Beziehungen zwischen Aussagen, Einträgen, Fällen, Originalen und Verlaufsreferenzen; Aussagen auch ohne Fall |
| Oberfläche | Redaktion (B5–B7): Fälle, Aussagen, Artikel, Export; „Quellen“ und „Wissensbibliothek“ sind als Phase C markiert |

Es fehlen:
- dauerhafte Kennungen (heute Ganzzahlen je Datenbank);
- die Schutzstufe je Arbeitsbereich;
- die gemeinsame Bibliothek mit Freigaben (ADR-068, Ebene 2);
- eine Oberfläche für Import, Bibliothek, Themen und Suche.

## Architekturentscheidungen für C1

1. **Dauerhafte Kennungen.**
   - Jedes Objekt in `wissen.sqlite3` erhält zusätzlich zur Ganzzahl eine unveränderliche Kennung `uid` (UUID, zufällig, beim Anlegen vergeben, nie wiederverwendet): Aussagen, Belege, Einträge, Beziehungen, Artikel, Versionen, Kommentare, Vorschläge, Exporte.
   - Die Anzeige `A7` bleibt ein Kurzname je Bereich.
   - Neue Verweise über Datenbankgrenzen (Suche, Freigaben, Export-Manifest) nutzen `uid`.
   - Originale behalten SHA-256 und `retrieval_id`, Bereiche ihre Kennung aus dem Bereichsmanifest, Fälle das Paar (Bereichskennung, Fallname).
   - Kennungen hängen nicht von Pfad, Rechner oder Zeilennummer ab; die Migration (Schritt D) übernimmt sie unverändert.
   - Bestehende Datenbanken bekommen die Spalte über eine Migration (Schema v5) mit nachträglich vergebenen Kennungen.
   - Kurzes ADR-070 mit dem ersten Umsetzungs-PR.
2. **Schutzstufe je Arbeitsbereich** (im Plan schon „vor Schritt C“ vorgesehen).
   - Feld im Bereichsmanifest, von der Bedienerin gesetzt, nur verschärfend: `standard` oder `keine_externe_ki`.
   - Eine gemeinsame Prüfstelle für jeden Weg nach außen (externe KI, später Upload) liest sie zusammen mit Autorität und Quellregeln.
   - C1 enthält keinen externen KI-Aufruf; die Stufe wird angezeigt und bei Import und Freigabe mitgenommen.
3. **Import über die Redaktion nutzt denselben Kern wie die Kommandozeile.**
   - `_import_file` wird zu einer Funktion in `acquisition/` (Bytes, Name, Herkunft, Quellregeln → `OriginalStore.put`), die Kommandozeile und Redaktion gleich aufrufen.
   - Keine zweite Speicherlogik.
4. **Speicherzugriff nur über die Speicherklassen** (`OriginalStore`, `DocumentIndex`, `KnowledgeStore`, `Articles`). Fachfunktionen und Handler nennen keine Dateipfade und kein SQL außerhalb dieser Klassen. So bleibt der spätere Austausch gegen PostgreSQL und einen Dokumentenspeicher möglich.
5. **Abgeleitetes bleibt abgeleitet.**
   - Textfassungen, Chunks, Volltext- und Aussagenindex, Einbettungen sind aus Originalen und Konfiguration neu erzeugbar (`rebuild`).
   - Sie tragen Bereich, Schutzstufe, Werkzeug und Version und werden nicht migriert, sondern neu gebaut.
6. **Fallübergreifend heißt: über die Bereiche, die die Autorität lesen darf, ohne Kopie.**
   - Die Suche fragt jeden Bereich mit dessen eigenem Kontext und dessen Prüfungen ab und führt nur die Ergebnisse zusammen. Sie schreibt nichts in einen anderen Bereich.
   - Jedes Ergebnis nennt Bereich und Fall.
   - Das ist eine Ansicht für die Bedienerin, keine Freigabe. Das Übernehmen in die gemeinsame Bibliothek bleibt eine ausdrückliche Freigabe nach ADR-062/068 (C2).
   - Mit Mandanten (Schritt E) wird „lesen darf“ zu Benutzer und Rolle je Anfrage; die Suche ändert sich dafür nicht.
7. **Themen sind Wissenseinträge `thema:<kurzname>`, Zuordnungen sind Beziehungen.**
   - Mehrfachzuordnung ohne Kopie, über diese Beziehungen:
     - Original `part_of` Thema;
     - Aussage `concerns` Thema;
     - Fall `concerns` Thema;
     - Original `part_of` Fall.
   - Dasselbe Thema in mehreren Bereichen wird über die gleiche Identität zusammengeführt, nicht über eine gemeinsame Tabelle.
   - Das Entfernen einer Zuordnung ist ein Vermerk (`unlink` mit Grund), kein Löschen.

## Umsetzungsschritte (je ein PR)

| # | Inhalt | Ergebnis / Abnahme |
| --- | --- | --- |
| C1.0 | Folge-PR aus B7 (Kommentare über Versionen hinweg, Prüfgrundlage bei „ändern“, Fortschritt und einmalige Vorprüfung beim Export, deutsche Meldungen und Rücksprung zur Passage). Schema v5 mit `uid` und Migration; Schutzstufe im Bereichsmanifest und gemeinsame Prüfstelle; ADR-070 | bestehende Datenbanken migriert, Kennungen stabil über Neustart und Kopie des Speichers; Tests für Migration und Schutzstufe |
| C1.1 | **Dokumentenimport in der Redaktion.** Seite „Quellen“: Datei hochladen (PDF, HTML, Markdown, Text; DOCX nur, wenn die vorhandene Extraktion es sicher kann), Herkunft (öffentliche Adresse oder intern), Titel, Verfasser, Datum. Quellregeln wie bei `originals import`, intern standardmäßig vertraulich und ohne externe KI. Danach Textextraktion und Indexierung als Hintergrundauftrag mit Statusanzeige; OCR nur auf Wunsch und lokal | 10 echte Dokumente verschiedener Art importiert, Text lesbar, Zitat daraus verifiziert; Grenzen: Größe, Zeit, Dateityp nach Inhalt statt Endung, sichere Parser, kein Ausführen |
| C1.2 | **Bibliothek je Bereich.** Liste aller Originale des Bereichs, nicht nur der Fallmitglieder, mit Titel, Herkunft, Datum, SHA-256, Quellregeln, Extraktionsstand, Fällen und Themen; Dokumentseite mit Text, Fundstellen und „Aussage aus diesem Dokument“ (auch ohne Fall); Filter und Volltextsuche im Bereich | Aussage aus einem importierten Gutachten ohne Fall angelegt, geprüft und in einem Artikel zitiert |
| C1.3 | **Themen und Mehrfachzuordnung.** Themen anlegen; Dokumente, Aussagen und Fälle zuordnen (auch mehrfach), von der Dokument-, Aussagen- und Fallseite aus; Themenseite mit Dokumenten, Aussagen (mit Stand) und Artikeln; Zuordnung entfernen mit Grund | ein Dokument in zwei Themen und zwei Fällen, ohne Kopie; Entfernen bleibt nachvollziehbar |
| C1.4 | **Fallübergreifende Suche.** (a) Volltext und semantisch in Originalen über alle lesbaren Bereiche (vorhandene Indizes, zusammengeführt); (b) Suche nur in **verwendbaren** Aussagen über einen neuen, neu erzeugbaren Aussagenindex je Bereich (FTS), mit Status, Belegen, Fundstelle, Bereich und Fall; Treffer, die heute nicht mehr gezeigt werden dürfen, werden nur gezählt | Suche über die neun vorhandenen Bereiche findet bestätigte Aussagen zu einem Thema in mehreren Fällen; gesperrte Quelle verschwindet aus den Treffern ohne Neuaufbau |

Die Oberfläche bleibt Jinja2 und KERN. HTMX (ADR-069) kommt in C1 dort, wo es messbar hilft:
- Dokumentauswahl und Suche beim Tippen;
- Statusanzeige von Hintergrundaufträgen;
- Zuordnen ohne Neuladen.

Alles bleibt auch ohne JavaScript bedienbar. Danach folgt **C2**: die gemeinsame private Bibliothek mit Freigaben (ADR-062/068), lokale KI-Vorschläge, Sammlungen (Dossier, Buch).

## Schutzregeln und Provenienz (für alle Schritte)

- **Herkunft beim Import:**
  - Bedienerin, Zeit, Dateiname, SHA-256, angegebene Adresse (als „angegeben, nicht geprüft“);
  - Quellregeln und Weitergaberegel;
  - Schutzstufe des Bereichs.
- **Abgeleitete Daten:** Jedes Abgeleitete nennt sein Original (SHA-256, Zeichenbereich), Werkzeug, Version und Konfiguration.
- **Prüfung bei jedem Lesen:** Jeder Treffer, jede Anzeige und jeder Export prüft die heutigen Regeln jedes beteiligten Originals (READ, REFERENCE, PROCESS). Was nicht mehr erlaubt ist, wird nicht gezeigt, nur gezählt.
- **Sperren und Löschen:** wirken auf Bibliothek, Themen, Suche und Index (Tombstone, Rückwärtsverweis „betroffen“). Gelöschte Originale verschwinden aus allen abgeleiteten Indizes beim nächsten Lesen und beim Neuaufbau.
- **Bereichsgrenzen:** Nichts wird bereichsübergreifend gespeichert. Interne Uploads verlassen ihren Bereich nicht und werden nie im Volltext exportiert.
- **Keine externe KI in C1:** keine Modellaufrufe, auch keine lokalen ohne ausdrückliche Einschaltung.

## Grenzen

- Keine gemeinsame Bibliothek und keine Freigaben zwischen Bereichen (C2).
- Keine Mandanten, Benutzer oder Rollen (E); keine Serverspeicher (D).
- OCR und Docling bleiben optional; ohne sie gibt es für gescannte PDFs keinen Text, und das wird angezeigt.
- Webseiten-Import holt keine Seiten aus dem Netz; die Person lädt die Datei selbst herunter und nennt die Adresse.

## Messung

Für jeden Schritt, an Dokumenten, die nicht in der Entwicklung verwendet wurden:
- Zeit vom Hochladen bis zum zitierbaren Text;
- Anteil der Dokumente mit lesbarem Text;
- Treffer der fallübergreifenden Suche, die eine Person als relevant bewertet;
- Prüfzeit je Aussage aus einem neuen Dokument.

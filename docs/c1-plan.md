# C1: Dokumentenimport, Bibliothek, Themen und fallübergreifende Suche

Stand 25.11.2026, nach der Abnahme von B7 (#155). Dies ist der Architektur- und Umsetzungsplan für den
ersten Abschnitt von Phase C ([plan.md](archive/2026-12-plan/plan-bis-2026-12-31.md#phase-c-allgemeine-recherche--wissens--und-publikationsplattform)).

- Er baut auf dem Bestand auf und schreibt nichts um.
- Er berücksichtigt das langfristige Betriebsziel (Schritte D–F) und ADR-069.
- Er baut weder PostgreSQL noch einen Server, noch eine Mandantenverwaltung.
- ADR-060/062 (Bereiche, zweckgebundene Freigabe), ADR-040/061 (Widerruf, Löschung) und ADR-068 bleiben
  verbindlich.

## Ziel

Eine Person kann in der Redaktion:
- beliebige Dokumente (PDF, Studien, Gutachten, Aufsätze, Webseiten) in einen Arbeitsbereich
  aufnehmen;
- sie unabhängig von Fällen in einer Bibliothek finden;
- sie Themen und Fällen zuordnen, auch mehrfach;
- mit ausdrücklicher Autorisierung über Fälle hinweg in Originalen und bestätigten Aussagen suchen.

Jede Fundstelle führt zum gespeicherten Original. Schutzregeln, Provenienz, Sperrungen und Löschung
gelten unverändert.

## Was es schon gibt

| Baustein | Stand |
| --- | --- |
| Import einer lokalen Datei | `originals import` (Kommandozeile): nur in einen Arbeitsbereich, keine Symlinks, Größengrenze des Speichers, Herkunft „öffentliche Adresse“ oder „intern“, Regeln nach ADR-066/067 (externe KI, Volltextverbot) |
| Text und Suche | `documents/`: Extraktion mit pdftotext, Docling optional; Chunks; Volltext- und semantischer Index je Bereich, Prüfung bei jedem Treffer |
| Wissen | `wissen.sqlite3` je Bereich: Einträge (`thema`, `organisation`, …) mit Identität `schema:wert`; Beziehungen zwischen Aussagen, Einträgen, Fällen, Originalen und Verlaufsreferenzen; Aussagen auch ohne Fall; gespeicherte Textfassungen mit Seitenwechseln, Prüfsummen und Werkzeugangaben; Befund-Momentaufnahmen |
| Oberfläche | Redaktion (B5–B7): Fälle, Aussagen, Artikel, Export; „Quellen“ und „Wissensbibliothek“ sind als Phase C markiert |

Es fehlen:
- dauerhafte Kennungen (heute nur Ganzzahlen je Datenbank);
- die Schutzstufe je Arbeitsbereich;
- die Autorisierung bereichsübergreifender Recherche;
- die gemeinsame Bibliothek mit Freigaben;
- jede Oberfläche für Import, Bibliothek, Themen, Suche, Beziehungen und Sperrungen.

## Architekturentscheidungen für C1

### 1. Dauerhafte Kennungen

- **Was eine `uid` bekommt:** jedes dauerhaft referenzierte Wissensobjekt. Sie ist zufällig, wird beim
  Anlegen vergeben, nie wiederverwendet und nie geändert, und sie ergänzt die Ganzzahl. Betroffen sind:
  - Aussagen, Belege, Belegstände, Prüfvermerke und Nachprüfungen;
  - Textfassungen und Verlaufsreferenzen;
  - Modellläufe;
  - Einträge, Beziehungen und deren Entfernung;
  - Sperrungen und Freigaben von Text;
  - Artikel, Versionen, Passagen, Passagenprüfungen und Statusereignisse;
  - Kommentare und Vorschläge mit ihren Erledigungen und Entscheidungen;
  - Exporte und Veröffentlichungen.
- **Bestehende Kennungen bleiben:** Originale behalten SHA-256 und `retrieval_id`, Bereiche ihre Kennung
  aus dem Bereichsmanifest, Fälle das Paar (Bereichskennung, Fallname). Die Anzeige `A7` bleibt ein
  Kurzname je Bereich.
- **Verweise:** Neue Verweise über Datenbankgrenzen nutzen `uid`, etwa in der Suche, in Freigaben und im
  Export-Manifest. Kennungen hängen nicht von Pfad, Rechner oder Zeilennummer ab.
- **Migration auf Schema v5:**
  - **transaktional:** ganz oder gar nicht;
  - **wiederholbar:** vergibt nur fehlende Kennungen, ein zweiter Lauf ändert nichts;
  - **verlustfrei:** Zeilenzahl und Inhalte vorher und nachher gleich, geprüft durch einen Abgleich.
  - Bereits vergebene Kennungen ändern sich nie, auch nicht bei Kopie, Sicherung, Wiederherstellung
    oder späterer Migration (Schritt D).
- **Kennungen sind keine Zugriffsberechtigung:** Wer eine `uid` kennt, darf deshalb nichts lesen. Jeder
  Zugriff prüft Autorität, Bereich und Quellregeln wie bisher.
- ADR-070 entsteht mit diesem Schritt.

### 2. Schutzstufe je Arbeitsbereich

- **Festlegung:** Sie steht im Bereichsmanifest, die Bedienerin setzt sie, und sie kann nur verschärft
  werden. Erste Stufen sind `standard` und `keine_externe_ki`.
- **Geltungsbereich:** Die Stufe wirkt bei:
  - Import und Hintergrundaufträgen;
  - temporären Dateien (nur im Bereich oder in einem Verzeichnis mit derselben Stufe, nach Gebrauch
    entfernt);
  - Textfassungen, Indizes und Einbettungen (tragen die Stufe);
  - Migration und Sicherung (die Stufe geht mit);
  - Export und späterer Veröffentlichung.
- **Gemeinsame Prüfstelle:** Eine Stelle entscheidet jede Operation, die Inhalt bewegt oder nach außen
  gibt. Sie prüft Autorität, Bereich, Schutzstufe und die Quellregeln jedes beteiligten Originals.
- **Fail closed:** Fehlen Schutzinformationen oder sind sie unbekannt oder unlesbar, wird verweigert,
  nie freigegeben.
- **Keine stillschweigende Erlaubnis:** `keine_externe_ki` verbietet externe Modellverarbeitung. Andere
  externe Übertragungen (Upload, Veröffentlichung, Netzabruf mit Inhalt) erlaubt die Stufe deshalb nicht
  automatisch. Sie brauchen ihre eigene Erlaubnis und gehen durch dieselbe Prüfstelle.

### 3. Ein Importkern

`_import_file` wird zu einer Funktion in `acquisition/`. Sie nimmt Bytes, Name, Herkunft, Quellregeln und
Schutzstufe entgegen und ruft `OriginalStore.put` auf. Kommandozeile und Redaktion rufen sie gleich auf;
es gibt keine zweite Speicherlogik.

### 4. Speicherzugriff nur über die Speicherklassen

Fachfunktionen und Handler nennen keine Dateipfade und kein SQL außerhalb von `OriginalStore`,
`DocumentIndex`, `KnowledgeStore`, `Articles` und, seit C1.4, `ClaimIndex` (Aussagenindex) und
`ResearchReleases` (Recherchefreigaben, als Dateien wie die Bereichsmanifeste). So bleibt der spätere Austausch gegen PostgreSQL und
einen Dokumentenspeicher möglich.

### 5. Bestandsdaten und neu erzeugbare Daten

- **Dauerhafte Bestandsdaten (ADR-068)** werden bei Migration unverändert und mit unveränderten
  Prüfsummen übernommen, nie neu erzeugt:
  - beweisrelevante gespeicherte Textfassungen mit Seitenzuordnung, Zeichenbereichen, SHA-256,
    Werkzeug, Version und Darstellung;
  - gespeicherte Befund-Momentaufnahmen der Verlaufsreferenzen.

  Eine neue Extraktion würde andere Zeichenpositionen ergeben und Zitate ungültig machen.
- **Neu erzeugbar** sind nur Suchindizes, Such-Chunks, der Aussagenindex und Einbettungen. Sie entstehen
  aus Originalen, Bestandsdaten und Konfiguration neu (`rebuild`), tragen Bereich, Schutzstufe, Werkzeug
  und Version und werden bei Migration neu aufgebaut.

### 6. Fallübergreifende Recherche nur mit ausdrücklicher Autorisierung

- **Recherchefreigabe (ADR-060/062):** Leseberechtigung für mehrere Bereiche genügt nicht. Die
  Bedienerin legt eine Recherchefreigabe an. Sie nennt:
  - Zweck;
  - einbezogene Bereiche;
  - Person und Zeit;
  - Gültigkeit.

  Sie ist widerrufbar, wird protokolliert und gilt nur für die persönliche Rechercheansicht. Jede
  Anfrage prüft sie neu; ohne gültige Freigabe sucht die Ansicht nur im aktuellen Bereich und im
  öffentlichen Bereich.
- **Drei getrennte Vorgänge:**
  - **persönliche Rechercheansicht** (C1.4): liest, speichert nichts in einem anderen Bereich, kopiert
    nichts;
  - **Wissensübernahme** in einen anderen Bereich oder die gemeinsame Bibliothek: ausdrückliche,
    zweckgebundene Freigabe je Objekt (C2);
  - **Veröffentlichung** (Schritt F).

  Keiner dieser Vorgänge schließt einen anderen ein.
- **Schutzregeln für alles, was die Suche zeigt:** Das gilt für Treffer, Trefferzahlen, Facetten,
  Themen, Snippets, Titel und Metadaten.
  - Jeder Bereich wird mit seinem eigenen Kontext und seinen Prüfungen abgefragt.
  - Ein Treffer, den der Bereich, die Schutzstufe oder die Quellregeln heute nicht zeigen lassen,
    erscheint nirgends und wird auch nicht gezählt. Er trägt zu keiner Facette und keinem Thema bei.
  - Einzelne Bereiche werden nur aufgeführt, wenn die Freigabe sie nennt.
- **Mandanten:** Mit Schritt E werden Benutzer und Rolle Teil derselben Prüfung; die Suche ändert sich
  dafür nicht.

### 7. Themen und Beziehungen

- Themen sind Wissenseinträge `thema:<kurzname>`. Zuordnungen sind Beziehungen, auch mehrfach und ohne
  Kopie:
  - Original `part_of` Thema;
  - Aussage `concerns` Thema;
  - Fall `concerns` Thema;
  - Original `part_of` Fall, **abgefragt aus den Fallmitgliedern** (`CaseStore`), nie als eigene Zeile in
    `links` gespeichert: Die Fallmitgliedschaft hat genau eine maßgebliche Quelle (Entscheidung vom
    25.11.2026, [plan.md](archive/2026-12-plan/plan-bis-2026-12-31.md#architekturentscheidungen-aus-dem-audit-vom-25112026));
  - Aussage `contradicts` Aussage.
- Dasselbe Thema in mehreren Bereichen wird nur in der autorisierten Rechercheansicht über die gleiche
  Identität zusammengeführt.
- Das Entfernen einer Zuordnung ist ein Vermerk mit Grund, kein Löschen; für Fallmitglieder bekommt
  `CaseStore.remove` dafür einen Grund.

### 8. Redaktioneller Prüfgrundsatz: Menschen prüfen die inhaltliche Leistung, nicht den Wortlaut

Festgelegt am 25.11.2026, verbindlich in ADR-068 (Abschnitt „Editorial review principle“). Ziel ist eine
effiziente Ein-Personen-Redaktion mit KI-Unterstützung, ohne automatisierbare Prüfungen von Hand zu wiederholen.

- **Automatisch geprüft, ohne eigene manuelle Bestätigung:**
  - Wortlaut wörtlicher Zitate, Fundstelle (Zeichen- und Byte-Bereich), Seitenzahl und Dokument;
  - Zuordnung zur Quelle, soweit sie aus gespeicherten Metadaten stammt (Verfasser oder einreichende
    Organisation, Titel, Datum) und nicht aus freiem Text;
  - Werte strukturierter Quellen (Registerfelder) und berechnete Verlaufsbefunde, solange das System
    ihren Wortlaut selbst erzeugt.

  Ohne menschliche Einzelprüfung verwendbar ist eine automatisch verifizierte wörtliche Wiedergabe nur,
  wenn sie **nichts darüber hinaus** enthält: keine zusätzliche Interpretation, Bewertung oder
  Tatsachenbehauptung. Sie besteht nur aus dem vom System erzeugten Quellenhinweis und dem wörtlichen
  Zitat und gilt als Quellenaussage („die Quelle sagt …“), nie als Tatsache („es ist so“). Jedes
  zusätzliche Wort, eine Kürzung mit verändertem Sinn oder eine Einordnung macht sie zu einer Aussage, die
  eine Person prüft.
- **Ausdrücklich menschlich geprüft:**
  - sinngemäße Wiedergaben, Zusammenfassungen und Interpretationen;
  - Schlussfolgerungen und Bewertungen;
  - quellenübergreifende Analysen, gleich ob von KI oder Person.

  Solche Aussagen sind ohne Entscheidung einer Person zu ihrem aktuellen Belegstand nicht verwendbar,
  auch wenn alle Zitate verifiziert sind.
- **Ein korrektes Zitat beweist nie die Richtigkeit einer daraus abgeleiteten Schlussfolgerung.**
- **Prüfansicht:** Bei jeder zu prüfenden Aussage stehen die Originalpassagen direkt daneben, mit
  Kontext, Dokumenttitel, Seitenzahl und Zugang zu Textfassung und Originaldokument.
- **Entscheidungen:** bestätigen, ändern (neue Fassung ersetzt die alte), verwerfen, weitere Recherche
  verlangen (bleibt unverwendbar und steht als offen mit Notiz in „Offene Prüfungen“); „unsicher“ bleibt.
- **Wiederverwendung ohne erneute Einzelprüfung:**
  - Eine bestätigte Aussage ist wiederverwendbar, solange Bedeutung, Belegstand und relevanter Kontext
    gleich bleiben.
  - Eine Passage, die eine bestätigte Aussage unverändert übernimmt, erbt deren Prüfung.
  - Jede Textänderung, ein neuer Belegstand oder ein geänderter Kontext macht sie wieder prüfpflichtig.
- **Freigabe:** Die abschließende redaktionelle Freigabe des Gesamtartikels bleibt Pflicht. Schutz-,
  Quellen- und Löschregeln bleiben unverändert; vor jedem Export wird alles technisch neu geprüft.

**Abgleich mit dem Bestand (B5–B7)**

| Grundsatz | Stand nach B7 | Abweichung |
| --- | --- | --- |
| Zitate, Fundstellen, Seiten automatisch prüfen | Zitate werden beim Speichern und vor jedem Export gegen die gespeicherte Textfassung verifiziert (Zeichen, Byte, Seite); Verlaufsbefunde werden neu berechnet | keine |
| Technisch geprüfte Zitate ohne manuelle Wortlautbestätigung | Jede Aussage, auch eine, deren Text nur das verifizierte Zitat wiedergibt, braucht einen Prüfvermerk „bestätigt“ (`usable` verlangt `support == confirmed`) | **ja**: Es gibt keine Aussage der Art „wörtlich“, die ohne Prüfvermerk verwendbar wäre; die Zuordnung zur Quelle steht als freier Text in der Aussage |
| Inhaltliche Leistung ausdrücklich prüfen | Prüfvermerk mit Begründung, gebunden an den Belegstand; Modellvorschläge werden nie als bestätigt gespeichert | keine, aber die **Art der Wiedergabe** (wörtlich, sinngemäß, Zusammenfassung, Interpretation, quellenübergreifend) wird nicht erfasst; die Aussagearten (Registerangabe, Quellenaussage, Tatsache …) beschreiben den Inhalt, nicht die Leistung der Wiedergabe |
| Zitat ≠ Beweis der Schlussfolgerung | Zitatprüfung, Stützung und Bestätigung sind getrennt; „Zitat verifiziert“ macht nichts verwendbar | keine |
| Originalpassagen direkt neben der Aussage | Aussageseite zeigt das Zitat und rechts den Auszug mit 600 Zeichen Kontext, Seite, Textfassung und SHA-256; Link zur Textfassung | **teilweise**: Der Dokumenttitel fehlt im Belegblock, ein Zugang zum Originaldokument (PDF) fehlt, und Verlaufsbefunde zeigen keine Textstellen |
| Bestätigen, ändern, verwerfen, weitere Recherche | bestätigen, korrigiert (mit Nachfolger), verwerfen, unsicher | **ja**: „weitere Recherche verlangen“ fehlt als eigene Entscheidung mit Liste |
| Bestätigte Aussagen ohne erneute Einzelprüfung wiederverwenden | Aussagen werden einmal bestätigt und gelten in jedem Artikel; Passagenprüfungen gelten über Versionen hinweg bei gleichem Text, Kontext und Belegstand | **ja**: Jede Passage braucht in jedem Artikel eine eigene Prüfung, auch wenn sie eine bestätigte Aussage wörtlich übernimmt; Titel und Überschriften werden einzeln geprüft (B7: 11 Einzelprüfungen für 11 Passagen) |
| Abschließende Freigabe des Gesamtartikels | Statusfolge mit Zweck, Vorprüfung vor Export | keine |

## Umsetzungsschritte (je ein PR)

| # | Inhalt | Ergebnis / Abnahme |
| --- | --- | --- |
| C1.0a | **B7-Bedienungsnacharbeiten** (umgesetzt, #157): offene Kommentare über Versionen hinweg sichtbar und erledigbar; Prüfgrundlage bei „ändern“ nicht erzwungen; Vorprüfung einmal und mit Fortschrittsanzeige; deutsche Meldungen, Fehlerseite mit Rücksprung und erhaltenen Eingaben; aktueller Titel überall; Vorschlag auf der Passagenseite; „Hilfsmittel: keine“ korrekt | jeder B7-Befund mit Test geschlossen oder begründet zurückgestellt |
| C1.0b | **Dauerhafte Kennungen** (umgesetzt, ADR-070): Schema v5, Migration (transaktional, wiederholbar, verlustfrei), `uid` im Export-Manifest, ADR-070 | Migration an einer Kopie aller neun Bereiche: zweiter Lauf ändert nichts, Abgleich vorher/nachher ohne Abweichung, Kennungen nach Kopie und Neustart gleich |
| C1.0c | **Schutzstufen und gemeinsame Autorisierungsprüfung** (umgesetzt, ADR-071), wirksam bei Import, Aufträgen, temporären Dateien, Indizes, Migration und Export; **Oberfläche für Sperren und Quellenrückzug** (Grundcode, Löschen mit Tombstone); **„betroffen“ mit den betroffenen Artikelpassagen** in Export- und Artikelansicht | Tests: fehlende oder unbekannte Schutzinformation → verweigert; `keine_externe_ki` erlaubt keinen Upload; Sperre im Browser markiert Export und Passagen |
| C1.0d | **Prüfaufwand nach Art der Wiedergabe** (umgesetzt; Grundsatz 8, ADR-068): (1) neue Aussage-Eigenschaft **Wiedergabe** (`woertlich`, `sinngemaess`, `zusammenfassung`, `interpretation`, `quellenuebergreifend`); eine wörtliche Aussage entsteht nur aus einem verifizierten Zitat, ihren Text erzeugt das System aus Zitat und Quellenmetadaten („Laut ‹Dokumenttitel› (‹Verfasser›, ‹Datum›): „…““), nicht frei editierbar; sie hat immer die Art Quellenaussage (bzw. Registerangabe) und enthält keine zusätzliche Interpretation, Bewertung oder Tatsachenbehauptung; (2) Stand „Wortlaut technisch geprüft“ getrennt von „inhaltlich bestätigt“: wörtliche Aussagen, Registerwerte und Verlaufsbefunde in Systemwortlaut sind damit verwendbar, alle anderen nur nach ausdrücklicher Entscheidung; (3) Prüfansicht mit Originalpassage, Kontext, Dokumenttitel, Seite, Link zur Textfassung und zum Originaldokument (nur Bereich, Schutzregeln wie beim Lesen) neben jeder zu prüfenden Aussage, auch für Verlaufsbefunde (betroffene Textstellen); (4) Entscheidung **„weitere Recherche“** mit Notiz, Liste unter „Offene Prüfungen“; (5) **„Aussage übernehmen“** im Editor fügt Aussagetext und Marke ein; eine so übernommene, unveränderte Passage gilt bei gleichem Belegstand und gleichem Abschnittskontext als geprüft („übernommen“); (6) **Sammelprüfung** für Titel, Überschriften und als Meinung, Einordnung oder Überleitung gekennzeichnete Passagen ohne Aussagen: eine Liste, in der jede Passage **unentschieden** beginnt (keine Vorbelegung „nein“); gespeichert wird nur, was die Person je Passage ausdrücklich entschieden hat („behauptet eine Tatsache“ ja/nein); ohne Entscheidung bleibt die Passage ungeprüft. Ohne ausdrückliche Entscheidung gilt eine Passage nur durch eine **sichere Regel** als geprüft, und zwar ausschließlich: (i) sie erbt eine gültige Prüfung nach den bestehenden Bindungsregeln (gleicher Text, gleicher Kontext, gleiche Belegstände) oder (ii) sie ist eine unverändert übernommene, verwendbare Aussage nach (5). Eine Regel anhand von Kennzeichnung, Länge oder Passagenart (Überschrift, Meinung) ist keine sichere Regel | (a) Eine wörtliche Aussage mit verifiziertem Zitat ist ohne Prüfvermerk verwendbar, und zwar nur als Quellenaussage im Systemwortlaut ohne zusätzlichen Text; wird ihre Textfassung gesperrt oder ändert sich das Zitat, nicht mehr. Eine Wiedergabe mit zusätzlichem Wort, Bewertung oder Einordnung ist nicht ohne menschliche Entscheidung verwendbar (Test). (b) Eine sinngemäße, zusammenfassende, interpretierende oder quellenübergreifende Aussage ist trotz aller verifizierten Zitate ohne menschliche Entscheidung nicht verwendbar (Test). (c) Der Text einer wörtlichen Aussage lässt sich nicht frei ändern; eine Änderung erzeugt eine sinngemäße Aussage, die zu prüfen ist. (d) Die Prüfansicht zeigt für jede Aussage ohne Seitenwechsel Passage mit Kontext, Dokumenttitel, Seite und Links; für Verlaufsbefunde die betroffenen Stellen. (e) „Weitere Recherche“ setzt die Aussage auf offen mit Notiz und listet sie. (f) Eine übernommene Aussage braucht keine eigene Passagenprüfung; jede Textänderung, ein neuer Belegstand oder ein geänderter Abschnittskontext macht die Passage wieder prüfpflichtig (Test). (g) In der Sammelprüfung ist nichts vorbelegt: Eine Passage ohne ausdrückliche Entscheidung bleibt ungeprüft und verhindert die Freigabe (Test); eine unbelegte Tatsachenbehauptung wird nie durch eine Voreinstellung oder durch Kennzeichnung, Länge oder Passagenart freigegeben; als sicher gelten nur die beiden Regeln aus (6); die als Meinung gekennzeichnete Tatsache wird weiterhin gefunden, wenn die Person „behauptet eine Tatsache“ entscheidet; ohne Freigabe kein Export. (h) Messung am B7-Testartikel: Zahl der manuellen Prüfaktionen und Prüfzeit vorher/nachher; keine Aktion betrifft den Wortlaut eines technisch geprüften Zitats. (i) Schutz-, Quellen- und Löschregeln unverändert; volle Suite grün |
| C1.1 | **Dokumentenimport in der Redaktion** (umgesetzt und stabilisiert, #167, #168, #173; Abnahme mit 11 echten Dokumenten und einem echten HTML-Dokument, PDF mit Docling, im PR #167). Seite „Quellen“: Datei hochladen (PDF, HTML, Markdown, Text; DOCX nur, wenn die vorhandene Extraktion es sicher kann); Herkunft (öffentliche Adresse oder intern), Titel, Verfasser, Datum. Quellregeln wie bei `originals import`, über denselben Importkern (`acquisition/imports.py`); intern standardmäßig vertraulich und ohne externe KI; externe KI nur mit ausdrücklicher Wahl, auch mit angegebener Adresse (ADR-072). **Aus C1.0e: Textfreigabe in der Redaktion** (umgesetzt). Eine Aussage, deren Text nach einem zurückgezogenen oder gesperrten Beleg verborgen ist, ließ sich bisher nur in der Kommandozeile freigeben (`knowledge claim release`). C1.1 bringt dafür eine Schaltfläche auf der Aussageseite, über `KnowledgeStore.release_text` mit ausdrücklicher Bestätigung; dafür bekommt `release_text` eine Begründung, die gespeichert wird (die Person entscheidet, dass der Text nichts Geschütztes wiederholt). Textfassung und Indexierung als Hintergrundauftrag mit Statusanzeige; OCR nur auf Wunsch und lokal (in C1.1 nicht angeboten: gescannte PDF bekommen keine Textfassung, die Seite sagt das) | 10 echte Dokumente verschiedener Art: Text lesbar, Zitat daraus verifiziert; Grenzen für Größe und Zeit, Dateityp nach Inhalt, sichere Parser, nichts wird ausgeführt |
| C1.2 | **Bibliothek je Bereich** (umgesetzt und abgeschlossen, #175, #176; Abnahme mit 12 echten Dokumenten im PR #175): alle Originale des Bereichs, nicht nur Fallmitglieder, mit Titel, Herkunft, Datum, SHA-256, Quellregeln, Schutzstufe, Extraktionsstand, Fällen und Themen. Dokumentseite mit Text, Fundstellen und „Aussage aus diesem Dokument“ (auch ohne Fall); Filter und Volltextsuche im Bereich | Aussage aus einem importierten Gutachten ohne Fall angelegt, geprüft und in einem Artikel zitiert |
| C1.3 | **Themen, Mehrfachzuordnung und Beziehungen** (umgesetzt und abgeschlossen, #178, #179; Abnahme mit Testdaten): Themen anlegen; Dokumente, Aussagen und Fälle zuordnen; Themenseite. **Oberfläche für Widersprüche und Beziehungen:** Aussagen als widersprechend verbinden, Wissenseintrag mit seinen Aussagen nebeneinander, „strittig“ sichtbar. Zuordnungen mit Grund entfernen | ein Dokument in zwei Themen und zwei Fällen ohne Kopie; Widerspruch im Browser angelegt und auf der Eintragsseite sichtbar |
| C1.4 | **Fallübergreifende Suche** (umgesetzt und abgeschlossen, #181; Abnahme mit Testdaten): Recherchefreigabe anlegen, ansehen, widerrufen; (a) Volltext und semantisch in Originalen der freigegebenen Bereiche; (b) Suche nur in verwendbaren Aussagen über einen neuen, neu erzeugbaren Aussagenindex je Bereich, mit Status, Belegen, Fundstelle, Bereich und Fall | ohne Freigabe keine fremden Bereiche (auch keine Zahlen); mit Freigabe finden sich bestätigte Aussagen zu einem Thema in mehreren Fällen; gesperrte Quelle verschwindet aus Treffern, Zahlen und Facetten ohne Neuaufbau; Widerruf wirkt sofort |

**Reihenfolge:** C1.0d vor C1.1, weil Dokumentenimport und KI-Vorschläge auf diesem Prüfmodell aufbauen.

**Stand 27.11.2026: C1.1 ist abgeschlossen und stabilisiert; als Nächstes folgt C1.2.** Nach der Umsetzung
(#167) wurden die in Abnahme und Prüfung gefundenen Fehler behoben, jeweils als eigener PR:
- **HTML-Textfassung und Zitatprüfung** (#168): deterministische HTML-Textextraktion statt Quelltext, Zitat
  nur innerhalb eines Blocks, frühere Zitate bleiben nachprüfbar und sind bei fehlender oder nicht möglicher
  heutiger Prüfung nicht verwendbar (siehe „Grenzen“).
- **Anlegen und Migrieren der SQLite-Speicher** (#173, ersetzt #172; Issues #169 und #171): ein Verfahren
  für Suchindex, Entitätsspeicher, Originalspeicher, Fälle und Wissensschicht (`data/sqlite_schema.py`);
  die Schemaversion wird in der Schreibtransaktion erneut gelesen, kein Schritt läuft doppelt. Damit ist
  auch der gelegentlich fehlschlagende Test gleichzeitiger Uploads stabil.

**Stand 27.11.2026: C1.2 ist abgeschlossen (#175, gemergt nach mehreren unabhängigen Codeprüfungen); als
Nächstes folgt C1.3.** Über die Bibliothek hinaus hat C1.2 die Schutzregeln vereinheitlicht, jeweils mit
Regressionstests:
- **Eine Lesestelle für Sperren** (`data/blocks.py`, `ScopeContext.blocked_originals`), fail-closed auch
  bei ungültigen Pfaden; sie gilt in Bibliothek, Wissensschicht, Fällen, jeder Suche und der eingefrorenen
  Prüfoberfläche (#176).
- **Eine Regel für identische Bytes:** Innerhalb eines Bereichs entscheidet die strengste Kopie, Bereiche
  werden getrennt entschieden (`ScopeContext.permitted_copies`, `copies_permit`); die Suche prüft jede
  Kopie, nicht nur die indexierten.
- **Suche unter einem Schutzstand:** Ändern sich Sperren oder Quellregeln während einer Suche, läuft sie
  einmal neu und bricht sonst mit „erneut suchen“ ab.
- **Prüfoberfläche:** Gespeicherte Analysen, Aussagen und Suchergebnisse werden nur gezeigt, solange das
  genannte Original in seiner Herkunftspartition gezeigt werden darf; ein `demo`-Kennzeichen schaltet
  nichts frei.

Offen und nicht blockierend für C1.3 bleiben die dokumentierten Punkte des Sicherheitsstrangs in
[plan.md](plan.md) (darunter Netzzugriffe der Connectoren ohne Autorisierung, Schritt R1) und die unter
„Grenzen“ genannten Einschränkungen.

**Stand 27.11.2026: C1.3 ist abgeschlossen (#178, gemergt nach mehreren unabhängigen Codeprüfungen; behebt
#179); als Nächstes folgt C1.4, noch nicht begonnen.** Die Abnahme lief mit Testdaten, nicht mit echten
Dokumenten. Was C1.3 über Themen, Zuordnungen und Widersprüche hinaus festlegt (Schutz der Notizen und
Entfernungsgründe, Fallmitgliedschaft, Identität gelöschter Fälle, wiederholbare Falllöschung, Fallspeicher
Schema 9), steht mit seinen Einschränkungen unter „Grenzen“ („Aus C1.3“).

**Stand 27.11.2026: C1.4 ist abgeschlossen (#181, gemergt nach mehreren unabhängigen Codeprüfungen). Damit
ist C1 abgeschlossen; als Nächstes folgt C2, noch nicht begonnen.** Die Abnahme lief mit Testdaten, nicht mit
echten Dokumenten, und die semantische Suche nur mit dem Testmodell der Suite. Was C1.4 festlegt
(Recherchefreigabe, Rechercheansicht und getrennte Verwaltung, Aussagenindex, Nur-Lesen in anderen Bereichen),
steht mit seinen Einschränkungen unter „Grenzen“ („Aus C1.4“). Für den lokalen Einzelplatzbetrieb
hingenommen und dort benannt: Personennamen sind nicht authentifiziert, Freigabedateien nicht signiert.
Offen und getrennt geführt: die Prüfung der Bestandsdaten auf nicht kanonische Beziehungskennungen (#180).

**Präzisierung bei der Umsetzung von C1.0d:** Eine übernommene Aussage ist an ihren Text, an den Belegstand
der *eigenen* Aussage und an ihren Abschnitt (Überschriften, Tabellenkopf) gebunden, nicht an die
Nachbarabsätze. Sie trägt sich selbst; eine weitere Übernahme oder ein neuer Absatz daneben ändert nicht, was
sie sagt. Eine Änderung von Text, Belegstand oder Abschnitt macht sie wieder prüfpflichtig. Für alle anderen
Passagenprüfungen bleibt die Bindung an die Nachbarn (ADR-068).

**Präzisierungen aus der Prüfung von C1.0d (#162):**
- **Übernahme:** „Unverändert“ heißt: die eigenen Worte der Aussage. Nur Leerraum (Zeilenumbrüche eines Zitats aus einer PDF, doppelte Leerzeichen) wird wie in jeder Passage als ein Leerzeichen geschrieben. Abgelehnt wird vor dem Speichern eine Aussage mit mehreren Absätzen oder eine, die Markdown als Überschrift, Liste, Zitat oder Tabelle lesen würde.
- **Widerspruch:** Ein aktiver widersprechender Beleg schickt auch eine wörtliche Aussage zur Person; einen Widerspruch gewichtet nie die Maschine.
- **Registerangabe:** Eine wörtliche Registerangabe stammt nur aus einem Register (Lobbyregister, LDA, FARA, GLEIF).
- **Originalanzeige:** Die Redaktion zeigt ein Original nicht, wenn die Wissensebene es nicht mehr lesen darf oder seine Textfassung gesperrt oder gelöscht ist; eine Sperre lässt sich so nicht umgehen.

**Oberfläche:** Sie bleibt Jinja2 und KERN. HTMX (ADR-069) kommt in C1 dort, wo es messbar hilft:
Dokumentauswahl und Suche beim Tippen, Status von Hintergrundaufträgen, Zuordnen ohne Neuladen. Alles
bleibt auch ohne JavaScript bedienbar.

**Danach folgt C2** (Schritte und Abnahmekriterien: [c2-plan.md](c2-plan.md)):
- die gemeinsame private Bibliothek mit Wissensübernahme nach ADR-062/068;
- lokale KI-Vorschläge, geprüft nach Grundsatz 8 (Wortlaut automatisch, Inhalt durch die Person);
- Sammlungen (Dossier, Buch).

„Strittig“ mit mehreren prüfenden Personen in der Redaktion folgt mit Benutzern und Rollen (Schritt E).

## Schutzregeln und Provenienz (für alle Schritte)

- **Herkunft beim Import:**
  - Bedienerin, Zeit, Dateiname, SHA-256;
  - angegebene Adresse (als „angegeben, nicht geprüft“);
  - Quellregeln, Weitergaberegel, Schutzstufe.
- **Abgeleitete Daten:** Jedes Abgeleitete nennt sein Original (SHA-256, Zeichenbereich), Werkzeug,
  Version und Konfiguration.
- **Prüfung bei jedem Lesen:** Jeder Treffer, jede Anzeige und jeder Export prüft die heutigen Regeln jedes
  beteiligten Originals (READ, REFERENCE, PROCESS) und die Schutzstufe. Was nicht erlaubt ist, wird
  nicht gezeigt. Über Bereichsgrenzen hinweg wird es auch nicht gezählt.
- **Sperren:** Eine Sperrung blendet in Bibliothek, Themen, Suche und Index aus und markiert Exporte und
  Passagen als betroffen.
- **Rechtlich erforderliche Löschung (ADR-040/061):** Ausblenden genügt nicht. Auch persistierte
  abgeleitete Daten werden gelöscht; zurück bleibt nur ein Tombstone ohne geschützten Inhalt. Dazu
  gehören:
  - Textfassungen und Befund-Momentaufnahmen;
  - Such-Chunks, Indexeinträge, Aussagenindex und Einbettungen;
  - Snippets in Zwischenspeichern;
  - temporäre Dateien und Auftragsdaten;
  - Exportordner unter Kontrolle der Installation;
  - geschützter Wortlaut in Aussagen, Passagen, Kommentaren und Notizen.

  Grenzen bei Sicherungen und Datenträgern bleiben im Sicherheitsstrang ([schutzziele.md](schutzziele.md)).
- **Bereichsgrenzen:** Nichts wird bereichsübergreifend gespeichert. Interne Uploads verlassen ihren
  Bereich nicht und werden nie im Volltext exportiert.
- **Keine Modellaufrufe in C1,** weder extern noch lokal. Ausnahme seit C1.4: Die semantische Suche der
  Rechercheansicht nutzt, wie `documents search`, ein lokal eingerichtetes Einbettungsmodell; ohne es gibt es
  nur die Volltextsuche. Ein Sprachmodell wird nirgends aufgerufen.

## Grenzen

- Keine gemeinsame Bibliothek und keine Wissensübernahme zwischen Bereichen (C2).
- Keine Mandanten, Benutzer oder Rollen (E); keine Serverspeicher (D).
- OCR und Docling bleiben optional. Ohne sie gibt es für gescannte PDFs keinen Text, und das wird
  angezeigt.
- Aus der C1.1-Abnahme (umgesetzt vor C1.2): Die Textfassung eines HTML-Dokuments ist die deterministische
  HTML-Textextraktion der vorhandenen Aufbereitung (`ai.document.prepare`, `html_text=True`), keine
  Browserdarstellung (CSS, Skripte, nachgeladene Inhalte bleiben unausgewertet). Ein Zitat wird dort nur als
  zusammenhängende Stelle eines Blocks verifiziert. Frühere Textfassungen (Quelltext) bleiben mit ihren Zitaten
  reproduzierbar; ein Zitat, das nicht in der heutigen Extraktion steht, ist für neue Veröffentlichungen neu zu
  belegen. Neu aufbereiten mit `knowledge text prepare` oder auf der Dokumentseite. Der Suchindex nutzt für HTML weiter die bisherige Aufbereitung (ohne Ausblenden versteckter
  Inhalte); ein Treffer dort ist kein Beleg.
- Aus C1.2: Die Bibliothek zeigt die Originale des eigenen Bereichs; Originale des öffentlichen Bereichs,
  die ein Arbeitsbereich lesen darf, stehen in der Bibliothek des öffentlichen Bereichs und sind über ihre
  Dokumentseite erreichbar (seit ADR-084 zeigt sie auch die öffentlichen Dokumente der eigenen Fälle). Ein JSON-Original ohne Textfeld `/text` (etwa ein Registereintrag) hat auf der
  Dokumentseite keine Textfassung; Zitate daraus laufen weiter über den Fall mit seinem Textfeld.
- Aus C1.2 (behoben im selben PR, #176): Sperren der Wissensschicht liest genau eine Stelle
  (`data/blocks.py`, über `ScopeContext.blocked_originals`): die des eigenen Bereichs und die des
  öffentlichen Bereichs. Danach richten sich Bibliothek, Dokumentseite, Originalabruf, Textfassungen,
  Aussagen, Belege, jede Suche und die eingefrorene Prüfoberfläche. Nicht lesbare Sperrdaten schließen.
- Aus C1.2: Dieselben Bytes mehrfach gespeichert: Innerhalb eines Bereichs entscheidet die strengste Kopie
  (ADR-036), Bereiche werden getrennt entschieden (`ScopeContext.permitted_copies`). Das gilt jetzt auch in
  der Wissensschicht, für Fälle und für externe KI; vorher genügte dort eine lesbare Kopie.
- Aus C1.2: Die Sperren gelten auch für Falltexte und den Fallvergleich (Verlauf): `read_permitted` liest
  kein gesperrtes Original. Ein Beleg zählt als gesperrt, sobald eines seiner Originale gesperrt ist, bei
  einem Verlaufsbefund jede Fassung, aus der er berechnet wurde; die Aussage bekommt einen neuen Belegstand
  und ist neu zu prüfen. Befunde und Prüfentscheidungen bleiben gespeichert.
- Aus C1.2: Eine Seite oder ein Suchergebnis, das vor einer Sperre fertig berechnet war, kann noch
  ausgeliefert werden; Angezeigtes wird nicht zurückgeholt. Ältere gespeicherte Läufe der Prüfoberfläche
  ohne Quellenreferenzen zeigen nichts mehr.
- Bestehende Grenze: Wird eine Textfassung gelöscht (nicht nur gesperrt), bleibt ein Verlaufsbefund, der aus
  demselben Original berechnet wurde, verborgen gespeichert. Wer auch ihn entfernen will, löscht den
  Verlaufsbeleg selbst.
- Aus C1.3: Ein Widerspruch zwischen zwei Aussagen ist ein Vermerk; er ändert weder Prüfstand noch
  Verwendbarkeit. Die Zuordnung eines gelöschten Originals bleibt als Zeile mit seiner SHA-256 ohne Notiz
  gespeichert und wird nirgends angezeigt. Der Vermerk über ein aus einem Fall entferntes Dokument nennt
  SHA-256, Rolle, Fundweg und Grund, nicht die Beschriftung.
- Aus C1.3: Notizen von Beziehungen und Gründe von Entfernungen (Zuordnung, Widerspruch, Fallmitglied) sind
  freie Texte über das, was sie verbinden. Sie werden nur gezeigt, solange jedes Ende gezeigt werden darf
  (`ScopeContext.may_show` für Originale: Sperren hier und im öffentlichen Bereich, jede Kopie; für Aussagen
  auch, wenn ihr Text wegen eines Belegs verborgen ist). Beim Löschen eines Originals, einer Aussage oder
  eines Eintrags werden sie geleert; wer, wann und welche Beziehung bleibt als Grabstein. Ein freier Text,
  der Geschütztes in eigenen Worten an einer Beziehung ohne dieses Ende wiederholt, wird nicht erkannt
  (Sicherheitsstrang).
- Aus C1.3: Vor jeder Anzeige einer Beziehungsnotiz oder eines Entfernungsgrundes stellt der Wissensspeicher
  die aktuellen Berechtigungen aller beteiligten Aussagen fest (`_sweep_ends`, wie `quotes_from` in C1.2), auch
  der Aussage eines Widerspruchs, die nicht auf der Seite steht, und der Aussage einer entfernten Zuordnung.
  Verlaufsbefunde (`history_ref`) gehören zur selben Prüfung: gesperrt, als Beleg verborgen oder aus einem
  gesperrten oder nicht mehr erlaubten Original berechnet. Zwei Zustände werden unterschieden: dauerhaft
  verborgen (Sperre, entzogene Berechtigung, gelöschtes Original) und `uncheckable` (ein Speicher ist gerade
  nicht lesbar). Im zweiten Fall wird nichts gezeigt, nichts vermerkt und nichts verworfen; die Anzeige kehrt
  zurück, sobald wieder geprüft werden kann.
- Aus C1.3: Ein Grund wird nur gespeichert, solange er gezeigt werden dürfte. Wird eine Zuordnung oder ein
  Fallmitglied entfernt, nachdem das Original gelöscht, gesperrt oder nicht mehr erlaubt ist, steht im Vermerk
  „[gelöscht]“ statt des eingegebenen Grundes; wer, wann und was bleibt vermerkt. Ist die Berechtigung gerade
  nicht prüfbar, wird die Entfernung abgelehnt („später erneut versuchen“). Entfernen und Löschen schließen
  sich über die Löschsperre aus (`deletion_lock`). Wird eine Sperre später aufgehoben, ist ein während der
  Sperre eingegebener Grund nicht mehr da.
- Aus C1.3: `CaseStore.add` nimmt für jeden Zugang (Kommandozeile, Sammlung, Redaktion) nur ein Original auf,
  das jetzt gezeigt werden darf (nicht gesperrt, gespeichert, jede Kopie erlaubt das Lesen), und hält die
  Löschsperre von der Prüfung bis zum Speichern. Geprüft wird das Lesen; die strengere Prüfung der Bibliothek
  (auch Verarbeiten und Ablegen) gilt weiter in der Redaktion. Mitglied wird eine Kopie aus einer Partition,
  in der jede Kopie das Lesen erlaubt (`permitted_copies`), nie eine Kopie einer Partition, die es nicht
  erlaubt, weil eine andere es erlaubt.
- Aus C1.3: Die Regeln der Themenzuordnung prüft `KnowledgeStore.link` für jeden Zugang. Ein Fall wird in
  zwei Schritten unter der Löschsperre gelöscht: erst verschwinden Fall und Mitglieder, und die Löschung wird
  in `case_deletions` als nicht abgeschlossen vermerkt (Name, Zeitpunkt, höchste Aussagen- und
  Beziehungsnummer, keine Inhalte); dann enden seine Themenzuordnungen mit dem Vermerk „Fall gelöscht“. Bricht
  es dazwischen ab, ist der Fall gelöscht, `case list` nennt die unfertige Löschung, nichts zeigt seine
  Beziehungen, ein Fall gleichen Namens kann nicht angelegt werden, und `case delete NAME` holt den zweiten
  Schritt nach. Was für einen Fall geschrieben wird (Aussage, Vorschlag, Beziehung), hält die Löschsperre
  geteilt: es entsteht vor der Löschung oder gar nicht. Jede solche Operation merkt sich zu Beginn, welcher
  Fall des Namens besteht (`CaseStore.incarnation`: die Zahl der bisherigen Löschungen dieses Namens), und
  vergleicht das unter der Sperre: was für einen Fall geprüft und vorbereitet wurde, der inzwischen gelöscht
  und neu angelegt ist, wird abgelehnt und nie für den neuen Fall gespeichert. Die Nummern von Aussagen und
  Verlaufsbefunden haben in Beziehungen eine Schreibweise („01“ ist Aussage 1).
- Aus C1.3: Eine Aussage gehört nur zu dem Fall, für den sie angelegt wurde (`_case_presence`). Nach der
  Löschung ihres Falls bleibt sie mit Text, Belegen und Prüfentscheidungen erhalten, gilt aber überall als
  Aussage ohne Fall (`former_case` nennt den gelöschten): Aussageseite, Fallansicht, Belegregel, Verlauf. Ein
  neuer Fall desselben Namens übernimmt nichts, auch nicht in derselben Sekunde. Ihre Belege werden dann wie
  bei jeder Aussage ohne Fall nicht mehr an Falldokumente gebunden. Fälle, die vor Schema 8 gelöscht wurden,
  haben keinen Eintrag in `case_deletions`; für sie gilt nur der Zeitvergleich. Themen gelten je Bereich;
  zusammengeführt werden gleiche Themen nur in der Rechercheansicht, über ihre Kennung (C1.4).
- Aus C1.4: Eine Recherchefreigabe (`data/releases.py`) nennt Zweck, mindestens zwei Arbeitsbereiche, die
  Person, deren Rechercheansicht sie gilt, Zeitpunkt und Gültigkeit; Anlegen und Widerruf stehen in der
  Freigabe selbst, gelöscht wird sie nie. Sie gilt für die Ansicht dieser Person in jedem der genannten
  Bereiche. Protokolliert werden Anlegen und Widerruf, nicht die einzelnen Suchanfragen. Jede Freigabe wird
  beim Lesen und vor dem Speichern vollständig geprüft (`releases.validate`): Inhalt, Zeiten (angelegt nicht
  in der Zukunft, gültig bis nach dem Anlegen) und Widerruf (wann, wer, warum; Zeitpunkt zwischen Anlegen und
  jetzt). Eine Datei, die das nicht erfüllt, ist keine Freigabe. Die Dateien sind nicht signiert: Wer in den
  Speicher schreiben kann, kann eine stimmige Freigabe anlegen, wie er einen Arbeitsbereich anlegen kann.
- Aus C1.4: Die Freigaben werden zu Beginn einer Suche und **unmittelbar vor der Ausgabe erneut** gelesen.
  Endet eine Freigabe während einer laufenden Suche (Widerruf, Ablauf, beschädigte Datei, Bereich ohne
  Schutzstufe), enthält die Antwort nichts aus dem betroffenen Bereich und nennt ihn nicht. Eine Seite, die
  mehr als die Suche zeigt (Suchergebnis, Themenliste, geltende Freigaben), beruht als Ganzes auf **einer**
  letzten Lesung der Freigaben (`research.view`): Suche und Themen werden zuerst gelesen, die Freigaben
  zuletzt, und alles wird auf das gekürzt, was diese Lesung nennt; danach wird nichts mehr gelesen. Zwischen
  dieser Lesung und der Anzeige im Browser liegt nur noch das Erzeugen der Seite; eine schon angezeigte Seite
  wird nicht zurückgeholt.
- Aus C1.4: Die Themenliste der Rechercheansicht nennt ein Thema nur, wenn es in einem Bereich der Ansicht
  mindestens eine Aussage hat, die die Suche jetzt zeigen würde. Themen nur mit ungeprüften, verworfenen,
  gesperrten oder nicht mehr erlaubten Aussagen, oder nur mit Dokumenten und Fällen, fehlen dort (auf der
  Seite „Themen“ des eigenen Bereichs stehen sie weiter).
- Aus C1.4, Zugriffsgrenze: **Die Rechercheansicht** (`knowledge/research.py`, Seite „Recherche“) nennt
  keinen Arbeitsbereich, den keine für diese Person gültige Freigabe nennt: nicht in Treffern, Zahlen,
  Facetten oder der Themenliste, und auch keine widerrufene, abgelaufene oder fremde Freigabe. **Die
  Verwaltung** (`knowledge/release_admin.py`) ist davon getrennt und nennt die anderen Arbeitsbereiche des
  Speichers als mögliche Ziele sowie alle Freigaben des Bereichs. Sie gibt es nur dort, wo Verwalten gemeint
  ist: auf der Kommandozeile (`knowledge research release | releases | revoke`, wie `workspace list`) und in
  einer Redaktion, die mit `--manage-releases` gestartet wurde; sonst antwortet die Verwaltungsseite mit 403.
  Die Seite „Fall wechseln“ (Januar 2027) nennt die Arbeitsbereiche ebenfalls, wie der Starter, nur um einen davon zu öffnen.
- Aus C1.4, bestehende Einschränkung: **Personennamen sind nicht authentifiziert.** Die Person einer Freigabe
  ist, wie der Akteur überall, der beim Start genannte Name (`--actor`). Wer auf diesem Speicher ein Kommando
  oder eine Redaktion mit einem Namen starten kann, hat die Ansicht und die Verwaltungsrechte dieses Namens;
  die Freigabe trennt Vorgänge und Zwecke, nicht Menschen. C1.4 führt keine Benutzerverwaltung ein; Benutzer
  und Rollen kommen mit Schritt E in dieselbe Prüfung.
- Aus C1.4: Eine Freigabe entsteht erst, nachdem der Aussagenindex jedes genannten Bereichs gebaut ist
  (`release_admin.create`: prüfen, Indizes bauen, speichern). Scheitert ein Index, gibt es keine Freigabe;
  ein schon gebauter Index bleibt (abgeleitete Daten seines Bereichs), ein neuer Versuch baut alle neu.
- Aus C1.4: Die Rechercheansicht (`knowledge/research.py`) fragt jeden Bereich mit seinem eigenen Kontext:
  Originale über die Schranke seiner Bibliothek, Aussagen über seinen Wissensspeicher (verwendbar: belegt,
  entschieden, nicht ersetzt, Text nicht verborgen). Was im Bereich der Ansicht gesperrt ist, ist auch aus
  einem anderen Bereich kein Treffer (strengste Regel, ADR-036). In einem anderen Bereich wird nichts
  gespeichert: sein Wissensspeicher wird nur lesend geöffnet, kein Schema wird nachgezogen
  (`sqlite_schema.reading_only`). Ein Bereich, dessen Speicher nicht auf aktuellem Schema-Stand sind oder
  gerade nicht lesbar sind, liefert nichts und wird als „nicht lesbar“ genannt, bis er einmal in sich
  geöffnet wurde.
- Aus C1.4: Dokumenttreffer werden je Partition gesucht und geprüft (`library.search_partitions`): Ein Treffer
  ist die Kopie der Partition, in deren Index er gefunden wurde, mit deren Metadaten und Adresse. Dieselben
  Bytes im Arbeitsbereich und im öffentlichen Bereich sind zwei Treffer, einer oder keiner, jeder für sich;
  eine Kopie, die in ihrer Partition nicht durch die Schranke kommt, wird nicht über die Kopie der anderen
  gezeigt. Fälle stehen am Treffer nur, wenn eine Kopie dieser Partition Mitglied ist.
- Aus C1.4: Der Aussagenindex je Bereich (`knowledge/claim_index.py`, Datei `aussagenindex.sqlite3`) ist
  abgeleitet und schlägt nur Kandidaten vor; gezeigt wird, was der Wissensspeicher im Augenblick der Suche
  zeigt. Er wird beim Anlegen einer Freigabe für die genannten Bereiche gebaut, in der Ansicht des eigenen
  Bereichs bei Bedarf nachgezogen, mit `knowledge claim-index` neu gebaut und bei jeder Sperre oder Löschung
  im Wissensspeicher entfernt. Der Index eines anderen Bereichs wird von der Ansicht nie gebaut: Fehlt er
  oder ist er älter als der Wissensstand, sagt die Ansicht das, und neuere Aussagen fehlen bis zum Neuaufbau
  dort. Eine Suche nach Thema braucht keinen Index. „Älter als der Wissensstand“ erkennt ein Fingerabdruck
  über jeden Wert jeder Zeile der Tabellen, aus denen die Verwendbarkeit berechnet wird (Aussagen, Belege,
  Belegstände, Prüfungen, Entscheidungen, Sperren, Rückzüge, Textfreigaben), also auch geänderte Zeilen ohne
  neue Zeile. Verbleibende Grenze, mit Test: Was sich außerhalb der Wissensdatenbank ändert (Quellregeln,
  Sperren des öffentlichen Bereichs, Fallspeicher), ändert den Fingerabdruck nicht. Wird eine Aussage so
  wieder verwendbar, findet die Wortsuche sie erst nach dem nächsten Neuaufbau, die Themensuche sofort; wird
  sie so unverwendbar, wird sie nie gezeigt. Datenbank und Index sind zwei Dateien: Ein Schreibvorgang
  zwischen dem letzten Lesen und dem Speichern des Index lässt sich nicht ausschließen. Er wird direkt nach
  dem Speichern gesucht; dann sagt der Index von sich selbst, dass er veraltet ist. Unabhängig davon
  vergleicht jede Suche den Fingerabdruck erneut mit der Datenbank. Texte von
  Aussagen, deren Berechtigung ohne Sperre entzogen wurde, bleiben bis dahin im Index, werden aber nie
  gezeigt.
- Aus C1.4: Treffer werden je Bereich in dessen eigener Rangfolge gezeigt, nicht über Bereiche hinweg
  gereiht (die Werte verschiedener Indizes sind nicht vergleichbar). Treffer eines anderen Bereichs haben
  in der Redaktion keine eigene Seite. Die semantische Suche steht nur zur Verfügung, wenn ein lokales
  Modell eingerichtet ist (`OI_EMBEDDING_MODEL`) und die Bereiche damit eingebettet wurden. Dasselbe Thema
  wird über seine Kennung `thema:<kurzname>` zusammengeführt; ein Abgleich verschieden benannter Themen
  findet nicht statt. Die Abnahme lief mit Testdaten.
- Der Webseiten-Import holt keine Seiten aus dem Netz. Die Person lädt die Datei selbst herunter und nennt
  die Adresse.

## Messung

Je Schritt, an Dokumenten, die nicht in der Entwicklung verwendet wurden:
- Zeit vom Hochladen bis zum zitierbaren Text;
- Anteil der Dokumente mit lesbarem Text;
- Treffer der fallübergreifenden Suche, die eine Person als relevant bewertet;
- Prüfzeit je Aussage aus einem neuen Dokument.

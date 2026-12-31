# Plan: Wissensplattform und Monitoring öffentlicher Quellen

Stand: 29.12.2026 (C1 mit C1.1 bis C1.4 abgeschlossen: [c1-plan.md](c1-plan.md); C2 in vier Schritten,
C2.1 bis C2.3 abgeschlossen: [c2-plan.md](c2-plan.md); C2.4 gesperrt, bis die Korrekturschritte K0 bis K3a aus dem [Architektur- und Codeaudit II](audits/architecture-audit-after-c2-3.md) umgesetzt und abgenommen sind: [Korrekturplan](audits/korrekturplan-vor-c2-4.md), K0 abgeschlossen (PR #186, lokale Mac-Abnahme ausstehend), **K1 abgeschlossen** (PR #190, Merge-Commit `3d3cc43` vom 30.11.2026; ADR-079 umgesetzt und aktiv; persönliche MacBook-Abnahme auf `03957db`), **K2 abgeschlossen** (PR #195, Merge-Commit `06cbc81` vom 5.12.2026, Auftrag #192; ADR-080 umgesetzt und aktiv; MacBook-Abnahme am 5.12.2026, [Protokoll](audits/k2-abnahme-macbook.md)); **K3a abgeschlossen** (Auftrag #198, PR #200, Merge-Commit `81644eb` vom 11.12.2026; Abnahme am Stand `5bd2351` mit benannten Ausnahmen, [Protokoll](audits/k3a-zurueckgestellt.md#abnahme-von-k3a-am-11122026); mit K3a sind die eingefrorenen Bausteine entfernt, K8c); **Umbau der verborgenen Wortlaute abgeschlossen** (Auftrag #204, PR #205, Merge-Commit `9a264ee` vom 12.12.2026; ADR-081, Schemaschritt 17; die benannte Ausnahme „Artikelseiten“ aus K3a ist damit erledigt, [Protokoll](audits/k3a-zurueckgestellt.md#umbau-der-verborgenen-wortlaute-abgeschlossen-am-12122026)); **Vereinfachungsaudit abgeschlossen** (Auftrag #207, [Bericht](audits/vereinfachungsaudit-nach-k3a.md), [Vereinfachungsplan](audits/vereinfachungsplan.md)); am 17.12.2026 hat die Eigentümerin die Entscheidungen 1 bis 4 und 8 angenommen, **Abschnitte A und B (Pakete 1 bis 13) abgeschlossen** (PR #209, `879f32c`, und PR #210, `237043a`). Seit dem 26.12.2026 gilt der [Entwicklungsplan](#entwicklungsplan-seit-dem-26122026) unten: zuerst ein veröffentlichter Beitrag. Über die übrigen Pakete und die Freigabe von C2.4 entscheidet die Eigentümerin. Diese Zeile ist die einzige Stelle mit dem Projektstand; andere Dokumente verweisen hierher.
26.11.2026 Rechercheplaner angenommen, Strang R unten; 25.11.2026 Architektur-Audit vor C1.1: C1.0e,
Einstufung der Bausteine, Architekturentscheidungen unten; zuvor 24.11.2026 Wissensplattform ergänzt, [ADR-068](architecture/decisions/0068-knowledge-layer-and-editorial-workplace.md),
Zielbild [wissensplattform.md](wissensplattform.md)). Ersetzt den Sanierungsplan vom 25.10.2026
([archiviert](archive/2026-11-dokumentanalyse/sanierungsplan.md)) als Arbeitsgrundlage.
Begriffe wie Fassung, Vorschrift, Akteur und Übereinstimmung: [CONTEXT.md](../CONTEXT.md).

## Ziel

Open Intelligence beobachtet öffentliche Quellen über ihre offiziellen Schnittstellen und
meldet einem Menschen, was zu seinen Themen und Namen neu ist oder sich geändert hat:
Bundestagsdokumente, Lobbyregister, Gerichtsentscheidungen, Unternehmens- und
Kennungsregister, später Ausschreibungen und Förderaufrufe. Jeder Treffer führt mit einem
Klick zur exakten Stelle im gespeicherten Original.

Ein Mensch prüft, was zählt. Das System erschließt, sortiert und belegt; es urteilt nicht.

Darauf baut die **Wissensplattform** (Entscheidung vom 24.11.2026): Aus den Fällen entsteht dauerhaftes,
überprüfbares Wissen (Aussagen mit Belegständen und Prüfvermerken, Wissenseinträge), das in einer
gemeinsamen privaten Bibliothek fallübergreifend zusammengeführt und in der lokalen **Redaktion**
geschrieben, geprüft und als Export ausgegeben wird. Öffentlich wird nur, was ausdrücklich freigegeben
und nach Lobbyregister-Compliance veröffentlicht wird. Gesetzgebung und
Finanzlobby sind die ersten Anwendungsfälle, keine Grenzen. Begriffe: [CONTEXT.md](../CONTEXT.md),
Abschnitt „Wissen und Redaktion“.

Erster Anwendungsfall: **Finanzlobby** – welche Organisationen im Finanzbereich laut
Lobbyregister wie viel Aufwand treiben, für wen sie arbeiten, welche dokumentierten Kontakte
mit der Bundesregierung es gibt (Antworten auf Kleine Anfragen; Untergrenze, keine
vollständige Zählung) und welche Registerverbindungen bestehen.

Zweiter Strang: **Gesetzgebung** – wie ein Gesetz über seine Fassungen entsteht und welche
Stellungnahmen aus dem Lobbyregister vor passenden Änderungen standen. Er baut auf den Fällen
(`cases/`) und dem Textabgleich auf und wird vor den weiteren Monitoring-Schritten gebaut
(siehe Reihenfolge).

## Warum der Wechsel

Die Dokumentanalyse-Phase (Oktober–November 2026,
Experimente als `archive/*`-Tags, siehe [eingefroren.md](eingefroren.md)) hat gezeigt:

- **Tragfähig:** Abruf und Speicherung öffentlicher Quellen mit Prüfsumme und Provenienz;
  exakte, vom Code erzeugte Belege über Zeilenverweise, auch mit einem lokalen Modell
  (Test 1 und 2: alle akzeptierten Belege byteidentisch; Code und Berichte auf dem Branch
  `archive/eval/local-vs-api-document-analysis`, siehe [eingefroren.md](eingefroren.md)).
- **Nicht tragfähig als Produktkern:** automatisch bedeutungstreue Aussagen mit Sprecher,
  Akteur und Vorbehalten. Weder das lokale `gpt-oss:20b` noch GPT-5.1 oder ein
  Prüfaufruf leisten das verlässlich; mehr Abdeckung brachte neue Bedeutungsfehler.

Monitoring nutzt die tragfähigen Teile: Abruf, Änderungserkennung, Suche und exakte
Fundstellen sind deterministisch; ein Modell ist höchstens Lesehilfe.

## Bausteine

| Status | Bausteine |
| --- | --- |
| **Aktiv, wird weiterentwickelt** | `knowledge/` (Wissensspeicher `wissen.sqlite3` je Bereich, Textfassungen, Artikel, Export), `redaktion/` (Starlette, Jinja2, KERN; Abhängigkeitsgruppe `redaktion`); `acquisition/` (Fetcher, Sammlung mit Versionsmarken, Connectoren DIP, Lobbyregister, NeuRIS/RII, GLEIF, Suche und Lesen früherer Anfragen auf FragDenStaat (`fragdenstaat.py`, speichert nichts), Quellbedingungen, Importkern `imports.py`); `data/` (Original-Speicher, Arbeitsbereiche, Schutzstufen, sicheres XML); `documents/` (Extraktion, Chunks, Volltext- und semantische Suche, Text eines Originals `source_text.py`, Textabgleich `reuse.py`); `comparison/` (Vergleichsaufträge, statische HTML-Ansichten); `cases/` (Fälle: Dokumente je Fragestellung mit Rolle, Fundweg und Bestätigung, Sammeln aus DIP-Vorgang und Lobbyregister, daraus erzeugte Aufträge); `ai/document.py`; `reports/store.py` (Bereinigung gespeicherter Berichte beim Löschen eines Originals); `core/`, CLI, Logging, Konfiguration |
| **Erhalten, derzeit ohne aktiven Nutzer** (funktionsfähig und getestet, wird gepflegt, aber von keinem aktiven Baustein aufgerufen; siehe [eingefroren.md](eingefroren.md#erhalten-derzeit-ohne-aktiven-nutzer)) | US-Quellen SEC, LDA, FARA (`acquisition/sec.py`, `lda.py`, `fara.py`, Teile von `lobby.py` und `cli.py`); `graph/` mit `analysis/sec_role.py`; `ai/model.py` (Modelladapter nach ADR-039, für die lokalen KI-Vorschläge in C2); `ai/evidence.py` (Byteprüfung, genutzt von `graph import-analysis`) |
| **Entfernt am 11.12.2026** (zuvor eingefroren; letzter vollständiger Stand im Tag `archive/eingefroren-vollstaendig-2026-12-11`) | siehe [eingefroren.md](eingefroren.md): Goldstandard und Prüfcockpit, `evaluation/`, Berichtspipeline `report` mit `reports/render.py`, `analyze-original` mit Stützungsprüfung, Prüfoberfläche `review/` |
| **Archiviert** (nicht in `main`, als `archive/*`-Tags) | Modellvergleich `bench` mit Zeilenbelegen und Abschnittsanalyse, Phase-B-Läufer `answer`, Architekturprüfung, Retrieval-Experimente E1–E9a, OpenSearch-Versuche; einzelne Teile (z. B. Zeilenbelege) werden bei Bedarf übernommen |
| **Nicht mehr verfolgte Ziele** | satzgenaue, bedeutungstreue Aussagenextraktion als Produktkern; automatische Prüfung von Sprecher und semantischer Stützung; Abdeckungsmetriken gegen einen Goldstandard als Fortschrittsmaß; Retrieval-Optimierung gegen die Gold-Fragen |

Die eingefrorenen Teile sind seit dem 11.12.2026 entfernt ([eingefroren.md](eingefroren.md)). Ein einzelnes
Stück davon wird nur übernommen, wenn ein aktiver Baustein es braucht; dann wird es zuerst hier als aktiv
eingestuft.

## Reihenfolge

### Entwicklungsplan seit dem 26.12.2026

Der erste veröffentlichte Beitrag kommt vor dem weiteren Ausbau. Das ändert die Reihenfolge vom 22.12.2026. Wo
Abschnitte weiter unten eine andere Reihenfolge nennen, gilt diese. Begründung und Einzelheiten:
[Vorschlag Demokratie-Recherche](vorschlag-demokratie-recherche.md).

| # | Schritt | Stand |
| --- | --- | --- |
| 1 | **Erster Beitrag zur Altersvorsorge:** drei bis fünf Seiten, zwei Bilder, jede Aussage mit Quelle, dazu eine Seite mit den Belegen | veröffentlicht am 28.12.2026 als Fassung 1: https://denkgut.eu/altersvorsorgedepot-2027/f1/; seit dem 29.12.2026 auch Fassung 2 aus dem Paket der Redaktion: https://denkgut.eu/altersvorsorgedepot-2027/f2/ |
| 2 | **Arbeit sichern:** Branch `recherche/lesegaenge` hochladen und abnehmen (Starter und Übungsbestand, Fließtext und Modellanschluss nach ADR-082, Sperren im öffentlichen Bereich, Lesung, Rechercheaufträge, Nachfragen und Zitatknopf nach ADR-083) | wartet auf die Freigabe der Eigentümerin (Hochladen, bezahlte Prüfläufe) |
| 3 | **Einfach veröffentlichen:** eine schlichte statische Seite unter denkgut.eu, von der Eigentümerin selbst hochgeladen | umgesetzt am 28.12.2026, Freigabe und Hochladen durch die Eigentümerin; Ausnahme von ADR-068/069 (siehe unten) |
| 4 | **Beitrag erweitern:** Vergleich mit früheren Reformen und anderen Ländern, dafür neue amtliche Quellen lesen | nach Schritt 1 |
| 5 | **Artikelseite („Editor“) und Ausgabe für Fließtexte** | gebaut am 28. und 29.12.2026, wird mit Schritt 2 abgenommen; was fertig ist und was offen bleibt: [Plan für den Editor](#plan-für-den-editor) |
| 6 | **Aufräumpaket, Pakete 14 bis 17, Abschlussabnahme K4** | danach; jedes Paket erst nach eigener Freigabe |
| 7 | **Zweites, ungesehenes Gesetz** auswerten, dann Akteure über beide Fälle (G3) | nicht freigegeben |
| 8 | **Bürgerrat Ernährung** als kleiner Fall, später Zahlenreihen und Kirchen | Vorschlag, nicht freigegeben |

- Der erste Beitrag entsteht außerhalb der Redaktion als einfache Webseite. Er ersetzt weder Freigabe noch Export der
  Redaktion. Veröffentlicht wird er erst nach ausdrücklicher Freigabe.
- Entschieden am 28.12.2026: Nach ADR-068 und ADR-069 (Punkt 11) erscheint unter denkgut.eu nur ein freigegebener
  Export der Redaktion. Für den ersten, von Hand gebauten Beitrag und seine korrigierten Fassungen gilt eine einmalige
  Ausnahme (Nachtrag in beiden ADRs). Die Bedingung eines Lobbyregister-Nachweises aus ADR-068 gilt dafür nicht.
  Jede neue Fassung braucht die Freigabe der Eigentümerin.
- Form für weitere Themen: kurzer Text, ein oder zwei Bilder, Belegseite. Die lange Auswertung bleibt privates
  Nachschlagewerk. Themen und Beteiligte werden vor dem Zeichnen gezählt, und die Seite erklärt die Auswahl.
- Übereinstimmung zwischen Forderung und Gesetz ist kein Nachweis einer Wirkung; Erfolgsquoten gibt es nicht.
- Noch zu entscheiden: ob Lesefunde mit verschwinden, wenn ein Dokument gelöscht wird (Entscheidung D im Vorschlag).

### Plan für den Editor

Stand: 29.12.2026. Grundlage: [ADR-082](architecture/decisions/0082-flowing-text-with-locked-quotes.md), Bedienung:
[redaktion-editor.md](redaktion-editor.md). Ziel: Die Autorin bekommt einen fertigen Artikel, liest ihn, schreibt selbst
hinein und gibt ihn einmal frei. Zwei frühere Pläne gelten nicht mehr: die acht Editorschritte vom 19.12.2026 (Absatz für
Absatz in Markdown) und der Editor mit Hinweiskarten, den die Eigentümerin am 28.12.2026 abgelehnt hat („Ja, umbauen“).

**Fertig, noch nicht abgenommen**

- Artikelseite mit dem fertigen Text: direkt hineinschreiben, Überschriften, Fett, Kursiv, Listen und Links; Zitate sind
  gesperrt, Interview-Zitate änderbar; Tabellen und Bilder stehen als Ganzes im Text.
- Was die Autorin selbst schreibt, bleibt bei neuem Stil und Nachrecherche Wort für Wort stehen.
- Nachrecherche vom Artikel aus; das Ergebnis kommt als neue Fassung an seiner Stelle zurück.
- „Kurz nachfragen“, „Anderer Stil“ und „In meinen Text übernehmen“ für einzelne Zitate.
- Angaben für Suchmaschinen, frühere Fassungen, eine Freigabe für den ganzen Text, Druckansicht als Arbeitsansicht.
- Ausgabe als Paket für denkgut.eu ([denkgut-paket.md](denkgut-paket.md)). Denkgut hat am 29.12.2026 das erste Paket
  aufgenommen; es ist dort als Fassung 2 des Beitrags zur Altersvorsorge veröffentlicht.

**Offen; jeder Punkt beginnt erst mit einer eigenen Freigabe**

| Punkt | Was fehlt |
| --- | --- |
| Wünsche aus dem Schreiben | Erfahrungen der Autorin mit der Artikelseite sammeln; sie bestimmen, was als Nächstes kommt |
| Druck und Bücher | Form der Fußnoten und des Quellenverzeichnisses festlegen, danach eine endgültige Druckausgabe |
| Rechercheagent, Stufe 2 | Dokumente von einer Internetadresse einsammeln ist freigegeben und gebaut (30.12.2026, [ADR-084](architecture/decisions/0084-documents-fetched-from-an-address.md)), samt Liste der nicht geholten Adressen je Fall. Danach in dieser Reihenfolge: Zitate fest an die Fußnoten ([Plan](plan-zitate-an-fussnoten.md), alle drei Stufen gebaut am 30.12.2026), früherer Gesetzesstand, Gegenprüfung |
| Textformate | eine Längenanzeige zur Orientierung; Format (Kompakt, Analyse, Dossier) und Thema je Artikel sind gebaut (31.12.2026, ADR-082). „Sachbuch“ ist kein Format eines Artikels; es gehört zu „Druck und Bücher“ |
| Eigene Recherche | Interviews mit Freigabestand und eigene Fotos neben den amtlichen Quellen |
| Belege im Text | „sinngemäß übernommen“ und Verlaufsbefunde als eigene Bausteine; Zahlen und Berechnungen mit Quelle |
| Prüfer | ein zweiter KI-Prüfer; er läuft heute nur über die Kommandozeile, nicht auf der Artikelseite |
| Skript der Seite | wird im Browser nur von Hand geprüft; ein automatischer Test bräuchte eine neue Abhängigkeit |

### Bisherige Reihenfolge

G1 und G1b sind abgeschlossen. Seit dem 24.11.2026 zuerst der Strang **Wissensplattform** bis zum
abgenommenen Prototyp (B1–B7), dann Schritt C; G2 und G3 gehen in Schritt C auf, das Monitoring folgt
danach ab Schritt 1. Grund: G2 und G3 brauchen einen Ort für bestätigte Aussagen, den die Wissensebene
schafft. Jeder Schritt ist ein eigener PR gegen `main`.

### Strang Wissensplattform

| # | Schritt | Ergebnis |
| --- | --- | --- |
| B1 | Begriffe und Entscheidung: ADR-068, `CONTEXT.md`, dieser Plan | entschieden |
| B2 | Wissensspeicher: Wissenseinträge, Aussagen, Belege, Belegstände, Prüfvermerke, Beziehungen, Modellläufe, Sperrungen; Textfassungen; Verlaufsreferenzen mit Momentaufnahme; Befehle `knowledge …` | Aussage mit geprüftem Beleg und Prüfvermerk über die Kommandozeile |
| B3 | Artikel: Versionen, Passagen mit Kennzeichnung und Passagenprüfung (Text, Belegstand, Kontext), Kommentare, Textvorschläge (Datenmodell), Status, Import/Export von Markdown, Versionsvergleich | Freigabe nur mit vollständig geprüften Passagen und bestätigten Aussagen |
| B4 | Export: Vorprüfung, statische Seiten im KERN-Design, Manifest, umgekehrter Index und „betroffen“ bei Quellenrückzug; kein Upload | lokaler Export, der nie als Veröffentlichung gilt |
| B5 | Redaktion I: Starlette-App, Fälle, Aussagen prüfen | Prüfen ohne Terminal |
| B6 | Redaktion II: Schreiben, Passagenprüfung, Versionen, Vorschau, Export | Schreiben ohne Terminal |
| B7 | Abnahme am Fall Altersvorsorgereform ([Abnahmekriterien](wissensplattform.md#8-abnahmekriterien-für-den-prototyp-b7)) | abgenommen am 25.11.2026 (#155); Bedienprobleme in C1.0a, Oberflächen für Sperren, Quellenrückzug und betroffene Passagen in C1.0c, für Widersprüche in C1.3 ([c1-plan.md](c1-plan.md)) |
| C | nach Abnahme: allgemeine Plattform, siehe „Phase C“ unten | – |
| D | Serverfähigkeit und Migration (siehe „Langfristiges Betriebsziel“) | Arbeitsbereich wandert ohne erneute Recherche oder KI-Analyse vom Rechner auf einen Server und zurück |
| E | Mandantenfähigkeit und Sicherheit (ADR-060, Sicherheitsstrang) | Benutzer, Gruppen, Rollen je Mandant; Trennung in allen Speichern |
| F | Netzbetrieb und Veröffentlichung | Betrieb über Internet oder VPN; statische Veröffentlichung nur freigegebener Inhalte |

Bestehende Fälle, Arbeitsbereiche und Fallausgaben bleiben unverändert; keine kostenpflichtigen
Modellaufrufe; keine öffentliche Veröffentlichung im Prototyp.


### Phase C: allgemeine Recherche-, Wissens- und Publikationsplattform

Open Intelligence ist keine auf Gesetzgebung beschränkte Plattform (Klarstellung vom 25.11.2026).
Gesetzgebung und Finanzlobby sind die ersten Anwendungsfälle. Phase C baut auf der vorhandenen
Architektur auf (Original-Speicher, Arbeitsbereiche, Fälle, Wissensspeicher, Artikel, Export,
Redaktion) und beginnt erst nach der Abnahme von B7; B6 und B7 werden dadurch nicht verzögert.
Reihenfolge und Zuschnitt der Schritte werden vor Beginn festgelegt, jeweils als eigene PRs.
Erster Abschnitt: **C1** (Dokumentenimport, Bibliothek, Themen, fallübergreifende Suche, dauerhafte
Kennungen, Prüfaufwand nach Art der Wiedergabe), Plan in [c1-plan.md](c1-plan.md).

- **Allgemeiner Dokumentenimport über die Redaktion**, besonders PDF-Dateien, Studien, Gutachten und
  wissenschaftliche Veröffentlichungen: Upload in den Original-Speicher des Arbeitsbereichs mit
  Herkunft (öffentliche Adresse oder interne Quelle), Quellbedingungen und Weitergaberegel; Text über
  die vorhandene Extraktion (`documents/`, Docling optional, OCR bei Bedarf); interne Uploads ohne
  öffentliche Herkunft bleiben vertraulich (ADR-067); externe KI für eine hochgeladene Datei nur mit
  ausdrücklichem Opt-in, eine angegebene Adresse allein gibt sie nie frei (ADR-072).
- **Fallunabhängige Recherche und Dokumentanalyse**: Aussagen, Belege und Artikel auch ohne Fall;
  Volltext- und semantische Suche über die Originale eines Bereichs (`documents/index.py`).
- **Thematische Wissenssammlungen**: Wissenseinträge der Art `thema` als Sammlungen mit eigener Seite;
  die gemeinsame private Bibliothek (Teilen nach ADR-062, Punkt 4 der dauerhaften Ziele).
- **Mehrfachzuordnung**: Dokumente und Aussagen gehören zu mehreren Themen und Fällen zugleich, über
  Beziehungen (`links`), ohne Kopien.
- **Fallübergreifende Suche in bestätigten Erkenntnissen**: Suche nur über verwendbare Aussagen mit
  Status, Belegen und Fundstellen; Herkunft (Fall, Thema, Bereich) sichtbar; über Bereiche hinweg nur
  mit ausdrücklicher, zweckgebundener Recherchefreigabe (ADR-060/062), getrennt von Wissensübernahme und
  Veröffentlichung; Grenzen von Bereichen und Schutzstufen gelten auch für Zahlen, Facetten und Snippets.
- **Wiederverwendung von Wissen** in Artikeln, Dossiers und Buchkapiteln: Aussagen per `[[A…]]` aus der
  Bibliothek, Sammlungen (Dossier, Buch) aus geordneten Artikeln mit eigener Version und Freigabe.
- **Lokale KI-Analyse auch für vertrauliche Dokumente**: Vorschläge (Aussagen, Zusammenfassungen,
  Textüberarbeitungen) über Ollama auf diesem Rechner, nie als bestätigt gespeichert, mit Modelllauf;
  vertrauliche Dokumente nur lokal; externe KI nur, wo Bedienerin, jede Quelle und die Schutzstufe des
  Bereichs es erlauben (Prüfung vor jedem Aufruf, Sicherheitsstrang).
- **Redaktioneller Prüfgrundsatz** (25.11.2026, ADR-068): Die menschliche Redaktion prüft die
  inhaltliche Leistung der KI, nicht erneut technisch verifizierte Zitate.
  - Wortlaut, Fundstelle, Seite und Quellenzuordnung prüft die Maschine.
  - Sinngemäße Wiedergaben, Zusammenfassungen, Interpretationen, Schlussfolgerungen, Bewertungen und
    quellenübergreifende Analysen bestätigt, ändert oder verwirft eine Person; sie kann auch weitere
    Recherche verlangen. Die Originalpassagen stehen dabei mit Kontext, Titel und Seite daneben.
  - Ein korrektes Zitat beweist nie die daraus gezogene Schlussfolgerung.
  - Bestätigtes wird ohne neue Einzelprüfung wiederverwendet, solange Bedeutung, Belegstand und Kontext
    gleich bleiben.
  - Die Freigabe des Gesamtartikels bleibt.
  - Wörtliche Wiedergaben sind ohne Einzelprüfung nur verwendbar, wenn sie nichts hinzufügen (keine
    Interpretation, Bewertung oder Tatsachenbehauptung). Eine Sammelprüfung gibt nichts durch eine
    Voreinstellung frei.
  - Abgleich mit B5–B7 und Umsetzung als Schritt **C1.0d** in [c1-plan.md](c1-plan.md), als Nächstes vor C1.1.
- **Redaktion als durchgängige Arbeitsoberfläche** (Zielbild seit B6): links die dauerhafte Navigation
  (Übersicht, Fälle, Quellen, Wissensbibliothek, Organisationen, offene Prüfungen, Artikel, Dossiers,
  Buchprojekte, Exporte), in der Mitte der aktive Arbeitsbereich, rechts der Kontext (Belege,
  Originaltext, Prüfentscheidungen, KI-Textvorschläge); noch nicht gebaute Bereiche sind in der
  Navigation als „Phase C“ gekennzeichnet.
- **Lesung eines Falls durch eine Claude-Sitzung** (Entscheidung der Eigentümerin vom 25.12.2026,
  [ADR-083](architecture/decisions/0083-reading-by-a-claude-session.md)): aktiver Baustein. Drei Lesegänge und ein
  Prüfer liefern Einträge mit wörtlichen Zitaten; daraus entstehen Lesefassung und Detailauswertung. Freigegeben und gebaut
  sind geschütztes Lesen, Prüfung der Einträge, beide Berichte und die Seite „Rechercheaufträge“ der Redaktion (Auftrag
  ablegen, Stand, Ergebnis, Lesefassung als Fließtext weiterschreiben), dazu die Knöpfe „Kurz nachfragen“ und „Anderer
  Stil“ über die API („Kurz nachfragen“ am 26.12.2026 von der Eigentümerin mit
  einem echten Modell benutzt). Noch nicht freigegeben: Abnahme an einem ungesehenen Gesetz. Die semantische Stützung liest nur eine KI.
- **Fließtext mit unveränderbaren Zitaten** (Entscheidung der Eigentümerin vom 22.12.2026,
  [ADR-082](architecture/decisions/0082-flowing-text-with-locked-quotes.md)): aktiver Baustein, zweite Textart
  neben den Artikeln. Ein Modell schreibt den Entwurf, ein zweites kann Hinweise melden, die Autorin ändert auf der
  Artikelseite und gibt den ganzen Text einmal frei. Der wörtliche Abgleich jedes Dokument-Zitats, Sperren und
  Weitergaberegeln bleiben erzwungen. Die Hinweise des prüfenden Modells sind Vorschläge und kein
  automatisches Urteil über semantische Stützung; dieses Ziel bleibt aufgegeben, und ein freigegebener Text
  weist die Stützung als nicht einzeln von einer Person bestätigt aus. Die Artikel mit
  Passagenprüfung bleiben unverändert. Was gebaut und was offen ist, steht im [Plan für den Editor](#plan-für-den-editor).
  Schreiber und Prüfer lassen sich außerdem über `scripts/fliesstext.sh` am Übungsbestand starten, mit Kostenschätzung vor
  dem Senden und einer Obergrenze je Auftrag ([Kurzanleitung](redaktion-kurzanleitung.md)).
- Aus der bisherigen Planung: G2 als Vorschlagsquelle, G3 als Akteursübersicht (Organisationen),
  Monitoring-Anschluss, öffentliche Bibliothek und Upload erst nach Lobbyregister-Compliance.
- **Vorkehrungen für D–F schon in Phase C** (siehe „Langfristiges Betriebsziel“), ohne PostgreSQL-Migration,
  öffentlichen Server oder vollständige Mandantenverwaltung zu bauen: neue Einträge (Themen,
  Beziehungen, importierte Dokumente) erhalten stabile Kennungen, die nicht von Pfad, Rechner oder
  Datenbankzeile abhängen; neuer Speicherzugriff läuft über die vorhandenen Speicherklassen statt über
  direkte Dateipfade oder SQL in Fachfunktionen; Suchindizes, Such-Chunks und Einbettungen sind aus
  Originalen und Konfiguration neu erzeugbar und tragen Bereich und Schutzstufe. Beweisrelevante
  Textfassungen und Befund-Momentaufnahmen sind dagegen Bestandsdaten und werden nie neu erzeugt.

### Architekturentscheidungen aus dem Audit vom 25.11.2026

- **Eine Fachlogik für alle Zugangswege.** Kommandozeile, Redaktion und spätere Web-API sind dünne
  Adapter über `KnowledgeStore`, `Articles`, `Exporter` und dem Importkern (`acquisition/imports.py`). Jede
  Fach- und Schutzregel liegt dort, nicht im Handler oder Befehl (C1.0e). Datenzugriffe laufen über
  `ScopeContext` und die Speicherklassen, also immer in einem Bereichs- und Berechtigungskontext.
- **Keine Vorabinfrastruktur.** Keine PostgreSQL-Migration vor Schritt D, keine generische
  Repository-Abstraktion (heute gibt es je Speicher genau eine Umsetzung), kein Service-Framework zwischen
  Adaptern und Fachmodulen, keine zusätzlichen Infrastrukturkomponenten.
- **Fallmitgliedschaft hat genau eine maßgebliche Quelle: die Mitglieder in `cases/` (`CaseStore`).**
  Die Beziehung „Original `part_of` Fall“ (C1.3, [c1-plan.md](c1-plan.md) §7) wird daraus abgefragt, nie
  als eigene Zeile in `links` gespeichert. So gibt es keine zweite Speicherung, die abgeglichen werden
  müsste. Das Entfernen eines Mitglieds bekommt in C1.3 einen Grund (Vermerk statt Löschen). Themen- und
  Aussagebeziehungen bleiben in `links`.
- **Spätere Vereinfachungen zum passenden Schritt** (Audit K5–K7):
  - K5, gemeinsames Connector-Interface (Basisklasse, Prüfhaken, Fehlertexte, Zwischenspeicher): mit
    Monitoring-Schritt 2, wenn Connectoren inkrementell laufen;
  - K6, ein öffentliches Seitengerüst für die statischen HTML-Seiten: bei der nächsten Änderung einer
    dieser Seiten, spätestens vor Schritt F;
  - K7, ein Manifest-Modul für Fallpaket und Export (atomar, nachprüfbar): vor Schritt F.
- **Öffentliche Seite getrennt von der Redaktion.** Die spätere öffentliche Publikationsoberfläche
  (Denkgut.eu, Astro) liest nur einen versionierten, freigegebenen Export. Die interne Redaktion bleibt
  Jinja2 mit HTMX (ADR-069); beide teilen keinen Code.
- **K8c**, Archivierung des Gold-, Prüf- und Evaluationsstrangs: erledigt am 11.12.2026, aus dem Repository entfernt (Tag `archive/eingefroren-vollstaendig-2026-12-11`).

### Strang Rechercheplaner

**Architektur angenommen am 26.11.2026 (ADR-073 bis ADR-075, PR #170); nichts davon ist umgesetzt.** Konzept,
Datenmodell, Freigabepunkte, Budgets und Abnahmetests: [rechercheplaner.md](rechercheplaner.md). Die
Bausteine oben ändern sich erst, wenn ein Schritt R gebaut ist. **Beginn:** erst nachdem C1 abgeschlossen
ist (seit 27.11.2026 der Fall, #181), die bekannten Fehler behoben sind und die CI wieder zuverlässig grün ist.
Begonnen ist kein Schritt R.

Ziel: Ein dialogorientierter Rechercheplaner in der Redaktion, bei dem die Forschungsfrage die Recherche
steuert und das Publikationsziel (Denkgut-Format, Wortbudget) ihren Umfang begrenzt. Eine Person bestätigt
die Vereinbarung (P1) und gibt das Recherchekonzept mit seiner Außenfreigabe frei (P2). Danach arbeitet die
Recherche alle Fragen durchgehend ab, beginnend mit der eigenen Wissensbasis, und sammelt Entscheidungen im
Prüfkorb. Sie hält nur bei notwendiger Auftragsänderung, nicht auflösbarem Hindernis, erschöpftem
Gesamtbudget, Frist oder Haltewunsch. Kein automatischer Abschluss ersetzt eine Aussageprüfung. Jeder
Netzzugriff geht durch eine Entscheidung über den Quellzugriff (geplant, ADR-075) mit ausdrücklicher Connector-Erlaubnis je Bereich, neue
Schutzstufe `rein_lokal`. Quellenqualität wird bezogen auf Quellentyp, Frage und Aussage bewertet
(Dokument, Belegeignung, Erkenntnisgrundlage), mit versionierten Bewertungsprofilen, ohne Gesamtnote; die
Auswahl ist mehrstufig mit einer technischen Grundlinie, die immer nutzbar bleibt. Durchsetzung im Code,
kein Agenten-Framework, keine Bewertungsplattform.

**Reihenfolge (Entscheidung F5):** zuerst C1 abschließen (abgeschlossen am 27.11.2026); danach Strang R, verzahnt mit C2;
gemeinsame Infrastruktur (Quellzugriff und Connector-Interface mit Monitoring-Schritt 2, dauerhafte
Hintergrundaufträge, lokale KI-Vorschläge, Sammlungen) nur einmal.

| # | Schritt | Ergebnis |
| --- | --- | --- |
| R0 | Konzept, ADR-073–075, dieser Abschnitt | angenommen am 26.11.2026 (PR #170) |
| R1 | Quellzugriff unter einer Autorisierung, `rein_lokal`, Connector-Interface (K5) und Katalog; alle bestehenden Connectoren darüber | kein Netzzugriff ohne Entscheidung, auch nicht über die Kommandozeile oder Weiterleitungen |
| R2 | Projekt, Vereinbarung, Konzept mit Außenfreigabe ohne KI; P1/P2; ein Fall je Projekt | Ausführung ohne freigegebenes Konzept technisch verweigert; Löschung hat Vorrang |
| R3 | Bestandsaufnahme: Vorhandenes, Veraltetes, Lücken, Analysevermerk | keine externe Aufgabe für Beantwortetes |
| R4 | Ausführung ohne KI: Aktionszustände, Grenzen auf drei Ebenen, Ausführungssperre, Wiederanlauf, Kandidaten, Quellenfamilien, Prüfkorb | kein unkontrollierter Wiederholungsaufruf; kein zweiter Prozess |
| R5 | Fortschritt und Abschluss ohne KI: drei Stände je Frage, Qualitätskriterien, Gegenbelegsuche, Recherchegrenzen; Bewertungseinträge (technisch, Person) mit allgemeinem Profil und Profilen für parlamentarische Dokumente und Lobbyregister; technische Grundlinie der Vorauswahl | **Meilenstein: vollständiger Ablauf ohne Modell** an einer echten Finanzlobby-Frage |
| R6 | OpenAlex und Crossref nach Quellenprüfung; Studienprofil nach Prüfung der Referenzen | wissenschaftliche Quellen, Volltext nur mit Lizenz, Rücknahmen aus Anbieterangaben |
| R7 | Aussagenvorschläge und Quellenbewertung mit lokalem Modell (mit C2) | Vorschläge im Prüfkorb, manuelle Abnahme nach AGENTS.md, empirische Prüfung der Bewertung an einem kleinen Referenzdatensatz |
| R8 | Planungsgespräch und Konzeptvorschlag | Gespräch kann keine externe Suche auslösen; Vorschlag wirksam erst nach P2 |
| R9 | Adaptive Steuerung und KI-Vorauswahl mit Modell | Kanarienwort aus dem inneren Kontext erscheint in keiner Anfrage; KI-Vorauswahl nur eingeschaltet, wenn sie die technische Grundlinie empirisch übertrifft |
| R10 | Publikationsplan und Manuskriptprüfung (mit Sammlungen aus C2) | Kapitel über Budget und Passagen ohne Fragenbezug werden gemeldet |

Abnahmetests je Schritt (Sicherheit S1–S13, Budget B1–B9, Wiederanlauf W1–W7, Abschluss A1–A8,
Quellenbewertung Q1–Q9, Wiederverwendung V1–V4, Löschung L1–L4; empirische Prüfung 13.5): [rechercheplaner.md, Abschnitt 13](rechercheplaner.md#13-implementierungsplanung-und-abnahmetests).
Keine kostenpflichtigen Modellaufrufe in der Testsuite.

### Strang Gesetzgebung

| # | Schritt | Ergebnis |
| --- | --- | --- |
| G1 | Verlauf je Vorschrift, ohne Modell: Vorschriften (Artikel + §) und Anlagen je Fassung erkennen und über Fassungen zuordnen (vorgeschlagen, Unsicheres bestätigt), Zustand je Fassung, Wortvergleich, Begründung als eigene Ebene, Stellungnahmen „zitiert“ und „Wortlaut geteilt“ zeitlich einsortiert. Die Beschlussempfehlung ist keine Fassung; sie zeigt Ausschussänderungen und liefert deren Begründung. Ändernde Artikel zunächst als ein Block je Artikel | neue Seiten in der Fallansicht (`case compare`); abgenommen am StromVKG (Kostenerstattung der ÜNB, Schwarzstart-Ausnahme, Reduktionsfaktor, Kriterien für Langzeitspeicher sichtbar) und an zwei ungesehenen Gesetzen aus dem Finanzbereich: Umsetzung der Verbraucherkreditrichtlinie (DIP-Vorgang 325529) und Altersvorsorgereformgesetz (DIP-Vorgang 329543) |
| G1b | Änderungsgesetze, ohne Modell. Abnahme von G1 (#97) an Verbraucherkreditrichtlinie und Altersvorsorgereformgesetz: im Finanzbereich ändern Gesetze meist andere Gesetze, G1 zeigt dort fast nichts; daher neu entschieden (19.11.2026): Einheit in ändernden Artikeln ist die geänderte Vorschrift („BGB § 356b“, „EGBGB Artikel 247 § 6“, „KWG Anlage 2“), Inhalt sind ihre Änderungen, nicht der geltende Wortlaut; übrige Änderungen je Gesetz unter „Sonstige Änderungen“; Gesetzesnamen aus dem Artikeltitel plus gekennzeichnete Abkürzungstabelle. Zuordnung über Gesetz + Nummer; Zustände neu geändert, geändert, unverändert, Änderung entfallen, durch Maßgabe geändert. Gesetzesbeschlüsse „mit Maßgaben“ werden als Änderungen der vorherigen Fassung gelesen. Zitate geänderter Gesetze zählen; Zitate nicht geänderter Paragrafen werden als „im Entwurf nicht geändert“ gelistet; Zitate ohne Gesetzesangabe zählen nur, wenn die Stellungnahme genau ein Gesetz des Entwurfs nennt. Übersicht nach Gesetz gruppiert | entwickelt an der Verbraucherkreditrichtlinie; abgenommen am Altersvorsorgereformgesetz (DIP 329543) und am ungesehenen Standortfördergesetz (DIP 326693) |
| G2 (geht in C auf: Vorschläge werden Aussagen der Art Übereinstimmung) | Inhaltliche Übereinstimmung mit lokalem Modell (`gpt-oss:20b`, keine externe Verarbeitung): „Fordert die Stellungnahme diese Änderung?“ mit Zeilenbelegen, nur für geänderte Vorschriften und ältere Stellungnahmen, die sie zitieren oder Wortlaut mit ihr teilen. Ergebnis ist ein Vorschlag; Zitatprüfung automatisch, semantische Stützung erst durch Bestätigung | Anteil bestätigter Vorschläge und Prüfzeit je Vorschlag |
| G3 (geht in C auf: Ansicht der privaten Bibliothek) | Akteursübersicht über die Fälle eines Arbeitsbereichs: je Akteur (einreichender Registereintrag, über Register-ID zusammengeführt) und Gesetz die Übereinstimmungen, getrennt nach „Wortlaut geteilt“ und „inhaltlich, bestätigt“; Auftraggeber, Mitgliedschaften, Ausgaben als Selbstangabe mit Stand; keine Personen | Übersicht, die ihre Grundmenge nennt |

### Monitoring

| # | Schritt | Ergebnis |
| --- | --- | --- |
| 0 | Bereinigung (dieser Stand): Einfrieren, Workflows reduziert, Experimente als `archive/*`-Tags | ein Hauptzweig, klarer Status |
| 1 | Finanzlobby-Recherche einmalig mit vorhandenen Connectoren: Lobbyregister-Tabelle (Ausgaben, Beschäftigte, Auftraggeber, Mitgliedschaften, Regelungsvorhaben), Kleine Anfragen zu Kontakten, Zusammenführung | erste echte Recherche, zeigt Lücken |
| 2 | Beobachtungsauftrag als Datei (Quellen, Begriffe, Namen, Filter, Rhythmus) und inkrementeller Lauf je Quelle | `monitor run` findet Neues seit dem letzten Lauf |
| 3 | Treffer mit Fundstelle und Beleg, Duplikate, Digest (HTML/Markdown); Zeilenbelege bei Bedarf aus dem Archiv übernehmen | lesbarer Bericht je Auftrag |
| 4 | Lobbyregister-Compliance: Zitierobjekt, Hinweis zur Selbstangabe, Abgleich gelöschter Einträge ([Anforderungen](compliance/lobbyregister-source-use-and-reconciliation.md)) | Voraussetzung für jede Weitergabe |
| 5 | Regelmäßiger Lauf (launchd oder Server) | Monitoring läuft ohne Zutun |
| 6 | Weitere Quellen nach Bedarf (EU-Kommissionstreffen, FragDenStaat, TED, EU Funding & Tenders); je Quelle zuerst Schnittstelle und Nutzungsbedingungen prüfen | – |
| 7 | Optional: Relevanzurteil durch ein Modell mit Zeilenbeleg, gemessen an Rückmeldungen | nur wenn Stichwortfilter nicht reichen |

## Dauerhafte Architekturziele: Schutzstufen, Mandanten, lokale KI

Klarstellung vom 24.11.2026: Die Wissensplattform **erweitert** die bisherige Architektur, sie ersetzt
sie nicht. Mandantenfähigkeit, geschützte Arbeitsbereiche, vertrauliche Dokumentanalyse und vollständig
lokale KI bleiben Ziel. Bis zur Umsetzung gilt: Nichts, was jetzt gebaut wird, darf diese Ziele
verbauen. Eine vollständige Mandantenverwaltung wird jetzt nicht gebaut; der lokale Prototyp (B2–B7)
bleibt das nächste Ziel.

Verbindlich:

1. **ADR-060** (Arbeitsbereiche und Mandanten) bleibt langfristiges Architekturziel; ADR-035/036/039/
   040/055/062 gelten weiter.
2. **Schutzstufen je Arbeitsbereich.** Ein Arbeitsbereich muss perspektivisch eine Schutzstufe erhalten
   können. Mindestens eine Stufe **schließt externe KI-Verarbeitung grundsätzlich und technisch
   verbindlich aus**, unabhängig davon, was einzelne Quellen erlauben. Die Stufe kann nur verschärfen
   (ADR-062), wird von der Bedienerin beim Anlegen oder ausdrücklich später gesetzt und gilt für jeden
   Weg nach außen.
3. **Beschränkungen gelten für alles Abgeleitete:** Modellaufrufe, Suchindizes, Einbettungen,
   Textfassungen, Verlaufsreferenzen, Aussagen, Artikel, Exporte. Abgeleitetes bleibt im Bereich seines
   Originals und trägt dessen strengste Bedingungen mit; jedes Lesen prüft die heutigen Bedingungen.
4. **Die gemeinsame private Bibliothek umgeht keine Grenze.** Teilen geht nur innerhalb eines Mandanten
   und nie aus einem Bereich höherer Schutzstufe in einen niedrigerer, ohne ausdrückliche Entscheidung,
   die die Bedingungen der Quelle mitnimmt (ADR-036/062). Ein Bereich, der externe KI ausschließt, gibt
   diese Sperre an alles Geteilte weiter.
5. **Mehrere Benutzer, Rollen und Mandanten** müssen später in der Redaktion möglich sein, ohne die
   Wissensarchitektur neu zu bauen.
6. **Vollständig lokaler, auch netzisolierter Betrieb** bleibt möglich: keine Pflicht zu Cloud-Diensten,
   externen Modellen oder Netzzugriff für Prüfen, Schreiben und Exportieren; Ollama bleibt der Weg für
   KI-Funktionen.

Was das für die nächsten Schritte heißt:

| Schritt | Vorkehrung |
| --- | --- |
| B2 Wissensspeicher | Je Bereich eine eigene Datenbank und eigene Textfassungen im Verzeichnis des Bereichs, nie bereichsübergreifend; der Speicher ist an die Autorität der Bedienerin gebunden (später: an Benutzer und Rolle je Anfrage). Ein externer Modelllauf wird nur gespeichert, wenn die Autorität und jedes beteiligte Original externe Verarbeitung erlauben; sonst wird er als fehlgeschlagen vermerkt und kein Vorschlag übernommen. |
| B3 Artikel | Artikel liegen im Bereich ihrer Aussagen; Bearbeiterin als Kennung, nicht als Name im Text. |
| B4 Export | Vorprüfung nimmt die Bedingungen aller beteiligten Originale und, sobald vorhanden, die Schutzstufe des Bereichs. |
| B5/B6 Redaktion | Jede Anfrage baut ihren Kontext (Bereich, Autorität) neu auf; keine globale Sitzung über Bereiche hinweg; Bindung nur an 127.0.0.1. Benutzer und Rollen sind eine spätere Schicht vor diesem Kontext, keine Änderung der Speicher. Keine Funktion verlangt Netz. |
| B7 Abnahme | Prüfen, dass der Ablauf ohne Netz läuft (bis auf die schon gespeicherten Originale). |
| vor Schritt C (umgesetzt als C1.0c) | **Schutzstufe „keine externe KI“** je Arbeitsbereich (im Bereichsmanifest, von der Bedienerin gesetzt, nur verschärfend) und eine gemeinsame Prüfung für jeden externen Aufruf (Analyse, Bericht, Wissensvorschläge, KI-Überarbeitung), bevor die Redaktion KI-Funktionen erhält. |
| Schritt C | Teilen mit der Bibliothek nach Punkt 4; Mandanten und Rollen erst in Schritt E (ADR-060), vorbereitet durch die Vorkehrungen für D–F in Phase C. |

**Sicherheitsstrang (später, eigener Schritt).** Offene Punkte, die der lokale Prototyp bewusst nicht
löst und die dort verbindlich umgesetzt werden:

- **Löschen eines Originals bereinigt die abgeleiteten Speicher** (Sicherheitsbefund vom 25.11.2026,
  [Issue 163](https://github.com/many4one/open-intelligence/issues/163), behoben mit
  `acquisition/deletion.py`). `originals delete` bereinigt in jedem betroffenen Bereich Dokumentindex,
  Wissensspeicher (auch wiederholten Wortlaut in Aussagen, Artikeln und Notizen), Entitätsspeicher,
  Berichte und Analyseergebnisse. Jeder Fehler wird gemeldet, und ein Journal hält die Löschung offen,
  bis `originals purge-derived` sie abschließt. Offen bleiben:
  - Aussagen in eigenen Worten einer Person: Wörtlich wiederholte Zitate darin werden ersetzt, und die
    Aussagen bleiben verborgen, bis ihr Text freigegeben wird. Ihr sinngemäßer Inhalt bleibt aber
    gespeichert. Das Löschen auch dieser Aussagen ist der erste Punkt unten
    („Rechtlich erforderliche Löschung auch in abgeleiteten Aussagen“);
  - Exportordner, Fallpakete und Vergleichsseiten außerhalb des Speichers;
  - Sicherungen und Datenträgerreste (unten);
  - an externe KI-Anbieter übertragene Inhalte;
  - Fallmitglieder (gemeldet, nicht entfernt);
  - Tombstone-Metadaten (Prüfsummen, Positionen), die die Verwendung eines bekannten Dokuments bestätigen
    können.

- **Rechtlich erforderliche Löschung auch in abgeleiteten Aussagen.** Heute wird der Text einer Aussage,
  die auf einem zurückgezogenen oder gesperrten Beleg beruht, nur ausgeblendet, bis eine Person ihn
  freigibt (`claim release`); gelöscht wird er nur, wenn die Aussage selbst gelöscht wird. Nötig ist ein
  Weg, der bei einer rechtlich erforderlichen Löschung auch den geschützten Inhalt abgeleiteter
  Aussagen, Artikelpassagen und Exporte entfernt.
- **Netzzugriffe der Connectoren ohne Autorisierung** (Befund aus der Planung des Rechercheplaners,
  26.11.2026): Abrufe über `acquisition/http.py` gehen heute durch keine Entscheidung über den Quellzugriff, obwohl schon eine Anfrage
  Rechercheinteressen verrät (ADR-063). Vorschlag: jeder Netzzugriff als Weg „Quellzugriff“, erzwungen im
  `Fetcher`, und die Schutzstufe `rein_lokal` (ADR-075, angenommen, nicht umgesetzt; Schritt R1).
- **Verbindliche Netzisolation** (offene Architekturanforderung, Eigentümer, Abschlussprüfung K1, 29.11.2026):
  K1 prüft, lenkt und protokolliert, erzwingt aber keine Isolation, weder für eine als lokal eingetragene
  Modelllaufzeit noch für Chrome beim PDF-Druck eines Berichts noch für Dokumentbibliotheken (ADR-079,
  Abschnitte 5, 10 und 12; Nicht-Entscheidungen). Eine erzwungene Isolation (etwa eine Stufe `netzisoliert`
  mit Mitteln des Betriebssystems) braucht eine eigene Architekturentscheidung. Bis dahin sagt kein Dokument
  und kein Vermerk etwas anderes. **Sie muss vor dem produktiven Einsatz mit vertraulichen Dokumenten
  verbindlich umgesetzt und abgenommen sein.** Ebenfalls dokumentierte Grenze: Wird der Prozess, der einen
  Bericht druckt, mit `SIGKILL` beendet, läuft Chrome weiter, und der Port, an den seine Seitenanfragen
  gerichtet sind, wird nicht mehr gehalten.
- **Berechtigungsprüfung vor jedem externen Modellaufruf**, nicht erst beim Speichern des Ergebnisses:
  eine gemeinsame Stelle, über die jeder Aufruf nach außen geht und die Autorität, Quellbedingungen jedes
  beteiligten Originals und die Schutzstufe des Bereichs prüft, bevor Inhalt das Gerät verlässt
  (ADR-039). Seit K1 entscheidet `decide_model_request` (ADR-079) vor jeder Modellanfrage; heute schickt
  kein Kommando Inhalt an ein Modell.
- **Laufnachweise in Sicherung, Wiederherstellung und Konsistenzprüfung** (Restrisiko aus K1; vom Eigentümer
  am 30.11.2026 für den gegenwärtigen Entwicklungsbetrieb akzeptiert, **verbindlich in Schritt D zu behandeln**).
  Dazu gehört auch der Mehrfachfehler beim Bestätigen eines Laufnachweises: Ein abgelehnter Lauf kann eine Datei
  hinterlassen, die sich weiter als Nachweis liest (Anhang D des Audits, Nachtrag »Mehrfachfehler«).
  Im Einzelnen: Ob ein Laufnachweis gilt und ob er verwendet ist, hängt an Dateien neben ihm (`.unfertig`,
  `.verwendet`) und daran, dass er genau einen Namen hat. Alle Schritte sind nur so dauerhaft, wie `fsync` es
  auf dem Gerät ist, und nach einem gescheiterten `fsync` ist kein weiterer Schritt verlässlich dauerhaft;
  Sicherungsprogramme mit harten Verweisen oder eine Wiederherstellung älterer Stände ändern, welche Nachweise
  gelten. Im Sicherungs- und Wiederherstellungskonzept (Schritt D) zu berücksichtigen (Anhang D des
  Audits, Nachtrag »Restkorrektur nach der unabhängigen Codeprüfung«).
- **Vollständige physische Löschung**: Sicherungen, Time Machine, Journale, Dateisystem- und SSD-Reste;
  heute nur logische Löschung plus SQLite `secure_delete` in der Datenbankdatei (#147).
- **Gelöschte Inhalte nach einer Wiederherstellung** (K2, #192 4.8; verbindlich Schritt D): Wer eine Sicherung
  von vor einer Löschung zurückspielt, stellt das gelöschte Original und alles Abgeleitete wieder her; Löschungen
  werden nicht nachgeholt. Heute sagt die Anleitung das (`docs/deployment.md`); die technische Lösung (eine
  Löschliste, die beim Wiederherstellen nachgeholt wird, oder ein gleichwertiges Verfahren) gehört zu Schritt D.
- **Offener Befund F5 (K2):** Das Lesen von Aussagen (`_sweep`) schreibt mit der Bedienperson als Handelnde einen
  Vermerk, dass Belege entzogen sind. Es schreibt keinen Inhalt eines Originals und berührt keine Löschgarantie;
  die Trennung von Lesen und Schreiben gehört zu Schritt D.
- **Mandantenisolation** nach ADR-060.
- **Vertrauliche Inhalte in allen Freitextfeldern und Metadaten**: Freigabezwecke, Kommentare (auch zu
  anderen Passagen), Prüf- und Statusnotizen, Sperrgründe, Dateinamen und Titel. Heute werden sie nur
  ausgeblendet, wenn sie an eine gesperrte Passage oder Aussage gebunden sind; ein Freitext, der
  vertrauliche Inhalte an anderer Stelle wiederholt, wird nicht erkannt (B3, B4).

## Langfristiges Betriebsziel: lokal entwickelbar, später serverbasiert und mandantenfähig

Festgelegt am 25.11.2026. Open Intelligence bleibt lokal entwickelbar und vollständig lokal
betreibbar. Später soll es auch als serverbasierte, über Internet oder VPN erreichbare,
mandantenfähige Recherche-, Wissens- und Publikationsplattform laufen können. Die folgenden
Anforderungen sind für die weitere Architektur verbindlich. Sie ergänzen die dauerhaften
Architekturziele oben und schwächen keine davon ab.

**Für Schritt D festgehalten am 27.11.2026** (aus den Prüfungen von C1.4 und C2.1; jetzt wird dafür keine
Infrastruktur gebaut): (1) eine gemeinsame, konsistente Sicherheitsprüfung über mehrere Speicher, damit
Prüfung und Ausgabe einer bereichsübergreifenden Antwort auf einem Stand beruhen können (die heutige zeitliche
Grenze steht in ADR-076); (2) die Skalierung der bereichsübergreifenden Leseoperationen (Teilungen,
Rechercheansicht) bei vielen Arbeitsbereichen. Einzelheiten: [c2-plan.md](c2-plan.md).

**Datenportabilität**

- Alle gesammelten Ressourcen sind migrierbar, ohne Recherche oder KI-Analyse zu wiederholen.
- Dokumente, Aussagen, Belege, Themen, Beziehungen, Artikel und Versionen haben stabile Identitäten
  (Originale über SHA-256, sonst Kennungen, die eine Migration überstehen).
- Ein versioniertes Sicherungs- und Migrationsformat umfasst ganze Arbeitsbereiche mit:
  - Originaldateien und Metadaten;
  - Provenienz;
  - Schutzregeln, Quellbedingungen und Weitergaberegeln;
  - Prüfentscheidungen;
  - beweisrelevante Textfassungen (mit Seitenzuordnung, Prüfsummen und Extraktionsangaben) und
    Befund-Momentaufnahmen, unverändert übernommen (ADR-068).
- Die Migration geht vom lokalen Rechner auf einen Server und auch zurück.
- Nur Suchindizes, Such-Chunks und Einbettungen sind neu erzeugbare abgeleitete Daten. Sie werden aus
  Originalen, Bestandsdaten und Konfiguration reproduzierbar neu erzeugt und müssen nicht migriert werden.

**Serverfähigkeit**

- Backend (Wissensspeicher, Artikel, Export) und Oberfläche (Redaktion) werden weiterverwendet.
- Speicherzugriffe sind gekapselt. Später können PostgreSQL statt SQLite und ein serverbasierter
  Dokumentenspeicher statt lokaler Dateien dahinter treten.
- Fachliche Funktionen hängen nicht unnötig an lokalen Dateipfaden. Pfade bleiben Sache der
  Speicherschicht und der Export-Ziele.
- Perspektivisch sind Hintergrundaufträge (Sammeln, Neuberechnen, Indexieren) und getrennte
  KI-Rechenknoten möglich.

**Mandantenfähigkeit**

- ADR-060 und alle bisherigen Schutzregeln bleiben verbindlich.
- Benutzer, Gruppen und Rollen gibt es je Mandant.
- Mandanten sind in allen Speichern getrennt:
  - Datenbanken und Originale;
  - Suchindizes und Einbettungen;
  - Aufträge und Protokolle;
  - Sicherungen.
- Gemeinsame öffentliche Wissensressourcen sind möglich. Private Bibliotheken bleiben dabei strikt
  getrennt.
- Schutzstufen sind technisch verbindlich, bis hin zur vollständig netzisolierten Verarbeitung.

**Veröffentlichung**

- Die private Redaktion, die gemeinsame öffentliche Wissensbibliothek und das Publikationsportal
  bleiben getrennte Bereiche.
- Veröffentlicht werden ausschließlich ausdrücklich freigegebene Inhalte (Export und Veröffentlichung
  bleiben getrennte Schritte, ADR-068).
- Statische Veröffentlichung, etwa über Cloudflare, ist möglich.

**Reihenfolge.** Nach B7 bleibt Phase C mit der allgemeinen Wissensbibliothek der nächste Schritt.
Danach folgen eigene Abschnitte, deren Zuschnitt jeweils vor Beginn festgelegt wird:

- **D Serverfähigkeit und Migration:** Sicherungs- und Migrationsformat, Rückmigration,
  austauschbare Speicher, Hintergrundaufträge.
- **E Mandantenfähigkeit und Sicherheit:** Benutzer, Gruppen und Rollen, Mandantentrennung, der
  Sicherheitsstrang oben, technisch verbindliche Schutzstufen.
- **F Netzbetrieb und Veröffentlichung:** Betrieb über Internet oder VPN, öffentliche
  Wissensbibliothek, Publikationsportal, statische Veröffentlichung.

Phase C berücksichtigt diese Anforderungen schon (siehe dort). Bis D–F gibt es keine
PostgreSQL-Migration, keinen öffentlichen Server und keine vollständige Mandantenverwaltung.

## Spätere Anforderungen

- **Mehrere Fundwege je Fallmitglied.** Wird dasselbe Original (oder Textfeld) in derselben Rolle
  auf einem weiteren Weg gefunden, etwa eine Stellungnahme im Lobbyregister und später auf der
  Anhörungsseite, muss das Fallmitglied jeden Fundweg dauerhaft behalten. Heute speichert ein
  Mitglied genau einen Fundweg; ein weiterer Weg wird nur im Bericht des Sammellaufs genannt
  (`cases.intake.FoundOtherWay`, seit #142) und geht danach verloren. Umsetzung mit einer
  Migration der Falldatenbank, sobald Abdeckung, Monitoring oder die Akteursübersicht (G3)
  wissen müssen, auf welchen Wegen ein Dokument gefunden wurde.

- **Fallspeicher bleibt eine dünne Schicht.** `CaseStore` gibt Zeilen der Falldatenbank zurück;
  das ist gewollt (Architekturdurchsicht vom 24.11.2026, Kandidat 5). Tief sind nur der
  Vergleichsauftrag eines Falls und das Lesen eines Mitglieds (`content`, `text`, immer über den
  Original-Speicher, ohne Zwischenspeicher). Typisierte Rückgaben für Fälle, Prüfvermerke, Suchen,
  Freigaben und Zuordnungen erst, wenn ein Aufrufer sie braucht.
- **Seitenbausteine zurückgestellt.** `comparison/history_pages.py` und `cases/` (Paket, Abdeckung,
  Bericht) nutzen private Helfer aus `comparison/pages.py` (`_e`, `_page`, `_link`, `_text_name`) und
  `history_pages`. Ein öffentlicher Seitenbaukasten (Escaping, Seitenrahmen im KERN-Design, Links,
  Seitennamen) brächte Ordnung, kaum Tiefe (Architekturdurchsicht vom 24.11.2026, Kandidat 6, nicht
  umgesetzt). Aufgreifen, wenn neue Seiten entstehen, etwa der Digest des Monitorings (Schritt 3),
  oder wenn ein Fehler im Escaping oder in Links mehrere Seiten zugleich trifft. Neue Seiten der
  Redaktion und des Exports entstehen mit Jinja2-Vorlagen (ADR-068); `case compare` bleibt, wie es ist.

## Erfolg

Kein Goldstandard, sondern Nutzen für die prüfende Person:

- Anteil der Treffer, die sie als relevant bewertet; übersehene Dokumente, die sie kennt.
- Minuten Prüfzeit je relevantem Treffer.
- Jede Zahl und jede Verbindung mit Quelle, Abrufdatum und exakter Stelle; Selbstangaben
  (Register) und Behauptungen in Dokumenten bleiben als solche gekennzeichnet.
- Für G2: Die von der prüfenden Person bestätigten Befunde des StromVKG dienen nur als
  Plausibilitätsprüfung, ob das Modell bekannte Fälle übersieht, nicht als Fortschrittsmaß.

## Grenzen, die bleiben

- Ein Register meldet Selbstangaben; ein Dokument berichtet; beides ist keine Feststellung.
- Treffen mit der Bundesregierung sind in Deutschland nicht systematisch veröffentlicht;
  Zählungen aus Kleinen Anfragen sind Untergrenzen.
- Personenbezogene Daten: Zweck festhalten, auf Organisationen konzentrieren. Ein Abgleich von Personen aus dem Register
  mit dem Entitätsspeicher ist nicht Teil von G1–G3.
- Eine Übereinstimmung zeigt, dass eine Forderung vor einer passenden Änderung stand, nicht
  wer die Änderung veranlasst hat. Gespräche, Ressortabstimmung und Änderungsanträge sind nicht
  gesammelt.
- Mehrkundenbetrieb (Konten, Mandantentrennung nach ADR-060) ist langfristiges Ziel und wird in den
  Schritten D–F gebaut (siehe „Langfristiges Betriebsziel“), nicht vorher. Ein kommerzielles Angebot
  setzt zusätzlich eine Rechteklärung je Quelle voraus (Nutzungsbedingungen, Weitergabe, Lobbyregister-
  Compliance); sie ist eigene Voraussetzung für Schritt F und wird nicht durch die Technik ersetzt.

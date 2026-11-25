# Vorschlag: Open Intelligence als Wissensplattform (Schritt A)

> **Stand der Umsetzung (25.11.2026):** B1–B7 sind umgesetzt und am Fall Altersvorsorgereform abgenommen
> (#155); Phase C läuft ([c1-plan.md](c1-plan.md)). Dieses Dokument bleibt das Zielbild. Die Abschnitte
> „Nichts davon ist umgesetzt“ und „2. Vorhandene und fehlende Funktionen“ beschreiben den Stand vom
> 24.11.2026 vor B1; den aktuellen Stand nennt [plan.md](plan.md).

Stand: 24.11.2026, Ausgangsbasis `main` mit Merge-Commit `d1ff943` (#144). Grundsätzlich
freigegeben am 24.11.2026; diese Fassung arbeitet die Entscheidungen aus der Durchsicht von #145 ein
(Abschnitt „Entscheidungen“). Nichts davon ist umgesetzt. Mit PR B1 werden `docs/plan.md`,
`CONTEXT.md` und ein neues ADR angepasst. Begriffe wie Fall, Fallmitglied, Prüfvermerk, Fassung,
Übereinstimmung: [CONTEXT.md](../CONTEXT.md).

## Entscheidungen (24.11.2026)

1. **Drei Ebenen:** private Recherchefälle mit ihren Originalen; eine **gemeinsame private
   Wissensbibliothek**; die **öffentlich freigegebene** Bibliothek mit Artikeln. Teilen in die private
   Bibliothek und Veröffentlichen sind zwei getrennte Entscheidungen; das eine setzt das andere nicht
   voraus.
2. **Bestehende Arbeitsbereiche bleiben unverändert**, keine Migration der neun Fälle. Zusammengehörige
   neue Fälle können in einem gemeinsamen Arbeitsbereich angelegt werden. Der Prototyp bleibt beim Fall
   Altersvorsorgereform.
3. **Oberfläche mit Starlette und Jinja2** und dem vorhandenen KERN-Designsystem, kein selbst
   geschriebenes Webframework, keine getrennte Frontend-Anwendung.
4. **Belege und Freigaben müssen stabil sein** (Abschnitt 3.6, verbindlich).
5. **Die Redaktion ist ein Schreibarbeitsplatz**, nicht nur eine Prüfmaske: Import und Export von
   Markdown, KI-Überarbeitung als Vorschlag, Versionsvergleich, Kennzeichnung von Passagen, Prüfung auch
   unbelegter Tatsachenbehauptungen (Abschnitt 4).
6. **Vorschau, freigegebener Export und öffentliche Veröffentlichung** sind getrennte Zustände; ein
   lokaler Export gilt nie als veröffentlicht. Der Prototyp bleibt lokal, kein öffentlicher Upload.
   Rechtliche Prüfung und Lobbyregister-Compliance bleiben Voraussetzung für den Upload.
7. **Name:** die Arbeitsoberfläche heißt „Redaktion“, Befehl `open-intelligence redaktion`; die
   Plattform heißt weiter Open Intelligence.

## Dauerhafte Architekturziele

Die Wissensplattform erweitert die bisherige Architektur (Mandantenfähigkeit nach ADR-060, geschützte
Arbeitsbereiche, vertrauliche Dokumentanalyse, vollständig lokale KI) und ersetzt sie nicht. Schutzstufen
je Arbeitsbereich, darunter ein technisch verbindlicher Ausschluss externer KI, gelten für alles
Abgeleitete; die private Bibliothek umgeht keine Grenze; die Redaktion muss später mehrere Benutzer,
Rollen und Mandanten tragen können; lokaler, auch netzisolierter Betrieb bleibt möglich. Verbindliche
Fassung und Vorkehrungen je Schritt: [plan.md](plan.md#dauerhafte-architekturziele-schutzstufen-mandanten-lokale-ki).

## Kurzfassung

- Die vorhandene Architektur trägt. Schon vorhanden sind Originale mit SHA-256, Herkunft, Abrufdatum,
  Quellbedingungen und Weitergaberegel, Fälle mit Prüfvermerken, Gesetzesverläufe, Volltextsuche,
  Entitätsspeicher und die geprüften Belegmarken in Berichten (`[[S16 > "Zitat"]]`). Es fehlt eine
  **dauerhafte Ebene zwischen Fall und Text**: Aussagen mit Belegen und eigenen Prüfvermerken,
  Wissenseinträge, die Fälle verbinden, und Artikel mit Versionen, Passagenprüfung und Freigabestatus.
- Neu ist **eine** Datenbank je Bereich, `wissen.sqlite3`, neben der vorhandenen `cases.sqlite3`,
  dazu ein Speicher für **Textfassungen** (abgeleiteter Text von PDFs, an den Belege gebunden sind).
  Prüfungen und Statuswechsel werden angehängt, nicht überschrieben; rechtlich nötige Sperrungen und
  Löschungen bleiben möglich. Bestehende Tabellen und Fälle bleiben unverändert.
- Die gemeinsame private Bibliothek ist ein **eigener privater Arbeitsbereich**. Fälle geben einzelne
  Aussagen ausdrücklich und widerrufbar an sie frei (ADR-062); Bereichsgrenzen bleiben bestehen.
- Die Redaktion ist eine **lokale Starlette-Anwendung** mit Jinja2-Vorlagen im KERN-Design, nur auf
  `127.0.0.1`, gestartet mit `open-intelligence redaktion`.
- Ausgaben sind **statisches HTML**: lokale Vorschau, freigegebener Export in einen Ordner,
  später die öffentliche Veröffentlichung (etwa Cloudflare) als eigener, protokollierter Schritt.
- Umsetzung in sieben kleinen PRs (B1–B7) bis zum durchgängigen Prototyp; G2, G3 und Monitoring werden
  eingeordnet, nicht ersetzt.

## 1. Übersicht der zukünftigen Plattform

### Drei Ebenen

| Ebene | Was dort liegt | Ort | Wer liest |
| --- | --- | --- | --- |
| **1. Private Recherche** | Fälle, Fallmitglieder, Originale aus privaten Abrufen, Aussagen im Entstehen, Notizen, Artikelentwürfe | je Arbeitsbereich `store/workspaces/<id>/` (wie heute); öffentliche Originale in der Speicherwurzel | nur dieser Bereich |
| **2. Gemeinsame private Bibliothek** | Wissenseinträge (BVI, EStG § 10a, Thema Altersvorsorge) und die Aussagen, die Fälle ausdrücklich dafür freigegeben haben; fallübergreifende Artikel und Dossiers | ein eigener privater Arbeitsbereich, Bezeichnung z. B. `bibliothek` | die Bibliothek selbst; Fälle nur, wenn die Bibliothek ihnen etwas zurück freigibt |
| **3. Öffentlich** | ausdrücklich für die Öffentlichkeit freigegebene Aussagen (ADR-064) und Artikel; deren Exporte und Veröffentlichungen | öffentlicher Bereich (Speicherwurzel) für die Bibliothek; Ausgabeordner außerhalb des Speichers für Exporte | alle Bereiche lesen die öffentliche Bibliothek; die Öffentlichkeit nur veröffentlichte Seiten |

Ebene 2 ist der Arbeitsort für fallübergreifendes Wissen. Was dort liegt, ist nicht öffentlich und wird
es nur durch eine eigene Entscheidung (Ebene 3).

### Fünf Aufgaben

| Aufgabe | Wo heute | Was dazukommt |
| --- | --- | --- |
| 1. Quellen sammeln, Änderungen erkennen | `acquisition/`, Original-Speicher, `case collect`, `hearing`, `consultation` | Monitoring Schritte 2–5 aus `plan.md` (unverändert), später Hinweis „betrifft Bibliothek oder veröffentlichten Artikel“ |
| 2. Dokumente, Fassungen, Organisationen, Fälle verknüpfen | Fälle, Verläufe und Bezüge (`comparison/`), Entitätsspeicher (`graph/`), Volltextsuche (`documents/`) | Wissenseinträge und Beziehungen als dünne Schicht über diese Kennungen |
| 3. Dauerhaftes, prüfbares Wissen | verstreut: Prüfvermerke für Mitglieder, Zuordnungen, Belegmarken in Markdown | Aussagen mit Belegständen und Prüfvermerken; Freigabe in die private Bibliothek |
| 4. Analysen und Texte prüfen und schreiben | Analysen in der Sitzung, Berichte als Dateien | Artikel mit Versionen, Passagen, Kommentaren, KI-Vorschlägen, Prüfung je Passage |
| 5. Freigegebenes veröffentlichen | `case package` (Paket an eine genannte Empfängerin, `noindex`, Freigabevermerk) | Vorschau → freigegebener Export → öffentliche Veröffentlichung, mit Prüfung vor jedem Schritt |

### Durchgängiger Ablauf des Prototyps

```text
Original ──► Fall (Fallmitglied, bestätigt)
                │
                ▼
           Aussage ◄── Belegstand (Belege: SHA-256, Textfassung, Fundstelle, Zitat, Zitatprüfung)
                │
                ▼
         Prüfvermerk zur Aussage UND zu genau diesem Belegstand (wer, wann, warum)
                │
                ▼
   Artikelversion (Markdown, Marken [[A7]], [[S16 > "…"]], Passagen gekennzeichnet und geprüft)
                │
                ▼
   fachliche Prüfung ──► Freigabe ──► Vorprüfung (Quellenregeln, Freigaben, Belege) ──► lokaler Export
```

Das System sammelt, verknüpft, prüft Zitate deterministisch und macht Vorschläge. Ein Mensch entscheidet
über Stützung, Text, Teilen und Veröffentlichen. Jede Entscheidung ist ein eigener, zugeschriebener
Eintrag (ADR-021); keine Freigabe macht eine Aussage „wahr“ (ADR-001, ADR-064).

### Was mit G2, G3 und Monitoring geschieht

- **G1/G1b** (Verläufe, geänderte Vorschriften) bleiben die Grundlage. Ein Zustand („EStG § 10a geändert
  im Gesetzesbeschluss“) oder ein Bezug („S16 zitiert § 87“) ist ein **Textbefund**: berechnet und
  reproduzierbar. Eine Aussage verweist mit einer stabilen Verlaufsreferenz darauf (Abschnitt 3.6).
- **G2** (Übereinstimmung) wird die erste Quelle von **KI-Vorschlägen**: Jeder Vorschlag ist eine Aussage
  der Art *Übereinstimmung* mit Status offen, Zeilenbeleg, Verlaufsreferenz und Modelllauf. Bestätigt
  wird sie nur in der Redaktion. Das Erfolgsmaß von G2 (Anteil bestätigter Vorschläge, Prüfzeit) steht
  dann in den Prüfvermerken. Solange kein Modell gut genug ist (Test vom 20.11.2026: bestes lokales
  Modell 11 von 19), werden Aussagen von Hand oder aus einer Analyse in der Sitzung angelegt und so
  gekennzeichnet.
- **G3** (Akteursübersicht) wird eine **Ansicht der privaten Bibliothek**: je Wissenseintrag der Art
  Organisation die geteilten Aussagen aus allen Fällen, getrennt nach „Wortlaut geteilt“ (Textbefund)
  und „inhaltlich, bestätigt“ (Aussage mit gültigem Prüfvermerk), mit Grundmenge. Schritt C.
- **Monitoring** bleibt der Strang für das Finden neuer Dokumente. Neu ist der Anschluss: Ein Treffer,
  dessen Original oder Akteur in einer Bibliotheksaussage oder einem exportierten Artikel steckt, wird
  markiert (Schritt C). Monitoring-Schritt 4 (Lobbyregister-Compliance) ist **Voraussetzung für jede
  öffentliche Veröffentlichung** von Registerinhalten.

## 2. Vorhandene und fehlende Funktionen

### Bereits nutzbar

| Anforderung | Vorhanden in | Bewertung |
| --- | --- | --- |
| Originalquelle mit SHA-256, Herkunft, Abrufdatum, Nutzungsbedingungen | `data/original_store.py` (`OriginalRecord`, `StoredRetrieval`, `SourceRestrictions`, `Disclosure`), `acquisition/sources.py` | erfüllt; nie überschrieben, `verify` prüft Prüfsummen |
| Öffentlich und privat getrennt | `data/scope.py`: Speicherwurzel öffentlich, `workspaces/<id>/` privat; ein Bereich liest öffentlich, nie einen anderen Bereich | erfüllt für eine lokale Bedienerin; ausdrücklich keine Authentifizierung |
| Fall als Recherchefrage | `cases/store.py`: `cases`, `members`, `reviews` (Prüfvermerk), `searches`, `releases`, `assignments` | erfüllt; ein Bereich kann schon heute mehrere Fälle halten |
| Gesetzesfassungen vergleichen | `comparison/` (Verläufe, Zustände, Wortvergleich, Maßgaben; Verfahrensversion `history.VERSION = "history-v1"`), `case compare` | erfüllt; statische Seiten, die die Redaktion einbindet |
| Fehlende Quellen und offene Zuordnungen | `case coverage`, `case projects`, `case matches` | erfüllt als Kommandozeile und Seite |
| Deterministische Zitatprüfung | `ai/evidence.py` (`Verifier.check`, `check_location`) und die Marken in `cases/report.py` | erfüllt; Kern der Belegprüfung |
| Belege in Texten | `cases/report.py`: Markdown mit Pflichtangaben und streng geprüften Marken | erfüllt für Dokument- und Zitatbelege; Grundlage für Artikel |
| Weitergabe nach Quellbedingungen | `cases/package.py`: amtliche Dokumente vollständig, Lobbyregister nur als Auszug, Freigabevermerk | erfüllt für Pakete; Muster für den Export |
| Organisationen | `graph/store.py`: Entitäten mit harter Kennung, `assertions` mit Fundstelle und Zitatstatus | Kennung für Wissenseinträge, Quelle für Registerangaben |
| Volltextsuche | `documents/index.py` (FTS5 je Bereich; Abschnitte mit Werkzeug und Werkzeugversion) | reicht zunächst |
| Modelladapter, lokal und extern | `ai/model.py` (Ollama und vertrauenswürdige Endpunkte, `describe()`), ADR-039/066/067 | erfüllt |
| KERN-Design | `comparison/kern/`, `comparison/pages.py`, Entwurf `prototypes/trefferansicht/` | Stylesheet und Schrift werden wiederverwendet |
| Rücknahme abgeleiteter Daten | `reports/store.py` `prune`, `graph` `revoke_source` (ADR-040) | Muster für Belege und Exporte |

### Fehlt

| Anforderung | Lücke |
| --- | --- |
| Aussage als eigenes Objekt | Aussagen stehen nur als Fließtext in Berichten (`fall-altersvorsorge/berichte/`), ohne Kennung, Status und eigenen Prüfvermerk; Kurz- und Langfassung wiederholen sie. |
| Prüfvermerk zur Aussage | Prüfvermerke gibt es nur für Fallmitglieder und Zuordnungen; im Bericht steht für das ganze Dokument „Geprüft durch: noch nicht geprüft“. |
| Fallübergreifendes Wissen | Ein Akteur ist im Fall nur eine Beschriftung; jeder der neun Fälle liegt in einem eigenen Bereich, ohne gemeinsame Sicht. |
| Beziehungen und Widersprüche zwischen Aussagen | fehlen. |
| Stabile Belege | Für PDFs ist die Textfassung, gegen die eine Marke geprüft wurde, nicht dauerhaft gespeichert; Verlaufsseiten tragen eine Verfahrensversion, aber keine stabile Referenz auf eine einzelne Aussage des Verlaufs. |
| Artikel als Schreibarbeitsplatz | Versionen entstehen durch Dateikopien; kein Status, keine Kommentare, kein Vergleich, keine Vorschläge, keine Prüfung einzelner Passagen. |
| Ausgabezustände | Paket an eine Empfängerin gibt es; Vorschau, Export und öffentliche Veröffentlichung sind nicht unterschieden, Rückzug fehlt. |
| Modelllauf je Vorschlag | fehlt außerhalb der eingefrorenen Analysen. |
| Oberfläche ohne Terminal | fehlt; die Streamlit-Prüfoberfläche ist eingefroren und für Gold-Fragen gebaut. |

### Wesentliche Lücken im Datenmodell und im Ablauf

1. **Zwischen Fall und Text fehlt die Wissensebene.** Der Fall weiß, welche Dokumente zählen, der Text
   sagt, was daraus folgt; dazwischen gibt es nichts einzeln Prüfbares.
2. **Prüfstufen sind nicht getrennt sichtbar.** Die Marken prüfen das Zitat; semantische Stützung und
   unabhängige Bestätigung haben keinen Ort.
3. **Fallübergreifendes Wissen** braucht einen Ort, der Bereichsgrenzen nicht aufhebt und keine
   Veröffentlichung voraussetzt.
4. **Belege sind nicht stabil genug**: Textfassungen und Verlaufsreferenzen müssen dauerhaft
   reproduzierbar sein, eine Bestätigung muss an einen bestimmten Belegstand gebunden sein.
5. **Freier Text wird nicht geprüft.** Eine Tatsachenbehauptung ohne Marke fällt heute durch jede
   Prüfung.
6. **Ausgabe ist eine eigene Entscheidung** (ADR-045/046): Freigabe, Export, Veröffentlichung und
   Rückzug sind getrennte, zugeschriebene Ereignisse.

### Was unverändert bleibt

Sammeln, Original-Speicher und Arbeitsbereiche, `cases.sqlite3` mit allen Tabellen und Befehlen,
Vergleich und Verlauf (`case compare`), Auswertungspakete (`case package`) mit ihren Berichtsmarken,
Suche, Entitätsspeicher. Eingefrorene Bausteine bleiben eingefroren. Vorhandene Fallausgaben
(`ansicht*`, `paket-*`, `berichte/`) und die neun Arbeitsbereiche verändert kein neuer Befehl.

## 3. Wissensmodell

### 3.1 Grundsatz

So wenig Neues wie möglich. Originale, Fälle, Fallmitglieder, Vorschriften (Verlaufsschlüssel) und
Organisationen (Entitäten mit Register-ID) bekommen keine Kopie. Neu sind die Objekte in 3.2. Sie
liegen in `wissen.sqlite3` im Verzeichnis des Bereichs, wie `cases.sqlite3` (eigener Speicher,
`PRAGMA user_version`, Migrationen in einer Transaktion wie in `cases/store.py`). Jeder Bereich, auch
die private Bibliothek, hat dieselbe Datei; ihr Inhalt unterscheidet sich nur durch das, was dort
angelegt oder hinein freigegeben wurde.

### 3.2 Objekte

| Objekt | Bedeutung | Wesentliche Felder |
| --- | --- | --- |
| **Original** | unverändertes Dokument | vorhanden (Original-Speicher) |
| **Textfassung** | dauerhaft gespeicherter, aus einem Original abgeleiteter Text (vor allem PDF) | SHA-256 des Textes, SHA-256 des Originals, Werkzeug, Version, Konfiguration, Zeitpunkt, Seitenkarte; Text als Objektdatei im Bereich |
| **Fall** | eine Recherchefrage | vorhanden (`cases.sqlite3`) |
| **Wissenseintrag** | dauerhafter Gegenstand: Organisation, geänderte Vorschrift, Regelungsvorhaben, Thema | Art, Titel, Kennung aus vorhandener Quelle (`lobbyregister:R…`, `vorschrift:EStG § 10a`, `dip-vorgang:329543`, `thema:altersvorsorge`) |
| **Aussage** | eine prüfbare Behauptung | Text, Art (3.3), Herkunft (Person oder Modelllauf), Fall, `ersetzt` (Vorgängerin), Zeitpunkt, Bearbeiterin |
| **Beleg** | Fundstelle zu einer Aussage | Original (SHA-256, Abruf-ID, ggf. Zeiger), Textfassung, Text- und Bytebereich, Seite, Zitat, Richtung (stützt, widerspricht, ordnet ein), Zitatprüfung; Status aktiv, ersetzt, gesperrt |
| **Verlaufsreferenz** | Verweis auf einen berechneten Textbefund | stabile Kennung, Eingabeprüfsummen, Verfahrensversion, Momentaufnahme (3.6) |
| **Belegstand** | der eindeutig bestimmte Satz der aktiven Belege einer Aussage zu einem Zeitpunkt | Nummer je Aussage, Prüfsumme über Belege, Verlaufsreferenzen und deren Prüfergebnisse |
| **Prüfvermerk (Aussage)** | Entscheidung einer Person | Aussage, **Belegstand**, Prüfstufe (Stützung, Bestätigung), Entscheidung, Begründung, Zeitpunkt, Bearbeiterin, `ersetzt` |
| **Beziehung** | nachvollziehbare Verbindung | von/zu (Aussage, Wissenseintrag, Fall, Mitglied, Original, Vorschrift, Passage), Art, optional die tragende Aussage |
| **Teilung** | Freigabe einer Aussage in einen anderen privaten Bereich (3.5) | Aussage, Belegstand, Zielbereich, Zweck, wer, wann, Widerruf |
| **Artikel** | Text beliebiger Länge: Notiz, Artikel, Dossier, Buchkapitel | Kurzname, Titel, Art; optional Teil einer **Sammlung** (Dossier, Buch) mit Reihenfolge |
| **Artikelversion** | ein unveränderlicher Stand | Markdown, SHA-256, Vorgängerversion, Herkunft (geschrieben, importiert aus ChatGPT/Claude, aus Vorschlag übernommen), Hilfsmittel, Zeitpunkt |
| **Passage** | ein Absatz (oder Listenpunkt, Tabellenzeile) einer Version | Position, Prüfsumme des Textes, Kennzeichnung (4.2) |
| **Passagenprüfung** | fachliche Prüfung einer Passage | Passagenprüfsumme, Ergebnis, Begründung, wer, wann |
| **Textvorschlag** | KI- oder eigener Vorschlag für einen Abschnitt | Version, Abschnitt, vorgeschlagener Text, Modelllauf, Status offen/übernommen/verworfen |
| **Kommentar** | Anmerkung zu einer Stelle | Version, Passage oder Textbereich, Text, wer, wann, erledigt |
| **Artikelstatus** | Entwurf → fachliche Prüfung → freigegeben | je Version: Status, wer, wann, Begründung |
| **Modelllauf** | Herkunft eines KI-Vorschlags | Anbieter, Modell, Version, Konfiguration, extern ja/nein, Prüfsummen der Eingaben und der Anweisung, ok/fehlgeschlagen |
| **Export** | lokal erzeugte Ausgabe einer freigegebenen Version | Version, Ordner, Manifest-SHA-256, Vorprüfungsergebnis, wer, wann |
| **Veröffentlichung** | tatsächlich öffentlich bereitgestellter Export | Export, Ziel (Adresse), rechtliche Prüfung und Compliance-Nachweis, wer, wann; Aktualisierung und Rückzug als eigene Einträge |
| **Sperrung / Löschung** | rechtlich nötige Entfernung | Ziel, Grund, wer, wann; Inhalt entfernt, Grabstein ohne geschützten Inhalt (3.7) |

### 3.3 Arten von Aussagen

Die Art hält Quelle, Quellenaussage, KI-Interpretation und redaktionelle Bewertung auseinander:

| Art | Beispiel | Wer legt an |
| --- | --- | --- |
| **Registerangabe** (Selbstangabe) | „Der BVI gibt für 2025 Ausgaben von … an.“ | Person; später aus `graph`-Assertions |
| **Quellenaussage** (ein Dokument sagt) | „Der BVI fordert in seiner Stellungnahme vom …, den Kostendeckel zu streichen.“ | Person oder Modell |
| **Tatsache** (durch amtliche Quelle belegt) | „Der Gesetzesbeschluss streicht in § … den Satz …“ | Person; stützt sich auf Original oder Verlaufsreferenz |
| **Übereinstimmung** | „Die Forderung stand vor der Änderung von § … im Gesetzesbeschluss.“ | Person oder G2-Modell |
| **Einordnung** (redaktionelle Bewertung) | „Damit setzte sich die Fondsbranche in diesem Punkt durch.“ | nur Person |
| **Hypothese** | Vermutung ohne verifizierten Beleg | Person oder Modell |

### 3.4 Status einer Aussage

Kein gemeinsamer „geprüft“-Stempel (ADR-064). Drei getrennte Spalten, jede für den **aktuellen
Belegstand**:

1. **Zitat**: verifiziert · nicht gefunden · nicht geprüft. Automatisch, jederzeit wiederholbar.
2. **Stützung**: offen · bestätigt · korrigiert (verweist auf die neue Aussage) · verworfen ·
   unsicher · **strittig** · **erneut zu prüfen**. Nur durch Personen, mit Begründung.
3. **Unabhängige Bestätigung**: offen · bestätigt durch genannte, unabhängige Quellen · keine.

Regel für „bestätigt“: Es gibt mindestens einen Prüfvermerk „bestätigt“ zum aktuellen Belegstand, und
die jeweils jüngsten Vermerke **aller** Personen zu diesem Belegstand lauten „bestätigt“. Ein
widersprechender Vermerk (verworfen, unsicher) ergibt „strittig“; das System wählt dann nie selbst.
Ein Vermerk zu einem älteren Belegstand ergibt „erneut zu prüfen“.

„In einem Artikel verwendbar“ heißt: Zitat verifiziert, Stützung bestätigt, nicht ersetzt, kein Beleg
gesperrt. Eine Aussage ohne verifiziertes Zitat bleibt Hypothese oder Einordnung und wird so gezeigt.

### 3.5 Gemeinsame private Bibliothek (Schritt C)

Ziel: alle Erkenntnisse über den BVI aus verschiedenen Gesetzgebungsverfahren privat zusammenführen,
ohne Bereichsgrenzen aufzuheben und ohne öffentliche Freigabe.

- **Die Bibliothek ist ein privater Arbeitsbereich** wie jeder andere (`workspace create bibliothek
  --purpose "…"`). Sie hat ihren eigenen Zweck, ihre eigenen Wissenseinträge, Artikel und Dossiers.
- **Teilen ist eine ausdrückliche Freigabe im Quellbereich** nach ADR-062: Die Bedienerin gibt in einem
  Fall eine bestätigte Aussage (genau einen Belegstand) für die Bibliothek frei, mit Zweck. Die Freigabe
  steht in `wissen.sqlite3` des Fallbereichs (Tabelle `shares`), ist zugeschrieben und widerrufbar.
  Möglich auch für mehrere Aussagen zugleich (etwa „alle bestätigten Aussagen zum BVI in diesem Fall“),
  aber nie automatisch für einen ganzen Bereich.
- **Kontrollierte Sicht statt Kopie:** Die Bibliothek liest die freigegebenen Aussagen über einen
  eigenen Leseweg. `ScopeContext` bekommt eine Methode, die für einen Zielbereich genau die Freigaben
  aufzählt, die ein Quellbereich an ihn ausgestellt hat, und nur diese Aussagen, ihren Belegstand und die
  zugehörigen Zitate und Textfassungsausschnitte liefert. Ein allgemeiner Lesezugriff auf den anderen
  Bereich entsteht nicht; Notizen, nicht geteilte Aussagen, Artikelentwürfe und Suchen bleiben
  unsichtbar. Die Sicht trägt die Quellbedingungen der Originale mit; das Strengere gilt (ADR-036).
- **Widerruf und Änderung:** Wird eine Freigabe widerrufen oder ändert sich der Belegstand im Fall, zeigt
  die Bibliothek die Aussage als „Freigabe widerrufen“ oder „im Fall geändert, erneut zu teilen“. Was
  die Bibliothek daraus gemacht hat (eigene Einordnungen, Artikel), bleibt bestehen und wird als
  betroffen markiert.
- **Neue zusammengehörige Fälle** können direkt im Bibliotheksbereich oder in einem gemeinsamen
  Themenbereich (etwa „Finanzgesetze“) angelegt werden; dann ist kein Teilen nötig. Die neun bestehenden
  Bereiche bleiben, wie sie sind, und teilen bei Bedarf einzeln.
- **Öffentlich wird daraus nichts** ohne die getrennte Entscheidung nach ADR-064 bzw. eine Veröffentlichung
  nach Abschnitt 5.

### 3.6 Stabilität von Belegen und Freigaben (verbindlich)

| Anforderung | Umsetzung |
| --- | --- |
| Bestätigung bezieht sich auf eine konkrete Aussage und einen eindeutigen Belegstand | Aussagen sind unveränderlich. Jede Änderung der aktiven Belege (ergänzt, ersetzt, gesperrt) erzeugt einen neuen **Belegstand** mit Prüfsumme über die Belege, ihre Textfassungen, Verlaufsreferenzen und Prüfergebnisse. Jeder Prüfvermerk nennt Aussage und Belegstand. |
| Erkennbar, ob erneut geprüft werden muss | Ändert sich der Belegstand, gilt jeder Vermerk zum alten Stand als „erneut zu prüfen“. Die Redaktion hat dafür eine eigene Liste. Ein ergänzter *widersprechender* Beleg macht die Aussage nie stillschweigend weiter verwendbar. |
| PDF-Textextraktion dauerhaft reproduzierbar | Belege in PDFs zeigen auf eine **Textfassung**, deren Text selbst gespeichert wird (Objektdatei im Bereich, SHA-256, Seitenkarte, Werkzeug, Version, Konfiguration). Werkzeugversion und Hash allein genügen nicht. Die Textfassung bleibt, solange ein Beleg auf sie zeigt und das Original gespeichert sein darf; neue Extraktion ergibt eine neue Textfassung, die alte bleibt. Die Prüfung „Zitat steht in dieser Textfassung“ ist immer wiederholbar; „diese Textfassung stammt aus diesem Original“ lässt sich mit demselben Werkzeug erneut erzeugen und vergleichen. |
| Verlaufsreferenzen bleiben nach Parseränderungen nachvollziehbar | Eine **Verlaufsreferenz** speichert: stabile Kennung aus fachlichen Angaben (Gesetz, Vorschrift bzw. geänderte Vorschrift, Fassungsart, nicht interne Nummern wie `A17`), die SHA-256 der beteiligten Fassungen und ihrer Textfassungen, die Verfahrensversion (`history.VERSION`, `reuse.VERSION`, Softwareversion) und eine **Momentaufnahme** des berechneten Befunds (Zustand, betroffene Textstellen, Wortvergleich). Beim Lesen wird neu berechnet; weicht das Ergebnis ab, wird die Referenz „Verlauf geändert, erneut zu prüfen“, die Momentaufnahme bleibt lesbar. |
| Widersprüchliche Prüfvermerke führen nie automatisch zu „bestätigt“ | Regel in 3.4: strittig, solange nicht alle jüngsten Vermerke zum aktuellen Belegstand übereinstimmen. |
| Vor jeder Veröffentlichung und Aktualisierung erneute Prüfung | **Vorprüfung** vor jedem Export und jeder Veröffentlichung: heute gültige Quellbedingungen (`rules.current`) und Weitergabe (`disclosure`) jedes verwendeten Originals, Gültigkeit aller Teilungen und öffentlichen Freigaben, Status aller verwendeten Aussagen, Gültigkeit der Passagenprüfungen. Ergebnis wird mit dem Export gespeichert; bei einem Fehler entsteht kein Export. |
| Rückzug einer Quelle wird auch bei veröffentlichten Artikeln sichtbar | Ein umgekehrter Index Original → Belege → Aussagen → Passagen → Artikelversionen → Exporte und Veröffentlichungen. Wird ein Original gelöscht, gesperrt oder in seinen Bedingungen verschärft (`prune` wie in `reports/store.py`), werden alle betroffenen Objekte markiert; die Redaktion zeigt „betroffene Exporte und Veröffentlichungen“ mit dem Vorschlag, zu aktualisieren oder zurückzuziehen. Entschieden wird von einer Person; bei rechtlicher Sperrung siehe 3.7. |
| Append-only verhindert keine rechtlich nötige Löschung | siehe 3.7 |

### 3.7 Nachvollziehbarkeit und rechtlich nötige Löschung

Nur anhängen ist ein Grundsatz der redaktionellen Nachvollziehbarkeit, keine Speicherpflicht
(ADR-040, ADR-061). Zwei Wege:

- **Sperrung:** Inhalt bleibt gespeichert, wird aber nirgends mehr angezeigt, exportiert, geteilt oder
  an ein Modell gegeben. Ein Eintrag hält fest, was gesperrt ist, warum, wer, wann.
- **Löschung:** Inhalt wird entfernt (Text, Zitate, Textfassungen, Exportdateien). Es bleibt ein
  **Grabstein** ohne geschützten Inhalt: Art des Objekts, Kennung, Grund, wer, wann. Prüfsummen bleiben nur,
  wenn sie selbst nichts Geschütztes verraten.

Beide wirken über den umgekehrten Index auf abhängige Objekte (3.6). Ein Export mit gesperrtem Inhalt
wird gelöscht oder durch eine bereinigte Version ersetzt; eine öffentliche Veröffentlichung wird
zurückgezogen.

### 3.8 Weitere Anforderungen aus dem Auftrag

- **Widersprüche nebeneinander:** zwei Aussagen mit der Beziehung „widerspricht“, beide bleiben und
  stehen im Wissenseintrag nebeneinander.
- **Unbestätigtes ist kein Wissen:** offene Vorschläge erscheinen nie ungekennzeichnet und nie in einem
  Export.
- **Textübereinstimmung ist kein Einfluss:** „Übereinstimmung“ heißt nur „stand vor und passt“
  (CONTEXT.md); „Einfluss“ kann nur eine Einordnung sein, und der Export zeigt die Art an.
- **Aktualisierung ohne Belegverlust:** Korrektur = neue Aussage mit `ersetzt`; neues Original = neuer
  Beleg im neuen Belegstand; alles Frühere bleibt lesbar, außer es wurde rechtlich gesperrt oder gelöscht.

### 3.9 Beispiel BVI

Stellungnahme des BVI (`S67` im Fall `altersvorsorge`) → Aussage A7 (Quellenaussage) mit Beleg auf die
Textfassung von `S67` → Belegstand 1 → Prüfvermerk „bestätigt“ zu Belegstand 1 → Beziehung A7 *betrifft*
`lobbyregister:R…` (BVI) und *betrifft* eine Verlaufsreferenz auf die geänderte Vorschrift → Artikel
„Altersvorsorgereform“ verwendet `[[A7]]`. In Schritt C: A7 (Belegstand 1) wird mit der
Bibliothek geteilt; dort steht A7 neben Aussagen über den BVI aus dem Fall Standortfördergesetz; ein Dossier
„BVI“ verwendet beide. Veröffentlicht wird davon nichts ohne eigene Entscheidung.

## 4. Redaktion als Schreibarbeitsplatz

### 4.1 Funktionen

| Funktion | Umsetzung | Wann |
| --- | --- | --- |
| Markdown-Editor mit Vorschau | Textfeld; Vorschau mit aufgelösten Marken | Prototyp |
| Import von Markdown (ChatGPT, Claude, eigene Dateien) | neue Artikelversion mit Herkunft „importiert“ und Hilfsmittel; die Datei bleibt unverändert; alle Passagen sind zunächst ungeprüft | Prototyp |
| Export als bearbeitbares Markdown | Version mit Marken als `.md`; Kopfblock mit Pflichtangaben wie in `cases/report.py`; interne Kommentare nur auf Wunsch und gekennzeichnet | Prototyp |
| Versionsvergleich | Wortvergleich zweier Versionen (vorhandener Wortvergleich aus `comparison/`), Wiederherstellen als neue Version | Prototyp |
| Passagen mit Aussagen und Quellen verbinden | Marken `[[A7]]`, `[[S16]]`, `[[S16 > "Zitat"]]`, `[[EStG § 10a]]`; Seitenleiste mit verwendbaren Aussagen; „Aussage aus markiertem Satz anlegen“ | Prototyp (Marken), Schritt C (aus Satz anlegen) |
| Kennzeichnung von Passagen | siehe 4.2 | Prototyp |
| KI-Überarbeitung einzelner Abschnitte | Textvorschlag zu einem Abschnitt mit Modelllauf; Vergleich alt/neu; übernehmen erzeugt eine neue Version, verwerfen bleibt protokolliert; der bestehende Text wird nie überschrieben; lokal über Ollama, extern nur unter ADR-039/066/067 | Schritt C (Datenmodell schon im Prototyp) |
| Kommentare | je Passage, erledigt/offen | Prototyp |
| Längere Werke | Sammlung (Dossier, Buch) aus geordneten Artikeln mit eigener Version und Freigabe; dieselbe Passagenprüfung | Schritt C |

### 4.2 Kennzeichnung und Prüfung des freien Texts

Die Prüfung beruht nicht auf der Existenz von Marken. Jede **Passage** einer Artikelversion bekommt eine
Kennzeichnung und eine Passagenprüfung.

Kennzeichnung (sichtbar in der Redaktion, im Export als dezente Auszeichnung):

- **Tatsache** – muss belegt sein (Marke auf eine verwendbare Aussage, ein Original oder eine
  Verlaufsreferenz) oder ausdrücklich als allgemein bekannt geprüft werden;
- **Quellenaussage** – gibt wieder, was eine Quelle sagt, mit Beleg;
- **Hypothese** – als Vermutung formuliert;
- **Meinung** – Kommentar, Haltung der Autorin;
- **Einordnung** – redaktionelle Bewertung;
- **Überleitung** – ohne eigenen Aussagegehalt (Einleitungen, Gliederung).

Markdown bleibt lesbar: Die Kennzeichnung steht als Attribut am Absatzende (`{: .einordnung}`), fehlt sie,
gilt der Absatz als ungekennzeichnet.

Passagenprüfung: Für die Freigabe muss jede Passage der Version geprüft sein, mit Ergebnis „in Ordnung“
(belegt, allgemein bekannt, als Meinung/Einordnung/Hypothese erkennbar) oder „ändern“. Eine Tatsache ohne
Beleg und ohne „allgemein bekannt“ verhindert die Freigabe.

Präzisierungen (B1, 24.11.2026, verbindlich nach ADR-068):

- **Kennzeichnung hebt keine Belegpflicht auf.** Behauptet eine Passage eine prüfbare Tatsache, braucht
  sie einen Beleg oder „allgemein bekannt“, gleich wie sie gekennzeichnet ist. Eine als Meinung,
  Hypothese oder Einordnung gekennzeichnete Tatsachenbehauptung ist ein Prüfbefund („Tatsache
  umgekennzeichnet“), kein Weg durch die Prüfung.
- **Die Prüfung gilt für Text, Belegstand und Kontext.** Gespeichert werden die Prüfsumme des Textes, die
  Belegstände der verwendeten Aussagen und eine Prüfsumme des bedeutungsrelevanten Kontexts
  (Abschnittsüberschrift und die Nachbarpassagen, auf die sie sich stützt). Ändert sich eines davon, ist
  die Passage erneut zu prüfen, auch wenn ihr Text gleich blieb; Passagen, deren Text, Belege und Kontext
  unverändert sind, behalten ihre Prüfung.

Ein späterer KI-Hinweis „dieser Satz klingt nach einer unbelegten Tatsache“ ist eine Hilfe, kein Ersatz für
die Prüfung (Schritt C).

## 5. Vorschau, Export und Veröffentlichung

| Zustand | Was es ist | Gilt als veröffentlicht? |
| --- | --- | --- |
| **Vorschau** | die Seite, wie sie entstehen würde, nur in der Redaktion angezeigt, nicht gespeichert | nein |
| **Freigegebener Export** | statische Seiten einer freigegebenen Version in einem lokalen Ordner außerhalb des Speichers, mit Manifest (Prüfsumme jeder Datei, Belegliste mit SHA-256, Quelle, Abrufdatum), Ergebnis der Vorprüfung, Eintrag in `exports` | **nein** |
| **Öffentliche Veröffentlichung** | ein Export, der tatsächlich öffentlich bereitgestellt wurde (später z. B. Cloudflare Pages), mit Ziel, rechtlicher Prüfung, Lobbyregister-Compliance, wer und wann; Eintrag in `publications` | ja |
| **Aktualisierung** | neue Veröffentlichung einer neueren Version mit Verweis auf die alte | ja |
| **Rückzug** | Veröffentlichung wird zurückgenommen; Rückzugsseite mit Datum; eigener Eintrag | nicht mehr |

Inhalt eines Exports: nur die freigegebene Version, nur verwendbare Aussagen, Lobbyregister-Stellungnahmen
nur als Auszug nach `Disclosure`, Belege mit Link zur amtlichen Quelle bzw. zum Registereintrag. Nie:
interne Notizen, Kommentare, offene oder verworfene Aussagen und Textvorschläge, Modellrohtexte, Namen von
Bearbeiterinnen außer der Autorin, private Fallangaben (Suchen, Prüfvermerke zu Mitgliedern).

Der Prototyp erzeugt nur Vorschau und Export. Einen Befehl für den öffentlichen Upload gibt es erst, wenn
Monitoring-Schritt 4 (Lobbyregister-Compliance) und die rechtliche Prüfung abgeschlossen sind; er verlangt
dann Nachweise beider und läuft getrennt vom Export.

## 6. Oberfläche: Starlette, Jinja2, KERN

### Erneute Prüfung

Die erste Fassung empfahl die Standardbibliothek, um Abhängigkeiten zu vermeiden. Der Preis wären eigenes
Routing, eigene Formularauswertung, eigener Sitzungs- und CSRF-Schutz, also ein kleines, selbst zu
pflegendes Webframework. Das ist nicht gewollt. Gegen Starlette mit Jinja2 spricht technisch nichts:

| Punkt | Bewertung |
| --- | --- |
| Abhängigkeiten | `starlette`, `jinja2` (mit `markupsafe`), `python-multipart` (Formulare), `uvicorn` (Server, mit `h11`, `click`); für Tests `httpx` (TestClient). Alle reine Python-Pakete oder mit Rädern für macOS; versioniert und über `uv.lock` festgeschrieben, als eigene Abhängigkeitsgruppe `redaktion` wie `documents` und `embeddings`. |
| Zusammenspiel mit dem Bestand | Die Speicher sind synchron (SQLite). Starlette führt synchrone Endpunkte in einem Thread-Pool aus; die Redaktion nutzt dieselben Speicher und Berechtigungsprüfungen wie die Kommandozeile, ohne zweite Datenschicht. |
| KERN | Jinja2-Vorlagen mit einem Seitenrahmen im KERN-Design; Stylesheet und Schrift aus `comparison/kern/`. Die Exportseiten werden mit denselben Vorlagen erzeugt, sodass Vorschau und Export übereinstimmen. Die vorhandenen `case compare`-Seiten bleiben, wie sie sind, und werden eingebunden. |
| Sicherheit | Jinja2 mit eingeschaltetem Autoescape; Starlette-Middleware für vertrauenswürdige Hosts; Sitzungscookie (`HttpOnly`, `SameSite=Strict`) aus einem zufälligen Starttoken; CSRF-Token in jedem Formular (kleine eigene Middleware, wenige Zeilen); strenge `Content-Security-Policy`; Bindung nur an `127.0.0.1`. |
| Tests | Starlette-TestClient ohne Netz; Vorlagen werden mitgetestet. |
| Alternativen | FastAPI bringt Pydantic und API-Dokumentation, die hier niemand braucht; Streamlit (eingefroren), Django (eigenes ORM), Angular/React (getrennte Anwendung) bleiben verworfen. |

**Entscheidung:** Starlette + Jinja2 + KERN, serverseitig erzeugte Seiten, Formulare, wenig JavaScript
(zur Belegstelle scrollen, Zitat markieren, Tastaturkürzel). Alles bleibt ohne JavaScript bedienbar.
Der in `plan.md` zurückgestellte Seitenbaukasten (Kandidat 6) wird damit durch Vorlagen ersetzt, nicht
nachgebaut.
Ergänzt durch [ADR-069](architecture/decisions/0069-editorial-interface-jinja2-htmx.md): HTMX als
einziges allgemeines Skript für Teilaktualisierungen ab Phase C, lokal eingebunden; Denkgut.eu (Astro) nur
über einen freigegebenen Publikationsexport.

### Betrieb

- `open-intelligence redaktion --workspace <bereich>` startet `uvicorn` auf `127.0.0.1` (freier Port),
  druckt die Startadresse mit Token und öffnet den Browser. Läuft mit der Autorität der Bedienerin wie die
  Kommandozeile (`cli_common.operator_authority`); die Bearbeiterin kommt aus `--actor`, nicht aus dem
  Browser.
- Eine lokale Oberfläche ist **keine sichere Mehrbenutzeranwendung**. Nicht abgedeckt: andere Benutzer
  desselben Rechners, Betrieb im Netz. Mehrbenutzerbetrieb ist ein eigener späterer Schritt (ADR-060).
- Die Redaktion schreibt Exporte in einen Ausgabeordner außerhalb des Speichers und des Repositorys
  (Vorschlag: `~/open-intelligence-data/exporte/`). Der Server liefert keine Dateien aus dem
  Speicherverzeichnis außer über die geprüften Lesewege.

### Ansichten des Prototyps

1. **Fälle**: Liste und Suche über Titel und Frage; Mitglieder mit Rolle, Fundweg, Status, Prüfvermerk;
   Links auf Vergleichs- und Verlaufsseiten; Abdeckung.
2. **Aussagen prüfen**: links Aussage mit Art, Herkunft, Belegen, Belegstand und den drei Statusspalten;
   rechts der Text des Originals bzw. der Textfassung, an der Belegstelle geöffnet und markiert, mit Seite und
   SHA-256. Bestätigen, korrigieren, verwerfen, unsicher – je mit Begründung. Eigene Aussage mit Beleg
   anlegen; Zitatprüfung sofort. Liste „erneut zu prüfen“ und „strittig“.
3. **Schreiben**: Markdown-Editor mit Vorschau, Import und Export, Seitenleiste mit verwendbaren
   Aussagen, Kennzeichnung und Prüfung je Passage, Kommentare, Versionsliste mit Vergleich und
   Wiederherstellen, Statusknöpfe.
4. **Exportieren**: Vorschau, Ergebnis der Vorprüfung mit allen Ausschlüssen, dann „Export erzeugen“;
   Liste der Exporte mit Hinweis „betroffen“, falls sich Quellen geändert haben.

Fälle per Sammellauf anlegen bleibt im Prototyp Kommandozeile; ein Formular „Fall anlegen“ kommt in
Schritt C.

## 7. Umsetzungsplan

Jeder Schritt ein eigener PR gegen `main`, einzeln prüfbar, mit grüner Testsuite; kein Merge ohne deine
Freigabe. Netz- und Modellaufrufe in Tests sind gemockt; keine bezahlten KI-Aufrufe; keine Änderung an
bestehenden Falldaten ohne ausdrückliche Freigabe.

| PR | Inhalt | Prüfbar durch | Hängt ab von |
| --- | --- | --- | --- |
| **B1** Begriffe und Entscheidung | ADR-068 „Wissensebene und drei Ebenen“ (Aussage, Belegstand, Prüfvermerk, private Bibliothek, Artikel, Export/Veröffentlichung; verweist auf ADR-001/002/021/040/045/046/061/062/064); neue Begriffe in `CONTEXT.md`; `plan.md` mit neuem Ziel, G2/G3/Monitoring eingeordnet | Lesen; kein Code | Merge von #145 |
| **B2** Wissensspeicher und Belege | `knowledge/store.py`: `wissen.sqlite3` mit Wissenseinträgen, Aussagen, Belegen, Belegständen, Prüfvermerken, Beziehungen, Modellläufen, Sperrungen; Textfassungen als Objektdateien; Verlaufsreferenzen mit Momentaufnahme; Zitatprüfung mit `ai/evidence`. Befehle `knowledge claim add`, `knowledge assess`, `knowledge show --verify` | Unit-Tests: nur anhängen; neuer Belegstand macht Prüfung veraltet; strittige Vermerke ergeben nie „bestätigt“; Zitat nicht gefunden → Hypothese; Textfassung reproduzierbar; Verlaufsreferenz nach simulierter Parseränderung „erneut zu prüfen“; Sperrung und Löschung mit Grabstein; fremder Bereich nicht lesbar; fehlgeschlagener Modelllauf schreibt nichts | B1 |
| **B3** Artikel | Artikel, Versionen, Passagen, Kennzeichnung, Passagenprüfung, Kommentare, Textvorschläge (nur Datenmodell), Status; Parser aus `cases/report.py` mit Marke `[[A7]]` und Absatzattribut; Import und Export von Markdown; Versionsvergleich; Befehle `article import/export/show/state/restore/diff` | Unit-Tests: Freigabe nur mit verwendbaren Aussagen und vollständig geprüften Passagen; unbelegte Tatsache verhindert Freigabe; geänderter Absatz, geänderter Belegstand oder geänderter Kontext macht die Passage erneut prüfpflichtig, sonst bleibt die Prüfung; umgekennzeichnete Tatsache ohne Beleg verhindert die Freigabe; Wiederherstellen = neue Version; Import lässt die Datei unverändert | B2 |
| **B4** Export | Vorprüfung (aktuelle Quellbedingungen, Weitergabe, Aussagenstatus, Passagenprüfung); statische Seiten mit Jinja2-Vorlagen im KERN-Design in einen Ausgabeordner; Manifest; Eintrag in `exports`; umgekehrter Index und „betroffen“-Markierung bei Quellenrückzug; Tabelle `publications` angelegt, aber ohne Upload-Befehl | Unit-Tests: ohne Freigabe kein Export; Vorprüfung schlägt bei verschärften Quellbedingungen fehl; interne Notizen, Kommentare, offene Vorschläge, Modellrohtexte, Lobbyregister-Volltext nie im Ordner; Manifest stimmt; gesperrtes Original markiert den Export; ein Export ist nie eine Veröffentlichung | B3 |
| **B5** Redaktion I: lesen und prüfen | Abhängigkeitsgruppe `redaktion`; Starlette-App mit Sicherheits-Middleware, Seitenrahmen im KERN-Design; Befehl `open-intelligence redaktion`; Ansichten Fälle und Aussagen prüfen | TestClient: Token, Host, CSRF, Escaping, Bereichstrennung; Prüfvermerk über Formular landet wie über die Kommandozeile | B2 |
| **B6** Redaktion II: schreiben und exportieren | Editor, Import/Export, Kennzeichnung und Passagenprüfung, Kommentare, Versionsvergleich, Status, Vorschau und Export | TestClient; Export über die Oberfläche ergibt dasselbe wie B4 | B3, B4, B5 |
| **B7** Abnahme am Fall Altersvorsorgereform | kein neuer Code außer Korrekturen; Ablauf nach Abschnitt 8; Bericht im PR | Abnahmekriterien | B6 |

B2 und B5 lassen sich nach B1 teilweise parallel bauen; B4 kann vor B5 fertig sein.

**Schritt C** (erst nach der Abnahme): gemeinsame private Bibliothek mit Teilung (3.5) und Formular „Fall
anlegen“; Suche und Navigation über Wissenseinträge; KI-Überarbeitung von Abschnitten und KI-Hinweise auf
unbelegte Tatsachen; G2 als Vorschlagsquelle; Akteursübersicht G3; Monitoring-Anschluss; Sammlungen
(Dossiers, Bücher); öffentliche Bibliothek und Upload nach Compliance und rechtlicher Prüfung; ggf.
Mehrbenutzerbetrieb.

## 8. Abnahmekriterien für den Prototyp (B7)

Am Fall `altersvorsorge` (Arbeitsbereich wie heute, DIP-Vorgang 329543), vollständig lokal:

1. **Ohne Terminal**, außer dem Startbefehl: Fall öffnen, Aussage anlegen und prüfen, Text importieren,
   schreiben, Passagen prüfen, freigeben, exportieren, alles in der Redaktion.
2. **Mindestens fünf Aussagen** aus mindestens drei Originalen (darunter eine Fassung und zwei
   Stellungnahmen verschiedener Akteure, mindestens ein PDF) und mindestens zwei Arten; mindestens eine
   stützt sich auf eine Verlaufsreferenz. Jede hat einen Beleg mit verifiziertem Zitat und einen
   Prüfvermerk mit Begründung zu ihrem aktuellen Belegstand.
3. **Eine korrigierte und eine verworfene Aussage**: Die korrigierte zeigt ihre Vorgängerin, die
   verworfene erscheint in keinem Export, bleibt aber mit Vermerk lesbar.
4. **Belegstand:** Ein Beleg wird zu einer bestätigten Aussage ergänzt; die Aussage steht danach auf
   „erneut zu prüfen“ und ist bis zur neuen Prüfung nicht verwendbar.
5. **Widerspruch:** zwei Aussagen mit „widerspricht“ stehen im Wissenseintrag nebeneinander; zwei
   abweichende Prüfvermerke ergeben „strittig“, nicht „bestätigt“.
6. **Reproduzierbarkeit:** `knowledge show --verify` findet für jede bestätigte Aussage das Zitat an
   derselben Stelle derselben Textfassung des Originals mit derselben SHA-256; die Textfassung des PDFs
   ist gespeichert und lesbar, auch wenn das Extraktionswerkzeug nicht installiert ist. Die
   Verlaufsreferenz zeigt ihre Momentaufnahme und das Ergebnis der Neuberechnung.
7. **Schreiben:** ein vorhandener Markdown-Bericht (z. B. aus `berichte/`, unverändert gelassen) wird
   importiert, gekürzt und überarbeitet; mindestens drei Versionen, ein Kommentar, ein Versionsvergleich,
   eine Wiederherstellung; Export als Markdown.
8. **Freier Text wird geprüft:** Jede Passage ist gekennzeichnet und geprüft; eine absichtlich unbelegte
   Tatsachenbehauptung verhindert die Freigabe, bis sie belegt oder so umformuliert ist, dass sie
   keine Tatsache mehr behauptet; eine bloße Umkennzeichnung als Meinung oder Einordnung genügt nicht. Wird der Beleg einer
   verwendeten Aussage ersetzt oder ein Nachbarabsatz geändert, auf den sich eine Passage stützt, ist sie
   erneut zu prüfen, obwohl ihr Text gleich blieb.
9. **Statusfolge** Entwurf → fachliche Prüfung → freigegeben, jeder Schritt mit wer, wann, warum.
10. **Vorprüfung und Export:** Vor dem Export werden Quellbedingungen und Freigaben neu geprüft; der
    Export ist statisches HTML im KERN-Design, ohne Server lesbar; Lobbyregister-Stellungnahmen nur als
    Auszug; keine internen Notizen, Kommentare, offenen Vorschläge, Modellrohtexte. Ein automatischer
    Test prüft das am Ausgabeordner. Der Export ist als **Export** verzeichnet, nicht als
    Veröffentlichung; ein Upload findet nicht statt.
11. **Quellenrückzug:** Eine im Export verwendete Quelle wird in einer Testkopie gesperrt; der Export
    erscheint als „betroffen“ mit den betroffenen Passagen.
12. **Nichts Bestehendes verändert:** `cases.sqlite3` des Falls, die Ordner `ansicht*`, `paket-*` und
    `berichte/` sind nach dem Ablauf byteidentisch (Prüfsummen vorher/nachher im PR); die anderen acht
    Bereiche sind unberührt; die Testsuite ist grün; nichts aus dem Datenordner liegt im Git-Repository.
13. **Nutzen gemessen:** Prüfzeit je Aussage und je Passage, Anzahl der Korrekturen und was beim Schreiben
    hakte, stehen im PR-Bericht.

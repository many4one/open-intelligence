# Vorschlag: Open Intelligence als Wissensplattform (Schritt A)

Stand: 24.11.2026, Ausgangsbasis `main` mit Merge-Commit `d1ff943` (#144). Vorschlag zur Prüfung;
nichts davon ist umgesetzt. Nach der Freigabe werden `docs/plan.md`, `CONTEXT.md` und ein neues ADR
angepasst (PR B1). Begriffe wie Fall, Fallmitglied, Prüfvermerk, Fassung, Übereinstimmung:
[CONTEXT.md](../CONTEXT.md).

## Kurzfassung

- Die vorhandene Architektur trägt. Originale (mit SHA-256, Herkunft, Abrufdatum,
  Quellbedingungen und Weitergaberegel), Fälle mit Prüfvermerken, Gesetzesverläufe, Volltextsuche,
  der Entitätsspeicher und die geprüften Belegmarken in Berichten (`[[S16 > "Zitat"]]`) sind
  schon da. Es fehlt eine **dauerhafte Ebene zwischen Fall und Bericht**: Aussagen mit Belegen und
  eigenen Prüfvermerken, Wissenseinträge, die Fälle verbinden, und Artikel mit Versionen und
  Freigabestatus.
- Neu ist **eine** Datenbank je Arbeitsbereich, `wissen.sqlite3`, neben der vorhandenen
  `cases.sqlite3`. Alle Prüfungen und Statuswechsel werden nur angehängt, nie überschrieben. Bestehende
  Tabellen und Fälle bleiben unverändert; eine Migration vorhandener Daten ist nicht nötig.
- Die Bedienoberfläche wird eine **lokale Weboberfläche aus der Python-Standardbibliothek**
  (WSGI, serverseitig erzeugte KERN-Seiten, Formulare, wenig JavaScript), gestartet mit einem
  Befehl, nur auf `127.0.0.1`. Kein Angular, kein Streamlit, kein zusätzlicher Dienst.
- Öffentliche Seiten sind **statisches HTML**, erzeugt aus ausdrücklich freigegebenen
  Artikelversionen in einen eigenen Ausgabeordner außerhalb des Speichers. Die Redaktion läuft nie
  öffentlich.
- Umsetzung in sieben kleinen PRs (B1–B7) bis zum durchgängigen Prototyp am Fall
  Altersvorsorgereform; G2, G3 und Monitoring werden in die Plattform eingeordnet, nicht ersetzt.

## 1. Übersicht der zukünftigen Plattform

Fünf Aufgaben, jede mit einem bestehenden oder neuen Ort:

| Aufgabe | Wo heute | Was dazukommt |
| --- | --- | --- |
| 1. Quellen sammeln, Änderungen erkennen | `acquisition/` (DIP, Lobbyregister, Ministerien, Anhörungen, NeuRIS, GLEIF …), Original-Speicher, `case collect` | Monitoring Schritte 2–5 aus `plan.md` (unverändert), später Hinweis „betrifft veröffentlichten Artikel“ |
| 2. Dokumente, Fassungen, Organisationen, Fälle verknüpfen | Fälle (`cases.sqlite3`), Verläufe und Bezüge (`comparison/`), Entitätsspeicher (`graph/`), Volltextsuche (`documents/`) | **Wissenseinträge** und **Beziehungen** als dünne Schicht, die auf diese Kennungen zeigt |
| 3. Dauerhaftes, prüfbares Wissen | verstreut: Prüfvermerke für Mitglieder, Zuordnungen, Belegmarken in Markdown-Berichten | **Aussagen** mit **Belegen** und **Prüfvermerken für Aussagen** |
| 4. KI-Analysen und Texte prüfen und bearbeiten | Analysen in der Sitzung, Berichte als Markdown-Dateien im Datenordner | **Artikel** mit Versionen, Kommentaren und Status; KI-Vorschläge als gekennzeichnete Aussagen und Textentwürfe |
| 5. Freigegebenes veröffentlichen | `case package` (Auswertungspaket für eine genannte Empfängerin, `noindex`, mit Freigabevermerk) | **Veröffentlichung** freigegebener Artikelversionen als statische Seiten, Rückzug als neue Version |

Ablauf, den der Prototyp (Schritt B) durchgängig zeigt:

```text
Original ──► Fall (Fallmitglied, bestätigt)
                │
                ▼
           Aussage ◄── Beleg (SHA-256, Fundstelle, Zitat, automatische Zitatprüfung)
                │
                ▼
         Prüfvermerk (inhaltliche Stützung: bestätigt / korrigiert / verworfen – wer, wann, warum)
                │
                ▼
     Artikelversion (Markdown mit Marken [[A7]], [[S16 > "…"]]) ──► fachliche Prüfung ──► Freigabe
                │
                ▼
        Veröffentlichung (statisches HTML, Freigabevermerk mit Prüfsummen)
```

Rollen bleiben getrennt: Das System sammelt, verknüpft, prüft Zitate deterministisch und macht
Vorschläge. Ein Mensch entscheidet über Stützung, Text und Veröffentlichung. Jede Entscheidung ist ein
eigener, zugeschriebener Eintrag (ADR-021); keine Freigabe macht eine Aussage „wahr“ (ADR-001,
ADR-064).

### Was mit G2, G3 und Monitoring geschieht

- **G1/G1b** (Verläufe, geänderte Vorschriften) bleiben unverändert die Grundlage. Ein Zustand
  („BGB § 356b geändert im Regierungsentwurf“) oder ein Bezug („S16 zitiert § 87“) ist ein
  **Textbefund**: deterministisch berechnet, jederzeit reproduzierbar. Er wird nicht in die
  Wissensdatenbank kopiert, sondern dort nur referenziert, wenn eine Aussage auf ihm aufbaut.
- **G2** (Übereinstimmung: „Fordert die Stellungnahme diese Änderung?“) wird die erste Quelle von
  **KI-Vorschlägen**: Jeder Vorschlag wird eine Aussage der Art *Übereinstimmung* mit Status
  „vorgeschlagen“, dem Zeilenbeleg aus der Stellungnahme, dem Verweis auf die geänderte Vorschrift und
  dem Modelllauf (Anbieter, Modell, Version, Eingaben). Bestätigt wird sie nur in der Oberfläche. Das
  vorgesehene Erfolgsmaß von G2 (Anteil bestätigter Vorschläge, Prüfzeit je Vorschlag) lässt sich dann
  direkt aus den Prüfvermerken ablesen. Solange kein Modell gut genug ist (Test vom 20.11.2026: bestes
  lokales Modell 11 von 19), können Aussagen genauso von Hand oder aus einer Analyse in der Sitzung
  angelegt werden; sie sind dann als solche gekennzeichnet.
- **G3** (Akteursübersicht) wird eine **Ansicht über Wissenseinträge der Art Organisation**: je
  Akteur (Register-ID) die bestätigten Übereinstimmungen, getrennt nach „Wortlaut geteilt“
  (Textbefund) und „inhaltlich, bestätigt“ (Aussage mit Prüfvermerk), mit Grundmenge. G3 rückt damit in
  Schritt C, nach dem Prototyp.
- **Monitoring** bleibt der Strang für das Finden neuer Dokumente. Neu ist nur der Anschluss: Ein
  Treffer, dessen Original oder Akteur schon in einer veröffentlichten Aussage steckt, wird als „kann
  veröffentlichte Erkenntnis betreffen“ markiert (Schritt C). Schritt 4 (Lobbyregister-Compliance:
  Zitierobjekt, Hinweis zur Selbstangabe, Abgleich gelöschter Einträge) wird **Voraussetzung für jede
  öffentliche Veröffentlichung** von Registerinhalten und rückt deshalb vor die öffentliche Bibliothek.

## 2. Vorhandene und fehlende Funktionen

### Bereits nutzbar

| Anforderung | Vorhanden in | Bewertung |
| --- | --- | --- |
| Originalquelle mit SHA-256, Herkunft, Abrufdatum, Nutzungsbedingungen | `data/original_store.py` (`OriginalRecord`, `StoredRetrieval`, `SourceRestrictions`, `Disclosure`), Quellbedingungen in `acquisition/sources.py` | erfüllt; Originale werden nie überschrieben, `verify` prüft die Prüfsummen |
| Öffentlich / privat getrennt | `data/scope.py`: Speicherwurzel = öffentlich, `workspaces/<id>/` = privat, Arbeitsbereich liest öffentlich, nie einen anderen Arbeitsbereich | erfüllt für eine lokale Bedienerin; ausdrücklich keine Authentifizierung |
| Fall als Recherchefrage mit Quellen | `cases/store.py`: `cases` (Titel, Frage, Anker), `members` (Rolle, Fundweg, Status), `reviews` (Prüfvermerk), `searches` (Grundmenge), `releases` (Freigabe eines Pakets), `assignments` (Zuordnung) | erfüllt; Ausgangspunkt der Wissensbibliothek |
| Gesetzesfassungen vergleichen | `comparison/` (Verlauf je Vorschrift und geänderter Vorschrift, Zustände, Wortvergleich, Maßgaben), `case compare` | erfüllt; statische Seiten, die die Oberfläche einbinden kann |
| Fehlende Quellen und offene Zuordnungen | `case coverage`, `case projects` (offene Regelungsvorhaben), `case matches` | erfüllt als Kommandozeile und Seite |
| Deterministische Zitatprüfung | `ai/evidence.py` (`Verifier.check`, `check_location`: genau im Original oder im extrahierten Text, mit Bytebereich) und die Marken in `cases/report.py` | erfüllt; wird Kern der Belegprüfung |
| Belege in Texten | `cases/report.py`: Markdown mit Pflichtangaben (Autorin, Stand, Hilfsmittel, Geprüft durch) und streng geprüften Marken `[[S16]]`, `[[S16 > "Zitat"]]`, `[[MinStG § 87]]` | erfüllt für Dokument- und Zitatbelege; Vorlage für Artikel |
| Weitergabe nach Quellbedingungen | `cases/package.py`: amtliche Dokumente vollständig, Lobbyregister nur als Auszug, Freigabevermerk mit Prüfsummen, Eintrag in `releases` | erfüllt für Pakete an genannte Empfänger |
| Organisationen | `graph/store.py`: Entitäten (FollowTheMoney) mit harter Kennung, `assertions` mit Quelle, Fundstelle, Zitatstatus, Extraktor | nutzbar für Registerangaben und als Kennung eines Wissenseintrags |
| Volltextsuche | `documents/index.py` (SQLite FTS5 je Bereich), semantische Suche optional | nutzbar; reicht für die Fragen in Abschnitt 6 des Auftrags zunächst aus |
| Modell über austauschbaren Adapter, lokal und extern | `ai/model.py` (`OpenAICompatibleModel`, Ollama, vertrauenswürdige Endpunkte, `describe()` für die Offenlegung), ADR-039/066/067 | erfüllt |
| KERN-Design | `comparison/kern/` (CSS, Fira Sans, Lizenz), `comparison/pages.py`, Entwurf `prototypes/trefferansicht/` | erfüllt; wird für die Oberfläche wiederverwendet |
| Rücknahme abgeleiteter Daten | `reports/store.py` `prune`, `graph` `revoke_source` (ADR-040) | Muster für Aussagen, deren Original gelöscht oder gesperrt wird |

### Fehlt

| Anforderung | Lücke |
| --- | --- |
| Aussage als eigenes, dauerhaftes Objekt | Aussagen stehen heute nur als Fließtext in Markdown-Berichten (`fall-altersvorsorge/berichte/`). Sie haben keine Kennung, keinen Status, keinen eigenen Prüfvermerk; dieselbe Aussage steht in Kurz- und Langfassung doppelt. |
| Prüfvermerk für Aussagen | Prüfvermerke gibt es nur für Fallmitglieder (gehört zum Fall: ja/nein) und Zuordnungen. Eine Entscheidung „das Zitat stützt die Aussage“ hat keinen Ort; im Bericht steht nur „Geprüft durch: noch nicht geprüft“ für das ganze Dokument. |
| Wissenseintrag über Fälle hinweg | Ein Akteur ist im Fall nur eine Beschriftung (`label`), im Entitätsspeicher eine Entität ohne Bezug zum Fall. Jeder Fall liegt in einem eigenen Arbeitsbereich (heute neun), also ohne gemeinsame Sicht. |
| Beziehungen zwischen Aussagen | „widerspricht“, „korrigiert“, „stützt“ zwischen Aussagen fehlen; Widersprüche sind nicht erkennbar. |
| Artikel mit Versionen und Status | Berichte sind Dateien; Versionen entstehen durch Kopien mit Namenszusatz (`-arbeitsfassung-`, `-pruef-`). Kein Status Entwurf/Prüfung/Freigabe, keine Kommentare, keine Wiederherstellung. |
| Öffentliche Veröffentlichung | `case package` gibt an eine genannte Empfängerin weiter; ein öffentlicher Ausgabeweg mit Rückzug und Aktualisierung fehlt, ebenso der Ausschluss interner Notizen als geprüfte Regel. |
| Modelllauf als Herkunft eines Vorschlags | Für eingefrorene Analysen gibt es Offenlegungsfelder; für einzelne Vorschläge im Fall fehlt ein schlanker Laufeintrag. |
| Oberfläche ohne Terminal | Alles läuft über die Kommandozeile; die Streamlit-Prüfoberfläche ist eingefroren und für Gold-Fragen gebaut. |

### Wesentliche Lücken im Datenmodell und im Ablauf

1. **Zwischen Fall und Bericht fehlt die Wissensebene.** Der Fall weiß, *welche* Dokumente zählen,
   der Bericht sagt, *was* daraus folgt; dazwischen gibt es nichts Prüfbares. Folge: Eine Prüfung
   einzelner Aussagen ist nicht festzuhalten, und eine Korrektur im Bericht hinterlässt keine Spur.
2. **Prüfstufen sind nicht getrennt sichtbar.** Die Marken prüfen das Zitat (Stufe 1); semantische
   Stützung (Stufe 2) und unabhängige Bestätigung (Stufe 3, AGENTS.md) haben keinen Ort.
3. **Ein Arbeitsbereich je Fall** macht gemeinsame Wissenseinträge (BVI in mehreren Fällen)
   unmöglich, ohne Bereichsgrenzen zu öffnen. Nach ADR-062 geht das nur über eine ausdrückliche,
   zweckgebundene Freigabe; nach ADR-064 über die öffentliche Wissensbasis mit redaktioneller Freigabe.
4. **Belege in PDFs** haben keine Byteposition im Original, sondern eine im extrahierten Text. Die
   Reproduzierbarkeit hängt daher an Extraktionswerkzeug und -version; das muss mit dem Beleg
   gespeichert werden.
5. **Veröffentlichung ist eine eigene Entscheidung** (ADR-045/046): Freigabe einer Version,
   tatsächliche Veröffentlichung und Rückzug sind getrennte, zugeschriebene Ereignisse.

### Was unverändert bleibt

Sammeln (`acquisition/`, `case collect`, `hearing`, `consultation`), Original-Speicher und
Arbeitsbereiche, `cases.sqlite3` mit allen Tabellen und Befehlen, Vergleich und Verlauf
(`case compare`), Auswertungspakete (`case package`) einschließlich ihrer Berichtsmarken, Suche,
Entitätsspeicher. Eingefrorene Bausteine bleiben eingefroren; die Streamlit-Prüfoberfläche wird nicht
Grundlage der neuen Oberfläche. Vorhandene Fallausgaben (`ansicht*`, `paket-*`, `berichte/`) werden
von keinem neuen Befehl verändert.

## 3. Wissensmodell

### Grundsatz

So wenig Neues wie möglich: Originale, Fälle, Fallmitglieder, Vorschriften (als Verlaufsschlüssel)
und Organisationen (als Entitäten mit Register-ID) gibt es schon und bekommen **keine** Kopie.
Neu sind nur Aussage, Beleg, Prüfvermerk für Aussagen, Wissenseintrag, Beziehung, Artikel und
Veröffentlichung. Sie liegen in einer neuen Datei `wissen.sqlite3` im Verzeichnis des Bereichs,
wie `cases.sqlite3` (eigener `CaseStore`-artiger Speicher, `PRAGMA user_version`, Migrationen in
einer Transaktion wie in `cases/store.py`).

### Objekte

| Objekt | Bedeutung | Speicher | Unveränderlich? |
| --- | --- | --- | --- |
| **Original** | unverändertes Dokument mit SHA-256, Herkunft, Abrufdatum, Quellbedingungen | vorhanden: Original-Speicher | ja |
| **Fall** | eine Recherchefrage mit Fallmitgliedern | vorhanden: `cases.sqlite3` | Mitglieder und Prüfvermerke wie heute |
| **Wissenseintrag** | ein dauerhafter Gegenstand: Organisation, geänderte Vorschrift, Regelungsvorhaben, Thema | neu: `entries` – Art, Titel, **Kennung** aus vorhandener Quelle (`lobbyregister:R001234`, `vorschrift:EStG § 10a`, `dip-vorgang:329543`, `thema:altersvorsorge`) | Kennung ja; Titel änderbar mit Verlauf |
| **Aussage** | eine prüfbare Behauptung in einem Satz | neu: `claims` – Text, Art, Herkunft (Person oder Modelllauf), Fall, Zeitpunkt, Bearbeiterin; `ersetzt` verweist auf die korrigierte Vorgängerin | ja; Korrektur = neue Aussage |
| **Beleg** | Fundstelle in einem Original, die eine Aussage stützen, ihr widersprechen oder sie einordnen soll | neu: `evidence` – SHA-256 und Abruf-ID des Originals, ggf. Zeiger (Textfeld), Zitat, Byte- bzw. Textbereich, Seite, Extraktion (Werkzeug, Version, SHA-256 des Textes), Ergebnis der Zitatprüfung | ja; neue Prüfung = neue Zeile |
| **Prüfvermerk (Aussage)** | Entscheidung einer Person über eine Aussage | neu: `assessments` – Prüfstufe (Stützung, Bestätigung), Entscheidung, Begründung, Zeitpunkt, Bearbeiterin, `ersetzt` | nur anhängen; die jüngste je Person und Stufe gilt |
| **Beziehung** | nachvollziehbare Verbindung | neu: `links` – von/zu (Art + Kennung: Aussage, Wissenseintrag, Fall, Fallmitglied, Original, Vorschrift), Art der Beziehung, optional die Aussage, auf der sie beruht | nur anhängen; Aufheben = neue Zeile |
| **Artikel** | redaktioneller Text | neu: `articles` (Kurzname, Titel) und `article_versions` (Markdown-Text, SHA-256, Vorgängerversion, Autorin, Hilfsmittel, Zeitpunkt) | Versionen ja |
| **Artikelstatus** | Entwurf → fachliche Prüfung → freigegeben → veröffentlicht → zurückgezogen | neu: `article_events` je Version – Status, wer, wann, Begründung | nur anhängen |
| **Kommentar** | Anmerkung zu einer Stelle einer Artikelversion | neu: `comments` – Version, Absatz/Textbereich, Text, wer, wann, erledigt durch | nur anhängen |
| **Modelllauf** | Herkunft eines KI-Vorschlags | neu: `model_runs` – Anbieter, Modell, Version, Konfiguration (`ModelConfig.describe()`), extern ja/nein, SHA-256 der Eingaben und der Anweisung, Ergebnis ok/fehlgeschlagen | ja |
| **Veröffentlichung** | eine tatsächlich erzeugte öffentliche Ausgabe | neu: `publications` – Artikelversion, Ziel, Manifest-SHA-256, wer, wann; Rückzug als eigener Eintrag | ja |

### Arten von Aussagen

Die Art zeigt, was für eine Behauptung es ist, und hält damit Quelle, Quellenaussage,
KI-Interpretation und redaktionelle Bewertung auseinander:

| Art | Beispiel | Wer legt an |
| --- | --- | --- |
| **Registerangabe** (Selbstangabe) | „Der BVI gibt für 2025 Ausgaben von … an.“ | Person; später aus `graph`-Assertions |
| **Quellenaussage** (ein Dokument sagt) | „Der BVI fordert in seiner Stellungnahme vom …, den Kostendeckel zu streichen.“ | Person oder Modell |
| **Übereinstimmung** | „Die Forderung des BVI stand vor der Änderung von § … im Gesetzesbeschluss.“ | Person oder G2-Modell |
| **Einordnung** (redaktionelle Bewertung) | „Damit setzte sich die Fondsbranche in diesem Punkt durch.“ | nur Person; immer als Bewertung gekennzeichnet |
| **Hypothese** | Vermutung ohne verifizierten Beleg | Person oder Modell |

Textbefunde (Zustand einer Vorschrift, „zitiert“, „Wortlaut geteilt“) bleiben berechnet und werden
mit einer Beziehung auf den Verlaufsschlüssel referenziert, nicht als Aussage gespeichert.

### Status einer Aussage

Kein gemeinsamer „geprüft“-Stempel (ADR-064). Angezeigt werden drei getrennte Spalten:

1. **Zitat**: verifiziert (genau im Original / im extrahierten Text) · nicht gefunden · nicht geprüft.
   Automatisch, bei jedem Lesen wiederholbar.
2. **Stützung**: offen · bestätigt · korrigiert (verweist auf die neue Aussage) · verworfen ·
   unsicher. Nur durch eine Person, mit Begründung.
3. **Unabhängige Bestätigung**: offen · bestätigt durch genannte, unabhängige Quellen · keine. Nur
   durch eine Person; wiederholte oder abgeleitete Quellen zählen nicht.

„In einem Artikel verwendbar“ heißt: Zitat verifiziert **und** Stützung bestätigt **und** nicht
ersetzt oder zurückgezogen. Eine Aussage ohne verifiziertes Zitat bleibt Hypothese oder Einordnung
und wird so gezeigt.

### Wie die Anforderungen erfüllt werden

- **Nachvollziehbare Fundstellen:** Jeder Beleg nennt SHA-256 und Fundstelle; die Oberfläche öffnet
  das Original an dieser Stelle. Bei PDFs werden Seite, Textbereich und Extraktionsversion gespeichert,
  damit die Prüfung wiederholbar ist.
- **Widersprüche nebeneinander:** zwei Aussagen mit der Beziehung „widerspricht“, beide bleiben; der
  Wissenseintrag zeigt sie gemeinsam an. Abweichende Prüfvermerke zweier Personen bleiben beide sichtbar.
- **Unbestätigtes ist kein Wissen:** Vorschläge (Status „offen“) erscheinen nie in einer
  Artikelvorschau ohne Kennzeichnung und nie in einer Veröffentlichung.
- **Textübereinstimmung ist kein Einfluss:** Die Art „Übereinstimmung“ sagt per Definition nur
  „stand vor und passt“ (CONTEXT.md); „Einfluss“ kann nur eine Einordnung sein, und die
  Veröffentlichung zeigt die Art an.
- **Nachvollziehbarkeit bei Änderungen:** Aussagen, Belege, Prüfvermerke und Artikelversionen werden
  nie überschrieben. Ein neues Original (neuer Abruf, neue SHA-256) ändert keinen bestehenden Beleg;
  es kann eine neue Aussage begründen, die die alte ersetzt.
- **Aktualisierung ohne Belegverlust:** Eine Korrektur ist eine neue Aussage mit `ersetzt`; die alte
  bleibt mit ihren Belegen lesbar. Eine veröffentlichte Artikelversion bleibt in `publications`
  nachvollziehbar, auch wenn eine neue erscheint.
- **Rücknahme (ADR-040):** Wird ein Original gelöscht oder gesperrt, prüft ein `prune`-Schritt wie in
  `reports/store.py` die betroffenen Belege; Aussagen werden als „Beleg nicht mehr verfügbar“
  markiert, veröffentlichte Artikel als zu prüfen.

### Ein Wissenseintrag in mehreren Fällen

Innerhalb eines Arbeitsbereichs ist das sofort erfüllt: Ein Wissenseintrag „BVI“
(`lobbyregister:R…`) ist einmal gespeichert und über Beziehungen mit beliebig vielen Fällen,
Aussagen und Artikeln verbunden.

Heute liegt aber jeder Fall in einem eigenen Arbeitsbereich. Über Bereichsgrenzen hinweg schlage ich
für Schritt C die **öffentliche Wissensbibliothek nach ADR-064** vor: Eine Aussage über öffentliche
Quellen, deren Stützung bestätigt ist, kann redaktionell für die Bibliothek freigegeben werden. Die
Freigabe ist ein eigener, widerrufbarer Eintrag; in der Bibliothek (Speicherwurzel, öffentlicher
Bereich) liegt dann die Aussage mit Belegen, Prüfvermerken und Herkunftsangabe, nicht der Fall und
nicht seine privaten Notizen. Andere Fälle lesen die Bibliothek wie heute öffentliche Originale. Private
Aussagen werden nie automatisch öffentlich. Alternative für Fälle, die eng zusammengehören: mehrere
Fälle in einem Arbeitsbereich anlegen (ist heute schon möglich). Für den Prototyp genügt ein Bereich.

### Beispiel BVI

Stellungnahme des BVI (Original `S67`, Fallmitglied im Fall `altersvorsorge`) → Aussage A7
(Quellenaussage: „Der BVI fordert, …“) mit Beleg auf `S67` → Prüfvermerk „Stützung bestätigt“ →
Beziehung A7 *betrifft* Wissenseintrag `lobbyregister:R…` (BVI) und *betrifft* `vorschrift:…` →
Artikel „Finanzlobby und Altersvorsorge“ verwendet `[[A7]]`. Ein zweiter Fall, der dieselbe Aussage
nutzen will, liest sie nach Freigabe aus der Bibliothek; der BVI-Eintrag zeigt beide Fälle.

## 4. Lokale Weboberfläche

### Bedarf

Formulare (Aussage bestätigen, korrigieren, verwerfen; Artikel speichern; Status setzen),
Seiten mit Text daneben (Original und Aussage nebeneinander), stabile Links zum Teilen innerhalb der
eigenen Arbeit, Druckbarkeit, KERN-Gestaltung, ein Mensch auf einem Mac. Kein Echtzeit-Mehrbenutzer,
keine Diagramme, keine großen Datenmengen im Browser.

### Optionen

| Option | Für | Gegen | Urteil |
| --- | --- | --- | --- |
| **Python-Standardbibliothek** (`wsgiref`, kleiner Router, serverseitige Seiten, Formulare, wenig JavaScript) | keine neue Abhängigkeit; nutzt `comparison/pages.py` und KERN direkt; dieselben Speicher und Berechtigungsprüfungen wie die Kommandozeile; einfach zu testen (WSGI-Aufrufe ohne Netz) | Routing, Formularauswertung und Schutzmaßnahmen selbst schreiben (überschaubar: ein Modul) | **empfohlen** |
| Starlette/FastAPI + Jinja2 | bewährtes Routing, Vorlagen | 4–6 neue Abhängigkeiten, zweite Art, Seiten zu bauen, neben `pages.py` | Ausweg, falls die Standardbibliothek in B5/B6 nachweislich hemmt |
| Streamlit | schon einmal genutzt | eingefroren; führt das ganze Skript bei jeder Eingabe neu aus; schwach bei stabilen Links, Seiten nebeneinander und Formularen mit Begründung; großer Abhängigkeitsbaum | nein |
| Django | Verwaltung, Anmeldung | bringt eigenes ORM und Datenmodell neben den vorhandenen SQLite-Speichern; zu schwer für eine Person | nein |
| Angular / React | reiche Bedienung | Node-Werkzeugkette, eigene API-Schicht, doppelte Darstellung; KERN gibt es auch ohne | nein; nicht nötig |

### Empfehlung

- Befehl `open-intelligence redaktion --workspace <bereich>` startet einen Server auf
  `127.0.0.1` (zufälliger freier Port) und öffnet den Browser. Er läuft mit der Autorität der
  Bedienerin wie die Kommandozeile (`cli_common.operator_authority`); die Bearbeiterin für Prüfvermerke
  kommt aus der Konfiguration (`--actor`), nicht aus dem Browser.
- Schutz, weil eine lokale Oberfläche keine sichere Mehrbenutzeranwendung ist: Bindung nur an
  `127.0.0.1`; Prüfung von `Host` und `Origin` (gegen DNS-Rebinding und fremde Seiten); ein
  zufälliges Sitzungstoken in der Startadresse, danach als Cookie (`HttpOnly`, `SameSite=Strict`);
  CSRF-Token in jedem Formular; alle Ausgaben escaped (wie `pages._e`); keine Auslieferung von Dateien
  aus dem Speicherverzeichnis außer über die geprüften Lesewege; strenge `Content-Security-Policy`.
  Ausdrücklich **nicht** abgedeckt: andere Benutzer desselben Rechners, Betrieb im Netz.
- Seiten serverseitig mit KERN; JavaScript nur dort, wo es spürbar hilft (Original zur Belegstelle
  scrollen, Zitat markieren, Tastaturkürzel für bestätigen/verwerfen). Alles bleibt ohne JavaScript
  bedienbar.
- Die vorhandenen statischen Fallseiten (`case compare`) werden eingebunden, nicht nachgebaut.
- Mit dem ersten Oberflächen-PR wird der in `plan.md` zurückgestellte **Seitenbaukasten**
  (Kandidat 6: Escaping, Seitenrahmen, Links aus `comparison/pages.py` öffentlich machen) umgesetzt,
  weil jetzt neue Seiten entstehen.

### Ansichten des Prototyps

1. **Fälle**: Liste, Suche über Titel und Frage; je Fall Mitglieder mit Rolle, Fundweg, Status und
   Prüfvermerk, Links auf die vorhandenen Vergleichs- und Verlaufsseiten, Abdeckung (offene
   Vorschläge, fehlende Quellen).
2. **Aussagen prüfen**: links die Aussage mit Art, Herkunft (Person/Modell mit Laufangaben), Zitat und
   den drei Statusspalten; rechts der Text des Originals, an der Belegstelle geöffnet und markiert, mit
   Seite und SHA-256. Darunter: bestätigen, korrigieren (öffnet eine neue Aussage mit Vorbelegung),
   verwerfen, unsicher – jeweils mit Begründung. Eigene Aussage mit Beleg anlegen: Zitat im Original
   markieren oder einfügen, die Zitatprüfung läuft sofort.
3. **Artikel**: Markdown-Editor (Textfeld) mit Vorschau; Marken `[[A7]]`, `[[S16 > "…"]]` werden beim
   Speichern geprüft; Seitenleiste mit verwendbaren Aussagen; Kommentare je Absatz; Versionsliste mit
   Vergleich und „als neue Version wiederherstellen“; Statusknöpfe.
4. **Veröffentlichen**: Vorschau genau der Seite, die erzeugt wird, Liste der Ausschlüsse (interne
   Notizen, nicht freigegebene Aussagen, Volltexte ohne Weitergaberecht), dann „veröffentlichen“ in
   den Ausgabeordner.

Fälle per Sammellauf anlegen (Netz, API-Schlüssel) bleibt im Prototyp Kommandozeile; ein Formular
„Fall anlegen“ mit Titel, Frage und Anker kommt in Schritt C.

## 5. Umsetzungsplan

Jeder Schritt ist ein eigener PR gegen `main`, einzeln prüfbar, mit grüner Testsuite; kein Merge ohne
deine Freigabe. Netz- und Modellaufrufe in Tests sind gemockt; bezahlte KI-Aufrufe gibt es nicht.

| PR | Inhalt | Prüfbar durch | Hängt ab von |
| --- | --- | --- | --- |
| **B1** Begriffe und Entscheidung | ADR-068 „Wissensebene: Aussage, Beleg, Prüfvermerk, Artikel, Veröffentlichung“ (eine Seite, verweist auf ADR-001/002/021/045/046/062/064); neue Begriffe in `CONTEXT.md` (Aussage, Beleg, Wissenseintrag, Artikel, Veröffentlichung; Abgrenzung zu Freigabe/Weitergabe); `plan.md` mit dem neuen Ziel, G2/G3/Monitoring eingeordnet | Lesen; keine Codeänderung | Freigabe dieses Vorschlags |
| **B2** Wissensspeicher | `knowledge/store.py`: `wissen.sqlite3` mit `entries`, `claims`, `evidence`, `assessments`, `links`, `model_runs`; Beleg wird beim Anlegen mit `ai/evidence.Verifier` geprüft; Lesen der Originale nur über Bereich und Quellbedingungen. Befehle `knowledge claim add`, `knowledge assess`, `knowledge show`, `knowledge entry` | Unit-Tests: nur anhängen, Ersetzen, getrennte Prüfstufen, Zitat nicht gefunden → Hypothese, fremder Bereich nicht lesbar, fehlgeschlagener Modelllauf schreibt keine Aussage | B1 |
| **B3** Artikel | `article_versions`, `article_events`, `comments`; Parser aus `cases/report.py` wiederverwendet und um die Marke `[[A7]]` erweitert (unbekannte oder nicht verwendbare Aussage bricht mit Zeilenangabe ab); Befehle `article save/show/state/restore`; optional Import einer vorhandenen Markdown-Datei als Version 1 (Datei bleibt unverändert) | Unit-Tests: Statusfolge, Freigabe nur mit verwendbaren Aussagen, Wiederherstellen = neue Version, Kommentare nicht in der Ausgabe | B2 |
| **B4** Veröffentlichung | `knowledge/publish.py`: freigegebene Version → statische Seite(n) im KERN-Design in einen Ausgabeordner außerhalb des Speichers; Belegliste mit SHA-256, Quelle, Abrufdatum; Auszüge statt Volltext nach `Disclosure`; Manifest und Eintrag in `publications`; Rückzug erzeugt eine Rückzugsseite und einen Eintrag | Unit-Tests: ohne Freigabe kein Ergebnis, interne Notizen, Kommentare, offene Vorschläge und Modellrohtexte nie im Ausgabeordner, Lobbyregister-Volltext nie, Manifest stimmt mit Dateien überein | B3 |
| **B5** Oberfläche I: lesen und prüfen | Seitenbaukasten aus `comparison/pages.py`; WSGI-App mit Schutzmaßnahmen; Ansichten Fälle und Aussagen prüfen (inkl. eigene Aussage anlegen) | WSGI-Tests ohne Netz: Token, Host/Origin, CSRF, Escaping, Bereichstrennung; Prüfvermerk über Formular landet wie über die Kommandozeile | B2 |
| **B6** Oberfläche II: redigieren und veröffentlichen | Artikel-Editor, Kommentare, Versionen, Status, Veröffentlichungsvorschau und -knopf | WSGI-Tests; Veröffentlichung über die Oberfläche erzeugt dasselbe wie B4 | B3, B4, B5 |
| **B7** Abnahme am Fall Altersvorsorgereform | kein neuer Code außer Korrekturen: 5–10 sorgfältig gewählte Aussagen von Hand (oder aus einer Analyse in der Sitzung, gekennzeichnet) anlegen, prüfen, einen kurzen Artikel schreiben, freigeben, lokal veröffentlichen; Bericht im PR (Aussagen, Zitatquote, Prüfzeit, Auffälligkeiten) | Abnahmekriterien unten | B6 |

B2 und B5 lassen sich nach B1 teilweise parallel vorbereiten; B4 kann vor B5 fertig sein. Schritt C
(gemeinsame Einträge über Fälle, Suche und Navigation, KI-gestützte Redaktion mit G2, Monitoring-
Anschluss, Akteursübersicht G3, öffentliche Bibliothek, ggf. Mehrbenutzer) folgt erst nach der Abnahme.

## 6. Abnahmekriterien für den Prototyp (B7)

Am Fall `altersvorsorge` (Arbeitsbereich wie heute, DIP-Vorgang 329543):

1. **Durchgängig ohne Terminal** – außer dem Startbefehl: Fall öffnen, Mitglied ansehen, Aussage
   anlegen, prüfen, Artikel schreiben, freigeben, veröffentlichen, alles in der Oberfläche.
2. **Mindestens fünf Aussagen** aus mindestens drei Originalen (darunter eine Fassung und zwei
   Stellungnahmen verschiedener Akteure) und mindestens zwei Arten (z. B. Quellenaussage und
   Übereinstimmung). Jede hat einen Beleg mit verifiziertem Zitat und einen Prüfvermerk mit Begründung.
3. **Eine korrigierte und eine verworfene Aussage** sind dabei. Die korrigierte zeigt ihre Vorgängerin,
   die verworfene erscheint nirgends in der Veröffentlichung, bleibt aber mit Vermerk lesbar.
4. **Ein Widerspruch** zwischen zwei Aussagen ist angelegt und im Wissenseintrag sichtbar.
5. **Reproduzierbarkeit:** Für jede bestätigte Aussage findet ein unabhängiger Aufruf
   (`knowledge show --verify`) das Zitat erneut an derselben Stelle des Originals mit derselben
   SHA-256; bei PDFs mit derselben Extraktionsversion.
6. **Artikel mit Geschichte:** mindestens drei Versionen, ein Kommentar, eine Wiederherstellung;
   Statusfolge Entwurf → fachliche Prüfung → freigegeben → veröffentlicht, jeder Schritt mit wer,
   wann, warum.
7. **Freigabe wird erzwungen:** Ein Artikel mit einer offenen oder verworfenen Aussage lässt sich
   nicht freigeben; ohne Freigabe entsteht keine Seite.
8. **Veröffentlichte Seite**: statisches HTML, ohne Server lesbar, KERN-Design; jede Aussage mit
   Art und Beleg (Quelle, Datum, SHA-256, Link zur amtlichen Quelle oder zum Registereintrag);
   Stellungnahmen aus dem Lobbyregister nur als Auszug; keine internen Notizen, Kommentare, offenen
   Vorschläge, Bearbeiternamen außer der Autorin, keine Modellrohtexte. Ein automatischer Test prüft das
   am Ausgabeordner.
9. **Rückzug:** Die veröffentlichte Seite lässt sich zurückziehen; danach steht dort eine
   Rückzugsseite mit Datum, und die Veröffentlichung ist im Verlauf nachvollziehbar.
10. **Nichts Bestehendes verändert:** `cases.sqlite3` des Falls, die Ordner `ansicht*`, `paket-*` und
    `berichte/` sind nach dem Ablauf byteidentisch (Prüfsummen vorher/nachher im PR); die Testsuite
    ist grün; nichts aus dem Datenordner liegt im Git-Repository.
11. **Nutzen gemessen:** Prüfzeit je Aussage und Anzahl der Korrekturen stehen im PR-Bericht (Ziel
    nach `plan.md`: Nutzen für die prüfende Person, nicht Anzahl der Objekte).

## Offene Fragen an dich

1. **Bereichszuschnitt:** Sollen künftige zusammengehörige Fälle (etwa alle Finanzgesetze) in einem
   Arbeitsbereich liegen, oder bleibt es bei einem Bereich je Fall und Gemeinsames läuft über die
   öffentliche Bibliothek (Empfehlung)?
2. **Rechtliche Prüfung vor öffentlicher Veröffentlichung:** `plan.md` verlangt sie für
   personenbezogene Daten und Registerinhalte. Der Prototyp veröffentlicht nur lokal; vor dem ersten
   öffentlichen Upload (Cloudflare) braucht es Monitoring-Schritt 4 und deine Entscheidung.
3. **Name des Befehls und der Oberfläche:** Vorschlag „Redaktion“ (`open-intelligence redaktion`).

# Architektur- und Codeaudit II: Open Intelligence nach C2.3

| | |
|---|---|
| Geprüfter Stand | `main`, Commit `e29a6c69ac0509c80d2bbab4af0bdd99b62a6966` vom 28.11.2026 (nach dem Merge von C2.3) |
| Durchgeführt | 28.11.2026, vor Beginn von C2.4 |
| Vergleichsgrundlage | Audit vom 25.11.2026 vor C1.1 (Commit `f7c3067`) |
| Art | reine Analyse: kein Produktivcode und kein bestehender Test wurde geändert |
| Neu im Repository | dieser Bericht, der [Korrekturplan](korrekturplan-vor-c2-4.md) und drei Skripte unter `scripts/audit/` (Messung, Kennzahlen, Nachstellungen) |
| Fassung | 2, 28.11.2026: nach der unabhängigen Nachprüfung überarbeitet (siehe unten) |

**Änderungen in Fassung 2.** Nach der unabhängigen Nachprüfung, die die Ursachen von B-01 bis B-07 im Code
nachvollzogen hat:

- B-06 und B-07 sind von P2 auf P1 angehoben (unwiderrufliche Weitergabe geschützter Inhalte möglich).
- Jeder Befund hat eine Art (Fehler, Abweichung, Messbefund, Risiko, geplante Erweiterung) und genau einen
  Korrekturschritt oder späteren Entwicklungsschritt (Abschnitt 8).
- Zwei Befunde sind neu: B-29 (Bereinigung ändert historische Fassungen ohne Vermerk) und B-30 (bekannte
  Schwachstellen in optionalen Abhängigkeiten).
- Die vollständige Bestandsaufnahme der Ausgabewege steht in Anhang D, die Abfrage bekannter Schwachstellen
  in Anhang E. Die Diagramme sind gerendert und durchgesehen; Diagramm 4.1 ist berichtigt.
- Abschnitt 10 verweist auf den verbindlichen Korrekturplan mit den Umsetzungsaufträgen K0 bis K4.
- Nach der Architekturfreigabe vom 28.11.: Anhang D um die Verantwortungsgrenzen und Anhang E um Schwere,
  Erreichbarkeit und alle Kennungen ergänzt; ADR-079 und ADR-080 sind am 28.11. mit Auflagen angenommen, aber nicht umgesetzt.
- Die Noten in Abschnitt 12 sind als Einschätzungen gekennzeichnet, nicht als Messergebnisse.

**Vorgehen.** Ich habe den Code aller aktiven Pakete, die Datenbankschemata, die Tests, die Workflows und
die Architekturentscheidungen geprüft, in acht Teilprüfungen (Web-Sicherheit, Isolation und Wege nach außen,
Transaktionen, Vergleich mit dem Voraudit, Architekturentscheidungen und toter Code, Tests und CI,
Vorbereitung auf lokale KI, Redaktion und Betrieb). Aussagen der Dokumentation habe ich nicht übernommen,
sondern am Code geprüft. Für die Befunde gilt: Jeder P1-Befund ist mit einem Skript nachgestellt oder
gemessen; jeder P2-Befund ist am Code nachgeprüft, die meisten zusätzlich nachgestellt; bei P3-Befunden
steht dabei, wenn sie nur aus einer Teilprüfung stammen. Messwerte sind gemessen, Hochrechnungen als solche
gekennzeichnet.

**Inhalt**

1. [Zusammenfassung für den Eigentümer](#1-zusammenfassung-für-den-eigentümer)
2. [Tatsächliche Architektur](#2-tatsächliche-architektur)
3. [Vergleich mit dem Audit vom 25.11.2026](#3-vergleich-mit-dem-audit-vom-25112026)
4. [Architektur- und Datenflussdiagramme](#4-architektur--und-datenflussdiagramme)
5. [Sicherheitsbewertung](#5-sicherheitsbewertung)
6. [Performance-Messungen](#6-performance-messungen)
7. [Code- und Testkennzahlen](#7-code--und-testkennzahlen)
8. [Priorisierte Befunde](#8-priorisierte-befunde)
9. [Bewertung der technischen Schulden](#9-bewertung-der-technischen-schulden)
10. [Konkreter Maßnahmenplan](#10-konkreter-maßnahmenplan)
11. [Verbleibende Risiken](#11-verbleibende-risiken)
12. [Empfehlung zur Freigabe von C2.4](#12-empfehlung-zur-freigabe-von-c24)

Anhänge: [A Messskripte und Messbedingungen](#anhang-a-messskripte-und-messbedingungen) ·
[B Transaktionsgrenzen und Sperren](#anhang-b-transaktionsgrenzen-und-sperren) ·
[C Zusicherungen und Tests](#anhang-c-zusicherungen-und-die-tests-die-sie-belegen) ·
[D Wege aus einem Arbeitsbereich](#anhang-d-bestandsaufnahme-aller-wege-aus-einem-arbeitsbereich) ·
[E Bekannte Schwachstellen](#anhang-e-bekannte-schwachstellen-der-abhängigkeiten-abfrage-vom-28112026)

## 1. Zusammenfassung für den Eigentümer

**Gesamturteil** (Einschätzung, gestützt auf die Befunde und Tests). Der fachliche Kern hält, was er
verspricht: Zitate werden am
gespeicherten Original geprüft, nichts wird ohne die Entscheidung einer Person verwendbar, Sperren,
Widerrufe und Schutzstufen wirken bei jedem Lesen, und Freigaben sind an Fassung, Zweck und Prüfsummen
gebunden. Es gibt keinen kritischen Sicherheitsfehler und keine überflüssige Infrastruktur. Das System hat
aber zwei Schwächen, die vor dem nächsten Schritt behoben sein sollten: An den **Rändern** gelten drei
zugesicherte Eigenschaften nicht vollständig, und die **Laufzeit** wächst mit dem gesamten Bestand eines
Arbeitsbereichs so stark, dass schon mittlere Datenmengen die Redaktion lahmlegen.

**Die wichtigsten Befunde** (Priorität P1; alle nachgestellt oder gemessen):

1. **Wege nach außen prüfen die Schutzstufe nicht.** Fallpaket, Vergleichsseiten, Kopie eines Originals,
   FtM-Export und weitere Ausgaben (Anhang D) entstehen auch aus einem Arbeitsbereich ohne oder mit
   unbekannter Schutzstufe. Der Artikelexport verweigert in derselben Lage. Ein interner Upload, den der
   Artikelexport ablehnt, geht im Fallpaket in Ausschnitten mit (B-01).
2. **Eine unterbrochene Löschung lässt den vollen Text liegen** und gilt trotzdem als abgeschlossen (B-02).
3. **Gelöschter Wortlaut bleibt in sieben Freitextfeldern stehen**, etwa in Artikeltiteln, Freigabezwecken
   und Vermerken von Sammlungen (B-03).
4. **Jede Statusprüfung liest alle Originale des Bereichs.** Mit 10.000 Dokumenten dauert sie zwanzigmal so
   lange wie mit 100 (B-04).
5. **Die Kosten jeder Seite wachsen mit allen Aussagen des Bereichs.** Die Übersicht braucht bei 500
   Aussagen rund 8 Sekunden, bei 5.000 Aussagen und 100 Artikeln über 4 Minuten. Über 80 % der
   Datenbankabfragen einer Seite sind exakte Wiederholungen; für die häufigste Abfrage fehlt ein Index (B-05).
6. **Der installierte, eingefrorene Modellweg übergeht Sperren**; der Text eines gesperrten Originals kann an
   einen externen Anbieter gehen (B-06).
7. **Ein als vertrauenswürdig eingetragener Modellendpunkt hebt jede Schutzstufe auf**, auch
   `keine_externe_ki`; das System kann „lokal“ nicht von „entfernt“ unterscheiden (B-07).

**Was gut ist.** Unbekannte Schutzstufe schließt, die Stufe vererbt sich entlang der ganzen Kette bis zur
Sammlung, Teilungen werden nie kopiert, die Redaktion ist von außen nicht erreichbar und frei von Skripten,
Exportseiten maskieren feindliche Inhalte, die Abhängigkeiten sind wenige und festgelegt, alles läuft ohne
Netz. 1.971 Testfälle belegen fast alle Zusicherungen, auch Wettläufe und Abbrüche. Die Korrekturen des
Voraudits halten. SQLite ist nicht die Grenze: Die gemessenen Kosten entstehen im Zugriffsmuster, nicht in
der Datenbank.

**Empfehlung.** C2.4 noch nicht freigeben. Vorher die Korrekturschritte aus dem
[Korrekturplan](korrekturplan-vor-c2-4.md), jeweils mit eigener Prüfung:

| Schritt | Inhalt | P1-Befunde |
|---|---|---|
| K0 | Erreichbare Schwachstelle in Pillow (über Docling) beheben. **Abgeschlossen** (PR #186, Merge-Commit `d519440`) | – (B-30, P2) |
| K1 | Schutzgrenzen und Modellverarbeitung: eine Prüfstelle, die alle Schutzinformationen selbst ermittelt, für jeden Weg nach außen und jeden Modellaufruf | B-01, B-06, B-07 |
| K2 | Löschung und Wiederanlauf: vollständige Löschkette, Schema-Vertrag für Textspalten, nachvollziehbare Bereinigung | B-02, B-03 |
| K3a | Performance ohne Änderung der Transaktionsgrenzen: Index statt Volltabelle, Mengenabfragen, Pagination, Grenzen für Musterprüfungen | B-04, B-05 |
| K3b | vorgangsbezogener Lesestand; erst nach gesonderter Architekturfreigabe | – |
| K4 | Abnahme: Regressionstests aus allen Nachstellungen, Messung vorher und nachher, Abhängigkeiten, Dokumentation | – |

Danach steht C2.4 aus Sicht dieses Audits nichts entgegen. Nicht empfohlen werden PostgreSQL, eine neue
Schicht, ein neues Frontend, dauerhafte Caches für Berechtigungen oder zusätzliche Sperren; die Messungen
geben dafür keinen Anlass (Abschnitt 10).

**Einschätzung** (1 bis 10; eine begründete Einschätzung, kein Messergebnis; Begründungen in Abschnitt 12):

| Architektur | Sicherheit | Datenintegrität | Reproduzierbarkeit | Wartbarkeit | Performance | Skalierbarkeit | Tests | Betrieb | Erweiterbarkeit |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6 | 6 | 7 | 8 | 5 | 3 | 3 | 7 | 5 | 6 |

**Grenzen dieses Audits.** Gemessen wurde auf einer virtuellen Maschine, nicht auf dem Zielgerät; die
Anweisungszahlen sind übertragbar, die Zeiten nicht. Der große Datensatz (50.000 Aussagen) ließ sich mit dem
heutigen Code nicht aufbauen. Der Bericht des Voraudits lag nicht als Datei vor und wurde aus Pull Requests,
Plan und dem damaligen Commit rekonstruiert; einen gesonderten Bericht habe ich weder im Repository noch
in Issues, Pull Requests oder ihren Kommentaren gefunden. Ob die bekannten Schwachstellen der optionalen
Abhängigkeiten hier ausnutzbar sind, ist nicht geprüft.

**Hinweis zur Unabhängigkeit.** Dieses Audit hat dieselbe KI-gestützte Arbeitsumgebung durchgeführt, die
C2.2 und C2.3 umgesetzt hat. Vier Befunde betreffen auch Code aus diesen Schritten (die Sammlungsspalten in
B-03 sowie der Anteil der Sammlungen an B-05, B-09 und B-18). Die P1-Befunde lassen sich mit
`scripts/audit/reproduce.py` und `scripts/audit/measure.py` unabhängig nachprüfen.

## 2. Tatsächliche Architektur

Dieser Abschnitt beschreibt, was der Code auf `e29a6c6` tut, nicht was die Dokumentation sagt. Abweichungen
von der Dokumentation stehen bei den Befunden (Abschnitt 8).

### 2.1 Bausteine

Ein Python-Paket (`src/open_intelligence`, 127 Dateien, 35.076 Zeilen), zwei Zugangswege, ein Verzeichnis als
Speicher. Es gibt keinen Serverdienst, keine Hintergrunddienste und keine Datenbank außerhalb des
Speicherverzeichnisses.

| Paket | Zeilen | Aufgabe | Stand |
|---|---:|---|---|
| `knowledge` | 8.150 | Wissensspeicher (Aussagen, Belege, Belegstände, Prüfvermerke, Teilungen, Grundlagen), Artikel, Sammlungen, Export, Recherche, Bibliothek | aktiv, Kern |
| `acquisition` | 5.288 | Connectoren (DIP, Lobbyregister, LDA, FARA, GLEIF, Rechtsprechung …), Importkern, Löschen mit Journal | aktiv |
| `comparison` | 3.377 | Textvergleich Stellungnahme ↔ Gesetzestext, Vergleichsseiten, Seitengerüst und KERN-Dateien | aktiv |
| `cases` | 3.238 | Fälle, Fallmitglieder, Fallpaket, Abdeckung, Bericht aus Markdown | aktiv |
| `redaktion` | 2.710 | Web-Oberfläche (Starlette, Jinja2), 49 POST-Routen, Hintergrundaufträge als Threads | aktiv |
| `documents` | 2.431 | Textgewinnung, Dokumentindex (FTS, Einbettungen), Zitatmuster | aktiv |
| `data` | 1.844 | Originalspeicher, Arbeitsbereiche (`ScopeContext`), Schutzstufe und `authorize`, Sperren, Freigaben | aktiv, Fundament |
| `graph`, `analysis` | 1.512 | Entitätsspeicher, FtM-Export, SEC-Rollen | ohne aktiven Nutzer |
| `ai` | 1.775 | Modelladapter, `analyze-original`, Textaufbereitung, Byte-Belege | `analyze-original` eingefroren; `ai/document.py` und `ai/evidence.py` werden von aktiven Modulen genutzt |
| `reports`, `review`, `evaluation` | 4.466 | Berichtspipeline, Goldstandard, Prüfoberfläche, Auswertung | eingefroren (`docs/eingefroren.md`), aber installiert und aufrufbar |
| `core`, Wurzel | 285 | `Operation`, Quellregeln, `cli_common`, TLS, Logging | aktiv |

Eingefroren sind 18 Quelldateien mit 5.159 Zeilen (15 % des Codes) und 12 Testdateien mit 5.051 Zeilen.

### 2.2 Speicher auf der Platte

Jeder Bereich (öffentlicher Bereich und jeder Arbeitsbereich) hat ein eigenes Verzeichnis mit eigenen
Dateien. Es gibt keine Datenbank, die mehrere Bereiche enthält.

| Datei | Inhalt | Eigentümer im Code |
|---|---|---|
| `index.sqlite3`, `objects/aa/bb/<sha>` | Originale mit SHA-256, Abrufe, Quellregeln | `data/original_store.py` |
| `documents.sqlite3` | Abschnitte, Volltextindex (FTS5), Einbettungen | `documents/index.py` |
| `wissen.sqlite3` (Schema 13, 32 Tabellen, 142 Trigger) | Aussagen, Belege, Belegstände, Prüfvermerke, Sperren, Themen, Artikel, Passagen, Freigaben, Exporte, Teilungen, Grundlagen, Sammlungen | `knowledge/store.py`, mitbenutzt von `articles.py`, `collections.py`, `export.py` |
| `wissen/texte/<sha>.txt` | Textfassungen der Originale | `knowledge/store.py` |
| `aussagenindex.sqlite3` | abgeleiteter Suchindex der verwendbaren Aussagen | `knowledge/claim_index.py` |
| `cases.sqlite3` | Fälle, Mitglieder, Entfernungsvermerke, Paketfreigaben | `cases/store.py` |
| `graph.sqlite3` | Entitäten und Beziehungen | `graph/store.py` |
| `workspace.json` | Kennung, Zweck, Schutzstufe mit Verlauf | `data/scope.py` |
| `research_releases/*.json` (Speicherwurzel) | Recherchefreigaben über Bereiche | `data/releases.py` |
| `deletions/<rid>.json`, `.deletion.lock` | Löschjournal, Löschsperre | `acquisition/deletion.py`, `data/scope.py` |

Lesen über Bereichsgrenzen geschieht nur an drei Stellen und immer schreibgeschützt: Sperren des öffentlichen
Bereichs (`data/blocks.py`), an einen Bereich adressierte Teilungen (`data/shares.py`,
`knowledge/shared.py`) und die Recherche über freigegebene Bereiche (`knowledge/research.py`). Kopiert wird
dabei nichts: Eine geteilte Aussage wird bei jedem Lesen aus dem Quellbereich neu gelesen und neu geprüft.

### 2.3 Zugangswege

- **Kommandozeile** (`open-intelligence …`): `originals`, `documents`, `case`, `compare`, `knowledge`
  (mit `claim`, `article`, `collection`, `share`, `basis`, `research`), `graph`, `redaktion`, dazu die
  eingefrorenen Befehle `analyze-original`, `report`, `review`, `gold`. Der Vertrag ist in
  `tests/cli_contract.json` festgehalten.
- **Redaktion**: ein Starlette-Prozess, gebunden an `127.0.0.1`, mit Starttoken, Sitzungscookie
  (`HttpOnly`, `SameSite=Strict`), CSRF-Prüfung für jede Anfrage außer GET und HEAD und einer
  Content-Security-Policy ohne Skripte. Jede Anfrage baut Bereich und Autorität neu auf
  (`redaktion/app.py:_stores`). Es gibt kein JavaScript; Fortschrittsseiten laden sich per HTML-Refresh neu.

Beide Wege sind überwiegend dünne Adapter über `KnowledgeStore`, `Articles`, `Collections`, `Exporter` und
den Importkern. Die Ausnahmen stehen in B-16 und B-25.

### 2.4 Abhängigkeiten im Kern der Wissensebene

So hängen die Module zusammen, nach denen der Auftrag ausdrücklich fragt:

- `KnowledgeStore(ctx, authority)` besitzt `wissen.sqlite3`. Jeder Hilfsaufruf öffnet über `_db()` eine
  **neue** SQLite-Verbindung, setzt zwei bis drei PRAGMAs und liest die Schemaversion; `_transaction()` ist
  `_db()` plus `BEGIN IMMEDIATE`.
- `Articles(knowledge)` hält den Wissensspeicher als `self.k` und greift 29-mal auf dessen private Namen zu
  (`_db` 12, `_transaction` 8, `_basis_now` 3, `_status_now` 2, `_sweep`, `_hidden_evidence`, `_block`).
- `Exporter(articles)` nutzt private Namen von `Articles` (`_raw_version`, `_shown`), des Wissensspeichers
  (`_permission`, `_basis_now`, `_transaction`) und von `shared` (`_standing`).
- `Collections(articles)` nutzt private Namen von `Articles` (`_raw_version` 5-mal, `_changed_since`,
  `_valid_reviews`), des Wissensspeichers (`_transaction` 5, `_db` 5) und des Exporters (`_final_check`,
  `_described`, `_affected`).
- `knowledge/shared.py` liest Teilungen live aus dem Quellbereich und entscheidet deren Stand (`standing`)
  und Wortlaut (`wording`); Grundlagen (`claim_bases`, `basis_releases`) liegen im Wissensspeicher.
- `data/protection.py:authorize` entscheidet über Wege nach außen; `data/scope.py` liefert Schutzstufe,
  lesbare Speicher und Sperren.

**Bewertung in den Begriffen der Architekturprüfung.** Gegenüber den Adaptern ist der Wissensspeicher ein
*tiefes* Modul: Kommandozeile und Redaktion rufen wenige Methoden auf und erhalten fertige Entscheidungen.
Gegenüber seinen Nachbarn `Articles`, `Collections` und `Exporter` hat er dagegen keine Schnittstelle: Die
Nachbarn arbeiten mit seinen privaten Hilfsfunktionen und seinen Tabellen. Die tatsächliche *Naht* zwischen
diesen vier Modulen ist deshalb das SQLite-Schema, nicht eine Schnittstelle. Zwei Folgen sind messbar:

1. **Keine Lokalität für „eine Lesung“.** Weil jeder Helfer seine eigene Verbindung öffnet und seinen
   eigenen Teil neu liest, kann kein Modul einen Vorgang als eine zusammenhängende Lesung ausführen. Eine
   Seite der Redaktion führt dadurch zehntausende Anweisungen aus, von denen über 80 % exakte
   Wiederholungen sind (Abschnitt 6).
2. **Schlussprüfungen laufen als verstreutes Wiederlesen unter der Schreibsperre**, mit neuen Verbindungen
   und Lesezugriffen auf andere Bereiche (B-09).

Der Löschtest fällt für die vier Module unterschiedlich aus. `Collections` (549 Zeilen) verbirgt Fassungen,
Freigabe, Rücknahme und Export einer Sammlung hinter neun Methoden: Würde man es löschen, erschiene diese
Komplexität bei zwei Aufrufern wieder; es verdient seinen Platz. `redaktion/messages.py` besteht den Test
nicht gut: Seine Schnittstelle ist der englische Wortlaut jeder Fehlermeldung des Fachcodes (167
Regex-Muster), also so umfangreich wie seine Implementierung (B-23).

### 2.5 Was die Architektur heute zusichert

Diese Eigenschaften sind im Code durchgesetzt und durch Tests belegt (Zuordnung in Anhang C):

- Originale mit SHA-256; Zitate werden bei jeder Verwendung gegen die gespeicherte Textfassung geprüft.
- Verwendbar ist eine Aussage nur mit aktivem, geprüftem Beleg und, außer bei wörtlichen Aussagen, mit dem
  Prüfvermerk einer Person für den aktuellen Belegstand.
- Sperren und Löschungen wirken bei jedem Lesen; unlesbare Sperrdaten schließen (fail-closed).
- Teilungen werden live gelesen; ein Widerruf wirkt beim nächsten Lesen; fremder Wortlaut wird nicht kopiert.
- Schutzstufe und strengste Stufe werden entlang Teilung → Grundlage → Artikel → Sammlung vererbt.
- Freigaben sind an Fassung, Zweck und SHA-256 gebunden und werden beim Export unter der Schreibsperre
  erneut geprüft.
- Kennungen (`uid`) und Schlüssel sind per Trigger gegen Ersetzen geschützt.

Nicht zugesichert, obwohl die Dokumentation es teilweise so formuliert: dass **jeder** Weg nach außen die
Schutzstufe prüft (B-01), dass eine Löschung **alle** Freitexte und nach einem Abbruch **alle** Dateien
erreicht (B-02, B-03), und dass „lokal“ bei Modellaufrufen technisch geprüft wird (B-07).

### 2.6 Provenienz und Bindung entlang der Kette

| Glied | Woran es gebunden ist | Was bei einer Änderung geschieht | Lücke |
|---|---|---|---|
| Quelle (Original) | Bytes mit SHA-256, Abruf mit Anbieter, Adresse, Zeitpunkt, Quellregeln; Schutzstufe beim Import | `originals verify` prüft die Bytes; Sperre oder Löschung wirkt bei jedem Lesen | – |
| Textfassung | SHA-256 des Textes, Original, Werkzeug und Version, Art der Fassung | ein Zitat bleibt in seiner Textfassung nachprüfbar; für HTML-Originale wird zusätzlich gegen den heutigen Text geprüft | Textdatei kann eine Löschung überleben (B-02) |
| Beleg | Zitat, Textfassung, Fundstelle, Prüfmethode, Ergebnis und Zeitpunkt jeder Prüfung | entzogener oder gesperrter Beleg ist nicht mehr aktiv | – |
| Belegstand | Digest über die aktiven Belege einer Aussage | jede Änderung ergibt einen neuen Stand; Prüfvermerke gelten nur für ihren Stand | – |
| Aussage | Text, Wiedergabeart, Herkunft (Person oder Modell), Korrekturkette, dauerhafte Kennung | eine Korrektur ersetzt nicht, sie folgt nach und erbt Grundlagen und Stufe | Änderbarkeit nur durch das Fachmodul verhindert, nicht per Trigger (B-24) |
| Teilung | Aussage, Belegstand, Zielbereich, Zweck, Schutzstufe der Quelle | Widerruf, neuer Belegstand oder strengere Stufe beenden sie beim nächsten Lesen | – |
| Grundlage | Teilung und deren Belegstand, vermerkte Stufe | endet die Teilung, braucht die Aussage eine Entscheidung, die an den Belegstand gebunden ist | – |
| Passage | Prüfsummen von Text und Kontext, zitierte Aussagen und Teilungen | eine Passagenprüfung gilt nur für unveränderten Text, Kontext, Belegstände und Grundlagen | – |
| Artikelfassung | SHA-256 des Textes; Freigabe an Fassung und Zweck gebunden | neue Fassung braucht neue Prüfung und Freigabe | Titel nicht von der Löschung erfasst (B-03) |
| Sammlungsfassung | Reihenfolge, Fassung und SHA-256 jedes Teils; Freigabe an all das und einen Zweck gebunden | eine spätere Artikelfassung ändert nichts; ein betroffener Teil macht die Sammlung betroffen | Titel und Vermerke nicht von der Löschung erfasst (B-03) |
| Export | Manifest mit SHA-256 jeder Datei, Belegständen, Schutzstufe; Prüfsumme des Manifests | jede Lesung prüft Dateien und Stände erneut und meldet den Export als betroffen | absoluter Pfad (B-12); Fallpaket ohne diese Prüfungen (B-01) |
| Modelllauf | Anbieter, Modell, Konfiguration, Prüfsumme der Anweisung, Ergebnis | – | Protokoll unvollständig (B-21) |

„Wer“ ist in allen Gliedern der Name, den die Bedienperson beim Start angibt. Eine Anmeldung gibt es nicht;
die Nachvollziehbarkeit von Freigaben, Änderungen und Widerrufen ist deshalb bis Schritt E eine
Selbstauskunft.

### 2.7 Tragfähigkeit für die nächsten Schritte

| Schritt | Was schon trägt | Was fehlt |
|---|---|---|
| C2.4 Lokale KI | Vorschläge sind im Schema von geprüftem Wissen getrennt; ein Modell kann nichts Wörtliches anlegen und nichts ersetzen; die Stufe wird vererbt | eine Prüfstelle vor jedem Senden; „lokal“ als prüfbare Eigenschaft; vollständiges Protokoll; Abbruch und Zeitgrenze für Aufträge (B-06, B-07, B-21); Laufzeit bei vielen Aussagen (B-05) |
| D Serverfähigkeit, Migration | Schema-Migrationen in einer Transaktion; Löschjournal; getrennte Speicher je Bereich; dauerhafte Kennungen | konsistenter Lesestand über Speicher; Muster „Datei plus Zeile“; Sicherungsformat; relative Exportpfade (B-09, B-12, B-14, B-25) |
| E Mandanten, Rollen | Kontext und Autorität je Anfrage; Operationen als Berechtigungen; keine Sitzung über Bereiche | zwei Fachmodule bauen ihre Autorität selbst; Freigabeverwaltung prüft nur im Adapter (B-16); Namen statt Identitäten |
| F Netzbetrieb, Denkgut | versionierte Exportformate, dauerhafte Kennungen, Prüfsummen, Lizenzdateien im Export; `authorize` lehnt Veröffentlichung auf jeder Stufe ab | ein Exportschreiber statt dreier (K7); ein Seitengerüst (K6); Trennung öffentlicher und interner Felder im Manifest (interne Laufnummern, Fallname, Werkzeug); Härtung (B-26) |
| R Rechercheplaner | das Konzept sieht keine zweite Wissensbasis vor; Connectoren speichern über den vorhandenen Weg | Netzzugriffe fragen `authorize` nicht; die Stufe `rein_lokal` gibt es nicht (ADR-075 angenommen, nicht umgesetzt); der Modulname `knowledge/research.py` ist schon für die bereichsübergreifende Suche vergeben |

Für die Redaktion als spätere Grundlage der Denkgut-Plattform gilt: Sie braucht keine neue
Frontend-Architektur. Kein Befund dieses Audits hat seine Ursache in Jinja2, im Verzicht auf JavaScript oder
im Aufbau der Handler; die Mängel der Oberfläche (B-17, B-18, B-23) sind mit den vorhandenen Mitteln
behebbar.

## 3. Vergleich mit dem Audit vom 25.11.2026

**Vergleichsgrundlage.** Der Bericht des Audits vom 25.11.2026 liegt nicht als Datei im Repository. Ich habe
ihn aus drei Quellen rekonstruiert: den Pull Requests 164 und 165, dem Abschnitt „Architekturentscheidungen
aus dem Audit vom 25.11.2026“ in `docs/plan.md` und dem damals geprüften Commit `f7c3067`, auf dem ich
dieselben Kennzahlen mit demselben Skript neu berechnet habe. Wo der damalige Bericht mehr enthielt, als
diese Quellen wiedergeben, fehlt es hier. In der Nachprüfung vom 28.11. habe ich erneut gesucht: im
Repository einschließlich aller Zweige und der Git-Geschichte, in Issues, Pull Requests und deren
Kommentaren, in der Sitzungsgeschichte (sie beginnt am 26.11.). Ein Bericht vom 25.11. fand sich nicht. Liegt
er beim Eigentümer vor, sollte er nachgereicht und dieser Abschnitt damit abgeglichen werden.

### 3.1 Stand der damaligen Punkte

| Punkt | Damals vereinbart | Stand heute | Beleg |
|---|---|---|---|
| K1 | ein Importkern für alle Dateiimporte | **behoben, hält** | `acquisition/imports.py:import_original`; Kommandozeile und Redaktion sind Adapter |
| K2 | ein Modul für Text und Zitatsuche | **behoben, hält** | jede Zitatsuche nutzt `documents/source_text.py:quote_pattern` |
| K3 | Regeln im Fachmodul, nicht im Adapter | **behoben, seither aufgeweicht** | die damaligen Regeln halten; neu im Adapter oder am Adapter vorbei: B-16, B-25 |
| K4 | Speicherzugriffe nur über die Speicherklassen | **behoben, seither aufgeweicht** | neue direkte Pfade und SQL in `acquisition/deletion.py:186–190`, `knowledge/shared.py:79, 172` |
| K5 | ein Connector-Interface | offen wie geplant | 11 Connector-Klassen, 10 eigene Policy-Funktionen; seit `f7c3067` kein Connector geändert |
| K6 | ein Seitengerüst (vor F) | **offen, dringlicher** | 7 Module bauen HTML von Hand; ein Sammlungsexport mischt seit C2.3 zwei Gerüste (B-23) |
| K7 | ein Manifest-Modul (vor F) | **offen, dringlicher** | drei Exportschreiber statt zwei, rund 45 doppelte Zeilen (B-14) |
| K8a/b | Experimente archivieren | **behoben, hält** | Commit `e0553a5`, `archive/*`-Tags |
| K8c | Gold-, Prüf- und Evaluationsstrang nach C1 neu bewerten | **fällig, nicht erfolgt** | C1 ist abgeschlossen; `docs/plan.md:181` (B-22) |
| K9 | Fallmitgliedschaft hat eine Quelle | **behoben, hält** | ein `INSERT INTO members`, ein `INSERT INTO links` |
| D8 | Vertrag der Kommandozeile | **behoben, hält** | `tests/cli_contract.json`, `tests/test_cli_contract.py` |
| #163 | Löschen bereinigt abgeleitete Speicher | **behoben, mit zwei Lücken** | B-02, B-03 |
| Grundsatz | keine Vorabinfrastruktur, keine Service-Schicht | **hält** | keine Repository- oder Service-Schicht, keine neue Abhängigkeit, kein neuer Dienst |

Zusammengefasst: Von den Korrekturen des Voraudits hält alles, was damals umgesetzt wurde. Die zwei
zurückgestellten Vereinfachungen K6 und K7 sind durch C2.3 dringlicher geworden, weil jeweils eine weitere
Kopie hinzugekommen ist. Zwei Grundsätze („eine Fachlogik für alle Zugangswege“, „Speicher nur über die
Speicherklassen“) sind seit dem Voraudit an einzelnen Stellen wieder durchbrochen worden.

### 3.2 Entwicklung der Kennzahlen

Beide Spalten sind mit `scripts/audit/metrics.py` gemessen, die linke auf einem Auszug von `f7c3067`.

| Kennzahl | `f7c3067` (25.11.) | `e29a6c6` (28.11.) | Änderung |
|---|---:|---:|---:|
| Quelldateien | 108 | 127 | +19 |
| Quellzeilen | 27.516 | 35.076 | +27 % |
| davon `knowledge` | 4.068 | 8.150 | +100 % |
| davon `redaktion` | 1.466 | 2.710 | +85 % |
| Funktionen | 1.354 | 1.703 | +26 % |
| Funktionen mit zyklomatischer Komplexität über 15 | 146 | 180 | +34 |
| Funktionen mit Komplexität über 25 | 53 | 61 | +8 |
| Funktionen über 60 Zeilen | 46 | 53 | +7 |
| Zugriffe auf private Namen anderer Module | 72 in 12 Modulen | 107 in 15 Modulen | +49 % |
| `from … import _name` | 17 | 50 | +33 |
| Exakte Duplikate (Fenster von 8 Zeilen) | 54 Zeilen | 54 Zeilen | 0 |
| Gesperrte Pakete in `uv.lock` | 117 | 117 | 0 |
| Testdateien | 55 | 72 | +17 |
| Testzeilen | 18.398 | 28.929 | +57 % |
| Testfunktionen | 923 | 1.373 | +49 % |
| `monkeypatch.setattr` in Tests | 123 | 218 | +77 % |
| SQL direkt in Tests (`.execute(`) | 87 | 250 | +187 % |
| ADR-Dateien | 71 | 78 | +7 |
| README-Zeilen | 974 | 1.282 | +32 % |
| Jinja-Vorlagen | 18 | 28 | +10 |

**Lesart.** In drei Tagen sind 7.560 Quellzeilen und 10.531 Testzeilen hinzugekommen; die Wissensebene hat
sich verdoppelt. Die Tests sind stärker gewachsen als der Code, das ist gut. Drei Zahlen zeigen aber, dass
die Struktur nicht mitgewachsen ist: Die Zugriffe auf private Namen sind um die Hälfte gestiegen, das SQL
direkt in Tests hat sich fast verdreifacht, und `knowledge/store.py` ist mit 3.262 Zeilen die mit Abstand
größte Datei. Neue Abhängigkeiten, neue Dienste oder neue Schichten sind nicht entstanden; der Grundsatz
„keine Vorabinfrastruktur“ wurde eingehalten.

### 3.3 Was der Voraudit nicht geprüft hat

Der Voraudit hat nicht gemessen. Die Befunde zu Laufzeit und Skalierung (B-04, B-05, B-09) sind deshalb
neu; ihre Ursachen (eine Verbindung je Hilfsaufruf, Statusberechnung je Aussage einzeln) bestanden aber
schon damals. C2.1 bis C2.3 haben sie verschärft, weil Artikel, Teilungen und Sammlungen dieselben Prüfungen
jetzt mehrfach hintereinander auslösen.

## 4. Architektur- und Datenflussdiagramme

Die Diagramme zeigen den Ist-Zustand auf `e29a6c6`. Gestrichelte Linien stehen für Zugriffe auf private
Namen eines anderen Moduls oder für Wege ohne die zentrale Prüfung.

### 4.1 Pakete und ihre Abhängigkeiten (Importe auf Modulebene)

```mermaid
flowchart TB
    subgraph Adapter["Zugangswege (Adapter)"]
        CLI["Kommandozeile"]
        RED["redaktion (Starlette, Jinja2)"]
    end
    subgraph Fach["Fachmodule"]
        KNOW["knowledge: KnowledgeStore, Articles, Collections, Exporter, shared, research"]
        CASES["cases: CaseStore, Fallpaket, Bericht"]
        COMP["comparison: Vergleich, Seitengerüst"]
        ACQ["acquisition: Connectoren, Importkern, Löschen"]
        DOCS["documents: Textgewinnung, Index, Zitatmuster"]
        GRAPH["graph (ohne aktiven Nutzer)"]
    end
    subgraph Fundament
        DATA["data: OriginalStore, ScopeContext, authorize, Sperren, Freigaben"]
        CORE["core: Operation, Quellregeln"]
    end
    subgraph Eingefroren
        AIF["ai: Modelladapter, analyze-original"]
        REP["reports, review, evaluation"]
    end
    AI["ai.document, ai.evidence (aktiv genutzt)"]
    CLI --> KNOW & CASES & COMP & ACQ & DOCS & GRAPH & AIF & REP
    RED --> KNOW & CASES & DOCS & ACQ
    KNOW --> DATA & DOCS & CORE
    KNOW -->|"markdown_blocks, Seitengerüst"| CASES
    KNOW --> COMP
    CASES --> ACQ & COMP & DOCS & DATA
    COMP --> DOCS & DATA
    ACQ --> DATA & CORE
    DOCS --> DATA
    DOCS -->|"ai.document"| AI
    GRAPH --> DATA & AI
    REP --> AIF & AI & DOCS & DATA
    AIF --> AI & DATA
    DATA --> CORE
    DATA -.->|"verzögerte Importe"| DOCS
    DATA -.->|"verzögerte Importe"| KNOW
```

Auf Modulebene gibt es einen Zyklus zwischen Paketen (Wurzel ↔ `acquisition` ↔ `ai` ↔ `documents`);
rechnet man die in Funktionen verzögerten Importe mit, hängen fast alle Pakete im Kreis. Unerwünschte Kanten
mit geringem Nutzen: `knowledge` → `cases.report` nur für `markdown_blocks`, `knowledge` und `redaktion` →
`comparison.pages` nur für Seitengerüst und KERN-Dateien, `documents` → `ai.document` für die
Textaufbereitung.

### 4.2 Kern der Wissensebene: Schnittstelle und tatsächliche Naht

```mermaid
flowchart LR
    A["Adapter: knowledge/cli.py, redaktion/*"] -->|"öffentliche Methoden"| ART["Articles"]
    A -->|"öffentliche Methoden"| COL["Collections"]
    A -->|"öffentliche Methoden"| EXP["Exporter"]
    A -->|"öffentliche Methoden"| KS["KnowledgeStore"]
    COL -.->|"_raw_version, _changed_since, _valid_reviews"| ART
    COL -.->|"_final_check, _described, _affected"| EXP
    EXP -.->|"_raw_version, _shown"| ART
    ART -.->|"_db ×12, _transaction ×8, _basis_now, _status_now, _sweep"| KS
    COL -.->|"_db ×5, _transaction ×5"| KS
    EXP -.->|"_permission, _basis_now, _transaction"| KS
    KS --> SH["knowledge/shared.py: Live-Sicht auf Teilungen"]
    KS --> DB[("wissen.sqlite3: je Hilfsaufruf eine neue Verbindung")]
    ART -.-> DB
    COL -.-> DB
    SH -->|"nur lesend"| OTHER[("wissen.sqlite3 des Quellbereichs")]
    KS --> PROT["data/protection.authorize, ScopeContext"]
```

### 4.3 Datenfluss: Quelle → Beleg → Aussage → Teilung → abgeleitete Aussage → Artikel → Sammlung → Export

```mermaid
flowchart TB
    Q["Quelle: Original (Bytes, SHA-256, Quellregeln, Schutzstufe beim Import)"]
    T["Textfassung: wissen/texte/sha.txt (Werkzeug, Version, SHA-256)"]
    B["Beleg: Zitat mit Fundstelle, Prüfung 1: Zitat steht wörtlich in der Textfassung"]
    S["Belegstand: Digest über alle aktiven Belege einer Aussage"]
    AU["Aussage: Text, Wiedergabeart, verwendbar nur mit geprüftem Beleg und Prüfvermerk einer Person für diesen Belegstand (Prüfung 2: Stützung, durch die Person)"]
    TE["Teilung: Aussage + Belegstand + Zweck + Schutzstufe der Quelle, im Zielbereich live gelesen"]
    G["Grundlage: Aussage im Zielbereich ruht auf Teilung und deren Belegstand, kein Beleg, kein kopierter Wortlaut"]
    AB["Abgeleitete Aussage: eigener Wortlaut, strengste Schutzstufe der Kette"]
    P["Passage eines Artikels: zitiert Aussagen und Teilungen, Passagenprüfung gebunden an Text, Kontext und Belegstände"]
    AV["Artikelfassung: SHA-256, Freigabe gebunden an Fassung und Zweck"]
    SV["Sammlungsfassung: geordnete Artikelfassungen, Freigabe gebunden an Fassung, Reihenfolge, SHA-256 aller Teile und Zweck"]
    E["Export: Ordner + manifest.json (SHA-256 jeder Datei, Belegstände, Schutzstufe), Schlussprüfung unter der Schreibsperre"]
    Q --> T --> B --> S --> AU
    AU --> TE --> G --> AB
    AU --> P
    AB --> P
    TE --> P
    P --> AV --> SV --> E
    AV --> E
    X1["Sperre oder Löschung eines Originals, einer Textfassung, eines Belegs"] -.->|"bei jedem Lesen: Beleg nicht mehr aktiv, neuer Belegstand"| S
    X2["Widerruf der Teilung, geänderter Belegstand oder Stufe im Quellbereich"] -.->|"bei jedem Lesen: Teilung gilt nicht mehr"| TE
    X3["Neue Fassung, entfallene Prüfung, betroffener Teil"] -.->|"Freigabe gilt nicht mehr, Export gilt als betroffen"| E
```

Prüfung 3 (unabhängige Bestätigung durch weitere Quellen) wird nirgends automatisch behauptet; sie ist eine
Angabe der prüfenden Person.

### 4.4 Wege nach außen und die zentrale Prüfstelle

```mermaid
flowchart LR
    subgraph Bereich["Arbeitsbereich mit Schutzstufe"]
        I["Originale, Textfassungen, Aussagen, Artikel, Sammlungen"]
    end
    AUTH{{"data/protection.authorize: unbekannte Stufe = Ablehnung"}}
    I --> AUTH
    AUTH -->|"Artikelexport, Sammlungsexport"| OUT1["Exportordner"]
    AUTH -->|"externer Modellaufruf (nicht gelisteter Endpunkt)"| OUT2["Modellanbieter"]
    I -.->|"Fallpaket (B-01)"| OUT3["Paketordner"]
    I -.->|"compare --out, case compare (B-01)"| OUT4["Vergleichsseiten mit Volltext"]
    I -.->|"originals export (B-01)"| OUT5["Kopie des Originals"]
    I -.->|"graph export-ftm (B-01)"| OUT6["FtM-Dateien"]
    I -.->|"Modellaufruf an gelisteten Endpunkt (B-07)"| OUT7["Endpunkt aus OI_TRUSTED_MODEL_ENDPOINTS"]
    I -.->|"Vorschau, Markdown-Arbeitsfassung (als intern gekennzeichnet)"| OUT8["Datei"]
    NET["Connector-Abrufe (Suchanfragen verraten Rechercheinteresse)"] -.->|"ohne authorize, geplant mit R1, ADR-075"| OUT9["Öffentliche Quellen"]
```

### 4.5 Sperren und Transaktionen

```mermaid
flowchart TB
    DL["Löschsperre .deletion.lock: exklusiv beim Löschen, geteilt bei abgeleiteten Schreibvorgängen"]
    WL["Schreibsperre von wissen.sqlite3: BEGIN IMMEDIATE, Wartezeit 5 s, Journal-Modus DELETE"]
    ML["Manifest-Sperre .workspace.lock: Schutzstufe setzen, Teilen (zwei Sperren, sortiert)"]
    RL["Freigabe-Sperre .releases.lock"]
    DL --> WL
    ML --> WL
    WL --> FC["Schlussprüfung unter der Schreibsperre: liest erneut eigene Datenbank, Originalspeicher, Fälle, andere Bereiche (nur lesend), jeweils über neue Verbindungen"]
    FC --> MV["os.replace des Exportordners, danach COMMIT"]
```

Die Reihenfolge der Sperren ist überall dieselbe (Löschsperre vor SQLite-Schreibsperre); ein Deadlock wurde
nicht gefunden. Die vollständige Übersicht der Transaktionsgrenzen steht in Anhang B.

## 5. Sicherheitsbewertung

### 5.1 Urteil

Es gibt **keinen Befund der Stufe P0**: Kein Weg gibt Inhalte ohne einen ausdrücklichen Befehl der
Bedienperson heraus, und die Redaktion ist von außen nicht erreichbar. Die zentrale Prüfstelle
(`data/protection.py:authorize`), die Live-Sicht auf Teilungen, die Sperren und die Schutzstufenvererbung
arbeiten fail-closed und sind gut getestet.

Es gibt aber **fünf Befunde der Stufe P1 zu Schutz und Löschung** (B-06 und B-07 nach der Nachprüfung vom
28.11. von P2 angehoben, weil sie eine unwiderrufliche Weitergabe geschützter Inhalte erlauben):

1. Vier Wege nach außen fragen die zentrale Prüfstelle nicht. Aus einem Arbeitsbereich ohne oder mit
   unbekannter Schutzstufe entstehen Fallpaket, Vergleichsseiten und Originalkopie trotzdem (B-01).
2. Nach einer unterbrochenen Löschung bleibt die Textfassung des gelöschten Originals auf der Platte, und
   die Löschung gilt als abgeschlossen (B-02).
3. Gelöschter Wortlaut bleibt in sieben Freitextspalten stehen, darunter Artikeltitel, die die Redaktion
   weiter anzeigt (B-03).

4. Der eingefrorene, aber installierte Modellweg prüft Sperren und weitere Kopien nicht; der Text eines
   gesperrten Originals kann an einen externen Anbieter gehen (B-06).
5. Ein in `OI_TRUSTED_MODEL_ENDPOINTS` eingetragener Endpunkt umgeht Schutzstufe und Quellregel, auch bei
   `keine_externe_ki`, ohne dass „lokal“ technisch geprüft wird (B-07).

Alle fünf Punkte habe ich mit `scripts/audit/reproduce.py` nachgestellt; die Ausgaben stehen bei den
Befunden.

### 5.2 Wege, auf denen Inhalte einen Arbeitsbereich verlassen können

Die Tabelle fasst die wichtigsten Wege zusammen; die vollständige Bestandsaufnahme aus der Nachprüfung
vom 28.11. steht in Anhang D.

| Weg | Einstieg | Was geprüft wird | Schutzstufe geprüft | Befund |
|---|---|---|---|---|
| Artikelexport | `knowledge/export.py:preflight`, `_final_check` | `authorize(Way.EXPORT)`, Weitergaberegeln je Original, strengste Stufe der Kette, erneut unter der Schreibsperre | ja | in Ordnung |
| Sammlungsexport | `knowledge/collections.py:export` | wie Artikelexport, je Teil; strengste Stufe der Teile | ja | in Ordnung |
| Teilung in einen anderen Bereich | `knowledge/store.py:share`, `knowledge/shared.py` | beide Manifeste gesperrt neu gelesen, Stufe wird mitgegeben, jede Lesung prüft neu | ja | in Ordnung |
| Recherchefreigabe über Bereiche | `knowledge/research.py`, `data/releases.py` | Freigabe vor und nach der Suche neu gelesen; Bereich ohne Stufe ausgeschlossen | ja | in Ordnung |
| Externer Modellaufruf, Endpunkt nicht gelistet | `ai/cli.py`, `reports/cli.py` (eingefroren) | `authorize(Way.EXTERNAL_AI)` vor jeder Anfrage | ja | Sperren und weitere Kopien nicht geprüft (B-06) |
| Modellaufruf an gelisteten Endpunkt | `ai/cli.py:279, 395` | nichts | **nein** | B-07 |
| Fallpaket | `cases/package.py:_build` | Leserecht, Volltextverbot der Quelle | **nein** | B-01 |
| Vergleichsseiten | `comparison/cli.py:execute`, `case compare` | Leserecht; schreibt den vollen Text | **nein** | B-01 |
| Kopie eines Originals | `acquisition/originals_cli.py:190–206` | Leserecht | **nein** | B-01 |
| FtM-Export | `graph/cli.py:disclosure_problems`, Export | Quellregeln je Erfassung; keine Sperren der Wissensebene | **nein** | B-01 |
| Berichtsexport `report --out-dir` | `reports/cli.py` (eingefroren) | kein `Way.EXPORT` | **nein** | B-01 (eingefroren) |
| Vorschau, Markdown-Arbeitsfassung | `knowledge/export.py:preview`, `articles.py:export_markdown` | Sichtbarkeit; als „nicht zur Weitergabe“ gekennzeichnet | nein | Abweichung vom Wortlaut der ADR-071, in B-01 mit entschieden |
| Connector-Abrufe | `acquisition/http.py` | nichts | nein | dokumentiert offen, geplant mit R1 (ADR-075) |
| Logs, temporäre Dateien, Telemetrie | – | Logs nur auf stderr; Uploads im Speicher; keine Telemetrie gefunden | – | in Ordnung |
| Modell-Downloads | `documents/embeddings.py`, `documents/extract.py` | `local_files_only=True`, Offline-Variablen, keine Remote-Dienste | – | in Ordnung |

### 5.3 Was heute technisch garantiert ist

Am Code geprüft (in den Teilprüfungen, mit Stichproben von mir); die Tests dazu stehen in Anhang C.

- **Unbekannte Schutzstufe schließt** (`data/protection.py:46–49`): fehlende Stufe, unbekannter Wert,
  unlesbares oder nicht zum Verzeichnis passendes Manifest ergeben `None` und damit Ablehnung. Die Stufe wird
  bei jeder Entscheidung neu gelesen, nie zwischengespeichert. Upload, Veröffentlichung und Senden über das
  Netz werden auf jeder Stufe abgelehnt.
- **Die Stufe kann nur strenger werden**, und entlang der Kette gilt die strengste: `Articles.protection`,
  `shared._read_content`, `Collections.protection`. Eine Grundlage ohne vermerkte Stufe zählt als die
  strengste. Ich habe keinen Weg gefunden, die Stufe abzuschwächen.
- **Bereichstrennung**: Pfade entstehen nur aus geprüften Kennungen; symbolische Links werden für
  Bereichsordner, Manifest, Indizes, Journal und Freigaben abgelehnt. Ein Bereich liest fremde Bereiche nur
  schreibgeschützt und nur über Teilungen oder Recherchefreigaben.
- **Sperren wirken bei jedem Lesen**, auch aus dem öffentlichen Bereich in jeden Arbeitsbereich; unlesbare
  Sperrdaten schließen.
- **Redaktion**: Bindung nur an `127.0.0.1`, Prüfung des Host-Kopfes gegen DNS-Rebinding, Starttoken, Cookie
  `HttpOnly; SameSite=Strict`, CSRF-Prüfung zentral im `Guard` für alle 49 POST-Routen, CSP ohne Skripte,
  Jinja2 mit Autoescape, keine Ressourcen von fremden Hosts. Originale werden als `text/plain` oder als PDF
  mit `default-src 'none'` ausgeliefert, nie als HTML-Seite.
- **Exportseiten maskieren feindliche Inhalte.** Meine Probe mit Skript-Tag, `<img onerror>`,
  `javascript:`-Link und Attributausbruch in Titel, Passage, Aussage, Zitat, Dokumenttitel, Dateiname und
  Sammlungstitel ergab in Artikelexport, Sammlungsexport und Vorschau keine ausführbare Stelle
  (`reproduce.py export-maskierung`). Ein automatischer Test dafür fehlt (B-20).
- **XML**: jeder Parser ist der sichere aus `data/xml_safe.py`; DOCTYPE und ENTITY werden abgelehnt.
- **Schlüssel** kommen nur aus der Umgebung, stehen in keiner Ausgabe und werden in Fehlermeldungen des
  Anbieters geschwärzt. Im Repository liegen keine Geheimnisse.
- **Kein Pflichtzugriff auf das Netz**: Prüfen, Schreiben, Freigeben und Exportieren laufen ohne Netz;
  Einbettungsmodelle werden nur lokal geladen.

### 5.4 Löschung und abgeleitete Inhalte

`originals delete` schreibt zuerst ein Journal, löscht das Original und bereinigt dann je betroffenem
Bereich Dokumentindex, Wissensspeicher, Entitätsspeicher, Berichte und Analysen. Fehler werden gemeldet, die
Löschung bleibt bis zum Abschluss im Journal. Dieser Aufbau ist richtig und gut getestet (36 Tests, auch mit
Kindprozessen, die an festgelegten Stellen enden).

Drei Lücken sind bestätigt:

| Lücke | Nachweis | Befund |
|---|---|---|
| Textdatei bleibt, wenn der Prozess zwischen dem COMMIT der Sperre und dem Entfernen der Datei endet; `purge-derived` und `prune --apply` finden sie nicht mehr | nachgestellt | B-02 |
| Wortlaut bleibt in `articles.title`, `article_versions.title`, `article_events.purpose`, `exports.purpose`, `collections.title`, `collection_versions.title`, `collection_events.note` | nachgestellt | B-03 |
| Überschriebene Entfernungsbegründungen bleiben in freien Seiten von `cases.sqlite3`, wenn SQLite ohne `SECURE_DELETE` gebaut ist (das von `uv` installierte Python 3.12.14) | nachgestellt | B-11 |

Dokumentiert offen und nicht Gegenstand eines Befundes: Exportordner, Fallpakete und Vergleichsseiten
außerhalb des Speichers, Sicherungen und Datenträgerreste, an externe Anbieter gesendete Inhalte, der
sinngemäße Inhalt von Aussagen in eigenen Worten (`docs/plan.md`, Sicherheitsstrang).

### 5.5 Web-Sicherheit der Redaktion

Kein P0 und kein P1. Zugangsschutz, CSRF-Schutz, Maskierung und Pfadprüfungen greifen. Die Befunde betreffen
Verfügbarkeit und Härtung:

- Das Zitatmuster hat bei Folgen von Bindestrichen exponentielle Laufzeit (gemessen bis 34 Zeichen).
  Hochgerechnet hält ein Zitat mit einer Trennlinie aus 40 Bindestrichen den Prozess rund 30 Sekunden an,
  eines mit 50 über eine Stunde (B-10).
- Die Textgewinnung aus PDF hat eine Zeitgrenze (300 s), aber keine Grenze für Ausgabe und Speicher (B-19,
  Prüfverdacht).
- Fehlerantworten (404, 405, 400, 500) und `/kern/*` tragen keine Sicherheitsköpfe; ein Cookie mit
  Nicht-ASCII-Zeichen führt zu 500 statt 403; die Rückmeldung `?ok=` zeigt beliebigen Text als
  Systemmeldung (B-26).

### 5.6 Was bewusst auf spätere Schritte verschoben ist

| Thema | Heute | Schritt |
|---|---|---|
| Benutzer, Rollen, Mandanten | eine Bedienperson; Autorität je Anfrage aus der Konfiguration | E |
| Schutz gegen andere Prozesse und Benutzer desselben Rechners | keiner (Dateirechte des Betriebssystems) | E |
| Netzzugriffe der Connectoren über `authorize`, Stufe `rein_lokal` | ungeprüft; ADR-075 angenommen, nicht umgesetzt | R1 |
| Prüfung vor jedem Modellaufruf, auch lokal | nur für nicht gelistete Endpunkte | C2.4 (Voraussetzung, B-06/B-07) |
| Vollständige physische Löschung, Sicherungsformat | logische Löschung plus `secure_delete` | D |
| Ein konsistenter Lesestand über mehrere Speicher für Schlussprüfungen | Wiederlesen unter der Schreibsperre | D |
| Veröffentlichung, Upload, Betrieb im Netz | von `authorize` auf jeder Stufe abgelehnt | F |

Diese Verschiebungen sind dokumentiert und für einen lokalen Einzelplatz vertretbar. Nicht vertretbar ist,
dass B-01 bis B-03 Eigenschaften betreffen, die die Dokumentation schon heute zusichert.

## 6. Performance-Messungen

Alle Zahlen dieses Abschnitts sind gemessen, sofern nicht „hochgerechnet“ dabeisteht. Skripte, Datensätze
und Umgebung beschreibt Anhang A. Die **Anweisungszahlen** sind exakt und unabhängig vom Rechner; die
**Zeiten** stammen von einer virtuellen Maschine mit vier Kernen und sind auf dem Zielgerät kürzer.

### 6.1 Ergebnis in fünf Sätzen

1. Einzelne Vorgänge auf wenigen Daten sind schnell: ein Dokument aufnehmen und indexieren 10 ms,
   der Status einer Aussage 11 ms.
2. Die Kosten fast aller Lese- und Prüfvorgänge wachsen linear mit der **Gesamtzahl** der Aussagen und
   Dokumente des Arbeitsbereichs, nicht mit dem, was der Vorgang zeigt oder prüft.
3. Schon der kleine Datensatz ergibt Seiten von mehreren Sekunden; der mittlere ist nur mit Wartezeiten von
   Minuten bedienbar; der große ließ sich nicht aufbauen.
4. Zwischen 80 und 99 % der SQL-Anweisungen eines Vorgangs sind exakte Wiederholungen derselben Abfrage mit
   denselben Parametern innerhalb desselben Vorgangs.
5. SQLite ist nicht die Grenze: 10.000 Dokumente ergeben eine größte Datenbankdatei von 40 MiB, und eine
   einzelne Anweisung kostet im Mittel 20 bis 30 Mikrosekunden (8,4 Millionen Anweisungen in 168 bis 254 s).

### 6.2 Aufbau der Datensätze

Zeit und Anweisungen je Schritt beim Aufbau („klein“ ohne weitere Last, „mittel“ und „groß“ unter Last
gemessen; die Anweisungszahlen sind vergleichbar, die Zeiten nur innerhalb einer Spalte):

| Schritt beim Aufbau | klein: ms / Anweisungen | mittel: ms / Anweisungen | groß: ms / Anweisungen |
|---|---:|---:|---:|
| Dokument aufnehmen und indexieren | 8 / 53 | 20 / 52 | 22 / 52 |
| Aussage mit Zitat anlegen und bestätigen (erste Aussagen) | 59 / 271 | 137 / 264 | 156 / 286 |
| Aussage teilen | 31 / 176 | 32 / 175 | 32 / 175 |
| Artikel schreiben, sechs Prüfungen, zur Prüfung geben, freigeben | 1.737 / 18.823 | 5.624 / 127.779 | 16.599 / 19.199 |
| Sammlung speichern und freigeben | 2.911 / 21.959 | 33.148 / 286.162 | 54.012 / 22.899 |
| Export (Artikel und Sammlungen gemischt) | 1.891 / 13.332 | 13.037 / 144.476 | 21.567 / 14.037 |
| Aussage anlegen und bestätigen (weitere Aussagen) | 61 / 257 | 131 / 257 | – |

Lesart:

- **Dokumentaufnahme skaliert**: 52 Anweisungen je Dokument, gleichgültig ob 100 oder 10.000 Dokumente im
  Bereich liegen.
- **Ein Artikel kostet umso mehr, je mehr Aussagen der Bereich enthält**: 18.823 Anweisungen bei 70
  Aussagen im Bereich, 127.779 bei 500. Der Artikel selbst ist in beiden Fällen gleich (fünf Passagen, fünf
  Aussagen).
- **Im großen Datensatz** sind die Anweisungszahlen wie im kleinen, die Zeiten aber neunmal so hoch (Artikel
  16,6 s statt 1,8 s). Die Ursache ist B-04: Jede Statusprüfung liest alle 10.000 Originale in Python.

**Der große Datensatz ließ sich nicht aufbauen.** Nach den ersten Aussagen kostete jede weitere bestätigte
Aussage in der Bibliothek mit 9.755 Dokumenten 976 ms (im kleinen Datensatz 61 ms). Für die fehlenden
49.000 Aussagen ergab das eine Restzeit von 13 Stunden; ich habe den Aufbau dort abgebrochen. 1.000
geprüfte und freigegebene Artikel und 100 Sammlungen zu je 100 Teilen sind über die Fachmodule in
vertretbarer Zeit ebenfalls nicht herzustellen: Auf dem mittleren Datensatz kostete ein Artikel 5,6 s und
eine Sammlung mit 20 Teilen 33 s. Gemessen wurde deshalb auf dem erreichten Stand (10.000 Dokumente, 50
Bereiche, 196 Teilungen, 10 Artikel, 935 Aussagen), ergänzt um Messreihen.

### 6.3 Kleiner Datensatz (100 Dokumente, 500 Aussagen, 10 Artikel, 1 Sammlung mit 5 Teilen)

Eigener Lauf ohne weitere Last, Median aus drei Wiederholungen. „Zeit“ mit Zählung der Anweisungen, „Zeit
ohne Zählung“ aus einem zweiten Lauf ohne die Messeinrichtung.

**Lesende Fachfunktionen**

| Vorgang | Zeit (s) | Zeit ohne Zählung (s) | SQL-Anweisungen | exakte Wiederholungen | Verbindungen |
|---|---:|---:|---:|---:|---:|
| Status einer Aussage (`status`) | 0,012 | 0,011 | 65 | 55 % | 7 |
| Belegansicht einer Aussage (`evidence_view`) | 0,020 | 0,019 | 100 | 75 % | 13 |
| Alle Aussagen des Bereichs (`claims`) | 0,089 | 0,071 | 5.924 | 39 % | 94 |
| Verwendbare Aussagen des Bereichs (`usable_claims`) | 6,04 | 5,57 | 37.124 | 80 % | 3.454 |
| Aussagenindex neu aufbauen | 6,10 | 6,46 | 37.177 | 80 % | 3.458 |
| Dokumente des Bereichs (`library.originals`) | 0,005 | 0,008 | 9 | 11 % | 2 |
| Volltextsuche im Bereich | 0,156 | 0,156 | 2.553 | 92 % | 367 |
| Geteiltes Wissen (`shared.received`) | 0,391 | 0,343 | 1.542 | 92 % | 223 |
| Stand einer Teilung (`shared.standing`) | 0,102 | 0,095 | 396 | 90 % | 61 |
| Artikelliste (`Articles.articles`) | 1,51 | 1,11 | 79.938 | 96 % | 1.163 |
| Eine Artikelfassung lesen (`version`) | 0,129 | 0,113 | 7.999 | 60 % | 117 |
| Hindernisse eines Artikels (`problems`) | 0,348 | 0,337 | 9.186 | 65 % | 246 |
| Hindernisse eines Artikels mit Teilung | 0,488 | 0,482 | 9.755 | 67 % | 343 |
| Freigabestand eines Artikels (`approval`) | 0,398 | 0,338 | 9.195 | 65 % | 248 |
| Exportvorprüfung eines Artikels | 0,635 | 0,604 | 10.429 | 69 % | 405 |
| Liste der Exporte (`Exporter.exports`) | 1,85 | 1,72 | 30.277 | 89 % | 1.127 |
| Liste der Sammlungen (`collections`) | 1,81 | 2,03 | 46.611 | 92 % | 1.352 |
| Hindernisse einer Sammlung (`problems`) | 1,92 | 1,68 | 46.598 | 92 % | 1.349 |
| Freigabestand einer Sammlung (`approval`) | 2,05 | 1,95 | 46.598 | 92 % | 1.349 |
| Exportvorprüfung einer Sammlung | 3,69 | 3,06 | 52.919 | 93 % | 2.164 |
| Liste der Sammlungsexporte | 2,65 | 2,59 | 49.667 | 93 % | 1.751 |

**Seiten der Redaktion**

| Vorgang | Zeit (s) | Zeit ohne Zählung (s) | SQL-Anweisungen | exakte Wiederholungen | Verbindungen |
|---|---:|---:|---:|---:|---:|
| `/` Übersicht | 7,99 | 7,71 | 117.062 | 93 % | 4.617 |
| `/pruefungen` Offene Prüfungen | 7,46 | 7,07 | 117.062 | 93 % | 4.617 |
| `/quellen` Bibliothek | 0,412 | 0,446 | 2.263 | 83 % | 363 |
| `/aussage/7` | 0,164 | 0,182 | 6.252 | 41 % | 137 |
| `/themen` | 0,681 | 0,633 | 2.922 | 86 % | 356 |
| `/geteilt` | 1,83 | 1,66 | 81.614 | 96 % | 1.417 |
| `/artikel` Liste | 1,40 | 1,18 | 79.938 | 96 % | 1.163 |
| `/artikel/artikel-0001` | 8,50 | 8,71 | 98.917 | 92 % | 4.916 |
| `/artikel/artikel-0000` (zitiert eine Teilung) | 9,16 | 8,43 | 101.744 | 93 % | 5.396 |
| `/sammlungen` | 3,44 | 3,24 | 126.549 | 97 % | 2.515 |
| `/sammlung/sammlung-000` | 8,29 | 7,40 | 223.482 | 98 % | 5.729 |
| `/exporte` | 1,69 | 1,62 | 30.277 | 89 % | 1.127 |
| `/recherche?q=Kostendeckel` | 0,597 | 0,500 | 4.529 | 87 % | 578 |

**Schreibende Vorgänge** (je einmal)

| Vorgang | Zeit (s) | SQL-Anweisungen | exakte Wiederholungen | Verbindungen | Schreibsperre (s) |
|---|---:|---:|---:|---:|---:|
| Dokument aufnehmen und indexieren | 0,010 | 52 | 48 % | 6 | – |
| Aussage mit Zitat anlegen und bestätigen | 0,077 | 257 | 84 % | 31 | 0,013 |
| Neue Artikelfassung speichern | 0,320 | 16.071 | 80 % | 240 | 0,005 |
| Passage prüfen | 0,205 | 8.216 | 61 % | 139 | 0,004 |
| Artikel für weiteren Zweck freigeben | 0,980 | 19.019 | 83 % | 539 | 0,194 |
| Artikel exportieren | 0,934 | 18.579 | 82 % | 544 | 0,049 |
| Neue Sammlungsfassung speichern | 0,052 | 103 | 75 % | 23 | 0,004 |
| Sammlung freigeben | 3,94 | 55.576 | 94 % | 2.196 | 1,63 |
| Sammlung exportieren | 6,10 | 103.649 | 97 % | 3.869 | 2,00 |
| Aussage teilen | 0,032 | 179 | 80 % | 19 | 0,012 |

Höchster Speicherbedarf des Messprozesses über den ganzen Lauf: 57,5 MiB. Größe des Speichers auf der
Platte: 3,80 MiB.

### 6.4 Mittlerer Datensatz (1.000 Dokumente, 5.000 Aussagen, 10 Bereiche, 100 Artikel, 10 Sammlungen mit 20 Teilen)

Je eine Messung, unter Last. Die Spalte „Gegenprobe“ zeigt denselben Vorgang mit der Suche nach dem Original
über den Index (B-04), sonst unverändert.

| Vorgang | Zeit (s) | SQL-Anweisungen | exakte Wiederholungen | Verbindungen | Zeit Gegenprobe (s) |
|---|---:|---:|---:|---:|---:|
| Status einer Aussage (`status`) | 0,032 | 65 | 55 % | 7 | 0,013 |
| Belegansicht einer Aussage (`evidence_view`) | 0,050 | 100 | 75 % | 13 | – |
| Alle Aussagen des Bereichs (`claims`) | 0,852 | 60.709 | 39 % | 959 | – |
| Verwendbare Aussagen des Bereichs (`usable_claims`) | 158,4 | 379.859 | 80 % | 35.329 | 69,8 |
| Dokumente des Bereichs (`library.originals`) | 0,035 | 9 | 11 % | 2 | – |
| Volltextsuche im Bereich | 0,949 | 10.659 | 89 % | 1.525 | – |
| Geteiltes Wissen (`shared.received`) | 2,94 | 13.794 | 93 % | 1.965 | – |
| Stand einer Teilung (`shared.standing`) | 0,113 | 424 | 87 % | 75 | – |
| Artikelliste (`Articles.articles`) | 96,6 | 8.051.344 | über 99 % | 98.121 | – |
| Eine Artikelfassung lesen (`version`) | 0,921 | 80.504 | 60 % | 982 | 0,923 |
| Hindernisse eines Artikels (`problems`) | 1,39 | 81.691 | 60 % | 1.111 | 1,18 |
| Hindernisse eines Artikels mit Teilung | 1,52 | 82.316 | 61 % | 1.236 | – |
| Freigabestand eines Artikels (`approval`) | 1,37 | 81.700 | 60 % | 1.113 | – |
| Exportvorprüfung eines Artikels | 1,71 | 82.934 | 61 % | 1.270 | 1,56 |
| Liste der Exporte (`Exporter.exports`) | 17,8 | 906.834 | 96 % | 13.410 | – |
| Hindernisse einer Sammlung (`problems`) | 32,4 | 1.636.689 | 98 % | 22.802 | – |
| Exportvorprüfung einer Sammlung | 38,4 | 1.662.385 | 98 % | 26.118 | – |
| `/` Übersicht | 254,1 | 8.429.703 | 99 % | 133.450 | 167,8 |
| `/quellen` Bibliothek | 16,9 | 23.888 | 84 % | 3.823 | 3,72 |
| `/aussage/7` | 1,01 | 61.071 | 39 % | 1.002 | – |
| `/geteilt` | 104,1 | 8.064.942 | über 99 % | 100.387 | – |
| `/artikel/artikel-0001` | 151,2 | 949.187 | 92 % | 42.846 | 66,0 |
| `/recherche?q=Kostendeckel` | 7,15 | 24.680 | 84 % | 2.835 | – |

| Vorgang | Zeit (s) | SQL-Anweisungen | exakte Wiederholungen | Verbindungen | Schreibsperre (s) |
|---|---:|---:|---:|---:|---:|
| Dokument aufnehmen und indexieren | 0,014 | 52 | 48 % | 6 | – |
| Aussage mit Zitat anlegen und bestätigen | 0,149 | 257 | 84 % | 31 | 0,014 |
| Neue Artikelfassung speichern | 2,06 | 161.081 | 80 % | 1.970 | 0,004 |
| Artikel exportieren | 2,85 | 163.589 | 80 % | 2.274 | 0,044 |
| Neue Sammlungsfassung speichern | 0,139 | 298 | 76 % | 68 | 0,005 |
| Sammlung freigeben | 44,7 | 1.672.859 | 98 % | 26.343 | 14,5 |
| Aussage teilen | 0,033 | 179 | 80 % | 19 | 0,012 |

Die Übersichtsseite führt 8,4 Millionen Anweisungen aus, weil sie für jeden der 100 Artikel alle 5.000
Aussagen des Bereichs durchgeht. Nicht gemessen wurden `/pruefungen`, `/artikel`, `/sammlungen`, die Seite
einer Sammlung und der Export einer Sammlung. Nach den Anweisungszahlen des kleinen Datensatzes und den
Messreihen wären je Vorgang zwischen zwei Minuten und über einer halben Stunde zu erwarten (hochgerechnet).

### 6.5 Großer Datensatz, soweit aufgebaut (10.000 Dokumente, 50 Bereiche, 196 Teilungen)

Je eine Messung, unter Last. „Gegenprobe“ wie in 6.4.

| Vorgang | Zeit heute (s) | Zeit Gegenprobe (s) | SQL-Anweisungen | Verbindungen |
|---|---:|---:|---:|---:|
| Status einer Aussage (`status`) | 0,237 | 0,013 | 65 | 7 |
| Belegansicht einer Aussage (`evidence_view`) | 0,448 | 0,019 | 100 | 13 |
| Dokumente des Bereichs (`library.originals`) | 0,397 | 0,409 | 9 | 2 |
| Volltextsuche im Bereich | 4,91 | 4,34 | 11.177 | 1.599 |
| Stand einer Teilung (`shared.standing`) | 0,299 | 0,258 | 584 | 155 |
| Eine Artikelfassung lesen (`version`) | 0,390 | 0,241 | 9.959 | 472 |
| Hindernisse eines Artikels (`problems`) | 4,84 | 0,424 | 11.146 | 601 |
| `/quellen` Bibliothek | über 30 Minuten, abgebrochen | 32,4 | 234.578 | 39.023 |
| `/aussage/7` | nicht gemessen | 0,297 | 8.293 | 485 |

Bei gleicher Anweisungszahl ist `status()` hier zwanzigmal langsamer als im kleinen Datensatz. Die
Gegenprobe zeigt, dass eine einzige Funktion dafür verantwortlich ist. Die Seite `/quellen` zeigt alle
Dokumente ohne Blättern; sie braucht auch in der Gegenprobe 32 s, 234.578 Anweisungen und 39.023
Verbindungen (24 Anweisungen und 4 Verbindungen je Dokument).

### 6.6 Messreihen

**Aussagen im Bereich** (ein Artikel mit fünf Passagen, sonst nichts geändert; Anweisungen):

| Aussagen | `status()` | `usable_claims()` | `Articles.version()` | Exportvorprüfung | Seite `/` | Seite eines Artikels |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 65 | 8.314 | 2.369 | 4.799 | 2,11 s / 10.687 | 3,60 s / 26.659 |
| 250 | 65 | 20.764 | 5.669 | 8.099 | 5,40 s / 26.437 | 7,19 s / 58.909 |
| 500 | 65 | 40.814 | 10.469 | 12.899 | 11,5 s / 51.287 | 13,1 s / 107.759 |
| 1.000 | 65 | 78.814 | 17.969 | 20.399 | 20,0 s / 96.787 | 23,8 s / 190.759 |
| 2.000 | 65 | 154.814 | 32.969 | 35.399 | 40,1 s / 187.787 | 41,0 s / 356.759 |

Daraus: 77 Anweisungen je Aussage für `usable_claims()`, 16 je Aussage des Bereichs für jede gelesene
Artikelfassung, 93 je Aussage für die Übersicht, 174 je Aussage für die Seite eines Artikels. `status()`
einer einzelnen Aussage bleibt bei 65 Anweisungen.

**Teile einer Sammlung** (jeder Teil ein Artikel mit fünf Passagen; 250 Aussagen im Bereich):

| Teile | `problems()` | Exportvorprüfung | Seite der Sammlung | Freigabe: Anweisungen / Schreibsperre | Export: Anweisungen / Schreibsperre |
|---:|---:|---:|---:|---:|---:|
| 5 | 1,80 s / 23.979 | 3,57 s / 30.149 | 7,43 s / 191.817 | 31.945 / 1,51 s | 56.600 / 1,64 s |
| 10 | 4,40 s / 47.949 | 7,22 s / 60.289 | 10,5 s / 240.017 | 63.855 / 3,00 s | 113.180 / 3,15 s |
| 20 | 6,57 s / 95.889 | 15,1 s / 120.569 | 18,1 s / 336.417 | 127.675 / 5,21 s | 226.340 / 7,96 s |
| 40 | 15,7 s / 191.769 | 26,1 s / 241.129 | 30,0 s / 529.217 | 255.315 / 12,7 s | 452.660 / 12,7 s |

Daraus: rund 4.800 Anweisungen je Teil für die Prüfung einer Sammlung und rund 9.600 je Teil für ihre
Seite, zuzüglich eines festen Anteils von rund 144.000; die Haltezeit der Schreibsperre wächst mit 0,3 s je
Teil. Bei 20 Teilen überschreitet sie die Wartezeit von 5 s,
nach der ein zweiter Schreiber scheitert.

**Arbeitsbereiche im Speicher** (`shared.received()` mit einer Teilung):

| Arbeitsbereiche | Anweisungen | Verbindungen | Zeit |
|---:|---:|---:|---:|
| 2 | 386 | 56 | 0,093 s |
| 5 | 398 | 62 | 0,133 s |
| 10 | 418 | 72 | 0,128 s |
| 25 | 478 | 102 | 0,184 s |
| 50 | 578 | 152 | 0,280 s |

Je weiterem Arbeitsbereich vier Anweisungen und zwei Verbindungen: Jeder Bereich wird einzeln gefragt, ob
er etwas teilt. Das ist linear und klein.

**Größe eines Dokuments**:

| Dokument | `status()` | `evidence_view()` | Speicherspitze (MiB) | Zitat neu prüfen (`verify`) |
|---:|---:|---:|---:|---:|
| 2 kB | 0,012 s / 65 | 0,020 s / 100 | 0,300 | 0,021 s / 57 |
| 100 kB | 0,012 s / 65 | 0,020 s / 100 | 0,300 | 0,017 s / 57 |
| 1.000 kB | 0,011 s / 65 | 0,034 s / 100 | 2,90 | 0,025 s / 57 |
| 5.000 kB | 0,015 s / 65 | 0,028 s / 100 | 14,5 | 0,022 s / 57 |

Die Dokumentgröße spielt keine Rolle für die Zahl der Anweisungen. Die Belegansicht liest die ganze
Textfassung in den Speicher (14,5 MiB Spitze bei einem Dokument von 5 MB).

### 6.7 Wo die Zeit bleibt: unvermeidbare Prüfarbeit und vermeidbare Wiederholung

**Eine Statusprüfung** führt 65 Anweisungen über 7 neue Verbindungen aus: 25 PRAGMAs (jede Verbindung
setzt `foreign_keys`, `secure_delete` und liest die Schemaversion), 12-mal dieselbe Sperrabfrage
(`SELECT mode FROM blocks WHERE target_kind = ? AND target_id = ?`), 36 exakte Wiederholungen. Fachlich
nötig sind dafür sechs Fragen: Gibt es die Aussage, welche Belege hat sie, ist etwas davon gesperrt, darf das
Original gelesen werden, steht das Zitat in der Textfassung, gibt es einen gültigen Prüfvermerk.

**Profil** (kleiner Datensatz):

- `Articles.version()` verbringt 80 % seiner Zeit in `_hidden_texts`, also damit, alle Aussagen und Zitate
  des Bereichs auf verborgenen Wortlaut zu prüfen.
- `usable_claims()` verbringt rund ein Sechstel seiner Zeit mit dem Öffnen, Einrichten und Schließen von
  Verbindungen (3.454 Verbindungen für 480 Aussagen) und ein Fünftel mit `find_by_sha`.
- Auf der Übersicht ist die häufigste Anweisung die Sperrabfrage mit 41.472 Ausführungen.

| Arbeit | Unvermeidbar | Vermeidbar |
|---|---|---|
| Schutzstufe, Sperren, Erlaubnis je Original, Stand je Teilung **bei jedem Vorgang neu lesen** | ja: Das ist die Zusicherung, dass ein Widerruf oder eine Sperre beim nächsten Lesen wirkt | – |
| Dieselbe Frage **innerhalb eines Vorgangs** mehrfach stellen | – | ja: 80 bis 99 % der Anweisungen |
| Je Hilfsaufruf eine neue Verbindung mit Schemaprüfung | – | ja: eine Verbindung je Vorgang |
| Zitat gegen die Textfassung prüfen | ja, einmal je Beleg und Vorgang | mehrfach je Vorgang |
| Schlussprüfung unter der Schreibsperre vor Freigabe und Export | ja (ADR-077, ADR-078) | dass sie dabei jede Lesung vielfach wiederholt |
| Alle Aussagen des Bereichs auf verborgenen Wortlaut prüfen, wenn eine Artikelfassung angezeigt wird | einmal je Vorgang | einmal je Artikel, je Teil und je Prüfschritt |
| Alle Originale lesen, um eines per SHA-256 zu finden | – | ja, der Index existiert |

**Untere Grenze ohne jede Stapelverarbeitung.** Zieht man von den Anweisungen der Übersicht bei 500
Aussagen die exakten Wiederholungen ab, bleiben rund 9.100 statt 51.300. Mit einem Durchgang über alle
Aussagen statt einer Prüfung je Aussage sind es deutlich weniger. Keine dieser Einsparungen verlangt, eine
Prüfung auszulassen oder ein Ergebnis über das Ende des Vorgangs hinaus aufzubewahren.

### 6.8 Datenbank

- **SQLite reicht für das Ziel dieses Systems**, einen lokalen Einzelplatz, auf absehbare Zeit. Die
  gemessenen Grenzen liegen im Zugriffsmuster des Python-Codes, nicht in der Datenbank: Der Speicher mit
  10.000 Dokumenten belegt 112 MiB, die größte Datenbankdatei 40 MiB; die Dokumentaufnahme kostet bei 100
  wie bei 10.000 Dokumenten dieselben 52 Anweisungen.
- **Schema**: 32 Tabellen, 50 Indizes, 142 Trigger in der Wissensdatenbank. Von den 50 Indizes dienen 32
  der Eindeutigkeit der `uid`. **Für neun häufige Abfragen fehlt ein Index** (`measure.py plans`, Tabelle
  unten); sie lesen jeweils die ganze Tabelle. Eine leere Wissensdatenbank belegt wegen der Trigger rund
  0,4 MiB.

  | Ausführungen auf neun Seiten (klein) | ganz gelesene Tabelle | Abfrage |
  |---:|---|---|
  | 210.931 | `blocks` | `SELECT mode FROM blocks WHERE target_kind = ? AND target_id = ? ORDER BY id DESC LIMIT 1` |
  | 31.319 | `text_releases` | `SELECT evidence FROM text_releases WHERE claim = ? ORDER BY id DESC LIMIT 1` |
  | 1.476 | `verifications` | `SELECT method, result, detail FROM verifications WHERE evidence = ? ORDER BY id DESC LIMIT 1` |
  | 1.476 | `claims` | `SELECT id FROM claims WHERE supersedes = ?` |
  | 119 | `article_events` | `SELECT … FROM article_events WHERE version = ? …` |
  | 90 | `text_versions` | `SELECT * FROM text_versions WHERE original_sha256 = ? ORDER BY id` |
  | 6 | `collection_events` | `SELECT * FROM collection_events WHERE version = ? ORDER BY id` |
  | 1 | `shares` | `SELECT id FROM shares WHERE claim = ? ORDER BY id` |
  | 1 | `claims` | `SELECT id FROM claims WHERE case_name = ? ORDER BY id` |

  In den synthetischen Datensätzen sind `blocks` und `text_releases` leer, ihr Durchlesen kostet dort
  nichts. Mit Zeilen in `blocks` steigen die Zeiten bei gleicher Anweisungszahl:

  | Zeilen in `blocks` | `status()` | `Articles.version()` | Seite `/` |
  |---:|---:|---:|---:|
  | 0 | 0,013 s | 0,123 s | 7,09 s / 117.062 |
  | 1.000 | 0,013 s | 0,267 s | 8,79 s / 117.062 |
  | 10.000 | 0,019 s | 1,47 s | 25,4 s / 117.062 |
- **Einstellungen**: Journal-Modus `delete`, `synchronous=FULL`, Wartezeit 5 s, eine Verbindung je
  Hilfsaufruf. Ein Wechsel zu WAL würde Leser und Schreiber entkoppeln, verträgt sich aber nicht ohne
  Weiteres mit `secure_delete` (gelöschter Inhalt bliebe bis zum Checkpoint in der `-wal`-Datei). Die
  Entscheidung gehört zu D.
- **Wann SQLite nicht mehr reicht** (Kriterien, keine Empfehlung): mehrere gleichzeitig schreibende Benutzer
  auf demselben Bereich mit gemessenen Wartezeiten über einer Sekunde, obwohl die Haltezeiten nach K3a und K3b
  kurz sind; Zugriff mehrerer Rechner auf denselben Speicher; ein einzelner Bereich mit mehr als einigen
  Gigabyte Volltextindex. Keines davon liegt vor. **Eine Empfehlung für PostgreSQL gebe ich nicht ab**; es
  gibt dafür keinen Messwert.

### 6.9 Laufzeit der Tests und mögliche Aufteilung der CI

Die Suite braucht lokal rund 12 Minuten (709 s unter Last). In der CI dauerten die letzten fünf Läufe
zwischen 11 min 19 s und 15 min 01 s; die Grenze des Jobs wurde in C2.3 von 15 auf 25 Minuten angehoben,
nachdem ein Lauf an der Grenze abgebrochen worden war. Die Verteilung steht in Abschnitt 7.5: vier Dateien
brauchen zwei Drittel der Zeit, die eingefrorenen Tests 2,7 %.

- **Zuerst die Ursache**: Die langsamen Tests sind langsam, weil Freigabe, Export und Sammlungen so teuer
  sind wie in 6.3 gemessen. K3a und K3b verkürzen die Suite, ohne einen Test zu ändern.
- **Aufteilung, falls danach noch nötig**: ein Job für die schnellen Tests (reine Funktionen, Connectoren,
  Vertrag der Kommandozeile), einer für den Kern der Wissensebene, einer für Teilung, Recherche und
  Sammlungen, einer für die Redaktion, einer für Nebenläufigkeit und Löschung ohne Parallelisierung. Ein
  Sammeljob ist die einzige Pflichtprüfung für den Merge, damit ein übersprungener Job nicht als bestanden
  gilt; eine Prüfung stellt sicher, dass jede Testdatei zu genau einer Gruppe gehört. Das Tor wird dadurch
  nicht schwächer: Es laufen dieselben Tests, nur nebeneinander.
- **Nicht empfohlen**: die eingefrorenen Tests nur noch nach Pfad auszulösen. Der Gewinn ist 2,7 %, und
  aktive Tests prüfen eingefrorene Module mit.

### 6.10 Abfrage bekannter Schwachstellen (nachgeholt am 28.11.)

In der ersten Fassung dieses Berichts fehlte die Abfrage. Nachgeholt wurde sie ohne zusätzliches Werkzeug:
für jedes der 116 Pakete aus `uv export --locked --all-groups --all-extras` die JSON-Schnittstelle von PyPI,
die je Version die Einträge der OSV-Datenbank mitliefert (die OSV-Schnittstelle selbst ist im Netz dieser
Umgebung gesperrt). Ergebnis: Die Laufzeit- und Redaktionspakete haben keine Einträge; Einträge haben
docling, docling-slim, pillow und soupsieve (Gruppe `documents`), transformers (Gruppe `embeddings`) und
pytest (Gruppe `dev`). Einzelheiten in Anhang E, Bewertung in B-30.

## 7. Code- und Testkennzahlen

Gemessen mit `scripts/audit/metrics.py` auf `e29a6c6` (Python-AST, keine Fremdwerkzeuge). Die Entwicklung
seit dem Voraudit steht in Abschnitt 3.2.

### 7.1 Umfang und Verteilung

| Paket | Dateien | Zeilen | Codezeilen | Anteil |
|---|---:|---:|---:|---:|
| `knowledge` | 15 | 8.150 | 7.179 | 23,7 % |
| `acquisition` | 21 | 5.288 | 4.516 | 14,9 % |
| `comparison` | 10 | 3.377 | 2.837 | 9,4 % |
| `cases` | 11 | 3.238 | 2.831 | 9,3 % |
| `redaktion` | 11 | 2.710 | 2.292 | 7,6 % |
| `review` (eingefroren) | 8 | 2.550 | 2.237 | 7,4 % |
| `documents` | 10 | 2.431 | 2.069 | 6,8 % |
| `data` | 9 | 1.844 | 1.556 | 5,1 % |
| `ai` (teils eingefroren) | 7 | 1.775 | 1.556 | 5,1 % |
| `reports` (eingefroren) | 5 | 1.398 | 1.223 | 4,0 % |
| `graph` | 6 | 1.311 | 1.142 | 3,8 % |
| `evaluation`, `analysis`, `core`, Wurzel | 14 | 1.004 | 859 | 2,8 % |
| **Summe** | **127** | **35.076** | **30.297** | |

179 Klassen, 1.703 Funktionen. Größte Dateien: `knowledge/store.py` 3.262 Zeilen, `knowledge/articles.py`
1.177, `knowledge/cli.py` 1.007, `review/gold.py` 868, `comparison/history.py` 862, `knowledge/export.py`
741, `cases/store.py` 737.

### 7.2 Komplexität

Zyklomatische Komplexität: Median 4, 90. Perzentil 16. 180 Funktionen liegen über 15, 61 über 25, 53
Funktionen sind länger als 60 Zeilen. Die höchsten Werte:

| Funktion | Komplexität | Zeilen | Einordnung |
|---|---:|---:|---|
| `knowledge/cli.py:_article` | 75 | 129 | Adapter: eine Verzweigung je Unterbefehl |
| `cases/cli.py:main` | 73 | 150 | Adapter |
| `ai/document.py:prepare` | 68 | 174 | HTML-Tokenizer, aktiv genutzt |
| `knowledge/cli.py:main` | 67 | 133 | Adapter: Zuordnung von Fehlern zu Exit-Codes |
| `ai/cli.py:main` | 63 | 185 | eingefroren |
| `comparison/references.py:find` | 62 | 100 | Fachlogik |
| `knowledge/export.py:preflight` | 52 | 136 | Fachlogik: alle Hindernisse eines Exports in einer Funktion |
| `documents/service.py:_search_once` | 49 | 126 | Fachlogik |
| `knowledge/cli.py:_collection` | 44 | 83 | Adapter |

Die Spitzenwerte liegen in den Kommandozeilen-Adaptern und sind dort unkritisch (flache Verzweigung je
Unterbefehl). Fachlich riskant ist `Exporter.preflight`: 136 Zeilen, Komplexität 52, keine Zerlegung in
einzeln prüfbare Hindernisse.

### 7.3 Kopplung

- **Zugriffe auf private Namen anderer Module: 107 in 15 Modulen**, dazu 50 Importe privater Namen.
  Schwerpunkt ist die Wissensebene: `articles` → `store` 29 Zugriffe, `collections` → `articles`, `store`,
  `export` 23, `export` → `store`, `articles`, `shared` 11. Zweiter Schwerpunkt: `cases/package.py` nutzt 22-mal
  private Seitenbausteine aus `comparison/pages.py`.
- **Zyklen**: auf Modulebene Wurzel ↔ `acquisition` ↔ `ai` ↔ `documents`; mit verzögerten Importen fast alle
  Pakete. Zyklen zwischen Modulen unter anderem `knowledge.store` ↔ `knowledge.shared` ↔ `knowledge.marks` ↔
  `cases.store` und `data.scope` ↔ `data.original_store` ↔ `data.blocks` ↔ `data.shares` ↔ `documents.index` ↔
  `knowledge.claim_index`.
- **Duplikate**: 54 exakt doppelte Codezeilen (0,2 %). Die inhaltlich doppelte Logik ist größer als diese
  Zahl, weil sie nicht wortgleich ist: drei Exportschreiber, die strengste Stufe an acht Stellen, die
  Weitergabeprüfung an zwei Stellen (B-14, B-08, B-01).

### 7.4 Toter und eingefrorener Code

- Eingefroren: 18 Quelldateien mit 5.159 Zeilen (15 %), 12 Testdateien mit 5.051 Zeilen, 8 Skripte mit
  3.613 Zeilen. Aus aktivem Code führt keine Importkante in die 11 Dateien des Gold-, Prüf- und
  Evaluationsstrangs; sie ließen sich ohne Umbau archivieren (3.068 Quellzeilen, 3.545 Testzeilen).
- Kandidaten für toten Code, jeweils ohne Aufrufer außerhalb von Tests: `KnowledgeStore.propose` und
  `_external_permitted`, `Collections.versions`, `graph/offshore_leaks.py`, `acquisition/collect.py:Connector`,
  `redaktion/messages.py:german_list`, die Operationen `PROPOSE`, `ADMIT`, `CONSUME`, `COMBINE`, die Tabelle
  `publications`. `KnowledgeStore.propose` ist der Punkt, an dem C2.4 andocken würde.
- Sonderlösungen: die Migration `_bases_gain_releases` für einen Zwischenstand aus C2.2, rund 150 Zeilen für
  das Speicherformat vor den Arbeitsbereichen, 167 Regex-Muster zur Übersetzung englischer Fehlermeldungen.

### 7.5 Tests

| Kennzahl | Wert |
|---|---:|
| Testdateien (dazu 6 Hilfsmodule) | 72 |
| Testzeilen | 28.929 |
| Testfunktionen (ohne Parametrisierung) | 1.373 |
| Testfälle im Lauf | 1.971, davon 16 übersprungen |
| Verhältnis Testzeilen zu Quellzeilen | 0,82 |
| `monkeypatch.setattr` | 218 (87 Netz, Modell, Betriebssystem; 24 Konstanten; 107 eigene Funktionen, davon 26 private) |
| schreibendes SQL direkt in Tests | 168 Anweisungen |
| Zugriffe auf private Attribute in Tests | 161 (45 davon `._db()`) |
| `pytest.raises` mit Bindung an englischen Meldungstext | 250 von 507 |

Nach Art: 14 Dateien prüfen reine Funktionen, 24 Fachschnittstellen in Integration, 8 Connectoren mit
Ersatztransport, 8 die Adapter (Kommandozeile, Redaktion), 5 Nebenläufigkeit und unterbrochene Vorgänge, 2
ganze Abläufe mit echten Dokumenten, 11 eingefrorene Bausteine.

**Laufzeit** (ein Lauf als Nicht-root unter Python 3.12.14, parallel zu den Messläufen, also unter Last):
1.955 bestanden, 16 übersprungen, 709 s.

| Testdatei | Fälle | Sekunden | Anteil |
|---|---:|---:|---:|
| `test_shared_use.py` | 108 | 219,9 | 31,3 % |
| `test_collections.py` | 62 | 122,0 | 17,4 % |
| `test_research.py` | 104 | 69,3 | 9,9 % |
| `test_shares.py` | 95 | 53,8 | 7,7 % |
| `test_redaktion_writing.py` | 31 | 34,8 | 4,9 % |
| `test_export.py` | 23 | 21,5 | 3,1 % |
| übrige 66 Dateien | 1.548 | 181,4 | 25,8 % |
| davon eingefrorene Bausteine | 227 | 19 | 2,7 % |

Zwei Drittel der Testzeit entfallen auf vier Dateien aus C2.1 bis C2.3. Die Ursache ist dieselbe wie in
Abschnitt 6: Jeder dieser Tests legt Artikel an, prüft, gibt frei und exportiert, und jeder dieser Schritte
kostet zehntausende Anweisungen. Die eingefrorenen Tests kosten 2,7 % der Zeit; sie abzutrennen spart fast
nichts.

### 7.6 Dokumentation

166 Markdown-Dateien mit 21.566 Zeilen, davon 127 Dateien mit 13.710 Zeilen außerhalb von `docs/archive/`;
78 ADR-Dateien; README 1.282 Zeilen; 28 Jinja-Vorlagen. Auf 35.076 Quellzeilen kommen damit 13.710 Zeilen
geltende Dokumentation. Für eine Person ist das an der Grenze des Pflegbaren; drei Stellen sind nachweislich
schon veraltet oder unzutreffend (B-13, B-27).

### 7.7 Abhängigkeiten und Betrieb

| Gruppe | Pakete (Version) | Genutzt von |
|---|---|---|
| Laufzeit | jinja2 3.1.6, lxml 6.1.1, truststore 0.10.5 | Redaktion und Export, sicheres XML, TLS |
| Redaktion (Standardgruppe) | starlette 1.10.0, uvicorn 0.54.0, python-multipart 0.0.34 | Web-Oberfläche |
| Entwicklung | pytest 8.3.5, httpx 0.28.1 | Tests |
| optional `documents` | docling 2.95.0 mit torch und torchvision | Textgewinnung aus PDF, DOCX und anderen Formaten |
| optional `embeddings` | sentence-transformers 6.2.0 mit torch | semantische Suche |

- **Umfang**: sechs Pakete für den Betrieb; 117 gesperrte Pakete einschließlich aller optionalen Gruppen.
  Keine direkte Abhängigkeit ist nur für eingefrorene Bausteine nötig. Seit dem Voraudit ist keine
  hinzugekommen.
- **Außerhalb von Python**: `pdftotext` (Poppler) für PDF-Text und für einige Tests; Chrome für den
  PDF-Druck von Berichten, sofern installiert.
- **Reproduzierbarkeit**: exakte Versionen in `uv.lock`, `uv` 0.12.19 und Python 3.12.14 festgelegt, die
  Schritte der Workflows per Commit-Kennung festgelegt. Die Basis-Images im Dockerfile sind nur per Tag
  festgelegt.
- **Lizenzen**: Die installierten Pakete stehen unter MIT, BSD, Apache-2.0, PSF oder MPL-2.0 (Angabe der
  Teilprüfung aus den Paketmetadaten der Standardgruppen; die optionalen Gruppen waren nicht installiert und
  sind nicht geprüft). KERN 2.9.0 steht unter EUPL-1.2, Fira Sans unter OFL-1.1; beide Lizenzdateien gehen
  in jeden Export mit. Im `pyproject.toml` fehlt die Lizenzangabe des Projekts selbst (Apache-2.0 laut
  `LICENSE`). Die Lizenz des Einbettungsmodells ist im Repository nicht vermerkt.
- **Offline**: Die Redaktion lädt nichts aus dem Netz; Schriften und Stile liegen lokal. Docling und
  Einbettungen laufen mit `local_files_only` und Offline-Schaltern. Netz braucht nur die Installation und
  der einmalige Abruf des Einbettungsmodells, dessen Revision festgelegt ist.
- **Aktualisierung**: beschrieben ist nur „ändern, `uv lock`, synchronisieren, testen“. Ein Verfahren für
  Sicherheitsaktualisierungen fehlt (B-28).
- **Sicherung und Umzug**: beschrieben nur für Docker unter Linux und dort unvollständig (B-13); Exporte
  überstehen einen Umzug nicht als gültig (B-12). `originals verify` prüft nach einer Wiederherstellung die
  Originale; eine entsprechende Gesamtprüfung der Wissensdatenbanken gibt es nicht.
- **Ältere Software an neuerem Speicher**: bricht mit „unknown schema version“ ab und ändert nichts. Das
  ist sicher; die Meldung ist englisch und technisch.

## 8. Priorisierte Befunde

**Lesehilfe.** Prioritäten nach dem Auftrag: P0 kritischer Sicherheitsfehler, unkontrollierte
Datenweitergabe oder schwerer Datenverlust; P1 wesentlicher Fehler in einer zugesicherten Eigenschaft oder
erheblicher Architektur- oder Performancefehler; P2 relevante technische Schuld oder begrenztes
Skalierungsproblem; P3 kleine Verbesserung. Einordnung: *bestätigter Fehler* (nachgestellt oder gemessen),
*bestätigt am Code* (gelesen, nicht ausgeführt), *Prüfverdacht*, *akzeptiertes Restrisiko*, *geplante
Erweiterung*. Aufwand: S bis ein Tag, M ein bis drei Tage, L mehr als drei Tage, jeweils für eine Person mit
KI-Unterstützung einschließlich Tests. Pfade sind relativ zu `src/open_intelligence/`. „Nachgestellt“
verweist auf ein Szenario von `scripts/audit/reproduce.py`, „gemessen“ auf `scripts/audit/measure.py`.

**Übersicht.** P0: 0 · P1: 7 · P2: 16 · P3: 7 (30 Befunde; B-29 und B-30 kamen bei der Nachprüfung vom 28.11. hinzu).

**Art des Befundes.** *Fehler*: eine zugesicherte Eigenschaft gilt nachweislich nicht (nachgestellt, gemessen oder am Code eindeutig). *Abweichung*: Code oder Dokumentation weicht von einer Architekturentscheidung, einem Plan oder dem eigenen Anspruch ab, ohne dass schon ein falsches Ergebnis nachgewiesen ist. *Messbefund*: ein gemessenes Laufzeit- oder Skalierungsproblem mit gemessener Ursache. *Risiko*: noch nicht bestätigt (Prüfverdacht oder nicht nachgestellte Annahme). *Geplante Erweiterung*: fehlt, weil es erst später gebaut werden soll.

**Zuordnung.** Jeder Befund gehört zu genau einem Schritt: den Korrekturschritten K0 (erreichbare Schwachstelle einer Abhängigkeit), K1 (Schutzgrenzen und Modellverarbeitung), K2 (Löschung und Wiederanlauf), K3a (Performance ohne Änderung der Transaktionsgrenzen), K3b (vorgangsbezogener Lesestand, gesonderte Architekturfreigabe), K4 (Abnahme, Tests, Abhängigkeiten, Dokumentation) oder einem späteren Entwicklungsschritt (C2.4, D, E, F). Teile, die in einem anderen Schritt erledigt werden, stehen in der letzten Spalte. Die Umsetzungsaufträge stehen in [korrekturplan-vor-c2-4.md](korrekturplan-vor-c2-4.md).

| Nr. | Prio | Art | Befund | Schritt | Teil in anderem Schritt |
|---|---|---|---|---|---|
| B-01 | P1 | Fehler | Vier Wege nach außen fragen die zentrale Prüfstelle nicht | K1 | – |
| B-02 | P1 | Fehler | Textfassung bleibt nach unterbrochener Löschung liegen | K2 | – |
| B-03 | P1 | Fehler | Gelöschter Wortlaut bleibt in sieben Freitextspalten | K2 | – |
| B-04 | P1 | Messbefund | Jede Statusberechnung liest alle Originale des Bereichs | K3a | – |
| B-05 | P1 | Messbefund | Kosten je Vorgang wachsen mit allen Aussagen des Bereichs | K3a | Schritt 3 (Lesung je Vorgang): K3b |
| B-06 | P1 | Fehler | `analyze-original` übergeht Sperren und die strengste Kopie | K1 | – |
| B-07 | P1 | Abweichung | Gelisteter Endpunkt umgeht Schutzstufe; „lokal“ wird nicht geprüft | K1 | – |
| B-08 | P2 | Abweichung | Stufenlogik an mehreren Stellen mit Literalen | K1 | – |
| B-09 | P2 | Messbefund | Schreibsperre sekundenlang; zweiter Schreiber scheitert unbehandelt | D | lesbare Meldung statt „database is locked“: K3a |
| B-10 | P2 | Fehler | Zitatmuster mit exponentieller Laufzeit | K3a | – |
| B-11 | P2 | Fehler | `cases.sqlite3` ohne `secure_delete` | K2 | – |
| B-12 | P2 | Fehler | Exporte gelten nach einem Umzug als betroffen | D | Berichtigung von `deployment.md`: K2 |
| B-13 | P2 | Abweichung | Sicherungsanleitung lässt die Arbeitsbereiche aus | K2 | – |
| B-14 | P2 | Abweichung | Drei Exportschreiber; Reste nach Abbruch | K1 | ein gemeinsames Schreibmodul (K7): F |
| B-15 | P2 | Abweichung | Nachbarmodule arbeiten mit privaten Namen des Wissensspeichers | K3b | Rest: D |
| B-16 | P2 | Abweichung | Fachmodule bauen Bereich und Autorität selbst | K1 | Freigabeverwaltung und Autorität im Fachmodul: E |
| B-17 | P2 | Fehler | Artikelliste zeigt vermerkten statt geltenden Freigabestatus | K3a | – |
| B-18 | P2 | Messbefund | Sammlungsfreigabe und -export laufen synchron in der Anfrage | K3a | – |
| B-19 | P2 | Risiko | PDF-Textgewinnung ohne Grenze für Ausgabe und Speicher | K3a | – |
| B-20 | P2 | Abweichung | Lücken in Tests und CI | K4 | – |
| B-21 | P2 | geplante Erweiterung | Voraussetzungen für lokale KI fehlen im Protokoll und in den Aufträgen | C2.4 | – |
| B-22 | P3 | Abweichung | Eingefrorene Bausteine: 15 % des Codes, Neubewertung fällig | K1 | Archivierung des Rests: nach K4 |
| B-23 | P3 | Abweichung | Seitengerüst, Statusvokabular, Meldungsübersetzung | F | – |
| B-24 | P3 | Abweichung | Unveränderlichkeit nur für neuere Tabellen per Trigger | K2 | übrige Tabellen: D |
| B-25 | P3 | Risiko | Kleinere Lücken bei Abbruch und Dauerhaftigkeit | K2 | dauerhafte Aufträge: D |
| B-26 | P3 | Fehler | Härtung der Redaktion | F | – |
| B-27 | P3 | Abweichung | Dokumentation weicht vom Code ab | K4 | – |
| B-28 | P3 | Abweichung | Abhängigkeiten: kein Verfahren für bekannte Schwachstellen | K4 | festes Verfahren in der CI: F |
| B-29 | P2 | Abweichung | Bereinigung ändert historische Fassungen ohne eigenen Vermerk | K2 | – |
| B-30 | P2 | Risiko | Bekannte Schwachstellen in optionalen Abhängigkeiten der Dokumentverarbeitung | K0 | übrige Pakete: K4 |

### B-01 · P1 · Vier Wege nach außen fragen die zentrale Prüfstelle nicht

- **Einordnung:** bestätigter Fehler (nachgestellt: `wege-hinaus`, `interner-upload`).
- **Ort:** `cases/package.py:_build:328–386` und `build:195`; `comparison/cli.py:execute:34–43` mit
  `comparison/run.py:load:233–234`; `acquisition/originals_cli.py:190–206`; `graph/cli.py:disclosure_problems:61–88`
  und Export `264–273`; eingefroren `reports/cli.py` (`report --out-dir`).
- **Beschreibung:** ADR-071 legt fest: „One place decides every way out … Unknown level: every way is
  refused … There is no second decision logic: every check is a call of `authorize`“, und als Folge:
  „Workspaces created before this change have no level: nothing is exported from them until the operator sets
  one.“ `docs/plan.md` nennt die Schutzstufe verbindlich „für jeden Weg nach außen“. Tatsächlich rufen nur
  Artikelexport, Sammlungsexport und die Modellwege `authorize` auf. Im ganzen Paket `cases/` und in
  `comparison/` gibt es keinen Aufruf.
- **Nachweis** (Ausgabe von `reproduce.py`):
  ```
  Arbeitsbereich „ohne-stufe“, Schutzstufe laut Manifest: None
  authorize(Way.EXPORT): abgelehnt – … the protection level is not set or unknown, so no released export is allowed …
  case package: Exit 0; 20 Dateien, davon vollständige Originale: ['originale/T1-51c296d3d7c5.txt']
    letzte Zeile: package for Empfängerin written to …/paket: 1 Ausschnitte, 1 vollständig; release recorded in case f
  originals export: Exit 0; Datei geschrieben: True (853 Bytes)
  compare --out: Exit 0; 14 Dateien; Seiten mit dem vollen Text der Stellungnahme: ['paar-S1-T1.html', 'text-S1.html']
  Manifest auf die unbekannte Stufe „rein_lokal“ gesetzt; Stufe laut Code: None
  case package: Exit 0; 20 Dateien, davon vollständige Originale: ['originale/T1-51c296d3d7c5.txt']
  ```
  Interner Upload ohne öffentliche Herkunft:
  ```
  Wissensexport, Exporter._passable: original 9d4f5202965e is an internal upload without a public origin; passing it on is not settled
  case package: Exit 0; Quellenliste nennt „Ausschnitte“: True; Seiten mit Wortlaut des internen Vermerks: ['paar-S1-T1.html', 'text-S1.html']
  ```
- **Vier Abweichungen im Einzelnen:**
  1. Ohne oder mit unbekannter Schutzstufe verweigert der Artikelexport, das Fallpaket nicht.
  2. Einen internen Upload ohne öffentliche Herkunft lehnt der Artikelexport ganz ab; das Fallpaket gibt
     Ausschnitte daraus weiter.
  3. Die Vergleichsseiten schreiben den vollen Text jeder Quelle, auch wenn die Quelle die Weitergabe im
     Volltext untersagt; das Fallpaket schreibt für dieselbe Quelle nur Ausschnitte.
  4. `compare` nimmt den Arbeitsbereich aus der Auftragsdatei, wenn `--workspace` fehlt; eine fremde
     Auftragsdatei liest so aus einem privaten Bereich.
  Der FtM-Export prüft Quellregeln je Erfassung, aber weder die Stufe noch die Sperren der Wissensebene
  (am Code bestätigt, nicht nachgestellt).
- **Auswirkung:** Die fail-closed-Regel für unbekannte Stufen gilt nicht für den Weg, der ausdrücklich für
  die Weitergabe an Empfänger gebaut ist. Jede neue, strengere Stufe (`rein_lokal`, ADR-075) wäre auf diesen
  Wegen wirkungslos. Es ist kein P0, weil jeder dieser Wege einen ausdrücklichen Befehl der Bedienperson
  mit Zielordner verlangt.
- **Nachtrag der Nachprüfung (28.11.):** Die vollständige Bestandsaufnahme (Anhang D) fand weitere Wege
  ohne zentrale Prüfung: `case coverage --out`, `case order --output`, `knowledge article … --out`
  (Vorschau und Markdown-Arbeitsfassung), der Markdown-Download und die HTML-Vorschau der Redaktion sowie
  der eingefrorene Berichtsexport. Sie gehören zum selben Befund und zum selben Korrekturschritt K1.
- **Einfachste Lösung:** In allen vier Wegen vor dem ersten Schreiben `authorize(ctx, authority, Way.EXPORT)`
  aufrufen, mit einer Autorität, die `REFERENCE` trägt. Die Weitergaberegeln je Original, heute
  `Exporter._passable`, an eine Stelle legen, die Artikelexport, Fallpaket, Vergleichsseiten und FtM-Export
  gemeinsam benutzen; so entscheiden alle Wege über dasselbe Original gleich. `compare` nimmt den Bereich
  nur von der Kommandozeile und bricht ab, wenn die Auftragsdatei einen anderen nennt. Für `originals export`
  und für Vorschau und Arbeitsfassung braucht es eine Entscheidung des Eigentümers: entweder ebenfalls
  `authorize`, oder ausdrücklich als interner Weg in ADR-071 benennen. Regressionstests: je Weg ein Test
  „ohne Stufe entsteht nichts“.
- **Aufwand:** M.
- **Abhängigkeiten:** K7 (ein Manifest-Modul) wird dadurch einfacher, ist aber nicht Voraussetzung.
- **Art:** Fehler. **Schritt:** K1.
### B-02 · P1 · Textfassung bleibt nach unterbrochener Löschung liegen

- **Einordnung:** bestätigter Fehler (nachgestellt: `loeschung-textdatei`).
- **Ort:** `knowledge/store.py:block:3046–3053`, `prune:3082–3083`, `_remove_unnamed_texts:3055–3063`.
- **Beschreibung:** `block()` vermerkt die Löschung in einer Transaktion, leert danach den Aussagenindex und
  entfernt erst dann die Textdatei. Endet der Prozess dazwischen, bleibt die Datei. Die Nachbereitung findet
  sie nicht mehr: `prune` überspringt Textfassungen, die schon als gelöscht vermerkt sind, und
  `_remove_unnamed_texts` entfernt nur Dateien, die keine Zeile mehr nennt.
- **Nachweis:**
  ```
  mit-unterbrechung: originals delete: Prozess endet nach dem COMMIT der Sperre, vor dem Entfernen der Textdatei; offene Löschungen im Journal: 1
    purge-derived --confirm: Exit 0 (…); offene Löschungen danach: 0
    knowledge prune --apply findet: 0 Einträge
    Textdatei workspaces/…/wissen/texte/4440…8324.txt vorhanden: True; enthält den Wortlaut: True
  ```
  Die Kontrolle ohne Unterbrechung entfernt die Datei.
- **Auswirkung:** Der volle Text eines gelöschten Originals bleibt im Speicher, während Journal und Befehl
  die Löschung als abgeschlossen melden. Die README sichert zu, dass `purge-derived` offene Löschungen „also
  after a stopped process or a restart“ abschließt. Angezeigt wird der Text nicht mehr.
- **Einfachste Lösung:** `_remove_unnamed_texts` entfernt auch Dateien, deren sämtliche Textfassungen als
  gelöscht vermerkt sind; das Verzeichnis danach mit `fsync` sichern. Regressionstest nach dem Muster von
  `tests/deletion_children.py` (Kindprozess endet an dieser Stelle).
- **Aufwand:** S.
- **Abhängigkeiten:** keine. In D gehört das Muster „Datei plus Zeile“ verallgemeinert (B-25).
- **Art:** Fehler. **Schritt:** K2.
### B-03 · P1 · Gelöschter Wortlaut bleibt in sieben Freitextspalten

- **Einordnung:** bestätigter Fehler (nachgestellt: `loeschung-freitext`). Vier der sieben Spalten sind mit
  C2.3 hinzugekommen.
- **Ort:** `knowledge/store.py:WORDING:90–95`, `_erase_wording:2910–2962`; Trigger
  `collection_versions_fixed:519`.
- **Beschreibung:** Beim Löschen ersetzt `_erase_wording` den gelöschten Wortlaut in den Spalten der Liste
  `WORDING`. Der Kommentar dazu lautet „Every free text in the knowledge database that may repeat a source's
  wording“. Die Liste ist von Hand gepflegt und nennt 21 Spalten. Es fehlen Titel, Zwecke und die Vermerke
  der Sammlungen.
- **Nachweis:** Ein Satz aus dem Original steht in Titel, Freigabezweck, Exportzweck, Sammlungstitel und
  Sammlungsvermerken. Nach `originals delete` (Ergebnis: vollständig, Journal leer):
  ```
  Wortlaut noch gespeichert: article_events.purpose (1 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: article_versions.title (1 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: articles.title (1 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: collection_events.note (2 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: collection_versions.title (1 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: collections.title (1 Zeilen; in WORDING: False)
  Wortlaut noch gespeichert: exports.purpose (1 Zeilen; in WORDING: False)
  ```
- **Auswirkung:** Wiederholt eine Person mindestens 20 Zeichen einer Quelle in einem dieser Felder, bleibt
  der Wortlaut nach der Löschung gespeichert. Artikeltitel zeigt die Redaktion weiter an. Die Voraussetzung
  ist eng, ein Zitat als Titel ist aber üblich.
- **Einfachste Lösung:** Die Spalten in `WORDING` aufnehmen. Für `collection_versions.title` muss der Trigger
  die Ersetzung zulassen und die Fassung einen neuen SHA-256 erhalten, wie es bei `article_versions.body`
  schon geschieht (die Freigabe gilt dann nicht mehr, das ist gewollt). Dazu ein Test, der **jede**
  Textspalte des Schemas entweder in `WORDING` oder in einer begründeten Ausnahmeliste verlangt, damit eine
  neue Spalte nicht wieder vergessen wird, und ein Löschtest, der in jede Spalte Wortlaut pflanzt.
- **Aufwand:** S bis M.
- **Abhängigkeiten:** keine. Nicht erfasst bleibt sinngemäß wiederholter Inhalt; das ist dokumentiert offen.
- **Art:** Fehler. **Schritt:** K2.
### B-04 · P1 · Jede Statusberechnung liest alle Originale des Bereichs

- **Einordnung:** bestätigter Fehler (gemessen, mit Gegenprobe).
- **Ort:** `documents/source_text.py:find_by_sha:96–104`; Aufrufer `knowledge/store.py:_recheck:2339–2345`
  (in jedem `status()`), `knowledge/store.py:text_versions_of:1976` (je Dokument auf der Seite `/quellen`).
- **Beschreibung:** `find_by_sha` ruft `store.list(authority=authority)` ohne Filter auf, wandelt jede
  Zeile jedes lesbaren Originalspeichers in ein Objekt und vergleicht den SHA-256 in Python. Der
  Originalspeicher hat dafür einen Index und die passende Abfrage (`list(sha256=…)`). Die Kosten sind in der
  Zahl der SQL-Anweisungen unsichtbar; sie entstehen in Python.
- **Nachweis** (Speicher mit 10.000 Dokumenten; gleiche Anweisungszahl in beiden Spalten):

  | Vorgang | heute | Gegenprobe: Suche über den Index |
  |---|---:|---:|
  | `status()` einer Aussage | 0,237 s | 0,013 s |
  | `evidence_view()` einer Aussage | 0,448 s | 0,019 s |
  | `Articles.problems()` eines Artikels | 4,836 s | 0,424 s |
  | Seite `/quellen` | über 30 Minuten, abgebrochen | 32,4 s |
  | bestätigte Aussage anlegen | 0,98 s (bei 100 Dokumenten: 0,06 s) | nicht gemessen |

  Die Gegenprobe ersetzt die Funktion nur im Messprozess (`measure.py --variant sha-index`); am Paket wurde
  nichts geändert. Der Aufbau des großen Datensatzes musste wegen dieses Befundes abgebrochen werden:
  Restzeit 13 Stunden.
- **Auswirkung:** Die Kosten jeder Statusprüfung wachsen linear mit der Zahl der Originale, die Seite
  `/quellen` quadratisch. Ab einigen tausend Dokumenten ist die Redaktion nicht mehr bedienbar.
- **Einfachste Lösung:** Für einen vollständigen SHA-256 `store.list(authority=…, sha256=digest)` verwenden,
  den Präfixweg nur für Präfixe behalten. Das Ergebnis ist dasselbe; keine Prüfung entfällt.
- **Aufwand:** S.
- **Abhängigkeiten:** keine.
- **Art:** Messbefund. **Schritt:** K3a.


### B-05 · P1 · Kosten je Vorgang wachsen mit allen Aussagen des Bereichs

- **Einordnung:** bestätigter Fehler (gemessen; Tabellen in Abschnitt 6).
- **Ort:** `knowledge/store.py:_db:653–672` (jeder Hilfsaufruf öffnet eine neue Verbindung, setzt PRAGMAs
  und liest die Schemaversion); `knowledge/store.py:usable_claims:1359` und `claims:1344` (Status je Aussage
  einzeln); `knowledge/articles.py:_hidden_texts:214–228` (liest für jede Artikelfassung alle Aussagen und
  alle Zitate des Bereichs); `knowledge/collections.py` (`problems`, `approval`, `preflight`, `exports`
  prüfen jeden Teil je Seite mehrfach); `redaktion/app.py:overview:306–315`.
- **Beschreibung:** Vier Muster überlagern sich:
  1. **Eine Verbindung je Hilfsaufruf.** Eine einzige `status()`-Abfrage öffnet 7 Verbindungen und führt 65
     Anweisungen aus, 25 davon sind PRAGMAs, 36 exakte Wiederholungen.
  2. **Status einzeln je Aussage.** Listen, Übersicht und Suchindex berechnen den Status jeder Aussage für
     sich: 77 Anweisungen und 7 Verbindungen je Aussage.
  3. **Ganzer Bereich je Artikelfassung.** Um wiederholten gesperrten Wortlaut zu verbergen, liest jede
     Anzeige einer Artikelfassung alle Aussagen und Zitate des Bereichs: 16 Anweisungen je Aussage im
     Bereich, auch wenn der Artikel fünf Aussagen zitiert. Die Artikelliste tut das je Artikel, eine
     Sammlung je Teil und je Prüfschritt.
  4. **Die häufigsten Abfragen lesen ganze Tabellen.** Für neun Abfragen fehlt ein Index, darunter die
     mit Abstand häufigste: `SELECT mode FROM blocks WHERE target_kind = ? AND target_id = ?` (210.931
     Ausführungen auf neun Seiten des kleinen Datensatzes; die Tabelle `blocks` hat nur einen Index auf
     `uid`). Ebenso `claims.supersedes` (je Statusprüfung ein Durchgang über alle Aussagen),
     `text_releases.claim`, `verifications.evidence`, `text_versions.original_sha256`,
     `article_events.version`, `collection_events.version`, `shares.claim`, `claims.case_name`. In den
     synthetischen Datensätzen ist `blocks` leer; die Zeiten in Abschnitt 6 sind deshalb Untergrenzen.
- **Nachweis** (Anweisungen sind exakt und maschinenunabhängig):

  | Aussagen im Bereich | `usable_claims()` | `Articles.version()` | Seite `/` | Seite `/artikel/<slug>` |
  |---:|---:|---:|---:|---:|
  | 100 | 8.314 | 2.369 | 10.687 | 26.659 |
  | 500 | 40.814 | 10.469 | 51.287 | 107.759 |
  | 1.000 | 78.814 | 17.969 | 96.787 | 190.759 |
  | 2.000 | 154.814 | 32.969 | 187.787 | 356.759 |

  In dieser Messreihe (ein Artikel im Bereich) sind 82 % der Anweisungen der Übersicht exakte
  Wiederholungen derselben Abfrage mit denselben Parametern. Auf dem kleinen Datensatz (500 Aussagen,
  10 Artikel) braucht die Übersicht 7,7 s, die Seite eines Artikels 8,7 s und die Seite der Sammlung
  7,4 s (ruhige Maschine, ohne Messeinrichtung). Auf dem mittleren Datensatz (5.000 Aussagen, 100
  Artikel) braucht die Übersicht 254 s und 8,4 Millionen Anweisungen, die Seite eines Artikels 151 s.
  Eine Sammlung mit 40 Teilen braucht für eine Seite 529.217 Anweisungen.

  Wirkung der Sperrtabelle (kleiner Datensatz; Zeilen für nicht vorhandene Aussagen direkt in eine Kopie
  eingefügt, Anweisungszahl unverändert):

  | Zeilen in `blocks` | `Articles.version()` | Seite `/` |
  |---:|---:|---:|
  | 0 | 0,12 s | 7,1 s |
  | 1.000 | 0,27 s | 8,8 s |
  | 10.000 | 1,47 s | 25,4 s |
- **Auswirkung:** Schon der kleine Datensatz (500 Aussagen, 10 Artikel) ergibt Seiten von 7 bis 9
  Sekunden. Der mittlere Datensatz ist nur noch mit Wartezeiten von Minuten bedienbar, der große gar nicht.
  Dieselbe Ursache bestimmt die Laufzeit der Testsuite (Abschnitt 7.5) und die Haltezeit der Schreibsperre
  (B-09). C2.4 erhöht die Zahl der Aussagen je Bereich sprunghaft, weil ein Modell Vorschläge in Serie
  liefert.
- **Einfachste Lösung:** „Eine Lesung je Vorgang“. Der Wissensspeicher bietet seinen Nachbarn und den
  Adaptern eine Lesung an: ein Objekt, das für die Dauer eines Vorgangs eine Verbindung hält, die
  Schemaversion einmal prüft und innerhalb des Vorgangs jede Entscheidung höchstens einmal berechnet
  (Status je Aussage, Sperren, Erlaubnis je Original, Stand je Teilung, verborgene Wortlaute des Bereichs).
  Listen berechnen den Status in einem Durchgang statt je Aussage. Das ist kein dauerhafter Cache: Die
  Lesung lebt nur für einen Aufruf, der nächste Aufruf liest alles neu, und die Schlussprüfung unter der
  Schreibsperre bleibt unverändert bestehen. Reihenfolge nach Hebel:
  1. `_hidden_texts` einmal je Vorgang statt je Artikelfassung (S).
  2. Status für Listen in einem Durchgang; Übersicht und `/pruefungen` zählen damit, statt je Aussage
     `status()` zu rufen (M).
  3. Eine Verbindung je Vorgang für `Articles`, `Collections`, `Exporter` (M bis L, zugleich die Antwort auf
     B-15).
  4. Blättern auf `/quellen` und in Aussagenlisten (S).
  5. Die neun fehlenden Indizes in einem Schemaschritt anlegen (S; `CREATE INDEX` ändert keine Daten).
- **Abnahme:** dieselben Messungen mit `scripts/audit/measure.py`; als Ziel schlage ich vor, dass die
  Anweisungszahl einer Seite nicht mehr von den Aussagen abhängt, die sie nicht zeigt.
- **Aufwand:** Schritte 1, 2, 4 und 5 zusammen M, Schritt 3 L.
- **Abhängigkeiten:** Schritt 3 bereitet D vor (ein konsistenter Lesestand je Vorgang) und sollte so
  geschnitten werden, dass D ihn übernimmt.
- **Art:** Messbefund. **Schritt:** K3a; Schritt 3 (Lesung je Vorgang): K3b.
### B-06 · P1 · `analyze-original` übergeht Sperren und die strengste Kopie

- **Einordnung:** bestätigter Fehler in einem eingefrorenen, aber installierten Befehl (nachgestellt:
  `gesperrt-extern`, Teil a).
- **Ort:** `ai/cli.py:main:278–285` und `model_for:392–399`.
- **Beschreibung:** Vor einem externen Modellaufruf wird `authorize(…, originals=[(store, retrieval)])` mit
  genau der einen gefundenen Kopie gefragt. Weder die Sperren der Wissensebene (`blocked_originals`) noch
  weitere Kopien derselben Bytes (`permitted_copies`, ADR-036: die strengste Kopie entscheidet) werden
  geprüft. Die aktiven Wege (`redaktion/sources.py:_external_ai:162–163`, `knowledge/store.py:1257`) prüfen
  alle Kopien.
- **Nachweis:**
  ```
  Textfassung gesperrt (Grund privacy); Original in blocked_originals: True
  analyze-original --allow-external danach: Anfrage an models.example.net war fertig zum Senden; Wortlaut des Dokuments in der Anfrage: True
  ```
- **Auswirkung:** Der Text eines gesperrten Originals kann an einen externen Anbieter gehen; das lässt sich
  nicht zurückholen. **Priorität P1** (in der Nachprüfung vom 28.11. von P2 angehoben): Die Weitergabe an
  einen externen Anbieter ist unwiderruflich, und der Befehl ist trotz Einfrierens installiert und aufrufbar.
  Dass er zwei ausdrückliche Zustimmungen verlangt (Erlaubnis beim Import, `--allow-external` beim Aufruf),
  mindert die Wahrscheinlichkeit, nicht die Folge: Keine der beiden Zustimmungen sagt etwas über eine später
  gesetzte Sperre.
- **Einfachste Lösung:** `authorize` bekommt den SHA-256 der beteiligten Originale und bestimmt Kopien und
  Sperren selbst (`ctx.permitted_copies`, `ctx.blocked_originals`), statt dass jeder Aufrufer Paare
  zusammenstellt. Damit entfällt auch die dritte Variante in `reports/`.
- **Aufwand:** S bis M.
- **Abhängigkeiten:** gemeinsam mit B-07 und B-08 umsetzen.
- **Art:** Fehler. **Schritt:** K1.
### B-07 · P1 · Gelisteter Endpunkt umgeht Schutzstufe und Quellregel; „lokal“ wird nicht geprüft

- **Einordnung:** bestätigt (nachgestellt: `gesperrt-extern`, Teil b); dokumentiertes Verhalten, das der
  verbindlichen Zielvorgabe widerspricht. **Entscheidung des Eigentümers nötig.**
- **Ort:** `ai/model.py:is_trusted:116–125`; `ai/cli.py:279, 395`; `reports/cli.py:211`;
  `knowledge/store.py:_external_permitted:1249–1251`; `docs/reports.md:111–115`.
- **Beschreibung:** Ein Endpunkt, der in der Umgebungsvariable `OI_TRUSTED_MODEL_ENDPOINTS` steht, gilt als
  nicht extern. Für ihn wird `authorize` nicht gefragt, weder vor dem Senden noch beim Speichern des Laufs.
  Die Liste gilt für den ganzen Prozess, nicht je Arbeitsbereich, und nennt beliebige Adressen.
  `docs/reports.md` empfiehlt ausdrücklich, eine gemietete GPU-Maschine dort einzutragen. Ob ein Lauf
  „extern“ war, erklärt der Aufrufer selbst (`run["external"]`).
- **Nachweis:**
  ```
  b) Bereich „streng“ (keine_externe_ki), interner Upload, Endpunkt nicht gelistet: nicht gesendet (Exit 2): Not sent: … excludes external model processing …
     derselbe Aufruf, Endpunkt https://gpu.example.net/v1 in OI_TRUSTED_MODEL_ENDPOINTS: Anfrage an gpu.example.net war fertig zum Senden; Wortlaut des Dokuments in der Anfrage: True
  ```
- **Auswirkung:** `docs/plan.md` verlangt eine Stufe, die externe KI „grundsätzlich und technisch
  verbindlich“ ausschließt. Heute hebt eine Umgebungsvariable diese Stufe für alle Bereiche auf. Für C2.4
  („lokale KI auch für vertrauliche Dokumente“) fehlt damit die Grundlage: Das System kann lokal und
  entfernt nicht unterscheiden. **Priorität P1** (in der Nachprüfung vom 28.11. von P2 angehoben): Ein
  Eintrag in einer Umgebungsvariable genügt, damit Inhalte eines Bereichs mit `keine_externe_ki`
  unwiderruflich an eine fremde Maschine gehen; dokumentiertes Verhalten ist kein Grund für eine niedrigere
  Einstufung, wenn es einer verbindlichen Zielvorgabe widerspricht.
- **Einfachste Lösung** (Vorschlag, keine Entscheidung):
  1. Jeder Modellaufruf, auch der lokale, geht über eine Stelle, die vor dem Senden `authorize` fragt, mit
     der vererbten Stufe der beteiligten Inhalte (Teilungen, Grundlagen) und den Originalen.
  2. „Lokal“ ist eine prüfbare Eigenschaft: Schleifenadresse (`127.0.0.1`, `::1`), kein Proxy für diese
     Verbindung, keine Weiterleitung. Alles andere ist extern, auch ein SSH-Tunnel zu einer gemieteten
     Maschine; wer das will, erlaubt es je Arbeitsbereich ausdrücklich, und `keine_externe_ki` schließt es
     aus.
  3. Das Merkmal „extern“ wird aus der Konfiguration abgeleitet und nicht vom Aufrufer gemeldet.
- **Aufwand:** M.
- **Abhängigkeiten:** B-06, B-08; Grundlage von C2.4.
- **Art:** Abweichung. **Schritt:** K1.
### B-08 · P2 · Stufenlogik an mehreren Stellen mit Literalen

- **Einordnung:** bestätigt am Code; Risiko bei der nächsten Stufe.
- **Ort:** `data/protection.py:authorize:55` (`if level == "keine_externe_ki"`),
  `acquisition/imports.py:import_original:138` (`ctx.protection == "keine_externe_ki"`),
  `knowledge/articles.py:propose:1118` (`!= "standard"`); die „strengste Stufe“ als Position in einem Tupel
  an acht Stellen (`knowledge/store.py:1037, 1636, 1725`, `shared.py:49`, `articles.py:655`,
  `collections.py:273`, `export.py:660, 698`).
- **Beschreibung:** Welche Stufe was ausschließt, steht nicht an einer Stelle. Kommt `rein_lokal` hinzu
  (ADR-075, Schritt R1), lassen zwei der drei Stellen die strengere Stufe durch: `authorize` würde externe
  KI für `rein_lokal` erlauben, der Import die Erlaubnis für externe Verarbeitung annehmen.
- **Auswirkung:** heute keine; mit der nächsten Stufe fail-open.
- **Einfachste Lösung:** Eine Tabelle in `data/protection.py`: je Stufe, welche Wege sie zulässt, mit einer
  Ordnung der Stufen. `authorize`, der Import und `Articles.propose` fragen diese Tabelle; eine unbekannte
  oder neue Stufe lässt nichts zu, bis sie eingetragen ist.
- **Aufwand:** S.
- **Abhängigkeiten:** mit B-06 und B-07 in einer Änderung; Voraussetzung für R1.
- **Art:** Abweichung. **Schritt:** K1.
### B-09 · P2 · Schreibsperre sekundenlang; ein zweiter Schreiber scheitert unbehandelt

- **Einordnung:** bestätigt (Haltezeiten gemessen; das Scheitern nach 5 s am Code und in der Teilprüfung
  mit denselben Einstellungen nachgestellt).
- **Ort:** `knowledge/articles.py:set_status:1021–1036`; `knowledge/collections.py:approve:338–341`,
  `_write:481–502`; `knowledge/export.py:_record:560–565`; `knowledge/store.py:_db:657, 660` (`timeout=5`);
  `redaktion/app.py:_guarded:288–301`.
- **Beschreibung:** Freigabe und Export prüfen unter `BEGIN IMMEDIATE` alles erneut. Diese Schlussprüfung
  ist nach ADR-077 und ADR-078 gewollt. Sie besteht aber aus demselben vielfachen Wiederlesen wie in B-05,
  über neue Verbindungen und mit Lesezugriffen auf Originalspeicher, Fälle und andere Bereiche. Ein zweiter
  Schreiber wartet höchstens 5 s und erhält dann `sqlite3.OperationalError: database is locked`. Diese
  Ausnahme fängt kein Adapter: Die Redaktion antwortet mit HTTP 500 ohne Text, die Kommandozeile mit einem
  Traceback.
- **Nachweis** (Haltezeit der Schreibsperre je Vorgang):

  | Vorgang | Haltezeit |
  |---|---:|
  | Sammlung freigeben, 10 / 20 / 40 Teile (je 5 Passagen, 250 Aussagen im Bereich) | 3,0 s / 5,2 s / 12,7 s |
  | Sammlung exportieren, 5 / 10 / 20 Teile | 1,6 s / 3,2 s / 8,0 s |
  | Sammlung mit 20 Teilen freigeben, Datensatz „mittel“ (5.000 Aussagen im Bereich) | 14,5 s |
  | Artikel freigeben, 10.000 Dokumente im Bereich | 4,1 s |
  | Artikel exportieren, 10.000 Dokumente im Bereich | rund 10 s |

- **Auswirkung:** Heute begrenzt, weil eine Person arbeitet. Es trifft sie aber schon jetzt, wenn ein
  Hintergrundauftrag (Import, Export) und eine Anfrage gleichzeitig schreiben oder wenn die Kommandozeile
  neben der Redaktion läuft. Mit mehreren Benutzern (E) ist es ein Blocker.
- **Einfachste Lösung:** Zwei kleine Schritte jetzt, der Kern in D. (1) `sqlite3.OperationalError` „locked“
  in `_transaction` und `CaseStore._db` als `StoreError` mit lesbarem Text melden; die Adapter fangen
  `StoreError` bereits. (2) Die Haltezeit sinkt mit B-05 von selbst, weil dieselben Lesungen dann einmal
  statt vielfach laufen. **Keine zusätzlichen Sperren.** Der Kern, ein konsistenter Lesestand über mehrere
  Speicher für die Schlussprüfung, gehört zu D.
- **Aufwand:** Schritt 1 S.
- **Abhängigkeiten:** B-05; D.
- **Art:** Messbefund. **Schritt:** D; lesbare Meldung statt „database is locked“: K3a.
### B-10 · P2 · Zitatmuster mit exponentieller Laufzeit

- **Einordnung:** bestätigter Fehler (gemessen: `muster`).
- **Ort:** `documents/source_text.py:quote_pattern:135–136`; Aufrufer `knowledge/store.py:_check_quote`,
  `_erase_wording:2918`, `cases/report.py:Marks.resolve:259`.
- **Beschreibung:** Zwischen je zwei Zeichen eines Wortes fügt das Muster eine optionale Gruppe für
  Trennstrich und Zeilenumbruch ein. Enthält das Zitat selbst eine Folge von Bindestrichen, kann jede
  Gruppe den nächsten Bindestrich nehmen oder nicht; findet sich im Text keine vollständige Übereinstimmung,
  probiert die Regex-Maschine alle Kombinationen.
- **Nachweis:** Zitat mit 22 Bindestrichen rund 4 ms, mit 26 rund 30 ms, mit 30 rund 200 ms, mit 34 rund
  1,3 s (Mittel aus drei Läufen), also etwa Faktor 1,6 je Zeichen. Hochgerechnet: 40 Zeichen rund 30 s, 50
  Zeichen über eine Stunde.
- **Szenario:** Eine Textdatei mit Trennlinien aus Bindestrichen; ein Zitat, das eine solche Linie
  einschließt. Dasselbe Muster läuft beim Löschen über alle Freitexte, dort unter der Schreibsperre.
- **Auswirkung:** Die Redaktion rechnet in ihrer einzigen Ereignisschleife; sie steht, bis der Prozess
  beendet wird. Kein Datenabfluss. Für C2.4 wichtig: Dann schlägt ein Modell Zitate vor, also eine
  ungeprüfte Eingabe für genau diese Funktion.
- **Einfachste Lösung:** Keine optionale Trennstrich-Gruppe einfügen, wenn eines der beiden Nachbarzeichen
  selbst ein Bindestrich oder Trennzeichen ist; dazu eine Obergrenze für die Zitatlänge. Test mit einer
  Zeitgrenze, wie `tests/test_html_text.py::test_nested_details_and_long_runs_stay_linear`.
- **Aufwand:** S.
- **Abhängigkeiten:** keine.
- **Art:** Fehler. **Schritt:** K3a.
### B-11 · P2 · `cases.sqlite3` ohne `secure_delete`

- **Einordnung:** bestätigter Fehler in der festgelegten Laufzeitumgebung (nachgestellt: `falldatenbank`).
- **Ort:** `cases/store.py:_db:325–336` setzt nur `PRAGMA foreign_keys=ON`. Alle anderen Speicher setzen
  `secure_delete`.
- **Nachweis:** Mit dem von `uv` installierten Python 3.12.14 (SQLite 3.53.1, Vorgabe `secure_delete` aus)
  steht die überschriebene Begründung einer Entfernung weiter in den Bytes der Datei:
  ```
  forget_removal_reasons: 1 Begründung(en) überschrieben; in den Zeilen noch lesbar: False
  in den Bytes der Datei cases.sqlite3 noch enthalten: True (PRAGMA secure_delete einer neuen Verbindung: 0)
  ```
  Mit dem SQLite von Ubuntu (mit `SECURE_DELETE` gebaut) tritt es nicht auf; deshalb fällt es in manchen
  Umgebungen nicht auf.
- **Auswirkung:** Freitext, der beim Löschen eines Originals entfernt werden soll, bleibt in freien Seiten
  der Datei lesbar.
- **Einfachste Lösung:** `PRAGMA secure_delete=ON` in `CaseStore._db`; der Test
  `test_no_trace_of_the_text_is_left_inside_the_database_files` nimmt die Falldatenbank auf.
- **Aufwand:** S.
- **Art:** Fehler. **Schritt:** K2.


### B-12 · P2 · Exporte gelten nach einem Umzug als betroffen

- **Einordnung:** bestätigter Fehler (nachgestellt: `export-umzug`).
- **Ort:** `knowledge/export.py:479, 724`; `knowledge/collections.py:414`; Trigger
  `collection_exports_fixed` (hält `out_dir` fest); `docs/deployment.md:63`.
- **Beschreibung:** `exports.out_dir` und `collection_exports.out_dir` speichern den absoluten Pfad des
  Exportordners. Die Prüfung der Dateien sucht dort.
- **Nachweis:** Speicher und Exportordner gemeinsam verschoben:
  ```
  vor dem Umzug: ['Artikelexport: gilt True', 'Sammlungsexport: gilt True']
  nach dem Umzug: Artikelexport: gilt False – the export folder …/alt/store.exporte/artikel-0000 is gone
                  Sammlungsexport: gilt False – the export folder …/alt/store.exporte/sammlung-000 is gone
  ```
  `docs/deployment.md` behauptet: „The store contains no absolute paths, so it does not depend on where it is
  mounted.“
- **Auswirkung:** Nach dem Umzug auf einen neuen Rechner oder dem Umbenennen eines übergeordneten Ordners
  gilt jeder Export als betroffen, und zwar dauerhaft, weil der Pfad nicht geändert werden kann. Die
  Richtung ist sicher (nichts gilt fälschlich als gültig), die Aussage der Dokumentation ist falsch.
- **Einfachste Lösung:** Den Ordnernamen relativ zu einem zur Laufzeit konfigurierten Exportordner
  auflösen; einen fehlenden Ordner als „nicht gefunden (verschoben?)“ melden und von „inhaltlich betroffen“
  unterscheiden; die Dokumentation korrigieren.
- **Aufwand:** M.
- **Abhängigkeiten:** Sicherungs- und Migrationsformat.
- **Art:** Fehler. **Schritt:** D; Berichtigung von `deployment.md`: K2.
### B-13 · P2 · Sicherungsanleitung lässt die Arbeitsbereiche aus

- **Einordnung:** bestätigt (Dokumentation gelesen).
- **Ort:** `docs/deployment.md:44–51`.
- **Beschreibung:** Die Variante „konsistente SQLite-Kopie bei laufenden Schreibern“ sichert nur
  `index.sqlite3` und `objects/` des öffentlichen Bereichs. Unter `store/workspaces/` liegen je Bereich
  `wissen.sqlite3`, `cases.sqlite3`, `documents.sqlite3`, `graph.sqlite3`, die Textfassungen und das
  Manifest mit der Schutzstufe. Eine Anleitung für den Mac und für einen einzelnen Arbeitsbereich gibt es
  nicht.
- **Auswirkung:** Wer dieser Variante folgt, verliert die gesamte redaktionelle Arbeit. Für das Zielgerät
  (MacBook) fehlt jede Sicherungsanleitung; die Sicherung durch Time Machine ist nicht beschrieben und
  kopiert offene SQLite-Dateien ohne Abstimmung mit laufenden Schreibvorgängen.
- **Einfachste Lösung:** Die Anleitung korrigieren: alle Schreiber beenden und das ganze Verzeichnis
  kopieren, oder jede `*.sqlite3` mit `.backup` sichern; ein Abschnitt für den Mac; der Exportordner gehört
  dazu. Das eigentliche Sicherungsformat bleibt Schritt D.
- **Aufwand:** S.
- **Art:** Abweichung. **Schritt:** K2.
### B-14 · P2 · Drei Exportschreiber; Reste nach Abbruch

- **Einordnung:** bestätigt am Code (K7 des Voraudits, offen).
- **Ort:** `knowledge/export.py:export/_write/_record:479–503, 552–573`;
  `knowledge/collections.py:export/_write:414–432, 469–510`; `cases/package.py:_build:328–415`.
- **Beschreibung:** Artikelexport und Sammlungsexport enthalten dieselbe Abfolge (Zielordner prüfen,
  Zwischenordner, `fsync`, Eintrag und Verschieben in der Transaktion, Aufräumen) als Kopie, rund 45 Zeilen.
  Das Fallpaket schreibt ohne Zwischenordner direkt ins Ziel. Zwei Lücken sind allen gemeinsam:
  - Endet der Prozess, bleibt der Zwischenordner `.<name>.unfertig-*` mit dem ganzen Inhalt außerhalb des
    Speichers liegen; nichts räumt ihn später auf. Artikel-Exporte laufen in Hintergrund-Threads, die beim
    Beenden der Redaktion abbrechen.
  - Der Ordner wird vor dem `COMMIT` an seinen Platz verschoben. Ein Fehler im `COMMIT` wird behandelt
    (Test vorhanden); endet der Prozess genau dazwischen, steht ein vollständiger Export ohne Eintrag da,
    den das System später nie als betroffen erkennt. Das Fenster ist sehr klein.
- **Auswirkung:** Eine Korrektur muss an drei Stellen nachgezogen werden. Inhalte können außerhalb des
  Speichers liegen bleiben, ohne dass eine Löschung sie erreicht.
- **Einfachste Lösung:** Ein Modul „Export schreiben“ mit einer kleinen Schnittstelle (Dateien, Manifest,
  Eintrag), das alle drei benutzen; verwaiste Zwischenordner beim nächsten Export melden und entfernen. Mit
  zwei vorhandenen Adaptern und einem dritten ist die Naht echt, nicht hypothetisch.
- **Aufwand:** M.
- **Abhängigkeiten:** B-01 legt die Weitergabeprüfung zusammen; K7 war „vor Schritt F“ vereinbart.
- **Art:** Abweichung. **Schritt:** K1; ein gemeinsames Schreibmodul (K7): F.
### B-15 · P2 · Nachbarmodule arbeiten mit privaten Namen des Wissensspeichers

- **Einordnung:** bestätigt (gemessen: 107 Zugriffe in 15 Modulen, davon 63 innerhalb der Wissensebene).
- **Ort:** `knowledge/articles.py`, `knowledge/collections.py`, `knowledge/export.py` gegen
  `knowledge/store.py` (3.262 Zeilen); Abschnitt 2.4.
- **Beschreibung:** `Articles`, `Collections` und `Exporter` öffnen Verbindungen und Transaktionen des
  Wissensspeichers selbst und rufen dessen interne Entscheidungen (`_status_now`, `_basis_now`,
  `_permission`, `_block`). Die Naht zwischen den Modulen ist das Datenbankschema.
- **Auswirkung:** Eine Änderung an einer internen Funktion des Wissensspeichers kann drei Module brechen;
  Tests binden an dieselben Namen (161 Zugriffe auf private Attribute). Ein gemeinsamer Lesestand je
  Vorgang lässt sich nicht einführen, ohne alle vier Module anzufassen. Wer eine Entscheidung nachvollziehen
  will, etwa warum eine Freigabe nicht mehr gilt, muss sie durch vier Dateien verfolgen.
- **Einfachste Lösung:** Keine neue Schicht. Der Wissensspeicher erhält zwei kleine, öffentliche
  Schnittstellen, die es heute nur als private Sammlung gibt: die **Lesung** eines Vorgangs (B-05) und die
  **Entscheidung unter der Schreibsperre** (Schlussprüfung und Eintrag). Die Nachbarn benutzen nur noch
  diese. `store.py` nicht nach Zeilenzahl zerlegen; die Tiefe des Moduls ist gewollt.
- **Aufwand:** L, in Schritten.
- **Abhängigkeiten:** fällt mit B-05 Schritt 3 zusammen; D baut darauf.
- **Art:** Abweichung. **Schritt:** K3b; Rest: D.
### B-16 · P2 · Fachmodule bauen Bereich und Autorität selbst

- **Einordnung:** bestätigt am Code.
- **Ort:** `comparison/run.py:load:233–234`; `cases/package.py:_build:338–339, 365–366`;
  `knowledge/store.py:recompute_case:614–624`; `redaktion/research.py:_managing:77–83` mit
  `data/releases.py:revoke:265–280`.
- **Beschreibung:** `comparison.run` und `package.build` nehmen Speicherpfad, Bereichsnamen und Namen der
  Bedienperson entgegen und erzeugen daraus selbst Kontext und Autorität (`READ`, `PROCESS`). Eine vom
  Adapter enger gefasste Autorität erreicht sie nicht. Die Verwaltung von Recherchefreigaben prüft die
  Berechtigung nur im Handler der Redaktion; auf der Kommandozeile widerruft
  `knowledge research revoke ID --workspace A` jede Freigabe des Speichers.
- **Auswirkung:** Heute keine Umgehung, weil es eine Bedienperson gibt. Die für E geplante Rollenschicht
  „vor dem Kontext“ greift an diesen Stellen nicht; eine spätere Web-API müsste die Regeln neu schreiben.
- **Einfachste Lösung:** `run(order, ctx, authority)` und `build(…, ctx, authority)`; Freigabeverwaltung mit
  `authority.require(…)` und Bereichsprüfung im Fachmodul.
- **Aufwand:** M.
- **Art:** Abweichung. **Schritt:** K1; Freigabeverwaltung und Autorität im Fachmodul: E.
### B-17 · P2 · Artikelliste zeigt den vermerkten statt des geltenden Freigabestatus

- **Einordnung:** bestätigter Fehler (nachgestellt: `status-anzeige`).
- **Ort:** `redaktion/templates/articles.html.j2:10`, `overview.html.j2:18–23`; `redaktion/app.py:overview:309–315`.
- **Nachweis:** Nach der Sperre einer zitierten Aussage gilt die Freigabe nicht mehr
  (`Articles.approval(…)['holds'] = False`). Die Artikelliste zeigt weiter „freigegeben“; nur die Seite des
  Artikels nennt „gilt nicht mehr“. Die Übersicht zeigt den englischen Rohwert „approved“.
- **Auswirkung:** Ein Export wird weiterhin verweigert, es kann also nichts Falsches hinausgehen. Die Person
  sieht aber einen Stand, der nicht gilt. Für Sammlungen wurde genau das in C2.3 als Prüfpunkt korrigiert.
- **Einfachste Lösung:** Wie bei Sammlungen den geltenden Stand mitgeben und „vermerkt als freigegeben;
  Freigabe gilt nicht mehr“ anzeigen; in der Übersicht die deutschen Statusnamen übergeben.
- **Aufwand:** S.
- **Abhängigkeiten:** erst nach B-05, weil die geltende Freigabe je Artikel heute rund 9.000 Anweisungen
  kostet.
- **Art:** Fehler. **Schritt:** K3a.
### B-18 · P2 · Sammlungsfreigabe und -export laufen synchron in der Anfrage

- **Einordnung:** bestätigt (gemessen).
- **Ort:** `redaktion/collections.py:approve:92`, `release:112–127`; zum Vergleich der Artikelexport als
  Hintergrundauftrag `redaktion/writing.py:417–445`.
- **Beschreibung:** Die Handler sind `async` und rufen blockierende Fachfunktionen. Der Export einer
  Sammlung mit 20 Teilen dauert 24 s, die Freigabe einer mit 40 Teilen 28 s. In dieser Zeit beantwortet die
  Redaktion keine andere Anfrage, auch nicht die Fortschrittsseite eines laufenden Auftrags.
- **Einfachste Lösung:** Denselben Auftragsweg wie beim Artikelexport verwenden. Nach B-05 sinken die Zeiten
  deutlich; dann erneut bewerten.
- **Aufwand:** S bis M.
- **Art:** Messbefund. **Schritt:** K3a.
### B-19 · P2 · PDF-Textgewinnung ohne Grenze für Ausgabe und Speicher

- **Einordnung:** Prüfverdacht (Code gelesen, nicht mit einer präparierten Datei getestet).
- **Ort:** `documents/source_text.py:text_of:70–78`.
- **Beschreibung:** `pdftotext` läuft mit Argumentliste, Eingabe über die Standardeingabe und einer
  Zeitgrenze von 300 s. Die Ausgabe wird unbegrenzt in den Speicher gelesen; eine Grenze für den Speicher
  des Kindprozesses fehlt. AGENTS.md verlangt Größen- und Zeitgrenzen.
- **Auswirkung:** Ein PDF mit stark komprimierten Seiten kann den Speicher füllen oder die Redaktion bis zu
  fünf Minuten anhalten, wenn die Textgewinnung in der Anfrage statt im Auftrag läuft.
- **Einfachste Lösung:** Ausgabe mit Obergrenze lesen, Speicher- und Rechenzeitgrenze für den Kindprozess,
  Textgewinnung nur im Auftrag.
- **Aufwand:** S bis M.
- **Art:** Risiko. **Schritt:** K3a.
### B-20 · P2 · Lücken in Tests und CI

- **Einordnung:** bestätigt (Workflows und Tests gelesen; Laufzeiten gemessen).
- **Befunde im Einzelnen:**
  1. **Die CI läuft nicht auf `main`.** `ci.yml` reagiert auf Pull Requests, auf sieben Zweige
     `feat/mvp1-*`, die es nicht mehr gibt, und auf Handstart. Den Stand nach einem Merge prüft niemand
     automatisch.
  2. **Keine Sicht auf Laufzeiten, keine Zeitgrenze je Test.** Ein hängender Test verbraucht die ganzen 25
     Minuten.
  3. **Der macOS-Lauf kann nicht rot werden** (`mac-check.yml:74–77`, `set +e`), obwohl das Zielgerät ein
     Mac ist.
  4. **Für B-01 bis B-03 fehlten die Tests**: kein Test „Fallpaket ohne Stufe“, kein Test über alle
     Freitextspalten, kein Test für die Textdatei nach Abbruch. Für die Maskierung in Exportseiten gibt es
     keinen Negativtest (die Maskierung hält in meiner Probe).
  5. **13 Tests der eingefrorenen Prüfoberfläche laufen nirgends** (`streamlit` ist in keiner
     Abhängigkeitsgruppe); ein Test scheitert als root (`tests/test_protection.py:183–187`); der Vertragstest
     der Kommandozeile besteht unter dem festgelegten Python 3.12.14 und scheitert unter 3.12.3, das
     `requires-python` ebenfalls zulässt.
  6. **Kein suiteweiter Netzriegel**: Die Socket-Sperre gilt in 21 von 72 Modulen.
  7. **Testmodule dienen als Bibliotheken** (33 von 72 importieren aus anderen Testmodulen; längste Kette
     zehn Module). Migrationstests bauen alte Datenbanken aus heutigen Schemakonstanten; eine Änderung an
     einem historischen Schemaskript bliebe unbemerkt.
  8. **Echte Dokumente**: Für Aussagen und Zitate dienen zwei echte Dokumente. Die von AGENTS.md verlangten
     Prüfungen an mehreren echten Dokumenten sind aus dem Repository nicht wiederholbar.
- **Einfachste Lösung:** Punkte 1 bis 3 und 6 sind je eine kleine Änderung an den Workflows und an
  `tests/conftest.py`. Punkt 4 entsteht mit den Korrekturen von B-01 bis B-03. Punkt 7 schrittweise:
  gemeinsame Erbauer in ein Hilfspaket, je Schemaversion ein kleiner fester Datenbankauszug.
- **Zur Aufteilung der CI:** Abschnitt 6.9. Kurz: Die vier langsamsten Dateien brauchen zwei Drittel der
  Zeit; die Ursache ist B-05. Zuerst die Ursache beheben, dann messen, erst dann aufteilen.
- **Aufwand:** Punkte 1, 2, 3, 6 zusammen S; Punkt 7 M.
- **Art:** Abweichung. **Schritt:** K4.
### B-21 · P2 · Voraussetzungen für lokale KI fehlen im Protokoll und in den Aufträgen

- **Einordnung:** geplante Erweiterung; hier, weil C2.4 darauf aufbaut. Einordnung in den Abschnitten 10.2 und 12.
- **Ort:** `ai/model.py:OpenAICompatibleModel:202–260`; Tabelle `model_runs`; `redaktion/jobs.py`;
  `knowledge/store.py:propose:1205`.
- **Beschreibung:** Es gibt genau einen Modelladapter (OpenAI-kompatibel, `urllib`, Zeitgrenze 120 s, bis zu
  zwei Wiederholungen, stilles Umschalten von Parametern bei HTTP 400). Aufgerufen wird er nur von
  eingefrorenem Code. `KnowledgeStore.propose` und `Articles.propose(model_run=…)` haben außerhalb der
  Tests keinen Aufrufer. Im Protokoll `model_runs` fehlen Endpunkt, Dauer, Tokenzahlen, Kennung der
  Modelldatei, Seed, Kontextlänge, Fassung der Anweisung und Prüfsumme der Antwort. Aufträge der Redaktion
  kennen weder Abbruch noch Zeitgrenze noch Wiederaufnahme.
- **Positiv:** Die Trennung von Vorschlag und geprüftem Wissen ist im Schema angelegt: Ein Vorschlag eines
  Modells wird mit `origin = 'model'` gespeichert, ein Modell kann nichts Wörtliches anlegen und nichts
  ersetzen, und „verwendbar“ verlangt die Bestätigung einer Person.
- **Art:** geplante Erweiterung. **Schritt:** C2.4.
### B-22 · P3 · Eingefrorene Bausteine: 15 % des Codes, Neubewertung fällig

- **Einordnung:** technische Schuld (K8c des Voraudits).
- **Beschreibung:** 5.159 Quellzeilen, 5.051 Testzeilen und 3.613 Skriptzeilen sind eingefroren, aber
  installiert; die Befehle `analyze-original`, `report`, `review` und `gold` sind aufrufbar. Zwei der
  Sicherheitsbefunde (B-06, B-07) liegen in diesem Code. Aus aktivem Code führt keine Importkante in den
  Gold-, Prüf- und Evaluationsstrang.
- **Einfachste Lösung:** Vor C2.4 entscheiden, welche Teile C2.4 übernimmt (`ai/model.py`,
  `ai/evidence.py`) und in `docs/plan.md` wieder aktiv führt; den Rest als `archive/*`-Tag ablegen und vom
  Hauptzweig nehmen. Das entfernt rund 3.000 Quellzeilen und 3.500 Testzeilen.
- **Aufwand:** S bis M.
- **Art:** Abweichung. **Schritt:** K1; Archivierung des Rests: nach K4.
### B-23 · P3 · Seitengerüst, Statusvokabular, Meldungsübersetzung

- **Einordnung:** technische Schuld (K6 des Voraudits, offen).
- **Beschreibung:** Sieben Module bauen HTML von Hand, das Gerüst wird per `str.replace` nachbearbeitet,
  ein Sammlungsexport enthält zwei Gerüste. Der Status-Baustein wird an rund 35 Stellen von Hand gebaut;
  „gilt“ und „gültig“ bezeichnen dasselbe, „betroffen“ zweierlei. `redaktion/messages.py` übersetzt
  englische Fehlermeldungen des Fachcodes mit 167 Regex-Mustern in fester Reihenfolge; rund die Hälfte der
  168 Wortlaute von `KnowledgeError` hat kein Muster und erscheint englisch. 250 Tests binden an denselben
  Wortlaut.
- **Einfachste Lösung:** Ein Jinja-Makro für den Status mit einer Wortliste; Fehlercodes statt Wortlaut als
  Schnittstelle, beginnend bei den Meldungen, die in der Redaktion erreichbar sind. Kein neues Frontend.
- **Aufwand:** M.
- **Art:** Abweichung. **Schritt:** F.
### B-24 · P3 · Unveränderlichkeit nur für neuere Tabellen per Trigger

- **Einordnung:** technische Schuld.
- **Beschreibung:** Jede der 32 Tabellen schützt Kennung und Schlüssel per Trigger. Gegen Ändern und
  Löschen von Zeilen sind nur die Tabellen aus C2.1 bis C2.3 geschützt (`shares`, `claim_bases`,
  `basis_releases`, die vier Sammlungstabellen). Artikelfassungen, Freigabeereignisse, Passagenprüfungen,
  Aussagen, Belegstände und Prüfvermerke sind allein durch die Fachmodule geschützt.
- **Auswirkung:** Wer die Datei öffnen kann, kann ohnehin alles ändern; die Trigger schützen vor
  Programmierfehlern. Uneinheitlich ist, dass die Zusicherung „unveränderlich“ je Tabelle anders gedeckt
  ist.
- **Art:** Abweichung. **Schritt:** K2; übrige Tabellen: D.
### B-25 · P3 · Kleinere Lücken bei Abbruch und Dauerhaftigkeit

- **Einordnung:** teils bestätigt (Teilprüfung, mit nachgestelltem Fehlerfall für den ersten Punkt), teils
  Prüfverdacht.
- `data/original_store.py:put:399–414`: Scheitert der Eintrag, bleibt die Objektdatei ohne Zeile liegen;
  kein Befehl findet sie.
- Kein `fsync` des Verzeichnisses nach `os.replace` in `data/scope.py:214`, `data/releases.py:176`,
  `knowledge/store.py:1909`: Eine eben verschärfte Schutzstufe kann einen Stromausfall verlieren (abhängig
  vom Dateisystem).
- `knowledge/store.py:rebuild_claim_index:1869–1877`: Ein paralleles Löschen kann gelöschten Wortlaut
  wieder in den Suchindex schreiben; angezeigt wird er nicht, weil Treffer nachgeprüft werden.
- `redaktion/jobs.py`: keine Gesamtgrenze für gleichzeitige Aufträge, kein Abbruch.
- Lesende Seiten schreiben: `_sweep` vermerkt entzogene Belege beim Lesen und trägt die Bedienperson als
  Handelnde ein, obwohl das System feststellt.
- **Art:** Risiko. **Schritt:** K2; dauerhafte Aufträge: D.
### B-26 · P3 · Härtung der Redaktion

- **Einordnung:** bestätigt durch die Probe der Teilprüfung.
- Antworten ohne Sicherheitsköpfe: `/kern/*`, 404, 405, 400 der Host-Prüfung, 500.
- Ein Cookie, Token oder CSRF-Feld mit Nicht-ASCII-Zeichen führt zu 500 statt 403
  (`redaktion/app.py:219, 227, 257`).
- `?ok=` zeigt beliebigen, maskierten Text als Systemmeldung (`redaktion/app.py:166`); ausnutzbar nur über
  einen Link in einem importierten PDF.
- Formularfelder sind auf 1 MiB begrenzt, der Artikelimport erlaubt 2 MB: Ein importierter Artikel von
  1,5 MB lässt sich im Editor nicht speichern.
- **Art:** Fehler. **Schritt:** F.
### B-27 · P3 · Dokumentation weicht vom Code ab

- **Einordnung:** bestätigt.
- `docs/deployment.md:63`: „The store contains no absolute paths“ trifft nicht zu (B-12).
- `docs/architecture/decisions/README.md:78`: ADR-069 gilt als „aktiv (Redaktion)“; HTMX gibt es im Code
  nicht, die CSP erlaubt kein Skript.
- ADR-071 nennt „every way out“, zählt aber nur vier Wege auf (B-01).
- ADR-061: die Abschnitte zu Sicherung und Kontingenten haben keinen Code.
- `ci.yml` nennt als Grund für Poppler die Gold-Tests; tatsächlich brauchen es aktive Tests.
- **Art:** Abweichung. **Schritt:** K4.
### B-28 · P3 · Abhängigkeiten: kein Verfahren für bekannte Schwachstellen

- **Einordnung:** bestätigt.
- **Beschreibung:** Die Abhängigkeiten sind gering und sauber festgelegt: drei Laufzeitpakete (jinja2,
  lxml, truststore), drei für die Redaktion (starlette, uvicorn, python-multipart), exakte Versionen, 117
  gesperrte Pakete einschließlich der optionalen Gruppen für Docling und Einbettungen. Es fehlt ein Verfahren,
  das bekannte Schwachstellen meldet (kein Dependabot, kein `pip-audit`); im `pyproject.toml` fehlt die
  Lizenzangabe; die Basis-Images im Dockerfile sind nicht per Digest festgelegt.
- **Stand der Prüfung:** Eine Abfrage bekannter Schwachstellen habe ich in diesem Audit **nicht**
  durchgeführt: Sie hätte ein zusätzliches Werkzeug aus dem Netz verlangt, und dessen Ausführung war in
  dieser Sitzung nicht freigegeben. Der Eigentümer kann sie mit zwei Befehlen nachholen (Abschnitt 6.10).
- **Art:** Abweichung. **Schritt:** K4; festes Verfahren in der CI: F.
### B-29 · P2 · Bereinigung ändert historische Fassungen ohne eigenen Vermerk

- **Einordnung:** am Code bestätigt (Nachprüfung vom 28.11.), nicht nachgestellt.
- **Ort:** `knowledge/store.py:_erase_wording:2910–2962`, aufgerufen aus `_forget:2976` und `_delete_claim:2986`.
- **Beschreibung:** Beim Löschen ersetzt `_erase_wording` gelöschten Wortlaut in jeder Spalte von `WORDING`,
  auch in `article_versions.body`, `passages.text` und in den Manifesten vermerkter Exporte. Für Artikelfassungen
  und Passagen wird der SHA-256 neu berechnet; Freigaben und Passagenprüfungen, die an den alten Wert gebunden
  sind, gelten dadurch nicht mehr. Das ist die richtige Wirkung. Es fehlt aber ein Vermerk, **welche**
  Fassung, Passage oder welches Manifest wann und warum geändert wurde, mit dem alten und dem neuen
  SHA-256. Festgehalten ist nur die Sperre (`blocks`), nicht ihre Folgen.
- **Auswirkung:** Eine historische Fassung ändert sich, ohne dass Provenienz und Prüfspur das zeigen. Ein
  vermerkter Export und sein Manifest stimmen danach nicht mehr überein; das System meldet den Export als
  betroffen, kann aber nicht sagen, dass die Ursache eine Löschung war. Für die Löschgarantie ist das
  Verhalten richtig, für die Nachvollziehbarkeit nicht.
- **Zusammenhang:** Die Trigger der Sammlungstabellen verbieten Änderungen an `collection_versions.title` und
  `collection_events.purpose`. Nähme man diese Spalten für B-03 einfach in `WORDING` auf, bräche jede
  betroffene Löschung mit einem Triggerfehler ab. B-03, B-24 und B-29 brauchen deshalb eine gemeinsame Regel
  (Korrekturplan, K2).
- **Einfachste Lösung:** Jede Bereinigung schreibt je geänderter Zeile einen Vermerk (Tabelle, Kennung,
  Spalte, alter und neuer SHA-256, Anlass, Zeitpunkt); Trigger lassen genau diese Bereinigung zu und sonst
  keine Änderung.
- **Aufwand:** M.
- **Art:** Abweichung. **Schritt:** K2.

### B-30 · P2 · Bekannte Schwachstellen in optionalen Abhängigkeiten der Dokumentverarbeitung

- **Einordnung:** die Schwachstellen sind veröffentlicht (Abfrage vom 28.11., Anhang E). Erreichbarkeit am Code
  beurteilt, nicht ausgeführt: eine wahrscheinlich erreichbar (Pillow GHSA-78g4-xqwv-q3g8, High), die übrigen
  nach der Konfiguration nicht.
- **Ort:** `uv.lock`, Gruppen `documents` und `embeddings`; Gruppe `dev`.
- **Beschreibung:** In der Gruppe `documents` haben docling 2.95.0 (11 Einträge, behoben ab 2.118.1 bis
  2.132.0) und pillow 12.3.0 (über 40 Einträge, behoben in 13.0.0) bekannte Schwachstellen, darunter
  Pufferüberläufe beim Lesen präparierter Bilder und TIFF-Dateien. In der Gruppe `embeddings` hat
  transformers 5.8.1 zwei Einträge zu Dateischreibzugriffen. In der Gruppe `dev` hat pytest 8.3.5 einen
  Eintrag zu vorhersagbaren Verzeichnissen unter `/tmp`. Die Laufzeitgruppen (jinja2, lxml, truststore,
  starlette, uvicorn, python-multipart) haben keine Einträge.
- **Auswirkung:** Docling verarbeitet importierte, also nicht vertrauenswürdige Dokumente, auch vertrauliche.
  Mehrere Einträge betreffen Funktionen, die das Projekt ausdrücklich abschaltet (Nachladen aus dem Netz,
  externe Plugins); andere (Bildformate in Pillow) können beim Verarbeiten eines präparierten PDF erreicht
  werden. Ohne Prüfung der Aufrufwege ist das ein Risiko, kein bestätigter Fehler.
- **Einfachste Lösung:** die betroffenen Pakete auf die behobenen Versionen heben, sofern die Tests und die
  Docling-Messung grün bleiben; kein neues Paket. Die Abfrage als wiederholbares Skript festhalten.
- **Aufwand:** S bis M (je nach Verträglichkeit der neuen Docling-Version).
- **Art:** Risiko. **Schritt:** K0 (Pillow und Docling); übrige Pakete K4.
- **Stand K0: abgeschlossen** (PR #186, Merge-Commit `d519440` vom 28.11.2026; CI auf `main` grün; technische Abnahme am 29.11.2026; lokale
  Abnahme auf dem Mac noch ausstehend). Dabei gemessene, nicht durch K0 entstandene Qualitätsgrenzen der
  PDF-Extraktion: Issue #187. Ergebnis: Pillow 13.0.0, Docling 2.154.0, soupsieve 4.1.3. Die
  Abfrage aller Advisories ergab mehr als hier genannt (43 zu Docling, sieben davon mit 2.95.0 erreichbar); die
  vollständige Liste, der Vergleich der PDF-Extraktion beider Versionen, zwei dabei bestätigte und behobene
  Fehler der neuen Version (weiche Trennstriche im Text, Seitenzahlen als Absätze) und die verbleibenden
  Unterschiede stehen in [k0-dokumentverarbeitung.md](k0-dokumentverarbeitung.md).

## 9. Bewertung der technischen Schulden

Nicht jede Abweichung ist eine Schuld, die jetzt zu tilgen wäre. Die Tabelle trennt, was heute Zinsen
kostet, von dem, was bewusst zurückgestellt ist und warten kann.

| Schuld | Zinsen heute | Bewertung |
|---|---|---|
| Eine Verbindung je Hilfsaufruf, Status je Aussage einzeln, ganzer Bereich je Artikelfassung (B-05) | Seiten von 8 bis 40 s, Testsuite 12 Minuten, Sperrzeiten von Sekunden | **höchste Zinsen**; jeder weitere Schritt (C2.4, D, E) wird dadurch teurer |
| Lineare Suche nach einem Original (B-04) | Faktor 10 bis 20 auf jedem Statuspfad bei vielen Dokumenten | sofort tilgbar, eine Funktion |
| Durchgriff auf private Namen des Wissensspeichers (B-15) | jede Änderung an Statuslogik berührt vier Module und deren Tests | wächst mit jedem Schritt (72 → 107 in drei Tagen) |
| Drei Exportschreiber, zwei Weitergabeprüfungen (B-01, B-14) | ein bestätigter Sicherheitsfehler ist daraus entstanden | mit B-01 teilweise tilgen, Rest vor F |
| Von Hand gepflegte Listen (`WORDING`, Tabellen mit `uid`, Statusvokabular, Meldungsmuster) | ein bestätigter Löschfehler (B-03) | je Liste ein Test, der Vollständigkeit erzwingt |
| Stufenlogik mit Literalen (B-08) | heute keine | vor der nächsten Stufe tilgen, sonst fail-open |
| Eingefrorener Code (B-22) | 15 % mehr Code zu lesen; zwei Sicherheitsbefunde liegen darin | archivieren, was C2.4 nicht braucht |
| HTML von Hand, zwei Seitengerüste (B-23) | gering | bewusst bis F zurückgestellt; vertretbar |
| Connector-Interface (K5) | keine; seit dem Voraudit kein Connector geändert | bewusst zurückgestellt; erst mit R oder dem nächsten Connector |
| Testmodule als Bibliotheken, SQL in Tests (B-20) | Umbauten in der Wissensebene brechen viele Tests zugleich | schrittweise; nicht vor B-05, weil B-05 dieselben Stellen ändert |
| Dokumentationsumfang (13.710 Zeilen geltende Dokumentation, 78 ADRs, README 1.282 Zeilen) | drei nachweislich falsche oder veraltete Stellen | bei jeder Korrektur mitpflegen; keine neuen Dokumentarten |

**Gesamturteil.** Die Schulden sind überwiegend von einer Art: Entscheidungen werden an vielen Stellen
einzeln und wiederholt getroffen, statt einmal je Vorgang an einer Stelle. Das gilt für die Laufzeit (B-04,
B-05), für die Wege nach außen (B-01), für die Stufenlogik (B-08) und für das Löschen (B-03). Die
Fachregeln selbst sind sorgfältig und fail-closed gebaut; es fehlt die Bündelung. Eine Person mit
KI-Unterstützung kann das System in diesem Zustand weiter pflegen, aber nicht mehr lange in dem Tempo der
letzten drei Tage erweitern, ohne dass die Kosten je Änderung deutlich steigen.

**Wartbarkeit durch eine Person.** Dafür spricht: wenige Abhängigkeiten, kein Dienst, keine Schichten ohne
Zweck, starke Tests, eine einheitliche Sprache im Code. Dagegen spricht: eine Datei mit 3.262 Zeilen als
Dreh- und Angelpunkt ohne Schnittstelle zu ihren Nachbarn, 61 Funktionen mit einer Komplexität über 25, und
eine Testsuite, deren Laufzeit jede Änderung an der Wissensebene mit zwölf Minuten Wartezeit belegt.

## 10. Konkreter Maßnahmenplan

Der verbindliche Plan steht seit Fassung 2 in einem eigenen Dokument:
[korrekturplan-vor-c2-4.md](korrekturplan-vor-c2-4.md). Er enthält je Korrekturschritt den
Umsetzungsauftrag mit betroffenen Komponenten, nötigen Architekturentscheidungen, Risiken und
Abnahmekriterien. Die Zuordnung jedes Befundes steht in der Übersicht von Abschnitt 8.

### 10.1 Korrekturschritte vor C2.4

| Schritt | Ziel | Befunde | Vorbedingung |
|---|---|---|---|
| K0 | Erreichbare Schwachstelle in Pillow (über Docling). **Abgeschlossen** (PR #186) | B-30 (Teil) | – |
| K1 | Schutzgrenzen und Modellverarbeitung | B-01, B-06, B-07, B-08, B-14 (Reste nach Abbruch), B-16 (Teil), B-22 | Annahme von ADR-079 |
| K2 | Löschung und Wiederanlauf | B-02, B-03, B-11, B-13, B-24 (Teil), B-25, B-29 | Annahme von ADR-080 |
| K3a | Performance ohne Änderung der Transaktionsgrenzen | B-04, B-05 (Schritte 1, 2, 4, 5), B-09 (Meldung), B-10, B-17, B-18, B-19 | – |
| K3b | Vorgangsbezogener Lesestand | B-05 (Schritt 3), B-15 | gesonderte Architekturfreigabe; mit D, wenn K3a seine Abnahme besteht, sonst vor C2.4 |
| K4 | Abnahme, Tests, Abhängigkeiten, Dokumentation | B-20, B-27, B-28, B-30 (Rest) | jeder Schritt; abschließend auf macOS und dem Zielgerät |

Reihenfolge (Freigabe vom 28.11.): nacheinander K0, K1, K2, K3a, je ein Pull Request; K4 schließt jeden
Schritt ab und zusätzlich alle zusammen. ADR-079 (K1) und ADR-080 (K2) sind angenommen, aber nicht umgesetzt.

### 10.2 Später, mit dem jeweiligen Entwicklungsschritt

| Schritt | Befunde |
|---|---|
| C2.4 | B-21 (Protokoll der Modellläufe, Aufträge mit Abbruch und Zeitgrenze) |
| D | B-09 (konsistenter Lesestand über Speicher), B-12, B-15 (Rest), B-24 (übrige Tabellen), B-25 (dauerhafte Aufträge) |
| E | B-16 (Freigabeverwaltung und Autorität im Fachmodul) |
| F | B-14 (ein Schreibmodul, K7), B-23 (Seitengerüst, K6), B-26, B-28 (festes Verfahren) |
| R | Netzzugriffe der Connectoren über die Prüfstelle; Stufe `rein_lokal` |

### 10.3 Was die Korrekturschritte nicht tun

Keine neue Datenbank, kein neues Frontend, kein Agenten-Framework, keine neue Schicht und keine allgemeine
Neugestaltung. Jede Änderung an Transaktionsgrenzen braucht vorher eine Architekturfreigabe (K3b).

### 10.4 Spätere Optimierung bei nachgewiesenem Bedarf

| Maßnahme | Wann |
|---|---|
| CI in parallele Gruppen teilen | erst nach K3a neu messen; die heutige Laufzeit hat eine Ursache, die K3a behebt |
| Journal-Modus WAL | erst mit D, zusammen mit `secure_delete` bewertet; heute gibt es einen Schreiber |
| Volltextsuche: Prüfung der Treffer in einem Durchgang | wenn die Suche nach K3a bei 10.000 Dokumenten noch über einer Sekunde liegt (heute 4,9 s) |
| Vorberechnete Zähler für die Übersicht | nur wenn die Übersicht nach K3a und K3b noch zu langsam ist, und nur mit nachgewiesener Invalidierung bei jeder Sperre, Löschung, Stufenänderung und jedem Widerruf |
| Gemeinsame Erbauer für Tests, feste Altbestände für Migrationstests | nach K3b, weil K3b dieselben Tests berührt |
| PostgreSQL | nicht vor einem gemessenen Bedarf; Kriterien in Abschnitt 6.8 |

### 10.5 Nicht umsetzen

- **Dauerhafte Caches für Berechtigungen, Sperren, Schutzstufen, Freigabe- oder Teilungsstatus.** Die
  Messungen zeigen, dass die Kosten aus Wiederholung innerhalb eines Vorgangs stammen. Dafür genügt eine
  Lesung, die mit dem Vorgang endet. Ein Cache über Vorgänge hinweg bräuchte eine sichere Invalidierung
  über Bereichsgrenzen; die gibt es nicht.
- **Abschwächen der Schlussprüfung unter der Schreibsperre**, um schneller zu werden. Sie ist die
  Zusicherung aus ADR-077 und ADR-078.
- **Weitere einzelne Sperren vor Schritt D.**
- **PostgreSQL jetzt**, eine Repository- oder Service-Schicht, ein ORM, ein Framework für
  Abhängigkeitsinjektion, asynchrone Fachmodule. Kein Messwert spricht dafür.
- **`knowledge/store.py` nach Zeilenzahl zerlegen.** Das Modul ist tief; das Problem sind die fehlenden
  Schnittstellen zu den Nachbarn, nicht seine Länge.
- **Ein neues Frontend oder ein JavaScript-Framework.** Kein Befund verlangt es. HTMX nur, wenn eine
  konkrete Seite es braucht.
- **Die eingefrorenen Bausteine im Ganzen wieder aufnehmen** oder die aufgegebenen Ziele (automatische
  Stützungsprüfung als Ersatz für die Person) über C2.4 wieder einführen.

## 11. Verbleibende Risiken

Risiken, die auch nach den Maßnahmen aus 10.1 und 10.2 bestehen. Sie sind bekannt und für einen lokalen
Einzelplatz vertretbar, solange sie nicht aus dem Blick geraten.

| Risiko | Warum es bleibt | Womit es endet |
|---|---|---|
| Wer Zugriff auf die Dateien des Speichers hat, liest und ändert alles | kein Schutz gegen andere Prozesse und Benutzer des Rechners; keine Verschlüsselung im Speicher | E; bis dahin Festplattenverschlüsselung des Betriebssystems |
| Physische Reste gelöschter Inhalte | Sicherungen, Time Machine, Journale, Dateisystem- und SSD-Reste liegen außerhalb der Kontrolle | D (Sicherungsformat), dokumentierte Grenze |
| Inhalte in Exportordnern, Fallpaketen, Vergleichsseiten | liegen außerhalb des Speichers; eine Löschung oder ein Widerruf erreicht sie nicht, er markiert nur den Eintrag | F (Kanal für Rücknahme), dokumentierte Grenze |
| Sinngemäß wiederholter vertraulicher Inhalt in eigenen Worten | technisch nicht erkennbar; nur wörtliche Wiederholung ab 20 Zeichen wird erkannt | bleibt; Aufgabe der prüfenden Person |
| Semantische Stützung einer Aussage durch ihr Zitat | wird von einer Person entschieden, nicht maschinell geprüft | bleibt, gewollt (drei getrennte Prüfungen) |
| Suchanfragen an öffentliche Quellen verraten Rechercheinteresse | Connectoren fragen `authorize` nicht | R1 (ADR-075) |
| Ein Schreiber je Wissensdatenbank; lange Vorgänge blockieren andere | SQLite mit Schreibsperre je Datei | D; für eine Person ausreichend, sobald K3a und K3b die Haltezeiten senken |
| Schlussprüfung liest andere Bereiche ohne gemeinsamen Lesestand | ein Widerruf im Quellbereich genau zwischen Prüfung und `COMMIT` wird erst beim nächsten Lesen sichtbar | D; die Folge ist begrenzt, weil jede spätere Lesung den Export als betroffen meldet |
| Abhängigkeit von `pdftotext` (Poppler) und, für Docling und Einbettungen, von großen Fremdpaketen | Textgewinnung aus PDF ist darauf angewiesen | bleibt; Versionen sind festgelegt, Modelle werden nur lokal geladen |
| Geschwindigkeit der Entwicklung | 7.560 Quellzeilen in drei Tagen; drei Prüfrunden je Schritt haben die Fehler innerhalb der Schritte gefunden, nicht die an den Rändern (B-01, B-03) | ein Audit wie dieses nach jedem größeren Schritt; Vollständigkeitstests für handgepflegte Listen |

**Nicht geprüft oder nicht prüfbar in diesem Audit:**

- Verhalten auf dem Zielgerät (MacBook mit Apple Silicon, 32 GB). Alle Zeiten stammen von einem
  Linux-Rechner mit vier Kernen; die Anweisungszahlen sind übertragbar, die Zeiten nicht.
- Ob die bekannten Schwachstellen der optionalen Abhängigkeiten (B-30) in diesem System ausnutzbar sind.
- Docling und Einbettungsmodelle unter Last (die optionalen Gruppen waren nicht installiert).
- Verhalten echter Browser mit PDF-Dateien, die Skripte oder Formulare enthalten.
- Der große Datensatz mit 50.000 Aussagen, 1.000 Artikeln und 100 Sammlungen zu je 100 Teilen ließ sich mit
  dem heutigen Code nicht aufbauen (Abschnitt 6.2); die Werte dafür sind hochgerechnet und so
  gekennzeichnet.
- Der Bericht des Voraudits lag nicht als Datei vor (Abschnitt 3).
- Die Diagramme in Abschnitt 4 sind mit Mermaid 11.4.1 in Chromium gerendert und durchgesehen; wie die
  Ansicht von GitHub sie darstellt, ist nicht geprüft.

## 12. Empfehlung zur Freigabe von C2.4

**Empfehlung: C2.4 noch nicht freigeben.** Zuerst die Korrekturschritte K1, K2 und K3a umsetzen, jeden mit
Abnahme nach K4, und mit den vorhandenen Skripten nachmessen. K1 setzt eine Entscheidung des Eigentümers
über die Behandlung von Modellendpunkten voraus. Danach steht C2.4 nichts aus diesem Audit entgegen.

**Begründung.**

1. **C2.4 baut auf zwei Stellen auf, die heute nicht tragen.** „Lokale KI auch für vertrauliche Dokumente“
   setzt voraus, dass das System lokal von entfernt unterscheidet und jeden Modellaufruf vor dem Senden
   prüft. Beides ist nicht der Fall (B-06, B-07): Ein gelisteter Endpunkt wird nie geprüft, auch wenn er
   auf einer gemieteten Maschine liegt, und der vorhandene Modellweg kennt die Sperren nicht.
2. **C2.4 vervielfacht die Zahl der Aussagen, und die Kosten jeder Seite hängen an genau dieser Zahl.**
   Mit 500 Aussagen dauert die Übersicht 8 Sekunden, mit 5.000 Aussagen und 100 Artikeln über 4 Minuten
   (B-05). Ohne K3a macht der erste größere Lauf eines Modells die Redaktion unbenutzbar.
3. **Ein Modell liefert ungeprüfte Zitate an eine Funktion mit exponentieller Laufzeit** (B-10).
4. **Drei Zusicherungen, auf die sich eine Person bei vertraulichen Dokumenten verlässt, halten nicht
   vollständig** (B-01, B-02, B-03). Sie sollten stimmen, bevor mehr vertrauliches Material ins System
   kommt.

**Was dafür spricht, danach zügig weiterzugehen.** Der Kern ist tragfähig: Die Trennung von Vorschlag und
geprüftem Wissen ist im Schema angelegt (ein Modell kann nichts Wörtliches anlegen und nichts ersetzen;
verwendbar wird eine Aussage erst durch die Bestätigung einer Person). Die Schutzstufe wird entlang der
ganzen Kette vererbt. Die Tests fangen Wettläufe und Abbrüche. Es gibt keine überflüssige Infrastruktur.
C2.4 braucht deshalb keine neue Architektur, sondern die eine Prüfstelle aus K1 und ein vollständiges
Protokoll der Läufe (C2.4).

**Reihenfolge.** Siehe Abschnitt 10.1 und den [Korrekturplan](korrekturplan-vor-c2-4.md).

**Bedingungen, die ich für C2.4 selbst empfehle** (Vorschläge für den Umsetzungsauftrag):

- Jeder Modellaufruf wird vor dem Senden entschieden; ein Aufruf ohne Entscheidung ist technisch nicht
  möglich (die Prüfung sitzt im Adapter, nicht beim Aufrufer).
- Jede Ausgabe eines Modells ist ein Vorschlag mit Herkunft; nichts davon wird ohne Entscheidung einer
  Person verwendbar, und die drei Prüfungen (Zitat, Stützung, Bestätigung durch weitere Quellen) bleiben
  getrennt ausgewiesen.
- Ein Lauf ist abbrechbar, hat eine Zeitgrenze und hinterlässt nach einem Abbruch keinen halben Zustand.
- Das Protokoll eines Laufs reicht aus, um ihn nachzuvollziehen: Modell mit Kennung der Datei, Endpunkt,
  Parameter, Seed, Fassung der Anweisung, Prüfsummen von Eingabe und Antwort, Dauer.
- C2.4 fügt keine neue Abhängigkeit und keinen Dienst hinzu und keine Zugriffe auf private Namen des
  Wissensspeichers.
- Die Messung aus Abschnitt 6 wird nach C2.4 wiederholt, mit Vorschlägen im Datensatz.

### Bewertungen (Einschätzung)

Die Noten sind eine begründete Einschätzung, kein Messergebnis. Die Begründungen nennen die Befunde und
Messungen, auf die sie sich stützen; andere Prüfer können bei denselben Befunden zu anderen Noten kommen.
Skala 1 (unbrauchbar) bis 10 (vorbildlich), gemessen an den Architekturzielen des Auftrags: lokales
Einzelplatzsystem, eine Person mit KI-Unterstützung, vertrauliche Arbeitsbereiche.

| Kriterium | Note | Begründung |
|---|---:|---|
| Architekturqualität | 6 | Klarer Fachkern mit dünnen Adaptern, keine überflüssigen Schichten, eine zentrale Prüfstelle. Abzüge: Die Nachbarn des Wissensspeichers arbeiten mit dessen privaten Namen (107 Zugriffe), drei Exportschreiber, Zyklen zwischen Paketen, 15 % eingefrorener Code im Hauptzweig. |
| Sicherheit | 6 | Kein P0; fail-closed bei Stufe, Sperren, Teilungen; Redaktion sauber abgeschottet. Abzüge: vier Wege nach außen ohne Prüfstelle, zwei Lücken in der Löschung, gelistete Endpunkte ohne Prüfung. Alle drei sind eng begrenzt und mit kleinem Aufwand zu schließen. |
| Datenintegrität | 7 | Freigaben an Fassung, Zweck und Prüfsummen gebunden; Versionsprüfung in der Transaktion; Kennungen per Trigger geschützt; Migrationen in einer Transaktion. Abzüge: Unveränderlichkeit nur für neuere Tabellen erzwungen, kleine Fenster bei Abbruch, kein gemeinsamer Lesestand über Speicher. |
| Reproduzierbarkeit | 8 | Originale mit SHA-256, Textfassungen mit Werkzeug und Version, Belegstände, Manifeste mit Prüfsummen jeder Datei, exakt festgelegte Abhängigkeiten und Python-Version. Abzüge: absolute Exportpfade, unvollständiges Protokoll der Modellläufe. |
| Wartbarkeit | 5 | Wenige Abhängigkeiten, einheitliche Sprache, starke Tests. Abzüge: eine Datei mit 3.262 Zeilen ohne Schnittstelle zu ihren Nachbarn, 61 Funktionen mit Komplexität über 25, handgepflegte Listen, 167 Regex-Muster für Meldungen, 13.710 Zeilen geltende Dokumentation. |
| Performance | 3 | Gemessen: Seiten von 7 bis 9 s schon bei 500 Aussagen, über 4 Minuten bei 5.000; über 80 % der Anweisungen sind exakte Wiederholungen. Einzelvorgänge auf kleinen Daten sind schnell (Import 20 ms, eine Statusprüfung 12 ms). |
| Skalierbarkeit | 3 | Der mittlere Zieldatensatz ist nur mit Minuten Wartezeit bedienbar, der große ließ sich nicht aufbauen. Die Grenze liegt nicht bei SQLite (10.000 Dokumente ergeben 40 MiB), sondern im Zugriffsmuster; sie ist mit begrenztem Aufwand zu verschieben. |
| Testqualität | 7 | 1.971 Testfälle, Wettläufe und Abbrüche gezielt geprüft, Zusicherungen fast durchgehend belegt. Abzüge: Lücken an den Rändern (Wege nach außen, Vollständigkeit von Listen), Kopplung der Testmodule, CI läuft nicht auf `main`, keine Sicht auf Laufzeiten. |
| Betriebsfähigkeit | 5 | Läuft lokal und ohne Netz, klare Installation, Speicher und Code getrennt. Abzüge: keine Sicherungsanleitung für den Mac und eine fehlerhafte für Linux, Exporte überstehen keinen Umzug, lange Vorgänge ohne Fortschritt, Fehlermeldung „database is locked“ ungefiltert, kein Verfahren für Schwachstellen. |
| Erweiterbarkeit | 6 | Kontext und Autorität je Anfrage, versionierte Exportformate, dauerhafte Kennungen, Schema-Migrationen; D, E und F sind vorbereitet. Abzüge: Für C2.4 fehlt die Prüfstelle vor dem Senden, für R die Prüfung der Netzzugriffe, für E reichen zwei Fachmodule die Autorität nicht durch. |

## Anhang A: Messskripte und Messbedingungen

### Skripte

Alle Skripte liegen in `scripts/audit/` und ändern keine Datei des Pakets.

| Skript | Zweck |
|---|---|
| `measure.py build` | baut einen synthetischen Speicher **über die Fachmodule** (Importkern, `KnowledgeStore`, `Articles`, `Collections`, `Exporter`), in Phasen, fortsetzbar |
| `measure.py run` | misst je Vorgang Laufzeit, SQL-Anweisungen, PRAGMAs, exakte Wiederholungen, Verbindungen, häufigste Anweisung, Haltezeit der Schreibsperre |
| `measure.py scaling` | Messreihen: Zahl der Arbeitsbereiche, Größe eines Dokuments, Zahl der Aussagen im Bereich, Zahl der Teile einer Sammlung |
| `measure.py profile` | Profil eines Vorgangs (cProfile), gefiltert auf das Paket |
| `measure.py … --variant sha-index` | Gegenprobe zu B-04: ersetzt `find_by_sha` nur im Messprozess durch die Suche über den vorhandenen Index |
| `metrics.py code`, `metrics.py tests` | Kennzahlen aus dem Python-AST; mit `--junit` Laufzeiten je Testdatei |
| `reproduce.py` | zehn Nachstellungen zu den Befunden; jede baut einen Wegwerf-Speicher und gibt aus, was sie beobachtet |

Aufrufe, mit denen die Zahlen dieses Berichts entstanden sind:

```bash
uv run python scripts/audit/measure.py build --root /tmp/audit/klein/store --size klein
uv run python scripts/audit/measure.py run --root /tmp/audit/klein/store --repeat 3
OI_AUDIT_PLAIN=1 uv run python scripts/audit/measure.py run --root /tmp/audit/klein/store --repeat 3 --no-writes
uv run python scripts/audit/measure.py build --root /tmp/audit/mittel/store --size mittel
uv run python scripts/audit/measure.py run --root /tmp/audit/mittel/store --repeat 1 --only "…"
uv run python scripts/audit/measure.py build --root /tmp/audit/gross/store --size gross --phases workspaces,documents,claims,shares,articles,collections,exports
uv run python scripts/audit/measure.py run --root /tmp/audit/gross/store --repeat 1 --no-writes --variant sha-index --only "…"
uv run python scripts/audit/measure.py scaling --root /tmp/audit/skalierung --repeat 3
uv run python scripts/audit/metrics.py code
uv run pytest -q --durations=60 --junitxml=junit.xml && uv run python scripts/audit/metrics.py tests --junit junit.xml
uv run python scripts/audit/reproduce.py
```

### Was gezählt wird

- **Anweisung**: ein Aufruf von `execute`, `executemany` oder `executescript` auf einer Verbindung oder
  einem Cursor, einschließlich der PRAGMAs, die jede neue Verbindung ausführt. Gezählt wird durch eine
  Unterklasse von `sqlite3.Connection`, die das Skript über `sqlite3.connect` einsetzt.
- **Exakte Wiederholung**: eine Anweisung, deren Text und Parameter im selben gemessenen Vorgang schon
  einmal ausgeführt wurden. In einem Vorgang, der nichts schreibt, kann sich ihre Antwort innerhalb dieser
  Datenbank nicht geändert haben.
- **Haltezeit der Schreibsperre**: Zeit zwischen `BEGIN IMMEDIATE` und Ende der Transaktion in
  `KnowledgeStore._transaction`, summiert je Vorgang.
- **Zeiten** sind Wanduhrzeiten. Mit Zählung liegen sie höher als ohne; wo Zeiten ohne Zählung gemessen
  wurden (`OI_AUDIT_PLAIN=1`), steht es dabei.

### Synthetische Datensätze

Jeder Bereich enthält Textdokumente von rund 2.000 Zeichen mit sechs zitierbaren Sätzen. Jede Aussage hat
ein geprüftes Zitat und einen Prüfvermerk einer zweiten Person. Jeder Artikel hat fünf Passagen, die je eine
Aussage zitieren; jeder fünfte Artikel zitiert in der ersten Passage eine Teilung. Jeder Artikel ist
passagenweise geprüft und für einen Zweck freigegeben. Sammlungen bestehen aus freigegebenen
Artikelfassungen und sind freigegeben.

| | klein | mittel | groß (Vorgabe) | groß (erreicht) |
|---|---:|---:|---:|---:|
| Dokumente | 100 | 1.000 | 10.000 | 10.000 |
| Aussagen | 500 | 5.000 | 50.000 | 935 |
| Arbeitsbereiche | 3 | 10 | 50 | 50 |
| Teilungen in die Bibliothek | 4 | 36 | – | 196 |
| Artikel | 10 | 100 | 1.000 | 10 |
| Sammlungen | 1 | 10 | 100 | 1 |
| Teile je Sammlung | 5 | 20 | 100 | 5 |
| Exporte | 4 | 13 | – | 4 |

Die Messreihe zu den Teilen einer Sammlung reicht bis 40 Teile.

### Umgebung

- Rechner: virtuelle Maschine, Intel Xeon 2,3 GHz, 4 Kerne, 16 GB Arbeitsspeicher, Linux 6.18, Dateisystem
  ext4. **Nicht das Zielgerät.** Ein MacBook mit Apple Silicon rechnet je Kern deutlich schneller; die
  Anweisungszahlen gelten unverändert, die Zeiten nicht.
- Messläufe: Python 3.12.3 mit SQLite 3.45.1 (die vorhandene `.venv`). Testlauf und die Nachstellung
  `falldatenbank`: Python 3.12.14 mit SQLite 3.53.1, wie in `.python-version` festgelegt.
- Last: Aufbau und Messung der Datensätze „mittel“ und „groß“, die Messreihen und der Testlauf liefen
  teilweise gleichzeitig (bis zu vier Prozesse auf vier Kernen). Deren Zeiten sind deshalb Obergrenzen und
  nur untereinander vergleichbar. Die Zeiten des kleinen Datensatzes in Abschnitt 6.3 stammen aus einem
  eigenen Lauf ohne weitere Last.
- Journal-Modus `delete`, `synchronous=FULL`, wie vom Paket eingestellt.

### Was nicht gemessen wurde

- Der große Datensatz in voller Größe (Begründung in Abschnitt 6.2).
- Arbeitsspeicher je Vorgang, außer in der Messreihe zur Dokumentgröße; der höchste Speicherbedarf eines
  Messprozesses steht in Abschnitt 6.3.
- Textgewinnung aus PDF und Docling, Einbettungen und semantische Suche (die optionalen Gruppen sind nicht
  installiert; die Messung nutzt Textdateien).
- Gleichzeitige Benutzer. Die Haltezeiten der Schreibsperre sind gemessen, das Scheitern eines zweiten
  Schreibers ist nachgestellt, eine Lastmessung mit mehreren Schreibern gibt es nicht.

## Anhang B: Transaktionsgrenzen und Sperren

Für alle SQLite-Speicher gilt: Wartezeit auf eine Sperre 5 s (`timeout=5`), `isolation_level=None`,
Journal-Modus `delete` (kein WAL), `synchronous=FULL`, keine Wiederholung nach `SQLITE_BUSY`.

| Speicher | Verbindung | Schreibbeginn | Dateisperre | Haltedauer |
|---|---|---|---|---|
| `wissen.sqlite3` | `knowledge/store.py:_db`, je Hilfsaufruf neu; lesende Variante mit `mode=ro` | `_transaction`: `BEGIN IMMEDIATE` | Löschsperre geteilt bei Textfassung, Zuordnung, Entfernen; zwei Manifest-Sperren sortiert bei `share` | Millisekunden; **Sekunden** bei den Schlussprüfungen von Freigabe und Export (B-09) und beim Löschen über alle Freitexte |
| `wissen/texte/<sha>.txt` | Zwischendatei, `fsync`, `os.replace` | in der Transaktion des Wissensspeichers | Löschsperre geteilt | Millisekunden |
| `index.sqlite3`, `objects/` | `data/original_store.py:_db` | `BEGIN IMMEDIATE` in `put`, `delete`, `remove_unreferenced` | keine | `put` schreibt und prüft die Objektdatei unter der Schreibsperre |
| `cases.sqlite3` | `cases/store.py:_db` | meist Autocommit; `BEGIN IMMEDIATE` in `remove`, `delete`, `review` | Löschsperre geteilt in `add`, `remove`; exklusiv in `delete` | Millisekunden |
| `documents.sqlite3` | `documents/index.py:_db` | `BEGIN IMMEDIATE` | Löschsperre geteilt in `service.process` | Millisekunden bis Sekunden |
| `graph.sqlite3` | `graph/store.py:_db` | `BEGIN IMMEDIATE` je Import | Löschsperre geteilt | je Import |
| `aussagenindex.sqlite3` | `knowledge/claim_index.py:_db` | `rebuild` in einer Transaktion; `clear` mit `VACUUM` und Entfernen der Datei | keine | Millisekunden |
| `workspace.json` | atomarer Ersatz | – | `.workspace.lock` exklusiv in `set_protection` | Millisekunden |
| `research_releases/*.json` | atomarer Ersatz | – | `.releases.lock` | Millisekunden |
| `.deletion.lock` | `flock`, blockierend, ohne Zeitgrenze | – | exklusiv in `delete_original`, `purge_derived`, `CaseStore.delete` | die ganze Löschung über alle betroffenen Bereiche |
| `deletions/<rid>.json` | Zwischendatei, `fsync`, `os.replace`, `fsync` des Verzeichnisses | – | unter der exklusiven Löschsperre | – |

### Vorgänge über mehrere Speicher

| Vorgang | Schritte | Zustand nach einem Abbruch | Bereinigung |
|---|---|---|---|
| Import | Objektdatei und Zeile; danach als Auftrag Textfassung und Dokumentindex | Original ohne Text oder Index; Objektdatei ohne Zeile (B-25) | „verarbeiten“ in der Redaktion; für die Objektdatei keine |
| Original löschen | Löschsperre, Journal, Original löschen, je Bereich bereinigen, Journal entfernen | Journal bleibt offen; Textdatei kann bleiben (B-02) | `originals purge-derived --confirm` |
| Fall löschen | Fall-Transaktion, Wissensebene bereinigen, Abschluss vermerken | Fall weg, Name gesperrt | `case delete` erneut |
| Teilen, Artikel- und Sammlungsfreigabe | eine Transaktion im Wissensspeicher | alles oder nichts | – |
| Artikel- und Sammlungsexport | Vorprüfung; Zwischenordner; Transaktion mit Eintrag, Schlussprüfung, Verschieben, `COMMIT` | Zwischenordner verwaist oder fertiger Ordner ohne Eintrag (B-14) | bei Ausnahme wird aufgeräumt; nach Prozessende keine |
| Fallpaket | Dateien direkt in den Zielordner, danach Freigabe im Fall vermerken | Ordner ohne Vermerk | bei Ausnahme wird der Ordner geleert |
| Schutzstufe setzen | Sperre, neu lesen, atomar ersetzen | alter oder neuer Stand | nicht nötig |

### Was zu Schritt D gehört

1. Ein konsistenter Lesestand für Schlussprüfungen über mehrere Speicher (eigene Datenbank,
   Originalspeicher, Fälle, Quellbereiche von Teilungen), statt Wiederlesen unter der Schreibsperre. Das
   löst zugleich die Sperrzeiten aus B-09 und das Fenster der Schutzstufe über Bereiche, das ADR-078 nennt.
2. Ein gemeinsames Muster für „Datei plus Zeile“ (Objektdatei, Textdatei, Exportordner): Vorhaben vermerken,
   ausführen, beim Start aufräumen, so wie es heute nur das Löschjournal tut.
3. Die Entscheidung über den Journal-Modus (WAL) zusammen mit `secure_delete` und den nur lesenden
   Verbindungen, nicht als Einzelumstellung: Mit WAL bliebe gelöschter Inhalt bis zum Checkpoint in der
   `-wal`-Datei.
4. Dauerhafte Aufträge mit Abbruch, Zeitgrenze und Wiederaufnahme; eine Zeitgrenze für die Löschsperre.

**Empfehlung:** Bis D keine weiteren einzelnen Sperren einführen. Die zwei Korrekturen, die jetzt möglich
sind (lesbare Meldung statt „database is locked“, kürzere Haltezeit durch weniger Wiederholung), ändern die
Sperrordnung nicht.

## Anhang C: Zusicherungen und die Tests, die sie belegen

Je Zusicherung bis zu drei Tests; alle genannten Tests existieren auf `e29a6c6` (maschinell geprüft).
„Abdeckung“ bewertet, ob auch der Negativfall und die Ränder geprüft sind.

| Zusicherung | Tests (Auswahl) | Abdeckung |
|---|---|---|
| Zitatprüfung gegen die gespeicherte Textfassung | `test_html_text::test_a_quote_with_added_or_changed_words_is_refused`, `test_knowledge::test_a_quote_that_is_not_found_leaves_a_hypothesis` | gut |
| Verwendbar nur mit geprüftem Beleg und Entscheidung einer Person | `test_knowledge::test_a_confirmation_needs_technically_verified_evidence_while_doubts_can_be_recorded_before`, `test_review_effort::test_a_paraphrase_summary_interpretation_or_unknown_rendering_needs_a_person` | gut |
| Entscheidung an den Belegstand gebunden | `test_knowledge::test_new_evidence_makes_a_confirmation_lapse`, `test_review_effort::test_every_change_of_evidence_ends_an_earlier_confirmation` | gut |
| Gesperrtes Original wird nirgends gezeigt | `test_protection_consolidated::test_a_public_block_closes_every_access_from_a_workspace`, `test_library_protection::test_no_search_mode_shows_a_blocked_original` | gut für die Lesewege der Wissensebene; **`analyze-original` fehlt (B-06)** |
| Löschen bereinigt alle abgeleiteten Speicher, auch nach Abbruch | `test_deletion::test_deleting_a_public_original_cleans_every_derived_store_in_every_workspace`, `test_deletion::test_a_process_that_dies_between_writing_and_committing_leaves_nothing_after_the_deletion` | gut für die Datenbanken; **Textdatei nach Abbruch fehlt (B-02)** |
| Gelöschter Wortlaut verschwindet aus allen Freitexten | `test_deletion::test_repeated_wording_is_erased_and_verbatim_claims_go_with_their_source_reference`, `test_topics_protection::test_deleted_wording_is_erased_from_removal_reasons_too` | **teilweise**: kein Test über alle Spalten (B-03) |
| Kein Lesen fremder Bereiche außer über Freigabe oder Teilung | `test_scope::test_private_originals_are_unreachable_from_public_and_other_workspaces`, `test_research::test_without_a_release_no_other_workspace_is_searched_counted_or_named` | gut |
| Recherchefreigabe zweckgebunden, befristet, widerrufbar | `test_research::test_a_revocation_and_an_expiry_hold_at_the_next_search`, `test_research::test_a_release_revoked_while_the_page_is_put_together_leaves_nothing_of_it_in_the_answer` | gut |
| Teilung: live gelesen, Widerruf wirkt sofort | `test_shares::test_a_revocation_during_a_read_leaves_nothing_of_the_claim_in_the_answer`, `test_shares::test_a_changed_evidence_state_ends_the_share_until_the_claim_is_shared_again` | gut |
| Kein fremder Wortlaut im Zielbereich | `test_shared_use::test_a_text_that_repeats_the_shared_wording_is_not_stored`, `test_shared_use::test_a_corrected_claim_does_not_repeat_the_shared_wording` | gut (wörtlich ab 20 Zeichen) |
| Grundlage ist kein Beleg; Entscheidung an den Belegstand gebunden | `test_shared_use::test_a_basis_is_not_evidence`, `test_shared_use::test_only_a_persons_decision_under_stated_conditions_releases_a_claim_from_an_ended_basis` | gut |
| Strengste Schutzstufe entlang aller Ketten | `test_shared_use::test_a_basis_without_a_recorded_level_counts_as_the_strictest_everywhere`, `test_collections::test_the_strictest_level_of_the_parts_holds_for_the_collection` | gut |
| Unbekannte Stufe lässt nichts hinaus | `test_protection::test_without_a_level_nothing_leaves_the_workspace`, `test_protection::test_an_unknown_level_in_the_manifest_counts_as_none`, `test_redaktion_writing::test_without_a_protection_level_nothing_is_exported_until_the_operator_sets_one` | **nur für Artikel- und Sammlungsexport; Fallpaket, Vergleich, Originalkopie fehlen (B-01)** |
| Externe Modellverarbeitung nur mit Zustimmung, Quellregel, Stufe | `test_knowledge::test_an_external_model_run_is_stored_only_where_every_original_and_the_operator_permit_it`, `test_shared_rules::test_an_internal_document_with_any_public_address_is_not_released_for_external_ai` | Ablehnung gut; **gelisteter Endpunkt ungeprüft (B-07)** |
| Passagenprüfung und Freigabe gebunden an Text, Belegstände, Fassung, Zweck | `test_articles::test_a_review_holds_for_unchanged_text_context_and_evidence_and_lapses_otherwise`, `test_shared_use::test_a_basis_changed_between_review_and_approval_stops_the_approval` | gut |
| Versionsprüfung in der Transaktion | `test_shared_rules::test_the_version_check_is_made_in_the_transaction_that_stores_the_change`, `test_collections::test_a_withdrawal_is_bound_to_the_version_the_person_saw` | Artikel gut, Sammlungen teilweise |
| Export ganz oder gar nicht, mit Schlussprüfung | `test_export::test_a_failure_while_writing_leaves_no_folder_and_no_recorded_export`, `test_shared_use::test_a_share_revoked_while_an_approval_or_export_is_made_stops_it` | gut; Prozessende zwischen Verschieben und `COMMIT` ungeprüft (B-14) |
| Sammlung nie mehr Rechte als ihre Teile | `test_collections::test_parts_approved_for_different_purposes_do_not_make_a_collection_approvable`, `test_collections::test_an_approval_is_bound_to_version_order_parts_and_purpose` | gut |
| Dauerhafte Kennungen | `test_knowledge::test_replace_cannot_swap_a_stored_row_and_its_uid`, `test_knowledge::test_every_unique_key_of_the_schema_is_guarded_against_replace` | gut |
| Unveränderlichkeit historischer Fassungen | `test_collections::test_nothing_of_a_collection_is_changed_or_deleted`, `test_shares::test_a_revocation_holds_at_the_next_read_and_is_recorded_for_good` | **teilweise**: nur Tabellen aus C2.1 bis C2.3 (B-24) |
| Migrationen in einer Transaktion, wiederholbar | `test_knowledge::test_the_migration_from_v4_keeps_every_row_and_value_and_can_run_again`, `test_knowledge::test_an_interrupted_migration_leaves_the_database_as_it_was` | gut; alte Datenbanken entstehen aus heutigen Konstanten (B-20) |
| Dieselben Regeln über alle Zugangswege | `test_shared_rules::test_protected_content_cannot_be_changed_through_any_entry_point`, `test_collections::test_the_command_line_and_the_redaktion_decide_as_the_functions_do` | gut, von Hand aufgezählt |
| Sicheres XML | `test_xml_safety::test_dtd_and_entity_declarations_are_refused_before_parsing`, `test_xml_safety::test_resource_limits_are_enforced` | gut; Rechtsprechungs-Connector ohne feindliches XML im Test |
| Web-Sicherheit der Redaktion | `test_redaktion::test_a_form_needs_the_csrf_token_and_the_same_origin`, `test_redaktion_writing::test_a_symbolic_link_cannot_lead_the_export_out_of_the_export_folder` | Redaktion gut; **Maskierung in Exportseiten ohne Test** (B-20) |
| Regeln des Importkerns | `test_shared_rules::test_the_import_core_applies_every_rule_before_anything_is_stored`, `test_redaktion_sources::test_external_ai_follows_the_import_core` | gut |
| Weitergaberegeln der Quellen | `test_export::test_an_internal_upload_without_a_public_origin_is_not_passed_on`, `test_source_rules::test_a_ban_on_any_copy_holds_for_all_copies_a_context_can_read` | gut für den Artikelexport; **Fallpaket fehlt (B-01)** |
| Vertrag der Kommandozeile | `test_cli_contract::test_cli_contract_is_unchanged`, `test_cli_contract::test_exit_codes_are_shared` | Befehle und Exit-Codes gut; Ausgabeformate nicht festgehalten |
| Suche zeigt nichts Gesperrtes, auch nicht über Zahlen | `test_library_protection::test_a_filter_restricts_the_search_before_its_limit`, `test_research::test_a_source_blocked_afterwards_vanishes_from_hits_numbers_and_facets_without_rebuilding` | gut |
| Speicher anlegen und migrieren unter mehreren Prozessen | `test_store_schema_processes::test_processes_migrate_every_older_store_exactly_once`, `test_deletion::test_a_running_deletion_keeps_its_journal_while_another_process_resumes` | gut |

**Bewertung.** Die Tests sind stark an den Stellen, an denen die Entwicklung der letzten Schritte geprüft
wurde: Wettläufe zwischen Prüfung und Freigabe, Widerruf während des Lesens, Migrationen. Rund 45 Tests
schieben an einer festgelegten Stelle eine Änderung ein und prüfen, dass die Schlussprüfung sie bemerkt; das
ist für diese Art von Zusicherung der richtige Weg. Die Lücken liegen an den Rändern des Systems: Wege nach
außen, die nicht zum Wissensexport gehören, und Vollständigkeit über Listen, die von Hand gepflegt werden
(`WORDING`).

## Anhang D: Bestandsaufnahme aller Wege aus einem Arbeitsbereich

Erstellt in der Nachprüfung vom 28.11. aus einer Durchsicht aller Stellen im Paket, die Dateien schreiben
(`write_text`, `write_bytes`, `open(…, "w")`, `os.replace`, `shutil.copy`), Prozesse starten, das Netz
erreichen oder in der Redaktion Inhalte ausliefern, ergänzt um die Teilprüfungen. „Prüfstelle“ meint
`data/protection.py:authorize`. Spalte „Stufe“: ob eine fehlende, unbekannte oder strengere Schutzstufe
diesen Weg sperrt. Pfade relativ zu `src/open_intelligence/`.

**Wege, auf denen Inhalte den Arbeitsbereich verlassen**

| Weg | Einstieg | Was hinausgeht | Prüfstelle | Stufe | Sperren und Kopien | Abbruch, Reste | Befund, Schritt |
|---|---|---|---|---|---|---|---|
| Artikelexport | `knowledge/export.py:export`; CLI; Redaktion als Auftrag | HTML, Manifest | ja, Vorprüfung und Schlussprüfung | ja, vererbt | ja, alle Kopien | Zwischenordner bleibt nach Prozessende | B-14, K1 |
| Sammlungsexport | `knowledge/collections.py:export`; CLI; Redaktion synchron | HTML je Teil, Manifest | ja, je Teil | ja, strengste der Teile | ja | wie oben | B-14, K1 |
| Fallpaket | `cases/package.py:build`; `case package` | Seiten, vollständige amtliche Originale, Ausschnitte anderer, Berichte, Freigabevermerk | **nein** | **nein** | Leserecht und Volltextverbot; Weitergaberegel für interne Uploads fehlt | schreibt direkt ins Ziel; bei Ausnahme geleert | B-01, K1 |
| Vergleichsseiten | `comparison/cli.py:execute`; `compare --out`, `case compare` | voller Text jeder Quelle | **nein** | **nein** | nur Leserecht; Volltextverbot nicht beachtet | direkt ins Ziel | B-01, K1 |
| Kopie eines Originals | `acquisition/originals_cli.py:190–206`; `originals export` | Bytes des Originals | **nein** | **nein** | nur Leserecht | Zwischendatei, atomar | B-01, K1 |
| FtM-Export | `graph/cli.py:264–273`; `graph export-ftm` | Entitäten aus Originalen | **nein** | **nein** | Quellregeln je Erfassung; Sperren der Wissensebene nicht | direkt ins Ziel | B-01, K1 |
| Abdeckungsseite | `cases/cli.py:499`; `case coverage --out` | Namen von Organisationen, Suchen, Fallmitglieder | **nein** | **nein** | – | direkt | B-01, K1 |
| Auftragsdatei | `cases/cli.py:509`; `case order --output` | Bezeichnungen, SHA-256, Links, Notizen der Mitglieder | **nein** | **nein** | – | direkt | B-01, K1 |
| Vorschau, Arbeitsfassung (Kommandozeile) | `knowledge/cli.py:838`, `export.py:preview:450` | Artikeltext, wahlweise Kommentare | **nein** | **nein** | Sichtbarkeit (verborgene Passagen) | direkt | B-01, K1 (Entscheidung: prüfen oder ausdrücklich als intern) |
| Vorschau, Markdown-Download (Redaktion) | `redaktion/writing.py:370, 378` | wie oben, als Download im Browser | **nein** | **nein** | Sichtbarkeit | – | B-01, K1 (wie oben) |
| Teilung | `knowledge/store.py:share`, `knowledge/shared.py` | eine Aussage, live gelesen | ja (eigene Prüfung) | ja | ja | eine Transaktion | – |
| Recherchefreigabe | `knowledge/research.py`, `data/releases.py` | Treffer aus freigegebenen Bereichen | ja (eigene Prüfung) | ja, Bereich ohne Stufe ausgeschlossen | ja | – | – |
| Externer Modellaufruf, Endpunkt nicht gelistet | `ai/cli.py` (`analyze-original`), `reports/cli.py` (eingefroren) | Textausschnitte | ja, vor jeder Anfrage | ja | **eine Kopie, keine Sperren** (`analyze-original`) | Ergebnisdatei `.tmp` | B-06, K1 |
| Modellaufruf, Endpunkt gelistet | `ai/cli.py:279, 395`, `reports/cli.py:211` | Textausschnitte | **nein** | **nein** | **nein** | wie oben | B-07, K1 |
| Modellvorschläge speichern | `KnowledgeStore.propose`, `Articles.propose(model_run=…)` | nichts (Prüfung nach dem Lauf) | ja, nachträglich | teils (Literal) | ja | – | B-08, K1; Aufrufer erst in C2.4 |
| Berichtsexport | `reports/cli.py` (`report --out-dir`, eingefroren) | Bericht mit Zitaten | **nein** (kein `Way.EXPORT`) | **nein** | Sperren beim Suchen | exklusives Anlegen | B-01, B-22, K1 |
| Connector-Abrufe | `acquisition/http.py`, `case collect` | Suchbegriffe, Kennungen | **nein** | **nein** | – | – | geplant mit R1 (ADR-075) |
| Git-Push der Bewertungen | `review/gitsync.py:172` (eingefroren) | Bewertungen des Goldkorpus | **nein** | – | – | – | B-22, K1 (Entscheidung zu eingefrorenen Wegen) |

**Keine Wege nach außen, aber zu beachten**

| Stelle | Was geschieht | Bewertung |
|---|---|---|
| Anzeige eines Originals in der Redaktion (`redaktion/app.py:517, 523`) | Bytes an den lokalen Browser, `Cache-Control: no-store` | Anzeige für die Bedienperson; der Browser kann speichern |
| Hintergrundaufträge (`redaktion/jobs.py`) | Import, Vorprüfung, Artikelexport im selben Prozess | gleiche Prüfungen wie die Anfrage; ein abgebrochener Export hinterlässt seinen Zwischenordner |
| `pdftotext` (`documents/source_text.py:74`) | PDF über die Standardeingabe | keine Kopie außerhalb des Bereichs |
| Chrome für den PDF-Druck (`cases/report.py:428`) | temporäres Profil unter `/tmp`, Seite als `file://`-Adresse | **nicht geprüft**, ob Chrome Seiteninhalte im Profil oder Cache ablegt; Hintergrundnetz ist abgeschaltet, sonstiges Netz nicht |
| Docling (`documents/extract.py`) | Verarbeitung im Prozess, offline | **nicht geprüft**, ob Docling bei DOCX, XLSX oder PPTX temporäre Dateien außerhalb des Bereichs anlegt |
| Analyseergebnisse, Berichtsdatensätze | `.tmp`-Dateien im Bereich, danach `os.replace` | nach einem Abbruch erfasst eine Löschung sie nicht (B-25, K2) |
| Goldkorpus-Zwischenspeicher (`review/gold.py:784–852`, eingefroren) | Originale des öffentlichen Goldkorpus aus einem eigenen Speicher | keine Inhalte eines Arbeitsbereichs |
| Ausgabe auf dem Terminal (`--json`, Listen) | Inhalte auf stdout | lokal; die Bedienperson entscheidet über die Weiterleitung |
| Protokolle | nur stderr, keine Datei | in Ordnung |

**Verantwortungsgrenzen.** Ergänzt am 28.11. nach der Architekturfreigabe; verbindlich festgelegt in
[ADR-079](../architecture/decisions/0079-one-decision-for-every-way-out-and-model-endpoint-classes.md), Abschnitt 8.

| Bereich | Verantwortung des Systems | Verantwortung der Bedienperson |
|---|---|---|
| Speicherverzeichnis mit Zwischenablage | Stufen, Sperren, Löschung, Entscheidungen | Speicher nicht in synchronisierten oder ungewollt gesicherten Ordnern; Festplattenverschlüsselung |
| Zielverzeichnisse von Ausgaben | Entscheidung und Bescheid bis zum Verschieben | alles danach: Kopien, Synchronisierung, Weitergabe, Löschung |
| Modellendpunkte | Klasse, technische Prüfung, Entscheidung vor jeder Anfrage, Protokoll | die betrieblichen Sicherungen für lokale Verarbeitung; eine Schleifenadresse und eine Erklärung allein garantieren keine lokale Verarbeitung |
| Terminal | zeigt, was der Befehl zeigt | Umleitung, Protokolle, Bildschirmfreigabe |
| Browser der Redaktion | `no-store`, CSP, keine Skripte; Downloads sind entschiedene Wege | was der Browser behält |
| Chrome-PDF-Druck | Profil, Cache, Absturzdaten und temporäre Dateien in der Zwischenablage des Speichers, werden mit ihr entfernt; Netzanfragen der Seite auf einen geschlossenen lokalen Port gelenkt | – (untersucht unter Linux mit einer Chrome-Version, Nachtrag »Annahme von Prüfpunkt 3 … Abschlussarbeiten«; Browsereinstellung, keine erzwungene Isolation) |
| Docling und andere Dokumentbibliotheken | offline, im Prozess | – (untersucht für PDF in K0, für DOCX, XLSX, PPTX in K1 unter Linux; andere Bibliotheken und Formate nicht) |
| Temporäres Verzeichnis des Systems | wird für Inhalte nicht benutzt (seit K1 auch nicht mehr vom Chrome-Druck; nur noch eingefrorene Module, Test) | – |
| Protokolle | nur stderr, keine Inhalte außer Meldungen | wohin stderr geht |
| Synchronisierungs- und Sicherungsdienste | lehnt erkannte synchronisierte Ziele bei `keine_externe_ki` ab, warnt bei synchronisiertem Speicher (beides heuristisch, Ziel nach K1) | welche Ordner synchronisiert werden; Sicherungen (D) |

**Ergebnis.** Von 18 Wegen nach außen fragen heute 4 eine Prüfstelle vollständig (Artikel- und
Sammlungsexport, Teilung, Recherchefreigabe). 2 fragen sie unvollständig: der externe Modellaufruf
(vollständig im Berichtsweg, in `analyze-original` nur mit einer Kopie und ohne Sperren) und das Speichern
von Modellvorschlägen (erst nach dem Lauf). 12 fragen sie nicht. Davon sind die Connector-Abrufe
ausdrücklich für R1 geplant, und der Git-Push der Bewertungen enthält keine Inhalte eines Arbeitsbereichs.

**Nachtrag K1: Bestandsaufnahme am Code vom 29.11.2026** (Stand `main`, Commit `6056165`). Vor der Umsetzung
von K1 wurde die Liste nicht aus dieser Tabelle, sondern aus dem Quelltext neu gewonnen: Ein Scan
(`tests/ways_scan.py`) erfasst in jedem Modul des Pakets die Aufrufe, die Dateien schreiben, Prozesse starten,
Netzmodule einbinden, HTTP-Antworten erzeugen, eine Datenbank öffnen oder Code dynamisch erreichen. 39 Module
haben solche Aufrufe. Jedes ist entweder einem Weg
in `data/protection.py:WAYS` zugeordnet oder mit Begründung als Stelle geführt, die im Speicher bleibt
(`tests/test_ways_out.py`). Die Zahl der Aufrufe je Modul ist festgehalten: Ein neuer Aufrufer in einem schon
bekannten Modul ändert die Zahl und lässt den Test scheitern, bis er eingeordnet ist.

Ergebnis gegenüber der Tabelle oben:

- Die 18 Wege bestehen alle weiter und an den genannten Stellen. Zeilenangaben haben sich teils verschoben.
- **Ein weiterer Weg (19):** `evaluation … --out` (eingefroren, `evaluation/__main__.py`) schreibt das Ergebnis
  eines Vergleichslaufs als Datei an einen frei gewählten Ort, ohne Prüfstelle. Untersucht:
  - **Herkunft:** eine Indexdatei der Dokumentverarbeitung, die die Bedienperson mit ihrem Pfad nennt
    (`comparable.snapshot`, `comparable.coverage`; nur lesend). Das Werkzeug arbeitet außerhalb jedes
    Arbeitsbereichskontexts; der Index kann der eines Arbeitsbereichs sein.
  - **Inhalt:** Zahl der Chunks, Dokumente und Erfassungen, die Bereichskennung des Index, die Namen der
    Anbieter, je eine Prüfsumme über alle Chunks, alle Dokumente und alle Erfassungen, Angaben zu den Vektoren
    (Modellname, Dimension, Prüfsumme), die Prüfsummen der Fragen- und Golddateien, die Parameter des Laufs.
    Kein Wortlaut, keine Chunk- oder Dokumentkennung, kein SHA-256 eines Originals (Test).
  - **Schutzprüfung:** keine Schutzentscheidung; dafür ist der Weg **auf öffentliche Korpora begrenzt**
    (zweite Codeprüfung): Jeder Befehl, der einen Index liest, lehnt einen Index ab, dessen Bereich nicht der
    öffentliche ist, und zwar für beide Eingangsindizes, bevor etwas berichtet wird. Was die Bedienperson
    eintippt und das Ergebnis wiederholt, ist geprüft (`--commit` hexadezimal, `--mode` ein kurzes Wort);
    `--out` legt nur eine neue Datei an, überschreibt nichts und folgt keinem Link. Eine Ausnahme für private
    Arbeitsbereiche gibt es nicht. Der Befehl `public-scope`, der selbst die Prüfung ist, antwortet weiter für
    jeden Index. `compare-rankings` liest keine Indizes, sondern zwei Ergebnisdateien, die die Bedienperson
    übergibt, und schreibt nur auf die Standardausgabe.
- `case compare` schreibt zusätzlich die Auftragsdatei `auftrag.json` in das Zielverzeichnis, bevor die
  Vergleichsseiten entstehen; das gehört zu Weg 4.
- **Eine Abhängigkeit von `data/` nach oben bestand schon:** `ScopeContext.claim_index` band verzögert
  `knowledge/claim_index.py` ein. Der Aussagenindex ist Speicher und hängt selbst nur von `data/` ab; die Datei
  liegt jetzt unter `data/claim_index.py`, der alte Name bleibt als Verweis. Ein Test verlangt, dass `data/`
  nichts aus `knowledge/`, `cases/`, `comparison/` oder `redaktion/` einbindet, auch nicht in einer Funktion.
- Die Kennung interner Uploads (`LOCAL_FILE`) liegt jetzt in `data/original_store.py`, damit die Entscheidung
  sie ohne Abhängigkeit nach oben kennt; `acquisition/common.py` führt den Namen weiter.
- Netzmodule binden nur ein: `acquisition/http.py` und `tls.py` (Connector-Abrufe, Weg 17), `ai/model.py`
  (Wege 13, 14) und `redaktion/cli.py` (prüft einen lokalen Port und öffnet den Browser der Bedienperson an der
  lokalen Adresse). Prozesse starten nur: `pdftotext` (zweimal, über die Standardeingabe beziehungsweise für die
  Versionsangabe), Chrome für den PDF-Druck und die eingefrorene Prüfoberfläche (Git, Streamlit).
- HTTP-Antworten entstehen nur in der Redaktion (`app.py`, `sources.py`, `writing.py`); der einzige Download ist
  die Arbeitsfassung (Weg 10), die Anzeige eines Originals steht oben unter den Stellen, die keine Wege nach
  außen sind.

**Was der Scan sieht und was nicht.** Er löst Namen über die Importe und einfachen Zuweisungen eines Moduls
auf. Damit sieht er Alias-Importe (`import subprocess as sp`, `from os import replace as move`), einem Namen
zugewiesene Funktionen (`run = subprocess.run`) und Funktionen, die ohne Aufruf weitergereicht werden
(`pool.submit(subprocess.run, …)`). Erfasst sind Schreibzugriffe (auch `os.write`, `os.sendfile`, `shutil`,
`tempfile`, Archive), das Öffnen von Datenbanken, das Starten von Prozessen (auch `os.posix_spawn`, `os.fork`,
`multiprocessing`), das Einbinden von Netzmodulen (auch `uvicorn`) und, als eigene Kategorie, dynamisch
erreichter Code (`importlib.import_module`, `importlib.util.spec_from_file_location`, `eval`, `exec`,
`__import__`, `ctypes`). Davon gibt es im Paket genau eine Stelle: Die eingefrorene Prüfoberfläche
(`review/gold.py`) lädt ein Skript des Repositorys über `importlib.util`.

**Der Scan ist kein Beweis der Vollständigkeit.** Er sieht nicht: was eine Bibliothek von sich aus tut (das
Journal von SQLite, temporäre Dateien von Docling, das Profil von Chrome); einen zur Laufzeit gebildeten Namen
(`getattr(os, name)`); einen Schreibzugriff über ein Objekt, dessen Methode anders heißt als üblich
(`handle.write`); `VACUUM INTO` oder `ATTACH` in einer SQL-Anweisung; Code außerhalb des Pakets. Ein Test hält
diese Fälle ausdrücklich als nicht erkannt fest.

**Nachtrag K1, Korrektur von Prüfpunkt 1 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `b252d98`.

*Bestätigte Fehler, behoben, je mit Regressionstest:*

| Fehler in `b252d98` | Behebung | Nachweis |
|---|---|---|
| **Zielsperre:** Die Sperrdatei eines Ziels wurde vor dem Freigeben der Sperre gelöscht. Ein wartender Prozess sperrte danach die gelöschte Datei, der nächste legte eine neue an: zwei Halter für ein Ziel. | Eine feste Zahl von Sperrdateien (64), nach dem aufgelösten Zielpfad gewählt, einmal angelegt und nie gelöscht oder ersetzt. Zwei Ziele können sich eine Datei teilen und warten dann aufeinander. | Mehrprozess-Test mit drei Prozessen: A hält, B hat die Datei offen und wartet, A gibt frei, C darf die Sperre nicht bekommen. Auf `b252d98` rot (»a third process got the target«). |
| **Aufräumen löschte, was der Vermerk nannte:** `sweep` entfernte das Verzeichnis, dessen Pfad im Vermerk stand, sofern der Name passte. Ein an dessen Stelle gesetztes fremdes Verzeichnis oder ein veränderter Vermerk führte zum Löschen fremder Daten. | Der Vermerk hält Ort, Gerät und Inode fest. Entfernt wird nur über den geöffneten Ordner, ohne einem Link zu folgen, und nur das Verzeichnis mit diesem Gerät und Inode, das die Markierungsdatei des Vorgangs enthält. | Sechs Fälle (anderes Verzeichnis, Link, Vermerk zeigt woandershin, Vermerk nennt ein anderes Verzeichnis, Markierung fehlt, Vermerk beschädigt). Auf `b252d98` mit einem eigenen Lauf nachgestellt: das fremde Verzeichnis wurde gelöscht. |
| **Bindung an die Autorität nach Gleichheit:** Ein Bescheid galt für jede Autorität mit gleichen Feldern. | Vergleich nach Identität: nur das Autoritätsobjekt, für das entschieden wurde. | Test mit einer feldgleichen, neu erzeugten Autorität. |
| **Lokaler Endpunkt ohne jede technische Prüfung zugelassen:** `decide_model_request` ließ einen eingetragenen lokalen Endpunkt auch dann zu, wenn kein Prüfergebnis übergeben wurde. | Für die Klasse »lokal« verlangt die Entscheidung zu jeder Prüfung in `LOCAL_CHECKS` genau ein Ergebnis; ein fehlendes lehnt ab (unten). | Tests für fehlende, doppelte, fremde, gescheiterte und nicht durchgeführte Prüfungen. |
| **Scanner übersah Alias-Importe und weitergereichte Funktionen.** | Namensauflösung je Modul, weitere Operationen, eigene Kategorien für Datenbanken und dynamischen Code. | 29 Fälle; vier weitere halten fest, was der Scan nicht sieht. |

*Lücke zwischen Prüfung und Verschieben (geprüfte Bytes gleich freigegebene Bytes).* In `b252d98` wurden die
Dateien des Aufrufers gehasht und dann als Verzeichnis verschoben. Zwischen dem zweiten Hashen und dem
Umbenennen konnte jeder, der die Dateien noch offen hatte oder ihren Pfad kannte, sie ändern. Jetzt:

1. **Versiegeln:** Der Schreiber liest jede bereitgestellte Datei über das geöffnete Verzeichnis und schreibt sie
   in neue Dateien, die nur er angelegt hat, und hasht dabei. Verschoben werden diese Dateien, nicht die des
   Aufrufers. Sie sind bis zum Platzieren schreibgeschützt; Gerät, Inode, Größe und Änderungszeiten sind
   festgehalten.
2. **Vergleich vor dem Verschieben:** Das versiegelte Verzeichnis wird neu gelistet und jede Datei mit dem
   Festgehaltenen verglichen.
3. **Vergleich nach dem Verschieben** über das offen gehaltene Verzeichnis; bei einer Abweichung wird die Ausgabe
   wieder entfernt und die Freigabe scheitert.
4. Über Dateisystemgrenzen wird aus den versiegelten Dateien kopiert und das Geschriebene gehasht.

| Konstellation | Ergebnis |
|---|---|
| Der eigene Code des Aufrufers schreibt nach der Prüfung weiter (offen gebliebene Datei, später Schreibzugriff, hinzugefügte oder gelöschte Datei, zweiter Thread) | **ausgeschlossen:** Er trifft Dateien, die nicht verschoben werden (Test, 8 Fälle) |
| Symbolischer Link, Hardlink oder etwas anderes als Datei und Verzeichnis in der Ausgabe | **ausgeschlossen** (Ablehnung) |
| Ein anderer Prozess ändert eine versiegelte Datei, ersetzt sie (auch durch eine mit gleichem Inhalt), fügt eine hinzu, löscht eine, ändert Rechte oder Zeiten, zwischen Entscheidung und Verschieben | **erkannt, Ausgabe abgelehnt:** jede solche Änderung ändert Inode oder Änderungszeit (Test, 8 Fälle je Dateisystem) |
| Dasselbe im Augenblick zwischen dem letzten Vergleich und dem Umbenennen | **erkannt, Ausgabe wieder entfernt** (Test). Der Inhalt lag dann für einen Augenblick im Ziel; das ist Erkennung, keine Verhinderung |
| Ein Prozess desselben Benutzers oder root ändert in diesem Augenblick eine versiegelte Datei gezielt und stellt ihre Zeiten über eine verstellte Systemuhr wieder her | **nicht ausgeschlossen, außerhalb des Vertrauensmodells:** Ein solcher Prozess kann den Speicher lesen und das Ziel nachträglich ändern |
| Fremder Code im selben Prozess | **außerhalb des Vertrauensmodells** (ADR-079, Abschnitt 9): Er kann jede Funktion ersetzen |

*Vorhandene leere Zielverzeichnisse, verbindlich festgelegt:* Ein Zielverzeichnis, das existiert und leer ist,
wird benutzt (wie die Befehle es beschreiben: »neuer oder leerer Ordner«); eine vorhandene Datei, ein Link
oder ein Verzeichnis mit Einträgen wird abgelehnt. `rename` eines Verzeichnisses auf einen vorhandenen Namen
gelingt unter Linux und macOS nur, wenn dort ein leeres Verzeichnis liegt. Der Schreiber sorgt deshalb erst für
ein leeres Verzeichnis (selbst angelegt oder leer vorgefunden) und benennt dann darauf um. Legt jemand
dazwischen etwas hinein oder ersetzt das Ziel durch eine Datei oder einen Link, scheitert das Umbenennen und
nichts wird ersetzt. Ersetzt jemand das leere Verzeichnis durch ein anderes leeres, wird ein leeres Verzeichnis
ersetzt und nichts geht verloren. Dateien werden mit einem Link platziert, der an einem vorhandenen Namen
scheitert. **Ersetzt wird also nie etwas, das Inhalt trägt.** Tests für jeden dieser Fälle; sie laufen im
macOS-Lauf mit.

*Lokale Modellendpunkte.* Die Klasse »lokal« sagt: Der Endpunkt ist für den Bereich eingetragen, und die
Verbindung ist an diesen Rechner adressiert. **Sie ist keine technische Prüfung des Modellprozesses.** Die
Entscheidung verlangt vom Wächter des Adapters (Prüfpunkt 3) für jede Prüfung ein Ergebnis und trägt selbst
keines ein:

| Prüfung | fehlt | gescheitert | nicht durchführbar | bestanden |
|---|---|---|---|---|
| verbundene Adresse | Ablehnung | Ablehnung | **Ablehnung** (immer durchführbar) | weiter |
| Prozess am Port | Ablehnung | Ablehnung | zugelassen mit Grund; Bescheid sagt »not verified« und nennt die Prüfung | weiter |
| Modellidentität | Ablehnung | Ablehnung | wie Prozess am Port | weiter |

Ein Bescheid für einen lokalen Endpunkt trägt »verified« nur, wenn alle drei bestanden sind. Eine nicht
durchgeführte Prüfung wird nie als bestanden vermerkt. Die Frage, ob bei `keine_externe_ki` eine nicht
durchführbare Prozessprüfung ablehnen soll, ist mit der zweiten Codeprüfung beantwortet (nächster Nachtrag).

*Nicht bestätigte Vermutungen:*

- Dass `os.rename` unter macOS ein nicht leeres Verzeichnis oder eine Datei ersetzen könnte: nicht bestätigt
  (POSIX, und im macOS-Lauf getestet). Die Festlegung oben hängt davon nicht mehr ab.
- Dass die Bindung des Bescheids an Ziel, Inhalt, Vorgang oder Bereich umgehbar wäre: nicht bestätigt; die
  bestehenden Tests dazu sind unverändert grün.

*Bewusst akzeptierte Restrisiken:*

- Die zwei Konstellationen außerhalb des Vertrauensmodells in der Tabelle oben.
- Nach einer erkannten Änderung im Augenblick des Umbenennens lag die Ausgabe kurz im Ziel, bevor sie entfernt
  wurde.
- Die Sperrdateien der Ziele bleiben im Speicher liegen (höchstens 64, leer).
- Die Erkennung synchronisierter Ordner bleibt eine Heuristik nach Pfadmustern.
- Der Scan ist statisch (oben).
- Der Test mit einem zweiten Dateisystem läuft nur, wo `/dev/shm` beschreibbar ist, also nicht unter macOS; die
  übrigen Mehrprozess- und Dateisystemtests laufen dort.

**Nachtrag K1, zweite Korrektur von Prüfpunkt 1 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `d54acd1`.

*Bestätigte Fehler, behoben, je mit Regressionstest und Nachweis auf `d54acd1`:*

| Fehler in `d54acd1` | Behebung | Nachweis auf `d54acd1` |
|---|---|---|
| **Unvollständiges Schreiben:** `_copy_tree` beachtete den Rückgabewert von `os.write` nicht. Schrieb das System nur einen Teil, ging eine abgeschnittene Datei hinaus, während Bescheid und Vermerk den Hash der vollständigen nannten. | Es wird geschrieben, bis alle Bytes angenommen sind; danach wird die neue Datei über denselben Deskriptor zurückgelesen und ihr Hash und ihre Größe mit dem Gelesenen verglichen. | Test mit Teilschreibvorgängen: abgeschnittene Datei im Ziel. Tests mit vollem Datenträger, Schreiben ohne Fortschritt, anderen Bytes und zu kurzer Datei auf der Platte: Freigabe scheiterte nicht (6 Fälle). |
| **Aufräumen meldete Erfolg ohne Erfolg:** `_remove_tree` gab »entfernt« zurück, auch wenn das Löschen scheiterte (`ignore_errors=True`); der Vermerk wurde dann trotzdem gelöscht. | Eigene Ausnahme für »nicht entfernt« mit Grund. Als entfernt gilt nur, was fort ist. Vermerk und Sperrdatei eines Vorgangs **bleiben**, solange etwas von ihm nicht entfernt werden konnte oder an der vermerkten Stelle etwas steht, das nicht das eigene Verzeichnis ist; `sweep` meldet es in `left` mit Grund und versucht es beim nächsten Mal wieder. Ein Vermerk geht nur, wenn sein Verzeichnis entfernt ist oder dort nichts mehr steht. | Eigener Lauf: »removed: True«, Datei noch vorhanden. |
| **Austausch beim Aufräumen:** Das Verzeichnis wurde geprüft, der Deskriptor geschlossen und dann über den Namen gelöscht. Wurde dazwischen ein anderes Verzeichnis an den Namen gesetzt, wurde dieses gelöscht. | Der Inhalt wird über den geöffneten, geprüften Deskriptor entfernt (keine Pfade, keine Links). Der Name wird zuletzt mit `rmdir` entfernt, das nur ein leeres Verzeichnis entfernt: Ein inzwischen dort stehendes fremdes Verzeichnis bleibt unberührt und wird gemeldet. | Eigener Lauf: fremde Datei nach dem Austausch gelöscht. |
| **Über Dateisystemgrenzen schwächer geschützt:** Die Kopie neben dem Ziel war beschreibbar, ihre Dateien wurden nicht festgehalten und vor wie nach dem Platzieren nicht verglichen. | Derselbe Ablauf wie auf einem Dateisystem (`_place_checked`): neue Dateien, vollständig geschrieben und zurückgelesen, bis zum Platzieren schreibgeschützt, Identität festgehalten, Hash gegen den Bescheid, Vergleich vor und nach dem Platzieren, Zurücknehmen bei Abweichung. | Tests mit Änderung der Kopie vor dem Platzieren: Ausgabe ging hinaus (5 Fälle). |
| **Zurücknehmen konnte abbrechen:** (in der Korrektur selbst gefunden) Wurde eine Datei im Augenblick des Verschiebens durch einen Link ersetzt, brach der Nachvergleich mit einer Ablehnung ab und die Ausgabe blieb im Ziel. | Alles, was den Nachvergleich verhindert, gilt als Abweichung; die Ausgabe wird zurückgenommen. | Test für beide Wege. |

*Fehler nach dem Platzieren:* Scheitert das Zurücknehmen einer Ausgabe, sagt die Fehlermeldung ausdrücklich,
dass sie **nicht** entfernt werden konnte und wo sie liegt. Scheitert nach einer gelungenen Ausgabe nur das
Entfernen des verborgenen Verzeichnisses, gelingt die Ausgabe; Vermerk und Sperrdatei bleiben, und das nächste
Aufräumen meldet oder entfernt den Rest.

*Lokale Modellendpunkte, Präzisierung (Vorschlag des Eigentümers, ADR-079 Abschnitt 10, in der Entscheidung
umgesetzt, Bestätigung mit der Freigabe von Prüfpunkt 3):*

| Prüfung | `keine_externe_ki` | `standard` |
|---|---|---|
| verbundene Adresse fehlt, gescheitert oder nicht durchführbar | Ablehnung | Ablehnung |
| Prozess am Port gescheitert | Ablehnung | Ablehnung |
| Prozess am Port nicht durchführbar | **Ablehnung** | zugelassen; Bescheid und Laufvermerk sagen »not verified« |
| Modellidentität widerspricht der Eintragung | Ablehnung | Ablehnung |
| Modellprüfsumme fehlt (nicht gemeldet oder nicht eingetragen) | zugelassen; »not verified: model identity« | ebenso |

Auch »verified« sagt nur, dass der eingetragene Prozess an einer lokalen Adresse mit dem eingetragenen Modell
antwortet. Es sagt nicht, dass dieser Prozess nichts weitergibt; Netzisolation wird in K1 nicht technisch
durchgesetzt.

*Weg 19:* auf öffentliche Korpora begrenzt (oben beim Weg beschrieben).

*Bewusst akzeptierte Restrisiken, zusätzlich zu den oben genannten:*

- Ein Vermerk, dessen Verzeichnis jemand an eine andere Stelle verschoben hat, bleibt mit seiner Sperrdatei im
  Speicher, bis die Bedienperson ihn entfernt; `sweep` meldet ihn bei jeder Ausgabe. Das ist gewollt: Der Vermerk
  ist die einzige Spur zu Inhalt, der noch irgendwo liegen kann.
- Das Zurücklesen prüft, was das Dateisystem dem Prozess zurückgibt, nicht, was auf dem Datenträger steht.
- Die Begrenzung von Weg 19 beruht auf der Bereichskennung, die im Index selbst steht.

**Nachtrag K1, dritte Korrektur von Prüfpunkt 1 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `e52db57`.

*Bestätigte Fehler, behoben, je mit Regressionstest und Nachweis auf `e52db57`:*

| Fehler in `e52db57` | Behebung | Nachweis auf `e52db57` |
|---|---|---|
| **Einzeldatei nach dem Platzieren:** Scheiterte nach dem Link ins Ziel der Blick auf die Datei (`os.stat`, `os.open`, `os.fstat`), verließ ein nackter Fehler die Freigabe und die Datei blieb im Ziel. | Wie beim Verzeichnis: Alles, was den Nachvergleich verhindert, gilt als Abweichung; die Datei wird wieder entfernt, und zwar nur, wenn sie die platzierte ist. | Eigener Lauf: `OSError`, Datei im Ziel vorhanden. |
| **Kein eindeutiger Ausgang:** Der Aufrufer konnte einem Fehler nicht entnehmen, ob die Ausgabe im Ziel liegt. Ein Fehler in einem letzten Schritt nach dem Platzieren (Zugriffsrechte, `fsync` des Ordners) sah aus wie ein gescheitertes Platzieren. | Jeder Fehler aus `release` trägt den Ausgang als `error.output`: `not placed` (nichts hat das Ziel erreicht), `taken back` (platziert, als verändert oder nicht prüfbar erkannt, wieder entfernt), `in target` (liegt im Ziel: vollständig, aber ein letzter Schritt scheiterte, oder verändert und nicht entfernbar; die Meldung sagt, welches). | Tests für jeden Ausgang, für Einzeldatei und Verzeichnis. |
| **Markierung ging zuerst:** Beim Entfernen eines verborgenen Verzeichnisses konnte die Markierungsdatei vor dem Inhalt gelöscht werden. Scheiterte danach das Löschen einer Inhaltsdatei, erkannte das nächste Aufräumen das Verzeichnis nicht mehr als eigenes und ließ die Reste für immer liegen. | Die Markierung wird zuletzt entfernt, erst wenn alles andere fort ist. | Test mit der ungünstigsten Reihenfolge: Markierung nach dem ersten, gescheiterten Versuch fort. |
| **Weg 19, `--expect`:** `verify` übernahm Werte aus der übergebenen Datei unmittelbar in das Ergebnis, auch beliebigen Text und verschachtelte Objekte. | Ob ein vermerkter Wert dem Gefundenen gleicht, wird weiter am Wert selbst entschieden. **Wiederholt** wird er nur, wenn er die erwartete Form hat (Prüfsumme, Formatkennung, Commit; bei den Vektoren die vier bekannten Felder); sonst steht ein fester Hinweis. | Test mit vertraulichem Wortlaut an elf Stellen einer manipulierten Datei: Wortlaut auf der Standardausgabe. |

*Herkunft der übrigen Angaben eines Evaluationsergebnisses, geprüft:*

| Angabe | Herkunft | Behandlung |
|---|---|---|
| Zählwerte, Sammelprüfsummen, Prüfergebnisse | in diesem Lauf berechnet | unverändert |
| Bereichskennung, Anbieternamen | Indexdatei (nur öffentlich) | müssen die Form einer Kennung haben; sonst wird der Index nicht ausgewertet |
| Modellname, Modellprüfsumme | Einbettungsprofil in der Indexdatei | wie oben |
| Beschreibung des Einbettungsprofils | Indexdatei | nur ein flaches Objekt mit Kennungen als Schlüsseln und Zahlen oder kurzen Zeichenketten als Werten; sonst keine Auswertung. **Grenze:** Die Werte selbst (zum Beispiel Vorsätze für Anfragen) sind freier Text aus dem öffentlichen Index und werden wiederholt |
| Dateiname des Index | Pfad, den die Bedienperson nennt | nur wenn er die Form eines einfachen Dateinamens hat, sonst »(index)« |
| Commit, Modi | Kommandozeile | geprüfte Form |
| Fragen- und Moduskennungen bei `compare-rankings` | zwei übergebene Ergebnisdateien | nur Kennungen; sonst Ablehnung |
| Fehlermeldungen | – | Eine nicht lesbare oder falsch aufgebaute Eingabedatei wird nur mit der Art des Fehlers gemeldet, weil die Meldung selbst Inhalt wiederholen kann |

*Teilweise gescheitertes Aufräumen, geprüft:* Die Markierung bleibt bis zuletzt (oben). Vermerk und Sperrdatei
bleiben, bis das Verzeichnis entfernt ist; ein zweiter Versuch führt das Entfernen zu Ende (Test).

*Verbindlicher Abnahmepunkt vor dem endgültigen Merge von K1:* **Der Weg über Dateisystemgrenzen ist unter
macOS zu prüfen.** Die Tests dafür brauchen ein Verzeichnis auf einem anderen Dateisystem als dem temporären;
unter Linux ist das `/dev/shm`, sonst nennt es die Umgebungsvariable `OI_TEST_OTHER_FS`. Ein Test verlangt, dass
es wirklich ein anderes Dateisystem ist. Der macOS-Workflow legt dafür eine RAM-Disk an; ob das dort gelingt,
steht im Kommentar des Laufs. Unabhängig davon gehört der Lauf auf dem MacBook des Eigentümers zur Abnahme:

```bash
DEVICE=$(hdiutil attach -nomount ram://262144 | tr -d '[:space:]') && diskutil erasevolume HFS+ oi-ram "$DEVICE"
```

```bash
OI_TEST_OTHER_FS=/Volumes/oi-ram uv run --locked pytest -q tests/test_output_writer.py -rs
```

```bash
diskutil eject /Volumes/oi-ram
```

Erwartet: kein Test mit dem Grund »needs a second file system« übersprungen, alle bestanden.

*Bewusst akzeptierte Restrisiken, zusätzlich:* Nach einem Fehler mit dem Ausgang `in target` liegt die Ausgabe im
Ziel; bei Ausgaben mit eigenem Vermerk in einer Datenbank (Exporte, Prüfpunkt 2) entscheidet der Aufrufer, was
daraus folgt. Die Werte der Profilbeschreibung eines öffentlichen Index werden ungeprüft wiederholt (oben).

**Nachtrag K1, Prüfpunkt 2: Anbindung der Dateiwege (29.11.2026).** Prüfpunkt 1 ist in der vierten
Codeprüfung angenommen (`8b88937`), ebenso Abschnitt 10 von ADR-079. Dieser Nachtrag beschreibt den Stand nach
der Anbindung aller Dateiwege. Die Modellwege 13 bis 15 folgen in Prüfpunkt 3.

*Die Wege und wie sie jetzt entschieden werden:*

| Nr. | Weg | Stelle im Code | Gegenstand (Auflöser) | Art | Besonderheit |
|---|---|---|---|---|---|
| 1 | Artikelexport | `knowledge/export.py:Exporter.export` | Artikelfassung mit Zweck (`Articles.output_subject`) | an Dritte | Entscheidung und Verschieben in der Transaktion, die den Export vermerkt |
| 2 | Sammlungsexport | `knowledge/collections.py:Collections.export` | Sammlungsfassung (`Collections.output_subject`), je Teil die genannte Artikelfassung | an Dritte | wie 1 |
| 3 | Fallpaket | `cases/package.py:build` | Fall (`CaseStore.output_subject`) | an Dritte | Entscheidung und Verschieben in der Transaktion, die die Freigabe vermerkt |
| 4 | Vergleichsseiten (lokale Ansicht) | `comparison/pages.py:put_out` (`compare`, `case compare`) | Originale bzw. Fall | **interne Arbeitsausgabe** (Entscheidung des Eigentümers, Korrektur unten) | volle gespeicherte Texte, als »nicht zur Weitergabe« gekennzeichnet; Bereich nur aus der Kommandozeile |
| 5 | Kopie eines Originals | `acquisition/originals_cli.py` | Originale, als Volltext gemeldet | persönliche Arbeitskopie: interne Arbeitsausgabe; mit `--for-third-parties`: an Dritte | Volltextregel bei der Weitergabe (Korrektur unten) |
| 6 | FtM-Export | `graph/cli.py` | Originale: jede Quelle der ausgegebenen Begleitdatei | an Dritte | – |
| 7 | Abdeckungsseite | `cases/coverage.py:put_out` | Fall | an Dritte | – |
| 8 | Auftragsdatei | `cases/package.py:put_out_order` | Fall | an Dritte | – |
| 9 | Vorschau, Arbeitsfassung (Kommandozeile) | `Exporter.preview`, `Articles.write_markdown` | Artikelfassung ohne Zweck | interne Arbeitsausgabe | – |
| 10 | Vorschau, Arbeitsfassung (Redaktion) | `Exporter.preview_response`, `Articles.markdown_response` | wie 9 | interne Arbeitsausgabe | gebunden an die gesendeten Bytes (`output.respond`), nichts auf der Platte |
| 16 | Berichtsexport (eingefroren) | `reports/cli.py`, `--out-dir` | Originale: jedes Original einer gesammelten Passage, auch nicht zitierter | an Dritte | nur Anbindung (E4) |

`authorize` hat für Dateiausgaben keinen Aufrufer mehr; es bleibt bis Prüfpunkt 3 für die Modellwege. Ein Test
verlangt, dass jedes Modul eines entschiedenen Dateiwegs `data/output` benutzt und kein Dateiweg mehr offen ist.

*Die Auflöser (`knowledge/subjects.py`, `cases/subjects.py`):*

| Gegenstand | Grundlagen, die er nennt | Stufe | Hindernisse, die er selbst meldet |
|---|---|---|---|
| Artikelfassung | von jeder zitierten Aussage jedes Original hinter den aktiven Belegen jeder Richtung (auch widersprechende und Kontextbelege, die der Export nicht zitiert) und jede Fassung, aus der ein Verlaufsbefund berechnet wurde; von den Quellenmarken das Dokument oder die Fassungen, an die die Freigabe sie gebunden hat | `Articles.protection`: strengste aus Bereich, zitierten Teilungen und Grundlagen zitierter Aussagen, auch beendeter | keine Freigabe für den Zweck; eine gezeigte Passage ist inzwischen gesperrt; Grundlage einer Aussage nicht verwendbar; keine Stufe |
| Sammlungsfassung | die Vereinigung ihrer Teile, je für genau die genannte Artikelfassung (auch eine ältere, wenn der Artikel neuere hat) | strengste der Teile | Freigabe der Sammlung; Teil nicht mehr die aufgenommene Fassung; Hindernisse der Teile |
| Aussagen | wie bei der Artikelfassung je Aussage | über die Grundlagen der Aussagen | Aussage gesperrt; Belegstand geändert; Grundlage nicht verwendbar |
| Fall | jedes Mitglied, bestätigt oder vorgeschlagen (die Abdeckung nennt und vergleicht auch vorgeschlagene) | die des Bereichs | ein vollständig ausgegebenes Dokument ist kein Mitglied mehr; Fall gelöscht und neu angelegt |

Die Auflöser lesen nur (kein Nachführen von Rücknahmen, kein Vermerk), weil ein freigegebener Export sie in
seiner Schreibtransaktion fragt; ein Test stellt das fest. Eine Rücknahme, die noch nicht vermerkt ist, sieht
der Auflöser deshalb nicht; die Entscheidung liest jede gespeicherte Kopie jedes genannten Originals selbst.

**Was gezeigt wurde, wird geprüft.** Seite und Markdown entstehen aus dem, was der Gegenstand selbst als
zeigbar herausgibt (`shown()`); er merkt sich, welche Passagen dabei gesperrt waren. Ist bei der Entscheidung
eine Passage gesperrt, die gezeigt wurde, geht nichts hinaus. Ein Gegenstand, aus dem nichts erstellt wurde,
wird abgelehnt.

**Arbeitsausgaben.** Eine Artikelfassung ohne Zweck ist ein Gegenstand für Vorschau und Arbeitsfassung. Eine
Vorschau prüft keine Quellenmarken, ihre Grundlagen sind also nicht vollständig bekannt. Die Entscheidung lässt
einen solchen Gegenstand nur als interne Arbeitsausgabe hinaus (neues Feld `Facts.working`, Ablehnung für
Ausgaben an Dritte und Modellanfragen).

*Reihenfolge von Entscheidung, Verschieben und Vermerk in der Datenbank:*

| Weg | Reihenfolge | Bei Ablehnung | Wenn der Commit nach dem Verschieben scheitert |
|---|---|---|---|
| 1, 2 | Schreibtransaktion beginnt, Zeile des Exports, letzte Prüfungen (`_final_check`), Entscheidung für die versiegelten Dateien, Verschieben, Commit | nichts im Ziel, kein Vermerk | Ordner wird entfernt, kein Vermerk (bestehender Test, unverändert) |
| 3 | Schreibtransaktion der Falldatenbank beginnt, Zeile der Freigabe, Entscheidung, Verschieben, Commit | nichts im Ziel, kein Vermerk | Ordner wird entfernt, kein Vermerk (neuer Test) |
| 4 bis 9, 16 | kein Vermerk in einer Datenbank: Entscheidung, Verschieben | nichts im Ziel | – |
| 10 | Antwort wird erstellt, dann für ihre Bytes entschieden, dann gesendet | keine Antwort mit Inhalt | – |

Bis K1 schrieb das Fallpaket zuerst ins Ziel und vermerkte danach; ein Abbruch dazwischen hinterließ ein Paket
ohne Vermerk.

*Gewollte Änderungen des Verhaltens:*

| Änderung | Grund |
|---|---|
| Ohne Stufe oder mit unbekannter Stufe schreiben Fallpaket, Vergleichsseiten, Kopie, FtM-Export, Abdeckungsseite, Auftragsdatei, Vorschau, Arbeitsfassung und Berichtsexport nichts | ADR-071, ADR-079 |
| Interne Uploads ohne öffentliche Herkunft gehen nicht mehr in Ausgaben an Dritte (Fallpaket, Abdeckungsseite, Auftragsdatei, Kopie zur Weitergabe, FtM- und Berichtsexport). Die lokale Vergleichsansicht und die persönliche Arbeitskopie bleiben möglich | Auftrag, Abschnitt 7; Entscheidungen des Eigentümers in der Prüfung von Prüfpunkt 2 |
| Nichts wird überschrieben: `--replace` bei `compare` und `case compare` entfällt; eine zweite Vorschau, Arbeitsfassung, Abdeckungsseite oder Auftragsdatei braucht einen neuen Namen; der FtM-Export braucht einen neuen oder leeren Ordner | Präzisierung 4 |
| Eine Auftragsdatei, die einen anderen Bereich nennt als die Kommandozeile (oder einen Bereich, wenn die Kommandozeile keinen nennt), wird abgelehnt | B-16, A10 |
| Der FtM-Export eines leeren Graphen wird abgelehnt (keine Grundlage benannt) | vollständige Herkunft |
| Ein Bereich mit `keine_externe_ki` schreibt nichts in einen synchronisierten Ordner | ADR-079, Abschnitt 7 |

*B-16 (Teil):* `comparison.run`, `comparison.load` und das Fallpaket arbeiten mit dem Kontext, den der Adapter
übergibt (`ctx`, `authority`; das Fallpaket mit dem Kontext seines Fallspeichers), statt ihn aus Speicherpfad
und Bereichsnamen selbst zu bilden. Die frühere Form mit `store` und `workspace` bleibt für Aufrufer im
Speicher (`knowledge.recompute_case`) und für bestehende Tests; der Rest von B-16 gehört zu Schritt E.

*Änderung am Kommandozeilenvertrag (`tests/cli_contract.json`):* nur der Wegfall von `--replace` bei `compare`
und `case compare`.

*Geänderte bestehende Tests, einzeln:*

| Test | Änderung | Grund |
|---|---|---|
| `test_export.py::test_a_preview_states_the_review_as_it_is_and_is_not_recorded` | die zweite Vorschau bekommt einen neuen Dateinamen; zusätzlich wird geprüft, dass die erste nicht überschrieben wird | nichts wird überschrieben |
| `test_comparison.py::test_cli_writes_pages_and_refuses_to_overwrite_without_replace` (jetzt `…_and_overwrites_nothing`) | erwartet die Ablehnung statt des Überschreibens mit `--replace`; prüft, dass die Seiten unverändert bleiben und die Option nicht mehr angenommen wird | wie oben |
| `test_cases.py::test_cli_from_import_to_pages` | nur der Kommentar an der letzten Zeile | `--replace` gibt es nicht mehr |
| `test_massgaben.py::test_renamed_chains_keep_their_pages_and_statements`, `…::test_a_comparison_reads_each_version_once` | der Aufruf von `comparison.run` nennt den Bereich (`workspace="fall"`) | der Bereich kommt vom Aufrufer, nicht mehr aus dem Auftrag (Plan 2.7, B-16) |
| `test_output_writer.py` (in diesem PR entstanden) | zwei Ersatzfunktionen nehmen das neue Argument für die Zugriffsrechte an | Schreiber, unten |

Kein Test wurde entfernt, übersprungen oder in seiner Aussage abgeschwächt.

*Restpunkte aus der vierten Codeprüfung, mit diesem Stand erledigt:*

| Punkt | Behebung | Nachweis |
|---|---|---|
| Fehler beim Aufräumen nach dem Platzieren wurden als `not placed` gemeldet | Liegt die Ausgabe geprüft im Ziel, gelingt die Freigabe auch dann, wenn die Zwischenablage nicht entfernt werden kann (sie bleibt für `sweep`); jeder andere Fehler nach dem Platzieren trägt `in target` | Test für drei Stellen und beide Wege, rot auf `8b88937` |
| Weg 19: Beschreibung des Einbettungsprofils konnte freien Text enthalten | Ausgegeben werden nur bekannte Felder in geprüfter Form; die Vorsätze für Anfragen und Dokumente als SHA-256 ihres Textes; alles andere wird gezählt, nicht gezeigt | Test mit vertraulichem Wortlaut im Profil |
| Der macOS-Workflow blieb bei gescheiterter Suite grün | Der Schritt endet mit dem Ergebnis der Suite; die folgenden Schritte und die Zusammenfassung laufen trotzdem (`if: always()`) | – (am Lauf sichtbar) |

Die Abnahme auf dem MacBook des Eigentümers bleibt verbindlich vor dem endgültigen Merge von K1.

Am Schreiber selbst ist sonst nur eines geändert: Platzierte Dateien bekommen die Zugriffsrechte, mit denen der
Aufrufer sie bereitgestellt hat (höchstens 0755, für den Besitzer immer lesbar und schreibbar), statt fest 0644.
Der Berichtsexport schreibt seine Dateien nur für die Bedienperson (0600); ein bestehender Test verlangt das.

*Bekannte Grenzen dieses Stands:*

- Vor der Entscheidung legen die Befehle höchstens den übergeordneten Ordner des Ziels an (leer); nach einer
  Ablehnung bleibt ein so angelegter leerer Ordner stehen.
- Die Vorschau schreibt die KERN-Dateien (Schriften und Stilvorlage der Software, kein Inhalt eines Bereichs)
  nach der Freigabe neben die Seite, wie bisher ohne den Schreiber.
- Eine Rücknahme wegen geänderter Quellregeln, die der Wissensspeicher noch nicht vermerkt hat, sieht der
  Auflöser nicht; sie wird von der Entscheidung an den gespeicherten Kopien erkannt.
- Die Auflöser nennen bei einer Arbeitsausgabe nur Grundlagen der gezeigten Passagen; Quellenmarken werden
  dabei nicht aufgelöst.

*Die vier in diesem Nachtrag zunächst offen vorgelegten Fragen* (Vergleichsseiten und interne Uploads, Kopie
und Volltextregel, Fallpaket mit `--full-text`, `--replace`) hat der Eigentümer in der Codeprüfung entschieden;
die Entscheidungen und ihre Umsetzung stehen im folgenden Nachtrag.

*Nicht Teil von Prüfpunkt 2:* die Modellwege und der Wächter (Prüfpunkt 3); das Chrome-Profil für den PDF-Druck
und die Untersuchung von Chrome, Docling und den Fehlerpfaden (Arbeitspaket 7); die Tabelle »Geltungsstatus
heute« (Arbeitspaket 8). Chrome druckt im Fallpaket jetzt aus der Zwischenablage im Speicher; sein Profil liegt
weiter dort, wo `cases/report.py` es anlegt.

**Nachtrag K1, Korrektur von Prüfpunkt 2 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `9049c1e`. Die
Anbindung der Fachmodule und die Architektur sind akzeptiert; Prüfpunkt 2 ist noch nicht freigegeben.

*Fachliche Entscheidungen des Eigentümers, jetzt in ADR-079 (Abschnitt 11) und im Umsetzungsauftrag
(Abschnitt 11):*

| Entscheidung | Umsetzung |
|---|---|
| 1. Lokale Vergleichsansichten bleiben, auch für interne Uploads ohne öffentliche Herkunft. Interne Arbeitsausgabe und Ausgabe an Dritte werden ausdrücklich unterschieden; keine automatische Herabstufung | `compare` und `case compare` erzeugen die lokale Ansicht als interne Arbeitsausgabe (Stufe und Sperren), mit den vollen gespeicherten Texten wie vor K1. `index.html` trägt den Hinweis »Interne Arbeitsansicht – nicht zur Weitergabe«, `ergebnis.json` das Feld `output`. Die Weitergabe eines Vergleichs ist das Fallpaket. Kein Befehl schreibt nach einer Ablehnung an Dritte ersatzweise eine Arbeitsausgabe: Die Art steht mit dem Befehl fest |
| 2. Die Kopie eines Originals wird als vollständiges Original gemeldet; Arbeitskopie und Weitergabe sind verschiedene Vorgänge; eine Volltextsperre wird bei der Weitergabe nicht umgangen | `originals export` meldet das Original in `Facts.full_text`. Ohne Option: persönliche Arbeitskopie (interne Arbeitsausgabe). Mit `--for-third-parties`: Ausgabe an Dritte mit der Volltextregel |
| 3. Jedes vollständig ausgegebene Dokument eines Fallpakets steht in `Facts.full_text`, auch mit vermerkter Erlaubnis; die Erlaubnis wird als solche geprüft und dokumentiert; eine Sperre wird durch keinen eingegebenen Grund aufgehoben | Neues Feld `Facts.full_text_permitted` (SHA-256, Erlaubnis). Regel der Entscheidung unten. Der Bescheid führt `full_text` und `full_text_permissions` mit dem Vermerk »recorded by the operator« |
| 4. `--replace` entfällt; keine neue Aktualisierungsfunktion in K1 | unverändert |

*Volltextregel der Entscheidung bei Ausgaben an Dritte (für jedes Original in `Facts.full_text`):*

| Lage | Ohne Erlaubnis | Mit vermerkter Erlaubnis |
|---|---|---|
| Quelle oder eine gespeicherte Kopie untersagt die vollständige Weitergabe | Ablehnung | **Ablehnung** (»a recorded permission does not lift this ban«) |
| amtliche Quelle, kein Verbot | zugelassen | zugelassen |
| nicht amtliche Quelle, kein Verbot | Ablehnung (»needs a recorded permission«) | zugelassen; die Erlaubnis steht im Bescheid als Angabe der Bedienperson |

Eine Erlaubnis gehört zu genau einem vollständig ausgegebenen Original, ist eine Zeile von höchstens 500
Zeichen und nicht leer. **Grenze:** Das System prüft nicht, ob die Erlaubnis tatsächlich erteilt wurde; es
vermerkt, dass die Bedienperson sie angegeben hat. Bei internen Arbeitsausgaben gilt die Volltextregel nicht.

*Sicherheitskorrekturen, je mit Regressionstest und Nachweis auf `9049c1e`:*

| Befund | Behebung | Nachweis auf `9049c1e` |
|---|---|---|
| **B1: Der Fall-Gegenstand nannte die Mitglieder zum Zeitpunkt der Entscheidung**, nicht die Grundlagen der schon erzeugten Ausgabe. Ein zwischen Erstellung und Entscheidung entferntes oder ausgetauschtes Dokument wurde nicht mehr geprüft, sein Inhalt ging hinaus | Der Gegenstand wird **vor** dem Inhalt gebildet und hält die Mitglieder dieses Augenblicks fest. Der erzeugende Code meldet danach, woraus der Inhalt besteht (`made_from`: Originale, Volltexte, Erlaubnisse). Bei der Entscheidung müssen die Mitglieder dieselben sein; die Tatsachen nennen die verwendeten Originale **und** alle Mitglieder. Für alle vier Fallwege (Paket, lokale Ansicht, Abdeckungsseite, Auftragsdatei) | Test je Weg mit entferntem und mit ausgetauschtem Dokument: Ausgabe ging hinaus |
| **B1, Artikel und Sammlungen:** Der Gegenstand las den Belegstand und die Freigabe zum Zeitpunkt der Entscheidung. Wurde ein Beleg nach dem Erstellen der Seite ersetzt, prüfte die Entscheidung das Original des neuen Belegs, die Seite zeigte den alten | Beim Erstellen (`shown()`) werden je gezeigter Aussage der Belegstand und die Originale dahinter sowie die Freigabe festgehalten. Bei der Entscheidung: anderer Belegstand oder andere Freigabe lehnt ab; die Originale von damals bleiben in den Tatsachen | Tests rot |
| **B2: `moved = True` erst nach erfolgreicher Rückkehr des Schreibers.** Meldete der Schreiber nach dem Platzieren einen Fehler (`in target`), blieb der Ordner ohne Vermerk im Ziel. Die Umwandlung in `ExportError` verlor die Angabe zum Verbleib | Kein eigenes Merkmal mehr in den Fachmodulen: Der Schreiber weiß, ob er platziert hat. Scheitert der Vermerk aus welchem Grund auch immer, wird die Ausgabe über `output.undo` zurückgenommen. `ExportError` trägt den Verbleib (`.output`) weiter | Test für Artikel, Sammlung und Paket, je mit scheiterndem Commit und mit scheiterndem letztem Schritt: Ordner blieb liegen |
| **B3: Rücknahme über `shutil.rmtree(..., ignore_errors=True)`** in drei Fachmodulen: löschte, was immer am Zielnamen stand, und verschwieg ein Scheitern | Entfernt. `Staging.take_back` entfernt nur die Datei oder den Ordner, den der Schreiber selbst platziert hat (Gerät und Inode, im selben Ordner, ohne einem Link zu folgen, Verzeichnisse über den geöffneten Deskriptor). Steht etwas anderes am Namen oder gelingt das Entfernen nicht, sagt der Fehler das und nennt den Ort (`in target`); die Ursache (zum Beispiel der gescheiterte Commit) hängt als Grund daran | Test: fremder Ordner am Zielnamen wurde gelöscht |
| **B4: Zusätzliche Markdown-Berichte** eines Fallpakets wurden nur auf ihre Marken und Zitate geprüft. Die Arbeitsfassung eines Artikels (`article export`) erfüllt alle Pflichtangaben eines Berichts und gelangte so ohne Freigabe in ein Paket | Vor dem Bau geprüft (`knowledge.articles.foreign_text_obstacles`, vom Paket aufgerufen): Abgelehnt wird ein Bericht, der im Speicher liegt, sich selbst als interne Arbeitsfassung ausweist, Aussagen oder Teilungen zitiert (`[[A…]]`, `[[G:…]]`) oder den Wortlaut einer hier gesperrten Aussage, eines gesperrten Zitats oder einer geteilten Aussage wiederholt. Die Meldung nennt den Grund, nie den gefundenen Wortlaut | Tests rot |
| **B4: weitere Zusatzdatei** `--keep-page-names` (Ergebnisdatei eines früheren Pakets): Die Kennungen der Vorschriften daraus wurden als Seitennamen und im Freigabevermerk übernommen | Übernommen wird nur, was die Form einer Kennung hat (`V1`, `A2`); sonst Ablehnung ohne Wiedergabe des Inhalts | Test rot |

*Was bei B4 nicht erkannt wird:* was eine Person mit eigenen Worten über geschützten Inhalt schreibt. Ein Bericht
ist der Text der Bedienperson; seine Marken und Zitate werden gegen die Dokumente des Falls geprüft, sein
übriger Wortlaut nur gegen gesperrten und geteilten Wortlaut des Bereichs. Schutzstufen fremder Bereiche
erreichen einen Bericht nur über geteilte Aussagen; deren Wortlaut wird abgelehnt.

*Grenze zwischen Dateisystem und Datenbank (B3):* Entscheidung und Verschieben liegen in der Transaktion des
Vermerks, vor dem Commit. Verschieben und Commit bleiben zwei Schritte. Scheitert der Commit, nimmt der
Schreiber die Ausgabe zurück oder meldet, wo sie liegt. **Bricht der Prozess zwischen beiden ab (Absturz,
`kill`, Stromausfall), liegt die Ausgabe ohne Vermerk im Ziel;** niemand nimmt sie zurück. Es gibt keine
gemeinsame atomare Transaktion über Dateisystem und Datenbank, und das System sagt keine zu. Die Listen der
Exporte und Freigaben nennen, was vermerkt wurde.

*Geänderte bestehende Tests, Stand nach dieser Korrektur:* Die Hilfsfunktion `put` in `test_cases.py` ist wieder
wie vor K1; die Tests der lokalen Vergleiche mit internen Uploads laufen unverändert. Es bleiben die Änderungen
an `test_export.py` (Vorschau unter neuem Namen), `test_comparison.py` (kein `--replace`), `test_massgaben.py`
(Bereich beim Aufruf) und ein Kommentar in `test_cases.py`. In `test_k1_regressions.py` (in diesem PR entstanden)
erwartet das Szenario `interner-upload` die Ablehnung jetzt für das Fallpaket und die Kopie zur Weitergabe;
für die lokale Ansicht und die Arbeitskopie verlangt ein neuer Test, dass sie möglich bleiben und
gekennzeichnet sind.

*Kommandozeilenvertrag:* zusätzlich zur ersten Fassung die neue Option `--for-third-parties` bei `originals`.

*Sporadischer Fehlschlag in `test_gold_review.py`, offen dokumentiert:* Im ersten vollständigen Lauf ohne root
auf `9049c1e` scheiterte
`test_gold_review.py::test_refused_pushes_missing_permission_and_network_errors_fail_closed` einmal. Test und
Modul (`review/`, eingefroren) sind in K1 unverändert. Der Test legt in einem Git-Archiv eine ausführbare
Prüfdatei (`pre-receive`) an und ruft unmittelbar danach `git push` auf. Während jenes Laufs liefen auf
derselben Maschine weitere Testläufe und Git-Vorgänge; die Fehlerausgabe wurde nicht gesichert. Danach bestand
der Test einzeln, in 25 Wiederholungen unter paralleler Last, in jedem weiteren vollständigen Lauf, in der CI und
unter macOS. **Die Ursache ist nicht geklärt.** Es wurde nichts am Test geändert und keine Wiederholung
eingebaut. Die vollständigen Läufe ohne root schreiben seither die ganze Fehlerausgabe mit (`-rfE --tb=long`),
damit sie bei einem erneuten Auftreten vorliegt.

**Nachtrag K1, Restauflagen zu Prüfpunkt 2 und Prüfpunkt 3: Modelladapter (29.11.2026).** Prüfpunkt 2 ist mit
Restauflagen angenommen (`aab3125`); die fachlichen Entscheidungen zu lokalen Vergleichsansichten, persönlichen
Arbeitskopien, Volltextrechten und dem Wegfall von `--replace` sind bestätigt.

*Restauflagen:*

| Auflage | Umsetzung | Nachweis |
|---|---|---|
| 1. Zusätzliche Markdown-Berichte: ausdrückliche Bestätigung von Herkunft und Weitergabeberechtigung; Inhaltsprüfung unmittelbar vor der Entscheidung erneut; Grenzen dokumentieren; keine semantische Erkennung | `case package --report` verlangt `--confirm-report-origin`; die Erklärung der Bedienperson steht mit Namen im Freigabevermerk (`reports_confirmation`). Die Prüfung läuft vor dem Bau und nach dem Bau unmittelbar vor der Entscheidung, auf den eingebauten Bytes | Tests: ohne Bestätigung kein Paket; eine während des Baus gesperrte Aussage, deren Wortlaut der Bericht wiederholt, hält das Paket auf |
| 2. `take_back()`: Nichtauffinden ist kein Beweis, dass nichts hinausging | Neuer Ausgang `whereabouts unknown`: Ist die platzierte Ausgabe oder ihr Ordner nicht mehr da, ein anderer Ordner an seiner Stelle, der Name leer oder anders belegt, meldet der Schreiber den unbekannten Verbleib mit dem Ort der Platzierung und entfernt nichts. `not placed` gibt es nur noch, wenn der Schreiber nie platziert oder selbst zurückgenommen hat | Test mit fünf Lagen, darunter das nach der Platzierung verschobene Zielverzeichnis; auf `aab3125` meldeten zwei davon `not placed` |
| 3. MacBook-Abnahme | bleibt vor dem endgültigen Merge offen | – |

*Was die Inhaltsprüfung eines Berichts erkennt und was nicht:*

| Erkannt | Nicht erkannt |
|---|---|
| die eigene Angabe »interne Arbeitsfassung« (Kopf von `article export`) | derselbe Text ohne diesen Kopf, soweit er keine Marken auf Aussagen oder Teilungen enthält |
| Marken auf Aussagen und Teilungen (`[[A…]]`, `[[G:…]]`) | – |
| wörtlich wiederholter Wortlaut einer hier gesperrten Aussage oder eines gesperrten Zitats (ab der Mindestlänge für Wiederverwendung) | Umschreibung, Übersetzung, Zusammenfassung, einzelne Zahlen oder Namen daraus |
| wörtlich wiederholter Wortlaut einer Aussage, die ein anderer Bereich **mit diesem geteilt** hat | Inhalt eines anderen Bereichs, der nichts geteilt hat: Dieser Bereich kann ihn nicht lesen und deshalb nicht vergleichen |
| eine Datei, die im Speicher liegt | eine Kopie derselben Datei außerhalb des Speichers |

Deshalb steht die Erklärung der Bedienperson am Anfang; die Prüfung ersetzt sie nicht.

*Prüfpunkt 3, die Modellwege:*

| Nr. | Weg | Stelle | Wie entschieden |
|---|---|---|---|
| 13 | Modellanfrage, Endpunkt nicht gelistet | `ai/model.py:ModelGuard.post` | vor jeder Anfrage: Klasse »extern«, Zustimmung der Bedienperson für den Lauf, `EXTERNAL_PROCESS` jeder gespeicherten Kopie jedes Originals, Sperren |
| 14 | Modellanfrage, Endpunkt gelistet | wie 13 | Klasse »administrativ vertrauenswürdig«: keine Zustimmung je Lauf, aber `EXTERNAL_PROCESS` jedes Originals; bei `keine_externe_ki` abgelehnt. Eine Listung macht nie lokal |
| – | Modellanfrage, lokale Laufzeit | wie 13 | Klasse »lokal«: eingetragen im Manifest und wörtliche Schleifenadresse; vor jeder Anfrage drei Prüfungen (unten) |
| 15 | Modellvorschläge speichern | `knowledge/store.py:propose` | nur mit dem Laufnachweis, sobald der Lauf Originale nennt |

*Der Wächter (`ModelGuard.post`), je einzelner Anfrage, auch bei einer Wiederholung:*

1. Der Name wird aufgelöst; verbunden wird unmittelbar mit einer aufgelösten Adresse. Proxy-Angaben der Umgebung
   werden nicht benutzt, einer Weiterleitung wird nicht gefolgt (die Antwort 3xx ist eine Antwort wie jede andere).
2. Für eine lokale Laufzeit: verbundene Adresse, Prozess am Port, Modellidentität.
3. `decide_model_request` für genau die Bytes des Anfragekörpers und den Endpunkt mit seinen Adressen.
4. Die Adresse, mit der der Socket verbunden ist, muss eine des Bescheids sein. Der Bescheid wird eingelöst.
5. Erst dann wird der Körper auf genau diesen Socket geschrieben.

Ein Adapter ohne Wächter sendet nichts. Befehle, die ein Modell fragen (`analyze-original`, `report`), bilden je
Lauf einen Wächter mit dem Gegenstand »alle Originale, die eine Anfrage enthalten kann« (bei Berichten jedes
Original einer gesammelten Passage, zitiert oder nicht). Eine Ablehnung beginnt mit »not sent:« und nennt den
Grund der Entscheidung, nie den Anfragekörper oder einen Schlüssel.

*Die drei Prüfungen einer lokalen Laufzeit:*

| Prüfung | Wie | »nicht geprüft«, wenn |
|---|---|---|
| verbundene Adresse | Adresse des Sockets ist eine Schleifenadresse und eine der aufgelösten | – (immer feststellbar) |
| Prozess am Port | `lsof -nP -iTCP:<port> -sTCP:LISTEN` (macOS, Linux), sonst `ss -ltnp` (Linux): Name des lauschenden Prozesses gleich der eingetragenen Laufzeit | kein Werkzeug, Zeitüberschreitung, kein sichtbarer Prozess (fremder Benutzer, fehlende Berechtigung) |
| Modellidentität | das angefragte Modell ist das eingetragene; die Laufzeit führt es unter `/models`; Prüfsumme gleich der eingetragenen | die Laufzeit nennt keine Liste oder keine Prüfsumme, oder es ist keine eingetragen |

Das Ergebnis je Stufe steht im Nachtrag zur zweiten Korrektur von Prüfpunkt 1 (ADR-079, Abschnitt 10): Bei
`keine_externe_ki` muss die Prozessprüfung bestanden sein. Nichts, was nicht geprüft wurde, wird als bestanden
vermerkt. **Auch »verified« ist kein Nachweis von Netzisolation;** sie wird nicht technisch erzwungen, und jeder
Laufnachweis, die Ausgabe der Eintragung und das README sagen das.

Lokale Laufzeiten trägt `workspace register-model-runtime` ins Manifest ein (wörtliche Schleifenadresse mit
Port, Prozessname, Modell, wahlweise Prüfsumme; wer und wann).

*Sendeberechtigung und Laufnachweis:*

| | Bescheid | Laufnachweis |
|---|---|---|
| Zweck | erlaubt eine Anfrage, einmal | sagt hinterher und dauerhaft, welche Anfragen eines Laufs entschieden und gesendet wurden |
| Ort | nur in diesem Prozess (Register der Entscheidung) | Datei `modell-laeufe/<Lauf>.json` im Verzeichnis des Arbeitsbereichs |
| Entsteht | durch `decide_model_request` | durch `record_run`, einmal je Lauf, nur aus Bescheiden, die in diesem Prozess ausgestellt und eingelöst wurden, für diesen Bereich und diese Autorität |
| Inhalt | Bindung an Bytes, Endpunkt, Vorgang | Prüfsummen der Anfragen und Antworten, Klassen, Prüfergebnisse, Originale; kein Wortlaut |
| Wiederverwendung | nein (einmalig) | nicht in einem anderen Bereich (Bereichskennung), nicht für einen anderen Lauf (Laufkennung), nicht für ein anderes Ergebnis (Prüfsumme der Antwort), nicht für einen zweiten gespeicherten Lauf |

`KnowledgeStore.propose` speichert einen Lauf, der Originale nennt (als Eingaben oder als Beleg eines Vorschlags),
nur mit diesem Nachweis. Ob der Lauf extern war, steht im Nachweis; die Angabe des Aufrufers zählt nicht. Die
Stufe wird beim Speichern erneut an der einen Tabelle gefragt (B-08: die Literale in `knowledge/store.py`,
`knowledge/articles.py` und `acquisition/imports.py` sind ersetzt). **Grenze des Vertrauensmodells:** Der Nachweis
ist eine Datei im Speicher. Wer Dateien im Speicher von Hand anlegt, kann einen Nachweis fälschen; dagegen schützt
K1 nicht (wie beim übrigen Speicher). Gegen Programmierfehler schützt es: Ohne ausgestellten und eingelösten
Bescheid schreibt `record_run` nichts.

*Korrektur nach der vorläufigen Codeprüfung von `000303c`, je mit Regressionstest:*

| Befund | Behebung | Auf `000303c` |
|---|---|---|
| 1. Der Laufnachweis war nicht an die übernommenen Vorschläge gebunden: Ein gültiger Antwort-Hash deckte beliebige Vorschläge | `propose` verlangt die Antwort selbst (`run["result"]`). Ihre Prüfsumme muss die einer beantworteten Anfrage des Nachweises sein, und der Wortlaut jedes Vorschlags und jedes Zitats muss in ihr stehen (im Text oder in einer Zeichenkette des JSON darin). Die Antwort wird nicht gespeichert | Vorschläge, die in der Antwort nicht stehen, wurden gespeichert |
| 2. Ein Lauf ohne benannte Originale wurde ohne Nachweis gespeichert | Keine Ausnahme mehr: Vorschläge eines Modells werden nur mit Nachweis gespeichert, ob sie Originale nennen oder nicht. Ohne Nachweis bleibt allein der Lauf ohne Vorschläge und ohne Eingaben (ein bloßer Vermerk) | gespeichert |
| 3. Prozessprüfung nicht eindeutig: ein Prozess mit dem Namen unter mehreren genügte, auch mit verkürztem Namen und an anderer Adresse | Bestanden nur, wenn genau ein Prozess für die verbundene Adresse am Port lauscht (an ihr oder an allen Adressen) und sein voller Name genau der eingetragene ist. Mehrere mögliche, ähnlicher oder abgeschnittener Name, andere Adresse: gescheitert. Nichts feststellbar: nicht geprüft | bestanden |
| 4. Fehlermeldungen des Anbieters gingen bis 300 Zeichen in den Fehler (und von dort in Analysevermerke und Berichte); der Schlüssel wurde erst nach dem Kürzen entfernt | Ein Fehler nennt Art und HTTP-Status. Der Text des Anbieters wird nur im Adapter nach dem Namen eines nicht angenommenen Parameters durchsucht | Wortlaut der Anfrage im Fehler |
| 5. Der Nachweis enthielt nur Anfragen mit Antwort; eine gesendete Anfrage mit Zeitüberschreitung fehlte | Jede Anfrage wird eingetragen, bevor das erste Byte geschrieben wird, als »unknown«; mit der Antwort wird sie »answered«. Der Nachweis zählt die Anfragen unbekannten Verbleibs und sagt, dass sie den Endpunkt erreicht haben können | drei gesendete Anfragen, kein Nachweis |
| 6. Der Ersatz für Tests war ein zweiter Weg neben dem Wächter, und sein Nachweis sah aus wie ein echter | Der Nachweis eines solchen Laufs ist als synthetisch gekennzeichnet (`transmission: substitute`, keine Prüfsumme einer Antwort der Gegenstelle) und lässt kein Ergebnis in die Wissensschicht. Keine Option, Umgebungsvariable oder Konfiguration wählt den Ersatz; als lokale Laufzeit wird er nie gefragt | wie ein echter Nachweis verwendbar |

*Was der Lauf der neuen Tests gegen den Code von `000303c` zeigt und was nicht:* 19 sind dort rot. Am Verhalten
belegt sind damit die Befunde 4 (Wortlaut der Anfrage im Fehler) und 5 (kein Nachweis für gesendete Anfragen ohne
Antwort). Die Tests zu 3 und 6 scheitern dort schon daran, dass die geprüfte Funktion anders heißt oder die Angabe
im Nachweis fehlt. **Die Tests zu 1 und 2 sind auf `000303c` nicht rot:** Der alte Code nahm eine Prüfsumme statt
der Antwort entgegen und lehnt die neuen Aufrufe deshalb aus einem anderen Grund ab. Dass er die Befunde hatte,
steht im geprüften Code (`_external_permitted`: Vergleich nur der Prüfsumme; Ausnahme für Läufe ohne Originale),
nicht in einem roten Test.

*Grenzen, die bleiben:*

- »Der Wortlaut steht in der Antwort« bindet Vorschläge an die Antwort, beweist aber nicht, dass der Aufrufer
  sie richtig zugeordnet hat (Art der Aussage, Fall, Richtung eines Belegs stammen vom Aufrufer).
- Bricht der Prozess mitten in einem Lauf ab, gibt es keinen Nachweis; die Anfragen dieses Laufs sind dann
  nirgends vermerkt außer in dem, was der Befehl bis dahin selbst geschrieben hat.
- Ein Lauf ohne Vorschläge und ohne Eingaben wird weiter mit der Angabe des Aufrufers vermerkt; er übernimmt
  keinen Inhalt eines Modells.

*Geänderte bestehende Tests (Prüfpunkt 3 und Restauflagen), einzeln:*

| Test | Änderung | Grund |
|---|---|---|
| `test_case_package.py`: vier Aufrufe mit `--report` | zusätzlich `--confirm-report-origin` | Restauflage 1 |
| `test_knowledge.py::test_a_model_may_not_write_an_einordnung_…`, `test_topics_protection.py` (Fall »proposal« und `test_a_claim_made_while_its_case_is_deleted_is_not_stored`) | der Lauf bekommt den Laufnachweis und die Antwort (`tests/model_runs.py`) | Weg 15; was die Tests prüfen, ist unverändert |
| `test_tls.py::test_model_adapter_uses_the_system_trust_store` | prüft den TLS-Kontext an der Verbindung des Wächters statt an der entfernten Funktion `_post` | der Adapter sendet nicht mehr über `urllib` |
| `test_knowledge.py::test_an_external_model_run_is_stored_only_where_…`, `test_protection.py::test_an_external_model_run_is_refused_in_a_workspace_without_external_ai` | die Ablehnung wird dort erwartet, wo sie jetzt geschieht: Die Anfrage wird nicht entschieden (kein Nachweis), und ohne Nachweis wird nichts gespeichert | bis K1 wurde erst beim Speichern geprüft, nachdem der Lauf stattgefunden hatte (B-08) |
| `test_protection_consolidated.py::test_external_ai_needs_every_copy_of_the_partition` | fragt die Entscheidung (`examine_model_request`) statt der privaten Methode des Wissensspeichers | dieselbe Regel, jetzt an der einen Stelle |
| `test_reports.py::test_workspace_reports_use_own_and_public_documents_only` | die interne Datei wird mit der Erlaubnis zur externen Verarbeitung importiert | Entscheidung E2: Ein gelisteter Endpunkt bekommt nur Inhalt von Originalen mit dieser Erlaubnis |

`test_review_effort.py::test_a_verbatim_claim_cannot_be_written_by_a_person_or_a_model` ist unverändert und
besteht; sein Modelllauf nennt ein Original ohne Laufnachweis und scheitert jetzt schon daran, bevor die Regel
»nie eine wörtliche Aussage« greift. Diese Regel prüft mit Laufnachweis ein neuer Test in
`tests/test_k1_model_ways.py`.

Kein Test wurde entfernt oder übersprungen. Die drei verbliebenen Markierungen »erwartet rot« sind mit der
Anbindung der Modellwege entfallen; K1 hat keine mehr.

*Kommandozeilenvertrag:* neue Aktion `workspace register-model-runtime` mit `--base-url`, `--runtime`, `--model`,
`--model-digest`; neue Option `--confirm-report-origin` bei `case package`.

*Bekannte Grenzen dieses Stands:*

- `authorize` und `Way` standen zu diesem Zeitpunkt noch in `data/protection.py`; sie sind mit der Annahme von
  Prüfpunkt 3 entfernt (Nachtrag »Annahme von Prüfpunkt 3 … Abschlussarbeiten«).
- Der Wächter spricht HTTP über TCP; Laufzeiten an einem Unix-Socket kennt die Entscheidung, der Adapter
  erreicht sie nicht.
- Ein Ersatzmodell, das Tests anstelle des Adapters einsetzen, wird je Anfrage ebenso entschieden, hat aber
  keine Verbindung; als lokale Laufzeit kann es deshalb nie gefragt werden.
- Die Prüfsumme eines Modells nennen OpenAI-kompatible Laufzeiten in der Regel nicht; die Modellidentität bleibt
  dann »nicht geprüft«.
- Eine Anfrage, die schon gesendet ist, wird nicht zurückgeholt; eine strengere Stufe oder eine Sperre wirkt ab
  der nächsten Anfrage.

**Nachtrag K1, Korrektur von Prüfpunkt 3 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `de689c0`.
Prüfpunkt 3 ist nicht angenommen. Die fünf Punkte der Prüfung, je mit dem, was am Code von `de689c0` bestätigt
oder widerlegt wurde. 17 neue Tests in `tests/test_k1_model_ways.py` (Abschnitt »review of `de689c0`«); sie
wurden gegen den Code von `de689c0` ausgeführt, bevor etwas geändert war.

| Punkt | Auf `de689c0` | Behebung |
|---|---|---|
| 1. Laufnachweis vor Ergebnis | **Bestätigt (Verhalten).** Konnte der Nachweis nicht geschrieben werden, gab `analyze-original` eine Zeile aus, speicherte den Lauf als analysiert und endete mit Erfolg; `report` schrieb den Bericht und exportierte ihn mit `--out-dir`, mit `run_proof: null`. `ModelGuard.finish()` vergaß außerdem die gesendeten Anfragen, bevor der Nachweis geschrieben war | Ohne Nachweis scheitert der Befehl. Die Analyse behält von diesem Lauf kein Ergebnis: seine Auszüge stehen als »no proof« (offen, werden beim nächsten Lauf erneut analysiert), seine Befunde entfallen, der Lauf trägt `state: "no proof"` und `requests_sent` (beantwortet, unbekannter Verbleib). Der Bericht wird weder geschrieben noch exportiert. Beide sagen, wie viele Anfragen den Endpunkt erreicht haben können. Der Wächter behält die gesendeten Anfragen, bis der Nachweis geschrieben ist |
| 2. Antwort und übernommene Vorschläge | **Bestätigt (Verhalten)** für fünf Fälle: Wortlaut des einen Vorschlags mit dem Zitat eines anderen, andere Art, andere Richtung des Belegs, derselbe Vorschlag zweimal, Beleg weggelassen. Alle wurden gespeichert, weil jede Zeichenkette für sich in der Antwort gesucht wurde. **Gegenbeleg:** Ein Zitat, das die Antwort gar nicht enthält, wurde schon auf `de689c0` abgelehnt | Übernommen wird nur ein Vorschlagsobjekt der Antwort als Ganzes: Wortlaut, Art, Wiedergabe und Belege (Original, Zitat, Richtung, Fundstelle) zusammen müssen einem Objekt der Antwort gleichen. Jedes Objekt der Antwort deckt einen Vorschlag. Die Suche nach Zeichenketten ist entfernt. Der Fall, unter dem der Aufrufer einen Vorschlag ablegt, ist keine Angabe des Modells und nicht Teil des Vergleichs |
| 3. Lokale Prozessidentität | **Bestätigt (Verhalten):** Die Prozessprüfung lief einmal vor der Anfrage; ein Wechsel des Prozesses während der Anfrage blieb unbemerkt, der Lauf galt als geprüft. Eine Eintragung, die zwischen den Prüfungen und der Entscheidung geändert wurde, blieb unbemerkt (die Prüfungen galten der alten, die Entscheidung der neuen). Mehrere Lauscher und ein Prozess mit nur ähnlichem Namen waren schon abgelehnt (Tests des vorigen Nachtrags, unverändert grün) | Die Prüfung läuft nach der Antwort noch einmal; ist es nicht mehr derselbe einzelne Prozess (Prozessnummer und Name), wird die Antwort verworfen, die Anfrage steht im Nachweis mit `after` und »not verified«. Die Entscheidung bekommt die Eintragung, gegen die geprüft wurde, und lehnt ab, wenn das Manifest inzwischen eine andere nennt. Kein neuer Mechanismus, dieselbe Prüfung zweimal |
| 4. Endpunktklasse | **Bestätigt (Verhalten):** `report` leitete »extern« aus `OI_TRUSTED_MODEL_ENDPOINTS` ab, nicht aus der Klasse der Entscheidung. Eine eingetragene lokale Laufzeit galt in der Vorprüfung als extern (verlangte `--allow-external`), `pipeline.collect` schloss deshalb Passagen interner Dateien aus, und der Vermerk sagte »extern«. Davor scheiterte schon die Konfiguration: reines HTTP war nur für gelistete Endpunkte zugelassen, auch `analyze-original` erreichte eine eingetragene Laufzeit an `http://127.0.0.1` deshalb nicht | Beide Befehle fragen die Klasse an einer Stelle (`ai/model.py: endpoint_kind`, die Ableitung der Entscheidung) und verwenden sie für Vorprüfung, Sammlung, Vermerk (`endpoint_class`, `external_transmission`, `basis`) und Hinweis. Ein Wortlaut für alle (`ENDPOINT_TRUST`). Reines HTTP ist für eine wörtliche Loopback-Adresse zugelassen; ob sie lokal ist, entscheidet weiter allein die Eintragung |
| 5. Einmaligkeit des Nachweises | **Teilweise widerlegt, teilweise bestätigt.** *Gegenbeleg:* Bei acht gleichzeitigen Übernahmen speicherte schon `de689c0` genau eine (die Prüfung stand in der Schreibtransaktion). *Bestätigt (Verhalten):* Die Textsuche `configuration LIKE` hielt einen Nachweis für verbraucht, sobald irgendein gespeicherter Lauf dessen Kennung in seiner Konfiguration nur erwähnte | Strukturelle Einmaligkeit ohne Schemaänderung: `protection.use_run` legt neben dem Nachweis eine Markierungsdatei exklusiv an (`O_EXCL`), innerhalb der speichernden Transaktion; von beliebig vielen Aufrufern gelingt das einem. Scheitert die Transaktion, wird die Markierung zurückgenommen. Beide `LIKE`-Abfragen sind entfernt |

*Was der Lauf der 17 neuen Tests gegen `de689c0` zeigt und was nicht* (16 dort rot, einer grün):

- Am **Verhalten** rot: Analyse und Bericht ohne Nachweis (2), die fünf genannten Kombinationen zu Punkt 2,
  Prozesswechsel und geänderte Eintragung (2), Bericht mit lokaler Laufzeit in `standard` und
  `keine_externe_ki` (2), Analyse mit lokaler Laufzeit (1), die bloße Erwähnung eines Nachweises (1).
- Nur an der **Schnittstelle** rot, kein Verhaltensbeleg: `test_an_analysis_with_its_proof_says_so` (das Feld
  `state` gab es nicht); der Fall »Zitat, das die Antwort nicht enthält« (schon abgelehnt, nur der Wortlaut der
  Meldung ist neu); `test_of_many_at_once_one_stores_a_result_on_a_proof` (genau eine Übernahme gelang schon dort;
  rot nur, weil es die Markierungsdatei nicht gab).
- Dort grün: `test_proposals_exactly_as_the_answer_holds_them_are_taken_over`.

*Lokale Prozessidentität: was technisch geprüft ist und was Annahme bleibt.*

| | |
|---|---|
| Geprüft | Die Adresse, mit der der Socket verbunden ist, ist eine Loopback-Adresse und die des Bescheids. Vor der Anfrage und nach der Antwort lauscht genau ein Prozess für diese Adresse am Port; sein voller Name ist der eingetragene; es ist beide Male dieselbe Prozessnummer. Die Eintragung im Manifest ist bei der Entscheidung dieselbe wie bei den Prüfungen. Wo die Laufzeit es nennt: Modellname und Prüfsumme |
| Nicht geprüft, Annahme | Dass der Prozess, der am Port lauscht, auch der ist, der **diese** Verbindung angenommen hat (das Betriebssystem ordnet einen verbundenen Socket der Gegenseite nicht über eine tragbare Schnittstelle einem Prozess zu). Dass zwischen den beiden Blicken nichts gewechselt und zurückgewechselt hat. Dass ein Prozess mit dem eingetragenen Namen das eingetragene Programm ist (der Name ist frei wählbar). Dass die Laufzeit nichts weiterleitet |
| Nicht feststellbar | Ohne `lsof` oder `ss`, oder ohne Recht, fremde Prozesse zu sehen: »nicht geprüft«, nie »bestanden«; die Folge je Stufe steht in ADR-079, Abschnitt 10 |

Weiter gilt: keine erzwungene Prozess- oder Netzisolation. Eine Zuordnung von Socket zu Prozess (etwa über
Berechtigungsnachweise der Gegenseite an einem Unix-Socket) wäre ein neuer Mechanismus und ist nicht gebaut; sie
bräuchte eine eigene Architekturentscheidung.

*Geänderte bestehende Tests dieser Korrektur:*

| Test | Änderung | Grund |
|---|---|---|
| `tests/test_k1_model_ways.py`: Konstante `SAID` (Antwort des Modells in den Tests aus Prüfpunkt 3) | die Antwort hat die Form von Vorschlagsobjekten (Wortlaut, Art, Belege), einmal zusätzlich als wörtliche Aussage | Punkt 2: Übernommen wird ein Objekt der Antwort. Der Test »nie eine wörtliche Aussage« prüft damit den strengeren Fall: Auch wenn das Modell selbst »wörtlich« sagt, wird es nicht so gespeichert |
| `test_topics_protection.py`: Fall »proposal« und `test_a_claim_made_while_its_case_is_deleted_is_not_stored` | die Antwort des Laufs (Testhilfe `proven`) hat die Form von Vorschlagsobjekten statt einer freien Zeichenkette | Punkt 2; was die Tests prüfen (Löschung und Neuanlage eines Falls während des Speicherns), ist unverändert. Mit der alten Antwort scheiterte `propose` schon vor der geprüften Stelle; im ersten vollständigen Lauf auf `47ccdb0` waren beide deshalb rot |

Kein Test wurde entfernt, übersprungen oder abgeschwächt. `authorize` und `Way` sind unverändert (eigener
Bereinigungsschritt).

*Grenzen, die nach dieser Korrektur bleiben:*

- Die Bindung eines Vorschlags an die Antwort verlangt, dass die Antwort Vorschlagsobjekte in der genannten Form
  enthält. Eine Antwort in freier Form deckt keinen Vorschlag; wer sie in Vorschläge umformt, bekommt sie nicht
  als Modellvorschläge gespeichert.
- Die Markierung »verwendet« ist eine Datei, der gespeicherte Lauf eine Zeile der Datenbank. Endet der Prozess
  zwischen Markierung und Abschluss der Transaktion, bleibt der Nachweis verbraucht, ohne dass etwas gespeichert
  wurde (geschlossen gescheitert; der Modelllauf müsste wiederholt werden). Wer Dateien im Speicher von Hand
  löscht, kann die Markierung entfernen; dagegen schützt K1 nicht (wie beim Nachweis selbst).
- Scheitert der Nachweis einer Analyse, sind die Anfragen dieses Laufs schon gesendet und in der Analysedatei
  nur gezählt (`requests_sent`), nicht mit Prüfsummen belegt; die schrittweise gespeicherten Zwischenstände
  dieses Laufs werden am Ende ersetzt. Bricht der Prozess vorher ab, bleiben sie stehen, ohne Nachweis und ohne
  den Vermerk »no proof« (wie im vorigen Nachtrag: kein Nachweis bei Abbruch).
- Die zweite Prozessprüfung findet einen Wechsel erst, nachdem die Anfrage gesendet ist.

**Nachtrag K1, Restkorrekturen zu Prüfpunkt 3 nach der Codeprüfung (29.11.2026).** Geprüfter Stand `aed2ea9`.
Die fünf Korrekturen des vorigen Nachtrags sind weitgehend angenommen. Entscheidungen des Eigentümers zu den
dort vorgelegten Punkten: reines HTTP für wörtliche Loopback-Adressen angenommen (nicht eingetragene Endpunkte
bleiben extern); Vorschlagsobjekte einschließlich `rendering` angenommen; die Markierungsdatei angenommen, sofern
die Einmaligkeit auch bei unklarem Transaktionsausgang hält; **nicht nachgewiesene Analysezwischenstände nicht
angenommen**; die dokumentierten Grenzen der lokalen Prozessidentität für K1 angenommen. Vier Restkorrekturen,
15 neue Tests (`tests/test_k1_model_ways.py`, Abschnitt »review of `aed2ea9`«), vor den Änderungen gegen den Code
von `aed2ea9` ausgeführt: 12 rot, 3 grün.

| Rest | Auf `aed2ea9` | Behebung |
|---|---|---|
| R1 Dateisystemfehler beim Laufnachweis | **Bestätigt (Verhalten).** `record_run` ließ jeden Fehler des Dateisystems (`mkdir`, `open`, `write`, `flush`, `fsync`) als `OSError` durch; die Befehle fingen nur die Ablehnung der Entscheidung. `analyze-original` und `report` endeten mit einer unbehandelten Ausnahme; die Analysedatei behielt den Auszug als analysiert. Der Nachweis wurde unmittelbar unter seinem Namen geschrieben: Nach einem gescheiterten `fsync` stand dort eine vollständige, nach einem abgebrochenen Schreiben eine halbe Datei. **Gegenbeleg:** Eine halbe Nachweisdatei wurde schon auf `aed2ea9` nicht als Nachweis gelesen (`read_run` verlangt gültiges JSON mit allen Feldern) | Der Nachweis wird unter einem anderen Namen (`<Lauf>.unfertig`) geschrieben und synchronisiert und erst dann unter seinen Namen verlinkt (schlägt fehl, wenn es den Namen gibt). Scheitert ein Schritt, steht am Ort des Nachweises nichts, die unfertige Datei wird entfernt, und `record_run` gibt eine Ablehnung zurück, die beide Befehle wie jede andere behandeln: gescheitert, kein Ergebnis, Zahl der gesendeten Anfragen genannt. (Der Ersatzweg für Dateisysteme ohne harte Verweise, eine Umbenennung nach Existenzprüfung, ist mit der Annahme von Prüfpunkt 3 entfallen: nächster Nachtrag) |
| R2 Bewertungen früherer Befunde | **Bestätigt (Verhalten).** Lauf 1 extrahiert einen Befund (nachgewiesen). Lauf 2 setzt fort und bewertet ihn; sein Nachweis scheitert. Die Bewertung aus Lauf 2 blieb im Befund aus Lauf 1 stehen (die Korrektur des vorigen Nachtrags verwarf nur Auszüge und Befunde des laufenden Laufs) | Zu Beginn eines Laufs wird der nachgewiesene Stand festgehalten. Scheitert der Nachweis, wird genau dieser Stand gespeichert, ergänzt um den Vermerk des Laufs (`state: "no proof"`, `requests_sent`) und die Auszüge des Laufs als »no proof«. Befunde, Bewertungen, Verbrauch und Angaben zur Übermittlung früherer Läufe bleiben unverändert (Test mit drei Läufen: nachgewiesen, ohne Nachweis, erneut mit Nachweis) |
| R3 Abbruch und Wiederaufnahme | **Bestätigt (Verhalten).** Jede Zwischenspeicherung zeigte den Auszug als analysiert, ununterscheidbar von einem abgeschlossenen Lauf. Endete der Prozess nach der Antwort und vor dem Nachweis, blieb das so stehen; die Wiederaufnahme hielt den Auszug für erledigt und fragte nicht mehr. **Gegenbeleg:** Bewertungen eines abgebrochenen Laufs standen auch auf `aed2ea9` nicht in der Datei (sie wurden erst nach dem Nachweis gespeichert) | Solange ein Lauf keinen Nachweis hat, steht auf der obersten Ebene der Analysedatei nur, was frühere Läufe nachgewiesen haben; was der laufende Lauf bringt, steht ab der ersten Speicherung unter `provisional` mit dem Vermerk »provisional: not proven«. Mit dem Nachweis wird der Stand des Laufs zur Analyse. Die Wiederaufnahme verwirft `provisional`, vermerkt »ended without proof« und fragt die Auszüge erneut. Andere Leser der Analysedateien (`graph import`, Prüfoberfläche) lesen die oberste Ebene und sehen damit nur Nachgewiesenes |
| R4 Einmaligkeit bei unklarem Ausgang | **Bestätigt (Verhalten):** Die Markierung wurde nach jedem Fehler zurückgenommen, auch nach einem Fehler **nach** erfolgreichem Commit; der Nachweis war dann wieder frei, obwohl ein Lauf auf ihm gespeichert war. Der Test »Fehler beim Commit« ist auf `aed2ea9` ebenfalls rot, belegt aber nur die geänderte Regel (dort wurde nach dem Zurückrollen freigegeben), keinen Fehler | Die Markierung wird **nie** zurückgenommen (`release_run` ist entfernt). Sie wird als letzter Schritt in der speichernden Transaktion gesetzt, wenn nur noch der Commit aussteht. Fehler davor: sicher zurückgerollt, keine Markierung. Ab diesem Schritt: gespeichert oder Ausgang ungewiss, die Markierung bleibt |

*Was die 15 Tests auf `aed2ea9` zeigen:* am Verhalten rot sind R1 (fünf Schritte für die Analyse, zwei für den
Bericht), R2, R3 (Abbruch) und R4 (Fehler nach dem Commit). Nur an der Schnittstelle oder an der geänderten Regel
rot, kein Verhaltensbeleg: `test_what_a_run_saves_before_its_proof_is_marked_provisional` (das Feld gab es nicht)
und R4 »Fehler beim Commit«. Grün schon dort: halber Nachweis ist kein Nachweis; Bewertungen eines abgebrochenen
Laufs werden nicht übernommen; ein Fehler vor dem Commit verbraucht den Nachweis nicht.

*Fehlerpfade der Markierung (R4), vollständig:*

| Wo der Fehler auftritt | Transaktion | Markierung | Folge |
|---|---|---|---|
| Vor dem Setzen (Prüfung der Vorschläge, Fall gelöscht, »wörtlich«, Fehler beim Einfügen) | sicher zurückgerollt | nicht gesetzt | Nachweis bleibt verwendbar |
| Beim Setzen: ein anderer hat sie schon gesetzt | zurückgerollt | die des anderen bleibt | abgelehnt (»used for a stored run already«) |
| Beim Setzen: Dateisystemfehler beim Anlegen | zurückgerollt | nicht gesetzt | abgelehnt; Nachweis bleibt verwendbar |
| Beim Commit | Ausgang für den Aufrufer ungewiss | bleibt | Nachweis verbraucht; der Vermerk des gescheiterten Versuchs sagt, dass der Ausgang ungewiss ist |
| Nach erfolgreichem Commit (Freigabe der Sperre, Rückgabe) | gespeichert | bleibt | Nachweis verbraucht, Lauf gespeichert, kein zweiter |
| Prozessende zwischen Setzen und Commit | nicht gespeichert | bleibt | Nachweis verbraucht ohne Ergebnis; der Modelllauf muss wiederholt werden |

»Abrupter Prozessabbruch« ist in den Tests ein Ende des Befehls an der Stelle des Nachweises durch eine
Ausnahme, die nichts abfängt; danach wird nichts mehr geschrieben, die Datei ist also die der letzten
Zwischenspeicherung. Ein Abbruch mitten im Schreiben der Analysedatei ändert daran nichts: Sie wird unter einem
anderen Namen geschrieben und ersetzt die alte in einem Schritt.

*Grenzen, die bleiben:*

- Ein Nachweis kann verbraucht sein, ohne dass ein Lauf gespeichert ist (Fehler beim Commit, Prozessende). Das
  ist gewollt geschlossen gescheitert; es gibt keinen Befehl, der eine Markierung aufhebt.
- Nach einem Fehler beim oder nach dem Commit wird der Versuch als gescheitert vermerkt, obwohl der Lauf
  gespeichert sein kann; der Vermerk sagt das.
- Scheitert der Nachweis oder endet der Prozess, sind die Anfragen des Laufs gesendet. Nach gescheitertem
  Nachweis nennt die Analysedatei ihre Zahl; nach einem Prozessende steht dort nur, dass ein Lauf ohne Nachweis
  endete, nicht wie viele Anfragen er gesendet hat.
- Nach einem Prozessende kann eine Datei `<Lauf>.unfertig` am Ort der Nachweise zurückbleiben. Sie trägt keinen
  Namen eines Nachweises und wird nie als einer gelesen.
- Der Nachweis wird nach dem Verlinken nicht noch einmal mit dem Verzeichnis synchronisiert; ein Stromausfall
  unmittelbar danach kann ihn kosten. Dann fehlt er, und ohne ihn wird nichts gespeichert.
- Analysedateien aus der Zeit vor dieser Korrektur tragen keinen Vermerk; sie gelten wie bisher.

**Nachtrag K1, Annahme von Prüfpunkt 3 mit Restauflagen und Abschlussarbeiten (29.11.2026).** Geprüfter Stand
`ca733a9`. Prüfpunkt 3 ist mit zwei Restauflagen angenommen; R2 und R4 sind abgeschlossen. Freigegeben wurden
außerdem: das Entfernen von `authorize` und `Way`, die Arbeitspakete 7 und 9 und die Vorbereitung der Abnahme auf
dem MacBook. Dieser Nachtrag ersetzt die früheren Vermerke »noch offen« zu diesen Punkten.

*Restauflage 1: Laufnachweis ohne nicht exklusiven Schritt.*

| Auf `ca733a9` | Jetzt |
|---|---|
| Auf einem Dateisystem ohne harte Verweise wurde der Nachweis nach einer Existenzprüfung umbenannt; zwischen Prüfung und Umbenennen ist das nicht exklusiv und könnte eine vorhandene Datei ersetzen | Kein Ersatzweg mehr: Kann das Dateisystem nicht verlinken, wird abgelehnt, es entsteht kein Nachweis und damit kein Ergebnis (Test mit `EPERM` beim Verlinken; dort rot: der Nachweis wurde geschrieben) |
| Die unfertige Datei hatte einen festen Namen je Lauf (`<Lauf>.unfertig`) und wurde vor dem Schreiben entfernt, auch wenn sie von einem anderen Versuch stammte | Jeder Schreibvorgang hat einen eigenen, zufälligen Namen (`<Lauf>.<Zufall>.unfertig`), exklusiv angelegt; nur diese eine Datei wird am Ende entfernt (Test; dort rot: die Datei des anderen Versuchs war weg) |
| – | Was am Namen eines Nachweises steht, wird nie überschrieben, was immer es ist (Test; schon dort grün) |

*Restauflage 2: tatsächlicher Abbruch eines Analyseprozesses.*
`test_a_killed_analysis_process_leaves_no_result_and_its_transmissions_count_as_unknown` startet
`analyze-original` als eigenen Prozess gegen einen Server auf der Schleifenadresse. Der Server beantwortet die
erste Anfrage und tötet den Prozess mit `SIGKILL`, sobald die zweite eingegangen ist: Der erste Auszug ist
beantwortet und zwischengespeichert, die zweite Anfrage ist gesendet, der Nachweis nicht geschrieben. Danach:
keine Befunde und kein analysierter Auszug auf der obersten Ebene der Datei, der Zwischenstand unter
`provisional`, kein Nachweis. Ein zweiter Prozess setzt fort (`--resume`), fragt beide Auszüge erneut, endet mit
Nachweis; die Datei vermerkt den abgebrochenen Lauf als »ended without proof«.
**Zahl der Übertragungen:** Sie ist für einen so beendeten Lauf nirgends vermerkt und aus dem Zwischenstand nicht
ableitbar (im Test zeigt er einen beantworteten Auszug, gesendet waren zwei Anfragen). Deshalb steht dort
ausdrücklich `requests_sent: "unknown"`, im Zwischenstand von der ersten Speicherung an und im Vermerk des Laufs
nach der Wiederaufnahme; der Befehl sagt es beim Fortsetzen. Auf `ca733a9` fehlte diese Angabe (beide Tests dort
rot an diesem Feld; das Verhalten bei Abbruch selbst war dort schon richtig).

*Entfernte Schnittstellen.* `authorize`, `Way` und der Wrapper `GuardedModel` sind entfernt; kein Modul rief sie
mehr auf. Ein Architekturtest hält fest, dass es sie nicht mehr gibt und kein Modul sie nennt. Umgestellte
bestehende Tests, je mit derselben Prüfung an der zentralen Entscheidung:

| Test | Bisher | Jetzt |
|---|---|---|
| `test_protection.py::test_without_a_level_nothing_leaves_the_workspace` | `authorize` für jeden `Way` | `require_level` für jede Ausgabeart, jede Endpunktklasse und die drei früheren weiteren Wege (Upload, Veröffentlichung, Inhalt über das Netz senden) |
| `…::test_an_unknown_level_in_the_manifest_counts_as_none` | `authorize(…, Way.EXPORT)` | `require_level` für Ausgabe an Dritte und zusätzlich für einen externen Endpunkt |
| `…::test_keine_externe_ki_refuses_external_processing_whatever_a_source_permits` | `authorize(…, Way.EXTERNAL_AI, originals)` | `examine_model_request` für das Original und einen externen Endpunkt, zusätzlich `require_level`; Gegenprobe im offenen Bereich unverändert |
| `…::test_standard_still_needs_the_operator_and_every_original` | zwei Ablehnungen (ohne Zustimmung der Bedienperson; internes Original ohne Erlaubnis) | dieselben zwei; die fehlende Zustimmung wird an einem Original geprüft, das es erlaubt (die Entscheidung verlangt ein Original), mit dem Grund in der Meldung. Dazu: ein erlaubendes Original deckt kein anderes; Gegenprobe erlaubt |
| `…::test_no_level_is_a_permission_for_upload_publication_or_sending_content` | `authorize` für drei `Way` | `require_level` mit denselben drei Wegen; die Entscheidung lehnt jede Art ab, die sie nicht kennt (dafür eine Zeile in `_workspace_level`) |
| `…::test_the_level_is_read_at_every_decision_and_unreadable_counts_as_unknown` | `authorize` | `require_level` und `examine_model_request` für ein öffentliches Original, dieselben Schritte. (Dieser Test läuft als root nicht; die erste Umstellung fragte ohne Original und war in der CI auf `1552059` rot) |
| `…::test_a_level_made_stricter_during_an_analysis_stops_the_next_request` | `GuardedModel` mit `authorize` | der Wächter des Modelladapters mit dem echten Adapter: erste Anfrage gesendet, zweite nach verschärfter Stufe nicht |
| `test_shared_rules.py` (zwei Tests zur externen KI bei interner Datei mit öffentlicher Adresse) | `authorize(…, Way.EXTERNAL_AI, originals)` | `examine_model_request` für das Original und einen externen Endpunkt |

Keine Prüfung ist entfallen; vier Tests prüfen mehr als zuvor. Das Nachstellungsskript des Audits (`scripts/audit/reproduce.py`, Szenario 1) fragt statt
`authorize` jetzt `require_level` für eine Ausgabe an Dritte; die Tests, die es laden, sind unverändert.

*Arbeitspaket 7: Chrome für den PDF-Druck.* Untersucht mit `strace` (Dateizugriffe und `connect`) an einem
echten Headless-Druck, Chrome for Testing 158.0.8127.36 unter Linux, mit einer Probeseite, die ein Kennwort im
Text, ein Bild an einer IP-Adresse und ein Stylesheet an einem Namen im Netz nennt.

| Frage | Beobachtet mit den Einstellungen vor K1 | Jetzt |
|---|---|---|
| Legt Chrome Seiteninhalt im Profil ab? | Ja: das Kennwort der Probeseite stand in `History`, in zwei Sitzungsdateien und in einer Datenbank des Profils | Das Profil liegt in der Zwischenablage neben dem Inhalt (nicht im Paket) und wird mit ihr entfernt, auch bei Fehler und Abbruch |
| Dateien außerhalb des Profils? | `~/.config/…/Crash Reports/` (angelegt, hier ohne Absturz leer); fünf Dateien `.org.chromium.Chromium.*` und ein Verzeichnis mit Socket im temporären Verzeichnis des Systems, bei Erfolg sofort wieder entfernt; nach einem `SIGKILL` blieben das Socket-Verzeichnis und einmal eine dieser Dateien zurück (das Kennwort stand nicht darin) | Absturzdaten, Cache, Chromes eigene Konfiguration und sein temporäres Verzeichnis liegen in der Zwischenablage. Im Nachlauf mit `strace`: keine Datei außerhalb, nichts zurückgelassen |
| Netzverbindungen? | Ja: `connect` zur IP-Adresse des Bildes und zum Proxy der Umgebung für das Stylesheet. »Hintergrundnetz aus« betrifft nur Chromes eigene Dienste, nicht was die Seite nennt | Alle Anfragen der Seite gehen an einen Port dieses Rechners; beobachtet: nur `connect` dorthin. Das PDF entsteht trotzdem. (Zunächst der feste Port 9, auf die Annahme hin, dass dort nichts lauscht; seit der abschließenden Nachprüfung ein vom druckenden Prozess gehaltener Port, siehe dort) |
| Fehlerpfade | – | Start unmöglich, Zeitüberschreitung, kein brauchbares PDF: je Test; die Ausgabe von Chrome wird verworfen, nicht protokolliert |

Ein Befund der Untersuchung bestimmt die Umsetzung: Chrome legt in seinem temporären Verzeichnis einen Socket an.
Liegt dieses Verzeichnis unmittelbar in der Zwischenablage, wird der Pfad zu lang und Chrome bricht ab
(»Socket path too long«). Deshalb erreicht Chrome es über einen Verweis mit kurzem Namen (`/tmp/oi-<Zufall>`),
der selbst nichts enthält und nach dem Druck entfernt wird.

**Nicht untersucht und deshalb keine Zusage:** Chrome unter macOS (dort greifen `XDG_CONFIG_HOME` und
`XDG_CACHE_HOME` nicht; ob Chrome dort außerhalb des Profils schreibt, zeigt erst die Abnahme auf dem MacBook);
andere Chrome-Versionen; der Fall eines tatsächlichen Absturzes mit Speicherabbild; ob der kurze Verweis unter
macOS genügt (dort ist die Grenze für Socket-Pfade niedriger). Die Umlenkung der Anfragen ist eine Einstellung
des Browsers, keine erzwungene Netzisolation.

*Arbeitspaket 7: Docling für Office-Formate.* Untersucht mit `strace` an Docling 2.154.0 unter Linux (optionale
Gruppe `documents` in einer getrennten Umgebung), je DOCX, XLSX und PPTX: unbeschädigt, abgeschnitten und mit
einem zerstörten XML-Teil, in dem das Kennwort als Elementname steht.

| Frage | Beobachtet |
|---|---|
| Netzverbindungen | keine (`connect` kam nicht vor) |
| Dateien außerhalb | keine mit Inhalt. Eine leere temporäre Datei beim Import des Pakets `dill`, sofort entfernt, bevor ein Dokument gelesen ist. Sonst nur Bytecode-Dateien der Pakete in der Python-Umgebung |
| Fehlerpfade | abgeschnitten: als Format nicht erkannt, »unsupported«; zerstörtes XML: »failed« mit dem Namen des Docling-Moduls und der Prüfsumme des Dokuments. Kein Dokumentinhalt in den Warnungen oder in der Ausgabe von Docling |
| Was Docling ausgibt | bei einem ungültigen Dokument eine Zeile mit dem **Dateinamen** auf stderr (»Input document vermerk.docx is not valid«). Der Name ist kein Inhalt, kann aber sprechend sein; er bleibt auf dem Terminal der Bedienperson (Verantwortungsgrenze) |

Als Test festgehalten (`tests/test_documents_docling.py`, neun Fälle; läuft, wo Docling installiert ist, also im
macOS-Workflow). **Nicht untersucht:** ältere Office-Formate, eingebettete Objekte und Bilder in Office-Dateien,
OCR, andere Dokumentbibliotheken.

*Arbeitspaket 7: temporäre Dateien und Fehlerpfade des Pakets.*

- **Temporäres Verzeichnis des Systems:** Nach K1 benutzen es nur noch die zwei eingefrorenen Module des
  Goldstandards (`review/gold.py`, `review/gitsync.py`, Weg 18); ein Architekturtest hält das fest.
- **Protokolle:** Das Paket protokolliert an fünf Stellen, alle im Schreiber (`data/output.py`): Pfade und
  Gründe nicht entfernter Reste, kein Inhalt. Es gibt keine Protokolldatei und keine Ausgabe von
  Programmabläufen (kein `traceback`).
- **Fehlermeldungen der Modellanbieter** verlassen den Adapter nicht (Prüfpunkt 3, Tests dort); Ablehnungen der
  Entscheidung nennen Gründe, nie Anfragekörper oder Schlüssel (Tests dort).
- **`.tmp`-Dateien der Analysen und Berichte** im Bereich: unverändert, B-25, K2 (so im Auftrag).
- **Nicht untersucht:** jede einzelne Fehlermeldung des Pakets auf mittelbar enthaltene Dokumentinhalte (etwa
  ein Titel in einer Meldung). Geprüft sind die genannten Stellen; eine Zusage für alle Meldungen gibt es nicht.

*Arbeitspaket 9: Messwerte vor und nach K1.* Gemessen mit `scripts/audit/measure.py` (Anhang A), kleiner
Datensatz, je ein frisch gebauter Speicher mit dem Code vor K1 (`6056165`) und nach K1, drei Wiederholungen, ein
Messprozess ohne weitere Last, dieselbe virtuelle Maschine wie in Anhang A (nicht das Zielgerät). Von 48
gemessenen Vorgängen haben 45 dieselbe Zahl von Anweisungen wie vorher. Geändert:

| Vorgang | Zeit vor | Zeit nach | Anweisungen vor | Anweisungen nach | Schreibsperre vor | nach |
|---|---:|---:|---:|---:|---:|---:|
| Artikel: Export | 0,93 s | 1,17 s | 18.579 | 25.250 (+36 %) | 0,05 s | 0,17 s |
| Sammlung: Export | 7,24 s | 7,73 s | 103.649 | 137.389 (+33 %) | 2,31 s | 2,67 s |
| Seite `/quellen` | 0,49 s | 0,82 s | 2.263 | 2.443 (+8 %) | – | – |

Der Zuwachs bei den Exporten ist die zweite Auflösung des Gegenstands durch die Entscheidung in der
Schreibtransaktion (ADR-079: Der Aufrufer liefert die Grundlagen nicht mehr selbst). Die Vorprüfungen, Freigaben
und alle lesenden Vorgänge sind in den Anweisungen unverändert; Zeitunterschiede unter 30 % liegen im Rauschen
der Messung. Die vorhandene Last durch wiederholte Sperrabfragen (B-01 bis B-04) ist nicht Gegenstand von K1.

| Weiterer berührter Vorgang | vor K1 | nach K1 |
|---|---|---|
| `originals export` eines Originals (ganzer Befehl, fünf Läufe) | 0,15 bis 0,20 s | 0,16 bis 0,20 s |
| Entscheidung je Modellanfrage (Wächter mit Ersatzverbindung, 200 Anfragen) | keine Entscheidung je Anfrage | 0,6 ms bei einem, 3,3 ms bei zehn Originalen; lokaler Endpunkt 0,8 und 3,2 ms |
| Prozessprüfung eines lokalen Endpunkts (`lsof`, je Anfrage zweimal) | – | rund 27 ms je Aufruf auf dieser Maschine |
| Laufnachweis für 200 Anfragen schreiben | – | 9 bis 14 ms |

**Nicht gemessen:** Fallpaket, Vergleichsseiten, Abdeckungsseite und FtM-Export (der synthetische Datensatz
enthält keine Fälle); der mittlere und der große Datensatz; das Zielgerät.

*Zahl der Tests* (von `pytest` gesammelt, einschließlich der je nach Umgebung übersprungenen): vor K1 (`6056165`) 2.058, mit diesem Stand 2.550. Die Ergebnisse der Läufe stehen in der PR-Beschreibung.

*Abnahme auf dem MacBook: Befehle und erwartete Ergebnisse.* Vorbereitung; die Abnahme selbst führt der
Eigentümer durch. Chrome und, für Schritt 5, eine lokale Modelllaufzeit (Ollama) werden vorausgesetzt.

```bash
# 1. Stand holen und Umgebung herstellen
git fetch origin claude/awesome-heisenberg-r3kgb3 && git checkout FETCH_HEAD
uv sync --locked

# 2. Ein zweites Dateisystem für die Tests über Dateisystemgrenzen (RAM-Laufwerk, 128 MB)
DEV=$(hdiutil attach -nomount ram://262144 | tr -d '[:space:]')
diskutil erasevolume HFS+ oi-ram "$DEV"
export OI_TEST_OTHER_FS=/Volumes/oi-ram

# 3. Ganze Suite, mit Gründen für Übersprungenes
uv run --locked pytest -q -rs

# 4. Die Tests, auf die es auf diesem Gerät ankommt, einzeln
uv run --locked pytest -q -rs tests/test_output_writer.py
uv run --locked pytest -q -rs tests/test_case_package.py -k "chrome"
uv run --locked pytest -q -rs tests/test_k1_model_ways.py -k "real_local_runtime or redirect or killed_analysis"

# 5. Eine echte lokale Laufzeit (Bereich mit der strengen Stufe). Vor dem Ausführen ersetzen:
#    MODELL durch ein vorhandenes Modell (ollama list), "Name" durch den eigenen Namen,
#    KENNUNG durch die Kennung des Originals aus der Ausgabe von "originals list"
uv run open-intelligence workspace create abnahme --protection keine_externe_ki --actor "Name"
uv run open-intelligence workspace register-model-runtime abnahme --base-url http://127.0.0.1:11434/v1 \
  --runtime ollama --model MODELL --actor "Name"
uv run open-intelligence originals import notiz.txt --title "Notiz" --author "Name" --date 2026-11 \
  --workspace abnahme --actor "Name"
uv run open-intelligence originals list --workspace abnahme --actor "Name"
OI_MODEL_BASE_URL=http://127.0.0.1:11434/v1 OI_MODEL=MODELL uv run open-intelligence analyze-original KENNUNG \
  --max-chunks 1 --workspace abnahme --actor "Name" --json

# 6. Aufräumen
hdiutil detach /Volumes/oi-ram
```

| Schritt | Erwartet |
|---|---|
| 3 | kein Fehlschlag. Übersprungen nur: Tests, die Docling und lokale Modelle brauchen (ohne die Gruppe `documents`), Tests für Linux-Werkzeuge. **Nicht** übersprungen: »needs a second file system« |
| 4, Schreiber | alle bestanden, keiner mit »needs a second file system« übersprungen (im macOS-Workflow auf dem Runner grün; hier auf dem eigenen Gerät und Dateisystem) |
| 4, Chrome | `test_a_real_chrome_prints_…` **bestanden, nicht übersprungen**: Chrome druckt das PDF, obwohl die Seite ein Bild im Netz nennt; danach kein `oi-*` und kein `*org.chromium*` mehr unter `/tmp`. Scheitert er, ist das der Befund »kurzer Verweis genügt unter macOS nicht« oder »Chrome schreibt außerhalb«; dann bitte die Ausgabe zurückgeben |
| 4, Modellwege | bestanden. Beim Test mit der echten Schleifenadresse ist die Prozessprüfung je nach Gerät »passed«, »not checked« oder »failed«, nie »passed« ohne Prüfung |
| 5 | Ausgang 0 oder 3 (teilweise). In der Ausgabe: `disclosure.endpoint_class` = `local`, `external_transmission` = `false`; `runs[-1].state` = `proven`; `runs[-1].proof.local_verification` enthält die Prüfungen. Bei `keine_externe_ki` wird nur gesendet, wenn die Prozessprüfung bestanden ist: Lauscht Ollama unter einem anderen Prozessnamen als `ollama`, lehnt der Befehl mit dem gefundenen Namen ab; dann mit diesem Namen neu eintragen. Ohne `--allow-external` und ohne Eintrag in `OI_TRUSTED_MODEL_ENDPOINTS` |
| 5, Gegenprobe | dieselbe Zeile mit `OI_MODEL_BASE_URL=http://127.0.0.1:11435/v1` (nicht eingetragen): Ablehnung »counts as an external service«, nichts gesendet |

Die Abnahme prüft, was auf Linux und im Runner nicht geprüft werden kann: das Dateisystem des Geräts (APFS, ein
zweites Laufwerk), Chrome unter macOS und eine echte lokale Laufzeit mit der Prozessprüfung des Geräts.

*Verbleibende Grenzen von K1 nach diesen Arbeiten* (zusätzlich zu den in den früheren Nachträgen genannten, die
weiter gelten):

- Chrome unter macOS ist nicht untersucht; die Umlenkung der Seitenanfragen und die Ablage sind Einstellungen,
  keine erzwungene Isolation.
- Ein Dateisystem ohne harte Verweise erhält keinen Laufnachweis; Modellläufe sind dort nicht speicherbar.
- Der Dateiname eines ungültigen Dokuments erscheint in der Ausgabe von Docling auf dem Terminal.
- Die Messwerte stammen vom kleinen Datensatz auf einer virtuellen Maschine; Fallwege sind nicht gemessen.

**Nachtrag K1, abschließende Nachprüfung (29.11.2026).** Geprüfter Stand `3cbdc84`. Fünf Punkte; die Architektur
von K1 steht nicht erneut zur Diskussion. Acht neue Tests; die sieben zu den Punkten 1, 3 und 4 liefen vor den
Änderungen gegen den Code von `3cbdc84` und waren dort alle am Verhalten rot. Punkt 2 ist mit einem echten Lauf
nachgestellt.

| Punkt | Auf `3cbdc84` | Jetzt |
|---|---|---|
| 1. Eigentümerschaft des Chrome-Verweises | **Bestätigt.** War der gezogene Name unter `/tmp` schon vergeben, scheiterte das Anlegen, und beim Aufräumen wurde der dort stehende, fremde Verweis entfernt. Ein Fehler beim Entfernen des Verweises ging als Ausnahme durch und überdeckte das Ergebnis | Nur ein selbst erfolgreich angelegter Verweis wird entfernt, und nur solange er noch dorthin zeigt, wohin dieser Aufruf ihn gesetzt hat. Bei vergebenem Namen wird ein anderer gezogen (drei Versuche, 16 Hex-Zeichen); ohne eigenen Verweis wird Chrome nicht gestartet. Ein Fehler beim Entfernen ändert das Ergebnis nicht; der Verweis bleibt dann stehen |
| 2. Chrome-Proxy | **Bestätigt (nachgestellt).** Ein Prozess, der auf `127.0.0.1:9` lauscht, erhielt bei einem echten Druck drei Anfragen: `GET http://192.0.2.1/pixel.png?fall=…` mit vollständiger Adresse samt Abfrageteil, und für HTTPS `CONNECT` mit Rechnername und Port. Die Einstellung schützte also nur, solange dort zufällig nichts lauscht | Der Port ist einer, den der Aufruf selbst an der Schleifenadresse bindet und auf dem er nie lauscht, solange Chrome läuft: Eine Verbindung wird abgewiesen, und kein anderer Prozess kann dort währenddessen lauschen (Test). Nachlauf mit `strace`: drei `connect`, alle zu diesem Port, PDF erstellt |
| 3. Dauerhaftigkeit des Laufnachweises | **Bestätigt.** Die Datei wurde synchronisiert, ihr Verzeichniseintrag nicht; nach einem Stromausfall konnte ein als geschrieben gemeldeter Nachweis fehlen | Nach dem Verlinken wird das Verzeichnis synchronisiert, und wenn es neu angelegt wurde, auch das darüber. Erst dann gilt der Lauf als nachgewiesen |
| 4. Derselbe Bescheid in zwei Nachweisen | **Bestätigt.** Zwei gleichzeitige Aufrufe von `record_run` für zwei Läufe schrieben beide einen Nachweis mit demselben eingelösten Bescheid; auch zweimal im selben Aufruf genannt wurde er angenommen | Die Bescheide werden einzeln unter der Sperre des Registers herausgenommen, bevor etwas geschrieben wird. Von zwei gleichzeitigen Aufrufen bekommt einer den Bescheid, der andere wird abgelehnt; zweimal im selben Aufruf: abgelehnt. Scheitert der Aufruf, gehen die Bescheide zurück ins Register |
| 5. macOS-Workflow | Aus der Zahl der übersprungenen Tests war nicht zu ersehen, ob der Test mit echtem Chrome lief | Ein eigener Schritt führt den Test aus und schreibt in die Zusammenfassung »Chrome test: RUN and passed, with <Pfad>« oder »SKIPPED (no Chrome on this runner)«; läuft er und besteht nicht, scheitert der Workflow |

*Zu Punkt 1, Verhalten bei `SIGKILL` des übergeordneten Prozesses:* Niemand entfernt dann den Verweis. Er bleibt
unter `/tmp` stehen, zeigt in die Zwischenablage (die `sweep` beim nächsten Lauf entfernt, weil ihr Prozess nicht
mehr lebt; danach zeigt er ins Leere) und enthält selbst nichts. `sweep` kennt den Verweis nicht und entfernt ihn
nicht. Chrome ist ein Kindprozess und wird nicht mit beendet; es schreibt weiter in das Arbeitsverzeichnis der
Zwischenablage, bis es fertig ist oder `sweep` sie entfernt. Der gehaltene Port wird mit dem Ende des Prozesses
frei; ein laufendes Chrome richtet seine Anfragen weiter an diesen Port, auf dem dann ein anderer Prozess lauschen
könnte. Das ist nicht behoben.

*Zu Punkt 2, welche Sicherheit die Einstellung tatsächlich bietet:*

| | |
|---|---|
| Gegeben (beobachtet, Chrome for Testing 158 unter Linux) | Was die Seite im Netz nennt (HTTP, HTTPS, Name oder IP-Adresse), fragt Chrome über den eingestellten Proxy an. Dort wird die Verbindung abgewiesen; nichts verlässt den Rechner, und kein anderer Prozess kann die Anfragen entgegennehmen, solange der druckende Prozess lebt |
| Nicht gegeben | Eine erzwungene Netzisolation. Die Einstellung wirkt nur, soweit Chrome sie beachtet. Nicht untersucht sind andere Protokolle und Wege (etwa WebRTC, DNS-Vorabauflösung, QUIC), andere Versionen, Chrome unter macOS, und was Chrome außerhalb des Seitenladens von sich aus sendet (dagegen stehen nur die Schalter »Hintergrundnetz aus« und »keine Komponentenaktualisierung«) |
| Folge | Die verbindliche Netzisolation bleibt eine **offene Architekturanforderung** (ADR-079, Nicht-Entscheidungen; `docs/plan.md`). Kein Dokument und kein Vermerk behauptet sie |

*Zu Punkt 3, Fehlerverhalten und Verbleib des Nachweises, eindeutig:*

| Fehler | Was am Ort des Nachweises steht | Ergebnis von `record_run` | Bescheide |
|---|---|---|---|
| vor dem Verlinken (Verzeichnis, Öffnen, Schreiben, Leeren, Synchronisieren der Datei) | nichts | Ablehnung | zurück im Register |
| beim Verlinken: Name vergeben | was dort stand, unverändert | Ablehnung »recorded already« | zurück im Register |
| beim Verlinken: Dateisystem kann nicht verlinken | nichts | Ablehnung | zurück im Register |
| beim Synchronisieren des Verzeichnisses | nichts: der eben angelegte Eintrag wird zurückgenommen | Ablehnung | zurück im Register |
| beim Synchronisieren des Verzeichnisses, und das Zurücknehmen scheitert auch | eine vollständige Datei, deren Verbleib nach einem Stromausfall ungewiss ist | Ablehnung, die genau das sagt; der Befehl speichert kein Ergebnis dieses Laufs | zurück im Register |
| keiner | der Nachweis, mit synchronisiertem Verzeichniseintrag | der Nachweis | aus dem Register entfernt |

Im vorletzten Fall kann die stehengebliebene Datei später als Nachweis gelesen werden, wenn jemand ihre Kennung
kennt; der Befehl, der sie schrieb, hat sie verworfen und nennt sie nirgends. Die Markierung »verwendet« wird
ebenfalls mit ihrem Verzeichnis synchronisiert, bevor die Transaktion abgeschlossen wird, die sich auf sie
stützt; scheitert das, wird nichts gespeichert und der Nachweis bleibt verbraucht.

*Geänderte bestehende Tests:* der Test der Chrome-Einstellungen aus dem vorigen Nachtrag erwartet statt des festen
Ports 9 einen Port über 1023 und einen Verweis mit bis zu 30 Zeichen (der Name ist jetzt länger). Im Wegeinventar:
`cases/report.py` mit einem gebundenen, nie benutzten Socket; `data/protection.py` mit sieben Schreibstellen.

**Nachtrag K1, Restarbeiten nach der abschließenden Nachprüfung (29.11.2026).** Geprüfter Stand `4a7a506`. Die
Korrektur der fünf Befunde ist bestätigt; der gehaltene Proxy-Port und die Synchronisation der
Verwendungsmarkierung vor dem Commit sind angenommen. Vier eng begrenzte Restarbeiten.

*1. Laufnachweis bei unklarem Ausgang.* Fünf neue Tests, vor den Änderungen gegen `4a7a506` ausgeführt: vier rot
am Verhalten, einer grün.

| Fall | Auf `4a7a506` | Jetzt |
|---|---|---|
| Verlinkt, Verzeichnis nicht synchronisierbar, Entfernen scheitert auch | **Bestätigt.** Die zurückgebliebene Datei war als Nachweis lesbar, und die Bescheide gingen zurück ins Register: Dieselben Anfragen ließen sich für einen zweiten Lauf noch einmal nachweisen | Die Datei bleibt mit ihrer unfertigen Begleitdatei stehen und ist für keinen Leser ein Nachweis. Die Bescheide bleiben verbraucht |
| Konkurrierender Leser zwischen Verlinken und Synchronisation | **Bestätigt.** `read_run` las den Nachweis in diesem Fenster, `use_run` markierte ihn sogar als verwendet | Die unfertige Datei, als die der Nachweis geschrieben wurde, bleibt bis nach der Synchronisation neben ihm stehen; `read_run` nimmt keinen Nachweis, der eine solche Begleitdatei hat. Erst mit ihrem Entfernen ist der Nachweis einer |
| Prozessende zwischen Verlinken und Synchronisation | **Bestätigt.** Bei einer nicht behandelten Unterbrechung räumte der Code die unfertige Datei weg und gab die Bescheide zurück; der Nachweis war lesbar, sein Verbleib ungewiss. (Bei einem getöteten Prozess wäre er ebenso lesbar gewesen) | Ab dem Verlinken wird bei einer Unterbrechung nichts aufgeräumt und nichts zurückgegeben: Der Zustand ist der eines getöteten Prozesses. Die Datei mit Begleitdatei ist kein Nachweis, auch für spätere Prozesse nicht |
| Erstes Anlegen des Nachweisverzeichnisses durch zwei Aufrufe zugleich | **Teils bestätigt.** Beide Nachweise entstanden schon dort (Gegenbeleg: Test grün). Aber nur der Aufruf, der das Verzeichnis selbst anlegte, synchronisierte das Verzeichnis darüber; der andere schrieb in ein Verzeichnis, dessen eigener Eintrag noch nicht gesichert sein musste | Das Verzeichnis darüber wird immer synchronisiert |

Die Regel, die daraus folgt und in `record_run` umgesetzt ist: **Bescheide gehen nur zurück, wenn sicher
feststeht, dass kein Nachweis steht.** Ab dem Verlinken ist das erst wieder sicher, wenn der Eintrag erfolgreich
zurückgenommen wurde. Die Tabelle des vorigen Nachtrags gilt mit dieser Änderung der vorletzten Zeile: Die
stehengebliebene Datei ist **kein** Nachweis und die Bescheide sind **nicht** zurück im Register.

Folgen, die bleiben: Nach einem solchen Fehler oder einem Prozessende an dieser Stelle bleiben zwei Dateien im
Nachweisverzeichnis stehen (`<Lauf>.json` und `<Lauf>.<Zufall>.unfertig`); niemand räumt sie auf, und sie sind
für niemanden ein Nachweis. Endet der Prozess **nach** der Synchronisation und **vor** dem Entfernen der
Begleitdatei, ist der Nachweis dauerhaft gespeichert und trotzdem keiner: Der Befehl hatte seinen Erfolg noch
nicht gemeldet, der Lauf gilt als ohne Nachweis beendet. »Prozessabbruch« ist hier durch eine Unterbrechung im
selben Prozess nachgestellt, nach der nachweislich nichts aufgeräumt wird; ein eigener getöteter Prozess wurde an
dieser Stelle nicht gestartet.

*2. macOS-Workflow.* Der Checkout ist an `github.event.pull_request.head.sha` gebunden statt an den Namen des
Zweigs; die Zusammenfassung nennt den tatsächlich ausgecheckten Commit (`git rev-parse HEAD`) neben dem des Pull
Requests beim Setzen des Etiketts. Der Docling-Workflow checkt weiter über den Zweignamen aus; das war nicht
beauftragt und ist unverändert.

*3. Sporadischer Git-Test.* Als eigener Punkt außerhalb von K1 angelegt, Priorität P2:
[Issue 191](https://github.com/many4one/open-intelligence/issues/191), mit beiden bekannten Fällen, den Läufen und
den Reproduktionsversuchen. Am eingefrorenen Modul und am Test ist nichts geändert, es gibt keine Wiederholung.

*4. Offene Sicherheitsgrenzen, verbindlich dokumentiert:*

- **Keine erzwungene Netzisolation.** Weder für als lokal eingetragene Modelllaufzeiten noch für Chrome beim
  PDF-Druck noch für Dokumentbibliotheken. **Sie muss vor dem produktiven Einsatz mit vertraulichen Dokumenten
  verbindlich umgesetzt und abgenommen werden** (ADR-079, Nicht-Entscheidungen; `docs/plan.md`; README).
- **Chrome bei `SIGKILL` des übergeordneten Prozesses:** Chrome läuft weiter, der Verweis unter `/tmp` bleibt
  stehen, und der Port, an den die Seitenanfragen gerichtet sind, wird nicht mehr gehalten. Nicht behoben.

**Nachtrag K1, persönliche Abnahme auf dem MacBook: bestanden (30.11.2026).** Durchgeführt vom Eigentümer; hier
nach seinen Angaben festgehalten, nicht von mir nachgeprüft.

| | |
|---|---|
| Datum | 30.11.2026 |
| Gerät | MacBook Pro M6, Apple Silicon, 32 GB Unified Memory |
| Geprüfter Commit | `96fcbc58ada7d15d420f26910f6e0de1ab952e1d` (PR 190) |
| Ganze Suite | 2535 bestanden, 28 erwartet übersprungen, 1 Deprecation-Warnung, kein Fehlschlag, 287,48 s |
| Zweites Dateisystem | keine Überspringung deswegen |
| Schreiber (`tests/test_output_writer.py`) | 127 bestanden, 2,69 s |
| Chrome (`tests/test_case_package.py -k chrome`) | 7 bestanden, 34 abgewählt, 10,37 s |
| Modellwege (echte Schleifenadresse, Weiterleitung, Prozessabbruch) | 3 bestanden, 101 abgewählt, 2,16 s |
| Lokale Laufzeit | Ollama, Prozessname `ollama`, lauscht an `127.0.0.1:11434`, OpenAI-kompatible Schnittstelle erreichbar |
| Echte lokale Verarbeitung | Modell `qwen3:8b`, Arbeitsbereich `abnahme`, Stufe `keine_externe_ki`: erfolgreich |
| Gegenprobe | nicht eingetragener Endpunkt `http://127.0.0.1:11435/v1`: als externer Dienst erkannt, »Not sent« |

Laufnachweis der echten lokalen Verarbeitung:

| | |
|---|---|
| Lauf | `45d784ad04e748468946fc95737e90d1` |
| SHA-256 des Nachweises | `d2f68d452032fa77ddff17219734b51df235d12a002123887c45b7c91f001e51` |
| Zustand / Abschluss | `proven` / `completed` |
| Anfragen | 1 |
| Endpunktklasse | `local`; `external`: false |
| Übertragungen unbekannten Verbleibs | 0 |
| Synthetisch | false |
| Lokale Prüfung | `not verified: model identity` |

Die Modellidentität ist nicht bestätigt: Die Laufzeit nennt über die OpenAI-kompatible Schnittstelle keine
Prüfsumme des Modells. Das entspricht der dokumentierten Einschränkung (ADR-079, Abschnitt 10); bei
`keine_externe_ki` entscheidet die Prozessprüfung, und die war hier bestanden, sonst wäre nicht gesendet worden.

Die anfänglichen Bedienfehler (Platzhalter `MODELL`, `KENNUNG` und `"Name"` in den Befehlen dieses Anhangs nicht
ersetzt) hat der Eigentümer korrigiert; am Produktivcode war keine Änderung nötig. Die Befehle oben nennen die
Platzhalter jetzt ausdrücklich als zu ersetzen.

Damit ist auf dem eigenen Gerät geprüft, was im Runner nicht zu prüfen war: das Dateisystem des Geräts mit einem
zweiten Laufwerk, Chrome unter macOS im PDF-Druck und eine echte lokale Laufzeit mit der Prozessprüfung des
Geräts. **Nicht dadurch belegt:** dass Chrome unter macOS nichts außerhalb seines Arbeitsverzeichnisses schreibt
(der Test prüft das PDF und die Reste unter `/tmp`, kein `strace`); die Netzisolation.

**Die bekannten Sicherheitsgrenzen bleiben verbindlich:** keine erzwungene Netzisolation (sie muss vor dem
produktiven Einsatz mit vertraulichen Dokumenten verbindlich umgesetzt und abgenommen werden) und das Verhalten
von Chrome bei `SIGKILL` des übergeordneten Prozesses.

**Nachtrag K1, Restkorrektur nach der unabhängigen Codeprüfung (30.11.2026).** Geprüfter Produktivcode
`96fcbc5` (der Folgecommit `af610fb` enthält nur Dokumentation). Angenommen sind der macOS-Workflow, die
Auslagerung des sporadischen Git-Tests (Issue 191) und die Dokumentation der Sicherheitsgrenzen. Vier Befunde in
`data/protection.py`, jeder zuerst am unveränderten Code geprüft. Acht neue Testfunktionen; gegen `96fcbc5` waren
sechs am Verhalten rot, zwei grün. (Eine frühere Fassung dieses Nachtrags nannte neun Tests und drei grüne; das
war falsch gezählt.)

| Befund | Am unveränderten Code | Korrektur |
|---|---|---|
| R1 (P1) Lesen des Nachweisverzeichnisses | **Bestätigt** (zunächst mit einem **simulierten** Verzeichnislesefehler, dann mit echten Rechten, siehe unten)**.** `Path.glob` gibt für ein nicht auflistbares Verzeichnis nichts zurück, ohne Fehler. Ein nie bestätigter Nachweis (Begleitdatei daneben) wurde gelesen und als verwendet markiert, sobald das Verzeichnis nicht auflistbar war | Das Verzeichnis wird ausdrücklich gelesen (`os.listdir`); ein Fehler dabei heißt: kein Nachweis. Das gilt auch für einen bestätigten Nachweis, solange das Verzeichnis nicht auflistbar ist (geschlossen gescheitert) |
| R2 (P2) Bindung der Leseprüfung an den Nachweis | **Bestätigt, deterministisch nachgestellt.** Erster Schreibversuch verlinkt, Leser sieht die Datei; Versuch scheitert und wird zurückgenommen; Leser sucht die Begleitdatei und findet keine; zweiter Versuch derselben Laufkennung verlinkt seinen unbestätigten Nachweis; Leser liest ihn. Drei Blicke auf den Namen statt einer auf die Datei | Die Datei wird einmal geöffnet und alles an der geöffneten Datei geprüft. Die Begleitdatei ist ein zweiter Name derselben Datei: Ein bestätigter Nachweis hat genau einen Namen (`st_nlink == 1`), geprüft vor und nach dem Lesen an der geöffneten Datei. Ein unbestätigter zweiter Versuch ist eine andere Datei mit zwei Namen und wird abgelehnt, was immer mit den Namen inzwischen geschieht |
| R3 (P2) Dauerhaftigkeit der Rücknahme | **Bestätigt.** Nach gescheiterter Synchronisation wurde der Eintrag entfernt und die Bescheide sofort zurückgegeben; das Entfernen selbst war nicht gesichert. Nach einem Stromausfall konnte der Nachweis wieder stehen, während seine Anfragen anderswo erneut nachgewiesen waren | Die Rücknahme wird ebenfalls synchronisiert. Nur wenn Entfernen und Synchronisation gelingen, steht sicher kein Nachweis, und die Bescheide gehen zurück. Sonst bleibt die Begleitdatei stehen (was daneben steht oder wieder stehen könnte, ist kein Nachweis), und die Bescheide bleiben verbraucht |
| R4 (P2) Eigentümerschaft der unfertigen Datei | **Bestätigt.** War der gezogene Name vergeben, scheiterte das exklusive Anlegen, und die Aufräumlogik entfernte die dort stehende fremde Datei. Auch nach einem anderen Fehler beim Anlegen wurde ein Entfernen des Namens versucht | Entfernt wird nur eine Datei, die dieser Aufruf selbst erfolgreich angelegt hat |

*Was die acht Tests auf `96fcbc5` zeigen:* rot am Verhalten sind R1 (zwei Tests), R2, R3 (Rücknahme nicht
gesichert) und R4 (zwei Tests). Grün schon dort, als Gegenbelege: Gelingt die Synchronisation der Rücknahme,
gehen die Bescheide zurück und nichts bleibt stehen; und **ein echter zweiter Prozess, mit `SIGKILL` beendet,
nachdem der Nachweis verlinkt und bevor sein Verzeichnis synchronisiert ist**, hinterlässt die vollständige
Nachweisdatei mit ihrer Begleitdatei, und das ist für keinen Leser ein Nachweis
(`test_a_process_killed_while_it_records_the_proof_leaves_no_proof`). Damit ist der Prozessabbruch an dieser Stelle
nicht mehr nur im selben Prozess nachgestellt.

*R1: simuliert und mit echten Dateisystemrechten.* Die zwei Tests zu R1 aus der Korrektur **simulieren** den
Verzeichnislesefehler: Sie lassen `os.scandir` und `os.listdir` für das Nachweisverzeichnis einen
`PermissionError` auslösen, damit der Test auch als root wirkt. Nach der Codeprüfung von `5e0391e` ist eine
neunte Testfunktion mit **tatsächlichen** Rechten ergänzt
(`test_a_proof_in_a_directory_without_the_permission_to_list_it_is_not_taken`, zwei Fälle: unbestätigter und
bestätigter Nachweis): Das Verzeichnis hat den Modus 0300 (durchsuchbar, nicht lesbar), die Nachweisdatei lässt
sich über ihren Namen öffnen, das Verzeichnis nicht auflisten. Der Test wird als root übersprungen, weil
Verzeichnisrechte root nicht binden; er läuft im vollständigen Lauf ohne root, in der CI und im macOS-Workflow.
Als Benutzer ohne root gegen den Code von `96fcbc5` ausgeführt: beide Fälle rot (der Nachweis wurde gelesen);
gegen den korrigierten Code: beide grün.

*Geänderte Tests der vorigen Runde, mit Grund:*

| Test | Änderung | Grund |
|---|---|---|
| `test_the_directory_of_the_proof_is_synchronized_and_a_failure_there_leaves_no_proof` | nur die erste Synchronisation scheitert, die der Rücknahme gelingt | Scheitert auch die, ist der Ausgang nach R3 ungewiss und die Bescheide bleiben verbraucht; das prüft ein eigener neuer Test |
| `test_a_proof_is_no_proof_for_a_reader_before_its_directory_is_synchronized` | der Leser wird bei den ersten zwei Synchronisationen gefragt (vier Versuche, alle abgelehnt), nicht bei der dritten | Die dritte sichert das Entfernen der Begleitdatei; da ist der Nachweis bestätigt und darf gelesen werden |

Im Wegeinventar: `data/protection.py` mit acht Schreibstellen.

*Grenzen dieser Korrektur:*

- **Ein Nachweis mit einem zweiten Namen ist keiner.** Legt ein Werkzeug harte Verweise auf Dateien des Speichers
  an (manche Sicherungsprogramme tun das), liest das System den Nachweis nicht mehr, bis der zweite Name
  entfernt ist. Das ist geschlossen gescheitert, kann aber einen gültigen Lauf unbrauchbar machen.
- **Restrisiko, zur Entscheidung des Eigentümers: Das Entfernen der Begleitdatei ist nicht garantiert
  dauerhaft.** Der Nachweis selbst ist nach den zwei Synchronisationen gesichert; erst danach wird die
  Begleitdatei entfernt, und die Synchronisation dieses Entfernens ist ein Versuch, dessen Scheitern den Lauf
  nicht scheitern lässt. Geht das Entfernen bei einem Stromausfall verloren, steht die Begleitdatei danach
  wieder da, und der Nachweis gilt als unbestätigt, obwohl der Befehl Erfolg gemeldet hat. Folgen: Ein Ergebnis,
  das vor dem Ausfall auf diesem Nachweis gespeichert wurde, bleibt gespeichert; ein späteres Speichern auf
  diesem Nachweis scheitert; der Modelllauf müsste wiederholt werden. Die Richtung ist geschlossen gescheitert
  (nie ein unbestätigter Nachweis als gültig), der Preis ist ein möglicherweise verlorener gültiger Lauf.
  Zur Entscheidung stehen: (a) so belassen; (b) das Scheitern dieser letzten Synchronisation als Scheitern des
  Laufs behandeln (dann gibt es keinen gemeldeten Erfolg mit ungesicherter Bestätigung, aber mehr abgelehnte
  Läufe bei Dateisystemfehlern); (c) ein Verfahren, das unbestätigte Nachweise nach einem Ausfall prüft und
  bestätigt. Dasselbe gilt sinngemäß für **Sicherung und Wiederherstellung**: Ein Sicherungsprogramm, das harte
  Verweise anlegt oder Begleitdateien und Markierungen (`.unfertig`, `.verwendet`) nicht mit sichert oder alte
  wieder einspielt, ändert, welche Nachweise gelten und welche als verwendet gelten. Das ist im Sicherungs- und
  Wiederherstellungskonzept (Schritt D) zu berücksichtigen; in K1 ist es nicht gelöst.
- Ist das Nachweisverzeichnis nicht auflistbar, gilt kein Nachweis darin, auch kein bestätigter.
- Nach ungewissem Ausgang bleiben Dateien im Nachweisverzeichnis stehen, die niemand aufräumt.
- Trifft der gezogene Name der unfertigen Datei auf eine vorhandene (16 zufällige Hex-Zeichen), wird der Lauf
  abgelehnt und kann erneut nachgewiesen werden; es wird kein zweiter Name gezogen.

**Zur MacBook-Abnahme:** Sie ist auf `96fcbc5` bestanden und bleibt so dokumentiert. Diese Korrektur ändert
Produktivcode (`data/protection.py`: Schreiben und Lesen des Laufnachweises). Auf dem endgültigen Commit sind
deshalb die betroffenen Prüfungen erneut lokal durchzuführen: Schritt 4 »Modellwege« und Schritt 5 (echte lokale
Verarbeitung mit Laufnachweis und Gegenprobe) der Befehle oben, dazu die ganze Suite. Die Wiederholung führt der
Eigentümer durch; sie ist hier erst als bestanden vermerkt, wenn er sie gemeldet hat. Der endgültige Commit steht
in der PR-Beschreibung. Betroffen sind:

```bash
git fetch origin claude/awesome-heisenberg-r3kgb3 && git checkout FETCH_HEAD && git rev-parse HEAD
uv sync --locked
uv run --locked pytest -q -rs
uv run --locked pytest -q -rs tests/test_k1_model_ways.py -k "real_local_runtime or redirect or killed or without_the_permission"
OI_MODEL_BASE_URL=http://127.0.0.1:11434/v1 OI_MODEL=qwen3:8b uv run open-intelligence analyze-original KENNUNG \
  --max-chunks 1 --workspace abnahme --actor "Name" --json
OI_MODEL_BASE_URL=http://127.0.0.1:11435/v1 OI_MODEL=qwen3:8b uv run open-intelligence analyze-original KENNUNG \
  --max-chunks 1 --workspace abnahme --actor "Name" --json
```

Erwartet: kein Fehlschlag in der Suite; die gezielten Tests bestanden, darunter die zwei Fälle mit echten
Verzeichnisrechten **nicht** übersprungen; die Analyse mit `runs[-1].state` = `proven` und einem neuen
Laufnachweis (Klasse `local`, `external` false); die Gegenprobe »Not sent«. `KENNUNG` und `"Name"` wie bei der
ersten Abnahme ersetzen. Schreiber und Chrome sind von dieser Korrektur nicht berührt.

**Nachtrag K1, letzte Auflage vor dem Merge (30.11.2026).** Ausgangscommit `125160c`. Entscheidung des
Eigentümers zum Restrisiko des vorigen Nachtrags: Ein Fehler der letzten Synchronisation, nach dem Entfernen der
Begleitdatei, darf nicht als erfolgreicher Lauf gemeldet werden. Geändert ist ausschließlich die Fehlerbehandlung
an dieser Stelle in `record_run`.

| | Auf `125160c` | Jetzt |
|---|---|---|
| Letzte Synchronisation scheitert | Der Fehler wurde übergangen und der Lauf als nachgewiesen gemeldet | Der Lauf ist **nicht** nachgewiesen: Der Eintrag des Nachweises wird zurückgenommen (und das Zurücknehmen nach Möglichkeit synchronisiert), `record_run` lehnt ab, die Bescheide bleiben verbraucht. Lässt sich der Eintrag nicht entfernen, bekommt die Datei wieder einen zweiten Namen und gilt damit für jeden Leser als unbestätigt |
| Erfolg der Synchronisation | ohne Nachprüfung als Erfolg gemeldet | Vor der Erfolgsmeldung wird der Nachweis so gelesen, wie jeder Leser ihn liest (`read_run`: ein Name, keine Begleitdatei, gültiger Inhalt), und seine Prüfsumme mit den geschriebenen Bytes verglichen. Stimmt das nicht, gilt dasselbe wie beim Fehler |

Sechs neue Testfälle (vier Testfunktionen), vor der Änderung gegen `125160c` ausgeführt: drei rot am Verhalten
(letzte Synchronisation scheitert, zweimal; Nachweis liest sich danach nicht als bestätigt), drei grün (ein Fehler
der ersten oder zweiten Synchronisation hinterließ schon dort nichts Lesbares; ein erfolgreicher Lauf hinterließ
schon dort eine Datei mit einem Namen, ohne Begleitdatei, mit der gemeldeten Prüfsumme).

*Was geprüft ist (Punkt 2 der Auflage):*

- **Erfolg hinterlässt einen bestätigten Nachweis:** Nach der Rückkehr von `record_run` steht genau eine Datei
  im Nachweisverzeichnis, mit einem Namen, deren Bytes die gemeldete Prüfsumme haben, und `read_run` liest sie
  (Test). `record_run` prüft das selbst, bevor es Erfolg meldet.
- **Ein Fehler gibt nie einen unbestätigten Nachweis frei:** Für jede der drei Synchronisationen einzeln zum
  Scheitern gebracht: Ablehnung, und danach liest sich nichts als Nachweis (Test mit drei Fällen). Die Bescheide
  gehen nur im ersten Fall zurück, wenn die Rücknahme gesichert ist; sonst bleiben sie verbraucht.

*Verbleibende Grenzen bei Stromausfällen und Wiederherstellungen.* Die Zusicherungen von K1 gelten für den
laufenden Betrieb und für Fehler, die das Programm sieht. Für einen Stromausfall oder eine Wiederherstellung
gilt Folgendes, und es ist nicht behoben:

| Lage | Was danach gelten kann | Einordnung |
|---|---|---|
| Stromausfall, nachdem `record_run` Erfolg gemeldet hat | Der Nachweis steht, bestätigt. Alle Schritte bis dahin sind synchronisiert | zugesichert, soweit das Dateisystem und das Laufwerk `fsync` ehrlich ausführen (ein Laufwerk, das Schreibpuffer trotz `fsync` hält, kann sie verlieren; unter macOS erzwingt erst `F_FULLFSYNC` das Schreiben auf das Medium, das K1 nicht verwendet) |
| Stromausfall zwischen Verlinken und Bestätigung | Nachweis mit Begleitdatei oder gar nichts: kein Nachweis | geschlossen gescheitert |
| Letzte Synchronisation gescheitert, Lauf abgelehnt, danach Stromausfall | Das Zurücknehmen des Eintrags ist dann selbst nicht gesichert. Nach dem Ausfall kann die Nachweisdatei wieder dastehen, mit oder ohne Begleitdatei; ohne sie liest sie sich als bestätigter Nachweis, obwohl der Befehl den Lauf abgelehnt und kein Ergebnis gespeichert hat. Ihr Inhalt ist wahr (die Anfragen wurden so entschieden und gesendet); wer ihre Kennung kennt, könnte ein Ergebnis darauf speichern | **Grenze.** Nach einem gescheiterten `fsync` ist kein weiterer Schritt verlässlich dauerhaft |
| Das Register eingelöster Bescheide | lebt nur im Prozess. Nach Prozessende oder Stromausfall gibt es es nicht mehr; »verbraucht« heißt dann nur noch: kein Prozess kann diese Anfragen erneut nachweisen | so gewollt (keine dauerhaften Berechtigungscaches) |
| Die Markierung »verwendet« | wird vor dem Datenbank-Commit mit ihrem Verzeichnis synchronisiert. Ein Ausfall zwischen Markierung und Commit hinterlässt einen verbrauchten Nachweis ohne gespeicherten Lauf | geschlossen gescheitert |
| Wiederherstellung aus einer Sicherung | Stellt eine Sicherung einen älteren Stand her, in dem ein Nachweis noch nicht als verwendet markiert war, die Datenbank aber den gespeicherten Lauf schon enthält (oder umgekehrt), stimmen Markierung und Datenbank nicht überein: Ein Nachweis kann ein zweites Mal verwendbar oder grundlos verbraucht sein. Fehlen Begleitdateien in der Sicherung, liest sich ein unbestätigter Nachweis als bestätigt; legt die Sicherung harte Verweise an, liest sich ein bestätigter als unbestätigt | **Grenze.** K1 kennt keine Sicherung und keine Prüfung nach einer Wiederherstellung; Sicherungs- und Wiederherstellungskonzept, Schritt D (`docs/plan.md`) |
| Kopie oder Umzug des Speichers auf ein anderes Dateisystem | Eine Kopie, die harte Verweise auflöst, macht aus Nachweis und Begleitdatei zwei Dateien mit je einem Namen; die Begleitdatei steht dann weiter daneben, und das ausdrückliche Lesen des Verzeichnisses hält den Nachweis für unbestätigt | geschlossen gescheitert, solange die Begleitdatei mitkopiert wird |

Damit ist das im vorigen Nachtrag zur Entscheidung gestellte Restrisiko in der Richtung entschieden, die keinen
Erfolg mit ungesicherter Bestätigung meldet. Die dort beschriebene Folge (ein gemeldeter Erfolg, dessen
Bestätigung nach einem Ausfall fehlt) besteht nur noch, soweit ein erfolgreich gemeldetes `fsync` nicht hält.

Im Wegeinventar: `data/protection.py` mit neun Schreibstellen.

**Zur MacBook-Abnahme:** Auch diese Änderung betrifft das Schreiben des Laufnachweises. Die Wiederholung der
betroffenen Prüfungen (Befehle im vorigen Nachtrag) gilt für den endgültigen Commit dieser Auflage.

**Nachtrag K1, wiederholte persönliche Abnahme auf dem MacBook: bestanden (30.11.2026).** Durchgeführt vom
Eigentümer auf dem endgültigen Produktivcode; nach seinen Angaben festgehalten, nicht von mir nachgeprüft.

| | |
|---|---|
| Geprüfter Commit | `03957db` |
| Ganze Suite | 2507 bestanden, 72 übersprungen, kein Fehler |
| Schreiber mit `OI_TEST_OTHER_FS=/Volumes/oi-ram` | 127 bestanden, keiner übersprungen |
| Zusammengeführt | 2551 bestanden, 28 erwartet übersprungen, kein Fehler |
| Gezielte Modellwege | 6 bestanden, 114 abgewählt |
| Echte lokale Verarbeitung | Ollama, `qwen3:8b`: erfolgreich; Laufstatus `proven` |
| Laufnachweis | Lauf `6a7aafca5a344d3eba7eaa57d7fe0589`, SHA-256 `30c1934009e65413caf0353eff01836a6f41dfaec62a1edd8bd6307efa5fe903`; eine Anfrage, Klasse `local`, `external` false, keine unbekannten Übertragungen, nicht synthetisch |
| Gegenprobe | Port 11435: mit »Not sent« verweigert |

Die ganze Suite lief dabei ohne das zweite Dateisystem (daher 72 Übersprungene); die Schreiberprüfungen über
Dateisystemgrenzen liefen getrennt mit dem RAM-Laufwerk. Zusammen ergibt das dieselben Zahlen wie der Lauf ohne
root auf `03957db` (2551 bestanden, 28 übersprungen). Die Abnahme vom selben Tag auf `96fcbc5` bleibt oben
dokumentiert; maßgeblich für den endgültigen Produktivcode ist diese.

**Nachtrag K1, Mehrfachfehler beim Bestätigen des Laufnachweises (30.11.2026).** Offener Punkt der unabhängigen
Codeprüfung von `03957db`: Die letzte Synchronisation scheitert, das Entfernen der Nachweisdatei scheitert, und
das Wiederherstellen der Begleitdatei scheitert auch. Geprüft am Code und mit einem Test; **am Produktivcode ist
nichts geändert.**

*Was dann geschieht* (`record_run`, Fehlerzweig nach der letzten Synchronisation): Die Nachweisdatei ist zu
diesem Zeitpunkt verlinkt, ihr Eintrag und das Verzeichnis darüber sind synchronisiert, die Begleitdatei ist
entfernt. Scheitern nun alle drei Schritte, kann das Programm an der Datei nichts mehr ändern.

| | Ergebnis | Belegt durch |
|---|---|---|
| `record_run` | lehnt ab; der Befehl speichert kein Ergebnis dieses Laufs (Analyse: »no proof«, Bericht: nichts geschrieben) | Test |
| Bescheide | bleiben verbraucht: Die Anfragen lassen sich weder für einen anderen Lauf noch erneut für diesen nachweisen | Test |
| Die Datei | bleibt am Namen des Nachweises stehen, mit einem Namen, ohne Begleitdatei | Test |
| Leser | **`read_run` liest sie als Nachweis**, obwohl der Lauf abgelehnt wurde | Test (so festgehalten, nicht verhindert) |
| Inhalt | die Bytes, die dieser Aufruf geschrieben hat: wahre Angaben über entschiedene und gesendete Anfragen | Test (Prüfsumme, Anfrage) |
| Einmaligkeit | die Datei kann weiter nur für einen gespeicherten Lauf verwendet werden | Test |

`test_when_the_last_synchronization_the_withdrawal_and_the_new_companion_all_fail` hält genau das fest. Er ist
auf `03957db` grün: Er belegt keinen behobenen Fehler, sondern den Stand, einschließlich der Lücke.

*Einordnung des verbleibenden Risikos.*

- **Was nicht eintritt:** Es verlässt kein Inhalt den Arbeitsbereich; es entsteht kein Nachweis für Anfragen,
  die nicht entschieden und gesendet wurden; kein Nachweis wird zweimal verwendet; dieselben Anfragen stehen
  nicht in zwei Nachweisen.
- **Was eintritt:** Ein Lauf, den der Befehl als gescheitert gemeldet hat, hinterlässt eine Datei, die als
  bestätigter Nachweis gelesen wird. Wer ihre Kennung und die Antwort des Modells hat, kann darauf Vorschläge in
  der Wissensschicht speichern (`propose`), die dann als mit Nachweis gespeichert gelten. Die Kennung steht im
  Analysevermerk des abgelehnten Laufs nicht (dort steht `proof: null`); bekannt ist sie dem Prozess, der sie
  gezogen hat. Die Aussage »kein Ergebnis ohne vollständigen Laufnachweis« ist dadurch nicht verletzt: Der
  Nachweis ist vollständig und wahr. Verletzt ist »was `record_run` ablehnt, ist kein Nachweis«.
- **Dauerhaftigkeit:** Der Eintrag der Datei war vor dem Fehler synchronisiert, sie übersteht also einen
  Stromausfall. Ob die Begleitdatei danach wieder dasteht (dann wäre sie unbestätigt), ist offen, weil gerade
  die Synchronisation ihres Entfernens gescheitert ist.
- **Voraussetzung:** drei Dateisystemfehler hintereinander im selben Verzeichnis (Synchronisieren, Entfernen,
  Verlinken), während Lesen weiter gelingt. Das ist kein gewöhnlicher Betriebszustand, sondern ein defektes oder
  nur noch lesbares Dateisystem. In diesem Zustand scheitert in der Regel auch das Speichern selbst (die
  Datenbank liegt im selben Bereich, die Markierung »verwendet« im selben Verzeichnis).
- **Schwere:** niedrig. Keine Vertraulichkeit, keine Einmaligkeit und keine Herkunft ist betroffen; betroffen ist
  die Übereinstimmung zwischen gemeldetem Ergebnis und dem, was im Speicher steht.

*Entscheidung des Eigentümers nach der Nachprüfung von `98c7164` (30.11.2026):*

1. **Die Fehlermeldung ist berichtigt.** Im Mehrfachfehler sagte die Ablehnung »what was written is no proof«,
   und das stimmte nicht. Jetzt sagt sie für genau diesen Fall, dass der Lauf abgelehnt ist, dass die Datei weder
   entfernt noch als unbestätigt markiert werden konnte, dass sie am Ort des Nachweises stehen geblieben ist und
   sich weiter als Nachweis lesen kann, obwohl der Lauf abgelehnt wurde, und dass die Anfragen des Laufs nicht
   erneut nachgewiesen werden. In den anderen Fällen (Nachweis zurückgenommen oder wieder als unbestätigt
   markiert) bleibt die bisherige Meldung, und dort stimmt sie. Geändert ist nur der Wortlaut dieser einen
   Ablehnung; am Verhalten ist nichts geändert.
2. **Die Lücke ist nicht behoben.** Der Test prüft jetzt zusätzlich den Wortlaut der Meldung (gegen den vorigen
   Code rot: dort stand die falsche Aussage) und hält weiter fest, dass die Datei als Nachweis gelesen wird.
3. **Das Restrisiko ist für den gegenwärtigen Entwicklungsbetrieb akzeptiert.** Seine Behandlung ist verbindlich
   in Schritt D aufzunehmen (Sicherungs-, Wiederherstellungs- und Konsistenzkonzept, `docs/plan.md`), zusammen mit
   den Grenzen bei Stromausfällen und Wiederherstellungen aus dem Nachtrag »letzte Auflage vor dem Merge«.
4. **Die persönliche MacBook-Abnahme auf `03957db` bleibt gültig:** Es ist keine funktionale Änderung erfolgt.
5. **Unverändert Voraussetzung:** die verbindliche Netzisolation vor dem produktiven Einsatz mit vertraulichen
   Dokumenten.

*Vor dem Merge von K1 offen:* die kurze unabhängige Prüfung des Diffs dieses letzten Commits und die Freigabe des
Eigentümers. Bis dahin kein Merge und kein Beginn von
K2, K3 oder C2.4.

## Anhang E: Bekannte Schwachstellen der Abhängigkeiten (Abfrage vom 28.11.2026)

**Prüfdatum:** 28.11.2026. **Quelle der Einträge:** die JSON-Schnittstelle von PyPI je Paket und Version
(`https://pypi.org/pypi/<name>/<version>/json`, Feld `vulnerabilities`, gespeist aus der OSV-Datenbank).
Abgefragt wurden alle 116 Pakete aus
`uv export --locked --all-groups --all-extras --no-emit-project`; alle Abfragen waren erfolgreich.
Zurückgezogene Einträge sind nicht gezählt. **Quelle der Schwere:** die Advisory-Seiten auf GitHub (Einzelseiten
der benannten Kennungen mit CVSS-Wert, sonst die erste Seite der Advisory-Liste des Projekts ohne CVSS-Wert).
„nicht abgefragt“ heißt: Die Schwere wurde nicht nachgeschlagen.

**Erreichbarkeit** ist am Code und an der Konfiguration beurteilt, nicht ausgeführt (Docling ist in dieser
Umgebung nicht installiert). Grundlagen dieser Beurteilung:
- Die Redaktion nimmt nur PDF, HTML und Text an (`QUOTABLE`). `originals import` nimmt auch DOCX, PPTX und XLSX
  an, und `documents process` gibt PDF, DOCX, PPTX und XLSX an Docling, wenn es installiert ist.
- Docling läuft mit abgeschalteten Fernzugriffen. HTML verarbeitet das Projekt mit einem eigenen Tokenizer, nicht
  mit Docling.
- Die Einbettungen laden nur lokal.

Die Laufzeit- und Redaktionspakete (jinja2, lxml, truststore, starlette, uvicorn, python-multipart) haben keine
Einträge.

| Paket | Version | Kennungen | CVE | behoben in | Schwere (GitHub) | erreichbar hier |
|---|---|---|---|---|---|---|
| docling | 2.95.0 | GHSA-p3fw-7699-7926, PYSEC-2026-4189 | CVE-2026-105742 | 2.132.0 | Low 3.7 | nein: braucht Nachladen aus dem Netz, abgeschaltet |
| docling | 2.95.0 | GHSA-pc36-qwjq-x68c, PYSEC-2026-4190 | CVE-2026-105743 | 2.132.0 | Moderate 4.0 | nein: braucht Nachladen aus dem Netz, abgeschaltet |
| docling | 2.95.0 | GHSA-x3q2-h9hx-4r4j, PYSEC-2026-4191 | CVE-2026-105744 | 2.132.0 | High 7.5 | nein: braucht LaTeX mit Tectonic, nicht benutzt |
| docling | 2.95.0 | GHSA-9jxx-vjrv-h2rq, PYSEC-2026-4192 | CVE-2026-105745 | 2.131.0 | Moderate 6.7 | nein: braucht ein installiertes fremdes Docling-Plugin |
| docling | 2.95.0 | PYSEC-2026-4193 | CVE-2026-105746 | 2.131.0 | nicht abgefragt | wie die gleichnamige Kennung von docling |
| docling | 2.95.0 | GHSA-3cr3-8m4c-fpxw, PYSEC-2026-4194 | CVE-2026-105747 | 2.131.0 | Moderate 4.3 | nein: braucht ein gzip-tar; `detect_format` gibt es nicht an Docling |
| docling | 2.95.0 | GHSA-p944-4xh2-x776, PYSEC-2026-4208 | CVE-2026-105748 | 2.131.0 | Moderate 4.3 | nein: braucht DoclingDocument-JSON; JSON geht nicht an Docling |
| docling | 2.95.0 | GHSA-cgc7-9qp3-86m3, PYSEC-2026-4195 | CVE-2026-105749 | 2.131.0 | Moderate 6.5 | nein: betrifft HTML, JATS, ODS, BoxNote; Docling erhält nur PDF, DOCX, PPTX, XLSX |
| docling | 2.95.0 | GHSA-q43m-vhcp-mhvm, PYSEC-2026-4196 | CVE-2026-105750 | 2.118.1 | Moderate 5.9 | nein: braucht gerendertes HTML (`render_page`), Docling verarbeitet hier kein HTML |
| docling-slim | 2.95.0 | PYSEC-2026-4212 | CVE-2026-105742 | 2.132.0 | Low 3.7 | nein: braucht Nachladen aus dem Netz, abgeschaltet |
| docling-slim | 2.95.0 | PYSEC-2026-4214 | CVE-2026-105743 | 2.132.0 | Moderate 4.0 | nein: braucht Nachladen aus dem Netz, abgeschaltet |
| docling-slim | 2.95.0 | PYSEC-2026-4216 | CVE-2026-105744 | 2.132.0 | High 7.5 | nein: braucht LaTeX mit Tectonic, nicht benutzt |
| docling-slim | 2.95.0 | PYSEC-2026-4210 | CVE-2026-105745 | 2.131.0 | Moderate 6.7 | nein: braucht ein installiertes fremdes Docling-Plugin |
| docling-slim | 2.95.0 | PYSEC-2026-4209 | CVE-2026-105747 | 2.131.0 | Moderate 4.3 | nein: braucht ein gzip-tar; `detect_format` gibt es nicht an Docling |
| docling-slim | 2.95.0 | PYSEC-2026-4213 | CVE-2026-105748 | 2.131.0 | Moderate 4.3 | nein: braucht DoclingDocument-JSON; JSON geht nicht an Docling |
| docling-slim | 2.95.0 | PYSEC-2026-4211 | CVE-2026-105749 | 2.131.0 | Moderate 6.5 | nein: betrifft HTML, JATS, ODS, BoxNote; Docling erhält nur PDF, DOCX, PPTX, XLSX |
| docling-slim | 2.95.0 | PYSEC-2026-4215 | CVE-2026-105750 | 2.118.1 | Moderate 5.9 | nein: braucht gerendertes HTML (`render_page`), Docling verarbeitet hier kein HTML |
| pillow | 12.3.0 | GHSA-78g4-xqwv-q3g8 | – | 13.0.0 | High | **wahrscheinlich ja**: JPEG-2000-Bild in DOCX, PPTX oder XLSX über `originals import` und `documents process` mit installiertem Docling (am Code, nicht ausgeführt) |
| pillow | 12.3.0 | GHSA-22hg-r758-rrw9 | CVE-2026-112390 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-254f-3936-288h | CVE-2026-112391 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-27h8-gf7j-v5hc, PYSEC-2026-4326 | CVE-2026-112392 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-332p-7hrc-92wf | CVE-2026-112393 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | PYSEC-2026-4327 | CVE-2026-112394 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-462x-pgg6-55fp | CVE-2026-112395 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-4rr5-89j8-mwwm, PYSEC-2026-4328 | CVE-2026-112396 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-58r4-6rv3-gfh8, PYSEC-2026-4329 | CVE-2026-112397 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-5x8w-8jj5-q52h, PYSEC-2026-4330 | CVE-2026-112398 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-5xm2-6676-qcp9 | CVE-2026-112399 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-65qm-jvmh-6pqg | CVE-2026-112400 | 13.0.0 | Low | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-74r2-7ff9-mjj2 | CVE-2026-112401 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-7mwm-ghpf-9vrm, PYSEC-2026-4331 | CVE-2026-112402 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | PYSEC-2026-4332 | CVE-2026-112403 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-c6hw-5grf-ff96 | CVE-2026-112404 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-cp9v-662q-vvx9, PYSEC-2026-4333 | CVE-2026-112405 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-f2g6-542v-9j58 | CVE-2026-112406 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-fc9g-5qg7-mf45 | CVE-2026-112891 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-gg2r-wvfm-q9rx | CVE-2026-112892 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-j4m9-6w36-pw47 | CVE-2026-112893 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-jg86-v3jv-hrpm | CVE-2026-112894 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-p4wg-p73j-c528 | CVE-2026-112895 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-pchr-8j38-3x4p, PYSEC-2026-4334 | CVE-2026-112896 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-q45j-58j2-45rg | CVE-2026-112897 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-vx6w-vv9f-6gvg | CVE-2026-112899 | 13.0.0 | Low | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-w889-685w-c8fh | CVE-2026-112900 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-xgh8-jp6q-p5x8, PYSEC-2026-4335 | CVE-2026-112901 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | PYSEC-2026-4363 | CVE-2026-112902 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-654x-cwwv-5j9c, PYSEC-2026-4336 | CVE-2026-114501 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-wqgw-9xfh-qf2g | CVE-2026-128066 | 13.0.0 | Moderate | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-xcvg-w56q-r89m | CVE-2026-128067 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-p8hx-v2p6-rp84, PYSEC-2026-4337 | CVE-2026-96636 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-g842-9rc4-69pw, PYSEC-2026-4338 | CVE-2026-96637 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-24rc-8hj2-v98c | CVE-2026-96638 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-v9pv-5gc8-w2m6, PYSEC-2026-4339 | CVE-2026-96639 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-mrfp-p49p-3hf2 | CVE-2026-96640 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-4rm8-3hmm-39fg, PYSEC-2026-4340 | CVE-2026-96641 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-3j72-p6qg-6xp7, PYSEC-2026-4341 | CVE-2026-96642 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-g4qv-2jxx-769h, PYSEC-2026-4342 | CVE-2026-96643 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-9v9v-9qvf-h2hj, PYSEC-2026-4343 | CVE-2026-96644 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pillow | 12.3.0 | GHSA-g7cr-3p24-7wf7 | CVE-2026-96778 | 13.0.0 | nicht abgefragt | nicht einzeln geprüft; Bildformate von Pillow sind über DOCX, PPTX, XLSX erreichbar (wie oben) |
| pytest | 8.3.5 | GHSA-6w46-j5rx-g56g, PYSEC-2026-1845 | CVE-2025-71176 | 9.0.3 | Moderate 6.8 | nur Entwicklung und CI, Mehrbenutzersysteme |
| soupsieve | 3.0.4 | GHSA-mmhr-3c5m-f64f | CVE-2026-126190 | 4.0.0 | High 7.5 | nicht festgestellt: kein CSS-Selektor im Projekt; ob Docling für DOCX, PPTX oder XLSX Selektoren benutzt, ist nicht geprüft |
| transformers | 5.8.1 | GHSA-x9r9-c232-4q39, PYSEC-2026-4174 | CVE-2026-80047 | keine | High 7.8 | nein: braucht Laden entfernter Dateien; nur `local_files_only`, `trust_remote_code=False` |
| transformers | 5.8.1 | GHSA-xrqw-3rrv-vx5w, PYSEC-2026-3929 | CVE-2026-9856 | 5.10.0 | High 7.1 | nein: `save_pretrained` wird nicht aufgerufen |

**Ergebnis.** Eine Schwachstelle ist wahrscheinlich erreichbar und von hoher Schwere: GHSA-78g4-xqwv-q3g8 in
Pillow 12.3.0, ein Heap-Überlauf in der mitgelieferten libopenjp2 beim Laden eines JPEG-2000-Bildes. Der Weg setzt
die optionale Gruppe `documents` voraus und führt über eine DOCX-, PPTX- oder XLSX-Datei. Sie wird im
Korrekturschritt K0 vor allen anderen behoben. Die weiteren Pillow-Einträge betreffen dieselben Bildformate und
werden mit derselben Anhebung erledigt. Die übrigen Einträge sind nach der Konfiguration nicht erreichbar oder
betreffen nur die Entwicklung; sie werden in K4 angehoben. Die Advisory-Liste von Docling enthält weitere
Einträge (unter anderem GHSA-73f3-fm24-hwwp, High), die PyPI für Version 2.95.0 nicht meldet; sie sind hier nicht
bewertet.

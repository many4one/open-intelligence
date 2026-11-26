# Rechercheplaner: Konzept zur Prüfung

Stand: 26.11.2026. **Vorschlag, nicht angenommen.** Dieses Dokument beschreibt einen dialogorientierten
KI-Rechercheplaner für Open Intelligence und Denkgut. Es implementiert nichts. Verbindlich wird es erst,
wenn die Eignerin die Entscheidungen [ADR-073](architecture/decisions/0073-research-projects-and-approval-gates.md),
[ADR-074](architecture/decisions/0074-bounded-adaptive-research-execution.md) und
[ADR-075](architecture/decisions/0075-connector-catalogue-and-outbound-search-queries.md) annimmt und den
Strang R in [plan.md](plan.md#strang-rechercheplaner-vorschlag) freigibt.

**Grundsatz:** Die Forschungsfrage steuert die Recherche. Das Publikationsziel begrenzt den Umfang. Nicht
die Menge der verfügbaren Quellen.

Begriffe aus [CONTEXT.md](../CONTEXT.md) gelten unverändert (Aussage, Beleg, Belegstand, Prüfvermerk, Fall,
Fundweg, Arbeitsbereich, Freigabe, Export, Veröffentlichung). Neue Begriffe stehen in Abschnitt 13; sie
kommen erst mit der Annahme in `CONTEXT.md`.

Inhalt:

1. [Analyse der bestehenden Architektur](#1-analyse-der-bestehenden-architektur)
2. [Vorhandene und wiederverwendbare Funktionen](#2-vorhandene-und-wiederverwendbare-funktionen)
3. [Fehlende Bausteine](#3-fehlende-bausteine)
4. [Daten- und Zustandsmodell](#4-daten--und-zustandsmodell)
5. [Menschliche Freigabepunkte](#5-menschliche-freigabepunkte)
6. [Begrenzte, adaptive automatisierte Recherche](#6-begrenzte-adaptive-automatisierte-recherche)
7. [Budgets und Abschlusskriterien](#7-budgets-und-abschlusskriterien)
8. [Integration weiterer Datenkonnektoren](#8-integration-weiterer-datenkonnektoren)
9. [Dialogorientierte Oberfläche in der Redaktion](#9-dialogorientierte-oberfläche-in-der-redaktion)
10. [Wissensbasis und Publikation, Denkgut-Formate](#10-wissensbasis-und-publikation-denkgut-formate)
11. [Sicherheit, Prompt Injection, Mandantenfähigkeit](#11-sicherheit-prompt-injection-mandantenfähigkeit)
12. [Implementierungsplanung](#12-implementierungsplanung)
13. [Neue Begriffe (Vorschlag)](#13-neue-begriffe-vorschlag)
14. [Offene Architekturfragen](#14-offene-architekturfragen)

---

## 1. Analyse der bestehenden Architektur

Geprüft wurde `main` nach C1.1 (#167): `docs/plan.md`, `docs/c1-plan.md`, `docs/wissensplattform.md`,
`CONTEXT.md`, die ADRs mit der Tabelle „Geltungsstatus heute“ und der Code unter `src/open_intelligence/`.

### 1.1 Was zum Rechercheplaner passt

- **Arbeitsbereich als Rahmen einer Recherche.** ADR-062 beschreibt den Arbeitsbereich bereits als
  „eine konkrete Untersuchung“ mit Forschungsfrage, Zweck, Quellen, Hypothesen und Ergebnissen. Ein
  Rechercheprojekt gehört deshalb in einen Arbeitsbereich und erbt dessen Schutzstufe, Speicher und
  Grenzen (ADR-060, ADR-071). Es braucht keine neue Isolationsschicht.
- **Eine Prüfstelle für jeden Weg nach außen.** `data/protection.py` `authorize` entscheidet Export,
  externe KI, Upload, Veröffentlichung und Netz. `GuardedModel` in `ai/model.py` prüft vor *jedem*
  Modellaufruf neu, so dass eine verschärfte Schutzstufe einen laufenden Auftrag sofort stoppt. Genau
  diese Eigenschaft braucht die automatisierte Recherche: Durchsetzung außerhalb des Modells, fail closed.
- **Vorschlag statt Urteil.** ADR-001, ADR-068 und Grundsatz 8 in `c1-plan.md` legen fest: Modell-
  ausgaben werden nie als bestätigt gespeichert; Wortlaut prüft die Maschine, Inhalt die Person; ein
  korrektes Zitat beweist keine Schlussfolgerung. Der Rechercheplaner übernimmt das unverändert.
- **Beleg- und Prüfmodell.** Aussagen mit Herkunft (Person oder Modelllauf), Belege mit Zitatprüfung,
  Belegstände, Prüfvermerke einschließlich „weitere Recherche verlangen“, Widersprüche (`contradicts`),
  „strittig“. Das ist das Ziel jeder Recherche; der Planer erzeugt dafür nur Vorschläge.
- **Sammeln mit Fundweg.** `cases/` hält Dokumente je Fragestellung mit Rolle, **Fundweg** und Status
  „Vorschlag“ bis zur Bestätigung. `acquisition/collect.py` lädt über Versionsmarken nur Neues, erkennt
  identische Bytes (`already_stored`) und speichert Änderungen als neues Original. Das deckt Import,
  Duplikaterkennung und Herkunft der Rechercheschritte 3 und 6 bereits ab.
- **Suche in der eigenen Wissensbasis.** `documents/` (Volltext, semantisch, hybrid, Prüfung bei jedem
  Treffer, ADR-037/038) und ab C1.4 der Aussagenindex über verwendbare Aussagen.
- **Kosten messbar.** `ModelConfig` kennt Preise je Million Token, `ModelReply` meldet Token; Modell-
  läufe (`model_runs`) halten Anbieter, Modell, Konfiguration, extern ja/nein, Eingaben und Prompt-
  Prüfsumme fest.

### 1.2 Wo die Anforderungen auf zurückgestellte Entscheidungen treffen

Die verlangten Fähigkeiten sind architektonisch nicht neu. Sie stehen in ADRs, die heute
**zurückgestellt** sind, weil sie für „Analysis Runs“ und „Intelligence Packs“ geschrieben wurden:

| Anforderung | Zurückgestellte Entscheidung |
| --- | --- |
| KI schlägt ein Konzept vor, Person gibt frei; Validierung deterministisch | ADR-011 (hybride Planungsautorität), ADR-018/026 (bearbeitbare KI-Pläne) |
| Budget vor Beginn, harte Grenzen, keine Selbsterhöhung | ADR-015, ADR-028 |
| Anpassung des Weges, nicht des Auftrags | ADR-025, ADR-017 |
| ein Auftrag je Ausführung, wesentliche Änderung braucht neue Freigabe | ADR-024 |
| anhalten, fortsetzen, abbrechen | ADR-019 |
| Grenze erreicht ≠ erfolgreich abgeschlossen | ADR-032 |
| Autonomie nach Richtlinie | ADR-020 |

**Empfehlung:** Diese ADRs nicht stillschweigend wieder aktivieren und auch nicht ganz. ADR-073 und
ADR-074 übernehmen ihre *Grundsätze* in einer engen Form für Rechercheprojekte, ohne Runs,
Abhängigkeitsgraphen, Packs oder Verträge. Die Tabelle „Geltungsstatus heute“ vermerkt das erst mit der
Annahme (siehe [README der ADRs](architecture/decisions/README.md#vorgeschlagen-noch-nicht-angenommen)).

### 1.3 Spannungen mit dem heutigen Plan

- **Modellaufrufe.** C1 macht keine Modellaufrufe; lokale KI-Vorschläge kommen in C2. Ein Planer ohne
  Modell ist trotzdem sinnvoll (Abschnitt 12, R1–R5): Projekt, Vereinbarung, Konzept, Freigabe,
  Ausführung von Hand formulierter Suchaufgaben, Budget und Fortschritt sind deterministisch.
- **Netzzugriff mit Inhalt.** `authorize` verweigert heute `Way.NETWORK` für jede Schutzstufe. Eine
  Suchanfrage an OpenAlex oder EUR-Lex trägt Begriffe aus der Recherche nach außen; ADR-063 sagt
  ausdrücklich, dass Anfragen vertrauliche Rechercheinteressen verraten können. Die bestehenden
  Connectoren rufen heute direkt über die Kommandozeile ab, ohne diese Prüfung. Für die automatisierte
  Recherche muss die Suchanfrage ein eigener, geprüfter Weg nach außen werden (ADR-075).
- **Hintergrundaufträge.** `redaktion/jobs.py` hält Aufträge nur im Prozess (Thread, eine Stunde). Eine
  Recherche über Stunden muss Neustarts überstehen, also ihren Zustand im Speicher des Bereichs halten.
- **Gemeinsames Connector-Interface.** Im Audit (K5) für Monitoring-Schritt 2 vorgesehen. Der Planer
  braucht dasselbe. Es soll **einmal** entstehen und von Monitoring und Planer genutzt werden.
- **Fälle sind gesetzgebungsgeprägt.** Rollen `target`/`source`/`hint` dienen dem Fassungsvergleich.
  Für allgemeine Recherche genügt `hint`, oder es kommt eine allgemeine Rolle hinzu (offene Frage F1).

---

## 2. Vorhandene und wiederverwendbare Funktionen

| Bedarf | Vorhanden | Verwendung im Planer |
| --- | --- | --- |
| Rahmen, Isolation | `data/scope.py` `ScopeContext`, Bereichsmanifest, Schutzstufen | Projekt liegt in einem Bereich; jede Anfrage baut ihren Kontext neu |
| Berechtigung | `core/foundation.py` `OperatorAuthority`, `Operation`; `data/protection.py` `authorize` | jede Suchanfrage, jeder externe Modellaufruf, jeder Export |
| Modellzugang | `ai/model.py` (`OpenAICompatibleModel`, `GuardedModel`, Preise, vertrauenswürdige Endpunkte); Ollama lokal | einziger Weg zum Modell; Prüfung vor jedem Aufruf |
| Modelllauf | `model_runs` im Wissensspeicher | jeder Modellaufruf des Planers wird ein Modelllauf |
| Dokumentanalyse | `ai/document.py`, `ai/evidence.py` (Bytebelege), `documents/source_text.py` (Textbelege) | gezielte Analyse ausgewählter Dokumente, Zitatprüfung |
| Originale | `data/original_store.py` (SHA-256, Quellbedingungen, Größengrenzen), `data/xml_safe.py` | jede gefundene und importierte Quelle |
| Abruf | `acquisition/http.py` (Grenzen, TLS), `collect.py` (`Discovered`, `Part`, Versionsmarken, Duplikate) | Import gefundener Quellen |
| Importkern | `acquisition/imports.py` (ADR-072) | Import von Dateien, die eine Person beisteuert |
| Quellregister | `acquisition/sources.py` (`TERMS`, Restriktionen, `NO_FULL_TEXT`, amtliche Werke) | Grundlage des Connector-Katalogs |
| Connectoren | DIP, Lobbyregister, NeuRIS/RII, GLEIF, Anhörungen, Verbändebeteiligung; SEC, LDA, FARA (ohne aktiven Nutzer) | erste Quellen des Katalogs |
| Sammlung je Frage | `cases/` (`CaseStore`, Fundweg, Vorschlag, Bestätigung) | Dokumentensammlung eines Projekts |
| eigene Wissensbasis | `documents/service.search`, Index je Bereich; C1.4 Aussagenindex | Phase 1 und Schritt 2 der Recherche |
| Wissen | `knowledge/store.py`: Einträge (`thema`), Aussagen mit Wiedergabe, Belege, Prüfvermerke, `links`, Sperrungen | Erkenntnisse, Widersprüche, Lücken |
| offene Prüfungen | Prüfentscheidung „weitere Recherche verlangen“ mit Notiz | wird Eingang für Rechercheaufgaben |
| Publikation | `knowledge/articles.py` (Versionen, Passagen, Freigabe), `knowledge/export.py` (Vorprüfung) | Gliederung wird später Artikelgerüst |
| Oberfläche | `redaktion/` (Starlette, Jinja2, KERN, HTMX nach ADR-069), Fortschrittsseite in `jobs.py` | Projektseiten, Gespräch, Fortschritt |
| Löschen | `acquisition/deletion.py` (Journal, alle abgeleiteten Speicher) | muss die neuen Tabellen mit bereinigen |

---

## 3. Fehlende Bausteine

**Fachlich**

1. Rechercheprojekt mit Zustand und Verlauf.
2. Planungsgespräch als gespeicherte, nachvollziehbare Folge von Beiträgen.
3. Inhaltliche Vereinbarung (Publikationsziel) als versioniertes, bestätigtes Objekt.
4. Recherchekonzept als versioniertes, validiertes und freigegebenes Objekt mit Forschungsfragen,
   Aufgaben, Quellenauswahl, Kriterien, Budgets und Gliederung.
5. Forschungsfrage mit Bearbeitungsstand nach nachvollziehbaren Kriterien.
6. Rechercheaufgabe mit Zuordnung zu einer Frage und zu erlaubten Connectoren.
7. Quellenkandidat: gefunden, aber noch nicht importiert, mit Relevanzvorschlag und Zugangsstatus.
8. Änderungsvorschlag (Erweiterung des Auftrags) und Vormerkung (Thema für später).
9. Abschlussentscheidung je Frage und je Projekt, getrennt vom technischen Ende eines Zyklus.
10. Publikationsrolle einer Aussage im Projekt (tragend, Hintergrund, Vertiefung, nicht relevant,
    eigene Publikation) und Wortbudget je Kapitel.

**Technisch**

1. Speicherklasse `Research` im Wissensspeicher des Bereichs (wie `Articles`), Schema-Migration.
2. Aktionsprotokoll (nur anhängend) und Verbrauchsbuch mit Reservierung vor jeder Aktion.
3. Dauerhafter, fortsetzbarer Ausführungsauftrag (Zustand im Speicher, nicht im Thread).
4. Ablaufsteuerung: deterministische Schleife mit festem Satz erlaubter Aktionen.
5. Kontrollierte Werkzeugaufrufe: Modell liefert strukturierte Vorschläge, die Steuerung prüft sie.
6. Kontextzusammenstellung je Modellaufruf, mit Prüfung der Quellbedingungen.
7. Connector-Katalog und gemeinsames Connector-Interface (K5), mit Zugangs- und Volltextstatus.
8. Neuer Weg nach außen „Suchanfrage“ in `authorize`, mit eigener Erlaubnis und Schutzstufe.
9. Neue Connectoren nach Quellenprüfung (zuerst OpenAlex, Crossref).
10. Redaktionsseiten für Projekt, Gespräch, Vereinbarung, Konzept, Fortschritt, Protokoll.
11. Später: Manuskriptprüfung gegen Wortbudget und Forschungsfrage.

---

## 4. Daten- und Zustandsmodell

### 4.1 Ort

Alles liegt im Wissensspeicher `wissen.sqlite3` des Arbeitsbereichs, als neue Speicherklasse
`knowledge/research.py` `Research` neben `Articles`. Damit gelten Bereichstrennung, `uid` (ADR-070),
Sperrungen, Löschung und spätere Migration (Schritt D) ohne Sonderweg. Kein eigenes Framework, kein
zweiter Datenbanktyp. Kommandozeile und Redaktion sind dünne Adapter über `Research`.

Dokumente eines Projekts sind Originale im Original-Speicher des Bereichs und Mitglieder eines Falls
(Fundweg „Rechercheaufgabe T3, Konzept v2“). Erkenntnisse sind Aussagen mit Belegen im Wissensspeicher.
Der Planer legt **keine** zweite Ablage für Dokumente oder Aussagen an.

### 4.2 Objekte

| Objekt | Inhalt | Veränderbarkeit |
| --- | --- | --- |
| `research_projects` | `uid`, Kurzname, Arbeitstitel, Zustand, Fall, Zeitstempel, Bearbeiterin | Zustand wechselt nur über Übergänge (4.3) |
| `planning_messages` | Projekt, Rolle (Person, Assistent), Text, Modelllauf, verwendete Kontextstücke (`uid`, SHA-256) | nur anhängend; Assistentenbeiträge sind Vorschläge |
| `agreements` | Projekt, Version, Inhalt (Felder in 4.4), SHA-256 des Inhalts, Status (Entwurf, bestätigt, ersetzt), bestätigt von, am | eine bestätigte Version ist unveränderlich |
| `concepts` | Projekt, Version, Grundlage (Vereinbarungsversion), Inhalt (4.5), SHA-256, Validierungsergebnis, Status (Entwurf, freigegeben, ersetzt, zurückgezogen), freigegeben von, am | eine freigegebene Version ist unveränderlich |
| `research_cycles` | Projekt, Konzeptversion, Nummer, Beginn, Ende, technisches Ergebnis, Haltegrund | nur anhängend |
| `research_actions` | Projekt, Konzeptversion, Zyklus, Aufgabe, Art (4.6), Connector, Anfrage, Entscheidung von `authorize`, Ergebnis, erzeugte Objekte (Original-SHA, Aussage-`uid`), Verbrauch, Begründung, Modelllauf | nur anhängend |
| `source_candidates` | Projekt, Aufgabe, Connector, externe Kennung (DOI, ISBN, CELEX, LEI …), Metadaten-Original (SHA-256), Zugang (nur Metadaten, offener Volltext mit Lizenz, nicht zugänglich), Status (4.3), Relevanzvorschlag mit Begründung | Status wechselt; frühere Stände im Protokoll |
| `question_links` | Aussage-`uid` → Frage (Konzeptversion + Fragenschlüssel), Art (beantwortet, widerspricht, Hintergrund) | nur anhängend, Entfernen als Vermerk mit Grund |
| `question_decisions` | Frage, Entscheidung der Person (ausreichend beantwortet, teilweise, nicht abschließend beantwortbar, weiter recherchieren), Begründung, Stand der Kriterien zum Zeitpunkt | nur anhängend |
| `change_proposals` | Projekt, vorgeschlagene Änderung am Auftrag, Auslöser (Aktion, Aussage), Begründung, Entscheidung | Entscheidung nur durch Person |
| `parked_topics` | Projekt, Thema, Begründung, Auslöser; optional Verweis auf Wissenseintrag `thema:…` | später in ein neues Projekt übernehmbar |
| `publication_roles` | Projekt, Aussage-`uid`, Rolle (tragend, Hintergrund, Vertiefung, nicht relevant, eigene Publikation), Kapitel, Vorschlag (Modelllauf) oder Entscheidung (Person) | nur anhängend |

Budgets stehen im Konzept; der **Verbrauch** wird aus `research_actions` summiert, nie als frei
änderbarer Zähler geführt. Eine Budgeterhöhung ist eine neue Konzeptversion mit Freigabe.

Fragen und Aufgaben haben im Konzept stabile Schlüssel (`F1`, `T3`), die über Versionen erhalten
bleiben. Jede Aktion nennt Konzeptversion **und** Schlüssel; so bleibt nachvollziehbar, unter welcher
Fassung sie lief.

### 4.3 Zustände

**Rechercheprojekt**

```
Gespräch ──(Vereinbarung bestätigt: P1)──► vereinbart
vereinbart ──(Konzeptentwurf)──► Konzept in Bearbeitung
Konzept in Bearbeitung ──(Konzept freigegeben: P2)──► freigegeben
freigegeben ──(Start durch Person)──► läuft
läuft ──(Person hält an)──► angehalten ──(Person setzt fort)──► läuft
läuft ──(Grenze erreicht | Abschlussvorschlag | Änderungsvorschlag nötig | Fehler)──► wartet auf Entscheidung (P4)
wartet auf Entscheidung ──(Fortsetzen im Rahmen | neue Konzeptversion freigegeben: P3)──► läuft
wartet auf Entscheidung | angehalten ──(Abschluss: P5)──► abgeschlossen
jeder Zustand ──(Abbruch durch Person)──► abgebrochen
Neustart des Prozesses während „läuft“ ──► unterbrochen ──(Person setzt fort)──► läuft
```

Zurück in „Gespräch“ geht jederzeit: Eine neue Vereinbarungsversion ersetzt die alte; ein darauf
beruhendes Konzept muss neu freigegeben werden (P1, P2). Die alten Versionen bleiben.

**Abschluss** hat zwei getrennte Angaben (vgl. ADR-032):

- *Haltegrund* (technisch): Aufgaben erledigt, Grenze erreicht (welche), abgebrochen, Fehler.
- *Ergebnis* (inhaltlich, nur durch die Person): beantwortet, teilweise beantwortet, nicht abschließend
  beantwortbar. „Grenze erreicht“ ist nie ein Ergebnis.

**Quellenkandidat**

```
gefunden → bereits vorhanden (gleiche Kennung oder SHA-256) | Duplikat
gefunden → Relevanz vorgeschlagen → ausgewählt → importiert → analysiert
                                  ↘ zurückgestellt | verworfen (mit Grund)
gefunden → nicht zugänglich (nur Metadaten, kein rechtmäßiger Volltext)
```

### 4.4 Inhaltliche Vereinbarung

Pflichtfelder: Arbeitstitel; zentrale Forschungsfrage; Erkenntnisinteresse; gesellschaftliche Relevanz;
Zielgruppe; Publikationsformat; maximaler Textumfang in Wörtern; zentrale Teilfragen; vorläufige
Gliederung; notwendige Perspektiven und Gegenpositionen; zeitliche und geografische Abgrenzung;
ausgeschlossene Themen; erwartete Erkenntnisse (ausdrücklich als Erwartung, nicht als Ergebnis).

Zusätzlich: Prüfhinweise zur Formulierung der Forschungsfrage (siehe 5, P1) und die Angabe, ob das
Gespräch ein externes Modell nutzen durfte.

### 4.5 Recherchekonzept

- Haupt- und Teilfragen mit Priorität (muss, soll, kann) und Begründung.
- Je Frage: Abschlusskriterien (7.3), erwartete Gegenpositionen, zu prüfende Hypothesen mit je einer
  Aufgabe, die Gegenbelege sucht.
- Rechercheaufgaben: Frage, Ziel, erlaubte Connectoren, Startbegriffe, Suchstrategie, erlaubte
  Anpassungen (6.2), Tiefe der Referenzverfolgung, Grenze für ergebnislose Suchen, Priorität.
- Quellen: gewählte Connectoren aus dem Katalog mit Begründung; ausgeschlossene Quellen; benötigte
  Primär- und Sekundärquellen; Kriterien für Relevanz und Belegqualität.
- Methodische Anforderungen (etwa: nur begutachtete Studien für Wirkungsaussagen; Selbstangaben aus
  Registern als solche).
- Wiederverwendung: vorhandene Originale, Aussagen und frühere Exporte, die als bekannt gelten.
- Budgets und Ressourcenlimits (7.1), Zahl der Zyklen.
- Zuordnung der Fragen zu Kapiteln mit Wortbudget je Kapitel.

### 4.6 Aktionsarten

Die Ablaufsteuerung kennt genau diese Aktionen; jede andere wird abgelehnt:

| Aktion | Wirkung | Prüfungen |
| --- | --- | --- |
| `suche_intern` | Suche im Index und Aussagenindex des Bereichs | Lesen nach Quellregeln; kein Weg nach außen |
| `suche_extern` | Anfrage an einen Connector | Connector im Konzept; `authorize(Way.SEARCH)`; Budget; Ratenlimit |
| `referenzen` | Zitierte oder zitierende Werke eines Kandidaten abrufen | wie `suche_extern`; Tiefe laut Aufgabe |
| `relevanz` | Relevanzvorschlag zu Kandidaten (Metadaten, Auszug) | Modellaufruf nach 6.4; Budget |
| `auswahl` | Kandidat zum Import vorsehen | im Rahmen der Aufgabe; Importgrenze |
| `import` | Abruf und Speichern über `collect` | Quellbedingungen; rechtmäßiger Zugang; Größengrenzen |
| `analyse` | gezielte Analyse eines Originals zu einer Frage | Modellaufruf; externe KI nur nach `authorize` |
| `pruefung` | Zitatprüfung der vorgeschlagenen Belege | deterministisch (`source_text`, `evidence`) |
| `pfad_beenden` | Aufgabe als ausgeschöpft vermerken | Regel aus 6.3 oder Modellvorschlag mit Begründung |
| `vormerken` | Thema außerhalb des Auftrags vormerken | keine weitere Recherche dazu |
| `aenderung_vorschlagen` | Änderungsvorschlag anlegen, Zyklus anhalten | wartet auf P3 |
| `stand` | Fortschritt berechnen, Abschluss vorschlagen | deterministische Kriterien; Vorschlag an die Person |

---

## 5. Menschliche Freigabepunkte

Jede Freigabe ist ein gespeicherter Eintrag mit Person, Zeit, Version und SHA-256 des freigegebenen
Inhalts. Die Ablaufsteuerung prüft vor jeder Aktion, ob die Freigabe, auf die sie sich stützt, noch die
geltende ist. Ein Modell kann keinen dieser Einträge erzeugen: Die Speicherfunktionen dafür verlangen
eine Person als Bearbeiterin und werden nur von Formular- und Kommandozeilen-Handlern aufgerufen, nie
aus der Ablaufsteuerung.

| # | Freigabe | Was sie festlegt | Was sie erlaubt | Was sie ungültig macht |
| --- | --- | --- | --- | --- |
| P1 | **Vereinbarung bestätigen** | alle Felder aus 4.4 | einen Konzeptentwurf zu erstellen (durch KI oder Person) | neue Vereinbarungsversion |
| P2 | **Konzept freigeben** | Fragen, Aufgaben, Connectoren, Budgets, Kriterien, Gliederung | den Start der automatisierten Recherche, nur in diesem Rahmen | neue Konzeptversion, neue Vereinbarung, verschärfte Schutzstufe für betroffene Wege |
| P3 | **Änderung freigeben** (Erweiterung, Budgeterhöhung, neue Quelle, geänderte Frage) | neue Konzeptversion | Fortsetzung unter der neuen Version | wie P2 |
| P4 | **Entscheidung bei Halt** (Grenze, Abschlussvorschlag, Änderungsvorschlag, Fehler) | fortsetzen im Rahmen, ändern (→ P3), abschließen (→ P5), abbrechen | – | – |
| P5 | **Abschluss** je Frage und Projekt | Ergebnis (beantwortet, teilweise, nicht abschließend beantwortbar) mit Begründung | Übergang zum Schreiben | eine spätere Wiederaufnahme ist ein neues Konzept |

Weiter gelten unverändert die bestehenden Freigabepunkte: Prüfvermerk je Aussage und Belegstand,
Passagenprüfung, Freigabe einer Artikelversion, Export mit Vorprüfung, später Veröffentlichung
(Schritt F). Ebenso die Opt-ins für externe KI (ADR-039, ADR-072). **Kein Freigabepunkt des Planers
ersetzt einen davon.** Eine freigegebene Recherche bestätigt keine Aussage.

**Prüfung der Forschungsfrage (P1).** Vor der Bestätigung zeigt die Seite Hinweise, ob die Frage ein
Ergebnis voraussetzt (etwa „Wie hat X … durchgesetzt?“ statt „Ob und wie hat X … beeinflusst?“). Die
Hinweise stammen aus dem Gespräch (Modellvorschlag, gekennzeichnet) und aus festen Prüffragen (Ist ein
Nein als Antwort möglich? Ist die Gegenposition benannt?). Entscheiden tut die Person.

**Technischer Ausschluss vor P2.** Drei unabhängige Sperren:

1. Im Gespräch und bei der Konzepterstellung hat das Modell nur Lesewerkzeuge über den eigenen Bereich
   (`suche_intern`, Aussagen, frühere Exporte). Die Werkzeugliste wird je Zustand im Code festgelegt;
   eine Anfrage nach einem anderen Werkzeug wird abgelehnt und protokolliert.
2. Die Ablaufsteuerung startet nur mit einer freigegebenen Konzeptversion, deren gespeicherte
   SHA-256 zum Inhalt passt.
3. Jeder Connector-Aufruf der Recherche geht durch `Research.search_external`, die (2) erneut prüft und
   `authorize(Way.SEARCH, …)` ruft. Connectoren haben keinen zweiten Weg, den der Planer nutzen könnte.

Abnahme (R2, R7): Test mit einem Modell, das im Gespräch eine externe Suche verlangt; der Abruf-Mock
zählt null Anfragen.

---

## 6. Begrenzte, adaptive automatisierte Recherche

### 6.1 Ablaufsteuerung statt Agenten-Framework

Empfehlung: **kein allgemeines Agenten-Framework.** Die Anforderungen lassen sich mit einer
deterministischen Schleife in Python erfüllen, die je Schritt eine erlaubte Aktion auswählt, prüft,
ausführt und protokolliert. Das Modell ist ein Werkzeug *in* der Schleife, nicht ihr Steuerer:

```
solange Projekt läuft:
    prüfe Freigabe (Version, SHA-256), Schutzstufe, Haltewunsch der Person
    wähle nächste Aufgabe nach Priorität und Stand        (deterministisch)
    frage Modell nach Vorschlag für diese Aufgabe        (strukturiert, Schema)
    prüfe Vorschlag gegen Aktionsliste, Konzept, Budget   (deterministisch)
    reserviere Budget; führe aus; protokolliere; verbuche tatsächlichen Verbrauch
    berechne Stand; halte an, wenn eine Haltebedingung gilt
```

Gründe: Die Grenzen müssen außerhalb des Modells liegen; ein Framework brächte eigene Zustands-,
Speicher- und Werkzeugkonzepte, die mit `ScopeContext`, `authorize` und dem Wissensspeicher abgeglichen
werden müssten; der Ablauf ist überschaubar (zwölf Aktionsarten). Ohne Modell läuft dieselbe Schleife
mit von der Person formulierten Suchaufgaben (R4).

Die Schleife läuft als Auftrag über die Kommandozeile (`open-intelligence research run PROJEKT`) oder
aus der Redaktion; beide rufen dieselbe Funktion. Ihr Zustand steht im Speicher; zwischen zwei Aktionen
liest sie den Haltewunsch. Nach einem Neustart steht das Projekt auf „unterbrochen“ und setzt bei der
nächsten nicht abgeschlossenen Aktion fort. Aktionen sind wiederholbar: `collect` speichert dieselben
Bytes nicht zweimal; eine Aktion ohne Abschlussvermerk wird neu ausgeführt, nicht doppelt verbucht.

### 6.2 Was die KI im Rahmen selbst darf

Im freigegebenen Konzept, ohne neue Freigabe, sofern die Aufgabe es nicht enger fasst:

- Suchbegriffe einer Aufgabe abwandeln (Synonyme, Übersetzungen, Fachbegriffe), nur für die im Konzept
  erlaubten Connectoren;
- Filter verfeinern (Zeitraum innerhalb der Abgrenzung, Dokumentart);
- Referenzen und Zitationen verfolgen, bis zur Tiefe der Aufgabe;
- alternative Quellen derselben Aufgabe nutzen, wenn sie im Konzept stehen;
- Reihenfolge der Aufgaben innerhalb derselben Priorität ändern;
- einen Pfad beenden (6.3) oder einen ergiebigen Pfad vorziehen;
- Widersprüche vertiefen: eine Gegenbelegsuche zu einer vorhandenen Frage anstoßen.

Nicht selbst, sondern nur als Änderungsvorschlag (P3): Erkenntnisziel, Abgrenzung, Forschungsfragen
(neu, gestrichen, inhaltlich geändert), Format, Umfang, Budget, Connectoren außerhalb des Konzepts,
Berechtigungen, Regeln für externe KI. Ein Thema außerhalb des Auftrags wird **vorgemerkt** und nicht
weiter recherchiert.

Die Grenze ist im Code entschieden, nicht im Modell: Ein Vorschlag nennt Aktion, Aufgabe und Parameter;
die Steuerung lehnt ab, was nicht in der Aktionsliste steht, eine unbekannte Aufgabe nennt, einen nicht
erlaubten Connector nutzt, den Zeitraum verlässt oder das Budget überschreiten würde. Abgelehnte
Vorschläge bleiben im Protokoll.

### 6.3 Schutz vor ausufernder Recherche

| Mechanismus | Umsetzung |
| --- | --- |
| verbindliche Abgrenzung | Zeitraum, Region, ausgeschlossene Themen als Filter und als Prüfung jedes Vorschlags |
| priorisierte Fragen | „kann“-Fragen erst, wenn „muss“-Fragen einen Abschlussvorschlag haben |
| Budgets | harte Grenzen je Dimension (7.1), Reservierung vor jeder Aktion |
| begrenzte Zyklen | Zahl der Zyklen im Konzept; ein Zyklus endet nach festgelegter Aktionszahl |
| messbarer Verbrauch | Summe aus dem Aktionsprotokoll, je Frage, Aufgabe und Connector |
| Redundanz | gleiche Kennung (DOI, ISBN, CELEX) oder SHA-256 → „bereits vorhanden“; Textabgleich (`documents/reuse.py`) für Abdrucke und Vorabfassungen |
| Erkenntnisgewinn | Signal je Aufgabe: Anteil neuer, nicht doppelter Kandidaten; neue Aussagen mit verifiziertem Zitat je Aktion |
| ergebnislose Pfade | Regel: nach *k* Suchen ohne neuen ausgewählten Kandidaten ist die Aufgabe ausgeschöpft (k im Konzept) |
| beantwortete Fragen | Abschlusskriterien je Frage (7.3); bei Erfüllung Halt mit Abschlussvorschlag |
| Wissenslücken | jede Frage mit unerfüllten Kriterien steht im Abschluss als offene Lücke mit Grund |

Ein Modell darf zusätzlich einschätzen, ob weitere Recherche voraussichtlich etwas bringt. Diese
Einschätzung ist ein gekennzeichneter Vorschlag mit Begründung und steht neben den Signalen; sie
ersetzt sie nicht und setzt keinen Zustand.

### 6.4 Rolle des Modells in den Schritten der Recherche

| Schritt (Auftrag Abschnitt 3, Phase 5) | Deterministisch | Modell (Vorschlag) |
| --- | --- | --- |
| 1 Suche über Connectoren | Aufruf, Filter, Speichern der Antwort | Suchbegriffe abwandeln |
| 2 eigene Wissensbasis | Suche im Bereich | Formulierung der internen Suche |
| 3 Duplikate | Kennung, SHA-256, Textabgleich | – |
| 4 erste Relevanz | Abgrenzungsfilter | Relevanzvorschlag mit Begründung aus Metadaten und Auszug |
| 5 Priorisierung | Priorität der Frage, Belegqualität laut Quellentyp | Einschätzung des Erkenntnisgewinns |
| 6 Import | `collect`, Quellbedingungen, rechtmäßiger Zugang | – |
| 7 gezielte Analyse | Auswahl der Abschnitte über Suche | Aussagenvorschläge zu *einer* Frage mit Zeilenbelegen |
| 8 Extraktion | Speichern als Aussagen der Herkunft Modell, nie bestätigt | Vorschlag |
| 9 Zitatprüfung | `source_text` / `evidence` | – |
| 10 Widersprüche, Gegenpositionen, Lücken | Kriterien je Frage; `contradicts`-Vorschläge | Hinweis auf möglichen Widerspruch (Person entscheidet) |
| 11 Nachrecherche | neue Aktion in einer bestehenden Aufgabe | Vorschlag |
| 12 Fortschritt | Berechnung | Zusammenfassung, gekennzeichnet |

„Eine Quelle wird nicht vollständig analysiert, nur weil sie interessant erscheint“: Analyse geschieht
immer zu einer Frage, über die Abschnitte, die die interne Suche zu dieser Frage findet, mit einer
Obergrenze je Dokument im Konzept.

### 6.5 Recherchekontext ohne Abhängigkeit vom Chatverlauf

- **Maßgeblich** sind die gespeicherten Objekte: bestätigte Vereinbarung, freigegebenes Konzept,
  Entscheidungen, Aktionen, Kandidaten, Aussagen, Zuordnungen. Ein Modellwechsel verliert nichts, weil
  kein Zustand nur im Modellkontext steht.
- **Kontextpaket je Aufruf**, gebaut von einer Funktion `research_context(projekt, zweck)`: feste Felder
  der Vereinbarung, die betroffene Frage und Aufgabe, berechneter Stand dieser Frage, wenige über die
  interne Suche gefundene Auszüge (mit Prüfung bei jedem Treffer), bei Gesprächen die letzten Beiträge
  und eine von der Person bestätigte Gesprächsnotiz. Das Paket nennt jedes Stück mit `uid` und SHA-256;
  diese Liste wird als `inputs` des Modelllaufs gespeichert.
- **Größengrenzen** je Zweck (Zeichen, Auszüge); nie alle Dokumente oder der ganze Verlauf.
- **Zusammenfassungen eines Modells** sind Vorschläge und nie maßgeblich. Eine Gesprächsnotiz wird erst
  durch die Person maßgeblich.

---

## 7. Budgets und Abschlusskriterien

### 7.1 Dimensionen

| Dimension | Messung | Hinweis |
| --- | --- | --- |
| externe KI-Kosten | Token × Preis aus `ModelConfig` | ohne bekannten Preis kein externer Aufruf mit Kostenbudget (fail closed) |
| Token | `ModelReply` | getrennt lokal und extern |
| Modellaufrufe | Zahl | getrennt lokal und extern |
| lokale Rechenzeit | Sekunden Wanduhr der lokalen Modellaufrufe | lokale KI kostet Zeit, nicht Geld |
| Connector-Anfragen | Zahl je Connector | zusätzlich Ratenlimits der Quelle (Katalog) |
| Importe | Zahl der Originale, Bytes | Größengrenzen des Speichers gelten zusätzlich |
| analysierte Dokumente | Zahl, Abschnitte je Dokument | begrenzt die Tiefe |
| Zyklen | Zahl | begrenzt die Wiederholung |
| Laufzeit | Frist (Datum und Uhrzeit) | danach Halt |

### 7.2 Durchsetzung

- **Eine Stelle:** `Research.reserve(projekt, aktion, schätzung)` im selben Schreibvorgang wie der
  Protokolleintrag. Die Schätzung nimmt den ungünstigsten Fall (Eingabetoken + `max_output_tokens`).
  Reicht das verbleibende Budget nicht, wird die Aktion nicht ausgeführt, das Projekt hält an und
  wartet auf P4.
- **Abrechnung** nach der Aktion mit dem tatsächlichen Verbrauch; die Reservierung wird aufgelöst.
- **Keine Selbsterhöhung:** Budgets stehen im freigegebenen Konzept; ändern kann sie nur P3.
- **Obergrenzen der Bedienerin** in der Konfiguration (etwa höchstes Kostenbudget je Projekt); ein
  Konzept darüber ist ungültig (Validierung vor P2).
- **Sichtbare Reduktion:** Wählt die Steuerung wegen knappen Budgets weniger Tiefe, steht das im
  Protokoll und im Abschluss (ADR-015).
- **Vorschlag der Budgets:** Das Konzept schlägt Budgets als Spannen mit Begründung vor (ADR-028); die
  Person setzt die harte Grenze.

### 7.3 Abschlusskriterien

Je Frage legt das Konzept prüfbare Kriterien fest. Beispiele:

- mindestens *n* bestätigte Aussagen mit verifiziertem Zitat, die der Frage zugeordnet sind;
- davon mindestens *m* aus verschiedenen Originalen verschiedener Herausgeber (Unabhängigkeit beurteilt
  die Person; die Maschine zeigt nur, dass sie verschieden sind);
- die Gegenbelegsuche zu jeder Hypothese ist ausgeführt, mit Ergebnis (gefunden, nicht gefunden);
- jede benannte Gegenposition ist mit mindestens einer Quelle belegt oder als „nicht gefunden“ vermerkt;
- die letzten *k* Suchen der Aufgaben dieser Frage brachten keinen neuen ausgewählten Kandidaten
  (Sättigung);
- keine offene Prüfung „weitere Recherche“ zu Aussagen dieser Frage.

Die Fortschrittsseite zeigt je Kriterium **erfüllt, nicht erfüllt oder von der Person zu beurteilen**,
mit den zugrunde liegenden Objekten. Keine Prozentwerte, kein Gesamtwert.

**Abschlussvorschlag** entsteht, wenn alle Kriterien einer „muss“-Frage erfüllt sind oder ein Budget
erschöpft ist. Die Recherche hält dann an. Den Abschluss entscheidet die Person (P5), einschließlich
„nicht abschließend beantwortbar“. Der Abschlussbericht nennt verbleibende Unsicherheiten, offene Lücken
und den Haltegrund getrennt vom Ergebnis.

---

## 8. Integration weiterer Datenkonnektoren

### 8.1 Gemeinsames Interface (K5)

Ein Connector bietet bis zu drei Fähigkeiten, über eine schmale Schnittstelle in `acquisition/`:

- `search(anfrage, filter, limit) → Kandidaten` (nur Metadaten);
- `parts(kandidat) → [Part]` (Abruf über `collect`, nur wo rechtmäßig zugänglich);
- `references(kandidat, richtung) → Kandidaten` (zitierte und zitierende Werke, wo die Quelle das
  bietet).

Jede Suchantwort wird als kleines Original gespeichert (Metadaten mit Abrufzeit, Anfrage, SHA-256), damit
Kandidaten nachvollziehbar und, soweit die Quelle stabil ist, reproduzierbar sind (ADR-063, Abschnitt
„Evidential originals“). Die bestehenden Connectoren werden schrittweise auf diese Schnittstelle gehoben;
Monitoring-Schritt 2 nutzt dieselbe.

### 8.2 Connector-Katalog

Ein Eintrag je Quelle, erweitert aus `acquisition/sources.py`:

| Feld | Bedeutung |
| --- | --- |
| Anbieter, Name, Bereich | z. B. Wissenschaft, Bibliothek, Politik, Wirtschaft, international |
| Fähigkeiten | Suche, Volltext, Referenzen, Kennungen (DOI, ISBN, CELEX, LEI) |
| Zugang | ohne Schlüssel, mit Schlüssel, kostenpflichtig; Ratenlimit |
| Nutzungsbedingungen | `TERMS`, geprüft am, Grundlage; Weitergabe; externe KI |
| Volltext | nie angenommen; je Kandidat: nur Metadaten, offener Volltext mit Lizenz, nicht zugänglich |
| Personendaten | ja/nein, Zweckbindung |
| Anfragevertraulichkeit | Anfragen gehen an Dritte; welche Stufe sie erlaubt (ADR-075) |
| Prüfstatus | Quellenprüfung durchgeführt (Dokument verlinkt) oder nicht; ungeprüfte Quellen sind im Konzept nicht wählbar |

Der Planer wählt Connectoren **je Aufgabe** aus dem Katalog, mit Begründung. Eine Suche über alle
Connectoren gibt es nicht; das Konzept nennt sie einzeln.

### 8.3 Quellenprüfung vor jeder Integration

Je Quelle ein kurzes Dokument unter `docs/` (wie `lobby-registers.md`): Schnittstelle, Bedingungen,
Kosten, Ratenlimit, Lizenz der Metadaten, Volltextzugang und dessen Lizenz, Personendaten, Rückzug
von Einträgen, Testabfragen. Erst danach ein Connector, mit gemockten Tests und einem manuellen
Live-Test.

### 8.4 Kandidaten und vorläufige Reihenfolge

Die folgende Einschätzung beruht auf allgemeinem Wissen und ist **vor jeder Integration zu prüfen**:

| Stufe | Quellen | Begründung |
| --- | --- | --- |
| 1 (mit R6) | OpenAlex, Crossref | offene Metadaten, Referenzen, Hinweise auf frei zugängliche Fassungen; deckt Wissenschaft breit ab |
| 2 | EUR-Lex, Europäisches Parlament / Legislative Observatory, EU-Transparenzregister | ergänzt die vorhandenen deutschen Parlamentsquellen für den Anwendungsfall Finanzlobby |
| 3 | Deutsche Nationalbibliothek, Europe PMC, arXiv, DOAJ, DataCite, Zenodo, CORE | Bücher und weitere Wissenschaft; Volltext je nach Lizenz |
| 4 | OECD, Weltbank, IWF, UN, data.europa.eu, CORDIS, EU Funding & Tenders | Statistiken und Programme; Daten statt Dokumente, eigene Darstellung nötig |
| zurückhaltend | Semantic Scholar, Google Books, OpenCorporates, OpenSanctions, ICIJ, Open Library, Project Gutenberg, Europeana, DDB | Bedingungen, Schlüssel, Kosten oder Personendaten zuerst klären; teilweise nur Metadaten |
| vorhanden | DIP, Lobbyregister, NeuRIS/RII, GLEIF, Anhörungen, Verbändebeteiligung; SEC, LDA, FARA | auf das Interface heben |

Bibliografisch auffindbar heißt nicht zugänglich oder veröffentlichbar. Ein Buch oder Aufsatz ohne
rechtmäßig zugänglichen Volltext bleibt Kandidat „nur Metadaten“; Aussagen daraus entstehen nur, wenn
eine Person die Quelle selbst beschafft und über den Importkern aufnimmt.

---

## 9. Dialogorientierte Oberfläche in der Redaktion

Jinja2, KERN und HTMX bleiben (ADR-069). Alles bleibt ohne JavaScript bedienbar; HTMX ergänzt
Nachladen von Beiträgen und Fortschritt.

**Navigation:** neuer Eintrag „Recherchen“ (Liste der Projekte mit Zustand, Format, Verbrauch).

**Projektseite** mit Reitern; rechts wie bisher der Kontext (Belege, Originaltext, Prüfentscheidungen):

| Reiter | Inhalt | Aktionen |
| --- | --- | --- |
| Gespräch | Beiträge von Person und Assistent; Assistentenbeiträge gekennzeichnet mit Modell und genutztem Kontext | schreiben; Vorschlag in die Vereinbarung übernehmen; Notiz festhalten |
| Vereinbarung | Formular mit allen Feldern, Prüfhinweise zur Forschungsfrage, Vergleich zur vorigen Version | speichern (Entwurf); **bestätigen** (P1, mit Bestätigungsschritt) |
| Konzept | Fragen, Aufgaben, Quellen, Kriterien, Budgets, Gliederung als bearbeitbare Tabellen; Validierungsergebnis; Vergleich zur vorigen Version | ändern, ergänzen, entfernen; „mit dem Assistenten besprechen“ (liefert einen Änderungsvorschlag als Vergleich); **freigeben** (P2) |
| Fortschritt | je Frage: Kriterien mit Stand, zugeordnete Aussagen mit Status und Link zur Prüfansicht, Widersprüche, Lücken; offene Aufgaben; laufender Auftrag; Verbrauch und Rest je Budget; Empfehlungen des Assistenten (gekennzeichnet) | starten, anhalten, fortsetzen, abbrechen; P4-Entscheidung; Abschluss je Frage (P5) |
| Quellen | Kandidaten mit Status, Zugang, Relevanzvorschlag und Begründung, Aufgabe | auswählen, verwerfen (mit Grund), zurückstellen |
| Protokoll | jede Aktion mit Aufgabe, Begründung, Prüfentscheidung, Verbrauch, Ergebnis; Filter | „Warum diese Quelle?“ führt hierher |
| Vormerkungen | Themen außerhalb des Auftrags, Änderungsvorschläge | annehmen (→ P3), als neues Projekt anlegen, verwerfen |
| Publikation | Gliederung mit Wortbudget je Kapitel, Aussagen je Kapitel mit Rolle | Rollen bestätigen; Artikelgerüst anlegen (später) |

**Fragen an den Assistenten während der Recherche** („Was haben wir herausgefunden?“, „Können wir
abschließen?“, „Gibt es Gegenpositionen?“) beantwortet die Seite zuerst aus dem berechneten Stand
(Aussagen je Frage, Kriterien, Lücken, Protokoll). Das Modell formuliert darauf eine Antwort, die jede
Behauptung mit Aussage- oder Aktionsmarke belegt; Marken, die nicht existieren, werden vor der Anzeige
entfernt und gemeldet. „Warum recherchierst du diese Quelle?“ zeigt die gespeicherte Begründung der
Aktion, nicht eine neu erzeugte.

Die bestehende Prüfansicht (Grundsatz 8) bleibt der Ort, an dem Aussagen bestätigt werden; die
Projektseite verlinkt dorthin und ersetzt sie nicht.

---

## 10. Wissensbasis und Publikation, Denkgut-Formate

- **Getrennt:** Aussagen, Belege und Originale gehören dem Bereich, nicht dem Projekt. Ein Projekt ordnet
  sie über `question_links` und `publication_roles` zu. Nicht verwendetes Wissen bleibt erhalten und ist
  später wiederverwendbar; es kommt nicht in die Publikation, nur weil es recherchiert wurde.
- **Rollen:** tragend, Hintergrund, Vertiefung (für denkgut.eu separat), nicht publikationsrelevant,
  eigene Publikation (→ Vormerkung). Das Modell schlägt vor, die Person entscheidet.
- **Wortbudgets** statt Seitenzahlen. Vorläufige Richtwerte bei rund 400 Wörtern je Seite (Annahme,
  einstellbar):

  | Format | Seiten | Wortbudget (Richtwert) |
  | --- | --- | --- |
  | Denkgut Kompakt | 3–8 | 1.200–3.200 |
  | Denkgut Analyse | 10–25 | 4.000–10.000 |
  | Denkgut Dossier | 30–50 | 12.000–20.000 |
  | Denkgut Sachbuch | 60–100 | 24.000–40.000 |

- **Kapitelbudgets** schlägt das Konzept vor; die Summe darf den vereinbarten Umfang nicht überschreiten
  (Validierung).
- **Manuskriptprüfung (später, R10):** deterministisch zuerst: Wörter je Kapitel gegen Budget,
  Passagen ohne Bezug zu einer Frage, Passagen ohne Beleg (vorhandene Passagenprüfung), Wiederholungen
  über den Textabgleich. Danach Modellvorschläge zu Abschweifungen, unnötigem Hintergrund und Sprache,
  als Textvorschläge nach ADR-068 (übernehmen ergibt eine neue Artikelversion).
- **Dossier und Buch** sind Sammlungen aus Artikeln (C2); der Planer baut darauf, nicht daneben.
- **Bestehende Regeln** zu Sperrung, Löschung, Aufbewahrung und Vorprüfung gelten unverändert. Die
  öffentliche Seite denkgut.eu liest nur einen freigegebenen Export (ADR-069).

---

## 11. Sicherheit, Prompt Injection, Mandantenfähigkeit

- **Durchsetzung außerhalb des Modells:** Zustände, Freigaben, Budgets, Aktionsliste, `authorize` und
  Quellbedingungen sind Code. Ein Modell kann nichts davon setzen.
- **Inhalte sind Daten.** Dokumenttexte, Suchergebnisse und Webseiten gehen nur als gekennzeichnete
  Datenblöcke ins Modell. Ausgaben werden gegen ein Schema geprüft; freier Text in einem Vorschlag wird
  nie als Anweisung ausgeführt. Eine eingeschleuste Anweisung kann höchstens einen *Vorschlag*
  verändern, den die Steuerung dann wie jeden anderen gegen Konzept und Budget prüft.
- **Abfluss über Suchanfragen** (wichtigster neuer Angriffsweg): Ein präpariertes Dokument könnte das
  Modell dazu bringen, vertraulichen Text in eine externe Suchanfrage zu schreiben. Gegenmittel:
  (1) Das Kontextpaket für Suchvorschläge enthält nur Vereinbarung, Konzept und Metadaten öffentlicher
  Quellen, nie Inhalt interner oder vertraulicher Originale (entschieden über die Quellbedingungen,
  nicht über das Modell); (2) Längen- und Zeichengrenzen für Anfragen; (3) in strengen Bereichen nur
  Begriffe aus der freigegebenen Begriffsliste und deren Kombinationen; (4) jede Anfrage im Protokoll.
- **Externe KI** nur nach `authorize(Way.EXTERNAL_AI)` je Aufruf, mit den Originalen des Kontextpakets.
  Das Planungsgespräch selbst ist Inhalt des Bereichs: Ein externes Modell im Gespräch braucht ein
  Opt-in je Projekt; Voreinstellung ist das lokale Modell.
- **Bereichsgrenzen:** Das Gespräch und die Recherche sehen nur den eigenen Bereich und den öffentlichen;
  andere Bereiche nur mit Recherchefreigabe (C1.4), nur lesend. Nichts wird bereichsübergreifend
  gespeichert.
- **Mandanten (Schritt E):** Alle Objekte liegen im Bereichsspeicher und folgen damit der späteren
  Mandantentrennung. Freigaben P1–P5 tragen die Person; mit Rollen bekommt jede Freigabe eine Rolle,
  die sie erteilen darf.
- **Löschen:** `acquisition/deletion.py` bereinigt künftig auch Kandidaten, Metadaten-Originale,
  Protokollauszüge und Gesprächsbeiträge, die geschützten Wortlaut wiederholen; das wird in jedem
  Schritt getestet, der eine Tabelle anlegt.
- **Reproduzierbarkeit:** Anfragen, Antworten (als Originale), Modellkonfiguration und Kontextpakete
  sind gespeichert. Externe Quellen ändern sich; das Protokoll zeigt, was zum Abrufzeitpunkt galt.
- **Fehler:** Jede Aktion endet mit Ergebnis oder Fehlerart; Fehler einer Quelle beenden die Aufgabe
  nicht, gehäufte Fehler halten das Projekt an (P4).

---

## 12. Implementierungsplanung

Jeder Schritt ist ein eigener PR mit Tests (`uv run pytest -q`), ohne kostenpflichtige Modellaufrufe in
der Testsuite. Netz und Modell sind gemockt. R1–R5 kommen **ohne Modell** aus.

| # | Inhalt | Abnahmekriterien |
| --- | --- | --- |
| R0 | Dieses Konzept, ADR-073–075, Planergänzung | Annahme oder Änderung durch die Eignerin |
| R1 | **Projekt und Vereinbarung ohne KI:** `Research` mit `research_projects`, `agreements`; Schema-Migration (transaktional, wiederholbar); Kommandozeile `research new/agreement/confirm`; Redaktion: Liste, Reiter „Vereinbarung“; Löschen deckt die Tabellen ab | Pflichtfelder geprüft; Bestätigen erzeugt unveränderliche Version mit SHA-256; jede Änderung danach ist eine neue Version (Test); Migration zweimal ohne Änderung; Bereichstrennung (Test) |
| R2 | **Konzept ohne KI:** `concepts` mit Fragen, Aufgaben, Kriterien, Budgets, Gliederung; deterministische Validierung (Connector im Katalog und geprüft; Aufgabe hat Frage; jede Hypothese hat Gegenbelegsuche; Kapitelbudgets ≤ Umfang; Budgets ≤ Obergrenze der Bedienerin); Freigabe P2; Vergleich der Versionen | ungültiges Konzept nicht freigebbar (Tests je Regel); Ausführungseinstieg verweigert ohne freigegebene Version oder bei abweichender SHA-256 (Test) |
| R3 | **Connector-Interface und Suchanfrage als Weg nach außen:** K5-Interface; Katalog aus `sources.py`; `Way.SEARCH` in `authorize` mit eigener Erlaubnis; Schutzstufe für Anfragen (ADR-075); DIP, Lobbyregister, NeuRIS auf das Interface | strenge Stufe verweigert jede externe Anfrage (Test); Suchantwort als Original mit SHA-256; bestehende Connector-Tests grün; Monitoring-Schritt 2 kann das Interface nutzen |
| R4 | **Ausführung ohne KI:** Ablaufsteuerung mit von Hand formulierten Anfragen; `research_actions`, `research_cycles`, `source_candidates`; Duplikaterkennung; Import über `collect` in den Fall des Projekts (Fundweg Aufgabe); Verbrauchsbuch mit Reservierung; dauerhafter Auftrag; anhalten, fortsetzen, abbrechen; Neustart | jede Aktion nennt Konzeptversion und Aufgabe (Test); Budgetgrenze hält vor der Aktion an (Test); nach Abbruch des Prozesses Fortsetzung ohne doppelten Import oder doppelte Verbuchung (Test); Kandidat mit bekannter DOI/SHA-256 „bereits vorhanden“ |
| R5 | **Fortschritt und Abschluss ohne KI:** `question_links`, `question_decisions`; Kriterien je Frage; Lücken; Haltegrund getrennt vom Ergebnis; Reiter „Fortschritt“, „Quellen“, „Protokoll“ | „Grenze erreicht“ erscheint nie als abgeschlossen (Test); Kriterien zeigen ihre Objekte; keine Prozentwerte; Abschluss nur durch Person |
| R6 | **Erste wissenschaftliche Connectoren:** Quellenprüfung OpenAlex und Crossref, dann Connectoren mit Suche und Referenzen; Volltext nur bei offener Lizenz | gemockte Tests; manueller Live-Test mit drei Fragen; kein Volltext ohne Lizenzangabe |
| R7 | **Planungsgespräch mit lokalem Modell** (zusammen mit den lokalen KI-Vorschlägen aus C2): `planning_messages`, Kontextpaket, Lesewerkzeuge je Zustand, Vorschläge für Vereinbarungsfelder, Prüfhinweise zur Forschungsfrage; externes Modell nur mit Opt-in je Projekt | Modell verlangt externe Suche → null Anfragen (Test); Modellwechsel mitten im Projekt verliert nichts (Test); Dokument mit eingeschleuster Anweisung ändert weder Zustand noch Budget (Test); jeder Assistentenbeitrag hat einen Modelllauf mit Eingaben |
| R8 | **Konzeptvorschlag durch das Modell:** aus bestätigter Vereinbarung; Begründungen je Quelle und Aufgabe; Budgetspannen; Vorschlag als Vergleich gegen den Entwurf | Vorschlag durchläuft dieselbe Validierung wie ein menschliches Konzept; nichts wird ohne P2 wirksam |
| R9 | **Adaptive Recherche mit Modell:** Suchvorschläge, Relevanzvorschläge, gezielte Analyse über `ai/document.py`, Zitatprüfung, Gegenbelegsuche, Pfadende, Änderungsvorschläge, Vormerkungen; Token- und Kostenbudget mit Reservierung | abgelehnte Vorschläge im Protokoll (Test); Anfrage mit Inhalt eines internen Originals unmöglich (Test über Kontextpaket); manuelle Abnahme an zwei bis drei echten Fragen nach AGENTS.md: verwendete Dokumente, Anteil verifizierter Zitate, Stichprobe der semantischen Stützung, Prüfzeit je Aussage, Anteil relevanter Kandidaten |
| R10 | **Publikationsplan und Manuskriptprüfung:** `publication_roles`; Artikelgerüst aus der Gliederung; deterministische Prüfungen; Modellvorschläge als Textvorschläge | Kapitel über Budget und Passagen ohne Fragenbezug werden gemeldet; Vorschläge ändern nie eine bestehende Version |

**Abhängigkeiten:** R1–R2 setzen nur C1.1 voraus und können neben C1.2–C1.4 entstehen. R4 nutzt den
Fall als Sammlung (C1.2 macht importierte Dokumente sichtbar). R5 braucht C1.3 (Widersprüche in der
Oberfläche). R7–R9 fallen mit den lokalen KI-Vorschlägen aus C2 zusammen und sollten mit ihnen geplant
werden. R3 ersetzt K5 und muss vor oder mit Monitoring-Schritt 2 kommen.

---

## 13. Neue Begriffe (Vorschlag)

Erst mit der Annahme in `CONTEXT.md`:

- **Rechercheprojekt**: eine Recherche zu einer Forschungsfrage mit Publikationsziel in einem
  Arbeitsbereich, mit Zustand, Vereinbarung, Konzept und Verlauf. _Avoid_: Run, Analyse-Lauf.
- **Planungsgespräch**: die gespeicherten Beiträge von Person und Assistent zu einem Projekt; nie
  maßgeblich.
- **Vereinbarung**: die von der Person bestätigte Fassung des Publikationsziels (4.4).
  _Avoid_: Mandat.
- **Recherchekonzept**: die freigegebene Fassung der Fragen, Aufgaben, Quellen, Kriterien, Budgets und
  Gliederung (4.5). _Avoid_: Plan (allein), Analysis Plan.
- **Forschungsfrage**: Haupt- oder Teilfrage des Konzepts mit Schlüssel, Priorität und
  Abschlusskriterien.
- **Rechercheaufgabe**: eine Aufgabe zu einer Forschungsfrage mit erlaubten Connectoren und Grenzen.
- **Rechercheaktion**: ein protokollierter Schritt der Ausführung (4.6).
- **Quellenkandidat**: eine gefundene, noch nicht oder nicht importierte Quelle mit Zugangsstatus.
- **Vormerkung**: ein Thema außerhalb des Auftrags, für später festgehalten.
- **Haltegrund** und **Ergebnis**: technischer und inhaltlicher Abschluss, nie gleichgesetzt.

---

## 14. Offene Architekturfragen

| # | Frage | Empfehlung |
| --- | --- | --- |
| F1 | Ist die Dokumentensammlung eines Projekts ein Fall, oder braucht es eine eigene? | Ein Fall je Projekt, automatisch angelegt; Rolle `hint` oder neue allgemeine Rolle „Quelle“ (Rollenname klären, da „Quelle“ in CONTEXT.md schon die Herkunft meint). Kein zweites Sammlungsmodell. |
| F2 | Gilt eine Suchanfrage als Inhalt, der den Bereich verlässt? | Ja (ADR-063). Neuer Weg `Way.SEARCH`, eigene Erlaubnis; neue Schutzstufe für Bereiche ohne externe Anfragen. Ob die Stufe `keine_externen_anfragen` heißt und `keine_externe_ki` einschließt, entscheidet die Eignerin (ADR-075). |
| F3 | Externes Modell im Planungsgespräch? | Voreinstellung lokal (Ollama). Extern nur mit Opt-in je Projekt und nur, wenn kein Inhalt interner Originale im Kontextpaket ist. |
| F4 | Wie weit werden ADR-011/015/017/018/019/020/024–028/032 reaktiviert? | Nur ihre Grundsätze, eng für Rechercheprojekte (ADR-073/074); Runs, Packs, Abhängigkeitsgraphen bleiben zurückgestellt. |
| F5 | Wo steht der Strang im Plan? | Als Strang R parallel zu C1.2–C1.4 ohne Modell; R7–R9 gemeinsam mit C2. Alternativ ganz nach C2 (langsamer, aber ein Strang weniger gleichzeitig). |
| F6 | Konzept als strukturierte Felder oder als Markdown? | Strukturierte Felder mit Schema (validierbar), Markdown nur als Anzeige und Export. |
| F7 | Suchantworten als Originale speichern? | Ja, mit Größengrenze; sie sind klein und machen Kandidaten nachvollziehbar. |
| F8 | Obergrenzen der Bedienerin für Budgets: Konfiguration oder Bereichsmanifest? | Konfiguration (Bedienerin), Bereich kann nur verschärfen; wie Schutzstufen. |
| F9 | Wer darf mit Rollen (Schritt E) P1–P5 erteilen? | Zunächst die Bedienerin; mit Schritt E eine Rolle „Redaktion“ je Mandant. |
| F10 | Seiten-Wort-Umrechnung | 400 Wörter je Seite als einstellbarer Richtwert; Budgets nur in Wörtern speichern. |
| F11 | Unabhängigkeit von Quellen | Die Maschine zeigt nur Verschiedenheit (Original, Herausgeber, Kennung); Unabhängigkeit beurteilt die Person. |
| F12 | Mehrere Projekte gleichzeitig in einem Bereich | Zulassen; Budgets je Projekt, Ratenlimits je Connector bereichsweit. |

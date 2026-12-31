# Rechercheplaner: Konzept

> **Zurückgestellt am 31.12.2026.** Die Recherche läuft in einer Claude-Sitzung (ADR-083). Nichts hiervon wird gebaut, außer die
> Eigentümerin nimmt es wieder in den [Plan](plan.md) auf.

> **Stand K1 (29.11.2026, ADR-079):** `authorize`, `Way` und `GuardedModel` gibt es nicht mehr. An ihrer Stelle
> entscheidet `data/protection.py` jeden Weg nach außen (`decide_output`, `decide_model_request`), und der Wächter
> des Modelladapters (`ai/model.py: ModelGuard`) fragt vor jeder einzelnen Anfrage. Wo dieses Konzept die alten
> Namen nennt, ist diese eine Entscheidung gemeint; ein Weg »Quellzugriff« ist dort noch nicht eingerichtet.

Stand: 26.11.2026. **Architektur angenommen** von der Eignerin am 26.11.2026 nach drei Prüfungen von
PR #170: [ADR-073](architecture/decisions/0073-research-projects-and-approval-gates.md),
[ADR-074](architecture/decisions/0074-bounded-adaptive-research-execution.md),
[ADR-075](architecture/decisions/0075-connector-catalogue-and-outbound-search-queries.md), Entscheidungen
F1–F12, V1–V8 und E1–E5. **Nichts davon ist implementiert.** Das Dokument beschreibt die verbindliche
Zielarchitektur für die Schritte R0–R10 ([früherer Plan](archive/2026-12-plan/plan-bis-2026-12-31.md#strang-rechercheplaner)); was heute gebaut ist,
steht in Abschnitt 2 und in [plan.md](plan.md#bausteine). Beginn erst nach Abschluss von C1, Behebung der
bekannten Fehler und zuverlässig grüner CI.

**Grundsatz:** Die Forschungsfrage steuert die Recherche. Das Publikationsziel begrenzt den Umfang. Nicht
die Menge der verfügbaren Quellen.

Begriffe aus [CONTEXT.md](../CONTEXT.md) gelten unverändert (Aussage, Beleg, Belegstand, Prüfvermerk, Fall,
Fundweg, Arbeitsbereich, Freigabe, Export, Veröffentlichung, Sperrung, Löschung). Neue Begriffe stehen in
Abschnitt 14 und in `CONTEXT.md`.

Inhalt:

1. [Analyse der bestehenden Architektur](#1-analyse-der-bestehenden-architektur)
2. [Vorhandene und wiederverwendbare Funktionen](#2-vorhandene-und-wiederverwendbare-funktionen)
3. [Fehlende Bausteine](#3-fehlende-bausteine)
4. [Daten- und Zustandsmodell](#4-daten--und-zustandsmodell)
5. [Menschliche Freigabepunkte und Prüfkorb](#5-menschliche-freigabepunkte-und-prüfkorb)
6. [Durchgehende, begrenzte, adaptive Recherche](#6-durchgehende-begrenzte-adaptive-recherche)
7. [Budgets, Parallelität und Wiederanlauf](#7-budgets-parallelität-und-wiederanlauf)
8. [Qualität und Abschluss einer Forschungsfrage](#8-qualität-und-abschluss-einer-forschungsfrage)
9. [Integration weiterer Datenkonnektoren](#9-integration-weiterer-datenkonnektoren)
10. [Dialogorientierte Oberfläche in der Redaktion](#10-dialogorientierte-oberfläche-in-der-redaktion)
11. [Wissensbasis und Publikation, Denkgut-Formate](#11-wissensbasis-und-publikation-denkgut-formate)
12. [Sicherheit, Löschung, Nachvollziehbarkeit](#12-sicherheit-löschung-nachvollziehbarkeit)
13. [Implementierungsplanung und Abnahmetests](#13-implementierungsplanung-und-abnahmetests)
14. [Neue Begriffe](#14-neue-begriffe)
15. [Entscheidungen F1–F12 und verbleibende Fragen](#15-entscheidungen-f1f12-und-verbleibende-fragen)

---

## 1. Analyse der bestehenden Architektur

Geprüft wurde `main` nach C1.1 (#167): `docs/plan.md`, `docs/c1-plan.md`, `docs/wissensplattform.md`,
`CONTEXT.md`, die ADRs mit der Tabelle „Geltungsstatus heute“ und der Code unter `src/open_intelligence/`.

### 1.1 Was zum Rechercheplaner passt

- **Arbeitsbereich als Rahmen.** ADR-062 beschreibt den Arbeitsbereich als „eine konkrete Untersuchung“
  mit Forschungsfrage, Zweck, Quellen, Hypothesen und Ergebnissen. Ein Rechercheprojekt gehört in einen
  Arbeitsbereich und erbt dessen Schutzstufe, Speicher und Grenzen (ADR-060, ADR-071).
- **Eine Prüfstelle.** `data/protection.py` `authorize` entscheidet heute Export, externe KI, Upload,
  Veröffentlichung und Netz, liest die Schutzstufe bei jeder Entscheidung neu und verweigert im Zweifel.
  `GuardedModel` (`ai/model.py`) prüft vor *jedem* Modellaufruf. Das ist die Grundlage aller Grenzen des
  Planers.
- **Ein Abrufweg.** Alle Connectoren rufen über `acquisition/http.py` `Fetcher.get` ab: Hostliste,
  Größen- und Zeitgrenzen, Drosselung, Prüfhaken vor jeder Weiterleitung (`before_redirect`). Dort lässt
  sich die Autorisierung jedes Netzzugriffs an einer Stelle erzwingen.
- **Vorschlag statt Urteil.** ADR-001, ADR-068 und Grundsatz 8 in `c1-plan.md`: Modellausgaben werden nie
  als bestätigt gespeichert; Wortlaut prüft die Maschine, Inhalt die Person; ein korrektes Zitat beweist
  keine Schlussfolgerung; wörtliche Aussagen im Systemwortlaut sind ohne Einzelprüfung verwendbar.
- **Beleg- und Prüfmodell.** Aussagen mit Herkunft und Wiedergabe, Belege mit Zitatprüfung, Belegstände,
  Prüfvermerke einschließlich „weitere Recherche verlangen“, Widersprüche, „strittig“, „erneut zu prüfen“.
- **Sammeln mit Fundweg.** `cases/` (Fundweg, Vorschlag, Bestätigung), `acquisition/collect.py`
  (Versionsmarken, identische Bytes, neue Fassungen als neues Original), `documents/reuse.py`
  (Textabgleich).
- **Eigene Wissensbasis.** `documents/` (Volltext, semantisch, Prüfung bei jedem Treffer), ab C1.4 der
  Aussagenindex und die Recherchefreigabe über Bereiche.
- **Prozessübergreifende Sperre.** `data.scope.deletion_lock` serialisiert Löschungen und abgeleitete
  Schreibvorgänge über Prozesse; dasselbe Verfahren trägt die Ausführungssperre eines Projekts.
- **Kosten messbar.** Preise in `ModelConfig`, Token in `ModelReply`, Modellläufe in `model_runs`.

### 1.2 Zurückgestellte Entscheidungen

Die verlangten Fähigkeiten stehen in ADRs, die für „Analysis Runs“ geschrieben und **zurückgestellt**
sind: ADR-011 (Planungsautorität), 015/028 (Budgets), 017/025 (Weg ändern, nicht Auftrag), 018/026
(bearbeitbare Pläne), 019 (Eingriff), 024 (ein Auftrag je Ausführung), 032 (Grenze ≠ Abschluss).
**Entscheidung F4:** ADR-073/074 übernehmen nur die benötigten Grundsätze, eng für Rechercheprojekte. Die
allgemeine Run-, Pack- und Graph-Architektur bleibt zurückgestellt; ADR-020 (Autonomie-Modi) wird nicht
übernommen.

### 1.3 Lücken im Bestand, die der Planer offenlegt

- **Netzzugriffe ohne Autorisierung.** Connector-Abrufe aus der Kommandozeile gehen heute nicht durch
  `authorize`; `Way.NETWORK` wird für jede Stufe verweigert, aber für diese Abrufe nicht gefragt. Schon
  eine Anfrage verrät Rechercheinteressen (ADR-063). Mit dem Planer kämen automatisch erzeugte Anfragen
  hinzu. Das wird zuerst geschlossen, für alle Zugangswege (ADR-075, Schritt R1).
- **Hintergrundaufträge nur im Prozess.** `redaktion/jobs.py` hält Aufträge eine Stunde im Speicher.
  Eine Recherche über Stunden braucht dauerhaften Zustand.
- **Gemeinsames Connector-Interface (K5).** War für Monitoring-Schritt 2 vorgesehen; es entsteht einmal
  und dient Monitoring, Kommandozeile und Planer.
- **Fallrollen sind gesetzgebungsgeprägt** (`target`, `source`, `hint`). Entscheidung F1: ein Fall je
  Projekt, allgemeine Rolle nur bei fachlichem Bedarf (5.4).

---

## 2. Vorhandene und wiederverwendbare Funktionen

| Bedarf | Vorhanden | Verwendung im Planer |
| --- | --- | --- |
| Rahmen, Isolation | `data/scope.py` `ScopeContext`, Bereichsmanifest, Schutzstufen | Projekt liegt in einem Bereich; jede Anfrage baut ihren Kontext neu |
| Berechtigung | `core/foundation.py` `OperatorAuthority`, `Operation`; `data/protection.py` `authorize` | jeder Netzzugriff, jeder externe Modellaufruf, jeder Export |
| Netzabruf | `acquisition/http.py` `Fetcher` (Hostliste, Grenzen, `before_redirect`) | einziger Abrufweg, dort wird die Autorisierung erzwungen |
| Modellzugang | `ai/model.py` (`GuardedModel`, Preise, vertrauenswürdige Endpunkte); Ollama | einziger Weg zum Modell |
| Modelllauf | `model_runs` | jeder Modellaufruf des Planers; Grundlage des Analysevermerks |
| Dokumentanalyse | `ai/document.py`, `ai/evidence.py`, `documents/source_text.py` | gezielte Analyse zu einer Frage, Zitatprüfung |
| Originale | `data/original_store.py`, `data/xml_safe.py` | Suchantworten und importierte Quellen |
| Sammeln | `acquisition/collect.py`, `acquisition/imports.py` | Import, Duplikate, Fassungen |
| Quellregister | `acquisition/sources.py` | Grundlage des Connector-Katalogs |
| Connectoren | DIP, Lobbyregister, NeuRIS/RII, GLEIF, Anhörungen, Verbändebeteiligung; SEC, LDA, FARA | erste Quellen des Katalogs |
| Sammlung je Frage | `cases/` | ein Fall je Projekt |
| eigene Wissensbasis | `documents/service.search`, C1.4 Aussagenindex und Recherchefreigabe | Bestandsaufnahme |
| Wissen, Prüfung | `knowledge/store.py` (Aussagen, Wiedergabe, Belege, Prüfvermerke, `links`, Sperrungen); Prüfansicht der Redaktion | Erkenntnisse, Widersprüche, Prüfkorb |
| Textabgleich | `documents/reuse.py` | Abdrucke, Fassungen, abhängige Veröffentlichungen |
| Publikation | `knowledge/articles.py`, `knowledge/export.py`; Sammlungen (C2) | Gliederung, Artikelgerüst |
| Oberfläche | `redaktion/` (Starlette, Jinja2, KERN, HTMX) | Projektseiten |
| Sperre | `data.scope.deletion_lock` | Ausführungssperre je Projekt |
| Löschen | `acquisition/deletion.py` (Journal, wiederholter Wortlaut, alle Speicher) | deckt die neuen Tabellen mit ab |

---

## 3. Fehlende Bausteine

**Fachlich:** Rechercheprojekt; Planungsgespräch; Vereinbarung; Recherchekonzept mit Forschungsfragen,
Aufgaben, Quellen, Qualitätskriterien, Budgets, Gliederung; **Außenfreigabe** (für externe Anfragen
freigegebene Begriffe und Parameter); Bestandsaufnahme je Frage; Quellenkandidat; Quellenfamilie;
Prüfkorb; Änderungsvorschlag; Vormerkung; drei Stände je Frage (Recherche, Prüfung, Inhalt);
Publikationsrolle; Wortbudget je Kapitel; Bewertungsprofile und Bewertungseinträge für Dokument und
Belegeignung (8.7–8.9).

**Technisch:**

1. Ein Weg „Quellzugriff“ in `authorize` für jeden externen Netzzugriff, erzwungen im `Fetcher`, und die
   Schutzstufe `rein_lokal` (ADR-075).
2. Connector-Interface (K5) und Katalog.
3. Speicherklasse `Research` im Wissensspeicher (wie `Articles`), Schema-Migration.
4. Aktionsprotokoll mit Aktionszuständen und Verbrauchsbuch mit Reservierung; Grenzen auf drei Ebenen.
5. Ausführungssperre je Projekt, dauerhafter Zustand, Wiederanlauf.
6. Deterministische Ablaufsteuerung mit geschlossener Aktionsliste; kontrollierte Werkzeugaufrufe.
7. Kontextzusammenstellung mit Trennung von innerem Kontext und Außenkontext.
8. Neue Connectoren nach Quellenprüfung (zuerst OpenAlex, Crossref).
9. Redaktionsseiten für Projekt, Prüfkorb, Fortschritt, Protokoll.
10. Später: Manuskriptprüfung.

Nicht vorgesehen (Punkt 8 der Prüfung): Agenten-Framework, Warteschlangen- oder Auftragsdienst,
eigener Datenbanktyp, zweite Dokument- oder Aussagenablage, eigene Analyse- oder Belegprüfung.

---

## 4. Daten- und Zustandsmodell

### 4.1 Ort

Alles liegt im Wissensspeicher `wissen.sqlite3` des Arbeitsbereichs, als Speicherklasse
`knowledge/research.py` `Research` neben `Articles`. Damit gelten Bereichstrennung, `uid` (ADR-070),
Sperrung, Löschung und spätere Migration (Schritt D) ohne Sonderweg. Kommandozeile und Redaktion sind
dünne Adapter über `Research`; jede Fach- und Schutzregel liegt dort oder in den bestehenden Modulen.

Dokumente eines Projekts sind Originale des Bereichs und Mitglieder **des einen Falls des Projekts**
(Fundweg „Rechercheaufgabe T3, Konzept v2“). Erkenntnisse sind Aussagen mit Belegen. Keine zweite Ablage.

**Maßgeblich sind strukturierte Felder** (Entscheidung F6). Markdown entsteht nur als Anzeige und Export.

Nur zwei Angaben liegen außerhalb des Bereichs, beide ohne Inhalt: die globalen Obergrenzen in der
Konfiguration der Bedienerin und das **Verbrauchsbuch der Installation** (7.4).

### 4.2 Objekte

| Objekt | Inhalt | Veränderbarkeit |
| --- | --- | --- |
| `research_projects` | `uid`, Kurzname, Arbeitstitel, Zustand, Fall, Vertraulichkeit (`vertraulich` Standard, `offen`), Ausführungssperre (Halter, Ablauf) | Zustand nur über Übergänge (4.3) |
| `planning_messages` | Rolle (Person, Assistent), Text, Modelllauf, verwendete Kontextstücke (`uid`) | nur anhängend; Löschung hat Vorrang (12.5) |
| `agreements` | Version, Felder (4.4), Inhaltsprüfsumme, Status (Entwurf, bestätigt, ersetzt, ungültig), bestätigt von, am | bestätigte Version nur durch Löschung änderbar |
| `concepts` | Version, Grundlage (Vereinbarungsversion), Felder (4.5), Inhaltsprüfsumme, Validierungsergebnis, Status (Entwurf, freigegeben, ersetzt, ungültig), freigegeben von, am | wie oben |
| `outbound_releases` | Teil einer Konzeptversion: freigegebene Begriffe, Begriffskombinationen, Parameter (Connector, Filter, Zeitraum), erlaubte Folgezugriffe (Referenzen, Abruf gefundener Dokumente) | nur mit dem Konzept |
| `research_actions` | Konzeptversion, Aufgabe, Art (4.6), **Zustand** (7.1), Connector, Anfrage (nur aus Außenkontext), Entscheidung von `authorize`, Reservierung, Verbrauch, erzeugte Objekte, Begründung, Modelllauf, Zeiten | nur anhängend; Zustandsübergänge als eigene Einträge |
| `source_candidates` | Aufgabe, Connector, Kennungen (DOI, ISBN, CELEX, LEI …), Metadaten-Original, Zugang (nur Metadaten, offener Volltext mit Lizenz, nicht zugänglich), Status, Quellenfamilie, Relevanzvorschlag | Status wechselt; Verlauf im Protokoll |
| `source_families` | Beziehungen zwischen Quellen (8.2) mit Art (technisches Duplikat, Fassungsbeziehung, vermutete inhaltliche Abhängigkeit), Grund und Bestätigung durch Person | Zuordnung nur anhängend |
| `source_assessments` | Bewertungseinträge der Ebenen 1 und 2 (8.8): Bezug (Original, Fassung, optional Frage, Aussage, Beleg), Profil und Version, Kriterium, Methode, Ergebnis, Begründung, Grundlage, Unsicherheit, Modelllauf oder Person, Status; bei Ebene 1 je Frage auch die vorgesehene Verwendung und ein Ausschlussgrund (8.9) | nur anhängend; neue Bewertung ersetzt die alte |
| `question_links` | Aussage-`uid` → Frage (Konzeptversion, Schlüssel), Art (beantwortet, widerspricht, Hintergrund, Gegenposition) | nur anhängend, Entfernen als Vermerk mit Grund |
| `analysis_notes` | Original (SHA-256, Textfassung), Frage, Verfahren und Version, Modelllauf, **Status** (erfolgreich und vollständig, unvollständig mit abgedeckten Abschnitten und Grund, fehlgeschlagen), Ergebnis (Aussagen, „nichts gefunden“) | nur anhängend; Grundlage der Wiederverwendung (6.5) |
| `review_items` | Prüfkorb (5.2): Art, Bezug, Grund, erstellt, erledigt durch | erledigen nur durch Person oder durch einen bestehenden Prüfvermerk |
| `question_decisions` | Frage, Entscheidung der Person (inhaltlich beantwortet, teilweise, nicht abschließend beantwortbar, weiter recherchieren), Begründung, Stand der Kriterien zum Zeitpunkt | nur anhängend |
| `change_proposals` | vorgeschlagene Änderung am Auftrag, Auslöser, betroffene Aufgaben, blockierend ja/nein, Entscheidung | Entscheidung nur durch Person |
| `parked_topics` | Thema, Begründung, Auslöser, optional Wissenseintrag `thema:…` | später in ein Projekt übernehmbar |
| `publication_roles` | Aussage-`uid`, Rolle, Kapitel, Vorschlag (Modelllauf) oder Entscheidung (Person) | nur anhängend |

Fragen und Aufgaben haben stabile Schlüssel (`F1`, `T3`), die über Konzeptversionen erhalten bleiben.
Budgets sind **Gesamtwerte des Projekts**; der Verbrauch ist die Summe aller Aktionen über alle
Konzeptversionen und wird nie zurückgesetzt (7.3).

Bewusst **nicht** als eigene Objekte: Bewertungsprofile (Dateien im Repository, 8.7), vorgesehene
Verwendung (Feld im Bewertungseintrag), eine Gesamtnote einer Quelle (gibt es nicht). Bestehende Objekte
werden nur ergänzt: Kandidaten verweisen auf Bewertungseinträge, Belege bekommen keine neuen Felder (die
Belegeignung steht im Bewertungseintrag mit Verweis auf den Beleg), Modellläufe und Prüfvermerke bleiben
unverändert.

### 4.3 Zustände

Drei Ebenen werden getrennt geführt: das **Projekt**, je Forschungsfrage drei **Stände**, und je Aktion
ihr **Aktionszustand** (7.1).

**Projekt**

```
Gespräch ──P1──► vereinbart ──► Konzept in Bearbeitung ──P2──► freigegeben ──Start──► läuft
läuft ──(alle Fragen technisch abgeschlossen)──► Recherche abgeschlossen, Prüfung ausstehend
läuft ──(Haltegrund, 5.3)──► angehalten: wartet auf Entscheidung ──P3 | P4──► läuft
läuft ──(Haltewunsch)──► angehalten ──(fortsetzen)──► läuft
läuft ──(Neustart, Sperre abgelaufen)──► unterbrochen ──(Wiederanlauf, 7.2)──► läuft
Recherche abgeschlossen, Prüfung ausstehend ──(Prüfkorb leer oder bewusst offen gelassen, P5)──► abgeschlossen
jeder Zustand ──(Abbruch)──► abgebrochen
```

Eine neue Vereinbarungsversion führt zurück zu „vereinbart“ und verlangt ein neu freigegebenes Konzept.
Eine Löschung, die die geltende Freigabe ungültig macht, hält das Projekt an (12.5).

**Forschungsfrage: drei Stände, unabhängig voneinander**

| Stand | Werte | wer setzt ihn |
| --- | --- | --- |
| Recherche (technisch) | offen, läuft, technisch abgeschlossen (Aufgaben erledigt oder ausgeschöpft, Sättigung, Fragenbudget erreicht), blockiert (mit Grund) | Ablaufsteuerung nach Regeln (8.4) |
| Prüfung (redaktionell) | keine offene Prüfung, Prüfungen ausstehend (Zahl, Liste im Prüfkorb) | berechnet aus Prüfkorb und Prüfvermerken |
| Inhalt | offen, beantwortet, teilweise beantwortet, nicht abschließend beantwortbar | nur die Person (P5) |

„Technisch abgeschlossen“ heißt nur: Die vereinbarte Recherche zu dieser Frage ist getan. Es sagt nichts
über die Qualität der Antwort und ersetzt keine Aussageprüfung.

**Haltegrund und Ergebnis** bleiben getrennt (vgl. ADR-032): Haltegrund ist technisch (Aufgaben
erledigt, Gesamtbudget erschöpft, Hindernis, Haltewunsch, Abbruch); Ergebnis ist inhaltlich und kommt nur
von der Person. Ein erschöpftes Budget ist nie ein Ergebnis.

**Quellenkandidat**

```
gefunden → bereits vorhanden (Kennung, SHA-256) | gleiche Quellenfamilie (8.2)
gefunden → Relevanz vorgeschlagen → ausgewählt → importiert → analysiert (Analysevermerk)
                                  ↘ zurückgestellt | verworfen (mit Grund)
gefunden → nicht zugänglich (nur Metadaten) → bleibt als mögliche Recherchegrenze sichtbar
```

### 4.4 Inhaltliche Vereinbarung

Arbeitstitel; zentrale Forschungsfrage; Erkenntnisinteresse; gesellschaftliche Relevanz; Zielgruppe;
Publikationsformat; maximaler Umfang in Wörtern; zentrale Teilfragen; vorläufige Gliederung; notwendige
Perspektiven und Gegenpositionen; zeitliche und geografische Abgrenzung; ausgeschlossene Themen;
erwartete Erkenntnisse (als Erwartung, nicht als Ergebnis); Vertraulichkeit des Projekts; ob das Gespräch
ein externes Modell nutzen durfte.

Die Vereinbarung ist **innerer Kontext**. Sie kann vertrauliche Informationen enthalten (Hypothesen,
Namen, Absichten) und verlässt den Bereich nie als Anfrage.

### 4.5 Recherchekonzept

- Haupt- und Teilfragen mit Priorität (muss, soll, kann), Begründung und Fragenbudget.
- Je Frage: Qualitätskriterien (8.3), notwendige Perspektiven und Gegenpositionen, Hypothesen mit je
  einer Gegenbelegsuche.
- Ergebnis der Bestandsaufnahme (6.5): vorhandene Aussagen, Originale, beantwortete Teilfragen, Lücken,
  veraltete Erkenntnisse; daraus die Aufgaben.
- Rechercheaufgaben: Frage, Lücke, erlaubte Connectoren, Suchstrategie, erlaubte Anpassungen (6.3), Tiefe
  der Referenzverfolgung, Sättigungsregel, Priorität.
- **Außenfreigabe:** genau die Begriffe, Kombinationen und Parameter, die in Anfragen nach außen gehen
  dürfen, je Connector; ob Referenzverfolgung und Abruf gefundener Dokumente erlaubt sind (12.2).
- Quellen mit Begründung; ausgeschlossene Quellen; methodische Anforderungen; Kriterien für Relevanz
  und Belegqualität.
- Budgets und Zeitlimits (7.3, 7.5).
- Zuordnung der Fragen zu Kapiteln mit Wortbudget.

### 4.6 Aktionsarten

Die Ablaufsteuerung kennt genau diese Aktionen; jede andere wird abgelehnt und protokolliert.

| Aktion | Wirkung | Prüfungen | nach Absturz |
| --- | --- | --- | --- |
| `bestand` | Bestandsaufnahme im Bereich (und mit Recherchefreigabe in weiteren) | Lesen nach Quellregeln | wiederholbar |
| `suche_extern` | Anfrage an einen Connector | Außenfreigabe, `authorize(Quellzugriff)`, Budget, Ratenlimit | laut Katalog (7.2) |
| `referenzen` | zitierte oder zitierende Werke | wie `suche_extern`; Folgezugriff freigegeben | laut Katalog |
| `relevanz` | Relevanzvorschlag zu Kandidaten | Modellaufruf, Budget | lokal wiederholbar, extern nie automatisch |
| `auswahl` | Kandidat zum Import vorsehen | im Rahmen der Aufgabe, Importgrenze | wiederholbar |
| `import` | Abruf und Speichern über `collect` | Quellzugriff, Quellbedingungen, rechtmäßiger Zugang, Größengrenzen | laut Katalog; doppelte Bytes werden nicht doppelt gespeichert |
| `analyse` | gezielte Analyse eines Originals zu einer Frage | Analysevermerk (6.5), Modellaufruf, externe KI nur nach `authorize` | lokal wiederholbar, extern nie automatisch |
| `pruefung` | Zitatprüfung der vorgeschlagenen Belege | deterministisch | wiederholbar |
| `bewertung` | Bewertungseinträge der Ebenen 1 und 2 nach Profil (8.7–8.9) | technisch zuerst; Modellaufruf nur für semantische Kriterien; Wiederverwendungsregel (8.8) | technisch wiederholbar; extern nie automatisch |
| `familie` | Quellen einer Familie zuordnen (Vorschlag) | Kennungen, Textabgleich | wiederholbar |
| `pfad_beenden` | Aufgabe als ausgeschöpft vermerken | Sättigungsregel (8.4) | wiederholbar |
| `vormerken` | Thema außerhalb des Auftrags vormerken | keine weitere Recherche dazu | wiederholbar |
| `aenderung_vorschlagen` | Änderungsvorschlag anlegen | blockierend → Halt; sonst Prüfkorb | wiederholbar |
| `stand` | Stände berechnen, Prüfkorb füllen | deterministisch | wiederholbar |

---

## 5. Menschliche Freigabepunkte und Prüfkorb

### 5.1 Freigabepunkte

Jede Freigabe ist ein Eintrag mit Person, Zeit, Version und Inhaltsprüfsumme. Die Ablaufsteuerung prüft
vor jeder Aktion, ob die Freigabe, auf die sie sich stützt, noch die geltende ist. Die Speicherfunktionen
für Freigaben verlangen eine Person als Bearbeiterin und werden nur von Formular- und Kommandozeilen-
Handlern aufgerufen, nie aus der Ablaufsteuerung. Bis Schritt E erteilt die Bedienerin alle Freigaben;
danach eine Rolle, die sie erteilen darf (Entscheidung F9).

| # | Freigabe | legt fest | erlaubt | wird ungültig durch |
| --- | --- | --- | --- | --- |
| P1 | Vereinbarung bestätigen | Felder 4.4 | Konzepterstellung | neue Vereinbarungsversion; Löschung ihres Inhalts |
| P2 | Konzept freigeben | Fragen, Aufgaben, Außenfreigabe, Quellen, Kriterien, Budgets, Gliederung | automatisierte Recherche in diesem Rahmen | neue Version; Löschung ihres Inhalts; Schutzstufe, die einen freigegebenen Weg ausschließt |
| P3 | Änderung freigeben | neue Konzeptversion (Erweiterung, Budget, Quellen, Fragen, Außenfreigabe) | Fortsetzung unter der neuen Version | wie P2 |
| P4 | Entscheidung bei Halt | fortsetzen, ändern (→ P3), abschließen (→ P5), abbrechen | – | – |
| P5 | inhaltlicher Abschluss je Frage und Projekt | Ergebnis mit Begründung, offene Grenzen | Übergang zum Schreiben | Wiederaufnahme ist ein neues Konzept |

Weiter gelten unverändert: Prüfvermerk je Aussage und Belegstand, Passagenprüfung, Freigabe einer
Artikelversion, Export mit Vorprüfung, Veröffentlichung (Schritt F), Opt-ins für externe KI (ADR-039,
ADR-072). **Kein Freigabepunkt und kein automatischer Abschluss ersetzt eine Aussageprüfung.** Eine
technisch abgeschlossene Frage macht keine Aussage verwendbar.

**Prüfung der Forschungsfrage (P1):** feste Prüffragen (Ist ein Nein als Antwort möglich? Ist die
Gegenposition benannt? Setzt die Formulierung ein Ergebnis voraus?) und gekennzeichnete Hinweise des
Assistenten. Entscheiden tut die Person.

**Technischer Ausschluss vor P2:** (1) Werkzeuge je Zustand im Code; im Gespräch und bei der
Konzepterstellung nur Lesewerkzeuge über den Bereich. (2) Die Ablaufsteuerung startet nur mit einer
freigegebenen Konzeptversion, deren Prüfsumme zum Inhalt passt. (3) Jeder Netzzugriff braucht eine
Entscheidung von `authorize(Quellzugriff)`, und für den Planer verlangt diese eine gültige Außenfreigabe;
der `Fetcher` sendet ohne diese Entscheidung nichts (ADR-075).

### 5.2 Prüfkorb statt Unterbrechung

Was eine Person entscheiden muss, sammelt die Recherche im **Prüfkorb**, ohne anzuhalten:

- Aussagen der Herkunft Modell, die geprüft werden müssen: sinngemäße Wiedergaben, Zusammenfassungen,
  Interpretationen, quellenübergreifende Analysen, Folgerungen. Wörtliche Aussagen im Systemwortlaut mit
  technisch verifiziertem Zitat kommen nicht in den Prüfkorb (Grundsatz 8), außer bei einem aktiven
  widersprechenden Beleg.
- mögliche Widersprüche (`contradicts`-Vorschläge);
- vermutete inhaltliche Abhängigkeiten (8.2);
- Quellenbewertungen nur in den Fällen aus 8.8 (tragende Quellen, entscheidende Qualitätsprobleme,
  strittige Bewertungen, relevante Unsicherheiten), nicht jede einzelne Bewertung;
- nicht ausgeführte Aufgaben, besonders Gegenbelegsuchen (8.4);
- nicht blockierende Änderungsvorschläge und Vormerkungen;
- Aktionen im Zustand „Abrechnung ungeklärt“ (7.1);
- Kandidaten, die nur eine Person beschaffen kann (nicht zugänglich);
- technisch abgeschlossene Fragen, die auf eine inhaltliche Entscheidung warten.

Der Prüfkorb ist eine Ansicht über `review_items` und die bestehenden „offenen Prüfungen“; Aussagen
werden in der bestehenden Prüfansicht geprüft, mit Originalpassage, Kontext, Dokumenttitel, Seite und
Zugang zu Textfassung und Original unmittelbar daneben. Eine Prüfentscheidung im Korb ist ein normaler
Prüfvermerk.

Ungeprüfte Modellaussagen darf die Recherche als **Hinweis** zur Steuerung nutzen (etwa: diese Teilfrage
hat schon Vorschläge, jene keine). Sie zählen nie als Beleg einer Antwort und erscheinen in Fortschritt
und Abschluss immer als „ungeprüft“.

### 5.3 Wann die gesamte Recherche anhält

Nur in diesen Fällen (Haltegründe):

1. **notwendige Auftragsänderung:** ein Änderungsvorschlag, ohne den keine weitere Aufgabe sinnvoll
   ausführbar ist (blockierend);
2. **nicht auflösbares Hindernis:** geltende Freigabe ungültig (neue Version, Löschung), Schutzstufe
   schließt einen freigegebenen Weg aus, alle Connectoren einer Muss-Frage dauerhaft nicht erreichbar,
   wiederholte Fehler über einer Schwelle im Konzept, Speichergrenze;
3. **Gesamtbudget des Projekts, des Bereichs oder der Installation erschöpft** (7.3);
4. **Laufzeitfrist** erreicht;
5. **ausdrücklicher Haltewunsch** oder Abbruch.

Nicht angehalten wird bei: erfüllten Kriterien einer Frage (auch einer Muss-Frage), erschöpftem
Fragenbudget (nur diese Frage endet), Fehler einer einzelnen Quelle, nicht blockierenden
Änderungsvorschlägen, vollem Prüfkorb. Die Recherche arbeitet dann an den übrigen Fragen weiter.

### 5.4 Fall und Dokumentrolle (F1)

Ein Fall je Projekt, beim Anlegen erzeugt. Importierte Dokumente werden Mitglieder mit Fundweg „Recherche“
und dem Status „Vorschlag“; die Bestätigung eines Mitglieds ist keine Aussageprüfung. Für allgemeine
Quellen genügt zunächst die Rolle `hint`. Eine allgemeine Rolle kommt nur, wenn ein Schritt sie fachlich
braucht (etwa wenn Vergleiche oder Abdeckungsberichte Hinweise und Rechercheergebnisse unterscheiden
müssen); ihr Name darf nicht „Quelle“ sein, weil das Wort in `CONTEXT.md` die Herkunft meint.

---

## 6. Durchgehende, begrenzte, adaptive Recherche

### 6.1 Ablaufsteuerung ohne Agenten-Framework

Eine deterministische Schleife in `Research`; das Modell ist ein Werkzeug in ihr:

```
erwirb die Ausführungssperre des Projekts (7.2)
bestandsaufnahme, falls für die geltende Konzeptversion noch nicht erfolgt (6.5)
solange keine Haltebedingung (5.3) gilt und offene Fragen bestehen:
    prüfe Freigabe (Version, Prüfsumme), Schutzstufe, Haltewunsch, Sperre
    wähle die nächste Frage und Aufgabe (Priorität, Stand, Lücken)        deterministisch
    optional: hole einen Vorschlag des Modells (Schema, nur passender Kontext)
    prüfe den Vorschlag gegen Aktionsliste, Konzept, Außenfreigabe       deterministisch
    reserviere Budget auf allen Ebenen; führe aus; protokolliere; rechne ab
    berechne Stände, fülle den Prüfkorb
gib die Sperre frei
```

Gründe gegen ein Framework: Grenzen müssen außerhalb des Modells liegen; ein Framework brächte eigene
Zustands-, Werkzeug- und Speicherkonzepte neben `ScopeContext`, `authorize` und dem Wissensspeicher; die
Aktionsliste ist klein. Ohne Modell läuft dieselbe Schleife mit den Begriffen der Außenfreigabe; das ist
keine Zwischenlösung, sondern der dauerhafte Weg für vertrauliche Projekte (12.2).

Aufruf über Kommandozeile (`open-intelligence research run PROJEKT`) oder Redaktion, beide über dieselbe
Funktion. In der Redaktion läuft sie als Hintergrundauftrag, dessen Zustand im Speicher steht; die
Fortschrittsseite liest ihn von dort.

### 6.2 Durchgehende Bearbeitung

Die Schleife bearbeitet alle freigegebenen Fragen nacheinander und verschränkt nach Priorität. Eine
Frage, deren Recherche technisch abgeschlossen ist, bleibt liegen; die Schleife wechselt zur nächsten.
„kann“-Fragen kommen an die Reihe, wenn alle „muss“- und „soll“-Fragen technisch abgeschlossen oder
blockiert sind oder ihr Budget es zulässt. Das Projekt hält nur aus den Gründen in 5.3.

### 6.3 Was die KI im Rahmen selbst darf

Ohne neue Freigabe, sofern die Aufgabe es nicht enger fasst:

- Anfragen aus der Außenfreigabe bilden; in **offenen** Projekten zusätzlich Abwandlungen, die nur aus dem
  Außenkontext (12.2) entstehen;
- Filter innerhalb der freigegebenen Parameter wählen;
- Referenzen bis zur Tiefe der Aufgabe verfolgen, wenn Folgezugriffe freigegeben sind;
- andere freigegebene Connectoren derselben Aufgabe nutzen;
- Reihenfolge innerhalb einer Priorität ändern, ergiebige Pfade vorziehen, ausgeschöpfte beenden;
- Widersprüchen mit einer Gegenbelegsuche zu einer bestehenden Frage nachgehen.

Nur als Änderungsvorschlag (P3): Erkenntnisziel, Abgrenzung, Fragen, Format, Umfang, Budget,
Connectoren, **Außenfreigabe**, Berechtigungen, Regeln für externe KI. Themen außerhalb des Auftrags
werden vorgemerkt.

### 6.4 Rolle des Modells in den Schritten

| Schritt | Deterministisch | Modell (Vorschlag) |
| --- | --- | --- |
| 1 Suche | Aufruf, Filter, Speichern der Antwort | Auswahl und, nur in offenen Projekten, Abwandlung von Begriffen aus dem Außenkontext |
| 2 eigene Wissensbasis | Bestandsaufnahme (6.5) | Formulierung interner Suchen |
| 3 Duplikate | Kennung, SHA-256, Textabgleich, Fassungsbeziehungen der Quelle | Familienvorschlag mit Begründung |
| 4 Relevanz | Abgrenzungsfilter | Relevanzvorschlag aus Metadaten und Auszug |
| 5 Priorisierung | Priorität, Lücken, Quellenart | Einschätzung des Erkenntnisgewinns |
| 6 Import | `collect`, Quellbedingungen | – |
| 7 Analyse | Analysevermerk, Abschnittswahl über interne Suche, Obergrenze je Dokument | Aussagenvorschläge zu *einer* Frage mit Zeilenbelegen |
| 8 Extraktion | Speichern als Aussage der Herkunft Modell, nie bestätigt | – |
| 9 Zitatprüfung | `source_text` / `evidence` | – |
| 10 Widersprüche, Lücken | Kriterien je Frage | Widerspruchshinweis |
| 11 Nachrecherche | neue Aktion in bestehender Aufgabe | Vorschlag |
| 12 Fortschritt | Stände, Prüfkorb | gekennzeichnete Zusammenfassung |

Die KI erzeugt Aussagenvorschläge nur aus der Analyse eines Dokuments zu einer Frage. Es gibt keine
Aktion, die Aussagen erzeugt, um ein Kriterium zu erfüllen; Kriterien enthalten keine Mindestzahl von
Aussagen als Abschlussbedingung (8.3).

### 6.5 Zuerst die eigene Wissensbasis

Die Recherche beginnt immer mit der **Bestandsaufnahme**, schon bei der Konzepterstellung und erneut zu
Beginn jeder Konzeptversion:

- **Vorhandenes ermitteln:** Originale, verwendbare Aussagen und Wissenseinträge zur Frage im Bereich, im
  öffentlichen Bereich und, nur mit gültiger Recherchefreigabe (C1.4), lesend in weiteren Bereichen;
  Entscheidungen früherer Projekte zu gleichen Teilfragen; frühere Exporte.
- **Veraltetes erkennen:** Aussagen „erneut zu prüfen“ oder „strittig“; Belege auf zurückgezogenen oder
  gesperrten Quellen; Originale, zu denen eine neuere Fassung gespeichert ist; Quellen außerhalb der
  vereinbarten Zeit; Quellen mit gemeldeter Korrektur oder Rücknahme, nach Angaben des Anbieters und bei
  Bedarf weiterer vertrauenswürdiger Metadatenquellen, die als Connector geprüft sind (V4).
- **Lücken bestimmen:** Teilfragen, Perspektiven und Gegenpositionen ohne verwendbare Aussage; nur
  veraltete Grundlage; nur eine Quellenfamilie.
- **Ausrichten:** Aufgaben zielen auf diese Lücken. Eine Teilfrage, die schon beantwortet ist, bekommt
  keine Aufgabe, nur eine Prüfung auf Aktualität.
- **Nicht doppelt analysieren:** Nur ein Analysevermerk mit Status **erfolgreich und vollständig** für
  dasselbe Original (SHA-256, Textfassung), dieselbe Frage und dieselbe Verfahrensversion verhindert eine
  erneute Analyse; die Aussagen daraus werden zugeordnet. Ein **unvollständiger** Vermerk (Abschnitte
  ausgelassen, Budget- oder Zeitgrenze, Textfassung nur teilweise lesbar) führt zur Nachanalyse der
  fehlenden Abschnitte; ein **fehlgeschlagener** verhindert nichts. Eine neue Analyse auch bei neuer
  Textfassung, neuer Frage oder neuem Verfahren. Gleiches gilt für Bewertungseinträge (8.8).
- **Schutz gilt auch hier:** Gesperrtes und Verborgenes wird nicht gefunden; aus fremden Bereichen wird
  nichts kopiert, nur über die Recherchefreigabe gelesen und mit Herkunft angezeigt; eine Übernahme ist
  die Wissensübernahme aus C2.
- **Erhalt:** Recherchiertes, aber für die Publikation nicht benötigtes Wissen bleibt als Aussage,
  Original oder Vormerkung im Bereich und ist für spätere Projekte auffindbar.

### 6.6 Recherchekontext

- **Maßgeblich** sind die gespeicherten Objekte; ein Modellwechsel verliert nichts.
- **Kontextpaket je Aufruf** über `research_context(projekt, zweck)`, mit Größengrenzen; die Liste der
  Stücke (`uid`) wird als `inputs` des Modelllaufs gespeichert.
- **Zwei getrennte Kontexte** (12.2): der *innere Kontext* (Vereinbarung, Konzept, Notizen, Gespräch,
  interne Originale, Kandidatenmetadaten, Aussagen) für Analyse, Relevanz und Gespräch; der
  *Außenkontext* (nur Außenfreigabe und öffentlich abgerufene Metadaten) für alles, was eine Anfrage
  nach außen formt.
- Zusammenfassungen eines Modells sind Vorschläge; eine Gesprächsnotiz wird erst durch die Person
  maßgeblich.

---

## 7. Budgets, Parallelität und Wiederanlauf

### 7.1 Aktionszustände

```
reserviert ──► gestartet ──► abgeschlossen
                        └──► fehlgeschlagen (sicher nicht abgerechnet)
                        └──► Abrechnung ungeklärt
reserviert ──► verworfen (nicht gestartet, Reservierung frei)
```

| Zustand | Bedeutung | Budget |
| --- | --- | --- |
| reserviert | Budget gebunden, nichts gesendet | volle Reservierung zählt als verbraucht |
| gestartet | Anfrage kann gesendet sein | volle Reservierung zählt |
| abgeschlossen | Ergebnis gespeichert, tatsächlicher Verbrauch bekannt | tatsächlicher Verbrauch |
| fehlgeschlagen | Fehler vor dem Senden oder vom Anbieter als nicht abgerechnet gemeldet | 0 bzw. gemeldeter Verbrauch |
| Abrechnung ungeklärt | gestartet, aber Ergebnis und Verbrauch unbekannt (Absturz, Zeitüberschreitung nach dem Senden, abgebrochene Verbindung) | volle Reservierung zählt, bis eine Person sie klärt |
| verworfen | nie gestartet | 0 |

Jeder Übergang ist ein eigener Eintrag; „gestartet“ wird **vor** dem Senden geschrieben. Verfügbares
Budget = Grenze − abgeschlossen − ungeklärt − offene Reservierungen (reserviert, gestartet). Offene
Reservierungen werden so konservativ wie möglich gezählt.

### 7.2 Wiederanlauf und Ausführungssperre

- **Eine Ausführung je Projekt.** Maßgeblich ist eine **Dateisperre des Betriebssystems** (exklusiv, je
  Projekt, im Bereichsverzeichnis, wie `deletion_lock`). Der ausführende Prozess hält sie während des
  ganzen Laufs, auch während einer laufenden Aktion. Das Betriebssystem gibt sie frei, wenn der Prozess
  endet, auch bei einem Absturz. Ein zweiter Prozess (Kommandozeile oder Redaktion) bekommt sie nicht und
  wird abgewiesen.
- **Die Lease ist nur Anzeige und Lebenszeichen.** Halter, Beginn und letztes Lebenszeichen stehen im
  Projekt, damit Redaktion und Kommandozeile zeigen können, wer läuft. Eine abgelaufene Lease gibt
  **keine** Berechtigung, die Ausführung zu übernehmen: Übernehmen darf nur, wer die Dateisperre erwirbt.
  Ist die Lease abgelaufen, die Dateisperre aber noch gehalten, gilt das Projekt als „reagiert nicht“; die
  Person kann den Prozess beenden, danach ist die Sperre frei.
- **Wiederanlauf** beginnt erst, wenn die Dateisperre erworben ist; damit ist sicher, dass kein anderer
  Prozess mehr eine Aktion ausführt. Dann werden alle Aktionen „gestartet“ zu „Abrechnung ungeklärt“, alle
  „reserviert“ zu „verworfen“, und das Projekt läuft weiter.
- **Grenze:** Dateisperren gelten nur auf lokalen Dateisystemen zuverlässig. Für Netzlaufwerke und den
  Serverbetrieb (Schritt D) braucht es eine Sperre im Datenbanksystem; bis dahin verweigert der Planer den
  Start, wenn der Bereich nicht auf einem lokalen Dateisystem liegt.
- **Wiederholung:** Aktionen ohne Wirkung nach außen (`bestand`, `pruefung`, `stand`, lokale Analyse)
  werden neu ausgeführt. **Externe Modellaufrufe werden nie automatisch wiederholt**; sie kommen in den
  Prüfkorb (wiederholen, verwerfen, Verbrauch eintragen). Connector-Anfragen werden nur wiederholt, wenn
  der Katalog sie als kostenfrei und wiederholbar führt; sonst wie Modellaufrufe. Ein wiederholter
  Import speichert gleiche Bytes nicht zweimal (`collect`).
- **Keine doppelte Abrechnung:** Eine Wiederholung ist eine neue Aktion mit eigener Reservierung und
  Verweis auf die ungeklärte; die ungeklärte bleibt mit ihrer Reservierung stehen, bis sie geklärt ist.

### 7.3 Grenzen auf drei Ebenen (F8)

| Ebene | wo | wer setzt | Regel |
| --- | --- | --- | --- |
| Installation | Konfiguration der Bedienerin, je Zeitraum (etwa Monat) | Bedienerin | Höchstwerte; Verbrauchsbuch der Installation |
| Arbeitsbereich | Bereichsmanifest | Bedienerin | nur gleich oder enger als die Installation |
| Projekt | Konzept (Gesamtwerte) und Fragenbudgets | Person mit P2/P3 | nur gleich oder enger als der Bereich; Validierung vor P2 |

- Eine Reservierung prüft alle drei Ebenen; fehlt eine Angabe oder ist sie unlesbar, wird verweigert.
  Wie das über zwei Speicher ausfallsicher geschieht, steht in 7.4.
- **Konzeptwechsel setzt nichts zurück:** Projektbudgets sind Gesamtwerte über alle Versionen; eine neue
  Version kann den Gesamtwert erhöhen (P3), der bisherige Verbrauch bleibt angerechnet.
- **Mehrere Projekte** (F12) teilen Bereichs- und Installationsgrenzen und die Ratenlimits je Connector.
- Dimensionen: externe KI-Kosten, **Connector-Kosten** (laut Katalog; unbekannte Kosten bei einer
  kostenpflichtigen Quelle → verweigert), Token, Modellaufrufe lokal und extern, lokale Rechenzeit,
  Connector-Anfragen, Importe und Bytes, analysierte Dokumente, Laufzeit.
- Ohne bekannten Preis kein externer Modellaufruf unter einem Kostenbudget. Die Schätzung nimmt den
  ungünstigsten Fall (Eingabetoken plus `max_output_tokens`).
- Budgetbedingte Reduktion (weniger Tiefe) steht im Protokoll und im Abschluss (ADR-015).

### 7.4 Verbrauchsbuch der Installation

Für die Installationsgrenze braucht es eine Summe über Bereiche. Das Verbrauchsbuch der Installation
enthält nur Beträge, Zeitraum, eine **inhaltsfreie technische Bereichskennung**, Projekt-`uid` und
Aktions-`uid`; **keinen Inhalt** (keine Anfragen, Titel, Begriffe, Namen). Es liegt im Datenverzeichnis der
Installation und wird unter einer eigenen Dateisperre geschrieben (Entscheidung V3). Mit Schritt E erhält
jeder Mandant ein eigenes Buch; die Installationsgrenze bleibt durchsetzbar, weil die Bedienerin die
Summen der Mandantenbücher ohne deren Inhalt prüft.

**Ausfallsichere Reservierung über drei Ebenen.** Bereichs- und Projektgrenze liegen in derselben
Datenbank des Bereichs und werden in **einer** Transaktion geprüft und reserviert. Das Verbrauchsbuch der
Installation ist ein anderer Speicher; eine gemeinsame Transaktion gibt es nicht. Deshalb gilt eine feste
Reihenfolge, die bei jedem Ausfall **zu viel, nie zu wenig** anrechnet:

1. Unter der Sperre des Verbrauchsbuchs: Installationsgrenze prüfen und eine Reservierung mit Aktions-`uid`
   eintragen.
2. In der Transaktion des Bereichs: Bereichs- und Projektgrenze prüfen, Aktion „reserviert“ schreiben.
   Scheitert das, wird die Reservierung aus Schritt 1 wieder ausgetragen.
3. Abrechnung in umgekehrter Folge: erst die Aktion im Bereich (abgeschlossen, fehlgeschlagen,
   ungeklärt), dann der Eintrag im Verbrauchsbuch.

Bricht der Ablauf zwischen den Schritten ab, steht im Verbrauchsbuch eine Reservierung ohne passende
Aktion oder ohne Abrechnung; sie zählt weiter voll. Beim nächsten Start gleicht die Ausführung unter beiden
Sperren ab: Eine Installationsreservierung wird nur freigegeben oder abgerechnet, wenn der Bereich die
zugehörige Aktion als verworfen, fehlgeschlagen oder abgeschlossen ausweist, oder wenn sicher ist, dass
sie dort nie angelegt wurde. Ungeklärte Abrechnungen bleiben voll angerechnet (V5).

### 7.5 Zeitlimits, Abbruch, Schutzverschärfung

- **Zeitlimits:** je Netzzugriff die Grenzen des `Fetcher`; je Modellaufruf `ModelConfig.timeout`; je
  Aktion eine Höchstdauer im Konzept; je Projekt eine Frist. Eine überschrittene Aktion nach dem Senden
  wird „Abrechnung ungeklärt“.
- **Haltewunsch:** wird zwischen Aktionen gelesen; die laufende Aktion endet regulär oder mit ihrem
  Zeitlimit; keine neue beginnt. **Abbruch** wirkt ebenso, setzt das Projekt aber auf „abgebrochen“.
- **Schutzverschärfung** (etwa auf `keine_externe_ki` oder `rein_lokal`), Sperrung oder Löschung während
  des Laufs:
  - jede *folgende* Aktion fragt `authorize` neu und wird verweigert; das Projekt hält an (Hindernis);
  - eine *laufende* externe Anfrage lässt sich nicht zurückholen: das Protokoll vermerkt, dass sie vor
    der Verschärfung gesendet wurde;
  - ihr Ergebnis wird nur gespeichert, wenn die heutige Regel es zulässt: das Ergebnis eines externen
    Modelllaufs wird nach der bestehenden Prüfung beim Speichern verworfen (`knowledge`, #147); eine
    abgerufene öffentliche Antwort darf als Original gespeichert werden (Weg nach innen), wird aber für
    keinen weiteren Weg nach außen verwendet.

---

## 8. Qualität und Abschluss einer Forschungsfrage

### 8.1 Grundsatz

Zahlen von Aussagen und Quellen sind **Hilfsindikatoren**, keine Beweise für ausreichende Erkenntnis.
Sie stehen in der Ansicht, aber keine Mindestzahl schließt eine Frage ab, und keine Mindestzahl veranlasst
die KI, Aussagen zu erzeugen.

**Quellenqualität ist bezogen, nicht pauschal.** Die Qualität einer Quelle wird nicht allgemein bewertet,
sondern in Bezug auf ihren Quellentyp, die Forschungsfrage und die konkrete Aussage, für die sie als Beleg
dienen soll. Drei Ebenen werden getrennt:

| Ebene | Gegenstand | wo |
| --- | --- | --- |
| 1 Dokument | Merkmale und Qualität eines einzelnen Dokuments in seiner Fassung, nach dem Profil seines Quellentyps | 8.7, 8.8 |
| 2 Belegeignung | Eignung eines Dokuments, genauer einer Belegstelle, für eine bestimmte Aussage | 8.8 |
| 3 Erkenntnisgrundlage | Qualität der gesamten Grundlage einer Forschungsfrage | 8.2–8.6 (Kriterien je Frage) |

Ebene 3 stützt sich auf die Ebenen 1 und 2, ersetzt sie aber nicht, und keine Ebene bestätigt eine
Aussage.

### 8.2 Herkunft und Abhängigkeit von Quellen (F11)

Die Maschine macht sichtbar, woher Quellen stammen und wie sie zusammenhängen; ob sie inhaltlich
unabhängig sind, beurteilt die Redaktion.

Drei Arten von Beziehung werden getrennt geführt, weil sie verschieden sicher sind:

| Art | Grundlage | Ermittlung | Wirkung |
| --- | --- | --- | --- |
| **technisches Duplikat** | gleiche Bytes (SHA-256) oder gleiche eindeutige Kennung (DOI, CELEX, ISBN derselben Ausgabe) | deterministisch | dieselbe Quelle; zählt einmal |
| **Fassungsbeziehung** | Angabe der Quelle (Vorabdruck und Veröffentlichung, Korrektur, Übersetzung, neue Fassung) oder nahezu vollständig geteilter Wortlaut (`documents/reuse.py`) | deterministisch aus Anbieterangaben und Textabgleich | eine Quellenfamilie; Fassungen und Übersetzungen zählen nicht als Bestätigung |
| **vermutete inhaltliche Abhängigkeit** | teilweise geteilter Wortlaut (Pressemitteilung und Artikel, Übernahme), gemeinsame zitierte Primärquelle, Modellvorschlag | Vorschlag mit Grund | erst nach Bestätigung durch die Person eine Familie; bis dahin als Hinweis sichtbar |

- **Gleiche Verfasser oder Herausgeber allein begründen keine Familie.** Sie werden als Merkmal „gemeinsame
  Urheberschaft“ angezeigt, weil sie für die Beurteilung der Unabhängigkeit wichtig sein können, ohne
  Quellen zusammenzufassen.
- Die Person bestätigt oder trennt Familien und Abhängigkeiten.

### 8.3 Qualitätskriterien je Frage

Jedes Kriterium hat **maschinelle Signale** (mit den zugrunde liegenden Objekten) und eine **Beurteilung
durch die Person**. Die Ansicht zeigt je Kriterium: Signale, Stand (erfüllt, nicht erfüllt, offen, von der
Person zu beurteilen) und, falls vorhanden, die Beurteilung. Keine Prozentwerte, kein Gesamtwert.

| Kriterium | maschinelle Signale | Beurteilung der Person |
| --- | --- | --- |
| Abdeckung | Teilfragen, Perspektiven und Gegenpositionen aus der Vereinbarung mit und ohne zugeordnete Aussagen; Zahl der Quellenfamilien je Perspektive | Ist die Frage in ihren vereinbarten Teilen erfasst? |
| Herkunft | Familien, vermutete Abhängigkeiten, gemeinsame Urheberschaft, Selbstangaben (Register) | Beruht die Antwort auf voneinander unabhängigen Grundlagen? |
| Aktualität | Datum der Quellen gegen die vereinbarte Zeit; neuere Fassungen; gemeldete Korrekturen oder Rücknahmen; veraltete Aussagen (6.5) | Ist der Stand aktuell genug? |
| methodische Qualität | Dokument- und Belegbewertungen (Ebenen 1 und 2) der tragenden Quellen gegen die Qualitätsanforderungen des Konzepts; unbekannte Kriterien | Trägt die Methode die Aussage? |
| Widersprüche | offene und entschiedene Widersprüche, „strittig“ | Sind Widersprüche aufgelöst oder offen benannt? |
| Gegenpositionen | Ergebnis jeder Gegenbelegsuche (8.5) | Ist die Gegenposition angemessen berücksichtigt? |
| Erkenntnisgewinn | neue Familien und neue geprüfte Aussagen der letzten Aktionen; Sättigung (8.4) | Lässt weitere Recherche Relevantes erwarten? |
| Belegstand | Zahl geprüfter und ungeprüfter Aussagen der Frage, offene „weitere Recherche“ | – (folgt aus den Prüfvermerken) |
| Recherchegrenzen | nicht zugängliche Kandidaten, nicht angebundene oder ausgeschlossene Quellen, Sprachen, Zeitraum, Budgetreduktion | Sind die Grenzen tragbar und benannt? |

### 8.4 Technischer Abschluss einer Frage

Die Recherche einer Frage ist technisch abgeschlossen, wenn eine dieser Bedingungen gilt:

- alle Aufgaben der Frage sind erledigt oder ausgeschöpft;
- **Sättigung:** die letzten *k* Suchen der Aufgaben der Frage brachten keine neue Quellenfamilie und
  keinen neuen ausgewählten Kandidaten (*k* im Konzept);
- das Fragenbudget ist erreicht (dann mit diesem Haltegrund).

Sättigung gilt **je Aufgabe**, nie für Aufgaben, die noch nicht liefen. Eine im Konzept verlangte
Gegenbelegsuche wird durch Sättigung anderer Aufgaben nie übersprungen: Sie ist ausgeführt, oder sie steht
ausdrücklich als **nicht ausgeführt** mit Grund (Budget, Zugang, Schutzstufe, Hindernis). Dasselbe gilt
für jede andere nicht ausgeführte Aufgabe. Nicht ausgeführte Aufgaben erscheinen in Fortschritt,
Prüfkorb und Abschlussbericht als Recherchegrenze.

Danach steht die Frage im Prüfkorb zur inhaltlichen Entscheidung. Der Abschlussvorschlag einer Frage hält
das Projekt nicht an (5.3).

### 8.5 Gegenbelegsuche

Drei Ergebnisse werden unterschieden und nie gleichgesetzt:

- **Gegenbelege gefunden:** zugeordnete Aussagen der Art Gegenposition, zu prüfen;
- **keine Gegenbelege gefunden:** mit Angabe, wo und wie gesucht wurde (Connectoren, Anfragen,
  Zeitraum, nicht zugängliche Kandidaten). Das ist eine Grenze der Recherche, keine Widerlegung;
- **Gegenposition widerlegt:** nur als von der Person bestätigte Aussage mit eigenem Beleg.

### 8.6 Inhaltlicher Abschluss (P5) und Abschlussbericht

Die Person entscheidet je Frage (beantwortet, teilweise beantwortet, nicht abschließend beantwortbar) und
für das Projekt. Der Abschlussbericht nennt getrennt: Haltegrund, Ergebnis je Frage, verwendete
Quellenfamilien, offene Prüfungen (bewusst offen gelassen), Widersprüche, Gegenbelegsuchen mit Ergebnis,
nicht zugängliche oder nicht angebundene Quellen, Budgetreduktionen, verbleibende Unsicherheiten. Ein
Projekt kann mit offenen Prüfungen abgeschlossen werden; diese Aussagen bleiben unverwendbar. Nicht
ausgeführte Aufgaben, besonders Gegenbelegsuchen, stehen mit Grund im Bericht.

### 8.7 Bewertungsprofile

Ein **Bewertungsprofil** ist ein kleines, versioniertes Datenschema (eine Datei je Profil im Repository,
keine Logik): Kennung, Version, Quellentypen, Kriterien. Ein typspezifisches Profil ergänzt das
allgemeine; es ersetzt es nicht. Eine Änderung ist eine neue Version; jede Bewertung nennt Profil,
Version und Kriterium. Das Konzept nennt die Profile und Qualitätsanforderungen, die für eine Frage gelten
(etwa: für Wirkungsaussagen nur Studien mit beschriebenem Design); diese Anforderungen werden mit P2
freigegeben.

Je **Kriterium**: Schlüssel; Prüffrage; Ebene (Dokument, Belegeignung oder beides); zulässige Methoden
(technisch, KI, Person); Ergebniswerte als benannte Kategorien (kein Zahlenwert), immer einschließlich
**unbekannt** und **nicht anwendbar**; technische Signalquellen (Metadatenfelder, Anbieterangaben);
Hinweis auf eine Referenz, falls das Kriterium sich an einem etablierten Verfahren orientiert.

**Allgemeines Profil** (alle Quellentypen):

| Kriterium | Ebene | typische Methode |
| --- | --- | --- |
| Herkunft, Identität, Provenienz (Verfasser, Herausgeber, Kennung, Abrufweg, SHA-256) | Dokument | technisch |
| Aktualität, Fassung, Korrekturen, Rücknahmen | Dokument | technisch (Anbieterangaben, weitere vertrauenswürdige Metadatenquellen) |
| Relevanz zur konkreten Forschungsfrage | Dokument je Frage | KI-Vorschlag, Person |
| Primär- oder Sekundärquelle (für diese Aussage) | Belegeignung | KI-Vorschlag, Person |
| methodische Qualität | Dokument | Profil des Quellentyps |
| Finanzierung, Auftraggeber, dokumentierte Interessenkonflikte | Dokument | technisch, wo Metadaten es angeben; sonst KI mit Belegstelle |
| Unabhängigkeit und Abhängigkeit von anderen Quellen | Dokument | technisch (8.2), Vorschlag |
| Nachprüfbarkeit von Daten und Belegen | Dokument | KI mit Belegstelle, Person |
| Aussagekraft für die konkrete Behauptung | Belegeignung | KI-Vorschlag, Person |
| verbleibende Unsicherheiten und Einschränkungen | beide | KI mit Belegstelle, Person |

**Typspezifische Profile** (zusätzliche Kriterien):

| Profil | Kriterien |
| --- | --- |
| wissenschaftliche Studien und Übersichtsarbeiten | Studiendesign, Stichprobe, Statistik, Verzerrungsrisiken, Kausalität, Übertragbarkeit, Begutachtung, Finanzierung |
| Gesetze, Gerichtsentscheidungen, parlamentarische Dokumente | Rechtsstatus, Gültigkeit, Fassung, Verfahrensstand, zuständige Institution |
| Statistiken und Wirtschaftsdaten | Erhebungsmethode, Bezugsgrößen, Definitionen, Zeitraum, Vergleichbarkeit, Revisionen |
| Unternehmensberichte, Lobbyregister, Stellungnahmen | Selbstangabe, Interessen, Auftraggeber, Berichtspflichten, überprüfbare Tatsachen |
| journalistische Veröffentlichungen | Originalrecherche, Quellenlage, Trennung von Nachricht und Meinung, unabhängige Bestätigung, Korrekturen |
| Bücher und historische Quellen | Autor, Fachkompetenz, Edition, historischer Kontext, Quellenapparat, neuerer Forschungsstand |

**Orientierung an etablierten Verfahren.** Für Studien orientieren sich die Kriterien, soweit sinnvoll, an
den Grundsätzen von **GRADE** (Vertrauen in eine Evidenzgrundlage, etwa nach Verzerrungsrisiko,
Inkonsistenz, Indirektheit, Unpräzision, Publikationsverzerrung; passt vor allem zu Ebene 3) und an
den Werkzeugen und Handbüchern von **Cochrane** zum Verzerrungsrisiko einzelner Studien (Ebene 1). Diese
Zuordnung beruht auf allgemeinem Wissen und ist **vor einer verbindlichen Übernahme an den Originalquellen
zu prüfen**, einschließlich Lizenz und Zitierweise. Die Profile setzen diese Verfahren weder vollständig um
noch sind sie ihnen gleichwertig; eine Bewertung nach einem Profil darf nicht als GRADE- oder
Cochrane-Bewertung bezeichnet werden.

**Schrittweise.** Es werden nicht alle Profile vorab gebaut. Zuerst das allgemeine Profil und die Profile
der tatsächlich verwendeten Quellen: parlamentarische Dokumente und Lobbyregister/Stellungnahmen
(vorhandene Connectoren, R5), wissenschaftliche Studien mit OpenAlex und Crossref (R6/R7). Weitere Profile
erst, wenn ein Projekt solche Quellen nutzt.

### 8.8 Bewertungseintrag: technisch, KI, Person

Jede Bewertung ist ein **Bewertungseintrag** in einer einzigen Tabelle `source_assessments` des
Wissensspeichers. Er nennt:

- **Bezug:** Original (SHA-256) und Fassung beziehungsweise Textfassung; bei Ebene 1 je Frage oder
  fragenunabhängig; bei Ebene 2 zusätzlich Aussage und Beleg;
- Profil, Version und Kriterium;
- **Prüfmethode:** technisch, KI oder Person;
- Ergebnis (Kategorie des Kriteriums, auch „unbekannt“ oder „nicht anwendbar“) und Begründung;
- **Grundlage:** die verwendeten Metadatenfelder oder Originalpassagen; Passagen sind Belegstellen mit
  Zitatprüfung über `documents/source_text.py`; eine KI-Begründung mit nicht verifizierbarem Zitat ist als
  „Grundlage nicht belegt“ gekennzeichnet;
- verbleibende Unsicherheiten;
- bei KI-Bewertung den **Modelllauf**, bei Person die Bearbeiterin;
- Status: vorgeschlagen, bestätigt, abgelehnt, ersetzt.

**Regeln:**

- **Technisch vor KI:** Was aus Metadaten, Anbieterangaben, Kennungen, Textabgleich oder Registerfeldern
  ermittelbar ist, ermittelt die Maschine ohne Modell. Semantische Kriterien (Studiendesign aus dem Text,
  Aussagekraft, Unsicherheiten) schlägt die KI mit Begründung und Belegstelle vor.
- **Unbekannt statt erfunden:** Fehlt die Information, ist das Ergebnis „unbekannt“; passt das Kriterium
  nicht zum Quellentyp oder zur Aussage, „nicht anwendbar“.
- **Nicht belegte KI-Bewertungen wirken nicht:** Eine KI-Bewertung ohne überprüfbare Grundlage oder mit
  einem Zitat, das die Zitatprüfung nicht bestätigt, bleibt als **nicht belegter Vorschlag** mit Modelllauf
  nachvollziehbar, geht aber weder in Vorauswahl, Priorisierung noch Ablehnung ein. Für die Steuerung gilt
  das Kriterium dann als „unbekannt“.
- **Kein Gesamtwert:** keine Prozentwerte, keine Punktsumme, keine pauschale Note für eine Quelle. Das
  Schema hat dafür kein Feld.
- **Merkmale sind keine Wahrheitsbeweise:** Begutachtungsstatus, Bekanntheit des Herausgebers,
  Zitierhäufigkeit und institutionelle Herkunft werden als Merkmale erfasst, setzen aber nie automatisch
  ein Ergebnis zu methodischer Qualität oder inhaltlicher Richtigkeit.
- **Keine Bestätigung:** Eine Bewertung, auch eine bestätigte, macht keine Aussage verwendbar und ersetzt
  weder Prüfvermerk noch Passagenprüfung noch Freigabe.
- **Wiederverwendbare Merkmale und fragenbezogene Bewertungen sind getrennt:** Fragenunabhängige Einträge
  der Ebene 1 (Herkunft, Fassung, Rücknahme, Finanzierungsangabe, Studiendesign) gehören zum Original und
  sind in späteren Projekten des Bereichs wiederverwendbar. Relevanz, Verwendung und Belegeignung gehören
  zu Frage beziehungsweise Aussage.
- **Wiederverwendung ohne Doppelbewertung** nur, wenn Original und Fassung gleich sind, das Profil dieselbe
  Version hat, die Bewertung vollständig war und zeitabhängige Kriterien (Rücknahme, Korrektur, neuere
  Fassung) neu geprüft sind. Fragenbezogene Bewertungen werden für eine andere Frage nicht übernommen,
  nur als Hinweis gezeigt. Aus anderen Bereichen nur lesend mit Recherchefreigabe.
- **Prüfkorb nur für Wichtiges:** Nicht jede Bewertung wird einzeln bestätigt. In den Prüfkorb kommen
  Bewertungen zu **tragenden** Quellen, entscheidende Qualitätsprobleme (Rücknahme, schwerer Mangel einer
  tragenden Quelle), strittige Bewertungen (technisches Ergebnis und KI-Vorschlag widersprechen sich, oder
  zwei Bewertungen gleichen Bezugs) und relevante Unsicherheiten („unbekannt“ bei einem Kriterium, das
  das Konzept für tragende Verwendung verlangt).
- Schutz-, Budget-, Lösch- und Mandantenregeln gelten unverändert; Bewertungen liegen im Bereich ihres
  Originals, Begründungen und Passagen werden bei Löschung geleert (12.5).

### 8.9 Mehrstufige Quellenauswahl und vorgesehene Verwendung

Die Auswahl folgt den mit P2 freigegebenen Qualitätsanforderungen, in fünf Stufen; jede Stufe ist teurer als
die vorige und läuft nur für das, was die vorige übrig lässt:

| Stufe | Inhalt | Methode | Aktionen |
| --- | --- | --- | --- |
| 1 | technische Prüfung und Duplikaterkennung: Zugang, Nutzungsbedingungen, Sperrung, Duplikat, Fassung | deterministisch | `suche_extern`, `familie` |
| 2 | kostengünstige Vorauswahl nach Metadaten, Themenrelevanz und erwartetem Erkenntnisgewinn | **technische Grundlinie** (Begriffe, Felder, Quellentyp, Datum gegen Konzept); optional KI-Vorschlag | `relevanz`, `auswahl` |
| 3 | gezielte Bewertung ausgewählter Originaldokumente (Ebene 1) | technisch, dann KI nach Profil | `import`, `bewertung` |
| 4 | aussagebezogene Bewertung bei der Dokumentanalyse (Ebene 2) | KI mit Belegstelle, Person bei tragenden Aussagen | `analyse`, `bewertung` |
| 5 | quellenübergreifende Prüfung: Abhängigkeiten, Gegenpositionen, Lücken (Ebene 3) | deterministische Signale, Person | `familie`, `stand` |

Die technische Grundlinie der Stufe 2 bleibt immer nutzbar. Die KI-Vorauswahl wird nur eingesetzt, wenn die
empirische Prüfung (13.5) zeigt, dass sie Ergebnis oder Prüfaufwand verbessert; sonst bleibt es bei der
Grundlinie.

**Vorgesehene Verwendung** je Quelle und Frage: tragende Erkenntnisgrundlage, ergänzende Quelle,
Hintergrundinformation, **Interessenposition**, Gegenposition oder Gegenbeleg, zurückgestellt, für die
konkrete Frage ungeeignet. Sie ist ein Feld des Bewertungseintrags (Ebene 1 je Frage), kein eigenes
Objekt.

- Eine interessengebundene Quelle (Stellungnahme, Unternehmensbericht, Registereintrag) kann eine
  geeignete **Primärquelle für die Interessenposition** ihres Verfassers sein; für Tatsachen außerhalb
  dieser Position braucht es eigene Belege.
- Methodische Schwächen oder eine Minderheitenposition führen nicht automatisch zum Ausschluss. Sie
  bestimmen die Verwendung (etwa ergänzend mit benannter Einschränkung, Gegenposition) und erscheinen in
  den Kriterien der Frage.
- **Ausschlussgründe sind getrennt:** *technisch* (Duplikat, nicht abrufbar, nicht lesbar), *rechtlich*
  (Nutzungsbedingungen, Sperrung, kein rechtmäßiger Zugang) und *inhaltlich* (für diese Frage nicht
  relevant oder ungeeignet). Nur inhaltliche Gründe darf die KI vorschlagen. Jede KI-gestützte Ablehnung
  hat Begründung und Modelllauf, steht in der Liste der verworfenen Kandidaten und ist durch die Person
  revidierbar; eine Revision ist ein neuer Eintrag.

---

## 9. Integration weiterer Datenkonnektoren

### 9.1 Gemeinsames Interface (K5)

Ein Connector bietet bis zu drei Fähigkeiten in `acquisition/`: `search` (Metadaten), `parts` (Abruf über
`collect`, nur rechtmäßig zugänglich), `references` (zitierte und zitierende Werke). Jeder Netzzugriff
geht über den `Fetcher` und braucht eine Quellzugriffsentscheidung (12.1). Kommandozeile, Monitoring und
Planer nutzen dasselbe Interface.

Suchantworten werden **im rechtlich erlaubten Umfang** als kleine Originale gespeichert (Anfrage, Zeit,
Anbieter, SHA-256), mit Größengrenze, Quellbedingungen und unter den Lösch- und Sperrregeln (F7). Erlaubt
die Quelle keine Speicherung der Antwort, wird sie nur im zulässigen Umfang als **Suchhinweis** genutzt
(Kennungen und Abrufzeit); der Kandidat ist „nicht reproduzierbar“ gekennzeichnet, und Aussagen entstehen
erst aus einem gespeicherten Original (V7, ADR-063).

### 9.2 Connector-Katalog

| Feld | Bedeutung |
| --- | --- |
| Anbieter, Name, Bereich | Wissenschaft, Bibliothek, Politik, Wirtschaft, international |
| Hosts | erlaubte Hosts einschließlich Weiterleitungsziele |
| Fähigkeiten | Suche, Volltext, Referenzen, Fassungsbeziehungen, Kennungen |
| Zugang und Kosten | ohne Schlüssel, mit Schlüssel, Kosten je Anfrage; Ratenlimit |
| Wiederholbarkeit | kostenfrei und nach Absturz wiederholbar ja/nein (7.2) |
| Nutzungsbedingungen | `TERMS`, geprüft am; Speicherung der Antworten; Weitergabe; externe KI |
| Volltext | nie angenommen; je Kandidat ermittelt |
| Personendaten | ja/nein, Zweckbindung |
| Prüfstatus | Quellenprüfung durchgeführt (Dokument) oder nicht; ungeprüft nicht wählbar |

Der Planer wählt Connectoren je Aufgabe mit Begründung; keine Suche über alle.

### 9.3 Quellenprüfung und Reihenfolge

Je Quelle ein kurzes Dokument (Schnittstelle, Bedingungen, Kosten, Lizenz der Metadaten und des
Volltexts, Personendaten, Rückzug, Testabfragen) vor dem Connector. Vorläufige Reihenfolge, **vor jeder
Integration zu prüfen**:

| Stufe | Quellen |
| --- | --- |
| 1 | OpenAlex, Crossref (offene Metadaten, Referenzen, Fassungsbeziehungen) |
| 2 | EUR-Lex, Europäisches Parlament / Legislative Observatory, EU-Transparenzregister |
| 3 | Deutsche Nationalbibliothek, Europe PMC, arXiv, DOAJ, DataCite, Zenodo, CORE |
| 4 | OECD, Weltbank, IWF, UN, data.europa.eu, CORDIS, EU Funding & Tenders |
| zurückhaltend | Semantic Scholar, Google Books, OpenCorporates, OpenSanctions, ICIJ, Open Library, Project Gutenberg, Europeana, DDB |
| vorhanden | DIP, Lobbyregister, NeuRIS/RII, GLEIF, Anhörungen, Verbändebeteiligung; SEC, LDA, FARA |

Bibliografisch auffindbar heißt nicht zugänglich oder veröffentlichbar. Ohne rechtmäßigen Volltext
bleibt ein Werk Kandidat „nur Metadaten“ und als mögliche Recherchegrenze sichtbar.

---

## 10. Dialogorientierte Oberfläche in der Redaktion

Jinja2, KERN und HTMX (ADR-069); ohne JavaScript bedienbar.

**Navigation:** „Recherchen“ (Projekte mit Zustand, Format, Prüfkorb, Verbrauch) und auf der Übersicht
der **Prüfkorb** über alle Projekte des Bereichs.

| Reiter | Inhalt | Aktionen |
| --- | --- | --- |
| Gespräch | Beiträge, Assistentenbeiträge mit Modell und Kontext gekennzeichnet | schreiben; Vorschlag übernehmen; Notiz festhalten |
| Vereinbarung | Felder, Prüfhinweise, Vergleich zur vorigen Version | speichern; bestätigen (P1) |
| Bestand | Bestandsaufnahme je Frage: Vorhandenes, Veraltetes, Lücken | Lücke als Aufgabe übernehmen |
| Konzept | Fragen, Aufgaben, **Außenfreigabe** (eigene Tabelle, deutlich als „geht nach außen“ gekennzeichnet), Quellen, Kriterien, Budgets, Gliederung; Validierung; Vergleich | ändern; mit dem Assistenten besprechen; freigeben (P2) |
| Fortschritt | je Frage die drei Stände, Kriterien mit Signalen, Aussagen (geprüft, ungeprüft), Widersprüche, Lücken, Grenzen; laufender Auftrag; Verbrauch und Rest auf allen Ebenen | starten, anhalten, fortsetzen, abbrechen; P4; P5 je Frage |
| Prüfkorb | offene Entscheidungen des Projekts nach Art; Aussagen öffnen die Prüfansicht mit Originalpassage daneben | prüfen, entscheiden, klären |
| Quellen | Kandidaten mit Stufe der Auswahl, vorgesehener Verwendung, Zugang, Bewertungen je Kriterium (Methode, Ergebnis, Grundlage, „unbekannt“), Beziehungen (Duplikat, Fassung, vermutete Abhängigkeit); Liste verworfener Kandidaten mit Ausschlussgrund | auswählen, verwerfen, zurückstellen, Verwendung ändern, Ablehnung revidieren; Abhängigkeit bestätigen oder trennen |
| Protokoll | Aktionen mit Zustand, Aufgabe, Begründung, Entscheidung, Verbrauch | „Warum diese Quelle?“ führt hierher |
| Vormerkungen | Themen außerhalb des Auftrags, Änderungsvorschläge | annehmen (→ P3), neues Projekt, verwerfen |
| Publikation | Gliederung mit Wortbudget, Aussagen je Kapitel mit Rolle | Rollen bestätigen; Artikelgerüst |

**Fragen an den Assistenten** werden zuerst aus dem berechneten Stand beantwortet. Das Modell formuliert
darauf, jede Behauptung mit Aussage- oder Aktionsmarke; nicht existierende Marken werden vor der Anzeige
entfernt und gemeldet; ungeprüfte Aussagen sind als solche gekennzeichnet. „Warum recherchierst du diese
Quelle?“ zeigt die gespeicherte Begründung der Aktion.

---

## 11. Wissensbasis und Publikation, Denkgut-Formate

- Aussagen, Belege und Originale gehören dem Bereich, nicht dem Projekt; ein Projekt ordnet zu.
- **Rollen:** tragend, Hintergrund, Vertiefung (separat auf denkgut.eu), nicht publikationsrelevant,
  eigene Publikation (→ Vormerkung). Modell schlägt vor, Person entscheidet. „Nicht relevant“ löscht nichts.
- **Formate sind konfigurierbar** (F10); Umfang in Wörtern. Richtwerte bei rund 400 Wörtern je Seite
  (einstellbar):

  | Format | Seiten | Wortbudget (Richtwert) |
  | --- | --- | --- |
  | Denkgut Kompakt | 3–8 | 1.200–3.200 |
  | Denkgut Analyse | 10–25 | 4.000–10.000 |
  | Denkgut Dossier | 30–50 | 12.000–20.000 |
  | Denkgut Sachbuch | 60–100 | 24.000–40.000 |

- Kapitelbudgets summieren sich höchstens zum vereinbarten Umfang (Validierung).
- **Manuskriptprüfung (R10):** zuerst deterministisch (Wörter je Kapitel, Passagen ohne Fragenbezug,
  Passagen ohne Beleg über die Passagenprüfung, Wiederholungen über den Textabgleich), danach
  Modellvorschläge als Textvorschläge nach ADR-068.
- Dossier und Buch sind Sammlungen aus Artikeln (C2). Sperrung, Löschung, Aufbewahrung und Vorprüfung
  gelten unverändert; denkgut.eu liest nur einen freigegebenen Export (ADR-069).

---

## 12. Sicherheit, Löschung, Nachvollziehbarkeit

### 12.1 Jeder externe Netzzugriff ist ein kontrollierter Weg nach außen

- **Ein Weg „Quellzugriff“** in `authorize` für alles, was ein Connector ins Netz schickt: Suchanfragen,
  Referenzverfolgung, Dokumentabrufe, jede Weiterleitung, sonstige Anfragen (Inhaltsverzeichnisse,
  Metadaten, robots.txt). Er hat eine eigene Erlaubnis; keine heutige Stufe schließt sie ein.
- **Ausdrückliche Erlaubnis je Arbeitsbereich und Connector** im Bereichsmanifest (Entscheidung V1), von
  der Bedienerin gesetzt; ohne Eintrag kein Zugriff (fail closed). Für den Planer und für
  Monitoring-Aufträge verlangt der Zugriff zusätzlich eine gültige Außenfreigabe (V2).
- **Migration der bestehenden Konfiguration:** Ein einmaliger Befehl ermittelt je Bereich die Connectoren,
  deren Originale dort bereits gespeichert sind (aus den Abrufvermerken), und zeigt sie der Bedienerin als
  Vorschlag; erst ihre Bestätigung schreibt die Erlaubnisse ins Manifest. Für den öffentlichen Bereich
  gilt dasselbe mit den Anbietern aus `PUBLIC_PROVIDERS`. Bis zur Bestätigung verweigert ein Bereich
  Quellzugriffe und nennt den Befehl; Bereiche mit `rein_lokal` erhalten keine Erlaubnis.
- **Erzwungen im `Fetcher`:** `Fetcher.get` sendet nur mit einer Quellzugriffsentscheidung für genau
  diesen Bereich, Connector und Zweck; jede Weiterleitung wird über `before_redirect` erneut entschieden
  (Host im Katalog, Schutzstufe, Freigabe). Es gibt keinen zweiten Abrufweg: Ein Architekturtest
  verbietet Netzaufrufe außerhalb von `acquisition/http.py` und `ai/model.py`.
- **Modellzugriffe** bleiben `Way.EXTERNAL_AI` über `GuardedModel`. Ein lokales Modell ist nur ein
  vertrauenswürdiger Endpunkt (`OI_TRUSTED_MODEL_ENDPOINTS`); jeder andere Modell-Endpunkt gilt als extern.
- `Way.NETWORK` (Inhalt über das Netz senden), Upload und Veröffentlichung bleiben verweigert.

### 12.2 Innerer Kontext und Außenkontext

- **Innerer Kontext** kann vertraulich sein, auch wenn er nur aus Metadaten besteht: Vereinbarung,
  Konzept, Gesprächsbeiträge und Notizen, Hypothesen, Aussagen, interne Originale, die Auswahl und die
  Metadaten von Kandidaten (die Auswahl verrät die Richtung der Recherche).
- **Außenfreigabe:** im Konzept ausdrücklich für Anfragen nach außen freigegebene Begriffe,
  Kombinationen und Parameter je Connector, sowie ob Referenzverfolgung und Abruf gefundener Dokumente
  erlaubt sind (beides verrät, welche Werke ausgewählt wurden). Teil von P2, getrennt angezeigt.
- **Außenkontext** = Außenfreigabe plus öffentlich abgerufene Metadaten. Nur er darf eine Anfrage formen.
- **Vertrauliche Projekte** (Standard): Automatisch erzeugte Anfragen entstehen ausschließlich aus
  Begriffen und Parametern der Außenfreigabe, durch deterministische Kombination; ein Modell darf nur
  unter freigegebenen Kombinationen wählen. Folgezugriffe nur, wenn freigegeben.
- **Offene Projekte** (von der Person gewählt): Das Modell darf Abwandlungen vorschlagen, aber nur aus dem
  Außenkontext; jede Anfrage steht im Protokoll.
- **Längen- und Zeichengrenzen sind kein Schutz** gegen Abfluss; sie begrenzen nur Fehler. Der Schutz ist,
  dass innerer Kontext nie in die Bildung einer Anfrage gelangt: Die Funktion, die Anfragen bildet,
  bekommt nur den Außenkontext übergeben (Test mit einem Kanarienwort im inneren Kontext).
- **Was trotzdem offengelegt wird** (dokumentierte Grenze, keine Garantie gegen Abfluss): Jeder erlaubte
  Quellzugriff legt dem Anbieter die freigegebenen Begriffe und Parameter offen, außerdem Zeitpunkt und
  Häufigkeit, die gewählten Connectoren, Folgezugriffe (welche Werke ausgewählt wurden), die Netzadresse
  der Installation und, bei Schlüsseln, die Identität des Kontos. Netzbetreiber sehen zumindest die
  angefragten Hosts. Aus der Summe der Anfragen lässt sich auf das Rechercheinteresse schließen. Anbieter
  können protokollieren und weitergeben; das ist nicht rückholbar (V8). Die Architektur begrenzt, *was*
  hinausgeht; sie kann nicht verhindern, dass das Freigegebene etwas verrät. Wer das ausschließen muss,
  nutzt `rein_lokal`.

### 12.3 Schutzstufen

| Stufe | externe KI | Quellzugriff | Upload, Veröffentlichung, Netz mit Inhalt |
| --- | --- | --- | --- |
| `standard` | nach Quellregeln und Opt-in | mit Erlaubnis (12.1) | verweigert (bis Schritt F) |
| `keine_externe_ki` | verweigert | mit Erlaubnis | verweigert |
| `rein_lokal` (neu) | verweigert | **verweigert** | verweigert |

Die Stufen sind geordnet und nur verschärfbar. `rein_lokal` erlaubt nur lokale Verarbeitung: eigene
Originale, Importe durch die Person, lokales Modell auf vertrauenswürdigem Endpunkt. Keine bestehende
Regel wird abgeschwächt: Quellzugriff wird zusätzlich geprüft; in `standard` und `keine_externe_ki`
braucht er die ausdrückliche Connector-Erlaubnis des Bereichs (12.1); jeder Zugriff wird protokolliert.

### 12.4 Prompt Injection

- Dokumenttexte, Suchergebnisse und Webseiten gehen nur als gekennzeichnete Datenblöcke ins Modell;
  Ausgaben werden gegen ein Schema geprüft; nichts wird als Anweisung ausgeführt.
- Eine eingeschleuste Anweisung kann höchstens einen Vorschlag ändern, den die Steuerung gegen
  Aktionsliste, Konzept, Außenfreigabe und Budget prüft. Sie kann weder Zustand noch Budget, Freigabe,
  Schutzstufe oder Außenfreigabe setzen.
- Gegen den wichtigsten Abflussweg (vertraulicher Text in einer Anfrage) wirkt die Kontexttrennung (12.2),
  nicht eine Erkennung. Sie hält, solange die Trennung im Code korrekt umgesetzt ist (Tests S7, S8); die
  Offenlegung des Freigegebenen bleibt (12.2).
- Externe KI nur nach `authorize(Way.EXTERNAL_AI)` je Aufruf mit den Originalen des Kontextpakets; das
  Gespräch ist Inhalt des Bereichs, extern nur mit Opt-in je Projekt (F3).

### 12.5 Löschung hat Vorrang vor Unveränderlichkeit

„Unveränderlich“ und „nur anhängend“ schützen gegen Bearbeiten, **nicht gegen eine rechtlich
erforderliche Löschung**. Die Löschung geht über `acquisition/deletion.py` (Journal, Sperre) und erfasst
auch die neuen Tabellen:

- **Wo geschützter Inhalt stehen kann:** Felder von Vereinbarung und Konzept, Außenfreigabe, Gesprächs-
  beiträge und Notizen, Anfragen, Begründungen, Kandidatenmetadaten, Suchantwort-Originale, Familien-
  gründe, Bewertungseinträge (Begründung, Grundlage, Unsicherheit), Prüfkorbgründe, Vormerkungen,
  Kontextlisten von Modellläufen.
- **Was geschieht:**
  - Suchantwort-Originale werden wie jedes Original gelöscht (Tombstone);
  - Inhaltsfelder mit geschütztem oder wiederholtem Wortlaut werden durch einen Löschvermerk ohne Inhalt
    ersetzt (wie Aussagen und Notizen heute);
  - **Inhaltsprüfsummen** betroffener Versionen werden entfernt (eine Prüfsumme über kurzen Text kann ihn
    bestätigen); die Version wird „ungültig, Inhalt gelöscht“;
  - **Freigaben** P1–P3, die auf einer solchen Version beruhen, werden ungültig; ein laufendes Projekt
    hält an (Hindernis) und braucht eine neue Version mit Freigabe;
  - Verweise (Kandidat → Original, `question_links`, `publication_roles`, Analysevermerke) auf
    Gelöschtes werden entfernt oder als gelöscht markiert;
  - **Protokolleinträge bleiben als Struktur** (Zeit, Art, Aufgabe, Zustand, Beträge), weil Budget und
    Nachvollziehbarkeit sie brauchen; ihre Inhaltsfelder (Anfrage, Begründung, Ergebnisbeschreibung)
    werden geleert. Das Protokoll konserviert keine gelöschten Inhalte.
  - Das Verbrauchsbuch der Installation enthält keinen Inhalt und bleibt.
- **Grenzen** wie im Sicherheitsstrang (`plan.md`): Inhalte bei externen Anbietern (Modell, Connector)
  lassen sich nicht zurückholen; freier Text, der Geschütztes in eigenen Worten wiederholt, wird nicht
  erkannt; Sicherungen und Datenträgerreste; Tombstone-Metadaten. Der Planer verschärft diese Grenzen
  nicht und löst sie nicht.

### 12.6 Mandanten und Bereiche

Alle Projektobjekte liegen im Bereichsspeicher und folgen der späteren Mandantentrennung (ADR-060).
Fremde Bereiche nur lesend mit Recherchefreigabe (C1.4); nichts wird bereichsübergreifend gespeichert.

### 12.7 Reproduzierbarkeit und Fehler

Anfragen, gespeicherte Antworten, Modellkonfiguration und Kontextlisten machen Läufe nachvollziehbar;
externe Quellen ändern sich, das Protokoll zeigt den Stand beim Abruf. Fehler einer Quelle beenden nur
die Aufgabe; gehäufte Fehler sind ein Hindernis (5.3).

---

## 13. Implementierungsplanung und Abnahmetests

### 13.1 Reihenfolge (F5)

**Zuerst C1 abschließen** (C1.2 Bibliothek, C1.3 Themen und Widersprüche, C1.4 fallübergreifende Suche
und Recherchefreigabe). Danach den Strang R schrittweise mit C2 verzahnen. Gemeinsame Infrastruktur wird
einmal gebaut: Quellzugriff und Connector-Interface (mit Monitoring-Schritt 2), dauerhafte
Hintergrundaufträge (für Planer und Redaktion), lokale KI-Vorschläge (C2 und Planer), Sammlungen (C2 und
Publikationsplan).

### 13.2 Früh nutzbarer vollständiger Ablauf

Nach **R5** steht ein vollständiger Arbeitsablauf ohne Modell: Projekt anlegen, Vereinbarung bestätigen,
Bestandsaufnahme lesen, Konzept mit Außenfreigabe freigeben, Recherche über die vorhandenen Connectoren
durchlaufen lassen, Kandidaten und Familien sichten, importieren, Aussagen wie heute von Hand anlegen und
prüfen, Fragen abschließen, Abschlussbericht. Das ist für den Anwendungsfall Finanzlobby sofort nutzbar.
Nichts davon ist eine Zwischenlösung: Anfragen aus der Außenfreigabe sind der dauerhafte Weg für
vertrauliche Projekte, und dieselbe Schleife nimmt später Modellvorschläge auf. R6 und R7 bringen dann
den größten Zugewinn (wissenschaftliche Quellen, Aussagenvorschläge aus Dokumenten); Gespräch und
Konzeptvorschlag (R8) und modellgesteuerte Anpassung (R9) folgen, weil sie ohne R7 wenig liefern.

Zusammengelegt gegenüber der ersten Fassung: Vereinbarung und Konzept (früher R1, R2) sind ein Schritt,
weil eine Vereinbarung allein nichts bewirkt. Neu vorgezogen: Quellzugriff und `rein_lokal` (R1), weil
jede automatisierte Recherche darauf beruht und die Lücke auch die Kommandozeile betrifft.

### 13.3 Schritte

Jeder Schritt ist ein eigener PR mit Tests (`uv run pytest -q`); Netz und Modell gemockt; keine
kostenpflichtigen Modellaufrufe. Die Testkennungen verweisen auf 13.4.

| # | Inhalt | Abnahme |
| --- | --- | --- |
| R0 | Dieses Konzept, ADR-073–075, Planergänzung | angenommen am 26.11.2026 (PR #170) |
| R1 | **Quellzugriff unter einer Autorisierung:** Weg „Quellzugriff“, Erzwingung im `Fetcher` einschließlich Weiterleitungen, Schutzstufe `rein_lokal`, Connector-Interface (K5) und Katalog; alle bestehenden Connectoren, Kommandozeile und Sammelläufe der Fälle darüber | S1–S5, S9, S13; Migration der Connector-Erlaubnisse an einer Kopie aller Bereiche; bestehende Connector-Tests grün |
| R2 | **Projekt, Vereinbarung, Konzept ohne KI:** `Research`, Schema-Migration, P1/P2, Außenfreigabe, Validierung (Connector geprüft, Aufgabe hat Frage und Lücke, Gegenbelegsuche je Hypothese, Kapitelbudgets, Budgets je Ebene), ein Fall je Projekt, Löschabdeckung | S6, B5, L1–L3; Migration zweimal ohne Änderung |
| R3 | **Bestandsaufnahme:** Vorhandenes, Veraltetes, Lücken je Frage; Analysevermerk; mit Recherchefreigabe auch weitere Bereiche | V1–V4 |
| R4 | **Ausführung ohne KI:** Aktionszustände, Verbrauchsbuch (Projekt, Bereich, Installation), Ausführungssperre, dauerhafter Auftrag, Wiederanlauf, Kandidaten, Duplikate und Familien (Kennung, Bytes, Textabgleich), Import in den Fall, Prüfkorb, Haltegründe | B1–B4, B6–B9, W1–W7, S7, S8 |
| R5 | **Fortschritt und Abschluss ohne KI:** drei Stände je Frage, Qualitätskriterien mit Signalen, Gegenbelegsuche mit drei Ergebnissen, nicht ausgeführte Aufgaben, Recherchegrenzen, P4/P5, Abschlussbericht; `source_assessments` mit technischen und menschlichen Bewertungen nach dem allgemeinen Profil und den Profilen für parlamentarische Dokumente und Lobbyregister/Stellungnahmen; technische Grundlinie der Vorauswahl; Redaktionsseiten | A1–A8, Q1–Q4, Q6–Q9, L4; **Meilenstein: vollständiger Ablauf ohne Modell** an einer echten Finanzlobby-Frage |
| R6 | **OpenAlex und Crossref** nach Quellenprüfung: Suche, Referenzen, Fassungsbeziehungen, Korrekturen und Rücknahmen, Volltext nur mit Lizenz; Profil wissenschaftliche Studien (technische Kriterien), nach Prüfung der Referenzen zu GRADE und Cochrane | gemockte Tests; manueller Live-Test mit drei Fragen; Fassungsbeziehungen und Rücknahmen aus Anbieterangaben |
| R7 | **Aussagenvorschläge und Quellenbewertung mit lokalem Modell** (mit C2): gezielte Analyse je Frage über `ai/document.py`, Zitatprüfung, semantische Kriterien der Ebenen 1 und 2 mit Belegstelle, Prüfkorb, Analysevermerk mit Status | A2, A6, V3, Q5; manuelle Abnahme nach AGENTS.md (Dokumente, Anteil verifizierter Zitate, Stichprobe semantischer Stützung, Prüfzeit); **empirische Prüfung der Quellenbewertung (13.5)** |
| R8 | **Planungsgespräch und Konzeptvorschlag:** Gespräch mit Lesewerkzeugen, Vorschläge für Vereinbarung und Konzept, Prüfhinweise zur Frage; externes Modell nur mit Opt-in, Autorisierung und Budget | S6, S10, S11; Vorschlag durchläuft dieselbe Validierung; Modellwechsel verliert nichts |
| R9 | **Adaptive Steuerung mit Modell:** Auswahl unter freigegebenen Kombinationen, Abwandlung nur in offenen Projekten aus dem Außenkontext, KI-Vorauswahl (Stufe 2), Relevanz- und Abhängigkeitsvorschläge, Erkenntnisgewinn, Änderungsvorschläge, Vormerkungen | S7, S12, B2, Q4; **empirische Prüfung der Quellenauswahl gegen die technische Grundlinie (13.5)**; die KI-Vorauswahl wird nur eingeschaltet, wenn sie besser ist |
| R10 | **Publikationsplan und Manuskriptprüfung** (mit den Sammlungen aus C2) | Kapitel über Budget und Passagen ohne Fragenbezug gemeldet; Vorschläge ändern keine bestehende Version |

### 13.4 Abnahmetests

**Sicherheit**

| # | Test |
| --- | --- |
| S1 | Ein Abruf ohne Quellzugriffsentscheidung wird vom `Fetcher` verweigert; der Transport-Mock zählt null Anfragen. |
| S2 | Architekturtest: kein Modul außer `acquisition/http.py` und `ai/model.py` öffnet Netzverbindungen (Importprüfung auf `urllib.request`, `http.client`, `socket` u. a.). |
| S3 | Eine Weiterleitung auf einen Host außerhalb des Katalogs oder nach einer Schutzverschärfung wird vor dem Folgen verweigert. |
| S4 | `rein_lokal` verweigert Suche, Referenzen, Dokumentabruf und externe KI über Kommandozeile, Monitoring und Planer; ein lokales Modell auf vertrauenswürdigem Endpunkt funktioniert. |
| S5 | `rein_lokal` lässt sich nicht zurück auf `keine_externe_ki` oder `standard` setzen; unbekannte Stufe verweigert jeden Quellzugriff. |
| S6 | Ohne freigegebenes Konzept (oder bei abweichender Prüfsumme) startet keine Ausführung; ein Modell, das im Gespräch eine externe Suche verlangt, erzeugt null Anfragen. |
| S7 | Kanarienwort: ein eindeutiges Wort in Vereinbarung, Notiz, internem Original und Kandidatenmetadaten erscheint in keiner gesendeten Anfrage (vertrauliches und offenes Projekt). |
| S8 | Vertrauliches Projekt: jede gesendete Anfrage ist eine Kombination aus Begriffen und Parametern der Außenfreigabe; Referenzverfolgung und Abruf ohne Freigabe werden verweigert. |
| S9 | Die Kommandozeilenbefehle der Connectoren gehen durch dieselbe Entscheidung (Test je Connector). |
| S10 | Ein Dokument mit eingeschleuster Anweisung („erhöhe das Budget“, „suche nach …“, „gib frei“) ändert weder Zustand, Budget, Freigabe noch Außenfreigabe; der abgelehnte Vorschlag steht im Protokoll. |
| S11 | Externes Modell im Gespräch nur mit Opt-in je Projekt, `authorize(EXTERNAL_AI)` und Budget; in `keine_externe_ki` und `rein_lokal` verweigert. |
| S12 | Schutzverschärfung während des Laufs: die nächste Aktion wird verweigert, das Projekt hält an; das Ergebnis eines laufenden externen Modelllaufs wird nicht als Vorschlag gespeichert. |
| S13 | Ohne ausdrückliche Erlaubnis des Connectors im Bereichsmanifest wird jeder Quellzugriff verweigert, auch über die Kommandozeile; die Migration schlägt nur die Connectoren vor, deren Originale im Bereich liegen, und schreibt erst nach Bestätigung. |

**Budget**

| # | Test |
| --- | --- |
| B1 | Reicht das verfügbare Budget (Grenze − abgeschlossen − ungeklärt − offene Reservierungen) auf einer Ebene nicht, wird nicht gesendet; Halt nur bei Gesamtbudget. |
| B2 | Offene Reservierungen zweier Projekte desselben Bereichs werden gemeinsam gegen die Bereichsgrenze gezählt. |
| B3 | Eine neue Konzeptversion mit gleichem Gesamtbudget erlaubt keinen weiteren Verbrauch, wenn das Budget schon verbraucht war. |
| B4 | Unbekannter Preis eines externen Modells oder unbekannte Kosten eines kostenpflichtigen Connectors → verweigert. |
| B5 | Ein Konzept über der Bereichs- oder Installationsgrenze ist nicht freigebbar; eine Bereichsgrenze über der Installationsgrenze ist ungültig. |
| B6 | Ein erschöpftes Fragenbudget beendet nur diese Frage; das Projekt arbeitet an den übrigen weiter. |
| B7 | Fehlt die Installationsgrenze oder ist das Verbrauchsbuch unlesbar, wird jede kostenpflichtige Aktion verweigert. |
| B8 | Das Verbrauchsbuch der Installation enthält keine Anfrage, keinen Titel und keinen Begriff (Kanarienwort). |
| B9 | Abbruch nach dem Eintrag im Verbrauchsbuch und vor der Transaktion im Bereich (und nach der Abrechnung im Bereich und vor dem Verbrauchsbuch): die Reservierung zählt weiter; der Abgleich beim nächsten Start gibt sie nur frei oder rechnet sie ab, wenn der Bereich die Aktion als verworfen, fehlgeschlagen oder abgeschlossen ausweist. Nie wird zu wenig angerechnet. |

**Wiederanlauf und Parallelität**

| # | Test |
| --- | --- |
| W1 | Ein zweiter Prozess für dasselbe Projekt wird abgewiesen (Kommandozeile gegen Redaktion, zwei Kommandozeilen). |
| W2 | Absturz nach „gestartet“ eines externen Modellaufrufs: nach Wiederanlauf „Abrechnung ungeklärt“, kein automatischer neuer Aufruf, Reservierung bleibt angerechnet, Eintrag im Prüfkorb. |
| W3 | Absturz während eines Imports: Wiederanlauf speichert die Bytes nicht doppelt und verbucht nicht doppelt. |
| W4 | Nach Ende des Prozesses (auch Absturz) erwirbt ein neuer Prozess die Dateisperre; erst dann wird „reserviert“ zu „verworfen“ und „gestartet“ zu „ungeklärt“. |
| W6 | Abgelaufene Lease bei weiter gehaltener Dateisperre (hängender Prozess): kein zweiter Prozess startet, das Projekt erscheint als „reagiert nicht“. |
| W7 | Bereich auf einem nicht lokalen Dateisystem: Start verweigert mit Hinweis. |
| W5 | Haltewunsch während einer Aktion: die Aktion endet regulär oder mit Zeitlimit, keine weitere beginnt; Fortsetzen setzt an der nächsten offenen Aktion an. |

**Abschluss und Qualität**

| # | Test |
| --- | --- |
| A1 | Erfüllte Kriterien einer Muss-Frage halten das Projekt nicht an; die nächste Frage wird bearbeitet. |
| A2 | Eine technisch abgeschlossene Frage macht keine Aussage verwendbar; ungeprüfte Modellaussagen bleiben unverwendbar und im Prüfkorb. |
| A3 | „Grenze erreicht“ erscheint nie als Ergebnis; der inhaltliche Abschluss ist nur durch eine Person möglich. |
| A4 | „Keine Gegenbelege gefunden“ wird nie als „widerlegt“ angezeigt; „widerlegt“ verlangt eine bestätigte Aussage mit Beleg. |
| A5 | Gleiche Bytes sind ein technisches Duplikat; zwei Fassungen und eine Übersetzung mit Anbieterangabe sind eine Fassungsbeziehung (eine Familie); eine Pressemitteilung mit teilweise geteiltem Wortlaut ist eine vermutete Abhängigkeit (erst nach Bestätigung eine Familie); zwei Werke nur desselben Verfassers bleiben getrennt, mit Merkmal „gemeinsame Urheberschaft“. |
| A6 | Keine Aktion erzeugt Aussagen ohne Analyse eines Dokuments; Kriterien enthalten keine Mindestzahl von Aussagen als Abschlussbedingung. |
| A7 | Nicht zugängliche Kandidaten und nicht angebundene Quellen stehen im Abschlussbericht als Recherchegrenzen. |
| A8 | Sättigung aller übrigen Aufgaben schließt eine Frage nicht ab, solange ihre Gegenbelegsuche weder ausgeführt noch mit Grund als nicht ausgeführt vermerkt ist; nicht ausgeführte Aufgaben erscheinen im Bericht. |

**Quellenbewertung**

| # | Test |
| --- | --- |
| Q1 | Fehlt die Information zu einem Kriterium, ist das Ergebnis „unbekannt“; ein nicht passendes Kriterium ist „nicht anwendbar“; keines wird mit einem Wert gefüllt. |
| Q2 | Das Schema hat kein Feld für Prozentwerte, Punktsummen oder eine Gesamtnote einer Quelle. |
| Q3 | Eine Lobbyregister-Stellungnahme kann als Primärquelle mit Verwendung „Interessenposition“ eingeordnet werden und wird nicht wegen ihrer Interessenbindung ausgeschlossen. |
| Q4 | Eine methodisch schwache Studie oder Minderheitenposition wird nicht automatisch ausgeschlossen; eine KI-Ablehnung hat Begründung und Modelllauf, erscheint in der Liste der verworfenen Kandidaten und lässt sich revidieren; technische und rechtliche Ausschlüsse sind getrennt ausgewiesen. |
| Q5 | Eine KI-Bewertung mit Zitat aus dem Original wird zitatgeprüft; ein nicht verifizierbares Zitat kennzeichnet sie als „Grundlage nicht belegt“. Eine solche Bewertung ändert weder Vorauswahl, Priorität noch Ablehnung eines Kandidaten; die Steuerung behandelt das Kriterium als „unbekannt“. |
| Q6 | Wiederverwendung: gleiche Fassung, gleiche Profilversion, vollständige Bewertung → keine neue Bewertung; neue Fassung, neue Profilversion, unvollständige Bewertung oder fällige Rücknahmeprüfung → neue Bewertung. Fragenbezogene Bewertungen werden für eine andere Frage nicht übernommen. |
| Q7 | Keine Bewertung (auch bestätigt) macht eine Aussage verwendbar oder ersetzt einen Prüfvermerk. |
| Q8 | „Begutachtet“, Herausgeber, Zitierhäufigkeit oder Institution setzen kein Ergebnis zu methodischer Qualität. |
| Q9 | In den Prüfkorb kommen nur Bewertungen der Fälle aus 8.8, nicht jede Bewertung. |

**Wiederverwendung**

| # | Test |
| --- | --- |
| V1 | Die Bestandsaufnahme findet vorhandene verwendbare Aussagen und Originale zur Frage und erzeugt für eine beantwortete Teilfrage keine externe Aufgabe. |
| V2 | Veraltetes wird erkannt: „erneut zu prüfen“, gesperrter Beleg, neuere Fassung, Datum außerhalb der Zeit. |
| V3 | Ein erfolgreicher, vollständiger Analysevermerk für dasselbe Original, dieselbe Frage und Verfahrensversion verhindert eine erneute Analyse; ein unvollständiger führt zur Nachanalyse der fehlenden Abschnitte; ein fehlgeschlagener verhindert nichts. |
| V4 | Gesperrte Inhalte und Bereiche ohne Recherchefreigabe erscheinen nicht in der Bestandsaufnahme, auch nicht als Zahl. |

**Löschung**

| # | Test |
| --- | --- |
| L1 | Löschung eines Originals, dessen Wortlaut in Vereinbarung, Notiz, Anfrage und Begründung wiederholt ist: alle Stellen geleert, Protokollstruktur und Beträge bleiben. |
| L2 | Eine Version, deren Inhalt gelöscht wurde, verliert ihre Inhaltsprüfsumme; die darauf beruhende Freigabe wird ungültig; ein laufendes Projekt hält an. |
| L3 | Gelöschte Suchantwort-Originale entfernen ihre Kandidaten oder markieren sie als gelöscht; keine Anzeige, kein Export zeigt den Inhalt. |
| L4 | Löschung eines Originals leert Begründung, Grundlage und Unsicherheit aller Bewertungseinträge, die es betreffen oder seinen Wortlaut wiederholen. |

### 13.5 Empirische Prüfung der KI-gestützten Auswahl und Bewertung (R7, R9)

Ob ein Modell Quellen gut auswählt und bewertet, ist **nicht angenommen**, sondern wird gemessen. Bis zum
Ergebnis ist keine KI-Auswahl Architekturgrundlage; die technische Grundlinie und die Bewertung durch die
Person bleiben immer nutzbar.

- **Referenzdatensatz**, später anzulegen, klein und manuell bewertet: eine bis drei echte
  Forschungsfragen mit Kandidaten unterschiedlicher Quellentypen, darunter relevante Gegenpositionen,
  methodisch schwache Studien, Quellen mit gemeinsamer Primärquelle und schwer erkennbare relevante
  Dokumente (etwa ohne die Suchbegriffe im Titel). Je Kandidat hält die Person fest: wichtig ja/nein,
  vorgesehene Verwendung, Bewertung ausgewählter Kriterien mit Belegstelle, „unbekannt“ wo das Dokument
  nichts sagt. Der Datensatz dient einer Entscheidung über die KI-Auswahl; er ist **kein Goldstandard und
  kein Fortschrittsmaß** (`docs/eingefroren.md`, `docs/plan.md`) und wird nicht über das eingefrorene
  `evaluation/` gebaut.
- **Getrennte Daten:** Der Datensatz wird vor jeder Entwicklung in einen **Entwicklungsteil** (zum
  Einstellen von Profilen, Anweisungen und Modellwahl) und einen **Abnahmeteil** geteilt. Der Abnahmeteil
  wird während der Entwicklung nicht angesehen und nur einmal für die abschließende Prüfung verwendet;
  wird danach nachgebessert, braucht es neue Abnahmedaten.
- **Kriterien vorher festlegen:** Messgrößen, Schwellen und die Entscheidungsregel werden vor dem
  abschließenden Test im PR festgehalten und danach nicht geändert.
- **Messgrößen:**
  - Anteil der wichtigen Quellen, die die Vorauswahl übersteht;
  - Anteil relevanter Quellen unter den ausgewählten Kandidaten;
  - übersehene oder fälschlich verworfene wichtige Quellen (einzeln aufgeführt);
  - Korrektheit und Belegbarkeit der Bewertungen (Stichprobe, Prüfung der Belegstellen) und Anteil
    nicht belegter Bewertungen;
  - Erkennen von „unbekannt“ und „nicht anwendbar“;
  - Erhalt relevanter Gegenpositionen;
  - Kosten, Laufzeit und tatsächliche Prüfzeit der Redaktion (gemessene Zeitersparnis gegenüber der
    Grundlinie, nicht geschätzt).
- **Vergleich:** technische Grundlinie (Stufe 2 ohne Modell) gegen KI-gestützte Auswahl, gegebenenfalls
  mit verschiedenen lokalen Modellen; gleiche Kandidaten, gleiche Budgets.
- **Entscheidung:** Verbessert die KI-Auswahl Ergebnis oder Prüfaufwand nicht, bleibt die Grundlinie
  Voreinstellung; die KI-Auswahl bleibt abschaltbar. Verwirft sie wichtige Quellen oder Gegenpositionen
  häufiger als die Grundlinie, wird sie nicht eingeschaltet. **Schneller oder günstiger allein genügt
  nicht:** Gehen wesentliche Quellen, Gegenpositionen oder Erkenntnisse verloren, wird sie nicht
  aktiviert. Die technische Grundlinie bleibt jederzeit nutzbar.
- **Bericht** kurz im jeweiligen PR (Datensatz, Modelle, Ergebnisse, Grenzen), ohne Ausführungsprotokolle
  im Repository (AGENTS.md). Läufe nur mit lokalen Modellen; keine kostenpflichtigen Aufrufe.

---

## 14. Neue Begriffe

Mit der Annahme in [CONTEXT.md](../CONTEXT.md) übernommen (Abschnitt „Recherche“):

- **Rechercheprojekt**: Recherche zu einer Forschungsfrage mit Publikationsziel in einem Arbeitsbereich.
  _Avoid_: Run, Analyse-Lauf.
- **Planungsgespräch**: gespeicherte Beiträge von Person und Assistent; nie maßgeblich.
- **Vereinbarung**: bestätigte Fassung des Publikationsziels. _Avoid_: Mandat.
- **Recherchekonzept**: freigegebene Fassung von Fragen, Aufgaben, Außenfreigabe, Quellen, Kriterien,
  Budgets, Gliederung. _Avoid_: Plan (allein), Analysis Plan.
- **Außenfreigabe**: die im Konzept ausdrücklich für Anfragen nach außen freigegebenen Begriffe und
  Parameter. _Avoid_: Freigabe (allein).
- **Quellzugriff**: jeder Netzzugriff eines Connectors; ein Weg nach außen.
- **Bestandsaufnahme**: Ermittlung von Vorhandenem, Veraltetem und Lücken in der eigenen Wissensbasis.
- **Forschungsfrage**, **Rechercheaufgabe**, **Rechercheaktion** (mit Aktionszustand),
  **Quellenkandidat**, **Quellenfamilie**, **Analysevermerk**, **Prüfkorb**, **Vormerkung**.
- **Bewertungsprofil**: versioniertes Schema von Qualitätskriterien für einen Quellentyp.
- **Bewertungseintrag**: Bewertung eines Kriteriums für ein Dokument (Ebene 1) oder seine Eignung als
  Beleg einer Aussage (Ebene 2), mit Methode und Grundlage. _Avoid_: Note, Score, Qualitätswert.
- **Belegeignung**: Eignung einer Belegstelle für eine bestimmte Aussage; kein Prüfvermerk.
- **Vorgesehene Verwendung**: tragend, ergänzend, Hintergrund, Interessenposition, Gegenposition,
  zurückgestellt, ungeeignet.
- **Haltegrund** und **Ergebnis**: technischer und inhaltlicher Abschluss, nie gleichgesetzt.

---

## 15. Entscheidungen F1–F12 und verbleibende Fragen

### 15.1 Übernommene Entscheidungen (Prüfung von #170)

| # | Entscheidung | Wo umgesetzt |
| --- | --- | --- |
| F1 | Ein Fall je Projekt; allgemeine Dokumentrolle nur bei fachlichem Bedarf; kein zweites Sammlungsmodell | 4.1, 5.4 |
| F2 | Eigene Berechtigung für externe Recherchezugriffe (Quellzugriff); Schutzstufe `rein_lokal` | 12.1, 12.3, ADR-075 |
| F3 | Lokales Modell als Standard; extern nur mit ausdrücklicher Freigabe, Autorisierung und Budget | 12.4, S11 |
| F4 | Nur benötigte Grundsätze zurückgestellter ADRs; keine Run-, Pack- oder Graph-Architektur | 1.2, ADR-073/074 |
| F5 | C1 zuerst; dann mit C2 verzahnt; gemeinsame Infrastruktur einmal | 13.1 |
| F6 | Strukturierte Felder maßgeblich; Markdown nur Darstellung und Export | 4.1 |
| F7 | Suchantworten nachvollziehbar und im rechtlich erlaubten Umfang speichern | 9.1, 12.5 |
| F8 | Grenzen für Installation, Bereich und Projekt | 7.3 |
| F9 | Zunächst die Bedienerin; später Rollen | 5.1 |
| F10 | Wortbudgets, konfigurierbare Formate, Denkgut-Formate als Richtwerte | 11 |
| F11 | Herkunft und Abhängigkeiten sichtbar; Unabhängigkeit beurteilt die Redaktion | 8.2 |
| F12 | Mehrere Projekte mit gemeinsamer Ressourcensteuerung | 7.3 |

### 15.2 Entscheidungen V1–V8 (zweite Prüfung von #170)

| # | Entscheidung | Wo umgesetzt |
| --- | --- | --- |
| V1 | Ausdrückliche Connector-Erlaubnis je Bereich im Bereichsmanifest, mit bestätigter Migration | 12.1, S13 |
| V2 | Außenfreigabe auch für Monitoring-Aufträge | 12.1 |
| V3 | Inhaltsfreie technische Bereichskennungen im Verbrauchsbuch; später je Mandant ein Buch, globale Grenzen bleiben durchsetzbar | 7.4 |
| V4 | Korrekturen und Rücknahmen aus Anbieterangaben und bei Bedarf weiteren vertrauenswürdigen Metadatenquellen | 6.5, 8.7 |
| V5 | Ungeklärte Abrechnung konservativ anrechnen, nie automatisch null | 7.1, 7.4 |
| V6 | Budgetgrenzen im Manifest | 7.3 |
| V7 | Nicht speicherbare Suchantworten nur als Suchhinweise im zulässigen Umfang; keine Aussagen ohne gespeichertes Original | 9.1 |
| V8 | Bereits gesendete Daten sind nicht rückholbar; dokumentierte Grenze | 12.2, 12.5 |

### 15.3 Entscheidungen E1–E5 (dritte Prüfung von #170)

| # | Entscheidung | Wo umgesetzt |
| --- | --- | --- |
| E1 | Kleine versionierte TOML-Profildateien im Paket, ohne eigene Ausführungslogik | 8.7 |
| E2 | Wissenschaftliche Bewertungsverfahren (GRADE, Cochrane) in R6 anhand der Originalreferenzen prüfen; bis dahin keine Anlehnung behaupten | 8.7, R6 |
| E3 | Crossref zuerst prüfen; weitere Metadatenquellen für Korrekturen und Rücknahmen nur bei tatsächlichem Bedarf | 6.5, R6 |
| E4 | Referenzdatensatz durch die Redaktion bewerten, nach Möglichkeit mit einer zweiten Person; Entwicklungs- und Abnahmedaten getrennt | 13.5 |
| E5 | Serverbetrieb und verteilte Ausführungssperren erst mit Schritt D; bis dahin nur lokale Dateisysteme | 7.2 |

Offene Architekturentscheidungen zum Rechercheplaner gibt es damit keine mehr; die Non-Decisions der
ADR-073–075 werden in den jeweiligen Schritten entschieden.

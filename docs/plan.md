# Plan: Monitoring öffentlicher Quellen

Stand: 17.11.2026. Ersetzt den Sanierungsplan vom 25.10.2026
([archiviert](archive/2026-11-dokumentanalyse/sanierungsplan.md)) als Arbeitsgrundlage.

## Ziel

Open Intelligence beobachtet öffentliche Quellen über ihre offiziellen Schnittstellen und
meldet einem Menschen, was zu seinen Themen und Namen neu ist oder sich geändert hat:
Bundestagsdokumente, Lobbyregister, Gerichtsentscheidungen, Unternehmens- und
Kennungsregister, später Ausschreibungen und Förderaufrufe. Jeder Treffer führt mit einem
Klick zur exakten Stelle im gespeicherten Original.

Ein Mensch prüft, was zählt. Das System erschließt, sortiert und belegt; es urteilt nicht.

Erster Anwendungsfall: **Finanzlobby** – welche Organisationen im Finanzbereich laut
Lobbyregister wie viel Aufwand treiben, für wen sie arbeiten, welche dokumentierten Kontakte
mit der Bundesregierung es gibt (Antworten auf Kleine Anfragen; Untergrenze, keine
vollständige Zählung) und welche Registerverbindungen bestehen.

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
| **Aktiv, wird weiterentwickelt** | `acquisition/` (Fetcher, Sammlung mit Versionsmarken, Connectoren DIP, Lobbyregister, NeuRIS/RII, GLEIF, SEC, LDA, FARA, Quellbedingungen); `data/` (Original-Speicher, Arbeitsbereiche, sicheres XML); `documents/` (Extraktion, Chunks, Volltext- und semantische Suche, Textabgleich `reuse.py`); `comparison/` (Vergleichsaufträge, statische HTML-Ansichten); `cases/` (Fälle: Dokumente je Fragestellung mit Rolle, Fundweg und Bestätigung, Sammeln aus DIP-Vorgang und Lobbyregister, daraus erzeugte Aufträge); `graph/` (Entitätsspeicher, FollowTheMoney); `ai/document.py`, `ai/evidence.py`, `ai/model.py`; `reports/render.py`, `reports/store.py`; `core/`, CLI, Logging, Konfiguration |
| **Eingefroren** (bleibt in `main`, wird nicht weiterentwickelt) | siehe [eingefroren.md](eingefroren.md): Goldstandard und Prüfcockpit, `evaluation/`, Berichtspipeline `report`, `analyze-original` mit Stützungsprüfung, Prüfoberfläche `review/`, `analysis/sec_role.py` |
| **Archiviert** (nicht in `main`, als `archive/*`-Tags) | Modellvergleich `bench` mit Zeilenbelegen und Abschnittsanalyse, Phase-B-Läufer `answer`, Architekturprüfung, Retrieval-Experimente E1–E9a, OpenSearch-Versuche; einzelne Teile (z. B. Zeilenbelege) werden bei Bedarf übernommen |
| **Nicht mehr verfolgte Ziele** | satzgenaue, bedeutungstreue Aussagenextraktion als Produktkern; automatische Prüfung von Sprecher und semantischer Stützung; Abdeckungsmetriken gegen einen Goldstandard als Fortschrittsmaß; Retrieval-Optimierung gegen die Gold-Fragen |

Eingefrorene Teile dürfen weiterhin benutzt werden. Änderungen daran nur, damit Tests und
Sicherheit stimmen oder wenn ein aktiver Baustein sie braucht; dann wird der Teil zuerst
wieder als aktiv eingestuft (in dieser Datei).

## Reihenfolge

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

## Erfolg

Kein Goldstandard, sondern Nutzen für die prüfende Person:

- Anteil der Treffer, die sie als relevant bewertet; übersehene Dokumente, die sie kennt.
- Minuten Prüfzeit je relevantem Treffer.
- Jede Zahl und jede Verbindung mit Quelle, Abrufdatum und exakter Stelle; Selbstangaben
  (Register) und Behauptungen in Dokumenten bleiben als solche gekennzeichnet.

## Grenzen, die bleiben

- Ein Register meldet Selbstangaben; ein Dokument berichtet; beides ist keine Feststellung.
- Treffen mit der Bundesregierung sind in Deutschland nicht systematisch veröffentlicht;
  Zählungen aus Kleinen Anfragen sind Untergrenzen.
- Personenbezogene Daten: Zweck festhalten, auf Organisationen konzentrieren, nichts
  veröffentlichen ohne eigene rechtliche Prüfung.
- Kommerzieller Mehrkundenbetrieb (Konten, Mandantentrennung nach ADR-060, Rechteklärung je
  Quelle) ist nicht Teil dieses Plans.

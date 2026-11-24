# Plan: Monitoring öffentlicher Quellen

Stand: 19.11.2026. Ersetzt den Sanierungsplan vom 25.10.2026
([archiviert](archive/2026-11-dokumentanalyse/sanierungsplan.md)) als Arbeitsgrundlage.
Begriffe wie Fassung, Vorschrift, Akteur und Übereinstimmung: [CONTEXT.md](../CONTEXT.md).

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
| **Aktiv, wird weiterentwickelt** | `acquisition/` (Fetcher, Sammlung mit Versionsmarken, Connectoren DIP, Lobbyregister, NeuRIS/RII, GLEIF, SEC, LDA, FARA, Quellbedingungen); `data/` (Original-Speicher, Arbeitsbereiche, sicheres XML); `documents/` (Extraktion, Chunks, Volltext- und semantische Suche, Textabgleich `reuse.py`); `comparison/` (Vergleichsaufträge, statische HTML-Ansichten); `cases/` (Fälle: Dokumente je Fragestellung mit Rolle, Fundweg und Bestätigung, Sammeln aus DIP-Vorgang und Lobbyregister, daraus erzeugte Aufträge); `graph/` (Entitätsspeicher, FollowTheMoney); `ai/document.py`, `ai/evidence.py`, `ai/model.py`; `reports/render.py`, `reports/store.py`; `core/`, CLI, Logging, Konfiguration |
| **Eingefroren** (bleibt in `main`, wird nicht weiterentwickelt) | siehe [eingefroren.md](eingefroren.md): Goldstandard und Prüfcockpit, `evaluation/`, Berichtspipeline `report`, `analyze-original` mit Stützungsprüfung, Prüfoberfläche `review/`, `analysis/sec_role.py` |
| **Archiviert** (nicht in `main`, als `archive/*`-Tags) | Modellvergleich `bench` mit Zeilenbelegen und Abschnittsanalyse, Phase-B-Läufer `answer`, Architekturprüfung, Retrieval-Experimente E1–E9a, OpenSearch-Versuche; einzelne Teile (z. B. Zeilenbelege) werden bei Bedarf übernommen |
| **Nicht mehr verfolgte Ziele** | satzgenaue, bedeutungstreue Aussagenextraktion als Produktkern; automatische Prüfung von Sprecher und semantischer Stützung; Abdeckungsmetriken gegen einen Goldstandard als Fortschrittsmaß; Retrieval-Optimierung gegen die Gold-Fragen |

Eingefrorene Teile dürfen weiterhin benutzt werden. Änderungen daran nur, damit Tests und
Sicherheit stimmen oder wenn ein aktiver Baustein sie braucht; dann wird der Teil zuerst
wieder als aktiv eingestuft (in dieser Datei).

## Reihenfolge

Zuerst der Strang Gesetzgebung (G1, G1b, G2, G3), danach das Monitoring ab Schritt 1. Grund: G1 baut
direkt auf Fällen und Vergleichsansicht auf, und das StromVKG liegt vollständig gesammelt vor
([Fallbeispiel](fallbeispiel-stromvkg.md)).

### Strang Gesetzgebung

| # | Schritt | Ergebnis |
| --- | --- | --- |
| G1 | Verlauf je Vorschrift, ohne Modell: Vorschriften (Artikel + §) und Anlagen je Fassung erkennen und über Fassungen zuordnen (vorgeschlagen, Unsicheres bestätigt), Zustand je Fassung, Wortvergleich, Begründung als eigene Ebene, Stellungnahmen „zitiert“ und „Wortlaut geteilt“ zeitlich einsortiert. Die Beschlussempfehlung ist keine Fassung; sie zeigt Ausschussänderungen und liefert deren Begründung. Ändernde Artikel zunächst als ein Block je Artikel | neue Seiten in der Fallansicht (`case compare`); abgenommen am StromVKG (Kostenerstattung der ÜNB, Schwarzstart-Ausnahme, Reduktionsfaktor, Kriterien für Langzeitspeicher sichtbar) und an zwei ungesehenen Gesetzen aus dem Finanzbereich: Umsetzung der Verbraucherkreditrichtlinie (DIP-Vorgang 325529) und Altersvorsorgereformgesetz (DIP-Vorgang 329543) |
| G1b | Änderungsgesetze, ohne Modell. Abnahme von G1 (#97) an Verbraucherkreditrichtlinie und Altersvorsorgereformgesetz: im Finanzbereich ändern Gesetze meist andere Gesetze, G1 zeigt dort fast nichts; daher neu entschieden (19.11.2026): Einheit in ändernden Artikeln ist die geänderte Vorschrift („BGB § 356b“, „EGBGB Artikel 247 § 6“, „KWG Anlage 2“), Inhalt sind ihre Änderungen, nicht der geltende Wortlaut; übrige Änderungen je Gesetz unter „Sonstige Änderungen“; Gesetzesnamen aus dem Artikeltitel plus gekennzeichnete Abkürzungstabelle. Zuordnung über Gesetz + Nummer; Zustände neu geändert, geändert, unverändert, Änderung entfallen, durch Maßgabe geändert. Gesetzesbeschlüsse „mit Maßgaben“ werden als Änderungen der vorherigen Fassung gelesen. Zitate geänderter Gesetze zählen; Zitate nicht geänderter Paragrafen werden als „im Entwurf nicht geändert“ gelistet; Zitate ohne Gesetzesangabe zählen nur, wenn die Stellungnahme genau ein Gesetz des Entwurfs nennt. Übersicht nach Gesetz gruppiert | entwickelt an der Verbraucherkreditrichtlinie; abgenommen am Altersvorsorgereformgesetz (DIP 329543) und am ungesehenen Standortfördergesetz (DIP 326693) |
| G2 | Inhaltliche Übereinstimmung mit lokalem Modell (`gpt-oss:20b`, keine externe Verarbeitung): „Fordert die Stellungnahme diese Änderung?“ mit Zeilenbelegen, nur für geänderte Vorschriften und ältere Stellungnahmen, die sie zitieren oder Wortlaut mit ihr teilen. Ergebnis ist ein Vorschlag; Zitatprüfung automatisch, semantische Stützung erst durch Bestätigung | Anteil bestätigter Vorschläge und Prüfzeit je Vorschlag |
| G3 | Akteursübersicht über die Fälle eines Arbeitsbereichs: je Akteur (einreichender Registereintrag, über Register-ID zusammengeführt) und Gesetz die Übereinstimmungen, getrennt nach „Wortlaut geteilt“ und „inhaltlich, bestätigt“; Auftraggeber, Mitgliedschaften, Ausgaben als Selbstangabe mit Stand; keine Personen | Übersicht, die ihre Grundmenge nennt |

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
  oder wenn ein Fehler im Escaping oder in Links mehrere Seiten zugleich trifft.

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
- Personenbezogene Daten: Zweck festhalten, auf Organisationen konzentrieren, nichts
  veröffentlichen ohne eigene rechtliche Prüfung. Ein Abgleich von Personen aus dem Register
  mit dem Entitätsspeicher ist nicht Teil von G1–G3.
- Eine Übereinstimmung zeigt, dass eine Forderung vor einer passenden Änderung stand, nicht
  wer die Änderung veranlasst hat. Gespräche, Ressortabstimmung und Änderungsanträge sind nicht
  gesammelt.
- Kommerzieller Mehrkundenbetrieb (Konten, Mandantentrennung nach ADR-060, Rechteklärung je
  Quelle) ist nicht Teil dieses Plans.

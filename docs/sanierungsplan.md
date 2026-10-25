# Sanierungsplan Open Intelligence

Stand: 25.10.2026. Gilt ab sofort als Arbeitsgrundlage und ersetzt die
Prioritäten der beendeten Phase „Investigation-Driven Development“ (IDD).

## 1. Befund

- **Code:** ca. 5.000 Zeilen in `src/`, ca. 5.000 Zeilen Tests, CI grün.
  Sorgfältig gebaut, aber jede Analysefunktion ist eine fest codierte
  Speziallösung für vorher bekannte Dokumente.
- **Dokumentation:** ca. 177.000 Wörter, 61 ADRs. Seit PR #23 (24.10.) kamen
  auf ca. 830 Zeilen Code rund 13.700 Zeilen Doku und Ausführungsprotokolle.
- **Kernproblem:** Es gibt keine KI-Verarbeitung, keinen Netzwerkabruf und
  keine Verarbeitung unbekannter Dokumente. Genau das ist aber das Produkt.

Das Produktziel ist richtig, die Grundlage ist brauchbar. Falsch war die
Steuerung: Absicherung und Protokollierung wurden wichtiger als Fähigkeiten.

## 2. Weiterverwenden

| Baustein | Datei | Rolle im Prototyp |
| --- | --- | --- |
| Quellversion, Prüfsumme, Byte-Belegstelle | `core/foundation.py` (`SourceVersion`, `SourceLocation`, `digest`) | Jede Aussage zeigt auf exakte Bytes eines Originals |
| Beleg-Prüfung vor Aufnahme | `core/admission.py` | Wird zur Prüfinstanz für KI-Ausgaben: Zitat muss im Original stehen |
| Original-Erfassung und Referenzauflösung | `data/local_sources.py` | Basis für heruntergeladene Dokumente |
| Original-Speicher (SQLite, Integritätsprüfung) | `data/persistence.py` | Speicher für abgerufene Originale |
| Sicherer XML-Parser mit Byte-Mapping | `data/lei_cdf.py` (`_safe_parser`, `_locations`) | In ein allgemeines Modul `data/xml_safe.py` herauslösen |
| Run-Protokoll, Provenienz-Records | `runtime/records.py` | Nachvollziehbarkeit, welches Modell was erzeugt hat |
| Logging, Konfiguration, CLI-Gerüst | `logging.py`, `config.py`, `cli.py` | Unverändert nutzbar |

## 3. Hart codierte Demonstrationen

Diese Teile bleiben vorerst als Regressionstests und Beispiele erhalten, werden
aber **nicht weiter ausgebaut**. Sie werden entfernt, sobald der allgemeine Weg
sie ersetzt.

- `analysis/deterministic.py`, `first_analysis.py`, `assertion_inventory.py`,
  `composition_summary.py`: Gründungsjahr-Regex auf synthetischen 37-Byte-Dateien
- `runtime/compositions.py`, `local_components.py`, `local_datasets.py`: zwei
  feste Pläne, zwei feste Packs, drei feste Testdatensätze
- `analysis/sec_role.py`, `runtime/sec_profile.py`: erste zwei Unterschriften
  eines Schedule 13D, Eingabe max. 16 KB
- `analysis/lei_reference.py`, `runtime/lei_profile.py`, `persistent_lei.py`:
  sechs fest eingebundene GLEIF-Beispieldateien
- `runtime/definition.py` und `runner.py`: je eine eigene Run-Definition pro
  Profil (`RunDefinition`, `LEIRunDefinition`, `SECRunDefinition`)

## 4. Entscheidungen, die Universalität unnötig einschränken

1. **Kein Netzwerkabruf** („never a URL fetch“). Ersetzen durch kontrollierte
   Quellen-Connectoren mit Ratenbegrenzung, Größenlimit und Speicherung des
   Originals mit Prüfsumme.
2. **Nur deterministische Test-Adapter, kein Modell.** MVP1-C erlaubt bereits
   eine austauschbare KI-Schnittstelle. Diese jetzt mit einem echten Modell
   füllen.
3. **Eine Codepfad-Familie pro Dokumenttyp.** Ersetzen durch einen allgemeinen
   Ablauf: abrufen → Text extrahieren → KI-Extraktion → Belegprüfung →
   speichern.
4. **Eingabelimits von 16 KB.** Limits pro Format auf reale Dokumente
   auslegen (MB-Bereich) und lange Texte in Abschnitte teilen.
5. **ADR-040 bis ADR-061** (Widerruf, Review-Workflows, Releases, Community
   Registry, Mandantentrennung, Backup-Lebenszyklus usw.) sind nicht falsch,
   aber für den Prototyp nicht nötig. Sie werden nicht umgesetzt und nicht
   als Blocker behandelt. Ein späteres, kurzes ADR kann sie formal als
   „zurückgestellt“ markieren. Die ADRs selbst werden nicht gelöscht.

## 5. Entfallende Dokumentationspflichten

Entfällt: Beobachtungsprotokolle pro Zyklus, Aufwandsmessungen, eingefrorene
Referenzversionen, Ausführungs-Dumps (`*.stdout`, `freeze.json`,
`measurements.json`) im Repo, Methodenstudie zu IDD, ADRs für Details
innerhalb eines Features.

Bleibt: aussagekräftige PR-Beschreibung, README aktuell halten, kurzes ADR
nur bei echten Architekturänderungen, Tests.

## 6. Zielprototyp: eine kleine, echte Recherche

```
open-intelligence research "Firmenname"
open-intelligence ask "Welche Personen sind mit Firma X verbunden?"
```

1. **Suche:** GLEIF API (`api.gleif.org/api/v1/…`, Namenssuche, LEI,
   Mutter-/Tochterbeziehungen) und SEC EDGAR (Firmensuche, Volltextsuche,
   `data.sec.gov`-Submissions; User-Agent-Header und Ratenlimit beachten).
2. **Abruf:** relevante Treffer laden, Original mit SHA-256 im bestehenden
   Original-Speicher ablegen.
3. **Text:** HTML, XML und Text in Klartext mit Rückabbildung auf
   Byte-Positionen umwandeln. PDF folgt später.
4. **KI-Extraktion:** austauschbarer Modell-Adapter (zuerst eine
   API-Anbindung, später lokales Modell auf gemieteter GPU). Ausgabe als JSON:
   Personen, Organisationen, Ereignisse, Beziehungen und Aussagen, **jeweils
   mit wörtlichem Zitat**. Keine dokumentspezifischen Regeln im Prompt.
5. **Belegprüfung (deterministisch):** Zitat wird im Original gesucht und auf
   Byte-Offsets abgebildet. Gefunden → belegte Quellaussage. Nicht gefunden →
   verworfen oder als „KI-Interpretation, unbelegt“ markiert. Hier wird
   `core/admission.py` wiederverwendet.
6. **Speicherung:** einfache SQLite-Tabellen für Entitäten, Beziehungen,
   Aussagen und Belege. Zusammenführung nur über harte IDs (LEI, CIK);
   Namensgleichheit bleibt eine Hypothese.
7. **Ergebnis und Rückfragen:** Bericht (Markdown/HTML), jede Aussage mit
   Zitat, Quelle und Prüfsumme. Rückfragen über Suche in Aussagen und Texten
   (zuerst SQLite-Volltextsuche, Embeddings später), Antworten nur mit
   geprüften Belegen.

Unterscheidbar bleibt immer: **dokumentierter Fakt aus strukturierter Quelle**
(GLEIF/EDGAR-Felder), **Aussage einer Quelle** (belegtes Zitat),
**KI-Interpretation** und **ungeprüfte Hypothese**.

## 7. Reihenfolge

| # | Schritt | Ergebnis |
| --- | --- | --- |
| 0 | Dieser PR: AGENTS.md, README, Archiv | Agent arbeitet wieder an Fähigkeiten |
| 1 | Quellen-Connectoren GLEIF + EDGAR, Abruf in den Original-Speicher | `research` lädt echte Dokumente |
| 2 | Text-Extraktion mit Offset-Mapping, sicherer XML-Parser als eigenes Modul | Unbekannte Dokumente lesbar |
| 3 | Modell-Adapter und Extraktion mit Zitatpflicht | KI erkennt Entitäten und Aussagen |
| 4 | Belegprüfung über bestehende Core-Admission | Nur belegte Aussagen gelten als belegt |
| 5 | Speicherung und Bericht | Nutzer sieht Ergebnis mit Belegen |
| 6 | Rückfragen | Nutzer kann weiterfragen |
| 7 | Praxistest mit 3–5 bisher nicht verwendeten Firmen | Ehrliche Aussage, was funktioniert |
| 8 | Betrieb auf Hetzner hinter VPN (Docker Compose) | Nutzbar für das Team |

Danach, je nach Testergebnis: PDF/OCR, Embeddings, Graph-Ansicht, weitere
Quellen, Packs als Plugin-Schnittstelle, Mehrbenutzerbetrieb.

## 8. Erfolgskriterium für Schritt 7

Kurze Tabelle in der PR-Beschreibung, kein Protokoll:

- Anzahl verarbeiteter, vorher unbekannter Dokumente
- Anzahl extrahierter Aussagen und Anteil mit gefundenem Zitat
- Stichprobe von 20 Aussagen, von Hand geprüft: korrekt / falsch / unklar
- Laufzeit und Modellkosten pro Recherche

## 9. Offene Entscheidung für den Projektinhaber

Welches Modell für Schritt 3? Empfehlung: zuerst eine API-Anbindung über den
austauschbaren Adapter, weil keine GPU nötig ist und nur öffentliche Quellen
verarbeitet werden. ADR-039 (kontrollierte externe KI-Verarbeitung) deckt das
ab. Ein lokales Modell wird danach mit denselben Testfällen verglichen.

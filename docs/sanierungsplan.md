# Sanierungsplan Open Intelligence

Stand: 25.10.2026. Gilt ab sofort als Arbeitsgrundlage und ersetzt die
Prioritäten der beendeten Phase „Investigation-Driven Development“ (IDD).

> **Nachtrag 02.11.2026:** Die Neubewertung der Recherchearchitektur
> ([docs/sanierung-2026-11/](sanierung-2026-11/README.md)) stellt fest, dass die
> Schritte 6.7 (Rückfragen über Volltextsuche) und die anschliessende Retrieval-Optimierung
> (E1–E9a) die falsche Einheit optimiert haben. Die dortigen Etappen F1–F7 haben Vorrang vor
> den Punkten „Embeddings“ und „PDF/OCR“ am Ende von Abschnitt 7. Gold v1 bleibt archiviert;
> die Qualitätsmessung wechselt auf das Aussagen- und Antwortmodell v2.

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
| Belegstellen-Prüfung | `ai/evidence.py` (ersetzt `core/admission.py`) | Prüft bei KI-Ausgaben die Quellintegrität: Das Zitat steht an den angegebenen Bytes im Original. Prüft **nicht**, ob die Aussage daraus folgt oder wahr ist |
| Original-Speicher (SQLite, Integritätsprüfung, Scopes) | `data/original_store.py`, `data/scope.py` (ersetzen `data/local_sources.py` und `data/persistence.py`) | Speicher für abgerufene und importierte Originale |
| Sicherer XML-Parser mit Byte-Mapping | `data/xml_safe.py` (`_safe_parser`, `_locations`; früher `data/lei_cdf.py`) | Für XML-Quellen mit exakten Byte-Belegstellen |
| Provenienz der Analysen | Analyse-Datei von `analyze-original` (ersetzt `runtime/records.py`) | Nachvollziehbarkeit, welches Modell was erzeugt hat |
| Logging, Konfiguration, CLI-Gerüst | `logging.py`, `config.py`, `cli.py` | Unverändert nutzbar |

## 3. Hart codierte Demonstrationen

**Stand 26.10.2026: entfernt (Phase 2B).** Connectoren, Original-Speicher,
`analyze-original` und Graph ersetzen sie. Erhalten blieb nur `analysis/sec_role.py`,
weil der SEC-13D-Importer des Graphen es nutzt. Die Liste unten ist historisch.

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
   Originals mit Prüfsumme. Nutzungsbedingungen und Einschränkungen der
   Quelle werden mit dem Original gespeichert (ADR-035/036).
2. **Nur deterministische Test-Adapter, kein Modell.** MVP1-C erlaubt bereits
   eine austauschbare KI-Schnittstelle. Diese jetzt mit einem echten Modell
   füllen, unter den Bedingungen von ADR-039.
3. **Eine Codepfad-Familie pro Dokumenttyp.** Ersetzen durch einen allgemeinen
   Ablauf: abrufen → Text extrahieren → KI-Extraktion → Belegprüfung →
   speichern.
4. **Eingabelimits von 16 KB.** Limits pro Format auf reale Dokumente
   auslegen (MB-Bereich) und lange Texte in Abschnitte teilen.
5. **ADRs für noch nicht aktivierte Fähigkeiten** werden zurückgestellt,
   nicht abgeschwächt. Das betrifft z. B. Review-Workflows (ADR-041–044),
   Releases und Veröffentlichung (045/046), externe Aktionen (047/048),
   Evaluations-Governance (049–051), Community Registry (052–054) und
   Mandantentrennung (060). Sie müssen jetzt nicht umgesetzt werden, dürfen
   aber nicht verletzt werden und gelten, sobald die Fähigkeit aktiviert wird.

**Bleibt verbindlich**, weil die Fähigkeiten aktiv sind oder mit diesem Plan
aktiviert werden: Autorisierung durch den Betreiber (Quellinhalte und
Modellausgaben gewähren keine Rechte), Quellbeschränkungen und
Zweckbindung (ADR-035/036), Kontrolle und Offenlegung externer
KI-Verarbeitung (ADR-039), Provenienz (ADR-016), Unsicherheit (ADR-033),
Widerruf abgeleiteter Information (ADR-040), Speicherung, Original-Integrität
und Löschung (ADR-058/059/061). Die Liste in `AGENTS.md` ist maßgeblich.

## 5. Entfallende Dokumentationspflichten

Entfällt: Beobachtungsprotokolle pro Zyklus, Aufwandsmessungen, eingefrorene
Referenzversionen, Ausführungs-Dumps (`*.stdout`, `freeze.json`,
`measurements.json`) im Repo, Methodenstudie zu IDD, ADRs für Details
innerhalb eines Features.

Bleibt: aussagekräftige PR-Beschreibung, README aktuell halten, kurzes ADR
nur bei echten Architekturänderungen, Tests. Sicherheits- und
Governance-Pflichten (Abschnitt 4) bleiben unverändert; nur ihre
Dokumentation wird schlanker.

## 6. Zielprototyp: eine kleine, echte Recherche

```
open-intelligence research "Firmenname"
open-intelligence ask "Welche Personen sind mit Firma X verbunden?"
```

1. **Suche:** GLEIF API (`api.gleif.org/api/v1/…`, Namenssuche, LEI,
   Mutter-/Tochterbeziehungen) und SEC EDGAR (Firmensuche, Volltextsuche,
   `data.sec.gov`-Submissions; User-Agent-Header und Ratenlimit beachten).
2. **Abruf:** relevante Treffer laden, Original mit SHA-256, Herkunfts-URL,
   Abrufzeit und Quellbeschränkungen im bestehenden Original-Speicher ablegen.
3. **Text:** HTML, XML und Text in Klartext mit Rückabbildung auf
   Byte-Positionen umwandeln. PDF folgt später.
4. **KI-Extraktion:** austauschbarer Modell-Adapter (zuerst eine
   API-Anbindung, später lokales Modell auf gemieteter GPU). Ausgabe als JSON:
   Personen, Organisationen, Ereignisse, Beziehungen und Aussagen, **jeweils
   mit wörtlichem Zitat**. Keine dokumentspezifischen Regeln im Prompt.
   Inhalte gehen nur an ein externes Modell, wenn die Quellbeschränkungen das
   erlauben und es ausdrücklich aktiviert ist. Anbieter, Modell, Konfiguration
   und übermittelte Inhalte werden protokolliert (ADR-039).
5. **Prüfung in drei getrennten Stufen**, jede wird einzeln angezeigt:
   - **Zitatprüfung (deterministisch):** Das Zitat wird im Original gesucht und
     auf Byte-Offsets abgebildet (`ai/evidence.py`; die frühere
     `core/admission.py` ist entfernt). Ergebnis: „Zitat im Original gefunden“ bzw. „nicht
     gefunden“. Das belegt nur, dass die Quelle diesen Text enthält, nicht,
     dass die extrahierte Aussage daraus folgt oder wahr ist. Ohne gefundenes
     Zitat bleibt die Aussage eine KI-Interpretation.
   - **Semantische Stützung:** Folgt die Aussage aus dem Zitat (gleiches
     Subjekt, Datum, keine verlorene Verneinung oder Einschränkung)? Im
     Prototyp „nicht bewertet“ bzw. per Stichprobe von Hand geprüft.
   - **Unabhängige Bestätigung:** Stützen unabhängige Quellen dieselbe
     Aussage? Im Prototyp nur angezeigt, wenn mehrere Quellen vorliegen; keine
     automatische Wahrheitsentscheidung.
6. **Speicherung:** einfache SQLite-Tabellen für Entitäten, Beziehungen,
   Aussagen und Belege. Zusammenführung nur über harte IDs (LEI, CIK);
   Namensgleichheit bleibt eine Hypothese.
7. **Ergebnis und Rückfragen:** Bericht (Markdown/HTML), jede Aussage mit
   Zitat, Quelle, Prüfsumme und dem Stand der drei Prüfstufen. Rückfragen
   über Suche in Aussagen und Texten (zuerst SQLite-Volltextsuche, Embeddings
   später); Antworten zitieren gefundene Belegstellen und denselben
   Prüfstand.

Unterscheidbar bleibt immer: **Angabe einer strukturierten Quelle**
(GLEIF/EDGAR-Felder, also was das Register meldet), **Aussage in einem
Dokument** (mit gefundenem Zitat), **KI-Interpretation** und **ungeprüfte
Hypothese**. Dass eine Quelle etwas meldet, macht es nicht wahr.

## 7. Reihenfolge

| # | Schritt | Ergebnis |
| --- | --- | --- |
| 0 | Dieser PR: AGENTS.md, README, Archiv | Agent arbeitet wieder an Fähigkeiten |
| 1 | Quellen-Connectoren GLEIF + EDGAR, Abruf in den Original-Speicher | `research` lädt echte Dokumente |
| 2 | Text-Extraktion mit Offset-Mapping, sicherer XML-Parser als eigenes Modul | Unbekannte Dokumente lesbar |
| 3 | Modell-Adapter und Extraktion mit Zitatpflicht | KI erkennt Entitäten und Aussagen |
| 4 | Zitatprüfung über bestehende Core-Admission, Prüfstufen im Ergebnis getrennt ausweisen | Quellintegrität geprüft; semantische Stützung und Bestätigung sichtbar offen |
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
  (Quellintegrität, kein Qualitätsmaß für sich)
- Stichprobe von 20 Aussagen mit gefundenem Zitat, von Hand geprüft: Zitat
  stützt die Aussage / stützt sie nicht / unklar
- Laufzeit und Modellkosten pro Recherche

## 9. Offene Entscheidung für den Projektinhaber

Welches Modell für Schritt 3? Empfehlung: zuerst eine API-Anbindung über den
austauschbaren Adapter, weil keine GPU nötig ist und zunächst nur öffentliche
Quellen verarbeitet werden. Die Bedingungen von ADR-039 gelten trotzdem:
ausdrückliche Freigabe, nur Inhalte, deren Quellbeschränkungen das erlauben,
und Offenlegung von Anbieter, Modell und übermittelten Inhalten. Ein lokales
Modell wird danach mit denselben Testfällen verglichen.

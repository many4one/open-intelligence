# Phase B – Methode v1.1 (ersetzt v1 vor dem ersten Modellaufruf)

Stand: 5. November 2026. **Vor jedem Modellaufruf** festgelegt. Version v1
([`../METHOD.md`](../METHOD.md), registriert am 2.11.2026) wurde **nie ausgeführt**; sie bleibt
unverändert archiviert. Die Prüfung von PR #85/#86 hat Mängel gefunden, die einen fairen Vergleich
verhindert hätten; v1.1 behebt sie und wird als neue Version geführt. Diese Datei, die
Laufkonfiguration (`run-config.json`), die Eingaben (`inputs/`) und die Prompts (`prompts/`) sind
in `SHA256SUMS` eingefroren; jeder Lauf prüft sie. Jede spätere Änderung ist v1.2 usw.

## 1. Zentrale Frage (unverändert)

Kann ein leistungsfähiges Sprachmodell die acht Originaldokumente direkt wesentlich besser
auswerten als die bisherige Suchpipeline (E8a A0, 20 Passagen zu je höchstens 3.000 Zeichen)?
Gemessen wird die Qualität der Forschungsantworten, nicht der Passagenrecall.

## 2. Änderungen gegenüber v1 und ihre Gründe

| Nr. | v1 | v1.1 | Grund |
| --- | --- | --- | --- |
| 1 | Prompts von B1/B2a enthielten Beispiele aus genau diesen Dokumenten („zurückgefordert bzw. nicht angerechnet ist nicht zurückerhalten“, „keine fiskalische Bewertung“, „Doppelzählungen möglich“, „nur abgeschlossene Fälle“); der B2b-Prompt nicht | ein gemeinsamer, domänenneutraler Kern (`prompts/core.txt`) für alle Bedingungen, dazu je Bedingung nur die Beschreibung des Materials und das Ausgabeformat | Die Beispiele stammen aus dem Referenzwissen des Aussagenkatalogs und hätten die Volltextbedingungen begünstigt (Leck, Asymmetrie); dokumentspezifische Regeln im Prompt widersprechen AGENTS.md. Ein Test prüft den gemeinsamen Kern und das Fehlen von Fachbegriffen |
| 2 | B1 beantwortet drei Fragen in einem Aufruf, B2b/B2c je Frage einen | neue Bedingung **b1q** (Volltext, je Frage ein Aufruf) und **b2a_q** (Synthese je Frage); b1 und b2a bleiben als Nebenbedingungen | trennt den Effekt „vollständiges Material“ vom Effekt „drei Fragen in einem Aufruf“ (Ausgabebudget teilen, Fragen beeinflussen sich) |
| 3 | B2a reicht alle extrahierten Aussagen ungeprüft an die Synthese | jede Aussage der Stufe 1 wird gegen ihre Seite geprüft; die Synthesebelege werden gegen die Aussagen-IDs geprüft; neue Bedingung **b2a_qv** synthetisiert nur aus geprüften Aussagen | macht sichtbar, wie viele Aussagen ungültige Zitate tragen und ob sie in die Antwort gelangen (Abschnitt 5) |
| 4 | Frage vor dem Material (B1, B2a) bzw. danach (B2b) | Frage immer nach dem Material | gleiche Anordnung in allen Bedingungen |
| 5 | „temperature wird nicht gesendet“, der F1-Code sendete aber `temperature: 0.0` (Adapter-Standard) und passte Parameter bei HTTP-400 still an | Parameter fest aus `run-config.json`: `max_completion_tokens`, JSON-Modus, `reasoning_effort: none`, keine Temperatur; eine Anpassung durch den Adapter bricht den Aufruf ab (`parameters_changed`); die gesendeten Parameter jedes Versuchs werden archiviert | Reproduzierbarkeit; `none` ist laut Anbieterdokumentation (über Drittquellen) der Standard von gpt-5.1 und wird durch die Probe geprüft (`reasoning_tokens` = 0) |
| 6 | gemeldeter Modellname musste nur mit dem angeforderten beginnen; fehlender Name wurde akzeptiert | genau `gpt-5.1` oder `gpt-5.1-JJJJ-MM-TT`; fehlender oder anderer Name, Varianten wie `gpt-5.1-chat-latest` und ein Wechsel innerhalb des Laufs brechen ab | keine stille Modellsubstitution |
| 7 | jede Bedingung ein eigener Prozess mit eigenem `--budget-usd 10` (theoretisch 40 USD) | ein Kostenbuch (Ledger) für alle Bedingungen, Wiederholungen und Läufe; Abschnitt 6 | Gesamtlimit 10 USD |
| 8 | Wiederholungen je Bedingung nacheinander | Wiederholung für Wiederholung über alle Bedingungen | bei einem Budgetstopp bleiben vollständige Wiederholungen aller Bedingungen |
| 9 | Zitatprüfung verwarf 7 von 105 nachweislich korrekten Zitaten (Schrägstrich oder echter Bindestrich am Zeilenende, laufende Kopf-/Fusszeile im Seitenübergang, kurze Tabellenzeile) | Prüfung in Stufen exact / normalized (zwei Lesarten des Zeilenendes) / loose (ohne Leerraum und Bindestriche), Seitenübergang mit bis zu 4 Fuss- und 3 Kopfzeilen entfernt; 124/124 Katalogzitate erkannt, 316/316 Fälschungen verworfen (`eval/gold/v2-draft/verify_catalogue.py --negative`) | ungleiche Fehlurteile hätten die Volltextbedingungen benachteiligt, deren Zitate häufiger über Zeilen und Seiten laufen |
| 10 | ein Fehler (z. B. ungültiges JSON) beendete den ganzen Lauf; leeres Material wurde gesendet | nicht fatale Fehler werden je Bedingung erfasst und der Lauf geht weiter; fatale (Budget, Modell, Parameter, Authentifizierung, serverseitige Kürzung) stoppen vor dem nächsten Aufruf; leeres Material wird nicht gesendet | ein Ausfall ist ein Messergebnis; Kosten nur für sinnvolle Aufrufe |
| 11 | Start per `workflow_dispatch` | Start per PR-Label (`workflow_dispatch` funktioniert erst, wenn die Datei auf dem Default-Branch liegt) | ohne Merge ausführbar |
| 12 | Manifest mit einem Sammel-Flag `external_processing_permitted` | je Dokument die gespeicherten Quellbedingungen (`permitted_operations` aus dem E7a-Release-Manifest); jeder Lauf prüft `external-process` je Dokument | ADR-039, Provenienz statt Behauptung |
| 13 | Fragen aus `eval/gold/v1/questions.json` (mit Pflichtfaktkennungen; der Runner las nur id und Wortlaut) | eigene Eingabedatei mit nur id und Wortlaut von de-1, de-3, de-4; der Runner verweigert als Holdout markierte Fragen | Leckschutz durch Daten, nicht nur durch Code |

## 3. Eingaben

| Eingabe | Herkunft | Prüfung |
| --- | --- | --- |
| 8 amtliche PDFs, 61 Seiten | Release `e7a-pdf-extraction-41468708703`, `pdf-originals.tar.gz` | Archiv-SHA-256 `53e9ae2a…c5c24` (Release-Digest = Workflow-Konstante); jede PDF gegen `inputs/pdf-manifest.json`; am 5.11. zusätzlich gegen das E7a-Release-Manifest geprüft: SHA-256, Byte-Länge, URL, DIP-MD5 stimmen für 8/8 |
| Quellbedingungen | `originals[].restrictions` im E7a-Release-Manifest | alle 8 erlauben `external-process` |
| Seitentexte | `pdftotext -layout` je Seite, Version im Laufprotokoll | SHA-256 je Seite im Laufprotokoll; keine Kürzung |
| E8a-Passagen (b2b) | Release `e8a-doc-search-dc8ccd004587`, `e8a-evidence.tar.gz`, `output/A0-<frage>-top20.json` | Archiv-SHA-256 `61f95190…4d12` |
| Fragen | `inputs/questions.json`: de-1, de-3, de-4 im Originalwortlaut, nur id und Frage | in `SHA256SUMS` |
| Referenz für B3 | `eval/gold/v2-draft/` (nie Modelleingabe) | Stand des Commits, mit dem der Lauf startet |

## 4. Bedingungen und Vergleichbarkeit

| Bedingung | Material | Aufrufe je Wiederholung | Material je Frage (Zeichen) | Ausgabe je Frage (Tokens, max.) | Rolle |
| --- | --- | ---: | ---: | ---: | --- |
| **b2b** | 20 E8a-A0-Passagen | 3 | 34.259–40.721 | 8.000 | Basis: bisherige Pipeline |
| **b2c** | ganze Seiten, Seiten-BM25 (v1-Regel, k1 1,2, b 0,75, keine Stoppliste) bis zum b2b-Budget derselben Frage | 3 | ≤ b2b (34.031–40.633) | 8.000 | budgetgleich zu b2b: Einheit Seite statt Passage |
| **b1q** | alle 61 Seiten | 3 | 187.105 | 8.000 | Obergrenze vollständiges Material |
| **b2a_q** | Aussagenlisten aus Stufe 1 (8 Aufrufe je Dokument, fragebewusst, keine Antworten) | 8 + 3 | Listen (unbekannt bis Stufe 1) | 8.000 | dokumentweise Lektüre |
| **b2a_qv** | wie b2a_q, nur Aussagen mit geprüftem Zitat | + 3 | ≤ b2a_q | 8.000 | Produktpfad |
| b2a | wie b2a_q, eine Synthese für drei Fragen | + 1 | Listen | 16.000 für 3 | Nebenbedingung (v1) |
| b1 | alle 61 Seiten, drei Fragen in einem Aufruf | 1 | 187.105 für 3 | 16.000 für 3 | Nebenbedingung (v1) |

**Hauptvergleich:** b2b gegen b2c (gleiches Budget) und gegen b1q und b2a_q (vollständiges
Material, gleicher Aufbau je Frage). **Nebenvergleiche:** b1 gegen b1q (drei Fragen in einem
Aufruf), b2a gegen b2a_q, b2a_q gegen b2a_qv (Wirkung ungeprüfter Aussagen).

Grenzen der Vergleichbarkeit, ausdrücklich:

- b1q und b2a_q sehen 4,6- bis 5,5-mal so viel Material wie b2b; sie messen eine Obergrenze und
  werden nie als budgetgleich ausgegeben. Budgetgleich ist nur b2b gegen b2c.
- b2a braucht 8 zusätzliche Aufrufe je Wiederholung; die Kosten werden je Bedingung berichtet.
- b2c benutzt die eingefrorene v1-Seitenauswahl. Sie ist schwach (für de-1 enthält sie Seite 2
  von 21/7322 nicht); das ist Teil des Ergebnisses und wird nicht nachträglich verbessert. Die
  Auswahl steht vor dem Lauf im Plan (`plan.md`).
- Alle Bedingungen nutzen dasselbe Modell, dieselben Parameter, denselben Prompt-Kern, dasselbe
  Antwortschema und dieselbe Prüfung. Aufrufe sind zustandslos; die Reihenfolge beeinflusst
  höchstens die Kosten (Prompt-Cache), nicht die Antworten.
- Drei Wiederholungen je Bedingung; berichtet werden alle, nicht die beste.

## 5. Aussagenprüfung in B2a: Experiment und späterer Produktpfad

**Im Experiment** wird jede Aussage der Stufe 1 deterministisch gegen die angegebene Seite
*ihres* Dokuments geprüft (die Dokumentangabe des Modells zählt nicht). Erfasst werden je
Dokument und Wiederholung die Anteile exact / normalized / loose / wrong_page / not_found
(`results/b2a-stage1-r<k>/summaries.json`). In der Synthese prüft der Runner jeden Beleg doppelt:
im Original (Seite) und gegen die zitierte Aussage (`ref`: `matches_statement`,
`quote_differs_from_statement`, `unknown_ref`); `evidence_on_unverified_statements` zählt
Belege, die auf einer Aussage mit ungültigem Zitat beruhen. b2a und b2a_q reichen wie in v1 alle
Aussagen weiter, damit dieser Effekt messbar ist; b2a_qv reicht nur geprüfte weiter.

**Ein produktiver Recherchepfad** würde anders arbeiten und wird nicht mit diesem Experiment
verwechselt:

1. Aussagen ohne geprüftes Zitat werden vor jeder Synthese in Quarantäne genommen und nie als
   Grundlage einer Antwort verwendet (wie b2a_qv, aber verbindlich).
2. Die Synthese verweist nur auf Aussagen-IDs; Zitat, Seite und Dokument werden aus dem
   Aussagenspeicher übernommen, nicht vom Modell wiederholt.
3. Semantische Stützung (folgt die Aussage aus dem Zitat?) wird je Aussage getrennt bewertet und
   angezeigt; Bestätigung durch unabhängige Quellen ebenfalls getrennt (AGENTS.md).
4. Aussagen werden gespeichert, mit dem Original widerrufen (ADR-040) und von Rückfragen
   wiederverwendet.

Das Experiment liefert dafür die Kennzahlen: wie viele Aussagen falsch zitiert sind, ob die
Synthese sie benutzt und ob ihr Ausschluss die Antwort verschlechtert.

## 6. Modell, Kosten, Budget

| Punkt | Festlegung |
| --- | --- |
| Modell | `gpt-5.1`; akzeptiert: genau dieser Name oder datierter Snapshot; Chat-Completions-Schnittstelle des konfigurierten Endpunkts (`OI_MODEL_BASE_URL`, Secret) |
| Parameter | `max_completion_tokens` je Bedingung (Abschnitt 4; Probe 64), `response_format: json_object`, `reasoning_effort: none`, keine Temperatur, Timeout 600 s, keine Wiederholung nach Netzwerkfehler |
| Preise | 1,25 USD Eingabe, 0,125 USD gecachte Eingabe, 10,00 USD Ausgabe je Million Tokens, übereinstimmend in mehreren Preislisten Dritter; **die offizielle Preisseite war aus der Analysesitzung nicht erreichbar** und ist vor dem Lauf vom Owner zu bestätigen. Die Rechnung verwendet immer den vollen Eingabepreis (Cache-Rabatt wird nur ausgewiesen) |
| Gesamtlimit | 10 USD für alle bezahlten Anfragen von Phase B zusammen (Probe, Lauf, Wiederholungsläufe) |
| Vor jeder Anfrage | Worst Case = Eingabezeichen / 2 + 500 Tokens zum Eingabepreis + maximale Ausgabetokens zum Ausgabepreis; passt er nicht in den Rest, wird nichts gesendet |
| Nach jeder Anfrage | gemeldete Tokens zum vollen Preis; ohne Usage-Angabe oder bei unbekanntem Ausgang (Netzwerkfehler, Timeout) der Worst Case; HTTP-Fehler 0 |
| Laufübergreifend | jedes Ledger liegt als Release-Asset vor (Platzhalter vor der ersten Anfrage); der nächste bezahlte Lauf summiert alle geschlossenen Ledger; ein nicht geschlossenes blockiert, bis der Owner den tatsächlichen Betrag in `ledger-adjustments.json` einträgt |
| Startsperre | ein Lauf startet nur, wenn Probe plus eine vollständige Wiederholung im Worst Case in den Rest passen (3,51 USD) |
| Plan | 76 Anfragen (Probe + 3 × 25); Worst Case 10,53 USD, grobe realistische Schätzung 4,11 USD; je Wiederholung Worst Case 3,51 USD. Weil der Worst Case aller drei Wiederholungen das Limit übersteigt, kann die dritte Wiederholung unvollständig bleiben; der Ledger verhindert jede Überschreitung |

Worst Case je Wiederholung nach Bedingung (USD): b2b 0,32 · b2c 0,32 · b1q 0,60 · Stufe 1 0,78 ·
b2a_q 0,48 · b2a_qv 0,48 · b2a 0,24 · b1 0,28.

## 7. Ablauf

1. **Trockenlauf** (Label `run-phase-b-dry`): Tests, Prüfsummen, Release-Assets, Katalogprüfung,
   Plan mit Kosten und B2c-Auswahl, kostenfreie Metadatenabfrage `GET /models/gpt-5.1`.
2. **Probe** (Label `run-phase-b-probe`, nur Owner): genau eine Chat-Anfrage mit den
   registrierten Parametern, < 0,01 USD. Bestanden, wenn HTTP 200, gemeldeter Name zulässig,
   Parameter unverändert, Usage gemeldet, `reasoning_tokens` 0 oder nicht gemeldet, Antwort
   `{"ok": true}`. Erst diese Anfrage zeigt, dass der Endpunkt das Modell über Chat Completions
   annimmt; ein Eintrag in der Modellliste genügt nicht.
3. **Lauf** (Label `run-phase-b`, nur Owner, nach bestandener Probe): erneut die Probe als erste
   Anfrage, dann alle Bedingungen.

## 8. Ausgaben und Archiv

Je Lauf ein Prerelease `phase-b-<modus>-<run_id>-<attempt>` mit `phase-b-results.tar.gz`
(Laufkontext mit Konfiguration und Hashes, Ledger, Probe, Plan, je Anfrage ein Archivsatz mit
gesendeten Parametern, Nachrichten-Hashes und vollständiger Antwort, Ergebnisse je Bedingung und
Wiederholung, `summary.md`), `PHASE-B-SHA256SUMS` und `budget-ledger.json`; zusätzlich ein
Actions-Artefakt (90 Tage). Vor dem Veröffentlichen sucht der Workflow den Schlüssel im
Ergebnisverzeichnis und bricht ab, wenn er ihn findet.

## 9. Bewertung (B3)

Wie v1, Abschnitt 6: automatisch nur Zitat-, Zahlen-, Budget- und Modellprüfung; fachliche
Bewertung durch Menschen gegen den Aussagenkatalog v2 (Stand des Startcommits, nach der Prüfung
vom 5.11.2026, `REVIEW-2026-11-05.md`). Ein Modell bewertet nie seine eigene Antwort als
alleinige Instanz. Holdout-Fragen H1–H5 werden in Phase B nicht verwendet.

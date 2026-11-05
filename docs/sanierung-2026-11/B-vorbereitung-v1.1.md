# Phase B – Vorbereitung und Absicherung (Stand 5.11.2026)

Prüfung und Korrektur von PR #85 (Diagnose) und #86 (Runner F1) vor dem ersten bezahlten
Modellaufruf. Methode: [`experiments/sanierung/phase-b/v1.1/METHOD.md`](../../experiments/sanierung/phase-b/v1.1/METHOD.md).
Kein bezahlter Aufruf fand statt.

## Status (aktualisiert 5.11.2026, zweite Prüfung)

**Phase B ist technisch ausführbar. Es fehlt nur deine bewusste Freigabe der Probe**, und die
geht nur von deinem Rechner mit einem Schlüssel, den kein Agent und kein Workflow erreichen kann
([Anleitung](../../experiments/sanierung/phase-b/v1.1/owner-run/README.md)).

| Voraussetzung | Stand |
| --- | --- |
| Eingaben (8 PDFs, E8a-Passagen) | geprüft: Release-Digests, 8/8 PDF-Digests gegen das E7a-Release-Manifest, DIP-MD5, URLs; alle 8 erlauben laut gespeicherten Quellbedingungen `external-process`; Seitentexte gleich der Referenz `owner-run/page-text-sha256.json` (Poppler 24.02, Ubuntu 24.04) |
| Methode v1.1 | unverändert, `SHA256SUMS` geprüft |
| Preise | vom Owner gegen die offizielle Modellseite bestätigt: 1,25 / 0,125 / 10,00 USD je Mio. Tokens, gleich `run-config.json` ([Bestätigung](../../experiments/sanierung/phase-b/v1.1/owner-run/price-confirmation.json)); die Analysesitzung kann die Seite nicht lesen, der Trockenlauf protokolliert, was der Runner dort findet |
| Modell bekannt | `GET /models/gpt-5.1` (kostenfrei): HTTP 200, `id` gpt-5.1, Endpunkt `api.openai.com` |
| Chat Completions, JSON-Modus, `reasoning_effort: none` | zeigt erst die Probe; ein Listeneintrag genügt nicht |
| Bezahlter Weg | nur `owner_run.sh`, Schlüssel ausserhalb von GitHub; der Workflow hat keinen bezahlten Job |
| Budget | ein Ledger, 10 USD gesamt, 0 USD bisher; Reservierung vor jeder Anfrage; Sperre gegen parallele Läufe |

## Korrekturen gegenüber #85/#86

| Punkt | Befund | Korrektur |
| --- | --- | --- |
| Kostenbudget | jede Bedingung lief mit eigenem `--budget-usd 10` (zusammen bis 40 USD) | ein Ledger über alle Bedingungen, Wiederholungen und Workflow-Läufe; Worst-Case-Prüfung vor jeder Anfrage; unbekannter Ausgang und fehlende Usage zum Worst Case; Ledger als Release-Asset vor der ersten Anfrage; nicht geschlossene Ledger blockieren; Startsperre, wenn nicht einmal eine Wiederholung sicher passt |
| Modellidentität | fehlender Modellname wurde akzeptiert; `gpt-5.1-chat-latest` hätte als `gpt-5.1` gegolten; `--no-strict-model` | nur exakt oder datierter Snapshot; fehlend, abweichend oder Wechsel im Lauf = Abbruch; Option entfernt |
| Request-Parameter | Methode sagte „keine Temperatur“, Code sendete 0.0; der Adapter passte Parameter bei HTTP-400 still an | Parameter aus der Konfiguration, ab dem ersten Versuch gesendet, je Versuch archiviert; Anpassung = Abbruch |
| B2a-Aussagen | ungeprüft an die Synthese weitergereicht | Prüfung jeder Aussage auf ihrer Seite, Referenzprüfung der Synthesebelege, neue Bedingung b2a_qv (nur geprüfte); Unterschied zum Produktpfad in v1.1, Abschnitt 5 |
| Versuchsdesign | B1 mit drei Fragen in einem Aufruf gegen B2b/B2c je Frage; Frage mal vor, mal nach dem Material; Prompts mit Fachhinweisen nur für B1/B2a | b1q und b2a_q je Frage als Hauptvergleich, b1/b2a als Nebenbedingung; Frage immer nach dem Material; gemeinsamer neutraler Prompt-Kern (Test prüft das) |
| Zitatprüfung | 7 von 105 korrekten Zitaten verworfen | 124/124 erkannt, 316/316 Fälschungen verworfen |
| Fehlerbehandlung | erster Fehler beendete alles; leeres Material wurde bezahlt gesendet | nicht fatale Fehler je Bedingung; fatale stoppen; leeres Material wird nicht gesendet |
| Start | `workflow_dispatch` nur vom Default-Branch möglich, also ohne Merge nicht startbar | Trockenlauf per PR-Label; bezahlte Anfragen nur über `owner_run.sh` auf dem Rechner des Owners mit einem Schlüssel ausserhalb von GitHub (Abschnitte 7 und 8 der Methode gelten für den Ausführungsweg nicht mehr, alles andere an v1.1 bleibt) |
| Leckschutz | Fragen kamen aus der Gold-v1-Datei (mit Pflichtfaktkennungen) | eigene Fragedatei mit id und Wortlaut; Holdout-Sperre; Tests gegen Verweise auf den Katalog im Runner und im bezahlten Job |
| Katalog v2 | Selbstbezüge, Zahlen ohne Zitat, Schlussfolgerungen im Aussagetext, Widerspruch 54/55 für dieselbe Umfrage nicht benannt, ein falscher Eintrag in einer Pflichtgruppe, 16 inkonsistente Labels | 45 Korrekturen ([Review](../../eval/gold/v2-draft/REVIEW-2026-11-05.md)) |

## Befund vor dem Lauf: Was steht überhaupt im Material?

Modellfreie Diagnose nach dem Einfrieren der Methode (`eval/gold/v2-draft/input_coverage.py`,
Ergebnis `input-coverage-phase-b-v1.1.json`): Für wie viele Pflichtgruppen enthält das Material
einer Bedingung die vollständige Belegeinheit (alle Zitate einer Aussage)?

| Frage | b2b (E8a-Passagen) | b2c (Seiten, gleiches Budget) | Volltext (b1q, b1, b2a) |
| --- | ---: | ---: | ---: |
| de-1 | 4/7 | 3/7 | 7/7 |
| de-3 | 4/5 | 1/5 | 5/5 |
| de-4 | 2/4 | 3/4 | 4/4 |

Der B2b-Eingabe fehlen für de-1 die laufenden Fälle 2024, die 4,8-Mrd.-Meldesumme mit ihren
Vorbehalten und die Regierungsposition „nicht seriös abschätzbar“; für de-4 die Grenze der
Zahlungserfassung und der Fall Warburg. Diese Pflichtgruppen kann ein Modell aus b2b nicht
belegt beantworten, wie gut es auch liest. Die eingefrorene Seitenauswahl von b2c ist bei de-1
und de-3 noch schwächer. Das ist eine Obergrenze der Eingabe, keine Messung der Antworten; die
Antwortqualität misst erst B3.

## Start

Die frühere Startanweisung per Label ist zurückgezogen: Labels und Workflows können keine
bezahlten Anfragen mehr auslösen. Der Trockenlauf bleibt per Label `run-phase-b-dry` (kostenfrei).
Probe und Hauptlauf startest du getrennt mit `owner_run.sh`
([Anleitung](../../experiments/sanierung/phase-b/v1.1/owner-run/README.md)).

### Sicherheitsmodell

| Angriff oder Fehler | Schutz | Art |
| --- | --- | --- |
| Agent setzt ein Label oder löst einen Workflow aus | kein bezahlter Job im Workflow; kein Phase-B-Schlüssel in GitHub | technisch |
| Agent pusht einen eigenen Workflow, der ein Secret benutzt | der Phase-B-Schlüssel ist kein Secret; das alte Repository-Secret `OI_MODEL_API_KEY` bleibt aber erreichbar, bis du es löschst oder entwertest | technisch für Phase B, **offen** für das alte Secret |
| Code ändert sich zwischen Prüfung und Lauf | das Skript führt nur die angegebene SHA aus (Export per `git archive`), prüft Prüfsummen und Seitentexte; der Hauptlauf verlangt eine bestandene Probe derselben SHA | technisch |
| zwei Läufe parallel | Sperr-Release `phase-b-lock`, das nur angelegt werden kann, wenn es nicht existiert | technisch |
| Abbruch mitten im Lauf | Worst-Case-Reservierung vor jeder Anfrage; Platzhalter-Ledger vor der ersten Anfrage; nicht geschlossenes Ledger blockiert, bis du den Betrag einträgst | technisch |
| Netzwerkfehler, 429, 5xx | jede Anfrage genau einmal; 5xx und Timeout zum Worst Case gebucht, Lauf stoppt | technisch |
| Hauptlauf ohne eigene Freigabe | eigener Aufruf, eigener Bestätigungssatz, erneute Schlüsseleingabe | technisch (Schlüssel) |
| Ledger wird verfälscht (Releases sind für den Agenten schreibbar) | harte Projektgrenze bei OpenAI | providerseitig, vom Owner einzurichten |

## Kosten

| | USD |
| --- | ---: |
| Probe (Worst Case) | 0,002 |
| eine Wiederholung aller sieben Bedingungen (Worst Case) | 3,51 |
| drei Wiederholungen (Worst Case) | 10,53 |
| drei Wiederholungen (grobe realistische Schätzung) | 4,11 |
| Gesamtlimit | 10,00 |

Der Worst Case rechnet 2 Zeichen je Token und volle Ausgabelimits; deutsche Texte haben eher
3–4 Zeichen je Token, und Antworten liegen erfahrungsgemäss weit unter 8.000 Tokens. Reicht das
Budget nicht für die dritte Wiederholung, stoppt der Ledger vor der Anfrage, die nicht mehr
sicher passt; vollständige Wiederholungen aller Bedingungen bleiben erhalten.

## Bekannte Einschränkungen

- Annahme des Modells über Chat Completions, JSON-Modus und `reasoning_effort: none` ungeprüft bis zur Probe.
- Die Preisbestätigung stammt vom Owner; die Analysesitzung konnte die offizielle Seite nicht lesen.
- Das Projektlimit bei OpenAI ist laut Dokumentation hart, die Durchsetzung kann aber leicht verzögert sein; es gab Berichte über reine Benachrichtigungen. Vor dem Lauf in der Oberfläche prüfen.
- Die Zahlenprüfung ist ein Hinweis für Menschen: ein Datum „31.12.2024“ in der Antwort gegen
  „31. Dezember 2024“ im Zitat wird gemeldet.
- Die Zitatprüfung „loose“ ignoriert Leerraum und Bindestriche; sie wird getrennt ausgewiesen.
- Die Seitenauswahl von b2c ist bewusst die eingefrorene, schwache v1-Regel.
- Relevanzlabels des Katalogs sind Vorschläge eines Prüfers; Owner-Adjudikation steht aus.
- Kein Seed: Antworten können zwischen Wiederholungen streuen; dafür drei Wiederholungen.
- Prompt-Cache kann spätere Anfragen günstiger machen; gerechnet wird ohne Rabatt.

## Lokale Modelle später (Ollama auf Apple Silicon)

Die Schnittstelle bleibt modellunabhängig: Modell und Parameter stehen nur in der
Laufkonfiguration, der Endpunkt in der Umgebung. Ein Beispiel liegt in
`experiments/sanierung/phase-b/v1.1/run-config.ollama.example.json`; ein Test prüft einen
lokalen Lauf ohne Preise.

Nötige Anpassungen, keine Codeänderung:

| Punkt | Einstellung |
| --- | --- |
| Endpunkt | `OI_MODEL_BASE_URL=http://localhost:11434/v1` und derselbe Wert in `OI_TRUSTED_MODEL_ENDPOINTS`; dann ist keine externe Verarbeitung im Spiel und `--allow-external` entfällt |
| Modellname | genau so, wie Ollama ihn meldet (`qwen3:32b`), `accept_reported: exact` |
| Parameter | `token_parameter: max_tokens`, `reasoning_effort: null`, Temperatur ausdrücklich setzen (die Standards unterscheiden sich je Modelfile), Timeout 3.600 s |
| Kontextfenster | Ollama kürzt zu lange Eingaben still auf sein Kontextfenster. `OLLAMA_CONTEXT_LENGTH` (oder `num_ctx` im Modelfile) auf mindestens 81.920 setzen (b1q: rund 60.000 Eingabe- plus 8.000 Ausgabetokens); der Runner bricht ab, wenn der Server deutlich weniger Prompt-Tokens meldet, als die Zeichenzahl erwarten lässt (`input_truncated_by_server`) |
| Kosten | `prices_usd_per_mtok: null`, `budget.total_usd: null`; das Ledger zählt Tokens und Zeit |
| Speicher | 32B-Modell in 4-Bit rund 20 GB plus KV-Cache für 80k Tokens; ein Mac mit 64 GB ist für b1q nötig, b2b/b2c (rund 13.000 Tokens) und b2a Stufe 1 (höchstens rund 20.000 Tokens) laufen mit weniger |

Fairer Vergleichsplan:

1. Dieselben eingefrorenen Eingaben, Prompts, Fragen, Bedingungen und Prüfungen wie v1.1;
   eine eigene Konfiguration je Modell mit eigener Prüfsumme (v1.1-local-<modell>), keine
   Prompt-Anpassung je Modell.
2. Reihenfolge nach Kontextbedarf: b2b und b2c zuerst, dann b2a, dann b1q und b1; ein Modell,
   das an der Kontextgrenze scheitert, liefert für diese Bedingung „fehlgeschlagen“, nicht
   gekürzt.
3. Je Modell drei Wiederholungen; protokolliert werden Modell-Digest (`ollama show`),
   Quantisierung, Kontextlänge, Hardware (Chip, Arbeitsspeicher), Laufzeit und Tokens je Sekunde.
4. Bewertung mit denselben B3-Bögen gegen denselben Katalogstand; GPT-5.1 ist Referenz, nicht
   Bewertungsinstanz.
5. Holdout-Fragen H1–H5 erst, wenn eine Variante eingefroren ist, und dann einmal je Modell.

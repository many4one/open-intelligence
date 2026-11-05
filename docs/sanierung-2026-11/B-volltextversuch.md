# Phase B – Direkter Volltextversuch mit GPT-5.1: Stand und Blocker

> **Stand 5.11.2026:** Methode ersetzt durch v1.1, Status, Kosten und Startanweisung in
> [B-vorbereitung-v1.1.md](B-vorbereitung-v1.1.md). Der folgende Text beschreibt v1.

Vollständig registrierte Methode, Prompts, Eingabemanifest und Prüfsummen:
[`experiments/sanierung/phase-b/`](../../experiments/sanierung/phase-b/METHOD.md). Dieses
Dokument fasst zusammen, was vorbereitet ist, was fehlt und was die Ergebnisse bedeuten werden.

## 1. Vorbereitet

| Baustein | Stand |
| --- | --- |
| Eingaben | acht amtliche PDFs aus Release `e7a-pdf-extraction-41468708703`, Archiv und Einzel-Digests geprüft (`inputs/pdf-manifest.json`); E8a-A0-Top-20-Ausgaben aus Release `e8a-doc-search-dc8ccd004587`, Archiv geprüft |
| Fragen | de-1, de-3, de-4 im Originalwortlaut |
| Bedingungen | B1 direkt (alle 61 Seiten, ein Aufruf), B2a zweistufig (acht Einzelanalysen, dann Synthese), B2b Retrieval (E8a-A0-Passagen), B2c dokumentzentriert bei gleichem Zeichenbudget wie B2b (ganze Seiten) |
| Budgets | Volltext 187.105 Zeichen (Seitentexte ohne Seitenumbruchzeichen) (≈ 55.000 Tokens) gegen 34.259–40.721 Zeichen je Frage in B2b: Faktor 4,6–5,5, ausgewiesen, nicht gleichgesetzt; B2c stellt den budgetgleichen Vergleich her |
| Prompts | vier feste Prompts (`prompts/`), SHA-256 in `SHA256SUMS`; Ausgabeschema JSON mit Antwort, Belegliste (Dokument, Seite, wörtliches Zitat, Sprecher), Widersprüchen/Zeitständen, Nichtbeantwortbarem |
| Modell | `gpt-5.1`, gemeldeter Modellname wird protokolliert; kein stiller Ersatz; Kontext 400k, Ausgabe bis 128k, Preise 1,25 / 10,00 USD je Mio. Tokens (vor dem Lauf gegen die Anbieterseite zu prüfen) |
| Unabhängige Referenz (B3) | Aussagenkatalog v2 mit 62 Aussagen und 105 im PDF geprüften Zitaten, geschrieben vor jedem Modellaufruf ([`eval/gold/v2-draft/`](../../eval/gold/v2-draft/README.md)) |
| Bewertung | deterministisch: Zitat auf Seite, Zahlen in Belegen, Budget, Modell, Kosten; fachlich: must-/should-Abdeckung, falsche Aussagen, Überinterpretationen, Prüfpunkte, Stichprobe semantische Stützung – menschlich, Richtermodell nur zur Vorbefüllung |
| Kosten | ≈ 4,50 USD je vollständigem Lauf (drei Wiederholungen × vier Bedingungen), Obergrenze 10 USD |
| Ausführung | GitHub Actions `workflow_dispatch` mit `confirm=RUN`; Runner in Phase F1 (zweiter Draft-PR) |

## 2. Blocker

In dieser Analysesitzung existieren keine Modellzugangsdaten; ein Aufruf aus der Sitzung wäre
zudem ein unkontrollierter Modellaufruf. Das Repository hat Secrets für einen
OpenAI-kompatiblen Endpunkt (`OI_MODEL_BASE_URL`, `OI_MODEL_API_KEY`, `OI_MODEL_A`,
`OI_MODEL_B`), deren Modellbelegung aus dem Repository nicht hervorgeht; der vorhandene
Workflow `report-api-check.yml` rechnet mit Preisen für `gpt-5.4-mini` und `gpt-5.4`. Ob der
Endpunkt `gpt-5.1` ausliefert, muss der Projektinhaber bestätigen.

Erforderlich für den Start: (1) Bestätigung von Endpunkt und Modell `gpt-5.1`, (2) Freigabe
des Kostenbudgets (10 USD Obergrenze), (3) Freigabe der externen Verarbeitung der acht
amtlichen Dokumente (DIP-Bedingungen erlauben sie; ADR-039 verlangt die ausdrückliche
Freigabe), (4) Start des Workflows. Der Versuch wird nicht durch ein anderes Modell ersetzt.
Ersatzweise kann der Owner denselben Runner mit einem anderen Modell starten; das Ergebnis
hiesse dann nicht „GPT-5.1-Versuch“, sondern trüge den gemeldeten Modellnamen.

## 3. Was die Ergebnisse bedeuten werden

| Beobachtung | Schluss |
| --- | --- |
| B1/B2a erfüllen deutlich mehr must-Gruppen als B2b, mit 100 % geprüften Zitaten und ohne falsche Aussagen | Die Passagenauswahl ist der Engpass; Option 2 (Dokumentlektüre) wird umgesetzt; Fenster-Retrieval nur noch zur Dokumentauswahl |
| B2c (ganze Seiten, gleiches Budget) schlägt B2b | Die Seite ist auch bei knappem Budget die bessere Einheit; das 3.000-Zeichen-Fenster entfällt |
| B1/B2a nicht besser als B2b | Der Engpass liegt in Antworterzeugung oder Bewertung, nicht in der Auswahl; zuerst dort ansetzen |
| viele nicht gefundene Zitate in B1 | Das Modell paraphrasiert oder halluziniert Belege; die Zitatprüfung muss im Produkt zwingend vor der Veröffentlichung stehen (ist in `reports/pipeline.py` so vorgesehen) |
| falsche Zahlenzuordnung bei Tabellen in B1, nicht in B2a | Dokumentweise Lektüre mit Aussagenextraktion ist der Volltextlektüre vorzuziehen |

Die Hypothese des Prüfers vor dem Versuch, zur späteren Kontrolle festgehalten: B2a wird am
besten abschneiden (vollständig, prüfbare Aussagen), B1 ähnlich mit mehr Zitatfehlern, B2b
wird mehrere must-Gruppen verfehlen (de-1: Vorbehalte der 4,8 Mrd., Rückstellungen; de-3:
Regierungsposition „nicht abschätzbar“; de-4: Zahlungseingangsgrenze), B2c liegt zwischen
B2b und B1. Trifft die Hypothese nicht zu, wird das berichtet.

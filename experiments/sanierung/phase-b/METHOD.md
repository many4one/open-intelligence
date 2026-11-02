# Phase B – Volltextversuch mit GPT-5.1: registrierte Methode

Stand: 2. November 2026, **vor jedem Modellaufruf** festgelegt. Änderungen an Fragen,
Prompts, Bedingungen, Modell oder Bewertung nach dem ersten Lauf sind eine neue
Versuchsversion (B-v2 …), nie eine stille Korrektur. Dieses Dokument und die Prompts in
`prompts/` werden mit ihren SHA-256 im Lauf-Protokoll (`run-context.json`) festgehalten.

## 1. Zweck und zentrale Frage

Kann ein leistungsfähiges Sprachmodell die acht Originaldokumente direkt wesentlich besser
auswerten als die bisherige Suchpipeline (E8a, 20 Passagen zu je höchstens 3.000 Zeichen)?
Gemessen wird nicht die Wiederauffindbarkeit von Goldstellen, sondern die Qualität der
Forschungsantwort: welche zentralen Aussagen richtig erfasst, welche verfehlt, welche falsch
oder überinterpretiert sind, ob Zahlen richtig zugeordnet und Quellenangaben korrekt sind.

## 2. Eingaben

| Eingabe | Herkunft | Prüfung |
| --- | --- | --- |
| 8 amtliche PDFs, 61 Seiten | Release `e7a-pdf-extraction-41468708703`, Asset `pdf-originals.tar.gz` | Archiv-SHA-256 `53e9ae2a25be097553194b7ca74f0248d3fee3d94129577a168dae13cd4c5c24`; jede PDF gegen die Digests in `inputs/pdf-manifest.json` |
| Seitentexte | `pdftotext -layout -f N -l N` je Seite (Poppler; Version wird protokolliert) | SHA-256 je Seitentext im Lauf-Protokoll; keine Kürzung, keine Bereinigung ausser Entfernen von Formfeeds |
| E8a-Retrievalausgabe | Release `e8a-doc-search-dc8ccd004587`, Asset `e8a-evidence.tar.gz`, Dateien `output/A0-<frage>-top20.json` | Archiv-SHA-256 `61f951909c44f3e9c26725c7b7cf4efbabf59e7f3319127680d8a4b5793c4d12` |
| Fragen | `eval/gold/v1/questions.json`, Originalwortlaut de-1, de-3, de-4 | bytegleich |
| Unabhängiger Aussagenkatalog (B3-Referenz) | `eval/gold/v2-draft/aussagenkatalog.jsonl`, geschrieben vor jedem Modellaufruf | Commit-Zeitpunkt |

PDF-Digests (aus dem Release-Archiv nachgerechnet):

| Drucksache | Seiten | SHA-256 (Anfang) |
| --- | ---: | --- |
| 20/12988 | 2 | `f4091f67f13979b8…` |
| 20/14011 | 2 | `331f97d132ba34ed…` |
| 20/14669 | 20 | `a29e90978bb9f0a8…` |
| 21/226 | 2 | `af4beef8f35f4053…` |
| 21/2720 | 4 | `e2b84d39a57c6305…` |
| 21/548 | 8 | `444a02641b6368e0…` |
| 21/7322 | 4 | `e1c3539f29c0010d…` |
| 21/915 | 19 | `57f057d92b6493a0…` |

Volltext aller acht Dokumente (Layout-Text): **187.105 Zeichen (Seitentexte ohne Seitenumbruchzeichen)**, geschätzt 50.000–60.000
Tokens. Die E8a-A0-Top-20-Ausgaben umfassen 36.986 (de-1), 34.259 (de-3) und 40.721 (de-4)
Zeichen. **Der Volltext ist also das 4,6- bis 5,5-fache Budget der Retrievalausgabe.** Beide
werden nie als gleiches Budget ausgegeben; Bedingung B2c stellt den budgetgleichen Vergleich her.

## 3. Modell

- Angefordert: OpenAI `gpt-5.1` über die Chat-Completions-Schnittstelle (vorhandener Adapter
  `ai/model.py`, `OI_MODEL_BASE_URL`, `OI_MODEL_API_KEY`). Der vom Dienst gemeldete Modellname
  (`model` in der Antwort, z. B. ein datierter Snapshot) wird je Aufruf protokolliert. Beginnt
  er nicht mit `gpt-5.1`, bricht der Lauf ab: **kein stiller Modellersatz.**
- Dokumentierte Grenzen (Stand der Recherche vom 2.11.2026, vor dem Lauf gegen die
  Preisseite des Anbieters zu bestätigen): Kontextfenster 400.000 Tokens, maximal 128.000
  Ausgabetokens, Preis 1,25 USD je Mio. Eingabetokens und 10,00 USD je Mio. Ausgabetokens.
  Der grösste Einzelaufruf (B1: alle 61 Seiten) liegt bei etwa 60.000 Eingabetokens, also weit
  unter dem Fenster. Der Runner misst die Zeichenzahl jedes Aufrufs und **kürzt nie**; passt
  eine Eingabe nicht, wird der Aufruf verweigert und protokolliert.
- Parameter: `temperature` wird nicht gesendet (Anbieter-Default), `response_format`
  JSON-Objekt, `max_completion_tokens` 16.000 (B1, B2a-Synthese) bzw. 8.000 (übrige).
- Wiederholungen: jede Bedingung dreimal (r1–r3), um die Streuung sichtbar zu machen. Es wird
  nicht die beste Wiederholung berichtet, sondern alle.

## 4. Bedingungen

| Bedingung | Eingabe an das Modell | Prompt | Budget je Frage |
| --- | --- | --- | --- |
| **B1 direkt** | alle acht Dokumente, alle Seiten, mit Seitenmarkern `=== 21/915 Seite 3 ===`, plus alle drei Fragen in einem Aufruf | `prompts/b1_direct.txt` | 187.105 Zeichen (Seitentexte ohne Seitenumbruchzeichen) für drei Fragen |
| **B2a zweistufig** | Stufe 1: je Dokument ein Aufruf mit allen Seiten → Aussagenliste mit Zitaten; Stufe 2: alle acht Listen plus Fragen → Synthese | `prompts/b2_document_summary.txt`, `prompts/b2_synthesis.txt` | Stufe 1 187.105 Zeichen (Seitentexte ohne Seitenumbruchzeichen) gesamt; Stufe 2 die Listen |
| **B2b Retrieval (E8a A0)** | je Frage die 20 archivierten E8a-A0-Passagen unverändert, mit Dokument und Seiten | `prompts/b2b_retrieval_passages.txt` | 34.259–40.721 Zeichen |
| **B2c dokumentzentriert, budgetgleich** | je Frage ganze PDF-Seiten, ausgewählt durch ein eingefrorenes Seiten-BM25 (Rang nach Frage-Wortlaut, k1 = 1,2, b = 0,75, Wörter ab zwei Zeichen, keine Stoppliste, keine Goldkenntnis; `research/reading.py`), in Rangfolge aufgenommen, solange die Seite in das verbleibende Zeichenbudget der B2b-Ausgabe derselben Frage passt; eine zu grosse Seite wird übersprungen, die nächste geprüft | `prompts/b2b_retrieval_passages.txt` (Seiten als Passagen) | höchstens das B2b-Budget |

B2b ist die bisherige Pipeline-Ausgabe (Poppler-Chunks, BM25, Top 20). B2c prüft, ob bei
gleichem Budget die Seite als Einheit der 3.000-Zeichen-Passage überlegen ist. B1 und B2a
prüfen die Obergrenze bei vollständigem Kontext.

## 5. Ausgabeschema und Nachprüfung

Alle Bedingungen liefern JSON mit `answer_markdown`, einer `evidence`-Liste (Dokument, Seite,
wörtliches Zitat, Sprecher) und `not_answerable`. Deterministisch geprüft werden:

1. **Zitatprüfung:** jedes Zitat wird im Seitentext der angegebenen Seite gesucht (exakt,
   dann mit der Äquivalenzregel aus `ai/evidence.py`: typografische Anführungszeichen und
   Bindestriche gleichgesetzt, Leerraum zusammengefasst, Trennstriche am Zeilenende
   entfernt). Ergebnis je Zitat: `exact` / `normalized` / `wrong_page` (anderswo im Dokument
   gefunden) / `not_found`.
2. **Zahlenprüfung:** jede Zahl im Antworttext muss in einem der zitierten Belege dieser
   Antwort vorkommen (Regel wie `reports/pipeline.py`), sonst `unsupported_number`.
3. **Budget- und Modellprüfung:** Zeichen und Tokens je Aufruf, gemeldeter Modellname,
   Kosten nach `OI_MODEL_PRICES`.

Das sind Quellintegritätsprüfungen. Sie zeigen nicht, dass die Aussage aus dem Zitat folgt
oder wahr ist.

## 6. Bewertung (B3)

Referenz ist der unabhängige Aussagenkatalog (`eval/gold/v2-draft/`), geschrieben aus den
Originalen vor dem Lauf. Je Bedingung, Wiederholung und Frage wird ein Bewertungsbogen
(`scoring/<bedingung>-<r>-<frage>.json`) ausgefüllt:

| Feld | Messung | Wer |
| --- | --- | --- |
| `must_groups_covered` | Pflichtgruppen aus `questions.json`, deren Aussage richtig (Wert, Stichtag, Sprecher) und mit nachgeprüftem Beleg genannt ist | Mensch; ein Richtermodell darf vorbefüllen, der Eintrag ist eine menschliche Entscheidung |
| `should_statements_covered` | wie oben für should-Aussagen | Mensch |
| `wrong_statements` | Aussagen, die den Dokumenten widersprechen, Zahlen falsch zuordnen oder Sprecher vertauschen | Mensch |
| `overinterpretations` | Aussagen, die über die Belege hinausgehen (z. B. Verdachtsvolumen als Schaden) | Mensch |
| `quotes_verified` | aus der deterministischen Zitatprüfung | automatisch |
| `numbers_supported` | aus der Zahlenprüfung | automatisch |
| `answer_quality_checks` | die Prüfpunkte in `questions.json` (Zeitstände, Widersprüche, Beantwortbarkeitsgrenze) je erfüllt/nicht erfüllt | Mensch |
| `semantic_support_sample` | Stichprobe von mindestens 10 Belegen je Bedingung: stützt das Zitat die Aussage? | Mensch |

Ein Modell bewertet nie seine eigene Antwort als alleinige Instanz. Automatisch messbar sind
nur Zitat-, Zahlen-, Budget- und Modellprüfung; alles andere ist eine fachliche Bewertung, die
im Bericht als solche gekennzeichnet wird. Gold v1 wird **nicht** zur Bewertung herangezogen;
ein Vergleich mit v1-Kennzahlen wäre ein Kategorienfehler (Passagenrecall vs. Antwortqualität).

## 6a. Runner

Der Befehl `open-intelligence answer` (Paket `research/`, Draft-PR F1) führt jede Bedingung
aus, prüft Eingaben (Manifest-Digests), Budget und gemeldeten Modellnamen, verweigert
Kürzungen, protokolliert jeden Aufruf (`run-context.json`) und schreibt je Wiederholung
`result.json` mit der Zitat- und Zahlenprüfung sowie `answers.md`. Der Workflow
`.github/workflows/research-phase-b.yml` startet ihn nur mit `confirm=RUN`.

## 7. Kosten, Freigabe, Protokoll

- Kostenschätzung je vollständigem Lauf (3 Wiederholungen × 4 Bedingungen, Preise oben):
  B1 ≈ 3 × 0,25 USD, B2a ≈ 3 × 0,70 USD, B2b ≈ 3 × 0,25 USD, B2c ≈ 3 × 0,25 USD, zusammen
  **etwa 4,50 USD**; harte Obergrenze im Runner 10 USD (`OI_MODEL_PRICES`, Budgetprüfung vor
  jedem Aufruf). Gemessene Kosten werden aus den gemeldeten Tokenzahlen nachgerechnet.
- Erforderliche Konfiguration: Repository-Secrets `OI_MODEL_BASE_URL`, `OI_MODEL_API_KEY`
  (vorhanden für andere Workflows) und ein Endpunkt, der `gpt-5.1` ausliefert.
  `OI_ALLOW_EXTERNAL_MODEL=1` ist erforderlich, weil der Anbieter ausserhalb der
  Vertrauensgrenze liegt (ADR-039). Die Quellen sind amtliche Werke (§ 5 UrhG), ihre
  DIP-Nutzungsbedingungen erlauben die Verarbeitung; das wird im Lauf-Protokoll vermerkt.
- Ausführung nur in GitHub Actions über `workflow_dispatch` mit der Eingabe `confirm=RUN`
  und dem Modellnamen; nie aus einer Agentensitzung. Alle Anfragen und Antworten, Prompts,
  Eingabe-Hashes, Tokenzahlen, Laufzeiten und Kosten werden als Artefakt und als Release
  gesichert, ohne Zugangsdaten.
- **Blocker am 2.11.2026:** In der Analysesitzung existieren keine Modellzugangsdaten. Ob die
  vorhandenen Repository-Secrets einen Endpunkt mit `gpt-5.1` bezeichnen, ist aus dem
  Repository nicht ersichtlich (die bestehenden Workflows rechnen mit `gpt-5.4`-Preisen).
  Der Versuch ist vollständig vorbereitet und wird erst nach Freigabe des Projektinhabers
  gestartet.

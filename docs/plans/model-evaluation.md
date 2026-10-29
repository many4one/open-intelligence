# Modellintegration, Modellvergleich und Streamlit-Teststeuerung – Architekturprüfung und Umsetzungsplan

Stand 29.10.2026, Basis `main` (b2be2b8). Es geht um zwei Aufträge des Owners vom 29.10.: die Modellintegration mit systematischer Evaluation sowie die Streamlit-WebUI als Teststeuerzentrale.

**Status: Vorschlag zur Review.** Es gibt noch keinen Code, keine API-Aufrufe und keine Kosten. Bezüge: #48 (Berichte), #49 (Retrieval-Diskussion), #51 (Gold-Evaluation), #52 (Streamlit), #53 (Embedding-Profile).

## 1. Vorhandener Stand

| Baustein | Stand | Fundstelle |
| --- | --- | --- |
| Embedding-Schnittstelle | Duck-Typing, nicht formalisiert: jedes Objekt mit `info`, `encode_documents`, `encode_query` funktioniert; heute nur das lokale `Encoder` (sentence-transformers). | `documents/embeddings.py`, `documents/service.py` (`embed`, `_ranked_semantic`) |
| Speicherung der Vektoren | **ein** Modell je Index. Ein Modellwechsel löscht alle Vektoren (`use_embedding_model(..., replace=True)`), eine Neuverarbeitung ebenso (Kaskade). Die Modell-Kennung enthält weder Prefixe noch Tokenlimit. | `documents/index.py`; Befunde 1–3 in #53 |
| Sprachmodell-Adapter | OpenAI-kompatibel (`POST /chat/completions`). Er passt Parameter an (`max_tokens` ↔ `max_completion_tokens`, Temperatur, JSON-Modus), loggt keinen Schlüssel, folgt keinen Redirects und kennt Preisangaben aus der Konfiguration (`OI_MODEL_PRICES`). Eine **Responses-API** wird nicht unterstützt. | `ai/model.py` |
| Externe Übertragung | Öffentliche Quellen (DIP, NeuRIS, LDA …) erlauben `EXTERNAL_PROCESS`, aber nur mit ausdrücklicher Zustimmung des Operators je Lauf (`--allow-external`, Offenlegung im Ergebnis). **`documents embed` prüft heute nur READ+PROCESS**, weil es bisher nur lokale Modelle gab. | `acquisition/common.py`, `ai/cli.py`, `documents/service.py` |
| Messung | Gold-Datensatz, Messung der Stufen, Recall@5/10/20, Fakten- und Mindestfaktenabdeckung, Precision-Untergrenze, Ränge je Belegstelle; Qwen-Baseline gemessen (Kommentar 6485979505). | #51: `scripts/evaluate_gold.py`, `eval/gold/v1` |
| Ranglisten | `compare_search.py` (Volltext oder semantisch/hybrid, bis 50 Treffer). Volle Chunk-Texte in der Ausgabe. | `scripts/compare_search.py` |
| Berichte | Pipeline mit Zitatprüfung, semantischer Prüfung und Freigabe nur gestützter Aussagen; noch nicht gemergt. | #48: `reports/` |
| Oberfläche | Streamlit lesend über die Autorisierung; Bewertungen append-only; Export. Noch keine Teststeuerung. | #52: `review/` |

Daraus folgt:

1. Ohne die Profile aus #53 würden OpenAI-Vektoren im selben Index die Qwen-Vektoren **löschen**.
2. Eine externe Einbettung muss dieselbe Freigabe- und Offenlegungslogik bekommen wie `analyze-original`.
3. Die Messung steht schon (#51) und wird nicht neu gebaut.

## 2. Korpus und Kosten für Phase A (ohne API gemessen)

Grundlage ist der eingefrorene Korpus `corpus-2026-10-26`: 201 Dokumente, 4 451 Chunks. Eingebettet wird `document_text(heading_path, text)`, das sind 5 070 008 Zeichen bzw. 5 168 618 UTF-8-Bytes (größter Chunk 3 000 Zeichen).

- **Tokens:** Für deutschen Text sind etwa 1,3–1,7 Mio. Tokens zu erwarten. Eine **beweisbare Obergrenze** liefern die UTF-8-Bytes: Ein BPE-Token umfasst mindestens ein Byte, also höchstens 5,17 Mio. Tokens. Das Budget wird gegen diese Obergrenze geprüft, die tatsächliche Abrechnung kommt aus `usage` der API-Antwort.
- **Preise** kommen nur aus einer versionierten Preisdatei (`config/model-prices.json`, mit Datum und Quelle), die der Owner vor dem Lauf bestätigt. Nach meinem Wissensstand (2024) kostete `text-embedding-3-large` 0,13 USD und `-small` 0,02 USD je 1 Mio. Tokens. Daraus ergäben sich für den ganzen Korpus etwa 0,20 bzw. 0,03 USD, höchstens 0,67 bzw. 0,10 USD. **Das sind keine geprüften Preise.**
- **Abfragen:** 3 Fragen je Modell, vernachlässigbar.
- **Grenzen der API:** höchstens 8 191 Tokens je Eingabe (Chunks liegen weit darunter), Batches nach Anzahl und Tokens begrenzt.

## 3. Zielarchitektur (klein, austauschbar)

```text
config/models.json          Modellkatalog: Provider, Zweck, Parameter, Endpunkt-ENV, Schlüssel-ENV (nie der Schlüssel)
config/model-prices.json    versionierte Preise (Datum, Quelle, USD je 1 Mio. Tokens)
src/open_intelligence/
  providers/                (neu, schmal)
    embeddings.py           EmbeddingProvider-Protokoll; LocalSentenceTransformer (bisheriges Encoder) und OpenAIEmbeddings
    chat.py                 Verweis auf ai/model.py (OpenAI-kompatibel), ggf. Responses-API als zweite Klasse
    catalog.py              Katalog laden, Modell nach Name auflösen, Verfügbarkeit prüfen (GET /models, kostenfrei)
  evaluation/               (neu)
    runs.py                 Lauf = feste Konfiguration -> run_id (Digest), Verzeichnis, Fortschritt, Fortsetzen
    budget.py               Schätzung, Obergrenze, Freigabe-Datensatz, Budgetprüfung je Batch (im Backend)
    runner.py               python -m open_intelligence.evaluation run RUN_DIR (eigener Prozess, nicht in Streamlit)
  review/                   (#52) wird Teststeuerzentrale: Seiten "Modelle", "Neuer Test", "Läufe", "Vergleich"
```

**EmbeddingProvider** (formalisiert, was heute schon so benutzt wird):
- `profile`: Identität wie in #53, ergänzt um `provider`, `endpoint_host`, `dimensions_requested`, `encoding_format` und `api_model_reported`.
- `encode_documents(texts) -> (vectors, usage)` und `encode_query(text) -> (vector, usage)`.
- `external: bool`.

Für OpenAI gibt es **keine pinbare Revision**. Das Profil sagt das ausdrücklich (`revision: "provider-managed, not pinned"`). Vergleiche über längere Zeit gelten daher nur als „gleiche Konfiguration“, nicht als „gleiche Gewichte“.

**Getrennte Speicherung, sofort und ohne Schemaänderung:** Jede Embedding-Variante bekommt für Phase A eine **eigene Kopie des Index** (`<experiments>/indexes/<profile_id>/documents.sqlite3`, aus dem eingefrorenen Korpus kopiert). Das verlangt der Auftrag („getrennte persistente Indizes“), Qwen bleibt unberührt, und die Messung aus #51 läuft unverändert. Die Profile im selben Index (#53 Teil A) bleiben das Ziel für den Alltag, sind aber keine Voraussetzung für Phase A.

**Externe Einbettung:** Ein externer Provider bettet nur Chunks ein, deren Originale aktuell `READ+PROCESS+EXTERNAL_PROCESS` erlauben. Zusätzlich braucht es eine ausdrückliche Zustimmung im Lauf: `--allow-external` bzw. die Freigabe in der UI. Jeder Lauf protokolliert Anbieter, Modell, Anzahl der Texte, Zeichen und Tokens; Texte und Schlüssel werden nicht protokolliert. Private Arbeitsbereiche sind ausgeschlossen, solange ihre Dateien nicht beim Import für externe Verarbeitung freigegeben wurden.

**Schlüssel:** Der Provider `openai` liest `OPENAI_API_KEY`, der Katalog nennt nur den Variablennamen. Der Schlüssel erscheint nie in Logs, Laufverzeichnissen, Exporten oder Fehlermeldungen; das prüft ein Test mit einem Fake-Schlüssel.

## 4. Kostenfreigabe und Budget (im Backend durchgesetzt)

1. **Schätzung** aus den konkreten Eingaben: Anzahl der Texte, Zeichen, Byte-Obergrenze und optional Tokenizer-Schätzung, mal Preis aus der Preisdatei, mal Reserve für Retries (Standard +20 %).
2. **Freigabe-Datensatz** (append-only, `<experiments>/approvals.jsonl`): `approval_id`, `run_config_digest`, Preisdatei-Digest, Schätzung, **Limit in USD**, Zeit, Owner. Ändern sich Modell, Korpus, Parameter, Preisdatei oder die Schätzung, ändert sich der Digest, und die Freigabe gilt nicht mehr.
3. **Runner:** startet nur mit gültiger Freigabe für genau diesen Digest. Vor jedem Batch prüft er `bisherige Kosten (aus usage) + Obergrenze des nächsten Batches <= Limit`, sonst hält er an (Status `budget_stopped`). Fehlt `usage` in einer Antwort, zählt die Byte-Obergrenze. Retries zählen mit.
4. **Kein doppelter Aufruf:** Jeder Batch hat eine stabile Nummer, das Ergebnis wird **vor** dem nächsten Aufruf in die Index-Kopie geschrieben (eine Transaktion), und ein Lockfile verhindert zwei Runner je Lauf. Streamlit startet den Runner als eigenen Prozess und liest nur den Fortschritt (`progress.jsonl`, `state.json`). Neu-Rendern der Seite ruft nichts auf. Fortsetzen nach Abbruch ist dieselbe `run_id` und überspringt fertige Chunks (wie heute beim CPU-Etappenlauf).

## 5. Streamlit als Teststeuerzentrale (Erweiterung von #52, keine zweite Oberfläche)

| Priorität | Seite | Inhalt |
| --- | --- | --- |
| 1 | Modelle | Katalog mit Zweck, Parametern und Preis (mit Datum). Knopf „Verfügbarkeit prüfen“ (`GET /models`, kostenfrei) zeigt je Modell verfügbar / nicht verfügbar / Schlüssel fehlt. Lokales Qwen mit Pfad und Prüfsumme. |
| 1 | Neuer Test | Korpus (Liste eingefrorener Korpora), Gold-Version und Status (vorläufig/bestätigt), Fragen, Testtyp, Modelle, Ranking-Verfahren, k-Werte. Vorbelegt mit den bisherigen Standardwerten. Dann „Kosten schätzen“ → Tabelle → Limit eingeben → „Freigeben und starten“ (getrennte Bestätigung, Hinweis auf externe Übertragung mit Anbieter und Datenmenge). |
| 2 | Läufe | Status, Fortschritt, Kosten bisher, Abbrechen (Signal an den Runner), Fortsetzen. |
| 2 | Vergleich | Modelle nebeneinander: Recall@5/10/20/50, Fakten, Mindestfakten, Precision-Untergrenze, Ränge der Kernbelege (G13, G43, G19, G25, G26 …), Kosten und Laufzeit; Beispiele „A findet, B nicht“. |
| 3 | Prüfung | Frage → Treffer → Chunk → Original → Beleg (vorhanden aus #52), Bewertung, Gold-Adjudikation, später Berichte. |

Der Server läuft weiter nur auf 127.0.0.1 und kennt einen Owner. Für den Start „ohne Terminal“ auf dem Mac gibt es eine einmalige Installation (ein Skript) und danach eine doppelklickbare `Open Intelligence.command` im Programmordner. Eine echte macOS-App ist nicht nötig.

## 6. Phasen

**Phase A – Embedding-Vergleich:**
1. Qwen-Baseline sichern; der Index liegt bereits als Artefakt vor.
2. `GET /models` und ein kostenfreier Konfigurationstest.
3. Smoke-Test mit 20 Chunks (< 0,01 USD; Freigabe).
4. Kostenschätzung für den ganzen Korpus mit `text-embedding-3-large` (1024 Dimensionen) und Freigabe.
5. Lauf und Messung mit #51, zusätzlich Recall@50.
6. Dasselbe mit `-small`.
7. Bericht: bestätigte Verbesserungen, vorläufige Beobachtungen, offene Probleme, Beispiele.

Dimensionen werden über den API-Parameter `dimensions` gesetzt und sind Teil des Profils. 3072 Dimensionen sind eine eigene Variante (A4).

**Phase B – Kandidatentiefe und Reranking:** Zuerst ein diagnostischer Lauf mit 200 statt 50 Kandidaten je Variante: Liegen G13, G43, G19, G25 und G26 im Pool? Nur wenn ja, ein Vorschlag (Cross-Encoder lokal oder LLM-Relevanzurteil) auf einer **festen** Kandidatenmenge, zur Review vor der Implementierung.

**Phase C – Sprachmodelle:** Eingefrorene Belegstellen, ein Berichtsauftrag, identische Prompts für C1–C5. Die Bewertung nutzt die Prüfungen aus #48 (Zitat, semantische Stützung, Freigabe nur gestützter Aussagen) und eine Prüfung gegen die Mindestfakten und Prüfregeln (Rückforderung ≠ Zahlung usw.). **Voraussetzung: #48 ist reviewt.** Modelle, die nur über die Responses-API erreichbar sind oder Parameter ablehnen, werden als Fehler dokumentiert und nicht ersetzt; ein Responses-Adapter wäre ein eigener kleiner Schritt.

## 7. PR-Folge

| PR | Inhalt | Voraussetzung |
| --- | --- | --- |
| M1 | `providers/` (EmbeddingProvider, OpenAIEmbeddings mit Fake-Server-Tests), Modellkatalog, Preisdatei, Verfügbarkeitsprüfung, externe Freigabe beim Einbetten | – |
| M2 | `evaluation/` (Läufe, Budget, Freigaben, Runner, getrennte Index-Kopien) und Anschluss an `evaluate_gold measure` | #51 im Review akzeptiert (Messcode) |
| M3 | Streamlit-Seiten Modelle, Neuer Test, Läufe | #52, M1, M2 |
| M4 | Vergleichsseite und Export für Reviews (Austauschformat aus #53/C, ohne Texte) | M3 |
| – | Phase-A-Läufe (kostenpflichtig, einzeln freigegeben) | M2 (CLI) oder M3 (UI) |
| M5 | Reranking-Vorschlag | Phase A |
| M6 | Berichtsmodellvergleich | #48, Phase A/B |

#53 Teil A (Profile im selben Index) läuft unabhängig davon weiter und ersetzt später die Index-Kopien.

## 8. Entscheidungen des Owners (29.10.2026)

1. Phase A über **getrennte Index-Kopien je Modell**, ohne auf #53 Teil A zu warten.
2. Der Korpusinhalt (öffentliche Bundestags-, Gerichts- und LDA-Texte des eingefrorenen Korpus) darf an OpenAI übertragen werden, mit Freigabe je Lauf. Private Arbeitsbereiche sind ausgeschlossen. Das ersetzt die frühere Vorgabe „keine OpenAI-Embeddings“ für diesen Auftrag.
3. Die ersten kostenpflichtigen Tests laufen **per Befehl**, die UI-Teststeuerung folgt danach.
4. Preise: Claude trägt sie von der offiziellen Preisseite ein, der Owner bestätigt sie vor dem Lauf.

**Preise, vom Owner am 29.10.2026 bestätigt.** Abruf am 29.10.2026, USD je 1 Mio. Tokens, Standard (nicht Batch):

| Modell | Eingabe | Eingabe (Cache) | Ausgabe | Quelle |
| --- | ---: | ---: | ---: | --- |
| text-embedding-3-large | 0,13 | – | – | developers.openai.com/api/docs/models/text-embedding-3-large |
| text-embedding-3-small | 0,02 | – | – | developers.openai.com/api/docs/models/text-embedding-3-small |
| gpt-6.1-sol | 2,00 | 0,10 | 10,00 | developers.openai.com/api/docs/pricing |
| gpt-6-astra | 10,00 | 1,00 | 50,00 | developers.openai.com/api/docs/pricing |
| gpt-6-luna | 0,10 | 0,01 | 0,50 | developers.openai.com/api/docs/pricing |
| gpt-5.1, gpt-5.4-mini | nicht in der Haupttabelle gefunden | | | vor Phase C im Dashboard prüfen |

Die Phase-A-Kosten für den ganzen Korpus liegen damit bei etwa 0,17–0,22 USD (`large`) bzw. 0,03–0,04 USD (`small`). Harte Obergrenze: 0,67 bzw. 0,10 USD.

# Modellintegration, Modellvergleich und Streamlit-Teststeuerung – Architekturprüfung und Umsetzungsplan

Stand 29.10.2026, Basis `main` (b2be2b8). Es geht um zwei Aufträge des Owners vom 29.10.: die Modellintegration mit systematischer Evaluation sowie die Streamlit-WebUI als Teststeuerzentrale.

**Status:** Fassung 3, überarbeitet nach zwei Reviews von ChatGPT (29.10.2026, siehe Abschnitt 10). M0 ist aus Architektursicht freigabefähig; M1/M2 erst nach den Präzisierungen dieser Fassung. Es gibt noch keinen Code, keine API-Aufrufe und keine Kosten. Die Owner-Entscheidungen vom 29.10. (Abschnitt 9) bleiben unverändert.

## 1. Vorhandener Stand

| Baustein | Stand | Fundstelle |
| --- | --- | --- |
| Embedding-Schnittstelle | Duck-Typing (`info`, `encode_documents`, `encode_query`); heute nur das lokale `Encoder` (sentence-transformers). | `documents/embeddings.py`, `documents/service.py` (`embed`, `_ranked_semantic`) |
| Speicherung der Vektoren | **ein** Modell je Index. Ein Modellwechsel löscht alle Vektoren (`use_embedding_model(..., replace=True)`), eine Neuverarbeitung ebenso (Kaskade). Die Modell-Kennung enthält weder Prefixe noch Tokenlimit. | `documents/index.py`; Befunde 1–3 in #53 |
| Sprachmodell-Adapter | OpenAI-kompatibel (`POST /chat/completions`). Er passt Parameter an (`max_tokens` ↔ `max_completion_tokens`, Temperatur, JSON-Modus), loggt keinen Schlüssel und folgt keinen Redirects. Eine Responses-API wird nicht unterstützt. | `ai/model.py` |
| Externe Übertragung | Öffentliche Quellen (DIP, NeuRIS, LDA …) erlauben `EXTERNAL_PROCESS`, aber nur mit ausdrücklicher Zustimmung je Lauf. **`documents embed` prüft heute nur READ+PROCESS.** | `acquisition/common.py`, `ai/cli.py`, `documents/service.py` |
| Messung | Gold-Datensatz, Stufen, Recall@5/10/20, Fakten- und Mindestfaktenabdeckung, Precision-Untergrenze, Ränge je Belegstelle; Qwen-Baseline gemessen. | #51 |
| Ranglisten | `compare_search.py`, bis 50 Treffer, volle Chunk-Texte in der Ausgabe | `scripts/compare_search.py` |
| Berichte | Zitatprüfung, semantische Prüfung, Freigabe nur gestützter Aussagen; nicht gemergt | #48 |
| Oberfläche | Streamlit lesend über die Autorisierung, Bewertungen append-only, Export; keine Teststeuerung | #52 |

Daraus folgt:
- Ohne Trennung würden OpenAI-Vektoren die Qwen-Vektoren löschen.
- Externe Einbettung braucht die Freigabe- und Offenlegungslogik von `analyze-original`.
- Die Messung aus #51 wird wiederverwendet, nicht neu gebaut.

## 2. Geprüfte Abhängigkeiten

| PR | Geprüfter Stand | Was genutzt wird | Status |
| --- | --- | --- | --- |
| #51 Gold-Evaluation | `31621da` | `scripts/evaluate_gold.py` (`measure`, `verify-pdfs`), `eval/gold/v1` mit `MANIFEST.sha256`, Workflow `gold-eval.yml`, Qwen-Messung (Kommentar 6485979505), Artefakt `gold-semantic-index-32ca0eb0417a62b3-Qwen_Qwen3-Embedding-0.6B` | Draft, Gold nicht finalisiert |
| #52 Streamlit | `4def1a8` | `review/sources.py`, `review/ratings.py`, `review/app.py` | Draft |
| #53 Embedding-Profile | `8ddaa2e` + Entwurf (Kommentar 6470729244) | Profil-Identität (Abschnitt 3 übernimmt die Felder); Teil A ersetzt später die Index-Kopien | Draft, ChatGPT-Review offen |
| #48 Berichte | `21423b1` | `reports/pipeline.py` (Zitat- und Stützungsprüfung, Freigabe gestützter Aussagen) | Draft, Voraussetzung für Phase C |

Ändert sich einer dieser Stände, prüft der jeweilige Schritt seine Abhängigkeit neu und nennt den neuen Commit.

## 3. Modellprofile und Identität

Für jede Embedding-Variante gibt es drei getrennt geführte Teile. Nur die ersten beiden bestimmen die Vergleichbarkeit.

**a) Logische Embedding-Identität**, `profile_id` = SHA-256 über kanonisches JSON:

| Feld | Beispiel OpenAI | Beispiel Qwen |
| --- | --- | --- |
| `provider`, `endpoint` (Host und Pfad) | `openai`, `api.openai.com/v1/embeddings` | `local`, – |
| `model` (angefordert) | `text-embedding-3-large` | `Qwen/Qwen3-Embedding-0.6B` |
| `revision` | `provider-managed, not pinned` | voller Commit + `files_digest` |
| `input_preparation` | `oi-embedding-input/v1` (`heading_path`, Zeilenumbruch, Text; keine Kürzung: Eingaben über dem Limit sind ein Fehler) | dto. |
| `document_prefix`, `query_prefix` | `""`, `""` | Manifest |
| `max_input_tokens` | 8 191 (API-Grenze) | effektive `max_seq_length` |
| `dimensions_requested` | 1024 | – (fest) |
| Aufrufparameter | `encoding_format: float`, sonst keine | – |
| `vector_format` | float32 little-endian, L2-normalisiert durch uns | dto. |
| `similarity` | Kosinus = Skalarprodukt normierter Vektoren | dto. |

**b) Daten-Identität:**
- `input_digest` = SHA-256 über die sortierte Liste `(chunk_id, sha256(Eingabetext))` aller eingebetteten Dokumenttexte, außerdem die Snapshot-Kennung (Abschnitt 4).
- `query_input_digest` = SHA-256 über die sortierte Liste `(question_id, sha256(query_prefix + Fragetext))` der tatsächlich eingebetteten Abfragen.
- Die Variante heißt `variant_id = sha256(profile_id, input_digest, snapshot_id)`. Ein Lauf enthält zusätzlich `query_input_digest`.

**Fragevektoren** werden je Lauf gespeichert (kanonische Bytes, SHA-256, `query_input_digest`). Alle Varianten eines Vergleichs werden in **derselben Umgebung** gerankt: gleicher Rechner und gleiche Bibliotheksversionen, bei Qwen auch dasselbe Gerät. Die Umgebung (CPU-Modell, Kerne, Gerät, torch- und sentence-transformers-Version) steht im Lauf. Grund ist eine **beobachtete Umgebungsabhängigkeit**, deren genaue Ursache nicht nachgewiesen ist (M0, #56). Mit denselben Dokumentvektoren, demselben Modell und denselben Bibliotheken ergaben Fragen, die auf AMD EPYC 7763 eingebettet wurden, andere Ränge ab Platz 3 als die Baseline: Die Kosinuswerte weichen um bis zu 0,003 ab. Das gilt auf 6 Rechnern und bei beiden Thread-Einstellungen, und dort jeweils identisch. Auf AMD EPYC 9V45 war alles bitgenau gleich. Vermutet wird der Unterschied der CPU-Rechenkerne (z. B. AVX-512), das ist nicht belegt. Ein Ergebnis `PASS-NOT-BIT-IDENTICAL` ist deshalb nie dasselbe wie eine exakte Reproduktion der Ränge.

**Vektorprüfsummen** werden immer über die **kanonisch gespeicherten Bytes** berechnet (float32 little-endian, nach unserer L2-Normalisierung, Reihenfolge nach `chunk_id`), nie über die JSON-Antwort der API.

**c) Ausführung und Metadaten** (protokolliert, nicht Teil der Identität):
- Batchgröße, Timeout, Retry-Regeln, Client-Version, Gerät (bei lokal).
- Je Aufruf: `dimensions_returned` (muss gleich `dimensions_requested` sein, sonst Abbruch), das vom API gemeldete `model`, `usage`, `x-request-id`, die Verarbeitungszeit und das Datum.

**Nicht pinbar:** OpenAI-Modelle werden ausdrücklich als `provider-managed, not pinned` geführt. Gleiche `profile_id` heißt dort „gleiche Konfiguration“, nicht „gleiche Gewichte“.

**Drift-Prüfung:** Ein fester Kontrollsatz wird je Variante beim ersten Lauf gesichert: 32 Eingabetexte aus dem Snapshot, deterministisch ausgewählt (je der erste Chunk der 8 Gold-Dokumente und 24 nach `chunk_id`-Hash), plus die 3 Fragen. Gesichert werden die kanonischen Vektorbytes und ihre SHA-256. Jeder spätere Lauf bettet den Kontrollsatz zuerst erneut ein und bewertet die Abweichung auf drei Ebenen:

1. Bytes exakt gleich (SHA-256).
2. Kosinus je Text. Unter 0,9999 wird gewarnt und der Lauf gestoppt, bis der Owner entscheidet. Die Schwelle ist vorläufig und wird nicht gegen die Gold-Labels eingestellt.
3. **Ranglisten:** Die neuen Frage-Vektoren werden gegen die gespeicherten Korpusvektoren derselben Variante gerankt und mit der gesicherten Top-10 je Frage verglichen. Gemessen werden die Überschneidung der Top-10 und die Rangverschiebungen. Berichtet wird das als Auswirkung, ohne Gold-Bezug.

## 4. Vergleichbarkeit der Indizes (M0)

- **Ein Snapshot:** Alle Varianten stammen aus dem eingefrorenen Release `corpus-2026-10-26` (`corpus.tar` SHA-256 `32ca0eb0…`). Je Variante wird `documents.sqlite3` kopiert. Es gibt keine erneute Extraktion und kein erneutes Chunking; der Runner ruft `documents process` nie auf.
- **Maschineller Nachweis** vor jedem Test (`evaluation verify-comparable`). Ohne Übereinstimmung startet kein Lauf, der Bericht wird im Lauf gespeichert. **Vor jeder Evaluation** wird zusätzlich je Variante geprüft:
  - Jeder Chunk hat genau einen Vektor dieses Profils (vollständige Belegung, keine verwaisten Vektoren).
  - Alle Vektoren haben die Profil-Dimension, sind endlich und normiert.
  - Die Prüfsumme über die kanonischen Vektorbytes ist protokolliert. Verglichen werden:

  | Prüfung | Grundlage |
  | --- | --- |
  | Chunks | Digest über sortierte `(chunk_id, sequence, sha256(text), heading_path, pages, kinds, text_start, text_end, byte_start, byte_end)` |
  | Dokumente und Erfassungen | Digest über `documents` und `captures`, ohne Embedding-Tabellen |
  | Fragen | Digest von `questions.json` |
  | Gold-Version | `MANIFEST.sha256` von `eval/gold/v1` |
  | Retrieval-Parameter | Digest über Modi, `limit`, RRF `k`, Kandidaten je Liste, Stoppwortliste und Code-Commit |

- **Qwen-Baseline unverändert und dauerhaft:** Der Qwen-Index liegt bisher nur als Artefakt mit 14 Tagen Aufbewahrung vor (bis etwa 12.11.2026). M0 sichert ihn **vor Ablauf** als eigenes Release, z. B. `eval-baseline-qwen-2026-10-29`. Das Release enthält Index, Ranglisten, `results.json`, Modell-Manifest und SHA256SUMS. Danach wird er nur noch gelesen.
- **Wiederherstellungstest** (Teil von M0, im CI):
  1. Release herunterladen und Prüfsummen prüfen.
  2. Vergleichbarkeit gegen den Korpus-Snapshot und vollständige Vektorbelegung prüfen.
  3. Mit dem gesicherten Modell die semantischen und hybriden Ranglisten neu berechnen. Sie müssen den gesicherten gleichen; CPU-Gleitkomma-Abweichungen werden als Rangvergleich berichtet.
  4. Die Messung mit #51 muss dieselben Kennzahlen liefern.
  5. Bestanden ist der Test, wenn Daten, alle Kennzahlen und die Top-10-Mengen gleich sind (Owner-Entscheidung 29.10.2026). Abweichungen in Reihenfolge und Scores werden immer berichtet.

## 5. Kosten, Freigabe und Budget (im Runner durchgesetzt)

**Schätzung (Phase A):** Eingebettet wird `document_text(heading_path, text)` aus 4 451 Chunks, 5 070 008 Zeichen, 5 168 618 UTF-8-Bytes.
- Erwartet sind 1,3–1,7 Mio. Tokens.
- Die Byte-Zahl ist eine Obergrenze für **einen einzelnen vollständigen Durchlauf über genau diese Eingaben**. Sie gilt nur unter drei Annahmen: ein BPE-Token umfasst mindestens ein Byte, abgerechnet werden nur Eingabetokens, und es gibt keine Mindestabrechnung je Aufruf. Sie gilt nicht für Wiederholungen, Abfragen oder den Kontrollsatz; diese werden getrennt reserviert.

**Drei Kostenarten** in einem Kostenbuch je Lauf (append-only):

| Art | Bedeutung |
| --- | --- |
| reserviert | vor dem Absenden eingetragene Obergrenze eines Aufrufs |
| bestätigt | aus `usage` einer erfolgreichen Antwort |
| ungewiss | Aufruf wurde gesendet, das Ergebnis ist unbekannt (Timeout nach dem Senden, Verbindungsabbruch, 5xx ohne verwertbare Antwort). Er zählt mit der vollen Reservierung, bis der Owner ihn klärt, z. B. mit dem Verbrauch aus dem Dashboard. Er wird nie automatisch freigegeben. |

**Verrechnung je API-Versuch, ohne Doppelzählung:** Jeder Versuch hat eine eigene Zeile `attempt` mit genau einem Zustand: `reserved`, `confirmed`, `uncertain`, `released` oder `reconciled`.
- Ein Übergang ersetzt die Reservierung, statt sie zu ergänzen: `reserved → confirmed` (Betrag aus `usage`), `reserved → uncertain` (Betrag = Reservierung) oder `reserved → released`.
- `released` ist nur erlaubt, wenn der Versuch nachweislich nicht gesendet oder vom Server abgelehnt wurde (z. B. 400, 401, 429 mit Antwort), und mit Grund.
- `uncertain → reconciled` (Betrag vom Owner, z. B. aus dem Dashboard) geschieht nur durch eine Owner-Entscheidung.

Summen werden aus den Zeilen berechnet, nie fortgeschrieben. Verfügbar ist `Limit − Σ confirmed − Σ reserved − Σ uncertain − Σ reconciled`. Ein Versuch wird nur gesendet, wenn seine Reservierung hineinpasst. Die Reservierung wird **vor** dem Senden dauerhaft geschrieben. Das gilt auch über Abbruch und Wiederaufnahme hinweg.

**Wiederholungen nur durch uns:** Automatische Wiederholungen im HTTP-Client sind ausgeschaltet; wir verwenden keinen SDK mit eingebauten Retries, sondern den bestehenden urllib-Adapter ohne Redirects. Je Batch sind automatisch höchstens 2 weitere Versuche erlaubt, jeder mit eigener Reservierung:

| Antwort | Verhalten |
| --- | --- |
| 429 Rate-Limit mit `Retry-After` | warten (höchstens 120 s), dann erneut |
| 429 Quote erschöpft (`insufficient_quota`) | **Stopp** des Laufs, keine Wiederholung, Meldung |
| Verbindungsfehler **vor** dem Senden (DNS, TLS, Verbindung abgelehnt) | erneut |
| 400/401/403/404/422 | keine Wiederholung, `failed` mit Meldung |
| 5xx, Timeout oder Abbruch nach dem Senden, unvollständige Antwort | `uncertain`, keine Wiederholung |

**Freigabe:** Ein Datensatz in `<experiments>/approvals.jsonl` (append-only) enthält `approval_id`, `config_digest` (Profil, Variante, Snapshot, Parameter, Preisdatei-Digest), Schätzung, Limit in USD, Zeit und Owner. Er gilt für genau **einen** Lauf (`run_id`). Ein neuer Lauf mit derselben Konfiguration braucht eine neue Freigabe; ändert sich eine Eingabe, ändert sich der Digest.

## 6. Runner gegen doppelte Aufrufe

- **Kennungen:** `config_digest` steht für die Konfiguration. `run_id` ist eine Ausführung mit eigener Freigabe und eigenem Kostenbuch. `attempt_id` ist ein Prozessstart innerhalb eines Laufs, also ein Fortsetzen. Kostenbuch und Batchzustände tragen alle drei.
- **Zustand** in `<run>/run.sqlite3` (Transaktionen, `integrity_check` beim Öffnen). Ein Batch durchläuft `prepared → reserved → in_flight → completed | uncertain | failed`:
  - Jeder Übergang ist eine Transaktion.
  - Die Vektoren eines erfolgreichen Aufrufs werden **in derselben Transaktion** wie `completed` und die bestätigten Kosten gespeichert. Erst danach schreibt ein idempotenter Schritt sie in die Index-Kopie.
  - Ein beim Start vorgefundenes `in_flight` (Prozess abgebrochen) wird `uncertain`.
  - `uncertain` wird nie automatisch neu gesendet. Fortsetzen verarbeitet nur `prepared`. Ein `uncertain`-Batch wird **nie** `completed`, solange vollständige, validierte Vektoren fehlen. Validiert heißt: Anzahl gleich der Eingaben, `dimensions_returned` gleich `dimensions_requested`, alle Werte endlich, Norm nach Normalisierung 1 ± 1e-6. Die einzige Owner-Entscheidung lautet „erneut senden“: neuer Versuch mit neuer Reservierung, der alte bleibt `uncertain`, bis er abgeglichen ist. Ohne diese Entscheidung bleibt der Batch offen, und die Evaluation startet nicht.
- **Sperre:** `flock` auf `<run>/lock`. Der Kernel gibt sie beim Prozessende frei, daher gibt es keine verwaisten Sperren; ein zweiter Start desselben Laufs wird abgelehnt. Eine defekte Zustandsdatei führt zum Abbruch mit Meldung, nie zu einem stillen Neustart.
- **Streamlit** startet den Runner als eigenen Prozess (`python -m open_intelligence.evaluation run RUN`) nur über einen Knopf, der eine freigegebene, noch nicht gestartete `run_id` braucht. Ein Neu-Rendern startet nichts. Die Seite liest nur `run.sqlite3`.
- **Fehlertests** (Fake-Server, keine echten Aufrufe):
  - Abbruch während `in_flight` → `uncertain`, kein erneuter Aufruf;
  - Timeout nach dem Senden;
  - 429 → Wiederholung innerhalb der Grenze;
  - doppelter Start;
  - Neu-Rendern in Streamlit;
  - defekte oder fremde `run.sqlite3`;
  - Budget erschöpft → `budget_stopped`;
  - Fortsetzen ohne erneute Aufrufe für `completed`.

## 7. Streamlit als Teststeuerzentrale (Erweiterung von #52)

| Priorität | Seite | Inhalt |
| --- | --- | --- |
| 1 | Modelle | Katalog mit Zweck, Parametern, Preis (mit Datum und Quelle); „Verfügbarkeit prüfen“ (`GET /models`, kostenfrei); lokales Qwen mit Pfad und Prüfsumme |
| 1 | Neuer Test | Snapshot, Gold-Version und Status, Fragen, Testtyp, Modelle, Ranking, k-Werte (vorbelegt mit den bisherigen Standardwerten). Ablauf: „Vergleichbarkeit prüfen“ → „Kosten schätzen“ (reserviert/erwartet/Obergrenze) → Limit → „Freigeben“ (mit Hinweis auf externe Übertragung: Anbieter, Anzahl der Texte, Zeichen) → „Starten“ |
| 2 | Läufe | Zustand je Batch, Kosten in den drei Arten, Abbrechen, Fortsetzen, Klärung ungewisser Batches |
| 2 | Vergleich | Recall@5/10/20/50, Fakten, Mindestfakten, Precision-Untergrenze, Ränge der Kernbelege (G13, G43, G19, G25, G26 …), Kosten, Laufzeit, Beispiele „A findet, B nicht“, Drift-Ergebnis |
| 3 | Prüfung | Frage → Treffer → Chunk → Original → Beleg (aus #52), Bewertung, Gold-Adjudikation, Berichte |

Nur 127.0.0.1, ein Owner. Auf dem Mac nach einmaliger Installation Start per Doppelklick (`Open Intelligence.command`).

## 8. Phasen

**Phase A – Embedding-Vergleich** (je Schritt einzeln freigegeben, per CLI):
1. M0: Baseline sichern und Vergleichbarkeit nachweisen.
2. `GET /models`.
3. Smoke-Test mit dem Kontrollsatz (35 Texte, < 0,01 USD).
4. Kostenschätzung und Freigabe für `text-embedding-3-large` mit 1024 Dimensionen.
5. Lauf, dann Messung mit #51 plus Recall@50.
6. Dasselbe mit `-small`.
7. Bericht, getrennt nach bestätigten Verbesserungen, vorläufigen Beobachtungen und offenen Problemen, mit Beispielen.

3072 Dimensionen sind eine eigene Variante (A4).

**Phase B – Kandidatentiefe und Reranking:** zuerst ein diagnostischer Lauf mit 200 Kandidaten je Variante: Liegen die Kernbelege im Pool? Nur dann ein Reranking-Vorschlag auf einer festen Kandidatenmenge, zur Review vor der Implementierung. Chunking, Embeddings und Ranking werden nie gleichzeitig geändert.

**Phase C – Sprachmodelle:**
- **Schnittstelle:** Die Responses-API kommt als eigener kleiner Adapter (C0) neben `ai/model.py`. Je Modell wird vor den Tests festgehalten:
  - Endpunkt und erlaubte Parameter (`reasoning.effort`, `max_output_tokens`, Temperatur, JSON-Ausgabe);
  - Ausgabegrenze und Kontextlänge.

  Die Prüfung liest zuerst die kostenfreie Modellliste. Dann folgt ein Mini-Aufruf je Modell, der kostenpflichtig ist und eine Freigabe braucht.
- **Kosten** werden getrennt erfasst: Eingabe, Eingabe aus dem Cache, Ausgabe und Reasoning-Tokens, wenn gemeldet.
- **Keine stillen Ersetzungen:** Das gemeldete Modell muss zum angeforderten passen, sonst wird der Lauf markiert. Nicht verfügbare oder parameterinkompatible Modelle werden als Fehler dokumentiert.
- **Eingaben:** eingefrorene Belege, ein Berichtsauftrag, identische Prompts und Ausgabeanforderungen. Abweichende Parameter je Modell werden offen dokumentiert.
- **Bewertung** in zwei Richtungen:
  - **Auslassungen:** fehlende Mindestfakten;
  - **Fehlaussagen:**
    - falsche, unbelegte oder falsch zugeordnete Aussagen;
    - falsche Zeiträume;
    - unzulässige Gleichsetzungen (Rückforderung = Zahlung, Verdachtsvolumen = Schaden, Fragesteller = Regierung, Schätzung ohne Kennzeichnung);
    - ergänzte Angaben und verschwiegene Widersprüche.

  Zitate und semantische Stützung prüft die Pipeline aus #48; das Urteil des Owners ist maßgeblich.

## 9. PR-Folge

| Schritt | Inhalt | Voraussetzung |
| --- | --- | --- |
| **M0** | Qwen-Baseline dauerhaft sichern (Release mit Index, Ranglisten, Ergebnissen, SHA-256); `evaluation verify-comparable`; Snapshot-Kennung | #51 `31621da` (Messcode, Gold-Manifest) |
| **M1** | Minimaler Embedding-Provider: Protokoll, `OpenAIEmbeddings` (Tests nur gegen Fake-Server), Profil nach Abschnitt 3, Katalog, Preisdatei, Verfügbarkeitsprüfung, externe Freigabe beim Einbetten, Schlüssel nur aus `OPENAI_API_KEY` | `main` b2be2b8 |
| **M2** | Robuster Runner: Kostenbuch, Reservierung, Batchzustände, Sperre, Freigaben, Drift-Kontrollsatz, Index-Kopien, Fehlertests | M0, M1 |
| Phase A | einzeln freigegebene CLI-Vergleiche | M2 |
| **M3/M4** | Streamlit: Modelle, Neuer Test, Läufe, Vergleich, Export ohne Texte | #52 `4def1a8`, M2 |
| **M5** | Reranking-Diagnose und Vorschlag | Phase A |
| **M6** | C0 Responses-Adapter und Berichtsmodelle | #48 `21423b1`, Phase A/B |

#53 Teil A läuft unabhängig und ersetzt später die Index-Kopien.

**Entscheidungen des Owners (29.10.2026):**
1. Getrennte Index-Kopien je Modell.
2. Der öffentliche eingefrorene Korpus darf an OpenAI übertragen werden, mit Freigabe je Lauf. Private Arbeitsbereiche sind ausgeschlossen. Das ersetzt die frühere Vorgabe „keine OpenAI-Embeddings“ für diesen Auftrag.
3. Die ersten Tests laufen per CLI, die UI-Teststeuerung folgt danach.
4. Die Preise hat der Owner bestätigt.

**Preise, vom Owner am 29.10.2026 bestätigt.** Abruf am 29.10.2026, USD je 1 Mio. Tokens, Standard:

| Modell | Eingabe | Eingabe (Cache) | Ausgabe | Quelle |
| --- | ---: | ---: | ---: | --- |
| text-embedding-3-large | 0,13 | – | – | developers.openai.com/api/docs/models/text-embedding-3-large |
| text-embedding-3-small | 0,02 | – | – | developers.openai.com/api/docs/models/text-embedding-3-small |
| gpt-6.1-sol | 2,00 | 0,10 | 10,00 | developers.openai.com/api/docs/pricing |
| gpt-6-astra | 10,00 | 1,00 | 50,00 | developers.openai.com/api/docs/pricing |
| gpt-6-luna | 0,10 | 0,01 | 0,50 | developers.openai.com/api/docs/pricing |
| gpt-5.1, gpt-5.4-mini | nicht in der Haupttabelle gefunden | | | vor Phase C im Dashboard prüfen |

Phase A für den ganzen Korpus: etwa 0,17–0,22 USD (`large`) bzw. 0,03–0,04 USD (`small`) für einen Durchlauf. Obergrenze eines Durchlaufs: 0,67 bzw. 0,10 USD.

## 10. Änderungen nach den Reviews von ChatGPT (29.10.2026)

**Erstes Review (Fassung 2):**

| Punkt | Änderung |
| --- | --- |
| 1 Modellprofile | Abschnitt 3: drei Teile (logische Identität, Daten-Identität mit Digest der tatsächlichen Eingabetexte, Ausführung und Metadaten). Prefixe, Textaufbereitung, angeforderte und tatsächliche Dimensionen, Normalisierung, Speicherformat, Ähnlichkeitsmaß, Endpunkt, Parameter und Request-Metadaten sind erfasst. „Nicht pinbar“ ist ausdrücklich vermerkt; Drift-Kontrollsatz. |
| 2 Budget | Abschnitt 5: Die Byte-Grenze gilt nur für einen vollständigen Durchlauf unter genannten Annahmen. Drei Kostenarten (bestätigt, reserviert, ungewiss), Reservierung vor dem Senden, ungewisse Kosten werden nie automatisch freigegeben, Wiederholungen begrenzt und nur bei sicher nicht verarbeiteten Fehlern, das Kostenbuch überlebt Abbruch und Wiederaufnahme. |
| 3 Runner | Abschnitt 6: Batchzustände `prepared/reserved/in_flight/completed/uncertain/failed` in SQLite mit Transaktionen, keine automatische Wiederholung von `uncertain`, `flock`-Sperre, getrennte `run_id`/`attempt_id`, Freigabe je Lauf, Fehlertests. |
| 4 Vergleichbarkeit | Abschnitt 4: ein Snapshot, keine erneute Extraktion, maschineller Nachweis (Chunks, Metadaten, Fragen, Gold-Version, Retrieval-Parameter); Qwen-Baseline als dauerhaftes Release statt 14-Tage-Artefakt. |
| 5 Phase C | Abschnitt 8: Responses-Adapter als eigener Schritt, Fähigkeiten und Reasoning-Parameter vorher prüfen, Tokens und Kosten getrennt, keine stillen Ersetzungen, Bewertung von Auslassungen und Fehlaussagen. |
| 6 Schritte | Abschnitt 9: neuer Schritt M0; M1 minimal; M2 Runner; Phase A per CLI; M3/M4 Streamlit; M5 Reranking; M6 Berichtsmodelle. Abschnitt 2: Abhängigkeiten mit geprüften Commits. |

**Zweites Review (Fassung 3):**

| Punkt | Änderung |
| --- | --- |
| 1 Digests | `query_input_digest` ergänzt; Vektorprüfsummen nur über kanonisch gespeicherte Bytes (Abschnitt 3). |
| 2 Drift | zusätzlich Auswirkung auf die Top-10-Ranglisten; 0,9999 bleibt vorläufige Warn- und Stoppschwelle, nicht gegen Gold eingestellt (Abschnitt 3). |
| 3 `uncertain` | nie `completed` ohne vollständige, validierte Vektoren; „als erledigt markieren“ entfernt; einzige Owner-Entscheidung: „erneut senden“ (Abschnitt 6). |
| 4 Verrechnung | eine Zeile je API-Versuch mit genau einem Zustand; Übergänge ersetzen statt addieren; Summen nur berechnet (Abschnitt 5). |
| 5 Retries | keine impliziten HTTP-/SDK-Retries; 429 mit `Retry-After` vs. `insufficient_quota` (Stopp); unklare 5xx → `uncertain` (Abschnitt 5). |
| 6 Belegung | vor der Evaluation vollständige Vektorbelegung, Dimensionen, Endlichkeit und Norm nachweisen (Abschnitt 4). |
| M0 | Sicherung vor Ablauf des CI-Artefakts und Wiederherstellungstest (Abschnitt 4). |

**Ergänzung nach M0 (Owner-Entscheidung 29.10.2026):** Fragevektoren werden je Lauf gespeichert, Varianten werden in derselben Umgebung gerankt (Abschnitt 3). Der Wiederherstellungstest gilt als bestanden, wenn Daten, alle Kennzahlen und die Top-10-Mengen gleich sind. Abweichungen in Reihenfolge und Scores werden immer berichtet (Abschnitt 4).

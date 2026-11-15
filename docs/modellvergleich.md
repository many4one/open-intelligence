# Modellvergleich: lokale KI und API-KI auf denselben Dokumenten

Stand: 15.11.2026 (ergänzt um den ersten lokalen Test mit `gpt-oss:20b`). Paket `src/open_intelligence/bench/`, Befehl `open-intelligence bench`.
Isoliert: kein Produktivcode, kein Index, keine Golddaten werden geändert. Bisher lief **kein
Sprachmodell**: weder lokal (kein Modell geladen) noch über eine API (kein bezahlter Aufruf).

Kennzeichnung in diesem Dokument: **[Fakt]** im Repository oder an Artefakten geprüft,
**[Messwert]** in dieser Arbeit gemessen, **[Schätzung]** gerechnet oder aus Erfahrung,
**[unbestätigt]** aus Drittquellen, weil die Herstellerseiten nicht erreichbar waren.

## A. Architekturbericht

### Bestandsaufnahme

| Bereich | Befund |
| --- | --- |
| Testkorpus | **[Fakt]** Die acht PDFs aus E7a (61 Seiten) liegen im Release `e7a-pdf-extraction-41468708703`. Archiv-SHA-256 `53e9ae2a…` und alle acht Einzel-SHA-256 stimmen mit dem Manifest überein. Kein erneuter DIP-Download nötig. |
| Seitentexte | **[Messwert]** `pdftotext 24.02.0 -layout` ergibt für alle 61 Seiten exakt die in PR #87 registrierten Seiten-Prüfsummen (`page-text-sha256.json`). 187.158 Zeichen, 190.102 Bytes. |
| Struktur | **[Fakt, E7a]** Der Layout-Text hält Tabellenzeilen zusammen und kennt Seiten, aber keine Überschriften- oder Tabellenobjekte. Docling erkennt Struktur, verliert aber Fußzeilen und Mehrseiten-Provenienz. |
| Retrieval E1–E9a | **[Fakt]** Kein Verfahren erreichte das Erfolgskriterium. E9a: Die Belege sind in den Kandidaten vollständig vorhanden (Oracle 26/26 R2-Einheiten bei de-1), E8a gibt bei Top 20 aber nur 10/26 aus. Der Verlust entsteht bei Auswahl und Rangfolge, nicht im Dokumentinhalt. |
| Architekturüberprüfung | **[Fakt]** Die Draft-PRs #85–#87 (nicht gemergt) liefern: Gold-v1-Audit (31 A, 22 B, 9 C, 34 D), Aussagenkatalog v2 (62 Aussagen), Paket `research/` mit Seitenleser, Zitatprüfung, striktem Modellzugang und Kosten-Ledger. |
| OpenSearch | **[Fakt]** Nur in ungemergten Experiment-Branches. Auf `main` und in diesem Branch gibt es keinen laufenden OpenSearch-Dienst. Archivierte E8a-Trefferlisten liegen als Release-Asset vor. |
| API | **[Fakt]** OpenAI-kompatibler Adapter (`ai/model.py`) mit Freigabeschalter; `gpt-5.1`-Preise vom Owner bestätigt (1,25 / 0,125 / 10,00 USD je Mio. Tokens). |

### Wiederverwendet

| Baustein | Herkunft | Rolle hier |
| --- | --- | --- |
| Seitenleser, PDF-Manifest | `research/pages.py` | baut den Korpus, prüft PDF-SHA-256 |
| Zitatprüfung je Seite | `research/verify.py` | entscheidet exakt / normalisiert / falsche Seite / nicht gefunden |
| Strikter API-Zugang | `research/model.py` | ein Versuch je Anfrage, gemeldetes Modell muss passen |
| Kosten-Ledger, Anfragepfad | `research/budget.py`, `research/reading.Runner` | Reservierung vor dem Senden, Abrechnung danach |
| Seitenauswahl BM25 | `research/reading.select_pages_bm25` | Retrieval-Ersatz ohne Index |
| Aussagenkatalog v2 | `eval/gold/v2-draft/` | Quelle des Referenzsatzes |

### Neu in diesem Branch

| Baustein | Datei | Inhalt |
| --- | --- | --- |
| Versionierter Korpus | `bench/corpus.py`, `eval/bench/corpus/bt-cum-8-v1/` | Textfassung mit Byte- und Seitenbereichen, an PDF-SHA-256 gebunden |
| Einheitliches Schema | `bench/schema.py` | Analyse und Antwort, für alle Modelle gleich |
| Modelladapter | `bench/adapters.py` | Ollama nativ, OpenAI-kompatibel (API, llama.cpp, MLX), Mock |
| Modellkatalog | `bench/models.json`, `bench/catalog.py` | Größen, Kontext, Preise, Speicherschätzung |
| Hardware-Erfassung | `bench/hardware.py` | Chip, GPU, Unified Memory, freier Speicher, SSD, Metal, Laufzeiten |
| Pipeline | `bench/pipeline.py` | sechs Verfahren, Kontextprotokoll, Kostenkontrolle |
| Belegvalidierung | `bench/validate.py` | Byte-Offsets, falsches Dokument, außerhalb des Kontexts |
| Metriken | `bench/metrics.py` | Quellen, Abdeckung, Zuordnung Retrieval/Modell, Betrieb |
| Referenzsatz | `bench/reference.py`, `eval/bench/reference-v1/` | 62 Aussagen, 124 Zitate mit Kontext |
| Steuerung | `bench/cli.py`, `bench/app.py` | Kommandozeile und Streamlit-Oberfläche |

### Textfassung und Byte-Offsets

Fassung `poppler-layout-pages/v1`: je Dokument der `pdftotext -layout`-Text jeder Seite,
verbunden mit einem Seitenvorschub (U+000C), UTF-8. `corpus.json` hält je Dokument die
SHA-256 des PDFs und der Textdatei und je Seite Byte-Bereich, Zeichenbereich und SHA-256.

Ein Byte-Offset bezieht sich immer auf diese Textdatei, nie auf die PDF-Datei. Der Weg zum
Original: Offset → Seite (über `corpus.json`) → PDF mit dieser SHA-256. Beim Laden wird jede
Datei und jede Seite geprüft; eine geänderte Datei wird abgelehnt.

Grenze: Die Fassung hängt an Poppler 24.02. Eine andere Poppler-Version kann andere Texte
erzeugen; `build-corpus --page-hashes` bricht dann ab. Deshalb liegen die Texte (190 KB) im
Repository, und auf dem Mac wird Poppler nicht gebraucht.

### Verfahren

| Verfahren | Was das Modell bekommt |
| --- | --- |
| `analysis-full` | ein vollständiges Dokument in einem Aufruf (Verfahren A) |
| `analysis-structured` | dasselbe Dokument in aufeinanderfolgenden Seitengruppen, die ins Kontextfenster passen |
| `qa-full` | Frage und vollständiger Text der gewählten Dokumente |
| `qa-structured` | Stufe 1: Aussagen je Dokument; Stufe 2: Antwort nur aus verifizierten Aussagen |
| `qa-pages` | ganze Seiten nach BM25 über die Fragewörter bis zu einem Zeichenbudget |
| `qa-passages` | von außen gelieferte Passagen, z. B. eine OpenSearch-Trefferliste |

Nichts wird gekürzt: Passt eine Eingabe nicht ins Kontextfenster, wird der Lauf abgelehnt.

**OpenSearch, semantische Suche, Hybrid:** `qa-passages` liest eine JSON-Liste aus
`{"doc_id", "pages", "text"}`, das Format der archivierten E8a-Ergebnisse. Jede Trefferliste
(BM25, kNN, Hybrid) lässt sich so mit jedem Modell bewerten. Eine Live-Abfrage gegen
OpenSearch ist nicht eingebaut, weil kein Dienst im Hauptzweig existiert.

### Trennung von Retrieval- und Modellqualität

Jeder Lauf speichert den bereitgestellten Kontext als Zeichenbereiche der Textfassung. Für
jede Referenzaussage, die eine Frage braucht, ergibt sich daraus genau einer von drei Fällen:

- `used`: Beleg lag vor und wurde verwendet.
- `provided_not_used`: Beleg lag vor, die Antwort nutzt ihn nicht. Verlust des Modells.
- `not_provided`: Beleg war nicht im Kontext. Verlust der Auswahl (Retrieval).

Die beiden Verlustarten werden getrennt ausgewiesen und nie addiert.

### Laufzeitumgebungen für Apple Silicon **[Schätzung, aus Erfahrung; nicht hier gemessen]**

| Laufzeit | Eignung | Stärken | Schwächen |
| --- | --- | --- | --- |
| **Ollama** (Empfehlung für den Einstieg) | Metal-Beschleunigung, einfache Modellverwaltung | Kontextfenster je Anfrage, JSON-Schema als Ausgabezwang, Tokenzahlen, Zeiten, Speicherbelegung über die API | Standard-Kontextfenster klein; zu lange Eingaben werden still abgeschnitten (der Adapter setzt das Fenster selbst und erkennt ein volles Fenster) |
| **llama.cpp** (`llama-server`) | Metal, größte Kontrolle | freie Wahl der Quantisierung, Cache-Quantisierung, Grammatiken | mehr Handarbeit; Modelle einzeln als GGUF laden |
| **MLX / MLX-LM** | Apple-eigenes Framework | oft höhere Tokenrate bei gleicher Modellgröße | Ausgabezwang per Schema schwächer; lange Prompts speicherhungrig |

Alle drei sind angebunden: Ollama über den nativen Adapter, llama.cpp und MLX über ihre
OpenAI-kompatiblen Server (Katalogeinträge `llamacpp-local`, `mlx-local`).

### Modellempfehlung

Die Hardware des Mac konnte aus der Cloud-Sitzung nicht gelesen werden. `bench hardware`
ermittelt sie lokal. **[unbestätigt]** Nach Berichten zur Vorstellung am 27.10.2026 gibt es
das MacBook Pro 14" mit M6 mit 16, 24 oder 32 GB Unified Memory.

Faustregel der Empfehlung **[Schätzung]**: nutzbar für ein Modell sind 70 % des Unified
Memory minus 2 GB. Speicherbedarf = Download × 1,05 + Cache für das Kontextfenster + 0,5 GB.

| Unified Memory | nutzbar | klein | mittel | größtes sinnvolles |
| --- | ---: | --- | --- | --- |
| 16 GB | 9,2 GB | `qwen3:4b` (32k) | – | – |
| 24 GB | 14,8 GB | `qwen3:8b` (32k) | `qwen3:14b` (16k, nur strukturiert) | – |
| 32 GB | 20,4 GB | `qwen3:8b` (32k) | `gpt-oss:20b` (49k), `qwen3:14b` (32k) | `mistral-small3.2:24b` (16k, nur strukturiert) |

Größere Kandidaten für 32 GB mit knappem Speicher: `qwen3:30b` (Mixture of Experts, kleiner
Cache), `gemma3:27b`, neuere Generationen (`qwen3.6:27b`, `gemma4:26b`). Deren Tag-Namen und
Größen sind **[unbestätigt]**; `ollama show` vor dem Download prüfen.

Speicherengpässe: Der Cache wächst linear mit dem Kontextfenster. Das längste Einzeldokument
(21/915, 62.390 Zeichen) braucht etwa 24.000 Eingabe-Tokens und passt mit 8.000
Ausgabe-Tokens knapp in 32k. Alle acht Dokumente zusammen (etwa 70.000 Tokens) passen lokal
in kein empfohlenes Fenster; dafür sind `qa-structured` oder `qa-pages` vorgesehen.

## B. Testumgebung

### Einheitliches Analyseformat

Jede Aussage enthält: `id`, `text`, `category`, `speaker`, `entities`, `numbers` (Wert,
Einheit, Bedeutung), `dates`, `doc_id`, `page`, `quote`, `uncertainty` mit Begründung. Dazu
kommen `entities`, `relations` und `contradictions` auf Dokumentebene. Die JSON-Schemas
stehen in `bench/schema.py`; Ollama erhält sie als Ausgabezwang.

Byte-Offsets werden nicht vom Modell verlangt, weil Modelle Bytes nicht zuverlässig zählen.
Die Validierung berechnet sie aus dem Zitat. Nennt ein Modell trotzdem Offsets, werden sie
verglichen (`claimed_offsets`) und nie übernommen.

### Belegvalidierung

| Status | Bedeutung | gilt als Quelle |
| --- | --- | --- |
| `exact`, `normalized`, `loose` | Zitat steht auf der genannten Seite (wörtlich; nach Leerraum/Typografie; nach Trennstrichen) | ja, mit Byte-Bereich |
| `wrong_page` | steht auf einer anderen Seite desselben Dokuments | nein |
| `wrong_document` | steht in einem anderen Dokument des Korpus | nein |
| `not_found` | steht nirgends: erfunden oder umformuliert | nein |
| `too_short`, `no_quote` | zu kurz oder fehlt | nein |

Ein verifiziertes Zitat zeigt nur, dass der Text im Dokument steht. Ob die Aussage daraus
folgt und ob sie wahr ist, bleibt `not_assessed`, bis ein Mensch bewertet (AGENTS.md).

### Qualitätsbewertung

Vier Prüfungen, getrennt ausgewiesen (`score()["dimensions"]`, Bericht Abschnitte 1–4); keine
ersetzt eine andere:

| Ebene | Kennzahlen | Art |
| --- | --- | --- |
| 1. Zitatverifikation | für Aussagen, Entitäten und Relationen nach einer Regel gezählt und je Art ausgewiesen (`all` = was `bench show` meldet): verifiziert, erfunden, falsche Seite, falsches Dokument, Byte-Offsets; Zahlen **und Daten** einer Aussage, die nicht in ihrem eigenen Zitat stehen; Zahlen der Zusammenfassung ohne verifiziertes Zitat | deterministisch |
| 2. Inhaltliche Erkennung | nur Referenzaussagen, deren Fundstelle das Modell zitiert hat: alle Zahlen genannt (durch eine oder gemeinsam durch mehrere atomare Aussagen), zitierte Belegstellen, Sprecher, markierte Vorbehalte | deterministisch, gegen Referenz |
| 3. Vollständigkeit | `covered` (eine Aussage zitiert die Fundstelle und nennt alle Zahlen), `covered_jointly` (mehrere atomare Aussagen zusammen), `evidence_only`, `missed`; Aussagen außerhalb der Referenz | deterministisch, Näherung, gegen eingefrorene Referenz |
| 4. Faktische Korrektheit | korrekt, teilweise, falsch, nicht belegt je Modellaussage; semantische Stützung bleibt `not_assessed` | manuell (`bench rate`, Oberfläche) |
| Betrieb | Sekunden, Tokens, Tokens/s, Speicher (Ollama), Kosten, Übereinstimmung von Wiederholungen | gemessen |

Die Daten im Feld `dates` gelten nicht als Beleg für Zahlen im Aussagetext; belegt ist nur,
was im eigenen Zitat steht. Referenzzahlen werden vollständig verlangt, auch einstellige
(„3 Meldungen“).

Grenze der Abdeckung: Sie zeigt, dass das Modell die Stelle gefunden und ihre Zahlen
wiedergegeben hat. Eine falsch formulierte Aussage mit richtigem Zitat erkennt nur die
manuelle Bewertung.

### Referenzsatz

`eval/bench/reference-v1/reference.jsonl` (eingefroren, SHA-256 im Test festgehalten; bekannte Schwächen in
`eval/bench/reference-v1/LIMITATIONS.md`): 62 Aussagen aus dem Katalog v2, jede mit allen
Zitaten als Byte-Bereich und 350 Zeichen Umgebungstext. **[Messwert]** Alle 124 Zitate sind
im Korpus verifiziert; 121 haben einen zusammenhängenden Byte-Bereich, drei laufen über
einen Seitenumbruch mit Kopfzeile. Sechs Aussagen sind Tabellen (mit Überschrift und
Stichtag als Einheit, keine Einzelzellen), 28 tragen einen Vorbehalt.

Gold v1 wird nicht verwendet. Der Referenzsatz ist das Urteil eines Prüfers und als
`unreviewed` markiert; die Owner-Prüfung steht aus (Ansicht „Referenzsatz“).

### Tests

`tests/test_bench.py`: 40 Tests ohne Netzwerk und ohne Modell. Geprüft werden unter anderem:
Korpus-Integrität, Byte-genaue Offsets, erfundene Zitate, Ollama-Anfrage und -Sperren
(fremder Host, Cloud-Modell), API-Freigabe, Kostengrenze, Gesamtgrenze, Schlüssel in keiner
Datei, Zuordnung Retrieval/Modell, Wiederholbarkeit, CLI und Oberfläche.

## C. Bedienungsanleitung (Mac)

Alle Befehle im Repository-Verzeichnis. `uv` installiert Python 3.12 selbst.

### 1. Hardware erfassen (nichts wird installiert)

```bash
uv run open-intelligence bench hardware
```

Ausgabe: Chip, GPU, Metal, Unified Memory, verfügbarer Speicher, freie SSD, installierte
Laufzeiten und die drei passenden Modellgrößen.

### 2. Ohne Modell ausprobieren

```bash
uv run open-intelligence bench run --model mock-faulty --method analysis-full --doc 20/12988
```

```bash
uv run --with streamlit==1.50.0 open-intelligence bench ui
```

Das Mock-Modell zitiert echte Sätze und fügt ein erfundenes Zitat und eine falsche Seite
hinzu. So ist sichtbar, wie die Prüfung beides meldet.

### 3. Lokale Laufzeit und Modelle installieren (Freigabepunkt 1)

```bash
brew install ollama
```

```bash
ollama serve
```

Größe vor dem Download ansehen, dann laden (Beispiel mittleres Modell):

```bash
ollama show qwen3:14b
```

```bash
ollama pull qwen3:14b
```

Danach die echten Werte gegen den Katalog prüfen:

```bash
uv run open-intelligence bench models --check
```

### 4. Lokale Dokumentenanalyse

```bash
uv run open-intelligence bench estimate --model qwen3-14b --method analysis-full --doc 21/915
```

```bash
uv run open-intelligence bench run --model qwen3-14b --method analysis-full --doc 20/12988
```

Langes Dokument bei kleinem Fenster:

```bash
uv run open-intelligence bench run --model qwen3-14b --method analysis-structured --doc 21/915 --context-window 16384
```

Fragen:

```bash
uv run open-intelligence bench run --model qwen3-14b --method qa-structured --question de-1
```

Mit `OI_BENCH_LOCAL_ONLY=1` werden API-Modelle grundsätzlich abgelehnt.

### 5. API-Test (Freigabepunkt 2)

Schlüssel nur als Umgebungsvariable in der Shell setzen, nie in eine Datei im Repository:

```bash
read -s OI_MODEL_API_KEY && export OI_MODEL_API_KEY
```

Erst schätzen, dann ausdrücklich freigeben:

```bash
uv run open-intelligence bench estimate --model gpt-5.1 --method analysis-full --doc all
```

```bash
uv run open-intelligence bench run --model gpt-5.1 --method analysis-full --doc 20/12988 --allow-external --max-cost-usd 0.20 --confirm SEND
```

Ohne `--allow-external`, `--max-cost-usd` und `--confirm SEND` wird nichts gesendet. Modelle
mit unbestätigten Preisen brauchen zusätzlich `--prices-confirmed`.

### 6. Ergebnisse ansehen, bewerten, vergleichen

```bash
uv run open-intelligence bench show RUN
```

```bash
uv run open-intelligence bench score RUN_A RUN_B
```

```bash
uv run open-intelligence bench compare RUN_A RUN_B
```

```bash
uv run open-intelligence bench rate RUN A3 incorrect --note "Stichtag verwechselt"
```

`RUN` ist der Anfang einer Lauf-ID aus `work/bench/runs/`. Wiederholbarkeit: `--repeat 3`
beim Lauf, dann alle drei IDs an `bench score`.

### Original-PDFs (nur für die Sichtprüfung)

```bash
gh release download e7a-pdf-extraction-41468708703 -R many4one/open-intelligence -p pdf-originals.tar.gz
```

```bash
uv run open-intelligence bench corpus --pdf-dir PDF_VERZEICHNIS
```

## Erster lokaler Test: `gpt-oss:20b` auf dem MacBook Pro M6 mit 32 GB

Angaben des Owners: M6, 12 CPU-Kerne, 32 GB Unified Memory, macOS 27.2, Ollama. Nicht von
hier gemessen; `bench hardware` bestätigt sie lokal.

### Einstellungen im Katalog (`gpt-oss-20b`)

| Einstellung | Wert | Grund |
| --- | --- | --- |
| Kontextfenster | 49.152 Tokens | längstes Dokument (21/915) etwa 24.300 Tokens + 12.000 Ausgabe passt mit Reserve |
| Ausgabegrenze | 12.000 Tokens | verstecktes Reasoning zählt bei diesem Modell zur Ausgabe |
| Reasoning | `low` | lässt sich nicht abschalten, nur in drei Stufen wählen; `low` spart Zeit und Ausgabe-Tokens |
| Ausgabezwang | `schema` | JSON-Schema; ob die installierte Ollama-Version das für dieses Modell einhält, zeigt `bench check-model` |
| Temperatur, Seed | 0 und 7 | Wiederholbarkeit |

### Speicher **[Schätzung; Download 14 GB und Cache-Wert unbestätigt]**

| Kontextfenster | geschätzter Speicher | bei 20,4 GB nutzbar |
| ---: | ---: | --- |
| 32.768 | 16,7 GB | passt |
| 49.152 | 17,5 GB | passt (Voreinstellung) |
| 65.536 | 18,3 GB | passt, wenig Reserve |
| 131.072 | 21,3 GB | zu groß: Teile laufen dann auf der CPU |

`gpt-oss:20b` ist ein Mixture-of-Experts-Modell mit kleinem Cache je Token; deshalb kostet
ein großes Fenster hier wenig. Alle acht Dokumente auf einmal (etwa 70.000 Tokens plus
Ausgabe) passen trotzdem nicht in ein sinnvolles Fenster.

### Mögliche Engpässe

- **Andere Programme:** Browser und Docker teilen sich die 32 GB. Meldet `check-model`, dass
  das Modell nicht ganz auf der GPU liegt, Programme schließen oder `--context-window 32768`.
- **Stilles Abschneiden:** Ollama kürzt zu lange Eingaben ohne Fehler. Der Adapter setzt das
  Fenster selbst und bricht ab, wenn es voll ist.
- **Reasoning frisst die Ausgabe:** Endet ein Lauf mit `truncated_output`, die Ausgabegrenze
  erhöhen (`--max-output-tokens 16000`) oder Reasoning auf `low` lassen.
- **Ausgabezwang:** Liefert `schema` leere Antworten, `--format-mode json` oder `none`
  verwenden; `check-model` nennt den funktionierenden Modus.
- **Mehrere Modelle gleichzeitig:** Vor dem Test `ollama ps` prüfen und andere Modelle mit
  `ollama stop NAME` entladen. Parallele Anfragen vervielfachen den Cache.

Empfohlene Ollama-Umgebung **[aus Erfahrung; an der Dokumentation Ihrer Version prüfen]**:
`OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=30m`. Das
Kontextfenster muss nicht global gesetzt werden; die Testumgebung setzt es je Anfrage.

### Ablauf

Erstes Dokument: **21/7322** (4 Seiten, 12.389 Zeichen, 9 Referenzaussagen, enthält die
BaFin-Zahlen mit Vorbehalten und Sektortabellen). Danach 21/915 (19 Seiten, zwei Tabellen)
als Belastungstest.

```bash
uv run open-intelligence bench check-model --model gpt-oss-20b
```

```bash
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-full --doc 21/7322
```

```bash
uv run open-intelligence bench report RUN --to work/bench/bericht-gpt-oss-21-7322.md
```

Der Bericht enthält Quellenprüfung, Abdeckung je Referenzaussage, die Aussagen außerhalb des
Referenzsatzes, Geschwindigkeit und Speicher. Aussagen außerhalb der Referenz einzeln
bewerten:

```bash
uv run open-intelligence bench additions RUN
```

```bash
uv run open-intelligence bench rate RUN A7 correct --important-addition
```

### Vergleich mit GPT-5.1 (Freigabepunkt 2)

Dasselbe Dokument, derselbe Prompt, dasselbe Schema. Geschätzt 0,04 USD, maximal 0,09 USD;
der Text von 21/7322 geht dabei an OpenAI.

```bash
uv run open-intelligence bench run --model gpt-5.1 --method analysis-full --doc 21/7322 --allow-external --max-cost-usd 0.10 --confirm SEND
```

```bash
uv run open-intelligence bench compare RUN_LOKAL RUN_API
```

Für ein Urteil „ausreichend gut“ reicht ein Dokument nicht. Vorschlag für die Entscheidung:
alle acht Dokumente mit beiden Modellen, je Modell eine Stichprobe von 20 Aussagen von Hand
bewertet, dazu die drei Entwicklungsfragen.

## D. Kosten und Ressourcen

### Lokale Modelle **[Größen unbestätigt, Speicher geschätzt]**

| Modell (Ollama-Tag) | Stufe | SSD | Speicher bei 16k | Speicher bei 32k |
| --- | --- | ---: | ---: | ---: |
| `qwen3:4b` | klein | 2,5 GB | 4,6 GB | 6,0 GB |
| `qwen3:8b` | klein | 5,2 GB | 8,3 GB | 10,6 GB |
| `gemma3:12b` | mittel | 8,1 GB | 12,0 GB | 15,1 GB |
| `qwen3:14b` | mittel | 9,3 GB | 12,9 GB | 15,5 GB |
| `gpt-oss:20b` | mittel | 14 GB | 16,0 GB | 16,7 GB |
| `mistral-small3.2:24b` | groß | 15 GB | 18,9 GB | 21,5 GB |
| `qwen3:30b` | groß | 19 GB | 22,1 GB | 23,6 GB |
| `gemma3:27b` | groß | 17 GB | 26,4 GB | 34,4 GB |
| `qwen3:32b` | groß | 20 GB | 25,7 GB | 29,8 GB |

Alle Tags sind 4-Bit-Quantisierungen (Q4_K_M). Drei Stufen für 32 GB zusammen: etwa 30 GB
SSD. Die Cache-Werte sind aus Schicht- und Kopfzahlen gerechnet (16-Bit-Cache); ein
8-Bit-Cache (`OLLAMA_KV_CACHE_TYPE=q8_0`) halbiert diesen Anteil ungefähr.

**Laufzeiten:** nicht belastbar vorhersagbar. Die Umgebung misst je Lauf Sekunden, Tokens
pro Sekunde, Ladezeit und Speicherbelegung. Erst der erste Lauf auf dem Mac liefert Werte.

### API **[gerechnet mit Katalogpreisen; kein Aufruf erfolgt]**

„Erwartet“ rechnet mit 3,3 Zeichen je Token und 40 % der Ausgabegrenze; „maximal“ ist die
Reservierung des Ledgers (2 Zeichen je Token, volle Ausgabegrenze von 8.000 Tokens).

| Test über alle acht Dokumente | Aufrufe | `gpt-5.1` erwartet / maximal | `gpt-5.4-mini` | `gpt-5.5` |
| --- | ---: | ---: | ---: | ---: |
| Dokumentenanalyse (`analysis-full`) | 8 | 0,34 / 0,78 USD | 0,16 / 0,37 | 1,10 / 2,48 |
| eine Frage, Volltext (`qa-full`) | 1 | 0,11 / 0,20 USD | 0,06 / 0,11 | 0,39 / 0,73 |
| eine Frage, zweistufig (`qa-structured`) | 9 | 0,42 / 0,94 USD | 0,21 / 0,46 | 1,39 / 3,05 |
| eine Frage, Seitenauswahl (`qa-pages`) | 1 | 0,04 / 0,10 USD | 0,02 / 0,05 | 0,15 / 0,32 |

Preise: `gpt-5.1` **[Fakt]** vom Owner bestätigt. `gpt-5.4-mini` (0,75 / 4,50) und `gpt-5.5`
(5,00 / 30,00) **[unbestätigt]** aus Drittlisten vom November 2026. Laut denselben Listen
gibt es neuere Modellfamilien; welche Ihr Schlüssel erreicht, zeigt nur das Konto.

**Geschätzte Gesamtkosten** eines ersten Vergleichs mit `gpt-5.1` (Analyse aller acht
Dokumente, drei Entwicklungsfragen in drei Fragevarianten): erwartet etwa 2,1 USD, maximal
etwa 4,5 USD. Die Gesamtgrenze aller Läufe ist auf 5 USD voreingestellt (`--total-limit-usd`).

### Kostenkontrolle im Ablauf

1. `bench estimate` und der Lauf selbst zeigen vor dem Senden Zeichen, Tokens und Kosten.
2. Vor jeder Anfrage reserviert das Ledger den Höchstbetrag; passt er nicht, wird nichts gesendet.
3. Abgerechnet wird nach gemeldeten Tokens zum vollen Eingabepreis; bei Netzfehlern der Höchstbetrag.
4. Ein nicht geschlossenes Ledger blockiert weitere API-Läufe, bis der Betrag eingetragen ist.
5. Jeder Lauf speichert Anbieter, Modell, gesendete Zeichen, Anfragen und Kosten (ADR-039).

## E. Freigabepunkte

| # | Schritt | Auswirkung | Status |
| --- | --- | --- | --- |
| 1 | Ollama installieren und Modelle laden | 2,5 bis 20 GB SSD je Modell, keine Kosten | wartet auf `bench hardware` und Ihre Auswahl |
| 2 | Erster API-Aufruf (`gpt-5.1`, ein kurzes Dokument) | etwa 0,04 USD, maximal 0,09 USD; Dokumenttext geht an OpenAI | wartet auf Freigabe |
| 3 | Vollständiger API-Vergleich | etwa 2 bis 5 USD | wartet auf Freigabe und auf Punkt 2 |
| 4 | Weitere API-Modelle | Preise und Namen vorher auf der Anbieterseite bestätigen | wartet |
| 5 | Referenzsatz durch den Owner prüfen | macht Abdeckungswerte belastbar | offen |
| 6 | Live-Anbindung an OpenSearch, Übernahme in den Produktivpfad | Architekturänderung | nicht begonnen, eigene Entscheidung |

Die Dokumente des Korpus sind amtliche Werke; ihre gespeicherten Quellbeschränkungen
erlauben externe Verarbeitung. Für andere Dokumente prüft die Pipeline die Beschränkung je
Dokument und sendet ohne Erlaubnis nichts.

## Bekannte Grenzen

- Kein echtes Modell lief; Qualität und Laufzeit lokaler und entfernter Modelle sind offen.
- Acht bekannte Dokumente eines Themas: keine allgemeine Qualitätsaussage.
- Holdout-Fragen H1–H5 sind gesperrt (`--allow-holdout`) und sollen erst nach dem Einfrieren gemessen werden.
- Die Abdeckung ist eine Näherung; Zahlen werden als Ziffernfolgen verglichen.
- Modellgrößen und zwei API-Preise sind unbestätigt, weil `ollama.com` und `developers.openai.com` aus der Arbeitssitzung nicht erreichbar waren.

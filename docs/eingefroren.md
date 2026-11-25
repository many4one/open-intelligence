# Eingefrorene und archivierte Bausteine

Stand: 25.11.2026 (Einstufung nach dem Architektur-Audit korrigiert; zuvor 17.11.2026). Begründung: [plan.md](plan.md).

## Eingefroren: bleibt in `main`, wird nicht weiterentwickelt

Die Teile funktionieren und ihre Tests laufen weiter. Änderungen nur für Tests, Sicherheit
oder wenn ein aktiver Baustein sie braucht; dann zuerst in `plan.md` wieder als aktiv
einstufen.

| Baustein | Befehl / Ort | Hinweis |
| --- | --- | --- |
| Berichtspipeline | `open-intelligence report`, `reports/pipeline.py`, `reports/cli.py`, `reports/render.py` ([reports.md](reports.md)) | `render.py` wird nur von der Berichtspipeline aufgerufen und ist mit ihr eingefroren. `reports/store.py` bleibt aktiv: Beim Löschen eines Originals entfernt es gespeicherte Berichte, die es nutzten (ADR-040) |
| Analyse gespeicherter Originale | `open-intelligence analyze-original`, `ai/analyze.py`, `ai/support.py`, `ai/cli.py` | Import in den Entitätenspeicher (`graph import-analysis`) bleibt nutzbar |
| Prüfoberfläche | `python -m open_intelligence.review`, `review/app.py`, `review/sources.py`, `review/ratings.py` | Vorlage für eine spätere Rückmeldeansicht |
| Goldstandard und Prüfcockpit | `eval/gold/`, `review/gold.py`, `review/gold_page.py`, `review/gitsync.py`, `scripts/evaluate_gold.py`, `finalize_gold.py`, `gold_error_analysis.py`, `gold_eval_ci.py` (nur noch als Bibliothek von `compare_search.py`), `compare_search.py`, `compare_report.py`, `diagnose_query_embedding.py` (ebenso), `review_demo.py`, [gold-review-codespaces.md](gold-review-codespaces.md), [gold-finalization.md](gold-finalization.md), [gold-pdf-verification.md](gold-pdf-verification.md) | Gold v1 abgeschlossen. Neue PDF-Prüfläufe gibt es nicht mehr (Workflow entfernt); die Prüfseite lädt nur ältere Läufe. „In GitHub sichern“ nicht verwenden |
| Evaluationsvergleich | `src/open_intelligence/evaluation/`, `eval/baselines/` | Schritt M0 |

Die Referenzdaten des Goldstandards (`eval/gold/`), die Evaluationsbaselines (`eval/baselines/`) und die
archivierten Entwicklungsstände bleiben erhalten. Über ihre Archivierung (Audit K8c) wird erst nach
Abschluss von C1 neu entschieden.

## Erhalten, derzeit ohne aktiven Nutzer

Diese Teile funktionieren, sind getestet und werden gepflegt, aber kein aktiver Baustein ruft sie heute
auf. Sie werden nicht entfernt und nicht ausgebaut, solange kein Schritt in [plan.md](plan.md) sie braucht.
Änderungen sind erlaubt, wenn Tests, Sicherheit oder ein aktiver Baustein es verlangen.

| Teil | Befehl / Ort | Wer es heute nutzt | Wofür es erhalten bleibt |
| --- | --- | --- | --- |
| US-Quellen SEC, LDA, FARA | `research`, `acquire sec`, `lobby us`, `lobby fara`; `acquisition/sec.py`, `lda.py`, `fara.py`, Teile von `lobby.py` und `acquisition/cli.py` | nur ihre Befehle und Tests; LDA und FARA zählen als Register für wörtliche Registerangaben (`knowledge/store.py` `REGISTER_PROVIDERS`) | spätere internationale Recherchen; Quellregeln gespeicherter Originale. Ihre Einträge in `TERMS` und `TRUSTED_RESTRICTIONS` bleiben auch bei einer späteren Entfernung, sonst werden gespeicherte Originale unlesbar |
| GLEIF | `research`, `acquire gleif`; `acquisition/gleif.py` | Befehle; Registerangaben (`REGISTER_PROVIDERS`) | Kennungsregister für Finanzunternehmen (LEI) |
| Entitätsspeicher und FollowTheMoney | `graph …`; `graph/`, `analysis/sec_role.py` (SEC-13D-Rollen, nur vom SEC-Importer genutzt) | nur seine Befehle, `scripts/ftm_compat_check.py`, `scripts/tether_graph_demo.py` | Akteursübersicht (G3 in Phase C); Offenlegung schon heute nur nach Prüfung jedes beitragenden Originals. Beim Löschen eines Originals wird er mitbereinigt ([Issue 163](https://github.com/many4one/open-intelligence/issues/163)) |
| Modelladapter | `ai/model.py` | nur eingefrorene Teile (`analyze-original`, Berichtspipeline) | lokale KI-Vorschläge in C2 (ADR-039: Zugriff über einen austauschbaren Adapter) |
| Byteprüfung von Zitaten | `ai/evidence.py` | `graph import-analysis` und eingefrorene Teile | Belege an Byte-Bereichen eines Originals; getrennt von der Zeichenprüfung in der Textfassung (`documents/source_text.py`) |

Kurzbefehle:

```sh
uv run open-intelligence report "Frage" --actor "your-name"
uv run open-intelligence analyze-original <ID> --model <model> --allow-external --assess-support --actor "your-name"
uv run --with streamlit==1.50.0 python -m open_intelligence.review --store open-intelligence-store
uv run --with streamlit==1.50.0 python -m open_intelligence.review --gold eval/gold/v1
```

## Archiviert: nicht in `main`

Die Experimente der Dokumentanalyse-Phase waren nie in `main` und kommen dort auch nicht
hinein. Ihre Branches wurden am 17.11.2026 unter `archive/` umbenannt, die zugehörigen Pull
Requests geschlossen und anschließend jeder Branch in ein gleichnamiges Tag auf denselben
Commit umgewandelt; auf GitHub gibt es danach nur noch den Branch `main`. Ein archivierter Stand
wird nicht weiterentwickelt; einzelne Teile
werden bei Bedarf in einem eigenen PR nach `main` übernommen.

| Archiv-Tag | Inhalt | früherer PR |
| --- | --- | --- |
| `archive/eval/local-vs-api-document-analysis` | vollständiger Stand der Phase: Modellvergleich `bench` (Volltext, Segmente, **Zeilenbelege** `bench/lines.py`, **Abschnittsanalyse** `bench/sections.py`), Phase-B-Läufer `answer`, Architekturprüfung, Aussagenkatalog v2, Phase-3A-Diagnose, Berichte zu Modellvergleich, Test 1 und Test 2 | #85, #86, #87, #88 |
| `archive/claude/optimistic-albattani-7g1x5b`, `…-f1`, `…-phase-b` | Zwischenstände von #85–#87 (im Stand oben enthalten) | #85, #86, #87 |
| `archive/experiment/e9a-oracle-coverage`, `…/e8a-document-search`, `…/e7b-retrieval-provenance`, `…/e7a-pdf-extraction`, `…/e6-fulltext`, `…/e4-document-first`, `…/e5a-llm-passage-ranking`, `…/e5a-v2-llm-passage-ranking` | Retrieval-Experimente E4–E9a | #84, #83, #82, #81, #79, #74 |
| `archive/experiment/opensearch-poc`, `archive/experiment/opensearch-quality` | OpenSearch-Versuche | #72, #73 |
| `archive/exp/e1-candidate-pool`, `archive/codex/e1-selection-ranking-diagnosis`, `archive/claude/epic-mayer-2f1nth`, `archive/codex/e3-subquestion-ranking`, `archive/ops/archive-e3-release-2026-11-01`, `archive/exp/retrieval-diagnostics` | Experimente E1–E3, Retrieval-Diagnosen | #68, #69, #66, #62 |
| `archive/research/openaleph-architecture-2026-11-02` | Analyse der OpenAleph-Sucharchitektur | #78 |
| `archive/docs/archive-e5a-results-2026-11-02` | Verweise auf die E5a-Ergebnisarchive | #77 |
| `archive/integ/gold-final-check`, `archive/gold/finalize-v1-preview`, `archive/gold-review/owner` | Gold-Integration, Vorschau, Entscheidungen der Ownerin (auch im Tag `gold-v1-decisions-2026-10-31`) | #64 |
| `archive/plan/model-evaluation`, `archive/plan/mac-local-embeddings-experiment-exchange`, `archive/discussion/retrieval-quality-architecture` | Pläne und Diskussionen | #55, #53, #49 |
| `archive/feat/streamlit-review-ui`, `archive/review-ui-screenshots` | frühe Prüfoberfläche, Bildschirmfotos | #52 |
| `archive/compliance/lobbyregister-attribution-rights-lifecycle` | Vorstufe der Lobbyregister-Anforderungen (der Inhalt liegt in `main` unter `docs/compliance/`) | – |
| `archive/eval/gold-standard`, `archive/claude/vigilant-lovelace-ckf2m1`, `archive/eval/m0-baseline`, `archive/fix/report-evidence-binding` | bereits in `main` enthalten | – |
| `archive/scripts/ungenutzt-2026-11` (Tag auf `main` f7c3067, 25.11.2026) | Skripte ohne Aufrufer, deren Workflows am 17.11.2026 entfernt wurden: `scripts/gold_review_smoke.py`, `scripts/inv001_acquisition.py` mit `tests/test_inv001_acquisition.py`, `scripts/report_checks.py` mit dem Teil von `tests/test_reports.py`, der nur dieses Skript prüfte. `fixtures/inv-001` bleibt in `main` (GLEIF-Tests) | – |

Zurückholen, Beispiel (auf einem Tag wird nicht gearbeitet; Weiterarbeit nur auf einem neuen Branch):

```bash
git fetch origin tag archive/eval/local-vs-api-document-analysis
```

```bash
git switch -c rueckgriff archive/eval/local-vs-api-document-analysis
```

Ältere Archiv-Tags aus früheren Phasen (`archive/e5a-2026-11-02`, `archive/e5a-v2-2026-11-02`,
`gold-v1-decisions-2026-10-31`, `experiment/e3-2026-11-01` und weitere) bleiben unverändert.

### Rohdaten

Laufergebnisse wurden nie eingecheckt. Die drei GitHub-Artefakte der API-Läufe (Läufe
43882915634, 43884131587, 43886901148; Ablauf dort am 16.12.2026) und die lokalen
Vergleichsläufe von `gpt-oss:20b` (Test 1 und 2, Phase 2) liegen als Anhang am privaten
Release `archive-dokumentanalyse-2026-11` dieses Repositorys.

## Entfernte GitHub-Workflows

Am 17.11.2026 entfernt, weil sie nur eingefrorene oder archivierte Experimente ausführten (im
Git-Verlauf erhalten): `embeddings-compare`, `eval-baseline`, `eval-baseline-freeze`,
`freeze-corpus`, `gold-eval`, `gold-review`, `inv001-acquisition`, `report-check`,
`report-api-check`, `review-ui`. Verblieben: `ci`, `live-acquisition`, `source-pilot`,
`lobby-pilot`, `docker-live`, `documents-docling`, `ftm-compat`, `mac-check`.

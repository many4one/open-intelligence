# E5a: BLOCKED vor dem LLM-Ranking

**Kein Qualitätsentscheid für E5a oder E5b möglich.** Die Eingaben sind vollständig
vorhanden, aber eine feste Version des konfigurierten Mini-Modells ist mit dem
bestehenden Zugang nicht verfügbar. Gemäß Auftrag muss die Modellversion vor
dem ersten Aufruf feststehen. Deshalb wurde keine Inferenz gestartet und kein
negatives Retrievalergebnis aus diesem technischen Blocker abgeleitet.

## Geprüfte Eingaben

| Frage | Vollständige E1-B-Union | Passende Chunktexte | Geplante reguläre Batches bei maximal 20 Chunks | Neue Qualitätsmetriken |
| --- | --- | --- | --- | --- |
| de-1 | 87 | 87 | 5 | nicht gemessen |
| de-3 | 160 | 160 | 8 | nicht gemessen |
| de-4 | 113 | 113 | 6 | nicht gemessen |

Die 360 Frage-Kandidaten-Vorkommen umfassen 499267 Textzeichen bzw. 507649
UTF-8-Bytes. Alle Kandidaten stammen ausschließlich aus den eingefrorenen
E1-B-Quelllisten. Die unveränderten reinen E1-Funktionen rekonstruieren die
volle Union und ihren RRF-Rang ohne globale 50er-Grenze. Es gab keine neue Suche,
Query-Erzeugung, Embeddings oder Dokumentkandidaten. [frozen-e1-rrf.json](frozen-e1-rrf.json)
sichert sämtliche Originalfragen, Kandidatenidentitäten, Textfingerprints,
RRF-Scores und Ränge. Die Datenbank wurde nur in Actions wiederhergestellt und
read-only geprüft; Codex hat sie nicht heruntergeladen.

E1-Artefakt ID 13078017470, Run 41293347628, Commit
`f369a76962be61c0b270fa8b79c7df2479fda014`, ZIP-SHA-256
`1621a1c737ebe144ec12e8a324467d40cf9b6d1cbd798a167c80c1c2e8acd96a`:
Verfügbarkeit, Provenienz, internes Dateimanifest, Capture/Replay und Bindung
an den Index bestanden. SQLite-SHA-256
`980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5`
stimmt mit Release-Asset und unabhängigem Git-Anker überein. Public Scope,
E1-Profil, vollständige Abdeckung der 4451 Vektoren und Identität jedes
Kandidatentexts bestanden. Index, ZIP und Texte wurden im Runner wieder gelöscht.
Nachweis: [Preflight-Run 41343684628](https://github.com/many4one/open-intelligence/actions/runs/41343684628),
[preflight.json](preflight.json), [restore.json](restore.json).

## Konkreter Modellblocker

Der bestehende Endpunkt ist `api.openai.com`; der konfigurierte Zugang kann den
Modellkatalog lesen. Slot A enthält `gpt-5.4-mini`, Slot B `gpt-5.4`.
Die explizite Repository-Variable nennt für Mini 0,75/4,50 USD pro Million
Eingabe-/Ausgabetokens. Endpoint, Schlüssel und Preise fehlen somit nicht.

Der Katalog enthält in der Mini-Familie ausschließlich `gpt-5.4-mini`, ohne
festen Snapshot. Die Detailmetadaten des Alias nennen lediglich ID, Erstellzeit
und Eigentümer, keine konkrete Snapshot-Version. Zusätzlich wurde die im
[offiziellen OpenAI-SDK](https://github.com/openai/openai-python/blob/main/src/openai/types/shared_params/chat_model.py)
aufgeführte feste Version `gpt-5.4-mini-2026-03-17` direkt über einen kostenlosen
GET-Metadatenaufruf geprüft: **HTTP 404**. Das belegt ihre Nichtverfügbarkeit
für diesen beobachteten Zugang; es ist keine Aussage, dass der Snapshot generell
nicht existiert. Der Alias wird nicht als unveränderliche Version ausgegeben.

Nachweis: [Metadaten-Run 41344401878](https://github.com/many4one/open-intelligence/actions/runs/41344401878),
[model-metadata.json](model-metadata.json). Kein Versuch mit dem größeren Modell,
keine bezahlte Testinferenz und kein automatischer Modellwechsel. Für eine
Fortsetzung fehlt eine mit diesem Zugang verfügbare feste Mini-Modellversion;
danach wären Modellzulassung und konservative Token-/Versuchskontrolle vor
einem Qualitätslauf fertigzustellen. Die feste Bewertungsmethode bleibt erhalten.

## Tatsächliche Kosten, Budget und Validierung

| Größe | Tatsächlich |
| --- | --- |
| Reguläre Bewertungsaufrufe | 0 von maximal 24; vorgesehen wären 19 |
| Bezahlte Modellaufrufe / Modellwechsel | 0 / 0 |
| Eingabe-/Ausgabetokens für Inferenz | 0 / 0 |
| Modellkosten | 0,00 USD von maximal 2,00 USD |
| Vollständige E5a-Qualitätsläufe | 0 von maximal 1 |
| Eingabevorläufe | 1 |
| Metadatenvorläufe | 3, insgesamt 5 kostenlose GET-Anfragen |

Ein Metadatenexport musste wegen der Maskierung in Actions-Logs technisch
korrigiert werden; der endgültige Export ist komprimiert und hashgeprüft.
Diese Vorläufe sind keine wiederholten LLM-Bewertungen oder Qualitätsläufe.
Keine Goldlabels wurden in dieser Vorprüfung ausgewertet. Neue R2-Recall-,
Pflichtfakten- und Relevanz-≥1-Metriken sowie Auf-/Absteiger bleiben ungemessen.
Der größere Berichtsscope und die Modell-/Budgetausführung wurden am Blocker
gestoppt, um unnötigen Aufwand und Modellkosten zu vermeiden.

Die Methode wurde separat in Commit
`186a9853a948e36a4de3da4c9f2bff910d01e9f9` registriert: Skala 0–3,
exakter Chunknachweis ab Stufe 2, maximal 20 Chunks pro Batch, Nachweisfehler
unbestätigt mit effektivem Rangscore 1, Gleichstand nach unverändertem E1-RRF-Rang,
SHA-256 und Chunk-ID. Die konkrete Modellzulassung bleibt ausdrücklich offen.
Zwölf lokale synthetische Tests bestanden; die ersten neun auch im Eingabejob.
Die Tests enthalten fremde synthetische Fragen und gemockte Metadatenzugriffe.
Das ist kein Qualitätsnachweis und keine getestete produktive Budgetkontrolle.

Entscheidung: **Ausführung BLOCKED; E5b derzeit nicht durch ein E5a-Ergebnis
begründet.** Kein Qualitäts-No-Go für die ungetestete Methode. PR #75 bleibt
Draft auf Basis von main; kein Merge, keine Produktiv-/Goldänderung oder neue
Infrastruktur. Dateien und [SHA256SUMS](SHA256SUMS) bleiben dauerhaft im Branch,
auch nach Ablauf der zusätzlichen Actions-Artefakte am 8. November 2026.

# E5a-V2 Ergebnis

Status: **STOP**. Entscheidung: **technischer No-Go; Qualität nicht gemessen**.

Eigene Methode auf PR #75; fünf Kandidaten je Batch, unveränderte E1-B-Union, Skala und RRF-Tie-Breaks. Ausschließlich `gpt-5.4-mini-2026-03-17`, Temperatur 0, JSON, maximal 4096 Outputtokens. Keine neue Modellprobe.

## Technischer Abbruch

invalid or duplicated rating

Keine Qualitätsaussage aus Teilranglisten, keine fehlenden Scores ergänzt. Neue/verlorene Goldfundstellen und Baseline-vs.-V2-Metriken nicht vollständig gemessen. Kein Go für das Verfahren und kein begründetes E5b aus diesem Abbruch.

## Kosten und Laufzeit

- V2: 0.05402175 USD; historisches E5a: 0,014814 USD; zusammen: 0.06883575 USD.
- Ungeklärte konservative Reserven: 0 USD; Restbudget: 1.93116425 USD.
- V2-Inferenz-HTTP-Versuche: 18/90; Nachforderungen: 0; Modell-HTTP-Latenz gesamt: 32.753 Sekunden.
- V2-Inputtokens: 42929, darin Cache: 0; Outputtokens: 4850; Summe: 47779.
- Ranking-Wallzeit: nicht vollständig abgeschlossen Sekunden; Zeitpunkte jedes HTTP-Versuchs in `http/`.
- Kosten aus API-Usage zum geprüften Tarif 0,75 / 0,075 Cache / 4,50 USD pro Million Tokens; keine Providerrechnung.

Alle automatisierten Tests mocken Modell/HTTP. Drei bekannte Entwicklungsfragen sind kein unabhängiger allgemeiner Qualitätsnachweis. Original-SHA-256 und Chunk-IDs bleiben in Baseline/Rankings erhalten. Keine Produktionsintegration, kein Merge und keine OpenAleph-Analyse. Temporäre Eingaben werden im Actions-Cleanup gelöscht.

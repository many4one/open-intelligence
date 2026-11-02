# E7b Phase A: Verlustdiagnose

Status für Phase B: **READY**. Exakte Baseline-Reproduktion: True.

96 bestätigte Gold-IDs / 101 Stellen-Frage-Paare. Legacy-lenient ist separat; vollständige Belegmetriken erfordern alle Teile eines Matches.

Darstellung: {'single': 91, 'split_across_chunks': 5}. Vollständige Einzelchunkbelege: 91/96. Quelle vollständig: 96/96.

| Frage | Belegbegriff | k | R2 | R≥1 | Pflichtfakten |
| --- | --- | --- | --- | --- | --- |
| de-1 | legacy_lenient | 10 | 1/26 | 2/35 | 0/4 |
| de-1 | legacy_lenient | 20 | 4/26 | 6/35 | 0/4 |
| de-1 | legacy_lenient | 50 | 5/26 | 8/35 | 0/4 |
| de-1 | complete_set | 10 | 1/26 | 2/35 | 0/4 |
| de-1 | complete_set | 20 | 4/26 | 6/35 | 0/4 |
| de-1 | complete_set | 50 | 4/26 | 6/35 | 0/4 |
| de-1 | single_complete | 10 | 1/26 | 2/35 | 0/4 |
| de-1 | single_complete | 20 | 4/26 | 6/35 | 0/4 |
| de-1 | single_complete | 50 | 4/26 | 6/35 | 0/4 |
| de-3 | legacy_lenient | 10 | 0/12 | 1/17 | 1/5 |
| de-3 | legacy_lenient | 20 | 1/12 | 2/17 | 2/5 |
| de-3 | legacy_lenient | 50 | 1/12 | 3/17 | 2/5 |
| de-3 | complete_set | 10 | 0/12 | 1/17 | 1/5 |
| de-3 | complete_set | 20 | 1/12 | 2/17 | 2/5 |
| de-3 | complete_set | 50 | 1/12 | 3/17 | 2/5 |
| de-3 | single_complete | 10 | 0/12 | 1/17 | 1/5 |
| de-3 | single_complete | 20 | 1/12 | 2/17 | 2/5 |
| de-3 | single_complete | 50 | 1/12 | 3/17 | 2/5 |
| de-4 | legacy_lenient | 10 | 1/7 | 1/15 | 1/3 |
| de-4 | legacy_lenient | 20 | 4/7 | 6/15 | 3/3 |
| de-4 | legacy_lenient | 50 | 4/7 | 6/15 | 3/3 |
| de-4 | complete_set | 10 | 1/7 | 1/15 | 1/3 |
| de-4 | complete_set | 20 | 3/7 | 5/15 | 3/3 |
| de-4 | complete_set | 50 | 3/7 | 5/15 | 3/3 |
| de-4 | single_complete | 10 | 1/7 | 1/15 | 1/3 |
| de-4 | single_complete | 20 | 3/7 | 5/15 | 3/3 |
| de-4 | single_complete | 50 | 3/7 | 5/15 | 3/3 |

## Erste nachgewiesene Verluste (vollständiger Belegsatz, 101 Paare)

{'top50_candidate_cutoff': 70, 'complete_at20': 30, 'ranking_21_50_outside_top20': 1}

## Gezielte Diagnose

| Stelle | Darstellung | Frage | lenient / strict / Einzelchunkrang | erster Verlust vollständiger Belegsatz |
| --- | --- | --- | --- | --- |
| G13 | single | de-1 | {'lenient': 71, 'strict': 71, 'single_complete': 71} | top50_candidate_cutoff |
| G13 | single | de-3 | {'lenient': 84, 'strict': 84, 'single_complete': 84} | top50_candidate_cutoff |
| G25 | single | de-3 | {'lenient': 182, 'strict': 182, 'single_complete': 182} | top50_candidate_cutoff |
| G26 | single | de-3 | {'lenient': 182, 'strict': 182, 'single_complete': 182} | top50_candidate_cutoff |
| G55 | single | de-1 | {'lenient': 176, 'strict': 176, 'single_complete': 176} | top50_candidate_cutoff |
| G55 | single | de-3 | {'lenient': 210, 'strict': 210, 'single_complete': 210} | top50_candidate_cutoff |
| G58 | single | de-1 | {'lenient': 367, 'strict': 367, 'single_complete': 367} | top50_candidate_cutoff |
| G58 | single | de-3 | {'lenient': 504, 'strict': 504, 'single_complete': 504} | top50_candidate_cutoff |

Phase-B-Ansatz: Fixed overlaps address observed boundary splits; metadata gain alone is not assumed to improve BM25.
Nachweisbare vollständige Mehrchunkstellen: G23, G42, G46, G52, G60

Fehlende Seiten-/Überschriftenangaben sind diagnostiziert, aber ohne Gegenvergleich nicht als kausaler BM25-Verlust behauptet. Textoffsets ohne gespeicherten vollständigen historischen Extraktionsexport sind nicht als verifizierte Source-Slices ausgewiesen.

Vollständige lexikalische Ränge, Indexmitgliedschaften, Originalreferenzen und alle 96 Stellen in loss-matrix.json. Kein Dokumentfund oder Fragment wird als vollständige Passage gezählt. Produktivcode und Gold unverändert. Phase B noch nicht durchgeführt.

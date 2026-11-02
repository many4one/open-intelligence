# E8a – dokumentinterne Belegsuche

**NO-GO für diese A1-Variante.** Relevanz-2-Differenz @20: -7.

A0 und A1 durchsuchen ausschließlich dieselben acht bekannten Original-PDFs (61 PDF-Seiten). Dokumentauswahl wird vorausgesetzt. Ein vollständiger ausgegebener Treffer enthält höchstens 3.000 Zeichen; Top20 ist die Hauptmessung, Top50 die Diagnose. Dokumentverfügbarkeit und Teilpassagen werden nicht als vollständiger Beleg gezählt.

## Registrierte Entscheidung

| Kriterium | Erfüllt |
|---|---|
| R2_at20_gain_at_least_two | nein |
| no_required_group_regression_at20 | nein |
| de4_all_three_required_groups_at20 | ja |
| no_incorrect_localization_for_complete_evidence | ja |
| equal_budgets | ja |

## Metriken

R2/R≥1 und Pflichtfakten verwenden unverändert `evaluate_gold.question_metrics`. Tabellenzellen werden dort als gemeinsame Einheit aggregiert. Die zusätzliche Spalte „Tabellen vollständig“ verlangt dagegen sämtliche relevanten Goldzellen einer Tabelle. Gemeinsame Zellen und Mehrfachzuordnungen zählen nicht als unabhängige Einheiten.

| Frage | Verfahren | k | R2 vollständig | R≥1 vollständig | Pflichtgruppen | Tabellen vollständig | Lokalisierung korrekt | Belegte Dokumente |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| de-1 | A0 | 10 | 5/26 | 9/35 | 0/4 | – | – | – |
| de-1 | A0 | 20 | 10/26 | 14/35 | 2/4 | 1/3 | 11/11 | 3 |
| de-1 | A0 | 50 | 10/26 | 14/35 | 2/4 | 1/3 | 11/11 | 3 |
| de-1 | A1 | 10 | 1/26 | 4/35 | 0/4 | – | – | – |
| de-1 | A1 | 20 | 4/26 | 8/35 | 0/4 | 1/3 | 10/10 | 3 |
| de-1 | A1 | 50 | 6/26 | 11/35 | 0/4 | 2/3 | 16/16 | 3 |
| de-3 | A0 | 10 | 1/12 | 1/17 | 1/5 | – | – | – |
| de-3 | A0 | 20 | 3/12 | 5/17 | 3/5 | 0/0 | 4/4 | 4 |
| de-3 | A0 | 50 | 3/12 | 6/17 | 3/5 | 0/0 | 7/7 | 4 |
| de-3 | A1 | 10 | 0/12 | 1/17 | 1/5 | – | – | – |
| de-3 | A1 | 20 | 0/12 | 1/17 | 1/5 | 0/0 | 1/1 | 1 |
| de-3 | A1 | 50 | 1/12 | 3/17 | 2/5 | 0/0 | 7/7 | 3 |
| de-4 | A0 | 10 | 2/7 | 2/15 | 2/3 | – | – | – |
| de-4 | A0 | 20 | 2/7 | 3/15 | 2/3 | 0/0 | 3/3 | 3 |
| de-4 | A0 | 50 | 2/7 | 7/15 | 2/3 | 0/0 | 9/9 | 5 |
| de-4 | A1 | 10 | 3/7 | 4/15 | 2/3 | – | – | – |
| de-4 | A1 | 20 | 4/7 | 5/15 | 3/3 | 0/0 | 5/5 | 2 |
| de-4 | A1 | 50 | 4/7 | 8/15 | 3/3 | 0/0 | 11/11 | 4 |

## Antworten auf die Forschungsfragen

1. Bei bekannter Dokumentauswahl beträgt der A1-Gewinn an vollständigen R2-Einheiten @20 -7. Das registrierte Gesamtergebnis lautet NO-GO. Ein Vergleich mit unbekannter Dokumentauswahl wurde hier nicht durchgeführt.
2. Vollständige Pflichtfaktgruppen @20 über die drei Fragen: A0 7/12, A1 4/12. Das sind Frage-Gruppen, keine voneinander unabhängigen Einzelzellen.
3. Jede fehlende relevante Stelle, ihr tatsächlich ausgegebener Rang, Kandidatenstatus und erster nachgewiesener Verlustpunkt stehen unten und in `loss-matrix.json`.
4. Alle acht PDFs sind verfügbar und gehasht. Die verbleibenden Verluste entstehen in Kandidatenbildung, Bereichsauswahl, lexikalischer Suche, Duplikatunterdrückung, Ranking oder Ausgabe innerhalb dieses Bestands. Der früheste beobachtete Verlustpunkt ist keine isolierte Kausalanalyse einzelner Parameter.
5. Kein Übergang zu E8b auf Grundlage dieser A1-Variante empfohlen: Das vorab definierte dokumentinterne Erfolgskriterium ist nicht erfüllt.

## Fehlende relevante Belege @20

### A0 / de-1

- G15 (20/12988, F-cumcum-in-progress-2023): rank_below_50; erster vollständiger Rang 90.
- G19 (21/7322, F-bafin-survey-2025-burden): rank_below_50; erster vollständiger Rang 116.
- G21 (21/7322, F-insurers-2025): rank_below_50; erster vollständiger Rang 116.
- G22 (21/915, F-no-cases-after-36a): rank_below_50; erster vollständiger Rang 109.
- G38 (21/915, F-provisions-18-institutes): rank_below_50; erster vollständiger Rang 127.
- G39 (21/915, F-provisions-insurers-71m): rank_below_50; erster vollständiger Rang 71.
- G40 (21/915, F-provisions-kvg-none): rank_below_50; erster vollständiger Rang 71.
- G41 (21/915, F-kvg-repayment-guarantee): rank_below_50; erster vollständiger Rang 71.
- G42 (21/915, F-no-insolvency-risk): rank_below_50; erster vollständiger Rang 160.
- G43 (21/915, F-cumcum-in-progress-2024): rank_below_50; erster vollständiger Rang 63.
- G46 (21/7322, F-bafin-survey-2025-banks): rank_below_50; erster vollständiger Rang 162.
- G47 (21/7322, F-bafin-survey-comparability): rank_below_50; erster vollständiger Rang 156.
- G48 (21/7322, F-bafin-survey-2025-securities): rank_below_50; erster vollständiger Rang 116.
- G49 (21/7322, F-bafin-survey-2025-burden-by-area): rank_below_50; erster vollständiger Rang 116.
- G50 (21/7322, F-bafin-survey-2025-burden-by-area): rank_below_50; erster vollständiger Rang 116.
- G55 (21/7322, F-burden-not-fiscal-assessment): rank_below_50; erster vollständiger Rang 116.
- G56 (21/7322, F-burden-double-counting): rank_below_50; erster vollständiger Rang 116.
- G57 (21/7322, F-burden-includes-paid-and-future): rank_below_50; erster vollständiger Rang 116.
- G58 (21/7322, F-burden-not-only-tax): rank_below_50; erster vollständiger Rang 116.
- G69 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G70 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G71 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G72 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G73 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G74 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G75 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G76 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G77 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G78 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G79 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G80 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G81 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G82 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G83 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G84 (21/915, F-cumcum-in-progress-by-year): rank_below_50; erster vollständiger Rang 113.
- G85 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G86 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G87 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G88 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G89 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G90 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G91 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G92 (21/915, F-provisions-by-institute): rank_below_50; erster vollständiger Rang 211.
- G93 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G94 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G95 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G96 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G97 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G98 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G99 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G100 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G101 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.
- G102 (21/915, F-provisions-by-institute): lexical_search_no_complete_candidate; erster vollständiger Rang None.

### A0 / de-3

- G25 (21/915, F-govt-not-estimable): rank_below_50; erster vollständiger Rang 98.
- G26 (21/915, F-govt-not-estimable): rank_below_50; erster vollständiger Rang 98.
- G28 (21/226, C-spengel-28.5): rank_below_50; erster vollständiger Rang 153.
- G29 (21/548, C-38.5-40): rank_21_to_50; erster vollständiger Rang 39.
- G33 (21/7322, C-spengel-28.5): rank_below_50; erster vollständiger Rang 127.
- G52 (21/915, F-cumcum-definition): rank_below_50; erster vollständiger Rang 138.
- G53 (21/915, F-cumcum-definition): rank_below_50; erster vollständiger Rang 138.
- G54 (21/915, F-cumcum-case-by-case): rank_below_50; erster vollständiger Rang 98.
- G55 (21/7322, F-burden-not-fiscal-assessment): rank_below_50; erster vollständiger Rang 100.
- G56 (21/7322, F-burden-double-counting): rank_below_50; erster vollständiger Rang 100.
- G57 (21/7322, F-burden-includes-paid-and-future): rank_below_50; erster vollständiger Rang 100.
- G58 (21/7322, F-burden-not-only-tax): rank_below_50; erster vollständiger Rang 100.

### A0 / de-4

- G1 (20/12988, F-cumex-closed-2023): rank_below_50; erster vollständiger Rang 54.
- G2 (20/12988, F-cumcum-closed-2023): rank_below_50; erster vollständiger Rang 54.
- G5 (21/915, F-payments-not-recorded): rank_below_50; erster vollständiger Rang 93.
- G6 (20/14669, F-warburg-reclaimed-2020): rank_21_to_50; erster vollständiger Rang 25.
- G7 (20/14669, F-warburg-paid-2020): rank_below_50; erster vollständiger Rang 52.
- G8 (20/14669, F-warburg-paid-2020): rank_below_50; erster vollständiger Rang 202.
- G9 (21/2720, C-afd-cumex-recovered): rank_21_to_50; erster vollständiger Rang 33.
- G10 (21/2720, C-afd-cumcum-reclaimed-2025): rank_21_to_50; erster vollständiger Rang 33.
- G11 (21/548, C-linke-bmf-report-2023): rank_21_to_50; erster vollständiger Rang 45.
- G59 (21/915, F-payments-scope-final-cases): rank_below_50; erster vollständiger Rang 93.
- G60 (21/915, F-payments-scope-final-cases): rank_below_50; erster vollständiger Rang 93.
- G61 (21/7322, F-bafin-survey-method-paid-vs-future): rank_below_50; erster vollständiger Rang 145.

### A1 / de-1

- G13 (21/915, F-cumcum-in-progress-2024): rank_below_50; erster vollständiger Rang 93.
- G14 (21/915, F-cumcum-closed-2024): rank_below_50; erster vollständiger Rang 93.
- G15 (20/12988, F-cumcum-in-progress-2023): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G19 (21/7322, F-bafin-survey-2025-burden): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G21 (21/7322, F-insurers-2025): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G22 (21/915, F-no-cases-after-36a): rank_below_50; erster vollständiger Rang 129.
- G36 (21/915, F-bafin-insurers-14-of-277): deduplication_removed_complete_candidates; erster vollständiger Rang None.
- G37 (21/915, F-bafin-kvg-5): deduplication_removed_complete_candidates; erster vollständiger Rang None.
- G38 (21/915, F-provisions-18-institutes): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G39 (21/915, F-provisions-insurers-71m): rank_below_50; erster vollständiger Rang 143.
- G40 (21/915, F-provisions-kvg-none): rank_below_50; erster vollständiger Rang 143.
- G41 (21/915, F-kvg-repayment-guarantee): rank_below_50; erster vollständiger Rang 143.
- G42 (21/915, F-no-insolvency-risk): rank_below_50; erster vollständiger Rang 92.
- G43 (21/915, F-cumcum-in-progress-2024): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G44 (21/915, F-36a-effective): rank_21_to_50; erster vollständiger Rang 25.
- G45 (21/915, F-no-cases-after-36a): rank_21_to_50; erster vollständiger Rang 27.
- G46 (21/7322, F-bafin-survey-2025-banks): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G47 (21/7322, F-bafin-survey-comparability): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G48 (21/7322, F-bafin-survey-2025-securities): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G49 (21/7322, F-bafin-survey-2025-burden-by-area): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G50 (21/7322, F-bafin-survey-2025-burden-by-area): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G55 (21/7322, F-burden-not-fiscal-assessment): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G56 (21/7322, F-burden-double-counting): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G57 (21/7322, F-burden-includes-paid-and-future): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G58 (21/7322, F-burden-not-only-tax): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G69 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G70 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G71 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G72 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G73 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G74 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G75 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G76 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G77 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G78 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G79 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G80 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G81 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G82 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G83 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G84 (21/915, F-cumcum-in-progress-by-year): rank_21_to_50; erster vollständiger Rang 21.
- G85 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G86 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G87 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G88 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G89 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G90 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G91 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G92 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G93 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G94 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G95 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G96 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G97 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G98 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G99 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G100 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G101 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G102 (21/915, F-provisions-by-institute): coarse_gate_no_complete_candidate; erster vollständiger Rang None.

### A1 / de-3

- G13 (21/915, F-cumcum-in-progress-2024): rank_below_50; erster vollständiger Rang 109.
- G25 (21/915, F-govt-not-estimable): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G26 (21/915, F-govt-not-estimable): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G27 (21/548, F-govt-no-evidence-of-damage): rank_below_50; erster vollständiger Rang 63.
- G28 (21/226, C-spengel-28.5): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G29 (21/548, C-38.5-40): rank_below_50; erster vollständiger Rang 51.
- G30 (21/548, C-pua-cumex-10-12): rank_below_50; erster vollständiger Rang 63.
- G31 (21/2720, C-afd-36): rank_21_to_50; erster vollständiger Rang 44.
- G32 (20/12988, F-cumex-in-progress-2023): rank_21_to_50; erster vollständiger Rang 37.
- G52 (21/915, F-cumcum-definition): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G53 (21/915, F-cumcum-definition): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G54 (21/915, F-cumcum-case-by-case): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G55 (21/7322, F-burden-not-fiscal-assessment): rank_below_50; erster vollständiger Rang 134.
- G56 (21/7322, F-burden-double-counting): rank_below_50; erster vollständiger Rang 134.
- G57 (21/7322, F-burden-includes-paid-and-future): rank_below_50; erster vollständiger Rang 134.
- G58 (21/7322, F-burden-not-only-tax): rank_below_50; erster vollständiger Rang 135.

### A1 / de-4

- G1 (20/12988, F-cumex-closed-2023): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G2 (20/12988, F-cumcum-closed-2023): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G6 (20/14669, F-warburg-reclaimed-2020): rank_below_50; erster vollständiger Rang 68.
- G7 (20/14669, F-warburg-paid-2020): rank_below_50; erster vollständiger Rang 83.
- G8 (20/14669, F-warburg-paid-2020): rank_below_50; erster vollständiger Rang 68.
- G9 (21/2720, C-afd-cumex-recovered): rank_21_to_50; erster vollständiger Rang 39.
- G10 (21/2720, C-afd-cumcum-reclaimed-2025): rank_21_to_50; erster vollständiger Rang 39.
- G11 (21/548, C-linke-bmf-report-2023): coarse_gate_no_complete_candidate; erster vollständiger Rang None.
- G12 (20/14011, C-linke-200m): rank_21_to_50; erster vollständiger Rang 24.
- G61 (21/7322, F-bafin-survey-method-paid-vs-future): coarse_gate_no_complete_candidate; erster vollständiger Rang None.

## Verlustpunkte

```json
{
  "A0": {
    "rank_below_50": 62,
    "complete_at20": 24,
    "rank_21_to_50": 5,
    "lexical_search_no_complete_candidate": 10
  },
  "A1": {
    "coarse_gate_no_complete_candidate": 42,
    "complete_at20": 16,
    "rank_below_50": 18,
    "rank_21_to_50": 23,
    "deduplication_removed_complete_candidates": 2
  }
}
```

Vollständiger Wortlaut, PDF-Seiten und Exportlokatoren bleiben in den zwölf Top20-/Top50-Dateien erhalten. Die vollständigen Kandidaten, unterdrückten Überlappungen, Bereichsränge und die Diagnoseranglisten werden zusätzlich dauerhaft im Release aufbewahrt.

## Ressourcen und Reproduktion

Einzelmessung auf einem Actions-Runner. Keine behaupteten Performancevorteile. Importdauer und Indexgröße stehen pro Index, Abfragelatenzen pro Frage in `resources-search.json` und `search-diagnostics.json`. A1 benötigt Bereichs- und Passagenindex. CPU und RAM-Spitzen werden kumulativ angegeben; isolierte RAM-Spitzen pro Verfahren sind unbekannt.

```json
{
  "A0_import_seconds": 0.8359525619999886,
  "A1_coarse_import_seconds": 0.2181568000000027,
  "A1_fine_import_seconds": 0.5217731079999908,
  "A0_index_bytes": 635579,
  "A1_index_bytes": 947948,
  "client_cpu_seconds_cumulative": 5.150201763,
  "client_peak_rss_bytes_cumulative": 52428800,
  "server_memory_peak_bytes_cumulative": 1038159872,
  "server_cpu_usage_usec_cumulative": 63129622,
  "isolated_per_method_ram_peak": null,
  "documents": 8,
  "pdf_pages": 61,
  "A0_passages": 243,
  "A1_passages": 334,
  "A1_coarse_regions": 63,
  "limitations": "Single cumulative run; A1 uses two indices. Unknown values are null; no performance advantage claimed."
}
```

Run: https://github.com/many4one/open-intelligence/actions/runs/41508699167
Methoden-Freeze: `dc8ccd004587f1302a42f0391401d788b0566e5d`.
Suchcommit: `86ee8642d4f8753e94609e331d84cf5eb67d14eb`. Die Registrierung und alle Eingabe-/Ausgabe-SHA-256 sind im Branch und im Release dokumentiert.

Reproduktion ausschließlich in Actions: Releaseassets herunterladen, `prepare.py`, isoliertes Compose, `search.py`, `evaluate.py`, `report.py`, `publish.py`. Der Suchlauf-Lock verhindert einen zweiten registrierten A1-Lauf. Eine spätere technische Auswertungsreparatur muss gespeicherte Treffer wiederverwenden.

## Historischer Kontext und Grenzen

E7b verwendete 201 Dokumente und ist keine vergleichbare Kontrollgruppe. Die historischen Zahlen werden unverändert in `historical-e7b.json` archiviert; ausschließlich A0 ist die E8a-Kontrolle. Eine vollständige Repräsentation aller Goldstellen garantiert keine vollständige ausgegebene Evidenz. A1-Regeln wurden vor der Goldauswertung festgeschrieben und nach ihr nicht angepasst. Abschnittsgrenzen sind konservative Texthypothesen; unsichere Abschnitte werden nicht erfunden. Die manuelle semantische Prüfung der gesicherten Passagen ist noch offen; Text-/Lokatorprüfung ist davon getrennt. Keine unabhängige Tatsachenbestätigung, Produktivintegration, Folgevariante oder Merge.

Quellen: Deutscher Bundestag/Bundesrat – DIP, BT-Drucksachen 20/12988, 20/14011, 21/548, 21/915, 21/7322, 21/2720, 21/226, 20/14669. Poppler-Texte sind maschinelle Ableitungen; Original-PDFs bleiben unverändert.

Dauerhaftes Release: https://github.com/many4one/open-intelligence/releases/tag/e8a-doc-search-dc8ccd004587

Archiv SHA-256: `61f951909c44f3e9c26725c7b7cf4efbabf59e7f3319127680d8a4b5793c4d12`.

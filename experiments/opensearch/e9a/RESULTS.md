# E9a – theoretisch erreichbare Belegabdeckung

Nachträgliche Oracle-Diagnose der unveränderten vollständigen E8a-Kandidaten. Keine Retrieval-Variante, kein Produktivcode und keine Goldänderung.

Actions: https://github.com/many4one/open-intelligence/actions/runs/41517535088

E8a-Reproduktion: **EXACT_MATCH** für comparison.json und die vollständige loss-matrix.json, einschließlich aller registrierten Cutoffs 10/20/50. Archiv-SHA-256, Goldmanifest, Kandidatentexte und Quelllokatoren geprüft; beide gesicherten Archive stimmen überein.

Kandidaten: {'A0': 243, 'A1': 334, 'Union': 577}; unvereinbare Deduplikationspaare: {'A0': 14, 'A1': 70, 'Union': 415}.

Solver: OR-Tools 9.14.6206, CP-SAT, ein Worker, Seed 0, maximal 180 s je Problem. Statuszahlen: {'OPTIMAL': 378}. Alle gefundenen zulässigen Lösungen optimal: True.

**Lesart:** Die Oracle-Spalten zeigen je Zeile getrennt optimierte Werte. Der gemeinsame lexikographische Zeuge wird zusätzlich berichtet. Eine Tabelleneinheit zählt nach unveränderter E8a-Logik bereits bei einer vollständig belegten zugehörigen Zelle; vollständige Tabellenbelege verlangen sämtliche relevanten Goldzellen. Keine Addition gemeinsamer Zellen oder mehrfacher Treffer.

## de-1: Was sind die bisherigen wichtigsten Ergebnisse zu Cum-Cum?

| Kennzahl | A0 @20 | A1 @20 | Oracle A0 | Oracle A1 | Oracle Union |
|---|---:|---:|---:|---:|---:|
| Vollständige R2-Einheiten | 10/26 | 4/26 | 26/26 | 26/26 | 26/26 |
| Pflichtgruppen | 2/4 | 0/4 | 4/4 | 4/4 | 4/4 |
| Vollständige R≥1-Einheiten | 14/35 | 8/35 | 35/35 | 35/35 | 35/35 |
| Vollständige Tabellenbelege | 1/3 | 1/3 | 3/3 | 3/3 | 3/3 |

### Budgetdiagnose

Unabhängige Maxima als R2 / Pflichtgruppen / R≥1 / vollständige Tabellen; 30 und 50 sind ausschließlich diagnostisch.

| Kandidatenmenge | 20 Treffer | 30 Treffer | 50 Treffer |
|---|---|---|---|
| A0 | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 |
| A1 | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 |
| Union | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 | 26 / 4 / 35 / 3 |

### A0: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [26, 4, 35, 3] (R2/Gruppen/R≥1/Tabellen), 17 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e7b-127d71113b419dbd7e37b02e629f465b0400ae38`, `e7b-2b845d37aa0730ca464e20e50b59d6189c2af69b`, `e7b-4f941fe3c6e1df52661916b385b5c7e34c472895`, `e7b-60c30caf22f5b081421376b0a4d0dd15c69226fc`, `e7b-817d17d1af5e914312ccee3abe8c22bb9d1a6407`, `e7b-87345a354a43d614ae78a2f451a5879684c804af`, `e7b-8c1ac7a2e982883b38da0dde0ec5f238be34db2d`, `e7b-8c500e8f7f7eea87c96717d8543b21f6f1926a03`, `e7b-92ca721e3d929269464a2336414d1dceb9a38c56`, `e7b-970459748a2eb4e28327ea6a9c9d82c4e8d421d6`, `e7b-ae35beeb28e8f183db5ded655a3bac39a8a6278f`, `e7b-c9ed76d738879309f0eb4fc93112c08a1fff76a9`, `e7b-ccb6d20892e7c9835a2f96159439d0e1190b7085`, `e7b-dea12542b373a65958b7540b4c94265372f578c5`, `e7b-e57a0588794563a37027870f470555612f473f37`, `e7b-eeaab720aefb369fe03dd7539567e01c7b8f167a`, `e7b-f76966ddf1572c406451395509652c258b3463e8`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 16 | 16 |
| Alle individuell erreichbaren relevanten Goldstellen | 17 | 17 |
| Alle Pflichtgruppen | 2 | 2 |
| Alle vollständigen Tabellen | 4 | 4 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-bafin-survey-2025-burden.
- Gruppe 3: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e7b-dea12542b373a65958b7540b4c94265372f578c5` | 8 | 9 | 2 | 9 | 21/7322 / [2, 3] |
| `e7b-817d17d1af5e914312ccee3abe8c22bb9d1a6407` | 5 | 5 | 0 | 7 | 21/915 / [3, 4] |
| `e7b-99235abf157f752fcd346045951ef24047cb52e3` | 4 | 5 | 2 | 5 | 21/7322 / [2] |
| `e7b-970459748a2eb4e28327ea6a9c9d82c4e8d421d6` | 4 | 4 | 0 | 4 | 21/915 / [4, 5] |
| `e7b-ac3320d991f620a8dcdea09ea7aa103d307e54cd` | 3 | 3 | 0 | 5 | 21/915 / [3] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'complete_at20': 16, 'rank_below_50': 43, 'lexical_search_no_complete_candidate': 10}.

### A1: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [26, 4, 35, 3] (R2/Gruppen/R≥1/Tabellen), 15 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e8a-23d1860897336d3d31d4b314d81757003f6311a1`, `e8a-644e2c05ab88d5976994a34bdeb3469c947a126d`, `e8a-83f8b15b2882cca774449713dfe70c2884ae59a8`, `e8a-8424b454f8361d703c2ed41b61f92fc16c06d96f`, `e8a-90412edda995e8ddc01fa60fac87321cb2e8284e`, `e8a-9acdd47246e88f729c06eeae8810e272e7f41cf4`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-a4bfb6c08499c48395c690b774cf919e233edcd6`, `e8a-a76cda3dd9d2b38371cbf368c110f61a061eb440`, `e8a-baf44f8fa72fbc1d53cb1ae05102a34c132689e6`, `e8a-bb14ee87f1a132af719648384b5173fb35fcde34`, `e8a-d42906c41a113aad6f58763c925afb7daacbe056`, `e8a-d505c2e9bd1f602c9f4228331ec1abd1d8089355`, `e8a-d787f3a38459c6a5be5da636a48de7ee756eebdf`, `e8a-fb3528aa31457886ed74ef55c47f88021c1cd565`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 14 | 14 |
| Alle individuell erreichbaren relevanten Goldstellen | 15 | 15 |
| Alle Pflichtgruppen | 2 | 2 |
| Alle vollständigen Tabellen | 3 | 3 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-bafin-survey-2025-burden.
- Gruppe 3: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e8a-0fd13efed78601dc0d821b63f00307735ab3a06d` | 7 | 8 | 2 | 8 | 21/7322 / [2] |
| `e8a-d42906c41a113aad6f58763c925afb7daacbe056` | 7 | 8 | 2 | 8 | 21/7322 / [2, 3] |
| `e8a-b419cd08f777d35fa28de3e700ac62be672bff65` | 6 | 7 | 2 | 7 | 21/7322 / [2, 3] |
| `e8a-cf5cca7e2a37a7600776e3355d4f17649139c764` | 5 | 6 | 0 | 20 | 21/915 / [3, 4] |
| `e8a-4ac6b63164aecd7e4340c1eb20b0484843555720` | 5 | 6 | 2 | 6 | 21/7322 / [2] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'rank_below_50': 7, 'coarse_gate_no_complete_candidate': 32, 'complete_at20': 10, 'deduplication_removed_complete_candidates': 2, 'rank_21_to_50': 18}.

### Union: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [26, 4, 35, 3] (R2/Gruppen/R≥1/Tabellen), 15 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e7b-817d17d1af5e914312ccee3abe8c22bb9d1a6407`, `e7b-87345a354a43d614ae78a2f451a5879684c804af`, `e8a-23d1860897336d3d31d4b314d81757003f6311a1`, `e8a-644e2c05ab88d5976994a34bdeb3469c947a126d`, `e8a-7c9d7fef749afb2ea48d4d6f49afcc0a1e97a961`, `e8a-83f8b15b2882cca774449713dfe70c2884ae59a8`, `e8a-8424b454f8361d703c2ed41b61f92fc16c06d96f`, `e8a-9acdd47246e88f729c06eeae8810e272e7f41cf4`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-a4bfb6c08499c48395c690b774cf919e233edcd6`, `e8a-bb14ee87f1a132af719648384b5173fb35fcde34`, `e8a-c6321b4d749aba66749c68d88e79f5d56224a0d7`, `e8a-cce43b1a74a23a8bfecb6881650e18e7457ce1e7`, `e8a-d42906c41a113aad6f58763c925afb7daacbe056`, `e8a-d505c2e9bd1f602c9f4228331ec1abd1d8089355`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 14 | 14 |
| Alle individuell erreichbaren relevanten Goldstellen | 15 | 15 |
| Alle Pflichtgruppen | 2 | 2 |
| Alle vollständigen Tabellen | 3 | 3 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-bafin-survey-2025-burden.
- Gruppe 3: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e7b-dea12542b373a65958b7540b4c94265372f578c5` | 8 | 9 | 2 | 9 | 21/7322 / [2, 3] |
| `e8a-0fd13efed78601dc0d821b63f00307735ab3a06d` | 7 | 8 | 2 | 8 | 21/7322 / [2] |
| `e8a-d42906c41a113aad6f58763c925afb7daacbe056` | 7 | 8 | 2 | 8 | 21/7322 / [2, 3] |
| `e8a-b419cd08f777d35fa28de3e700ac62be672bff65` | 6 | 7 | 2 | 7 | 21/7322 / [2, 3] |
| `e8a-cf5cca7e2a37a7600776e3355d4f17649139c764` | 5 | 6 | 0 | 20 | 21/915 / [3, 4] |
## de-3: Was sagen die Bundestagsdokumente zum Ausmaß der Cum-Ex- und Cum-Cum-Skandale?

| Kennzahl | A0 @20 | A1 @20 | Oracle A0 | Oracle A1 | Oracle Union |
|---|---:|---:|---:|---:|---:|
| Vollständige R2-Einheiten | 3/12 | 0/12 | 12/12 | 12/12 | 12/12 |
| Pflichtgruppen | 3/5 | 1/5 | 5/5 | 5/5 | 5/5 |
| Vollständige R≥1-Einheiten | 5/17 | 1/17 | 17/17 | 17/17 | 17/17 |
| Vollständige Tabellenbelege | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |

### Budgetdiagnose

Unabhängige Maxima als R2 / Pflichtgruppen / R≥1 / vollständige Tabellen; 30 und 50 sind ausschließlich diagnostisch.

| Kandidatenmenge | 20 Treffer | 30 Treffer | 50 Treffer |
|---|---|---|---|
| A0 | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 |
| A1 | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 |
| Union | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 | 12 / 5 / 17 / 0 |

### A0: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [12, 5, 17, 0] (R2/Gruppen/R≥1/Tabellen), 10 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e7b-1b2091dc13a7c33d219d5d47370f97d426e3cf0f`, `e7b-3118c4a0aa209001d6032249699a851aee561644`, `e7b-3742caec0dafc439cd37c95a85a7cdd70dc587ac`, `e7b-62137192db321b4fb1f6b2d5d7556ebdf3127664`, `e7b-92b15f1250c224e9331f4739a4b79bf0580b8b8e`, `e7b-aa4b98a0421aa1b555121c6f3e43e5c764ed66e0`, `e7b-c9e5c8a205eb5ed27a5994a901494622471ec7a2`, `e7b-cb5e26cde4d4f7682e448f06af99218fa3055242`, `e7b-d2c4ec6091bd27250bb52bb2ce07fc793fa1c17d`, `e7b-dea12542b373a65958b7540b4c94265372f578c5`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 10 | 10 |
| Alle individuell erreichbaren relevanten Goldstellen | 10 | 10 |
| Alle Pflichtgruppen | 5 | 5 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-in-progress-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 2: 1 Passage(n); Alternativen: C-spengel-28.5.
- Gruppe 3: 1 Passage(n); Alternativen: F-govt-not-estimable, F-govt-no-evidence-of-damage.
- Gruppe 4: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e7b-dea12542b373a65958b7540b4c94265372f578c5` | 4 | 4 | 1 | 4 | 21/7322 / [2, 3] |
| `e7b-92b15f1250c224e9331f4739a4b79bf0580b8b8e` | 3 | 3 | 1 | 3 | 21/915 / [7] |
| `e7b-99235abf157f752fcd346045951ef24047cb52e3` | 3 | 3 | 1 | 3 | 21/7322 / [2] |
| `e7b-c9ed76d738879309f0eb4fc93112c08a1fff76a9` | 3 | 3 | 1 | 3 | 21/915 / [7, 8] |
| `e7b-3742caec0dafc439cd37c95a85a7cdd70dc587ac` | 1 | 2 | 1 | 2 | 21/548 / [5] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'complete_at20': 5, 'rank_below_50': 11, 'rank_21_to_50': 1}.

### A1: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [12, 5, 17, 0] (R2/Gruppen/R≥1/Tabellen), 9 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e8a-39d5d6fdc4906f62580d8395851e393acff5bc00`, `e8a-58dbc973bc5bd5d9890a1213a7d49c03c5434b36`, `e8a-73ed9c578dc119ae8ae3cccdd033a556e74b4372`, `e8a-8e410535eb85cb0e592ec436bcc8cf37da5211ce`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-b89092ee3a522e6447984243aeca3bd4ddffbf6c`, `e8a-c57612d05162e1f109409d479b3a7bafb46491da`, `e8a-d42906c41a113aad6f58763c925afb7daacbe056`, `e8a-fadcdf500b697242010d8c8eb2c9cbb426de9e62`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 9 | 9 |
| Alle individuell erreichbaren relevanten Goldstellen | 9 | 9 |
| Alle Pflichtgruppen | 5 | 5 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-in-progress-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 2: 1 Passage(n); Alternativen: C-spengel-28.5.
- Gruppe 3: 1 Passage(n); Alternativen: F-govt-not-estimable, F-govt-no-evidence-of-damage.
- Gruppe 4: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e8a-2da79cc772b92e2a324dd78fca1508438f85913c` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-5871444c15765a196ad8c666703545a3aa9f4f52` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-73ed9c578dc119ae8ae3cccdd033a556e74b4372` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-755e5f5c47a9b366141b966e0f6c7f31e5f14016` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-d42906c41a113aad6f58763c925afb7daacbe056` | 4 | 4 | 1 | 4 | 21/7322 / [2, 3] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'rank_below_50': 8, 'coarse_gate_no_complete_candidate': 6, 'rank_21_to_50': 2, 'complete_at20': 1}.

### Union: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [12, 5, 17, 0] (R2/Gruppen/R≥1/Tabellen), 9 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e8a-1905c93b02e33130dd44990956d5de7591896085`, `e8a-39d5d6fdc4906f62580d8395851e393acff5bc00`, `e8a-4717e5de9d0a9f49e766e904720e09ef84239d29`, `e8a-5871444c15765a196ad8c666703545a3aa9f4f52`, `e8a-58dbc973bc5bd5d9890a1213a7d49c03c5434b36`, `e8a-73dc1a0187a8a0b97b71dbeb36ea198d1eba1440`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-9d6328e54865b7470de52b43773899dc36235a11`, `e8a-d42906c41a113aad6f58763c925afb7daacbe056`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 9 | 9 |
| Alle individuell erreichbaren relevanten Goldstellen | 9 | 9 |
| Alle Pflichtgruppen | 5 | 5 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-in-progress-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-in-progress-2024.
- Gruppe 2: 1 Passage(n); Alternativen: C-spengel-28.5.
- Gruppe 3: 1 Passage(n); Alternativen: F-govt-not-estimable, F-govt-no-evidence-of-damage.
- Gruppe 4: 1 Passage(n); Alternativen: F-burden-not-fiscal-assessment, F-burden-double-counting, F-burden-includes-paid-and-future, F-burden-not-only-tax.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e8a-2da79cc772b92e2a324dd78fca1508438f85913c` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-5871444c15765a196ad8c666703545a3aa9f4f52` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-73ed9c578dc119ae8ae3cccdd033a556e74b4372` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e8a-755e5f5c47a9b366141b966e0f6c7f31e5f14016` | 5 | 5 | 1 | 5 | 21/915 / [7] |
| `e7b-dea12542b373a65958b7540b4c94265372f578c5` | 4 | 4 | 1 | 4 | 21/7322 / [2, 3] |
## de-4: Wie viel Steuern haben die Finanzbehörden von Banken zurückgefordert und tatsächlich zurückerhalten?

| Kennzahl | A0 @20 | A1 @20 | Oracle A0 | Oracle A1 | Oracle Union |
|---|---:|---:|---:|---:|---:|
| Vollständige R2-Einheiten | 2/7 | 4/7 | 7/7 | 7/7 | 7/7 |
| Pflichtgruppen | 2/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| Vollständige R≥1-Einheiten | 3/15 | 5/15 | 15/15 | 15/15 | 15/15 |
| Vollständige Tabellenbelege | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |

### Budgetdiagnose

Unabhängige Maxima als R2 / Pflichtgruppen / R≥1 / vollständige Tabellen; 30 und 50 sind ausschließlich diagnostisch.

| Kandidatenmenge | 20 Treffer | 30 Treffer | 50 Treffer |
|---|---|---|---|
| A0 | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 |
| A1 | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 |
| Union | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 | 7 / 3 / 15 / 0 |

### A0: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [7, 3, 15, 0] (R2/Gruppen/R≥1/Tabellen), 10 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e7b-104b0a123fffbe8723d57d8908e634b9df79485a`, `e7b-4adc1ef2d8e7155950dc774d991d38a0c8804812`, `e7b-548f8760da8443558b68deff0109a7b95abc9128`, `e7b-5f915adf185b7c874875e150cd21445e202dd629`, `e7b-60c30caf22f5b081421376b0a4d0dd15c69226fc`, `e7b-79e553c3f5d5bfba6894a4581828ac354b408edb`, `e7b-aa4b98a0421aa1b555121c6f3e43e5c764ed66e0`, `e7b-c1465bec316ff0d7eb891f5e15e69a552d931576`, `e7b-c9e5c8a205eb5ed27a5994a901494622471ec7a2`, `e7b-d2c4ec6091bd27250bb52bb2ce07fc793fa1c17d`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 10 | 10 |
| Alle individuell erreichbaren relevanten Goldstellen | 10 | 10 |
| Alle Pflichtgruppen | 3 | 3 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-closed-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-payments-not-recorded, F-payments-scope-final-cases.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e7b-548f8760da8443558b68deff0109a7b95abc9128` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e7b-aa4b98a0421aa1b555121c6f3e43e5c764ed66e0` | 1 | 2 | 1 | 2 | 20/12988 / [1, 2] |
| `e7b-104b0a123fffbe8723d57d8908e634b9df79485a` | 0 | 2 | 0 | 2 | 20/14669 / [4, 5] |
| `e7b-7fa14d19a2eeefded184fc347982019401a2855d` | 0 | 2 | 0 | 2 | 21/2720 / [1, 2] |
| `e7b-c9e5c8a205eb5ed27a5994a901494622471ec7a2` | 0 | 2 | 0 | 2 | 21/2720 / [2] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'rank_below_50': 8, 'complete_at20': 3, 'rank_21_to_50': 4}.

### A1: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [7, 3, 15, 0] (R2/Gruppen/R≥1/Tabellen), 11 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e8a-653cd27724be217a91392c2d3d1628b5e0ca15e5`, `e8a-6876ef294eed58288616795bf27b244e9f5d0863`, `e8a-6a1ed8552cb695e427664733979915110fb14914`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-a45bef502082922620f9c7bd530373bba0757b46`, `e8a-bb14ee87f1a132af719648384b5173fb35fcde34`, `e8a-c57612d05162e1f109409d479b3a7bafb46491da`, `e8a-d57c4451f6360d6601b0d8fab483ec372f9e8f61`, `e8a-e838f2514f7f45bb67f57d05394d385c846fe218`, `e8a-f4dcafac0fd85e117a9bf918efdcce8e3a997256`, `e8a-fadcdf500b697242010d8c8eb2c9cbb426de9e62`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 11 | 11 |
| Alle individuell erreichbaren relevanten Goldstellen | 11 | 11 |
| Alle Pflichtgruppen | 3 | 3 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-closed-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-payments-not-recorded, F-payments-scope-final-cases.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e8a-163ab68ecd09a7f434bc6ed506ed96af53ef63a5` | 2 | 3 | 1 | 3 | 21/915 / [6, 7] |
| `e8a-c748ffd34489706be2e8744037538959500d5f86` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e8a-f4dcafac0fd85e117a9bf918efdcce8e3a997256` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e8a-4cfdbdc4b80510eb379bc30d6e69e26293e4f6a0` | 1 | 2 | 1 | 2 | 21/915 / [6, 7] |
| `e8a-39d5d6fdc4906f62580d8395851e393acff5bc00` | 0 | 2 | 0 | 2 | 21/2720 / [1, 2] |

Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare (keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):

{'coarse_gate_no_complete_candidate': 4, 'complete_at20': 5, 'rank_below_50': 3, 'rank_21_to_50': 3}.

### Union: gemeinsame Ausgebbarkeit

Lexikographischer Zeuge @20: [7, 3, 15, 0] (R2/Gruppen/R≥1/Tabellen), 10 Passagen; alle vier Einzelmaxima gleichzeitig erreicht: True.

Ausgewählte Kandidaten-IDs: `e7b-aa4b98a0421aa1b555121c6f3e43e5c764ed66e0`, `e8a-1905c93b02e33130dd44990956d5de7591896085`, `e8a-1e0551934630f4eef203e9463c143c4e93d91919`, `e8a-43191fa7a9c9a39128a23b34cd6c746c31d1f3b0`, `e8a-819a5d67a679e9ebf2155510216ae96dd729be0b`, `e8a-9b0f38090a5fb3b231a15c4f1a4438948a805850`, `e8a-a45bef502082922620f9c7bd530373bba0757b46`, `e8a-d6ad796f5a915caa8335c3e20494f22682fe51ef`, `e8a-e838f2514f7f45bb67f57d05394d385c846fe218`, `e8a-f4dcafac0fd85e117a9bf918efdcce8e3a997256`.

IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten vollständigen Texte in candidates.jsonl.

| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |
|---|---:|---:|
| Alle individuell erreichbaren R≥1-Einheiten | 10 | 10 |
| Alle individuell erreichbaren relevanten Goldstellen | 10 | 10 |
| Alle Pflichtgruppen | 3 | 3 |
| Alle vollständigen Tabellen | 0 | 0 |

Überhaupt ohne vollständigen Kandidaten: keine relevante Goldstelle.

Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: keine.

Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.

Pflichtgruppen einzeln (unveränderte ODER-Alternativen):
- Gruppe 0: 1 Passage(n); Alternativen: F-cumex-closed-2023.
- Gruppe 1: 1 Passage(n); Alternativen: F-cumcum-closed-2024.
- Gruppe 2: 1 Passage(n); Alternativen: F-payments-not-recorded, F-payments-scope-final-cases.

Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.

Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):

| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |
|---|---:|---:|---:|---:|---|
| `e7b-548f8760da8443558b68deff0109a7b95abc9128` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e8a-163ab68ecd09a7f434bc6ed506ed96af53ef63a5` | 2 | 3 | 1 | 3 | 21/915 / [6, 7] |
| `e8a-c748ffd34489706be2e8744037538959500d5f86` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e8a-f4dcafac0fd85e117a9bf918efdcce8e3a997256` | 2 | 3 | 1 | 3 | 21/915 / [6] |
| `e7b-aa4b98a0421aa1b555121c6f3e43e5c764ed66e0` | 1 | 2 | 1 | 2 | 20/12988 / [1, 2] |

## Einordnung und nächste Untersuchung

Die Differenz zum Oracle zerlegt die Grenze der vorhandenen Kandidaten von der tatsächlich erreichten Rangfolge. Die Mindestbudgetprobleme trennen Trefferbudget und Deduplikationskonflikte. Die Union verändert die Kandidatenbildung nicht und ist ausschließlich eine diagnostische Obergrenze.

Summierte R2-Lücke @20 über beide Verfahren und die drei Fragen: 67 Einheiten (Summe der Einzelfrage-Vergleiche, keine Zahl unabhängiger Belege über Fragen hinweg).

**Empfehlung: als Nächstes Ranking untersuchen**, sofern die ausgewiesenen Oracle-Werte und gemeinsamen Zeugen die großen Rangfolgelücken bestätigen. Dabei Grobfilter und Deduplikation als eigene Verluststufen berücksichtigen. Die vollständigen Kandidaten liegen bereits vor; Anfragezerlegung ist erst dann begründet, wenn eine getrennte Analyse zeigt, dass einzelne Frageaspekte trotz geeigneter Kandidaten systematisch unterrepräsentiert bleiben. Belegaggregation ist für die gemeinsame Darstellung aller Tabellenzellen bzw. vieler Einzelstellen relevant, wenn die exakten Mindestbudgets das Produktbudget überschreiten. Passagebildung ist zuerst dort angezeigt, wo A0/A1 keine vollständigen Kandidaten besitzen oder der unveränderte Deduplikationsvertrag vollständige gemeinsame Belege ausschließt.

E9a bestimmt die Belegabdeckung für drei bekannte, goldnahe Fragen und acht Dokumente. Selbst ein nachweislich optimaler Oracle mit vollständigen Pflichtgruppen beweist keine zuverlässig generierte Antwort, keine semantische Stützung über die vorhandenen Goldbewertungen hinaus und keine unabhängige Bestätigung von Quellbehauptungen. Goldlabels wurden ausschließlich in dieser nachträglichen Diagnose verwendet.

## Reproduktion und Ergebnisdateien

- METHOD.md: vorab dokumentierte Methode und fest verankerte Eingaben.
- input-integrity.json und reproduction.json: Hashprüfungen und vollständige E8a-Reproduktion.
- oracle.json: getrennte Optimierungen, Bounds/Lücken, sämtliche Auswahlzeugen, Gruppenkosten und Dichtediagnose.
- models/: exportierte CP-SAT-Modelle; Solverparameter und Statistik je Lösung.
- candidates.jsonl: unveränderte vollständige Kandidaten einschließlich Herkunft und Quelllokatoren.
- deduplication-conflicts.json: gemeinsame Ausgabebeschränkungen.
- run-context.json: Commit, Actions-Lauf und vollständige Paketversionen.
- SHA256SUMS / RELEASE-SHA256SUMS: überprüfbare Ergebnis- und Releaseprüfsummen.

Dauerhaftes Release: https://github.com/many4one/open-intelligence/releases/tag/e9a-oracle-93bbd1c7743a-41517535088-1

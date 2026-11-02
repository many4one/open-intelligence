# E7b: Verlustdiagnose und ein kontrollierter Poppler-Vergleich

Separates Experiment auf main `7ae36fc`; Draft-PR #82. Keine Produktivintegration.
Die [registrierte Methode](METHOD.md) wurde in `9248cb2` vor jedem Goldlauf
committed. Phase A ist in `cc91f3c` dauerhaft gesichert: exakte E6/#73-Baseline,
96 Originalbelege, 91 vollständige Einzelchunkbelege, fünf Chunkgrenzensplits.

[Ergebnisbericht](results/RESULTS.md), [Verlustmatrix](results/loss-matrix.json),
[Phase-A-Gate](results/phase-a-gate.json), [Prüfsummen](results/SHA256SUMS).
Phase B wird ausschließlich mit READY-Gate und denselben acht verifizierten
E7a-Originalen durchgeführt; eine registrierte Repräsentation, identische Suche.

## Reproduktion ausschließlich mit GitHub Actions

`.github/workflows/e7b-phase-a.yml`: Workflow-Dispatch auf diesem Branch oder
PR-Label `run-e7b-phase-a`. Vollständige 201/4451-Baseline restaurieren, vorhandene
Release-/Corpus-/Scope-/Provenienzprüfungen, originalen #73-Importer und
E6-DSL aus ihren Commits lesen, 96/101-Verlustdiagnose dauerhaft committen.

`.github/workflows/e7b-phase-b.yml`: Workflow-Dispatch oder PR-Label
`run-e7b-phase-b`, erst nach committed Phase-A-READY-Gate. Exakte A-Reproduktion
und genau ein B-Import/Suchvergleich. 193 Originalbestände bytegleich; alle acht
alten Chunkbestände ersetzen; beide201 logischen Dokumente ohne Alt/Neu-Duplikate.
Vollständige neue Chunks/Exportabbildungen als digestgebundenes Prerelease,
kompakte Messungen/volle Ranglisten atomar im Branch. Nicht parallel Branch ändern.
Eine absichtliche Neuausführung ist ein neuer Messlauf, nicht zur Optimierung nutzen.

Feste Images, isoliertes internes Docker-Netz ohne Hostports, Server2GiB/2CPUs,
Heap512MiB; Client512MiB/2CPUs; keine Modelle oder externen KI-APIs. Keine Sandbox-
Downloads oder realen Datenverarbeitungstests. Die archivierten E7a-Poppler-
Exporte sind vollständige abgeleitete Referenzen der tatsächlich geprüften PDFs;
PDFs bleiben unverändert und werden erneut gehasht. Keine neue Extraktion nötig.

Offline-Tests mit künstlichen Strings:
`PYTHONPATH=src:experiments/opensearch/e7b python3 -m unittest discover -s experiments/opensearch/e7b -v`.

Vollständige Belegsätze, Einzelchunks, historische leniente Fragmentzählung und
Dokumentverfügbarkeit bleiben getrennt. R2/R≥1 zählen unverändert aggregierte
Gold-Einheiten (Tabellenzellen pro Tabelle eine Einheit). Drei bekannte
Entwicklungsfragen erlauben keine allgemeine Qualitäts- oder Produktionsaussage.

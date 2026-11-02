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
alten Chunkbestände ersetzen; beide 201 logischen Dokumente ohne Alt/Neu-Duplikate.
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

## Abgeschlossenes Ergebnis

[Vergleich](results/comparison.json): R2@20 für vollständige Belege de-1
4/26→7/26, de-3 1/12→2/12, de-4 3/7→2/7. Pflichtfakten de-4@20 3/3→2/3:
**registriertes Erfolgskriterium nicht erfüllt, keine Produktivänderung empfohlen**.
91→96 vollständige Einzelchunkbelege; fünf alte Grenzsplits behoben. Alle 243 neuen
Chunks mit echten Seiten/Exportspannen; insgesamt 4.451→4573 Chunks bei 201 Dokumenten.
Mehr Text-/Seitenqualität allein bedeutet keinen verlässlichen Suchgewinn.

[Release](https://github.com/many4one/open-intelligence/releases/tag/e7b-retrieval-provenance-41488226839)
mit vollständigen neuen Chunks/Exportabbildungen; [neue Goldmatrix](results/poppler-gold-matrix.json),
[alle Ranglisten](results/experiment.json), [Ressourcen](results/resources-b.json).
Keine allgemeine Qualitätsaussage aus den drei bekannten Entwicklungsfragen.

Technische Fortsetzung: Die Messung 41486774682 lieferte A/B-Ranglisten. Eine
zusätzliche vollständige Reihenfolgenprüfung stoppte vor Goldauswertung:
scoregleiche Treffer hinter Rang 50 permutieren, Top50/Scores/Metriken sind exakt.
[Diagnose](results/baseline-replay-inspection.json), einzig betroffener Goldrang:
G22/de-1 465→466. Gespeicherte producer-Dateien wurden unverändert wiederverwendet;
keine erneute Suche. `.github/workflows/e7b-finish.yml` reproduziert die Auswertung
mit hashidentisch rekonstruierten Eingaben aus dauerhaften Releases und den
committed Messdateien; Label `finish-e7b-evidence`. Die einmalige Artefaktinspektion
ist in Commit d304ded archiviert. Ihr temporärer Workflow ist anschließend entfernt.

Server-cgroup-Peak des B-Messlaufs fehlt wegen des frühen Auswertungsstopps;
Clientpeak und Prozess-/Heap-Snapshots sind gesichert. CPU-Zähler sind gerastert,
keine belastbare Geschwindigkeitsaussage aus einzelnen A→B-Latenzmessungen.

`python3 experiments/opensearch/e7b/verify_evidence.py` prüft offline ausschließlich
die gesicherten Hashes/Identitäten und Ergebnisstruktur, ohne Downloads, PDF- oder
Retrievalverarbeitung. [SHA256SUMS](SHA256SUMS) sichert Code, Workflows und Resultate;
[results/SHA256SUMS](results/SHA256SUMS) die kompakten Messergebnisse.

# E6 abgeschlossen

[Ergebnisbericht](results/RESULTS.md) und [Methodenregistrierung](METHOD.md).
C und D verfehlen das registrierte Erfolgskriterium. Kein Merge, keine
Produktivintegration; keine weiteren Experimente ausführen.

## Dauerhafte Belege

- `results/comparison.json`: unveränderte Auswertungsfunktionen, Zielmetriken,
  Dokumentabdeckung, Rang jeder relevanten Goldstelle, Erfolgskriterium.
- `results/rankings.json`: alle 50 ausgegebenen Passagen, vollständige
  lexikalische Diagnostikranglisten, Dokumentranglisten und lokale D-Ranglisten.
- `results/e6-opensearch.json`, `e6-sqlite.json`: rohe Suchbelege,
  Import-/Identitätsnachweise, unveränderte Querytexte, Scores und DSL.
- `results/effective-config.json`: effektive Mapping-/Analyzer-/Default-Settings,
  Analyzerproben und sämtliche Requests einschließlich lokaler D-Filter.
- `results/structure.json`: bestehende Metadaten, Herkunft, Original-SHA-256,
  Textlängen und Texthashes aller Chunks; keine erneute Extraktion.
- `results/resource-summary.json`: gemessene Ressourcen und Grenzen;
  Rohzähler und vollständige Node/JVM-Snapshots in den Erzeugerdateien.
- `results/D-local-gold-diagnostics.json`: Dokumentauswahl, lokale Goldränge
  und tatsächlich ausgegebene Passagen getrennt, ohne neue Suche.
- `results/technical-history.json`: Registrierung, Fehlerbehebung und Runs.
- `results/SHA256SUMS`: SHA-256 aller dauerhaft gesicherten Ergebnisdateien.

`producer-SHA256SUMS` und `search-producer-SHA256SUMS` erhalten die originalen
Actions-Prüfsummen. Die ursprüngliche kurze `RESULTS.md` ist bytegleich als
`producer-RESULTS.md` erhalten; `RESULTS.md` ist der erweiterte Abschlussbericht.
Logs aus den Producer-Manifests wurden nicht übertragen. Die entscheidenden
Ergebnisdateien hängen nicht vom Ablauf der Actions-Artefakte ab.

Die Qualitätsauswertung ist ohne OpenSearch, Modelle, neue Release-Downloads
oder Extraktion anhand der eingecheckten Ranglisten nachvollziehbar:

```sh
(cd experiments/opensearch/e6/results && sha256sum -c SHA256SUMS)
PYTHONPATH=src python3 -m unittest discover -s experiments/opensearch/e6 -v
python3 experiments/opensearch/e6/verify_evidence.py
```

Für `sha256sum -c SHA256SUMS` zuerst in `experiments/opensearch/e6/results/`
wechseln. `verify_evidence.py` erledigt die Prüfung unabhängig vom Arbeitsordner.
Es verifiziert zusätzlich die Producer-Identität, jede vorhandene gespeicherte
Datei und die Identität der endgültigen Gold-Dateien. Es führt keine Suche aus.

Ein später ausdrücklich beauftragtes Replay kann die erzeugten Ranglisten
in ein Scratch-Verzeichnis kopieren und `report.py --gold eval/gold/v1
--results SCRATCH` aufrufen (PYTHONPATH=src bzw. vorhandene Projektinstallation).
`report.py` verwendet nur die gespeicherten #73-Zuordnungen und dieselben
Gold-Metrikfunktionen. Es lädt keine Dokumente und extrahiert nichts.

Der verbleibende Actions-Workflow `e6-fulltext.yml` dokumentiert den kompletten
festgelegten Lauf. Er startet nicht bei Ergebnis-Commits. Die temporären
Report-/Transferworkflows wurden nach Abschluss entfernt.

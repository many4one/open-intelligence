# E4: ausgeführt, Qualitätsentscheidung NO-GO

Der einzige reguläre vollständige Lauf ist abgeschlossen:
[Actions 41339730707](https://github.com/many4one/open-intelligence/actions/runs/41339730707),
Codecommit `46489f0b4b8a79bfaabcd962b5ed4c8022897a6d`. Keine technische
Wiederholung, weitere Variante oder Parameteroptimierung nach Goldsichtung.

Bei de-3 bleiben Relevanz-2-Recall@20 bei 0/12 und Pflichtfakten@20 bei 1/5.
Die Primärmetriken von de-1/de-4 bleiben gleich; de-1 verliert zusätzlich eine
Relevanz-1-Fundstelle. Damit verfehlt das registrierte Verfahren seine
Erfolgskriterien. Die Empfehlung gilt für dieses Verfahren und diese drei Fragen.

Der [Ergebnisbericht](results/RESULTS.md) enthält Qualität, Rangdiagnose und
Ressourcenvergleich. [results/](results/) sichert vollständige Metriken, alle
Dokument- und Passagenränge samt Scores, finale Top-20 und Lesebudgets dauerhaft.

## Registrierung und nachträgliche Eingabefreigabe

`parameters.json` und `METHOD.md` bleiben bytegleich zu Methodencommit
`2f64f06c48d475f8c563a9d10d116d359f316742`. Ihr damaliger Eingabeblocker ist
historischer Kontext. [RESTORE_AUTHORIZATION.md](RESTORE_AUTHORIZATION.md),
separater Commit `085b20159b04115411cc0b8ba6dfabdba5dfe4af`, dokumentiert die
spätere ausdrückliche Freigabe: Nur GitHub Actions durfte genau den vorhandenen
Release-Index herunterladen. Release-Asset, unabhängiger Git-Anker, Datei-SHA-256,
Public Scope, Profil und vollständige Vektorabdeckung wurden erfolgreich geprüft.
Die temporäre SQLite-Datei wurde im Runner gelöscht. Codex hat den Index nicht
heruntergeladen.

`preflight-result.json` bleibt als früherer lokaler BLOCKED-Nachweis erhalten.
Der vor E4 bestandene Preflight steht in `results/preflight.json`; sein Zähler
0 bezieht sich auf den Zeitpunkt vor Retrieval und Evaluation.
`results/status.json` hält das Endergebnis mit einem vollständigen Lauf fest.
Fehlende Eingaben ergeben weiterhin BLOCKED, abweichende Eingaben FAIL.

## Technische Prüfung

Neun Standardbibliotheks-Tests bestanden lokal und in Actions. Sie prüfen die
Eingabegrenzen, alle 50 Dokumentkandidaten ohne Cutoff, feste Scores, weitere
Passagen innerhalb ausgewählter Dokumente, Tie-Breaks, bestehende
Evaluatorfunktionen und das registrierte Go-Kriterium. Retrieval und
Goldauswertung laufen getrennt; der Rankinghash blieb vor/nach Gold identisch.
Die unveränderte Auswertung reproduziert sämtliche gespeicherten Baseline-Metriken.

```sh
python3 -m unittest discover -s experiments/e4 -p 'test_*.py' -v
python3 experiments/e4/preflight.py --index /existing/path/qwen-index.sqlite3 --report work/e4-preflight.json
```

Der Workflow sperrt einen weiteren regulären Lauf, sobald
`results/comparison.json` im Branch vorhanden ist. Budget 1/1 verbraucht.
Keine Downloads von Modellen, Paketen oder weiteren Quelldokumenten, keine
Embeddingberechnung, Container oder externen KI-Aufrufe. Produktivsuche, Gold,
Korpus und eingefrorene Query-Vektoren bleiben unverändert. PR #74 bleibt
Draft und ungemergt, gestapelt auf PR #73.

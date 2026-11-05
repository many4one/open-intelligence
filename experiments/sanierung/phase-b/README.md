# Phase B – Versionen

| Version | Stand | Status |
| --- | --- | --- |
| [v1](METHOD.md) (`METHOD.md`, `prompts/`, `inputs/`, `SHA256SUMS`) | registriert 2.11.2026 | **nie ausgeführt; ersetzt durch v1.1 vor dem ersten Modellaufruf.** Dateien bytegleich erhalten |
| [v1.1](v1.1/METHOD.md) (`v1.1/`) | registriert 5.11.2026 | gültig; Gründe der Änderungen in v1.1, Abschnitt 2 |

Der Workflow `.github/workflows/research-phase-b.yml` prüft `v1.1/SHA256SUMS` vor jedem Lauf.

Ausführungsweg (5.11.2026): Der Workflow führt nur noch den kostenfreien Trockenlauf aus. Bezahlte
Anfragen startet ausschliesslich der Owner mit [`v1.1/owner-run/owner_run.sh`](v1.1/owner-run/README.md).
Die Methode v1.1 selbst ist dadurch nicht geändert.

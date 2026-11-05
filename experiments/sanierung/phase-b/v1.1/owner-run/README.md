# Bezahlte Phase-B-Anfragen: nur durch den Owner

Methode v1.1 (Eingaben, Prompts, Bedingungen, Modell, Parameter, Preise, Budget, Bewertung)
bleibt unverändert. Geändert ist nur der **Ausführungsweg**: Abschnitt 7 und 8 der Methode
(Start per PR-Label in Actions) gelten nicht mehr; bezahlte Anfragen startet ausschliesslich
`owner_run.sh` auf deinem Rechner. Der Workflow hat keinen bezahlten Job mehr.

## Warum nicht in GitHub

- Das Repository ist privat und gehört einem persönlichen Konto. *Required reviewers* für
  Environments gibt es in privaten Repositories nur mit GitHub Enterprise, also auf diesem Konto
  nicht ([GitHub Docs](https://docs.github.com/actions/deployment/targeting-different-environments/using-environments-for-deployment)).
- Selbst damit wäre es keine Sperre gegen einen Agenten, der mit deinem Token arbeitet: Er ist
  für GitHub `many4one`, kann Labels setzen, Workflows auslösen und auf jeden Branch Code pushen.
- Workflows auf Branches desselben Repositories (`push`, `pull_request`) bekommen alle
  Repository-Secrets; GitHub hält sie nur von Forks und Dependabot zurück. Ein gepushter Workflow
  kann ein Secret also benutzen oder ausgeben. Keine Workflow-Bedingung schützt ein
  Repository-Secret vor jemandem, der pushen darf.

Deshalb gilt: **Der Phase-B-Schlüssel existiert nur ausserhalb von GitHub**, bei dir.

## Einmalige Vorbereitung (nur du)

1. **OpenAI:** ein eigenes Projekt `open-intelligence-phase-b` anlegen. Unter *Limits* ein
   Ausgabenlimit von 10 USD mit *Enforce a hard limit* setzen und eine Warnung bei 5 USD. Prüfe in
   der Oberfläche, dass das Limit Anfragen ablehnt (Fehler 429 `project_spend_limit_exceeded`) und
   nicht nur benachrichtigt; laut aktueller Dokumentation ist das so, es gab aber Berichte über
   reine Benachrichtigungen, und die Durchsetzung kann leicht verzögert sein
   ([Spend limits](https://developers.openai.com/api/docs/guides/spend-limits),
   [Forum](https://community.openai.com/t/hard-spend-limits-rolling-out-to-all-api-platform-accounts/1387914)).
   Wenn möglich die Modelle des Projekts auf `gpt-5.1` beschränken. Einen API-Schlüssel nur für
   dieses Projekt erzeugen und im Passwortmanager ablegen: nicht in GitHub, nicht in einer Datei
   im Repository, nicht im Chat mit einem Agenten.
2. **GitHub:** Das Repository-Secret `OI_MODEL_API_KEY` ist für jeden Code auf jedem Branch
   erreichbar (genutzt von `report-api-check.yml`, `docker-live.yml` und dem kostenfreien
   Endpunkttest des Trockenlaufs). Solange es einen Schlüssel mit Guthaben enthält, kann ein Agent
   mit deinem Token darüber Kosten erzeugen, ausserhalb des Phase-B-Ledgers. Empfehlung: löschen
   oder durch einen Schlüssel aus einem Projekt mit hartem Limit nahe 0 ersetzen. Ich habe es
   nicht geändert.
3. **Rechner:** `git`, `gh` (angemeldet mit `gh auth login`), `python3`, Docker Desktop. Ohne
   Docker geht `--engine host`, aber nur, wenn dein `pdftotext` exakt die Referenztexte liefert
   (Poppler 24.02); sonst bricht das Skript vor jeder Anfrage ab. Ist Docker Hub gedrosselt,
   kann `OI_PHASE_B_BASE=public.ecr.aws/ubuntu/ubuntu:24.04` dasselbe Basisabbild aus einem
   Spiegel holen. Der Docker-Weg ist in der Analyse-Sitzung nicht getestet (deren Proxy sperrt
   die Registry-Hosts); getestet ist `--engine host`. Falls der Docker-Bau bei dir scheitert,
   bricht das Skript vor jeder Anfrage ab, und der Seitentext-Abgleich schützt auch den Host-Weg.

## Probe (eine Anfrage, Worst Case 0,002 USD)

```bash
git fetch origin claude/optimistic-albattani-7g1x5b-phase-b
```

```bash
git checkout <SHA aus dem PR, den du geprüft hast>
```

```bash
bash experiments/sanierung/phase-b/v1.1/owner-run/owner_run.sh probe <dieselbe SHA>
```

Das Skript prüft alles, macht einen kostenfreien Trockenlauf und zeigt Limit, bisherige Ausgaben
und den Worst Case. Dann tippst du `PROBE <erste 12 Zeichen der SHA>` und gibst den Schlüssel ein
(verdeckt). Ergebnis: Prerelease `phase-b-probe-<zeit>-<sha>` mit `probe.json`, Ledger und
Antwort. **Bestanden**, wenn die Ausgabe `probe ok True` enthält und das gemeldete Modell
`gpt-5.1` oder `gpt-5.1-JJJJ-MM-TT` ist; zusätzlich in `probe.json` prüfen: `reasoning_tokens`
0 oder nicht gemeldet, `finish_reason` stop.

## Hauptlauf (getrennt, erst nach bestandener Probe)

```bash
bash experiments/sanierung/phase-b/v1.1/owner-run/owner_run.sh run <SHA> <Tag der Probe>
```

Er läuft nur, wenn die Probe dieses Tags bestanden hat, für genau diese SHA lief und ihr Ledger
geschlossen ist. Du tippst `RUN <12 Zeichen>` und gibst den Schlüssel erneut ein; er wird nicht
gespeichert. Dauer etwa 30–90 Minuten. Ergebnis: Prerelease `phase-b-run-<zeit>-<sha>`.

## Was das Skript erzwingt

| Schritt | Prüfung | bei Fehler |
| --- | --- | --- |
| 1 | HEAD ist exakt die geprüfte SHA, keine geänderten Dateien; ausgeführt wird der Export dieses Commits (`git archive`) | Abbruch |
| 2 | `v1.1/SHA256SUMS` und `owner-run/SHA256SUMS` | Abbruch |
| 3 | Release-Archive gegen feste SHA-256; Seitentexte gegen `page-text-sha256.json` | Abbruch, nichts gesendet |
| 4 | keine Sperre `phase-b-lock`; alle früheren Ledger geschlossen oder in `ledger-adjustments.json` beglichen; 10-USD-Limit übertragen | Abbruch |
| 5 | nur `run`: Probe bestanden, gleiche SHA, Ledger geschlossen | Abbruch |
| 6 | kostenfreier Trockenlauf in derselben Umgebung, Bestätigungssatz, dann erst die Schlüsseleingabe | Abbruch ohne Schlüssel |
| 7 | Sperre und Platzhalter-Ledger als Release **vor** der ersten Anfrage; danach Ergebnisse, geschlossenes Ledger, Prüfsummen; Suche nach dem Schlüssel in allen Ergebnissen | bei Fund nur das Ledger veröffentlichen, Abbruch |

Im Runner selbst: Worst-Case-Reservierung vor jeder Anfrage, jede Anfrage genau einmal (kein
Retry nach Netzwerkfehler, 429 oder 5xx), Server-Fehler zum Worst Case gebucht, Stopp vor der
Anfrage, die das Limit überschreiten könnte, Modellname exakt oder datierter Snapshot.

## Nach einem Abbruch

- Steht `phase-b-lock` noch: zuerst das Ledger des Laufs ansehen, dann die Sperre löschen
  (`gh release delete phase-b-lock --cleanup-tag`).
- Ist das Ledger des Laufs nicht geschlossen (Platzhalter oder `status: open`): den Betrag aus
  der OpenAI-Nutzungsübersicht des Projekts in `v1.1/ledger-adjustments.json` eintragen
  (`ledger_id` = Release-Tag). Das offene Ledger enthält seine Reservierungen als Obergrenze; vorher
  startet kein bezahlter Lauf. Die Änderung ist ein neuer Commit, also eine neue Prüfung.

## Grenzen

- Die Übertragung früherer Ausgaben liest Releases. Wer Releases schreiben kann (auch ein Agent),
  könnte ein Ledger verfälschen und so ein zu kleines Vorab-Ausgaben-Total vortäuschen. Die harte
  Grenze dagegen ist das Projektlimit bei OpenAI.
- Wer den Schlüssel hat, kann ihn auch ohne dieses Skript benutzen; das Skript schützt nur den
  geplanten Weg. Deshalb gehört der Schlüssel nur dir.
- Lies den Diff der SHA, die du startest. Ein späterer Commit könnte das Skript ändern; das
  Skript führt nur die SHA aus, die du angibst.

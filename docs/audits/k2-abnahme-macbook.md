# K2: verbindliche Abnahme auf dem MacBook

| | |
|---|---|
| Auftrag | #192 (K2, Löschung und Wiederanlauf, ADR-080), PR #195 (Entwurf) |
| Geprüfter Produktivcode | Commit `d56b91ef35dc048f90dffdca4667f0bb4f7a9483`, Baum `1887df3e94c45bcad22caa6ab2ac9539aed39451` |
| Codefreigabe | abschließende unabhängige Codeprüfung von `d56b91e` am 2.12.2026 bestanden; D1 und D3 angenommen; alle Restauflagen geschlossen |
| Abhängigkeiten | `uv.lock` mit SHA-256 `0b7c31aa22dbf7e247f4d7ef1a35a26326742f6a2c1c27a9c15839598792af64`, Python 3.12.14 aus `uv` |
| Nach der Abnahme | Merge von PR #195 erst nach erfolgreicher Abnahme **und** ausdrücklicher Freigabe des Eigentümers |
| Abnahme | **bestanden am 5.12.2026**, alle Kriterien A1 bis A10 erfüllt ([Protokoll](#8-abnahmeprotokoll-vom-5122026)) |

Die Abnahme läuft in einem eigenen, sauberen Checkout **genau dieses Commits**. Commits nach `d56b91e` auf dem
PR-Branch ändern nur Dokumentation; Schritt 1.3 prüft das. Der echte Speicher wird nicht verändert: Teil C arbeitet
an einer Kopie.

Alle Befehle sind für das Terminal (zsh) auf dem MacBook. Jeder Block lässt sich einzeln kopieren. Die Variablen
aus Schritt 1.1 gelten nur in diesem Terminalfenster; bei einem neuen Fenster Schritt 1.1 wiederholen und mit
`cd "$ABNAHME/code"` in den Checkout wechseln.

## 1. Vorbereitung und Bindung an den geprüften Code

### 1.1 Variablen

`ECHT` ist der Ordner des echten Speichers (der Ordner, in dem `workspaces/` liegt). Den Pfad bitte anpassen.

```bash
export K2_COMMIT=d56b91ef35dc048f90dffdca4667f0bb4f7a9483
export K2_TREE=1887df3e94c45bcad22caa6ab2ac9539aed39451
export REPO="$HOME/Code/open-intelligence"
export ABNAHME="$HOME/k2-abnahme"
export ECHT="/Pfad/zum/echten/Speicher"
export OI_ACTOR="jutta"
```

### 1.2 Checkout genau dieses Commits

```bash
git -C "$REPO" fetch origin k2/loeschung-und-wiederanlauf
```

```bash
mkdir -p "$ABNAHME" && git -C "$REPO" worktree add --detach "$ABNAHME/code" "$K2_COMMIT"
```

```bash
cd "$ABNAHME/code"
```

### 1.3 Bindung prüfen

```bash
test "$(git rev-parse HEAD)" = "$K2_COMMIT" && test "$(git rev-parse 'HEAD^{tree}')" = "$K2_TREE" && test -z "$(git status --porcelain)" && echo "BINDUNG OK"
```

Erwartet: `BINDUNG OK`.

```bash
git diff --stat "$K2_COMMIT" origin/k2/loeschung-und-wiederanlauf -- src tests pyproject.toml uv.lock .github scripts
```

Erwartet: **keine Ausgabe** (der Branch hat seit `d56b91e` keinen Code geändert).

```bash
shasum -a 256 uv.lock
```

Erwartet: `0b7c31aa22dbf7e247f4d7ef1a35a26326742f6a2c1c27a9c15839598792af64  uv.lock`.

### 1.4 Umgebung

```bash
uv sync --frozen
```

```bash
uv run python -V
```

Erwartet: `Python 3.12.14`.

## 2. Teil A: Testsuite auf dem MacBook

Ohne root, ohne Netz-Abhängigkeit (Netz- und Modellaufrufe sind in der Suite ersetzt). Dauer etwa 8 bis 10 Minuten.

```bash
uv run pytest -q -p no:cacheprovider 2>&1 | tail -3
```

Erwartet (Stand der Codeprüfung, auf diesem MacBook gemessen): `2878 passed, 72 skipped`. Die 72 übersprungenen:
44 `test_output_writer` (brauchen ein zweites Dateisystem), 15 Docling (nicht installiert), 13 Streamlit
(eingefrorener Gold-Review).

```bash
uv run pytest -q -p no:cacheprovider tests/test_k2_*.py 2>&1 | tail -1
```

Erwartet: `361 passed`.

## 3. Teil B: Löschung von Anfang bis Ende an einem neuen Prüfspeicher

Ein eigener, leerer Speicher unter `$ABNAHME/pruef`. Er enthält nur eine selbst erzeugte Testdatei.

```bash
export OI_STORE="$ABNAHME/pruef"
```

```bash
printf 'Stellungnahme zur Abnahme.\nDer Verband fordert einen Kostendeckel von zwoelf Promille fuer alle Anbieter.\nEnde.\n' > "$ABNAHME/quelle.txt"
```

**B1. Arbeitsbereich, Löschkennung, Import**

```bash
uv run open-intelligence workspace create abnahme --protection standard --actor "$OI_ACTOR"
```

Erwartet: `Created private workspace abnahme (id …)`.

```bash
uv run open-intelligence originals import "$ABNAHME/quelle.txt" --workspace abnahme --public-url https://www.bundestag.de/abnahme-k2 --title "Abnahme K2" --actor "$OI_ACTOR"
```

Erwartet: `STORED in workspace abnahme (…): quelle.txt`, darunter
`id <ID>  112 bytes  sha256 4fc7e11d071e399926b0c994fa170ca9a49904b718f5e296ba4840e60dba8c96`. Die zwölfstellige
`<ID>` im nächsten Befehl einsetzen:

```bash
export ID=<ID>
```

```bash
uv run open-intelligence originals verify --repair --workspace abnahme --actor "$OI_ACTOR"
```

Erwartet: `A new deletion identifier is written; …`, `OK    <ID>  sha256 4fc7e11d…`,
`Verified 1 retrieval(s): 1 ok, 0 failed`.

**B2. Aussage mit wörtlichem Beleg**

```bash
uv run open-intelligence knowledge claim add --workspace abnahme --text "Der Verband fordert einen Kostendeckel." --kind quellenaussage --rendering sinngemaess --actor "$OI_ACTOR"
```

Erwartet: `Aussage 1 angelegt (Belegstand 1, noch ohne Beleg)`.

```bash
uv run open-intelligence knowledge evidence add 1 --workspace abnahme --sha256 4fc7e11d --quote "Der Verband fordert einen Kostendeckel von zwoelf Promille fuer alle Anbieter" --actor "$OI_ACTOR"
```

Erwartet: `Beleg 1: Zitat verifiziert (…); Belegstand jetzt 2`.

```bash
grep -rla "zwoelf Promille" "$OI_STORE" | sed "s#$OI_STORE/##"
```

Erwartet: drei Dateien, `…/wissen.sqlite3`, `…/objects/4f/c7/4fc7e11d…` und `…/wissen/texte/4fc7e11d….txt`.

**B3. Löschung**

```bash
uv run open-intelligence originals delete "$ID" --workspace abnahme --confirm --actor "$OI_ACTOR"; echo "Exit $?"
```

Erwartet: `Deleted retrieval <ID>; stored bytes removed …`, die Zeile `workspace abnahme (…): removed … knowledge 1
text version(s)/history reference(s) …`, die Hinweise `Kept:` und `Not reached:`, und `Exit 0`.

```bash
grep -rla "zwoelf Promille" "$OI_STORE"; echo "Treffer-Ende"
```

Erwartet: nur `Treffer-Ende`. Keine Datei des Speichers enthält den gelöschten Wortlaut mehr.

```bash
uv run open-intelligence knowledge show 1 --workspace abnahme --actor "$OI_ACTOR"
```

Erwartet: `Aussage 1 (person): [gesperrt]`, `quellenaussage → hypothese; Zitat kein Beleg; …`,
`Beleg 1 (supports, text version deleted): [gesperrt] …`.

```bash
uv run open-intelligence knowledge verify --workspace abnahme --actor "$OI_ACTOR"; echo "Exit $?"
```

Erwartet: `workspace abnahme (…): 0 Bereinigungsvermerke, keine Probleme`, `Exit 0`.

```bash
uv run open-intelligence originals purge-derived --confirm --workspace abnahme --actor "$OI_ACTOR"; echo "Exit $?"
```

Erwartet: `No pending deletions: every deleted original's derived data is cleaned.` und `Exit 1`. Exit 1 heißt hier
„nichts zu tun“; es ist kein Fehler.

**B4. Dieselbe Datei erneut importieren**

```bash
uv run open-intelligence originals import "$ABNAHME/quelle.txt" --workspace abnahme --public-url https://www.bundestag.de/abnahme-k2 --title "Abnahme K2" --actor "$OI_ACTOR"
```

Erwartet: `STORED …` mit **neuer** ID und derselben SHA-256 `4fc7e11d…`.

```bash
uv run open-intelligence knowledge show 1 --workspace abnahme --actor "$OI_ACTOR"
```

Erwartet: unverändert wie in B3 (`[gesperrt]`, `Zitat kein Beleg`, `text version deleted`). Der Neuimport bringt den
alten Beleg nicht zurück.

```bash
grep -rla "zwoelf Promille" "$OI_STORE" | sed "s#$OI_STORE/##"
```

Erwartet: genau eine Datei, `…/objects/4f/c7/4fc7e11d…` (das neu importierte Original selbst).

```bash
uv run open-intelligence knowledge verify --workspace abnahme --actor "$OI_ACTOR"
```

```bash
uv run open-intelligence knowledge verify --actor "$OI_ACTOR"
```

Erwartet: `workspace abnahme (…): 0 Bereinigungsvermerke, keine Probleme` und
`public: 0 Bereinigungsvermerke, keine Probleme`.

## 4. Teil C: Kopie des echten Speichers auf K2 bringen

Der echte Speicher bleibt unberührt. Er wird erst nach dem Merge umgestellt (README, „After updating to K2, once“).

**C1. Vollständige Kopie.** Vorher jeden Schreiber beenden: Redaktion, laufende Befehle, Aufträge
(`docs/deployment.md`, „Consistent full backup“).

```bash
test -d "$ECHT/workspaces" && echo "SPEICHER GEFUNDEN"
```

Erwartet: `SPEICHER GEFUNDEN`.

```bash
touch "$ABNAHME/zeitmarke" && rsync -a "$ECHT/" "$ABNAHME/kopie/"
```

```bash
export OI_STORE="$ABNAHME/kopie"
```

```bash
for f in "$OI_STORE"/wissen.sqlite3 "$OI_STORE"/workspaces/*/wissen.sqlite3; do [ -f "$f" ] && echo "$(sqlite3 "$f" 'PRAGMA user_version')  $f"; done
```

Erwartet: jede vorhandene Wissensdatenbank mit Version `13` (Stand von `main`). Zeigt eine schon `14`, das bitte in
der Meldung (Abschnitt 6) angeben; C2 meldet für sie dann `14 → 14`.

```bash
export BEREICHE="$(uv run -q open-intelligence workspace list --json --actor "$OI_ACTOR" | python3 -c 'import json,sys; print(" ".join(w["label"] for w in json.load(sys.stdin)["workspaces"]))')"; echo "$BEREICHE"
```

Erwartet: die Namen der Arbeitsbereiche, durch Leerzeichen getrennt.

**C2. Schema 13 → 14** (vor jedem anderen Befehl, denn jeder andere Zugriff stellt die Datenbank stillschweigend
um und `migrate` zeigt dann nur noch `14 → 14`).

```bash
uv run open-intelligence knowledge migrate --actor "$OI_ACTOR"; for ws in ${=BEREICHE}; do uv run open-intelligence knowledge migrate --workspace "$ws" --actor "$OI_ACTOR"; done
```

Erwartet je Bereich: `Schema 13 → 14, <n> Zeilen, nichts verloren, jede Zeile mit Kennung`, oder
`keine Wissensdatenbank, nichts zu tun`. Keine Zeile mit `problems`, `missing` oder `changed`.

**C3. Löschkennung und Originale**

```bash
uv run open-intelligence originals verify --repair --actor "$OI_ACTOR"; echo "Exit $?"
```

Erwartet: `A new deletion identifier is written; …` und `Verified <n> retrieval(s): <n> ok, 0 failed`, `Exit 0`.
Hat der öffentliche Bereich keine Originale (keine Datei `$OI_STORE/index.sqlite3`), lautet die Meldung
`Store: missing_store: no store at this location` mit `Exit 2`; die Löschkennung ist trotzdem geschrieben.

```bash
for ws in ${=BEREICHE}; do uv run open-intelligence originals verify --workspace "$ws" --actor "$OI_ACTOR"; done
```

Erwartet je Arbeitsbereich: `Verified <n> retrieval(s): <n> ok, 0 failed` (ein Arbeitsbereich ohne Originale:
`missing_store`).

```bash
test -s "$OI_STORE/deletion_identifier/kennung" && echo "LOESCHKENNUNG VORHANDEN"
```

Erwartet: `LOESCHKENNUNG VORHANDEN`.

**C4. Offene Löschungen und Bereinigungsvermerke**

```bash
uv run open-intelligence originals purge-derived --confirm --actor "$OI_ACTOR"; echo "Exit $?"
```

Erwartet: `No pending deletions: …` mit `Exit 1`. Waren in der Kopie Löschungen offen, schließt dieser Lauf sie ab
und meldet sie (`Exit 0`); dann den Befehl wiederholen, bis `No pending deletions` kommt.

```bash
uv run open-intelligence knowledge verify --actor "$OI_ACTOR"; for ws in ${=BEREICHE}; do uv run open-intelligence knowledge verify --workspace "$ws" --actor "$OI_ACTOR"; done
```

Erwartet je Bereich: `<n> Bereinigungsvermerke, keine Probleme`. Ein Nachweis eines Modelllaufs über ein früher
gelöschtes Original (vor K2) erscheint hier als `not marked as no proof yet`; dann einmal
`originals purge-derived --confirm` (C4, erster Befehl) und `knowledge verify` wiederholen.

**C5. Die Kopie lässt sich wie gewohnt lesen** (Stichprobe):

```bash
for ws in ${=BEREICHE}; do uv run open-intelligence originals list --workspace "$ws" --actor "$OI_ACTOR" | head -3; done
```

```bash
uv run open-intelligence redaktion --help >/dev/null && echo "REDAKTION STARTBAR"
```

Optional: die Redaktion auf der Kopie starten (`uv run open-intelligence redaktion --actor "$OI_ACTOR"`, Adresse
aus der Ausgabe im Browser öffnen) und zwei, drei bekannte Aussagen und Artikel ansehen.

**C6. Der echte Speicher ist unberührt**

```bash
find "$ECHT" -type f -newer "$ABNAHME/zeitmarke" | head; echo "Ende der Liste"
```

Erwartet: nur `Ende der Liste`. Seit der Kopie hat sich keine Datei des echten Speichers geändert.

```bash
for f in "$ECHT"/wissen.sqlite3 "$ECHT"/workspaces/*/wissen.sqlite3; do [ -f "$f" ] && echo "$(sqlite3 "$f" 'PRAGMA user_version')  $f"; done
```

Erwartet: dieselben Versionen wie in C1.

## 5. Abnahmekriterien

Die Abnahme ist bestanden, wenn **jedes** Kriterium erfüllt ist. Ein einziges nicht erfülltes Kriterium heißt:
nicht bestanden; das Ergebnis wird mit der Ausgabe gemeldet, nichts wird gemergt.

| Nr. | Kriterium | Schritt |
|---|---|---|
| A1 | Checkout ist genau `d56b91ef35dc…`, Baum `1887df3e…`, ohne lokale Änderung; der Branch hat seit `d56b91e` keinen Code geändert; `uv.lock` hat die genannte Prüfsumme | 1.3 |
| A2 | Python 3.12.14 | 1.4 |
| A3 | Volle Suite: 0 failed, 0 errors, zusammen 2950 Tests (erwartet 2878 passed, 72 skipped); K2-Tests 361 passed | 2 |
| A4 | Nach der Löschung enthält keine Datei des Prüfspeichers den gelöschten Wortlaut; `knowledge verify` ohne Probleme; nichts offen | 3, B3 |
| A5 | Der Neuimport derselben Datei bringt weder den Beleg noch den Wortlaut außerhalb des neuen Originals zurück | 3, B4 |
| A6 | Jede Wissensdatenbank der Kopie geht von 13 auf 14, „nichts verloren“, keine Probleme | 4, C2 |
| A7 | Löschkennung geschrieben; jede Originalprüfung `0 failed` | 4, C3 |
| A8 | Keine offene Löschung; `knowledge verify` in jedem Bereich „keine Probleme“ | 4, C4 |
| A9 | Die Kopie ist lesbar (Liste der Originale; optional Redaktion) | 4, C5 |
| A10 | Der echte Speicher ist unverändert (keine Datei seit der Kopie geändert, Versionen wie in C1) | 4, C6 |

## 6. Ergebnis melden

Bitte in einem Kommentar an PR #195 festhalten:

- Datum, Gerät (Modell, macOS-Version: `sw_vers -productVersion`), Commit aus 1.3;
- die Ausgabe von `tail -3` aus Teil A;
- je Kriterium A1 bis A10: erfüllt oder nicht, bei „nicht“ mit der Ausgabe;
- die Zahl der Arbeitsbereiche und Zeilen aus C2 (keine Inhalte, keine Namen von Quellen).

## 7. Aufräumen (erst nach der Meldung)

```bash
cd "$HOME" && git -C "$REPO" worktree remove --force "$ABNAHME/code"
```

```bash
rm -rf "$ABNAHME"
```

Die Kopie unter `$ABNAHME/kopie` enthält echte Inhalte; sie wird mit dem zweiten Befehl gelöscht. Sie ist nicht in
Time Machine aufzunehmen.

## 8. Abnahmeprotokoll vom 5.12.2026

**Ergebnis: bestanden.** Alle zehn Kriterien A1 bis A10 sind erfüllt. Die Abnahme wurde am 5.12.2026 vollständig
nach dieser Anleitung durchgeführt, begleitet von ChatGPT, und für A6 um einen Migrationsnachweis ergänzt (8.4).
Die ursprünglichen Anforderungen wurden dabei nicht verringert.

### 8.1 Bindung an den geprüften Code

| | |
|---|---|
| Commit | `d56b91ef35dc048f90dffdca4667f0bb4f7a9483` |
| Baum | `1887df3e94c45bcad22caa6ab2ac9539aed39451` |
| SHA-256 `uv.lock` | `0b7c31aa22dbf7e247f4d7ef1a35a26326742f6a2c1c27a9c15839598792af64` |
| Checkout | eigener, sauberer Checkout im Zustand „detached HEAD“ |
| Codevergleich | keine Änderung an Produktivcode, Tests, Abhängigkeiten, Workflows oder Skripten zwischen `d56b91e` und dem Dokumentationscommit `1f5a3ad` |

### 8.2 Umgebung und Tests

| | |
|---|---|
| Gerät | MacBook Pro, Apple Silicon |
| System | macOS 27.2.1 |
| Python | 3.12.14 (aus `uv`), Abhängigkeiten mit `uv sync --frozen` |
| Volle Suite | `2878 passed, 72 skipped, 1 warning in 471.59s (0:07:51)`, also alle 2950 erwarteten Tests, kein Fehler |
| K2-Tests (`tests/test_k2_*.py`) | `361 passed in 48.43s` |

Die eine Warnung ist die `StarletteDeprecationWarning` aus `tests/test_redaktion.py` (`httpx` mit
`starlette.testclient`). Sie betrifft das Testwerkzeug der Redaktion, nicht K2; die Abhängigkeiten bleiben in K2
unverändert. Sie ist als bekannte Grenze vermerkt.

### 8.3 Kriterien

| Nr. | Ergebnis | Befund |
|---|---|---|
| A1 | bestanden | Commit, Baum, sauberer Checkout, Codevergleich und Prüfsumme von `uv.lock` bestätigt |
| A2 | bestanden | Python 3.12.14 |
| A3 | bestanden | volle Suite und K2-Tests wie in 8.2 |
| A4 | bestanden | Original gelöscht; alle drei vorher gefundenen Fundstellen des Zitats entfernt; Aussage und Beleg gesperrt; keine offene Löschung |
| A5 | bestanden | Neuimport mit neuer Abruf-ID und derselben SHA-256; der alte Beleg bleibt gesperrt; der Wortlaut steht nur im neu importierten Original |
| A6 | bestanden | mit dem ergänzenden Migrationsnachweis (8.4) |
| A7 | bestanden | Löschkennung in der Kopie geschrieben; Originalprüfung ohne Fehler |
| A8 | bestanden | keine offene Löschung; `knowledge verify` ohne Probleme |
| A9 | bestanden | Kopie lesbar, Original auflistbar, Redaktion als Befehl verfügbar; der optionale Start im Browser wurde nicht durchgeführt |
| A10 | bestanden | im echten Speicher keine Datei seit der Zeitmarke geändert; Bestand an Wissensdatenbanken unverändert; die neue Löschkennung steht nur in der Kopie |

### 8.4 Ergänzender Migrationsnachweis zu A6

**Anlass.** Der echte Speicher enthält einen Arbeitsbereich, ein Original, zwei Nachweise von Modellläufen und vier
Analysen, aber keine Wissensdatenbank. `knowledge migrate` meldete in der Kopie deshalb, wie erwartet, für beide
Bereiche (öffentlicher Bereich und Arbeitsbereich) „keine Wissensdatenbank, nichts zu tun“. Ein Übergang von 13 auf
14 war an ihm nicht zu zeigen.

**Vorgehen.**
1. Eigener Checkout des Ausgangsstands vor K2, `main` auf `9ea07328f99d55c5c264ff7d0bbaf47ebe908337`, mit einem
   eigenen, synthetischen Prüfspeicher.
2. Mit diesem Code ein Original importiert, eine Aussage angelegt und ein wörtlicher Beleg hinzugefügt (verifiziert,
   aktiv).
3. Schema 13 unabhängig mit `sqlite3` bestätigt (`PRAGMA user_version`).
4. Wechsel zum geprüften Commit `d56b91e`; `knowledge migrate` ausdrücklich vor jedem anderen Zugriff auf die
   Wissensdatenbank aufgerufen.

**Ergebnis.**
- `Schema 13 → 14, 5 Zeilen, nichts verloren, jede Zeile mit Kennung`, Exit 0.
- Schema 14 unabhängig mit `sqlite3` bestätigt.
- Aussage, aktiver verifizierter Beleg, Textfassung und Belegstand 2 unverändert.
- Originalprüfung: 1 ok, 0 failed.
- `knowledge verify`: 0 Bereinigungsvermerke, keine Probleme.

Der Ablauf entspricht dem Probelauf, mit dem die erwarteten Ausgaben dieser Anleitung vor der Abnahme festgelegt
wurden.

### 8.5 Was nicht geprüft wurde und was offen bleibt

- Der optionale Start der Redaktion im Browser auf der Kopie (A9) wurde nicht durchgeführt.
- Der **echte Speicher wurde nicht migriert.** Das geschieht erst nach dem Merge, einmal, nach README „After updating to
  K2, once“: erst `knowledge migrate`, dann `originals verify --repair`.
- Die Abnahmedaten unter `$ABNAHME` bleiben erhalten, bis dieses Protokoll gesichert ist (Abschnitt 7 erst danach).
- `StarletteDeprecationWarning` (8.2): bekannt, in K2 nicht behoben.

## 9. Abschluss von K2 (5.12.2026)

| | |
|---|---|
| Merge-Freigabe | ausdrücklich erteilt am 5.12.2026, nach der abschließenden unabhängigen Prüfung |
| Merge | PR #195 als Merge-Commit `06cbc8117111b54634563b360d737e9c5645b7d1`, abgesichert mit `--match-head-commit ca1f38b11c067be91b46ee606b81d2928b0dc629`; Eltern `9ea0732` (`main`) und `ca1f38b` |
| Dateibaum nach dem Merge | `68d8cf64741c25980b5c76f6b409483224be691a`, gleich dem Baum des freigegebenen Stands `ca1f38b` |
| CI auf `main` (`06cbc81`) | [47545340571](https://github.com/many4one/open-intelligence/actions/runs/47545340571): grün, 2921 bestanden, 29 übersprungen, Testschritt 22:24 min |
| Docling auf `main` (`06cbc81`) | [47545344266](https://github.com/many4one/open-intelligence/actions/runs/47545344266): grün, 2936 bestanden, 14 übersprungen |
| macOS-Workflow | läuft nur an Pull Requests (Label `run-mac-check`); zuletzt grün auf `ca1f38b` (gleicher Baum) |
| ADR-080 | „aktiv“ in **Geltungsstatus heute**, über einen eigenen Dokumentations-PR |

Offen und verbindlich weitergeführt:
- Der echte Speicher ist **nicht** migriert. Das geschieht auf ausdrückliche Anweisung, einmal: `knowledge migrate` je Bereich, dann `originals verify --repair` (README).
- Die Abnahmedaten unter `$ABNAHME` bleiben vorerst erhalten.
- Die Abnahme von K1 und K2 wird nach K3a wiederholt (Korrekturplan 4.3).
- Aus Schritt D: Wiederherstellung gelöschter Inhalte aus Sicherungen, Journal-Modus, Mehrfachfehler beim Bestätigen eines Laufnachweises; vor dem produktiven Einsatz mit vertraulichen Dokumenten die erzwungene Netzisolation (`docs/plan.md`).
- `StarletteDeprecationWarning` im Test der Redaktion (8.2).

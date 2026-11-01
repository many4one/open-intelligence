# E4: NO-GO für das registrierte Verfahren

E4 verbessert keine der beiden Primärmetriken bei de-3. Bei de-1 und de-4
bleiben sie gleich; de-1 verliert eine Relevanz-1-Fundstelle. Das Verfahren
sollte auf dieser Evidenz nicht in die Produktivsuche übernommen werden.
Drei Fragen erlauben keine statistische Verallgemeinerung. Dieses negative
Ergebnis widerlegt nicht jede denkbare dokumentorientierte Suche.

## Qualität bei 20 ausgegebenen Chunks

Gefundene/erwartete Einheiten des unveränderten bestehenden Gold-Evaluators;
Pflichtfakten nach Owner-Bewertung. Die Baseline ist SQLite Hybrid aus PR #73.
Ihre vollständigen gespeicherten Metriken wurden aus den unveränderten
Ranglisten reproduziert.

| Frage | Relevanz-2-Recall Baseline → E4 | Recall Relevanz ≥1 Baseline → E4 | Pflichtfakten Baseline → E4 | Fakten-Recall Baseline → E4 | Präzisionsuntergrenze Baseline → E4 |
| --- | --- | --- | --- | --- | --- |
| de-1 | 5/26 → 5/26 | 6/35 → 5/35 | 2/4 → 2/4 | 6/31 → 5/31 | 4/20 → 3/20 |
| de-3 | 0/12 → 0/12 | 1/17 → 1/17 | 1/5 → 1/5 | 1/14 → 1/14 | 1/20 → 1/20 |
| de-4 | 3/7 → 3/7 | 7/15 → 7/15 | 2/3 → 2/3 | 6/12 → 6/12 | 4/20 → 4/20 |

Konservative Metriken sind für jede Frage und beide Verfahren identisch mit den
jeweiligen Hauptmetriken. Keine Frage erreicht vollständige Antwortabdeckung.
Keine unbewerteten oder mehrdeutigen Fundstellen, keine ausschließlich veralteten
Zahlen. [comparison.json](comparison.json) enthält auch alle Pflichtfakten-
Einzelbewertungen, konservativen Kennzahlen und Split-Span-Ränge.

Die registrierte Go-Bedingung verlangt bei de-3 strikte Verbesserung **beider**
Primärmetriken und keine Verschlechterung dieser Metriken bei de-1/de-4.
Der erste Teil ist nicht erfüllt, der zweite ist erfüllt. Zusätzlich fällt
bei de-1 G24 von Baseline-Rang 16 auf E4-Rang 25.

## Dokumentauswahl und Passagenranking

Alle 26/33/24 unterschiedlichen Dokumente der jeweiligen Hybrid-Top-50 wurden
berücksichtigt, ohne Dokumentlimit. [retrieval.json](retrieval.json) enthält
alle Dokument-, Kanal- und Endränge samt Scores und Lesebudget pro Dokument.
[rankings.json](rankings.json) enthält die finalen Top-20. Goldlabels wurden
erst danach ausgewertet.

Bei de-3 sind fünf der sechs relevanten Quelldokumente Kandidaten. Ihre
Passagen decken theoretisch 16/17 Gold-Fundstellen einschließlich aller
12/12 Relevanz-2-Fundstellen ab. Tatsächlich erreicht nur eine
Relevanz-1-Fundstelle die Top-20. Das zusätzliche Dokumentwissen löst die
Passagenpriorisierung in diesem Verfahren nicht.

| de-3-Fundstelle | Dokument | Bester Seed-Chunk-Rang | Dokumentrang | Endrang im gesamten Passagenpool | Top-20 |
| --- | --- | --- | --- | --- | --- |
| G13 | 21/915 | 28 | 25 | 196 | nein |
| G25 | 21/915 | 28 | 25 | 147 | nein |
| G26 | 21/915 | 28 | 25 | 147 | nein |
| G30 | 21/548 | 1 | 1 | 69 | nein |
| G55 | 21/7322 | 19 | 18 | 273 | nein |
| G28 | 21/226 | fehlt | fehlt | fehlt | nein |

G28 bleibt ein gesonderter Kandidatenauswahlfehler: Sein Quelldokument fehlt
in den Hybrid-Top-50 und damit im E4-Pool. Das bedeutet nicht, dass es im gesamten
Korpus fehlt. Die übrigen fünf angefragten Fundstellen sind im Passagenpool und
scheitern am Ranking unterhalb von Rang 20. Keine Repräsentationslücke oder
fehlende Gold-Chunk-Zuordnung in ausgewählten Dokumenten.

## Kosten und Ressourcen

| Frage | Kandidatendokumente | E4 gelesene Texte/Vektoren | Weitere Texte jenseits der 50 Seed-Chunks | Textzeichen inkl. Überschriften | FTS-Treffer | E4 Retrievalzeit ms | Historische Hybridzeit ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| de-1 | 26 | 1672/1672 | 1622 | 2353388 | 223 | 149.282 | 75.275 |
| de-3 | 33 | 2099/2099 | 2049 | 2869048 | 413 | 176.744 | 75.293 |
| de-4 | 24 | 1109/1109 | 1059 | 1624598 | 289 | 95.823 | 62.081 |

Jeder ausgewählte Chunktext samt Überschrift und Vektor wird pro Frage einmal
auf Anwendungsebene gelesen. Insgesamt: 4880 Texte und 4880 Vektoren über drei
Fragen, 6847034 Zeichen, 6986035 UTF-8-Textbytes, 19988480 Vektorbytes.
Interne SQLite-Seiten-/FTS-Zugriffe sind keine damit gleichgesetzten physischen
Lesezähler. Pro Frage werden genau 20 unterschiedliche Chunks ausgegeben.
Die Rohwerte stehen in [comparison.json](comparison.json).

Die gespeicherten Seeds benötigen in diesem Lauf keine Chunktexte. Ein
zweistufiges System müsste zusätzlich die erste Hybrid-Suche ausführen.
Deren bestehende semantische Suche liest alle 4451 Korpusvektoren; einschließlich
E4 wären es logisch 6123/6550/5560 Vektor-Lesevorgänge pro Frage, sofern kein
Cache wiederverwendet wird. Die 4451 sind aus unverändertem Code und Korpusumfang
abgeleitet, kein neu gemessener Baseline-Zähler. Das historische
Chunktext-Lesebudget ist nicht instrumentiert und bleibt unbekannt.

E4-Retrievalzeit insgesamt: 421.850 ms. Die historische Baseline lief auf einem
anderen Runner und umfasst die eigentliche Hybrid-Suche; E4 beginnt mit
gespeicherten Seeds. Dies ist kein kontrollierter Geschwindigkeitsvergleich
und keine vollständige Ende-zu-Ende-Messung. Separate Goldauswertung: 75.824 ms.
Kumulativer Prozess-Peak-RSS nach de-1/de-3/de-4:
45314048/46546944/47071232 Bytes, maximal rund 44.9 MiB; er umfasst auch
Eingabevalidierung und frühere Fragen im selben Prozess. Peak-RSS des separaten
Evaluators: 37216256 Bytes. Ein vergleichbarer historischer SQLite-Prozess-Peak
ist nicht separat verfügbar; gemeinsame OpenSearch-/Runner-Messungen aus PR #73
sind dafür kein Ersatz.

Runner: Ubuntu 24.04, zwei Kerne, Python 3.12.3, SQLite 3.45.1, kein NumPy.
Vollständige Dateihashes und Vektorabdeckungsprüfung sind zusätzliche
Eingabevalidierung außerhalb des Retrieval-Lesebudgets. Restore: eine Datei,
31363072 Bytes. Keine Paketinstallation, Modellgewichte, weiteren Quelldokumente,
neuen Embeddings, Container oder externen KI-Aufrufe.

## Reproduzierbarkeit und Budget

- [Methodencommit 2f64f06c](https://github.com/many4one/open-intelligence/commit/2f64f06c48d475f8c563a9d10d116d359f316742): Registrierung bytegleich erhalten.
- [Separate Restore-Freigabe 085b2015](https://github.com/many4one/open-intelligence/commit/085b20159b04115411cc0b8ba6dfabdba5dfe4af): ausschließlich der eingefrorene Release-Index, ausschließlich durch Actions.
- [Actions 41339730707](https://github.com/many4one/open-intelligence/actions/runs/41339730707), Versuch 1, Codecommit `46489f0b4b8a79bfaabcd962b5ed4c8022897a6d`: neun technische Tests, Preflight, fixes Retrieval vor Gold, genau ein regulärer vollständiger Vergleich, null technische Wiederholungen.
- [restore.json](restore.json), [preflight.json](preflight.json), [technical-checks.json](technical-checks.json): Release-Anker und tatsächlicher Indexhash stimmen mit `980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5` überein; Scope, Profil, alle 4451 Vektoren, Querybytes und Goldmanifest bestanden; Rankinghash vor/nach Gold identisch. Temporärer Index im Runner gelöscht.
- [provenance.json](provenance.json) und [SHA256SUMS](SHA256SUMS) sichern Herkunft und Ergebnisintegrität. Actions-Artefakt `e4-document-first-41339730707-1`, ID 13096712661, läuft am 2026-11-08 um 19:03:24 UTC ab; diese Branch-Dateien bleiben dauerhaft erhalten.

Reguläres Budget **1/1 verbraucht**. Nach Goldsichtung wurden nur Ergebnisse und
Dokumentation gesichert. Keine erneute Suche oder Auswertung, Methodenänderung,
Produktivintegration oder Merge. PR #74 bleibt Draft, Basis ist PR #73.

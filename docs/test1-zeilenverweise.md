# Test 1: Zeilenverweise statt abgeschriebener Zitate (`analysis-lines`)

Experimentelle Bench-Methode, kein Standard. Bestehende Methoden, Prompts, Referenzdaten und
historische Läufe sind unverändert.

## Was geändert wurde

Nur der Ausgabevertrag gegenüber `analysis-full`; Dokument, Modell, Parameter, Ein-Aufruf-Ablauf
und alle inhaltlichen Promptregeln (Vollständigkeit, Tabellen, Sprecher, Unsicherheit, „lieber
weniger“) sind gleich.

| | `analysis-full` | `analysis-lines` |
| --- | --- | --- |
| Eingabe | Seitentext mit Seitenköpfen | derselbe Text, jede nichtleere Zeile mit `L17| ` davor; Einrückung und Leerzeilen bleiben sichtbar |
| Beleg | Modell schreibt `quote` und `page` | Modell nennt `evidence_lines` (`from`/`to`), höchstens 4 Bereiche zu je höchstens 8 Zeilen |
| Reihenfolge | `summary` zuerst, je Aussage Text vor Zitat | Belegzeilen zuerst in jeder Aussage, `summary` zuletzt |
| Wer macht Zitat und Seite | Modell, Code sucht nach | nur der Code, aus den Zeilenpositionen |

Zeilen-IDs (`bench/lines.py`, Version `text-lines/v1`): Jede nichtleere Zeile der gespeicherten,
SHA-256-geprüften Textfassung bekommt in Lesereihenfolge `L1`, `L2`, … mit exakten Zeichen- und
UTF-8-Byte-Positionen und Seite; Rand-Leerraum gehört nicht zur Zeile. Gleicher Text ergibt
dieselben IDs; jede ID hat zusätzlich eine Prüf-ID aus Version, Dokument, Text-SHA-256 und Position.
Zeilen über 300 Zeichen werden an Leerraum geteilt (kommt in diesem Korpus nicht vor). Die
Zeilentabelle steht im Laufprotokoll.

Prüfung je Verweis: beide IDs vorhanden, `from` nicht nach `to`, höchstens 8 Zeilen, höchstens 4
Bereiche. Ein Bereich über eine Seitengrenze wird zu einem Belegstück je Seite, nie zu einem
zusammengefügten Zitat. Jedes Stück ist der exakte Ausschnitt `text[start:end]`; es wird gegen
die Bytes der Textdatei und mit dem unveränderten Zitatprüfer (`validate.check_quote`) erneut
geprüft. Enthält ein Eintrag einen ungültigen Verweis, wird der ganze Eintrag abgelehnt; jeder
ungültige Verweis wird mit Grund gezählt (`malformed`, `unknown_line`, `reversed`,
`too_many_lines`, `too_many_ranges`). Nichts wird repariert oder erraten.

Für die unveränderte v1-Bewertung behält jede Aussage `quote`/`evidence` (erstes Belegstück); alle
Stücke stehen in `evidence_pieces`. Semantische Stützung und unabhängige Bestätigung bleiben
`not_assessed`. Die Zusammenfassung bleibt frei formulierter Modelltext und ist als
`free_model_text_not_checked` markiert.

Befehl:

```bash
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-lines --doc 21/7322
```

Auswertung (liest nur gespeicherte Läufe):

```bash
uv run python scripts/line_method_report.py work/lines-compare
```

## Versuch am 17. November 2026

Lokal, keine Downloads, keine API-Aufrufe, keine Kosten. `gpt-oss:20b` (Ollama 0.40.16, MXFP4,
Digest `f38aa0c5…`), Kontext 49152, Ausgabelimit 12000, Temperatur 0, Seed 7, Reasoning `low`,
Ausgabezwang `schema` – für beide Verfahren identisch. Ausgangsstand Commit `437d9c8` plus diese
Änderung. Läufe in `work/lines-compare` (nicht eingecheckt), seriell, abwechselnd je Dokument
erst `analysis-full`, dann `analysis-lines`.

**Technischer Test:** `uv run pytest -q` 799 bestanden, 17 übersprungen. Probelauf auf 21/7322
(`work/lines-probe`, nicht im Vergleich): abgeschlossen, 6 Aussagen, 6/6 Verweise gültig,
6/6 Belegstücke byteidentisch.

**Vergleich:** vier Dokumente (21/7322 bekannt aus der Entwicklung; 20/12988, 21/2720, 21/548
bisher nicht für Anpassungen verwendet), je Verfahren drei Läufe: 24 Läufe, alle abgeschlossen.

### Wichtig vor dem Lesen der Zahlen

- **Wiederholungen sind fast keine unabhängigen Stichproben.** Bei Temperatur 0 und festem Seed
  waren die drei `analysis-lines`-Antworten auf drei Dokumenten byteidentisch (auf 21/2720 zwei
  verschiedene), bei `analysis-full` auf jedem Dokument höchstens zwei verschiedene. Drei Läufe
  zeigen Stabilität, keine Streuung über Sampling.
- **Breitere Belege berühren mechanisch mehr.** Zeilenbereiche sind breiter als Satzzitate
  (gültige Belege Median 348 gegenüber 262 Zeichen) und enthalten oft angeschnittene
  Nachbarsätze. Überlappungskennzahlen (Referenzspannen, Zeilen in Belegen, v1-Abdeckung) werden
  dadurch begünstigt, ohne dass mehr Inhalt erkannt wurde.
- Die inhaltliche Durchsicht unten stammt vom ausführenden KI-Agenten, nicht von einem
  unabhängigen menschlichen Prüfer. Sie bewertet Wiedergabe gegenüber der Quelle, nicht die
  Wahrheit der Angaben.

## Ergebnisse, getrennt nach Prüfungen

### 1. Belegexaktheit (Quellenintegrität)

| | `analysis-full` | `analysis-lines` |
| --- | --- | --- |
| Aussagen, 12 Läufe | 54 | 36 |
| byteidentisch, richtige Seite | **0/54** | **36/36** |
| historisch „verifiziert“ (exakt/normalisiert/locker) | 27/54 | – |
| Belegstücke, unabhängig mit dem alten Prüfer nachgeprüft | – | 36/36 exakt |

Erwartet und erreicht: Exaktheit ist bei `analysis-lines` eine Eigenschaft der Konstruktion. Das
ist ein Programmmerkmal, kein Qualitätsbeleg.

### 2. Gültige Belegauswahl

- `analysis-lines`: **0 ungültige Verweise in 24 Läufen** (alle Gründe 0), 0 abgelehnte
  Einträge. Die Ablehnung ist nur durch Unit-Tests geprüft, im echten Lauf nie ausgelöst.
- `analysis-full`: 27 von 54 Aussagezitaten abgewiesen (nicht gefunden, falsche Seite);
  12 Zitate über 400 Zeichen. Mehrere abgewiesene Zitate geben korrekten Inhalt wieder
  (21/2720 A1, A4; 21/548 A1): Die Ablehnung trifft dort Abschreibfehler, nicht Inhalt.
- Code-Hinweis „Zahl der Aussage steht nicht im eigenen Beleg“: 8 (`full`, nur gültige Zitate)
  gegen 6 (`lines`). In `lines` meist echte Zeigelücken: 21/7322 A3 nennt 54, die Belegzeilen
  sind nur die Tabelle; 21/2720 A3 behauptet einen Satz, dessen Ende hinter dem Bereich liegt.
- Zeigegenauigkeit nach Durchsicht (12 verschiedene `lines`-Aussagen): 10 Bereiche enthalten
  den Inhalt der Aussage vollständig, 2 nur teilweise (die beiden eben genannten). 0 Bereiche
  zeigen auf falsche Stellen. Fast alle Bereiche schließen angeschnittene Nachbarsätze ein.

### 3. Semantische Stützung

Automatisch: bei beiden Verfahren `not_assessed`. Durchsicht durch den KI-Agenten, je
verschiedene Antwort einmal gezählt, gegen das Dokument:

| | gestützt | teilweise | nicht gestützt |
| --- | --- | --- | --- |
| `analysis-full` (25 verschiedene Aussagen) | 12 | 10 | 3 |
| `analysis-lines` (12 verschiedene Aussagen) | 9 | 3 | 0 |

Nicht gestützt bei `full`: Fragesteller-Vorbemerkung als Regierungsangabe (21/7322, zwei
Fassungen), „Die Bundesregierung schätzt die Schadenssumme“. Teilweise unter anderem
„zurückgefordert bzw. erstattet“ statt „… bzw. Erstattungsanträge abgelehnt“ (20/12988,
Umkehrung), „3 Wertpapieraufsichtseinrichtungen“ statt 3 Meldungen, „von denen 174/76
abgeschlossen“ (Teilmenge erfunden, 21/548), „sieht keine Gefahr“ statt „keine Erkenntnisse“.

Teilweise bei `lines`: 4,8 Mrd. als „Schadenssummen“ ohne die Abgrenzung der Quelle (21/7322),
„380 Fälle, von denen 174 abgeschlossen“ (21/548, derselbe Teilmengenfehler wie bei `full`),
21/2720 A3 mit unvollständigem Beleg. Der Sprecher der Fragesteller-Schätzung ist in `lines`
richtig (21/7322 A1, `questioners`).

**Lesart:** Die bessere Quote kommt überwiegend daher, dass `lines` weniger und vorsichtigere
Aussagen macht und viele Aussagen fast wörtlich aus den Belegzeilen abschreibt (20/12988, 21/2720,
21/548). Das vermeidet Umdeutungen, macht Aussagen aber weniger eigenständig: „Zum Stichtag“ ohne
den Stichtag 31.12.2023, den `full` aus dem Kontext ergänzt. Aus 12 Aussagen auf vier Dokumenten
folgt keine belastbare Verbesserung der Bedeutungstreue; derselbe Teilmengenfehler kommt in
beiden Verfahren vor.

### 4. Abdeckung

| Summe über 12 Läufe | `analysis-full` | `analysis-lines` |
| --- | --- | --- |
| v1 covered / jointly / evidence_only / missed (96 Zeilen) | 19 / 2 / 5 / 70 | 30 / 0 / 9 / 57 |
| Referenzbelegspannen berührt | 41/168 | 63/168 |
| Aussagen | 54 | 36 |
| Entitäten und Relationen (davon gültig belegt) | 59 (50) | 16 (16) |

Die v1-Kennzahlen steigen, sind aber durch breitere Belege begünstigt (s. o.) und messen keine
Bedeutung. Inhaltlich zeigt die Durchsicht **Verschlechterungen der Breite**:

- **21/548 (längstes Dokument, 23 400 Zeichen): eine Aussage statt fünf**, 574 statt 2 436
  Ausgabetokens, in allen drei Läufen. Cum-Cum-Fälle, Maßnahmen §36a, Aufbewahrungsfristen,
  Stellen der Sondereinheit fehlen. Bei `full` waren diese fünf Aussagen allerdings alle ohne
  gültigen Beleg.
- **21/2720:** Die beiden Forderungen des Antrags – sein Kern – fehlen in den Aussagen und
  stehen nur in der Zusammenfassung; stattdessen eine Randaussage zum Bundeshaushalt.
- **21/7322:** 18 Versicherer, 3 Meldungen, 735/6,4 Mio., 21 Institute §153 fehlen; `full`
  nennt sie teilweise (mit Belegmängeln).
- **20/12988:** die Aussage zur Dauer der Verfahren fehlt.
- **Entitäten und Relationen** fallen auf 21/7322 und 20/12988 ganz weg (0 statt 4–6). Eine
  Relation ist inhaltlich unbrauchbar („Olaf Scholz – verbindungen zur Warburg-Bank –
  Cum-Ex-Skandal“), obwohl ihr Beleg exakt ist.

### 5. Laufzeit

| Summe über 12 Läufe | `analysis-full` | `analysis-lines` |
| --- | --- | --- |
| Sekunden (Median je Lauf) | 688 (54) | 401 (34) |
| Eingabe-/Ausgabetokens | 49 209 / 24 393 | 55 770 / 14 040 |
| Ausgabetokens je Aussage | 452 | 390 |

Schneller vor allem, weil weniger ausgegeben wird; Zeilennummern kosten etwa 10–15 % mehr
Eingabe.

### Zusammenfassung (frei formuliert, ungeprüft)

Die Zusammenfassung ist bei `lines` ausdrücklich `free_model_text_not_checked`. Der Code-Hinweis
„Zahl ohne Beleg“ fällt (6 statt 75), weil die Belege breiter sind und die Zusammenfassung
weniger Zahlen enthält – das prüft keine Bedeutung. Die Durchsicht findet auch hier Fehler: Auf
21/7322 heißt es „Die Bundesregierung berichtet, dass der geschätzte Schaden … 28,5 Mrd. Euro
beträgt“ (Sprecher falsch; die Aussage selbst hat ihn richtig) und „Weitere Angaben zu
Versicherungs- und Wertpapieraufsicht … sind im Dokument nicht enthalten“ (falsch; sie stehen
dort). Dass die Zusammenfassung nach den Aussagen steht, hat solche Fehler nicht verhindert.

## Bewertung

- **Erreicht:** Belege sind exakt, Seiten stimmen, nichts muss mehr unscharf gesucht werden; kein
  ungültiger Verweis, keine Montage, keine falsche Seite. Laufzeit niedriger.
- **Nicht gezeigt:** eine inhaltliche Verbesserung. Weniger Bedeutungsfehler gehen mit weniger
  und kopierähnlicheren Aussagen einher.
- **Verschlechtert:** Breite der Aussagen (deutlich auf 21/548 und 21/2720), Entitäten und
  Relationen, Eigenständigkeit der Aussagen (Kontext wie Stichtag fehlt).
- Nach den vorab genannten Kriterien: Die Zeigegenauigkeit erfüllt die Erfolgsschwelle
  (10/12 vollständig, 0 falsch, KI-Durchsicht). Die Abdeckungsbedingung „schlechtester neuer Lauf
  über bestem alten auf mindestens drei von vier Dokumenten“ ist nach v1 auf 21/7322, 21/2720 und
  21/548 formal erfüllt, aber durch breitere Belege begünstigt und inhaltlich durch die
  Breitenverluste widerlegt. Ergebnis daher: **„Zeigen gelingt, Abdeckung steigt nicht
  belastbar“** – kein Grund, die Methode zum Standard zu machen; die Belegtechnik ist
  wiederverwendbar.

## Offene Fragen

1. **Warum weniger Aussagen?** Mögliche Ursachen, nicht getrennt getestet: die Zeilenmarkierung
   selbst, die geänderte Feldreihenfolge, die zusätzliche Regel „nur Zeilen, die die Aussage
   tragen“ oder Determinismus bei Temperatur 0. Ein dritter Arm nur mit geänderter Reihenfolge
   (ohne Zeilen) würde das trennen.
2. Warum fehlen Entitäten und Relationen auf zwei Dokumenten ganz?
3. Echte Streuung: Wiederholungen mit Temperatur > 0 oder anderen Seeds, um Läufe als Stichprobe
   werten zu können.
4. Granularität: Zeilen schließen Nachbarsätze ein. Ob Satzgrenzen innerhalb von Zeilen nötig sind,
   ist offen; sie bräuchten eine Satzsegmentierung mit eigener Fehlerquelle.
5. Der unveränderte Zitatprüfer schneidet bei aufgelösten Positionen Bindestriche am Rand ab
   (`verbatim: false` bei exaktem Treffer, der auf einen Trennstrich endet). Das betrifft die
   historische Auswertung, nicht diese Methode; nicht behoben.
6. Menschliche Durchsicht der semantischen Stützung steht aus; 21/7322 ist kein Holdout.

## Anhang: Kennzahlen je Dokument (Lauf 1 / 2 / 3)

Erzeugt mit `scripts/line_method_report.py work/lines-compare`.
### 21/7322

| Kennzahl (Lauf 1 / 2 / 3) | analysis-full | analysis-lines |
| --- | --- | --- |
| Läufe abgeschlossen | 3/3 | 3/3 |
| Aussagen je Lauf | 8 / 5 / 5 | 6 / 6 / 6 |
| Belegexakt (byteidentisch, richtige Seite) | 0/8 / 0/5 / 0/5 | 6/6 / 6/6 / 6/6 |
| Beleg akzeptiert (Altbegriff verifiziert bzw. Verweis gültig) | 6/8 / 3/5 / 3/5 | 6/6 / 6/6 / 6/6 |
| Aussagen mit Zahl außerhalb des eigenen Belegs | 2 / 0 / 0 | 1 / 1 / 1 |
| Referenzbelegspannen berührt | 7/20 / 5/20 / 5/20 | 9/20 / 9/20 / 9/20 |
| v1 covered + jointly / evidence_only / missed | 2+0/2/5 / 1+1/0/7 / 1+1/0/7 | 3+0/2/4 / 3+0/2/4 / 3+0/2/4 |
| Dokumentzeilen in gültigen Belegen | 13/173 / 12/173 / 12/173 | 20/173 / 20/173 / 20/173 |
| Zusammenfassung: Zahlen ohne Beleg (ungeprüfter Freitext) | 7 / 7 / 7 | 0 / 0 / 0 |
| Sekunden | 74 / 56 / 56 | 38 / 38 / 39 |
| Ausgabetokens | 2456 / 2065 / 2065 | 1385 / 1385 / 1385 |
| verschiedene Rohantworten | 2 von 3 | 1 von 3 |

### 20/12988

| Kennzahl (Lauf 1 / 2 / 3) | analysis-full | analysis-lines |
| --- | --- | --- |
| Läufe abgeschlossen | 3/3 | 3/3 |
| Aussagen je Lauf | 3 / 3 / 3 | 2 / 2 / 2 |
| Belegexakt (byteidentisch, richtige Seite) | 0/3 / 0/3 / 0/3 | 2/2 / 2/2 / 2/2 |
| Beleg akzeptiert (Altbegriff verifiziert bzw. Verweis gültig) | 3/3 / 3/3 / 3/3 | 2/2 / 2/2 / 2/2 |
| Aussagen mit Zahl außerhalb des eigenen Belegs | 2 / 2 / 2 | 0 / 0 / 0 |
| Referenzbelegspannen berührt | 5/7 / 5/7 / 5/7 | 5/7 / 5/7 / 5/7 |
| v1 covered + jointly / evidence_only / missed | 5+0/0/1 / 5+0/0/1 / 5+0/0/1 | 4+0/0/2 / 4+0/0/2 / 4+0/0/2 |
| Dokumentzeilen in gültigen Belegen | 16/66 / 16/66 / 16/66 | 12/66 / 12/66 / 12/66 |
| Zusammenfassung: Zahlen ohne Beleg (ungeprüfter Freitext) | 1 / 1 / 1 | 1 / 1 / 1 |
| Sekunden | 52 / 48 / 48 | 31 / 31 / 29 |
| Ausgabetokens | 1869 / 1777 / 1777 | 1073 / 1073 / 1073 |
| verschiedene Rohantworten | 2 von 3 | 1 von 3 |

### 21/2720

| Kennzahl (Lauf 1 / 2 / 3) | analysis-full | analysis-lines |
| --- | --- | --- |
| Läufe abgeschlossen | 3/3 | 3/3 |
| Aussagen je Lauf | 4 / 4 / 4 | 3 / 3 / 3 |
| Belegexakt (byteidentisch, richtige Seite) | 0/4 / 0/4 / 0/4 | 3/3 / 3/3 / 3/3 |
| Beleg akzeptiert (Altbegriff verifiziert bzw. Verweis gültig) | 2/4 / 2/4 / 2/4 | 3/3 / 3/3 / 3/3 |
| Aussagen mit Zahl außerhalb des eigenen Belegs | 0 / 0 / 0 | 1 / 1 / 1 |
| Referenzbelegspannen berührt | 3/7 / 3/7 / 3/7 | 5/7 / 5/7 / 5/7 |
| v1 covered + jointly / evidence_only / missed | 0+0/1/2 / 0+0/1/2 / 0+0/1/2 | 1+0/1/1 / 1+0/1/1 / 1+0/1/1 |
| Dokumentzeilen in gültigen Belegen | 4/119 / 4/119 / 4/119 | 12/119 / 12/119 / 12/119 |
| Zusammenfassung: Zahlen ohne Beleg (ungeprüfter Freitext) | 1 / 1 / 1 | 1 / 1 / 1 |
| Sekunden | 50 / 46 / 46 | 48 / 46 / 46 |
| Ausgabetokens | 1700 / 1688 / 1688 | 1614 / 1665 / 1665 |
| verschiedene Rohantworten | 2 von 3 | 2 von 3 |

### 21/548

| Kennzahl (Lauf 1 / 2 / 3) | analysis-full | analysis-lines |
| --- | --- | --- |
| Läufe abgeschlossen | 3/3 | 3/3 |
| Aussagen je Lauf | 5 / 5 / 5 | 1 / 1 / 1 |
| Belegexakt (byteidentisch, richtige Seite) | 0/5 / 0/5 / 0/5 | 1/1 / 1/1 / 1/1 |
| Beleg akzeptiert (Altbegriff verifiziert bzw. Verweis gültig) | 0/5 / 0/5 / 0/5 | 1/1 / 1/1 / 1/1 |
| Aussagen mit Zahl außerhalb des eigenen Belegs | 0 / 0 / 0 | 0 / 0 / 0 |
| Referenzbelegspannen berührt | 0/22 / 0/22 / 0/22 | 2/22 / 2/22 / 2/22 |
| v1 covered + jointly / evidence_only / missed | 0+0/0/14 / 0+0/0/14 / 0+0/0/14 | 2+0/0/12 / 2+0/0/12 / 2+0/0/12 |
| Dokumentzeilen in gültigen Belegen | 0/328 / 0/328 / 0/328 | 6/328 / 6/328 / 6/328 |
| Zusammenfassung: Zahlen ohne Beleg (ungeprüfter Freitext) | 16 / 16 / 16 | 0 / 0 / 0 |
| Sekunden | 75 / 68 / 68 | 24 / 16 / 16 |
| Ausgabetokens | 2436 / 2436 / 2436 | 574 / 574 / 574 |
| verschiedene Rohantworten | 1 von 3 | 1 von 3 |


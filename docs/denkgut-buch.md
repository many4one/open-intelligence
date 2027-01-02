# Der Buchordner für Denkgut

Stand 1.1.2027, Format `open-intelligence/denkgut-buch/v2`. Neu gegenüber `v1`: `fussnoten` statt `anmerkungen`; ein Buchordner mit `v1` wird nicht mehr ausgegeben. Für alle, die ein ganzes Buch in Denkgut einlesen.
Code: `src/open_intelligence/knowledge/bookexport.py`, Quellenangaben `citations.py`, Länge `booklength.py`; Tests: `tests/test_book_export.py`,
`tests/test_book_length.py`; Entscheidung: ADR-082. Das Paket eines einzelnen Artikels beschreibt [denkgut-paket.md](denkgut-paket.md).

## Wie er entsteht

Auf der Seite eines Buches „Länge, Quellenangaben und Ausgabe für Denkgut“ öffnen, dann „Buch an Denkgut ausgeben“. Jedes Kapitel muss freigegeben sein. Das
Programm prüft alles noch einmal und schreibt einen Ordner `buch-<titel>-<datum>-<uhrzeit>` in den Exportordner. Fehlt zu einem Text nur
fürs Buch das Paket, macht es dieses vorher. Ein Artikel der Website braucht schon eines. Gedruckt oder hochgeladen wird nichts.
Fehlt etwas oder ist etwas gesperrt, entsteht kein Buchordner.

## Was darin liegt

| Datei | Inhalt |
|---|---|
| `buch.json` | Titel, Kapitel in ihrer Reihenfolge, Fußnoten, Quellenverzeichnis, Länge |
| `kapitel/NN-<kurzname>/…` | nur für Kapitel der Art `buchtext`: ihr Paket, Byte für Byte |
| `manifest.json` | Prüfsummen (`files`) aller anderen Dateien; nur für den Betrieb, nie für eine Seite |

## `buch.json`

| Feld | Bedeutung |
|---|---|
| `format` | genau die Zeichenkette oben; eine unbekannte ablehnen |
| `buch` | `uid` (bleibt bei jeder Ausgabe gleich), `titel`, `untertitel` (kann leer sein), `format` (`sachbuch` oder `taschenbuch`), `hoechstens_seiten` (Zahl oder `null`), `geschaetzte_seiten` |
| `kapitel` | in der Reihenfolge des Buches |
| `quellen` | das fertig sortierte Quellenverzeichnis: `kennung` (`q1` …) und `eintrag` |
| `offen` | was die Herausgeberin vor dem Druck ansehen soll; nie drucken |

Je Kapitel:

| Feld | Bedeutung |
|---|---|
| `nummer` | Zahl, oder `null` bei Einleitung, Schluss und Anhang |
| `titel` | Überschrift ohne „Buch:“ |
| `art` | `buchtext`: das Paket liegt bei. `website`: Denkgut muss die Fassung schon haben; das Programm kann es nicht wissen |
| `artikel` | `kennung`, `uid` |
| `fassung` | `nummer`, `uid`, `sha256` in Open Intelligence, nicht `f1`, `f2` von denkgut.eu |
| `paket_manifest_sha256` | Prüfsumme der `manifest.json` des Pakets; daran ist es eindeutig zu erkennen |
| `paket` | nur bei `buchtext`: der Ordner darin |
| `fussnoten` | die Fußnoten des Kapitels in der Reihenfolge des Textes, siehe unten |

`text` und `eintrag` sind reiner Text, fertig zum Drucken. Denkgut setzt sie, wie sie sind.

## Fußnoten

Auf der Website hat fast jeder Satz seine Zahl. Im Buch hat jeder Absatz höchstens eine Fußnote, unten auf derselben Seite. Je Fußnote:

| Feld | Bedeutung |
|---|---|
| `nummer` | die Zahl im Buch, je Kapitel ab 1; `null` bei einer Tabelle |
| `ersetzt` | die Marken im Text, für die sie steht, in der Reihenfolge des Textes und so oft, wie sie dort stehen: eine Zahl (`{"quelle": 12}` im Paket) oder die Marke eines festen Zitats (`"A12"`) |
| `text` | alle Quellen der Stelle in Kurzform, jede einmal mit allen Fundstellen |

- Eine Fußnote gehört zu genau einem Absatz, einem Punkt einer Liste, einer Zwischenüberschrift, einem festen Zitat oder einem Gespräch. Teile ohne
  Marke haben keine.
- **Wo die Zahl steht:** dort, wo im Text die letzte ihrer Marken stand. Alle anderen hochgestellten Zahlen dieser Stelle entfallen. Folgt
  auf eine Marke nur Leerraum, ein Komma oder ein Semikolon und dann eine Zahl (`quelle`), entfällt auch das: Aus „Satz.¹, ² Und“ wird „Satz.¹ Und“. Vor
  einem festen Zitat bleibt alles stehen.
- **Festes Zitat:** Sein Wortlaut bleibt immer stehen, auch mitten im Satz. Nur seine hochgestellte Marke entfällt oder wird zur Zahl der Fußnote.
- **Zwischenüberschrift:** Ihre Zahl steht nur an der Überschrift im Kapitel, nicht im Inhaltsverzeichnis und nicht in einer Kopfzeile.
- **Tabelle:** Alle Marken in den Zellen entfallen. `text` beginnt mit „Quelle:“ oder „Quellen:“ und steht ohne Zahl direkt unter der Tabelle.
- **Gegenprobe:** Hintereinander gelesen sind die `ersetzt` eines Kapitels genau die Marken aus `inhalt` seines Pakets. Stimmt das nicht, abbrechen.
- Bei einem Artikel der Website sind die Marken die des Pakets, mit dem die Fassung aufgenommen wurde. Auf der Website heißen feste Zitate Z1, Z2 …: Zk ist
  die k-te verschiedene Zitatmarke in `inhalt`, in der Reihenfolge des Textes.
- Zu welchem Satz eine Quelle gehört, steht nicht mehr da. Genauer ist es nur auf der Website.

## Wie zitiert wird

- In der Fußnote steht die Kurzform mit Fundstelle, im Verzeichnis jede Quelle einmal vollständig.
- „BT-Drs. 21/6279“ und „BR-Drs. 3/26“ sind Drucksachen des Bundestags und des Bundesrats. Das Verzeichnis nennt Titel, volles Wort und Abkürzung.
- **Ohne Link**, was eine feste Nummer hat: Gesetz, Drucksache, Plenarprotokoll, Eintrag im Lobbyregister, Schriftenreihe, Bundesgesetzblatt, ISBN.
- **Mit Link** nur, was es allein im Netz gibt, und nur im Verzeichnis, mit Abrufdatum, wenn es bekannt ist. Lange Adressen stehen als „online auf …“. Je Quelle lässt sich
  das auf der Seite ändern.
- „PDF-S. 31“ heißt: Die gedruckte Seitenzahl war nicht zu erkennen. Das steht unter `offen`, ebenso Paragrafen, die das Programm selbst
  ermittelt hat. Erkannte gedruckte Seiten stehen nicht dort. Ändern kann ein Mensch alle drei auf der Seite für den Druck.
- Nennen zwei Kapitel dieselbe Adresse verschieden, steht im Verzeichnis ein Name, und `offen` weist darauf hin. Gibt ein Text einer Datei zwei
  Namen, sind es zwei Quellen.
- Eine Quelle, auf die im Text keine Fußnote und kein festes Zitat mehr führt, wird nicht gedruckt.

## Länge

`geschaetzte_seiten` zählt alles mit: Titelseiten, Inhalt, Kapitel mit ihren Fußnoten, Quellenverzeichnis, letzte Seite und die leeren Seiten der Druckerei. Gerechnet wird mit den
Maßen aus Denkguts `docs/buchsatz.md`; ändern sie sich dort, müssen sie auch in `booklength.py` geändert werden. Die Schätzung ersetzt den Satz nicht. Verglichen wurde sie mit drei
gesetzten Kapiteln (14, 8 und 11 Seiten; geschätzt 14, 8 und 12, weil sie immer gerade Zahlen nennt). Das war ohne Fußnoten auf der Seite. Für sie ist
mit 8 Punkt Schrift und 11 Punkt Zeilenabstand gerechnet, verglichen ist das noch nicht.

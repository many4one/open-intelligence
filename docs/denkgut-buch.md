# Der Buchordner für Denkgut

Stand 1.1.2027, Format `open-intelligence/denkgut-buch/v1`. Für alle, die ein ganzes Buch in Denkgut einlesen.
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
| `buch.json` | Titel, Kapitel in ihrer Reihenfolge, Anmerkungen, Quellenverzeichnis, Länge |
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
| `anmerkungen` | je Anmerkung `quelle` (Kennung im Verzeichnis), `text` und entweder `nummer` (die Zahl am Satz) oder `zitat` (die Marke des festen Zitats) |

`text` und `eintrag` sind reiner Text, fertig zum Drucken. Denkgut setzt sie, wie sie sind.

## Wie zitiert wird

- Im Text bleibt die hochgestellte Zahl. Hinten steht je Kapitel die Kurzform mit Fundstelle, danach jede Quelle einmal vollständig.
- **Ohne Link**, was eine feste Nummer hat: Gesetz, Drucksache, Plenarprotokoll, Eintrag im Lobbyregister, Schriftenreihe, Bundesgesetzblatt, ISBN.
- **Mit Link** nur, was es allein im Netz gibt, und nur im Verzeichnis, mit Abrufdatum, wenn es bekannt ist. Lange Adressen stehen als „online auf …“. Je Quelle lässt sich
  das auf der Seite ändern.
- „PDF-S. 31“ heißt: Die gedruckte Seitenzahl war nicht zu erkennen. Das steht unter `offen`, ebenso Paragrafen, die das Programm selbst
  ermittelt hat. Erkannte gedruckte Seiten stehen nicht dort. Ändern kann ein Mensch alle drei auf der Seite für den Druck.
- Nennen zwei Kapitel dieselbe Adresse verschieden, steht im Verzeichnis ein Name, und `offen` weist darauf hin. Gibt ein Text einer Datei zwei
  Namen, sind es zwei Quellen.
- Eine Quelle, auf die im Text keine Fußnote und kein festes Zitat mehr führt, wird nicht gedruckt.

## Länge

`geschaetzte_seiten` zählt alles mit: Titelseiten, Inhalt, Kapitel, Anmerkungen, Quellen, letzte Seite und die leeren Seiten der Druckerei. Gerechnet wird mit den
Maßen aus Denkguts `docs/buchsatz.md`; ändern sie sich dort, müssen sie auch in `booklength.py` geändert werden. Die Schätzung ersetzt den Satz nicht. Verglichen wurde sie mit drei
gesetzten Kapiteln (14, 8 und 11 Seiten; geschätzt 14, 8 und 12, weil sie immer gerade Zahlen nennt).

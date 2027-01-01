# Das Paket für denkgut.eu

Stand 31.12.2026, Format `open-intelligence/denkgut-paket/v1`. Für alle, die das Paket in Denkgut einlesen.
Code: `src/open_intelligence/knowledge/flowexport.py`, Tests: `tests/test_flow_export.py`, Entscheidung: ADR-082.

## Wie es entsteht

Artikel freigeben, dann auf derselben Seite „Für Denkgut ausgeben“. Das Programm prüft alles noch einmal und schreibt einen
Ordner `<adresse>-<datum>-<uhrzeit>` in den Exportordner (ohne Einstellung `exporte` neben dem Speicher). Hochgeladen wird
nichts. Fehlt etwas oder ist etwas gesperrt, entsteht kein Ordner.

**Ein Ordner für alle Pakete:** Die Redaktion mit `--export-dir ~/denkgut-exporte` starten. In einer Startdatei steht dafür vor
dem Aufruf von `scripts/redaktion-starten.sh` die Zeile
`export OI_STARTER_REDAKTION_ARGS="--export-dir /Users/<name>/denkgut-exporte"` (voller Pfad ohne Leerzeichen). Schon
ausgegebene Pakete nicht verschieben: Der Speicher merkt sich ihren Ort und meldet sie sonst als nicht gefunden. Die Datei
`.DS_Store`, die der Finder beim Ansehen anlegt, macht ein Paket nicht ungültig; jede andere zusätzliche Datei schon.

## Was darin liegt

| Datei | Inhalt |
|---|---|
| `paket.json` | der Artikel in Teilen, Zitate, Quellen, Suchangaben, Bilderliste, Hinweise |
| `bilder/…` | die Bilder des Artikels, genau die, mit denen er freigegeben wurde |
| `manifest.json` | Prüfsummen (`files`), Freigabe, geprüfte Quellen, Hilfsmittel; nur für den Betrieb, nie für eine Seite |

## `paket.json`

| Feld | Bedeutung |
|---|---|
| `format` | genau die Zeichenkette oben; eine unbekannte ablehnen |
| `artikel` | `kennung`, `uid`: bleibt über alle Fassungen gleich |
| `fassung` | `nummer`, `uid`, `sha256`, `gespeichert_am` in Open Intelligence. **Nicht** die Fassung auf denkgut.eu (`f1`, `f2` …); die vergibt Denkgut |
| `freigabe` | `zweck`, `am`, `uid` |
| `lizenz` | was andere mit dem Artikel tun dürfen: genau `alle-rechte`, `cc-by-nc` (CC BY-NC 4.0) oder `cc-by` (CC BY 4.0). Siehe unten |
| `reihe` | `kompakt`, `analyse` oder `dossier`; fehlt, wenn nichts gewählt ist. |
| `thema` | der Name des Themas, reiner Text, 2 bis 40 Zeichen; fehlt, wenn nichts gewählt ist. |
| `dossier` | nur bei `reihe` = `dossier`: `adresse`, `titel`, `einleitung`, `teil`; fehlt, wenn keines gewählt ist. |
| `titel`, `form`, `meinung` | Überschrift; Textform, z. B. `feuilleton`; Kennzeichnung als Meinung oder `null` |
| `seo` | `titel`, `beschreibung`, `adresse` (der Teil hinter denkgut.eu/) |
| `inhalt` | die Teile des Artikels in ihrer Reihenfolge, ohne Überschrift, Quellen und Suchangaben |
| `zitate` | feste Zitate nach Marke (`A12`): `wortlaut`, `seite`, `bezeichnung`, `adresse`, `original_sha256` |
| `quellen` | das nummerierte Verzeichnis, siehe unten |
| `quellentext` | was sonst im Quellenteil steht, als Teile wie in `inhalt` |
| `bilder` | `datei`, `typ`, `bytes`, `sha256` |
| `bedeutung` | ein fester Satz: freigegebener Inhalt, selbst noch keine Veröffentlichung |
| `hinweise` | für die Herausgeberin vor dem Hochladen; nie auf eine Seite setzen |

### Lizenz

Die Autorin wählt sie vor der Freigabe; die Freigabe gilt nur für diese Lizenz. Das Feld steht seit dem
31. Dezember 2026 in jedem neuen Paket (`LICENCE_IN_PACKAGE` in `flowexport.py`). Denkgut veröffentlicht unter genau dieser Lizenz.

- Das Format bleibt `v1`. Pakete ohne das Feld sind älter oder vor dem Einschalten entstanden und bleiben gültig.
- Fehlt das Feld, darf Denkgut keine freie Lizenz annehmen, ohne die Herausgeberin zu fragen. Einen anderen Wert ablehnen.
- Die Lizenz steht nicht im Text und nicht unter `seo`.

### Format und Thema

`reihe` und `thema` sortieren den Artikel ein. Sie gehören nicht zur Freigabe: Es zählt, was beim Ausgeben gewählt ist. Beide
Felder stehen seit dem 31. Dezember 2026 in neuen Paketen (`FILING_IN_PACKAGE` in `flowexport.py`). Fehlt eine Angabe, sagt das ein
Hinweis in `hinweise`, und in Denkgut gilt, was dort eingetragen ist.

### Dossier

`dossier` nennt das Dossier, zu dem der Artikel gehört, so wie es beim Ausgeben eingetragen ist:

- `adresse`: der Name hinter denkgut.eu/dossiers/, höchstens 80 Kleinbuchstaben, Ziffern und Bindestriche. Er ändert sich nie.
- `titel` (bis 100 Zeichen) und `einleitung` (bis 400 Zeichen): reiner Text. Sie dürfen sich von Paket zu Paket ändern.
- `teil`: der Platz des Artikels in der Reihenfolge, eine ganze Zahl von 1 bis 99. Lücken und doppelte Zahlen sind möglich.

Das Feld steht seit dem 31. Dezember 2026 in neuen Paketen (`DOSSIER_IN_PACKAGE` in `flowexport.py`). Ist bei `reihe` = `dossier`
keines gewählt, sagt das ein Hinweis in `hinweise`, und in Denkgut gilt, was dort eingetragen ist.

### Teile (`inhalt`)

| `art` | Felder |
|---|---|
| `ueberschrift` | `ebene` (2 bis 6), `inhalt` |
| `absatz` | `inhalt` |
| `liste` | `punkte`; mit `nummern` ist sie nummeriert |
| `tabelle` | `kopf` (die erste Zeile benennt die Spalten), `zeilen` |
| `bild` | `datei`, `beschreibung` |
| `zitat` | `zitat`: Marke in `zitate` |
| `gespraech` | `zeilen`, `name`, `datum`: Zitat aus einem eigenen Gespräch |

`inhalt`, jeder Punkt, jede Zelle und jede Zeile sind Listen aus Stücken: `{"text": …}` mit `fett`, `kursiv` oder `adresse` (ein
Link), `{"quelle": 12}` (Fußnote) oder `{"zitat": "A12"}`. **Alles ist reiner Text und muss beim Einsetzen in HTML maskiert
werden.** Leerzeichen am Rand eines Stücks gehören dazu.

### Quellen

`nummer`, `bezeichnung`, `adresse`, `seite` (`"7–8"` oder `null`), `original_sha256` (das Dokument der `belege`, wenn sie alle
aus einem stammen; sonst das eine gespeicherte Dokument unter dieser Adresse, zuerst das eines Falls; sonst `null`) und
`belege`: Zitate mit `wortlaut`, `seite`, `datum`, `original_sha256`. Sie hängen an der Zeile der Quelle oder kommen aus einem
übernommenen Rechercheergebnis; derselbe Wortlaut auf derselben Seite steht einmal da. `datum` ist der Tag des Dokuments, wie ihn der Fall nennt. Bei Papieren, die im
Lobbyregister abgerufen oder dort verlinkt sind, ist er immer `null`: Das Register nennt den Tag, an dem ein Papier dort eingereicht wurde.

- Leere `belege` heißt: In Open Intelligence ist zu dieser Fußnote kein Zitat gespeichert. Beim ersten Altersvorsorge-Beitrag
  stehen diese Zitate auf der Belegseite der Fassung f1.
- Ein Beleg zeigt, dass das Zitat wörtlich in der Quelle steht. Er sagt nicht, dass es den Satz stützt oder dass es stimmt.

## Was Denkgut beim Einlesen tun muss

1. `format` prüfen, dann jede Datei gegen `manifest.json` (`files`: Pfad, Größe, SHA-256). Fehlt eine, ist eine zu viel oder
   stimmt eine nicht: abbrechen.
2. Bilder nur aus der Liste übernehmen, SVG nur als Bilddatei einbinden, nicht in die Seite einsetzen.
3. Gibt es unter `seo.adresse` schon eine Fassung, entsteht die nächste Nummer daneben. Eine veröffentlichte Fassung wird nie
   geändert; die kurze Adresse zeigt danach auf die neue, mit Änderungshinweis.
4. Vorschau zeigen und auf die Freigabe der Herausgeberin warten.
5. Kurz vor dem Hochladen in Open Intelligence nachsehen, ob das Paket noch gilt (steht auf der Seite des Artikels).

## Was kein Paket entstehen lässt

Freigabe fehlt oder gilt nicht mehr · Artikel ohne Lizenz freigegeben oder Lizenz danach geändert · Quelle gesperrt oder nicht zur Weitergabe erlaubt · Zitat aus einer übernommenen Recherche
inzwischen gesperrt · gesperrter Wortlaut im Text, in den Angaben oder in einer Zeichnung · Fußnote ohne passende Zeile im
Quellenverzeichnis · Suchtitel, Kurzbeschreibung oder Adresse fehlt · Bild fehlt, ist zu groß (über 8 MB) oder könnte etwas starten
oder laden · Ordner der Rechercheaufträge fehlt · Programmmarken oder Auftragsnummern im Text · Zitat ohne Beleg.

Nur ein Hinweis: PDF ohne Seitenzahl, Quelle ohne gespeichertes Zitat, Bild ohne Beschreibung, weggelassener Prüfteil.

## Grenzen

- Jedes gespeicherte Dokument unter einer Internetadresse des Textes wird auf Sperren und Weitergabe geprüft, auch wenn es zu keinem Fall
  gehört. Eine Quelle, die gar nicht gespeichert ist, kann das Programm nicht prüfen und ruft sie nicht auf.
- Ob Tatsachen noch stimmen, prüft es nicht.
- Auftragsnummern erkennt es nur in eigener Klammer, „(Nr. 12)“, nicht in „(vgl. Nr. 12)“.
- Ist der Ordner eines alten Pakets verschoben, werden Bilder und Quellenangaben darin nicht mehr mit neuen Sperren verglichen.

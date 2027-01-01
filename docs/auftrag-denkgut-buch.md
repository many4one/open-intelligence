# Auftrag für den Denkgut-Chat: ein ganzes Buch aus Open Intelligence setzen

Den Text unter der Linie in den Denkgut-Chat kopieren. Er beschreibt, was dort fehlt. In Open Intelligence ist dafür alles gebaut.

---

Open Intelligence gibt jetzt ganze Bücher als Ordner aus. Bitte baue in Denkgut, dass daraus ein Buch gesetzt werden kann. Das Format steht
in `~/Code/open-intelligence-phase-b/docs/denkgut-buch.md`, das Paket eines einzelnen Textes in `docs/denkgut-paket.md` daneben. Die Ordner liegen in
`~/denkgut-exporte` und heißen `buch-…`. Lies beide Beschreibungen und `docs/buchsatz.md`, bevor du anfängst, und zeig mir einen kurzen Plan.

**Was ich danach können will:** den Buchordner nennen und das fertige Lese-PDF und Druck-PDF bekommen, ohne dass jemand Kapitel oder Quellen abtippt.

1. **Buchordner einlesen.** Erst die Prüfsummen aus `manifest.json` vergleichen und unbekannte Formate ablehnen. Kapitel der Art `buchtext` kommen
   mit ihrem Paket, auf demselben Weg wie `einlesen -- buchtext`. Kapitel der Art `website` findest du über `artikel.uid`, `fassung.uid` und
   `paket_manifest_sha256` in den aufgenommenen Fassungen. Ist eine Fassung nicht da oder gesperrt: abbrechen und sagen, welches Kapitel fehlt.
   Was schon eingelesen ist, nie still überschreiben.
2. **Texte nur fürs Buch setzen**, auch mit Tabellen, festen Zitaten und Bildern. Der Satz nimmt bisher nur Fassungen der Website. Für ihre Bilder gelten
   dieselben Regeln wie heute: Farbe, Grau oder zu kleine Schrift brauchen eine Buchfassung.
3. **„Buch:“ nicht drucken**, weder in der Überschrift noch im Inhalt, in den Anmerkungen oder in der Kopfzeile. Nimm `titel` aus `buch.json`.
4. **Nummern** aus `buch.json`. Ist `nummer` leer (Einleitung, Schluss, Anhang), steht keine Nummer und kein Ring da.
5. **Anmerkungen und Quellenverzeichnis** aus `buch.json` drucken, Wort für Wort. Der Hinweis auf die Belegseite im Netz entfällt dann für das
   ganze Buch. Anmerkungen nach Kapiteln, danach das Quellenverzeichnis in der gegebenen Reihenfolge. Anmerkungen mit `zitat` gehören zu einem festen
   Zitat ohne eigene Nummer; schlag mir vor, wie man sie findet. Lange Wörter und Adressen müssen umbrechen können.
6. **Länge.** `format` und `hoechstens_seiten` aus `buch.json` übernehmen. Nach dem Satz nennen: Seiten je Kapitel, für Anmerkungen und Quellen, insgesamt
   und mit den leeren Seiten der Druckerei. Ist das Buch länger als gewünscht, deutlich sagen und trotzdem das Lese-PDF machen. Nenne auch die
   Abweichung von `geschaetzte_seiten`, dann wird die Schätzung in Open Intelligence besser.
7. **Impressum und Rechte** je Kapitel aus dem Paket (`lizenz`). Unterscheiden sie sich, wie bisher je Kapitel nennen.
8. **Prüfung behalten:** Der Text im PDF muss weiter Buchstabe für Buchstabe mit Paketen und `buch.json` übereinstimmen. `offen` nie drucken, mir aber
   nach dem Lauf zeigen.

**Nie:** Buchtexte auf die Website, etwas hochladen oder bestellen, am Wortlaut ändern oder kürzen. Kürzungen macht Open Intelligence, dort muss ich sie neu freigeben.

**Noch nicht jetzt**, aber vor einem Verkauf nötig: Verlagsanschrift, ISBN, fertiger Umschlag mit passendem Rücken, E-Book.

Probiere es mit einem erfundenen Buchordner aus: ein Kapitel der Website, ein Buchtext mit Tabelle und Bild, eine Einleitung ohne Nummer. Echte Bücher gibt es noch nicht.

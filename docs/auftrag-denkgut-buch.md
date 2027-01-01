# Auftrag für den Denkgut-Chat: Fußnoten unten auf der Seite

Den Text unter der Linie in den Denkgut-Chat kopieren. Der erste Auftrag, einen Buchordner einzulesen und zu setzen, ist dort schon gebaut. Dieser ändert, wie die
Belege im Buch stehen.

---

Im Buch sollen die Belege anders stehen: **jeder Absatz höchstens eine Fußnote, unten auf derselben Seite**, statt einer langen Anmerkungsliste hinten. Open
Intelligence gibt das schon so aus. Das Format heißt jetzt `open-intelligence/denkgut-buch/v2` und steht in `~/Code/open-intelligence-phase-b/docs/denkgut-buch.md`,
vor allem im Abschnitt „Fußnoten“. Lies das und `docs/buchsatz.md`, bevor du anfängst, und zeig mir zuerst einen kurzen Plan.

1. **`v2` einlesen.** Je Kapitel steht `fussnoten` statt `anmerkungen`, mit `nummer`, `ersetzt` und `text`. Echte Bücher mit `v1` gibt es nicht, `v1` darf also
   wegfallen.
2. **Zahlen im Text.** Jede Fußnote steht dort, wo die letzte Marke aus ihrem `ersetzt` stand. Die übrigen hochgestellten Zahlen entfallen im Buch, auch ein
   Komma, das nur zwischen zwei Zahlen stand. Der Wortlaut fester Zitate bleibt immer stehen. Die Zahlen beginnen in jedem Kapitel
   bei 1. Auf der Website ändert sich nichts.
3. **Fußnoten auf der Seite.** Jede steht unten auf der Seite, auf der ihre Zahl steht, unter einem kurzen Strich. Vorschlag aus dem Muster, das mir gefallen hat: Fira Sans
   8 Punkt, Zeilenabstand 11 Punkt, Zahl fett, zweite Zeile eingerückt. Ist eine zu lang, darf ihr Rest auf die nächste Seite.
   Der Browser, mit dem ihr setzt, kann das nicht von selbst. Sag mir im Plan, wie du es lösen willst, und prüfe es an langen Absätzen, an
   Überschriften unten auf der Seite und an mehreren Fußnoten auf einer Seite.
4. **Tabellen.** Eine Fußnote mit `nummer` = `null` gehört zu einer Tabelle. Sie steht ohne Zahl direkt darunter, die Zahlen in den Zellen entfallen.
5. **Hinten** entfällt der Teil „Anmerkungen“. Das Quellenverzeichnis bleibt, wie es ist.
6. **Zahl an einer Zwischenüberschrift.** Das lehnt der Satz heute ab, es kann aber vorkommen. Die Zahl steht dann nur an der Überschrift im Kapitel, nicht im
   Inhaltsverzeichnis und nicht in einer Kopfzeile.
7. **Prüfung behalten.** Die `ersetzt` eines Kapitels müssen hintereinander genau die Marken seines Textes ergeben, sonst abbrechen.
   Feste Zitate heißen dort A12 und auf der Website Z1, Z2 …; wie sie zusammengehören, steht im Format. Achtung: Der heutige Vergleich übergeht Satzzeichen, ein übrig
   gebliebenes Komma fiele ihm nicht auf. Im fertigen PDF muss jede Fußnote
   genau einmal stehen, auf der Seite ihrer Zahl und Wort für Wort wie in `buch.json`. Der Text der Kapitel muss weiter Buchstabe für Buchstabe stimmen.
8. **Länge.** Nenne nach dem Satz wie bisher die Seiten je Teil und den Unterschied zu `geschaetzte_seiten`. Die Schätzung für Fußnoten ist noch nicht an einem
   gesetzten Buch geprüft, deine Zahlen helfen, sie zu verbessern.

**Nie:** am Wortlaut ändern, Fußnoten weglassen oder zusammenfassen, Buchtexte auf die Website stellen, etwas hochladen oder bestellen.

Probiere es mit einem erfundenen Buchordner aus: ein Kapitel der Website, ein Buchtext mit Tabelle, Liste, festem Zitat, Zahl an einer Zwischenüberschrift und Bild, ein sehr langer Absatz und eine sehr lange
Fußnote. Zeig mir danach drei gesetzte Seiten, bevor du weitermachst.

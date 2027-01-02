# Plan: Buchprojekte

Stand: 1.1.2027. **Stufe 1 und 2 sind gebaut** (Nachtrag in [ADR-082](architecture/decisions/0082-flowing-text-with-locked-quotes.md)), Stufe 3 seit demselben Tag auch:
[Format](denkgut-buch.md), [Auftrag für Denkgut](auftrag-denkgut-buch.md). Denkgut kann Buchordner setzen; es fehlen noch die
Fußnoten unten auf der Seite (ein Absatz, höchstens eine Fußnote).
Dazu kam am selben Tag: Artikel direkt aufnehmen, Kapitel mit oder ohne eigene Webfassung, und Kapitel von einer Claude-Sitzung recherchieren lassen. Im echten Bestand liegt noch kein Buch. Erster Anwendungsfall: „Neue Gaskraftwerke nur für
Dunkelflauten?“ (Einleitung, 8 Kapitel, Schluss, Anhang; 110 bis 120 Seiten).

## Wozu

Ein Buch besteht aus Texten, die zum Teil online stehen, zum Teil neu sind und zum Teil nur gedruckt erscheinen. Heute steht die
Gliederung in einer Datei bei Denkgut und der Stand jedes Textes verstreut in der Redaktion. Die Seite „Buchprojekte“ zeigt beides an
einer Stelle: **Was gehört in das Buch, in welcher Reihenfolge, und was fehlt noch?**

Kapitel werden geschrieben wie Artikel: gleiche Zitate, gleiche Gegenprüfung, eine Freigabe je Kapitel. Für den Text selbst kommt keine
neue Regel dazu.

## Was du siehst

**Liste der Bücher:** Titel, wie viele Kapitel freigegeben sind, „Neues Buch“.

**Seite eines Buches:** oben Titel, Untertitel, Leitfrage. Darunter die Kapitel:

| Nr. | Kapitel | Stand | Woher | Fehlt noch |
| --- | --- | --- | --- | --- |
| – | Einleitung | geplant | neu | |
| 1 | Wenn Wind und Sonne fehlen | Entwurf | nur im Buch | Zahlen zu langen Dunkelflauten |
| 3 | Wer mitgeredet hat | freigegeben | nur im Buch | |

- **Stand** errechnet das Programm bei jedem Öffnen: geplant, noch ohne Text, Entwurf, freigegeben, neuer Entwurf über einer freigegebenen
  Fassung, zurückgezogen, „Freigabe gilt nicht mehr“, „gerade nicht prüfbar“. Daneben steht, ob es eine Gegenprüfung gibt, was darin offen
  ist und ob ein Paket ausgegeben wurde. Ob Denkgut es aufgenommen hat, weiß das Programm nicht.
- **Je Kapitel trägst du ein:** Arbeitstitel, worum es geht, ungefähre Seitenzahl und eine Notiz, was noch fehlt.
- **Kapitel verschieben, einfügen, herausnehmen.** Herausnehmen löscht nie einen Text.
- **„Kapitel selbst schreiben“** legt einen Text an, der nur die Überschrift hat, und verbindet ihn. Der Titel beginnt mit „Buch:“; daran erkennt
  Denkgut, dass er nicht auf die Website darf. Fehlt „Buch:“ später im Titel, warnt die Seite. Ein schon vorhandener Artikel lässt sich
  stattdessen auswählen.

Gebaut ist die Tabelle etwas anders: Statt „Stand“ und „Woher“ gibt es die Spalten „Im Buch“ und „Im Web“.

## Drei Stufen

| Stufe | Danach kannst du | Voraussetzung |
| --- | --- | --- |
| **1. Buchseite** | die Gliederung führen, Kapitel anlegen und den Stand sehen | dein Ja, auch zu den Teständerungen (unten) |
| **2. Buch lesen** | alle vorhandenen Kapitel hintereinander lesen und als Entwurf drucken | Stufe 1, mindestens zwei geschriebene Kapitel |
| **3. Buch ausgeben** | die Reihenfolge mit den genauen Fassungen an Denkgut geben, ohne dass dort jemand abtippt | gebaut; alle Kapitel freigegeben; Denkgut kann Buchtexte setzen |

Nach jeder Stufe entscheidest du, ob die nächste noch nötig ist. Ohne Stufe 3 geht es auch: Jedes Kapitel lässt sich heute schon einzeln
ausgeben, die Reihenfolge trägt dann der Denkgut-Chat in seine Datei ein.

**Nicht geplant:** Umschlag, ISBN, Seitenumbruch, Druckdatei und E-Book (Denkgut); eine zweite Freigabe für das ganze Buch; Teile mit
Unterkapiteln; mehrere Autorinnen; automatische Gliederung durch ein Modell.

## Was bei Denkgut fehlt

Der Buchsatz nimmt bisher nur Fassungen der Website. Bevor ein Buch mit neuen Kapiteln gesetzt werden kann, muss Denkgut Buchtexte
annehmen, „Buch:“ aus der Überschrift nehmen und die Quellen drucken, denn zu einem Buchtext gibt es keine Belegseite im Netz. Das baut der
Denkgut-Chat. Ohne diesen Schritt entsteht kein Buch mit neuen Kapiteln, auch nicht mit allen drei Stufen hier.

## Eine Entscheidung zur Freigabe

Der Freigabeknopf vermerkt immer den Zweck „Veröffentlichung auf denkgut.eu“, auch bei einem Kapitel nur fürs Buch. **Vorschlag für Stufe 1:** Das
bleibt so, und „Buch:“ im Titel hält den Text von der Website fern, wie heute schon. Ein eigener Zweck „nur im Buch“ wäre genauer, ändert aber
Freigabe, Lizenzregel, Paket und Denkgut. Auch Stufe 3 kommt ohne ihn aus: Der Ausgabeknopf ist die Entscheidung, dass gedruckt werden darf.

## Technik

- **Ablage:** eine kleine Datei je Buch unter `einordnung/buecher/<arbeitsbereich>/` neben dem Speicher, geschrieben über `Orders` wie die
  Gegenprüfung; kein Schemaschritt, Eintrag in `data/content_contract.py`. Die Datei hält nur Angaben und Verweise (`uid` des Artikels), nie
  Kapiteltext. Jedes Formular nennt den Stand, den die Seite zeigte; hat sich das Buch inzwischen geändert, wird es abgelehnt.
- **Ein Buch gehört zu einem Arbeitsbereich** und ist, anders als ein Dossier, nur dort zu sehen. Kapitel aus einem anderen Fall kommen erst dazu, wenn ein Buch das braucht.
- **Nicht über „Sammlungen“** (ADR-078), obwohl es dort die Art „Buch“ gibt: Sie nehmen keine Fließtexte an, weil ihr Export zusagt, dass jede
  Passage einzeln geprüft wurde. Sie halten auch nur fertige Fassungen, keine geplanten Kapitel. Sammlungen bleiben, wie sie sind. ADR-078 bekommt
  einen Verweis, `CONTEXT.md` den Begriff „Buchprojekt“, damit es nicht zwei Dinge namens „Buch“ gibt.
- **Gesperrter Wortlaut:** Titel und Notizen gehen durch dieselbe Prüfung wie die Angaben eines Dossiers. Gesperrtes wird
  verdeckt. Die Grenzen sind dieselben: Verglichen wird ab
  20 Zeichen, und nach einer Löschung ist nichts mehr da, womit verglichen werden könnte.
- **Fachlogik** in einem neuen Modul `knowledge/books.py`; die Redaktion zeigt nur an. Der Stand kommt aus `Articles.approval`, den Ausgaben
  und der Gegenprüfung; es gibt keine zweite Regel dafür.
- **Neues Kapitel:** Art `kapitel`, feste Textform (im Editor änderbar), Kurzname und Adresse aus dem Titel ohne „Buch:“. **Nur die Adresse** wird
  vorbelegt. Suchtitel und Kurzbeschreibung trägt die Sitzung oder die Autorin ein; Denkgut verlangt beide. Solange sie fehlen, lässt sich ein
  Kapitel ohne Text auch nicht ausgeben. Nach dem ersten Ablegen bei Denkgut darf die Adresse sich nicht mehr ändern.
- **Nicht als Worte der Autorin speichern:** Die angelegte Fassung nennt das Programm als Hilfsmittel. Sonst hielte das Programm Überschrift und
  Adresse für ihren eigenen Text, und ein Entwurf der Claude-Sitzung mit anderem Titel würde abgelehnt. Dazu gehört ein eigener Test.
- **Stufe 3:** ein Ordner über den vorhandenen Ausgabeweg (Weg 1). Kapitel stehen mit `uid` und Fassung darin, denn `f1`, `f2` kennt nur Denkgut. Die Ausgabe
  ist in der Datei des Buches vermerkt, nicht im Speicher.
- **Länge:** geschätzt aus den Maßen des Buchsatzes. Gekürzt wird über Aufträge an die Claude-Sitzung, nie von selbst.

## Prüfung

- Stufe 1 zählt wegen des gesperrten Wortlauts als **Schutz**: Tests, die vorher rot und nachher grün sind, Bruchproben an jeder neuen
  Schutzbedingung, eine unabhängige Lesung, die ganze Suite auf diesem Mac. Ladezeit an einer Kopie des Bestands, Buch mit sieben
  Kapiteln, am 1.1.2027: Buchseite 1,5 s, Lesen und Druck 1,8 s; zum Vergleich die Artikelliste 1,6 s.
- Mit geändert werden: Nachtrag in ADR-082, `README.md`, der Hinweis „Phase C“ auf der Übersicht, und in `docs/plan.md` die Zeile
  „Druckausgabe und Bücher“ unter „Wartet“.
- Ausprobiert wird an einer Kopie des Bestands. In den echten Bestand kommt das Buch erst mit deinem Ja.
- **Zwei Stellen in bestehenden Tests müssen sich ändern** (T12, Einzelfreigabe):
  1. `tests/test_redaktion_writing.py`, Zeile 248: verlangt „Buchprojekte“ als „Phase C“ ohne Link. Danach nur noch „Wissensbibliothek“ und
     „Organisationen“. Dass „Buchprojekte“ ein Link ist, prüft ein neuer Test. Ein Test ist betroffen.
  2. `tests/test_k3a_text_reuse.py`, Tabelle `ASKS`: nennt jede Seite der Redaktion. Jede neue Buchseite braucht dort eine Zeile, sonst
     scheitert der Test. Nichts wird gelockert. Die Zeilen stehen erst nach dem Entwurf der Seiten fest und werden einzeln gezeigt.

  `INVENTORY` soll unverändert bleiben.
- Kein Hochladen, keine bezahlten Läufe, keine Modellaufrufe.

## Reihenfolge

1. Kapitel 3 schreiben, mit dem, was heute schon geht.
2. Stufe 1, sobald ein zweites Kapitel beginnt. Die Seite wird dann gleich mit der vorhandenen Gliederung gefüllt.
3. Denkgut lernt, Buchtexte zu setzen.
4. Stufen 2 und 3 nur, wenn sie beim Arbeiten fehlen.

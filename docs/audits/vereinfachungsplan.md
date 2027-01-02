# Vereinfachungsplan (Vorschlag)

Stand der ergänzenden Durchsicht mit Codex: 16.12.2026. Entwurf vom 15.12.2026 von Jutta mit Claude
auf Basis von `f3b4ca5`. Grundlage ist der
[Bericht zum Vereinfachungsaudit](vereinfachungsaudit-nach-k3a.md), Auftrag #207.

**Dieser Plan ist ein Vorschlag.** Die Aufnahme des Berichts gibt keine Änderung an Schutzregeln oder
bestehenden Tests frei. Jedes Paket beginnt nach deiner Freigabe. Für bestehende Tests gilt weiterhin T12.
Jede Änderung eines bestehenden Tests braucht deine Zustimmung. Die Kennungen in Klammern verweisen auf die
Befundtabellen im Anhang des Berichts.

## 1. Überblick

Vier Abschnitte. Jeder Schritt nennt seinen Umfang. Bis zum letzten Teil eines Pakets bleiben die jeweils
genannten Lücken offen.

| Nr. | Paket | Wozu | Aufwand | Bestehende Tests ändern? |
|---|---|---|---|---|
| | **A. Zuerst: Lücken mit Folgen nach außen oder für den Bestand** | | | |
| 1 | Anleitungen, die keine Daten kosten | Umzug und Wege aus Störungen richtig beschreiben | M | nein |
| 2 | Gesperrter Wortlaut geht nicht hinaus | das blockierende Leck und seine Verwandten schließen | L | ja, ab Schritt 2b |
| 3 | Eine Störung ist kein Entzug | kein dauerhafter Verlust durch einen technischen Fehler | M | keine gefunden |
| 4 | Testregel und Sicherheitsnetz | jede spätere Änderung billiger machen | M | ja, für das Sicherheitsnetz |
| | **B. Danach: Schutz und Alltag** | | | |
| 5 | Kleine Fehler des Betriebs | zweite Redaktion, `robots.txt`, Verlaufsberechnung | M | keine gefunden |
| 6 | Die Redaktion sagt rechtzeitig das Richtige | Warnungen und Aussagen auf Seiten | M | für einen Punkt ja |
| 7 | Fälle und Verlauf | vier neue Fehler beim Sammeln und Bestätigen | M | ja, ein Test |
| 8 | Verborgen heißt überall verborgen | Titel, Beschriftungen, `--json`, `graph` | L | keine gefunden |
| 9 | Eine Regel für Text neben dem Artikeltext | Titel, Hilfsmittel, Zweck, Beschriftungen | L | ja, einzelne |
| 10 | Freigegebene Pakete und Falltexte | korrigieren, prüfen, „gilt das noch?“ | L | ja, einzelne |
| 11 | Löschen erreicht den Dokumentindex | Text verschwindet auch dort | M | keine gefunden |
| 12 | Der Bestand kann sagen, ob er ganz ist | Integritätsprüfung aller Datenbanken | M | nur für einen Teil |
| 13 | Suche und Abruf sagen, was sie tun | keine stillen Kürzungen, kein Abruf ohne Ende | M | nur für die Vorschau |
| | **C. Vereinfachung und Tempo** | | | |
| 14 | Eine Entscheidung „verborgen“ | dieselbe Regel an einer Stelle | M | keine erwartet |
| 15 | Verbindungen bleiben je Aufruf offen (K3b) | Seiten schneller, ohne eine Prüfung wegzulassen | L | keine gefunden |
| 16 | Übersicht und Prüfliste bei jeder Größe | aus über einer Minute wird voraussichtlich rund eine Sekunde | L | ja, T6. Weitere offen |
| | **D. Eigene Entscheidung** | | | |
| 17 | Sicherung und Wiederherstellung | nach dem Zurückspielen fällt auf, was fehlt | L | ja, ein Eintrag |

Aufwand: S klein, M mittel, L groß. Das sind Einschätzungen, keine Messwerte. „Keine gefunden“ heißt: durch
Suchen und einzelne Versuche keine gefunden, nicht durch einen vollständigen Lauf bewiesen.

**Reihenfolge und Abhängigkeiten.** 1, 2 und 3 brauchen nichts voneinander. 4 muss vor 14, 15 und 16 fertig
sein, weil manche Tests heute auch dann grün bleiben, wenn der geprüfte Code an eine andere Stelle zieht. 3 kommt
vor 8, 11, 12, 14, 15 und 16. 8 kommt vor 10 und 14, 9 vor 10, 15 vor 16. 17 braucht 12 und die Reihenfolge der
Sperrdateien aus 15.

**Listen der betroffenen Stücke.** Wo eine neue Regel heutige Freigaben treffen kann (Pakete 2, 3, 9 und 10), zeigt
vorher ein nur lesendes Skript unter `scripts/`, was betroffen ist. Es ist kein neues Kommando, sonst änderte sich
die Aufzeichnung der Kommandozeile (T12). Die Liste nennt Kennungen und Gründe ohne geschützten Wortlaut.

**Vor größeren Schritten und nach dem letzten Paket.** Die Abfrage bekannter Schwachstellen
(`scripts/check_vulnerabilities.py`) läuft vor Paket 1 und vor jedem größeren Schritt gemäß K4. Nach dem letzten
Paket, das du freigibst, folgt die Abschlussabnahme K4 auf dem MacBook. Dazu gehören die ganze Suite,
`scripts/audit/reproduce.py`, die Zielwerte P1 bis P7 und einige echte Dokumente, die du auswählst.

**C2.4 (lokale KI-Vorschläge).** Die Freigabe ist deine Entscheidung. Meine Empfehlung: frühestens nach den
Paketen 1 bis 3 und 8 bis 12. Die Frage „steht hier gesperrter Wortlaut?“ muss dann auch vor einer Anfrage an ein
Modell gestellt werden; Paket 2 baut sie so, dass das geht. Das Protokoll der Modellaufrufe (Audit II, B-21) ist
der erste Schritt von C2.4 selbst. Auf Abschnitt C muss C2.4 nicht warten.

## 2. Abschnitt A

### Paket 1: Anleitungen, die keine Daten kosten

- **Problem.** Der zweite Umzugsweg in `docs/deployment.md` kopiert nur den öffentlichen Bereich. Arbeitsbereiche,
  Aussagen, Fälle und Sperren fehlen danach, und die Prüfungen melden trotzdem Erfolg (dokument-2, blockierend).
  Weitere Sätze widersprechen dem Code.
- **Inhalt.** Ein Umzugsweg statt zweier. Was bei einer beendeten Schreibstelle zu tun ist (neue-fehler-3). Die
  geprüfte Liste von 34 Stellen (fast alle falsch oder veraltet, wenige nur überflüssig) und die danach gefundenen.
  Die falschen Sätze in `k3a-zurueckgestellt.md`, die Statustabelle der Entscheidungen (ADR-061, ADR-069), der
  Projektstand an einer Stelle. Vier kleine Texte: die Grenze bei Stromausfall auf macOS (datenschicht-3), die
  bisherige Abweichung von ADR-079 in `data/` (pakete-1). Eine dauerhafte Ausnahme braucht eine neue
  Architekturentscheidung. Hinzu kommen der README-Satz zu Kopien für externe KI (regel-verborgen-8) und Hinweise
  auf entfernte Schnittstellen (pakete-9). Ein neuer Test hält Kommandos und Verweise in den Dokumenten wahr.
- **Maße.** Wege für den Umzug: 2 auf 1. Stellen mit dem Projektstand: 7 auf 1. Automatische Prüfung der
  geltenden Dokumente: keine auf eine.
- **Nachweis.** Der neue Text wird einmal an einem erzeugten Bestand mit Arbeitsbereich, öffentlicher Sperre und
  Fall befolgt. Alles kommt an und die Sperre wirkt. Prüffehler durch eine verwaiste Datei und einen fehlenden
  Index unterscheiden. Bei Wiederherstellung den Widerruf einer Recherchefreigabe nachtragen und nachprüfen.

### Paket 2: Gesperrter Wortlaut geht nicht hinaus

Vier Schritte, in dieser Reihenfolge einzeln lieferbar:

- **2a. Zitierte Aussagen.** Den Text der zitierten Aussagen bei Artikel- und Sammlungsfreigabe, vor dem
  Export und nochmals bei der letzten Entscheidung mit den verborgenen Wortlauten vergleichen. Auch prüfen,
  wenn der Artikel selbst nur die Kennung zitiert. Die Teilung folgt in 2d. Bestehende Tests müssen nach
  jetzigem Kenntnisstand nicht geändert werden (neue-fehler-4, blockierend).
- **2b. Satzzeichen am Rand.** Ein gesperrter Satz wird auch erkannt, wenn sein Schlusspunkt fehlt, beim Sperren
  wie beim Löschen (r3-wege-1). Die Mindestlänge von 20 Zeichen wird weiter am ungekürzten Wortlaut gemessen und
  der heutige Vergleich bleibt daneben bestehen; sonst fielen heute geschützte Wortlaute heraus. Erwartungen in
  `tests/test_wording_marks.py` ändern sich (T12). Entfernt werden nur Anführungszeichen und Satzzeichen, nicht
  Zeichen wie § und %.
- **2c. Vergleichen, was die Seite zeigt.** Hervorhebung, Links, unsichtbare Zeichen und zerlegte Umlaute ändern
  das Ergebnis nicht mehr (r2-1). Zwei Teile, einzeln lieferbar: zuerst das Erkennen beim Speichern, Freigeben und
  Exportieren, danach das Löschen. Beim Löschen muss die gefundene Stelle auf den gespeicherten Text zurückgeführt
  werden; das ist der schwierigere Teil. Bis dahin nennt das README die Grenze. Das Verfahren der gespeicherten
  Marken ändert sich; `knowledge migrate` baut sie einmal neu auf. **Geklärt am 17.12.2026:** kein Schemaschritt;
  wie in 2b bekommt das Verfahren der Marken eine neue Nummer, sie werden beim nächsten schreibenden Öffnen neu
  berechnet, bis dahin wird abgelehnt. Nicht mehr zählen sollen Markdown-Auszeichnung (Hervorhebung, Code-Striche,
  Links mit ihrem sichtbaren Text) und zerlegte Umlaute (Unicode NFC); unsichtbare Zeichen und Ligaturen (NFKC)
  bleiben, wie sie sind. Vor dem Umstellen nennt ein nur lesendes Kommando die Artikel, deren Freigabe verfallen
  würde (ohne Wortlaut); die Eigentümerin lässt es selbst auf ihrem Bestand laufen.
- **2d. Dieselbe Frage an den übrigen Stellen.** Beim Teilen und beim Lesen einer Teilung (r3-wege-3), bei
  Kommentaren (r3-wege-6) und, je nach Entscheidung 2, bei Zitaten und Quellenmarken, die eine gesperrte Stelle
  ganz oder teilweise wiederholen (r3-wege-2). Der falsche Satz im Manifest über geteilte Inhalte wird berichtigt
  (r3-wege-4). Bedingungen: Die Frage beim Lesen einer Teilung schreibt nichts in den fremden Arbeitsbereich und
  lehnt ab, wenn die Marken dort unvollständig sind. Bei Zitaten zählt die gleiche oder eine darin enthaltene
  Stelle, nicht jede Überschneidung; liegt eine andere Textfassung vor, wird der Wortlaut verglichen und nichts still
  übergangen. Für vollständig fehlende Marken-Zeilen und noch nicht berechnete Marken getrennte Nachweise
  vorsehen. Der laufende Vergleich erkennt heute nur den zweiten Fall, die vollständige Prüfung beide.
  Bei einem Verbot der Weitergabe auch Fallpaket, Originalkopie und Modellanfrage berücksichtigen. Ist die
  betroffene Stelle dort nicht sicher auszuschließen, muss die Ausgabe unterbleiben (r3-wege-5).

- **Maße.** Stellen, die diese Frage stellen müssen, rufen eine Funktion des Wissensspeichers.
- **Zusagen.** Bestehende Sperren behalten ihren Umfang. Redaktioneller Rückzug ohne künftige
  Wortlautsperre wäre eine eigene Handlung und braucht eine Entscheidung. Freigaben können verfallen.
  Vorab je Sperrgrund und Objekt festhalten, was für Anzeige, Verarbeitung, Teilung, Export und Modell gilt.
- **Nachweis.** Je Variante ein Test, der vorher rot ist, mit dem unveränderten Satz als Gegenprobe. Sperre vor
  dem Schreiben, nach der Freigabe und zwischen Vorabprüfung und Schreiben.

### Paket 3: Eine Störung ist kein Entzug

- **Problem.** Ist der Index des öffentlichen Bereichs beschädigt oder fehlt er, vermerkt schon das Lesen einer
  Aussage einen dauerhaften Entzug, und `knowledge prune --apply` löscht in dieser Zeit Text endgültig
  (neue-fehler-1).
- **Inhalt.**
  1. Große Exporte scheitern nicht mehr an „database is locked“ (neue-fehler-2).
  2. Nur eine feste Liste von Antworten gilt als Entzug. Beschädigte Angaben zum Original, ein fehlender oder leerer
     Index und jeder andere technische Fehler heißen „zurzeit nicht prüfbar“.
  3. Ein fehlender Treffer ist für sich kein Entzugsbeleg. Laufende Löschungen, neu angelegte leere Indizes und
     gleichzeitig fehlende Dateien berücksichtigen. Ohne positiven Nachweis eines Entzugs oder einer Löschung
     bleibt der Beleg vorläufig verborgen. Der nächste erfolgreiche Abgleich entscheidet erneut.
  4. Ein Beleg, der erst „geändert“ und dann nachweislich entzogen wurde, wird verborgen (regel-verborgen-1).
     Den früheren Vermerk erhalten. Vorab die Speicherung klären, weil `invalidations` bisher nur einen Grund
     je Beleg erlaubt.
     *Geklärt am 17.12.2026:* ohne neue Schemaversion. Lesen und letzte Prüfung fragen auch die Originale
     geänderter Belege; ist eines entzogen oder nicht prüfbar, ist das Zitat verborgen, solange das so ist. Es wird
     nichts zusätzlich gespeichert, der Vermerk „geändert“ bleibt unverändert.
  5. Die letzte Prüfung vor einer Freigabe liest frisch (wert-speicher-1). Sie fragt nach denselben Belegen wie der
     Abgleich beim Lesen, auch nach ersetzten, widersprechenden und geänderten; sonst bliebe für sie die Lücke offen.
     Diese gemeinsame Auswahl ist noch nicht erprobt.
  6. Ein beim Lesen gefundener Entzug nennt das System als Finder, nicht die lesende Person.
  7. Eine Liste nennt Belege, die als entzogen vermerkt sind, obwohl ihr Original heute erlaubt ist. Sie stellt
     nichts von selbst wieder her.
- **Maße.** Letzte Prüfung nach einem Entzug: gemessen von rund 5,5 s auf 0,01 s.
- **Nachweis.** Rote Tests für jeden der nachgestellten Störfälle, darunter der neu angelegte Index; erst danach
  wird Punkt 4 gebaut, weil er etwas Dauerhaftes festhält.

### Paket 4: Testregel und Sicherheitsnetz

- **Problem.** T12 steht nur in einem Auftrag, nicht im Repository. Jeder Schritt durchläuft dasselbe schwere
  Verfahren; die drei Läufe auf GitHub kosten zusammen 118 Rechenminuten. Einzelne Tests bleiben grün, obwohl sie
  nichts mehr prüfen, sobald Code umzieht.
- **Inhalt.** Der Regeltext aus Abschnitt 6, wenn du ihn annimmst. Zeitgrenzen und Zusammenfassungen der drei
  GitHub-Abläufe. Gegenproben für die Tests, die beweisen sollen, dass etwas nicht gelesen wird. Die zwei
  übersprungenen T6-Nachweise werden aufgeteilt. Paket 4 übernimmt den Filter `stand` auf `/quellen`.
  Der Nachweis für `/pruefungen` gehört zu 16 und ist keine Voraussetzung für den Abschluss von 4.
  Netzsperre und Zeitgrenzen für Tests, Testschritt und Job gemäß K4. Jeder Kindprozess erhält eine eigene
  Zeitgrenze. Vor der Übernahme einmal die ganze Suite ausführen.
- **Tests (T12).** Getrennte Anträge vor jeder Änderung. Die Liste hier ist keine Freigabe. Für
  `tests/conftest.py` die vier gemessenen langsamen Dateien namentlich und mit Zahl der künftig in der schnellen
  Stufe entfallenden Fälle vorlegen. Dazu das Suchwort `4711` in `tests/test_k1_model_ways.py`, ein eindeutiges
  Ergebnis je Variante in `tests/test_k3a_share_marks.py`, ein gemeldeter Fehler statt geänderter Dateirechte in
  `tests/test_protection.py` und der Filtertest in `tests/test_k3a_redaktion.py`. Für `tests/test_k3a_pattern_runtime.py`
  und `tests/test_k3a_markdown_blocks.py` kann CPU-Zeit die Messung ergänzen. Für P7 bleibt die verstrichene
  Zeit auf dem Zielgerät maßgeblich.
- **Maße.** Fassungen von T12 im Repository: 0 auf 1. Fünf Schritte kosten gebündelt 118 statt 590 Rechenminuten
  (gerechnet, wenn der erste Lauf besteht).

## 3. Abschnitt B

**Für die Pakete 5 bis 13 gilt gemeinsam.** Sie schließen Lücken und vereinfachen wenig. Die acht Maße ändern sich
nur, wo es dasteht. Keine Zusage wird schwächer; wo künftig etwas abgelehnt oder verborgen wird, ist es strenger als
heute. Nachweis: je Punkt ein Test, der vorher rot und danach grün ist, dazu die ganze Suite. Bei Schutzregeln wird
jede neue Bedingung einmal absichtlich gebrochen, und ein Test muss das melden. Die berührten Zusagen stehen je Paket
in Klammern mit ihrem Abschnitt im [Verzeichnis](vereinfachungsaudit-zusagen.md).

### Paket 5: Kleine Fehler des Betriebs

Eine zweite Redaktion im selben Browser sperrt die erste nicht mehr aus (abdeckung-1). Regeln in `robots.txt` mit
Umlauten und Leerzeichen gelten (abdeckung-2). Eine Zeile mit vielen Leerzeichen hält die Verlaufsberechnung nicht
mehr auf (abdeckung-3). `exporte/` wird von Git ignoriert (-4). Fremde Zeichen im Formularschlüssel führen zur
Ablehnung statt zum Serverfehler (-5). Jede Antwort der Redaktion trägt die Schutzangaben für den Browser, auch
Fehlerseiten, und ein Text in der Adresse (`?ok=`) erscheint nicht mehr als Meldung des Programms (Audit II,
B-26). Umlaute auf der Seite „Original“ stimmen (-6). Komprimierte Antworten werden
abgelehnt statt gespeichert (-9). Ein neu angelegter Ordner des Bestands ist nur für dich lesbar; ein bestehender
wird nicht verändert (-11). Grenzen der Formulare passen zu langen Artikeln (r2-3).
Das Nachschlagen nach einer Kennung nutzt den Schlüssel, statt die ganze Tabelle zu lesen (wert-listen-3):
`documents status` bei 100.000 Dokumenten gemessen 19,6 auf 2,4 Minuten. (Zusagen: README.)

Später: Protokolleinstellung (-7), Uhrzeiten in Ortszeit (-8), große HTML-Tabellen (-10).

### Paket 6: Die Redaktion sagt rechtzeitig das Richtige

- **Auf der veröffentlichten Seite:** „als Datei aufgenommen“ statt „abgerufen“ bei hochgeladenen Dateien
  (r3-alltag-8); „Hilfsmittel“ lässt sich leeren und einzeln ändern (-4). Bedingung: „nicht angegeben“ und „leer“
  werden unterschieden, sonst verlöre ein Speichern über die Kommandozeile den Eintrag und die Freigabe.
- **Vor dem Schaden:** Hinweis beim zweiten Hochladen derselben Datei, gesucht nur im eigenen und im öffentlichen
  Bereich (-1); Warnung, dass eine korrigierte Fassung
  die alte Aussage sofort ersetzt (-2); „Weitergabe“ stimmt bei internen Dokumenten, mit Hinweis vor der Freigabe
  (-7). Beim Sperren zeigen, welche Wege tatsächlich gesperrt sind und welche offen bleiben (r3-wege-5).
  Ein Hinweis allein erfüllt kein Weitergabeverbot.
- **Beim Prüfen:** Geteilte Aussagen stehen auf der Prüfseite der Passage, frisch gelesen und nur solange die
  Teilung gilt (-5).
- **Wege statt Sackgassen:** Der Artikel lässt sich nach einer Sperre wieder öffnen (-3); ein Zitat mit
  Tippfehler lässt sich ersetzen (-6). Dazu die kleineren Punkte -9 bis -12. Nur der gezeigte Titel in der
  Artikelliste (-10) ändert einen bestehenden Test.
- **Nachweis.** Je Punkt ein neuer Test; der Rundgang durch den Arbeitstag wird wiederholt. (Zusagen: Wissensschicht,
  README.)

### Paket 7: Fälle und Verlauf

Vier Fehler aus der letzten Suchrunde. Die Sammelbestätigung wurde am 16.12. unabhängig nachgestellt.
Für die drei übrigen Fälle ist die Gegenprüfung der erste Schritt.

1. Beim erneuten Sammeln wird eine neuere Fassung gespeichert, der Fall bleibt ohne Hinweis auf der alten
   (r4-faelle-1).
2. `case confirm --role source` bestätigt auch, was du abgelehnt hast (r4-faelle-2).
3. Kommt eine frühere Fassung hinzu, werden unveränderte Verlaufsbelege dauerhaft ungültig (r4-faelle-3; ändert
   einen bestehenden Test). Verglichen wird künftig die Prüfsumme der Vorfassung statt ihrer Nummer im Fall.
4. Ein gesperrtes Dokument bricht den ganzen Sammellauf ab (r4-faelle-4). Künftig wird nur dieses Dokument abgelehnt
   und genannt.

(Zusagen: Wissensschicht, README.)

### Paket 8: Verborgen heißt überall verborgen

Quellenangabe, Titel, Beschriftung und Kennung verborgener Aussagen und Dokumente und die Einzelheiten ihrer
Prüfungen verschwinden aus `--json`, der Fallseite, den Auswahllisten, `case show`, `documents status --json` und den
Kommandos von `graph`; `scripts/text_reuse.py` fragt Sperren ab, liest weiter das genannte Dokument und meldet weiter,
wenn ein PDF kaum Text enthält (aenderung-a-1, veroeffentlichen-1, regel-verborgen-2, einstieg-abruf-1,
r3-reste-4, neue-fehler-6). Ein Test mit einem Markierungswort je Feld findet künftig eine vergessene Stelle.
In einem zweiten Teil folgen die Ausgaben zu Abdeckung, Projekten und Anhörungen: Sie rechnen wie heute und verbergen
nur die fertigen Zeilen, damit keine Zahl sich ändert; `case order` lehnt ab. Ob dabei bestehende Tests betroffen sind,
zeigt erst ein Lauf.
**Maße:** Kommandos von `graph` ohne Sperrfrage: 3 auf 0. **Grenze:** Aus dem Entitätsspeicher gelöscht wird dabei
nichts; das steht dann im Handbuch. **Nachweis:** Das Markierungswort ist sichtbar, solange nichts verborgen ist, und
verschwindet danach; Seiten ohne Verborgenes bleiben Byte für Byte gleich. (Zusagen: ADR-079, Wissensschicht.)

### Paket 9: Eine Regel für Text neben dem Artikeltext

Zuerst ein Test mit feindlichem Inhalt für Artikel, Sammlung, Vorschau und Paket. Dann ein Kommando, das Beschriftung
und Notiz eines Dokuments im Fall, Titel und Frage des Falls sowie Text und Notiz einer festgehaltenen Suche korrigiert;
ohne dieses Kommando gäbe es nach den neuen Regeln der Pakete 9 und 10 keinen Ausweg. Es hält die Löschsperre
von der Prüfung bis zum Speichern und vermerkt, dass eine Person den Namen eingegeben hat, damit er nicht als Angabe
der Quelle gilt. Nummern bleiben erhalten. Frühere Freigaben belegen nur den damaligen Stand.
Danach gilt für Titel, Hilfsmittel, Zweck, Empfänger und Beschriftungen dieselbe Prüfung auf verborgenen
Wortlaut, und `[[` wird dort und in Links abgelehnt, auch mit unsichtbaren Zeichen dazwischen (regel-marken-1 bis
-5). Aus zwei Ausgabefunktionen für formatierten Text wird eine. Beschriftungen, die in gespeicherten
Verlaufsbelegen stehen, werden neutral ausgegeben statt abgelehnt.

Als eigener, letzter Schritt nach Entscheidung 7: Steht in einer Quellenmarke ein angezeigter Text in
Anführungszeichen, muss er Teil des in derselben Marke geprüften Zitats sein; sonst wird die Marke abgelehnt, auch wenn
sie gar kein Zitat enthält. Das gilt im Artikel und im Fallbericht. Ältere Meldungen nennen die Stelle statt des
Wortlauts (regel-marken-7).

**Nachweis:** gesperrter Wortlaut in jedem Feld einzeln; jeder Weg hinaus lehnt ab und schreibt nichts; ohne
Verborgenes bleibt die Ausgabe gleich. **Tests (T12):** ein Eintrag in `tests/cli_contract.json`; ein Eintrag einer
Ausgangslage zu Links, der sechs Testfunktionen in `tests/test_k3a_source_marks.py` mit je einem Fall betrifft und
deren Nachweis auf anderem Weg erhalten bleiben muss. (Zusagen: Wissensschicht, Abnahmen.)

### Paket 10: Freigegebene Pakete und Falltexte

Freie Texte eines Falls werden wie Artikelfelder geprüft (veroeffentlichen-3). Neue wörtliche Aussagen nennen nur
Quellenangaben aus den Metadaten oder dem Dateinamen (veroeffentlichen-2). Freigegebene Pakete erscheinen mit
Empfänger und Stand und werden als betroffen gemeldet (veroeffentlichen-4; eine nachträglich veränderte Datei wird
weiter nicht erkannt). Ein verschobener Ordner ist ein eigener Zustand, nicht „betroffen“, auch bei Artikeln (B-12).
**Maße:** Wege zu Dritten, die ihre freien Felder prüfen: 0 auf 5 von 5, zusammen mit Paket 9. **Nachweis:**
wie Paket 9. Nach einer Korrektur bleiben frühere Nummern und Nachweise nachvollziehbar. Eine geänderte
Ausgabe braucht ihre eigene Prüfung und Freigabe. (Zusagen: ADR-045, ADR-079, Abnahmen.) **Tests (T12):** zwei
Erwartungen, je eine in `tests/test_redaktion_writing.py` und `tests/test_redaktion_library.py` (der Quellenhinweis
nennt den Dateinamen statt der getippten Bezeichnung oder des getippten Titels), und ein neuer Eintrag in
`tests/cli_contract.json` (`knowledge claim typed-sources`); alle drei am 19.12.2026 freigegeben.

### Paket 11: Löschen erreicht den Dokumentindex

Beim Löschen einer Textfassung mit `knowledge block text_version … --delete` werden betroffene Abschnitte
und Vektoren des Dokumentindexes entfernt. Die Verarbeitung legt sie nicht neu an
(regel-loeschen-1). Reste einer öffentlichen Löschung in einem Arbeitsbereich werden gefunden und entfernt, auch
ohne Wissensdatenbank dort (neue-fehler-5). Ordner eines neuen Originals werden gegen Stromausfall gesichert
(datenschicht-1). Das Löschen fragt die öffentliche Datenbank einmal statt je Textfassung; das Aufräumen eines
Originals fragt nur dessen Textfassungen (wert-listen-10).

**Bedingung:** Vorher wird mit Dokumenten üblicher Länge gemessen, wie lange das Leeren Suche und Abruf aufhält.
Geschätzt sind es bei großen Beständen mehrere zehn Sekunden, andere Programme warten nur fünf. Ist es zu lang, gilt
der benannte Ersatzweg (sicheres Löschen des Suchindex Zeile für Zeile). **Bleibt liegen, ohne gezeigt zu werden:**
Einträge im Entitätsspeicher, ältere Berichte und Analysedateien. Beim Löschen eines Originalabrufs die
weiterhin erlaubten tragenden Kopien je Bereich berücksichtigen (ADR-080).
**Nachweis.** Textfassung und Originalabruf getrennt testen, jeweils öffentlich und im Arbeitsbereich, mit und
ohne weitere tragende Kopie. Wo bereinigt werden muss, darf auch nach Neuaufbau kein Markierungswort auftauchen.
Ein Abbruch wird gemeldet und zu Ende geführt. Alle K2-Tests laufen (ADR-080).

### Paket 12: Der Bestand kann sagen, ob er ganz ist

`verify` prüft alle sechs Arten von Datenbanken auf Schäden, nennt die Datei und bricht nicht mehr selbst ab
(regel-loeschen-4). Es vergleicht alle Schutzauslöser statt 38 (wert-speicher-5) und stellt nach einem beendeten
Programm den letzten gespeicherten Stand wieder her (neue-fehler-3). Dieselbe Prüfung läuft vor jedem Export an
Dritte, nicht beim Start. Du lässt sie einmal auf Kopien deiner echten Arbeitsbereiche laufen, bevor der Wortlaut
der Meldungen feststeht; weicht dort eine Tabelle im Wortlaut ab, wird vorher entschieden, ob das harmlos ist.

Vorab für Erlaubnisse, Freigaben und Teilungen die Folgen widersprüchlicher Lesungen und den Bedarf einer
Gegenlesung beurteilen. Auch vollständig fehlende Wortlautmarken bei der Prüfung der Inhalte berücksichtigen.
Ein unterbrochener Schreibvorgang wird als solcher gemeldet, nie als Schaden. Wiederhergestellt wird nur, wenn kein
anderes Programm schreibt. Kann die SQLite-Version den Suchindex nicht prüfen, steht das in der Ausgabe. Repariert wird
eine beschädigte Datenbank nicht; der Weg bleibt die letzte vollständige Sicherung. **Maße:** Datenbanken mit
Integritätsprüfung: 0 auf 6. **Nachweis:** Jeder eingebaute Schaden nennt die Datei; kein Fehlalarm auf Beständen aller
früheren Versionen. **Tests (T12), nur für den vollständigen Vergleich:** `tests/test_k3a_text_failures.py` (855 bis
858), eine Zahl in `tests/test_ways_out.py`, ein Eintrag in `tests/test_k2_regressions.py` (130 bis 132). (Zusagen:
ADR-079, ADR-080.)

### Paket 13: Suche und Abruf sagen, was sie tun

Die Aussagensuche verliert keine Treffer mehr still. Sind nicht alle Kandidaten geprüft, steht dort immer derselbe
Satz, gleich ob mehr als 200 passen oder die Suche früher endete; sonst ließe sich auf verborgene Aussagen schließen
(wert-listen-1). Die Quellensuche liest nur noch die Zeilen ihrer Treffer (wert-listen-9); sie wächst weiter mit dem
Bestand, und der Gewinn wird erst gemessen. `/themen` zählt nur, was gezeigt werden darf (-2). Der Abruf bei NeuRIS endet nach einer Seitengrenze und sagt es
(einstieg-abruf-3). `--match-only` geht nicht ins Netz. Die Vorschau überschreibt keine fremden Dateien
(datenschicht-2; Zahlen in `tests/test_ways_out.py`, T12). **Nachweis:** Unter 200 Kandidaten gleiche Treffer wie heute; jeder Abruf endet auch bei einer
Fehlantwort der Gegenstelle. (Zusagen: README, ADR-079.)

## 4. Abschnitt C

### Paket 14: Eine Entscheidung „verborgen“

Der eigentliche Vereinfachungskern mit dem besten Verhältnis von Nutzen zu Aufwand.

- **Maße.** Bedingungen, die einen Beleg verbergen: 2 Ketten auf 1. Ausgeschriebene Fassungen der Regel für eine
  Aussage: 6 auf 1. Eigene Schleifen über gespeicherte Kopien: 4 auf 2; die zwei bleiben absichtlich. Ein neuer
  Sperrgrund: bis zu sieben Funktionen auf etwa eine.
- **Voraussetzung.** Pakete 3, 4 und 8.
- **Nachweis.** Die alte Regel bleibt als Vergleich in einem Test über 1.296 Kombinationen stehen.

### Paket 15: Verbindungen bleiben je Aufruf offen (K3b)

- **Problem.** Seiten sind vor allem langsam, weil sie Datenbanken tausendfach öffnen, nicht weil sie zu viel
  prüfen. Eine Artikelseite mit 30 zitierten Aussagen öffnete im Versuch 5.149 Verbindungen.
- **Inhalt.** Ein Aufruf hält je Datei eine Verbindung. **Jede** Erlaubnis, Sperre, Schutzstufe und Teilung wird
  weiter bei jeder Frage neu gelesen; nichts überdauert den Aufruf, und keine Lesetransaktion bleibt offen. Dazu
  eine schriftliche Reihenfolge der Sperrdateien. Braucht eine kurze Architekturentscheidung.
- **Maße.** Der Planentwurf nennt für einen kleinen Bestand 5,8 s auf 2,4 s mit öffentlichem Bereich und
  3,4 s auf 0,15 s ohne. Der Bericht nennt für die zweite Variante 5,5 s auf 0,3 s. Die Versuchsbedingungen
  sind vor dem Vergleich zu klären. Beide Varianten mit gleicher Artikellänge und Belegzahl erneut messen.
  Der Rest hängt an der Verbindung für die Sperren, die zum Paket gehört; ihr Gewinn ist nicht gemessen.
- **Nachweis.** Eine Sperre, die zwischen zwei Fragen desselben Aufrufs gesetzt wird, gilt für die zweite. Ein
  zweiter Prozess kann nach jeder Seite sofort schreiben. Die Dauer der Schreibsperren wird vorher und nachher
  gemessen (Audit II, B-09).

### Paket 16: Übersicht und Prüfliste bei jeder Größe

- **Inhalt.** Oberhalb von 1.000 Aussagen kommt die Auswahl aus gespeicherten Daten, und jede gezeigte Zeile wird
  frisch geprüft. Darunter bleibt alles wie heute. Die Artikel auf beiden Seiten werden geblättert;
  die Themenseite
  ebenso (heute 93 Sekunden bei 2.000 Aussagen). „Geteilt“ und „Sammlungen“ lesen nicht mehr bei jedem Aufruf die
  Texte aller Artikel. Ob dafür bestehende Tests zu ändern sind, ist noch nicht geprüft. Ein Helfer
  fürs Blättern statt vier Fassungen. Erster Schritt vor dem Umbau ist der T6-Nachweis für `/pruefungen`
  in `tests/test_k3a_redaktion.py` (T12). Pro Liste vorher klären, wann eine gesperrte Zeile entfällt und
  wann ein Platz ohne Wortlaut erhalten bleibt. Beide T6-Platzhalter brauchen ausführbare Tests.
- **Maße.** Aussagenteil der Prüfliste bei 100.000: von heute gemessen rund 76 s auf rund 0,5 s im Prototyp, ohne
  Aufbau der Seite.
- **Preis.** Die Regel „wartet auf eine Person“ steht dann an zwei Stellen, die ein Vergleichstest zusammenhält.
  Endet eine Quellenerlaubnis außerhalb des Arbeitsbereichs oder ist ein Original gerade nicht lesbar, kann eine
  Aussage bis zur nächsten vollen Prüfung in der Liste fehlen, auch eine wörtliche, die noch niemand bestätigt hat.
  Verwendbar ist sie in der Zeit nicht.
- **Bedingungen.** Ohne Einzelprüfung gilt eine unentschiedene wörtliche Aussage nur dann als erledigt, wenn sie genau
  einen Beleg hat. Die volle Prüfung merkt sich, was nicht prüfbar war, und die Liste nennt es; die Seite zeigt das
  Datum der letzten vollen Prüfung und meldet klar, wenn offene Fälle fehlen können. Bei 999, 1.000, 1.001 und
  100.000 Aussagen die Zeit für die vollständige Seite messen und offene Fälle mit der vollständigen Referenzliste
  vergleichen. Fehlende Fälle erfordern die ausdrückliche Entscheidung 11 vor der Umstellung.

## 5. Abschnitt D und was nicht in diesen Plan gehört

### Paket 17: Sicherung und Wiederherstellung

Nach dem Zurückspielen einer Sicherung können Sperren, beendete Teilungen, Löschungen und widerrufene
Freigaben einschließlich Recherchefreigaben fehlen (regel-loeschen-3). Den aktuellen Nachweis getrennt
vom zurückspielbaren Bestand schützen (ADR-061). Nur zulässige Kennungen und Prüfsummen speichern.
Ein alter Stand derselben Liste in der Sicherung genügt nicht.

Vor dem Zurückspielen alle laufenden Prozesse beenden. Ist der aktuelle Nachweis nicht verfügbar, veraltet
oder noch nicht abgeglichen, bleiben betroffene Inhalte gesperrt. Nur die für Diagnose und Abgleich nötigen
Einzelaktionen zulassen. Das betrifft auch die Originalkommandos. Insbesondere bleiben `originals show` und
beide Arten von `originals export` bis zur Klärung ausgeschlossen. `originals verify --repair` erneuert die
Löschkennung. Das stellt keinen Widerruf wieder her.

**Bis dahin** die genannten Änderungen geschützt mit Datum, Bereich und zulässiger Kennung außerhalb des
Bestands festhalten. Frühere Ereignisse ohne Nachweis lassen sich nicht daraus ableiten. Ungeklärte Inhalte
bis zur Klärung zurückhalten. **Nachweis.** Sichern, dann sperren, löschen, eine Teilung beenden und eine
Recherchefreigabe widerrufen. Den älteren Stand zurückspielen. Mit aktuellem, fehlendem und ebenfalls
zurückgespieltem Nachweis testen. Weder Recherche noch Export dürfen frühere Rechte wieder gewähren.
**Tests (T12).** Ein Eintrag in `tests/test_ways_out.py`. Die Liste für die Verweigerung ist offen.
(Zusagen: ADR-061, ADR-080.)

### Nach Paket 16 neu messen

- **Wortsuche ohne gespeicherten Aussagenindex** (wert-listen-7). Spart rund 200 Zeilen und eine zweite Kopie der
  Aussagen, ändert aber rund zehn Testdateien. Erst mit echten Texten messen.
- **Redaktion antwortet, während eine Seite rechnet** (einstieg-redaktion-5). Lohnt nur, wenn dann noch Seiten
  langsam sind.

### Nebenbei, wenn dieselbe Datei ohnehin geändert wird

Deutsche Meldungen und eine Tabelle der Rückgabewerte; Rohzustände auf der Übersicht und die drei Anzeigebefunde
aus K3a; kleine Doppelungen. **Tests (T12):** Einige Tests halten englische Sätze fest, mindestens in
`tests/test_redaktion.py` (122), `tests/test_redaktion_writing.py` (180) und `tests/test_k3a_long_marks.py` (286 bis
306). Diese Sätze ändern sich erst nach deiner Zustimmung zu einer Liste. Vor dem nächsten Schemaschritt, welcher es auch ist: Beispielbestände und ein
Verfahren, bei dem ein neuer Schritt die Tests der alten nicht mehr ändert (aenderung-a-3).

### Produktschritte außerhalb dieses Plans

- **Zweite Exportstufe** „automatisch geprüft, nicht redaktionell geprüft“: nach den Paketen 9 und 10, weil sie
  auf deren Prüfungen baut. Sie braucht eine Ergänzung von ADR-068. Empfehlung für den Anfang: Tatsachenpassagen
  ohne zitierte Aussage ablehnen, die Stufen in einer Sammlung nicht mischen.
- **Quellenbewertung (Q1)**: mit dem nächsten Schemaschritt, nach den Rechercheschritten R1 bis R4.
- **Texte in der Redaktion bequem ändern**: ersetzt durch die Artikelseite nach ADR-082 (Entscheidungen vom 22. und
  28.12.2026, [Plan für den Editor](../archive/2026-12-plan/plan-bis-2026-12-31.md#plan-für-den-editor)). Früherer Plan, nicht mehr gültig (Entscheidungen A bis E, angenommen am 19.12.2026): kein grafischer
  Editor, sondern acht eigene Editorschritte 0 bis 7. Markdown bleibt der einzige gespeicherte Text, jede Änderung
  geht über `Articles.save`. Reihenfolge: Pakete 9 bis 13 und Aufräumpaket, dann Editorschritte 0 bis 3 und 7
  (HTMX, Absatz ändern, Absatz und Abschnitt einfügen und Absatz löschen, Kennzeichnung per Auswahl, neuer Artikel
  mit Gerüst), dann Pakete 14 und 15, dann Editorschritte 4 bis 6 (Probe-Prüfen und Vorschau, Aussagen einfügen,
  Zitat aus dem Original). Listenpunkte und Tabellenzeilen erst bei Bedarf, vorerst kein neues Kommando. Jeder
  Schritt beginnt erst mit deiner Freigabe.

### Bewusst nicht

- **`knowledge/store.py` zerlegen.** Es verschiebt Zeilen und entfernt keine. Von 82 früheren Commits an der Datei
  hätte es einen erspart.
- **Ein Modul „Tor“ oder eine Tabelle aller Gründe.** Mehr bewegter Schutzcode, keine Zeile weniger.
- **Prüfergebnisse innerhalb eines Aufrufs merken.** Es würde die Zusage schwächen, dass jede letzte Prüfung neu
  liest, und die Zeit geht ohnehin ins Öffnen.
- **Ein Programm, das entscheidet, ob eine Teständerung harmlos ist.** Im Versuch hielt es fünf Ergänzungen, die
  Tests abschalten oder abschalten können, für unverändert.
- **Journal-Modus wechseln.** Gelöschter Wortlaut könnte in einer zweiten Datei stehen bleiben.

## 6. Vorschlag: Regel für bestehende Tests und für den Nachweis

Der Text käme nach `AGENTS.md`, Abschnitt „Testing“, sobald du ihn annimmst. Im Korrekturplan würden dazu die
Grundsätze 0.1 und 0.3, die Reihenfolge „je ein Pull Request“ und Abschnitt 5.1 angepasst. Er ist englisch, wie die
Datei.

> **Existing tests (T12).** No existing test is changed without the owner's approval, and no test is loosened.
> *Existing* means on `main` before the branch. *Changed* means that anything the test reaches is different: its
> body, parameters, marks, skips, limits, fixtures, helpers, recorded files or the pytest settings. Deleting is
> changing. Adding something that acts on existing tests also needs approval. A new test that leaves existing
> tests unaffected is free. A new slow file may be added to `HEAVY` without approval. Moving an existing file
> to `HEAVY` needs approval and a count of the tests removed from the quick stage.
> Only the owner's own words are an approval. Ask by cause: what the test promised, what it promises
> afterwards, why, and how many tests it reaches. For pure moves one approval covers the whole list. Numbers in
> `INVENTORY` and entries of `tests/cli_contract.json` are asked for one by one; a changed number names every call that
> came, went or moved. Race, revocation and abort tests and `test_k2_*.py` stay unchanged; whoever needs an exception
> asks before starting.
>
> **Proof per kind of change.** The effect decides, not the file; in doubt the stricter kind applies. An independent
> reader confirms the kind.
>
> | Kind | What it is | Proof |
> |---|---|---|
> | Text | Markdown, except `AGENTS.md`, the ADR status table and the rules of the correction plan | one independent reading |
> | Restructuring | same behaviour, other shape or place | reading; whole suite locally; the old path kept as reference, or a test that pins the old behaviour and fails on a deliberate break |
> | Behaviour | something a person or a command gets changes | reading; whole suite locally; a test that was red before and is green after |
> | Protection | can alter who may see, use, keep, share, release, send or delete something, or what is proved about it | as above; each new or changed deciding condition is broken once in a copy and a test must fail |
>
> In addition, follow any changed move or recovery instructions on a synthetic store and check its contents
> and restrictions. Keep K4 §5.3, including dependency checks before major steps and time limits for child
> processes, test steps and jobs. Code that writes or locks is ended before and after each commit while a second process writes.
> A schema step migrates every accepted earlier version. Code whose reading grows with the holdings gets its query plan
> and one measurement at 100,000 documents, before and after.
>
> *Whole suite* means: with the documents group, `OI_DOCLING_ARTIFACTS` and a second file system
> (`OI_TEST_OTHER_FS`), on the final state of the step; name every skipped test.
>
> **Acceptance.** Compare the collected, passed and skipped test ids with those of the base. Several steps may share
> one pull request and one acceptance with the three paid runs, all on the same tree. A later push voids them, unless
> it changes only files of kind Text. If a run of a bundle fails, the faulty step is fixed or taken out and all three
> runs are repeated. Nobody merges without the owner's explicit release. Merge only if the branch contains the tip of
> `main`. After each merge run CI on `main` as required by K4 and compare its tree with the accepted one.
> If they differ, run the whole suite on `main`.

**Was sich gegenüber heute lockert.** Reine Textänderungen brauchen keinen eigenen Testlauf. Geänderte
Betriebsanleitungen werden praktisch geprüft. Das absichtliche Brechen von
Bedingungen ist nur noch bei Schutzänderungen Pflicht. Mehrere Schritte dürfen sich einen Pull Request und eine Abnahme
teilen. Reine Verschiebungen werden als Liste begründet statt einzeln, und mit deiner Zustimmung darf auch ein Test
entfallen, was der Korrekturplan heute ganz ausschließt. Messwerte vorher und nachher sind nur noch dort Pflicht, wo
die Lesekosten mit dem Bestand wachsen. Für Wettlauf-, Widerrufs-, Abbruch- und K2-Tests gilt weiter „unverändert“;
neu ist nur, dass der Weg zu einer Ausnahme aufgeschrieben ist.

## 7. Deine Entscheidungen

Nötig sind zuerst 1 bis 4 und 8. Die übrigen fallen mit ihrem Paket an.

**Angenommen am 17.12.2026:** 1, 2, 3, 4 und 8, jeweils mit der Empfehlung in dieser Tabelle. Nach Nummer 4 braucht jede
Änderung an einem bestehenden Test weiter eine eigene Zustimmung.

**Zu Nummer 2 ergänzt am 17.12.2026:** Die Weitergabe des ganzen Dokuments (Fallpakete, Kopien für Dritte,
Anfragen an Modelle außerhalb dieses Rechners) verbieten Sperren einer Aussage oder eines Zitats aus den Gründen
„Rechtliche Anforderung“, „Berechtigung entzogen“, „Quellbedingungen geändert“ und „Quelle zurückgezogen“.
Datenschutz, Sonstiger Grund und Redaktioneller Rückzug behalten ihren Umfang: nur die gesperrte Stelle.

**Nummer 5 angenommen am 17.12.2026**, mit der Empfehlung. Einzelheiten am 18.12.2026: Der Grund für das Beenden
einer Ersetzung kommt aus einer festen Liste („Korrektur irrtümlich angelegt“, „Falsche Aussage als ersetzt
angegeben“, „Korrektur verworfen, die frühere Fassung gilt“, „Neue Aussage ist eigenständig, keine Korrektur“), kein
freier Text. Ist die alte Aussage gesperrt, gelöscht oder ihr Text verborgen, lässt sich die Ersetzung nicht beenden;
eine gesperrte oder gelöschte neue Fassung hindert es nicht. Gebaut in Paket 6 (Schemaversion 18).

**Nummer 6 angenommen am 18.12.2026**, mit der Empfehlung: Titel, Beschriftungen, Notizen, Quellennamen und Kennungen
gesperrter oder verborgener Dokumente und Aussagen, auch Anfänge ihrer Prüfsumme und Dateinamen, und die Einzelheiten
ihrer Prüfungen verschwinden aus jeder Ansicht und Ausgabe; gespeichert bleiben sie, und aus dem Entitätsspeicher wird
nichts gelöscht. Einzelheiten am selben Tag: Eine Ablehnung oder Problemmeldung nennt ein gesperrtes Original nie
mit seiner Prüfsumme, sondern mit dem, womit man handeln kann (S1 oder T1, Nummer des Falldokuments, der Aussage oder
der Textfassung), oder nur „ein Original“; ein Sammellauf sagt nur, dass ein gefundenes Dokument hier gesperrt ist.
`case project` lehnt eine Entscheidung über eine Gruppe auf einem verborgenen Original ab, `graph import` ein
gesperrtes Original, und `graph show` antwortet auf eine Suche, deren Treffer alle auf gesperrten Originalen
beruhen, genau wie auf eine Suche ohne Treffer; ebenso auf einen Namen, den nur ein gesperrtes Original nennt. Das
Löschen der Bezeichnungen von Verlaufsbezügen aus dem Speicher kommt in das Aufräumpaket. Die Bestandslisten
`originals list`, `show` und `legacy-list` zeigen von einem gesperrten Original keine Namen (Dateiname, Titel,
Adressen und die Metadaten, die es benennen oder beschreiben); von seinen Metadaten bleiben nur die Regeln, und ein
Verbot der Weitergabe als Ganzes (`full_text_ban`) steht dort nur als „gilt“, ohne Quelle und Grund. Ebenfalls am
18.12.2026 entschieden: Diese Bestandslisten für die Betreiberin (`originals list`, `show`,
`legacy-list`, `verify` und die Dokumentzeilen von `documents status`, als Text und mit `--json`) nennen ein
gesperrtes Original weiter mit Prüfsumme und Abrufnummer, weil sie damit handeln muss; seine Namen zeigen sie nicht
(in den Textzeilen von `originals list` und `legacy-list` steht an ihrer Stelle „(name withheld: blocked)“, solange
die Sperrdaten nicht lesbar sind nur „(name withheld)“); die STALE-Zeile von `documents status` nennt keine
Prüfsumme eines gesperrten Originals, der Eintrag in `stale_or_not_permitted` von `documents status --json` behält sie.
Die Zeile eines gesperrten Originals in diesen Bestandslisten ist als gesperrt gekennzeichnet (Text: „(blocked)“ am
Zeilenende, JSON: `"blocked": true`). Bewusst so gelassen: Ein Exporthindernis zu einem gesperrten internen
Upload kann es noch mit dem Anfang seiner Prüfsumme nennen; drei Messtests aus K3a bleiben dafür unverändert. Ablehnungen zu einem zurückgezogenen oder
gelöschten, aber nicht gesperrten Original behalten ihren jetzigen Wortlaut.

**Nummer 7 angenommen am 18.12.2026**, mit der Empfehlung. Freie Felder neben dem Text dürfen zur Ablehnung führen,
wenn sie gesperrten oder geteilten Wortlaut wiederholen oder `[[` enthalten, auch mit unsichtbaren Zeichen
dazwischen. Das sind der Titel neben dem Artikeltext, die Hilfsmittel, der Zweck einer Freigabe, Titel und Zweck
einer Sammlung, Empfänger, Zweck, Bereitstellung und die Begründungen für Volltexte eines Pakets, der Zweck einer
Teilung sowie Bezeichnungen, Titel, Fragen und Suchen eines Falls. Steht in einer Quellenmarke ein angezeigter Text
in Anführungszeichen, muss er Teil des Zitats sein, das in derselben Marke geprüft wird; sonst wird die Marke
abgelehnt. Bestehende Freigaben können dadurch verfallen.

**Nummer 17 angenommen am 18.12.2026**, mit der Empfehlung. Ein Titel, der nicht im Artikeltext steht, darf
freigegeben werden. Er wird auf gesperrten Wortlaut geprüft, und die freigegebene Seite sagt nicht mehr, er sei als
Passage geprüft worden.

**Zu Paket 9 bestätigt und entschieden am 19.12.2026:**

- Zwecke in der Versionsgeschichte, verfallene Freigaben und Probleme einer Sammlung stehen als `[gesperrt]` da,
  wenn sie gesperrten Wortlaut wiederholen.
- Der Zweck einer Teilung steht in beiden Arbeitsbereichen als `[gesperrt]` da, wenn er später gesperrten Wortlaut
  wiederholt. Ebenso der Grund, mit dem eine Teilung widerrufen wurde, im Arbeitsbereich, der geteilt hat. Die
  Teilung selbst ändert sich dadurch nicht. Ein Widerruf wird wegen seines Grundes nicht abgelehnt.
- Bezeichnungen der Falldokumente werden geprüft, wo sie hinausgehen (Export und letzte Prüfung), nicht schon bei
  der Freigabe eines Artikels.
- Notizen von Falldokumenten und Suchen werden auf gesperrten und geteilten Wortlaut geprüft, nicht auf `[[`.
- **Strenge Regel für Anführungszeichen** (ersetzt das Paaren der Anführungszeichen aus Nummer 7): Steht in einer
  Passage oder einem Absatz eines Fallberichts irgendwo ein doppeltes Anführungszeichen, darf jede Quellenmarke mit
  eigenem angezeigtem Text dort nur einen Teil ihres eigenen geprüften Zitats zeigen. Eine Marke mit angezeigtem
  Text und ohne Zitat wird dort abgelehnt. Wo die Anführungszeichen stehen, spielt keine Rolle. Ohne
  Anführungszeichen ändert sich nichts. Dafür werden manche Marken abgelehnt, die niemand für ein Zitat hielte.
  Text außerhalb der Marken prüft die Regel nicht. Einfache Anführungszeichen zählen nicht, ebenso wenig der
  Ersatz `,,…''` von der Tastatur. Eine Quellenmarke ohne angezeigten Text, deren Zitat selbst ein
  Anführungszeichen enthält, zählt mit, weil die Seite es zeigt. Die Zeichen „ und “, die die Seite um ein Zitat
  setzt, zählen nicht: Sonst würden gewöhnliche Berichte wie „[[S1 > "…"]] und der [[T1|Gesetzentwurf]]“
  abgelehnt. Ebenso wenig zählen Anführungszeichen in der Bezeichnung eines Dokuments, die die Seite für [[S1]]
  zeigt (deine Entscheidung vom 19.12.2026, im README als Grenze genannt).
- **Blockzitate** (deine Entscheidung vom 19.12.2026): Ein Blockzitat (`> …`) zählt in Artikeln und Fallberichten
  wie eine Passage mit Anführungszeichen. Eine Marke mit eigenem angezeigtem Text darf dort nur einen Teil ihres
  geprüften Zitats zeigen; ältere gespeicherte Fassungen mit einer solchen Marke verlieren ihre Freigabe.
- **Eine Bestimmung, wer eine Bezeichnung getippt hat:** Eine Bezeichnung gilt als getippt, wenn das Dokument von
  Hand in den Fall kam (`case add`, Hochladen und „Dem Fall zuordnen“ in der Redaktion), aus einem
  Vergleichsauftrag (`case import`) oder wenn eine Person sie mit `case correct` berichtigt hat. Ausnahme: „Dem Fall
  zuordnen“ übernimmt den gespeicherten Titel des Dokuments, den auch ein Connector vergeben haben kann. Er gilt
  trotzdem als getippt; das ist die strengere Seite, `[[` darin hält eine Ausgabe auf. Diese Bestimmung gilt für die Regel
  gegen `[[` und später für die Quellenangabe in Paket 10.
- Wird ein Text des Falls geändert, während ein Paket, eine Auftragsdatei, eine Abdeckungsseite oder die
  Vergleichsseiten entstehen (Titel, Frage, Bezeichnung, Notiz oder Link eines Dokuments, eine Suche), wird die
  Ausgabe abgelehnt und muss neu erstellt werden. Die Ausgabe entsteht nur aus dem Stand des Falls, der zu Beginn
  gelesen wurde. Ein Text, der zwischendurch geändert und wieder zurückgeändert wird, kommt deshalb nie hinein.

**Zu Paket 10 angenommen am 19.12.2026**, alles mit der Empfehlung:

- **Nummer 15:** Neue wörtliche Aussagen nennen im Quellenhinweis („Laut …“) nur, was eine Quelle geliefert hat: die
  Bezeichnung eines Abrufwegs (DIP, Lobbyregister, Anhörung, Konsultation), wenn niemand sie getippt oder berichtigt
  hat; bei hochgeladenen Dateien den Dateinamen; sonst den Titel aus dem Abruf, dann den Dateinamen. Was getippt
  ist, bestimmt die eine Regel aus Paket 9. Deine Bezeichnung bleibt neben dem Zitat als Name des Dokuments. Autor
  und Datum, die du beim Hochladen tippst, bleiben draußen. Bestehende Aussagen bleiben unverändert; der lesende
  Befehl `knowledge claim typed-sources` listet die, deren Hinweis heute anders lautete (Nummer, Fall, alter und
  neuer Hinweis; verborgene nur mit Nummer und „verborgen“). Aussagen aus einem Verlauf bleiben, wie sie sind.
  Freigegeben sind dazu genau zwei Änderungen bestehender Tests (Redaktion: Aussage im Fall, Aussage ohne Fall) und
  ein Eintrag in der Befehlsliste der Tests.
- **Nummer 16:** Der Nachweis freigegebener Pakete verschwindet vorerst mit dem Fall; das README sagt es. Die Datei
  `freigabe.json` im Paketordner bleibt. Die unbenutzte Methode `record_release()` ist entfernt.
- Vergleichsauftrag als Datei und Abdeckungsseite prüfen den ganzen Fall wie ein Paket; die Ablehnung nennt das
  Feld, nie den Wortlaut. Der Link eines Dokuments im Fall wird nur auf verborgenen Wortlaut geprüft, nicht auf `[[`.
- Freigegebene Pakete erscheinen in `case show` und auf der Fallseite der Redaktion mit Empfänger, Zweck, Datum und
  „gilt“ oder „betroffen – Grund“, immer mit dem Satz, dass Dateien im Paketordner nicht geprüft werden. Eine neuere
  Fassung eines Dokuments ist nur ein Hinweis. Wiederholen Empfänger oder Zweck inzwischen verborgenen Wortlaut, heißt
  das Paket „betroffen“, und das Feld steht als [gesperrt] da.
- Ein verschobener oder nicht erreichbarer Exportordner eines Artikels oder einer Sammlung heißt „Ordner nicht
  gefunden oder nicht erreichbar (verschoben?) – Dateien nicht geprüft“, weder „gilt“ noch „betroffen“.
- Auftragsdatei und Abdeckungsseite werden nicht aufgezeichnet; das steht als Grenze im README.

**Zu Paket 11 angenommen am 19.12.2026** („Paket 11 alles wie empfohlen“):

- **Verarbeitung:** Ein gesperrtes oder gelöschtes Original wird nicht für die Suche aufbereitet (Entscheidung 8
  vom 17.12.; eine festgehaltene Erlaubnis gibt es noch nicht). Geprüft wird einmal zu Beginn; wer die Sperrdaten
  nicht lesen kann, lehnt ab. An den drei Schreibstellen wird nur dann noch einmal gefragt, wenn seit dem Beginn
  gelöscht wurde. Das gilt für `documents process`, `rebuild-index --reprocess` und den Auftrag der Redaktion.
  Freigegeben sind dazu genau 14 Änderungen bestehender Tests in drei Dateien (Liste in der Vorbereitung von
  Paket 11).
- **Suchindex:** Er löscht Zeile für Zeile und überschreibt dabei sofort (`secure-delete`), in kleinen Schritten.
  Jeder vorhandene Suchindex wird einmal umgestellt, bei der ersten Löschung und mit Meldung, nicht still beim
  Öffnen. Dieselbe Regel gilt beim Löschen eines Originals und beim Neuaufbau. ADR-080 bekommt dazu eine kurze
  Ergänzung.
- **Öffentliche Löschung:** Wird die Textfassung eines öffentlichen Dokuments gelöscht, verschwindet sie sofort aus
  dem öffentlichen Suchindex und aus den Suchindexen aller Arbeitsbereiche, auch dort, wo ein Arbeitsbereich keine
  Wissensdatenbank hat. Die eigene Textdatei des Arbeitsbereichs zu diesem Dokument geht mit. Bricht ein Schritt ab,
  steht das im Ergebnis; `originals purge-derived --confirm` führt ihn zu Ende.
- **Arbeitsbereich löscht seine Kopie:** Hat der öffentliche Bereich dieselbe Datei, verschwindet das Dokument
  trotzdem aus dem Suchindex des Arbeitsbereichs.
- **Stromausfall:** Jetzt werden nur die Ordner neuer Originale fest auf die Platte geschrieben. Textfassungen,
  Löschjournal und neue Arbeitsbereiche folgen im Aufräumpaket.
- **Zwischenordner:** Auch das Löschen einer Textfassung räumt liegengebliebene Zwischenordner.

**Zu Paket 12 angenommen am 19.12.2026** („Alles wie empfohlen“, Fragen 1 bis 13 der Vorbereitung):

- **Entscheidung 13:** `verify` vergleicht den ganzen Aufbau jeder Datenbank. Nach einem beendeten Programm stellt es
  den letzten gespeicherten Stand wieder her, aber nur, wenn kein anderes Programm schreibt, und nur über die eigene
  Verbindung des jeweiligen Speichers. Dieselbe Prüfung läuft vor jedem Export an Dritte.
- **Woher der richtige Aufbau kommt:** Eine Liste liegt als Datei im Programm. Ein neuer Test hält sie gleich dem, was
  das Programm frisch anlegt.
- **Eine Teständerung:** In `test_k3a_text_failures.py` erwartet test_10 jetzt drei statt zwei Meldungen. Die dritte
  nennt den fehlenden Schutzauslöser. Andere bestehende Tests ändern sich nicht.
- **Alte Spalte im Register der Originale:** Die bekannte Abweichung bei `retrievals.scope` ist zugelassen und
  benannt. Deine Kopie zeigte sie nicht; sie bleibt nur für alte Bestände.
- **Ergebnis und Exit-Code:** Ein Schaden ergibt in beiden Kommandos Exit 5. Ein unterbrochener Schreibvorgang, der
  wiederhergestellt wurde, ist nur ein Hinweis. Nicht wiederhergestellt, oder ein anderes Programm schreibt gerade:
  Exit 3.
- **Arbeitsbereich:** `verify --workspace` darf einen unterbrochenen Schreibvorgang in den öffentlichen Datenbanken
  wiederherstellen, die er liest, und sagt es.
- **Vor dem Export an Dritte:** Jeder der sieben Wege prüft die Datenbanken, die er liest, im eigenen Bereich und die
  beiden des öffentlichen Bereichs, die ein Arbeitsbereich liest. Der FtM-Export prüft auch den Entitätsspeicher, die
  Kopie nur das Register der Originale und die Sperrdaten. Den großen Dokumentindex prüft kein Export. Geprüft wird
  vollständig, jede Datenbank für sich. Schreibt gerade ein anderes Programm, wartet die Prüfung bis 5 Sekunden.
- **Unterbrochen beim Export:** Der Export lehnt ab und verweist auf `knowledge verify`; er stellt selbst nichts
  wieder her. Fehlen Wortlautmarken, lehnen schon die Freigabe und jeder Export ab, je Art benannt (Aussagen,
  Zitate). Eine nicht lesbare Markentabelle ergibt eine klare Ablehnung statt eines rohen Datenbankfehlers.
- **Nicht geprüft:** Der Inhalt des Suchindex wird nicht mit den Texten abgeglichen. Die Ausgabe sagt das. Es gibt
  keine zusätzliche Gegenlesung bei jeder Frage. Ist SQLite älter als 3.44 (etwa im Docker-Abbild), sagt die Ausgabe,
  dass die Suchindizes nicht geprüft wurden; das Abbild wird im Aufräumpaket umgestellt.
- **Nicht in Paket 12:** die handgeführten Tabellenlisten (wert-speicher-6); sie gehen ins Aufräumpaket.
- **Umfang:** Das öffentliche `verify` prüft alle Arbeitsbereiche, nur auf Unversehrtheit und mit ihrer Kennung. Das
  `verify` eines Arbeitsbereichs prüft ihn selbst und die öffentlichen Datenbanken, die er liest.
  `originals verify --workspace` nennt keine unbekannten Dateien anderer Arbeitsbereiche.
- **Rückfall:** Hat ein Weg die Prüfung vor dem Export an Dritte nicht ausgeführt, führt die Freigabe sie selbst aus.
  Sie lehnt nie nur deshalb ab, weil die Prüfung nicht lief.

**Zu Paket 13 angenommen am 20.12.2026** („Alles wie empfohlen“):

- **Entscheidung 14, ja zu allen drei Teilen:**
  - Der NeuRIS-Abruf endet nach 20 Seiten oder wenn der Dienst eine Seite nennt, die er schon geschickt hat. Die
    Ausgabe sagt es in einer Notiz.
  - `/themen` zählt nur, was gezeigt werden darf: keine gesperrten oder gelöschten Aussagen, keine mit verborgenem
    Text, keine Widersprüche mit solchen Aussagen und keinen Fall, den nur eine solche Aussage einbringt. Die Seite
    des Themas selbst bleibt, wie sie ist; dort können also mehr Kästen stehen, als `/themen` zählt.
  - Die Vorschau überschreibt keine fremden Dateien in `kern/`. Liegt dort etwas anderes als die Dateien dieser
    Software, lehnt sie ab, bevor die Seite entsteht. Fehlende Dateien legt sie nur neu an und ersetzt nie etwas.
    Nach einem Update mit geänderten KERN-Dateien braucht eine neue Vorschau deshalb einen neuen Ordner.
- **Eine Teständerung:** In `tests/test_ways_out.py` (`INVENTORY`) steigt die Zahl für `comparison/pages.py` von 11
  auf 18. Die sieben neuen Stellen dienen nur dem sicheren Ablegen der KERN-Dateien neben der Vorschau; keine
  Stelle fällt weg.
- **Ein neuer Eintrag** in der Befehlsliste der Tests (`tests/cli_contract.json`) für die neue Prüfoption der
  Stufe D ist freigegeben und eingetragen (`knowledge verify --documents-index`).
- **Stufe D, `verify` ohne Dokumentindex (entschieden und gebaut am 20.12.2026):** `knowledge verify` prüft den
  Inhalt des Dokumentindex (`documents.sqlite3`) ohne Option nicht mehr auf Schäden und sagt das in einer deutschen
  Zeile. Mit `--documents-index` prüft es ihn mit (Exit 5 bei Schaden). Bei 100.000 Dokumenten dauert diese
  Prüfung etwa 8 bis 9 Minuten, und das Einlesen wartet so lange. Nur `knowledge verify` bekommt die Option.
  `originals verify` lässt die Prüfung auch aus und verweist auf `knowledge verify --documents-index` (mit demselben
  `--workspace`). Weiter ohne Option gefunden werden: eine Datei, die keine Datenbank ist, eine abgeschnittene Datei,
  ein unterbrochenes Schreiben und ein anderes Programm, das gerade schreibt.
- **Vier freigegebene Teständerungen** in `tests/test_p12_wholeness.py`: die Fälle `[documents.sqlite3-page]`,
  `[documents.sqlite3-index]` und `[documents.sqlite3-fts]` von
  `test_every_damage_of_every_database_is_named_with_its_file_and_nothing_is_repaired` sowie
  `[documents.sqlite3-page]` von `test_originals_verify_finds_it_too_and_restores_an_interrupted_write`. Sie
  erwarteten Exit 5 ohne Option; jetzt erwarten sie ohne Option Exit 0 mit der Zeile und Exit 5 mit der Option.
  Andere bestehende Tests ändern sich nicht.
- **W3, Wörter gelöschter Dokumente im Volltextindex:** wird vor der Abnahme behoben. Gebaut: Nach einer Löschung
  steht kein Wort des gelöschten Dokuments mehr als Trennschlüssel oder in einem verbrauchten Segment des
  Volltextindex.
- **E1, Reste im freien Platz der Seiten (entschieden am 20.12.2026, Weg B, gebaut):** SQLite kann beim Umbau seiner
  Seiten ältere Kopien von Zeilen im ungenutzten Platz einer Seite lassen; die erreicht `secure_delete` nicht. Das
  steht jetzt in ADR-080 Abschnitt 5 als Grenze auf Dateiebene, für jede Datenbank; jedes Versprechen über die Bytes
  ist darauf eingeengt (Nachtrag Paket 11, Stufe E, docs/documents.md, README, Beschreibungen der Tests dieses
  Zweigs). Jede Löschung sagt es in einem deutschen Satz (`originals delete` und `purge-derived`,
  `knowledge block … --delete`, `knowledge prune --apply`, `documents rebuild-index`, wenn es etwas entfernt,
  `case delete`, die Redaktion). Der neue Befehl `knowledge compact` schreibt jede Datenbank des Bereichs neu
  (`VACUUM`; im öffentlichen Bereich auch die der Arbeitsbereiche): unter der exklusiven Löschsperre, ohne zu warten;
  er lehnt ab, ohne etwas zu ändern, solange eine Löschung läuft oder offen ist, ein anderes Programm schreibt oder
  der freie Platz fehlt; er ändert keinen Inhalt und nennt Größe vorher und nachher und Zeit je Datenbank.
  docs/deployment.md sagt, wann man verdichtet.
  Nach dem Abschluss-Prüfbericht (20.12.2026): Hat ein anderes Programm eine Datenbank zwischen dem Zählen und dem
  `VACUUM` beschrieben (SQLite meldet das, `PRAGMA data_version`), ist eine andere Zeilenzahl kein Schaden; das
  Verdichten sagt es in einem eigenen Satz und endet mit Exit 3. Exit 5 bleibt für eine andere Zeilenzahl ohne
  solches Schreiben und für einen Befund der Prüfung danach (vorläufig so gebaut; Frage 5 an die Eigentümerin).
  Bleibt die Zeilenzahl trotz eines solchen Schreibens gleich, gilt die Datenbank als verdichtet.
  Eine Tabelle gilt auch dann als neu nummeriert, wenn eine Zeilennummer 0 oder kleiner ist.
  Nach dem Prüfbericht zur Abschluss-Korrektur 1 (20.12.2026): Scheitert ein Schritt erst nach dem `VACUUM` (meist
  hält ein anderes Programm die Datei länger als 5 Sekunden), sagt das Verdichten „verdichtet, doch die Prüfung danach
  ließ sich nicht ausführen; nicht geprüft“ mit Größe vorher und nachher, nie „nichts geändert“, und endet mit Exit 3
  ohne Schlusssatz (vorläufig so gebaut; Frage 6 an die Eigentümerin: Exit 3 oder 5).
  Nach dem Prüfbericht zur Abschluss-Korrektur 2 (20.12.2026): Scheitert das `VACUUM` selbst, weil ein anderes
  Programm die Datei hält, heißt es bei jeder Datenbank „nicht verdichtet: ein anderes Programm benutzt die Datei;
  nichts geändert“, auch bei `index.sqlite3`, dessen Speicher SQLites Fehler einpackt. Der Hinweis auf „knowledge
  verify --documents-index“ sagt jetzt, dass es nur den Aufbau prüft und die Zahl der Zeilen vorher nicht kennt. In
  der JSON-Ausgabe sagt `rewritten`, ob die Datei neu geschrieben wurde, auch wenn `state` „refused“ ist (die Form
  der JSON-Ausgabe bleibt eine spätere Frage).
- **Ein neuer Eintrag** in `tests/cli_contract.json` für `knowledge compact` ist freigegeben und eingetragen.
- **Alte Trennschlüssel (entschieden und gebaut am 20.12.2026):** Was Löschungen vor diesem Schritt im Volltextindex
  an Trennschlüsseln und verbrauchten Segmenten hinterlassen haben, wird einmal automatisch bereinigt: als
  gemeldeter Schritt der nächsten Löschung eines indexierten Originals aus diesem Index, unter der exklusiven
  Löschsperre, nie beim Öffnen, wie die Umstellung von Paket 11. Die Bereinigung läuft in kurzen Schritten mit
  Pausen, sodass Leser nicht länger warten als bei einer Löschung; abgebrochen beginnt sie bei der nächsten Löschung
  neu. Sieht eine Seite nicht so aus, wie FTS5 sie schreibt, wird der Volltextindex aus den Abschnitten neu
  abgeleitet. `originals delete`, `documents rebuild-index`, das Löschen einer Textfassung und die Redaktion sagen
  einmal, dass sie lief.
- **Geänderte Tests nur in Dateien dieses Zweigs** (keine Freigabe nötig, T12): `tests/test_p11_index_removal.py`
  (sechs Vergleiche des Ergebnisses einer Entfernung bekommen den Schlüssel `cleaned`) und
  `tests/test_p11_text_deletion.py` (vier Ersatzfunktionen geben drei statt zwei Listen zurück, ein Vergleich bekommt
  `cleaned`) und `tests/test_p11_index_kill.py` (ein alter Index hat jetzt einen Commit mehr, die Bereinigung; die
  Abbruchfälle reichen bis zu ihm).

| Nr. | Frage | Empfehlung | Für Paket |
|---|---|---|---|
| 1 | Dürfen Freigaben, Exporte und Teilungen abgelehnt werden, wenn eine zitierte Aussage gesperrten Wortlaut wiederholt, auch wenn derselbe Satz aus einer anderen, erlaubten Quelle stammt? Die Alternative wäre, nur zu warnen; dann bleibt das Leck bekannt offen. | ja, ablehnen, mit einer Liste der betroffenen Artikel vorab | 2 |
| 2 | Soll ein rein redaktioneller Rückzug künftig als eigene Handlung nur die Zuordnung zur Aussage lösen? Wie weit reicht ein Verbot der Weitergabe? | Redaktionellen Rückzug getrennt anbieten. Bestehende Sperren erhalten. Ist die Weitergabe verboten, auch Pakete, Kopien und Modellanfragen prüfen und bei unklarer Abdeckung ablehnen. | 2, 6 |
| 3 | Darf eine Freigabe abgelehnt werden, wenn die Quelle im letzten Moment entzogen wurde oder gerade nicht prüfbar ist? Ein Dokument mit beschädigten Angaben lässt sich dann auch nicht aus seinem Fall entfernen, bis es repariert ist. Und bleibt ein bereits ungültiger Beleg dauerhaft verborgen, wenn seine Quelle später entzogen wird? Das lässt sich nicht zurücknehmen. | ja, dauerhaft nur bei belegtem Entzug. Eine technische Störung führt ausschließlich zu vorläufigem Schutz | 3 |
| 4 | Gilt die Testregel aus Abschnitt 6? Welche Änderungen an bestehenden Tests werden jeweils freigegeben? | Über die Regel und die einzelnen Änderungen getrennt entscheiden. Die Regel allein gibt keine Teständerung frei. | 4, 16 |
| 5 | Soll eine korrigierte Fassung die alte Aussage weiter sofort ersetzen, und soll es einen Weg zurück geben? | sofort ersetzen wie heute, mit Warnung; zurück nur durch eine festgehaltene Entscheidung, nie automatisch | 6 |
| 6 | Dürfen Titel, Beschriftungen und Notizen gesperrter Dokumente aus allen Ansichten verschwinden? | ja; gespeichert bleiben sie | 8 |
| 7 | Dürfen freie Felder neben dem Text zur Ablehnung führen, und muss Text in Anführungszeichen in einer Quellenmarke mit dem geprüften Zitat übereinstimmen? | ja zu beidem; bestehende Freigaben können verfallen | 9, 10 |
| 8 | Wann darf ein gesperrtes, nicht gelöschtes Original für die Dokumentsuche verarbeitet werden? | Nur bei belegter Erlaubnis nach Sperrgrund und Quellregeln. Sonst aussetzen. Nach Löschung betroffene Inhalte nicht neu indexieren. Die 9 Testfunktionen mit 26 Fällen sind eine Aufwandsschätzung. | 1, 11 |
| 9 | Soll ein absichtlich gelöschtes öffentliches Dokument beim nächsten Sammeln wiederkommen? Heute kommt es still zurück. | überspringen und im Bericht nennen; braucht die Liste aus Paket 17 | 17 |
| 10 | Darf K3b jetzt beginnen, begrenzt auf offene Verbindungen innerhalb eines Aufrufs? Das weicht von deiner Entscheidung E7 ab, K3b erst zusammen mit dem Journal-Modus in Schritt D zu entscheiden. | ja: Keine Lesetransaktion bleibt offen, und der Journal-Modus bleibt, wie er ist | 15 |
| 11 | Darf die Prüfliste oberhalb von 1.000 Aussagen aus gespeicherten Daten auswählen? Bis zur nächsten vollen Prüfung können dann einzelne Aussagen in der Liste fehlen; verwendbar sind sie in der Zeit nicht. | ja | 16 |
| 12 | Darf getrennt vom zurückspielbaren Bestand eine geschützte Liste der Sperren, beendeten Teilungen, widerrufenen Freigaben und Löschungen liegen? Sie enthält die Prüfsumme jedes gelöschten Dokuments; wer das Dokument schon hat, kann damit feststellen, dass es hier einmal lag. Und dürfen Redaktion, Exporte und lesende Kommandos bei ungeklärter Aktualität bis zum Abgleich für betroffene Inhalte gesperrt bleiben? | ja, sobald du echte Sicherungen machst, dann früher im Plan | 17 |
| 13 | Darf `verify` den ganzen Aufbau der Datenbanken vergleichen (drei bestehende Tests ändern sich), nach einem beendeten Programm den letzten gespeicherten Stand wiederherstellen und vor jedem Export an Dritte laufen? Exporte dauern dann länger. | ja | 12 |
| 14 | Darf der NeuRIS-Abruf nach 20 Seiten enden und es sagen, `/themen` nur Zeigbares zählen und die Vorschau fremde Dateien nicht überschreiben? | ja | 13 |
| 15 | Dürfen neue wörtliche Aussagen keine von dir getippte Quellenangabe mehr nennen? Bestehende werden nur aufgelistet. | ja | 10 |
| 16 | Soll der Nachweis freigegebener Pakete das Löschen des Falls überstehen? Heute verschwindet er mit. | vorerst nein, im README sagen | 10 |
| 17 | Darf ein Titel, der nicht im Artikeltext steht und deshalb nie als Passage geprüft wurde, freigegeben werden? | ja, auf verborgenen Wortlaut geprüft und mit einem Hinweis auf der Seite | 9 |

## 8. Was der Plan bringt und was nicht

Das System wird klarer und an den langsamen Stellen schneller. **Es wird nicht wesentlich kleiner.** `store.py`
bleibt bei rund 5.000 Zeilen, der Code wächst zunächst leicht, die Tests wachsen. Einfacher wird: eine Stelle je
Schutzregel, ein Weg je Aufgabe, und vergessene Stellen fallen durch einen roten Test auf statt durch
Aufmerksamkeit.

Der Plan als Ganzes wurde nicht gebaut. Einzelne Teile liefen in Kopien, meist auf kleinen erzeugten Beständen.
Wenn du nur einen Teil willst: Abschnitt A schließt das Dringendste; 14 und 15 bringen am meisten Vereinfachung je
Aufwand, 14 braucht vorher Paket 8.

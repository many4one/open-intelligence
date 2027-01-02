# Redaktion: Kurzanleitung

Autorin: Jutta, erstellt mit Claude

Die Redaktion läuft im Browser, aber nur auf deinem Rechner. Nichts davon ist im Netz erreichbar.

## Termine und Gesetze

- **Termine:** Trage ein, wann ein Artikel geschrieben oder aktualisiert werden soll. Überfälliges und alles in den nächsten 14 Tagen steht auch auf der Übersicht.
- **Gesetze:** „Liste beim Bundestag holen“ zeigt, woran der Bundestag arbeitet. Mit „Auswerten“ oder „Merken“ wählst du aus. Danach sagst du in der
  Claude-Sitzung: „Hol die ausgewählten Gesetze ab.“
- Einmal vorher einrichten: `scripts/bundestag-schluessel.sh` aufrufen, den Schlüssel des Bundestags einfügen und die Redaktion neu starten.
- **Neue Dokumente zu einem Fall:** Im Fall auf „Nach neuen Dokumenten sehen“ klicken. Du bekommst eine Liste und kreuzt an, was in den Fall soll. Was dich
  nicht interessiert, legst du weg. Für das Lobbyregister einmal `scripts/bundestag-schluessel.sh lobbyregister` aufrufen.
- Die Listen unter „Termine“ und „Gesetze“ gelten für alle Arbeitsbereiche. Schreibe nichts Vertrauliches hinein.

## Starten und beenden

1. Doppelklick auf das Startsymbol. Das ist eine kleine Datei auf dem Schreibtisch, die `scripts/redaktion-starten.sh` mit deinem Bestand aufruft (zum Üben: „Redaktion Übung“).
2. Ein Dialog fragt, was du öffnen willst:
   - **Öffentlicher Bereich**: was aus amtlichen Quellen eingesammelt wurde.
   - **Arbeitsbereich: …**: ein privater Bereich. Er liest den öffentlichen Bereich mit, umgekehrt nicht.
   - **Neuer Arbeitsbereich …**: fragt nach einem kurzen Namen (ohne Leerzeichen) und der Schutzstufe.
3. Der Browser öffnet die Redaktion. Daneben bleibt ein Terminal-Fenster offen: Es *ist* die laufende Redaktion. Tippen musst du darin nichts.
4. **Beenden:** dieses Fenster schließen.

Die Schutzstufe lässt sich später nur strenger machen. „Keine externe KI“ ist die sichere Wahl für alles Vertrauliche.

## Der Weg von der Quelle zum Text

| Schritt | Seite | Was du tust |
|---|---|---|
| 1. Dokument aufnehmen | **Quellen** | Datei hochladen, Titel, Verfasser und Datum angeben. Stammt die Datei von einer öffentlichen Adresse, trag sie ein; ohne Adresse gilt die Datei als intern. Das geht nur in einem Arbeitsbereich, nicht im öffentlichen Bereich. Darunter steht die Bibliothek mit Suche. |
| 2. Fall ansehen | **Fälle** | Ein Fall sammelt Dokumente zu einer Frage. Oben stehen die Aussagen, unten die Dokumente (T = Fassung, S = Stellungnahme). |
| 3. Aussage anlegen | im Fall | **Wörtliche Aussage aus einem Zitat:** Dokument wählen, Satz wörtlich einfügen. Das System prüft, ob er genau so im Original steht. **Eigene Aussage:** Zusammenfassung oder Einordnung; sie braucht deine ausdrückliche Prüfung. |
| 4. Text schreiben | **Artikel** | Titel und Kurzname angeben, dann schreiben. Rechts steht eine Hilfe zur Schreibweise. |
| 5. Prüfen | im Artikel | Jede Passage anklicken und prüfen. Zitiert sie eine Aussage, passt die Vorauswahl („belegt“). Bei Titel, Einordnung oder Überleitung wählst du „nein“ bei der Frage, ob die Passage eine prüfbare Tatsache behauptet. Dann den Status setzen: erst „in fachliche Prüfung geben“, danach „freigeben“. Die Freigabe verlangt einen Zweck. |
| 6. Ausgeben | **Freigabe und Export** | Vorschau und Arbeitsfassung gehen immer. Der Export für Dritte prüft alles noch einmal. |

### Schreibweise im Artikel

- Erste Zeile: `# Titel`. Abschnitte: `## Überschrift`.
- Eine Aussage zitieren: `[[A1]]` (die Nummer steht im Fall).
- Am Ende jedes Absatzes steht, was er ist, zum Beispiel `{: .quellenaussage}` oder `{: .einordnung}`.

Beispiel:

```
# Wechselfristen bei der Musterrente

Der Versichererverband will einen kostenfreien Wechsel erst nach zehn Jahren [[A1]]. {: .quellenaussage}

Für Sparerinnen und Sparer wäre das ein Nachteil. {: .einordnung}
```

## Zum Üben

Wähle im Startdialog **„Arbeitsbereich: uebung“**. Der öffentliche Bereich des Übungsbestands ist leer.

Der Übungsbestand enthält den Arbeitsbereich **uebung** mit dem Fall **„Übung: Musterrente“** und drei erfundenen Dokumenten: einem Referentenentwurf und zwei Stellungnahmen. Zwei Sätze der Versicherer stehen fast wörtlich im Entwurf. Im Fall sind schon vier wörtliche Aussagen angelegt (A1 bis A4), und es gibt den Fließtext **musterrente-bericht**, der bisher nur aus seinem Titel besteht (siehe unten: „Mit Claude schreiben und prüfen“).

Zum Ausprobieren:

1. Im Fall eine wörtliche Aussage anlegen, etwa aus S1: „Ein kostenfreier Wechsel sollte frühestens nach zehn Jahren möglich sein.“
2. Ein Wort im Zitat ändern und noch einmal versuchen. Das System lehnt ab (die Meldung ist noch englisch).
3. Einen Artikel anlegen, die Aussage mit ihrer Nummer zitieren und die Passagen prüfen. Die Nummer steht im Fall; im Übungsbestand ist deine erste eigene Aussage A5, also `[[A5]]`.
4. Unter **Quellen** eine eigene Datei hochladen.

Du kannst dort nichts kaputt machen. Der Übungsbestand lässt sich neu anlegen: den alten Ordner wegschieben, dann `scripts/uebungsbestand-anlegen.sh` mit dem Ordnernamen aufrufen.

Die wörtliche Aussage nennt im Übungsbestand den Dateinamen („Laut 02-stellungnahme-….md“), nicht den Titel.

## Eine große Frage auswerten lassen

1. In der Redaktion **Rechercheaufträge** öffnen, Fall wählen, Frage eintragen, **In den Briefkasten legen**.
2. Die Claude-Sitzung öffnen und sagen: „Hol die Aufträge ab.“ Claude liest die Dokumente des Falls in drei Lesegängen; danach liest ein Prüfer nach. Die Seite des Auftrags zeigt, wie weit es ist.
3. Ist der Auftrag **fertig**, steht dort die Lesefassung. Über die Reiter kommst du zu denselben Einträgen nach Zeit, nach Beteiligten und nach Ergebnis. **Bisher und neu** zeigt zu jeder Vorschrift den alten und den neuen Wortlaut, die amtliche Begründung und was es bedeutet. Fehlt der alte Wortlaut, steht dort, warum. Jedes Zitat führt zur Stelle im Original.
4. **Text anlegen** macht daraus deinen eigenen Text. Du änderst und ergänzt ihn frei. Die Zitate bleiben fest; du kannst sie nur ganz herausnehmen.

5. Neben jedem Zitat steht **In meinen Text übernehmen**, auch unter der Antwort auf eine Nachfrage. Du wählst deinen Text und die Stelle, dann **Zitat einfügen**. Es entsteht eine neue Version mit dem Zitat, die bisherige bleibt erhalten. Zwischen zwei Punkten einer Liste und im Teil „Was geprüft ist und was nicht“ kann kein Zitat stehen.

Die Auswertung ist die Deutung einer KI. Das Programm prüft nur, dass jedes Zitat wörtlich im Original steht. Ein freigegebener Text geht als Paket für denkgut.eu hinaus; wie das geht, steht in [redaktion-editor.md](redaktion-editor.md). Vor der Freigabe wählst du die Lizenz: alle Rechte vorbehalten, CC BY-NC oder CC BY. Vorausgewählt ist „Alle Rechte vorbehalten“. Eine einmal veröffentlichte freie Lizenz lässt sich nicht zurücknehmen.

## Kurz nachfragen und den Stil ändern

Beides läuft direkt in der Redaktion und kostet Geld. Der erste Klick schätzt nur und sendet nichts. Du siehst dann, was an wen geht und was es höchstens kostet. Erst der zweite Klick sendet, und zwar genau einmal.

Einmal vorher einrichten: `scripts/claude-schluessel.sh` aufrufen (siehe unten, „Schlüssel eintragen“) und die Redaktion neu starten.

- **Kurz nachfragen** steht auf der Seite eines fertigen Rechercheauftrags. Claude bekommt deine Frage und bis zu 60 Einträge, in denen Wörter deiner Frage vorkommen. Frage deshalb mit den Wörtern, die in den Dokumenten stehen, etwa „Garantie“ oder „GDV“. Neben jedem Absatz der Antwort stehen die Nummern der Einträge und ihre Zitate. Die Dokumente liest Claude dafür nicht neu; für Neues lege einen Rechercheauftrag an.
- **Anderer Stil** steht auf der Seite deines Textes. Du wählst eine Form und schreibst dazu, was du möchtest, zum Beispiel „als Brief, höchstens eine Seite“. Claude schreibt den Text neu. Was du selbst geschrieben hast, bleibt Wort für Wort stehen, die festen Zitate auch. Du bekommst einen Vorschlag und entscheidest: übernehmen oder verwerfen. Dein bisheriger Text bleibt als Version erhalten. Die Seite nennt neue Zahlen, neue Anführungszeichen und weggelassene Zitate; dort schaust du zuerst hin.

Ob die Sätze stimmen, prüft nur du. Verwirft das Programm eine Antwort, kostet sie trotzdem Geld; der Betrag steht dabei.

## Mit Claude schreiben und prüfen (zum Üben)

Ein Modell schreibt einen Entwurf, ein zweiter Lauf prüft ihn. Beides sind nur Vorschläge: Am Text ändert sich erst etwas, wenn du einen Vorschlag übernimmst. Dafür gibt es noch keine Seite in der Redaktion. Der Fließtext **musterrente-bericht** steht dort zwar in der Liste der Artikel, und du kannst ihn dort lesen und seinen Text ändern. Seine Passagen werden nicht einzeln geprüft; du gibst ihn als Ganzes auf seiner Seite frei und kannst ihn danach als Paket ausgeben. Zum Schreiben und Prüfen tippst du Kommandos in ein Terminal-Fenster, im Ordner des Programms. Jede Angabe schreibst du ganz aus (`--schaetzen`, nicht `--schaetz`). Jedes Kommando beginnt so:

```
scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung …
```

`DEIN-UEBUNGSORDNER` ist der Ordner deines Übungsbestands.

**Was das kostet:** Jeder Auftrag an Claude kostet Geld. Deshalb wird vor dem Senden geschätzt, und du nennst bei jedem Auftrag eine Obergrenze. Liegt die Schätzung darüber, wird nichts gesendet.

**Was gesendet wird:** der Entwurf, deine Anweisung und der Wortlaut der angebotenen Zitate. Die drei Übungsdokumente sind erfunden und tragen deshalb die Erlaubnis für externe KI. Bei deinen echten Dokumenten entscheidest du das für jedes Dokument selbst.

1. **Übungsbestand neu anlegen.** Ein älterer Übungsbestand hat den Fließtext noch nicht: den alten Ordner wegschieben, dann `scripts/uebungsbestand-anlegen.sh DEIN-UEBUNGSORDNER` aufrufen.
2. **Schlüssel eintragen.** Rufe `scripts/claude-schluessel.sh` auf. Das Fenster fragt nach deinem Claude-Schlüssel. Beim Einfügen siehst du nichts; das ist richtig so. Der Mac fragt zweimal. Danach fragt es nach dem Namen des Modells und nach den beiden Preisen (Eingabe und Ausgabe, je Million Token, in US-Dollar). Beides steht auf der Preisseite des Anbieters. Nennt die Preisseite für lange Eingaben einen höheren Preis, trage den höheren ein: Die Schätzung rechnet mit genau diesen beiden Preisen.
   - Den Schlüssel gibst du nur in dieses Fenster ein, nie in einen Chat und nie in eine Datei.
   - Er liegt danach im Schlüsselbund deines Macs. Löschen kannst du ihn in der App „Schlüsselbundverwaltung“, Eintrag `open-intelligence-claude`.
   - Solange ein Auftrag läuft, können andere Programme, die unter deinem Namen auf dem Mac laufen, den Schlüssel lesen. Ein Auftrag dauert meist unter einer Minute; er kann aber einige Minuten dauern.
   - Der Schlüssel geht nur an die Adresse von Claude (`https://api.anthropic.com/v1`). Steht in den Einstellungen eine andere Adresse, läuft der Auftrag ohne Schlüssel.
3. **Zitate ansehen.** Welche wörtlichen Aussagen du dem Modell anbieten kannst:
   ```
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung zitate --case musterrente
   ```
   Steht unter einer Aussage „Nur für ein Modell auf diesem Rechner“, dann erlauben die Regeln ihrer Quelle keine externe KI. Biete sie Claude nicht an; der Auftrag würde abgelehnt. Bei den vier Übungsaussagen steht das nicht.
4. **Schätzen.** Dabei wird nichts gesendet:
   ```
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung schreiben musterrente-bericht --anweisung-datei examples/uebung/anweisung-schreiber.txt --zitat 1 --zitat 2 --zitat 3 --zitat 4 --extern-erlauben --schaetzen
   ```
   Du siehst, an wen der Auftrag ginge, wie viele Zitate und Zeichen er enthält und was er höchstens kosten kann. Die Zahl ist eine Obergrenze für den ungünstigsten Fall; meist kostet es deutlich weniger. Die letzte Zeile sagt, welche Obergrenze du zum Senden mindestens nennen musst. `--extern-erlauben` ist deine Erlaubnis für diesen einen Auftrag. Die Anweisung steht in der Datei `examples/uebung/anweisung-schreiber.txt`; du kannst sie ändern.
5. **Schreiben lassen.** Dasselbe Kommando ohne `--schaetzen`, dafür mit deiner Obergrenze in US-Dollar. Wähle einen Betrag über der Schätzung und schreibe ihn statt `BETRAG`, zum Beispiel `0,50` (mit Komma oder Punkt):
   ```
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung schreiben musterrente-bericht --anweisung-datei examples/uebung/anweisung-schreiber.txt --zitat 1 --zitat 2 --zitat 3 --zitat 4 --extern-erlauben --hoechstens-usd BETRAG
   ```
   Am Ende steht, wie viele Token gezählt wurden und was der Lauf gekostet hat. Auch ein Lauf, dessen Antwort verworfen wird, kostet Geld; dann steht dabei, warum.
   Es gibt immer nur einen ersten Entwurf als Vorschlag. Gefällt er dir nicht, lehne ihn ab (Schritt 6); erst danach kannst du einen neuen bestellen.
6. **Vorschlag ansehen und übernehmen.**
   ```
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung vorschlaege musterrente-bericht
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung uebernehmen NUMMER
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung zeigen musterrente-bericht
   ```
   `NUMMER` ist die Zahl, mit der der Vorschlag in der Liste beginnt. Ein Zitat steht im Text nur als Marke, etwa `[[A1]]`. Seinen Wortlaut kann das Modell nicht ändern.
7. **Prüfen lassen.** Auch das kostet; du kannst zuerst mit `--schaetzen` schätzen.
   ```
   scripts/fliesstext.sh DEIN-UEBUNGSORDNER uebung pruefen musterrente-bericht --extern-erlauben --hoechstens-usd BETRAG
   ```
8. **Hinweise entscheiden.** Mit `vorschlaege` siehst du die Hinweise. Jeden Hinweis entscheidest du mit `uebernehmen NUMMER` oder `ablehnen NUMMER`. Ein Hinweis ohne neuen Wortlaut lässt sich nur ablehnen; das heißt: Der Text bleibt an dieser Stelle, wie er ist.

Ein Hinweis des Modells ist kein Urteil. Ob ein Satz wirklich zu seinem Zitat passt, entscheidest du.

## Gut zu wissen

- **Eine hochgeladene Datei ohne öffentliche Adresse gilt als intern.** Ein Export für Dritte, der auf ihr beruht, wird abgelehnt. Das gilt auch für die drei Übungsdokumente: Schritt 6 endet dort mit einem Hindernis. Vorschau und Arbeitsfassung für dich selbst gehen.
- **Ein geprüftes Zitat zeigt nur, dass die Quelle das sagt.** Ob es stimmt, entscheidest du.
- **Nur über das Kommando, noch nicht in der Redaktion:** Dokumente aus Bundestag, Lobbyregister und Gerichten einsammeln, Fälle anlegen, Wartung.
- **Seiten mit „Phase C“** in der Navigation gibt es noch nicht.

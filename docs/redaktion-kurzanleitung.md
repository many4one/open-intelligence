# Redaktion: Kurzanleitung

Autorin: Jutta, erstellt mit Claude

Die Redaktion läuft im Browser, aber nur auf deinem Rechner. Nichts davon ist im Netz erreichbar.

## Starten und beenden

1. Doppelklick auf das Startsymbol (zum Üben: „Redaktion Übung“ auf dem Schreibtisch).
2. Ein Dialog fragt, was du öffnen willst:
   - **Öffentlicher Bereich**: was aus amtlichen Quellen eingesammelt wurde.
   - **Arbeitsbereich: …**: ein privater Bereich. Er liest den öffentlichen Bereich mit, umgekehrt nicht.
   - **Neuer Arbeitsbereich …**: fragt nach einem kurzen Namen (ohne Leerzeichen) und der Schutzstufe.
3. Der Browser öffnet die Redaktion. Daneben bleibt ein kleines Fenster offen: Es *ist* die laufende Redaktion.
4. **Beenden:** dieses Fenster schließen.

Die Schutzstufe lässt sich später nur strenger machen. „Keine externe KI“ ist die sichere Wahl für alles Vertrauliche.

## Der Weg von der Quelle zum Text

| Schritt | Seite | Was du tust |
|---|---|---|
| 1. Dokument aufnehmen | **Quellen** | Datei hochladen, Titel, Verfasser und Datum angeben. Darunter steht die Bibliothek mit Suche. |
| 2. Fall ansehen | **Fälle** | Ein Fall sammelt Dokumente zu einer Frage. Oben stehen die Aussagen, unten die Dokumente (T = Fassung, S = Stellungnahme). |
| 3. Aussage anlegen | im Fall | **Wörtliche Aussage aus einem Zitat:** Dokument wählen, Satz wörtlich einfügen. Das System prüft, ob er genau so im Original steht. **Eigene Aussage:** Zusammenfassung oder Einordnung; sie braucht deine ausdrückliche Prüfung. |
| 4. Text schreiben | **Artikel** | Titel und Kurzname angeben, dann schreiben. Rechts steht eine Hilfe zur Schreibweise. |
| 5. Prüfen | im Artikel | Jede Passage einzeln prüfen, dann den Status auf „in fachliche Prüfung“ und danach auf „freigegeben“ setzen. |
| 6. Ausgeben | **Freigabe und Export** | Vorschau und Arbeitsfassung gehen immer. Der Export für Dritte prüft alles noch einmal. |

### Schreibweise im Artikel

- Erste Zeile: `# Titel`. Abschnitte: `## Überschrift`.
- Eine Aussage zitieren: `[[A1]]` (die Nummer steht im Fall).
- Am Ende jedes Absatzes steht, was er ist, zum Beispiel `{: .quellenaussage}` oder `{: .einordnung}`.

Beispiel:

```
# Wechselfristen bei der Musterrente

Der Versichererverband will einen kostenfreien Wechsel erst nach zehn Jahren [[A1]]. {: .quellenaussage}

Das ist doppelt so lang wie im Entwurf. {: .einordnung}
```

## Zum Üben

Der Übungsbestand enthält den Arbeitsbereich **uebung** mit dem Fall **„Übung: Musterrente“** und drei erfundenen Dokumenten: einem Referentenentwurf und zwei Stellungnahmen. Zwei Sätze der Versicherer stehen fast wörtlich im Entwurf.

Zum Ausprobieren:

1. Im Fall eine wörtliche Aussage anlegen, etwa aus S1: „Ein kostenfreier Wechsel sollte frühestens nach zehn Jahren möglich sein.“
2. Ein Wort im Zitat ändern und noch einmal versuchen. Das System lehnt ab.
3. Einen Artikel anlegen, die Aussage mit `[[A1]]` zitieren und die Passagen prüfen.
4. Unter **Quellen** eine eigene Datei hochladen.

Du kannst dort nichts kaputt machen. Der Übungsbestand lässt sich jederzeit neu anlegen.

## Gut zu wissen

- **Hochgeladene Dateien gelten als intern.** Ein Export für Dritte, der auf ihnen beruht, wird abgelehnt. Vorschau und Arbeitsfassung für dich selbst gehen.
- **Ein geprüftes Zitat zeigt nur, dass die Quelle das sagt.** Ob es stimmt, entscheidest du.
- **Nur über das Kommando, noch nicht in der Redaktion:** Dokumente aus Bundestag, Lobbyregister und Gerichten einsammeln, Fälle anlegen, Wartung.
- **Seiten mit „Phase C“** in der Navigation gibt es noch nicht.

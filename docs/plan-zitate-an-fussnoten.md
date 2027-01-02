# Plan: Zitate fest an die Fußnoten

Stand 30.12.2026. **Angenommen am 30.12.2026 mit den drei Empfehlungen. Alle drei Stufen sind gebaut und
nur an Kopien ausprobiert.** Schritt 2 der bestätigten Reihenfolge für den
Rechercheagenten.

## Ziel

Jede Fußnote kennt die Stellen, auf die sie sich stützt. Das Programm vergleicht sie Wort für Wort mit dem gespeicherten
Original, findet die PDF-Seite und gibt sie im Paket für Denkgut mit aus. Für die meisten Fußnoten entfällt damit die zweite,
private Datei mit Zitaten.

## Was heute schon geht (gemessen an einer Kopie des Bestands)

Von 340 Zitaten der Artikel 2, 3 und 4 findet das Programm 323 im Original. Die übrigen 17:

| Zitate | Grund |
|---|---|
| 14 | Antworten auf FAQ-Seiten, die erst beim Anklicken aufklappen; das Programm lässt sie heute weg |
| 1 | verbundene Buchstaben im PDF („ﬀ“, „ﬁ“) |
| 1 | Absatzwechsel mitten im Zitat |
| 1 | Dokument unter dieser Adresse nicht im Bestand (EU-Richtlinie) |

## Lösung

Die Zitate hängen an der Zeile im Quellenverzeichnis. Die Fassung enthält den Verweis; das Zitat dahinter wird bei Speichern,
Freigabe und Ausgabe neu am Original geprüft. Sperren und Löschen wirken darauf wie auf jedes feste Zitat. Keine neue Tabelle,
keine Umstellung des Bestands, Paketformat bleibt v1.

Regeln:

1. Ein Zitat stammt aus dem Dokument seiner Fußnote. Sonst bekommt es eine eigene Fußnote. Mehrere Zitate je Fußnote gehen.
2. Eine Fußnote ohne Zitat ist nur ein Hinweis. Ein gesperrtes Zitat oder eines, das nicht mehr im Original steht, verhindert
   Freigabe und Paket.
3. Die Seite heißt immer „PDF-Seite“. Steht ein Zitat auf mehreren Seiten, wird nachgefragt und nicht geraten.
4. „Steht wörtlich im Original“ heißt nicht „trägt den Satz“. Das prüft erst Schritt 4 der Reihenfolge.

## Drei Stufen

**Stufe 1: ansehen und ausprobieren, nur am Übungsbestand**

- Klick auf eine Fußnote zeigt ihre Zitate mit Umgebung und Link zum Original. Im Quellenverzeichnis steht „3 Zitate“.
- Die Claude-Sitzung trägt Zitate zu vorhandenen Fußnoten nach und nennt alle, die sie nicht findet.
- Beim Schreiben können Zitate nicht unbemerkt verloren gehen.
- Das Paket enthält die Zitate. Bei Papieren aus dem Lobbyregister bleibt das Datum am Zitat leer (siehe „Nebenbei gefunden“).
- Probe mit einer Kopie von Artikel 2. Danach sieht die Autorin es sich an.

**Stufe 2: sicher und schnell genug für den echten Bestand**

- KI-Modelle bekommen die Zitate der Fußnoten nicht und können Quellenzeilen nicht ändern.
- Ist ein Zitat gesperrt, bleiben Name und Adresse der Quelle sichtbar; „Zitat herausnehmen“ macht eine neue Fassung.
- Prüfungen lesen gebündelt. Ziel bei 150 Zitaten: Öffnen etwa 1 s, Speichern unter 2 s (vorher mit 126 Zitaten 7 s und 4 s).
  Gemessen an der Kopie mit 157 Zitaten: Öffnen 0,5 s, Speichern 0,6 s.
- Druckansicht und Vergleich der Fassungen bleiben sauber.

**Stufe 3: neue Artikel ohne Handarbeit**

- Ein Aufruf macht aus Entwurf und Zitaten den fertigen Artikel mit Fußnoten, Seiten und Quellenverzeichnis. Das ersetzt die
  Bauskripte der Artikel 2 bis 4.
- Bei Lobbypapieren zeigt er das Datum im Dokument und das Versanddatum; beide kommen in den Namen der Quelle.
- Erster echter Einsatz: das Dossier Gaskraftwerke.
- Probe an einer Kopie mit den Entwürfen der Artikel 3 und 4: Text gleich, Fußnoten und Quellen gleich, außer wo ein Zitat nicht
  prüfbar ist (FAQ, verbundene Buchstaben) oder von einem Lobbypapier nur der Registertext gespeichert ist (dann ohne Seite).

**Später, jeweils mit eigenem Ja:** aufgeklappte FAQ-Texte, verbundene Buchstaben, Zitate aus Rechercheaufträgen direkt an die
Quellenzeile (berührt bestehende Tests), Datumsvergleich als Hinweis.

## Entscheidungen, mit Empfehlung

1. **Vorhandene Artikel:** Zitate erst nachtragen, wenn ein Artikel ohnehin eine neue Fassung braucht. Alle drei sind bei Denkgut
   als Fassung 1 festgeschrieben.
2. **Gesperrtes Zitat:** Name und Adresse der Quelle bleiben sichtbar, außer das ganze Dokument ist gesperrt. Das ändert eine
   Schutzregel (Stufe 2).
3. **Aufklappbare FAQ-Texte:** in Stufe 1 bis 3 noch nicht. Das Programm nennt solche Zitate, die Fußnote behält ihren Link.

## Folge für KI-Hilfe

„Anderer Stil“ und Rechercheaufträge prüfen jede Quelle, aus der ein Artikel je zitiert hat. Wird eine davon später gesperrt, ist
KI-Hilfe für diesen Artikel dauerhaft abgeschaltet, auch wenn das Zitat herausgenommen ist. Diese strenge Regel bleibt.
Quellen, die keine externe KI erlauben, werden deshalb nur auf ausdrückliches Ja zitiert. In den drei Artikeln gibt es keine.

## Nebenbei gefunden

- **Datum auf der Belegseite von Artikel 2 (schon festgeschrieben):** Fußnote 54 (Otto) nennt beim Zitat „Dokument vom 28. Mai
  2024“. Das ist der Versandtag; das Papier ist vom 10.01.2024. In der Zeile darüber stehen beide Daten richtig. Bei Fußnote 19
  (Zalando) steht der 18. Juli 2025; das Papier selbst nennt nur Juli 2025.
- **Lücke beim Sperren:** Ein gesperrtes Dokument hinter einer Fußnote hält das Paket nur auf, wenn es zu einem Fall gehört.
  Wird in Stufe 1 geschlossen.
- **Lücke beim Löschen:** Wird ein Wortlaut gelöscht, bleibt derselbe Satz mit verbundenen Buchstaben stehen. Eigene kleine
  Aufgabe.

## Für den Bau

- Zeile: `12. [Name, PDF-Seite 5](https://…#page=5) [[A340]] [[A341]]`; **ein** gemeinsamer Leser für Quellenzeilen
  (`flowexport._LINE`, `flowtext._SOURCE`, `lesung_ansicht.anew`, Seiten, Befehl).
- **Eine** Funktion „Adresse → gespeicherte Originale“ für Befehl, Regel 1, Paket und Sperrprüfung, auch für Dokumente ohne
  Fall. PDF vor HTML vor Registertext. Regel 1 gilt in `Articles.problems()` und bei der Freigabe, nicht nur beim Speichern.
- Zitate aus Dokumenten, die nur Hinweis eines Falls sind, werden Aussagen ohne Fall; gleiche werden wiederverwendet.
- `add_verbatim_claim` bekommt eine Seite; heute zählt der erste Fund.
- Befehl in `redaktion/lesung_cli.py`, Regeln in `knowledge/`. Seine Ausgabe an die Sitzung wird entschieden und vermerkt wie bei
  `Reading.hand_out`; bei gesperrten Dokumenten nur „nicht prüfbar“.
- Der Artikel wird ganz geändert oder gar nicht. Nach einem Abbruch können unbenutzte Zitate bleiben.
- Der Server nimmt die Marken vor dem Anzeigen heraus und setzt sie nach Nummer und Adresse zurück; passt eine Zeile nicht
  mehr, wird mit einem klaren Satz abgelehnt. Anzeige über die vorhandene Adresse `/fliesstext/{slug}/zitat/{nr}`.
- `subjects.material` und `flowroles` lassen das Quellenverzeichnis aus; die Schutzprüfung sieht weiter alle Originale an.
- Paket: Zitate aus Zeile und Recherche ohne Doppelte (nach Original und Stelle); `denkgut-paket.md` und ADR-082 ergänzen.
- Art der Änderung: Protection. Ein Prototyp in einer Kopie brach in den betroffenen Testdateien keinen bestehenden Test; die
  ganze Reihe lief damit nicht. Neue Tests in eigener Datei, ganze Suite lokal, jede Bedingung einmal gebrochen.

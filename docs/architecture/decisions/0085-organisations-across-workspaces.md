# ADR-085: Übersicht der Organisationen über mehrere Arbeitsbereiche

Status: **Accepted** (angenommen von der Eigentümerin am 2.1.2027: „Ja, so bauen“)

Anlass: Dieselben Organisationen aus dem Lobbyregister kommen in mehreren Fällen vor. Jeder Fall liegt in einem eigenen
Arbeitsbereich, und kein Bereich liest einen anderen (ADR-060, ADR-062). Wer wo vorkommt, war deshalb nirgends zu sehen.

## Entscheidung

1. **Eine Seite der Redaktion liest über die Arbeitsbereiche hinweg.** Das ist die ausdrückliche Erlaubnis, die ADR-060 dafür verlangt. Sie gilt nur
   für diese Übersicht (`cases/actors.py`) und nur zum Lesen.
2. **Gezeigt wird nur:** Name, Registernummer, Stand und Ausgaben, wie der Registereintrag sie nennt; je Fall sein Titel, sein Arbeitsbereich, wie der Eintrag
   gefunden wurde und wie viele Stellungnahmen er dort hat. Keine Aussagen, Artikel, Notizen, Beschriftungen oder Texte.
3. **Nur Organisationen.** Das Feld `identity` des Registers muss `ORGANIZATION` sagen. Einzelpersonen und Einträge ohne diese Angabe bleiben weg.
4. **Nur Arbeitsbereiche der Stufe „Standard“.** Ein strengerer Bereich und einer ohne festgelegte Stufe werden nicht geöffnet, nur gezählt. Wird
   die Stufe während des Lesens verschärft, zählt das schon.
5. **Gesperrtes fehlt.** Was im Bereich des Falls nicht gezeigt werden darf, fehlt. Ein Eintrag, den einer der gelesenen Bereiche oder der öffentliche Bereich
   gesperrt hat, fehlt für alle. Wiederholt ein Titel oder Name gesperrten Wortlaut, steht dort „[gesperrt]“.
   Lässt sich bei einem Bereich der Stufe „Standard“ nicht feststellen, was er sperrt, zeigt die Seite keine Organisation.
6. **Lücken werden genannt:** wie viele Bereiche und Einträge fehlen und warum, ohne sie zu benennen.

## Folgen und Grenzen

- Gespeichert wird nichts, und nichts geht hinaus: kein Export, kein Modell. Jede weitere Nutzung braucht eine neue Entscheidung.
- Sperren in Bereichen, die nicht gelesen werden, kennt die Seite nicht.
- Gesperrter Wortlaut wird wie überall erst ab 20 Zeichen erkannt.
- Fälle im öffentlichen Bereich fehlen; die Seite sagt es.
- Gelesen wird nur ein Bereich auf dem heutigen Datenbankstand. Ein älterer wird nicht umgestellt, sondern als nicht lesbar gezählt, bis er einmal geöffnet wurde.
- Von Hand hinzugefügte Papiere zählen nicht mit, denn ihnen fehlt die Registernummer.
- Die Angaben stammen von den Organisationen selbst. Dass jemand in einem Fall vorkommt, zeigt keinen Einfluss auf ein Gesetz.
- Das Programm unterstellt eine einzige Person an diesem Rechner. Bei mehreren Benutzern gilt diese Erlaubnis nicht weiter.

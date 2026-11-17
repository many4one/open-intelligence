# Fallbeispiel: Kapazitätsmarkt und neue Gaskraftwerke (StromVKG)

Stand: 17.11.2026. Zweiter Fall, erster mit automatischer Sammlung (`case collect`). Die
Befunde unten sind eine erste Durchsicht durch das System und Claude, **nicht** durch eine
prüfende Person.

## Frage

Wer hat am Gesetz zur Sicherung der Versorgungssicherheit Strom und zur Bereitstellung
neuer Kapazitäten (Strom-Versorgungssicherheits- und Kapazitätengesetz, StromVKG)
mitgewirkt, und welche Formulierungen aus Stellungnahmen finden sich in den Fassungen des
Gesetzes wieder?

## Was die Quellen zum Gesetz selbst sagen

- **DIP-Vorgang 334922**, Stand „Verkündet“. Gesetzentwurf der Bundesregierung BR-Drs. 293/26
  (15.5.2026) und BT-Drs. 21/6279 (8.6.2026), Beschlussempfehlung BT-Drs. 21/6998 (8.7.2026),
  Gesetzesbeschluss BR-Drs. 410/26 (10.7.2026).
- **Finanzierung** (Gesetzentwurf, BT-Drs. 21/6279, S. 3–4): Der Kapazitätsmarkt für 2031 ist
  „durch die Einführung einer Umlage zu finanzieren“. Das Umlageverfahren soll ein für 2027
  geplantes Gesetz zum Kapazitätsmarkt regeln. Geschätzte Förderkosten: 1 bis 3 Mrd. Euro im
  Jahr 2031, danach 0,9 bis 2,3 Mrd. Euro jährlich bis 2045.
- **Gesetzesbeschluss** (BR-Drs. 410/26, S. 53): Der Anspruch besteht gegenüber den
  Netznutzern nach § 2 Nummer 8 des Energiefinanzierungsgesetzes und wird durch ein
  Umlageverfahren ausgeglichen. § 87 behält Teile des Gesetzes der beihilferechtlichen
  Genehmigung vor.
- Nicht aus den gesammelten Dokumenten belegt: Angaben einer Web-Zusammenfassung zu „bis zu
  35 Milliarden Euro“ und zur Genehmigung durch die EU-Kommission im September 2026.

## Gesammelt

`case collect stromvkg --dip-vorgang 334922` im Arbeitsbereich `fall-stromvkg`:

- **DIP:** 17 Dokumente des Vorgangs, davon 4 Fassungen als Zieltexte.
- **Lobbyregister:** 53 Einträge, deren Regelungsvorhaben das Gesetz nennen, davon 30 mit
  der Drucksachennummer, die übrigen nur über den Titel. Dazu 87 Stellungnahmen mit Text.
- **Referentenentwurf:** 18 Einträge nennen ihn (BMWE, 27.4.2026). Er ist noch nicht geladen
  (`--draft-bill`).

Auffällig: TenneT führt ein Sammel-Regelungsvorhaben („Systemstabilität und
Versorgungssicherheit“), an dem 34 Stellungnahmen seit 2024 hängen. Die meisten haben keinen
gemeinsamen Wortlaut mit dem Gesetz.

## Abgleich (alle 87 Stellungnahmen gegen 4 Fassungen, 27 Sekunden)

- 27 Stellungnahmen teilen Wortlaut mit mindestens einer Fassung, 60 nicht.
- 4 Stellungnahmen bestehen zu mehr als der Hälfte aus Gesetzestext (Synopse oder Zitat).
  Bei einer TenneT-Stellungnahme vom 7.5.2026 ist es der vollständige Entwurf.
- **Wortlaut, der erst in der Beschlussempfehlung steht** und in einer älteren Stellungnahme
  vorkommt: 2 Passagen, beide von TenneT.
  - TenneT, 9.6.2026: „im Fall von durch die Übertragungsnetzbetreiber veranlassten netz- und
    systembedingten Maßnahmen sowie im Fall von regulatorisch vorgeschriebenen Schwarzstart-
    und Betriebsversuchen“. In BT-Drs. 21/6998, S. 128, steht dies mit „Netzbetreiber“; im
    Regierungsentwurf fehlt es.
  - TenneT, 7.5.2026: „die Herleitung des Reduktionsfaktors des Anlagenpools nach § 24
    Absatz 2 …“, ebenfalls nur in der Beschlussempfehlung.

  Ob die Formulierungen über TenneT in den Ausschuss kamen, zeigen die Dokumente nicht.
  Änderungsanträge der Fraktionen (Ausschussdrucksachen) sind nicht gesammelt.

## Grenzen

- **Ohne Referentenentwurf** bleibt offen, ob Stellungnahmen vom April und Mai das
  Ministerium zitieren oder das Ministerium sie übernommen hat. Das betrifft etwa VKU mit 44
  Passagen.
- **Nicht gesammelt:** Stellungnahmen zur Anhörung im Ausschuss für Wirtschaft und Energie
  (bundestag.de) sowie Ausschussdrucksachen. Beide sind nicht über DIP erreichbar.
- **Urheberrecht:** Texte von Stellungnahmen können geschützt sein (Hinweis des
  Lobbyregisters). Die Seiten sind für die lokale Prüfung gedacht.
- **Selbstangaben:** Lobbyregister-Einträge sind Selbstangaben. Dass ein Eintrag das Gesetz
  nennt, belegt keine Mitwirkung.

## Nachvollziehen

```bash
uv run open-intelligence workspace create fall-stromvkg --actor NAME
uv run open-intelligence case create stromvkg --title "…" --anchor dip-vorgang:334922 --min-tokens 12 --workspace fall-stromvkg --actor NAME
uv run open-intelligence case collect stromvkg --dip-vorgang 334922 --workspace fall-stromvkg --actor NAME
uv run open-intelligence case confirm stromvkg --role target --workspace fall-stromvkg --actor NAME
uv run open-intelligence case confirm stromvkg --role source --workspace fall-stromvkg --actor NAME
uv run open-intelligence case compare stromvkg --out ~/open-intelligence-data/cases/fall-stromvkg/ansicht --workspace fall-stromvkg --actor NAME
```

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

`case collect stromvkg --dip-vorgang 334922` im Arbeitsbereich `fall-stromvkg`, danach
`--no-lobbyregister --draft-bill` für den Referentenentwurf:

- **DIP:** 17 Dokumente des Vorgangs, davon 4 Fassungen als Zieltexte.
- **Lobbyregister:** 53 Einträge, deren Regelungsvorhaben das Gesetz nennen, davon 30 mit
  der Drucksachennummer, die übrigen nur über den Titel. Dazu 87 Stellungnahmen mit Text.
- **Referentenentwurf** des BMWE vom 27.4.2026, verlinkt in 18 Registereinträgen, als erste
  Fassung (T1). Die heruntergeladene Datei trägt „v=2“ und wurde zuletzt am 9.6.2026
  geändert. Dass sie dem Stand vom 27.4. entspricht, ist nicht belegt.

Auffällig:

- TenneT führt ein Sammel-Regelungsvorhaben („Systemstabilität und Versorgungssicherheit“),
  an dem 34 Stellungnahmen seit 2024 hängen. Die meisten haben keinen gemeinsamen Wortlaut
  mit dem Gesetz.
- **Die Beschriftung „Stellungnahme“ im Register sagt nicht, was in der Datei steht.**
  - S48 („TenneT, Stellungnahme 7.5.2026“) ist ein Dokument mit dem Titel „Referentenentwurf
    des Bundesministeriums für Wirtschaft und Energie“. Es enthält aber Wortlaut, der im
    amtlichen Referentenentwurf fehlt; ob es eine bearbeitete oder eine spätere
    Entwurfsfassung ist, zeigt das Dokument nicht.
  - S47 (4.5.2026) ist die „4-ÜNB-Stellungnahme im Rahmen der Verbändeanhörung“, also die
    gemeinsame Stellungnahme der vier Übertragungsnetzbetreiber, eingereicht über TenneT.
  - S49 (9.6.2026) heißt „Technische Anpassungsvorschläge der 4ÜNB fürs StromVKG“ und stellt
    Kabinettsentwurf, Änderungen und Begründung gegenüber.

  Jede Seite `text-S…html` zeigt deshalb den vollständigen gespeicherten Text.

## Abgleich (87 Stellungnahmen gegen 5 Fassungen, 41 Sekunden)

- 27 Stellungnahmen teilen Wortlaut mit mindestens einer Fassung, 60 nicht.
- 36 Passagen stehen erst in einer späteren Fassung. Bei 13 davon ist die Stellungnahme
  älter als die Fassung; die übrigen zitieren eine Fassung, die es schon gab (etwa S49 den
  Kabinettsentwurf).

### Kandidaten für Übernahmen (zu prüfen)

1. **Kostenerstattung der Übertragungsnetzbetreiber über eine Umlage.**
   - Die 4-ÜNB-Stellungnahme vom 4.5.2026 (S47) schlägt in Anführungszeichen vor: „Die
     Übertragungsnetzbetreiber haben einen finanziellen Anspruch auf Ausgleich der ihnen auf
     Grund der Durchführung des Gesetzes ab dem Jahr 2026 entstehenden Kosten zuzüglich einer
     angemessenen, mindestens kostendeckenden kapitalmarktüblichen Verzinsung. Hierzu zählen
     alle Kosten, die aus den ihnen zugewiesenen Aufgaben und Pflichten resultieren,
     insbesondere alle damit im Zusammenhang stehenden Dienstleistungs- und Personalkosten.“
     Die Kosten sollen spätestens ab 2031 über eine Umlage gedeckt werden, sonst über einen
     Anspruch gegen den Bund.
   - Im Referentenentwurf (27.4.) fehlt eine solche Regelung.
   - Im Regierungsentwurf (BR-Drs. 293/26 vom 15.5., S. 63) steht: „Die den
     Übertragungsnetzbetreibern auf Grund der Durchführung des Gesetzes ab dem Jahr 2026
     entstehenden Administrationskosten zuzüglich einer angemessenen, kapitalmarktüblichen
     Verzinsung werden über ein Umlageverfahren ausgeglichen. Hierzu zählen alle Kosten, …“
     Der zweite Satz ist mit 22 von 22 Wörtern gleich.
   - Der Gesetzesbeschluss (BR-Drs. 410/26, S. 53) richtet den Anspruch gegen die Netznutzer
     nach § 2 Nummer 8 des Energiefinanzierungsgesetzes, ausgeglichen durch ein
     Umlageverfahren.
2. **Schwarzstart-Ausnahme.** Die 4 ÜNB schlagen am 9.6.2026 (S49) vor: „im Fall von durch die
   Übertragungsnetzbetreiber veranlassten netz- und systembedingten Maßnahmen sowie im Fall
   von regulatorisch vorgeschriebenen Schwarzstart- und Betriebsversuchen“. Die
   Beschlussempfehlung (BT-Drs. 21/6998, S. 128) übernimmt das mit „Netzbetreiber“; in keinem
   Entwurf steht es.
3. **Reduktionsfaktor des Anlagenpools.** Die Passage „die Herleitung des Reduktionsfaktors des
   Anlagenpools …“ steht in S48 und in der Beschlussempfehlung, aber in keinem Entwurf.

Gleicher Wortlaut und zeitliche Reihenfolge zeigen nicht, wer die Formulierung veranlasst
hat. Andere Wege (Gespräche, Ressortabstimmung, Änderungsanträge der Fraktionen) sind nicht
gesammelt.

## Grenzen

- **Referentenentwurf:** Nur eine Fassung ist geladen, und ihr Stand ist nicht belegt (siehe
  oben). Weitere Zwischenstände (Ressortabstimmung, Kabinettsvorlage) sind nicht öffentlich.
- **Nicht gesammelt:** Stellungnahmen zur Anhörung im Ausschuss für Wirtschaft und Energie
  (bundestag.de) sowie Ausschussdrucksachen. Beide sind nicht über DIP erreichbar.
- **Urheberrecht:** Texte von Stellungnahmen können geschützt sein (Hinweis des
  Lobbyregisters). Die Seiten sind für die lokale Prüfung gedacht.
- **Selbstangaben:** Lobbyregister-Einträge sind Selbstangaben. Dass ein Eintrag das Gesetz
  nennt, belegt keine Mitwirkung.

## Nachvollziehen

```bash
uv run open-intelligence workspace create fall-stromvkg --protection standard --actor NAME
uv run open-intelligence case create stromvkg --title "…" --anchor dip-vorgang:334922 --min-tokens 12 --workspace fall-stromvkg --actor NAME
uv run open-intelligence case collect stromvkg --dip-vorgang 334922 --draft-bill --workspace fall-stromvkg --actor NAME
uv run open-intelligence case confirm stromvkg --role target --workspace fall-stromvkg --actor NAME
uv run open-intelligence case confirm stromvkg --role source --workspace fall-stromvkg --actor NAME
uv run open-intelligence case compare stromvkg --out ~/open-intelligence-data/cases/fall-stromvkg/ansicht --workspace fall-stromvkg --actor NAME
```

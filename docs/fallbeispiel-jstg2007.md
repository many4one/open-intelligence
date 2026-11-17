# Fallbeispiel: Formulierungen des Bankenverbands im Jahressteuergesetz 2007

Stand: 17.11.2026. Erster Test des Textabgleichs (`documents/reuse.py`, ohne Sprachmodell) an
einem öffentlich bekannten Fall. Bekannt war aus dem Abschlussbericht des 4. Untersuchungs-
ausschusses (BT-Drs. 18/12700) und aus der Recherche von abgeordnetenwatch.de (2020), dass
Formulierungen aus zwei Schreiben des Bundesverbands deutscher Banken an das BMF in den
Gesetzentwurf und das Jahressteuergesetz 2007 eingeflossen sind.

Was der Abgleich zeigt, ist **gemeinsamer Wortlaut**. Wer ihn zuerst geschrieben hat, warum er
übernommen wurde und welche Folgen er hatte, zeigt er nicht; dafür stehen hier nur die Aussagen
der genannten Quellen. Die Durchsicht der Treffer stammt vom ausführenden KI-Agenten, nicht von
einer menschlichen Prüferin.

## Quellen

| Dokument | Herkunft | Original (ID, SHA-256-Anfang) |
| --- | --- | --- |
| Schreiben Bankenverband an BMF, 20.12.2002 (4 S., Scan) | abgeordnetenwatch.de, Kopie aus MAT A-Bankenverband-1 | PDF `70e2bbe48171` (104cfae23ef775ba), OCR-Text `3ff7f8f0d293` (d38aecda8f376897) |
| Schreiben Bankenverband an BMF, 9.1.2003, mit Formulierungsvorschlag (6 S., Scan) | abgeordnetenwatch.de, Kopie aus MAT A-Bankenverband-1 | PDF `5cf2e8257eb4` (d09be567e5fc8af3), OCR-Text `85729939dd57` (217775c5594ba194) |
| Gesetzentwurf JStG 2007, BR-Drs. 622/06 (1.9.2006) | DIP | Text `20c1fe56d308` (c1a8e9a38bf88787) |
| Gesetzentwurf JStG 2007, BT-Drs. 16/2712 (25.9.2006) | DIP | Text `68fabf081ee9` (34d7cc537e267847), PDF `43c9157195a8` (6b49a697c339100a) |
| Beschlussempfehlung Finanzausschuss, BT-Drs. 16/3325 | DIP | Text `50a91c829427` (b5555bd33a15933b) |
| Gesetzesbeschluss, BR-Drs. 835/06 (16.11.2006, Scan) | DIP | PDF `a7a5fc8a87e2` (80e3847b5c0fdb71), OCR-Text `afa6770cf570` (3977eca31bf15e1c) |
| Abschlussbericht 4. Untersuchungsausschuss, BT-Drs. 18/12700 | DIP | Text `4ed5bd9a12fc` (0039dce366d0e0ca) |

Alle Originale liegen im lokalen Speicher `$OI_STORE` (bei der Ownerin
`~/open-intelligence-data/store`, nicht im Repository): DIP-Dokumente im öffentlichen Bereich, die Briefe und alle
OCR-Texte im privaten Arbeitsbereich `fall-jstg2007` (externe Modellverarbeitung gesperrt).
OCR: Apple Vision (auf dem Rechner, Deutsch, 300 dpi), ohne Sprachkorrektur. OCR-Texte sind
abgeleitete Fassungen; Positionen beziehen sich auf sie, nicht auf die Bilder.

## Ergebnisse

### 1. Brief vom 20.12.2002 → Begründung des Gesetzentwurfs

Fünf zusammenhängende Passagen der Seiten 1–2 des Briefs stehen in der Begründung zu § 20
Abs. 1 Nr. 1 Satz 4 („Zu Doppelbuchstabe aa … Allgemein“) auf **Seite 47 der BT-Drs. 16/2712**
und gleichlautend in BR-Drs. 622/06:

| Passage (Anfang) | identische Wörter |
| --- | --- |
| „… in der Praxis … Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften …“ | 114 / 129 |
| „In Übereinstimmung mit den internationalen Regelungen sehen die Börsenbedingungen vor …“ | 27 / 27 |
| „… integraler Bestandteil des … Geschäftsbesorgungsvertrages; die Banken sind mithin …“ | 50 / 53 |
| „… die Aktien einschließlich der Dividende … Ihren objektiven Ausdruck findet die Erwartungshaltung im Börsenpreis …“ | 157 / 170 |
| „In dem Sonderfall eines sogenannten Leerverkaufes …“ | 95 / 99 |

Systematische Änderungen: „Ausschüttungstermin“/„Hauptversammlung“ → „Gewinnverteilungsbeschluss“,
„Die Zielsetzung ist … festzulegen“ → „Mit der Regelung wird … festgelegt“, „Veräußerer“ →
„Verkäufer“. Weitere Unterschiede sind OCR-Fehler im Brief („intemationalen“, „dic“, „AQ“).

Der Untersuchungsausschuss hebt nur die Leerverkauf-Passage hervor (BT-Drs. 18/12700,
Sondervotum); der Abgleich zeigt, dass praktisch der gesamte allgemeine Teil der Begründung dem
Brief folgt. Der Brief selbst hält auf Seite 4 fest, dass Leerverkäufe über ausländische Banken
oder Verwahrstellen nicht erfasst werden können.

### 2. Brief vom 9.1.2003 → § 20 Abs. 1 Nr. 1 Satz 4 EStG

Der Formulierungsvorschlag (Anlage, Seite 3: neue „Nr. 1a“) steht als Satz 4 im Entwurf
(BT-Drs. 16/2712) und im **Gesetzesbeschluss** (BR-Drs. 835/06, Seite 6):

> Vorschlag: „Einnahmen, die an Stelle der Bezüge im Sinne der Nummer 1 von einem anderen als
> dem Anteilseigner nach Absatz 2a bezogen werden, wenn dieser die Anteile mit
> Dividendenberechtigung erworben aber ohne Dividende erhalten hat;“
>
> Gesetz: „Als sonstige Bezüge gelten auch Einnahmen, die an Stelle der Bezüge im Sinne des
> Satzes 1 von einem anderen als dem Anteilseigner nach Absatz 2a bezogen werden, wenn die
> Aktien mit Dividendenberechtigung erworben, aber ohne Dividendenanspruch geliefert werden;“

25 von 29 Wörtern im gemeinsamen Teil identisch (Unterschiede: „der Nummer“ → „des Satzes“,
„dieser“ entfällt, „Anteile“ → „Aktien“); das Satzende ist umformuliert. Ebenfalls übernommen:
die Zuflussregel (§ 44 Abs. 1, „… im Sinne des § 20 Abs. 1 Nr. 1a gelten diese
Zuflusszeitpunkte entsprechend“ → „Nr. 1 Satz 4“) und die Abführungsfrist (25 / 27 Wörter).

Die Abzugspflicht für das den Verkauf ausführende **inländische** Kreditinstitut oder
Finanzdienstleistungsinstitut steht sinngemäß in Vorschlag und Gesetz (§ 44 Abs. 1 Satz 3), aber
nicht wortgleich; der Abgleich findet hier nur Bruchstücke. Dass diese Beschränkung auf inländische
Institute das Schlupfloch offenließ, ist die Bewertung des Untersuchungsausschusses und von
abgeordnetenwatch, kein Ergebnis des Abgleichs.

### 3. Beschlussempfehlung

Die Beschlussempfehlung (BT-Drs. 16/3325) enthält keine der Passagen; sie gibt die Begründung
des Regierungsentwurfs nicht wieder. Ob der Ausschuss den Wortlaut berührt hat, ist über den
Vergleich Entwurf ↔ Gesetzesbeschluss zu prüfen: Satz 4 ist dort unverändert.

## Grenzen

- **Rauschen:** Neben den Übernahmen findet der Abgleich viele kurze Treffer auf
  Gesetzessprache („im Sinne des § 43 Abs. 1 Satz 1 Nr. 1“). Sie sind kein Beleg; ein Filter
  für reine Verweisketten fehlt noch.
- **OCR:** Briefe und Gesetzesbeschluss sind Scans. OCR-Fehler erscheinen als Unterschiede; im
  zweispaltigen Gesetzesbeschluss ist die Zeilenfolge teils vertauscht, sinngleiche Stellen
  werden dann nicht gefunden.
- **Nur Wortlaut:** sinngemäße Übernahmen (wie die Beschränkung auf inländische Institute)
  findet der Abgleich nicht; dafür wären Embeddings als Kandidatensuche nötig.
- **Herkunft der Briefe:** Kopien aus den Akten des Untersuchungsausschusses, veröffentlicht von
  abgeordnetenwatch.de; nicht aus einer amtlichen Schnittstelle.

## Nachvollziehen

Alle Paare auf einmal, mit Übersicht und Nebeneinander-Ansicht je Paar als HTML
(Vergleichsauftrag: [examples/vergleich-jstg2007.json](../examples/vergleich-jstg2007.json)):

```bash
uv run open-intelligence compare examples/vergleich-jstg2007.json --out ~/open-intelligence-data/cases/fall-jstg2007/ansicht --actor NAME
```

Oder als Fall in der Datenbank des Arbeitsbereichs, aus dem der Auftrag erzeugt wird
(liefert dieselben Paarseiten):

```bash
uv run open-intelligence case import jstg2007 examples/vergleich-jstg2007.json --workspace fall-jstg2007 --actor NAME
uv run open-intelligence case compare jstg2007 --out ~/open-intelligence-data/cases/fall-jstg2007/ansicht-fall --workspace fall-jstg2007 --actor NAME
```

Einzelne Paare als Textausgabe:

```bash
uv run python scripts/text_reuse.py 3ff7f8f0d293 43c9157195a8 --workspace fall-jstg2007 --actor NAME
```

```bash
uv run python scripts/text_reuse.py 85729939dd57 afa6770cf570 --workspace fall-jstg2007 --actor NAME
```

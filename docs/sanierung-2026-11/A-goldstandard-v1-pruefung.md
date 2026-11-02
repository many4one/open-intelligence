# Phase A – Unabhängige Prüfung des Goldstandards v1

Geprüft wurden alle 96 bestätigten Goldstellen (101 Stellen-Frage-Paare) gegen die
vollständigen amtlichen PDFs der acht Dokumente (Release `e7a-pdf-extraction-41468708703`,
Archiv-SHA-256 `53e9ae2a…`, acht Einzel-Digests im
[Eingabemanifest](../../experiments/sanierung/phase-b/inputs/pdf-manifest.json)), die
Entstehung (PR #49, #51, #63, #65), die Bewertungsregeln
([gold-bewertungsleitfaden.md](../gold-bewertungsleitfaden.md)), die Pflichtfaktgruppen und
die drei Fragen. Die Klassifikation jeder Stelle steht maschinenlesbar in
[`eval/gold/v1-audit-2026-11/classification.jsonl`](../../eval/gold/v1-audit-2026-11/README.md).
Gold v1 bleibt unverändert; seine Messwerte werden nicht umgedeutet.

## 1. Ergebnis in einem Satz

Gold v1 ist ein sorgfältig provenienzgesichertes **Verzeichnis von Textstellen**, aber kein
Massstab für Recherchequalität: 34 der 96 Stellen sind nackte Tabellenzellen ohne eigene
Aussage, 22 weitere sind nur mit Kontext verständlich, 62 von 96 Stellen stammen aus einem
einzigen Dokument (21/915), und alle Relevanz-2-Einheiten der Frage de-1 liegen auf zwölf
PDF-Seiten, sieben davon allein auf Seite 2 von 21/7322. Wichtige Aussagen der Dokumente
fehlen, einzelne Bewertungen sind inkonsistent, und die Messgrösse (Stellen-Recall bei k
Passagen) hat neun Experimente auf Ranking-Feinarbeit gelenkt, die der eigentlichen
Antwortqualität nichts gebracht hat.

## 2. Klassifikation

| Klasse | Bedeutung | Stellen | davon de-1 / de-3 / de-4 |
| --- | --- | ---: | --- |
| **A** | eigenständig sinnvoller Beleg (Gegenstand, Wert, Zeit im Zitat oder zeitunabhängig) | 31 | 15 / 10 / 8 |
| **B** | nur mit zusätzlichem Kontext sinnvoll (Stichtag, Gegenstand, Caption oder Spaltenkopf stehen woanders) | 22 | 12 / 5 / 7 |
| **C** | redundant zu einer anderen Stelle desselben Dokuments und Sachverhalts, oder Nebensache | 9 | 6 / 2 / 0 |
| **D** | als Belegeinheit ungeeignet: nackte Tabellenzelle oder mehrdeutige Zeichenkette | 34 | 34 / 0 / 0 |

Zusätzlich sind 13 Stellen mit Problemen markiert (Notizen `INKONSISTENT`, `STRITTIG`,
`FRAGMENT`, `IDENTISCHER WORTLAUT`). Zählweise: `summary.json`.

### 2.1 Klasse D: die Tabellenzellen G69–G102 und G84

Die 34 Zellen gehören zu zwei Tabellen auf den Seiten 3 bis 5 von 21/915.

**Tabelle „Kalenderjahr / Anzahl der Fälle“ (G69–G84, Seite 3).** Das Zitat `2001 1` hat ohne
Caption, Spaltenkopf, den Einleitungssatz („Die sich derzeit in Bearbeitung befindlichen
Cum/Cum-Verdachtsfälle verteilen sich wie folgt auf die betroffenen
Kalenderjahre/Veranlagungszeiträume“) und den Stichtag 31.12.2024 aus Seite 2 keinerlei
Bedeutung. Die Zelle `253` (G84) kommt im Dokument dreimal vor und dupliziert G13/G43. Die
fachliche Aussage der Tabelle ist nicht die Einzelzelle, sondern ihre Form: **alle 253
laufenden Verdachtsfälle betreffen Veranlagungszeiträume bis 2015, 156 davon die Jahre
2012–2015** – das stützt die Regierungsaussage, dass nach § 36a EStG keine Fälle mehr
aufgegriffen wurden (G22/G45). Diese Aussage steht in keiner Goldstelle.

**Tabelle „Finanzielle Rückstellungen nach Instituten“ (G85–G102, Seiten 4–5).** Achtzehn
anonymisierte Zeilen `Institut n Betrag`. Ohne Caption, Spaltenkopf („Betrag in Euro“) und
Einleitung (18 Institute, Rückstellungen wegen etwaiger Straf- und Steuernachzahlungen) sind
sie bedeutungslos; einen Stichtag nennt das Dokument nicht. Die informativen Angaben derselben
Antwort fehlen im Gold vollständig: die Tabellen **nach Bundesland** (Hessen 476,0 Mio.,
Baden-Württemberg 224,0 Mio., Bayern 26,3 Mio. Euro …) und **nach Institutsgruppe** (sonstige
Institute 493,8 Mio., öffentlich-rechtliche 220,3 Mio., Genossenschaftsbanken 22,0 Mio. Euro)
sowie die daraus folgende Gesamtsumme von rund **736 Mio. Euro** (alle drei Tabellen summieren
sich identisch). Diese Summe ist die Zahl, die ein Rechercheergebnis zu de-1 braucht, und sie
erlaubt den Vergleich mit den 638 Mio. Euro der BaFin-Abfrage 2025/26 (G20) und den 0,74 Mrd.
Euro des von den Fragestellern zitierten BMF-Dokuments (20/14011). Keine dieser Beziehungen ist
im Gold abgebildet.

Die Messung zählt alle Zellen einer Tabelle als eine Einheit, was den Recall-Nenner korrekt
hält. Aber die Verlustmatrizen und Fehlendenlisten (E7b, E8a) zählen 34 „fehlende Stellen“, die
E8a-Diskussion des Budgets (E9a) rechnet mit „vollständigen Tabellen“, und die
Caption-innerhalb-4.000-Zeichen-Regel ist ein technischer Behelf für ein konzeptionelles
Problem: Die Zelle ist nicht die Belegeinheit.

### 2.2 Klasse B: Kontextabhängigkeit ist die Regel, nicht die Ausnahme

Beispiele (Seitenangaben aus dieser Prüfung):

- G1, G2, G3, G4/G14, G15, G32 (20/12988 S. 1–2, 21/548 S. 2, 21/915 S. 2–3): Der Stichtag
  steht ein bis zwei Sätze vor dem Zitat, der Gegenstand (Cum/Ex oder Cum/Cum) im Satz davor.
  G4 beginnt mit „Bei insgesamt 81 weiteren Fällen“ und läuft über den Seitenumbruch 2/3.
- G19 (21/7322 S. 2): „Auf Grundlage der Meldungen ergibt sich ein Wert von 4,8 Mrd. Euro.“
  Was gemeldet wurde, von wem, und dass es „keine fiskalische Bewertung“ ist, steht in den
  Sätzen davor und danach (G55–G58).
- G23 (21/915 S. 17): „ein Rückgang von 75 Prozent bei den Aktienübertragungen“ – die
  Vergleichsperioden 2013–2015 gegen 2016–2018, die Datenbasis (Clearstream-Settlementdaten) und
  der Bezug (um den Dividendenstichtag) stehen in den vorangehenden Sätzen.
- G30 (21/548 S. 5): ein Klammerfragment aus einer Frage, kein Satz.
- G57/G58 (21/7322 S. 2–3): „Dieser Wert erfasst …“, „bei diesen Angaben“ – anaphorisch.

Ein Retrievalsystem, das solche Stellen als 3.000-Zeichen-Passagen findet, hat damit noch
nicht die Aussage gefunden; es hat ein Fragment gefunden, dessen Bedeutung erst der Leser
rekonstruiert. Gold v1 kennt das Problem (`needs_context`, `context_anchors`), aber die
Messung ignoriert diese Felder: Ein Treffer zählt, sobald das Zitat in der Passage steht.

### 2.3 Klasse C: Mehrfachzählung derselben Aussage

| Sachverhalt | Goldstellen | Wirkung in der Messung |
| --- | --- | --- |
| 81 Fälle / 226,7 Mio. Euro (21/915 S. 2–3) | G4 und G14: **identischer Wortlaut**, zwei Stellen | 96 statt 95 verschiedene Stellen |
| 253 Fälle / 7,3 Mrd. Euro (21/915) | G13 (S. 2) und G43 (S. 7) | zwei R2-Einheiten für de-1 |
| „nicht seriös abschätzbar“ (21/915 S. 7) | G25 und G26 (Folgesätze) | zwei R2-Einheiten für de-3 |
| Definition Cum/Cum (21/915 S. 7) | G52 und G53 (Folgesätze) | zwei R2-Einheiten |
| keine Fälle nach § 36a (21/915) | G22 (S. 12) und G45 (S. 16) | zwei Einheiten, einmal Relevanz 1, einmal 2 |
| Aufteilung der 4,8 Mrd. (21/7322 S. 3) | G49 und G50 (ein Absatz) | zwei R2-Einheiten |
| Zahlungen nur aus abgeschlossenen Fällen (21/915 S. 6) | G59 und G60 (Folgesätze) | zwei R2-Einheiten |
| Vorbehalte zur 4,8-Mrd.-Zahl (21/7322 S. 2–3) | G55, G56, G57, G58, jeweils für de-1 **und** de-3 | acht R2-Zähler für einen Absatz |

Folge: Eine einzige Passage (21/7322 S. 2–3) deckt für de-1 neun R≥1-Einheiten und acht
R2-Einheiten ab (E9a nennt genau diesen Kandidaten `e7b-dea12542…`). Die 26 R2-Einheiten von
de-1 liegen auf zwölf Seiten in drei Dokumenten; die zwölf R2-Einheiten von de-3 auf sechs
Seiten; die sieben von de-4 auf sechs Seiten. Ein Verfahren, das zwei bestimmte Seiten von
21/7322 und 21/915 nach oben bringt, gewinnt die Hälfte des de-1-Recalls, ohne dass die
Antwort besser würde.

### 2.4 Bewertungsinkonsistenzen (Klasse A/B mit Notiz)

- **G5** (21/915 S. 6, „erfolgt keine Erfassung der … bereits gezahlten Beträge“): Owner 1,
  Claude und ChatGPT 2. Für de-4 („tatsächlich zurückerhalten“) ist das die direkte Antwort:
  Die Zahl existiert in den Dokumenten nicht. Fachlich Relevanz 2.
- **G6/G7 gegen G8** (20/14669 S. 4–5): Die Regierungsaussagen zu Rückforderung (April 2020)
  und Begleichung (2020) erhalten 1, das von der Regierung zitierte PUA-Zitat („Die Warburg
  Gruppe hat alle Cum-Ex-Gelder zurückgezahlt“) erhält 2. Das widerspricht der eigenen
  Sprecherregel (Dritte höchstens wie Regierung).
- **G19 gegen G49/G50**: Die Kopfzahl 4,8 Mrd. Euro erhält 1, ihre Teilbeträge 2.
- **G22 gegen G45**: derselbe Sachverhalt, 1 und 2.
- **G40, G41, G48**: Details (KVGs ohne Rückstellungen; eine KVG mit Garantie; drei Meldungen
  der Wertpapieraufsicht) erhalten 2 für „wichtigste Ergebnisse“.
- **Herkunft der Pflichtfaktlisten:** Die Listen stammen von ChatGPT und wurden vom Owner
  übernommen („not adjudicated“ in `questions.json`). Das ist dokumentiert, aber keine
  unabhängige fachliche Festlegung.

### 2.5 Fehlende Aussagen (in den Originalen vorhanden, im Gold nicht)

Vollständige Liste als Aussagen S05, S06, S13, S17–S22, S34–S40, S43, S46, S47, S50, S52,
S53, S57–S60 im [Aussagenkatalog v2](../../eval/gold/v2-draft/README.md). Die wichtigsten:

| Aussage | Dokument / Seite | Bedeutung |
| --- | --- | --- |
| Rückstellungen nach Bundesland und Institutsgruppe, Gesamtsumme ca. 736 Mio. Euro | 21/915 S. 5 | Kernzahl zu de-1; Vergleich mit 638 Mio. (21/7322) |
| Sektorverteilung 2025/26: 21 / 16 / 17 Institute; 1.185 / 264 / 2.628 Mio. Euro | 21/7322 S. 2–3 | aktuellste Aufschlüsselung; im Gold als G66–G68 **abgelehnt**, weil die Zitatform nicht passte, nicht weil der Inhalt irrelevant wäre |
| Sektorverteilung 2021: 19 / 15 / 20 Institute | 20/14011 S. 1–2 | fehlt, obwohl die Tabelle 19 / 16 / 20 aus 21/915 (G63–G65) Relevanz 2 hat |
| Keine Cum/Cum-Gestaltungen nach Inkrafttreten der Massnahmen | 21/548 S. 3 (und 21/915 S. 14) | zweites Dokument für denselben Sachverhalt; im Gold nur 21/915 |
| Zu aufgegriffenen Fallkomplexen wurden weitgehend Steuerstrafverfahren eingeleitet | 21/915 S. 14 | Stand der Aufarbeitung |
| Bundesbetriebsprüfung: ab 2016 keine Cum/Cum-Sachverhalte mehr angetroffen | 21/915 S. 15 | stützt G22/G45 |
| Gesetzliche Massnahmen (§ 36a, § 50j, § 44a Abs. 7/10, § 45a Abs. 6, § 45b EStG) | 21/548 S. 3–4, 21/915 S. 12–13 | „Ergebnisse“ im Sinn von Gegenmassnahmen; null Goldstellen |
| Aufbewahrungsfristen (Verkürzung, Aufschub, Verlängerungsprüfung) | 21/226, 21/2720, 21/548 S. 5, 21/915 S. 10 | Thema von vier der acht Dokumente; null Goldstellen |
| 47 Mio. Euro 2016 zunächst nicht zurückgefordert (ZEIT-Zitat) | 20/14669 S. 5 | einziger Betrag zum Einzelfall Warburg im Regierungsdokument |
| 155 Mio. Euro (BFH, LTO-Fussnote) | 21/2720 S. 3 | Behauptung zum Warburg-Betrag |
| Widerspruch 54 / 55 Banken mit drei verschiedenen Sektorverteilungen | 20/14011, 21/915, 21/7322 | Gold hat G47 (Vergleichbarkeitsvorbehalt), modelliert den Widerspruch aber nicht |

### 2.6 Dokumente und Fragen

- Acht von 45 DIP-Dokumenten sind gelabelt; 20/14669 nur für Rückforderungspassagen. Die
  Dokumentauswahl ist nicht Gegenstand der Messung (E8a setzt sie voraus).
- de-1 („wichtigste Ergebnisse“) ist eine Bewertungsfrage; welche Ergebnisse die wichtigsten
  sind, entscheidet der Fragesteller. Das Gold legt die Entscheidung in 69 Stellen, davon 34
  Zellen, und damit faktisch in zwei Tabellen.
- de-4 ist aus den Dokumenten nur begrenzt beantwortbar; das Gold bildet das richtig über
  G5/G59/G60 ab (Pflichtgruppe), stuft G5 aber nur mit 1 ein.

## 3. Hat der Goldstandard die Entwicklung in die falsche Richtung gelenkt?

Ja, in drei Punkten, und nein in einem.

1. **Messgrösse.** Alle neun Experimente (E1–E9a, OpenSearch-PoC, E6, E7a/b, E8a) optimieren
   oder diagnostizieren den Stellen-Recall bei 20 oder 50 Passagen. Kein Experiment hat eine
   Antwort erzeugt und bewertet. Der Report-Pfad (`open-intelligence report`) existiert, wurde
   aber nie am Gold gemessen, weil das Gold keine Antworten bewerten kann.
2. **Einheit.** Weil die Einheit die Textstelle ist, wurde die Suche auf Passagen von 1.500
   bis 3.000 Zeichen optimiert. Die Stellen selbst zeigen (Klasse B, 22 Stellen; Klasse D, 34
   Stellen), dass die Aussage meist nicht in der Stelle steht, sondern in Stelle plus
   Kontext. Die Passage ist die falsche Abstraktionsebene; das Gold hat sie festgeschrieben.
3. **Verteilung.** 62 von 96 Stellen in einem Dokument, zwei Tabellen mit 34 Zellen, acht
   Zähler für einen Absatz: Die Kennzahlen reagieren auf das Ranking weniger Seiten. Das
   erklärt die sprunghaften, widersprüchlichen Ergebnisse (E7b: de-1 besser, de-4 schlechter;
   E8a: de-4 besser, de-1/de-3 schlechter) – es sind Effekte einzelner Seitenränge.

Nicht falsch war: die Provenienzdisziplin (wörtliche Zitate, PDF-Verifikation, Sprecherrollen,
Zahlensemantik, Supersession, Owner-Adjudikation). Diese Daten sind der Rohstoff für den
Aussagenkatalog v2; 51 von 51 v1-Faktkennungen sind auf v2-Aussagen abgebildet
([migration-v1-v2.json](../../eval/gold/v2-draft/migration-v1-v2.json)).

## 4. Konsequenz

Gold v1 bleibt als historisches Messinstrument gültig für das, was es misst: ob eine
Passagenliste bestimmte Textstellen enthält. Für die Frage, ob Open Intelligence eine
Forschungsfrage richtig, vollständig und belegt beantwortet, ist ein anderes Instrument
nötig ([Phase D](D-qualitaetsmodell-v2.md)). Die bisherigen Experimentergebnisse bleiben
unverändert und dürfen weiterhin nur als Aussage über Passagenrecall gelesen werden.

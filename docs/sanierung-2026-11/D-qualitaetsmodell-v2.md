# Phase D – Qualitätsmodell v2: Antworten und überprüfbare Aussagen statt Textstellen

Entwurf; Daten in [`eval/gold/v2-draft/`](../../eval/gold/v2-draft/README.md). Gold v1 bleibt
unverändert. Messwerte beider Standards werden nie vermischt: v1 misst Passagenrecall gegen
Textstellen, v2 misst Aussagenabdeckung und Belegqualität von Antworten.

## 1. Vier Ebenen, getrennt berichtet

| Ebene | Frage | Einheit | Messung | Wer entscheidet |
| --- | --- | --- | --- | --- |
| 1 Dokument-Relevanz | Wurden die richtigen Quellen gefunden? | Dokument (Drucksache, Urteil, Register-Eintrag) mit Relevanzgrad je Frage | Recall/Precision der ausgewählten Dokumente gegen die Dokumentliste der Frage; bei Beständen > Lesebudget zusätzlich Rang | Referenzliste je Frage (Owner); automatisch |
| 2 Aussagen-Relevanz | Wurden die wesentlichen Sachverhalte erkannt? | Aussage aus dem Katalog (must / should / context) | Anteil erfüllter must-Gruppen; Anteil genannter should-Aussagen; Zahl falscher oder überinterpretierter Aussagen | Mensch (Richtermodell darf vorbefüllen) |
| 3 Belegqualität | Sind die Aussagen vollständig und richtig belegt? | Belegeinheit = Zitat(e) + notwendige Kontextelemente | automatisch: Zitat im Original (exakt/normalisiert), Seite korrekt, Zahlen der Aussage in den Zitaten; Mensch: semantische Stützung (Stichprobe), Kontextelemente vorhanden (Stichtag, Caption, Sprecher) | automatisch + Mensch |
| 4 Antwortqualität | Ist die Frage richtig, vollständig, verständlich und ohne unbelegte Behauptungen beantwortet? | die Antwort | Prüfpunkte je Frage (Zeitstände, Widersprüche, Sprecherstatus, Beantwortbarkeitsgrenze); Anteil der Aussagen ohne geprüften Beleg; Lesbarkeit (Bewertung 1–5) | Mensch; zwei Prüfer bei Abnahmeentscheidungen |

Eine Zahl auf Ebene 3 (etwa „100 % Zitate gefunden“) sagt nichts über Ebene 2 oder 4. Ein
Bericht nennt alle vier.

## 2. Belegeinheit

Eine Belegeinheit umfasst alle Strukturelemente, die ein Leser braucht, um die Aussage aus dem
Original zu prüfen, oder verweist prüfbar auf sie:

- Satz oder Sätze mit der Aussage (wörtlich, mit Seite);
- Stichtag- oder Zeitraumsatz, wenn er nicht im Aussagesatz steht (S01: „Die Antwort gibt den
  Sachstand … zum 31. Dezember 2023 wieder“);
- bei Tabellen: Caption, Spaltenkopf, Zeile wie gedruckt, Einleitungssatz;
- Sprecherzuordnung (Antwort der Bundesregierung, Vorbemerkung der Fragesteller, Antrag,
  zitierte Dritte), ablesbar aus der Dokumentstruktur;
- Vorbehalte, die das Dokument der Zahl beifügt (S41: vier Vorbehalte zur 4,8-Mrd.-Zahl).

Eine nackte Tabellenzelle ist nie eine Belegeinheit. Eine Aussage darf mehrere alternative
Belegeinheiten haben (S02: 20/12988 S. 1 oder 21/548 S. 2); eine Antwort braucht eine davon.
Dieselbe Aussage in zwei Dokumenten derselben Datenbasis (BMF-Abfrage) ist keine unabhängige
Bestätigung; der Bericht weist sie als Wiederholung aus.

## 3. Bewertungsregeln

1. **must-Gruppen** (`questions.json`) definieren Vollständigkeit; eine Gruppe ist erfüllt,
   wenn die Antwort eine ihrer Alternativen richtig nennt (Wert, Stichtag, Sprecherstatus) und
   mit nachgeprüftem Beleg versieht. Die Gruppen sind fachlich begründet (`why`) und vom Owner
   zu adjudizieren, bevor die Version eingefroren wird.
2. **Falsche Aussage** (Widerspruch zum Dokument, Zahl falsch zugeordnet, Sprecher vertauscht)
   und **Überinterpretation** (Verdachtsvolumen als Schaden, „zurückgefordert“ als
   „zurückerhalten“, Meldesumme als Steuerausfall) werden gezählt und je Frage als Liste
   berichtet; eine Antwort mit falschen Aussagen kann keine Abnahme erreichen, auch bei voller
   Abdeckung.
3. **Keine Mehrfachpunkte** für eine Aussage, gleich aus wie vielen Zellen oder Sätzen sie
   besteht.
4. **Unbeantwortbares** zählt positiv, wenn die Antwort es ausdrücklich benennt (de-4:
   Zahlungseingänge werden nicht erfasst) und negativ, wenn sie eine Zahl erfindet oder
   umdeutet.
5. **Automatische Prüfungen** (Zitat, Seite, Zahlen) laufen vor jeder menschlichen Bewertung
   und werden mit ihren Rohwerten berichtet. Ein Richtermodell darf Bewertungsbögen
   vorbefüllen; jede Zeile trägt den Namen des Menschen, der sie bestätigt hat. Ein Modell
   bewertet nie seine eigene Antwort als alleinige Instanz.

## 4. Fragen: Entwicklung und Holdout

| Frage | Herkunft | Verwendung |
| --- | --- | --- |
| de-1, de-3, de-4 | Owner, v1, Originalwortlaut | Entwicklung; allen bisherigen Experimenten bekannt; auch Phase B |
| H1 BaFin-Abfragen 2021 vs. 2025/26, Vergleichbarkeit | neu | Holdout |
| H2 Massnahmen gegen Cum-Cum und ihre Wirksamkeit | neu | Holdout |
| H3 Aufbewahrungsfristen und Aufklärung | neu | Holdout |
| H4 Fall Warburg: Beträge, Zeitpunkte, Verfahren | neu | Holdout |
| H5 Rückstellungen nach Dokumenten | neu | Holdout |

Die Holdout-Fragen sind aus den Dokumenten, nicht aus Goldstellen abgeleitet; sie verlangen
dokumentübergreifende Zusammenführung (H1, H5), Zeitabfolgen (H3) und Sprecherunterscheidung
(H4). Regel: Holdout-Fragen werden nicht zur Optimierung verwendet; jede Architekturvariante
wird auf ihnen genau einmal gemessen, nach dem Einfrieren der Variante. Verbrauchte
Holdout-Fragen werden ersetzt (Kandidaten: Fragen zu den noch nicht gelabelten 37 Dokumenten
des Korpus, zu Urteilen und zu Lobbyregister-Daten – damit das Modell nicht Cum-Ex-spezifisch
bleibt).

## 5. Migration v1 → v2

| v1 | v2 | Regel |
| --- | --- | --- |
| 96 Stellen, 51 Faktkennungen | 62 Aussagen, 105 geprüfte Zitate | jede Faktkennung ist auf mindestens eine Aussage abgebildet (`migration-v1-v2.json`); 26 Aussagen haben keinen v1-Vorgänger |
| Tabellenzellen G69–G84 | S23 (Verteilung nach Veranlagungszeiträumen, als Einheit) | Zellen → eine Aussage mit Caption, Einleitung, Stichtag |
| Tabellenzellen G85–G102 | S26 (18 Institute; Summen nach Land/Gruppe; ca. 736 Mio. Euro) | Zellen → eine Aussage mit den Aggregaten, die v1 fehlten |
| G19 + G55–G58 | S41 | Zahl und vier Vorbehalte = eine Aussage |
| G4 = G14 | S11 | ein Wortlaut, eine Aussage |
| G13/G43, G25/G26, G52/G53, G59/G60, G22/G45, G49/G50 | S10, S30, S30, S29, S12, S42 | Folgesätze und Wiederholungen = eine Aussage mit mehreren Zitaten |
| abgelehnte G66–G68, G51, G34, G62 | S33, S42, S43, S22, S06 | Inhalt war relevant; nur die Zitatform passte nicht |
| Relevanz 0/1/2 je Stelle | must/should/context je Aussage und Frage | Bewertung bezieht sich auf die Aussage, nicht auf die Stelle |
| Pflichtfaktgruppen (ChatGPT-Liste, Owner-Übernahme) | must-Gruppen mit Begründung | zur Owner-Adjudikation |
| R2@k, R≥1@k, Pflichtfakten@k | Ebene 1–4 getrennt | **nicht vergleichbar**; nie in einer Tabelle |

## 6. Was v2 noch nicht ist

- Nicht eingefroren: Relevanzlabels und must-Gruppen sind der Vorschlag eines Prüfers; die
  Owner-Adjudikation und ein `MANIFEST.sha256` fehlen.
- Nur acht Dokumente; Ebene 1 (Dokument-Relevanz) hat noch keine Referenzliste für den
  45-Dokument-Korpus.
- Bewertungsbögen für Ebene 2 und 4 sind in
  [`experiments/sanierung/phase-b/METHOD.md`](../../experiments/sanierung/phase-b/METHOD.md)
  definiert, aber noch nicht als Werkzeug implementiert (Phase F, zweiter Schritt).

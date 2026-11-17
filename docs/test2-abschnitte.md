# Test 2: Abschnittsweise belegte Aussagen (`analysis-sections`)

Experimentelle Bench-Methode, kein Standard. `analysis-full`, `analysis-lines`, alle Prompts,
Referenzdaten und historischen Läufe sind unverändert; ein Test sichert, dass `analysis-lines`
byteidentische Eingaben wie im Vergleich von Test 1 erzeugt.

**Ergebnis: Erfolgskriterium nicht erfüllt.** Deutlich mehr wesentliche Inhalte werden erfasst
und belegt, auch die Kernforderungen der Anträge. Zugleich entstehen neue Bedeutungsfehler
(Sprecher bei Anträgen, ein Zahl-Einheit-Fehler an einer Seitengrenze, eine Frage als
Regierungsaussage), und auf einem der beiden neuen Dokumente ist das Ergebnis schlechter als
mit `analysis-lines`. Die Laufzeit steigt auf etwa das Vierfache. Weitere Stufen wurden nicht
gebaut.

## 1. Diagnose: Wo gehen bei `analysis-lines` Inhalte verloren?

Für alle 13 gespeicherten `analysis-lines`-Läufe (Test 1 und Probelauf) wurden die Einträge der
Rohantwort mit der normalisierten Ausgabe verglichen: Aussagen, Entitäten und Relationen stimmen
in jedem Lauf überein, alle Antworten endeten regulär (`stop`), keine Schemaprobleme.
**Die Verluste entstehen bereits in der Modellantwort**, nicht durch Schema, Normalisierung oder
Zusammenführung. Ein Implementierungsfehler war daher nicht zu beheben.

Nebenbefund: Ein erneuter `analysis-lines`-Lauf auf 21/7322 mit byteidentischem Prompt und
identischer Eingabe lieferte 5 statt zuvor 6 Aussagen. Temperatur 0 und Seed 7 garantieren über
Sitzungen hinweg keine identische Ausgabe; die identischen Wiederholungen in Test 1 waren keine
belastbare Reproduzierbarkeit.

## 2. Was gebaut wurde

`bench/sections.py`, Prompt `prompts/analysis_sections.txt`, Methode `analysis-sections`.
Keine neue Dokumentrepräsentation: Abschnitte, Zeilen und Belege kommen aus `segments` und `lines`.

- **Abschnitte:** Gruppen aus `segments.batches` über die vorhandenen Layoutsegmente; eine
  Überschrift bleibt mit dem folgenden Block, eine erkennbare Frage mit ihrer Antwort zusammen.
  Begrenzt auf 3 000 Zeichen eigenen Abschnittstext (`SECTION_BUDGET`); ein größerer einzelner
  Block wird ein eigener Abschnitt, nichts wird gekürzt. `segments.batches` hat dafür zwei
  optionale Parameter erhalten; ohne sie verhält es sich wie bisher.
- **Kontext:** je Abschnitt die Segmente, die `segments` als Kontext führt (Überschrift,
  Sprecherhinweis, vorheriger Block), und die ersten 10 Zeilen des Dokuments (Dokumentkopf).
  Kontext und Abschnitt werden getrennt mit Zeilennummern gezeigt, ausgelassene Zeilen als `[…]`.
- **Belege:** `evidence_lines` müssen im eigenen Abschnitt liegen, sonst wird der Eintrag
  abgelehnt (`not_supplied`, sowie die Gründe aus Test 1). `context_lines` dürfen in Kontext
  oder Abschnitt liegen. Beide schneidet der Code aus dem gespeicherten Text; sie werden getrennt
  gespeichert (`evidence_pieces`, `context_pieces` mit `role: context, not evidence`). Kontext
  wird nie zu einem Beleg und nie mit ihm zu einer Stelle verbunden.
- **Felder je Aussage zusätzlich:** `actor`, `negated`, `qualifications`, Kategorie `demand`.
  `text` ist als KI-Vorschlag gekennzeichnet (`text_status`); der Originalwortlaut steht in den
  Belegstücken.
- **Zusammenführung:** alle Aussagen mit Abschnitt und Aufruf (`S3-A2`), ohne Deduplizierung,
  **ohne Zusammenfassung**.
- **Prompt:** dieselben inhaltlichen Regeln wie `analysis-lines` (Sprecher, Tabellen,
  Unsicherheit), aber „jede eigenständige Aussage“ statt „lieber weniger“; allgemeine Regeln zu
  Forderungen, Verneinungen, Einschränkungen und Passiv. Keine dokumentspezifischen Regeln, keine
  bekannten Fehler oder Zielantworten.

Tests: `tests/test_bench_sections.py` (jede Zeile genau einmal Abschnittsziel, Kontext getrennt,
Ablehnung von Belegen außerhalb des Abschnitts, Kontext nie als Beleg, unveränderte
`analysis-lines`-Eingabe, Pipeline mit Modell-Mock, Schätzung). `uv run pytest -q`: **805
bestanden, 17 übersprungen.**

## 3. Versuch

Lokal, keine API-Aufrufe, keine Kosten, keine neuen Modellgewichte. `gpt-oss:20b`, Kontext 49152,
Ausgabelimit 12000 je Aufruf, Temperatur 0, Seed 7, Reasoning `low`, Ausgabezwang `schema`, für
beide Verfahren gleich. Probelauf auf 21/7322, danach je Verfahren drei Läufe auf den vier
Dokumenten von Test 1 und auf **zwei bisher nicht zur Anpassung verwendeten Dokumenten**
(20/14011, 21/226). `analysis-lines` auf den vier bekannten Dokumenten: die drei Läufe aus Test 1
plus ein Kontrolllauf. Läufe in `work/sections-compare`, nicht eingecheckt.

### Betrieb

| Je Durchgang über alle sechs Dokumente | `analysis-lines` | `analysis-sections` |
| --- | --- | --- |
| Modellaufrufe | 6 | 25 |
| Aufrufzeit | ≈ 190 s | ≈ 760 s |
| Eingabe-/Ausgabetokens | ≈ 24 000 / 6 400 | ≈ 65 600 / 27 000 |

Je Dokument: 21/7322 36 → 145–161 s (5 Aufrufe), 20/12988 33 → 38 s (2), 21/2720 46 → 149–162 s
(4), 21/548 23 → 265–283 s (9), 20/14011 41–47 → 59–61 s (2), 21/226 11–14 → 86–88 s (3). Die
Summe der Wanduhr (2 601 s) liegt 311 s über der Aufrufzeit (2 290 s); fast alles davon ist eine
Pause von gut 5 Minuten vor dem ersten Aufruf des ersten Laufs, sehr wahrscheinlich Ruhezustand
des Rechners. Danach lief `caffeinate`.

### Prüfungen, getrennt

| | `analysis-lines` | `analysis-sections` |
| --- | --- | --- |
| Belegexakt (byteidentisch, richtige Seite) | alle akzeptierten | alle akzeptierten |
| Aussagen in 18 Läufen | – | 292, davon 285 akzeptiert |
| Abgelehnte Verweise | 0 | 11 (7 `too_many_lines`, 4 `not_supplied`) |
| Kontextverweise | – | 148, alle gültig |
| Semantische Stützung (automatisch) | `not_assessed` | `not_assessed` |
| Unabhängige Bestätigung | nicht durchgeführt | nicht durchgeführt |

Abgelehnte Aussagen sind nicht belegt, auch wenn ihr Inhalt stimmt (z. B. 21/226 Forderung 2,
21/548 „keine Cum/Cum-Gestaltungen mehr aufgegriffen“: Bereich über 8 Zeilen).

## 4. Zentrale Inhalte gegen das Original

**KI-Durchsicht, keine menschliche Prüfung.** 76 zentrale Inhalte (21/7322: 17, 20/12988: 7,
21/2720: 10, 21/548: 22, 20/14011: 12, 21/226: 8) wurden **vor** Ansicht der
`analysis-sections`-Ausgaben aus dem Original festgelegt. Bewertet wurde je Verfahren der erste
Lauf; die übrigen Läufe wurden auf die Kernbefunde geprüft (s. u.). Korrekt = Inhalt, Zahl,
Einheit, Zeitbezug, Verneinung und Sprecher stimmen und sind belegt; teilweise = Kern richtig,
aber ein Teil fehlt, ist ohne gültigen Beleg oder trägt einen falschen Sprecher; falsch =
Bedeutung verändert.

| Dokument | `analysis-lines` korrekt / teilweise / ausgelassen / falsch | `analysis-sections` |
| --- | --- | --- |
| 21/7322 | 3 / 3 / 11 / 0 | 7 / 7 / 3 / 0 |
| 20/12988 | 4 / 0 / 3 / 0 | 4 / 0 / 3 / 0 |
| 21/2720 | 5 / 0 / 5 / 0 | 6 / 4 / 0 / 0 |
| 21/548 | 0 / 1 / 20 / 1 | 12 / 6 / 4 / 0 |
| 20/14011 (neu) | 6 / 2 / 4 / 0 | 4 / 3 / 5 / 0 |
| 21/226 (neu) | 0 / 1 / 7 / 0 | 0 / 7 / 0 / 1 |
| **Summe (76)** | **18 / 7 / 50 / 1** | **33 / 27 / 15 / 1** |

### Fehlerarten auf Ebene der Aussagen (erster Lauf; 18 bzw. 98 Aussagen)

| | `analysis-lines` | `analysis-sections` |
| --- | --- | --- |
| Sprecher falsch | 3 | 18 |
| Frage als Aussage (mit Regierung als Sprecher) | 0 | 1 |
| Teilmengenfehler („380, von denen 174“) | 1 | 0 |
| Zahl oder Einheit falsch | 0 | 1 („15 Jahren“ statt „15 Monaten“) |
| Vorbehalt verloren (zentrale Fälle) | 4,8 Mrd. ohne Abgrenzung | Vergleichbarkeit 2021, Art der 4,8 Mrd. |

### Was sich zeigt

- **Kernforderungen erscheinen wieder:** beide Forderungen in 21/2720 und beide in 21/226, als
  `demand`, in allen drei Läufen (21/226 Forderung 2 jeweils wegen eines zu langen Bereichs
  abgelehnt). Mit `analysis-lines` fehlten alle vier.
- **Mehr Inhalt:** 21/548 von 1 auf 35 Aussagen je Lauf; korrekt erfasste zentrale Inhalte über
  alle Dokumente 18 → 33. Teilmengenfehler und die Umdeutung „Schadenssumme laut BaFin“ treten
  nicht auf; Doppelzählungen und die fehlende fiskalische Bewertung erscheinen als eigene
  Aussagen.
- **Neue Sprecherfehler:** In beiden Anträgen tragen die Forderungen „Der Deutsche Bundestag
  fordert die Bundesregierung auf …“ den Sprecher `government`; in 21/226 tragen alle 11
  Aussagen einen falschen Sprecher (`government`, einmal `questioners`), auch Einschätzungen der
  Antragsteller wie „wird nicht ausreichen“. In 21/2720 erscheint die Antragstellerin AfD-Fraktion
  als `third_party`. Auf 20/14011 werden Aussagen aus der Vorbemerkung der Fragesteller der
  Regierung zugeschrieben (auch bei `analysis-lines`). Über alle 18 Läufe ist `government` mit
  215 von 292 Aussagen der weitaus häufigste Sprecher.
- **Seitengrenzen trennen Inhalte:** Abschnitte enden an Seitenwechseln. Auf 21/226 wird aus
  „in den verbleibenden 15 Monaten“ (Seite 1 endet nach „15“, „Monaten“ steht hinter Fußnote und
  Seitenkopf auf Seite 2) in allen drei Läufen „15 Jahren“. Auf 20/14011 gehen dadurch „20 private
  Finanzinstitute“ und „Fonds und Versicherungen waren nicht Adressaten“ verloren; dort ist
  `analysis-lines`, das das ganze Dokument sieht, besser (6 statt 4 korrekt).
- **Kontextverlust in Aussagen:** „Zum Stichtag“ ohne Datum (20/12988, beide Verfahren), „Der
  Bundesregierung liegen hierzu keine Erkenntnisse vor“ ohne Gegenstand.
- **Neue Felder kaum brauchbar:** `negated` war bei 291 von 292 Aussagen `false`, auch bei klar
  verneinten Aussagen; die Verneinung steht meist nur im Aussagetext. `actor` setzt oft den
  Berichtenden statt des Handelnden (BaFin bei Meldungen der Institute) oder unpassende Werte
  („Deutschland“). `qualifications` enthält häufig nur „ca.“ oder „etwa“.
- **Entitäten und Relationen** erscheinen wieder auf 21/7322 (3–4), 21/2720, 21/548 und den neuen
  Dokumenten; auf 20/12988 weiterhin keine.
- **Wiederholungen:** Aussagezahlen je Dokument stabil (21/7322 24–25, sonst identisch); die
  verschiedenen Rohantworten je Dokument (21/7322, 20/12988, 21/2720, 21/548, 20/14011, 21/226):
  2, 1, 2, 3, 1, 2 von 3.
  „15 Jahren“, die Sprecher der Forderungen und die Auslassungen von 21/7322 (Abfrage vom
  15.12.2025, Vorbemerkung der Regierung, nicht darstellbare Aufteilung) treten in allen drei
  Läufen auf.

## 5. Bewertung

Gemessen am Auftrag – mehr wesentliche, semantisch gestützte Inhalte bei vertretbarer Laufzeit,
ohne zusätzliche Bedeutungsfehler:

- **Mehr wesentliche Inhalte: ja**, deutlich (33 statt 18 korrekt, 15 statt 50 ausgelassen).
- **Ohne zusätzliche Bedeutungsfehler: nein.** Sprecherfehler steigen stark, ein neuer
  Zahl-Einheit-Fehler entsteht, eine Frage wird zur Regierungsaussage.
- **Neue Dokumente:** auf 21/226 mehr Inhalt, aber durchgehend falsche Sprecher und ein
  Bedeutungsfehler; auf 20/14011 schlechter als `analysis-lines`.
- **Laufzeit:** etwa das Vierfache, auf 21/548 das Elffache.

**Nicht erfolgreich.** Es wurden keine weiteren Stufen gebaut. Die Methode bleibt als Experiment
im Code, weil sie die Belegtrennung von Kontext und Beleg nachweislich leistet.

## 6. Offene Fragen und begründete Hypothesen (nicht umgesetzt)

1. **Seitengrenzen:** Die Abschnittsbildung übernimmt die Segmentierung, die Blöcke an
   Seitenwechseln trennt. Ein Absatz, der über die Seite läuft, gehört in denselben Abschnitt.
   Belegt durch „15 Jahren“ und die Verluste auf 20/14011.
2. **Sprecher bei Anträgen:** Der Dokumentkopf („Antrag der Abgeordneten …“) ist als Kontext
   sichtbar, wird aber nicht in den Sprecher übersetzt; „Der Bundestag fordert die Bundesregierung
   auf“ wird als Regierungsaussage gelesen. Ob ein vom Code aus dem Dokumentkopf vorgeschlagener
   Sprecher hilft, ist ungetestet; das wäre der Teil „Dokumentkarte“ aus dem ursprünglichen
   Entwurf.
3. **Bereichsgrenze 8 Zeilen** lehnt längere Forderungen ab; ob mehrere Bereiche statt eines
   langen das lösen, ist offen.
4. **Strukturfelder** (`negated`, `actor`) sind mit diesem Modell nicht verlässlich; ob sie überhaupt
   vom Modell kommen sollten, ist offen.
5. **Reproduzierbarkeit** zwischen Sitzungen ist auch bei Temperatur 0 nicht gegeben.
6. Eine menschliche Prüfung der Bewertung steht aus; 21/7322 ist Entwicklungsdokument, und beide
   neuen Dokumente stammen aus demselben Korpus und Themenfeld.

Befehle:

```bash
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-sections --doc 21/7322
```

```bash
uv run python scripts/line_method_report.py work/sections-compare
```

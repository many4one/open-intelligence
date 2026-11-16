# Phase 2: dokumentorientierte Segmentanalyse

## Entscheidung und Umfang

Experimenteller, ausdrücklich wählbarer Benchmark-Modus `analysis-segments`.
Keine Ablösung der Baseline ohne nachgewiesenen Qualitätsgewinn. Die Bewertung
bezieht sich auf Quellenwiedergabe, nicht auf die Wahrheit der Quellenaussagen.

## Bestandsaufnahme und technische Entscheidung

`ai/analyze.py` verarbeitet vorbereitete Textausschnitte über austauschbare
Adapter und den Original-Verifier. `documents/extract.py` liefert strukturierte
Blöcke (unter anderem Docling für PDF), `documents/chunking.py` bildet daraus
Chunks, teilweise mit wiederholten Tabellenköpfen und deshalb ohne durchgehende
Textposition. Diese Funktionen bleiben unverändert.

Für den verlangten Vergleich ist bereits `bench/corpus.py` zuständig: eingefrorener
Poppler-Layouttext mit Seiten-, Zeichen- und UTF-8-Bytebereichen, verifiziert gegen
Text- und Seitenprüfsummen, gebunden an die SHA-256 des PDFs. Eine neue
Docling-Extraktion würde die Vergleichsgrundlage ändern und könnte lokale Modelle
benötigen. Deshalb ist die kleinste tragfähige Alternative ein Segmentierungsmodul
**auf dieser vorhandenen Repräsentation**, keine zweite Dokumentablage und kein
neuer Modelladapter. Dies ändert die bestehende Architektur nicht.

`bench/pipeline.py`, `Session`, Ollama-Adapter, Kostenledger, Ausgabe-Normalisierung,
Zitatprüfung und Berichterstellung werden weiterverwendet. Beide bisherigen
Analysemodi und deren Prompts bleiben unverändert. Keine Änderungen an
`metrics.py`, Korpus, Referenzaussagen oder bestehenden Läufen.

Referenz: `eval/bench/reference-v1/reference.jsonl`, SHA-256
`2f31110952b718882f9d024502c7ff0a6957be09fe210a20fd624958352ff114`.
62 Aussagen insgesamt, davon 9 zu 21/7322. Die Referenz ist selbst unvollständig
und nicht vollständig fachlich geprüft; siehe ihr `LIMITATIONS.md`.

## Implementierte Pipeline

1. Die vorhandene Korpusprüfung prüft Texte und Seiten gegen ihre SHA-256.
2. `segments.segment` erkennt durch Leerzeilen getrennte Blöcke und klassifiziert
   Überschriften, Absätze, Listen, Tabellen und Seitenköpfe heuristisch. Keine
   Regeln für einzelne Drucksachennummern, konkrete Aussagen oder Referenzantworten.
3. Jedes Segment enthält ID, Dokumentkennung, Typ, unveränderten Text, Seite,
   exakte Zeichen- und Bytepositionen im Extraktionstext, beide Quellprüfsummen,
   Repräsentation und erzeugende Version. Die ID hängt von Version, Dokument,
   Textprüfsumme und Position ab. Änderungen des Dokuments ergeben neue IDs.
4. Kontext bleibt getrennt: `context_ids` verweist auf die letzte Überschrift,
   einen expliziten Sprecherhinweis, den vorherigen Inhaltsblock und bei Tabellen
   die vorherige Tabelle. Seitenköpfe verdrängen den vorherigen Inhaltsblock nicht.
   Dadurch kann eine Fortsetzung über Seiten hinweg zugeordnet werden, ohne
   Originaltext zu verschmelzen oder fingierte durchgehende Offsets zu erzeugen.
   Sprecher und institutionelle Rolle werden vom Modell vorgeschlagen, nicht aus
   Einrückungen als Tatsache abgeleitet.
5. Aufeinanderfolgende Segmente werden bis 12.000 serialisierte Zeichen gebündelt,
   bei kleinerem Modellkontext entsprechend weniger. Direkt referenzierter Kontext
   wird einmal pro Bündel beigefügt. Jedes Segment ist genau einmal Analyseziel;
   Kontext darf erneut erscheinen. Überschriften und erkennbare Fragen bleiben
   mit dem folgenden Inhaltsblock im selben Bündel. Kein zweiter Zusammenfassungs-Modellaufruf.
   Ein Segment, das mit Kontext nicht passt, wird ausdrücklich abgelehnt.
6. Das bestehende primäre Zitat bleibt für die unveränderten Phase-1-Metriken
   maßgeblich. `supporting_quotes` erlaubt mehrere getrennte Belege. Jeder wird
   einzeln gegen Text und Seite geprüft und muss innerhalb des genannten,
   tatsächlich übermittelten Segments liegen. Ungültige IDs oder falsche
   Zuordnungen werden nicht als Beleg akzeptiert. Modelloffsets werden nicht
   übernommen. `bench show` zeigt Zusatzbelege, JSON zeigt die vollständige
   Provenienz; `bench report` weist Segment- und Zusatzbelegzahlen aus.

Der vorhandene Benchmark-Verifier akzeptiert neben exakten auch normalisierte
und lockere Texttreffer. Diese historische Definition wird für A und B beibehalten.
**Ein solcher Treffer ist nicht automatisch ein byteidentisches Modellzitat.**
`verbatim` und die Originalspanne machen den Unterschied prüfbar. Zusatzbelege
werden nicht nachträglich in die Abdeckungsmetrik eingerechnet. Semantische
Stützung und unabhängige Bestätigung bleiben `not_assessed`.

## Tests

Automatisierte Tests verwenden ausschließlich Modell-Mocks. Neue Tests prüfen
Überschriften/Abschnittskontext, Sprecherhinweise, mehrseitige Inhalte, Tabellen
mit Einheiten, Zahlen/Datumsfelder, UTF-8-Positionen, stabile IDs, unveränderte
Referenz, begrenzte Bündel, vollständige Zielabdeckung, Ablehnung zu großer
Segmente und ungültiger Belegzuordnungen sowie die drei CLI-Analysemodi.
Ein zusätzlicher Test verknüpft zwei einzeln verifizierte Belege von zwei Seiten
mit einer Aussage, ohne ihre Quellpositionen zu vermischen.

Die CLI-Vertragsdatei wurde ausschließlich um die neue Methodenauswahl erweitert.
Der Vertragstest setzt `USER=reviewer`, damit sein bereits zuvor vom lokalen
Benutzernamen abhängiger Standardwert reproduzierbar ist.

## Grenzen

- Layout-Erkennung ist keine vollständige Dokumentinterpretation. Überschriften
  innerhalb eines Absatzblocks bleiben Teil dieses Blocks; Titel werden häufig
  nur als Überschrift erkannt. Keine verlässliche Hierarchie verschachtelter
  Abschnitte, keine geometrische Rekonstruktion von PDF-Tabellen.
- Sprecherhinweise und die vorherige Tabelle können zu weit zurückreichen.
  Ihre Relevanz muss das Modell beurteilen. Nur direkte Kontextreferenzen werden
  beigefügt; deren weitere Vorfahren können außerhalb eines Bündels liegen.
- Sehr lange Tabellen/Absätze werden nicht automatisch zerlegt; ein expliziter
  Größenfehler ist besser als stiller Verlust von Belegpositionen.
- Die Pipeline ist über `bench` für den vorhandenen Korpus nutzbar; keine neue
  Anbindung an `analyze-original`, Graph oder produktive Dokumentablage.
- Es gibt keine automatische semantische Prüfung, keine unabhängige
  Korroboration, keine Wahrheitsermittlung und keine semantische Deduplizierung.
- Der Modell-Speicherwert aus Ollama ist die beobachtete Größe des geladenen
  Modells, keine Messung des gesamten Prozess- oder Systemspeichermaximums.
- Einzelne Läufe, selbst mit Temperatur 0 und Seed 7, beweisen keine statistisch
  abgesicherte Verbesserung. Wiederholungen können unterschiedliche Ergebnisse liefern.

## Lokales Experiment am 15. November 2026

Keine Downloads, keine Cloud-Aufrufe, keine Gebühren, kein OpenSearch. Ausschließlich
vorhandene Texte und das installierte `gpt-oss:20b`, Ollama 0.40.16, MXFP4, 20.9B,
Modelldigest `f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe`.
A und B: Kontext 49152, Ausgabelimit 12000 je Anfrage, Temperatur 0, Seed 7,
Reasoning `low`, Ausgabezwang `schema`. Rohdaten bleiben in ignorierten neuen
Verzeichnissen `work/phase2-comparison` (Entwicklung) und `work/phase2-final`
(abschließende Auswertung); keine Ausführungsdumps werden eingecheckt.

Der vorhandene Phase-1-Lauf
`20261115T195249Z_analysis-full-gpt-oss-20b-21-7322_8831` bleibt unverändert:
1 Aussage, 1 normalisiertes Zitat, 0/9 Referenzaussagen vollständig abgedeckt,
1 nur belegseitig berührt, 26,27 Sekunden. Neu erzeugte Baselines variieren trotz
gleicher Einstellungen; ein Vergleich ausschließlich mit diesem besonders kurzen
alten Lauf wäre irreführend.

### Fehlversuche und Entwicklungseinfluss

Der erste Entwicklungsstand B
`20261115T205601Z_analysis-segments-gpt-oss-20b-21-7322_5a4f` lieferte 11 Aussagen,
7 verifizierte Zitate und 1/9 vollständig abgedeckte Referenzaussagen. Er hatte
noch keine korrekte Fortsetzungsreferenz über Seitenköpfe. Ein zeitlich überlappend
angeforderter Baseline-Probelauf wird nicht zum Laufzeitvergleich herangezogen.

Nach der Kontextkorrektur scheiterte B
`20261115T205924Z_analysis-segments-gpt-oss-20b-21-7322_ee49` am Ausgabelimit:
1 Anfrage, 5299 Eingabe- und 12000 Ausgabetokens, 373,35 Sekunden, kein verwertbares
JSON und deshalb **keine bewertbare Aussageausgabe**. Nicht als „0 Fehler“ oder
„0 % Zitatqualität“ interpretieren. Das Modell wiederholte bis A85 die Behauptung,
es gebe eine Aufteilung nach Jahren, und zitierte dafür lediglich die Frage nach
einer solchen Aufteilung. Die tatsächliche Antwort verneint deren Darstellbarkeit.

Die Bündelgrenze lag zwischen dieser Frage und ihrer Antwort. Die abschließende
Version hält deshalb erkennbare Fragen und den folgenden Inhaltsblock zusammen;
ein Regressionstest prüft dies. Das ist eine allgemeine Segmentierungsregel,
keine Änderung an Referenz, Bewertungsmetrik oder einer konkreten Antwort.
Das Zieldokument war damit Entwicklungsfeedback, **kein unabhängiger Holdout**.
Die folgenden zusätzlichen Dokumente wurden erst nach der Implementierung
inhaltlich für die Auswertung gelesen. Sie stammen aus demselben Korpus und
belegen keine Generalisierung auf beliebige Dokumentarten.

### Tests des abschließenden Stands

`uv run pytest -q`: **788 bestanden, 17 übersprungen**, 12,05 Sekunden.
Die übersprungenen optionalen Integrationsprüfungen sind kein Qualitätsnachweis.
`git diff --check` ohne Befund; Referenz-SHA-256 unverändert.

### Abschließender Vergleich A gegen B

A: `20261115T210603Z_analysis-full-gpt-oss-20b-21-7322_f970`. B: `20261115T210700Z_analysis-segments-gpt-oss-20b-21-7322_304f`. Beide erfolgreich abgeschlossen; seriell ausgeführt.

| Messgröße | A: Baseline | B: Segmente |
| --- | --- | --- |
| Aussagen | 6 | 11 |
| Verifizierte Aussagezitate (Phase-1-Definition) | 5/6 (83.3%) | 6/11 (54.5%) |
| Davon exakt / nach Normalisierung | 0 / 5 | 1 / 5 |
| Alle Belegitems verifiziert (inkl. Entitäten/Relationen) | 8/10 | 12/20 |
| Nicht verifizierte Aussagezitate | 1 | 5 |
| Davon nicht gefunden / falsche Seite | 0 / 1 | 4 / 1 |
| Referenzstellen getroffen / vorhanden bei berührten Aussagen | 5/5 | 3/5 |
| Referenzaussagen vollständig / nur Beleg / verfehlt | 1 / 1 / 7 | 1 / 1 / 7 |
| Sprecher passend / verglichen (Referenz-Proxy) | 2/2 | 2/2 |
| Vorbehalte markiert / benötigt bei gefundenen Aussagen | 0/1 | 0/1 |
| Aussagen mit Zahlen/Datumsankern außerhalb des eigenen Zitats | 2 | 0 |
| Zahlen der Zusammenfassung ohne verifiziertes Zitat | 7 | 13 |
| Segmente | – | 38 |
| Modellaufrufe | 1 | 2 |
| Eingabe- / Ausgabetokens | 3927 / 1708 | 9882 / 2872 |
| Anfragenlaufzeit (s) | 49.62 | 93.52 |
| Laufintervall created_at bis finished_at, vor Dateischreiben (s) | 49.63 | 93.59 |
| Ollama geladenes Modell (GiB) | 11.98 | 11.98 |
| Kosten (USD) | 0.0 | 0.0 |

Faktische Korrektheit: bei beiden **nicht bewertet**. Semantische Stützung in den automatischen Laufdaten: ausschließlich `not_assessed`. Keine unabhängige Bestätigung.

| Referenz | A | B |
| --- | --- | --- |
| S33 | evidence_only | evidence_only |
| S41 | missed | missed |
| S42 | missed | missed |
| S43 | missed | missed |
| S44 | missed | missed |
| S45 | covered | covered |
| S46 | missed | missed |
| S47 | missed | missed |
| S48 | missed | missed |

A: Anker außerhalb des eigenen Zitats: [{"id": "A2", "numbers_not_in_quote": ["54"], "dates_not_in_quote": []}, {"id": "A6", "numbers_not_in_quote": ["153", "371"], "dates_not_in_quote": []}]
A: Zusammenfassungszahlen ohne verifiziertes Zitat (normalisierte Token): 15, 153, 2010, 2025, 371, 4077, 48.

B: Anker außerhalb des eigenen Zitats: keine nach dem unveränderten lexikalischen Prüfer.
B: Zusammenfassungszahlen ohne verifiziertes Zitat (normalisierte Token): 1185, 15, 16, 17, 2025, 2026, 21, 2628, 264, 4077, 48, 64, 735.

Der Ankerprüfer testet Vorkommen, keine Bedeutung. B kann deshalb bei diesem Einzelindikator besser aussehen, obwohl zusammengesetzte Zitate nicht gefunden werden und der Akteur falsch ist. Die Referenz-Sprecherquote 2/2 betrachtet nur zwei berührte Referenzaussagen und verdeckt die unten beschriebenen weiteren Sprecherfehler. Zusatzbelege hat das lokale Modell in B nicht ausgegeben; die technische Mehrbelegfähigkeit wurde im Mock-Test nachgewiesen, ihre praktische Nutzung hier nicht.


### Quellenvergleich der Aussagen (qualitative Durchsicht)

Die folgende Durchsicht wurde vom implementierenden Codex-Agenten am Originaltext
vorgenommen, **nicht von einem unabhängigen menschlichen Fachprüfer**. Sie ist
getrennt von den automatischen Metriken, keine verblindete Evaluation und keine
Prüfung der Wahrheit außerhalb der Dokumente. Keine automatischen Laufbewertungen
wurden dadurch auf „korrekt“ hochgestuft. Geprüft wurden alle fünf verifizierten
Aussagen von A, alle sechs von B sowie die drei Aussagen der Zusatzdokumente.

| Lauf / Aussage | Befund zur semantischen Stützung |
| --- | --- |
| A / A1 | Teilweise: die Quelle sagt „bejaht bzw. wurden als solche gewertet“; „bestätigt“ verkürzt den unterschiedlichen Status. |
| A / A2 | Verteilung 21/16/17 durch Tabelle gestützt. Die Gesamtzahl 54 steht im vorherigen Absatz, nicht im eigenen Tabellenzitat. |
| A / A3 | Meldung der 18 Versicherer gestützt. |
| A / A5 | Rückstellungen 638 Mio. Euro, Zweck und Quelle korrekt wiedergegeben; gestützt. |
| A / A6 | Zu pauschal: das sehr kurze Zitat „liegen daher keine Kenntnisse vor“ isoliert die Einschränkung. Der folgende Absatz berichtet durchaus 21 Mitteilungen aus der Umfrage 2021. |
| B / T1-A2 | Bejaht/als solche gewertet korrekt erhalten; gestützt. |
| B / T1-A4 | Zahlen 18 und 3 im Zitat vorhanden, aber „3 Meldungen beteiligen sich“ verwechselt Meldungen mit Akteuren. Nur teilweise gestützt. |
| B / T1-A7 | Textinhalt gefunden, aber Herkunft aus der Vorbemerkung der Fragesteller; `government` ist falsch. |
| B / T1-A8 | Exaktes Zitat, aber ebenfalls Fragesteller statt Bundesregierung. Exakter Texttreffer löst das Sprecherproblem nicht. |
| B / T1-A9 | Aufzählung im Zitat gefunden, ebenfalls falsche Sprecherzuordnung zur Bundesregierung. |
| B / T2-A1 | Nicht gestützt: die Bundesregierung habe Rückstellungen gebildet. Quelle berichtet Rückstellungen der befragten Unternehmen; Akteur verwechselt. |

Konkrete Belegpositionen im eingefrorenen UTF-8-Text:

- **Erfolgreiche Zuordnung:** A/A5 und B/T2-A1 verweisen beide auf Seite 4,
  Bytes `[10213,10402)`. Das Zitat ist nach Normalisierung gefunden. A gibt die
  Aussage sachgerecht wieder; B setzt den falschen Akteur ein. Identische
  Belegposition, unterschiedliche semantische Qualität.
- **Exakter Treffer mit falschem Sprecher:** B/T1-A8, Seite 1, Bytes
  `[2572,2620)`, „Die Abfrage erfasst daher Transaktionen ab 2010.“ Der Absatz
  steht unter „Vorbemerkung der Fragesteller“.
- **Fehlzuordnung:** A/A4 und B/T1-A10 nennen Seite 3; der jeweilige Text steht
  auf Seite 2. Status `wrong_page`, keine akzeptierten Bytepositionen.
- **Zusammenmontiertes Zitat:** B/T1-A5 verbindet getrennte Stellen über
  „...“. Status `not_found`; die 4,8 Mrd. Euro werden zusätzlich irreführend als
  BaFin-Schadensschätzung bezeichnet, obwohl die Quelle eine fiskalische
  Schadensbewertung ausdrücklich zurückweist.
- **Umgestellte Tabelle:** B/T1-A3 erfindet eine zusammenhängende Prosa-Zitatfolge
  aus Spaltenüberschriften und Zahlen. Status `not_found`; kein Offset erfunden.

### Zusätzliche lokale Dokumente

Keine Modell-/Promptanpassung anhand dieser Ergebnisse; keine Downloads.

| Dokument / Lauf-Endung | Segmente | Aussagen / verifizierte Zitate | Referenz vollständig | Aufrufe | Tokens ein/aus | Sekunden |
| --- | --- | --- | --- | --- | --- | --- |
| 21/226 / `a41f` | 14 | 1/1 (100 %, normalisiert) | 1/2 | 1 | 3933/597 | 20,86 |
| 20/14011 / `cd6f` | 19 | 2/2 (100 %, normalisiert) | 1/4 | 1 | 4391/944 | 31,65 |

- **21/226, T1-A1:** Schätzung 28,5 Milliarden Euro und geringe Rückforderung
  inhaltlich im Antrag vorhanden. Sprecher `author` ist unspezifischer als
  `motion`; nicht als beschlossene Bundestagsposition behandeln. Der beantragte
  Erhalt der Aufbewahrungsfristen fehlt in der belegten Aussagenliste (wird aber in der freien Zusammenfassung erwähnt). Ein Zusatzbeleg wiederholt
  dasselbe Zitat, nennt aber eine falsche Segment-ID: Textfund vorhanden,
  Segmentzuordnung ausdrücklich **ungültig**. Das Original liegt auf Seite 1,
  Bytes `[751,976)`; richtiges Segment `70d6731e972b241f850b0eac`.
- **20/14011, T1-A1:** 4,62 Mrd. Euro im Zitat vorhanden, aber das zugeordnete
  Datum `2021` ist für den durch Nachmeldungen erhöhten Wert nicht belegt. Die
  Antwort stammt vom Dezember 2024. `uncertainty=none` verliert die Circa-Angabe.
  Nur teilweise gestützt, trotz verifiziertem Zitat.
- **20/14011, T1-A2:** Einschätzung fehlender Insolvenzgefahr zum damaligen
  Zeitpunkt durch Quelle gestützt. Das Datumsfeld `2024` benötigt zusätzlich den
  Dokumentkopf; das eigene Zitat nennt kein Jahr. Die zentralen Institutszahlen
  und der Datenaustausch fehlen in der belegten Aussagenliste.

Die hohen Zitatquoten dieser kurzen Ausgaben sind daher kein Beleg für hohe
Vollständigkeit oder semantische Zuverlässigkeit.

## Empfehlung

**No-Go als Ersatz oder neuer Standard der Dokumentanalyse.** Go ausschließlich
für die ausdrücklich experimentelle Auswahl und weitere Entwicklung mit der
jetzt vorhandenen Provenienz und unveränderten Bewertungsbasis.

Auf 21/7322 keine höhere Referenzabdeckung, niedrigere Zitatquote, mehr
unbelegte Zusammenfassungszahlen und fast doppelte Laufzeit. Der korrigierte
Bündelalgorithmus beseitigt die beobachtete Frage-Antwort-Trennung; ein einzelner
anschließend erfolgreicher Lauf beweist keine allgemeine Ausgabestabilität.
Sprecher- und Akteursverwechslungen bestehen fort. Die technische Unterstützung
mehrerer Belege ist implementiert, ihre zuverlässige Nutzung durch dieses Modell
wurde nicht erreicht. Keine Behauptung einer nachgewiesenen Qualitätsverbesserung.

Als nächster kleiner Schritt sollte die Ausgabe enger an einzelne
Originalbelege gebunden und auf Sprecher-/Akteurswechsel geprüft werden, bevor
weitere Architektur oder ein Standardwechsel gerechtfertigt sind. Dafür sind
zusätzliche unabhängige Dokumenttypen und menschliche semantische Bewertungen
notwendig.

## Reproduktion und PR-Zusammenfassung

```sh
uv run pytest -q
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-full --doc 21/7322 --out work/phase2-reproduction
uv run open-intelligence bench run --model gpt-oss-20b --method analysis-segments --doc 21/7322 --out work/phase2-reproduction
uv run open-intelligence bench score 20261115T210603Z_analysis-full-gpt-oss-20b-21-7322_f970 20261115T210700Z_analysis-segments-gpt-oss-20b-21-7322_304f --out work/phase2-final
```

Neue Läufe haben neue IDs und können trotz identischer Konfiguration abweichen.
Nutzer können jetzt segmentweise analysieren und zusätzliche Belege mit exakten
Quellpositionen inspizieren. Baseline, Referenz und Bewertungslogik sind erhalten.
788 Tests bestanden; drei reale Dokumente lokal analysiert; Qualität reicht
nicht für einen Standardwechsel. Keine produktiven Datenänderungen, keine
Commits oder Pushes.

# Phase 3A – Ursachenanalyse der Dokumentanalyse

Stand: 15. November 2026. Ausschließlich vorhandene lokale Artefakte, keine neuen
Modellaufrufe. **Die nächste Änderung sollte belegorientierte Informationsauswahl
vor der Zusammenfassung testen, mit ausdrücklich getrennten Sprecher- und
Akteursrollen.** Ein Modellwechsel oder eine weitere Segmentierungsarchitektur ist
auf dieser Evidenz noch nicht begründbar. `analysis-segments` bleibt experimentell.

Die Durchsicht wurde von Codex anhand des gespeicherten Quelltexts vorgenommen,
nicht von einem unabhängigen menschlichen Fachprüfer. Sie bewertet Wiedergabe
und Belegzuordnung, nicht die Wahrheit der parlamentarischen Angaben. Automatische
Bewertungen, Quellintegrität, semantische Stützung und unabhängige Bestätigung
bleiben getrennt. Es wurden keine bestehenden Laufbewertungen überschrieben.

## 1. Untersuchte Läufe und ihre Vergleichbarkeit

### 1.1 Primärvergleich und frühere Läufe

Die folgenden Run-IDs sind vollständig angegeben; die Kürzel gelten nur hier.
Läufe liegen jeweils unter `<Verzeichnis>/runs/<Run-ID>.json`, Aufrufartefakte
unter `<Verzeichnis>/calls/<Run-ID>/`.

| Kürzel | Run-ID | Verzeichnis | Status / Rolle |
| --- | --- | --- | --- |
| A | `20261115T210603Z_analysis-full-gpt-oss-20b-21-7322_f970` | `work/phase2-final` | abgeschlossene Baseline des berichteten Vergleichs |
| B | `20261115T210700Z_analysis-segments-gpt-oss-20b-21-7322_304f` | `work/phase2-final` | abgeschlossener Segmentlauf des berichteten Vergleichs |
| Alt | `20261115T195249Z_analysis-full-gpt-oss-20b-21-7322_8831` | `work/bench` | frühere Phase-1-Baseline |
| Probe-A | `20261115T205715Z_analysis-full-gpt-oss-20b-21-7322_3cfb` | `work/phase2-comparison` | anderer Baseline-Lauf, nicht A |
| Probe-B | `20261115T205601Z_analysis-segments-gpt-oss-20b-21-7322_5a4f` | `work/phase2-comparison` | älterer Segmentierungsstand, nicht B |
| Fehler-B | `20261115T205924Z_analysis-segments-gpt-oss-20b-21-7322_ee49` | `work/phase2-final` | Ausgabelimit erreicht; kein bewertbares JSON |

Die Zusatzdokumente 21/226 (`…a41f`) und 20/14011 (`…cd6f`) aus Phase 2 sind
nicht Teil des A/B-Nenners oder der Ursachenstatistik dieses Berichts.

| Messgröße, unveränderte Phase-1-Funktion | Alt | Probe-A | Probe-B | A | B |
| --- | --- | --- | --- | --- | --- |
| Verifizierte Aussagezitate | 1/1 | 6/7 | 7/11 | 5/6 | 6/11 |
| Verifizierte Items insgesamt | **2/4** | 11/12 | 11/18 | 8/10 | 12/20 |
| Referenz vollständig / nur Beleg / verfehlt | 0/1/8 | 1/2/6 | 1/1/7 | 1/1/7 | 1/1/7 |

**2/4 ist eindeutig auflösbar:** Alt enthält eine Aussage (1/1), zwei Entitäten
(1/2) und eine Relation (0/1). Dagegen zählt 1/9 die vollständig abgedeckten
Referenzeinheiten in A und B. B enthält zusätzlich zwei von vier verifizierten
Entitäten; auch dieses 2/4 wäre eine andere Untermenge. Keine dieser Zahlen
bezeichnet eine semantische Korrektheitsquote. „Verifiziert“ folgt hier der
historischen Benchmark-Definition einschließlich normalisierter/lockerer Treffer:
A hat fünf normalisierte Aussagezitate, B ein exaktes und fünf normalisierte.
Das ist nicht gleichbedeutend mit byteidentischem Modellzitat oder Core-Zulassung.
Bei Fehler-B ist die Ausgabe nicht
bewertbar; eine rechnerische Nullabdeckung wäre kein normal abgeschlossener Test.

### 1.2 Identität und Parameter

A und B verwenden dasselbe Dokument, denselben Text und dieselbe installierte
Modellversion:

- Korpus `bt-cum-8-v1`, `poppler-layout-pages/v1`, Poppler 24.02.0 `-layout`;
  vier Seiten, 12.389 Zeichen.
- Text `eval/bench/corpus/bt-cum-8-v1/text/21-7322.txt`:
  `d7d7e800843afe0e15ae7550490fbcfde4131460b02e72ff532f0935df03f7b2`.
- Im Manifest registriertes PDF:
  `e1c3539f29c0010d0252ee9eeedf71347d97d6d8d364ea674e79e9253019f04f`.
- Korpusmanifest:
  `97be139e895d5f5bad3674ea97934e7ad0b89de964e7083cea15a63c8f173b9e`.
- `gpt-oss:20b`, Ollama 0.40.16, MXFP4, 20.9B, Modelldigest
  `f38aa0c53da5f8c49d08c43a99df24ff53167fe68e24664a7777288e7656fdfe`.
- Kontext 49152, Ausgabelimit 12000 je Anfrage, Temperatur 0, Seed 7,
  `think=low`, `format=json_schema`, lokal.
- Referenz `eval/bench/reference-v1/reference.jsonl`, SHA-256
  `2f31110952b718882f9d024502c7ff0a6957be09fe210a20fd624958352ff114`:
  62 Einheiten insgesamt, **9 für 21/7322 mit 20 Belegstellen**.

| Lauf | Systemprompt-SHA-256 | Aufrufe | Eingabe-/Ausgabetokens | Anfragenzeit |
| --- | --- | --- | --- | --- |
| A | `d6567ca4c91423b7fb5b67f57f9d3e68944878e8b3eab25c7c12f704921b5a3a` | 1 | 3927/1708 | 49,62 s |
| B | `1c01080d04c957e54ecd32ca6753d18c56338a2aa07067ee495f65a6ae124299` | 2 | 9882/2872 | 93,52 s |

**Vergleichbar als zwei vollständige Verfahren, nicht als isolierter
Segmentierungsversuch.** B verändert gleichzeitig Eingabeformat, Kontextmenge,
Anzahl der Aufrufe, Promptzusatz und Antwortschema (`supporting_quotes`). Deshalb
lässt sich die Verschlechterung nicht ausschließlich den Segmentgrenzen zuschreiben.
B hat mehr kumuliertes Ausgabebudget, nicht weniger. Beide finalen Läufe enden
regulär mit `stop`, ohne Schemaprobleme; B-Aufruf 2 gibt nur eine Aussage und eine
leere Zusammenfassung aus, bereits in der Rohantwort. Kein nachträgliches
Abschneiden durch die Normalisierung erklärt diesen Verlust.

### 1.3 Eingabenprüfung und Grenzen der Artefakte

Die Call-Dateien speichern Eingabehashes, keine vollständigen Nachrichten. A wurde
mit `render_pages` und den bestehenden Markierungen rekonstruiert; B aus den im
Lauf gespeicherten Segmenten und `target_ids`/`supplied_ids`. **Alle drei
`user_sha256` und beide Systemprompt-Hashes stimmen exakt.** Damit ist der an den
Adapter übergebene Text überprüfbar, nicht nur eine angenommene Kontextspanne.

A: 15.924 Eingabezeichen. B: 15.803 und 14.647 Zeichen; 5149/2288 bzw. 4733/584
Eingabe-/Ausgabetokens. Kein Hinweis auf serverseitige Kontextkürzung; die
Modell-intern tatsächlich beachteten Tokens sind nicht beobachtbar. Alle 20
Referenzbelege sind vollständig im rekonstruierten Eingang enthalten. Bei B liegt
jeder in mindestens einem gelieferten Segment; Referenztext selbst wurde dem
Modell nicht als Lösung vorgegeben.

**Artefaktlücken:** Das PDF 21/7322 ist im untersuchten Repository nicht vorhanden.
Die folgende Quellenprüfung verwendet deshalb den hashgeprüften, gespeicherten
Poppler-Text und dessen PDF-Seitenbindung, keine neue visuelle PDF-Prüfung. Die
ursprüngliche Extraktion kann ohne PDF nicht unabhängig gegen das Druckbild geprüft
werden. Keine `ratings`-Dateien in den untersuchten Arbeitsartefakten gefunden;
vorhanden sind die qualitative Phase-2-Durchsicht und `not_assessed` in den Läufen.
Versionsbezeichnungen alleine reichen nicht zur historischen Rekonstruktion:
mehrere Segmentierungsstände heißen `layout-segments/v1`; hier sichern gespeicherte
Segmente und Eingabehashes die Zuordnung. Der konkrete Code-/Runtimezustand ist
nicht vollständig durch einen Run-Commit eingefroren.

## 2. Einzelfallanalyse sämtlicher Referenzeinheiten

### 2.1 Leseregeln und Ursachencodes

`A1` bezeichnet eine Aussage aus A; `T1-A1` eine Aussage aus B-Aufruf 1.
`Σ` bezeichnet die freie Zusammenfassung, **keinen verifizierten Beleg**.
Fundstellen sind halb offene UTF-8-Bytebereiche `[Start,Ende)` im obigen
Extraktionstext, niemals PDF-Bytepositionen. „Fachlich“ meint ausschließlich
Vergleich mit dieser Quelle, keine externe Tatsachenprüfung.

Die verlangten Ursachen werden streng unterschieden:

- **A:** benötigte Information nicht übermittelt.
- **B:** vorhanden, aber nicht erkannt. Interner Erkennungszustand lässt sich aus
  einer Auslassung alleine nicht beweisen.
- **C:** erkannt, aber nicht ausgegeben. Ebenfalls nicht aus bloßer Auslassung
  ableitbar. „In Σ, nicht in statements“ wird separat als Ausgabeform-Verlust
  beschrieben und nicht fälschlich als völlige Nichtausgabe gezählt.
- **D:** ausgegeben, aber falscher Sprecher/Akteur, geänderte Bedeutung oder Einheit.
- **E:** ein korrekt wiedergegebener **Teilfakt** ohne brauchbaren zugehörigen
  Beleg; kann gemeinsam mit D für andere Teile derselben Referenzeinheit gelten.
- **F:** Inhalt und Beleg korrekt, aber Abdeckung nicht erkannt. Für eine ganze
  Referenzeinheit nur bei tatsächlich vollständiger semantischer Wiedergabe;
  ein korrekter Teilfakt ist noch kein Beweis eines vollständigen False Negative.
- **G:** Ursache einer fehlenden Teilinformation intern nicht feststellbar
  (insbesondere B gegen C). Kein Synonym für bewiesenes Modellunverständnis.

### 2.2 Originalfundstellen und nachgewiesener Modelleingang

| Referenz / Kernaussage | Originalfundstellen (Seite: Bytes) | A-Eingang | B-Eingang |
| --- | --- | --- | --- |
| **S33:** 54 Institute, Vergleich 55 in 2021 nur eingeschränkt; 21/16/17, 18 Versicherer, 3 Meldungen | 2: 3998–4374; 4703–4780; 4786–4855; 4857–5050 | alle vier Stellen | alle in Aufruf 1 |
| **S41:** 4,8 Mrd. gemeldete Belastungen, geleistet/potenziell, nicht nur Steuern, keine fiskalische Schadensbewertung, Doppelzählungen möglich | 2: 5181–5381; 5720–5928; 5929–6124; 3: 6275–6497 | alle vier Stellen | alle in Aufruf 1, einschließlich Seitenfortsetzung |
| **S42:** 4,077 Mrd. Banken; 1.185/264/2.628 Mio. nach Sektor; 735/6,4 Mio. andere Bereiche | 3: 6619–6690; 6749–6827; 6830–6903; 6915–7057 | alle vier Stellen | alle Aufruf 1; letzter Beleg zusätzlich Kontext in Aufruf 2 |
| **S43:** zeitliche Aufteilung wegen kumulierter Meldung nicht darstellbar | 3: 7183–7445 | vorhanden | Aufruf 2, gemeinsam mit der Frage |
| **S44:** geleistete/künftige Belastungen, Rückstellungen, Cum/Ex separat, Transaktionen ab 2010 | registriert 3: 8380–8533; 8731–8842; weitere Kontextangaben in Antwort 4/4a und 4b | vorhanden, einschließlich weiterem Kontext | registrierte Belege und Antwort 4/4a in Aufruf 2; „ab 2010“ auch auf S. 1 in Aufruf 1 |
| **S45:** 638 Mio. Rückstellungen für künftige Cum/Cum-Belastungen | 4: 10213–10402; Frage 5 nennt Unternehmen/Finanzinstitute | vorhanden | Frage und Antwort gemeinsam in Aufruf 2 |
| **S46:** 21 Institute meldeten §153-Mitteilungen in 2021; keine §371-Erhebung, keine Auswertungen | registriert 4: 11244–11372; umgebender Antwortabsatz zu Frage 6 | vorhanden | vollständiger Absatz in Aufruf 2 |
| **S47:** Priorität, Bund-Länder-Kernteam, Prüfung weiterer Maßnahmen | registriert 2: 3293–3375; vollständige Vorbemerkung davor/danach | vorhanden | Aufruf 1; Vorbemerkung zusätzlich Kontext in Aufruf 2 |
| **S48:** Fragesteller zitieren Spengel 28,5 Mrd.; berichten Start 15.12.2025, Frist März 2026, Zielgruppen | registriert 1: 626–733; 1827–1940; gesamte Vorbemerkung | vorhanden | gesamte Vorbemerkung in Aufruf 1 |

S33 enthält zusätzlich einen Vergleich mit **20/14011**, der in einem
Einzeldokumentlauf naturgemäß fehlt. Dies ist eine Goldstandard-Scope-Lücke,
kein Verlust durch die Pipeline. Sie blockiert die aktuelle Zahlenmetrik nicht:
55, 2021 und der Fremddokumentvergleich gehören nicht zu deren erwarteter Zahlenmenge.

### 2.3 Modelloutput, Belege, automatische und fachliche Bewertung

| Referenz | A: Inhalt und Belege | B: Inhalt und Belege | Automatik A / B | Fachliche Einschätzung und wahrscheinlichste Ursache |
| --- | --- | --- | --- | --- |
| **S33** | A1–A3 nennen 54, 21/16/17, 18; zugehörige Zitate verifiziert. 3 Meldungen fehlen auch in Σ. Vergleichsvorbehalt fehlt. „bestätigt“ verkürzt „bejaht bzw. gewertet“. | T1-A2–A4 nennen alle sechs Zahlen. A2/A4 verifiziert; A3 montiert Tabellenkopf und Werte zu einem nicht vorhandenen Prosazitat. „Sektoren“ statt Institute und „3 Meldungen beteiligen sich“ ändern die Akteursbeschreibung. Vorbehalt fehlt. | `evidence_only` / `evidence_only`; A fehlt Zahl 3, B fehlen unter **verifizierten** Aussagen 21/16/17 | Viele Teilfakten erkannt. Bündelung macht daraus keine volle Referenzeinheit; B verliert Zahlen wegen realem Zitatfehler. Regierung als Sprecher grundsätzlich richtig. A: **D,G**. B: **D,E,G**. Interne Ursache ausgelassener Vergleichsinformation unbekannt. |
| **S41** | A4/Σ: „geschätzte Schadenssumme laut BaFin“, 4,8 Mrd.; Zitat existiert S. 2, angegeben S. 3, daher abgelehnt. Wesentliche Einschränkungen fehlen. | T1-A5 verbindet getrennte Stellen mit „...“; T1-A10 erwähnt Doppelzählungen, zitiert aber falsche Seite. „BaFin schätzt“ bleibt falsch. Keine fiskalische Bewertung sowie geleistet/potenziell und sonstige Forderungen nicht sachgerecht erhalten. | `missed` / `missed` | Zahl erkannt, Bedeutung verändert, BaFin als Urheber einer Schadensschätzung statt Aggregator von Unternehmensmeldungen. **D,E,G** bei beiden; kein Extraktionsverlust am Seitenübergang. E gilt der korrekt genannten Zahl, nicht der Schadensbehauptung. |
| **S42** | Nur Σ nennt 4,077 Mrd. Banken korrekt; keine dazugehörige Aussage mit Beleg. Sektoraufteilung und 735/6,4 fehlen. | T1-A5 enthält 4,077/735/6,4 korrekt als Zahlen, aber kein verifizierbares zusammenhängendes Zitat. Σ enthält 1,185 und 2,628 Mrd. korrekt umgerechnet, jedoch **264 Mrd. statt 264 Mio.** Die Sektorwerte stehen nicht in der Aussagenliste. | `missed` / `missed` | A: Auswahl-/Ausgabeformverlust, **E,G**. B: **D,E**; Zitatmontage und echter Faktor-1000-Fehler. Die Tabellenüberschrift „Wert in Mio. Euro“ war im Eingang vorhanden. Kein nachgewiesener Einheiten-bedingter False Negative als Hauptursache dieses Scores. |
| **S43** | Keine Aussage und kein entsprechender Inhalt in Σ. | Keine Aussage; Aufruf 2 liefert trotz übermittelter Antwort lediglich S45, Σ leer. | `missed` / `missed` | **G/G**: vorhandene Negativauskunft nicht wiedergegeben. Nicht feststellbar, ob nicht verstanden oder nicht ausgewählt. Die frühere Frage-Antwort-Trennung ist im finalen B behoben. |
| **S44** | Σ nennt „ab 2010“ sowie allgemeine Fragen zu Belastungen/Rückstellungen; keine belegte Aussage über geleistet/künftig und Cum/Ex-Trennung. | T1-A8 enthält „ab 2010“ mit exaktem Zitat, aber aus der Fragesteller-Vorbemerkung und als `government` etikettiert. Antwort 4b aus Aufruf 2 bleibt ungenutzt. | `missed` / `missed` | A: **E,G** (korrekter Zeitraumteil nur in Σ). B: **D,G**. Begrenzte Goldbelege für den Zeitraum verschärfen die Unsichtbarkeit dieses Teilfakts, aber keine vollständige korrekte S44-Ausgabe mit korrekter Herkunft. |
| **S45** | A5: BaFin berichtet 638 Mio. Rückstellungen, künftige Belastungen; verifiziertes Zitat. | T2-A1: **Bundesregierung hat Rückstellungen gebildet**; dasselbe verifizierte Zitat. Dieselbe Fehlzuordnung in Relation und erfundenem Entitätszitat. | **`covered` / `covered`** | A ausreichend quellentreu. B **D**: Sprecher wird zum wirtschaftlich handelnden Akteur. Frage 5 mit den Unternehmen war vorhanden. Die Metrik akzeptiert den Fehler, weil nur 638 und Belegüberlappung benötigt werden: nachgewiesener semantischer False Positive, kein F. |
| **S46** | A6 behauptet pauschal fehlende Kenntnisse; kurzes verifiziertes Zitat endet vor dem 21-Institute-Absatz. Σ nennt 21 Institute/§153, aber ohne eigenen Beleg und mit missverständlicher kausaler Verknüpfung. | Weder Aussagenliste noch leere zweite Σ geben 21 Institute und §371-Grenze wieder. | `missed` / `missed` | A **D,E,G**: Regierung als Sprecher richtig, Kenntnisumfang entgrenzt; Teilinformation 21 in Σ beweist eine Ausgabe, keine völlige Nichterkennung. B **G**. Schmale Referenzfundstelle erklärt, warum A6 nicht als S46 zählt; inhaltlich ist A6 auch keine vollständige S46. |
| **S47** | Weder Aussagen noch Σ nennen Priorität/Kernteam/Maßnahmen konkret. | T1-A6/Σ: Priorität und Koordination korrekt paraphrasiert; Zitat verbindet zwei Stellen mit „...“, nicht gefunden. Koalitionsvertrag fehlt. | `missed` / `missed` | A **G**, B **E,G**. Regierung/BMF als Herkunft plausibel; keine Akteursverwechslung. Nicht nur Goldfehler: im finalen B ist der Beleg tatsächlich unzulässig montiert und die Referenz nicht vollständig. |
| **S48** | Σ: Start 15.12.2025 und Transaktionen ab 2010, keine belegte Aussage; 28,5 Mrd., Frist und Zielgruppen nicht vollständig wiedergegeben. | T1-A1 nennt Start/Frist, Zitatmontage ungültig. T1-A7–A9 enthalten begründende Diskussion, ab 2010 und Zielgruppen mit verifizierten Zitaten, aber alle `government`. 28,5 Mrd./Spengel fehlen vollständig. | `missed` / `missed` | A **E,G**; B **D,E,G**. Die sichtbare Überschrift „Vorbemerkung der Fragesteller“ wird nicht in korrekte Herkunft umgesetzt. Schmale Goldbelege erkennen andere korrekt zitierte Teilpassagen nicht; deren falscher Sprecher und fehlende Schätzung verhindern trotzdem einen strengen F-Befund. |

**Gesamtaussage:** 1/9 ist korrekt reproduziert als technische Bündelabdeckung,
aber weder „nur ein Fakt erkannt“ noch „eine von neun Aussagen semantisch korrekt“.
A erkennt mehrere Institutszahlen; B sogar alle sechs S33-Zahlen, verliert jedoch
Tabellenbelege. B erhält seinen einzigen Coverage-Punkt für eine Aussage mit
falschem Akteur. Die geringe Abdeckung hat mehrere gleichzeitig wirkende Ursachen.

## 3. Ursachenanalyse der Sprecher-/Akteursfehler

### 3.1 Vier verschiedene Rollen

| Quellkontext | Tatsächlicher Sprecher im Dokument | Urheber/Informationsgeber der Behauptung | Referierte Institution/Person | Gegenstand / handelnder Akteur |
| --- | --- | --- | --- | --- |
| Vorbemerkung S. 1, Schadensschätzung | Fragesteller | Spengel 2021, durch Fragesteller zitiert | Spengel; BaFin bei anderen Sätzen | geschätzter Steuerausfall durch Cum/Cum |
| Vorbemerkung S. 1, Abfrage | Fragesteller | Fragesteller berichten über BaFin, teils mit Presseverweis | BaFin | BaFin als Betreiberin der Abfrage; beaufsichtigte Institute als Adressaten |
| Antworten 1–3 | Bundesregierung, übermittelt durch BMF | BaFin aggregiert Unternehmensmeldungen | BaFin | meldende Institute/Unternehmen, ihre Beteiligung und Belastungen |
| Antwort 5 | Bundesregierung | Ergebnisse der BaFin-Abfrage | BaFin | **Unternehmen/Finanzinstitute bilden Rückstellungen**, nicht Regierung/BaFin |
| Antwort 6 | Bundesregierung | BaFin zu Umfrage 2021; Grenzen staatlicher Kenntnisse | BaFin, Finanzämter | Institute machen Mitteilungen; Finanzämter empfangen sie |
| Vorbemerkung S. 2 | Bundesregierung | Bundesregierung/BMF | BMF, Bund-Länder-Kernteam | Priorität, Abstimmung und Prüfung politischer Maßnahmen |

Die Regierung nennt „ab 2010“ auch in Antwort 4/4a. B/T1-A8 ist deshalb kein
Beweis, dass die Regierung diesen Zeitraum überhaupt nicht nennt; falsch ist
die Zuordnung der **tatsächlich zitierten Fragestellerpassage** zur Regierung.

Eine Regierung kann die Behauptung einer Behörde berichten, ohne selbst deren
wirtschaftlicher Akteur zu sein. Umgekehrt macht die Erwähnung von BaFin in einer
Frage diese Passage nicht zu einer Antwort der Bundesregierung. Das einzelne
Schemafeld `speaker` bildet diese vier Rollen nicht vollständig ab; ein grobes
Schema erklärt jedoch nicht allein die eindeutig falschen aktiven Sätze.

### 3.2 Nachweisbare Fälle im Primärvergleich

| Fehlerfamilie / Vorkommen | Originalbeleg | Modellantwort und Diagnose |
| --- | --- | --- |
| **Fragesteller → Bundesregierung:** B/T1-A1, A7, A8, A9 | S. 1: „Vorbemerkung der Fragesteller“ vor allen diesen Passagen. A8 zitiert exakt „Die Abfrage erfasst daher Transaktionen ab 2010.“ (Bytes 2572–2620). | Alle vier `speaker=government`. A1 hat zusätzlich ein montiertes Zitat; A7–A9 sind textuell belegt. B hatte Überschrift und Absatz im selben Segment/Aufruf. **Nachgewiesener Ausgabefehler trotz vorhandener Herkunftsinformation**, keine nachgewiesene fehlende Dokumentstruktur. A/Σ enthält die Startangabe ohne explizite Sprecherannotation; das ist keine zusätzliche nachgewiesene falsche `speaker`-Zuordnung. |
| **Unternehmen → Bundesregierung:** B/T2-A1, Relation „hat gebildet“, Entität Bundesregierung | Frage 5 nennt „Rückstellungen abgefragter Unternehmen“ und „Finanzinstitute“; Antwort S. 4, Bytes 10213–10402: „… wurden … Rückstellungen in Höhe von 638 Mio. Euro gebildet.“ | „Die Bundesregierung hat … Rückstellungen … gebildet.“ Statement und Relation behalten ein verifiziertes passives Zitat, ersetzen dessen erschließbaren Akteur. Das Entitätszitat wiederholt sogar den erfundenen aktiven Satz und scheitert an der Zitatprüfung. Frage und Antwort waren zusammen im selben Bündel. |
| **Aggregator → Schadensschätzer:** A/A4, A/Σ und A-Relation „meldet … Schadenssumme“; B/T1-A5, A10, B/Σ und Relation „schätzt“ | S. 2, Bytes 5181–5381: „… keine fiskalische Bewertung der Bafin oder der Bundesregierung.“ Anschließend Unternehmensangaben, potenzielle Belastungen, Doppelzählungen. | 4,8 Mrd. als „geschätzte Schadenssumme laut BaFin“, „BaFin schätzt“ oder „BaFin … Schadenssumme angegeben“. Die **negative Abgrenzung der Quelle geht verloren**, obwohl sie unmittelbar vor dem Wert im Input steht. „BaFin berichtet 4,8 Mrd. gemeldete Belastungen“ wäre etwas anderes. |
| **Meldungen → Teilnehmer:** B/T1-A4 und B/Σ | S. 2, Bytes 4857–5050: 18 Versicherer geben Beteiligung an; auf Wertpapieraufsicht entfallen 3 Meldungen. | „18 Versicherer und 3 Meldungen … beteiligen sich“. Zahlen korrekt, Gegenstandskategorien falsch koordiniert. Nicht nur eine stilistische Kürzung. |
| **BaFin → beteiligender Akteur:** B-Relation `BaFin – beteiligt – 54 Institute` | S. 2, Bytes 3924–4066: „Nach Angaben … haben 54 Institute eine Beteiligung … bejaht“. | Relation klingt, als beteilige BaFin die Institute; Quelle berichtet deren eigene Angaben. Statement B/T1-A2 ist hier genauer als die Relation. Relationen besitzen kein separates Feld für die Herkunft einer berichteten Behauptung. |
| **Kenntnisgrenze verallgemeinert:** A/A6 und A/Σ | Antwort 6 unterscheidet laufende Offenlegungen beim Finanzamt, 21 Mitteilungen aus Umfrage 2021, keine §371-Erhebung und fehlende Auswertungen. | „keine Kenntnisse über Offenlegungen nach §153 AO oder §371 AO“ isoliert einen kurzen negativen Satz. Σ erwähnt zugleich 21 Institute, verknüpft dies aber unklar mit dem Kenntnisdefizit. Sprecher Regierung richtig; **Geltungsbereich falsch**, keine bloße Rollenklassifikation. |
| **Rückstellungen/Information verwechselt:** A/Σ | Frage 5 fragt nach Kenntnissen über Rückstellungen von Unternehmen, Antwort nennt 638 Mio. | „Die Bundesregierung hat keine neuen Rückstellungen von Unternehmen …“. Die Formulierung verwechselt Kenntnisstand und wirtschaftlichen Bestand; A5 selbst gibt den Sachverhalt zutreffender wieder. Nicht als separater Fehler der verifizierten A5-Aussage zählen. |

B/T1-A3 („21 … 16 … 17 … Sektoren“) ist zusätzlich eine Verwechslung von
Institutsanzahl und Sektorenanzahl. A/A1 („bestätigt“) verliert die Unterscheidung
zwischen gemeldeter und als solche gewerteter Beteiligung. Die Behauptung einer
faktischen Bestätigung ist stärker als das Original. Dies sind Bedeutungsfehler
innerhalb S33, keine weiteren falsch erkannten parlamentarischen Sprecher.

### 3.3 Was Struktur erklärt – und was nicht

Die beiden Vorbemerkungen bleiben in B als Text in Absatzsegmenten erhalten,
werden aber nicht in belastbare explizite Rollenintervalle übersetzt. `context_ids`
zeigt technische Nachbarschaft und einen heuristischen Sprecherhinweis; es gibt
kein strukturiertes Feld „dieser Absatz gehört zur Frage / Antwort / Fremdbehauptung“.
Das kann die Nutzung erschweren (**plausible Mitursache**), ist aber kein Verlust
der Originalinformation. Die vorhandenen Prompts warnen bereits ausdrücklich
davor, Fragestellerzahlen als Regierungsangaben zu behandeln. Mehr desselben
Warntextes ist daher nicht als wirksame Reparatur nachgewiesen.

Der endgültige Fehler zu S45 entsteht sogar bei gemeinsam übermittelter Frage
und Antwort. Das spricht gegen „mehr Kontext“ als alleinige Lösung. Die Übernahme
des Dokumentsprechers als Subjekt eines passiven Satzes ist die naheliegende
Fehlerhypothese; ein mechanistischer Nachweis der Modell-internen Ursache fehlt.

Bei Fehler-B lag die Jahresaufteilungsfrage am Ende von Bündel 1, ihre Antwort
im nächsten Bündel. Die Rohantwort behauptete eine Aufteilung und wiederholte
sie bis zum Tokenlimit. Diese Informationsasymmetrie ist belegt; dass sie alleine
die Wiederholung verursachte, ist nicht bewiesen. Im finalen B liegen Frage und
Antwort zusammen, S43 fehlt trotzdem. Die Grenze erklärt daher nicht dessen
verbleibenden Abdeckungsausfall.

### 3.4 Frühere Läufe: getrennte Ergänzung, nicht in der Statistik

- Alt/A1 nennt die Beteiligtenzahl „konstant“, obwohl 54/55 und eingeschränkte
  Vergleichbarkeit im Text stehen. Alt/Σ macht aus 3 Meldungen „3
  Wertpapieraufsichtseinheiten“, verwendet den Schadensbegriff und behauptet zu
  breit, BaFin habe §153/§371-Daten nicht erfasst.
- Probe-A/A4 verwendet ebenfalls den Schadensbegriff. Probe-A/A6 und dessen Σ
  formulieren „keine neuen Kenntnisse über Rückstellungen“, obwohl gerade ein
  Rückstellungswert berichtet wird; A7 verallgemeinert den Kenntnisstand.
- Probe-B/T1-A2 ordnet Spengels Schätzung den Fragestellern richtig zu – **diese
  Aussage fehlt im finalen B**, sie darf dort nicht als Erfolg mitgezählt werden.
  Probe-B/T1-A3, A9, A10 ordnen Teile der Fragesteller-Vorbemerkung der Regierung
  zu; T2-A1 macht **BaFin** statt Unternehmen zur Bildnerin von Rückstellungen.
  Der Akteursfehler ist derselbe Typ wie in B, aber ein anderer Akteur. Seine Σ
  bezeichnet die parlamentarische Antwort teilweise als BaFin-Antwort und
  wiederholt den Schaden-/264-Mrd.-Fehler.
- Fehler-B erfindet in wiederholten Rohfragmenten eine jährliche Aufteilung und
  zitiert die Frage als Beleg. Das ist eine Frage-zu-Behauptung-Verwechslung,
  jedoch keine abgeschlossene, zugelassene Aussageausgabe.

## 4. Ursachenstatistik mit nachvollziehbaren Zählregeln

Zähleinheit ist ein **Paar (Lauf, Referenz-ID)** aus der Tabelle 2.3: 9 je Lauf,
18 insgesamt. Ein Code zählt höchstens einmal pro Paar, unabhängig von der Zahl
fehlerhafter Statements, Relationsduplikate oder Belege. Mehrfachcodes sind
zulässig; die Spaltensummen sind keine Erfolgs-/Fehlerquote. E zählt ausdrücklich
korrekte Teilfakten mit Belegverlust, D andere fehlerhafte Teile derselben Einheit.
G bezeichnet die verbleibende Unklarheit bei in keiner Ausgabeform wiedergegebenen
Teilinformationen. Die Quellvollständigkeitsprüfung bezieht sich auf die 20
lokalen Referenzbelege, nicht auf die externe Zusatzbehauptung in S33.

| Code | A: IDs / Anzahl | B: IDs / Anzahl | Paare gesamt |
| --- | --- | --- | --- |
| A – nicht im Eingang | keine / 0 | keine / 0 | 0/18 |
| B – nachweislich nicht erkannt | nicht nachweisbar / 0 | nicht nachweisbar / 0 | 0 nachgewiesen |
| C – nachweislich erkannt, überhaupt nicht ausgegeben | nicht nachweisbar / 0 | nicht nachweisbar / 0 | 0 nachgewiesen |
| D – inhaltlich/rollenbezogen verändert | S33,S41,S46 / 3 | S33,S41,S42,S44,S45,S48 / 6 | 9/18 |
| E – korrekter Teilfakt ohne geeigneten Beleg | S41,S42,S44,S46,S48 / 5 | S33,S41,S42,S47,S48 / 5 | 10/18 |
| F – vollständig korrekt einschließlich Beleg, dennoch verfehlt | keine nachgewiesen / 0 | keine nachgewiesen / 0 | 0 nachgewiesen |
| G – Auslassungsursache intern unklar | S33,S41,S42,S43,S44,S46,S47,S48 / 8 | S33,S41,S43,S44,S46,S47,S48 / 7 | 15/18 |

Null bei B/C bedeutet **fehlende Identifizierbarkeit, nicht Fehlerfreiheit**.
Beobachtbar ist ein engerer Ausgabeform-Verlust: A/Σ enthält Teile von
S42/S44/S46/S48 ohne entsprechende belegte Aussage; B/Σ enthält die S42-
Sektorwerte ohne entsprechende belegte Aussage. Das sind fünf Paarmarkierungen,
keine fünf zusätzlichen unabhängigen Fehler oder nachgewiesenen C-Fälle.

Weitere getrennte Zählungen:

- 20/20 registrierte Belegstellen in A und mindestens einem B-Aufruf vorhanden.
- 4 ausdrücklich falsche Sprecherlabels in B: T1-A1, A7, A8, A9; in A kein
  entsprechend eindeutiger falscher parlamentarischer `speaker`-Wert. Dies
  bewertet nicht Akteursfehler innerhalb der Sätze.
- Primäre Aussagezitate: A 1/6 unzulässig (falsche Seite); B 5/11 (vier
  nicht auffindbare Montage-/Tabellenzitate, eine falsche Seite).
- S45 ist in beiden Läufen automatisch `covered`, aber B hat dabei einen
  nachgewiesenen falschen Akteur. Damit mindestens **ein semantischer False
  Positive unter den zwei Coverage-Punkten** des A/B-Vergleichs.
- Keine vollständige Referenzeinheit ist in A oder B nachweislich sowohl
  inhaltlich als auch belegseitig korrekt und trotzdem vollständig übersehen.
  Unterbewertete **Teilfakten** und ungeeignete Goldbündel bleiben gleichwohl real.

## 5. Bewertung möglicher Schwächen des Goldstandards

Unverändert untersucht wurden `bench/metrics.py`, `bench/reference.py`,
`bench/validate.py`, `research/verify.py` und `reference-v1/LIMITATIONS.md`.
Die folgenden Befunde sind **keine neue Bewertungsmethode und keine neu
berechneten verbesserten Scores**. Kleine Vergleiche verwendeten die vorhandenen
reinen Python-Funktionen im Speicher, ohne Artefakte zu verändern.

### 5.1 Was „covered“ tatsächlich verlangt

`match_reference` betrachtet nur normalisierte **statements**, weder freie
Zusammenfassung noch Entitäten, Relationen oder `supporting_quotes`. Benötigt
werden ein akzeptiertes primäres Zitat, mindestens 50 % Überlappung relativ zur
**kürzeren** der beiden Textspannen mit mindestens einem Referenzbeleg sowie alle
Zifferntokens aus `reference.numbers` im Aussagentext oder den `numbers.value`-
Feldern. Mehrere zulässige Aussagen können ihre Zahlen für `covered_jointly`
vereinigen. Bedeutung, Subjekt, Negation, richtige Einheit, Datum und die
vollständige Menge der Referenzbelege sind dafür keine Bedingungen.

Damit ist die Regel zugleich **streng gegen unvollständige Zahlenbündel** und
**zu schwach gegenüber Bedeutungsfehlern**:

- S33 erwartet `{54,21,16,17,18,3}`. A hat fünf dieser sechs Zahlen unter gültigen
  Aussagen; B alle sechs in der Gesamtausgabe, aber unter gültigen Aussagen nur
  `{54,18,3}`. Es fehlt keine generelle Fähigkeit zur Mehr-Aussagen-Vereinigung;
  A lässt eine Zahl aus, B verliert die Tabelle bei der Zitatprüfung.
- Ein vollständiges S33-Zahlenbündel könnte trotz fehlendem Vergleich 55/2021,
  fehlendem Vorbehalt und falschem Sprecher `covered` werden. Diese Teile der
  Referenzprosa sind nicht numerisch operationalisiert.
- S45/B ist der reale Gegenbeweis gegen „Coverage = korrekte Information“:
  falscher Akteur, aber 638 und überlappender Beleg genügen.
- S43, S44 und S47 haben **keine** erwarteten Zahlentokens. Eine zulässige
  überlappende Aussage könnte sie unabhängig vom restlichen Bedeutungsgehalt
  abdecken. Umgekehrt hilft eine korrekte Paraphrase ohne zugehöriges zulässiges
  Originalzitat dem Belegkriterium nicht.
- `speaker_matching=2/2` in A und B bezieht sich nur auf berührte Referenzen
  S33/S45; die vier falschen B-Sprecherlabels auf S. 1 gehen in diesen Nenner
  gar nicht ein. Das ist keine globale Sprecherpräzision.

### 5.2 Bündel, Belegauswahl und Scope

| Schwäche | Konkreter Befund | Auswirkung im untersuchten Vergleich |
| --- | --- | --- |
| Sehr verschieden große Referenzeinheiten | S33 kombiniert sechs aktuelle Zahlen, Vergleich, Vorbehalt; S45 im Wesentlichen einen Rückstellungsbetrag. | 1/9 gewichtet sehr unterschiedliche Informationsmengen gleich und verdeckt Teilfortschritte. Keine Rechtfertigung, aus Teilfakten volle Referenzerfolge zu machen. |
| Nicht jeder Teil der Referenzprosa besitzt einen registrierten Beleg | S44-Belege nennen nicht „ab 2010“; S47 registriert nur Kernteam, nicht den davor stehenden Prioritätssatz; S46 registriert nur 21 Institute. | Andere korrekte Teilpassagen können als `outside_reference` erscheinen. Probe-B/T1-A8 hat etwa ein korrektes Prioritätszitat, trifft aber S47s Kernteamspanne nicht. **Nicht mit finalem B/T1-A6 vermischen**, dessen Zitat montiert und unzulässig ist. |
| S48 nur über zwei ausgewählte Spannen abgebildet | Startdatum/Schadensschätzung registriert, Zielgruppen und Transaktionen nicht als eigene Anker. | B/T1-A7–A9 werden außerhalb der Referenz geführt, obwohl sie zur referenzierten Vorbemerkung gehören. Sprecherfehler und fehlende 28,5 Mrd. bleiben unabhängig davon echte Defizite. |
| Fremddokumentwissen | S33 enthält 20/14011 als Vergleich. | Im Einzeltexteingang unmöglich vollständig reproduzierbar; **kein** derzeitiger numerischer Blocker. |
| Interpretierte Zeitzuordnung | S45 benennt in der Referenz „2025/26“, im Originalbeleg nur „Bafin-Abfrage“. | Kontextableitung statt wörtlichem Beleg; sollte kenntlich sein. Die derzeitige Coverage prüft diese Zeit ohnehin nicht. |
| Vorbehalte heuristisch markiert | `needs_uncertainty` wird aus Typen/Relationen gebaut. S41 ist trotz Doppelzählungs-/Bewertungsgrenze `False`, S47 `True`. | Die berichtete Vorbehaltquote kann gerade den wesentlichen Verlust bei 4,8 Mrd. übersehen. Irgendein Unsicherheitslabel genügt, ohne Zuordnung zum richtigen Vorbehalt. |
| Inhaltlich unvollständiger Referenzsatz | Betroffenheit amtierender Personen (4c), Verschwiegenheit/Weitergabe (6a/b) fehlen als eigene Einheiten. | Niedrige Gesamtqualität kann auch außerhalb der neun Einheiten liegen; eine höhere 9er-Abdeckung wäre nicht automatisch vollständige Dokumentanalyse. |

### 5.3 Zahlen, Einheiten und Datumsformate

Die Funktion `research.verify.numbers` entfernt Punkt und Komma aus jedem
Ziffernblock. Maßeinheit und Größenordnung werden nicht interpretiert.
`_statement_numbers` liest nicht einmal `numbers.unit` oder `meaning`.
Diese lokalen Funktionsproben zeigen das Verhalten exakt:

| Eingaben | Zifferntokens | Verhalten / Bedeutung |
| --- | --- | --- |
| `264 Mio. Euro` / `264 Mrd. Euro` | beide `{264}` | falsche Gleichheit trotz Faktor 1000; realer B/Σ-Fehler wird durch einen bloßen Zahlenvergleich nicht erkannt |
| `4,8 Mrd. Euro` / `48 Mrd. Euro` | beide `{48}` | falsche Gleichheit trotz Faktor 10 |
| `6,4 Mio. Euro` / `6400000 Euro` | `{64}` / `{6400000}` | semantisch gleich, numerischer Vergleich ungleich; potenzieller False Negative, nicht als tatsächliche Hauptursache von A/B belegt |
| `1.185 Mio. Euro` / `1,185 Mrd. Euro` | beide `{1185}` | hier zufällig richtige Gleichheit bei korrekter Umrechnung, kein allgemeiner Einheitenvergleich |
| `15. Dezember 2025` / `15. November 2025` | beide `{15,2025}` | falscher Monat unsichtbar |
| `15.12.2025` / `15. Dezember 2025` | `{15122025}` / `{15,2025}` | gleicher Tag, verschiedene Tokens |

Die neun Coverage-Regeln vergleichen Zeitfelder (`stichtag_or_period`, `dates`)
nicht als normalisierte Daten. Deshalb ist kein nachgewiesener Datumsformatfehler
die Ursache der 1/9-Werte. Das Risiko betrifft zusätzliche Ankerprüfungen und
künftige Fälle, nicht eine hier heimlich korrigierbare Abdeckung.

`source_quality.numbers_not_in_own_quote` wird zudem **nur für gültige primäre
Zitate** berechnet. B hat dort keine Treffer nicht etwa deshalb, weil sämtliche
Zahlen gut belegt wären: Die Aussagen mit montierten Zitaten sind vorher schon
aus dieser Teilprüfung ausgeschlossen. Zusammenfassungsprüfung betrachtet nur
Ziffervorkommen in irgendeinem gültigen Outputzitat, nicht die semantische
Stützung des jeweiligen Zusammenfassungssatzes.

### 5.4 Mehrere Belege und Paraphrasen

Die Pipeline kann Zusatzbelege speichern; die Coverage benutzt sie bewusst nicht.
In A gibt es dieses Feld nicht, in B sind **alle elf `supporting_quotes` leer**.
Das Ignorieren zusätzlicher Belege erklärt daher keinen konkreten verlorenen
Coverage-Punkt in diesem A/B-Paar. Modellzitatmontagen durch `...` sind keine
Mehrbelege und dürfen nicht durch eine großzügigere Metrik „repariert“ werden.

Eine paraphrasierte **Aussage** darf korrekt sein; die derzeitige Coverage
verlangt keine wörtliche Gleichheit ihres Aussagentexts mit der Referenz. Sie
verlangt aber ein verifiziertes **Zitat**. B/T1-A6 paraphrasiert Priorität und
Koordination sinnvoll, verletzt diese zweite Bedingung. A/S42 nennt einen
korrekten Teilwert nur in Σ. Beides sind Unterschiede zwischen Inhaltswiedergabe
und belegter Ausgabe, keine Beweise, dass komplette korrekt belegte Aussagen
fälschlich verfehlt werden.

### 5.5 Zusätzlich gefundener Fehler der Seitenprüfung

A enthält eine Entität „Bundesregierung“, `quote="Antwort der Bundesregierung"`,
`page=2`. Der gespeicherte Checker meldet `valid=True`, `found_page=2`,
`page_break=True`, seine aufgelösten Bytes `[228,255)` liegen aber eindeutig
auf **Seite 1** (`pages=[1]`). Ein erneuter rein lokaler Aufruf von
`validate.check_quote` reproduziert genau diesen Widerspruch.

`research.verify._across` prüft kurze Anfangs-/Endfragmente in Nachbarseiten und
sucht anschließend im zusammengefügten Text. Es erzwingt nicht, dass der gefundene
Treffer tatsächlich die Seitengrenze überquert. So kann ein Zitat vollständig auf
der Nachbarseite als Übergang akzeptiert werden. Dies ist ein **konkreter
Verifikationsfehler**, nicht nur eine Goldstandard-Schwäche. Er betrifft hier A's
Entitätszählung (8/10 insgesamt), nicht die Aussagequote 5/6 oder die 1/9-
Referenzabdeckung. Die historischen Werte bleiben unverändert; keine stillschweigende
Neuberechnung. Dieser Fehler sollte separat behoben und versioniert getestet werden.

## 6. Technische Engpässe gegenüber Modellgrenzen

| Befund | Nachgewiesen | Was daraus nicht folgt |
| --- | --- | --- |
| Dokumentbereitstellung | Alle 20 Belegspannen inklusive Tabellenkopf, Einheiten, Negationen und Sprecherüberschriften geliefert; Eingabehashes passen. | Keine unabhängige visuelle PDF-Extraktionsprüfung möglich; keine Aussage über andere PDFs. |
| Kontext-/Ausgabelimit | Finale Eingaben passen deutlich in 49152 Tokens; Ausgaben 1708 bzw. 2288+584 enden regulär. Fehler-B dagegen erreicht 12000. | Kein Nachweis, dass ein größeres Kontextfenster oder mehr Ausgabetokens die finalen Auslassungen lösen. |
| Postprocessing | Rohantworten haben bereits 6 bzw. 10+1 Aussagen; B/Teil 2 bereits leere Σ; keine gemeldeten Schemaprobleme. | Nicht jede Formatnormalisierung ist grundsätzlich verlustfrei, aber kein solcher Mengenverlust in diesen Läufen. |
| Informationsauswahl | Mehrere Teilfakten nur in Σ, deutliche Vernachlässigung von B/Teil 2 trotz vorhandener Antworten. | Nicht unterscheidbar, ob fehlende übrige Fakten nicht verstanden oder bewusst/unbewusst ausgesiebt wurden. |
| Rollen/Semantik | Falscher Akteur trotz gemeinsamer Frage/Antwort; falsche `speaker`-Labels trotz sichtbarer Überschrift; Verlust von Negationen/Einheiten. | Keine belegte prinzipielle Unfähigkeit von gpt-oss:20b; Prompt-/Schema-/Modellinteraktion wurde nicht isoliert. |
| Zitatausgabe | B montiert Quellen trotz ausdrücklichem Verbot; Zusatzbelege bleiben leer. | Nicht sinnvoll durch bloße Aufweichung der Zitatprüfung zu lösen. |
| Bewertung | Bündelunterbewertung von Teilfakten und semantischer False Positive S45; Seitenprüfungsfehler bei Entität. | Eine bessere Bewertung erzeugt noch keine bessere Analyse. |

**Plausible, noch ungetestete Promptursachen:** Die gemeinsame Anweisung fordert
zuerst eine Zusammenfassung in 5–10 Sätzen, später vollständige zentrale Aussagen,
zugleich „Lieber weniger …“. Das Schema erzwingt weder Beleginventar noch eine
nachvollziehbare Abdeckung der Dokumentabschnitte. Die beobachtete knappe
Aussagenliste passt zu diesem Auswahlproblem, beweist aber keine Kausalität der
Feldreihenfolge. B erbt außerdem Anweisungen über Text „zwischen Markierungen“
und Seitenköpfe `=== Dokument ... ===`, erhält aber JSON-Segmente ohne diese
Markierungen; der Zusatz nennt das Feld `page`, bereinigt den alten Bezug jedoch
nicht vollständig. Diese **nachgewiesene Formatinkonsistenz** ist eine mögliche
Mitursache von Verwirrung, nicht der Nachweis der Ursache einzelner falscher Seiten.

B kostet mehr Eingabetokens und Aufrufe, ohne bessere Referenzabdeckung. Der
zusätzliche Kontext enthält auch ganze frühere Absätze als heuristische Hinweise;
das ist kein fertiges Rollenmodell. Ein separates Retrieval-/OpenSearch-Problem
liegt hier nicht vor: Der gesamte maßgebliche Inhalt wurde bereitgestellt.

Die verschiedenen Antworten in Alt, Probe-A und A trotz gleicher nomineller
Modellparameter zeigen Laufvariation. Sie sind keine kontrollierten Wiederholungen
mit vollständig protokollierter Runtime-/Cachekonstanz. Deshalb weder behaupten,
Seed 7 garantiere Determinismus, noch aus einem Vergleich sicher eine Überlegenheit
oder prinzipielle Modellgrenze ableiten.

## 7. Priorisierte Empfehlungen für Phase 3B

Es wird **keine Phase-3B-Implementierung** mit diesem Bericht vorgenommen.
Die Empfehlungen sind Hypothesen für einen später ausdrücklich autorisierten
Versuch; keine bereits nachgewiesenen Verbesserungen.

| Priorität | Ansatz | Erwarteter Nutzen / Begründung | Kleinster sinnvoller Test |
| --- | --- | --- | --- |
| **1** | Belegsammlung vor Zusammenfassung | Größter erwarteter unmittelbarer Gewinn: Teilfakten sind vorhanden, aber häufig nur in Σ, ohne Beleg oder in montierten Zitaten. | Beim bisherigen vollständigen Dokumenteingang zuerst atomare Originalbelege mit Seite und begrenzter Aussage erfassen; Zusammenfassung ausschließlich daraus ableiten. Gleiches Modell, gleiche Quelle, bestehender Adapter; zuerst Ausgabereihenfolge/-vertrag in einem Aufruf testen, bevor mehrere Modellstufen gebaut werden. |
| **2** | Explizite Rollen-/Sprecherprüfung | Direkt gegen den gefährlichen S45-Fehler und die vier falschen Herkunftslabels. | Pro Beleg Dokumentsprecher, berichtenden Informationsgeber, handelnden Akteur und dessen Originalformulierung unterscheiden; Unklarheit offenlassen. Als eigene zweite Variante nach Priorität 1 testen, damit Effekte unterscheidbar bleiben. |
| **Parallel, getrennte Qualitätskontrolle** | Gezielt Bewertungslogik prüfen | Notwendig, damit Teilgewinne und semantische Fehler sichtbar bleiben; macht die Ausgabe selbst nicht besser. | Seitenübergangstest für vollständig auf Nachbarseite liegende Zitate; getrennte diagnostische atomare Teilfakt-/Einheiten-/Akteursbewertung mit menschlicher Durchsicht. Eingefrorenes v1 und seine vier Zahlen weiterhin parallel ausweisen, keine rückwirkende Scoreänderung. |
| **3** | Promptgestaltung bereinigen | Geringer Aufwand, plausibler Beitrag; bisherige Warnungen allein haben Fehler nicht verhindert. | Markierungs-/Seitenanweisungen an das tatsächliche Eingabeformat anpassen; Vollständigkeit gegen „weniger“ klar priorisieren; keine zusätzlichen wortreichen Warnblöcke ohne isolierten Test. |
| **4** | Anderes lokales Modell | Kann helfen, aber kein vorhandener kontrollierter Modellvergleich stützt eine Rangfolge. | Erst mit festem Eingabe-/Ausgabevertrag, gleichem Dokumentumfang und identischer Bewertung vergleichen; gleiche Kostenfreiheit und lokale Verarbeitung. Kein Modell hier als überlegen behaupten. |
| **5** | Weitere Dokumentstrukturierung | Als alleiniger Hebel schwach begründet: relevante Strukturwörter sind vorhanden und finale Frage/Antwort-Paare bleiben zusammen. | Nur gezielte Lücken wie explizite Frage-/Antwortrollen oder nachgewiesene Tabellenfehlinterpretation untersuchen. Kein neuer Parser, Vektorindex oder größerer Segmentierungsapparat ohne Nachweis. |

### Konkrete Entscheidungsvorlage für den nächsten Versuch

**Zuerst einen belegorientierten Ausgabeversuch auf Basis von `analysis-full`
testen, nicht die Segmentierung ausbauen.** Er sollte keine freien
Zusammenfassungsfakten erzeugen, die nicht zuvor einer Originalstelle zugeordnet
wurden. Priorität 1 adressiert Auswahl und Belege; die anschließende getrennte
Rollenvariante adressiert Akteure. Eine echte zweistufige Modellpipeline ist erst
zu rechtfertigen, wenn der kleine Vertragsversuch nicht ausreicht. Das wahrt die
kleinste Änderung und macht den Effekt interpretierbarer.

Ein späterer Erfolg sollte nicht allein „mehr als 1/9“ bedeuten. Zusätzlich zur
unveränderten v1-Metrik prüfen: mehr korrekt belegte Teilfakten, keine Zitatmontagen,
korrekte Einheiten und Einschränkungen, keine Bundesregierung als Bildnerin von
Rückstellungen, keine Umdeutung einer Frage in eine Behauptung. Diese konkreten
Fehlerbeispiele sind Prüffälle, **keine in den Produktionsprompt eingebauten
Zielantworten**. 21/7322 ist bereits Entwicklungsfeedback; neue Erfolgsaussagen
brauchen mehrere nicht zur Anpassung benutzte Dokumente, Wiederholungen und
menschliche semantische Durchsicht.

### Prüfung und Änderungsumfang dieser Diagnose

- Bestehende Scores mit den unveränderten lokalen Funktionen reproduziert;
  A/B-Nenner, Referenzanzahl und alle drei Eingabehashes geprüft.
- Rohantworten, normalisierte Ausgabe, ursprüngliche Quellpassagen und
  Zusatzartefakte gegeneinander gelesen; Zahlen-/Datumsverhalten sowie den
  Seitenprüfungsfehler ohne Modellaufruf reproduziert.
- Ausschließlich diese Diagnose neu angelegt. Bereits vorhandene uncommittete
  Phase-2-Änderungen bleiben bestehen. Keine Änderungen an Referenz, Metriken,
  Pipelines oder Benchmarkläufen; keine Downloads, APIs, Commits oder Pushes.
- Keine neue vollständige Testsuite erforderlich: keine ausführbare
  Produktänderung. Der Phase-2-Stand mit 788 bestandenen/17 übersprungenen Tests
  ist historischer Kontext, **kein in Phase 3A neu ausgeführter Testnachweis**.

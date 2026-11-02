# Evaluationsplan: Kandidatengewinn vor Backend-Integration

**Status: vorläufig registrierbarer Entwurf; keine neuen Retrieval-Ergebnisse.** Die Studie führt keine Inferenz, Suchmotor-Instanz oder neue Rangoptimierung aus. Die bekannten drei Fragen sind Entwicklungsdaten. Selbst ein positives Ergebnis darauf rechtfertigt erst eine unabhängige Bestätigung, keine allgemeine Qualitätsbehauptung.

## 1. Referenz und unveränderte Auswertung

Die vollständigen Herkunftsangaben stehen in [sources-and-licenses.md](sources-and-licenses.md), die geprüften Werte in [evidence/verified-findings.json](evidence/verified-findings.json). Wiederzuverwenden sind:

| Identität | Festgelegter Bezug |
| --- | --- |
| Produktbaseline | main 7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0; gespeicherter SQLite-Hybrid-Vergleich aus #73 zusätzlich |
| Korpus | 201 Dokumente, 4.451 Chunks; 32ca0eb0417a62b362c6f0a825c5995f17d1a792545dc97f11b956602f6eadd0 |
| SQLite-Datei | 980b652208d04a7f456559a068f37cf31edd8327a2d2661f44c23089f2130be5 |
| Gold-v1 | Manifest 57c035fbe33ee38f28f199a81165c405e0c612eaf17447c9f0fe930972a3b446; bestehende Owner-Bewertungen und Pflichtalternativen |
| Embeddingprofil | 016a2c5b16c6342467302d2c0a91626ff38a8ffbb4da1d109bef571b23eef9f8, Qwen3-Embedding-0.6B, 1.024 Dimensionen |
| Modellrevision | 97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3; kein Neuladen unter gleichem Modellnamen ohne Datei-/Profilprüfung |
| Queryvektoren | gespeicherte Float32-Bytes aus #73/E4, einzeln gehasht; keine Neuinferenz im Backendvergleich |
| Auswerter | scripts/evaluate_gold.py: covering_chunks, span_ranks, question_metrics; dessen konkreten Dateihash zusätzlich binden |

Bei einem neuen Snapshot ändern sich Korpus, Profil oder Gold nur durch eine neue Experimentversion mit neuer Baseline. Keine Mischung alter Zahlen mit neu extrahierten Chunks. Die gespeicherten Branch-Auswerter können vom aktuellen main abweichen: zuerst dieselben Referenzergebnisse exakt nachrechnen, erst dann gemeinsame Auswerterversion registrieren. [scripts/evaluate_gold.py:L1304](https://github.com/many4one/open-intelligence/blob/7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0/scripts/evaluate_gold.py#L1304), [scripts/evaluate_gold.py:L1336](https://github.com/many4one/open-intelligence/blob/7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0/scripts/evaluate_gold.py#L1336), [scripts/evaluate_gold.py:L1345](https://github.com/many4one/open-intelligence/blob/7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0/scripts/evaluate_gold.py#L1345), [experiments/opensearch/results/reproducibility.json:L1](https://github.com/many4one/open-intelligence/blob/fb9e9515631d644e94927ed23387451562f6d75c/experiments/opensearch/results/reproducibility.json#L1).

## 2. Verifizierte Ausgangswerte

Recall zählt Gold-Einheiten mit Relevanz 2, Tabellen wie im bestehenden Auswerter dokumentweise zusammengefasst. Pflichtfakten zählen die Owner-Alternativen, keine selbst erfundenen neuen Kriterien.

| Frage / Verfahren | rel=2 @20 | rel=2 @50 | Pflicht @20 |
| --- | ---: | ---: | ---: |
| de-1 SQLite hybrid | 5/26 | 5/26 | 2/4 |
| de-1 OpenSearch BM25 | 4/26 | 5/26 | 0/4 |
| de-1 OpenSearch hybrid | 1/26 | 6/26 | 0/4 |
| de-3 SQLite hybrid | 0/12 | 0/12 | 1/5 |
| de-3 OpenSearch BM25 | 1/12 | 1/12 | 2/5 |
| de-3 OpenSearch hybrid | 0/12 | 1/12 | 1/5 |
| de-4 SQLite hybrid | 3/7 | 4/7 | 2/3 |
| de-4 OpenSearch BM25 | 4/7 | 4/7 | 3/3 |
| de-4 OpenSearch hybrid | 3/7 | 4/7 | 2/3 |

Quelle: [experiments/opensearch/results/comparison.json:L1](https://github.com/many4one/open-intelligence/blob/fb9e9515631d644e94927ed23387451562f6d75c/experiments/opensearch/results/comparison.json#L1). Für diese Läufe liegt **kein vergleichbares @200** vor: Die Kanalrankings sind auf 50 begrenzt. Man darf weder @50 als @200 ausgeben noch fehlende Zeilen als irrelevante Treffer behandeln. Ein neuer Tiefenvergleich benötigt gespeicherte Listen von mindestens 200 je Kanal; bei weniger Treffern Exhaustion belegen.

E1-B hat bei de-3 160 Kandidaten, eine diagnostische Obergrenze von 4/12 rel=2 und 4/5 Pflichtfakten, erreicht aber nur 0/12 und 1/5 @20. E3 verändert diese beiden Top-20-Werte nicht. E4 erreicht trotz 33 ausgewählter Dokumente und 2.099 gelesener Chunks ebenfalls 0/12 und 1/5. Diese Werte sind unterschiedliche Stufen/Verfahren, keine austauschbaren Baselines. E2 hat einen kleinen @10-Gewinn im PR-Bericht, aber keinen @20-Gewinn und kein hier nachgerechnetes Rohartefakt. E5a/V2 brachen technisch vor dem vollständigen Goldvergleich ab.

## 3. Kleinstes nächstes Experiment: gespeichertes Kandidaten-Audit

**H0:** Die in #73 vorhandenen zusätzlichen lexikalischen Treffer ergänzen die vollständige E1-B-Union oder E4; bisherige Fusion verliert einen Teil davon. Das ist eine prüfbare Hypothese, noch kein bestätigtes Union-Ergebnis.

Ein separater Experiment-PR verwendet ausschließlich die gespeicherten vollständigen E1-B-Listen, #73-Kanäle und E4-Passagen. Vor dem Join müssen identische Korpus-/Processing-/Chunk-Identitäten nachgewiesen werden. Join über Original-SHA und Chunk-ID mit überprüftem Processing-Kontext; kein Join allein über Titel, Dateiname oder SQLite rowid. Fehlen passende gespeicherte Identitäten oder Passagen, wird dies als fehlende Evidenz ausgewiesen; keine neue Inferenz als stiller Ersatz.

Ausgabe je Gold-Einheit: bisheriger Kanalrang, neue Kanalränge, Dokument vorhanden?, Passage vorhanden?, Verlust durch Kandidatenbildung, Pool-Limit oder Ranking, erreichbare Pflichtalternative. Union-Reihenfolge darf nicht mit Goldlabels bestimmt werden. Eine goldinformierte Mengen-Obergrenze ist ausschließlich Diagnose und wird nie als Ranking oder gemessener Top-20-Erfolg ausgegeben.

**Entscheidung:** Erschließt die zusätzliche gespeicherte Union bei de-3 mindestens zwei bisher in E1-B fehlende rel=2-Einheiten oder eine zusätzliche Pflichtalternative, lohnt ein neuer Kandidatenkanal-Versuch. Liefert sie keine zusätzliche Abdeckung, rechtfertigt sie keinen neuen Kanal allein aufgrund des Engine-Namens. Enthält sie ausreichend relevantes Material, aber schlechte Ränge, folgt ein enges Rankingexperiment auf genau diesem eingefrorenen Pool. Die bekannte E1-B-Obergrenze begründet bereits Rankingbedarf; das Audit soll entscheiden, ob der Pool zuvor sinnvoll erweitert werden kann. Aufwand ca. 0,5–1,5 Tage; kein Dienst oder Modell nötig.

## 4. Aussichtsreiche Folgehypothesen und Ablationen

| Hypothese | Einzige wesentliche Änderung | Unveränderlich / Kontrollarm | Falsifikation |
| --- | --- | --- | --- |
| H1: unabhängiges Dokumentretrieval erschließt fehlende Quellen | separater Ganzdokument-Index aus vorhandener Extraktion; Top20 Dokumente öffnen vorhandene Passagen | Chunking, Vektoren, Fragebytes; globaler Passagekanal bleibt; Vergleich zu E4 und reinem Passage-BM25 | Dokument-Oracle verbessert sich nicht; oder zusätzlicher Passagepool bleibt ohne neue Gold-Einheiten |
| H2: präzisere lexikalische Repräsentation hilft | eine vorab gewählte Variante: Titel/Heading-Felder und typisierte Identifier; DE/EN-Analyzer in separatem Arm | gleiche Engine, Scherben, Texte und Suchbudgets | keine zusätzliche Abdeckung oder Regression auf Kontrollfragen |
| H3: Inhaltsbewertung verbessert vorhandenen Pool | ein gepinnter kleiner Cross-Encoder oder separat zugelassener Reranker bewertet höchstens 200 gespeicherte erlaubte Passagen | gleicher Pool und Reihenfolge als Input, RRF als Kontrolle, feste Trunkierungsregel | keine Top-20-Zunahme, unvollständige Scores/IDs, schlechter Quellenbezug oder Budgetverletzung |

Für H1 zunächst genau eine Konfiguration registrieren: BM25 auf Titel^2 und zusammengeführtem Dokumenttext, standard-Analyzer; 20 Dokumente; innerhalb jedes Dokuments lexikalisch die besten 10 bestehenden Passagen; maximal 200 Dokumentkanal-Kandidaten. Ohne Per-Dokument-Vektor-Neuberechnung. Den zusätzlichen Kanal zunächst **nur auf Abdeckung** prüfen. Seine Union mit globalen BM25-/Vektorkanälen sowie Auswahl auf ein späteres Re-Ranking-Budget müssen separat protokolliert werden. Keine verdeckte harte Dokumentauswahl für den globalen Kanal.

Dokument-Oracle misst, welche Goldstellen in den gewählten Dokumenten überhaupt liegen. Passage-Oracle misst danach, was die innerhalb der Dokumente erzeugten Kandidaten enthalten. So lässt sich ein Erfolg bei Dokumentauswahl von einem Misserfolg beim Finden der konkreten Passage unterscheiden. Die Werte 20/10 und Boost 2 sind Entwurfsentscheidungen, keine angeblich optimalen Parameter; nach Sichtung der Ergebnisse nicht im selben Versuch tunen.

H2 wird nicht gleichzeitig mit H1 optimiert. Sprachfelder zunächst als zwei festgelegte Varianten mit OpenSearch-Standard-Analyzern german und english; Sprache aus vorhandenen Metadaten oder versionierter deterministischer Erkennung. ICU nur als weitere begründete Variante. Auch eine Wortstamm-Verbesserung hilft nicht automatisch bei deutschen Fragen zu englischen Dokumenten.

H3 erst nach Prüfung der E5a/V2-Abbruchursachen: exakt eine Bewertung je erwarteter Kandidaten-ID, keine unbekannten IDs, keine fehlenden oder doppelten Scores, vollständige Rohantwort-/Kostenprovenienz. Ein Fehler stoppt die Qualitätsauswertung. Fehlende Modellbewertungen dürfen nicht unbemerkt durch RRF ersetzt werden. Modelllizenz, Revision, Tokenbudget, Hardware und potenzieller Datentransfer werden vorab separat freigegeben; dieser Plan löst keine kostenpflichtige Modellnutzung aus.

## 5. Metriken und Verlustzuordnung

1. **Recall rel=2 und rel≥1 @20/@50/@200** je Frage sowie Mikro- und Makromittel. Zähler/Nenner, hinzugekommene/verlorene Einheiten und deren Ränge speichern. Primär bestehende lenient-Definition, zusätzlich strict: bei mehrteiliger Fundstelle müssen alle erforderlichen Chunks eines gültigen Runs vorkommen. Tabellenzusammenfassung und konservative Auswertung beibehalten.
2. **Pflichtfaktenabdeckung @20**, zusätzlich @50/@200 diagnostisch, mit unveränderten Owner-Alternativen. Ein gefundener Chunk ist noch keine fachlich verifizierte Antwort.
3. **Verluststufen:** Extraktions-/Gold-Zuordnungsfehler → nicht in Kanalunion → durch Auswahlbudget entfernt → im Pool, aber Rang >k → erreicht. Jede Einheit genau der ersten zutreffenden Verluststufe zuordnen. Rohlisten, Pool und vollständige finale Reihenfolge archivieren; nicht nur Endmetriken.
4. **Dokumente versus Passagen:** Dokument-Recall@5/@10/@20 und maximal erreichbare Fundstellen-/Pflichtabdeckung, anschließend Passage-Recall. Eine Passage pro Dokument ist keine faire Ersatzmetrik für Passage-Recall@20.
5. **Mehrsprachigkeit:** bestehende DE-Fragen und vorab fachlich geprüfte EN-Entsprechungen; DE→DE, EN→EN, DE→EN, EN→DE getrennt berichten. Äquivalente Übersetzungen sind korrelierte Varianten, keine neuen unabhängigen Fragen. Ein zusätzlicher Satz bisher unbenutzter Fragen braucht vor Ausführung abgeschlossene Owner-Goldbewertung; neue Goldversion getrennt ausweisen.
6. **Qualitätsgrenzen:** Unbewertete Passagen sind nicht automatisch irrelevant. Precision/nDCG nur bei ausreichenden Bewertungen; ansonsten bestehende Präzisionsuntergrenze und Bewertungsabdeckung nennen. Keine statistische Allgemeingültigkeit aus drei bekannten Fragen.

## 6. Latenz, Ressourcen und Reproduzierbarkeit

Das technische Kontrollprofil bindet Engine-/Image-Digest, Client und Plugins, Mapping/Settings-Digest, Scherben/Repliken, JVM-Heap, Container-/Prozesslimit, CPU/ISA, RAM, Datenträger, Betriebssystem, Indexgeneration, Importprogramm und Querybytes. Eine Image-Tagnummer allein ist kein Pin. Embedding-Byte-Roundtrip, Chunkanzahl, eindeutige Quellenzuordnung und effektive Mappings vor Retrieval prüfen.

Nach einem separaten Kaltstartmesspunkt: fünf Warmup-Abfragen und 30 gemessene Wiederholungen je Frage/Verfahren bei Concurrency 1; Reihenfolge mit dokumentiertem Seed mischen. p50/p95, Maximum, Start-/Build-/Refreshdauer, Prozess-RSS-Spitze, JVM-Heap, Gesamt-Containerverbrauch, CPU-Sekunden, Indexbytes und temporären Build-Speicher berichten. Such- und Reranker-Latenz getrennt sowie Ende-zu-Ende inklusive Autorisierung/Hydration messen. Cachezustand und Nebenlast festhalten. Vektoren nicht während der Messung neu erzeugen.

Zwei vollständige Replays auf derselben Plattform müssen identische Referenzzuordnungen und Top-k-IDs erzeugen. Floats zusätzlich dokumentieren; angenäherte kNN-Rangabweichungen nicht kaschieren. CPU/ARM64-Replay ist eine eigene Validierung. Keine ARM64-/Hetzner-Freigabe aus dem x86_64-Actions-Test ableiten.

Als vorläufige Stopbudgets für 201 Dokumente: Suchmotor ≤2 GiB Gesamtverbrauch, optionaler lokaler Reranker ≤4 GiB separat, p95 Retrieval ≤1 s, p95 einschließlich Reranker ≤5 s auf festgelegten 2 vCPU. Das sind Ziele, keine Messwerte oder Produktions-SLAs. Bei Überschreitung stoppen und Kosten/Nutzen neu bewerten; Limit nicht nachträglich still erhöhen. Eine größere Hardware darf nur als neue Konfiguration erscheinen.

## 7. Sicherheit und Quellenintegrität als harte Gates

Synthetische Tests ergänzen den Qualitätskorpus, ohne dessen Gold zu verändern: Public, Private-A, Private-B; gleiche Bytes mit unterschiedlichen Captures/Rechten; entzogenes READ/REFERENCE; gelöschte Quelle; veraltete ACL-/Indexgeneration; frei erfundene und manipulierte Chunk-/SHA-/Offset-Referenzen. Jeden lexikalischen, kNN-, Dokument-, exakten, Facetten- und Fallbackpfad prüfen.

**Erwartung: null verbotene Treffer, Counts, Facettenwerte oder Textfragmente; null falsche Originalzuordnungen.** Vor/während Retrieval wirksame Filter und erneute Rechteprüfung bei Auflösung nachweisen. Autorisierung darf nicht allein aus Suchindex-Metadaten stammen. Falls ein Backend den Scope-Vertrag nicht erfüllt, kein privater Bestand und keine Produktivintegration.

Für alle ausgegebenen Treffer: Identität im Original-/Dokumentstore auflösen, erwarteten SHA und Processing-Digest prüfen, originale Capture-Referenz erhalten. Zitate ausschließlich mit bestehendem Verifier prüfen; PDF-Seitennummern oder Highlights nie als bestätigte Original-Byte-Offsets deklarieren. Unverifizierbare Fundstelle bleibt entsprechend gekennzeichnet. Ein einziger Verstoß stoppt den Versuch unabhängig vom Recallgewinn.

## 8. Vorabentscheidungen und dauerhafte Ergebnisse

**Entwicklungs-Go für einen vollständigen Such-/Rankingvorschlag:** de-3 mindestens 2/12 rel=2 und 2/5 Pflichtfakten @20, gegenüber SQLite-Baseline; bei de-1/de-4 keine Verluste bei rel=2, rel≥1 oder Pflichtfakten @20; sämtliche Sicherheits-/Integritätsgates und registrierten Ressourcenbudgets erfüllt. Der reine #73-BM25-Arm verfehlt dieses Gate bereits durch de-1-Regression und de-3 <2/12. Kanaldiagnosen dürfen Zwischenziele erfüllen, erhalten dadurch aber kein Produktiv-Go.

**Bestätigungs-Go:** mindestens zwölf neue, vor dem Lauf vollständig bewertete unabhängige Fragen (mindestens sechs DE- und sechs EN-Originalfragen; Übersetzungen zählen nicht zusätzlich). Ziel: mindestens +10 Prozentpunkte Makro-Recall rel=2 @20 und +10 Prozentpunkte Makro-Pflichtabdeckung gegenüber identischer SQLite-Baseline; keine einzelne Frage verliert mehr als 10 Prozentpunkte in einer Primärmetrik. Gepaarte 95%-Bootstrap-Intervalle über Originalfragen mit festem Seed und 10.000 Ziehungen berichten; liegt die Untergrenze einer Primärdifferenz nicht über null, ist der allgemeine Vorteil noch unentschieden. Keine Sicherheitsverletzung. Reicht die Anzahl vollständig bewertbarer Fragen nicht aus, keine Bestätigungsfreigabe; Entwicklungserfolg bleibt gesondert ausgewiesen.

**Stop:** ein identischer registrierter Versuch ohne Entwicklungs-Go; keine Nachoptimierung auf denselben Resultaten. Hash-/Profilabweichung, unvollständige Rohlisten/Modellantworten, Rechtefehler, Quellenverwechslung oder Budgetüberschreitung führen sofort zum technischen Abbruch. Ein technischer Abbruch widerlegt die Retrievalhypothese nicht, rechtfertigt aber ebenfalls keine Integration.

Jeder Folge-PR enthält vor Ausführung die Hypothese, Parameter, Budgets und Stopregel. Nach Ausführung: Git-Commit, Run-/Artefakt-ID, SHA256SUMS, exakte Eingabemanifeste, Rohkanalränge, Pool-Auswahl, Ergebnisreferenzen, Metriken und Negativbefunde. Kompakte Resultate bleiben in Git; große private Artefakte erhalten eine genehmigte dauerhafte Ablage mit Prüfsummen. Abgelaufene Actions-Artefakte sind kein reproduzierbares Archiv. Keine personenbezogenen/private Quelltexte in öffentliche Releases oder Reports kopieren.

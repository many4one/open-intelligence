# Phase E – Sanierungsoptionen und Entscheidung

## 1. Die drei Optionen

### Option 1: Bestehende Architektur gezielt reparieren

**Entwurf.** Chunks mit Struktur anreichern (Seite, Abschnitt, Caption, Frage/Antwort-Rolle),
Tabellen als Einheit mit Caption indexieren, Fragetexte und Kopfzeilen beim Ranking abwerten,
Anfragezerlegung oder Reranker vor der Top-20-Ausgabe, Kontextfenster um Nachbarsätze
erweitern.

| | |
| --- | --- |
| Auswirkungen | `documents/extract.py`, `chunking.py`, `index.py`, `service.py` ändern; Report-Pipeline unverändert |
| Erhalten / geändert / verworfen | alles erhalten; Chunking und Ranking geändert; nichts verworfen |
| Risiken | Die Experimente E1–E9a haben genau diesen Raum erkundet; kein Eingriff hat die Pflichtgruppen aller drei Fragen gleichzeitig verbessert. Die Einheit bleibt das Fenster; Klasse-B-Aussagen (Stichtag anderswo) und Zeitstandsvergleiche bleiben Zufall. Hohe Wahrscheinlichkeit, weitere Monate in Rangverschiebungen zu investieren |
| Ressourcen | 2–4 Wochen je Variante, kaum Modellkosten |
| Datensicherung | keine Datenänderung |
| Migration | keine |
| Abnahme | müsste auf v2 gemessen werden; Erwartung: must-Abdeckung unter 50 %, weil Kontextelemente fehlen |

### Option 2: Retrieval und Dokumentrepräsentation ersetzen, bewährte Komponenten behalten (Empfehlung)

**Entwurf** (Variante E aus Phase C):

1. **Seitenbewusste Extraktion** für PDF: Poppler-Seitentexte (Layout und Lesereihenfolge)
   mit Seitennummer und Zeichenoffsets je Seite, SHA-256 je Seitentext; Docling-native
   Tabellen als Ergänzung, nie als Ersatz. HTML/XML/Text bleiben bei `ai/document.py`
   (Byteoffsets).
2. **Dokumentauswahl** je Frage: Metadaten (Typ, Datum, Titel, Vorgang) plus Dokument-BM25,
   optional Dokument-Embedding; Ausgabe eine geordnete Dokumentliste mit Budget (Seiten,
   Zeichen, Kosten). Für kleine Bestände: alle Dokumente.
3. **Dokumentlektüre** durch das Modell je Dokument (oder Abschnitt bei sehr langen
   Dokumenten, mit protokollierter Teilung, nie stiller Kürzung): Ausgabe Aussagen mit
   Zitat, Seite, Sprecher, Stichtag, Zahlen, Vorbehalten, Fragenbezug.
4. **Deterministische Prüfung** je Aussage: Zitat auf der angegebenen Seite (exakt /
   normalisiert / falsche Seite / nicht gefunden); wo ein Textoriginal mit Byteoffsets
   existiert (DIP-Text), zusätzlich `ai/evidence.py`; Zahlen der Aussage in den Zitaten.
5. **Aussagenspeicher** (Erweiterung des Graphen oder eigene Tabelle): Aussage, Belege,
   Prüfstand, Beziehungen (ersetzt, widerspricht, wiederholt), Modell/Konfiguration/Prompt-
   Hash, Quellbeschränkungen.
6. **Antwortsynthese** aus geprüften Aussagen mit Aussagen-IDs; Freigabe blockweise mit den
   bestehenden Regeln (Zahlen, Namen, Zitate); Antwort zeigt je Aussage die drei Prüfstufen.
7. **Rückfragen** suchen in Aussagen und Zitaten; erst wenn der Speicher die Frage nicht
   deckt, werden weitere Dokumente gelesen.

| | |
| --- | --- |
| Auswirkungen | neues Paket `research/` (isoliert, eigene Schnittstellen); `documents/` bleibt für Volltextsuche und Dokumentauswahl; `reports/` wird später auf Aussagen umgestellt; `graph/` nimmt Aussagen auf |
| Erhalten | Originalspeicher, Scopes, Konnektoren, Provenienz, `ai/evidence.py`, `ai/model.py`, Report-Freigaberegeln, Graph, CLI-Konventionen, Experimentdisziplin |
| Geändert | Extraktion (Seitenpfad), Evaluation (v2), Report-Eingabe (Aussagen statt Passagen) |
| Verworfen | Fenster als Belegeinheit; Top-20-Passagen als Produktgrenze; Passagen-Recall als Hauptkennzahl; hierarchischer Regionen-Scorer (E8a) |
| Risiken | Modellkosten und Latenz je Dokument; Qualität lokaler Modelle bei 20–60k Token Kontext unbekannt; Aussagen sind Interpretationen (Gegenmassnahme: Status sichtbar, Zitatprüfung Pflicht, semantische Stützung getrennt); Prompt-Abhängigkeit (Gegenmassnahme: Prompt-Hash in Provenienz, Vergleich zweier Modelle) |
| Ressourcen | Schritt F1 (kleinster Pfad) 1–2 Wochen; Aussagenspeicher und Rückfragen 2–3 Wochen; Dokumentauswahl auf 45–200 Dokumente 1–2 Wochen; Modellkosten: Lesen aller acht Dokumente ≈ 0,20–0,70 USD je Lauf mit API-Modell |
| Datensicherung | Produktionsdaten unverändert; neue Daten in eigenem Speicher; Löschregeln (ADR-040/061) gelten: Aussagen hängen an Original-SHA und werden mit dem Original widerrufen |
| Migration | schrittweise: F1 als Experiment, dann `report` wahlweise mit Aussagenquelle, dann Umschalten der Standardquelle nach Abnahme |
| Abnahme | siehe Abschnitt 3 |

### Option 3: Recherchekern weitgehend neu entwickeln

**Entwurf.** Neues Kernsystem (Dokumentmodell, Aussagenmodell, Evaluations- und
Ausführungsrahmen), bestehende Komponenten nur als Bibliotheken.

| | |
| --- | --- |
| Risiken | Die brauchbaren Teile (Speicher, Provenienz, Verifier, Konnektoren, Freigabe) würden neu gebaut, obwohl sie nicht das Problem sind; Governance-ADRs (016, 035/036, 039, 040, 058–061) müssten neu eingehalten werden; Monate ohne messbare Recherchefähigkeit |
| Ressourcen | 3–6 Monate |
| Begründung dagegen | Phase C lokalisiert das Problem in `documents/` (Chunk, Index, Ranking) und in der Evaluation; der Rest ist tragfähig. Ein Neubau ist nicht durch Befunde gedeckt |

## 2. Entscheidung

**Option 2.** Begründung aus den Befunden, nicht aus Investitionen:

- Das Problem ist lokalisiert (Phase C): Einheit, Signal, Kontextbildung, Evaluation.
  Speicher, Provenienz, Verifier, Adapter und Freigabe sind brauchbar und ADR-konform.
- Die Alternative ist empirisch prüfbar: Phase B (B1/B2a gegen B2b/B2c) misst, ob die
  Lektüre ganzer Dokumente die Antworten besser macht. Die Umsetzung F1 ist zugleich der
  Runner für Phase B.
- Zur Frage der 20 Passagen: Das ist ein Produktausgabebudget, kein Arbeitsbudget. E9a zeigt,
  dass 15–17 richtig gewählte Passagen alle Goldstellen tragen; die Antwort braucht aber nicht
  17 Passagen, sondern 7–12 Aussagen mit je einem Beleg (must-Gruppen de-1: 7). Das interne
  Arbeitsbudget ist „alle relevanten Dokumente lesen“, die Ausgabe sind geprüfte Aussagen.

## 3. Messbare Abnahmekriterien für Option 2

Alle auf Qualitätsmodell v2, acht Dokumente, Fragen de-1/de-3/de-4 (Entwicklung) und H1–H5
(Holdout, einmalige Messung nach Einfrieren):

| Nr. | Kriterium | Schwelle |
| --- | --- | --- |
| K1 | must-Gruppen je Frage erfüllt (Ebene 2) | de-1/de-3/de-4: alle Gruppen; H1–H5: ≥ 80 % der Gruppen |
| K2 | falsche Aussagen und Überinterpretationen | 0 je Antwort (Pflicht); eine Antwort mit falscher Zahl ist nicht abnahmefähig |
| K3 | Zitatprüfung (Ebene 3, automatisch) | 100 % der in der Antwort verwendeten Belege exakt oder normalisiert auf der angegebenen Seite gefunden; nicht gefundene Belege führen zur Quarantäne der Aussage, nicht zur Veröffentlichung |
| K4 | Zahlen in der Antwort in zitierten Belegen | 100 % |
| K5 | semantische Stützung, Stichprobe ≥ 20 Belege je Lauf, menschlich geprüft | ≥ 95 % „stützt“ |
| K6 | Prüfpunkte Ebene 4 (Zeitstände, Widersprüche, Sprecherstatus, Beantwortbarkeitsgrenze) | alle erfüllt |
| K7 | Kosten je Frage bei acht Dokumenten (API-Referenzmodell) | ≤ 0,50 USD; protokolliert |
| K8 | Reproduzierbarkeit | zwei Läufe desselben Modells: gleiche must-Abdeckung; Abweichungen dokumentiert |
| K9 | Vergleich zur bisherigen Pipeline (B2b) | must-Abdeckung mindestens +2 Gruppen je Frage und keine Frage schlechter; andernfalls ist die Dokumentlektüre nicht der gesuchte Hebel |
| K10 | lokales Modell (später) | dieselbe Messung mit einem lokal betriebenen Modell; Abweichung zum Referenzmodell dokumentiert |

## 4. Unter welchen Bedingungen die bisherige Architektur endgültig aufgegeben wird

- Wenn Phase B zeigt, dass B1 oder B2a gegenüber B2b die must-Abdeckung um mindestens zwei
  Gruppen je Frage erhöht und dabei K2/K3 einhält: Das Fenster-Retrieval wird als
  Belegauswahl aufgegeben und bleibt nur Kandidatenquelle auf Dokumentebene.
- Wenn zusätzlich B2c (ganze Seiten bei gleichem Budget) B2b schlägt: Auch bei knappem Budget
  ist die Seite der Passage überlegen; das 3.000-Zeichen-Fenster entfällt vollständig.
- Wenn B1/B2a **nicht** besser sind als B2b: Das Problem liegt nicht in der Auswahl, sondern
  in Antworterzeugung oder Bewertung; dann wird Option 2 um diese Stufen korrigiert, bevor
  Retrieval angefasst wird.

## 5. Risiken der Umsetzung und Gegenmassnahmen

| Risiko | Gegenmassnahme |
| --- | --- |
| Externe Modellverarbeitung (ADR-039) | nur Originale, deren Quellbedingungen externe Verarbeitung erlauben (DIP: ja, amtliche Werke); `--allow-external` ausdrücklich; Anbieter, Modell, Prompt-Hash, gesendete Inhalte protokolliert |
| Aussagen werden als Tatsachen gelesen | Status je Aussage sichtbar (Zitat geprüft / Stützung nicht bewertet / Bestätigung nicht bewertet); Antworttext nennt den Sprecher |
| Lange Dokumente über Kontextgrenze | Teilung nach Seiten mit Überlappung, protokolliert; nie stille Kürzung; Lauf bricht ab, wenn ein Aufruf nicht passt |
| Kosten laufen davon | Budgetprüfung vor jedem Aufruf (`OI_MODEL_PRICES`), harte Obergrenze, Tokenjournal |
| Cum-Ex-Überanpassung | keine fachlichen Regeln im Code oder Prompt; Holdout-Fragen; Erweiterung auf Urteile und Lobbyregister als nächste Testfälle |
| Produktive Integration ohne Freigabe | neues Paket, eigener CLI-Befehl, Produktionsdaten unberührt; Umschalten nur nach Abnahme K1–K9 und ausdrücklicher Freigabe |

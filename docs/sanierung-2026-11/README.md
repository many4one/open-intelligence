# Neubewertung der Recherchearchitektur (November 2026)

Diagnosebericht zum Auftrag „Grundlegende Neubewertung und Sanierung der
Open-Intelligence-Recherchearchitektur“. Ausgangspunkt: Gold v1 (96 Stellen), Experimente
E1–E9a, Draft-PRs #81 (E7a), #82 (E7b), #83 (E8a), #84 (E9a), Release
`e8a-doc-search-dc8ccd004587`. Alle Eingaben wurden aus den SHA-256-gebundenen Releases
bezogen und geprüft; keine Modellaufrufe, keine Produktivänderung, keine Goldänderung.

| Teil | Inhalt |
| --- | --- |
| [A – Goldstandard v1](A-goldstandard-v1-pruefung.md) | Prüfung aller 96 Stellen gegen die PDFs; Klassifikation A/B/C/D ([Daten](../../eval/gold/v1-audit-2026-11/README.md)) |
| [B – Volltextversuch](B-volltextversuch.md) | registrierte Methode, Budgets, Blocker; Details in [`experiments/sanierung/phase-b/`](../../experiments/sanierung/phase-b/METHOD.md) |
| [C – Architektur-Audit](C-architektur-audit.md) | Weg Original → Antwort, Varianten A–E, OpenAleph |
| [D – Qualitätsmodell v2](D-qualitaetsmodell-v2.md) | vier Ebenen, Belegeinheit, Holdout, Migration ([Daten](../../eval/gold/v2-draft/README.md)) |
| [E – Sanierungsoptionen](E-sanierungsoptionen.md) | Optionen 1–3, Entscheidung, Abnahmekriterien, Abbruchbedingungen |
| [B – Vorbereitung v1.1](B-vorbereitung-v1.1.md) | Prüfung von #85/#86, Korrekturen, Status, Startanweisung, Kosten, lokale Modelle |
| [F1 – Umsetzung](F1-umsetzung.md) | kleinster Recherchepfad als isoliertes Paket `research/`, Befehl `answer`, Runner für Phase B (zweiter Draft-PR) |

## Antworten auf die zehn Fragen des Auftrags

**1. War der Goldstandard v1 fachlich sinnvoll oder hat er die Entwicklung fehlgeleitet?**
Beides. Die Provenienzdisziplin (wörtliche Zitate, PDF-Prüfung, Sprecherrollen,
Zahlensemantik, Owner-Adjudikation) ist wertvoll und wurde vollständig in den
Aussagenkatalog v2 übernommen (51/51 Faktkennungen abgebildet). Als Messinstrument hat v1
fehlgeleitet: 34 von 96 Stellen sind nackte Tabellenzellen (Klasse D), 22 nur mit Kontext
verständlich (B), 9 redundant (C); 62 Stellen stammen aus einem Dokument; alle
Relevanz-2-Einheiten von de-1 liegen auf zwölf Seiten, sieben davon auf einer. Die Kennzahl
„Stellen-Recall bei 20 Passagen“ hat neun Experimente auf Rangverschiebungen gelenkt, keines
hat eine Antwort bewertet. Wichtige Aussagen fehlen (Rückstellungssummen ca. 736 Mio. Euro
nach Land und Gruppe, Sektorverteilung 2025/26, Gegenmassnahmen, Aufbewahrungsfristen,
Widerspruch 54/55 Banken).

**2. Welche wesentlichen Aussagen enthalten die acht Dokumente?** 62 Aussagen mit 105 im
PDF geprüften Zitaten im [Aussagenkatalog](../../eval/gold/v2-draft/aussagenkatalog.jsonl).
Kern: Cum-Ex 380 Fälle / 3,8 Mrd. in Bearbeitung, 174 Fälle / 3,1 Mrd. zurückgefordert bzw.
abgelehnt (31.12.2023); Cum-Cum 253 Fälle / 7,3 Mrd. in Bearbeitung, 81 Fälle / 226,7 Mio.
zurückgefordert bzw. nicht angerechnet (31.12.2024; 2023: 240 / 6,7 Mrd. und 76 / 205 Mio.);
Zahlungseingänge werden vor rechtskräftigem Abschluss nicht erfasst; 55 bzw. 54 beteiligte
Banken mit drei verschiedenen Sektorverteilungen in drei Dokumenten; BaFin-Belastungssummen
4,62 Mrd. (2021, Banken) und 4,8 Mrd. (2025/26, drei Geschäftsbereiche, mit vier Vorbehalten:
keine fiskalische Bewertung, geleistet und potenziell, nicht nur Steuern, Doppelzählungen);
Rückstellungen ca. 736 Mio. (Banken, 21/915), 71 Mio. (Versicherer), 638 Mio. (BaFin 2025/26);
Regierung: Gesamtschaden nicht seriös abschätzbar, keine Belege für Schäden; keine Fälle nach
§ 36a EStG, Gutachten und Clearstream-Daten (75 % Rückgang) bestätigen Wirksamkeit;
Schätzungen 28,5 Mrd. (Spengel), 10–12 Mrd. (PUA), 38,5–40 Mrd., 36 Mrd. ausschliesslich als
Behauptungen von Fragestellern und Antragstellern; Warburg: Rückforderung April 2020, 2020
vollständig beglichen, 47 Mio. 2016 zunächst nicht gefordert (Pressezitat), 155 Mio. (BFH,
Behauptung im Antrag).

**3. Kann GPT-5.1 diese Aussagen direkt zuverlässig erfassen und belegen?** Nicht gemessen:
In dieser Sitzung gibt es keine Modellzugangsdaten, und ein Aufruf ausserhalb von Actions wäre
unkontrolliert. Der Versuch ist vollständig registriert (Methode, vier Bedingungen, Prompts,
Prüfsummen, Budget ≈ 4,50 USD, unabhängige Referenz vor dem Lauf) und startet nach Freigabe
von Endpunkt, Modell und Kosten durch den Projektinhaber. Die Hypothese des Prüfers steht in
[Phase B](B-volltextversuch.md), Abschnitt 3.

**4. Welche wichtigen Aussagen fehlen in den Antworten der bisherigen Pipeline?** Die
Pipeline hat nie eine am Gold gemessene Antwort erzeugt; messbar ist ihre Passagenausgabe
(E8a-A0, 20 Passagen). Für de-1 fehlen darin vollständig: die 4,8-Mrd.-Zahl mit Vorbehalten
(G19, G55–G58, Rang 116), die 2025/26-Umfrage (G46–G50, Rang 116–162), die Rückstellungen
nach Instituten (Rang 211 oder kein Kandidat), § 36a-Wirksamkeit (G22, G44, Rang 109 ff.),
die Verteilung nach Jahren (Rang 113). Für de-3 fehlen: „nicht seriös abschätzbar“ (G25/G26,
Rang 98), Definition und Einzelfallprüfung (Rang 98–138), alle Vorbehalte (Rang 100), drei der
vier Schätzungen. Für de-4 fehlen: die Zahlungseingangsgrenze (G5/G59/G60, Rang 93), Warburg
(Rang 25–202), die 3,1-Mrd.-Zahl (Rang 54). Stattdessen enthalten die ersten 20 Passagen für
de-1 neun Fragetext-, Kopfzeilen- oder URL-Fragmente.

**5. Wo liegt das Hauptproblem?** In der Kombination aus **Dokumentstruktur** (nicht
modelliert: Frage/Antwort, Caption, Stichtag, Kopfzeilen), **Chunking** (Fenster als Einheit),
**Ranking** (Frage-Wortlaut als BM25 über strukturlose Fenster belohnt Fragetexte) und
**Evaluation** (belohnt genau diese Einheit). Textextraktion ist sekundär (Text vollständig,
Struktur fehlt), Kontextbildung folgt aus dem Chunking, Antworterzeugung und Quellenprüfung
sind brauchbar.

**6. Welche Entscheidungen waren sinnvoll, welche aufgeben?** Sinnvoll: Originalspeicher mit
SHA-256 und Scopes, Konnektoren, byte-genaue Zitatprüfung, austauschbarer Modelladapter,
fail-closed-Freigabe im Report, Graph mit Assertions je Quelle, Experimentregistrierung vor
Messung. Aufgeben: 3.000-Zeichen-Fenster als Belegeinheit, Frage-Wortlaut-BM25 als
Belegauswahl, Top-20-Passagen als Produktgrenze, Passagenrecall als Hauptkennzahl,
Docling-Standardserialisierung als alleinige PDF-Quelle.

**7. Welche Architektur heute ohne Bindung an den Code?** Variante E ([Phase C](C-architektur-audit.md),
Abschnitt 3): Dokumentauswahl (Metadaten, Dokument-BM25) → Dokumentlektüre durch das Modell je
Dokument mit Seiten als Kontext → strukturierte Aussagen mit Zitat, Seite, Sprecher,
Stichtag, Vorbehalten → deterministische Zitatprüfung → Aussagenspeicher → Antwortsynthese
aus geprüften Aussagen mit sichtbarem Prüfstand → Rückfragen über Aussagen. Internes
Arbeitsbudget (gelesene Dokumente) getrennt von der Ausgabe (Belege).

**8. Was lässt sich wiederverwenden?** `data/original_store.py`, `data/scope.py`,
`acquisition/*`, `ai/evidence.py`, `ai/document.py`, `ai/model.py`, `ai/support.py`,
`reports/pipeline.py` (Freigabe- und Prüfregeln), `graph/store.py`, `documents/` für
Volltextsuche und Dokumentauswahl, Poppler-Pfad aus E7a/E7b, Experiment-Workflows,
Gold-v1-Daten als Rohstoff für v2.

**9. Konkrete Sanierung mit Etappen.** Siehe Plan unten.

**10. Wann die bisherige Architektur endgültig aufgeben?** Wenn Phase B zeigt, dass
Dokumentlektüre (B1/B2a) gegenüber der Passagenausgabe (B2b) mindestens zwei must-Gruppen je
Frage mehr erfüllt, ohne falsche Aussagen und mit vollständig geprüften Zitaten: Dann wird
Fenster-Retrieval als Belegauswahl aufgegeben. Schlägt zusätzlich B2c (ganze Seiten,
gleiches Budget) B2b, entfällt das Fenster vollständig. Sind B1/B2a nicht besser, liegt der
Engpass in Antworterzeugung oder Bewertung – dann dort ansetzen, nicht beim Retrieval.

## Empfehlung

**Option 2: Retrieval und Dokumentrepräsentation ersetzen, bewährte Komponenten behalten.**
Kein Neubau (das Problem ist lokalisiert), keine weitere Reparatur des Fenster-Retrievals
(neun Experimente ohne Durchbruch, strukturelle Grenze belegt).

## Priorisierter Sanierungsplan

| Etappe | Inhalt | Nachweis / Abnahme |
| --- | --- | --- |
| 0 | Dieser Diagnosebericht; Gold-v1-Audit; Aussagenkatalog v2 (Entwurf); Methode Phase B | Draft-PR, kein Merge; Owner-Adjudikation der v2-Labels |
| F1 | Kleinster Recherchepfad als isoliertes Paket `research/`: acht PDFs → Seitentexte → Dokumentlektüre → geprüfte Aussagen → drei Antworten mit Belegen; Runner für die vier Phase-B-Bedingungen; Tests mit Fake-Modell; Actions-Workflow mit Freigabe-Eingabe | zweiter Draft-PR; Workflow läuft erst nach Freigabe; Ergebnisse als Release |
| F2 | Phase B ausführen (GPT-5.1, drei Wiederholungen); B3-Bewertung mit Bewertungsbögen; Bericht | Entscheidung nach Abschnitt 4 von [Phase E](E-sanierungsoptionen.md) |
| F3 | Aussagenspeicher (Graph oder eigene Tabelle) mit Widerruf nach ADR-040; Rückfragen über Aussagen; `report` wahlweise mit Aussagenquelle | K1–K8 auf de-1/de-3/de-4 |
| F4 | Dokumentauswahl auf 45 und 201 Dokumente (Metadaten, Dokument-BM25); Ebene-1-Referenzliste; Holdout H1–H5 einmalig messen | K1 Holdout ≥ 80 %, K9 |
| F5 | Lokales Modell im Vergleich (gleicher Runner, gleiche Bewertung) | K10 |
| F6 | Übertragung auf Urteile (NeuRIS/RII) und Lobbyregister: neue Holdout-Fragen, keine fachlichen Regeln | Nachweis der Allgemeinheit |
| F7 | Produktive Umschaltung der Standardquelle für `report` nach ausdrücklicher Freigabe; v2 einfrieren (Manifest) | Owner-Freigabe |

Leitprinzip wie im Auftrag: Nicht länger die Suche nach Textstellen optimieren, sondern
zuerst nachweisen, dass aus den Originalen vollständige, richtige und überprüfbare
Forschungsantworten entstehen.

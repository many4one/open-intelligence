# Gesamtarchitektur – v0.1

## Logische Komponenten

Die folgenden Grenzen beschreiben Verantwortlichkeiten, keine Festlegung auf getrennte Dienste oder Deployment-Einheiten.

| Komponente | Verantwortung | Beispiel EU Funding |
| --- | --- | --- |
| Source Ingestion | Quellen erfassen, Originalfassungen und Importmetadaten sichern | Förderrichtlinie, FAQ, Programmseite, Unternehmensdokument |
| Transformation und Fragmentierung | Abgeleitete Darstellungen und adressierbare Fundstellen erzeugen | OCR eines Scans, Absatz- und Tabellenfragmente |
| Knowledge Extraction | Entities, Claims, Relationships und Events als Herkunft tragende Kandidaten erzeugen | Frist, Förderquote, antragsberechtigter Unternehmenstyp |
| Core Information Model | Identität, Versionen, Belegbeziehungen und getrennte Informationsebenen verwalten | Zwei widersprüchliche Fristangaben behalten |
| Pack Execution | Schemas, Regeln, Analyseziele und Discovery eines bestimmten Packs anwenden | Unternehmens- und Projektprofil mit Bedingungen abgleichen |
| Interpretation und Outputs | Empfehlungen und später Entwürfe mit Begründung und offenen Punkten erzeugen | Belegte Empfehlung mit fehlendem Größenklassennachweis |
| Human Review | Kandidaten, Identitätszuordnung und Schlussfolgerungen nachvollziehbar prüfen | Fachperson prüft Auslegung eines Ausschlusskriteriums |
| Evaluation | Reproduzierbare Prüfungen und differenzierte Qualitätsberichte erstellen | Extraktions- und Matching-Benchmark |
| Registry / Hub | Packs und Evaluationen auffindbar, versionierbar und vergleichbar machen | Konkurrierende Förderpacks nebeneinander anzeigen |

## Informationsfluss

```mermaid
flowchart TD
    S[Source / Document: Originalfassung] --> T[Abgeleitete Darstellung]
    T --> F[Fragment mit Originalfundstelle]
    F --> K[Extrahiertes Wissen: Entity, Claim, Relationship, Event]
    F --> E[Evidence: Belegbeziehung]
    E --> K
    P[Intelligence Pack: Schema, Regeln, Ziele] --> K
    K --> I[Interpretation: Abgleich und Empfehlung]
    P --> I
    I --> O[Nachvollziehbarer Output / später Antragsentwurf]
    H[Human Review] --> K
    H --> I
    EV[Evaluation] -. prüft .-> K
    EV -. prüft .-> I
```

Die Kette `Source/Document → Fragment → Entity → Claim → Evidence` beschreibt das fachliche Kernmodell, keine starre Ausführungsreihenfolge. Evidence verbindet Claims mit Fundstellen; eine Entity muss nicht vor jedem Claim endgültig aufgelöst sein. Relationships und Events ergänzen das Modell.

## Repräsentativer Ablauf

1. Eine Programmrichtlinie wird als konkrete Originalfassung importiert. Eine neue Veröffentlichung erzeugt eine neue Fassung.
2. Transformation und Fragmentierung bewahren den Bezug zu Seite, Absatz oder Tabellenzelle.
3. Das Pack extrahiert Bedingungen als Claims über das Förderprogramm und erzeugt Evidence mit passender Fundstelle.
4. Unternehmens- und Projektangaben werden mit eigener Herkunft erfasst. Selbstangaben sind keine unabhängig bestätigten Tatsachen.
5. Regeln prüfen Bedingungen. Fehlende Angaben erzeugen ein unbekanntes Ergebnis; Widersprüche werden sichtbar.
6. Die Interpretation erstellt eine Empfehlung einschließlich Voraussetzungen, Ausschlussgründen und benötigter Klärungen.
7. Review und Evaluation prüfen die Ergebnisse. Spätere Entwürfe übernehmen nur nachvollziehbare Aussagen und kennzeichnen Lücken.

## Ausführung und Grenzen

Jeder Analyselauf referenziert die verwendeten Quellfassungen, Pack-Version, Komponenten, Parameter und Regelstände. Austauschbare Adapter kapseln Import, Extraktion und KI-Aufrufe. Ein Komponentenwechsel verlangt erneute Evaluation der betroffenen Aufgaben.

Quellinhalte und Pack-Inhalte sind Eingaben, keine privilegierten Systemanweisungen. Ein Dokument darf keine Werkzeuge, Berechtigungen oder externen Aktionen autorisieren. Schreibende oder externe Aktionen müssen von der Analyse getrennt und ausdrücklich legitimiert sein. Private Inhalte dürfen nicht allein durch Veröffentlichung eines Packs oder Evaluationsberichts öffentlich werden.

Ein fehlerhafter Import oder eine gescheiterte Extraktion wird als solcher dokumentiert; er darf nicht als fehlende Förderbedingung interpretiert werden. Wiederholte Läufe erzeugen nachvollziehbare Resultate statt stiller Überschreibungen.

## Offene Fragen

- **OPEN QUESTION:** Welche Ausführungs-, Isolations- und Berechtigungsmodelle gelten für Pack-Komponenten?
- **OPEN QUESTION:** Wie werden wiederholte Importe, laufende Aktualisierungen und abhängige Neuberechnungen koordiniert?
- **OPEN QUESTION:** Welche technischen Speicher-, Such- und Laufzeitarchitekturen erfüllen die fachlichen Anforderungen?

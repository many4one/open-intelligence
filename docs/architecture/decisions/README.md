# Architecture Decision Records – Grundlage v0.1

Dieser Ordner ist die Grundlage für spätere Architecture Decision Records (ADRs). Der Architekturentwurf v0.1 trifft noch keine Entscheidungen über Datenbanken, Programmiersprachen, Frameworks, Vector Stores, Graph-Datenbanken oder LLM-Anbieter.

## Vorgehen

Eine offene Frage wird erst durch eine nachvollziehbar dokumentierte Entscheidung geschlossen. Ein ADR beschreibt Kontext, Anforderungen, Alternativen, Entscheidung und Konsequenzen. Technische Auswahl soll durch den Entwicklungsworkflow, fachliche Anforderungen und passende Evaluation begründet werden.

Vorgeschlagene Konvention: `NNNN-kurzer-titel.md`, fortlaufend nummeriert. Ein akzeptiertes ADR wird bei späterem Richtungswechsel durch ein neues ADR abgelöst; der historische Entscheidungsgrund bleibt erhalten. Der zugehörige Architekturtext und seine `OPEN QUESTION` werden anschließend aktualisiert.

## Vorlage für spätere ADRs

```markdown
# NNNN – Titel

Status: Proposed | Accepted | Rejected | Superseded
Datum: YYYY-MM-DD
Verantwortliche / Beteiligte:
Bezug: Architekturfrage, Aufgabe oder frühere ADRs

## Kontext und Problem

## Anforderungen und Entscheidungskriterien

## Betrachtete Alternativen

## Entscheidung und Begründung

## Konsequenzen und Grenzen

## Validierung / Evaluation

## Ablösung und weiter offene Fragen
```

## Erste mögliche Entscheidungsthemen

- **OPEN QUESTION:** Formalisierung des Core-Schemas und der Provenance-Locators.
- **OPEN QUESTION:** Pack-Format, Versionierung und Kompatibilitätsvertrag.
- **OPEN QUESTION:** Evaluation-Protokoll und Geltungsumfang von Verifikationsaussagen.
- **OPEN QUESTION:** Ausführungsisolation und Berechtigungen für Pack-Komponenten.
- **OPEN QUESTION:** Technische Umsetzung nach Prüfung dieser fachlichen Anforderungen.

Es existieren in v0.1 noch keine akzeptierten ADRs. Die Auflistung priorisiert keine Technologie und ist keine vorweggenommene Entscheidung.

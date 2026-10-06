# Intelligence Packs – v0.1

## Rolle und konzeptioneller Inhalt

Ein Intelligence Pack ist ein versioniertes Fachwissen- und Analysepaket für eine definierte Aufgabe. Es verwendet den domain-neutralen Core und verändert dessen Bedeutung nicht stillschweigend.

| Bestandteil | Zweck | EU Funding Beispiel |
| --- | --- | --- |
| Metadaten | Identität, Version, Herkunft, Lizenz, Maintainer und Geltungsbereich | Bestimmte Arten von EU-Förderprogrammen |
| Schema | Bekannte Entity-, Claim-, Relationship- und Event-Typen | Programm, Antragsteller, Frist, Ausschlussbedingung |
| Extraktionsvorgaben | Gesuchte Informationen, Kontext und Beleganforderungen | Förderquote mit Bezugsgröße und Ausnahme |
| Regeln | Fachliche Prüfungen und nachvollziehbare Schlussfolgerungen | Bedingungen mit Unternehmens- und Projektmerkmalen abgleichen |
| Analyseziele und Outputs | Aufgaben, Ergebnisstruktur und Grenzen | Begründete Empfehlung, später Antragsentwurf |
| Discovery-Vorgaben | Umgang mit bisher unbekannten Strukturen | Neuer Typ einer Förderbedingung als Vorschlag |
| Evaluation-Verweise | Benchmarks, Reports, Reviews und bekannte Schwächen | Tests zu Ausnahmen und widersprüchlichen Fristen |
| Kompatibilität und Anforderungen | Benötigte Core-Fähigkeiten und Komponenten | Verarbeitung von Tabellen und datierten Fassungen |

Das ist ein fachlicher Vertrag, noch kein Paketformat oder ausführbares Manifest.

## Schema-guided Discovery

Bekannte Strukturen geben Extraktion und Analyse Orientierung. Das System darf darüber hinaus neue Entity-Typen, Claim-Typen, Beziehungen und Muster vorschlagen. Solche Kandidaten tragen Herkunft, Unsicherheit und einen eigenen Vorschlagsstatus.

Ein unbekanntes Kriterium „grenzüberschreitendes Konsortium erforderlich“ darf nicht verworfen werden, weil das aktuelle Schema es nicht kennt. Es wird als belegter Strukturvorschlag erfasst. Vor Aufnahme in das Schema prüfen Maintainer oder Fachpersonen Bedeutung, Kompatibilität und Evaluation. Discovery ändert weder automatisch veröffentlichte Packs noch bestehende Benchmarks.

## Beispielworkflow

Das EU Funding Pack extrahiert Bedingungen aus Programmfassungen und trennt deklarierte Unternehmensdaten von belegten Programminformationen. Regeln liefern je Bedingung einen Status und eine Begründung. Eine Ranking-Interpretation kann Programme priorisieren, muss aber Annahmen und fehlende Informationen zeigen.

Ein späterer Antragsentwurf referenziert die Herkunft seiner Aussagen. Fehlende Unternehmensfakten bleiben offene Angaben; ein LLM darf sie nicht ergänzen, als wären sie bekannt. Die Übergabe oder Einreichung eines Antrags ist ein separater, ausdrücklich autorisierter Vorgang.

## Versionierung, Forks und Austauschbarkeit

Veröffentlichte Versionen bleiben referenzierbar. Änderungen an Schemas, Regeln, Prompts oder verwendeten Analysekomponenten müssen nachvollziehbar sein. Ein Evaluationsergebnis gilt für die tatsächlich geprüfte Version und Ausführungskonfiguration, nicht automatisch für spätere Versionen.

Forks referenzieren ihren Ursprung und dürfen andere Auslegungen oder Ziele verfolgen. Zwei Förderpacks können etwa unterschiedliche Priorisierungsregeln verwenden. Vergleich erfolgt anhand gemeinsamen Aufgaben- und Benchmarkumfangs, nicht anhand einer pauschalen Bestenliste. Explizite Schema-Mappings und Kompatibilitätsangaben ermöglichen Zusammenarbeit, ohne Unterschiede zu verbergen.

Packs und Evaluation gehören zusammen. Ein noch nicht evaluiertes Pack bleibt zugänglich, trägt aber `UNVERIFIED`. Eine mitgelieferte Testsammlung oder eine Selbstaussage des Maintainers allein ist keine unabhängige Verifikation.

## Offene Fragen

- **OPEN QUESTION:** Welches Pack-Format, Versionsschema und welche Kompatibilitätsregeln werden verbindlich?
- **OPEN QUESTION:** Welche Arten deklarativer oder ausführbarer Regeln sind erlaubt und wie werden sie isoliert?
- **OPEN QUESTION:** Wie werden Pack-Abhängigkeiten, Schema-Konflikte und kombinierte Analysen aufgelöst?
- **OPEN QUESTION:** Welche Lizenzanforderungen gelten für frei nutzbare öffentliche Community Packs?

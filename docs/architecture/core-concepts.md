# Core Concepts – v0.1

## Informationsebenen

| Ebene | Inhalt | Grenze |
| --- | --- | --- |
| Quelle | Importierte Originalfassung und beschreibende Herkunft | Unverändert; keine nachträgliche Korrektur des Originals |
| Extrahiertes Wissen | Strukturierte Aussagen darüber, was Quellen enthalten | Kann unvollständig, falsch extrahiert oder widersprüchlich sein |
| Interpretation | Auslegung, Hypothese, Bewertung, Empfehlung oder Entwurf | Muss Eingaben, Regeln, Annahmen und Unsicherheit zeigen |

Das Modell unterscheidet die Aussage „Die Richtlinie nennt 50 %“ von „Dieses Projekt sollte sich bewerben“. Eine Belegstelle für eine Quote belegt nicht automatisch die Empfehlung.

## Kernobjekte

| Konzept | Bedeutung | Beispiel EU Funding |
| --- | --- | --- |
| Source | Ursprung und Erfassungskontext eines Informationsangebots | Offizielles Programmportal oder privater Upload |
| Document | Konkrete importierte Originalfassung eines Inhalts | Richtlinie in der Fassung vom Importzeitpunkt |
| Fragment | Adressierbarer Ausschnitt mit Bezug auf die Originalfassung | Absatz zu förderfähigen Antragstellern |
| Entity | Referenzierbares Objekt mit Typ aus einem Schema | Programm, Unternehmen, Projekt |
| Claim | Einzelne Aussage mit Subjekt, Prädikat und Wert oder Objekt | Programm X richtet sich an Unternehmen einer bestimmten Größenklasse |
| Evidence | Beziehung zwischen einem Claim und einer konkreten Fundstelle, einschließlich Belegrolle | Absatz unterstützt den Claim; FAQ widerspricht einer anderen Frist |
| Relationship | Typisierte Verbindung zwischen Entities, als belegbare Aussage | Organisation verwaltet Programm X |
| Event | Zeitlich eingeordnetes Geschehen mit Beteiligten | Förderaufruf öffnet, Frist wird verlängert |

Relationships und Events benötigen dieselben Herkunfts- und Beleganforderungen wie andere extrahierte Aussagen. Die Pfeilkette des Kernmodells ist keine Behauptung, dass jede Quelle eine Entity oder jeder Claim einen bestätigten Beleg besitzt.

## Aussagen, Kontext und Identität

Ein Claim benötigt genug Kontext, um nicht irreführend zu werden: Quellfassung, fachliche Gültigkeit, zeitlicher Bezug, Einschränkungen und Extraktionsherkunft. Quantitative Angaben bewahren Einheit und Bezugsgröße. „Bis zu 50 % der förderfähigen Kosten“ darf nicht auf „50 % der Projektkosten“ reduziert werden.

Identitätsauflösung ist eine überprüfbare Zuordnung. Gleiche Namen sind kein ausreichender Identitätsbeweis. Zusammenführungen und spätere Trennungen müssen nachvollziehbar bleiben; frühere Fundstellen und Aussagen dürfen dabei nicht verloren gehen.

Für Förderbedingungen unterscheidet die Interpretation mindestens **erfüllt**, **nicht erfüllt** und **unbekannt**. Widersprüchliche Quellen sind zusätzlich kenntlich zu machen. Abwesenheit eines Claims bedeutet keine negative Aussage. Zahlen zur Modellkonfidenz sind von fachlicher Unsicherheit und Belegqualität zu unterscheiden.

Der Core speichert keine festen Förderbegriffe als universelles Schema. Das EU Funding Pack definiert etwa `FundingProgramme`, `Applicant`, `eligible_cost` und `deadline`; andere Packs dürfen andere Vokabulare verwenden. Schema-Mappings müssen explizit sein, wenn Packs Wissen austauschen.

## Interpretationen und Revisionen

Interpretationen sind eigenständige, versionierbare Ergebnisse mit Referenzen auf Claims, Evidence, Regeln und Annahmen. Eine Review-Entscheidung ergänzt den Verlauf. Sie macht weder eine Quellbehauptung automatisch wahr noch verändert sie die Raw Source.

Ein aktualisiertes Dokument kann einen bisherigen Claim ablösen oder einschränken. Historische Ergebnisse bleiben unter ihrem damaligen Wissensstand nachvollziehbar. Fachliche Gültigkeitszeit und Erfassungszeit sind unterschiedliche Informationen.

## Offene Fragen

- **OPEN QUESTION:** Wie werden Source-Identität, Document-Versionen und stabile Fragmentadressen formal spezifiziert?
- **OPEN QUESTION:** Welche minimale Claim-Struktur bildet Negation, Bedingungen, Modalität und mehrsprachige Aussagen ab?
- **OPEN QUESTION:** Wie werden Relationships und Events formal mit Claims verbunden, ohne widersprüchliche Doppelrepräsentationen zu erzeugen?
- **OPEN QUESTION:** Welche Schema-Kompatibilitäts- und Identitätsregeln braucht der Core packübergreifend?

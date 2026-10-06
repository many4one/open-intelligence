# Vision – v0.1

## Ziel

Open Intelligence soll eine domain-neutrale Open-Source-Plattform für evidenzbasierte Analyse heterogener Informationsquellen werden. Sie unterstützt die Untersuchung öffentlicher Daten und privater Dokumente, das Erkennen von Zusammenhängen und die Entwicklung nachvollziehbarer Handlungsvorschläge.

Die Plattform macht sichtbar, **welche Quelle was behauptet**, welche Informationen daraus extrahiert wurden und welche Interpretation zu einem Ergebnis geführt hat. Ein plausibel klingender Text allein ist kein verlässliches Analyseergebnis.

## Leitprinzipien

- **Evidence First:** Ergebnisse sollen bis zu einer konkreten Fundstelle in einer bestimmten Originalfassung zurückverfolgbar sein. Fehlende Belege werden sichtbar, nicht durch generierte Aussagen ersetzt.
- **Getrennte Ebenen:** Quellen, extrahiertes Wissen und Interpretation bleiben unterscheidbar.
- **Unveränderte Raw Sources:** Importierte Originalfassungen werden nicht überschrieben. Bereinigung, OCR und andere Transformationen erzeugen abgeleitete Artefakte.
- **Austauschbare KI:** LLMs und andere Analysekomponenten unterstützen Extraktion und Interpretation. Sie sind keine Wahrheitsquelle und keine automatische Verifikationsinstanz.
- **Domain-neutraler Core:** Der Core verwaltet allgemeine Informationsobjekte, Herkunft, Ausführung und Evaluation. Fachbegriffe und fachliche Regeln kommen aus Intelligence Packs.
- **Schema-guided Discovery:** Packs geben bekannte Strukturen und Ziele vor; neue Entities, Claim-Typen und Muster können als prüfbare Vorschläge entstehen.
- **Offene Vielfalt:** Packs können versioniert, geforkt, verbessert und verglichen werden. Konkurrierende Packs für dieselbe Aufgabe sind erwünscht.
- **No intelligence without evaluation:** Qualitätsaussagen müssen auf nachvollziehbare Evaluationen verweisen. Nicht evaluierte Packs dürfen veröffentlicht werden, tragen aber `UNVERIFIED`.

## Durchgehendes Beispiel

Ein EU Funding Intelligence Pack importiert Förderprogramme und zugehörige Dokumente. Es extrahiert belegbare Förderbedingungen, etwa Zielgruppen, Fristen, förderfähige Kosten und Ausschlusskriterien. Diese Informationen werden mit Unternehmensmerkmalen und Projektzielen abgeglichen.

Eine Empfehlung zeigt erfüllte, nicht erfüllte und unbekannte Bedingungen, die verwendeten Quellen und fachlichen Regeln. Eine hohe Übereinstimmung bedeutet noch keine rechtlich verbindliche Förderfähigkeit oder Bewilligungswahrscheinlichkeit. Später können Antragsentwürfe entstehen, deren Aussagen ebenfalls auf Quellen oder ausdrücklich bestätigte Angaben zurückgeführt werden.

## Umfang von v0.1

Dieser Entwurf definiert das konzeptionelle Modell, Verantwortlichkeiten und Qualitätsanforderungen. Er enthält weder Anwendungscode noch technische Produktauswahl. Ein Community Registry / Open Intelligence Hub ist ein langfristiges Ziel; seine Betriebsform wird nicht vorausgesetzt.

Öffentliche Community Packs sollen frei nutzbar sein. Private Packs und kommerzielle Dienste sind mögliche spätere Geschäftsmodelle. Zugriffs- und Herkunftsgrenzen müssen berücksichtigt werden, ohne heute deren technische oder kommerzielle Umsetzung festzulegen.

## Offene Fragen

- **OPEN QUESTION:** Welche erste Nutzergruppe und welcher eng begrenzte Förderworkflow dienen als Pilot?
- **OPEN QUESTION:** Welches offene Lizenzmodell sichert die freie Nutzung von Packs und Evaluationen bei unterschiedlichen Rechten an Quelldaten?
- **OPEN QUESTION:** Welche Aufgaben benötigen zwingend fachliche Freigabe, insbesondere vor extern verwendeten Antragsentwürfen?

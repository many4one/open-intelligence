# Evaluation System – v0.1

## No intelligence without evaluation

Evaluation ist Bestandteil des Pack-Lebenszyklus. Sie macht Qualität und Grenzen für eine konkrete Aufgabe überprüfbar. Packs ohne Evaluation dürfen existieren, müssen jedoch als `UNVERIFIED` erkennbar sein. Evaluation garantiert keine allgemeine Wahrheit und keinen Erfolg in jedem realen Einsatz.

## Vier ergänzende Perspektiven

| Perspektive | Beitrag | Grenzen |
| --- | --- | --- |
| Reproduzierbare Benchmarks | Vergleichbare Aufgaben, erwartete Ergebnisse und messbare Fehler | Abdeckung, Datenalter und mögliche Testkontamination |
| Human / Expert Review | Prüfung fachlicher Auslegung, Belegqualität und schwieriger Fälle | Aufwand, Uneinigkeit und Interessenkonflikte |
| Community Ratings | Rückmeldungen zu Nutzbarkeit und Erfahrungen | Manipulation, Auswahlverzerrung; kein Verifikationsbeweis |
| Reale Outcome-Metriken | Wirkung im tatsächlichen Einsatz, soweit sinnvoll messbar | Zeitverzug, externe Einflussfaktoren und fehlende Vergleichsgruppen |

Keine Perspektive ersetzt die anderen. Ein Rating ist keine Benchmark-Messung; eine Förderung nach Antragstellung beweist nicht allein die Qualität des Packs.

## Benchmark- und Berichtskonzept

Ein Benchmark besitzt eine eigene versionierte Identität, Aufgabenbeschreibung, Datenherkunft und Nutzungsrechte, Referenzantworten mit Begründungen, Bewertungskriterien und ein dokumentiertes Ausführungsprotokoll. Testdaten und Entwicklungsdaten sollen unterscheidbar sein; bekannte Exposition wird berichtet.

Ein Evaluation Run referenziert Pack-Version, Benchmark-Version, konkrete Quellfassungen, Komponentenstände, Konfiguration und Laufzeitpunkt. Ein Report hält Ergebnisse, Fehler, ausgelassene Fälle, Abbruchgründe und Reproduzierbarkeitsgrenzen fest. Fehlgeschlagene oder nicht ausgeführte Tests dürfen nicht als bestanden erscheinen.

Vergleiche setzen gleiche Aufgaben, Eingaben, Metrikdefinitionen und dokumentierte Ausführungsbedingungen voraus. Unterschiedliche Benchmarks oder fachliche Geltungsbereiche dürfen nicht in eine scheinbar vergleichbare Gesamtpunktzahl umgedeutet werden.

## EU Funding: erste Prüfbereiche

- **Extraktion:** Werden Fristen, Quoten, Bezugsgrößen und Ausnahmen vollständig und korrekt erfasst?
- **Evidence:** Unterstützt die konkrete Fundstelle den Claim tatsächlich? Ist die Originalfassung erreichbar?
- **Matching:** Werden erfüllte, ausgeschlossene und unbekannte Voraussetzungen korrekt unterschieden?
- **Konflikte und Aktualität:** Werden abweichende Fristen und überholte Fassungen erkannt?
- **Empfehlung:** Folgt die Begründung aus den geprüften Bedingungen, ohne eine Bewilligung zu behaupten?
- **Spätere Entwürfe:** Sind Tatsachen belegbar und fehlende Angaben sichtbar statt erfunden?

Geeignete Messungen können Extraktionspräzision und -vollständigkeit, Fundstellenkorrektheit, Fehlentscheidungen bei Ausschlusskriterien und den angemessenen Umgang mit Ungewissheit umfassen. Kosten oder Laufzeit sind ergänzende Betriebsmetriken, keine Belege fachlicher Richtigkeit. Konkrete Schwellenwerte sind noch offen.

## Verifikation und Boards

Ein Evaluation Board kann eine Verifikationsaussage zu einer bestimmten Pack-Version, Konfiguration, Aufgabe und Benchmark-Version veröffentlichen. Sie enthält Prüferidentität, Verfahren, Ergebnisse, Gültigkeitsumfang, Datum, Interessenkonflikte und bekannte Grenzen. Andere Boards dürfen zu anderen Bewertungen kommen.

Boards besitzen kein zentrales Veröffentlichungsmonopol. Veröffentlichung, evaluierter Status und Verifikationsaussage sind getrennte Informationen. Eine überprüfte Version verifiziert weder ihre Forks noch alle künftigen Versionen. Community Ratings werden separat angezeigt. Die genaue Status-Taxonomie jenseits von `UNVERIFIED` bleibt offen.

## Fehler werden Testfälle

1. Ein Fehlerbericht referenziert Pack-Version, Eingaben, erwartetes und beobachtetes Verhalten sowie Belege.
2. Triage prüft Reproduzierbarkeit, fachliche Berechtigung, Datenschutz und Rechte an den Daten.
3. Nach Review entsteht bei Eignung ein bereinigter oder synthetischer Testfall mit fachlich begründeter Referenzantwort.
4. Eine neue Benchmark-Version enthält den Fall; frühere Berichte behalten ihre ursprünglichen Referenzen.
5. Ein korrigiertes Pack wird neu evaluiert. Verbesserungen und mögliche Regressionen werden vergleichbar berichtet.

Beispiel: Eine Fußnote mit einer Ausnahme von der Förderquote wurde übersehen. Nach fachlicher Prüfung wird ein Test zur Ausnahmebehandlung aufgenommen. Der Originalfehler wird nicht durch rückwirkende Änderung alter Testergebnisse verborgen.

## Offene Fragen

- **OPEN QUESTION:** Welche Mindestabdeckung, Fehlerschwereklassen und Schwellenwerte rechtfertigen welche Qualitätsaussagen?
- **OPEN QUESTION:** Wie werden Boards legitimiert, Konflikte offengelegt und strittige Referenzantworten behandelt?
- **OPEN QUESTION:** Wie werden Ratings gegen Missbrauch geschützt und unabhängig von Verifikation angezeigt?
- **OPEN QUESTION:** Welche Outcome-Metriken sind datenschutzgerecht und kausal sinnvoll interpretierbar?

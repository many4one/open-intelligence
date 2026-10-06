# Provenance und Evidence – v0.1

## Belegkette

Ein Ergebnis muss nach Möglichkeit folgende Kette offenlegen:

**Output → Interpretation und angewandte Regeln → Claims → Evidence → Fragment → konkrete Document-Fassung → Source.**

Zusätzliche Eingaben wie Unternehmens-Selbstangaben und Annahmen bleiben ausdrücklich erkennbar. Ohne vollständige Belegkette kann ein Ergebnis als Vorschlag existieren, darf aber nicht als vollständig belegt dargestellt werden.

Provenance beschreibt, woher ein Objekt stammt und wie es entstanden ist. Evidence beschreibt, wie eine konkrete Fundstelle eine bestimmte Aussage unterstützt, widerlegt oder einordnet. Eine korrekte Herkunft allein beweist weder die Wahrheit der Quelle noch die Richtigkeit der Interpretation.

## Fachliche Mindestanforderungen

| Objekt | Erforderliche nachvollziehbare Angaben |
| --- | --- |
| Originalfassung | Herkunft, Erfassungszeit, bekannte Veröffentlichungs-/Gültigkeitsangaben, Integritätsnachweis und Zugriffsbedingungen |
| Abgeleitetes Artefakt | Eingangsreferenz, Transformation, Komponentenstand, Parameter und bekannte Verluste |
| Fragment | Document-Fassung, positionsbezogener Locator und nachvollziehbarer Bezug zum Original |
| Claim / Evidence | Aussage, Fundstelle, Belegrolle, Extraktionslauf, Kontext und Review-Verlauf |
| Interpretation / Output | Eingangsobjekte, Pack-Version, Regeln, Komponenten, Annahmen und Ergebnisstatus |

Ein Locator kann beispielsweise PDF-Seite und Bereich, HTML-Abschnitt, Tabellenzelle oder Medienzeitspanne bezeichnen. Er muss eine bestimmte Fassung adressieren; eine veränderliche URL allein genügt nicht. Ein Integritätsnachweis erkennt Veränderungen, garantiert aber keine Authentizität oder Wahrheit.

OCR, Übersetzung und Normalisierung sind abgeleitete Inhalte. Wenn die Zuordnung zur Originalstelle unsicher ist, wird dies kenntlich gemacht. Extraktionsfehler werden durch neue Versionen oder Korrekturen am abgeleiteten Wissen behandelt, nicht durch Bearbeitung der Originalfassung.

## Beispiel: Förderempfehlung

Die Empfehlung „Programm X ist vorbehaltlich der Größenklassenprüfung geeignet“ verweist auf:

- Den Claim zur Zielgruppe und den Originalabsatz, der ihn unterstützt.
- Den Claim zu förderfähigen Aktivitäten und die entsprechende Tabelle.
- Die Projektziele aus einem privaten Dokument mit eigener Herkunft.
- Die Matching-Regel der konkreten Pack-Version.
- Die ungeklärte Unternehmensgröße und dadurch noch unbekannte Erfüllung dieser Bedingung.

Eine spätere FAQ mit abweichender Frist erzeugt einen weiteren Claim und eine sichtbare Konfliktprüfung. Sie ersetzt nicht stillschweigend die frühere Richtlinie. Die fachliche Rangordnung der Quellen ist eine Pack-Regel, die belegt und evaluiert werden muss.

## Reproduktion, Zugang und Grenzen

Ein Lauf hält Eingaben, Versionen, Konfiguration und tatsächlich verwendete Komponenten fest. Soweit erlaubt, werden für Wiederholung benötigte Artefakte erhalten. Bei nicht deterministischen Komponenten wird zwischen exakt wiederholbarem Lauf und vergleichbarer Evaluation unterschieden; identischer generierter Text wird nicht versprochen.

Öffentliche Reports können Belegreferenzen oder bereinigte Beispiele enthalten, ohne private Quellen offenzulegen. Fehlende Zugriffsrechte müssen sichtbar bleiben: Eine referenzierte, aber für den Leser gesperrte Quelle ist nicht unabhängig überprüfbar. Löschung oder Aufbewahrungsbeschränkungen können die Reproduzierbarkeit begrenzen und sind im Bericht auszuweisen. Unveränderlichkeit bedeutet nicht unbegrenzte Aufbewahrung.

## Offene Fragen

- **OPEN QUESTION:** Welche Locator-, Integritäts- und Austauschformate sind verbindlich?
- **OPEN QUESTION:** Wie werden Löschpflichten, Quellrechte und historische Belegketten miteinander vereinbart?
- **OPEN QUESTION:** Wie kann ein öffentliches Ergebnis mit privaten Belegen sinnvoll überprüft werden?
- **OPEN QUESTION:** Welche Reproduzierbarkeitsstufen gelten für nicht deterministische Analysen?

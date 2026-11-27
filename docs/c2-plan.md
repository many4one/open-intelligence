# C2: Gemeinsame Bibliothek, Sammlungen, lokale KI-Vorschläge

Stand: 27.11.2026. C1 ist abgeschlossen ([c1-plan.md](c1-plan.md)). Die Aufteilung von C2 in vier Schritte und
ihre Reihenfolge hat der Eigentümer am 27.11.2026 angenommen. Jeder Schritt ist ein eigener PR mit
unabhängiger Codeprüfung. **C2.1 ist abgeschlossen** (#182, gemergt am 27.11.2026 nach mehreren unabhängigen
Codeprüfungen; ADR-076 angenommen). C2.2 ist nicht begonnen und braucht eine gesonderte Freigabe.

## Grundsätze für alle Schritte

- Die gemeinsame Bibliothek ist ein gewöhnlicher privater Arbeitsbereich.
- **Drei getrennte Autorisierungsvorgänge**, keiner schließt einen anderen ein: Recherchefreigabe (C1.4, eine
  Person darf lesen), Teilung (C2.1, ein Bereich darf eine Aussage verwenden), Veröffentlichung (Schritt F).
- Regeln stehen in den Fachmodulen; Kommandozeile und Redaktion sind Adapter.
- Bestehende Schutzstufen, Berechtigungsprüfungen, Löschsperren, Fallpartitionen und Integritätsregeln bleiben.
- Keine externe KI, keine neuen Serverkomponenten, kein PostgreSQL, kein neues Framework.

## Schritte

| # | Inhalt | Abnahme |
| --- | --- | --- |
| C2.1 | **Wissensübernahme in die gemeinsame Bibliothek** (umgesetzt und abgeschlossen, #182; [ADR-076](architecture/decisions/0076-sharing-single-claims-between-workspaces.md)): eine verwendbare Aussage in genau einem Belegstand mit einem Zielbereich teilen, mit Zweck; widerrufen; im Zielbereich als Live-Sicht lesen | geteilte Aussage erscheint im Zielbereich mit Belegstand und Zitat, ohne Kopie; nicht verwendbare Aussage wird abgelehnt; nichts anderes des Quellbereichs ist erreichbar; Widerruf, geänderter Belegstand, Sperre oder Löschung des Originals wirken beim nächsten Lesen; strengste Schutzstufe geht mit |
| C2.2 | **Arbeiten mit geteilten Aussagen:** eigene Einordnungen und Artikelpassagen im Zielbereich stützen sich auf eine geteilte Aussage (Verweis über die `uid` der Teilung); endet die Teilung, sind sie als betroffen markiert und nicht verwendbar | Passage mit geteilter Aussage ist nur freigebbar, solange die Teilung gilt; nach Widerruf als betroffen gemeldet; kein Text der Aussage bleibt im Zielbereich zurück, den die Regeln nicht erlauben |
| C2.3 | **Sammlungen (Dossier, Buch):** geordnete Artikel mit eigener Version und Freigabe | dieselbe Passagenprüfung wie für Artikel; Sperrung und Löschung wirken in die Sammlung |
| C2.4 | **Lokale KI-Vorschläge**, gemeinsam mit R7: Aussagenvorschläge mit geprüftem Zitat, nie bestätigt; Wortlaut automatisch geprüft, Inhalt durch die Person (Grundsatz 8) | manuelle Abnahme an echten Dokumenten nach AGENTS.md; Schutzstufe `keine_externe_ki` gilt auch für Geteiltes |

## C2.1 im Einzelnen

**Teilen** (`KnowledgeStore.share`, im Quellbereich):
- genau eine Aussage, ihr aktueller Belegstand, ein Zielbereich, ein Zweck, wer und wann;
- nur für eine jetzt verwendbare Aussage (belegt, entschieden, nicht ersetzt, Text nicht verborgen);
- mehrere Aussagen in einem Vorgang sind möglich, jede mit eigenem Eintrag, alle oder keine; nie ein ganzer
  Bereich;
- beide Bereiche brauchen eine Schutzstufe; aus einem strengeren in einen weniger strengen Bereich nur mit
  der ausdrücklichen Entscheidung, dass die strengere Stufe mitgeht;
- gespeichert wird nur die Teilung (Tabelle `shares`, Wissensspeicher Schema 8), kein Inhalt.

**Widerrufen** (`revoke_share`): mit Grund, einmal, für immer vermerkt.

**Lesen im Zielbereich** (`knowledge.shared.received`, Seite „Geteiltes Wissen“):
- jede Teilung an diesen Bereich mit ihrem Stand: gültig, widerrufen, im Quellbereich geändert, derzeit nicht
  verwendbar; Inhalt nur bei „gültig“;
- geprüft wird bei jedem Lesen: Teilung, Belegstand, Verwendbarkeit im Quellbereich, Schutzstufen beider
  Bereiche, Sperren des Zielbereichs;
- erst der Inhalt, zuletzt die Prüfungen, danach wird nichts mehr gelesen: Der Quellbereich wird ein zweites
  Mal gefragt (Teilung, Belegstand, Verwendbarkeit, Sperren dort und im öffentlichen Bereich) und muss
  dasselbe liefern; dann werden die Teilungen an diesen Bereich erneut gelesen und mit dem Eintrag verglichen,
  unter dem der Inhalt gelesen wurde. Was dann nicht mehr geteilt, nicht mehr verwendbar oder neu gesperrt
  ist, steht nicht in der Antwort.

## Grenzen von C2.1

- **Nur ansehen.** Im Zielbereich kann mit einer geteilten Aussage noch nichts gebaut werden (C2.2). Die Sicht
  gibt dafür die `uid` der Teilung, der Aussage und des Belegstands.
- **Personennamen sind nicht authentifiziert** (wie in C1.4): Wer auf dem Speicher ein Kommando oder eine
  Redaktion mit einem Namen starten kann, teilt und liest als diese Person.
- **Der Zielbereich wird mit seinem Namen eingegeben.** Die Redaktion bietet keine Liste der anderen
  Arbeitsbereiche an. Ob ein Name existiert, erfährt, wer zu teilen versucht.
- **Eine widerrufene Teilung bleibt im Zielbereich sichtbar,** mit Zweck und Namen des Quellbereichs, ohne
  Inhalt und ohne den Widerrufsgrund.
- **Sperrt oder löscht der Quellbereich ein Original,** bekommt die Aussage dort einen neuen Belegstand; die
  Teilung zeigt dann „geändert“ statt „nicht verwendbar“. In beiden Fällen gibt es keinen Inhalt.
- **Ist der Quellbereich nicht lesbar** (beschädigt, entfernt, Speicher hinter seinem Schema), ist das
  Geteilte nicht verfügbar; ist auch die Teilung nicht lesbar, wird sie nicht aufgeführt.
- **Belege werden als Zitat mit Fundstelle gezeigt,** ohne den umgebenden Text der Textfassung und ohne
  Adresse zum Original.
- **Jede Teilung wird je Lesen zweimal im Quellbereich geprüft** (lesen, dann bestätigen); das kostet Zeit,
  die mit der Zahl der Teilungen wächst.
- **Zeitliche Grenze der Prüfung** (genau in ADR-076, „The time limit of the check“): Die Schlussprüfungen
  sind drei Lesungen in fester Reihenfolge (Quellbereich erneut, Teilungen erneut, Sperren des Zielbereichs
  und beide Schutzstufen erneut), kein einzelner Augenblick, weil sie verschiedene Speicher ohne gemeinsame
  Transaktion lesen. Was vor Beginn der Schlussprüfungen endete, steht nie in der Antwort. Was nach der
  Lesung kommt, die es sehen würde, wirkt beim nächsten Lesen. Eine schon angezeigte Seite wird nicht
  zurückgeholt.
- **Schutzstufen beim Teilen:** Sie werden unmittelbar vor dem Eintrag erneut gelesen, während beide
  Bereichsmanifeste gegen eine Änderung der Stufe gesperrt sind (die vorhandene Sperre von `set_protection`).
  Die ausdrückliche Entscheidung zur Mitnahme gilt damit für die Stufen, unter denen die Teilung gespeichert
  wird. Dabei kann im Zielbereich die leere Sperrdatei des Manifests entstehen; Inhalt wird dort nicht
  gespeichert.
- **Teilen prüft unter der Schreibsperre der Wissensdatenbank** des Quellbereichs alles erneut. Was außerhalb
  dieser Datenbank liegt (Quellregeln, Sperren des öffentlichen Bereichs), wird dort noch einmal gelesen, kann
  sich aber unmittelbar danach ändern; das fängt jedes Lesen im Zielbereich ab.
- **Kein Protokoll der Lesezugriffe** auf Geteiltes; vermerkt sind Teilung und Widerruf.
- **Jedes Lesen öffnet die Wissensspeicher aller Arbeitsbereiche** des Speichers, um Teilungen an diesen
  Bereich zu finden (nur die Tabelle `shares`). Für die heutige Zahl von Bereichen reicht das.
- **Die Bestandsdatenprüfung #180** (nicht kanonische Kennungen in `links`) ist keine Abhängigkeit: Eine
  Teilung verweist auf Aussage und Belegstand über deren Zeilennummer und `uid`, nicht über `links`.
- Die Abnahme lief mit Testdaten; dazu ein Offline-Durchlauf über die Kommandozeile und ein Browser-Smoke-Test
  mit einem echten Dokument (BGH-Entscheidung `KORE600092017`), nicht mit mehreren.

## Für Schritt D festgehalten (jetzt keine Infrastruktur)

Aus den Prüfungen von C1.4 und C2.1, als Untersuchungsaufträge für Schritt D ([plan.md](plan.md)):

- **Gemeinsame konsistente Sicherheitsprüfung über mehrere Speicher.** Heute lesen die Schlussprüfungen
  einer bereichsübergreifenden Antwort nacheinander Speicher ohne gemeinsame Transaktion (Wissensdatenbank
  und Originalspeicher des Quellbereichs, Sperren des öffentlichen Bereichs, Teilungen und Freigaben,
  Manifeste). Die verbleibende zeitliche Grenze steht in ADR-076. Zu untersuchen: ob ein Serverspeicher
  Prüfung und Ausgabe unter einem konsistenten Stand zusammenfassen kann.
- **Skalierung der bereichsübergreifenden Leseoperationen.** Heute öffnet jedes Lesen von Geteiltem die
  Wissensspeicher aller Arbeitsbereiche und fragt jeden Quellbereich je gültiger Teilung zweimal; die
  Rechercheansicht liest je Aussagensuche den Fingerabdruck über ganze Tabellen. Für die heutige Zahl von
  Bereichen reicht das. Zu untersuchen: Kosten bei vielen Bereichen und Teilungen, ohne die Prüfung bei jedem
  Lesen aufzugeben.

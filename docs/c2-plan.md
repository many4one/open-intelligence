# C2: Gemeinsame Bibliothek, Sammlungen, lokale KI-Vorschläge

Stand: 28.11.2026 (der aktuelle Projektstand steht in [plan.md](plan.md)). C1 ist abgeschlossen ([c1-plan.md](c1-plan.md)). Die Aufteilung von C2 in vier Schritte und
ihre Reihenfolge hat der Eigentümer am 27.11.2026 angenommen. Jeder Schritt ist ein eigener PR mit
unabhängiger Codeprüfung. **C2.1 ist abgeschlossen** (#182, gemergt am 27.11.2026 nach mehreren unabhängigen
Codeprüfungen; ADR-076 angenommen). **C2.2 ist abgeschlossen** (#183, gemergt am
28.11.2026 nach mehreren unabhängigen Codeprüfungen; ADR-077 angenommen). **C2.3 ist abgeschlossen** (#184, gemergt am
28.11.2026 nach drei unabhängigen Codeprüfungen; ADR-078 angenommen). C2.4 ist nicht begonnen und braucht
eine gesonderte Freigabe. **Vor C2.4** steht nach Vorgabe des Eigentümers vom 28.11.2026 ein übergreifender
Architektur- und Codeaudit des Gesamtsystems (Sicherheit, Konsistenz, Datenbankabfragen, Skalierbarkeit,
Codequalität, technische Schulden); bis dahin werden keine zusätzlichen Funktionen umgesetzt.
Der Audit liegt vor ([Bericht](audits/architecture-audit-after-c2-3.md)). C2.4 bleibt gesperrt, bis die
Korrekturschritte K0 bis K3a umgesetzt und abgenommen sind ([Korrekturplan](audits/korrekturplan-vor-c2-4.md),
angenommen am 28.11.2026). K0 bis K3a sind abgeschlossen und abgenommen (Stand in [plan.md](plan.md)).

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
| C2.2 | **Arbeiten mit geteilten Aussagen** (umgesetzt und abgeschlossen, #183; [ADR-077](architecture/decisions/0077-working-with-shared-claims.md)): eigene Einordnungen und Artikelpassagen im Zielbereich stützen sich auf eine geteilte Aussage (Verweis über die `uid` der Teilung); endet die Teilung, sind sie als betroffen markiert und nicht verwendbar | Passage mit geteilter Aussage ist nur freigebbar, solange die Teilung gilt; nach Widerruf als betroffen gemeldet; kein Text der Aussage bleibt im Zielbereich zurück, den die Regeln nicht erlauben |
| C2.3 | **Sammlungen (Dossier, Buch)** (umgesetzt und abgeschlossen, #184; [ADR-078](architecture/decisions/0078-collections-of-article-versions.md)): geordnete Artikelfassungen mit eigener Fassung und Freigabe | dieselbe Passagenprüfung wie für Artikel; Sperrung und Löschung wirken in die Sammlung |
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

- **Nur ansehen** (Stand C2.1; das Arbeiten mit Geteiltem ist C2.2, unten). Die Sicht gibt dafür die `uid`
  der Teilung, der Aussage und des Belegstands.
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

## C2.2 im Einzelnen

Entscheidungen des Eigentümers (27.11.2026): kein automatisch übernommener fremder Wortlaut; beide
Anwendungsfälle (Artikelpassagen, eigene Einordnungen) in zwei getrennten Commits; ADR-077, angenommen am 28.11.2026.

**Eine Quelle der Verwendbarkeit.** Ob eine Teilung hier jetzt verwendet werden darf, beantwortet allein die
Live-Sicht aus C2.1 (`knowledge.shared.standing`, dieselbe Lesung wie „Geteiltes Wissen“). Es gibt keine
zweite Regel und keinen Zwischenspeicher; gespeichert sind nur Verweise.

**Artikelpassage auf einer Teilung** (`Articles`):
- Die Passage ist selbst geschrieben und nennt die Teilung mit `[[G:<uid der Teilung>]]`; gespeichert wird
  der Verweis (`passages.shares`, Wissensspeicher Schema 9), nichts vom Inhalt.
- Ein Text, der den Wortlaut der geteilten Aussage oder eines ihrer Zitate wiederholt, wird nicht gespeichert.
- Die Passagenprüfung bindet an genau diese Teilung und ihren Belegstand (`uid`). Endet die Teilung, ist die
  Prüfung verfallen, die Passage als betroffen gemeldet (`share_unusable`), die Freigabe gilt nicht mehr.

**Eigene Einordnung auf Grundlage einer Teilung** (`KnowledgeStore.add_basis`, `end_basis`, `bases`):
- Eine Aussage des Bereichs nennt eine Teilung als Grundlage (Tabelle `claim_bases`, Schema 10), mit dem
  Belegstand, der geteilt wurde. Die Grundlage ist eine Abhängigkeit, **kein Beleg**: Zitat, Prüfvermerk und
  Belegstand der Aussage bleiben, wie sie sind; ohne eigenen Beleg ist sie weiter nicht verwendbar.
- Solange eine Grundlage nicht verwendbar ist, ist die Aussage nicht verwendbar: nicht in Passagen, nicht in
  Exporten, nicht zum Weiterteilen, nicht im Aussagenindex.
- Eine Grundlage wird nur beendet (wer, wann, warum), nie geändert oder gelöscht; sie bleibt als Vermerk
  stehen, worauf die Aussage beruhte. **Das Beenden gibt nichts frei:** Die Aussage ist danach nicht
  verwendbar (Stand „Grundlage beendet, Entscheidung offen“).
- **Entscheidung einer Person** (`release_from_bases`, `knowledge basis release CLAIM --reason`, Aussageseite):
  „Die Aussage gilt ohne ihre frühere Grundlage.“ Sie ist nur zulässig, wenn (1) eine beendete Grundlage
  ohne Entscheidung vorliegt und die Aussage nicht gesperrt ist, (2) die Aussage für sich verwendbar ist
  (eigener, geprüfter Beleg; Bestätigung einer Person für den jetzigen Belegstand oder technisch geprüfter
  Wortlaut; nicht ersetzt; Text nicht verborgen), (3) ihr Text den Wortlaut der Teilung nicht wiederholt,
  soweit die Teilung noch lesbar ist, (4) eine Begründung angegeben ist. Vermerkt werden wer, wann, warum und
  die `uid` des Belegstands, als eigene Zeile (`basis_releases`), die nie geändert oder gelöscht wird.
- **Die Entscheidung gilt für genau den Belegstand, für den sie getroffen wurde.** Bekommt die Aussage einen
  anderen Belegstand, zählt sie nicht mehr: Die Aussage ist nicht verwendbar, bis eine Person für den neuen
  Belegstand neu entscheidet. Frühere Entscheidungen bleiben vermerkt.
- **Korrigierte Aussagen** (`supersedes`): Eine korrigierte Fassung erhält die Grundlagen ihrer Vorgänger
  über die ganze Korrekturkette als eigene Zeilen. Eine nicht beendete Grundlage muss auch für sie gelten,
  eine beendete bleibt beendet. Eine Entscheidung für einen Vorgänger wird nie übernommen; die Korrektur
  braucht eigenen Beleg, eigene Bestätigung und eigene Entscheidung. Ihr Text wird gegen den Wortlaut der
  Teilungen der Vorgänger verglichen. Die geerbte Schutzstufe geht mit.
- Die Entscheidung holt nichts zurück: Passagenprüfungen und Freigaben aus der Zeit der Grundlage sind
  verfallen, Exporte bleiben betroffen, die Schutzstufe der Teilung bleibt an der Aussage. **Eine Stufe,
  die einmal galt, bleibt:** Sie wird beim Nennen vermerkt und von keiner späteren Lesung unterschritten.
  Beim Beenden wird die strengste aus Vermerk und jetziger Stufe festgehalten, wenn die Teilung dann in
  ihrem Belegstand lesbar ist; ist sie es nicht (widerrufen, geändert, unlesbar), gilt die strengste Stufe.
  Ohne Vermerk gilt die strengste, bei jeder Lesung (solange die Grundlage gilt, beim Beenden, bei der
  Übernahme in eine Korrektur); die heutige Stufe tritt nie an ihre Stelle. Über eine Korrekturkette gilt
  die strengste Stufe, die irgendein Vorgänger vermerkt hat. Beim Weiterteilen wird die geerbte Stufe unter der Schreibsperre erneut
  gelesen; ist sie inzwischen strenger, wird nicht geteilt. Eine noch nicht beendete Grundlage
  muss weiter gelten. Auch wer nach dem Beenden eine andere Teilung nennt, braucht die Entscheidung.
- **Wortlautsperre über die eigene Aussage:** Ein Artikeltext, der eine Aussage zitiert, die auf einer
  Teilung beruht oder beruhte, darf deren Wortlaut und Zitate nicht wiederholen (Weg Teilung → eigene
  Aussage → Passage), auf jedem Schreibweg.

**Die Kette** Teilung → eigene Aussage → Passage → Artikel → Freigabe und Export wird bei jeder Verwendung
durchlaufen: Artikelvorprüfung (`problems`), Freigabe (`set_status`), Exportvorprüfung, Export, Liste der
Exporte (`exports`, „betroffen“ mit den Passagen), Weiterteilen (`share`). „Geteiltes Wissen“ zeigt je
Teilung, was im Bereich von ihr abhängt.

**Was eine Teilung beendet:** Widerruf, anderer Belegstand, Sperre oder Löschung der Aussage oder eines
Originals, entzogene oder nicht prüfbare Quellenerlaubnis, fehlende Schutzstufe, unlesbare oder
widersprüchliche Teilungsdaten. Immer: keine Freigabe, keine Ausgabe.

**Erneutes Teilen** gibt eine neue Teilung mit neuer `uid`. Nichts wird umgebunden oder wieder freigegeben;
eine Person schreibt den neuen Verweis und prüft neu.

**Schutzstufe.** Für eine Aussage mit Grundlage, eine Passage, eine Artikelfassung und jeden Weg hinaus gilt
die strengste Stufe aus dem eigenen Bereich und den beteiligten Teilungen, auch über Zwischenobjekte: Ein
externer Modellvorschlag zu einer Passage wird abgelehnt, wenn die Fassung über eine zitierte Teilung oder
die Grundlage einer zitierten Aussage `keine_externe_ki` erbt; beim Weiterteilen geht die geerbte Stufe mit.

**Export.** Er enthält die Worte der Autorin und je Teilung den Hinweis, dass sie zitiert ist, ihre `uid`
und die `uid` des Belegstands, nicht Wortlaut oder Zitat der geteilten Aussage.

**Bedienung.** Kommandozeile: `knowledge shared` (nennt die Marke), `knowledge basis add|list|end|release`,
`knowledge show` (Stand der Grundlage). Redaktion: „Geteiltes Wissen“ (Marke, Abhängiges, „Betroffen“),
Aussageseite („Grundlage: geteilte Aussagen“), Artikelseite (Probleme).

**Migration.** Schema 8 → 9 ergänzt `passages.shares` (Vorgabe `[]`), 9 → 10 legt `claim_bases` an, 10 → 11
ergänzt dort die vermerkte Schutzstufe (`level`), 11 → 12 legt die Tabelle der Entscheidungen
(`basis_releases`) an; eine Entscheidung aus einem Zwischenstand dieses PR (Spalten `released_*`) wird
einmal unverändert übernommen. Alle
Schritte laufen in der Transaktion von `sqlite_schema.upgrade`, sind wiederholbar und ändern keine
Bestandszeile und keine `uid` (Tests mit Inhalts- und UID-Prüfsummen je Tabelle; früher gemachte
Passagenprüfungen gelten weiter).

## Grenzen und verbleibende Risiken von C2.2

- **Zeitliche Grenzen** (genau in ADR-077, „Time“; ADR-076 gilt weiter): Freigabe und Export fragen die
  Teilungen unmittelbar vor dem Schreiben erneut, unter der Schreibsperre der eigenen Wissensdatenbank; die
  Freigabe liest dort auch die Verwendbarkeit der zitierten Aussagen und die Voraussetzungen jeder
  Passagenprüfung erneut (auch beendete, hinzugefügte oder ersetzte Grundlagen), der Export vergleicht die
  Grundlagen mit dem Stand der Vorprüfung. Änderungen in der eigenen Datenbank sind nach dieser Lesung nicht
  mehr möglich. Eine
  Teilung, die zwischen dieser letzten Lesung und dem Abschluss endet, wirkt erst beim nächsten Lesen; die
  Freigabe gilt dann nicht mehr, der Export ist betroffen. Ohne gemeinsame Transaktion über mehrere Speicher
  ist das nicht zu schließen (Schritt D).
- **Der Stand einer Aussage mit Grundlage** fragt die Live-Sicht nach den übrigen Teilen des Stands; es ist
  keine einzelne Lesung.
- **Historische Exportdateien** bleiben, wo sie hingegeben wurden. Der Export ist im Bereich als betroffen
  erkennbar; zurückgerufen wird nichts.
- **Wortlautvergleich ist wörtlich:** ohne Groß-/Kleinschreibung und Leerraum, ab 20 Zeichen. Eine nahe
  Umschreibung oder ein kürzeres Zitat erkennt er nicht; dafür steht die Person, die schreibt und prüft.
  Geprüft wird beim Speichern einer Passage und beim Nennen einer Grundlage gegen die dann zitierten
  Teilungen, nicht gegen jede Teilung an den Bereich.
- **Der Zweck einer Teilung wird nicht mit dem Zweck der Artikelfreigabe verglichen.** Beide sind vermerkt;
  ob der eine den anderen deckt, entscheidet eine Person.
- **Die eigene Formulierung bleibt** als Fassung gespeichert, auch nach dem Ende der Teilung. Was eine
  Person aus der geteilten Aussage in eigenen Worten festgehalten hat, wird nicht gelöscht; eine eigene
  Löschpflicht setzt die Sperrung oder Löschung der Passage oder Aussage um, wie bisher.
- **Der Export nennt Teilung und Belegstand, nicht den Beleg.** Wer den Export liest, kann die Stelle im
  Original nicht selbst nachschlagen.
- **Kosten.** Jede Verwendung von etwas, das auf einer Teilung beruht (Stand einer Aussage, Artikelprobleme,
  Exportliste, Aussagenindex), liest andere Arbeitsbereiche, je Teilung zweimal (C2.1). Bei Ketten von
  Teilungen wächst das mit der Länge der Kette.
- **Strengste Stufe im Zweifel:** Wird eine Grundlage beendet, nachdem die Teilung widerrufen oder unlesbar
  wurde, trägt die Aussage dauerhaft `keine_externe_ki`, auch wenn nie eine strengere Stufe galt. Das ist
  gewollt (fail closed) und lässt sich nicht zurücknehmen.
- **Eine Korrektur aus der Zeit vor dieser Regel** ohne eigene Grundlagenzeilen ist nicht verwendbar, bis
  eine Person die Grundlage für sie nennt oder entscheidet; das System legt die Zeilen nicht nachträglich
  von sich aus an.
- **Die Entscheidung „gilt ohne die frühere Grundlage“ ist ein Urteil einer Person.** Das System prüft die
  vier Bedingungen, nicht, ob die Aussage inhaltlich ohne die geteilte Aussage trägt. Der Name der Person
  ist nicht authentifiziert; eine zweite Person wird nicht verlangt (Schritt E).
- **Wortlautvergleich nach dem Ende einer Teilung:** Eine widerrufene oder nicht lesbare Teilung kann nicht
  mehr verglichen werden; die Sperre greift dann nur noch über den Vergleich beim Nennen der Grundlage und
  beim Speichern der Passagen zuvor.
- **Ein Kreis von Teilungen** (A stützt sich auf B, B auf A) ist keine Grundlage: beide Aussagen sind nicht
  verwendbar, bis eine Grundlage beendet und über die Aussage entschieden ist. Das System verhindert das Anlegen nicht, es erkennt den Kreis
  beim Lesen.
- **Externe Modellverarbeitung** wird dort geprüft, wo das System heute Text an ein Modell gibt oder einen
  Modelllauf zu einer Passage annimmt (`Articles.propose`). Neue Ausgabewege müssen `Articles.protection`
  bzw. `status()["basis_protection"]` fragen; das erzwingt kein gemeinsamer Punkt.
- **Personennamen sind nicht authentifiziert** (wie C1.4, C2.1).
- Die Abnahme lief mit Testdaten und mit einem echten Dokument (BGH-Entscheidung `KORE600092017`, dazu ein
  echter Auszug des Verzeichnisses von rechtsprechung-im-internet.de) über die Kommandozeile, als Test in der
  Suite (`tests/test_shared_use_real_document.py`), nicht mit mehreren echten Dokumenten.

## C2.3 im Einzelnen

Verbindliche Präzisierungen des Eigentümers (28.11.2026): Ein Buch ist zunächst eine geordnete Sammlung
unveränderlicher Artikelfassungen; neue Artikelfassungen ändern nichts von selbst; die Freigabe bindet an
Fassung, Reihenfolge, SHA-256 aller Teile und einen Zweck; eine Sammlung hat nie mehr Rechte als ihre Teile;
Betroffenheit wird bei jedem Lesen ermittelt; ein Export entsteht ganz oder gar nicht; keine Freigabelogik in
den Adaptern.

**Sammlung** (`knowledge/collections.py`, Klasse `Collections`; Wissensspeicher Schema 13):
- Arten `dossier` und `buch`. Eine Fassung ist eine geordnete Liste von Verweisen auf Artikelfassungen
  desselben Bereichs (Artikel, Fassungsnummer, SHA-256). Kein Artikeltext wird kopiert.
- Jede Änderung an Titel, Teilen oder Reihenfolge ist eine neue Fassung mit eigener SHA-256. Nichts wird
  geändert oder gelöscht (Trigger).
- Ein Artikel steht höchstens einmal in einer Sammlung, aber in beliebig vielen Sammlungen.
- Eigene Buchbestandteile (Vorwort, mehrstufige Gliederung, Anhänge) kommen später.

**Keine zweite Regel.** Ob ein Teil freigegeben ist, hinausgegeben oder verarbeitet werden darf, beantworten
`Articles` (`approval`, `problems`, `protection`) und `Exporter` (`preflight`, Schlussprüfung, Betroffenheit
eines Exports) für genau die genannte Artikelfassung. Teilungen, Grundlagen, Quellenerlaubnisse, Sperren,
Löschungen und Schutzstufen wirken darüber in die Sammlung, ohne eigenen Code.

**Spätere Artikelfassungen** ändern keine Sammlung und beenden keine Freigabe. Die Sammlung zeigt, dass es
eine spätere Fassung gibt; sie aufzunehmen ist eine neue Fassung der Sammlung mit neuer Freigabe.

**Freigabe** (`approve`): für die neueste Fassung und einen Zweck; nur wenn jeder Teil für denselben Zweck
freigegeben ist und seine Freigabe jetzt gilt. Gebunden an die SHA-256 der Fassung (Art, Titel, Teile in
ihrer Reihenfolge mit ihrer SHA-256) und den Zweck. `withdraw` zieht eine Fassung zurück.

**Betroffenheit** wird bei jedem Lesen ermittelt: `problems`, `approval`, `preflight`, `exports` (je Teil mit
Position, Gründen und betroffenen Passagen).

**Export** (`export`): nach der vollständigen Exportvorprüfung jedes Teils; ein Hindernis, und nichts wird
geschrieben. Jeder Teil als eigene Seite in der Reihenfolge der Sammlung, ein Verzeichnis, ein Manifest mit
den Prüfsummen aller Teile und Dateien. In der Transaktion, die den Export vermerkt, werden Status der
Sammlung, jeder Teil und die Schlussprüfung jedes Teils erneut gelesen.

**Schutzstufe** (`protection`): die strengste der Teile; darf von einem Teil nichts hinaus, dann von der
Sammlung nichts. Jeder Export (auch der eines einzelnen Artikels) vermerkt je Artikelfassung die Stufe, unter
der er hinausging; bei jedem Ansehen wird sie mit der jetzt geltenden verglichen. Eine strengere Stufe (des
eigenen Bereichs, einer zitierten Teilung oder Grundlage) oder gar keine Stufe kennzeichnet den Export als
betroffen. Die Stufe im Manifest wird in der Transaktion, die den Export vermerkt, erneut gelesen; ist sie
inzwischen eine andere, wird nichts exportiert.

**Fassungsbindung der Bedienung.** Speichern, Freigeben und Zurückziehen können die Fassung nennen, die die
Person gesehen hat, und werden dann abgelehnt, wenn die Sammlung inzwischen bei einer anderen steht. In der
Redaktion ist das verbindlich (jedes Formular trägt die Fassung seiner Seite). Auf der Kommandozeile ist es
ausdrücklich: mit `--basis-version N` gebunden, ohne die Option gilt die dann neueste Fassung, wie bei den
Artikelkommandos. Die Seite einer Sammlung liest
alles für die zuerst gelesene Fassung. Die Übersicht unterscheidet den vermerkten Status von einer Freigabe,
die jetzt gilt.

**Bedienung.** Kommandozeile: `knowledge collection create|save|list|show|problems|approval|approve|withdraw|
preflight|release|exports`. Redaktion: „Sammlungen“ (Liste, Seite der Sammlung mit Teilen, Freigabe, Export
und Zustand der Exporte).

**Migration.** Schema 12 → 13 legt vier Tabellen an (`collections`, `collection_versions`,
`collection_events`, `collection_exports`), in der Transaktion von `sqlite_schema.upgrade`, wiederholbar,
ohne eine Bestandszeile oder `uid` zu ändern (Test mit Prüfsummen je Tabelle).

## Grenzen und verbleibende Risiken von C2.3

- **Zeitliche Grenzen** (ADR-078, „Time“; ADR-076 und ADR-077 gelten weiter): Freigabe und Export lesen
  unmittelbar vor dem Schreiben, unter der Schreibsperre der Wissensdatenbank, die Sammlung und jeden Teil
  erneut. Eine Teilung in einem anderen Bereich, die danach endet, wirkt erst beim nächsten Lesen. Die Teile
  werden nacheinander gegen getrennte Speicher geprüft, ohne gemeinsame Transaktion (Schritt D).
- **Kosten.** Freigabe, Exportvorprüfung und die Liste der Exporte kosten die Summe der Prüfungen aller Teile;
  die Seite einer Sammlung prüft alle Teile und alle Exporte bei jedem Aufruf. Der Export einer Sammlung läuft
  in der Redaktion im Aufruf selbst, nicht als Hintergrundauftrag wie beim Artikel.
- **Historische Exportdateien** sind nicht rückrufbar; im Bereich sind sie als betroffen erkennbar.
- **Exporte aus der Zeit vor C2.3 vermerken keine eigene Schutzstufe.** Für sie wird nur die mit den zitierten
  Teilungen vermerkte Stufe verglichen; eine spätere Verschärfung der Stufe des eigenen Bereichs kennzeichnet
  sie nicht. Eine fehlende Stufe kennzeichnet jeden Export.
- **Die Übersicht der Sammlungen** prüft für jede freigegebene Sammlung alle Teile; das kostet bei vielen
  Sammlungen Zeit.
- **Ein Zweck je Freigabe, wörtlich verglichen.** Die Freigabe der Sammlung verlangt bei jedem Teil eine
  Freigabe mit demselben Wortlaut des Zwecks.
- **Die Reihenfolge der Belegmarken** eines Teils bleibt an den Fall gebunden, für den der Artikel freigegeben
  wurde; die Sammlung bindet keinen eigenen Fall.
- **Ein Artikel höchstens einmal je Sammlung;** zwei Fassungen desselben Artikels in einer Sammlung gibt es
  nicht.
- **Kein Löschen einer Sammlung.** Eine Fassung wird zurückgezogen; Titel und Verweise bleiben gespeichert.
  Text enthält die Sammlung nicht; gelöschte Wortlaute werden auch aus den Manifesten der Sammlungsexporte
  entfernt.
- **Personennamen sind nicht authentifiziert** (wie bisher).
- Die Abnahme lief mit Testdaten und mit einem echten Dokument (BGH-Entscheidung `KORE600092017`) über die
  Kommandozeile, als Test in der Suite, nicht mit mehreren echten Dokumenten.
- **Nebenbefund:** Eine Unveränderlichkeitsprüfung aus C2.2 (`tests/test_shared_use.py`) wählte einen
  Belegstand ohne feste Reihenfolge und schlug dadurch gelegentlich fehl; der Test ist jetzt eindeutig. Am
  Produkt war nichts falsch.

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

# K3a: zurückgestellte Befunde und Prüfaufträge für das Architekturaudit

Stand 9.12.2026, Commit `c6cfbc8` (K3a, #198, PR #200). Diese Datei hält fest, was in K3a gefunden, aber
bewusst nicht entschieden oder geändert wurde. Alle Punkte sind vor einer produktiven Veröffentlichung fachlich
zu entscheiden. Bis dahin werden bestehende Garantien weder abgeschwächt noch stillschweigend umdefiniert. Die
Entscheidungen folgen dem unabhängigen Architekturaudit. Die Nachweise (Skripte, Ausgaben, Prüfberichte) liegen
außerhalb des Repositorys im Messverzeichnis der Betreiberin; die Dateinamen unten beziehen sich darauf.

## Prüfauftrag 1 (A10): Wiederentstehung gelöschter Inhalte im Dokumentindex

**Beobachtetes Verhalten (synthetisch nachgestellt, Stand `d5ed4ec`):**
- `knowledge block text_version … --delete` löscht die Textfassung (Datei und Wortlaut in der Wissensdatenbank). Eine neue Textfassung desselben Originals wird danach verweigert.
- Der Dokumentindex ist eine eigene Datei. Die Abschnitte mit dem Text des Dokuments bleiben dort nach der Löschung stehen.
- `documents process` (auch `rebuild-index --reprocess`) verarbeitet ein gesperrtes Original weiter und schreibt die Abschnitte neu, auch wenn der Index vorher keinen Abschnitt hatte. Der gelöschte Inhalt entsteht dort also erneut.
- Gezeigt wird der Inhalt nirgends: Suche, Redaktion und Prüfoberfläche halten ihn zurück; Vektoren werden für gesperrte Originale nicht berechnet. Seit `d5ed4ec` geben auch `documents status` und `documents process` keine Warnungen gesperrter Originale aus.
- Vollständig entfernt wird der Inhalt nur mit `originals delete`.

**Nachweise:** `a10/nebenbefund.py`, `a10/nebenbefund-ausgabe.txt`, `a10/befund-a10.md`, `a10/pruefung-a10-unabhaengig.md`.

**Zu prüfen und zu entscheiden:**
1. Abgrenzung von Sperrung und Löschung: Was sagt `block` zu, was `block --delete`, was `originals delete`, jeweils für Wissensdatenbank, Textfassungen, Dokumentindex und Vektoren?
2. Übereinstimmung von Dokumentation und Verhalten: der Docstring von `KnowledgeStore.block` spricht vom Tilgen des Wortlauts „überall in der Datenbank“ (gemeint ist `wissen.sqlite3`; das README sagt es so nicht); `docs/documents.md` sagt, der Index bleibe und nur die Anzeige halte zurück.
3. Verhältnis zu K1 (ADR-079) und K2 (ADR-080): K2 verlangt die Prüfung „Original noch gehalten“ für abgeleitete Schreibvorgänge nach der Löschung eines **Originals**; das ist erfüllt. Für die Löschung einer Textfassung gibt es keine geschriebene Garantie über den Dokumentindex. Ist das eine Lücke der Garantie oder gewollt?
4. Entscheidung: Soll ein gesperrtes Original weiter verarbeitet werden dürfen? Soll `block --delete` die Abschnitte im Dokumentindex mit entfernen und ihre Neuerzeugung verhindern? Oder wird die Dokumentation auf das tatsächliche Verhalten berichtigt?
5. Offene geringfügige Punkte der unabhängigen Prüfung von A10 (G2, G3, H1, H2), darunter: `documents status --json` nennt weiterhin Kennung und Indexpfad gesperrter Originale.

## Prüfauftrag 2: Quellenmarken und Zitatsemantik

**Beobachtetes Verhalten (Stand `4972221`):**
- Eine Quellenmarke darf einen angezeigten Text tragen: `[[S1|Text]]`, `[[S1 > "Zitat"|Text]]`, `[[§ 1|Text]]`. Geprüft wird die Marke (Dokument, Wortlaut des Zitats, Vorschrift), nicht der angezeigte Text.
- Steht der angezeigte Text in Anführungszeichen, zeigt die freigegebene Seite ihn in Anführungszeichen, gefolgt von der Belegnummer einer geprüften Marke. Ein ungeprüfter Wortlaut kann so wie ein geprüftes wörtliches Zitat aussehen.
- Das ist die dokumentierte Bedeutung des angezeigten Textes und älter als K3a. Die Korrektur der Quellenmarken (`338affc`, `4972221`) hat daran nichts geändert.

**Nachweis:** `n1-pruefung/nachpruefung-338affc.md`, Befund W3.

**Zu prüfen und zu entscheiden:**
1. Welche Zusage gilt für Text in Anführungszeichen neben einer Belegnummer? Heute zugesagt: Der Wortlaut eines Zitats **in der Marke** steht wörtlich im gespeicherten Text.
2. Mögliche Regeln, jeweils mit Folgen für bestehende Artikel und Fallberichte: angezeigten Text bei Zitatmarken nicht zulassen; angezeigten Text in Anführungszeichen ablehnen oder ebenfalls gegen den gespeicherten Text prüfen; angezeigten Text auf der Seite sichtbar vom Zitat unterscheiden.
3. Dieselbe Frage für den Fallbericht (`cases/report.py`), der `[[…|eigener Text]]` als Linktext zeigt.
4. Abgrenzung zur zweiten Prüfung nach AGENTS.md (inhaltliche Stützung): Die Zitatprüfung zeigt nur, dass die Quelle den Wortlaut enthält.
5. Weitere offene Punkte der Nachprüfungen: Ältere Meldungen nennen die Marke samt Wortlaut; ein Text mit Steuerzeichen (NUL-Platzhalter) lässt den Export abbrechen; `cases/report.py` hat ein eigenes Zitatmuster.

## Nachtrag zu Prüfauftrag 2 (Stand `c6cfbc8`): roher Text, der eine Marke zeigt

Seit `4972221`/`c3aab30`/`c6cfbc8` werden Quellenmarken in Artikeltiteln und Fallberichtstiteln abgelehnt (auch bei bestehenden Freigaben, ohne stilles Entfernen). Dieselbe Art von Stelle, an der reiner Text eine Marke roh zeigen kann, bleibt offen und gehört zu diesem Prüfauftrag:
1. **Titel einer Sammlung:** wird nicht auf Marken gelesen; eine Marke erscheint roh auf der Sammlungsseite und im Manifest.
2. **Kopfblock des Fallberichts** (`Autorin`, `Stand`, `Hilfsmittel`, `Geprüft durch`): reiner Text; eine Marke erscheint roh auf den Seiten und in `freigabe.json`.
3. **Aussagen- und Teilungsmarken im Artikeltitel:** werden angenommen und roh gezeigt.
4. **Linktext:** kann die rohe Schreibweise einer Marke zeigen; der README-Satz, eine Passage könne `[[` nicht unverändert zeigen, stimmt dafür nicht.
5. **Unsichtbare Zeichen zwischen den Klammern** (U+200B, U+2060, U+FEFF, U+00AD, U+200C): Der Text ist keine Marke, sieht für Leser aber wie eine aus; in Titel und Passage angenommen und gezeigt.

Nachweise: `n1-pruefung/nachpruefung-4972221.md` (I-1, I-3, I-4, Minor), `n1-pruefung/nachpruefung-c6cfbc8.md` (M-1).

## Prüfauftrag 3 (übergreifend): Zentralisierung der Markenregeln und Veröffentlichungsgrenze

**Fragestellung:** Sind die Regeln zur Interpretation, Prüfung und Veröffentlichung von Quellen-, Aussagen- und
Teilungsmarken ausreichend zentralisiert? Lassen sich sämtliche veröffentlichten Inhalte einschließlich Metadaten
über ein gemeinsames Inhaltsmodell und eine verbindliche Veröffentlichungsgrenze absichern?

**Insbesondere zu untersuchen:**
1. Anzahl und Notwendigkeit verteilter Prüfstellen.
2. Umgehungsmöglichkeiten über alternative Schreib- und Ausgabewege.
3. Unterscheidung zwischen geprüftem Zitat, Paraphrase und beliebigem Anzeigetext.
4. Unicode-Zeichen und visuell irreführende Darstellungen.
5. Möglichkeiten zur Reduzierung von Code- und Testkomplexität bei unveränderten oder stärkeren Garantien.

**Ausgangslage am Stand `c6cfbc8` (Beobachtung, keine Bewertung):**
- Lesen einer Quellenmarke: `knowledge/marks.py` (`source_mark`, `specs_in`, `specs_in_plain_text`, `specs`);
  Aussagen- und Teilungsmarken: `knowledge/articles.py` (`claim_marks`, `share_marks`, `claim_mark`, `share_mark`,
  `malformed_marks`); Leser der Tokens: `cases/report.py` (`mark_spans`, `token_spans`, `token_kind`).
- Prüfstellen für einen Artikel: Speichern (`Articles._protect`, `create`, `save`), Probleme einer Fassung
  (`Articles.problems`), Freigabe (Bindung über `marks.resolve`), Vorabprüfung (`Exporter.preflight`), letzte
  Schutzprüfung der Seite (`Exporter._page`: Aussagen, Teilungen, Quellenmarken, Titel).
- Der Fallbericht (`cases/report.py`) löst Marken beim Zeigen auf und hat ein eigenes Zitatmuster; sein Titel
  und sein Kopfblock sind reiner Text.
- Metadaten außerhalb der Seitenerzeugung: Titel in Manifesten, Sammlungsseite, `freigabe.json`.
- Die Korrektur der Quellenmarken brauchte vier Nachprüfungen, weil jeweils ein weiterer Weg zum gezeigten
  Inhalt gefunden wurde (Zeilenumbruch, Link, Titel aus dem Text, gespeicherter Titel, Umbruch im Titel).

Jetzt wird keine entsprechende Architekturänderung vorgenommen.

## Prüfauftrag 4: Integrität und Lesbarkeit der Sperrspeicher (seit Schritt 3.1, schlüsselbezogene Abfragen)

**Sachverhalt.** Bis `b1d29c6` las jede Frage „ist dieses Original gesperrt“ alle Sperren eines Bereichs. Seit
Schritt 3.1 fragen Einzelprüfungen über den Schlüssel: die Textfassungen des Originals über den Index
`text_versions_original`, deren Sperren über den Index `blocks_target`. Listen und Suchen lesen weiter alle
Sperren. Beide Wege lehnen ab, wenn die Datenbank nicht geöffnet werden kann oder eine Anweisung fehlschlägt.
Eine Schlüsselabfrage berührt aber weniger Seiten als ein vollständiger Durchgang. Bei einem **teilweise**
beschädigten Sperrspeicher können sich die beiden Wege deshalb unterscheiden.

**Untersucht** (139 Schadensfälle in zwei Seitenlayouts, 126 Fragen je Fall, Stand vor und nach Schritt 3.1;
Ausgangsentscheidung, Modellanfrage, Wissensspeicher, Teilungen, Bibliothek, Redaktion, Dokumentsuche; der Export
erreicht dieselben Fragen und wurde gelesen, nicht ausgeführt):

| Schaden | vor 3.1 | seit 3.1 |
|---|---|---|
| Schemaseite, abgeschnittene Datei, unterbrochener Schreibvorgang | lehnt ab | lehnt ab |
| Tabelle `blocks`, beliebige Seite | unbemerkt (Antwort aus dem Index) | unbemerkt |
| Index `blocks_target` unlesbar | lehnt ab | lehnt ab; antwortet aber für ein Original ohne Textfassung in dieser Datenbank und für „kein Original“ |
| Index `text_versions_original` unlesbar | antwortet | lehnt ab (Listen und Suche antworten) |
| Tabelle `text_versions` unlesbar | lehnt ab | antwortet richtig |
| `blocks_target` formal gültig, aber ohne den Eintrag der Sperre | „nicht gesperrt“, überall | „nicht gesperrt“, überall |
| `text_versions_original` formal gültig, aber ohne den Eintrag der gesperrten Textfassung | richtig | **„nicht gesperrt“ in Einzelprüfungen** (Ausgangsentscheidung, Modellanfrage, Lesen des Originals, Stand der Aussage, Teilung); Listen und Suche richtig |
| Tabelle `text_versions` formal gültig, aber leer | „nicht gesperrt“ | Einzelprüfungen richtig; Listen und Suche falsch |

Im neuen Fall (Zeile „`text_versions_original` … ohne den Eintrag“) im Einzelnen, in der Abschlussprüfung von
Schritt 3.1 an drei Ständen nachvollzogen:

- Die Ausgangsentscheidung (`decide_output`, beide Wege, Sperre im eigenen oder öffentlichen Bereich, Modus
  gesperrt oder gelöscht) stellt eine Erlaubnis aus, wo sie zuvor ablehnte. Sie ist erst seit dem letzten Commit
  von Schritt 3.1 (`02843c6`) betroffen, mit dem auch sie nach Schlüssel fragt; die Modellanfrage geht denselben
  Weg (gelesen, nicht ausgeführt).
- Ein Arbeitsbereich kann für ein im öffentlichen Bereich gesperrtes **oder gelöschtes** Original eine neue,
  lesbare Textfassung anlegen (`prepare_text`; seit `678f476`). ADR-080 § 6.3 bindet das Wiederanlegen an
  `ScopeContext.holds` und ist dem Wortlaut nach nicht berührt; der Sache nach entsteht gelöschter Text wieder.
- Ebenso betroffen: `show_state`, das Lesen des Originals und seines Textes, der Stand einer Aussage, die
  Teilung bei ihrem Ziel, die Einzelabfrage der Bibliothek, die Dokumente eines Themas in der Redaktion und die
  Einzelentscheidung der Dokumentverarbeitung.

„ADR-079 nicht abgeschwächt“ gilt für Schritt 3.1 damit nur für eine in sich stimmige Datenbank.

Bei Nullen, Zufallsbytes, abgeschnittener Datei oder Journalresten gab es in keinem Stand eine falsche Antwort
„nicht gesperrt“. Der neue Fall entsteht nur, wenn ein Index formal gültig bleibt, ihm aber ein Eintrag fehlt
(fremdes Werkzeug, mitten im Schreiben kopierte und zurückgespielte Datei, verlorener Seitenschreibvorgang).
`PRAGMA integrity_check` erkennt diesen Zustand; das Programm ruft ihn nirgends auf.

**Einordnung.** ADR-079 § 1 verlangt von der Entscheidung, „the blocks of every partition it reads“ zu lesen,
und „Fail closed“. Was „nicht lesbar“ bei Sperren heißt, legt das ADR nicht fest (§ 4 regelt es nur für die
Schutzstufe); ADR-080 enthält keinen Satz zum Lesen von Sperren und schützt ausdrücklich nicht gegen jemanden,
der die Datenbankdatei bearbeitet. Dem Wortlaut nach ist keine Garantie verletzt. Zwei Sätze außerhalb der ADRs
gehen weiter und werden von keinem der beiden Stände ganz erfüllt: README „If block data cannot be read, nothing
is shown“ und die Modulbeschreibung von `data/blocks.py` („cannot be read reliably (damaged, …)“). Neu ist allein
die Abhängigkeit vom Index `text_versions_original`; die Abhängigkeit von `blocks_target` bestand schon, die von
der Tabelle `text_versions` ist entfallen. Neu ist auch, dass Einzelprüfung und Liste auf demselben Bestand
verschieden antworten können.

**Zu entscheiden.**
1. Heißt „Fail closed“: lehnt ab, wenn eine Anweisung fehlschlägt (gilt heute), oder: lehnt ab, solange die
   Sperrdaten nicht nachweislich unversehrt sind (galt nie)?
2. Muss eine Entscheidung alle Sperren eines Bereichs lesen oder nur die ihrer Originale?
3. Mögliche Maßnahmen, jeweils mit Kosten und Wirkung zu bewerten (keine ist umgesetzt):
   - Grenze dokumentieren und README-Satz genauer fassen;
   - Integritätsprüfung in `knowledge verify`, beim Öffnen, oder nur bei der Ausgangsentscheidung
     (`integrity_check('blocks')` und `('text_versions')` erkannten jeden konstruierten Fall, etwa 1 bis 2 ms
     auf den kleinen Testbeständen; `quick_check` vergleicht nur Anzahlen);
   - vollständige Lesung nur für Wege nach außen (behält die Abhängigkeit von `blocks_target`);
   - beide Lesungen und Ablehnung bei Abweichung (blind für `blocks_target`);
   - Prüfsumme über die Sperrzeilen.
4. Gehört das zu Schritt D (ADR-079 § 12.15)?

Die Proben und Rohergebnisse liegen im lokalen Messverzeichnis (`ap3/teilbeschaedigte-sperrspeicher.md`,
`ap3/teilschaden-proben/`).

### Nachtrag: zwei Lesungen je Sperrfrage (Abschluss von Schritt 3.1)

Der neue Fall und die ältere Schwachstelle an `blocks_target` sind mit der Abnahme von Schritt 3.1 behoben
worden. Entschieden wurde eine der oben genannten Maßnahmen in erweiterter Form: beide Lesungen und Ablehnung
bei Abweichung, die zweite Lesung aber ohne jeden Index.

**Was jetzt gilt** (`data/blocks.py`, die eine Stelle, über die jede Sperrfrage läuft):

- Jede Frage wird zweimal beantwortet. Die **Indexlesung** fragt wie bisher (Schlüsselabfrage über
  `text_versions_original` und `blocks_target`, ganze Menge, Sperre eines einzelnen Ziels, Zwilling über den
  eindeutigen Schlüssel von `text_versions`). Die **Gegenlesung** benutzt keinen Index: Sie geht durch alle
  Zeilen der Tabelle `blocks` und erreicht eine Textfassung nur über ihre Zeilennummer.
- Beide Lesungen sehen denselben Stand der Datenbank (ein Sicherungspunkt um beide; außerhalb einer Transaktion
  ist das eine Lesetransaktion, innerhalb der Transaktion des Wissensspeichers bleibt diese unverändert).
- **Abweichungen** werden so erkannt und behandelt: Unterscheiden sich die Antworten der beiden Lesungen, nennt
  eine Sperre eine Textfassung, die in der Tabelle fehlt, oder zählt der Index eine andere Zahl von Sperren als
  die Tabelle, dann gilt der Sperrspeicher als beschädigt. Die Frage wird mit `store_unavailable` abgelehnt, wie
  bei nicht lesbaren Sperrdaten. Eine von nur einer Lesung gefundene Sperre bleibt damit wirksam: Es wird nichts
  gezeigt, erlaubt oder neu angelegt. Es wird aber auch nicht „gesperrt“ geantwortet, weil ein Speicher, der
  sich widerspricht, für keine Antwort verlässlich ist. Der Zählvergleich fasst den Sperrindex bei jeder Frage
  nach gesperrten Originalen an, auch wenn kein Original oder eines ohne dortige Textfassung gefragt ist; die
  Frage nach der Sperre eines einzelnen Ziels und die Zwillingsprüfung zählen nicht.
- Verglichen wird je Frage, was die Frage betrifft, und dazu die Zahl der Sperren. Ein Index mit gleich vielen,
  aber anderen Einträgen wird bei der ganzen Menge und bei jeder Frage nach einem betroffenen Original oder Ziel
  erkannt. Eine Frage nach einem Original, das keine der beiden Lesungen nennt, wird auch dann beantwortet
  (beide Lesungen stimmen für sie überein); der Schaden bleibt bei dieser einen Frage unbemerkt.
- Nennt eine Sperre eine Textfassung, deren Zeile fehlt, lehnen die Schlüsselabfrage, die ganze Menge und die
  Zwillingsprüfung ab (die fehlende Fassung kann der Zwilling gewesen sein). Die Zwillingsprüfung tat das am
  Stand `c3e4d9a` noch nicht; die unabhängige Nachprüfung fand es (der Text der anderen Fassung wurde gelesen),
  der Folgecommit schließt es.
- Der Aufwand der Gegenlesung folgt der Zahl der Sperren und sonst nichts. Bei gleicher Sperrzahl wächst kein
  Schritt mit Originalen, Textfassungen, Aussagen oder Teilungen; je weitere Sperre kommt derselbe Betrag hinzu
  (`tests/test_k3a_two_readings.py`). Die Abfrageplan-Tests lassen den Durchgang durch `blocks` nur für die drei
  benannten Gegenlesungen zu.

**Nachgewiesen** (Tests in `tests/test_k3a_two_readings.py`; die Schadensprobe mit 91 beschädigten Beständen und
je 126 Fragen am Endstand wiederholt): Antworten, die mehr öffnen als der unversehrte Bestand: 171 vor
Schritt 3.1, 215 am Stand `b94d6de`, 0 jetzt. Auf dem unversehrten Bestand sind alle 126 Antworten unverändert.
Der zusätzliche Fall der Zwillingsprüfung (Index des eindeutigen Schlüssels liest sich als leer): am Stand
`b94d6de` wurde der Text der anderen Textfassung gelesen, auch wenn der Zwilling gelöscht war; jetzt abgelehnt.
Dieser Fall bestand seit Schema 16 und war in der ersten Untersuchung nicht nachgestellt.

**Strenger als zuvor.** Rund 2.200 Antworten der Schadensprobe, die der Stand `b94d6de` noch gab, werden jetzt
abgelehnt, weil die Gegenlesung Seiten liest, die eine Schlüsselabfrage nie berührte. Schlägt der Zählvergleich
an (dem Sperrindex fehlt der Eintrag einer Sperre auf eine Textfassung, oder die Tabelle liest sich als leer),
beantwortet der Speicher keine Frage nach gesperrten Originalen mehr, auch nicht für Originale, die der Schaden
nicht betrifft. Betrifft der Schaden nur eine Sperre auf eine Aussage oder einen Beleg, wird nur die Frage nach
diesem Ziel abgelehnt; andere Fragen und eine neue Sperre auf ein anderes Ziel gehen weiter. Das Programm
bietet keinen Weg, einen als beschädigt erkannten Speicher wiederherzustellen (siehe unten).

**Die Tabelle oben** gilt für die Stände vor und bei `b94d6de`. Am Endstand lehnen die Einzelprüfungen in jeder
ihrer Zeilen ab oder antworten richtig. Listen und Suche lehnen ab, außer bei einem Schaden allein am Index
`text_versions_original` oder allein am eindeutigen Schlüsselindex von `text_versions`: Beide benutzt die ganze
Menge nicht, sie antwortet dort weiter, und zwar richtig.

**Offen für das Architekturaudit** (der Prüfauftrag bleibt bestehen):

1. **Gleichzeitiger Verlust aus Tabelle und Index.** Fehlt eine Sperre in der Tabelle `blocks` und im Index
   zugleich (zurückgespielte ältere Datei, gelöschte Zeile), stimmen beide Lesungen überein und antworten „nicht
   gesperrt“. Die unabhängige Nachprüfung hat das an verlorenen Seitenschreibvorgängen nachgestellt (alle 127
   Teilmengen der sieben Seiten, die eine neue Sperre ändert, an zwei Orten): 95 Teilmengen werden abgelehnt,
   32 antworten „nicht gesperrt“, genau die mit der Tabellenseite von `blocks` und der Seite von
   `blocks_target`. In 16 dieser 32 hält der dritte Index `blocks_uid` den Eintrag noch; `integrity_check` und
   `quick_check` melden diese Hälfte, und ein weiterer Zählvergleich über `blocks_uid` würde sie schließen
   (entschieden am 10.12.2026: in Schritt 3.1 nicht umgesetzt; der nachgewiesene Nutzen, 16 von 32
   nachgestellten Fällen, und die verbleibende Grenze bleiben Gegenstand dieses Prüfauftrags). Die andere Hälfte erkennt auch `integrity_check` nicht. Dafür bräuchte
   es einen Nachweis außerhalb der Datenbank (Prüfsumme oder Zähler der Sperrzeilen, Abgleich mit den
   Löschprotokollen).
2. **Integrität und Wiederherstellung aller sicherheitsrelevanten Speicher.** Die zwei Lesungen gelten nur für
   Sperren. Erlaubnisse, Teilungen, Ungültigkeiten, Freigaben, Löschprotokolle, der Dokumentindex und die
   Originalspeicher hängen weiter an ihren Indizes. Zu klären: welche davon eine Gegenprüfung brauchen, ob
   `knowledge verify` eine Integritätsprüfung bekommt (`integrity_check` kostete auf einem synthetisch
   erweiterten Bestand mit 500.000 Textfassungen 1,7 s und scheidet je Frage aus, nicht als Wartungslauf), und
   wie ein als beschädigt erkannter Speicher wiederhergestellt wird (heute: von Hand, `REINDEX` oder Sicherung).
3. **Widersprüchliche Speicherzustände.** Einheitliche Regel dafür, was das Programm tut, wenn zwei Quellen
   desselben Sachverhalts sich widersprechen (hier: ablehnen), und wie die Person davon erfährt. Heute sieht sie
   die Meldung der abgelehnten Frage; eine Übersicht „dieser Speicher ist beschädigt“ gibt es nicht, und
   `knowledge verify` führt eine solche Abweichung nicht als Befund; es bricht meist selbst mit
   `store_unavailable` ab. In der Redaktion erscheint jede Ablehnung mit
   `store_unavailable` als „Der Speicher der Originale ist derzeit nicht lesbar“, auch wenn die
   Wissensdatenbank beschädigt ist (`redaktion/messages.py`; bestand schon, weist jetzt öfter auf den falschen
   Speicher).
4. **Dokumentierte Garantien und nachweisbares Verhalten.** README („If block data cannot be read, nothing is
   shown“) und die Modulbeschreibung von `data/blocks.py` sind für die nachgestellten Schäden jetzt erfüllt; für
   Punkt 1 nicht. Zu entscheiden bleibt Frage 1 oben („Fail closed“ als „Anweisung schlägt fehl“ oder als
   „nachweislich unversehrt“) und ob ADR-079 den Satz zum Lesen von Sperren bekommt, den es heute nicht hat.
5. **Kosten bei sehr vielen Sperren.** Die Sperre eines einzelnen Ziels wird je Aussage und Beleg gefragt; eine
   Liste über viele Aussagen geht deshalb je Eintrag einmal durch die Sperrtabelle. Für Schritt 3.2 ist
   vorgemerkt, ob `statuses(ids)` die wiederholte Gegenlesung in einer Stapelabfrage auf einem Stand vermeiden
   kann.

   **Schritt 3.2 (10.12.2026):** Ja, für die Stapelwege. `statuses(ids)`, `claims()`, `usable_claims()` und der
   Abgleich für gesperrte Originale lesen je Portion von 200 Aussagen in einer Lesetransaktion; darin wird die
   Sperrtabelle für die Gegenlesung einmal durchgegangen (`blocks.Reading`) und dient allen Fragen der Portion.
   Die Indexlesung je Frage bleibt, ebenso jede Ablehnung aus Schritt 3.1. Nichts davon überdauert die Portion.
   Offen bleiben: (a) die Einzelwege ohne Lesung (`_block` an den übrigen
   Stellen, Artikel, Export; vorgesehen für Schritt 3.4) kosten weiter einen Durchgang je Frage; (b) während
   einer Portion wartet ein anderer Prozess, der in dieselbe Datenbank schreiben will (Rollback-Journal), auch
   auf der Datenbank des öffentlichen Bereichs; (c) meldet SQLite innerhalb einer Lesung einen Schaden, wird die
   ganze Lesung abgelehnt, nicht nur die betroffene Frage.

   Aus der unabhängigen Zwischenprüfung von Schritt 3.2 bleiben offen, ohne Änderung am Code: (d) für Aussagen,
   deren Grundlage aus einer Teilung stammt, wird die Grundlage weiter je Aussage einzeln geprüft
   (`_basis_now`), mit eigenen Durchgängen durch die Sperrtabelle; vorgesehen für Schritt 3.4; (e) die
   Ablehnung „Sperre nennt eine Textfassung, deren Zeile fehlt“ ist für die Lesung im Code vorhanden, aber von
   keinem Test festgehalten, ebenso wenige weitere Stellen (Schließen der Datenbank des öffentlichen Bereichs,
   Standardgröße der Portion, Belege auf zwei Textfassungen); (f) eine Lesung bemerkt nicht, wenn ihre
   Transaktion endet und sofort eine neue beginnt; kein Aufrufer im Code tut das; (g) `usable_claims(ids)` mit
   Kennungen gemischter Typen (Zahl und Zeichenkette, oder `None`) bricht jetzt mit einem Typfehler ab, statt
   wie zuvor Zeilen zu liefern; kein Aufrufer im Code übergibt solche Listen.

   **Seitenkosten (11.12.2026, #198 4.6):** Drei Seiten lesen nicht mehr den ganzen Bestand. Die Seite einer
   Aussage fragt nur nach den Aussagen, die sie korrigieren (`claims(supersedes=…)`); die Seite der Fälle zählt
   die Aussagen je Fall (`claim_counts`), ohne eine zu lesen; die Quellenliste liest Textfassung, Suchindex und
   die Entscheidung zu externen Modellen nur für die Zeilen der gezeigten Seite, außer beim Filter nach Stand.
   Die Schutzprüfung selbst ist unverändert. Zwei Folgen für die Seite der Fälle, von der Eigentümerin am
   11.12.2026 so entschieden: (h) sie gleicht die Belege nicht mehr bei jedem Aufruf ab; ein Rückzug wird
   vermerkt, wenn die betroffene Aussage das nächste Mal gelesen wird (Aussageseite, Fallseite, Prüfliste,
   Übersicht, jede Verwendung), der Endzustand ist derselbe; (i) sind die Sperrdaten des öffentlichen Bereichs
   nicht lesbar, zeigt sie Fallnamen und Zahlen trotzdem, statt abzulehnen; beides hängt nicht an Sperren, jede
   Seite, die Inhalte zeigt, lehnt weiter ab. Prüfliste und Übersicht lesen weiter den ganzen Bestand.

   **Verborgene Wortlaute (11.12.2026, #198 4.5):** Ein Aufruf einer öffentlichen Methode von `Articles` liest
   die verborgenen Wortlaute einmal und reicht sie weiter (`versions`, `articles`, `comments`, `proposals`,
   `diff`); `shown` liefert Fassung und Passagen aus einer Berechnung, der Artikeleditor nutzt sie. Nichts wird
   über den Aufruf hinaus gehalten; die Prüfungen vor einem Schreiben und die Schutzentscheidung lesen neu.
   Offen: (j) das eine Lesen selbst geht weiter durch alle Aussagen und Zitate des Bereichs und gleicht sie ab
   (`_hidden_texts`), seine Kosten wachsen also mit dem Bestand.

   **Blättern (11.12.2026, #198 4.6):** Die Aussagen eines Falls (`claims_page`) und die Exportliste
   (`exports_page`) zeigen eine Seite (`?seite=`, 50 Zeilen wie in der Quellenliste) und berechnen nur deren
   Zeilen; eine gesperrte Aussage behält wie bisher ihren Platz ohne Text. Der Artikeleditor fragt den Status
   der zitierten Aussagen in einer Frage. Artikel- und Passagenseite lesen die verborgenen Wortlaute einmal
   (`Articles.page`); die Prüfung eines festgehaltenen Exports liest weiter neu. (k) Die Auswahl
   „Aussage übernehmen“ der Artikelseite zeigt seit dem 11.12.2026 eine Seite von 50 Aussagen nach Nummer mit
   dem Status nur dieser Zeilen (nicht verwendbare und gesperrte sichtbar, nicht wählbar) und ein Nummernfeld;
   eine Textsuche gibt es dort bewusst nicht, weil ein Treffer den Wortlaut einer gesperrten Aussage verriete
   (Entscheidung der Eigentümerin). Offen: (l) Prüfliste
   und Übersicht sind zurückgestellt (eigener Schritt nach K3a, Entscheidung der Eigentümerin vom 11.12.2026);
   (m) von den zwei als offen übersprungenen T6-Tests in `tests/test_k3a_redaktion.py` ist der Filter `stand` seit
   dem 17.12.2026 ein echter Test (mit Sperren im Arbeitsbereich und im öffentlichen Bereich, #207 Paket 4); der
   Test für `/pruefungen` bleibt offen (Paket 16).

   **B-17 und B-18 (11.12.2026, #198 4.12, 4.13):** Artikelliste, Dossierliste und Übersicht zeigen „Freigabe
   gilt nicht mehr“, wenn `Articles.approval` das sagt (`articles()` liefert `latest.holds` für freigegebene
   Fassungen); die Übersicht zählt nur geltende Freigaben. Freigabe und Export einer Sammlung laufen als
   Auftrag mit dem Schlüssel `sammlung:<slug>`; das Formular wartet bis zu drei Sekunden, ohne andere Anfragen
   aufzuhalten, eine bis dahin bekannte Ablehnung steht wie bisher in seiner Antwort. Offen: (n) die
   Auftragsseite einer Sammlung zeigt keinen Fortschritt je Teil, nur die Laufzeit; (o) die Artikelliste fragt
   die Freigabe je freigegebenem Artikel ab, ihre Kosten wachsen mit deren Zahl.

Die Messungen, Prototypen, Rot- und Mutationsnachweise liegen im lokalen Messverzeichnis (`ap3/sperrzustand/`).

Zum selben Thema, aus den Prüfungen von Schritt 3.1:

- `KnowledgeStore.share()` lehnt eine Aussage als „not usable now“ ab, wenn irgendein Beleg, auch ein nicht mehr
  aktiver, auf einem gesperrten Original ruht, obwohl `status()["usable"]` wahr ist. Bestand schon vor 3.1; ein
  Test hält es jetzt fest (`tests/test_k3a_key_checks_gaps.py`).
- README: Der Satz „If block data cannot be read, nothing is shown“ gilt für „lässt sich nicht öffnen“ und
  „eine Anweisung schlägt fehl“, in keinem Stand für jeden Teilschaden; seit 3.1 hält zudem ein unlesbarer
  Sperrindex des öffentlichen Bereichs die Frage nach einem Original ohne Textfassung dort nicht mehr auf. Der
  Satz ist unverändert und mit der Entscheidung zu Frage 1 genauer zu fassen. (Am Endstand von Schritt 3.1 hält der
  unlesbare Sperrindex die Frage wieder auf, siehe Nachtrag.)
- `KnowledgeStore.link` führt ohne Originale die Sperrabfrage der eigenen Datenbank nicht mehr aus (vorher
  immer); nur gelesen.
- Das Messskript `scripts/audit/measure.py` zählt seit 3.1 die schlüsselbezogenen Sperrabfragen
  (`_blocked_among`, `blocked_among`, `blocked_among_in`) statt `_blocked_here`; Zählungen vor und nach 3.1 sind
  in diesen Spalten nicht unmittelbar vergleichbar.
- Eine von Hand gebaute Tabelle `text_versions` mit leerem `original_sha256` oder eine Tabelle `shares` mit nicht
  vergleichbaren Kennungen wird streng behandelt; mit vom Programm geschriebenen Daten nicht erreichbar.

## Testqualitätsbefunde (zufallsabhängige Fehlschläge)

Beide Tests sind bestehende Tests und wurden nicht geändert.

1. **`tests/test_ways_out.py::test_wording_in_a_manipulated_expect_file_appears_nowhere[format]`** (dieser Test
   wurde inzwischen entfernt; dieselbe Schwäche hat `tests/test_k1_model_ways.py`, Zeile 158, Berichtigung im
   Vereinfachungsaudit #207 vorgeschlagen und noch nicht freigegeben)
   - Der Test sucht die Zeichenfolge `4711` in der Ausgabe. Enthält eine Prüfsumme der Ausgabe zufällig diese
     Ziffernfolge, schlägt er fehl, ohne dass Wortlaut ausgegeben wurde.
   - Beobachtet: einmal im Volllauf am Stand `c3aab30`; allein wiederholt grün.
   - Zu entscheiden: ein Suchwort, das in hexadezimalen Prüfsummen nicht vorkommen kann.
2. **`tests/test_case_package.py::test_a_real_chrome_prints_without_leaving_anything_outside_the_scratch_directory`**
   - Der Test vergleicht den Inhalt des temporären Systemverzeichnisses vor und nach dem Druck. Legt gleichzeitig
     ein anderer Prozess dort einen Ordner `oi-…` an (ein zweiter Testlauf), schlägt er fehl.
   - Beobachtet: in zwei gleichzeitig gestarteten Vollläufen am Stand `338affc`; allein wiederholt grün.
   - Folge bis zur Entscheidung: vollständige Testläufe nacheinander ausführen.
   - Zu entscheiden: den Vergleich auf die Ordner des eigenen Prozesses beschränken.

## Weitere zurückgestellte Befunde

- **N-1-Laufzeittests:** Seit der Umstellung auf Prozessrechenzeit (genehmigte Ausnahme von T12) erkennt der
  Wachstumstest alle 13 früheren Rückschritte am alten Stand `37cc439`; der 100-ms-Test erkennt fünf klare Fälle
  immer, vier Grenzfälle (76 bis 104 ms Rechenzeit) nur manchmal.
- **F6, Restbefunde A11 und folgende:** zurückgestellt mit der Abnahme von F6 am Stand `9ba7a1a`; fehlende
  Linux-Nachweise zu A5 und A6 bleiben dokumentiert.
- **N-1-Nachprüfung:** geringfügige Lücken G3, G4, G6, N2, N3 (darunter ein bestehender Test, der beide Ausgänge
  zulässt).
- **A10-Prüfung:** geringfügige Hinweise G2, G3, H1, H2 (siehe Prüfauftrag 1, Punkt 5).
- Ältere Meldungen („cannot approve: …“, „no longer resolves“, „quote not found verbatim …“) nennen die Marke samt
  Wortlaut.
- Eine Fassung mit einer Marke, die nur das frühere zeilenweise Lesen sah, braucht eine neue Freigabe.

## Benannte Ausnahme beim Abschluss von K3a: Artikelseiten bei großem Bestand (11.12.2026)

Messung auf einem synthetischen Bestand mit 100.000 Dokumenten, 100.000 Aussagen und 100 Sperren, Stand
`885d630`, MacBook; die Artikelseiten mit einem kurzen Artikel und je einem Aufruf.

| Seite oder Vorgang | vorher | nachher |
|---|---|---|
| Seite einer Aussage | 24,8 s | 0,04 s |
| Liste der Fälle | 23,0 s | 0,03 s |
| Öffentliche Quellenliste | 290,6 s | 1,2 s |
| Öffentliche Quellensuche | 299,5 s | 11,7 s |
| Recherche in Dokumenten, in Aussagen | 4,2 s, 3,7 s | 4,2 s, 3,7 s |
| Eine Seite von 50 Aussagen (`claims_page`) | 25,0 s (alle Aussagen) | 0,05 s |
| Exportliste | 0,006 s | 0,008 s |
| Übersicht, Prüfliste | 74,0 s, 73,1 s | 74,4 s, 74,6 s |
| Artikelseite, Bearbeiten-Seite, Artikelliste | je über 500 s (Abbruch nach 25 Minuten für drei Aufrufe) | 520 s, 519 s, 520 s |
| Vollständige Bestandsprüfung (`verify_store`) | 334,8 s | 339,4 s |

**Nicht erfüllt:** Die Artikelseiten (Anzeigen, Bearbeiten, Liste) sind bei 100.000 Aussagen nicht benutzbar.
Schritt 3.3 liest die verborgenen Wortlaute einmal je Aufruf statt mehrfach; dieses eine Lesen geht aber durch
jede Aussage und jedes Zitat und dauert knapp neun Minuten. Speichern, Freigeben und Exportieren lesen sie frisch
und brauchen mindestens so lang. Der Punkt war als (j) und (o) geführt, ohne gemessen zu sein. Übersicht und
Prüfliste sind unverändert (l). Die öffentliche Quellensuche braucht noch 11,7 s.

**Entscheidung der Eigentümerin (11.12.2026):** K3a wird mit dieser Ausnahme abgeschlossen. Direkt danach, vor
dem Architekturaudit, folgt der Umbau der verborgenen Wortlaute: Kandidaten über einen gespeicherten
Fingerabdruck des Textanfangs vom Artikeltext aus, frische Prüfung nur für diese (Schemaschritt, Löschregel,
ADR). Prüfliste und Übersicht folgen ebenfalls nach K3a.

## Abnahme von K3a am 11.12.2026

**Ergebnis:** von der Eigentümerin abgenommen am Stand `5bd2351` (Baum `b431c55`), mit den benannten Ausnahmen
unten; PR #200 gemergt als `81644eb`.

| Nachweis | Ergebnis |
|---|---|
| Ganze Suite lokal, macOS, Python 3.12.14 | 4.641 bestanden, 77 übersprungen; ebenso in der Umgebung mit Docling |
| CI am selben Commit: ganze Suite (Linux), Docling-Lauf, macOS-Prüfung (Apple Silicon) | alle grün; Linux 4.669 bestanden, 48 übersprungen, 1 erwarteter Fehlschlag |
| Wiederholung K2: Löschung von Anfang bis Ende an einem neuen Prüfspeicher (`k2-abnahme-macbook.md`, B1 bis B4) | jede Ausgabe wie dort erwartet; nach der Löschung enthält keine Datei den Wortlaut, ein erneuter Import bringt den Beleg nicht zurück |
| Wiederholung K1: `scripts/audit/reproduce.py`, alle Szenarien | überall Ablehnung oder kein Rest |
| Tests zu K1, K2 und dem Schreiber mit zweitem Dateisystem (RAM-Disk, `OI_TEST_OTHER_FS`) | 693 bestanden, keiner übersprungen |
| Redaktion im Browser an einer Kopie des kleinen synthetischen Bestands | Blättern der Fallseite, Auswahl „Aussage übernehmen“ mit Nummernfeld (gesperrte Aussage abgelehnt, verwendbare übernommen), „Freigabe gilt nicht mehr“, Sammlungsfreigabe als Auftrag: wie beschrieben |

Die Schritte hat Claude auf dem MacBook der Eigentümerin ausgeführt und ihr berichtet; die Abnahme hat sie
erklärt. Nicht geprüft: der echte Bestand (nicht geöffnet); die vollständige Messreihe P1 bis P7 nach 4.14 des
Auftrags (gemessen ist die Vergleichstabelle bei 100.000 Dokumenten oben); der Export eines Artikels und einer
Sammlung im Browser (durch Tests und `reproduce.py` gedeckt).

**Benannte Ausnahmen:** Artikelseiten rund 520 s je Aufruf bei 100.000 Aussagen; Prüfliste und Übersicht rund
74 s; öffentliche Quellensuche 11,7 s; keine unabhängige Zweitprüfung der Schritte 3.3 bis 3.5.

**Bei der Abnahme aufgefallen, nicht geändert:** Die Übersicht zeigt in „Zuletzt bearbeitete Artikel“ den
Rohwert `approved` statt „freigegeben“; die Ablehnung einer nicht verwendbaren Aussage bei der Übernahme ist
englisch.

**Reihenfolge danach (Entscheidung der Eigentümerin):** zuerst der Umbau der verborgenen Wortlaute, dann das
Architekturaudit als Vereinfachungsaudit; Prüfliste und Übersicht sowie eine zweite Exportstufe als Vorschläge.

## Umbau der verborgenen Wortlaute abgeschlossen am 12.12.2026

Die benannte Ausnahme „Artikelseiten rund 520 s je Aufruf bei 100.000 Aussagen“ ist erledigt (Auftrag #204,
PR #205, Merge-Commit `9a264ee`; [ADR-081](../architecture/decisions/0081-hidden-wordings-found-from-the-text.md),
Schemaschritt 17). Abnahme der Eigentümerin am Stand `fe20a35` nach ganzer Suite (Linux), Docling-Lauf und
macOS-Prüfung, alle ohne Fehlschlag.

Gemessen auf dem synthetischen Bestand mit 100.000 Aussagen: Artikelseite 0,35 s, Bearbeiten-Seite 0,04 s,
Speichern 0,03 s, Artikelliste 0,03 s. Ein Artikel von rund 600.000 Zeichen: Seite 1,6 s, Speichern 2,4 s; die
Zeit folgt der Länge des Textes, nicht dem Bestand.

**Weiter offen:** Prüfliste und Übersicht (rund 74 s bei 100.000 Aussagen), die öffentliche Quellensuche
(11,7 s) und die beiden Anzeigebefunde der Abnahme von K3a. Nach dem Aktualisieren ist jede Wissensdatenbank
einmal umzustellen (`knowledge migrate`, je Arbeitsbereich und für den öffentlichen Bereich; README).

## Weitere Punkte für das Audit

- Die Sammelmeldung „no export: N obstacles, e.g. …“ und die Form `part 1 (…): …` bleiben in der Redaktion englisch (für alle Hindernisse).

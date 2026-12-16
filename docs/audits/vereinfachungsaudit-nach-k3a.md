# Vereinfachungsaudit nach K3a

| | |
|---|---|
| Geprüfter Stand | `main`, Commit `f3b4ca5` (nach K3a und dem Umbau der verborgenen Wortlaute) |
| Auftrag | #207, freigegeben am 12.12.2026 |
| Durchgeführt | 12. bis 15.12.2026, ergänzende Durchsicht am 16.12.2026 |
| Stand | Zwischenstand. Das Suchziel aus #207 ist offen. Einzelne Befunde warten auf Gegenprüfung (Abschnitt 8). |
| Autorin | Jutta, erstellt mit Claude |
| Art | nur Analyse: Kein Code und kein Test wurde geändert, der echte Bestand nicht geöffnet |
| Dazu gehören | [Vereinfachungsplan](vereinfachungsplan.md) (Vorschlag) und [Verzeichnis der Zusagen](vereinfachungsaudit-zusagen.md) |

**Kürzel.** *T12*: Kein bestehender Test ändert sich ohne deine Zustimmung. *T6*: zwei geforderte Tests zu Seiten der
Redaktion, die noch übersprungen werden. *K3b, K4*: offene Schritte des Korrekturplans vom 28.11. (Verbindungen;
Abschlussabnahme mit echten Dokumenten). *P1 bis P7*: die Messreihe dieser Abnahme. *C2.4*: lokale KI-Vorschläge, noch
gesperrt. *Schritt D*: der spätere Ausbau von Betrieb und Sicherheit. *R1*: erster Rechercheschritt mit einem
Verzeichnis der Quellen. *Docling*: das Zusatzprogramm, das Dokumente für die Suche zerlegt. *Manifest*: die Liste, die
jedem Export beiliegt und nennt, worauf er beruht. *Quellenmarke*: der Verweis `[[…]]` im Artikeltext.

## 1. Zusammenfassung für die Eigentümerin

**Drei Antworten auf drei Fragen.**

1. **Ist das System komplizierter als nötig?** Ja, aber an weniger Stellen als vermutet. Dieselbe Schutzregel steht
   bis zu sechsmal ausgeschrieben, Seiten öffnen Datenbanken tausendfach, und jede Änderung durchläuft dasselbe
   schwere Prüfverfahren. Ein großer Teil des übrigen Umfangs trägt echte Zusagen.
2. **Lässt es sich vereinfachen, ohne etwas zu verlieren?** Ja, in kleinen Schritten. Es wird klarer und an den
   langsamen Stellen viel schneller, aber **nicht wesentlich kleiner**. Die große Datei `store.py` zu zerlegen,
   lohnt sich nicht.
3. **Wie werden die vier Prüfaufträge entschieden?** Abschnitt 5 gibt zu jedem eine Empfehlung.

**Die Schutzlücken haben Vorrang.** Die folgenden Hinweise gelten für den geprüften Stand. Die Dokumentation
dieser Befunde behebt sie noch nicht.

| Was passieren kann | Bis zur Behebung |
|---|---|
| **Gesperrter Wortlaut kann in Exporten und Teilungen erscheinen**, auch in einer anderen zitierten Aussage oder mit abweichender Formatierung | Betroffene Ausgaben und Teilungen zurückhalten, solange die Sperre nicht sicher eingehalten wird. Die Suche nach wenigen Wörtern in den Dateien kann sichtbaren Text übersehen. Keine ungeschützte Abschrift anlegen. |
| **Eine Zitatsperre allein schützt die Stelle weder im Fallpaket noch in einer Originalkopie oder Modellanfrage.** | Bei einem Verbot der Weitergabe diese Wege für das betroffene Dokument aussetzen. Die Sperre der ganzen Textfassung entzieht auch andere darauf gestützte Belege und ist endgültig. Vor einer solchen Sperre den Umfang prüfen. |
| **Ein Umzug nach der zweiten Anleitung verliert Arbeitsbereiche und Sperren** | im Abschnitt „Move the store to another Linux host“ von `docs/deployment.md` nur den ersten Weg benutzen: alle Programme beenden, dann den ganzen Datenordner kopieren. Den zweiten Weg mit `.backup` nicht |
| **Eine Störung im öffentlichen Bereich kann Belege dauerhaft entziehen**, schon beim Lesen | Bei Verdacht die Redaktion geschlossen lassen, Schreibvorgänge aussetzen und den aktuellen Stand sichern. Kein `knowledge prune --apply`. Auf einer Kopie zuerst `originals verify` ohne `--workspace` für den öffentlichen Bereich ausführen. Fehler am Index, fehlerhafte Originale und Meldungen zu verwaisten oder unbekannten Dateien unterscheiden. Ein Fehler allein begründet noch kein Zurückspielen. Siehe Abschnitt 4.3. |
| **Eine ältere Sicherung kann spätere Einschränkungen aufheben.** | Sperren, Löschungen, beendete Teilungen und widerrufene Freigaben einschließlich Recherchefreigaben mit Datum, Bereich und zulässiger Kennung getrennt vom Bestand geschützt festhalten. Vor der Wiederverwendung alle Änderungen abgleichen und nachtragen. Ohne aktuellen Nachweis betroffene Inhalte gesperrt halten. |
| **Nach Löschen einer Textfassung können Abschnitte im Suchindex bleiben und neu entstehen.** Leicht veränderte Artikeltexte können lesbar bleiben. | Fehlende Treffer beweisen keine Löschung. Bei Löschpflicht keine erneute Verarbeitung. Vor dem endgültigen Löschen eines Originalabrufs die betroffenen Bereiche und weiteren Kopien klären. Bereinigung je Bereich prüfen. Frühere Ausgaben und Sicherungen gesondert behandeln. |
| **Eine korrigierte Fassung macht die alte Aussage sofort und endgültig unbrauchbar**, auch wenn du die Korrektur verwirfst | eine Korrektur erst anlegen, wenn du sicher bist und den neuen Beleg bereit hast |
| **`case confirm --role source` bestätigt auch vorher abgelehnte Papiere.** | Papiere einzeln bestätigen und die Liste vor dem Erstellen eines Pakets prüfen. |

Die Gegenproben vom 16.12. bestätigten unter anderem das Exportleck, den dauerhaften Entzug bei fehlendem
öffentlichem Index und die Sammelbestätigung abgelehnter Papiere. Die Ergebnisse stehen in Abschnitt 8.

**Meine Empfehlung.** Zuerst die Pakete 1 bis 4 des Plans: Anleitung, Leck, Störung, Testregel. Danach die übrigen
Lücken, dann die Vereinfachung. **Dafür brauche ich jetzt fünf Entscheidungen** (ausführlich im Plan, Abschnitt 7; die
übrigen fallen erst mit ihrem Paket an):

1. **Wiederholter gesperrter Wortlaut.** Freigabe, Export und Teilung auch dann ablehnen, wenn eine zitierte
   Aussage denselben Wortlaut aus einer erlaubten Quelle übernimmt.
2. **Einzelzitat.** Einen rein redaktionellen Rückzug als eigene Handlung anbieten. Bestehende Sperren erhalten.
   Bei einem Verbot der Weitergabe alle betroffenen Wege absichern, auch Volltextkopien und Modellanfragen.
3. **Entzug und Störung.** In beiden Fällen die Freigabe ablehnen. Bereits ungültige Belege nach belegtem Entzug
   dauerhaft verbergen. Bei technischer Unklarheit nur vorläufig verbergen, nichts entziehen oder löschen.
4. **Testregel.** Über den Regeltext und über die konkreten Änderungen an bestehenden Tests getrennt entscheiden.
5. **Verarbeitung für die Suche** (Plan Nr. 8). Nur zulassen, wenn Sperrgrund und Quellregeln dies ausdrücklich
   erlauben. Bei unklarer Erlaubnis aussetzen. Nach einer Löschung keine Neuerzeugung des betroffenen Textes.

**Wie sicher ist das?** Jede der 139 Feststellungen aus der Hauptsuche wurde von einem zweiten Agenten am Code
geprüft: 42 bestätigt, 97 im Detail berichtigt, keine widerlegt. Alles wurde aber vom selben Modell geprüft, das den
Code geschrieben hat. Diese Prüfung ersetzt deine eigene Abnahme nicht. **Die Suche ist außerdem nicht ausgeschöpft:** Noch
die vierte Nachsuche fand vier neue Fehler (Abschnitt 8).

## 2. Die acht Maße

„Danach“ gilt nach Paket 16 des Plans. Ohne Zusatz ist die Zahl gezählt oder gemessen; Erwartungen sind benannt.

| Maß | Heute | Danach (erwartet) |
|---|---|---|
| 1. Stellen je Regel | Bedingungen, die einen Beleg verbergen: 2 Ketten. Regel für eine verborgene Aussage: 6 Fassungen. Eigene Schleifen über gespeicherte Kopien: 4 | 1, 1 und 2 |
| 2. Wege je Aufgabe | Umzug: 2. Blättern: 4 Rechnungen. Formatierten Text ausgeben: 2. Aufträge im Hintergrund: 3 Fassungen. Sperrdateien: 6 Arten, bei 2 ist die Reihenfolge nirgends festgelegt | 1, 1, 1; Aufträge später 1; Reihenfolge für alle 6 festgelegt |
| 3. Größe und Verflechtung | `store.py`: 5.079 Zeilen, 179 Methoden. 54 Zugriffe von außen auf Privates. 7 Gruppen mit 33 Modulen, die sich im Kreis importieren | im Wesentlichen unverändert |
| 4. Änderungskosten | siehe unten | siehe unten |
| 5. Kosten, die mit dem Bestand wachsen | Übersicht und Prüfliste bei 100.000 Aussagen je rund 76 s | rund 1 s (Aussagenteil im Prototyp 0,5 s) |
| 6. Tests | 4.675 bestanden, 77 übersprungen, 876 s; schnelle Stufe auf GitHub 454 s. 407 Zugriffe auf private Namen in 73 Testdateien. 3 handgeführte Verzeichnisse. 118 Rechenminuten auf GitHub je Schritt | Zahl der Tests wächst; Zugriffe und Verzeichnisse bleiben; 118 Minuten je Bündel von Schritten |
| 7. Dokumentation | bis zu 3.033 Zeilen Lesestoff für eine kleine Änderung (Obergrenze; 1.681 davon sind das README, das nur aktuell zu halten ist); Projektstand an 7 Stellen | Projektstand an 1 Stelle; kürzerer Lesepfad in Teilen |
| 8. Code ohne Nutzer | rund 3.000 Zeilen behaltene Bausteine, 660 Zeilen Nachweise für Modellaufrufe. Sonst nur wenige kleine Funktionen ohne Aufruf; 94 % der Zeilen führt die Suite aus (Unterprogramme nicht mitgezählt) | bleibt: Die Nachweise braucht C2.4, über die Bausteine entscheiden spätere Schritte |

Für abgeleitete Werte fehlt die Zahl der Verfahren zum Aktuellhalten. Für die Tests wurden private Zugriffe
und betroffene Dateien gezählt. Der Anteil betroffener Testfälle wurde nicht ermittelt.

**Sechs typische Änderungen.** Für die „geänderte Schutzregel“ aus dem Auftrag steht das Beispiel eines neuen
Sperrgrunds. Die Aufschlüsselung nach Dateien, Tests, Verzeichnissen und Dokumenten ist unvollständig.

| Änderung | Heute, am Beispiel | Nach dem Plan |
|---|---|---|
| Neue Quelle | 9 und 10 Dateien (PR #129, #131); Angaben zu Anbietern in 14 Tabellen | unverändert; Verbesserung erst mit dem Konnektorverzeichnis (R1) |
| Neuer Schemaschritt | Schritt 17: 15 Dateien, davon 6 bestehende Testdateien | bestehende Testdateien 0 bis 1 (geschätzt), wenn vorher das Verfahren repariert wird |
| Neue Liste in der Redaktion | Artikelliste: 3 Quelldateien und ein Test; Blättern jedes Mal neu geschrieben | gemeinsamer Helfer |
| Neuer Ausgabeweg | 21 Dateien (PR #184) | gleich viele; ein vergessenes Feld fällt durch einen Test auf |
| Neuer Sperrgrund | meist 2 bis 3 Stellen, bis zu 7 | etwa 1, dazu die Meldung |
| Neues Feld an einer Aussage | 19 Dateien (Commit `0f9d291`) | gleich viele; ein vergessenes Feld fällt durch einen Test auf |

## 3. Wo die Kompliziertheit sitzt

**Eine Regel, viele Fassungen.** Ob etwas verborgen ist, entscheiden gute gemeinsame Funktionen. Die Lücken
entstehen dort, wo eine Stelle sie nicht fragt oder die Bedingung selbst hinschreibt. Deshalb hilft kein neues
Modul, sondern: die vorhandenen Funktionen überall fragen und die eine echte Doppelung auflösen.

**Wortlaut statt Bedeutung.** Der Vergleich mit gesperrten Wortlauten sucht Zeichen für Zeichen im Rohtext, und nur
in den Passagen eines Artikels. Alles, was den Satz leicht verändert oder an anderer Stelle trägt, geht durch. Das
ist die gemeinsame Ursache von acht Funden.

**Verbindungen statt Prüfungen.** Langsam sind die Seiten vor allem, weil sie Datenbanken immer neu öffnen: im
Versuch 5.149-mal für eine Artikelseite mit 30 zitierten Aussagen. Mit drei gehaltenen Verbindungen zeigte sie
auf einem kleinen Bestand dasselbe in 0,3 statt 5,5 Sekunden, ohne eine Prüfung wegzulassen. Gibt es eine öffentliche
Wissensdatenbank, waren es 2,4 statt 5,8 Sekunden, weil die Sperrfragen diese Datenbank weiter jedes Mal öffnen; auch
diese Verbindung gehört deshalb zu Paket 15, ihr Gewinn ist nicht gemessen. Für den Lauf ohne öffentliche
Wissensdatenbank nennt der Plan ein anderes Wertepaar. Ob die Bedingungen übereinstimmten, ist noch zu klären.

**Verfahren.** In den Bausteinen B2 bis B6 kamen auf eine Zeile Code rund 0,4 Zeilen Tests, in den
Korrekturschritten 1,5 bis 3,5. Die Regel, dass bestehende Tests unverändert bleiben, steht nur in einem Auftrag.
Jeder Schritt zahlt den vollen Nachweis einzeln.

**Was absichtlich bleibt.** Die doppelte Lesung der Sperren, der vollständig frische Export, die drei Exportarten,
die Schemakette, die Zählung der Ausgabewege: Jedes davon schützt etwas, und keine Vereinfachung fand einen Ersatz
mit gleichem Nachweis.

## 4. Was bei wachsendem Bestand geschieht

### 4.1 Messung

Lokal auf einem MacBook mit erzeugten Beständen aus 10.000 und 100.000 Dokumenten mit je einer Aussage und wenigen
Sperren. Jede Seite und jedes Kommando lief in einem eigenen Programmstart; angegeben ist der mittlere Wert, bei
langen Vorgängen der einzige. Zeitweise liefen kleine Versuche von bis zu drei Agenten daneben; die Werte sind daher
Größenordnungen. Eine Zuordnung der Messungen zu allen 30 GET-Adressen fehlt. Für `/faelle`, `/exporte`,
`/dossiers` und `/recherche/freigaben` etwa weist die Tabelle keine eigenen Zeiten aus. Die rund eine Sekunde
für Übersicht und Prüfliste ist ein Ziel für die ganze Seite. Die 0,5 s im Prototyp betreffen nur den Aussagenteil.

| Vorgang | 10.000 | 100.000 | Speicher bei 100.000 |
|---|---|---|---|
| **Redaktion, Arbeitsbereich** | | | |
| Übersicht | 6,8 s | 76,3 s | 488 MB |
| Prüfliste | 6,7 s | 76,1 s | 485 MB |
| eine Aussage | 43 ms | 74 ms | 72 MB |
| Artikelliste | 3 ms | 1,1 s | 167 MB |
| Artikel mit 10 Passagen | 1,9 s | 2,0 s | 76 MB |
| eine Passage prüfen | 1,9 s | 2,0 s | 73 MB |
| Artikelvorschau | 793 ms | 804 ms | 73 MB |
| Seite vor dem Export (Entwurf) | 529 ms | 539 ms | 73 MB |
| Fall mit 50 Dokumenten | 15 ms | 16 ms | 71 MB |
| Themen | 7,4 s | 14,9 s | 75 MB |
| Thema mit 10 Aussagen | 376 ms | 388 ms | 72 MB |
| Thema mit 2.000 Aussagen | 89,7 s | 92,7 s | 92 MB |
| Recherche ohne Suchwort | 512 ms | 1,8 s | 75 MB |
| Suche in Dokumenten | 952 ms | 6,1 s | 632 MB |
| Suche in Aussagen | 4,5 s | 10,2 s | 76 MB |
| erste Suche in Aussagen nach einer Änderung | 16,9 s | 86,1 s | 485 MB |
| Geteilt | 8 ms | 1,1 s | 167 MB |
| Sammlungen | 4 ms | 1,1 s | 167 MB |
| neue Aussage anlegen und bestätigen | 48 ms | 60 ms | 64 MB |
| **Redaktion, öffentlicher Bereich** | | | |
| Quellen | 238 ms | 1,2 s | 381 MB |
| Quellensuche | 1,3 s | 11,6 s | 942 MB |
| Suche in Dokumenten | 396 ms | 4,2 s | 630 MB |
| **Kommandozeile** | | | |
| `knowledge show` | 364 ms | 370 ms | 62 MB |
| `claim list` | 7,7 s | 74,0 s | 473 MB |
| `knowledge verify` | 34,2 s | 6,0 min | 507 MB |
| Vorschau von `knowledge prune` | 14,4 s | 2,4 min | 187 MB |
| `originals list` | 261 ms | 850 ms | 325 MB |
| `originals verify` | 2,3 s | 33,2 s | 649 MB |
| `documents status` | 24,1 s | 19,6 min | 627 MB |
| `documents search` | 335 ms | 3,4 s | 359 MB |
| `case show` mit 50 Dokumenten | 244 ms | 240 ms | 59 MB |

**Artikelliste, Geteilt und Sammlungen sind zwischen den beiden Spalten
nicht vergleichbar:** Im großen Bestand liegen zwei Artikel, der längste mit 600.000 Zeichen, im kleinen lag
beim Messen keiner. Mit einem kurzen Artikel brauchte die Artikelliste dort 89 ms.
Auch die Seiten „Geteilt“ und „Sammlungen“ prüfen bei jedem Aufruf die Texte aller Artikel. Ihre Kosten wachsen also
mit den Artikeln, nicht mit den Dokumenten. Das fiel erst bei dieser Messung auf und ist nicht gegengeprüft; Paket 16
nimmt es mit. Die Seite vor dem Export wurde an einem Entwurf gemessen, also ohne die volle Prüfung eines Exports.

### 4.2 Was zuerst bricht (Teil C, Frage 1)

Die Werte für 500.000 sind **hochgerechnet**, nicht gemessen: auf einer Geraden durch die beiden Messpunkte, nur bei
`documents status` quadratisch.

| Rang | Vorgang | 100.000 gemessen | 500.000 hochgerechnet | Wird gelöst durch |
|---|---|---|---|---|
| 1 | `documents status` | 19,6 min | mehrere Stunden (quadratisch) | Paket 5 (wert-listen-3); wächst dann linear weiter |
| 2 | volle Bestandsprüfung (`knowledge verify`) | 6,0 min | rund 30 min | läuft selten; wächst weiter |
| 3 | Vorschau von `knowledge prune` | 2,4 min | rund 12 min | Paket 11 in Teilen; wächst weiter |
| 4 | erste Suche in Aussagen nach einer Änderung | 86,1 s | rund 7 min | nach Paket 16 messen |
| 5 | Übersicht, Prüfliste | 76,3 s | rund 6 min | Paket 16 |
| 6 | `claim list` | 74,0 s | rund 6 min | Paket 15 in Teilen |
| 7 | `originals verify` | 33,2 s | rund 3 min | läuft selten; wächst weiter |
| 8 | Themen | 14,9 s | rund 50 s | Paket 13 und 15 in Teilen |
| 9 | Quellensuche im öffentlichen Bereich | 11,6 s und 942 MB Speicher | rund 60 s und mehrere GB | **nicht gelöst:** Paket 13 senkt die Kosten, sie wachsen weiter |
| 10 | Suche in Aussagen | 10,2 s | rund 40 s | Paket 13 in Teilen |
| 11 | Suche in Dokumenten | 6,1 s | rund 30 s | kein Paket; wächst weiter |

**`documents status` wächst quadratisch:** zehnmal so viele Dokumente, 49-mal so lange. Die Suche nach der Kennung eines
Abrufs liest für jedes Dokument die ganze Tabelle (wert-listen-3). Mit der vorgesehenen kleinen Korrektur, in der Kopie
ausprobiert, fielen 19,6 Minuten auf 2,4 Minuten. Sie kommt deshalb schon mit Paket 5.

**Eine Themenseite wächst mit dem Thema, nicht mit dem Bestand:** Sie zeigt alle Aussagen auf einmal und brauchte bei
2.000 Aussagen rund 93 Sekunden. Paket 16 blättert auch sie.

Die Quellensuche ist damit die Grenze, für die der Plan keine vollständige Antwort hat. Ein Suchserver war als Lösung
ausgeschlossen. Auch die semantische Suche liest bei jeder Frage alle Vektoren; dazu gibt es keinen Vorschlag.

### 4.3 Schaden und Wiederherstellung (Teil C, Frage 2)

- **Fehler bei `originals verify`.** Ein fehlerhaftes Original (`FAIL`), eine verwaiste Datei (`ORPHAN`) oder
  eine unbekannte Datei (`UNKNOWN`) können denselben Fehlerstatus ergeben. Diese Meldungen belegen für sich
  keinen Schaden an `index.sqlite3`. Ein fehlender oder unlesbarer Index ist gesondert zu untersuchen. Ohne
  `--workspace` prüft das Kommando die Originale des öffentlichen Bereichs. `documents rebuild-index` betrifft
  den getrennten Suchindex.
- **Beschädigte Datenbank.** Widersprechen sich die beiden Lesungen der Sperren, lehnt das Programm ab.
  Eine vollständige Integritätsprüfung fehlt. `knowledge verify` kann bei Schäden selbst abbrechen (Paket 12).
- **Wiederherstellung.** Eine ältere Sicherung kann frühere Rechte wiederherstellen. `originals verify --repair`
  erneuert die Löschkennung und prüft Originale. Es holt keine Sperre, Löschung, beendete Teilung oder widerrufene
  Freigabe nach. Vor jeder Nutzung den aktuellen, getrennt aufbewahrten Stand abgleichen (Paket 17).
- **Stromausfall:** Der Ordner eines neuen Originals ist nicht gesichert (Paket 11). Auf macOS erzwingt das Programm
  das Schreiben nicht bis auf das Medium; das bleibt eine benannte Grenze.
- **Programm mitten im Schreiben beendet (öffentlicher Bereich):** Danach lehnen alle Arbeitsbereiche ab und melden,
  die Sperren seien nicht lesbar. Daten gehen nicht verloren. **Ausweg:** alle anderen Programme schließen und einmal
  `knowledge verify` **ohne** `--workspace` ausführen; das stellt den letzten gespeicherten Stand wieder her (auf einem
  erzeugten Bestand ausprobiert). Deshalb keine Sicherung zurückspielen (Pakete 1 und 12).

### 4.4 Was eine Änderung in einem Jahr kostet, wenn nichts geschieht (Teil C, Frage 3)

Eine **Einschätzung**, keine Messung. Der Aufwand je Änderung steigt weiter, weil jede neue Schutzregel an mehreren
Stellen ansetzt und jeder Schemaschritt die Tests der vorigen ändert. Die Läufe stoßen an Grenzen: Der Docling-Lauf
braucht 87 % seiner Zeitgrenze, die schnelle Stufe brauchte auf GitHub innerhalb eines Tages 454 statt 270
Sekunden; ein Teil davon liegt vermutlich an langsameren Rechnern.
Ohne gebündelte Abnahmen kosten fünf Schritte 590 Rechenminuten. Am teuersten wäre, dass Lücken wie die aus
Abschnitt 1 weiter von Hand gefunden werden müssen, weil kein Test eine vergessene Stelle meldet.

## 5. Die vier Prüfaufträge

### Prüfauftrag 1: Sperre, Löschung und Dokumentindex

**Empfehlung: Das ist eine Lücke, und `block --delete` soll auch den Suchindex leeren** (Paket 11). Eine geschriebene
Garantie für genau diesen Fall gibt es nicht: ADR-080 handelt vom Löschen eines Originals, und `docs/documents.md`
beschreibt das heutige Verhalten offen. Der Inhaltsvertrag (ADR-080, Abschnitt 4) und das Glossar legen aber nahe, dass
abgeleiteter Text beim Löschen verschwindet. Das ist eine Auslegung, die du bestätigst. Danach gilt eine Tabelle:

| Vorgang | Wirkung |
|---|---|
| `knowledge block text_version` | Die Textfassung bleibt gespeichert. Die Suche zeigt sie nicht. Die Verarbeitung für den Index ist heute weiter möglich (Entscheidung 8). |
| `knowledge block text_version … --delete` | Ziel von Paket 11 ist, zusätzlich betroffene Abschnitte und Vektoren zu entfernen und die Neuerzeugung zu verhindern. Einträge im Entitätsspeicher, ältere Berichte und Analysedateien sind davon nicht erfasst. |
| `originals delete` | Entfernt einen Abruf. Weitere zulässige Kopien können das Original und abgeleitete Inhalte je Bereich weiterhin tragen (ADR-080). Umschreibungen, Exporte, Pakete und Sicherungen bleiben gesondert zu behandeln. |

Die Tabelle bezieht sich auf eine Textfassung und einen Originalabruf. Das Sperren einer Aussage oder eines
einzelnen Belegs hat einen anderen Umfang. **Empfehlung zu Entscheidung 8.** Nur bei belegter Erlaubnis für den
jeweiligen Zweck weiterverarbeiten. Die 26 betroffenen Testfälle beschreiben den Änderungsaufwand.
Heute zeigt `graph show` Zitate aus gesperrten Originalen. Bis Paket 8 solche Originale nicht mit `graph import`
aufnehmen. Auch `documents status --json` nennt noch den Dateinamen (Paket 8).

### Prüfauftrag 2: Marken und Zitate

**Empfehlung: Text in Anführungszeichen innerhalb einer Quellenmarke muss Teil des geprüften Zitats sein**; sonst wird
die Marke abgelehnt. Freier angezeigter Text ohne Anführungszeichen bleibt erlaubt. Dieselbe Regel gilt im
Fallbericht. Die Prüfung zeigt weiter nur, dass die Quelle den Wortlaut enthält, nicht dass er die Aussage stützt. Eine
Formatvorlage allein, die angezeigten Text anders aussehen lässt, verspricht nichts. Rohe Marken in Titeln, Kopfdaten und Linktexten und Marken mit unsichtbaren
Zeichen werden abgelehnt (Paket 9). Ältere Meldungen nennen künftig die Stelle statt des Wortlauts. Bestehende
Freigaben können dadurch verfallen (Entscheidung 7).

### Prüfauftrag 3: eine Stelle für Markenregeln, eine Veröffentlichungsgrenze

**Empfehlung: kein gemeinsames Inhaltsmodell, sondern eine gemeinsame Regel.** Alle veröffentlichten Felder laufen
durch dieselbe Prüfung, die zwei Ausgabefunktionen werden eine, und ein Test mit einem Markierungswort je Feld findet
Vergessenes (Pakete 2, 9 und 10). Ein Umbau der ganzen Exportabfolge würde den am stärksten geschützten Code bewegen
und keine Lücke schließen; ein Versuch brach einen bestehenden Test.

### Prüfauftrag 4: Integrität und Lesbarkeit der Sperrdaten

**Empfehlung:**

1. „Im Zweifel ablehnen“ heißt: ablehnen, wenn eine Anweisung fehlschlägt oder die zwei Lesungen sich widersprechen.
   „Nachweislich unversehrt“ wird nicht je Frage versprochen, sondern durch eine Prüfung auf Verlangen und vor jedem
   Export an Dritte (Paket 12). Der Satz im README wird entsprechend genauer.
2. Beide Lesungen bleiben, wie sie sind.
3. Den gleichzeitigen Verlust aus Tabelle und Index, etwa durch eine alte Sicherung, erkennt nur ein Nachweis
   außerhalb des zurückgespielten Bestands. Fehlt der aktuelle Nachweis, bleiben betroffene Daten bis zum
   Abgleich gesperrt (Paket 17, Entscheidung 12).
4. Vorgezogen aus Schritt D werden die Integritätsprüfung (Paket 12) und, wenn du zustimmst, die Liste außerhalb der
   Datenbank (Paket 17). Der Rest von Schritt D bleibt dort.
5. Widersprechen sich zwei gespeicherte Angaben, wird abgelehnt. Die Meldung nennt künftig die beschädigte Datei und
   das Prüfkommando, nicht mehr pauschal den Speicher der Originale (Paket 12).
6. Das Programm repariert eine beschädigte Datenbank nicht selbst. Nur nach Diagnose eine geeignete Sicherung
   wiederherstellen und die in Abschnitt 4.3 genannten Einschränkungen abgleichen.
7. Der zusätzliche Zählvergleich über den dritten Index wird nicht gebaut: Die Integritätsprüfung findet dieselben 16
   von 32 Fällen.
8. **Offen:** ob auch Erlaubnisse, Teilungen und Freigaben je Frage zweimal gelesen werden müssten. Das wurde nicht
   untersucht. Vor Paket 12 diese Speicher und die Folgen einer fehlerhaften Lesung einzeln bewerten.

## 6. Übrige zurückgestellte Punkte

| Punkt | Entscheidung |
|---|---|
| Übersicht und Prüfliste | Paket 16; die Vorlage vom 11.12. setzte sich in den Grundzügen durch, mit frischer Prüfung jeder gezeigten Zeile |
| K3b | jetzt möglich in enger Form, Paket 15 |
| Stand geteilter Grundlagen je Aussage (`_basis_now`) | offen: acht Aufrufstellen, keine Messung, kein Entwurf |
| Ablehnung bei fehlender Textfassung | erledigt, der Test besteht seit dem 10.12.; für die drei übrigen Stellen dieses Punkts (Schließen der öffentlichen Datenbank, Größe der Portion, Belege auf zwei Textfassungen) fehlt weiter ein Test |
| Fortschritt einer Sammlung | nebenbei, mit den Meldungen |
| Gemischte Kennungen in `usable_claims`; strengere Regel beim Teilen | bleibt, wird dokumentiert |
| Zwei übersprungene T6-Tests | nicht einfach entfernen; die Nachweise fehlen zum Teil (Pakete 4 und 16) |
| Suchwort `4711` in einem Test; 100-ms-Tests nach Uhrzeit statt Rechenzeit | Paket 4, mit Zustimmung |
| Vergleich des temporären Ordners im Chrome-Test | bleibt: volle Läufe nacheinander |
| Reste der Docling-Prüfung (A1 bis A13) | angenommen für die persönliche Nutzung |
| Reste der Markenprüfung | ein Test wird eindeutig (Paket 4), eine Marke in einer Linkadresse wird abgelehnt (Paket 9), der Rest bleibt |
| K3a-Messwerkzeuge | bleiben bis zur Abschlussabnahme, danach zum Teil archivieren |

## 7. Vergleich mit früheren Prüfungen

**Durchgang vom 10.12.** Umgesetzt sind die Teststufen, das Entfernen der eingefrorenen Bausteine und der Umbau der
verborgenen Wortlaute. Bestätigt sind die eine Entscheidung „verborgen“ (A, kleiner als damals gedacht), die
Verbindung je Aufruf (C) und die Testregel (F). **Nicht bestätigt** sind die Schleuse mit drei Parametern (B: ein
falscher Parameter würde still schwächen), das Teilen von `store.py` (E) und die Fehlerkennungen als eigener Umbau
(G). Der Nachweis außerhalb der Datenbank wird übernommen, als Liste statt als Zähler. Die Stapelabfragen (D)
stecken zum Teil in Paket 15. Von den Paketkreisen (H) ist das Eingefrorene entfernt, kleine Verschiebungen kommen
später. Dokumentation und Abläufe (I) sind zum Teil in den Paketen 1 und 4; die Teilung des README bleibt eine eigene
Entscheidung.

**Audit II vom 28.11., offene Reste:**

| Befund | Stand |
|---|---|
| B-12: verschobener Exportordner gilt als „betroffen“ | offen, Paket 10 |
| B-20: feindlicher Inhalt in Exporten | hält heute, aber ohne Test; erster Schritt von Paket 9 |
| B-26: Härtung der Redaktion | offen, Paket 5 |
| B-25: Lesen vermerkt einen Entzug im Namen der lesenden Person | Paket 3 nennt das System; die Trennung bleibt bei Schritt D |
| B-27: Statustabelle zu ADR-061 und ADR-069 | Paket 1 |
| B-28, B-30: Schwachstellen in Programmbibliotheken | Abfrage nur von Hand, zuletzt am 28.11.; sie wird vor Paket 1 wiederholt. Neuere Fassungen der Bibliotheken kommen mit K4 |
| B-16: Rechte, die Module selbst ausstellen | später, mit den Rollen |
| B-21: Protokoll der Modellaufrufe | erster Schritt von C2.4 |
| B-24: Unveränderlichkeit von Aussagen und Belegen | Schritt D; bis dahin schützt nur das Programm |
| B-09: Dauer der Schreibsperren | vor und nach Paket 15 messen |
| K4: Abnahme mit echten Dokumenten und P1 bis P7 | offen, eine Abschlussabnahme |

## 8. Vorgehen und Grenzen

**Vorgehen.** Verzeichnis der Zusagen (390 Einträge, 56 Ergänzungen, dazu alle Kommandos und Adressen); 15 Felder mit
139 Befunden. Je Befund eine Prüfung der Tatsache und eine des Vorschlags gegen die Zusagen. Für sieben Knoten
je drei unabhängige Entwürfe, für Verbindungen zwei. Vergleich und Gegenprüfung, Messung, vier Nachsuchen und
eine unabhängige Durchsicht von Bericht und Plan mit 62 eingearbeiteten Anmerkungen. Von 60 Entwurfsschritten hielten
8 unverändert, 49 mit Änderungen, 3 nicht. Rund 145 Agentenläufe. Rohdaten und Skripte liegen außerhalb des
Repositorys.

**Grenzen, die du kennen solltest:**

- **Abschlusskriterium offen.** Auftrag #207 verlangt zwei Runden ohne neue Funde. Nach vier Runden endete
  die Suche bei rund 145 Agentenläufen. Die 100 bis 150 Läufe im Auftrag waren eine Schätzung. Runde 3 fand
  weitere Wege für gesperrten Wortlaut nach außen, Runde 4 vier Fehler bei Fällen. Die Eigentümerin entscheidet
  über die Fortsetzung der Suche.
- **Ein Teil ist nur einmal nachgestellt.** Anhang B nennt den jeweiligen Stand. Offene Gegenprüfungen sind
  der erste Schritt des betreffenden Pakets.
- **Ein Entwurf fehlt.** Für den Knoten „Verbindungen“ wurden zwei statt drei Entwürfe verglichen; der dritte Lauf
  brach ab, weil das Guthaben aufgebraucht war.
- **Nicht auf Vereinfachung untersucht** sind der Textvergleich (`comparison/`) und die US- und
  Graph-Konnektoren. 20 von 121 Modulen kommen in keinem Befund vor, 14 davon sind Paket- oder Startdateien.
- **Echte Daten** waren nie im Spiel. Wie viele deiner Artikel eine neue Regel beträfe, ist unbekannt.
- **Der Plan als Ganzes** wurde nie gebaut. „Keine Teständerung gefunden“ ist kein Beweis.

**Ergänzende Durchsicht am 16.12.2026 mit Codex.** 15 gezielte Prüffälle auf künstlichen Daten und 36
bestehende Tests in einer Kopie. Die Prüffälle sind keine weiteren vollständigen Suchrunden. Die große
Messreihe und der vollständige Testlauf wurden dabei nicht wiederholt.

- Bei Sperre vor oder nach der Freigabe stand der wiederholte Satz in HTML und Manifest. Eine Hervorhebung
  unterbrach die gesuchte Vierwortfolge im Dateitext, während der Satz auf der Seite lesbar blieb.
- Auch ein redaktionell zurückgezogenes Zitat war bei wörtlicher Übernahme im Artikel geschützt. Eine Ausnahme
  für schon vorhandene Sperren würde das heutige Verhalten abschwächen.
- Eine verwaiste Datei genügte für einen Fehler bei intaktem Index. Eine widerrufene Recherchefreigabe galt
  nach Wiederherstellung und erfolgreichem `originals verify --repair` erneut.
- Nach Löschen einer öffentlichen Textfassung blieben vier Abschnitte im Index des Arbeitsbereichs. Beim
  separaten Versuch mit Löschung des einzigen Originalabrufs blieben keine. Den genauen Ausgangsfall
  `neue-fehler-5` vor Paket 11 abgleichen.
- Bei vollständigem Verlust einer Zeile der Wortlautmarken übersah der laufende Vergleich die Wiederholung.
  `knowledge verify` erkannte die fehlende Zeile. Diesen Fall von einer noch nicht berechneten Marke unterscheiden
  (Verzeichnis, `readme-33`, Pakete 2 und 12).
## Anhang A: Befunde der Hauptsuche

„Gegenprüfung“ betrifft die Tatsache: „berichtigt“ heißt, der Befund stimmt im Kern, Einzelheiten wurden korrigiert.
Wo die Gegenprüfung auch Art oder Schwere berichtigt hat, stehen die berichtigten Angaben.

| Kennung | Befund | Art | Priorität | Gegenprüfung | Entscheidung |
|---|---|---|---|---|---|
| aenderung-a-1 | Quellenangabe verborgener Aussagen in --json | Schutzlücke | hoch | berichtigt | Paket 8 |
| aenderung-a-2 | Wertelisten alter Schemaschritte folgen dem heutigen Code | Wachstum | mittel | bestätigt | Paket 12 (Vergleich des Schemas), Rest später |
| aenderung-a-3 | Jeder Schemaschritt ändert die Tests der vorigen | Testkopplung | mittel | berichtigt | vor dem nächsten Schemaschritt |
| aenderung-a-4 | Neue Tabelle steht in mehreren handgeführten Listen | Wachstum | mittel | berichtigt | Paket 12 in Teilen |
| aenderung-a-5 | Neues Feld an einer Aussage läuft durch viele Kopien | Doppelung | gering | berichtigt | nein: kein Gewinn für Zusagen, viel bewegter Code |
| aenderung-a-6 | Neuer Sperrgrund an bis zu sieben Stellen | Doppelung | mittel | berichtigt | Paket 14 |
| aenderung-a-7 | Schemaschritt in drei bis fünf Dokumenten | Dokumentation | gering | berichtigt | vor dem nächsten Schemaschritt |
| aenderung-b-1 | Erlaubte Adresse eines Entwurfs kommt aus dem Register | Schutzlücke | mittel | berichtigt | später: dokumentiertes Verhalten; mit dem Konnektorverzeichnis (R1) entscheiden |
| aenderung-b-2 | Neue Quelle: Angaben in 14 Tabellen | Wachstum | mittel | berichtigt | später: mit R1 |
| aenderung-b-3 | Zwei fast gleiche Adapter für Seitenquellen | Doppelung | gering | berichtigt | später: mit R1 |
| aenderung-b-4 | Blättern mehrfach geschrieben | Doppelung | mittel | berichtigt | Paket 16 |
| aenderung-b-5 | Schemaschritt braucht Testzweige im Produktcode | Testkopplung | mittel | berichtigt | vor dem nächsten Schemaschritt |
| aenderung-b-6 | Neuer Ausgabeweg wiederholt den Rahmen des Exports | Doppelung | mittel | berichtigt | nein: geschützter Code, wenig Ersparnis |
| aenderung-b-7 | Drei Fassungen für Aufträge im Hintergrund | Doppelung | mittel | berichtigt | nebenbei (Meldungen) |
| aenderung-b-8 | Verzeichnis der Ausgabewege zählt Aufrufe | Testkopplung | gering | berichtigt | bleibt: bewusster Wächter |
| aenderung-b-9 | Neue Ablehnung wird zweimal geschrieben | Wachstum | mittel | berichtigt | nebenbei: ein Test meldet fehlende Übersetzungen |
| aenderung-b-10 | README ändert sich mit 41 % der Codeänderungen | Dokumentation | gering | bestätigt | nein: folgt aus der Regel, README aktuell zu halten |
| datenschicht-1 | Ordner neuer Originale nicht gegen Stromausfall gesichert | Schutzlücke | hoch | bestätigt | Paket 11 |
| datenschicht-2 | Vorschau überschreibt Dateien in kern/ | Fehler | hoch | bestätigt | Paket 13 |
| datenschicht-3 | macOS: Schreiben nicht bis auf das Medium erzwungen | Schutzlücke | mittel | bestätigt | Paket 1 als Grenze benannt |
| datenschicht-4 | Sieben Helfer zum Sichern eines Ordners, sechs davon gleich | Doppelung | gering | berichtigt | nebenbei |
| datenschicht-5 | Zielprüfung einer Ausgabe mehrfach | Doppelung | gering | berichtigt | nein: der Schreiber prüft ohnehin; wenig Ersparnis |
| datenschicht-6 | Reihenfolge der Sperrdateien steht nirgends ganz | Dokumentation | mittel | berichtigt | Paket 15 |
| datenschicht-7 | Sperrfragen doppelt geschrieben | Doppelung | mittel | bestätigt | bleibt: zwei Lesungen sind abgenommen |
| datenschicht-8 | Zustand und Ablage im Ausgabeschreiber doppelt | Struktur | gering | berichtigt | nein: geschützter Code, wenig Ersparnis |
| datenschicht-9 | Zwei Reihenfolgen der Schutzstufen | Doppelung | gering | berichtigt | nebenbei |
| datenschicht-10 | Verzeichnis der Schreibstellen zählt Harmloses | Testkopplung | gering | berichtigt | bleibt: bewusster Wächter |
| dokument-1 | Glossar verspricht bei Sperren mehr als der Code | Schutzlücke | hoch | berichtigt | Paket 1 oder Paket 11, nach Entscheidung 8 |
| dokument-2 | Umzugsanleitung verliert Bestand | Fehler | blockierend | bestätigt | Paket 1 |
| dokument-3 | Liste von 34 falschen, veralteten oder überflüssigen Stellen | Dokumentation | mittel | berichtigt | Paket 1 |
| dokument-4 | README als Einstieg, Nutzung in Leitfäden | Struktur | mittel | berichtigt | später: eigene Entscheidung zur Form |
| dokument-5 | Ein Dokument für Zusagen und Grenzen | Dokumentation | gering | berichtigt | nein: neues handgeführtes Verzeichnis |
| dokument-6 | Test hält Kommandos und Verweise wahr | Verfahren | mittel | berichtigt | Paket 1 |
| dokument-7 | Projektstand an einer Stelle | Doppelung | mittel | berichtigt | Paket 1 |
| dokument-8 | Statustabelle der Entscheidungen | Dokumentation | mittel | bestätigt | Paket 1 |
| dokument-9 | Lesepfad 925 statt 3.033 Zeilen | Struktur | mittel | berichtigt | Paket 1 (Hinweis „nicht lesen“), Rest später |
| dokument-10 | CONTEXT.md als einziges Glossar | Doppelung | gering | berichtigt | Paket 1 in Teilen |
| einstieg-abruf-1 | scripts/text_reuse.py ohne Sperrfrage | Schutzlücke | hoch | bestätigt | Paket 8 |
| einstieg-abruf-2 | Rückgabewerte uneinheitlich | Fehler | mittel | berichtigt | nebenbei; Fehlerausgaben ohne Meldung bleiben offen |
| einstieg-abruf-3 | NeuRIS-Abruf ohne Seitengrenze | Schutzlücke | hoch | bestätigt | Paket 13 |
| einstieg-abruf-4 | Eine Angabe je Anbieter statt vieler Tabellen | Struktur | mittel | bestätigt | später: mit R1 |
| einstieg-abruf-5 | Zwei Abruffunktionen, drei Kopien der 24-Stunden-Regel | Doppelung | gering | bestätigt | Paket 13: nur die Meldung |
| einstieg-abruf-6 | Rolle von Docling neben der Textfassung | Wachstum | mittel | berichtigt | später: eigene Entscheidung |
| einstieg-abruf-7 | Schutz der Kindprozesse als eigenes Modul | Struktur | gering | berichtigt | nein: reine Verschiebung |
| einstieg-abruf-8 | Löschablauf: Importe und Journal | Struktur | gering | berichtigt | nein: kein Gewinn durch ein Verzeichnis |
| einstieg-abruf-9 | PDF-Erkennung mehrfach | Doppelung | gering | bestätigt | nebenbei |
| einstieg-abruf-10 | Code ohne Nutzer im Abruf | ohne Nutzer | gering | berichtigt | nebenbei |
| einstieg-redaktion-1 | Drei Anzeigebefunde aus der K3a-Abnahme | Fehler | mittel | bestätigt | nebenbei (Meldungen) |
| einstieg-redaktion-2 | Derselbe Fehler, drei Antworten eines Auftrags | Fehler | mittel | berichtigt | nebenbei (Meldungen) |
| einstieg-redaktion-3 | Zehn häufige Ablehnungen auf Englisch | Fehler | mittel | berichtigt | nebenbei (Meldungen) |
| einstieg-redaktion-4 | Feste Kennungen statt 232 Textmuster | Struktur | gering | berichtigt | nein: gleiches Ergebnis mit fehlenden Formen und einem Test |
| einstieg-redaktion-5 | Eine langsame Seite hält alle auf | Wachstum | mittel | berichtigt | nach Paket 16 messen |
| einstieg-redaktion-6 | Blättern: vier Rechnungen, fünf Vorlagen | Doppelung | mittel | berichtigt | Paket 16 |
| einstieg-redaktion-7 | Regeln, die nur ein Einstieg durchsetzt | Struktur | mittel | bestätigt | nebenbei, kleine Regeln |
| einstieg-redaktion-8 | Code entscheidet nach englischem Wortlaut | Struktur | mittel | berichtigt | nebenbei |
| einstieg-redaktion-9 | Anzeigetabellen doppelt | ohne Nutzer | gering | bestätigt | nebenbei |
| pakete-1 | data/ importiert documents/ gegen ADR-079 | Struktur | mittel | berichtigt | Paket 1: Ausnahme benennen; Verschieben später |
| pakete-2 | Zwölf Importe zeigen nach oben | Struktur | gering | berichtigt | später: nur bei einer ohnehin nötigen Änderung |
| pakete-3 | Importkreise | Struktur | gering | berichtigt | später, wie pakete-2 |
| pakete-4 | Nachweis der Modellläufe ist fast die Hälfte von protection.py | Struktur | mittel | berichtigt | später: mit C2.4, das ihn braucht |
| pakete-5 | Entitätsspeicher: G3 ist ohne ihn geplant | ohne Nutzer | mittel | berichtigt | später: mit G3 entscheiden |
| pakete-6 | Modellweg und US-Quellen behalten | ohne Nutzer | gering | bestätigt | bleibt |
| pakete-7 | Markenleser an falscher Stelle | Struktur | gering | berichtigt | später: wenn cases/report.py ohnehin geteilt wird |
| pakete-8 | ai/document.py gehört zu documents/ | Struktur | gering | bestätigt | später, wie pakete-2 |
| pakete-9 | Hilfetexte nennen entfernte Schnittstellen | Dokumentation | gering | berichtigt | Paket 1 und nebenbei |
| pakete-10 | Testschalter und unbenutzte Definitionen | ohne Nutzer | gering | berichtigt | nebenbei |
| regel-loeschen-1 | Dokumentindex behält und erneuert gelöschten Text | Schutzlücke | hoch | bestätigt | Paket 11 |
| regel-loeschen-2 | Entitätsspeicher und Berichte außerhalb von Sperre und Löschung | Schutzlücke | hoch | berichtigt | Paket 8 (nicht mehr gezeigt); Löschen bleibt als Grenze |
| regel-loeschen-3 | Zurückgespielte Sicherung vergisst Sperren | Schutzlücke | hoch | berichtigt | Paket 17 |
| regel-loeschen-4 | Keine Integritätsprüfung; `knowledge verify` bricht bei Schäden ab | Fehler | mittel | berichtigt | Paket 12 |
| regel-loeschen-5 | Sicherung: zwei Anleitungen, keine Prüfung danach | Verfahren | hoch | berichtigt | Paket 1, Paket 17 |
| regel-loeschen-6 | Löschregel nur für einen Teil der Spalten geprüft | Struktur | mittel | berichtigt | Paket 17 (geprüfte Tabelle) |
| regel-loeschen-7 | Zehn Texte über die Reichweite von Löschen | Dokumentation | mittel | bestätigt | Paket 1, Paket 17 |
| regel-loeschen-8 | Vier Kommandos zum Aufräumen | Struktur | mittel | berichtigt | später, Anteil am Index nach Paket 16 |
| regel-loeschen-9 | Jede Sperrfrage doppelt geschrieben | Doppelung | mittel | berichtigt | bleibt: abgenommene Gegenlesung |
| regel-loeschen-10 | Sieben Sicherungshelfer, sechs davon gleich | Doppelung | gering | berichtigt | nebenbei, wie datenschicht-4 |
| regel-marken-1 | Titel und Hilfsmittel ungeprüft | Schutzlücke | hoch | bestätigt | Paket 9 |
| regel-marken-2 | Platzhalterzeichen bricht eine Seite ab | Fehler | mittel | bestätigt | Paket 9 |
| regel-marken-3 | Betroffene Passagen werden übersehen | Fehler | mittel | bestätigt | Paket 9 |
| regel-marken-4 | README zu [[ stimmt für Linktexte nicht | Fehler | mittel | berichtigt | Paket 9 |
| regel-marken-5 | Eine Regel für alle reinen Textfelder | Struktur | hoch | berichtigt | Paket 9, Paket 10 |
| regel-marken-6 | Ein Leser für Marken statt elf Funktionen | Struktur | mittel | berichtigt | nein, außer dem gemeinsamen Ausgabeteil: meist Verschiebung |
| regel-marken-7 | Zwei Auflöser; Meldungen nennen den Wortlaut | Doppelung | mittel | berichtigt | Paket 9: Meldungen kürzen; ein Auflöser später |
| regel-marken-8 | Derselbe Text mehrfach gelesen | Wachstum | gering | berichtigt | nein: nicht als langsam gemessen |
| regel-marken-9 | Kleine Reste im Veröffentlichungsweg | ohne Nutzer | gering | bestätigt | Paket 9 nebenbei |
| regel-verborgen-1 | „Geändert“ und dann entzogen bleibt sichtbar | Schutzlücke | hoch | bestätigt | Paket 3 |
| regel-verborgen-2 | graph fragt keine Sperren | Schutzlücke | hoch | berichtigt | Paket 8 |
| regel-verborgen-3 | Eine Entscheidung je Aussage statt zweier Ketten | Struktur | hoch | bestätigt | Paket 14 |
| regel-verborgen-4 | Einzelwege lesen die Sperren je Frage | Wachstum | mittel | berichtigt | Paket 15 |
| regel-verborgen-5 | Zehn Stellen für „darf gezeigt werden“ | Struktur | mittel | berichtigt | Paket 14, nützlicher Teil |
| regel-verborgen-6 | Weitergaberegel ein zweites Mal geschrieben | Doppelung | mittel | berichtigt | Paket 14 |
| regel-verborgen-7 | Dieselbe Frage zweimal hintereinander | Doppelung | gering | berichtigt | nein: die zweite Frage ist die letzte Prüfung |
| regel-verborgen-8 | Unterschiede der Prüfstellen nirgends erklärt | Dokumentation | mittel | bestätigt | Paket 1, Paket 14 |
| test-kopplung-1 | Verzeichnis der Ausgabewege übersieht vertauschte Aufrufe | Testkopplung | mittel | berichtigt | Paket 4: im Auftrag wird jeder hinzugekommene und entfallene Aufruf genannt |
| test-kopplung-2 | Tests bleiben grün, wenn Code umzieht | Testkopplung | hoch | berichtigt | Paket 4 |
| test-kopplung-3 | T12 ins Repository | Verfahren | hoch | berichtigt | Paket 4 |
| test-kopplung-4 | store.py teilen: welche Tests | Testkopplung | gering | berichtigt | nein, mit der Teilung |
| test-kopplung-5 | Welche Erwartungen einer Entscheidungsstelle im Weg stehen | Testkopplung | gering | berichtigt | Eingang für Paket 14 und Paket 15 |
| test-kopplung-6 | Testzweige für alte Schemaversionen | Struktur | mittel | berichtigt | vor dem nächsten Schemaschritt |
| test-kopplung-7 | Fehlerkennungen ohne Teständerung möglich | Testkopplung | gering | bestätigt | nein, wie einstieg-redaktion-4 |
| test-kopplung-8 | Aufzeichnung der Kommandozeile kürzen | Testkopplung | gering | bestätigt | nein: verbraucht eine Zustimmung ohne Nutzen |
| test-kopplung-9 | Gemeinsame Testhilfen in eigene Dateien | Struktur | mittel | bestätigt | später: erst nach der Regel aus Paket 4 |
| test-kopplung-10 | Tests, die vom Zufall oder Rechner abhängen | Testkopplung | mittel | berichtigt | Paket 4, zwei davon |
| test-verfahren-1 | Nachweis und gemergter Stand nicht verbunden | Verfahren | hoch | berichtigt | Paket 4 |
| test-verfahren-2 | T12 nur in einem Auftrag | Verfahren | hoch | berichtigt | Paket 4 |
| test-verfahren-3 | Ein schweres Verfahren für alles | Verfahren | hoch | berichtigt | Paket 4 |
| test-verfahren-4 | Schnelle Stufe wächst; Liste ungeprüft | Fehler | mittel | berichtigt | Paket 4 |
| test-verfahren-5 | Welche langsamen Tests welche Regel halten | Verfahren | mittel | bestätigt | Paket 4: Schutzänderungen laufen immer ganz; keine eigene Karte |
| test-verfahren-6 | Docling-Lauf bei 87 % der Zeitgrenze | Wachstum | mittel | bestätigt | Paket 4 |
| test-verfahren-7 | Drei volle Läufe je Schritt | Wachstum | mittel | berichtigt | Paket 4: gebündelt |
| test-verfahren-8 | Läufe aufteilen | Wachstum | gering | bestätigt | später: erst wenn die Zeit drückt |
| test-verfahren-9 | Netzsperre und Zeitgrenze fehlen | Verfahren | hoch | berichtigt | Paket 4 |
| test-verfahren-10 | Reste in Abläufen und Etiketten | ohne Nutzer | gering | berichtigt | Paket 4 nebenbei |
| veroeffentlichen-1 | Fallseite nennt gesperrte Originale | Schutzlücke | hoch | berichtigt | Paket 8 |
| veroeffentlichen-2 | Getippte Quellenangabe gilt als technisch geprüft | Schutzlücke | hoch | berichtigt | Paket 10 |
| veroeffentlichen-3 | Falltexte und Sammlungstitel ungeprüft | Schutzlücke | hoch | berichtigt | Paket 9, Paket 10 |
| veroeffentlichen-4 | Freigegebene Pakete nie als betroffen gemeldet | Schutzlücke | hoch | bestätigt | Paket 10 in Teilen: veränderte Dateien weiter nicht |
| veroeffentlichen-5 | Ein Freigabeschritt für drei Exporte | Doppelung | mittel | berichtigt | nein: geschützte Abfolge, ein Versuch brach einen Test |
| veroeffentlichen-6 | Verlaufsbeleg rechnet mehr als nötig | Wachstum | mittel | bestätigt | später: zuerst erneut prüfen |
| veroeffentlichen-7 | Seitenbau über private Helfer | Struktur | gering | berichtigt | nein: kein Gewinn für Zusagen |
| veroeffentlichen-8 | Zweite Exportstufe auf vorhandenen Stationen | Struktur | mittel | bestätigt | Produktschritt nach Paket 10 |
| wert-listen-1 | Aussagensuche verliert Treffer still | Fehler | hoch | bestätigt | Paket 13 |
| wert-listen-2 | /themen zählt Gesperrtes | Fehler | mittel | bestätigt | Paket 13 |
| wert-listen-3 | Nachschlagen nach Kennung geht durch die Tabelle | Wachstum | hoch (nach der Messung) | bestätigt | Paket 5 |
| wert-listen-4 | Aussagen und Stände werden doppelt gelesen | Doppelung | mittel | berichtigt | Paket 15 |
| wert-listen-5 | Erlaubnisse je Aussage statt je Original | Wachstum | mittel | berichtigt | Paket 15 |
| wert-listen-6 | Übersicht und Prüfliste rechnen alles | Wachstum | hoch | berichtigt | Paket 16 |
| wert-listen-7 | Aussagenindex wird ganz neu gebaut | Wachstum | mittel | berichtigt | nach Paket 16 messen |
| wert-listen-8 | Drei Seiten rechnen volle Ansichten | Wachstum | mittel | bestätigt | Paket 13 in Teilen |
| wert-listen-9 | Quellensuche liest die ganze Tabelle | Wachstum | mittel | bestätigt | Paket 13 kleine Form; wächst weiter |
| wert-listen-10 | Löschen fragt nach jeder Textfassung | Wachstum | mittel | berichtigt | Paket 11 |
| wert-speicher-1 | Letzte Prüfung wartet auf sich selbst | Fehler | gering | berichtigt | Paket 3 |
| wert-speicher-2 | Eine Verbindung je Aufruf | Struktur | hoch | berichtigt | Paket 15, erste Stufe |
| wert-speicher-3 | store.py in sechs Module | Struktur | mittel | berichtigt | nein: verschiebt nur |
| wert-speicher-4 | Neue Datenbank aus einem Schematext | Wachstum | gering | berichtigt | nein: Schema stünde doppelt |
| wert-speicher-5 | verify vergleicht 38 von 182 Auslösern | Struktur | hoch | berichtigt | Paket 12 |
| wert-speicher-6 | Handgeführte Tabellenlisten | Wachstum | mittel | bestätigt | Paket 12 in Teilen |
| wert-speicher-7 | 54 Zugriffe von außen auf Privates | Struktur | mittel | berichtigt | Paket 14 bremst das Wachstum; kein eigener Umbau |
| wert-speicher-8 | Sechs Testzweige im Produkt | Testkopplung | mittel | berichtigt | vor dem nächsten Schemaschritt |

## Anhang B: Funde der Nachsuche

| Kennung | Befund | Priorität | Entscheidung | Nachweis |
|---|---|---|---|---|
| neue-fehler-1 | Störung wird als dauerhafter Entzug vermerkt | hoch | Paket 3 | erneut nachgestellt am 16.12. |
| neue-fehler-2 | Große Exporte scheitern immer | hoch | Paket 3 | nachgestellt |
| neue-fehler-3 | Beendeter Schreiber sperrt alle Arbeitsbereiche | hoch | Paket 1 (Ausweg), Paket 12 | nachgestellt |
| neue-fehler-4 | Zitierte Aussage mit gesperrtem Satz wird exportiert | blockierend | Paket 2a | zweimal nachgestellt |
| neue-fehler-5 | Öffentlich gelöschter Text bleibt im Index des Arbeitsbereichs | hoch | Paket 11 | einmal, Löschart noch abzugleichen |
| neue-fehler-6 | Verborgener Verlaufsbeleg nennt Vorschrift | gering | Paket 8 | nachgestellt |
| r2-1 | Hervorhebung oder andere Schreibweise umgeht den Vergleich | hoch | Paket 2c | zweimal nachgestellt |
| r2-2 | Gelöschtes öffentliches Dokument kommt beim Sammeln wieder | gering | Entscheidung 9 | einmal |
| r2-3 | Sehr lange Artikel: Formular nicht lesbar | gering | Paket 5 | einmal |
| abdeckung-1 | Zweite Redaktion sperrt die erste aus | hoch | Paket 5 | einmal |
| abdeckung-2 | robots.txt mit Umlauten wirkungslos | hoch | Paket 5 | einmal |
| abdeckung-3 | Viele Leerzeichen halten den Verlauf auf | hoch | Paket 5 | einmal |
| abdeckung-4 | exporte/ nicht von Git ignoriert | gering | Paket 5 | einmal |
| abdeckung-5 | Fremdes Zeichen im Formularschlüssel: Serverfehler | gering | Paket 5 | einmal |
| abdeckung-6 | Umlaute auf der Seite „Original“ falsch | gering | Paket 5 | einmal |
| abdeckung-7 | Protokolleinstellung ohne Wirkung | gering | später | einmal |
| abdeckung-8 | Uhrzeiten in UTC ohne Hinweis | gering | später: Zeitzone entscheiden | nur gelesen, nicht nachgestellt |
| abdeckung-9 | Komprimierte Antwort als Dokument gespeichert | gering | Paket 5 | einmal |
| abdeckung-10 | Große HTML-Tabellen quadratisch | gering | später, mit dem Dokumentindex | einmal |
| abdeckung-11 | Dateirechte hängen vom ersten Kommando ab | gering | Paket 5 | einmal |
| r3-wege-1 | Fehlender Schlusspunkt umgeht Sperre und Löschung | hoch | Paket 2b | zweimal nachgestellt |
| r3-wege-2 | Gesperrtes Zitat über andere Aussage oder verkürzte Marke | hoch | Paket 2d, Entscheidung 2 | zweimal nachgestellt |
| r3-wege-3 | Teilung trägt gesperrten Wortlaut weiter | hoch | Paket 2d | zweimal nachgestellt |
| r3-wege-4 | Manifest bestreitet geteilte Inhalte zu Unrecht | hoch | Paket 2d (nur der Satz; die Grenze ist angenommen) | berichtigt |
| r3-wege-5 | Sperre eines Zitats erreicht Dokument, Paket und Modell nicht | hoch | Pakete 2 und 6, Entscheidung 2 | zweimal, Kopie für Dritte und Modell einmal |
| r3-wege-6 | Kommentare zeigen gesperrten Wortlaut | gering | Paket 2d | zweimal |
| r3-alltag-1 | Zweites Hochladen macht Exporte „betroffen“ | hoch | Paket 6 | berichtigt |
| r3-alltag-2 | Korrigierte Fassung ersetzt sofort, ohne Warnung | hoch | Paket 6, Entscheidung 5 | berichtigt: die Wirkung ist gewollt |
| r3-alltag-3 | Artikel nach einer Sperre nicht bearbeitbar | hoch | Paket 6 | zweimal nachgestellt |
| r3-alltag-4 | Hilfsmittel nicht leerbar | hoch | Paket 6 | zweimal nachgestellt |
| r3-alltag-5 | Prüfseite verschweigt geteilte Aussagen | hoch | Paket 6 | zweimal nachgestellt |
| r3-alltag-6 | Zitat mit Tippfehler ohne Fall nicht ersetzbar | gering | Paket 6 | berichtigt |
| r3-alltag-7 | „Weitergabe“ bei internen Dokumenten falsch | hoch | Paket 6 | zweimal nachgestellt |
| r3-alltag-8 | Hochgeladene Datei gilt als „abgerufen“ | hoch | Paket 6 | zweimal nachgestellt |
| r3-alltag-9 | Formular bietet unmögliche Schritte an | gering | Paket 6 | berichtigt |
| r3-alltag-10 | Arbeitsliste führt nicht zum betroffenen Artikel | gering | Paket 6 (ein Test) | bestätigt |
| r3-alltag-11 | Import ersetzt neuere Version ohne Hinweis | gering | Paket 6 | bestätigt |
| r3-alltag-12 | Leere Datei gilt als bereit | gering | Paket 6 | bestätigt |
| r3-reste-4 | documents status --json nennt Dateinamen | hoch | Paket 8 | einmal |
| r3-reste-8 | Marke in einer Linkadresse zählt als Beleg | gering | Paket 9 | einmal |
| r4-faelle-1 | Neuere Fassung, Fall bleibt still auf der alten | hoch | Paket 7 | einmal |
| r4-faelle-2 | Sammelbestätigung bestätigt Abgelehntes | hoch | Paket 7 | erneut nachgestellt am 16.12. |
| r4-faelle-3 | Frühere Fassung entwertet unveränderte Belege | hoch | Paket 7 | einmal |
| r4-faelle-4 | Gesperrtes Dokument bricht den Sammellauf ab | hoch | Paket 7 | einmal |
| messung-1 | Themenseite zeigt alle Aussagen auf einmal: 93 s bei 2.000 | mittel | Paket 16 | einmal gemessen |
| messung-2 | „Geteilt“ und „Sammlungen“ lesen die Texte aller Artikel | mittel | Paket 16 | einmal gemessen |

## Anhang C: Verzeichnis der Zusagen

Eigene Datei: [vereinfachungsaudit-zusagen.md](vereinfachungsaudit-zusagen.md).

# Korrekturplan vor C2.4

| | |
|---|---|
| Grundlage | [Architektur- und Codeaudit II nach C2.3](architecture-audit-after-c2-3.md), Fassung 2, und die unabhängige Nachprüfung vom 28.11.2026 |
| Geprüfter Stand | `main`, Commit `e29a6c6` |
| Status | **Vorschlag zur Architekturfreigabe.** Nichts davon ist umgesetzt oder angenommen; keine ADR ist angelegt. |
| Gilt bis | zur Freigabe von C2.4. C2.4 bleibt gesperrt. |

## 0. Grundsätze für alle Korrekturschritte

1. **Jeder Schritt ist ein eigener Pull Request** mit eigener unabhängiger Prüfung. Kein Schritt wird ohne
   ausdrückliche Freigabe gemergt.
2. **Erst der Regressionstest, dann die Korrektur.** Für jeden bestätigten Fehler gibt es einen Test, der auf
   `e29a6c6` rot und nach der Korrektur grün ist. Die Nachstellungen aus `scripts/audit/reproduce.py` werden
   dabei zu regulären Tests (Abschnitt 5.2).
3. **Keine Abschwächung.** Kein bestehender Test wird entfernt, übersprungen, gelockert oder so umgeschrieben,
   dass er weniger prüft. Jede Änderung an einem bestehenden Test wird im Pull Request einzeln begründet.
   Alle Tests zu Änderungen während eines Vorgangs (Wettläufe, Widerruf, Abbruch) bleiben unverändert und
   grün.
4. **Keine neue Infrastruktur.** Keine neue Datenbank, kein neues Frontend, kein Agenten-Framework, keine neue
   Schicht, keine neue Abhängigkeit. Versionsanhebungen vorhandener Pakete nur in K4 und nur, wenn sie eine
   bekannte Schwachstelle beheben.
5. **Fail closed bleibt.** Was eine Prüfung nicht sicher feststellen kann, verweigert sie.
6. **Architekturentscheidungen vorher.** Wo ein Schritt eine ADR braucht, wird sie als „Proposed“ vorgelegt
   und vom Eigentümer angenommen, bevor der Code entsteht. Änderungen an Transaktionsgrenzen nur nach
   gesonderter Freigabe (K3b).
7. **Kein dauerhafter Cache** für Berechtigungen, Sperren, Schutzstufen, Freigabe- oder Teilungsstand.

## 1. Übersicht und Reihenfolge

| Schritt | Ziel | Befunde | Architekturentscheidung | Grobe Schätzung |
|---|---|---|---|---|
| K1 | Schutzgrenzen und Modellverarbeitung | B-01, B-06, B-07, B-08, B-14 (Reste nach Abbruch), B-16 (Teil), B-22 | ADR „Eine Prüfstelle für jeden Weg nach außen; Klassen von Modellendpunkten“ (neu, ändert ADR-071 und ADR-039) | 5 bis 8 Tage |
| K2 | Löschung und Wiederanlauf | B-02, B-03, B-11, B-13, B-24 (Teil), B-25, B-29 | ADR „Bereinigung historischer Fassungen und Schema-Vertrag für Textspalten“ (neu, ergänzt ADR-040 und ADR-061) | 4 bis 6 Tage |
| K3a | Performance ohne Änderung der Transaktionsgrenzen | B-04, B-05 (ohne Schritt 3), B-09 (Meldung), B-10, B-17, B-18, B-19 | keine; ein Schemaschritt nur für Indizes | 4 bis 6 Tage |
| K3b | vorgangsbezogener Lesestand | B-05 (Schritt 3), B-15 | ADR, nur nach gesonderter Freigabe; abhängig von der Entscheidung über den Journal-Modus (D) | offen |
| K4 | Abnahme | B-20, B-27, B-28, B-30 und die Abnahme von K1 bis K3a | keine | je Schritt enthalten, dazu 1 bis 2 Tage |

Die Schätzungen sind Einschätzungen für eine Person mit KI-Unterstützung, einschließlich Tests und Prüfrunden.

**Reihenfolge.** K1 und K2 können nebeneinander laufen; sie berühren verschiedene Module, gemeinsam nur
`knowledge/store.py`. K3a folgt nach K1, weil K1 die Prüfstelle ändert, die K3a schneller machen soll; die
Messungen von K3a gelten für den Stand nach K1. K3b ist keine Voraussetzung für C2.4. K4 schließt jeden
Schritt ab und am Ende alle zusammen.

**Freigabe von C2.4** schlage ich vor, wenn K1, K2 und K3a abgenommen sind, die ADR zu Modellendpunkten
angenommen ist und die Abnahmekriterien von K3a auf dem Zielgerät erfüllt oder begründet angepasst sind.

## 2. K1: Schutzgrenzen und Modellverarbeitung

### 2.1 Ziel

Kein Inhalt verlässt einen Arbeitsbereich, ohne dass eine Prüfstelle vorher entschieden hat, und diese
Prüfstelle ermittelt alle dafür nötigen Schutzinformationen selbst. Kein Aufrufer kann eine Entscheidung
durch fehlende oder ausgewählte Angaben beeinflussen.

### 2.2 Bestandsaufnahme

Die vollständige Liste der Wege steht in Anhang D des Auditberichts: 18 Wege nach außen und die Stellen,
die keine Wege nach außen sind, aber Reste hinterlassen können. K1 deckt alle 18 ab. Ausnahme sind die
Connector-Abrufe: Sie gehören nach dem Plan zu R1 (ADR-075). Sie werden in K1 ausdrücklich als „nicht
geprüft, geplant mit R1“ in der Prüfstelle geführt, damit die Liste vollständig bleibt.

| Gruppe | Wege | Heute | Ziel |
|---|---|---|---|
| Freigegebene Ausgaben | Artikelexport, Sammlungsexport | Prüfstelle, vererbte Stufe, Schlussprüfung | unverändert in der Wirkung, aber über die neue Schnittstelle |
| Ausgaben an Dritte ohne Freigabeworkflow | Fallpaket, Vergleichsseiten (`compare`, `case compare`), Originalkopie, FtM-Export, Abdeckungsseite, Auftragsdatei | keine Prüfstelle | Prüfstelle wie beim Export; Weitergaberegeln je Original wie beim Artikelexport |
| Interne Arbeitsausgaben | Vorschau und Markdown-Arbeitsfassung (Kommandozeile und Redaktion) | nur Sichtbarkeit | **Entscheidung des Eigentümers:** (a) als eigener Weg „interne Arbeitsausgabe“ mit Prüfung der Stufe und der Sperren, ohne Weitergaberegeln; oder (b) ausdrücklich als Anzeige behandeln und in der ADR so benennen. Empfehlung: (a), weil eine Datei auf der Platte von einer Anzeige nicht zu unterscheiden ist, sobald sie existiert |
| Bereichsübergreifend im Speicher | Teilung, Recherchefreigabe | eigene, fail-closed Prüfungen | unverändert; sie werden in der Prüfstelle als Wege geführt, damit die Liste der Wege an einer Stelle steht |
| Modellaufrufe | `analyze-original`, Berichtspipeline (beide eingefroren), künftig C2.4 | Prüfung nur für nicht gelistete Endpunkte, mit einer Kopie | Prüfung vor jeder Anfrage, für jeden Endpunkt, mit allen Kopien, Sperren und vererbten Stufen |
| Eingefrorene Ausgaben | Berichtsexport, Git-Push der Bewertungen | keine | Berichtsexport über die Prüfstelle; Git-Push enthält keine Inhalte eines Arbeitsbereichs (Goldkorpus) und wird so dokumentiert |
| Netz | Connector-Abrufe | keine | R1 |

### 2.3 Architekturentscheidung: eine Prüfstelle, die selbst ermittelt

**Heute:** `authorize(ctx, authority, way, originals=[(store, retrieval), …])`. Der Aufrufer stellt die
Paare zusammen, und die Prüfstelle prüft nur, was sie bekommt. `analyze-original` übergibt eine Kopie, der
Export übergibt gar keine Originale und prüft sie getrennt (`Exporter._passable`). So entsteht B-06.

**Vorschlag:** Die Prüfstelle nimmt nur Kennungen entgegen und ermittelt alles Weitere selbst:

```
decide(ctx, authority, way, subject, *, purpose=None, endpoint=None) -> Entscheidung
```

- `subject` ist eine Kennung, keine Liste von Prüfdaten: Originale (SHA-256), Aussagen (Kennungen), eine
  Artikelfassung (Slug und Nummer), eine Sammlungsfassung (Slug und Nummer) oder ein Fall.
- Die Prüfstelle löst die Kennung selbst auf. Bei einer Artikel- oder Sammlungsfassung gehören dazu die
  zitierten Aussagen und Teilungen, die Grundlagen und die Originale aller Belege.
- Für jedes beteiligte Original ermittelt sie **alle** Kopien in allen lesbaren Partitionen
  (`ScopeContext.permitted_copies`), Sperren und Löschungen (`blocked_originals`, Sperren der Wissensebene),
  die gespeicherten und die heutigen Quellregeln, die Weitergaberechte (`disclosure`) und die Regel für
  interne Uploads.
- Sie ermittelt die **aktuelle Stufe** des Bereichs und die **vererbten Stufen** aller Teilungen und
  Grundlagen, mit derselben Regel wie heute `Articles.protection` (strengste Stufe; fehlend oder unbekannt
  gilt als unbekannt und schließt).
- Sie prüft den Stand von Teilungen und Recherchefreigaben (widerrufen, abgelaufen, geänderter Belegstand)
  und bei freigegebenen Ausgaben die **Zweckbindung**: Es gibt eine Freigabe für genau diese Fassung und
  diesen Zweck.
- Bei Modellaufrufen prüft sie zusätzlich die Klasse des Endpunkts (2.4).
- Sie gibt eine **Entscheidung** zurück: erlaubt oder abgelehnt, mit den Gründen und den Angaben, auf denen
  sie beruht (Stufen, Kopien, Regeln). Diese Angaben werden mit dem Export, Paket oder Modelllauf
  gespeichert. Sie sind Nachweis, kein Freibrief: Der nächste Schritt fragt erneut.

**Was Aufrufer nicht mehr können:** Paare übergeben, Kopien auswählen, eine Stufe mitgeben, den Weg als
„vertrauenswürdig“ markieren oder die Prüfung überspringen. Die heutige Signatur mit `originals=` entfällt.
Ein Test stellt sicher, dass kein Modul außerhalb der Prüfstelle `Way` oder die alte Funktion benutzt.

**Ort im Code.** Die Entscheidung bleibt in `data/protection.py`. Für Fassungen, Teilungen und Grundlagen
braucht sie Wissen aus `knowledge/`. Vorschlag: Die Prüfstelle ruft eine Auflösungsfunktion der
Wissensebene, die aus der Kennung die vollständige Liste der beteiligten Originale, Teilungen und
vererbten Stufen liefert. Gerechnet wird mit denselben Funktionen wie heute (`Articles.protection`,
`shared.standing`), nicht mit einer Kopie dieser Regeln. Ob die Funktion in `data/protection.py` mit
verzögertem Import liegt oder in einem kleinen Modul der Wissensebene, entscheidet die ADR. Eine neue
Schicht entsteht nicht.

**Stufen an einer Stelle (B-08).** Eine Tabelle in `data/protection.py` legt je Stufe fest, welche Wege
erlaubt sind, und ordnet die Stufen. Import, Prüfstelle und `Articles.propose` fragen diese Tabelle statt
der Literale `"keine_externe_ki"` oder `"standard"`. Eine Stufe, die nicht in der Tabelle steht, erlaubt
nichts. So bleibt eine künftige Stufe (`rein_lokal`, ADR-075) fail-closed, bis sie eingetragen ist.

**Unbekannte Stufe.** Für jeden Weg gilt: Fehlt die Stufe des Bereichs oder einer vererbten Quelle, ist sie
unbekannt oder unlesbar, wird abgelehnt.

### 2.4 Architekturentscheidung: Klassen von Modellendpunkten

**Heute** gibt es zwei Klassen: Ein Endpunkt aus `OI_TRUSTED_MODEL_ENDPOINTS` gilt als nicht extern und wird
nie geprüft. Jeder andere ist extern und braucht `--allow-external`, die Quellregel `EXTERNAL_PROCESS` und
die Stufe `standard`.

**Vorschlag: drei Klassen, die Klasse leitet die Prüfstelle ab, nicht der Aufrufer.**

| Klasse | Bedeutung | `standard` | `keine_externe_ki` | unbekannte Stufe |
|---|---|---|---|---|
| **extern** | jeder Endpunkt, der nicht nachweislich lokal und nicht administrativ freigegeben ist | nur mit Zustimmung für den Lauf und `EXTERNAL_PROCESS` jedes beteiligten Originals | abgelehnt | abgelehnt |
| **administrativ vertrauenswürdig** | eine Entscheidung der Bedienperson, dass ein entfernter Endpunkt zur eigenen Infrastruktur gehört (heute `OI_TRUSTED_MODEL_ENDPOINTS`, etwa eine gemietete GPU hinter einem SSH-Tunnel) | erlaubt; die Quellregel `EXTERNAL_PROCESS` gilt (Empfehlung, Entscheidung des Eigentümers); keine Zustimmung je Lauf | **abgelehnt** | abgelehnt |
| **lokal** | das Modell läuft nachweislich auf diesem Rechner, unter den Bedingungen unten | erlaubt | erlaubt | abgelehnt |

Ein Eintrag in `OI_TRUSTED_MODEL_ENDPOINTS` macht einen Endpunkt nie „lokal“ und hebt keine Stufe auf. Die
Klasse wird für jeden Lauf mit dem Endpunkt im Protokoll vermerkt. Ob ein Lauf extern war, meldet nicht mehr
der Aufrufer (`run["external"]`); die Prüfstelle leitet es aus der Klasse ab.

**Was „lokal“ technisch heißen kann.** Prüfbar ist:

1. Die Verbindung geht an eine Schleifenadresse (`127.0.0.0/8`, `::1`) oder an einen Unix-Socket, und zwar
   an die aufgelöste Adresse, nicht an einen Namen wie `localhost`, der umgebogen werden kann.
2. Für diese Verbindung wird kein Proxy benutzt: Proxy-Variablen der Umgebung werden für Modellaufrufe
   ignoriert. Weiterleitungen werden nicht befolgt (heute schon so).
3. Der Endpunkt ist für den Arbeitsbereich ausdrücklich als lokaler Modellbetrieb eingetragen: welche
   Laufzeit (zum Beispiel Ollama), welches Modell, mit welcher Prüfsumme der Modelldatei, wenn die Laufzeit
   sie liefert. Eingetragen wird von der Bedienperson, mit Name und Zeitpunkt.
4. Wahlweise: Der Prozess, der den Port bedient, gehört zur eingetragenen Laufzeit. Unter Linux ist das über
   `/proc` feststellbar, unter macOS über `lsof`; beides ist eine Plausibilitätsprüfung, keine Garantie.

**Was technisch nicht prüfbar ist.** Eine Schleifenadresse beweist keine lokale Verarbeitung:

- Ein SSH-Tunnel, `socat` oder ein lokaler Proxy kann den Port an einen entfernten Rechner weiterreichen.
- Die Modelllaufzeit selbst kann Anfragen weiterleiten, etwa an Cloud-Modelle des Anbieters oder an ein
  entferntes Backend. Ob eine Laufzeit das tut, hängt von ihrer Konfiguration und dem gewählten Modell ab
  und ist von außen nicht sichtbar.
- Ein anderer Prozess oder Benutzer desselben Rechners kann den Port belegen.
- Die Prozessprüfung (Punkt 4) zeigt nicht, wohin dieser Prozess seinerseits Verbindungen aufbaut.

**Darum gehören betriebliche Sicherungen dazu**, und die ADR soll sie verbindlich benennen:

- Die Modelllaufzeit hat keinen Netzzugang, oder nur zum einmaligen Laden des Modells. Unter macOS etwa über
  eine Anwendungs-Firewall, unter Linux über einen eigenen Netz-Namensraum.
- Keine Cloud- oder Fernmodelle in der Laufzeit; Modelldateien liegen lokal, mit Prüfsumme.
- Die Eintragung „lokal“ (Punkt 3) ist eine Erklärung der Bedienperson. Das System prüft, was es prüfen kann,
  und vermerkt die Erklärung im Protokoll jedes Laufs. Bis Schritt E gibt es nur eine Bedienperson; diese
  Erklärung ist deshalb eine Selbstauskunft.
- Eine Stufe, die auch das ausschließt (`netzisoliert`, ADR-071 „not covered yet“), bleibt Schritt E und R
  vorbehalten.

**Grenzen offen benennen.** Der Bericht und die Dokumentation sagen ausdrücklich: Bei `keine_externe_ki`
schließt das System entfernte Endpunkte, Proxys und Weiterleitungen aus, die es erkennen kann. Ob ein
lokaler Endpunkt intern weiterleitet, kann es nicht erkennen. Dafür steht die betriebliche Sicherung.

### 2.5 Änderungen während laufender Vorgänge, temporäre Dateien, abgebrochene Ausgaben

- **Zwei Zeitpunkte.** Die Prüfstelle entscheidet am Anfang (Vorprüfung) und noch einmal im letzten Moment,
  bevor Inhalt den Bereich verlässt:
  - bei Dateien unmittelbar vor dem Verschieben des fertigen Ordners an seinen Platz, wie heute beim Export;
  - bei Modellaufrufen vor jeder einzelnen Anfrage.
  Die Prüfung vor jeder Anfrage sitzt im Modelladapter selbst, nicht beim Aufrufer: Ein Adapter ohne
  Entscheidung kann nicht senden.
- **Alle Dateiausgaben über einen Zwischenordner.** Auch Fallpaket, Vergleichsseiten, Originalkopie,
  FtM-Export, Abdeckungsseite, Auftragsdatei und Arbeitsfassungen entstehen in einem Zwischenordner mit
  erkennbarem Namen neben dem Ziel. Erst nach der zweiten Entscheidung werden sie an ihren Platz verschoben.
  Eine Ablehnung im letzten Moment entfernt den Zwischenordner.
- **Reste nach Prozessende** (B-14): Jeder Aufruf eines Ausgabewegs meldet und entfernt verwaiste
  Zwischenordner im Zielverzeichnis, die von einem früheren Lauf stammen. Ein eigener Befehl zum Aufräumen
  ist nicht nötig. Ein gemeinsames Schreibmodul für alle Ausgaben (K7) bleibt Schritt F; K1 legt nur die
  Prüfung und die Zwischenordner gleich.
- **Reihenfolge Vermerk und Verschieben.** Heute wird der Exportordner vor dem `COMMIT` verschoben. Das
  bleibt unverändert, weil die Schlussprüfung unter der Schreibsperre zur Zusicherung aus ADR-077 und ADR-078
  gehört und eine Änderung der Transaktionsgrenze K3b vorbehalten ist. Ein vermerkter Export ohne Ordner und
  ein Ordner ohne Vermerk werden beim Lesen der Exportliste erkannt und gemeldet.

### 2.6 Eingefrorene Bausteine

`analyze-original` und die Berichtspipeline senden heute Inhalte an Modelle. Nach `docs/eingefroren.md`
dürfen eingefrorene Bausteine geändert werden, um die Sicherheit zu erhalten. Vorschlag:

- **`analyze-original` und Berichtspipeline:** Sie benutzen die neue Prüfstelle und den neuen Adapter.
  Mehr wird nicht geändert. C2.4 übernimmt den Adapter; in `docs/plan.md` wird er wieder als aktiv geführt.
- **Berichtsexport (`report --out-dir`):** über die Prüfstelle wie jede Ausgabe.
- **Git-Push der Bewertungen und Goldkorpus-Zwischenspeicher:** enthalten keine Inhalte eines Arbeitsbereichs;
  das wird in Anhang D und in `docs/eingefroren.md` vermerkt.
- **Alternative**, falls der Eigentümer eingefrorenen Code nicht anfassen will: die Modellbefehle bis C2.4
  deaktivieren. Sie fehlen dann in der Kommandozeile; der Vertrag der Kommandozeile ändert sich.

### 2.7 Weitere Teile

- **Bereich aus der Kommandozeile, nicht aus der Auftragsdatei (B-16, Teil).** `comparison.run` und
  `package.build` erhalten Kontext und Autorität vom Adapter. Nennt eine Auftragsdatei einen anderen Bereich,
  wird abgebrochen.
- **Weitergaberegel für interne Uploads** gilt für alle Ausgaben an Dritte (heute nur im Artikelexport).

### 2.8 Betroffene Komponenten

`data/protection.py`, `data/scope.py` (nur lesend benutzt), `knowledge/export.py`, `knowledge/collections.py`,
`knowledge/articles.py` (Stufenlogik), `knowledge/store.py` (`propose`, `_external_permitted`),
`cases/package.py`, `cases/cli.py`, `comparison/cli.py`, `comparison/run.py`,
`acquisition/originals_cli.py`, `acquisition/imports.py` (Stufentabelle), `graph/cli.py`, `ai/model.py`,
`ai/cli.py`, `reports/cli.py`, `reports/pipeline.py`, `redaktion/writing.py`, `redaktion/sources.py`,
`docs/architecture/decisions/` (neue ADR, Tabelle „Geltungsstatus heute“), `README.md`, `docs/reports.md`,
`docs/eingefroren.md`, `tests/cli_contract.json`.

### 2.9 Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Bisher erlaubte Ausgaben werden abgelehnt (Bereiche ohne Stufe, interne Uploads im Fallpaket) | Meldung nennt den Grund und den Weg zur Abhilfe (`workspace protect`); in der PR-Beschreibung als gewollte Verhaltensänderung aufgeführt |
| Der Vertrag der Kommandozeile ändert sich (neue Ablehnungen, wegfallende Optionen) | Änderung von `tests/cli_contract.json` einzeln ausgewiesen und begründet |
| Die Prüfstelle wird langsamer, weil sie mehr selbst ermittelt | K3a misst danach; keine Entscheidung wird zwischengespeichert |
| Bedienpersonen mit gemieteter GPU verlieren bei `keine_externe_ki` die Modellnutzung | gewollt; in README und `docs/reports.md` erklärt |
| Änderung an eingefrorenem Code | auf die Prüfstelle beschränkt; Alternative in 2.6 |

### 2.10 Abnahmekriterien K1

1. Für jeden der 18 Wege aus Anhang D gibt es einen Test, der zeigt: ohne Stufe, mit unbekannter Stufe und
   (wo zutreffend) bei `keine_externe_ki` entsteht nichts und wird nichts gesendet. Jeder dieser Tests ist auf
   `e29a6c6` rot, soweit der Weg dort ungeprüft war.
2. Für jeden Weg an Dritte: gesperrtes Original, gelöschtes Original, Kopie mit verbietender Quellregel neben
   einer erlaubenden, widerrufene Teilung, interner Upload ohne öffentliche Herkunft führen zur Ablehnung.
3. Je Weg ein Test mit einer Änderung zwischen Vorprüfung und letzter Entscheidung (Sperre, Widerruf,
   strengere Stufe): Nichts bleibt im Ziel, auch kein Zwischenordner.
4. Modellaufrufe: Ein Endpunkt in `OI_TRUSTED_MODEL_ENDPOINTS` wird bei `keine_externe_ki` abgelehnt. Ein
   Name, der auf eine Schleifenadresse zeigt, gilt nicht als lokal. Ein gesetzter Proxy wird nicht benutzt.
   Ein gesperrtes Original wird nicht gesendet. Eine Stufenänderung zwischen zwei Anfragen eines Laufs stoppt
   den Lauf.
5. Ein Test stellt sicher, dass außer der Prüfstelle kein Modul Wege selbst entscheidet. Er listet alle
   Aufrufer und lässt neue nicht unbemerkt zu.
6. Die Szenarien `wege-hinaus`, `interner-upload` und `gesperrt-extern` aus `reproduce.py` sind als
   Regressionstests übernommen und zeigen Ablehnung.
7. Die ADR ist angenommen und in der Tabelle „Geltungsstatus heute“ eingetragen; ADR-071 und ADR-039 sind
   dort als „abgelöst (in Teilen)“ vermerkt.
8. Allgemeine Abnahme nach K4.

## 3. K2: Löschung und Wiederanlauf

### 3.1 Ziel

Eine Löschung gilt erst dann als abgeschlossen, wenn jeder zugesicherte Schritt nachweislich ausgeführt
ist. Jeder Abbruch lässt sich durch einen erneuten Lauf derselben Löschung beenden. Historische Fassungen
ändern sich nur durch eine vermerkte Bereinigung, die betroffene Freigaben sicher ungültig macht.

### 3.2 Die Löschkette

| Glied | Was gelöscht oder ersetzt wird | Heute | Lücke | Befund |
|---|---|---|---|---|
| Original | Objektdatei, Zeilen im Index, Grabstein bleibt | ja, mit Journal | Objektdatei ohne Zeile nach einem Fehler in `put` | B-25 |
| Textfassung | Zeile als gelöscht vermerkt, Datei entfernt | ja | Datei bleibt nach Abbruch zwischen COMMIT und Entfernen; wird nie wieder gefunden | B-02 |
| Belege, Momentaufnahmen, Prüfvermerke | Zitat geleert, Momentaufnahme geleert, Notizen ersetzt | ja | – | – |
| Wortlaut in Freitexten | Ersetzung in den Spalten von `WORDING` | 21 Spalten | 7 Spalten fehlen; zwei davon sind durch Trigger gesperrt | B-03 |
| Historische Fassungen, Manifeste | Ersetzung, neuer SHA-256 | ja | kein Vermerk, was geändert wurde | B-29 |
| Aussagenindex | Datei geleert und entfernt | ja | Neuaufbau kann gelöschten Wortlaut wieder aufnehmen (nur ein Prüfverdacht) | B-25 |
| Dokumentindex, Einbettungen | Zeilen, Volltextindex | ja | – | – |
| Entitätsspeicher, Berichte, Analysen | Zeilen, Dateien | ja | `.tmp`-Dateien nach Abbruch nicht erfasst | B-25 |
| Falldatenbank | Entfernungsbegründungen | ja | ohne `secure_delete` bleibt der alte Text in der Datei | B-11 |
| Exportordner, Fallpakete außerhalb des Speichers | – | nicht erreicht (dokumentiert) | Zwischenordner nach Abbruch (K1) | B-14 |
| Journal | offen bis zum Abschluss | ja | „abgeschlossen“, obwohl die Textdatei fehlt | B-02 |

### 3.3 Architekturentscheidung: Abschluss erst nach Nachweis

- **Definition „abgeschlossen“.** Jede Löschung hat eine feste Liste von Schritten je betroffenem Bereich.
  Das Journal vermerkt jeden Schritt erst, wenn er nachgewiesen ist. Bei Dateien heißt das: Die Datei ist
  entfernt und das Verzeichnis per `fsync` gesichert. Bei Datenbanken: Das COMMIT ist erfolgt. Der Eintrag
  wird erst entfernt, wenn alle Schritte vermerkt sind. Ein erneuter Lauf (`purge-derived`) prüft jeden
  Schritt erneut, nicht nur die offenen.
- **Dateien, die keine Zeile mehr braucht.** Eine Textdatei wird entfernt, wenn keine **nicht gelöschte**
  Textfassung sie nennt. Heute zählt jede Zeile, auch eine als gelöscht vermerkte. Dieselbe Regel gilt für
  Objektdateien ohne Zeile.
- **Gemeinsam benutzte Textdateien.** Eine Textdatei (benannt nach dem SHA-256 des Textes) kann zu mehreren
  Textfassungen gehören. Sie bleibt, solange eine davon nicht gelöscht ist. Das gilt nur innerhalb eines
  Bereichs, weil jeder Bereich eigene Textdateien hat. Tests decken beide Fälle ab.
- **Zulässige Kopien.** Die heutige Regel bleibt: Eine Kopie derselben Bytes, die in derselben Partition die
  Verarbeitung erlaubt, trägt die abgeleiteten Daten weiter. Die bestehenden Tests dazu bleiben unverändert.

### 3.4 Architekturentscheidung: nachvollziehbare Bereinigung historischer Fassungen

- Jede Ersetzung gelöschten Wortlauts schreibt einen **Bereinigungsvermerk**: Tabelle, Kennung der Zeile,
  Spalte, SHA-256 vorher und nachher, die auslösende Sperre oder Löschung, Zeitpunkt. Der gelöschte Wortlaut
  selbst wird nicht vermerkt.
- **Trigger** der Tabellen mit Fassungen (`article_versions`, `passages`, `passage_reviews`,
  `article_events`, `collection_versions`, `collection_events`, Manifeste der Exporte) verbieten jede
  Änderung, außer der Ersetzung in einer Spalte, für die im selben Vorgang ein Bereinigungsvermerk
  geschrieben wurde. Damit ist die heutige Lücke bei Artikelfassungen geschlossen (B-24, Teil). Die
  Sammlungsspalten aus B-03 lassen sich bereinigen, ohne den Trigger abzuschalten.
- **Freigaben** werden zuverlässig ungültig. Bei Artikelfassungen und Passagen ist das heute schon so
  (neuer SHA-256). Bei Sammlungsfassungen wird geprüft, ob der Titel in den SHA-256 der Fassung eingeht.
  Wenn nicht, macht die Bereinigung die Freigabe ausdrücklich ungültig. Vermerkte Exporte melden die
  Ursache: „betroffen durch Löschung“ statt nur „Manifest geändert“.
- **Provenienz.** Der Bereinigungsvermerk ist Teil der Provenienz: Wer eine Fassung liest, sieht, dass und
  wann sie bereinigt wurde.

### 3.5 Schema-Vertrag für Textspalten

Ein automatischer Test liest die Schemata aller Datenbanken (`wissen.sqlite3`, `cases.sqlite3`,
`documents.sqlite3`, `graph.sqlite3`, `index.sqlite3`, `aussagenindex.sqlite3`) und verlangt für **jede**
Spalte vom Typ `TEXT` genau eine Einordnung:

| Einordnung | Bedeutung | Beispiel |
|---|---|---|
| Wortlaut | kann Wortlaut einer Quelle enthalten; wird bei einer Löschung bereinigt (`WORDING`) | `claims.text`, `articles.title` |
| Inhalt mit der Zeile | Inhalt eines Originals; geht mit der Zeile oder wird geleert | `evidence.quote`, Abschnitte im Dokumentindex |
| ohne Inhalt | Codes, Prüfsummen, Zeitpunkte, Kennungen, Namen der Bedienperson | `blocks.reason`, `*.sha256`, `*.at` |
| Ausnahme | Freitext, der nicht bereinigt wird, mit schriftlicher Begründung | – |

Eine neue Textspalte ohne Einordnung lässt den Test scheitern. Die Einordnung steht als Tabelle im Code neben
`WORDING`, nicht in einer Dokumentationsdatei.

### 3.6 SQLite: Journal, `secure_delete` und ihre Grenzen

- **Ist-Zustand:** Alle Datenbanken laufen im Journal-Modus `DELETE`; WAL wird nirgends eingeschaltet.
  `secure_delete` setzen alle Speicher außer der Falldatenbank (B-11). Ob `secure_delete` ohne ausdrückliches
  PRAGMA greift, hängt davon ab, wie SQLite gebaut ist: Bei Ubuntus SQLite ja, beim Python, das `uv`
  installiert, nein. Das ausdrückliche PRAGMA ist deshalb Pflicht.
- **Vertrag:** Ein Test öffnet jeden Speicher über seine eigene Verbindungsfunktion und verlangt
  `secure_delete=1`. Ein Test über alle Aufrufe von `sqlite3.connect` im Paket verlangt, dass jeder über eine
  dieser Funktionen läuft.
- **Grenzen, die dokumentiert bleiben:**
  - Das Rücksetzjournal (`-journal`) enthält während einer Transaktion die alten Seiten. Nach dem COMMIT
    wird es gelöscht, aber nicht überschrieben; seine Blöcke können auf dem Datenträger bleiben.
  - `secure_delete` überschreibt freigegebene Seiten in der Datenbankdatei, nicht Reste im Dateisystem, auf
    SSDs, in Sicherungen oder in Time Machine.
  - Sollte D auf WAL umstellen: Gelöschter Inhalt bleibt dann bis zum Checkpoint in der `-wal`-Datei. Jede
    Löschung braucht danach einen `wal_checkpoint(TRUNCATE)`. Das gehört in die Entscheidung über den
    Journal-Modus in D, nicht in K2.

### 3.7 Weitere Teile

- **Abbrüche und Dauerhaftigkeit (B-25):** Eine Objektdatei wird entfernt, wenn ihr Eintrag scheitert;
  `originals verify` meldet Dateien ohne Zeile. `fsync` des Verzeichnisses nach `os.replace` für
  Bereichsmanifest, Freigaben und Textdateien. Der Aussagenindex verwirft einen Neuaufbau, wenn sich sein
  Fingerabdruck während des Aufbaus geändert hat. Die Löschung erfasst auch `.tmp`-Dateien von Analysen und
  Berichten.
- **Dokumentation (B-13, B-12 Teil):** Die Sicherungsanleitung in `docs/deployment.md` umfasst alle
  Datenbanken aller Bereiche, die Textdateien und die Manifeste. Ein Abschnitt beschreibt den Mac. Der Satz
  „The store contains no absolute paths“ wird berichtigt; die Behebung der absoluten Exportpfade selbst
  bleibt D.

### 3.8 Betroffene Komponenten

`acquisition/deletion.py`, `knowledge/store.py` (`block`, `prune`, `_remove_unnamed_texts`, `_text_users`,
`_erase_wording`, `WORDING`, Schema und Migration, neue Tabelle für Bereinigungsvermerke),
`knowledge/claim_index.py`, `data/original_store.py`, `data/scope.py`, `data/releases.py`,
`cases/store.py`, `reports/store.py`, `ai/cli.py` (`.tmp`-Dateien), `knowledge/export.py` und
`knowledge/collections.py` (Ursache „betroffen durch Löschung“), `docs/deployment.md`, `README.md`, neue ADR.

### 3.9 Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Neue Trigger lehnen eine Änderung ab, die ein bestehender Ablauf braucht | vorher alle schreibenden Stellen der betroffenen Tabellen auflisten; die volle Testsuite zeigt jede Ablehnung |
| Die Migration für Trigger und Vermerkstabelle trifft bestehende Speicher | in einer Transaktion, wiederholbar, mit Test von jedem älteren Stand (wie bisher) |
| Mehr Spalten in `WORDING` verlängern Löschungen unter der Schreibsperre | gemessen in K4; das Muster selbst wird in K3a begrenzt |
| Die Bereinigung ändert Prüfsummen, auf die sich andere Vermerke beziehen | der Bereinigungsvermerk nennt alte und neue Prüfsumme; Tests über Freigaben, Exporte und Sammlungen |

### 3.10 Abnahmekriterien K2

1. Abbruchtests nach jedem relevanten Schritt, mit Kindprozessen wie in `tests/deletion_children.py`:
   - nach dem Schreiben des Journals;
   - nach dem COMMIT der Löschung des Originals;
   - nach dem COMMIT der Sperre vor dem Entfernen der Textdatei (B-02, auf `e29a6c6` rot);
   - nach dem Entfernen der Textdatei vor dem Vermerk im Journal;
   - während der Bereinigung der Freitexte;
   - zwischen den Bereichen;
   - während des Leerens des Aussagenindex.
   Danach beendet `purge-derived` die Löschung, und kein Wortlaut ist mehr in einer Datei des Speichers zu
   finden.
2. Eine zweite und dritte Ausführung derselben Löschung ändert nichts und meldet „abgeschlossen“.
3. Gemeinsam benutzte Textdatei: bleibt, solange eine Fassung sie braucht; geht mit der letzten.
4. Eine zulässige Kopie trägt die abgeleiteten Daten weiter (bestehende Tests unverändert grün).
5. Schema-Vertrag: Der Test scheitert, wenn eine Textspalte ohne Einordnung hinzukommt (Nachweis mit einer
   Testspalte). Auf `e29a6c6` scheitert er an den sieben Spalten aus B-03.
6. Bereinigung: Freigaben betroffener Artikel- und Sammlungsfassungen gelten nicht mehr; Exporte melden
   „betroffen durch Löschung“; der Bereinigungsvermerk nennt beide Prüfsummen. Ohne Vermerk lehnen die
   Trigger jede Änderung einer Fassung ab.
7. `secure_delete=1` in jedem Speicher; Test unter dem Python 3.12.14 aus `uv`, auf `e29a6c6` rot für die
   Falldatenbank.
8. Die Szenarien `loeschung-textdatei`, `loeschung-freitext` und `falldatenbank` aus `reproduce.py` sind als
   Regressionstests übernommen.
9. Die ADR ist angenommen und eingetragen. Allgemeine Abnahme nach K4.

## 4. K3: Performance ohne Verlust der Sicherheitsgarantien

### 4.1 K3a: nachgewiesene Ursachen beseitigen, ohne Transaktionsgrenzen zu ändern

| Maßnahme | Befund | Wirkung, gemessen oder erwartet | Garantie bleibt, weil |
|---|---|---|---|
| Suche nach einem vollständigen SHA-256 über den Index des Originalspeichers; Präfixe wie bisher | B-04 | Gegenprobe gemessen: `status()` bei 10.000 Dokumenten 0,237 s → 0,013 s | gleiches Ergebnis, gleiche Prüfung jeder Kopie |
| Fehlende Indizes nach den Abfrageplänen (`blocks(target_kind, target_id)`, `text_releases(claim)`, `verifications(evidence)`, `claims(supersedes)`, `text_versions(original_sha256)`, `article_events(version)`, `collection_events(version)`, `shares(claim)`, `claims(case_name)`); ein Schemaschritt nur mit `CREATE INDEX` | B-05 | mit 10.000 Sperren: `Articles.version()` 1,47 s auf Grundlage der Messreihe; Ziel: unabhängig von der Zahl der Sperren | Indizes ändern keine Ergebnisse |
| Mengenabfragen statt Einzelabfragen: Status aller Aussagen einer Liste in einem Durchgang; die Übersicht zählt mit derselben Funktion | B-05 | `usable_claims()` heute 77 Anweisungen je Aussage | dieselben Regeln, einmal je Aussage statt mehrfach; jede Abfrage liest den heutigen Stand |
| Verborgene Wortlaute einmal je Aufruf einer öffentlichen Methode berechnen und innerhalb dieses Aufrufs weiterreichen, nicht je Artikelfassung | B-05 | `Articles.version()` verbringt heute 80 % der Zeit darin | Ergebnis lebt nur für den Aufruf; der nächste Aufruf rechnet neu |
| Blättern auf `/quellen`, Aussagenlisten, `/pruefungen`, Exportliste | B-05 | `/quellen` bei 10.000 Dokumenten: 234.578 Anweisungen | Sperren werden vor dem Begrenzen angewandt (wie heute in der Suche) |
| Zitatmuster ohne exponentielle Laufzeit; Obergrenze für die Zitatlänge; Überschriften- und Inline-Muster des Markdown-Lesers linear | B-10 | heute 1,3 s bei 34 Bindestrichen, exponentiell | gleiche Treffer für alle bestehenden Tests; zusätzlich Tests mit Zeitgrenze |
| Grenzen für die PDF-Textgewinnung: Ausgabe begrenzt, Speicher- und Rechenzeitgrenze des Kindprozesses; Textgewinnung nur im Auftrag | B-19 | – | fail closed bei Überschreitung |
| „database is locked“ als lesbare Meldung | B-09 | – | keine Änderung an Sperren |
| Geltender Freigabestatus in Artikelliste und Übersicht | B-17 | erst nach den Mengenabfragen bezahlbar | Anzeige liest dieselbe Funktion wie der Export |
| Sammlungsfreigabe und -export als Hintergrundauftrag wie beim Artikel | B-18 | Anfrage blockiert die Redaktion nicht mehr | gleiche Funktionen, gleiche Schlussprüfung |

**Ausdrücklich nicht in K3a:** eine gemeinsame Verbindung oder ein gemeinsamer Lesestand über mehrere Aufrufe,
eine Änderung von `_transaction` oder der Schlussprüfungen, irgendein Ergebnis, das über einen Aufruf hinaus
aufbewahrt wird. Wird das für ein Ziel nötig, ist es K3b.

### 4.2 K3b: vorgangsbezogener Lesestand (gesonderte Architekturfreigabe)

Eine Lesung je Vorgang (eine Verbindung, jede Entscheidung höchstens einmal) und eine Schnittstelle des
Wissensspeichers für seine Nachbarn (B-15) brauchen eine eigene ADR. Grund: Sie ändern Transaktionsgrenzen.
Ein Punkt muss die ADR ausdrücklich klären: Im heutigen Journal-Modus `DELETE` hält eine lange
Lesetransaktion eine gemeinsame Sperre. Ein Schreiber kann dann nicht abschließen, bis sie endet. Ein
Lesestand je Vorgang verträgt sich deshalb nur mit kurzen Vorgängen oder mit WAL. WAL wiederum verlangt die
Behandlung gelöschter Inhalte in der `-wal`-Datei (3.6). K3b ist deshalb mit der Entscheidung über den
Journal-Modus in D zu verbinden und keine Voraussetzung für C2.4. Bis dahin gilt: C2.4 fügt keine neuen
Zugriffe auf private Namen des Wissensspeichers hinzu.

### 4.3 Abnahmekriterien K3a (vorläufig, auf dem Zielgerät zu prüfen)

Gemessen mit `scripts/audit/measure.py` vor und nach der Korrektur, auf demselben Rechner. Die Zeitziele
gelten für das Zielgerät (MacBook mit Apple Silicon, 32 GB) ohne die Messeinrichtung, Median aus drei
Läufen. Sie werden dort überprüft und bei sachlicher Notwendigkeit mit Begründung angepasst. Die Kriterien zu
Anweisungen und Abfrageplänen sind rechnerunabhängig und werden als Tests in die Suite aufgenommen.

| Nr. | Kriterium | Heute (Linux-VM) | Ziel |
|---|---|---|---|
| P1 | Jede Seite der Redaktion, Datensatz „klein“ | 0,16 bis 8,7 s | unter 1 s |
| P2 | Gewöhnliche Seiten, Datensatz „mittel“: `/`, `/quellen`, `/aussage/<id>`, `/artikel`, `/artikel/<slug>`, `/geteilt`, `/themen`, `/recherche` | 1 bis 254 s | möglichst unter 2 s |
| P3 | Seite, Freigabe und Export einer Sammlung mit 20 Teilen, Datensatz „mittel“ | 18 bis 45 s; Schreibsperre 14,5 s | Vorschlag: Seite unter 2 s; Freigabe und Export als Auftrag unter 10 s; Haltezeit der Schreibsperre unter 1 s |
| P4 | Punktuelle Statusprüfung (`status()`, Stand einer Teilung, Weitergabeprüfung eines Originals): keine Abfrage liest eine ganze Tabelle; Zahl der Anweisungen unabhängig von der Zahl der Aussagen, Dokumente und Sperren im Bereich | 65 Anweisungen, aber Volltabelle in `blocks`, `claims`, `text_releases`, `verifications` und lineare Suche in Python | Test über die Abfragepläne (`EXPLAIN QUERY PLAN`) aller Abfragen dieser Vorgänge: kein `SCAN` einer Tabelle; Test, dass die Zahl der Anweisungen von 100 auf 2.000 Aussagen und von 100 auf 10.000 Dokumente gleich bleibt |
| P5 | Keine seitenweise Mehrfachberechnung identischer Schutzentscheidungen | 80 bis über 99 % exakte Wiederholungen | in K3a: Anteil exakter Wiederholungen je Seite unter 20 %, gemessen; die Zahl der Anweisungen einer Seite hängt nicht von den Aussagen ab, die sie nicht zeigt. Vollständig (jede Entscheidung einmal je Vorgang) erst mit K3b |
| P6 | Aufbau des vorgesehenen großen Datensatzes (10.000 Dokumente, 50.000 Aussagen, 50 Bereiche, 1.000 Artikel, 100 Sammlungen zu je 100 Teilen) über die Fachmodule | nicht möglich (13 h Restzeit allein für die Aussagen) | vollständig aufgebaut; Vorschlag: in unter 8 Stunden auf dem Zielgerät; Kosten je Aussage höchstens doppelt so hoch wie im kleinen Datensatz |
| P7 | Zitat- und Markdown-Muster | exponentiell bzw. kubisch | linear; Test mit Eingaben von 10.000 Zeichen unter 100 ms |

Zusätzlich gilt: Alle bisherigen Tests zu Änderungen während eines Vorgangs bestehen unverändert. Die
Abnahme von K1 und K2 wird nach K3a wiederholt.

### 4.4 Betroffene Komponenten K3a

`documents/source_text.py`, `knowledge/store.py` (Schemaschritt mit Indizes, Mengenabfragen, `status`,
`usable_claims`, `claims`), `knowledge/articles.py` (`_hidden_texts`, `articles`), `knowledge/collections.py`,
`knowledge/export.py`, `knowledge/library.py`, `redaktion/app.py`, `redaktion/sources.py`,
`redaktion/writing.py`, `redaktion/collections.py`, `redaktion/jobs.py`, Vorlagen für Blättern und Status,
`cases/report.py` (Markdown-Muster), `knowledge/export.py` (Inline-Muster).

### 4.5 Risiken K3a

| Risiko | Gegenmaßnahme |
|---|---|
| Eine Mengenabfrage weicht in einem Randfall von der Einzelprüfung ab | Vergleichstest: für alle Aussagen der Testdaten Status aus Menge und Einzelprüfung gleich, einschließlich Sperren, Löschungen, Teilungen und Grundlagen |
| Ein Zwischenergebnis wird versehentlich über einen Aufruf hinaus aufbewahrt | Code-Regel und Test: kein Attribut der Klassen hält Schutzentscheidungen; Wettlauftests unverändert grün |
| Blättern verschiebt Sperren hinter die Grenze | Sperren vor dem Begrenzen, wie in der Suche (`test_a_filter_restricts_the_search_before_its_limit`) |
| Neue Muster finden weniger Zitate | alle bestehenden Zitattests unverändert grün; zusätzliche Tests mit Trennstrichen und Zeilenumbrüchen |

## 5. K4: Abnahme

### 5.1 Für jede Korrektur nachzuweisen

1. **Regressionstest rot auf dem ursprünglichen Stand:** Lauf des neuen Tests auf `e29a6c6` (oder dem Stand vor
   dem Schritt), Ausgabe im Pull Request.
2. **Regressionstest grün auf dem korrigierten Stand.**
3. **Vollständige Testsuite ohne root grün**, unter Python 3.12.14, mit Zahl der Tests vorher und nachher.
4. **Keine Abschwächung:** Liste aller geänderten bestehenden Tests mit Begründung je Änderung; kein Test
   entfernt, übersprungen oder mit gelockerter Bedingung.
5. **Messwerte vor und nach** mit `scripts/audit/measure.py` (K3a vollständig, K1 und K2 für die berührten
   Vorgänge). Die Zahlen stehen in der PR-Beschreibung; Messdateien werden nicht eingecheckt.
6. **Keine neuen Sicherheitsabweichungen:** alle aus `reproduce.py` übernommenen Regressionstests grün;
   die Bestandsaufnahme der Wege (Anhang D) ist nachgeführt.
7. **Grüne CI** auf dem letzten Commit.

### 5.2 Nachstellungen werden zu Regressionstests

| Szenario in `scripts/audit/reproduce.py` | Befund | Schritt | Regressionstest (Vorschlag) |
|---|---|---|---|
| `wege-hinaus` | B-01 | K1 | je Weg: ohne Stufe, unbekannte Stufe, `keine_externe_ki` |
| `interner-upload` | B-01 | K1 | Fallpaket und Vergleichsseiten mit internem Upload |
| `gesperrt-extern` | B-06, B-07 | K1 | gesperrtes Original; gelisteter Endpunkt bei `keine_externe_ki` |
| `loeschung-textdatei` | B-02 | K2 | Kindprozess endet nach dem COMMIT der Sperre |
| `loeschung-freitext` | B-03 | K2 | Wortlaut in jeder Textspalte nach dem Schema-Vertrag |
| `falldatenbank` | B-11 | K2 | Bytes der Falldatenbank nach `forget_removal_reasons` |
| `muster` | B-10 | K3a | Zeitgrenze für lange Bindestrichfolgen und Leerzeichen |
| `status-anzeige` | B-17 | K3a | Redaktion zeigt „Freigabe gilt nicht mehr“ in Liste und Übersicht |
| `export-umzug` | B-12 | D | – (Behebung in D; der Test entsteht dort) |
| `export-maskierung` | kein Fehler; Testlücke (B-20) | K4 | feindliche Inhalte in Export- und Vorschauseiten bleiben maskiert |

Danach bleibt `reproduce.py` als Werkzeug für künftige Audits. Die Messskripte bleiben ebenfalls.

### 5.3 Weitere Teile von K4

- **Abhängigkeiten (B-30, B-28):** docling, pillow und soupsieve in der Gruppe `documents`, transformers in
  der Gruppe `embeddings` und pytest in der Gruppe `dev` auf die behobenen Versionen heben, sofern Tests und
  Docling-Messung grün bleiben. Kein neues Paket. Die Abfrage über die PyPI-Schnittstelle wird als Skript in
  `scripts/` festgehalten und monatlich oder vor jedem größeren Schritt ausgeführt. Ein festes Verfahren in
  der CI bleibt F.
- **Tests und CI (B-20):**
  - Lauf auf `main` nach jedem Merge; tote Auslöser streichen.
  - `--durations` und eine Zeitgrenze je Test (`faulthandler_timeout`).
  - Der macOS-Lauf darf scheitern können.
  - Ein Netzriegel für die ganze Suite in `tests/conftest.py`.
  - Der Test, der als root scheitert, prüft die Unlesbarkeit über eine Ausnahme statt über Dateirechte.
  - Der Vertragstest der Kommandozeile wird auf die festgelegte Python-Version beschränkt oder robust gemacht.
- **Dokumentation (B-27):** ADR-069 in der Tabelle „Geltungsstatus heute“ für HTMX als „geplant“, ADR-061
  Sicherung als „geplant“, ADR-071 über die neue ADR abgelöst (in Teilen), README-Abschnitte zu Ausgaben,
  Löschung und Modellen.
- **Auditbericht:** Nach jedem Schritt wird die Spalte „Schritt“ in Abschnitt 8 um den Stand („behoben in
  PR …“) ergänzt; der Bericht selbst wird nicht umgeschrieben.

## 6. Offene Entscheidungen des Eigentümers

| Nr. | Frage | Empfehlung | Schritt |
|---|---|---|---|
| E1 | Annahme der ADR „Eine Prüfstelle für jeden Weg nach außen; Klassen von Modellendpunkten“ | annehmen, wie in 2.3 und 2.4 beschrieben | K1 |
| E2 | Gilt für administrativ vertrauenswürdige Endpunkte die Quellregel `EXTERNAL_PROCESS`? | ja | K1 |
| E3 | Vorschau und Arbeitsfassung: eigener geprüfter Weg oder ausdrücklich Anzeige? | eigener Weg mit Prüfung der Stufe und Sperren | K1 |
| E4 | Eingefrorene Modellbefehle: über die neue Prüfstelle führen oder bis C2.4 abschalten? | über die Prüfstelle führen | K1 |
| E5 | Annahme der ADR „Bereinigung historischer Fassungen und Schema-Vertrag“ | annehmen | K2 |
| E6 | Vorläufige Zielwerte P1 bis P7 | als vorläufig annehmen, auf dem Zielgerät prüfen | K3a |
| E7 | K3b und Journal-Modus gemeinsam mit D entscheiden | ja | K3b, D |
| E8 | Liegt der Bericht vom 25.11.2026 vor? Wenn ja, nachreichen; Abschnitt 3 des Auditberichts wird abgeglichen | – | K4 |

## 7. Was dieser Plan nicht ändert

C2.4 bleibt gesperrt. Kein Produktivcode ist geändert. Pull Request 185 enthält nur den Auditbericht, diesen
Plan und die Mess- und Nachstellungsskripte.

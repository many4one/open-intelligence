# Korrekturplan vor C2.4

| | |
|---|---|
| Grundlage | [Architektur- und Codeaudit II nach C2.3](architecture-audit-after-c2-3.md), Fassung 2, und die unabhängige Nachprüfung vom 28.11.2026 |
| Geprüfter Stand | `main`, Commit `e29a6c6` |
| Status | **Fassung 3, angenommen.** Der Eigentümer hat die Planung am 28.11.2026 angenommen (Entscheidungen E1 bis E8, Abschnitt 6; verbindliche Ergänzungen 1 bis 7) und K0 freigegeben. Beide ADRs sind mit Auflagen für die Umsetzung angenommen (Accepted). [ADR-079](../architecture/decisions/0079-one-decision-for-every-way-out-and-model-endpoint-classes.md) ist mit K1 umgesetzt; [ADR-080](../architecture/decisions/0080-traceable-erasure-and-content-contract.md) ist mit K2 umgesetzt und aktiv. **K0 ist umgesetzt und technisch abgenommen** (PR #186, Merge-Commit `d519440` vom 28.11.2026; Abnahme am 29.11.2026; lokale Abnahme auf dem Mac noch ausstehend). **K1 ist umgesetzt und abgenommen** (PR #190, Merge-Commit `3d3cc43` vom 30.11.2026, Auftrag #189; persönliche MacBook-Abnahme auf `03957db`; abschließende unabhängige Diff-Prüfung von `03957db` bis `1f2ab17` bestanden). Offen aus K1 und verbindlich weitergeführt: der Mehrfachfehler beim Bestätigen eines Laufnachweises (Schritt D) und die erzwungene Netzisolation vor dem produktiven Einsatz mit vertraulichen Dokumenten (`docs/plan.md`). **K2 ist umgesetzt, abgenommen und abgeschlossen** (Auftrag #192, PR #195, Merge-Commit `06cbc81` vom 5.12.2026, Baum gleich dem freigegebenen Stand `ca1f38b`; CI und Docling auf `main` grün): abschließende unabhängige Codeprüfung von `d56b91e` (`d56b91ef35dc048f90dffdca4667f0bb4f7a9483`) am 2.12.2026 bestanden; Festlegungen D1 und D3 angenommen; alle Restauflagen geschlossen; **MacBook-Abnahme am 5.12.2026 bestanden**, alle Kriterien A1 bis A10 erfüllt ([Anleitung und Protokoll](k2-abnahme-macbook.md)). **K3a ist umgesetzt und abgenommen** (Auftrag #198, PR #200, Merge-Commit `81644eb` vom 11.12.2026, abgenommen am Stand `5bd2351`): ganze Suite, Docling-Lauf und macOS-Prüfung der CI am selben Commit grün; die Abnahme von K1 und K2 ist auf dem MacBook wiederholt (4.3) und bestanden. Abgenommen mit benannten Ausnahmen, nicht mit erfüllten Zeitzielen für jede Seite: Artikelseiten, Prüfliste und Übersicht wachsen weiter mit dem Bestand ([Protokoll und Ausnahmen](k3a-zurueckgestellt.md#abnahme-von-k3a-am-11122026)). K3b und K4 nicht begonnen. |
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
   Schicht, keine neue Abhängigkeit. Versionsanhebungen vorhandener Pakete nur in K0 und K4 und nur, wenn
   sie eine bekannte Schwachstelle beheben; was dabei an transitiven Abhängigkeiten mitgeht, wird vollständig
   ausgewiesen.
5. **Fail closed bleibt.** Was eine Prüfung nicht sicher feststellen kann, verweigert sie.
6. **Architekturentscheidungen vorher.** Wo ein Schritt eine ADR braucht, wird sie als „Proposed“ vorgelegt
   und vom Eigentümer angenommen, bevor der Code entsteht. Änderungen an Transaktionsgrenzen nur nach
   gesonderter Freigabe (K3b).
7. **Kein dauerhafter Cache** für Berechtigungen, Sperren, Schutzstufen, Freigabe- oder Teilungsstand.

## 1. Übersicht und Reihenfolge

| Schritt | Ziel | Befunde | Architekturentscheidung | Grobe Schätzung |
|---|---|---|---|---|
| K0 | Erreichbare Schwachstelle der optionalen Dokumentverarbeitung schließen (**abgeschlossen**, PR #186) | B-30 (Pillow, GHSA-78g4-xqwv-q3g8) | keine | 0,5 bis 1 Tag |
| K1 | Schutzgrenzen und Modellverarbeitung (**abgeschlossen**, PR #190) | B-01, B-06, B-07, B-08, B-14 (Reste nach Abbruch), B-16 (Teil), B-22 | ADR-079 (angenommen, mit Auflagen) | 6 bis 9 Tage |
| K2 | Löschung und Wiederanlauf | B-02, B-03, B-11, B-13, B-24 (Teil), B-25, B-29 | ADR-080 (angenommen, mit Auflagen) | 5 bis 7 Tage |
| K3a | Performance ohne Änderung der Transaktionsgrenzen | B-04, B-05 (ohne Schritt 3), B-09 (Meldung), B-10, B-17, B-18, B-19 | keine; ein Schemaschritt nur für Indizes | 4 bis 6 Tage |
| K3b | vorgangsbezogener Lesestand | B-05 (Schritt 3), B-15 | eigene ADR; mit dem Journal-Modus in D, **nur wenn K3a seine Abnahme besteht** (E7) | offen |
| K4 | Abnahme | B-20, B-27, B-28, B-30 (Rest) und die Abnahme jedes Schritts | keine | je Schritt enthalten, dazu 1 bis 2 Tage |

Die Schätzungen sind Einschätzungen für eine Person mit KI-Unterstützung, einschließlich Tests und Prüfrunden.

**Reihenfolge: nacheinander, je ein Pull Request.** K0, dann K1, dann K2, dann K3a. K1 und K2 berühren beide
`knowledge/store.py` und `knowledge/export.py`. Nacheinander entstehen keine Konflikte, und die Messungen von
K3a gelten für den Stand nach K1 und K2. Jeder Schritt beginnt erst, wenn der vorige gemergt ist. Ein Schritt
mit einer ADR beginnt erst, wenn die ADR angenommen ist (für K1 und K2 erfüllt).

**K3b.** Besteht K3a seine Abnahme (4.3), wird K3b mit der Entscheidung über den Journal-Modus in Schritt D
entschieden. Besteht K3a sie nicht, wird K3b vor C2.4 nötig; dann lege ich zuerst eine ADR zur Freigabe vor.

**Freigabe von C2.4** schlage ich vor, wenn K0 bis K3a umgesetzt und abgenommen sind (einschließlich der
Abnahme auf macOS und dem Zielgerät, 5.1), ADR-079 und ADR-080 angenommen sind und die Zielwerte von K3a auf
dem Zielgerät erfüllt oder begründet angepasst sind.

## 1a. K0: erreichbare Schwachstelle der Dokumentverarbeitung

**Abgeschlossen.** Umsetzung und Nachweise: [k0-dokumentverarbeitung.md](k0-dokumentverarbeitung.md).
PR #186, Merge-Commit `d519440` vom 28.11.2026; CI auf `main` für diesen Commit grün; technische Abnahme durch den Eigentümer am
29.11.2026. Über den geplanten Umfang hinaus: Docling 2.154.0 statt einer Version ab 2.132.0 (jede frühere bringt
eigene erreichbare Einträge mit), soupsieve 4.1.3, und zwei Regeln in `documents/extract.py` gegen zwei Fehler
der neuen Docling-Version (weiche Trennstriche im Text, Seitenzahlen als Absätze), vom Eigentümer genehmigt.
Noch offen: die lokale Abnahme auf dem Mac (wird gesondert nachgetragen). Nicht Teil von K0 und nicht begonnen:
die Qualitätsgrenzen G1 bis G4 der PDF-Extraktion (Issue #187) und die Neuverarbeitung bereits verarbeiteter
PDFs, die später kontrolliert erfolgt.

- **Ziel:** Die wahrscheinlich erreichbare Schwachstelle GHSA-78g4-xqwv-q3g8 (Pillow 12.3.0, High) ist behoben,
  bevor weitere Schritte beginnen.
- **Umfang:** Pillow auf 13.0.0 und Docling auf eine Version ab 2.132.0 in `uv.lock`; kein neues Paket, keine
  Codeänderung, solange die Tests grün bleiben. Erlaubt ist eine Anpassung der Docling-Aufrufe in
  `documents/extract.py`, wenn die neue Version sie verlangt; sie wird einzeln begründet.
- **Rückfall**, falls die Anhebung weitere Änderungen verlangt: Bis zur Anhebung nehmen `originals import` und
  `documents process` keine DOCX-, PPTX- und XLSX-Dateien für Docling an. Das wird vorher vorgelegt.
- **Abnahme:**
  - vollständige Suite ohne root grün;
  - Workflow `documents-docling.yml` grün, mit Messung auf den Beispieldokumenten;
  - die Abfrage der Schwachstellen zeigt für Pillow und Docling keine offenen Einträge mehr aus Anhang E;
  - Lauf auf macOS.
- **Risiko:** Eine neue Docling-Version kann andere Blöcke liefern; die Docling-Tests und die Messung zeigen das.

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
| Interne Arbeitsausgaben | Vorschau und Markdown-Arbeitsfassung (Kommandozeile und Redaktion) | nur Sichtbarkeit | eigener geprüfter Weg „interne Arbeitsausgabe“ (E3): Stufe und Sperren werden geprüft, Weitergaberegeln nicht |
| Bereichsübergreifend im Speicher | Teilung, Recherchefreigabe | eigene, fail-closed Prüfungen | unverändert; sie werden in der Prüfstelle als Wege geführt, damit die Liste der Wege an einer Stelle steht |
| Modellaufrufe | `analyze-original`, Berichtspipeline (beide eingefroren), künftig C2.4 | Prüfung nur für nicht gelistete Endpunkte, mit einer Kopie | Prüfung vor jeder Anfrage, für jeden Endpunkt, mit allen Kopien, Sperren und vererbten Stufen |
| Eingefrorene Ausgaben | Berichtsexport, Git-Push der Bewertungen | keine | Berichtsexport über die Prüfstelle; Git-Push enthält keine Inhalte eines Arbeitsbereichs (Goldkorpus) und wird so dokumentiert |
| Netz | Connector-Abrufe | keine | R1 |

### 2.3 Architekturentscheidung: Auflösung, Entscheidung, Durchsetzung (ADR-079, Abschnitte 1 bis 4)

**Heute:** `authorize(ctx, authority, way, originals=[(store, retrieval), …])`. Der Aufrufer stellt die Paare
zusammen, und die Prüfstelle prüft nur, was sie bekommt. `analyze-original` übergibt eine Kopie, der Export
übergibt gar keine Originale und prüft sie getrennt (`Exporter._passable`). So entsteht B-06.

**Drei Teile mit getrennter Verantwortung:**

| Teil | Aufgabe | Ort | hängt ab von |
|---|---|---|---|
| Fachliche Auflösung | macht aus einem Gegenstand (Artikelfassung, Sammlungsfassung, Aussagen, Fall, Originale) die schutzrelevanten Tatsachen: genau der Inhalt, der hinausgeht, die Originale, Teilungen und Grundlagen mit ihren vermerkten Stufen, die Freigabe mit ihrem Zweck | im Modul, dem der Gegenstand gehört: `knowledge/`, `cases/`, `data/` | eigene Speicher und `data/` |
| Zentrale Schutzentscheidung | entscheidet einen Weg für einen Gegenstand; liest Stufe, alle Kopien, Quellregeln und Sperren selbst und fragt den Gegenstand **im Moment der Entscheidung** nach seinen Tatsachen; fail closed | `data/protection.py` | nur `data/` |
| Technische Durchsetzung | gibt Inhalt nur so hinaus, wie die Entscheidung es erlaubt: ein Schreiber für Dateien, ein Wächter in jedem Modelladapter | `data/output.py` (neu, klein), `ai/model.py` | `data/protection.py` |

**Keine zyklische Abhängigkeit.** `data/` importiert `knowledge/` weder auf Modulebene noch in einer Funktion.
Die Entscheidung definiert ein kleines Protokoll („Gegenstand“ mit `facts(ctx, authority)`), das `knowledge/`
und `cases/` umsetzen. Das ist Umkehrung der Abhängigkeit, keine neue Schicht: Es gibt von Anfang an zwei
Umsetzungen in zwei Paketen. Ein Test über die Importe verlangt, dass kein Modul unter `data/` aus
`knowledge/`, `cases/`, `comparison/` oder `redaktion/` importiert.

**Keine überladene zentrale Funktion.** Eine Funktion je Frage: `decide_output` für Dateiausgaben,
`decide_model_request` für Modellanfragen. Stufentabelle, Kopienregel und Sperrregel sind kleine Helfer daneben.

**Bindung an den ausgegebenen Inhalt.** Die Tatsachen enthalten den SHA-256 des genauen Inhalts, der
hinausgeht: bei Dateien das Verzeichnis aller Dateien mit ihren Prüfsummen, bei Modellanfragen die Prüfsumme
des Anfragekörpers. Dazu kommen die Kennung und der SHA-256 der geprüften Fassung, die SHA-256 aller Quellen,
der Zweck und bei Modellaufrufen der aufgelöste Endpunkt. Die Entscheidung gibt einen **Bescheid** zurück, der
das alles enthält:

- Der Schreiber vergleicht vor dem Verschieben die Prüfsummen der bereitgestellten Dateien mit dem Bescheid.
- Der Wächter vergleicht vor dem Senden die Prüfsumme der Anfrage und den Endpunkt mit dem Bescheid.

Ein Aufrufer kann also nicht einen zulässigen Gegenstand prüfen lassen und danach einen anderen oder
veränderten ausgeben. Ein Bescheid gilt einmal und wird nicht gespeichert, außer als Nachweis.

**Stufen an einer Stelle (B-08).** Eine Tabelle in `data/protection.py` legt je Stufe fest, welche Wege
erlaubt sind, und ordnet die Stufen. Import, Entscheidung und `Articles.propose` fragen diese Tabelle statt der
Literale. Eine Stufe, die nicht in der Tabelle steht, erlaubt nichts. Fehlt die Stufe des Bereichs oder einer
vererbten Quelle, ist sie unbekannt oder unlesbar, wird jeder Weg abgelehnt.

### 2.4 Architekturentscheidung: Klassen von Modellendpunkten (ADR-079, Abschnitt 5)

| Klasse | Bedeutung | `standard` | `keine_externe_ki` | unbekannte Stufe |
|---|---|---|---|---|
| **extern** | weder lokal noch administrativ freigegeben | nur mit Zustimmung für den Lauf und `EXTERNAL_PROCESS` jedes Originals | abgelehnt | abgelehnt |
| **administrativ vertrauenswürdig** | entfernter Endpunkt, den die Bedienperson zur eigenen Infrastruktur erklärt (heute `OI_TRUSTED_MODEL_ENDPOINTS`) | ohne Zustimmung je Lauf; `EXTERNAL_PROCESS` jedes Originals **erforderlich** (E2) | **abgelehnt** | abgelehnt |
| **lokal** | das Modell läuft auf diesem Rechner, unter den technischen Bedingungen und betrieblichen Sicherungen unten | erlaubt | erlaubt | abgelehnt |

Die Klasse leitet die Entscheidung aus Konfiguration und Verbindung ab; der Aufrufer meldet sie nicht. Ein
Eintrag in `OI_TRUSTED_MODEL_ENDPOINTS` macht einen Endpunkt nie lokal und hebt keine Stufe auf. Bei
`keine_externe_ki` sind entfernte Endpunkte, externe Proxys und Tunnel ausgeschlossen, soweit das System sie
erkennen kann.

**Technische Bedingungen für „lokal“** (alle nötig):

- Die Verbindung geht an eine Schleifenadresse oder einen Unix-Socket, geprüft an der aufgelösten Adresse.
- Für diese Verbindung wird kein Proxy benutzt, Weiterleitungen werden nicht befolgt.
- Der Endpunkt ist für den Bereich als lokale Laufzeit eingetragen: Laufzeit, Modell, Prüfsumme der Modelldatei,
  wer, wann.
- Wo die Plattform es erlaubt, wird geprüft, ob der Prozess am Port zur eingetragenen Laufzeit gehört. Das ist
  eine Plausibilitätsprüfung.

**Diese Bedingungen sind keine Garantie für lokale Verarbeitung.** Eine Schleifenadresse und die Erklärung der
Bedienperson beweisen nichts. Ein Tunnel, `socat` oder ein lokaler Proxy kann den Port weiterreichen. Die
Laufzeit selbst kann Anfragen an Cloud-Modelle oder entfernte Back-Ends weitergeben. Ein anderer Prozess kann
den Port bedienen. Und keine Prüfung sieht, welche Verbindungen der bedienende Prozess seinerseits aufbaut.

**Verbindliche betriebliche Sicherungen für geschützte Verarbeitung.** Ein Bereich mit `keine_externe_ki` darf
ein Modell nur nutzen, wenn die Bedienperson diese Sicherungen einhält. Die Betriebsdokumentation nennt sie
als verbindlich, mit einer Prüfliste für macOS und Linux:

1. Die Laufzeit hat beim Bedienen keinen Netzzugang (Anwendungs-Firewall unter macOS, eigener Netz-Namensraum
   unter Linux); ein Modell herunterzuladen ist ein eigener, bewusster Schritt.
2. Die Laufzeit bietet keine Cloud- oder Fernmodelle an; die eingetragene Modelldatei liegt lokal, mit
   vermerkter Prüfsumme.
3. Auf dem eingetragenen Port endet kein Tunnel, Proxy oder Portweiterleitung.
4. Den Rechner benutzt nur die Bedienperson (Trennung von Benutzern und Mandanten ist Schritt E).

Das System vermerkt mit jedem Lauf die Eintragung und das Ergebnis der technischen Prüfungen. Ob die
Sicherungen eingehalten wurden, kann es nicht vermerken. Eine Stufe, die Netzisolation technisch erzwingt,
bleibt E und R.

### 2.5 Schlussprüfung, Zwischenablage, abgebrochene Ausgaben (ADR-079, Abschnitte 6 und 7)

- **Zwei Zeitpunkte.** Entschieden wird am Anfang und noch einmal im letzten Moment: bei Dateien unmittelbar
  vor dem Verschieben in das Ziel, bei Modellen vor jeder einzelnen Anfrage. Der Wächter sitzt im Modelladapter;
  ein Adapter ohne Bescheid kann nicht senden.
- **Zwischenablage im kontrollierten lokalen Speicher.** Ausgaben entstehen in `<speicher>/ausgaben/<uid>/`,
  nicht im Zielverzeichnis und nicht im temporären Verzeichnis des Systems. Vertrauliche Inhalte stehen also vor
  der letzten Entscheidung in keinem externen, synchronisierten oder öffentlich erreichbaren Verzeichnis.
  Voraussetzung ist, dass der Speicher selbst nicht in einem synchronisierten Ordner liegt. Das ist eine
  betriebliche Anforderung; die Redaktion warnt, wenn sie einen bekannten Synchronisierungsordner erkennt.
- **Gleiches Dateisystem:** nach der letzten Entscheidung ein Umbenennen in einem Schritt.
- **Anderes Dateisystem:** nach der letzten Entscheidung Kopie in ein verborgenes Verzeichnis neben dem Ziel,
  `fsync`, dann Umbenennen. Inhalt erreicht das Zieldateisystem erst nach der letzten Entscheidung. Ein Abbruch
  während der Kopie hinterlässt ein unvollständiges verborgenes Verzeichnis, das die nächste Ausgabe meldet und
  entfernt.
- **Symbolische Links:** Das Ziel wird einmal aufgelöst. Ein Ziel, das existiert, im Speicher liegt oder über
  einen nach der Auflösung eingefügten Link führt, wird abgelehnt. Dateien werden exklusiv und ohne Folgen von
  Links angelegt.
- **Parallele Ausgaben:** jede mit eigener Zwischenablage und exklusiver Sperre darauf. Zwei Ausgaben in dasselbe
  Ziel werden über eine Sperre auf den aufgelösten Zielpfad nacheinander ausgeführt; die zweite findet das Ziel
  vor und wird abgelehnt.
- **Aufräumen ohne Schaden:** Eine Zwischenablage, deren Sperre sich ohne Warten nehmen lässt, gehört zu einem
  beendeten Prozess und wird entfernt. Ist die Sperre gehalten, gehört sie zu einer laufenden Ausgabe und bleibt
  unberührt.
- **Synchronisierte Ziele:** Liegt das Ziel in einem erkannten Synchronisierungsordner (iCloud Drive, Dropbox,
  OneDrive, Google Drive), wird eine Ausgabe aus einem Bereich mit `keine_externe_ki` abgelehnt. Die Erkennung
  ist heuristisch und ersetzt nicht die Wahl des Ziels durch die Bedienperson.
- **Vermerk und Verschieben.** Beim Export bleibt die Reihenfolge wie heute (Schlussprüfung unter der
  Schreibsperre, Verschieben, `COMMIT`), weil eine Änderung der Transaktionsgrenze K3b vorbehalten ist. Ein
  vermerkter Export ohne Ordner und ein Ordner ohne Vermerk werden beim Lesen der Exportliste gemeldet.
- **Grenzen der Schlussprüfung, ausdrücklich dokumentiert:** Ist Inhalt einmal ins Ziel verschoben oder eine
  Anfrage gesendet, kann das System ihn nicht zurückholen. Eine Sperre, ein Widerruf oder eine strengere Stufe
  nach der letzten Entscheidung wirkt erst auf die nächste Ausgabe oder Anfrage. Eine laufende Übertragung wird
  nicht zurückgenommen; der Bericht und die Dokumentation versprechen das nicht.

### 2.5a Verantwortungsgrenzen (ADR-079, Abschnitt 8; Anhang D des Auditberichts)

| Bereich | Verantwortung des Systems | Verantwortung der Bedienperson |
|---|---|---|
| Speicherverzeichnis mit Zwischenablage | Stufen, Sperren, Löschung, Entscheidungen | Speicher nicht in synchronisierten oder ungewollt gesicherten Ordnern; Festplattenverschlüsselung |
| Zielverzeichnisse | Entscheidung und Bescheid bis zum Verschieben | alles danach |
| Modellendpunkte | Klasse, technische Prüfung, Entscheidung vor jeder Anfrage, Protokoll | betriebliche Sicherungen (2.4) |
| Terminal | zeigt, was der Befehl zeigt | Umleitung, Protokolle, Bildschirmfreigabe |
| Browser der Redaktion | `no-store`, CSP, keine Skripte; Downloads sind entschiedene Wege | was der Browser behält |
| Chrome-PDF-Druck | Profil in der Zwischenablage des Speichers, wird mit ihr entfernt; Hintergrundnetz aus | – (nicht geprüft, was Chrome im Profil ablegt) |
| Docling und andere Dokumentbibliotheken | offline, im Prozess | – (nicht geprüft, ob sie temporäre Dateien außerhalb anlegen; dokumentiert) |
| Temporäres Verzeichnis des Systems | wird für Inhalte nicht benutzt | – |
| Protokolle | nur stderr, keine Inhalte außer Meldungen | wohin stderr geht |
| Synchronisierungs- und Sicherungsdienste | lehnt synchronisierte Ziele bei `keine_externe_ki` ab (heuristisch), warnt bei synchronisiertem Speicher | welche Ordner synchronisiert werden; Sicherungen (D) |

### 2.6 Eingefrorene Bausteine (E4)

`analyze-original` und die Berichtspipeline senden heute Inhalte an Modelle. Nach `docs/eingefroren.md`
dürfen eingefrorene Bausteine geändert werden, um die Sicherheit zu erhalten. Entschieden (E4): Sie werden an
die neue Prüfstelle angebunden, ohne darüber hinausgehende funktionale Erweiterung:

- **`analyze-original` und Berichtspipeline:** Sie benutzen die neue Prüfstelle und den neuen Adapter.
  Mehr wird nicht geändert. C2.4 übernimmt den Adapter; in `docs/plan.md` wird er wieder als aktiv geführt.
- **Berichtsexport (`report --out-dir`):** über die Prüfstelle wie jede Ausgabe.
- **Git-Push der Bewertungen und Goldkorpus-Zwischenspeicher:** enthalten keine Inhalte eines Arbeitsbereichs;
  das wird in Anhang D und in `docs/eingefroren.md` vermerkt.

### 2.7 Weitere Teile

- **Bereich aus der Kommandozeile, nicht aus der Auftragsdatei (B-16, Teil).** `comparison.run` und
  `package.build` erhalten Kontext und Autorität vom Adapter. Nennt eine Auftragsdatei einen anderen Bereich,
  wird abgebrochen.
- **Weitergaberegel für interne Uploads** gilt für alle Ausgaben an Dritte (heute nur im Artikelexport).

### 2.8 Betroffene Komponenten

`data/protection.py` (Entscheidung, Protokoll „Gegenstand“, Stufentabelle), `data/output.py` (neu: Zwischenablage, Bescheidprüfung, Verschieben), Auflöser in `knowledge/` (Artikel- und Sammlungsfassungen, Aussagen) und `cases/` (Fall), `data/scope.py` (nur lesend benutzt), `knowledge/export.py`, `knowledge/collections.py`,
`knowledge/articles.py` (Stufenlogik), `knowledge/store.py` (`propose`, `_external_permitted`),
`cases/package.py`, `cases/cli.py`, `comparison/cli.py`, `comparison/run.py`,
`acquisition/originals_cli.py`, `acquisition/imports.py` (Stufentabelle), `graph/cli.py`, `ai/model.py`,
`ai/cli.py`, `reports/cli.py`, `reports/pipeline.py`, `redaktion/writing.py`, `redaktion/sources.py`,
`docs/architecture/decisions/` (ADR-079, Tabelle „Geltungsstatus heute“), `README.md`, `docs/reports.md`,
`docs/eingefroren.md`, `tests/cli_contract.json`.

### 2.9 Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Bisher erlaubte Ausgaben werden abgelehnt (Bereiche ohne Stufe, interne Uploads im Fallpaket) | Meldung nennt den Grund und den Weg zur Abhilfe (`workspace protect`); in der PR-Beschreibung als gewollte Verhaltensänderung aufgeführt |
| Der Vertrag der Kommandozeile ändert sich (neue Ablehnungen, wegfallende Optionen) | Änderung von `tests/cli_contract.json` einzeln ausgewiesen und begründet |
| Die Prüfstelle wird langsamer, weil sie mehr selbst ermittelt | K3a misst danach; keine Entscheidung wird zwischengespeichert |
| Bedienpersonen mit gemieteter GPU verlieren bei `keine_externe_ki` die Modellnutzung | gewollt; in README und `docs/reports.md` erklärt |
| Änderung an eingefrorenem Code | auf die Anbindung an die Prüfstelle beschränkt (E4) |

### 2.10 Abnahmekriterien K1

1. Für jeden der 18 Wege aus Anhang D gibt es einen Test, der zeigt: Ohne Stufe, mit unbekannter Stufe und (wo
   zutreffend) bei `keine_externe_ki` entsteht nichts und wird nichts gesendet. Jeder dieser Tests ist auf
   `e29a6c6` rot, soweit der Weg dort ungeprüft war.
2. Für jeden Weg an Dritte führen zur Ablehnung: ein gesperrtes Original, ein gelöschtes Original, eine Kopie
   mit verbietender Quellregel neben einer erlaubenden, eine widerrufene Teilung, ein interner Upload ohne
   öffentliche Herkunft.
3. **Bindung:** Ein Test lässt einen zulässigen Gegenstand entscheiden und versucht dann, andere oder
   veränderte Dateien (oder eine andere Anfrage, einen anderen Endpunkt) mit diesem Bescheid auszugeben; das wird
   abgelehnt. Ein Bescheid lässt sich nicht zweimal benutzen.
4. **Änderung während des Vorgangs:** je Weg eine Sperre, ein Widerruf oder eine strengere Stufe zwischen
   Vorprüfung und letzter Entscheidung. Danach liegt nichts im Ziel, auch keine Zwischenablage.
5. **Zwischenablage:** Vor der letzten Entscheidung liegt kein Byte des Inhalts im Zielverzeichnis. Geprüft
   wird das mit einem Ziel auf einem anderen Dateisystem (tmpfs) und mit einem Abbruch an jeder Stelle des
   Schreibers (Kindprozesse). Ein Ziel mit symbolischem Link wird abgelehnt. Zwei parallele Ausgaben in dasselbe
   Ziel: genau eine gelingt. Das Aufräumen entfernt die Zwischenablage eines beendeten Prozesses und lässt die
   eines laufenden unberührt. Ein Ziel in einem erkannten Synchronisierungsordner wird bei `keine_externe_ki`
   abgelehnt.
6. **Modellaufrufe:**
   - Ein Endpunkt aus `OI_TRUSTED_MODEL_ENDPOINTS` wird bei `keine_externe_ki` abgelehnt, bei `standard` nur
     mit `EXTERNAL_PROCESS` jedes Originals zugelassen.
   - Ein Name, der auf eine Schleifenadresse zeigt, gilt nicht als lokal; ein gesetzter Proxy wird nicht
     benutzt.
   - Ein gesperrtes Original oder eine andere Kopie mit verbietender Regel stoppt den Lauf.
   - Eine Stufenänderung zwischen zwei Anfragen stoppt den Lauf vor der nächsten Anfrage.
7. **Architektur:** Ein Test über die Importe verlangt, dass `data/` nichts aus den Fachmodulen importiert,
   auch nicht verzögert. Ein Test listet alle Aufrufer der Entscheidung und alle Module, die außerhalb des
   Speichers schreiben oder Netzverbindungen öffnen; ein neuer bricht den Test, bis er in der Tabelle der Wege
   steht.
8. Die Szenarien `wege-hinaus`, `interner-upload` und `gesperrt-extern` aus `reproduce.py` sind als
   Regressionstests übernommen und zeigen Ablehnung.
9. **Auflagen des Eigentümers zu ADR-079 (Abschnitt 9 der ADR):**
   - Tests versuchen, als regulärer Aufrufer einen selbst gebauten Gegenstand, unvollständige Tatsachen und
     einen selbst erzeugten Bescheid einzuschleusen; alle drei werden abgelehnt.
   - Ein Bescheid wird für einen anderen Bereich, eine andere Autorität, einen anderen Weg, ein anderes Ziel
     oder einen anderen Vorgang abgelehnt.
   - Wettlauftests zwischen letzter Prüfung und Ausgabe: Zielpfad und symbolischer Link werden nach der
     Prüfung getauscht, eine bereitgestellte Datei wird nach der Prüfung geändert, der Endpunkt löst nach der
     Prüfung anders auf, die tatsächlich verbundene Adresse weicht vom Bescheid ab. In jedem Fall geht nichts
     hinaus. Die bestehenden Sperrtests bleiben unverändert grün.
   - Die Dokumentation nennt die Vertrauensgrenze (Schutz gegen Programmierfehler, nicht gegen fremden Code im
     selben Prozess).
   - Chrome und Docling sind auf ausgehende Verbindungen und temporäre Dateien untersucht; das Ergebnis steht
     in Anhang D. Was nicht untersucht ist, steht dort als nicht untersucht und nirgends als Zusicherung.
   - Die Oberfläche (später, C2.4) unterscheidet „administrativ eingetragenes lokales Modell“ von „technisch
     nachgewiesener Netzisolation“; K1 legt dafür die zwei getrennten Angaben im Protokoll eines Laufs an.
10. In der Tabelle „Geltungsstatus heute“ wechselt ADR-079 von „geplant“ auf „aktiv“; ADR-071 und ADR-039 sind
   dort als „abgelöst (in Teilen)“ vermerkt. Die Betriebsdokumentation enthält die verbindlichen Sicherungen aus 2.4
   und die Grenzen aus 2.5.
11. **Dateisystemgrenzen unter macOS (verbindlich vor dem Merge von K1, festgelegt in der dritten Codeprüfung
   von Prüfpunkt 1):** Die Tests des Schreibers über Dateisystemgrenzen laufen auf macOS mit einem zweiten
   Dateisystem (`OI_TEST_OTHER_FS`, zum Beispiel eine RAM-Disk) und bestehen, im macOS-Workflow und auf dem
   MacBook des Eigentümers. Befehle: Anhang D des Auditberichts.
12. Allgemeine Abnahme nach K4.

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

### 3.3 Architekturentscheidung: Abschluss erst nach Nachweis (ADR-080, Abschnitt 1)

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

### 3.4 Architekturentscheidung: vermerkte Bereinigung historischer Fassungen (ADR-080, Abschnitte 2 und 3)

- **Bindung:** Jede Änderung einer historischen Zeile gehört zu genau einem Bereinigungsvermerk: die auslösende
  Löschung (`uid` der Sperre mit Modus `deleted`), Tabelle, `uid` der Zeile, Spalte, Zustand vorher und nachher,
  Zeitpunkt.
- **Kein Wiederverwenden:** Trigger lassen eine Änderung nur zu, wenn für genau diese Zelle im selben Vorgang
  ein offener Vermerk besteht. Ein Folgetrigger setzt ihn auf „angewendet“; zurückgesetzt wird er nie. Eine
  zweite Änderung derselben Zelle braucht einen neuen Vermerk mit neuer Ursache. Die Trigger schützen vor
  Programmfehlern, nicht vor jemandem, der die Datei bearbeiten kann. `knowledge verify` rechnet die heutigen
  Prüfsummen bereinigter Zeilen nach und vergleicht sie mit dem letzten Vermerk.
- **Welche Prüfsummen gespeichert werden:** Der Vermerk speichert nie den gelöschten Wortlaut. „Vorher“ ist nur
  eine Prüfsumme, die schon gespeichert war (Fassung, Passage, Manifest); das verrät nichts Neues. Für Zellen
  ohne gespeicherte Prüfsumme (Titel, Zweck, Vermerk) wird **keine** neue Prüfsumme des alten Werts gebildet:
  Eine Prüfsumme eines kurzen Textes ließe sich durch Raten bestätigen. Die SHA-256 im Grabstein eines
  gelöschten Originals bleibt eine dokumentierte Grenze.
- **Eine Prüfsummenregel je Tabelle**, benutzt beim Speichern und beim Bereinigen; `_erase_wording` rechnet
  nicht mehr selbst:

  | Tabelle | Regel heute | Folge einer Bereinigung |
  |---|---|---|
  | `article_versions` | `digest(body)`; der Titel gehört nicht dazu | bereinigter Text: neuer SHA-256. Bereinigter **Titel**: SHA-256 bleibt, die Freigaben der Fassung gelten über den Vermerk nicht mehr. Heute würde `_erase_wording` bei einem Titel `digest(new)` aus dem Titel bilden; das wird durch die Tabellenregel ausgeschlossen |
  | `passages` | Text: `canonical([kind, label, text])`; Kontext aus den Prüfsummen der Nachbarn und, bei übernommenen Passagen, dem Abschnitt | bereinigter Text: neuer Text-Hash **und** neuer Kontext-Hash aller Nachbarn (heute nicht nachgerechnet); bereinigter Abschnitt oder Tabellenkopf: Kontext neu, wo er dazugehört |
  | `collection_versions` | `_sha(kind, title, parts)`; der Titel gehört dazu | bereinigter Titel: neuer SHA-256, Freigaben auf den alten gelten nicht mehr; der heutige Trigger lässt das nur mit Vermerk zu |
  | `exports`, `collection_exports` | Prüfsumme des Manifests | Manifest wird in seinen JSON-Zeichenketten bereinigt; der Export gilt als „betroffen durch Löschung“ |

- **Freigaben** werden zuverlässig ungültig, und vermerkte Exporte nennen die Löschung als Ursache.

### 3.5 Inhaltsvertrag für alle Speicher (ADR-080, Abschnitt 4)

Ein Test liest die Schemata aller Datenbanken (`wissen.sqlite3`, `cases.sqlite3`, `documents.sqlite3`,
`graph.sqlite3`, `index.sqlite3`, `aussagenindex.sqlite3`) und verlangt für **jede Spalte jedes Typs** genau eine
Einordnung. Dazu gehören Spalten ohne Typ (Volltexttabellen und ihre Begriffstabellen `*_fts_idx.term`),
BLOB-Spalten (Einbettungsvektoren, Indexdaten) und JSON in Textspalten (Manifeste, `history_refs.inputs` und
`snapshot`, `model_runs.configuration` und `inputs`, Teilelisten von Sammlungen).

| Einordnung | Bedeutung | Behandlung beim Löschen |
|---|---|---|
| Wortlaut | kann Wortlaut einer Quelle enthalten | bereinigt, bei JSON innerhalb der Zeichenketten |
| Inhalt der Zeile | Inhalt eines Originals oder daraus abgeleitet (Zitate, Abschnitte, Momentaufnahmen, Vektoren, Indexdaten) | Zeile gelöscht oder geleert; Volltextindex danach optimiert |
| ohne Inhalt | Codes, Prüfsummen, Zeitpunkte, Kennungen, Name der Bedienperson | bleibt |
| Ausnahme | Freitext, der bleibt, mit schriftlicher Begründung | bleibt |

Derselbe Vertrag gilt für **Dateien** je Verzeichnis des Speichers: Objekte, Textfassungen, Analysen, Berichte,
Journal, Bereichsmanifest, Recherchefreigaben, Zwischenablage der Ausgaben. Eine neue Spalte oder Dateiart ohne
Einordnung lässt den Test scheitern. Die Einordnung steht als Tabelle im Code neben `WORDING`.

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
`knowledge/collections.py` (Ursache „betroffen durch Löschung“), `docs/deployment.md`, `README.md`, ADR-080.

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
5. **Inhaltsvertrag:** Der Test scheitert, wenn eine Spalte oder Dateiart ohne Einordnung hinzukommt (Nachweis
   mit einer Testspalte, einer BLOB-Spalte und einer neuen Datei). Auf `e29a6c6` scheitert er an den sieben
   Spalten aus B-03.
6. **Prüfsummen:** Für jede Tabelle aus 3.4 ergeben Speichern und Bereinigen derselben Inhalte dieselbe
   Prüfsumme. Für jede bereinigbare Spalte (auch `article_versions.title`, `passages.section`,
   `collection_versions.title`) prüft ein Test: Die Fassungsprüfsumme ist richtig, die Kontextprüfsummen der
   Nachbarn sind nachgerechnet, Freigaben gelten nicht mehr, und Exporte melden „betroffen durch Löschung“.
7. **Vermerke:** Ohne offenen Vermerk lehnen die Trigger jede Änderung einer Fassung ab. Ein angewendeter
   Vermerk lässt keine zweite Änderung zu. Ein Vermerk einer anderen Zelle oder einer Sperre ohne Löschung
   lässt keine Änderung zu. Kein Vermerk enthält den gelöschten Wortlaut oder eine neue Prüfsumme eines Werts
   ohne vorher gespeicherte Prüfsumme.
8. `secure_delete=1` in jedem Speicher; Test unter dem Python 3.12.14 aus `uv`, auf `e29a6c6` rot für die
   Falldatenbank.
9. Die Szenarien `loeschung-textdatei`, `loeschung-freitext` und `falldatenbank` aus `reproduce.py` sind als
   Regressionstests übernommen.
10. **Auflagen des Eigentümers zu ADR-080 (Abschnitt 6 der ADR):**
    - Mit offenem Vermerk wird eine Änderung der Zelle abgelehnt, die nicht genau die zulässige Bereinigung ist
      (anderer neuer Wert, anderer Text als „alter Wert mit ersetztem Wortlaut“).
    - Alle Vermerke einer Löschung werden in einer Transaktion geschrieben und angewendet. Ein Abbruch
      mittendrin hinterlässt weder einen offenen Vermerk noch eine halb bereinigte Zeile; nach Abschluss ist
      kein Vermerk offen oder wiederverwendbar.
    - Hintergrundaufträge: Ein Import-, Index-, Vorprüf- oder Exportauftrag, der vor der Löschung begann,
      schreibt danach nichts vom gelöschten Original in Speicher, Index oder Zwischenablage (Tests je Auftragsart
      mit einer Löschung mitten im Auftrag).
    - Die bestehenden Tests zu Löschsperren, Widerruf und zulässigen Kopien bleiben unverändert grün.
    - Die Hash-Tests aus Punkt 6 decken ausdrücklich die Titeländerung ohne Änderung des Texthashes und die
      Kontext-Hashes benachbarter Passagen ab.
11. In der Tabelle „Geltungsstatus heute“ wechselt ADR-080 von „geplant“ auf „aktiv“. Allgemeine Abnahme nach K4.

## 4. K3: Performance ohne Verlust der Sicherheitsgarantien

### 4.1 K3a: nachgewiesene Ursachen beseitigen, ohne Transaktionsgrenzen zu ändern

| Maßnahme | Befund | Wirkung, gemessen oder erwartet | Garantie bleibt, weil |
|---|---|---|---|
| Suche nach einem vollständigen SHA-256 über den Index des Originalspeichers; Präfixe wie bisher | B-04 | Gegenprobe gemessen: `status()` bei 10.000 Dokumenten 0,237 s → 0,013 s | gleiches Ergebnis, gleiche Prüfung jeder Kopie |
| Fehlende Indizes nach den Abfrageplänen; Maßstab sind vollständige Durchläufe großer, wachsender Tabellen in punktuellen Abfragen, nicht jedes `SCAN` (`blocks(target_kind, target_id)`, `text_releases(claim)`, `verifications(evidence)`, `claims(supersedes)`, `text_versions(original_sha256)`, `article_events(version)`, `collection_events(version)`, `shares(claim)`, `claims(case_name)`); ein Schemaschritt nur mit `CREATE INDEX` | B-05 | mit 10.000 Sperren: `Articles.version()` 1,47 s auf Grundlage der Messreihe; Ziel: unabhängig von der Zahl der Sperren | Indizes ändern keine Ergebnisse |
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

### 4.3 Abnahmekriterien K3a (vorläufig angenommen, E6; auf dem Zielgerät zu prüfen)

**Messbedingungen.**
- Vorher und nachher auf **identischen Datensätzen** und **identischer Hardware**, mit `scripts/audit/measure.py`.
  Die Datensätze entstehen mit festem Startwert und werden als Datei aufbewahrt (nicht eingecheckt), damit
  „vorher“ und „nachher“ dieselben Daten messen.
- Die Datensätze enthalten Schutzinhalte, nicht nur Normalfälle: Bereiche mit `standard` und `keine_externe_ki`,
  gesperrte und gelöschte Originale, Textfassungen und Aussagen (mindestens 1 % der Aussagen, dazu eine Reihe
  mit 0, 1.000 und 10.000 Sperren), aktive, widerrufene und durch geänderten Belegstand beendete Teilungen,
  Grundlagen mit freigegebener und beendeter Teilung, widerrufene und abgelaufene Recherchefreigaben, betroffene
  Exporte. `measure.py` wird dafür erweitert; die Erweiterung ist Teil von K3a.
- Die Zeitziele gelten für das Zielgerät (MacBook mit Apple Silicon, 32 GB), ohne die Messeinrichtung, Median
  aus drei Läufen. Sie werden dort überprüft und bei sachlicher Notwendigkeit mit Begründung angepasst. Die
  Kriterien zu Anweisungen und Abfrageplänen sind rechnerunabhängig und kommen als Tests in die Suite.

| Nr. | Kriterium | Heute (Linux-VM) | Ziel |
|---|---|---|---|
| P1 | Jede Seite der Redaktion, Datensatz „klein“ | 0,16 bis 8,7 s | unter 1 s |
| P2 | Gewöhnliche Seiten, Datensatz „mittel“: `/`, `/quellen`, `/aussage/<id>`, `/artikel`, `/artikel/<slug>`, `/geteilt`, `/themen`, `/recherche` | 1 bis 254 s | möglichst unter 2 s |
| P3 | Seite, Freigabe und Export einer Sammlung mit 20 Teilen, Datensatz „mittel“ | 18 bis 45 s; Schreibsperre 14,5 s | Seite unter 2 s; Freigabe und Export als Auftrag unter 10 s; Haltezeit der Schreibsperre unter 1 s |
| P4 | Punktuelle Statusprüfungen (`status()`, Stand einer Teilung, Weitergabeprüfung eines Originals) skalieren nicht mit dem Bestand | lineare Suche in Python über alle Originale; vollständige Durchläufe von `blocks`, `claims`, `text_releases`, `verifications` | (a) Test über die Abfragepläne: Keine dieser Abfragen durchläuft eine **große, mit dem Bestand wachsende** Tabelle vollständig. Erlaubt sind Index-Suchen, Index-Scans mit begrenztem Bereich und Scans kleiner Tabellen konstanter Größe (Liste im Test, mit Begründung). (b) Messreihe: Die Zahl der Anweisungen und die Laufzeit bleiben von 100 auf 2.000 Aussagen, von 100 auf 10.000 Dokumente und von 0 auf 10.000 Sperren im Rahmen der Messstreuung gleich |
| P5 | Keine seitenweise Mehrfachberechnung identischer Schutzentscheidungen | 80 bis über 99 % exakte Wiederholungen | Anteil exakter Wiederholungen je Seite unter 20 %; die Zahl der Anweisungen einer Seite hängt nicht von den Aussagen ab, die sie nicht zeigt. Vollständig (jede Entscheidung einmal je Vorgang) erst mit K3b |
| P6 | Aufbau des vorgesehenen großen Datensatzes (10.000 Dokumente, 50.000 Aussagen, 50 Bereiche, 1.000 Artikel, 100 Sammlungen zu je 100 Teilen, mit den Schutzinhalten oben) über die Fachmodule | nicht möglich (13 h Restzeit allein für die Aussagen) | vollständig aufgebaut, in unter 8 Stunden auf dem Zielgerät; Kosten je Aussage höchstens doppelt so hoch wie im kleinen Datensatz |
| P7 | Zitat- und Markdown-Muster | exponentiell bzw. kubisch | linear; Test mit Eingaben von 10.000 Zeichen unter 100 ms |

Zusätzlich gilt: Alle bisherigen Tests zu Änderungen während eines Vorgangs bestehen unverändert. Die
Abnahme von K1 und K2 wird nach K3a wiederholt. **Besteht K3a diese Abnahme nicht**, wird K3b vor C2.4 nötig
(Abschnitt 1).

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

- **Abhängigkeiten (B-30, B-28).** Erreichbarkeit und Schwere sind am 28.11. geprüft (Anhang E des Auditberichts,
  mit Kennungen, betroffenen und behobenen Versionen, Prüfdatum).
  - Eine Schwachstelle ist wahrscheinlich erreichbar: Pillow GHSA-78g4-xqwv-q3g8 (High, Heap-Überlauf in der
    mitgelieferten libopenjp2 beim Laden eines JPEG-2000-Bildes). Der Weg ist eine DOCX-, PPTX- oder XLSX-Datei
    über `originals import` mit nachfolgendem `documents process`, mit installiertem Docling. Sie wird **nicht**
    bis K4 aufgeschoben, sondern in **K0** vor K1 behoben: Pillow auf 13.0.0 und Docling auf eine Version ab
    2.132.0, soweit Tests und Docling-Messung grün bleiben.
  - Gelingt die Anhebung in K0 nicht ohne weitere Änderungen, nehmen `originals import` und `documents process`
    bis zur Anhebung keine DOCX-, PPTX- und XLSX-Dateien für Docling an. Das ist eine Einschränkung, keine neue
    Funktion; sie wird vorher vorgelegt.
  - Die übrigen Einträge sind nach Konfiguration oder Nutzung nicht erreichbar (Anhang E) und werden in K4
    angehoben: transformers, soupsieve, pytest und der Rest von docling.
  - Die Abfrage über die PyPI-Schnittstelle kommt als Skript nach `scripts/` und läuft vor jedem größeren
    Schritt. Ein festes Verfahren in der CI bleibt F.
- **Tests und CI (B-20):**
  - Lauf auf `main` nach jedem Merge; tote Auslöser streichen.
  - **Laufzeitgrenzen:** `faulthandler_timeout` dient nur der Diagnose (es schreibt Stapel, bricht aber nicht
    ab). Verbindlich sind drei Grenzen:
    1. je Test eine harte Grenze in `tests/conftest.py` über `signal.setitimer` und `SIGALRM` (Unix, keine neue
       Abhängigkeit). Sie bricht den Test mit einem Fehler ab. Python prüft Signale auch in langen
       Regex-Läufen, nicht aber in blockierenden C-Aufrufen;
    2. eine Zeitgrenze für den Testschritt (`timeout` im Workflow);
    3. die Zeitgrenze des Jobs (`timeout-minutes`).
    Tests, die Kindprozesse starten, geben jedem Kindprozess eine eigene Zeitgrenze.
  - Der macOS-Lauf darf scheitern können (heute `set +e`).
  - Ein Netzriegel für die ganze Suite in `tests/conftest.py`.
  - Der Test, der als root scheitert, prüft die Unlesbarkeit über eine Ausnahme statt über Dateirechte.
  - Der Vertragstest der Kommandozeile wird für die zulässigen Python-Versionen robust gemacht.
- **Abschließende Abnahme auf macOS und dem Zielgerät ist verpflichtend:**
  - der macOS-Lauf der CI grün;
  - zusätzlich auf dem MacBook des Eigentümers: vollständige Testsuite, `reproduce.py` (alle Szenarien zeigen
    Ablehnung bzw. keinen Rest) und `measure.py` für die Zielwerte P1 bis P7.
  Ich bereite die Befehle als eine Liste zum Ausführen vor; die Ergebnisse kommen in die PR-Beschreibung.
- **Dokumentation (B-27):** ADR-069 in der Tabelle „Geltungsstatus heute“ für HTMX als „geplant“, ADR-061
  Sicherung als „geplant“, ADR-071 über ADR-079 abgelöst (in Teilen). Dazu die README-Abschnitte zu Ausgaben,
  Löschung und Modellen und die Betriebsdokumentation mit den Sicherungen aus 2.4.
- **Auditbericht:** Nach jedem Schritt wird die Spalte „Schritt“ in Abschnitt 8 um den Stand („behoben in
  PR …“) ergänzt; der Bericht selbst wird nicht umgeschrieben.

## 6. Entscheidungen des Eigentümers (28.11.2026)

| Nr. | Frage | Entscheidung |
|---|---|---|
| E1 | Zentrale Prüfstelle und Klassen von Modellendpunkten | grundsätzlich angenommen; ADR-079 zur Freigabe vorgelegt |
| E2 | `EXTERNAL_PROCESS` für administrativ vertrauenswürdige entfernte Endpunkte | gilt ausdrücklich |
| E3 | Vorschau und Arbeitsfassung | eigener geprüfter Weg |
| E4 | Eingefrorene Modellbefehle | an die neue Prüfstelle angebunden, keine darüber hinausgehende funktionale Erweiterung |
| E5 | Bereinigung historischer Fassungen und Schema-Vertrag | grundsätzlich angenommen; ADR-080 zur Freigabe vorgelegt |
| E6 | Zielwerte P1 bis P7 | vorläufig angenommen |
| E7 | K3b und Journal-Modus | gemeinsam mit D, sofern K3a ausreichende Performance erzielt |
| E8 | Bericht vom 25.11.2026 | kein Blocker; wird nachgereicht, falls verfügbar |

**Am 28.11.2026 außerdem entschieden:** ADR-079 und ADR-080 sind mit Auflagen für die Umsetzung angenommen
(in den ADRs und in den Abnahmekriterien 2.10 und 3.10 festgehalten). K0 ist freigegeben. K1 ist noch nicht
freigegeben.

**Am 29.11.2026:** K0 ist technisch abgenommen (PR #186, Merge-Commit `d519440`); die lokale Abnahme auf dem
Mac steht aus. Für K1 wird der Umsetzungsauftrag zur Architekturfreigabe vorgelegt; K1 ist weiter nicht
freigegeben, C2.4 bleibt gesperrt.

## 7. Was dieser Plan nicht ändert

C2.4 bleibt bis zur erfolgreichen Korrektur und abschließenden Abnahme gesperrt. Kein Produktivcode ist
geändert. Pull Request 185 enthält den Auditbericht, diesen Plan, die beiden angenommenen ADRs, ihren
Eintrag in der Tabelle „Geltungsstatus heute“ und die Mess- und Nachstellungsskripte. Keine neue
Infrastruktur und keine zusätzlichen fachlichen Funktionen.

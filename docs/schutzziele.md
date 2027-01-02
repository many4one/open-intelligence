# Schutzziele und bekannte Grenzen

Seit dem 31.12.2026 eine eigene Datei; der Text stammt unverändert aus dem [früheren Plan](archive/2026-12-plan/plan-bis-2026-12-31.md).
Er gilt weiter, auch wo er einen Schritt nennt, den der [heutige Plan](plan.md) nicht mehr vorsieht. „Schritt D“ (Server und
Umzug), „Schritt E“ (mehrere Benutzer) und „Schritt F“ (Netzbetrieb) sind zurückgestellt: Es wird nichts dafür gebaut, und
solange gelten die hier genannten Grenzen.

Überholt ist ein Satz unten: „heute schickt kein Kommando Inhalt an ein Modell“. Schreiber und Prüfer, „Kurz nachfragen“ und „Anderer Stil“
senden an ein Modell, jede Anfrage erst nach der Entscheidung in `decide_model_request`.

## Dauerhafte Architekturziele: Schutzstufen, Mandanten, lokale KI

Klarstellung vom 24.11.2026: Die Wissensplattform **erweitert** die bisherige Architektur, sie ersetzt
sie nicht. Mandantenfähigkeit, geschützte Arbeitsbereiche, vertrauliche Dokumentanalyse und vollständig
lokale KI bleiben Ziel. Bis zur Umsetzung gilt: Nichts, was jetzt gebaut wird, darf diese Ziele
verbauen. Eine vollständige Mandantenverwaltung wird jetzt nicht gebaut; der lokale Prototyp (B2–B7)
bleibt das nächste Ziel.

Verbindlich:

1. **ADR-060** (Arbeitsbereiche und Mandanten) bleibt langfristiges Architekturziel; ADR-035/036/039/
   040/055/062 gelten weiter.
2. **Schutzstufen je Arbeitsbereich.** Ein Arbeitsbereich muss perspektivisch eine Schutzstufe erhalten
   können. Mindestens eine Stufe **schließt externe KI-Verarbeitung grundsätzlich und technisch
   verbindlich aus**, unabhängig davon, was einzelne Quellen erlauben. Die Stufe kann nur verschärfen
   (ADR-062), wird von der Bedienerin beim Anlegen oder ausdrücklich später gesetzt und gilt für jeden
   Weg nach außen.
3. **Beschränkungen gelten für alles Abgeleitete:** Modellaufrufe, Suchindizes, Einbettungen,
   Textfassungen, Verlaufsreferenzen, Aussagen, Artikel, Exporte. Abgeleitetes bleibt im Bereich seines
   Originals und trägt dessen strengste Bedingungen mit; jedes Lesen prüft die heutigen Bedingungen.
4. **Die gemeinsame private Bibliothek umgeht keine Grenze.** Teilen geht nur innerhalb eines Mandanten
   und nie aus einem Bereich höherer Schutzstufe in einen niedrigerer, ohne ausdrückliche Entscheidung,
   die die Bedingungen der Quelle mitnimmt (ADR-036/062). Ein Bereich, der externe KI ausschließt, gibt
   diese Sperre an alles Geteilte weiter.
5. **Mehrere Benutzer, Rollen und Mandanten** müssen später in der Redaktion möglich sein, ohne die
   Wissensarchitektur neu zu bauen.
6. **Vollständig lokaler, auch netzisolierter Betrieb** bleibt möglich: keine Pflicht zu Cloud-Diensten,
   externen Modellen oder Netzzugriff für Prüfen, Schreiben und Exportieren; Ollama bleibt der Weg für
   KI-Funktionen.

Was das für die nächsten Schritte heißt:

| Schritt | Vorkehrung |
| --- | --- |
| B2 Wissensspeicher | Je Bereich eine eigene Datenbank und eigene Textfassungen im Verzeichnis des Bereichs, nie bereichsübergreifend; der Speicher ist an die Autorität der Bedienerin gebunden (später: an Benutzer und Rolle je Anfrage). Ein externer Modelllauf wird nur gespeichert, wenn die Autorität und jedes beteiligte Original externe Verarbeitung erlauben; sonst wird er als fehlgeschlagen vermerkt und kein Vorschlag übernommen. |
| B3 Artikel | Artikel liegen im Bereich ihrer Aussagen; Bearbeiterin als Kennung, nicht als Name im Text. |
| B4 Export | Vorprüfung nimmt die Bedingungen aller beteiligten Originale und, sobald vorhanden, die Schutzstufe des Bereichs. |
| B5/B6 Redaktion | Jede Anfrage baut ihren Kontext (Bereich, Autorität) neu auf; keine globale Sitzung über Bereiche hinweg; Bindung nur an 127.0.0.1. Benutzer und Rollen sind eine spätere Schicht vor diesem Kontext, keine Änderung der Speicher. Keine Funktion verlangt Netz. |
| B7 Abnahme | Prüfen, dass der Ablauf ohne Netz läuft (bis auf die schon gespeicherten Originale). |
| vor Schritt C (umgesetzt als C1.0c) | **Schutzstufe „keine externe KI“** je Arbeitsbereich (im Bereichsmanifest, von der Bedienerin gesetzt, nur verschärfend) und eine gemeinsame Prüfung für jeden externen Aufruf (Analyse, Bericht, Wissensvorschläge, KI-Überarbeitung), bevor die Redaktion KI-Funktionen erhält. |
| Schritt C | Teilen mit der Bibliothek nach Punkt 4; Mandanten und Rollen erst in Schritt E (ADR-060), vorbereitet durch die Vorkehrungen für D–F in Phase C. |

## Sicherheitsstrang

**Sicherheitsstrang (später, eigener Schritt).** Offene Punkte, die der lokale Prototyp bewusst nicht
löst und die dort verbindlich umgesetzt werden:

- **Löschen eines Originals bereinigt die abgeleiteten Speicher** (Sicherheitsbefund vom 25.11.2026,
  [Issue 163](https://github.com/many4one/open-intelligence/issues/163), behoben mit
  `acquisition/deletion.py`). `originals delete` bereinigt in jedem betroffenen Bereich Dokumentindex,
  Wissensspeicher (auch wiederholten Wortlaut in Aussagen, Artikeln und Notizen), Entitätsspeicher,
  Berichte und Analyseergebnisse. Jeder Fehler wird gemeldet, und ein Journal hält die Löschung offen,
  bis `originals purge-derived` sie abschließt. Offen bleiben:
  - Aussagen in eigenen Worten einer Person: Wörtlich wiederholte Zitate darin werden ersetzt, und die
    Aussagen bleiben verborgen, bis ihr Text freigegeben wird. Ihr sinngemäßer Inhalt bleibt aber
    gespeichert. Das Löschen auch dieser Aussagen ist der erste Punkt unten
    („Rechtlich erforderliche Löschung auch in abgeleiteten Aussagen“);
  - Exportordner, Fallpakete und Vergleichsseiten außerhalb des Speichers;
  - Sicherungen und Datenträgerreste (unten);
  - an externe KI-Anbieter übertragene Inhalte;
  - Fallmitglieder (gemeldet, nicht entfernt);
  - Tombstone-Metadaten (Prüfsummen, Positionen), die die Verwendung eines bekannten Dokuments bestätigen
    können.

- **Rechtlich erforderliche Löschung auch in abgeleiteten Aussagen.** Heute wird der Text einer Aussage,
  die auf einem zurückgezogenen oder gesperrten Beleg beruht, nur ausgeblendet, bis eine Person ihn
  freigibt (`claim release`); gelöscht wird er nur, wenn die Aussage selbst gelöscht wird. Nötig ist ein
  Weg, der bei einer rechtlich erforderlichen Löschung auch den geschützten Inhalt abgeleiteter
  Aussagen, Artikelpassagen und Exporte entfernt.
- **Netzzugriffe der Connectoren ohne Autorisierung** (Befund aus der Planung des Rechercheplaners,
  26.11.2026): Abrufe über `acquisition/http.py` gehen heute durch keine Entscheidung über den Quellzugriff, obwohl schon eine Anfrage
  Rechercheinteressen verrät (ADR-063). Vorschlag: jeder Netzzugriff als Weg „Quellzugriff“, erzwungen im
  `Fetcher`, und die Schutzstufe `rein_lokal` (ADR-075, angenommen, nicht umgesetzt; Schritt R1).
- **Verbindliche Netzisolation** (offene Architekturanforderung, Eigentümer, Abschlussprüfung K1, 29.11.2026):
  K1 prüft, lenkt und protokolliert, erzwingt aber keine Isolation, weder für eine als lokal eingetragene
  Modelllaufzeit noch für Chrome beim PDF-Druck eines Berichts noch für Dokumentbibliotheken (ADR-079,
  Abschnitte 5, 10 und 12; Nicht-Entscheidungen). Eine erzwungene Isolation (etwa eine Stufe `netzisoliert`
  mit Mitteln des Betriebssystems) braucht eine eigene Architekturentscheidung. Bis dahin sagt kein Dokument
  und kein Vermerk etwas anderes. **Sie muss vor dem produktiven Einsatz mit vertraulichen Dokumenten
  verbindlich umgesetzt und abgenommen sein.** Ebenfalls dokumentierte Grenze: Wird der Prozess, der einen
  Bericht druckt, mit `SIGKILL` beendet, läuft Chrome weiter, und der Port, an den seine Seitenanfragen
  gerichtet sind, wird nicht mehr gehalten.
- **Berechtigungsprüfung vor jedem externen Modellaufruf**, nicht erst beim Speichern des Ergebnisses:
  eine gemeinsame Stelle, über die jeder Aufruf nach außen geht und die Autorität, Quellbedingungen jedes
  beteiligten Originals und die Schutzstufe des Bereichs prüft, bevor Inhalt das Gerät verlässt
  (ADR-039). Seit K1 entscheidet `decide_model_request` (ADR-079) vor jeder Modellanfrage; heute schickt
  kein Kommando Inhalt an ein Modell.
- **Laufnachweise in Sicherung, Wiederherstellung und Konsistenzprüfung** (Restrisiko aus K1; vom Eigentümer
  am 30.11.2026 für den gegenwärtigen Entwicklungsbetrieb akzeptiert, **verbindlich in Schritt D zu behandeln**).
  Dazu gehört auch der Mehrfachfehler beim Bestätigen eines Laufnachweises: Ein abgelehnter Lauf kann eine Datei
  hinterlassen, die sich weiter als Nachweis liest (Anhang D des Audits, Nachtrag »Mehrfachfehler«).
  Im Einzelnen: Ob ein Laufnachweis gilt und ob er verwendet ist, hängt an Dateien neben ihm (`.unfertig`,
  `.verwendet`) und daran, dass er genau einen Namen hat. Alle Schritte sind nur so dauerhaft, wie `fsync` es
  auf dem Gerät ist, und nach einem gescheiterten `fsync` ist kein weiterer Schritt verlässlich dauerhaft;
  Sicherungsprogramme mit harten Verweisen oder eine Wiederherstellung älterer Stände ändern, welche Nachweise
  gelten. Im Sicherungs- und Wiederherstellungskonzept (Schritt D) zu berücksichtigen (Anhang D des
  Audits, Nachtrag »Restkorrektur nach der unabhängigen Codeprüfung«).
- **Vollständige physische Löschung**: Sicherungen, Time Machine, Journale, Dateisystem- und SSD-Reste;
  heute nur logische Löschung plus SQLite `secure_delete` in der Datenbankdatei (#147).
- **Gelöschte Inhalte nach einer Wiederherstellung** (K2, #192 4.8; verbindlich Schritt D): Wer eine Sicherung
  von vor einer Löschung zurückspielt, stellt das gelöschte Original und alles Abgeleitete wieder her; Löschungen
  werden nicht nachgeholt. Heute sagt die Anleitung das (`docs/deployment.md`); die technische Lösung (eine
  Löschliste, die beim Wiederherstellen nachgeholt wird, oder ein gleichwertiges Verfahren) gehört zu Schritt D.
- **Offener Befund F5 (K2):** Das Lesen von Aussagen (`_sweep`) schreibt mit der Bedienperson als Handelnde einen
  Vermerk, dass Belege entzogen sind. Es schreibt keinen Inhalt eines Originals und berührt keine Löschgarantie;
  die Trennung von Lesen und Schreiben gehört zu Schritt D.
- **Mandantenisolation** nach ADR-060.
- **Vertrauliche Inhalte in allen Freitextfeldern und Metadaten**: Freigabezwecke, Kommentare (auch zu
  anderen Passagen), Prüf- und Statusnotizen, Sperrgründe, Dateinamen und Titel. Heute werden sie nur
  ausgeblendet, wenn sie an eine gesperrte Passage oder Aussage gebunden sind; ein Freitext, der
  vertrauliche Inhalte an anderer Stelle wiederholt, wird nicht erkannt (B3, B4).

# Lokaler Bedienungstest der vorhandenen App

## Selbst starten

Im Terminal:

```sh
cd /Users/judith/Code/open-intelligence-phase-b
STREAMLIT_SERVER_HEADLESS=true OI_BENCH_LOCAL_ONLY=1 \
  uv run --with streamlit==1.50.0 open-intelligence bench ui \
  --out work/local-app-test --port 8502
```

Browser: **http://127.0.0.1:8502**. Terminal offen lassen; `Ctrl+C` beendet den
Server. Ist Port 8502 schon belegt und die App erreichbar, den laufenden Server
verwenden. Bei Bedarf einen anderen `--port` wählen.

Ollama muss laufen. Das Modell `gpt-oss:20b` ist bereits installiert. Falls
Ollama beendet wurde, die Ollama-Anwendung starten oder in einem separaten
Terminal `ollama serve` ausführen. Ein bereits laufender Dienst braucht keinen
zweiten Start; kein erneutes `ollama pull` nötig.

`uv --with` stellt die optionale Streamlit-Version in seiner lokalen Umgebung
bereit. Die Projektabhängigkeiten und der Lockfile werden dadurch nicht erweitert.
`STREAMLIT_SERVER_HEADLESS=true` verhindert die interaktive Streamlit-Erstfrage
nach einer E-Mail-Adresse. `OI_BENCH_LOCAL_ONLY=1` blockiert API-Adapter auch dann,
wenn in der Oberfläche versehentlich „API“ gewählt wird. Streamlit-Nutzungsstatistik
ist durch den bestehenden CLI-Start deaktiviert; Server nur auf 127.0.0.1.

## Bedienung

1. Links **Test starten** wählen, Ausführung **Lokal**.
2. **Modell: gpt-oss-20b — gpt-oss:20b** auswählen. Der Standardwert `mock`
   ist nur ein Testadapter und kein Sprachmodell.
3. **A · Vollständige Dokumentenanalyse (ein Aufruf)** auswählen.
   „Strukturierte Analyse langer Dokumente“ meint Seitengruppen; der getrennte
   Segmentmodus ist experimentell und nach Phase 2/3A kein empfohlener Standard.
4. Ein vorhandenes Dokument wählen, etwa **21/7322 (4 Seiten)**.
5. **Test starten** anklicken und „Modell arbeitet …“ abwarten.
6. Links **Ergebnis und Belege** öffnen. Lauf und unter **Aussage prüfen** eine
   Aussage auswählen. Links stehen Modelltext und Zitat, rechts der gespeicherte
   Seitentext mit hervorgehobener Belegspanne. Bytepositionen gehören zur
   Extraktionstextfassung, nicht zur PDF-Datei.

Die neuen Testläufe werden in `work/local-app-test/runs/` gespeichert.
Bestehende Phase-1-/Phase-2-Läufe bleiben in ihren bisherigen Verzeichnissen.
Nach Neustart lassen sich die neuen Läufe über dieselbe `--out`-Angabe wieder
öffnen. Browser-Einstellungen wie die Modellauswahl können auf Standardwerte
zurückfallen.

## Istzustand

Vorhanden sind zwei Streamlit-Oberflächen:

- `open-intelligence bench ui`, Port 8502: Modellvergleich mit Dokumentauswahl,
  Analyse starten, Ergebnis/Belegprüfung, Laufvergleich, Referenzansicht.
- `python -m open_intelligence.review`, Port 8501: Prüfung bereits gespeicherter
  Ergebnisse/Originale; kein allgemeines Frontend für neue Ollama-Analysen.
  Für diesen Bedienungstest wurde deshalb die erste Oberfläche verwendet.

Der Benchmark-Korpus enthält acht vorhandene Bundestagsdokumente. **Kein
Datei-Upload und kein Import eigener PDFs in dieser Oberfläche.** Die Oberfläche
ist ein Forschungs-/Benchmarkwerkzeug, noch keine vollständige Dokument-App.

## Gefundene Hindernisse und Grenzen

- Streamlit war in der Projektumgebung nicht vorhanden. Die dokumentierte
  optionale Version 1.50.0 wurde mit ihren Paketen bereitgestellt; kein neues
  Modell und kein neues Quelldokument heruntergeladen.
- Der erste nicht-interaktive Start endete an Streamlits E-Mail-Erstfrage.
  Behoben durch die obige Headless-Umgebungsvariable, ohne E-Mail-Angabe.
- **Startseitenabsturz behoben:** `analysis-segments` war in `pipeline.METHODS`,
  aber nicht in `METHOD_LABELS`. `format_func` lieferte `None`; Streamlit brach
  mit `TypeError: bad argument type for built-in operation` ab. Einzige
  Produktcodeänderung dieses Tests: fehlende Beschriftung ergänzen.
- Der Modellkatalog zeigt auch nicht installierte Modelle und startet mit `mock`.
  Kein automatischer Abgleich der Auswahlliste mit dem lokalen Ollama-Bestand.
- API-Auswahl bleibt optisch sichtbar, obwohl der lokale Start sie serverseitig
  sperrt. Für den Bedienungstest ausschließlich „Lokal“ verwenden.
- Kein detaillierter Fortschritt pro Modelltoken. Die Oberfläche zeigt während
  der synchronen Anfrage einen Spinner; längere Läufe können minutenlang dauern.
- „Original-PDF“ ist ein externer Link, kein mitgelieferter lokaler PDF-Viewer.
  Die eingeblendete Originalstelle ist die vorhandene Extraktionstextfassung.
- Zusatzbelege/Segmentkontext werden in der Ergebnisansicht nicht vollständig
  aufgeschlüsselt; die CLI-JSON-Ausgabe enthält mehr Provenienzinformation.
- Anzeige „Erfundene Zitate“ ist stärker als die tatsächliche Prüfung
  `not_found`: Nichtauffindbarkeit kann auch aus Montage oder Umformulierung
  entstehen. „Referenz abgedeckt“ ist ein Zahlen-/Belegproxy, keine fachliche
  Korrektheitsquote.
- Phase 3A gilt unverändert: Ein verifiziertes Zitat kann eine Aussage mit
  falschem Sprecher/Akteur begleiten; die Seitenprüfung hat einen bekannten
  Grenzfall. Die freie Zusammenfassung ist kein geprüfter Tatsachenbericht.
  Siehe [Diagnose](../../experiments/analysis/phase3a/DIAGNOSIS.md).
- Bewertungsspeichern und Vergleich sind vorhanden, aber ändern bzw. benötigen
  zusätzliche Laufdaten. Bestehende Benchmarkbewertungen werden hier nicht
  bearbeitet. Keine Phase-3B-Änderung und keine neue Oberfläche.

## Tatsächlich durchgeführter Test am 15. November 2026

Im Browser durchgeklickt: Startseite → lokal → `gpt-oss:20b` → Volltextanalyse →
21/7322 → Start → Ergebnis und Belege → Auswahl A1 → Auswahl A4 → zurück zu A1.

Neuer, separater Lauf:
`20261115T213429Z_analysis-full-gpt-oss-20b-21-7322_0f2c`.

- Status `completed`, ein Ollama-Aufruf, keine externe Übertragung, 0 USD.
- 67,59 Sekunden, 3927 Eingabe- und 1952 Ausgabetokens.
- Sieben Aussagen; sechs Zitate verifiziert, eine falsche Seite. Insgesamt
  einschließlich Entitäten/Relationen elf von zwölf Zitaten verifiziert.
- Ergebniszusammenfassung, Aussagentabelle und Laufwahl sichtbar und bedienbar.
- A1: Fundstelle Seite 2, Bytes `[3924,4101)` angezeigt; gespeicherter Seitentext
  enthält die markierte Stelle. A4: rote Meldung „auf anderer Seite“ und der
  tatsächlich gefundene Seitentext werden angezeigt.
- Keine manuelle Bewertung gespeichert; der externe PDF-Link wurde nicht geöffnet.
  Vergleich und weitere Frageverfahren wurden in diesem manuellen Durchlauf
  nicht ausgeführt. Die Referenzansicht wurde im automatischen UI-Test geprüft.
- Zusätzliche Bedienungsgrenzen: Die Laufbeschriftung zeigt UTC-Zeit ohne
  Zeitzonenkennzeichnung (21:34 statt lokal 22:34). Breite Tabellen, Modellzitate
  und Layout-Seitentext erfordern horizontales Scrollen; die markierte Stelle
  wird nicht automatisch in den sichtbaren Ausschnitt gescrollt.

Automatische Prüfung mit der optionalen Oberfläche:
`uv run --with streamlit==1.50.0 pytest -q` → **802 bestanden, 3 übersprungen**,
24,91 Sekunden. Damit wurde auch der bisher optionale AppTest mit Modell-Mock
für Start, Ergebnis/Fehleranzeige und Referenzansicht ausgeführt. Er deckt den
reparierten Startseitenabsturz ab. Keine Netzwerk-/Modellaufrufe in diesen Tests.

Die App blieb für die eigene Bedienung auf Port 8502 gestartet. Die
Ergebnisansicht wurde im Browser offengelassen. Der Server ist kein installierter
Autostartdienst; nach Beenden oder Neustart den obigen Terminalbefehl verwenden.

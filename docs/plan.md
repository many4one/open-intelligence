# Plan

Stand: 2.1.2027. Von der Eigentümerin am 31.12.2026 gekürzt („Mach das und kürze den Plan“). Diese Datei ist die einzige Stelle mit
dem Projektstand. Der frühere Plan steht vollständig im [Archiv](archive/2026-12-plan/plan-bis-2026-12-31.md); gestrichen ist nur
Geplantes, nichts Gebautes. Begriffe: [CONTEXT.md](../CONTEXT.md).

## Ziel

Open Intelligence hilft einer Autorin, aus öffentlichen Quellen richtige, nachprüfbare Artikel zu machen. Es sammelt Dokumente über
amtliche Schnittstellen und freigegebene Adressen, bewahrt die Originale auf und führt jedes Zitat zu seiner Stelle im Original. Eine
Claude-Sitzung recherchiert, schreibt und prüft gegen; die Autorin liest den fertigen Artikel, schreibt hinein und gibt ihn einmal
frei. Erscheinen lässt sie ihn selbst auf denkgut.eu. Sie arbeitet allein, auf einem Mac.

**Erfolg** heißt: richtige Artikel mit genauen Quellen und wenig Arbeit für sie. Die Zahl der Tests, Dokumente oder Entscheidungen ist
kein Maß.

## So entsteht ein Artikel

1. Fall anlegen, Dokumente sammeln; Adressen aus dem Netz erst nach Freigabe der ganzen Liste ([ADR-084](architecture/decisions/0084-documents-fetched-from-an-address.md)).
2. Lesen und Entwurf in einer Claude-Sitzung ([ADR-083](architecture/decisions/0083-reading-by-a-claude-session.md), [Anleitung](agents/lesung.md)).
3. Artikel mit Zitaten an den Fußnoten in der Redaktion ([ADR-082](architecture/decisions/0082-flowing-text-with-locked-quotes.md), [Bedienung](redaktion-editor.md)).
4. Gegenprüfung jedes Satzes durch einen Agenten, der ihn nicht geschrieben hat.
5. Die Autorin liest, ändert und gibt frei. Das Paket geht an Denkgut ([Format](denkgut-paket.md)).

## Reihenfolge

| # | Schritt | Stand |
| --- | --- | --- |
| 1 | **Gegenprüfung vor der Freigabe** als fester Schritt, dessen Ergebnis beim Artikel steht | gebaut am 31.12.2026 |
| 2 | **Arbeit sichern:** gemeinsamer PR des Branches `quellen/fragdenstaat` | erledigt: PR #212 am 2.1.2027 gemergt |
| 3 | **Sicherung der Daten:** erste Sicherung auf die externe Platte abwarten, dann das Zurückholen an einer Kopie ausprobieren | Sicherung läuft seit 31.12.2026 |
| 4 | **„Was stand vorher im Gesetz?“** je Vorschrift: bisher, neu, Bedeutung | gebaut am 31.12.2026; der alte Text wird je Fall mit ihrem Ja zur Liste geholt |
| 5 | **Fehler, die beim Schreiben stören** | laufend; bekannt: irreführender Hinweis, wenn ein Zitat auf einer anderen PDF-Seite steht |

**Komfort und Ausbau**, am 2.1.2027 von ihr vor die offenen Punkte der Tabelle gezogen:

| Schritt | Stand |
| --- | --- |
| Längenanzeige beim Schreiben, verglichen mit dem Format | gebaut am 2.1.2027 |
| Übersicht der Organisationen über mehrere Fälle | gebaut am 2.1.2027 ([ADR-085](architecture/decisions/0085-organisations-across-workspaces.md)); liest nur Arbeitsbereiche der Schutzstufe „Standard“ |
| Terminplaner und Übersicht der laufenden Gesetze mit Auswahl | gebaut am 2.1.2027; eine Liste für alle Arbeitsbereiche, neben dem Bestand. Der Abruf beim Bundestag braucht einmal den Zugangsschlüssel (`scripts/bundestag-schluessel.sh`) |
| Beobachtung neuer Dokumente zu den Fällen | gebaut am 2.1.2027, auf Klick je Fall: Bundestag und Lobbyregister, erst die Liste, dann nur das Angekreuzte. Das Lobbyregister braucht einmal seinen Zugangsschlüssel (`scripts/bundestag-schluessel.sh lobbyregister`) und wurde noch nicht echt gefragt. Nichts läuft von selbst |
| Freigabestand für Interviews, eigene Fotos | offen; ein Interview-Zitat lässt sich schon einfügen ([ADR-082](architecture/decisions/0082-flowing-text-with-locked-quotes.md)) |

Jeder Schritt beginnt mit ihrer Freigabe. Neue Artikel gehen vor.

## Wartet, bis es gebraucht wird

- Satz ganzer Bücher bei Denkgut ([Auftrag](auftrag-denkgut-buch.md)); Buchseite, Ausgabe und Längenschätzung gibt es seit 1.1.2027 ([Plan Buchprojekte](plan-buchprojekte.md)). Die Fußnoten unten auf der Seite setzt Denkgut seit 1.1.2027
- Aufräumen im Programm, Texterkennung für gescannte Seiten und die Pakete 14 und 17 des [Vereinfachungsplans](audits/vereinfachungsplan.md). Bis Paket 17
  gebaut ist, stellt eine zurückgespielte Sicherung auch Gelöschtes, Gesperrtes und Widerrufenes wieder her
- Abnahme der Lesung an einem ungesehenen Gesetz (ADR-083)
- Abschlussabnahme K4 des Vereinfachungsplans, nach dem letzten Paket, das noch gebaut wird
- Entscheidung, ob Lesefunde mit verschwinden, wenn ein Dokument gelöscht wird (Entscheidung D im
  [Vorschlag](vorschlag-demokratie-recherche.md))

## Gestrichen am 31.12.2026

Es wird nichts davon gebaut, außer die Eigentümerin nimmt es wieder auf.

| Was | Warum |
| --- | --- |
| Rechercheplaner, Schritte R1 bis R10 (ADR-073 bis 075) | Die Recherche läuft in der Claude-Sitzung |
| Server, mehrere Benutzer, Mandanten, Netzbetrieb (Schritte D bis F) | Sie arbeitet allein auf einem Mac |
| Pakete 15 und 16, Tempo für 100.000 Dokumente | Der Bestand hat rund 1.200 Einträge in den Fällen; wächst er stark, wird neu gemessen |
| Zweite Exportstufe, Editorschritte vom 19.12.2026 | ersetzt durch den Fließtext mit einer Freigabe |
| Lokale KI-Vorschläge (C2.4, G2); Ausbau des KI-Prüfers auf der Artikelseite (der vorhandene bleibt) | ersetzt durch Lesung und Gegenprüfung in der Sitzung |

**Schon früher aufgegebene Ziele:** satzgenaue, bedeutungstreue Aussagenextraktion als Produktkern; automatische Prüfung von Sprecher und
semantischer Stützung; Abdeckung gegen einen Goldstandard als Fortschrittsmaß; Retrieval-Optimierung gegen die Gold-Fragen. Die
Gegenprüfung ist kein Rückweg dorthin: Sie liefert Vorschläge einer KI, kein Urteil des Programms.

## Bausteine

| Status | Bausteine |
| --- | --- |
| **Aktiv, wird weiterentwickelt** | `knowledge/` (Wissensspeicher `wissen.sqlite3` je Bereich, Textfassungen, Artikel, Export), `redaktion/` (Starlette, Jinja2, KERN; Abhängigkeitsgruppe `redaktion`); `acquisition/` (Fetcher, Sammlung mit Versionsmarken, Connectoren DIP, Lobbyregister, NeuRIS/RII, GLEIF, Suche und Lesen früherer Anfragen auf FragDenStaat (`fragdenstaat.py`, speichert nichts), Quellbedingungen, Importkern `imports.py`); `data/` (Original-Speicher, Arbeitsbereiche, Schutzstufen, sicheres XML); `documents/` (Extraktion, Chunks, Volltext- und semantische Suche, Text eines Originals `source_text.py`, Textabgleich `reuse.py`); `comparison/` (Vergleichsaufträge, statische HTML-Ansichten); `cases/` (Fälle: Dokumente je Fragestellung mit Rolle, Fundweg und Bestätigung, Sammeln aus DIP-Vorgang und Lobbyregister, daraus erzeugte Aufträge); `ai/document.py`; `ai/model.py` (Modellanschluss für „Kurz nachfragen“, „Anderer Stil“, Schreiber und Prüfer); `reports/store.py` (Bereinigung gespeicherter Berichte beim Löschen eines Originals); `core/`, CLI, Logging, Konfiguration |
| **Erhalten, wird nicht ausgebaut** | US-Quellen SEC, LDA, FARA; `graph/` mit `analysis/sec_role.py`; `ai/evidence.py` (siehe [eingefroren.md](eingefroren.md)) |
| **Entfernt oder archiviert** | siehe [eingefroren.md](eingefroren.md). Ein einzelnes Stück kommt nur zurück, wenn ein aktiver Baustein es braucht; dann wird es zuerst hier als aktiv eingestuft |

## Regeln, die bleiben

- **Schutz:** Schutzstufen, Sperren, Löschung und Quellregeln gelten unverändert: [Schutzziele und bekannte Grenzen](schutzziele.md). Der **Sicherheitsstrang** dort nennt,
  was das Programm nicht leistet. Vor einem Einsatz mit vertraulichen Dokumenten muss die Netzisolation erzwungen sein.
- **Eine Fachlogik für alle Zugangswege:** Kommandozeile und Redaktion sind dünne Adapter; Regeln liegen in den Fachmodulen.
- **Fallmitglieder** stehen nur in `cases/`, nie zusätzlich in `links`.
- **Denkgut** ist getrennt, teilt keinen Code und liest nur ein freigegebenes Paket. Das Programm lädt nichts hoch.
- **Aussagekraft:** Ein Register meldet Selbstangaben, ein Dokument berichtet; beides ist keine Feststellung. Eine Übereinstimmung zeigt, dass
  eine Forderung vor einer passenden Änderung stand, nicht, wer sie veranlasst hat. Zählungen aus Kleinen Anfragen sind Untergrenzen.
- **Lobbyregister:** Für die Weitergabe von Daten des Registers gelten die [Anforderungen](compliance/lobbyregister-source-use-and-reconciliation.md); die Schicht, die sie
  im Programm durchsetzt, ist nicht gebaut.
- **Personen:** Zweck festhalten, auf Organisationen konzentrieren; kein Abgleich von Personen aus dem Register mit dem Entitätsspeicher.
- **Ein kommerzielles Angebot** setzt eine Rechteklärung je Quelle voraus.
- **Keine Vorabinfrastruktur**, keine kostenpflichtigen Modellaufrufe in Tests.

## Spätere Anforderungen

- Ein Fallmitglied behält jeden Fundweg, sobald Beobachtung oder Akteursübersicht ihn brauchen. Heute speichert es einen.

## Frühere Pläne

Abgeschlossen: [C1](c1-plan.md), C2.1 bis C2.3 ([C2](c2-plan.md)), Korrekturschritte K0 bis K3a ([Korrekturplan](audits/korrekturplan-vor-c2-4.md)), Abschnitte A
und B des [Vereinfachungsplans](audits/vereinfachungsplan.md), Fließtext und Lesung (PR #211). Wo ein anderes Dokument eine andere
Reihenfolge nennt, gilt diese Datei.

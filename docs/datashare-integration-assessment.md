# Datashare: Bauen oder integrieren?

Stand 25.10.2026. Ziel: entscheiden, ob Open Intelligence (OI) Funktionen von ICIJ
Datashare übernehmen statt sie selbst zu bauen.

**Methode und Grenzen.** Untersucht wurden der Quellcode und die Dokumentation in
den Repositories (Commits am Ende), dazu die Offshore-Leaks-Downloadseite. Datashare
wurde **nicht** gestartet, weil Docker Hub aus der Arbeitsumgebung nicht erreichbar
war. Ressourcen- und Leistungsangaben stammen deshalb aus der ICIJ-Dokumentation und
sind nicht selbst gemessen. Es gab keine bezahlten Modellaufrufe.

Kennzeichnung in diesem Bericht:
- **[Code]**: im Quellcode des Hauptzweigs gefunden
- **[Doku]**: in der offiziellen Dokumentation beschrieben
- **[offen]**: nicht geprüft oder nicht nachweisbar

## 1. Kurzfazit

- **Datashare ist eine ausgereifte Such- und Ingestionsplattform für große, unstrukturierte Dokumentmengen**: Leaks, E-Mails, Scans, Archive. Dazu kommen klassische Eigennamenerkennung (NER) und Mehrbenutzerbetrieb.
- **Datashare kann nicht, was OI ausmacht**:
  - automatische SEC-/GLEIF-Beschaffung
  - LLM-Extraktion von Beziehungen
  - wörtliche Zitate mit Byte-Positionen und eine Prüfung, ob das Zitat die Aussage stützt
  - mehrere Belege je Beziehung
  - quellengestützte Antworten auf Forschungsfragen
- Der Datashare-Graph (Neo4j) zeigt nur, dass ein Name in einem Dokument **vorkommt** (Co-Occurrence). Er enthält keine belegten Beziehungen.
- **Empfehlung: Option 4.** OI baut eigenständig weiter, übernimmt aber gezielt offene ICIJ-/FtM-Bausteine:
  - das **FollowTheMoney-Datenmodell** (MIT-Lizenz) für Entitäten und Beziehungen
  - die **Offshore-Leaks-Daten** als zusätzliche strukturierte Quelle
  - Datashare später lose per API (Option 3), falls echte Leak-Korpora mit OCR- und E-Mail-Bedarf anfallen
- Datashare als **primäres Backend** (Option 2) lohnt sich derzeit nicht. Gründe: schwerer Stack (Java, Elasticsearch, PostgreSQL, Redis, teils Temporal), AGPL-Lizenz, und die Provenienz reicht nicht bis auf Zitat-Ebene.

## 2. Verifizierte Datashare-Fähigkeiten

| Bereich | Befund | Beleg |
| --- | --- | --- |
| Ingestion | Dateierkennung und Textextraktion über Apache Tika (ICIJ `extract-lib`): PDF, Office, E-Mail inkl. PST/OST, Archive, verschachtelte Dokumente. Text pro Dokument standardmäßig auf 20 MB begrenzt (`--maxContentLength`). | [Code] `pom.xml`, `DatashareCliOptions.java`; [Doku] Tuning |
| OCR | Tesseract, **standardmäßig an**, dominiert die Laufzeit; Sprachpakete müssen installiert werden. | [Doku] `server-mode/performance-considerations.md` |
| Volltextsuche | Elasticsearch 8 (7.x weiter unterstützt), Facetten, Boolesche, Wildcard- und Fuzzy-Suche, Batch-Suche (Listen von Begriffen), Such-Proxy `/api/index/search/...` mit Rechteprüfung. | [Code] `IndexResource.java`; [Doku] Batch search |
| NER | Pipelines CORENLP, OPENNLP, EMAIL, SPACY (spaCy als separater Python-Worker). Kategorien Person, Organisation, Ort, E-Mail. Gespeichert werden Erwähnung, normalisierte Erwähnung, Kategorie, Dokument, Zeichen-Offsets und Extraktor. Kein Entitätsabgleich (Entity Resolution) gefunden. | [Code] `Pipeline.java`, `NamedEntity.java`; [Doku] `what-is-a-named-entity.md` |
| Graph | Neo4j-Erweiterung: `(:NamedEntity)-[:APPEARS_IN {offsets, extractors}]->(:Document)`, `HAS_PARENT`, bei E-Mails `SENT`/`RECEIVED`. **Nur Vorkommen und E-Mail-Metadaten, keine semantischen Beziehungen.** | [Code] `neo4j_app/constants.py`; [Doku] `explore-the-neo4j-graph.md` |
| Strukturierte Entitäten | Neu (Epic #2194, Aug.–Okt. 2026): Tabellen (CSV/XLSX) werden über ein Mapping in **FollowTheMoney-Statements** übersetzt. Jede Aussage trägt ihre Herkunft (Dokument, Blatt, Zeile, Spalte). Es gibt einen eigenen Entitäten-Index und Export-Endpunkte `/api/entities/:project/export`, `/api/ftm/:project/:docId`. Liest nur tabellarische Daten, nicht Fließtext. | [Code] `Statement.java`, `EntityExportResource.java`; Status in UI/Release [offen] |
| APIs | REST mit OpenAPI-Beschreibung, API-Schlüssel, **MCP-Server** `/api/mcp` mit Werkzeugen u. a. `search_documents`, Dokument abrufen, Projekte und Tasks auflisten. | [Code] `web/*Resource.java`, `McpSearchDocumentsTool.java` |
| Mehrbenutzer | Nur im Server-Modus: rollenbasierte Rechte mit Casbin (Instanz → Domäne → Projekt; Admin/Editor/Member/Visitor), Anmeldung per OAuth2, HTML-Formular oder Basic Auth, API-Keys. Lokaler Modus: ein Nutzer, keine Zugriffskontrolle. | [Doku] `permission-model.md`, `running-modes.md`; [Code] `session/*` |
| Betrieb | Docker-Images. Server-Modus braucht Elasticsearch, PostgreSQL und Redis, Python-Worker zusätzlich Temporal. Der Embedded-Modus läuft für Einzelnutzer in einer JVM mit eingebettetem Elasticsearch und SQLite. Sizing laut Doku: Elasticsearch etwa ⅔ des RAM; Mail-Archive 8 GB+ Heap; ICIJ selbst indexierte Terabytes auf Clustern aus 36-CPU-/60-GB-Instanzen. | [Doku] Tuning, FAQ; eigene Messung [offen] |
| Offline | Nach Installation offline nutzbar. NER-Modelle werden beim ersten Einsatz heruntergeladen. | [Doku] FAQ |
| Embeddings / LLM | **Nicht im Java-Kern** (keine kNN-, Vektor- oder LLM-Aufrufe gefunden). Im separaten Repo `datashare-python`: Embedding-Worker (HuggingFace-Modell, Docling-Chunking, Elasticsearch-`dense_vector`-Index), Layout-Extraktion (Docling/Marker/MinerU), Spracherkennung (Whisper), Übersetzung. Semantische Suche in der Datashare-Oberfläche: nicht gefunden. LLM-gestützte Extraktion oder Fragebeantwortung: nicht gefunden. | [Code] `workers/extract-worker/embeddings.py`; UI-Integration [offen] |

## 3. ICIJ-Graphdaten (Offshore Leaks)

- **Modell** [Code `graphql/schema.graphql`, Doku `datashape.html`]:
  - Knotentypen: `Entity` (Offshore-Gesellschaft), `Officer` (Direktor, Aktionär, Begünstigter), `Intermediary`, `Address`, `Other`. Jeder Knoten hat `node_id`, `sourceID` (z. B. Panama/Paradise/Pandora Papers) und `valid_until`.
  - Kanten: `officer_of`, `intermediary_of`, `registered_address`, `connected_to`, `underlying`, `SAME_NAME_AS`, `SAME_ID_AS`.
- **Download** [Webseite]: CSV-Zip `full-oldb.LATEST.zip` (eine Datei je Knotentyp plus `relationships.csv`) oder Neo4j-Dump. Lizenz ODbL 1.0 für die Datenbank, CC BY-SA 3.0 für die Inhalte, Zitierpflicht. Spaltennamen der CSV, etwa Rollen und Datumsangaben an den Kanten, sind [offen], da die Datei nicht heruntergeladen wurde.
- **Bewertung:**
  - Die Kanten stammen aus Registerdatensätzen der Leaks, sind also strukturiert. Sie sind belastbarer als bloßes gemeinsames Vorkommen in einem Text.
  - Die Herkunft ist aber nur auf Datensatz-Ebene belegt (`sourceID`), nicht auf Seite oder Zitat.
  - Mehrere Belege für dieselbe Beziehung werden nicht zusammengeführt.
  - Doppelte Personen werden **nicht verschmolzen**, sondern über `SAME_NAME_AS`/`SAME_ID_AS` verknüpft. Das ist konservativ und passt zu OI.
  - Historische Zeiträume sind nur teilweise über Datumsfelder abgebildet. Widersprüche werden nicht modelliert.
- **FollowTheMoney (FtM)** [Code, MIT]:
  - Beziehungsschemata wie `Ownership`, `Directorship`, `Representation`, `Family`, `Associate`, `UnknownLink`
  - Zeiträume (`startDate`, `endDate`), `sourceUrl`, `recordId` und `proof` (Verweis auf ein Belegdokument)
  - im Statement-Modell mehrere Werte je Eigenschaft mit eigener Herkunft

  Das ist ein passendes, verbreitetes Austauschformat. Es wird von Datashare (neu), Aleph und OpenSanctions genutzt; OpenSanctions führt die Offshore-Leaks-Daten bereits als FtM-Datensatz (`icijol-*`).

**Wichtigste Unterscheidung für OI:**

| Art des Zusammenhangs | Beispiel | Aussagekraft |
| --- | --- | --- |
| Gemeinsames Vorkommen im Dokument | Datashare/Neo4j `APPEARS_IN` | Hinweis, keine Beziehung |
| Registereintrag | GLEIF-Parent, Offshore-Leaks-`officer_of` | gemeldete Beziehung |
| Aussage in einem Dokument | OI-Fund mit verifiziertem Zitat | quellengestützte Behauptung |
| Gestützte Aussage | OI-Fund mit Prüfungsurteil „supported“ | Modellurteil, kein Beweis |

## 4. Vergleich mit Open Intelligence

| Priorität | OI heute | Datashare | Einordnung |
| --- | --- | --- | --- |
| SEC/GLEIF-Beschaffung | ✅ eigene Connectoren, Live-getestet | ❌ | C: OI-Kern |
| Originalspeicher mit SHA-256 | ✅ SQLite + inhaltsadressierte Dateien | Dokument-ID = Hash (Standard SHA-384) [Code]; Speicherung der Originale [offen] | A |
| OCR, E-Mail, Office, Archive | ❌ (HTML/XML/Text) | ✅ ausgereift | B: Datashare stärker |
| Volltextsuche | ❌ | ✅ Elasticsearch | B |
| NER (Erwähnungen) | über LLM-Extraktion | ✅ klassische Pipelines, günstig | B (Masse), C (Qualität per LLM) |
| Persistente Entitäten/Beziehungen | ❌ nur JSON-Ergebnisse | im Aufbau (FtM-Statements, tabellarisch) | D: beide unvollständig |
| Mehrere Belege je Beziehung | ❌ | ❌ (nur Herkunft je Statement) | D |
| Konservative Entity Resolution | ❌ (nur LEI/CIK) | ❌ | D |
| LLM-Extraktion aus Fließtext | ✅ | ❌ | C |
| Wörtliches Zitat + Byte-Position | ✅ unabhängig geprüft | Offsets nur für NER-Erwähnungen | C |
| Semantische Stützungsprüfung | ✅ je Attribut | ❌ | C |
| Hybride Suche (Keyword + Vektor) | ❌ | Keyword ✅, Vektor nur als Worker-Code [offen] | D/B |
| Forschungsfragen mit Belegen | ❌ | ❌ (MCP-Suche als Baustein) | D |
| Privater Betrieb | ✅ Docker, keine Ports, Trust-Liste für Modelle | ✅ lokal/Server | A |
| Austauschbare Modelle / GPU | ✅ OpenAI-kompatibel, lokal oder gemietet | NER-Modelle fest; Python-Worker für GPU | C |
| Mehrbenutzer, Rechte | ❌ (`--actor` ist keine Anmeldung) | ✅ RBAC, OAuth2 | B |
| Betriebskosten | sehr gering (1 Container, SQLite) | Elasticsearch + PostgreSQL + Redis, RAM-intensiv | A: OI günstiger |

A = in beiden vorhanden · B = Datashare umfassender · C = OI stärker oder einzigartig · D = fehlt in beiden

## 5. Integrationsoptionen

| Kriterium | 1 Eigenständig weiter | 2 Datashare als Backend | 3 Getrennte Systeme per API | 4 Bausteine/Formate übernehmen |
| --- | --- | --- | --- | --- |
| Aufwand | mittel; OCR/Suche müssten später selbst gebaut werden | hoch: Java-Plugin oder Umbau auf Elasticsearch, Anpassung an das Datashare-Modell | mittel: Connector `datashare → OI`, Dokumente per REST/MCP holen | gering–mittel: FtM-Bibliothek, CSV-Import |
| Betrieb, RAM | 1 Container, < 1 GB | ES + PG + Redis + JVM; eigene Schätzung 8–16 GB, mehr bei OCR (nicht gemessen) | wie 2, aber optional und getrennt | wie 1 |
| Risiken | Nachbau bekannter Lösungen | Abhängigkeit von ICIJ-Roadmap; laufender Umbau (FtM-Epic) | API-Änderungen; doppelte Datenhaltung | FtM-Versionen |
| Datenportabilität | eigenes Format | ES-Index und Datashare-DB | beide Formate | **FtM ist offen und verbreitet** |
| Provenienz | Zitat + Byte-Bereich + SHA-256 | Dokument/Offset (NER) bzw. Zeile/Spalte (Tabellen) | OI-Provenienz bleibt erhalten, wenn OI das Original selbst speichert | FtM-Statements tragen OI-Provenienz zusätzlich |
| Entitäten-Kompatibilität | – | FtM (neu) | FtM als gemeinsame Sprache | FtM |
| Sicherheit, privat | gut | gut, aber größere Angriffsfläche | zwei Systeme absichern | gut |
| Lizenz | Apache-2.0 bleibt | AGPL-3.0 prägt das Gesamtprodukt, wenn Code kombiniert wird | getrennte Programme über Netzwerk-API, AGPL betrifft nur Datashare selbst (juristisch zu prüfen) | FtM MIT; Offshore Leaks ODbL/CC BY-SA |
| Laufende Kosten | niedrig | Server mit viel RAM | niedrig, bis Datashare benötigt wird | niedrig |

## 6. Lizenz und Sicherheit

- **Datashare, Neo4j-Erweiterung, spaCy-Worker: AGPL-3.0** [Code].
  - Wer Datashare-Code in OI einbaut oder verändert über ein Netzwerk anbietet, muss den Quellcode unter AGPL offenlegen.
  - Das widerspricht optionalen kostenpflichtigen Packs, wenn sie mit diesem Code kombiniert werden.
  - Ein unverändert betriebenes Datashare, das OI nur über HTTP anspricht, gilt üblicherweise als getrenntes Programm. Das ist keine Rechtsberatung, sondern vor einem kommerziellen Angebot juristisch zu prüfen.
- **`datashare-python`: keine Lizenzdatei gefunden** [offen]. Code daraus nicht übernehmen, bevor das geklärt ist.
- **FollowTheMoney: MIT** und damit unproblematisch.
- **Offshore-Leaks-Daten: ODbL + CC BY-SA.**
  - Namensnennung ist Pflicht.
  - Eine veröffentlichte abgeleitete Datenbank muss unter ODbL stehen. Die Daten daher in der Datenhaltung als eigene Quelle mit Lizenzkennzeichnung führen.
  - Die bestehenden Quellbeschränkungen von OI decken das ab.
- **Sicherheit:**
  - Der Server-Modus bringt eigene Anmeldung und Rechte mit. Der Local-Modus hat keine Zugriffskontrolle und darf nicht im Netzwerk erreichbar sein.
  - Würde OI Dokumente aus Datashare an externe Modelle senden, gelten die Trust-Regeln von OI (`OI_TRUSTED_MODEL_ENDPOINTS`, `--allow-external`) und die Quellbeschränkungen. Leak-Material wird typischerweise **nicht** zur externen Verarbeitung freigegeben.

## 7. Empfohlene Architektur

**Option 4 jetzt, Option 3 bei Bedarf.**

1. **OI bleibt das System für belegte Erkenntnisse:**
   - Beschaffung (SEC, GLEIF, weitere Register)
   - Originalspeicher
   - LLM-Extraktion, Zitatprüfung, Stützungsprüfung
   - Beziehungen mit mehreren Belegen
   - Forschungsfragen
2. **Datenmodell auf FtM ausrichten.** Entitäten und Beziehungen als FtM-Schemata speichern. Jede Aussage trägt die OI-Provenienz: Retrieval-ID, SHA-256, Byte-Bereich, Zitatstatus, Stützungsurteil, Modell. Das macht OI-Daten mit Datashare, Aleph und OpenSanctions austauschbar, ohne deren Stack zu übernehmen.
3. **Offshore Leaks als strukturierte Quelle importieren** (CSV → FtM), als „gemeldete Beziehung aus Leak-Register“ mit `sourceID` und Lizenz. Doppelte Namen nur verknüpfen, nie automatisch verschmelzen.
4. **Datashare lose anbinden, sobald unstrukturierte Massendaten anfallen.** Datashare indexiert, macht OCR und Suche; OI holt einzelne Dokumente per REST/MCP, speichert sie als Original mit SHA-256 und analysiert sie.

**Bewusste Abwägungen:**
- Ohne Datashare fehlen OCR, E-Mail und Volltextsuche weiter. Das ist akzeptabel, solange die Quellen Register und Einreichungen sind.
- FtM zwingt Beziehungen in dessen Schema. Was nicht passt, landet in `UnknownLink`, mit eigenen Zusatzfeldern für Belege und Urteile.
- Datashare-Updates (z. B. das FtM-Epic) können eine spätere Kopplung erleichtern oder ändern. Die Kopplung bleibt deshalb dünn.

## 8. Kleines Experiment zur Absicherung (1–2 Tage, ohne bezahlte Modellaufrufe)

1. **FtM-Rundreise:**
   - Vorhandene, bereits gespeicherte OI-Ergebnisse in FtM-Statements umwandeln (Python-Bibliothek `followthemoney`). Quelle: die GLEIF-Datensätze und Ausnahmen zu Tether sowie gespeicherte Analyse-JSONs.
   - Prüfen, ob Provenienz, Zitatstatus und mehrere Belege je Beziehung **verlustfrei** abbildbar sind.
   - Erfolgskriterium: alle Felder zurücklesbar; mindestens eine Beziehung mit zwei unabhängigen Belegen darstellbar.
2. **Offshore-Leaks-Probe:**
   - CSV-Paket herunterladen, Spalten dokumentieren (schließt eine offene Frage aus Abschnitt 3).
   - Nur per Namenssuche nach „Tether“ und „Devasini“ filtern und als FtM importieren.
   - Ergebnis: Liste der Treffer **ohne Bewertung**, Treffer mit gleichem Namen als `SAME_NAME_AS`-Hinweis.
3. **Optional, Datashare-Messung:**
   - Datashare im Embedded-Modus per Docker mit ca. 20 SEC-Dokumenten starten.
   - RAM und Zeit messen, `/api/mcp` → `search_documents` und den Dokumentabruf testen.
   - Erfolgskriterium: OI kann ein Dokument aus Datashare holen und mit identischem SHA-256 speichern.

Entscheidungsregel: Gelingt Schritt 1, wird FtM das Speicherformat für PR #37. Schritt 3 entscheidet nur, ob Option 3 später realistisch ist.

## 9. Nicht selbst entwickeln

- OCR, Office-/E-Mail-/Archiv-Parsing: bei Bedarf Tika oder Docling als Bibliothek oder Datashare als Dienst
- eine allgemeine Volltextsuche mit Oberfläche für Massendokumente
- Mehrbenutzer-Anmeldung und Rechtemodell (wenn nötig: Datashare-Server oder Standardlösung vor OI)
- klassische NER-Erwähnungsgraphen (Co-Occurrence), wie Datashare sie bereits nach Neo4j exportiert
- ein eigenes Entitäten- und Beziehungsschema: stattdessen FtM

## 10. Bleibt Kern von OI

- automatisierte Beschaffung aus Registern (SEC, GLEIF, später weitere) mit Originalspeicher und SHA-256
- LLM-Extraktion aus unbekannten Dokumenten mit austauschbaren Modellen und Trust-Grenze
- deterministische Zitatprüfung und je Attribut geprüfte Stützung
- Beziehungen mit **mehreren Belegen**, Konfidenz und Unsicherheit
- konservativer Entitätsabgleich: harte IDs automatisch, Namensgleichheit nur als Hypothese
- Forschungsfragen mit quellengestützten Antworten
- günstiger privater Betrieb

## 11. Tether-Beispiel: „Welche dokumentierten Beziehungen verbinden Giancarlo Devasini, Tether Holdings und Tether Investments?“

**Bereits im Repository belegt, ohne neue Abfragen:**

- **GLEIF, abgerufen am 24.10.2026** (`fixtures/inv-001/`):
  - *Tether Holdings, S.A. de C.V.*, LEI `2549009GCAXB65G4OZ82`, El Salvador. Für die direkte und oberste Muttergesellschaft wird eine Meldeausnahme mit Grund **NATURAL_PERSONS** gemeldet.
  - *Tether Investments, S.A. de C.V.*, LEI `984500967FB0F9003A22`. Meldeausnahme mit Grund **NON_CONSOLIDATING**.
  - Beides sind Registerangaben mit Prüfungsstufe „PARTIALLY_CORROBORATED“, keine geprüften Tatsachen.
- **SEC Schedule 13D** (`fixtures/inv-001/verified-acquisition/SEC.body`): Unterschriften, in denen Giancarlo Devasini als *President* von Tether Holdings und als *Sole Administrator* von Tether Investments angegeben wird, jeweils mit Datum. Das sind Selbstangaben der Einreichenden.

**Wie die empfohlene Architektur die Frage bearbeitet:**

| Schritt | Umsetzung |
| --- | --- |
| Quellen finden | OI: SEC-Volltext- und Namenssuche, GLEIF-Suche. Offshore Leaks: Namensfilter. Datashare nur, falls ein Leak-Korpus vorliegt (Suche nach „Devasini“). |
| Vorhandene Beziehungen nutzen | GLEIF-Parent- und Ausnahme-Datensätze und Offshore-Leaks-Kanten als FtM-`Ownership`/`Directorship`/`UnknownLink` mit Quelle |
| Strukturierte Suche | über den FtM-Bestand, z. B. „alle Beziehungen zu LEI X oder Person Y mit Quelle und Datum“ |
| Neue Beziehungen aus Dokumenten | OI-LLM-Extraktion auf weiteren Einreichungen (Form 4, 13D/A), Zitat- und Stützungsprüfung |
| Duplikate vermeiden | LEI/CIK verbinden automatisch. „Devasini“ in Offshore Leaks wird nur als `SAME_NAME_AS`-Hinweis zur SEC-Person gezeigt, nicht verschmolzen. |
| Zitate und Unsicherheit | Jede Beziehung listet ihre Belege mit Byte-Bereich oder Datensatz-ID, Stützungsurteil und Quelle. Widersprüche bleiben nebeneinander stehen. |

Ob Devasini oder Tether in den Offshore-Leaks-Daten vorkommen, ist **nicht geprüft** [offen]; Schritt 2 des Experiments klärt das.

## 12. Offene Punkte und nicht verifizierte Annahmen

- Datashare wurde nicht ausgeführt; RAM- und Zeitbedarf für unsere Größenordnung ist ungemessen.
- Ob FtM-Statements und Entitäten-Index bereits in einer veröffentlichten Version und in der Oberfläche nutzbar sind (Epic #2194), ist unklar.
- Ob die Embeddings aus `datashare-python` von Datashare für semantische Suche genutzt werden, ist unklar.
- Lizenz von `datashare-python`: keine Lizenzdatei gefunden.
- Spaltenaufbau der Offshore-Leaks-CSV (Kantenrollen, Datumsfelder, Status) ist nicht selbst eingesehen.
- AGPL-Abgrenzung bei API-Kopplung: juristisch zu prüfen.
- Ob FtM-Schemata alle OI-Beziehungen ohne viel `UnknownLink` abbilden, klärt das Experiment.

## Quellen

Untersuchte Stände (Git-Commits):
- [ICIJ/datashare](https://github.com/ICIJ/datashare) `f06e858` (2026-10-19, Version 21.23.1)
- [ICIJ/datashare-extension-neo4j](https://github.com/ICIJ/datashare-extension-neo4j) `0200528` (2026-07-23)
- [ICIJ/datashare-docs](https://github.com/ICIJ/datashare-docs) `becf28b` (2026-10-14), veröffentlicht als [icij.gitbook.io/datashare](https://icij.gitbook.io/datashare)
- [ICIJ/datashare-python](https://github.com/ICIJ/datashare-python) `6c4de62` (2026-10-22)
- [ICIJ/datashare-spacy-worker](https://github.com/ICIJ/datashare-spacy-worker)
- [ICIJ/offshoreleaks-data-packages](https://github.com/ICIJ/offshoreleaks-data-packages)
- [opensanctions/followthemoney](https://github.com/opensanctions/followthemoney)

Weitere Quellen:
- [Offshore Leaks Database – Download und Lizenz](https://offshoreleaks.icij.org/pages/database)
- [OpenSanctions-Einträge aus Offshore Leaks](https://opensanctions.org/entities/icijol-97407)

# Architecture Decision Records – Architecture v0.10

## Geltungsstatus heute (Stand 25.11.2026)

Ergänzt am 26.11.2026 um ADR-073 bis ADR-075 (Rechercheplaner, angenommen, nicht umgesetzt). Die Überschrift behält ihr Datum, weil andere Dokumente auf sie verweisen.

**Geändert am 31.12.2026** mit dem gekürzten [Plan](../../plan.md): Der Rechercheplaner (Strang R) und die Schritte D bis F sind gestrichen. Wo die Tabelle
dafür oder für die Beobachtung (ADR-063) „geplant“ sagt, gilt jetzt **zurückgestellt**: nicht widersprechen, nicht vorab bauen. Was als „aktiv“ gilt, bleibt aktiv.

**Diese Tabelle ist maßgeblich dafür, welche Entscheidung heute gilt.** Alle ADR-Dateien behalten ihren
ursprünglichen Text und ihr historisches „Status: Accepted“; die folgenden Abschnitte dieser Datei sind die
historischen Indizes der Architekturrevisionen v0.1–v0.10 und bleiben unverändert. „Accepted“ heißt dort
„von der Eignerin angenommen“, nicht „heute umgesetzt oder verbindlich“.

| Geltung | Bedeutung | Was eine Änderung tun muss |
| --- | --- | --- |
| **aktiv** | Gilt jetzt für einen gebauten Baustein. | Einhalten. Eine Abweichung braucht ein neues ADR. |
| **geplant** | Gilt für einen Schritt aus `docs/plan.md` (C–F), der noch nicht gebaut ist. | Nicht widersprechen. Ab Beginn des Schritts einhalten. |
| **zurückgestellt** | Gilt für eine Fähigkeit, die derzeit nicht geplant ist (Analysis Runs, Intelligence Packs, Community-Registry, Evaluationsgremien). | Nicht widersprechen, nicht vorab bauen. Erst wieder bewerten, wenn die Fähigkeit in `docs/plan.md` aufgenommen wird. |
| **abgelöst** | Ein Teil (oder das Ganze) ist durch ein späteres ADR ersetzt. | Den ersetzenden Teil anwenden; der abgelöste Teil gilt nicht mehr. |

Keine Entscheidung ist vollständig abgelöst (Stand mit ADR-075). Teilweise abgelöst sind die unten in der Spalte „abgelöst“ genannten Teile.

| ADR | Titel (kurz) | Geltung | Heute umgesetzt in / Hinweis | abgelöst |
| --- | --- | --- | --- | --- |
| 001 | Core ist keine Wahrheitsinstanz | **aktiv** | Wissensspeicher, Fälle, Graph: Quellen berichten, das System urteilt nicht | – |
| 002 | Aussagen und Belege | **aktiv** | `knowledge/store.py`: Aussagen, Belege, Belegstände | – |
| 003 | Beziehungen gründen auf Aussagen und Belegen | **aktiv** | `knowledge` Beziehungen (`links`), `graph/` Assertions mit Quelle | – |
| 004 | Allgemeines als Pack | zurückgestellt | keine Packs | – |
| 005 | Konkurrierende Deutungen | **aktiv** | „strittig“, `contradicts`, widersprechende Belege gehen zur Person | – |
| 006 | Pack-Komposition ≠ Qualität | zurückgestellt | keine Packs | – |
| 007 | KI-Packs ohne Vertrauensvorschuss | zurückgestellt | Der Grundsatz für Modellvorschläge gilt aktiv über ADR-068 (nie als bestätigt gespeichert). | – |
| 008 | Entitätsauflösung umkehrbar | **aktiv** | `graph/` (nachvollziehbare Identitäten), Wissenseinträge `schema:wert` | – |
| 009 | Analysis-Run-Semantik | zurückgestellt | keine Runs (Modellläufe in ADR-068 sind keine Runs) | teilweise durch 024 |
| 010 | Ausführung als Abhängigkeitsgraph | zurückgestellt | – | teilweise durch 025 |
| 011 | Hybride Planungsautorität | zurückgestellt; Grundsätze **geplant** nur für Rechercheprojekte (ADR-073) | KI schlägt vor, Validierung deterministisch, Freigabe durch Person; nicht umgesetzt | – |
| 012 | Nicht-destruktive Pack-Komposition | zurückgestellt | – | – |
| 013 | Teilerfolg | zurückgestellt | – | – |
| 014 | Retry und Rerun | zurückgestellt | – | – |
| 015 | Budget als Laufzeitgrenze | zurückgestellt; Grundsätze **geplant** nur für Rechercheprojekte (ADR-074) | war nur im entfernten `analyze-original` umgesetzt (bis 11.12.2026) | verfeinert durch 028 |
| 016 | Verpflichtende Provenienz | **aktiv** | SHA-256, Byte- und Zeichenbereiche, Werkzeug und Version, Modellläufe, `uid` (ADR-070) | – |
| 017 | Kontrollierte Planerweiterung | zurückgestellt; Grundsätze **geplant** nur für Rechercheprojekte (ADR-074) | Erweiterung nur als Änderungsvorschlag mit Freigabe; nicht umgesetzt | teilweise durch 025 |
| 018 | Menschlich bearbeitbare KI-Pläne | zurückgestellt; Grundsätze **geplant** nur für Rechercheprojekte (ADR-073) | Recherchekonzept bearbeitbar vor P2; nicht umgesetzt | verfeinert durch 026 |
| 019 | Eingriff während der Ausführung | zurückgestellt; Grundsätze **geplant** nur für Rechercheprojekte (ADR-074) | anhalten, fortsetzen, abbrechen; nicht umgesetzt | teilweise durch 024 |
| 020 | Policy-gesteuerte Autonomie | zurückgestellt | – | – |
| 021 | Bewertungen getrennt von Befunden | **aktiv** | Prüfvermerke getrennt von Aussagen, nur anhängend | – |
| 022 | Explizite Resolution, Autorität | zurückgestellt | mit mehreren prüfenden Personen (Schritt E) neu bewerten | – |
| 023 | Einfach für Menschen, genau intern | **aktiv** | Grundsatz der Redaktion und der Meldungen | – |
| 024–032, 034 | Runs, Mandate, Verträge, Teilinputs, Neuberechnung | zurückgestellt; Grundsätze von 024, 025, 026, 028 und 032 **geplant** nur für Rechercheprojekte (ADR-073/074) | keine Runs; Run-, Pack-, Graph- und Vertragsarchitektur bleibt zurückgestellt | 009/010/017/019 teilweise ersetzt (s. o.) |
| 033 | Strukturierte Unsicherheit | **aktiv** | getrennte Prüfungen: Zitat, Verlaufsbefund, Stützung, Bestätigung, „derzeit nicht prüfbar“ | – |
| 035 | Host-kontrollierter Zugriff | **aktiv** | `OperatorAuthority`, Quellregeln, eine Entscheidung für jeden Weg nach außen (`decide_output`, `decide_model_request`, ADR-079) | – |
| 036 | Zweckgebundene Kombination | **aktiv** | Bereiche, strengste Regel bei Kombination; bereichsübergreifend nur mit Recherchefreigabe (C1.4, `data/releases.py`, `knowledge/research.py`) | – |
| 037 | Zusammensetzbare Suche | **aktiv** | `documents/`: Volltext, semantisch, hybrid | – |
| 038 | Suchabdeckung und Grenzen | **aktiv** | Suchergebnisse mit Abdeckung; fallübergreifende Suche nennt je Bereich Trefferzahl, fehlenden oder veralteten Aussagenindex und nicht lesbare Bereiche (C1.4) | – |
| 039 | Kontrollierte externe KI | **abgelöst (in Teilen)** | weiter gültig: Opt-in je Lauf für externe Endpunkte, Quellregeln, austauschbarer Adapter `ai/model.py`. Abgelöst durch 079: wer die Originale einer Anfrage bestimmt (die Entscheidung, nicht der Aufrufer), die Ausnahme gelisteter Endpunkte, die Angabe des Aufrufers, ob ein Lauf extern war | 079 |
| 040 | Widerruf und abgeleitete Daten | **aktiv** | Prüfung bei jedem Lesen, Sperren, Löschen mit Tombstone; Löschen eines Originals bereinigt die abgeleiteten Speicher aller betroffenen Bereiche; Aussagen in eigenen Worten bleiben verborgen erhalten (Sicherheitsstrang) (`acquisition/deletion.py`, [Issue 163](https://github.com/many4one/open-intelligence/issues/163)) | – |
| 041 | Erweiterbares Prüfmodell | **aktiv** | Aussagenprüfung, Passagenprüfung, Sammelprüfung (ADR-068) | – |
| 042 | Unabhängige gemeinsame Prüfung | geplant | Schritt E (Benutzer und Rollen); „strittig“ mit mehreren Personen | – |
| 043 | Begrenzte Entscheidungsautorität | geplant | Schritt E | – |
| 044 | Korrekturen und Run-Grenzen | zurückgestellt | Korrektur einer Aussage über Nachfolger (ADR-068) ist umgesetzt, Run-Grenzen nicht | – |
| 045 | Versionierte Ausgaben, Freigabe | **aktiv** | Artikelversionen, Statusfolge, Freigabe je Zweck | – |
| 046 | Zweckgebundene Offenlegung, Veröffentlichung | **aktiv** (Offenlegung) / geplant (Veröffentlichung, Schritt F) | Export mit Vorprüfung und Manifest; keine Veröffentlichung | – |
| 047 | Policy-gesteuerte externe Aktionen | geplant | Upload und Veröffentlichung (Schritt F); heute erlaubt keine Schutzstufe sie (ADR-071) | – |
| 048 | Ergebnisse externer Aktionen | geplant | Schritt F | – |
| 049–051 | Evaluation, Neubewertung, Referenzen | zurückgestellt | `evaluation/` und Goldstandard am 11.12.2026 entfernt (`docs/eingefroren.md`) | – |
| 052–054 | Community-Registry, Vertrauen, Moderation | zurückgestellt | – | – |
| 055 | Selbst gehostet und offline | **aktiv** | vollständig lokal betreibbar; Modelle lokal (Ollama) | – |
| 056 | Datenschutzfreundliche Diagnose | **aktiv** | nur lokale Diagnose (JSON auf stderr), keine Telemetrie | – |
| 057 | Kontrollierte Wiederherstellung, Updates | zurückgestellt | Schemamigrationen folgen ADR-061/070 | – |
| 058 | Speicherarchitektur, Portabilität | **aktiv** | Speicherklassen, `ScopeContext`; PostgreSQL und Serverspeicher geplant (Schritt D) | – |
| 059 | Multimodale Originale, Integrität | **aktiv** | `data/original_store.py`, sicheres XML, Größen- und Zeitgrenzen | – |
| 060 | Bereichs- und Mandantentrennung | **aktiv** (Bereiche) / geplant (Mandanten, Schritt E) | Arbeitsbereiche mit eigenem Speicher | – |
| 061 | Persistenz, Sicherung, Löschung | **aktiv** / geplant (Ablauf von Sicherungen, Kontingente) | atomare Schreibvorgänge, Löschen mit Tombstone; Grenzen bei Sicherungen im Sicherheitsstrang. Ablauf von Sicherungen und Kontingente sind nicht gebaut; Sicherung und Wiederherstellung: Paket 17 des Vereinfachungsplans | – |
| 062 | Arbeitsbereiche, zweckgebundene Freigabe | **aktiv** | Arbeitsbereiche; Freigabe zwischen Bereichen als Teilung einzelner Aussagen (C2.1, ADR-076) | – |
| 063 | Konfigurierbarer öffentlicher Datenzugang | geplant | Monitoring nach Phase C; heute nur offizielle Schnittstellen | – |
| 064 | Gemeinsame öffentliche Wissensbasis | geplant | Schritt F | – |
| 065 | Engine und Pack | zurückgestellt | keine Packs | – |
| 066 | Externe KI bei Webquellen | **aktiv** (Volltextverbote, Opt-in je Lauf) | | Prüfung je Website durch 067 |
| 067 | Öffentliche Quellen, interne Uploads | **aktiv** (Dokumente, die ein Connector abruft; Opt-in für interne Uploads) | `acquisition/common.py`, `acquisition/sources.py` | für importierte Dateien mit angegebener Adresse durch 072; ergänzt durch 084 (Vorbehalte je Adresse) |
| 068 | Wissensebene und Redaktion | **aktiv** (Abnahme von K3a am 11.12.2026) | `knowledge/`, `redaktion/`; Prüfgrundsatz (C1.0d); Nachtrag K3a: Identität einer Textfassung (Text-SHA-256, Original-SHA-256, Verweis, Darstellung) und Meldungen des Leseprogramms in drei Zuständen; Grund einer gescheiterten Textgewinnung als eigener Zustand in `text_failures` (Schema 16); einmalige Ausnahme für den ersten Beitrag (Nachtrag 28.12.2026) | – |
| 069 | Jinja2 und HTMX; Denkgut.eu getrennt | **aktiv** (Redaktion mit Jinja2, ohne Skript außer auf der Artikelseite, ADR-082) / geplant (HTMX, JSON-API `/api/v1`, Denkgut.eu mit Astro) | Die öffentliche Seite liest nur einen freigegebenen Export und teilt keinen Code mit der Redaktion; einmalige Ausnahme für den ersten Beitrag (Nachtrag 28.12.2026). | – |
| 070 | Dauerhafte Kennungen | **aktiv** | Schema v5+, `uid` | – |
| 071 | Schutzstufen, eine Prüfstelle | **abgelöst (in Teilen)** | weiter gültig: die Stufen, ihr Lesen bei jeder Entscheidung, „nur strenger“, Ablehnung ohne bekannte Stufe. Abgelöst durch 079: die Signatur `authorize(ctx, authority, way, originals)` und der Wrapper `GuardedModel`; beide sind mit K1 entfernt; durch 084: der öffentliche Bereich nimmt auch freigegebene Einzeladressen und Abrufe der Fall-Anschlüsse auf | 079, 084 |
| 072 | Angegebene Adresse gibt keine externe KI frei | **aktiv** | Importkern `acquisition/imports.py`, aktuelle Regel in `acquisition/sources.py`: externe KI für eine importierte Datei nur mit ausdrücklichem Opt-in | – |
| 073 | Rechercheprojekte, Vereinbarung, Freigabepunkte P1–P5, Prüfkorb | geplant (Strang R: R2, R5) | angenommen 26.11.2026; **nicht umgesetzt**, Beginn nach C1 ([rechercheplaner.md](../../rechercheplaner.md)) | – |
| 074 | Begrenzte durchgehende Ausführung, Budgets, Quellenbewertung | geplant (R3, R4, R5, R7, R9) | angenommen 26.11.2026; **nicht umgesetzt**; KI-Auswahl erst nach empirischer Prüfung | – |
| 075 | Quellzugriff für jeden Netzzugriff, Außenfreigabe, `rein_lokal` | geplant (R1, R6) | angenommen 26.11.2026; **nicht umgesetzt**: Connector-Abrufe gehen heute noch durch keine Entscheidung über den Quellzugriff, `rein_lokal` gibt es noch nicht | – |
| 076 | Teilung einzelner Aussagen zwischen Arbeitsbereichen als Live-Sicht | **aktiv** | angenommen 27.11.2026, umgesetzt in C2.1 (#182): `KnowledgeStore.share`, `revoke_share`, `shared_content`, `knowledge/shared.py`, Tabelle `shares`. Das Arbeiten mit Geteiltem im Zielbereich regelt ADR-077 | – |
| 077 | Arbeiten mit geteilten Aussagen: Abhängigkeiten, Prüfbindung, Folgen eines Widerrufs, vererbte Schutzstufe | **aktiv** | angenommen 28.11.2026, umgesetzt in C2.2 (#183): `knowledge.shared.standing`, `Articles` (Marke `[[G:<uid>]]`, `passages.shares`), `KnowledgeStore.add_basis`/`end_basis`/`release_from_bases` (Tabellen `claim_bases`, `basis_releases`), `Exporter`. Sammlungen regelt ADR-078; lokale KI-Vorschläge (C2.4) sind nicht umgesetzt | – |
| 078 | Sammlungen (Dossier, Buch) als geordnete Listen unveränderlicher Artikelfassungen | **aktiv** | angenommen 28.11.2026, umgesetzt in C2.3 (#184): `knowledge/collections.py` (`Collections`), Tabellen `collections`, `collection_versions`, `collection_events`, `collection_exports`; Schutzstufe im Exportmanifest (`Exporter`). Eigene Buchbestandteile (Vorwort, Gliederungsebenen, Anhänge) und lokale KI-Vorschläge (C2.4) sind nicht umgesetzt | – |
| 079 | Eine Entscheidung für jeden Weg nach außen, gebunden an den ausgegebenen Inhalt; Klassen von Modellendpunkten | **aktiv** (seit dem Merge von K1, PR #190, `3d3cc43`, 30.11.2026) | angenommen 28.11.2026 mit Auflagen (Abschnitt 9), Präzisierungen des Eigentümers in den Abschnitten 10 bis 12; umgesetzt in Korrekturschritt K1: `data/protection.py` (Entscheidung, Bescheid, Stufentabelle, Laufnachweis), `data/output.py` (Schreiber), Auflöser in `knowledge/subjects.py` und `cases/subjects.py`, Wächter in `ai/model.py`. Netzisolation wird nicht technisch erzwungen. Ergänzung K2 (E-1, E-3) angenommen 30.11.2026, Umsetzung in K2 (#192) | löst 071 und 039 in Teilen ab |
| 080 | Löschung erst nach Nachweis abgeschlossen; vermerkte Bereinigung historischer Fassungen; Inhaltsvertrag für alle Speicher | **aktiv** (seit dem Merge von K2, PR #195, `06cbc81`, 5.12.2026) | angenommen 28.11.2026 mit Auflagen für die Umsetzung (Abschnitt 6 der ADR); Ergänzung K2 (E-2, E-3, E-4) angenommen 30.11.2026; Festlegungen D1 bis D4 angenommen (D5, D6 zurückgezogen); Ergänzung Paket 11 (Dokumentindex löscht sofort überschreibend statt nachträglich neu zu schreiben) angenommen 19.12.2026; Abschnitt 2 ergänzt um den Umfang von `knowledge verify` und die Prüfung vor jedem Export an Dritte (Paket 12, Entscheidungen vom 19.12.2026, Text ohne neue Festlegung über die Entscheidungen hinaus); umgesetzt in Korrekturschritt K2 (#192): Löschkette mit Journal Format 2 (`acquisition/deletion.py`), Bereinigungsvermerke und Trigger (`knowledge/erasure.py`), Laufnachweise ohne Freitext im Kern (`data/protection.py`), Inhaltsvertrag (`data/content_contract.py`); MacBook-Abnahme am 5.12.2026 | – |
| 081 | Verborgene Wortlaute werden vom Text aus gefunden: gespeicherte Marke je Aussagetext und Zitat, Kandidaten statt Lesen des ganzen Bestands, Ablehnung bei fehlender Marke | **aktiv** (mit dem Merge des Umbaus, #204) | angenommen 11.12.2026; ergänzt ADR-080 (Marke als abgeleitete Angabe des Inhaltsvertrags), lässt ADR-079 unverändert |
| 082 | Fließtext mit unveränderbaren Zitaten, Hinweisen statt Pflichtprüfung und einer Freigabe | **aktiv** (seit dem Merge von PR #211, 30.12.2026) | angenommen 22.12.2026 ([ADR-082](0082-flowing-text-with-locked-quotes.md)); zweite Textart neben den Artikeln, deren Passagenprüfung (ADR-068) unverändert bleibt; die Seite des Editors bringt ein eigenes Skript mit (ändert ADR-069 nur für diese Seite); **teilweise umgesetzt**: Ausgabe als Paket für denkgut.eu (Nachtrag 29.12.2026); Speicherschicht ohne Schemaschritt als zweite Lesart der Artikel (22.12.2026), Modellrollen, Artikelseite mit eigenem Text, Freigabe und Druckansicht (28.12.2026); Buchausgabe für Denkgut (`knowledge/bookexport.py`, Nachtrag 1.1.2027); die Seiten selbst baut Denkgut; jede andere Ausgabe eines Fließtexts bleibt verweigert | – |
| 083 | Lesen durch eine Claude-Sitzung: jede Ausgabe entschieden und vorher als „möglicherweise übertragen“ festgehalten; drei Lesegänge und ein Prüfer, zwei Berichte | **aktiv** (seit dem Merge von PR #211, 30.12.2026) | angenommen 25.12.2026 ([ADR-083](0083-reading-by-a-claude-session.md)), einschließlich des schwächeren Nachweises gegenüber einer API-Anfrage; ergänzt um bisheriges Recht („Bisher und neu“, 31.12.2026); wendet ADR-039, 067, 072 und 079 unverändert an | – |
| 084 | Dokumente von einer Internetadresse: ein Mensch gibt die Liste frei, öffentlicher Bereich als Normalfall, Claude liest außer bei Verbot oder maschinenlesbarem Vorbehalt | **aktiv** (mit dem Merge dieses Zweigs) | angenommen 30.12.2026 ([ADR-084](0084-documents-fetched-from-an-address.md)); umgesetzt in `acquisition/web_address.py` (Abruf), `cases/addresses.py` (Freigabe, Speichern, Fall), `data/addresses.py` (Vorbehalte), `cases/destination.py` (Ablage der Fall-Anschlüsse), Seite „Quellen“ der Redaktion; ändert ADR-071 (der öffentliche Bereich nimmt auch freigegebene Einzeladressen und Abrufe der Fall-Anschlüsse auf), ergänzt ADR-067, weicht von den geplanten ADR-064 und ADR-075 ab; ADR-039 und 072 unverändert | – |
| 085 | Übersicht der Organisationen aus dem Lobbyregister über mehrere Arbeitsbereiche: nur lesen, nur Stufe „Standard“, ohne Gesperrtes und Einzelpersonen | **aktiv** (mit dem Merge dieses Zweigs) | angenommen 2.1.2027 ([ADR-085](0085-organisations-across-workspaces.md)); umgesetzt in `cases/actors.py`, Seite `/organisationen` der Redaktion; die ausdrückliche Erlaubnis, die ADR-060 für das Lesen über Bereiche verlangt, nur für diese Übersicht | – |

### Ältere Begriffe und ihre heutige Entsprechung

Die ADRs 001–065 sind in der Sprache der Architekturrevisionen v0.1–v0.10 geschrieben. Die heutigen Begriffe
stehen in [CONTEXT.md](../../../CONTEXT.md). Eine Entsprechung heißt nicht, dass alles umgesetzt ist, was das
ältere ADR mit dem Begriff verbindet.

| Älterer Begriff (ADR) | Heute | Hinweis |
| --- | --- | --- |
| Claim, Evidence (002) | Aussage, Beleg | |
| Assessment (021) | Prüfvermerk | heutige Entscheidungen: bestätigt, korrigiert, verworfen, unsicher, weitere Recherche |
| Finding (021) | Aussage mit Status; Verlaufsbefund | kein eigenes Objekt „Finding“ |
| Resolution (022, 043) | – | erst mit mehreren prüfenden Personen (Schritt E) |
| Workspace (060, 062) | Arbeitsbereich (Bereich) | |
| Tenant (060) | Mandant | Schritt E |
| Output, Release (045, 046) | Artikel, Version, Freigabe, Export | Veröffentlichung erst Schritt F |
| Analysis Run, Mandate, Step (009–034) | – | Ein Modelllauf (ADR-068) ist kein Run. |
| Intelligence Pack (004, 065) | – | keine Packs |
| Host / operator authority (035) | Bedienerin, `OperatorAuthority` | |

## Purpose and Decision Boundaries

ADRs record accepted architectural principles, their rationale, consequences, and explicit Non-Decisions. ADR-001 through ADR-008 preserve decisions established in Architecture v0.1 through v0.3. ADR-009 through ADR-022 record the fourteen explicitly accepted Architecture v0.5 runtime and human-control decisions. ADR-023 through ADR-029 record v0.6's combined Run-boundary and dependency-change semantics with the human/internal-model simplification. None selects implementation technologies or product choices. Historical ADR-001 through ADR-022 are unchanged; the applicability table below explicitly identifies scoped supersession/refinement.

ADR-030 through ADR-034 record the nine explicitly accepted v0.7 decisions on dependency/output contracts, partial inputs, completeness, structured uncertainty, and recalculation control. ADR-001 through ADR-029 remain unchanged from the merged v0.6 baseline. Their historical Non-Decisions are resolved only to the conceptual extent specified by the new records; detailed mechanisms remain open.

ADR-035 through ADR-040 record the six explicitly accepted v0.8 decisions on retrieval, information access, security and privacy boundaries. ADR-001 through ADR-034 remain unchanged from the merged v0.7 baseline. v0.8 extends their constraints without superseding them; current applicability below distinguishes conceptual resolutions from still-open representations, algorithms, and enforcement. Owner decision identifiers are local to their architecture revision, so v0.7 and v0.8 uses of identifiers such as 1C denote different decisions.

ADR-041 through ADR-048 record the eight explicitly accepted v0.9 decisions on Human Review, Collaboration, Outputs & External Actions. ADR-001 through ADR-040 remain unchanged from the merged v0.8 baseline. The new records extend ADR-021/022's Finding review model, preserve ADR-024's immutable-mandate boundary, and apply ADR-020's autonomy modes within Host authority and current grants. They introduce no additional owner decisions, universal review vocabulary, permission hierarchy, or implementation choice. Owner identifiers below are specific to v0.9.

ADR-049 through ADR-057 record the nine explicitly accepted v0.10 decisions on Evaluation, Community Exchange & Operations. ADR-001 through ADR-048 remain unchanged from the merged v0.9 baseline. These extend existing Evaluation, open Community, Host authority, immutable-Run, Provenance and external-effect responsibilities. Only their stated conceptual scope is accepted; implementation mechanisms, governance procedures, licensing and commercial arrangements remain open. Owner identifiers in the v0.10 table are specific to that revision.

The architecture distinguishes three categories:

1. **Accepted Architecture Decisions:** ADR-001 through ADR-075 and their stated current scope (current applicability: section „Geltungsstatus heute“ above), including the accepted storage and target architecture extensions indexed below; Proposed records are not accepted.
2. **Current architectural model and constraints:** The architecture documents explain concepts, dependencies, and examples consistent with those decisions.
3. **Explicit OPEN QUESTIONS:** Unresolved alternatives and details, not accepted decisions or implicit implementation assumptions.

An `OPEN QUESTION` in any architecture document, including an ADR's Non-Decisions, is explicitly not an accepted decision. `Status: Accepted` applies only to the Decision section and its scope; it does not accept an alternative listed as unresolved elsewhere. These ADRs do not exhaust every existing principle or make unindexed principles invalid.

## Status Terms

| Status | Meaning |
| --- | --- |
| Proposed | A decision proposal under discussion, not yet accepted |
| Accepted | An established decision within the record's stated scope |
| Rejected | A considered proposal that was not adopted; retained for context |
| Superseded | A previously accepted decision replaced by another referenced ADR |

## Accepted Decision Index

- [ADR-001: Core is not a truth authority](0001-core-is-not-a-truth-authority.md)
- [ADR-002: Claims and Evidence form the epistemic foundation](0002-claims-and-evidence-form-the-epistemic-foundation.md)
- [ADR-003: Relationships and Events are grounded in Claims and Evidence](0003-relationships-and-events-are-grounded-in-claims-and-evidence.md)
- [ADR-004: General Intelligence is an Intelligence Pack, not Core functionality](0004-general-intelligence-is-a-pack-not-core-functionality.md)
- [ADR-005: Competing Interpretations may coexist](0005-competing-interpretations-may-coexist.md)
- [ADR-006: Pack composition does not imply quality improvement](0006-pack-composition-does-not-imply-quality-improvement.md)
- [ADR-007: AI-generated Packs receive no privileged trust](0007-ai-generated-packs-receive-no-privileged-trust.md)
- [ADR-008: Entity Resolution decisions are reversible and traceable](0008-entity-resolution-decisions-are-reversible-and-traceable.md)

## Architecture v0.5 Historical Decision Index

The fourteen v0.5 references retain their sequential ADR identifiers and recorded Status: Accepted as the historical v0.5 state. Acceptance in that historical context does not make a clause superseded below a current requirement. All prior decision files and the `docs/architecture-v0.5` branch remain unchanged; current applicability is recorded explicitly rather than erasing earlier decisions.

- [ADR-009: Analysis Run semantics](0009-analysis-run-semantics.md) — AR-05-01
- [ADR-010: Dependency-graph execution](0010-dependency-graph-execution.md) — AR-05-02
- [ADR-011: Hybrid planning authority](0011-hybrid-planning-authority.md) — AR-05-03
- [ADR-012: Non-destructive Pack composition](0012-non-destructive-pack-composition.md) — AR-05-04
- [ADR-013: Partial-success execution semantics](0013-partial-success-execution-semantics.md) — AR-05-05
- [ADR-014: Retry and Rerun separation](0014-retry-and-rerun-separation.md) — AR-05-06
- [ADR-015: Budget as a first-class runtime constraint](0015-budget-as-a-first-class-runtime-constraint.md) — AR-05-07
- [ADR-016: Mandatory provenance core](0016-mandatory-provenance-core.md) — AR-05-08
- [ADR-017: Controlled dynamic plan expansion](0017-controlled-dynamic-plan-expansion.md) — AR-05-09
- [ADR-018: Human-editable AI plans](0018-human-editable-ai-plans.md) — AR-05-10
- [ADR-019: Human intervention during execution](0019-human-intervention-during-execution.md) — AR-05-11
- [ADR-020: Policy-controlled autonomy](0020-policy-controlled-autonomy.md) — AR-05-12
- [ADR-021: Separate human Assessments from Findings](0021-separate-human-assessments-from-findings.md) — AR-05-13
- [ADR-022: Explicit Resolution and configurable resolution authority](0022-explicit-resolution-and-configurable-resolution-authority.md) — AR-05-14

## Architecture v0.6 Run-boundary and Dependency-change Decisions

- [ADR-023: Simple for humans, precise internally](0023-simple-for-humans-precise-internally.md) — Status: Accepted
- [ADR-024: One analytical mandate per Run](0024-one-analytical-mandate-per-run.md) — Status: Accepted
- [ADR-025: Mandate-bounded adaptive execution](0025-mandate-bounded-adaptive-execution.md) — Status: Accepted
- [ADR-026: Meaningful plan control with optional technical inspection](0026-meaningful-plan-control-with-optional-technical-inspection.md) — Status: Accepted
- [ADR-027: Provenance-preserving internal reuse](0027-provenance-preserving-internal-reuse.md) — Status: Accepted
- [ADR-028: Resource ranges and bounded exploration policies](0028-resource-ranges-and-bounded-exploration-policies.md) — Status: Accepted
- [ADR-029: Dependency-aware stale and downstream invalidation semantics](0029-dependency-aware-stale-and-invalidation-semantics.md) — Status: Accepted

Architecture v0.6 decides the Run-boundary model and the semantic consequences of dependency changes together, while leaving technical invalidation mechanisms for later design. ADR-029 extends ADR-024/025 and constrains ADR-027: new Runs preserve historical outputs and assess relevant dependencies for selective reuse/recomputation; staleness is contextual and does not automatically imply supersession or failed execution.

## Architecture v0.7 Dependency, Uncertainty, and Recalculation Decisions

| Accepted ADR | Accepted owner decisions | Earlier scope extended |
| --- | --- | --- |
| [ADR-030: Dependency and Output Contracts](0030-dependency-and-output-contracts.md) | 1C — Contractually Defined Dependencies; 5C — Combined Contract Authority | ADR-010/011 dependency/validation responsibilities; contract boundaries in ADR-024/025/027/029 |
| [ADR-031: Adaptive Partial-Input Execution](0031-adaptive-partial-input-execution.md) | 2D — Adaptive Handling of Partial Inputs; 6C — Mandate-Bounded AI Flexibility | ADR-013 partial work and ADR-024/025 immutable-mandate/adaptation limits |
| [ADR-032: Completeness and Execution Outcome Separation](0032-completeness-and-execution-outcome-separation.md) | 7C — Separate Execution Outcomes and Completeness | ADR-013 outcomes retained, fulfillment/coverage/support/review distinguished |
| [ADR-033: Structured Uncertainty and Domain Extensions](0033-structured-uncertainty-and-domain-extensions.md) | 3C — Structured Evidence and Uncertainty; 8C — Common Uncertainty Minimum with Domain Extensions | Knowledge Architecture and ADR-002/005/008 epistemic/identity boundaries |
| [ADR-034: Dependency-Aware Recalculation Control](0034-dependency-aware-recalculation-control.md) | 4C — Dependency-Aware Recalculation; 9C — Policy-Controlled Recalculation | ADR-027/029 reuse/staleness, ADR-024/025 Run boundaries, and policy-controlled execution |

All five records have **Status: Accepted**. None supersedes an earlier accepted constraint. The [current Runtime reference](../analysis-runtime-and-orchestration.md) explains their operating model and examples. Specifications and AI requirements do not authorize execution; structured uncertainty is not truth; recomputation does not mutate history.

## Architecture v0.8 Retrieval, Information Access, Security and Privacy Decisions

| Accepted owner decision | Accepted ADR | Conceptual responsibility |
| --- | --- | --- |
| **1C — Host-Controlled Access with Pack-Level Restrictions** | [ADR-035: Host-Controlled Access and Pack Restrictions](0035-host-controlled-access-and-pack-restrictions.md) | Host/admin authority, narrowing Pack restrictions, use-boundary checks and attributable denials |
| **2C — Purpose-Bound Combination of Authorized Information** | [ADR-036: Purpose-Bound Information Combination](0036-purpose-bound-information-combination.md) | Authorized combined purpose/context, contributing restrictions, lineage, and indirect disclosure |
| **3B — Composable Retrieval Capabilities** | [ADR-037: Composable Retrieval Capabilities](0037-composable-retrieval-capabilities.md) | Multiple logical strategies, distinct original/derived and epistemic roles, contract-compatible results |
| **4B — Explicit Retrieval Coverage and Limitations** | [ADR-038: Retrieval Coverage and Limitations](0038-retrieval-coverage-and-limitations.md) | Requested versus examined scope, gaps/unknowns, protected metadata, and no unsupported negative conclusions |
| **5C — Controlled External AI Processing** | [ADR-039: Controlled External AI Processing](0039-controlled-external-ai-processing.md) | Separately authorized external use/disclosure, compatible alternatives, and invocation/action separation |
| **6C — Revocation-Aware Information Access and Derived Data Lifecycle** | [ADR-040: Revocation and Derived Information Lifecycle](0040-revocation-and-derived-information-lifecycle.md) | Current authorization, dependency-aware impact, restricted reuse/disclosure, permitted history, and applicable deletion |

All six records have **Status: Accepted**. The [retrieval reference](../retrieval-and-information-access.md) explains selection, composition, context and coverage; the [security reference](../security-privacy-and-access.md) defines their shared conceptual authority and information-use boundaries. No Pack, AI instruction, retrieved content, index, prior grant, or audit record becomes an alternative permission authority. No additional owner decision is introduced.

## Architecture v0.9 Human Review, Collaboration, Outputs and External Actions

| Accepted owner decision | Accepted ADR | Conceptual responsibility |
| --- | --- | --- |
| **1B — Extensible Human Review Model** | [ADR-041: Extensible Human Review Model](0041-extensible-human-review-model.md) | Common attributable review context with target-specific criteria, decisions and authority; Finding review retained |
| **2C — Independent Collaborative Review** | [ADR-042: Independent Collaborative Review](0042-independent-collaborative-review.md) | Independent concurrent contributions, disagreement, assignments and reconsideration without implied decision rights |
| **3C — Scoped Resolution Authority and Escalation** | [ADR-043: Scoped Resolution Authority and Escalation](0043-scoped-resolution-authority-and-escalation.md) | Context/risk-aware policy-scoped determinations, explicit authority and escalation without majority truth |
| **4B — Review Corrections and Run Boundaries** | [ADR-044: Review Corrections and Run Boundaries](0044-review-corrections-and-run-boundaries.md) | Attributable correction separated from execution; material renewed analysis uses linked new Runs |
| **5C — Versioned Outputs and Release Lifecycle** | [ADR-045: Versioned Outputs and Release Lifecycle](0045-versioned-outputs-and-release-lifecycle.md) | Distinct analytical results, versioned drafts, specific released versions and permitted release history |
| **6B — Purpose-Bound Output Disclosure and Publication** | [ADR-046: Purpose-Bound Output Disclosure and Publication](0046-purpose-bound-output-disclosure-and-publication.md) | Recipient/purpose/context-specific disclosure with source, derived and metadata restrictions |
| **7C — Policy-Controlled External Actions** | [ADR-047: Policy-Controlled External Actions](0047-policy-controlled-external-actions.md) | Host-granted operation/destination/scope, current restrictions, bounded autonomy and applicable approvals |
| **8C — External Action Outcomes and Retry Safety** | [ADR-048: External Action Outcomes and Retry Safety](0048-external-action-outcomes-and-retry-safety.md) | Intention, authorization, attempt, response and effect distinctions; safe eligibility for follow-up and repetition |

All eight records have **Status: Accepted**. [Human Review and Collaboration](../human-review-and-collaboration.md) explains ADR-041 through ADR-044; [Outputs and External Actions](../outputs-and-external-actions.md) explains ADR-045 through ADR-048. Both apply the shared [Security, Privacy, and Access](../security-privacy-and-access.md) boundary. A review, assignment, Resolution, release, AI call or execution outcome does not become an alternative permission authority. No earlier accepted decision is replaced.

## Architecture v0.10 Evaluation, Community Exchange and Operations

| Accepted owner decision | Accepted ADR | Conceptual responsibility |
| --- | --- | --- |
| **1B — Multi-Level Evaluation** | [ADR-049: Multi-Level Evaluation](0049-multi-level-evaluation.md) | Actual tested component/configuration/workflow scope, distinct perspectives/dimensions and attributable reports |
| **2B — Change- and Risk-Based Re-Evaluation** | [ADR-050: Change- and Risk-Based Re-Evaluation](0050-change-and-risk-based-re-evaluation.md) | Relevant change/dependency/risk assessment, required testing coverage and separate verification applicability |
| **3B — Plural Benchmark References and Disputed Judgements** | [ADR-051: Plural Benchmark References and Disputed Judgements](0051-plural-benchmark-references-and-disputes.md) | Attributable competing references/Board statements and context-specific comparisons without universal truth |
| **4C — Local-First Community Registries** | [ADR-052: Local-First Community Registry Architecture](0052-local-first-community-registry-architecture.md) | Independent local references, optional connected Hub/Registries/exchange and restricted voluntary disclosure |
| **5B — Separation of Publication, Adoption and Execution Trust** | [ADR-053: Publication, Adoption and Execution Trust Boundaries](0053-publication-adoption-and-execution-trust-boundaries.md) | Distinct discovery/publication/adoption/validation/activation/execution and actual Host grant boundaries |
| **6B — Independent Community Feedback, Evaluation and Moderation** | [ADR-054: Community Feedback and Moderation Governance](0054-community-feedback-and-moderation-governance.md) | Separate ratings, Evaluation, Board statements and moderation; accountable challenges and contributions |
| **7C — Independent Self-Hosted and Offline Operation** | [ADR-055: Independent Self-Hosted and Offline Operation](0055-independent-self-hosted-and-offline-operation.md) | Fundamental operation independent of central services with honest locally available/authorized workflow limits |
| **8B — Privacy-Preserving Operations and Diagnostics** | [ADR-056: Privacy-Preserving Operations and Diagnostics](0056-privacy-preserving-operations-and-diagnostics.md) | Operational status/resources and permitted diagnostics distinct from analytical quality and mandatory Provenance |
| **9B — Controlled Recovery and Updates** | [ADR-057: Controlled Recovery and Updates](0057-controlled-recovery-and-updates.md) | Authorized continuation/reuse, immutable mandates, actual version context and uncertain-effect recovery safety |

All nine records have **Status: Accepted**. [Evaluation System](../evaluation-system.md), [Community Registry and Exchange](../community-registry.md) and [Operations and Diagnostics](../operations-and-diagnostics.md) explain their responsibilities and hypothetical examples. Publication, quality claims, operational control and diagnostics create no alternative permission authority. The accepted choices do not declare overall architecture completeness, implementation readiness, a selected MVP or a development stack. The [Roadmap](../architecture-roadmap.md) preserves the next platform-wide review and remaining Pack Lifecycle/AI Components and cross-component work.

## Accepted Storage, Multimodal and Deployment Extension

The following four records have **Status: Accepted**, under explicit project-owner approval on 23 October 2026 (Europe/Berlin), following consistency verification against merged PR #20 and bounded MVP1-08 Draft PR #21. ADR-001 through ADR-057 and their current applicability remain unchanged. Existing OPEN QUESTIONS, profile-specific controls and required verification retain their scope. This acceptance does not renumber the architecture revision or establish implementation or production readiness.

| Accepted ADR | Architectural responsibility |
| --- | --- |
| [ADR-058: Storage Architecture and Portability](0058-storage-architecture-and-portability.md) | Logical storage roles/contracts, portable references, authorized export/re-import and deployment independence |
| [ADR-059: Multimodal Assets and Original Integrity](0059-multimodal-assets-and-original-integrity.md) | Distinct capture/content/source/version identity, native modality locations and bounded untrusted processing |
| [ADR-060: Workspace and Tenant Isolation](0060-workspace-and-tenant-isolation.md) | Trusted scope through primary/secondary storage, jobs and operational copies |
| [ADR-061: Persistence, Backup and Deletion Lifecycle](0061-persistence-backup-and-deletion-lifecycle.md) | Atomic visibility, interruption recovery, copy lifecycle, backup expiry and quotas |

Deployment and Storage Independence is consolidated into ADR-058: ADR-055 already accepts independent offline/self-hosted operation, while ADR-058 adds the storage portability contract. No ADR-062 is allocated or reserved. The [coverage review](../storage-architecture-review.md) records baseline/PR #19 verification, contradictions and overlaps, guarantees versus later controls, MVP1-08 readiness, and prioritized owner decisions. This is documentation-only acceptance; no implementation, new increment or production capability is authorized by it.

## Accepted Target Architecture Extension

The following records have **Status: Accepted** (ADR-062 to ADR-065 under explicit project-owner approval of N1=A, N2=A, N3=A, N4=A, F1=A, F2=A and F3=A on 26 October 2026 (Europe/Berlin), for documentation; ADR-066 to ADR-075 under the owner decisions named in the table). ADR-001 through ADR-061 remain unchanged and none is superseded. The [target architecture overview](../target-architecture.md) contains the decision evidence, boundaries, operating modes, conflicts and open questions. No implementation, infrastructure or network service is authorized, and the architecture revision is not renumbered.

| Accepted ADR | Owner decisions | Architectural responsibility | Earlier scope applied |
| --- | --- | --- | --- |
| [ADR-062: Research Workspaces and Purpose-Bound Release](0062-research-workspaces-and-purpose-bound-release.md) | N1, F1 (workspace part) | Workspace as investigation context; public-scope use; explicit, purpose-bound, revocable release of workspace-bound artifacts | ADR-060 refined; ADR-024/035/036 applied |
| [ADR-063: Configurable Public Data Access](0063-configurable-public-data-access.md) | N2, F1, F2, F3 | Access modes A–D in one retrieval boundary; operator maximum and workspace narrowing; evidence capture for online results; priority | ADR-035/037/038/039/055/058/059 applied |
| [ADR-064: Shared Public Knowledge Base and Release](0064-shared-public-knowledge-base-and-release.md) | N3 | Original/Assertion/Interpretation; separate checks; release records; public-scope write authority | ADR-001/002/005/008/045/046/054 applied |
| [ADR-065: Engine and Intelligence Pack Boundary](0065-engine-and-intelligence-pack-boundary.md) | N4, web applications | Pack declarations and executable algorithms; engine/Pack responsibilities; Host-chosen execution; composition evaluation; web-app presets | Pack Model v0.2 and ADR-004/006/007/012/024/035/053 applied |
| [ADR-066: External AI Processing of Documents from Public Websites](0066-external-ai-processing-of-web-sources.md) | Owner decision 23.11.2026 | Web sources permit external model processing where the website's imprint or terms were checked and forbid nothing (one check per website); per-run opt-in and full-text bans unchanged | ADR-035/039 applied |
| [ADR-067: Public Sources Permit External AI Processing; Internal Uploads Need an Opt-in](0067-public-sources-permit-external-ai-processing.md) | Owner decision 24.11.2026 | Public web documents and files imported with their public URL permit external model processing unless the website explicitly forbids it (no per-site check); internal imports need an explicit opt-in; per-run opt-in and full-text bans unchanged | Amends ADR-066; ADR-035/039 applied |
| [ADR-068: Knowledge Layer, Shared Private Library and Editorial Workplace](0068-knowledge-layer-and-editorial-workplace.md) | Owner decisions 24.11.2026 (#145, B1) | Knowledge database per scope; three levels with a shared private library reached by explicit shares; claims bound to evidence states; stored text versions and history snapshots; passage review of articles including unmarked facts; preview, export and publication kept apart; legal blocking and deletion; local Starlette/Jinja2 interface | ADR-001/002/005/016/021/040/045/046/061/062/064 applied |
| [ADR-069: Editorial Interface with Jinja2 and HTMX; Denkgut.eu as a Separate Publication Site](0069-editorial-interface-jinja2-htmx.md) | Owner request 25.11.2026 | Server-rendered Jinja2/KERN with HTMX as the only general script, vendored and pinned, CSP `script-src 'self'`, one handler for page and fragment; components (pdf.js, editor, graph) only where needed; JSON API separate under `/api/v1`; Playwright browser tests; Denkgut.eu (Astro, KERN) consumes only a versioned released publication export | ADR-068 extended |
| [ADR-070: Durable Identifiers for Knowledge Objects](0070-durable-identifiers-for-knowledge-objects.md) | Owner decisions 25.11.2026 (#156, C1.0b) | Random UUID `uid` for every row of the knowledge database, given and kept by triggers; schema v5 migration in one transaction, repeatable and checked by `knowledge migrate`; uids in export manifest v2; a uid is no permission | ADR-016/068 applied |
| [ADR-071: Workspace Protection Levels and One Authorization for Every Way Out](0071-workspace-protection-levels-and-one-authorization.md) | Owner decisions 25.11.2026 (#156, C1.0c) | Level `standard` or `keine_externe_ki` in the workspace manifest, set by the operator, only stricter; unknown level lets nothing out; one `authorize` for export, external AI, upload, publication and network; no level permits upload or publication; no temporary copies outside the workspace | ADR-035/036/039/060/062/066/067 applied |
| [ADR-072: A Stated Public Address Never Permits External AI Processing of an Imported File](0072-stated-addresses-never-permit-external-ai.md) | Owner instruction 25.11.2026 (review of #164) | An imported file's stated public URL is provenance only; external processing needs the explicit opt-in at import, refused if the website forbids it; the current rule withdraws it from earlier imports without an opt-in | Amends ADR-067 for imported files; ADR-035/039 applied |
| [ADR-073: Research Projects with an Agreed Publication Goal and Deterministic Approval Gates](0073-research-projects-and-approval-gates.md) | Owner acceptance 26.11.2026 (PR #170, decisions F1–F12) | Research project in the workspace's knowledge store, one case per project, agreement and concept with checksums, gates P1–P5, three states per question, review queue, halting only for listed reasons, deletion takes precedence | Principles of ADR-011/018/024/026/032 taken over for research projects only |
| [ADR-074: Bounded Adaptive Research Execution under an Approved Research Concept](0074-bounded-adaptive-research-execution.md) | Owner acceptance 26.11.2026 (PR #170, decisions V3, V5, V6, E1–E5) | Deterministic loop without agent framework, stock-taking first, action states, OS file lock per project, limits on three levels with over-counting reservation, quality criteria, relative source quality with versioned profiles, five-stage selection, empirical check before AI selection | Principles of ADR-015/017/019/025/028/032 for research projects only; ADR-048 applied |
| [ADR-075: One Authorization for Every Outbound Source Access, Released Outbound Terms and the Level `rein_lokal`](0075-connector-catalogue-and-outbound-search-queries.md) | Owner acceptance 26.11.2026 (PR #170, decisions F2, V1, V2, V4, V7, V8) | Every network access of a connector is a way out decided by `authorize` and enforced in the fetcher; explicit connector permission per workspace with confirmed migration; internal and outbound context separate; documented remaining disclosure; level `rein_lokal`; one connector interface and catalogue | ADR-063 made concrete; ADR-071 extended without weakening; audit item K5 |


**Numbering note:** The statement above that no ADR-062 is allocated or reserved referred to the provisional “Deployment and Storage Independence” record, which remains consolidated into ADR-058. Number 062 is now allocated to a different topic. ADR-058 and the historical storage review are not edited.

Per [AGENTS.md](../../../AGENTS.md), ADR-062 to ADR-065 govern capabilities that are mostly not enabled yet (multi-workspace use, releases, public knowledge base, online service, package distribution). They need no implementation now, must not be contradicted, and apply as soon as the capability is enabled.

## Current Applicability of Earlier Decisions

| Historical decision | Current applicability through v0.10 |
| --- | --- |
| ADR-009: Analysis Run semantics | Partially superseded by ADR-024: Run identity and initial/history preservation remain; analytical mandate changes require new Runs rather than in-Run analytical Plan Revisions |
| ADR-010: Dependency-graph execution | Graph/Step/Attempt/dependency model retained; ADR-025 partially supersedes the requirement for proposed additions to create analytical Plan Revisions |
| ADR-019: Human intervention | Partially superseded by ADR-024: inspect/pause/resume/cancel remain operational controls; material analytical interventions start new linked Runs; ADR-029 resolves the historically deferred stale/downstream semantic question |
| ADR-017: Controlled dynamic expansion | Refined/partially superseded by ADR-025: validation, approvals, and bounded expansion remain; within-mandate adaptation is recorded without analytical Plan Revisions; mandate expansion creates a new Run |
| ADR-018: Human-editable AI plans | Refined by ADR-026: inspectability/editability remain; internal graph/model/Step details need not be mandatory in default interaction |
| ADR-015: First-class budget | Refined by ADR-028: hard limits/accounting remain; users need not type budgets, ranges are not customer prices, and ADR-024 requires new Runs for material scope/resource-policy changes |
| ADR-014: Retry/Rerun separation | Compatible and retained: Retry is another Attempt of the same work; rerun or material mandate change creates a new Run |
| ADR-016: Mandatory Provenance | Retained, with ADR-024/025/027 context: preserve mandates, actual adaptations, new-Run links, and producer/consumer reuse attribution; historical revisions remain historical records; ADR-029 adds dependency-change/currentness attribution |
| ADR-010/011 and contract Non-Decisions in ADR-024/025/027/029 | ADR-030/031 resolve conceptual contract origins, validation/enforcement, dependency categories, output-use conditions, and permitted partial-input responses; final representations, assessment methods, and algorithms remain open |
| ADR-013: Partial-success semantics | ADR-032 extends completeness separation; SUCCESS, PARTIAL_SUCCESS, FAILED, CANCELLED, and BUDGET_EXHAUSTED are retained; final status aggregation remains open |
| Knowledge uncertainty principles and ADR-002/005/008 | ADR-033 establishes a common semantic minimum and domain extensions; no universal score, final schema, or identity algorithm is selected |
| ADR-027/029: Reuse and dependency-change semantics | ADR-034 resolves policy-controlled recalculation responsibilities and authorized initiation/deferral; detailed validity/propagation methods, exact triggers, scheduling, and implementation remain open |
| Other v0.1–v0.5 decisions | Remain in force; no Core truth authority, knowledge, Pack attribution, partial-success, Assessment/Resolution, privacy, or Evaluation principle is superseded |

The following v0.8 clarifications apply together with the retained scopes above:

| Earlier scope | Current applicability under v0.8 |
| --- | --- |
| ADR-007 and Host-controlled Pack capabilities | ADR-035 establishes common conceptual authority and Pack/component restrictions that can only narrow effective permission. Concrete identity/role models, policy precedence, permission representations, and isolation/enforcement remain open. |
| v0.4 acquisition/processing restrictions | ADR-035/036/037 extend the same access/use/disclosure/retention boundaries through retrieval, combination, and downstream consumption. Originals and derived representations remain distinct; no retrieval path bypasses ingestion or Runtime/Knowledge/Pack authorization. |
| ADR-016 mandatory Provenance | ADR-035/038/039/040 extend attribution to use-boundary decisions, restricted coverage, external processing/disclosure, and lifecycle effects. Internal audit context is retained and disclosed only as permitted; protected source existence, content, metadata, and deleted payloads cannot be exposed through audit references. Detailed audit representations/retention remain open. |
| ADR-023 simple human model | Relevant permissions, disclosure consequences, coverage gaps and lifecycle limitations remain understandable without mandatory internal policy, graph, or retrieval details. |
| ADR-024/025 immutable mandate and bounded adaptation | Accepted mandates do not freeze grants. Current authorization may prevent future work without modifying the historical mandate. Permitted alternatives remain contract- and mandate-bound; material analytical or relevant input changes requiring renewed execution create new linked Runs. |
| ADR-027 valid reuse | Prior successful retrieval or production never creates permanent permission. ADR-036/040 require current purpose/use authorization and all applicable contributing restrictions for reused originals, intermediates and analytical outputs. Cache/index mechanisms remain open. |
| ADR-029 historical outputs and contextual staleness | Its prohibition on deletion/rewrite in response to analytical dependency changes remains in force. It does not establish retention against applicable deletion requirements: ADR-016 already recognizes deleted/restricted content and ADR-024 qualifies preservation by retention policy. ADR-040 distinguishes analytical historical integrity from accessibility and physical retention; preserve permissible attribution without silently changing prior conclusions or retaining prohibited content. |
| ADR-030/031 contracts and partial-input adaptation | Retrieved, combined, transformed or reused information must satisfy the actual consumer's contract and current authorization. Redaction or loss of required context may limit or block use; a contract/AI request never grants access. Permitted partial work does not silently waive unmet obligations. |
| ADR-032/033 completeness and uncertainty | ADR-038 carries examined scope, exclusions, gaps, and relevant uncertainty downstream without metadata leakage. No matches, insufficient coverage, and evidence of absence remain distinct. Successful retrieval is neither completeness nor truth. |
| ADR-029/034 impact and recalculation | Restriction changes require dependency/provenance-aware assessment of affected use, validity and reuse; not all descendants have identical restrictions or become analytically stale. Impact or deletion obligations do not authorize recalculation, and changed access does not retroactively fail prior execution. Propagation, scheduling, exact triggers, and detailed deletion procedures remain open. |

The following v0.9 extensions apply together with the retained scopes above:

| Earlier scope | Current applicability under v0.9 |
| --- | --- |
| ADR-001/005/012 truth neutrality, competing views and non-destructive outputs | Independent reviews, scoped determinations and released artifacts do not establish universal truth or overwrite competing outputs. Review disagreement is meaningful information rather than automatic execution failure. |
| ADR-021 Finding Assessments | Extended, not replaced, by ADR-041/042. Findings remain immutable; separate append-only Assessments retain **ACCEPT, REJECT, UNCERTAIN, NEEDS_REVIEW**. Reconsideration creates an attributed Assessment superseding the reviewer's own earlier judgement without silently replacing others. Other target types need not be Findings and do not automatically use these states. |
| ADR-022 scoped Finding Resolutions | Extended, not replaced, by ADR-043. **ACCEPTED, REJECTED, UNRESOLVED, DISPUTED, SUPERSEDED** retain their established semantics and scope. Applicable Host/organizational policy, workflow, scope, eligibility and risk govern authority/escalation; no universal vote, role or reviewer count is selected. Governance for other target types may differ. |
| ADR-019 as refined by ADR-024/025, and ADR-026 plan control | Operational intervention and meaningful human control remain. ADR-044 does not restore in-Run analytical Plan Revisions or insert corrections into executed work. Review alone does not start a Run; materially renewed analytical execution uses an authorized linked Run. |
| ADR-024/025 immutable mandates and bounded adaptation | Material changes to assumptions, identity, relevant inputs, scope, parameters or downstream analytical decisions require new linked Runs where renewed analysis is required. Immaterial, already authorized adaptations remain under ADR-025. Draft editing, review and release are not automatically analytical execution. |
| ADR-027/029/034 reuse, contextual staleness and recalculation | Accepted corrections inform relevant dependency impact; prior results may become stale for a consuming context without being rewritten or retroactively failed. Compatible work may be reused with producer/consumer attribution, current restrictions and contracts. Review does not itself authorize recalculation or scheduling. |
| ADR-014 Retry/Rerun and external effects | ADR-048 establishes conceptual effect-aware retry eligibility, uncertainty, verification/reconciliation and intervention responsibilities. Analytical Retry remains another Attempt of the same work; Rerun remains a new Run. Neither automatically repeats an external effect. Mechanisms, idempotency/deduplication, transactions, delivery guarantees and recovery algorithms remain open. |
| ADR-020 policy-controlled autonomy | Assisted, Supervised and Autonomous Modes remain supported under Host grants, current permissions, Runtime validation and resource limits. ADR-047 allows bounded automatic actions where policy authorizes them; no mode or typical automatic-Retry example overrides ADR-048's uncertain-effect safeguards or required approvals. |
| ADR-016 Provenance and ADR-023 human simplicity | Review targets/contributions/authority, corrections/new-Run links, output versions/releases/disclosures and action proposals/approvals/attempts/responses/effects remain attributable as permitted. Significant consequences remain understandable without mandatory internal graphs or governance mechanisms. |
| ADR-030/032/033 contracts, completeness and uncertainty | Reviews and releases preserve applicable Evidence, assumptions, coverage, support and methodological limits. Technical completion, review acceptance, release and confirmed external effect remain separate; output transformation cannot silently satisfy a consumer contract when required context is lost. |
| ADR-035/036 actual authority and purpose-bound combination | Assignment, review, Resolution and release confer no broader grants. Recipients, destinations, purposes, operations and indirect inferences require their actual authorized context; protected citations, source identities and metadata cannot leak through outputs or review activity. |
| ADR-039 external AI processing | Its processing/disclosure permission remains distinct from ADR-047's consequential action authority. A permitted model call cannot authorize sending, submission, record mutation or another action. |
| ADR-040 revocation and lifecycle | Current authorization applies at release, action execution and further use; earlier approvals cannot override changed restrictions. Review, release and action history remain attributable as permitted without protected-content retention against applicable deletion requirements. Withdrawal/cancellation does not promise reversal of an external effect. |

The following v0.10 extensions apply together with the retained scopes above:

| Earlier scope | Current applicability under v0.10 |
| --- | --- |
| ADR-001/002/005 truth neutrality and competing interpretations | ADR-051 permits plural justified benchmark/reference judgements and Board statements without making them universal truth. Actual reference basis, task, version, method and limitations govern comparison. |
| ADR-006 Pack composition quality | ADR-049/050 preserve each relevant composed configuration's own Evaluation basis, absolute performance and marginal assessment. Prior component results or focused testing cannot automatically verify a new composition. Required test amount and verification validity remain separate. |
| Existing four Evaluation perspectives and actual tested configuration | ADR-049 extends assessment across components, model/configuration, Packs/compositions, acquisition/processing, retrieval, Runtime and complete workflows. Benchmarks, Human/Expert Review, Community Ratings and real-world outcomes retain distinct meanings; normal customer Runs need no mandatory full suite. |
| Earlier re-evaluation and reference-dispute Non-Decisions | ADR-050/051 decide conceptual applicability impact, relevance/risk/dependency-based coverage and plural attributable references/disputes. Datasets, metrics, thresholds, calibration, impact/arbitration methods, schedules and Board governance remain open. Historical reports are not rewritten. |
| ADR-007 and the single public/private Pack model | ADR-053 preserves equal trust treatment for manually written, AI-generated, public/private and executable content. Publication, popularity, commercial visibility, provenance/integrity, compatibility, Evaluation and actual execution authority are distinct. UNVERIFIED Packs remain possible and usable where Host policy permits. |
| Existing Community Registry/Hub and plural Evaluation Boards | ADR-052 resolves central dependence conceptually: local-first operation with optional compatible Registries/Hub and possible future federation. No Board is a mandatory publication gatekeeper. Namespaces, synchronization/federation protocols, topology and central operators remain open. |
| Community feedback, moderation and error-to-test contributions | ADR-054 establishes separate accountable feedback, formal reports, scoped Board statements and moderation, with challenges/corrections/disputes/appeals possible. Errors and private discoveries are contributed only through explicit authorization, review, sanitization and rights checks. Rating/moderation/appeal algorithms and institutions remain open. |
| Pack Lifecycle and AI Components | ADR-053 clarifies conceptual discovery/publication, adoption, validation, activation and execution boundaries. It does not resolve detailed loading, packaging, signing, compatibility, activation, dependency-resolution, isolation or AI-component invocation/result contracts; remaining conceptual gaps stay on the Roadmap. |
| ADR-014/015/020 and Runtime outcomes/resources | ADR-055/056/057 preserve Retry/Rerun, budgets, policy-controlled modes and partial-success semantics. Infrastructure failure does not invalidate every independent completed artifact; operational health differs from execution, completeness, evidence, review and Evaluation. Recovery cannot invent extra authority/resources. |
| ADR-016 mandatory Provenance | ADR-056 distinguishes diagnostics from mandatory analytical attribution while retaining relevant traceable relationships. Diagnostic minimization never removes the mandatory core, and mandatory accountability never authorizes unrestricted raw content, prompts, credentials, Evidence or metadata collection. |
| ADR-024/025/026 and ADR-027/029/030/032/033/034 | ADR-057 preserves immutable mandates, meaningful control, actual versions, contracts, uncertainty and dependency-aware reuse/impact during recovery/updates. Analytically immaterial compatible adaptation may continue only as authorized; material analytical/configuration changes require linked new Runs. Detailed restart/coordination/backup/update mechanisms remain open. |
| ADR-035 through ADR-040 information authority and lifecycle | Local/offline operation, Registries, diagnostics, backups and recovery copies remain restricted. Offline capability is no permanent access grant or guarantee of globally current remote context; missing required authorization/context can constrain work without requiring a central cloud service. Exchange and diagnosis do not authorize private upload or evade revocation/deletion. |
| ADR-041 through ADR-047 review/release/action separation | Plural Evaluation and moderation use their applicable scoped authority without universalizing Finding states. Review, publication, adoption, Registry visibility and diagnostic export do not grant execution or disclosure. External AI and actions retain separate current authorization. |
| ADR-048 uncertain external effects | ADR-057 applies its no-blind-repeat and verification/reconciliation/intervention responsibilities during restart, continuation and updates. A replayed analytical Step cannot silently repeat a submission; no restoration, delivery, rollback or effect-reversal guarantee is introduced. |

The v0.6 decisions replace only the scopes stated in their Historical relationship sections; v0.7 through v0.10 extend them without changing those boundaries. A historical file's unchanged status is not a claim that a superseded clause is still current or that a conceptual question explicitly resolved later remains wholly open. No high-level material mandate change may be kept inside a started Run by treating the detailed implementation boundary as unresolved.

## Process and Numbering

Use sequential filenames `NNNN-short-title.md` and titles `ADR-NNN: Title`. Preserve an accepted record's historical rationale when direction changes; document the replacement in a new ADR and link the superseded decision. Update affected architecture text and `OPEN QUESTION` markers only when a decision actually resolves their scope. Editorial clarification does not settle a separate open choice.

These records use a lightweight format. Non-Decisions must state which related schemas, algorithms, technologies, permissions, or other choices remain unresolved. No database, programming language, graph product, Vector Store, AI platform, framework, storage product, or deployment technology is selected by these records. Licensing and business-model questions remain open.

## Template

```markdown
# ADR-NNN: Title

Status: Proposed | Accepted | Rejected | Superseded

Historical basis or decision context:

## Context

## Decision

## Rationale

## Consequences

### Positive

### Trade-offs

## Non-Decisions

## Related Architecture
```

## Explicitly Unresolved Topics

- **OPEN QUESTION:** Which Packs or components may create Claims, and under what extraction, derivation, refinement, and review responsibilities? For the public scope only, ADR-064 assigns write authority to authorized central or editorial processes; within workspaces the question remains open.
- **OPEN QUESTION:** Formal Claim schemas, Evidence locators, Event and projection representations, temporal models, and equivalence handling.
- **OPEN QUESTION:** Pack formats, composition/conflict-resolution algorithms, selection algorithms, exact General Intelligence activation policy, Evaluation protocols, baselines, and final scoring thresholds. v0.5 accepts controlled proposal/validation boundaries, not those algorithms.
- **OPEN QUESTION:** Entity Resolution algorithms and review criteria, permission enforcement, and isolation/sandboxing implementation.
- **OPEN QUESTION:** Mandate representation and borderline materiality, detailed dependency/output-contract representations, domain-specific partial-input/output criteria and compatibility methods, uncertainty extension/calibration/comparison protocols, concurrent/in-flight intervention, policy precedence, retry/external-effect mechanisms (including idempotency, deduplication, compensation, transaction coordination, late responses, and delivery semantics), budget accounting/reservations, detailed review-governance mechanisms, audit retention/reproducibility tiers, propagation algorithms, internal caching/semantic reuse methods, hashing, cache invalidation, exact recalculation triggers/approval thresholds, repeated-change coordination, recomputation scheduling, and persistence/storage mechanisms. Run boundaries and core invalidation semantics are accepted in ADR-024/029; conceptual contract, partial-input, completeness, uncertainty, and policy-controlled recalculation boundaries are accepted in ADR-030 through ADR-034. ADR-041 through ADR-048 accept review/governance and release/action/effect responsibilities, not their detailed mechanisms. Internal mechanisms are not the default human mental model.
- **OPEN QUESTION:** Future physical storage/retrieval, technology selection, licensing, and business decisions.
- **OPEN QUESTION:** Concrete identity and authorization models; policy precedence/conflict-resolution algorithms; permission/restriction representations; cross-boundary and multi-user isolation; retrieval planning, ranking, indexing and query algorithms; cache authorization/invalidation; detailed revocation propagation/deletion/erasure procedures; legal retention determination, retention schedules and audit-data lifecycle; external AI provider agreements/transfer mechanisms; domain compliance requirements; detailed schemas, APIs and implementation technologies. ADR-035 through ADR-040 establish the conceptual responsibilities, not these choices.
- **OPEN QUESTION:** Review task schemas and detailed lifecycle states; reviewer identity/roles/qualification and target-specific criteria/states; concurrent editing/conflict algorithms; assignment/notification/scheduling; eligibility/risk thresholds; voting/escalation/delegation algorithms; Claim creation and domain-specific review authority; review/collaboration UI; output formats/rendering/signatures/templates; release-approval mechanisms; external service adapters/action protocols; exact authorization/approval enforcement; effect verification/reconciliation/compensation and recovery scheduling; concurrent or in-flight cancellation; domain legal/regulatory obligations; retention/audit/deletion/revocation implementation. ADR-041 through ADR-048 establish the conceptual guarantees while these choices remain open.
- **OPEN QUESTION:** Benchmark datasets, scoring/aggregation/calibration, coverage and risk thresholds, re-evaluation impact methods/schedules, reference-dispute and Board procedures; ratings/moderation/reputation/appeal algorithms and governance institutions; Registry namespaces/protocols/synchronization/federation; artifact formats/signatures/validation, installation/activation/dependency resolution and sandboxing; concrete identity/authorization enforcement; logging/telemetry/alerts and retention/audit lifecycle; backup/restore/checkpoint/failover/restart/update coordination; idempotency and external-effect reconciliation; hardware/runtime/storage/database/infrastructure, APIs/schemas, domain regulations, licensing and commercial arrangements. ADR-049 through ADR-057 decide responsibilities, not these mechanisms or policies. Remaining Pack Lifecycle/AI Components, cross-component gaps, architecture-wide consistency, prioritized detailed contracts, MVP boundaries and implementation planning require the next platform-wide review and subsequent decisions.

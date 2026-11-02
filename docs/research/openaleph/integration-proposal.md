# Kleiner Integrationsvorschlag: Suchprojektionen und austauschbare Backends

**Status: Vorschlag, keine beschlossene ADR-Änderung und keine Implementierung.** SQLite bleibt produktive Baseline. OpenSearch bleibt bis zu einem positiven, unabhängigen Qualitäts- und Sicherheitsnachweis ein Experiment. Der vorhandene PoC wird als Ausgangsmaterial verwendet; weder OpenAleph noch sein AGPL-Suchmodul werden eingebunden.

## 1. Ziel und unveränderliche Verantwortlichkeiten

Der externe Suchmotor darf Kandidaten und Scores liefern. OriginalStore bleibt maßgeblich für Originalbytes, Capture-/Quellidentität und aktuelle Beschränkungen. Der vorhandene Dokumentbestand bleibt maßgeblich für die reproduzierbare Extraktion, Chunk-Identität und Lokalisierungsdaten. Verifier bleibt für Zitatprüfung zuständig. Ein indexseitiger Offset, Highlight-Text oder _source-Inhalt darf diese Prüfung nie ersetzen.

Dieser Vorschlag lässt bestehende Original- und Graph-Speicherung, Extraktion, Chunking, Embedding-Profilvertrag und Golddefinitionen bestehen. Er ergänzt eine Suchprojektion und einen kleinen Adaptervertrag. Eine neue allgemeine Orchestrierungsplattform, ein Lakehouse, ein Graph-Server oder ein eigener Suchmaschinenkern sind nicht erforderlich.

## 2. Geplante Verzeichnisstruktur

~~~text
src/open_intelligence/documents/
  index.py                  # vorhandene SQLite-Persistenz/FTS bleibt
  service.py                # Autorisierung, Auswahl, Ergebnisauflösung
  chunking.py               # bleibt
  extract.py                # bleibt
  embeddings.py             # bleibt; Profilidentität wiederverwenden
  search.py                 # kleiner Vertrag + neutrale Query/Result-Typen
  search_backends/
    sqlite.py               # dünne Hülle um vorhandene Funktionen
    opensearch.py           # erst nach positivem Gate
    elasticsearch.py        # nur bei begründetem späterem Bedarf
  search_projection.py      # Export, Manifest, Generation, Löschabgleich
  reranking.py              # separate optionale Passagebewertung
experiments/opensearch/     # vorhandenen PoC gezielt erweitern
experiments/document_search/ # erst für klar registrierte neue Hypothese
scripts/evaluate_gold.py    # vorhandene Metriken verwenden
~~~

Keine dieser Produktdateien wird mit der Studie angelegt. Zuerst genügt der neutrale Ergebnisvertrag im Experiment. Erst bei einem Go wird er nach documents/ überführt. Keine vorsorgliche Implementierung dreier Backends.

## 3. Gemeinsame Schnittstelle

Konzeptionelle Python-Signaturen, eigene Entwurfsskizze:

~~~python
class SearchBackend(Protocol):
    def describe(self) -> BackendIdentity: ...
    def search(self, request: SearchRequest,
               *, access: AuthorizedSearchScope) -> CandidatePage: ...

class ProjectionWriter(Protocol):
    def build(self, snapshot: ProjectionSnapshot,
              *, generation: str) -> BuildReceipt: ...
    def apply(self, changes: ProjectionChanges,
              *, expected_generation: str) -> BuildReceipt: ...

class PassageReranker(Protocol):
    def rank(self, query: str, passages: Sequence[AuthorizedPassage],
             *, profile: RerankerProfile) -> RankedCandidates: ...
~~~

SearchRequest enthält: Querytext oder gespeicherte Querybytes, Suchziel document/passage/entity, Retrievalmodus lexical/vector/exact, typisierte fachliche Filter, limit, optionale autorisierte Dokumenteinschränkung und deterministischen Cursor. Der Vertrag transportiert keine beliebige Elasticsearch-DSL vom Client. Backend-spezifische Tuningparameter liegen in versionierten Profilen und werden im Bericht offengelegt.

AuthorizedSearchScope wird ausschließlich vom Host erzeugt: Principal, zugelassene Partitionen, Suchzweck, aktuelle Rechtegeneration und zulässige Quell-/Capture-Menge. Ein vom Nutzer mitgesendeter workspace_id oder ein Indexfeld darf diesen Scope nicht erweitern. Ein leerer oder fehlender Scope liefert keine Suche; „kein Filter“ ist kein zulässiger Fallback.

CandidatePage liefert IDs, eigene Rohscores, Kanalränge, backend identity, effektive Query-/Mapping-/Profilhashes, Exhaustion-/Truncation-Gründe und Cursor. Ein Score braucht Typ und Richtung (z. B. SQLite-BM25 aufsteigend intern, API-Relevanz absteigend), nicht nur einen Float. Kein Übersetzen verschiedener BM25-Scores in angeblich gemeinsame Relevanzwahrscheinlichkeiten.

### Einheitliche Ergebnis- und Experimentstruktur

~~~json
{
  "schema_version": "search-result/v1",
  "query_id": "de-3",
  "query_digest": "sha256-of-exact-request",
  "unit": "passage",
  "reference": {
    "partition_id": "authorized partition",
    "source_sha256": "original byte identity",
    "capture_set_digest": "canonical capture identity",
    "processing_digest": "extraction and chunking identity",
    "chunk_id": "existing stable chunk identity"
  },
  "channels": [{"name": "lexical", "rank": 7, "raw_score": 4.2}],
  "selection": {"stage": "selected", "rank": 7},
  "reranking": {"profile_digest": null, "score": null},
  "generation": "immutable projection manifest digest",
  "citation_verification": "not_performed_by_search"
}
~~~

Platzhalter im Beispiel sind keine gültigen produktiven Hashwerte. Dokumenttreffer haben keine chunk_id; Entity-Treffer besitzen eine separat typisierte Entity-Referenz. Die Ausgabe darf zusätzlich nur aus dem maßgeblichen Store aufgelöste Vorschauen/Locations tragen. Für Evaluation werden sämtliche Kanalrankings, die rohe Union, die ausgewählte Menge und das finale Ranking getrennt gespeichert. Das verhindert die Verwechslung von Pool-Recall mit Top-20-Qualität.

## 4. Suchprojektion und Identität

**Passagenindex:** eine Row pro bestehendem Chunk und Partition/Processing-Generation; Text, Überschrift, Eltern-Dokument-ID, Page/Sequence, typisierte Metadaten, aktuelle ACL-Projektion, optional unveränderte Float32-Vektoren. Externe _id wird aus einer kanonischen Serialisierung der zusammengesetzten Identität gebildet, nicht aus SQLite rowid.

**Dokumentindex:** eine Row pro Partition, Originalversion und Processing-Generation; Titel, Dokumentnummer/Identifier, Quelltyp, Sprache, Datum und zusammengeführter vorhandener Extraktionstext. Zusammenführung aus Chunks muss wiederholte Tabellenheader/Überlappungen berücksichtigen und ihren Algorithmus hashen. Keine neue OCR oder Neu-Chunking, um den Vergleich zu „verbessern“. Titel/Identifier nur aus gespeicherten Metadaten; kein Lookup bekannter Goldantworten.

**Entity-Suche:** vorhandenen graph/store.py weiterverwenden. Zunächst normalisierte exakte LEI/CIK-/Dokumentnummer-Abfragen und kontrollierte Namenssuche; kein zweiter Entity-Master. Eine textlich erwähnte LEI ist von einer strukturiert belegten LEI-Zuordnung zu unterscheiden.

Mapping zunächst klein: keyword für Identitäten, Nummern und Filter; text für Titel/Body/Headings; optional zusätzliche DE/EN-Analyserfelder als getrennte, registrierte Variante. Exakte und normalisierte Identifier getrennt speichern, insbesondere führende Nullen/Bindestriche/Prüfziffern nicht pauschal entfernen. Namensfolding ist ein eigener Indexkanal und darf die ursprüngliche Schreibweise nicht überschreiben. Synonymdateien benötigen Lizenznachweis und Inhaltsdigest.

BackendIdentity umfasst Engine-Version/Image-Digest, Clientversion, Plugin-/Analyzer-Versionen, effektives Mapping/Settings, Scherben-/Replikazahl, Index-Snapshot, Korpus- und Goldmanifest, Processing- und Embedding-Profil, Queryvektorbytes sowie Hardware-/Runtimeinformationen. Numerische Reproduzierbarkeit über CPUs ist zu prüfen, nicht aus dem Profilhash abzuleiten. Die vorhandenen digest/files_digest/profile_digest-Felder behalten ihre Bedeutung. [src/open_intelligence/documents/embeddings.py:L114](https://github.com/many4one/open-intelligence/blob/7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0/src/open_intelligence/documents/embeddings.py#L114), [experiments/opensearch/results/reproducibility.json:L1](https://github.com/many4one/open-intelligence/blob/fb9e9515631d644e94927ed23387451562f6d75c/experiments/opensearch/results/reproducibility.json#L1).

## 5. Datenfluss und Berechtigungen

~~~mermaid
sequenceDiagram
    participant U as Anfrage
    participant H as Host/Service
    participant B as Suchbackend
    participant S as Original-/Dokumentstore
    participant R as Optionaler Reranker
    U->>H: Frage, fachliche Filter
    H->>S: aktuelle Rechte, Captures, erlaubte Generation
    S-->>H: nicht erweiterbarer Suchscope
    H->>B: Query mit zwingendem Scope-/Quellfilter
    B-->>H: Kandidatenreferenzen, Scores, Limits
    H->>S: Referenzen/Generation/Rechte erneut prüfen
    S-->>H: erlaubte Passagen und Originalbezug
    H->>R: nur erlaubte Passagen, explizites Profil
    R-->>H: separate Rankingwerte
    H->>S: endgültige Rechte-/Zitatprüfung bei Verwendung
    H-->>U: geprüfte Quellenreferenzen und Prüfstatus
~~~

Physisch getrennte öffentliche und private Indizes sind die einfachste erste externe Projektion. Keine Wildcard über alle Workspaces. Jede lexikalische/kNN-/Dokumenten-/Facet-Query erhält die erlaubte Partition und Quellmenge **vor oder während Retrieval**. Für kNN muss der konkrete Filterpfad im gewählten OpenSearch-/Lucene-Backend nachgewiesen werden; post_filter nach ANN allein erfüllt den Vertrag nicht.

Bei kleinem Korpus lässt sich die aktuell autorisierte Dokumentmenge serverseitig bestimmen und als terms-Filter verwenden. Wenn dies skaliert werden muss: versionierte ACL-Projektion plus sofort wirksame Sperrliste für Widerrufe; veraltete oder unbekannte ACL-Generation sperrt die Suche. Datenminimierung gilt auch für Facetten, Suggestion, Total-Hits, Fehler und Diagnoselogs. Späte Quellenprüfung bleibt zusätzlich nötig, weil Rechte zwischen Suche und Anzeige wechseln können.

Gleiche Originalbytes in Public/Private können verschiedene Captures und Rechte besitzen. Vor Autorisierung nicht nach globalem SHA deduplizieren. Danach darf die Darstellung gleiche Passagen zusammenfassen, muss aber den zulässigen Capture-Bezug erhalten. Der aktuelle _Authorizer-Cache mit Hash **und Capture-Menge** ist dafür eine wichtige Vorgabe. [src/open_intelligence/documents/service.py:L112](https://github.com/many4one/open-intelligence/blob/7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0/src/open_intelligence/documents/service.py#L112).

Für eine gehostete Plattform muss vor Freischaltung echter Mehrbenutzerbetrieb separat entworfen und geprüft werden; dieser Vorschlag behauptet keine bereits vorhandene Tenant-Sicherheit. Externe Reranker-APIs sind nur bei erlaubten Quellrestriktionen und expliziter Aktivierung zulässig; dieser Auftrag autorisiert keine solche Inferenz.

## 6. Kandidatenkombination und separates Ranking

1. Lexikalische Passage-, bestehende semantische Passage-, exakte Identifier- und ggf. Dokumentkanäle getrennt ausführen. Je Kanal Tiefe und Budget protokollieren.
2. Dokumentkanal öffnet zusätzliche **bestehende** Passagen in den ausgewählten Dokumenten. Ein globaler Passagekanal bleibt als Rückfall enthalten; ein hartes Dokument-Gate könnte relevante Quellen ausschließen.
3. Autorisierte Union mit zusammengesetzter Identität bilden. Rohunion und jeden Auswahlverlust festhalten. „Top50“ muss immer Kanal- oder globale Grenze benennen.
4. Eine explizite Auswahlstrategie auf ein festes Re-Ranking-Budget anwenden. Zunächst RRF-Baseline behalten; Rangpositionen mehrerer nahezu identischer Queries nicht als unabhängige Evidenz addieren.
5. Optionales Re-Ranking bewertet Frage/Passage-Inhalt separat. Es kann weder fehlende Kandidaten erzeugen noch Quellenintegrität belegen. Die negative E3-Rangheuristik ist kein Beweis gegen einen Cross-Encoder, aber auch kein Grund, einen großen LLM-Dienst sofort einzuführen.

Ein Dokument-Score wird nicht blind in jeden Passage-Score addiert: E4 testete eine solche Mischung ohne Gewinn. Dokumentretrieval und Passagenbewertung bekommen eigene ablationierbare Aufgaben. Der bestehende OpenSearch-BM25-Gewinn muss zunächst in einer gespeicherten Union sichtbar bleiben, bevor neue Fusion vorgeschlagen wird.

## 7. Moduländerungen und Migration

| Modul | Vorschlag |
| --- | --- |
| core/foundation.py, data/original_store.py, data/scope.py, ai/evidence.py | Semantik unverändert; vorhandene Prüfungen über service.py wiederverwenden |
| documents/extract.py, chunking.py, embeddings.py | Zunächst unverändert; keine neuen Chunks oder Vektoren im Backend-Vergleich |
| documents/index.py | Bestehende Persistenz behalten; allenfalls begrenzte Snapshot-/Export-Lesemethode ergänzen |
| documents/service.py | Backend auswählen; zwingenden Suchscope bilden; neutrale Kandidaten zusammenführen und aus Stores auflösen |
| graph/store.py, graph/ftm.py | Bestehende Identitäten/Referenzen erhalten; optionale Suchprojektion ergänzen |
| experiments/opensearch/* | Export-/Profil-/Roundtrip-Prüfungen wiederverwenden; PoC-Sicherheitsannahmen ersetzen, bevor private Daten zugelassen werden |
| scripts/evaluate_gold.py | Unveränderte Goldsemantik; Adapterergebnisse einspeisen; @50/@200 und Stufenverlust ergänzen |
| CLI/Reports | Später additive Backend-/Moduswahl; Fallback und unvollständige Abdeckung sichtbar machen |

Migration in kleinen Schritten:

1. **Jetzt:** Studie und gespeicherte Ergebnisse; kein Produktivcode.
2. **Nächster eigener Experiment-PR:** modellfreies Kandidaten-Audit anhand #73/E4. Kein neuer Dienst nötig.
3. **Nur bei verbleibender klarer Hypothese:** isolierter unabhängiger Dokumentindex im vorhandenen Actions-Testansatz; gleicher Korpus, feste Queries, keine privaten Daten. Kein Produktions-Adapter nötig.
4. **Nach positivem Benchmark:** SQLite-Verhalten durch dünnen Adapter unverändert abbilden; dann OpenSearch mit Scope-Vertrag und Source-Hydration im Shadow-Modus, explizit auswählbar.
5. **Betriebsfreigabe separat:** vollständiger Export aus konsistentem SQLite-Snapshot → neue Generation → Count-/Hash-/Roundtrip-/ACL-Prüfung → atomarer Aliaswechsel. Alte Generation kurz für Rollback halten; Widerrufe gelten auch für sie. Änderungs-/Löschjournal erst ergänzen, wenn Vollrebuild nicht mehr genügt.
6. Bei Fehlern auf SQLite zurückfallen, **nur** wenn dessen Rechte-/Quellprüfungen erfolgreich sind. Backendfehler und Generation im Ergebnis nennen; keine gemischten Vergleichsläufe als ein Verfahren ausgeben. Unbekannte Rechte bedeuten Abbruch, nicht Fallback ohne Filter.

## 8. Priorisierung nach Nutzen und Kosten

Aufwand sind grobe Entwurfsschätzungen für eine mit dem Repository vertraute Person, keine Zusagen. A = kurzfristig testbar; B = erst bei positivem Benchmark; C = spätere Erweiterung; D = nicht empfohlen. Keine Maßnahme erhält allein aufgrund theoretischen Nutzens eine Produktivfreigabe.

| Maßnahme | Klasse / erwarteter Nutzen | Komplexität, Aufwand, Wartung | Ressourcen / Abhängigkeiten / Lizenz | Messbarkeit |
| --- | --- | --- | --- | --- |
| Gespeicherte #73-/E4-Kandidaten getrennt auditieren | A, direkter Bezug auf Kandidaten- und Fusionsverlust | niedrig, 0,5–1,5 Tage; kaum laufende Wartung | bestehendes Python, wenig RAM, kein Motor/Modell | vorhandenes Gold, Hashes und Ranglisten |
| Unabhängiger Dokumentindex plus Passagekanal | A als Experiment, B als Produkt; könnte fehlende Dokumente erschließen, E4 begrenzt Erwartung | mittel, 2–4 Tage Versuch; 3–5 Tage Härtung zusätzlich | vorhandener OpenSearch-Test; zusätzlicher Textindex, Größenmessung nötig | Dokument-Oracle und Passage-Recall separat |
| Typisierte Titel-/Identifier-/Metadatenfelder, DE/EN-Analyzer-Ablation | A/B, präziser Lookup; für de-3 fachsprachliche Wirkung unbewiesen | niedrig–mittel, 1–3 Tage; Analyzer-/Normalisierungsprofile pflegen | kleiner Indexzuwachs; Standard-Analyzer ohne AGPL; ICU optional prüfen | neue Identifier-/Sprachfragen nötig, Gold-v1 allein unzureichend |
| Separater kleiner Passage-Reranker | A nur als enges Folgeexperiment, B nach unabhängiger Bestätigung | mittel, 2–4 Tage plus Modellprüfung; Modellprofil und Regressionen pflegen | CPU-Latenz/RAM modellabhängig, vorab z. B. ≤4 GiB Prozessbudget; Modelllizenz separat | fester Pool trennt Rankingeffekt; E5a-Abbruch zuerst auswerten |
| Dünner SQLite-/OpenSearch-Adapter, Generationen und ACL-Filter | B, Voraussetzung für sicheren Backendwechsel; kein eigener Recallgewinn | mittel–hoch, 4–8 Tage inkl. Sicherheitsintegration; Versionspflege | ein zusätzlicher Dienst; Apache-kompatiblen Client wählen | Parität, Isolation, Roundtrip, Widerruf, Latenz |
| FtM-artige Entity-Suchfelder/Aliase | C, gut für Firmen/Personen; wenig Bezug zu de-3 | mittel, 3–6 Tage; Namensdaten und Matchingregeln pflegen | eigene Umsetzung; optional MIT-Rigour nach Versionsprüfung | eigener Entity-/Alias-Gold erforderlich |
| Elasticsearch-Zweitadapter | C, momentan kein belegter Zusatznutzen | mittel, 2–5 Tage plus doppelte CI/Betriebspflege | zweiter Server/Client, Distributions-/Hostinglizenz prüfen | nur spezifische ES-Funktion gegen äquivalentes OpenSearch testen |
| RRF-k/Quoten weiter auf denselben drei Fragen tunen | D, E2/E3 ohne Top-20-Erfolg | geringe Code-, hohe Overfittingkosten | wenig Rechenbedarf | keine unabhängige Validierung |
| OpenAleph/AGPL-Suchmodul direkt importieren oder Stack ersetzen | D, kein belegter Vorteil für unsere Passagen | hoch, Datenmodell-/Betriebsmigration | AGPL + weiterer Store/Worker/ES; hoher Betriebsaufwand | würde zu viele Variablen gleichzeitig ändern |

Die größten plausiblen Qualitätshebel sind somit: **unabhängige Dokumentkandidaten mit Passage-Rückfall**, **bessere typisierte lexikalische Repräsentation** und **inhaltliches Re-Ranking auf einem nachweislich ausreichend guten Pool**. Nur der begrenzte OpenSearch-BM25-Gewinn ist bereits gemessen; die konkreten neuen Kombinationen sind Hypothesen.

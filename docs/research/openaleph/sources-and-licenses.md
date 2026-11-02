# Quellen, Versionen, Nachweise und Lizenzbewertung

## 1. Untersuchungsmethode und Grenzen

Abrufdatum: **2026-11-02**, Zeitangaben hier UTC. Aktueller main wurde vor Abschluss nochmals gegen 7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0 geprüft. Alle fremden Repositories wurden ausschließlich durch [.github/workflows/openaleph-study.yml](../../../.github/workflows/openaleph-study.yml) im temporären GitHub-Actions-Runner ausgecheckt. Die lokale Analyse las dessen heruntergeladene Ergebnisartefakte; es gab keinen direkten lokalen Clone/Download dieser Repositories. Eigene Repository-Dateien und historische Experimentartefakte wurden über die GitHub-Verbindung gelesen.

[scripts/openaleph_study.py](../../../scripts/openaleph_study.py) sammelt ausgewählte UTF-8-Quell-/Dokumentationsdateien bis 500.000 Bytes, Funktions-/Klassenpositionen per Python-AST, Version-/Lizenzdateien und SHA-256-Manifeste. Versteckte Dateien, Git-Datenbanken, Testdaten/Fixtures und node_modules werden ausgeschlossen. Fremder Code wird nicht importiert, gebaut oder ausgeführt. Die Auswahl ist **keine vollständige SBOM, kein Laufzeittest und kein vollständiges Repository-Archiv**.

Die letzte vollständige Sammlung hat keine gemeldeten Quellenfehler; alle **2.183** in ihrem SHA256SUMS gelisteten Dateien wurden gegen das heruntergeladene ZIP geprüft, zusätzlich dessen SHA-256 gegen die Actions-Artefaktmetadaten. Python 3.12.3, Git 2.56.0, Linux 7.0.0-1017-azure, x86_64, glibc 2.39; Runner ubuntu-24.04, Image 20261025.353.1. Keine OpenAleph-Abhängigkeiten wurden installiert, keine neuen Suchdienste oder Container gestartet.

Die Dokumente enthalten commitfeste Codeverweise mit Zeilen und Funktionsnamen. Der kompakte [Quellenindex](evidence/source-manifest.json) erhält Prüfsummen der zitierten Dateien, Versionen und Runs ohne fremden Quellcode. [verified-findings.json](evidence/verified-findings.json) erhält aus gespeicherten Experimentberichten extrahierte Zahlen und deren Evidenzstatus. Diese Sicherungen ersetzen bei einem vollständigen Experiment-Replay nicht die großen Eingabeartefakte.

## 2. Gepinnte externe Quellen

Die endgültige [sources.lock.json](sources.lock.json) bindet alle Repository-Stände. Versionen sind Angaben des jeweiligen pyproject.toml, keine Behauptung einer erfolgreich aufgelösten gemeinsamen Installation.

| Repository | Vollständiger Commit | Version / Rolle | Lizenz am Stand |
| --- | --- | --- | --- |
| [openaleph/openaleph](https://github.com/openaleph/openaleph/tree/d54c593a4a74cde7976c9475db8e40bf350787f2) | d54c593a4a74cde7976c9475db8e40bf350787f2 | aleph 5.3.3-rc4; App, Collection-Rechte, Archivlinks, Xref | MIT, LICENSE.txt |
| [openaleph/openaleph-search](https://github.com/openaleph/openaleph-search/tree/69d621d466d05cbe136a41be815f768b7775ea70) | 69d621d466d05cbe136a41be815f768b7775ea70 | 5.3.3; Index/Query/Mapping | AGPLv3+, LICENSE + Projektmetadaten |
| [openaleph/ingest-file](https://github.com/openaleph/ingest-file/tree/a185c345f7be8dd3f56677ccb2d21479d1dcaf05) | a185c345f7be8dd3f56677ccb2d21479d1dcaf05 | ingestors 5.4.0-rc3; Extraktion | AGPL-3.0 laut Projektmetadaten; konkrete Or-later-Auswahl vor Übernahme klären |
| [opensanctions/followthemoney](https://github.com/opensanctions/followthemoney/tree/995b809965cf50377e072bce9972e561f1963bb4) | 995b809965cf50377e072bce9972e561f1963bb4 | 4.11.1; aktueller Repository-Pfad, Modell/Schemata | MIT, LICENSE |
| [alephdata/followthemoney](https://github.com/alephdata/followthemoney/tree/c70a89ffa59ea785956f6095643310da3735b7fb) | c70a89ffa59ea785956f6095643310da3735b7fb | 3.8.4; historische Vergleichsquelle | MIT, LICENSE |
| [dataresearchcenter/ftmq](https://github.com/dataresearchcenter/ftmq/tree/768a1e10e11cb235b961a0bb2595ae7871303172) | 768a1e10e11cb235b961a0bb2595ae7871303172 | 5.3.1; Entity-/Fragmentzugriff | AGPLv3+ |
| [openaleph/ftm-lakehouse](https://github.com/openaleph/ftm-lakehouse/tree/78e89a231ead8c6c8c94112279d0a0c4c3ef8d3e) | 78e89a231ead8c6c8c94112279d0a0c4c3ef8d3e | 0.10.0; Speicher-/Archivabstraktionen | AGPLv3+ |
| [opensanctions/rigour](https://github.com/opensanctions/rigour/tree/e1f44690e7204aa3b221707d92cbc5763db6b889) | e1f44690e7204aa3b221707d92cbc5763db6b889 | 2.6.1; Namen/Normalisierung | MIT, LICENSE; Datenressourcen gesondert prüfen |
| [openaleph/openaleph.org](https://github.com/openaleph/openaleph.org/tree/88bf2ec3cf4a2254b912deef26362c9e617a8a28) | 88bf2ec3cf4a2254b912deef26362c9e617a8a28 | Dokumentationswebsite | keine Root-LICENSE im gesammelten Stand gefunden; keine Freigabe zur Übernahme abgeleitet |

Die offizielle Dokumentationsseite https://openaleph.org/docs/ wurde zusätzlich als HTML abgerufen: 41.726 Bytes, SHA-256 **1c3f2d2e4a62d026715c35b58cf20076a47eb8747372db657d5506ff0d1fddba**. Verlinkte Modulhandbücher stammen überwiegend aus den jeweiligen docs/-Verzeichnissen; der Website-Commit ist keine Garantie, dass der gesamte damals ausgelieferte Webauftritt exakt diesen Build repräsentierte. Codebelege haben Vorrang vor Marketing-/Dokumentationsaussagen.

### Versions- und Abhängigkeitsgrenzen

App, Search und Ingest verlangen FollowTheMoney **>=4.11.2,<5**, während der aktuelle gesammelte FtM-Repository-HEAD sich als **4.11.1** bezeichnet. Das frühere alephdata-Repository 3.8.4 ist erst recht nicht die aktuelle Abhängigkeit. PyPI-Metadaten für 4.11.2 wurden zusätzlich im Runner bezogen, aber weder dessen Wheel noch ein dazugehöriger Quellcommit installiert/verifiziert. Die geprüften Schemata sind daher präzise dem 4.11.1-Commit zuzuordnen; kein vorgetäuschter 4.11.2-Laufzeitnachweis.

Search verlangt Python >=3.12,<3.15, elasticsearch >=9,<10, ftmq >=5.3.1,<6, rigour >=2.6.1,<3; die App zusätzlich ftm-lakehouse[postgres] >=0.10,<0.11 und nomenklatura >=4.17.5,<5. App-/Ingest-Metadaten enthalten unversionierte Git-Abhängigkeiten für openaleph-search, openaleph-procrastinate und followthemoney-compare. Das Search-Dockerfile verwendet Elasticsearch **9.5.5**, analysis-icu und eine aus Rigour/main geladene Synonymdatei. Dieser bewegliche Build-Input ist ohne Inhaltsdigest nicht reproduzierbar. [pyproject.toml:L13](https://github.com/openaleph/openaleph/blob/d54c593a4a74cde7976c9475db8e40bf350787f2/pyproject.toml#L13), [pyproject.toml:L22](https://github.com/openaleph/openaleph-search/blob/69d621d466d05cbe136a41be815f768b7775ea70/pyproject.toml#L22), [pyproject.toml:L13](https://github.com/openaleph/ingest-file/blob/a185c345f7be8dd3f56677ccb2d21479d1dcaf05/pyproject.toml#L13), [Dockerfile:L1](https://github.com/openaleph/openaleph-search/blob/69d621d466d05cbe136a41be815f768b7775ea70/Dockerfile#L1).

Die tatsächliche Auflösung sämtlicher transitiver Abhängigkeiten, nativen Konverter, OCR-Sprachdaten, Modelle und Images wurde nicht bestimmt. Insbesondere ftm-analyze, openaleph-procrastinate, followthemoney-compare, Nomenklatura sowie native LibreOffice-/Tesseract-/MuPDF-Abhängigkeiten sind **keine vollständig auditierten Komponenten dieser Studie**. Dokumentierte NER-/Worker-Fähigkeiten werden nicht als selbst geprüfte Retrievalverbesserung ausgegeben. ftmq-Extras wie tantivy/search, duckdb und lake sind deklarierte optionale Backends; daraus folgt kein Tantivy-Retrieval im untersuchten Elasticsearch-Suchpfad.

## 3. Actions-Runs und dauerhafte Sicherung

| Run | Quellstand des Collectors | Artefakt / Größe | Ergebnis |
| --- | --- | --- | --- |
| [41393796225](https://github.com/many4one/open-intelligence/actions/runs/41393796225) | ef14f364c9091b02fd59f69fc26eddfe127cf5ae | 13118840207; 1.687.958 B | Erstsammlung; ZIP verifiziert. 28 versteckte Dateien aus dem Manifest wurden vom Uploader nicht mitgeliefert; deshalb kein vollständiger Dateihash-Nachweis dieses Runs |
| [41394152093](https://github.com/many4one/open-intelligence/actions/runs/41394152093) | ab78a9b912ecc127367f35fd456c0930bc6bd860 | 13118552418; 3.742.892 B | 2.018 Dateihashes verifiziert. Falscher zusätzlicher Lakehouse-Repository-Pfad im Manifest als Fehler erhalten; korrigiert im Folgelauf |
| [41394312796](https://github.com/many4one/open-intelligence/actions/runs/41394312796) | bbc08dc35727a9d3857c5f2994f7beca574cf8f3 | 13117939391; 4.150.216 B | Maßgebliche Quellensammlung, 9 Repositories, 2.183 Dateihashes verifiziert; keine gemeldeten Quellenfehler |
| [41411186654](https://github.com/many4one/open-intelligence/actions/runs/41411186654) | 637c4936893ea3a7bca745e41fd417cc503f4057 | 13125383027; 4.150.217 B | Replay mit verpflichtenden SHA-Pins auch für Engine-Lizenzen; 2.183/2.183 Hashes verifiziert, alle Repository-Dateien und Dokumentationsbytes identisch zur maßgeblichen Sammlung |

ZIP-SHA-256 in derselben Reihenfolge:

~~~text
88364a9dfc0d2981b99ffcc126d7d9470660033cc48c76fe523c1d2cb5f2691b
00dffc629cc91a2ffe51bea41da610f62c0981e6eefa2bf480485cee80567563
e6cb6eb1b2745c562095a6a2e9845c7e7cdb9d84234e126df4bdca0f3f8089b3
2472ad77f6480aedacd44b4c8e43c8200d4684334ec668fe1da288e3a9753d68
~~~

Finaler Abrufbeginn: 2026-11-02T05:29:32.522255+00:00. Finale Artefakterstellung 05:29:50 UTC, Ablauf laut Actions-Metadaten **2026-12-02T05:29:47Z**. Der vollständig gepinnte Replay begann 08:11:13 UTC, sein Artefakt läuft am **2026-12-02T08:11:26Z** ab. Die ersten beiden Artefakte laufen ebenfalls am 2. Dezember aus. Sämtliche fachlichen Codebelege verwenden die finale Sammlung oder unveränderte darin enthaltene Stände.

Der Workflow wurde einmal bei Eröffnung dieses Draft-PRs gebootstrapped zweimal gezielt um fehlende Quellen ergänzt und einmal mit verpflichtender vollständiger Lockdatei wiederholt. Im endgültigen PR-Stand verbleibt ausschließlich **workflow_dispatch**, kein regelmäßiger oder produktiver Trigger. Die bekannten Runs können bis zur Verfügbarkeit manuell erneut gestartet werden; ein neuer workflow_dispatch setzt voraus, dass GitHub den Workflow auf dem Default-Branch registriert hat. Dieser Auftrag merged ihn ausdrücklich nicht. Die endgültige Lockdatei pinnt auch die beiden nur lizenzseitig untersuchten Engine-Repositories. Ein Replay benötigt weiterhin erreichbare GitHub-/PyPI-/Dokumentationsendpunkte; Website und PyPI-Metadaten können sich ändern und werden erneut gehasht.

Die bestehende Repository-CI [41411193644](https://github.com/many4one/open-intelligence/actions/runs/41411193644) am Dokumentations-/Collector-Commit 637c4936893ea3a7bca745e41fd417cc503f4057 bestand: 688 Tests, 16 übersprungen, Smoke-Tests, Paketbau und installierte Wheel-/Source-Distribution-Prüfung erfolgreich. Lokal wurden JSON/Skript-Syntax sowie 149 commitfeste Codeverweise auf vorhandene Pfade und gültige Zeilen geprüft. Der Abschlussstand entfernt lediglich die automatischen Collector-Trigger und ergänzt Nachweise; seine CI wird zusätzlich im PR verlinkt.

## 4. Eigene Experimentquellen und Beweiskraft

| Quelle | Commit / dauerhafter Bezug | Prüfung in dieser Studie |
| --- | --- | --- |
| main / #60 | 7ae36fc3e0fe274bfab45fa5ed19106dbd44aea0 | tatsächlicher Produktcode, bestehende Evaluation und Identitätsverträge |
| E1 / #68 | f369a76962be61c0b270fa8b79c7df2479fda014; Run 41293347628, Artefakt 13078017470 | Original-ZIP in Diagnosesicherung; gespeicherte Listen/Ergebnisse gelesen |
| E1-Diagnose / #69 | 85c397f0b7bc9700c619c4d435e371b8cd619a27; [Run 41302245936](https://github.com/many4one/open-intelligence/actions/runs/41302245936), Artefakt 13081683216 | ZIP 500426a2fb3d1e3325fc082bfb1d10a3bfbe71477b8dcde15bcf2cfdc2b45daf und 2/2 Resultathashes verifiziert; de-3-Audit aus JSON |
| E2 / #66 | 7c45ce9938d400d3c94a5c5911eb682d996032c3; [PR-Bericht](https://github.com/many4one/open-intelligence/pull/66) | Formel/Code und Bericht geprüft; kein separat erhaltenes e2.json gefunden; keine vollständige Ergebnisnachrechnung behauptet |
| E3 | fe987e7884617505e52adb8bf4d4d087674a4f11; [Run 41303648365](https://github.com/many4one/open-intelligence/actions/runs/41303648365), Artefakt 13081254951 | ZIP 3cc39d61405e0fca4aac0449ecee1bc1b578d8984a69fb34637a1bf2db10d6b6 und 2/2 Resultathashes verifiziert |
| E3-Dauerarchiv | [Release experiment/e3-2026-11-01](https://github.com/many4one/open-intelligence/releases/tag/experiment/e3-2026-11-01), Assets 698277767/698277768 | bereits vorhandene dauerhafte ZIP-/SHA-Sicherung, kein neuer Release durch diese Studie |
| OpenSearch-PoC / #72 | 562a1f43fc59a2d315af92576d3ace8c1aa27788 | isolierte Experimentimplementierung, kein main-Adapter |
| OpenSearch-Qualität / #73 | fb9e9515631d644e94927ed23387451562f6d75c; [Run 41329951733](https://github.com/many4one/open-intelligence/actions/runs/41329951733), Artefakt 13092004854 | 11/11 Dateien des in Git erhaltenen Ergebnismanifests verifiziert; Metriken aus comparison.json |
| E4 / #74 | f1ac5ffb3763468a2e3867a35f6bf70b24c587eb; [Run 41339730707](https://github.com/many4one/open-intelligence/actions/runs/41339730707), Artefakt 13096712661 | 11/11 Ergebnisdateien verifiziert; große retrieval.json zusätzlich über ZIP 8228581a20da6bc3f65d36442649a3437d3ccb4f132dd314d045e3ff3f51f015 bezogen |
| E5a/V2-Archiv / #77 | 89b3d49847312bd4a8aed497229570516a0489af | Archivnotiz gelesen; technische Abbrüche, kein vollständiger Goldvergleich; hier keine erneute Vollprüfung aller HTTP-Belege |

E4 unterscheidet Methodencommit 2f64f06c48d475f8c563a9d10d116d359f316742, Run-Head 46489f0b4b8a79bfaabcd962b5ed4c8022897a6d und späteren Ergebniscommit in obiger Tabelle. Diese Rollen nicht vermischen. OpenSearch-Ergebnisse liegen dauerhaft unter experiments/opensearch/results/, E4 unter experiments/e4/results/ am jeweils genannten Commit. Die zugehörigen temporären Artefakte können vorher ablaufen; die Studie übernimmt nur kompakte Evidenz, keine vollständigen Korpus-/Modellbestände.

Die Zahlen wurden aus gespeicherten maschinenlesbaren Ergebnissen geprüft und ihre Hashbindungen kontrolliert, **nicht durch erneuten Such-/Inferenzlauf bestätigt**. Gleiche Hashes belegen unveränderte Artefakte, nicht automatisch die fachliche Richtigkeit eines Auswerters. E1/E3-Stufenlogik und bestehende Goldfunktionen wurden deshalb auch im Code gelesen. Keine Ergebnisse für fehlende Korpusteile, @200 oder ARM64 werden ergänzt oder geschätzt.

## 5. Lizenznachweise der tatsächlich relevanten Komponenten

Root-Lizenzdateien und Paketmetadaten wurden getrennt gelesen. MIT im App-Repository sagt nichts über die Lizenz aller importierten Bibliotheken. Die eigene [LICENSE](../../../LICENSE) ist **Apache-2.0**, nicht MIT.

| Komponente / Rolle | Beleg und Ergebnis | Folgerung für unseren Vorschlag |
| --- | --- | --- |
| OpenAleph-App | [LICENSE.txt:L1](https://github.com/openaleph/openaleph/blob/d54c593a4a74cde7976c9475db8e40bf350787f2/LICENSE.txt#L1); MIT | Konzeptübernahme unkomplizierter als Gesamtstack; Notices bei tatsächlicher Codeübernahme erhalten |
| openaleph-search | [LICENSE:L1](https://github.com/openaleph/openaleph-search/blob/69d621d466d05cbe136a41be815f768b7775ea70/LICENSE#L1), [pyproject.toml:L1](https://github.com/openaleph/openaleph-search/blob/69d621d466d05cbe136a41be815f768b7775ea70/pyproject.toml#L1); AGPLv3+ | keine direkte Einbindung oder Codekopie in dieser Studie |
| ingest-file | [LICENSE:L1](https://github.com/openaleph/ingest-file/blob/a185c345f7be8dd3f56677ccb2d21479d1dcaf05/LICENSE#L1), [pyproject.toml:L1](https://github.com/openaleph/ingest-file/blob/a185c345f7be8dd3f56677ccb2d21479d1dcaf05/pyproject.toml#L1); AGPL | für Suche kein zwingender Grund, bestehende Extraktion zu ersetzen |
| FollowTheMoney | [LICENSE:L1](https://github.com/opensanctions/followthemoney/blob/995b809965cf50377e072bce9972e561f1963bb4/LICENSE#L1), [pyproject.toml:L1](https://github.com/opensanctions/followthemoney/blob/995b809965cf50377e072bce9972e561f1963bb4/pyproject.toml#L1); MIT | eigenes vorhandenes FtM-Modul prüfen, keine Modellmigration allein für den Suchmotor nötig |
| ftmq / ftm-lakehouse | [LICENSE:L1](https://github.com/dataresearchcenter/ftmq/blob/768a1e10e11cb235b961a0bb2595ae7871303172/LICENSE#L1), [Lakehouse-Lizenz](https://github.com/openaleph/ftm-lakehouse/blob/78e89a231ead8c6c8c94112279d0a0c4c3ef8d3e/LICENSE); AGPLv3+ | zusätzliche Copyleft-Abhängigkeiten bei Übernahme der aktuellen Pipeline |
| Rigour | [LICENSE:L1](https://github.com/opensanctions/rigour/blob/e1f44690e7204aa3b221707d92cbc5763db6b889/LICENSE#L1), [pyproject.toml:L1](https://github.com/opensanctions/rigour/blob/e1f44690e7204aa3b221707d92cbc5763db6b889/pyproject.toml#L1); MIT | ggf. gezielte Normalisierungsbibliothek, aber kein bewiesener de-3-Gewinn; separate Daten-/Synonymrechte beachten |
| Elasticsearch-Python-Client 9.5.0 | versionierte PyPI-Metadaten: Apache-2.0 | Clientlizenz nicht mit Serverlizenz verwechseln |
| PyMuPDF 1.26.5 | versionierte PyPI-Metadaten: AGPL 3.0 oder Artifex Commercial License | direkter Ingest-Import bringt zusätzliche Lizenzentscheidung |
| tesserocr 2.11.0 | PyPI: MIT | betrifft Wrapper; native Engine und OCR-Daten nicht dadurch mitgeprüft |
| tika 3.3.2 (Python) | PyPI: Apache-2.0 | Java-Server und Parser-Abhängigkeiten separat prüfen; Fallbackausführung nicht getestet |
| openaleph-servicelayer 1.26.0 | PyPI: MIT | deklarierte Metadaten, kein vollständiger Quell-/Transitivaudit |

Die genauen PyPI-URLs, ausgewählte Lizenzfelder, requires_dist und Hash des erhaltenen Metadatenauszugs bleiben in evidence/dependencies.json. Das ist kein Nachweis, dass genau diese Paketversionen im untersuchten OpenAleph-Deployment laufen; die Releases wurden zur Prüfung der deklarierten Mindestversionen/Clientrolle gewählt.

### Suchmotoren: konkrete Quelle statt pauschaler Produktlizenz

OpenSearch 3.9.0 wurde lizenzseitig am Commit **4ee42a94e87f66fbf1e62a9871b1b87f91e02472** geprüft: [LICENSE.txt](https://github.com/opensearch-project/OpenSearch/blob/4ee42a94e87f66fbf1e62a9871b1b87f91e02472/LICENSE.txt) enthält Apache-2.0; NOTICE wurde ebenfalls erfasst. Dies spricht für OpenSearch als ersten externen Motor unter unserer Lizenzstrategie. Image-/Plugin-Bestand und ein ggf. neu gewählter Client brauchen trotzdem einen versionsgenauen Nachweis.

Elasticsearch v9.5.5 wurde lizenzseitig am Commit **48acba663b09e70b115dd879329141506c377890** geprüft: [LICENSE.txt](https://github.com/elastic/elasticsearch/blob/48acba663b09e70b115dd879329141506c377890/LICENSE.txt) nennt für den Standard-Quellbestand eine Wahl zwischen **AGPLv3-only, SSPL v1 und Elastic License 2.0**, daneben Apache-kompatible Teile und ausschließlich ELv2-lizenzierte Teile in x-pack. Daraus darf weder „Elasticsearch ist vollständig Apache“ noch „jedes verwendete Elasticsearch-Binary ist automatisch AGPL“ abgeleitet werden. Die offizielle Distribution und aktivierten Funktionen sind gesondert zu prüfen; ELv2-/SSPL-Bedingungen können für ein gehostetes Suchangebot relevant sein. Diese Studie hat Root-LICENSE/NOTICE, nicht sämtliche Header, die vollständigen alternativen Vertragstexte oder ein Docker-Image auditiert.

## 6. Vereinbarkeit mit dem vorgesehenen Geschäftsmodell

Dies ist eine technische Lizenzrisikoanalyse, keine verbindliche Rechtsberatung. Kostenlos für NGOs und entgeltlich für Unternehmen ist nicht grundsätzlich im Widerspruch zu MIT, Apache oder AGPL: Open-Source-Lizenzen erlauben grundsätzlich auch kommerzielle Nutzung. **Entgeltfreiheit und Quelloffenlegung sind verschiedene Fragen.**

| Nutzungsart | Einschätzung / verbleibende Prüfung |
| --- | --- |
| Architekturprinzipien selbst implementieren | Hier empfohlen: Dokument-/Passageprojektionen, BM25-Felder, Adapter, getrenntes Re-Ranking. Keine AGPL-Codekopie; fremde Bezeichnungen/Codeformulierungen nicht als eigene Implementierung übernehmen |
| MIT-/Apache-Code übernehmen | Je nach konkreter Datei Notices, Lizenztexte und Apache-Anforderungen erhalten; fremde Rechte und bisherige eigene Lizenz beachten |
| AGPL-Code kopieren/ändern/einbinden | Kann Copyleft-Pflichten für das kombinierte/abgeleitete Werk auslösen. AGPL §13 betrifft bei modifizierter Version auch interagierende Netzwerknutzer. Umfang der Kombination und konkrete Nutzung vorab juristisch prüfen; nicht mit gewünschter allein eigener Offenlegungsstrategie gleichsetzen |
| Bibliothek importieren/linken | Technisch eng gekoppelt; keine sichere Ausnahme allein wegen Python, eigener Paketgrenze oder unveränderter Imports. Der MIT-Appname neutralisiert die AGPL-Abhängigkeiten nicht |
| Eigenständigen Dienst nur per API ansprechen | Tendenziell stärkere Trennung als Quellcodeintegration; keine pauschale Lizenzbefreiung. Dienständerungen, Distribution, funktionale Kopplung und Server-/Hostingbedingungen gesondert prüfen |
| Gehostete Rechercheplattform | OpenSearch reduziert diese spezifische Unsicherheit. Bei AGPL-/SSPL-/ELv2-Komponenten den konkreten Betrieb, Quellangebot und Funktionsumfang prüfen, bevor ein geschlossenes Geschäftsmodell zugesagt wird |

Bereits unter Apache-2.0 ausgelieferter eigener Code wird durch eine spätere Preis-/Lizenzstrategie nicht rückwirkend exklusiv. Für neue eigene Funktionen kann eine andere Strategie möglich sein, abhängig von Rechteinhabern und Beiträgen; fremde Copyleft-Anforderungen bleiben davon unabhängig. Eine pauschale „MIT-kompatibel“-Aussage für den gesamten OpenAleph-Stack wäre sachlich falsch.

**Empfehlung:** In dieser Studie nur Konzepte übernehmen. SQLite und bestehenden Quellen-/Zitatvertrag erhalten, OpenSearch über eine selbst geschriebene kleine Schnittstelle testen. Keine AGPL-Quellübernahme; keine Lizenzänderung durch diesen PR. Vor einem späteren tatsächlichen Import oder kommerziellen Hosting einen gezielten Versions-/Distributionsaudit durchführen, statt vorsorglich den gesamten OpenAleph-Stack zur Pflichtabhängigkeit zu machen.

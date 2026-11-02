"""Final report from saved evidence only; never a retrieval or tuning step."""
from pathlib import Path
from common import load

OUT=Path('work/e7b/output');SAVED=Path('experiments/opensearch/e7b/results')
def ratio(x):return str(x[0])+'/'+str(x[1])
def mb(x):return "unbekannt" if x is None else f'{x/1024/1024:.2f}'
def main():
    c=load(OUT/'comparison.json');a=load(OUT/'baseline.json');b=load(OUT/'experiment.json')
    phase=load(SAVED/'phase-a-metrics.json');matrix=load(SAVED/'loss-matrix.json')['spans']
    bm=load(OUT/'poppler-gold-matrix.json')['spans'];resources=load(OUT/'resources-b.json');rep=c['representation']
    context=load(OUT/'run-context.json');decision=c['decision'];nodes=resources['node_phase_snapshots']
    recovery=load(OUT/'recovery.json') if (OUT/'recovery.json').is_file() else None
    lines=['# E7b: Verlustdiagnose und kontrollierter Poppler-Retrievalvergleich','',
       '**Ergebnis:** '+('Das vorab registrierte Verbesserungskriterium ist erfüllt.' if decision['convincing_registered_improvement'] else 'Das vorab registrierte Verbesserungskriterium ist nicht erfüllt.'), '',
       'Unveränderte Suche; 201 logische Dokumente in beiden Indizes. Acht Dokumente durch die einzige registrierte Poppler-Repräsentation ersetzt, 193 Bestände unverändert rückgeprüft. Kein Produktivcode/Gold geändert, kein Merge.', '',
       '## Nachweise und Vergleichbarkeit','',
       'Methode vor erstem Goldlauf committed: `9248cb2f17b518cc00a959feef8f4342207b1f6e`. Phase-A-Ergebnisse vor Phase B committed: `cc91f3c` (Gate READY).',
       'Phase A: https://github.com/many4one/open-intelligence/actions/runs/41485593956',
       'Phase B: '+context['run_url'],
       'Fortsetzung ausschließlich gespeicherter Ergebnisse: '+(recovery['analysis_run_url'] if recovery else 'nicht nötig'),
       'E6/#73-Top50-IDs und Scores sowie bisherige Metriken exakt reproduziert; A im selben Phase-B-Lauf mit identischen Top50 und Goldmetriken @10/@20/@50 gegen die committed Phase A rückgeprüft. Vollständige Scores/Trefferbestände identisch; scoregleiche Trefferränge hinter Top50 variieren (baseline-replay-inspection.json).',
       'Downloads/Verarbeitung ausschließlich Actions. Unveränderte Release-, Hash-, Scope-, Original- und Modellprofil-Identitätsprüfungen; kein Modell geladen oder aufgerufen. Mapping/Analyzer/Query/Boosts unverändert. Vollständige DSL und effektive Indexkonfiguration in baseline-replay.json und experiment.json.', '',
       'Technische Fortsetzung ohne erneute Suche: Der erste B-Lauf stoppte vor Goldauswertung an einer zu strengen Zusatzprüfung auf identische vollständige Ranglisten. Diagnose: nur Tie-Permutationen nach Rang 50 (erste Abweichung de-1:65, de-3:221, de-4:110); G22/de-1 Rang 465 → 466, keine betroffene Cutoff-Metrik. Die registrierte Top50-/Score-Bedingung bleibt unverändert. Ursprüngliche Messdateien unter producer-*.json; die Fortsetzung verwendet dieselben gemessenen Ranglisten und hashidentisch rekonstruierte neue Chunks. Keine Änderung von Suche, Rankingregeln, Gold oder Parametern.', '',
       '## 1. An welcher Stufe gehen Goldstellen verloren?','',
       '96/96 im DIP-Original gefunden; Wortlautstufen: '+str(dict(__import__('collections').Counter(r['source']['level'] for r in matrix)))+'. L0 exakt; L1/L2/L3 ausdrücklich normalisierte vollständige Matches, keine Fragmentzählung.',
       '91/96 vollständig in einem alten Chunk, fünf über Chunkgrenzen: G23, G42, G46, G52, G60. Kein fehlender Originalwortlaut und kein fehlender OpenSearch-/FTS-Eintrag für die betroffenen Chunks nachgewiesen.',
       'Erster Verlust bei 101 Stellen-Frage-Paaren (alle Relevanzstufen, kein Recall-Nenner): '+str(phase['loss_counts_complete_set_pairs'])+'. Alle besitzen einen vollständigen lexikalischen Rang; daher kein nachgewiesener Verlust durch Nichtindexierung oder völlige lexikalische Unsichtbarkeit.',
       'Verlustmatrix: loss-matrix.json (96 IDs, 101 Paare, alle beteiligten Chunkränge, Originale, Tabellen- und Pflichtfaktzuordnung). Mehrere Gold-IDs können denselben Tabellenblock oder Chunk bezeichnen; 101 ist keine Zahl unabhängiger Retrievaleinheiten. G4/G14 teilen Dokument und Wortlaut.', '',
       '## 2. Nachgewiesenes Chunking- und Strukturproblem','',
       'Die fünf geteilten Zitate sind ein konkreter Chunkgrenzenbefund. 4.451/4.451 alte Chunks haben keine Seiten; nur 42 besitzen heading_path. Fehlende Seiten werden im unveränderten BM25 nicht abgefragt und sind deshalb allein kein bewiesener Rankinggrund.',
       'Historische Textoffsets sind syntaktisch gespeichert, aber ohne vollständigen damaligen Extraktionsexport nicht als exakte Source-Slices verifiziert; PDF-Bytebelege und Abschnittshierarchien bleiben unbekannt. Die neuen Belege verwenden benannte Unicode-Exportpositionen und echte PDF-Seiten, niemals erfundene Bytepositionen.',
       f'Vollständige Einzelchunkdarstellung A: {rep["A_single_complete"]}/96; B: {rep["B_single_complete"]}/96. B-Darstellung: {rep["B_classification"]}.',
       'Die fünf alten Chunkgrenzensplits sind jetzt vollständige Einzelchunks. Ihr Retrievalgewinn ist begrenzt: G23 (Relevanz1) erreicht de-1 Rang 15 statt 73; G42 187→245, G46 240→140, G52/de-3 251→305 und G60/de-4 404→354 bleiben hinter Rang 50. Die zusätzlichen R2-Treffer @20 stammen somit aus vorher bereits vollständigen Einzelchunkstellen; ein isolierter kausaler Chunkingeffekt ist für diese Gewinne nicht bewiesen.',
       'Primär unveränderte Layout-Slices; an jedem Seitenübergang eine allgemeine Lesereihenfolgebrücke. Nur dort streng belegte E7a-Artefakte entfernt, inklusive vollständiger Rohspannen/Beweise. Ungeklärte Ränder und Fußnoten bleiben erhalten. Seiten-/Textrückprüfung für alle neuen Chunks bestanden.', '',
       '## 3. Tatsächliche Passagenqualität','',
       'Primär vollständiger Belegsatz: alle Chunks eines vollständigen Matches müssen geliefert sein. R2 und R≥1 sind die unveränderten, tabellenaggregierten Gold-Einheiten. Legacy-lenient (ein Fragment genügte) und Einzelchunkmetrik stehen getrennt vollständig in comparison.json. Dokumentverfügbarkeit zählt hier niemals als Passage.', '',
       '| Frage | k | R2 A → B | R≥1 A → B | Pflichtfakten A → B |', '| --- | --- | --- | --- | --- |']
    for q in c['metrics']['A']:
        for k in ('10','20','50'):
            x=c['metrics']['A'][q]['complete_set'][k];y=c['metrics']['B'][q]['complete_set'][k]
            lines.append('| '+' | '.join([q,k,*[ratio(x[key])+' → '+ratio(y[key]) for key in ('recall_rel2','recall_rel1','required_facts_met')]])+' |')
    lines += ['', 'Zusätzliche vollständige Einzelpassagen werden mit derselben Bewertung geprüft:', '',
       '| Frage | k | R2 A → B | R≥1 A → B | Pflichtfakten A → B |', '| --- | --- | --- | --- | --- |']
    for q in c['metrics']['A']:
        for k in ('10','20','50'):
            x=c['metrics']['A'][q]['single_complete'][k];y=c['metrics']['B'][q]['single_complete'][k]
            lines.append('| '+' | '.join([q,k,*[ratio(x[key])+' → '+ratio(y[key]) for key in ('recall_rel2','recall_rel1','required_facts_met')]])+' |')
    lines += ['', '## 4. Pflichtfakten und entscheidende Belegstellen','',
       'Alle bestätigten Pflichtfaktgruppen und ihre einzelnen unterstützenden Goldstellen sind für beide Bedingungen und alle Cutoffs in comparison.json changes gespeichert. Tabellenzellen bleiben captiongebunden; fehlende Teilzitate zählen nicht vollständig.', '',
       '| Frage | k | neu erfüllte Pflichtfaktgruppen | verlorene Pflichtfaktgruppen | neue Gold-IDs | verlorene Gold-IDs |', '| --- | --- | --- | --- | --- | --- |']
    for q,vs in c['changes'].items():
        for k,x in vs['complete_set'].items():
            fmt=lambda gs:'; '.join(str(g['group'])+': '+','.join(g['alternatives']) for g in gs) or '—'
            lines.append('| '+' | '.join([q,k,fmt(x['gained_required_groups']),fmt(x['lost_required_groups']),','.join(x['gained_spans']) or '—',','.join(x['lost_spans']) or '—'])+' |')
    lines += ['', 'Gezielte Fälle; Ränge vollständiger Belegsatz und Einzelchunk, jeweils A → B:', '',
       '| Gold | Frage | vollständig A → B | Einzelchunk A → B | B-Erstverlust |', '| --- | --- | --- | --- | --- |']
    for r in bm:
        if r['span_id'] not in ('G13','G25','G26','G55','G58'):continue
        for q,x in r['questions'].items():
            lines.append('| '+' | '.join([r['span_id'],q,str(x['A']['strict'])+' → '+str(x['B']['strict']),str(x['A']['single_complete'])+' → '+str(x['B']['single_complete']),x['first_proven_loss_complete_set_B']])+' |')
    lines += ['', '## 5. Dokumentverfügbarkeit getrennt von Passage und verbleibende Rankingverluste','',
       'Dokumentranking ist die erste Erscheinung jedes logischen Quelldokuments in der vollständigen lexikalischen Chunkrangliste, kein zusätzlicher Suchalgorithmus. Die Kennzahl beantwortet theoretische Quellenverfügbarkeit beim Lesen des ganzen Dokuments. Pro Goldstelle dokumentiert poppler-gold-matrix.json getrennt theoretische Dokumentverfügbarkeit und tatsächlich gelieferte vollständige Belege.', '',
       '| Frage | Dokumentrecall @10 A → B | @20 A → B | @50 A → B | verschiedene Dokumente in 20 Passagen A → B |', '| --- | --- | --- | --- | --- |']
    for q,x in c['documents']['A'].items():
        y=c['documents']['B'][q]
        lines.append('| '+' | '.join([q,*[ratio(x['recall'][k])+' → '+ratio(y['recall'][k]) for k in ('10','20','50')],str(x['distinct_in_output']['20'])+' → '+str(y['distinct_in_output']['20'])])+' |')
    lines += ['', 'Erste B-Verlustpunkte (101 Paare): '+str(c['loss_counts_complete_set_B_pairs'])+'. Verbleibende hintere Ränge sind mit vollständigem Wortlaut und tatsächlicher Indexmitgliedschaft bewiesen; ob andere Rankingverfahren helfen, wurde nicht untersucht.', '',
       'Zusätzlicher B-Kandidatenverlust: G93–G102 sind zehn vollständig vorhandene Tabellenzellen derselben Tabelle T-21/915-rueckstellungen-institute (eine evaluierte Einheit). Ihre tatsächlichen Belegchunks besitzen bei de-1 keinen lexikalischen Trefferrang; A lag bereits auf Rang 2738. Dies ist kein Text- oder Indexverlust. Ob der Effekt aus Textansicht, Chunkgrenzen oder Tokenisierung der neuen Darstellung stammt, wurde nicht einzeln isoliert.', '',
       '## Ressourcen und BM25-Störgrößen','',
       '| Größe | A | B |', '| --- | --- | --- |']
    stats=lambda x:x['configuration']['stats']['_all']['primaries']['store']['size_in_bytes']
    lines += [f'| Indexchunks | {rep["A_total_lengths"]["count"]} | {rep["B_total_lengths"]["count"]} |',
       f'| Acht ersetzte Dokumente: Chunks | {rep["A_eight_lengths"]["count"]} | {rep["B_eight_lengths"]["count"]} |',
       f'| Gesamtlänge: Mittel / Median / p95 / Max Zeichen | '+ ' / '.join(str(round(rep['A_total_lengths'][key],2)) for key in ('mean','median','p95','max'))+' | '+' / '.join(str(round(rep['B_total_lengths'][key],2)) for key in ('mean','median','p95','max'))+' |',
       f'| Indexgröße inkl. Metadaten/Vektoren MiB | {mb(stats(a))} | {mb(stats(b))} |',
       f'| Import inkl. vollständiger Rückprüfung Sekunden | {a["import"]["seconds_including_validation_indexing_and_roundtrip"]:.3f} | {b["import_seconds"]:.3f} |']
    for label,start,end in [('Import','before_A_import','after_A_import'),('Suche inkl. vollständiger Diagnose','after_A_import','after_A_searches')]:
        bs,be=('before_B_import','after_B_import') if label=='Import' else ('after_B_import','after_B_searches')
        lines.append(f'| OpenSearch-Prozess CPU {label}, Sekunden | {(nodes[end]["cpu_total_ms"]-nodes[start]["cpu_total_ms"])/1000:.3f} | {(nodes[be]["cpu_total_ms"]-nodes[bs]["cpu_total_ms"])/1000:.3f} |')
    lines += ['', '| Frage | Top50 Wall / took ms A | Top50 Wall / took ms B | lexikalische Matches A → B |', '| --- | --- | --- | --- |']
    for q in a['latency']:
        x=a['latency'][q]['top50'];y=b['latency'][q]['top50']
        lines.append(f'| {q} | {x["wall_ms"]:.2f} / {x["took_ms"]} | {y["wall_ms"]:.2f} / {y["took_ms"]} | {x["total_hits"]["value"]} → {y["total_hits"]["value"]} |')
    lines += ['', f'Server-Gesamtpeak {mb(resources["server_memory_peak_bytes"])} MiB; Client-cgroup-Peak {mb(resources["client"]["cgroup_peak_bytes"])} MiB. Serverlimits 2 GiB / Heap512 MiB / 2 CPUs; Client512 MiB / 2 CPUs; ubuntu-24.04. RAM-Peaks kumulieren Start und beide Indizes, keine unabhängige Variante-B-Zurechnung.',
       'Neue Repräsentation im ursprünglichen Messlauf: '+str(round(resources['representation']['wall_seconds'],3))+' s Wall, '+str(round(resources['representation']['cpu_seconds'],3))+' s CPU. Wiederverwendete E7a-Extraktion hat hier keine erneute PDF-Extraktionszeit.',
       'OpenSearch-Heap-Snapshots (MiB, keine Peaks): '+str({key:round(value['jvm_heap_used_bytes']/1024/1024,2) for key,value in nodes.items()})+'.',
       'OpenSearch-Heap-Snapshots vor/nach beiden Importen/Suchen stehen in node-resources.json; keine behaupteten Server-RSS-Peaks. Phase A separat: Server-cgroup-Peak 1103.20 MiB in resources.json, nicht als B-Messwert übernehmen.',
       'CPU-Werte sind Differenzen zeitlich gerasterter OpenSearch-Prozesszähler einschließlich Hintergrundarbeit. Die 0,000 s bei A-Suche bedeuten unveränderten Zählerstand, keinen nachgewiesenen Nullverbrauch. A und B laufen sequenziell auf derselben Instanz; B kann von JVM-/Cache-Aufwärmung profitieren. Keine belastbare Geschwindigkeitsüberlegenheit aus diesen Einzelmessungen ableiten. Der gemessene Client-cgroup-Peak liegt nahe dem 512-MiB-Limit und umfasst beide Bedingungen.',
       'Indexbytes sind kein reiner Textvergleich: A enthält die alten unbenutzten Vektoren für alle Dokumente, B für die acht neuen Texte keine falschen/neu erzeugten Vektoren. Neue Chunkzahl, Textansicht, Überlappung und Korpusstatistik beeinflussen BM25 gemeinsam. Seitenmetadaten allein sind kein isolierter Faktor. Latenz ist je Frage ein einzelner kalter Top50-Aufruf, keine Laststudie. Interne Lucene-Scoringkandidaten unbekannt; lexikalische Treffermenge und ausgegebene Kandidaten vollständig gemessen.', '',
       '## 6. Entscheidung zur Produktivpipeline','',
       'Registrierte Gewinne bei '+', '.join(x['question']+' @'+str(x['k']) for x in decision['complete_set_gains_at10_or20'])+'. Materielle Regressionen bei '+', '.join(x['question']+' @'+str(x['k']) for x in decision['regressions'])+'. Die Verlust- und Gewinndetails einschließlich aller Einzelfakten bleiben in comparison.json.',
       ('Die Repräsentation ist ein Kandidat für weitere unabhängige Prüfung. Eine Produktivänderung ist aus drei bekannten Entwicklungsfragen nicht freigegeben.' if decision['convincing_registered_improvement'] else 'Keine Änderung der produktiven Dokumentenpipeline durch diesen Vergleich gerechtfertigt. Nachgewiesene bessere Provenienz oder Extraktionsabdeckung ersetzt keinen überzeugenden Retrievalgewinn ohne Regressionen.'),
       'Eine spätere Untersuchung sollte nur nach gesondertem Auftrag verbleibende Kandidaten-/Rankingverluste auf unabhängigen Fragen prüfen und Repräsentationseffekte sauber isolieren. Kein weiterer Versuch, kein Merge und keine Produktivintegration in E7b.', '',
       '## Dauerhafte Dateien','',
       'loss-matrix.json und Phase-A-Metriken bleiben erhalten. comparison.json enthält alle Fragen, Cutoffs, Belegbegriffe, Pflichtfaktgruppen und Änderungen; poppler-gold-matrix.json sämtliche neuen Quell-/Seitenbelege und Ränge. baseline-replay.json und experiment.json enthalten vollständige lexikalische Ranglisten, Top50, DSL, Mapping, Analyzer, Indexstatistik und Latenzen. representation.json, identity-checks-b.json, reference-sha256-b.json und resources-b.json sichern Identität/Ressourcen. release.json verankert vollständige neue Chunks und Exportabbildungen im Release; SHA256SUMS prüft alle kompakten Dateien.']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n')

if __name__=='__main__':main()

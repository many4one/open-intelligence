import sys
from pathlib import Path
from common import load,write

OUT=Path('work/e7b/output')
def phase_a():
    matrix=load(OUT/'loss-matrix.json');m=load(OUT/'phase-a-metrics.json');gate=load(OUT/'phase-a-gate.json')
    lines=['# E7b Phase A: Verlustdiagnose', '',
       'Status für Phase B: **'+gate['status']+'**. Exakte Baseline-Reproduktion: '+str(gate['baseline_reproduced'])+'.', '',
       '96 bestätigte Gold-IDs / 101 Stellen-Frage-Paare. Legacy-lenient ist separat; vollständige Belegmetriken erfordern alle Teile eines Matches.', '',
       'Darstellung: '+str(m['representation'])+'. Vollständige Einzelchunkbelege: '+str(m['full_single_chunk_spans'])+'/96. Quelle vollständig: '+str(m['source_wording_spans'])+'/96.', '',
       '| Frage | Belegbegriff | k | R2 | R≥1 | Pflichtfakten |', '| --- | --- | --- | --- | --- | --- |']
    for qid,per in m['passages'].items():
        for view,ks in per.items():
            for k,x in ks.items():lines.append('| '+' | '.join([qid,view,k,*[str(x[key][0])+'/'+str(x[key][1]) for key in ('recall_rel2','recall_rel1','required_facts_met')]])+' |')
    lines += ['', '## Erste nachgewiesene Verluste (vollständiger Belegsatz, 101 Paare)', '',str(m['loss_counts_complete_set_pairs']), '',
              '## Gezielte Diagnose', '', '| Stelle | Darstellung | Frage | lenient / strict / Einzelchunkrang | erster Verlust vollständiger Belegsatz |', '| --- | --- | --- | --- | --- |']
    for r in matrix['spans']:
        if r['span_id'] not in ('G13','G25','G26','G55','G58'):continue
        for q,x in r['questions'].items():lines.append('| '+' | '.join([r['span_id'],r['representation'],q,str(x['ranks']),x['first_proven_loss_complete_set']])+' |')
    lines += ['', 'Phase-B-Ansatz: '+gate['approach'], 'Nachweisbare vollständige Mehrchunkstellen: '+', '.join(gate['split_full_wording_spans']), '',
       'Fehlende Seiten-/Überschriftenangaben sind diagnostiziert, aber ohne Gegenvergleich nicht als kausaler BM25-Verlust behauptet. Textoffsets ohne gespeicherten vollständigen historischen Extraktionsexport sind nicht als verifizierte Source-Slices ausgewiesen.', '',
       'Vollständige lexikalische Ränge, Indexmitgliedschaften, Originalreferenzen und alle 96 Stellen in loss-matrix.json. Kein Dokumentfund oder Fragment wird als vollständige Passage gezählt. Produktivcode und Gold unverändert. Phase B noch nicht durchgeführt.']
    (OUT/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines[:12]))

if __name__=='__main__':phase_a()

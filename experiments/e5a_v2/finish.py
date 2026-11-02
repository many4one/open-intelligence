"""Write reviewable success/STOP report and hash every durable result."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path

from v2_budget import save, now

def finish(root):
 root=Path(root); root.mkdir(parents=True,exist_ok=True)
 comparison=json.loads((root/'comparison.json').read_text()) if (root/'comparison.json').exists() else None
 budget=json.loads((root/'budget.json').read_text()) if (root/'budget.json').exists() else {'attempts':[], 'totals':{'http_attempts':0,'reported_cost_usd':'0','historical_reported_cost_usd':'0.014814','total_e5a_reported_cost_usd':'0.014814','remaining_budget_usd':'1.985186'}}
 if comparison:
  status={'status':'COMPLETED','method':'E5a-V2','decision':comparison['decision'],'gold_comparisons':1,'finished_at_utc':now()}
 else:
  p=root/'terminal-status.json'
  status=json.loads(p.read_text()) if p.exists() else {'status':'STOP','method':'E5a-V2','reason':'Actions step failed before a complete comparison; inspect technical/restore/ranking/evaluation logs. No restart authorized by this result.','gold_comparisons':0,'finished_at_utc':now()}
  if (root/'evaluation-started.json').exists():
   status['gold_comparisons_started']=1
 save(root/'terminal-status.json',status)
 t=budget['totals']
 lines=['# E5a-V2 Ergebnis', '',f"Status: **{status['status']}**. Entscheidung: **{status.get('decision','technischer No-Go; Qualität nicht gemessen')}**.", '',
        'Eigene Methode auf PR #75; fünf Kandidaten je Batch, unveränderte E1-B-Union, Skala und RRF-Tie-Breaks. Ausschließlich `gpt-5.4-mini-2026-03-17`, Temperatur 0, JSON, maximal 4096 Outputtokens. Keine neue Modellprobe.', '']
 if comparison:
  lines+=['| Frage | R2-Recall@20 Baseline → V2 | Pflichtfakten@20 Baseline → V2 | Relevanz ≥1 @20 Baseline → V2 |','| --- | --- | --- | --- |']
  def fmt(pair):return f'{pair[0]}/{pair[1]}'
  for q,m in comparison['metrics'].items():
   lines+=['| '+q+' | '+' | '.join(fmt(m['baseline'][k])+' → '+fmt(m['e5a_v2'][k]) for k in ('recall_rel2','required_facts_met','recall_rel1'))+' |']
  lines+=['','## Neue und verlorene relevante Fundstellen','']
  for q,d in comparison['changes_at20'].items():
   lines += [f"- {q}: neu: {', '.join(d['gained']) or 'keine'}; verloren: {', '.join(d['lost']) or 'keine'}."]
  lines+=['','Fundstellen, originale Dokument-/Span-IDs, Goldrelevanz und Ränge beider Verfahren: `comparison.json`. Vollständige Modellbewertungen: `ratings.json`; alle Ränge und exakt 20 finale Chunks je Frage: `rankings.json`.', '',
          '## Zitatfehler','', '| Frage | Ungültige Zitate / hohe Rohbewertungen | Anteil an allen Bewertungen |','| --- | --- | --- |']
  ratings=json.loads((root/'ratings.json').read_text())
  for q,rs in ratings.items():
   high=sum(r['relevance']>=2 for r in rs);bad=len(comparison['invalid_high_ratings'][q]);total=len(rs)
   lines+=[f'| {q} | {bad}/{high} ({bad/high:.2%}) | {bad}/{total} ({bad/total:.2%}) |' if high else f'| {q} | 0/0 (nicht definiert) | 0/{total} (0%) |']
  lines+=['','Ungültige Level-2/3-Zitate sind nur mit effektiver Relevanz 1 im Ranking enthalten. Exaktes Zitat bestätigt nur Textvorkommen; semantische Stützung und Wahrheit sind damit nicht separat validiert.', '',
          '## Entscheidung und nächster Schritt','',
          'Alle vorab festgelegten Erfolgskriterien erfüllt. Go für weitere Forschung; keine Produktionsfreigabe. Ein separat registriertes E5b zur semantischen Query-Reformulierung ist als nächster Vergleich gerechtfertigt.' if comparison['decision']=='GO' else 'Die vorab festgelegten Erfolgskriterien sind nicht vollständig erfüllt. No-Go für die Übernahme dieses Verfahrens. E5b ist durch dieses Ergebnis nicht als Verbesserung belegt; allenfalls eine separat zu registrierende Forschungsfrage. Kein E5b in diesem Auftrag.', '',
          'Genau ein vollständiger Goldvergleich. Baseline byte-/identitätsgetreu gegen gespeicherte E1-B-RRF-Artefakte reproduziert. Ratings, Zitatprüfungen, HTTP-Belege und vollständige Ranglisten wurden vor Laden der Goldlabels gehasht (`ranking-freeze.json`).']
 else:
  lines+=['## Technischer Abbruch','',status.get('reason','Kein vollständiger Vergleich'),'',
          'Keine Qualitätsaussage aus Teilranglisten, keine fehlenden Scores ergänzt. Neue/verlorene Goldfundstellen und Baseline-vs.-V2-Metriken nicht vollständig gemessen. Kein Go für das Verfahren und kein begründetes E5b aus diesem Abbruch.']
 repairs=len(list((root/'repairs').glob('*.json')))
 latency=0.0
 for a in budget['attempts']:
  p=root/a['evidence']
  if p.exists():
   e=json.loads(p.read_text())
   if e.get('ended_at_utc'): latency+=(datetime.fromisoformat(e['ended_at_utc'])-datetime.fromisoformat(e['started_at_utc'])).total_seconds()
 context=json.loads((root/'ranking-context.json').read_text()) if (root/'ranking-context.json').exists() else {}
 stats={'http_latency_seconds':latency,'ranking_wall_seconds':context.get('wall_seconds'),'repairs':repairs,'totals':t}
 save(root/'accounting-summary.json',stats)
 lines+=['','## Kosten und Laufzeit','',f"- V2: {t['reported_cost_usd']} USD; historisches E5a: 0,014814 USD; zusammen: {t['total_e5a_reported_cost_usd']} USD.",
         f"- Ungeklärte konservative Reserven: {t.get('unresolved_reservations_usd','0')} USD; Restbudget: {t['remaining_budget_usd']} USD.",
         f"- V2-Inferenz-HTTP-Versuche: {t['http_attempts']}/90; Nachforderungen: {repairs}; Modell-HTTP-Latenz gesamt: {latency:.3f} Sekunden.",
         f"- V2-Inputtokens: {t.get('prompt_tokens',0)}, darin Cache: {t.get('cached_input_tokens',0)}; Outputtokens: {t.get('completion_tokens',0)}; Summe: {t.get('prompt_tokens',0)+t.get('completion_tokens',0)}.",
         f"- Ranking-Wallzeit: {context.get('wall_seconds','nicht vollständig abgeschlossen')} Sekunden; Zeitpunkte jedes HTTP-Versuchs in `http/`.",
         '- Kosten aus API-Usage zum geprüften Tarif 0,75 / 0,075 Cache / 4,50 USD pro Million Tokens; keine Providerrechnung.', '',
         'Alle automatisierten Tests mocken Modell/HTTP. Drei bekannte Entwicklungsfragen sind kein unabhängiger allgemeiner Qualitätsnachweis. Original-SHA-256 und Chunk-IDs bleiben in Baseline/Rankings erhalten. Keine Produktionsintegration, kein Merge und keine OpenAleph-Analyse. Temporäre Eingaben werden im Actions-Cleanup gelöscht.', '']
 (root/'RESULTS.md').write_text('\n'.join(lines))
 paths=sorted(p for p in root.rglob('*') if p.is_file() and p.name!='SHA256SUMS')
 (root/'SHA256SUMS').write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p.relative_to(root))+'\n' for p in paths))
 print('\n'.join(lines))

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('root',type=Path);finish(p.parse_args().root)

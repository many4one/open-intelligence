"""Render the single registered comparison without changing retrieval."""
from common import OUT, load, sha, write
from pathlib import Path
import os

def fraction(x):
    return str(x[0])+'/'+str(x[1])

def main():
    c = load(OUT/'comparison.json'); loss = load(OUT/'loss-matrix.json'); context = load(OUT/'run-context.json')
    lines = ['# E8a – dokumentinterne Belegsuche', '',
        '**'+c['decision']['result']+' für diese A1-Variante.** Relevanz-2-Differenz @20: '+str(c['decision']['R2_at20_gain'])+'.', '',
        'A0 und A1 durchsuchen ausschließlich dieselben acht bekannten Original-PDFs (61 PDF-Seiten). Dokumentauswahl wird vorausgesetzt. '
        'Ein vollständiger ausgegebener Treffer enthält höchstens 3.000 Zeichen; Top20 ist die Hauptmessung, Top50 die Diagnose. '
        'Dokumentverfügbarkeit und Teilpassagen werden nicht als vollständiger Beleg gezählt.', '',
        '## Registrierte Entscheidung', '', '| Kriterium | Erfüllt |','|---|---|']
    lines += ['| '+key+' | '+('ja' if value else 'nein')+' |' for key,value in c['decision']['checks'].items()]
    lines += ['', '## Metriken', '',
        'R2/R≥1 und Pflichtfakten verwenden unverändert `evaluate_gold.question_metrics`. '
        'Tabellenzellen werden dort als gemeinsame Einheit aggregiert. Die zusätzliche Spalte „Tabellen vollständig“ '
        'verlangt dagegen sämtliche relevanten Goldzellen einer Tabelle. Gemeinsame Zellen und Mehrfachzuordnungen zählen nicht als unabhängige Einheiten.', '',
        '| Frage | Verfahren | k | R2 vollständig | R≥1 vollständig | Pflichtgruppen | Tabellen vollständig | Lokalisierung korrekt | Belegte Dokumente |',
        '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for qid in ('de-1','de-3','de-4'):
        for m in ('A0','A1'):
            for k in ('10','20','50'):
                r = c['metrics'][m][qid][k]
                lines.append('| '+ ' | '.join([qid,m,k,fraction(r['recall_rel2']),fraction(r['recall_rel1']),fraction(r['required_facts_met']),
                    fraction(r['complete_tables']) if 'complete_tables' in r else '–',
                    fraction(r['correct_localization_passages']) if 'correct_localization_passages' in r else '–',
                    str(r.get('evidenced_document_count','–'))])+' |')
    total0 = sum(c['metrics']['A0'][q]['20']['required_facts_met'][0] for q in c['metrics']['A0'])
    total1 = sum(c['metrics']['A1'][q]['20']['required_facts_met'][0] for q in c['metrics']['A1'])
    denom = sum(c['metrics']['A0'][q]['20']['required_facts_met'][1] for q in c['metrics']['A0'])
    lines += ['', '## Antworten auf die Forschungsfragen', '',
        '1. Bei bekannter Dokumentauswahl beträgt der A1-Gewinn an vollständigen R2-Einheiten @20 '+str(c['decision']['R2_at20_gain'])+
        '. Das registrierte Gesamtergebnis lautet '+c['decision']['result']+'. Ein Vergleich mit unbekannter Dokumentauswahl wurde hier nicht durchgeführt.',
        '2. Vollständige Pflichtfaktgruppen @20 über die drei Fragen: A0 '+str(total0)+'/'+str(denom)+', A1 '+str(total1)+'/'+str(denom)+'. '
        'Das sind Frage-Gruppen, keine voneinander unabhängigen Einzelzellen.',
        '3. Jede fehlende relevante Stelle, ihr tatsächlich ausgegebener Rang, Kandidatenstatus und erster nachgewiesener Verlustpunkt stehen unten und in `loss-matrix.json`.',
        '4. Alle acht PDFs sind verfügbar und gehasht. Die verbleibenden Verluste entstehen in Kandidatenbildung, Bereichsauswahl, lexikalischer Suche, '
        'Duplikatunterdrückung, Ranking oder Ausgabe innerhalb dieses Bestands. Der früheste beobachtete Verlustpunkt ist keine isolierte Kausalanalyse einzelner Parameter.',
        ('5. Ein Übergang zu E8b ist als gesondert zu registrierender Machbarkeitstest fachlich vertretbar. E8a erteilt keine allgemeine Qualitätsfreigabe.'
          if c['decision']['result']=='GO' else
         '5. Kein Übergang zu E8b auf Grundlage dieser A1-Variante empfohlen: Das vorab definierte dokumentinterne Erfolgskriterium ist nicht erfüllt.'), '',
        '## Fehlende relevante Belege @20', '']
    for m in ('A0','A1'):
        for qid,missing in c['missing_at20'][m].items():
            lines += ['### '+m+' / '+qid, '']
            lines += ['- '+r['span_id']+' ('+r['doc_id']+', '+str(r['fact_id'])+'): '+r['first_proven_loss_at20']+
                '; erster vollständiger Rang '+str(r['first_complete_rank'])+'.' for r in missing]
            if not missing: lines.append('Keine fehlenden relevanten Goldstellen @20.')
            lines.append('')
    lines += ['## Verlustpunkte', '', '```json', __import__('json').dumps(loss['first_loss_counts'],ensure_ascii=False,indent=2), '```', '',
        'Vollständiger Wortlaut, PDF-Seiten und Exportlokatoren bleiben in den zwölf Top20-/Top50-Dateien erhalten. '
        'Die vollständigen Kandidaten, unterdrückten Überlappungen, Bereichsränge und die Diagnoseranglisten werden zusätzlich dauerhaft im Release aufbewahrt.', '',
        '## Ressourcen und Reproduktion', '',
        'Einzelmessung auf einem Actions-Runner. Keine behaupteten Performancevorteile. Importdauer und Indexgröße stehen pro Index, '
        'Abfragelatenzen pro Frage in `resources-search.json` und `search-diagnostics.json`. A1 benötigt Bereichs- und Passagenindex. '
        'CPU und RAM-Spitzen werden kumulativ angegeben; isolierte RAM-Spitzen pro Verfahren sind unbekannt.', '',
        '```json',__import__('json').dumps(load(OUT/'resources-summary.json'),ensure_ascii=False,indent=2),'```','',
        'Run: '+context['run_url'], 'Methoden-Freeze: `'+context['method_commit']+'`.',
        'Suchcommit: `'+context['commit']+'`. Die Registrierung und alle Eingabe-/Ausgabe-SHA-256 sind im Branch und im Release dokumentiert.', '',
        'Reproduktion ausschließlich in Actions: Releaseassets herunterladen, `prepare.py`, isoliertes Compose, `search.py`, '
        '`evaluate.py`, `report.py`, `publish.py`. Der Suchlauf-Lock verhindert einen zweiten registrierten A1-Lauf. '
        'Eine spätere technische Auswertungsreparatur muss gespeicherte Treffer wiederverwenden.', '',
        '## Historischer Kontext und Grenzen', '',
        'E7b verwendete 201 Dokumente und ist keine vergleichbare Kontrollgruppe. Die historischen Zahlen werden unverändert '
        'in `historical-e7b.json` archiviert; ausschließlich A0 ist die E8a-Kontrolle. '
        'Eine vollständige Repräsentation aller Goldstellen garantiert keine vollständige ausgegebene Evidenz. '
        'A1-Regeln wurden vor der Goldauswertung festgeschrieben und nach ihr nicht angepasst. '
        'Abschnittsgrenzen sind konservative Texthypothesen; unsichere Abschnitte werden nicht erfunden. '
        'Die manuelle semantische Prüfung der gesicherten Passagen ist noch offen; Text-/Lokatorprüfung ist davon getrennt. '
        'Keine unabhängige Tatsachenbestätigung, Produktivintegration, Folgevariante oder Merge.', '',
        'Quellen: Deutscher Bundestag/Bundesrat – DIP, BT-Drucksachen '+', '.join(d['doc_id'] for d in load(OUT/'inputs.json')['documents'])+'. '
        'Poppler-Texte sind maschinelle Ableitungen; Original-PDFs bleiben unverändert.', '']
    (OUT/'RESULTS.md').write_text('\n'.join(lines))

if __name__ == '__main__':
    main()

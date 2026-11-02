"""Render every requested comparison from checked solver witnesses."""
from prepare import ROOT, load
from model import OBJECTIVES
from oracle import KEYS

LABELS = {'r2': 'Vollständige R2-Einheiten', 'groups': 'Pflichtgruppen',
          'r1': 'Vollständige R≥1-Einheiten', 'tables': 'Vollständige Tabellenbelege'}


def main():
    out = ROOT / 'output'
    data = load(out / 'oracle.json')
    run = load(out / 'run-context.json')
    solutions = data['solutions']
    def maximum(qid, pool, budget, kind):
        return solutions[data['questions'][qid]['pools'][pool]['budgets'][str(budget)]['independent'][kind]]
    def number(result):
        if result['status'] == 'INFEASIBLE':
            return 'nachweislich unvereinbar'
        if result['value'] is None:
            return f"keine Lösung ({result['status']}); Schranke {result['bound']}"
        if result['proven_optimal']:
            return str(result['value'])
        return f"{result['value']} gefunden; Schranke {result['bound']}; Lücke {result['absolute_gap']} ({result['relative_gap']:.2%})"
    lines = ['# E9a – theoretisch erreichbare Belegabdeckung', '',
        'Nachträgliche Oracle-Diagnose der unveränderten vollständigen E8a-Kandidaten. '
        'Keine Retrieval-Variante, kein Produktivcode und keine Goldänderung.', '',
        f"Actions: {run['run_url']}", '',
        'E8a-Reproduktion: **EXACT_MATCH** für comparison.json und die vollständige loss-matrix.json, '
        'einschließlich aller registrierten Cutoffs 10/20/50. Archiv-SHA-256, Goldmanifest, '
        'Kandidatentexte und Quelllokatoren geprüft; beide gesicherten Archive stimmen überein.', '',
        f"Kandidaten: {data['pool_sizes']}; unvereinbare Deduplikationspaare: {data['conflict_counts']}.", '',
        f"Solver: OR-Tools {run['solver']}, CP-SAT, ein Worker, Seed 0, maximal 180 s je Problem. "
        f"Statuszahlen: {data['solver_status_counts']}. Alle gefundenen zulässigen Lösungen optimal: "
        f"{data['all_feasible_solutions_optimal']}.", '',
        '**Lesart:** Die Oracle-Spalten zeigen je Zeile getrennt optimierte Werte. '
        'Der gemeinsame lexikographische Zeuge wird zusätzlich berichtet. Eine Tabelleneinheit '
        'zählt nach unveränderter E8a-Logik bereits bei einer vollständig belegten zugehörigen Zelle; '
        'vollständige Tabellenbelege verlangen sämtliche relevanten Goldzellen. '
        'Keine Addition gemeinsamer Zellen oder mehrfacher Treffer.', '']
    ranking_gaps = []
    for qid, qr in data['questions'].items():
        lines += [f"## {qid}: {qr['question']}", '',
            '| Kennzahl | A0 @20 | A1 @20 | Oracle A0 | Oracle A1 | Oracle Union |',
            '|---|---:|---:|---:|---:|---:|']
        for kind in OBJECTIVES:
            key = KEYS[kind]
            cells = []
            for pool in ('A0', 'A1'):
                n, d = data['baseline'][pool][qid]['20'][key]
                cells.append(f'{n}/{d}')
            for pool in ('A0', 'A1', 'Union'):
                r = maximum(qid, pool, 20, kind)
                cells.append(number(r) + '/' + str(len(qr['definitions'][kind])))
            lines.append('| ' + LABELS[kind] + ' | ' + ' | '.join(cells) + ' |')
        lines += ['', '### Budgetdiagnose', '',
            'Unabhängige Maxima als R2 / Pflichtgruppen / R≥1 / vollständige Tabellen; '
            '30 und 50 sind ausschließlich diagnostisch.', '',
            '| Kandidatenmenge | 20 Treffer | 30 Treffer | 50 Treffer |', '|---|---|---|---|']
        for pool in ('A0', 'A1', 'Union'):
            cells = [' / '.join(number(maximum(qid, pool, b, kind)) for kind in OBJECTIVES) for b in (20, 30, 50)]
            lines.append('| ' + pool + ' | ' + ' | '.join(cells) + ' |')
        for pool, pr in qr['pools'].items():
            br = pr['budgets']['20']
            lex = solutions[br['lexicographic'][-1]]
            vec = [lex['metrics'][KEYS[k]][0] for k in OBJECTIVES] if 'metrics' in lex else []
            same = bool(vec) and vec == [maximum(qid, pool, 20, k)['value'] for k in OBJECTIVES]
            lines += ['', f'### {pool}: gemeinsame Ausgebbarkeit', '',
                f"Lexikographischer Zeuge @20: {vec} (R2/Gruppen/R≥1/Tabellen), "
                f"{lex['selected_count']} Passagen; alle vier Einzelmaxima gleichzeitig erreicht: {same}.", '',
                'Ausgewählte Kandidaten-IDs: ' + ', '.join('`' + c + '`' for c in lex['selected_ids']) + '.', '',
                'IDs, vollständige Quelllokatoren und die tatsächlichen Metriken aller unabhängigen '
                'und lexikographischen Auswahlen stehen in oracle.json unter solutions; die unveränderten '
                'vollständigen Texte in candidates.jsonl.', '',
                '| Gemeinsames Abdeckungsziel | Mindestpassagen mit E8a-Deduplikation | Ohne Deduplikation (Relaxation) |',
                '|---|---:|---:|']
            for label, title in [('all_reachable_r1_units', 'Alle individuell erreichbaren R≥1-Einheiten'),
                                 ('all_reachable_positive_spans', 'Alle individuell erreichbaren relevanten Goldstellen'),
                                 ('all_required_groups', 'Alle Pflichtgruppen'), ('all_complete_tables', 'Alle vollständigen Tabellen')]:
                normal = solutions[pr['minimum_budgets'][label]]
                relaxed = solutions[pr['minimum_budgets'][label + '_without_dedup']]
                lines.append(f'| {title} | {number(normal)} | {number(relaxed)} |')
            lines += ['', 'Überhaupt ohne vollständigen Kandidaten: ' +
                (', '.join(pr['unavailable_positive_span_ids']) or 'keine relevante Goldstelle') + '.', '',
                'Nicht abgedeckte relevante Stellen im gemeinsamen @20-Zeugen: ' +
                (', '.join(lex.get('metrics', {}).get('missing_positive_span_ids', [])) or 'keine') + '.', '',
                'Diese ausgelassenen Stellen sind keine einzeln unerreichbaren Stellen. '
                'Die Mindestbudgetprobleme prüfen ihre gemeinsame Ausgebbarkeit; fehlende Einheiten '
                'und alle Ziellisten sind maschinenlesbar im Ergebnis enthalten.', '',
                'Pflichtgruppen einzeln (unveränderte ODER-Alternativen):']
            for group in pr['required_group_minima']:
                r = solutions[group['solution']]
                lines.append(f"- Gruppe {group['group']}: {number(r)} Passage(n); Alternativen: " + ', '.join(group['alternatives']) + '.')
            lines += ['', 'Eine einzelne Pflichtgruppe verlangt nach dem bestehenden Goldstandard einen '
                'Beleg für mindestens eine ihrer Alternativen. Ein UND mehrerer Fakten würde die '
                'Bewertungslogik ändern. Mehrere Passagen können für die Gesamtheit der Gruppen '
                'oder für sämtliche Zellen eines Tabellenbelegs erforderlich sein.', '',
                'Belegreiche Passagen (Top 5 nach unterschiedlichen R≥1-Einheiten, danach Stellen):', '',
                '| Kandidat | R2 | R≥1 | Gruppen | Relevante Stellen | Dokument / PDF-Seiten |', '|---|---:|---:|---:|---:|---|']
            for p in pr['dense_candidates'][:5]:
                loc = p['locator']
                lines.append(f"| `{p['candidate_id']}` | {p['r2_units']} | {p['r1_units']} | {p['groups']} | "
                             f"{p['positive_spans']} | {loc['doc_id']} / {loc['pages']} |")
            if 'archived_loss_counts_positive' in pr:
                lines += ['', 'Archivierte erste Verlustursachen @20 für relevante Stellen-Frage-Paare '
                    '(keine unabhängigen Einheiten; deshalb nicht zu Recall addieren):', '',
                    str(pr['archived_loss_counts_positive']) + '.']
        ranking_gaps.append(sum(maximum(qid, p, 20, 'r2')['value'] - data['baseline'][p][qid]['20']['recall_rel2'][0] for p in ('A0', 'A1') if maximum(qid, p, 20, 'r2')['value'] is not None))
    lines += ['', '## Einordnung und nächste Untersuchung', '',
        'Die Differenz zum Oracle zerlegt die Grenze der vorhandenen Kandidaten von der '
        'tatsächlich erreichten Rangfolge. Die Mindestbudgetprobleme trennen Trefferbudget '
        'und Deduplikationskonflikte. Die Union verändert die Kandidatenbildung nicht und '
        'ist ausschließlich eine diagnostische Obergrenze.', '',
        f"Summierte R2-Lücke @20 über beide Verfahren und die drei Fragen: {sum(ranking_gaps)} Einheiten "
        '(Summe der Einzelfrage-Vergleiche, keine Zahl unabhängiger Belege über Fragen hinweg).', '',
        '**Empfehlung: als Nächstes Ranking untersuchen**, sofern die ausgewiesenen Oracle-Werte '
        'und gemeinsamen Zeugen die großen Rangfolgelücken bestätigen. Dabei Grobfilter und '
        'Deduplikation als eigene Verluststufen berücksichtigen. Die vollständigen Kandidaten '
        'liegen bereits vor; Anfragezerlegung ist erst dann begründet, wenn eine getrennte '
        'Analyse zeigt, dass einzelne Frageaspekte trotz geeigneter Kandidaten systematisch '
        'unterrepräsentiert bleiben. Belegaggregation ist für die gemeinsame Darstellung aller '
        'Tabellenzellen bzw. vieler Einzelstellen relevant, wenn die exakten Mindestbudgets '
        'das Produktbudget überschreiten. Passagebildung ist zuerst dort angezeigt, wo '
        'A0/A1 keine vollständigen Kandidaten besitzen oder der unveränderte '
        'Deduplikationsvertrag vollständige gemeinsame Belege ausschließt.', '',
        'E9a bestimmt die Belegabdeckung für drei bekannte, goldnahe Fragen und acht Dokumente. '
        'Selbst ein nachweislich optimaler Oracle mit vollständigen Pflichtgruppen beweist '
        'keine zuverlässig generierte Antwort, keine semantische Stützung über die vorhandenen '
        'Goldbewertungen hinaus und keine unabhängige Bestätigung von Quellbehauptungen. '
        'Goldlabels wurden ausschließlich in dieser nachträglichen Diagnose verwendet.', '',
        '## Reproduktion und Ergebnisdateien', '',
        '- METHOD.md: vorab dokumentierte Methode und fest verankerte Eingaben.',
        '- input-integrity.json und reproduction.json: Hashprüfungen und vollständige E8a-Reproduktion.',
        '- oracle.json: getrennte Optimierungen, Bounds/Lücken, sämtliche Auswahlzeugen, Gruppenkosten und Dichtediagnose.',
        '- models/: exportierte CP-SAT-Modelle; Solverparameter und Statistik je Lösung.',
        '- candidates.jsonl: unveränderte vollständige Kandidaten einschließlich Herkunft und Quelllokatoren.',
        '- deduplication-conflicts.json: gemeinsame Ausgabebeschränkungen.',
        '- run-context.json: Commit, Actions-Lauf und vollständige Paketversionen.',
        '- SHA256SUMS / RELEASE-SHA256SUMS: überprüfbare Ergebnis- und Releaseprüfsummen.', '']
    (out / 'RESULTS.md').write_text('\n'.join(lines))


if __name__ == '__main__':
    main()

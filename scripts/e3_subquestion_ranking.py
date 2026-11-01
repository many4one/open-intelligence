"""Preregistered E3, saved E1 lists only. No model, search, text features or tuning.

Registration: 0725013599493434431e39c200d3e2cea6bd9b8d, eval/experiments/e3-v1.json.
Ranking consumes only query roles, source identities and ranks; Gold is evaluation-only.
"""
from __future__ import annotations

import argparse
from fractions import Fraction as F
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e1_selection_diagnosis as diag

ROOT = Path(__file__).resolve().parents[1]
REGISTRATION = '0725013599493434431e39c200d3e2cea6bd9b8d'
SPEC_SHA = '4f129dcf77e6998d65a93aeb3d72658055bcce87e6364ef2a89438550f66a694'
SPEC_PATH = 'eval/experiments/e3-v1.json'
BASELINE, METHOD = 'B_full_union_RRF', 'E3_subquestion'
METRICS = ('recall_rel2', 'recall_rel1', 'required_facts_met')
KEY = diag.e1.key


def registration():
    data = (ROOT / SPEC_PATH).read_bytes()
    frozen = subprocess.run(['git', 'show', f'{REGISTRATION}:{SPEC_PATH}'], cwd=ROOT,
                            capture_output=True, check=True).stdout
    subprocess.run(['git', 'merge-base', '--is-ancestor', REGISTRATION, 'HEAD'], cwd=ROOT, check=True)
    if diag.sha(data) != SPEC_SHA or data != frozen:
        raise ValueError('E3 registration changed; no experiment permitted')
    spec = json.loads(data)
    for key, path in [('e1_script_sha256', 'scripts/e1_candidates.py'),
                      ('diagnosis_script_sha256', 'scripts/e1_selection_diagnosis.py'),
                      ('evaluator_sha256', 'scripts/evaluate_gold.py'),
                      ('gold_manifest_sha256', 'eval/gold/v1/MANIFEST.sha256'),
                      ('questions_sha256', 'eval/gold/v1/questions.json')]:
        if diag.sha((ROOT / path).read_bytes()) != spec['inputs'][key]:
            raise ValueError(f'registered input changed: {path}')
    return spec


def projected_streams(capture, qid):
    """Discard text, scores, vectors, costs and any evaluation data before ranking."""
    return [{channel: [{k: h[k] for k in ('sha256', 'chunk_id', 'rank')}
                       for h in capture['queries'][diag.e1.digest(text)]['trace']['candidates'][channel]]
             for channel in ('bm25', 'cosine')}
            for text in capture['plans'][qid]['B_decomposition']]


def signals(streams):
    out = []
    for query in streams:
        current = {}
        if set(query) != {'bm25', 'cosine'}:
            raise ValueError('both fixed channels required')
        for channel in ('bm25', 'cosine'):
            seen = set()
            for i, h in enumerate(query[channel], 1):
                key = KEY(h)
                if h['rank'] != i or key in seen or i > 50:
                    raise ValueError('invalid saved source ranks or duplicate identity')
                seen.add(key)
                current[key] = current.get(key, F(0)) + F(61, 2 * (60 + i))
        out.append(current)
    if not out:
        raise ValueError('original query missing')
    return out


def rank(streams, baseline):
    """The ONE registered method. No labels, question IDs, passage text or parameters."""
    support = signals(streams)
    universe = set().union(*(set(s) for s in support))
    if set(map(KEY, baseline)) != universe or len(baseline) != len(universe):
        raise ValueError('baseline and full union differ')
    if len(support) == 1:
        return [dict(h) for h in baseline], []
    remaining = set(universe)
    residual = [F(1)] * (len(support) - 1)
    output, trace = [], []
    while remaining:
        def components(key):
            anchor = support[0].get(key, F(0)) / 2
            novelty = sum((s.get(key, F(0)) * r for s, r in zip(support[1:], residual)), F(0)) / (2 * len(residual))
            return anchor, novelty
        key = min(remaining, key=lambda k: (-sum(components(k)), *k))
        anchor, novelty = components(key)
        output.append({'sha256': key[0], 'chunk_id': key[1], 'rank': len(output) + 1})
        trace.append({**output[-1], 'objective': str(anchor + novelty),
                      'original_component': str(anchor), 'novelty_component': str(novelty),
                      'residual_before': [str(r) for r in residual],
                      'per_query_signals': [str(s.get(key, F(0))) for s in support]})
        residual = [r * (1 - s.get(key, F(0))) for s, r in zip(support[1:], residual)]
        remaining.remove(key)
    return output, trace


def read_inputs(e1_zip, reference_zip, diagnosis_zip, spec):
    frozen = diag.archive(diagnosis_zip, spec['inputs']['diagnosis_zip_sha256'])
    capture, reference, questions, gold_spans = diag.load_inputs(e1_zip, reference_zip, ROOT / 'eval/gold/v1')
    e1files = diag.archive(e1_zip, spec['inputs']['e1_zip_sha256'])
    if diag.sha(e1files['capture/capture.json']) != spec['inputs']['capture_sha256']:
        raise ValueError('capture differs from registration')
    if diag.e1.digest(capture['plans']) != spec['inputs']['plans_canonical_sha256']:
        raise ValueError('saved query plans differ from registration')
    if reference['inputs']['corpus_sha256'] != spec['inputs']['corpus_identity_only_sha256']:
        raise ValueError('corpus identity differs')
    previous = json.loads(frozen['results.json'])
    if frozen['diagnosis-commit.txt'].decode().strip() != spec['upstream']['diagnosis_commit']:
        raise ValueError('wrong diagnosis commit')
    for q in questions:
        streams = projected_streams(capture, q['id'])
        if any(len(qry[c]) != 50 for qry in streams for c in ('bm25', 'cosine')):
            raise ValueError('frozen B lists incomplete; stop before ranking')
        current = diag.select(capture, q['id'])['B_full_union']
        old = previous['questions'][q['id']]['variants']['B_full_union']
        if any(current[name] != old[name] for name in ('raw_union', 'pool', 'ranking')):
            raise ValueError('complete B union or baseline RRF differs from PR69')
    return capture, reference, questions, gold_spans, previous


def retrieved_units(rows, selection, cutoff):
    return [u for u in diag.loss_units(rows, selection, cutoff) if u['stage'] == 'retrieved']


def changes(rows, before, after, cutoff):
    sets = [{tuple(u['unit']): u for u in retrieved_units(rows, s, cutoff)} for s in (before, after)]
    before_pairs = set(diag.e1.found_pairs(rows, before['ranking'][:cutoff]))
    after_pairs = set(diag.e1.found_pairs(rows, after['ranking'][:cutoff]))
    before_chunks = set(map(KEY, before['ranking'][:cutoff]))
    after_chunks = set(map(KEY, after['ranking'][:cutoff]))
    return {'gained_units': [sets[1][u] for u in sorted(sets[1].keys() - sets[0].keys())],
            'lost_units': [sets[0][u] for u in sorted(sets[0].keys() - sets[1].keys())],
            'gained_span_pairs': sorted(after_pairs - before_pairs),
            'lost_span_pairs': sorted(before_pairs - after_pairs),
            'new_top_chunks': [list(k) for k in sorted(after_chunks - before_chunks)],
            'removed_top_chunks': [list(k) for k in sorted(before_chunks - after_chunks)]}


def assess(metrics):
    de3 = metrics['de-3']
    gains = {m: de3[METHOD]['20'][m][0] - de3[BASELINE]['20'][m][0] for m in METRICS}
    losses = [{'question': qid, 'metric': m, 'baseline': per[BASELINE]['20'][m], 'e3': per[METHOD]['20'][m]}
              for qid, per in metrics.items() if qid != 'de-3' for m in METRICS
              if per[METHOD]['20'][m][0] < per[BASELINE]['20'][m][0]]
    checks = {'de3_two_additional_rel2_units': gains['recall_rel2'] >= 2,
              'de3_one_additional_required_fact': gains['required_facts_met'] >= 1,
              'no_other_question_at20_loss': not losses}
    return {'development_success': all(checks.values()), 'checks': checks,
            'de3_at20_net_gains': gains, 'other_question_at20_losses': losses,
            'independent_evaluation': 'pending; three known development questions only'}


def evaluate(capture, reference, questions, gold_spans, previous):
    # Complete ALL E3 orders before evaluation accesses span relevance.
    selected = {q['id']: diag.select(capture, q['id'])['B_full_union'] for q in questions}
    rankings = {q['id']: rank(projected_streams(capture, q['id']), selected[q['id']]['ranking']) for q in questions}
    result = {'format': 'e3-subquestion-ranking/v1', 'registration_commit': REGISTRATION,
              'spec_sha256': SPEC_SHA, 'script_sha256': diag.sha(Path(__file__).read_bytes()),
              'questions': {}, 'metrics': {}}
    pairs = diag.ev.supersession(gold_spans)
    for question in questions:
        qid = question['id']
        rows = [r for r in reference['spans'] if qid in r['question_ids']]
        base = selected[qid]
        ranked, trace = rankings[qid]
        alternative = {**base, 'ranking': ranked}
        variants = {BASELINE: base, METHOD: alternative}
        metrics = {name: {str(k): diag.e1.metrics(question, rows, sel['ranking'], pairs, k) for k in (10, 20)}
                   for name, sel in variants.items()}
        if metrics[BASELINE] != previous['questions'][qid]['variants']['B_full_union']['final']:
            raise ValueError('baseline metrics differ from PR69')
        positions = [diag.positions(s['ranking']) for s in (base, alternative)]
        spans = []
        for row in rows:
            if row['relevance'] is None or row['relevance'] < 1:
                continue
            ranks = [diag.ev.span_ranks(row['chunk_runs'], p) for p in positions]
            spans.append({'span_id': row['span_id'], 'fact_id': row['fact_id'], 'relevance': row['relevance'],
                          'baseline': ranks[0], 'e3': ranks[1],
                          'crossed_cutoffs': [k for k in (10, 20) if
                              (ranks[0]['lenient'] is not None and ranks[0]['lenient'] <= k) !=
                              (ranks[1]['lenient'] is not None and ranks[1]['lenient'] <= k)]})
        regression = [{'cutoff': k, 'metric': m, 'baseline': metrics[BASELINE][str(k)][m],
                       'e3': metrics[METHOD][str(k)][m]}
                      for k in (10, 20) for m in METRICS
                      if metrics[METHOD][str(k)][m][0] < metrics[BASELINE][str(k)][m][0]]
        result['metrics'][qid] = metrics
        result['questions'][qid] = {'query_count': len(capture['plans'][qid]['B_decomposition']),
            'union_size': len(base['raw_union']), 'baseline_ranking': base['ranking'], 'e3_ranking': ranked,
            'greedy_trace': trace, 'relevant_span_rank_shifts': spans,
            'all_chunk_rank_shifts': [{**h, 'baseline_rank': positions[0][h['chunk_id']],
                                       'e3_rank': positions[1][h['chunk_id']],
                                       'delta_improvement': positions[0][h['chunk_id']] - positions[1][h['chunk_id']]}
                                      for h in base['raw_union']],
            'changes': {str(k): changes(rows, base, alternative, k) for k in (10, 20)},
            'metric_regressions': regression,
            'union_ceiling_diagnostic_only': previous['questions'][qid]['oracle_diagnostic']['union_upper_bound']}
    result['verdict'] = assess(result['metrics'])
    return result


def frac(v):
    return f'{v[0]}/{v[1]}'


def render(result):
    verdict = result['verdict']
    lines = ['# E3: Teilfragenbewusstes Ranking', '',
             '**Entwicklungskriterium: ' + ('erfüllt' if verdict['development_success'] else 'nicht erfüllt') + '.** '
             'Unabhängige Evaluation steht aus; keine produktive Integration.', '',
             'Registrierung vor Implementierung und erstem E3-Lauf: `' + REGISTRATION + '`, '
             'Spezifikations-SHA256 `' + SPEC_SHA + '`. Genau eine Methode, eine Parameterbelegung; '
             'keine Nachjustierung nach der Auswertung. Die bekannten Ergebnisse aus #66/#68/#69 waren '
             'bei der Hypothesenbildung bekannt. Dies ist kein blinder Test.', '',
             '## Daten und Verfahren', '',
             'Die Daten reichen für die registrierte rangbasierte Hypothese aus: Originalfrage und B-Teilfragen '
             'sind in fester Reihenfolge vorhanden; alle sechs unterschiedlichen B-Anfragen enthalten beide '
             '50er-Listen mit Rängen und stabilen Identitäten. Ausschließlich diese Daten bestimmen das Ranking. '
             'Es gibt keine neuen Such-, Modell- oder Embedding-Aufrufe. Korpus und Index werden nicht geladen.', '',
             'Hypothese: Originalfragenrelevanz als Anker und abnehmender Zusatznutzen bereits abgedeckter Teilfragen '
             'können redundante Mehrfachunterstützung reduzieren. Pro Anfrage wird RRF-K60 über ihre zwei Kanäle '
             'durch das theoretische Maximum 2/61 normalisiert. Das Ergebnis p liegt in [0,1] und ist eine '
             'unkalibrierte Rang-Näherung, keine semantische Abdeckungswahrscheinlichkeit.', '',
             'Greedy wird jeweils der Kandidat mit dem größten Wert gewählt:', '',
             '`0.5*p_original(c) + 0.5*mean_q[p_q(c)*product_d_in_prefix(1-p_q(d))]`', '',
             'q umfasst ausschließlich gespeicherte Teilfragen. Nach jeder Auswahl wird deren Restgewicht '
             'aktualisiert. Gleichstand: Quell-SHA256, dann Chunk-ID. Exakte rationale Arithmetik. Ohne Teilfragen '
             'bleibt die vollständige RRF-Reihenfolge exakt erhalten. Referenz ist die vollständige B-Union '
             'mit unverändertem additivem RRF aus #69, ohne globale 50er-Grenze.', '',
             '#66 variierte RRF-K, Kanalgewichte und geschützte Einzellistentreffer; keine dieser Varianten '
             'verbesserte @20. E3 verändert stattdessen den Zusatznutzen abhängig von Teilfrage und bisherigem '
             'Präfix. Die Variante protected aus #66 gewann eine bekannte Einheit @10; auch das war kein '
             'unabhängiger Qualitätsnachweis.', '',
             '## Ergebnisse auf den drei bekannten Entwicklungsfragen', '',
             'Bestehende Gold-Metriken: Tabellen je Dokument als Einheit; lenient überlappende Chunks; '
             'Owner-Pflichtalternativen. Strikte Ränge stehen zusätzlich in results.json. Nicht bewertete '
             'Kandidaten gelten nicht als irrelevant; keine Aussage über Gesamtpräzision oder Antwortqualität.', '',
             '| Frage | Variante | Pool | rel=2 @10/@20 | rel≥1 @10/@20 | Pflicht @10/@20 |',
             '| --- | --- | --- | --- | --- | --- |']
    for qid, metrics in result['metrics'].items():
        for name in (BASELINE, METHOD):
            cells = [' / '.join(frac(metrics[name][str(k)][m]) for k in (10, 20)) for m in METRICS]
            lines.append(f'| {qid} | {name} | {result["questions"][qid]["union_size"]} | ' + ' | '.join(cells) + ' |')
    lines += ['', '## Vorab festgelegtes Entwicklungskriterium', '']
    for name, passed in verdict['checks'].items():
        lines.append(f'- {name}: ' + ('erfüllt' if passed else 'nicht erfüllt') + '.')
    lines.append('- de-3 Nettoänderungen @20: ' + ', '.join(f'{m} {v:+d}' for m, v in verdict['de3_at20_net_gains'].items()) + '.')
    lines += ['', '## Relevante Rangverschiebungen und Regressionen', '',
              'Ränge aller zuvor an der B50-Grenze verlorenen de-3-Fundstellen sowie aller relevanten '
              'Fundstellen mit Grenzübertritt @10/@20. Vollständige Rangverschiebungen jedes Chunks und '
              'jeder relevanten Fundstelle, gewonnene/verlorene Gold-Einheiten und Paare stehen in results.json.', '',
              '| Frage | Fundstelle | rel | RRF-Rang | E3-Rang | Grenzübertritte |',
              '| --- | --- | --- | --- | --- | --- |']
    for qid, data in result['questions'].items():
        for row in data['relevant_span_rank_shifts']:
            if row['crossed_cutoffs'] or (qid == 'de-3' and row['baseline']['lenient'] is not None):
                lines.append(f'| {qid} | {row["span_id"]} | {row["relevance"]} | '
                             f'{row["baseline"]["lenient"]} | {row["e3"]["lenient"]} | '
                             f'{", ".join(map(str, row["crossed_cutoffs"])) or "keine"} |')
    lines += ['', 'Metrikregressionen gegenüber vollständiger B-RRF-Union:', '']
    regressions = [(qid, r) for qid, data in result['questions'].items() for r in data['metric_regressions']]
    if not regressions:
        lines.append('- Keine bei den gemessenen Metriken @10/@20.')
    for qid, row in regressions:
        lines.append(f'- {qid}, {row["metric"]} @{row["cutoff"]}: {frac(row["baseline"])} → {frac(row["e3"])}.')
    lines += ['', 'Verlorene relevante Stelle-Frage-Paare je Grenze (auch bei unveränderter Gesamtmetrik):', '']
    for qid, data in result['questions'].items():
        for k in ('10', '20'):
            losses = data['changes'][k]['lost_span_pairs']
            lines.append(f'- {qid} @{k}: ' + (', '.join(losses) if losses else 'keine') + '.')
    lines += ['', '## Grenzen und Entscheidung', '',
              ('Das registrierte Entwicklungskriterium ist erfüllt. Dies ist ein Ergebnis auf drei bekannten '
               'Fragen und begründet ausschließlich eine vorab festgelegte unabhängige Evaluation.'
               if verdict['development_success'] else
               'Die registrierte Hypothese erfüllt das Entwicklungskriterium nicht. Dieses Verfahren wird '
               'auf dieser Grundlage nicht weiterverfolgt oder integriert. Keine weiteren Parameter wurden probiert.'), '',
              'Die eingefrorene Union begrenzt de-3 weiterhin auf 4/12 rel=2 und 4/5 Pflichtfakten; acht rel=2-'
              'Einheiten bleiben ohne Kandidaten. Dieses Experiment testet die vorhandene Rang-Näherung, '
              'nicht jede mögliche Form teilfragenbewussten Rankings. Es liefert insbesondere keine neue '
              'semantische Bewertung der Kandidaten. Eine Aussage für unabhängige Recherchefragen bleibt offen.', '',
              '## Reproduktion', '',
              'Original-E1 und #69-RRF-Referenz einschließlich Metriken müssen vor der E3-Auswertung exakt '
              'reproduziert werden. Alle drei Eingabe-ZIPs, Registrierung, Gold-Manifest und relevante '
              'Quellskripte werden auf feste SHA256 geprüft. Die JSON-Ausgabe enthält alle gewählten '
              'Rangpositionen und exakten rationalen Komponenten jedes greedy Schritts.', '',
              '```bash', 'PYTHONPATH=src python scripts/e3_subquestion_ranking.py \\',
              '  --e1-zip work/e1-candidates.zip --reference-zip work/e1-reference.zip \\',
              '  --diagnosis-zip work/e1-selection-diagnosis.zip --out work/e3', '```', '',
              'Der separate E3-Workflow lädt ausschließlich diese bestehenden Artefakte, führt zwei Offline-Läufe '
              'aus und vergleicht Bericht, JSON und Prüfsummen byteweise. #62/#66/#68/#69 sowie produktive '
              'Suche, Gold, Query-Expansion, Korpus und Embeddings bleiben unverändert.']
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('e1-zip', 'reference-zip', 'diagnosis-zip', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    spec = registration()
    inputs = read_inputs(args.e1_zip, args.reference_zip, args.diagnosis_zip, spec)
    result = evaluate(*inputs)
    result['inputs'] = spec['inputs']
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in {'report.md': render(result),
                       'results.json': json.dumps(result, ensure_ascii=False, indent=2) + '\n'}.items():
        (args.out / name).write_text(data, encoding='utf-8')
    (args.out / 'SHA256SUMS').write_text(''.join(
        f'{diag.sha((args.out / n).read_bytes())}  {n}\n' for n in ('report.md', 'results.json')), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

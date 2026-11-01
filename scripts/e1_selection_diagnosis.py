"""Offline E1 follow-up: replay saved lists, compare selection with unchanged RRF.

No store, index, encoder, query generation or tunable ranking parameters are accepted.
Gold is used only after constructing the four candidate sets, for evaluation and
an explicitly non-productive upper-bound certificate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e1_candidates as e1
import evaluate_gold as ev

ROOT = Path(__file__).resolve().parents[1]
BASE = 'f369a76962be61c0b270fa8b79c7df2479fda014'
E1_ZIP = '1621a1c737ebe144ec12e8a324467d40cf9b6d1cbd798a167c80c1c2e8acd96a'
REFERENCE_ZIP = '1ab46dffec5c7046dfb7790e0be1e36828b6a2b788f39c363093579214fb85fa'
VARIANTS = ('A_original', 'A50_control', 'B_round_robin50', 'B_full_union')
METRICS = ('recall_rel2', 'recall_rel1', 'required_facts_met')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def archive(path, expected):
    if sha(path.read_bytes()) != expected:
        raise ValueError(f'{path.name}: ZIP digest differs from frozen artifact')
    with zipfile.ZipFile(path) as z:
        files = {i.filename: z.read(i) for i in z.infolist() if not i.is_dir()}
        if len(files) != len([i for i in z.infolist() if not i.is_dir()]):
            raise ValueError('duplicate ZIP entries')
    return files


def load_inputs(e1_zip, reference_zip, gold):
    files = archive(e1_zip, E1_ZIP)
    ref_files = archive(reference_zip, REFERENCE_ZIP)
    listed = {}
    for line in files['SHA256SUMS'].decode().splitlines():
        digest, name = line.split('  ', 1)
        name = name.removeprefix('./')
        listed[name] = digest
    if listed != {n: sha(b) for n, b in files.items() if n != 'SHA256SUMS'}:
        raise ValueError('E1 artifact manifest differs')
    if files['implementation-commit.txt'].decode().strip() != BASE:
        raise ValueError('wrong E1 implementation')
    for name in ('capture.json', 'results.json', 'report.md'):
        if files[f'capture/{name}'] != files[f'replay/{name}']:
            raise ValueError('original E1 replay differs')
    capture = json.loads(files['capture/capture.json'])
    saved = json.loads(files['capture/results.json'])
    spec = json.loads(files['spec.json'])
    ref = json.loads(ref_files['run-1/results.json'])
    checks = {'spec_sha256': sha(files['spec.json']),
              'questions_sha256': sha((gold / 'questions.json').read_bytes()),
              'reference_sha256': sha(ref_files['run-1/results.json']),
              'implementation_sha256': sha((ROOT / 'scripts/e1_candidates.py').read_bytes())}
    anchor = json.loads((ROOT / 'eval/baselines/eval-baseline-qwen-2026-10-29.json').read_text())
    checks['index_file_sha256'] = anchor['assets_sha256']['qwen-index.sqlite3']
    if any(capture['bindings'][k] != v for k, v in checks.items()) or saved['bindings'] != capture['bindings']:
        raise ValueError('frozen E1 input bindings differ')
    if files['spec.json'] != (ROOT / 'eval/experiments/e1-v1.json').read_bytes():
        raise ValueError('original E1 specification changed')
    problems = ev.validate(gold) + ev.manifest_problems(gold) + ev.report_problems(
        gold, [json.loads(s) for s in ref_files['verification.jsonl'].decode().splitlines() if s],
        json.loads(ref_files['pdfs.json']), ref)
    if problems:
        raise ValueError('; '.join(problems))
    questions = json.loads((gold / 'questions.json').read_text())['questions']
    expected_plans = {q['id']: e1.query_plan(q['question'], spec) for q in questions}
    e1.check_capture(capture, capture['bindings'], expected_plans)
    gold_spans = ev.evaluation_set(gold)[0]
    # Pure list replay only: capture_query, search, stores and encoders are never called.
    replay = e1.evaluate(questions, ref['spans'], gold_spans, capture['plans'], capture['queries'], spec)
    if replay != saved['evaluation'] or e1.assess(replay, spec) != saved['verdicts']:
        raise ValueError('saved E1 evaluation cannot be reproduced')
    return capture, ref, questions, gold_spans


def select(capture, qid):
    """No gold or relevance input. Reuse E1's score aggregation and identity tie-break."""
    plans, records = capture['plans'][qid], capture['queries']
    return {v: e1.candidates(plans['B_decomposition' if v.startswith('B_') else v], records,
                             50 if v in ('A50_control', 'B_round_robin50') else None, 60)
            for v in VARIANTS}


def positions(hits):
    # The existing evaluator addresses chunks by ID; reject an ambiguous identity mapping.
    if len({h['chunk_id'] for h in hits}) != len(hits):
        raise ValueError('chunk ID occurs under multiple source identities')
    return {h['chunk_id']: i for i, h in enumerate(hits, 1)}


def rank(row, hits, strict=False):
    return ev.span_ranks(row['chunk_runs'], positions(hits))['strict' if strict else 'lenient']


def loss_stage(found_union, found_pool, found_top):
    if not found_union:
        return 'missing_candidates'
    if not found_pool:
        return 'pool_limit'
    return 'retrieved' if found_top else 'ranking'


def loss_units(rows, selected, cutoff):
    """Disjoint attribution in the evaluator's table units, separately from span pairs."""
    groups = {}
    for row in rows:
        if row['relevance'] is not None:
            key = ('table', row['doc_id'], row['table_id']) if row.get('table_id') else ('span', row['span_id'])
            groups.setdefault(key, []).append(row)
    stages = (selected['raw_union'], selected['pool'], selected['ranking'][:cutoff])
    out = []
    ids = [set(positions(hits)) for hits in stages]
    for key, members in sorted(groups.items()):
        relevance = max(r['relevance'] for r in members)
        if relevance < 1:
            continue
        chunks = {c for r in members for run in r['chunk_runs'] for c in run}
        out.append({'unit': list(key), 'relevance': relevance,
                    'span_ids': [r['span_id'] for r in members],
                    'stage': loss_stage(*(bool(chunks & s) for s in ids))})
    return out


def ceiling(question, rows, union, pairs):
    """Gold-aware DIAGNOSIS ONLY. A set certificate, never a candidate ranking.

    All positive chunks present in the union suffice to attain its recall/fact
    upper bounds. When that entire set fits in ten slots, the exact maximum at
    both cutoffs equals union coverage. No optimization or ranking is necessary.
    """
    available = set(positions(union))
    witness = sorted({c for r in rows if r['relevance'] is not None and r['relevance'] >= 1
                      for run in r['chunk_runs'] for c in run if c in available})
    if len(witness) > 10:
        raise ValueError('upper-bound certificate exceeds ten slots; no exact @10 claim supported')
    upper = e1.metrics(question, rows, union, pairs, len(union))
    certificate = e1.metrics(question, rows, [{'chunk_id': c} for c in witness], pairs, len(witness))
    if any(upper[m] != certificate[m] for m in METRICS):
        raise ValueError('upper bound not attained by certificate')
    counted_by, alternatives = ev.required_facts(question)
    facts = []
    for group in alternatives[counted_by]:
        matching = [r for r in rows if r['relevance'] is not None and r['relevance'] >= 1
                    and r['fact_id'] in group and rank(r, union) is not None]
        facts.append({'alternatives': group, 'reachable': bool(matching),
                      'span_ids': [r['span_id'] for r in matching]})
    return {'diagnostic_only': True, 'certificate_chunk_set': witness,
            'certificate_size': len(witness), 'union_upper_bound': {m: upper[m] for m in METRICS},
            'exact_maximum_at10': {m: upper[m] for m in METRICS},
            'exact_maximum_at20': {m: upper[m] for m in METRICS}, 'required_facts': facts}


def diagnose(capture, reference, questions, gold_spans):
    # Freeze every candidate selection BEFORE accessing gold labels for this diagnosis.
    selections = {q['id']: select(capture, q['id']) for q in questions}
    pairs = ev.supersession(gold_spans)
    result = {'format': 'e1-selection-diagnosis/v1', 'base_commit': BASE,
              'inputs': {'e1_zip_sha256': E1_ZIP, 'reference_zip_sha256': REFERENCE_ZIP,
                         'diagnosis_script_sha256': sha(Path(__file__).read_bytes()),
                         'evaluator_sha256': sha((ROOT / 'scripts/evaluate_gold.py').read_bytes()),
                         'e1_bindings': capture['bindings']}, 'questions': {}}
    for q in questions:
        rows = [r for r in reference['spans'] if q['id'] in r['question_ids']]
        variants = selections[q['id']]
        output = {}
        for variant, selected in variants.items():
            output[variant] = {**selected,
                'pool_metrics': e1.metrics(q, rows, selected['pool'], pairs, len(selected['pool'])),
                'final': {str(k): e1.metrics(q, rows, selected['ranking'], pairs, k) for k in (10, 20)},
                'loss_units': {str(k): loss_units(rows, selected, k) for k in (10, 20)},
                'relevant_span_pairs': {str(k): e1.found_pairs(rows, selected['ranking'][:k]) for k in (10, 20)}}
        full = variants['B_full_union']
        rr = variants['B_round_robin50']
        audit = []
        for row in rows:
            if row['relevance'] is None or row['relevance'] < 1:
                continue
            rrpos = rank(row, full['pool'])
            fullrank = rank(row, full['ranking'])
            poolrank = rank(row, rr['pool'])
            rr_rank = rank(row, rr['ranking'])
            row_chunks = {c for run in row['chunk_runs'] for c in run}
            sources = []
            for text in capture['plans'][q['id']]['B_decomposition']:
                for channel in ('bm25', 'cosine'):
                    for hit in capture['queries'][e1.digest(text)]['trace']['candidates'][channel]:
                        if hit['chunk_id'] in row_chunks:
                            sources.append({'query': text, 'channel': channel, **hit})
            audit.append({'span_id': row['span_id'], 'fact_id': row['fact_id'],
                          'relevance': row['relevance'], 'doc_id': row['doc_id'],
                          'chunk_runs': row['chunk_runs'], 'sources': sources,
                          'new_vs_A_union': rank(row, variants['A_original']['raw_union']) is None,
                          'round_robin_position': rrpos, 'B50_rrf_rank': rr_rank,
                          'full_rrf_rank': fullrank,
                          'full_rrf_strict_rank': rank(row, full['ranking'], strict=True),
                          'B50_stage_at20': loss_stage(rrpos is not None, poolrank is not None,
                                                      rr_rank is not None and rr_rank <= 20),
                          'full_union_stage_at20': loss_stage(fullrank is not None, fullrank is not None,
                                                             fullrank is not None and fullrank <= 20)})
        result['questions'][q['id']] = {'variants': output, 'relevant_span_audit': audit,
                                       'oracle_diagnostic': ceiling(q, rows, full['raw_union'], pairs)}
    return result


def fraction(pair):
    return f'{pair[0]}/{pair[1]} ({100 * pair[0] / pair[1]:.1f}%)' if pair[1] else '0/0'


def render(result):
    lines = ['# E1-Folgediagnose: Kandidatenauswahl und Ranking', '',
             'Basis: PR #68, Commit `' + BASE + '`. Nur gespeicherte Listen; keine Modellaufrufe, '
             'kein Re-Embedding, keine Indexabfrage. Drei bekannte Entwicklungsfragen; keine unabhängige Validierung.', '',
             'A ist die ursprüngliche ungekürzte Union; A50 und B50 verwenden Round-robin vor RRF. '
             'B_full_union hebt ausschließlich die globale Grenze auf. Quelllisten bleiben Tiefe 50, RRF-K=60; '
             'Beiträge aller Listen werden addiert, Gleichstand nach SHA256 und Chunk-ID wie in #68. '
             'Keine Parameter wurden optimiert. Der Pool ist jeweils die Menge vor dem finalen RRF.', '',
             'Recall zählt die bestehenden Gold-Einheiten (Tabellen je Dokument zusammengefasst), '
             'Pflichtfakten die Owner-Alternativen. Trefferdefinition bleibt lenient: ein überlappender Chunk genügt. '
             'Dies belegt weder vollständige Belege noch semantisch korrekte Antworten. '
             'Die JSON-Ausgabe enthält auch strikte de-3-Ränge.', '',
             '| Frage | Variante | Poolgröße | Pool rel≥1 | Pool rel=2 | rel=2 @10 | rel=2 @20 | Pflicht @10 | Pflicht @20 |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for qid, data in result['questions'].items():
        for variant, d in data['variants'].items():
            values = [d['pool_metrics']['recall_rel1'], d['pool_metrics']['recall_rel2'],
                      d['final']['10']['recall_rel2'], d['final']['20']['recall_rel2'],
                      d['final']['10']['required_facts_met'], d['final']['20']['required_facts_met']]
            lines.append(f'| {qid} | {variant} | {len(d["pool"])} | ' + ' | '.join(map(fraction, values)) + ' |')
    lines += ['', '## Verluststufen je Gold-Einheit @20', '',
              'Disjunkte Zuordnung nach der ersten Verluststufe. Zellen: rel=2 / rel≥1; '
              'fehlend bedeutet außerhalb der gespeicherten Union, nicht notwendigerweise außerhalb des Korpus. '
              'Bei B50 entfernte Einheiten können zusätzlich im Gegenvergleich am Ranking scheitern; '
              'das wird hier nicht doppelt gezählt.', '',
              '| Frage | Variante | Fehlende Kandidaten | Pool-Begrenzung | Ranking >20 | Erreicht ≤20 |',
              '| --- | --- | --- | --- | --- | --- |']
    for qid, data in result['questions'].items():
        for variant, d in data['variants'].items():
            counts = []
            for stage in ('missing_candidates', 'pool_limit', 'ranking', 'retrieved'):
                units = [u for u in d['loss_units']['20'] if u['stage'] == stage]
                counts.append(f'{sum(u["relevance"] == 2 for u in units)} / {len(units)}')
            lines.append(f'| {qid} | {variant} | ' + ' | '.join(counts) + ' |')
    lines += ['', '## Zusätzlich gefundene, an B50 verlorene de-3-Fundstellen', '',
              'Diese Tabelle zählt einzelne Stelle-Frage-Paare, keine Tabellen-Einheiten. '
              'G25/G26 liegen im selben Chunk. Quellenränge und vollständige Chunk-Identitäten stehen in results.json.', '',
              '| Fundstelle | rel | Round-robin-Position | Vollständiger RRF-Rang | Strikter Rang |',
              '| --- | --- | --- | --- | --- |']
    for row in result['questions']['de-3']['relevant_span_audit']:
        if row['B50_stage_at20'] == 'pool_limit':
            lines.append(f'| {row["span_id"]} | {row["relevance"]} | {row["round_robin_position"]} | '
                         f'{row["full_rrf_rank"]} | {row["full_rrf_strict_rank"]} |')
    missing = [r['span_id'] for r in result['questions']['de-3']['relevant_span_audit']
               if r['full_rrf_rank'] is None]
    lines += ['', 'In B weiterhin ohne Kandidat und daher ohne RRF-Rang: ' + ', '.join(missing) + '.', '',
              '## Theoretische Gold-Abdeckung – ausschließlich Diagnose', '',
              'Die vollständige B-Union setzt eine obere Schranke. Eine Gold-auswertende Mengenbescheinigung '
              'enthält alle dort vorhandenen Chunks mit relevanten Fundstellen. Sie passt je Frage bereits in zehn Slots '
              'und erreicht diese Schranke nach den bestehenden Metriken. Daher sind die angegebenen Maxima @10 und @20 '
              'exakt erreichbar. Es wird keine Gold-gesteuerte Kandidatenauswahl oder Rankingregel implementiert; '
              'diese Bescheinigung fließt in keine der vier Varianten ein.', '',
              '| Frage | Chunks der Bescheinigung | Max rel≥1 @10/@20 | Max rel=2 @10/@20 | Max Pflicht @10/@20 |',
              '| --- | --- | --- | --- | --- |']
    for qid, data in result['questions'].items():
        oracle = data['oracle_diagnostic']
        m = oracle['union_upper_bound']
        lines.append(f'| {qid} | {oracle["certificate_size"]} | {fraction(m["recall_rel1"])} | '
                     f'{fraction(m["recall_rel2"])} | {fraction(m["required_facts_met"])} |')
    lines += ['', 'Nicht erreichbare Pflichtalternativen in der B-Union:', '']
    for qid, data in result['questions'].items():
        missing_facts = [' oder '.join(f['alternatives']) for f in data['oracle_diagnostic']['required_facts'] if not f['reachable']]
        lines.append(f'- {qid}: ' + ('; '.join(missing_facts) if missing_facts else 'keine') + '.')
    lines += ['', '## Entscheidungsvorlage', '',
              'Die 50er-Round-robin-Auswahl verwirft alle fünf zusätzlichen relevanten de-3-Fundstellen '
              '(in vier Chunks, darunter vier Fundstellen mit rel=2). Ohne diese Begrenzung liegen sie unter unverändertem '
              'RRF trotzdem erst auf Rang 97, 120 (zweimal), 132 und 136. de-3 bleibt bei 0/12 rel=2 und '
              '1/5 Pflichtfakten @20. Eine Änderung allein an der Kandidatenauswahl ist damit als nächster '
              'Qualitätsschritt nicht ausreichend belegt. Auch eine Auswahl der besten 50 nach diesem RRF '
              'würde diese Top 20 unverändert lassen.', '',
              'Empfehlung: Als nächstes ein getrenntes Ranking-Experiment auf der vollständigen gespeicherten '
              'B-Union begründen und vorab festlegen, mit unabhängigen Fragen zur Validierung. Der Abstand zur '
              'erreichbaren de-3-Abdeckung (4/12 rel=2, 4/5 Pflichtfakten) weist vorhandenes, vom RRF nicht '
              'nach vorn gebrachtes Material nach. Dieses Ergebnis begründet den Untersuchungsbedarf, aber '
              'noch keine konkrete Ranking-Methode oder produktive Übernahme. Dieser PR implementiert kein neues Ranking.', '',
              'Für die acht auch in der B-Union fehlenden de-3-rel=2-Einheiten und die fehlende Pflichtinformation '
              'F-cumex-in-progress-2023 braucht es anschließend eine Erweiterung der Kandidaten, etwa durch '
              'zusätzliche Suchanfragen. Deren Nutzen wurde hier nicht getestet. Sie sind für die Diagnose '
              'des bereits vorhandenen Materials nicht der erste Schritt. Weder Auswahl noch Ranking können '
              'diese fehlenden Kandidaten erzeugen. '
              'Bei de-1 deckelt die Union die Pflichtfakten auf 3/4, bei de-4 enthält sie alle 3/3.', '',
              'A50/B50 erzielen bei de-1 rel=2 @10 = 4/26 gegenüber 2/26 in A/B_full_union, '
              'bei identischen Top-20-Metriken. Das ist ein Budgeteffekt, kein Gewinn der Zerlegung. '
              'Die größere Union erhält mehr relevante Einheiten, verbessert mit diesem RRF aber keine '
              'der gemessenen Top-20-Abdeckungen.', '',
              '## Reproduktion', '',
              'E1-Artefakt 13078017470 aus Run 41293347628; Gold-Referenzartefakt 13076413728 aus Run '
              '41289483794. ZIP-Digests, E1-SHA256SUMS, Capture/Replay-Gleichheit, Gold-Manifest, '
              'Referenzbindungen und sämtliche gespeicherten E1-Varianten werden vor der Diagnose geprüft. '
              'Das Skript benötigt keinen Korpus, Index oder Modell. Die Dateien bleiben im bestehenden Zustand.', '',
              '```bash', 'mkdir -p work',
              'gh api repos/many4one/open-intelligence/actions/artifacts/13078017470/zip > work/e1-candidates.zip',
              'gh api repos/many4one/open-intelligence/actions/artifacts/13076413728/zip > work/e1-reference.zip',
              'PYTHONPATH=src python scripts/e1_selection_diagnosis.py \\',
              '  --e1-zip work/e1-candidates.zip --reference-zip work/e1-reference.zip --out work/e1-diagnosis',
              '```', '',
              'Keine neuen Modelle, Suchanfragen, Parameteroptimierung oder produktiven Änderungen. '
              'Gold, Index, Baseline sowie #62/#66/#68 bleiben unverändert.']
    return '\n'.join(lines) + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--e1-zip', type=Path, required=True)
    parser.add_argument('--reference-zip', type=Path, required=True)
    parser.add_argument('--gold', type=Path, default=ROOT / 'eval/gold/v1')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    inputs = load_inputs(args.e1_zip, args.reference_zip, args.gold)
    result = diagnose(*inputs)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, data in {'results.json': json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                       'report.md': render(result)}.items():
        (args.out / name).write_text(data, encoding='utf-8')
    (args.out / 'SHA256SUMS').write_text(''.join(
        f'{sha((args.out / n).read_bytes())}  {n}\n' for n in ('report.md', 'results.json')), encoding='utf-8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

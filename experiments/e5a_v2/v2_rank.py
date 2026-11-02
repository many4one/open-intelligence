"""Registered five-passage ranking; no search or gold access."""
import argparse
import json
import os
from pathlib import Path
import time

from v2_budget import BudgetStop, Guard, ROOT, digest, model_for, now, save
from v2_contract import rank, validate_ratings

HERE = Path(__file__).resolve().parent


def strict_json(text):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise ValueError('duplicate JSON object key')
            out[key] = value
        return out
    return json.loads(text, object_pairs_hook=unique)


def messages(question, chunks, prompt):
    return [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': json.dumps({
        'ORIGINAL QUESTION': question, 'CANDIDATES': [
            {'chunk_id': c['chunk_id'], 'CHUNK TEXT': c['text']} for c in chunks]}, ensure_ascii=False)}]


def response_rows(guard, model, purpose, question, chunks, prompt):
    msg = messages(question, chunks, prompt)
    previous = [a for a in guard.state['attempts'] if a['purpose'] == purpose]
    success = next((a for a in reversed(previous) if a.get('http_status') == 200), None)
    if success is None:
        if previous:
            raise BudgetStop('previous request has no successful response; no blind repetition')
        guard.purpose = purpose
        model.complete(msg)
        success = guard.state['attempts'][-1]
    path = guard.root / success['evidence']
    if digest(path.read_bytes()) != success['evidence_sha256']:
        raise BudgetStop('HTTP evidence hash changed')
    evidence = json.loads(path.read_text())
    if evidence['request_body']['messages'] != msg or 'reported_cost_usd' not in success:
        raise BudgetStop('saved request/input or charged usage differs')
    reply = strict_json(evidence['response_body'])
    if reply['model'] != 'gpt-5.4-mini-2026-03-17':
        raise BudgetStop('response snapshot identity differs')
    choice = reply['choices'][0]
    if choice['finish_reason'] != 'stop':
        raise BudgetStop('truncated/refused response; no repair')
    rows = validate_ratings(strict_json(choice['message']['content']), chunks, allow_missing=True)
    return rows, success['evidence_sha256']


def complete_batch(guard, model, purpose, question, chunks, prompt, path):
    if not 1 <= len(chunks) <= 5:
        raise BudgetStop('V2 requires one to five candidates per batch')
    key = digest(json.dumps({'question': question, 'candidates': chunks, 'prompt': prompt},
                            sort_keys=True, ensure_ascii=False).encode())
    # Reconstruct even cached ratings from hash-verified raw HTTP evidence. The
    # completed-batch file alone never authorizes another model call or a score.
    cached = json.loads(path.read_text()) if path.exists() else None
    if cached and cached['input_sha256'] != key:
        raise BudgetStop('saved batch inputs changed')
    if cached and not any(a['purpose'] == purpose for a in guard.state['attempts']):
        raise BudgetStop('saved batch lacks HTTP evidence')
    rows, original_sha = response_rows(guard, model, purpose, question, chunks, prompt)
    seen = {r['chunk_id'] for r in rows}
    missing = [c for c in chunks if c['chunk_id'] not in seen]
    evidence = [original_sha]
    if missing:
        repair = 'repair/' + purpose
        if cached and not any(a['purpose'] == repair for a in guard.state['attempts']):
            raise BudgetStop('saved completed batch lacks repair evidence')
        save(guard.root/'repairs'/path.name, {'original_purpose': purpose,
            'missing_ids': [c['chunk_id'] for c in missing], 'maximum_http_attempts': 1})
        extra, repair_sha = response_rows(guard, model, repair, question, missing, prompt)
        rows += extra
        evidence.append(repair_sha)
    checked = validate_ratings({'ratings': [
        {k: r[k] for k in ('chunk_id', 'relevance', 'quote')} for r in rows]}, chunks)
    by_id = {r['chunk_id']: r for r in checked}
    checked = [by_id[c['chunk_id']] for c in chunks]
    if cached:
        if cached['ratings'] != checked or cached['response_evidence_sha256'] != evidence:
            raise BudgetStop('saved completed ratings/evidence changed')
        return cached
    saved = {'purpose': purpose, 'input_sha256': key, 'response_evidence_sha256': evidence,
             'ratings': checked, 'saved_at_utc': now()}
    save(path, saved)
    return saved


def run(inputs, guard, model, prompt, spec):
    ratings, rankings, timing = {}, {}, {}
    start = time.perf_counter()
    for qid in ('de-1', 'de-3', 'de-4'):
        t = time.perf_counter()
        data = inputs[qid]
        chunks = data['candidates']
        if len(chunks) != spec['expected_candidates'][qid]:
            raise BudgetStop('frozen candidate count differs')
        all_rows = []
        for offset in range(0, len(chunks), 5):
            n = offset // 5
            saved = complete_batch(guard, model, f'regular/{qid}/{n:02d}', data['question'],
                                   chunks[offset:offset+5], prompt, guard.root/'batches'/f'{qid}-{n:02d}.json')
            all_rows.extend(saved['ratings'])
            print(json.dumps({'question': qid, 'batch': n+1,
                'completed_candidates': min(offset+5, len(chunks)), 'budget': guard.totals()}), flush=True)
        ratings[qid] = all_rows
        by_id = {r['chunk_id']: r for r in all_rows}
        ranked = [{**{k: v for k, v in c.items() if k != 'text'}, **by_id[c['chunk_id']], 'rank': n}
                  for n, c in enumerate(rank(chunks, all_rows), 1)]
        rankings[qid] = {'all': ranked, 'top20': ranked[:20]}
        timing[qid] = time.perf_counter()-t
    if sum(map(len, ratings.values())) != 360:
        raise BudgetStop('all 360 candidate occurrences required before gold')
    save(guard.root/'ratings.json', ratings)
    save(guard.root/'rankings.json', rankings)
    save(guard.root/'ranking-context.json', {'method': 'E5a-V2', 'completed_at_utc': now(),
        'gold_loaded': False, 'regular_batches': 73, 'candidate_occurrences': 360,
        'wall_seconds': time.perf_counter()-start, 'question_seconds': timing, 'budget': guard.totals()})
    paths = [guard.root/n for n in ('ratings.json', 'rankings.json', 'ranking-context.json',
             'budget.json', 'model-admission.json', 'frozen-e1-rrf.json', 'input-admission.json',
             'registration.json', 'MODEL_AUTHORIZATION.json', 'prompt.txt', 'run-context.json',
             'configuration-check.json')]
    paths += sorted((guard.root/'http').glob('*.json')) + sorted((guard.root/'batches').glob('*.json'))
    paths += sorted((guard.root/'repairs').glob('*.json'))
    save(guard.root/'ranking-freeze.json', {'status': 'PASS', 'frozen_at_utc': now(),
        'gold_loaded': False, 'method': 'E5a-V2',
        'files_sha256': {str(p.relative_to(guard.root)): digest(p.read_bytes()) for p in paths}})


def main(args):
    if any((args.out/n).exists() for n in ('terminal-status.json', 'ranking-freeze.json', 'evaluation-started.json')):
        raise BudgetStop('terminal/frozen run cannot start new inference')
    spec = json.loads((HERE/'registration.json').read_text())
    prompt = (HERE/'prompt.txt').read_text()
    if digest(prompt.encode()) != spec['prompt_sha256']:
        raise BudgetStop('registered prompt changed')
    raw = args.inputs.read_bytes()
    prior = ROOT/'experiments/e5a'
    expected = json.loads((prior/'results/preflight.json').read_text())['inputs']['candidates_with_text_sha256']
    if digest(raw) != expected:
        raise BudgetStop('candidate inputs changed from E5a preflight')
    auth = json.loads((HERE/'MODEL_AUTHORIZATION.json').read_text())
    admission = json.loads((prior/'MODEL_ADMISSION.json').read_text())
    selection = prior/'quality/model-selection.json'
    if admission['chosen_model'] != spec['model'] or admission['selection_sha256'] != digest(selection.read_bytes()):
        raise BudgetStop('existing snapshot admission/selection differs')
    for name in ('registration.json', 'MODEL_AUTHORIZATION.json', 'prompt.txt'):
        target = args.out/name
        if target.exists() and target.read_bytes() != (HERE/name).read_bytes():
            raise BudgetStop('method changed across recovery')
        target.write_bytes((HERE/name).read_bytes())
    save(args.out/'model-admission.json', admission)
    guard = Guard(args.out, auth, secret=os.environ.get('OI_MODEL_API_KEY', ''))
    for a in guard.state['attempts']:
        if a.get('evidence_sha256') and digest((args.out/a['evidence']).read_bytes()) != a['evidence_sha256']:
            raise BudgetStop('existing paid-attempt evidence changed')
    guard.selected_model = spec['model']
    model = model_for(spec['model'], auth, guard, os.environ)
    # Configuration/price inspection performs no HTTP and precedes all inference.
    save(args.out/'configuration-check.json', {'status': 'PASS', 'checked_at_utc': now(),
        'model': spec['model'], 'prices_usd_per_million_tokens': auth['prices_usd_per_million_tokens']})
    run(json.loads(raw), guard, model, prompt, spec)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    try:
        main(args)
    except Exception as error:
        save(args.out/'terminal-status.json', {'status': 'STOP', 'method': 'E5a-V2',
            'error_type': type(error).__name__, 'reason': str(error), 'stopped_at_utc': now(),
            'gold_comparisons': 0, 'no_fabricated_scores': True})
        raise

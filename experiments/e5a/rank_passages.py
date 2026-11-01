"""The registered E5a ranking, no search, query generation or gold labels."""
import argparse
import json
import os
from pathlib import Path
import time

from budget import BudgetStop, Guard, ROOT, digest, model_for, now, save
from contract import rank, validate_ratings


def messages(question, chunks, prompt):
    return [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': json.dumps({
        'ORIGINAL QUESTION': question, 'CANDIDATES': [{'chunk_id': c['chunk_id'], 'CHUNK TEXT': c['text']} for c in chunks]}, ensure_ascii=False)}]


def complete_batch(guard, model, purpose, question, chunks, prompt, path):
    key = digest(json.dumps({'question': question, 'candidates': chunks}, sort_keys=True, ensure_ascii=False).encode())
    if path.exists():
        saved = json.loads(path.read_text())
        if saved['input_sha256'] != key or saved['ratings'] != validate_ratings({'ratings': [
                {k: row[k] for k in ('chunk_id', 'relevance', 'quote')} for row in saved['ratings']]}, chunks):
            raise BudgetStop('saved successful batch no longer matches frozen inputs')
        if not any(a.get('evidence_sha256') == saved['successful_evidence_sha256'] for a in guard.state['attempts']):
            raise BudgetStop('saved batch lacks durable HTTP evidence')
        return saved
    previous = [a for a in guard.state['attempts'] if a['purpose'] == purpose]
    success = next((a for a in reversed(previous) if a.get('http_status') == 200), None)
    msg = messages(question, chunks, prompt)
    if success is None:
        if previous:
            raise BudgetStop('previous batch attempt has no successful saved response; no blind repetition')
        guard.purpose = purpose
        model.complete(msg)
        success = guard.state['attempts'][-1]
    evidence_path = guard.root / success['evidence']
    if digest(evidence_path.read_bytes()) != success['evidence_sha256']:
        raise BudgetStop('HTTP response evidence changed')
    evidence = json.loads(evidence_path.read_text())
    if evidence['request_body']['messages'] != msg:
        raise BudgetStop('saved HTTP request is for different candidate texts')
    response = json.loads(evidence['response_body'])
    choice = response['choices'][0]
    if choice['finish_reason'] != 'stop':
        raise BudgetStop('truncated/refused model response; no paid repair')
    rows = validate_ratings(json.loads(choice['message']['content']), chunks)
    saved = {'purpose': purpose, 'input_sha256': key, 'successful_evidence_sha256': success['evidence_sha256'],
             'http_attempts': [a['attempt'] for a in guard.state['attempts'] if a['purpose'] == purpose],
             'ratings': rows, 'saved_at_utc': now()}
    save(path, saved)
    return saved


def run(inputs, guard, model, prompt, *, admission):
    ratings, rankings, timing = {}, {}, {}
    start = time.perf_counter()
    for qid in ('de-1', 'de-3', 'de-4'):
        t = time.perf_counter()
        data = inputs[qid]
        chunks = data['candidates']
        all_rows = []
        for offset in range(0, len(chunks), 20):
            n = offset // 20
            saved = complete_batch(guard, model, f'regular/{qid}/{n:02d}', data['question'], chunks[offset:offset+20],
                                   prompt, guard.root / 'batches' / f'{qid}-{n:02d}.json')
            all_rows.extend(saved['ratings'])
            print(json.dumps({'question': qid, 'batch': n+1, 'completed_candidates': min(offset+20, len(chunks)), 'budget': guard.totals()}), flush=True)
        if len(all_rows) != len(chunks):
            raise BudgetStop('incomplete candidate assessment')
        ratings[qid] = all_rows
        by_id = {r['chunk_id']: r for r in all_rows}
        ranked = [{**{k: v for k, v in c.items() if k != 'text'}, **by_id[c['chunk_id']], 'rank': n}
                  for n, c in enumerate(rank(chunks, all_rows), 1)]
        rankings[qid] = {'all': ranked, 'top20': ranked[:20]}
        timing[qid] = time.perf_counter()-t
    if sum(map(len, ratings.values())) != 360:
        raise BudgetStop('all 360 candidate occurrences must be assessed before gold')
    save(guard.root / 'ratings.json', ratings)
    save(guard.root / 'rankings.json', rankings)
    save(guard.root / 'ranking-context.json', {'completed_at_utc': now(), 'admission': admission, 'gold_loaded': False,
        'regular_batches': sum((len(x['candidates'])+19)//20 for x in inputs.values()),
        'candidate_occurrences': 360, 'wall_seconds': time.perf_counter()-start, 'question_seconds': timing,
        'budget': guard.totals()})
    paths = [guard.root / n for n in ('ratings.json', 'rankings.json', 'ranking-context.json', 'budget.json', 'model-selection.json', 'frozen-e1-rrf.json', 'input-admission.json')]
    paths += sorted((guard.root / 'http').glob('*.json')) + sorted((guard.root / 'batches').glob('*.json'))
    save(guard.root / 'ranking-freeze.json', {'status': 'PASS', 'frozen_at_utc': now(), 'gold_loaded': False,
        'files_sha256': {str(p.relative_to(guard.root)): digest(p.read_bytes()) for p in paths}})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    root = Path(__file__).parent
    spec = json.loads((root/'registration.json').read_text())
    prompt = (root/'prompt.txt').read_text()
    if digest(prompt.encode()) != spec['prompt_sha256']:
        raise BudgetStop('registered prompt changed')
    auth = json.loads((root/'MODEL_AUTHORIZATION.json').read_text())
    admission = json.loads((root/'MODEL_ADMISSION.json').read_text())
    selection = json.loads((args.out/'model-selection.json').read_text())
    if admission['selection_sha256'] != digest((args.out/'model-selection.json').read_bytes()) or admission['chosen_model'] != selection['chosen_model']:
        raise BudgetStop('model selection is not the separately committed admission')
    initial = json.loads((args.out/'budget.json').read_text())
    if len(initial['attempts']) == 1 and digest((args.out/'budget.json').read_bytes()) != admission['probe_budget_sha256']:
        raise BudgetStop('committed probe budget changed before regular inference')
    guard = Guard(args.out, auth, secret=os.environ.get('OI_MODEL_API_KEY', ''))
    for a in guard.state['attempts']:
        if a.get('evidence_sha256') and digest((args.out/a['evidence']).read_bytes()) != a['evidence_sha256']:
            raise BudgetStop('existing paid-attempt evidence changed')
    guard.selected_model = admission['chosen_model']
    model = model_for(admission['chosen_model'], auth, guard, os.environ)
    raw = args.inputs.read_bytes()
    expected = json.loads((root/'results/preflight.json').read_text())['inputs']['candidates_with_text_sha256']
    if digest(raw) != expected:
        raise BudgetStop('candidate inputs changed from verified original preflight')
    run(json.loads(raw), guard, model, prompt, admission=admission)

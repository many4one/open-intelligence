"""Exactly one synthetic snapshot POST, then freeze the authorized selection. No gold."""
import argparse
import json
import os
from pathlib import Path

from budget import BudgetStop, Guard, digest, model_for, now, save


def select(auth, guard, env):
    if (guard.root / 'model-selection.json').exists() or guard.state['attempts']:
        raise BudgetStop('probe already attempted; never repeat it')
    guard.purpose = 'probe'
    requested = auth['probe']['model']
    model = model_for(requested, auth, guard, env, probe=True)
    try:
        reply = model.complete(auth['probe']['messages'])
        if reply.finish_reason != 'stop' or json.loads(reply.text) != {'ok': True}:
            raise BudgetStop('synthetic reply malformed; no alias fallback')
        chosen, reason = requested, 'Snapshot synthetic inference succeeded'
    except Exception:
        if len(guard.state['attempts']) != 1:
            raise
        last = guard.state['attempts'][-1]
        evidence = json.loads((guard.root / last['evidence']).read_text())
        try:
            error = json.loads(evidence['response_body'])['error']
        except (KeyError, ValueError):
            raise BudgetStop('probe failed without explicit model-unavailable response') from None
        unavailable = (last.get('http_status') in (400, 404) and error.get('code') == 'model_not_found')
        if not unavailable:
            raise BudgetStop('probe did not establish model unavailability; no alias fallback') from None
        chosen, reason = 'gpt-5.4-mini', 'Snapshot inference returned explicit model_not_found; user authorized alias'
    result = {'selected_at_utc': now(), 'chosen_model': chosen, 'reason': reason,
              'immutable_snapshot': chosen == requested,
              'alias_future_inference_reproducibility_guaranteed': False,
              'authorization_sha256': guard.state['authorization_sha256'],
              'probe_budget_sha256': digest(guard.path.read_bytes()), 'probe_attempts': 1,
              'regular_inference_started': False, 'gold_loaded': False}
    save(guard.root / 'model-selection.json', result)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    auth = json.loads(Path(__file__).with_name('MODEL_AUTHORIZATION.json').read_text())
    guard = Guard(args.out, auth, secret=os.environ.get('OI_MODEL_API_KEY', ''))
    selection = select(auth, guard, os.environ)
    print(json.dumps({'selected_model': selection['chosen_model'], 'budget': guard.totals()}))

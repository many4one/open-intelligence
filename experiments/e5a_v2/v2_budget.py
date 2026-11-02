"""Durable per-HTTP-attempt guard around the existing chat-model adapter."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from open_intelligence.ai.model import ModelConfig, OpenAICompatibleModel, _post


class BudgetStop(RuntimeError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('wb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


class Guard:
    def __init__(self, root, authorization, *, secret='', transport=_post):
        self.root, self.auth, self.secret, self.transport = Path(root), authorization, secret, transport
        cap = Decimal(authorization['maximum_total_usd'])
        if not cap.is_finite() or not 0 < cap <= 2 or not 1 <= authorization['maximum_total_inference_http_attempts'] <= 90:
            raise BudgetStop('invalid authorized global limits')
        if any(not Decimal(p).is_finite() or Decimal(p) <= 0 for p in authorization['prices_usd_per_million_tokens'].values()):
            raise BudgetStop('prices must be explicit positive finite decimals')
        if authorization.get('historical_reported_cost_usd') != '0.014814' or Decimal(authorization['maximum_v2_usd']) > Decimal('1.985186'):
            raise BudgetStop('historical spend/rest budget changed')
        self.path = self.root / 'budget.json'
        self.state = json.loads(self.path.read_text()) if self.path.exists() else {
            'authorization_sha256': digest(json.dumps(authorization, sort_keys=True).encode()), 'attempts': []}
        if self.state['authorization_sha256'] != digest(json.dumps(authorization, sort_keys=True).encode()):
            raise BudgetStop('authorization changed across paid attempts')
        self.purpose = None
        self.selected_model = None
        self.persist()

    def totals(self):
        attempts = self.state['attempts']
        known = sum((Decimal(a.get('reported_cost_usd', '0')) for a in attempts), Decimal(0))
        reserved = sum((Decimal(a['reservation_usd']) for a in attempts if 'reported_cost_usd' not in a), Decimal(0))
        historical = Decimal(self.auth['historical_reported_cost_usd'])
        ceiling = historical + known + reserved
        return {'http_attempts': len(attempts), 'reported_cost_usd': str(known),
                'historical_reported_cost_usd': str(historical), 'total_e5a_reported_cost_usd': str(historical+known),
                'unresolved_reservations_usd': str(reserved), 'total_cost_ceiling_usd': str(ceiling),
                'remaining_budget_usd': str(min(Decimal(self.auth['maximum_total_usd']) - ceiling, Decimal(self.auth['maximum_v2_usd']) - known - reserved)),
                'prompt_tokens': sum(a.get('usage', {}).get('prompt_tokens', 0) for a in attempts),
                'completion_tokens': sum(a.get('usage', {}).get('completion_tokens', 0) for a in attempts),
                'cached_input_tokens': sum(a.get('cached_input_tokens', 0) for a in attempts)}

    def persist(self):
        self.state['totals'] = self.totals()
        save(self.path, self.state)

    def bound(self, body):
        allowed = {'model', 'messages', 'temperature', 'max_tokens', 'max_completion_tokens', 'response_format', 'reasoning_effort'}
        if set(body) - allowed or body.get('model') not in self.auth['allowed_models']:
            raise BudgetStop('unregistered model or request features')
        if self.selected_model and body['model'] != self.selected_model:
            raise BudgetStop('model switch forbidden')
        if not isinstance(body.get('messages'), list) or not body['messages']:
            raise BudgetStop('messages missing')
        if any(set(m) != {'role', 'content'} or m['role'] not in ('system', 'user') or
               not isinstance(m['content'], str) for m in body['messages']):
            raise BudgetStop('only registered text-only messages allowed')
        caps = [body[k] for k in ('max_tokens', 'max_completion_tokens') if k in body]
        if len(caps) != 1 or type(caps[0]) is not int or not 1 <= caps[0] <= 4096:
            raise BudgetStop('completion token cap missing or unbounded')
        limit = 4096
        if body.get('temperature') != 0 or body.get('response_format') != {'type': 'json_object'}:
            raise BudgetStop('temperature 0 and JSON format must be preserved')
        if caps[0] > limit or body.get('reasoning_effort') != 'none':
            raise BudgetStop('unregistered completion or reasoning limit')
        raw = json.dumps(body).encode()
        upper = len(raw) + 8192
        if upper + caps[0] > 400000:
            raise BudgetStop('conservative context bound exceeded')
        prices = self.auth['prices_usd_per_million_tokens']
        cost = (Decimal(upper) * Decimal(prices['input']) + Decimal(caps[0]) * Decimal(prices['output'])) / 1000000
        return upper, caps[0], cost

    def post(self, url, raw, headers, timeout):
        if url != self.auth['endpoint'] or self.purpose is None:
            raise BudgetStop('unregistered endpoint or purpose')
        body = json.loads(raw)
        upper, cap, cost = self.bound(body)
        if len(self.state['attempts']) >= self.auth['maximum_total_inference_http_attempts']:
            raise BudgetStop('90 additional V2 HTTP attempts exhausted')
        if self.purpose == 'probe':
            raise BudgetStop('V2 forbids a new synthetic probe')
        if self.purpose.startswith('repair/') and any(a['purpose'] == self.purpose for a in self.state['attempts']):
            raise BudgetStop('single missing-ID repair HTTP attempt consumed')
        if any(a['state'] == 'RESERVED' for a in self.state['attempts']):
            raise BudgetStop('an interrupted attempt is ambiguous; do not repeat it')
        if cost > Decimal(self.totals()['remaining_budget_usd']):
            raise BudgetStop('insufficient budget before HTTP attempt')
        if self.secret and self.secret in raw.decode():
            raise BudgetStop('credential unexpectedly present in request body')
        n = len(self.state['attempts']) + 1
        rel = f'http/{n:02d}.json'
        evidence = {'attempt': n, 'purpose': self.purpose, 'started_at_utc': now(), 'url': url,
                    'method': 'POST', 'request_body': body, 'request_sha256': digest(raw)}
        save(self.root / rel, evidence)
        item = {'attempt': n, 'purpose': self.purpose, 'evidence': rel, 'model': body['model'], 'state': 'RESERVED',
                'input_tokens_upper_bound': upper, 'output_tokens_cap': cap, 'reservation_usd': str(cost)}
        self.state['attempts'].append(item)
        self.persist()  # Reservation and request are durable BEFORE the network side effect.
        try:
            status, response_headers, response_raw = self.transport(url, raw, headers, timeout)
        except Exception as error:
            evidence.update(ended_at_utc=now(), transport_error_type=type(error).__name__)
            save(self.root / rel, evidence)
            item.update(state='TRANSPORT_ERROR', evidence_sha256=digest((self.root / rel).read_bytes()))
            self.persist()
            raise
        text = response_raw.decode('utf-8', errors='replace')
        if self.secret:
            text = text.replace(self.secret, '[redacted]')
        safe_headers = {k: v for k, v in response_headers.items() if k.lower() in
                        ('date', 'x-request-id', 'openai-processing-ms', 'openai-version', 'content-type')}
        if self.secret:
            safe_headers = {k: str(v).replace(self.secret, '[redacted]') for k, v in safe_headers.items()}
        evidence.update(ended_at_utc=now(), http_status=status, response_headers=safe_headers, response_body=text)
        save(self.root / rel, evidence)
        item.update(state='RESPONSE', http_status=status, evidence_sha256=digest((self.root / rel).read_bytes()))
        self.persist()
        if status == 200:
            try:
                reply = json.loads(text)
                usage = reply['usage']
                p, c = usage['prompt_tokens'], usage['completion_tokens']
                cached = usage.get('prompt_tokens_details', {}).get('cached_tokens', 0)
                if any(type(v) is not int or v < 0 for v in (p, c, cached)) or p > upper or c > cap or cached > p:
                    raise ValueError('invalid or out-of-bound token usage')
                if not isinstance(reply.get('model'), str) or reply['model'] != 'gpt-5.4-mini-2026-03-17':
                    raise ValueError('unexpected reported model')
                prices = self.auth['prices_usd_per_million_tokens']
                actual = (Decimal(p-cached)*Decimal(prices['input']) + Decimal(cached)*Decimal(prices['cached_input']) +
                          Decimal(c)*Decimal(prices['output']))/1000000
            except (KeyError, TypeError, ValueError):
                raise BudgetStop('missing/invalid token or model metadata; full reservation retained') from None
            item.update(usage=usage, cached_input_tokens=cached, reported_cost_usd=str(actual), reported_model=reply['model'])
            self.persist()
        return status, response_headers, response_raw


class ExperimentModel(OpenAICompatibleModel):
    def __init__(self, config, guard, **kwargs):
        super().__init__(config, post=guard.post, **kwargs)
        self._token_param = 'max_completion_tokens'

    def _body(self, messages):
        body = json.loads(super()._body(messages))
        body['reasoning_effort'] = 'none'
        return json.dumps(body).encode()


def configured(authorization, env):
    sys.path.append(str(ROOT/'experiments/e5a'))
    from preflight import model_configuration
    config = model_configuration(env)
    mini = next((m for m in config['configured_models'] if m['model'] == 'gpt-5.4-mini'), None)
    if config['problems'] or not mini or mini['explicit_prices_usd_per_million_tokens'] != ['0.75', '4.5']:
        raise BudgetStop('explicit existing mini model prices/configuration absent or changed')
    if env['OI_MODEL_BASE_URL'].rstrip('/') + '/chat/completions' != authorization['endpoint']:
        raise BudgetStop('endpoint differs from verified standard-price API endpoint')
    return config


def model_for(name, auth, guard, env, *, probe=False, **kwargs):
    if probe or name != 'gpt-5.4-mini-2026-03-17':
        raise BudgetStop('only admitted snapshot, no probes or aliases')
    configured(auth, env)
    cfg = ModelConfig(base_url=env['OI_MODEL_BASE_URL'], model=name, api_key=env['OI_MODEL_API_KEY'],
                      temperature=0.0, max_output_tokens=64 if probe else 4096, timeout=120)
    return ExperimentModel(cfg, guard, **kwargs)

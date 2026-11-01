"""Free GET /models only: inspect the existing configured mini model, never infer."""
import argparse
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from preflight import model_configuration


def inspect(env):
    config = model_configuration(env)
    report = {'status': 'BLOCKED', 'purpose': 'model metadata only', 'inference_requests': 0,
              'metadata_get_requests': 0, 'model_cost_usd': '0.00', 'configuration': config}
    if config['problems']:
        report['reasons'] = config['problems']
        return report
    alias = 'gpt-5.4-mini'
    configured = next((m for m in config['configured_models'] if m['model'] == alias), None)
    if not configured or not configured['explicit_prices_usd_per_million_tokens']:
        report['reasons'] = ['No explicitly priced configured gpt-5.4-mini; no model substitution']
        return report
    endpoint = env['OI_MODEL_BASE_URL'].rstrip('/')
    report['provider_host'] = urllib.parse.urlsplit(endpoint).hostname
    report['configured_alias'] = alias
    report['explicit_prices_usd_per_million_tokens'] = configured['explicit_prices_usd_per_million_tokens']

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    request = urllib.request.Request(endpoint + '/models', method='GET', headers={
        'Accept': 'application/json', 'Authorization': 'Bearer ' + env['OI_MODEL_API_KEY'],
        'User-Agent': 'OpenIntelligence-E5a-input-preflight/1'})
    report['metadata_get_requests'] = 1
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise ValueError('oversized metadata')
            payload = json.loads(raw)
        ids = {r['id'] for r in payload['data'] if isinstance(r, dict) and isinstance(r.get('id'), str)}
        snapshots = sorted(i for i in ids if re.fullmatch(re.escape(alias) + r'-20\d{2}-\d{2}-\d{2}', i))
        report.update(alias_listed=alias in ids, dated_snapshots=snapshots, related_model_ids=sorted(i for i in ids if i.startswith(alias)), http_metadata_access='PASS')
        report['status'] = 'METADATA_READY' if snapshots else 'BLOCKED'
        report['reasons'] = ([] if snapshots else ['No dated snapshot of the configured mini model is listed'])
        # Official OpenAI SDK lists this exact snapshot even when an account's
        # model collection only exposes the alias. GET metadata is not inference.
        snapshot = 'gpt-5.4-mini-2026-03-17'
        report['requested_snapshot'] = snapshot
        report['snapshot_identity_source'] = 'https://github.com/openai/openai-python/blob/main/src/openai/types/shared_params/chat_model.py'
        detail_request = urllib.request.Request(endpoint + '/models/' + urllib.parse.quote(snapshot, safe=''), method='GET', headers={
            'Accept': 'application/json', 'Authorization': 'Bearer ' + env['OI_MODEL_API_KEY'],
            'User-Agent': 'OpenIntelligence-E5a-input-preflight/1'})
        report['metadata_get_requests'] += 1
        with urllib.request.build_opener(NoRedirect).open(detail_request, timeout=30) as response:
            detail_raw = response.read(1024 * 1024 + 1)
            if len(detail_raw) > 1024 * 1024:
                raise ValueError('oversized model detail')
            detail = json.loads(detail_raw)
        report['provider_model_identity'] = {k: detail[k] for k in ('id', 'object', 'created', 'owned_by', 'root', 'parent', 'version') if k in detail}
        if detail.get('id') == snapshot:
            report.update(status='METADATA_READY', reasons=[])
        else:
            report.update(status='BLOCKED', reasons=['Provider did not confirm the requested immutable snapshot identity'])
    except urllib.error.HTTPError as error:
        report['reasons'] = ['Model metadata access failed: HTTP ' + str(error.code)]
    except (OSError, ValueError, KeyError, TypeError):
        report['reasons'] = ['Model metadata unavailable or malformed; no inference probe or model substitution']
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(inspect(os.environ), ensure_ascii=False, indent=2) + '\n')

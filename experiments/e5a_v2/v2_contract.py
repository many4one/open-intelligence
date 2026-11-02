"""E5a's fixed output validation and ranking. No model, search or gold access."""
from decimal import Decimal, InvalidOperation


def positive_price(value):
    try:
        price = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('price missing or invalid') from None
    if not price.is_finite() or price <= 0:
        raise ValueError('explicit positive finite price required')
    return price


def validate_ratings(data, candidates, *, allow_missing=False):
    if not isinstance(data, dict) or set(data) != {'ratings'} or not isinstance(data['ratings'], list):
        raise ValueError('invalid batch schema')
    known = {r['chunk_id']: r for r in candidates}
    if len(known) != len(candidates):
        raise ValueError('duplicate input candidate')
    found, checked = set(), []
    for row in data['ratings']:
        if (not isinstance(row, dict) or set(row) != {'chunk_id', 'relevance', 'quote'} or
                not isinstance(row['chunk_id'], str) or row['chunk_id'] not in known or row['chunk_id'] in found or
                type(row['relevance']) is not int or row['relevance'] not in (0, 1, 2, 3) or
                not isinstance(row['quote'], str)):
            raise ValueError('invalid or duplicated rating')
        found.add(row['chunk_id'])
        source = known[row['chunk_id']]
        high = row['relevance'] >= 2
        verified = bool(row['quote'].strip()) and row['quote'] in source['text']
        if not high and row['quote']:
            raise ValueError('low relevance must have empty quote')
        checked.append({**row, 'evidence_valid': verified if high else None,
                        'effective_relevance': 1 if high and not verified else row['relevance']})
    if not allow_missing and found != set(known):
        raise ValueError('missing candidate ratings')
    return checked


def rank(candidates, ratings):
    by_id = {r['chunk_id']: r for r in ratings}
    if len(by_id) != len(ratings) or set(by_id) != {c['chunk_id'] for c in candidates}:
        raise ValueError('ranking requires every candidate exactly once')
    return sorted(candidates, key=lambda c: (-by_id[c['chunk_id']]['effective_relevance'],
                  c['rrf_rank'], c['sha256'], c['chunk_id']))

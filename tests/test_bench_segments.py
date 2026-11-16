"""Segment invariants and opt-in pipeline compatibility; all model calls mocked."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from open_intelligence.bench import corpus as corpus_module, segments, pipeline, cli, adapters
from open_intelligence.research.pages import DocumentText, Page
from open_intelligence.research.model import ResearchError

ROOT = Path(__file__).resolve().parents[1]


def document(text):
    pages = [Page(i, t, sha256(t.encode()).hexdigest()) for i, t in enumerate(text.split('\f'), 1)]
    view = DocumentText('test', 'a' * 64, pages, 'fixture', None)
    entry, joined = corpus_module.document_entry(view, {'file': 'test.pdf'})
    return corpus_module.CorpusDocument('test', joined, entry, view)


def test_structure_context_and_exact_unicode_offsets():
    doc = document('Titel\n\nAbschnitt Eins\n\nStellungnahme der Behörde\n\nÄnderung am 12. Mai 2026: 42 Euro.\n\n'
                   'Sektor  Privat  Öffentlich\nMio. Euro  12  30\n\n1. Frage zur Entwicklung?\n\n'
                   'Die Aussage geht\fBericht  Seite 2\n\nauf der nächsten Seite weiter.\n\nAbschnitt Zwei\n\nNeuer Inhalt.')
    items = segments.segment(doc)
    assert items == segments.segment(doc)
    assert len({s['id'] for s in items}) == len(items)
    assert {'heading', 'table', 'list_item', 'page_header'} <= {s['type'] for s in items}
    lookup = {s['id']: s for s in items}
    for s in items:
        assert doc.text[s['char_start']:s['char_end']] == s['text']
        assert doc.text.encode()[s['byte_start']:s['byte_end']].decode() == s['text']
        assert all(i in lookup for i in s['context_ids'])
    continuation = next(s for s in items if s['text'].startswith('auf der nächsten'))
    assert any(lookup[i]['text'] == 'Die Aussage geht' for i in continuation['context_ids'])
    number = next(s for s in items if '42 Euro' in s['text'])
    assert any(lookup[i]['text'] == 'Stellungnahme der Behörde' for i in number['context_ids'])
    assert 'Mio. Euro' in next(s['text'] for s in items if s['type'] == 'table')
    assert segments.segment(document(doc.text + ' geändert'))[0]['id'] != items[0]['id']


def test_bounded_batches_no_dropped_targets():
    items = segments.segment(document('\n\n'.join(f'{i}. Ein Absatz mit Daten und Zahlen 2026.' for i in range(15))))
    groups = segments.batches(items, 1600)
    assert [s['id'] for _, targets in groups for s in targets] == [s['id'] for s in items]
    for material, targets in groups:
        assert len(segments.render(material, targets)) <= 1600
        assert all(set(s['context_ids']) <= {m['id'] for m in material} for s in targets)
    with pytest.raises(ResearchError, match='nothing cut'):
        segments.batches(items, 10)


def test_segment_pipeline_and_supplemental_evidence(tmp_path):
    corpus = corpus_module.load(ROOT / 'eval/bench/corpus/bt-cum-8-v1')
    doc = corpus.get('21/7322')
    items = segments.segment(doc)
    source = next(s for s in items if '638 Mio.' in s['text'])
    quote = source['text']
    def reply(messages):
        return json.dumps({'summary': '', 'statements': [{'id': 'A1', 'text': 'Rückstellungen 638 Mio. Euro.',
            'page': source['page'], 'quote': quote, 'supporting_quotes': [
                {'segment_id': source['id'], 'page': source['page'], 'quote': quote},
                {'segment_id': 'invented', 'page': source['page'], 'quote': quote}]}],
            'entities': [], 'relations': [], 'contradictions': []})
    entry = adapters.ModelEntry(key='mock', adapter='mock', model='mock', location='local', context_window=50000)
    adapter = adapters.MockAdapter(entry, reply)
    session = pipeline.Session(adapter, tmp_path, run_id='segments')
    result = pipeline.run_analysis(session, corpus, doc.doc_id, method='analysis-segments')
    assert result['status'] == 'completed'
    assert result['usage']['requests'] == len(result['context']['parts'])
    assert pipeline.estimate(entry, corpus, 'analysis-segments', [doc.doc_id])['requests'] == len(adapter.requests)
    for s in result['output']['statements']:
        assert s['semantic_support'] == 'not_assessed'
        assert s['independent_corroboration'] == 'not_assessed'
        assert not s['supporting_quotes'][1]['evidence']['valid']
        supplied = result['context']['parts'][s['part'] - 1]['supplied_ids']
        assert s['supporting_quotes'][0]['evidence']['valid'] == (source['id'] in supplied)
        assert source['id'] in s['segment_ids']


def test_cli_and_frozen_reference():
    for method in ('analysis-full', 'analysis-structured', 'analysis-segments'):
        args = cli.build_parser().parse_args(['run', '--model', 'mock', '--method', method, '--doc', '21/7322'])
        assert args.method == method
    assert sha256((ROOT / 'eval/bench/reference-v1/reference.jsonl').read_bytes()).hexdigest() == \
        '2f31110952b718882f9d024502c7ff0a6957be09fe210a20fd624958352ff114'


def test_two_pages_support_one_claim_without_joining_quotes(tmp_path):
    doc = document('Erklärung der Behörde\n\nAm 12. Mai 2026 wurden 42 Fälle gemeldet.\f'
                   'Bericht  Seite 2\n\nDie Zahl umfasst auch ungeklärte Fälle.')
    corpus = corpus_module.Corpus(tmp_path, {'representation': 'poppler-layout-pages/v1'}, [doc], 'b' * 64)
    items = segments.segment(doc)
    first = next(s for s in items if '42 Fälle' in s['text'])
    second = next(s for s in items if 'ungeklärte' in s['text'])
    raw = {'summary': '', 'statements': [{'id': 'A', 'text': '42 Fälle am 12. Mai 2026, einschließlich ungeklärter Fälle.',
        'numbers': [{'value': '42', 'unit': 'Fälle', 'meaning': 'gemeldet'}], 'dates': ['12. Mai 2026'],
        'page': 1, 'quote': first['text'], 'supporting_quotes': [
            {'segment_id': second['id'], 'page': 2, 'quote': second['text']}]}],
        'entities': [], 'relations': [], 'contradictions': []}
    from open_intelligence.bench import validate
    output = segments.normalize(raw)
    output['statements'][0]['part'] = 1
    validate.validate_output(output, corpus, default_doc=doc.doc_id)
    segments.attach_evidence(output, corpus, doc, items, {1: {s['id'] for s in items}})
    statement = output['statements'][0]
    assert statement['evidence']['valid'] and statement['supporting_quotes'][0]['evidence']['valid']
    assert statement['evidence']['pages'] == [1]
    assert statement['supporting_quotes'][0]['evidence']['pages'] == [2]
    assert statement['dates'] == ['12. Mai 2026'] and statement['numbers'][0]['value'] == '42'
    assert statement['semantic_support'] == 'not_assessed'


def test_question_and_answer_are_not_split_at_batch_boundary():
    doc = document('Ein vorausgehender Absatz.\n\n1. Wie hoch ist der Betrag?\n\nDer Betrag beträgt 42 Euro.\n\n'
                   'Ein abschließender Absatz.')
    items = segments.segment(doc)
    question = next(s for s in items if s['type'] == 'list_item')
    answer = next(s for s in items if '42 Euro' in s['text'])
    for _, targets in segments.batches(items, 1100):
        ids = {s['id'] for s in targets}
        assert (question['id'] in ids) == (answer['id'] in ids)

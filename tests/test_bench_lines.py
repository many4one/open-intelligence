"""Experimental method analysis-lines: line ids, code-cut evidence, rejected references; model calls mocked."""
from hashlib import sha256
import json
from pathlib import Path

from open_intelligence.bench import adapters, cli, corpus as corpus_module, lines, metrics, pipeline
from open_intelligence.research.pages import DocumentText, Page

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'eval/bench/corpus/bt-cum-8-v1'


def document(text, doc_id='test'):
    pages = [Page(i, t, sha256(t.encode()).hexdigest()) for i, t in enumerate(text.split('\f'), 1)]
    view = DocumentText(doc_id, 'a' * 64, pages, 'fixture', None)
    entry, joined = corpus_module.document_entry(view, {'file': 'test.pdf'})
    return corpus_module.CorpusDocument(doc_id, joined, entry, view)


def small_corpus(tmp_path, doc):
    return corpus_module.Corpus(tmp_path, {'representation': 'poppler-layout-pages/v1'}, [doc], 'b' * 64)


TEXT = ('Kopf  Seite 1\n\n   Erklärung der Behörde\nÄnderung am 12. Mai 2026: 42 Fälle,\n'
        '  davon 7 ungeklärt.\n\n   Sektor   Öffentlich   Privat\n   Anzahl     12          30\f'
        'Kopf  Seite 2\n\nDie Zahl umfasst auch\nFälle aus 2025.\n' + 'Wort ' * 80)


def test_line_ids_are_exact_stable_and_change_with_the_text():
    doc = document(TEXT)
    items = lines.lines(doc)
    assert items == lines.lines(doc)
    assert [line['id'] for line in items] == [f'L{i}' for i in range(1, len(items) + 1)]
    encoded = doc.text.encode()
    for line in items:
        text = doc.text[line['char_start']:line['char_end']]
        assert text and text == text.strip() and '\n' not in text
        assert encoded[line['byte_start']:line['byte_end']].decode() == text
        assert doc.page_of_char(line['char_start']) == line['page']
        assert line['char_end'] - line['char_start'] <= lines.MAX_LINE_CHARS
    assert [line['page'] for line in items].count(2) == 5          # 'Wort ' * 80 is split into two ids
    assert lines.lines(document(TEXT.replace('42', '43')))[0]['uid'] != items[0]['uid']


def test_render_keeps_layout_and_shows_every_id_once():
    doc = document(TEXT)
    items = lines.lines(doc)
    rendered = lines.render(doc, items)
    assert [row.split('|')[0] for row in rendered.splitlines() if row.startswith('L')] == [i['id'] for i in items]
    assert 'L3|    Sektor   Öffentlich   Privat' not in rendered
    assert 'L5|    Sektor   Öffentlich   Privat' in rendered           # indentation shown, not part of the line
    assert '=== Dokument test | PDF-Seite 2 ===' in rendered
    assert '\n\n' in rendered                                        # blank lines kept, without id


def test_invalid_references_are_rejected_and_counted_by_reason():
    items = lines.lines(document(TEXT))
    assert lines.check_range({'from': 'L2', 'to': 'L3'}, items)['valid']
    assert lines.check_range({'from': 'L2', 'to': 'L2'}, items)['lines'] == [2, 2]
    for raw, reason in (({'from': '2', 'to': 'L3'}, 'malformed'), ({'from': 2, 'to': 3}, 'malformed'),
                        ('L2-L3', 'malformed'), ({'from': 'L2'}, 'malformed'),
                        ({'from': 'L2', 'to': 'L99'}, 'unknown_line'), ({'from': 'L0', 'to': 'L1'}, 'unknown_line'),
                        ({'from': 'L4', 'to': 'L2'}, 'reversed'), ({'from': 'L1', 'to': 'L9'}, 'too_many_lines')):
        check = lines.check_range(raw, items)
        assert not check['valid'] and check['reason'] == reason, raw


def test_a_range_across_a_page_break_becomes_one_exact_piece_per_page(tmp_path):
    doc = document(TEXT)
    corpus, items = small_corpus(tmp_path, doc), lines.lines(doc)
    last_on_1 = max(i['number'] for i in items if i['page'] == 1)
    item = {'evidence_lines': [{'from': f'L{last_on_1}', 'to': f'L{last_on_1 + 2}'}]}
    lines.attach(item, corpus, doc, items)
    assert [p['page'] for p in item['evidence_pieces']] == [1, 2]
    for piece in item['evidence_pieces']:
        assert piece['bytes_identical'] and piece['page_matches_position']
        assert doc.text[piece['char_start']:piece['char_end']] == piece['text'] and '\f' not in piece['text']
        assert piece['independent_check']['status'] == 'exact'
    assert item['evidence']['valid'] and item['evidence']['pages'] == [1, 2] and item['evidence']['page_break']
    assert item['quote'] == item['evidence_pieces'][0]['text'] and item['page'] == 1
    assert item['semantic_support'] == 'not_assessed' and item['independent_corroboration'] == 'not_assessed'


def test_one_invalid_range_rejects_the_whole_item_nothing_is_repaired(tmp_path):
    doc = document(TEXT)
    corpus, items = small_corpus(tmp_path, doc), lines.lines(doc)
    item = {'evidence_lines': [{'from': 'L3', 'to': 'L4'}, {'from': 'L4', 'to': 'L999'}]}
    lines.attach(item, corpus, doc, items)
    assert not item['evidence']['valid'] and item['evidence']['status'] == 'invalid_line_reference'
    assert item['evidence_pieces'] == [] and item['quote'] == '' and item['page'] is None
    assert [c['reason'] for c in item['line_checks']] == [None, 'unknown_line']
    empty = {'evidence_lines': []}
    lines.attach(empty, corpus, doc, items)
    assert empty['evidence']['status'] == 'no_line_reference'
    many = {'evidence_lines': [{'from': 'L3', 'to': 'L3'}] * (lines.MAX_RANGES + 1)}
    lines.attach(many, corpus, doc, items)
    assert many['line_checks'][-1]['reason'] == 'too_many_ranges' and not many['evidence']['valid']


def test_schema_puts_evidence_first_and_summary_last():
    schema = lines.response_schema()
    assert list(schema['properties']) == ['statements', 'entities', 'relations', 'contradictions', 'summary']
    statement = schema['properties']['statements']['items']['properties']
    assert list(statement)[0] == 'evidence_lines' and 'quote' not in statement and 'page' not in statement
    assert schema['properties']['statements']['items']['required'] == list(statement)


def test_pipeline_with_mock_model(tmp_path):
    corpus = corpus_module.load(CORPUS)
    doc = corpus.get('21/7322')
    items = lines.lines(doc)
    by_text = {doc.text[i['char_start']:i['char_end']]: i['id'] for i in items}
    first = next(i for t, i in by_text.items() if t.startswith('Nach den Ergebnissen der Bafin-Abfrage'))
    last = next(i for t, i in by_text.items() if t.startswith('in Höhe von 638 Mio. Euro'))
    seen = []

    def reply(messages):
        seen.append(messages)
        return json.dumps({'statements': [
            {'id': 'A1', 'evidence_lines': [{'from': first, 'to': last}], 'text': 'Rückstellungen von 638 Mio. Euro.',
             'speaker': 'government', 'numbers': [{'value': '638 Mio. Euro', 'unit': 'EUR', 'meaning': 'Rückstellungen'}]},
            {'id': 'A2', 'evidence_lines': [{'from': 'L900', 'to': 'L901'}], 'text': 'Erfunden.'},
            {'id': 'A3', 'evidence_lines': [], 'text': 'Ohne Beleg.'}],
            'entities': [{'name': 'Bafin', 'type': 'authority', 'role': 'Aufsicht', 'evidence_lines': [{'from': first, 'to': first}]}],
            'relations': [], 'contradictions': [], 'summary': 'Frei formuliert: 638 Mio. Euro und 999 Fälle.'})
    entry = adapters.ModelEntry(key='mock', adapter='mock', model='mock', location='local', context_window=50000)
    session = pipeline.Session(adapters.MockAdapter(entry, reply), tmp_path, run_id='lines')
    record = pipeline.run_analysis(session, corpus, doc.doc_id, method='analysis-lines')
    assert record['status'] == 'completed' and record['usage']['requests'] == 1
    user = seen[0][-1]['content']
    assert f'{first}| ' in user and 'PDF-Seite 4' in user
    assert seen[0][0]['content'] == pipeline.prompt('analysis_lines')
    statements = {s['id']: s for s in record['output']['statements']}
    a1 = statements['A1']
    assert a1['evidence']['valid'] and a1['evidence']['status'] == 'exact' and a1['page'] == 4
    assert doc.text.encode()[a1['evidence']['byte_start']:a1['evidence']['byte_end']].decode() == a1['quote']
    assert '638 Mio. Euro' in a1['quote']
    assert statements['A2']['evidence']['status'] == 'invalid_line_reference'
    assert statements['A3']['evidence']['status'] == 'no_line_reference'
    checks = record['checks']
    assert (checks['items'], checks['accepted'], checks['rejected'], checks['no_reference']) == (4, 2, 1, 1)
    assert checks['invalid_ranges']['unknown_line'] == 1 and checks['valid'] == 2
    assert checks['pieces'] == checks['pieces_exact'] == checks['pieces_independently_exact'] == 2
    assert record['output']['summary_status'] == lines.SUMMARY_STATUS
    assert record['lines']['text_sha256'] == doc.entry['text_sha256'] and record['lines']['lines'] == len(items)
    score = metrics.score(record, metrics.load_reference(ROOT / 'eval/bench/reference-v1/reference.jsonl'))
    assert {r['reference_id']: r['status'] for r in score['coverage']['rows']}['S45'] == 'covered'
    assert pipeline.estimate(entry, corpus, 'analysis-lines', [doc.doc_id])['requests'] == 1


def test_cli_offers_the_method_and_existing_methods_are_unchanged():
    args = cli.build_parser().parse_args(['run', '--model', 'mock', '--method', 'analysis-lines', '--doc', '21/7322'])
    assert args.method == 'analysis-lines'
    assert pipeline.ANALYSIS_METHODS[:3] == ('analysis-full', 'analysis-structured', 'analysis-segments')
    assert sha256(pipeline.prompt('analysis').encode()).hexdigest() == \
        'd6567ca4c91423b7fb5b67f57f9d3e68944878e8b3eab25c7c12f704921b5a3a'

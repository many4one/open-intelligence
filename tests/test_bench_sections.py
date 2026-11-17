"""Experimental method analysis-sections: sections, context kept apart from evidence; model calls mocked."""
from hashlib import sha256
import json
from pathlib import Path
import re

import pytest

from open_intelligence.bench import adapters, cli, corpus as corpus_module, lines, pipeline, sections, segments
from open_intelligence.research.model import ResearchError
from open_intelligence.research.pages import DocumentText, Page

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / 'eval/bench/corpus/bt-cum-8-v1'


def document(text, doc_id='test'):
    pages = [Page(i, t, sha256(t.encode()).hexdigest()) for i, t in enumerate(text.split('\f'), 1)]
    view = DocumentText(doc_id, 'a' * 64, pages, 'fixture', None)
    entry, joined = corpus_module.document_entry(view, {'file': 'test.pdf'})
    return corpus_module.CorpusDocument(doc_id, joined, entry, view)


def plan_of(doc, budget=sections.SECTION_BUDGET):
    items = lines.lines(doc)
    return items, sections.sections(doc, segments.segment(doc), items, budget)


def test_every_line_is_a_target_exactly_once_and_context_is_separate():
    corpus = corpus_module.load(CORPUS)
    for doc in corpus.documents:
        items, plan = plan_of(doc)
        targets = [n for s in plan for n in s['target_lines']]
        assert sorted(targets) == [i['number'] for i in items]
        for s in plan:
            assert not set(s['target_lines']) & set(s['context_lines'])
        assert plan == plan_of(doc)[1]
    items, plan = plan_of(corpus.get('21/7322'))
    assert all(set(range(1, sections.HEAD_LINES + 1)) <= set(s['context_lines']) | set(s['target_lines']) for s in plan)


def test_batches_options_keep_the_default():
    items = segments.segment(document('\n\n'.join(f'{i}. Ein Absatz mit Daten und Zahlen 2026.' for i in range(15))))
    assert segments.batches(items, 1600) == segments.batches(items, 1600, size=None)
    with pytest.raises(ResearchError):
        segments.batches(items, 10)
    single = segments.batches(items, 10, allow_oversized=True)
    assert [s['id'] for _, t in single for s in t] == [s['id'] for s in items]
    by_text = segments.batches(items, 80, size=lambda material, targets: sum(len(t['text']) for t in targets))
    assert all(sum(len(t['text']) for t in targets) <= 80 or len(targets) == 1 for _, targets in by_text)


def test_render_marks_context_section_and_gaps():
    doc = document('Kopf\n\nErste Überschrift\n\nEin Absatz mit 42 Fällen.\n\n' + '\n\n'.join(
        f'Weiterer Absatz Nummer {i} mit Inhalt und noch etwas mehr Text.' for i in range(60)))
    items, plan = plan_of(doc, budget=400)
    later = plan[-1]
    text = sections.render(doc, items, later)
    context, section = text.split('<<<ABSCHNITT ANFANG>>>')
    assert '<<<KONTEXT ANFANG>>>' in context and '[…]' in context
    assert re.findall(r'^(L\d+)\|', section, re.M) == [f'L{n}' for n in later['target_lines']]
    assert re.findall(r'^(L\d+)\|', context, re.M) == [f'L{n}' for n in later['context_lines']]


def test_evidence_must_lie_in_the_section_and_context_stays_context(tmp_path):
    doc = document('Kopf\n\nErste Überschrift\n\nEin Absatz mit 42 Fällen.\n\n' + '\n\n'.join(
        f'Weiterer Absatz Nummer {i} mit Inhalt und noch etwas mehr Text.' for i in range(60)))
    corpus = corpus_module.Corpus(tmp_path, {'representation': 'poppler-layout-pages/v1'}, [doc], 'b' * 64)
    items, plan = plan_of(doc, budget=400)
    section = plan[-1]
    target, context = section['target_lines'][0], section['context_lines'][-1]
    supplied = set(section['target_lines']) | set(section['context_lines'])
    gap = min(n for n in section['context_lines'] if n + 1 not in supplied)      # range across unseen lines
    output = sections.normalize({'statements': [
        {'id': 'A1', 'text': 'Gültig.', 'category': 'demand', 'negated': True, 'actor': '', 'qualifications': ['nur teilweise'],
         'evidence_lines': [{'from': f'L{target}', 'to': f'L{target}'}],
         'context_lines': [{'from': f'L{context}', 'to': f'L{context}'}, {'from': f'L{gap}', 'to': f'L{gap + 1}'}]},
        {'id': 'A2', 'text': 'Beleg im Kontext.', 'evidence_lines': [{'from': f'L{context}', 'to': f'L{context}'}]}],
        'entities': [], 'relations': []})
    from collections import Counter
    counts = Counter()
    sections.attach(output, corpus, doc, items, section, counts)
    good, bad = output['statements']
    assert good['evidence']['valid'] and [p['page'] for p in good['evidence_pieces']] == [1]
    assert good['category'] == 'demand' and good['negated'] is True and good['qualifications'] == ['nur teilweise']
    assert good['text_status'] == sections.TEXT_STATUS and good['section'] == section['index']
    assert len(good['context_pieces']) == 1 and good['context_pieces'][0]['role'] == 'context, not evidence'
    assert good['context_pieces'][0]['line_from'] == f'L{context}'
    assert all(p['line_from'] != f'L{context}' for p in good['evidence_pieces'])
    assert [c['reason'] for c in good['context_checks']] == [None, 'not_supplied']
    assert not bad['evidence']['valid'] and bad['line_checks'][0]['reason'] == 'not_supplied'
    summary = sections.summarize(counts, plan)
    assert summary['invalid_ranges']['not_supplied'] == 1 and summary['context_ranges_invalid'] == 1
    assert summary['accepted'] == 1 and summary['rejected'] == 1


def test_pipeline_with_mock_model(tmp_path):
    corpus = corpus_module.load(CORPUS)
    doc = corpus.get('21/7322')
    seen = []

    def reply(messages):
        seen.append(messages)
        section = messages[-1]['content'].split('<<<ABSCHNITT ANFANG>>>')[1]
        first = re.search(r'^(L\d+)\|', section, re.M).group(1)
        return json.dumps({'statements': [{'id': 'A1', 'evidence_lines': [{'from': first, 'to': first}],
                                           'context_lines': [], 'text': 'Erste Zeile.', 'category': 'other',
                                           'speaker': 'unknown', 'actor': '', 'negated': False, 'qualifications': [],
                                           'entities': [], 'numbers': [], 'dates': [], 'uncertainty': 'none'}],
                           'entities': [{'name': 'Bafin', 'type': 'authority', 'role': 'x',
                                         'evidence_lines': [{'from': 'L1', 'to': 'L1'}]}], 'relations': []})
    entry = adapters.ModelEntry(key='mock', adapter='mock', model='mock', location='local', context_window=50000)
    session = pipeline.Session(adapters.MockAdapter(entry, reply), tmp_path, run_id='sections')
    record = pipeline.run_analysis(session, corpus, doc.doc_id, method='analysis-sections')
    plan = record['sections']['plan']
    requested = [s for s in plan if not s['skipped']]
    assert record['status'] == 'completed' and record['usage']['requests'] == len(requested) == len(seen)
    assert all(m[0]['content'] == pipeline.prompt('analysis_sections') for m in seen)
    statements = record['output']['statements']
    assert [s['id'] for s in statements] == [f"S{s['index']}-A1" for s in requested]
    assert all(s['evidence']['valid'] and s['semantic_support'] == 'not_assessed' for s in statements)
    assert record['output']['summary'] == '' and 'no summary' in record['output']['summary_status']
    checks = record['checks']
    assert checks['sections_requested'] == len(requested) and checks['by_kind']['statements']['accepted'] == len(requested)
    # L1 belongs to the first section only: elsewhere it is context, so the entity is rejected there
    assert checks['by_kind']['entities']['accepted'] == 1
    assert checks['invalid_ranges']['not_supplied'] == len(requested) - 1
    assert pipeline.estimate(entry, corpus, 'analysis-sections', [doc.doc_id])['requests'] == len(requested)


def test_cli_and_unchanged_existing_prompts():
    # the analysis-lines baseline: same prompt and same rendered input as in the stored comparison runs
    assert sha256(pipeline.prompt('analysis_lines').encode()).hexdigest() == \
        'f80504b464cead8c5cc27a5485811e1207f35e6019a40e8bccdb1c7fc165b636'
    doc = corpus_module.load(CORPUS).get('21/7322')
    user = f"<<<DOKUMENT ANFANG>>>\n{lines.render(doc, lines.lines(doc))}<<<DOKUMENT ENDE>>>\nGib jetzt das JSON-Objekt zurück."
    assert sha256(user.encode()).hexdigest() == 'c53f5af1221b4b017f4ff36b8c6b1bbefd9022b69a92e1eb4786e032be9733a4'
    args = cli.build_parser().parse_args(['run', '--model', 'mock', '--method', 'analysis-sections', '--doc', '21/7322'])
    assert args.method == 'analysis-sections'
    assert sha256(pipeline.prompt('analysis').encode()).hexdigest() == \
        'd6567ca4c91423b7fb5b67f57f9d3e68944878e8b3eab25c7c12f704921b5a3a'
    schema = sections.response_schema()
    assert list(schema['properties']) == ['statements', 'entities', 'relations']
    assert list(schema['properties']['statements']['items']['properties'])[:2] == ['evidence_lines', 'context_lines']

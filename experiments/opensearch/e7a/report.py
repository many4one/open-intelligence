"""Generate concrete E7a report from measured files only, with no retrieval."""
import json
from pathlib import Path
from common import write

OUT=Path('work/e7a/output')
def main():
    c=OUT/'compact';m=json.load(open(c/'metrics.json'));docs=json.load(open(c/'documents.json'))
    audit=json.load(open(c/'docling-audit.json'));spans=json.load(open(c/'gold-spans.json'))
    lines=['# E7a: Original-PDF-Extraktion', '',
        f"Grundgesamtheit: 8 Bundestagsdokumente, {m['gold_unique_spans']} bestätigte eindeutige Goldstellen, {m['span_question_pairs']} Span-Frage-Paare. Mehrfach verwendete Stellen zählen einmal.", '',
        f"Tatsächlich verfügbare, MD5-/SHA-geprüfte Originale: {m['available_originals']}/8. Vor Beschaffung: 0/8 PDFs, 8/8 verifizierte DIP-Textoriginale (Inventarlauf 41462031063).", '',
        'A = Poppler -layout; B = OpenSearch ingest-attachment/Tika, indexed_chars=-1; C = unveränderte Docling-Standardprojektion ohne OCR. Keine Suche, kein Chunking oder E7b.', '',
        '| Methode | verarbeitete Dokumente | gemessene Goldstellen | Wortlaut L0–L3 / 96 | exakt L0 / 96 | nur normalisiert / 96 | eindeutige Seitenreferenz / 96 | mehrdeutig | nur native Tabellenzeile |',
        '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for method,a in m['methods'].items():lines.append('| '+' | '.join([method,f"{a['successful_documents']}/8",f"{a['measured_spans']}/96",f"{a['wording_found']}/96",f"{a['exact_L0']}/96",f"{a['normalized_only']}/96",f"{a['unique_page_reference']}/96",str(a['ambiguous']),str(a['native_table_row_only'])])+' |')
    lines += ['', 'L0–L3 sind die bestehenden streng zahlenbegrenzten Goldregeln; L1–L3 sind kein exakter Wortlaut. L3/mehrdeutige Treffer bleiben manuell zu prüfen. Tika-Gesamttext erhält keine erfundenen Seiten. Tabellencell-/Zeileninhalt ist von serialisiertem Wortlaut getrennt.', '',
              '## Dokumente, Struktur und Ressourcen', '',
              '| Dokument | Methode | Status | Textzeichen | Seiten | Headings / Tabellen / Listen | Wall s | CPU s | Self-RSS MiB | Worker-cgroup-Peak MiB |',
              '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for d in docs:
        for method,x in d['methods'].items():
            r=x.get('resources') or {}
            fmt=lambda k: f'{r[k]:.3f}' if r.get(k) is not None else 'not_measured'
            mem=lambda k:f'{r[k]/2**20:.2f}' if r.get(k) is not None else 'not_measured'
            lines.append('| '+' | '.join([d['doc_id'],method,x['status'],str(x['text_characters']),str(x['pages']),'/'.join(str(x[k]) for k in ('headings','tables','lists')),fmt('wall_seconds'),fmt('cpu_seconds_self_and_children'),mem('peak_rss_self_bytes'),mem('worker_cgroup_peak_bytes')])+' |')
    lines += ['', 'A-Zeiten enthalten beide Lesarten und BBox-/Tagged-Diagnostik. B-Worker-RSS schließt die JVM aus; Server-cgroup-Stichproben und CPU-Deltas sind in den Dispatcher-Dateien gesichert, kumulierte Peaks sind nicht pro Original isoliert. C lädt je Original im eigenen Prozess die Modelle. Quoten: 2 CPUs; tools 512 MiB, C 4 GiB, Tika 2 GiB/768 MiB Heap. Kein Hostport, interne Runtime-Netze. Keine Latenzverteilung oder Goldoptimierung.', '',
        '## Kritische Codeprüfung an denselben Konvertierungen', '',
        'Die Standardprojektion bleibt unverändert. Native Docling-Items, die durch _SKIP_LABELS oder den Default-Iterator nicht erscheinen, sind separat dokumentiert. page_footer bedeutet nicht automatisch irrelevanter Inhalt. Alle Provenienzen bleiben im nativen Export; Default-Block.page übernimmt nur prov[0].page_no.', '']
    for did,a in audit.items():
        loss=[i for i in a['items'] if i['content_loss_warning']]
        multi=a['multi_page_emitted_items']
        lines.append(f"- {did}: {len(loss)} ausgelassene Textitems ohne strengen Artefaktnachweis; {len(multi)} emittierte Items mit mehreren nativen Seiten. Native Seiten {a['all_native_pages']}; Default-Seiten {a['default_first_pages']}.")
        for item in loss[:3]:lines.append('  Beispiel '+item['label']+' '+str(item['all_pages'])+': '+item['text'][:350].replace('\n',' '))
    lines += ['', '## Konkrete Goldabweichungen (vollständige 96 Einzelzeilen in gold-spans.json)', '']
    shown=0
    for row in spans:
        statuses={method:x.get('found',False) for method,x in row['methods'].items()}
        if len(set(statuses.values()))>1 or row['pdf_reference'].get('status')!='verified':
            lines.append('- '+row['span_id']+' '+row['doc_id']+': '+json.dumps({method:{k:x.get(k) for k in ('found','level','page_status','interpretation')} for method,x in row['methods'].items()},ensure_ascii=False))
            shown+=1
            if shown==15:break
    lines += ['', '## Entscheidung und Empfehlung für E7b', '']
    candidates={method:a for method,a in m['methods'].items() if a['successful_documents']==8 and a['measured_spans']==96}
    if m['available_originals']!=8 or not candidates:
        lines += ['**No-Go für E7b:** Quellen- oder Methodenabdeckung erlaubt keinen vollständigen belegten Vergleich. Blocker und unverfälschte Coverage stehen in setup.json, smoke-gates.json und den Einzelresultaten.']
    else:
        best=max(candidates,key=lambda k:(candidates[k]['wording_found'],candidates[k]['unique_page_reference']))
        lines += [f'Vorläufiger Kandidat nach nachgewiesenem Wortlaut und anschließend Seitenreferenzen: **{best}**. Das ist eine E7b-Eingabeempfehlung für diese acht bekannten Dokumente, keine Produktivfreigabe und kein allgemeiner Extraktionssieger. Strukturqualität, Tabellen und konkrete Auslassungen sind separat zu berücksichtigen; der Abschlussbericht im PR begründet die Wahl anhand der Einzelbefunde.']
    lines += ['', 'Ein Nichtfund bei einem Extraktor trotz unabhängigem PDF-Textlayerfund ist ein Hinweis auf Extraktor-/Reihenfolgeverlust. Ein nativer Tabellenzeilenfund bei fehlendem serialisiertem Match ist Struktur-/Serialisierungsverlust, kein belegter Zellinhaltsverlust. DIP-vs-PDF-Unterschiede stehen separat je Stelle. Nicht bewiesen sind semantische Gleichwertigkeit, Wahrheit sowie spätere Chunking-/Retrievalqualität. Keine Fußnoten werden automatisch als irrelevant gelöscht.', '',
        'Vollständige öffentlich freigegebene maschinelle Ableitungen, native Exporte, offizielle unveränderte PDFs und Ressourcen liegen im gesonderten Experiment-Prerelease mit SHA-256 (release.json). Kompakte Messungen, Goldzeilen und Audit liegen dauerhaft im Branch. Kein Vertrauen allein auf Actions-Artefakte. Attribution: Deutscher Bundestag/Bundesrat – DIP, jeweilige BT-Drucksache; Extrakte sind ausdrücklich maschinelle Ableitungen.', '',
        'Produktivcode, Goldstandard und alte Chunkidentitäten unverändert. E6 nicht gemergt. Nach E7a stoppen; kein E7b und kein Merge.']
    (c/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    print('\n'.join(lines[:16]))

if __name__=='__main__':main()

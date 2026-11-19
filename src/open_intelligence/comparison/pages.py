"""Self-contained HTML for a comparison result: an overview and one side-by-side page per pair.

No external resources, no script: the pages work offline from the file system and print
well. All source text is escaped; links are http(s) only. Inside a shared passage the words
that differ between the two texts are marked; passages that consist only of references
between legal provisions are folded away (they are listed, not hidden from view).
"""

from __future__ import annotations

import html
import json
from difflib import SequenceMatcher
from pathlib import Path

from open_intelligence.documents import reuse

CONTEXT_CHARS = 180
STYLE = """
:root{--bg:#fbfaf7;--fg:#1f2328;--muted:#5f6670;--line:#d8d4cc;--card:#fff;--same:#e8f1e6;--diff:#f9d9a8;
--del:#f3c1c1;--accent:#2d5f8b}
@media (prefers-color-scheme:dark){:root{--bg:#16181b;--fg:#e6e3dc;--muted:#a0a6ad;--line:#33373c;
--card:#1e2125;--same:#203424;--diff:#5a4220;--del:#5a2626;--accent:#8fb8de}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1200px;margin:0 auto;padding:24px 16px 64px}h1{font-size:1.6rem;margin:.2em 0}
h2{font-size:1.15rem;margin:2em 0 .6em}a{color:var(--accent)}.muted{color:var(--muted)}
.note{border-left:4px solid var(--accent);background:var(--card);padding:10px 14px;margin:16px 0}
table{border-collapse:collapse;width:100%;background:var(--card)}th,td{border:1px solid var(--line);
padding:6px 8px;text-align:left;vertical-align:top}th{font-weight:600}
td.cell a{display:block;text-decoration:none}td.empty{color:var(--muted);text-align:center}
.match{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:12px 14px;margin:16px 0}
.match h3{font-size:1rem;margin:0 0 6px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.cols>div{min-width:0}.cols h4{font-size:.85rem;margin:0 0 4px;color:var(--muted);font-weight:600}
.text{overflow-wrap:anywhere}.ctx{color:var(--muted)}.same{background:var(--same)}
mark{background:var(--diff);color:inherit;padding:0 1px}.text .same mark{background:var(--diff)}
.loc{font-size:.85rem;color:var(--muted);margin-top:6px}.badge{font-size:.8rem;border:1px solid var(--line);
border-radius:10px;padding:1px 8px;margin-left:6px;color:var(--muted)}details{margin:24px 0}
.fulltext{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--card);border:1px solid var(--line);
padding:14px;font-size:.95rem}.pagebreak{display:block;margin:14px 0;padding-top:6px;border-top:1px dashed var(--line);
color:var(--muted);font-size:.8rem}
.st-new{background:var(--same)}.st-changed{background:var(--diff)}.st-gone{color:var(--muted);text-decoration:line-through}
del{background:var(--del);text-decoration:line-through}.scroll{overflow-x:auto}
@media (max-width:760px){.cols{grid-template-columns:1fr}}
@media print{.match{break-inside:avoid}}
"""


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _link(url: str | None, label: str, page: int | None = None) -> str:
    if not url or not url.startswith(("https://", "http://")):
        return _e(label)
    if page and url.lower().split("?")[0].endswith(".pdf"):
        url = f"{url}#page={page}"
    return f'<a href="{_e(url)}">{_e(label)}</a>'


def _text_name(key: str) -> str:
    return f"text-{key}.html"


def _local(doc: dict, anchor: int | None = None) -> str:
    """The document's label, linked to its locally stored text, plus the outside source."""
    target = _text_name(doc["key"]) + (f"#c{anchor}" if anchor is not None else "")
    return f'<a href="{_e(target)}">{_e(doc["label"])}</a>'


def _source_link(doc: dict, page: int | None = None) -> str:
    link = _link(doc.get("link"), "Quelle", page)
    return f' <span class="muted">({link})</span>' if link != "Quelle" else ""


def _page(title: str, body: str) -> str:
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{_e(title)}</title>'
            f"<style>{STYLE}</style></head><body><main>{body}</main></body></html>\n")


def _marked(text: str, changed: set[int], tokens: list) -> str:
    """``text`` with the tokens whose indices are in ``changed`` wrapped in <mark>."""
    out, position = [], 0
    for index, token in enumerate(tokens):
        out.append(_e(text[position:token.start]))
        word = _e(text[token.start:token.end])
        out.append(f"<mark>{word}</mark>" if index in changed else word)
        position = token.end
    out.append(_e(text[position:]))
    return " ".join("".join(out).split())


def _sides(a: str, b: str) -> tuple[str, str]:
    """Both passages with the differing words marked (token alignment, as in ``reuse``)."""
    ta, tb = reuse.tokens(a), reuse.tokens(b)
    changed_a, changed_b = set(), set()
    for op, a0, a1, b0, b1 in SequenceMatcher(None, [t.norm for t in ta], [t.norm for t in tb],
                                              autojunk=False).get_opcodes():
        if op != "equal":
            changed_a.update(range(a0, a1))
            changed_b.update(range(b0, b1))
    return _marked(a, changed_a, ta), _marked(b, changed_b, tb)


def _context(text: str, start: int, end: int) -> tuple[str, str]:
    before = text[max(0, start - CONTEXT_CHARS):start]
    after = text[end:end + CONTEXT_CHARS]
    before = before.split(" ", 1)[-1] if start > CONTEXT_CHARS and " " in before else before
    after = after.rsplit(" ", 1)[0] if " " in after else after
    clean = lambda s: " ".join(s.replace("\f", " ").split())
    return ("… " if start > CONTEXT_CHARS else "") + clean(before), clean(after) + (" …" if after else "")


def _where(doc: dict, location: dict) -> str:
    pages = location.get("pages")
    page_text = f"S. {'–'.join(str(p) for p in pages)}, " if pages else ""
    chars = [f"{n:,}".replace(",", ".") for n in location["chars"]]
    return (f"{page_text}Zeichen {chars[0]}–{chars[1]} ({_e(doc['representation'])}), "
            f"Original {_e(doc['sha256'][:16])}…")


def _dated(doc: dict) -> str:
    return f" ({_e(doc['date'])})" if doc.get("date") and doc["date"] not in doc["label"] else ""


def _badges(row: dict) -> str:
    badges = []
    if row["reference_only"]:
        badges.append("nur Verweise")
    if row.get("new_vs_earlier"):
        badges.append("neu gegenüber früheren Fassungen")
    if (row.get("sources_sharing") or 0) > 1:
        badges.append(f"in {row['sources_sharing']} Vorlagen")
    return "".join(f'<span class="badge">{_e(b)}</span>' for b in badges)


def _match_html(number: int, anchor: int, row: dict, source: dict, target: dict) -> str:
    s0, s1 = row["source"]["chars"]
    t0, t1 = row["target"]["chars"]
    marked_a, marked_b = _sides(source["text"][s0:s1], target["text"][t0:t1])
    before_a, after_a = _context(source["text"], s0, s1)
    before_b, after_b = _context(target["text"], t0, t1)
    total = max(row["source_tokens"], row["target_tokens"])
    page_t = (row["target"].get("pages") or [None])[0]
    page_s = (row["source"].get("pages") or [None])[0]
    return (f'<section class="match" id="m{anchor}"><h3>Passage {number}: {row["equal_tokens"]} von {total} Wörtern '
            f'gleich ({round(100 * row["equal_tokens"] / total)} %){_badges(row)}</h3><div class="cols">'
            f'<div><h4>{_e(source["key"])} · {_local(source, s0)}{_dated(source)}{_source_link(source, page_s)}</h4>'
            f'<div class="text"><span class="ctx">{_e(before_a)}</span> <span class="same">{marked_a}</span> '
            f'<span class="ctx">{_e(after_a)}</span></div><div class="loc">{_where(source, row["source"])}</div></div>'
            f'<div><h4>{_e(target["key"])} · {_local(target, t0)}{_dated(target)}{_source_link(target, page_t)}</h4>'
            f'<div class="text"><span class="ctx">{_e(before_b)}</span> <span class="same">{marked_b}</span> '
            f'<span class="ctx">{_e(after_b)}</span></div><div class="loc">{_where(target, row["target"])}</div></div>'
            f"</div></section>")


def _pair_name(pair: dict) -> str:
    return f"paar-{pair['source']}-{pair['target']}.html"


def _header(record: dict) -> str:
    return (f'<p class="muted">Textabgleich · {_e(record["created_at"])} · Verfahren {_e(record["method"])} '
            f'(mindestens {record["parameters"]["min_tokens"]} Wörter) · kein Sprachmodell</p>'
            f'<div class="note">{_e(record["note"])} Markiert sind Wörter, die sich zwischen den beiden Fassungen '
            f'unterscheiden; OCR-Fehler erscheinen ebenfalls als Unterschiede.</div>')


LATER_ROWS = 150
SYNOPSIS_SHARE = 0.5


def _order_note(source: dict, target: dict) -> str:
    if not source.get("date") or not target.get("date"):
        return "Datum unbekannt"
    return "Vorlage älter" if source["date"] < target["date"] else "Vorlage jünger oder gleich alt"


def _later_table(record: dict, docs: dict, texts: dict) -> str:
    """Passages that appear in a later version of the target but in no earlier one."""
    rows = [(row, pair) for pair in record["pairs"] for row in pair["matches"]
            if row.get("new_vs_earlier") and not row["reference_only"]]
    if not rows:
        return ""
    rows.sort(key=lambda item: -item[0]["equal_tokens"])
    lines = []
    for row, pair in rows[:LATER_ROWS]:
        source, target = docs[pair["source"]], docs[pair["target"]]
        anchor = pair["matches"].index(row) + 1
        t0, t1 = row["target"]["chars"]
        words = " ".join(texts.get(target["key"], "")[t0:t1].split()[:24])
        lines.append(f"<tr><td>{row['equal_tokens']}</td><td>{_e(source['key'])}: {_e(source['label'])}{_dated(source)}</td>"
                     f"<td>{_e(target['key'])}: {_e(target['label'])}{_dated(target)}</td>"
                     f"<td>{_e(_order_note(source, target))}</td><td>{row.get('sources_sharing') or 1}</td>"
                     f'<td><a href="{_pair_name(pair)}#m{anchor}">{_e(words)} …</a></td></tr>')
    more = (f'<p class="muted">{len(rows) - LATER_ROWS} weitere in ergebnis.json.</p>' if len(rows) > LATER_ROWS else "")
    return ("<h2>Wortlaut, der erst in einer späteren Fassung erscheint</h2>"
            '<p class="muted">Passagen einer Vorlage, die in einer späteren Fassung des Zieltexts stehen, aber in keiner '
            "früheren (Reihenfolge der Zieltexte wie im Auftrag). Das zeigt, wann der Wortlaut auftaucht, nicht wer ihn "
            "veranlasst hat. „Vorlagen“ zählt, wie viele Vorlagen dieselbe Stelle teilen.</p>"
            "<table><tr><th>Wörter</th><th>Vorlage</th><th>Fassung</th><th>Reihenfolge</th><th>Vorlagen</th>"
            "<th>Wortlaut in der Fassung</th></tr>" + "".join(lines) + "</table>" + more)


def overview(record: dict, documents: list[dict] | None = None) -> str:
    texts = {d["key"]: d.get("text", "") for d in documents or []}
    docs = {d["key"]: d for d in record["documents"]}
    sources = [d for d in record["documents"] if d["role"] == "source"]
    targets = [d for d in record["documents"] if d["role"] == "target"]
    by_pair = {(p["source"], p["target"]): p for p in record["pairs"]}
    rows = []
    for d in record["documents"]:
        rows.append(f"<tr><td>{_e(d['key'])}</td><td>{'Vorlage' if d['role'] == 'source' else 'Zieltext'}</td>"
                    f"<td>{_e(d.get('date') or '')}</td>"
                    f"<td>{_local(d)}{_source_link(d)}{'<br><span class=muted>' + _e(d['note']) + '</span>' if d.get('note') else ''}</td>"
                    f"<td>{_e(d['representation'])}{', ' + str(d['pages']) + ' S.' if d.get('pages') else ''}</td>"
                    f"<td><code>{_e(d['sha256'][:16])}…</code></td></tr>")
    matrix = ["<tr><th>Vorlage \\ Zieltext</th>" + "".join(f"<th>{_e(t['key'])}: {_e(t['label'])}</th>" for t in targets) + "</tr>"]
    without = []
    for s in sources:
        pairs = [by_pair[(s["key"], t["key"])] for t in targets]
        if not any(p["matches"] for p in pairs):
            without.append(s)
            continue
        share = max((p["summary"].get("source_share") or 0) for p in pairs)
        warn = (f"<br><span class=badge>{round(100 * share)} % der Vorlage stehen im Zieltext (Synopse oder Zitat?)</span>"
                if share >= SYNOPSIS_SHARE else "")
        cells = []
        for pair in pairs:
            summary = pair["summary"]
            if not pair["matches"]:
                cells.append('<td class="empty">–</td>')
                continue
            text = (f"<strong>{summary['passages']} Passage{'n' if summary['passages'] != 1 else ''}</strong><br>"
                    f"{summary['equal_tokens']} gleiche Wörter, längste {summary['longest']}"
                    if summary["passages"] else "keine Passage")
            new = (f"<br>davon neu ggü. früheren Fassungen: {summary['new_passages']}"
                   if summary.get("new_passages") else "")
            extra = f"<br><span class=muted>+ {summary['reference_only']} nur Verweise</span>" if summary["reference_only"] else ""
            cells.append(f'<td class="cell"><a href="{_pair_name(pair)}">{text}{new}{extra}</a></td>')
        matrix.append(f"<tr><th>{_e(s['key'])}: {_e(s['label'])}{_dated(s)}{warn}</th>{''.join(cells)}</tr>")
    quiet = ""
    if without:
        quiet = (f"<details><summary>{len(without)} Vorlage{'n' if len(without) != 1 else ''} ohne gemeinsamen Wortlaut"
                 "</summary><ul>" + "".join(f"<li>{_e(s['key'])}: {_local(s)}{_dated(s)}{_source_link(s)}</li>"
                                            for s in without) + "</ul></details>")
    body = (f"<h1>{_e(record['title'])}</h1>"
            + (f"<p>{_e(record['description'])}</p>" if record.get("description") else "")
            + _header(record)
            + ('<p><a href="verlauf.html"><strong>Verlauf je Vorschrift</strong></a> – jede Vorschrift und Anlage über '
               "die Fassungen, mit den Stellungnahmen, die sie zitieren oder Wortlaut mit ihr teilen.</p>"
               if record.get("history") else "")
            + _later_table(record, docs, texts)
            + "<h2>Gemeinsamer Wortlaut je Paar</h2><table>" + "".join(matrix) + "</table>" + quiet
            + "<h2>Dokumente</h2><table><tr><th></th><th>Rolle</th><th>Datum</th><th>Dokument</th><th>Textfassung</th>"
            + "<th>SHA-256</th></tr>" + "".join(rows) + "</table>"
            + '<p class="muted">Ergebnisdaten: <a href="ergebnis.json">ergebnis.json</a> · '
            + (f'Fall <code>{_e(record["case"])}</code>, erzeugter <a href="auftrag.json">Auftrag</a> '
               if record.get("case") else "Auftrag ")
            + f'SHA-256 <code>{_e(record["order_sha256"][:16])}…</code> · Bereich: {_e(record["context"])}</p>')
    return _page(record["title"], body)


def pair_page(record: dict, pair: dict, documents: dict) -> str:
    source, target = documents[pair["source"]], documents[pair["target"]]
    substantive = [r for r in pair["matches"] if not r["reference_only"]]
    references = [r for r in pair["matches"] if r["reference_only"]]
    anchor = {id(r): i for i, r in enumerate(pair["matches"], 1)}
    sections = [_match_html(n, anchor[id(r)], r, source, target) for n, r in enumerate(substantive, 1)]
    folded = ""
    if references:
        folded = (f"<details><summary>{len(references)} Treffer, die nur aus Verweisen auf Vorschriften bestehen "
                  "(z. B. „im Sinne des § 43 Abs. 1 Satz 1 Nr. 1“)</summary>"
                  + "".join(_match_html(len(substantive) + n, anchor[id(r)], r, source, target)
                            for n, r in enumerate(references, 1))
                  + "</details>")
    body = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(source["label"])} → {_e(target["label"])}</h1>'
            + _header(record)
            + (f"<p>{len(substantive)} Passage{'n' if len(substantive) != 1 else ''} mit gemeinsamem Wortlaut.</p>"
               if substantive else "<p>Keine Passage mit gemeinsamem Wortlaut außer Verweisen.</p>")
            + "".join(sections) + folded)
    return _page(f"{source['label']} → {target['label']}", body)


def _spans(record: dict, key: str) -> list[tuple[int, int]]:
    """Character ranges of this document that take part in a passage (both roles)."""
    spans = []
    for pair in record["pairs"]:
        for row in pair["matches"]:
            if pair["source"] == key:
                spans.append(tuple(row["source"]["chars"]))
            if pair["target"] == key:
                spans.append(tuple(row["target"]["chars"]))
    return sorted(spans)


def text_page(record: dict, doc: dict) -> str:
    """The full stored text of one document, as compared: page breaks shown, every range
    that takes part in a passage highlighted, an anchor ``c<offset>`` at each passage start."""
    text = doc["text"]
    spans = _spans(record, doc["key"])
    starts = {start for start, _ in spans}
    merged: list[list[int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    cuts = sorted({0, len(text), *starts, *(p for span in merged for p in span),
                   *(i for i, ch in enumerate(text) if ch == "\f"), *(i + 1 for i, ch in enumerate(text) if ch == "\f")})
    out, page, inside = [], 1, iter(merged)
    current = next(inside, None)
    for a, b in zip(cuts, cuts[1:]):
        while current is not None and current[1] <= a:
            current = next(inside, None)
        if a in starts:
            out.append(f'<a id="c{a}"></a>')
        chunk = text[a:b]
        if chunk == "\f":
            page += 1
            out.append(f'<span class="pagebreak">Seite {page}</span>')
            continue
        highlighted = current is not None and current[0] <= a < current[1]
        out.append(f'<span class="same">{_e(chunk)}</span>' if highlighted else _e(chunk))
    head = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(doc["key"])}: {_e(doc["label"])}</h1>'
            f'<p class="muted">{"Vorlage" if doc["role"] == "source" else "Zieltext"}'
            f'{" · " + _e(doc["date"]) if doc.get("date") else ""} · Text wie verglichen: {_e(doc["representation"])}'
            f' · Original SHA-256 <code>{_e(doc["sha256"])}</code>{_source_link(doc)}</p>'
            + (f'<div class="note">{_e(doc["note"])}</div>' if doc.get("note") else "")
            + f'<p class="muted">{len(merged)} Bereich{"e" if len(merged) != 1 else ""} mit gemeinsamem Wortlaut '
            f'hinterlegt. Die Beschriftung stammt aus der Quelle (z. B. „Stellungnahme“ im Lobbyregister); was das '
            f'Dokument tatsächlich enthält, zeigt der Text.</p>')
    return _page(f"{doc['key']}: {doc['label']}", head + f'<div class="fulltext">{"".join(out)}</div>')


def render(record: dict, documents: list[dict], out_dir: Path) -> list[Path]:
    """Write ``index.html``, ``ergebnis.json``, one page per pair with matches and one page
    per document with its full stored text (``text-S1.html`` …)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    by_key = {d["key"]: d for d in documents}
    for stale in [*out_dir.glob("paar-*.html"), *out_dir.glob("text-*.html"), *out_dir.glob("vorschrift-*.html"), *out_dir.glob("geaendert-*.html"),
                  *out_dir.glob("verlauf.html")]:  # pages of an earlier run
        stale.unlink()
    written = [out_dir / "index.html", out_dir / "ergebnis.json"]
    written[0].write_text(overview(record, documents), encoding="utf-8")
    written[1].write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for doc in documents:
        path = out_dir / _text_name(doc["key"])
        path.write_text(text_page(record, doc), encoding="utf-8")
        written.append(path)
    for pair in record["pairs"]:
        if pair["matches"]:
            path = out_dir / _pair_name(pair)
            path.write_text(pair_page(record, pair, by_key), encoding="utf-8")
            written.append(path)
    if record.get("history"):
        from open_intelligence.comparison import history_pages
        texts = {d["key"]: d.get("text", "") for d in documents}
        docs = {d["key"]: d for d in record["documents"]}
        path = out_dir / "verlauf.html"
        path.write_text(history_pages.overview(record), encoding="utf-8")
        written.append(path)
        for chain in record["history"]["chains"]:
            path = out_dir / history_pages.page_name(chain)
            path.write_text(history_pages.unit_page(record, chain, docs, texts), encoding="utf-8")
            written.append(path)
        for chain in (record["history"].get("amended") or {}).get("chains", []):
            path = out_dir / history_pages.amended_page_name(chain)
            path.write_text(history_pages.amended_page(record, chain, docs, texts), encoding="utf-8")
            written.append(path)
    return written

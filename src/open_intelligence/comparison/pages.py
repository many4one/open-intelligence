"""Self-contained HTML for a comparison result: an overview and one side-by-side page per pair.

No script and nothing loaded from the network: the pages work offline from the file system
and print well. They follow the KERN UX standard; its stylesheet and the Fira Sans font are
copied into ``kern/`` next to the pages. All source text is escaped; links are http(s)
only. Inside a shared passage the words that differ between the two texts are marked;
passages that consist only of references between legal provisions are folded away (they
are listed, not hidden from view).
"""

from __future__ import annotations

from contextlib import contextmanager
import errno
import html
import json
import os
import stat
import uuid
from difflib import SequenceMatcher
from pathlib import Path

from open_intelligence.documents import reuse

CONTEXT_CHARS = 180
KERN_DIR = Path(__file__).parent / "kern"
KERN_FILES = ("kern.min.css", "fira-sans.css", "LICENSE-KERN-EUPL-1.2.md", "README.md",
              "fonts/FiraSans-Regular.woff2", "fonts/FiraSans-Italic.woff2", "fonts/FiraSans-Medium.woff2",
              "fonts/FiraSans-SemiBold.woff2", "fonts/LICENSE-FiraSans-OFL-1.1.txt")
# Colours, type and focus come from the KERN UX standard (kern/kern.min.css, light and dark);
# the fallbacks keep a page readable when the kern/ folder next to it is missing.
STYLE = """
:root{--bg:var(--kern-color-layout-background-default,#fff);--fg:var(--kern-color-layout-text-default,#171a2b);
--muted:var(--kern-color-layout-text-muted,#4b4e61);--line:var(--kern-color-layout-border,#b7b9c6);
--card:var(--kern-color-layout-background-default,#fff);--head:var(--kern-color-layout-background-level-1,#f2f3f6);
--same:var(--kern-color-feedback-success-background,#e6f4ea);--diff:var(--kern-color-feedback-warning-background,#fdf0c4);
--diff-line:var(--kern-color-feedback-warning,#8a6100);--del:var(--kern-color-feedback-danger-background,#fbe3e3);
--info:var(--kern-color-feedback-info,#1d5aa5);--info-bg:var(--kern-color-feedback-info-background,#e5effa);
--accent:var(--kern-color-action-default,#1d3d8f);--visited:var(--kern-color-action-visited,#5b3a8f);
--focus:var(--kern-color-action-focus-default,#454b6b)}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:400 1.125rem/1.5 var(--kern-typography-font-family-default,"Fira Sans"),system-ui,sans-serif}
main{max-width:1200px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:2rem;line-height:2.5rem;font-weight:600;margin:.4em 0 .5em}
h2{font-size:1.5rem;line-height:2rem;font-weight:600;margin:2em 0 .6em}
h3{font-weight:600}a{color:var(--accent);text-underline-offset:.15em}a:visited{color:var(--visited)}
a:focus-visible,summary:focus-visible{outline:4px solid var(--focus);outline-offset:2px;border-radius:2px}
.muted{color:var(--muted)}code{font-size:.95em;overflow-wrap:anywhere}
.note{border:2px solid var(--info);border-left-width:8px;background:var(--info-bg);border-radius:4px;
padding:12px 16px;margin:16px 0}
table{border-collapse:collapse;width:100%;background:var(--card);font-size:1rem;line-height:1.5}
th,td{border:1px solid var(--line);padding:8px 12px;text-align:left;vertical-align:top}
th{font-weight:600;background:var(--head)}
td.cell a{display:block;text-decoration:none}td.cell a:hover{text-decoration:underline}
td.empty{color:var(--muted);text-align:center}
.match{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:16px;margin:16px 0}
.match h3{font-size:1.125rem;line-height:1.5rem;margin:0 0 8px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:24px}
.cols>div{min-width:0}.cols h4{font-size:1rem;line-height:1.5rem;margin:0 0 4px;color:var(--muted);font-weight:500}
.text{overflow-wrap:anywhere}.ctx{color:var(--muted)}.same{background:var(--same)}
mark{background:var(--diff);color:inherit;padding:0 2px;box-shadow:inset 0 -2px 0 var(--diff-line)}
.text .same mark{background:var(--diff)}
.loc{font-size:1rem;color:var(--muted);margin-top:8px}.badge{display:inline-block;font-size:.875rem;line-height:1.5rem;
font-weight:500;border:1px solid var(--info);background:var(--info-bg);color:var(--fg);border-radius:4px;
padding:0 8px;margin-left:8px}
details{margin:24px 0}summary{cursor:pointer;color:var(--accent);font-weight:500}
.fulltext{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--card);border:1px solid var(--line);
border-radius:4px;padding:16px;font-size:1rem}.pagebreak{display:block;margin:16px 0;padding-top:8px;
border-top:1px dashed var(--line);color:var(--muted);font-size:.875rem}
.st-new{background:var(--same)}.st-changed{background:var(--diff)}.st-editorial{background:repeating-linear-gradient(135deg,transparent 0 6px,var(--diff) 6px 8px);font-style:italic}mark.spelling{background:none;border-bottom:2px dashed currentColor}del.spelling{text-decoration-style:dashed}.st-gone{color:var(--muted);text-decoration:line-through}
del{background:var(--del);text-decoration:line-through}.scroll{overflow-x:auto}
@media (max-width:760px){.cols{grid-template-columns:1fr}h1{font-size:1.625rem;line-height:2rem}
h2{font-size:1.3125rem;line-height:1.5rem}}
@media print{.match{break-inside:avoid}a{color:inherit}}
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
            f'<link rel="stylesheet" href="kern/fira-sans.css"><link rel="stylesheet" href="kern/kern.min.css">'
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
            "<div class=scroll><table><tr><th>Wörter</th><th>Vorlage</th><th>Fassung</th><th>Reihenfolge</th><th>Vorlagen</th>"
            "<th>Wortlaut in der Fassung</th></tr>" + "".join(lines) + "</table></div>" + more)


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
            + "<h2>Gemeinsamer Wortlaut je Paar</h2><div class=scroll><table>" + "".join(matrix) + "</table></div>" + quiet
            + "<h2>Dokumente</h2><div class=scroll><table><tr><th></th><th>Rolle</th><th>Datum</th><th>Dokument</th><th>Textfassung</th>"
            + "<th>SHA-256</th></tr>" + "".join(rows) + "</table></div>"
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


def text_page(record: dict, doc: dict, cited: tuple = ()) -> str:
    """The full stored text of one document, as compared: page breaks shown, every range
    that takes part in a passage highlighted, an anchor ``c<offset>`` at each passage start.
    ``cited`` adds ranges quoted in a report (highlighted and anchored the same way)."""
    text = doc["text"]
    spans = sorted(_spans(record, doc["key"]) + [tuple(c) for c in cited])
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


EXCERPT_CONTEXT = 300  # characters shown before and after each passage on an excerpt page


def _windows(text: str, merged: list[list[int]], context: int) -> list[tuple[int, int]]:
    """Ranges around the passages, widened by ``context`` characters to the next blank, joined
    where they touch."""
    windows: list[list[int]] = []
    for start, end in merged:
        a = max(0, start - context)
        while a > 0 and not text[a - 1].isspace() and start - a < context + 40:
            a -= 1
        b = min(len(text), end + context)
        while b < len(text) and not text[b].isspace() and b - end < context + 40:
            b += 1
        if windows and a <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], b)
        else:
            windows.append([a, b])
    return [(a, b) for a, b in windows]


def excerpt_page(record: dict, doc: dict, context: int = EXCERPT_CONTEXT, cited: tuple = ()) -> str:
    """Only the passages of one document that take part in a match, each with some text before
    and after, plus where the whole document can be read. For shared packages of documents that
    may be protected by copyright (statements in the Lobbyregister); anchors ``c<offset>`` are the
    same as on the full text page, so every jump from a pair page still lands. ``cited`` adds
    ranges quoted in a report, so a quoted demand is visible even without shared wording."""
    text = doc["text"]
    spans = sorted(_spans(record, doc["key"]) + [tuple(c) for c in cited])
    starts = {start for start, _ in spans}
    merged: list[list[int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    blocks = []
    for a, b in _windows(text, merged, context):
        cuts = sorted({a, b, *(s for s in starts if a <= s < b),
                       *(p for span in merged for p in span if a < p < b)})
        out = []
        for x, y in zip(cuts, cuts[1:]):
            if x in starts:
                out.append(f'<a id="c{x}"></a>')
            chunk = _e(text[x:y].replace("\f", " "))
            inside = any(m[0] <= x < m[1] for m in merged)
            out.append(f'<span class="same">{chunk}</span>' if inside else chunk)
        blocks.append(f'<div class="fulltext">{"… " if a > 0 else ""}{"".join(out)}{" …" if b < len(text) else ""}</div>')
    register = _link(doc.get("link"), "Dokument in der Quelle öffnen")
    head = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(doc["key"])}: {_e(doc["label"])}</h1>'
            f'<p class="muted">{"Vorlage" if doc["role"] == "source" else "Zieltext"}'
            f'{" · " + _e(doc["date"]) if doc.get("date") else ""}'
            f' · Original SHA-256 <code>{_e(doc["sha256"])}</code></p>'
            + (f'<div class="note">{_e(doc["note"])}</div>' if doc.get("note") else "")
            + f'<p><strong>Ausschnitte.</strong> Diese Seite zeigt nur die {len(merged)} hinterlegten Bereich'
            f'{"e" if len(merged) != 1 else ""} ({"gemeinsamer Wortlaut oder im Bericht zitiert" if cited else "gemeinsamer Wortlaut"})'
            f' und etwas Text davor und danach, nicht das ganze Dokument. Das Dokument kann urheberrechtlich geschützt sein; vollständig '
            f'steht es in der Quelle: {register}. Die Prüfsumme oben gehört zum gespeicherten Original.</p>')
    return _page(f"{doc['key']}: {doc['label']} (Ausschnitte)", head + "".join(blocks))


def write_assets(out_dir: Path) -> None:
    """Copy the KERN stylesheet and fonts into ``out_dir/kern`` (the pages link them relatively)."""
    for name in KERN_FILES:
        target = Path(out_dir) / "kern" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((KERN_DIR / name).read_bytes())


class AssetsInTheWay(Exception):
    """Something other than this software's KERN files stands where one belongs; nothing of it was changed."""


_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIR = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | _NOFOLLOW


def _subfolder(folder_fd: int, name: str, *, create: bool) -> int | None:
    """The sub-folder ``name`` of an open folder, opened without following a link (None: missing, and not
    to be made). A link or a file at its place refuses."""
    if create:
        try:
            os.mkdir(name, 0o755, dir_fd=folder_fd)
        except FileExistsError:
            pass
    try:
        return os.open(name, _DIR, dir_fd=folder_fd)
    except FileNotFoundError:
        if create:
            raise AssetsInTheWay(f"{name} vanished while the KERN files were put beside the page") from None
        return None
    except OSError:          # ELOOP (a link), ENOTDIR (a file)
        raise AssetsInTheWay(f"{name} is not a folder of this software's KERN files") from None


def _same_file(folder_fd: int, name: str, expected: bytes) -> bool | None:
    """True: a regular file with exactly these bytes; False: anything else (a link, a folder, another file);
    None: nothing there. Opened without following a link and without waiting (a pipe)."""
    try:
        fd = os.open(name, os.O_RDONLY | _NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=folder_fd)
    except FileNotFoundError:
        return None
    except OSError:          # ELOOP: a link, also one that points nowhere
        return False
    try:
        regular = stat.S_ISREG(os.fstat(fd).st_mode)
    except BaseException:
        os.close(fd)
        raise
    if not regular:
        os.close(fd)
        return False
    with os.fdopen(fd, "rb") as handle:
        return handle.read(len(expected) + 1) == expected


def _kern_folders(folder_fd: int, *, create: bool):
    """{"": fd of kern/, "fonts": fd of kern/fonts/} as far as they exist (or are made)."""
    kern = _subfolder(folder_fd, "kern", create=create)
    if kern is None:
        return {}
    folders = {"": kern}
    try:
        for sub in sorted({str(Path(n).parent) for n in KERN_FILES} - {"."}):
            fd = _subfolder(kern, sub, create=create)
            if fd is not None:
                folders[sub] = fd
    except BaseException:
        for fd in folders.values():
            os.close(fd)
        raise
    return folders


def check_assets(folder_fd: int) -> None:
    """Refuse (``AssetsInTheWay``) if ``kern/`` in the open folder holds, at the place of a KERN file, anything
    but that file with this software's bytes: another file, a link or a folder. Reads only."""
    folders = _kern_folders(folder_fd, create=False)
    try:
        for name in KERN_FILES:
            sub, base = str(Path(name).parent), Path(name).name
            fd = folders.get("" if sub == "." else sub)
            if fd is not None and _same_file(fd, base, (KERN_DIR / name).read_bytes()) is False:
                raise AssetsInTheWay(f"kern/{name} exists and is not this software's file")
    finally:
        for fd in folders.values():
            os.close(fd)


def _new_file(folder_fd: int, name: str, data: bytes) -> None:
    """Create ``name`` in the open folder, only if nothing stands there (no link followed), with ``data``."""
    written = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW, 0o644, dir_fd=folder_fd)
    with os.fdopen(written, "wb") as handle:
        handle.write(data)


def _in_the_way(fd: int, name: str, data: bytes) -> None:
    if not _same_file(fd, Path(name).name, data):   # made meanwhile, by another preview or by someone else
        raise AssetsInTheWay(f"kern/{name} exists and is not this software's file")


def add_assets(folder_fd: int) -> list[str]:
    """Put the KERN files into ``kern/`` of the open folder, which may hold other things: a missing file is
    made under a temporary name and linked into place, so it never replaces anything and is never seen half
    written (on a file system without hard links it is created in place, exclusively); a file that is already
    there with the same bytes stays as it is; anything else refuses (``AssetsInTheWay``) and is left
    untouched. No link is followed. Returns the files it made."""
    folders, made = _kern_folders(folder_fd, create=True), []
    try:
        for name in KERN_FILES:
            sub, base = str(Path(name).parent), Path(name).name
            fd, data = folders["" if sub == "." else sub], (KERN_DIR / name).read_bytes()
            if _same_file(fd, base, data):
                continue
            temporary = f".oi-kern-{uuid.uuid4().hex}"
            try:
                _new_file(fd, temporary, data)
                os.link(temporary, base, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
                made.append(name)
            except FileExistsError:
                _in_the_way(fd, name, data)
            except OSError as error:
                if error.errno not in (errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EMLINK):
                    raise
                try:                               # no hard links here (FAT, exFAT, some network shares)
                    _new_file(fd, base, data)
                    made.append(name)
                except FileExistsError:
                    _in_the_way(fd, name, data)
            finally:
                try:
                    os.unlink(temporary, dir_fd=fd)
                except FileNotFoundError:
                    pass
    finally:
        for fd in folders.values():
            os.close(fd)
    return made


def render(result, out_dir: Path, excerpts: frozenset[str] = frozenset(), cited: dict | None = None) -> list[Path]:
    """Write the pages of a comparison (``run.Result``): ``index.html``, ``ergebnis.json``, one page
    per pair with matches, one page per document with its full stored text (``text-S1.html`` …),
    the Verlauf pages of the versions of a law, and the ``kern/`` assets. Documents whose key is in
    ``excerpts`` get an excerpt page instead of the full text."""
    record, documents = result.record, result.documents
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    by_key = {d["key"]: d for d in documents}
    for stale in [*out_dir.glob("paar-*.html"), *out_dir.glob("text-*.html"), *out_dir.glob("vorschrift-*.html"), *out_dir.glob("geaendert-*.html"),
                  *out_dir.glob("verlauf.html")]:  # pages of an earlier run
        stale.unlink()
    write_assets(out_dir)
    written = [out_dir / "index.html", out_dir / "ergebnis.json"]
    written[0].write_text(overview(record, documents), encoding="utf-8")
    written[1].write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for doc in documents:
        path = out_dir / _text_name(doc["key"])
        quoted = tuple((cited or {}).get(doc["key"], ()))
        page = (excerpt_page(record, doc, cited=quoted) if doc["key"] in excerpts
                else text_page(record, doc, cited=quoted))
        path.write_text(page, encoding="utf-8")
        written.append(path)
    for pair in record["pairs"]:
        if pair["matches"]:
            path = out_dir / _pair_name(pair)
            path.write_text(pair_page(record, pair, by_key), encoding="utf-8")
            written.append(path)
    if result.history:
        from open_intelligence.comparison import history_pages
        texts = {d["key"]: d.get("text", "") for d in documents}
        docs = {d["key"]: d for d in record["documents"]}
        path = out_dir / "verlauf.html"
        path.write_text(history_pages.overview(result), encoding="utf-8")
        written.append(path)
        for chain in (*result.history.chains, *result.history.amended):
            path = out_dir / history_pages.page_name(chain.id)
            path.write_text(history_pages.chain_page(result, chain, docs, texts), encoding="utf-8")
            written.append(path)
    return written


INTERNAL_NOTE = ("Interne Arbeitsansicht – nicht zur Weitergabe. Sie zeigt die gespeicherten Texte vollständig und "
                 "wurde nur für die Schutzstufe und die Sperren des Arbeitsbereichs geprüft, nicht für die "
                 "Weitergabe an Dritte. Für die Weitergabe ein Auswertungspaket erstellen (case package).")


def put_out(ctx, authority, result, out, *, purpose: str, stage, subject=None,
            order: bytes | None = None) -> list[Path]:
    """Write the pages of a comparison into the new or empty folder ``out`` as the operator's **local view**:
    an internal working output (ADR-079, section 11), made in a staging inside the store, decided for exactly
    its files and moved by the writer.

    The view shows the stored texts in full, also of internal uploads, and is decided for the workspace's
    level and its blocks only. It is no output to third parties and is never turned into one: its pages and
    its ``ergebnis.json`` say so, and handing a comparison on is what a package is for (``cases.package``,
    decided with the rules for passing on). ``subject``: a case's subject, made before the comparison ran
    (default: the documents as stored originals). ``order``: the order as ``auftrag.json`` next to the pages.
    ``stage`` (required): the staging the caller made **before** the comparison read anything (E-3); a result
    computed outside a staging cannot be put out."""
    from open_intelligence.data import output, protection
    documents = result.documents
    used = [d["sha256"] for d in documents]
    result.record["output"] = "internal working output (local view, not for passing on)"
    if subject is None:
        subject = protection.originals_subject(used, full_text=used)
    else:
        subject.made_from(used, full_text=used)
    out = Path(out)
    if not isinstance(stage, output.Staging):
        raise protection.refused("the pages of a comparison are put out only from the staging made before it ran")
    if order is not None:
        (stage.path / "auftrag.json").write_bytes(order)
    written = [path.relative_to(stage.path) for path in render(result, stage.path)]
    index = stage.path / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(
        "<main>", f'<main><p class="note">{_e(INTERNAL_NOTE)}</p>', 1), encoding="utf-8")
    stage.release(authority, subject, protection.Output.INTERNAL, purpose, out)
    return [out / path for path in written]


@contextmanager
def assets_beside(folder: Path):
    """For a page that goes into ``folder`` (outside the store, may hold other things): checks now that
    ``kern/`` there holds nothing in the way (``check_assets``), and yields the function that adds the KERN
    files after the page was placed. The folder is held open in between: the files go into the folder that
    was checked, and only while it still stands at its name (else ``AssetsInTheWay``)."""
    folder = Path(folder)
    fd = os.open(folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        check_assets(fd)

        def add() -> list[str]:
            try:
                held, now = os.fstat(fd), os.stat(folder.resolve())
            except OSError:   # the folder was removed (or cannot be looked at): no KERN files, nothing replaced
                raise AssetsInTheWay("the folder of the page was removed or exchanged while the page was made") \
                    from None
            if (held.st_dev, held.st_ino) != (now.st_dev, now.st_ino):
                raise AssetsInTheWay("the folder of the page was exchanged while the page was made")
            return add_assets(fd)
        yield add
    finally:
        os.close(fd)

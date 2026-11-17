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


def _match_html(number: int, row: dict, source: dict, target: dict) -> str:
    s0, s1 = row["source"]["chars"]
    t0, t1 = row["target"]["chars"]
    marked_a, marked_b = _sides(source["text"][s0:s1], target["text"][t0:t1])
    before_a, after_a = _context(source["text"], s0, s1)
    before_b, after_b = _context(target["text"], t0, t1)
    total = max(row["source_tokens"], row["target_tokens"])
    page_t = (row["target"].get("pages") or [None])[0]
    page_s = (row["source"].get("pages") or [None])[0]
    badge = '<span class="badge">nur Verweise</span>' if row["reference_only"] else ""
    return (f'<section class="match" id="p{number}"><h3>Passage {number}: {row["equal_tokens"]} von {total} Wörtern '
            f'gleich ({round(100 * row["equal_tokens"] / total)} %){badge}</h3><div class="cols">'
            f'<div><h4>{_e(source["key"])} · {_link(source.get("link"), source["label"], page_s)}</h4>'
            f'<div class="text"><span class="ctx">{_e(before_a)}</span> <span class="same">{marked_a}</span> '
            f'<span class="ctx">{_e(after_a)}</span></div><div class="loc">{_where(source, row["source"])}</div></div>'
            f'<div><h4>{_e(target["key"])} · {_link(target.get("link"), target["label"], page_t)}</h4>'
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


def overview(record: dict) -> str:
    sources = [d for d in record["documents"] if d["role"] == "source"]
    targets = [d for d in record["documents"] if d["role"] == "target"]
    by_pair = {(p["source"], p["target"]): p for p in record["pairs"]}
    rows = []
    for d in record["documents"]:
        rows.append(f"<tr><td>{_e(d['key'])}</td><td>{'Vorlage' if d['role'] == 'source' else 'Zieltext'}</td>"
                    f"<td>{_link(d.get('link'), d['label'])}{'<br><span class=muted>' + _e(d['note']) + '</span>' if d.get('note') else ''}</td>"
                    f"<td>{_e(d['representation'])}{', ' + str(d['pages']) + ' S.' if d.get('pages') else ''}</td>"
                    f"<td><code>{_e(d['sha256'][:16])}…</code></td></tr>")
    matrix = ["<tr><th>Vorlage \\ Zieltext</th>" + "".join(f"<th>{_e(t['key'])}: {_e(t['label'])}</th>" for t in targets) + "</tr>"]
    for s in sources:
        cells = []
        for t in targets:
            pair = by_pair[(s["key"], t["key"])]
            summary = pair["summary"]
            if not pair["matches"]:
                cells.append('<td class="empty">–</td>')
                continue
            text = (f"<strong>{summary['passages']} Passage{'n' if summary['passages'] != 1 else ''}</strong><br>"
                    f"{summary['equal_tokens']} gleiche Wörter, längste {summary['longest']}"
                    if summary["passages"] else "keine Passage")
            extra = f"<br><span class=muted>+ {summary['reference_only']} nur Verweise</span>" if summary["reference_only"] else ""
            cells.append(f'<td class="cell"><a href="{_pair_name(pair)}">{text}{extra}</a></td>')
        matrix.append(f"<tr><th>{_e(s['key'])}: {_e(s['label'])}</th>{''.join(cells)}</tr>")
    body = (f"<h1>{_e(record['title'])}</h1>"
            + (f"<p>{_e(record['description'])}</p>" if record.get("description") else "")
            + _header(record)
            + "<h2>Gemeinsamer Wortlaut je Paar</h2><table>" + "".join(matrix) + "</table>"
            + "<h2>Dokumente</h2><table><tr><th></th><th>Rolle</th><th>Dokument</th><th>Textfassung</th>"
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
    sections = [_match_html(n, r, source, target) for n, r in enumerate(substantive, 1)]
    folded = ""
    if references:
        folded = (f"<details><summary>{len(references)} Treffer, die nur aus Verweisen auf Vorschriften bestehen "
                  "(z. B. „im Sinne des § 43 Abs. 1 Satz 1 Nr. 1“)</summary>"
                  + "".join(_match_html(len(substantive) + n, r, source, target) for n, r in enumerate(references, 1))
                  + "</details>")
    body = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(source["label"])} → {_e(target["label"])}</h1>'
            + _header(record)
            + (f"<p>{len(substantive)} Passage{'n' if len(substantive) != 1 else ''} mit gemeinsamem Wortlaut.</p>"
               if substantive else "<p>Keine Passage mit gemeinsamem Wortlaut außer Verweisen.</p>")
            + "".join(sections) + folded)
    return _page(f"{source['label']} → {target['label']}", body)


def render(record: dict, documents: list[dict], out_dir: Path) -> list[Path]:
    """Write ``index.html``, one page per pair with matches and ``ergebnis.json``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    by_key = {d["key"]: d for d in documents}
    for stale in out_dir.glob("paar-*.html"):  # pages of an earlier run with other pairs
        stale.unlink()
    written =[out_dir / "index.html", out_dir / "ergebnis.json"]
    written[0].write_text(overview(record), encoding="utf-8")
    written[1].write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for pair in record["pairs"]:
        if pair["matches"]:
            path = out_dir / _pair_name(pair)
            path.write_text(pair_page(record, pair, by_key), encoding="utf-8")
            written.append(path)
    return written

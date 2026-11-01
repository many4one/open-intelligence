"""Markdown and self-contained HTML for a report record (no external resources: the HTML
works offline and prints well). All source text is escaped; links are http(s) only."""

from __future__ import annotations

import html
import re

QUOTE_LABELS = {
    "exact_in_original": "Zitat wörtlich im Original",
    "found_in_extracted_text": "Zitat im Original (nach Entfernen von Markup/Leerraum)",
    "found_in_document_extraction": "Zitat nur im extrahierten Text gefunden (nicht gegen Original geprüft)",
    "found_no_single_location": "Zitat in der gelesenen Passage gefunden, aber ohne eindeutige Stelle im Original",
    "not_found": "Zitat nicht gefunden",
}
SUPPORT_LABELS = {"supported": "inhaltlich gestützt", "uncertain": "Stützung unsicher",
                  "unsupported": "nicht gestützt", "not_assessed": "Stützung nicht geprüft"}
TEXT_LABELS = {"supported": "", "not_assessed": "Text nicht geprüft"}
PRELIMINARY = ("Vorläufiger Recherchebericht auf Basis einzelner Quellen — Aussagen nicht unabhängig bestätigt.")
NOTE = ("KI-erstellter Bericht. Veröffentlicht sind nur Aussagen, deren wörtliches Zitat in der Quelle gefunden "
        "wurde und die ein Modell als gestützt beurteilt hat, und nur Berichtstext, der sich auf solche Aussagen "
        "beruft, keine fremden Zahlen enthält und vom Modell als von den Zitaten gestützt beurteilt wurde. "
        "Modellurteile sind kein Beweis. Ob unabhängige Quellen übereinstimmen, wurde nicht geprüft. Eine Quelle, "
        "die etwas berichtet, beweist nicht, dass es zutrifft.")
DRAFT_NOTE = ("ENTWURF. Enthält auch Aussagen, deren Stützung unsicher ist oder nicht geprüft wurde; sie sind "
              "markiert. Nicht als geprüfter Bericht verwenden.")


def _source_identity(passage: dict):
    """The document a passage comes from: the source record (provider and record id - one
    court decision stored as HTML and as XML is one record), else the original file. A title,
    or a missing one, is never an identity."""
    source = passage.get("source") or {}
    if source.get("provider") and source.get("record_id"):
        return ("record", source["provider"], source["record_id"])
    return ("file", passage.get("sha256") or source.get("sha256") or ("passage", passage.get("pid")))


def _location(finding: dict, passage: dict) -> tuple | None:
    """The one place a finding's quotation was established, or None if there is no single
    place: a verified byte range in an original file, or - for text that was only found in
    an extraction (PDF/DOCX/JSON) - the position in the extracted passage, if the quotation
    occurs there exactly once. Never invented for a quotation found several times, outside
    the passage the model read, or not at all."""
    e = finding.get("evidence") or {}
    sha = passage.get("sha256")
    if not sha:
        return None
    if e.get("verified") and e.get("level") == "original" and e.get("byte_start") is not None \
            and e.get("byte_end") is not None:
        return ("original", sha, e["byte_start"], e["byte_end"])
    if e.get("found") and e.get("level") == "extraction" and e.get("occurrences_in_passage") == 1 \
            and e.get("text_start") is not None and passage.get("chunk_id"):
        return ("extracted", sha, passage["chunk_id"], e["text_start"], e["text_end"])
    return None


def _footnote_key(fid: str, finding: dict, passage: dict) -> tuple:
    """What one footnote stands for: one established place of a quotation. Findings share a
    footnote only if they rest on the same place (same file and byte range, or same
    extracted passage and position). Copies of one source in different files (a decision as
    HTML and XML: same provider and record id) share it only if the quotation is verified
    in each original and occurs exactly once in each - then both places are provably the
    same passage of the source. A finding without a single place is never merged."""
    place = _location(finding, passage)
    if place is None:
        return ("unlocated", fid)
    quote = " ".join(finding["quote"].split())
    identity = _source_identity(passage)
    if place[0] == "original" and identity[0] == "record" and (finding.get("evidence") or {}).get("occurrences") == 1:
        return ("only-occurrence-in-source", identity, quote)
    return (quote, place)


def _numbering(record: dict) -> dict:
    """Footnote number per cited finding, in order of first citation; findings share a
    number only if they rest on the same place in the source (``_footnote_key``)."""
    findings = {f["id"]: f for f in record.get("findings", [])}
    passages = {p["pid"]: p for p in record.get("passages", [])}
    order, keys = {}, {}
    blocks = list(record["report"]["summary"]) + [p for s in record["report"]["sections"] for p in s["paragraphs"]]
    for block in blocks:
        for cite in block["cites"]:
            f = findings.get(cite)
            key = _footnote_key(cite, f, passages.get(f["passage"]) or {}) if f else ("unknown", cite)
            keys.setdefault(key, len(keys) + 1)
            order.setdefault(cite, keys[key])
    return order


def _members(numbers: dict) -> dict:
    """Footnote number -> the finding ids it stands for, in citation order."""
    members: dict = {}
    for fid, number in numbers.items():
        members.setdefault(number, []).append(fid)
    return members


def _place_line(fids: list, findings: dict, passages: dict) -> str:
    """Where the quotation of a footnote is, for each distinct place (the record is only read)."""
    places, unlocated = [], []
    for fid in fids:
        f = findings[fid]
        p = passages[f["passage"]]
        place = _location(f, p)
        if place is None:
            unlocated.append(f["evidence"].get("method") or "keine eindeutige Fundstelle")
        elif place[0] == "original":
            text = f"Original-Bytes {place[2]}–{place[3]} (Datei SHA-256 {place[1][:16]}…)"
            if text not in places:
                places.append(text)
        else:
            text = (f"Zeichen {place[3]}–{place[4]} im extrahierten Abschnitt {place[2][:12]} "
                    f"(Datei SHA-256 {place[1][:16]}…; nicht gegen die Original-Bytes geprüft)")
            if text not in places:
                places.append(text)
    if unlocated:
        return "Fundstelle: nicht eindeutig bestimmbar – " + unlocated[0]
    label = "Fundstelle" if len(places) == 1 else "Fundstellen (Kopien derselben Quelle, jeweils einziges Vorkommen)"
    return f"{label}: " + "; ".join(places)


def _cite_marks(cites: list, numbers: dict) -> list:
    return sorted({numbers[c] for c in cites if c in numbers})


def _evidence(numbers: dict) -> list:
    """(number, first finding id with that number) in number order."""
    first = {}
    for fid, number in numbers.items():
        first.setdefault(number, fid)
    return sorted(first.items())


def _safe_url(url) -> str | None:
    return url if isinstance(url, str) and re.match(r"^https?://[^\s\"'<>]+$", url) else None


def _source_line(passage: dict) -> str:
    s = passage["source"]
    parts = [s.get("title") or ""]
    parts.append(" ".join(str(x) for x in (s.get("provider"), s.get("record_kind"), s.get("record_id")) if x))
    if s.get("date"):
        parts.append(str(s["date"]))
    if passage["pages"]:
        parts.append("S. " + ", ".join(map(str, passage["pages"])))
    if passage["headings"]:
        parts.append(" > ".join(passage["headings"])[:120])
    return " · ".join(p for p in parts if p)


def _context(record: dict):
    findings = {f["id"]: f for f in record["findings"]}
    passages = {p["pid"]: p for p in record["passages"]}
    return findings, passages, _numbering(record)


def _flags(block: dict) -> list[str]:
    label = TEXT_LABELS.get((block.get("text_check") or {}).get("status"), "")
    return [label] if label else []


def _stats(record: dict) -> dict:
    findings = record["findings"]
    return {"passages": len(record["passages"]), "findings": len(findings),
            "found": sum(f["evidence"]["found"] for f in findings),
            "original": sum(f["evidence"]["verified"] for f in findings),
            "supported": sum(f["semantic_support"]["status"] == "supported" for f in findings),
            "uncertain": sum(f["semantic_support"]["status"] == "uncertain" for f in findings),
            "unsupported": sum(f["semantic_support"]["status"] == "unsupported" for f in findings),
            "not_assessed": sum(f["evidence"]["found"] and f["semantic_support"]["status"] == "not_assessed"
                                for f in findings),
            "used": len(set(_numbering(record).values())), "withheld": len(record.get("quarantine") or [])}


def _method_lines(record: dict) -> list[str]:
    stats = _stats(record)
    rule = ("nur gefundene Zitate mit Urteil „gestützt“" if record.get("mode") != "draft"
            else "Entwurf: auch unsichere und ungeprüfte Aussagen")
    if record.get("original_only"):
        rule += ", nur im Original bestätigte Zitate"
    return [f"{stats['passages']} Fundstellen gesucht ({record['search']['mode']}), {stats['findings']} Aussagen "
            f"extrahiert; Zitat gefunden: {stats['found']} (davon im Original bestätigt: {stats['original']}); "
            f"Stützung: {stats['supported']} gestützt, {stats['uncertain']} unsicher, {stats['unsupported']} nicht "
            f"gestützt, {stats['not_assessed']} ohne Urteil. Auswahlregel: {rule}. Im Bericht verwendet: "
            f"{stats['used']}. Nicht veröffentlichte Textblöcke: {stats['withheld']}.",
            f"Modell: {_model_line(record)}; Prompts {', '.join(record['prompt_versions'].values())}.",
            "Zitate aus PDF/DOCX/JSON sind nur im extrahierten Text gefunden, nicht gegen die Original-Bytes geprüft.",
            "Nur verarbeitete Dokumente dieses Bereichs (und öffentlicher Dokumente) wurden durchsucht."]


def _model_line(record: dict) -> str:
    m = record["model"]
    where = "eigene Infrastruktur" if m.get("endpoint_trusted") else "externer Dienst (ausdrücklich erlaubt)"
    return f"{m.get('model')} @ {m.get('endpoint_host')} ({where})"


def markdown(record: dict) -> str:
    report, (findings, passages, numbers) = record["report"], _context(record)
    draft = record.get("mode") == "draft"

    def cites(block):
        marks = "".join(f"[{n}]" for n in _cite_marks(block["cites"], numbers))
        flags = "".join(f" ⚠ *{label}*" for label in _flags(block))
        return f"{block['text']} {marks}{flags}".rstrip()

    out = [f"# {'ENTWURF – ' if draft else ''}{report['title']}", "", f"**{PRELIMINARY}**", "",
           f"Erstellt {record['created_at'][:16].replace('T', ' ')} UTC · Modell {_model_line(record)} · "
           f"Suche: {record['search']['mode']}, {len(record['passages'])} Fundstellen", ""]
    if draft:
        out += [f"> **{DRAFT_NOTE}**", ">"]
    out += [f"> {NOTE}", ""]
    if report["summary"]:
        out += ["## Kurzfassung", ""] + [f"- {cites(b)}" for b in report["summary"]]
    for section in report["sections"]:
        out += ["", f"## {section['heading']}", ""]
        for paragraph in section["paragraphs"]:
            out += [cites(paragraph), ""]
    if draft and report.get("model_open_questions"):
        out += ["", "## Offene Fragen (Modellvorschlag, nicht geprüft)", ""]
        out += [f"- {q}" for q in report["model_open_questions"]]
    if draft and record.get("quarantine"):
        out += ["", "## Nicht belegte Modellausgabe (nicht verwenden)", ""]
        out += [f"- *{q['where']}* ({'; '.join(q['reasons'])}): {q['text']}" for q in record["quarantine"]]
    out += ["", "## Belege", ""]
    members = _members(numbers)
    for number, fid in _evidence(numbers):
        f, p = findings[fid], passages[findings[fid]["passage"]]
        url = _safe_url(p["source"].get("url"))
        out.append(f"{number}. „{f['quote']}“  \n   {_source_line(p)}"
                   + (f" · <{url}>" if url else "")
                   + f"  \n   {QUOTE_LABELS[f['evidence']['status']]} · {SUPPORT_LABELS[f['semantic_support']['status']]}"
                   + " · unabhängige Bestätigung nicht geprüft"
                   + f"  \n   {_place_line(members[number], findings, passages)}"
                   + f"  \n   Original: Abruf {p['source'].get('retrieval_id', '')[:12]}, SHA-256 {p['sha256'][:16]}…")
    out += ["", "## Methode und Grenzen", ""] + [f"- {line}" for line in _method_lines(record)]
    notes = list(record["issues"]) + list(record.get("problems") or [])
    if notes:
        out += ["", "**Prüfhinweise:**", ""] + [f"- {i}" for i in notes]
    return "\n".join(out) + "\n"


CSS = """
:root{--ink:#1d2330;--muted:#5d6675;--line:#e3e6eb;--accent:#24508f;--warn:#9a5b00;--bg:#fff;--soft:#f6f7f9}
@media (prefers-color-scheme:dark){:root{--ink:#e6e9ef;--muted:#a3abb8;--line:#2c3340;--accent:#8db4ff;
--warn:#f0b35a;--bg:#14171d;--soft:#1b1f27}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:17px/1.6 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}
main{max-width:46rem;margin:0 auto;padding:3rem 1.25rem 4rem}
h1{font-size:2rem;line-height:1.2;margin:0 0 .5rem}h2{font-size:1.25rem;margin:2.2rem 0 .6rem;
padding-bottom:.25rem;border-bottom:1px solid var(--line)}
.meta,.note,.sources,.method,.prelim{font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.meta{color:var(--muted);font-size:.85rem}.question{font-size:1.05rem;margin:.75rem 0}
.note{background:var(--soft);border-left:3px solid var(--accent);padding:.7rem 1rem;font-size:.85rem;
color:var(--muted);margin:1.5rem 0}
sup a{color:var(--accent);text-decoration:none;font-family:-apple-system,"Segoe UI",sans-serif;font-size:.7em}
.flag{color:var(--warn);font-family:-apple-system,"Segoe UI",sans-serif;font-size:.78rem;margin-left:.3rem}
ol.sources{padding-left:1.4rem;font-size:.88rem}ol.sources li{margin:0 0 1rem}
.quote{font-family:Georgia,serif;font-style:italic}.src{color:var(--muted)}
.badge{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:0 .5rem;margin:.2rem .3rem 0 0;
font-size:.75rem}.ok{border-color:#2e7d4f;color:#2e7d4f}.mid{border-color:var(--warn);color:var(--warn)}
.bad{border-color:#b3261e;color:#b3261e}.method{font-size:.85rem;color:var(--muted)}
.prelim{font-weight:600;color:var(--warn);font-size:.9rem;margin:.3rem 0}
.draft{border-left-color:var(--warn);color:var(--warn)}.quarantine{opacity:.85;font-size:.88rem}
a{color:var(--accent)}@media print{main{padding:0}.note{break-inside:avoid}a{color:inherit}}
"""


def _badge(text: str, tone: str) -> str:
    return f'<span class="badge {tone}">{html.escape(text)}</span>'


def to_html(record: dict) -> str:
    e = html.escape
    report, (findings, passages, numbers) = record["report"], _context(record)
    draft = record.get("mode") == "draft"

    def block(b):
        marks = "".join(f'<sup><a href="#b{n}">[{n}]</a></sup>' for n in _cite_marks(b["cites"], numbers))
        flags = "".join(f'<span class="flag">⚠ {e(label)}</span>' for label in _flags(b))
        return f"{e(b['text'])}{marks}{flags}"

    title = ("ENTWURF – " if draft else "") + report["title"]
    parts = [f"<header><h1>{e(title)}</h1>",
             f'<p class="prelim">{e(PRELIMINARY)}</p>',
             f'<p class="meta">Erstellt {e(record["created_at"][:16].replace("T", " "))} UTC · Modell '
             f'{e(_model_line(record))} · Suche: {e(record["search"]["mode"])}, {len(record["passages"])} '
             "Fundstellen</p></header>"]
    if draft:
        parts.append(f'<p class="note draft"><strong>{e(DRAFT_NOTE)}</strong></p>')
    parts.append(f'<p class="note">{e(NOTE)}</p>')
    if report["summary"]:
        parts.append("<h2>Kurzfassung</h2><ul>" + "".join(f"<li>{block(b)}</li>" for b in report["summary"]) + "</ul>")
    for section in report["sections"]:
        parts.append(f"<h2>{e(section['heading'])}</h2>" + "".join(f"<p>{block(p)}</p>" for p in section["paragraphs"]))
    if draft and report.get("model_open_questions"):
        parts.append("<h2>Offene Fragen (Modellvorschlag, nicht geprüft)</h2><ul>"
                     + "".join(f"<li>{e(q)}</li>" for q in report["model_open_questions"]) + "</ul>")
    if draft and record.get("quarantine"):
        parts.append('<section class="quarantine"><h2>Nicht belegte Modellausgabe (nicht verwenden)</h2><ul>'
                     + "".join(f"<li><em>{e(q['where'])}</em> ({e('; '.join(q['reasons']))}): {e(q['text'])}</li>"
                               for q in record["quarantine"]) + "</ul></section>")
    items = []
    members = _members(numbers)
    for number, fid in _evidence(numbers):
        f, p = findings[fid], passages[findings[fid]["passage"]]
        url = _safe_url(p["source"].get("url"))
        quote_tone = "ok" if f["evidence"]["verified"] else "mid"
        support_tone = {"supported": "ok", "uncertain": "mid", "unsupported": "bad"}.get(
            f["semantic_support"]["status"], "mid")
        items.append(f'<li id="b{number}"><span class="quote">„{e(f["quote"])}“</span><br>'
                     f'<span class="src">{e(_source_line(p))}'
                     + (f' · <a href="{e(url)}" rel="noopener noreferrer">Quelle</a>' if url else "")
                     + f"</span><br>{_badge(QUOTE_LABELS[f['evidence']['status']], quote_tone)}"
                     f"{_badge(SUPPORT_LABELS[f['semantic_support']['status']], support_tone)}"
                     f"{_badge('unabhängige Bestätigung nicht geprüft', 'mid')}"
                     f'<br><span class="src">{e(_place_line(members[number], findings, passages))}</span>'
                     f'<br><span class="src">Abruf {e(p["source"].get("retrieval_id", "")[:12])} · '
                     f'SHA-256 {e(p["sha256"][:16])}…</span></li>')
    parts.append('<h2>Belege</h2><ol class="sources">' + "".join(items) + "</ol>")
    method = "".join(f"<li>{e(line)}</li>" for line in _method_lines(record))
    issues = "".join(f"<li>{e(i)}</li>" for i in list(record["issues"]) + list(record.get("problems") or []))
    parts.append(f'<h2>Methode und Grenzen</h2><ul class="method">{method}</ul>'
                 + (f'<p class="method"><strong>Prüfhinweise:</strong></p><ul class="method">{issues}</ul>'
                    if issues else ""))
    return ("<!doctype html><html lang=\"de\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f"<title>{e(title)}</title><style>{CSS}</style></head><body><main>"
            + "".join(parts) + "</main></body></html>\n")

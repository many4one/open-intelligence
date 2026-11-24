"""Pages for the Verlauf of each Vorschrift, Anlage and geänderte Vorschrift: ``verlauf.html``
(one row per chain, its state in every version and the statements referring to it) and one page
per chain (its text in each version, marked against the version before, the Begründung, and the
statements in date order between the versions).

The pages show what the Verlauf (``history.build``) and its Bezüge (``references.find``) hold;
they compute no state and no comparison of their own. Same rules as ``pages``: self-contained, no
script, all text escaped, links http(s) only.
"""

from __future__ import annotations

import re

from open_intelligence.comparison import history, references
from open_intelligence.comparison.pages import _context, _dated, _e, _local, _page, _pair_name, _source_link

State = history.State
STATE_CLASS = {State.NEW: "st-new", State.CHANGED: "st-changed", State.EDITORIAL: "st-editorial", State.UNCHANGED: "st-same",
               State.REMOVED: "st-gone", State.FIRST: "st-same"}
AMENDED_CLASS = {State.NEWLY_AMENDED: "st-new", State.BY_MASSGABE: "st-changed", State.AMENDMENT_DROPPED: "st-gone"}
NOTE = ("Zustand, Zitat und geteilter Wortlaut zeigen, wie sich eine Vorschrift entwickelt hat und welche "
        "Stellungnahmen sich vorher auf sie bezogen. Sie zeigen nicht, wer eine Änderung veranlasst hat.")
LEGEND = ('<p class="muted"><mark>markiert</mark>: Wortlaut neu oder geändert gegenüber der vorherigen Fassung; '
          '<mark class="spelling">gestrichelt</mark>: nur die Schreibweise; <del>durchgestrichen</del>: entfallen. '
          "Leerzeichen, die nur die Textextraktion aus dem PDF einfügt oder weglässt, sind nicht markiert.</p>")
SHORT_LEGEND = ('<p class="muted"><mark>markiert</mark>: neu oder geändert gegenüber der vorherigen Fassung; '
                "<del>durchgestrichen</del>: entfallen.</p>")


def page_name(chain_id: str) -> str:
    """The page of a chain: ``vorschrift-V3.html``, or ``geaendert-A2.html`` for a geänderte Vorschrift."""
    return f"geaendert-{chain_id}.html" if chain_id.startswith("A") else f"vorschrift-{chain_id}.html"


def _unit(number: str) -> str:
    return number if number.startswith("Anlage") else f"§ {number}"


def _named(step: history.Step):
    """Position or heading of a step that names a Vorschrift or Anlage, else None."""
    return step.position or step.heading


def _latest(chain: history.Chain):
    return next(_named(s) for s in reversed(chain.steps) if s and _named(s))


def _title(chain: history.Chain) -> str:
    if chain.amended:
        return chain.amended.label
    latest = _latest(chain)
    return f"{_unit(latest.number)} {latest.title}"


def _order_key(chain: history.Chain) -> tuple:
    latest = _latest(chain)
    digits = re.match(r"(?:Anlage )?(\d+)([a-z]?)", latest.number)
    return (latest.article or "", latest.kind == "anlage", int(digits.group(1)) if digits else 0,
            digits.group(2) if digits else latest.number)


def _sources(bezuege: list[references.Bezug], relation: str) -> set[str]:
    return {b.source for b in bezuege if b.relation == relation}


def _cell(chain: history.Chain, step: history.Step | None) -> str:
    if not step:
        return '<td class="empty">–</td>'
    state = step.state
    if chain.amended:
        extra = " (übernommen)" if step.carried else ""
        if step.massgaben:
            extra = f" (Maßgabe {', '.join(_e(n) for n in step.massgaben)})"
        return f'<td class="{AMENDED_CLASS.get(state, STATE_CLASS.get(state, ""))}">{_e(state)}{extra}</td>'
    named = _named(step)
    label = _unit(named.number) if named else ""
    extra = ""
    if step.renumbered_from:
        extra += f"<br><span class=muted>vorher {_e(step.renumbered_from)}</span>"
    if step.link and not step.link.certain:
        extra += "<br><span class=badge>Zuordnung zu entscheiden</span>"
    if step.split_from:
        extra += f"<br><span class=muted>geteilt aus {_e(_unit(step.split_from.number))}</span>"
    if step.merged_into:
        extra += f"<br><span class=muted>aufgegangen in {_e(_unit(step.merged_into.number))}</span>"
    return f'<td class="{STATE_CLASS.get(state, "")}">{_e(label)} {_e(state)}{extra}</td>'


def _row(chain: history.Chain, refs: references.References) -> str:
    bezuege = refs.of(chain.id)
    cited, shared = _sources(bezuege, references.ZITIERT), _sources(bezuege, references.GETEILT)
    cells = "".join(_cell(chain, step) for step in chain.steps)
    if chain.amended:
        return (f'<tr><td><a href="{page_name(chain.id)}">{_e(chain.amended.label)}</a></td>' + cells
                + f"<td>{len(cited) or ''}</td><td>{len(shared) or ''}</td></tr>")
    latest = _latest(chain)
    named = {b.source for b in bezuege if b.named}
    return (f'<tr><td><a href="{page_name(chain.id)}">{_e(_unit(latest.number))} {_e(latest.title)}</a></td>' + cells
            + f"<td>{len(cited) or ''}{' (' + str(len(named)) + ' mit Gesetzesangabe)' if named else ''}</td>"
            f"<td>{len(shared) or ''}</td></tr>")


def overview(result) -> str:
    """``verlauf.html`` of a comparison result (``run.Result``)."""
    record, verlauf, refs = result.record, result.history, result.references
    docs = {d["key"]: d for d in record["documents"]}
    head = "".join(f"<th>{_e(key)}: {_e(docs[key]['label'])}</th>" for key in verlauf.versions)
    rows = [_row(chain, refs) for chain in sorted(verlauf.chains, key=_order_key)]
    skipped = "".join(f"<li>{_e(key)}: {_e(docs[key]['label'])} – {_e(reason)}</li>" for key, reason in verlauf.skipped)
    skipped_html = (f"<div class=note>Nicht als Fassung verwendet:<ul>{skipped}</ul></div>" if skipped else "")
    unclear_html = ""
    if refs.unclear:
        items = "".join(f"<li>{_e(u['source'])}: „{_e(u['citation'])}“ – {_e(u['reason'])}</li>" for u in refs.unclear)
        unclear_html = (f"<details><summary>{len(refs.unclear)} Zitat{'e' if len(refs.unclear) != 1 else ''} "
                        f"mit unklarem Bezug</summary><ul>{items}</ul></details>")
    terms = refs.law_terms
    enacted = ("<h2>Eingeführt" + (f": {_e(' / '.join(terms))}" if terms else "") + "</h2>"
               "<div class=scroll><table><tr><th>Vorschrift / Anlage (neueste Fassung)</th>" + head
               + "<th>zitiert von</th><th>Wortlaut geteilt mit</th></tr>" + "".join(rows) + "</table></div>"
               + '<p class="muted">„Zuordnung zu entscheiden“: siehe <code>case matches</code> und <code>case match</code>.</p>'
               if rows else "")
    body = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(record["title"])}: Verlauf je Vorschrift</h1>'
            f'<p class="muted">Verfahren {_e(history.VERSION)} · ohne Sprachmodell · Fassungen in zeitlicher Reihenfolge; '
            f"die Beschlussempfehlung ist eine Synopse, keine Fassung.</p><div class=note>{_e(NOTE)}</div>" + skipped_html
            + enacted + _amended_overview(verlauf, refs, head) + _not_amended(refs, docs) + _massgaben_notes(verlauf)
            + unclear_html)
    return _page(f"{record['title']}: Verlauf", body)


def _shown(step: history.Step) -> str:
    """The step's text as HTML: changed words marked, removed words struck (see ``history.marked``)."""
    out = []
    for segment in step.shown:
        text = _e(segment.text)
        out.append({"wording": f"<mark>{text}</mark>", "spelling": f'<mark class="spelling">{text}</mark>',
                    "removed": f"<del>{text}</del> ", "removed_spelling": f'<del class="spelling">{text}</del> '}
                   .get(segment.kind, text))
    return "".join(out)


def _explanation(doc: dict, text: str, position: history.Position) -> str:
    for e in (doc.get("structure") or {}).get("explanations", []):
        if e["number"] == position.number and (e["article"] is None or e["article"] == position.article):
            return text[e["start"]:e["end"]].strip()
    return ""


def _massgabe_section(chain: history.Chain, step: history.Step, verlauf: history.History, key: str,
                      texts: dict) -> str:
    """A step of a Gesetzesbeschluss with Maßgaben: no text of its own, the Maßgaben quoted."""
    if step.carried:
        return "<p>unverändert angenommen (Gesetzesbeschluss mit Maßgaben, im Übrigen unverändert)</p>"
    items = {m["number"]: m for m in (verlauf.massgaben or {}).get("items", [])}
    text = texts.get(key, "")
    quoted = "".join(f"<div class=fulltext>{_e(text[items[n]['start']:items[n]['end']].strip())}</div>"
                     for n in step.massgaben or () if n in items)
    numbers = ", ".join(_e(n) for n in step.massgaben or ())
    if chain.amended:
        return f"<p><strong>{_e(chain.amended.label)}</strong> · {_e(step.state)} (Maßgabe {numbers})</p>" + quoted
    return (f"<p><strong>{_e(_unit(step.heading.number))} {_e(step.heading.title)}</strong> · durch Maßgabe geändert "
            f"(Maßgabe {numbers})</p>" + quoted)


def _since_note(step: history.Step) -> str:
    """The reading aid for a geänderte Vorschrift amended again after a gap (``Step.since``)."""
    if not step.since:
        return ""
    since = _e(step.since)
    if not any(segment.kind != "text" for segment in step.shown):
        return (f'<p class="muted">Lesehilfe: Die Änderungen lauten wie in {since}, der letzten Fassung, die diese '
                "Vorschrift geändert hat. Der Zustand „neu geändert“ gilt gegenüber der Fassung davor, die sie nicht "
                "ändert.</p>")
    return (f'<p class="muted">Lesehilfe: markiert gegenüber {since}, der letzten Fassung, die diese Vorschrift geändert '
            "hat. Der Zustand „neu geändert“ gilt gegenüber der Fassung davor, die sie nicht ändert.</p>" + LEGEND)


def _text_link(key: str, doc: dict) -> str:
    return (f' · <a href="{_e("text-" + key + ".html")}">{"Ausschnitte" if doc.get("excerpt_only") else "Volltext"}</a>'
            f"{_source_link(doc)}</p>")


def _version_section(result, chain: history.Chain, index: int, docs: dict, texts: dict) -> str:
    verlauf = result.history
    key = verlauf.versions[index]
    doc, step = docs[key], chain.steps[index]
    if step is None:
        return ""
    title = f'<h2 id="{_e(key)}">{_e(key)}: {_e(doc["label"])}{_dated(doc) if doc.get("date") else " (ohne Datum)"}</h2>'
    if step.state == State.AMENDMENT_DROPPED:
        return title + '<p class="st-gone">Änderung entfallen – diese Fassung ändert die Vorschrift nicht mehr</p>'
    if step.state == State.REMOVED:
        into = f" – aufgegangen in {_e(_unit(step.merged_into.number))}" if step.merged_into else ""
        return title + f'<p class="st-gone">gestrichen{into}</p>'
    if step.by_massgabe:
        return title + _massgabe_section(chain, step, verlauf, key, texts)
    if chain.amended:
        where = ", ".join(f"Artikel {_e(i.article)} Nr. {_e(i.number)}{_e(i.sub + ')') if i.sub else ''}"
                          for i in step.instructions)
        return (title + f"<p><strong>{_e(chain.amended.label)}</strong> · {_e(step.state)} · Änderung {where}"
                + _text_link(key, doc) + (LEGEND if step.compared else _since_note(step))
                + f"<div class=fulltext>{_shown(step)}</div>")
    p = step.position
    lines = [f"<p><strong>{_e(_unit(p.number))} {_e(p.title)}</strong> · {_e(step.state)}"]
    if step.renumbered_from:
        lines.append(f" · vorher {_e(step.renumbered_from)}")
    if step.split_from:
        lines.append(f" · geteilt aus {_e(_unit(step.split_from.number))} ({_e(step.split_from.version)})")
    link = step.link
    if link and link.decided:
        lines.append(f" · Zuordnung bestätigt von {_e(link.decided['by'])} ({_e(link.decided['at'][:10])})")
    elif link and not link.certain:
        previous = _named(chain.steps[index - 1])
        lines.append(f' · <span class=badge>Zuordnung zu entscheiden</span> (Ähnlichkeit {link.similarity:.2f}): '
                     f'<code>case match {_e(result.record.get("case") or "NAME")} {_e(link.source.version)} '
                     f'"{_e(_unit(previous.number))}" {_e(key)} "{_e(_unit(p.number))}" --same</code> oder <code>--different</code>')
    lines.append(_text_link(key, doc))
    legend = SHORT_LEGEND if step.compared and step.state in history.CHANGED_STATES else ""
    explanation = _explanation(doc, texts.get(key, ""), p)
    explained = (f"<details><summary>Begründung in {_e(key)}</summary><div class=fulltext>{_e(explanation)}</div></details>"
                 if explanation else "")
    return title + "".join(lines) + legend + f"<div class=fulltext>{_shown(step)}</div>" + explained


def _statement_section(source_key: str, bezuege: list[references.Bezug], docs: dict, texts: dict) -> str:
    doc = docs[source_key]
    items = []
    for b in bezuege:
        if b.relation == references.ZITIERT:
            start, end = b.source_chars
            text = texts.get(source_key, "").translate(str.maketrans({"\u202f": " ", "\r": " "}))
            before, after = _context(text, start, end)
            items.append(f"<li>zitiert in {_e(b.version)} als „{_e(b.citation)}“ "
                         f"({'mit' if b.named else 'ohne'} Gesetzesangabe): <span class=ctx>{_e(before)}</span> "
                         f"<mark>{_e(text[start:end])}</mark> <span class=ctx>{_e(after)}</span></li>")
        else:
            new = " · neu gegenüber früheren Fassungen" if b.new_vs_earlier else ""
            items.append(f"<li>Wortlaut geteilt mit {_e(b.version)}: {b.equal_tokens} gleiche Wörter{new} · "
                         f'<a href="{_e(_pair_name({"source": source_key, "target": b.version}))}">Gegenüberstellung</a></li>')
    return (f'<div class="match"><h3>{_local(doc)}{_dated(doc) if doc.get("date") else " (ohne Datum)"}'
            f"{_source_link(doc)}</h3><ul>{''.join(items)}</ul></div>")


def chain_page(result, chain: history.Chain, docs: dict, texts: dict) -> str:
    """The page of one chain (``page_name``): its versions and the statements referring to it, in
    date order."""
    verlauf = result.history
    events = []  # (date, order, index, html)
    for index, key in enumerate(verlauf.versions):
        section = _version_section(result, chain, index, docs, texts)
        if section:
            events.append((docs[key].get("date") or "9999", 0, index, section))
    by_source: dict[str, list[references.Bezug]] = {}
    for b in result.references.of(chain.id):
        by_source.setdefault(b.source, []).append(b)
    for number, (source_key, entries) in enumerate(by_source.items()):
        events.append((docs[source_key].get("date") or "9999", 1, number,
                       _statement_section(source_key, entries, docs, texts)))
    states = " → ".join(f"{key} {_e(step.state) if step else '–'}" for key, step in zip(verlauf.versions, chain.steps))
    sections = "".join(html for *_, html in sorted(events, key=lambda e: e[:3]))
    back = '<p><a href="verlauf.html">← Verlauf</a> · <a href="index.html">Übersicht</a></p>'
    if chain.amended:
        body = (back + f"<h1>{_e(chain.amended.label)}</h1><p class=muted>Geänderte Vorschrift · {states}</p>"
                f"<div class=note>{_e(NOTE)} Gezeigt sind die Änderungen des Entwurfs, nicht der geänderte Wortlaut. "
                "Stellungnahmen stehen in zeitlicher Reihenfolge zwischen den Fassungen.</div>" + sections)
    else:
        body = (back + f"<h1>{_e(_title(chain))}</h1><p class=muted>{states}</p>"
                f"<div class=note>{_e(NOTE)} Stellungnahmen stehen in zeitlicher Reihenfolge zwischen den Fassungen.</div>"
                + sections)
    return _page(_title(chain), body)


def _amended_overview(verlauf: history.History, refs: references.References, head: str) -> str:
    """One collapsible block per amended law, the laws with most references from statements first."""
    if not verlauf.amended:
        return ""
    laws: dict[str, list[history.Chain]] = {}
    for chain in verlauf.amended:
        laws.setdefault(chain.amended.law_key, []).append(chain)
    referring = {law: {b.source for c in group for b in refs.of(c.id)} for law, group in laws.items()}
    order = sorted(laws, key=lambda law: (-len(referring[law]), list(laws).index(law)))
    blocks = []
    for law in order:
        rows = "".join(_row(chain, refs) for chain in laws[law])
        blocks.append(f"<details><summary>{_e(law)} – {len(laws[law])} geänderte Vorschrift"
                      f"{'en' if len(laws[law]) != 1 else ''} · {len(referring[law])} Stellungnahme"
                      f"{'n' if len(referring[law]) != 1 else ''} mit Bezug</summary>"
                      "<div class=scroll><table><tr><th>Geänderte Vorschrift</th>" + head
                      + "<th>zitiert von</th><th>Wortlaut geteilt mit</th></tr>" + rows + "</table></div></details>")
    return ("<h2>Geänderte Gesetze</h2><p class=muted>Je geändertem Gesetz die Vorschriften, die der Entwurf ändert; "
            "Inhalt sind die Änderungen des Entwurfs, nicht der geänderte Wortlaut. Gesetze mit den meisten Bezügen aus "
            "Stellungnahmen zuerst. „redaktionell geändert“: nur die Schreibweise ist anders (etwa „zu Grunde“ / "
            "„zugrunde“), der Wortlaut sonst gleich.</p>" + "".join(blocks))


def _not_amended(refs: references.References, docs: dict) -> str:
    if not refs.not_amended:
        return ""
    grouped: dict[tuple, list[dict]] = {}
    for entry in refs.not_amended:
        grouped.setdefault((entry["law"], entry["unit"]), []).append(entry)
    rows = []
    for (law, unit), items in sorted(grouped.items(), key=lambda kv: (-len({i["source"] for i in kv[1]}), kv[0])):
        sources = list(dict.fromkeys(i["source"] for i in items))
        rows.append(f"<tr><td>{_e(law)} {_e(unit)}</td><td>{len(sources)}</td><td>"
                    + ", ".join(_local(docs[s]) for s in sources if s in docs) + f"</td><td>„{_e(items[0]['citation'])}“</td></tr>")
    return ("<h2>Im Entwurf nicht geändert</h2><p class=muted>Paragrafen geänderter Gesetze, die Stellungnahmen zitieren, "
            "die der Entwurf in der Fassung zum Datum der Stellungnahme aber nicht ändert.</p>"
            "<div class=scroll><table><tr><th>Vorschrift</th><th>Stellungnahmen</th><th></th><th>Beispiel</th></tr>"
            + "".join(rows) + "</table></div>")


def _massgaben_notes(verlauf: history.History) -> str:
    massgaben = verlauf.massgaben
    if not massgaben:
        return ""
    notes = [f"<li>Maßgabe {_e(m['number'])}: {_e(m['head'][:160])}</li>" for m in massgaben.get("unresolved", [])]
    notes += [f"<li>Maßgabe {_e(m['number'])} fügt Artikel {_e(a['number'])} ein: {_e(a['title'])}</li>"
              for m in massgaben.get("items", []) for a in m.get("inserted_articles", [])]
    return (f"<details><summary>Maßgaben ohne zuordenbare Vorschrift ({len(notes)})</summary><ul>{''.join(notes)}"
            "</ul></details>" if notes else "")

"""Pages for the history of each Vorschrift: ``verlauf.html`` (one row per Vorschrift or
annex, its state in every version and the statements referring to it) and one page per
Vorschrift (its text in each version with a word diff to the version before, the Begründung,
and the statements in date order between the versions).

Same rules as ``pages``: self-contained, no script, all text escaped, links http(s) only.
"""

from __future__ import annotations

import re

from open_intelligence.comparison import history
from open_intelligence.comparison.pages import _context, _dated, _e, _local, _page, _pair_name, _source_link

State = history.State
STATE_CLASS = {State.NEW: "st-new", State.CHANGED: "st-changed", State.EDITORIAL: "st-editorial", State.UNCHANGED: "st-same",
               State.REMOVED: "st-gone", State.FIRST: "st-same"}
NOTE = ("Zustand, Zitat und geteilter Wortlaut zeigen, wie sich eine Vorschrift entwickelt hat und welche "
        "Stellungnahmen sich vorher auf sie bezogen. Sie zeigen nicht, wer eine Änderung veranlasst hat.")


def page_name(chain: dict) -> str:
    return f"vorschrift-{chain['id']}.html"


def _unit(step: dict) -> str:
    number = step["number"]
    return number if number.startswith("Anlage") else f"§ {number}"


def _latest(chain: dict) -> dict:
    return next(s for s in reversed(chain["steps"]) if s and "number" in s)


def _order_key(chain: dict) -> tuple:
    step = _latest(chain)
    digits = re.match(r"(?:Anlage )?(\d+)([a-z]?)", step["number"])
    return (step.get("article") or "", step.get("kind") == "anlage", int(digits.group(1)) if digits else 0,
            digits.group(2) if digits else step["number"])


def _sources_of(chain: dict, relation: str) -> set[str]:
    return {s["source"] for s in chain.get("statements", []) if s["relation"] == relation}


def _cell(step: dict | None) -> str:
    if not step:
        return '<td class="empty">–</td>'
    state = step["state"]
    label = _unit(step) if "number" in step else ""
    extra = ""
    if step.get("renumbered_from"):
        extra += f"<br><span class=muted>vorher {_e(step['renumbered_from'])}</span>"
    if step.get("link") and not step["link"]["certain"]:
        extra += "<br><span class=badge>Zuordnung zu entscheiden</span>"
    if step.get("split_from"):
        extra += f"<br><span class=muted>geteilt aus {_e(_unit(step['split_from']))}</span>"
    if step.get("merged_into"):
        extra += f"<br><span class=muted>aufgegangen in {_e(_unit(step['merged_into']))}</span>"
    return f'<td class="{STATE_CLASS.get(state, "")}">{_e(label)} {_e(state)}{extra}</td>'


def overview(record: dict) -> str:
    result = record["history"]
    docs = {d["key"]: d for d in record["documents"]}
    head = "".join(f"<th>{_e(key)}: {_e(docs[key]['label'])}</th>" for key in result["versions"])
    rows = []
    for chain in sorted(result["chains"], key=_order_key):
        latest = _latest(chain)
        cited, shared = _sources_of(chain, "zitiert"), _sources_of(chain, "Wortlaut geteilt")
        named = {s["source"] for s in chain.get("statements", []) if s.get("named")}
        rows.append(f'<tr><td><a href="{page_name(chain)}">{_e(_unit(latest))} {_e(latest["title"])}</a></td>'
                    + "".join(_cell(step) for step in chain["steps"])
                    + f"<td>{len(cited) or ''}{' (' + str(len(named)) + ' mit Gesetzesangabe)' if named else ''}</td>"
                    f"<td>{len(shared) or ''}</td></tr>")
    skipped = "".join(f"<li>{_e(x['version'])}: {_e(docs[x['version']]['label'])} – {_e(x['reason'])}</li>"
                      for x in result.get("skipped") or [])
    skipped_html = (f"<div class=note>Nicht als Fassung verwendet:<ul>{skipped}</ul></div>" if skipped else "")
    unclear = result.get("unclear") or []
    unclear_html = ""
    if unclear:
        items = "".join(f"<li>{_e(u['source'])}: „{_e(u['citation'])}“ – {_e(u['reason'])}</li>" for u in unclear)
        unclear_html = (f"<details><summary>{len(unclear)} Zitat{'e' if len(unclear) != 1 else ''} mit unklarem Bezug"
                        f"</summary><ul>{items}</ul></details>")
    terms = (result.get("references") or {}).get("law_terms") or []
    enacted = ("<h2>Eingeführt" + (f": {_e(' / '.join(terms))}" if terms else "") + "</h2>"
               "<div class=scroll><table><tr><th>Vorschrift / Anlage (neueste Fassung)</th>" + head
               + "<th>zitiert von</th><th>Wortlaut geteilt mit</th></tr>" + "".join(rows) + "</table></div>"
               + '<p class="muted">„Zuordnung zu entscheiden“: siehe <code>case matches</code> und <code>case match</code>.</p>'
               if rows else "")
    body = (f'<p><a href="index.html">← Übersicht</a></p><h1>{_e(record["title"])}: Verlauf je Vorschrift</h1>'
            f'<p class="muted">Verfahren {_e(result["method"])} · ohne Sprachmodell · Fassungen in zeitlicher Reihenfolge; '
            f"die Beschlussempfehlung ist eine Synopse, keine Fassung.</p><div class=note>{_e(NOTE)}</div>" + skipped_html
            + enacted + _amended_overview(record, docs) + _not_amended(record, docs) + _massgaben_notes(record)
            + unclear_html)
    return _page(f"{record['title']}: Verlauf", body)


def _body(text: str, step: dict) -> str:
    """The unit's text without its heading line and without page headers."""
    segment = text[step["start"]:step["end"]]
    newline = segment.find("\n")
    return history.clean(segment[newline + 1:] if newline >= 0 else "").strip()


def _diff_words_html(later: str, a: list, b: list) -> str:
    """``later`` with its changed words marked and removed words struck, by the same comparison
    as the result (``history.compare_words``): wording changes marked, spelling changes marked as
    such, extraction artefacts (spacing between the same letters) not marked."""
    out, position = [], 0
    for kind, i1, i2, j1, j2 in history.compare_words([w.norm for w in a], [w.norm for w in b],
                                                      [w.spaced for w in a], [w.spaced for w in b]):
        if j2 > j1:
            out.append(_e(later[position:b[j1].start]))
        if kind in ("wording", "spelling") and i2 > i1:
            css = ' class="spelling"' if kind == "spelling" else ""
            out.append(f"<del{css}>{_e(' '.join(w.shown for w in a[i1:i2]))}</del> ")
        if j2 > j1:
            span = _e(later[b[j1].start:b[j2 - 1].end])
            out.append({"wording": f"<mark>{span}</mark>", "spelling": f'<mark class="spelling">{span}</mark>'}
                       .get(kind, span))
            position = b[j2 - 1].end
    out.append(_e(later[position:]))
    return "".join(out)


def _diff_html(earlier: str, later: str) -> str:
    """``later`` marked against ``earlier`` (texts of a Vorschrift, read with ``history.words``)."""
    return _diff_words_html(later, history.words(earlier), history.words(later))


LEGEND = ('<p class="muted"><mark>markiert</mark>: Wortlaut neu oder geändert gegenüber der vorherigen Fassung; '
          '<mark class="spelling">gestrichelt</mark>: nur die Schreibweise; <del>durchgestrichen</del>: entfallen. '
          "Leerzeichen, die nur die Textextraktion aus dem PDF einfügt oder weglässt, sind nicht markiert.</p>")


def _explanation(doc: dict, text: str, step: dict) -> str:
    for e in (doc.get("structure") or {}).get("explanations", []):
        if e["number"] == step["number"] and (e["article"] is None or e["article"] == step.get("article")):
            return text[e["start"]:e["end"]].strip()
    return ""


def _version_section(record: dict, chain: dict, index: int, docs: dict, texts: dict) -> str:
    key = record["history"]["versions"][index]
    doc, step = docs[key], chain["steps"][index]
    title = f'<h2 id="{_e(key)}">{_e(key)}: {_e(doc["label"])}{_dated(doc) if doc.get("date") else " (ohne Datum)"}</h2>'
    if step is None:
        return ""
    if "number" not in step:  # gestrichen
        into = f" – aufgegangen in {_e(_unit(step['merged_into']))}" if step.get("merged_into") else ""
        return title + f'<p class="st-gone">gestrichen{into}</p>'
    if "start" not in step:  # a Gesetzesbeschluss with Maßgaben: no full text of its own
        if step.get("carried"):
            return title + "<p>unverändert angenommen (Gesetzesbeschluss mit Maßgaben, im Übrigen unverändert)</p>"
        items = {m["number"]: m for m in (record["history"].get("massgaben") or {}).get("items", [])}
        text = texts.get(key, "")
        quoted = "".join(f"<div class=fulltext>{_e(text[items[n]['start']:items[n]['end']].strip())}</div>"
                         for n in step.get("massgaben", []) if n in items)
        return title + f"<p><strong>{_e(_unit(step))} {_e(step['title'])}</strong> · durch Maßgabe geändert " \
                       f"(Maßgabe {', '.join(_e(n) for n in step.get('massgaben', []))})</p>" + quoted
    lines = [f"<p><strong>{_e(_unit(step))} {_e(step['title'])}</strong> · {_e(step['state'])}"]
    if step.get("renumbered_from"):
        lines.append(f" · vorher {_e(step['renumbered_from'])}")
    if step.get("split_from"):
        lines.append(f" · geteilt aus {_e(_unit(step['split_from']))} ({_e(step['split_from']['version'])})")
    link = step.get("link")
    if link and link.get("decided"):
        lines.append(f" · Zuordnung bestätigt von {_e(link['decided']['by'])} ({_e(link['decided']['at'][:10])})")
    elif link and not link["certain"]:
        previous = chain["steps"][index - 1]
        lines.append(f' · <span class=badge>Zuordnung zu entscheiden</span> (Ähnlichkeit {link["similarity"]:.2f}): '
                     f'<code>case match {_e(record.get("case") or "NAME")} {_e(link["from"]["version"])} '
                     f'"{_e(_unit(previous))}" {_e(key)} "{_e(_unit(step))}" --same</code> oder <code>--different</code>')
    lines.append(f' · <a href="{_e("text-" + key + ".html")}">{"Ausschnitte" if doc.get("excerpt_only") else "Volltext"}</a>{_source_link(doc)}</p>')
    text = texts.get(key, "")
    previous = chain["steps"][index - 1] if index and link else None
    body = (_diff_html(_body(texts.get(record["history"]["versions"][index - 1], ""), previous), _body(text, step))
            if previous else _e(_body(text, step)))
    legend = ('<p class="muted"><mark>markiert</mark>: neu oder geändert gegenüber der vorherigen Fassung; '
              "<del>durchgestrichen</del>: entfallen.</p>" if previous and step["state"] in history.CHANGED_STATES else "")
    explanation = _explanation(doc, text, step)
    explained = (f"<details><summary>Begründung in {_e(key)}</summary><div class=fulltext>{_e(explanation)}</div></details>"
                 if explanation else "")
    return title + "".join(lines) + legend + f"<div class=fulltext>{body}</div>" + explained


def _statement_section(record: dict, source_key: str, entries: list[dict], docs: dict, texts: dict) -> str:
    doc = docs[source_key]
    items = []
    for s in entries:
        if s["relation"] == "zitiert":
            start, end = s["source_chars"]
            text = texts.get(source_key, "").translate(str.maketrans({" ": " ", "\r": " "}))
            before, after = _context(text, start, end)
            items.append(f"<li>zitiert in {_e(s['version'])} als „{_e(s['citation'])}“ "
                         f"({'mit' if s['named'] else 'ohne'} Gesetzesangabe): <span class=ctx>{_e(before)}</span> "
                         f"<mark>{_e(text[start:end])}</mark> <span class=ctx>{_e(after)}</span></li>")
        else:
            new = " · neu gegenüber früheren Fassungen" if s.get("new_vs_earlier") else ""
            items.append(f"<li>Wortlaut geteilt mit {_e(s['version'])}: {s['equal_tokens']} gleiche Wörter{new} · "
                         f'<a href="{_e(_pair_name({"source": source_key, "target": s["version"]}))}">Gegenüberstellung</a></li>')
    return (f'<div class="match"><h3>{_local(doc)}{_dated(doc) if doc.get("date") else " (ohne Datum)"}'
            f"{_source_link(doc)}</h3><ul>{''.join(items)}</ul></div>")


def unit_page(record: dict, chain: dict, docs: dict, texts: dict) -> str:
    result = record["history"]
    latest = _latest(chain)
    events = []  # (date, order, html)
    for index, key in enumerate(result["versions"]):
        section = _version_section(record, chain, index, docs, texts)
        if section:
            events.append((docs[key].get("date") or "9999", 0, index, section))
    by_source: dict[str, list[dict]] = {}
    for s in chain.get("statements", []):
        by_source.setdefault(s["source"], []).append(s)
    for number, (source_key, entries) in enumerate(by_source.items()):
        events.append((docs[source_key].get("date") or "9999", 1, number,
                       _statement_section(record, source_key, entries, docs, texts)))
    states = " → ".join(f"{key} {_e(step['state']) if step else '–'}" for key, step in zip(result["versions"], chain["steps"]))
    body = (f'<p><a href="verlauf.html">← Verlauf</a> · <a href="index.html">Übersicht</a></p>'
            f"<h1>{_e(_unit(latest))} {_e(latest['title'])}</h1><p class=muted>{states}</p>"
            f"<div class=note>{_e(NOTE)} Stellungnahmen stehen in zeitlicher Reihenfolge zwischen den Fassungen.</div>"
            + "".join(html for *_, html in sorted(events, key=lambda e: e[:3])))
    return _page(f"{_unit(latest)} {latest['title']}", body)


# --- G1b: amended provisions ("BGB § 356b") ---------------------------------------------------------

def amended_page_name(chain: dict) -> str:
    return f"geaendert-{chain['id']}.html"


def _acell(step: dict | None) -> str:
    if not step:
        return '<td class="empty">–</td>'
    state = step["state"]
    extra = " (übernommen)" if step.get("carried") else ""
    if step.get("massgaben"):
        extra = f" (Maßgabe {', '.join(_e(n) for n in step['massgaben'])})"
    css = {State.NEWLY_AMENDED: "st-new", State.BY_MASSGABE: "st-changed", State.AMENDMENT_DROPPED: "st-gone"}.get(
        state, STATE_CLASS.get(state, ""))
    return f'<td class="{css}">{_e(state)}{extra}</td>'


def _amended_overview(record: dict, docs: dict) -> str:
    """One collapsible block per amended law, the laws with most references from statements first."""
    amended = record["history"].get("amended") or {}
    chains = amended.get("chains") or []
    if not chains:
        return ""
    head = "".join(f"<th>{_e(key)}: {_e(docs[key]['label'])}</th>" for key in amended["versions"])
    laws: dict[str, list[dict]] = {}
    for chain in chains:
        laws.setdefault(chain["law_key"], []).append(chain)
    referring = {law: {s["source"] for c in group for s in c.get("statements", [])} for law, group in laws.items()}
    order = sorted(laws, key=lambda law: (-len(referring[law]), list(laws).index(law)))
    blocks = []
    for law in order:
        rows = []
        for chain in laws[law]:
            cited, shared = _sources_of(chain, "zitiert"), _sources_of(chain, "Wortlaut geteilt")
            rows.append(f'<tr><td><a href="{amended_page_name(chain)}">{_e(chain["label"])}</a></td>'
                        + "".join(_acell(step) for step in chain["steps"])
                        + f"<td>{len(cited) or ''}</td><td>{len(shared) or ''}</td></tr>")
        blocks.append(f"<details><summary>{_e(law)} – {len(laws[law])} geänderte Vorschrift"
                      f"{'en' if len(laws[law]) != 1 else ''} · {len(referring[law])} Stellungnahme"
                      f"{'n' if len(referring[law]) != 1 else ''} mit Bezug</summary>"
                      "<div class=scroll><table><tr><th>Geänderte Vorschrift</th>" + head
                      + "<th>zitiert von</th><th>Wortlaut geteilt mit</th></tr>" + "".join(rows) + "</table></div></details>")
    return ("<h2>Geänderte Gesetze</h2><p class=muted>Je geändertem Gesetz die Vorschriften, die der Entwurf ändert; "
            "Inhalt sind die Änderungen des Entwurfs, nicht der geänderte Wortlaut. Gesetze mit den meisten Bezügen aus "
            "Stellungnahmen zuerst. „redaktionell geändert“: nur die Schreibweise ist anders (etwa „zu Grunde“ / "
            "„zugrunde“), der Wortlaut sonst gleich.</p>" + "".join(blocks))


def _not_amended(record: dict, docs: dict) -> str:
    entries = ((record["history"].get("amended") or {}).get("not_amended")) or []
    if not entries:
        return ""
    grouped: dict[tuple, list[dict]] = {}
    for entry in entries:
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


def _massgaben_notes(record: dict) -> str:
    massgaben = record["history"].get("massgaben")
    if not massgaben:
        return ""
    notes = [f"<li>Maßgabe {_e(m['number'])}: {_e(m['head'][:160])}</li>" for m in massgaben.get("unresolved", [])]
    notes += [f"<li>Maßgabe {_e(m['number'])} fügt Artikel {_e(a['number'])} ein: {_e(a['title'])}</li>"
              for m in massgaben.get("items", []) for a in m.get("inserted_articles", [])]
    return (f"<details><summary>Maßgaben ohne zuordenbare Vorschrift ({len(notes)})</summary><ul>{''.join(notes)}"
            "</ul></details>" if notes else "")


def _instructions_words(text: str, step: dict, chain: dict) -> tuple[str, list]:
    return history.instruction_words(text, step["instructions"], chain.get("kind"), chain.get("target"))


def _amended_version_section(record: dict, chain: dict, index: int, docs: dict, texts: dict) -> str:
    amended = record["history"]["amended"]
    key = amended["versions"][index]
    doc, step = docs[key], chain["steps"][index]
    if step is None:
        return ""
    title = f'<h2 id="{_e(key)}">{_e(key)}: {_e(doc["label"])}{_dated(doc) if doc.get("date") else " (ohne Datum)"}</h2>'
    if step["state"] == State.AMENDMENT_DROPPED:
        return title + '<p class="st-gone">Änderung entfallen – diese Fassung ändert die Vorschrift nicht mehr</p>'
    if step.get("carried"):
        return title + "<p>unverändert angenommen (Gesetzesbeschluss mit Maßgaben, im Übrigen unverändert)</p>"
    if "instructions" not in step:  # by Maßgabe
        items = {m["number"]: m for m in (record["history"].get("massgaben") or {}).get("items", [])}
        text = texts.get(key, "")
        quoted = "".join(f"<div class=fulltext>{_e(text[items[n]['start']:items[n]['end']].strip())}</div>"
                         for n in step.get("massgaben", []) if n in items)
        return title + f"<p><strong>{_e(chain['label'])}</strong> · {_e(step['state'])} " \
                       f"(Maßgabe {', '.join(_e(n) for n in step.get('massgaben', []))})</p>" + quoted
    where = ", ".join(f"Artikel {_e(i['article'])} Nr. {_e(i['number'])}{_e(i['sub'] + ')') if i['sub'] else ''}"
                      for i in step["instructions"])
    text, later_words = _instructions_words(texts.get(key, ""), step, chain)
    before = next((j for j in range(index - 1, -1, -1)
                   if chain["steps"][j] and "instructions" in chain["steps"][j]), None)
    previous = chain["steps"][before] if before is not None else None
    changed = previous and step["state"] in history.CHANGED_STATES
    body = (_diff_words_html(text, _instructions_words(texts.get(amended["versions"][before], ""), previous, chain)[1],
                             later_words) if changed else _e(text))
    legend = LEGEND if changed else ""
    return (title + f"<p><strong>{_e(chain['label'])}</strong> · {_e(step['state'])} · Änderung {where} · "
            f'<a href="{_e("text-" + key + ".html")}">{"Ausschnitte" if doc.get("excerpt_only") else "Volltext"}</a>{_source_link(doc)}</p>' + legend
            + f"<div class=fulltext>{body}</div>")


def amended_page(record: dict, chain: dict, docs: dict, texts: dict) -> str:
    amended = record["history"]["amended"]
    events = []
    for index, key in enumerate(amended["versions"]):
        section = _amended_version_section(record, chain, index, docs, texts)
        if section:
            events.append((docs[key].get("date") or "9999", 0, index, section))
    by_source: dict[str, list[dict]] = {}
    for s in chain.get("statements", []):
        by_source.setdefault(s["source"], []).append(s)
    for number, (source_key, entries) in enumerate(by_source.items()):
        events.append((docs[source_key].get("date") or "9999", 1, number,
                       _statement_section(record, source_key, entries, docs, texts)))
    states = " → ".join(f"{key} {_e(step['state']) if step else '–'}" for key, step in zip(amended["versions"], chain["steps"]))
    body = (f'<p><a href="verlauf.html">← Verlauf</a> · <a href="index.html">Übersicht</a></p>'
            f"<h1>{_e(chain['label'])}</h1><p class=muted>Geänderte Vorschrift · {states}</p>"
            f"<div class=note>{_e(NOTE)} Gezeigt sind die Änderungen des Entwurfs, nicht der geänderte Wortlaut. "
            "Stellungnahmen stehen in zeitlicher Reihenfolge zwischen den Fassungen.</div>"
            + "".join(html for *_, html in sorted(events, key=lambda e: e[:3])))
    return _page(chain["label"], body)

"""Source coverage of a case (Quellenabdeckung): which organisations the case knows of, which
of their papers it compares, which it only proposes or cannot read, which papers say the same,
and which searches this rests on.

Computed only from what is stored: the case's members, the searches recorded while collecting
and the stored statement texts. Nothing is fetched. The overview names its basis; it says
nothing about organisations no search reached. Hearings and ministry consultations have a
connector, but only for the pages a person names: the overview counts what the case holds from
them and says that other hearings or consultations stay unchecked. Sources without a connector are
listed as not covered.
"""

from __future__ import annotations

import re

from open_intelligence.cases.store import CaseError, CaseStore, Method, Unreadable, left_out_note
from open_intelligence.data import addresses
from open_intelligence.documents import reuse

SHINGLE = 5        # words per shingle
SAME_TEXT = 0.8    # Jaccard similarity of shingles from which two papers count as (nearly) the same
CONTAINED = 0.9    # share of the shorter paper's shingles found in the longer: it stands largely in it
# Sources with a connector that reads one page at a time: (method, source, page key in found_by, command).
BY_PAGE = ((Method.HEARING, "Stellungnahmen aus Anhörungen im Bundestag", "hearing_url", "case hearing"),
           (Method.CONSULTATION, "Stellungnahmen an das Ministerium zum Referentenentwurf (Verbändebeteiligung)",
            "consultation_url", "case consultation"))
NOT_COVERED = ("Geladene der Anhörungen im Bundestag (Sachverständigenlisten)",
               "Papiere an andere Stellen (z. B. OECD, Fachgremien)")
GROUPS = (("compared", "Ausgewertet", "mindestens eine bestätigte Stellungnahme wird verglichen"),
          ("proposed", "Zu bestätigen", "Stellungnahmen gefunden, aber noch nicht bestätigt (z. B. nur über einen "
                                        "Themenbegriff gefunden)"),
          ("rejected", "Verworfen", "alle gefundenen Stellungnahmen bei der Prüfung verworfen (anderes Vorhaben)"),
          ("no_text", "Ohne Text im Register", "Stellungnahme genannt, aber kein Text im Register"),
          ("no_statement", "Ohne Stellungnahme zum Vorhaben", "Registereintrag nennt das Vorhaben, aber keine "
                                                              "Stellungnahme dazu"))
_STRENGTH = ("printed-matter", "title", "manual", "topic")


def _hidden_note(count: int) -> str:
    """The note on the rows the overview leaves out: ``left_out_note``, and that they are still counted."""
    return left_out_note(count, "rows") + "; gezählt ist es weiter"


def shingles(text: str) -> set[tuple[str, ...]]:
    words = [t.norm for t in reuse.tokens(text)]
    return {tuple(words[i:i + SHINGLE]) for i in range(max(len(words) - SHINGLE + 1, 0))}


def _same_text(texts: dict[int, str]) -> tuple[list[list[int]], list[tuple[int, int, float]]]:
    """Groups of member ids whose texts are the same or nearly the same (shingle Jaccard), and
    pairs (shorter, longer, share) of papers in different groups where the shorter stands largely
    in the longer (a part of a joint paper, or the paper with a cover letter)."""
    shingles_of = {m: shingles(t) for m, t in texts.items()}
    contained = []
    parent = {m: m for m in texts}

    def root(m):
        while parent[m] != m:
            parent[m] = parent[parent[m]]
            m = parent[m]
        return m
    ids = sorted(texts)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            sa, sb = shingles_of[a], shingles_of[b]
            if not (sa and sb):
                continue
            shared = len(sa & sb)
            if shared / len(sa | sb) >= SAME_TEXT:
                parent[root(b)] = root(a)
            elif shared / min(len(sa), len(sb)) >= CONTAINED:
                shorter, longer = (a, b) if len(sa) <= len(sb) else (b, a)
                contained.append((shorter, longer, round(shared / min(len(sa), len(sb)), 2)))
    groups: dict[int, list[int]] = {}
    for m in ids:
        groups.setdefault(root(m), []).append(m)
    # one line per pair of groups: the strongest containment between them
    best: dict[tuple[int, int], tuple[int, int, float]] = {}
    for shorter, longer, share in contained:
        key = (root(shorter), root(longer))
        if key[0] != key[1] and share > best.get(key, (0, 0, 0))[2]:
            best[key] = (shorter, longer, share)
    return [g for g in groups.values() if len(g) > 1], sorted(best.values(), key=lambda c: (-c[2], c[0], c[1]))


def _organisation(label: str) -> str:
    """The organisation from a member label ("Lobbyregister R001: Name", "Name: Stellungnahme …")."""
    label = re.sub(r"^Lobbyregister R\d{6}: ", "", label)
    return label.split(": Stellungnahme", 1)[0].strip()


def build(store: CaseStore, name: str, authority) -> dict:
    """The coverage overview of case ``name`` (see the module description)."""
    case, members = store.get(name), store.members(name)
    register = [m for m in members if m.found_by.method is Method.LOBBYREGISTER or m.found_by.get("register_number")]
    orgs: dict[str, dict] = {}
    for m in register:
        key = m.found_by.get("register_number") or _organisation(m.label)
        org = orgs.setdefault(key, {"register_number": m.found_by.get("register_number") or "", "name": "",
                                    "link": "", "matches": set(), "statements": [], "originals": set()})
        org["originals"].add(m.sha256)
        if m.role == "hint" and not m.found_by.get("statement") and not m.pointer.startswith("/statements"):
            org["name"], org["link"] = _organisation(m.label), m.link
        else:
            org["name"] = org["name"] or _organisation(m.label)
            org["statements"].append(m)
        if m.found_by.get("match"):
            org["matches"].add(m.found_by.get("match"))
    texts = {}
    for m in register:
        if m.role != "source":
            continue
        try:
            texts[m.id] = store.text(m, authority=authority)
        except Unreadable:
            continue  # a text that cannot be read is not compared for sameness
    same, contained = _same_text(texts)
    by_id = {m.id: m for m in register}
    rejected = {i for i, r in store.reviews(name).items() if r["decision"] == "rejected"}
    rows = []
    for org in orgs.values():
        sources = [m for m in org["statements"] if m.role == "source"]
        open_ = [m for m in sources if m.status == "proposed" and m.id not in rejected]
        if any(m.status == "confirmed" for m in sources):
            group = "compared"
        elif open_:
            group = "proposed"
        elif sources:
            group = "rejected"
        elif org["statements"]:
            group = "no_text"
        else:
            group = "no_statement"
        rows.append({"_originals": org["originals"],
                     "register_number": org["register_number"], "name": org["name"], "link": org["link"],
                     "group": group,
                     "match": next((s for s in _STRENGTH if s in org["matches"]), ""),
                     "compared": sum(1 for m in sources if m.status == "confirmed"),
                     "proposed": len(open_),
                     "rejected": sum(1 for m in sources if m.id in rejected),
                     "no_text": sum(1 for m in org["statements"] if m.role != "source")})
    rows.sort(key=lambda r: ([g for g, _, _ in GROUPS].index(r["group"]), r["name"].lower()))
    # addresses fetched for the case are no searches, and their list stays private to it (ADR-084)
    searches = [s for s in store.searches(name) if s["source"] != addresses.PROVIDER]
    # computed as before; then the finished rows that name an original that may not be shown here now are left
    # out, every count stays (owner decision 6)
    hidden = store.not_shown([m.sha256 for m in register], authority=authority)
    shown_rows = [r for r in rows if not (r.pop("_originals") & hidden)]
    shown_same = [g for g in same if not any(by_id[i].sha256 in hidden for i in g)]
    shown_contained = [c for c in contained if not {by_id[c[0]].sha256, by_id[c[1]].sha256} & hidden]
    left_out = len(rows) - len(shown_rows) + len(same) - len(shown_same) + len(contained) - len(shown_contained)
    return {"case": name, "title": case["title"],
            "organisations": shown_rows,
            "counts": {g: sum(1 for r in rows if r["group"] == g) for g, _, _ in GROUPS},
            "statements": {"compared": sum(r["compared"] for r in rows), "proposed": sum(r["proposed"] for r in rows),
                           "rejected": sum(r["rejected"] for r in rows), "no_text": sum(r["no_text"] for r in rows)},
            **({"hidden_rows": left_out} if left_out else {}),
            "same_text": [[{"id": i, "label": by_id[i].label, "status": by_id[i].status} for i in g]
                          for g in shown_same],
            "contained": [{"shorter": by_id[a].label, "longer": by_id[b].label, "share": share}
                          for a, b, share in shown_contained],
            "searches": searches,
            "cut_off": [s for s in searches if s["note"] == "cut off"],
            "by_page": [{"source": source, "command": command,
                         "statements": sum(1 for m in members if m.found_by.method == method),
                         "pages": len({m.found_by.get(page) for m in members if m.found_by.method == method})}
                        for method, source, page, command in BY_PAGE],
            "not_covered": list(NOT_COVERED),
            "parameters": {"shingle": SHINGLE, "same_text": SAME_TEXT, "contained": CONTAINED}}


def describe(cov: dict) -> list[str]:
    """Plain-text lines for the command line."""
    lines = [f"Quellenabdeckung {cov['case']}: {cov['title']}"]
    for group, title, _ in GROUPS:
        lines.append(f"  {title}: {cov['counts'][group]}")
        for r in (r for r in cov["organisations"] if r["group"] == group):
            lines.append(f"    {r['register_number'] or '–':<8} {r['name']}  ({r['match'] or 'ohne Fundweg'}; "
                         f"{r['compared']} ausgewertet, {r['proposed']} zu bestätigen, {r['rejected']} verworfen, "
                         f"{r['no_text']} ohne Text)")
    if cov["same_text"]:
        lines.append(f"  Gleich oder fast gleich (Jaccard ≥ {cov['parameters']['same_text']}):")
        lines += ["    " + " = ".join(item["label"] for item in g) for g in cov["same_text"]]
    if cov["contained"]:
        lines.append(f"  Steht weitgehend in einem anderen Papier (≥ {cov['parameters']['contained']:.0%} des kürzeren):")
        lines += [f"    {c['shorter']} in {c['longer']} ({c['share']:.0%})" for c in cov["contained"]]
    if cov.get("hidden_rows"):
        lines.append(f"  {_hidden_note(cov['hidden_rows'])}")
    lines.append(f"  Suchen: {len(cov['searches']) or 'keine protokolliert (vor dieser Version gesammelt)'}")
    lines += [f"    {s['source']} '{s['query']}': {s['found'] if s['found'] is not None else '?'} Treffer, "
              f"{s['taken']} angesehen{' – abgeschnitten' if s['note'] == 'cut off' else ''}"
              f"{' – ' + s['note'] if s['note'] not in ('', 'cut off') else ''} ({s['at'][:10]})"
              for s in cov["searches"]]
    for b in cov["by_page"]:
        lines.append(f"  {b['source']}: {b['statements']} Stellungnahme(n) von {b['pages']} Seite(n) im Fall "
                     f"({b['command']}; nicht abgerufene Seiten sind ungeprüft)")
    lines.append("  Nicht abgedeckt (keine Anbindung): " + "; ".join(cov["not_covered"]))
    return lines


def page(cov: dict) -> str:
    """The overview as a standalone HTML page (no statement texts, only labels and counts)."""
    from open_intelligence.comparison import pages
    e = pages._e
    parts = [f"<h1>Quellenabdeckung: {e(cov['title'])}</h1>",
             "<p>Welche Organisationen der Fall aus dem Lobbyregister kennt und welche ihrer Papiere er auswertet. "
             "Berechnet aus dem gespeicherten Bestand und den protokollierten Suchen; Organisationen, die keine Suche "
             "erreicht hat, fehlen hier. Registerangaben sind Selbstangaben.</p>"]
    if cov.get("hidden_rows"):
        parts.append(f"<p class=\"note\">{e(_hidden_note(cov['hidden_rows']))}</p>")
    for group, title, explanation in GROUPS:
        rows = [r for r in cov["organisations"] if r["group"] == group]
        parts.append(f"<h2>{e(title)} ({cov['counts'][group]})</h2><p class=\"note\">{e(explanation)}</p>")
        if rows:
            body = "".join(
                f"<tr><td>{pages._link(r['link'], r['register_number']) if r['link'] else e(r['register_number'])}</td>"
                f"<td>{e(r['name'])}</td><td>{e(r['match'])}</td><td>{r['compared']}</td><td>{r['proposed']}</td>"
                f"<td>{r['rejected']}</td><td>{r['no_text']}</td></tr>" for r in rows)
            parts.append("<div class=\"scroll\"><table><thead><tr><th>Register</th><th>Organisation</th>"
                         "<th>Fundweg</th><th>ausgewertet</th><th>zu bestätigen</th><th>verworfen</th>"
                         "<th>ohne Text</th></tr></thead>"
                         f"<tbody>{body}</tbody></table></div>")
    parts.append("<h2>Gleich oder fast gleich</h2>")
    if cov["same_text"]:
        parts.append(f"<p class=\"note\">Wortfolgen zu mindestens {int(cov['parameters']['same_text'] * 100)} % "
                     "gleich (maschineller Textabgleich; sagt nichts über Absprachen).</p><ul>"
                     + "".join("<li>" + " = ".join(e(i["label"]) for i in g) + "</li>" for g in cov["same_text"])
                     + "</ul>")
    else:
        parts.append("<p>Keine.</p>")
    if cov["contained"]:
        parts.append(f"<h2>Steht weitgehend in einem anderen Papier</h2><p class=\"note\">Mindestens "
                     f"{int(cov['parameters']['contained'] * 100)} % der Wortfolgen des kürzeren Papiers stehen im "
                     "längeren (etwa ein Teil eines gemeinsamen Papiers oder dasselbe Papier mit Anschreiben).</p><ul>"
                     + "".join(f"<li>{e(c['shorter'])} in {e(c['longer'])} ({int(c['share'] * 100)} %)</li>"
                               for c in cov["contained"]) + "</ul>")
    parts.append("<h2>Suchen</h2>")
    if cov["searches"]:
        parts.append("<div class=\"scroll\"><table><thead><tr><th>Quelle</th><th>Suche</th><th>Treffer</th>"
                     "<th>angesehen</th><th>Hinweis</th><th>Datum</th></tr></thead><tbody>" + "".join(
                         f"<tr><td>{e(s['source'])}</td><td>{e(s['query'])}</td>"
                         f"<td>{s['found'] if s['found'] is not None else '?'}</td><td>{s['taken']}</td>"
                         f"<td>{'abgeschnitten' if s['note'] == 'cut off' else e(s['note'])}</td>"
                         f"<td>{e(s['at'][:10])}</td></tr>" for s in cov["searches"]) + "</tbody></table></div>")
    else:
        parts.append("<p>Keine Suchen protokolliert: Der Fall wurde vor dieser Version gesammelt.</p>")
    parts.append("<h2>Seitenweise abgerufen</h2><p>Für diese Quellen gibt es eine Anbindung, aber nur für die "
                 "Seiten, die eine Person nennt; weitere Anhörungen oder Beteiligungen sind ungeprüft:</p><ul>"
                 + "".join(f"<li>{e(b['source'])}: {b['statements']} Stellungnahme(n) von {b['pages']} Seite(n) "
                           f"im Fall</li>" for b in cov["by_page"]) + "</ul>")
    parts.append("<h2>Nicht abgedeckt</h2><p>Für diese Quellen gibt es noch keine Anbindung; was dort liegt, "
                 "ist ungeprüft:</p><ul>" + "".join(f"<li>{e(x)}</li>" for x in cov["not_covered"]) + "</ul>")
    return pages._page(f"Quellenabdeckung: {cov['title']}", "".join(parts))


def put_out(store: CaseStore, name: str, out, *, authority) -> tuple[dict, dict]:
    """The coverage page of a case as the new file ``out``: an output to third parties (it names the
    organisations, their papers and the searches of the case), decided and put out by the writer. Returns the
    coverage and the record of the decision.

    The staging is made before anything of the case is read (E-3); the case's subject right after it and before
    the coverage is computed, so that a member that left the case in between stops the output."""
    from pathlib import Path
    from open_intelligence.data import output
    from open_intelligence.data.protection import Output
    out = Path(out)
    with output.staging(store.ctx) as stage:
        from open_intelligence.knowledge import store as knowledge_store   # the marks of the wordings
        # every database it reads is whole, before anything is read (#207 Paket 12)
        stage.check_whole(also=knowledge_store.passing_on_marks)
        subject = store.output_subject(name)
        # what was typed into the case follows the one rule of typed fields, for the whole case as for a package
        # (Paket 10, owner decision 3 of 19.12.2026): asked here, on the reading, and once more by the decision
        # (``made_from(fields={})``)
        refusal = subject.store.fields_refusal(name, authority, {}, "coverage page")
        if refusal:
            raise CaseError(refusal)
        cov = build(subject.store, name, authority)   # from the subject's reading of the case (Paket 9, decision 3)
        subject.made_from(fields={})            # the coverage reads every member, confirmed or proposed
        (stage.path / out.name).write_text(page(cov), encoding="utf-8")
        record = stage.release(authority, subject, Output.THIRD_PARTY, f"coverage page of case {name}", out,
                               single=out.name)
    return cov, record

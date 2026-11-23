"""Statements from a ministry's consultation of associations (Verbändebeteiligung) in a case.

``collect_consultation`` reads a ministry's page of a bill, stores the statements it lists in a
section of statements (never the drafts or the ministry's cover letter) and adds each as a
proposed source of the case, with ministry, bill and date of the draft. A repeated run stores and
adds nothing twice: the ``v=`` marker of each download link is its version.

``pages`` lists the ministry pages that the register entries stored for the case name for their
draft bills (no request), so a person can see where a consultation may be published.

Matching with the case's other sources is the one of the hearing statements (``hearings.match``):
the same paper, another version of a paper the case holds, or new to the case. It is a text
match; whether two papers are the same statement remains a person's call.
"""

from __future__ import annotations

import datetime as dt

from open_intelligence.acquisition import ministry_consultation as consultation
from open_intelligence.acquisition.collect import collect
from open_intelligence.cases import hearings
from open_intelligence.cases.collect import Report, _add, _stored, stored_draft_bills
from open_intelligence.cases.store import CaseStore

METHOD = "ministry-consultation"


def collect_consultation(cases: CaseStore, name: str, connector, store, url: str, *, authority, actor: str,
                         report: Report, ai_check: str | None = None, today: str | None = None) -> list[str]:
    """Store the statements listed on the ministry page ``url`` and add them to the case as
    proposed sources. ``ai_check`` is the operator's record of having checked this project's page
    and cover letter for a rule on external AI (what was read, what it says); it counts only for a
    project the repository has no check for. Returns the member keys of the statements."""
    found, _ = connector.page(url)
    operator = consultation.TermsCheck(f"{found.url} und Anschreiben", today or dt.date.today().isoformat(), ai_check,
                                       by=actor) if ai_check else None
    decision = consultation.external_ai(found.url, operator)
    items = connector.discovered(found, decision)
    kinds = {}
    for d in found.documents:
        kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    report.notes.append(f"{found.title} ({found.ministry_short or found.ministry}, draft {found.draft_date or '?'}): "
                        f"{len(found.statements)} statement(s); not collected: "
                        + (", ".join(f"{n} {k}" for k, n in sorted(kinds.items()) if k != "statement") or "nothing"))
    report.notes.append("external AI processing: " + ("permitted at the source (still opt-in per run)"
                                                      if decision["permitted"] else "not permitted")
                        + f" – {decision['reason']}")
    if not items:
        report.notes.append("the page lists no statements (no section titled 'Stellungnahmen …')")
        return []
    excluded = [d for d in items if not connector.allowed(d.link)]
    if excluded:
        report.notes.append(f"{len(excluded)} statement(s) not fetched: the site's robots.txt excludes their "
                            "download address (they stay listed on the page)")
        items = [d for d in items if d not in excluded]
        if not items:
            return []
    keys = []
    for item, outcome in zip(items, collect(store, connector, items, authority=authority,
                                            restrictions=consultation.restrictions(decision), max_documents=len(items))):
        report.stored += sum(1 for p in outcome.parts if p.get("status") == "stored")
        report.problems += [f"{item.title[:80]}: {p['error']}" for p in outcome.parts if p.get("status") == "failed"]
        stored = _stored([outcome]).get("consultation-statement")
        if stored is None:
            continue
        meta = item.metadata
        key = f"{METHOD}:{item.record_id}"
        keys.append(key)
        _add(cases, name, report, key=key, digest=stored["sha256"], role="source",
             label=f"{meta['author']}: Stellungnahme zum Referentenentwurf {meta['ministry_short']}"
                   + (f" vom {meta['draft_date']}" if meta["draft_date"] else "")
                   + (f", eingereicht {meta['statement_date']}" if meta["statement_date"] else "") + f" ({found.title})",
             note=consultation.STATEMENT_NOTE, link=item.link, authority=authority, actor=actor,
             found_by={"method": METHOD, "consultation_url": found.url, "bill": found.title,
                       "ministry": found.ministry, "date": meta["statement_date"] or meta["draft_date"],
                       "date_is": "date the page gives the statement" if meta["statement_date"] else "date of the draft",
                       "draft_date": meta["draft_date"],
                       "author": meta["author"], "section": meta["section"],
                       "detail": f"{meta['ministry_short']}, Verbändebeteiligung: {meta['author']}"})
    return keys


def pages(cases: CaseStore, name: str, authority) -> list[dict]:
    """Ministry pages of draft bills named by the register entries stored for the case (no request)."""
    seen, found = set(), []
    for draft in stored_draft_bills(cases, name, authority):
        page = draft.get("project_page") or ""
        if page and page not in seen:
            seen.add(page)
            found.append({"url": page, "title": draft["title"], "ministry": draft["ministry"], "date": draft["date"],
                          "known": consultation.knows(page)})
    return found


def match(cases: CaseStore, name: str, authority) -> list[dict]:
    return hearings.match(cases, name, authority, method=METHOD)

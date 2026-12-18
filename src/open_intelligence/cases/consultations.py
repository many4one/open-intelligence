"""Statements from a ministry's consultation of associations (Verbändebeteiligung) in a case.

``collect_consultation`` reads a ministry's page of a bill, stores the statements it lists in a
section of statements (never the drafts or the ministry's cover letter) and adds each as a
proposed source of the case, with ministry, bill and date of the draft. A repeated run stores and
adds nothing twice: the ``v=`` marker of each download link is its version.

``pages`` lists the ministry pages that the register entries stored for the case name for their
draft bills (no request), so a person can see where a consultation may be published; an entry that may
not be read here now names none and is reported by its SHA-256 prefix.

Matching with the case's other sources is the one of the hearing statements (``hearings.match``):
the same paper, another version of a paper the case holds, or new to the case. It is a text
match; whether two papers are the same statement remains a person's call.
"""

from __future__ import annotations

from open_intelligence.acquisition import ministry_consultation as consultation
from open_intelligence.acquisition.collect import collect
from open_intelligence.cases import hearings
from open_intelligence.cases.collect import stored_draft_bills
from open_intelligence.cases.intake import Intake, Refused
from open_intelligence.cases.store import CaseStore, FoundBy, Method

METHOD = Method.CONSULTATION


def collect_consultation(intake: Intake, connector, store, url: str) -> list[str]:
    """Store the statements listed on the ministry page ``url`` and add them to the case as
    proposed sources. Returns the member keys of the statements (not of an original refused here, see ``Intake``)."""
    report = intake.report
    found, page = connector.page(url)
    # Both addresses of the page decide (it may redirect, e.g. bmj.de to bmjv.de), and for each statement
    # also the two addresses it was fetched from (ADR-067).
    decision = consultation.external_ai(page.requested_url, page.final_url)
    refused = []

    def per_statement(fetched):
        own = consultation.external_ai(page.requested_url, page.final_url, fetched.requested_url, fetched.final_url)
        if decision["permitted"] and not own["permitted"]:
            refused.append(own)
        return consultation.restrictions(own), {"external_ai": own}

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
    outcomes = collect(store, connector, items, authority=intake.authority, restrictions=consultation.restrictions(decision),
                       restrictions_for=per_statement, max_documents=len(items))
    if refused:
        report.notes.append(f"external AI processing not permitted for {len(refused)} statement(s) fetched from "
                            f"another website – {refused[0]['reason']}")
    for item, outcome in zip(items, outcomes):
        stored = intake.stored([outcome]).get("consultation-statement")
        if stored is None:
            continue
        meta = item.metadata
        key = f"{METHOD}:{item.record_id}"
        proposed = intake.propose(stored, key=key, role="source",
             label=f"{meta['author']}: Stellungnahme zum Referentenentwurf {meta['ministry_short']}"
                   + (f" vom {meta['draft_date']}" if meta["draft_date"] else "")
                   + (f", eingereicht {meta['statement_date']}" if meta["statement_date"] else "") + f" ({found.title})",
             note=consultation.STATEMENT_NOTE, link=item.link,
             found_by=FoundBy.of(METHOD, consultation_url=found.url, bill=found.title, ministry=found.ministry,
                                 date=meta["statement_date"] or meta["draft_date"],
                                 date_is="date the page gives the statement" if meta["statement_date"]
                                 else "date of the draft",
                                 draft_date=meta["draft_date"], author=meta["author"], section=meta["section"],
                                 detail=f"{meta['ministry_short']}, Verbändebeteiligung: {meta['author']}"))
        if not isinstance(proposed, Refused):  # a refused original is not a member: reported, not kept
            keys.append(key)
    return keys


def pages(cases: CaseStore, name: str, authority, problems: list | None = None) -> list[dict]:
    """Ministry pages of draft bills named by the register entries stored for the case (no request). A register
    entry that may not be read here now names none; with ``problems``, it is named there by the first characters
    of its SHA-256 and its state (``collect.stored_draft_bills``)."""
    seen, found = set(), []
    drafts = stored_draft_bills(cases, name, authority)
    if problems is not None:
        # a plain list (a replaced ``stored_draft_bills``) names no problem
        problems += getattr(drafts, "problems", [])
    for draft in drafts:
        page = draft.get("project_page") or ""
        if page and page not in seen:
            seen.add(page)
            found.append({"url": page, "title": draft["title"], "ministry": draft["ministry"], "date": draft["date"],
                          "known": consultation.knows(page)})
    return found


def match(cases: CaseStore, name: str, authority) -> list[dict]:
    return hearings.match(cases, name, authority, method=METHOD)

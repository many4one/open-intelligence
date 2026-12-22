"""Written statements of a public Bundestag hearing in a case, and how they relate to what the
case already holds.

``collect_hearing`` stores the statements a hearing page lists under "Stellungnahmen" (never
its agenda, record or list of experts) and adds each as a proposed source of the case, with the
hearing's date, committee and printed matters. A repeated run stores and adds nothing twice.

``match`` compares each statement with the case's other sources (5-word shingles, as in the
coverage overview): the same paper (Jaccard >= 0.8), another version of a paper the case holds
(the shorter stands at least 50 % in the longer), or a paper the case does not yet have. It is
a text match; whether two papers are the same statement remains a person's call.
"""

from __future__ import annotations

from open_intelligence.acquisition import bundestag_hearings as hearings
from open_intelligence.acquisition.collect import collect
from open_intelligence.cases.coverage import SAME_TEXT, shingles
from open_intelligence.cases.intake import Intake, Refused
from open_intelligence.cases.store import CaseStore, FoundBy, Method, Unreadable

METHOD = Method.HEARING
VERSION_SHARE = 0.5   # share of the shorter paper found in the longer: another version of it


def collect_hearing(intake: Intake, connector, store, url: str, *, block: int | None = None) -> list[str]:
    """Store the written statements of the hearing page ``url`` and add them to the case as
    proposed sources. ``block`` limits a page that describes several hearings to one of them
    (0-based, see ``bundestag_hearings.parse``). Returns the member keys of the statements (not of an original refused here, see ``Intake``)."""
    report = intake.report
    hearing, _ = connector.page(url)
    items = [d for d in connector.discovered(hearing) if block is None or d.metadata["hearing_block"] == block]
    report.notes.append(f"{hearing.title} ({hearing.committee}, {hearing.date}): {len(hearing.groups)} hearing(s) "
                        f"on the page, {len(hearing.statements)} statement(s); "
                        f"{sum(1 for d in hearing.documents if d['kind'] in ('agenda', 'record', 'experts'))} "
                        f"agenda, record or list of experts and "
                        f"{sum(1 for d in hearing.documents if d['kind'] == 'other')} other link(s) not collected")
    if hearing.basis_needs_text:
        report.notes.append("several printed matters on the page ("
                            + ", ".join(p["number"] for p in hearing.printed_matters)
                            + "): which one a statement addresses only its text shows")
    keys = []
    for item, outcome in zip(items, collect(store, connector, items, authority=intake.authority,
                                            restrictions=hearings.restrictions(), max_documents=len(items) or 1)):
        stored = intake.stored([outcome]).get("hearing-statement")
        if stored is None:
            continue
        meta = item.metadata
        key = f"{METHOD}:{item.record_id}"
        proposed = intake.propose(stored, key=key, role="source",
                       label=f"{meta['author']}: Stellungnahme zur Anhörung am {meta['hearing_date'] or '?'} "
                             f"({meta['hearing_topic'] or hearing.title})",
                       note=hearings.STATEMENT_NOTE, link=item.link,
                       found_by=FoundBy.of(METHOD, hearing_url=hearing.url, hearing_title=hearing.title,
                                           committee=hearing.committee, date=meta["hearing_date"],
                                           hearing_topic=meta["hearing_topic"], author=meta["author"],
                                           printed_matters=[p["number"] for p in hearing.printed_matters],
                                           basis_needs_text=hearing.basis_needs_text,
                                           detail=f"{hearing.committee}, Anhörung {meta['hearing_date']}: "
                                                  f"{meta['author']}"))
        if not isinstance(proposed, Refused):  # a refused original is not a member: reported, not kept
            keys.append(key)
    return keys


def _text(store: CaseStore, authority, member) -> str:
    """The member's text, read (and checked) now; empty when it cannot be read."""
    try:
        return store.text(member, authority=authority)
    except Unreadable:
        return ""


def match(store: CaseStore, name: str, authority, method: Method = METHOD) -> list[dict]:
    """For every statement the case got by ``method`` (default: hearing statements): the closest
    other source of the case and what it is."""
    members = store.members(name)
    statements = [m for m in members if m.found_by.method is method]
    others = [m for m in members if m.role == "source" and m.found_by.method is not method]
    of = {m.id: shingles(_text(store, authority, m)) for m in statements + others}  # read once per call
    rows = []
    for s in statements:
        a, best = of[s.id], None
        for o in others:
            b = of[o.id]
            if not a or not b:
                continue
            shared = len(a & b)
            jaccard, contained = shared / len(a | b), shared / min(len(a), len(b))
            if best is None or (contained, jaccard) > (best["contained"], best["jaccard"]):
                best = {"member": o.id, "label": o.label, "status": o.status, "date": o.found_by.get("date"),
                        "jaccard": round(jaccard, 2), "contained": round(contained, 2),
                        "longer": "statement" if len(a) > len(b) else "other"}
        if not a:
            verdict = "no text"
        elif best and best["jaccard"] >= SAME_TEXT:
            verdict = "already in the case"
        elif best and best["contained"] >= VERSION_SHARE:
            verdict = "another version of a paper in the case"
        else:
            verdict = "new to the case"
        rows.append({"member": s.id, "label": s.label, "status": s.status, "date": s.found_by.get("date"),
                     "verdict": verdict, "closest": best})
    return rows


def shown_match(store: CaseStore, name: str, authority, method: Method = METHOD) -> tuple[list[dict], int]:
    """(rows, number left out): ``match`` as computed, for an output that shows it (``case hearing``, ``case
    consultation``). A row that names an original that may not be shown here now (``CaseStore.not_shown``), as
    the statement or as its closest paper, is left out whole; the other rows stay as computed (owner decision 6).
    ``match`` itself stays the computation over every member."""
    rows = match(store, name, authority, method)
    originals = {m.id: m.sha256 for m in store.members(name)}
    named = {r["member"]: [originals.get(r["member"])] + ([originals.get(r["closest"]["member"])] if r["closest"]
                                                          else []) for r in rows}
    hidden = store.not_shown([sha256 for shas in named.values() for sha256 in shas if sha256], authority=authority)
    # a member that left the case meanwhile cannot be checked: its row is left out too
    kept = [r for r in rows if not any(sha256 is None or sha256 in hidden for sha256 in named[r["member"]])]
    return kept, len(rows) - len(kept)


def describe(rows: list[dict]) -> list[str]:
    lines = []
    for r in rows:
        c = r["closest"]
        lines.append(f"{r['member']:>4} {r['label'][:90]}\n       {r['verdict']}"
                     + (f"; closest: {c['label'][:80]} ({c['status']}, Jaccard {c['jaccard']}, "
                        f"{int(c['contained'] * 100)} % of the shorter)" if c else ""))
    return lines

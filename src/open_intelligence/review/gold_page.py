"""Streamlit page "Gold-Standard prüfen" of the review cockpit (``review.gold`` holds the
logic; this module only lays it out). The gold files are read only; decisions go to the
append-only decisions file and to GitHub only when "In GitHub sichern" is pressed."""

from __future__ import annotations

import html
import json
import os
from pathlib import Path

import streamlit as st

from open_intelligence.review import gitsync
from open_intelligence.review.gold import (CACHE, FILTERS, MATCH_LABELS, RELEVANCE_HELP, RELEVANCE_LABELS, STATUS,
                                           STATUS_HELP, STATUS_LABELS, DecisionStore, GoldReviewError,
                                           GoldSet, fetch_originals, fetch_verification, load_originals,
                                           integrity, load_page_layout, load_verification, next_unresolved,
                                           origin_decision, parse_decisions, progress, select, view)

ASSESSORS = ("claude", "chatgpt", "owner")
UNDECIDED = "— noch nicht entschieden —"
SYNC_LABELS = {"in_github": "✅ In GitHub gesichert (Datensicherung – sagt nichts über die fachliche Gültigkeit)", "local_ahead": "💾 Nur im Codespace gespeichert",
               "not_in_github": "💾 Nur im Codespace gespeichert", "remote_ahead": "⚠️ GitHub hat neuere Entscheidungen",
               "remote_only": "⬇️ Entscheidungen liegen nur in GitHub", "diverged": "⛔ GitHub und Codespace weichen ab",
               "empty": "Noch keine Entscheidungen", "unknown": "⚠️ GitHub nicht erreichbar – Stand unbekannt"}


def _value(value) -> str:
    if value is None:
        return "–"
    if isinstance(value, dict) and set(value) <= {"role", "quoted_from"}:
        return value.get("role", "") + (f" (zitiert: {value['quoted_from']})" if value.get("quoted_from") else "")
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _sync_state(repo: Path, decisions: Path, branch: str, refresh: bool = False) -> dict:
    if refresh or "gold_sync" not in st.session_state:
        st.session_state["gold_sync"] = gitsync.state(repo, decisions, branch)
    return st.session_state["gold_sync"]


def backup(gold: GoldSet, decisions: Path, branch: str, read_only: bool):
    repo = gold.root
    valid = lambda data: parse_decisions(data.decode("utf-8"), gold)     # noqa: E731 - full check before any transfer
    state = _sync_state(repo, decisions, branch)
    if state["state"] == "remote_only" and not read_only:       # nothing here yet: take over what GitHub has
        try:
            state = st.session_state["gold_sync"] = gitsync.restore(repo, decisions, branch, validate=valid)
            st.info(f"Entscheidungen aus GitHub übernommen ({branch}).")
        except gitsync.SyncError as error:
            st.error(str(error))
    label = SYNC_LABELS.get(state["state"], state["state"])
    detail = (f"Branch `{branch}`" + (f", Commit `{state['commit'][:7]}`" if state.get("commit") else ", noch nicht angelegt")
              + f", {state.get('remote_lines', 0)} Zeilen in GitHub, {state.get('local_lines', 0)} hier"
              if state["state"] != "unknown" else state.get("message", ""))
    st.markdown(f"**Sicherung:** {label}  \n{detail}")
    if state["state"] in ("local_ahead", "not_in_github"):
        st.caption("Dateien nur im Codespace gehen verloren, wenn der Codespace gelöscht wird.")
    left, mid, right = st.columns(3)
    if left.button("In GitHub sichern", disabled=read_only or state["state"] not in ("local_ahead", "not_in_github"),
                   help=f"Commit nur der Entscheidungsdatei in den Branch {branch}; kein Force-Push, nie main oder "
                        "eval/gold-standard"):
        try:
            result = gitsync.push(repo, decisions, branch, "Gold review: owner draft decisions (not final)",
                                  validate=valid)
            st.session_state["gold_sync"] = result
            st.session_state["gold_flash"] = f"In GitHub gesichert: Commit {result['commit'][:7]} auf {branch}."
            st.rerun()
        except gitsync.SyncError as error:
            st.error(f"Nicht gesichert: {error}")
            _sync_state(repo, decisions, branch, refresh=True)
    if mid.button("Aus GitHub übernehmen", disabled=read_only or state["state"] != "remote_ahead"):
        try:
            st.session_state["gold_sync"] = gitsync.restore(repo, decisions, branch, validate=valid)
            st.success("Neuere Entscheidungen aus GitHub übernommen.")
        except gitsync.SyncError as error:
            st.error(str(error))
    if right.button("Stand prüfen"):
        _sync_state(repo, decisions, branch, refresh=True)
        st.rerun()


def sources(gold: GoldSet, cache: Path) -> tuple[dict | None, dict, dict | None]:
    verification, meta = load_verification(cache, gold)
    layouts, layout_problem = load_page_layout(cache, meta)
    originals, problems = load_originals(gold, cache)
    for problem in problems:
        st.error(problem)
    if meta and meta.get("rejected"):
        st.error(f"PDF-Prüfergebnis nicht verwendet: {meta['rejected']} (Lauf {meta.get('run', '?')}). Bitte neu laden.")
    with st.expander("Prüfquellen (PDF-Prüfergebnisse, DIP-Texte)", expanded=verification is None):
        if verification is None:
            st.warning("PDF-Prüfergebnisse nicht geladen: Verifikationsstatus und ermittelte PDF-Seiten fehlen.")
        else:
            st.caption(f"PDF-Prüfergebnisse aus Lauf {meta.get('run')} (Commit {str(meta.get('head_sha'))[:7]}, "
                       f"geladen {meta.get('fetched_at')}), gemessen auf genau diesen Gold-Dateien.")
            if layout_problem:
                st.caption(f"Seitenwechsel im DIP-Text: {layout_problem}")
        if st.button("PDF-Prüfergebnisse aus GitHub laden"):
            try:
                fetch_verification(cache, gold, branch=os.environ.get("OI_GOLD_VERIFICATION_BRANCH") or "eval/gold-standard")
                st.rerun()
            except GoldReviewError as error:
                st.error(str(error))
        st.caption(f"DIP-Texte: {len(originals)} von {len(gold.documents)} geladen (nur die gelabelten Dokumente, "
                   "SHA-256 gegen documents.json geprüft).")
        if len(originals) < len(gold.documents) and st.button(f"DIP-Texte laden ({len(gold.documents)} Dokumente)"):
            with st.spinner("Lade das eingefrorene Korpus und behalte nur die gelabelten Texte …"):
                try:
                    fetch_originals(gold, cache)
                    st.rerun()
                except GoldReviewError as error:
                    st.error(str(error))
    return verification, originals, layouts


def details(v: dict):
    span, document = v["span"], v["document"]
    for q in v["questions"]:
        st.markdown(f"**Frage {q.get('id')}:** {html.escape(q.get('question') or '')}")
    st.caption(f"{span['span_id']} · fact_id `{span.get('fact_id')}` · Drucksache {span.get('doc_id')} · "
               f"{document.get('type', '')} · {document.get('date', '')}")
    if v.get("adopted"):
        st.success("Übernommen in den Gold-Standard: " + ", ".join(v["adopted"]) + " (deine Entscheidung, unverändert "
                   "seit der Finalisierung).")
    for warning in v["warnings"]:
        (st.error if warning.startswith(("MEHRDEUTIG", "WIDERSPRÜCHLICH")) or "nicht verifiziert" in warning
         else st.warning)(warning)
    st.markdown("**Zitat (unverändert aus candidates.jsonl)**")
    st.code(span["quote"], language=None, wrap_lines=True)
    if span.get("quote_corrected_from"):
        st.caption("Ursprünglicher Wortlaut vor der Owner-Korrektur:")
        st.code(span["quote_corrected_from"], language=None, wrap_lines=True)
    table = span.get("table")
    rows = {"Sprecher": _value(span.get("speaker")), "Stichtag": _value(span.get("stichtag")),
            "Kontext nötig": "ja" if span.get("needs_context") else "nein",
            "Kontext-Anker": ", ".join(span.get("context_anchors") or []) or "–",
            "Löst ab": ", ".join(v["supersedes"]) or "–", "Abgelöst durch": ", ".join(v["superseded_by"]) or "–",
            "PDF-Seiten (angegeben)": _value(v["pages_given"] or None),
            "PDF: Wortlaut im Textlayer": wording_label(v["verification"]),
            "PDF: Fundstelle": location_label(v),
            "PDF-Trefferklasse": match_label(v["verification"])}
    if table:
        rows.update({"Tabelle": table.get("id"), "Tabellenüberschrift": table.get("caption") or "–",
                     "Zeile / Spalte": f"{table.get('row', '–')} / {table.get('column', '–')}",
                     "Wert": f"{table.get('value', '–')} {table.get('unit', '')}".strip()})
    st.table({"Feld": list(rows), "Wert": [str(x) for x in rows.values()]})
    page_artifacts(v["verification"])
    if span.get("number_semantics"):
        st.markdown("**Zahlensemantik**")
        st.table([{"Wert": n.get("value"), "Art": n.get("kind"), "ungefähr": n.get("approximate", False),
                   "Hinweise": ", ".join(n.get("flags") or [])} for n in span["number_semantics"]])
    if v["pdf_link"]:
        st.link_button("Original öffnen (offizielles PDF" + (", Seite" if "#page=" in v["pdf_link"] else "") + ")",
                       v["pdf_link"])
    else:
        st.caption("Kein offizielles PDF verzeichnet.")
    located = v["located"]
    if located is None:
        st.caption("Kontext im DIP-Text nicht verfügbar (DIP-Texte nicht geladen).")
    else:
        pages = located.get("pages")
        for n, m in enumerate(located["matches"], 1):
            with st.expander(f"Kontext im DIP-Text, Fundstelle {n} von {len(located['matches'])} ({located['level']})",
                             expanded=len(located["matches"]) == 1):
                st.markdown(context_html(m, m.get("marks") or []), unsafe_allow_html=True)
                if m.get("marks"):
                    st.caption("Seitenwechsel und Seitenränder sind aus dem offiziellen PDF übernommen und nur "
                               "zur Anzeige eingezeichnet. Der DIP-Text, das Zitat und die Belegstellen bleiben "
                               "unverändert; die Markierung prüft nichts.")
                    if st.checkbox("Originaltext ohne Markierungen zeigen", key=f"plain-{v['span']['span_id']}-{n}"):
                        st.markdown(context_html(m, []), unsafe_allow_html=True)
        if pages is None:
            st.caption("Seitenwechsel im DIP-Text: nicht eingezeichnet (keine Seitenangaben aus der PDF-Prüfung geladen).")
        elif pages["unplaced"]:
            st.caption(f"Seitenwechsel im DIP-Text: {pages['unplaced']} von {pages['breaks']} ließen sich nicht "
                       "eindeutig verorten und sind nicht eingezeichnet.")


def wording_label(verification: dict | None) -> str:
    """Whether the wording is in the PDF text layer (status, rule of 28.10) - not where."""
    if not verification:
        return "–"
    if verification.get("status") != "verified":
        return "nicht gefunden"
    layer = " im zweiten Lesen (-layout)" if verification.get("text_layer") == "layout" else ""
    return f"vorhanden ({verification.get('level', '?')}{layer}) – sagt nichts über die Fundstelle"


def location_label(v: dict) -> str:
    verification = v["verification"]
    if not verification:
        return "–"
    if verification.get("localization") == "conflicting":
        return (f"WIDERSPRÜCHLICH: Lesarten nennen die Seiten {verification.get('candidate_pages')} – keine "
                "Fundstelle gewählt")
    if v["pdf_ambiguous"]:
        return (f"MEHRDEUTIG: mindestens {verification.get('occurrences')} Treffer auf den Seiten "
                f"{verification.get('ambiguous_pages')} – keine Fundstelle gewählt")
    if v["pages_verified"]:
        return f"eindeutig, Seite {', '.join(map(str, v['pages_verified']))}"
    return "keine"


def match_label(verification: dict | None) -> str:
    if not verification:
        return "–"
    found = verification.get("match_class")
    if not found:
        return "nicht vorhanden (Prüfergebnis vor dem 30.10.)"
    return f"{MATCH_LABELS.get(found, found)} ({found})"


def page_artifacts(verification: dict | None):
    """What a match left out at page breaks, or what it would have to leave out."""
    verification = verification or {}
    rows = [(e, "weggelassen (nachgewiesen)") for e in verification.get("page_artifacts_skipped") or []]
    rows += [(e, "müsste weggelassen werden (nicht nachgewiesen)")
             for e in verification.get("page_artifacts_would_skip") or []]
    if rows:
        st.markdown("**Seitenränder an Seitenwechseln (PDF)**")
        st.table([{"Seite": e["page"], "Rand": "oben" if e["edge"] == "top" else "unten", "Text": e["text"],
                   "Behandlung": how, "Nachweis": evidence(e)} for e, how in rows])
    if verification.get("removed_headers"):
        confirmed = verification.get("removed_headers_identified")
        st.caption("L3 (Regel vom 28.10.) hat weggelassen: " + " · ".join(verification["removed_headers"]) + " – "
                   + {True: "auch nach der strengen Prüfung als Kopfzeile nachgewiesen.",
                      False: "nicht alles davon ist als Kopfzeile nachgewiesen.",
                      None: "nicht geprüft."}[confirmed])


def evidence(edge: dict) -> str:
    parts = []
    for part in (edge.get("evidence") or {}).get("parts") or []:
        if part.get("page_number"):
            parts.append(f"„{part['text']}“ ist die Seitenzahl")
        elif part.get("recurs_at_same_place_on_pages"):
            parts.append(f"„{part['text']}“ steht gleich auf S. {', '.join(map(str, part['recurs_at_same_place_on_pages']))}")
        else:
            parts.append(f"„{part['text']}“ kommt nur hier vor")
    if (edge.get("evidence") or {}).get("in_structure_tree"):
        parts.append("im Strukturbaum des PDF als Inhalt")
    return "; ".join(parts)


def context_html(m: dict, marks: list[dict]) -> str:
    """The DIP text around a match (unchanged), the match highlighted; page-edge rows outlined
    and page breaks drawn as a separate line - shown only, nothing is inserted into the text."""
    start, text = m["offset"], m["before"] + m["match"] + m["after"]
    end = start + len(text)
    cuts = {start, end, m["start"], m["end"]}
    for k in marks:
        cuts.update([k["position"]] if k["kind"] == "break" else [k["start"], k["end"]])
    cuts = sorted(c for c in cuts if start <= c <= end)
    out = []
    for a, b in zip(cuts, cuts[1:]):
        for k in marks:
            if k["kind"] == "break" and k["position"] == a:
                out.append("<div style='border-top:2px dashed #888;margin:.4em 0;font-size:.8em;color:#666'>"
                           f"Seitenwechsel im PDF: Ende Seite {k['after_page']} · Beginn Seite {k['after_page'] + 1}"
                           "</div>")
        piece = html.escape(text[a - start:b - start])
        edge = next((k for k in marks if k["kind"] == "edge" and k["start"] <= a and b <= k["end"]), None)
        if m["start"] <= a and b <= m["end"]:
            piece = f"<mark>{piece}</mark>"
        if edge:
            label = (f"Seiten{'kopf' if edge['edge'] == 'top' else 'fuß'} S. {edge['page']}, "
                     + ("als Seitenartefakt nachgewiesen" if edge["identified"] else "nicht als Seitenartefakt nachgewiesen"))
            piece = (f"<span title='{html.escape(label)}' style='outline:1px dotted #888;color:#666'>{piece}</span>"
                     f"<sup style='color:#666'>[{html.escape(label)}]</sup>" if b == edge["end"] else
                     f"<span title='{html.escape(label)}' style='outline:1px dotted #888;color:#666'>{piece}</span>")
        out.append(piece)
    for k in marks:
        if k["kind"] == "break" and k["position"] == end:
            out.append(f"<div style='border-top:2px dashed #888;font-size:.8em;color:#666'>Seitenwechsel im PDF: Ende "
                       f"Seite {k['after_page']} · Beginn Seite {k['after_page'] + 1}</div>")
    return "<div style='white-space:pre-wrap'>" + "".join(out) + "</div>"


def assessments_table(v: dict):
    st.markdown("**Bewertungen** (es gilt: Owner vor ChatGPT vor Claude)")
    by = v["assessments"]
    rows = []
    for name in sorted(by):
        row = {"Feld": name + (" ⚠️" if name in v["disputes"] else "")}
        for a in ASSESSORS:
            values = by[name].get(a) or []
            row[a] = " → ".join(_value(x["value"]) for x in values) or "–"
        row["verbindlich (Owner)"] = "ja" if name in v["owner"] else ""
        rows.append(row)
    if rows:
        st.dataframe(rows, hide_index=True, use_container_width=True)
    else:
        st.caption("Keine Bewertungen in adjudications.jsonl.")
    if v["relevance_by"]:
        st.caption(f"Geltende Relevanz: {v['relevance_counted']} (von {v['relevance_by']}).")
    reasons = [(name, a, x) for name in by for a in ASSESSORS for x in by[name].get(a) or [] if x.get("reason")]
    if reasons:
        with st.expander("Begründungen"):
            for name, a, x in reasons:
                st.markdown(f"- **{a}**, {name} = {html.escape(_value(x['value']))}: {html.escape(x['reason'])}")


def decision_form(gold: GoldSet, store: DecisionStore, v: dict, reviewer: str, read_only: bool):
    sid = v["span"]["span_id"]
    current = store.current(sid)
    st.markdown("**Entscheidung des Owners** (Entwurf; die Gold-Dateien bleiben unverändert)")
    owner_relevance = v["owner"].get("relevance")
    with st.form(f"decide-{sid}"):
        options = [UNDECIDED, *STATUS]
        drafted = (current.get("status") or {}).get("value")
        status = st.radio("Status", options, index=options.index(drafted) if drafted in options else 0,
                          format_func=lambda x: STATUS_LABELS.get(x, x),
                          captions=["noch keine Entscheidung"] + [STATUS_HELP[x] for x in STATUS],
                          help="Gehört die Stelle in den Goldstandard? Unabhängig davon, wie gut sie die Frage beantwortet.")
        levels = [UNDECIDED, 2, 1, 0]
        prefill = (current.get("relevance") or {}).get("value")
        source = "Ihrem letzten Entwurf" if prefill is not None else None
        if prefill is None and owner_relevance is not None:
            prefill, source = owner_relevance, "Ihrer verbindlichen Entscheidung in adjudications.jsonl"
        relevance = st.radio("Relevanz für die Frage", levels, index=levels.index(prefill) if prefill in levels else 0,
                             format_func=lambda x: RELEVANCE_LABELS.get(x, x),
                             captions=["noch keine Bewertung"] + [RELEVANCE_HELP[x] for x in levels[1:]],
                             help="Wie gut beantwortet die Stelle die Frage oben? Relevanz 0 lehnt die Stelle nicht ab – "
                                  "das entscheidet allein der Status.")
        if source:
            st.caption(f"Vorbelegt aus {source}.")
        acknowledge = False
        if owner_relevance is not None:
            acknowledge = st.checkbox(f"Ich ändere bewusst meine bestehende verbindliche Entscheidung "
                                      f"(Relevanz {owner_relevance}), falls ich hier etwas anderes wähle")
        comment = st.text_area("Kommentar (optional)")
        if st.form_submit_button("Entscheidung speichern", disabled=read_only):
            try:
                written = store.add(gold, sid, status=None if status == UNDECIDED else status,
                                    relevance=None if relevance == UNDECIDED else relevance, comment=comment,
                                    reviewer=reviewer, acknowledge_owner_change=acknowledge)
                st.session_state.pop("gold_sync", None)
                # rerun, so that progress and backup state above show the new decision
                st.session_state["gold_flash"] = (f"Gespeichert: {', '.join(r['field'] for r in written)} – nur im "
                                                  "Codespace, noch nicht in GitHub gesichert.")
                st.rerun()
            except GoldReviewError as error:
                st.error(str(error))
    history = store.history(sid)
    if history:
        st.caption("Verlauf (append-only, neueste zuletzt):")
        st.dataframe([{"Zeit": r["created_at"], "Feld": r["field"], "Wert": _value(r["value"]), "Kommentar": r["comment"],
                       "ändert Owner-Entscheidung": _value(r.get("changes_owner_decision")),
                       "Gold-Manifest": (r.get("gold_manifest_sha256") or "")[:12] +
                       ("" if r.get("gold_manifest_sha256") == gold.manifest_sha256 else " ⚠️ anderer Gold-Stand")}
                      for r in history], hide_index=True, use_container_width=True)


CONNECTION_HEADERS = ("origin", "host", "x-forwarded-host", "x-forwarded-proto", "sec-fetch-site")


def _headers() -> dict:
    try:
        return {str(k).lower(): str(v) for k, v in st.context.headers.items()}
    except Exception:   # noqa: BLE001 - no request context (e.g. app test)
        return {}


def write_allowed() -> tuple[bool, str]:
    """Writing (saving, backing up) only from a configured origin (``origin_decision``)."""
    split = lambda name: [o for o in os.environ.get(name, "").split(",") if o]   # noqa: E731
    ok, reason = origin_decision(_headers(), allowed=split("OI_REVIEW_ALLOWED_ORIGINS"),
                                 proxy_origins=split("OI_REVIEW_PROXY_ORIGINS"),
                                 forwarded_host=os.environ.get("OI_REVIEW_FORWARDED_HOST") or None)
    return ok, reason if ok else f"{reason} – nur Ansicht, es wird nichts gespeichert oder gesichert."


def checks_panel(gold: GoldSet, origin_ok: bool, origin_reason: str):
    """Why writing is or is not enabled: integrity of every gold file, then the connection."""
    rows = integrity(gold)
    bad = [r for r in rows if r["status"] != "ok"]
    with st.expander("Integritätsprüfung und Verbindung", expanded=bool(bad or gold.problems or not origin_ok)):
        st.markdown("**Gold-Dateien gegen MANIFEST.sha256** (nur gelesen, nichts wird neu signiert)")
        st.dataframe([{"Datei": r["file"], "Status": r["status"], "erwartet (Manifest)": r["expected_sha256"] or "–",
                       "tatsächlich": r["actual_sha256"] or "–"} for r in rows], hide_index=True,
                     use_container_width=True)
        other = [p for p in gold.problems if "MANIFEST.sha256" not in p]
        if other:
            st.markdown("**Weitere Befunde der Validierung**")
            st.code("\n".join(other[:30]), language=None)
        headers = _headers()
        st.markdown("**Verbindung** – " + ("✅ " if origin_ok else "⛔ ") + origin_reason)
        st.caption(" · ".join(f"{name}: {headers.get(name, '–')}" for name in CONNECTION_HEADERS))


def page(gold_dir: str, decisions_path: str, branch: str, reviewer: str):
    gold_dir, decisions = Path(gold_dir), Path(decisions_path)
    try:
        gold = GoldSet.load(gold_dir)
    except GoldReviewError as error:
        st.error(f"Gold-Daten nicht verfügbar: {error}")
        return
    repo, store = gold.root, DecisionStore(decisions)
    st.title("Gold-Standard prüfen")
    st.caption(f"Für die Prüfung durch einen einzelnen Owner gedacht. Der Reviewer-Name („{reviewer}“) ist eine "
               "Bezeichnung, keine geprüfte Identität; für mehrere Prüfer ist diese Seite nicht geeignet.")
    if st.session_state.get("gold_flash"):
        st.success(st.session_state.pop("gold_flash"))
    # writing only after the integrity check of the gold files has passed, and only from a configured origin
    origin_ok, origin_reason = write_allowed()
    read_only = not gold.writable or not origin_ok
    if not gold.writable:
        st.error("Die Gold-Dateien sind ungültig oder passen nicht zu MANIFEST.sha256 – nur Ansicht, es wird nichts "
                 "gespeichert. Einzelheiten unter „Integritätsprüfung und Verbindung“:\n\n"
                 + "\n".join(f"- {p}" for p in gold.problems[:20]))
    if not origin_ok:
        st.error(origin_reason)
    checks_panel(gold, origin_ok, origin_reason)
    try:
        stats = progress(gold, store)
    except GoldReviewError as error:
        st.error(f"Entscheidungsdatei nicht lesbar – nur Ansicht: {error}")
        return
    cols = st.columns(7)
    for col, (label, key) in zip(cols, (("Gesamt", "total"), ("Übernommen (final)", "adopted"),
                                        ("Bestätigt (Entwurf)", "confirmed"), ("Abgelehnt (Entwurf)", "rejected"),
                                        ("Offen", "open"), ("Zurückgestellt", "needs_review"),
                                        ("Erneut prüfen", "stale"))):
        col.metric(label, stats[key])
    if stats["adopted"]:
        st.caption("„Übernommen (final)“: Entscheidungen, die die Finalisierung in den Gold-Standard übernommen hat "
                   "(finalization.json nennt Entscheidung, Feld, Wert und den geprüften Inhalt). Ändert sich der Inhalt "
                   "einer Stelle später, ist sie wieder „Erneut prüfen“.")
    if stats["stale"]:
        st.caption("„Erneut prüfen“: Seit deiner Entscheidung hat sich die Grundlage dieser Stellen geändert "
                   "(Zitat, Bewertungen, Frage oder Dokument). Sie zählen als offen; die frühere Entscheidung bleibt "
                   "im Verlauf.")
    st.caption(f"Verbindliche Owner-Feldentscheidungen in adjudications.jsonl: {stats['owner_field_decisions']} Zeilen "
               f"zu {stats['spans_with_owner_field_decisions']} Stellen – das sind einzelne Feldentscheidungen, keine "
               f"bestätigten Belege. Final im Gold-Standard (gold.jsonl): {stats['final_gold']}. Entwürfe werden erst "
               "durch eine separate, geprüfte Finalisierung zu Gold.")
    backup(gold, decisions, branch, read_only)
    verification, originals, layouts = sources(gold, repo / CACHE)
    st.divider()

    left, mid, right, jump = st.columns([2, 2, 2, 1])
    chosen = left.selectbox("Auswahl", list(FILTERS), format_func=FILTERS.get)
    doc = mid.selectbox("Dokument", [None, *gold.documents], format_func=lambda d: "alle" if d is None else d)
    question = right.selectbox("Frage", [None, *gold.questions], format_func=lambda q: "alle" if q is None else q)
    target = jump.text_input("Gehe zu", placeholder="G66").strip().upper()
    ids = select(gold, store, filter=chosen, doc_id=doc, question=question, verification=verification,
                 originals=originals)
    if target and target != st.session_state.get("gold_jump"):     # a new jump target, applied once
        st.session_state["gold_jump"] = target
        if target in gold.ids():
            st.session_state["gold_span"] = target
        else:
            st.error(f"Unbekannte Stelle {target}.")
    sid = st.session_state.get("gold_span")
    if sid in gold.ids() and sid not in ids and sid == st.session_state.get("gold_jump"):
        ids = [sid, *ids]                                             # the jumped-to span, even outside the filter
    if not ids:
        st.info("Keine Stellen in dieser Auswahl.")
        return
    if sid not in ids:
        sid = ids[0]
    position = ids.index(sid)
    back, forward, unresolved, where = st.columns([1, 1, 2, 3])
    if back.button("Zurück", disabled=position == 0):
        st.session_state["gold_span"] = ids[position - 1]
        st.rerun()
    if forward.button("Weiter", disabled=position == len(ids) - 1):
        st.session_state["gold_span"] = ids[position + 1]
        st.rerun()
    if unresolved.button("Nächste ungeklärte"):
        following = next_unresolved(gold, store, sid)
        if following:
            st.session_state["gold_span"] = following
            st.rerun()
        st.info("Keine ungeklärten Stellen mehr.")
    where.caption(f"Stelle {position + 1} von {len(ids)} in dieser Auswahl")
    st.session_state["gold_span"] = sid
    v = view(gold, sid, verification, originals, layouts, decisions=store)
    details(v)
    assessments_table(v)
    decision_form(gold, store, v, reviewer, read_only)


def configured() -> tuple[str, str, str] | None:
    gold = os.environ.get("OI_REVIEW_GOLD")
    if not gold:
        return None
    return gold, os.environ.get("OI_GOLD_DECISIONS", "eval/gold-review/decisions.jsonl"), \
        os.environ.get("OI_GOLD_REVIEW_BRANCH", "gold-review/owner")

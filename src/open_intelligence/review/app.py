"""Streamlit review interface: statement or search result -> chunk -> original, with ratings.

Started by ``python -m open_intelligence.review`` (which binds it to 127.0.0.1 and passes the
configuration in OI_REVIEW_* variables). All data access goes through
``review.sources.ReviewData`` (read-only) and ``review.ratings`` (append-only ratings).
"""

from __future__ import annotations

import html
import json
import os

import streamlit as st

from open_intelligence.ai.evidence import key
from open_intelligence.review.ratings import (DEFAULT_EXPORT_FIELDS, EXPORT_FIELDS, FLAGS, REVIEWER, VALUES,
                                              RatingError, RatingStore, export, preview, target_of)
from open_intelligence.review import gold_page
from open_intelligence.review.sources import ReviewData, ReviewError

GOLD_VIEW = "0 Gold-Standard prüfen"
VIEWS = ("1 Aussagen und Suche", "2 Chunk", "3 Original", "4 Bewertungen und Export")
VALUE_LABELS = {"relevant": "relevant", "partial": "teilweise", "not_relevant": "nicht relevant", "unclear": "unklar"}
FLAG_LABELS = {"chunk_boundary_problem": "Chunk-Grenze problematisch", "evidence_missing": "Beleg fehlt"}
MISSING = "– nicht vorhanden –"

st.set_page_config(page_title="Open Intelligence – Prüfung", layout="wide")


@st.cache_resource
def data(store: str, workspace: str, review_dir: str) -> ReviewData:
    return ReviewData(store, workspace=workspace or None, runs_dir=os.path.join(review_dir, "runs"))


def config() -> tuple[str, str, str, str]:
    store = os.environ.get("OI_REVIEW_STORE")
    if not store and not os.environ.get("OI_REVIEW_GOLD"):
        st.error("Bitte über `python -m open_intelligence.review --store …` (oder `--gold …`) starten.")
        st.stop()
    return store, os.environ.get("OI_REVIEW_WORKSPACE", ""), os.environ.get("OI_REVIEW_DIR", "open-intelligence-review"), \
        os.environ.get("OI_REVIEW_REVIEWER", "owner")


def go(view: str, **state):
    st.session_state.update(state, view=view)
    st.rerun()


def show(value):
    return MISSING if value in (None, [], "", {}) else value


def highlight(text: str, start=None, end=None) -> str:
    """HTML-escaped text; [start, end) marked only when the positions come from a check."""
    if start is None or end is None or not 0 <= start < end <= len(text):
        return f"<div style='white-space:pre-wrap'>{html.escape(text)}</div>"
    return ("<div style='white-space:pre-wrap'>" + html.escape(text[:start]) + "<mark>" + html.escape(text[start:end])
            + "</mark>" + html.escape(text[end:]) + "</div>")


def evidence_line(evidence: dict) -> str:
    status = {"exact_in_original": "✅ wörtlich im Original", "found_in_extracted_text": "✅ im extrahierten Text gefunden",
              "not_found": "❌ nicht im Original gefunden", "original_unavailable": "⚠️ Original nicht verfügbar",
              "no_source": "⚠️ kein Original angegeben"}.get(evidence.get("status"), evidence.get("status"))
    return f"{status} – {evidence.get('method', '')}"


def statement_list(items: list[dict], *, run_id: str, kind: str):
    for item in items:
        with st.container(border=True):
            st.markdown(f"**{html.escape(item.get('statement') or '')}**")
            st.caption(f"{kind} {item.get('id')} · fact_id {show(item.get('fact_id'))} · query_id {show(item.get('query_id'))}"
                       + (f" · semantische Stützung: {item['semantic_support']}" if item.get("semantic_support") else ""))
            st.markdown(f"> {html.escape(item.get('quote') or '')}")
            evidence = item["evidence"]
            st.write("Zitatprüfung jetzt: " + evidence_line(evidence))
            if item.get("stored_evidence"):
                st.caption(f"gespeichertes Ergebnis der Analyse: {item['stored_evidence'].get('status')}")
            context = {"run_id": run_id, "query_id": item.get("query_id"), "fact_id": item.get("fact_id") or
                       (f"{run_id}:{item.get('id')}" if item.get("id") else None), "quote": item.get("quote"),
                       "evidence": evidence, "statement": item.get("statement")}
            columns = st.columns(4)
            for i, c in enumerate(evidence.get("chunks", [])[:3]):
                if columns[i].button(f"Chunk {c['chunk_id'][:10]}…", key=f"{run_id}-{item.get('id')}-{c['chunk_id']}",
                                     help=c["method"]):
                    go(VIEWS[1], chunk_id=c["chunk_id"], context=context)
            if not evidence.get("chunks"):
                columns[0].caption("kein Chunk zugeordnet")
            if item.get("retrieval_id") and columns[3].button("Original", key=f"{run_id}-{item.get('id')}-orig"):
                go(VIEWS[2], retrieval_id=item["retrieval_id"], context=context)


def view_statements(d: ReviewData):
    source = st.radio("Quelle", ("Volltextsuche", "Gespeicherte KI-Analysen", "Gespeicherte Runs"), horizontal=True)
    if source == "Volltextsuche":
        with st.form("search"):
            query = st.text_input("Suchbegriffe", value=st.session_state.get("query", ""))
            match = st.radio("Treffer", ("alle Begriffe", "irgendein Begriff"), horizontal=True)
            submitted = st.form_submit_button("Suchen")
        if submitted:
            st.session_state["query"] = query
            st.session_state["match"] = "any" if match.startswith("irgend") else "all"
        if st.session_state.get("query"):
            try:
                report = d.search(st.session_state["query"], match=st.session_state.get("match", "all"))
            except ReviewError as error:
                st.error(str(error))
                return
            coverage = report["coverage"]
            st.caption(f"{len(report['results'])} Treffer · {coverage['indexed_documents']} Dokumente im Index · "
                       f"{coverage['withheld_results']} zurückgehalten (Freigabe fehlt)")
            for r in report["results"]:
                with st.container(border=True):
                    st.markdown(f"**{r['rank']}.** {html.escape(r['snippet'])}")
                    source = (r["sources"] or [{}])[0]
                    st.caption(f"{source.get('provider')} {source.get('record_kind')} {source.get('record_id')} · "
                               f"Chunk {r['chunk_id']} · Score {r['score']}")
                    if st.button("Chunk prüfen", key=f"search-{r['chunk_id']}"):
                        go(VIEWS[1], chunk_id=r["chunk_id"],
                           context={"run_id": "live-search", "query_id": st.session_state["query"], "fact_id": None})
            for item in report["limitations"]:
                st.caption(item)
    elif source == "Gespeicherte KI-Analysen":
        analyses = d.analyses()
        if not analyses:
            st.info("In diesem Bereich sind keine KI-Analysen gespeichert (`analyze-original`).")
            return
        labels = {f"{a['analysis_id'][:12]} · {a['source'].get('record_id')} · {a['model']} · {a['findings']} Aussagen":
                  a["analysis_id"] for a in analyses}
        chosen = labels[st.selectbox("Analyse", list(labels))]
        statement_list(d.findings(chosen), run_id=f"analysis:{chosen}", kind="Aussage")
    else:
        runs = d.runs()
        if not runs:
            st.info(f"Keine gespeicherten Runs in `{d.runs_dir}`. Dort können Ausgaben von "
                    "`scripts/compare_search.py`, `documents search --json` oder eine Aussagen-Datei liegen.")
            return
        try:
            run = d.run(st.selectbox("Run", runs))
        except ReviewError as error:
            st.error(str(error))
            return
        if run["kind"] == "claims":
            if run["demo"]:
                st.warning("DEMONSTRATIONSDATEN – " + (run.get("label") or "keine produktiven Ergebnisse"))
            statement_list(run["claims"], run_id=run["run_id"], kind="Aussage")
            return
        query = st.selectbox("Frage / Suche", list(run["queries"]))
        modes = run["queries"][query]
        if not modes:
            st.info("Für diese Frage enthält der Run keine Rangliste.")
            return
        mode = st.radio("Modus", list(modes), horizontal=True)
        for e in modes[mode]:
            with st.container(border=True):
                st.markdown(f"**{e.get('rank')}.** " + html.escape(" ".join((e.get("text") or "").split())[:300]))
                st.caption(f"Chunk {e.get('chunk_id')} · {e.get('provider') or ''} {e.get('record_id') or ''}")
                if st.button("Chunk prüfen", key=f"{run['run_id']}-{query}-{mode}-{e.get('chunk_id')}"):
                    go(VIEWS[1], chunk_id=e["chunk_id"],
                       context={"run_id": run["run_id"], "query_id": query, "fact_id": None})


def view_chunk(d: ReviewData, store: RatingStore, reviewer: str):
    chunk_id, context = st.session_state.get("chunk_id"), st.session_state.get("context") or {}
    if not chunk_id:
        st.info("Noch kein Chunk gewählt – in Ansicht 1 eine Aussage oder einen Treffer öffnen.")
        return
    if st.button("← zurück zur Aussage / Suche"):
        go(VIEWS[0])
    try:
        view = d.chunk(chunk_id)
    except ReviewError as error:
        st.error(str(error))
        return
    if "withheld" in view:
        st.error(f"Chunk zurückgehalten: das Original erlaubt die Anzeige derzeit nicht ({', '.join(view['withheld'])}).")
        return
    chunk, document = view["chunk"], view["document"]
    if context.get("statement"):
        st.markdown(f"**Aussage:** {html.escape(context['statement'])}")
    left, right = st.columns([3, 2])
    with left:
        for p in view["previous"]:
            with st.expander(f"Vorgänger · Chunk {p['sequence']} · {p['chunk_id'][:12]}…"):
                st.markdown(highlight(p["text"]), unsafe_allow_html=True)
        st.subheader(f"Chunk {chunk['sequence']} · {chunk['chunk_id']}")
        quote = context.get("quote")
        start = end = None
        if quote:   # marked only where the quotation occurs verbatim in the chunk text
            position = chunk["text"].find(quote.strip())
            if position >= 0:
                start, end = position, position + len(quote.strip())
            elif key(quote) not in key(chunk["text"]):
                st.caption("Das Zitat steht nicht vollständig in diesem Chunk (Grenze oder Abweichung).")
        st.markdown(highlight(chunk["text"], start, end), unsafe_allow_html=True)
        if quote and start is None and key(quote) in key(chunk["text"]):
            st.caption("Zitat nach Normalisierung von Leerraum/Anführungszeichen im Chunk gefunden; keine Markierung.")
        for n in view["next"]:
            with st.expander(f"Nachfolger · Chunk {n['sequence']} · {n['chunk_id'][:12]}…"):
                st.markdown(highlight(n["text"]), unsafe_allow_html=True)
    with right:
        st.markdown("**Chunk**")
        st.table({"Feld": ["Dokument (SHA-256)", "Index", "Überschriften", "Seiten", "Art", "Textposition (extrahiert)",
                           "Byte-Bereich im Original"],
                  "Wert": [chunk["sha256"], view["index_scope"], show(" > ".join(chunk["headings"])),
                           show(", ".join(map(str, chunk["pages"]))), show(", ".join(chunk["kinds"])),
                           show(f"{chunk['text_start']}–{chunk['text_end']}" if chunk["text_start"] is not None else None),
                           show(f"{chunk['byte_start']}–{chunk['byte_end']} (abgeleitet, keine verifizierte Zitatstelle)"
                                if chunk["byte_start"] is not None else None)]})
        st.markdown("**Extraktion**")
        st.table({"Feld": ["Format", "Engine", "Engine-Version", "Status", "Byte-Basis", "Verarbeitungs-Digest"],
                  "Wert": [show(document.get("format")), show(document.get("engine")), show(document.get("engine_version")),
                           show(document.get("status")), show(document.get("byte_basis")),
                           show((document.get("processing_digest") or "")[:16])]})
        st.markdown("**Quellen**")
        for s in view["sources"]:
            st.caption(f"{s['provider']} · {s['record_kind']} · {s['record_id']} · {s['retrieval_id'][:12]}…")
            if st.button("Original öffnen", key=f"orig-{s['retrieval_id']}"):
                go(VIEWS[2], retrieval_id=s["retrieval_id"], pages=chunk["pages"], from_chunk=chunk_id)
    st.divider()
    rate(store, reviewer, {"run_id": context.get("run_id"), "query_id": context.get("query_id"),
                           "fact_id": context.get("fact_id"), "document_id": chunk["sha256"], "chunk_id": chunk_id},
         view["index_version"])


def rate(store: RatingStore, reviewer: str, target: dict, index_version: dict):
    st.subheader("Bewertung")
    current = store.current(target, reviewer)
    with st.form(f"rate-{'-'.join(map(str, target_of(target)))}"):
        value = st.radio("Wert", VALUES, format_func=VALUE_LABELS.get, horizontal=True,
                         index=VALUES.index(current["value"]) if current else 3)
        flags = [f for f in FLAGS if st.checkbox(FLAG_LABELS[f], value=bool(current and f in current["flags"]))]
        reason = st.text_area("Begründung", value=current["reason"] if current else "")
        if st.form_submit_button(f"Bewertung als „{reviewer}“ speichern"):
            try:
                store.add(reviewer=reviewer, value=value, target=target, index_version=index_version, reason=reason,
                          flags=flags)
                st.success("Gespeichert (neue Zeile, frühere Bewertungen bleiben erhalten).")
            except RatingError as error:
                st.error(str(error))
    history = store.history(target)
    if history:
        st.caption("Verlauf dieses Ziels (alle Reviewer):")
        st.dataframe([{k: r[k] for k in ("created_at", "reviewer", "value", "flags", "reason", "supersedes")}
                      for r in history], use_container_width=True)


def view_original(d: ReviewData):
    rid = st.session_state.get("retrieval_id")
    if not rid:
        st.info("Noch kein Original gewählt.")
        return
    back = st.columns(2)
    if st.session_state.get("from_chunk") and back[0].button("← zurück zum Chunk"):
        go(VIEWS[1])
    if back[1].button("← zurück zur Aussage / Suche"):
        go(VIEWS[0])
    try:
        original = d.original(rid)
    except ReviewError as error:
        st.error(str(error))
        return
    r = original["retrieval"]
    st.subheader(f"{r['provider']} · {r['record_kind']} · {r['record_id']}")
    st.caption(f"Abruf {r['retrieved_at']} · {r['content_type']} · {r['byte_length']:,} Bytes · SHA-256 {r['sha256']} "
               "(beim Lesen geprüft) · Quelle " + str(r["source_url"]))
    context = st.session_state.get("context") or {}
    evidence = context.get("evidence") or {}
    if original["kind"] == "pdf":
        pages = st.session_state.get("pages") or []
        st.info("Seitennavigation: " + (f"Seite {', '.join(map(str, pages))} laut Chunk-Metadaten – keine verifizierte "
                                       "Markierung im PDF." if pages else "keine Seitenangabe vorhanden."))
        st.download_button("PDF herunterladen / lokal öffnen", original["content"], file_name=f"{r['record_id']}.pdf",
                           mime="application/pdf")
    elif original["text"] is not None:
        start, end = evidence.get("text_start"), evidence.get("text_end")
        verified = evidence.get("verified") and evidence.get("sha256") == r["sha256"]
        st.caption("Markierung: verifizierte Zitatstelle (ai.evidence, jetzt geprüft)" if verified and start is not None
                   else "Keine Markierung (keine geprüfte Zitatstelle für dieses Original).")
        st.markdown(highlight(original["text"], start if verified else None, end if verified else None),
                    unsafe_allow_html=True)
        st.download_button("Originaldatei herunterladen", original["content"], file_name=f"{r['record_id']}",
                           mime=r["content_type"] or "application/octet-stream")
    else:
        st.warning("Dieses Original kann hier nicht als Text angezeigt werden.")
        st.download_button("Originaldatei herunterladen", original["content"], file_name=f"{r['record_id']}")
    extracted = d.extracted_text(r["sha256"])
    with st.expander("Extrahierte Textfassung aus dem Index"):
        st.text(extracted if extracted is not None else "nicht verarbeitet (kein Eintrag im Index)")
    if original["related"]:
        st.markdown("**Weitere Originale desselben Quelldatensatzes**")
        for other in original["related"]:
            if st.button(f"{other['record_kind']} · {other['content_type']} · {other['retrieval_id'][:12]}…",
                         key=f"rel-{other['retrieval_id']}"):
                go(VIEWS[2], retrieval_id=other["retrieval_id"])


def view_ratings(store: RatingStore, review_dir: str, reviewer: str):
    ratings = store.all()
    st.caption(f"{len(ratings)} Bewertung(en) in `{store.path}` (append-only)")
    if not ratings:
        return
    reviewers = sorted({r["reviewer"] for r in ratings})
    chosen = st.multiselect("Reviewer", reviewers, default=[reviewer] if reviewer in reviewers else reviewers)
    latest_only = st.checkbox("nur jeweils neueste Bewertung je Ziel und Reviewer", value=True)
    selected = [r for r in ratings if r["reviewer"] in chosen]
    if latest_only:
        latest = {}
        for r in selected:
            latest[(target_of(r), r["reviewer"])] = r
        selected = list(latest.values())
    st.dataframe([{k: r.get(k) for k in ("created_at", "reviewer", "value", "run_id", "query_id", "fact_id", "chunk_id")}
                  for r in selected], use_container_width=True)
    st.subheader("Review-Export")
    fields = st.multiselect("Felder", EXPORT_FIELDS, default=list(DEFAULT_EXPORT_FIELDS),
                            help="Begründung (Freitext) nur auf ausdrückliche Wahl. Chunk-Texte, Originale, PDFs, "
                                 "Embeddings, Datenbanken und Zugangsdaten sind nie enthalten.")
    if fields and selected:
        st.caption(f"Vorschau ({len(selected)} Datensätze, erste 3):")
        st.code(json.dumps(preview(selected[:3], fields), ensure_ascii=False, indent=1), language="json")
        confirmed = st.checkbox(f"Ich habe die Felder geprüft: {', '.join(f for f in EXPORT_FIELDS if f in fields)}")
        if st.button("Export schreiben", disabled=not confirmed):
            try:
                path = export(selected, fields, review_dir)
                st.success(f"Geschrieben nach `{path}` (ratings.jsonl, manifest.json). Nichts wurde übertragen.")
            except RatingError as error:
                st.error(str(error))


def main():
    store_path, workspace, review_dir, default_reviewer = config()
    gold = gold_page.configured()
    d = None
    if store_path:
        try:
            d = data(store_path, workspace, review_dir)
        except Exception as error:   # e.g. an unknown workspace: shown instead of a traceback
            st.error(f"Daten nicht verfügbar: {error}")
            st.stop()
    views = ((GOLD_VIEW,) if gold else ()) + (VIEWS if d else ())
    store = RatingStore(review_dir)
    with st.sidebar:
        st.title("Prüfoberfläche")
        if d:
            overview = d.overview()
            st.caption(f"{overview['label']} · {overview['documents']} Dokumente · {overview['chunks']} Chunks · "
                       f"{overview['analyses']} KI-Analysen · {overview['runs']} gespeicherte Runs")
        else:
            st.caption("Gold-Prüfung ohne Korpus: Gold-Dateien, offizielle PDF-Links, bei Bedarf die acht DIP-Texte.")
        reviewer = st.text_input("Reviewer", value=st.session_state.get("reviewer", default_reviewer))
        if not REVIEWER.fullmatch(reviewer):
            st.error("Reviewer: Buchstaben, Ziffern, '.', '_' oder '-'")
            reviewer = default_reviewer
        st.session_state["reviewer"] = reviewer
        chosen = st.session_state.get("view", views[0])
        view = st.radio("Ansicht", views, index=views.index(chosen) if chosen in views else 0)
        st.session_state["view"] = view
        st.caption("Nur lesend auf Store und Gold-Dateien; Bewertungen lokal in " + review_dir)
    if view == GOLD_VIEW:
        gold_page.page(*gold, reviewer)
    elif view == VIEWS[0]:
        view_statements(d)
    elif view == VIEWS[1]:
        view_chunk(d, store, reviewer)
    elif view == VIEWS[2]:
        view_original(d)
    else:
        view_ratings(store, review_dir, reviewer)


main()

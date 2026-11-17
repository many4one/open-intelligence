"""Local web interface of the model bench (Streamlit, bound to 127.0.0.1 by ``bench ui``).

Pick documents, a model (local or API), a method; see what would be sent and what it could
cost; start the test; inspect every statement with its quotation check and the place in the
page text; rate statements; compare two runs. All logic lives in ``pipeline``, ``validate``
and ``metrics``: this file only displays it. An API run needs the same explicit release as on
the command line.
"""

from __future__ import annotations

import html
import os
from pathlib import Path

import streamlit as st

from open_intelligence.bench import adapters, catalog, cli, corpus as corpus_module, metrics, pipeline
from open_intelligence.research.model import ResearchError

OUT = Path(os.environ.get("OI_BENCH_OUT", cli.DEFAULT_OUT))
CORPUS_DIR = Path(os.environ.get("OI_BENCH_CORPUS", cli.DEFAULT_CORPUS))
REFERENCE = Path(os.environ.get("OI_BENCH_REFERENCE", cli.DEFAULT_REFERENCE))
QUESTIONS = Path(os.environ.get("OI_BENCH_QUESTIONS", cli.DEFAULT_QUESTIONS))
METHOD_LABELS = {
    "analysis-full": "A · Vollständige Dokumentenanalyse (ein Aufruf)",
    "analysis-structured": "A · Strukturierte Analyse langer Dokumente (Seitengruppen)",
    "analysis-segments": "A · Segmentanalyse (experimentell, kein Standard)",
    "analysis-lines": "A · Zeilenverweise, Belege vom Code (experimentell, kein Standard)",
    "analysis-sections": "A · Abschnittsweise Aussagen mit Zeilenbelegen (experimentell, kein Standard)",
    "qa-full": "B · Frage mit vollständigen Dokumenten",
    "qa-structured": "B · Frage zweistufig (erst Aussagen je Dokument, dann Antwort)",
    "qa-pages": "B · Frage mit ausgewählten Seiten (BM25, Retrieval-Ersatz)",
    "qa-passages": "B · Frage mit gelieferten Retrieval-Passagen (z. B. OpenSearch)"}
STATUS_LABELS = {"exact": "wörtlich gefunden", "normalized": "gefunden (Leerraum/Typografie)",
                 "loose": "gefunden (Trennstriche/Umbrüche)", "wrong_page": "auf anderer Seite",
                 "not_found": "NICHT im Dokument", "too_short": "Zitat zu kurz", "no_quote": "kein Zitat",
                 "wrong_document": "in anderem Dokument", "unknown_document": "Dokument unbekannt"}
RATING_LABELS = {"correct": "korrekt", "partly": "teilweise", "incorrect": "falsch", "unsupported": "nicht belegt"}

st.set_page_config(page_title="Open Intelligence – Modellvergleich", layout="wide")


@st.cache_resource
def load_corpus():
    return corpus_module.load(CORPUS_DIR)


@st.cache_data
def load_reference():
    return metrics.load_reference(REFERENCE) if REFERENCE.is_file() else []


def run_label(record: dict) -> str:
    target = (record.get("question") or {}).get("id") or ", ".join(d["doc_id"] for d in record["documents"])
    return f"{record['created_at'][:16]} · {record['model']['key']} · {record['method']} · {target} · {record['status']}"


def score_of(record: dict) -> dict:
    ratings = metrics.load_ratings(OUT / "ratings.jsonl", record["run_id"])
    return metrics.score(record, load_reference(), ratings=ratings, questions=cli.load_questions(QUESTIONS))


def highlighted(doc, evidence: dict) -> str:
    """The page text with the cited range marked."""
    page = evidence.get("found_page")
    span = doc.page_char_range(page) if page else None
    if span is None:
        return ""
    text, start, end = doc.text[span[0]:span[1]], evidence.get("char_start"), evidence.get("char_end")
    if start is None:
        return f"<pre style='white-space:pre;overflow-x:auto;font-size:0.75rem'>{html.escape(text)}</pre>"
    a, b = max(0, start - span[0]), min(len(text), end - span[0])
    return ("<pre style='white-space:pre;overflow-x:auto;font-size:0.75rem'>" + html.escape(text[:a])
            + "<mark>" + html.escape(text[a:b]) + "</mark>" + html.escape(text[b:]) + "</pre>")


def page_start():
    corpus = load_corpus()
    entries = catalog.load()
    st.header("Test starten")
    left, right = st.columns(2)
    with left:
        where = st.radio("Ausführung", ("Lokal", "API"), horizontal=True, key="where",
                         help="Lokal: kein Text verlässt diesen Rechner. API: Dokumenttext wird an den Anbieter gesendet.")
        location = "local" if where == "Lokal" else "api"
        keys = [k for k, e in entries.items() if e.location == location]
        model_key = st.selectbox("Modell", keys, key="model",
                                 format_func=lambda k: f"{k} — {entries[k].model}")
        entry = entries[model_key]
        method = st.selectbox("Analyseverfahren", list(pipeline.METHODS), key="method", format_func=METHOD_LABELS.get)
    with right:
        doc_ids = [d.doc_id for d in corpus.documents]
        if method in pipeline.ANALYSIS_METHODS:
            chosen = [st.selectbox("Dokument", doc_ids, key="doc",
                                   format_func=lambda d: f"{d} ({len(corpus.get(d).entry['pages'])} Seiten)")]
            question = None
        else:
            chosen = st.multiselect("Dokumente (leer = alle)", doc_ids, key="docs") or doc_ids
            questions = [q for q in cli.load_questions(QUESTIONS) if "holdout" not in str(q.get("set", "")).lower()]
            options = [q["id"] for q in questions] + ["eigene Frage"]
            picked = st.selectbox("Frage", options, key="question",
                                  format_func=lambda i: next((f"{q['id']}: {q['question']}" for q in questions if q["id"] == i), i))
            if picked == "eigene Frage":
                text = st.text_input("Fragetext", key="ask")
                question = {"id": "custom", "question": text} if text.strip() else None
            else:
                question = next(q for q in questions if q["id"] == picked)
        passages_file = st.text_input("Passagen-Datei (JSON)", key="passages") if method == "qa-passages" else ""
    info = entry.info
    if info.get("notes"):
        st.caption(f"{info['notes']} · Datenstand: {info.get('basis', 'siehe Katalog')}")
    try:
        plan = pipeline.estimate(entry, corpus, method, chosen)
    except ResearchError as error:
        st.error(str(error))
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Aufrufe", plan["requests"])
    c2.metric("Eingabe (Tokens, geschätzt)", f"{plan['estimated_input_tokens']:,}")
    c3.metric("Speicher (geschätzt)", "–" if plan["estimated_memory_gb"] is None else f"{plan['estimated_memory_gb']} GB")
    c4.metric("Kosten (erwartet / maximal)", "0 USD" if plan["worst_case_usd"] is None
              else f"{plan['expected_usd']:.3f} / {plan['worst_case_usd']:.3f} USD")
    if not plan["fits_context_window"]:
        st.warning("Die Eingabe passt nicht in das Kontextfenster dieses Modells. Nichts wird gekürzt: "
                   "bitte das strukturierte Verfahren, Seitenauswahl oder ein größeres Kontextfenster wählen.")
    release = {"allow": False, "limit": None, "prices": entry.prices_verified, "word": ""}
    if location == "api":
        st.error(f"Externe Übertragung: Der Text von {len(chosen)} Dokument(en) ({', '.join(chosen)}) würde an "
                 f"{entry.describe()['endpoint_host']} gesendet. Kostenpflichtig.")
        release["allow"] = st.checkbox("Ich gebe die Übertragung dieser Dokumente frei", key="allow")
        release["limit"] = st.number_input("Kostengrenze für diesen Lauf (USD)", min_value=0.0, value=0.0, step=0.1, key="limit")
        if not entry.prices_verified:
            release["prices"] = st.checkbox("Ich habe die Katalogpreise auf der Anbieterseite geprüft", key="prices")
        release["word"] = st.text_input("Zur Bestätigung SEND eingeben", key="word")
    ready = (question is not None or method in pipeline.ANALYSIS_METHODS) and plan["fits_context_window"]
    if location == "api":
        ready = ready and release["allow"] and release["limit"] > 0 and release["prices"] and release["word"] == "SEND"
    if st.button("Test starten", type="primary", disabled=not ready, key="start"):
        try:
            adapter = adapters.create(entry, allow_external=release["allow"],
                                      local_only=os.environ.get("OI_BENCH_LOCAL_ONLY") == "1")
            label = (chosen[0] if question is None else question["id"]).replace("/", "-")
            session = pipeline.Session(adapter, OUT, run_id=pipeline.new_run_id(method, entry, label),
                                       max_cost_usd=release["limit"], allow_unverified_prices=bool(release["prices"]))
            with st.spinner("Modell arbeitet …"):
                if question is None:
                    record = pipeline.run_analysis(session, corpus, chosen[0], method=method)
                else:
                    passages = pipeline.load_passages(Path(passages_file), question["id"]) if passages_file else None
                    record = pipeline.run_qa(session, corpus, question, method=method, doc_ids=chosen, passages=passages)
        except (ResearchError, OSError, ValueError) as error:
            st.error(f"Nicht ausgeführt: {error}")
            return
        st.session_state["last_run"] = record["run_id"]
        if record["status"] == "completed":
            st.success(cli.summary_line(record))
        else:
            st.error(cli.summary_line(record))
        st.info("Ergebnis unter „Ergebnis und Belege“ ansehen.")


def page_result():
    st.header("Ergebnis und Belege")
    runs = cli.list_runs(OUT)
    if not runs:
        st.info(f"Noch keine Läufe in {OUT / 'runs'}.")
        return
    ids = [r["run_id"] for r in runs]
    default = ids.index(st.session_state["last_run"]) if st.session_state.get("last_run") in ids else 0
    record = runs[ids.index(st.selectbox("Lauf", ids, index=default, key="result_run",
                                         format_func=lambda i: run_label(runs[ids.index(i)])))]
    corpus, score, output = load_corpus(), score_of(record), record.get("output") or {}
    q, c, o = score["source_quality"], score["coverage"], score["operation"]
    cols = st.columns(6)
    cols[0].metric("Aussagen", q["statements"])
    cols[1].metric("Zitat verifiziert", f"{q['quotation_verified']}/{q['statements']}")
    cols[2].metric("Erfundene Zitate", q["invented_or_not_found"])
    cols[3].metric("Referenz abgedeckt", f"{c['covered']}/{c['reference_statements']}")
    cols[4].metric("Laufzeit", f"{o['seconds']} s")
    cols[5].metric("Kosten (USD)", f"{(o['cost_usd'] or 0):.3f}")
    qv = score["dimensions"]["quotation_verification"]
    st.caption("Zitate aller Arten: " + " · ".join(
        f"{label} {qv['by_kind'][kind]['verified']}/{qv['by_kind'][kind]['items']} verifiziert"
        for kind, label in (("statements", "Aussagen"), ("entities", "Entitäten"), ("relations", "Relationen")))
        + f" · gemeinsam abgedeckt {c['covered_jointly']} · Zahlen der Zusammenfassung ohne verifiziertes Zitat: "
        + (", ".join(qv["summary"]["numbers_without_verified_quote"]) or "–"))
    st.caption("Externe Übertragung: " + ("JA, an " + str(record["disclosure"]["endpoint_host"])
                                          if record["disclosure"]["external_transmission"] else "nein (lokal)")
               + f" · Modell {record['model']['model']} · {o['prompt_tokens']} Eingabe-/{o['completion_tokens']} "
                 f"Ausgabe-Tokens · {o['output_tokens_per_second'] or '–'} Tokens/s")
    if record.get("error"):
        st.error(f"{record['error']['kind']}: {record['error']['message']}")
    if record.get("question"):
        st.subheader(record["question"]["text"])
        st.write(output.get("answer") or "–")
        if output.get("gaps"):
            st.caption("Lücken laut Modell: " + output["gaps"])
        if score["attribution"]:
            t = score["attribution"]
            st.write(f"Benötigte Referenzaussagen: {t['needed_statements']} · genutzt {t['used']} · bereitgestellt, aber "
                     f"nicht genutzt (Modell) {t['provided_not_used']} · nicht bereitgestellt (Retrieval) {t['not_provided']}")
    else:
        st.write(output.get("summary") or "–")
    statements = output.get("statements") or []
    if not statements:
        return
    by_statement = {}
    for row in c["rows"]:
        for sid in row["model_statements"]:
            by_statement.setdefault(sid, []).append(row["reference_id"])
    outside = set(c["outside_reference_ids"])
    st.dataframe([{"ID": s["id"], "Referenz": ", ".join(by_statement.get(s["id"], [])) or
                   ("außerhalb" if s["id"] in outside else "–"), "Aussage": s["text"], "Kategorie": s["category"], "Sprecher": s["speaker"],
                   "Unsicherheit": s["uncertainty"], "Dokument": s["evidence"]["doc_id"],
                   "Seite": s["evidence"]["found_page"] or s["page"], "Beleg": STATUS_LABELS.get(s["evidence"]["status"]),
                   "Bytes": None if s["evidence"]["byte_start"] is None
                   else f"{s['evidence']['byte_start']}–{s['evidence']['byte_end']}"} for s in statements],
                 width="stretch", hide_index=True)
    picked = st.selectbox("Aussage prüfen", [s["id"] for s in statements], key="statement")
    statement = next(s for s in statements if s["id"] == picked)
    evidence = statement["evidence"]
    left, right = st.columns(2)
    with left:
        st.markdown(f"**{statement['text']}**")
        st.write("Zitat des Modells:")
        st.code(statement["quote"] or "(keines)", language=None)
        if evidence["valid"]:
            st.success(f"{STATUS_LABELS[evidence['status']]} · {evidence['doc_id']} Seite {evidence['found_page']} · "
                       f"Bytes {evidence['byte_start']}–{evidence['byte_end']} der Textfassung "
                       f"{(evidence['text_sha256'] or '')[:12]}")
        else:
            st.error(f"{STATUS_LABELS.get(evidence['status'], evidence['status'])}: Diese Aussage hat keine gültige Quelle.")
        if statement["numbers"]:
            st.write("Zahlen: " + "; ".join(f"{n['value']} ({n['meaning']})" for n in statement["numbers"]))
        st.caption("Ein gefundenes Zitat zeigt nur, dass der Text im Dokument steht – nicht, dass die Aussage daraus "
                   "folgt oder wahr ist. Das entscheidet die manuelle Bewertung.")
        current = metrics.load_ratings(OUT / "ratings.jsonl", record["run_id"]).get(picked, {})
        rating = st.radio("Manuelle Bewertung", list(metrics.RATINGS), horizontal=True, format_func=RATING_LABELS.get,
                          index=list(metrics.RATINGS).index(current["rating"]) if current else None, key=f"rating_{picked}")
        note = st.text_input("Notiz", value=current.get("note", ""), key=f"note_{picked}")
        addition = st.checkbox("Wichtige Aussage, die im Referenzsatz fehlt", key=f"addition_{picked}",
                               value=bool(current.get("important_addition")), disabled=picked not in outside)
        if st.button("Bewertung speichern", key="save_rating", disabled=rating is None):
            cli.add_rating(OUT, record["run_id"], picked, rating, note, os.environ.get("USER", "reviewer"),
                           important_addition=addition)
            st.success("Gespeichert.")
    with right:
        doc = corpus.get(evidence.get("doc_id") or "")
        if doc is not None and evidence.get("found_page"):
            url = doc.entry.get("pdf_url")
            st.write(f"Seitentext {doc.doc_id}, Seite {evidence['found_page']}"
                     + (f" · [Original-PDF]({url}#page={evidence['found_page']})" if url else ""))
            st.html(highlighted(doc, evidence))
        else:
            st.info("Keine Fundstelle im Korpus.")


def page_compare():
    st.header("Zwei Läufe vergleichen")
    runs = cli.list_runs(OUT)
    if len(runs) < 2:
        st.info("Für einen Vergleich werden mindestens zwei Läufe gebraucht.")
        return
    ids = [r["run_id"] for r in runs]
    label = lambda i: run_label(runs[ids.index(i)])   # noqa: E731
    a = st.selectbox("Lauf A", ids, index=1, key="cmp_a", format_func=label)
    b = st.selectbox("Lauf B", ids, index=0, key="cmp_b", format_func=label)
    result = metrics.compare(score_of(runs[ids.index(a)]), score_of(runs[ids.index(b)]))
    if not result["comparable"]:
        st.warning("Die Läufe betreffen unterschiedliche Dokumente; die Werte sind nicht direkt vergleichbar.")
    st.dataframe([{"Kennzahl": r["metric"], "A": r["a"], "B": r["b"]} for r in result["table"]],
                 width="stretch", hide_index=True)
    reference = {r["id"]: r["statement"] for r in load_reference()}
    for title, key in (("Nur von A abgedeckt", "only_a"), ("Nur von B abgedeckt", "only_b"),
                       ("Von keinem abgedeckt", "neither")):
        with st.expander(f"{title} ({len(result[key])})"):
            for rid in result[key]:
                st.write(f"**{rid}** {reference.get(rid, '')}")
    st.caption("Abdeckung ist ein deterministischer Näherungswert (Fundstelle zitiert und Zahlen genannt). "
               "Sachliche Richtigkeit zeigt nur die manuelle Bewertung.")


def page_reference():
    st.header("Referenzsatz")
    reference, corpus = load_reference(), load_corpus()
    if not reference:
        st.info(f"{REFERENCE} nicht gefunden.")
        return
    st.caption(f"{len(reference)} Aussagen mit vollständigem Kontext; Status: vom Owner noch nicht geprüft.")
    doc_id = st.selectbox("Dokument", [d.doc_id for d in corpus.documents], key="ref_doc")
    for item in [r for r in reference if r["doc_id"] == doc_id]:
        with st.expander(f"{item['id']} · {item['statement'][:110]}"):
            st.write(item["statement"])
            st.caption(f"Sprecher {item['speaker']} · Art {item['kind']} · Stand {item['stichtag_or_period']} · "
                       f"Tabelle: {'ja' if item['is_table'] else 'nein'}")
            for evidence in item["evidence"]:
                st.write(f"{evidence['doc_id']} S. {evidence['page']} · Bytes {evidence['byte_start']}–{evidence['byte_end']}"
                         + (" · alternative Fundstelle" if evidence["alternative"] else ""))
                st.code(evidence.get("context") or evidence["quote"], language=None)


PAGES = {"Test starten": page_start, "Ergebnis und Belege": page_result, "Vergleich": page_compare,
         "Referenzsatz": page_reference}
st.sidebar.title("Modellvergleich")
choice = st.sidebar.radio("Ansicht", list(PAGES), key="view")
st.sidebar.caption(f"Korpus: {CORPUS_DIR.name}\n\nErgebnisse: {OUT}")
PAGES[choice]()

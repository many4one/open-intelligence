"""Content contract for every store (ADR-080 section 4, amendments E-2 and E-4; K2).

Every column of every database of a store and every kind of file in it has exactly one classification:

- ``WORDING`` (``w``): free text that can technically hold a source's wording (whatever is typical there). It is
  erased on deletion, inside JSON strings for JSON columns. The operator's name is wording (E-4).
- ``CONTENT`` (``i``): content of an original or derived from it (quotes, chunks, snapshots, vectors, full-text
  index data). The row is deleted or emptied on deletion; full-text indexes are optimised afterwards (the document
  index overwrites the entries of a deleted row at once instead: ADR-080, amendment of Paket 11).
- ``NONE`` (``o``): codes from closed sets, digests, times, identifiers, numbers. Kept.
- ``EXCEPTION`` (``a``): free text that is kept, with the written reason in ``EXCEPTIONS``.

This module holds data only; it imports nothing. ``tests/test_k2_content_contract.py`` compares it with the
schemas the stores create and with the files of a filled store: a column or a kind of file without a
classification fails the test. Which classified columns the deletion actually erases is checked there too.
"""

from __future__ import annotations

WORDING, CONTENT, NONE, EXCEPTION = "w", "i", "o", "a"
CLASSES = {WORDING: "Wortlaut", CONTENT: "Inhalt der Zeile", NONE: "ohne Inhalt", EXCEPTION: "Ausnahme"}


def _table(spec: str) -> dict[str, str]:
    """``"id o, title w, body w"`` → ``{"id": "o", "title": "w", "body": "w"}``."""
    out = {}
    for item in spec.split(","):
        column, cls = item.split()
        if cls not in CLASSES or column in out:
            raise ValueError(f"bad contract entry {item!r}")
        out[column] = cls
    return out


# Columns, per database file name and table. Full-text tables list their virtual columns and their shadow
# tables; ``sqlite_sequence`` is SQLite's own.
COLUMNS: dict[str, dict[str, dict[str, str]]] = {
    "wissen.sqlite3": {t: _table(s) for t, s in {
        "article_events": "id o, version o, status o, note w, purpose w, version_sha256 o, at o, actor w, binding w, uid o",
        "article_versions": "id o, article o, number o, parent o, title w, body w, sha256 o, origin o, tools w, "
                            "source_name w, source_sha256 o, parser o, created_at o, created_by w, uid o",
        "articles": "id o, slug a, title w, kind o, created_at o, created_by w, uid o",
        "assessments": "id o, claim o, state o, stage o, decision o, note w, replacement o, at o, actor w, uid o",
        "basis_releases": "id o, uid o, basis o, claim o, state_uid o, at o, actor w, reason w",
        "blocks": "id o, target_kind o, target_id o, mode o, reason o, at o, actor w, uid o",
        "claim_bases": "id o, uid o, claim o, share o, state_uid o, source o, at o, actor w, ended_at o, ended_by w, "
                       "ended_reason w, level o",
        "claims": "id o, text w, kind o, origin o, model_run o, case_name a, supersedes o, created_at o, created_by w, "
                  "uid o, rendering o, attribution w",
        "collection_events": "id o, uid o, version o, status o, note w, purpose w, version_sha256 o, binding w, at o, actor w",
        "collection_exports": "id o, uid o, collection o, version o, purpose w, out_dir w, manifest_sha256 o, manifest w, "
                              "at o, actor w",
        "collection_versions": "id o, uid o, collection o, number o, title w, parts w, sha256 o, created_at o, created_by w",
        "collections": "id o, uid o, slug a, kind o, title w, created_at o, created_by w",
        "comment_resolutions": "comment o, note w, at o, actor w, uid o",
        "comments": "id o, version o, position o, text w, at o, actor w, uid o",
        "entries": "id o, kind o, identity w, title w, created_at o, created_by w, uid o",
        "erasure_guard": "id o",
        "erasure_orders": "uid o, cause o, run o, kind o, core_sha256 o, fields o, old_sha256 o, new_sha256 o, "
                          "predecessor o, intermediate o, identity o, state o, at o",
        "erasures": "uid o, cause o, target_table o, target_uid o, target_column o, before o, after o, expected a, "
                    "state o, at o, guard o, erasure_order o",
        "evidence": "id o, claim o, kind o, direction o, text_version o, char_start o, char_end o, byte_start o, byte_end o, "
                    "page o, quote i, quote_status o, quote_method o, history_ref o, replaces o, added_at o, added_by w, uid o",
        "evidence_states": "id o, claim o, number o, digest o, evidence o, reason w, created_at o, uid o",
        "exports": "id o, article o, version o, purpose w, out_dir w, manifest_sha256 o, manifest w, at o, actor w, uid o",
        "history_refs": "id o, key o, family o, unit i, label w, version_sha256 o, version_kind o, inputs i, inputs_sha256 o, "
                        "processing o, snapshot i, snapshot_sha256 o, result_sha256 o, origin o, created_at o, created_by w, uid o",
        "invalidations": "evidence o, cause o, detail w, at o, actor w, uid o",
        "link_removals": "link o, reason w, at o, actor w, uid o",
        "links": "id o, from_kind o, from_id o, relation o, to_kind o, to_id o, basis o, note w, at o, actor w, uid o",
        "model_runs": "id o, provider w, model w, model_version w, configuration w, external o, inputs w, prompt_sha256 o, "
                      "outcome o, detail w, at o, actor w, uid o",
        "passage_reviews": "id o, article o, passage o, text_sha256 o, context_sha256 o, states o, asserts_fact o, basis o, "
                           "result o, finding w, note w, at o, actor w, uid o",
        "passages": "id o, version o, position o, kind o, text w, label o, section w, table_head w, claims o, neighbours o, "
                    "start o, end o, text_sha256 o, context_sha256 o, uid o, shares o",
        "proposal_decisions": "proposal o, decision o, new_version o, at o, actor w, uid o",
        "publications": "id o, export o, target w, legal_review w, compliance w, event o, at o, actor w, uid o",
        "shares": "id o, uid o, claim o, state o, target o, purpose w, source_protection o, carried o, created_at o, "
                  "created_by w, revoked_at o, revoked_by w, revoked_reason w",
        # schema 16, part 2: a text extraction that failed. The reason is a code of a closed set, ``number`` its
        # one figure; no column takes a message or anything a child process wrote (CHECKs of the table hold the
        # codes, the tools and the forms). ``pointer`` and ``actor`` as in ``text_versions``; the row goes with
        # its original.
        "text_failures": "id o, original_sha256 o, pointer i, representation o, code o, number o, tool o, "
                         "tool_version o, at o, actor w",
        # schema 17 (#204): the fingerprint of the beginning of a claim text or quote. Derived from the wording:
        # the triggers of the table remove the row when the text is emptied or deleted.
        "wording_marks": "kind o, id o, mark i",
        "wording_marks_procedure": "id o, procedure o",
        # schema 18 (#207, owner decision 5): a person ended the replacement of a claim by its corrected version.
        # The reason is a code of a closed set (a CHECK of the table holds it); the person's name is wording (E-4).
        "supersession_ends": "id o, uid o, claim o, successor o, reason o, at o, actor w",
        "text_proposals": "id o, version o, position o, text w, origin o, model_run o, at o, actor w, uid o",
        "text_releases": "id o, claim o, evidence o, at o, actor w, uid o, note w",
        "text_versions": "id o, sha256 o, original_sha256 o, retrieval_id o, pointer i, representation o, tool o, "
                         "tool_version o, chars o, pages o, created_at o, created_by w, uid o, "
                         # schema 16 (B-21): counts of the parser's messages by class and two flags; numbers only
                         # (a CHECK of the table holds that), never anything of standard error
                         "diag_syntax_errors o, diag_internal_errors o, diag_syntax_warnings o, diag_other o, "
                         "diag_complete o, possibly_incomplete o",
        "verifications": "id o, evidence o, method o, result o, detail w, at o, actor w, uid o",
    }.items()},
    "cases.sqlite3": {t: _table(s) for t, s in {
        "assignments": "case_name a, earlier_sha256 o, earlier_unit i, later_sha256 o, later_unit i, decision o, "
                       "decided_at o, decided_by w",
        "case_deletions": "id o, name a, deleted_at o, deleted_by w, last_claim o, last_link o, finished o",
        "cases": "name a, title w, question w, anchor w, min_tokens o, created_at o, created_by w",
        "member_removals": "id o, case_name a, member_id o, sha256 o, retrieval_id o, pointer i, role o, method o, "
                           "reason w, removed_at o, removed_by w",
        "members": "id o, case_name a, sha256 o, retrieval_id o, role o, label w, note w, link w, found_by w, status o, "
                   "added_at o, added_by w, pointer i",
        "releases": "id o, case_name a, created_at o, actor w, recipient w, purpose w, manifest_sha256 o, note w",
        "reviews": "id o, case_name a, member_id o, decision o, project w, note w, decided_at o, decided_by w",
        "searches": "id o, case_name a, at o, source o, query w, found o, taken o, note w, actor w",
        "sqlite_sequence": "name o, seq o",
    }.items()},
    "documents.sqlite3": {t: _table(s) for t, s in {
        # format 3 (K3a, F6): a run of Docling that was ended or refused; a code of a fixed set (a CHECK holds it
        # to lower-case letters and _) and one figure, never anything of the document or of the child
        "aborted": "sha256 o, retrieval_id o, engine o, code o, number o, aborted_at o",
        "captures": "sha256 o, retrieval_id o, provider o, record_kind o, record_id w",
        "chunks": "id o, chunk_id o, sha256 o, sequence o, text i, headings i, heading_path i, pages o, kinds o, "
                  "text_start o, text_end o, byte_start o, byte_end o",
        "chunks_fts": "text i, heading_path i, chunks_fts i, rank o",
        "chunks_fts_config": "k o, v o",
        "chunks_fts_data": "id o, block i",
        "chunks_fts_docsize": "id o, sz o",
        "chunks_fts_idx": "segid o, term i, pgno o",
        "documents": "sha256 o, content_type o, format o, engine o, engine_version o, status o, warnings i, byte_basis o, "
                     "pages o, configuration o, processing_digest o, chunk_count o, processed_at o, duration_seconds o",
        "embedding_model": "singleton o, model o, digest o, dimensions o, description o, created_at o",
        "embeddings": "chunk o, vector i",
        "partition": "singleton o, scope o",
    }.items()},
    "graph.sqlite3": {t: _table(s) for t, s in {
        "assertions": "assertion_id o, target_kind o, target_id o, source_sha256 o, locator o, quote i, quote_status o, "
                      "extractor o, support o, note w, asserted o",
        "entities": "entity_id o, schema o, identity_scheme o, identity_value i, scope_sha256 o",
        "partition": "singleton o, scope o",
        "relationships": "rel_id o, schema o, source_entity o, target_entity o, role_key o",
        "source_captures": "sha256 o, retrieval_id o, restrictions o",
        "sources": "sha256 o, retrieval_id o, provider o, record_kind o, record_id w, source_url w, retrieved_at o, "
                   "content_type o, restrictions o",
        "statements": "entity_id o, prop o, value i, assertion_id o",
    }.items()},
    "index.sqlite3": {t: _table(s) for t, s in {
        "objects": "sha256 o, byte_length o, first_stored_at o",
        "partition": "singleton o, scope o, created_at o, upgraded_from o",
        "retrievals": "retrieval_id o, sha256 o, provider o, record_kind o, record_id w, source_url w, final_url w, "
                      "retrieved_at o, stored_at o, content_type o, http_status o, restrictions o, metadata i, actor w, "
                      "purpose w, scope o",
        "scope_events": "event_id o, retrieval_id o, from_scope o, to_scope o, actor w, purpose w, basis w, at o",
    }.items()},
    "aussagenindex.sqlite3": {t: _table(s) for t, s in {
        "claims_fts": "text i, claims_fts i, rank o",
        "claims_fts_config": "k o, v o",
        "claims_fts_content": "id o, c0 i",
        "claims_fts_data": "id o, block i",
        "claims_fts_docsize": "id o, sz o",
        "claims_fts_idx": "segid o, term i, pgno o",
        "meta": "key o, value o",
    }.items()},
}

# Free text that is kept, with its reason; accepted by the owner at check point 1 of K2 (30.11.2026) under the
# condition that these limits are stated (README, "Identifiers are never erased"):
# - nothing confidential belongs into these identifiers; the system cannot keep it out;
# - no erasure of wording in them is promised: the recognition of deleted wording never matches a key
#   (tests/test_k2_content_contract.py::test_the_wording_recognition_never_matches_a_key);
# - a case name goes only with its case (and stays in case_deletions); a slug stays with its article or collection.
EXCEPTIONS: dict[tuple[str, str, str], str] = {
    ("wissen.sqlite3", "articles", "slug"): (
        "Kennung des Artikels, von der Bedienperson gewählt, nur aus [a-z0-9-] (articles._SLUG, höchstens 64 "
        "Zeichen); Schlüssel in Verweisen, Adressen der Redaktion und Exporten. Wortlaut einer Quelle kann darin "
        "nur ohne Leerzeichen und Satzzeichen stehen; die Erkennung gelöschten Wortlauts (quote_pattern) verlangt "
        "Leerraum zwischen Wörtern und trifft eine Kennung nie, eine Bereinigung wäre also wirkungslos. Ein "
        "vertraulicher Inhalt der Kennung selbst (z. B. Name eines Vorhabens) ist Sache der Bedienperson, nicht "
        "Wortlaut eines gelöschten Originals."),
    ("wissen.sqlite3", "collections", "slug"): "wie articles.slug (collections._SLUG aus articles)",
    ("wissen.sqlite3", "claims", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("wissen.sqlite3", "erasures", "expected"): (
        "Der Wert, den die Zelle eines Bereinigungsvermerks werden muss (ADR-080 §6.1): bereits bereinigt, also ohne "
        "den gelöschten Wortlaut. Er steht nur, solange der Vermerk offen ist, also innerhalb der Transaktion der "
        "Bereinigung; beim Übergang zu 'applied' wird er geleert (CHECK und Trigger, knowledge/erasure.py). Nach "
        "jeder abgeschlossenen Löschung steht er in keiner Zeile. Bei Zellen mit Prüfsumme bleibt die Prüfsumme "
        "als 'after' (sie war schon gespeichert)."),
    ("cases.sqlite3", "cases", "name"): (
        "Name des Falls, von der Bedienperson gewählt, nur aus [a-z0-9-] (cases.store._NAME, höchstens 64 "
        "Zeichen); Schlüssel aller Falltabellen (ON DELETE CASCADE), der Inkarnationsprüfung (case_deletions) "
        "und der Gegenstände von Ausgaben (CaseSubject.reference). Wie bei Kennungen trifft die Erkennung "
        "gelöschten Wortlauts ihn nie. Ein Umbenennen bräche Inkarnationsprüfung und Verweise. Löscht die "
        "Bedienperson den Fall, gehen alle Zeilen des Falls; der Name bleibt nur in case_deletions."),
    ("cases.sqlite3", "assignments", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("cases.sqlite3", "case_deletions", "name"): "Name eines gelöschten Falls für die Inkarnationsprüfung (wie cases.name)",
    ("cases.sqlite3", "member_removals", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("cases.sqlite3", "members", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("cases.sqlite3", "releases", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("cases.sqlite3", "reviews", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
    ("cases.sqlite3", "searches", "case_name"): "Verweis auf cases.name (dieselbe Begründung)",
}

# Kinds of file, as patterns relative to the store root: ``*`` within one path element, ``**`` any number of
# elements, ``<id>`` 32 hex characters, ``<sha>`` 64 hex characters. ``AREA`` patterns hold for the public area
# (the store root itself) and for every workspace (``workspaces/<id>/``). The first pattern that matches decides.
STORE_FILES: tuple[tuple[str, str, str], ...] = (
    # written by macOS Finder into every folder it shows: the names of the entries of that folder (in a store:
    # digests, identifiers and the names above), no content of an original
    ("**/.DS_Store", NONE, "Finder-Metadaten (macOS): Namen der Einträge des Ordners"),
    (".DS_Store", NONE, "Finder-Metadaten (macOS): Namen der Einträge des Ordners"),
    # lock files: opened for flock only, never written to
    (".deletion.lock", NONE, "Sperrdatei: Löschsperre (data/scope.py)"),
    ("ausgaben/.ziel-*.lock", NONE, "Sperrdatei: Ziel-Sperren (data/output.py)"),
    ("ausgaben/<id>.lock", NONE, "Sperrdatei einer Ablage (data/output.py)"),
    ("ausgaben/.<id>.lock.neu", NONE, "Sperrdatei einer Ablage beim Anlegen (data/output.py)"),
    ("research_releases/.releases.lock", NONE, "Sperrdatei der Recherchefreigaben (data/releases.py)"),
    ("workspaces/<id>/.workspace.lock", NONE, "Sperrdatei des Manifests (data/scope.py)"),
    # random values without content
    ("deletion_identifier/kennung", NONE, "Löschkennung (E-3): 128 Bit Zufall"),
    ("deletion_identifier/.kennung.<id>.neu", NONE, "Löschkennung beim Schreiben (data/scope.py)"),
    ("ausgaben/<id>.epoche", NONE, "Identität der Löschkennung (E-3)"),
    ("ausgaben/.<id>.epoche.<id>.neu", NONE, "Identität der Löschkennung beim Schreiben (data/output.py)"),
    # files with content, and their intermediate states with the same content
    ("deletions/<id>.json", WORDING, "Löschjournal: Kennungen, SHA-256, Zeit, Bedienperson (E-4)"),
    ("deletions/.<id>.*.tmp", WORDING, "Löschjournal beim Schreiben (acquisition/deletion.py: _record)"),
    ("ausgaben/<id>.ziel", WORDING, "Ort eines unterbrochenen Kopierens: absoluter Pfad, von der Bedienperson gewählt"),
    ("ausgaben/.<id>.ziel.<id>.neu", WORDING, "Ort eines unterbrochenen Kopierens beim Schreiben (data/output.py)"),
    ("ausgaben/<id>/**", CONTENT, "Inhalt einer Ausgabe"),
    ("research_releases/<id>.json", WORDING, "Recherchefreigabe: Empfänger, Zweck, Bedienperson"),
    ("research_releases/.<id>.json.<id>.tmp", WORDING, "Recherchefreigabe beim Schreiben (data/releases.py)"),
    ("workspaces/<id>/workspace.json", WORDING, "Bereichsmanifest: Name, Zweck, Stufe, lokale Laufzeiten"),
    ("workspaces/<id>/.workspace.json.<id>.tmp", WORDING, "Bereichsmanifest beim Schreiben (data/scope.py)"),
)
AREA_FILES: tuple[tuple[str, str, str], ...] = (
    ("index.sqlite3", NONE, "Index der Originale: eingeordnet in COLUMNS"),
    ("documents.sqlite3", NONE, "Dokumentindex: eingeordnet in COLUMNS"),
    (".docling.lock", NONE, "Sperrdatei: ein Docling-Lauf je Speicher (documents/docling_run.py)"),
    ("wissen.sqlite3", NONE, "Wissensspeicher: eingeordnet in COLUMNS"),
    ("cases.sqlite3", NONE, "Falldatenbank: eingeordnet in COLUMNS"),
    ("graph.sqlite3", NONE, "Entitätsspeicher: eingeordnet in COLUMNS"),
    ("aussagenindex.sqlite3", NONE, "Aussagenindex: eingeordnet in COLUMNS"),
    ("*.sqlite3-journal", CONTENT, "Rücksetzjournal während einer Transaktion"),
    ("objects/*/*/<sha>", CONTENT, "Originale"),
    ("objects/*/*/.tmp-<id>", CONTENT, "Original beim Schreiben (data/original_store.py)"),
    ("wissen/texte/<sha>.txt", CONTENT, "Textfassungen"),
    ("wissen/texte/.tmp-<id>", CONTENT, "Textfassung beim Schreiben (knowledge/store.py: _write_text)"),
    ("analyses/*.json", CONTENT, "Analyseergebnisse"),
    ("analyses/.*.json.<id>.tmp", CONTENT, "Analyse beim Schreiben (bis 11.12.2026: ai/cli.py; Altbestand)"),
    ("reports/*/report.json", CONTENT, "gespeicherter Bericht"),
    ("reports/*/.report.json.*.tmp", CONTENT, "Bericht beim Schreiben (reports/store.py)"),
    ("reports/**", CONTENT, "weitere Dateien eines gespeicherten Berichts"),
    ("modell-laeufe/<id>.json", WORDING, "Laufnachweis: Kern v2 ohne Freitext (E-1); Kern v1 mit Freitext"),
    ("modell-laeufe/<id>.texte.json", WORDING, "Texte eines Laufnachweises v2 mit ihren Zufallswerten (E-1)"),
    ("modell-laeufe/<id>.texte.*.neu", WORDING, "Texte eines Laufnachweises während ihrer Bereinigung (E-2)"),
    ("modell-laeufe/<id>.v1-bereinigt-*", WORDING, "bereinigter Kern v1 während seiner Bereinigung (E-2)"),
    ("modell-laeufe/<id>.*.unfertig", WORDING, "Laufnachweis beim Schreiben (zweiter Name desselben Inhalts)"),
    ("modell-laeufe/<id>.verwendet", WORDING, "Verwendungsmarker; vor K2 mit Bedienperson (E-4)"),
    ("modell-laeufe/<id>.geloescht", WORDING, "Vermerk: Lauf über ein gelöschtes Original, kein Nachweis mehr (D3); "
                                              "hält nur die Lauf-ID, eingeordnet wie der Verwendungsmarker"),
    ("modell-laeufe/.<id>.verwendet.*.neu", WORDING, "Verwendungsmarker beim Neuschreiben ohne Bedienperson (K2)"),
)

# Every name under which the package writes an intermediate state, and what it holds; a test compares this list
# with the source (tests/test_k2_content_contract.py), so a new kind of intermediate file needs a line here.
INTERMEDIATE_FILES: dict[str, str] = {
    "acquisition/deletion.py": "deletions/.<retrieval_id>.<pid>.tmp: the journal entry (WORDING)",
    "data/releases.py": "research_releases/.<name>.<hex>.tmp: the release (WORDING)",
    "data/scope.py": "workspaces/<id>/.workspace.json.<hex>.tmp: the manifest (WORDING); "
                     "deletion_identifier/.kennung.<hex>.neu: a random identifier (NONE)",
    "data/original_store.py": "objects/../.tmp-<hex>: the original (CONTENT)",
    "knowledge/store.py": "wissen/texte/.tmp-<hex>: the text version (CONTENT)",
    "reports/store.py": "reports/<run>/.report.json.<pid>.tmp: the report (CONTENT)",
    "data/protection.py": "modell-laeufe/<run>.<hex>.unfertig: the proof under its own name (WORDING)",
    "data/output.py": "ausgaben/.<uid>.lock.neu: an empty lock file (NONE); ausgaben/<uid>/geprueft: content (CONTENT); "
                      "ausgaben/.<uid>.epoche.<hex>.neu (NONE) and .<uid>.ziel.<hex>.neu (WORDING): records being written",
    "knowledge/erasure.py": "modell-laeufe/<run>.texte.<order>.neu: erased texts (WORDING); "
                            "modell-laeufe/.<run>.verwendet.<hex>.neu: a mark of use without a note (WORDING)",
    "knowledge/lesung_ablage.py": "beside the store, not in it: rechercheauftraege/<workspace>/<order>/.<name>.<hex>.tmp: an "
                                  "order, how far it is, a result, or a short question with its answer: places and the words of "
                                  "the session or the model, no quote (WORDING); einordnung/<workspace, themen, dossiers, buecher/<workspace>, planung, planung/termine or planung/auswahl>/.<name>.<hex>.tmp: "
                                  "the series and the topic a person chose for an article, "
                                  "the name of a topic, what a dossier is called, the outline of a book without a text, a date or a chosen bill with "
                                  "its note, or the public list of bills (WORDING)",
}


def unclassified_files(root) -> list[str]:
    """Every file under the store root that no pattern classifies (paths relative to the root). A deletion reports
    them as not checked and is not complete while one exists (L22); ``originals verify`` lists them."""
    from pathlib import Path
    root = Path(root)
    found = []
    for path in sorted(root.rglob("*")):
        if path.is_file() or path.is_symlink():
            relative = str(path.relative_to(root))
            if classify_file(relative) is None:
                found.append(relative)
    return found


def classify_column(database: str, table: str, column: str) -> str | None:
    return COLUMNS.get(database, {}).get(table, {}).get(column)


def wording_columns(database: str) -> set[tuple[str, str]]:
    return {(t, c) for t, cols in COLUMNS.get(database, {}).items() for c, cls in cols.items() if cls == WORDING}


def _matches(pattern: str, path: str) -> bool:
    import re
    parts = []
    for element in pattern.split("/"):
        if element == "**":
            parts.append(r".+")
            continue
        piece = re.escape(element).replace("<id>", "[0-9a-f]{32}").replace("<sha>", "[0-9a-f]{64}")
        parts.append(piece.replace(r"\*", "[^/]*"))
    return re.fullmatch("/".join(parts), path) is not None


def classify_file(relative: str) -> tuple[str, str] | None:
    """(classification, note) of a file by its path relative to the store root, or None if no pattern matches."""
    for pattern, cls, note in STORE_FILES:
        if _matches(pattern, relative):
            return cls, note
    for prefix in ("", "workspaces/<id>/"):
        for pattern, cls, note in AREA_FILES:
            if _matches(prefix + pattern, relative):
                return cls, note
    return None

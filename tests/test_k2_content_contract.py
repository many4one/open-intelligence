"""K2 (ADR-080 section 4, amendments E-2 and E-4): the content contract against the stores as they are.

Every column of every database a store creates and every file of a filled store must have exactly one
classification in ``data/content_contract.py``. The tests read the schemas from the stores themselves (the stores
create them) and walk a store that went through the ways that leave files behind, so a new column or a new kind of
file without a classification fails here.

Which wording columns the deletion actually erases is demanded too. On the starting point of K2 (``3d3cc43``) the
knowledge store's ``WORDING`` misses 61 of the columns the contract classifies as wording (the seven of audit
finding B-03, the operator's name in 31 columns under E-4, and 23 more free texts); the other stores erase no free
text but the removal reasons of cases. ``xfail(strict=True)`` records that while K2 is built; the mark goes with
the commit that closes the gap."""

import os
from pathlib import Path
import sqlite3

import pytest

from open_intelligence import cli_common
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases.store import CaseStore
from open_intelligence.core.foundation import Operation
from open_intelligence.data import content_contract as contract
from open_intelligence.data import output
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.graph.store import EntityStore
from open_intelligence.knowledge.store import WORDING, KnowledgeStore
from model_runs import proven

ACTOR = "tester"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
not_yet = pytest.mark.xfail(strict=True, reason="K2: the deletion does not erase every wording column yet")


def every_store(root: Path):
    """A workspace in which every store has created its schema; returns its context."""
    WorkspaceRegistry(root).create("w", actor=ACTOR, purpose="Inhaltsvertrag", protection="standard")
    ctx = cli_common.context(str(root), "w")
    with KnowledgeStore(ctx, AUTH)._transaction():
        pass
    with CaseStore(ctx)._db(create=True):
        pass
    with EntityStore(ctx.graph_path, scope=ctx.scope)._db():
        pass
    with ctx.document_index()._db(create=True):
        pass
    with ctx.originals()._db(create=True):
        pass
    with ctx.claim_index()._db(write=True):
        pass
    return ctx


def schema_of(path: Path) -> dict[str, list[str]]:
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: [r[1] for r in db.execute(f"PRAGMA table_xinfo('{t}')")] for t in tables}


def unclassified(databases: dict[str, Path]) -> list[str]:
    """Every column of these databases without exactly one classification, and every contract entry that names
    a column the database does not have."""
    problems = []
    for name, path in databases.items():
        schema = schema_of(path)
        listed = contract.COLUMNS.get(name, {})
        for table, columns in schema.items():
            for column in columns:
                if contract.classify_column(name, table, column) is None:
                    problems.append(f"{name}: {table}.{column} has no classification")
        for table, columns in listed.items():
            for column in columns:
                if column not in schema.get(table, []):
                    problems.append(f"{name}: {table}.{column} is classified but does not exist")
    return problems


def databases_of(ctx) -> dict[str, Path]:
    found = {p.name: p for p in ctx.directory.glob("*.sqlite3")}
    assert set(found) == set(contract.COLUMNS), f"stores in a workspace: {sorted(found)}"
    return found


def test_every_column_of_every_store_has_exactly_one_classification(tmp_path):
    ctx = every_store(tmp_path / "store")
    assert unclassified(databases_of(ctx)) == []


def test_a_new_column_without_classification_fails_the_contract(tmp_path):
    ctx = every_store(tmp_path / "store")
    databases = databases_of(ctx)
    with sqlite3.connect(databases["wissen.sqlite3"]) as db:
        db.execute("ALTER TABLE claims ADD COLUMN neue_spalte TEXT")
    with sqlite3.connect(databases["documents.sqlite3"]) as db:
        db.execute("ALTER TABLE embeddings ADD COLUMN zweiter_vektor BLOB")
    assert sorted(unclassified(databases)) == [
        "documents.sqlite3: embeddings.zweiter_vektor has no classification",
        "wissen.sqlite3: claims.neue_spalte has no classification"]


def test_every_exception_is_given_a_reason_and_every_reason_names_an_exception():
    marked = {(db, t, c) for db, tables in contract.COLUMNS.items() for t, cols in tables.items()
              for c, cls in cols.items() if cls == contract.EXCEPTION}
    assert marked == set(contract.EXCEPTIONS)
    assert all(reason.strip() for reason in contract.EXCEPTIONS.values())


def filled_store(root: Path):
    """A store that went through the ways that leave files: an original, its text version and a verbatim claim,
    a case, an entity store, a staging of an output that ended without cleaning up, the proof of a model run and
    a deletion that stopped halfway."""
    from open_intelligence.acquisition.deletion import delete_original
    ctx = every_store(root)
    made = import_original(ctx, AUTH, content=b"Stellungnahme. Der Verband fordert einen Kostendeckel. Ende.",
                           name="quelle.txt", public_url="https://www.bundestag.de/quelle").retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    knowledge.add_verbatim_claim(sha256=made.sha256, quote="Der Verband fordert einen Kostendeckel", actor=ACTOR)
    CaseStore(ctx).create("f", title="Fall", actor=ACTOR)
    proven(ctx, AUTH, {"provider": "local", "model": "m"}, [made.sha256])
    stage = output.Staging(ctx)                       # an output whose process ended: staging and lock stay
    (stage.path / "index.html").write_text("Seite")
    import fcntl
    fcntl.flock(stage._lock, fcntl.LOCK_UN)
    os.close(stage._lock)
    stage._lock = None
    other = import_original(ctx, AUTH, content=b"Zweites Dokument zum Loeschen.", name="zwei.txt",
                            public_url="https://www.bundestag.de/zwei").retrieval
    original = KnowledgeStore._text_users

    def stop(self, sha, except_id):                   # the deletion stops after the block is committed
        KnowledgeStore._text_users = original
        raise KeyboardInterrupt
    KnowledgeStore._text_users = stop
    try:
        with pytest.raises(KeyboardInterrupt):
            knowledge.add_verbatim_claim(sha256=other.sha256, quote="Zweites Dokument zum Loeschen", actor=ACTOR)
            delete_original(ctx, AUTH, other.retrieval_id, actor=ACTOR)
    finally:
        KnowledgeStore._text_users = original
    return ctx


def test_every_file_of_a_filled_store_has_a_classification(tmp_path):
    root = tmp_path / "store"
    filled_store(root)
    files = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    kinds = {contract.classify_file(f)[1] for f in files if contract.classify_file(f)}
    assert [f for f in files if contract.classify_file(f) is None] == []
    for expected in ("Originale", "Textfassungen", "Inhalt einer Ausgabe", "Sperrdatei einer Ablage (data/output.py)",
                     "Laufnachweis: Kern v2 ohne Freitext (E-1); Kern v1 mit Freitext",
                     "Texte eines Laufnachweises v2 mit ihren Zufallswerten (E-1)",
                     "Löschjournal: Kennungen, SHA-256, Zeit, Bedienperson (E-4)"):
        assert expected in kinds, f"the filled store has no file of the kind {expected!r}"


def test_a_file_of_an_unknown_kind_has_no_classification(tmp_path):
    ctx = every_store(tmp_path / "store")
    for place in (ctx.root / "fremd.bin", ctx.directory / "wissen" / "notiz.txt", ctx.root / "ausgaben" / "x.tmp"):
        assert contract.classify_file(str(place.relative_to(ctx.root))) is None


def test_the_knowledge_store_erases_every_column_the_contract_classifies_as_wording():
    assert sorted(contract.wording_columns("wissen.sqlite3") - set(WORDING)) == []


def test_every_other_store_erases_every_column_the_contract_classifies_as_wording():
    """Before work package 3 only ``member_removals.reason`` (``forget_removal_reasons``) was erased; now the erasure
    of a deletion erases every wording column of every other database of the scope (``ERASED_ELSEWHERE``), shown
    on a filled store by ``test_l5_wording_planted_in_the_other_databases_of_the_scope_is_erased``."""
    from open_intelligence.knowledge import erasure
    erased = {("cases.sqlite3", "member_removals", "reason")} | {
        (db, t, c) for db, columns in erasure.ERASED_ELSEWHERE.items() for t, c in columns}
    wanted = {(db, t, c) for db in contract.COLUMNS if db != "wissen.sqlite3"
              for t, c in contract.wording_columns(db)}
    assert sorted(wanted - erased) == []


# -- the exceptions and the columns without content, checked against what can technically stand in them -------

def test_the_wording_recognition_never_matches_a_key():
    """The exceptions (slugs of articles and collections, names of cases) hold only ``[a-z0-9-]``. The recognition
    of deleted wording (``source_text.quote_pattern``, as ``_erase_wording`` uses it) needs white space between the
    words, so a key never matches, however it was chosen; erasing keys would do nothing."""
    import re
    from open_intelligence.cases.store import _NAME
    from open_intelligence.documents import source_text
    from open_intelligence.knowledge.articles import _SLUG
    wording = "Der Verband fordert einen Kostendeckel von zwölf Promille"
    pattern = re.compile(source_text.quote_pattern(wording).pattern, re.IGNORECASE)
    for key in ("der-verband-fordert-einen-kostendeckel-von-zwoelf-promille",
                "der-verband-fordert-einen-kostendeckel-von-zw-lf-promille", "derverbandfordert"):
        assert _NAME.fullmatch(key) and _SLUG.fullmatch(key)
        assert not pattern.search(key)
    for refused in (wording, wording.lower(), "der verband fordert"):
        assert not _NAME.fullmatch(refused) and not _SLUG.fullmatch(refused)


CANARY = "Kanariensatz vertraulicher Wortlaut zwölf"


def _normal(text: str) -> str:
    from urllib.parse import unquote
    return " ".join(unquote(str(text)).lower().replace("-", " ").replace("_", " ").replace("+", " ").split())


def test_no_input_of_the_operator_reaches_a_column_classified_without_content(tmp_path):
    """A sentence typed by the operator into every input the domain modules take here (file name and address of
    an import, claim, quote, assessment note, relationship note, article title, body, purpose and notes of an
    approval, case title, question, anchor, member label, note and link, search query and note, the operator's
    name) never stands in a column the contract classifies as without content. This covers the inputs listed;
    every other column without content is set by the code alone (see the report of check point 1)."""
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.cases.store import FoundBy
    root = tmp_path / "store"
    ctx = every_store(root)
    actor = f"Bedienperson {CANARY}"
    made = import_original(ctx, AUTH, content=f"Stellungnahme. {CANARY} steht im Original. Ende.".encode(),
                           name=f"{CANARY}.txt", public_url=f"https://www.bundestag.de/{CANARY.replace(' ', '-')}"
                           ).retrieval
    knowledge = KnowledgeStore(ctx, AUTH)
    claim = knowledge.add_verbatim_claim(sha256=made.sha256, quote=f"{CANARY} steht im Original", actor=actor)["claim"]
    knowledge.assess(claim, decision="confirmed", note=f"Notiz {CANARY}", actor=actor,
                     state=2)
    cases = CaseStore(ctx)
    cases.create("fall", title=f"Titel {CANARY}", question=f"Frage {CANARY}", anchor=f"Anker {CANARY}", actor=actor)
    cases.add("fall", made.sha256, role="source", label=f"Label {CANARY}", note=f"Notiz {CANARY}",
              link=f"https://example.test/{CANARY.replace(' ', '%20')}", authority=AUTH, actor=actor,
              found_by=FoundBy.of("manual"))
    cases.record_search("fall", source="dip", query=f"Suche {CANARY}", found=1, taken=1, actor=actor,
                        note=f"Notiz {CANARY}")
    articles = Articles(knowledge)
    articles.create("bericht", title=f"Titel {CANARY}", actor=actor)
    articles.save("bericht", f"# Titel {CANARY}\n\nEine Einordnung {CANARY}. {{: .einordnung}}\n", actor=actor)
    needle = _normal(CANARY)
    found = []
    for name, path in databases_of(ctx).items():
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            for table, columns in contract.COLUMNS[name].items():
                for column, cls in columns.items():
                    if cls != contract.NONE or table.endswith(("_fts", "_data", "_idx", "_docsize", "_config")):
                        continue
                    try:
                        values = [r[0] for r in db.execute(f'SELECT "{column}" FROM "{table}"')]
                    except sqlite3.OperationalError:
                        continue
                    if any(needle in _normal(v) for v in values if isinstance(v, str)):
                        found.append(f"{name}: {table}.{column}")
    assert found == []
    planted = sum(needle in _normal(p.read_bytes().decode("utf-8", "replace"))
                  for p in ctx.directory.glob("*.sqlite3"))
    assert planted >= 3, "the canary did not reach the stores; the test would prove nothing"


# -- intermediate files and lock files (review of check point 1, R3) ------------------------------------------

H32, H64 = "a" * 32, "b" * 64
WS = f"workspaces/{H32}/"


@pytest.mark.parametrize("path,expected", [
    # lock files: no content
    (".deletion.lock", contract.NONE), ("ausgaben/.ziel-07.lock", contract.NONE), (f"ausgaben/{H32}.lock", contract.NONE),
    (f"ausgaben/.{H32}.lock.neu", contract.NONE), ("research_releases/.releases.lock", contract.NONE),
    (f"{WS}.workspace.lock", contract.NONE),
    # intermediate states hold what the finished file holds
    (f"deletions/.{H32}.4711.tmp", contract.WORDING), (f"research_releases/.{H32}.json.{H32}.tmp", contract.WORDING),
    (f"{WS}.workspace.json.{H32}.tmp", contract.WORDING), (f"{WS}modell-laeufe/{H32}.0123456789abcdef.unfertig", contract.WORDING),
    (f"objects/ab/cd/.tmp-{H32}", contract.CONTENT), (f"{WS}objects/ab/cd/.tmp-{H32}", contract.CONTENT),
    (f"{WS}wissen/texte/.tmp-{H32}", contract.CONTENT), (f"{WS}analyses/.{H32}.json.{H32}.tmp", contract.CONTENT),
    (f"{WS}reports/20261130T120000Z-frage/.report.json.4711.tmp", contract.CONTENT),
    # the finished files
    (f"deletions/{H32}.json", contract.WORDING), (f"research_releases/{H32}.json", contract.WORDING),
    (f"{WS}workspace.json", contract.WORDING), (f"objects/ab/cd/{H64}", contract.CONTENT),
])
def test_lock_files_and_intermediate_states_are_classified_apart(path, expected):
    assert contract.classify_file(path)[0] == expected, path


def test_every_file_classified_without_content_is_a_lock_file_or_a_random_value():
    allowed = ("Sperrdatei", "Löschkennung", "Identität der Löschkennung", "eingeordnet in COLUMNS",
               "Finder-Metadaten")
    for pattern, cls, note in contract.STORE_FILES + contract.AREA_FILES:
        if cls == contract.NONE:
            assert note.startswith(allowed) or "eingeordnet in COLUMNS" in note, (pattern, note)


def test_every_way_the_package_writes_an_intermediate_file_is_listed():
    """A file written under a temporary name holds what the finished file holds. Every module that names such a
    file (``.tmp``, ``.tmp-``, ``.unfertig``, ``.neu``) must be listed in ``INTERMEDIATE_FILES``."""
    import re
    package = Path(__file__).resolve().parents[1] / "src" / "open_intelligence"
    naming = re.compile(r"""f?["'][^"'\n]*(\.tmp["'{]|\.tmp-|\.unfertig|\.neu["'])""")
    found = {str(p.relative_to(package)) for p in package.rglob("*.py")
             if naming.search(p.read_text(encoding="utf-8")) and p.name != "content_contract.py"}
    assert found == set(contract.INTERMEDIATE_FILES), sorted(found ^ set(contract.INTERMEDIATE_FILES))


# -- L5: wording planted in every wording column of the knowledge database is erased ---------------------------

def test_l5_wording_planted_in_every_wording_column_and_json_key_is_erased_by_the_deletion(tmp_path):
    """The deleted sentence planted (with the operator's rights, the store's triggers lifted and made again by its
    repeatable migration step) into every wording column of every row of a filled knowledge database: into a
    text, into a string and a key of a JSON object, appended to a JSON list. Deleting the original erases all of
    it: the sentence stands nowhere in the database file afterwards, in UTF-8 or JSON-escaped."""
    import importlib.util
    import json
    from open_intelligence.acquisition.deletion import delete_original
    from open_intelligence.knowledge import erasure
    spec = importlib.util.spec_from_file_location("audit_reproduce",
                                                  Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
    rep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rep)
    measure, build = rep.tiny_store(tmp_path)
    library = measure.LIBRARY
    wording = measure.quote(library, 0, 0)
    ctx = cli_common.context(str(build.root), library)
    path = ctx.directory / "wissen.sqlite3"
    planted, empty = [], []
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA secure_delete=ON")        # as every connection of the store (ADR-080 section 5)
        for table in (*erasure.PROTECTED, *erasure.GUARDED):
            db.execute(f"DROP TRIGGER IF EXISTS {table}_fixed")
        for table, column in sorted(contract.wording_columns("wissen.sqlite3")):
            rows = db.execute(f"SELECT rowid, {column} FROM {table}").fetchall()
            if not rows:
                empty.append(f"{table}.{column}")
                continue
            for rowid, value in rows:
                try:
                    record = json.loads(value) if isinstance(value, str) and value[:1] in "[{" else None
                except ValueError:
                    record = None
                if isinstance(record, dict):
                    record[f"Schlüssel {wording}"] = f"Wert {wording}"
                    new = json.dumps(record, ensure_ascii=True)     # escaped, as some writers store it
                elif isinstance(record, list) and record and isinstance(record[0], dict):   # a list of objects
                    record[0][f"Schlüssel {wording}"] = f"Wert {wording}"
                    new = json.dumps(record, ensure_ascii=False)
                elif isinstance(record, list):
                    new = json.dumps(record + [f"Eintrag {wording}"], ensure_ascii=False)
                else:
                    new = f"{value or ''} {wording}"
                db.execute(f"UPDATE {table} SET {column} = ? WHERE rowid = ?", (new, rowid))
            planted.append(f"{table}.{column}")
        erasure.install(db)
    assert len(planted) >= 40, (planted, empty)
    retrieval = ctx.originals().list(authority=AUTH, sha256=measure.sha_of(library, 0))[0]
    result = delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR)
    assert result.complete, [s.errors for s in result.scopes]
    escaped = json.dumps(wording, ensure_ascii=True)[1:-1]
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        left = [f"{t}.{c}" for t, c in sorted(contract.wording_columns("wissen.sqlite3"))
                if db.execute(f"SELECT count(*) FROM {t} WHERE instr(lower({c}), lower(?)) OR instr({c}, ?)",
                              (wording, escaped)).fetchone()[0]]
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        anywhere = [f"{t}.{c}" for t in tables for c in [r[1] for r in db.execute(f"PRAGMA table_info('{t}')")]
                    if db.execute(f"SELECT count(*) FROM {t} WHERE instr(CAST({c} AS TEXT), ?)",
                                  (wording,)).fetchone()[0]]
    assert left == [] and anywhere == []
    data = path.read_bytes()
    assert wording.encode() not in data and escaped.encode() not in data
    assert KnowledgeStore(ctx, AUTH).verify_store()["problems"] == []


def test_l5_wording_planted_in_the_other_databases_of_the_scope_is_erased(tmp_path):
    """The deleted sentence planted into every wording column of every row of the scope's case database, document
    index, entity store and index of originals: deleting the original erases it there too."""
    import importlib.util
    from open_intelligence.acquisition.deletion import delete_original
    from open_intelligence.cases.store import FoundBy
    from open_intelligence.knowledge import erasure
    spec = importlib.util.spec_from_file_location("audit_reproduce",
                                                  Path(__file__).resolve().parents[1] / "scripts/audit/reproduce.py")
    rep = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rep)
    measure, build = rep.tiny_store(tmp_path)
    library = measure.LIBRARY
    wording = measure.quote(library, 0, 0)
    ctx = cli_common.context(str(build.root), library)
    sha = measure.sha_of(library, 0)
    other = next(r for r in ctx.originals().list(authority=AUTH) if r.sha256 != sha)
    cases = CaseStore(ctx)                       # a case with every free text, around another original
    cases.create("fall", title="Fall", question="Frage", anchor="Anker", actor=ACTOR)
    cases.add("fall", other.sha256, role="source", label="Label", note="Notiz", link="https://example.test/x",
              authority=AUTH, actor=ACTOR, found_by=FoundBy.of("manual"))
    cases.record_search("fall", source="dip", query="Suche", found=1, taken=1, actor=ACTOR, note="Notiz")
    with EntityStore(ctx.graph_path, scope=ctx.scope)._db():
        pass
    paths = {"cases.sqlite3": ctx.directory / "cases.sqlite3", "documents.sqlite3": ctx.document_index().path,
             "graph.sqlite3": ctx.graph_path, "index.sqlite3": ctx.originals().index}
    planted, empty = [], []
    for name, path in paths.items():
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA secure_delete=ON")
            for table, column in sorted(erasure.ERASED_ELSEWHERE[name]):
                count = db.execute(f"UPDATE {table} SET {column} = {column} || ' ' || ?", (wording,)).rowcount
                (planted if count else empty).append(f"{name}:{table}.{column}")
    assert len(planted) >= 15, (planted, empty)
    retrieval = ctx.originals().list(authority=AUTH, sha256=sha)[0]
    result = delete_original(ctx, AUTH, retrieval.retrieval_id, actor=ACTOR)
    assert result.complete, [s.errors for s in result.scopes]
    for name, path in paths.items():
        assert wording.encode() not in path.read_bytes(), name

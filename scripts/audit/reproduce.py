"""Reproductions for the architecture and code audit after C2.3 (docs/audits/architecture-audit-after-c2-3.md).

Each scenario builds a throw-away store, goes through the same entry points an operator uses (command line or
the domain modules) and prints what it observed. Nothing here asserts: the output is the evidence quoted in the
report. No scenario touches the network; a model endpoint is replaced by a recorder that stops before anything
is sent. Where a process ending at a certain moment is simulated, the script raises ``KeyboardInterrupt`` at
that place, as the project's own tests do (tests/test_deletion.py).

    uv run python scripts/audit/reproduce.py                 # every scenario
    uv run python scripts/audit/reproduce.py --only wege-hinaus,loeschung-textdatei
    uv run python scripts/audit/reproduce.py --list

The scenarios and the finding of the report each one belongs to are listed in ``SCENARIOS`` at the end.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("OI_AUDIT_PLAIN", "1")  # measure.py: no statement counting here
sys.path.insert(0, str(Path(__file__).resolve().parent))

from open_intelligence import cli_common  # noqa: E402
from open_intelligence.acquisition import cli as acquisition_cli  # noqa: E402
from open_intelligence.acquisition.common import public_restrictions  # noqa: E402
from open_intelligence.acquisition.deletion import delete_original, pending  # noqa: E402
from open_intelligence.acquisition.imports import import_original  # noqa: E402
from open_intelligence.ai import cli as ai_cli  # noqa: E402
from open_intelligence.cases import cli as case_cli  # noqa: E402
from open_intelligence.cases.store import CaseStore  # noqa: E402
from open_intelligence.comparison import cli as comparison_cli  # noqa: E402
from open_intelligence.comparison import run as comparison  # noqa: E402
from open_intelligence.core.foundation import Operation  # noqa: E402
from open_intelligence.data.original_store import OriginalRecord, StoreError  # noqa: E402
from open_intelligence.data import protection  # noqa: E402
from open_intelligence.data.scope import WorkspaceRegistry  # noqa: E402
from open_intelligence.documents import source_text  # noqa: E402
from open_intelligence.knowledge.articles import Articles  # noqa: E402
from open_intelligence.knowledge.collections import Collections  # noqa: E402
from open_intelligence.knowledge.export import Exporter  # noqa: E402
from open_intelligence.knowledge.store import WORDING, KnowledgeError, KnowledgeStore  # noqa: E402

ACTOR = "jutta"
AUTH = cli_common.operator_authority(ACTOR, {Operation.READ, Operation.PROCESS, Operation.PERSIST,
                                             Operation.REFERENCE, Operation.DELETE})
SHARED = ("in der Praxis ergeben sich einzelne Fragen im Zusammenhang mit der Abwicklung von Aktiengeschäften "
          "die vor dem Ausschüttungstermin abgeschlossen aber erst danach erfüllt werden")
STATEMENT = ("Einleitender Absatz über den Verband und seine Mitglieder. " * 6 + "Wir schlagen vor: " + SHARED
             + ". " + "Schlussbemerkung zu anderen Themen der Aufsicht. " * 6)
LAW = "Begründung. " + SHARED.replace("ergeben", "haben") + ". Ende."


def say(text: str = "") -> None:
    print(text, flush=True)


def quiet(call, *args) -> tuple[int | str, str]:
    """(exit code, last line of what the command wrote to stderr) of a command-line entry point."""
    import contextlib
    import io
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = call(*args)
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else f"abgebrochen: {stop.code}"
    lines = [line for line in (err.getvalue() + out.getvalue()).strip().splitlines() if line.strip()]
    return code, (lines[-1][:230] if lines else "")


def put(ctx, content: str, name: str, provider: str):
    record = OriginalRecord(content.encode(), provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-17T10:00:00+00:00", "text/plain", 200, {})
    return ctx.originals().put(record, restrictions=public_restrictions(), authority=AUTH).retrieval


def order_file(work: Path, source_sha: str, target_sha: str) -> Path:
    path = work / "auftrag.json"
    path.write_text(json.dumps({
        "format": comparison.ORDER_FORMAT, "title": "Fall Nachstellung", "settings": {"min_tokens": 8},
        "sources": [{"label": "Verband: Stellungnahme", "sha256": source_sha, "date": "2026-01-10"}],
        "targets": [{"label": "Gesetzentwurf, BT-Drs. 21/1", "sha256": target_sha, "date": "2026-02-01"}]}))
    return path


def common(root: Path, workspace: str) -> list[str]:
    return ["--actor", ACTOR, "--store", str(root), "--workspace", workspace]


def files_of(folder: Path) -> list[str]:
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


# -- 1: ways out that did not ask the decision in data/protection (K1: authorize is require_level) ------------------------------------------------------

def ways_out(work: Path) -> None:
    root = work / "store"
    WorkspaceRegistry(root).create("ohne-stufe", actor=ACTOR, purpose="Nachstellung")  # no protection level
    ctx = cli_common.context(str(root), "ohne-stufe")
    say(f"Arbeitsbereich „ohne-stufe“, Schutzstufe laut Manifest: {ctx.protection!r}")
    try:
        protection.require_level(ctx, protection.Output.THIRD_PARTY)   # until K1: authorize(ctx, AUTH, Way.EXPORT)
        say("Ausgabe an Dritte (Entscheidung): erlaubt")
    except StoreError as refusal:
        say(f"Ausgabe an Dritte (Entscheidung): abgelehnt – {refusal}")
    letter, law = put(ctx, STATEMENT, "stellungnahme.txt", "lobbyregister"), put(ctx, LAW, "drucksache.txt", "dip")
    order = order_file(work, letter.sha256, law.sha256)
    say(f"case import: {quiet(case_cli.main, ['import', 'f', str(order), *common(root, 'ohne-stufe')])}")

    def package(name: str) -> None:
        out = work / name
        code, line = quiet(case_cli.main, ["package", "f", "--out", str(out), "--recipient", "Empfängerin",
                                           "--purpose", "Weitergabe", *common(root, "ohne-stufe")])
        originals = [f for f in files_of(out) if f.startswith("originale/")]
        say(f"case package: Exit {code}; {len(files_of(out))} Dateien, davon vollständige Originale: {originals}")
        if line:
            say(f"  letzte Zeile: {line}")
    package("paket")
    copy = work / "kopie.txt"
    code, line = quiet(acquisition_cli.main, ["originals", "export", letter.retrieval_id, "--output", str(copy),
                                              *common(root, "ohne-stufe")])
    say(f"originals export: Exit {code}; Datei geschrieben: {copy.exists()} "
        f"({copy.stat().st_size if copy.exists() else 0} Bytes)")
    pages = work / "vergleich"
    code, line = quiet(comparison_cli.main, [str(order), "--out", str(pages), *common(root, "ohne-stufe")])
    full = [f for f in files_of(pages) if STATEMENT[:60] in (pages / f).read_text(errors="ignore")]
    say(f"compare --out: Exit {code}; {len(files_of(pages))} Dateien; Seiten mit dem vollen Text der "
        f"Stellungnahme: {full}")

    manifest = ctx.directory / "workspace.json"
    data = json.loads(manifest.read_text())
    data["protection"] = "rein_lokal"  # a level this code does not know (ADR-075: planned)
    manifest.write_text(json.dumps(data))
    say(f"Manifest auf die unbekannte Stufe „rein_lokal“ gesetzt; Stufe laut Code: "
        f"{cli_common.context(str(root), 'ohne-stufe').protection!r}")
    package("paket-unbekannte-stufe")


# -- 2: an internal upload in the case package ------------------------------------------------------------------

def internal_upload(work: Path) -> None:
    root = work / "store"
    WorkspaceRegistry(root).create("intern", actor=ACTOR, purpose="Nachstellung", protection="standard")
    ctx = cli_common.context(str(root), "intern")
    memo = import_original(ctx, AUTH, content=STATEMENT.encode(), name="vermerk.txt").retrieval
    law = put(ctx, LAW, "drucksache.txt", "dip")
    say(f"Interner Upload ohne öffentliche Herkunft: Anbieter {memo.provider!r}, "
        f"public_url {memo.metadata.get('public_url')!r}")
    say(f"ctx.disclosure: {ctx.disclosure(memo.sha256, authority=AUTH)}")
    exporter = Exporter(Articles(KnowledgeStore(ctx, AUTH)))
    say(f"Wissensexport, Exporter._passable (Zugriff auf einen privaten Namen): {exporter._passable(memo.sha256)[0]}")
    order = order_file(work, memo.sha256, law.sha256)
    quiet(case_cli.main, ["import", "f", str(order), *common(root, "intern")])
    out = work / "paket"
    code, line = quiet(case_cli.main, ["package", "f", "--out", str(out), "--recipient", "Empfängerin",
                                       "--purpose", "Weitergabe", *common(root, "intern")])
    holding = [f for f in files_of(out) if f.endswith(".html") and SHARED[:50] in
               re.sub(r"<[^>]+>", "", (out / f).read_text(errors="ignore")).replace("\xad", "")]
    sources = re.sub(r"<[^>]+>", " ", (out / "quellen.html").read_text()) if (out / "quellen.html").exists() else ""
    say(f"case package: Exit {code}; Quellenliste nennt „Ausschnitte“: {'Ausschnitte' in sources}; "
        f"Seiten mit Wortlaut des internen Vermerks: {holding}")
    if line:
        say(f"  letzte Zeile: {line}")


# -- 3: a blocked original and a „trusted“ endpoint in analyze-original (frozen component) ----------------------------

class Sent(BaseException):
    """Raised by the recorder instead of sending: the request was complete and about to leave."""


def blocked_external(work: Path) -> None:
    root = work / "store"
    registry = WorkspaceRegistry(root)
    registry.create("offen", actor=ACTOR, purpose="Nachstellung", protection="standard")
    registry.create("streng", actor=ACTOR, purpose="Nachstellung", protection="keine_externe_ki")
    marker = "Vertrauliche Angabe 4711 zum Verfahren"
    text = f"Gutachten. {marker}. " + "Weiterer Text des Gutachtens. " * 30
    seen = {}

    def recorder(config):
        class Model:
            def __init__(self):
                self.config = config

            def complete(self, messages):
                seen["host"], seen["text"] = config.host, " ".join(m["content"] for m in messages)
                raise Sent
        return Model()
    factory, ai_cli.MODEL_FACTORY = ai_cli.MODEL_FACTORY, recorder

    def analyse(workspace: str, rid: str, *extra) -> str:
        seen.clear()
        try:
            code, line = quiet(ai_cli.main, [rid, "--max-chunks", "1", *extra, *common(root, workspace)])
        except Sent:
            return (f"Anfrage an {seen['host']} war fertig zum Senden; Wortlaut des Dokuments in der Anfrage: "
                    f"{marker in seen['text']}")
        return f"nicht gesendet (Exit {code}): {line}"
    try:
        os.environ.update({"OI_MODEL_BASE_URL": "https://models.example.net/v1", "OI_MODEL": "m",
                           "OI_MODEL_API_KEY": "nachstellung"})
        os.environ.pop("OI_TRUSTED_MODEL_ENDPOINTS", None)
        ctx = cli_common.context(str(root), "offen")
        made = import_original(ctx, AUTH, content=text.encode(), name="gutachten.txt",
                               public_url="https://example.org/gutachten.txt", allow_external=True).retrieval
        knowledge = KnowledgeStore(ctx, AUTH)
        knowledge.add_verbatim_claim(sha256=made.sha256, quote=marker, actor=ACTOR)
        say(f"a) Bereich „offen“ (standard), externe Verarbeitung beim Import erlaubt, ohne Sperre: "
            f"{analyse('offen', made.retrieval_id, '--allow-external')}")
        version = knowledge.text_versions_of(made.sha256)[0]["id"]
        knowledge.block("text_version", version, reason="privacy", actor=ACTOR)
        say(f"   Textfassung gesperrt (Grund privacy); Original in blocked_originals: "
            f"{made.sha256 in ctx.blocked_originals()}")
        say(f"   analyze-original --allow-external danach: {analyse('offen', made.retrieval_id, '--allow-external')}")

        strict = cli_common.context(str(root), "streng")
        inner = import_original(strict, AUTH, content=text.encode(), name="gutachten.txt").retrieval
        say(f"b) Bereich „streng“ (keine_externe_ki), interner Upload, Endpunkt nicht gelistet: "
            f"{analyse('streng', inner.retrieval_id, '--allow-external')}")
        os.environ.update({"OI_MODEL_BASE_URL": "https://gpu.example.net/v1",
                           "OI_TRUSTED_MODEL_ENDPOINTS": "https://gpu.example.net/v1"})
        say(f"   derselbe Aufruf, Endpunkt https://gpu.example.net/v1 in OI_TRUSTED_MODEL_ENDPOINTS: "
            f"{analyse('streng', inner.retrieval_id)}")
    finally:
        ai_cli.MODEL_FACTORY = factory
        for name in ("OI_MODEL_BASE_URL", "OI_MODEL", "OI_MODEL_API_KEY", "OI_TRUSTED_MODEL_ENDPOINTS"):
            os.environ.pop(name, None)


# -- 4: the text file of a deleted original after an interrupted deletion --------------------------------------------

def deletion_text_file(work: Path) -> None:
    marker = "Der Verband fordert einen Kostendeckel von zwölf Promille"

    def run(name: str, interrupt: bool) -> None:
        root = work / name
        WorkspaceRegistry(root).create("alpha", actor=ACTOR, purpose="Nachstellung", protection="standard")
        ctx = cli_common.context(str(root), "alpha")
        made = import_original(ctx, AUTH, content=f"Stellungnahme. {marker}. Ende.".encode(), name="quelle.txt",
                               public_url="https://www.bundestag.de/quelle").retrieval
        KnowledgeStore(ctx, AUTH).add_verbatim_claim(sha256=made.sha256, quote=marker, actor=ACTOR)
        text_file = ctx.directory / "wissen" / "texte" / f"{made.sha256}.txt"
        original = KnowledgeStore._text_users

        def stop(self, sha, except_id):  # between the commit of the block and the removal of the text file
            KnowledgeStore._text_users = original
            raise KeyboardInterrupt
        if interrupt:
            KnowledgeStore._text_users = stop
        try:
            delete_original(ctx, AUTH, made.retrieval_id, actor=ACTOR)
            ended = "durchgelaufen"
        except KeyboardInterrupt:
            ended = "Prozess endet nach dem COMMIT der Sperre, vor dem Entfernen der Textdatei"
        finally:
            KnowledgeStore._text_users = original
        say(f"{name}: originals delete: {ended}; offene Löschungen im Journal: {len(pending(root))}")
        code, line = quiet(acquisition_cli.main, ["originals", "purge-derived", "--confirm", *common(root, "alpha")])
        say(f"  purge-derived --confirm: Exit {code} ({line}); offene Löschungen danach: {len(pending(root))}")
        found = KnowledgeStore(cli_common.context(str(root), "alpha"), AUTH).prune(actor=ACTOR, apply=True)
        say(f"  knowledge prune --apply findet: {len(found)} Einträge")
        kept = text_file.exists() and marker in text_file.read_text()
        say(f"  Textdatei {text_file.relative_to(root)} vorhanden: {text_file.exists()}; enthält den Wortlaut: {kept}")
    run("ohne-unterbrechung", interrupt=False)
    run("mit-unterbrechung", interrupt=True)


# -- 5: wording of a deleted original in free texts outside WORDING --------------------------------------------------

def tiny_store(work: Path):
    import measure
    size = {"documents": 12, "claims": 25, "workspaces": 2, "articles": 2, "collections": 1, "parts": 2,
            "shares_per_source": 2, "article_exports": 1, "collection_exports": 1}
    build = measure.Build(work / "store", "klein", size)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        build.run(("workspaces", "documents", "claims", "shares", "articles", "collections", "exports"))
    return measure, build


def deletion_free_text(work: Path) -> None:
    measure, build = tiny_store(work)
    root, library = build.root, measure.LIBRARY
    wording, sha = measure.quote(library, 0, 0), measure.sha_of(library, 0)
    writer, reviewer = measure.articles_of(root, "jutta"), measure.articles_of(root, "anna")
    planted = []

    def plant(where: str, call) -> None:
        try:
            call()
            planted.append(where)
        except (KnowledgeError, StoreError) as refusal:
            say(f"  nicht gespeichert ({where}): {str(refusal)[:150]}")
    plant("Artikeltitel", lambda: writer.create("zitat-titel", title=wording, actor="jutta"))
    plant("Artikelfassung mit diesem Titel", lambda: writer.save(
        "zitat-titel", f"# {wording}\n\nEine Einordnung ohne Tatsachenbehauptung. {{: .einordnung}}\n", actor="jutta"))
    writer.create("zitat-zweck", title="Artikel mit Zweck", actor="jutta")
    writer.save("zitat-zweck", "# Artikel mit Zweck\n\nDie Quelle nennt eine Grenze [[A12]]. {: .quellenaussage}\n",
                actor="jutta")
    reviewer.review("zitat-zweck", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    reviewer.review("zitat-zweck", 2, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    writer.set_status("zitat-zweck", "in_review", actor="jutta")
    plant("Freigabezweck eines Artikels", lambda: reviewer.set_status("zitat-zweck", "approved", actor="anna",
                                                                       purpose=wording))
    exports = work / "exporte-freitext"
    plant("Exportzweck eines Artikels", lambda: Exporter(writer).export("zitat-zweck", exports / "a", purpose=wording,
                                                                        actor="jutta"))
    collections = Collections(writer)
    plant("Sammlungstitel", lambda: collections.create("zitat-sammlung", title=wording, kind="dossier", actor="jutta"))
    plant("Sammlungsfassung mit diesem Titel", lambda: collections.save(
        "zitat-sammlung", [(measure.slug(1), 1)], actor="jutta", title=wording))
    plant("Freigabevermerk einer Sammlung", lambda: collections.approve(
        "zitat-sammlung", purpose=measure.PURPOSE, note=f"geprüft, Kernsatz: {wording}", actor="anna"))
    plant("Rücknahmevermerk einer Sammlung", lambda: collections.withdraw(
        "zitat-sammlung", note=f"zurück wegen: {wording}", actor="anna"))
    say(f"Wortlaut aus dem Original eingetragen in: {', '.join(planted)}")

    ctx = cli_common.context(str(root), library)
    rid = ctx.originals().list(authority=AUTH, sha256=sha)[0].retrieval_id
    deletion = delete_original(ctx, AUTH, rid, actor=ACTOR)
    say(f"originals delete: vollständig laut Ergebnis: {getattr(deletion, 'complete', deletion)}; "
        f"offene Löschungen: {len(pending(root))}")
    listed = set(WORDING)
    needle = " ".join(wording.lower().split())
    with sqlite3.connect(f"file:{ctx.directory / 'wissen.sqlite3'}?mode=ro", uri=True) as db:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE "
                                           "'sqlite_%' ORDER BY name")]
        for table in tables:
            for column in [r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[2].upper() == "TEXT"]:
                rows = [r[0] for r in db.execute(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")]
                hits = sum(needle in " ".join(str(value).lower().split()) for value in rows)
                if hits:
                    say(f"  Wortlaut noch gespeichert: {table}.{column} ({hits} Zeilen; in WORDING: "
                        f"{(table, column) in listed})")
    say("  (keine weitere Zeile: in allen übrigen Textspalten steht der Wortlaut nicht mehr)")


# -- 6: quote and heading patterns with super-linear running time ----------------------------------------------------

def patterns(work: Path) -> None:
    say("Zitatprüfung, documents/source_text.quote_pattern: Zitat mit n Bindestrichen, im Text nicht enthalten")
    for n in (14, 18, 22, 26, 30, 34):
        text = "Titel\n" + "-" * n + "\nEnde des Abschnitts.\n"
        quote = "-" * n + " Anfang"
        started = time.perf_counter()
        source_text.quote_pattern(quote).search(text)
        say(f"  n = {n}: {1000 * (time.perf_counter() - started):9.1f} ms")
    say("Markdown-Leser, cases/report.markdown_blocks: Überschriftenzeile „# a“ + n Leerzeichen + „x“")
    from open_intelligence.cases.report import markdown_blocks
    for n in (200, 400, 800, 1600):
        started = time.perf_counter()
        markdown_blocks(["# a" + " " * n + "x", "", "Text."], 1)
        say(f"  n = {n}: {1000 * (time.perf_counter() - started):9.1f} ms")


# -- 7: exports after the store and the export folder were moved -----------------------------------------------------

def moved_exports(work: Path) -> None:
    old = work / "alt"
    old.mkdir()
    measure, build = tiny_store(old)

    def state(root: Path) -> list[str]:
        writer = measure.articles_of(root, "jutta")
        rows = [("Artikelexport", row) for row in Exporter(writer).exports()]
        rows += [("Sammlungsexport", row) for row in Collections(writer).exports()]
        return [f"{kind}: gilt {row['holds']}" + (f" – {'; '.join(row['affected'])[:150]}" if row["affected"] else "")
                for kind, row in rows]
    say(f"vor dem Umzug: {state(build.root)}")
    new = work / "neu"
    old.rename(new)  # the store and its export folder move together, as onto a new machine
    say(f"nach dem Umzug von {old.name}/ nach {new.name}/ (Speicher und Exportordner gemeinsam):")
    for line in state(new / "store"):
        say(f"  {line}")
    with sqlite3.connect(f"file:{cli_common.context(str(new / 'store'), measure.LIBRARY).directory / 'wissen.sqlite3'}"
                         "?mode=ro", uri=True) as db:
        say(f"  gespeicherter Pfad (exports.out_dir): {db.execute('SELECT out_dir FROM exports').fetchone()[0]}")


# -- 8: an erased removal reason in the file of the case database ----------------------------------------------------

def case_database_remnants(work: Path) -> None:
    root = work / "store"
    WorkspaceRegistry(root).create("fall", actor=ACTOR, purpose="Nachstellung", protection="standard")
    ctx = cli_common.context(str(root), "fall")
    letter, law = put(ctx, STATEMENT, "stellungnahme.txt", "lobbyregister"), put(ctx, LAW, "drucksache.txt", "dip")
    quiet(case_cli.main, ["import", "f", str(order_file(work, letter.sha256, law.sha256)), *common(root, "fall")])
    cases = CaseStore(ctx)
    member = next(m for m in cases.members("f") if m.sha256 == letter.sha256)
    secret = "GEHEIMER-GRUND-" + hashlib.sha256(b"nachstellung").hexdigest()[:24]
    cases.remove("f", member.id, reason=f"entfernt, weil {secret} " + "Begründung im Freitext. " * 40, actor=ACTOR,
                 authority=AUTH)
    erased = cases.forget_removal_reasons(letter.sha256)
    with sqlite3.connect(cases.path) as db:
        in_rows = any(secret in "".join(map(str, row)) for row in db.execute("SELECT * FROM member_removals"))
        setting = db.execute("PRAGMA secure_delete").fetchone()[0]
    say(f"forget_removal_reasons: {erased} Begründung(en) überschrieben; in den Zeilen noch lesbar: {in_rows}")
    say(f"in den Bytes der Datei cases.sqlite3 noch enthalten: {secret.encode() in cases.path.read_bytes()} "
        f"(PRAGMA secure_delete einer neuen Verbindung: {setting})")
    with sqlite3.connect(":memory:") as db:  # the outcome depends on how this SQLite was built
        built = any("SECURE_DELETE" in row[0] for row in db.execute("PRAGMA compile_options"))
    say(f"dieses Python {sys.version.split()[0]} nutzt SQLite {sqlite3.sqlite_version}; mit SECURE_DELETE gebaut: {built}")


# -- 9: hostile content in a released export (the file is opened outside the Redaktion, without its CSP) ---------

def export_escaping(work: Path) -> None:
    measure, build = tiny_store(work)
    root, library = build.root, measure.LIBRARY
    ctx = cli_common.context(str(root), library)
    script, image, attribute = '<script>alert("x")</script>', "<img src=x onerror=alert(2)>", '" onmouseover="alert(1)'
    quote = f"Der Verband schreibt {script} und {image} im Text"
    made = import_original(ctx, AUTH, content=f"Stellungnahme. {quote}. Ende.".encode(), name=f"a{attribute}.txt",
                           public_url="https://www.bundestag.de/feindlich", title=f"Titel {script}").retrieval
    knowledge = measure.knowledge_of(root, library)
    claim = knowledge.add_claim_with_quote(f"Der Verband schreibt {script} & mehr {attribute}.", kind="quellenaussage",
                                           rendering="sinngemaess", actor="jutta", sha256=made.sha256, quote=quote)
    knowledge.assess(claim["claim"], decision="confirmed", note="geprüft", actor="anna",
                     state=knowledge.status(claim["claim"])["state"])
    writer, reviewer = measure.articles_of(root, "jutta"), measure.articles_of(root, "anna")
    writer.create("feindlich", title=f"Artikel {script}", actor="jutta")
    writer.save("feindlich", f"# Artikel {script}\n\nEigene Darstellung mit {script}, {image}, "
                f"[Link](javascript:alert(4)) und [Anker](https://example.org/{attribute}) "
                f"[[A{claim['claim']}]]. {{: .quellenaussage}}\n", actor="jutta")
    reviewer.review("feindlich", 1, asserts_fact=False, basis="keine_tatsache", result="ok", actor="anna")
    reviewer.review("feindlich", 2, asserts_fact=True, basis="belegt", result="ok", actor="anna")
    writer.set_status("feindlich", "in_review", actor="jutta")
    reviewer.set_status("feindlich", "approved", actor="anna", purpose=measure.PURPOSE)
    out = work / "exporte"
    Exporter(writer).export("feindlich", out / "artikel", purpose=measure.PURPOSE, actor="jutta")
    collections = Collections(writer)
    collections.create("feindlich-s", title=f"Sammlung {script}", kind="dossier", actor="jutta")
    collections.save("feindlich-s", [("feindlich", 1)], actor="jutta")
    collections.approve("feindlich-s", purpose=measure.PURPOSE, actor="anna")
    collections.export("feindlich-s", out / "sammlung", purpose=measure.PURPOSE, actor="jutta")
    (out / "vorschau.html").write_text(Exporter(writer).preview_html("feindlich"), encoding="utf-8")
    raw = {"<script>alert": 0, "<img src=x": 0, 'href="javascript:': 0, '" onmouseover="alert': 0}
    pages = [path for path in sorted(out.rglob("*.html"))]
    for path in pages:
        text = path.read_text(encoding="utf-8")
        for needle in raw:
            raw[needle] += text.count(needle)
    escaped = sum(path.read_text(encoding="utf-8").count("&lt;script&gt;alert") for path in pages)
    say(f"{len(pages)} HTML-Seiten in Artikelexport, Sammlungsexport und Vorschau; feindliche Zeichenfolgen "
        f"unmaskiert: {raw}; maskiert vorhanden (&lt;script&gt;alert): {escaped} Stellen")


# -- 10: the stored status of an article beside the approval that holds now ---------------------------------------

def status_display(work: Path) -> None:
    measure, build = tiny_store(work)
    root = build.root
    import warnings
    warnings.simplefilter("ignore")
    from starlette.testclient import TestClient
    from open_intelligence.redaktion.app import Config, create_app
    token = "t" * 43

    def text_of_page(path: str) -> str:
        client = TestClient(create_app(Config(str(root), measure.LIBRARY, "jutta", token)),
                            base_url="http://127.0.0.1:8123", follow_redirects=False)
        client.get(f"/?token={token}")
        response = client.get(path)
        html = re.sub(r"<(style|head)\b.*?</\1>", " ", response.text, flags=re.S)
        return f"[{response.status_code}] " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    writer, name = measure.articles_of(root), measure.slug(1)  # article 1 cites the claims A6 to A10
    say(f"vorher: Articles.approval('{name}')['holds'] = {writer.approval(name)['holds']}")
    measure.knowledge_of(root, measure.LIBRARY).block("claim", 6, reason="privacy", actor="jutta")
    approval = measure.articles_of(root).approval(name)
    say(f"Aussage A6 gesperrt; danach: holds = {approval['holds']}")
    for path in ("/", "/artikel", f"/artikel/{name}"):
        page = text_of_page(path)
        at = page.find("Artikel 1")
        say(f"Seite {path} {page[:5]}: „…{page[max(0, at - 10):at + 170].strip() if at >= 0 else 'Artikel 1 nicht genannt'}…“")
        say(f"  nennt „gilt nicht mehr“: {'gilt nicht mehr' in page}; englische Rohwerte: "
            f"{sorted(set(re.findall(r'(?<![a-z_-])(approved|draft|in_review)(?![a-z_-])', page)))}")


# name: (function, what it shows, finding of the report)
SCENARIOS = {
    "wege-hinaus": (ways_out, "Fallpaket, originals export und Vergleichsseiten ohne Schutzstufe", "B-01"),
    "interner-upload": (internal_upload, "Interner Upload im Fallpaket, im Wissensexport abgelehnt", "B-01"),
    "loeschung-textdatei": (deletion_text_file, "Textfassung bleibt nach unterbrochener Löschung liegen", "B-02"),
    "loeschung-freitext": (deletion_free_text, "Gelöschter Wortlaut in Freitexten außerhalb von WORDING", "B-03"),
    "gesperrt-extern": (blocked_external, "analyze-original: gesperrtes Original; gelisteter Endpunkt", "B-06, B-07"),
    "muster": (patterns, "Laufzeit der Zitat- und Überschriftenmuster", "B-10"),
    "falldatenbank": (case_database_remnants, "Überschriebene Begründung in der Datei cases.sqlite3", "B-11"),
    "export-umzug": (moved_exports, "Exporte nach einem Umzug von Speicher und Exportordner", "B-12"),
    "status-anzeige": (status_display, "Vermerkter und geltender Freigabestatus eines Artikels", "B-17"),
    "export-maskierung": (export_escaping, "Feindliche Inhalte in Exportseiten (kein Befund: Maskierung hält)", "B-20"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", default="", help="comma-separated scenario names")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--work", help="directory for the throw-away stores (default: a temporary one, removed)")
    args = parser.parse_args()
    if args.list:
        for name, (_, title, finding) in SCENARIOS.items():
            print(f"{name}: {title} ({finding})")
        return
    names = [n for n in args.only.split(",") if n] or list(SCENARIOS)
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        raise SystemExit(f"unknown scenario: {', '.join(unknown)}")
    base = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="oi-audit-"))
    try:
        for name in names:
            work = base / name
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            say(f"== {name}: {SCENARIOS[name][1]} ({SCENARIOS[name][2]})")
            SCENARIOS[name][0](work)
            say()
    finally:
        if not args.work:
            shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    main()

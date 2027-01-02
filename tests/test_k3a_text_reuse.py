"""K3a (#198), T13 (a) to (l): a stored text version is reused, and the Redaktion extracts text only in the job
„Text gewinnen“ (B-19, sections 4.8 and 4.9).

- **(a) to (f), (l)** which stored text version counts (``KnowledgeStore.stored_text``): the one made last of
  the original, the field and the representation today's extraction would give; an older HTML text version
  never stands in; a blocked, deleted or damaged one is an error and is not made anew; the original must still
  be readable; every JSON field has its own; a PDF is known by its bytes too.
- **(g)** ``marks.resolve`` does not extract the text of a document again when a text version of it is stored,
  and takes ``text_sha256``, ``tool``, ``tool_version`` and ``chars`` of a quote from that version. In the
  Redaktion a document without a stored text version is an obstacle of the approval.
- **(h)** No request of the Redaktion gains the text of an original: one request for **every** route of the
  app, and for the routes that gained text before one with and one without a stored text version. Only the job
  „Text gewinnen“ (started by an upload and by „Verarbeiten“ on the page of a document) may.
- **(i) to (k)** ``reextract`` gains anew and stores nothing; a store that is only read gains nothing and
  writes nothing; the last check inside a write transaction (approval, collection, share) gains nothing.

Each test was written before the change and failed then at its assertion, or held already and is a guard
(which is which: the report of the work package; the red runs are kept with the measurement data of #198).

**What counts as gaining text.** Every call of ``documents.source_text.text_of``, the one function that turns
the bytes of an original into its text (``pdftotext``, the HTML extraction, a JSON field, UTF-8). It is watched
at every name the product code holds it under: called directly (``cases/store.py``), through ``texts.extract``
(``knowledge/store.py``, ``marks.py``) and under a name of its own a module imported
(``comparison/run.py``: the Verlauf of a case, and through ``knowledge.compute`` the Vorschrift marks).
Reading a **stored** text version (``KnowledgeStore.read_text``) is not gaining text."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
import shutil
import sys
import threading
import time
from types import SimpleNamespace

import pytest
from starlette.routing import Route
from starlette.testclient import TestClient

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import (LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions,
                                                  public_restrictions)
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions, digest
from open_intelligence.data.original_store import OriginalRecord, StoreError
from open_intelligence.data.releases import ResearchReleases
from open_intelligence.data.scope import ScopeContext, WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge import marks, research, shared, texts
from open_intelligence.knowledge.articles import Articles, foreign_text_obstacles
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore, table_digests
from open_intelligence.redaktion.app import Config, _stores, create_app
from test_books import requests_of_the_books
from test_cases import LAW_V1, LAW_V2
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, put
from test_lesung_redaktion import a_model_answers, requests_of_the_tray  # noqa: F401
from test_planning import requests_of_the_plans, the_bundestag_answers  # noqa: F401
from test_redaktion_library import EVERYTHING

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8123"
PURPOSE = "Weitergabe an die Redaktion"
CASE = "depot"
SECOND = "Zweites Papier des Verbands: Die Verwaltungskosten sollen jedes Jahr veröffentlicht werden."
SECOND_QUOTE = "Verwaltungskosten sollen jedes Jahr veröffentlicht werden"
MARK_QUOTE = "Positivliste um Aktienfonds"
PROVISION = "§ 1"     # a Vorschrift of the Verlauf of the case (LAW_V1, LAW_V2)
PAGE = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Seite</title></head><body>'
        '<p>Der Verband fordert <a href="/d">einen Deckel</a>.</p></body></html>').encode()
FUTURE = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()


def holders_of(function) -> list[tuple[str, str]]:
    """(module, name) of every global of a loaded product module that is ``function``."""
    return sorted((name, key) for name, module in list(sys.modules.items())
                  if name.startswith("open_intelligence.") and module is not None
                  for key, value in list(vars(module).items()) if value is function)


# -- what is watched --------------------------------------------------------------------------------------

class Extractions:
    """Every time the text of an original is gained while it is installed (``extract``): every call of
    ``source_text.text_of``, each with where it ran, in the calling thread (``request``) or in a background job
    the Redaktion started (``job``), and the way it was asked for (the calling functions, innermost first).

    Nothing is replaced: the real function runs. It is watched in ``source_text`` itself, which is where
    ``texts.extract`` and every ``source_text.text_of(…)`` find it, and in every loaded module of the product
    that holds the function under a name of its own (``from … import text_of``): a call by such a name does
    not pass through the attribute of ``source_text``."""

    def __init__(self, monkeypatch, app=None):
        self.extract, self.jobs = [], []
        self._local = threading.local()
        real = source_text.text_of

        def where() -> str:
            return "job" if getattr(self._local, "job", False) else "request"

        def text_of(*args, **kwargs):
            frame, way = sys._getframe(1), []
            while frame is not None and len(way) < 3:
                way.append(frame.f_code.co_name)
                frame = frame.f_back
            self.extract.append((where(), " < ".join(way)))
            return real(*args, **kwargs)
        self.held_by = holders_of(real)
        assert ("open_intelligence.documents.source_text", "text_of") in self.held_by
        for module, name in self.held_by:
            monkeypatch.setattr(sys.modules[module], name, text_of)
        if app is not None:
            self._watch_jobs(monkeypatch, app)

    def _watch_jobs(self, monkeypatch, app) -> None:
        start = app.state.jobs.start

        def started(*args, **kwargs):
            def in_job(work):
                def run(*a, **k):
                    self._local.job = True
                    try:
                        return work(*a, **k)
                    finally:
                        self._local.job = False
                return run
            job = start(*(in_job(a) if callable(a) else a for a in args),
                        **{key: in_job(value) if callable(value) else value for key, value in kwargs.items()})
            self.jobs.append(job)
            return job
        monkeypatch.setattr(app.state.jobs, "start", started)

    def finish(self, wait: float = 120.0) -> None:
        deadline = time.monotonic() + wait
        while any(job.running for job in self.jobs):
            assert time.monotonic() < deadline, "a job did not end"
            time.sleep(0.01)

    def forget(self) -> None:
        self.extract.clear()


# -- the set-up: one store with something for every route --------------------------------------------------

def knowledge_of(root, workspace: str = "fall") -> KnowledgeStore:
    return KnowledgeStore(context(root, workspace), EVERYTHING)


def usable(knowledge, text: str, *, sha256: str, quote: str, case: str = "", kind: str = "quellenaussage") -> int:
    claim = knowledge.add_claim_with_quote(text, kind=kind, rendering="sinngemaess", actor="jutta", sha256=sha256,
                                           quote=quote, case=case)["claim"]
    knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(claim)["state"])
    assert knowledge.status(claim)["usable"]
    return claim


def reviewed(articles, slug: str) -> None:
    for passage in articles.passages(slug):
        fact = passage["label"] in ("tatsache", "quellenaussage")
        basis = "belegt" if passage["claims"] else ("allgemein_bekannt" if fact else "keine_tatsache")
        articles.review(slug, passage["position"], asserts_fact=fact, basis=basis, result="ok", actor="anna")


def written(articles, slug: str, body: str, *, kind: str = "artikel", status: str = "in_review") -> None:
    """An article with every passage reviewed, in review (``status``: ``draft`` leaves it a draft)."""
    articles.create(slug, title=slug.capitalize(), actor="jutta", kind=kind)
    articles.save(slug, body, actor="jutta")
    if status != "draft":
        reviewed(articles, slug)
        articles.set_status(slug, "in_review", actor="jutta")


def key_of(root, sha256: str) -> str:
    """The key (S1, T2 …) a confirmed document of the case has now."""
    return next(key for key, doc in marks.documents(context(root, "fall"), CASE).items() if doc["sha256"] == sha256)


def public_page(root):
    """An HTML original of the public area, as a connector stores it."""
    record = OriginalRecord(PAGE, "sec", "document", "seite.html", "https://example.test/seite.html",
                            "https://example.test/seite.html", "2026-11-24T10:00:00+00:00", "text/html", 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                               authority=AUTHORITY).retrieval


def build(root) -> SimpleNamespace:
    """The workspace ``fall`` with what the routes of the Redaktion work on. The originals:

    - ``stored``: a confirmed source of the case, its text version stored;
    - ``fresh``: a confirmed source of the case of which **no** text version is stored;
    - ``page``: an HTML original, a source of the case too, with an older text version (its page source) the
      claim ``html`` rests on, and today's text version stored beside it;
    - ``v1``, ``v2``: two Fassungen of a law, the targets of the case (its Verlauf);
    - ``official``: a public original outside the case; ``gone``: one that was deleted after it was quoted.

    Of the articles, ``bericht`` and ``neu`` wait for their approval and cite a quote of ``stored`` and of
    ``fresh``; ``verlauf`` waits too and cites a Vorschrift of the Verlauf; ``fertig`` is approved and cites a public claim; ``seite`` (in review) and ``webseite``
    (approved) cite the claim ``html``; ``entwurf`` is a draft with a comment and a proposal."""
    registry = WorkspaceRegistry(root)
    for name in ("fall", "anderer", "bibliothek"):
        registry.create(name, actor="jutta", purpose="test", protection="standard")
    w = SimpleNamespace(stored=put(root, STATEMENT, "stellungnahme.txt"), fresh=put(root, SECOND, "zweites.txt"),
                        official=put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None), page=public_page(root),
                        gone=put(root, "Zurückgezogen: " + STATEMENT, "zurueckgezogen.txt"))
    cases = CaseStore(context(root, "fall"))
    cases.create(CASE, title="Standarddepot", question="Wer forderte was?", actor="jutta")
    cases.create("ablage", title="Ablage", actor="jutta")
    for original, label in ((w.stored, "Stellungnahme"), (w.fresh, "Zweites Papier"), (w.page, "Seite")):
        cases.add(CASE, original.sha256, role="source", label=label, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual"))
    for text, name, kind, date in ((LAW_V1, "v1.txt", "gesetzentwurf", "2026-01-01"),
                                   (LAW_V2, "v2.txt", "gesetzesbeschluss", "2026-03-01")):
        original = put(root, text, name, None)
        setattr(w, name[:2], original)
        cases.add(CASE, original.sha256, role="target", label=kind, authority=AUTHORITY, actor="jutta",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    w.member = next(m.id for m in cases.members(CASE) if m.sha256 == w.fresh.sha256)

    knowledge = knowledge_of(root)
    w.first = usable(knowledge, "Der Verband fordert einen Kostendeckel.", sha256=w.stored.sha256, quote=QUOTE,
                     case=CASE)
    w.version = knowledge.text_versions_of(w.stored.sha256)[0]["id"]
    w.open = knowledge.add_claim("Der Verband will die Liste erweitern.", kind="quellenaussage",
                                 rendering="sinngemaess", actor="jutta", case=CASE)
    w.fact = knowledge.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                                 actor="jutta", case=CASE)
    w.public = usable(knowledge, "Amtlich steht der Kostendeckel fest.", sha256=w.official.sha256,
                      quote="Kostendeckel im Standarddepot")
    official = {"sha256": w.official.sha256, "kind": "einordnung"}
    w.own = usable(knowledge, "Die Forderung ist nach unserer Einordnung weitgehend.",
                   quote="auf einen Prozentpunkt festzulegen", **official)
    w.based = usable(knowledge, "Auch andere halten die Kosten für zu hoch.",
                     quote="Positivliste um Aktienfonds zu erweitern", **official)
    w.loose = usable(knowledge, "Die Liste der Fonds ist umstritten.", quote="Positivliste um Aktienfonds",
                     **official)
    w.spare = knowledge.add_claim("Eine Aussage, die gesperrt wird.", kind="einordnung", rendering="interpretation",
                                  actor="jutta")
    w.undecided = knowledge.add_claim_with_quote("Der Verband will einen Prozentpunkt.", kind="quellenaussage",
                                                 rendering="sinngemaess", actor="jutta", sha256=w.stored.sha256,
                                                 quote="einen Prozentpunkt", case=CASE)["claim"]
    w.undecided_state = knowledge.status(w.undecided)["state"]
    w.hidden = knowledge.add_claim_with_quote("Ein Papier wurde zurückgezogen.", kind="quellenaussage",
                                              rendering="sinngemaess", actor="jutta", sha256=w.gone.sha256,
                                              quote="Zurückgezogen")["claim"]
    context(root, "fall").originals().delete(w.gone.retrieval_id, authority=AUTHORITY)

    # the HTML original: a quote on its page source, as text versions of HTML were made before, and today's
    w.html = knowledge.add_claim("Der Verband fordert einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                                 actor="jutta", case=CASE)
    with pytest.MonkeyPatch.context() as earlier:
        earlier.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
        assert knowledge.add_quote(w.html, sha256=w.page.sha256, quote="Der Verband fordert",
                                   actor="jutta")["status"] == "verified"
    assert knowledge.prepare_text(w.page.sha256, actor="jutta")["representation"] == source_text.HTML_TEXT
    knowledge.assess(w.html, decision="confirmed", note="geprüft", actor="jutta",
                     state=knowledge.status(w.html)["state"])
    assert knowledge.status(w.html)["usable"]
    assert [v["superseded"] for v in knowledge.text_versions_of(w.page.sha256)] == [True, False]
    assert knowledge.text_versions_of(w.fresh.sha256) == []

    w.topic = knowledge.add_topic("kosten", title="Kosten", actor="jutta")
    w.link = knowledge.assign(w.topic, "claim", str(w.first), actor="jutta")

    # shares: one given to ``bibliothek``, one received from ``anderer`` that claims here name as their basis
    w.given = knowledge.share([w.first], "bibliothek", purpose=PURPOSE, actor="jutta")[0]["id"]
    theirs = put(root, "Der Verband B lehnt den Kostendeckel für das Standarddepot ausdrücklich ab.", "b.txt",
                 "anderer")
    other = knowledge_of(root, "anderer")
    received = other.share([usable(other, "Verband B ist gegen den Deckel.", sha256=theirs.sha256,
                                   quote="lehnt den Kostendeckel")], "fall", purpose=PURPOSE, actor="jutta")[0]
    w.received = received["uid"]
    w.basis = knowledge.add_basis(w.based, w.received, actor="jutta")["id"]
    knowledge.end_basis(knowledge.add_basis(w.loose, w.received, actor="jutta")["id"], reason="nicht mehr nötig",
                        actor="jutta")
    w.release = ResearchReleases(root).create(["fall", "anderer"], purpose="Vergleich der Positionen",
                                              valid_until=FUTURE, actor="jutta").release_id
    w.other_workspace = next(x.workspace_id for x in registry.list()[0] if x.label == "bibliothek")

    articles = Articles(knowledge)
    w.s1, w.s2, w.t2 = (key_of(root, original.sha256) for original in (w.stored, w.fresh, w.v2))
    heading = "# {}\n\n"
    by_claim = "Der Verband verlangte einen Deckel [[A{}]]. {{: .quellenaussage}}\n"
    by_mark = "\nDazu das Papier: [[{} > \"{}\"]]. {{: .quellenaussage}}\n"
    written(articles, "bericht", heading.format("Bericht") + by_claim.format(w.first)
            + by_mark.format(w.s1, MARK_QUOTE), kind="dossier")
    written(articles, "neu", heading.format("Neu") + by_claim.format(w.first) + by_mark.format(w.s2, SECOND_QUOTE))
    written(articles, "seite", heading.format("Seite") + by_claim.format(w.html))
    written(articles, "verlauf", heading.format("Verlauf") + by_claim.format(w.first)
            + f"\nDas Ziel blieb gleich: [[{PROVISION}]]. {{: .quellenaussage}}\n")
    for slug, claim in (("fertig", w.public), ("webseite", w.html)):
        written(articles, slug, heading.format(slug.capitalize()) + by_claim.format(claim))
        articles.set_status(slug, "approved", actor="anna", purpose=PURPOSE)
        assert articles.approval(slug)["holds"]
    w.draft = heading.format("Entwurf") + by_claim.format(w.first)
    written(articles, "entwurf", w.draft + "\nEin erster Satz. {: .ueberleitung}\n", status="draft")
    articles.save("entwurf", w.draft + "\nEin zweiter Satz. {: .ueberleitung}\n", actor="jutta")
    w.comment = articles.comment("entwurf", "Zu knapp", actor="anna", position=3)
    w.proposal = articles.propose("entwurf", 3, "Ein dritter Satz. {: .ueberleitung}", actor="anna")

    # collections: ``band`` and ``netz`` wait for their approval, ``heft`` and ``web`` are approved
    collections = Collections(articles)
    for slug, part, approved in (("band", "fertig", False), ("heft", "fertig", True), ("netz", "webseite", False),
                                 ("web", "webseite", True)):
        collections.create(slug, title=slug.capitalize(), kind="dossier", actor="jutta")
        collections.save(slug, [(part, None)], actor="jutta")
        if approved:
            collections.approve(slug, purpose=PURPOSE, actor="anna")
    return w


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    root = tmp_path_factory.mktemp("k3a-text") / "store"
    return root, build(root)


@pytest.fixture
def world(prepared, tmp_path):
    """A copy of the prepared store of its own, so a test changes nothing another one reads."""
    root = tmp_path / "store"
    shutil.copytree(prepared[0], root)
    return SimpleNamespace(**vars(prepared[1]), root=root)


def redaktion(world, tmp_path):
    app = create_app(Config(str(world.root), "fall", "jutta", TOKEN, export_dir=str(tmp_path / "exporte"),
                            manage_releases=True))
    client = TestClient(app, base_url=BASE, follow_redirects=False, raise_server_exceptions=False)
    assert client.get(f"/?token={TOKEN}").status_code == 303
    return app, client


def send(app, client, method: str, path: str, fields: dict | None = None, files: dict | None = None):
    if method == "GET":
        return client.get(path)
    return client.post(path, data={"csrf": app.state.config.csrf, **(fields or {})}, files=files,
                       headers={"Origin": BASE})


# -- T13 (g): marks.resolve reuses the stored text version ------------------------------------------------

def body_citing(key: str, quote: str) -> str:
    return f"# Bericht\n\nDer Verband will die [[{key} > \"{quote}\"]]. {{: .quellenaussage}}\n"


def test_t13g_resolving_a_quote_mark_extracts_nothing_when_a_text_version_is_stored(world, monkeypatch):
    knowledge = knowledge_of(world.root)
    spec = f'{world.s1} > "{MARK_QUOTE}"'
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, MARK_QUOTE), CASE)
    assert obstacles == [] and resolved[spec]["kind"] == "quote"
    assert seen.extract == [], f"the text of {world.s1} was extracted again, asked by: {seen.extract}"


def test_t13g_a_quote_mark_takes_its_fields_from_the_stored_text_version(world, monkeypatch):
    """The tool has changed since the text version was stored: today it would give another text and names
    another version of itself. The mark is bound to the stored version, not to what today's tool gives."""
    knowledge = knowledge_of(world.root)
    [version] = knowledge.text_versions_of(world.stored.sha256)
    stored_text = knowledge.read_text(version["id"])
    text_of = source_text.text_of
    monkeypatch.setattr(source_text, "text_of", lambda *args, **kwargs: (
        "Vorspann des neuen Werkzeugs. " + text_of(*args, **kwargs)[0], text_of(*args, **kwargs)[1]))
    monkeypatch.setattr(texts, "software_version", lambda: "open-intelligence 99.0 (later)")
    spec = f'{world.s1} > "{MARK_QUOTE}"'
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, MARK_QUOTE), CASE)
    assert obstacles == []
    entry, start = resolved[spec], stored_text.index(MARK_QUOTE)
    found = {field: entry[field] for field in ("text_sha256", "tool", "tool_version", "chars")}
    assert found == {"text_sha256": version["sha256"], "tool": version["tool"],
                     "tool_version": version["tool_version"], "chars": [start, start + len(MARK_QUOTE)]}
    assert digest(stored_text.encode("utf-8")) == entry["text_sha256"]


def all_texts_stored(world) -> None:
    """A text version of every document of the case is stored (as the job „Text gewinnen“ makes them)."""
    knowledge = knowledge_of(world.root)
    for original in (world.fresh, world.v1, world.v2):
        knowledge.prepare_text(original.sha256, actor="jutta")


def texts_made(world) -> dict:
    return {name: len(knowledge_of(world.root).text_versions_of(getattr(world, name).sha256))
            for name in ("fresh", "v1", "v2")}


def test_t13g_resolving_a_vorschrift_mark_extracts_nothing_when_the_text_versions_are_stored(world, monkeypatch):
    """A Vorschrift mark is resolved in the Verlauf of the case (``knowledge.compute``), which reads the text
    of every document of the case. With a text version of each stored, nothing is gained again."""
    all_texts_stored(world)
    knowledge = knowledge_of(world.root)
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, f"Das Ziel blieb: [[{PROVISION}]]. {{: .quellenaussage}}\n", CASE)
    assert obstacles == [] and resolved[PROVISION]["kind"] == "provision"
    assert seen.extract == [], f"the Verlauf gained text again, (where, way): {seen.extract}"


def test_t13_the_watch_sees_a_call_by_an_imported_name(world, monkeypatch):
    """The watch itself: the Verlauf calls ``text_of`` by a name ``comparison.run`` imported, and that call is
    seen (a watch on ``texts.extract`` or on the attribute of ``source_text`` alone would miss it)."""
    seen = Extractions(monkeypatch)
    assert ("open_intelligence.comparison.run", "text_of") in seen.held_by
    knowledge_of(world.root).compute(CASE, "jutta")
    assert any("load" in way or "compute" in way for _, way in seen.extract), seen.extract


def test_t13g_a_mark_without_a_quote_needs_no_text(world, monkeypatch):
    """Holds today and must keep holding: a mark that names a document alone reads no text at all."""
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge_of(world.root), f"Siehe [[{world.s2}]]. {{: .ueberleitung}}\n",
                                        CASE)
    assert obstacles == [] and resolved[world.s2]["sha256"] == world.fresh.sha256
    assert seen.extract == []


def status_of(world, slug: str) -> str:
    return Articles(knowledge_of(world.root)).version(slug)["status"]


def test_t13g_in_the_redaktion_a_document_without_a_stored_text_version_is_an_obstacle_of_the_approval(
        world, tmp_path, monkeypatch):
    """The article ``neu`` cites a quote of a document of which no text version is stored. The request to
    approve it is refused like any obstacle, extracts nothing and stores neither an approval nor a text
    version; once the text version is there (as the job „Text gewinnen“ makes it), the same request approves."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    fields = {"to": "approved", "purpose": PURPOSE, "case": CASE, "basis_version": "1"}
    answer = send(app, client, "POST", "/artikel/neu/status", fields)
    assert answer.status_code == 400, f"answered {answer.status_code}; the article is now {status_of(world, 'neu')}"
    assert seen.extract == [] and status_of(world, "neu") == "in_review"
    assert knowledge_of(world.root).text_versions_of(world.fresh.sha256) == []
    assert world.s2 in answer.text or "Zweites Papier" in answer.text       # the obstacle names the document
    knowledge_of(world.root).prepare_text(world.fresh.sha256, actor="jutta")
    seen.forget()
    assert send(app, client, "POST", "/artikel/neu/status", fields).status_code == 303
    assert status_of(world, "neu") == "approved" and seen.extract == []


# -- T13 (h): no request of the Redaktion extracts text ----------------------------------------------------

def chosen(world, original, key: str) -> str:
    return json.dumps({"sha256": original.sha256, "pointer": "", "key": key})


def fassung(world) -> str:
    return json.dumps({"key": world.t2, "sha256": world.v2.sha256})


def start_text_job(world, app, client):
    """The job „Text gewinnen“ of ``fresh``, ended: the address of its page."""
    answer = send(app, client, "POST", f"/quelle/{world.fresh.retrieval_id}/verarbeiten")
    assert answer.status_code == 303
    return answer.headers["location"]


def start_preflight(world, app, client):
    answer = send(app, client, "POST", "/artikel/fertig/vorpruefung", {"purpose": PURPOSE, "basis_version": "1"})
    assert answer.status_code == 303
    return answer.headers["location"]


def start_collection_job(world, app, client):
    """The job that approves the collection ``band`` (B-18): the address of its page."""
    answer = send(app, client, "POST", "/sammlung/band/freigeben", {"purpose": PURPOSE, "basis_version": "1"})
    assert answer.status_code == 303
    return answer.headers["location"]


def before_k3a(w, made):
    """The request ``made`` in a store as one from before K3a is: the claim ``html`` rests on the older text
    version of ``page``, and today's text version of ``page`` was never stored (``forget_todays_text``)."""
    forget_todays_text(knowledge_of(w.root), w.page.sha256)
    return made


UPLOAD = {"datei": ("gutachten.txt", b"Gutachten: Die Kommission empfiehlt einen Kostendeckel.", "text/plain")}
DRAFT = {"datei": ("notiz.md", "# Notiz\n\nEin Satz. {: .ueberleitung}\n".encode(), "text/markdown")}
STATUS = {"to": "approved", "purpose": PURPOSE, "case": CASE, "basis_version": "1"}
REVIEW = {"asserts_fact": "nein", "basis": "keine_tatsache", "result": "ok", "basis_version": "2"}

# One request for every route, and more where a route has more than one way to a text:
#   (route, what is special about this request, the request for a world, marks)
#   request(w) -> (address, form fields or None[, files])
# ``GAINS``: the request starts the job „Text gewinnen“, which may extract. ``WITH`` / ``WITHOUT``: the document
# the request quotes has a stored text version or has none (then K3a refuses the request, 4.9). The two job
# pages are asked with a job behind them (``start_text_job``, ``start_preflight``).
GAINS, WITH, WITHOUT = "the job „Text gewinnen“", "a text version is stored", "no text version is stored"
# The claim ``html`` rests on an older HTML text version, and today's text version of its original is not stored
# (``before_k3a``). The requests below reach the status of that claim on every kind of way: the store of the
# request, the store of a job, and the stores the research view and a research release build for themselves.
OLDER = "a claim on an older HTML text version, today's text version not stored"


def end_of_a_replacement(w):
    """The request „Ersetzung beenden“ (#207, owner decision 5): a corrected version of ``first`` is made first."""
    successor = knowledge_of(w.root).add_claim("Korrigierte Fassung.", kind="quellenaussage", rendering="sinngemaess",
                                               actor="jutta", case=CASE, supersedes=w.first)
    return f"/aussage/{w.first}/ersetzung-beenden", {"nachfolger": str(successor), "grund": "korrektur_irrtuemlich",
                                                       "bestaetigt": "ja"}


ASKS = [
    ("POST /aussage/{id:nr}/ersetzung-beenden", "", end_of_a_replacement, []),
    ("GET /", OLDER, lambda w: before_k3a(w, ("/", None)), []),
    ("GET /aussage/{id:nr}", OLDER, lambda w: before_k3a(w, (f"/aussage/{w.html}", None)), []),
    ("GET /pruefungen", OLDER, lambda w: before_k3a(w, ("/pruefungen", None)), []),
    ("GET /artikel/{slug}/vorschau", OLDER, lambda w: before_k3a(w, ("/artikel/webseite/vorschau", None)), []),
    ("POST /artikel/{slug}/export", f"the job of the export, {OLDER}", lambda w: before_k3a(w, (
        "/artikel/webseite/export", {"purpose": PURPOSE, "folder": "webseite-export", "basis_version": "1"})), []),
    ("POST /artikel/{slug}/vorpruefung", f"the job of the preflight, {OLDER}", lambda w: before_k3a(w, (
        "/artikel/webseite/vorpruefung", {"purpose": PURPOSE, "basis_version": "1"})), []),
    ("GET /recherche", f"claims, {OLDER}", lambda w: before_k3a(w, ("/recherche?q=Deckel&was=aussagen", None)), []),
    ("POST /recherche/freigabe", OLDER, lambda w: before_k3a(w, ("/recherche/freigabe", {
        "bereich": w.other_workspace, "zweck": "Vergleich", "gueltig_bis": FUTURE})), []),
    ("GET /sammlung/{slug}", OLDER, lambda w: before_k3a(w, ("/sammlung/web", None)), []),
    ("POST /sammlung/{slug}/freigeben", f"{OLDER}: {WITHOUT}", lambda w: before_k3a(w, (
        "/sammlung/netz/freigeben", {"purpose": PURPOSE, "basis_version": "1"})), []),
    ("POST /artikel/{slug}/status", f"approved, {OLDER}: {WITHOUT}", lambda w: before_k3a(w, (
        "/artikel/seite/status", {"to": "approved", "purpose": PURPOSE, "basis_version": "1"})), []),
    ("GET /", "", lambda w: ("/", None), []),
    ("GET /faelle", "", lambda w: ("/faelle", None), []),
    ("GET /fall/{name}", "", lambda w: (f"/fall/{CASE}", None), []),
    ("POST /fall/{name}/aussage", "", lambda w: (f"/fall/{CASE}/aussage", {
        "text": "Der Verband will Aktienfonds.", "kind": "quellenaussage", "rendering": "sinngemaess"}), []),
    ("GET /aussage/{id:nr}", "a claim quoting a stored text version", lambda w: (f"/aussage/{w.first}", None), []),
    ("GET /aussage/{id:nr}", "a claim on an older HTML text version", lambda w: (f"/aussage/{w.html}", None),
     []),
    ("POST /aussage/{id:nr}/pruefen", "", lambda w: (f"/aussage/{w.undecided}/pruefen", {
        "decision": "confirmed", "note": "trägt", "state": str(w.undecided_state)}), []),
    ("POST /aussage/{id:nr}/beleg", WITH, lambda w: (f"/aussage/{w.open}/beleg", {
        "doc": chosen(w, w.stored, w.s1), "quote": MARK_QUOTE}), []),
    ("POST /aussage/{id:nr}/beleg", WITHOUT, lambda w: (f"/aussage/{w.open}/beleg", {
        "doc": chosen(w, w.fresh, w.s2), "quote": SECOND_QUOTE}), []),
    ("POST /aussage/{id:nr}/nachpruefen", "", lambda w: (f"/aussage/{w.first}/nachpruefen", {}), []),
    ("POST /aussage/{id:nr}/nachpruefen", "a claim on an older HTML text version",
     lambda w: (f"/aussage/{w.html}/nachpruefen", {}), []),
    ("POST /sperren", "", lambda w: ("/sperren", {"kind": "claim", "id": str(w.spare), "claim": str(w.spare),
                                                  "reason": "privacy"}), []),
    ("POST /fall/{name}/woertlich", WITH, lambda w: (f"/fall/{CASE}/woertlich", {
        "doc": chosen(w, w.stored, w.s1), "quote": MARK_QUOTE, "kind": "quellenaussage"}), []),
    ("POST /fall/{name}/woertlich", WITHOUT, lambda w: (f"/fall/{CASE}/woertlich", {
        "doc": chosen(w, w.fresh, w.s2), "quote": SECOND_QUOTE, "kind": "quellenaussage"}), []),
    ("POST /fall/{name}/verlaufsaussage", f"the documents of the case: {WITH}",
     lambda w: (all_texts_stored(w), (f"/fall/{CASE}/verlaufsaussage", {
         "vorschrift": "§ 1", "fassung": fassung(w)}))[1], []),
    ("POST /fall/{name}/verlaufsaussage", f"the documents of the case: {WITHOUT}",
     lambda w: (f"/fall/{CASE}/verlaufsaussage", {"vorschrift": "§ 1", "fassung": fassung(w)}), []),
    ("GET /original/{rid}", "", lambda w: (f"/original/{w.stored.retrieval_id}", None), []),
    ("POST /schutzstufe", "", lambda w: ("/schutzstufe", {"level": "keine_externe_ki"}), []),
    ("POST /aussage/{id:nr}/verlauf", f"the documents of the case: {WITH}",
     lambda w: (all_texts_stored(w), (f"/aussage/{w.fact}/verlauf", {
         "vorschrift": "§ 1", "fassung": fassung(w)}))[1], []),
    ("POST /aussage/{id:nr}/verlauf", f"the documents of the case: {WITHOUT}",
     lambda w: (f"/aussage/{w.fact}/verlauf", {"vorschrift": "§ 1", "fassung": fassung(w)}), []),
    ("POST /aussage/{id:nr}/freigeben", "", lambda w: (f"/aussage/{w.hidden}/freigeben", {
        "bestaetigt": "ja", "note": "eigene Worte"}), []),
    ("GET /quellen", "", lambda w: ("/quellen", None), []),
    ("GET /quellen", "with a search", lambda w: ("/quellen?q=Kostendeckel&stand=text", None), []),
    ("POST /quellen", GAINS, lambda w: ("/quellen", {"titel": "Gutachten", "fall": CASE}, UPLOAD), []),
    ("GET /quellen/auftrag/{id}", "", start_text_job, []),
    ("GET /quelle/{rid}", WITH, lambda w: (f"/quelle/{w.stored.retrieval_id}", None), []),
    ("GET /quelle/{rid}", WITHOUT, lambda w: (f"/quelle/{w.fresh.retrieval_id}", None), []),
    ("GET /quelle/{rid}", "an HTML original with an older text version",
     lambda w: (f"/quelle/{w.page.retrieval_id}", None), []),
    ("POST /quelle/{rid}/verarbeiten", GAINS, lambda w: (f"/quelle/{w.fresh.retrieval_id}/verarbeiten", {}), []),
    ("POST /quelle/{rid}/aussage", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/aussage", {"text": "Der Verband will die Liste erweitern.", "fall": CASE,
                                                      "kind": "quellenaussage", "rendering": "sinngemaess",
                                                      "quote": MARK_QUOTE}), []),
    ("POST /quelle/{rid}/aussage", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/aussage", {"text": "Die Kosten sollen offengelegt werden.", "fall": CASE,
                                                     "kind": "quellenaussage", "rendering": "sinngemaess",
                                                     "quote": SECOND_QUOTE}), []),
    ("POST /quelle/{rid}/woertlich", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/woertlich", {"quote": MARK_QUOTE, "fall": CASE}), []),
    ("POST /quelle/{rid}/woertlich", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/woertlich", {"quote": SECOND_QUOTE, "fall": CASE}), []),
    ("POST /quelle/{rid}/beleg", WITH, lambda w: (
        f"/quelle/{w.stored.retrieval_id}/beleg", {"aussage": str(w.open), "quote": MARK_QUOTE}), []),
    ("POST /quelle/{rid}/beleg", WITHOUT, lambda w: (
        f"/quelle/{w.fresh.retrieval_id}/beleg", {"aussage": str(w.open), "quote": SECOND_QUOTE}), []),
    ("GET /textfassung/{id:nr}", "", lambda w: (f"/textfassung/{w.version}?von=0&bis=20", None), []),
    ("GET /pruefungen", "", lambda w: ("/pruefungen", None), []),
    ("GET /exporte", "", lambda w: ("/exporte", None), []),
    ("GET /dossiers", "", lambda w: ("/dossiers", None), []),
    ("GET /artikel", "", lambda w: ("/artikel", None), []),
    ("POST /artikel", "", lambda w: ("/artikel", {"slug": "kosten", "title": "Kosten", "kind": "artikel"}), []),
    ("POST /artikel-import", "", lambda w: ("/artikel-import", {"slug": "notiz", "tools": "", "kind": "notiz"},
                                            DRAFT), []),
    ("GET /artikel/{slug}", "", lambda w: ("/artikel/bericht", None), []),
    ("GET /artikel/{slug}/bearbeiten", "", lambda w: ("/artikel/entwurf/bearbeiten", None), []),
    ("POST /artikel/{slug}/speichern", "", lambda w: ("/artikel/entwurf/speichern", {
        "body": w.draft + "\nEin anderer Satz. {: .ueberleitung}\n", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/passage/{position:nr}", "", lambda w: ("/artikel/entwurf/passage/2", None), []),
    ("GET /artikel/{slug}/passage/{position:nr}", "a passage citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/passage/2", None), []),
    ("POST /artikel/{slug}/passage/{position:nr}/pruefen", "", lambda w: ("/artikel/entwurf/passage/3/pruefen",
                                                                          REVIEW), []),
    ("POST /artikel/{slug}/passage/{position:nr}/vorschlag", "", lambda w: (
        "/artikel/entwurf/passage/3/vorschlag", {"text": "Ein kurzer Satz. {: .ueberleitung}",
                                                 "basis_version": "2"}), []),
    ("POST /artikel/{slug}/kommentar", "", lambda w: ("/artikel/entwurf/kommentar", {
        "text": "Beleg fehlt", "position": "3", "basis_version": "2"}), []),
    ("POST /kommentar/{id:nr}/erledigt", "", lambda w: (f"/kommentar/{w.comment}/erledigt", {
        "back": "/artikel/entwurf/passage/3", "note": "erledigt"}), []),
    ("POST /vorschlag/{id:nr}/{decision:str}", "", lambda w: (f"/vorschlag/{w.proposal}/uebernehmen", {
        "slug": "entwurf", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/versionen", "", lambda w: ("/artikel/entwurf/versionen?a=1&b=2", None), []),
    ("POST /artikel/{slug}/wiederherstellen", "", lambda w: ("/artikel/entwurf/wiederherstellen", {
        "number": "1", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/status", "to review", lambda w: ("/artikel/entwurf/status", {
        "to": "in_review", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/status", f"approved, citing a quote of a document: {WITH}",
     lambda w: ("/artikel/bericht/status", STATUS), []),
    ("POST /artikel/{slug}/status", f"approved, citing a quote of a document: {WITHOUT}",
     lambda w: ("/artikel/neu/status", STATUS), []),
    ("POST /artikel/{slug}/status", f"approved, citing a Vorschrift of the Verlauf: {WITH}",
     lambda w: (all_texts_stored(w), ("/artikel/verlauf/status", STATUS))[1], []),
    ("POST /artikel/{slug}/status", f"approved, citing a Vorschrift of the Verlauf: {WITHOUT}",
     lambda w: ("/artikel/verlauf/status", STATUS), []),
    ("POST /artikel/{slug}/status", "approved, citing a claim on an older HTML text version",
     lambda w: ("/artikel/seite/status", {"to": "approved", "purpose": PURPOSE, "basis_version": "1"}), []),
    ("GET /artikel/{slug}/vorschau", "", lambda w: ("/artikel/fertig/vorschau", None), []),
    ("GET /artikel/{slug}/vorschau", "of an article citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/vorschau", None), []),
    ("GET /artikel/{slug}/arbeitsfassung.md", "", lambda w: ("/artikel/entwurf/arbeitsfassung.md?kommentare=ja",
                                                            None), []),
    ("GET /artikel/{slug}/export", "", lambda w: ("/artikel/fertig/export", None), []),
    ("GET /artikel/{slug}/export", "of an article citing a claim on an older HTML text version",
     lambda w: ("/artikel/webseite/export", None), []),
    ("POST /artikel/{slug}/export", "the job of the export", lambda w: ("/artikel/fertig/export", {
        "purpose": PURPOSE, "folder": "fertig-export", "basis_version": "1"}), []),
    ("POST /artikel/{slug}/export", "the job of the export, of an article citing a claim on an older HTML text "
                                    "version", lambda w: ("/artikel/webseite/export", {
                                        "purpose": PURPOSE, "folder": "webseite-export", "basis_version": "1"}),
     []),
    ("GET /artikel/{slug}/auftrag/{id}", "", start_preflight, []),
    ("POST /artikel/{slug}/uebernehmen", "", lambda w: ("/artikel/entwurf/uebernehmen", {
        "claim": str(w.public), "after": "2", "basis_version": "2"}), []),
    ("GET /artikel/{slug}/sammelpruefung", "", lambda w: ("/artikel/entwurf/sammelpruefung", None), []),
    ("POST /artikel/{slug}/sammelpruefung", "", lambda w: ("/artikel/entwurf/sammelpruefung", {
        "p3": "nein", "basis_version": "2"}), []),
    ("POST /artikel/{slug}/vorpruefung", "the job of the preflight", lambda w: ("/artikel/fertig/vorpruefung", {
        "purpose": PURPOSE, "basis_version": "1"}), []),
    ("POST /artikel/{slug}/vorpruefung", "the job of the preflight, of an article citing a claim on an older HTML "
                                         "text version", lambda w: ("/artikel/webseite/vorpruefung", {
                                             "purpose": PURPOSE, "basis_version": "1"}), []),
    ("GET /themen", "", lambda w: ("/themen", None), []),
    ("POST /themen", "", lambda w: ("/themen", {"kurzname": "rente", "titel": "Rente"}), []),
    ("GET /eintrag/{id:nr}", "", lambda w: (f"/eintrag/{w.topic}", None), []),
    ("POST /eintrag/{id:nr}/zuordnen", "", lambda w: (f"/eintrag/{w.topic}/zuordnen", {"art": "fall",
                                                                                         "wert": CASE}), []),
    ("POST /zuordnung/{link:nr}/entfernen", "", lambda w: (f"/zuordnung/{w.link}/entfernen", {
        "grund": "falsch zugeordnet", "zurueck": f"/eintrag/{w.topic}"}), []),
    ("POST /quelle/{rid}/thema", "", lambda w: (f"/quelle/{w.stored.retrieval_id}/thema", {
        "thema": str(w.topic)}), []),
    ("POST /quelle/{rid}/fall", "", lambda w: (f"/quelle/{w.stored.retrieval_id}/fall", {
        "zielfall": "ablage", "rolle": "hint"}), []),
    ("POST /quelle/{rid}/fall-entfernen", "", lambda w: (f"/quelle/{w.fresh.retrieval_id}/fall-entfernen", {
        "mitgliedsfall": CASE, "mitglied": str(w.member), "grund": "gehört nicht dazu"}), []),
    ("POST /aussage/{id:nr}/thema", "", lambda w: (f"/aussage/{w.public}/thema", {"thema": str(w.topic)}), []),
    ("POST /aussage/{id:nr}/widerspruch", "", lambda w: (f"/aussage/{w.public}/widerspruch", {
        "andere": str(w.own), "note": "Deckel ja oder nein"}), []),
    ("GET /recherche", "claims", lambda w: ("/recherche?q=Kostendeckel&was=aussagen", None), []),
    ("GET /recherche", "documents", lambda w: ("/recherche?q=Kostendeckel", None), []),
    ("GET /recherche/freigaben", "", lambda w: ("/recherche/freigaben", None), []),
    ("POST /recherche/freigabe", "", lambda w: ("/recherche/freigabe", {
        "bereich": w.other_workspace, "zweck": "Vergleich", "gueltig_bis": FUTURE}), []),
    ("POST /recherche/freigabe/{release}/widerrufen", "", lambda w: (
        f"/recherche/freigabe/{w.release}/widerrufen", {"grund": "beendet"}), []),
    ("GET /geteilt", "", lambda w: ("/geteilt", None), []),
    ("POST /aussage/{id:nr}/grundlage", "", lambda w: (f"/aussage/{w.own}/grundlage", {"teilung": w.received}),
     []),
    ("POST /grundlage/{basis:nr}/beenden", "", lambda w: (f"/grundlage/{w.basis}/beenden", {
        "grund": "nicht mehr nötig"}), []),
    ("POST /aussage/{id:nr}/grundlage/loesen", "", lambda w: (f"/aussage/{w.loose}/grundlage/loesen", {
        "grund": "eigener Beleg trägt"}), []),
    ("POST /aussage/{id:nr}/teilen", "", lambda w: (f"/aussage/{w.public}/teilen", {
        "zielbereich": "bibliothek", "zweck": PURPOSE}), []),
    ("POST /teilung/{share:nr}/widerrufen", "", lambda w: (f"/teilung/{w.given}/widerrufen", {
        "grund": "erledigt"}), []),
    ("GET /sammlungen", "", lambda w: ("/sammlungen", None), []),
    ("POST /sammlungen", "", lambda w: ("/sammlungen", {"slug": "reihe", "title": "Reihe", "kind": "dossier"}), []),
    ("GET /sammlung/{slug}", "", lambda w: ("/sammlung/band", None), []),
    ("GET /sammlung/{slug}", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/web", None), []),
    ("POST /sammlung/{slug}/speichern", "", lambda w: ("/sammlung/band/speichern", {
        "teile": "fertig:1\nbericht", "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/freigeben", "", lambda w: ("/sammlung/band/freigeben", {
        "purpose": PURPOSE, "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/freigeben", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/netz/freigeben", {"purpose": PURPOSE, "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/zurueckziehen", "", lambda w: ("/sammlung/heft/zurueckziehen", {
        "note": "überholt", "basis_version": "1"}), []),
    ("POST /sammlung/{slug}/export", "", lambda w: ("/sammlung/heft/export", {
        "purpose": PURPOSE, "basis_version": "1", "folder": "heft-export"}), []),
    ("POST /sammlung/{slug}/export", "an article in it cites a claim on an older HTML text version",
     lambda w: ("/sammlung/web/export", {"purpose": PURPOSE, "basis_version": "1", "folder": "web-export"}),
     []),
    ("GET /sammlung/{slug}/auftrag/{id}", "", start_collection_job, []),
    *requests_of_the_books(),                    # book projects (ADR-082)
    *requests_of_the_plans(),                    # organisations, dates and bills (ADR-085)
    *requests_of_the_tray(CASE, MARK_QUOTE),     # research orders and flowing texts (ADR-083, point 6)
]


def routes_of_the_app(tmp_path) -> set[str]:
    WorkspaceRegistry(tmp_path / "leer").create("fall", actor="jutta", purpose="test", protection="standard")
    app = create_app(Config(str(tmp_path / "leer"), "fall", "jutta", TOKEN))
    return {f"{method} {route.path}" for route in app.routes if isinstance(route, Route)
            for method in sorted(route.methods - {"HEAD"})}


def test_t13h_the_table_of_requests_names_every_route_of_the_app(tmp_path):
    """„Über alle Routen“: a route the app gets later fails here until a request for it stands in ``ASKS``."""
    assert {route for route, *_ in ASKS} == routes_of_the_app(tmp_path)


def _ids():
    return [pytest.param(route, special, request, id=f"{route} ({special})" if special else route, marks=mark)
            for route, special, request, mark in ASKS]


@pytest.mark.parametrize("route, special, request_of", _ids())
def test_t13h_no_request_of_the_redaktion_extracts_text(world, tmp_path, monkeypatch, route, special, request_of):
    """Neither the request itself nor a job it starts gains the text of an original (``Extractions``); the job
    „Text gewinnen“ alone may (and only as a job: never in the request that starts it). A request that needs
    the text of a document without a stored text version makes none either."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    made = request_of(world) if request_of not in (start_text_job, start_preflight, start_collection_job) \
        else (request_of(world, app, client), None)
    seen.finish()
    seen.forget()
    before = texts_made(world)
    address, fields, *files = made
    answer = send(app, client, route.split()[0], address, fields, *files)
    seen.finish()
    if special.endswith(WITHOUT):
        assert answer.status_code < 500, f"{route} answered {answer.status_code}"
    else:  # a request the Redaktion carries out, today and with K3a
        assert answer.status_code in (200, 303), f"{route} answered {answer.status_code}"
    allowed = {"job"} if special == GAINS else set()
    outside = [call for call in seen.extract if call[0] not in allowed]
    assert outside == [], f"{route} ({address}) gained text, (where, way): {outside}"
    if special.endswith(WITHOUT):
        assert texts_made(world) == before, "the request stored a text version"


@pytest.mark.parametrize("request_of, original", [
    (lambda w: ("/quellen", {"titel": "Gutachten", "fall": CASE}, UPLOAD), lambda w: digest(UPLOAD["datei"][1])),
    (lambda w: (f"/quelle/{w.fresh.retrieval_id}/verarbeiten", {}), lambda w: w.fresh.sha256)],
    ids=["an upload", "„Verarbeiten“"])
def test_t13h_the_job_text_gewinnen_makes_the_text_version(world, tmp_path, monkeypatch, request_of, original):
    """Holds today and must keep holding: the way to a text version in the Redaktion. The job extracts, the
    request that starts it does not, and afterwards the text version is stored."""
    app, client = redaktion(world, tmp_path)
    seen = Extractions(monkeypatch, app)
    address, fields, *files = request_of(world)
    answer = send(app, client, "POST", address, fields, *files)
    seen.finish()
    assert answer.status_code == 303 and answer.headers["location"].startswith("/quellen/auftrag/")
    assert seen.extract and {where for where, _ in seen.extract} == {"job"}
    [version] = knowledge_of(world.root).text_versions_of(original(world))
    assert not version["superseded"]


def forbid_extraction(monkeypatch) -> Extractions:
    """From here on gaining the text of an original fails, at every name the product holds ``text_of`` under, and
    every attempt is recorded (``Extractions``, installed over the failing function)."""
    def text_of(*args, **kwargs):
        raise OSError("this test forbids gaining text")
    for module, name in holders_of(source_text.text_of):
        monkeypatch.setattr(sys.modules[module], name, text_of)
    return Extractions(monkeypatch)


def test_t13_with_a_valid_stored_text_version_nothing_extracts_again(world, tmp_path, monkeypatch, capsys):
    """One guard over the ways to a text (holds with K3a; the parts are shown one by one in T13 (a), (b), (h)):
    with a valid text version stored, neither a request of the Redaktion (the page of a claim with an older
    HTML quote, a new quote, a verbatim claim, the job „Text gewinnen“ started again) nor today's check and
    ``text prepare`` on the command line nor ``prepare_text`` gains the text again. Gaining text **fails** here,
    so a call nobody watched would show as a refusal too. The last lines show the trap is set: a document
    without a stored text version cannot get one."""
    from open_intelligence.knowledge import cli as knowledge_cli
    knowledge = knowledge_of(world.root)
    app, client = redaktion(world, tmp_path)
    seen = forbid_extraction(monkeypatch)
    seen._watch_jobs(monkeypatch, app)
    assert ("open_intelligence.comparison.run", "text_of") in seen.held_by
    rows = {o.sha256: rows_of(knowledge, o.sha256) for o in (world.stored, world.page, world.fresh)}
    todays = rows[world.page.sha256][-1]
    files = text_files(knowledge)

    # the Redaktion: the page of a claim (today's check of its older HTML quote), a new quote, a verbatim claim
    shown = client.get(f"/aussage/{world.html}")
    assert shown.status_code == 200 and "Heutige Prüfung nicht möglich" not in shown.text
    assert "aktuelle Textfassung fehlt" not in shown.text and "Neu zu belegen" not in shown.text
    assert send(app, client, "POST", f"/aussage/{world.open}/beleg",
                {"doc": chosen(world, world.stored, world.s1), "quote": MARK_QUOTE}).status_code == 303
    [added] = knowledge.evidence(world.open)
    assert added["quote_status"] == "verified" and added["text_version"] == rows[world.stored.sha256][-1]["id"]
    assert send(app, client, "POST", f"/quelle/{world.stored.retrieval_id}/woertlich",
                {"quote": MARK_QUOTE, "fall": CASE}).status_code == 303
    # the job „Text gewinnen“ for a document that has its text version: it finds the stored one
    assert send(app, client, "POST", f"/quelle/{world.page.retrieval_id}/verarbeiten").status_code == 303
    seen.finish()
    assert [job.error for job in seen.jobs] == [None]

    # the command line: today's check of the older quote, and ``text prepare``
    common = ["--workspace", "fall", "--actor", "jutta", "--store", str(world.root)]
    capsys.readouterr()
    assert knowledge_cli.main(["show", str(world.html), *common]) == 0
    out = capsys.readouterr().out
    assert "Heutige Prüfung nicht möglich" not in out and "Neu zu belegen" not in out
    status = knowledge_of(world.root).status(world.html)
    assert (status["quote"], status["quote_today"], status["usable"]) == ("verified", {}, True)
    assert knowledge_cli.main(["text", "prepare", world.page.sha256, *common]) == 0
    # ``prepare_text``: of the command line and of the Redaktion
    for store in (knowledge_of(world.root), as_the_redaktion(world.root)):
        assert store.prepare_text(world.page.sha256, actor="jutta")["id"] == todays["id"]
        assert store.prepare_text(world.stored.sha256, actor="jutta")["id"] == rows[world.stored.sha256][-1]["id"]

    assert seen.extract == [], f"text was gained again, (where, way): {seen.extract}"
    assert {sha: rows_of(knowledge, sha) for sha in rows} == rows and text_files(knowledge) == files

    # the trap is set: where no text version is stored, gaining is tried and fails
    with pytest.raises(KnowledgeError, match="no text for .*this test forbids gaining text"):
        knowledge_of(world.root).prepare_text(world.fresh.sha256, actor="jutta")
    assert len(seen.extract) == 1 and rows_of(knowledge, world.fresh.sha256) == []


# -- T13 (a) to (f) and (i) to (l): the contract of a reused text version (4.8) ----------------------------
#
# These tests use small stores of their own (``root``) or a copy of the prepared one (``world``). A knowledge
# store "of the command line" is a plain ``KnowledgeStore`` (``knowledge_of``): it may gain the text of an
# original that has no stored text version, as before. A knowledge store "of the Redaktion" is the one a
# request of the Redaktion builds (``as_the_redaktion``): it gains nothing; only ``prepare_text`` (the job
# „Text gewinnen“) makes a text version there.

@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    for name in ("fall", "anderer"):
        WorkspaceRegistry(root).create(name, actor="jutta", purpose="test", protection="standard")
    return root


def as_the_redaktion(root, workspace: str = "fall") -> KnowledgeStore:
    """The knowledge store as every request and job of the Redaktion builds it (``redaktion.app._stores``)."""
    return _stores(Config(str(root), workspace, "jutta", TOKEN))[2]


def a_claim(knowledge, text: str = "Der Verband fordert einen Deckel.") -> int:
    return knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta")


def rows_of(knowledge, sha256: str) -> list[dict]:
    """Every text version row of an original, oldest first: blocked and deleted ones too."""
    with knowledge._db() as db:
        return [dict(row) for row in db.execute("SELECT * FROM text_versions WHERE original_sha256 = ? ORDER BY id",
                                                (sha256,))]


def ids_of(knowledge, sha256: str) -> list[int]:
    return [row["id"] for row in rows_of(knowledge, sha256)]


def later_version(knowledge, earlier: dict, text: str) -> dict:
    """A further text version with the key of ``earlier`` (original, field, form) and another text, as another
    version of the tool made it. Stored directly: no call of the store makes a second one of a key on demand."""
    sha = digest(text.encode("utf-8"))
    knowledge._write_text(text, sha)
    with knowledge._transaction() as db:
        db.execute("INSERT INTO text_versions (sha256, original_sha256, retrieval_id, pointer, representation, tool, "
                   "tool_version, chars, pages, created_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (sha, earlier["original_sha256"], earlier["retrieval_id"], earlier["pointer"],
                    earlier["representation"], earlier["tool"], "another version of the tool", len(text), None,
                    earlier["created_at"], "jutta"))
    return rows_of(knowledge, earlier["original_sha256"])[-1]


def forget_todays_text(knowledge, sha256: str) -> None:
    """The store as one made before K3a is: today's text of an HTML original was gained inside the request that
    needed it and never stored. Its text version (no evidence rests on it) and its file are taken away."""
    with knowledge._transaction() as db:
        rows = db.execute("SELECT id, sha256 FROM text_versions WHERE original_sha256 = ? AND representation = ?",
                          (sha256, source_text.HTML_TEXT)).fetchall()
        assert rows, "no text version of today's form to forget"
        db.execute("DELETE FROM text_versions WHERE original_sha256 = ? AND representation = ?",
                   (sha256, source_text.HTML_TEXT))
    for row in rows:
        knowledge._text_path(row["sha256"]).unlink()


class Writes:
    """Every write transaction a knowledge store begins while this is installed (``begun``: the database of
    each), and how often the text of an original was gained while one was open (``gained_inside``)."""

    def __init__(self, monkeypatch, seen: Extractions):
        self.begun, self.gained_inside = [], 0
        real = KnowledgeStore._transaction

        @contextmanager
        def watched(store):
            self.begun.append(store.path)
            before = len(seen.extract)
            try:
                with real(store) as db:
                    yield db
            finally:
                self.gained_inside += len(seen.extract) - before
        monkeypatch.setattr(KnowledgeStore, "_transaction", watched)

    def into(self, knowledge) -> int:
        return sum(1 for path in self.begun if path == knowledge.path)


def text_files(knowledge) -> dict:
    return {path.name: path.read_bytes() for path in sorted(knowledge.texts.iterdir())} \
        if knowledge.texts.is_dir() else {}


HEAD_ONLY = ('<!doctype html><html lang="de"><head><meta charset="utf-8"><title>Verband fordert Abschaffung</title>'
             '</head><body><p>Der Verband fordert <a href="/d">einen Deckel</a>.</p></body></html>').encode()


def html_original(root, content: bytes = PAGE):
    record = OriginalRecord(content, "sec", "document", "seite.html", "https://example.test/seite.html",
                            "https://example.test/seite.html", "2026-11-24T10:00:00+00:00", "text/html", 200, {})
    return context(root, None).originals().put(record, restrictions=public_restrictions(),
                                               authority=AUTHORITY).retrieval


def html_claim(root, workspace: str = "fall", *, todays: bool, content: bytes = PAGE,
               quote: str = "Der Verband fordert", confirmed: bool = True) -> SimpleNamespace:
    """A claim whose one quote rests on an **older** text version of an HTML original (its page source, as text
    versions of HTML were made before the HTML text extraction). ``todays``: today's text version of the
    original is stored beside it. ``confirmed``: a person confirmed the claim, so it is usable while today's
    check of its quote passes."""
    page = html_original(root, content)
    knowledge = knowledge_of(root, workspace)
    claim = a_claim(knowledge)
    with pytest.MonkeyPatch.context() as earlier:
        earlier.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
        added = knowledge.add_quote(claim, sha256=page.sha256, quote=quote, actor="jutta")
    assert added["status"] == "verified"
    assert knowledge.text_version(added["text_version"])["representation"] == source_text.PAGE_SOURCE
    if todays:
        assert knowledge.prepare_text(page.sha256, actor="jutta")["representation"] == source_text.HTML_TEXT
    if confirmed:
        knowledge.assess(claim, decision="confirmed", note="geprüft", actor="jutta",
                         state=knowledge.status(claim)["state"])
        assert knowledge.status(claim)["usable"]
    return SimpleNamespace(knowledge=knowledge, claim=claim, page=page, evidence=added["evidence"],
                           old=added["text_version"])


# -- (a) several text versions of one key: the one made last ------------------------------------------------

LATER = " Nachtrag der späteren Werkzeugversion."


def test_t13a_of_several_text_versions_of_one_key_the_one_made_last_is_used(root, monkeypatch):
    """Two text versions of the same original, field and form. Today's tool would give the text of the first;
    a new quote is looked up in the one made last all the same, and ``prepare_text`` finds that one."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    first = knowledge.prepare_text(original.sha256, actor="jutta")
    last = later_version(knowledge, first, STATEMENT + LATER)
    claim = a_claim(knowledge)
    seen = Extractions(monkeypatch)
    added = knowledge.add_quote(claim, sha256=original.sha256, quote=LATER.strip(), actor="jutta")
    assert (added["status"], added["text_version"]) == ("verified", last["id"])
    assert seen.extract == []
    assert knowledge.prepare_text(original.sha256, actor="jutta")["id"] == last["id"]
    assert ids_of(knowledge, original.sha256) == [first["id"], last["id"]] and seen.extract == []


def test_t13a_a_source_mark_is_resolved_in_the_text_version_made_last(world, monkeypatch):
    knowledge = knowledge_of(world.root)
    [first] = rows_of(knowledge, world.stored.sha256)
    last = later_version(knowledge, first, STATEMENT + LATER)
    spec = f'{world.s1} > "{LATER.strip()}"'
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, LATER.strip()), CASE)
    assert obstacles == [], obstacles
    assert (resolved[spec]["text_sha256"], resolved[spec]["tool_version"]) == (last["sha256"], last["tool_version"])


# -- (b) an older HTML text version -------------------------------------------------------------------------

def test_t13b_in_the_redaktion_an_older_html_text_version_never_stands_in_for_todays(root, monkeypatch):
    """Only the older text version (the page source) is stored. A new quote is not looked up in it: without
    today's text version the Redaktion refuses the quote, gains nothing and stores nothing."""
    made = html_claim(root, todays=False)
    other = a_claim(made.knowledge, "Noch eine Aussage.")
    seen = Extractions(monkeypatch)
    with pytest.raises(KnowledgeError, match="no text version"):
        as_the_redaktion(root).add_quote(other, sha256=made.page.sha256, quote="Der Verband fordert", actor="jutta")
    assert seen.extract == [] and ids_of(made.knowledge, made.page.sha256) == [made.old]
    assert made.knowledge.evidence(other) == []


def test_t13b_a_new_quote_gets_todays_text_version_and_the_older_quotes_stay_valid(root):
    """Holds today and must keep holding (the command line gains as before): a new quote of an HTML original
    rests on today's text version, a text version of its own; the older one and its quote stay as they are."""
    made = html_claim(root, todays=False)
    other = a_claim(made.knowledge, "Noch eine Aussage.")
    added = made.knowledge.add_quote(other, sha256=made.page.sha256, quote="Der Verband fordert einen Deckel",
                                     actor="jutta")
    new = made.knowledge.text_version(added["text_version"])
    assert added["status"] == "verified" and new["id"] != made.old
    assert new["representation"] == source_text.HTML_TEXT
    [old] = [e for e in made.knowledge.evidence(made.claim) if e["id"] == made.evidence]
    assert old["text_version"] == made.old and old["invalidated"] is None
    assert made.knowledge.verify(made.claim, actor="jutta")[0]["result"] == "ok"
    assert made.knowledge.status(made.claim)["usable"]


def test_t13b_todays_check_of_an_older_quote_reads_the_stored_html_text_version(root, monkeypatch):
    """Today's text version is stored. The check of the older quote reads it and gains nothing: a tool that
    would give another text today changes nothing."""
    made = html_claim(root, todays=True)
    gained = []

    def changed_tool(retrieval, content, pointer=None):
        gained.append(retrieval.sha256)
        return "Heute gäbe das Werkzeug einen ganz anderen Text.", source_text.HTML_TEXT
    monkeypatch.setattr(source_text, "text_of", changed_tool)
    status = made.knowledge.status(made.claim)
    assert (status["quote"], status["quote_today"]) == ("verified", {})
    assert status["usable"] and gained == []


def test_t13b_a_quote_that_is_not_in_the_stored_html_text_version_needs_a_new_check(root, monkeypatch):
    """The older quote stands only in the head of the page. Today's stored text version does not hold it: the
    quote is to be given anew (``recheck``), and that is read from the stored text version, not gained."""
    made = html_claim(root, todays=True, content=HEAD_ONLY, quote="Verband fordert Abschaffung", confirmed=False)
    seen = Extractions(monkeypatch)
    status = made.knowledge.status(made.claim)
    assert status["quote"] == "recheck" and status["quote_today"][made.evidence]["state"] == "recheck"
    assert seen.extract == []


def test_t13b_in_the_redaktion_an_older_quote_without_todays_stored_text_version_is_unavailable(root, monkeypatch):
    """4.9: the status of a claim gains no text in the Redaktion. Until the job „Text gewinnen“ has made today's
    text version, the older quote is ``unavailable`` and the claim is not usable (fail closed)."""
    made = html_claim(root, todays=False)
    seen = Extractions(monkeypatch)
    status = as_the_redaktion(root).status(made.claim)
    assert status["quote"] == "unavailable" and not status["usable"]
    assert status["quote_today"][made.evidence]["state"] == "unavailable"
    assert seen.extract == [] and ids_of(made.knowledge, made.page.sha256) == [made.old]
    as_the_redaktion(root).prepare_text(made.page.sha256, actor="jutta")      # what the job does
    seen.forget()
    status = as_the_redaktion(root).status(made.claim)
    assert status["quote"] == "verified" and status["usable"] and seen.extract == []


def test_t13b_on_the_command_line_todays_text_is_gained_for_the_check_and_not_stored(root, monkeypatch):
    """Holds today and must keep holding (4.9: the command line gains as before)."""
    made = html_claim(root, todays=False)
    seen = Extractions(monkeypatch)
    assert made.knowledge.status(made.claim)["quote"] == "verified"
    assert len(seen.extract) == 1 and ids_of(made.knowledge, made.page.sha256) == [made.old]


# -- (c) the text version that counts is blocked ------------------------------------------------------------

def changed_tool(monkeypatch) -> None:
    """Today's tool gives another text than the stored one: gained anew, it would be another text version."""
    monkeypatch.setattr(source_text, "text_of",
                        lambda r, c, p=None: ("Neu gewonnen: " + c.decode("utf-8"), source_text.PAGE_SOURCE))


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_t13c_a_blocked_text_version_is_an_error_and_no_other_is_made(root, monkeypatch, delete):
    """Holds today (a blocked text version blocks its original for the scope) and must keep holding with the
    reuse: no quote, no ``prepare_text``, and no new text version that would get around the block."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    claim = a_claim(knowledge)
    knowledge.block("text_version", version["id"], reason="privacy", actor="jutta", delete=delete)
    changed_tool(monkeypatch)
    for store in (knowledge, as_the_redaktion(root)):
        with pytest.raises(KnowledgeError, match="blocked"):
            store.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
        with pytest.raises(KnowledgeError, match="blocked"):
            store.prepare_text(original.sha256, actor="jutta")
    assert ids_of(knowledge, original.sha256) == [version["id"]] and knowledge.evidence(claim) == []


def test_t13c_a_blocked_last_text_version_is_never_replaced_by_an_earlier_one(root, monkeypatch):
    """Holds today and must keep holding: the text version made last is blocked, an earlier one of the same key
    is not. Nothing falls back to the earlier one."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    first = knowledge.prepare_text(original.sha256, actor="jutta")
    last = later_version(knowledge, first, STATEMENT + LATER)
    knowledge.block("text_version", last["id"], reason="privacy", actor="jutta")
    claim = a_claim(knowledge)
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    assert ids_of(knowledge, original.sha256) == [first["id"], last["id"]] and knowledge.evidence(claim) == []


def test_t13c_a_block_of_the_public_area_holds_for_the_text_version_of_a_workspace(root, monkeypatch):
    """Holds today and must keep holding: the public area blocks the text of its original; the workspace's own
    stored text version of that original is no way around it."""
    original = put(root, "Amtlich: " + STATEMENT, "amtlich.txt", None)
    knowledge, public = knowledge_of(root), knowledge_of(root, None)
    own = knowledge.prepare_text(original.sha256, actor="jutta")
    public.block("text_version", public.prepare_text(original.sha256, actor="jutta")["id"], reason="privacy",
                 actor="jutta")
    claim = a_claim(knowledge)
    changed_tool(monkeypatch)
    with pytest.raises(KnowledgeError, match="blocked"):
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    assert ids_of(knowledge, original.sha256) == [own["id"]] and knowledge.evidence(claim) == []


# -- (d) the file of the text version is missing, a link, or has another SHA-256 ---------------------------

DAMAGES = ["missing", "a link", "another SHA-256"]


def damage(path, how: str, tmp_path) -> None:
    if how == "missing":
        path.unlink()
    elif how == "a link":           # a link to a file with exactly the stored text
        elsewhere = tmp_path / "anderswo.txt"
        path.rename(elsewhere)
        path.symlink_to(elsewhere)
    else:
        path.write_bytes(b"Etwas anderes als der gespeicherte Text.")


def state_of(path):
    return ("link", os.readlink(path)) if path.is_symlink() else path.read_bytes() if path.exists() else None


@pytest.mark.parametrize("how", DAMAGES)
def test_t13d_a_damaged_text_file_is_an_error_and_nothing_is_made_anew(root, tmp_path, monkeypatch, how):
    """The stored text version is damaged. A quote and ``prepare_text`` say so; nothing is gained, the file is
    not written again, no other text version is made, nothing is stored."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    path = knowledge._text_path(version["sha256"])
    damage(path, how, tmp_path)
    before = state_of(path)
    claim = a_claim(knowledge)
    seen = Extractions(monkeypatch)
    with pytest.raises(KnowledgeError, match=f"text version {version['id']}"):
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    with pytest.raises(KnowledgeError, match=f"text version {version['id']}"):
        knowledge.prepare_text(original.sha256, actor="jutta")
    assert seen.extract == [] and state_of(path) == before
    assert ids_of(knowledge, original.sha256) == [version["id"]] and knowledge.evidence(claim) == []


@pytest.mark.parametrize("how", DAMAGES)
def test_t13d_todays_check_does_not_replace_a_damaged_html_text_version(root, tmp_path, monkeypatch, how):
    made = html_claim(root, todays=True)
    todays = rows_of(made.knowledge, made.page.sha256)[-1]
    damage(made.knowledge._text_path(todays["sha256"]), how, tmp_path)
    seen = Extractions(monkeypatch)
    status = made.knowledge.status(made.claim)
    assert status["quote"] == "unavailable" and not status["usable"]
    assert f"text version {todays['id']}" in status["quote_today"][made.evidence]["detail"]
    assert seen.extract == [] and len(rows_of(made.knowledge, made.page.sha256)) == 2


@pytest.mark.parametrize("how", DAMAGES)
def test_t13d_a_source_mark_of_a_document_with_a_damaged_text_version_is_an_obstacle(world, tmp_path, monkeypatch,
                                                                                    how):
    knowledge = knowledge_of(world.root)
    [version] = rows_of(knowledge, world.stored.sha256)
    damage(knowledge._text_path(version["sha256"]), how, tmp_path)
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s1, MARK_QUOTE), CASE)
    assert resolved == {} and len(obstacles) == 1 and f"text version {version['id']}" in obstacles[0]
    assert seen.extract == []


@pytest.mark.parametrize("how", DAMAGES)
def test_t13d_the_check_of_a_stored_quote_reports_a_damaged_text_file(root, tmp_path, how):
    """Holds today and must keep holding (``knowledge show --verify``): the check of a stored quote reports the
    damaged file and passes nothing."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    claim = a_claim(knowledge)
    added = knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    damage(knowledge._text_path(knowledge.text_version(added["text_version"])["sha256"]), how, tmp_path)
    [outcome] = knowledge.verify(claim, actor="jutta")
    assert outcome["result"] == "unavailable" and f"text version {added['text_version']}" in outcome["detail"]


# 4.8: „eine beschädigte Datei wird gemeldet, für ``knowledge verify`` und ``prepare_text``“. ``prepare_text`` is
# tested above; these are the tests of ``knowledge verify`` (``KnowledgeStore.verify_store``).

TOLD = {"missing": "is missing", "a link": "is a link", "another SHA-256": "does not match its SHA-256"}


def text_problems(report: dict) -> list[str]:
    return [problem for problem in report["problems"] if "text version" in problem]


@pytest.mark.parametrize("how", DAMAGES)
def test_t13d_knowledge_verify_reports_a_damaged_text_file(root, tmp_path, monkeypatch, capsys, how):
    """``knowledge verify`` names the text version whose file is missing, a link or has another SHA-256, with the
    reason. It reads only: nothing is gained, no write transaction begun, the file and the rows stay as they are."""
    from open_intelligence import cli_common
    from open_intelligence.knowledge import cli as knowledge_cli
    original = put(root, STATEMENT, "stellungnahme.txt")
    other = put(root, SECOND, "zweites.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    intact = knowledge.prepare_text(other.sha256, actor="jutta")
    assert knowledge.verify_store()["problems"] == []
    path = knowledge._text_path(version["sha256"])
    damage(path, how, tmp_path)
    before, tables, files = state_of(path), table_digests(knowledge.path), sorted(os.listdir(knowledge.texts))
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    problems = knowledge.verify_store()["problems"]
    assert len(problems) == 1, problems
    assert f"text version {version['id']} " in problems[0] and TOLD[how] in problems[0]
    assert original.sha256[:12] in problems[0] and f"text version {intact['id']} " not in problems[0]
    assert STATEMENT[:20] not in problems[0]                       # the reason, never the text
    verify = ["verify", "--workspace", "fall", "--actor", "jutta", "--store", str(root)]
    assert knowledge_cli.main(verify) == cli_common.PARTIAL
    shown = capsys.readouterr().out
    assert "PROBLEME:" in shown and problems[0] in shown
    assert seen.extract == [] and writes.begun == []
    assert state_of(path) == before and table_digests(knowledge.path) == tables
    assert sorted(os.listdir(knowledge.texts)) == files


@pytest.mark.parametrize("delete", [False, True], ids=["blocked", "deleted"])
def test_t13d_knowledge_verify_reports_no_text_file_of_a_blocked_or_deleted_text_version(root, delete):
    """A deleted text version has no file any more, on purpose (``block`` with ``delete``); a blocked one is not
    read at all. Neither is a problem of the store."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    path = knowledge._text_path(version["sha256"])
    knowledge.block("text_version", version["id"], reason="privacy", actor="jutta", delete=delete)
    if delete:
        assert not path.exists()
    else:
        path.unlink()
    assert text_problems(knowledge.verify_store()) == []


def test_t13d_knowledge_verify_reports_no_text_file_removed_with_its_deleted_original(root):
    """The original was deleted and ``prune`` removed what was derived from it: the text version is marked deleted
    and its file is gone on purpose."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    context(root, "fall").originals().delete(original.retrieval_id, authority=AUTHORITY)
    knowledge.prune(actor="jutta", apply=True)
    assert not knowledge._text_path(version["sha256"]).exists()
    assert knowledge.text_version(version["id"])["blocked"] == "deleted"
    assert text_problems(knowledge.verify_store()) == []


# -- (e) the original may not be read any more ---------------------------------------------------------------

@pytest.mark.parametrize("gone", ["its permission was withdrawn", "it was deleted", "the public area blocked it"])
def test_t13e_a_stored_text_version_opens_no_original_that_may_not_be_read(root, monkeypatch, gone):
    """Holds today and must keep holding with the reuse: the original is read and checked at every use
    (``_original``), so a stored text version of it is of no use once it may not be read."""
    rules = FixedRules()
    knowledge = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), EVERYTHING)
    original = put(root, STATEMENT, "stellungnahme.txt", None if "public" in gone else "fall")
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    claim = a_claim(knowledge)
    if gone == "its permission was withdrawn":
        rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))  # not PERSIST
    elif gone == "it was deleted":
        context(root, "fall").originals().delete(original.retrieval_id, authority=AUTHORITY)
    else:
        public = knowledge_of(root, None)
        public.block("text_version", public.prepare_text(original.sha256, actor="jutta")["id"], reason="privacy",
                     actor="jutta")
    seen = Extractions(monkeypatch)
    with pytest.raises((KnowledgeError, StoreError, source_text.OriginalError)):
        knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    with pytest.raises((KnowledgeError, StoreError, source_text.OriginalError)):
        knowledge.prepare_text(original.sha256, actor="jutta")
    assert seen.extract == [] and knowledge.evidence(claim) == []
    assert ids_of(knowledge, original.sha256) == [version["id"]]


# -- (f) the field of a JSON original ------------------------------------------------------------------------

FIELD = "Erster Teil der Akte: Der Verband fordert einen Kostendeckel für alle Depots im Land."
ANNEX = "Anhang der Akte: Die Verwaltungskosten sollen jedes Jahr vollständig veröffentlicht werden."


def json_original(root):
    content = json.dumps({"text": FIELD, "anhang": ANNEX}, ensure_ascii=False).encode("utf-8")
    record = OriginalRecord(content, LOCAL_FILE, "document", "akte.json", "https://example.test/akte.json",
                            "https://example.test/akte.json", "2026-11-24T10:00:00+00:00", "application/json", 200,
                            {})
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=AUTHORITY).retrieval


def test_t13f_every_field_of_a_json_original_has_its_own_text_version(root, monkeypatch):
    """The text versions of two fields of one original are stored. A quote is looked up in the text version of
    the field it names (none: the default field), never in that of another field, and nothing is gained."""
    original = json_original(root)
    knowledge = knowledge_of(root)
    annex = knowledge.prepare_text(original.sha256, actor="jutta", pointer="/anhang")
    default = knowledge.prepare_text(original.sha256, actor="jutta")
    assert (annex["representation"], default["representation"]) == ("JSON field /anhang", "JSON field /text")
    assert (annex["pointer"], default["pointer"]) == ("/anhang", "") and annex["id"] != default["id"]
    claim = a_claim(knowledge)
    seen = Extractions(monkeypatch)
    ask = dict(sha256=original.sha256, actor="jutta")
    in_annex = knowledge.add_quote(claim, quote="Verwaltungskosten sollen jedes Jahr", pointer="/anhang", **ask)
    in_default = knowledge.add_quote(claim, quote="Kostendeckel für alle Depots", **ask)
    elsewhere = knowledge.add_quote(claim, quote="Verwaltungskosten sollen jedes Jahr", **ask)
    assert (in_annex["status"], in_annex["text_version"]) == ("verified", annex["id"])
    assert (in_default["status"], in_default["text_version"]) == ("verified", default["id"])
    assert (elsewhere["status"], elsewhere["text_version"]) == ("not_found", default["id"])
    assert seen.extract == [] and ids_of(knowledge, original.sha256) == [annex["id"], default["id"]]


def test_t13f_the_text_version_of_another_field_never_stands_in(root, monkeypatch):
    """Only the text version of the field ``/anhang`` is stored. In the Redaktion a quote of the default field
    is refused (no text version of it), not looked up in the other field's text and not gained."""
    original = json_original(root)
    knowledge = knowledge_of(root)
    annex = knowledge.prepare_text(original.sha256, actor="jutta", pointer="/anhang")
    claim = a_claim(knowledge)
    seen = Extractions(monkeypatch)
    with pytest.raises(KnowledgeError, match="no text version"):
        as_the_redaktion(root).add_quote(claim, sha256=original.sha256, quote="Kostendeckel für alle Depots",
                                         actor="jutta")
    assert seen.extract == [] and ids_of(knowledge, original.sha256) == [annex["id"]]
    assert knowledge.evidence(claim) == []


# -- (g) once more: the command line ------------------------------------------------------------------------

def test_t13g_on_the_command_line_a_mark_of_a_document_without_a_text_version_is_resolved_as_before(world,
                                                                                                    monkeypatch):
    """Holds today and must keep holding (4.9: the command line gains as before): the text is gained for the
    mark and no text version is stored for it."""
    knowledge = knowledge_of(world.root)
    spec = f'{world.s2} > "{SECOND_QUOTE}"'
    seen = Extractions(monkeypatch)
    resolved, obstacles = marks.resolve(knowledge, body_citing(world.s2, SECOND_QUOTE), CASE)
    assert obstacles == [] and resolved[spec]["text_sha256"] == digest(SECOND.encode("utf-8"))
    assert len(seen.extract) == 1 and knowledge.text_versions_of(world.fresh.sha256) == []


# -- (i) reextract --------------------------------------------------------------------------------------------

def test_t13i_reextract_gains_anew_with_todays_tool_and_stores_nothing(root, monkeypatch):
    """Holds today and must keep holding: ``reextract`` is the one call that always gains. It compares what
    today's tool gives with the stored text version and stores nothing."""
    original = put(root, STATEMENT, "stellungnahme.txt")
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    files, digests = text_files(knowledge), table_digests(knowledge.path)
    seen = Extractions(monkeypatch)
    assert knowledge.reextract(version["id"]) == {"same": True, "sha256": version["sha256"],
                                                  "tool_version": version["tool_version"]}
    assert len(seen.extract) == 1
    changed_tool(monkeypatch)
    again = knowledge.reextract(version["id"])
    assert again["same"] is False and again["sha256"] == digest(("Neu gewonnen: " + STATEMENT).encode("utf-8"))
    assert text_files(knowledge) == files and table_digests(knowledge.path) == digests
    assert ids_of(knowledge, original.sha256) == [version["id"]]


# -- (j) scopes that are only read ----------------------------------------------------------------------------

def test_t13j_a_store_that_is_only_read_gains_no_text_and_writes_nothing(root, monkeypatch):
    """``KnowledgeStore(read_only=True)``: today's text version of the HTML original is not stored. The older
    quote is ``unavailable``, the claim not usable; nothing is gained, no write transaction is begun, the
    database and the folder of text versions are as before."""
    made = html_claim(root, todays=False)
    files, digests = text_files(made.knowledge), table_digests(made.knowledge.path)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    reader = KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True)
    status = reader.status(made.claim)
    assert status["quote"] == "unavailable" and not status["usable"]
    assert status["quote_today"][made.evidence]["state"] == "unavailable"
    assert reader.usable_claims([made.claim]) == []
    assert seen.extract == [] and writes.begun == []
    assert text_files(made.knowledge) == files and table_digests(made.knowledge.path) == digests


def test_t13j_a_store_that_is_only_read_reads_the_stored_text_version(root, monkeypatch):
    made = html_claim(root, todays=True)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    reader = KnowledgeStore(context(root, "fall"), EVERYTHING, read_only=True)
    assert reader.status(made.claim)["usable"] and [c["id"] for c in reader.usable_claims([made.claim])] == [
        made.claim]
    assert seen.extract == [] and writes.begun == []


def test_t13j_a_share_whose_claim_needs_a_text_that_is_not_stored_is_unavailable(root, monkeypatch):
    """Teilung: the sharing workspace is read only. Its claim rests on an older HTML text version and today's
    is not stored there (a store from before K3a). The share is ``unavailable`` in the target; nothing is
    gained and nothing written in the sharing workspace."""
    made = html_claim(root, "anderer", todays=True)
    made.knowledge.share([made.claim], "fall", purpose=PURPOSE, actor="jutta")
    forget_todays_text(made.knowledge, made.page.sha256)
    files, digests = text_files(made.knowledge), table_digests(made.knowledge.path)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    [received] = shared.received(context(root, "fall"), EVERYTHING)
    assert received["status"] == shared.UNAVAILABLE and received["claim"] is None and received["evidence"] == []
    assert seen.extract == [] and writes.into(made.knowledge) == 0
    assert text_files(made.knowledge) == files and table_digests(made.knowledge.path) == digests


@pytest.mark.parametrize("todays, shown", [(False, 0), (True, 1)],
                         ids=["today's text version is not stored", "today's text version is stored"])
def test_t13j_the_research_view_gains_no_text_in_a_released_workspace(root, monkeypatch, todays, shown):
    """Recherche: the released workspace is read only. A claim there that needs today's text of an HTML
    original is shown only if that text version is stored there; nothing is gained, nothing written there."""
    made = html_claim(root, "anderer", todays=todays)
    topic = made.knowledge.add_topic("kosten", title="Kosten", actor="jutta")
    made.knowledge.assign(topic, "claim", str(made.claim), actor="jutta")
    ResearchReleases(root).create(["fall", "anderer"], purpose="Vergleich der Positionen", valid_until=FUTURE,
                                  actor="jutta")
    files, digests = text_files(made.knowledge), table_digests(made.knowledge.path)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    found = research.claims(context(root, "fall"), EVERYTHING, person="jutta", topic="thema:kosten")
    assert len(found["results"]) == shown, found["results"]
    assert seen.extract == [] and writes.into(made.knowledge) == 0
    assert text_files(made.knowledge) == files and table_digests(made.knowledge.path) == digests


def test_t13j_the_check_of_a_foreign_text_gains_nothing_and_writes_nothing(root, monkeypatch):
    """Paketprüfung (``foreign_text_obstacles``). Holds today and must keep holding: it reads the knowledge
    store only, gains no text, makes no text version and begins no write transaction."""
    made = html_claim(root, todays=False)
    files, digests = text_files(made.knowledge), table_digests(made.knowledge.path)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    assert foreign_text_obstacles(context(root, "fall"), EVERYTHING, "Ein eigener Text ohne Marken.") == []
    assert seen.extract == [] and writes.begun == []
    assert text_files(made.knowledge) == files and table_digests(made.knowledge.path) == digests


# -- (k) the last check inside the write transaction of an approval -----------------------------------------

def approvals_of(world, slug: str) -> int:
    return len(Articles(knowledge_of(world.root)).version(slug)["approvals"])


def test_t13k_the_last_check_of_an_approval_gains_no_text_and_refuses_without_the_text_version(world, monkeypatch):
    """``_changed_since`` runs inside the write transaction of ``set_status``. The article ``seite`` cites a
    claim on an older HTML text version; today's text version is not stored. Nothing is gained while the
    transaction is open, no text version is made, and the approval is refused."""
    knowledge = knowledge_of(world.root)
    forget_todays_text(knowledge, world.page.sha256)
    before = ids_of(knowledge, world.page.sha256)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    with pytest.raises(KnowledgeError, match="cannot approve"):
        Articles(knowledge).set_status("seite", "approved", actor="anna", purpose=PURPOSE)
    assert writes.gained_inside == 0
    assert status_of(world, "seite") == "in_review" and approvals_of(world, "seite") == 0
    assert ids_of(knowledge, world.page.sha256) == before


def test_t13k_with_the_text_version_stored_the_approval_gains_nothing_and_begins_no_further_transaction(
        world, monkeypatch):
    knowledge = knowledge_of(world.root)
    articles = Articles(knowledge)
    before = ids_of(knowledge, world.page.sha256)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    inside = []
    last_check = Articles._changed_since

    def watched(self, version, reviews):
        begun = len(writes.begun)
        try:
            return last_check(self, version, reviews)
        finally:
            inside.append(len(writes.begun) - begun)
    monkeypatch.setattr(Articles, "_changed_since", watched)
    articles.set_status("seite", "approved", actor="anna", purpose=PURPOSE)
    assert status_of(world, "seite") == "approved" and inside == [0]
    assert seen.extract == [] and ids_of(knowledge, world.page.sha256) == before


def test_t13k_the_last_check_of_a_collection_gains_no_text_and_refuses_without_the_text_version(world, monkeypatch):
    """The same for ``Collections.approve`` (``_parts_now`` inside its write transaction): the collection
    ``netz`` holds an approved article that cites the claim on the older HTML text version."""
    knowledge = knowledge_of(world.root)
    forget_todays_text(knowledge, world.page.sha256)
    before = ids_of(knowledge, world.page.sha256)
    seen = Extractions(monkeypatch)
    writes = Writes(monkeypatch, seen)
    collections = Collections(Articles(knowledge))
    with pytest.raises(KnowledgeError, match="cannot approve"):
        collections.approve("netz", purpose=PURPOSE, actor="anna")
    assert writes.gained_inside == 0
    assert collections.version("netz")["status"] != "approved"
    assert ids_of(knowledge, world.page.sha256) == before


# -- (l) a PDF known by its bytes alone ----------------------------------------------------------------------

PDF_TEXT = ("Seite eins des Gutachtens. Die Kommission empfiehlt einen Kostendeckel von einem Prozent für alle "
            "geförderten Produkte.\fSeite zwei. Die Verwaltungskosten sollen jährlich veröffentlicht werden.")


def pdf_without_its_content_type(root, monkeypatch):
    """An original whose bytes are a PDF and whose content type does not say so; in place of ``pdftotext``
    stands a function that gives ``PDF_TEXT`` (and counts as gaining text like the real one)."""
    record = OriginalRecord(b"%PDF-1.7\n% kein echtes PDF, nur sein Anfang\n", LOCAL_FILE, "document", "gutachten",
                            "https://example.test/gutachten", "https://example.test/gutachten",
                            "2026-11-24T10:00:00+00:00", "application/octet-stream", 200, {})
    monkeypatch.setattr(source_text, "_pdf_text", lambda name, content: bytearray(PDF_TEXT.encode("utf-8")))
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=AUTHORITY).retrieval


def test_t13l_a_pdf_known_by_its_bytes_alone_takes_its_pdftotext_text_version(root, monkeypatch):
    """The stored text version of such an original is the one ``pdftotext`` gave. A quote finds it by the bytes
    of the original, as ``text_of`` decides, and gains nothing: on the command line and in the Redaktion."""
    original = pdf_without_its_content_type(root, monkeypatch)
    knowledge = knowledge_of(root)
    version = knowledge.prepare_text(original.sha256, actor="jutta")
    assert (version["representation"], version["tool"], version["pages"]) == ("pdftotext (reading order)",
                                                                              "pdftotext", 2)
    claim = a_claim(knowledge)
    seen = Extractions(monkeypatch)
    for store in (knowledge, as_the_redaktion(root)):
        added = store.add_quote(claim, sha256=original.sha256, quote="Verwaltungskosten sollen jährlich",
                                actor="jutta")
        assert (added["status"], added["text_version"], added["page"]) == ("verified", version["id"], 2)
    assert seen.extract == [] and ids_of(knowledge, original.sha256) == [version["id"]]


def test_t13l_one_function_decides_the_form_for_text_of_and_for_the_choice(root, monkeypatch):
    """4.8: what ``text_of`` gains and which stored text version is chosen never part ways, because one function
    decides the form of the text of an original, in the order of ``text_of``: a JSON field (content type or
    pointer), a PDF (content type **or bytes**), HTML, else the text as it is."""
    decide = getattr(source_text, "form_of", None)
    assert decide is not None, "no function of source_text decides the form for both yet"
    monkeypatch.setattr(source_text, "_pdf_text", lambda name, content: bytearray(PDF_TEXT.encode("utf-8")))
    page, field = PAGE, json.dumps({"text": FIELD, "anhang": ANNEX}).encode("utf-8")
    for content_type, content, pointer in (
            ("application/json", field, None), ("application/json", field, "/anhang"),
            ("text/plain", field, "/anhang"), ("application/pdf", b"%PDF-1.7 x", None),
            ("application/octet-stream", b"%PDF-1.7 x", None), ("text/html", b"%PDF-1.7 x", None),
            ("text/html", page, None), ("text/plain", page, None), (None, b"nur Text", None)):
        retrieval = SimpleNamespace(content_type=content_type, retrieval_id="0" * 32)
        assert decide(retrieval, content, pointer)[1] == source_text.text_of(retrieval, content, pointer)[1], \
            (content_type, pointer)

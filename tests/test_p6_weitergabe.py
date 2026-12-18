"""Paket 6 (#207), r3-alltag-7, second round: the notice before the approval (``Articles.passing_on_notices``) and
the „Weitergabe“ of the topic lists.

- A hidden passage, and a hidden supporting quote, give no notice: the original's title behind a hidden place is
  named nowhere (API, article page, command line).
- The notice collects the originals as the export does: quotes, the Fassungen of a Verlauf finding, and the
  document and quote marks of the passages (by key; the quoted wording is never repeated).
- The documents of a topic ask once per partition which of them has an internal copy, not once per document.
"""

import re

from open_intelligence.cases.store import FoundBy
from open_intelligence.data import protection
from open_intelligence.data.original_store import LOCAL_FILE, OriginalStore
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import marks
from open_intelligence.knowledge.export import ExportError
from test_export import no_network, rules, setup, store_original  # noqa: F401 - fixtures
from test_export import AUTHORITY as EXPORT_AUTHORITY, PURPOSE, review_and_approve
from test_cases import LAW_V1, LAW_V2
from test_knowledge import STATEMENT
from test_redaktion import client
from test_redaktion import root  # noqa: F401 - fixture (the same store for both halves)

import pytest

UNSETTLED = "nicht geklärt (intern, keine öffentliche Adresse)"
OTHER_WORDING = "Eine ganz andere Feststellung des Verbands zur Aufsicht"


def _internal_claim(s):
    """A usable claim of case f whose one supporting quote rests on an internal upload (no public address)."""
    internal = store_original(s["ctx"], "Interne Notiz: " + STATEMENT, "notiz.txt", public=False)
    s["cases"].add("f", internal.sha256, role="source", label="Interne Notiz", authority=EXPORT_AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    claim = s["knowledge"].add_claim("Intern belegt.", kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                     case="f")
    quote = s["knowledge"].add_quote(claim, sha256=internal.sha256, quote="Interne Notiz", actor="jutta")
    s["knowledge"].assess(claim, decision="confirmed", note="ok", actor="jutta", state=2)
    return internal, claim, quote


def _shows_nothing(s, root, capsys, slug, title="notiz.txt"):
    """No notice, and the title of the internal original on no page and in no output."""
    assert s["articles"].passing_on_notices(slug) == []
    _, passages = s["articles"].shown(slug)
    assert s["articles"].passing_on_notices(slug, passages=passages) == []
    page = client(root).get(f"/artikel/{slug}").text
    assert "Hinweis vor der Freigabe" not in page and title not in page
    capsys.readouterr()
    knowledge_cli.main(["article", "problems", slug, "--workspace", "fall", "--actor", "jutta", "--store", str(root)])
    printed = capsys.readouterr().out
    assert title not in printed and "Weitergabe ist nicht geklärt" not in printed


# -- hidden places ---------------------------------------------------------------------------------------------

def test_a_hidden_passage_gives_no_notice_and_names_no_title(setup, root, capsys):
    s = setup
    internal, claim, _ = _internal_claim(s)
    other = s["knowledge"].add_claim(OTHER_WORDING + ".", kind="quellenaussage", rendering="sinngemaess",
                                     actor="jutta", case="f")
    s["articles"].create("verdeckt", title="Verdeckt", actor="jutta")
    s["articles"].save("verdeckt", f"# Verdeckt\n\n{OTHER_WORDING}, so [[A{claim}]]. {{: .quellenaussage}}\n",
                       actor="jutta")
    assert [n["title"] for n in s["articles"].passing_on_notices("verdeckt")] == ["notiz.txt"]   # before the block
    s["knowledge"].block("claim", other, reason="privacy", actor="jutta")
    _, passages = s["articles"].shown("verdeckt")
    assert [p["position"] for p in passages if p["hidden"]] == [2]
    assert s["knowledge"].status(claim)["usable"]       # the claim itself stays usable; its passage is hidden
    _shows_nothing(s, root, capsys, "verdeckt")


def test_the_only_supporting_quote_hidden_gives_no_notice_and_names_no_title(setup, root, capsys):
    s = setup
    internal, claim, quote = _internal_claim(s)
    s["articles"].create("intern", title="Intern", actor="jutta")
    s["articles"].save("intern", f"# Intern\n\nSiehe [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    assert s["articles"].passing_on_notices("intern")
    s["knowledge"].block("evidence", quote["evidence"], reason="privacy", actor="jutta")
    _shows_nothing(s, root, capsys, "intern")


def test_a_hidden_quote_gives_no_title_even_if_the_claim_was_read_as_usable(setup, monkeypatch):
    """The status and the evidence are read one after the other: a quote hidden in between names no title."""
    s = setup
    internal, claim, quote = _internal_claim(s)
    s["articles"].create("intern", title="Intern", actor="jutta")
    s["articles"].save("intern", f"# Intern\n\nSiehe [[A{claim}]]. {{: .quellenaussage}}\n", actor="jutta")
    real = s["knowledge"].evidence
    assert s["articles"].passing_on_notices("intern")
    monkeypatch.setattr(s["knowledge"], "evidence", lambda c: [{**e, "hidden": "evidence privacy"} for e in real(c)])
    assert s["articles"].passing_on_notices("intern") == []


# -- what the export collects ------------------------------------------------------------------------------------

def _internal_law_case(s):
    """Case h whose Fassungen are internal uploads, and a usable claim from its Verlauf (§ 1 in T2)."""
    v1 = store_original(s["ctx"], LAW_V1 + "\n", "entwurf-intern.txt", public=False)
    v2 = store_original(s["ctx"], LAW_V2 + "\n", "beschluss-intern.txt", public=False)
    s["cases"].create("h", title="H", actor="jutta")
    s["cases"].add("h", s["statement"].sha256, role="source", label="Stellungnahme", authority=EXPORT_AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    for original, kind, date in ((v1, "gesetzentwurf", "2026-01-01"), (v2, "gesetzesbeschluss", "2026-03-01")):
        s["cases"].add("h", original.sha256, role="target", label=kind, authority=EXPORT_AUTHORITY, actor="jutta",
                       found_by=FoundBy.of("manual", kind=kind, date=date))
    claim = s["knowledge"].add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                                     actor="jutta", case="h")
    added = s["knowledge"].add_history(claim, designation="§ 1", version="T2", actor="jutta")
    s["knowledge"].assess(claim, decision="confirmed", note="Verlauf", actor="jutta", state=2)
    return v1, v2, claim, added


def test_the_fassungen_of_a_verlauf_finding_are_named_before_the_approval(setup, root, capsys, tmp_path):
    s = setup
    v1, v2, claim, added = _internal_law_case(s)
    s["articles"].create("befund", title="Befund", actor="jutta")
    s["articles"].save("befund", f"# Befund\n\nParagraf 1 blieb [[A{claim}]]. {{: .tatsache}}\n", actor="jutta")
    inputs = {i["sha256"] for i in s["knowledge"].history_ref(added["history_ref"])["inputs"]}
    assert inputs & {v1.sha256, v2.sha256}
    found = s["articles"].passing_on_notices("befund")
    assert {(n["claim"], n["via"], n["original_sha256"]) for n in found} == {(claim, "history", sha) for sha in inputs}
    assert {n["title"] for n in found} <= {"entwurf-intern.txt", "beschluss-intern.txt"}
    page = client(root).get("/artikel/befund").text
    assert "Hinweis vor der Freigabe" in page and "mit einem Verlaufsbefund" in page
    # the export refuses the same originals, so the notice said it in time
    review_and_approve(s, slug="befund")
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("befund", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert all(any(sha[:12] in o and "internal upload" in o for o in raised.value.obstacles) for sha in inputs)


def test_a_hidden_verlauf_finding_names_no_fassung(setup, monkeypatch):
    s = setup
    _, _, claim, added = _internal_law_case(s)
    s["articles"].create("befund", title="Befund", actor="jutta")
    s["articles"].save("befund", f"# Befund\n\nParagraf 1 blieb [[A{claim}]]. {{: .tatsache}}\n", actor="jutta")
    assert s["articles"].passing_on_notices("befund")
    real = s["knowledge"].history_ref
    monkeypatch.setattr(s["knowledge"], "history_ref", lambda i: {**real(i), "hidden": "history reference privacy"})
    assert s["articles"].passing_on_notices("befund") == []


def test_a_source_mark_on_an_internal_upload_is_named_by_its_key_without_the_quote(setup, root, capsys, tmp_path):
    s = setup
    internal = store_original(s["ctx"], "Interne Notiz: " + STATEMENT, "notiz.txt", public=False)
    s["cases"].add("f", internal.sha256, role="source", label="Interne Notiz", authority=EXPORT_AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    key = next(k for k, d in marks.documents(s["ctx"], "f").items() if d["sha256"] == internal.sha256)
    body = (f"# Marke\n\nDer Verband verlangte einen Deckel [[A{s['claim']}]]. {{: .quellenaussage}}\n\n"
            f"Intern heißt es [[{key}]], auch zweimal [[{key}]]. {{: .quellenaussage}}\n\n"
            f"Dort steht [[{key} > \"Interne Notiz\"]]. {{: .quellenaussage}}\n\n"
            "Das Ziel blieb gleich [[§ 1]]. {: .tatsache}\n")
    s["articles"].create("marke", title="Marke", actor="jutta")
    s["articles"].save("marke", body, actor="jutta")
    found = s["articles"].passing_on_notices("marke")
    assert [(n["position"], n["claim"], n["mark"], n["via"], n["original_sha256"]) for n in found] == [
        (3, None, key, "mark", internal.sha256), (4, None, key, "mark", internal.sha256)]
    # once per passage and original (a document mark, then a quote mark); the claim's own source is public
    assert "Interne Notiz" not in repr(found)
    capsys.readouterr()
    assert knowledge_cli.main(["article", "problems", "marke", "--workspace", "fall", "--actor", "jutta",
                               "--store", str(root)]) == 0
    printed = capsys.readouterr().out
    assert re.search(rf"Hinweis: Passage 3: die Quellenmarke {key} verweist auf „notiz.txt“ .*nicht geklärt", printed)
    assert "Interne Notiz" not in printed
    page = client(root).get("/artikel/marke").text
    notice = page[page.index("Hinweis vor der Freigabe"):]
    assert f"die Quellenmarke {key} verweist" in notice and "notiz.txt" in notice
    # the export refuses this original for the mark
    review_and_approve(s, slug="marke")
    with pytest.raises(ExportError) as raised:
        s["exporter"].export("marke", tmp_path / "x", purpose=PURPOSE, actor="jutta")
    assert any(internal.sha256[:12] in o and "internal upload" in o for o in raised.value.obstacles)


def test_a_source_mark_in_a_hidden_passage_names_nothing(setup):
    s = setup
    internal = store_original(s["ctx"], "Interne Notiz: " + STATEMENT, "notiz.txt", public=False)
    s["cases"].add("f", internal.sha256, role="source", label="Interne Notiz", authority=EXPORT_AUTHORITY,
                   actor="jutta", found_by=FoundBy.of("manual"))
    key = next(k for k, d in marks.documents(s["ctx"], "f").items() if d["sha256"] == internal.sha256)
    other = s["knowledge"].add_claim(OTHER_WORDING + ".", kind="quellenaussage", rendering="sinngemaess",
                                     actor="jutta", case="f")
    body = (f"# Marke\n\nDer Verband verlangte einen Deckel [[A{s['claim']}]]. {{: .quellenaussage}}\n\n"
            f"{OTHER_WORDING}, so [[{key}]]. {{: .quellenaussage}}\n")
    s["articles"].create("marke", title="Marke", actor="jutta")
    s["articles"].save("marke", body, actor="jutta")
    assert [n["mark"] for n in s["articles"].passing_on_notices("marke")] == [key]
    s["knowledge"].block("claim", other, reason="privacy", actor="jutta")
    assert s["articles"].passing_on_notices("marke") == []


def test_a_public_source_mark_gives_no_notice(setup):
    # the article of the fixture cites [[S1]] (a statement with a public address) and a Vorschrift of public Fassungen
    assert setup["articles"].passing_on_notices("bericht") == []


# -- the documents of a topic -----------------------------------------------------------------------------------

def test_a_topic_asks_once_per_partition_which_documents_are_internal(root, monkeypatch):
    from test_redaktion_sources import finish, upload
    c = client(root)
    for number in range(3):
        page = c.get("/quellen").text
        finish(c, upload(c, page, f"vermerk{number}.txt", f"Interner Vermerk {number}. Die Kammer rechnet.".encode(),
                         titel=f"Vermerk {number}"))
    page = c.get("/quellen").text
    finish(c, upload(c, page, "papier.txt", b"Papier mit Adresse. Der Verband fordert.", titel="Papier",
                     adresse="https://example.org/papier.txt"))
    from open_intelligence.cli_common import context
    from open_intelligence.knowledge.store import KnowledgeStore
    from test_knowledge import AUTHORITY
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    topic = knowledge.add_topic("vermerke", title="Vermerke", actor="jutta")
    for retrieval in context(root, "fall").originals().list(authority=AUTHORITY):
        knowledge.assign(topic, "original", retrieval.sha256, actor="jutta")

    calls = {"per_document": 0, "by_provider": 0}
    real_list = OriginalStore.list

    def counted(self, *, authority, provider=None, sha256=None):
        if provider == LOCAL_FILE:
            calls["by_provider"] += 1
        return real_list(self, authority=authority, provider=provider, sha256=sha256)

    def per_document(*args, **kwargs):
        calls["per_document"] += 1
        return None
    from open_intelligence.redaktion import topics
    seen = {}
    real_page = topics._page

    def page_of(request, template, **values):
        seen.update(values)
        return real_page(request, template, **values)
    monkeypatch.setattr(OriginalStore, "list", counted)
    monkeypatch.setattr(protection, "internal_copy", per_document)
    monkeypatch.setattr(topics, "_page", page_of)
    assert c.get(f"/eintrag/{topic}").status_code == 200
    assert calls["per_document"] == 0
    partitions = [h for h in context(root, "fall").readable() if h.exists()]
    assert calls["by_provider"] == len(partitions)          # one question per partition, for all documents
    assert sorted(d["passing_on"] for d in seen["documents"]) == sorted(["nur Auszüge"] + [UNSETTLED] * 3)


def test_the_one_question_for_many_names_what_internal_copy_names(setup):
    ctx = setup["ctx"]
    internal = store_original(ctx, "Interne Notiz.", "notiz.txt", public=False)
    again = store_original(ctx, "Später mit Adresse.", "a.txt", public=False)
    store_original(ctx, "Später mit Adresse.", "b.txt", public=True)
    found = protection.internal_uploads(ctx, authority=EXPORT_AUTHORITY)
    assert found == {internal.sha256, again.sha256}
    for sha in (internal.sha256, again.sha256, setup["statement"].sha256, setup["t1"].sha256):
        assert (sha in found) == (protection.internal_copy(ctx, sha, authority=EXPORT_AUTHORITY) is not None)


# -- a blocked original behind a mark ---------------------------------------------------------------------------

def test_a_source_mark_on_a_blocked_original_names_nothing(setup, root, capsys):
    # the original's text version is blocked (privacy): it is shown nowhere, so no notice names its title or file
    s = setup
    internal, claim, _ = _internal_claim(s)
    key = next(k for k, d in marks.documents(s["ctx"], "f").items() if d["sha256"] == internal.sha256)
    body = (f"# Marke\n\nDer Verband verlangte einen Deckel [[A{s['claim']}]]. {{: .quellenaussage}}\n\n"
            f"Intern heißt es [[{key}]]. {{: .quellenaussage}}\n")
    s["articles"].create("marke", title="Marke", actor="jutta")
    s["articles"].save("marke", body, actor="jutta")
    assert [n["mark"] for n in s["articles"].passing_on_notices("marke")] == [key]     # before the block
    evidence = [e for e in s["knowledge"].evidence(claim) if e["kind"] == "quote"][0]
    s["knowledge"].block("text_version", evidence["text_version"], reason="privacy", actor="jutta")
    assert internal.sha256 in s["knowledge"].blocked_originals()
    _, passages = s["articles"].shown("marke")
    assert not any(p["hidden"] for p in passages)        # the passage holding only the mark stays shown
    _shows_nothing(s, root, capsys, "marke")
    capsys.readouterr()
    knowledge_cli.main(["article", "problems", "marke", "--workspace", "fall", "--actor", "jutta", "--store", str(root)])
    assert "Interne Notiz" not in capsys.readouterr().out
    assert "Interne Notiz" not in client(root).get("/artikel/marke").text



def _marked_internal(s):
    """An article whose one shown passage holds only the [[S…]] mark of an internal upload, and its passages."""
    internal, _, _ = _internal_claim(s)
    key = next(k for k, d in marks.documents(s["ctx"], "f").items() if d["sha256"] == internal.sha256)
    body = (f"# Marke\n\nDer Verband verlangte einen Deckel [[A{s['claim']}]]. {{: .quellenaussage}}\n\n"
            f"Intern heißt es [[{key}]]. {{: .quellenaussage}}\n")
    s["articles"].create("marke", title="Marke", actor="jutta")
    s["articles"].save("marke", body, actor="jutta")
    _, passages = s["articles"].shown("marke")
    assert [n["mark"] for n in s["articles"].passing_on_notices("marke", passages=passages)] == [key]
    return internal, passages


def test_block_data_that_cannot_be_read_names_no_original_behind_a_mark(setup, monkeypatch):
    # whether the original is blocked cannot be told now: fail closed, no notice names its title or file
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.data.scope import ScopeContext
    s = setup
    _, passages = _marked_internal(s)

    def unreadable(self, sha256):
        raise StoreError("synthetic: the block data cannot be read")
    monkeypatch.setattr(ScopeContext, "original_blocked", unreadable)
    assert s["articles"].passing_on_notices("marke", passages=passages) == []


def test_a_block_in_the_public_area_also_names_nothing_behind_a_mark(setup, monkeypatch):
    # the workspace reads the public area too: a block there hides the original here as well
    from pathlib import Path
    from open_intelligence.data import blocks
    s = setup
    internal, passages = _marked_internal(s)
    public_root, real = Path(s["ctx"].root), blocks.blocked_among_in

    def public_blocks(directory, sha256s):
        found = set(real(directory, sha256s))
        return found | ({internal.sha256} & set(sha256s) if Path(directory) == public_root else set())
    monkeypatch.setattr(blocks, "blocked_among_in", public_blocks)
    assert internal.sha256 in s["ctx"].blocked_among([internal.sha256])
    assert s["articles"].passing_on_notices("marke", passages=passages) == []

# -- the documents of a topic when the one question fails -------------------------------------------------------

def test_a_topic_whose_one_question_fails_never_says_only_excerpts_for_an_internal_document(root, monkeypatch):
    from test_redaktion_sources import finish, upload
    from open_intelligence.data.original_store import StoreError
    c = client(root)
    page = c.get("/quellen").text
    finish(c, upload(c, page, "vermerk.txt", b"Interner Vermerk. Die Kammer rechnet.", titel="Vermerk"))
    page = c.get("/quellen").text
    finish(c, upload(c, page, "papier.txt", b"Papier mit Adresse. Der Verband fordert.", titel="Papier",
                     adresse="https://example.org/papier.txt"))
    from open_intelligence.cli_common import context
    from open_intelligence.knowledge.store import KnowledgeStore
    from test_knowledge import AUTHORITY
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    topic = knowledge.add_topic("vermerke", title="Vermerke", actor="jutta")
    for retrieval in context(root, "fall").originals().list(authority=AUTHORITY):
        knowledge.assign(topic, "original", retrieval.sha256, actor="jutta")

    def fails(*args, **kwargs):
        raise StoreError("synthetic: the internal uploads cannot be read")
    from open_intelligence.redaktion import topics
    seen = {}
    real_page = topics._page

    def page_of(request, template, **values):
        seen.update(values)
        return real_page(request, template, **values)
    monkeypatch.setattr(protection, "internal_uploads", fails)
    monkeypatch.setattr(topics, "_page", page_of)
    assert c.get(f"/eintrag/{topic}").status_code == 200
    by_title = {d["title"]: d["passing_on"] for d in seen["documents"]}
    assert set(by_title) == {"Vermerk", "Papier"}
    assert by_title["Vermerk"] != "nur Auszüge"
    assert "nicht geklärt" in by_title["Vermerk"] or "unbekannt" in by_title["Vermerk"]
    assert by_title["Papier"] == "nur Auszüge"

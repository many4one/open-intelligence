"""Paket 10 (#207), Teil B, owner decisions 15 and 1b of 19.12.2026: the source attribution („Laut …“) of a new
verbatim claim names only what a source delivered, never what a person typed; existing claims keep theirs and a
read-only listing names those whose attribution differs (``knowledge claim typed-sources``)."""

import contextlib
import hashlib
import io
import json

import pytest

from open_intelligence.acquisition.common import private_file_restrictions
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cases.store import CANDIDATE_SUFFIX, CaseError, CaseStore, FoundBy, Method
from open_intelligence.cli_common import context
from open_intelligence.data.original_store import LOCAL_FILE, OriginalRecord
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY, QUOTE, STATEMENT

OTHER = "die Positivliste um Aktienfonds zu erweitern"
LABEL = "Von mir getippte Bezeichnung"
TYPED_TITLE = "Getippter Titel der Kommission"
CONNECTOR_TITLE = "Stellungnahme des Verbands (Abruf)"


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="t", purpose="test", protection="standard")
    return root


def _put(root, provider, name, meta, text=STATEMENT):
    record = OriginalRecord(text.encode(), provider, "document", name, f"https://example.test/{name}",
                            f"https://example.test/{name}", "2026-11-24T10:00:00+00:00", "text/plain", 200, meta)
    return context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                 authority=AUTHORITY).retrieval


def _upload(root, name="gutachten.txt", title=TYPED_TITLE, author="Getippte Autorin", date="2026-11"):
    return import_original(context(root, "fall"), AUTHORITY, content=(STATEMENT + " Gutachten").encode(), name=name, title=title,
                           author=author, date=date).retrieval


def _case(root, sha, method, label=LABEL, status="confirmed"):
    cases = CaseStore(context(root, "fall"))
    with contextlib.suppress(CaseError):   # the case is made once
        cases.create("f", title="F", actor="t")
    return cases.add("f", sha, role="source", label=label, authority=AUTHORITY, actor="t",
                     found_by=FoundBy.of(method), status=status)


def _store(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def _made(root, sha, case="", quote=QUOTE):
    k = _store(root)
    made = k.add_verbatim_claim(sha256=sha, quote=quote, actor="t", case=case)
    return k, made["claim"]


def cli(root, *args) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = knowledge_cli.main([*map(str, args), "--actor", "t", "--store", str(root), "--workspace", "fall"])
    return code, out.getvalue()


# -- decision 15: new verbatim claims ------------------------------------------------------------------------

@pytest.mark.parametrize("method", [Method.MANUAL, Method.IMPORTED])
def test_a_typed_label_of_a_connector_document_is_not_named_its_connector_title_is(root, method):
    doc = _put(root, "sec", "d.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, method)
    k, claim = _made(root, doc.sha256, case="f")
    assert k.claim(claim)["attribution"] == f"Laut {CONNECTOR_TITLE}"
    assert k.claim(claim)["text"] == f"Laut {CONNECTOR_TITLE}: „{QUOTE}“"
    assert k.status(claim)["wording"] == "technisch_geprueft"
    assert k.evidence_view(claim)[0]["title"] == LABEL     # the typed label stays beside the quote


def test_a_label_a_connector_gave_is_named_as_before(root):
    doc = _put(root, "sec", "d.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.DIP, label="Drucksache 20/1234")
    k, claim = _made(root, doc.sha256, case="f")
    assert k.claim(claim)["attribution"] == "Laut Drucksache 20/1234"
    # byte for byte what the rule before Paket 10 gave (the name beside the quote)
    assert k.claim(claim)["attribution"] == f"Laut {k._source_label(doc.sha256, '', 'f')}"


def test_the_candidate_suffix_of_a_connector_label_is_not_named(root):
    doc = _put(root, "sec", "d.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.DIP, label="Drucksache 20/1234" + CANDIDATE_SUFFIX)
    k, claim = _made(root, doc.sha256, case="f")
    assert k.claim(claim)["attribution"] == "Laut Drucksache 20/1234"


def test_a_connector_label_a_person_corrected_is_not_named(root):
    doc = _put(root, "sec", "d.txt", {"title": CONNECTOR_TITLE})
    member = _case(root, doc.sha256, Method.DIP, label="Drucksache 20/1234")
    CaseStore(context(root, "fall")).correct("f", actor="t", authority=AUTHORITY, member=member.id, label=LABEL)
    k, claim = _made(root, doc.sha256, case="f")
    assert k.claim(claim)["attribution"] == f"Laut {CONNECTOR_TITLE}"
    assert k.evidence_view(claim)[0]["title"] == LABEL


@pytest.mark.parametrize("in_case", [False, True], ids=["without case", "Redaktion upload with a case"])
def test_an_imported_file_is_named_by_its_file_name_never_by_what_was_typed_at_the_import(root, in_case):
    doc = _upload(root)
    if in_case:
        _case(root, doc.sha256, Method.MANUAL, label=TYPED_TITLE)   # the Redaktion's upload: label = typed title
    k, claim = _made(root, doc.sha256, case="f" if in_case else "")
    assert k.claim(claim)["attribution"] == "Laut gutachten.txt"
    text = k.claim(claim)["text"]
    assert TYPED_TITLE not in text and "Getippte Autorin" not in text and "2026-11" not in text


def test_an_imported_file_with_a_connector_like_member_still_gives_its_label(root):
    """A label a connector gave stays first, whatever the original is (the rule's order)."""
    doc = _upload(root)
    _case(root, doc.sha256, Method.DIP, label="Drucksache 20/9")
    k, claim = _made(root, doc.sha256, case="f")
    assert k.claim(claim)["attribution"] == "Laut Drucksache 20/9"


def test_a_local_file_without_a_file_name_is_named_by_its_record(root):
    doc = _put(root, LOCAL_FILE, "aufnahme.txt", {"title": TYPED_TITLE})
    k, claim = _made(root, doc.sha256)
    assert k.claim(claim)["attribution"] == "Laut aufnahme.txt"


@pytest.mark.parametrize("meta,expect", [
    ({"title": CONNECTOR_TITLE, "original_filename": "x.xml"}, CONNECTOR_TITLE),
    ({"original_filename": "x.xml"}, "x.xml"),
    ({}, "sec document d.txt"),
])
def test_a_connector_document_without_a_case_is_named_as_before(root, meta, expect):
    doc = _put(root, "sec", "d.txt", meta)
    k, claim = _made(root, doc.sha256)
    assert k.claim(claim)["attribution"] == f"Laut {expect}" == f"Laut {k._source_label(doc.sha256, '', '')}"


# -- decision 1b: the read-only listing ------------------------------------------------------------------------

def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_listing_names_old_claims_whose_attribution_differs_and_changes_nothing(root, monkeypatch):
    typed = _put(root, "sec", "a.txt", {"title": CONNECTOR_TITLE})
    source = _put(root, "sec", "b.txt", {"title": "Anderer Titel"}, text=STATEMENT + " B")
    upload = _upload(root)
    _case(root, typed.sha256, Method.MANUAL)
    _case(root, source.sha256, Method.DIP, label="Drucksache 20/1")
    monkeypatch.setattr(KnowledgeStore, "_attribution_name", KnowledgeStore._source_label)
    _, old_typed = _made(root, typed.sha256, case="f")
    _, old_source = _made(root, source.sha256, case="f")
    k, old_upload = _made(root, upload.sha256)
    monkeypatch.undo()
    _, new_one = _made(root, typed.sha256, case="f", quote=OTHER)
    path = k.path
    digest = _digest(path)
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [
        {"claim": old_typed, "hidden": False, "case": "f", "old": f"Laut {LABEL}", "new": f"Laut {CONNECTOR_TITLE}"},
        {"claim": old_upload, "hidden": False, "case": "", "old": f"Laut {TYPED_TITLE}",
         "new": "Laut gutachten.txt"}]
    assert old_source not in [r["claim"] for r in found] and new_one not in [r["claim"] for r in found]
    code, text = cli(root, "claim", "typed-sources")
    assert code == 0
    assert f"Aussage {old_typed} (Fall f): gespeichert „Laut {LABEL}“, neu „Laut {CONNECTOR_TITLE}“" in text
    assert f"Aussage {old_upload}: gespeichert „Laut {TYPED_TITLE}“, neu „Laut gutachten.txt“" in text
    code, out = cli(root, "claim", "typed-sources", "--json")
    assert code == 0 and json.loads(out) == found
    assert _digest(path) == digest                         # nothing recorded
    assert k.claim(old_typed)["attribution"] == f"Laut {LABEL}"   # existing claims unchanged


def test_without_a_knowledge_database_the_listing_is_empty(root):
    code, text = cli(root, "claim", "typed-sources")
    assert code == 0 and "keine wörtlichen Aussagen" in text


@pytest.mark.parametrize("how", ["claim", "text_version"])
def test_a_hidden_claim_is_listed_by_number_only(root, monkeypatch, how):
    doc = _put(root, "sec", "a.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.MANUAL)
    monkeypatch.setattr(KnowledgeStore, "_attribution_name", KnowledgeStore._source_label)
    k, claim = _made(root, doc.sha256, case="f")
    monkeypatch.undo()
    target = claim if how == "claim" else k.evidence(claim)[0]["text_version"]
    k.block(how, target, reason="legal_requirement", actor="t")
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [{"claim": claim, "hidden": True}]
    for args in (("claim", "typed-sources"), ("claim", "typed-sources", "--json")):
        code, out = cli(root, *args)
        assert code == 0
        for marker in (LABEL, CONNECTOR_TITLE, "a.txt", doc.sha256[:12], "Fall f"):
            assert marker not in out, (args, marker)
    assert f"Aussage {claim}: verborgen" in cli(root, "claim", "typed-sources")[1]


def test_an_attribution_that_repeats_hidden_wording_is_shown_blocked(root, monkeypatch):
    doc = _put(root, "sec", "a.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.MANUAL, label=f"Bezeichnung {QUOTE}")
    monkeypatch.setattr(KnowledgeStore, "_attribution_name", KnowledgeStore._source_label)
    k, claim = _made(root, doc.sha256, case="f", quote=OTHER)
    monkeypatch.undo()
    other = _put(root, "sec", "c.txt", {"title": "Dritte"}, text=STATEMENT + " C")
    hidden = k.add_verbatim_claim(sha256=other.sha256, quote=QUOTE, actor="t")["claim"]
    k.block("claim", hidden, reason="legal_requirement", actor="t")
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert {"claim": claim, "hidden": False, "case": "f", "old": "[gesperrt]",
            "new": f"Laut {CONNECTOR_TITLE}"} in found
    for args in (("claim", "typed-sources"), ("claim", "typed-sources", "--json")):
        assert QUOTE not in cli(root, *args)[1]


def _old_typed_claim(root, monkeypatch):
    doc = _put(root, "sec", "a.txt", {"title": CONNECTOR_TITLE})
    _case(root, doc.sha256, Method.MANUAL)
    monkeypatch.setattr(KnowledgeStore, "_attribution_name", KnowledgeStore._source_label)
    k, claim = _made(root, doc.sha256, case="f")
    monkeypatch.undo()
    return doc, claim


def test_a_claim_whose_original_may_not_be_shown_now_is_listed_by_number_only(root, monkeypatch):
    """Its text may be shown (released by a person), its document not: nothing of the document is named."""
    from open_intelligence.data.scope import ScopeContext
    doc, claim = _old_typed_claim(root, monkeypatch)
    own = ScopeContext.show_states
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, shas, ops, *, authority: {
        sha: ("blocked" if sha == doc.sha256 else state) for sha, state in own(self, shas, ops,
                                                                              authority=authority).items()})
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [{"claim": claim, "hidden": True}]


def test_a_claim_whose_new_attribution_cannot_be_read_now_is_listed_by_number_only(root, monkeypatch):
    from open_intelligence.data.original_store import StoreError
    _, claim = _old_typed_claim(root, monkeypatch)

    def unreadable(self, sha256, pointer, case, **_):
        raise StoreError("not readable now")
    monkeypatch.setattr(KnowledgeStore, "_attribution_name", unreadable)
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [{"claim": claim, "hidden": True}]


def test_when_the_hidden_wordings_cannot_be_searched_the_attributions_are_shown_blocked(root, monkeypatch):
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.knowledge.articles import HiddenWordings
    _, claim = _old_typed_claim(root, monkeypatch)

    def broken(self, texts):
        raise StoreError("store_unavailable", "the marks of the wordings are not complete")
    monkeypatch.setattr(HiddenWordings, "look_up", broken)
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).typed_sources()
    assert found == [{"claim": claim, "hidden": False, "case": "f", "old": "[gesperrt]", "new": "[gesperrt]"}]

"""#207 Paket 8, decision 6 (owner, 18.12.2026): no refusal names a blocked original by an identifier.

Refusals and problem lines printed the first twelve characters of a blocked original's SHA-256: the protection
decision (``case coverage --out``, a copy of an original, a document barred by a blocked claim), the text of an
original for a case package and for a comparison, relating something to an original, ``knowledge verify``,
``knowledge text check``, a case member that cannot be checked now. Now each says what is blocked by what the
operator can act on: the subject itself, a document of the comparison by its key (``S1``, ``T1``; the rule of
``comparison.run.refusal``, also for a case package), a text version, a claim, a member or a piece of evidence by
its number, or just "an original". The Redaktion words the new forms in German. A refusal for another reason (an
original that is not stored) stays as it was; a line about an original that is not blocked still names it.
"""

import contextlib
import io
import re

import pytest

from open_intelligence.comparison import run
from open_intelligence.data import protection
from open_intelligence.data.scope import WorkspaceRegistry
from open_intelligence.documents import source_text
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from open_intelligence.redaktion.messages import german
from test_k1_regressions import WAYS, a_case, rep
from test_k3a_key_checks_gaps import two_fields
from test_k3a_query_plans import prepared, store  # noqa: F401
from test_case_package import case, no_network, root  # noqa: F401  (fixtures)
from test_export import AUTHORITY, rules, setup  # noqa: F401  (fixtures)


def said(call, arguments) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = call(arguments)
    except SystemExit as stop:
        code = stop.code
    return code, out.getvalue() + err.getvalue()


def names(text: str, sha256: str) -> bool:
    """Whether ``text`` holds eight or more characters of ``sha256`` in a row (a prefix or any other part)."""
    return any(sha256[i:i + 8] in text for i in range(len(sha256) - 7))


def blocked_case(tmp_path, blocked="letter"):
    """A case comparing a statement (``S1``) and a bill (``T1``); the text of one of them is blocked."""
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    ctx, letter, law, order = a_case(root, "offen", tmp_path)
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    sha256 = {"letter": letter, "law": law}[blocked].sha256
    knowledge.block("text_version", knowledge.prepare_text(sha256, actor="t")["id"], reason="privacy", actor="t")
    assert ctx.original_blocked(sha256)
    return root, ctx, letter, law, order


EXPECTED = {
    "case compare (4)": "Comparison not possible: document S1 may not be read here now (blocked)",
    "compare pages (4)": "Comparison not possible: document S1 may not be read here now (blocked)",
    "case package (3)": "case package: document S1 may not be read here now (blocked)",
    "copy of an original (5)": "protection: an original it rests on is blocked here",
    "coverage page (7)": "case coverage: protection: an original it rests on is blocked here",
    "order file (8)": "case order: the order of case f would name 1 document(s) that may not be shown here now "
                      "(member 1: blocked",
}


@pytest.mark.parametrize("way", sorted(WAYS))
def test_no_way_out_names_a_blocked_original(tmp_path, way):
    """Marker word: sha. Every file way refuses a case resting on a blocked original, and what it prints holds no
    part of its SHA-256; it says what is blocked by what the operator named."""
    root, _, letter, _, order = blocked_case(tmp_path)
    code, text = said(*WAYS[way](root, "offen", tmp_path / "aus", letter, order))
    assert code != 0, f"{way}: exit {code}"
    assert not names(text, letter.sha256), f"{way}: the refusal names the blocked original"
    assert EXPECTED[way] in text, f"{way}: {text!r}"


def test_the_read_of_a_blocked_original_says_so_without_an_identifier(tmp_path):
    """Marker word: text. ``read_permitted`` and the knowledge layer's read refuse with the fixed form."""
    _, ctx, letter, _, _ = blocked_case(tmp_path)
    with pytest.raises(source_text.OriginalError) as refused:
        source_text.read_permitted(ctx, rep.AUTH, letter.sha256)
    assert str(refused.value) == source_text.TEXT_BLOCKED
    with pytest.raises(KnowledgeError) as refused:
        KnowledgeStore(ctx, rep.AUTH).prepare_text(letter.sha256, actor="t")
    assert str(refused.value) == source_text.TEXT_BLOCKED


def test_a_target_of_a_comparison_is_named_by_its_key(tmp_path):
    """Marker word: key. A blocked target is named ``T1``, never by its SHA-256."""
    _, ctx, _, law, order = blocked_case(tmp_path, blocked="law")
    with pytest.raises(source_text.OriginalError) as refused:
        run.run(run.load_order(order), ctx=ctx, actor="t", authority=rep.AUTH)
    assert str(refused.value) == source_text.TEXT_BLOCKED
    assert run.refusal(ctx, rep.AUTH, refused.value) == "document T1 may not be read here now (blocked)"
    assert not names(run.refusal(ctx, rep.AUTH, refused.value), law.sha256)


def test_another_refusal_of_a_comparison_stays_as_it_was(tmp_path):
    """Marker word: other. An original that is not stored is refused as before, without a key in front."""
    root, ctx, _, _, order = blocked_case(tmp_path)
    loaded = run.load_order(order)
    loaded["sources"] = [{"label": "S", "sha256": "f" * 64}]
    with pytest.raises(source_text.OriginalError) as refused:
        run.run(loaded, ctx=ctx, actor="t", authority=rep.AUTH)
    assert str(refused.value).startswith("no stored original with SHA-256 ffff")


def test_writing_a_text_file_again_names_the_text_version(store):  # noqa: F811
    """Marker word: version. The order to write a text file again names the text version the operator gave."""
    knowledge, sha256, main, annex, _ = two_fields(store)
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    with pytest.raises(KnowledgeError) as refused:
        knowledge.repair_text(main["id"], actor="tester")
    assert str(refused.value) == (f"text version {main['id']}: the text of its original is blocked here; no text "
                                  "file of it is written again")
    assert not names(str(refused.value), sha256)


def test_a_text_version_is_not_made_when_the_block_is_seen_in_the_transaction(store, monkeypatch):  # noqa: F811
    """Marker word: transaction. Where the block is only seen under the lock (set after the first look), the
    refusal holds no identifier either."""
    knowledge, sha256, main, annex, _ = two_fields(store)
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    # the first look (``_original``, ``read_permitted``) saw no block, and no text version of the field is stored
    monkeypatch.setattr(type(knowledge.ctx), "original_blocked", lambda self, sha: False)
    monkeypatch.setattr(KnowledgeStore, "_chosen", lambda self, retrieval, content, pointer: None)
    with pytest.raises(KnowledgeError) as refused:
        knowledge.prepare_text(sha256, actor="tester")
    assert str(refused.value) == f"{source_text.TEXT_BLOCKED}; no text version of it is made"


@pytest.mark.parametrize("english, words", [
    ("an original it rests on is blocked here", "Ein Original, auf dem es beruht, ist hier gesperrt."),
    ("the text of this original is blocked here", "Der Text dieses Originals ist hier gesperrt."),
    ("today's check is not possible (OriginalError: the text of this original is blocked here)",
     "Grund: Der Text dieses Originals ist hier gesperrt."),
    ("today's check is not possible (KnowledgeError: the text of this original is blocked here)",
     "Grund: Der Text dieses Originals ist hier gesperrt."),
])
def test_the_redaktion_words_the_new_forms_in_german(english, words):
    """Marker word: german. The two new forms have their German wording, also inside the reason of today's
    check; nothing in them is a hexadecimal identifier."""
    assert german(english) == words
    assert not re.search(r"[0-9a-f]{8}", german(english))


def test_the_protection_refusal_is_the_fixed_form():
    """Marker word: fixed. The form the Redaktion words is the one the decision raises."""
    assert str(protection.refused(protection.BLOCKED_SOURCE)) == "protection: " + protection.BLOCKED_SOURCE


# == the rest of the tree (Paket 8 Abschluss) ===========================================================

@pytest.mark.parametrize("target, workspace, where", [("evidence", "fall", ""), ("claim", "fall", ""),
                                                      ("claim", None, " of the public area")])
def test_a_document_barred_by_a_blocked_claim_is_named_by_the_claim(root, case, target, workspace, where):  # noqa: F811
    """Marker word: claim. A claim (or a quote of it) blocked for a reason that bars passing on refuses the whole
    document; the refusal names the claim by its number (a quote by its claim), never the original; a block of the
    public area says so."""
    from test_passing_on_barred import ALL, QUOTE, _external
    from open_intelligence.cli_common import context
    from open_intelligence.data.original_store import StoreError
    sha256 = case["law"].sha256
    _external(root, case)                                  # nothing blocked: the request may go
    k = KnowledgeStore(context(root, workspace), ALL)
    # a claim without evidence first, so the number of the claim is not that of its evidence
    k.add_claim("Vorweg eine eigene Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    made = k.add_claim_with_quote("Eigene Aussage über den Entwurf.", kind="quellenaussage",
                                  rendering="sinngemaess", actor="jutta", sha256=sha256, quote=QUOTE)
    ident = k.evidence(made["claim"])[0]["id"] if target == "evidence" else made["claim"]
    assert k.evidence(made["claim"])[0]["id"] != made["claim"]
    k.block(target, ident, reason="legal_requirement", actor="jutta")
    with pytest.raises(StoreError) as refused:
        _external(root, case)
    assert str(refused.value) == (f"protection: claim {made['claim']}{where} is blocked (legal_requirement), so "
                                  "the document it rests on as a whole may not be passed on")
    assert not names(str(refused.value), sha256)


def test_the_claim_named_for_a_barred_document_comes_from_the_block_data():
    """Marker word: subject. Without block data the name falls back to "a claim or quote", never an identifier."""
    from types import SimpleNamespace
    from open_intelligence.data import blocks
    nothing = SimpleNamespace(directory="/nonexistent/oi-p8", root="/nonexistent/oi-p8", is_private=False)
    assert blocks.barring_subject(nothing, "a" * 64) == "a claim or quote"


def test_a_case_member_that_cannot_be_checked_is_named_by_its_number(tmp_path, monkeypatch):
    """Marker word: member. While the state of an original is open, adding refuses with "an original" and removing
    names the member; neither names the original."""
    from open_intelligence.cases.store import CaseError, CaseStore
    from open_intelligence.data.scope import ScopeContext
    root, ctx, letter, _, _ = blocked_case(tmp_path, blocked="law")
    cases = CaseStore(ctx)
    member = next(m for m in cases.members("f") if m.sha256 == letter.sha256)
    monkeypatch.setattr(ScopeContext, "show_state", lambda self, sha256, operations, *, authority: "unavailable")
    with pytest.raises(CaseError) as refused:
        cases.check_readable(letter.sha256, rep.AUTH)
    assert str(refused.value) == "an original cannot be checked now; try again later"
    with pytest.raises(CaseError) as refused:
        cases.remove("f", member.id, reason="falsch", actor="t", authority=rep.AUTH)
    assert str(refused.value) == f"member {member.id}: its original cannot be checked now; try again later"
    assert not names(str(refused.value), letter.sha256)


def test_nothing_is_related_to_a_blocked_original_and_the_refusal_names_none(tmp_path):
    """Marker word: related. Relating a claim to a blocked original refuses with the fixed form, worded in
    German; before the block the same order goes."""
    from open_intelligence.knowledge.store import ORIGINAL_NOT_RELATED
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    ctx, letter, law, _ = a_case(root, "offen", tmp_path)
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    claim = knowledge.add_claim("Eine eigene Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="t")
    claim = claim["claim"] if isinstance(claim, dict) else claim
    knowledge.link(("claim", str(claim)), "concerns", ("original", law.sha256), actor="t")
    knowledge.block("text_version", knowledge.prepare_text(letter.sha256, actor="t")["id"], reason="privacy",
                    actor="t")
    with pytest.raises(KnowledgeError) as refused:
        knowledge.link(("claim", str(claim)), "concerns", ("original", letter.sha256), actor="t")
    assert str(refused.value) == ORIGINAL_NOT_RELATED
    assert german(ORIGINAL_NOT_RELATED) == "Dieses Original darf hier jetzt nicht gelesen werden; ihm wird nichts " \
                                           "zugeordnet."


def test_verify_names_no_original_that_is_blocked(store, monkeypatch):  # noqa: F811
    """Marker word: verify. ``knowledge verify`` names a damaged text file and a failed text extraction by their
    numbers; the original only while it is not blocked."""
    import sqlite3
    from open_intelligence.knowledge import texts
    knowledge, sha256, main, annex, _ = two_fields(store)
    knowledge._text_path(main["sha256"]).unlink()
    with sqlite3.connect(knowledge.path) as db:     # a failed extraction of a third field, its original withdrawn
        db.execute("INSERT INTO text_failures (original_sha256, pointer, representation, code, tool, tool_version, at, "
                   "actor) SELECT original_sha256, '/fehlt', 'JSON field /fehlt', ?, tool, tool_version, created_at, "
                   "'t' FROM text_versions WHERE id = ?", (sorted(texts.FAILURE_CODES)[0], main["id"]))
    monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha, cache=None: ("withdrawn", "x"))
    before = knowledge.verify_store()["problems"]
    assert any(line.startswith(f"text version {main['id']} of original {sha256[:12]}: ") for line in before), before
    assert any(line.startswith("failed text extraction ") and sha256[:12] in line for line in before), before
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    after = knowledge.verify_store()["problems"]
    assert any(line.startswith(f"text version {main['id']}: ") for line in after), after
    assert any(line.startswith("failed text extraction ") for line in after), after
    assert not any(names(line, sha256) for line in after), after


def test_verify_names_no_original_while_the_block_data_cannot_be_read(store, monkeypatch):  # noqa: F811
    """Marker word: open. Block data that cannot be read names no original in ``knowledge verify``."""
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.data.scope import ScopeContext
    knowledge, sha256, main, _, _ = two_fields(store)
    assert knowledge._unnamed([sha256]) == frozenset()
    monkeypatch.setattr(ScopeContext, "blocked_among",
                        lambda self, shas: (_ for _ in ()).throw(StoreError("store_unavailable", "x")))
    assert knowledge._unnamed([sha256]) == frozenset({sha256})


def test_text_check_names_a_blocked_text_version_by_its_number_only(store, capsys):  # noqa: F811
    """Marker word: check. ``knowledge text check`` lists a blocked text version as ``T<n>``, without its original
    or field, in its text and its JSON."""
    knowledge, sha256, main, annex, _ = two_fields(store)
    found = {f["text_version"]: f for f in knowledge.check_texts(sha256)}
    assert found[annex["id"]]["original"] == sha256 and found[annex["id"]]["pointer"] == "/anhang"
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")
    found = {f["text_version"]: f for f in knowledge.check_texts(None)}
    entry = found[annex["id"]]
    assert (entry["state"], entry["reason"], entry["original"], entry["pointer"]) == ("not_checked", "blocked",
                                                                                     None, None)


def test_a_retrieval_named_for_a_text_comparison_is_refused_without_its_original(tmp_path):
    """Marker word: retrieval. ``read_named`` refuses a blocked original with the fixed form."""
    _, ctx, letter, _, _ = blocked_case(tmp_path)
    with pytest.raises(source_text.OriginalError) as refused:
        source_text.read_named(ctx, rep.AUTH, letter.retrieval_id)
    assert str(refused.value) == source_text.TEXT_BLOCKED


def test_the_last_check_names_the_evidence_not_the_original(setup):
    """Marker word: evidence. An original of a claim's evidence that cannot be checked now is named by the
    evidence."""
    from test_fault_is_no_withdrawal import _damage_metadata
    from test_fresh_last_check import _replaced_quote_claim
    s = setup
    claim = _replaced_quote_claim(s)
    _damage_metadata(s["ctx"].originals().index)
    fresh = KnowledgeStore(s["ctx"], AUTHORITY)
    with fresh._transaction():
        now = fresh._status_now(claim)
    assert re.fullmatch(r"the original of evidence \d+ cannot be checked now", now["fresh_check"])
    assert not names(now["fresh_check"], s["statement"].sha256)


def test_text_check_names_nothing_while_the_block_data_cannot_be_read(store, monkeypatch):  # noqa: F811
    """C3, fail closed: while the block data cannot be read (``original_blocked`` raises), no entry of
    ``check_texts`` names an original or a field; each is not checked, by its text version alone."""
    from open_intelligence.data.original_store import StoreError
    from open_intelligence.data.scope import ScopeContext
    knowledge, sha256, main, annex, _ = two_fields(store)
    assert {f["original"] for f in knowledge.check_texts(sha256)} == {sha256}         # named while readable

    def unreadable(self, *args):
        raise StoreError("store_unavailable", "block data cannot be read")
    monkeypatch.setattr(ScopeContext, "original_blocked", unreadable)
    monkeypatch.setattr(ScopeContext, "blocked_among", unreadable)
    every = knowledge.check_texts(None)
    assert {main["id"], annex["id"]} <= {f["text_version"] for f in every}
    assert {f["original"] for f in every} == {None} and {f["pointer"] for f in every} == {None}
    found = knowledge.check_texts(sha256)
    assert sorted(f["text_version"] for f in found) == sorted([main["id"], annex["id"]])
    for entry in found:
        assert (entry["state"], entry["original"], entry["pointer"]) == ("not_checked", None, None), entry


def test_a_known_blocked_text_version_is_blocked_also_where_its_original_cannot_be_read(store, monkeypatch):  # noqa: F811
    """C3: a text version blocked here is reported as ``blocked`` even where the original cannot be read now
    (``not_permitted``), and names nothing of the original."""
    from open_intelligence.data.original_store import StoreError
    knowledge, sha256, main, annex, _ = two_fields(store)
    knowledge.block("text_version", annex["id"], reason="privacy", actor="tester")

    def not_readable(original):
        raise StoreError("not_permitted", "may not be read now")
    monkeypatch.setattr(knowledge, "_original", not_readable)
    found = {f["text_version"]: f for f in knowledge.check_texts(sha256)}
    assert (found[annex["id"]]["reason"], found[annex["id"]]["original"], found[annex["id"]]["pointer"]) == (
        "blocked", None, None)
    assert (found[main["id"]]["reason"], found[main["id"]]["original"]) == ("not_permitted", None)


def test_a_block_committed_after_the_first_look_is_seen_under_the_write_lock(tmp_path, monkeypatch):
    """R3: the original is not blocked when ``_end`` looks; the block is committed before the relationship's
    transaction begins. The check under the write lock refuses with the fixed form, which names no part of it."""
    from open_intelligence.knowledge.store import ORIGINAL_NOT_RELATED
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("offen", actor=rep.ACTOR, purpose="Nachstellung", protection="standard")
    ctx, letter, _, _ = a_case(root, "offen", tmp_path)
    knowledge = KnowledgeStore(ctx, rep.AUTH)
    claim = knowledge.add_claim("Eine eigene Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="t")
    claim = claim["claim"] if isinstance(claim, dict) else claim
    version = knowledge.prepare_text(letter.sha256, actor="t")["id"]
    real_end, looked = KnowledgeStore._end, []

    def end_then_block(self, kind, ident):
        found = real_end(self, kind, ident)
        if kind == "original":             # it was not blocked when it was looked at; now it is, committed
            assert not self.ctx.original_blocked(letter.sha256)
            KnowledgeStore(ctx, rep.AUTH).block("text_version", version, reason="privacy", actor="t")
            looked.append(found)
        return found
    monkeypatch.setattr(KnowledgeStore, "_end", end_then_block)
    with pytest.raises(KnowledgeError) as refused:
        knowledge.link(("claim", str(claim)), "concerns", ("original", letter.sha256), actor="t")
    assert looked and str(refused.value) == ORIGINAL_NOT_RELATED and not names(str(refused.value), letter.sha256)
    assert knowledge.links("claim", str(claim)) == []


def test_a_fassung_that_is_not_readable_is_named_by_the_key_given(tmp_path, monkeypatch):
    """R4: a Fassung of the Verlauf that may not be read here refuses with 'Fassung <key> of the Verlauf is not
    readable here', naming no part of an original; a key that now names another original (``FassungChanged``)
    names the key given, neither the original it names now nor the one chosen."""
    from open_intelligence.knowledge.store import FassungChanged
    from test_knowledge import AUTHORITY as K_AUTHORITY, case_with_versions, put
    from test_cases import LAW_V1, LAW_V2
    from open_intelligence.cli_common import context
    root = tmp_path / "store"
    WorkspaceRegistry(root).create("fall", actor="tester", purpose="test", protection="standard")
    t1, t2 = put(root, LAW_V1, "v1.txt", None), put(root, LAW_V2, "v2.txt", None)
    case_with_versions(root, t1, t2)
    knowledge = KnowledgeStore(context(root, "fall"), K_AUTHORITY)
    claim = knowledge.add_claim("§ 1 bleibt im Beschluss unverändert.", kind="tatsache", rendering="sinngemaess",
                                actor="tester", case="f")
    with pytest.raises(FassungChanged) as changed:
        knowledge.add_history(claim, designation="§ 1", version="T2", version_sha256=t1.sha256, actor="tester")
    assert str(changed.value) == "T2 now names another original than the one chosen; nothing is stored"
    real = knowledge._permission
    monkeypatch.setattr(knowledge, "_permission", lambda sha, *a: ("withdrawn", "not permitted any more (x)")
                        if sha == t1.sha256 else real(sha, *a))
    with pytest.raises(KnowledgeError) as refused:
        knowledge.add_history(claim, designation="§ 1", version="T2", version_sha256=t2.sha256, actor="tester")
    assert str(refused.value) == "Fassung T2 of the Verlauf is not readable here: not permitted any more (x)"
    for message in (str(changed.value), str(refused.value)):
        assert not names(message, t1.sha256) and not names(message, t2.sha256)
    assert knowledge.evidence(claim) == []

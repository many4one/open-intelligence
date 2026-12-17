"""A fault of the store of originals is no withdrawal (#207, Paket 3; audit finding neue-fehler-1).

Before, merely reading a claim while the public area's index was damaged, missing or newly created recorded a
permanent withdrawal of its evidence, and ``knowledge prune --apply`` deleted text for good during the fault. Now
only a proven withdrawal is recorded: a refusal by the source rules, or an original that no healthy partition
stores. During a fault the evidence is hidden and not usable; after the repair it is usable again.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3

import pytest

from open_intelligence.core.foundation import Operation
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge.store import SYSTEM_FINDER, KnowledgeStore

from test_export import AUTHORITY, no_network, root, rules, setup  # noqa: F401 (fixtures)

def _quote_of_t1(s) -> str:
    from test_export import LAW_V1
    return next(line for line in LAW_V1.splitlines() if len(line.strip()) > 30).strip()


def _claims(s):
    """A paraphrase confirmed by a person and a verbatim claim, both resting on the public original T1."""
    k = s["knowledge"]
    quote = _quote_of_t1(s)
    own = k.add_claim("Eigene Deutung der Vorschrift durch die Person.", kind="quellenaussage",
                      rendering="sinngemaess", actor="jutta", case="f")
    k.add_quote(own, sha256=s["t1"].sha256, quote=quote, actor="jutta")
    k.assess(own, decision="confirmed", note="geprüft", actor="anna", state=2)
    verbatim = k.add_verbatim_claim(sha256=s["t1"].sha256, quote=quote, actor="jutta")["claim"]
    return own, verbatim


def _invalidations(s):
    db = sqlite3.connect(f"file:{s['knowledge'].path}?mode=ro", uri=True)
    try:
        return db.execute("SELECT evidence, cause, detail, actor FROM invalidations").fetchall()
    finally:
        db.close()


def _fresh(s):
    return KnowledgeStore(s["ctx"], AUTHORITY)


def _damage_metadata(index):
    db = sqlite3.connect(index)
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'retrievals'"):
        db.execute(f'DROP TRIGGER "{name}"')
    db.execute("UPDATE retrievals SET metadata = '{broken'")
    db.commit()
    db.close()


def _new_empty_index(index):
    os.remove(index)
    # what any opener that creates a store does: a new, empty index beside the stored object files
    ScopeContext.public(index.parent, rules=None, public_providers=frozenset()).originals().orphans()


FAULTS = {"damaged metadata": _damage_metadata, "missing index": os.remove, "new empty index": _new_empty_index}


def _fault_then_repair(s, fault, during):
    index = s["public"].originals().index
    keep = index.with_name("index.keep")
    shutil.copy(index, keep)
    FAULTS[fault](index)
    try:
        return during()
    finally:
        if index.exists():
            os.remove(index)
        shutil.copy(keep, index)


def test_reading_during_a_fault_hides_but_records_no_withdrawal(setup):
    s = setup
    own, verbatim = _claims(s)
    for fault in FAULTS:
        def during():
            k = _fresh(s)
            return [k.status(c)["usable"] for c in (own, verbatim)], [bool(k.claim(c)["text_hidden"]) for c in (own,)]
        usable, hidden = _fault_then_repair(s, fault, during)
        assert usable == [False, False], fault          # fail closed while the fault lasts
        assert hidden == [True], fault
        assert _invalidations(s) == [], fault           # nothing recorded for good
        k = _fresh(s)
        assert [k.status(c)["usable"] for c in (own, verbatim)] == [True, True], fault   # back after the repair


def test_prune_during_a_fault_deletes_nothing(setup):
    s = setup
    own, verbatim = _claims(s)
    for fault in FAULTS:
        found = _fault_then_repair(s, fault, lambda: _fresh(s).prune(actor="t", apply=True))
        assert found == [], fault
        k = _fresh(s)
        assert k.status(own)["usable"] and k.status(verbatim)["usable"], fault


def test_an_original_gone_from_a_healthy_store_is_still_withdrawn_and_the_system_found_it(setup):
    s = setup
    own, _ = _claims(s)
    s["public"].originals().delete(s["t1"].retrieval_id, authority=AUTHORITY)
    k = _fresh(s)
    assert not k.status(own)["usable"]
    rows = _invalidations(s)
    assert rows and {row[1] for row in rows} == {"withdrawn"}
    assert {row[2].split(": ", 1)[1] for row in rows} == {"the original is no longer stored here"}
    assert {row[3] for row in rows} == {SYSTEM_FINDER}   # not the person who happened to read


def test_a_refusal_by_the_source_rules_is_still_withdrawn(setup, rules):
    s = setup
    own, _ = _claims(s)
    rules.current = lambda retrieval: _forbidding(rules, retrieval)
    k = _fresh(s)
    assert not k.status(own)["usable"]
    assert {row[1] for row in _invalidations(s)} == {"withdrawn"}


def _forbidding(rules, retrieval):
    from open_intelligence.core.foundation import SourceRestrictions
    return SourceRestrictions(purpose="nichts", allowed_operations=frozenset())


def test_a_missing_index_beside_stored_files_is_no_proof_but_an_unused_partition_is(setup):
    s = setup
    public = s["public"].originals()
    assert public.absence_proven("0" * 64)                  # healthy, and the bytes are not stored
    assert not public.absence_proven(s["t1"].sha256)        # stored
    keep = public.index.with_name("index.keep")
    shutil.copy(public.index, keep)
    os.remove(public.index)
    try:
        assert not public.absence_proven("0" * 64)          # object files without their index prove nothing
    finally:
        shutil.copy(keep, public.index)


def test_each_condition_of_a_proven_absence_on_its_own(setup):
    """Every condition of ``absence_proven`` decides in one case of its own."""
    s = setup
    public = s["public"].originals()
    stored, absent = s["t1"].sha256, "0" * 64
    keep = public.index.with_name("index.keep")
    shutil.copy(public.index, keep)
    objects_away = public.directory / "objects.away"

    def restore():
        if public.index.exists():
            os.remove(public.index)
        shutil.copy(keep, public.index)
        if objects_away.exists():
            shutil.rmtree(public.objects, ignore_errors=True)
            objects_away.rename(public.objects)

    # a stored file whose row is gone from an index that still knows other originals: the file decides
    db = sqlite3.connect(public.index)
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'retrievals'"):
        db.execute(f'DROP TRIGGER "{name}"')
    db.execute("DELETE FROM retrievals WHERE sha256 = ?", (stored,))
    db.commit()
    db.close()
    assert not public.absence_proven(stored)
    restore()
    # an index without any retrieval beside stored files (created anew): it proves nothing for any original
    _new_empty_index(public.index)
    assert public.index.exists() and not public.absence_proven(absent)
    restore()
    # no index, but the objects folder (created together with the index) stands, even empty: a fault
    os.remove(public.index)
    public.objects.rename(objects_away)
    public.objects.mkdir()
    assert not public.absence_proven(absent)
    restore()
    # no index and no objects folder: a partition that was never created stores nothing
    os.remove(public.index)
    public.objects.rename(objects_away)
    assert public.absence_proven(absent)
    restore()
    # a healthy index that knows no retrieval, no object file: nothing is stored here
    _new_empty_index(public.index)
    public.objects.rename(objects_away)
    public.objects.mkdir()
    assert public.absence_proven(absent)
    # the same with a left-over file: proven only where the journal names the deletion
    (public.objects / "rest").write_bytes(b"x")
    assert not public.absence_proven(absent)
    assert public.absence_proven(absent, deletion_recorded=True)
    restore()
    # a symbolic link in place of the objects folder proves nothing, even to an empty folder beside an empty index
    _new_empty_index(public.index)
    public.objects.rename(objects_away)
    empty = public.directory / "leer"
    empty.mkdir()
    public.objects.symlink_to(empty)
    try:
        assert not public.absence_proven(absent)
    finally:
        public.objects.unlink()
        empty.rmdir()
        restore()
    # an objects folder that cannot be read proves nothing (its files are not seen, but they may be there)
    _new_empty_index(public.index)
    public.objects.rename(objects_away)
    sub = public.objects / "ab"
    sub.mkdir(parents=True)
    (sub / "datei").write_bytes(b"x")
    os.chmod(sub, 0)
    try:
        assert not public.absence_proven(absent)
    finally:
        os.chmod(sub, 0o700)
        restore()


def test_only_a_refusal_by_the_source_rules_among_the_store_answers_is_a_withdrawal(setup):
    """Every other answer of the store (the reader's own authority, a store that cannot be read, no rules known,
    damaged metadata, a malformed digest) is no proof: it hides and decides nothing."""
    from open_intelligence.data.original_store import StoreError
    ctx = setup["ctx"]
    assert ctx.refusal(setup["t1"].sha256, StoreError("restricted", "x"))[0] == "withdrawn"
    for code in ("denied", "store_unavailable", "no_rules", "corrupt_metadata", "invalid_digest", "missing_store"):
        assert ctx.refusal(setup["t1"].sha256, StoreError(code, "x"))[0] == "unavailable", code


def _journal(s, name, entry):
    directory = s["ctx"].root / "deletions"
    directory.mkdir(exist_ok=True)
    path = directory / name
    path.write_text(entry if isinstance(entry, str) else json.dumps(entry), encoding="utf-8")
    return path


def test_the_journal_of_deletions_counts_only_for_the_partitions_read_here_and_only_without_a_fault(setup):
    from open_intelligence.data.original_store import StoreError
    s = setup
    ctx, sha = s["ctx"], "2" * 64      # deleted: its bytes are gone, other files of the public area stay
    scopes_read = {store.scope for store in ctx.readable()}
    public = s["public"].originals()
    not_found = StoreError("not_found", "x")
    # left-over files beside an index without any retrieval: no proof without an entry of the journal
    _new_empty_index(public.index)
    assert ctx.refusal(sha, not_found)[0] == "unavailable"
    _journal(s, "fremd.json", {"sha256": sha, "scope": "ein-anderer-bereich"})
    _journal(s, "anderes.json", {"sha256": "1" * 64, "scope": "public"})
    _journal(s, "kaputt.json", "{kein json")
    assert not ctx.deletion_recorded(sha, scopes_read)
    assert ctx.refusal(sha, not_found)[0] == "unavailable"          # another workspace's deletion proves nothing
    target = _journal(s, "echt.away", {"sha256": sha, "scope": public.scope})
    link = s["ctx"].root / "deletions" / "link.json"
    link.symlink_to(target)
    assert not ctx.deletion_recorded(sha, scopes_read)              # an entry that is a link counts for nothing
    link.unlink()
    target.rename(target.with_name("echt.json"))
    assert ctx.deletion_recorded(sha, scopes_read)
    assert ctx.refusal(sha, not_found) == ("withdrawn", "the original was deleted here")
    # with the journal entry, a missing index beside the objects folder is still a fault
    os.remove(public.index)
    assert ctx.refusal(sha, not_found)[0] == "unavailable"


def test_removing_a_case_member_during_a_fault_keeps_its_reason_and_asks_to_try_again(setup):
    """``show_state``, which decides whether the reason of a removal may be kept, answers like the knowledge
    layer: a fault is no withdrawal, so the reason is neither replaced for good nor stored unchecked."""
    from open_intelligence.cases.store import REASON_DELETED, CaseError
    s = setup
    cases = s["cases"]
    member = next(m for m in cases.members("f") if m.sha256 == s["t1"].sha256)
    for fault in FAULTS:
        assert s["ctx"].show_state(s["t1"].sha256, (Operation.READ,), authority=AUTHORITY) == "ok"

        def during():
            assert s["ctx"].show_state(s["t1"].sha256, (Operation.READ,), authority=AUTHORITY) == "unavailable"
            with pytest.raises(CaseError, match="try again later"):
                cases.remove("f", member.id, reason="nicht mehr nötig", actor="jutta", authority=AUTHORITY)
        _fault_then_repair(s, fault, during)
        assert cases.removals("f", authority=AUTHORITY) == [], fault
    cases.remove("f", member.id, reason="nicht mehr nötig", actor="jutta", authority=AUTHORITY)
    assert [r["reason"] for r in cases.removals("f", authority=AUTHORITY)] == ["nicht mehr nötig"]
    assert REASON_DELETED != "nicht mehr nötig"

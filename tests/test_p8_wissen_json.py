"""Paket 8 (aenderung-a-1, neue-fehler-6; owner decision 6): what names a hidden claim's source or a hidden
Verlauf finding's Vorschrift and Fassungen is in no output of the knowledge layer, with or without ``--json``.

One marker word per field. It is visible while nothing is hidden and gone once something hides it; the stored row
keeps it (decision 6: hidden, not deleted):

- ``TITELMARKE``: the source reference (``attribution``) of a verbatim claim, the title of its original;
- ``7781``: the Vorschrift of a history reference (``key``, ``unit``, ``label``);
- ``ENTWURFMARKE``: the label of a Fassung the finding was computed from (``inputs``);
- ``at characters``: the detail of the last check of a piece of evidence;
- the first twelve hex digits of an HTML original's SHA-256: today's check of an older HTML quote
  (``status()["quote_today"]``, ``detail`` and ``text_missing``).

Synthetic originals, network refused (``test_knowledge.no_network``)."""

import json
import re
import sqlite3

import pytest

from fixed_rules import FixedRules
from open_intelligence.acquisition.common import LOCAL_FILE, RESEARCH_PURPOSE, private_file_restrictions
from open_intelligence.cases.store import CaseStore, FoundBy
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation, SourceRestrictions
from open_intelligence.data import content_contract
from open_intelligence.data.original_store import OriginalRecord
from open_intelligence.data.scope import ScopeContext
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge import store as knowledge_store
from open_intelligence.knowledge.store import KnowledgeStore
from test_cases import LAW_V1, LAW_V2
from test_knowledge import AUTHORITY, no_network, put, root  # noqa: F401 - fixtures

TITLE = "TITELMARKE"
UNIT = "7781"
FASSUNG = "ENTWURFMARKE"
CHECK = "at characters"
WORDING = "Der geschützte Satz der Quelle"
V1 = LAW_V1.replace("§ 2\n", f"§ {UNIT}\n")
V2 = LAW_V2.replace("§ 2\n", f"§ {UNIT}\n")


def names_unit(text) -> bool:
    """Whether ``text`` names the Vorschrift ``UNIT``: the number standing on its own, not four digits inside a
    uid, a digest or another random hex token of an output (Paket 9: such a match made the tests flaky)."""
    return re.search(rf"(?<![0-9A-Za-z-]){UNIT}(?![0-9A-Za-z-])", text or "") is not None


def cli(root, *args) -> tuple[int, str]:
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = knowledge_cli.main([*map(str, args), "--actor", "tester", "--store", str(root), "--workspace", "fall"])
    return code, out.getvalue()


def _verbatim(root):
    """A verbatim claim from a private original whose file name is the marker (its attribution since Paket 10),
    linked to an entry, checked once."""
    rules = FixedRules()
    store = KnowledgeStore(ScopeContext.workspace(root, "fall", rules=rules), AUTHORITY)
    record = OriginalRecord(f"Vorne. {WORDING}. Hinten.".encode(), LOCAL_FILE, "document", "q.txt",
                            "https://example.test/q.txt", "https://example.test/q.txt", "2026-11-24T10:00:00+00:00",
                            "text/plain", 200, {"original_filename": TITLE})
    original = context(root, "fall").originals().put(record, restrictions=private_file_restrictions(),
                                                     authority=AUTHORITY).retrieval
    made = store.add_verbatim_claim(sha256=original.sha256, quote=WORDING, actor="tester")
    entry = store.add_entry(kind="organisation", identity="lobbyregister:R5", title="Verband", actor="tester")
    store.link(("claim", str(made["claim"])), "concerns", ("entry", str(entry)), actor="tester")
    store.verify(made["claim"], actor="tester")
    return store, rules, made["claim"], entry


def _outputs(root, claim, entry) -> dict[str, str]:
    return {"show --json": cli(root, "show", claim, "--json")[1],
            "claim list --json": cli(root, "claim", "list", "--json")[1],
            "entry show --json": cli(root, "entry", "show", entry, "--json")[1],
            "show": cli(root, "show", claim)[1]}


def _hide(how, store, rules, claim):
    if how == "rule withdrawn":
        rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
        return
    target = claim if how == "claim" else store.evidence(claim)[0]["text_version"]
    assert cli(store.ctx.root, "block", how, target, "--reason", "legal_requirement")[0] == 0


@pytest.mark.parametrize("how", ["text_version", "claim", "rule withdrawn"])
def test_the_source_reference_of_a_hidden_claim_is_in_no_json_output(root, how):
    store, rules, claim, entry = _verbatim(root)
    shown = _outputs(root, claim, entry)
    for name in ("show --json", "claim list --json", "entry show --json"):
        assert TITLE in shown[name], name                # the marker: visible while nothing is hidden
    assert store.claim(claim)["attribution"] == f"Laut {TITLE}"
    _hide(how, store, rules, claim)
    assert store.claim(claim)["text"] is None and store.claim(claim)["attribution"] is None
    assert store.claims()[0]["attribution"] is None and store.entry_view(entry)["claims"][0]["attribution"] is None
    if how != "rule withdrawn":   # the command line reads the rules of the store, not this test's FixedRules
        for name, out in _outputs(root, claim, entry).items():
            assert TITLE not in out and WORDING not in out, name
    with sqlite3.connect(store.path) as db:   # hidden, not deleted (decision 6)
        assert db.execute("SELECT attribution FROM claims WHERE id = ?", (claim,)).fetchone()[0] == f"Laut {TITLE}"


def test_a_hidden_claim_whose_text_is_released_shows_its_source_reference_again(root):
    store, _, claim, _ = _verbatim(root)
    store.block("text_version", store.evidence(claim)[0]["text_version"], reason="legal_requirement", actor="tester")
    assert store.claim(claim)["attribution"] is None
    store.release_text(claim, actor="tester", note="wiederholt nichts Gesperrtes")
    assert store.claim(claim)["attribution"] == f"Laut {TITLE}"


def test_the_check_details_of_hidden_evidence_are_in_no_output(root):
    store, _, claim, entry = _verbatim(root)
    assert CHECK in _outputs(root, claim, entry)["show --json"]
    store.block("evidence", store.evidence(claim)[0]["id"], reason="legal_requirement", actor="tester")
    shown = store.evidence(claim)[0]
    assert shown["last_check"]["detail"] is None and shown["last_check"]["result"] == "ok"
    for name, out in _outputs(root, claim, entry).items():
        assert CHECK not in out, name


def test_the_detail_of_a_withdrawal_is_hidden_with_the_evidence_and_its_cause_stays(root):
    store, rules, claim, _ = _verbatim(root)
    rules.table[LOCAL_FILE] = SourceRestrictions(RESEARCH_PURPOSE, frozenset({Operation.READ}))
    shown = store.evidence(claim)[0]
    assert shown["hidden"] and shown["invalidated"]["cause"] == "withdrawn"
    assert shown["invalidated"]["detail"] is None and shown["last_check"]["detail"] is None
    with sqlite3.connect(store.path) as db:   # stored as before
        assert db.execute("SELECT detail FROM invalidations").fetchone()[0]


# -- a hidden Verlauf finding (neue-fehler-6) ---------------------------------------------------------------

def _history(root):
    t1, t2 = put(root, V1, "v1.txt", None), put(root, V2, "v2.txt", None)
    cases = CaseStore(context(root, "fall"))
    cases.create("f", title="F", actor="tester")
    letter = put(root, "Brief: ein Schreiben zum Verfahren.", "brief.txt")
    cases.add("f", letter.sha256, role="source", label="Brief", authority=AUTHORITY, actor="tester",
              found_by=FoundBy.of("manual"))
    for original, kind, date, label in ((t1, "gesetzentwurf", "2026-01-01", FASSUNG),
                                        (t2, "gesetzesbeschluss", "2026-03-01", "Beschluss")):
        cases.add("f", original.sha256, role="target", label=label, authority=AUTHORITY, actor="tester",
                  found_by=FoundBy.of("manual", kind=kind, date=date))
    store = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = store.add_claim("Eigene Worte zum Verfahren.", kind="tatsache", rendering="sinngemaess",
                            actor="tester", case="f")
    added = store.add_history(claim, designation=f"§ {UNIT}", version="T2", actor="tester")
    return store, claim, added, t1


@pytest.mark.parametrize("how", ["history_ref", "evidence", "claim", "delete", "fassung withdrawn"])
def test_a_hidden_history_reference_names_neither_its_vorschrift_nor_its_fassungen(root, how):
    store, claim, added, t1 = _history(root)
    ref = store.history_ref(added["history_ref"])
    assert UNIT in ref["key"] and UNIT in ref["unit"] and UNIT in ref["label"]
    assert FASSUNG in [i["label"] for i in ref["inputs"]]
    before = {"show --json": cli(root, "show", claim, "--json")[1], "show": cli(root, "show", claim)[1]}
    assert UNIT in before["show"] and f"Verlauf § {UNIT}" in before["show"]
    if how == "fassung withdrawn":
        context(root, None).originals().delete(t1.retrieval_id, authority=AUTHORITY)
    else:
        kind, target = {"history_ref": ("history_ref", added["history_ref"]),
                        "evidence": ("evidence", added["evidence"]), "claim": ("claim", claim),
                        "delete": ("history_ref", added["history_ref"])}[how]
        store.block(kind, target, reason="legal_requirement", actor="tester", delete=how == "delete")
    ref = store.history_ref(added["history_ref"])
    assert ref["hidden"] and ref["snapshot"] is None
    assert (ref["key"], ref["unit"], ref["label"]) == (None, None, None)
    assert [i["label"] for i in ref["inputs"]] == [None, None]
    assert [i["sha256"] for i in ref["inputs"]][0] == t1.sha256 and ref["version_sha256"]   # SHA-256 values stay
    assert ref["family"] == "provision" and ref["inputs"][0]["kind"] == "gesetzentwurf"
    for name, out in {"show --json": cli(root, "show", claim, "--json")[1], "show": cli(root, "show", claim)[1]}.items():
        assert not names_unit(out) and FASSUNG not in out, name
    assert "Verlauf [gesperrt]" in cli(root, "show", claim)[1]


def test_a_visible_history_reference_is_given_out_as_before(root):
    store, claim, added, _ = _history(root)
    ref = store.history_ref(added["history_ref"])
    assert ref["hidden"] is None and ref["key"] == f"provision|§ {UNIT}" and ref["label"] == f"§ {UNIT}"
    assert ref["snapshot"]["version"]["label"] == "Beschluss"


# -- one list of what of a claim is its own wording -------------------------------------------------------

def test_every_wording_column_of_a_claim_is_hidden_with_its_text_or_named_as_kept():
    """A new wording column of ``claims`` is hidden with the text by construction, or named here as kept."""
    kept = {"created_by"}   # the person's name (E-4), not the source's
    wording = {c for c, cls in content_contract.COLUMNS["wissen.sqlite3"]["claims"].items()
               if cls == content_contract.WORDING}
    assert set(getattr(knowledge_store, "CLAIM_OWN_WORDING", ())) == wording - kept


def test_the_redaktion_page_of_a_hidden_verlauf_shows_no_vorschrift(root):
    from test_redaktion import client
    store, claim, added, _ = _history(root)
    c = client(root)
    assert f"§ {UNIT}" in c.get(f"/aussage/{claim}").text
    store.block("history_ref", added["history_ref"], reason="legal_requirement", actor="tester")
    page = client(root).get(f"/aussage/{claim}")
    assert page.status_code == 200 and not names_unit(page.text) and FASSUNG not in page.text


def test_json_output_of_a_hidden_claim_still_parses_and_names_its_state(root):
    store, _, claim, _ = _verbatim(root)
    store.block("claim", claim, reason="legal_requirement", actor="tester")
    data = json.loads(cli(root, "show", claim, "--json")[1])
    assert data["claim"]["attribution"] is None and data["claim"]["text_hidden"]


# -- what a check finds now (show --verify, the export preflight) -------------------------------------------------

def _verified(root, claim) -> dict[str, str]:
    return {"show --verify": cli(root, "show", claim, "--verify")[1],
            "show --verify --json": cli(root, "show", claim, "--verify", "--json")[1]}


def _stored_details(store) -> list[str]:
    with sqlite3.connect(store.path) as db:   # hidden, not deleted (decision 6)
        return [d for (d,) in db.execute("SELECT detail FROM verifications ORDER BY id")]


def test_a_check_run_now_names_no_place_of_the_evidence_of_a_blocked_claim(root):
    store, _, claim, _ = _verbatim(root)
    before = _verified(root, claim)
    for name, out in before.items():
        assert CHECK in out, name                       # the marker: visible while nothing is hidden
    store.block("claim", claim, reason="legal_requirement", actor="tester")
    after = _verified(root, claim)
    for name, out in after.items():
        assert CHECK not in out, name
    assert ": ok (stored-text)" in after["show --verify"]
    verified = json.loads(after["show --verify --json"])["verified"]
    assert [(v["result"], v["method"], v["detail"]) for v in verified] == [("ok", "stored-text", None)]
    assert all(CHECK in d for d in _stored_details(store))   # every check stored with its detail, as before


def test_a_display_decision_that_fails_rolls_back_no_check_and_names_nothing(root, monkeypatch):
    """C4: whether a check's detail may be given out is decided after the checks were recorded. If that decision
    cannot be made (``_hidden_evidence`` raises once the checks are written), the checks stay recorded with their
    details and the outcomes are given out without any detail (fail closed)."""
    from open_intelligence.data.original_store import StoreError
    store, _, claim, _ = _verbatim(root)
    baseline = len(_stored_details(store))
    real = KnowledgeStore._hidden_evidence

    def fails_once_written(self, db, item):
        if db.execute("SELECT count(*) FROM verifications").fetchone()[0] > baseline:
            raise StoreError("store_unavailable", "block data cannot be read")
        return real(self, db, item)
    monkeypatch.setattr(KnowledgeStore, "_hidden_evidence", fails_once_written)
    outcomes = KnowledgeStore(store.ctx, AUTHORITY).verify(claim, actor="tester")
    assert outcomes and [(o["result"], o["detail"]) for o in outcomes] == [("ok", None)] * len(outcomes)
    details = _stored_details(store)
    assert len(details) == baseline + len(outcomes) and all(CHECK in d for d in details[baseline:])


@pytest.fixture
def finding_missing(monkeypatch):
    """The newer Verlauf no longer has the finding; the reason names the Vorschrift."""
    monkeypatch.setattr(knowledge_store.history_refs, "find_again",
                        lambda record, ref: ("missing", f"„§ {UNIT}“ is no longer found in this Fassung"))


@pytest.mark.parametrize("blocked", [False, True])
@pytest.mark.parametrize("json_out", [False, True])
def test_a_check_run_now_names_no_vorschrift_of_a_blocked_verlauf_claim(root, finding_missing, blocked, json_out):
    store, claim, _, _ = _history(root)
    if blocked:
        store.block("claim", claim, reason="legal_requirement", actor="tester")
    out = cli(root, "show", claim, "--verify", *(["--json"] if json_out else []))[1]
    assert names_unit(out) is not blocked and names_unit(cli(root, "show", claim)[1]) is not blocked
    if json_out:
        verified = json.loads(out)["verified"]
        assert [(v["result"], v["method"]) for v in verified] == [("changed", "recomputed")]
        assert verified[0]["detail"] is None if blocked else names_unit(verified[0]["detail"])
    else:
        assert ": changed (recomputed) – " in out
    assert UNIT in _stored_details(store)[-1]


@pytest.mark.parametrize("blocked", [False, True])
def test_the_export_obstacle_of_a_check_names_no_vorschrift_of_a_blocked_claim(root, finding_missing, blocked):
    from open_intelligence.knowledge.articles import Articles
    from open_intelligence.knowledge.export import Exporter
    store, claim, _, _ = _history(root)
    articles = Articles(store)
    articles.create("bericht", title="Bericht", actor="tester")
    articles.save("bericht", f"# Bericht\n\nEin eigener Absatz [[A{claim}]].\n", actor="tester")
    if blocked:
        store.block("claim", claim, reason="legal_requirement", actor="tester")
    obstacles = Exporter(articles).preflight("bericht", purpose="Weitergabe")["obstacles"]
    mine = [o for o in obstacles if o.startswith(f"claim A{claim}: evidence ")]
    assert len(mine) == 1 and "changed" in mine[0]
    assert names_unit(mine[0]) is not blocked
    assert UNIT in _stored_details(store)[-1]


def test_a_hidden_reference_adds_no_label_to_a_fassung_that_has_none():
    row = {"key": "k", "unit": "u", "label": "l", "snapshot": "{}", "processing": "{}",
           "inputs": json.dumps([{"sha256": "a", "kind": "gesetzentwurf"}, {"sha256": "b", "label": FASSUNG}])}
    shown = knowledge_store._shown_ref(row, "blocked")
    assert shown["inputs"] == [{"sha256": "a", "kind": "gesetzentwurf"}, {"sha256": "b", "label": None}]
    assert knowledge_store._shown_ref(row, None)["inputs"][1]["label"] == FASSUNG


# -- evidence hidden while its claim is not blocked (a permission that cannot be checked) ---------------------------

@pytest.mark.parametrize("how", ["verify", "show --verify", "show --verify --json"])
def test_a_check_run_now_names_no_vorschrift_of_evidence_whose_permission_is_not_checkable(root, finding_missing,
                                                                                         monkeypatch, how):
    """The detail is hidden by the evidence's own state (``_hidden_evidence``), not only by a block of its claim.
    One run each: the first check records the changed finding, after which the evidence is no longer active."""
    store, claim, _, _ = _history(root)
    monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha256, cache=None: ("unavailable", "index damaged"))
    assert store.evidence(claim)[0]["hidden"] == "permission not checkable"
    assert not store.claim(claim)["hidden"]                     # the claim itself is not blocked
    if how == "verify":
        verified = store.verify(claim, actor="tester")
        assert [(v["result"], v["method"], v["detail"]) for v in verified] == [("changed", "recomputed", None)]
    else:
        out = cli(root, "show", claim, *how.split()[1:])[1]
        assert not names_unit(out)
        if how.endswith("--json"):
            verified = json.loads(out)["verified"]
            assert [(v["result"], v["method"], v["detail"]) for v in verified] == [("changed", "recomputed", None)]
        else:
            assert ": changed (recomputed) – " in out
    assert UNIT in _stored_details(store)[-1]                   # stored with its detail, as before


# -- today's check of an older HTML quote (``status()["quote_today"]``) ---------------------------------------------

def _old_html_quote(root, monkeypatch):
    """A quote in the page source of an HTML original whose text version of today is not stored
    (``test_html_text._old_quote``)."""
    from test_html_text import _old_quote, page
    knowledge, claim, retrieval, old = _old_quote(root, monkeypatch, page("<p>Der Verband fordert einen Deckel.</p>"),
                                                  "einen Deckel.")
    return knowledge, claim, retrieval.sha256[:12], old["evidence"]


def _no_text_gained(monkeypatch):
    """The command line as the Redaktion: it gains no text on the spot (``gain_text`` false)."""
    monkeypatch.setattr(knowledge_cli, "KnowledgeStore",
                        lambda ctx, authority, **kw: KnowledgeStore(ctx, authority, gain_text=False, **kw))


QUOTE_HIDDEN = ["claim", "permission not checkable", "evidence hidden now"]


def _hide_quote(how, knowledge, claim, evidence, monkeypatch):
    """Hide the quote ``evidence`` of ``claim``: its claim blocked; every original not checkable (the quote leaves
    today's check, ``_unverifiable``); or the evidence hidden by its own state while it stays in today's check and its
    claim is not blocked (a withdrawal asked now, ``_withdrawn_now``, which the store gives only to evidence recorded
    as changed: set here for this quote, so that a hiding rule narrowed to the claim's block is caught)."""
    if how == "claim":
        knowledge.block("claim", claim, reason="legal_requirement", actor="tester")
    elif how == "permission not checkable":
        monkeypatch.setattr(KnowledgeStore, "_permission",
                            lambda self, sha256, cache=None: ("unavailable", "index damaged"))
    else:
        own = KnowledgeStore._hidden_evidence
        monkeypatch.setattr(KnowledgeStore, "_hidden_evidence",
                            lambda self, db, row: own(self, db, row) or (row["id"] == evidence and "withdrawn") or None)


@pytest.mark.parametrize("how", QUOTE_HIDDEN)
def test_todays_check_of_a_hidden_quote_names_not_its_original(root, monkeypatch, how):
    """A hidden quote stays in its evidence state with today's state only (a blocked piece of evidence leaves it)."""
    from test_redaktion import client
    knowledge, claim, marker, evidence = _old_html_quote(root, monkeypatch)
    _no_text_gained(monkeypatch)
    read_only = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True)   # as research, shares, packages
    today = read_only.status(claim)["quote_today"][evidence]
    assert today["state"] == "unavailable" and marker in today["detail"] and marker in today["text_missing"]
    before = {"show --json": cli(root, "show", claim, "--json")[1], "show": cli(root, "show", claim)[1],
              "page": client(root).get(f"/aussage/{claim}").text}
    for name, out in before.items():
        assert marker in out, name                       # the marker: visible while nothing is hidden
    _hide_quote(how, knowledge, claim, evidence, monkeypatch)
    assert not KnowledgeStore(context(root, "fall"), AUTHORITY).claim(claim)["hidden"] or how == "claim"
    found = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).status(claim)["quote_today"]
    if how == "permission not checkable":
        assert evidence not in found                     # not checked today at all
    else:
        assert found[evidence] == {"state": "unavailable", "detail": None, "text_missing": None}   # the state stays
        shown = json.loads(cli(root, "show", claim, "--json")[1])["status"]["quote_today"]
        assert shown == {str(evidence): found[evidence]}
    after = {"show --json": cli(root, "show", claim, "--json")[1], "show": cli(root, "show", claim)[1],
             "page": client(root).get(f"/aussage/{claim}").text}
    for name, out in after.items():
        assert marker not in out and "text prepare" not in out, name
    assert "(None)" not in after["show"] and "(None)" not in after["page"]


def test_todays_check_of_a_visible_quote_is_given_out_as_before(root, monkeypatch):
    knowledge, claim, marker, evidence = _old_html_quote(root, monkeypatch)
    today = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).status(claim)["quote_today"][evidence]
    assert set(today) == {"state", "detail", "text_missing"} and today["text_missing"] in today["detail"]


# -- evidence whose original cannot be checked now, on the claim page -------------------------------------------

def test_evidence_whose_original_is_not_checkable_shows_no_label_quote_or_sha(root, monkeypatch):
    from test_redaktion import client
    store, _, claim, _ = _verbatim(root)
    sha16 = store.text_version(store.evidence(claim)[0]["text_version"])["original_sha256"][:16]
    markers = {"label": TITLE, "quote": WORDING, "SHA-256": sha16}
    page = client(root).get(f"/aussage/{claim}").text
    for name, marker in markers.items():
        assert marker in page, name                     # the marker: visible while the permission is checkable
    monkeypatch.setattr(KnowledgeStore, "_permission", lambda self, sha256, cache=None: ("unavailable", "index damaged"))
    view = KnowledgeStore(context(root, "fall"), AUTHORITY).evidence_view(claim)[0]
    assert view["hidden"] == "permission not checkable"
    assert view["quote"] is None and "title" not in view and "version" not in view and "excerpt" not in view
    page = client(root).get(f"/aussage/{claim}")
    assert page.status_code == 200
    for name, marker in markers.items():
        assert marker not in page.text, name


# -- a claim with a Verlauf finding and an older HTML quote (the two hidden sets of ``_status_rows``) ---------------

def _both(root, monkeypatch):
    """A Verlauf claim (``_history``) that also quotes the page source of an HTML original in its case whose text
    version of today is not stored (``test_html_text._old_quote``)."""
    from open_intelligence.documents import source_text
    from test_html_text import page, stored
    store, claim, _, _ = _history(root)
    retrieval = stored(root, page("<p>Der Verband fordert einen Deckel.</p>"))
    CaseStore(context(root, "fall")).add("f", retrieval.sha256, role="source", label="Seite", authority=AUTHORITY,
                                         actor="tester", found_by=FoundBy.of("manual"))
    monkeypatch.setattr(source_text, "text_of", lambda r, c, p=None: (c.decode("utf-8"), source_text.PAGE_SOURCE))
    added = store.add_quote(claim, sha256=retrieval.sha256, quote="einen Deckel.", actor="tester")
    monkeypatch.undo()
    assert added["status"] == "verified"
    assert {e["kind"] for e in store.evidence(claim)} == {"history", "quote"}
    return store, claim, retrieval.sha256[:12], added["evidence"]


def test_a_visible_claim_with_a_verlauf_and_an_older_html_quote_gives_todays_check_as_before(root, monkeypatch):
    store, claim, marker, evidence = _both(root, monkeypatch)
    _no_text_gained(monkeypatch)
    today = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).status(claim)["quote_today"][evidence]
    assert today["state"] == "unavailable" and marker in today["detail"] and marker in today["text_missing"]
    code, out = cli(root, "show", claim, "--json")
    assert code == 0 and marker in json.loads(out)["status"]["quote_today"][str(evidence)]["detail"]
    assert UNIT in cli(root, "show", claim)[1]           # the Verlauf stays visible as well


@pytest.mark.parametrize("how", QUOTE_HIDDEN)
def test_a_hidden_quote_of_a_claim_with_a_verlauf_names_not_its_original(root, monkeypatch, how):
    from test_redaktion import client
    store, claim, marker, evidence = _both(root, monkeypatch)
    _no_text_gained(monkeypatch)
    _hide_quote(how, store, claim, evidence, monkeypatch)
    status = KnowledgeStore(context(root, "fall"), AUTHORITY, read_only=True).status(claim)
    assert marker not in json.dumps(status, default=str)
    outputs = {"show --json": cli(root, "show", claim, "--json"), "show": cli(root, "show", claim)}
    for name, (code, out) in outputs.items():
        assert code == 0 and marker not in out, name
    assert json.loads(outputs["show --json"][1])["claim"]["id"] == claim
    page = client(root).get(f"/aussage/{claim}")
    assert page.status_code == 200 and marker not in page.text


# -- relationships to an original that may not be shown (review L2) -----------------------------------------------

def _related_original(root):
    """A second original, assigned to a topic and mentioned by the verbatim claim: the relationships name it."""
    store, rules, claim, _ = _verbatim(root)
    other = put(root, "Ein anderes Dokument mit eigenem Inhalt.", "anderes.txt")
    topic = store.add_topic("zuordnung", title="Zuordnung", actor="tester")
    assigned = store.assign(topic, "original", other.sha256, actor="tester")
    mentioned = store.link(("claim", str(claim)), "mentions", ("original", other.sha256), actor="tester")
    return store, claim, topic, other.sha256, assigned, mentioned


def test_a_relationship_to_a_blocked_original_names_it_in_no_output(root):
    """Marker: the full SHA-256 and its first twelve digits. The relationship keeps its number, kinds and relation;
    the topic's ``originals`` leave the blocked original out; stored as before."""
    from test_redaktion import client
    store, claim, topic, sha, assigned, mentioned = _related_original(root)
    outputs = lambda: {"show --json": cli(root, "show", claim, "--json")[1],      # noqa: E731
                       "entry show --json": cli(root, "entry", "show", topic, "--json")[1],
                       "redaktion entry": client(root).get(f"/eintrag/{topic}").text}
    before = outputs()
    for name in ("show --json", "entry show --json"):
        assert sha in before[name], name                  # named while it may be shown
    assert store.entry_view(topic)["originals"] == [sha]
    version = store.prepare_text(sha, actor="tester")
    store.block("text_version", version["id"], reason="legal_requirement", actor="tester")
    for name, out in outputs().items():
        assert sha not in out and sha[:12] not in out, name
    view = store.entry_view(topic)
    assert view["originals"] == []
    assert [(a["link"], a["kind"], a["ident"], a["relation"]) for a in view["assignments"]] == [
        (assigned, "original", None, "part_of")]
    links = {link["id"]: link for link in store.links("claim", str(claim))}
    assert (links[mentioned]["to_kind"], links[mentioned]["to_id"], links[mentioned]["relation"]) == (
        "original", None, "mentions")
    shown = json.loads(cli(root, "show", claim, "--json")[1])
    assert [(link["id"], link["to_id"]) for link in shown["links"] if link["id"] == mentioned] == [(mentioned, None)]
    with sqlite3.connect(store.path) as db:               # hidden, not deleted (decision 6)
        assert db.execute("SELECT to_id FROM links WHERE id = ?", (mentioned,)).fetchone()[0] == sha


def test_a_relationship_to_a_visible_original_is_given_out_as_before(root):
    store, claim, topic, sha, assigned, mentioned = _related_original(root)
    view = store.entry_view(topic)
    assert view["originals"] == [sha]
    assert [(a["link"], a["ident"]) for a in view["assignments"]] == [(assigned, sha)]
    assert {link["id"]: link["to_id"] for link in store.links("claim", str(claim))}[mentioned] == sha


@pytest.mark.parametrize("state", ["withdrawn", "unavailable"])
def test_a_relationship_to_an_original_withdrawn_or_not_checkable_names_it_in_no_json_output(root, monkeypatch,
                                                                                             state):
    """The scope of ``_hide_notes`` is every state other than ``ok``, not only ``blocked``: an original withdrawn
    (proven) or whose permission cannot be checked now is not named by ``show --json`` or ``entry show --json``
    either. Marker: its full SHA-256 and its first twelve digits."""
    store, claim, topic, sha, assigned, mentioned = _related_original(root)
    outputs = lambda: {"show --json": cli(root, "show", claim, "--json")[1],      # noqa: E731
                       "entry show --json": cli(root, "entry", "show", topic, "--json")[1]}
    for name, out in outputs().items():
        assert sha in out, name                          # named while it may be shown
    real = ScopeContext.show_states
    monkeypatch.setattr(ScopeContext, "show_states", lambda self, sha256s, operations, *, authority: {
        digest: (state if digest == sha else found)
        for digest, found in real(self, sha256s, operations, authority=authority).items()})
    for name, out in outputs().items():
        assert sha not in out and sha[:12] not in out, name
        json.loads(out)
    shown = json.loads(outputs()["show --json"])
    assert [(link["id"], link["to_id"]) for link in shown["links"] if link["id"] == mentioned] == [(mentioned, None)]
    with sqlite3.connect(store.path) as db:               # hidden, not deleted
        assert db.execute("SELECT to_id FROM links WHERE id = ?", (mentioned,)).fetchone()[0] == sha

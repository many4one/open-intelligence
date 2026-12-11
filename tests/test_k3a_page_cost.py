"""K3a (#198 section 4.6), measured at 100,000 documents: three pages no longer read the whole holdings.

- The page of a claim asks for the claims that correct it (``KnowledgeStore.claims(supersedes=…)``) and no
  longer reads every claim of the case, or every claim without a case, to pick them out.
- The page of the cases shows how many claims each case has (``KnowledgeStore.claim_counts``) and reads no
  claim for it.
- The library (``/quellen``) reads text version, search index and the decision about external models for the
  rows of the page it shows; the filter ``stand`` still selects by text version and index of every original.

Held here: each of the three gives what it gave before (the rows and numbers of ``claims()``, the rows of the
library with real blocks), and none of the pages costs more when more is stored behind it.
"""

import re

import pytest

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data.original_store import OperatorAuthority
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import sources
from open_intelligence.redaktion.app import Config, create_app
from starlette.testclient import TestClient
from test_k3a_redaktion import BASE, TOKEN, Counted, library_rows, redaktion, text
from test_knowledge import STATEMENT, put, root, store  # noqa: F401

EVERYTHING = OperatorAuthority("tester", "open-source-research", frozenset({
    Operation.READ, Operation.PROCESS, Operation.PERSIST, Operation.DELETE, Operation.REFERENCE}), "test")


def claim(store, words: str, **more) -> int:
    return store.add_claim(words, kind="quellenaussage", rendering="sinngemaess", actor="tester", **more)


@pytest.fixture
def corrected(store, root):
    """Claims with and without a case, corrections of them in the same and in another case, a blocked
    correction, and a case that was deleted and made again under its name."""
    cases = CaseStore(context(root, "fall"))
    for name in ("depot", "rente", "alt"):
        cases.create(name, title=name.title(), actor="tester")
    made = {"depot": claim(store, "Im Depot gilt ein Deckel.", case="depot"),
            "rente": claim(store, "Die Rente steigt.", case="rente"),
            "alt": claim(store, "Eine alte Aussage.", case="alt"),
            "frei": claim(store, "Eine Aussage ohne Fall.")}
    made["depot-2"] = claim(store, "Im Depot gilt ein Deckel von 1 %.", case="depot", supersedes=made["depot"])
    made["depot-3"] = claim(store, "Im Depot gilt ein fester Deckel.", case="depot", supersedes=made["depot"])
    made["depot-fremd"] = claim(store, "Der Deckel gilt auch für die Rente.", case="rente", supersedes=made["depot"])
    made["depot-frei"] = claim(store, "Der Deckel gilt überall.", supersedes=made["depot"])
    made["frei-2"] = claim(store, "Eine genauere Aussage ohne Fall.", supersedes=made["frei"])
    made["frei-depot"] = claim(store, "Dieselbe Aussage im Depot.", case="depot", supersedes=made["frei"])
    made["alt-2"] = claim(store, "Eine neuere alte Aussage.", case="alt", supersedes=made["alt"])
    store.block("claim", made["depot-3"], reason="privacy", actor="tester")
    cases.delete("alt", authority=EVERYTHING, actor="tester")
    cases.create("alt", title="Alt, neu", actor="tester")
    made["alt-neu"] = claim(store, "Eine Aussage des neuen Falls.", case="alt")
    return made


# -- claims(supersedes=…) -----------------------------------------------------------------------------------

@pytest.mark.parametrize("case", [None, "", "depot", "rente", "alt", "unbekannt"])
def test_the_claims_that_correct_one_are_those_the_whole_list_names(store, corrected, case):
    """For every claim and every case: the rows ``claims(case=…, supersedes=…)`` gives are the rows of
    ``claims(case=…)`` that name this claim, whole and in the same order (also a blocked one, without text)."""
    listed = store.claims(case=case)
    for old in list(corrected.values()) + [10 ** 9]:
        assert store.claims(case=case, supersedes=old) == [c for c in listed if c["supersedes"] == old]


def test_the_corrections_of_a_claim_are_found_at_all(store, corrected):
    """The comparison above is not one of empty lists."""
    assert [c["id"] for c in store.claims(case="depot", supersedes=corrected["depot"])] == [
        corrected["depot-2"], corrected["depot-3"]]
    assert [c["id"] for c in store.claims(supersedes=corrected["depot"])] == [
        corrected[name] for name in ("depot-2", "depot-3", "depot-fremd", "depot-frei")]
    blocked = store.claims(case="depot", supersedes=corrected["depot"])[1]
    assert blocked["hidden"] and blocked["text"] is None
    # the correction of a claim of the deleted case belongs to no case, as the claim it corrects
    assert store.claims(case="alt", supersedes=corrected["alt"]) == []
    assert [c["id"] for c in store.claims(supersedes=corrected["alt"])] == [corrected["alt-2"]]


def options(page: str) -> list[str]:
    """The claims the page of a claim offers as its correction."""
    return re.findall(r'<option value="(\d+)">A\d+</option>', page.split('name="replacement"')[1].split("</select>")[0])


def test_the_page_of_a_claim_offers_the_corrections_it_offered_before(root, store, corrected, tmp_path):
    _, client = redaktion(root, tmp_path)
    for name, expected in (("depot", ["depot-2", "depot-3"]), ("frei", ["frei-2"]), ("rente", []), ("alt", [])):
        page = client.get(f"/aussage/{corrected[name]}")
        assert page.status_code == 200
        assert options(page.text) == [str(corrected[other]) for other in expected], name


def rows_read(monkeypatch, client, address: str) -> int:
    """How many claim rows the store reads for one page."""
    read, row = [], KnowledgeStore._claim_row

    def counted(self, db, claim_id, present=None):
        read.append(claim_id)
        return row(self, db, claim_id, present)
    with monkeypatch.context() as patch:
        patch.setattr(KnowledgeStore, "_claim_row", counted)
        assert client.get(address).status_code == 200
    return len(read)


@pytest.mark.parametrize("case", ["", "depot"], ids=["without a case", "in a case"])
def test_the_page_of_a_claim_reads_no_claim_more_when_more_claims_are_stored(root, store, tmp_path, monkeypatch,
                                                                             case):
    if case:
        CaseStore(context(root, "fall")).create(case, title="Depot", actor="tester")
    shown = claim(store, "Die gezeigte Aussage.", case=case)
    claim(store, "Ihre Korrektur.", case=case, supersedes=shown)
    _, client = redaktion(root, tmp_path)
    found = []
    for more in (3, 12):
        for number in range(more):
            claim(store, f"Eine weitere Aussage {more}/{number}.", case=case)
        found.append(rows_read(monkeypatch, client, f"/aussage/{shown}"))
    assert found[0] == found[1], f"claim rows read with 3 more claims: {found[0]}, with 15 more: {found[1]}"


# -- claim_counts -------------------------------------------------------------------------------------------

def counted_from_the_list(store) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in store.claims():
        counts[row["case_name"]] = counts.get(row["case_name"], 0) + 1
    return counts


def test_the_numbers_of_claims_are_those_of_the_list(store, corrected):
    """Counted as ``claims()`` lists them: a blocked claim counts, a claim of the deleted case belongs to no
    case and not to the new case of that name."""
    counts = store.claim_counts()
    assert counts == counted_from_the_list(store)
    assert counts == {"depot": 4, "rente": 2, "alt": 1, "": 5}


def test_a_store_without_claims_counts_nothing(store):
    assert store.claim_counts() == {} == counted_from_the_list(store)


def test_the_page_of_the_cases_shows_these_numbers_and_reads_no_claim(root, store, corrected, tmp_path,
                                                                      monkeypatch):
    _, client = redaktion(root, tmp_path)
    page = client.get("/faelle").text
    shown = {name: int(number) for name, number in
             re.findall(r'href="/fall/([a-z-]+)".*?<td>(\d+)</td></tr>', page, flags=re.S)}
    assert shown == {"depot": 4, "rente": 2, "alt": 1}
    assert "5 Aussagen gehören zu keinem Fall." in text(page)
    assert rows_read(monkeypatch, client, "/faelle") == 0


def test_the_page_of_the_cases_brings_no_evidence_up_to_date_and_asks_for_no_permission(root, store, corrected,
                                                                                         tmp_path, monkeypatch):
    """What made the page expensive: the reconciliation of every claim's evidence with its originals
    (``_sweep``) and the permission of every original (``_permission``). The numbers need neither."""
    _, client = redaktion(root, tmp_path)
    asked = []
    for name in ("_sweep", "_permission", "_sweep_blocks"):
        monkeypatch.setattr(KnowledgeStore, name, lambda *args, _name=name, **more: asked.append(_name))
    assert client.get("/faelle").status_code == 200 and asked == []


# -- the library: the filter ``stand`` and the rows of a page -------------------------------------------------

@pytest.fixture
def library(root, store):
    """More originals than two pages hold; every third has a text version, and of these every second one that
    is blocked (an original whose text version is blocked is not listed at all: the gate of the library)."""
    originals = [put(root, f"Dokument {number}: {STATEMENT}", f"dokument-{number:03}.txt")
                 for number in range(2 * sources.PAGE_SIZE + 12)]
    with_text, blocked = [], []
    for number, original in enumerate(originals):
        if number % 3 == 0:
            version = store.prepare_text(original.sha256, actor="tester")
            if number % 6 == 0:
                store.block("text_version", version["id"], reason="privacy", actor="tester")
                blocked.append(original)
            else:
                with_text.append(original)
    return {"all": [o for o in originals if o not in blocked], "text": with_text, "blocked": blocked}


def listed(client, address: str) -> tuple[list[str], str]:
    """(the rows of every page of this address, as text; the line that counts them)."""
    rows, page, total = [], 1, ""
    while True:
        answer = client.get(address + ("&" if "?" in address else "?") + f"seite={page}")
        assert answer.status_code == 200
        total = re.search(r"\d+ von \d+ Dokumenten", text(answer.text)).group(0)
        rows += [text("<tr" + row) for row in library_rows(answer.text)]
        if f"Seite {page} von" not in text(answer.text) or re.search(rf"Seite {page} von {page}\b", text(answer.text)):
            return rows, total
        page += 1


def names(rows: list[str]) -> set[str]:
    return {re.search(r"dokument-\d{3}\.txt", row).group(0) for row in rows}


def test_the_filter_stand_selects_by_the_text_version_of_every_original(root, store, library, tmp_path):
    """On every page, with text versions blocked: „mit Textfassung“ lists exactly the originals that have a
    text version that counts, „ohne Textfassung“ exactly the others, and each total is the number of its rows."""
    _, client = redaktion(root, tmp_path)
    everything, total = listed(client, "/quellen")
    count = len(library["all"])
    assert len(everything) == count and total == f"{count} von {count} Dokumenten"
    assert library["blocked"] and not names(everything) & {o.record_id for o in library["blocked"]}
    current = {o.record_id for o in library["all"]
               if any(not v["superseded"] for v in store.text_versions_of(o.sha256))}
    assert current and current != {o.record_id for o in library["all"]}
    with_text, total_with = listed(client, "/quellen?stand=text")
    without, total_without = listed(client, "/quellen?stand=ohne-text")
    assert names(with_text) == current and total_with == f"{len(current)} von {count} Dokumenten"
    assert names(without) == {o.record_id for o in library["all"]} - current
    assert total_without == f"{count - len(current)} von {count} Dokumenten"
    assert len(with_text) + len(without) == count
    assert listed(client, "/quellen?stand=unbekannt") == ([], f"0 von {count} Dokumenten")


def test_a_row_shows_the_same_with_and_without_the_filter(root, store, library, tmp_path):
    """What a row says about text version, search index and external models does not depend on whether the
    state was read for every original (filter ``stand``) or for the rows of the page alone."""
    _, client = redaktion(root, tmp_path)
    plain = {re.search(r"dokument-\d{3}\.txt", row).group(0): row for row in listed(client, "/quellen")[0]}
    for stand in ("text", "ohne-text", "index", "offen"):
        for row in listed(client, f"/quellen?stand={stand}")[0]:
            assert row == plain[re.search(r"dokument-\d{3}\.txt", row).group(0)]
    assert any("Textfassung T" in row for row in plain.values())
    assert any("noch keine Textfassung" in row for row in plain.values())
    assert all("externe KI:" in row for row in plain.values())


def test_with_the_filter_stand_the_decision_about_external_models_is_asked_for_the_rows_shown(
        root, library, tmp_path, monkeypatch):
    _, client = redaktion(root, tmp_path)
    counted = Counted(monkeypatch)
    answer = client.get("/quellen?stand=ohne-text")
    assert len(library_rows(answer.text)) == sources.PAGE_SIZE
    assert len(counted.external_ai) == sources.PAGE_SIZE
    assert len(counted.text_versions) == len(library["all"])   # the filter selects by every original's state


@pytest.mark.parametrize("address", ["/quellen?titel=dokument", "/quellen?titel=dokument&seite=2",
                                     "/quellen?q=Kostendeckel", "/quellen?herkunft=local-file"])
def test_a_filter_other_than_stand_reads_the_state_of_the_rows_shown_alone(root, library, tmp_path, monkeypatch,
                                                                           address):
    """Title, origin and the full-text search select without text version and index: with them, too, the state
    is read for no more originals than the page shows."""
    _, client = redaktion(root, tmp_path)
    counted = Counted(monkeypatch)
    answer = client.get(address)
    assert answer.status_code == 200
    shown = len(library_rows(answer.text))
    assert all(count <= shown for count in counted.per_kind().values()), (shown, counted.per_kind())
    if "q=" not in address:   # every original matches these filters: a full page, or the rest on the second
        assert shown == (len(library["all"]) - sources.PAGE_SIZE if "seite=2" in address else sources.PAGE_SIZE)


def test_the_list_says_for_each_row_what_is_decided_about_external_models(root, tmp_path):
    """The decision is still the row's own: allowed for a public original in the public area, not allowed for
    an internal one in a workspace."""
    put(root, f"Öffentlich: {STATEMENT}", "oeffentlich.txt", workspace=None)
    put(root, f"Intern: {STATEMENT}", "intern.txt")
    _, client = redaktion(root, tmp_path)
    public = TestClient(create_app(Config(str(root), None, "jutta", TOKEN)), base_url=BASE, follow_redirects=False)
    assert public.get(f"/?token={TOKEN}").status_code == 303
    own, open_ = (library_rows(c.get("/quellen").text) for c in (client, public))
    assert len(own) == len(open_) == 1
    assert "externe KI: nicht erlaubt" in text("<tr" + own[0]) and "intern.txt" in own[0]
    assert "externe KI: erlaubt" in text("<tr" + open_[0]) and "oeffentlich.txt" in open_[0]

"""Paket 13 (#207), wert-listen-2: /themen counts only what may be shown now, as its page says. A blocked, a deleted
and a claim whose text is hidden are not counted, nor a contradiction with one of them, nor a case that only such a
claim brings in. Without anything hidden the numbers are those of the earlier count, kept here as the reference.
The rule lives in the knowledge store (``KnowledgeStore.entry_counts``); the page is an adapter."""

import json
import re

from open_intelligence.cases.store import CaseStore
from open_intelligence.cli_common import context
from open_intelligence.knowledge import cli as knowledge_cli
from test_redaktion import client, data, root  # noqa: F401 - fixtures
from test_redaktion_topics import knowledge_of, second_claim, topic


def old_counts(view):
    """The count of /themen before Paket 13."""
    return {"claims": len(view["claims"]), "cases": len(view["cases"]),
            "contradictions": len(view["contradictions"]),
            "disputed": sum(1 for c in view["claims"] if c["status"]["support"] == "disputed")}


def row(page, entry):
    """The row of the entry ``entry`` on /themen: its cells as text, without markup."""
    found = re.search(rf'<tr><td><a href="/eintrag/{entry}">.*?</tr>', page, re.S)
    assert found, page
    return [" ".join(re.sub(r"<[^>]+>", " ", cell).split())
            for cell in re.findall(r"<td>(.*?)</td>", found.group(0), re.S)]


def test_without_anything_hidden_the_counts_are_the_earlier_ones(root, data):
    knowledge = knowledge_of(root)
    entry = knowledge.add_topic("deckel", title="Kostendeckel", actor="jutta")
    other = second_claim(root)
    for claim in (data["claim"], other):
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    knowledge.contradict(data["claim"], other, actor="jutta", note="widerspricht")
    outside = second_claim(root, "Eine Aussage außerhalb des Themas.")
    knowledge.contradict(data["claim"], outside, actor="jutta", note="auch")
    knowledge.assign(entry, "case", "altersvorsorge", actor="jutta")
    view = knowledge.entry_view(entry)
    assert knowledge.entry_counts(view) == old_counts(view)
    assert knowledge.entry_counts(view)["contradictions"] == 2
    assert row(client(root).get("/themen").text, entry)[2:] == ["2", "1", "2"]


def test_blocked_deleted_and_hidden_claims_are_not_counted(root, data):
    c = client(root)
    entry = topic(c, "deckel", "Kostendeckel")
    knowledge = knowledge_of(root)
    blocked, deleted = second_claim(root, "Gesperrte Aussage."), second_claim(root, "Gelöschte Aussage.")
    for claim in (data["claim"], blocked, deleted):
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    knowledge.contradict(data["claim"], blocked, actor="jutta", note="x")
    before = knowledge.entry_counts(knowledge.entry_view(entry))
    assert (before["claims"], before["contradictions"]) == (3, 1)
    assert row(c.get("/themen").text, entry)[2:] == ["3", "1", "1"]
    knowledge.block("claim", blocked, reason="privacy", actor="jutta")
    knowledge.block("claim", deleted, reason="privacy", actor="jutta", delete=True)
    view = knowledge.entry_view(entry)
    assert len(view["claims"]) == 3                       # the topic's page still lists them, without text
    assert old_counts(view)["claims"] == 3                # what /themen said before
    after = knowledge.entry_counts(view)
    assert after == {"claims": 1, "cases": 1, "contradictions": 0, "disputed": 0}
    assert row(c.get("/themen").text, entry)[2:] == ["1", "1", "0"]


def test_what_is_hidden_changes_nothing_on_the_list(root, data):
    """A topic with blocked and deleted claims, a contradiction with one of them and a case only those claims bring
    in shows the same row as the topic without any of them."""
    c = client(root)
    entry = topic(c, "deckel", "Kostendeckel")
    knowledge = knowledge_of(root)
    knowledge.assign(entry, "claim", str(data["claim"]), actor="jutta")
    alone = row(c.get("/themen").text, entry)
    CaseStore(context(root, "fall")).create("anderer-fall", title="Anderer Fall", actor="jutta")
    hidden = [knowledge.add_claim(f"Verborgene Aussage {n}.", kind="quellenaussage", rendering="sinngemaess",
                                  actor="jutta", case="anderer-fall") for n in range(3)]
    for claim in hidden:
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    knowledge.contradict(data["claim"], hidden[0], actor="jutta", note="x")
    assert row(c.get("/themen").text, entry) != alone
    for n, claim in enumerate(hidden):
        knowledge.block("claim", claim, reason="privacy", actor="jutta", delete=n == 2)
    assert row(c.get("/themen").text, entry) == alone


def test_a_case_only_a_hidden_claim_brings_in_is_not_counted(root, data):
    CaseStore(context(root, "fall")).create("anderer-fall", title="Anderer Fall", actor="jutta")
    knowledge = knowledge_of(root)
    entry = knowledge.add_topic("deckel", title="Kostendeckel", actor="jutta")
    other = knowledge.add_claim("Aussage eines anderen Falls.", kind="quellenaussage", rendering="sinngemaess",
                                actor="jutta", case="anderer-fall")
    for claim in (data["claim"], other):
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    assert knowledge.entry_counts(knowledge.entry_view(entry))["cases"] == 2
    knowledge.block("claim", other, reason="privacy", actor="jutta")
    assert knowledge.entry_counts(knowledge.entry_view(entry))["cases"] == 1
    # a case assigned to the topic itself still counts
    knowledge.assign(entry, "case", "anderer-fall", actor="jutta")
    assert knowledge.entry_counts(knowledge.entry_view(entry))["cases"] == 2


def test_entry_show_marks_a_contradiction_with_a_hidden_end(root, data, capsys):
    """``knowledge entry show --json`` gives the view with ``hidden`` at each contradiction: true where an end is
    hidden, and then without its note."""
    knowledge = knowledge_of(root)
    knowledge.add_topic("deckel", title="Kostendeckel", actor="jutta")
    entry = knowledge.entry("thema:deckel")["id"]
    other = second_claim(root)
    knowledge.assign(entry, "claim", str(data["claim"]), actor="jutta")
    knowledge.contradict(data["claim"], other, actor="jutta", note="widerspricht")

    def shown_links():
        assert knowledge_cli.main(["entry", "show", "thema:deckel", "--json", "--actor", "jutta",
                                   "--store", str(root), "--workspace", "fall"]) == 0
        return json.loads(capsys.readouterr().out)["contradiction_links"]
    [link] = shown_links()
    assert link["hidden"] is False and link["note"] == "widerspricht"
    knowledge.block("claim", other, reason="privacy", actor="jutta")
    [link] = shown_links()
    assert link["hidden"] is True and not link["note"]


def test_a_claim_whose_text_is_hidden_and_a_blocked_disputed_claim_are_not_counted(root, data):
    """A claim whose text is hidden because its evidence rests on a blocked original (the claim itself is not
    blocked) is not counted; ``strittig`` counts only claims that are counted."""
    from test_library_protection import block
    knowledge = knowledge_of(root)
    entry = knowledge.add_topic("deckel", title="Kostendeckel", actor="jutta")
    other = second_claim(root)
    for claim in (data["claim"], other):
        knowledge.assign(entry, "claim", str(claim), actor="jutta")
    state = knowledge.status(other)["state"]
    knowledge.assess(other, decision="rejected", note="trägt nicht", actor="jutta", state=state)
    knowledge.assess(other, decision="uncertain", note="unklar", actor="kollegin", state=state)
    counts = knowledge.entry_counts(knowledge.entry_view(entry))
    assert (counts["claims"], counts["disputed"]) == (2, 1)
    knowledge.block("claim", other, reason="privacy", actor="jutta")
    counts = knowledge.entry_counts(knowledge.entry_view(entry))
    assert (counts["claims"], counts["disputed"]) == (1, 0)
    block(root, data["statement"])
    claim = next(c for c in knowledge.entry_view(entry)["claims"] if c["id"] == data["claim"])
    assert not claim["hidden"] and claim["text_hidden"]
    assert knowledge.entry_counts(knowledge.entry_view(entry))["claims"] == 0

"""Paket 6 of the simplification plan (#207): the Redaktion says the right thing in time.

r3-wege-5: a block says which ways it actually closed and which stay open (the blocked place; the whole document in
case packages, copies for third parties and requests to models outside this machine; the document for one's own
use; the other places of the document). One answer from the knowledge store (``KnowledgeStore.block``,
``data.blocks.ways``), worded once (``knowledge.labels``) for the command line and the Redaktion, and true: the ways
named as closed are refused by the outputs themselves, the ways named as open are not. The answer is read after the
block from the gates the outputs ask (``passing_on_barred``, ``blocked_among``), so an earlier block, a blocked text
version and a block of the public area count; block data that cannot be read is said so, never „open“.

r3-alltag-2 (owner decision 5, accepted on 17.12.2026): a corrected version replaces the old claim at once, with a
warning. The form warns before, both entry points say it after, and the obstacle of an article names the successor
instead of only good values. Going back happens only through a recorded decision, never automatically: rejecting or
blocking the new claim does not bring the old one back. That way back through a recorded decision is not built yet.

Messages never carry quote wording or document content."""

import re

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.cli_common import context
from open_intelligence.core.foundation import Operation
from open_intelligence.data import blocks, protection
from open_intelligence.data.original_store import OperatorAuthority, StoreError
from open_intelligence.knowledge import cli as knowledge_cli
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge import labels
from open_intelligence.knowledge.store import REASONS, KnowledgeStore
from open_intelligence.redaktion.messages import german, problem_text

from test_case_package import SHARED, case  # noqa: F401  (fixture)
from test_knowledge import AUTHORITY, QUOTE, STATEMENT, no_network, put  # noqa: F401  (autouse fixture)
from test_redaktion import client, data, post, root  # noqa: F401  (fixtures)

BARRING = sorted(blocks.PASSING_ON_BARRED_BY)
KEEPING = sorted(set(REASONS) - blocks.PASSING_ON_BARRED_BY)
WHOLE = ["case_package", "third_party_copy", "external_model"]
ALL = OperatorAuthority("jutta", "open-source-research", frozenset(Operation), "test")


def _claim_with_quote(root, text="Der Verband will einen Deckel von einem Prozentpunkt."):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    original = put(root, STATEMENT, f"s-{abs(hash(text))}.txt")
    claim = knowledge.add_claim(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    evidence = knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")["evidence"]
    return knowledge, claim, evidence


def _cli(root, *argv):
    return knowledge_cli.main([*argv, "--store", str(root), "--workspace", "fall", "--actor", "jutta"])


# -- r3-wege-5: which ways a block closes ------------------------------------------------------------------------


@pytest.mark.parametrize("target", ["claim", "evidence"])
@pytest.mark.parametrize("reason", KEEPING)
def test_a_block_for_a_keeping_reason_says_the_whole_document_still_goes_out(root, reason, target):
    knowledge, claim, evidence = _claim_with_quote(root)
    result = knowledge.block(target, claim if target == "claim" else evidence, reason=reason, actor="jutta")
    assert result["ways"]["blocked"] == ["place"]
    assert set(WHOLE) <= set(result["ways"]["open"]) and "own_use" in result["ways"]["open"]
    assert result["ways"]["hint"] == "block_text_version"


@pytest.mark.parametrize("target", ["claim", "evidence"])
@pytest.mark.parametrize("reason", BARRING)
def test_a_block_for_a_barring_reason_says_the_whole_document_stays_in(root, reason, target):
    knowledge, claim, evidence = _claim_with_quote(root)
    result = knowledge.block(target, claim if target == "claim" else evidence, reason=reason, actor="jutta")
    assert result["ways"]["blocked"] == ["place", *WHOLE]
    assert not set(WHOLE) & set(result["ways"]["open"]) and result["ways"]["hint"] is None
    assert set(result["ways"]["open"]) == {"rest_of_document", "own_use"}


def test_a_blocked_text_version_closes_every_way_of_the_document(root):
    knowledge, claim, evidence = _claim_with_quote(root)
    version = knowledge.evidence(claim)[0]["text_version"]
    result = knowledge.block("text_version", version, reason="privacy", actor="jutta")
    assert result["ways"] == {"blocked": ["document_text", *WHOLE, "own_use"], "open": [], "unread": [], "hint": None}


def test_a_claim_on_no_document_names_only_itself(root):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Eine Aussage ohne Beleg.", kind="einordnung", rendering="interpretation", actor="jutta")
    result = knowledge.block("claim", claim, reason="legal_requirement", actor="jutta")
    assert result["ways"] == {"blocked": ["place"], "open": [], "unread": [], "hint": None}


def test_a_deletion_names_the_ways_read_before_the_content_went(root):
    knowledge, claim, evidence = _claim_with_quote(root)
    result = knowledge.block("evidence", evidence, reason="terms_changed", actor="jutta", delete=True)
    assert result["mode"] == "deleted" and result["ways"]["blocked"] == ["place", *WHOLE]
    assert result["ways"]["unread"] == []   # read, not the answer for unreadable block data


def test_every_way_code_has_a_german_name():
    for kind in ("claim", "evidence", "history_ref", "text_version", "entry"):
        for reason in REASONS:
            for on in (True, False):
                ways = blocks.ways(kind, reason, on_documents=on)
                assert set(ways["blocked"]) | set(ways["open"]) <= set(labels.WAYS)
                assert not set(ways["blocked"]) & set(ways["open"])


def test_the_command_line_says_which_ways_are_closed_and_which_stay_open(root, capsys):
    knowledge, claim, evidence = _claim_with_quote(root)
    assert _cli(root, "block", "evidence", str(evidence), "--reason", "privacy") == 0
    out = capsys.readouterr().out
    assert "Gesperrt: " + labels.WAYS["place"] in out
    assert "Weiter offen: " in out and labels.WAYS["case_package"] in out and "Textfassung sperren" in out
    assert QUOTE not in out and str(root) not in out
    assert _cli(root, "block", "claim", str(claim), "--reason", "legal_requirement", "--json") == 0
    out = capsys.readouterr().out
    assert '"ways"' in out and '"third_party_copy"' in out


def test_the_redaktion_says_the_ways_before_and_after_a_block(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    # before: the block form says per reason whether the whole document still goes out
    assert "Rechtliche Anforderung" in page and "Fallpakete mit dem ganzen Dokument" in page
    assert "dafür die Textfassung sperren" in page
    evidence = data["knowledge"].evidence(data["claim"])[0]["id"]
    done = post(c, "/sperren", page, kind="evidence", id=str(evidence), claim=str(data["claim"]), reason="privacy")
    assert done.status_code == 303
    shown = c.get(done.headers["location"]).text
    assert "Weiter offen:" in shown and "Kopien und Seiten des Dokuments für Dritte" in shown
    assert QUOTE not in shown.split("<main")[0]   # the message line itself carries no wording


@pytest.mark.parametrize("target,reason", [("evidence", "privacy"), ("evidence", "legal_requirement"),
                                           ("claim", "other"), ("text_version", "privacy")])
def test_the_ways_said_are_the_ways_the_outputs_take(root, case, tmp_path, target, reason):
    """What the block says is what the copy for third parties and a request to an outside model do."""
    knowledge = KnowledgeStore(context(root, "fall"), ALL)
    made = knowledge.add_claim_with_quote("Eigene Aussage über den Entwurf.", kind="quellenaussage",
                                          rendering="sinngemaess", actor="jutta", sha256=case["law"].sha256,
                                          quote=SHARED.replace("ergeben", "haben")[:80])
    evidence = knowledge.evidence(made["claim"])[0]
    chosen = {"evidence": evidence["id"], "claim": made["claim"], "text_version": evidence["text_version"]}[target]
    ways = knowledge.block(target, chosen, reason=reason, actor="jutta")["ways"]
    _the_outputs_take(root, case, tmp_path, ways)


def _the_outputs_take(root, case, tmp_path, ways):
    """Each way of the law's document the answer names is taken exactly when it is named open: the case package,
    the copy for third parties, the export for one's own use and a request to a model outside this machine."""
    assert not set(ways["open"]) & set(ways["blocked"]) and not ways["unread"]
    from test_case_package import package
    folder = tmp_path / "paket"
    assert (package(root, folder, "--no-pdf") == 0) == ("case_package" in ways["open"])
    out = tmp_path / "kopie.txt"
    try:
        code = acquisition_cli.main(["originals", "export", case["law"].retrieval_id, "--output", str(out),
                                     "--for-third-parties", "--store", str(root), "--workspace", "fall",
                                     "--actor", "jutta"])
    except SystemExit as stop:
        code = stop.code
    assert (code == 0) == ("third_party_copy" in ways["open"])
    own = tmp_path / "eigene.txt"
    try:
        code = acquisition_cli.main(["originals", "export", case["law"].retrieval_id, "--output", str(own),
                                     "--store", str(root), "--workspace", "fall", "--actor", "jutta"])
    except SystemExit as stop:
        code = stop.code
    assert (code == 0) == ("own_use" in ways["open"])
    endpoint = protection.ModelEndpoint("https://api.example.test/v1", ("203.0.113.5",))
    try:
        protection.examine_model_request(context(root, "fall"), ALL,
                                         protection.originals_subject([case["law"].sha256]), endpoint, env={})
        external = True
    except StoreError:
        external = False
    assert external == ("external_model" in ways["open"])


# -- r3-wege-5, after review: the answer follows the state of the document, not the reason alone ---------------


def _on_law(root, case, workspace="fall", text="Eigene Aussage über den Entwurf.", part=slice(0, 60)):
    knowledge = KnowledgeStore(context(root, workspace), ALL)
    made = knowledge.add_claim_with_quote(text, kind="quellenaussage", rendering="sinngemaess", actor="jutta",
                                          sha256=case["law"].sha256, quote=SHARED.replace("ergeben", "haben")[part])
    return knowledge, made["claim"], knowledge.evidence(made["claim"])[0]


@pytest.mark.parametrize("earlier", ["legal_requirement", "text_version", "public_area"])
def test_a_second_keeping_block_on_a_closed_document_says_the_whole_ways_closed(root, case, tmp_path, earlier):
    """A privacy block on a document already barred (here or in the public area) or with a blocked text version
    says the whole ways are closed, and gives no hint to block the text version; with a blocked text version own
    use and the rest of the document are closed too. The outputs agree."""
    knowledge, claim, evidence = _on_law(root, case)
    if earlier == "public_area":
        public, first, _ = _on_law(root, case, workspace=None, text="Öffentliche Aussage über den Entwurf.")
        public.block("claim", first, reason="terms_changed", actor="jutta")
    else:
        other, first, quote = _on_law(root, case, text="Erste Aussage über den Entwurf.", part=slice(90, 150))
        if earlier == "text_version":
            other.block("text_version", quote["text_version"], reason="privacy", actor="jutta")
        else:
            other.block("evidence", quote["id"], reason=earlier, actor="jutta")
    ways = knowledge.block("evidence", evidence["id"], reason="privacy", actor="jutta")["ways"]
    assert set(WHOLE) <= set(ways["blocked"]) and not set(WHOLE) & set(ways["open"]) and ways["hint"] is None
    text_closed = earlier == "text_version"
    assert ("own_use" in ways["blocked"]) == text_closed and ("own_use" in ways["open"]) != text_closed
    assert ("rest_of_document" in ways["blocked"]) == text_closed
    assert ("document_text" in ways["blocked"]) == text_closed
    _the_outputs_take(root, case, tmp_path, ways)


def test_a_text_version_blocked_in_the_public_area_closes_every_way_of_a_workspace_block(root, case, tmp_path):
    """The workspace claim stands on the law first; then the public area blocks the text version of its own quote
    of the law. A privacy block in the workspace says the whole ways, own use, the rest of the document and the
    document's text closed, with no hint, because the public area's text block counts (``ScopeContext.blocked_among``,
    not the workspace's blocks alone). The outputs agree."""
    knowledge, claim, evidence = _on_law(root, case)
    public, first, quote = _on_law(root, case, workspace=None, text="Öffentliche Aussage über den Entwurf.")
    public.block("text_version", quote["text_version"], reason="privacy", actor="jutta")
    ways = knowledge.block("evidence", evidence["id"], reason="privacy", actor="jutta")["ways"]
    assert set(WHOLE) <= set(ways["blocked"]) and not set(WHOLE) & set(ways["open"])
    assert {"own_use", "rest_of_document", "document_text"} <= set(ways["blocked"]) and ways["hint"] is None
    _the_outputs_take(root, case, tmp_path, ways)


def test_a_keeping_block_on_a_document_barred_on_another_document_only_stays_open(root, case, tmp_path):
    """A barring block on the other document of the case closes nothing of this one: its ways stay open."""
    other = KnowledgeStore(context(root, "fall"), ALL)
    made = other.add_claim_with_quote("Aussage über die Stellungnahme.", kind="quellenaussage",
                                      rendering="sinngemaess", actor="jutta", sha256=case["letter"].sha256,
                                      quote=SHARED[:80])
    other.block("claim", made["claim"], reason="legal_requirement", actor="jutta")
    knowledge, claim, evidence = _on_law(root, case)
    ways = knowledge.block("evidence", evidence["id"], reason="privacy", actor="jutta")["ways"]
    assert set(WHOLE) <= set(ways["open"]) and ways["hint"] == "block_text_version"


def test_a_way_is_closed_only_when_every_document_of_the_claim_is_closed():
    assert blocks.ways("claim", "privacy", on_documents=True, barred=False)["hint"] == "block_text_version"
    closed = blocks.ways("claim", "privacy", on_documents=True, barred=True)
    assert closed["blocked"] == ["place", *WHOLE] and closed["hint"] is None
    text = blocks.ways("claim", "other", on_documents=True, barred=True, text_blocked=True)
    assert text["blocked"] == ["place", "document_text", *WHOLE, "rest_of_document", "own_use"] and not text["open"]


def test_a_whole_way_stays_open_while_one_document_of_the_claim_still_goes_out(root, case, tmp_path):
    """A claim resting on the letter (barred by another block) and on the law (free): a privacy block on it says
    the whole ways open, because the law still goes out to third parties."""
    knowledge = KnowledgeStore(context(root, "fall"), ALL)
    made = knowledge.add_claim_with_quote("Aussage über beide Dokumente.", kind="quellenaussage",
                                          rendering="sinngemaess", actor="jutta", sha256=case["law"].sha256,
                                          quote=SHARED.replace("ergeben", "haben")[:60])
    knowledge.add_quote(made["claim"], sha256=case["letter"].sha256, quote=SHARED[90:150], actor="jutta")
    barring = knowledge.add_claim_with_quote("Aussage über die Stellungnahme.", kind="quellenaussage",
                                             rendering="sinngemaess", actor="jutta", sha256=case["letter"].sha256,
                                             quote=SHARED[:60])
    knowledge.block("claim", barring["claim"], reason="legal_requirement", actor="jutta")
    ways = knowledge.block("claim", made["claim"], reason="privacy", actor="jutta")["ways"]
    assert set(WHOLE) <= set(ways["open"]) and ways["hint"] == "block_text_version"
    out = tmp_path / "kopie.txt"
    assert acquisition_cli.main(["originals", "export", case["law"].retrieval_id, "--output", str(out),
                                 "--for-third-parties", "--store", str(root), "--workspace", "fall",
                                 "--actor", "jutta"]) == 0


def test_own_use_stays_open_while_one_document_of_the_claim_has_no_blocked_text(root, case, tmp_path):
    """A claim resting on the law (its text version blocked) and on the letter (free): a block on it says own use
    and the rest of the document open, because the letter still goes out for one's own use."""
    knowledge = KnowledgeStore(context(root, "fall"), ALL)
    made = knowledge.add_claim_with_quote("Aussage über beide Dokumente.", kind="quellenaussage",
                                          rendering="sinngemaess", actor="jutta", sha256=case["law"].sha256,
                                          quote=SHARED.replace("ergeben", "haben")[:60])
    knowledge.add_quote(made["claim"], sha256=case["letter"].sha256, quote=SHARED[90:150], actor="jutta")
    law = min(knowledge.evidence(made["claim"]), key=lambda e: e["id"])   # the first quote: the law
    knowledge.block("text_version", law["text_version"], reason="privacy", actor="jutta")
    ways = knowledge.block("claim", made["claim"], reason="other", actor="jutta")["ways"]
    assert {"own_use", "rest_of_document"} <= set(ways["open"]) and "document_text" not in ways["blocked"]
    own = tmp_path / "eigene.txt"
    assert acquisition_cli.main(["originals", "export", case["letter"].retrieval_id, "--output", str(own),
                                 "--store", str(root), "--workspace", "fall", "--actor", "jutta"]) == 0


def test_unreadable_block_data_names_only_what_the_reason_closed_for_certain():
    kept = blocks.ways("evidence", "privacy", on_documents=True, unread=True)
    assert kept["blocked"] == ["place"] and not kept["open"] and kept["hint"] is None
    assert kept["unread"] == [*WHOLE, "rest_of_document", "own_use"]
    barred = blocks.ways("evidence", "legal_requirement", on_documents=True, unread=True)
    assert barred["blocked"] == ["place", *WHOLE] and barred["unread"] == ["rest_of_document", "own_use"]


def test_unreadable_block_data_after_the_block_is_said_not_told(root, monkeypatch, capsys):
    """The block stands; the answer names the ways it cannot tell instead of calling them open."""
    knowledge, claim, evidence = _claim_with_quote(root)

    def unreadable(ctx, sha256s):
        raise StoreError("store_unavailable", "block data cannot be read")
    monkeypatch.setattr(blocks, "passing_on_barred", unreadable)
    assert _cli(root, "block", "evidence", str(evidence), "--reason", "privacy") == 0
    out = capsys.readouterr().out
    assert "Nicht feststellbar" in out and "Weiter offen" not in out and labels.WAYS["case_package"] in out
    monkeypatch.undo()
    assert knowledge.evidence(claim)[0]["hidden"] == "blocked"   # the block was made and stands


def _whole_ways_said_closed(text):
    """Every whole way is named among the closed ones and none after „Weiter offen“."""
    closed, _, still = text.split("Gesperrt: ", 1)[1].partition("Weiter offen:")
    for whole in WHOLE:
        assert labels.WAYS[whole] in closed and labels.WAYS[whole] not in still
    assert "Textfassung sperren" not in text


@pytest.mark.parametrize("target", ["legal_requirement", "text_version"])
def test_the_adapters_say_no_whole_way_open_where_the_store_closed_it(root, data, capsys, target):
    """The command line and the Redaktion word ``result['ways']``: for a barring reason and for a text version
    no whole way is said open (an adapter with a fixed sentence fails here)."""
    def chosen(knowledge, claim):
        evidence = knowledge.evidence(claim)[0]
        return evidence["id"] if target == "legal_requirement" else evidence["text_version"]
    kind, reason = ("evidence", "legal_requirement") if target == "legal_requirement" else ("text_version", "privacy")
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    done = post(c, "/sperren", page, kind=kind, id=str(chosen(data["knowledge"], data["claim"])),
                claim=str(data["claim"]), reason=reason)
    assert done.status_code == 303
    from urllib.parse import parse_qs, urlsplit
    said = parse_qs(urlsplit(done.headers["location"]).query)["ok"][0]   # the message line itself
    _whole_ways_said_closed(said)
    assert labels.WAYS["place" if kind == "evidence" else "document_text"] in c.get(done.headers["location"]).text
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    original = put(root, STATEMENT + " Anhang.", "anhang.txt")
    claim = knowledge.add_claim("Eine zweite Aussage.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    assert _cli(root, "block", kind, str(chosen(knowledge, claim)), "--reason", reason) == 0
    out = capsys.readouterr().out
    _whole_ways_said_closed(out)
    assert QUOTE not in out and str(root) not in out


def test_the_sentence_lists_closed_and_open_ways_in_order():
    text = labels.ways_text(blocks.ways("evidence", "privacy", on_documents=True))
    assert text.startswith("Gesperrt: " + labels.WAYS["place"] + ". Weiter offen: " + labels.WAYS["case_package"])
    assert labels.ways_text(blocks.ways("evidence", "source_withdrawn", on_documents=True)).count("Fallpakete") == 1


# -- r3-alltag-2: a corrected version replaces at once, and says so ------------------------------------------------


def _usable(knowledge, root):
    original = put(root, STATEMENT, "stellungnahme-p6.txt")
    claim = knowledge.add_claim("Der Verband fordert einen Kostendeckel von einem Prozentpunkt.", kind="quellenaussage",
                                rendering="sinngemaess", actor="jutta")
    knowledge.add_quote(claim, sha256=original.sha256, quote=QUOTE, actor="jutta")
    knowledge.assess(claim, decision="confirmed", note="belegt", actor="jutta", state=2)
    assert knowledge.status(claim)["usable"]
    return claim


def _cited(articles, claim):
    articles.create("deckel", title="Deckel", actor="jutta")
    articles.save("deckel", f"# Deckel\n\n## Teil\n\nDer Verband verlangte einen Deckel [[A{claim}]]. "
                            "{: .quellenaussage}\n", actor="jutta")


def test_the_obstacle_names_the_successor_not_only_good_values(root):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = _usable(knowledge, root)
    articles = Articles(knowledge)
    _cited(articles, claim)
    successor = knowledge.add_claim("Versehentlich angelegt.", kind="quellenaussage", rendering="sinngemaess",
                                    actor="jutta", supersedes=claim)
    [problem] = [p for p in articles.problems("deckel") if p["code"] == "claim_unusable"]
    assert problem["superseded_by"] == [successor]
    assert f"superseded by A{successor}" in problem["problem"]
    assert f"ersetzt durch A{successor}" in problem_text(problem)
    assert f"ersetzt durch A{successor}" in german(problem["problem"])


def test_the_obstacle_of_a_claim_not_superseded_is_as_before(root):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Noch offen.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    articles = Articles(knowledge)
    _cited(articles, claim)
    [problem] = [p for p in articles.problems("deckel") if p["code"] == "claim_unusable"]
    assert problem["superseded_by"] == [] and "superseded" not in problem["problem"]
    assert "ersetzt" not in problem_text(problem)


def test_the_replacement_stays_when_the_successor_is_rejected_or_blocked(root):
    """The rule of today (decision 5, recommended form): no automatic way back."""
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = _usable(knowledge, root)
    successor = knowledge.add_claim("Versehentlich angelegt.", kind="quellenaussage", rendering="sinngemaess",
                                    actor="jutta", supersedes=claim)
    assert not knowledge.status(claim)["usable"]
    knowledge.assess(successor, decision="rejected", note="Versehen", actor="jutta", state=1)
    knowledge.block("claim", successor, reason="editorial_withdrawal", actor="jutta")
    status = knowledge.status(claim)
    assert status["superseded_by"] == [successor] and not status["usable"]


def test_the_claim_page_warns_before_a_corrected_version_is_made(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    form = page[page.index("Korrigierte Fassung anlegen"):]
    form = form[:form.index("</form>")]
    assert f"A{data['claim']} sofort ersetzt und nicht mehr verwendbar" in form
    assert "macht" in form and "nicht" in form and "wieder verwendbar" in form


def test_the_redaktion_says_after_that_the_old_claim_is_replaced(root, data):
    c = client(root)
    page = c.get(f"/aussage/{data['claim']}").text
    made = post(c, "/fall/altersvorsorge/aussage", page, text="Neue Fassung.", kind="quellenaussage",
                rendering="sinngemaess", supersedes=str(data["claim"]))
    assert made.status_code == 303
    successor = int(re.search(r"/aussage/(\d+)", made.headers["location"]).group(1))
    shown = c.get(made.headers["location"]).text
    assert f"A{data['claim']} ist ab jetzt durch A{successor} ersetzt" in shown
    assert "nicht rückgängig" in shown
    plain = post(c, "/fall/altersvorsorge/aussage", page, text="Eine weitere Aussage.", kind="quellenaussage",
                 rendering="sinngemaess")
    assert "ersetzt" not in c.get(plain.headers["location"]).text.split("Aussage angelegt")[1][:200]


def test_the_command_line_says_that_the_old_claim_is_replaced(root, capsys):
    knowledge = KnowledgeStore(context(root, "fall"), AUTHORITY)
    claim = knowledge.add_claim("Alt.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    assert _cli(root, "claim", "add", "--text", "Neu.", "--kind", "quellenaussage", "--rendering", "sinngemaess",
                "--supersedes", str(claim)) == 0
    out = capsys.readouterr().out
    assert f"A{claim} ist ab jetzt durch A{claim + 1} ersetzt" in out and "nicht rückgängig" in out
    assert _cli(root, "claim", "add", "--text", "Andere.", "--kind", "quellenaussage", "--rendering",
                "sinngemaess") == 0
    assert "ersetzt" not in capsys.readouterr().out

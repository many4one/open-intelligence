"""Paket 6, "Wege statt Sackgassen" (r3-alltag-3, r3-alltag-6).

r3-alltag-3: after a block the article can be opened in the editor again. The editor gets the text the article
page already shows: hidden passages stay ``[gesperrt]``, and when hidden wording runs across passages it gets no
text at all. The rule lives in ``Articles.editable``; the Redaktion only shows what it returns.

r3-alltag-6: a claim without a case whose quote has a typo can have that evidence replaced from the page of its
document. Whether the evidence may be replaced, the knowledge store decides (``add_quote(replaces=...)``), as on
the command line."""

import html
import re

import pytest

from open_intelligence.cli_common import context
from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.store import KnowledgeError, KnowledgeStore
from test_knowledge import AUTHORITY, put
from test_redaktion import client, post, root  # noqa: F401 - fixtures

OWN = "Ein eigener Absatz ohne Beleg."
CITING = "Der Verband verlangte einen niedrigen Deckel"
DOC = ("Der Verband fordert, den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen. "
       "Öffentliche Stellen prüfen die Angaben jedes Jahr sorgfältig und vollständig.")
LONG_QUOTE = "den Kostendeckel im Standarddepot auf einen Prozentpunkt festzulegen"


def knowledge(root):
    return KnowledgeStore(context(root, "fall"), AUTHORITY)


def editor_body(page: str) -> str:
    found = re.search(r'<textarea id="body"[^>]*>(.*?)</textarea>', page, re.S)
    assert found, page[:500]
    return html.unescape(found.group(1))


@pytest.fixture
def blocked_article(root):
    """An article with three passages after the title: one citing a claim that is then blocked, one citing a
    claim that stays usable, one in the writer's own words."""
    original = put(root, DOC, "papier.txt")
    k = knowledge(root)
    gone = k.add_claim("Der Verband will einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                       actor="jutta")
    k.add_quote(gone, sha256=original.sha256, quote=LONG_QUOTE, actor="jutta")
    stays = k.add_claim("Die Angaben werden geprüft.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta")
    articles = Articles(k)
    articles.create("deckel", title="Deckel", actor="jutta")
    articles.save("deckel", f"# Deckel\n\n{CITING} [[A{gone}]]. {{: .quellenaussage}}\n\n"
                            f"Die Angaben werden kontrolliert [[A{stays}]]. {{: .quellenaussage}}\n\n"
                            f"{OWN} {{: .meinung}}\n", actor="jutta")
    k.block("claim", gone, reason="permission_revoked", actor="jutta")
    return {"knowledge": k, "articles": articles, "gone": gone, "stays": stays, "original": original}


# -- r3-alltag-3: the article opens in the editor after a block ----------------------------------------------

def test_the_shared_module_gives_the_shown_text_to_go_on_writing(blocked_article):
    articles = blocked_article["articles"]
    version, _, body = articles.editable("deckel")
    assert version["number"] == 1 and version["hidden_passages"]
    assert OWN in body and "Die Angaben werden kontrolliert" in body
    assert CITING not in body and "[gesperrt]" in body
    assert articles.editable("deckel")[2] == articles.version("deckel")["body"]   # the same text the page shows


def test_the_editor_opens_after_a_block_and_the_rest_can_be_saved(root, blocked_article):
    c = client(root)
    article = c.get("/artikel/deckel").text
    assert 'href="/artikel/deckel/bearbeiten"' in article
    page = c.get("/artikel/deckel/bearbeiten")
    assert page.status_code == 200, page.text[:600]
    body = editor_body(page.text)
    assert OWN in body and "[gesperrt]" in body
    assert CITING not in html.unescape(page.text) and "Der Verband will einen Deckel" not in html.unescape(page.text)
    assert "gesperrt" in html.unescape(page.text.split('<textarea')[0])   # a note before the text names it
    new = "\n".join(line for line in body.split("\n") if "[gesperrt]" not in line)
    saved = post(c, "/artikel/deckel/speichern", page.text, body=new, basis_version="1", tools="")
    assert saved.status_code == 303, saved.text[:600]
    version = blocked_article["articles"].version("deckel")
    assert version["number"] == 2 and not version["protected"] and OWN in version["body"]


def test_hidden_wording_across_passages_gives_no_text_but_an_empty_editor(root):
    original = put(root, DOC, "papier.txt")
    k = knowledge(root)
    claim = k.add_claim("Der Verband will einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta")
    evidence = k.add_quote(claim, sha256=original.sha256, quote=LONG_QUOTE, actor="jutta")["evidence"]
    articles = Articles(k)
    articles.create("quer", title="Quer", actor="jutta")
    articles.save("quer", "# Quer\n\nEr will den Kostendeckel im Standarddepot\n\n"
                          "auf einen Prozentpunkt festzulegen, sagt er. {: .meinung}\n\n"
                          f"{OWN} {{: .meinung}}\n", actor="jutta")
    k.block("evidence", evidence, reason="legal_requirement", actor="jutta")
    shown = articles.version("quer")
    assert shown["body"] is None, "the set-up must hide wording across passages"
    version, _, body = articles.editable("quer")
    assert version["number"] == 1 and body == ""
    c = client(root)
    page = c.get("/artikel/quer/bearbeiten")
    assert page.status_code == 200, page.text[:600]
    text = html.unescape(page.text)
    assert editor_body(page.text) == "" and "Kostendeckel" not in text and OWN not in text


def test_an_article_without_a_version_still_starts_with_its_title(root):
    articles = Articles(knowledge(root))
    articles.create("neu", title="Neu", actor="jutta")
    assert articles.editable("neu") == (None, [], "# Neu\n\n")


TITLE = f"Er will {LONG_QUOTE}"


@pytest.fixture
def blocked_title(root):
    """An article whose title passage holds a quote that is then blocked; the rest is the writer's own text."""
    original = put(root, DOC, "papier.txt")
    k = knowledge(root)
    claim = k.add_claim("Der Verband will einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta")
    evidence = k.add_quote(claim, sha256=original.sha256, quote=LONG_QUOTE, actor="jutta")["evidence"]
    articles = Articles(k)
    articles.create("titel", title=TITLE, actor="jutta")
    articles.save("titel", f"# {TITLE}\n\n{OWN} {{: .meinung}}\n", actor="jutta")
    k.block("evidence", evidence, reason="legal_requirement", actor="jutta")
    assert articles.version("titel")["title"] == "[gesperrt]", "the set-up must hide the title passage"
    return {"knowledge": k, "articles": articles}


def test_a_hidden_title_is_not_taken_over_when_the_placeholder_line_is_deleted(root, blocked_title):
    c = client(root)
    page = c.get("/artikel/titel/bearbeiten")
    assert page.status_code == 200, page.text[:600]
    body = editor_body(page.text)
    assert "Kostendeckel" not in html.unescape(page.text) and not body.lstrip().startswith("# ")
    new = "\n".join(line for line in body.split("\n") if "[gesperrt]" not in line)   # as the note says
    refused = post(c, "/artikel/titel/speichern", page.text, body=new, basis_version="1", tools="")
    assert refused.status_code == 400, refused.text[:600]
    text = html.unescape(refused.text)
    assert "neuen Titelzeile" in text and "Kostendeckel" not in text
    assert blocked_title["articles"].version("titel")["number"] == 1
    assert "Kostendeckel" not in html.unescape(c.get("/artikel/titel").text)
    saved = post(c, "/artikel/titel/speichern", page.text, body="# Ein neuer Titel\n\n" + new, basis_version="1",
                 tools="")
    assert saved.status_code == 303, saved.text[:600]
    version = blocked_title["articles"].version("titel")
    assert version["number"] == 2 and version["title"] == "Ein neuer Titel" and not version["protected"]


def test_every_way_of_saving_refuses_a_hidden_title_without_naming_it(blocked_title):
    articles = blocked_title["articles"]
    body = f"{OWN} {{: .meinung}}\n"
    attempts = [lambda: articles.save("titel", body, actor="jutta"),                          # the article's own
                lambda: articles.save("titel", body, actor="jutta", title=TITLE),             # one given beside it
                lambda: articles.import_markdown(f"---\nTitel: {TITLE}\n---\n{body}".encode(), name="a.md",
                                                 slug="titel", actor="jutta")]
    for attempt in attempts:
        with pytest.raises(KnowledgeError) as refused:
            attempt()
        assert "title is hidden" in str(refused.value) and "Kostendeckel" not in str(refused.value)
    assert articles.version("titel")["number"] == 1
    assert articles.save("titel", body, actor="jutta", title="Ein eigener Titel")["number"] == 2


def test_a_title_that_runs_into_the_text_with_hidden_wording_is_refused(root):
    original = put(root, DOC, "papier.txt")
    k = knowledge(root)
    claim = k.add_claim("Der Verband will einen Deckel.", kind="quellenaussage", rendering="sinngemaess",
                        actor="jutta")
    evidence = k.add_quote(claim, sha256=original.sha256, quote=LONG_QUOTE, actor="jutta")["evidence"]
    k.block("evidence", evidence, reason="legal_requirement", actor="jutta")
    articles = Articles(k)
    articles.create("lauf", title="Er will den Kostendeckel im Standarddepot", actor="jutta")
    body = "auf einen Prozentpunkt festzulegen, sagt er. {: .meinung}\n"
    with pytest.raises(KnowledgeError, match="title is hidden or repeats hidden wording"):
        articles.save("lauf", body, actor="jutta")
    assert articles.save("lauf", "# Lauf\n\n" + body, actor="jutta")["number"] == 1


def test_the_editor_note_on_one_hidden_passage_says_ihrer_stelle(root, blocked_article):
    text = html.unescape(client(root).get("/artikel/deckel/bearbeiten").text)
    assert "an ihrer Stelle" in text and "seiner Stelle" not in text


# -- r3-alltag-6: a mistyped quote of a claim without a case can be replaced --------------------------------

@pytest.fixture
def typo(root):
    """A claim made on a document page, without a case, whose quote has one wrong word."""
    original = put(root, DOC, "papier.txt")
    knowledge(root).prepare_text(original.sha256, actor="jutta")
    c = client(root)
    page = c.get(f"/quelle/{original.retrieval_id}").text
    made = post(c, f"/quelle/{original.retrieval_id}/aussage", page, text="Der Staat kontrolliert die Angaben.",
                rendering="sinngemaess", kind="quellenaussage",
                quote="Öffentliche Stellen prüften die Angaben jedes Jahr")
    assert made.status_code == 303, made.text[:600]
    claim = int(re.search(r"/aussage/(\d+)", made.headers["location"]).group(1))
    k = knowledge(root)
    wrong = k.evidence(claim)[0]["id"]
    return {"c": c, "claim": claim, "wrong": wrong, "original": original, "knowledge": k}


def test_the_claim_page_leads_to_replacing_the_evidence_on_its_document(typo):
    c, claim, wrong, rid = typo["c"], typo["claim"], typo["wrong"], typo["original"].retrieval_id
    page = html.unescape(c.get(f"/aussage/{claim}").text)
    assert f"/quelle/{rid}?aussage={claim}&ersetzt={wrong}#beleg" in page
    source = c.get(f"/quelle/{rid}?aussage={claim}&ersetzt={wrong}").text
    assert re.search(rf'name="replaces"[^>]*value="{wrong}"', source), "the document page keeps what is replaced"


def test_the_document_page_replaces_the_mistyped_quote_and_the_claim_can_be_confirmed(typo):
    c, claim, wrong, rid, k = typo["c"], typo["claim"], typo["wrong"], typo["original"].retrieval_id, typo["knowledge"]
    page = c.get(f"/quelle/{rid}?aussage={claim}&ersetzt={wrong}").text
    replaced = post(c, f"/quelle/{rid}/beleg", page, aussage=str(claim), replaces=str(wrong),
                    quote="Öffentliche Stellen prüfen die Angaben jedes Jahr", direction="supports")
    assert replaced.status_code == 303, replaced.text[:600]
    status = k.status(claim)
    assert status["evidenced"], status
    view = {e["id"]: e for e in k.evidence(claim)}
    assert not view[wrong]["active"] and not view[wrong].get("hidden")
    assert not k.claim(claim)["text_hidden"]      # no block of one's own evidence was needed
    claim_page = c.get(f"/aussage/{claim}").text
    confirmed = post(c, f"/aussage/{claim}/pruefen", claim_page, decision="confirmed", note="geprüft",
                     state=str(status["state"]))
    assert confirmed.status_code == 303, confirmed.text[:600]
    assert k.status(claim)["usable"]


def test_only_active_evidence_of_that_claim_can_be_replaced(typo, root):
    c, claim, wrong, rid, k = typo["c"], typo["claim"], typo["wrong"], typo["original"].retrieval_id, typo["knowledge"]
    other = k.add_claim("Etwas anderes.", kind="quellenaussage", rendering="sinngemaess", actor="jutta")
    page = c.get(f"/quelle/{rid}?aussage={other}").text
    refused = post(c, f"/quelle/{rid}/beleg", page, aussage=str(other), replaces=str(wrong),
                   quote="Öffentliche Stellen prüfen die Angaben jedes Jahr", direction="supports")
    assert refused.status_code == 400
    with pytest.raises(KnowledgeError):
        k.add_quote(other, sha256=typo["original"].sha256, quote="Öffentliche Stellen prüfen die Angaben",
                    actor="jutta", replaces=wrong)
    assert k.evidence(other) == []
    bad = post(c, f"/quelle/{rid}/beleg", page, aussage=str(claim), replaces="x", quote="egal", direction="supports")
    assert bad.status_code == 400

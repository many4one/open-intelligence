"""The editor of a flowing text (ADR-082, point 10): what the server gives the script, and that nothing the script
sends is trusted.

E1 only the editor page may run a script, the one local file; E2 a form cannot change a quote, and a new one is
checked like every other; E3 what is hidden is in none of the windows; E4 nothing typed is lost; E5 the printed view
shows no more than the text. What the script does in the browser is tried by hand (docs/redaktion-editor.md)."""

import html
import re
from types import SimpleNamespace

import pytest

from open_intelligence.knowledge.articles import Articles
from open_intelligence.knowledge.flowtext import form_of
from open_intelligence.knowledge.store import KnowledgeStore
from open_intelligence.redaktion import editor
from open_intelligence.redaktion.app import CSP, EDITOR_CSP

from test_lesung import CONSENT, SECRET, s  # noqa: F401
from test_lesung_redaktion import DEMAND, block_in_public, d, deliver, hide_quote  # noqa: F401
from test_redaktion import csrf, post
from test_redaktion_library import shown

BODY = "# Mein Text\n\nErster Absatz.\n\n## Kosten\n\nZweiter Absatz.\n"
HERE = "/fliesstext/mein-text"


@pytest.fixture
def t(d):  # noqa: F811
    d["order"] = deliver(d)
    d["texts"] = Articles(KnowledgeStore(d["ctx"], CONSENT))
    d["texts"].create("mein-text", title="Mein Text", actor="jutta", flow="bericht", body=BODY)
    return d


def body(t) -> str:
    return t["texts"].shown("mein-text")[0]["body"]


def form(t, **change) -> dict:
    """The fields of the editor as they stand, with ``change``."""
    page = t["c"].get(f"{HERE}/bearbeiten").text
    fields = {name: shown(value).strip("\n") for name, value in
              re.findall(r'<textarea id="(text_\d+)"[^>]*>(.*?)</textarea>', page, re.S)}
    return {"csrf": csrf(page), "zitate": re.search(r'name="zitate" value="([^"]*)"', page)[1],
            "basis_version": re.search(r'name="basis_version" value="(\d+)"', page)[1], **fields, **change}


def save(t, **change):
    return t["c"].post(f"{HERE}/speichern", data=form(t, **change), headers={"Origin": str(t["c"].base_url)},
                       follow_redirects=False)


def fetch(t, nr=3, **change):
    return post(t["c"], f"{HERE}/zitat-holen", t["c"].get("/auftraege").text,
                **{"auftrag": t["order"], "ergebnis": "1", "nr": str(nr), **change})


def claim_of(answer) -> int:
    assert answer.status_code == 200, answer.text
    return int(re.search(r'data-a="(\d+)"', answer.text)[1])


def with_quote(t) -> int:
    claim = claim_of(fetch(t))
    assert save(t, text_0=f"# Mein Text\n\nErster Absatz.\n\n> [[A{claim}]]\n\nSchluss.").status_code == 303
    return claim


# -- E1 -------------------------------------------------------------------------------------------------------------

def test_e1_only_the_editor_runs_a_script_and_only_the_local_file(t):
    assert t["c"].get(f"{HERE}/bearbeiten").headers["content-security-policy"] == EDITOR_CSP
    page = t["c"].get(HERE)
    assert page.headers["content-security-policy"] == EDITOR_CSP == f"{CSP}; script-src 'self'; connect-src 'self'"
    assert re.findall(r"<script[^>]*>", page.text) == ['<script src="/skript/fliesstext.js" defer>']
    assert not re.search(r"\son[a-z]+=", page.text)         # no handler inside the page: it would not run either
    for path in (f"{HERE}?ansicht=lesen", f"{HERE}?ansicht=druck", "/", "/artikel", f"{HERE}/zitate", f"{HERE}/zitat/1"):
        other = t["c"].get(path)
        assert other.headers["content-security-policy"] == CSP and "<script" not in other.text, path
    assert "script-src" not in CSP and "default-src 'none'" in CSP


def test_e1_the_script_is_served_to_the_session_only_and_asks_nobody_else(t):
    script = t["c"].get("/skript/fliesstext.js")
    assert script.status_code == 200 and "javascript" in script.headers["content-type"]
    # the only addresses in it: the site a link can lead to, and the beginning of one a person types
    assert set(re.findall(r"https?://([^\s\"'`/)|]*)", script.text)) <= {"denkgut.eu", "", "…", "${text}"}
    for word in ("eval(", "new Function", "localStorage", "import("):
        assert word not in script.text, word
    t["c"].cookies.clear()
    assert t["c"].get("/skript/fliesstext.js").status_code == 403


# -- E2 -------------------------------------------------------------------------------------------------------------

def test_e2_a_quote_of_a_research_result_goes_locked_into_the_text(t):
    listed = t["c"].get(f"{HERE}/zitate", params={"quelle": f"auftrag:{t['order']}"})
    assert DEMAND in shown(listed.text) and 'data-nr="3"' in listed.text
    assert t["k"].claims() == []                             # looking makes nothing
    claim = with_quote(t)
    assert f"> [[A{claim}]]" in body(t) and t["k"].claim(claim)["rendering"] == "woertlich"
    assert claim_of(fetch(t)) == claim and len(t["k"].claims()) == 1       # the same quote is the same claim
    page = t["c"].get(f"{HERE}/bearbeiten").text
    assert f'data-a="{claim}" data-verwendbar="ja"' in page and DEMAND in shown(page)


def test_e2_the_wording_of_a_quote_is_never_taken_from_the_form(t):
    claim = with_quote(t)
    changed = save(t, text_0="# Mein Text\n\nNeu.", wortlaut="Erfunden", **{f"zitat_{claim}": "Erfunden"})
    assert changed.status_code == 303 and "Erfunden" not in body(t) and f"> [[A{claim}]]" in body(t)
    before = body(t)
    assert save(t, zitate="999").status_code == 400 and body(t) == before


@pytest.mark.parametrize("line", ["> [[A999]]", "> Das hat niemand gesagt.", "> [[A1|anders]]"])
def test_e2_a_new_quote_is_checked_when_the_text_is_saved(t, line):
    before = body(t)
    answer = save(t, text_0=f"{BODY}\n{line}")
    assert answer.status_code == 400 and "Nicht gespeichert" in answer.text and body(t) == before


def test_e2_a_claim_in_a_persons_words_is_not_offered(t):
    own = t["k"].add_claim("Eigene Worte über Kosten.", kind="quellenaussage", actor="jutta", rendering="sinngemaess",
                           case="f")
    claim = claim_of(fetch(t))
    page = t["c"].get(f"{HERE}/zitate", params={"quelle": "fall:f"}).text
    assert f'data-a="{claim}"' in page and f'data-a="{own}"' not in page and "Eigene Worte" not in page
    assert "gerade nicht verwendbar" not in page        # it is no quote at all, so it is not counted as one either
    assert "kein passendes Zitat" in t["c"].get(f"{HERE}/zitate", params={"quelle": "fall:f", "suche": "Weltraum"}).text


def test_the_form_can_be_changed_and_an_unknown_one_is_refused(t):
    assert save(t, form="kommentar").status_code == 303
    version = t["texts"].version("mein-text")
    assert (version["number"], form_of(version["parser"])) == (2, "kommentar")
    assert "Meinung der Autorin" in t["c"].get(f"{HERE}?ansicht=lesen").text
    assert save(t, form="gedicht").status_code == 400 and t["texts"].version("mein-text")["number"] == 2
    assert "nichts%20zu%20speichern" in save(t).headers["location"]


# -- E3 -------------------------------------------------------------------------------------------------------------

def windows(t, claim) -> str:
    return "\n".join(shown(t["c"].get(HERE + end).text) for end in (
        "", "?ansicht=lesen", "?ansicht=druck", "/bearbeiten", f"/zitat/{claim}", "/zitate?quelle=fall:f",
        f"/zitate?quelle=auftrag:{t['order']}"))


def test_e3_the_window_shows_the_place_without_what_is_hidden_beside_it(t):
    claim = with_quote(t)
    page = t["c"].get(f"{HERE}/zitat/{claim}").text
    assert DEMAND in shown(page) and 'href="/textfassung/' in page and SECRET in shown(page)
    hide_quote(t, "letter", SECRET)
    after = shown(t["c"].get(f"{HERE}/zitat/{claim}").text)
    assert DEMAND in after and SECRET not in windows(t, claim)


@pytest.mark.parametrize("where", ["here", "public"])
def test_e3_a_quote_hidden_later_is_in_no_window(t, where):
    claim = with_quote(t)
    assert DEMAND in windows(t, claim)
    if where == "here":
        hide_quote(t, "letter", DEMAND)
    else:
        block_in_public(t, DEMAND)
    assert DEMAND not in windows(t, claim)
    assert fetch(t).status_code == 400


def test_e3_an_unknown_order_case_or_number_is_refused_in_german(t):
    for query in ("quelle=auftrag:../x", "quelle=fall:gibtsnicht", "quelle=anderes"):
        answer = t["c"].get(f"{HERE}/zitate?{query}")
        assert answer.status_code == 400 and 'class="fehler"' in answer.text, query
    assert fetch(t, nr=99).status_code == 400 and t["k"].claims() == []
    assert "nicht gezeigt werden" in t["c"].get(f"{HERE}/zitat/99").text


def test_e3_a_name_of_a_document_that_repeats_hidden_wording_is_left_out(t, monkeypatch):
    claim, real = with_quote(t), editor.library.of_sha
    named = SimpleNamespace(metadata={"title": f"Brief: {SECRET}", "author": SECRET, "date": "2026-01-10"})
    monkeypatch.setattr(editor.library, "of_sha", lambda *a, **k: (real(*a, **k)[0], named))
    assert windows(t, claim).count(f"Brief: {SECRET}") >= 2           # the window and the printed notes
    hide_quote(t, "letter", SECRET)
    after = windows(t, claim)
    assert SECRET not in after and "10.1.2026" in after


def test_e3_a_quote_that_cannot_be_used_now_is_counted_and_not_offered(t):
    claim = claim_of(fetch(t))
    t["k"].add_claim("Eine neuere Aussage.", kind="quellenaussage", actor="jutta", rendering="sinngemaess", case="f",
                     supersedes=claim)
    page = t["c"].get(f"{HERE}/zitate?quelle=fall:f").text
    assert f'data-a="{claim}"' not in page and "In den Text setzen" not in page
    assert "1 weitere ist gerade nicht verwendbar" in page


def test_e3_the_list_asks_only_as_far_as_its_page_needs(t, monkeypatch):
    monkeypatch.setattr(editor, "OFFERED", 2)
    for text in ("Vertraulich nennt", "Der Musterverband", "nimmt Stellung", "Inländische Fonds", "begrüßen wir"):
        t["k"].add_verbatim_claim(sha256=t["letter"].sha256, quote=text, actor="jutta", case="f")
    real, asked = Articles.claim_repeats_hidden, []
    monkeypatch.setattr(editor, "_quotes", lambda _, claims: {c: {"text": f"T{c}", "usable": True} for c in claims})
    monkeypatch.setattr(Articles, "claim_repeats_hidden", lambda self, c, *a: asked.append(c) or real(self, c, *a))

    def listed(page):
        asked.clear()
        found = t["c"].get(f"{HERE}/zitate?quelle=fall:f&seite={page}").text
        return [int(n) for n in re.findall(r'data-a="(\d+)"', found)], len(asked), "Nächste" in found, "Vorherige" in found
    assert listed(1) == ([1, 2], 3, True, False) and listed(2) == ([3, 4], 5, True, True)
    assert listed(3) == ([5], 5, False, True) == listed(99)


def test_e3_the_printed_notes_name_no_source_of_a_hidden_quote(t):
    claim = with_quote(t)
    assert "Dokument letter" in t["c"].get(f"{HERE}?ansicht=druck").text
    block_in_public(t, DEMAND)
    page = t["c"].get(f"{HERE}?ansicht=druck").text
    assert "Dokument letter" not in page and f"A{claim}: Quelle gerade nicht verfügbar." in page


def test_e3_a_fetched_quote_that_cannot_be_used_is_not_handed_to_the_text(t, monkeypatch):
    real = editor._quotes
    monkeypatch.setattr(editor, "_quotes", lambda *a: {n: {**q, "usable": False} for n, q in real(*a).items()})
    answer = fetch(t)
    assert answer.status_code == 400 and "nicht verwendbar" in answer.text and "data-a=" not in answer.text


def test_e3_the_search_does_not_say_what_a_hidden_quote_holds(t):
    with_quote(t)
    block_in_public(t, DEMAND)
    pages = [t["c"].get(f"{HERE}/zitate?quelle=fall:f&suche={word}").text for word in ("dass", "Weltraum")]
    assert pages[0].replace("dass", "Weltraum") == pages[1] and "weitere" not in pages[0]


def test_e3_the_window_leaves_out_a_neighbour_hidden_in_the_public_area(t):
    claim = with_quote(t)
    block_in_public(t, SECRET)
    window = shown(t["c"].get(f"{HERE}/zitat/{claim}").text)
    assert DEMAND in window and SECRET not in window and "Vertraulich" not in window


def test_an_open_proposal_is_named_where_the_article_is_released(t):
    t["texts"].propose("mein-text", 2, "Anders.", actor="jutta")
    page = t["c"].get(f"{HERE}/bearbeiten").text
    assert "Ein Vorschlag ist" in page and 'href="/artikel/mein-text"' in page


def test_a_quote_is_fetched_for_a_flowing_text_only(t):
    t["texts"].create("anders", title="Anders", actor="jutta")
    t["texts"].save("anders", "# Anders\n\nSatz.\n", actor="jutta")
    for slug in ("anders", "gibtsnicht"):
        answer = post(t["c"], f"/fliesstext/{slug}/zitat-holen", t["c"].get("/auftraege").text, auftrag=t["order"],
                      ergebnis="1", nr="3")
        assert answer.status_code in (400, 404) and t["k"].claims() == [], slug


# -- E4 -------------------------------------------------------------------------------------------------------------

def test_e4_what_was_refused_stands_in_the_editor_again_and_can_be_saved(t):
    claim = with_quote(t)
    answer = save(t, text_0="# Mein Text\n\nLange <b>Arbeit</b>.", text_1="> ohne Namen", weg_0="ja", form="essay")
    assert answer.status_code == 400 and answer.headers["content-security-policy"] == EDITOR_CSP
    text = answer.text
    assert "Lange &lt;b&gt;Arbeit&lt;/b&gt;." in text and "&gt; ohne Namen" in text and 'data-geaendert="ja"' in text
    assert re.search(r'name="weg_0" value="ja" checked', text) and '<option value="essay" selected>' in text
    assert t["texts"].version("mein-text")["number"] == 2 and f"[[A{claim}]]" in body(t)
    again = save(t, text_0="# Mein Text\n\nLange <b>Arbeit</b>.", text_1="Mit Ende.", weg_0="ja")
    assert again.status_code == 303 and again.headers["location"].startswith(f"{HERE}?ok=")
    assert body(t) == "# Mein Text\n\nLange <b>Arbeit</b>.\n\nMit Ende.\n"


def test_e4_a_text_saved_elsewhere_meanwhile_is_not_overwritten(t):
    old = form(t)
    t["texts"].save("mein-text", BODY + "\nVon anderswo.\n", actor="jutta", basis=1)
    answer = t["c"].post(f"{HERE}/speichern", data={**old, "text_0": "# Mein Text\n\nMeins."},
                         headers={"Origin": str(t["c"].base_url)})
    assert answer.status_code == 400 and "Meins." in answer.text and "Von anderswo." in body(t)


def test_e4_a_text_saved_elsewhere_in_the_very_moment_is_not_shown_as_the_ground(t, monkeypatch):
    real = Articles.save

    def late(self, slug, text, **k):
        monkeypatch.setattr(Articles, "save", real)
        real(self, slug, BODY + "\nVon anderswo.\n", actor="jutta", basis=1)
        return real(self, slug, text, **k)
    monkeypatch.setattr(Articles, "save", late)
    answer = save(t, text_0="# Mein Text\n\nMeins.")
    assert answer.status_code == 400 and 'id="fliesstext"' not in answer.text and "Meins." in answer.text
    assert "Von anderswo." in body(t)


# -- E5 -------------------------------------------------------------------------------------------------------------

def test_a_web_address_is_a_link_and_nothing_else_becomes_one(t):
    save(t, text_0='# Mein Text\n\nSiehe [das **Gesetz**](https://example.org/a?b=1&c=2) und [x](javascript:alert(1)), [z](javascript:alert) und '
                   '[y](https://example.org/"onclick="z).')
    page = t["c"].get(f"{HERE}?ansicht=lesen").text
    assert '<a href="https://example.org/a?b=1&amp;c=2" rel="noreferrer noopener" target="_blank">das <strong>Gesetz</strong></a>' in page
    assert 'href="javascript' not in page and "onclick=" not in re.sub(r"&#34;|&quot;", "", re.sub(r">[^<]*<", "><", page))


def test_e5_the_printed_view_numbers_its_notes_in_reading_order(t):
    claim = claim_of(fetch(t))
    save(t, text_0=f"# Mein Text\n\nSiehe [Gesetz](https://example.org/g) dort.\n\n> [[A{claim}]]\n\n> Gesagt.\n"
                   "> — Kim Muster, 2026-12-01\n\nSchluss.")
    page = t["c"].get(f"{HERE}?ansicht=druck").text
    article = page[page.index('<article class="druck">'):page.index("</article>")]
    assert "<a " not in article and "keine freigegebene Ausgabe" in page
    assert re.findall(r"<sup>(\d+)</sup>", article) == ["1", "2", "3"]
    notes = re.findall(r"<li>(.*?)</li>", html.unescape(article))
    assert notes[0] == "example.org/g" and notes[1].startswith("Dokument letter")
    assert notes[2] == "Kim Muster, Gespräch mit der Autorin, 1.12.2026."
    assert notes[3].startswith("Dokument letter") and len(notes) == 4      # the document once at the end

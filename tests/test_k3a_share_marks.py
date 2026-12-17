"""K3a, N-1 (#201), counter-check: a real share, cited in an article of the library, through saving, preview,
approval, export and collection export.

A valid share mark is shown, checked and named in the manifest alike, also in a collection. A share mark the two
readers would read differently is refused when the text is saved; stored before the correction, it is a problem,
an approval no longer holds and nothing is exported. A share that ends after the approval is released neither through
that approval nor through a collection, and the preview of the version is refused, so the ended share is never shown
as if it were valid.
"""

import json
import re

import pytest

from open_intelligence.knowledge import articles as articles_module
from open_intelligence.knowledge.collections import Collections
from open_intelligence.knowledge.export import Exporter, ExportError
from open_intelligence.knowledge.store import KnowledgeError
from test_redaktion import root  # noqa: F401 - fixture
from test_shared_use import ENDINGS, OWN, RELEASE, approved, foreign, library, reviewed
from test_shares import made, share  # noqa: F401 - fixture

LINK = "[Quelle](https://example.org/q)"


def body(mark: str, extra: str | None = None) -> str:
    text = f"# Kostendeckel\n\n{OWN} {mark}. {{: .quellenaussage}}\n"
    return text + (f"\nZusatz mit Marke {extra} Ende. {{: .einordnung}}\n" if extra else "")


def notes(page: str) -> list[str]:
    return re.findall(r'<li id="beleg-\d+">(.*?)</li>', page, re.S)


def shown_shares(page: str) -> list[str]:
    return sorted(set(re.findall(r"Teilung ([0-9a-f-]{36})", page)))


def saved(root, text, slug="notiz"):
    _, articles = library(root)
    articles.create(slug, title="Kostendeckel", actor="jutta")
    articles.save(slug, text, actor="jutta")
    return articles


def in_a_collection(articles, slug="notiz"):
    collections = Collections(articles)
    collections.create("mappe", title="Mappe", kind="dossier", actor="jutta")
    collections.save("mappe", [(slug, articles.version(slug)["number"])], actor="jutta")
    collections.approve("mappe", purpose=RELEASE, actor="anna")
    return collections


@pytest.mark.parametrize("form", ["{m}", "{m}|so der Verband", "{m}|Text [ offen", "twice"])
def test_a_valid_share_mark_is_shown_checked_and_in_the_manifest_alike(root, made, tmp_path, form):
    uid = share(root, made["fall"]["claim"])["uid"]
    mark = (f"[[G:{uid}]] sowie [[G:{uid}|erneut]] und {LINK}" if form == "twice"
            else "[[" + form.format(m=f"G:{uid}") + "]]")
    articles = saved(root, body(mark))
    assert [p["shares"] for p in articles.passages("notiz")] == [[], [uid]]
    exporter = Exporter(articles)
    assert shown_shares(exporter.preview_html("notiz")) == [uid]
    approved(articles)
    check = exporter.preflight("notiz", purpose=RELEASE)
    assert check["obstacles"] == [] and [s["share"] for s in check["shares"]] == [uid]
    exporter.export("notiz", tmp_path / "export", purpose=RELEASE, actor="jutta")
    page = (tmp_path / "export" / "index.html").read_text()
    manifest = json.loads((tmp_path / "export" / "manifest.json").read_text())
    assert shown_shares(page) == [s["share"] for s in manifest["shares"]] == [uid] and len(notes(page)) == 1
    in_a_collection(articles).export("mappe", tmp_path / "mappe", purpose=RELEASE, actor="jutta")
    pages = "".join(p.read_text() for p in (tmp_path / "mappe").rglob("*.html"))
    collection = json.loads((tmp_path / "mappe" / "manifest.json").read_text())
    assert shown_shares(pages) == sorted({s["share"] for part in collection["parts"] for s in part["shares"]}) == [uid]
    for path in [*(tmp_path / "export").rglob("*"), *(tmp_path / "mappe").rglob("*")]:
        assert not path.is_file() or not foreign(path.read_bytes().decode("utf-8", "replace")), path.name


MALFORMED = {   # ``True``: saved by the checks before the correction (``malformed_marks`` was not there)
    "white space after [[": ("[[ G:{u}]]", True),
    "white space after G:": ("[[G: {u}]]", False),
    "white space before |": ("[[G:{u} |so]]", False),
    "a link in the shown text": ("[[G:{u}|Text " + LINK + "]]", True),
    "] in the shown text": ("[[G:{u}|Text [x] mehr]]", True),
    "open, | and a link after it": ("[[G:{u} | Text " + LINK, True),
    "open, a link after it": ("[[G:{u} Text " + LINK, True),
    "open, no link": ("[[G:{u} | Text ohne Ende", True),
    "inside a code span": ("`[[G:{u}]]`", True),
    "three brackets": ("[[[G:{u}]]]", True),
    "inside a source mark": ("[[S1|siehe [[G:{u}]]", True),
    "a uid with more after it": ("[[G:{u}x]]", False),
}


# The variants stored before that could not be approved then either (each variant has one outcome).
NO_APPROVAL_BEFORE = {"three brackets", "inside a source mark"}


@pytest.mark.parametrize("name", MALFORMED)
def test_a_malformed_share_mark_is_refused_and_one_stored_before_releases_nothing(root, made, tmp_path, monkeypatch,
                                                                                 name):
    uid = share(root, made["fall"]["claim"])["uid"]
    mark, stored_before = MALFORMED[name]
    text = body(f"[[G:{uid}]]", mark.format(u=uid))
    knowledge, articles = library(root)
    articles.create("notiz", title="Kostendeckel", actor="jutta")
    with pytest.raises(KnowledgeError, match="passage 3: "):
        articles.save("notiz", text, actor="jutta")
    assert articles.version("notiz") is None
    if not stored_before:
        return
    # the version as it could be stored and approved before the correction
    monkeypatch.setattr(articles_module, "malformed_marks", lambda t: [])
    articles.save("notiz", text, actor="jutta")
    reviewed(articles)
    articles.set_status("notiz", "in_review", actor="jutta")
    if name in NO_APPROVAL_BEFORE:    # read as a source mark then, which a library article without a case may not hold
        with pytest.raises(KnowledgeError, match="names no case"):
            articles.set_status("notiz", "approved", actor="anna", purpose=RELEASE)
    else:                             # approved then: the approval must not hold now (#207, Paket 4, owner 17.12.2026)
        articles.set_status("notiz", "approved", actor="anna", purpose=RELEASE)
        assert articles.approval("notiz")["holds"]
    monkeypatch.undo()
    _, articles = library(root)
    assert "malformed_mark" in [p["code"] for p in articles.problems("notiz")]
    assert not articles.approval("notiz")["holds"]
    with pytest.raises(ExportError):
        Exporter(articles).export("notiz", tmp_path / "x", purpose=RELEASE, actor="jutta")
    assert not (tmp_path / "x").exists()
    # the preview makes no reference of it: one note, for the valid share of the passage before
    assert [shown_shares(n) for n in notes(Exporter(articles).preview_html("notiz"))] == [[uid]]


def test_a_lower_case_g_is_a_source_mark_and_never_a_share(root, made):
    uid = share(root, made["fall"]["claim"])["uid"]
    articles = saved(root, body(f"[[G:{uid}]]", f"[[g:{uid}]]"))
    assert [p["shares"] for p in articles.passages("notiz")] == [[], [uid], []]
    assert len(notes(Exporter(articles).preview_html("notiz"))) == 2 and \
        sum("Teilung" in n for n in notes(Exporter(articles).preview_html("notiz"))) == 1
    reviewed(articles)
    articles.set_status("notiz", "in_review", actor="jutta")
    with pytest.raises(KnowledgeError, match="source marks but names no case"):
        articles.set_status("notiz", "approved", actor="anna", purpose=RELEASE)


@pytest.mark.parametrize("ending", list(ENDINGS))
def test_a_share_that_ends_after_the_approval_is_not_released_and_not_previewed(root, made, tmp_path, ending):
    record = share(root, made["fall"]["claim"])
    articles = approved(saved(root, body(f"[[G:{record['uid']}]]")))
    exporter = Exporter(articles)
    exporter.export("notiz", tmp_path / "erst", purpose=RELEASE, actor="jutta")
    in_a_collection(articles)
    assert shown_shares(exporter.preview_html("notiz")) == [record["uid"]]
    ENDINGS[ending](root, made, record)
    _, articles = library(root)
    exporter = Exporter(articles)
    assert not articles.approval("notiz")["holds"]
    assert "share_unusable" in [p["code"] for p in articles.problems("notiz")]
    with pytest.raises(ExportError) as refused:
        exporter.export("notiz", tmp_path / "zwei", purpose=RELEASE, actor="jutta")
    assert any(f"share {record['uid']} may not be used here now" in o for o in refused.value.obstacles)
    with pytest.raises(KnowledgeError):
        Collections(articles).export("mappe", tmp_path / "mappe", purpose=RELEASE, actor="jutta")
    assert not (tmp_path / "zwei").exists() and not (tmp_path / "mappe").exists()
    assert not exporter.exports("notiz")[0]["holds"]
    # the ended share is never shown as if it were valid: there is no preview of the version at all
    with pytest.raises(KnowledgeError, match="no preview: nothing of version 1 of notiz may leave now"):
        exporter.preview_html("notiz")


def test_a_released_page_that_would_show_a_share_the_preflight_did_not_check_is_refused(root, made):  # noqa: F811
    """The last guard of a released page, for shares (re-check of 9f0e233: untested until then)."""
    uid = share(root, made["fall"]["claim"])["uid"]
    articles = saved(root, body(f"[[G:{uid}]]"))
    approved(articles)
    exporter = Exporter(articles)
    check = exporter.preflight("notiz", purpose=RELEASE)
    assert check["obstacles"] == [] and [s["share"] for s in check["shares"]] == [uid]
    raw = check["version"]
    shown, _ = articles.output_subject("notiz", raw["number"], purpose=RELEASE).shown()
    exporter._page(raw, shown, check, preview=False)                       # checked: the page is made
    with pytest.raises(ExportError, match=f"share {uid}, not checked"):
        exporter._page(raw, shown, {**check, "shares": []}, preview=False)

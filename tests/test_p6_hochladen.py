"""#207, Paket 6 (r3-alltag-1, r3-alltag-11): the Redaktion says in time what an upload or an import does.

- r3-alltag-1: uploading a file whose bytes are already stored says so, names the earlier copy (only where this
  workspace reads: its own partition and the public area, never another workspace, and only what the library
  would show) and warns when the new copy changes what may be passed on. The rule itself (an internal copy
  without a public origin bars passing on every copy) is unchanged; ``protection.internal_upload`` is
  the one place that states it.
- r3-alltag-11: importing the working copy of an older version of an article is refused like a change in the
  editor, never stored over a newer version unnoticed; the import form says correctly which reviews stay.

Synthetic data only; no network.
"""

import hashlib
import html
import re
import socket
import sqlite3

import pytest

from open_intelligence.acquisition import cli as acquisition_cli
from open_intelligence.acquisition.imports import import_original
from open_intelligence.cli_common import context
from open_intelligence.data import protection
from open_intelligence.data.original_store import OriginalStore, StoreError
from open_intelligence.knowledge import library
from open_intelligence.core.foundation import Operation
from open_intelligence.knowledge.articles import Articles, VersionConflict
from open_intelligence.knowledge.store import KnowledgeStore
from test_knowledge import AUTHORITY, STATEMENT, put
from test_redaktion import BASE, client, csrf, data, root  # noqa: F401 - fixtures
from test_redaktion_sources import finish, upload

ADDRESS = "https://example.org/papier.txt"
CONTENT = ("Papier. " + STATEMENT).encode()
SAME = "Dieselbe Datei ist hier schon gespeichert"
NOW_BARRED = "Diese neue Kopie hat keine öffentliche Adresse"
STILL_BARRED = "Eine früher gespeicherte Kopie ohne öffentliche Adresse bleibt gespeichert"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("the test tried to reach the network")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def told(c, response) -> tuple[str, str]:
    """(the message the person reads after the upload, the page it leads to)."""
    shown, location = finish(c, response)
    match = re.search(r"[?&]ok=([^&]*)", location)
    from urllib.parse import unquote
    return (unquote(match.group(1)) if match else ""), html.unescape(shown.text)


def stored(root, workspace="fall"):
    return context(root, workspace).originals().list(authority=AUTHORITY)


def copies(root, workspace="fall"):
    """The stored copies of ``CONTENT`` in the workspace's own partition."""
    return [r for r in stored(root, workspace) if r.sha256 == hashlib.sha256(CONTENT).hexdigest()]


# -- the import core: earlier copies and what the new copy means for passing on ---------------------------------

def test_the_import_core_names_earlier_copies_in_this_workspace_and_the_public_area_only(root):
    first = import_original(context(root, "fall"), AUTHORITY, content=CONTENT, name="a.txt", public_url=ADDRESS)
    assert first.earlier == () and first.passing_on_change is None
    elsewhere = import_original(context(root, "anderer"), AUTHORITY, content=CONTENT, name="b.txt")
    assert elsewhere.earlier == ()          # another workspace is never searched
    public = put(root, CONTENT.decode(), "oeffentlich.txt", workspace=None)
    second = import_original(context(root, "fall"), AUTHORITY, content=CONTENT, name="c.txt")
    found = {(copy.scope, copy.retrieval.retrieval_id) for copy in second.earlier}
    assert found == {(context(root, "fall").scope, first.retrieval.retrieval_id), ("public", public.retrieval_id)}
    assert elsewhere.retrieval.retrieval_id not in {copy.retrieval.retrieval_id for copy in second.earlier}
    assert second.retrieval.retrieval_id not in {copy.retrieval.retrieval_id for copy in second.earlier}


def test_the_import_core_says_when_a_new_copy_bars_passing_on_or_leaves_it_barred(root):
    ctx = context(root, "fall")
    with_address = import_original(ctx, AUTHORITY, content=CONTENT, name="a.txt", public_url=ADDRESS)
    assert with_address.passing_on_change is None
    without = import_original(ctx, AUTHORITY, content=CONTENT, name="b.txt")
    assert without.passing_on_change == "now_barred"
    again_without = import_original(ctx, AUTHORITY, content=CONTENT, name="c.txt")
    assert again_without.passing_on_change is None          # it was barred before already
    again_with = import_original(ctx, AUTHORITY, content=CONTENT, name="d.txt", public_url=ADDRESS)
    assert again_with.passing_on_change == "still_barred"   # an address does not lift the earlier copy's bar


def test_the_rule_for_passing_on_is_stated_in_one_place(root):
    ctx = context(root, "fall")
    internal = import_original(ctx, AUTHORITY, content=b"Intern.", name="i.txt").retrieval
    stated = import_original(ctx, AUTHORITY, content=b"Offen.", name="o.txt", public_url=ADDRESS).retrieval
    public = put(root, "Register.", "r.txt", workspace=None)
    assert protection.internal_upload(internal)
    assert not protection.internal_upload(stated) and not protection.internal_upload(public)


# -- the Redaktion ---------------------------------------------------------------------------------------------

def test_a_second_upload_without_an_address_names_the_first_and_warns_about_passing_on(root, data):
    c = client(root)
    page = c.get("/quellen").text
    message, _ = told(c, upload(c, page, "papier.txt", CONTENT, titel="Papier mit Adresse", adresse=ADDRESS))
    assert SAME not in message
    [first] = [r for r in stored(root) if r.record_id == "papier.txt"]
    message, shown = told(c, upload(c, page, "noch-einmal.txt", CONTENT, titel="Noch einmal"))
    assert SAME in message and f"/quelle/{first.retrieval_id}" in message
    assert f"aufgenommen am {first.stored_at[:10]}" in message
    assert NOW_BARRED in message and "--workspace fall --confirm" in message
    assert SAME in shown                    # the page the person lands on says it
    # the message travels in the page address: no title, no file name, no document text, no path
    for secret in ("Papier mit Adresse", "papier.txt", "Noch einmal", STATEMENT[:30], str(root)):
        assert secret not in message


def test_the_reverse_upload_says_the_earlier_internal_copy_still_bars_passing_on(root, data):
    c = client(root)
    page = c.get("/quellen").text
    told(c, upload(c, page, "intern.txt", CONTENT))
    message, _ = told(c, upload(c, page, "mit-adresse.txt", CONTENT, adresse=ADDRESS))
    assert SAME in message and STILL_BARRED in message and NOW_BARRED not in message


def test_a_new_file_and_the_same_file_in_another_workspace_get_no_hint(root, data):
    other = client(root, workspace="anderer")
    told(other, upload(other, other.get("/quellen").text, "papier.txt", CONTENT, adresse=ADDRESS))
    c = client(root)
    page = c.get("/quellen").text
    message, _ = told(c, upload(c, page, "neu.txt", b"Ein ganz anderes Papier ohne Vorlage."))
    assert message and SAME not in message
    message, _ = told(c, upload(c, page, "papier.txt", CONTENT))
    assert SAME not in message and NOW_BARRED not in message   # the other workspace is not searched


def test_an_earlier_copy_in_the_public_area_is_named_as_such(root, data):
    public = put(root, CONTENT.decode(), "register.txt", workspace=None)
    c = client(root)
    message, _ = told(c, upload(c, c.get("/quellen").text, "kopie.txt", CONTENT))
    assert SAME in message and "im öffentlichen Bereich" in message and f"/quelle/{public.retrieval_id}" in message
    assert NOW_BARRED in message


def test_an_earlier_copy_the_library_does_not_show_is_not_named(root, data):
    ctx = context(root, "fall")
    first = import_original(ctx, AUTHORITY, content=CONTENT, name="a.txt", public_url=ADDRESS).retrieval
    knowledge = KnowledgeStore(ctx, AUTHORITY)
    text = knowledge.prepare_text(first.sha256, actor="jutta")
    knowledge.block("text_version", text["id"], reason="legal_requirement", actor="jutta")
    c = client(root)
    response = upload(c, c.get("/quellen").text, "b.txt", CONTENT)
    location = response.headers.get("location", "")
    page = c.get(location)
    while page.status_code == 200 and 'http-equiv="refresh"' in page.text:
        page = c.get(location)
    shown = html.unescape(page.text + page.headers.get("location", ""))
    from urllib.parse import unquote
    shown = unquote(shown)
    assert SAME not in shown and first.retrieval_id not in shown and NOW_BARRED not in shown


def test_the_command_line_names_the_earlier_copy_and_the_change(root, tmp_path, capsys):
    file = tmp_path / "papier.txt"
    file.write_bytes(CONTENT)
    common = ["--workspace", "fall", "--actor", "tester", "--store", str(root)]
    assert acquisition_cli.main(["originals", "import", str(file), "--public-url", ADDRESS, *common]) == 0
    assert "same file already stored" not in capsys.readouterr().out
    [first] = stored(root)
    assert acquisition_cli.main(["originals", "import", str(file), *common]) == 0
    out = capsys.readouterr().out
    assert f"same file already stored: id {first.retrieval_id[:12]}" in out
    assert "no copy of these bytes may be passed on" in out and "--workspace fall --confirm" in out
    # the suggested command works as printed (with the operator's own --actor and --store)
    command = re.search(r"originals delete (\S+) --workspace (\S+) --confirm", out)
    second = [r for r in stored(root) if r.retrieval_id != first.retrieval_id]
    assert command and second and command.group(1) == second[0].retrieval_id[:12]
    assert acquisition_cli.main(["originals", "delete", command.group(1), "--workspace", command.group(2),
                                 "--confirm", "--actor", "tester", "--store", str(root)]) == 0
    assert [r.retrieval_id for r in stored(root)] == [first.retrieval_id]


def refuse(monkeypatch, retrieval_ids, operation=None):
    """The current source rules of these copies no longer permit ``operation`` (every operation if None)."""
    real = OriginalStore.check

    def check(self, retrieval, asked, **kwargs):
        if retrieval.retrieval_id in retrieval_ids and operation in (None, asked):
            raise StoreError("restricted", "not permitted any more")
        return real(self, retrieval, asked, **kwargs)
    monkeypatch.setattr(OriginalStore, "check", check)


def test_an_earlier_copy_whose_source_rules_refuse_processing_now_is_not_named(root, data, monkeypatch):
    # not blocked, only one of the library's read operations refused: the gate checks both
    first = import_original(context(root, "fall"), AUTHORITY, content=CONTENT, name="a.txt",
                            public_url=ADDRESS).retrieval
    refuse(monkeypatch, {first.retrieval_id}, Operation.PROCESS)
    c = client(root)
    message, shown = told(c, upload(c, c.get("/quellen").text, "b.txt", CONTENT))
    assert message and SAME not in message and first.retrieval_id not in message and NOW_BARRED not in message
    assert len(copies(root)) == 2


def test_an_earlier_copy_is_not_named_when_another_copy_in_its_partition_fails_the_gate(root, data, monkeypatch):
    named = put(root, CONTENT.decode(), "eins.txt", workspace=None)       # passes on its own
    other = put(root, CONTENT.decode(), "zwei.txt", workspace=None)       # the same bytes, refused now
    assert named.sha256 == other.sha256 and named.retrieval_id != other.retrieval_id
    refuse(monkeypatch, {other.retrieval_id})
    c = client(root)
    message, _ = told(c, upload(c, c.get("/quellen").text, "kopie.txt", CONTENT))
    assert SAME not in message and named.retrieval_id not in message and other.retrieval_id not in message
    assert "im öffentlichen Bereich" not in message and NOW_BARRED not in message


def test_a_hidden_internal_copy_does_not_show_through_the_warning(root, data, monkeypatch):
    hidden = import_original(context(root, "fall"), AUTHORITY, content=CONTENT, name="intern.txt").retrieval
    public = put(root, CONTENT.decode(), "register.txt", workspace=None)
    refuse(monkeypatch, {hidden.retrieval_id})     # the library does not show the internal copy (nor its partition)
    c = client(root)
    message, _ = told(c, upload(c, c.get("/quellen").text, "mit-adresse.txt", CONTENT, adresse=ADDRESS))
    assert SAME in message and f"/quelle/{public.retrieval_id}" in message and hidden.retrieval_id not in message
    assert STILL_BARRED not in message and NOW_BARRED not in message


@pytest.mark.parametrize("failure", [StoreError("unreadable", "the block data cannot be read"),
                                     sqlite3.OperationalError("database is locked"), OSError("disk")])
def test_a_failing_lookup_of_earlier_copies_only_drops_the_hint(root, data, monkeypatch, failure):
    c = client(root)
    page = c.get("/quellen").text
    told(c, upload(c, page, "papier.txt", CONTENT, adresse=ADDRESS))

    def fails(*args, **kwargs):
        raise failure
    monkeypatch.setattr(library, "shown_copies", fails)
    response = upload(c, page, "noch-einmal.txt", CONTENT)
    assert response.status_code == 303 and "/quellen/auftrag/" in response.headers["location"]
    message, shown = told(c, response)          # the job ran to its end: the file is stored and processed
    assert "Aufgenommen" in message and SAME not in message
    assert len(copies(root)) == 2


# -- r3-alltag-11: importing the working copy of an older version ----------------------------------------------

@pytest.fixture
def articles(root):
    return Articles(KnowledgeStore(context(root, "fall"), AUTHORITY))


def test_the_working_copy_of_an_older_version_is_refused_and_the_newer_one_stays(articles):
    articles.create("deckel", title="Deckel", actor="tester")
    articles.save("deckel", "# Deckel\n\nErster Satz. {: .ueberleitung}\n", actor="tester")
    working_copy = articles.export_markdown("deckel")
    assert "Version: 1" in working_copy and "Kurzname: deckel" in working_copy
    articles.save("deckel", "# Deckel\n\nIm Browser geändert. {: .ueberleitung}\n", actor="tester", basis=1)
    edited = working_copy.replace("Erster Satz.", "In der Datei geändert.").encode()
    with pytest.raises(VersionConflict, match="working copy of version 1, the article is now at version 2"):
        articles.import_markdown(edited, name="deckel.md", slug="deckel", actor="tester")
    latest = articles.version("deckel")
    assert latest["number"] == 2 and "Im Browser geändert." in latest["body"]


def test_the_working_copy_of_the_latest_version_and_other_files_are_imported(articles):
    articles.create("deckel", title="Deckel", actor="tester")
    articles.save("deckel", "# Deckel\n\nErster Satz. {: .ueberleitung}\n", actor="tester")
    working_copy = articles.export_markdown("deckel")
    done = articles.import_markdown(working_copy.replace("Erster", "Zweiter").encode(), name="d.md", slug="deckel",
                                    actor="tester")
    assert done["number"] == 2
    # a file without the lines, of another article, or naming a version this article does not have
    plain = b"# Deckel\n\nOhne Kopf. {: .ueberleitung}\n"
    assert articles.import_markdown(plain, name="p.md", slug="deckel", actor="tester")["number"] == 3
    other = working_copy.replace("Kurzname: deckel", "Kurzname: anderer").replace("Erster", "Vierter").encode()
    assert articles.import_markdown(other, name="o.md", slug="deckel", actor="tester")["number"] == 4
    future = working_copy.replace("Version: 1", "Version: 99").replace("Erster", "Fünfter").encode()
    assert articles.import_markdown(future, name="f.md", slug="deckel", actor="tester")["number"] == 5
    # a new article from a working copy of another store is created, not refused
    fresh = articles.import_markdown(working_copy.replace("Kurzname: deckel", "Kurzname: neu").encode(),
                                     name="n.md", slug="neu", actor="tester")
    assert fresh["number"] == 1


def test_the_redaktion_refuses_the_import_with_a_german_message_and_the_form_says_what_stays_reviewed(root, data):
    c = client(root)
    page = c.get("/artikel").text
    assert "Alle Passagen sind danach ungeprüft" not in page
    assert "behält ihre Prüfung" in page
    articles = Articles(KnowledgeStore(context(root, "fall"), AUTHORITY))
    articles.create("deckel", title="Deckel", actor="jutta")
    articles.save("deckel", "# Deckel\n\nErster Satz. {: .ueberleitung}\n", actor="jutta")
    working_copy = articles.export_markdown("deckel")
    articles.save("deckel", "# Deckel\n\nNeuer Satz. {: .ueberleitung}\n", actor="jutta", basis=1)
    response = c.post("/artikel-import", data={"csrf": csrf(page), "slug": "deckel", "tools": "", "kind": "artikel"},
                      files={"datei": ("deckel.md", working_copy.encode(), "text/markdown")},
                      headers={"Origin": BASE})
    assert response.status_code == 400
    text = html.unescape(response.text)
    assert "Arbeitsfassung von Version 1, aktuell ist Version 2; nichts wurde importiert" in text
    assert articles.version("deckel")["number"] == 2
